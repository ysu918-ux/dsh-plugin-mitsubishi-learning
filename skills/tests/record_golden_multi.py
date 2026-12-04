#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""record_golden_multi.py — 录制多工程 golden 基准（只读）。

对选定的代表性工程跑一遍只读读取，把结果冻结成
`tests/golden_multi_project.json`，供 `run_golden.py` 的
`MultiProjectGoldenTests` 断言。

**重跑本脚本 = 接受当前解析结果为新基准。**
只有在确认解析结果正确、且是有意更新基准时才重跑；否则解析退化会被
"重新录制"掩盖掉，golden 就失去意义。

用法：
  python tests/record_golden_multi.py
  python tests/record_golden_multi.py --check    # 只比对，不写文件

退出码：0 成功；3 有工程读取失败；4 --check 模式下与现有基准不一致。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CLI = ROOT / "scripts" / "mitsubishi_mcp_cli.py"
FIXTURE = HERE / "golden_multi_project.json"
#: 资料库根目录。**换机时用 `MITSUBISHI_ROOT` 覆盖**，别改这一行——`scripts/` 下
#: 五个脚本都是这个约定（`gxw3_export_all32.py` / `scan_library.py` / `scan_projects.py`
#: / `scan_instructions.py` / `review_program.py`），录制脚本没理由特殊。
#: 写成正斜杠是因为这个值会进文档与命令行示例，反斜杠在 shell 里要转义。
LIBRARY = Path(os.environ.get("MITSUBISHI_ROOT") or "D:/PLC/GXwrok")

# 三个工程各覆盖一类语法，且都不大
TARGETS = [
    ("ModbusRtu/通信.gx3", "功能指令（ADPRW）"),
    ("我的程序/模拟量输入.gx3", "浮点（INT2FLT/DEDIV）"),
    ("三菱程序/三菱子程序.gx3", "子程序结构（CALL/FEND/SRET）"),
]

# 方括号里的助记符。比较触点（`[>= D1 K2]`）以运算符开头，`[A-Z]` 匹配不到——
# 1.24.0 曾据此断言"MCP 看不见比较指令"，其实是这里漏了，不是通道没有。
RE_INSTR = re.compile(
    r"\[((?:[A-Z][A-Z0-9]{1,7}"
    r"|E<>|E>=|E<=|E=|E>|E<"      # 浮点比较：`[E<= X E3]`
    r"|<>|>=|<=|=|>|<))\s"       # 整数比较：`[>= D1 K2]`
)
RE_CONTACT = re.compile(r"\[/?((?:SM|SD|ZR|X|Y|M|L|B|F|S|V|Z|T|C|D|W|R)[0-9A-F]+)\]")
RE_COIL = re.compile(r"\(([^)]+)\)")
RE_RUNG = re.compile(r"^R(\d+)\s", re.M)
DEV_PREFIX = ("SM", "SD", "ZR", "X", "Y", "M", "L", "B", "F", "S", "V", "Z", "T", "C", "D", "W", "R")
# 与 scripts/scan_instructions.py 的 MNEMONIC_GUARD 保持一致：
# `MC` = M 软元件 + 十六进制 C、`LD` = L + D、`FB` = F + B，都会被设备正则吃掉。
MNEMONIC_GUARD = frozenset({
    "MC", "MCR", "MEF", "MEP", "MPS", "MRD", "MPP",
    "LD", "LDI", "LDP", "LDF", "AND", "ANI", "ANDP", "ANDF",
    "OR", "ORI", "ORP", "ORF", "OUT", "SET", "RST", "PLS", "PLF",
    "INV", "NOP", "END", "FEND", "ANB", "ORB",
    "FB", "CALL", "RET", "SRET", "IRET", "EI", "DI", "STOP", "GOEND",
})


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def call_tool(path: Path, tool: str, program: str | None = None) -> dict:
    cmd = [sys.executable, "-B", str(CLI), "gx3-read", "--file", str(path), "--tool", tool]
    if program:
        cmd += ["--program", program]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                          encoding="utf-8", errors="replace")
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError(f"{tool}: 无输出 exit={proc.returncode}")
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"{tool}: {data.get('error') or data.get('text')}")
    return data


def device_kind(token: str) -> str | None:
    for pre in DEV_PREFIX:
        if token.startswith(pre) and token[len(pre):] and all(
            c in "0123456789ABCDEF" for c in token[len(pre):]
        ):
            return pre
    return None


def parse_ld(text: str) -> dict:
    instructions = set()
    devices = {}
    for m in RE_INSTR.finditer(text):
        op = m.group(1)
        if op in MNEMONIC_GUARD or not re.match(
            r"^(?:" + "|".join(DEV_PREFIX) + r")[0-9A-F]+$", op
        ):
            instructions.add(op)
    for m in RE_CONTACT.finditer(text):
        k = device_kind(m.group(1))
        if k:
            devices[k] = devices.get(k, 0) + 1
    for m in RE_COIL.finditer(text):
        k = device_kind(m.group(1).split(".")[0])
        if k:
            devices[k] = devices.get(k, 0) + 1
    return {
        "rungs": len(RE_RUNG.findall(text)),
        "end_present": "[END]" in text,
        "instructions": sorted(instructions),
        "devices": dict(sorted(devices.items())),
    }


def canonical(data: dict) -> str:
    payload = {k: v for k, v in data.items() if k != "canonical_sha256"}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def record() -> dict:
    projects = []
    for rel, purpose in TARGETS:
        path = LIBRARY / rel
        if not path.is_file():
            raise FileNotFoundError(path)
        listing = call_tool(path, "listar_programas")
        programs = []
        for line in (listing.get("text") or "").splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            pid, kind = parts[0], parts[1]
            ld = call_tool(path, "leer_ld", pid)
            programs.append({"id": pid, "kind": kind, **parse_ld(ld.get("text") or "")})
        projects.append({
            "path": rel,
            "purpose": purpose,
            "sha256": sha256(path),
            "size": path.stat().st_size,
            "programs": programs,
        })
        print(f"  记录 {rel}  程序 {len(programs)}", file=sys.stderr)

    data = {
        "schema": "mitsubishi-gx3-golden-multi/1",
        "recorded_at": "2026-11-27",
        "note": "冻结三类语法的实读事实。重录会接受当前解析结果为新基准，"
                "只在确认解析正确时重跑。工程被 GX Works3 保存后 SHA-256 会变，"
                "此时应重录而不是改断言。",
        "verification": {
            "reached": "read_only_project",
            "not_reached": ["native_compile", "simulation_readback", "real_machine"],
        },
        "projects": projects,
    }
    data["canonical_sha256"] = hashlib.sha256(canonical(data).encode("utf-8")).hexdigest()
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只比对，不写文件")
    args = ap.parse_args()

    data = record()
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    if args.check:
        if not FIXTURE.is_file():
            print("基准文件不存在", file=sys.stderr)
            return 4
        current = json.loads(FIXTURE.read_text(encoding="utf-8"))
        if current.get("canonical_sha256") != data["canonical_sha256"]:
            print("与现有基准不一致：", file=sys.stderr)
            print(f"  现有 {current.get('canonical_sha256')}", file=sys.stderr)
            print(f"  当前 {data['canonical_sha256']}", file=sys.stderr)
            return 4
        print("与现有基准一致", file=sys.stderr)
        return 0

    FIXTURE.write_text(text, encoding="utf-8")
    print(f"已写入 {FIXTURE}", file=sys.stderr)
    print(f"canonical_sha256 = {data['canonical_sha256']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
