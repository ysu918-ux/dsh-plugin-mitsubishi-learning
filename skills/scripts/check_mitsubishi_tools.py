#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_mitsubishi_tools.py — 三菱学习与调试环境只读依赖闸。

回答一个问题：本机有没有 GX Works / 仿真器 / 官方 Open Interface / 可选 Python 协议库？
不联网、不安装、不启动软件、不改注册表、不实例化 COM 对象。

用法：
  python check_mitsubishi_tools.py
  python check_mitsubishi_tools.py --json
  python check_mitsubishi_tools.py --deep      # 全表扫 CLSID，约数十秒

退出码：0 至少有 GX Works2 或 GX Works3；3 缺件；2 参数错误。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import struct
import sys
from pathlib import Path

# 嵌入版 Python（带 `python313._pth`）不把脚本目录放进 `sys.path`；必须在
# 任何同目录导入之前显式补上，否则 `python tools/py32/python.exe scripts/x.py`
# 会直接 `ModuleNotFoundError`。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402

DEFAULT_ROOT = "D:/PLC/GXwrok"
PY_LIBS = ("pymcprotocol", "aslmp", "slmp")

# 官方 Open Interface（GX Works3 自带 COM 进程内服务器）实测值。
# 来源：GX Works3 1.130.04600 本机注册表，6 个 coclass 共用 TypeLib
# {B315BAD7-5F04-4D1B-9689-EA2F41BC5BF4}，均无 ProgID，只能按 CLSID 建实例。
# 换 GX Works3 版本后 GUID 可能变，用 --deep 重新扫描核对。
GXW3CALL_CLSIDS = {
    "Project": "{B8FB0F14-3102-4C45-BC50-DDD931402475}",
    "Session": "{6896A2FF-5F4E-4540-A167-00E220C5A521}",
    "Communication": "{59F35404-36D9-4291-92DE-1E8F5F540F13}",
    "Transmitter": "{538F4CA5-CC9D-4E21-AA5E-AE293CDEAF9A}",
    "Product": "{8DA501E2-A5C2-48F5-9E18-B396FE88C5DC}",
    "View": "{9B637ECA-AD0C-44A8-A8DC-8D84AA631894}",
}
GXW3CALL_DLL_NAME = "GXW3Call.dll"


def _base() -> Path:
    v = os.environ.get("ProgramFiles(x86)") or "C:/Program Files (x86)"
    return Path(v) / "MELSOFT"


def _sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _pe_machine(path: Path) -> str | None:
    """只读 PE 头判断架构：'x86' / 'x64' / None。不加载、不执行。"""
    try:
        with path.open("rb") as fh:
            head = fh.read(0x40)
            if head[:2] != b"MZ":
                return None
            offset = int.from_bytes(head[0x3C:0x40], "little")
            fh.seek(offset)
            pe = fh.read(6)
    except OSError:
        return None
    if pe[:4] != b"PE\0\0":
        return None
    machine = int.from_bytes(pe[4:6], "little")
    return {0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine)


def host_bits() -> int:
    return struct.calcsize("P") * 8


def _winreg_read(subkey: str, value: str = "") -> str | None:
    """只读注册表字符串值；非 Windows 或键不存在返回 None。"""
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as key:
            data, _ = winreg.QueryValueEx(key, value)
    except OSError:
        return None
    return str(data) if data is not None else None


def _read_clsid_inproc(clsid: str) -> str | None:
    return _winreg_read(
        rf"SOFTWARE\WOW6432Node\Classes\CLSID\{clsid}\InprocServer32"
    )


def _read_clsid_typelib(clsid: str) -> str | None:
    return _winreg_read(rf"SOFTWARE\WOW6432Node\Classes\CLSID\{clsid}\TypeLib")


def _scan_clsids(dll_name: str = GXW3CALL_DLL_NAME) -> list[dict] | None:
    """全表扫 CLSID，找 InprocServer32 指向该 DLL 的类。非 Windows 返回 None。"""
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    root = r"SOFTWARE\WOW6432Node\Classes\CLSID"
    hits: list[dict] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as parent:
            total = winreg.QueryInfoKey(parent)[0]
            for index in range(total):
                try:
                    clsid = winreg.EnumKey(parent, index)
                except OSError:
                    continue
                path = _read_clsid_inproc(clsid)
                if path and path.lower().endswith(dll_name.lower()):
                    name = _winreg_read(
                        rf"SOFTWARE\WOW6432Node\Classes\CLSID\{clsid}"
                    )
                    hits.append({"clsid": clsid, "name": name, "inproc": path})
    except OSError:
        return None
    return hits


def gxw3call_state(
    lookup=_read_clsid_inproc,
    typelib=_read_clsid_typelib,
    dll: Path | None = None,
) -> dict | None:
    """探测官方 Open Interface：DLL 是否在位、coclass 是否注册。

    只读文件与注册表，不加载 DLL、不 CoCreateInstance、不启动 GX Works3。
    `lookup` / `typelib` 可注入，便于离线测试。
    """
    dll = dll or (_base() / "GPPW3" / GXW3CALL_DLL_NAME)
    if not dll.exists():
        return None
    registered = {
        name: path
        for name, clsid in GXW3CALL_CLSIDS.items()
        if (path := lookup(clsid))
    }
    arch = _pe_machine(dll)
    bits = host_bits()
    return {
        "dll": str(dll),
        "size": dll.stat().st_size,
        "sha256": _sha256(dll),
        "arch": arch,
        "host_bits": bits,
        "host_compatible": (arch is None) or (arch == "x86" and bits == 32)
        or (arch == "x64" and bits == 64),
        "registered": len(registered),
        "expected": len(GXW3CALL_CLSIDS),
        "coclasses": sorted(registered),
        "typelib": typelib(GXW3CALL_CLSIDS["Project"]),
        "invoked": False,
    }


def channel_state(oss_tools: dict, root: Path) -> dict:
    """读 `.gx3` 的两条通道各在不在（1.152.41）。

    ## 为什么单列一行

    `结论：可用（至少有 GX Works）` 回答的是「本机装没装 GX Works」。
    可用户真正要问的是「**能不能读 .gx3**」——那要走 MCP（五个 server）
    或者离线容器通道。2026-11-30 实测：GX Works 在位、结论「可用」，
    而五个 MCP server 缺四个，`mitsubishi_mcp_cli.py` 一律报「缺件」。
    **两个工具对同一个问题各给一个答案**，用户按「可用」去读，撞墙。

    这里把通道状态显式摆出来，并让结论句只说它真正证明的事。
    只查文件在不在，不跑进程（依赖闸要快且只读）。
    """
    present = sorted(k for k, v in oss_tools.items() if v)
    missing = sorted(k for k, v in oss_tools.items() if not v)
    return {
        "mcp_present": present,
        "mcp_missing": missing,
        "offline_container": (root / "scripts" / "gx3_container.py").is_file(),
    }


def arch_advice(call: dict | None) -> str:
    """DLL 与宿主架构不匹配时，说清下一步用什么跑。

    `x86 / Python 64 位（不匹配：调用需同架构宿主）` 只说了约束，
    没说**本包自带的那条路**——`gxw3_open_probe32.py` 就是为此写的，
    它必须在 32 位宿主下跑。诊断不给下一步，等于把搜索留给用户（#337）。
    """
    if not call or call.get("host_compatible", True):
        return ""
    arch = call.get("arch") or "未知"
    return (f"→ 用 {arch} 宿主跑 `scripts/gxw3_open_probe32.py`"
            f"（本机 `tools/py32/python.exe`），64 位调不动")


def probe(deep: bool = False) -> dict:
    mel = _base()
    candidates = {
        "gx_works3": [
            mel / "GPPW3" / "GXW3.exe",
            mel / "GXW3.exe",
        ],
        "gx_works2": [
            mel / "GPPW2" / "GD2.exe",
            mel / "GPPW2" / "GX Works2 Startup.exe",
            mel / "GPPW2" / "GX Works2.exe",
        ],
        "gx_simulator3": [
            mel / "GPPW3" / "GXSimulator3" / "Common" / "Sim3Dlg.exe",
            mel / "GPPW3" / "GXSimulator3" / "FSimRun" / "FSimRun3.exe",
        ],
        "gx_simulator2": [
            mel / "GPPW2" / "GX Simulator2" / "Common" / "SimManager.exe",
            mel / "GPPW2" / "GX Simulator2" / "FXCPU" / "FXSimRun2.exe",
        ],
        "e_manual": [
            mel / "e-Manual Viewer" / "libs" / "CefSharp.BrowserSubprocess.exe",
        ],
    }

    tools = {}
    for name, paths in candidates.items():
        hit = next((str(p) for p in paths if p.exists()), None)
        tools[name] = hit

    libs = {m: importlib.util.find_spec(m) is not None for m in PY_LIBS}
    gx3_cli = shutil.which("gx3-cli")

    # 已安装的开源第三方工具（路径相对用户目录，不写死机器路径）
    oss_base = Path.home() / ".workbuddy-ai" / "mcp-servers"
    agent_dir = oss_base / "gxworks-agent"
    agent_py = agent_dir / ".venv-mcp" / "Scripts" / (
        "python.exe" if os.name == "nt" else "python"
    )
    agent_site = agent_dir / ".venv-mcp" / "Lib" / "site-packages"
    # `gxworks-agent` 有**两种装法**，两种都要认：
    #   1. 源码装：clone + `.venv-mcp` + `pip install -r requirements/mcp.txt`
    #   2. 官方预编译包：解包即用，入口是 `gxworks-agent-mcp.exe`
    # 第 2 种是唯一能在**没有 C 编译器**的机器上拿到 ST 前端的装法——上游只发
    # 语法源码，编译要 MSVC；预编译包把编译好的扩展冻结在里面。
    agent_bundle = oss_base / "gxworks-agent-bundle"
    agent_exe = agent_bundle / "gxworks-agent-mcp.exe"
    oss_tools = {
        "gx3-mcp": (oss_base / "gx3-mcp" / "gx3mcp" / "gx3_mcp.py").exists(),
        "gxworks3-mcp-bridge": (
            oss_base / "gxworks3-mcp-bridge" / "bin" / "Release"
            / "net10.0-windows" / "GXWorks3Bridge.exe"
        ).exists(),
        "gxworks-agent": (
            (
                (agent_dir / "scripts" / "mcp_entry.py").exists()
                and agent_py.exists()
            )
            or agent_exe.exists()
        ),
        "gxworks2-mcp": (
            oss_base / "gxworks2-mcp" / ".venv" / "Scripts" / "python.exe"
        ).exists(),
        "multi-plc-agent": (
            oss_base / "multi-plc-agent" / ".venv" / "Scripts"
            / "multi-plc-agent.exe"
        ).exists(),
    }
    # ST 前端：源码装看 site-packages，预编译包看包内 `_binding.pyd`。
    # **只看文件在不在，不跑 exe**——依赖闸要快且只读，起进程留给 `--probe-mcp`。
    st_from_source = (
        any(agent_site.glob("tree_sitter_iec61131_3_st*"))
        if agent_site.exists() else False
    )
    st_from_bundle = (
        agent_bundle / "tree_sitter_iec61131_3_st" / "_binding.pyd"
    ).exists()
    optional = {
        "gxworks-agent-st-frontend": st_from_source or st_from_bundle,
    }

    root = Path(os.environ.get("MITSUBISHI_ROOT", DEFAULT_ROOT))
    root_ok = root.exists()

    checks = {
        "windows": sys.platform == "win32",
        "tools": tools,
        "python_libs": libs,
        "gx3_cli": gx3_cli,
        "oss_tools": oss_tools,
        "optional": optional,
        "gxw3call": gxw3call_state(),
        "local_library": str(root) if root_ok else None,
        "channels": channel_state(oss_tools, Path(__file__).resolve().parents[1]),
    }
    if deep:
        checks["gxw3call_clsids"] = _scan_clsids()
    checks["usable"] = checks["windows"] and bool(tools["gx_works3"] or tools["gx_works2"])
    return checks


def main() -> int:
    ap = cli_fail.JsonAwareParser(description="三菱工具环境只读探测")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--deep",
        action="store_true",
        help="全表扫 CLSID 找指向 GXW3Call.dll 的类（数十秒，换 GX Works3 版本后用）",
    )
    version_info.add_version_argument(ap, "check_mitsubishi_tools.py")
    args = ap.parse_args()
    r = probe(deep=args.deep)

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("三菱 PLC 工具探测（只读，不联网/不安装/不启动软件）\n")
        print(f"  Windows 平台      : {'YES' if r['windows'] else 'NO'}")
        for k in ("gx_works3", "gx_works2", "gx_simulator3", "gx_simulator2", "e_manual"):
            print(f"  {k:<18}: {r['tools'][k] or '未找到'}")
        for k, v in r["python_libs"].items():
            print(f"  Python 库 {k:<11}: {'YES' if v else 'NO'}")
        for k, v in r["oss_tools"].items():
            print(f"  开源工具 {k:<18}: {'YES' if v else 'NO'}")
        for k, v in r["optional"].items():
            state = "YES" if v else "NO（尚未安装，可尝试 ziglang 构建）"
            print(f"  可选能力 {k:<18}: {state}")
        print("注意：ST 前端可用只说明语法前端存在，不代表语义核实或原生编译通过。")
        call = r["gxw3call"]
        if call:
            classes = ", ".join(call["coclasses"]) or "无"
            digest = call["sha256"][:16]
            print(
                f"  官方 Open Interface: YES（{call['dll']}；"
                f"{call['registered']}/{call['expected']} coclass 已注册；"
                f"SHA-256 {digest}…）"
            )
            print(f"    已注册类          : {classes}")
            print(f"    TypeLib           : {call['typelib'] or '未读到'}")
            arch = call["arch"] or "未知"
            print(
                f"    DLL 架构 / 宿主    : {arch} / Python {call['host_bits']} 位"
                + ("" if call["host_compatible"] else "（不匹配：调用需同架构宿主）")
            )
            advice = arch_advice(call)
            if advice:
                print(f"    {advice}")
            print(
                "    注意：只证明通道存在；未加载 DLL、未建 COM 实例、未调用任何方法，"
                "返回码 0 也不证明成功。"
            )
        else:
            print("  官方 Open Interface: NO（未找到 GPPW3/GXW3Call.dll）")
        if args.deep:
            scan = r.get("gxw3call_clsids")
            if scan is None:
                print("  --deep 扫描        : 跳过（非 Windows 或读注册表失败）")
            else:
                print(f"  --deep 扫描        : {len(scan)} 个 CLSID 指向 GXW3Call.dll")
                for item in scan:
                    label = item["name"] or "(无名)"
                    print(f"    {item['clsid']}  {label}")
        print(f"  gx3-cli 命令      : {r['gx3_cli'] or '未找到（非开源许可，按要求不装）'}")
        print(f"  本地资料库        : {r['local_library'] or '未找到'}")
        ch = r.get("channels") or {}
        present = "、".join(ch.get("mcp_present") or []) or "无"
        missing = "、".join(ch.get("mcp_missing") or [])
        line = f"  读 .gx3 的通道    : MCP {len(ch.get('mcp_present') or [])}/" \
               f"{len(ch.get('mcp_present') or []) + len(ch.get('mcp_missing') or [])} 在位" \
               f"（{present}）"
        if missing:
            line += f"；缺 {missing}（逐条修法见 `package_check.py` 的 W11）"
        line += "｜离线容器 " + ("可用" if ch.get("offline_container") else "缺件")
        print(line)
        print(f"\n结论：{'GX Works 在位' if r['usable'] else '缺 GX Works'}"
              "——这一句只说「能不能开工程」；"
              "「能不能读 .gx3」看上一行通道。")
        print("注意：协议库只能读写软元件，不能读 .gx3 梯形图。")
    return 0 if r["usable"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
