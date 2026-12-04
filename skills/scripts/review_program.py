#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""静态审查：在离线容器通道上给程序做体检。

**这不是「编译」也不是「程序检查」的复刻。** GX Works3 的「程序检查」知道
每条指令的参数个数、软元件范围、机型限制；本脚本只知道**指令文本**，所以
只做**判据明确、能逐条举出证据**的检查，不猜。

分级口径对齐 GX 的实际行为：**双线圈能编译、能下载、也能运行**，只是输出
以「最下面的线圈」为准（扫描从上往下），所以它是「警告」不是「错误」。

用法：
    python scripts/review_program.py --project x.gx3
    python scripts/review_program.py --project x.gx3 --program <id>
    python scripts/review_program.py --project x.gx3 --device Y0     # 交叉引用
    python scripts/review_program.py --all --root D:/PLC/GXwrok
    python scripts/review_program.py --project x.gx3 --json
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli_fail  # noqa: E402
import gx3_container as container_mod  # noqa: E402
import param_db  # noqa: E402
import version_info  # noqa: E402

#: 版本号只有 `version_info.py` 一份。这里留个别名只为 `module.VERSION` 的老用法，
#: **不要再写字面量**——C4 会扫 `scripts/*.py`，私藏一份就报违规。
VERSION = version_info.VERSION


class ProgramNotFound(LookupError):
    """`--program` 指定的程序 id 不在这个工程里。"""

# ---------------------------------------------------------------- 判据常量

#: 触点类指令：`LD`/`AN(D)`/`OR` 三个族，可带 `I`（常闭）/`P`（上升沿）/
#: `F`（下降沿）/`E`（32 位比较）后缀，比较触点再带运算符。
#:
#: 写成 `AN(?:D)?` 是因为三菱的常闭触点是 **`ANI`**（`AN`+`I`）而不是
#: `ANDI`——按 `AND` 打头会漏掉所有常闭触点。`ORB`/`ANB` 是栈指令，**不匹配**
#: （`B` 不在后缀表里）；把栈指令算成触点会让它去「读」一个不存在的软元件。
_CONTACT_RE = re.compile(r"^(?:LD|AN|OR)(?:D)?(?:[IPFE])?(?:[=<>]=?)?$")

#: 驱动类指令 → 驱动方式。同一个软元件被两个驱动指令命中就是双线圈。
_DRIVE_KINDS = {
    "OUT": "coil",
    "SET": "set",
    "PLS": "pulse",
    "PLF": "pulse",
    "ALT": "alt",
}

#: 复位类指令（第一个操作数是目标，后续操作数是范围终点，**不是读**）
_RESET_OPS = frozenset({"RST", "ZRST"})

#: 软元件：与 `gx3_container` 的输出口径一致（`SfcS` 已归一成 `S`）。
#: X/Y/DX/DY 允许 A–F：iQ-R 的 X/Y 是十六进制，`X2FFF`/`Y1FFF` 必须能识别；
#: iQ-F 的八进制点只用 0–7，仍落在同一正则里。其余族仍只收十进制。
_DEVICE_RE = re.compile(
    r"^(?:(?:X|Y|DX|DY)[0-9A-F]+|(?:SM|SD|SB|SW|S|M|L|F|V|B|W|D|R|ZR|Z|T|C|ST|LT|LC)\d+)$"
)

#: 输入类软元件：本来就只读（由硬件/外部写入），「只读未写」对它们不成立
_INPUT_DEVICES = ("X", "DX", "SM", "SD", "SB", "SW")

#: 输出类软元件：只读未写是**真错误**（读了没人驱动）
_OUTPUT_DEVICES = ("Y", "DY")

#: 步进梯形（SFC）指令。SFC 里 `SET S0` 无 `RST`、`S` 多次 `SET` 都是正常结构，
#: 不抑制会报一堆假问题。
_SFC_OPS = frozenset({"STL", "RETSTL", "STLRET"})

#: 子程序 / 中断子程序的标签指令 → 段类型。
#:
#: 两个格式陷阱（实测）：
#: - 标签的操作数是**裸数字**（`P 0`、`I 2`），而 `CALL` 的目标**带前缀**
#:   （`CALL P0`）——比对前要归一成数字，否则永远匹配不上。
#: - `P` 标号**不一定是子程序**：`FEND` 之前的 `P n` 是 `CJ` 的跳转标号，
#:   `FEND` 之后的才是子程序。三菱规定 `CALL` 与 `CJ` **不能共用同一标号**。
_LABEL_OPS = {"P": "sub", "I": "isr"}

#: 返回指令 → 它应该结束哪种段。`SRET`/`RET` 结束普通子程序，`IRET` 结束中断。
_RETURN_OPS = {"SRET": "sub", "RET": "sub", "IRET": "isr"}

#: 中断指针编号 → 中断原因。**FX5 手册原文**（`JY997D58701-AA` `text/06008.html`
#: 「4.9 中断指针(I)」，表头 `中断指针编号 / 中断原因 / 中断优先度 / 中断优先顺序`）。
#:
#: 这张表曾经被判定为「FX5 手册里没有」——错在按 FX 系列的 `I00□`～`I50□` 写法去搜，
#: 而 FX5 写的是四段不带 `□` 的区间。实测在 `06008`。
#:
#: **别拿 iQ-R 的表套 FX5**：iQ-R（`SH081316CHN-S` `text/1A00C.html`）里
#: `I0`～`I15` 是「来自于模块的中断」（第 1～16 点）、没有 `I16`～`I23`、
#: 多了 `I44`/`I45`/`I48`/`I49`、模块中断上界到 `I1023`。同一个 `I2`
#: 在两本手册里意思完全不同。
INTERRUPT_RANGES = (
    (0, 15, "输入中断（X0～X17 分配为 I0～I15）"),
    (16, 23, "高速比较一致中断"),
    (28, 31, "内部定时器中断"),
    (50, 177, "来自模块的中断"),
)


def interrupt_cause(pointer):
    """`I2` → `输入中断（X0～X17 分配为 I0～I15）`；表里没有的号返回 `None`。

    **返回 `None` 不等于「不存在」**：FX5 可指定的就是这四段，`I24`～`I27`、
    `I32`～`I43` 这些号在 FX5 上不可指定——但那是手册的说法，换型号要重核。
    """
    digits = re.sub(r"^[Ii]", "", (pointer or "").strip())
    if not digits.isdigit():
        return None
    number = int(digits)
    for low, high, cause in INTERRUPT_RANGES:
        if low <= number <= high:
            return cause
    return None

#: 子程序调用指令。`CALL`/`CALLP` 的目标都是 `P` 指针。
_CALL_OPS = frozenset({"CALL", "CALLP"})

#: 主程序结束指令。**子程序必须写在它之后、`END` 之前**。
_FEND_OPS = frozenset({"FEND"})

LEVELS = ("error", "warn", "info")
_LEVEL_ORDER = {name: index for index, name in enumerate(LEVELS)}

#: `--fail-on` 收得下的写法。**`choices=` 只做精确匹配，用户写 `warning` 就被
#: 拒**——而 `warning` 是「警告」最自然的英文写法，`warn` 反而是缩写。同一个
#: 词在文档里叫「警告」、在参数里只认 `warn`，等于让用户去猜缩了几笔。
#: 这里不是「宽松一点更好」，而是：**人话取值要归一化，标识符才精确匹配**。
_FAIL_ON_ALIASES = {
    "error": "error", "errors": "error", "err": "error",
    "warn": "warn", "warning": "warn", "warnings": "warn",
    "info": "info", "information": "info",
    "none": "none", "off": "none", "never": "none",
}


def _fail_on(value):
    """把 `--fail-on` 的写法归一化到 `LEVELS + ("none",)`。

    归一化放在 `type=` 而不是 `choices=`：`choices` 只能判「在不在集合里」，
    判完就丢，没法把 `warning` 变回 `warn`。报错也给一句人话，别只说
    `invalid choice`——用户已经知道自己写错了，需要的是「能写什么」。
    """
    key = (value or "").strip().lower()
    if key in _FAIL_ON_ALIASES:
        return _FAIL_ON_ALIASES[key]
    raise argparse.ArgumentTypeError(
        "不认识的级别：%r（可写 %s；warning、errors、off 这类常见写法也收，"
        "不分大小写）" % (value, " / ".join(LEVELS + ("none",))))
_LEVEL_LABEL = {"error": "错误", "warn": "警告", "info": "提示"}

#: 报告里「参数改动清单」最多列多少行。本机 23 工程实测最多 22 行，但换台设备
#: 可能改几十项——一张表太长会把上面的审查结论挤下去，超出的用 `--params` 或
#: CSV 看全量。
REPORT_PARAM_LIMIT = 40


# ---------------------------------------------------------------- 指令解析

def split_instruction(text):
    """`OUT Y0` → `("OUT", ["Y0"])`。"""
    parts = (text or "").split()
    if not parts:
        return "", []
    return parts[0], parts[1:]


def mnemonic_of(item):
    """取 `(助记符, 操作数)`，**优先用结构字段**。

    `P 0` 这种指针指令的 `text` 是 `"P0"`（标签不带空格），按文本切会得到
    助记符 `"P0"`、操作数空——结构判断就全错了。`mnemonic`/`operands` 才是
    权威来源，文本只用于展示。

    实现放在容器层（`split_rungs` 也要用），这里只做转发，避免两处口径分叉。
    """
    return container_mod.mnemonic_of(item)


#: 栈指令：`MPS` 压栈、`MRD` 读栈顶、`MPP` 弹栈（三菱的栈是 LIFO）。
_STACK_PUSH = frozenset({"MPS"})
_STACK_READ = frozenset({"MRD"})
_STACK_POP = frozenset({"MPP"})

#: 分支边界：到这里串联链断开，前面「同一软元件既常开又常闭」的判断不再成立。
#: `OR` 是并联、`MPS`/`MRD`/`MPP` 是分支点、`ANB` 是块与——都换了一条路径。
_BRANCH_OPS = frozenset({"OR", "ORP", "ORF", "ORB", "ANB",
                         "MPS", "MRD", "MPP"})

#: 程序级结束标记，**不属于任何梯级的逻辑**。`split_rungs` 的最后一个梯级会
#: 把它们包进去（`end` 到指令表末尾），不排掉的话「整条梯级只有触点」永远判不
#: 成立——`R14` 因此在全库 23 个工程上一次都没报出来过。
_BLOCK_END_OPS = frozenset({"END", "FEND"})


def is_device(token):
    return bool(_DEVICE_RE.match(token or ""))


#: `M100` → `("M", 100)`。`ZR100` → `("ZR", 100)`，`Z0` → `("Z", 0)`。
#: X/Y/DX/DY 的编号可能是十六进制（`XA`、`X2FFF`），不能用 `\d+`。
_DEVICE_NUMBER_RE = re.compile(r"^([A-Z]+)([0-9A-F]+)$")


def device_key(token):
    """软元件 → `(族前缀, 编号)`，取不出返回 `None`。

    **X/Y/DX/DY 按十六进制解释**：iQ-R 的 X/Y 本身就是十六进制；iQ-F 的八进制
    点只用 0–7，按十六进制解释不会改变同一族内的先后次序，只用于「有没有落在
    某个范围里」的宽松判断。其余族仍按十进制。不要把这里当成物理值换算。

    与后面排序用的 `device_number`（只取编号、返回 `int`）分开：那个回答
    「多大」，这个回答「哪一族、第几号」。
    """
    match = _DEVICE_NUMBER_RE.match(token or "")
    if not match:
        return None
    prefix, digits = match.group(1), match.group(2)
    if prefix in ("X", "Y", "DX", "DY"):
        try:
            return prefix, int(digits, 16)
        except ValueError:
            return None
    if not digits.isdigit():
        return None
    return prefix, int(digits)


def contact_device(op, operands):
    """这条指令把哪个软元件**当触点读**。不是触点指令返回 None。"""
    if not _CONTACT_RE.match(op):
        return None
    for operand in operands:
        if is_device(operand):
            return operand
    return None


def drive_target(op, operands):
    """这条指令**驱动**哪个软元件，返回 `(device, kind)`。不驱动返回 `(None, None)`。"""
    kind = _DRIVE_KINDS.get(op)
    if kind is None:
        return None, None
    for operand in operands:
        if is_device(operand):
            return operand, kind
    return None, None


# ---------------------------------------------------------------- 分区

def pointer_number(token):
    """`P0` / `P 0` / `0` → `"0"`。取不出数字返回 None。

    `CALL P0` 与标签 `P 0` 的操作数格式不同（一个带前缀一个不带），
    比对前必须先归一，否则「CALL 找不到标号」会全库误报。
    """
    digits = re.sub(r"\D", "", token or "")
    return digits or None


def split_segments(instructions):
    """把指令表按 `FEND` / `P` / `I` / `SRET` / `IRET` 切成分区。

    三菱的结构约定（联网核实 + 本机实测）：**子程序写在 `FEND` 之后、`END`
    之前**，以 `P`（子程序）或 `I`（中断）标号开头，以 `SRET` / `IRET` 结尾。
    `FEND` 之前的代码是主程序；`FEND` 之后、不属于任何标号的代码永不执行。

    **`P` 标号不一定是子程序**：`FEND` 之前的 `P n` 是 `CJ` 的跳转标号。
    所以只把 `FEND` 之后的 `P` 记成子程序，之前的记成跳转标号（`jump`）——
    否则「子程序写在 FEND 之前」会误报所有带 `CJ` 的程序。

    返回 `(segments, info)`：
    - `segments`：`[{"kind","label","start","end","ret_op","terminated"}]`，
      `kind` 取 `main`/`sub`/`isr`/`stray`，`start`/`end` 是**指令下标**（`end` 不含）
    - `info`：`{"labels","calls","fend_at","end_at"}`；`labels` 的键是
      `(kind, 数字)`，`kind` 取 `sub`/`isr`/`jump`
    """
    texts = [(item.get("text") or "") for item in instructions]
    parsed = [mnemonic_of(item) for item in instructions]

    first_fend = next((i for i, (op, _) in enumerate(parsed) if op in _FEND_OPS), None)
    end_at = next((i for i, (op, _) in enumerate(parsed) if op == "END"), None)

    labels = {}   # (kind, 数字) → [下标]
    calls = []

    # 主程序区：第一个 FEND 之前。没有 FEND 就整个都是主程序。
    main_end = first_fend if first_fend is not None else len(instructions)
    segments = [{"kind": "main", "label": "", "start": 0, "end": main_end,
                 "ret_op": None, "terminated": False}]

    # `FEND` 之前的 `P` 是 `CJ` 的跳转标号，只登记、不切段。
    for index in range(main_end):
        op, operands = parsed[index]
        if op == "P":
            number = pointer_number(operands[0]) if operands else None
            if number:
                labels.setdefault(("jump", number), []).append(index)

    # 全部 CALL 都收（主程序里也会调子程序）
    for index, (op, operands) in enumerate(parsed):
        if op in _CALL_OPS:
            calls.append({"index": index,
                          "num": pointer_number(operands[0]) if operands else None,
                          "raw": operands[0] if operands else "",
                          "text": texts[index]})

    if first_fend is None:
        return segments, {"labels": labels, "calls": calls,
                          "fend_at": [], "end_at": end_at}

    # 子程序区：第一个 FEND 之后、END 之前
    limit = end_at if end_at is not None and end_at > first_fend else len(instructions)
    current = None
    for index in range(first_fend + 1, limit):
        op, operands = parsed[index]
        if op in _LABEL_OPS:
            if current is not None:
                current["end"] = index
                segments.append(current)
            kind = _LABEL_OPS[op]
            number = pointer_number(operands[0]) if operands else None
            current = {"kind": kind, "label": "%s%s" % (op, number or "?"),
                       "start": index, "end": None, "ret_op": None,
                       "terminated": False}
            if number:
                labels.setdefault((kind, number), []).append(index)
        elif op in _RETURN_OPS:
            if current is not None:
                current["terminated"] = True
                current["ret_op"] = op
                current["end"] = index + 1
                segments.append(current)
                current = None
            # 没有归属的孤立 SRET：不切段，让它留在前后的段里
        elif current is None:
            current = {"kind": "stray", "label": "", "start": index, "end": None,
                       "ret_op": None, "terminated": False}
    if current is not None:
        current["end"] = limit
        segments.append(current)

    # 空主程序（程序一开始就是 FEND）不留空壳
    segments = [seg for seg in segments
                if not (seg["kind"] == "main" and seg["start"] >= seg["end"])]
    return segments, {"labels": labels, "calls": calls,
                      "fend_at": [first_fend], "end_at": end_at}


# ---------------------------------------------------------------- 交叉引用

class Xref:
    """一个程序的软元件交叉引用表。"""

    def __init__(self, program, comments=None):
        self.program = program
        #: 软元件 → 注释（来自容器的 `_DC.db`），只用于把发现写得更可读
        self.comments = comments or {}
        #: device → [{"index", "op", "role", "text"}]
        self.uses = {}
        self.drives = {}          #: device → [(index, op, kind)]
        self.contacts = {}        #: device → [index]
        #: 范围复位：`RST M0 M100` 一次覆盖 M0..M100，中间那些软元件**不会**
        #: 出现在 `uses` 里（只有两个端点会）。形如
        #: `[{"index", "op", "start", "end", "text"}]`。
        #: `R03`/`R04` 判「有没有复位路径」必须查这里——只看 `uses` 等于只看
        #: 两个端点，实测 `R04` 的 4 条发现在真实工程上全是这么误报出来的。
        self.reset_ranges = []
        self.has_end = False
        self.has_end_block = False
        self.has_sfc = False
        self.count = 0
        #: 分区（主程序 / 各子程序 / 游离代码），由 `build_xref` 填
        self.segments = []
        self.labels = {}
        self.calls = []
        self.fend_at = []
        #: 指令原文，按指令下标对齐——写证据时不用再回头取
        self.texts = []
        #: 助记符与操作数，按指令下标对齐（走 `mnemonic`/`operands` 字段，
        #: 不走文本——`P 0` 的文本是 `"P0"`，切不出操作数）
        self.mnemonics = []
        self.operands = []
        #: 梯级（每个 `LD` 家族开一个新梯级），由 `build_xref` 填
        self.rungs = []
        #: CPU 的 IO 点数（来自 `UnitConfig.dat`），形如
        #: `{"inputs": 16, "outputs": 16, "model": "FX5U-32MR/ES"}`
        self.io_range = None
        #: 模拟量通道的使能状态（来自 `.w3pa` 的 `NID_ADChange_0N`），形如
        #: `{"SD6020": {"channel": "模拟量输入通道 1", "enabled": False, ...}}`
        self.analog = None
        self.axes = None
        #: 输入中断的配置（来自 `.w3pa` 的 `NID_HSIO_ICheck_Interrupt_*`），形如
        #: `{"rise": ["X0"], "fall": [], "both": [], "available": True}`
        self.interrupts = None
        #: **本工程**（不是本程序）里有没有 `EI` 使能中断。`EI` 改的是 CPU 的
        #: 全局中断允许状态，写在哪个程序里都算，所以由 `review_project` 扫完
        #: 全部程序再填——单看一个程序会误判。
        self.project_ei = False
        #: 上面那个结论**是否可信**。有程序读不出来、或有对齐失败时，没找到 `EI`
        #: 只说明「在能读到的部分里没找到」，不等于全工程没有——这时不能报 `R26`。
        self.project_ei_known = True

    def add(self, index, op, operands, text):
        if op in _SFC_OPS:
            self.has_sfc = True
        if op == "END":
            self.has_end = True

        device = contact_device(op, operands)
        if device:
            self.uses.setdefault(device, []).append(
                {"index": index, "op": op, "role": "触点", "text": text})
            self.contacts.setdefault(device, []).append(index)
            return

        device, kind = drive_target(op, operands)
        if device:
            self.uses.setdefault(device, []).append(
                {"index": index, "op": op, "role": "驱动", "text": text})
            self.drives.setdefault(device, []).append((index, op, kind))
            return

        # 复位单独记一类：`OUT Y0` + `RST Y0` 是**正常的复位写法**，不能算双线圈。
        # 后续操作数是范围终点（`RST M0 M100`），记成「范围」而不是「复位」——
        # 说 `M100` 被复位了会让人以为它被单独复位。
        if op in _RESET_OPS:
            for position, operand in enumerate(operands):
                if not is_device(operand):
                    continue
                self.uses.setdefault(operand, []).append({
                    "index": index, "op": op,
                    "role": "复位" if position == 0 else "范围",
                    "text": text})
            # 范围复位单独留一份完整记录：`RST M0 M100` 覆盖的是**一整段**，
            # 中间那些软元件在 `uses` 里一个字都没有。只记两个端点等于告诉
            # 后面「M1 从来没被复位过」——实测就是这么把 7 个设备全报错的。
            endpoints = [operand for operand in operands if is_device(operand)]
            if len(endpoints) >= 2:
                self.reset_ranges.append({
                    "index": index, "op": op,
                    "start": endpoints[0], "end": endpoints[1],
                    "text": text})
            return

        # 其余指令（MOV/ADD/CMP/…）只记引用，不判读写：参数位次要靠完整指令表，
        # 猜错就会把「范围终点」当成「读取」，产生成片误报。
        for operand in operands:
            if is_device(operand):
                self.uses.setdefault(operand, []).append(
                    {"index": index, "op": op, "role": "引用", "text": text})

    def total_uses(self):
        return sum(len(items) for items in self.uses.values())

    def reset_covered(self, device):
        """`device` 落在哪些**范围复位**里（`RST M0 M100` 覆盖 M0..M100）。

        **只回答「有没有可能被复位」，不回答「什么时候复位」**——范围复位的
        起止是软元件编号、不是指令位置，覆盖了不等于那条复位就落在你想的那一段。
        需要判「某一对指令之间有没有复位」的，这个接口帮不上忙（1.63.0 的 `R03`
        用过带区间参数的版本，1.64.0 换判据后没人用了，参数已删）。

        **编号进制按十进制解释**。X/Y 的实际进制取决于机型（FX5U 的输入输出
        是 8 进制、iQ-R 是 16 进制），这里不去猜：同一个字符串按十进制解释
        总是**大于等于**按八进制解释，所以算出来的区间只会偏宽。偏宽的后果
        是把「其实没覆盖」当成覆盖 → **少报一条**，不会凭空多报一条。这条
        判据的用途就是「别把有复位路径的说成没有」，所以宁可漏。

        **族必须相同**：`RST M0 M100` 不能覆盖 `D0`。
        """
        target = device_key(device)
        if target is None:
            return []
        covered = []
        for item in self.reset_ranges:
            start = device_key(item["start"])
            end = device_key(item["end"])
            if start is None or end is None:
                continue
            if not (start[0] == end[0] == target[0]):
                continue
            if start[1] <= target[1] <= end[1]:
                covered.append(item)
        return covered


def build_xref(program, instructions, has_end_block=False, comments=None,
               io_range=None, analog=None, axes=None, interrupts=None,
               project_ei=False, project_ei_known=True):
    xref = Xref(program, comments)
    xref.has_end_block = bool(has_end_block)
    xref.io_range = io_range
    xref.analog = analog
    xref.axes = axes
    xref.interrupts = interrupts
    xref.project_ei = bool(project_ei)
    xref.project_ei_known = bool(project_ei_known)
    xref.texts = [(item.get("text") or "") for item in instructions]
    parsed = [container_mod.mnemonic_of(item) for item in instructions]
    xref.mnemonics = [op for op, _ in parsed]
    xref.operands = [list(args) for _, args in parsed]
    xref.rungs = container_mod.split_rungs(instructions)
    segments, info = split_segments(instructions)
    xref.segments = segments
    xref.labels = info["labels"]
    xref.calls = info["calls"]
    xref.fend_at = info["fend_at"]
    for index, item in enumerate(instructions):
        op, operands = split_instruction(item.get("text") or "")
        if not op:
            continue
        xref.add(index, op, operands, item["text"])
        xref.count += 1
    return xref


# ---------------------------------------------------------------- 检查项

#: 置信度三档（对齐工程评审清单的口径）：**确认** / **推断** / **无法确认**。
#:
#: 默认「确认」——绝大多数检查的判据是程序文本里的确定事实（少一个 `END`、
#: 同一条串联链上既常开又常闭），不需要程序之外的信息。只有「结论可能被**程序
#: 之外**的东西反转」的那几项才标「推断」，且**必须同时给 `counter`**（反证：
#: 什么情况下这条结论不成立）。没有反证就不许标「推断」——那等于说「我猜的」。
CONFIDENCES = ("确认", "推断", "无法确认")

#: 每个检查码的**最小改动**：改哪里、改成什么。
#:
#: 评审清单的 7 个要件里，这条最容易写成废话（「建议优化」等于没说）。所以每一条
#: 都要落到「动哪条指令 / 加哪条指令 / 先确认什么」——改法依赖工艺时（比如模拟量
#: 通道配反）就给两条互斥的选择，并说明先确认哪件事，而不是替用户选。
#:
#: **用查表而不是每个调用点各写一份**：31 个调用点共用 24 个码，逐点写必然有漏；
#: 查表 + 一条「每个码都得有」的测试，才能保证新加检查项时不会忘了配改法。
FIXES = {
    "R01": "在主程序末尾补 `END`——`FEND` 只是分区标记，不是程序结束",
    "R02": "各分支用 `OR`/中间位汇总后只留一个 `OUT`；确需保持语义就改 `SET`+`RST`",
    "R03": "删掉多余的那一处，或把它改成真正想写的条件——条件一字不差说明是"
            "复制粘贴后忘了改；`SET` 幂等，两处条件相同等于同一件事写了两遍",
    "R04": "补一条 `RST`（放在停机/复位路径），或在初始化里用 `ZRST` 按区段复位",
    "R05": "同一软元件只留一种驱动方式：全程 `OUT`，或 `SET`+`RST` 成对",
    "R06": "先确认是否由上位机/通信写入；若不是，补驱动梯级，或改用 `M` 这类中间位",
    "R07": "确认是否由 HMI/别的程序写；若不是，补驱动梯级或核对编号是否打错",
    "R08": "补 `P<n>` 子程序段并以 `SRET` 结尾；标号不能与 `CJ` 共用，要另起号",
    "R09": "删掉重复定义，或把被覆盖的那段改成新号——`CALL` 只跳第一个",
    "R10": "在该分区末尾补 `SRET`（子程序）或 `IRET`（中断），否则会串到下一段",
    "R11": "把这段移到 `FEND` 之前，或给它加 `P<n>` 标号并由 `CALL` 调用",
    "R12": "确认是否预留：预留就加注释说明，否则删掉或补 `CALL`",
    "R13": "每多一层分支加一个 `MPS`，中间用 `MRD` 回读，分支读完用 `MPP` 弹栈",
    "R14": "补输出线圈（`OUT`/`SET`/`RST`），或删掉这条只有触点的梯级",
    "R15": "同一软元件在同一链上只取一种极性；两种都要就用 `OR` 分成两条支路",
    "R16": "确认是否接在扩展模块/远程 IO 上；不是就改回物理范围内的编号",
    "R17": "在软元件注释里补信号名——IO 分配表的「信号名称」列取自这里",
    "R18": "给该步补 `LD <条件>` + `SET S<下一步>`；最后一步用 `RETSTL` 收尾",
    "R19": "在流程末尾补 `RETSTL`（或 `RET`）结束步进",
    "R20": "补 `STL S<n>` 段，或把 `SET` 目标改成已定义的步号",
    "R21": "每条 `MC N<k>` 配一条 `MCR N<k>`，嵌套按后进先出闭合",
    "R22": "第 k 层用 `N<k>`：嵌套时级号递增，`MCR` 用当前栈顶的级号",
    "R23": "主控触点改成普通软元件（`X`/`M` 等）；`SM`/`SD` 由系统改写，不能当主控条件",
    "R24": "二选一：把该通道「转换允许」改成允许，或把程序改成读已启用的通道"
            "——先确认现场接的是哪一路",
    "R25": "在参数「高速IO → 输出功能 → 定位 → 输出确认」里给该轴勾一个脉冲输出点"
            "（勾 Y 点，方向点另勾）；或把程序的轴号改成已分配的那个轴",
    "R26": "在主程序初始化处（或需要响应中断的位置之前）加 `EI`；"
            "只在某一段需要中断就 `EI` 后配 `DI`，注意 `DI` 之后的区间不响应中断",
}

#: 每个检查码的**验证方法**：在哪看什么，才能确认这条是真的、或确认改对了。
#:
#: 评审清单的 7 个证据要件里，这一条最容易被写成「建议进一步验证」这种废话。
#: 三条规矩：① **落到动作**——说清在 GX Works3 的哪个界面看、监控哪个软元件、
#: 仿真里怎么推，不写「建议验证」；② **能证伪**——要能推翻这条结论，否则只是
#: 走过场（`R06`/`R07` 的验证就是「从 HMI 写一次，会变说明本条不成立」）；
#: ③ **不与改法重复**——改法答「动什么」，验证答「怎么看它对不对」。
VERIFIES = {
    "R01": "在 GX Works3 里做一次程序检查（或直接编译）——缺 `END` 会报"
           "「未找到 END 指令」；也可以看程序最后一条是不是 `END`",
    "R02": "在软元件批量监视里盯该输出，让两条驱动条件同时成立——输出只跟"
           "**最后一个**线圈走，就是双线圈；GX Works3 的程序检查也会报重复线圈",
    "R03": "在「软元件使用一览」里**查**这几个 `SET` 所在梯级的条件，逐条比对"
           "——**条件一字不差**才是本条，差一个字（哪怕只是 `AND Y0` 和 `AND Y1`）"
           "就说明是并联置位、不成立；确认抄重后把其中一处改成它真正需要的条件",
    "R04": "在「软元件使用一览」里筛该软元件的 `RST`——找得到就不成立（可能是别的"
           "程序或 `ZRST` 复位的），一条都没有才是本条；再仿真跑一轮停机流程，"
           "看该位是否停在 ON",
    "R05": "使用一览里看该软元件是否同时有 `OUT` 与 `SET`；仿真里让 `OUT` 条件"
           "断开，看位是否仍被 `SET` 保持住",
    "R06": "监控该输出点，**从 HMI/通信侧手动写一次**——会变说明是外部写入、"
           "本条不成立；不变才是真缺驱动",
    "R07": "从 HMI 或通信侧手动写一次这个软元件——会变就说明是外部写入、本条不成立；"
           "再查工程里别的程序有没有写它（`--all --root <目录> --csv <输出>` 导出后"
           "按软元件名搜「用法」列）",
    "R08": "对这条 `CALL` 做「跳转目标」查找，或直接编译——指针不存在时编译会报错；"
           "标号写在 `FEND` 之前的，那是 `CJ` 的跳转标号，不算子程序",
    "R09": "在「软元件使用一览」里筛 `P` 标号，看是否两处定义同号；仿真里 `CALL` "
           "只会跳到第一个，第二个永远进不去",
    "R10": "看该分区末尾是不是 `SRET`（子程序）或 `IRET`（中断）；仿真里 `CALL` "
           "一次，看会不会一直串到下一段去",
    "R11": "在梯形图里看 `FEND` 之后还有没有不带标号的梯级——编译不报错，"
           "只能肉眼看；这段永远不会被执行",
    "R12": "对该 `P` 标号做交叉引用，看有没有 `CALL` 指向它；没有就确认是预留"
           "还是漏了调用",
    "R13": "按梯级逐个数 `MPS` 与 `MPP` 是否配平；GX Works3 编译会报栈指令不匹配",
    "R14": "在梯形图里看该梯级右端有没有线圈；仿真里它不影响任何输出，"
           "等于白写",
    "R15": "仿真里让该梯级所有触点条件都满足，看输出是否仍不动作——不动就说明"
           "这条链恒为假；也可以直接做布尔化简核对",
    "R16": "查 CPU 铭牌或参数里的 IO 点数，确认该编号是否存在；不存在就得加"
           "扩展模块或改回范围内的编号",
    "R17": "在 GX Works3 的软元件注释里看该点是否为空——交付文档 IO 分配表的"
           "「信号名称」列就取自这里；若项目本来不要求注释（纯练习工程），"
           "本条不成立，别当缺陷报",
    "R18": "仿真里让流程进入该步，看是否停住不往下走；步内应当有 `SET S<下一步>`",
    "R19": "在 SFC 程序末尾看有没有 `RETSTL`/`RET`；仿真里最后一步执行完，"
           "看是否退出步进而不是停在步里",
    "R20": "在 SFC 里查该步号有没有 `STL` 定义；仿真里 `SET` 之后看流程是否卡死",
    "R21": "逐层数 `MC` 与 `MCR` 的级号是否成对闭合；编译会报主控指令不匹配",
    "R22": "按嵌套深度核对：第 k 层 `MC` 必须用 `N<k>`，`MCR` 必须等于当前栈顶的级号",
    "R23": "查手册确认该 `SM`/`SD` 是否由系统改写——是的话它随时会变，"
           "不能当主控条件",
    "R24": "在参数「模块参数 → 模拟量输入/输出」里看两路的「转换允许」；"
           "再对照现场接线确认信号实际接在哪一路，两边对不上就是配反",
    "R25": "在参数「高速IO → 输出功能 → 定位 → 输出确认」里看该轴勾没勾脉冲输出点；"
           "或跑一次定位，用示波器/万用表看脉冲端子有没有波形",
    "R26": "在程序里搜 `EI`，一条都没有就是本条；仿真里触发一次中断源，"
           "看中断程序里的指令有没有真的执行（比如里面的 `MOV` 有没有生效）",
}


def finding(level, code, program, message, evidence=None,
            confidence="确认", counter=None, devices=None):
    """一条审查发现。

    `counter` 是**反证**：有没有别的写入、别的程序、工艺要求让这个结论反转。
    评审清单里这一条最容易被跳过，也最容易让报告失去可信度——把「看起来像问题」
    当成「已确认的缺陷」，真正的 P1 就会被埋在噪声里。所以凡是标「推断」的，
    反证必须写出来，报告里也会逐条渲染。

    `fix` 是**最小改动**，从 `FIXES` 按检查码查——不在这里逐条传，是为了保证
    新增检查项时不会漏配（有测试守着每个码都得有）。

    `verify` 是**验证方法**，从 `VERIFIES` 按同一个码查：在哪看什么才能确认
    这条是真的、或确认改对了。和 `fix` 分开的理由是这两件事经常被写混——
    改法答「动什么」，验证答「怎么看它对不对」。

    `devices` 是**这条发现讲的是哪几个软元件**，供 CSV 的「备注」列按点挂载。
    不传就退回「拿消息文本正则匹配」，那在消息里出现范围写法时会挂错：`R07`
    的消息带一句 `它们都只有 RST M0 M100 的范围清零`，于是 `M0` 那行会贴上一条
    讲 `M25`/`M26`/`M7`/`M8` 的备注——`M0` 只是范围起点，不是被报的点。
    """
    return {"level": level, "code": code, "program": program,
            "message": message, "evidence": evidence or [],
            "confidence": confidence, "counter": counter,
            "fix": FIXES.get(code), "verify": VERIFIES.get(code),
            "devices": list(devices or [])}


def _label(device, comments):
    """`Y1` → `Y1（矿泉水指示灯）`。没有注释就原样返回。

    容器里的软元件注释对「看懂发现」帮助极大：`Y1 被 2 条指令驱动` 远不如
    `Y1（矿泉水指示灯）被 2 条指令驱动` 直观。
    """
    text = (comments or {}).get(device)
    return "%s（%s）" % (device, text) if text else device


def segment_of(xref, index):
    """指令下标落在哪个分区。"""
    for segment in xref.segments:
        if segment["start"] <= index < segment["end"]:
            return segment
    return None


def where(xref, index):
    """指令下标 → 人类可读位置：`主程序第 3 条` / `P0 第 9 条`。

    跨子程序的双线圈之所以要标出位置，是因为「主程序里 `OUT Y0` 两次」和
    「`P0` 里各一次」是完全不同的问题——前者必错，后者可能是有意的互斥调用。
    """
    segment = segment_of(xref, index)
    if segment is None:
        return "第 %d 条" % (index + 1)
    # 没有子程序的程序只打「第 N 条」——多一个「主程序」前缀纯属噪音
    if len(xref.segments) <= 1:
        return "第 %d 条" % (index + 1)
    if segment["kind"] == "main":
        return "主程序第 %d 条" % (index + 1)
    if segment["kind"] == "stray":
        return "游离代码第 %d 条" % (index + 1)
    return "%s 第 %d 条" % (segment["label"], index + 1)


def _segment_texts(xref, segment, limit=8):
    lines = ["第 %d 条 %s" % (index + 1, xref.texts[index])
             for index in range(segment["start"], segment["end"])]
    if len(lines) > limit:
        lines = lines[:limit] + ["…共 %d 条" % (segment["end"] - segment["start"])]
    return lines


def check_end(xref):
    """没有 END。

    `END` 在容器里**有两种存在形式**：有时是 `MIL` 里的一条指令（`17 END`），
    有时只是一个 `blocktype=5` 的**空块**（块在、指令表里没有 END 这一条）。
    只查指令表会在一半工程上误报，所以两条都要认。
    """
    if xref.has_end or xref.has_end_block:
        return []
    return [finding("warn", "R01", xref.program,
                    "既没有 END 指令也没有 end 块——扫描不会正常收尾")]


def check_double_coil(xref):
    """同一软元件被 ≥2 个驱动指令命中。

    抑制三类合法/已归他处的写法：
    - SFC（有 `STL`）里的 `S` 步进继电器——`SET S0` 多次是正常结构
    - 全部是 `SET` 的重复置位归 R03，不在这里重复报
    - **`OUT` + `SET` 混用归 R05**：只有一个线圈时谈不上「以最下面的线圈为准」
      （`SET` 不是线圈），而且 R05 的结论更准确。实测 `OUT M` + `SET M` 原来
      会同时报 R02、R04、R05 三条，其中 R02 说「以最下面的线圈为准」、R04 说
      「只有 SET 没有 RST」——在混用语境下两句都不成立，`OUT` 每周期就在重写它。
    """
    out = []
    for device, drives in sorted(xref.drives.items()):
        if len(drives) < 2:
            continue
        if xref.has_sfc and device.startswith("S") and is_device(device):
            continue
        kinds = {kind for _, _, kind in drives}
        if kinds == {"set"}:
            continue  # 交给 R03
        ops = [op for _, op, _ in drives]
        coil = [op for op in ops if op in ("OUT", "PLS", "PLF", "ALT")]
        if len(coil) < 2:
            continue
        evidence = ["%s %s" % (where(xref, index), xref.texts[index])
                    for index, _op, _kind in drives]
        # 跨子程序时补一句：静态看不出两个子程序是否互斥调用，不能替用户下结论
        places = []
        for index, _op, _kind in drives:
            segment = segment_of(xref, index)
            if segment is not None and segment["label"] not in places:
                places.append(segment["label"])
        scope = ""
        if len([p for p in places if p]) >= 2:
            scope = "，分布在 %s 里（若这几个子程序互斥调用则可接受，静态判不了）" % (
                " / ".join(p for p in places if p))
        out.append(finding(
            "warn", "R02", xref.program,
            "%s 被 %d 条指令驱动（%s）——输出以**最下面**的线圈为准，"
            "前面的会被覆盖%s" % (_label(device, xref.comments), len(drives),
                                  "/".join(sorted(set(ops))), scope),
            evidence))
    return out


def _set_condition(xref, index):
    """`SET` 所属梯级的条件文本（梯级起点到该指令之间，**排除驱动/复位指令**）。

    排除驱动/复位是为了让「同一条件 + 两个 `SET`」得到同一个序列——否则前一个
    `SET` 会把后一个的条件文本撑长，抄重永远比不出来。
    """
    rung = rung_of(xref, index)
    if rung is None:
        return None
    out = []
    for position in range(rung["start"], index):
        op = xref.mnemonics[position]
        if op in _DRIVE_KINDS or op in _RESET_OPS:
            continue
        out.append(xref.texts[position])
    return tuple(out)


def check_multi_set(xref):
    """同一软元件被 ≥2 处 `SET`，且其中至少两处的**梯级条件一字不差**。

    **`SET` 幂等，多处置位本身不出错**——同一个位被三条梯级各置位一次，和一条
    梯级置位一次，结果完全一样。实测全库 4 条「多次 `SET`」发现，条件全都不同：

    - `三菱运料系统.gx3` 的 `Y2`：`LD M1` / `LD M2` / `LD M3` 三个顺序步下各
      置位一次（`M1 AND T0`、`M2 AND T1`、`M3 AND T2`）；
    - `投币系统.gx3` / `三菱简易投币机.gx3` 的 `M0`：同一个 `MPS` 块的三个并联
      分支（`AND Y0` / `AND Y1` / `AND Y2`），任一件商品出货都置位。

    每一条都能被「并联置位」这一个解释完整讲通，按「一个样本 + 能被另一种解释
    讲通 = 不是证据」不能当缺陷报。所以判据从「`SET` 了几次」收紧到**「条件有
    没有重复」**——两条梯级的条件一字不差，是复制粘贴后忘了改条件的**硬证据**，
    不是「可能」。危险的是 `OUT` 双线圈（后者覆盖前者，归 `R02`）和 `OUT`/`SET`
    混用（归 `R05`），那是覆盖关系，这里是幂等关系。

    **`MPS` 分支内的抄重会漏报**：后续分支的条件文本累积了前面分支的，两条
    看起来就不一样了。宁可漏——判据只报「整条梯级从头抄到尾」这种确定的形状。
    """
    out = []
    for device, drives in sorted(xref.drives.items()):
        if xref.has_sfc and device.startswith("S"):
            continue
        sets = [index for index, op, _ in drives if op == "SET"]
        if len(sets) < 2:
            continue
        groups = {}
        for index in sets:
            condition = _set_condition(xref, index)
            if condition is None:
                continue
            groups.setdefault(condition, []).append(index)
        duplicated = [(condition, indices) for condition, indices
                      in groups.items() if len(indices) >= 2]
        if not duplicated:
            continue
        out.append(finding(
            "warn", "R03", xref.program,
            "%s 有 %d 组 SET 的梯级条件**一字不差**（共 %d 条）——"
            "多半是复制粘贴后忘了改条件"
            % (_label(device, xref.comments), len(duplicated),
               sum(len(indices) for _, indices in duplicated)),
            ["第 %s 条 SET 的条件都是「%s」"
             % ("/".join(str(index + 1) for index in indices),
                " ".join(condition) or "（无条件）")
             for condition, indices in duplicated],
            confidence="推断",
            counter="条件一样、置位同一软元件，如果本来就该两处都置位（比如同一"
                    "动作的两个入口恰好条件相同），这条就是噪音——`SET` 幂等，"
                    "重复置位不影响结果"))
    return out


def check_set_without_reset(xref):
    """SET 了但整个程序没有对应 RST。

    SFC 的 `S` 由 `STL`/`RETSTL` 结构负责复位，不算。

    **范围复位算复位路径**：`RST M0 M100` 覆盖 M0..M100，中间的软元件在
    `uses` 里一个字都没有。只查 `uses` 会把「被整段复位」判成「没有复位」——
    实测这条判据在真实工程上 4 条发现全是这么来的（`M1` 落在 `RST M0 M100`
    里、`Y2` 落在 `RST Y0 Y100` 里），一条真的都没有。反证里本来就写着
    「可能由 `ZRST` 复位」，但判据没去查，等于把免责声明当成了已排除。

    **按程序聚合成一条**：这条带反证（「可能由初始化程序/上位机复位」），
    逐设备各报一条的话同一段反证会重复 N 次——实测一个工程就有 3 个这样的位，
    噪声会盖住别的发现。聚合后仍逐条列证据，定位不受影响。
    """
    missing = []
    for device, drives in sorted(xref.drives.items()):
        if xref.has_sfc and device.startswith("S"):
            continue
        if not any(op == "SET" for _, op, _ in drives):
            continue
        # **同时有 `OUT`/`PLS` 这类每周期重写的驱动时不报**：那种写法下这个位
        # 不存在「置位后一直保持、只能靠断电复位」的问题，`OUT` 自己就是复位
        # 路径。原来照报，一条 `OUT`+`SET` 混用会同时冒出 R02/R04/R05 三条，
        # 其中 R04 这句「停机路径要靠断电」在混用语境下是错的。
        if any(op != "SET" for _, op, _ in drives):
            continue
        resets = [item for item in xref.uses.get(device, []) if item["op"] in _RESET_OPS]
        if resets:
            continue
        if xref.reset_covered(device):
            continue
        missing.append((device, drives))
    if not missing:
        return []
    evidence = []
    for device, drives in missing:
        evidence.extend("%s SET %s" % (where(xref, index), device)
                        for index, op, _ in drives if op == "SET")
    return [finding(
        "info", "R04", xref.program,
        "%d 个软元件只有 SET 没有 RST：%s——停机/复位路径要靠 PLC 断电或整体复位"
        % (len(missing), " ".join(_label(device, xref.comments)
                                  for device, _ in missing)),
        evidence,
        confidence="推断",
        counter="这些位可能本来就该保持到断电，或由上位机/别的程序复位"
                "——本程序里找不到复位路径，不等于系统里没有")]


def check_mixed_out_set(xref):
    out = []
    for device, drives in sorted(xref.drives.items()):
        ops = {op for _, op, _ in drives}
        if "SET" not in ops or "OUT" not in ops:
            continue
        # 顺序决定后果：`SET` 排在 `OUT` 之后，当周期置位是生效的；排在之前，
        # 每次扫描到 `OUT` 都会被清掉。原来一句「置位被下一梯级清掉」把两种
        # 都说死了，而「下一梯级」也不是准确的说法（是下一次执行到那条 `OUT`）。
        order = [("SET" if op == "SET" else "OUT", index) for index, op, _ in drives]
        first_set = min((i for kind, i in order if kind == "SET"), default=0)
        first_out = min((i for kind, i in order if kind == "OUT"), default=0)
        if first_set < first_out:
            effect = ("`SET` 排在 `OUT` 之前——每次扫描到那条 `OUT` 都会把置位清掉，"
                      "`SET` 实际不起作用")
        else:
            effect = ("`SET` 排在 `OUT` 之后——置位当周期有效，但下一周期 `OUT` "
                      "执行时又被覆盖，只在两次扫描之间看得到")
        out.append(finding(
            "warn", "R05", xref.program,
            "%s 既用 OUT 又用 SET——两者语义不同（OUT 每周期重写，SET 只置位），"
            "%s" % (_label(device, xref.comments), effect),
            ["%s %s" % (where(xref, index), xref.texts[index])
             for index, _op, _kind in drives],
            confidence="确认",
            counter="如果这条 `OUT` 的梯级在运行中恒不成立（比如被前面的跳转/主控"
                    "跳过），`SET` 的置位就能保持住——静态看得到两条指令，看不出"
                    "运行时哪条真的执行"))
    return out


def check_output_only_read(xref):
    """输出软元件被当触点读，但没有任何指令驱动它。

    这是**真错误**：读到的是外部写入的值或恒定状态，逻辑几乎肯定不对。

    和 `R07` 同一条规矩：**以数据操作数（「引用」角色）出现过的不报**。
    `BMOV D0 Y0 K8` 这类批量写入不会进驱动表，角色只是「引用」，方向也判不了
    ——报「没有任何指令驱动它」就是假结论。宁可漏报。
    """
    out, ambiguous = [], []
    for device, items in sorted(xref.uses.items()):
        if not device.startswith(_OUTPUT_DEVICES):
            continue
        if xref.drives.get(device):
            continue
        contacts = [item for item in items if item["role"] == "触点"]
        if not contacts:
            continue
        if any(item["role"] == "引用" for item in items):
            ambiguous.append(device)
            continue
        # 「没有置位路径」不等于「没有任何写入」：`RST Y0 Y100` 也是写入，
        # 它把这一段输出全清零。分清楚，别让用户以为工具查过了全部写入。
        covered = xref.reset_covered(device)
        message = ("%s 被当触点读了 %d 次，但整个程序没有置位路径"
                   "（`OUT`/`SET`/`PLS` 一个都没有）"
                   % (_label(device, xref.comments), len(contacts)))
        if covered:
            message += ("——只有 %s 的范围清零，清零后没人置位，读到的一直是 0"
                        % "、".join(sorted({item["text"] for item in covered})))
        out.append(finding(
            "error", "R06", xref.program,
            message,
            ["第 %d 条 %s" % (item["index"] + 1, item["text"]) for item in contacts],
            confidence="推断",
            counter="该输出可能由上位机/通信/其他站直接写入，或本就是外部给定的"
                    "状态点——「本程序没有驱动指令」是事实，「现场不动」是推断"))
    # 「另有 N 个方向未判定」是**跨设备**的信息，塞进每一条消息会重复 N 次；
    # 而且 `ambiguous` 是累积的，放在循环里只有第一条的数是对的（1.62.0 的写法）。
    if out and ambiguous:
        out[0]["message"] += ("；另有 %d 个输出点（%s）以数据操作数出现过、"
                              "方向未判定，未计入"
                              % (len(ambiguous), " ".join(ambiguous)))
    return out


def check_contact_without_drive(xref):
    """中间软元件（M/L/B）被当触点读、且**完全没有写入痕迹**——多半是打错编号。

    输出软元件归 R06，输入软元件本来只读，都不在这里。

    **「以数据操作数出现过」的一律不计入**：`xref.uses` 只记「这条指令用了
    这个软元件」，不记方向。`HSCS K20000 K1 M2` 的第 4 操作数就是置位目标、
    `DSZR K19200 K7680 K1 M2` 的 `M2` 是原点回归完成位——它们都是**写**，
    但角色只是「引用」。以前一律报「本程序里从不驱动」，实测 4 条 R07 里有
    3 条是这样来的，全是假结论。

    反过来，只在 `MOV M0 D0` 里当源操作数读过的也属于「引用」，同样判不了
    ——宁可漏报，不编一个方向。这类数量会在消息末尾报出来，不静默吞掉。

    **只报提示，不报警告**：M 位由 HMI / 上位机 / 另一个程序写入是完全正常的
    写法（SFC 的转换条件尤其如此），容器只看得到本程序，判不了「别处写了」。
    """
    if xref.has_sfc:
        return []  # SFC 的转换条件常由外部置位
    undriven, ambiguous = [], []
    for device, items in sorted(xref.uses.items()):
        if not device.startswith(("M", "L", "B")):
            continue
        if device.startswith(("SM", "SD", "SB", "SW")):
            continue
        if xref.drives.get(device):
            continue
        contacts = [item for item in items if item["role"] == "触点"]
        if not contacts:
            continue
        if any(item["role"] == "引用" for item in items):
            ambiguous.append(device)
        else:
            undriven.append((device, contacts, xref.reset_covered(device)))
    if not undriven:
        return []
    # **按程序聚合成一条**：逐设备各报一条的话，一个教学例程就能刷出 8 条，
    # 把 R02/R03 这类真问题淹掉。聚合后仍然逐条列证据，定位不受影响。
    evidence = []
    for device, contacts, _covered in undriven:
        evidence.extend("第 %d 条 %s" % (item["index"] + 1, item["text"])
                        for item in contacts)
    message = ("%d 个中间软元件被当触点读、但本程序里没有置位路径"
               "（`SET`/`OUT`/`PLS` 一个都没有）：%s"
               % (len(undriven), " ".join(_label(device, xref.comments)
                                          for device, _, _ in undriven)))
    # **「没有置位路径」不等于「没有任何写入」**：`RST M0 M100` 也是写入，它把
    # 这一整段清零。实测这 15 个软元件（单轴 5 + 双轴 4 + 脉冲 6）**全部**落在
    # 范围复位里，旧消息说「既没有线圈写入、也没有数据操作数引用」对每一条都不
    # 准确——用户会以为工具查过了全部写入。分清两类：只有清零（结论仍成立，
    # 清零后没人置位、读到的一直是 0）vs 连写入痕迹都没有（更像编号打错）。
    ranged = [(device, covered) for device, _, covered in undriven if covered]
    clean = [device for device, _, covered in undriven if not covered]
    if ranged and len(ranged) == len(undriven):
        message += ("；它们都只有 %s 的范围清零——清零之后没人置位，"
                    "读到的一直是 0"
                    % "、".join(sorted({item["text"] for _, covered in ranged
                                        for item in covered})))
    elif ranged:
        message += ("；其中 %d 个（%s）只有 %s 的范围清零"
                    % (len(ranged), " ".join(device for device, _ in ranged),
                       "、".join(sorted({item["text"] for _, covered in ranged
                                         for item in covered}))))
    # `clean` 是 `undriven` 的子集，主体已经列过它们了——说「另有」会重复报
    # 同一个名字（实测 `M9` 就这样出现了两次），要用「其中 / 另外」的从属说法。
    if clean and ranged:
        message += ("；另外 %d 个（%s）连写入痕迹都没有，多半是编号打错"
                    % (len(clean), " ".join(clean)))
    elif clean:
        message += ("；它们连写入痕迹都没有，多半是编号打错")
    if ambiguous:
        message += ("；另有 %d 个（%s）以数据操作数出现过、方向未判定，未计入"
                    % (len(ambiguous), " ".join(ambiguous)))
    return [finding(
        "info", "R07", xref.program,
        message,
        evidence,
        confidence="推断",
        # 这条发现讲的就是 `undriven` 这几个点。不传 `devices` 的话，CSV 会按
        # 消息文本正则匹配，把 `RST M0 M100` 里的 `M0` 也当成被报的点。
        devices=[device for device, _, _ in undriven],
        counter="M/L/B 由 HMI、上位机或别的程序写入是完全正常的写法——"
                "容器只看得到本程序，判不了「别处写了」；"
                "「只有范围清零」的那些也可能由通信或别的程序置位")]


# ---------------------------------------------------------------- 子程序结构

def check_call_target(xref):
    """R08 `CALL P5` 但找不到对应的子程序标号。

    三种情况分开说，因为改法完全不同：
    - `P 5` 压根没有 → 漏写子程序
    - `P 5` 在 `FEND` **之前** → 那是 `CJ` 的跳转标号，`CALL` 用不了它
      （三菱规定 `CALL` 与 `CJ` 不能共用同一标号）
    - 有 `P 5` 但被别的 `CALL` 抢了 → 归 R09，不在这里重复报
    """
    out = []
    subs = sorted("P" + number for kind, number in xref.labels if kind == "sub")
    jumps = sorted("P" + number for kind, number in xref.labels if kind == "jump")
    for call in xref.calls:
        number = call["num"]
        if number is None:
            out.append(finding(
                "error", "R08", xref.program,
                "第 %d 条 %s 取不出目标指针" % (call["index"] + 1, call["text"]),
                [call["text"]]))
            continue
        if ("sub", number) in xref.labels:
            continue
        if ("jump", number) in xref.labels:
            out.append(finding(
                "error", "R08", xref.program,
                "第 %d 条 %s 的目标 P%s 在主程序区（FEND 之前），那是 CJ 的跳转标号，"
                "不能当子程序调用——子程序要写在 FEND 之后"
                % (call["index"] + 1, call["text"], number),
                [call["text"]] +
                ["第 %d 条 %s" % (index + 1, xref.texts[index])
                 for index in xref.labels[("jump", number)]]))
            continue
        out.append(finding(
            "error", "R08", xref.program,
            "第 %d 条 %s 找不到对应的 P%s 标号（本程序子程序：%s；跳转标号：%s）"
            % (call["index"] + 1, call["text"], number,
               " ".join(subs) or "无", " ".join(jumps) or "无"),
            [call["text"]]))
    return out


def check_label_duplicate(xref):
    """R09 同一个 `P` 标号定义了多次——`CALL` 只会跳到第一个。

    三菱规定指针标号不能重复使用，`CALL` 与 `CJ` 也不能共用同一标号。
    所以按**数字**跨区统计，不区分 `sub`/`jump`。
    """
    out = []
    seen = {}
    for (kind, number), positions in xref.labels.items():
        seen.setdefault(number, []).extend(
            (kind, index) for index in positions)
    for number, items in sorted(seen.items()):
        if len(items) < 2:
            continue
        places = ["%s第 %d 条" % (
            "" if kind == "sub" else ("跳转标号" if kind == "jump" else "中断"), index + 1)
            for kind, index in items]
        out.append(finding(
            "error", "R09", xref.program,
            "P%s 标号定义了 %d 次（%s）——CALL 只会跳到第一个，其余永不执行；"
            "CALL 与 CJ 也不能共用同一标号"
            % (number, len(items), " / ".join(places)),
            ["第 %d 条 %s" % (index + 1, xref.texts[index])
             for _kind, index in items]))
    return out


def check_subroutine_return(xref):
    """R10 子程序段没有以 `SRET`（中断用 `IRET`）结尾。

    缺返回时执行到段尾会**继续往下走**，串到下一个子程序里去——症状是
    「调了 P0，P1 的动作也跟着动了」。
    """
    out = []
    for segment in xref.segments:
        if segment["kind"] not in ("sub", "isr"):
            continue
        want = "IRET" if segment["kind"] == "isr" else "SRET"
        if segment["terminated"] and segment["ret_op"] == want:
            continue
        if segment["terminated"]:
            out.append(finding(
                "warn", "R10", xref.program,
                "%s 用 %s 结尾，但%s子程序应该用 %s"
                % (segment["label"], segment["ret_op"],
                   "中断" if segment["kind"] == "isr" else "普通", want),
                ["第 %d 条 %s" % (segment["end"], segment["ret_op"])]))
            continue
        out.append(finding(
            "warn", "R10", xref.program,
            "%s 没有 %s 结尾——执行到段尾会继续往下走，串到后面的子程序"
            % (segment["label"], want),
            _segment_texts(xref, segment)))
    return out


def check_stray_code(xref):
    """R11 `FEND` 之后、`END` 之前有不属于任何标号的代码——永不执行。"""
    out = []
    for segment in xref.segments:
        if segment["kind"] != "stray":
            continue
        out.append(finding(
            "warn", "R11", xref.program,
            "FEND 之后有 %d 条指令不属于任何 P/I 子程序——这些代码永不执行"
            % (segment["end"] - segment["start"]),
            _segment_texts(xref, segment)))
    return out


def check_uncalled_subroutine(xref):
    """R12 子程序定义了但没有任何 `CALL` 指向它——死代码。

    比「多写了」更值得说的是**后果**：里面的 `OUT` 全都不执行，所以 R06
    （输出只读未驱动）会因为「看见 OUT 就当已驱动」而漏报。这里点名受影响
    的软元件，等于补上那个漏报。
    """
    out = []
    called = {call["num"] for call in xref.calls if call["num"]}
    for (kind, number), positions in sorted(xref.labels.items()):
        if kind != "sub" or number in called:
            continue
        segment = next((item for item in xref.segments
                        if item["kind"] == "sub" and item["label"] == "P" + number), None)
        driven = []
        if segment is not None:
            for device, drives in sorted(xref.drives.items()):
                if any(segment["start"] <= index < segment["end"]
                       for index, _op, _kind in drives):
                    driven.append(device)
        detail = ""
        if driven:
            detail = "，其中的 %s 永不执行" % " ".join(
                _label(device, xref.comments) for device in driven)
        out.append(finding(
            "info", "R12", xref.program,
            "P%s 定义了但没有任何 CALL 调用%s" % (number, detail),
            ["第 %d 条 %s" % (index + 1, xref.texts[index]) for index in positions]))
    return out


# ---------------------------------------------------------------- 梯级结构

def rung_of(xref, index):
    """指令下标落在第几号梯级。"""
    for rung in xref.rungs:
        if rung["start"] <= index < rung["end"]:
            return rung
    return None


def _rung_head(xref, rung):
    """梯级的首条指令，用来在发现里定位。"""
    return xref.texts[rung["start"]] if rung["start"] < len(xref.texts) else ""


def check_stack_balance(xref):
    """R13 栈指令 `MPS`/`MRD`/`MPP` 在梯级内不配对。

    三菱的栈是 LIFO，`MPS` 压、`MRD` 读栈顶不移除、`MPP` 弹出。所以：
    - `MRD`/`MPP` 前面必须已经有 `MPS`，否则读/弹的是空栈
    - 一个梯级结束时 `MPS` 与 `MPP` 必须相等，否则分支点没闭合

    **判空栈是错误，判没闭合是警告**：空栈是结构上不可能成立的写法；而
    「没闭合」有可能是我的梯级切分（按 `LD` 家族切）没切对，留一点余地。
    """
    out = []
    for rung in xref.rungs:
        depth = 0
        pushes, pops = 0, 0
        for index in range(rung["start"], rung["end"]):
            op = xref.mnemonics[index]
            if op in _STACK_PUSH:
                depth += 1
                pushes += 1
            elif op in _STACK_READ:
                if depth == 0:
                    out.append(finding(
                        "error", "R13", xref.program,
                        "梯级 %d 的 MRD 前面没有 MPS——读的是空栈，取到的值不确定"
                        % rung["number"],
                        ["梯级 %d 开头：%s" % (rung["number"], _rung_head(xref, rung)),
                         "第 %d 条 MRD" % (index + 1)]))
            elif op in _STACK_POP:
                pops += 1
                if depth == 0:
                    out.append(finding(
                        "error", "R13", xref.program,
                        "梯级 %d 的 MPP 前面没有 MPS——弹的是空栈"
                        % rung["number"],
                        ["梯级 %d 开头：%s" % (rung["number"], _rung_head(xref, rung)),
                         "第 %d 条 MPP" % (index + 1)]))
                else:
                    depth -= 1
        if depth > 0:
            out.append(finding(
                "warn", "R13", xref.program,
                "梯级 %d 有 %d 个 MPS 没被 MPP 闭合（MPS %d 个 / MPP %d 个）——"
                "最后一个分支点的结果会错" % (rung["number"], depth, pushes, pops),
                ["梯级 %d 开头：%s" % (rung["number"], _rung_head(xref, rung)),
                 "第 %d–%d 条" % (rung["start"] + 1, rung["end"])]))
    return out


def check_dangling_rung(xref):
    """R14 整条梯级只有触点和栈指令，没有任何输出或功能指令。

    这样的梯级**什么也不做**：触点算完了没人接收结果。常见于删梯级时
    只删了线圈、或把 `OUT` 误删。

    **`END`/`FEND` 不算这条梯级的指令**：`split_rungs` 的最后一个梯级会把
    它们包进去（`end` 到指令表末尾），于是「全是触点」永远判不成立——实测
    这条判据在全库 23 个工程上**一次都报不出来**，就是因为每条悬空梯级后面
    都跟着一个 `END`。
    """
    out = []
    for rung in xref.rungs:
        ops = [xref.mnemonics[index]
               for index in range(rung["start"], rung["end"])
               if xref.mnemonics[index] not in _BLOCK_END_OPS]
        if not ops:
            continue
        if not all(_CONTACT_RE.match(op) or op in _BRANCH_OPS for op in ops):
            continue
        out.append(finding(
            "warn", "R14", xref.program,
            "梯级 %d 只有触点、没有输出——这一梯级什么也不做" % rung["number"],
            _rung_texts(xref, rung)))
    return out


def check_contradictory_rung(xref):
    """R15 同一条**串联链**上，同一软元件既当常开又当常闭触点。

    `LD X0` + `ANI X0` 串联恒为假，整条梯级的输出永远不会动作。

    只判「纯串联链」：遇到 `OR`（并联）/`MPS`（分支点）/`ANB`（块与）就断开
    重算。再深的布尔矛盾（比如跨分支的）不判——那要真做布尔化简，猜错就会
    成片误报。
    """
    out = []
    for rung in xref.rungs:
        chain = {}
        for index in range(rung["start"], rung["end"]):
            op = xref.mnemonics[index]
            if op in _BRANCH_OPS:
                chain = {}
                continue
            if not _CONTACT_RE.match(op):
                continue
            device = contact_device(op, xref.operands[index])
            if not device:
                continue
            # 常闭触点：`LDI`/`ANI`/`ORI` 以及带 `I` 后缀的族
            negative = bool(re.match(r"^(?:LD|AN|OR)I", op))
            chain[device] = chain.get(device, 0) | (2 if negative else 1)
            if chain[device] == 3:
                out.append(finding(
                    "warn", "R15", xref.program,
                    "%s 在同一条串联链上既当常开又当常闭触点——这一梯级恒为假，"
                    "输出永远不会动作" % _label(device, xref.comments),
                    _rung_texts(xref, rung)))
                break
    return out


def check_io_beyond_physical(xref):
    """R16 驱动了超出 CPU 物理点数的输出（或读了超出点数的输入）。

    **这不是错误**。三菱的 X/Y **设备范围远大于物理点数**——32 点 CPU 只有
    16 个输出端子，但 `Y20` 这个设备是存在的，只是没接线。所以是「提示」：
    要么靠扩展模块 / 远程 IO 驱动，要么是编号写错了。

    实测教训：`RST Y0 Y100` 里的 `Y100` 是**范围终点**（复位整个 Y 区），
    不是「用了第 65 个输出」。按「超出点数就报警」会一次误报 9 处——所以这里
    只看**驱动指令**，范围终点在交叉引用里已经是「范围」角色，不进驱动表。

    X/Y 编号是**八进制**：`Y17` 是第 16 个点，`Y20` 才是第 17 个。
    """
    if not xref.io_range:
        return []
    out = []
    for device, drives in sorted(xref.drives.items()):
        limit, kind = _io_limit(xref.io_range, device)
        if limit is None:
            continue
        value = _octal_value(device[1:])
        if value is None or value < limit:
            continue
        out.append(finding(
            "info", "R16", xref.program,
            "%s 超出 CPU 的物理%s点数（%d 点，%s）——该点没有物理端子，"
            "若靠扩展模块/远程 IO 驱动请确认，否则是编号写错"
            % (_label(device, xref.comments), kind, limit,
               xref.io_range.get("model") or "本机 CPU"),
            ["%s %s" % (where(xref, index), xref.texts[index])
             for index, _op, _kind in drives],
            confidence="推断",
            counter="该点可能靠扩展模块/远程 IO 驱动，也可能只是预留未接线——"
                    "三菱的 X/Y 设备范围远大于物理点数，`Y20` 存在但没端子"))
    # 输入侧：读了没接线的点，读到恒 OFF，逻辑会一直不成立
    for device, items in sorted(xref.uses.items()):
        limit, kind = _io_limit(xref.io_range, device)
        if limit is None or device[0] != "X":
            continue
        value = _octal_value(device[1:])
        if value is None or value < limit:
            continue
        contacts = [item for item in items if item["role"] == "触点"]
        if not contacts:
            continue
        out.append(finding(
            "info", "R16", xref.program,
            "%s 超出 CPU 的物理%s点数（%d 点，%s）——该点没有物理端子，读到恒 OFF"
            % (_label(device, xref.comments), kind, limit,
               xref.io_range.get("model") or "本机 CPU"),
            ["%s %s" % (where(xref, item["index"]), item["text"])
             for item in contacts],
            confidence="推断",
            counter="该输入点可能接在扩展模块/远程 IO 上（本工具只读 CPU 本体的"
                    "点数），也可能本就预留未接线"))
    return out


def _io_limit(io_range, device):
    """`Y0` → `(16, "输出")`；不是 X/Y 返回 `(None, None)`。"""
    prefix = device[0]
    if prefix == "Y" and io_range.get("outputs"):
        return io_range["outputs"], "输出"
    if prefix == "X" and io_range.get("inputs"):
        return io_range["inputs"], "输入"
    return None, None


#: FX5U 内置模拟量：数字值寄存器 → 通道使能参数项。`SD` 地址是**型号相关**的
#: （FX5U 内置 2 路 AD + 1 路 DA；FX5UJ/FX5S 不一样），所以只在型号以 `FX5U`
#: 开头时才启用这条检查——认不出型号就不判，猜错会给出错的改法。
#:
#: 依据（`JY997D58701-AA` `29000`「36.1 规格」的「软元件分配」两行）：
#: `SD6020(ch1的A/D转换后的输入数据)`、`SD6060(ch2的A/D转换后的输入数据)`、
#: `SD6180(通道1的输出设定数据)`。1.139.0 之前这里写的是「官方手册与多个来源一致」
#: ——**正是 `references/official-resources.md` 第 4 节说不能写的那种话**：
#: 没法核对。三句原文现在在 `evals/claims.json` 里（`sd6020-alias` / `ad-ch2` /
#: `da-ch1`），`test_claims.py` 有一条判据盯着「这张表里的每个地址都有台账」。
#: 另：**必须在参数里把「A/D 转换允许」设为允许**，否则读到的是无效值。
ANALOG_CHANNELS = (
    ("SD6020", "NID_ADChange_01", "模拟量输入通道 1", "A/D"),
    ("SD6060", "NID_ADChange_02", "模拟量输入通道 2", "A/D"),
    ("SD6180", "NID_DAChange", "模拟量输出通道 1", "D/A"),
)


def analog_config(meta):
    """从 `.w3pa` 解出「模拟量通道是否启用」，供 `R24` 与程序用法交叉核对。

    返回 `{SD 地址: {"channel","node","direction","enabled"}}`。**型号认不出
    （不是 `FX5U*`）、或参数里没有该节点时返回空**——`SD` 地址随型号变，
    猜一个错的地址去报警，比不报糟得多。
    """
    model = (meta.get("model") or "").upper()
    if not model.startswith("FX5U"):
        return {}
    names = param_db.node_names()
    if not names:
        return {}
    # 参数组里的逐项值摊平：节点名 → 记录（同一节点多组出现时取第一个）
    values = {}
    for group in meta.get("params") or []:
        for item in group.get("items") or []:
            name = names.get(item["node"])
            if name and name not in values:
                values[name] = item
    kinds = param_db.item_kinds(series=_series_of(model))
    out = {}
    for device, node, channel, direction in ANALOG_CHANNELS:
        item = values.get(node)
        if item is None or item.get("value") is None:
            continue
        kind, _default = _kind_of(kinds, node)
        if kind != "ComboBool":
            continue
        out[device] = {"channel": channel, "node": node,
                       "direction": direction,
                       "enabled": bool(item["value"])}
    return out


def check_axis_disabled(xref):
    """`R25`：程序用 `K{n}` 指定了轴 n，但参数里该轴没分配脉冲输出点。

    `R24` 查模拟量通道，这条查定位轴——同一类「参数 × 程序对账」。

    **轴号的写法有两种，这里只认 `K1..K4`**：FX5U 支持 `PLSY … K1`（轴号）和
    `PLSY … Y0`（兼容 FX3U 的旧写法），但旧写法不依赖参数里的输出确认表，
    拿它去比会误报。认不准就不判。

    **判据是「输出确认表全空」**：参数里 `NID_HSIO_OCheck_C{n}PulseOutputPulse`
    （以及 `…Cw`/`…Ccw`，视输出模式）是一张 16 项勾选表，勾上的元素就是分配到的
    Y 点。实测 `三菱高速脉冲-双轴.gx3`：C2 勾 `[1]`→`Y1`、方向 `[5]`→`Y5`，
    C3 勾 `[2]`→`Y2`、`[6]`→`Y6`；`三菱高速脉冲-单轴.gx3` 只勾 C1（`[0]`→`Y0`、
    `[4]`→`Y4`）。**C1–C4 就是轴1–轴4**，与程序里用的轴号逐个对得上（双轴用 K2/K3、
    单轴用 K1），四工程零例外。

    表全空 = 这个轴没有任何端子会出脉冲，`DRVI`/`DSZR` 执行了也看不到动作。

    ## 映射的出处（1.142.0 补）

    「脉冲点 = `Y(轴-1)`」有**两处手册原文**，已进台账（`evals/claims.json`）：

    * `JY997D58701-AA` `23000` 轴通用参数脚注：`固定为轴编号-1的输出软元件(Y)`
    * `JY997D58701-AA` `27000`「35.1 脉冲输出、旋转方向输出的LED状态」逐轴表：
      `脉冲输出端PULSE(脉冲串)Y0Y1Y2Y3`（轴1→Y0、轴2→Y1、轴3→Y2、轴4→Y3）

    「方向点 = `Y(轴+3)`」**没有逐轴原文**：同一页把 CPU 模块的方向输出写成范围
    `Y0～Y17`，只对高速脉冲输入输出模块给了 `Y+4`/`Y+5`（基址+4/+5）。所以
    `Y(轴+3)` 是「模块基址+4」加四工程实测的类推，**不是手册逐字结论**。
    这条不影响判据——`assigned` 只看勾选表非空，不解析方向点。

    ## 三处已知边界（前两条钉在 `ReviewProgramTests` 的
    `test_axis_direction_only_counts_as_assigned_known_gap` /
    `test_axis_config_skips_fx5s_known_gap` 里）

    1. **只勾方向点也算「已分配」**：`assigned = bool(devices)`，三张表的勾选混在
       一起。若用户只勾了 `[4]`（Y4，方向）没勾 `[0]`（Y0，脉冲），判据不报，
       而这个轴实际不会出脉冲。**这是漏判方向**，改它需要一份「只勾方向」的真实
       参数样本——目前没有，所以只钉不改。
    2. **只认 `K1..K4`**：手册里 FX5 写法的轴号是 `K1～K12`（扩展模块到 12 轴）。
       `K5`–`K12` 一律不判——CPU 模块工程碰不到，硬判会把扩展模块工程报错。
    3. **只判 `FX5U*` 前缀**：手册写明 `FX5S/FX5U/FX5UC` 都是 `Y0～Y3`、`FX5UJ`
       是 `Y0～Y2`，但 `FX5S` 不匹配这个前缀，于是 FX5S 工程的定位轴**根本不查**。
       想扩到 FX5S 需要一份 FX5S 工程的 `.w3pa` 确认节点名一致；节点名不存在时
       `seen` 为假、该轴直接不进结果，所以扩过去本身是安全的——**缺的是样本，
       不是代码**。
    """
    if not xref.axes:
        return []
    # **按轴聚合**：一个工程里有 7 条 `PLSY … K3`，逐条报就是 7 条一模一样的
    # 消息，只有证据行不同（实测 `三菱高速脉冲-单轴.gx3` 注入轴号后正是这样）。
    # 同一个「这个轴没分配输出」是一件事，不是七件事——`R04`/`R07` 早就按设备
    # 聚合了，这里同理。
    missing = {}
    for index, mnemonic in enumerate(xref.mnemonics):
        position = AXIS_INSTRUCTIONS.get(mnemonic)
        if position is None:
            continue
        operands = xref.operands[index]
        if len(operands) <= position:
            continue
        axis = _axis_number(operands[position])
        if axis is None:
            continue
        config = xref.axes.get(axis)
        if config is None or config["assigned"]:
            continue
        missing.setdefault(axis, []).append(index)
    out = []
    for axis, indices in sorted(missing.items()):
        out.append(finding(
            "warn", "R25", xref.program,
            "程序用了轴 %d 的定位指令（%d 处），但参数里轴 %d 没有分配脉冲输出点"
            "（输出确认表全空）——指令会执行，脉冲却不会从任何端子输出"
            % (axis, len(indices), axis),
            ["第 %d 条 %s" % (index + 1, xref.texts[index]) for index in indices]))
    return out


#: 定位/脉冲指令 → **轴号所在的操作数下标**（0 起）。
#:
#: 只收操作数位置确定的几条：`DSZR`/`DRVI`/`DRVA` 的第 3 个操作数是轴号
#: （前两个是近点/原点信号或距离/速度，第 4 个是完成标志），`PLSY` 的第 3 个是
#: 输出（轴号或 `Y`），`PLSR` 的第 4 个是输出（多一个加减速时间）。
#: **`DRVT`（表格运行）轴号在别的位置、`PWM` 不是定位**，一律不判——判不准就不报。
#:
#: 位置来自 FX5 编程手册 `JY997D58901-Y` 的操作数表（`--instr DDRVA` 可复现）：
#: 每个定位指令都有**两个变体**——「指定了FX3兼容操作数」时这一位是输出脉冲的
#: **位软元件(Y)编号**（`0～3`），「指定了FX5操作数」时是**轴编号**（`K1～K12`）。
#: 两种变体位置相同，所以这张表对两种写法都成立；而 `_axis_number` 只认 `K([1-4])`，
#: 实际只处理 FX5 写法，Y 写法直接跳过。
#:
#: **`PLSR`/`DPLSR` 是 FX3 指令，FX5 不支持**——FX5 用户手册（应用篇）
#: `JY997D58701-AA` 附10「代替功能」原文：「从PLSR/DPLSR指令调换至DRVI/DDRVI指令…
#: 可用DRVI/DDRVI指令调换FX3的PLSR/DPLSR(带加减速的脉冲输出)指令」。这两条留着是
#: 为了读入 FX3 兼容程序时不静默漏判，**不是 FX5 的能力**；FX5 编程手册里查不到这两条。
AXIS_INSTRUCTIONS = {
    "DSZR": 2, "DDSZR": 2,
    "DRVI": 2, "DDRVI": 2,
    "DRVA": 2, "DDRVA": 2,
    "PLSY": 2, "DPLSY": 2,
    "PLSR": 3, "DPLSR": 3,
}

#: 每根轴的三张输出确认表（勾选表，16 项对应 Y0–Y17）。
#: 任一张勾了就算「已分配」——`Cw`/`Ccw` 是 CW/CCW 模式下的两路，`Pulse` 是
#: PULSE/SIGN 模式下的脉冲路。
AXIS_OUTPUT_NODES = (
    "NID_HSIO_OCheck_C%dPulseOutputPulse",
    "NID_HSIO_OCheck_C%dPulseOutputCw",
    "NID_HSIO_OCheck_C%dPulseOutputCcw",
)


def _axis_number(operand):
    """`K2` → 2；`Y1` → None（旧写法不依赖输出确认表，比了会误报）。"""
    match = re.fullmatch(r"K([1-4])", (operand or "").strip())
    return int(match.group(1)) if match else None


def _is_checked(value):
    """勾选表的元素是否被勾上。

    元素在这一层可能是**原始码元**（`0x25cb` = `○`、`0x20` = 空格），也可能是
    已经渲染成字符的 `○`/空格——两种都要认，否则真实工程会抛 `AttributeError`
    （整数没有 `.strip()`）。
    """
    if isinstance(value, int):
        return value not in (0, 0x20)
    if isinstance(value, str):
        return bool(value.strip()) and value != " "
    return bool(value)


def axis_config(meta):
    """从 `.w3pa` 解出「每根轴有没有分配脉冲输出点」，供 `R25` 对账。

    返回 `{轴号: {"assigned": bool, "devices": [Y...]}}`。**型号不是 `FX5U*`、
    或参数里压根没有输出确认表时返回空**——轴数与 `Y` 分配随型号变，猜不得。
    """
    model = (meta.get("model") or "").upper()
    if not model.startswith("FX5U"):
        return {}
    names = param_db.node_names()
    if not names:
        return {}
    values = {}
    for group in meta.get("params") or []:
        for item in group.get("items") or []:
            name = names.get(item["node"])
            if name and name not in values:
                values[name] = item
    out = {}
    for axis in range(1, 5):
        devices = []
        seen = False
        for template in AXIS_OUTPUT_NODES:
            item = values.get(template % axis)
            if item is None:
                continue
            elements = item.get("elements") or {}
            if not elements:
                continue
            seen = True
            devices.extend("Y%d" % index for index, value in sorted(elements.items())
                           if _is_checked(value))
        if seen:
            out[axis] = {"assigned": bool(devices), "devices": devices}
    return out


def axis_output_devices(meta, names=None):
    """`{Y 软元件: {"axis": n, "kinds": ["Pulse"|"Cw"|"Ccw", …]}}`。

    给 `trace_signal` 用：**定位输出点在指令表里没有对应的写入**——`DRVI`/`DSZR`
    只写「轴号」，脉冲从哪个 Y 出，是由参数「高速IO → 输出功能 → 定位 → 输出确认」
    决定的。所以「Y0 只有一条 `RST`」不是「没人驱动它」，而是**驱动它的是硬件**。

    **与 `axis_config` 同一份数据、同一套节点名**，区别只在形状：那个按轴给
    「有没有分配」（`R25` 用），这个按软元件给「属于哪根轴、哪张表」（溯源用）。
    两处都从 `AXIS_OUTPUT_NODES` 出发，节点名只有一份。

    `names` 可注入 `{node: 名字}`，只给测试用；默认读 `param_db`。型号不是
    `FX5U*` 或没有输出确认表时返回空——和 `axis_config` 同一条边界。
    """
    model = (meta.get("model") or "").upper()
    if not model.startswith("FX5U"):
        return {}
    if names is None:
        names = param_db.node_names()
    if not names:
        return {}
    values = {}
    for group in meta.get("params") or []:
        for item in group.get("items") or []:
            name = names.get(item["node"])
            if name and name not in values:
                values[name] = item
    out = {}
    for axis in range(1, 5):
        for template in AXIS_OUTPUT_NODES:
            item = values.get(template % axis)
            if item is None:
                continue
            kind = template.rsplit("PulseOutput", 1)[-1]
            for index, value in sorted((item.get("elements") or {}).items()):
                if not _is_checked(value):
                    continue
                entry = out.setdefault("Y%d" % index, {"axis": axis, "kinds": []})
                if kind not in entry["kinds"]:
                    entry["kinds"].append(kind)
    return out


def check_analog_disabled(xref):
    """`R24`：程序用了某个模拟量通道，但参数里那个通道的转换允许是「禁止」。

    实测 `模拟量输入.gx3` 正好是这个情况：程序 `MOV SD6020 D0` 读通道 1，
    而 `NID_ADChange_01`（通道 1 A/D 转换允许）= 0、`NID_ADChange_02` = 1——
    **通道配反了**。所以除了报「读的那个是关的」，还会点出「开着的那个没人读」，
    让人一眼看出是配反而不是漏配。

    `R16` 那种「靠 IO 点数判」的检查只需要型号，这条要的是**参数值**，所以
    `xref.analog` 由 `review_project` 从 `.w3pa` 解好传进来；解不出就不判。
    """
    if not xref.analog:
        return []
    out = []
    for device, config in sorted(xref.analog.items()):
        if config["enabled"]:
            continue
        items = xref.uses.get(device) or []
        if not items:
            continue
        # **A/D 与 D/A 的后果不一样**：输入通道关掉是「读到的数是无效值」，
        # 输出通道关掉是「写进去的数不会真的变成电压/电流」。原来一句
        # 「读到/写进的值无效」把两种混在一起，读的人不知道自己是哪一头。
        effect = ("读到的是无效值" if config["direction"] == "A/D"
                  else "写进去的数不会真正输出成电压/电流")
        message = ("程序用了 %s（%s），但参数里「%s 转换允许」是**禁止**——%s"
                   % (device, config["channel"], config["direction"], effect))
        # 「开着的那个没人读」是最可能的真相：通道配反，不是漏配。
        unused = [other for other, cfg in sorted(xref.analog.items())
                  if cfg["enabled"] and cfg["direction"] == config["direction"]
                  and not (xref.uses.get(other) or [])]
        if unused:
            message += ("；反过来 %s 是「允许」但程序从不碰——"
                        "先确认是不是通道配反了"
                        % "、".join("%s（%s）" % (other, xref.analog[other]["channel"])
                                   for other in unused))
        out.append(finding(
            "warn", "R24", xref.program, message,
            ["%s %s" % (where(xref, item["index"]), item["text"])
             for item in items]))
    return out


#: 输入中断的三张勾选表（16 项 = X0–X17，**八进制编号**）。
#:
#: **这三个是「勾选表」不是「数值表」**：元素值是 `0x25CB`（`○`）表示勾上、
#: `0x20`（空格）表示没勾，与 `NID_HSIO_OCheck_*` 同构。1.53.0 时把这批记成
#: 「16 项语义无证据、不碰」——那是把「3 个节点 × 16 元素」看成了「16 个节点」，
#: 全库 23 个工程都同时有这三个节点、都是 16 元素，结构本身没有疑问。
INTERRUPT_INPUT_NODES = (
    ("rise", "NID_HSIO_ICheck_Interrupt_Rise", "上升沿"),
    ("fall", "NID_HSIO_ICheck_Interrupt_Fall", "下降沿"),
    ("both", "NID_HSIO_ICheck_Interrupt_Both", "两沿"),
)


def interrupt_config(meta):
    """从 `.w3pa` 解出「哪些输入点被设成中断输入」，供 `R26` 与报告对照。

    返回 `{"rise": ["X0"], "fall": ["X1"], "both": [], "available": True}`。
    **型号不是 `FX5U*`、或参数里没有这三个节点时 `available=False`**——没有这份
    数据不等于「没配」，不能据此报警。
    """
    model = (meta.get("model") or "").upper()
    if not model.startswith("FX5U"):
        return {"available": False}
    names = param_db.node_names()
    if not names:
        return {"available": False}
    values = {}
    for group in meta.get("params") or []:
        for item in group.get("items") or []:
            name = names.get(item["node"])
            if name and name not in values:
                values[name] = item
    out = {}
    seen = False
    for key, node, _label in INTERRUPT_INPUT_NODES:
        item = values.get(node)
        elements = (item or {}).get("elements") or {}
        if elements:
            seen = True
        # 元素序号是**十进制位置**，X 编号是**八进制**：第 8 项是 `X10` 不是 `X8`。
        out[key] = ["X" + format(index, "o")
                    for index, value in sorted(elements.items()) if _is_checked(value)]
    out["available"] = seen
    return out


def check_interrupt_disabled(xref):
    """`R26`：程序里有中断程序（`IRET`），但整个工程没有 `EI` 使能中断。

    **判据是纯程序文本，不碰参数。** 三菱手册写的是「PLC 通电运行后默认处于
    中断禁止状态」，所以没有 `EI` 就没有任何中断会被响应——`IRET` 段里的
    `RST`/`MOV` 一行都不会执行。`三菱运料系统.gx3` 是本机唯一带中断程序的工程，
    它同时有 1 条 `EI`，与这条判据一致。

    **`project_ei=False` 只有在证据完整时才算数。** 有程序读不出来、或有对齐
    失败时，`project_ei_known` 为 `False`——那时「没找到 `EI`」只说明能读到的
    部分里没有，报出来就是拿残缺证据下全工程结论，所以这里不出这条。

    **指针编号本身是查得到的**（1.87.0 更正）。这里原先写「`I2` 更可能是高速
    计数器中断」，理由是工程里有 `DHSCS`/`DHSCR`、中断体里是 `DHCMOV`——那是从
    程序内容去猜。**手册里就有编号表**：FX5 的 `I0`～`I15` 是输入中断、
    `I16`～`I23` 才是高速比较一致中断、`I28`～`I31` 内部定时器、`I50`～`I177`
    模块中断（`06008`）。所以 `I2` 就是 `X2` 的输入中断，不是计数器中断。

    **仍然不拿它去和参数对账**，但理由换了：编号 ↔ 中断原因**已定**，还缺的是
    「参数里 `ICheck_Interrupt_Rise` 的第 N 项 ↔ 第 N 点」这一侧，而本机只有
    1 个带中断的工程、没有反例，报出来守不住。所以报告只把**中断原因**标出来
    （`interrupt_cause`），配对仍不做。
    """
    if xref.project_ei or not getattr(xref, "project_ei_known", True):
        return []
    segments = [item for item in xref.segments
                if item["kind"] == "isr" and item.get("ret_op") == "IRET"]
    if not segments:
        return []
    return [finding(
        "warn", "R26", xref.program,
        "程序里有中断程序（%s），但整个工程没有 `EI` 使能中断——"
        "PLC 通电后默认禁止中断，这些段不会被执行"
        % "、".join(item["label"] for item in segments),
        ["第 %d 条 %s（中断程序入口）" % (item["start"] + 1, xref.texts[item["start"]])
         for item in segments],
        confidence="确认",
        counter=None)]


def _octal_value(number):
    """`17` → 15（八进制）。含 8/9 的编号不是合法八进制，返回 None。"""
    try:
        return int(number, 8)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- 软元件清单

#: 软元件前缀 → 中文名。**只写有把握的**：`ST`/`LT`/`LC`/`SB`/`SW`/`DX`/`DY`
#: 本机无样本、叫法也没核实，就只显示前缀不加注解。
DEVICE_LABELS = {
    "X": "输入", "Y": "输出", "M": "内部继电器", "L": "锁存继电器",
    "B": "链接继电器", "F": "报警器", "V": "边沿继电器", "S": "步进继电器",
    "SM": "特殊继电器", "SD": "特殊寄存器", "T": "定时器", "C": "计数器",
    "D": "数据寄存器", "W": "链接寄存器", "R": "文件寄存器",
    "ZR": "文件寄存器（扩展）", "Z": "变址寄存器",
}

#: 清单的分组顺序：先 IO（分配表的主体），再内部软元件。
DEVICE_ORDER = ("X", "DX", "Y", "DY", "M", "L", "B", "F", "V", "S",
                "SM", "SD", "SB", "SW", "T", "C", "D", "W", "R", "ZR",
                "Z", "ST", "LT", "LC")

#: 长的前缀必须排在短的前面，否则 `SM8000` 会被切成 `S`+`M8000`。
_PREFIX_RE = re.compile(
    r"^(SM|SD|SB|SW|ST|LT|LC|ZR|DX|DY|S|X|Y|M|L|F|V|B|W|D|R|Z|T|C)")


def device_prefix(device):
    """`SM8000` → `SM`；`Y17` → `Y`。不是软元件返回 None。"""
    match = _PREFIX_RE.match(device or "")
    return match.group(1) if match else None


def device_number(device):
    """取编号部分用于排序（`XA` → 10；X/Y 按十六进制，其余按十进制）。

    **只用于同族内排序，不代表物理点号**：iQ-F 的 `Y17` 是八进制第 15 点，
    这里按十六进制得到 23；只要同一工程内所有 X/Y 用同一口径，先后次序仍正确。
    """
    prefix = device_prefix(device) or ""
    digits = device[len(prefix):]
    if not digits:
        return 0
    if prefix in ("X", "Y", "DX", "DY"):
        try:
            return int(digits, 16)
        except ValueError:
            return 0
    return int(digits) if digits.isdigit() else 0


#: 系统软元件前缀——它们的注释是 GX Works3 自带的，不是作者写的
_SYSTEM_PREFIXES = frozenset({"SM", "SD", "SB", "SW"})


def is_author_commented(device, comments):
    """这个软元件的注释是不是作者写的。

    排除 `SM`/`SD`/`SB`/`SW`：它们的注释（`SM8000` 的「始终ON」等）是 GX Works3
    内置的，几千条，不代表作者有写注释的习惯。不排除的话「一个注释都没写」的工程
    会显得像「写了几千个」。
    """
    return bool((comments or {}).get(device)) and device_prefix(device) not in _SYSTEM_PREFIXES


def check_missing_output_comment(xref):
    """`R17` 输出点没写注释（提示）。

    交付文档里 IO 分配表的「信号名称」就是软元件注释，输出点没注释等于这张表缺了
    一半。但**只在本程序用到的软元件里有作者注释时才判**——两个原因：

    ① 一个注释都没写的工程报出来是让用户补几十个，那不是「漏了」而是「没这习惯」；
    ② 注释表是**工程级**的，可能残留别的程序/别的工程的注释（实测 `三菱子程序.gx3`
       里有 6 条 `D0=每一度弧度值` 之类的注释，但本程序只用 Y0–Y3、一条都用不上）。
       只看 `comments` 非空会误判，得看**本程序实际用到**的软元件。
    """
    if not any(is_author_commented(device, xref.comments) for device in xref.uses):
        return []

    def _order(device):
        prefix = device_prefix(device)
        return (DEVICE_ORDER.index(prefix) if prefix in DEVICE_ORDER else 99,
                device_number(device))

    missing = []
    for device in sorted(xref.uses, key=_order):
        if device_prefix(device) not in ("Y", "DY"):
            continue
        if (xref.comments or {}).get(device):
            continue
        # **只有「复位/范围」角色的不是真实点位**：`RST Y0 Y100` 的 `Y0` 是起点、
        # `Y100` 是终点，程序里既没读过也没驱动过。以前只排了 `{"范围"}`，于是
        # `Y0` 被当成「没写注释的输出点」报出来——实测 4 条 R17 里 3 条各含一个。
        if {item["role"] for item in xref.uses[device]} <= {"复位", "范围"}:
            continue
        missing.append(device)
    if not missing:
        return []
    return [finding(
        "info", "R17", xref.program,
        "%d 个输出点没写注释：%s——IO 分配表的信号名称取自注释，缺了这些点这张表就缺一半"
        % (len(missing), " ".join(missing)),
        missing,
        confidence="推断",
        counter="若项目本来就不要求输出点注释，可忽略——这条只在「本程序其它点"
                "有作者注释」时才判，一个注释都没写的工程不报。"
                "注意注释表里 `SM`/`SD` 的系统注释有两千多条（GX Works3 内置的"
                "「异常检测」之类），那是**不算作者写的**，别拿总条数当「写过注释」")]


# ---------------------------------------------------------------- SFC（STL 步进）

#: STL 流程的结束指令。`RET` 另算——它同时是子程序返回，只在「有 `STL`」的上下文里
#: 才当成 SFC 结束。
_SFC_END_OPS = frozenset({"RETSTL", "STLRET"})


def sfc_steps(xref):
    """把 `STL` 结构解析成步列表，返回 `(steps, all_sets)`。

    一个步的范围是 `STL Sn` 到下一条 `STL`（最后一个步到 `RETSTL`/`END`）。
    `steps` 每项是 `{"label", "index", "end", "sets"}`，`sets` 只收**步内**的
    `SET Sn`（步外的是初始激活，不算转移）。`all_sets` 收全部 `SET Sn`，含步外。
    """
    steps = []
    for index, op in enumerate(xref.mnemonics):
        if op != "STL":
            continue
        operands = xref.operands[index]
        label = operands[0] if operands else ""
        if label:
            steps.append({"label": label, "index": index,
                          "end": len(xref.mnemonics), "sets": []})

    for position, step in enumerate(steps):
        if position + 1 < len(steps):
            step["end"] = steps[position + 1]["index"]
            continue
        for index in range(step["index"] + 1, len(xref.mnemonics)):
            if xref.mnemonics[index] in _SFC_END_OPS or xref.mnemonics[index] == "END":
                step["end"] = index
                break

    all_sets = []
    for index, op in enumerate(xref.mnemonics):
        if op != "SET":
            continue
        operands = xref.operands[index]
        target = operands[0] if operands else ""
        # 只看 `SET Sn`；`SET M0`/`SET Y0` 不是步转移
        if device_prefix(target) != "S":
            continue
        all_sets.append((index, target))
        for step in steps:
            if step["index"] < index < step["end"]:
                step["sets"].append((index, target))
                break
    return steps, all_sets


def check_sfc_step_without_transition(xref):
    """`R18` 中间步没有转移条件（警告）。

    三菱的规则是「转移条件和转移目标缺一不可，否则程序无法完成步进切换」——
    中间某步没有 `SET Sn`，流程就卡死在那里，后面的步永不执行。

    **最后一步不判**：流程在最后一步结束是正常写法，不需要往外转移。
    """
    steps, _ = sfc_steps(xref)
    if len(steps) < 2:
        return []
    stuck = [step for step in steps[:-1] if not step["sets"]]
    if not stuck:
        return []
    return [finding(
        "warn", "R18", xref.program,
        "%d 个步没有转移条件（`SET`）：%s——流程会卡在这些步，后面的步永不执行"
        % (len(stuck), " ".join(step["label"] for step in stuck)),
        ["第 %d 条 %s" % (step["index"] + 1, xref.texts[step["index"]])
         for step in stuck])]


def check_sfc_missing_ret(xref):
    """`R19` 有 `STL` 但没有 `RETSTL`/`STLRET`/`RET`（错误）。

    三菱的规则是「所有 STL 流程结束后，必须使用 RET 指令使 LD 点返回左母线，
    确保后续普通梯形图程序能够正常执行」。
    """
    if not xref.has_sfc:
        return []
    # `RET` 只在「有 STL」时才当成 SFC 结束——平时它是子程序返回，认了会误判
    if any(op in _SFC_END_OPS or op == "RET" for op in xref.mnemonics):
        return []
    first = next(index for index, op in enumerate(xref.mnemonics) if op == "STL")
    return [finding(
        "error", "R19", xref.program,
        "有 `STL` 但没有 `RETSTL`/`RET`——步进流程不返回左母线，后面的普通梯形图不会执行",
        ["第 %d 条 %s" % (first + 1, xref.texts[first])])]


def check_sfc_set_unknown_step(xref):
    """`R20` `SET Sn` 跳到没有 `STL` 定义的步（错误）。

    含**步外**的 `SET Sn`（初始激活）：`LD M0` + `SET S0` 里的 `S0` 也必须有
    `STL S0`，否则流程从第一步就断。
    """
    steps, all_sets = sfc_steps(xref)
    if not steps:
        return []
    defined = {step["label"] for step in steps}
    lost = [(index, target) for index, target in all_sets if target not in defined]
    if not lost:
        return []
    return [finding(
        "error", "R20", xref.program,
        "%d 处 `SET` 跳到了没有 `STL` 定义的步：%s——目标步不存在，流程断在这里"
        % (len(lost), " ".join(target for _index, target in lost)),
        ["第 %d 条 %s" % (index + 1, xref.texts[index])
         for index, _target in lost])]


# ---------------------------------------------------------------- 主控（MC / MCR）

#: 主控嵌套级号上限：手册规定 `N0`–`N7`，最多 8 级
MC_MAX_LEVEL = 7

#: 主控触点不能用的前缀：手册明确「不可使用特殊继电器」
_MC_BAD_CONTACT = frozenset({"SM", "SD", "SB", "SW"})


def mc_level_ok(level):
    """`N0`–`N7` 才算合法级号。"""
    match = re.match(r"^N(\d+)$", level or "")
    return bool(match) and int(match.group(1)) <= MC_MAX_LEVEL


def mc_frames(xref):
    """把 `MC`/`MCR` 解析成嵌套栈，返回 `(frames, orphans, level_errors)`。

    三菱的规则（联网核实，五个来源一致）：`MC N_ S_` 的 `N` 是嵌套级号，取
    `N0`–`N7`；**不嵌套时可以统一用 `N0`，且 `N0` 次数无限制**；嵌套时级号必须
    按 `N0`→`N1`→… 顺序增大，**每级的返回用对应的 `MCR`，从编号大的开始复位**
    （后开先闭）；`MC` 和 `MCR` 一定要配对。

    所以判据可以压成一条：**第 `depth` 层的 `MC` 级号必须是 `N{depth}`，`MCR`
    的级号必须等于栈顶**。这一条同时覆盖跳级、同级重复和交叉闭合。

    返回：
    - `frames`：`[{"level","device","index","mcr_index","depth"}]`，按出现顺序
    - `orphans`：`[{"index","level","reason"}]`，`reason` 取 `"extra"`（`MCR`
      找不到对应 `MC`）或 `"unclosed"`（`MC` 到最后没闭合）
    - `level_errors`：`[{"index","expected","actual","kind"}]`，`kind` 取
      `"open"`（`MC` 的级号与当前深度不符）或 `"close"`（`MCR` 不是栈顶级号）
    """
    frames, orphans, level_errors = [], [], []
    stack = []
    for index, op in enumerate(xref.mnemonics):
        if op not in ("MC", "MCR"):
            continue
        operands = xref.operands[index]
        level = operands[0] if operands else ""
        if op == "MC":
            depth = len(stack)
            want = "N%d" % depth
            if level != want:
                level_errors.append({"index": index, "expected": want,
                                     "actual": level, "kind": "open",
                                     "depth": depth})
            frame = {"level": level, "index": index, "depth": depth,
                     "device": operands[1] if len(operands) > 1 else None,
                     "mcr_index": None}
            stack.append(frame)
            frames.append(frame)
            continue
        if not stack:
            orphans.append({"index": index, "level": level, "reason": "extra"})
            continue
        top = stack[-1]
        if level != top["level"]:
            # `in_stack` 用来区分两种错法：级号在栈里（交叉闭合）还是压根没有
            # 对应的 `MC`（写错级号）——两者改法完全不同，混着说会给错建议。
            level_errors.append({"index": index, "expected": top["level"],
                                 "actual": level, "kind": "close",
                                 "depth": top["depth"],
                                 "in_stack": [item["level"] for item in stack]})
        top["mcr_index"] = index
        stack.pop()
    for frame in stack:
        orphans.append({"index": frame["index"], "level": frame["level"],
                        "reason": "unclosed"})
    return frames, orphans, level_errors


def check_mc_pairing(xref):
    """`R21` `MC`/`MCR` 没配对（错误）。

    缺 `MCR` 时主控**不解除**，后面的程序全在主控条件下执行——主控触点一断，
    后面本该独立动作的输出也一起停，症状是「按了急停恢复，后面的手动操作全失效」。
    多 `MCR` 则是配对写错，多出来的清除会提前把外层主控解除掉。

    **有级号对不上时不报「未闭合」**：栈是按级号逐层弹的，一个 `MCR` 级号写错
    就会把外层弹掉，剩下的「未闭合」只是那个写错的后果。这时只报 `R22`（指向
    写错的那一条），比再补一条指错位置的 `R21` 更有用。
    """
    _frames, orphans, errors = mc_frames(xref)
    if not orphans:
        return []
    out = []
    mismatched = any(item["kind"] == "close" for item in errors)
    unclosed = [item for item in orphans if item["reason"] == "unclosed"]
    extra = [item for item in orphans if item["reason"] == "extra"]
    if unclosed and not mismatched:
        out.append(finding(
            "error", "R21", xref.program,
            "%d 个 `MC` 没有对应的 `MCR`：%s——主控不解除，后面的程序全在主控条件下执行"
            % (len(unclosed), " ".join(item["level"] for item in unclosed)),
            ["第 %d 条 %s" % (item["index"] + 1, xref.texts[item["index"]])
             for item in unclosed]))
    if extra:
        out.append(finding(
            "error", "R21", xref.program,
            "%d 个 `MCR` 找不到对应的 `MC`：%s——多余的主控清除会提前解除外层主控"
            % (len(extra), " ".join(item["level"] for item in extra)),
            ["第 %d 条 %s" % (item["index"] + 1, xref.texts[item["index"]])
             for item in extra]))
    return out


def check_mc_nesting(xref):
    """`R22` 主控嵌套级号不合法（错误）。

    三种情形共用一条判据（第 `depth` 层的 `MC` 必须是 `N{depth}`，`MCR` 必须是
    栈顶级号）：级号越界、跳级/同级重复、交叉闭合。改法不同，所以逐条在证据里
    说清「这条错在哪、应该写成什么」。
    """
    _frames, _orphans, errors = mc_frames(xref)
    if not errors:
        return []
    evidence = []
    for item in errors:
        index = item["index"]
        actual, expected = item["actual"], item["expected"]
        if not mc_level_ok(actual):
            why = "级号 `%s` 超出 `N0`–`N%d`" % (actual, MC_MAX_LEVEL)
        elif item["kind"] == "close":
            if actual in (item.get("in_stack") or []):
                why = ("想闭 `%s`，但当前最内层是 `%s`——嵌套必须后开先闭"
                       "（先 `MCR %s` 再 `MCR %s`）"
                       % (actual, expected, expected, actual))
            else:
                why = ("想闭 `%s`，但栈里没有活动的 `MC %s`"
                       "（当前最内层是 `%s`）" % (actual, actual, expected))
        else:
            why = "第 %d 层应开 `%s`，不是 `%s`" % (
                item.get("depth", 0) + 1, expected, actual)
        evidence.append("第 %d 条 %s：%s" % (index + 1, xref.texts[index], why))
    return [finding(
        "error", "R22", xref.program,
        "%d 处主控嵌套级号不对——级号取 `N0`–`N%d`，嵌套时从 `N0` 起逐级递增、"
        "每级用对应的 `MCR` 从编号大的开始复位" % (len(errors), MC_MAX_LEVEL),
        evidence)]


def check_mc_special_contact(xref):
    """`R23` 主控触点用了特殊继电器（错误）。

    手册明确「`S_` 通常指定一个辅助继电器 `M`，**不可使用特殊继电器**」。
    `SM8000`（始终 ON）当主控触点，主控区就永远执行，主控形同虚设；
    `SM`/`SD` 的值由系统改写，主控条件什么时候断不可预测。
    """
    bad = [frame for frame in mc_frames(xref)[0]
           if device_prefix(frame["device"] or "") in _MC_BAD_CONTACT]
    if not bad:
        return []
    return [finding(
        "error", "R23", xref.program,
        "%d 处主控触点用了特殊继电器（%s）——手册规定主控触点不可用特殊继电器，"
        "主控条件由系统改写，什么时候断不可预测"
        % (len(bad), " ".join(frame["device"] for frame in bad)),
        ["第 %d 条 %s" % (frame["index"] + 1, xref.texts[frame["index"]])
         for frame in bad])]


def count_real_devices(xref):
    """真实点位数：排除**只有「复位/范围」角色**的软元件。

    `RST M0 M100` 的**两个端点**都不是被使用的点：`M0` 是范围起点（角色
    「复位」）、`M100` 是终点（角色「范围」）。按 `len(uses)` 数会把它们都算
    进去，清单和统计就对不上。口径与 `device_inventory` / `R17` / `--diff`
    指纹三处保持一致。
    """
    total = 0
    for items in xref.uses.values():
        roles = {item["role"] for item in items}
        if roles <= {"复位", "范围"}:
            continue
        total += 1
    return total


def device_inventory(rows, comments=None):
    """把多个程序的交叉引用合成一张软元件清单。

    返回 `[{"prefix", "label", "devices": [{"device", "comment", "roles",
    "total"}]}]`，按 `DEVICE_ORDER` 分组、组内按编号排序。

    **按地址合并而不是按程序分开**：`X0` 是同一个物理点，跨程序分开列会让人
    以为有两个输入。
    """
    merged = {}
    for row in rows:
        for device, items in row["xref"].uses.items():
            entry = merged.setdefault(device, {})
            for item in items:
                entry[item["role"]] = entry.get(item["role"], 0) + 1
    grouped = {}
    for device, roles in merged.items():
        prefix = device_prefix(device)
        if prefix is None:
            continue
        # **只有「复位/范围」角色的设备不是真实点位**：`RST M0 M100` 里 `M0` 是
        # 范围起点（角色「复位」）、`M100` 是终点（角色「范围」），程序里既没读过
        # 也没驱动过它们。列进清单会让人以为这两个点被用了——实测 `三菱高速脉冲-
        # 单轴.gx3` 的 IO 分配表里就冒出过一行「Y0 ｜ - ｜ 输出 ｜ 复位×1」，
        # 而 `Y0` 只是 `RST Y0 Y100` 的起点。
        if set(roles) <= {"复位", "范围"}:
            continue
        grouped.setdefault(prefix, []).append({
            "device": device,
            "comment": (comments or {}).get(device),
            "roles": roles,
            "total": sum(roles.values()),
        })
    out = []
    for prefix in DEVICE_ORDER:
        if prefix not in grouped:
            continue
        devices = sorted(grouped.pop(prefix), key=lambda item: device_number(item["device"]))
        out.append({"prefix": prefix, "label": DEVICE_LABELS.get(prefix, ""),
                    "devices": devices})
    # 不在顺序表里的前缀（未来新增的）排最后，不丢
    for prefix in sorted(grouped):
        out.append({"prefix": prefix, "label": DEVICE_LABELS.get(prefix, ""),
                    "devices": sorted(grouped[prefix],
                                      key=lambda item: device_number(item["device"]))})
    return out


def _role_summary(roles):
    """`{"触点": 3, "驱动": 1}` → `触点×3 驱动×1`。"""
    order = ("触点", "驱动", "复位", "范围", "引用")
    parts = ["%s×%d" % (role, roles[role]) for role in order if roles.get(role)]
    return " ".join(parts) or "-"


def io_direction(prefix):
    """`X`/`DX` → 输入，`Y`/`DY` → 输出，其余 → `None`。"""
    if prefix in ("X", "DX"):
        return "输入"
    if prefix in ("Y", "DY"):
        return "输出"
    return None


def _is_undriven_output(item, direction):
    """这个 IO 点是「输出、但没有任何 `OUT`/`SET`」吗。

    `三菱运料系统.gx3` 的 `Y1`（卸料）用法只有「复位×3 引用×3」——它由
    `HSCS K20000 K1 Y1` 的第 4 操作数置位，而工具只记「用了」不记方向。
    不标出来，用户会以为这个输出点漏写了驱动。
    """
    return direction == "输出" and not item["roles"].get("驱动")


def usage_text(item, direction, markdown=False):
    """「用法」列的文本：角色摘要 + 输出点无驱动的记号。

    终端清单、Markdown 报告、CSV 三个通道都用这一个函数。分开写的时候实测
    出现过「报告标了 `（无 OUT/SET）`、CSV 那一列还是光秃秃的」——同一批事实
    写两遍，改一处必漏一处。区别只在 Markdown 加反引号，其余一字不差。
    """
    text = _role_summary(item["roles"])
    if _is_undriven_output(item, direction):
        text += "（无 `OUT`/`SET`）" if markdown else "（无 OUT/SET）"
    return text


# CSV 没有表下注脚的位置，这句解释只能落到「备注」列里。
# 不要重复写「无 OUT/SET」——「用法」列里已经有了。
# 例子要列两类：`HSCS`/`DSZR`/`DRVI` 的目标操作数（`三菱运料系统` 的 `Y1`）、
# `ADPRW` 的存放区（`通信` 的 `Y0`）。只写前者，后者就成了没解释的怪现象。
UNDRIVEN_HINT = ("可能由指令的软元件操作数写入（HSCS/DSZR/DRVI 的目标、"
                 "ADPRW 的存放区），也可能是真的漏了驱动")


def _shared_system_comments(inventory):
    """SM/SD 里「一条注释挂了两个以上编号」的：`{注释: [编号…]}`。

    GX Works3 的内置注释是**短标签**，会给相邻两个寄存器同一个名字：本机实测
    `SD10050` 与 `SD10051` 都叫「自节点IP地址」，而手册写的是「自节点IP地址
    [低位]」与「[高位]」。清单里两个编号印同一句话，读的人分不出谁是谁。

    只看 SM/SD：`X`/`Y` 那些点位的注释是人写的，两个点都叫「备用」很正常。
    """
    seen = {}
    for group in inventory:
        if group["prefix"] not in _SYSTEM_PREFIXES:
            continue
        for item in group["devices"]:
            if item["comment"]:
                seen.setdefault(item["comment"], []).append(item["device"])
    return {comment: devices for comment, devices in seen.items()
            if len(devices) > 1}


def format_devices(project, meta, rows, comments=None):
    """软元件清单的终端输出。"""
    inventory = device_inventory(rows, comments)
    total = sum(len(group["devices"]) for group in inventory)
    lines = ["软元件清单 %s ｜ %s ｜ 程序 %d 个 ｜ 软元件 %d 个" % (
        os.path.basename(project),
        meta.get("model") or meta.get("unit") or "-", len(rows), total)]
    if not total:
        lines.append("  （没有引用任何软元件）")
        return "\n".join(lines)
    shared = _shared_system_comments(inventory)
    has_system = False
    for group in inventory:
        title = group["prefix"]
        if group["label"]:
            title += "（%s）" % group["label"]
        lines.append("  %-18s %d 个" % (title, len(group["devices"])))
        direction = io_direction(group["prefix"])
        if group["prefix"] in _SYSTEM_PREFIXES:
            has_system = True
        for item in group["devices"]:
            extra = ""
            if group["prefix"] in _SYSTEM_PREFIXES and item["comment"]:
                twins = [d for d in shared.get(item["comment"], [])
                         if d != item["device"]]
                if twins:
                    extra = "  ← 与 %s 同名" % "、".join(twins)
            lines.append("    %-10s %-20s %s%s" % (
                item["device"], item["comment"] or "-",
                usage_text(item, direction), extra))
    if has_system:
        lines.append("  注：SM/SD 这一列是工程的软元件注释（GX Works3 自带 2935 条内置"
                     "注释），**不是手册里的名称**——多数与手册措辞不同（手册按「自诊断」"
                     "「出错」「低位/高位」写得细，注释是短标签）。"
                     "查手册用 `manual_index.py --device <编号>`。")
    return "\n".join(lines)


def _series_of(model):
    """从 CPU 型号串认出产品系列：`FX5U-32MR/ES` → `FX`、`R04CPU` → `R`。

    只认首字母，不查表——三菱的型号命名就是这么定的（`FX5U`/`FX3U` 是 FX 系列，
    `R04CPU` 是 iQ-R，`L02CPU` 是 iQ-L）。认不出返回 `None`，此时默认值对比退回
    「只看默认值唯一」的老口径（会多报，但不会漏报）。
    """
    text = (model or "").strip().upper()
    for series in ("FX", "R", "L", "Q"):
        if text.startswith(series):
            return series
    return None


def readable_param_groups(groups):
    """能列出内容的参数组：`0 字节 0 记录` 的 `.w3pa` 不算。

    实测 `三菱运料系统.gx3` 的 20 个 `.w3pa` 里有两个是空的，列出来只是噪音。
    **报告与 `--params` 共用这一处判定**——1.68.0 只改了报告，终端仍然列着那
    两个「0 字节 0 条」，同一批事实又写了两遍。
    """
    return [group for group in groups if group["size"] or group["records"]]


def format_params(project, meta, detail=""):
    """`.w3pa` 参数组清单的终端输出。

    `detail` 为空只列组；给了组名（或其中一段）就把这个组的**逐项参数值**打出来。
    """
    groups = meta.get("params") or []
    if detail:
        return format_param_detail(project, groups, detail, meta.get("model"))
    named = [group for group in groups if group["names"]]
    listed = readable_param_groups(groups)
    # 抬头报**文件总数**（那是事实），空文件数单说——否则「共 20 个」下面只列
    # 18 行，读的人会以为少了两行是丢了。
    empty = len(groups) - len(listed)
    head = "参数组 %s ｜ %s ｜ 共 %d 个（具名 %d 个%s）" % (
        os.path.basename(project),
        meta.get("model") or meta.get("unit") or "-", len(groups), len(named),
        "，%d 个空文件未列出" % empty if empty else "")
    lines = [head]
    if not groups:
        lines.append("  （工程里没有 .w3pa）")
        return "\n".join(lines)
    if not listed:
        lines.append("  （%d 个 .w3pa 全是空的——没有可读的参数组）" % len(groups))
        return "\n".join(lines)
    for group in listed:
        lines.append("  %-28s %7d 字节  %4d 条  %s" % (
            " + ".join(group["names"]) or "（无组名）",
            group["size"], group["records"], group["entry"]))
    lines.append("  说明：组名是文件里的明文（UTF-16LE）；文件名是随机哈希，"
                 "看不出内容。加组名可看逐项值，例如 `--params AnalogInput`。")
    return "\n".join(lines)


#: 勾选表里「未勾」的两种存法。空格（`0x20`）是常见的一种；`NID_HSIO_ICheck_
#: Counter_CH1` 里 16 个格有 12 个存的是 `0x00`。**两种都是空**——只认空格会把
#: 12 个 `\x00` 当成「勾了一个看不见的字符」，还会连带把整行标成「改过」。
_PARAM_BLANK_CHARS = frozenset({" ", "\x00"})


def _param_char(value):
    """把 `TypeItem_String` 项的值当成一个 **UTF-16 码元**解出来（`0x25cb` → `○`）。

    高速 IO 的那几张勾选表就是这么存的：每个格子一个字符，`○`（也有 `A`/`B`）
    是勾上、空格或 `\\x00` 是未勾（见 `_PARAM_BLANK_CHARS`）。实测 `模拟量输入.gx3`
    的 77 条 String 数组、1344 个元素**全部**落在可打印区间，没有一个字节是数字。
    """
    if 0 <= value <= 0x10FFFF and not 0xD800 <= value <= 0xDFFF:
        return chr(value)
    return "U+%04X" % value


def _is_blank_char(value):
    """这个 String 值是不是「未勾」。`0x00` 与空格都算。"""
    return _param_char(value) in _PARAM_BLANK_CHARS


def _as_double(value):
    """把 8 字节的值按 IEEE-754 双精度重解。

    容器层只给整数（它不该知道类型），这里把整数按小端拼回 8 字节再解 double
    ——`int.from_bytes(..., "little")` 与 `struct.pack("<Q", ...)` 严格互逆，
    不会有精度损失。
    """
    return struct.unpack("<d", struct.pack("<Q", value & 0xFFFFFFFFFFFFFFFF))[0]


def _param_scalar_text(value, kind=None, width=None):
    """按界面类型渲染单个值。类型缺失时退回整数——**不猜**。

    本机 40 条 `TimeSpan` 记录全部是 8 字节（宽度分布只有 `{8: 40}`），所以
    `width` 缺省（差异输出里拿不到宽度）时也按 double 解；真有 4 字节的才退回整数。
    """
    if kind == "TimeSpan" and width in (None, 8):
        number = _as_double(value)
        return str(int(number)) if number == int(number) else repr(number)
    if kind == "String":
        char = _param_char(value)
        # 「空」不写「空格」：未勾的格子有两种存法（`0x20` 与 `0x00`），写「空格」
        # 对 `0x00` 那些是错的。数组那边同理写「（全空）」。
        return "（空）" if char in _PARAM_BLANK_CHARS else char
    if kind == "ComboBool":
        return "是" if value else "否"
    return str(value)


def _kind_of(kinds, name):
    """从 `param_db.item_kinds()` 的结果里取 `(界面类型, 默认值)`。

    节点没收录时返回 `(None, None)`；**默认值有歧义时 `default` 也是 `None`**
    （见 `param_db.item_kinds()` 的说明）——那种情况下不标「≠默认」。
    """
    entry = (kinds or {}).get(name) or {}
    return entry.get("kind"), entry.get("default")


def _param_default_text(kind, default):
    """默认值的显示文本。空格默认值（勾选表）直接写「空格」，别输出一个看不见的空白。"""
    if default is None:
        return "-"
    if kind == "String" and default in _PARAM_BLANK_CHARS:
        return "空格"
    return default.strip() or "（空）"


def _value_equals_default(value, kind, default):
    """单个值是否等于默认值。判断不了返回 `None`。"""
    if kind == "String":
        # 值只是一个 UTF-16 码元，默认值也只有单字符时才谈得上「相等」。
        # 多字符默认值（本机全库没有，但表结构允许）比不了，返回 None 不误标。
        if len(default) != 1:
            return None
        # **空格与 `\x00` 都算未勾**：勾选表的默认值是 `" "`，但实测有些格子存
        # `\x00`。只比字面值会把这 12 个格子算成「改过」，整行误标。
        char = _param_char(value)
        if char in _PARAM_BLANK_CHARS and default in _PARAM_BLANK_CHARS:
            return True
        return char == default
    number = _as_double(value) if kind == "TimeSpan" else value
    try:
        return abs(number - float(default)) < 1e-9
    except (TypeError, ValueError):
        return None


def _param_differs_from_default(item, kind, default):
    """这条记录是否与 GX Works3 参数界面的默认值不同。

    返回 `True`（不同）/ `False`（相同）/ `None`（判断不了）。数组按「有没有任一
    元素不同」算——勾选表默认全空格，勾上一个格子就算改过。

    **判断不了就不标**：默认值缺失、或默认值不是数字而值也不是字符时返回 `None`，
    宁可少报也不误标「你改过」。
    """
    if default is None:
        return None
    layout = item.get("layout") or "scalar"
    if layout == "array":
        values = list((item.get("elements") or {}).values())
        if not values:
            return None
    elif layout == "list" or item.get("value") is None:
        return None
    else:
        values = [item["value"]]
    marks = [_value_equals_default(value, kind, default) for value in values]
    if any(mark is None for mark in marks):
        return None
    return not all(marks)


def _param_value_text(item, kind=None, default=None, limit=8):
    """把一条参数记录的值渲染成一列文字。

    **必须按界面类型渲染**，不能一律当整数打：同一个 8 字节值，`TimeSpan` 下是
    double（`50`），按整数读是 4632233691727265792；同一个 32 位值，`String` 下
    是一个字符（`0x25cb` = `○`），`ComboBool` 下是「是/否」。类型缺失（没装
    GX Works3 或节点没收录）时退回整数，不猜。

    数组超过 `limit` 个元素截断加省略号；列表/组记录没有可比的值，标「（列表）」
    ——不能拿元素个数冒充参数值。

    数组**全一样就折叠成「N 项 全是 X」**：高速 IO 的参数组里 230 条记录有 100
    多条是 16 个元素全相同的数组，逐项铺开既刷屏又看不出「这条到底有没有内容」。
    `ComboBool` 数组不一样时只报「第几项是」，不把 16 个「否」铺出来。
    """
    layout = item.get("layout") or "scalar"
    width = item.get("width")
    if layout == "array":
        elements = item.get("elements") or {}
        indexes = sorted(elements)
        if kind == "String":
            # 勾选表按「第几格是 ○」报，比打 16 个空格出来清楚得多。
            marked = ["[%d]=%s" % (index, _param_char(elements[index]))
                      for index in indexes
                      if not _is_blank_char(elements[index])]
            if not marked:
                return "%d 项  （全空）" % len(indexes)
            shown = " ".join(marked[:limit])
            if len(marked) > limit:
                shown += " …"
            return "%d 项  %s" % (len(indexes), shown)
        texts = [_param_scalar_text(elements[index], kind, width)
                 for index in indexes]
        if len(set(texts)) == 1:
            return "%d 项 全是 %s" % (len(indexes), texts[0])
        if kind == "ComboBool":
            # 8 个通道里只有 1 个开——铺开是「是 否 否 否 否 否 否 否」，
            # 报「是：[0]」一行就读完了。
            on = [str(index) for index, text in zip(indexes, texts) if text == "是"]
            if len(on) <= limit:
                return "%d 项 是：[%s]" % (len(indexes), "][".join(on))
            off = [str(index) for index, text in zip(indexes, texts) if text != "是"]
            return "%d 项 否：[%s]" % (len(indexes), "][".join(off))
        shown = " ".join(texts[:limit])
        if len(indexes) > limit:
            shown += " …"
        return "%d 项  %s" % (len(indexes), shown)
    if layout == "list":
        return "（列表）"
    if item.get("value") is None:
        return "-"
    return _param_scalar_text(item["value"], kind, width)


def _param_hits(groups, detail):
    """组名（或其中一段）→ 命中的参数组。文本与 JSON 两条路共用同一份判据。"""
    wanted = (detail or "").strip().lower()
    return [group for group in groups
            if any(wanted in (name or "").lower() for name in group["names"] or [])
            or wanted in group["entry"].lower()]


def format_param_detail(project, groups, detail, model=None):
    """某个参数组的逐项值。节点名从 `ParameterDB.db` 的 `NodeIDTbl` 翻译。"""
    hits = _param_hits(groups, detail)
    if not hits:
        known = sorted({name for group in groups for name in group["names"] or []})
        return "找不到参数组 `%s`。已知组名：%s" % (detail, "、".join(known) or "（无）")
    names = param_db.node_names()
    kinds = param_db.item_kinds(series=_series_of(model))
    lines = []
    for group in hits:
        title = " + ".join(group["names"]) or "（无组名）"
        lines.append("参数组明细 %s ｜ %s ｜ %d 条 ｜ %d 字节" % (
            os.path.basename(project), title, group["records"], group["size"]))
        if not names:
            lines.append("  （没找到 ParameterDB.db，只能显示节点 ID——"
                         "设 MITSUBISHI_PARAM_DB 指向它即可显示参数名）")
        # **组记录单独一行**：`NID_AnalogInput` 是组头字段，不是参数值，混在
        # 参数项列表里会被当成「有一个参数等于 11」（`_is_group_record` 的注释）。
        items = group.get("items") or []
        headers = [item for item in items
                   if _is_group_record(names.get(item["node"]) or "", group)]
        if headers:
            lines.append("  组记录 %s（组头字段，不是参数值）" % "、".join(
                names.get(item["node"]) or "0x%04x" % item["node"]
                for item in headers))
        lines.append("  %-34s %-12s %s" % ("参数项", "类型", "值"))
        changed = 0
        untyped = 0
        for item in items:
            if item in headers:
                continue
            name = names.get(item["node"]) or "0x%04x" % item["node"]
            kind, default = _kind_of(kinds, name)
            if not kind:
                untyped += 1
            text = _param_value_text(item, kind, default)
            # 「改过」用**行首星号**，不用行尾标记：值长短差得远（`1000` / `否` /
            # `16 项 [0]=A [1]=B`），行尾标记永远对不齐，扫一眼反而看不出哪几行
            # 改过。星号占固定一列，`grep '^  \*'` 也能直接筛出来。
            mark = "*" if _param_differs_from_default(item, kind, default) else " "
            if mark == "*":
                changed += 1
            lines.append("%s %-34s %-12s %s" % (mark, name, kind or "-", text))
        lines.append("  说明：`参数项` 是 GX Works3 的内部节点名（`ParameterDB.db` 的"
                     " `NodeIDTbl`）——界面上的中文标签")
        lines.append("        存在 MELSOFT 的资源文件里，库里没有 ID→文本的映射"
                     "（`szItemName` 就是个资源 ID），")
        lines.append("        所以只能拿节点名去参数界面里对照。")
        lines.append("        值按 `wItemType` 渲染：`TimeSpan` = 8 字节 IEEE-754 双精度"
                     "（`4632233691727265792` 就是 `50.0`）、")
        lines.append("        `String` = 一个 UTF-16 字符（`○`/`A`/`B` 勾上，空格或"
                     " `\\x00` 未勾）、`ComboBool` = 是/否；")
        lines.append("        类型缺失时退回整数，不猜。")
        lines.append("        行首 `*` = 与出厂默认值不同，本组 %d 项（共 %d 项）；只在"
                     "「该参数项在本系列（%s）下有定义、"
                     % (changed, len(items),
                        _series_of(model) or "型号未识别，退回宽松口径"))
        lines.append("        且全库默认值无歧义」时才比——拿 R 系列的默认值比 FX5 工程"
                     "会得出错的结论。逐项默认值见 `--report` 的「参数改动清单」。")
        if untyped:
            lines.append("        类型列 `-` = 本组 %d 项在参数界面表里没有记录"
                         "（不是界面上的可编辑项，如 `NID_IOL_*` 的总线槽位信息），"
                         % untyped)
            lines.append("        这类项只能按原始整数报，值的含义不明。")
        lines.append("        数组元素是**变长**的（`12 + 值宽度`，同一条里也能不一样），"
                     "索引字段恒为 `0x80000000|序号`；")
        lines.append("        **元素序号对应哪个点仍未解**，`wParallelIndex` 只是 1..N "
                     "的连续编号，不当点位用；")
        lines.append("        通道 1/2 是独立节点（`_01`/`_02`）。软元件类参数只报存储的"
                     "**原始值**：字母和编码规则")
        lines.append("        没有对照样本（2 字节的 `BuiltInUnitDevice` 是 `0`/`235` "
                     "这样的编号，6 字节的又是另一个量级），不猜。")
    return "\n".join(lines)


def param_detail_json(project, groups, detail, model=None):
    """`--params <组名> --json` 的结构版：与 `format_param_detail()` 同选同值。

    这条通道以前不存在——`--json` 分支排在 `--params` 前面，`--params X --json`
    拿到的是**整份审查结果**，`--params` 被静默忽略。而单工程 `--json` 默认又
    不再带 `meta.params[].items`（见 `meta_for_json`），于是「用 JSON 取参数值」
    就没有路了。这条补上，`--full` 是另一条（整份，含全部组）。

    只给字段化的值，不给说明段落——那些是给人在终端看的，机器读不了排版。
    """
    hits = _param_hits(groups, detail)
    if not hits:
        known = sorted({name for group in groups for name in group["names"] or []})
        return {"project": os.path.basename(project), "detail": detail,
                "groups": [], "known": known,
                "error": "找不到参数组 %s" % detail}
    names = param_db.node_names()
    kinds = param_db.item_kinds(series=_series_of(model))
    out = []
    for group in hits:
        items = group.get("items") or []
        rows = []
        for item in items:
            name = (names or {}).get(item["node"]) or "0x%04x" % item["node"]
            kind, default = _kind_of(kinds, name)
            rows.append({
                "node": item["node"],
                "name": name,
                "kind": kind or None,
                "text": _param_value_text(item, kind, default),
                "default": _param_default_text(kind, default),
                # 组记录是组头字段，不是参数值——与文本模式同一判据。
                "group_record": _is_group_record(name, group),
                "changed": _param_differs_from_default(item, kind, default),
            })
        out.append({"entry": group["entry"], "names": group["names"],
                    "size": group["size"], "records": group["records"],
                    "items": rows})
    return {"project": os.path.basename(project), "detail": detail,
            "groups": out, "known": []}


def _param_group_keys(group):
    return {(name or "").lower() for name in group["names"] or []}

def _is_group_record(name, group):
    """组本身也占一条记录（`NID_AnalogInput`），它的值是组头字段不是参数值。

    实测 `NID_AnalogInput` 的值是 11，混在参数里会被当成「有一个参数等于 11」。
    """
    return name.lower().replace("nid_", "", 1) in _param_group_keys(group)


def param_changes(meta):
    """本工程里与出厂默认值不同的参数项，按组归类。

    报告和 CSV 都从这里取，保证两边口径一致。**只收能判的项**：默认值缺失、
    有歧义、或该参数项在本系列下没有定义时 `_param_differs_from_default` 返回
    `None`，不进清单——宁可少列，也不把「我查不到」写成「你改过」。

    本机 23 工程实测：16 个只写梯形图、没动过参数的工程**一条都不报**；真改过的
    7 个工程分别报 24/15/15/10/10/7/1 条（1.73.0 补回变长数组后；之前是
    22/13/13/10/8/5/1 = 72 条），全部落在 `HighSpeedIO`/`InputAnswerTime`/
    `AnalogInput`/`AnalogOutput`/`SerialCommModbus_RTU` 这些它们真用到的组上。

    返回 `[{"group","node","name","kind","text","default"}]`，按组名、节点序排。
    """
    groups = meta.get("params") or []
    if not groups:
        return []
    names = param_db.node_names()
    if not names:
        return []
    kinds = param_db.item_kinds(series=_series_of(meta.get("model")))
    out = []
    for group in groups:
        title = " + ".join(group["names"]) or ""
        for item in group.get("items") or []:
            name = names.get(item["node"]) or "0x%04x" % item["node"]
            if _is_group_record(name, group):
                continue
            kind, default = _kind_of(kinds, name)
            if not _param_differs_from_default(item, kind, default):
                continue
            out.append({"group": title, "node": item["node"], "name": name,
                        "kind": kind or "-",
                        "text": _param_value_text(item, kind, default),
                        "default": _param_default_text(kind, default)})
    return out


def format_report(project, meta, rows, comments=None, problems=None):
    """Markdown 体检报告。

    结构对齐工程上真正在用的交付文档：**IO 分配表**（信号名称就是软元件注释）
    + 内部软元件清单 + 审查发现 + 程序结构。
    """
    inventory = device_inventory(rows, comments)
    total_devices = sum(len(group["devices"]) for group in inventory)
    counts = _level_counts(rows)
    instructions = sum(row["instructions"] for row in rows)
    rungs = sum(len(row["xref"].rungs) for row in rows)
    out = []
    out.append("# 工程体检报告：%s" % os.path.splitext(os.path.basename(project))[0])
    out.append("")
    out.append("> 由 `review_program.py` 离线生成，不编译、不连接 PLC。"
               "软元件名称来自工程里的注释，没写注释的留空。")
    out.append("")
    out.append("| 项 | 值 |")
    out.append("| --- | --- |")
    out.append("| CPU | %s |" % (meta.get("model") or meta.get("unit") or "-"))
    if meta.get("inputs") is not None or meta.get("outputs") is not None:
        out.append("| IO 点数 | %s 点（%s 入 / %s 出） |" % (
            (meta.get("inputs") or 0) + (meta.get("outputs") or 0),
            meta.get("inputs", "-"), meta.get("outputs", "-")))
    out.append("| 程序 | %d 个 |" % len(rows))
    out.append("| 指令 / 梯级 / 软元件 | %d / %d / %d |" % (instructions, rungs, total_devices))
    # 注释覆盖率只算「作者写的」：`SM8000` 那些是 GX Works3 内置的，几千条，
    # 算进去的话覆盖率永远接近 100%，看不出真实情况。
    author = [item for group in inventory for item in group["devices"]
              if device_prefix(item["device"]) not in _SYSTEM_PREFIXES]
    commented = [item for item in author if item["comment"]]
    if author:
        out.append("| 注释覆盖率 | %.1f%%（%d/%d，不含系统软元件） |" % (
            len(commented) * 100.0 / len(author), len(commented), len(author)))
    else:
        out.append("| 注释覆盖率 | -（工程里只有系统软元件） |")
    out.append("| 审查结果 | %s |" % " ｜ ".join(
        "%s %d" % (_LEVEL_LABEL[level], counts[level]) for level in LEVELS))
    if meta.get("unparsed"):
        out.append("| 覆盖边界 | %s（未读语句） |" % _unparsed_text(meta["unparsed"]))
    out.append("")

    io_groups = [group for group in inventory if io_direction(group["prefix"])]
    if io_groups:
        out.append("## 一、IO 分配表")
        out.append("")
        out.append("| 地址 | 信号名称 | 方向 | 用法 |")
        out.append("| --- | --- | --- | --- |")
        undriven_outputs = []
        for group in io_groups:
            direction = io_direction(group["prefix"])
            for item in group["devices"]:
                # 输出点没有 `OUT`/`SET` 要说出来（`usage_text` 里加记号），
                # 表下再给一句为什么可能不是漏写。
                if _is_undriven_output(item, direction):
                    undriven_outputs.append(item["device"])
                out.append("| %s | %s | %s | %s |" % (
                    item["device"], item["comment"] or "-", direction,
                    usage_text(item, direction, markdown=True)))
        out.append("")
        if undriven_outputs:
            out.append("> %s 没有任何 `OUT`/`SET`。可能是由指令的**软元件操作数**"
                       "写进去的（`HSCS`/`DSZR`/`DRVI` 的目标操作数、`ADPRW` 的"
                       "存放区），工具只记「用了」不记方向，判不了；也可能是真的"
                       "漏了驱动。" % "、".join(
                           "`%s`" % device for device in undriven_outputs))
            out.append("")

    inner = [group for group in inventory if group["prefix"] not in ("X", "DX", "Y", "DY")]
    if inner:
        out.append("## 二、内部软元件清单")
        out.append("")
        out.append("| 地址 | 名称 | 用法 |")
        out.append("| --- | --- | --- |")
        for group in inner:
            for item in group["devices"]:
                out.append("| %s | %s | %s |" % (
                    item["device"], item["comment"] or "-",
                    _role_summary(item["roles"])))
        out.append("")
        if any(group["prefix"] in _SYSTEM_PREFIXES for group in inner):
            out.append("> SM/SD 的「名称」是工程里的软元件注释（GX Works3 自带的内置"
                       "注释），**不是手册里的名称**——手册按「自诊断」「出错」"
                       "「低位/高位」写得细，注释是短标签。查手册用 "
                       "`manual_index.py --device <编号>`。")
            out.append("")

    out.append("## 三、审查发现")
    out.append("")
    if meta.get("unparsed"):
        out.append("> **覆盖边界**：本工程有 %s。审查只覆盖梯形图（`MilDB` 指令表），"
                   "ST 块与 FB 体的语句**没有读到**——所以「这个点没人驱动」「这个"
                   "子程序没被调用」这类结论只在梯形图部分成立。这不是「确认没问题」。"
                   % _unparsed_text(meta["unparsed"]))
        out.append("")
    any_finding = any(row["findings"] for row in rows)
    if not any_finding:
        out.append("没有发现。")
    else:
        out.append("| 级别 | 码 | 置信度 | 程序 | 说明 |")
        out.append("| --- | --- | --- | --- | --- |")
        for row in rows:
            for item in row["findings"]:
                out.append("| %s | %s | %s | `%s` | %s |" % (
                    _LEVEL_LABEL[item["level"]], item["code"],
                    item.get("confidence") or "确认",
                    row["program"][:8], item["message"].replace("|", "\\|")))
        out.append("")
        out.append("> **级别**对应工程评审的 P1–P3：错误 = P1（已确认会造成停机/错料）、"
                   "警告 = P2（特定条件失效）、提示 = P3（待确认，需要工艺或硬件信息）。"
                   "**P0（人身/设备安全）不做**——程序审查不能替代安全评审。")
        out.append(">")
        out.append("> **置信度**：确认 = 程序文本里的事实；推断 = 结论可能被**程序之外**"
                   "的东西（上位机/通信/别的程序/工艺要求）反转，逐条证据里写明反证。"
                   "**验证方法**：逐条写在「逐条证据」里——在哪看什么才能确认这条是"
                   "真的、或确认改对了。本工具只做静态判据，不编译、不连机，所以真正"
                   "证实得靠 GX Works3 的程序检查、仿真逐扫描推演或真机试验。")
        out.append("")
        out.append("### 逐条证据")
        out.append("")
        for row in rows:
            for item in row["findings"]:
                out.append("- **%s %s**（`%s`）" % (
                    item["code"], _LEVEL_LABEL[item["level"]], row["program"][:8]))
                for line in item["evidence"]:
                    out.append("  - %s" % line)
                if item.get("counter"):
                    out.append("  - **反证**：%s" % item["counter"])
                if item.get("fix"):
                    out.append("  - **改法**：%s" % item["fix"])
                if item.get("verify"):
                    out.append("  - **验证方法**：%s" % item["verify"])
        out.append("")

    out.append("## 四、程序结构")
    out.append("")
    out.append("| 程序 | 指令 | 梯级 | 软元件 | 来源 | 分区 |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for row in rows:
        subs = [item["label"] for item in row["xref"].segments
                if item["kind"] in ("sub", "isr")]
        out.append("| `%s` | %d | %d | %d | %s | %s |" % (
            row["program"][:8], row["instructions"], len(row["xref"].rungs),
            row["devices"], "MilDB" if row["source"] == "mil" else "LDDB",
            " ".join(subs) or "主程序"))
    out.append("")
    params = meta.get("params") or []
    if params:
        changes = param_changes(meta)
        changed_groups = {}
        for change in changes:
            changed_groups[change["group"]] = changed_groups.get(change["group"], 0) + 1
        out.append("## 五、参数与工程数据（`.w3pa`）")
        out.append("")
        out.append("> 每个 `.w3pa` 是一个具名参数组，组名以明文写在文件里。"
                   "这里列有哪些组、各多大，再单列**与出厂默认值不同的项**"
                   "（交付文档里「参数设置记录」那一栏要的就是这部分）；"
                   "要看某一组的全部逐项值用 `--params <组名>`。")
        out.append("")
        # **跳过 0 字节 0 记录的空 `.w3pa`**：里面什么都没有，列出来只是噪音
        # （实测 `三菱运料系统.gx3` 的 20 个 `.w3pa` 里有两个是空的）。
        listed = readable_param_groups(params)
        if listed:
            out.append("| 参数组 | 大小 | 记录 | 改动项 |")
            out.append("| --- | --- | --- | --- |")
            for group in listed:
                out.append("| %s | %d 字节 | %d | %s |" % (
                    " + ".join("`%s`" % name for name in group["names"]) or "（无组名）",
                    group["size"], group["records"],
                    changed_groups.get(" + ".join(group["names"]), 0) or "-"))
            out.append("")
        else:
            out.append("（本工程没有可读的参数组——`.w3pa` 文件都不存在或全为空）")
            out.append("")
        if changes:
            out.append("### 参数改动清单")
            out.append("")
            out.append("与 GX Works3 参数界面的**出厂默认值**不同的项，共 %d 项。"
                       "默认值缺失、有歧义（同一参数项在不同 CPU 系列下默认值不同）、"
                       "或该参数项在本系列下没有定义时**不列**——宁可少列，"
                       "也不把「查不到」写成「改过」。" % len(changes))
            out.append("")
            out.append("| 参数组 | 参数项 | 类型 | 当前值 | 出厂默认 |")
            out.append("| --- | --- | --- | --- | --- |")
            for change in changes[:REPORT_PARAM_LIMIT]:
                out.append("| %s | `%s` | %s | %s | %s |" % (
                    change["group"] or "-", change["name"], change["kind"],
                    change["text"], change["default"]))
            if len(changes) > REPORT_PARAM_LIMIT:
                out.append("")
                out.append("> 还有 %d 项未列出（上限 %d 行，再多会盖掉上面的审查结论）。"
                           "看全量用 `--params <组名>` 或 `--csv` 导出的"
                           "「参数改动」表。" % (len(changes) - REPORT_PARAM_LIMIT,
                                                REPORT_PARAM_LIMIT))
            out.append("")
        else:
            out.append("**参数全部为出厂默认值**（没有一项与 GX Works3 参数界面的"
                       "默认值不同）。")
            out.append("")
    if problems:
        out.append("## 对齐告警")
        out.append("")
        for problem in problems:
            out.append("- %s" % problem)
        out.append("")
    out.extend(format_interrupts(meta, rows))
    return "\n".join(out)


def format_interrupts(meta, rows):
    """报告的「中断配置」一节：参数侧与程序侧**并列呈现，不做配对判断**。

    这一节只回答「参数里勾了哪些中断输入」「程序里有哪些中断程序」「有没有
    `EI`」，三件事摆在一起让人自己看。

    **程序侧会标出每个指针的中断原因**（`I2` → 输入中断、`I16` → 高速比较一致
    中断…），来自手册 `06008` 的编号表（`INTERRUPT_RANGES`）。但**仍不把指针和
    参数里的输入点配对**——编号这一侧已定，参数侧「第 N 项 ↔ 第 N 点」还没有
    反例守着，见 `check_interrupt_disabled`。
    """
    config = meta.get("interrupts") or {}
    isr = [(row["program"], item)
           for row in rows for item in row["xref"].segments
           if item["kind"] == "isr"]
    if not config.get("available") and not isr:
        return []
    out = ["## 六、中断配置", ""]
    if config.get("available"):
        out.append("| 触发方式 | 参数里勾选的输入点 |")
        out.append("| --- | --- |")
        for key, _node, label in INTERRUPT_INPUT_NODES:
            points = config.get(key) or []
            out.append("| %s | %s |" % (label, " ".join(points) or "（未勾选）"))
        out.append("")
    else:
        out.append("> 参数里没有读到输入中断的配置表（型号非 `FX5U*`、"
                   "或工程里没有这三个节点）——**没有数据不等于没配**，此处不下结论。")
        out.append("")
    if isr:
        out.append("| 程序 | 中断指针 | 中断原因（手册 06008） | 指令条数 | 结束指令 |")
        out.append("| --- | --- | --- | --- | --- |")
        for program, item in isr:
            cause = interrupt_cause(item["label"])
            out.append("| `%s` | `%s` | %s | %d | %s |" % (
                program[:8], item["label"],
                cause or "（不在 FX5 可指定的四段里）",
                item["end"] - item["start"],
                item.get("ret_op") or "（缺）"))
        out.append("")
    else:
        out.append("程序里没有中断程序（`FEND` 之后没有 `IRET` 段）。")
        out.append("")
    if meta.get("project_ei"):
        ei_text = "全工程有 `EI`"
    elif meta.get("project_ei_known", True) is False:
        ei_text = ("**未能确认**全工程是否有 `EI`（有程序读不出来或对齐失败）"
                   "——不下结论")
    else:
        ei_text = "全工程没有 `EI`——中断程序不会被执行（见 `R26`）"
    out.append("> **中断是否使能**：%s。三菱手册：PLC 通电运行后默认处于中断"
               "禁止状态，需要 `EI` 才响应中断。" % ei_text)
    out.append(">")
    out.append("> **指针编号的中断原因已按手册标注**（`I0`～`I15` 输入中断、"
               "`I16`～`I23` 高速比较一致中断、`I28`～`I31` 内部定时器、"
               "`I50`～`I177` 模块中断）。**但「指针 ↔ 参数里第几个输入点」仍不做"
               "配对**：参数侧那一半没有反例守着，配错会把正确工程报成错的。")
    out.append("")
    return out


# ---------------------------------------------------------------- CSV 导出

def _device_findings(findings, device):
    """某个软元件身上挂了哪些审查发现（用于 CSV 的「备注」列）。

    优先用发现自带的 `devices`（这条发现讲的是哪几个软元件）；没有才退回按
    软元件名**精确**匹配消息文本：`Y1` 不能命中 `Y10` 里的 `Y1`，所以左边要求
    不是字母数字、右边要求不是数字。

    **为什么不能只靠正则**：消息里会出现范围写法。`R07` 说「它们都只有
    `RST M0 M100` 的范围清零」，`M0` 在文本里是有的，可它只是范围起点——
    于是 `M0` 那行会贴一条讲 `M25`/`M26`/`M7`/`M8` 的备注，读的人完全对不上。
    正则判不了「这个名字在句子里是主语还是边界」。
    """
    pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(device) + r"(?![0-9])")
    hits = []
    for item in findings:
        named = item.get("devices") or []
        hit = device in named if named else bool(pattern.search(item["message"]))
        if hit:
            hits.append("%s %s" % (item["code"], item["message"]))
    return "；".join(hits)


def csv_io_table(rows, comments=None):
    """IO 分配表：`地址 / 信号名称 / 方向 / 用法 / 备注`。

    列对齐工程交付的 IO 表惯例；「备注」自动挂上该点相关的审查发现，交付时
    就是「这个点要注意什么」，不用再回头翻发现清单。

    输出点没有 `OUT`/`SET` 时，「用法」列带记号、「备注」列说明可能的原因——
    CSV 没有表下注脚的位置，报告里那句话只能落到备注里，否则导出给现场的人
    只看到「复位×3 引用×3」，会当成漏写驱动去改程序。
    """
    findings = [item for row in rows for item in row["findings"]]
    out = [["地址", "信号名称", "方向", "用法", "备注"]]
    for group in device_inventory(rows, comments):
        direction = io_direction(group["prefix"])
        if direction is None:
            continue
        for item in group["devices"]:
            note = _device_findings(findings, item["device"])
            if _is_undriven_output(item, direction):
                note = "；".join(filter(None, [UNDRIVEN_HINT, note]))
            out.append([item["device"], item["comment"] or "", direction,
                        usage_text(item, direction), note])
    return out


def csv_device_table(rows, comments=None):
    """内部软元件清单：`地址 / 信号名称 / 类型 / 用法 / 备注`。"""
    findings = [item for row in rows for item in row["findings"]]
    out = [["地址", "信号名称", "类型", "用法", "备注"]]
    for group in device_inventory(rows, comments):
        if group["prefix"] in ("X", "DX", "Y", "DY"):
            continue
        for item in group["devices"]:
            note = _device_findings(findings, item["device"])
            # CSV 会离开这个工具单独传阅，所以在行内就说清「名称不是手册写法」——
            # 报表没有表下注脚的位置，只能落到备注列。
            if group["prefix"] in _SYSTEM_PREFIXES and item["comment"]:
                note = "；".join(filter(None, [note, "名称为工程注释，非手册写法"]))
            out.append([item["device"], item["comment"] or "",
                        DEVICE_LABELS.get(group["prefix"], group["prefix"]),
                        _role_summary(item["roles"]), note])
    return out


def csv_finding_table(rows):
    """审查发现：`级别 / 编号 / 置信度 / 程序 / 说明 / 证据 / 反证 / 改法 / 验证方法`。

    置信度、反证、改法、验证方法是评审清单的四个要件，导出到交付表也要带上——
    否则读表的人没法区分「程序里确定的事实」和「可能被外部写入反转的推断」，
    不知道该动哪条指令，也不知道改完怎么确认。
    """
    out = [["级别", "编号", "置信度", "程序", "说明", "证据", "反证", "改法", "验证方法"]]
    for row in rows:
        for item in row["findings"]:
            out.append([_LEVEL_LABEL[item["level"]], item["code"],
                        item.get("confidence") or "确认", row["program"],
                        item["message"], " ｜ ".join(item["evidence"]),
                        item.get("counter") or "", item.get("fix") or "",
                        item.get("verify") or ""])
    return out


def write_csv(path, table):
    """写一张 CSV，返回数据行数。

    **UTF-8 BOM + CRLF**，两个都是实测踩过的坑：没有 BOM，Excel 双击打开
    中文全是乱码；没有 CRLF，部分版本的 Excel 会把整个文件挤在一行。
    """
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle, lineterminator="\r\n").writerows(table)
    return max(len(table) - 1, 0)


def csv_param_table(meta):
    """参数改动清单的 CSV 表格（`参数组 / 参数项 / 类型 / 当前值 / 出厂默认`）。

    交付文档里「参数设置记录」那一栏要的就是这个：**只记改过的**，出厂默认值不用
    逐条抄。口径与报告第五节一致（都走 `param_changes`），两边不会打架。
    """
    header = ["参数组", "参数项", "类型", "当前值", "出厂默认"]
    table = [header]
    for change in param_changes(meta or {}):
        table.append([change["group"], change["name"], change["kind"],
                      change["text"], change["default"]])
    return table


def export_csv(project, rows, comments=None, target=None, meta=None):
    """把一个工程的交付表格写成四张 CSV，返回 `[(文件名, 行数)]`。

    第四张「参数改动」只在拿到 `meta`（即读到了 `.w3pa`）时才写——没有参数数据
    时凭空造一张空表会让人以为「这个工程参数没改过」。
    """
    stem = os.path.splitext(os.path.basename(project))[0]
    directory = target or "."
    os.makedirs(directory, exist_ok=True)
    tables = [("IO分配表", csv_io_table(rows, comments)),
              ("软元件清单", csv_device_table(rows, comments)),
              ("审查发现", csv_finding_table(rows))]
    if meta is not None:
        tables.append(("参数改动", csv_param_table(meta)))
    written = []
    for label, table in tables:
        name = "%s_%s.csv" % (stem, label)
        written.append((name, write_csv(os.path.join(directory, name), table)))
    return written


def _delta(before, after):
    """`120 → 145（+25）`；没变化就不带括号。"""
    change = after - before
    if not change:
        return "%d → %d" % (before, after)
    return "%d → %d（%+d）" % (before, after, change)


# ---------------------------------------------------------------- 版本对比

def param_signature(groups):
    """参数组签名：`{组名: sha256}`。

    按**组名**配对，不按文件名——文件名是随机哈希，换台机器/重存一次就可能变。
    无名条目不参与（没有稳定标识，配不上就是配不上，不猜）。
    一个文件里有多条组名（`FXCPU` + `EthernetPort`）时，两条都指向同一个哈希，
    改了这个文件两条都会报「变化」——冗余但不会漏。
    """
    out = {}
    for group in groups:
        for name in group["names"] or []:
            out[name] = group["sha256"]
    return out


def snapshot(path, only=None, with_texts=False):
    """把一个工程压成可对比的快照。

    只留「会变且值得看」的东西：程序清单、每程序的指令/梯级数、每个软元件的
    角色计数、审查发现。**默认不存指令原文**——两版之间指令序号没有可比性，
    按序号比会报出一片假差异。

    `with_texts=True` 时额外存指令原文，供 `diff_instructions` 做序列对齐
    （`--lines` 用）。原文只用于「同一程序内部」的 LCS 对齐，不按绝对序号比。
    """
    rows, meta, problems, comments = review_project(path, only)
    programs = {}
    for row in rows:
        xref = row["xref"]
        devices = {}
        for device, items in xref.uses.items():
            roles = {}
            for item in items:
                roles[item["role"]] = roles.get(item["role"], 0) + 1
            # **只有「复位/范围」角色的不是真实点位**（`RST Y0 Y100` 的 `Y0` 是
            # 起点、`Y100` 是终点），和清单/统计/R17 用同一口径，否则 diff 会多报
            # 一堆假的「软元件变化」。
            if set(roles) <= {"复位", "范围"}:
                continue
            devices[device] = roles
        entry = {
            "instructions": row["instructions"],
            "rungs": len(xref.rungs),
            "devices": devices,
            "findings": [(item["level"], item["code"], item["message"])
                         for item in row["findings"]],
        }
        if with_texts:
            entry["texts"] = list(xref.texts)
        programs[row["program"]] = entry
    # 参数逐项值：按组名 → {节点ID: {"value", "slots"}}。只为了 diff 能报到
    # 「哪个参数变了」，组一级的哈希另存一份（`params`），两者不互相替代。
    param_items = {}
    for group in meta.get("params") or []:
        values = {str(item["node"]): {
                      "value": item["value"],
                      "slots": {str(index): value for index, value
                                in item["slots"].items()},
                      "elements": {str(index): value for index, value
                                   in item["elements"].items()}}
                  for item in group.get("items") or []}
        for name in group["names"] or []:
            param_items[name] = values
    return {"meta": meta, "programs": programs,
            "comments": comments or {}, "problems": problems,
            "params": param_signature(meta.get("params") or []),
            "param_items": param_items}


def diff_instructions(old_texts, new_texts):
    """逐条对比两个程序的指令序列，返回差异块列表。

    用 `difflib.SequenceMatcher` 做最长公共子序列对齐，这样「插入」不会被
    误报成「后面每条都改了」。

    **必须 `autojunk=False`。** 默认的 autojunk 会把「出现频率超过 1% 且序列
    长度超过 200」的元素当噪声忽略，而 PLC 程序里 `OUT`/`LD` 这种高频指令正好
    命中——实测 401 条指令里改一条 `MOV K10 D0`：`autojunk=True` 报「51 条改变」
    （把后面 50 条 `OUT Y0` 全算进去），`autojunk=False` 精确报 1 条。
    """
    matcher = difflib.SequenceMatcher(None, old_texts, new_texts, autojunk=False)
    hunks = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append({"tag": tag,
                      "old_start": i1, "old_end": i2,
                      "new_start": j1, "new_end": j2,
                      "old": list(old_texts[i1:i2]),
                      "new": list(new_texts[j1:j2])})
    return hunks


def format_instruction_diff(program, hunks, limit=20, show=8):
    """指令级差异的终端输出（unified diff 风格）。"""
    if not hunks:
        return []
    lines = ["程序 %s 指令差异（%d 处）" % (program, len(hunks))]
    for shown, hunk in enumerate(hunks[:limit]):
        tag = hunk["tag"]
        if tag == "replace":
            head = "  @@ 第 %d 条 ↔ 第 %d 条 @@（改 %d 条）" % (
                hunk["old_start"] + 1, hunk["new_start"] + 1, len(hunk["old"]))
        elif tag == "delete":
            head = "  @@ 第 %d 条 @@（删 %d 条）" % (
                hunk["old_start"] + 1, len(hunk["old"]))
        else:
            head = "  @@ 第 %d 条 @@（插 %d 条）" % (
                hunk["new_start"] + 1, len(hunk["new"]))
        lines.append(head)
        for text in hunk["old"][:show]:
            lines.append("    - %s" % text)
        if len(hunk["old"]) > show:
            lines.append("    - …共 %d 条" % len(hunk["old"]))
        for text in hunk["new"][:show]:
            lines.append("    + %s" % text)
        if len(hunk["new"]) > show:
            lines.append("    + …共 %d 条" % len(hunk["new"]))
    if len(hunks) > limit:
        lines.append("  …还有 %d 处未显示" % (len(hunks) - limit))
    return lines


def _device_totals(snap):
    """快照里出现过的全部软元件 → 跨程序合并后的角色计数。"""
    merged = {}
    for entry in snap["programs"].values():
        for device, roles in entry["devices"].items():
            bucket = merged.setdefault(device, {})
            for role, count in roles.items():
                bucket[role] = bucket.get(role, 0) + count
    return merged


def diff_snapshots(old, new):
    """对比两个快照，返回 `{"programs", "devices", "findings", "summary"}`。"""
    old_progs, new_progs = old["programs"], new["programs"]
    programs = {"added": [], "removed": [], "changed": []}
    for pid in sorted(new_progs):
        if pid not in old_progs:
            programs["added"].append({
                "program": pid,
                "instructions": new_progs[pid]["instructions"],
                "rungs": new_progs[pid]["rungs"]})
        else:
            before, after = old_progs[pid], new_progs[pid]
            if (before["instructions"] != after["instructions"]
                    or before["rungs"] != after["rungs"]
                    or before["devices"] != after["devices"]):
                programs["changed"].append({
                    "program": pid,
                    "instructions": (before["instructions"], after["instructions"]),
                    "rungs": (before["rungs"], after["rungs"])})
    for pid in sorted(old_progs):
        if pid not in new_progs:
            programs["removed"].append({
                "program": pid,
                "instructions": old_progs[pid]["instructions"],
                "rungs": old_progs[pid]["rungs"]})
    # **程序 id 是「程序对象」的身份，不是内容指纹**——1.74.0 曾把它写成「内容
    # 哈希」，那是错的，两组反向样本都推翻了它：
    #   - 同一个 id 可以对应完全不同的内容：`三菱高速脉冲.gx3` / `-单轴` / `-双轴`
    #     三个工程共用 `6e6ebe96`，指令数 38 / 69 / 73，MilDB 大小与 sha256 全不同；
    #   - 同一个内容可以对应不同 id：`三菱练习1.gx3` 与 `练习1.gx3` 指令逐条相同
    #     （25 条），id 却是 `617048f5` / `8a43c97c`；`三菱简易投币机.gx3` 与
    #     `投币系统.gx3` 同样（51 条相同，`5118646d` / `7138b06a`）。
    # 所以 id 在**同一个程序的两次保存之间是稳定的**（`pitfalls.md` 第 086 条早就
    # 实测过「删掉一个 MIL 块后 id 不变」），这正是版本对比要的东西。
    # 至于 id 究竟是什么（GUID / 名称哈希 / 别的），**没有直接证据，不猜**；能说的
    # 只有「与内容无关」这一条，而这一条已经够用。
    #
    # 于是「程序数不变、id 全不相交」意味着**这些程序对象被整体替换过**（不是被
    # 编辑——编辑会保住 id）。这种情形仍用 `rewritten` 标出来，但要说清它是推断，
    # 不能再说成「改一行就换 id」。
    programs["rewritten"] = bool(
        programs["added"] and programs["removed"]
        and len(old_progs) == len(new_progs))

    old_dev, new_dev = _device_totals(old), _device_totals(new)
    devices = {"added": [], "removed": [], "changed": []}
    for device in new_dev:
        if device not in old_dev:
            devices["added"].append({"device": device, "roles": new_dev[device]})
        elif old_dev[device] != new_dev[device]:
            devices["changed"].append({"device": device,
                                       "before": old_dev[device],
                                       "after": new_dev[device]})
    for device in old_dev:
        if device not in new_dev:
            devices["removed"].append({"device": device, "roles": old_dev[device]})

    def _key(item):
        return (DEVICE_ORDER.index(device_prefix(item["device"]))
                if device_prefix(item["device"]) in DEVICE_ORDER else 99,
                device_number(item["device"]))
    for bucket in devices.values():
        bucket.sort(key=_key)

    old_find, new_find = {}, {}
    for entry in old_progs.values():
        for key in entry["findings"]:
            old_find[key] = old_find.get(key, 0) + 1
    for entry in new_progs.values():
        for key in entry["findings"]:
            new_find[key] = new_find.get(key, 0) + 1
    findings = {"added": [], "removed": []}
    for key, count in new_find.items():
        extra = count - old_find.get(key, 0)
        if extra > 0:
            findings["added"].append({"level": key[0], "code": key[1],
                                      "message": key[2], "count": extra})
    for key, count in old_find.items():
        extra = count - new_find.get(key, 0)
        if extra > 0:
            findings["removed"].append({"level": key[0], "code": key[1],
                                        "message": key[2], "count": extra})
    findings["added"].sort(key=lambda item: (_LEVEL_ORDER[item["level"]], item["code"]))
    findings["removed"].sort(key=lambda item: (_LEVEL_ORDER[item["level"]], item["code"]))

    # 指令级差异：只对「两版都有原文」的程序做（即 `--lines`）。新删的程序没有
    # 可比对象，增删本身已经在「程序变化」里报过了。
    #
    # **配对依据是程序 id**：它是程序对象的身份，在同一个程序的两次保存之间稳定
    # （见上面 `rewritten` 那段的样本）。1.74.0 曾认定「id 是内容哈希，所以同 id
    # 必然没差异」，据此宣布这条路走不通——那个前提是错的，实测同 id 的三个高速
    # 脉冲工程指令数 38 / 69 / 73，按 id 配对能正常出 hunk。
    #
    # **两边各只有一个程序时也直接配对**：一对一是唯一的配法，没有「哪个是哪个」
    # 的判断空间，抬头会标出原 id。两个以上且 id 不相交时不按顺序硬配——zip 条目
    # 顺序不是程序身份，按顺序配就是猜。
    texts_requested = any(entry.get("texts") is not None
                          for entry in list(old_progs.values()) + list(new_progs.values()))
    pairs = [(pid, pid) for pid in sorted(set(old_progs) & set(new_progs))]
    if (programs["rewritten"] and len(old_progs) == 1 and len(new_progs) == 1):
        pairs = [(next(iter(old_progs)), next(iter(new_progs)))]
    instruction_diffs = []
    for old_pid, new_pid in pairs:
        before_texts = old_progs[old_pid].get("texts")
        after_texts = new_progs[new_pid].get("texts")
        if before_texts is None or after_texts is None:
            continue
        hunks = diff_instructions(before_texts, after_texts)
        if hunks:
            entry = {"program": new_pid, "hunks": hunks}
            if old_pid != new_pid:
                entry["from"] = old_pid
            instruction_diffs.append(entry)
    # 配不上对时**说一句为什么**：静默返回空列表，用的人会以为「两版指令一样」。
    # 部分配上也一样要说——`--lines` 只比配上的那几个，没比的那些不说明就等于
    # 宣布「它们没变」。这一条和 1.74.0 修 `--lines` 是同一个病：**沉默会被读成结论**。
    instructions_note = None
    if texts_requested:
        if not pairs:
            instructions_note = (
                "两版程序 id 全不相交（id 是程序身份、不随内容变），配不上对——"
                "`--lines` 只在两版有同一个程序 id、或两边各只有一个程序时才比；"
                "这个工程有 %d 个程序，按顺序硬配就是猜，不配。" % len(new_progs))
        else:
            paired_new = {new_pid for _, new_pid in pairs}
            skipped = [item["program"] for item in programs["added"]
                       if item["program"] not in paired_new]
            if skipped:
                instructions_note = (
                    "另有 %d 个程序 id 不相交，`--lines` 没比它们——id 是程序身份，"
                    "不相交就是另一个程序对象，不能当「同一程序的新旧版」；"
                    "它们已按新增/删除列在「程序变化」里。" % len(skipped))

    # 参数组：按组名配对，先比「内容变没变」，再对有变化的组**逐项落到参数名**。
    # 组一级的哈希只能回答「变没变」，逐项对比才能回答「哪个参数从多少变成多少」。
    old_par, new_par = old.get("params") or {}, new.get("params") or {}
    params = {"added": [], "removed": [], "changed": [], "details": []}
    for name in sorted(new_par):
        if name not in old_par:
            params["added"].append({"name": name})
        elif old_par[name] != new_par[name]:
            params["changed"].append({"name": name})
    for name in sorted(old_par):
        if name not in new_par:
            params["removed"].append({"name": name})

    old_items = old.get("param_items") or {}
    new_items = new.get("param_items") or {}
    for entry in params["changed"]:
        before = old_items.get(entry["name"]) or {}
        after = new_items.get(entry["name"]) or {}
        # 按节点 ID 的数字序排，让输出和 `.w3pa` 里的记录顺序一致（`_01` 在 `_02` 前）。
        for node in sorted(set(before) | set(after), key=lambda text: int(text)):
            a = before.get(node) or {}
            b = after.get(node) or {}
            if a.get("value") != b.get("value"):
                params["details"].append({
                    "group": entry["name"], "node": int(node), "field": "value",
                    "before": a.get("value"), "after": b.get("value")})
                continue
            # 数组元素（`HighSpeedIO` 这类）：标量是 None，真正的值在元素里。
            ea, eb = a.get("elements") or {}, b.get("elements") or {}
            for index in sorted(set(ea) | set(eb), key=lambda text: int(text)):
                if ea.get(index) != eb.get(index):
                    params["details"].append({
                        "group": entry["name"], "node": int(node),
                        "field": "element", "index": index,
                        "before": ea.get(index), "after": eb.get(index)})
            # 标量没变但槽变了也照报：槽的语义没解，但「哪个槽从多少变成多少」是事实。
            sa, sb = a.get("slots") or {}, b.get("slots") or {}
            for index in sorted(set(sa) | set(sb), key=lambda text: int(text)):
                if sa.get(index) != sb.get(index):
                    params["details"].append({
                        "group": entry["name"], "node": int(node), "field": "slot",
                        "index": index, "before": sa.get(index),
                        "after": sb.get(index)})

    return {"programs": programs, "devices": devices, "findings": findings,
            "instructions": instruction_diffs,
            "instructions_note": instructions_note, "params": params,
            # 有没有比过指令原文（即 `--lines`）。没比过就**不能**说「没有差别」：
            # 条数/软元件/审查全一样、只改了一个常数，那种改法在这个口径下是隐形的。
            "texts_compared": texts_requested,
            # 参数差异要按系列渲染（`TimeSpan`/`String` 的念法不同），把新型号的
            # 型号串带出去，`format_diff` 就不用再读一遍工程。
            "model": (new.get("meta") or {}).get("model"),
            "summary": {
                "programs": (len(old_progs), len(new_progs)),
                "instructions": (sum(e["instructions"] for e in old_progs.values()),
                                 sum(e["instructions"] for e in new_progs.values())),
                "rungs": (sum(e["rungs"] for e in old_progs.values()),
                          sum(e["rungs"] for e in new_progs.values())),
                "devices": (len(old_dev), len(new_dev)),
                # 参数组数：只改参数、程序一行没动的版本对比很常见（现场调参数），
                # 抬头没有这一行时，上面四个数全是 0，读的人会直接判定「没变化」。
                "params": (len(old_par), len(new_par)),
                "findings": {level: (sum(c for k, c in old_find.items()
                                         if k[0] == level),
                                     sum(c for k, c in new_find.items()
                                         if k[0] == level))
                             for level in LEVELS},
            }}


def format_diff(old_path, new_path, result, old_comments=None, new_comments=None):
    """版本对比的终端输出。`+` 新增、`-` 删除、`~` 改变。

    注释按方向取：新增/改变优先看新版，删除只能看旧版——用新版的注释表渲染
    已删除的软元件会打成 `-`，因为新版里那个注释本来就不存在了。
    """
    def _text(device, prefer_new=True):
        primary, fallback = ((new_comments, old_comments) if prefer_new
                             else (old_comments, new_comments))
        return (primary or {}).get(device) or (fallback or {}).get(device) or "-"

    summary = result["summary"]
    params = result.get("params") or {}
    lines = ["工程对比  %s → %s" % (os.path.basename(old_path),
                                    os.path.basename(new_path)), ""]
    for label, key in (("程序", "programs"), ("指令", "instructions"),
                       ("梯级", "rungs"), ("软元件", "devices")):
        lines.append("  %-6s%s" % (label, _delta(*summary[key])))
    # 参数组单独一行：组数通常不变，**变的是组里的内容**，所以报「几组有变化」。
    # 没有这一行时，「只调了参数」的版本对比在抬头看是五个 0，会被读成「没改」。
    if summary.get("params"):
        touched = len(params.get("changed") or []) + len(params.get("added") or []) \
            + len(params.get("removed") or [])
        lines.append("  %-6s%s" % ("参数", "%d 组%s" % (
            summary["params"][1],
            " ｜ %d 组有变化" % touched if touched else "")))
    counted = ["%s %s" % (_LEVEL_LABEL[level], _delta(*summary["findings"][level]))
               for level in LEVELS if any(summary["findings"][level])]
    lines.append("  审查    %s" % (" ｜ ".join(counted) if counted else "无发现"))

    programs = result["programs"]
    # `rewritten` 是布尔标记不是列表，`any(programs.values())` 会把它算进来，
    # 于是「没有变化」也打出「程序变化」空标题。
    if any(programs[key] for key in ("added", "removed", "changed")):
        lines += ["", "程序变化"]
        if programs.get("rewritten"):
            # 措辞要和下面 `--lines` 的实际行为一致：1↔1 时会按唯一候选配对，
            # 写成「不强行配对」就和紧跟着的「指令差异（原 xxx）」自相矛盾。
            lines.append("  程序对象被替换——两版 id 全不相交、程序数没变。"
                         "id 是程序身份、不随内容变，所以这不是「同一程序改了几条」，"
                         "是另一批程序对象。`--lines` 只在两边各一个程序时按唯一候选"
                         "配对，其余不强行配")
            for item in programs["added"]:
                lines.append("  → %s  %d 条指令 ｜ %d 个梯级"
                             % (item["program"], item["instructions"], item["rungs"]))
            for item in programs["removed"]:
                lines.append("  ← %s  原 %d 条指令 ｜ %d 个梯级"
                             % (item["program"], item["instructions"], item["rungs"]))
        else:
            for item in programs["added"]:
                lines.append("  + %s  %d 条指令 ｜ %d 个梯级（新增程序）"
                             % (item["program"], item["instructions"], item["rungs"]))
            for item in programs["removed"]:
                lines.append("  - %s  原 %d 条指令 ｜ %d 个梯级（程序已删除）"
                             % (item["program"], item["instructions"], item["rungs"]))
        for item in programs["changed"]:
            bits = []
            if item["instructions"][0] != item["instructions"][1]:
                bits.append("指令 " + _delta(*item["instructions"]))
            if item["rungs"][0] != item["rungs"][1]:
                bits.append("梯级 " + _delta(*item["rungs"]))
            lines.append("  ~ %s  %s" % (item["program"], " ｜ ".join(bits)))

    devices = result["devices"]
    if any(devices.values()):
        lines += ["", "软元件变化"]
        for item in devices["added"]:
            lines.append("  + %-10s%-24s %s" % (
                item["device"], _text(item["device"]),
                _role_summary(item["roles"])))
        for item in devices["removed"]:
            lines.append("  - %-10s%-24s 原 %s" % (
                item["device"], _text(item["device"], prefer_new=False),
                _role_summary(item["roles"])))
        for item in devices["changed"]:
            lines.append("  ~ %-10s%-24s %s → %s" % (
                item["device"], _text(item["device"]),
                _role_summary(item["before"]), _role_summary(item["after"])))

    params = result.get("params") or {}
    if any(params.values()):
        lines += ["", "参数组变化（`.w3pa`）"]
        for item in params["added"]:
            lines.append("  + %s（新增参数组）" % item["name"])
        for item in params["removed"]:
            lines.append("  - %s（参数组已删除）" % item["name"])
        details = {}
        for item in params.get("details") or []:
            details.setdefault(item["group"], []).append(item)
        names = param_db.node_names() if details else {}
        kinds = (param_db.item_kinds(series=_series_of(result.get("model")))
                 if details else {})
        for item in params["changed"]:
            lines.append("  ~ %s  内容变了" % item["name"])
            changes = details.get(item["name"]) or []
            for change in changes:
                name = names.get(change["node"])
                label = name or "0x%04x" % change["node"]
                if change.get("field") == "slot":
                    label = "%s 槽%s" % (label, change["index"])
                elif change.get("field") == "element":
                    label = "%s[%s]" % (label, change["index"])
                # 按界面类型渲染：勾选表的元素是字符，不渲染就会报成 9675 这种数。
                kind = _kind_of(kinds, name)[0]
                lines.append("      %-34s %s → %s" % (
                    label,
                    "-" if change["before"] is None else _param_scalar_text(
                        change["before"], kind),
                    "-" if change["after"] is None else _param_scalar_text(
                        change["after"], kind)))
            if not changes:
                lines.append("      （组变了，但标量和索引槽都没对出差异——"
                             "差异在更深的嵌套结构里，未解）")
        if details:
            lines.append("    说明：标量是记录头后的值，数组是 `名字[序号]` 的元素值"
                         "（按 `wItemType` 渲染，`TimeSpan` 是 double、`String` 是字符）；"
                         "`槽N` 是记录尾部那 4 个索引槽（含义未解）。")
        else:
            lines.append("    说明：只判「变没变」——没解出逐项值（缺 ParameterDB.db，"
                         "或这组参数不是标量项）。")

    findings = result["findings"]
    if any(findings.values()):
        lines += ["", "审查结果变化"]
        for item in findings["added"]:
            mark = "+" if item["count"] == 1 else "+×%d" % item["count"]
            lines.append("  %-5s[%s] %s %s" % (
                mark, _LEVEL_LABEL[item["level"]], item["code"], item["message"]))
        for item in findings["removed"]:
            mark = "-" if item["count"] == 1 else "-×%d" % item["count"]
            lines.append("  %-5s[%s] %s %s" % (
                mark, _LEVEL_LABEL[item["level"]], item["code"], item["message"]))

    # 指令级差异（`--lines`）。放在最后：先看「改了什么软元件」，再落到具体指令。
    for entry in result.get("instructions") or []:
        label = entry["program"]
        if entry.get("from"):
            label = "%s（原 %s）" % (entry["program"], entry["from"])
        lines += [""] + format_instruction_diff(label, entry["hunks"])
    if result.get("instructions_note"):
        lines += ["", "指令差异", "  %s" % result["instructions_note"]]

    # **参数变化也算「有差别」**：只调参数、程序一行没动的版本对比很常见，漏掉
    # 这一项就会在「参数组变化：内容变了」下面紧跟一句「两个版本没有差别」——
    # 同一份输出里两句话互相打脸。
    if (not any(programs[key] for key in ("added", "removed", "changed"))
            and not any(devices.values())
            and not any(findings.values())
            and not any(params.values())
            and not result.get("instructions")):
        # **「没比」不等于「没有」**：默认口径只看条数、软元件角色、审查、参数，
        # 不比指令原文。`MOV K1 D0` → `MOV K5 D0` 这种改法条数一个不差、软元件
        # 还是那个 `D0`，在这个口径下完全隐形——直接说「两个版本没有差别」是
        # 把「我没比」讲成「它没变」。只有真逐条比过（`--lines` 且全部配上）才
        # 敢下这个结论。
        if result.get("texts_compared") and not result.get("instructions_note"):
            lines += ["", "两个版本没有差别。"]
        else:
            lines += ["", "在已比的口径下没有差别（程序/指令数/梯级/软元件角色/"
                          "审查发现/参数）。**没比指令原文**——改一个常数或改一个"
                          "操作数在这个口径下看不出来；要逐条看请加 `--lines`。"]
    return "\n".join(lines)


def _rung_texts(xref, rung, limit=8, skip=_BLOCK_END_OPS):
    """梯级的指令原文，**默认不列 `END`/`FEND`**。

    这两个是程序级结束标记，`split_rungs` 会把它们包进最后一个梯级。证据里
    出现「第 39 条 END」会让读的人以为 `END` 属于这条梯级——`R15` 就是这么
    带的，只是它的判定没受影响，所以一直没人注意。
    """
    lines = ["第 %d 条 %s" % (index + 1, xref.texts[index])
             for index in range(rung["start"], rung["end"])
             if xref.mnemonics[index] not in skip]
    if len(lines) > limit:
        lines = lines[:limit] + ["…共 %d 条" % len(lines)]
    return lines


CHECKS = (check_end, check_double_coil, check_multi_set,
          check_set_without_reset, check_mixed_out_set,
          check_output_only_read, check_contact_without_drive,
          check_call_target, check_label_duplicate, check_subroutine_return,
          check_stray_code, check_uncalled_subroutine,
          check_stack_balance, check_dangling_rung, check_contradictory_rung,
          check_io_beyond_physical, check_missing_output_comment,
          check_sfc_step_without_transition, check_sfc_missing_ret,
          check_sfc_set_unknown_step,
          check_mc_pairing, check_mc_nesting, check_mc_special_contact,
          check_analog_disabled, check_axis_disabled, check_interrupt_disabled)


def review(program, instructions, has_end_block=False, comments=None,
           io_range=None, analog=None, axes=None, interrupts=None,
           project_ei=False, project_ei_known=True):
    """对一个程序的指令表跑全部检查，返回 `(findings, xref)`。"""
    xref = build_xref(program, instructions, has_end_block, comments, io_range,
                      analog, axes, interrupts, project_ei, project_ei_known)
    findings = []
    for check in CHECKS:
        findings.extend(check(xref))
    findings.sort(key=lambda item: (_LEVEL_ORDER[item["level"]], item["code"]))
    return findings, xref


# ---------------------------------------------------------------- 取指令表

def program_instructions(container, pid):
    data = container_mod.describe_program(container, pid)
    instructions = []
    for block in data["blocks"]:
        instructions.extend(block.get("instructions") or [])
    return instructions, data


def _has_ei(instructions):
    """这段指令里有没有 `EI`（中断允许）。只看助记符，不看操作数。"""
    return any(container_mod.mnemonic_of(item)[0] == "EI"
               for item in instructions)


def review_project(path, only=None):
    """审查一个工程，返回 `(rows, meta, problems, comments)`。

    `only` 只决定**输出哪些程序**，不裁剪**工程级证据**：`EI` 写在哪个程序里
    都算使能中断，所以哪怕只看中断程序，也要先扫一遍其他程序才能下结论。
    这是 `R26` 曾经误报的根因——先过滤再取证据，等于拿半个工程断言整个工程。
    """
    rows, problems = [], []
    with container_mod.Container(path) as container:
        meta = container.meta()
        comments = container.comments()
        listing = container.programs()
        unit = container.unit_config()
        # 型号与点数来自 `UnitConfig.dat`（`Config.xml` 只给系列 `FX5U`）
        meta["model"] = unit.get("model")
        meta["inputs"] = unit.get("inputs")
        meta["outputs"] = unit.get("outputs")
        # `.w3pa` 参数组清单：每个文件是一个具名参数组（`AnalogInput` 等）。
        # 只到「有哪些组、各多大、几条记录」这一层——字段值没有对照样本解不出来。
        meta["params"] = container.param_groups()
        # **覆盖边界**：`describe_program` 走 MilDB 指令表，LDDB 里的 ST 块与
        # FB 体不在其中。有 ST 块却一个字不说，等于默认「这工程全是梯形图」——
        # 那是「把没看到说成没有」。这里只报块数，**不断言里面有没有语句**：
        # 全库 33 个 ST 块的正文都是 `st=c{t=#:st=i}`（无 token），但没有一份
        # 有语句的样本，说不清「空块」与「没解出来」的区别。
        st_blocks = sum(info["kinds"].get("st", 0) + info["kinds"].get("st_title", 0)
                        for info in listing.values())
        fb_blocks = sum(info["kinds"].get("fb_call", 0) for info in listing.values())
        if st_blocks or fb_blocks:
            meta["unparsed"] = {"st": st_blocks, "fb": fb_blocks}
        io_range = None
        if unit.get("inputs") or unit.get("outputs"):
            io_range = {"inputs": unit.get("inputs"),
                        "outputs": unit.get("outputs"),
                        "model": unit.get("model")}
        # 模拟量通道使能：R24 要拿它和程序用法对账（配了没配、用了没用）
        analog = analog_config(meta)
        axes = axis_config(meta)
        interrupts = interrupt_config(meta)

        if only and only not in listing:
            known = "、".join(sorted(listing)[:8]) or "（无）"
            more = "" if len(listing) <= 8 else " 等 %d 个" % len(listing)
            raise ProgramNotFound(
                "工程里没有程序 %s；可用程序：%s%s" % (only, known, more))

        # `EI` 是 CPU 的全局中断允许状态，写在哪个程序里都算——先扫一遍全部
        # 程序，才知道「这个工程到底有没有使能中断」。`R26` 要的是**工程级**
        # 事实，只看当前程序会把它误判成「没使能」。
        #
        # 先解析要审查的程序（反正要读），再逐个补其余程序找 `EI`：一旦找到
        # 就可以停，不必为了一个布尔值把整个工程读完。
        prepared = {}
        unread = []
        order = ([only] if only else []) + [pid for pid in listing if pid != only]
        ei_found = False
        for pid in order:
            try:
                prepared[pid] = program_instructions(container, pid)
            except container_mod.ContainerError as error:
                if pid == only:
                    raise
                unread.append("%s：%s" % (pid, error))
                continue
            if not ei_found and _has_ei(prepared[pid][0]):
                ei_found = True
                if only:
                    break
        # 没找到 `EI` 时，只有「每个程序都读到、且没有对齐失败」才能说全工程没有。
        ei_known = True
        if not ei_found:
            ei_known = not unread and not any(
                data.get("problems") for _instructions, data in prepared.values())
        # 报告要单独一节并列「参数里勾了哪些中断输入」与「程序里有哪些中断程序」，
        # 所以挂在 meta 上一起传出去。
        meta["interrupts"] = interrupts
        meta["project_ei"] = ei_found
        meta["project_ei_known"] = ei_known
        meta["programs_total"] = len(listing)
        meta["programs_reviewed"] = 0
        #: 有值时表示「只看这个程序」——报告和交叉引用要据此说明范围，
        #: 不能把「所选程序里没有」说成「全部程序里没有」。
        meta["scope"] = only
        problems.extend(unread)
        for pid in listing:
            if pid not in prepared or (only and pid != only):
                continue
            instructions, data = prepared[pid]
            # `end` 块在 LDDB 里，而 MIL 通道的 blocks 只有 MIL 块——所以块存在性
            # 要从 `programs()` 的块类型统计拿，不能从 `describe_program` 的 blocks 拿。
            has_end_block = bool((listing[pid].get("kinds") or {}).get("end"))
            findings, xref = review(pid, instructions, has_end_block, comments,
                                    io_range, analog, axes, interrupts,
                                    ei_found, ei_known)
            rows.append({
                "program": pid,
                "instructions": len(instructions),
                "source": data["source"],
                "devices": count_real_devices(xref),
                "findings": findings,
                "xref": xref,
            })
            problems.extend(data.get("problems") or [])
        meta["programs_reviewed"] = len(rows)
    return rows, meta, problems, comments


# ---------------------------------------------------------------- 输出

def _level_counts(rows):
    counts = {name: 0 for name in LEVELS}
    for row in rows:
        for item in row["findings"]:
            counts[item["level"]] += 1
    return counts


def format_segments(xref):
    """分区摘要：只在真有子程序时才打，避免简单程序多一行噪音。"""
    subs = [item for item in xref.segments if item["kind"] in ("sub", "isr")]
    if not subs:
        return []
    main = next((item for item in xref.segments if item["kind"] == "main"), None)
    lines = ["    分区：主程序 %d 条 ｜ 子程序 %d 个（%s）" % (
        (main["end"] - main["start"]) if main else 0,
        len(subs), " ".join(item["label"] for item in subs))]
    called = {call["num"] for call in xref.calls if call["num"]}
    marks = []
    for item in subs:
        number = item["label"][1:]
        if item["kind"] == "sub":
            marks.append("%s%s" % (item["label"], "✓" if number in called else "×未调用"))
    if marks:
        lines.append("          调用：%s" % "  ".join(marks))
    return lines


def _unparsed_text(unparsed):
    """覆盖边界的一句话描述。只报块数，不猜里面有没有语句。"""
    parts = []
    if unparsed.get("st"):
        parts.append("%d 个 ST 块未解析" % unparsed["st"])
    if unparsed.get("fb"):
        parts.append("%d 个 FB 调用块未展开" % unparsed["fb"])
    return "、".join(parts)


def unparsed_text(unparsed):
    """`_unparsed_text` 的公开名：**别的工具也要说同一句话**。

    `trace_signal` 要把覆盖边界写进溯源结果（「没找到 ≠ 没写」），它不该为了
    一句话去 import 一个下划线开头的函数——那等于把内部实现当契约用。措辞只有
    一份，两个消费者都走这里。
    """
    return _unparsed_text(unparsed)


def format_review(project, meta, rows, problems):
    lines = []
    lines.append("审查 %s ｜ CPU %s ｜ 程序 %d 个" % (
        os.path.basename(project),
        meta.get("model") or meta.get("unit") or "-", len(rows)))
    scope = meta.get("scope")
    if scope:
        lines.append("  范围：只看程序 %s（工程共 %d 个程序；`EI` 等工程级判据"
                     "按全部程序取）" % (scope, meta.get("programs_total") or 0))
    if meta.get("unparsed"):
        lines.append("  覆盖边界：%s——只审了梯形图，这些块的语句没读到，"
                     "「谁驱动这个点」之类的结论只在梯形图部分成立"
                     % _unparsed_text(meta["unparsed"]))
    for row in rows:
        counts = {name: 0 for name in LEVELS}
        for item in row["findings"]:
            counts[item["level"]] += 1
        lines.append("  程序 %s ｜ %d 条指令 ｜ %d 个梯级 ｜ %d 个软元件 ｜ 来源 %s ｜ %s" % (
            row["program"], row["instructions"], len(row["xref"].rungs),
            row["devices"],
            "MilDB" if row["source"] == "mil" else "LDDB",
            "  ".join("%s %d" % (_LEVEL_LABEL[k], counts[k])
                      for k in LEVELS if counts[k]) or "无发现"))
        lines.extend(format_segments(row["xref"]))
        for item in row["findings"]:
            lines.append("    [%s] %s %s" % (
                _level_tag(item), item["code"], item["message"]))
            for evidence in item["evidence"]:
                lines.append("           %s" % evidence)
            if item.get("counter"):
                lines.append("           反证：%s" % item["counter"])
    for problem in problems:
        lines.append("  ! 对齐告警：%s" % problem)
    counts = _level_counts(rows)
    lines.append("  合计 %s" % " ｜ ".join(
        "%s %d" % (_LEVEL_LABEL[k], counts[k]) for k in LEVELS))
    return "\n".join(lines)


def _level_tag(item):
    """终端里的级别标签：`警告` / `提示·推断`。

    「推断」必须露在行首——扫一眼就能分出「程序里确定的事」和「可能被外部写入
    反转的事」，不用翻到报告里看置信度列。
    """
    tag = _LEVEL_LABEL[item["level"]]
    confidence = item.get("confidence") or "确认"
    return tag if confidence == "确认" else "%s·%s" % (tag, confidence)


def format_xref(rows, device, comments=None, scope=None):
    lines = []
    hits = 0
    note = (comments or {}).get(device)
    if note:
        lines.append("%s（%s）" % (device, note))
    for row in rows:
        items = row["xref"].uses.get(device) or []
        if not items:
            continue
        lines.append("程序 %s" % row["program"])
        for item in items:
            hits += 1
            lines.append("  第 %3d 条  %-6s %s" % (
                item["index"] + 1, item["role"], item["text"]))
    if not hits:
        # 带 `--program` 时只查了一个程序，不能说成「全部程序里没有」——
        # 那会把「没查」说成「没有」，正是本次修掉的那类假结论。
        lines.append("%s：%s里没有引用" % (
            device, "所选程序 %s " % scope if scope else "全部程序"))
    else:
        lines.append("合计 %d 处引用" % hits)
    return "\n".join(lines)


def jsonable(rows, comments=None):
    """把审查行转成 JSON 可序列化的结构。

    **`texts` 是 1.77.0 补的，补之前机器通道看不全程序**：`xref` 只索引「用过
    软元件」的指令，操作数全是常量/指针、或者压根没有操作数的指令一条都不在里
    面。实测全库 702 条指令里有 **190 条（27%）**取不到，而缺的恰好是骨架：

    - 流程控制：`END`（22 条）、`FEND`（6）、`SRET`（10）、`IRET`、`EI`、`RETSTL`
    - 栈指令：`MPS`（14）/`MRD`（16）/`MPP`（14）——`R13` 判的就是这一组
    - 标号与调用：`P0`/`P1`、`CALL P0`（10 条）、`FBCALL`、`FUNCALL`
    - 纯常量指令：`PLSY K7680 K-1536 K1`（10 条，高速脉冲工程的**核心**）、
      `HIOEN K0 K1 K0`、`MUL K1 K2 K3`

    也就是说：一个只读 `--json` 的消费方，看不到定位指令、看不到子程序边界、
    看不到 `EI`。`--diff --json` 的 hunk 里反倒有原文——同一个工具两条通道
    口径不一，正是「文档声称的比代码做的多」的反面版本。
    """
    out = []
    for row in rows:
        out.append({
            "program": row["program"],
            "instructions": row["instructions"],
            "rungs": len(row["xref"].rungs),
            "source": row["source"],
            "devices": row["devices"],
            "findings": row["findings"],
            "segments": row["xref"].segments,
            "texts": list(row["xref"].texts),
            "xref": {device: items for device, items in sorted(row["xref"].uses.items())},
        })
    return out


def _threshold_hit(rows, fail_on):
    if fail_on == "none":
        return False
    limit = _LEVEL_ORDER[fail_on]
    for row in rows:
        for item in row["findings"]:
            if _LEVEL_ORDER[item["level"]] <= limit:
                return True
    return False


def _print_batch_tail(ok, failed, skipped, changed=(), stream=None):
    """批量审查的收尾：把「成功 / 跳过 / 未完成 / 变了」都写出来。

    只报「工程 N 个」会把读失败的工程悄悄吞掉——调用方看到的是「干净」，
    实际是「没读到」。

    **两类「未完成」必须分开说，因为处理方式完全不同**：读不到是文件/权限
    的事，重跑没用；「审查期间被改」是 GX Works3 正开着这个工程，关掉重跑
    就好。原来合成一句「未完成（结果不可信，退出码 3）」，用户看到标题去查
    文件损坏，而原因就写在下面一行——文案自相矛盾。
    """
    # 汇总里的「未完成」是两类之和，下面再拆开——只数一类会出现「未完成 0 个」
    # 紧跟着列出 1 个工程的自相矛盾。
    stream = stream or sys.stdout
    print("  完成 %d 个 ｜ 跳过 %d 个 ｜ 未完成 %d 个"
          % (ok, len(skipped), len(failed) + len(changed)), file=stream)
    if skipped:
        print("  跳过：%s" % "、".join(item["project"] for item in skipped[:5])
              + ("…" if len(skipped) > 5 else ""), file=stream)
    if failed:
        print("  读不到（退出码 3）：%s"
              % "、".join(item["project"] for item in failed[:5])
              + ("…" if len(failed) > 5 else ""), file=stream)
    if changed:
        print("  审查期间被改，结果不可信（退出码 4，关掉 GX Works3 重跑）：%s"
              % "、".join(item["project"] for item in changed[:5])
              + ("…" if len(changed) > 5 else ""), file=stream)


def _note(args, message):
    """进度提示：`--json` 时进 stderr，否则进 stdout。

    stdout 在 `--json` 下是**数据通道**，混一行中文进去就是
    `Extra data: line 2 column 1`。这比「stdout 空」更难发现：退出码 0、
    文件也真写出来了、`| tee out.json` 看着还挺成功。

    1.132.0 实测三处：单工程 `--report`、单工程 `--csv`（每份 csv 一行）、
    `--all --report` 的批量收尾。`scan_library` / `scan_instructions` 的同类
    提示早就写的 `file=sys.stderr`，所以这不是新规矩，是三处没跟上。
    """
    print(message, file=sys.stderr if getattr(args, "json", False) else sys.stdout)


def _emit_failure(args, code, message, **fields):
    """单工程路径的失败出口（1.103.1 起转调 `cli_fail.emit`）。

    批量路径一直两边都给（JSON 里有 `failures` / `changed`），单工程路径却在
    `return 3` / `return 4` 之前就退出了，`--json` 时 stdout 一片空白。CI 里
    `json.loads(stdout)` 抛 `JSONDecodeError`，看不出「读不到」和「结果不可信」
    的区别——只能靠退出码猜，而退出码恰恰是被 `| tee` 之类管道吃掉的那个。

    字段跟成功路径对齐（`project` / `meta` / `rows` / `comments` / `problems`），
    这样消费者可以无条件读 `data["rows"]`，再看 `data.get("error")` 有没有值。
    """
    return cli_fail.emit(
        getattr(args, "json", False), code, message,
        {"project": os.path.basename(getattr(args, "project", None) or ""),
         "meta": {}, "rows": [], "comments": {}, "problems": []},
        **fields)


#: `meta` 里**不进摘要**的键。`params` 是 `.w3pa` 的原始记录——单个工程就
#: 355 KB，23 个工程带上会把 `--all --json` 从 147 KB 撑到 22.9 MB（155 倍），
#: 所以批量路径以前干脆把整个 `meta` 丢掉，连带丢了「这是什么机型」。`unparsed`
#: 在批量结果里另有顶层列表，不重复抄一份。
_META_SUMMARY_SKIP = ("params", "unparsed")


def meta_summary(meta):
    """`meta` 去掉原始记录后剩下的那一小层——实测 315 字节。

    **为什么需要它**：`meta` 是个混装容器，一头是 `unit` / `model` / `inputs` /
    `outputs` / `programs_total` / `programs_reviewed` / `scope` 这类「判读结论
    必需」的标量（合计 315 字节），另一头是几百 KB 的 `.w3pa` 原始记录。批量
    路径要的是前者，付不起后者的代价，于是原来整块丢掉——`--all` 的输出因此
    从头到尾看不到机型，而 `R24`（模拟量通道）这类发现恰恰取决于机型与参数。

    按**排除法**取，不按白名单：`meta` 以后新增字段会自动进来，不会因为忘了
    加白名单而在批量结果里静默消失。
    """
    return {key: value for key, value in (meta or {}).items()
            if key not in _META_SUMMARY_SKIP}


def meta_for_json(meta, full=False):
    """单工程 `--json` 用的 `meta`：参数组只给**元信息**，不给逐条记录。

    `meta.params` 是工程里 20 个 `.w3pa` 的全量解析结果——实测单工程 **355 KB**，
    占 `--json` 正文（紧凑 447 KB / 缩进后 945 KB）的 **79%**。而取值本来就有
    专门入口：`--params <组名>` 打人话、`--params --json` 给结构。默认把 355 KB
    原始记录塞进每一份审查结果，等于让「只想看发现」的调用方为「参数明细」付费。

    投影保留 `entry` / `names` / `size` / `records` / `sha256` 五个字段——「这个
    工程有哪些参数组、各多少条」这类问题不用展开值就能答，`--diff` 也是按
    `sha256` 比的，不碰 `items`。要值就 `--full` 或 `--params <组名>`。

    **批量路径不用这个函数**，用 `meta_summary()`（连参数组都不带）：批量是
    「每工程扫一眼」，单工程是「这一个查清楚」，两档详略不同是设计，不是漏了。
    """
    out = dict(meta or {})
    groups = out.get("params")
    if not groups or full:
        return out
    out["params"] = [{key: value for key, value in group.items() if key != "items"}
                     for group in groups]
    return out


def _nothing_reviewed_note(program, count):
    """一个工程都没查成时的说明：**「没查到」不是「没问题」**。

    批量模式里 `--program <id>` 的 id 一个工程都没有时，原来输出
    `工程 0 个 ｜ 合计 错误 0 ｜ 警告 0 ｜ 提示 0` 并退 **0**——三行零读起来是
    「23 个工程都查过了，干净」。而单工程路径对同一件事退 2（「工程里没有
    程序 X」）。同一件事两条路径两个码，且批量那个方向是「假干净」。
    """
    if program:
        return ("%d 个工程里都没有程序 %s——这不是「没问题」，是「一个都没查」"
                "（核对程序 id，或用 --all 不带 --program 看全部）" % (count, program))
    return ("%d 个工程一个都没查成——这不是「没问题」，是「一个都没查」" % count)


def _resolve_out_dir(target, flag, detail=""):
    """`--csv` 与 `--report --all` 的参数是**目录**，不是文件。

    flag 叫 `--csv`、又要传路径，用户自然会写 `--csv 报告.csv`——那会静默建出
    一个名叫 `报告.csv` 的**目录**，里面四个 csv。更糟的是 `--csv` 指向一个已
    存在的普通文件时，`os.makedirs` 直接抛 `FileExistsError`，用户看到的是
    Python 栈而不是「这是目录」。

    所以三件事：已存在且是文件 → 报错退 2；以 `.csv` 结尾 → 去掉后缀当目录
    （别建 `报告.csv/` 这种目录）；其余原样。返回 `(目录, 说明, 错误)`。

    `detail` 是「里面会写出什么」，由调用方给——`--report` 写的是 Markdown、
    `--csv` 才是 csv，写死一句话会说错。
    """
    raw = (target or "").strip()
    if not raw:
        return "", "", "`%s` 需要一个目录路径。" % flag
    if os.path.isfile(raw):
        return "", "", ("`%s` 的参数是**目录**，不是文件：`%s` 已存在且是个文件。"
                        "换一个目录，或先把它移走。" % (flag, raw))
    if raw.lower().endswith(".csv"):
        directory = raw[:-4] or raw
        return directory, ("`%s` 的参数是目录——已按 `%s` 建目录（`.csv` 后缀去掉）%s。"
                           % (flag, directory, detail)), ""
    return raw, "", ""


def _check_out_file(target, flag):
    """`--report`（单工程）的参数是**文件**，不是目录。

    `--report` 配 `--all` 时才是目录。搞混了会抛 `IsADirectoryError`——又是一个
    只有用户才会踩到、测试不会碰的栈。
    """
    raw = (target or "").strip()
    if not raw:
        return "`%s` 需要一个文件路径。" % flag
    if os.path.isdir(raw):
        return ("`%s` 的参数是**文件**，不是目录：`%s` 是个目录。"
                "配 `--all` 时才是目录（每工程一份）。" % (flag, raw))
    return ""


def main(argv=None):
    parser = cli_fail.JsonAwareParser(
        description="静态审查：离线容器通道上的程序体检（不编译、不连接 PLC）")
    version_info.add_version_argument(parser, "review_program.py")
    parser.add_argument("--project", help=".gx3 工程路径")
    parser.add_argument("--program", help="只看某个程序 id（见 gx3_container --list）")
    parser.add_argument("--all", action="store_true", help="扫 --root 下全部 .gx3")
    parser.add_argument("--root", help="资料库根目录（配合 --all）")
    parser.add_argument("--device", help="交叉引用：列出该软元件的全部引用")
    parser.add_argument("--devices", action="store_true",
                        help="软元件清单：按类型分组，带注释与用法统计")
    parser.add_argument("--params", nargs="?", const="", default=None,
                        metavar="组名",
                        help="参数组清单；带组名（如 --params AnalogInput）看该组的逐项参数值")
    parser.add_argument("--full", action="store_true",
                        help="`--json` 带上参数组的逐条记录（单工程默认只给元信息，"
                             "全量约占正文 79%%）")
    parser.add_argument("--report", metavar="PATH",
                        help="生成 Markdown 体检报告（含 IO 分配表）。"
                             "单工程时 PATH 是**文件**；配 --all 时 PATH 是**目录**，"
                             "每工程一份")
    parser.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"),
                        help="版本对比：新增/删除/改变的软元件与审查发现")
    parser.add_argument("--csv", metavar="DIR",
                        help="导出交付表格到**目录** DIR（不是文件）："
                             "IO 分配表 / 软元件清单 / 审查发现 / 参数改动 共 4 个 csv；"
                             "配 --all 时每工程一套子目录。"
                             "传 `x.csv` 会按目录 `x` 处理")
    parser.add_argument("--lines", action="store_true",
                        help="配合 --diff：逐条对比指令（LCS 对齐，能看出 K10→K20）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--fail-on", type=_fail_on, default="error",
                        metavar="{error,warn,info,none}",
                        help="达到该级别即退出码 1（默认 error）；"
                             "warning/errors/off 这类常见写法也收，不分大小写")
    args = parser.parse_args(argv)

    if args.all:
        root = args.root or os.environ.get("MITSUBISHI_ROOT") or "D:/PLC/GXwrok"
        if not os.path.isdir(root):
            return cli_fail.emit(args.json, 2, "目录不存在：%s" % root,
                                 {"root": root, "projects": []})
        import glob
        files = sorted(glob.glob(os.path.join(root, "**", "*.gx3"), recursive=True))
        # 空目录不是「零问题」，是「什么都没查」——静默返回 0 会让自动化调用方
        # 把错误的 root 当成一次干净的扫描。
        if not files:
            return cli_fail.emit(args.json, 2, "没有找到 .gx3 工程：%s" % root,
                                 {"root": root, "projects": []})
        # `--report` / `--csv` 在这里都是目录（每工程一份/一套），先把参数理顺。
        for flag, detail in (("--report", "，每工程一份 .md"),
                             ("--csv", "，每工程一套 4 个 csv")):
            value = getattr(args, flag.lstrip("-"))
            if not value:
                continue
            resolved, note, error = _resolve_out_dir(value, flag, detail)
            if error:
                return cli_fail.emit(args.json, 2, error,
                                     {"root": root, "projects": []})
            if note:
                print(note, file=sys.stderr)
            setattr(args, flag.lstrip("-"), resolved)
        rows_all, total = [], {name: 0 for name in LEVELS}
        # 覆盖边界要跟着批量结果一起报：只报「有发现的工程」时，一个含 ST 块
        # 但梯形图干净的工程会整个不出现，等于说「这个工程没问题」。
        unparsed_all = []
        failed, skipped = [], []
        changed = []
        written = 0
        for path in files:
            name = os.path.basename(path)
            try:
                before = container_mod.fingerprint(path)
                rows, meta, problems, comments = review_project(path, args.program)
                after = container_mod.fingerprint(path)
            except ProgramNotFound as error:
                # 这个工程里没有该程序 id，不算失败——批量扫全库时本来就会遇到
                # 没有对应 POU 的工程。
                skipped.append({"project": name, "reason": str(error)})
                continue
            except container_mod.ContainerError as error:
                failed.append({"project": name, "reason": str(error)})
                print("  %-28s 读取失败：%s" % (name, error), file=sys.stderr)
                continue
            except OSError as error:
                failed.append({"project": name,
                               "reason": "读取或指纹失败：%s" % error})
                print("  %-28s 读取/指纹失败：%s" % (name, error), file=sys.stderr)
                continue
            if after != before:
                # 读到的是「审查期间正在被改」的工程，结论不可信，宁可算失败。
                # **但这不是「读不到」**：单工程路径对同一件事返回 4，批量路径
                # 以前把它混进 `failed` 一起退 3，于是「GX Works3 还开着这个
                # 工程」被说成「读取失败」——用户去查文件损坏和权限，其实只要
                # 关掉软件重跑。分开记，退出码才分得清「重跑就好」和「文件坏了」。
                reason = "审查期间文件发生变化（SHA-256/mtime 不一致）"
                changed.append({"project": name, "reason": reason})
                print("  %-28s %s" % (name, reason), file=sys.stderr)
                continue
            for row in rows:
                for item in row["findings"]:
                    total[item["level"]] += 1
            rows_all.append((path, rows, meta))
            if meta.get("unparsed"):
                unparsed_all.append((name, meta["unparsed"]))
            if args.report:
                # `--all` 配 `--report` 时写成一目录、每工程一份——不同 CPU 的
                # IO 分配表不能合并成一张。
                os.makedirs(args.report, exist_ok=True)
                target = os.path.join(
                    args.report,
                    os.path.splitext(os.path.basename(path))[0] + ".md")
                with open(target, "w", encoding="utf-8") as handle:
                    handle.write(format_report(path, meta, rows, comments, problems))
                written += 1
            if args.csv:
                written += len(export_csv(path, rows, comments, args.csv, meta))
        # **写文件不是「提前结束」的理由**。这里原本 `return 3 if failed else 0`
        # 直接返回，`--fail-on` 在批量路径上整个失效：同一批工程，裸跑退 1，
        # 加个 `--report` 就退 0——CI 里为了存报告顺手加的参数，把门禁关掉了。
        # 单工程路径早就为这事写过注释（见下方 `--csv 不能提前 return 0`），
        # 批量路径漏改。退出码只由「读没读到」和「达没达阈值」两件事决定，
        # 跟往不往磁盘写东西无关。
        wrote = bool(args.report or args.csv)
        if wrote and written:
            _note(args, "已写出 %d 个文件到 %s"
                  % (written, args.report or args.csv))
        if wrote:
            _print_batch_tail(len(rows_all), failed, skipped, changed,
                              stream=sys.stderr if args.json else sys.stdout)
        # **一个工程都没查成，不能报成「干净」**。`--program <id>` 的 id 一个工程
        # 都没有时，原来输出「工程 0 个 ｜ 合计 错误 0 ｜ 警告 0 ｜ 提示 0」并退 0——
        # 读起来是「23 个工程都查过了，没问题」，实际一个都没查。而单工程路径对
        # 同一件事退 2（「工程里没有程序 X」）：同一件事两条路径两个码。
        nothing = _nothing_reviewed_note(args.program, len(files))
        if args.json:
            payload = {
                "root": root,
                "projects": [{"project": os.path.basename(path),
                              "meta": meta_summary(meta),
                              "rows": jsonable(rows)}
                             for path, rows, meta in rows_all],
                "failures": failed,
                "changed": changed,
                "skipped": skipped,
                "unparsed": [{"project": name, "blocks": blocks}
                             for name, blocks in unparsed_all],
                "totals": total,
            }
            if not rows_all:
                payload["error"] = nothing
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif not wrote:
            if rows_all:
                print("全库 %s ｜ 工程 %d 个" % (root, len(rows_all)))
            else:
                print("全库 %s ｜ 工程 0 个" % root)
            for path, rows, meta in rows_all:
                counts = _level_counts(rows)
                if not any(counts.values()):
                    continue
                # 机型要跟工程名一起给：`R24`（模拟量通道）、`R01`（SD 寄存器）
                # 这类发现能不能信，取决于这颗 CPU 有没有那个通道/寄存器。
                # 单工程路径一直印「CPU FX5U-32MR/ES」，批量路径原来一个字都不说。
                print("  %-26s %-16s %s" % (
                    os.path.basename(path),
                    meta.get("model") or meta.get("unit") or "-",
                    "  ".join("%s %d" % (_LEVEL_LABEL[k], counts[k])
                              for k in LEVELS if counts[k])))
                for row in rows:
                    for item in row["findings"]:
                        print("      [%s] %s %s ｜ %s" % (
                            _level_tag(item), item["code"],
                            row["program"], item["message"]))
            if rows_all:
                print("  合计 %s" % " ｜ ".join(
                    "%s %d" % (_LEVEL_LABEL[k], total[k]) for k in LEVELS))
            else:
                # 没有「合计」这一行：`合计 错误 0 ｜ 警告 0 ｜ 提示 0` 是「查过了
                # 没问题」的排版，用在这里等于把「没查」说成「没问题」。
                print("  %s" % nothing)
            if unparsed_all:
                print("  覆盖边界：%d 个工程含未解析块（ST/FB），"
                      "「谁驱动这个点」这类结论只在梯形图部分成立——%s"
                      % (len(unparsed_all),
                         "、".join("%s（%s）" % (n, _unparsed_text(b))
                                   for n, b in unparsed_all[:6])
                         + ("" if len(unparsed_all) <= 6
                            else " 等 %d 个" % len(unparsed_all))))
            _print_batch_tail(len(rows_all), failed, skipped, changed)
        # 3 比 4 优先：读不到是硬故障，重跑不会好；「审查期间被改」关掉 GX Works3
        # 重跑就行。两个都报的时候给更不可挽回的那个，别让可重试的错误盖住它。
        if failed:
            return 3
        if changed:
            return 4
        if not rows_all:
            # 全被 skip（`--program` 的 id 谁都没有）。退 2 跟单工程路径对齐，
            # 而不是退 0——「一个都没查」不是「干净」。
            # 文本模式已经在 stdout 里说过一遍了，这里只补 `--json` / 写文件
            # 两条路径（它们的 stdout 是机器格式或不印正文）。
            if args.json or wrote:
                print("  %s" % nothing, file=sys.stderr)
            return 2
        clean = [row for _path, rows, _meta in rows_all for row in rows]
        return 1 if _threshold_hit(clean, args.fail_on) else 0

    if args.diff:
        old_path, new_path = args.diff
        for path in (old_path, new_path):
            if not os.path.isfile(path):
                return _emit_failure(
                    args, 2, "工程不存在：%s" % path,
                    old=os.path.basename(old_path), new=os.path.basename(new_path),
                    diff=None)
        try:
            before = {path: container_mod.fingerprint(path)
                      for path in (old_path, new_path)}
            old_snap = snapshot(old_path, args.program, args.lines)
            new_snap = snapshot(new_path, args.program, args.lines)
            after = {path: container_mod.fingerprint(path)
                     for path in (old_path, new_path)}
        except ProgramNotFound as error:
            return _emit_failure(
                args, 2, str(error),
                old=os.path.basename(old_path), new=os.path.basename(new_path),
                diff=None)
        except container_mod.ContainerError as error:
            return _emit_failure(
                args, 3, "读取失败：%s" % error,
                old=os.path.basename(old_path), new=os.path.basename(new_path),
                diff=None)
        except OSError as error:
            return _emit_failure(
                args, 3, "读取或指纹失败：%s" % error,
                old=os.path.basename(old_path), new=os.path.basename(new_path),
                diff=None)
        changed = [path for path in (old_path, new_path) if after[path] != before[path]]
        if changed:
            return _emit_failure(
                args, 4,
                "警告：%s 在对比期间发生变化（SHA-256/mtime 不一致），结果不可信"
                % "、".join(os.path.basename(p) for p in changed),
                old=os.path.basename(old_path), new=os.path.basename(new_path),
                diff=None)
        result = diff_snapshots(old_snap, new_snap)
        if args.json:
            print(json.dumps({"old": os.path.basename(old_path),
                              "new": os.path.basename(new_path),
                              "diff": result}, ensure_ascii=False, indent=2))
        else:
            print(format_diff(old_path, new_path, result,
                              old_snap["comments"], new_snap["comments"]))
        # 有差异是正常结果，不是失败——退出码只反映「读到了没有」。
        return 0

    if not args.project:
        # 这一支 1.103.1 漏掉了：那次把 `return 3` / `return 4` 全改成走
        # `_emit_failure`，而这里是 `return 2`，就隔了两行，没被一起改。
        # 于是 `--json` 单给（不给 `--project`）时 stdout 是 0 字节。
        return _emit_failure(args, 2, "需要 --project，或改用 --all --root <目录>")
    if not os.path.isfile(args.project):
        return _emit_failure(args, 2, "工程不存在：%s" % args.project)

    try:
        before = container_mod.fingerprint(args.project)
        rows, meta, problems, comments = review_project(args.project, args.program)
        after = container_mod.fingerprint(args.project)
    except ProgramNotFound as error:
        return _emit_failure(args, 2, str(error))
    except container_mod.ContainerError as error:
        return _emit_failure(args, 3, "读取失败：%s" % error)
    except OSError as error:
        return _emit_failure(args, 3, "读取或指纹失败：%s" % error)
    if after != before:
        return _emit_failure(
            args, 4,
            "警告：工程文件在审查期间发生变化（SHA-256/mtime 不一致）",
            changed=[os.path.basename(args.project)])

    # **`--csv` 不能提前 `return 0`**：那样 `--report` 会被静默丢掉，而且
    # `--fail-on` 完全失效——CI 里跑 `--csv --fail-on info` 永远退 0，
    # 是「假成功」。两个都写，退出码最后统一算。

    # 单工程：`--report` 是文件、`--csv` 是目录。搞混了会抛 `IsADirectoryError`
    # / `FileExistsError`——用户看到的是 Python 栈，不是「参数用错了」。
    if args.report:
        error = _check_out_file(args.report, "--report")
        if error:
            return _emit_failure(args, 2, error)
    if args.csv:
        resolved, note, error = _resolve_out_dir(
            args.csv, "--csv", "，里面会写 4 个 csv")
        if error:
            return _emit_failure(args, 2, error)
        if note:
            print(note, file=sys.stderr)
        args.csv = resolved
    wrote = False
    if args.report:
        text = format_report(args.project, meta, rows, comments, problems)
        with open(args.report, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        _note(args, "已写出报告 %s（%d 字符）" % (args.report, len(text)))
        wrote = True
    if args.csv:
        for name, count in export_csv(args.project, rows, comments, args.csv, meta):
            _note(args, "已写出 %s（%d 行）" % (name, count))
        wrote = True

    # `--json` 可以和写文件并存（CI 常常两个都要）；只要求写文件时不再把
    # 审查结果打到终端——那是给人看的，文件里已经有全文了。
    # `--params <组名> --json` 原来走不到这里：`--json` 分支排在前面，`--params`
    # 被静默忽略，拿到的是整份审查结果。而单工程 `--json` 默认不带参数值，
    # 「用 JSON 取参数值」就成了死路。这一条补上。
    if args.params is not None and args.json:
        payload = param_detail_json(args.project, meta.get("params") or [],
                                    args.params, meta.get("model"))
        if payload.get("error"):
            # 组名给错是**参数错**（2），不是「有发现」（1）。原来文本模式对
            # 同一个错退 0 或 1——取决于审查有没有发现，跟组名无关。
            return cli_fail.emit(True, 2, payload["error"], payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if _threshold_hit(rows, args.fail_on) else 0
    if args.json:
        print(json.dumps({"project": os.path.basename(args.project),
                          "meta": meta_for_json(meta, args.full),
                          "rows": jsonable(rows),
                          "comments": comments, "problems": problems},
                         ensure_ascii=False, indent=2))
    elif wrote:
        pass
    elif args.params is not None:
        text = format_params(args.project, meta, args.params)
        print(text)
        # 组名给错退 2。判据与 JSON 那条路共用 `_param_hits()`，不另写一份。
        if args.params and not _param_hits(meta.get("params") or [], args.params):
            return 2
    elif args.devices:
        print(format_devices(args.project, meta, rows, comments))
    elif args.device:
        print(format_xref(rows, args.device, comments, meta.get("scope")))
    else:
        print(format_review(args.project, meta, rows, problems))
    return 1 if _threshold_hit(rows, args.fail_on) else 0


if __name__ == "__main__":
    sys.exit(main())
