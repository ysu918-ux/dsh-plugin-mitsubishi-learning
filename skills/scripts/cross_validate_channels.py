#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cross_validate_channels.py — 两条通道交叉验证：MCP（ASCII 梯形图）vs XML（官方导出）。

**能比什么、不能比什么，是实测决定的，不是设计选择。**

能比：
- **功能指令集合**。MCP 从 `[ADPRW K1 H0F ...]` 这类方括号块里提得到；XML 从
  `<instruction content="ADPRW ...">` 里提得到。两边都有，可以逐个工程对账。
- **软元件计数**。但两边口径不同——XML 能看到指令操作数（`MOV D0 D2` 的 D0/D2），
  MCP 的 ASCII 梯形图只有触点/线圈。所以**只报差异，不判对错**。
- **逐条指令序列**（加 `--sequence`）。1.25.0 起靠 `ld_to_instructions.py` 把 ASCII
  梯形图**逆向**成指令表，再与 XML 逐条比。有梯级逆向不出来时整条序列作废
  （跳过），不拿残缺序列去比。
- **逐 POU**（1.27.0 起）。`listar_programas` 只给不透明哈希 id，没有 POU 名，
  而实测三个通道的顺序**各不相同**（XML 文件顺序 / `GetPOUNames` 顺序 /
  `listar_programas` 顺序），所以位置锚点不存在，只能**按内容对齐**：
  先比指令序列（硬证据），再用接口变量名兜底（给「XML 丢了正文」或
  「MCP 逆向不出来」的那一类）。两级都定不下来就如实报「无法定名」。

不能比：
- **ASCII 里看不见的指令**。比较指令（`LD=`/`AND>`）、脉冲触点（`LDP`/`ANDP`）、
  FB/函数体内指令，在 ASCII 梯形图里根本没有可解析的文本，只有 XML 一个来源。
  1.26.0 更正：前两类其实**能**看见，是提取正则漏了（见 pitfalls 038）。

所以逐条比对是**有条件的**，条件写在输出里。凡跳过的都说明原因，不静默略过。

用法：
  python scripts/cross_validate_channels.py --xml-dir <已导出的 XML 目录>
  python scripts/cross_validate_channels.py --xml-dir <dir> --limit 5 --out result.json

退出码（**把「你要的那件事做成了没有」算进去**）：

- `0` 功能指令集合全一致；加了 `--sequence` 时，还要求**逐条比过的那部分**
  全一致、且至少有一个工程真比成了；
- `4` 两侧通道不一致，或某一侧读取失败；`--sequence` 下「有工程逐条不同」
  也算——**1.152.37 之前这里退 0**，文档写的是「4 不一致」，CI 拿 0 放行等于白跑；
  `--sequence` 一个工程都没比成（全部「比不了」）同样退 4，因为要的事没做到；
- `2` 参数/环境错误。

**「比不了」不等于「一致」**：有对象定不了名 / 序列不完整时，只要还比成了一部分，
仍退 `0`——那是**覆盖不全**，不是不一致。输出里「可比 N 个工程（另 M 个整体比不了）」
那一行就是这条边界；别只看退出码。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402

sys.dont_write_bytecode = True

try:
    from scan_instructions import call_tool, edge_contacts, parse_ld
    from ld_to_instructions import POINTER_COMMENT_RE, flatten, rungs_from_text
    from plcopen_xml import (
        BASIC_MNEMONICS,
        parse_plcopen_instructions,
        parse_plcopen_pous,
        read_text_guess,
        summarize_instructions,
        summarize_plcopen_xml,
    )
except ImportError:  # 从别的目录按路径加载时，把自己所在目录加进搜索路径
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from scan_instructions import call_tool, edge_contacts, parse_ld
    from ld_to_instructions import POINTER_COMMENT_RE, flatten, rungs_from_text
    from plcopen_xml import (
        BASIC_MNEMONICS,
        parse_plcopen_instructions,
        parse_plcopen_pous,
        read_text_guess,
        summarize_instructions,
        summarize_plcopen_xml,
    )


def clean_xml_instructions(items: list[str]) -> list[str]:
    """XML 侧的指令序列去掉注释。

    GX 会把梯形图注释写成独立的 `;*标题` 指令，也会把它粘在指令尾部
    （`DHSCS K3000 K1 Y0;*比较置位`）。ASCII 那边注释是 `//` 开头的独立行，
    所以两边都要先剥掉注释才能逐条比。
    """
    cleaned: list[str] = []
    for item in items:
        if item.startswith(";"):
            continue
        text = item.split(";*")[0].strip()
        if text:
            cleaned.append(text)
    return cleaned


def mcp_side(path: Path, timeout: int) -> dict:
    """走 MCP：列程序 → 逐程序读 LD → 提取功能指令与软元件。

    `programs_detail` 保留**逐程序**的信息（正文、梯级数、逆向序列），
    供 1.27.0 的按内容对齐用。聚合字段（`functional`/`devices`/`sequence`）
    照旧保留：功能指令集合与软元件是**整个工程**的口径，与 POU 怎么分无关。
    """
    result = {"ok": True, "error": None, "programs": 0,
              "functional": set(), "all_bracket": set(), "devices": Counter(),
              "sequence": [], "rung_total": 0, "rung_supported": 0,
              "sequence_complete": True, "reasons": Counter(),
              "programs_detail": []}
    listing = call_tool(path, "listar_programas", None, timeout)
    if not listing.get("ok"):
        result.update(ok=False, error=listing.get("error") or "listar_programas 失败")
        return result
    for line in (listing.get("text") or "").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        program_id = parts[0]
        result["programs"] += 1
        ld = call_tool(path, "leer_ld", program_id, timeout)
        if not ld.get("ok"):
            result.update(ok=False, error=ld.get("error") or "leer_ld 失败")
            continue
        body = ld.get("text") or ""
        parsed = parse_ld(body)
        # **归一化**：MCP 侧把方括号里的一切都算"指令"，包含 `[SET Y0]`/`[RST M0]`
        # 这类基本指令；XML 侧的 summarize_instructions 已按 BASIC_MNEMONICS 排除了
        # 基本指令。不做这一步，直接比集合会把"SET/RST/OUT"报成"仅 MCP 有"，
        # 那是口径差，不是通道差。第一版就是这么误报的。
        result["functional"] |= {
            item for item in parsed["instructions"] if item not in BASIC_MNEMONICS
        }
        # 脉冲触点：ASCII 用 `[↑X3]` 这种符号渲染，助记符是位置决定的
        # （`LDP`/`ANDP`/`ORP` 三者共用同一个 `↑`），所以这里只记标记 `P`/`F`，
        # 由 compare() 与 XML 侧的 LDP/ANDP/ORP 一起归一。
        result["functional"] |= edge_contacts(body)
        result["all_bracket"] |= set(parsed["instructions"])
        result["devices"].update(parsed["devices"])
        # 逐条序列：把 ASCII 逆向成指令表（做不到的梯级会被跳过并计数）
        converted = rungs_from_text(body)
        result["rung_total"] += converted["total"]
        result["rung_supported"] += converted["supported"]
        reasons = Counter()
        for rung in converted["rungs"]:
            if not rung["supported"]:
                result["reasons"][rung["reason"]] += 1
                reasons[rung["reason"]] += 1
        result["sequence"].extend(flatten(converted))
        complete = converted["supported"] == converted["total"]
        result["sequence_complete"] = result["sequence_complete"] and complete
        result["programs_detail"].append({
            "id": program_id,
            "text": body,
            "undecoded": is_undecoded(body),
            "instructions": parsed["instructions"],
            "rungs": f"{converted['supported']}/{converted['total']}",
            "complete": complete,
            "sequence": flatten(converted),
            "reasons": dict(reasons),
        })
    return result


def xml_side(xml_path: Path) -> dict:
    """走 XML：读官方导出的三菱方言 XML，提取功能指令与软元件。"""
    result = {"ok": True, "error": None, "functional": set(),
              "devices": Counter(), "body_filled": None, "body_total": None,
              "sequence": [], "pou_count": None, "pous": []}
    if not xml_path.is_file():
        result.update(ok=False, error=f"XML 不存在：{xml_path.name}")
        return result
    try:
        _, text = read_text_guess(xml_path)
    except OSError as error:
        result.update(ok=False, error=f"读 XML 失败：{error}")
        return result
    instructions = parse_plcopen_instructions(text)
    info = summarize_instructions(instructions)
    result["functional"] = set(info["functional"])
    result["devices"] = Counter(info["devices"])
    result["sequence"] = clean_xml_instructions(instructions)
    stats = summarize_plcopen_xml(text)
    result["pou_count"] = stats["pou_count"]
    for pou in parse_plcopen_pous(text):
        result["pous"].append({
            "name": pou["name"],
            "type": pou["type"],
            "empty": pou["empty"],
            "variables": pou["variables"],
            "sequence": clean_xml_instructions(pou["instructions"]),
        })
    return result


def explain(mnemonics) -> list[str]:
    """给差异归类。这些是**通道能力差**，不是谁解析错了。"""
    reasons: list[str] = []
    for name in sorted(mnemonics):
        if any(char in name for char in "=<>"):
            reason = ("比较指令：已按运算符归一（XML 的 `AND>=` ↔ ASCII 的 `[>= …]`），"
                      "仍差说明一侧确实没提取到")
        elif name in {"LDP", "LDF", "ANDP", "ANDF", "ORP", "ORF"}:
            reason = "脉冲触点：ASCII 图里用符号渲染，方括号里没有助记符"
        elif name in {"FBCALL", "FUNCALL", "FB"}:
            reason = "FB/函数调用：ASCII 只给 `[FB 名字]`，XML 展开成 FBCALL/FUNCALL + 体内指令"
        else:
            reason = "其他：多为 FB/函数体内的指令（如 EMOV、DEADD），MCP 侧不展开"
        if reason not in reasons:
            reasons.append(reason)
    return reasons


_EDGE_ALIASES = {"LDP": "P", "ANDP": "P", "ORP": "P",
                 "LDF": "F", "ANDF": "F", "ORF": "F"}


def strip_compare_prefix(name: str) -> str:
    """XML 侧的 `AND>=`/`LD<=`/`LDE=` 归一成基础运算符 `>=`/`<=`/`=`。

    ASCII 梯形图里比较触点只写 `[>= D1 K2]`，**前缀（`AND`/`LD`/`OR`）由位置决定**，
    本来就看不出来。不归一化就会把同一个东西报成"仅 XML 有 `AND>=`"。
    """
    for prefix in ("ANDE", "ORE", "LDE", "AND", "OR", "LD"):
        if name.startswith(prefix):
            rest = name[len(prefix):]
            if rest in ("<>", ">=", "<=", "=", ">", "<"):
                return rest
    # 浮点比较触点：ASCII 写 `[E<= X E3]`，XML 写 `LDE<=`，两边都归到运算符
    if name.startswith("E") and name[1:] in ("<>", ">=", "<=", "=", ">", "<"):
        return name[1:]
    return name


def normalize_functional(name: str) -> str:
    """功能指令集合的归一：比较前缀 + 脉冲触点。

    脉冲触点的助记符 `LDP`/`ANDP`/`ORP` 只差位置，而 ASCII 里只有一个 `↑`，
    所以两边都归到 `P`（上升沿）/ `F`（下降沿）。
    """
    return _EDGE_ALIASES.get(name) or strip_compare_prefix(name)


def compare(name: str, mcp: dict, xml: dict) -> dict:
    """比功能指令集合。软元件只报差异，不判错（口径本来就不同）。

    `read_failed` 单独一个字段：**「读不到」和「两侧不一样」是两件事**。
    原来汇总只数 `ok`，于是 23 个工程全读不到时那行写「不一致 23」——
    读者会以为两侧互相矛盾，其实是同一侧根本没打开。1.152.37 实测到的。
    """
    row = {"name": name, "ok": True, "verdict": "", "notes": [],
           "read_failed": False}
    if not mcp["ok"]:
        row.update(ok=False, read_failed=True,
                   verdict=f"MCP 读取失败：{mcp['error']}")
        return row
    if not xml["ok"]:
        row.update(ok=False, read_failed=True,
                   verdict=f"XML 读取失败：{xml['error']}")
        return row

    # 比较指令归一：XML 的 `AND>=` 与 ASCII 的 `[>= …]` 是同一个东西，
    # 前缀由位置决定，ASCII 里本来就没有。不归一会把同一件事报成差异。
    mcp_set = {normalize_functional(item) for item in mcp["functional"]}
    xml_set = {normalize_functional(item) for item in xml["functional"]}
    only_mcp = mcp_set - xml_set
    only_xml = xml_set - mcp_set
    row["mcp_functional"] = sorted(mcp_set)
    row["xml_functional"] = sorted(xml_set)
    row["only_mcp"] = sorted(only_mcp)
    row["only_xml"] = sorted(only_xml)
    row["mcp_devices"] = dict(sorted(mcp["devices"].items()))
    row["xml_devices"] = dict(sorted(xml["devices"].items()))
    row["programs"] = mcp["programs"]

    if only_mcp or only_xml:
        row.update(ok=False,
                   verdict=f"功能指令不一致：仅 MCP {sorted(only_mcp) or '无'}；"
                           f"仅 XML {sorted(only_xml) or '无'}")
        row["notes"].extend(explain(only_mcp | only_xml))
        return row

    row["verdict"] = f"功能指令 {len(mcp_set)} 种全一致"
    # 报**归一后**的条数，那才是真正逐项比过的集合。原来写的是
    # `len(mcp["functional"])`——归一前的原始名数：`LDP`/`ANDP`/`ORP` 三者归成
    # 一个 `P`，`AND>=`/`LD>=` 归成一个 `>=`，所以「N 种」会比实际比过的多。
    # 一句话里两个数（说的是 N，比的是 M）就是在拿真话让人相信更大的范围。
    collapsed = len(mcp["functional"]) - len(mcp_set)
    if collapsed:
        row["notes"].append(
            f"MCP 侧原始名 {len(mcp['functional'])} 个、归一后 {len(mcp_set)} 个"
            f"（脉冲触点/比较前缀按位置归一）——上面报的是**归一后**、也就是"
            f"真正逐项比过的条数")
    # 软元件：XML 一般更多（能看到指令操作数），只记差异
    more_in_xml = {
        key: xml["devices"].get(key, 0) - mcp["devices"].get(key, 0)
        for key in set(xml["devices"]) | set(mcp["devices"])
        if xml["devices"].get(key, 0) != mcp["devices"].get(key, 0)
    }
    if more_in_xml:
        row["notes"].append(
            "软元件计数有差异（XML 含指令操作数，口径不同）："
            + ", ".join(f"{k}{v:+d}" for k, v in sorted(more_in_xml.items()))
        )
    return row


_SFC_ALIAS_RE = re.compile(r"\bSfc([A-Z]{1,2}\d+)")
_HEX_CONST_RE = re.compile(r"\bH0+([0-9A-F]+)\b")
# 实数常量：`E3.141593`。前后都卡边界，避免把 FB 引脚（`三角函数.EN`）当常量。
_FLOAT_LITERAL_RE = re.compile(r"(?<![A-Za-z0-9_.])E([-+]?\d+\.\d+(?:[eE][-+]?\d+)?)(?![0-9A-Za-z_.])")


def _short_float(match: re.Match) -> str:
    """把实数常量压成 6 位有效数字——**这是 ASCII 渲染的精度**，不是我们截的。

    1.27.0 实测：XML 里是 `DEDIV E3.141593 E180 …`，MCP 的 ASCII 梯形图渲染成
    `DEDIV E3.14159 E180 …`。少的那一位不是通道差异，是 ASCII 图形界面的显示
    精度（`%.6g`）。不归一，`三角函数` 这种用圆周率的 POU 永远差一条。
    """
    try:
        return "E" + f"{float(match.group(1)):.6g}"
    except ValueError:
        return match.group(0)


def normalize_instruction(text: str) -> str:
    """把两通道对同一个东西的两种写法归一。

    全库实测出来的纯渲染差异（同一台设备的两种叫法，不是逻辑差异）：

    - SFC 软元件：MCP 写 `SfcS0`，XML 写 `S0`；
    - 十六进制常量：MCP 写 `HF`，XML 写 `H0F`（带前导零）；
    - 实数常量精度：MCP 写 `E3.14159`，XML 写 `E3.141593`（6 位 vs 7 位有效数字）。

    指针标号（MCP 只在注释行 `// P0` 里出现，XML 是独立指令 `P0`）**不归一**：
    注释是用户可写的自由文本，拿它推断指令等于猜。
    """
    text = _SFC_ALIAS_RE.sub(r"\1", text)
    text = _HEX_CONST_RE.sub(r"H\1", text)
    return _FLOAT_LITERAL_RE.sub(_short_float, text)


def _without_labels(sequence: list[str]) -> list[str]:
    """剔除指针 / 中断标号（`P0`、`I2`）。

    ASCII 把标号渲染成 POU 标题注释，设了标题就彻底看不见——所以 MCP 侧会少这几行，
    XML 侧是独立指令。比对齐和比序列都要按这个口径归一，否则同一个 POU 会被判成
    「两边各有一个、内容还都不一样」。
    """
    return [item for item in sequence if not POINTER_COMMENT_RE.match(item)]


def _boundary_re(name: str) -> re.Pattern:
    """按标识符边界匹配一个名字，避免 `FUN启动1` 命中 `FUN启动10`。"""
    return re.compile(r"(?<![0-9A-Za-z_])" + re.escape(name) + r"(?![0-9A-Za-z_])")


# FB/函数调用在两条通道里的两种形态：
# - MCP：`FB 三角函数  instancia 三角函数`（只有一行，体内指令一条都不给）
# - XML：`FUNCALL 三角函数` / `FBCALL 名字`，后面还跟着 `EN IN:BOOL` 这类接口行
# 只要一侧出现调用，两侧就不可能逐条相等——那是**通道不展开**，不是逻辑不同。
_FB_CALL_RE = re.compile(r"^(?:FB\s|FBCALL\b|FUNCALL\b)|instancia\b")


def has_fb_call(items: list[str]) -> bool:
    return any(_FB_CALL_RE.search(item) for item in items)


# MCP 对整段渲染失败的程序只给一行占位符：`(bloque 'funcs' sin decodificar)`
# （"块 'funcs' 未解码"）。**这不是"程序是空的"**——`三菱子程序调用-FUN` 的
# `ProgPou` 在 XML 里有 18 条指令，MCP 一条都不给。交叉验证必须把它和
# 「真的没有内容」分开报，否则「MCP 看不见 FB 体」这种结论又会扩散一次。
_UNDECODED_RE = re.compile(r"\(bloque .* sin decodificar\)")


def is_undecoded(text: str) -> bool:
    return bool(_UNDECODED_RE.search(text))


def align_pous(mcp: dict, xml: dict) -> dict:
    """把 MCP 的程序与 XML 的 POU 对上——**按内容，不按位置**。

    1.27.0 实测「三个通道三种顺序」，位置锚点根本不存在：

    | 通道 | `三菱子程序调用-FUN` 的顺序 |
    | --- | --- |
    | XML 文件 | `起保停` / `三角函数` / `ProgPou` |
    | `GetPOUNames` | `ProgPou` / `起保停` / `三角函数` |
    | `listar_programas` | `起保停` 的体 / `ProgPou`（`(bloque 'funcs' sin decodificar)`）/ `三角函数` |

    所以只能用内容对齐。两级锚点，从硬到软：

    1. **指令序列完全相等**——把 ASCII 逆向成指令表后与 XML 的 POU 逐条比。
       这是硬证据：能唯一相等就一定是同一个 POU。
    2. **接口变量名全部命中**——函数 POU 的梯形图拿接口变量名当操作数
       （`[FUN启动1]`），XML 的 `<variable name="FUN启动1">` 也读得到。
       用在两种场合：MCP 侧逆向不出来（如整段被渲染成 `(bloque 'funcs' sin
       decodificar)`），或 XML 侧正文丢了（`起保停` 的 `<bodyMLD />` 是空的）。

    两级都定不下来就**如实报「无法定名」**，不猜。返回的 `pairs` 是
    `{MCP 程序下标: XML POU 下标}`，`unmatched_programs` / `unmatched_pous` 记剩下的。
    """
    programs = mcp.get("programs_detail") or []
    pous = xml.get("pous") or []
    pairs: dict[int, dict] = {}
    used_pous: set[int] = set()

    def record(program_index: int, pou_index: int, how: str) -> None:
        pairs[program_index] = {"pou": pou_index, "how": how}
        used_pous.add(pou_index)

    # 一级：指令序列完全相等（且唯一）
    #
    # **先剔除指针标号再比**：GX 把 `P0`/`P1` 渲染成 POU 标题注释（设了标题就只剩
    # `// [Title]工位一`），MCP 侧因此少这两行。`sequence_check` 早就按这个口径归一，
    # `align_pous` 之前漏了——`三菱子程序` 的两个 POU 内容完全一样却配不上，被报成
    # 「仅 XML 1 + 仅 MCP 1」，等于同一个 POU 输出两遍。
    for program_index, program in enumerate(programs):
        if not program["complete"] or not program["sequence"]:
            continue
        left = _without_labels([normalize_instruction(item)
                                for item in program["sequence"]])
        hits = [
            pou_index for pou_index, pou in enumerate(pous)
            if pou_index not in used_pous
            and _without_labels([normalize_instruction(item)
                                 for item in pou["sequence"]]) == left
        ]
        if len(hits) == 1:
            dropped = len(pous[hits[0]]["sequence"]) - len(left)
            suffix = f"，剔除 {dropped} 个指针标号" if dropped else ""
            record(program_index, hits[0], f"指令序列相等（{len(left)} 条{suffix}）")

    # 二级：接口变量名命中，且得分唯一最高
    for program_index, program in enumerate(programs):
        if program_index in pairs:
            continue
        text = program["text"]
        # **门槛分档**，理由是可核对的风险差：
        # - 普通程序要求**全部**变量命中（1.0）。命中一半就认，误配的代价是
        #   把两个不同 POU 的序列拿来比，会凭空报出「不同」。
        # - 含 FB 实例调用的程序（`instancia`）放宽到 0.5：这类程序本来
        #   就「比不了」（MCP 只渲染调用行，不展开体内指令），定错名字也不会
        #   产生假的「不同」，而**定对**名字能把「无法定名」变成「是哪个 POU」。
        #   实测 `我的程序/二元一次方程`：ProgPou 声明了 2 个变量，MCP 只看得见
        #   其中 1 个（另一个只在 XML 展开里出现），1.0 的门槛会白丢这个 POU。
        required = 0.5 if "instancia" in text else 1.0
        scores = []
        for pou_index, pou in enumerate(pous):
            if pou_index in used_pous or not pou["variables"]:
                continue
            hit = sum(1 for name in pou["variables"] if _boundary_re(name).search(text))
            if hit:
                scores.append((hit / len(pou["variables"]), hit, pou_index))
        scores.sort(reverse=True)
        if not scores:
            continue
        best = scores[0]
        runner_up = scores[1] if len(scores) > 1 else None
        if best[0] < required:                 # 达不到门槛，不猜
            continue
        if runner_up and runner_up[:2] == best[:2]:   # 并列第一 → 认不出，不猜
            continue
        how = (f"接口变量名{'全部' if best[0] >= 1.0 else ''}命中"
               f"（{best[1]}/{len(pous[best[2]]['variables'])}）")
        if best[0] < 1.0:
            how += "，FB 调用程序放宽到半数"
        record(program_index, best[2], how)

    unmatched_programs = [
        {"index": index, "id": program["id"], "rungs": program["rungs"],
         "complete": program["complete"],
         "undecoded": program.get("undecoded", False),
         "reasons": program["reasons"],
         # `read_project.py` 要用它输出「MCP 有、XML 没有」的 POU，别在那边再查一遍。
         "sequence": list(program["sequence"])}
        for index, program in enumerate(programs) if index not in pairs
    ]
    unmatched_pous = [
        {"index": index, "name": pou["name"], "empty": pou["empty"],
         "instructions": len(pou["sequence"])}
        for index, pou in enumerate(pous) if index not in used_pous
    ]
    return {"pairs": pairs, "unmatched_programs": unmatched_programs,
            "unmatched_pous": unmatched_pous}


def sequence_check(mcp: dict, xml: dict) -> dict:
    """逐条序列比对——按内容对齐后**逐 POU** 比。

    1.26.0 及以前：只有「单程序 + 单 POU」才敢比，多 POU 一律跳过。1.27.0 起
    先用 `align_pous` 把程序与 POU 对上，能对上的逐个比，对不上的如实列出来。

    `sequence_ok` 的三态含义（统计口径靠它，不能含糊）：

    - `True`：**全部**程序与 POU 都对上且逐条一致（无遗留）；
    - `False`：至少有一对逐条不同；
    - `None`：有 POU 无法定名或序列不完整，**覆盖面不全，不下结论**。
    """
    programs = mcp.get("programs_detail") or []
    pous = xml.get("pous") or []
    info: dict = {"rungs": f"{mcp['rung_supported']}/{mcp['rung_total']}",
                  "pous": []}

    # 单程序单 POU：老路径，输出最直白（也保证 1.26.0 的既有结论不变）
    if mcp["programs"] == 1 and xml.get("pou_count") == 1:
        if not mcp["sequence_complete"]:
            info["sequence"] = "跳过（有梯级无法逆向，序列不完整）"
            info["sequence_ok"] = None
            return info
        left = [normalize_instruction(item) for item in mcp["sequence"]]
        right = [normalize_instruction(item) for item in xml["sequence"]]
        if left == right:
            info["sequence"] = (f"逐条一致（{len(left)} 条，已归一 `Sfc` 前缀、"
                                f"十六进制前导零、实数精度）")
            info["sequence_ok"] = True
            return info
        limit = min(len(left), len(right))
        index = next((i for i in range(limit) if left[i] != right[i]), limit)
        # 指针标号单独认：ASCII 把 `P0` 渲染成 POU 标题注释（`// [Title]工位一`），
        # 只有没设标题时才回退成 `// P0`。所以这类差异是**渲染丢字**，不是指令不同。
        labels = [item for item in right if POINTER_COMMENT_RE.match(item)]
        if labels and [item for item in right if not POINTER_COMMENT_RE.match(item)] == left:
            info["sequence"] = (f"一致（除 {len(labels)} 个指针标号 {'/'.join(labels)}："
                                f"ASCII 渲染成 POU 标题注释，XML 是独立指令）")
            info["sequence_ok"] = True
            return info
        if has_fb_call(left) or has_fb_call(right):
            info["sequence"] = (f"比不了（含 FB/函数调用：MCP {len(left)} 条 / "
                                f"XML {len(right)} 条，两侧展开方式不同）")
            info["sequence_ok"] = None
            return info
        info["sequence"] = (
            f"第 {index + 1} 条起不同：MCP {left[index:index + 1] or '（结束）'} vs "
            f"XML {right[index:index + 1] or '（结束）'}；长度 {len(left)} vs {len(right)}"
        )
        info["sequence_ok"] = False
        return info

    # 多 POU：先按内容对齐
    alignment = align_pous(mcp, xml)
    pairs = alignment["pairs"]
    differ = 0
    same = 0
    skipped = 0
    for program_index, link in sorted(pairs.items()):
        program = programs[program_index]
        pou = pous[link["pou"]]
        left = [normalize_instruction(item) for item in program["sequence"]]
        right = [normalize_instruction(item) for item in pou["sequence"]]
        detail = {"name": pou["name"], "id": program["id"], "how": link["how"],
                  "mcp": len(left), "xml": len(right)}
        # **空对空不算一致**：MCP 侧逆向不出、XML 侧正文为空时两边都是 0 条，
        # 相等是巧合不是证据。1.27.0 第一版就把 `起保停` 报成了「一致」。
        if not program["complete"]:
            detail["ok"] = None
            detail["why"] = (f"MCP 该程序只有 {program['rungs']} 梯级可逆向，"
                             f"无法逐条比")
            skipped += 1
        elif not left and not right:
            detail["ok"] = None
            detail["why"] = "两边都没有可比内容（MCP 无指令 / XML 正文为空）"
            skipped += 1
        elif not right:
            # **一边空、一边有内容，不是序列不同**。1.27.0 实测 `起保停`：
            # MCP 能读出梯形图，XML 的 `<bodyMLD />` 是空的——导出丢了正文。
            # 报成「不同」等于把通道丢内容说成逻辑不一致。
            detail["ok"] = None
            detail["why"] = f"XML 正文为空，MCP 有 {len(left)} 条（导出丢了正文）"
            skipped += 1
        elif not left:
            detail["ok"] = None
            detail["why"] = f"MCP 该程序没有可逆内容，XML 有 {len(right)} 条"
            skipped += 1
        elif left == right:
            detail["ok"] = True
            same += 1
        elif has_fb_call(program["sequence"]) or has_fb_call(pou["sequence"]):
            # `三菱FB`/`三角函数` 两个工程的主程序就一个 FB 实例调用：MCP 渲染成
            # `FB 三角函数  instancia 三角函数` 一行，XML 展开成 18 条（含接口行）。
            # 差的是**展开方式**，不是逻辑——报「不同」等于诬告通道。
            detail["ok"] = None
            detail["why"] = (f"含 FB/函数调用：MCP 只给调用行（{len(left)} 条），"
                             f"XML 展开成 {len(right)} 条，逐条比不成立")
            skipped += 1
        else:
            detail["ok"] = False
            differ += 1
            limit = min(len(left), len(right))
            index = next((i for i in range(limit) if left[i] != right[i]), limit)
            detail["first_diff"] = index + 1
            detail["mcp_at"] = left[index:index + 1]
            detail["xml_at"] = right[index:index + 1]
        info["pous"].append(detail)

    info["unmatched_programs"] = alignment["unmatched_programs"]
    info["unmatched_pous"] = alignment["unmatched_pous"]

    parts = []
    if same:
        parts.append(f"{same} 个 POU 逐条一致")
    if differ:
        parts.append(f"{differ} 个不同")
    if skipped:
        parts.append(f"{skipped} 个定名了但比不了")
    if alignment["unmatched_programs"]:
        parts.append(f"{len(alignment['unmatched_programs'])} 个程序无法定名")
    if alignment["unmatched_pous"]:
        parts.append(f"{len(alignment['unmatched_pous'])} 个 POU 没被对上")
    info["sequence"] = "；".join(parts) or "无可比对象"

    if differ:
        info["sequence_ok"] = False
    elif alignment["unmatched_programs"] or alignment["unmatched_pous"] or skipped:
        info["sequence_ok"] = None
    elif same:
        info["sequence_ok"] = True
    else:
        info["sequence_ok"] = None
    return info


def exit_code(rows: list[dict], sequence: bool) -> int:
    """算退出码。**单独成函数，是因为它曾经在「说了不算」上出错。**

    1.152.37 之前只有一行 `return 0 if agreed == len(rows) else 4`，`agreed` 只数
    功能指令集合。于是 `--sequence` 报出「1 个不同」时，退出码仍是 `0`——而
    `scripts/README.md` 的 `4` 表里写的是「两侧通道不一致」。**文档、输出、退出码
    三处说的不是一件事**，CI 只看退出码，就拿到了一个假通过。

    三条规则，按顺序：

    1. 任一工程功能指令不一致或读取失败 → `4`；
    2. 没加 `--sequence` → `0`（逐条根本没比，不能拿它算账）；
    3. 加了 `--sequence`：有工程逐条不同 → `4`；**一个工程都没比成** → `4`
       （用户要的是逐条验证，一条都没验证等于命令没生效）。

    只剩「比成了一部分、那部分全一致、其余比不了」→ `0`。这是**覆盖不全**，
    不是不一致，输出里单列「另 M 个整体比不了」；把它也算成 `4` 会让门禁永久红，
    而永久红的门禁等于没有门禁。
    """
    if any(not row.get("ok") for row in rows):
        return 4
    if not sequence:
        return 0
    marks = [row.get("sequence_ok") for row in rows]
    if any(mark is False for mark in marks):
        return 4
    if not any(mark is True for mark in marks):
        return 4
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MCP 与 XML 两条通道交叉验证")
    parser.add_argument("--xml-dir", required=True, metavar="DIR",
                        help="已导出的 XML 目录（先用 gxw3_export_all32.py 导出）")
    parser.add_argument("--root", default=None, metavar="DIR",
                        help="工程库根目录（默认按环境变量或索引推断，不给就报错）")
    parser.add_argument("--limit", type=int, default=0, help="只比前 N 个工程（0=全部）")
    parser.add_argument("--timeout", type=int, default=90, help="单次 MCP 调用超时秒数")
    parser.add_argument("--out", default=None, metavar="FILE", help="把结果写成 JSON")
    parser.add_argument("--sequence", action="store_true",
                        help="额外做逐条序列比对（把 ASCII 逆向成指令表；只对单 POU 工程成立）")
    version_info.add_version_argument(parser, "cross_validate_channels.py")
    args = parser.parse_args()

    xml_dir = Path(args.xml_dir)
    if not xml_dir.is_dir():
        print(f"FAIL：XML 目录不存在 {xml_dir}")
        return 2
    if not args.root:
        print("FAIL：必须给 --root <工程库根目录>")
        return 2
    root = Path(args.root)
    if not root.is_dir():
        print(f"FAIL：工程库目录不存在 {root}")
        return 2

    projects = sorted(root.rglob("*.gx3"))
    if args.limit:
        projects = projects[: args.limit]
    if not projects:
        print(f"FAIL：{root} 下没找到 .gx3")
        return 2

    rows = []
    for index, path in enumerate(projects, 1):
        rel = path.relative_to(root).as_posix()
        xml_path = xml_dir / f"{path.stem}.xml"
        print(f"[{index}/{len(projects)}] {rel}", file=sys.stderr)
        mcp = mcp_side(path, args.timeout)
        xml = xml_side(xml_path)
        row = compare(path.stem, mcp, xml)
        row["path"] = rel
        if args.sequence:
            row.update(sequence_check(mcp, xml))
            row["unsupported_reasons"] = dict(mcp["reasons"])
        rows.append(row)
        flag = "OK  " if row["ok"] else "DIFF"
        print(f"  [{flag}] {row['verdict']}", file=sys.stderr)
        if args.sequence:
            mark = {True: "一致", False: "不同", None: "—"}[row.get("sequence_ok")]
            print(f"         序列 {mark}｜梯级可逆向 {row.get('rungs')}｜{row.get('sequence')}",
                  file=sys.stderr)
            for pou in row.get("pous") or []:
                if pou["ok"] is None:
                    mark = f"比不了（{pou['why']}）"
                elif pou["ok"]:
                    mark = "一致"
                else:
                    mark = (f"不同（第 {pou['first_diff']} 条：MCP {pou['mcp_at']} "
                            f"vs XML {pou['xml_at']}）")
                print(f"           · {pou['name'] or '（无名）'}：{mark}"
                      f"｜MCP {pou['mcp']} / XML {pou['xml']} 条｜{pou['how']}",
                      file=sys.stderr)
            for item in row.get("unmatched_programs") or []:
                if item.get("undecoded"):
                    why = "整段被渲染成 `(bloque … sin decodificar)`，没有任何内容可比"
                elif item["reasons"]:
                    why = "逆向不出：" + "；".join(item["reasons"])
                else:
                    why = f"梯级 {item['rungs']} 可逆向，但内容对不上任何 POU"
                print(f"           · 程序 {item['id'][:8]} 无法定名（{why}）",
                      file=sys.stderr)
            for item in row.get("unmatched_pous") or []:
                why = "XML 正文为空" if item["empty"] else f"{item['instructions']} 条指令"
                print(f"           · POU {item['name'] or '（无名）'} 没被对上（{why}）",
                      file=sys.stderr)
        for note in row.get("notes", []):
            print(f"         {note}", file=sys.stderr)

    agreed = sum(1 for r in rows if r["ok"])
    # **三分类，不是两分类**：读取失败既不是「一致」也不是「不一致」。
    read_failed = sum(1 for r in rows if r.get("read_failed"))
    print()
    line = f"工程 {len(rows)} 个 ｜ 功能指令集合一致 {agreed} ｜ 不一致 {len(rows) - agreed - read_failed}"
    if read_failed:
        line += f" ｜ 读取失败 {read_failed}"
    print(line)
    if read_failed:
        print(f"  （读取失败的 {read_failed} 个**没有参与**「一致/不一致」判断——"
              f"那是没读到，不是两侧矛盾；原因见每个工程那行的 `[DIFF]` 后面）")
    print()
    if args.sequence:
        done = [r for r in rows if r.get("sequence_ok") is not None]
        same = sum(1 for r in done if r["sequence_ok"])
        rungs_total = sum(int(str(r.get("rungs", "0/0")).split("/")[1]) for r in rows)
        rungs_ok = sum(int(str(r.get("rungs", "0/0")).split("/")[0]) for r in rows)
        print()
        # 「另 M 个整体比不了」必须写在同一行：只报「可比 3 个、全一致」会让
        # 20 个没比成的工程凭空消失，退出码又恰好是 0。
        print(f"逐条序列：可比 {len(done)} 个工程 ｜ 完全一致 {same} ｜ 不同 {len(done) - same}"
              f" ｜ 另 {len(rows) - len(done)} 个整体比不了（覆盖不全，不参与结论）")
        # 逐 POU 的口径单独报：工程级「一致」和 POU 级「一致」不是一回事，
        # 多 POU 工程只要有一个 POU 定不下来，工程级就只能是「—」。
        pou_same = sum(1 for r in rows for p in (r.get("pous") or []) if p["ok"] is True)
        pou_diff = sum(1 for r in rows for p in (r.get("pous") or []) if p["ok"] is False)
        pou_skip = sum(1 for r in rows for p in (r.get("pous") or []) if p["ok"] is None)
        unnamed = sum(len(r.get("unmatched_programs") or []) for r in rows)
        orphan = sum(len(r.get("unmatched_pous") or []) for r in rows)
        print(f"逐 POU：已按内容定名 {pou_same + pou_diff + pou_skip} 个"
              f"（逐条一致 {pou_same} ｜ 不同 {pou_diff} ｜ 定名但比不了 {pou_skip}）｜"
              f"程序无法定名 {unnamed} 个 ｜ POU 没被对上 {orphan} 个")
        print(f"梯级逆向覆盖率：{rungs_ok}/{rungs_total} 条梯级能逆向成指令"
              f"（{rungs_ok * 100 // max(rungs_total, 1)}%）")
        # 逆向不出来的形态分布：只说覆盖率不说卡在哪，等于把缺口藏起来
        blocked: Counter = Counter()
        for row in rows:
            blocked.update(row.get("unsupported_reasons") or {})
        if blocked:
            print(f"逆向不出来的 {sum(blocked.values())} 条梯级，形态分布：")
            for reason, count in blocked.most_common():
                print(f"  {count:3d} × {reason}")
        print()
    print("**口径与限制（实测，不是没做）**：")
    print("- 逐 POU：`listar_programas` 只给不透明哈希 id，没有 POU 名；实测三个通道"
          "顺序各不相同，所以按内容对齐（指令序列 → 接口变量名），定不下来的报「无法定名」")
    if args.sequence:
        print("- 逐条指令：靠 `ld_to_instructions.py` 把 ASCII 逆向成指令表；"
              "多分支点/嵌套支路/支路内触点+指令混排会报 unsupported 并跳过")
    else:
        print("- 逐条指令：默认不做；加 `--sequence` 才会逆向")
    print("- 退出码按**做成了没有**算：功能指令不一致 / `--sequence` 有「不同」或"
          "一个都没比成 → `4`；「比不了」只是覆盖不全，仍 `0`，看上面那行计数")
    print()

    if args.out:
        Path(args.out).write_text(
            json.dumps({"rows": rows, "agreed": agreed, "total": len(rows),
                        "differ": len(rows) - agreed - read_failed,
                        "read_failed": read_failed,
                        "exit_code": exit_code(rows, args.sequence)},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"结果已写入 {args.out}")

    return exit_code(rows, args.sequence)


if __name__ == "__main__":
    raise SystemExit(main())
