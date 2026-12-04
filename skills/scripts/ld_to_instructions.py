#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ld_to_instructions.py — 把 MCP 的 ASCII 梯形图逆向成指令序列。

**为什么需要它**：`leer_ld` 给的是图形化 ASCII（`[X0]` 触点、`(Y0)` 线圈），
而 XML 给的是明文指令（`<instruction content="LD X0">`）。两边的维度不对齐，
所以过去只能比"功能指令集合"，没法逐条比对。这个模块补上那一层。

**能做什么（全部拿 XML 真值校准过，不是猜的）**：

- 无分支的单行梯级：`|--[X0]--[Y1]--(Y0)--` → `LD X0 / AND Y1 / OUT Y0`
- **并联触点**（支路画在 `+` 左侧，`|--[Y0]--+`）：
  `LD X0 / OR Y0 / OR X4 / ANI X1 / OUT Y0`。
  各支路**右侧**的内容也按行序接在后面，不只是主链后缀
  （`三菱简易投币机` R1：`LD SM8002 / OR T0 / ZRST M0 M100 / ZRST Y0 Y100 / FMOV …`）。
- **独立输出回路**（支路画在 `+` 右侧，`+----[OUT T0 K100]--`）：
  用 `MPS`/`MRD`/`MPP` 重建，支持多级嵌套。
- **栈指令不是每条支路都发**。只有「支路会改掉逻辑结果」**且**「后面还有支路」时才恢复；
  `MPS` 打在第一条这样的支路之前（不是整组之前）。纯输出支路（`OUT`/`SET`/`RST`/
  `MOV`/`DHSCR`…）不改结果，可以夹在中间不出栈。三条真值同时印证：
  `三菱运料系统` R4（`MPS / ANI T0 / OUT Y0 / MPP / OUT T0 K100 / AND T0 / …`）、
  R5（`MPS / … / MRD / … / MPP / …`）、`三菱练习2` R6（`RST M4 / MPS / AND M5 / …`）。
- **比较触点**：`[>= D1 K2]` → `AND>= D1 K2`，`[= D0 K1]` → `AND= D0 K1`。
- `[MCR N0]` 这种只有指令没有触点的梯级：直接输出 `MCR N0`，**不补 LD**。

**明确不支持（返回 unsupported，绝不猜）**：

- 并联触点里还套着更右的分支点（`三菱简易投币机` R4 那种三层混排）
- 支路里多于一个并联触点（需要 `ANB`/`ORB`）
- 同一列只有一行画 `+`（对齐认不出，硬解会把别的行整段丢掉）
- FB 块（`[FB 名字 ...]`、`(三角函数.EN)` 这类引脚）
- 认不出的符号（`[↑X3]` 之外的箭头、未校准写法）

**已知渲染丢字（不是逆向错）**：指针标号 `P0`/中断标号 `I2` 在 ASCII 里可能完全不在——
设了 POU 标题就只剩 `// [Title]工位一`。这类差异由 `cross_validate_channels.py`
单独标成「一致（除 N 个指针标号）」，不当成序列不一致。

**为什么宁可报 unsupported 也不猜**：重建错一条指令，就会在交叉验证里产生
假的"通道不一致"，比不比对更糟。覆盖率可以低，正确率不能低。

用法：
  python scripts/ld_to_instructions.py --file ld.txt      # 单文件，逐梯级打印
  python scripts/ld_to_instructions.py --project x.gx3    # 直接读工程（内部调只读 MCP）
  from ld_to_instructions import rungs_from_text, flatten  # 供 cross_validate_channels.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

# 元素：方括号里的触点/指令，圆括号里的线圈
ELEMENT_RE = re.compile(r"\[([^\]]*)\]|\(([^)]*)\)")
RUNG_RE = re.compile(r"^R(\d+)\s")
# 指针/中断标号被 GX 渲染成注释行（`// P0`），但 XML 里是独立指令
POINTER_COMMENT_RE = re.compile(r"^[PI]\d{1,3}$")
# 软元件前缀，长前缀优先
DEV_PREFIX = ("SM", "SD", "ZR", "X", "Y", "M", "L", "B", "F", "S", "V", "Z", "T", "C", "D", "W", "R")
# 比较触点运算符，长运算符优先（`E<=` 要在 `E<` 之前、`>=` 在 `>` 之前）
COMPARE_OPS = ("E<>", "E>=", "E<=", "E=", "E>", "E<", "<>", ">=", "<=", "=", ">", "<")
# ASCII 渲染与 XML 指令名不一致的少数几个（实测，不是猜）
INSTRUCTION_ALIAS = {"ME": "MEP"}
# 这些指令不是触点，但会改掉当前逻辑结果，所以同样需要 MPS/MRD/MPP
LOGIC_INSTRUCTIONS = frozenset({"MEP", "MEF", "INV", "ANB", "ORB"})
# 基本指令：只消费逻辑结果、不参与「块」的语义。判「触点支路 vs 功能指令支路混排」
# 时要把它们排除掉——`三菱运料系统` R4 的 `+----[OUT T0 K100]-----` 就是基本指令。
_BASIC_INSTRUCTIONS = frozenset({
    "OUT", "SET", "RST", "OUTF", "SETF", "RSTF", "PLS", "PLF",
    "OUTH", "SETH", "RSTH", "NOP", "END",
})
# 触点写法：可选 `/`（常闭）、可选 `↑`/`↓`（上升/下降沿），后面接软元件
CONTACT_RE = re.compile(
    r"^(/?)([↑↓]?)(" + "|".join(DEV_PREFIX) + r")([0-9A-F]+)$"
)
# 这些助记符本身就是指令，不是软元件（与 scan_instructions 的守卫保持一致）
MNEMONIC_GUARD = frozenset({
    "MC", "MCR", "ME", "MEF", "MEP", "MPS", "MRD", "MPP",
    "LD", "LDI", "LDP", "LDF", "AND", "ANI", "ANDP", "ANDF",
    "OR", "ORI", "ORP", "ORF", "OUT", "SET", "RST", "PLS", "PLF",
    "INV", "NOP", "END", "FEND", "ANB", "ORB",
    "FB", "CALL", "RET", "SRET", "IRET", "EI", "DI", "STOP", "GOEND",
})


def classify(content: str) -> tuple[str, str] | None:
    """判断方括号里是触点还是指令。

    触点返回 `("contact", variant)`，`variant` 是 `""`/`"I"`/`"P"`/`"F"`
    （常开 / 常闭 / 上升沿 / 下降沿），**或比较运算符**（`=`/`<>`/`>`/`>=`/`<`/`<=`）。
    调用方按位置拼成 `LD`/`AND`/`OR` 家族：`LD`+`I`=`LDI`、`AND`+`>=`=`AND>=`。
    指令返回 `("instruction", 原文)`；认不出返回 `None`。
    """
    text = content.strip()
    if not text:
        return None
    compact = text.replace(" ", "")
    # 比较触点：`[>= D1 K2]` 在 XML 里是 `AND>= D1 K2`。
    # 之前只当"看不见比较指令"，其实 ASCII 里明明有，是提取正则漏了。
    for op in COMPARE_OPS:
        if compact.startswith(op):
            return ("contact", op)
    match = CONTACT_RE.match(compact)
    if match and compact not in MNEMONIC_GUARD:
        negated, edge, _prefix, _number = match.groups()
        if edge == "↑":
            variant = "F" if negated else "P"
        elif edge == "↓":
            variant = "P" if negated else "F"
        else:
            variant = "I" if negated else ""
        return ("contact", variant)
    # 先认助记符，再按点兜底。反过来（先看有没有点）会把浮点常量
    # `DEDIV E3.14159 E180 …` 当成 FB 引脚，白丢整条梯级——全库实测踩过。
    tokens = text.split()
    if not tokens:
        return None
    # 单 token 且全大写字母（如 `[RETSTL ]`、`[EI ]`）也算指令——
    # 软元件一定带数字，所以这条兜底不会把设备误判成指令。
    if (tokens[0] in MNEMONIC_GUARD or len(tokens) > 1
            or re.fullmatch(r"[A-Z]{2,}", tokens[0])):
        return ("instruction", INSTRUCTION_ALIAS.get(text, text))
    # 标签 / 变量触点：`[FUN启动1]`、`[/FUN停止1]`。函数的接口变量（BOOL）当触点用，
    # ASCII 里和 `[X0]` 长得一模一样——方括号、单 token、无空格。
    #
    # **这个 POU 没有直接真值**（`起保停` 在 XML 里 `<bodyMLD />` 是空的），
    # 依据是三条同类证据：① 全库 XML 有 12 处 `LD TRUE`，证明 `LD` 接非软元件
    # 操作数是合法的；② `LDE<= 二元一次方程_1.X的平方加X的3 E3` 证明触点类指令
    # 接变量名不需要任何转义；③ ASCII→指令表是 1:1 映射（`[X0]`→`LD X0`、
    # `(Y0)`→`OUT Y0`），形状相同就映射到同一家族。
    #
    # 带点的一律排除（`三角函数.EN` 是 FB 引脚）；数字开头的是常量。
    if (len(tokens) == 1 and "." not in tokens[0]
            and not re.match(r"^[-+]?[0-9]", tokens[0])):
        # `/` 前缀照旧是常闭（`[/FUN停止1]` → `ANI FUN停止1`）。
        return ("contact", "I" if tokens[0].startswith("/") else "")
    # 剩下的多半是 FB 引脚（`三角函数.EN`）或没校准的写法，一律不猜
    return None


# 触点助记符**不能靠字符串拼接**：`AND`+`I` 是 `ANI`（吃掉 D），不是 `ANDI`。
# 用显式表，避免这类"看起来对"的错拼。比较触点反过来，就是 `AND`+`>=` 直拼。
MNEMONIC_TABLE = {
    ("LD", ""): "LD", ("LD", "I"): "LDI", ("LD", "P"): "LDP", ("LD", "F"): "LDF",
    ("AND", ""): "AND", ("AND", "I"): "ANI", ("AND", "P"): "ANDP", ("AND", "F"): "ANDF",
    ("OR", ""): "OR", ("OR", "I"): "ORI", ("OR", "P"): "ORP", ("OR", "F"): "ORF",
}


def mnemonic(family: str, variant: str) -> str:
    """`(AND, I)` → `ANI`（查表）；`(AND, >=)` → `AND>=`（比较触点直拼）。"""
    key = (family, variant)
    return MNEMONIC_TABLE[key] if key in MNEMONIC_TABLE else family + variant


def _operand(content: str, variant: str) -> str:
    """触点内容 → 操作数。

    普通触点去掉 `/`、`↑`、`↓` 和空格（`/Y1` → `Y1`）；
    比较触点保留运算符后的原样操作数（`>= D1 K2` → `D1 K2`，空格要留）。
    """
    text = content.strip()
    if variant in ("", "I", "P", "F"):
        return text.replace(" ", "").lstrip("/↑↓")
    return text[len(variant):].strip()


def _elements(line: str, base: int = 0) -> list[dict]:
    """取一行里的所有元素及其列位置。

    `base` 只在**已切片**的行上使用；传整行时保持 0，否则列位置会重复加偏移。
    """
    found = []
    for match in ELEMENT_RE.finditer(line):
        content = match.group(1) if match.group(1) is not None else match.group(2)
        is_coil = match.group(1) is None
        found.append({
            "start": match.start() + base,
            "end": match.end() + base,
            "content": content,
            "is_coil": is_coil,
        })
    return found


def _emit_chain(items: list[dict]) -> tuple[list[str], str | None]:
    """把一串元素变成指令，触点一律按 `AND` 家族处理。

    调用方负责先发第一条 `LD`（或指令），所以这里不需要"首触点"概念——
    之前留了个 `first` 参数，结果第二个触点又发了一次 `LD`。
    """
    out: list[str] = []
    for item in items:
        if item["is_coil"]:
            name = item["content"].strip()
            if "." in name:
                return out, "FB 引脚线圈"
            out.append(f"OUT {name}")
            continue
        kind = classify(item["content"])
        if kind is None:
            return out, f"认不出的元素 [{item['content']}]"
        if kind[0] == "instruction":
            out.append(kind[1])
            continue
        out.append(f"{mnemonic('AND', kind[1])} {_operand(item['content'], kind[1])}")
    return out, None


def _single_line(main: str) -> tuple[list[str], str | None]:
    """没有分支点的梯级：首元素决定起点，其余按顺序接。"""
    items = _elements(main)
    if not items:
        return [], None
    head = items[0]
    if head["is_coil"]:
        return [], "梯级以线圈开头"
    kind = classify(head["content"])
    if kind is None:
        return [], f"认不出的元素 [{head['content']}]"
    out, error = _emit_chain(items[1:])
    if kind[0] == "instruction":
        # `|-[MCR N0]-` 这种：只有指令，不补 LD
        return [kind[1]] + out, error
    return [f"{mnemonic('LD', kind[1])} {_operand(head['content'], kind[1])}"] + out, error


# ASCII 渲染会把整行的 `+` 右偏几列：`三菱简易投币机` R4 的第 2/3 个分支点物理在
# 39/54，而主链上是 34/49（偏 5）；`三菱顺序喷泉比较` R2 同理（41 vs 36）。
# 全库相邻分支点间距的实测最小值是 15，取 5（正好等于实测偏移量）作容差，
# 既能把偏移行归位，又不会把两个真分支点并掉。
_BRANCH_TOLERANCE = 5


def _branch_columns(lines: list[str]) -> list[int]:
    """一条梯级里所有分支点（`+`）的列位置，去重升序。

    相差不超过 `_BRANCH_TOLERANCE` 的物理列视为**同一个分支点**（取最左），
    因为 GX 的 ASCII 渲染会把整行右偏。
    """
    raw = sorted({i for line in lines for i, char in enumerate(line) if char == "+"})
    columns: list[int] = []
    for column in raw:
        if columns and column - columns[-1] <= _BRANCH_TOLERANCE:
            continue
        columns.append(column)
    return columns


def _snap_columns(lines: list[str], columns: list[int]) -> list[str]:
    """把偏位的 `+` 挪回最近的规范列。

    只动 `+` 这一个字符（原位改回 `-`），所以 `_elements` 拿到的区间完全不变。
    目标位置必须是连线（`-`）或空白，且偏移不超过容差，否则不挪——避免把
    相距很远的两条支路硬拽到一起，也避免把 `+` 写进 `[Y2]` 里面。
    """
    snapped: list[str] = []
    for line in lines:
        chars = list(line)
        for index, char in enumerate(chars):
            if char != "+":
                continue
            target = min(columns, key=lambda column: abs(column - index))
            if target == index or abs(target - index) > _BRANCH_TOLERANCE:
                continue
            if target >= len(chars) or chars[target] not in "- ":
                continue
            chars[target] = "+"
            chars[index] = "-"
        snapped.append("".join(chars))
    return snapped


def _has_plus(line: str, column: int) -> bool:
    return len(line) > column and line[column] == "+"


def _modifies_logic(elems: list[dict]) -> bool | None:
    """这段支路会不会改掉当前逻辑结果？改掉才需要栈。

    触点当然会（`AND`/`ANI` 就是拿结果去与）。但**不只是触点**：
    `MEP`/`MEF`（脉冲输出）、`INV`（取反）、`ANB`/`ORB` 也改结果——
    `三菱运料系统` R4 的 `[ME ]` 在 XML 里是 `MEP`，它前后就有 `MPS`/`MPP`。
    反过来 `OUT`/`SET`/`RST`/`MOV`/`DHSCR` 这类只消费结果、不改结果，可以不出栈。
    """
    for elem in elems:
        if elem["is_coil"]:
            continue
        kind = classify(elem["content"])
        if kind is None:
            return None
        if kind[0] == "contact":
            return True
        if kind[1].split()[0] in LOGIC_INSTRUCTIONS:
            return True
    return False


def _emit_block_group(lines: list[str], rows: list[int],
                      column: int, boundary: int) -> tuple[list[str], str | None]:
    """块组（`ANB`/`ORB`）：每行一个块，块首 `LD`、块内 `AND`，块间 `ORB`，整体 `ANB`。

    真值 `三菱顺序喷泉比较` R2 的第 3 组：
    `LD> T0 K50 / AND<= T0 K150 / LD> T0 K170 / AND<= T0 K220 / ORB / ANB / OUT Y2`
    —— 行 6 是块 1（两条比较触点串联），行 7 是块 2，`ORB` 并联两块，
    `ANB` 把整组串到主链，输出取**首行**右边界之后的内容。

    这与 MPS 支路是两套完全不同的助记符：支路是 `AND` + `MRD`/`MPP`，
    块组是 `LD` + `ORB` + `ANB`。硬按 MPS 解会输出一串看着合理、实际全错的
    `AND`/`MRD`，所以必须分开。
    """
    out: list[str] = []
    for position, index in enumerate(rows):
        elems = [e for e in _elements(lines[index])
                 if e["start"] > column and e["end"] <= boundary]
        if not elems:
            continue
        first = elems[0]
        kind = classify(first["content"])
        if kind is None or kind[0] != "contact":
            return [], f"块首不是触点 [{first['content']}]"
        out.append(f"{mnemonic('LD', kind[1])} {_operand(first['content'], kind[1])}")
        chain, error = _emit_chain(elems[1:])
        if error:
            return out, error
        out += chain
        if position > 0:
            out.append("ORB")
    if not out:
        return [], "块组里没有可用的块"
    out.append("ANB")
    tail = [e for e in _elements(lines[rows[0]]) if e["start"] > boundary]
    chain, error = _emit_chain(tail)
    if error:
        return out, error
    return out + chain, None


def _emit_group(lines: list[str], columns: list[int],
                column: int) -> tuple[list[str], str | None]:
    """处理一个分支点：它的若干条支路 + 每条支路自己的子分支点。

    栈指令**不是每条支路都发**。真值（`三菱运料系统` R4/R5、`三菱简易投币机` R2/R3）
    显示的规则是：

    - 只有「支路会改掉逻辑结果」**且**「后面还有支路」的支路，才需要在它之后恢复；
    - 第一条这样的支路前发 `MPS`；
    - 每个恢复点，最后一次用 `MPP`，之前的用 `MRD`。

    纯输出支路（`OUT`/`SET`/`RST`/`DHSCR`…）不改逻辑结果，可以夹在中间不出栈——
    `R4` 就是 `MPS / ANI T0 / OUT Y0 / MPP / OUT T0 K100 / AND T0 / …`。

    **同一支路可以跨多行**：某行在 `column` 有 `+` 但本列右侧没有任何元素时，它是
    上一支路的续行，不是新支路。`三菱简易投币机` R4 的第 3 层就是 `OUT Y3`（行1）
    + `SET M0`（行2）算一条支路，四行摊成两条支路，真值里只有 3 个 `OUT` 和 3 个
    `SET`。不做这个合并会多出 3 条空支路，栈指令的位置全错。
    """
    rows = [index for index, line in enumerate(lines) if _has_plus(line, column)]
    right = [c for c in columns if c > column]

    # 块组（`ANB`/`ORB`）画法：某行在更右列画 `+`，但那个 `+` 右边**什么都没有**
    # ——它是块组里的非首块。有这种行，说明本列那些「右边界之后还有输出」的行
    # 是块组首行，而不是 MPS 支路。真值是 `三菱顺序喷泉比较` R2。
    member_rows = {
        index for index, line in enumerate(lines)
        if _has_plus(line, column)
        and (further := [c for c in right if _has_plus(line, c)])
        and not any(e["start"] > further[-1] for e in _elements(line))
    }

    groups: list[dict] = []
    owner_of: dict[int, dict] = {}
    for index in rows:
        line = lines[index]
        if member_rows:
            if index in member_rows:
                if not groups or groups[-1].get("kind") != "block":
                    return [], "块组首行缺失，对齐方式认不出"
                groups[-1]["rows"].append(index)      # 非首块，并进上一个块组
                owner_of[index] = groups[-1]
                continue
            further = [c for c in right if _has_plus(line, c)]
            if further and any(e["start"] > further[-1] for e in _elements(line)):
                boundary = further[-1]
                groups.append({
                    "rows": [index],
                    "elems": [e for e in _elements(line)
                              if e["start"] > column and e["end"] <= boundary],
                    "following": None, "kind": "block", "boundary": boundary,
                })
                owner_of[index] = groups[-1]
                continue

        following = next((c for c in columns if c > column and _has_plus(line, c)), None)
        elems = [e for e in _elements(line)
                 if e["start"] > column and (following is None or e["end"] <= following)]
        if groups and not elems and groups[-1].get("kind") != "block":
            groups[-1]["rows"].append(index)          # 续行，并进上一支路
            owner_of[index] = groups[-1]
            continue
        groups.append({"rows": [index], "elems": elems, "following": following,
                       "kind": "branch"})
        owner_of[index] = groups[-1]

    # 只在**更右**列画 `+` 的行，在本列不占位，但层级上属于前面那条支路。
    # `三菱运料系统` R4 的第 4 行（`+-[DHSCR K20000 K1 Y2]-`）就是这样：它在
    # 第 2 个分支点有 `+`、第 1 个没有，不归进去的话递归时整行丢掉。
    for index, line in enumerate(lines):
        if index in owner_of or not any(_has_plus(line, c) for c in right):
            continue
        owner = max((row for row in rows if row < index), default=None)
        if owner is None:
            continue
        owner_of[owner]["rows"].append(index)
        owner_of[index] = owner_of[owner]
    for group in groups:
        group["rows"].sort()

    # 触点支路与**功能指令**支路混排时，谁先谁后取决于主链那一行是什么：
    #
    # - 主链是功能指令（`三菱运料系统` R1：`ZRST` 在前、`ANI X2 / SET Y3` 在后）
    #   → 按行序，**有真值**；
    # - 主链是触点（`[X0]--+--[/X1]--(Y0)` 配 `+--[MOV K1 D0]`）→ 没有真值，
    #   触点支路走 MPS 还是整块走 ANB 没验过，**报错不猜**。
    #
    # `OUT`/`SET`/`RST` 这类基本指令不算功能指令：`三菱运料系统` R4 的
    # `+----[OUT T0 K100]-----` 就夹在触点支路之间，真值已对上。
    def _head_kind(group: dict) -> str:
        for elem in group["elems"]:
            if elem["is_coil"]:
                return "coil"
            kind = classify(elem["content"])
            if kind is None:
                return "unknown"
            if kind[0] == "contact":
                return "contact"
            return "basic" if kind[1].split()[0] in _BASIC_INSTRUCTIONS else "function"
        return "empty"

    if groups and _head_kind(groups[0]) == "contact" \
            and any(_head_kind(group) == "function" for group in groups):
        return [], "触点支路与功能指令支路混排（主链是触点），顺序未校准"


    needs_stack: list[int] = []
    for position, group in enumerate(groups):
        touched = _modifies_logic(group["elems"])
        if touched is None:
            bad = next(e for e in group["elems"] if not e["is_coil"]
                       and classify(e["content"]) is None)
            return [], f"认不出的元素 [{bad['content']}]"
        # 块组的 `ANB` 要拿栈顶的「支路前」值去串，所以**即使它是最后一条**
        # 也要恢复（`三菱顺序喷泉比较` R2 的最后一组前面就是 `MPP`）。
        # 普通支路不一样：`AND` 用当前值，最后一条不必出栈。
        if touched and (position < len(groups) - 1 or group.get("kind") == "block"):
            needs_stack.append(position)

    out: list[str] = []
    for position, group in enumerate(groups):
        # 恢复指令统一放在**支路之前**（等价于上一条支路之后，但最后一个支路
        # 没有「下一个」可用，只能挂在自己前面）：
        #
        # - 第一条需要栈的支路前发 `MPS`；
        # - 其余需要栈的支路前发 `MRD`，只有「最后一条且也是最后一条支路」用 `MPP`；
        # - 若最后一条需要栈的支路后面还有支路，`MPP` 挂在那条支路之前。
        #
        # 三种形态各有真值：`三菱简易投币机` R4（`…MRD / AND Y2 / … / MPP / OUT T0 K50`）、
        # `三菱运料系统` R4（`MPS / ANI T0 / OUT Y0 / MPP / OUT T0 K100`）、
        # `三菱顺序喷泉比较` R2（`…OUT Y1 / MPP / LD> T0 K50 …`）。
        if needs_stack:
            if position == needs_stack[0]:
                out.append("MPS")
            elif position in needs_stack[1:]:
                out.append("MPP"
                           if position == needs_stack[-1] == len(groups) - 1
                           else "MRD")
        if group.get("kind") == "block":
            chain, error = _emit_block_group(lines, group["rows"], column,
                                             group["boundary"])
        else:
            chain, error = _emit_chain(group["elems"])
        if error:
            return out, error
        out += chain
        if group["following"] is not None:
            # 只把这一支路的行交给下一层：同列的其它支路各自有子分支，
            # 传整段会把同一个子分支点重复展开 N 次。
            nested, error = _emit_group([lines[r] for r in group["rows"]],
                                        columns, group["following"])
            if error:
                return out, error
            out += nested
        # 最后一条需要栈的支路后面还有支路时，`MPP` 挂在那条支路之前。
        if needs_stack and position == needs_stack[-1] != len(groups) - 1:
            out.append("MPP")
    return out, None


def _uses_or_branches(lines: list[str], column: int) -> bool:
    """支路画在 `+` 左侧（`|--[Y0]--+`）还是右侧（`+----[OUT T0 K100]--`）。

    这是**两种不同语义**，不能混用一套规则：

    - 左侧 = 并联触点，`OR` 到前缀（`LD X0 / OR Y0 / ANI X1`）；
    - 右侧 = 独立输出回路，用 `MPS/MRD/MPP` 重建。
    """
    return any(
        any(e["end"] <= column for e in _elements(line))
        for line in lines[1:] if _has_plus(line, column)
    )


def _or_branches(lines: list[str], columns: list[int], column: int,
                 out: list[str]) -> tuple[list[str], str | None]:
    """并联触点：支路 `OR` 到前缀，各支路右侧内容按行序依次执行。

    真值（`三菱练习1` R1、`三菱简易投币机` R1、`三菱练习2` R1）显示：右侧内容
    **不只是主链后缀**——每条支路自己右侧的东西也按行序接在后面。

    `三菱简易投币机` R1 就是 `LD SM8002 / OR T0 / ZRST M0 M100 / ZRST Y0 Y100 /
    FMOV K0 D0 K255`：两条支路各自的输出被顺序摊平了。

    **右侧还有分支点时不能摊平**。`三菱简易投币机` R4 的第 1 层之后接着第 2、3 层
    分支点（真值 `OR Y3 / OR Y4 / OR Y5 / ANI T0 / MPS / AND Y0 / …`）：这时
    主支路到下一个分支点之前的内容是**公共后缀**（所有 OR 支路汇合后都要过），
    再往右由 `_emit_group` 递归接管。摊平会把第 2/3 层的东西重复算进第 1 层。
    """
    for line in lines[1:]:
        if not _has_plus(line, column):
            if not _elements(line):
                continue          # 孤立母线行，跳过
            # 属于**更右**分支点的支路行（`三菱简易投币机` R4 的第 5~7 行），
            # 由后面的 `_emit_group` 递归接管。既不在本列、也不在任何更右列
            # 画 `+` 却带着元素，才是对齐认不出。
            if any(_has_plus(line, c) for c in columns if c > column):
                continue
            return out, f"支路行没有第 {column} 列的 `+`，对齐方式认不出"
        left = [e for e in _elements(line) if e["end"] <= column]
        if len(left) > 1:
            return out, "并联触点支路左侧多于一个触点，需要 ANB/ORB"
        if not left:
            continue              # 纯指令支路，没有要 OR 的触点
        branch = classify(left[0]["content"])
        if branch is None or branch[0] != "contact":
            return out, "支路左侧不是触点"
        out.append(f"{mnemonic('OR', branch[1])} "
                   f"{_operand(left[0]['content'], branch[1])}")

    following = next((c for c in columns if c > column), None)
    if following is not None:
        tail = [e for e in _elements(lines[0])
                if e["start"] > column and e["end"] <= following]
        chain, error = _emit_chain(tail)
        if error:
            return out, error
        out += chain
        nested, error = _emit_group(lines, columns, following)
        if error:
            return out, error
        return out + nested, None

    for line in lines:
        chain, error = _emit_chain([e for e in _elements(line) if e["start"] > column])
        if error:
            return out, error
        out += chain
    return out, None


def rung_to_instructions(lines: list[str]) -> tuple[list[str], str | None]:
    """单条梯级（可能多行）→ 指令序列。返回 (指令列表, 不支持原因或 None)。"""
    columns = _branch_columns(lines)
    if not columns:
        return _single_line(lines[0])

    # 把渲染偏位的 `+` 挪回规范列，后面所有判断都按规范列走。
    lines = _snap_columns(lines, columns)
    main = lines[0]

    # 每个分支点至少要有两行在那一列画 `+`（一条支路 + 主链）。
    # 只有一行画 `+` 说明对齐方式认不出，硬解会把别的行的内容整段丢掉。
    for column in columns:
        if sum(1 for line in lines if _has_plus(line, column)) < 2:
            return [], f"第 {column} 列的分支点只有一行画 `+`，对齐方式认不出"

    first = columns[0]
    prefix = [e for e in _elements(main) if e["end"] <= first]
    if not prefix:
        return [], "分支点前没有元素"
    head = prefix[0]
    if head["is_coil"]:
        return [], "梯级以线圈开头"
    kind = classify(head["content"])
    if kind is None or kind[0] != "contact":
        return [], "分支点前第一个元素不是触点"

    out = [f"{mnemonic('LD', kind[1])} {_operand(head['content'], kind[1])}"]
    rest, error = _emit_chain(prefix[1:])
    if error:
        return out, error
    out += rest

    if _uses_or_branches(lines, first):
        return _or_branches(lines, columns, first, out)

    body, error = _emit_group(lines, columns, first)
    return out + body, error


def rungs_from_text(text: str) -> dict:
    """整段 ASCII 梯形图 → 每条梯级的指令序列。

    返回 `{"rungs": [{"index", "instructions", "supported", "reason"}], "supported": n, "total": n}`
    """
    rungs: list[dict] = []
    current: list[str] = []
    index = 0

    def flush() -> None:
        nonlocal current, index
        if not current:
            return
        index += 1
        instructions, reason = rung_to_instructions(current)
        rungs.append({
            "index": index,
            "instructions": instructions,
            "supported": reason is None,
            "reason": reason,
            # 原始行留着：报错时能直接把现场打出来，不用复现整个工程。
            "lines": list(current),
        })
        current = []

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("//"):
            flush()          # 注释行结束上一条梯级
            label = line.lstrip()[2:].strip()
            if POINTER_COMMENT_RE.match(label):
                # GX 把指针标号渲染成注释行（`// P0`），XML 里却是独立指令 `P0`。
                # `三菱子程序`/`子程序` 两个工程的 P0/P1 共 4 处都对得上，不是猜的。
                # 模式卡得很死（`P`/`I` + 1~3 位数字），普通中文注释不会误判。
                rungs.append({"index": len(rungs) + 1, "instructions": [label],
                              "supported": True, "reason": None})
            continue
        if line.strip() == "[END]":
            flush()
            rungs.append({"index": len(rungs) + 1, "instructions": ["END"],
                          "supported": True, "reason": None})
            continue
        if RUNG_RE.match(line):
            flush()
            current = [line]
        elif current:
            current.append(line)
        else:
            # 没有归属的孤立行，忽略
            continue
    flush()

    supported = sum(1 for r in rungs if r["supported"])
    return {"rungs": rungs, "supported": supported, "total": len(rungs)}


def flatten(result: dict) -> list[str]:
    """把支持的梯级摊平成一条指令序列（不支持的梯级直接跳过）。"""
    out: list[str] = []
    for rung in result["rungs"]:
        if rung["supported"]:
            out.extend(rung["instructions"])
    return out


def _report(label: str, result: dict, as_json: bool) -> bool:
    """打印一个程序/文件的逆向结果，返回「是否全部逆向成功」。"""
    ok = result["supported"] == result["total"]
    if as_json:
        # JSON 由 `main()` 汇总后**一次**输出。原来这里逐个 `print` 一份独立
        # 文档，多程序工程就成了几段 JSON 首尾相接——`json.loads` 报
        # `Extra data`，而退出码还是 0（「假成功」）。本机 23 个工程里有 5 个
        # 含 2–3 个程序，全都中招。
        return ok
    print(f"== {label} ｜ 梯级 {result['supported']}/{result['total']} 可逆向")
    for rung in result["rungs"]:
        if rung["supported"]:
            print(f"  R{rung['index']:<3d} " + " ; ".join(rung["instructions"]))
        else:
            print(f"  R{rung['index']:<3d} [逆向不出来] {rung['reason']}")
    return ok


def _fail(as_json: bool, code: int, message: str) -> int:
    """失败出口（1.103.1 起转调 `cli_fail.emit`）。

    原来这几处是 `print(f"FAIL：{...}")`——**写在 stdout**。`--json` 下 stdout
    里是一句中文，`json.loads` 抛 `JSONDecodeError`，CI 只能靠退出码猜原因。
    """
    return cli_fail.emit(as_json, code, message,
                         {"sources": [], "supported": 0, "total": 0, "complete": False})


def main() -> int:
    parser = cli_fail.JsonAwareParser(
        description="把 ASCII 梯形图逆向成指令表（与 XML 逐条对账用）")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", metavar="PATH", help="含 ASCII 梯形图的文本文件")
    group.add_argument("--project", metavar="GX3", help="直接读 .gx3（内部调只读 MCP）")
    parser.add_argument("--timeout", type=int, default=90, help="单次 MCP 调用超时秒数")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    version_info.add_version_argument(parser, "ld_to_instructions.py")
    args = parser.parse_args()

    results: list[tuple[str, dict]] = []
    if args.file:
        path = Path(args.file)
        if not path.is_file():
            return _fail(args.json, 2, f"文件不存在：{path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        results.append((path.name, rungs_from_text(text)))
    else:
        project = Path(args.project)
        if not project.is_file():
            return _fail(args.json, 2, f"工程不存在：{project}")
        # 延迟导入：只有走工程模式才需要拉起只读 MCP 子进程
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from scan_instructions import call_tool
        listing = call_tool(project, "listar_programas", None, args.timeout)
        if not listing.get("ok"):
            return _fail(args.json, 3,
                         f"FAIL：{listing.get('error') or 'listar_programas 失败'}")
        for line in (listing.get("text") or "").splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            ld = call_tool(project, "leer_ld", parts[0], args.timeout)
            if not ld.get("ok"):
                return _fail(args.json, 3,
                             f"FAIL：{ld.get('error') or 'leer_ld 失败'}")
            results.append((f"{project.stem}/{parts[0][:8]}",
                            rungs_from_text(ld.get("text") or "")))

    # **不能用 `all(_report(...) for ...)`**：`all()` 短路，第一个程序只要有一条
    # 梯级逆向不出来，后面所有程序连标题都不打印——用户看到「只有一个程序」，
    # 而工程里其实有三个。先把每个都印出来，再汇总。
    all_ok = all([_report(label, result, args.json) for label, result in results])

    total = sum(r["total"] for _, r in results)
    good = sum(r["supported"] for _, r in results)
    if args.json:
        # 一份文档，永远是 `json.loads` 能吃的。`sources` 是逐程序明细，
        # `supported`/`total`/`complete` 是全批汇总——单程序时取 `sources[0]`，
        # 不再把同一批事实在顶层再抄一遍（抄两遍早晚有一处过期）。
        print(json.dumps({
            "sources": [{"source": label, **result} for label, result in results],
            "supported": good,
            "total": total,
            "complete": all_ok,
        }, ensure_ascii=False, indent=2))
    else:
        print()
        print(f"合计：{good}/{total} 条梯级可逆向"
              f"（{good * 100 // max(total, 1)}%）")
    # 4 = 「结果不完整」。这里指「有梯级逆向不出来」，和 `read_project` /
    # `review_program` 的「审查期间文件被改」是同一族语义：拿到的结果不能当成
    # 完整结论用。不是「达阈值」（那是 1），也不是「读不到」（那是 3）。
    return 0 if all_ok else 4


if __name__ == "__main__":
    raise SystemExit(main())
