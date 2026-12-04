#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_instructions.py — 资料库「工程 ↔ 指令/软元件」对照（只读）。

对每个 .gx3 先取程序清单，再逐个程序读梯形图文本，从中提取：
  - 功能指令助记符（[ADPRW K1 ...]、[FB 名 ...]）
  - 触点/线圈里的软元件类型（X/Y/M/D/T/C/SM/SD/ZR ...）
  - 梯级数

只读：不写工程、不改资料库。读取前后核 SHA-256。

用法：
  python scan_instructions.py --out references/library-instructions.md
  python scan_instructions.py --json
  python scan_instructions.py --root D:/PLC/GXwrok --timeout 60

退出码：0 全部成功；3 有工程失败；2 根目录不存在。

口径提醒：本脚本读到的是第三方解析器（gx3-mcp）输出的 ASCII 梯形图，
属**验证层第 5 层**。指令助记符来自文本正则，不代表编译通过或程序正确；
FB 只记录块名，不展开内部实现。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

DEFAULT_ROOT = "D:/PLC/GXwrok"
CLI = Path(__file__).resolve().parent / "mitsubishi_mcp_cli.py"
CONTAINER = Path(__file__).resolve().parent / "gx3_container.py"

try:
    from plcopen_xml import (
        parse_plcopen_instructions,
        read_text_guess,
        summarize_instructions,
        summarize_plcopen_xml,
    )
except ImportError:  # 从别的目录按路径加载时，把自己所在目录加进搜索路径
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from plcopen_xml import (
        parse_plcopen_instructions,
        read_text_guess,
        summarize_instructions,
        summarize_plcopen_xml,
    )

# [ADPRW K1 HF K0 K8 X0 M0] / [FB 三角函数 instancia ...]
# 方括号里的助记符。比较触点（`[>= D1 K2]`）以运算符开头，`[A-Z]` 匹配不到——
# 1.24.0 曾据此断言"MCP 看不见比较指令"，其实是这里漏了，不是通道没有。
RE_INSTR = re.compile(
    r"\[((?:[A-Z][A-Z0-9]{1,7}"
    r"|E<>|E>=|E<=|E=|E>|E<"      # 浮点比较：`[E<= X E3]`
    r"|<>|>=|<=|=|>|<))\s"       # 整数比较：`[>= D1 K2]`
)
# [X0] [/X1] [SM8000] —— 常开/常闭触点
# 脉冲触点：`[↑X3]` 上升沿、`[↓X3]` 下降沿。方括号里明明有箭头，
# 1.24.0 却断言"MCP 看不见脉冲触点"——又是提取正则漏了，不是通道没有。
RE_EDGE = re.compile(r"\[([↑↓])[^\]]*\]")
RE_CONTACT = re.compile(r"\[/?((?:SM|SD|ZR|X|Y|M|L|B|F|S|V|Z|T|C|D|W|R)[0-9A-F]+)\]")
# (Y0) (三角函数.EN) —— 线圈/输出
RE_COIL = re.compile(r"\(([^)]+)\)")
# R1 / R2 … 梯级号
RE_RUNG = re.compile(r"^R(\d+)\s", re.M)
# 软元件前缀，长前缀优先
DEV_PREFIX = ("SM", "SD", "ZR", "X", "Y", "M", "L", "B", "F", "S", "V", "Z", "T", "C", "D", "W", "R")
RE_DEVICE = re.compile(
    r"^(?:" + "|".join(DEV_PREFIX) + r")[0-9A-F]+$"
)
# 助记符必须先于软元件判定救回来：`MC` 拼起来正好是「M 软元件 + 十六进制 C」，
# `LD` 是「L + D」、`FB` 是「F + B」、`MEF` 是「M + EF」，全都会被 RE_DEVICE 吃掉。
# 1.23.0 交叉验证时发现 MC 被静默丢弃，导致反查表漏掉两个主控工程。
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


def call_tool(path: Path, tool: str, program: str | None, timeout: int) -> dict:
    cmd = [
        sys.executable, "-B", str(CLI), "gx3-read",
        "--file", str(path), "--tool", tool, "--timeout", str(timeout),
    ]
    if program:
        cmd += ["--program", program]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=timeout + 30, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "子进程超时"}
    raw = (proc.stdout or "").strip()
    if not raw:
        return {"ok": False, "error": f"无输出 exit={proc.returncode}"}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "error": "输出不是 JSON"}
    if not data.get("ok"):
        return {"ok": False, "error": str(data.get("error") or data.get("text"))[:160]}
    data["_integrity_ok"] = bool((data.get("integrity") or {}).get("unchanged"))
    return data


def device_kind(token: str) -> str | None:
    for pre in DEV_PREFIX:
        if token.startswith(pre) and token[len(pre):] and all(
            c in "0123456789ABCDEF" for c in token[len(pre):]
        ):
            return pre
    return None


def edge_contacts(text: str) -> set[str]:
    """脉冲触点标记：`[↑X3]` → `P`，`[↓X3]` → `F`。

    **不放进 `parse_ld` 的返回**：那个结构被 golden 的 canonical sha 钉着，
    多一个字段就要重录 6 项 golden。这个信息只有交叉验证用得上。
    """
    return {"P" if m.group(1) == "↑" else "F" for m in RE_EDGE.finditer(text)}


def parse_ld(text: str) -> dict:
    instructions: set[str] = set()
    devices: dict[str, int] = {}
    fb_blocks: set[str] = set()
    rungs = len(RE_RUNG.findall(text)) or (1 if "[END]" in text else 0)

    for m in RE_INSTR.finditer(text):
        op = m.group(1)
        if op == "FB":
            fb = re.search(r"\[FB\s+(\S+)", text)
            if fb:
                fb_blocks.add(fb.group(1))
            instructions.add("FB")
        elif op in MNEMONIC_GUARD or not RE_DEVICE.match(op):
            instructions.add(op)

    for m in RE_CONTACT.finditer(text):
        kind = device_kind(m.group(1))
        if kind:
            devices[kind] = devices.get(kind, 0) + 1

    for m in RE_COIL.finditer(text):
        head = m.group(1).split(".")[0]
        kind = device_kind(head)
        if kind:
            devices[kind] = devices.get(kind, 0) + 1

    return {
        "rungs": rungs,
        "end_present": "[END]" in text,
        "instructions": sorted(instructions),
        "fb_blocks": sorted(fb_blocks),
        "devices": dict(sorted(devices.items())),
    }


def rows_from_xml(xml_dir: Path) -> list[dict]:
    """从已导出的 PLCopen XML 目录构建行结构（离线）。

    这条路**不调 MCP、不加载 DLL、不打开工程**，只是读磁盘上的 XML，
    所以很快；代价是需要先用 `gxw3_open_probe32.py --export-xml` 导出一次
    （每个工程要开一次 GX，5~11 秒）。适合"导出一次、反复分析"。

    与 MCP 通道的两个口径差异，必须记住：
    - **软元件更多**：XML 能看到指令操作数（`ADPRW ... X0 M0`、`MOV D0 D2`），
      MCP 的 LD 文本只能看到触点/线圈。
    - **没有梯级数**：XML 是扁平指令表，没有 rungs 概念，这里置 None。
    """
    rows = []
    for path in sorted(xml_dir.glob("*.xml")):
        _, text = read_text_guess(path)
        stats = summarize_plcopen_xml(text)
        info = summarize_instructions(parse_plcopen_instructions(text))
        row = {
            "path": path.name,
            "name": path.stem,
            "dir": xml_dir.as_posix(),
            "size": path.stat().st_size,
            "sha256": sha256(path),
            "source": "xml",
            "ok": True,
            "error": None,
            "programs": [
                {"id": None, "kind": "LD", "ok": True, "pou": pou}
                for pou in stats["pou_names"]
            ],
            "rungs": None,
            "instructions": info["functional"],
            "fb_blocks": [],
            "devices": info["devices"],
            "body_filled": stats["body_filled"],
            "body_total": stats["body_total"],
        }
        if stats["body_filled"] == 0:
            # 未转换工程：导出返回 0 但正文全空，必须当失败处理
            row["ok"] = False
            row["error"] = "bodyMLD 全空（工程未转换，需 RebuildProject）"
        rows.append(row)
        ins = ",".join(row["instructions"]) or "-"
        print(f"  [{'OK' if row['ok'] else 'FAIL'}] {row['path']}  "
              f"POU {len(row['programs'])}  指令 {ins}", file=sys.stderr)
    return rows


def row_from_mcp(path: Path, rel: str, dirname: str, timeout: int) -> dict:
    """MCP 通道：`listar_programas` + 逐程序 `leer_ld`，从 ASCII 梯形图正则提取。"""
    row = {
        "path": rel, "name": path.stem,
        "dir": dirname,
        "size": path.stat().st_size, "sha256": sha256(path),
        "source": "mcp",
        "ok": True, "error": None, "programs": [],
        "rungs": 0, "instructions": set(), "fb_blocks": set(), "devices": {},
    }
    listing = call_tool(path, "listar_programas", None, timeout)
    if not listing.get("ok"):
        row.update(ok=False, error=listing.get("error"))
        return row

    for line in (listing.get("text") or "").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        pid, kind = parts[0], parts[1]
        ld = call_tool(path, "leer_ld", pid, timeout)
        if not ld.get("ok"):
            row["programs"].append({"id": pid, "kind": kind, "ok": False,
                                    "error": ld.get("error")})
            continue
        parsed = parse_ld(ld.get("text") or "")
        row["programs"].append({"id": pid, "kind": kind, "ok": True, **parsed})
        row["rungs"] += parsed["rungs"]
        row["instructions"] |= set(parsed["instructions"])
        row["fb_blocks"] |= set(parsed["fb_blocks"])
        for k, v in parsed["devices"].items():
            row["devices"][k] = row["devices"].get(k, 0) + v

    row["instructions"] = sorted(row["instructions"])
    row["fb_blocks"] = sorted(row["fb_blocks"])
    row["devices"] = dict(sorted(row["devices"].items()))
    return row


#: 容器 `kind` 里**不进指令表**的三类。规则是拿历史表反推出来的，不是猜的：
#: 现有 `references/library-instructions.md`（MCP 通道产物）里 `LD`/`AND`/`OR`/
#: `MPS`/`ANB`/`ORB`/`END` 一个都没有，而 `OUT`/`SET`/`RST`/`FEND` 都在——
#: 也就是说那条正则路径只收**功能指令与线圈**。容器通道要跟它对账，就得同口径。
CONTAINER_SKIP_KINDS = {"lct", "stack", "pointer"}

#: 容器给 `FBCALL`，MCP 的 `parse_ld` 把 FB 调用记作 `FB`。不改名两边永远对不上。
CONTAINER_RENAME = {"FBCALL": "FB"}

#: 单看 `cl` 还不够：`END` 在容器里属于 `cl`，但 MCP 路径不收它。
CONTAINER_SKIP_MNEMONICS = {"END"}


def container_instruction_name(ins: dict) -> str | None:
    """容器的一条指令 → 指令表里的名字；返回 `None` 表示这条不该进表。

    **这是两条通道唯一的对账点**，所以规则写成函数、单独测。
    """
    if ins.get("kind") in CONTAINER_SKIP_KINDS:
        return None
    name = str(ins.get("mnemonic") or "").strip().upper()
    if not name or name in CONTAINER_SKIP_MNEMONICS:
        return None
    return CONTAINER_RENAME.get(name, name)


def _container_json(*args: str, timeout: int = 180) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", str(CONTAINER), *args],
        capture_output=True, text=True, timeout=timeout,
        encoding="utf-8", errors="replace")
    raw = (proc.stdout or "").strip()
    if not raw:
        raise ValueError(f"容器无输出（exit={proc.returncode}）{(proc.stderr or '')[:120]}")
    return json.loads(raw)


def row_from_container(path: Path, rel: str, dirname: str) -> dict:
    """离线容器通道：ZIP + 内部 SQLite，不需要 MCP、不需要 GX Works3。

    ## 与另两条通道的口径差异（必须写在函数里）

    - **没有梯级数**：容器的指令表是扁平的，`rungs` 置 `None`——与 `--xml-dir`
      同口径，页面上显示 `—` 而不是 `0`（`0` 会被读成「这个工程没有梯级」）。
    - **软元件更接近 XML 那条**：容器看得到指令操作数（`MOV D0 D2` 的 `D0/D2`），
      而 MCP 的 LD 文本只能看到触点与线圈。所以同一个工程的软元件计数会**比 MCP 多**，
      这不是谁错了，是看得见的范围不同。
    - 指令表按 `CONTAINER_SKIP_KINDS` 过滤，与 MCP 那条历史表同口径。
    """
    row = {
        "path": rel, "name": path.stem,
        "dir": dirname,
        "size": path.stat().st_size, "sha256": sha256(path),
        "source": "container",
        "ok": True, "error": None, "programs": [],
        "rungs": None, "instructions": set(), "fb_blocks": set(), "devices": {},
        "mcp_error": None,
    }
    try:
        listing = _container_json("--project", str(path), "--list", "--json")
    except (ValueError, json.JSONDecodeError) as exc:
        row.update(ok=False, error=f"容器读取失败：{exc}")
        return row

    programs = listing.get("programs") or {}
    if not isinstance(programs, dict):
        row.update(ok=False, error="容器的 programs 不是 {id: {...}} 形状")
        return row

    for pid in programs:
        try:
            detail = _container_json("--project", str(path), "--program", pid, "--json")
        except (ValueError, json.JSONDecodeError) as exc:
            row["programs"].append({"id": pid, "kind": "?", "ok": False,
                                    "error": f"容器读取失败：{exc}"})
            continue
        names: set[str] = set()
        devices: dict[str, int] = {}
        fb_blocks: set[str] = set()
        for block in detail.get("blocks") or []:
            for ins in block.get("instructions") or []:
                name = container_instruction_name(ins)
                if name:
                    names.add(name)
                if name == "FB":
                    # `FBCALL 三角函数 (实例)`：第一个操作数是块名
                    ops = ins.get("operands") or []
                    if ops:
                        fb_blocks.add(str(ops[0]).split()[0])
                for op in ins.get("operands") or []:
                    kind = device_kind(str(op))
                    if kind:
                        devices[kind] = devices.get(kind, 0) + 1
        row["programs"].append({"id": pid, "kind": "LD", "ok": True})
        row["instructions"] |= names
        row["fb_blocks"] |= fb_blocks
        for k, v in devices.items():
            row["devices"][k] = row["devices"].get(k, 0) + v

    row["instructions"] = sorted(row["instructions"])
    row["fb_blocks"] = sorted(row["fb_blocks"])
    row["devices"] = dict(sorted(row["devices"].items()))
    return row


def scan(root: Path, timeout: int, channel: str = "auto") -> list[dict]:
    rows = []
    for path in sorted(root.rglob("*.gx3")):
        rel = path.relative_to(root).as_posix()
        dirname = path.parent.relative_to(root).as_posix() or "."
        row = None
        mcp_error = None
        if channel in ("auto", "mcp"):
            row = row_from_mcp(path, rel, dirname, timeout)
            if not row["ok"]:
                mcp_error = row["error"]
                if channel == "mcp":
                    rows.append(row)
                    print(f"  [FAIL] {rel}: {row['error']}", file=sys.stderr)
                    continue
        if row is None or not row["ok"]:
            # `auto`：MCP 失败才降级，但**把原因留下来**——降级吞掉原因，
            # 下次就没人知道 MCP 坏了。
            row = row_from_container(path, rel, dirname)
            row["mcp_error"] = mcp_error
        rows.append(row)
        if not row["ok"]:
            print(f"  [FAIL] {rel}: {row['error']}", file=sys.stderr)
            continue
        ins = ",".join(row["instructions"]) or "-"
        rungs = "—" if row["rungs"] is None else row["rungs"]
        print(f"  [OK] {rel}  梯级 {rungs}  指令 {ins}（{row['source']}）", file=sys.stderr)
    return rows


#: `package_check.py` C7 的门槛：参考页超过 100 行**必须**带 `## 目录`。
#: 这里抄的是同一个数，不是「大概」——生成器不产出目录时，页面长过 100 行那一刻
#: 起，本页自己印的那句「资料库变动后重跑」就变成了**一条把包弄红的指令**。
TOC_THRESHOLD = 100


def _anchor(title: str) -> str:
    """GitHub 的标题锚点规则，与 `package_check._github_anchor` 同法。

    重复实现是**有意的**：生成器不该为了排版去 import 发布自检（那会把
    `package_check` 的 `utf8_stdio()` 等副作用带进一个纯生成脚本）。代价是
    两处算法会漂——所以 `test_generated_toc_anchors_resolve` 拿
    `package_check._heading_anchors` 去解生成出来的链接，一漂就红。
    """
    text = title.strip().lower()
    text = re.sub(r"[`*_]", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff \-]", "", text)
    return text.replace(" ", "-")


def _insert_toc(lines: list[str]) -> list[str]:
    """页长超过 `TOC_THRESHOLD` 时，在第一个 `##` 前插一段 `## 目录`。

    只在**超阈值**时插：短页插目录是噪音，而 C7 的门槛也正是 100 行——
    两边同一个判据，才不会出现「生成器觉得不用、自检觉得必须有」。
    """
    if len(lines) <= TOC_THRESHOLD:
        return lines
    heads = [line[3:].strip() for line in lines
             if line.startswith("## ") and line.strip() != "## 目录"]
    if not heads:
        return lines
    first = next(i for i, line in enumerate(lines) if line.startswith("## "))
    toc = ["## 目录", ""]
    toc += [f"- [{title}](#{_anchor(title)})" for title in heads]
    toc.append("")
    return lines[:first] + toc + lines[first:]


def to_markdown(rows: list[dict], root: Path) -> str:
    total = len(rows)
    ok = sum(1 for r in rows if r["ok"])
    out: list[str] = []
    w = out.append

    w("# 资料库工程 ↔ 指令 / 软元件对照")
    w("")
    w(f"根目录 `{root.as_posix()}` ｜ 工程 **{total}** ｜ 读取成功 **{ok}**")
    w("")
    source = rows[0].get("source") if rows else "mcp"
    sources: dict[str, int] = {}
    for r in rows:
        key = r.get("source") or "?"
        sources[key] = sources.get(key, 0) + 1
    if len(sources) > 1:
        w("本轮通道：" + " ／ ".join(f"`{k}` **{v}**" for k, v in sorted(sources.items()))
          + " 个工程（`auto` 下 MCP 失败才降级到容器，**两条通道口径不同，见下**）。")
        w("")
    if source == "xml":
        w("由 `scripts/scan_instructions.py --xml-dir` 生成。数据来自 GX Works3 官方")
        w("`ExportProjectXml` 导出的 XML（`<bodyMLD>` 里的 `<instruction>` 指令表）。")
        w("**XML 是导出快照，工程变了要重新导出，不要手改本页。**")
        w("")
        w("**口径**：官方通道，**验证层第 5 层**。两个与 MCP 通道不同的地方：")
        w("① **软元件更多**——XML 能看到指令操作数（`ADPRW ... X0 M0`、`MOV D0 D2`），")
        w("MCP 的 LD 文本只能看到触点/线圈；② **没有梯级数**，XML 是扁平指令表。")
    elif source == "container":
        w("由 `scripts/scan_instructions.py --channel container` 生成。数据来自**离线容器**")
        w("（`.gx3` = ZIP + 内部 SQLite；不装 GX Works3、不调 DLL、不需要 MCP）。")
        w("**资料库变动后重跑，不要手改本页。**")
        w("")
        w("**口径**：**验证层第 5 层**（容器实读指令表）。三处与 MCP 通道不同：")
        w("① **没有梯级数**——指令表是扁平的，表里显示 `—`（不是 0）；")
        w("② **软元件更接近 XML 那条**——容器看得到指令操作数（`MOV D0 D2` 的 `D0`/`D2`），")
        w("而 MCP 的 LD 文本只能看到触点与线圈，所以同一个工程的软元件计数会比 MCP 多；")
        w("③ 触点（`LD`/`AND`/`OR`…）、栈操作（`MPS`/`ANB`…）与 `END` **不进指令表**——")
        w("这是拿 MCP 那条历史表反推出来的同口径规则（`CONTAINER_SKIP_KINDS`），")
        w("不收它们两边才对得上账。**例外**：FB 引脚电路（`fb_pin`）里的触点不在")
        w("`CONTAINER_SKIP_KINDS` 里，所以 `LD`/`LD<=` 仍会出现——那是 FB 调用块的")
        w("接线，不是本工程的独立梯级。")
        w("")
        w("**32 位指令的 `D` 前缀由容器补回，补不回的写在下面**（1.152.34）：容器存的是")
        w("基础助记符，位宽记在操作数的 `types` 里。`A32` 的由容器的")
        w("`with_width_prefix()` 补 `D`（`PLSY`→`DPLSY`、`MOV`→`DMOV`、")
        w("`HSCR`→`DHSCR`），所以本页印的是**补过之后**的写法。证据：")
        w("`三菱高速脉冲-单轴.gx3` 存的是 `DRVI K-140800 K12800 K1 M17`，")
        w("`K-140800` 超出 16 位范围，只能是 32 位形式。")
        w("但定位指令（`DRVI`/`DRVA`/`DSZR`）容器给的是 `A16`，补不回来，本页仍是 16 位")
        w("写法——**去 GX Works3 里按实际助记符搜，别拿本页当唯一依据**。")
        w("")
        w("**容器自己的命名习惯（不是 GX 界面上的助记符）**：浮点函数渲染成")
        w("`F_SIN`/`F_COS`/`F_TAN`，比较触点渲染成 `LD<=`/`AND=` 这种带逻辑前缀的形式，")
        w("FB 调用渲染成 `FBCALL`（本表已改回 `FB`）。**这几种要按 GX 里的写法搜**，")
        w("别拿 `F_SIN` 去 GX Works3 里找。")
    else:
        w("由 `scripts/scan_instructions.py` 生成。数据来自逐工程 `listar_programas` +")
        w("逐程序 `leer_ld`，从 ASCII 梯形图里用正则提取。**资料库变动后重跑，不要手改本页。**")
        w("")
        w("**口径**：属**验证层第 5 层**（第三方解析器实读 LD）。指令助记符来自文本正则，")
        w("不代表编译通过、不代表程序正确；FB 只记块名，不展开内部实现。")
    w("")

    w("## 一、指令 → 工程（按指令查例子）")
    w("")
    inv: dict[str, list[str]] = {}
    for r in rows:
        if not r["ok"]:
            continue
        for ins in r["instructions"]:
            inv.setdefault(ins, []).append(r["name"])
    if inv:
        w("| 指令 | 出现次数 | 工程 |")
        w("|---|---:|---|")
        for ins in sorted(inv, key=lambda k: (-len(inv[k]), k)):
            names = "、".join(sorted(set(inv[ins])))
            w(f"| `{ins}` | {len(inv[ins])} | {names} |")
    else:
        w("未提取到功能指令（全部为基本触点/线圈逻辑）。")
    w("")

    w("## 二、软元件类型 → 工程")
    w("")
    dev_inv: dict[str, list[str]] = {}
    for r in rows:
        if not r["ok"]:
            continue
        for k in r["devices"]:
            dev_inv.setdefault(k, []).append(r["name"])
    if dev_inv:
        w("| 软元件 | 工程数 | 工程 |")
        w("|---|---:|---|")
        for k in sorted(dev_inv, key=lambda x: (-len(dev_inv[x]), x)):
            w(f"| `{k}` | {len(dev_inv[k])} | {'、'.join(sorted(set(dev_inv[k])))} |")
    w("")

    w("## 三、逐工程明细")
    w("")
    w("| 工程 | 目录 | 程序 | 梯级 | 功能指令 | 软元件类型 |")
    w("|---|---|---:|---:|---|---|")
    for r in rows:
        if not r["ok"]:
            w(f"| {r['name']} ⚠ | `{r['dir']}` | — | — | 读取失败 | — |")
            continue
        ins = "、".join(f"`{i}`" for i in r["instructions"]) or "—"
        dev = "、".join(r["devices"]) or "—"
        rungs = "—" if r["rungs"] is None else r["rungs"]
        w(f"| {r['name']} | `{r['dir']}` | {len(r['programs'])} | {rungs} | {ins} | {dev} |")
    w("")

    w("## 四、教学视角：这批工程的覆盖度")
    w("")
    covered = sorted(inv)
    w(f"- 全库共出现 **{len(covered)}** 种功能指令：{'、'.join(f'`{c}`' for c in covered) if covered else '无'}。")
    w(f"- 软元件类型覆盖：{'、'.join(f'`{k}`' for k in sorted(dev_inv)) if dev_inv else '无'}。")
    w("- 只有基本触点/线圈的工程，适合讲**组合逻辑与自锁**；带功能指令的工程，适合讲**指令用法**。")
    w("- 想看某个工程的具体梯级，用 `gx3-read --tool leer_ld --program <id>`；程序 id 见 `library-index.md`。")
    return "\n".join(_insert_toc(out)) + "\n"


def main() -> int:
    ap = cli_fail.JsonAwareParser(description="工程 <=> 指令对照（只读）")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--xml-dir", metavar="DIR", default=None,
                    help="离线模式：读已导出的 PLCopen XML 目录，不调 MCP、不打开工程")
    ap.add_argument(
        "--channel", choices=("auto", "mcp", "container"), default="auto",
        help="读工程的通道：auto=先 MCP、失败降级到离线容器（默认）；"
             "mcp=只用 MCP，缺件就报错；container=只用离线容器（不碰 MCP，也不需要 GX Works3）。"
             "给了 --xml-dir 时本开关不生效")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=int, default=60)
    version_info.add_version_argument(ap, "scan_instructions.py")
    args = ap.parse_args()

    if args.xml_dir:
        xml_dir = Path(args.xml_dir)
        if not xml_dir.is_dir():
            return cli_fail.emit(args.json, 2, f"XML 目录不存在：{xml_dir}",
                                 {"root": xml_dir.as_posix(), "projects": []})
        print(f"离线解析 {xml_dir} …", file=sys.stderr)
        rows = rows_from_xml(xml_dir)
        if not rows:
            return cli_fail.emit(args.json, 2, f"目录里没有 .xml：{xml_dir}",
                                 {"root": xml_dir.as_posix(), "projects": []})
        root = xml_dir
    else:
        root = Path(args.root)
        if not root.is_dir():
            return cli_fail.emit(args.json, 2, f"根目录不存在：{root}",
                                 {"root": root.as_posix(), "projects": []})
        print(f"扫描 {root} …", file=sys.stderr)
        rows = scan(root, args.timeout, channel=args.channel)

    if args.json:
        payload = {"root": root.as_posix(), "projects": rows}
        failed = [r for r in rows if not r["ok"]]
        if failed:
            # 与 `scan_library.py` 同口径：整份结果照给，另加一句汇总。
            payload["error"] = f"{len(failed)} 个工程读取失败"
            payload["exit_code"] = 3
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        md = to_markdown(rows, root)
        if args.out:
            Path(args.out).write_text(md, encoding="utf-8")
            print(f"已写入 {args.out}", file=sys.stderr)
        else:
            print(md)

    failed = [r for r in rows if not r["ok"]]
    if failed:
        print(f"失败 {len(failed)} 个：", file=sys.stderr)
        for r in failed:
            print(f"  {r['path']}: {r['error']}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
