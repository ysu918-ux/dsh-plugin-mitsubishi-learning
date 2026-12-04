#!/usr/bin/env python3
"""离线读取 .gx3 容器内部结构 —— 第三条通道，不需要 GX Works3。

## 为什么要有这个脚本

前两条通道都有硬性前提：MCP 通道靠第三方工具把梯形图渲染成 ASCII（含 `FUNCALL`
的程序会整段退化成 `(bloque 'funcs' sin decodificar)`），XML 通道要靠
`GXW3Call.dll` + 已安装的 GX Works3。两条都读不到的地方，就永远读不到。

实测发现 **`.gx3` 本身就是一个 ZIP**（`PK\\x03\\x04`），里面：

| 条目 | 内容 |
| --- | --- |
| `{程序id}_LDDB.db` | 每个程序一个 **SQLite** 库，`LadderBlocks` 表存梯形图 |
| `{程序id}_MilDB.db` | 指令表侧数据 |
| `LabelData.db` | 变量/标签表（也是 SQLite） |
| `_Project.txc` / `*.qpg` / `*.pcode` | 加密或私有二进制，本脚本不碰 |

**程序 id 与 MCP 的 `listar_programas` 完全一致**（如 `60112a778927b369`），
所以这是一条可以与既有通道对账的独立来源，而不是另一套编号。

## 梯形图怎么存的

`LadderBlocks.data` 是一段文本，两种表示**并列**存放，必须按位置对齐才能还原：

```
V1:14:...:a:SM:a:T:ZRST:M:M:ZRST:Y:Y:FMOV:K_1:D:K_1:cb{fg=fg{dim=5x3:es=[e{...}:pos=0,0 ...]}}
        └──────────── 平铺 token 流 ────────────┘    └──────── 网格（位置 + 数字）────────┘
```

- **平铺流**给助记符（`ZRST`/`FMOV`）和设备**类型字母**（`M`/`Y`/`D`/`SM`），
  但**不带编号**；触点写成 `a:SM`、`b:T`、`p:X`（`a`=常开、`b`=常闭、`p`=上升沿）。
- **网格**给 `pos=列,行`、操作数**编号**（`d{a=8002}`）、常量（`c{v=255}`）、
  变量引用（`l{id=#}` 指向 `_lid/<LabelID>/<RowID>`），但**不带助记符**。

对齐规则：按 `pos` 的（列, 行）顺序遍历格子；触点消费 2 个 token（类型 + 设备字母），
指令格消费 1 个助记符 + 每个参数 1 个 token。逐格对完，两条表示就合成一条指令表。

## 常量与操作数类型

| `vt` | 含义 | 取值 |
| --- | --- | --- |
| `nn` | 设备编号（十进制） | `d{a=8002}` + 类型字母 `SM` → `SM8002` |
| `A16` / `A16s` | 16 位整数常量 | `c{v=255}` → `K255` |
| `Aea` | 32 位实数常量 | `c{v=40490FDC}` → IEEE754 float32 → `E3.141593` |
| `Abl` | 位软元件/变量 | `l{id=#}` → 查 `LabelData.db` |
| `p` | 指针/标号 | 见 `P0` 处理 |

## 变量名怎么解析

`LabelData.db` 三张表串起来：

```
LabelTbl(LabelID) → RowTbl(LabelID, RowID, RowNo) → ColumnDataTbl(LabelID, RowID, ColumnID)
```

`ColumnID=1` 是变量方向（`VAR_INPUT`/`VAR_OUTPUT`/`VAR`），`ColumnID=2` 是变量名，
`RowID=-2`/`-3` 固定是 `EN`/`ENO`。所以 `_lid/10660967395438660800/1` → `每一度弧度值`。

## 安全边界

只读。ZIP 用 `zipfile` 读进内存，SQLite 库解到 `%TEMP%` 下的临时目录，跑完删掉。
**不写回 `.gx3`、不改原文件、不启动 GX Works3、不连 PLC。** 每个工程读前后核
SHA-256 / 大小 / mtime，不一致即报错退出。

## 已知不支持

- `funcs{...}`（FB 调用块）只报出被调 FB 名与引脚个数，不展开引脚绑定。
- `blocktype` 1/2 是 ST 块，只报「有 ST 正文」，不解析 ST 语法。
- 复杂分支（块组）暂按「同列=并联、跨列=串联」的简化拓扑出指令，
  与 ASCII 引擎的三种支路画法**没有做过对账**，见 `--strict`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import sys
import tempfile
import zipfile
from collections import Counter

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

#: `--json` 失败时给的骨架：与成功路径同名，值为空。消费者可以无条件取
#: `data["programs"]` / `data["meta"]`，再看 `data.get("error")` 有没有值。
_EMPTY = {"project": "", "meta": {}, "programs": {}}

# ---------------------------------------------------------------- 常量

#: `blocktype` 语义（实测 23 工程 213 个块归纳）
BLOCK_KINDS = {
    0: "ld",       # 梯形图块（最常见，147 个）
    1: "st",       # ST 块
    2: "st_title",  # 带标题的 ST 块
    4: "ld_fb",    # 带 FB 名的梯形图块
    5: "end",      # END 块
    6: "ld_func",  # 含 FUNCALL 的梯形图块
}

#: 触点前缀 → 助记符（`a` 常开、`b` 常闭、`p` 上升沿）
CONTACT_MNEMONIC = {"a": "LD", "b": "LDI", "p": "LDP"}

#: 指令格 `ct` 取值 → 是否输出线圈
_COIL_CT = {"a"}

_PID_RE = re.compile(r"^([0-9a-f]{8,})_LDDB\.db$")


class ContainerError(RuntimeError):
    """容器读取失败。"""


# ---------------------------------------------------------------- 指纹

def fingerprint(path):
    """读文件指纹，用于前后完整性核对。"""
    stat = os.stat(path)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return {
        "sha256": digest.hexdigest(),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


# ---------------------------------------------------------------- 文本解析

def _match_delim(text, index, opener, closer):
    """从 index 处（必须是 opener）找到配对的 closer，返回其下标。"""
    depth = 0
    while index < len(text):
        char = text[index]
        if char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return -1


def _find_list(text, key):
    """取 `key=[...]` 的方括号内容。"""
    marker = key + "=["
    start = text.find(marker)
    if start < 0:
        return None
    inner = start + len(marker)
    end = _match_delim(text, inner - 1, "[", "]")
    return text[inner:end] if end > 0 else None


def _find_brace(text, key):
    """取 `key{...}` 的花括号内容。"""
    marker = key + "{"
    start = text.find(marker)
    if start < 0:
        return None
    inner = start + len(marker)
    end = _match_delim(text, inner - 1, "{", "}")
    return text[inner:end] if end > 0 else None


def _split_top(text):
    """按顶层 `:` 切分，`{}`/`[]`/`()` 内部的冒号不切。"""
    parts, buffer, depth = [], [], 0
    for char in text:
        if char in "{([":
            depth += 1
            buffer.append(char)
        elif char in "})]":
            depth -= 1
            buffer.append(char)
        elif char == ":" and depth == 0:
            parts.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
    if buffer:
        parts.append("".join(buffer))
    return parts


def _kv(body):
    """`a=8002:vt=nn` → dict。"""
    result = {}
    for item in _split_top(body):
        if "=" in item:
            key, _, value = item.partition("=")
            result[key] = value
    return result


def _parse_cells(grid_body):
    """从 `fg{...}` 里取出每个 `e{s=...}` 的正文。"""
    cells, cursor = [], 0
    while True:
        cursor = grid_body.find("e{s=", cursor)
        if cursor < 0:
            break
        end = _match_delim(grid_body, cursor + 1, "{", "}")
        if end < 0:
            break
        cells.append(grid_body[cursor + 2:end])
        cursor = end + 1
    return cells


def _parse_cell(body):
    """单个格子 → {pos, op, ct, args, types}。"""
    cell = {"pos": None, "op": None, "ct": None, "args": [], "types": []}

    match = re.search(r"pos=(-?\d+),(-?\d+)", body)
    if match:
        cell["pos"] = (int(match.group(1)), int(match.group(2)))

    match = re.search(r"op=(c\w+?)\{", body)
    if match:
        cell["op"] = match.group(1)

    match = re.search(r"ct=(\w+)", body)
    if match:
        cell["ct"] = match.group(1)

    args_body = _find_list(body, "args")
    if args_body:
        for item in _split_top(args_body):
            item = item.strip()
            if len(item) > 2 and item[1] == "{":
                kind = item[0]
                cell["args"].append((kind, _kv(item[2:-1])))
            elif item:
                cell["args"].append((item[0], {}))

    cell["types"] = re.findall(r"vt=(\w+)", _find_list(body, "as") or "")
    return cell


def parse_block(data):
    """解析一个 `LadderBlocks.data`。"""
    block = {
        "dim": None,
        "cells": [],
        "tokens": [],
        "fb_calls": [],
        "st": None,
        "kind": None,
    }

    if "end{type=end" in data:
        block["kind"] = "end"
        return block

    # FB 调用块：`fbcs{fb=fb{...}:ig=[...]:og=[...]}`。**必须抢在 `fg{}` 之前判**，
    # 否则 `_find_brace(data, "fg")` 会找到 `ig` 里那个小电路的网格，把「输入
    # 引脚的电路」当成程序正文，输出 `LD 实例` / `1 EN` 这种半成品。
    fbcs = _find_brace(data, "fbcs")
    if fbcs is not None:
        block["kind"] = "fb_call"
        block["fb"] = _parse_fbcs(fbcs)
        head = data.split("fbcs{")[0]
        tokens = [item for item in _split_top(head) if item]
        layout, start = [], 2
        if len(tokens) >= 2:
            try:
                count = int(tokens[1])
            except ValueError:
                count = 0
            layout = tokens[2:2 + count]
            start = 2 + count
        block["layout"] = layout
        block["tokens"] = tokens[start:]
        return block

    st_body = _find_brace(data, "st")
    if st_body is not None:
        block["kind"] = "st"
        block["st"] = st_body
        return block

    block["kind"] = "ld"

    grid = _find_brace(data, "fg")
    if grid is None:
        return block

    dim = re.search(r"dim=(-?\d+)x(-?\d+)", grid)
    if dim:
        block["dim"] = (int(dim.group(1)), int(dim.group(2)))

    block["cells"] = [_parse_cell(body) for body in _parse_cells(grid)]

    head = data.split("cb{")[0].split("st{")[0]
    tokens = _split_top(head)
    # 头部形状：`V1:<N>:<N 个布局数字>:<token 流>`，N 是布局表长度，必须跳过
    layout = []
    start = 2
    if len(tokens) >= 2:
        try:
            count = int(tokens[1])
        except ValueError:
            count = 0
        layout = tokens[2:2 + count]
        start = 2 + count
    block["layout"] = layout
    block["tokens"] = tokens[start:]

    for match in re.finditer(r"funcs\{fun=fun\{dn=([^:}]+):bd=([^:}]*)\}", data):
        block["fb_calls"].append({"name": match.group(1), "body": match.group(2)})

    return block


def _parse_fbcs(body):
    """`fbcs{...}` 的正文 → `{"dim":…, "groups": {"ig":[...], "og":[...]}}`。

    `ig`（输入组）/ `og`（输出组）各自是一串交替出现的：
    - `cbag{...}` —— 一小块梯形图电路，驱动/读取引脚
    - `vag{...}`  —— 引脚的值来源（`v=d{a=0}` 就是 `D0`）
    """
    groups = {}
    for key in ("ig", "og"):
        parts = []
        for item in _split_top(_find_list(body, key) or ""):
            if not item:
                continue
            if item.startswith("cbag"):
                grid = _find_brace(item, "fg") or ""
                parts.append({"kind": "circuit",
                              "cells": [_parse_cell(cell) for cell in _parse_cells(grid)]})
            elif item.startswith("vag"):
                inner = _kv(item[4:-1] if item.endswith("}") else item[4:])
                parts.append({"kind": "value",
                              "value": _kv(_find_brace(inner.get("v", ""), "d") or "")})
        groups[key] = parts
    dim = re.search(r"dim=(-?\d+)x(-?\d+)", body)
    return {"groups": groups,
            "dim": (int(dim.group(1)), int(dim.group(2))) if dim else None}


# ---------------------------------------------------------------- 变量表

#: 能不能把 SQLite 库直接读进内存（`Connection.deserialize()`，Python 3.11+）。
#: 不能就退回「写临时文件」的老路——功能一样，只是慢，不能因此报错。
_SQLITE_MEMORY_OK = hasattr(sqlite3.Connection, "deserialize")


def _open_db(source):
    """打开一个 SQLite 库：`bytes` 走内存库，`str` 走文件库。"""
    if isinstance(source, (bytes, bytearray)):
        con = sqlite3.connect(":memory:")
        con.deserialize(bytes(source))
        return con
    return sqlite3.connect(source)


class Labels:
    """`LabelData.db` 的只读视图。"""

    def __init__(self, source):
        """`source` 可以是库文件的路径，也可以是库的字节内容（走内存库）。"""
        self._con = _open_db(source)
        self._cache = {}

    def close(self):
        self._con.close()

    def name_of(self, label_id, row_id):
        """`_lid/<label_id>/<row_id>` → 变量名。"""
        key = (str(label_id), str(row_id))
        if key in self._cache:
            return self._cache[key]
        rows = self._con.execute(
            "select ColumnStrValue, ColumnIntValue from ColumnDataTbl "
            "where LabelID=? and RowID=? and ColumnID='2'",
            (key[0], key[1]),
        ).fetchall()
        value = None
        for text, number in rows:
            if text not in (None, ""):
                value = text
                break
            if number:
                value = str(number)
                break
        self._cache[key] = value
        return value

    def direction_of(self, label_id, row_id):
        """变量的方向（`VAR_INPUT` 等），取 `ColumnID='1'`。"""
        rows = self._con.execute(
            "select ColumnStrValue from ColumnDataTbl "
            "where LabelID=? and RowID=? and ColumnID='1'",
            (str(label_id), str(row_id)),
        ).fetchall()
        for (text,) in rows:
            if text not in (None, ""):
                return text
        return None

    def pou_name(self, label_id):
        """该 LabelID 对应的 POU 名（`RowID=-1`）。"""
        return self.name_of(label_id, -1)

    def variables(self, label_id):
        """列出该 LabelID 下所有变量行。"""
        rows = self._con.execute(
            "select RowID, RowNo from RowTbl where LabelID=? order by cast(RowNo as integer)",
            (str(label_id),),
        ).fetchall()
        out = []
        for row_id, row_no in rows:
            name = self.name_of(label_id, row_id)
            if name is None:
                continue
            out.append({
                "row_id": int(row_id),
                "row_no": int(row_no),
                "name": name,
                "direction": self.direction_of(label_id, row_id),
            })
        return out


# ---------------------------------------------------------------- 常量解码

def format_hex(number):
    """`H` 常量的写法：十六进制大写，首位是字母时补一个 `0`。

    实测 XML 侧：`H1`、`H6`（首位是数字，不补），`H0F`、`H0FA05`（首位是
    字母，补 `0`）——补零是为了不和软元件名混淆。
    """
    digits = "%X" % number
    return "H" + ("0" + digits if digits[0].isalpha() else digits)


def _constant_float(raw):
    """位模式 → `E` 文本；`raw` 是十六进制串。解不出返回 `None`。"""
    try:
        value = struct.unpack(">f", bytes.fromhex(raw.zfill(8)))[0]
    except (ValueError, struct.error):
        return None
    # 7 位有效数字：`3.141593` 而不是 `3.14159`，与 XML 侧对齐
    return "E" + ("%.7g" % value)


def _constant_int(raw, arg):
    """`raw` → `K` 文本。8 位十六进制串按十六进制解，其余按十进制。"""
    try:
        number = int(raw, 16) if re.fullmatch(r"[0-9A-Fa-f]+", raw) and len(raw) == 8 else int(raw)
    except ValueError:
        return "K" + raw
    if arg.get("si") == "s" and number > 0x7FFF:
        number -= 0x10000
    return "K%d" % number


#: float32 的最小正规数。比它小的非零值都是**次正规数**——人手写的实数常量
#: 不可能落在这一段（最近的也要 1.4e-45），所以它一定是整数位模式被当浮点读了。
_FLOAT_MIN_NORMAL = 1.17549435e-38


def decode_constant(arg, token=None):
    """把 `c{...}` 参数解成 `K`/`H`/`E` 常量文本。

    判据只有一条：**平铺流的 token 说了算**，`vt` 只是槽位的声明类型、不可靠。

    - `H_*` → 十六进制（网格只给十进制值，`v=64005` → `H0FA05`）
    - `E_*` → 实数（`E_2n` 是浮点标记）
    - `K_*` → 整数。**即使 `vt=Aea` 也是整数**——实测 `三菱高速脉冲-单轴.gx3`
      里 `PLSY K7680 K64000 K1` 的三个操作数全部带 `vt=Aea`，按浮点解就成了
      `E5.739719e-40` / `E1.401298e-45` 这种次正规数，等于把轴号、脉冲数全毁掉。
    - 没有可用 token 时才退回 `vt`，且**次正规数一律按整数重解**（见上）。

    `Ar32` 是 32 位整数/寄存器，从来不是浮点；`Aea` 才是实数槽位。两者都可能
    出现在同一个指令里，所以不能只看其中一个。
    """
    vt = arg.get("vt")
    raw = arg.get("v", "0")

    if token and token.startswith("H_"):
        try:
            return format_hex(int(raw))
        except ValueError:
            return "H" + raw

    if token and token.startswith("E_"):
        return _constant_float(raw) or "E?"

    if token and token.startswith("K_"):
        return _constant_int(raw, arg)

    if vt == "Aea":
        text = _constant_float(raw)
        if text is None:
            return "E?"
        value = struct.unpack(">f", bytes.fromhex(raw.zfill(8)))[0]
        if value and abs(value) < _FLOAT_MIN_NORMAL:
            return _constant_int(raw, arg)
        return text

    return _constant_int(raw, arg)


def decode_label_ref(text, labels):
    """`_lid/10660967395438660800/1` → 变量名。"""
    match = re.fullmatch(r"_lid/(\d+)/(-?\d+)", text)
    if not match:
        return text
    label_id, row_id = match.group(1), match.group(2)
    name = labels.name_of(label_id, row_id) if labels else None
    return name or "_lid/%s/%s" % (label_id, row_id)


# ---------------------------------------------------------------- MIL 通道

#: `lct` 的 `lt` → 触点助记符；`B:` 前缀表示常闭（三菱的常闭是 `ANI`/`ORI`/`LDI`）
_LT_MNEMONIC = {"l": "LD", "o": "OR", "a": "AND"}
_LT_NEGATED = {"LD": "LDI", "OR": "ORI", "AND": "ANI"}

#: 比较触点：MIL 用 `LE`/`GT` 这类标记，显示成 `<=`/`>`，
#: 再与 `lt` 的 LD/OR/AND 拼成 `LD<=`/`AND>`（三菱的比较触点就是这么写的）
_COMPARE = {"LE": "<=", "GE": ">=", "GT": ">", "LT": "<", "EQ": "=", "NE": "<>"}

#: 比较运算符的**显示形式**。两条通道的头部写法不同：MIL 的头部是 `LE`/`GE`
#: 这类键，梯形图网格的头部直接就是 `<=`/`>=` 本身。
_COMPARE_OPERATORS = frozenset(_COMPARE.values())

#: **已删除（1.125.0）**：这里原来有个 `STACK_MNEMONICS`（`MPS`/`MRD`/`MPP`/`ORB`/`ANB`/
#: `ME`/`MEP`/`MEF`/`INV` 九个），注释写着「`sct` 格只消费一个 token」。
#:
#: 删的理由：`_parse_mil` 的 `sct` 分支是
#: `out.append({"mnemonic": head, "operands": [], "kind": "stack", "text": head})`——
#: **直接透传 `head`，一次都没查过这个集合**。全包（含 `evals/`、`tests/`）搜索这个
#: 名字只有定义那一行，是纯死常量。
#:
#: 不改成「拿它做校验」是因为那会引入一条没人验过的失败路径：`sct` 格出现集合外的
#: 助记符时该报错还是照旧输出？本机没有反例可验，加了也只是把猜测写进判据。
#: 留一个「看起来在维护栈指令白名单」的空集合，比没有更坏——`ABS_WHITELIST` 就是
#: 这么活了很久的（见 `package_check.py` 同位置的注释）。


def _parse_mc(body):
    """一个 `mc{...}` → {op, lt, args, types}。

    注意 `mc` 有**两层** `as`：外层 `as=[参数]` 是操作数，
    内层 `op=lct{...as=[as{vt=Abl}]}` 是类型。必须先按顶层 `:` 切开，
    否则会把类型表当成参数表（表现为 `LD SM` 丢了编号）。
    """
    item = {"op": None, "lt": None, "args": [], "types": []}

    parts = _split_top(body)
    inner = parts[0] if parts else ""

    match = re.search(r"op=(\w+)\{", inner)
    if match:
        item["op"] = match.group(1)

    match = re.search(r"lt=(\w+)", inner)
    if match:
        item["lt"] = match.group(1)

    inner_as = _find_list(inner, "as")
    item["types"] = re.findall(r"vt=(\w+)", inner_as or "")

    args_body = None
    for part in parts[1:]:
        if part.startswith("as=[") or part.startswith("args=["):
            args_body = part.split("[", 1)[1]
            if args_body.endswith("]"):
                args_body = args_body[:-1]
            break

    if args_body:
        for raw in _split_top(args_body):
            raw = raw.strip()
            if len(raw) > 2 and raw[1] == "{":
                item["args"].append((raw[0], _kv(raw[2:-1])))
            elif raw:
                item["args"].append((raw[0], {}))

    return item


def parse_mil(data):
    """解析一个 MIL 块。"""
    head = data.split("ms{")[0]
    tokens = _split_top(head)
    layout, start = [], 2
    if len(tokens) >= 2:
        try:
            count = int(tokens[1])
        except ValueError:
            count = 0
        layout = tokens[2:2 + count]
        start = 2 + count
    stream = tokens[start:]

    statements = []
    ms_body = _find_brace(data, "ms")
    if ms_body:
        el = _find_list(ms_body, "el")
        if el:
            cursor = 0
            while True:
                cursor = el.find("mc{", cursor)
                if cursor < 0:
                    break
                end = _match_delim(el, cursor + 2, "{", "}")
                if end < 0:
                    break
                statements.append(_parse_mc(el[cursor + 3:end]))
                cursor = end + 1

    return {"layout": layout, "tokens": stream, "statements": statements}


def _consume(statements, tokens, offset, labels):
    """从 offset 开始按 mc 列表消费 token。

    返回 ``(指令, 结束位置, 违规数, 问题)``。违规数是「头部不像助记符」或
    「参数不像操作数」的计数，用来在多个候选偏移里挑出正确的那一个。
    """
    cursor = offset
    out, problems, violations = [], [], 0

    for statement in statements:
        op = statement["op"]
        if cursor >= len(tokens):
            problems.append("token 流在 op=%s 处提前耗尽" % op)
            break
        head = tokens[cursor]
        cursor += 1
        # `m`（指针标号）的头部固定是 `Pointer` 标记，不是指令，不参与判据
        if op != "m" and not _head_ok(head):
            violations += 1

        if op == "m":
            # 指针标号：头部是 `Pointer` 标记，真正的 `P` 在参数位上，
            # 所以必须先消费参数 token，再用它拼 `P0`（ASCII 里渲染成 POU 标题注释）
            marks = []
            for _index, arg in enumerate(statement["args"]):
                token = tokens[cursor] if cursor < len(tokens) else None
                if token is not None:
                    marks.append(token)
                    cursor += 1
            number = statement["args"][0][1].get("a", "0") if statement["args"] else "0"
            mark = marks[0] if marks else "P"
            out.append({"mnemonic": mark, "operands": [number], "kind": "pointer",
                        "text": "%s%s" % (mark, number)})
            continue

        if op == "sct":
            out.append({"mnemonic": head, "operands": [], "kind": "stack", "text": head})
            continue

        if op == "lct":
            base = _LT_MNEMONIC.get(statement["lt"] or "l", "LD")
            if head in _COMPARE:
                # 比较触点：`lt` 决定 LD/OR/AND，头部决定运算符
                mnemonic = base + _COMPARE[head]
            elif head.startswith("B"):
                mnemonic = _LT_NEGATED.get(base, base)
            else:
                mnemonic = base
        elif head in ("A", "B"):
            mnemonic = "LDI" if head == "B" else "LD"
        else:
            mnemonic = head

        operands = []
        for index, arg in enumerate(statement["args"]):
            vt = statement["types"][index] if index < len(statement["types"]) else None

            # FB 实例成员（`I{b=<实例>:m=<成员>}`）占**两个** token：
            # 先实例引用，再成员引用，渲染成 `实例.成员`
            if arg[0] == "I":
                base = tokens[cursor] if cursor < len(tokens) else None
                member = tokens[cursor + 1] if cursor + 1 < len(tokens) else None
                if base is not None:
                    cursor += 1
                if member is not None:
                    cursor += 1
                operands.append("%s.%s" % (
                    _resolve_operand(base, ("l", {}), labels, vt),
                    _resolve_operand(member, ("l", {}), labels, vt),
                ))
                continue

            token = tokens[cursor] if cursor < len(tokens) else None
            if token is not None and not _operand_ok(token):
                violations += 1
            operands.append(_resolve_operand(token, arg, labels, vt))
            if token is not None:
                cursor += 1

        # 语句尾部可能挂注释：`<注释文本>:s`（`s` 是字符串标记）。
        # 不跳掉的话下一条语句会拿注释文字当助记符，整块错位。
        if cursor < len(tokens) and tokens[cursor] == "s":
            cursor += 1
        elif cursor + 1 < len(tokens) and tokens[cursor + 1] == "s" and not _head_ok(tokens[cursor]):
            cursor += 2

        mnemonic = with_width_prefix(mnemonic, statement["types"], op)
        out.append({"mnemonic": display_mnemonic(mnemonic), "operands": operands, "kind": op})

    return out, cursor, violations, problems


def zip_mil(parsed, labels):
    """MIL 平铺流与 `mc` 列表对齐，还原指令表。

    对齐规则：每个 `mc` 消费「1 个头部 token + 每个参数 1 个 token」；
    `sct`（无操作数的栈指令）与 `m`（指针标号）只有头部。

    **偏移靠「恰好消费完 + 不像指令的地方最少」自动确定**：FB 调用块的
    平铺流前面会多出 `<计数>:<返回类型>:<标志>` 三个 token（实测 `1:BOOL:NO`），
    硬编码位置换个工程就会错位，所以对 0..7 逐个试，取「零违规且消费干净」的。
    """
    tokens = parsed["tokens"]
    statements = parsed["statements"]

    if not statements:
        return [], []

    best = None
    for offset in range(0, min(8, max(len(tokens), 1))):
        raw, end, violations, problems = _consume(statements, tokens, offset, labels)
        if problems:
            continue
        score = (violations, 0 if end == len(tokens) else abs(end - len(tokens)))
        if best is None or score < best[0]:
            best = (score, raw, offset, end)

    if best is None:
        return [], ["token 流与 mc 列表完全对不上（%d 个 token / %d 条语句）"
                    % (len(tokens), len(statements))]

    score, raw, offset, end = best
    problems = []
    if score[0]:
        problems.append("%d 处 token 与语句类型不匹配（偏移 %d）" % (score[0], offset))
    # 块尾允许有少量元数据（实测 FB 调用块尾部还有一个计数 token），
    # 只有残留里出现像指令/像操作数之外的东西才报。
    leftover = tokens[end:]
    if leftover and not all(
        re.match(r"^-?\d+$", tok) or tok in ("BOOL", "INT", "REAL", "NO")
        for tok in leftover
    ):
        problems.append("消费到 %d / %d 个 token 后停下" % (end, len(tokens)))

    out = []
    for item in raw:
        if item["kind"] == "pointer":
            text = item["text"]  # `P0` 是连写的，不能按空格拼
        else:
            text = " ".join([item["mnemonic"]] + [o for o in item["operands"] if o]).strip()
        out.append({
            "mnemonic": item["mnemonic"],
            "operands": item["operands"],
            "kind": item["kind"],
            "text": text,
        })
    return out, problems


#: 平铺流里出现的设备/常量标记。用于判断「这个 token 像参数还是像助记符」
_DEVICE_TOKEN_RE = re.compile(
    r"^(?:SM|SD|SB|SW|S|X|Y|M|L|F|V|B|W|D|R|ZR|Z|T|C|ST|LT|LC|SfcS|Sfc|"
    r"K_\d+|H_\d+|E_2n|N|i|s|P|Pointer)$"
)
_MNEMONIC_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def _head_ok(token):
    """头部 token 应该像助记符或触点前缀。"""
    if token in ("A", "B"):
        return True
    if _DEVICE_TOKEN_RE.match(token):
        return False
    return bool(_MNEMONIC_RE.match(token)) or token.startswith(("_lid/", "_pouid/"))


def _operand_ok(token):
    """参数 token 应该像设备/常量/变量引用/数字。"""
    return bool(
        _DEVICE_TOKEN_RE.match(token)
        or token.startswith(("_lid/", "_pouid/"))
        or re.match(r"^-?\d+$", token)
        or token == "#"
    )


#: 八进制设备（iQ-F 的 X/Y）。容器把「显示用的八进制数字」当十六进制数存，
#: 所以还原时按十六进制格式化即可——iQ-R 的 X/Y 本身是十六进制，同样成立。
_OCTAL_DEVICES = frozenset({"X", "Y", "DX", "DY"})

#: 容器内部的设备标记 → GX Works3 里显示的名字。
#: `SfcS` 是 SFC 步进继电器在容器里的写法，梯形图上显示成 `S`
#: （`SET SfcS0` 在 XML 侧是 `SET S0`）。
_DISPLAY_DEVICE = {"SfcS": "S", "Sfc": "S"}

#: 容器内部的助记符 → GX Works3 里显示的助记符。
#: `STLRET` 是 SFC 步进返回，GX 写成 `RETSTL`（两个词顺序相反）。
_DISPLAY_MNEMONIC = {"STLRET": "RETSTL"}


def format_device(token, number):
    """`X` + 16 → `X10`；`Y` + 256 → `Y100`；`SfcS` + 0 → `S0`。

    实测：容器存 `a=16`，GX 显示 `X10`（`0x10`）；存 `a=256`，显示 `Y100`
    （`0x100`）。十进制设备（`M`/`D`/`T`/`C`）直接拼数字，不要做这个转换。
    """
    token = _DISPLAY_DEVICE.get(token, token)
    if token in _OCTAL_DEVICES:
        try:
            return token + ("%X" % int(number))
        except (TypeError, ValueError):
            return "%s%s" % (token, number)
    return "%s%s" % (token, number)


def display_mnemonic(mnemonic):
    """把容器内部的助记符换成 GX Works3 显示用的写法。"""
    return _DISPLAY_MNEMONIC.get(mnemonic, mnemonic)


def with_width_prefix(mnemonic, types, op):
    """给 32 位指令补回 `D` 前缀——容器只存**基础助记符**，位宽记在操作数类型里。

    ## 为什么必须补

    容器把 `DPLSY` 存成 `PLSY` + 操作数类型 `A32`。直接印出来就是
    `PLSY K7680 K0 K1`、`DRVI K-140800 K12800 K1 M17`——**这两条在 FX5 上不存在**：

    | 手册页 | 16 位（无前缀） | 32 位（`D` 前缀） |
    |---|---|---|
    | `JY997D58701` `text/24007.html` | `DRVI` s1 = -32768～+32767（带符号BIN16位） | `DDRVI` s1 = -2147483648～+2147483647（带符号BIN32位） |
    | `JY997D58701` `text/24001.html` | `PLSY` | `DPLSY` |

    `K-140800` 落在 16 位范围外，所以那一条**只能是** `DDRVI`。把 `DRVI` 印在
    指令表上，等于教一个不存在的指令。

    ## 判据与边界

    只对 `cl`（线圈/功能指令）补：`lct` 的比较触点也可能带 32 位操作数
    （`D=` 32 位比较），补成 `DLD=` 是错的。助记符已经以 `D` 开头的不动
    （`DHCMOV`、`DSZR` 本身就是这个名字）。非字母开头的不动（`+`、`=`）。
    """
    if op != "cl" or not mnemonic[:1].isalpha() or mnemonic.startswith("D"):
        return mnemonic
    if "A32" in (types or []):
        return "D" + mnemonic
    return mnemonic


def _resolve_operand(token, arg, labels, vt=None):
    """一个操作数：平铺流给类型/引用，网格给编号或常量值。

    `vt` 来自 `as=[as{vt=...}]`，与参数**按位置对应**——常量是整数还是
    IEEE754 实数全靠它，取错了会把 `3.141593` 显示成 `K1078530012`。
    """
    if token is None:
        return "?"

    # 变量引用在平铺流里是完整的 `_lid/...`，网格里只有 `l{id=#}`
    if token.startswith("_lid/"):
        return decode_label_ref(token, labels)

    if token.startswith("_pouid/"):
        return token

    kind, body = arg if arg else ("d", {})
    vt = vt or body.get("vt")

    if kind == "c":
        body = dict(body)
        body.setdefault("vt", vt)
        return decode_constant(body, token)

    if kind == "d":
        number = body.get("a", "0")
        if token in ("", "#"):
            return "D" + str(number)
        return format_device(token, number)

    return token


def zip_block(block, labels):
    """把网格与平铺流对齐，还原每条指令。

    每个格子统一消费「1 个头部 token + 每个参数 1 个 token」：
    头部是 `a`/`b`/`p` 时是触点，`c` 是线圈，其余是助记符（含 `>=` 这类比较触点）。

    返回 ``(instructions, problems)``。
    """
    tokens = list(block["tokens"])
    cells = sorted(
        (c for c in block["cells"] if c["pos"] is not None),
        key=lambda c: (c["pos"][0], c["pos"][1]),
    )

    instructions, problems = [], []
    cursor = 0

    for cell in cells:
        pos = cell["pos"]
        if cursor >= len(tokens):
            problems.append("pos=%s 平铺流已耗尽（格子比 token 多）" % (pos,))
            break

        head = tokens[cursor]
        cursor += 1

        if cell["op"] == "ct":
            # 触点的助记符由格子的 `ct` 决定（`p` 是上升沿，不是常开）。
            # 头部是 `<=`/`>=` 这类运算符时是比较触点，运算符拼在 LD/OR/AND 后面。
            base = CONTACT_MNEMONIC.get(cell["ct"] or head, "LD")
            operator = _COMPARE.get(head) or (
                head if head in _COMPARE_OPERATORS else None)
            mnemonic = base + operator if operator else base
        elif head == "c":
            mnemonic = "OUT"
        elif head in ("a", "b", "p"):
            mnemonic = CONTACT_MNEMONIC.get(head, "LD")
        else:
            mnemonic = head

        operands = []
        for index, arg in enumerate(cell["args"]):
            # 类型按位置取（`as=[as{vt=Aea}:as{vt=Ar32}]`）；不传的话常量
            # 一律按整数解，`E3.141593` 会变成 `K1078530012`
            vt = cell["types"][index] if index < len(cell["types"]) else None

            # FB 实例成员（`I{b=<实例>:m=<成员>}`）占**两个** token，
            # 渲染成 `实例.成员`；只消费一个会把成员名当下一格的头部。
            if arg[0] == "I":
                base = tokens[cursor] if cursor < len(tokens) else None
                member = tokens[cursor + 1] if cursor + 1 < len(tokens) else None
                if base is not None:
                    cursor += 1
                if member is not None:
                    cursor += 1
                operands.append("%s.%s" % (
                    _resolve_operand(base, ("l", {}), labels, vt),
                    _resolve_operand(member, ("l", {}), labels, vt),
                ))
                continue

            token = tokens[cursor] if cursor < len(tokens) else None
            operands.append(_resolve_operand(token, arg, labels, vt))
            if token is not None:
                cursor += 1

        mnemonic = display_mnemonic(with_width_prefix(mnemonic, cell["types"], cell["op"]))
        instructions.append({
            "pos": pos,
            "op": cell["op"],
            "mnemonic": mnemonic,
            "operands": operands,
            # 与 MIL / fb_call 通道保持一致：都带 `text`，调用方不用自己拼
            "text": " ".join([mnemonic] + [o for o in operands if o]).strip(),
        })

    return instructions, problems


def zip_fb_call(block, labels):
    """`fbcs{...}` FB 调用块：引脚绑定 + 输入/输出侧的小电路。

    平铺流的形状（实测，与 `MIL` 侧对**同一个** FB 的渲染一致）：

        <FB 名> <实例> [计数]
        ig: <引脚> <电路 token…> <值引脚> <设备前缀>
        og: <引脚> <电路 token…> <值引脚> <设备前缀>

    `cbag` 的格子按**声明顺序**消费 token，不能按 `pos` 排序：线圈在网格里
    排在触点右边（`pos=1,0` / `pos=0,0`），但 token 流里线圈在前。

    `ig` 的值流向 FB 内部（`MOV D0 实例.输入X`），`og` 的值流出（`MOV
    实例.输出Y D2`）——方向不同，不能拼成同一种写法。
    """
    tokens = list(block["tokens"])
    groups = (block.get("fb") or {}).get("groups") or {}
    instructions, problems = [], []
    cursor = 0

    def take():
        nonlocal cursor
        if cursor >= len(tokens):
            return None
        token = tokens[cursor]
        cursor += 1
        return token

    name = take()
    if not name:
        return [], ["FB 调用块没有 FB 名字"]
    instance = decode_label_ref(take() or "", labels)
    # 名字和第一个引脚之间可能夹一个计数/序号 token
    while cursor < len(tokens) and re.match(r"^-?\d+$", tokens[cursor]):
        cursor += 1

    def push(mnemonic, operands, kind="fb_pin"):
        text = " ".join([mnemonic] + [item for item in operands if item]).strip()
        instructions.append({"mnemonic": mnemonic, "operands": operands,
                             "kind": kind, "text": text})

    def emit_circuit(cells):
        # 组内第一个 token 是**这组电路服务的引脚**（`EN` / `ENO`），
        # 它不是指令，不消费掉会把线圈头 `c` 当成引脚名。
        _pin = decode_label_ref(take() or "", labels)
        for cell in cells:
            head = take()
            if head is None:
                problems.append("FB 调用块的引脚电路 token 不足")
                return
            if cell["op"] == "cl":
                mnemonic = "OUT"
            elif cell["op"] == "ct":
                mnemonic = "LDI" if cell["ct"] == "b" else "LD"
            else:
                mnemonic = head
            operands = []
            for arg in cell["args"]:
                if arg[0] == "I":
                    # 实例成员占两个 token：`实例` + `成员`
                    operands.append("%s.%s" % (
                        decode_label_ref(take() or "", labels),
                        decode_label_ref(take() or "", labels)))
                else:
                    operands.append(_resolve_operand(take(), arg, labels))
            push(mnemonic, operands)

    def emit_value(value, incoming):
        pin = decode_label_ref(take() or "", labels)
        prefix = take()
        device = format_device(prefix or "D", value.get("a", "0"))
        if incoming:
            push("MOV", [device, "%s.%s" % (instance, pin)], kind="fb_bind")
        else:
            push("MOV", ["%s.%s" % (instance, pin), device], kind="fb_bind")

    for key in ("ig", "og"):
        for part in groups.get(key) or []:
            if part["kind"] == "circuit":
                emit_circuit(part["cells"])
            else:
                emit_value(part["value"], incoming=(key == "ig"))
        if key == "ig":
            push("FBCALL", ["%s (%s)" % (name, instance)], kind="fb_call")

    if cursor < len(tokens):
        leftover = [token for token in tokens[cursor:] if token]
        if leftover:
            problems.append("FB 调用块残留 %d 个 token：%s"
                            % (len(leftover), " ".join(leftover[:3])))
    return instructions, problems


def build_sequence(instructions, block_index):
    """按「同列并联、跨列串联」的简化拓扑补出 LD/OR/AND。"""
    sequence, previous_column = [], None
    for item in instructions:
        mnemonic = item["mnemonic"]
        column = item["pos"][0]
        operands = item["operands"]

        if mnemonic in ("LD", "LDI", "LDP"):
            base = mnemonic
            if previous_column is not None and column == previous_column:
                base = {"LD": "OR", "LDI": "ORI", "LDP": "ORP"}[mnemonic]
            elif previous_column is not None:
                base = {"LD": "AND", "LDI": "ANI", "LDP": "ANDP"}[mnemonic]
            sequence.append((" ".join([base] + operands)).strip())
        elif mnemonic in ("OUT", "SET", "RST", "PLS", "PLF"):
            sequence.append((" ".join([mnemonic] + operands)).strip())
        else:
            sequence.append((" ".join([mnemonic] + operands)).strip())

        previous_column = column

    return sequence


# ---------------------------------------------------------------- 容器

#: `DEVICE_DATA.DevCode` → 软元件前缀。**只收录已实测核对过的**。
#:
#: `DevCode` 是容器内部的设备类型编码，三菱没有公开文档。这里七个值的依据：
#: - `2` → SM：`SM8000=始终ON`、`SM8002=RUN后1次扫描ON`、`SM8013=1秒时钟`，三条全对
#: - `33` → SD：`SD0=最新错误代码`，且 2085 条正好是 FX5U 的 SD 注释集
#: - `16`/`17` → X/Y：`三菱简易投币机` 里 `AND X1 → MOV K1 D0`（模式1）对上注释
#:   「矿泉水选择」、`OUT Y0`（D0=1 时）对上「矿泉水指示灯」
#: - `1` → M：`M0` 对上「出货标志」，程序里 `RST M0 M100` / `LDI M0`
#: - `32` → D：`D0` 对上「模式选择」、`D1` 对上「投币次数」
#: - `101` → P：`P0/P1` 对上「手动程序/自动程序」
#:
#: **未知编码一律不猜**，记进 `comment_unknown` 让调用方决定是否提示。
DEVICE_CODE_PREFIX = {
    1: "M",
    2: "SM",
    16: "X",
    17: "Y",
    32: "D",
    33: "SD",
    101: "P",
}


#: 参数组名的最短长度。`MAIN`/`EVENT` 这种 4 字符的要留住（它们是程序文件名和
#: 工程事件表），所以门槛设 4 而不是更长。
_PARAM_NAME_RE = re.compile(rb"(?:[\x20-\x7e]\x00){4,}")

#: 长得像软元件名的串要滤掉。`SerialCommMELSOFT` 那个文件正文里带 `M1000`/`M8000`/
#: `D490`（串口参数里引用的软元件），不过滤就会被当成组名。
_DEVICE_LIKE_RE = re.compile(
    r"^(?:SM|SD|SB|SW|S|X|Y|M|L|F|V|B|W|D|R|ZR|Z|T|C|ST|LT|LC)\d+$"
)


def utf16_strings(data):
    """取出字节流里的 **UTF-16LE 明文串**（`.w3pa` 里的参数组名就是这个编码）。

    只收「每个 ASCII 字节后面跟一个 `\\x00`」的串——UTF-16LE 的 ASCII 段长这样。
    中文参数名不在这里取：实测 `.w3pa` 里没有中文，参数组名全是 ASCII。
    """
    out = []
    for match in _PARAM_NAME_RE.finditer(data or b""):
        text = match.group().decode("utf-16-le", "replace").strip()
        if text and text not in out:
            out.append(text)
    return out


def count_param_records(data):
    """`.w3pa` 的记录条数。结构：`len:u32 + type:u32 + body(len-8 字节)`。

    只做「能数出多少条」这一件事，**不解释 body**——body 的字段语义没有对照样本
    就解不出来，硬猜会造出一张错表。数不对（长度越界）时返回已经数到的条数，
    让调用方看出这个文件不是这个结构。
    """
    pos, count = 0, 0
    while pos + 8 <= len(data):
        length = struct.unpack_from("<I", data, pos)[0]
        if length < 8 or pos + length > len(data):
            break
        pos += length
        count += 1
    return count


#: 记录 body 里「索引槽」的分隔标记。每条索引项长这样：
#: `ff ff ff ff | 索引:u32 | 长度:u32 | 长度字节的值`。
_PARAM_SLOT_MARK = b"\xff\xff\xff\xff"

#: 索引槽与数组元素**共用同一个 12 字节头**：
#: `[标记:u32][索引:u32][值宽度:u32]` + 值（长度由第三项给）。
#: 元素总长是 `12 + 值宽度`，**不是固定值**——值宽度 1/2/4/6 都实测到过。
_PARAM_TAGGED_HEAD = 12

#: 数组元素的「有值」标记位。元素索引就存在低 31 位里，所以 `0x80000000|k`
#: 既能验证「这是第 k 个元素」，也能一眼看出这条记录是数组不是标量。
_PARAM_ELEMENT_FLAG = 0x80000000

#: 元素个数的上限。超过这个数基本可以判定不是数组布局（是别的结构被误读）。
_PARAM_MAX_ELEMENTS = 4096


def _scan_param_slots(item, body, cursor, size=None):
    """从 `cursor` 开始扫 `[ff ff ff ff][索引][长度][值]`，收进 `item["slots"]`。

    长度超过 8 字节的判定为「不是这个结构」，往后挪一字节重找——一处对不上
    不能让整条记录丢掉。

    **用 `bytes.find` 跳着找，不逐字节比**：一条记录的尾部短则十几字节、长则
    几十字节，逐字节比是 Python 层循环，48 万个记录乘下来很可观；`find` 是 C
    实现。语义不变——找不到标记就结束，找到但长度不合法就往后挪一字节再找。

    `size` 是 `len(body)`，由调用方给——本函数在循环里要反复用，`len` 调 1.5
    百万次也是七个百分点。
    """
    if size is None:
        size = len(body)
    while True:
        cursor = body.find(_PARAM_SLOT_MARK, cursor)
        if cursor < 0 or cursor + _PARAM_TAGGED_HEAD > size:
            return
        index, width = struct.unpack_from("<II", body, cursor + 4)
        if width <= 8 and cursor + _PARAM_TAGGED_HEAD + width <= size:
            item["slots"][index] = int.from_bytes(
                body[cursor + _PARAM_TAGGED_HEAD:
                     cursor + _PARAM_TAGGED_HEAD + width], "little")
            cursor += _PARAM_TAGGED_HEAD + width
        else:
            cursor += 1


def _parse_param_body(node, body):
    """解一条记录的 body，判定它是标量、数组还是别的（列表/组记录）。

    两种已验证的布局：

    ```
    标量 := [ver][flags][宽度][值:宽度字节] + 索引槽
    数组 := [ver][flags][宽度][元素数] + 元素数 × (12 + 值宽度) 字节 + 索引槽
    元素 := [状态:u32][0x80000000|索引:u32][值宽度:u32][值:值宽度字节]
    ```

    数组的判定**不是靠猜**：元素 0 的索引字段必须正好是 `0x80000000`，且后面
    每个元素依次是 `0x80000000|k`。全库 23 工程 6652 条数组记录逐条验过，
    索引**零例外**。

    **元素是变长的，而且同一条数组里可以不一样**——`12 + 值宽度` 才是步进。
    1.72.0 之前按固定 16 字节（值恒 4 字节）步进，等于假设每条数组的每个元素
    都占满 4 字节。实测不成立：高速 IO 的勾选表里空格存 4 字节、`○` 存 2 字节，
    于是**有勾选的那条数组恰恰判不出来**，落进 `list` 分支被当成「列表」，值
    一个都读不到。全库因此丢掉 2351 条记录（59 种 ComboBool 数组、42 种软元件
    数组），而剩下的全空格数组解析正常——所以满屏「（全空格）」不是事实，是
    解析失败之后的默认脸。这是 1.73.0 修掉的真 bug。

    都不匹配的（`NID_AnalogOutput`、`NID_ProgramSetting_List`、`NID_DevRangeM`
    这类组/列表记录，元素是变长字符串）标成 `layout="list"`，`value` 保持
    `None`——这些记录的「值」字段其实是元素个数，当成参数值报出去就是编。
    """
    item = {"node": node, "layout": "list", "width": 0, "value": None,
            "elements": {}, "slots": {}, "strings": []}
    total = len(body)
    if total < 16:
        return item
    # 四个 u32 一次解完：原来分两次 `unpack_from`，48369 条记录乘下来多出的
    # 那 4.8 万次调用比这次多解两个字段还贵。
    _ver, _flags, width, count = struct.unpack_from("<IIII", body, 0)
    item["width"] = width

    # 先试数组：元素 0 的索引字段就是 0x80000000，之后逐个 +1。
    if 0 < count <= _PARAM_MAX_ELEMENTS:
        cursor, elements = 16, {}
        for k in range(count):
            if cursor + _PARAM_TAGGED_HEAD > total:
                break
            _status, index, size = struct.unpack_from("<III", body, cursor)
            if index != (_PARAM_ELEMENT_FLAG | k) or size > 8:
                break
            start = cursor + _PARAM_TAGGED_HEAD
            if start + size > total:
                break
            elements[k] = int.from_bytes(body[start:start + size], "little")
            cursor = start + size
        else:
            item["layout"] = "array"
            item["elements"] = elements
            _scan_param_slots(item, body, cursor, total)
            # **不在这里取 `strings`**：只有 `list` 记录的元素是变长字符串、需要它
            # 取组名，数组记录没人读这个字段（全库 6647 条数组，占 4.6 万次记录
            # 里的绝大多数）。`utf16_strings` 是一次正则全扫，逐条都做等于白烧
            # 一成的总耗时。
            return item

    # 标量：值的**紧后面**必须就是索引槽标记。只看宽度不够——组/列表记录的
    # 第 4 个 u32 也是个小整数（元素个数），按宽度判会把它当成参数值报出去。
    if width in (1, 2, 4, 8) and 16 + width <= total:
        if body[12 + width:16 + width] == _PARAM_SLOT_MARK:
            item["layout"] = "scalar"
            item["value"] = int.from_bytes(body[12:12 + width], "little")
            _scan_param_slots(item, body, 12 + width, total)
            return item

    # 走到这里的只剩 `list`，**也只有它需要取串**。实测全库 38934 条标量、6647
    # 条数组，body 里一条 UTF-16 串都没有；2788 条 list 里才有 511 条（18.3%）。
    # 结构上也对得上：标量的值是定宽整数，数组元素也是定宽整数，变长字符串只
    # 出现在列表记录的元素里。给那 4.5 万条白扫一遍正则，等于白烧一成总耗时。
    item["strings"] = utf16_strings(body)
    return item


def parse_param_records(data):
    """把 `.w3pa` 拆成记录，解出**每条记录的节点 ID 与值**。

    记录外层：`len:u32 + 节点ID:u32 + body(len-8 字节)`，body 的两种已验证布局
    见 `_parse_param_body()`。

    **这是靠真实样本验证过的布局，不是猜的**：

    - 标量：`练习1.gx3` → `模拟量输入.gx3` 的 `AnalogInput` 只差 3 条记录，且都
      差在 `body +0x0c`（就是「值」那个位置），解出来是「通道 1 的 A/D 转换允许
      1→0、平均处理 0→1、平均次数 0→1000」。**方向别记反**：`练习1` 是允许（1），
      `模拟量输入` 是禁止（0）——那个工程用了 `SD6020`（通道 1）却没开允许，正是
      `R24` 报出来的那条真实缺陷。1.73.0 之前这段注释写成「0→1」，和工具自己的
      结论相反。
    - 数组：全库 6647 条数组记录的索引字段逐条等于 `0x80000000|k`，零例外。

    索引槽里那 4 个值在本机全库内**恒为 `1/0/0/0`**，含义没解出来，原样返回
    不做解释——不要拿它当「通道 1..4 的值」，通道 2 是独立节点
    （`NID_ADChange_02`）。

    返回 `[{"node","layout","width","value","elements","slots","strings"}]`，
    `layout` 取 `scalar` / `array` / `list`。`strings` **只有 `list` 记录会填**——
    标量与数组的值是定宽整数，取不出串来（全库实测 0 条），别把空列表读成
    「这里本来就没有字符串」之外的意思。长度对不上（不是这个结构）时返回
    已经解析到的部分，不抛异常。
    """
    out = []
    pos = 0
    while pos + 8 <= len(data):
        length, node = struct.unpack_from("<II", data, pos)
        if length < 8 or pos + length > len(data):
            break
        out.append(_parse_param_body(node, data[pos + 8:pos + length]))
        pos += length
    return out


#: GX Works3 工程包里的内部文件类型。本机 23 个 FX5U 工程 100% 命中前两类。
_PROJECT_ENTRY_SUFFIXES = (".db", ".w3pa", ".dat", ".version")
_PROJECT_ENTRY_NAMES = ("config.xml",)


def _looks_like_project(names):
    """ZIP 条目里有没有「GX Works3 工程」的样子。

    判据故意放到最宽：只要有一个已知的工程内部文件就放行。放这么宽是因为
    两边代价不对等——判「不像工程」会把真工程挡在外面（用户看到「读取失败」，
    却拿不出证据反驳），而漏判只是退回到旧行为（「0 个程序、0 条发现」）。
    `.w3pa`（参数文件）必须算，只认 `.db` 会把只含参数的合法工程判死。
    """
    for name in names:
        base = os.path.basename(name).lower()
        if base.endswith(_PROJECT_ENTRY_SUFFIXES) or base in _PROJECT_ENTRY_NAMES:
            return True
    return False


class Container:
    """只读打开一个 `.gx3`。"""

    def __init__(self, path):
        if not os.path.isfile(path):
            raise ContainerError("工程不存在：%s" % path)
        self.path = path
        self._temp = None
        self._labels = None
        self._comments = None
        self._unit_config = None
        #: `comments()` 遇到的不认识的 `DevCode`（不猜，交给调用方提示）
        self.comment_unknown = set()
        self._dbs = {}
        self._zip = None
        # **打不开的 `.gx3` 要变成 `ContainerError`，不能漏 `BadZipFile` 出去**：
        # `zipfile.BadZipFile` 不是 `ContainerError`，而调用方（`review_program
        # --all`、`read_project`、`gx3_container --list`）只接 `ContainerError`
        # 和 `OSError`。于是「U 盘里拷了一半的工程」会把整批扫描崩掉、抛栈，
        # 解释器退出码 1 又正好和「达阈值 1」撞在一起——CI 分不清是查出问题
        # 还是工具自己死了。`OSError` 一并收：文件被占用/没权限同理。
        try:
            self._zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as error:
            raise ContainerError("不是有效的 .gx3（ZIP 打不开）：%s" % error)
        # **能解压 ≠ 是工程**。任意一个 ZIP 改名叫 `.gx3` 也能开，之后
        # `programs()` 扫不到 `*_MilDB.db` 就返回空字典，审查结果是「0 个程序、
        # 0 条发现」——调用方看到的是「干净」，实际是「这文件根本不是工程」。
        # 判据故意放到最宽：只要有一个 `.db` 条目或一份 `Config.xml` 就放行，
        # 宁可后面按「0 个程序」报，也不误杀真工程（本机 23 个样本 100% 命中）。
        names = self._zip.namelist()
        if not _looks_like_project(names):
            self._zip.close()
            self._zip = None
            raise ContainerError(
                "不是 GX Works3 工程：ZIP 里既没有 .db 条目也没有 Config.xml"
                "（共 %d 个条目，例如 %s）"
                % (len(names), "、".join(names[:3]) if names else "空包"))

    # -- 生命周期 -------------------------------------------------

    def close(self):
        if self._labels is not None:
            self._labels.close()
            self._labels = None
        self._comments = None
        self._unit_config = None
        for con in self._dbs.values():
            con.close()
        self._dbs.clear()
        if self._zip is not None:
            self._zip.close()
            self._zip = None
        if self._temp is not None:
            shutil.rmtree(self._temp, ignore_errors=True)
            self._temp = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- 条目 -----------------------------------------------------

    def programs(self):
        """程序清单：`{程序id: {blocks, kinds}}`。"""
        out = {}
        for name in self._zip.namelist():
            match = _PID_RE.match(os.path.basename(name))
            if not match:
                continue
            pid = match.group(1)
            blocks = self.blocks(pid)
            kinds = {}
            for block in blocks:
                kind = block["kind"] or "?"
                kinds[kind] = kinds.get(kind, 0) + 1
            out[pid] = {"blocks": len(blocks), "kinds": kinds}
        return out

    def _db_source(self, entry_name):
        """取内部 SQLite 条目的内容：能用内存库就给 `bytes`，否则落临时文件给路径。

        **为什么不再一律落盘**：`--all` 跑 23 个工程要开 129 个库，每个库都是
        「写临时文件 → `sqlite3.connect` → 用完 `rmtree`」三次系统调用。实测这
        三步合计 0.42 秒，占整轮 1.36 秒的三成，全花在把 80 KB 的库搬来搬去上。
        改成 `Connection.deserialize()` 读进内存后这一块降到几乎为零。

        库都不大（全库 179 个条目，最大 397 KB、中位 80 KB），内存扛得住。
        老版本 Python 没有这个接口，退回临时文件，功能完全一样。
        """
        try:
            data = self._zip.read(entry_name)
        except KeyError:
            raise ContainerError("内部条目缺失：%s" % entry_name)
        if _SQLITE_MEMORY_OK:
            return data
        if self._temp is None:
            self._temp = tempfile.mkdtemp(prefix="gx3c_")
        target = os.path.join(self._temp, os.path.basename(entry_name))
        with open(target, "wb") as handle:
            handle.write(data)
        return target

    def _connect(self, entry_name):
        if entry_name in self._dbs:
            return self._dbs[entry_name]
        con = _open_db(self._db_source(entry_name))
        self._dbs[entry_name] = con
        return con

    def blocks(self, pid):
        """某程序的全部块（按 pos 排序）。"""
        entry = "%s_LDDB.db" % pid
        if entry not in self._zip.namelist():
            raise ContainerError("没有该程序：%s" % pid)
        con = self._connect(entry)
        rows = con.execute(
            "select blocktype, rowsize, data from LadderBlocks order by pos"
        ).fetchall()
        out = []
        for blocktype, rowsize, data in rows:
            block = parse_block(data)
            block["blocktype"] = blocktype
            block["rowsize"] = rowsize
            # blocktype 对 END / ST 是权威的：这两种块没有 `fg{}` 网格，
            # 只靠内容判会全部退化成「空梯形图块」。
            declared = BLOCK_KINDS.get(blocktype)
            if declared in ("end", "st", "st_title"):
                block["kind"] = declared
            else:
                block["kind"] = block["kind"] or declared or "?"
            out.append(block)
        return out

    def mil_blocks(self, pid):
        """某程序的 MIL 块（指令表侧）。"""
        entry = "%s_MilDB.db" % pid
        if entry not in self._zip.namelist():
            return []
        con = self._connect(entry)
        rows = con.execute("select pos, data from MIL order by pos").fetchall()
        return [parse_mil(data) for _pos, data in rows]

    def has_mil(self, pid):
        return "%s_MilDB.db" % pid in self._zip.namelist()

    def meta(self):
        """工程级元数据：CPU 型号、UnitId、格式版本。

        `Config.xml` 是明文 XML，所以**不用 DLL 也能读到 CPU 型号**——
        以前这条信息只能靠 `GXW3Call.GetPlcTypeString`（要 32 位宿主 + DLL）。
        """
        info = {"unit": None, "unit_id": None,
                "security_version": None, "format_version": None}
        for entry in ("Config.xml", "!!Config.xml"):
            if entry not in self._zip.namelist():
                continue
            text = self._zip.read(entry).decode("utf-8-sig", errors="replace")
            for key, pattern in (
                ("unit", r'Unit="([^"]*)"'),
                ("unit_id", r'UnitId="([^"]*)"'),
                ("security_version", r'SecurityVersion="([^"]*)"'),
            ):
                match = re.search(pattern, text)
                if match:
                    info[key] = match.group(1)
            break
        if "!!0001.version" in self._zip.namelist():
            text = self._zip.read("!!0001.version").decode("utf-8-sig", errors="replace").strip()
            info["format_version"] = text or None
        return info

    def unit_config(self):
        """模块配置：`UnitConfig.dat` 其实是一个 **SQLite 库**。

        读得到 **CPU 的完整订货号**（`FX5U-32MR/ES`）——`Config.xml` 只给系列
        `FX5U`，这里给到型号、IO 点数、单元版本、电源容量。以前这些只能靠
        GX Works3 界面看，或者干脆读不到。

        关键表：`Object`（型号名）、`PropertyProfile`（类别/IO 数/单元版本）、
        `PropertyProfileFXV`（FX 系列电源与 IO 明细）、`ParameterUnit`（每个
        单元的 IO 分配）、`UnitConfigInfo`（配置名）。

        **`ParameterUnit` 里 `UnitType=0` 的行是空槽位**，要滤掉，否则「单元数」
        会按槽位数算。实测全库 23 工程都只有 CPU 一个单元（无扩展模块），
        所以多模块的渲染未验证——只按表结构如实返回。
        """
        if self._unit_config is not None:
            return self._unit_config
        info = {"model": None, "category": None, "series": None,
                "io_points": None, "inputs": None, "outputs": None,
                "unit_version": None, "vendor_code": None, "comm_if": None,
                "capacity": {}, "config_name": None, "units": []}
        if "UnitConfig.dat" not in self._zip.namelist():
            self._unit_config = info
            return info
        con = self._connect("UnitConfig.dat")
        con.row_factory = sqlite3.Row

        def first(sql):
            try:
                return con.execute(sql).fetchone()
            except sqlite3.Error:
                return None

        row = first("select Name from UnitConfigInfo limit 1")
        if row is not None:
            info["config_name"] = row["Name"]

        # 型号名以 `Object.ObjectName` 为准；`PropertyProfile.FormName` 是同一
        # 型号的规范化写法，两者实测一致，取不到就互相兜底。
        obj = first("select ObjectName from Object limit 1")
        profile = first("select FormName, CategoryName, NumOfIO, UnitVersion,"
                        " VendorCode, CommIFTypeID from PropertyProfile limit 1")
        fxv = first("select SubSeriesName, NumOfInput, NumOfOutput,"
                    " CapacityOfDC5V, CapacityOfDC24V, CapacityOfDC24V2"
                    " from PropertyProfileFXV limit 1")
        if obj is not None:
            info["model"] = obj["ObjectName"]
        if profile is not None:
            info["model"] = info["model"] or profile["FormName"]
            info["category"] = profile["CategoryName"]
            info["io_points"] = profile["NumOfIO"]
            info["unit_version"] = profile["UnitVersion"]
            info["vendor_code"] = profile["VendorCode"]
            info["comm_if"] = profile["CommIFTypeID"]
        if fxv is not None:
            info["series"] = fxv["SubSeriesName"]
            info["inputs"] = fxv["NumOfInput"]
            info["outputs"] = fxv["NumOfOutput"]
            info["capacity"] = {"dc5v": fxv["CapacityOfDC5V"],
                                "dc24v": fxv["CapacityOfDC24V"],
                                "dc24v2": fxv["CapacityOfDC24V2"]}
        try:
            rows = con.execute(
                "select UnitType, StartIO, IOPoint, InputPoint, OutputPoint"
                " from ParameterUnit where UnitType != 0 order by ObjectID"
            ).fetchall()
        except sqlite3.Error:
            rows = []
        info["units"] = [{"type": r["UnitType"], "start_io": r["StartIO"],
                          "io_point": r["IOPoint"], "inputs": r["InputPoint"],
                          "outputs": r["OutputPoint"]} for r in rows]
        con.row_factory = None
        self._unit_config = info
        return info

    def param_groups(self):
        """参数组清单：**每个 `.w3pa` 就是一个具名参数组**。

        文件名是随机哈希（`c9c073379bdb8c62.w3pa`），看不出是什么；但**组名以
        UTF-16LE 明文写在文件内容里**，取出来就是 `AnalogInput` / `HighSpeedIO` /
        `InputAnswerTime` / `EthernetPort` / `SerialCommMELSOFT` 这类参数页名。

        注意两点：

        - 组名**不能按文件名猜**，也不能按大小猜——同一个组在不同工程里文件名
          不同、大小可能差几字节（`HighSpeedIO` 实测 122109 / 122685 / 122709 三
          种大小），只能从内容取。
        - 一个文件里可能有多条字符串（`FXCPU` + `EthernetPort` 同在一个 28913
          字节的组里），**全部返回**，不挑一个当代表——挑就会漏掉「这个组还管
          以太网」。

        返回 `[{"entry","names","size","sha256","records","items"}]`，按组名排序。
        `items` 是 `parse_param_records()` 的结果——每条记录带**节点 ID**（`0x1bbd`
        这种）和值，节点名要靠 `ParameterDB.db` 的 `NodeIDTbl` 翻译，不在这里做
        （容器层不该依赖 GX Works3 装在哪）。
        """
        out = []
        for name in self._zip.namelist():
            if not name.lower().endswith(".w3pa"):
                continue
            data = self._zip.read(name)
            names = [text for text in utf16_strings(data)
                     if not _DEVICE_LIKE_RE.match(text)]
            out.append({
                "entry": name,
                "names": names,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "records": count_param_records(data),
                "items": parse_param_records(data),
            })
        out.sort(key=lambda item: (item["names"] or ["~"], item["size"]))
        return out

    def comments(self):
        """软元件注释：`{哈希}_DC.db` 的 `DEVICE_DATA` + `COMMENT_DATA`。

        返回 `{"X0": "一元投币口", "Y0": "矿泉水指示灯", …}`。这是容器里**对教学
        最有用**的一张表——`LD SM8002` 远不如 `LD SM8002 ; RUN后1次扫描ON` 好懂。

        两个注意点：
        - `CmtNo` 是注释列号（GX 有 16 列）。同一个软元件可能有多列，**优先第 7 列**
          （GX 默认显示的那一列），否则取列号最小的。
        - `DelFlag` 非空的注释是已删除的，跳过。
        """
        if self._comments is not None:
            return self._comments

        self._comments = {}
        self.comment_unknown = set()
        entry = next((name for name in self._zip.namelist()
                      if name.endswith("_DC.db")), None)
        if entry is None:
            return self._comments

        con = self._connect(entry)
        rows = con.execute(
            "select d.DevCode, d.DevNoLow, d.BitNo, c.CmtNo, c.CmtData "
            "from DEVICE_DATA d join COMMENT_DATA c on c.DeviceSEQ = d.SEQ "
            "where c.CmtData is not null and (c.DelFlag is null or c.DelFlag = 0)"
        ).fetchall()

        best = {}
        for code, number, bit, cmt_no, text in rows:
            prefix = DEVICE_CODE_PREFIX.get(code)
            if prefix is None:
                self.comment_unknown.add(code)
                continue
            text = (text or "").strip()
            if not text:
                continue
            name = "%s%s" % (prefix, number)
            if bit:
                name += ".%d" % bit   # 位注释（`SD1400.1`）
            rank = 0 if cmt_no == 7 else 1
            if name not in best or rank < best[name][0]:
                best[name] = (rank, text)
        self._comments = {name: text for name, (_rank, text) in best.items()}
        return self._comments

    def fb_names(self, pid):
        """从 LDDB 里取 FUNCALL 的**字面名字**。

        `funcs{fun=fun{dn=#:bd=#}}` 里是 `#` 占位符，拿不到名字；但同一个块的
        平铺流**第一个 token 就是被调 FB 的名字**（实测 `…:三角函数:1:_lid/…`）。
        MIL 侧只有 `_pouid/14211346457642883974`，两边按出现顺序配对。
        """
        names = []
        try:
            blocks = self.blocks(pid)
        except ContainerError:
            return names
        for block in blocks:
            if not block.get("fb_calls"):
                continue
            stream = block.get("tokens") or []
            candidate = stream[0] if stream else None
            if candidate and not candidate.startswith(("_lid/", "_pouid/")) \
                    and not re.match(r"^-?\d+$", candidate):
                names.append(candidate)
            else:
                names.append(block["fb_calls"][0]["name"])
        return names

    @property
    def labels(self):
        if self._labels is None:
            if "LabelData.db" not in self._zip.namelist():
                raise ContainerError("容器里没有 LabelData.db")
            self._labels = Labels(self._db_source("LabelData.db"))
        return self._labels

    def has_labels(self):
        return "LabelData.db" in self._zip.namelist()


# ---------------------------------------------------------------- 展示

def _resolve_fb_calls(container, pid, result):
    """把 `_pouid/<数字>` 换成 FB 名字（仅在两侧个数一致时）。

    MIL 只给 `_pouid`，LDDB 的字面名在同一个工程的 FUNCALL 块里。两边**按出现
    顺序配对**——个数不一致就保持 `_pouid` 原样并记一条说明，不猜。
    """
    pouids = []
    for block in result["blocks"]:
        for item in block["instructions"]:
            for operand in item["operands"]:
                if operand.startswith("_pouid/") and operand not in pouids:
                    pouids.append(operand)

    if not pouids:
        return

    names = container.fb_names(pid)
    if len(names) != len(pouids):
        result["notes"] = ["FB 名字未能配对：MIL 有 %d 个 pouid，LDDB 有 %d 个名字"
                           % (len(pouids), len(names))]
        return

    mapping = dict(zip(pouids, names))
    result["fb_map"] = mapping
    for block in result["blocks"]:
        for item in block["instructions"]:
            item["operands"] = [mapping.get(o, o) for o in item["operands"]]
            if item["kind"] == "pointer":
                continue
            item["text"] = " ".join(
                [item["mnemonic"]] + [o for o in item["operands"] if o]).strip()


def describe_program(container, pid, strict=False, source="mil"):
    """把一个程序还原成指令序列。

    `source="mil"` 走 `MilDB`（指令表侧，自带 `lt` 与 MPS/ORB/ANB，是主通道）；
    `source="ld"` 走 `LDDB`（梯形图网格，给位置与结构）。
    """
    labels = container.labels if container.has_labels() else None
    result = {"program": pid, "source": source, "blocks": [], "sequence": [], "problems": []}

    if source == "mil" and container.has_mil(pid) and container.mil_blocks(pid):
        for parsed in container.mil_blocks(pid):
            instructions, problems = zip_mil(parsed, labels)
            result["problems"].extend(problems)
            result["blocks"].append({
                "kind": "mil",
                "statements": len(parsed["statements"]),
                "instructions": instructions,
                "problems": problems,
            })
        _resolve_fb_calls(container, pid, result)
        result["sequence"] = [
            item["text"]
            for block in result["blocks"]
            for item in block["instructions"]
        ]
        if strict and result["problems"]:
            raise ContainerError("对齐失败：%s" % "; ".join(result["problems"][:3]))
        return result

    if source == "mil":
        # 有的工程没生成 MIL（`MIL` 表 0 行），退回梯形图网格，并在结果里标明
        result["source"] = "ld"
        result["fallback"] = "MilDB 没有内容，退回 LDDB 梯形图网格"

    for block in container.blocks(pid):
        entry = {
            "blocktype": block["blocktype"],
            "kind": block["kind"],
            "dim": block["dim"],
            "rowsize": block["rowsize"],
            "instructions": [],
            "fb_calls": block["fb_calls"],
        }
        if block["kind"] == "end":
            entry["instructions"] = []
        elif block["kind"] == "st":
            entry["st_preview"] = (block["st"] or "")[:120]
        elif block["kind"] == "fb_call":
            instructions, problems = zip_fb_call(block, labels)
            entry["instructions"] = instructions
            entry["problems"] = problems
            result["problems"].extend(problems)
            result["sequence"].extend(item["text"] for item in instructions)
        else:
            instructions, problems = zip_block(block, labels)
            entry["instructions"] = instructions
            entry["problems"] = problems
            result["problems"].extend(problems)
            result["sequence"].extend(build_sequence(instructions, len(result["blocks"])))
        result["blocks"].append(entry)

    if strict and result["problems"]:
        raise ContainerError("对齐失败：%s" % "; ".join(result["problems"][:3]))
    return result


# ---------------------------------------------------------------- 梯级

#: 梯级起始触点：三菱的每个梯级以 `LD` 家族开头。栈指令 `MPS`/`MRD`/`MPP`
#: **只在梯级内使用**，所以按 `LD` 家族切分就能得到语义上的梯级边界。
_RUNG_START = frozenset({"LD", "LDI", "LDP", "LDF", "LDPI", "LDFI"})

#: 子程序 / 中断标号：它是**后面**那段代码的名字，所以开新梯级而不是并进
#: 上一梯级的尾巴。`FEND`/`END`/`SRET`/`IRET` 相反——它们是终结符，留在
#: 前一梯级里（`LD … OUT … SRET` 读起来才是一条完整梯级）。
_RUNG_LABEL = frozenset({"P", "I"})


def mnemonic_of(item):
    """取 `(助记符, 操作数)`，**优先用结构字段**。

    `P 0` 这种指针指令的 `text` 是 `"P0"`（标签不带空格），按文本切会得到
    助记符 `"P0"`、操作数空——结构判断就全错了。`mnemonic`/`operands` 才是
    权威来源，文本只用于展示。
    """
    mnemonic = item.get("mnemonic")
    if mnemonic:
        return mnemonic, list(item.get("operands") or [])
    parts = (item.get("text") or "").split()
    if not parts:
        return "", []
    return parts[0], parts[1:]


def split_rungs(instructions):
    """把指令表按梯级切开。

    三菱的每个梯级以 `LD`/`LDI`/`LDP`/`LDF` 开头，栈指令只在梯级内使用。
    实测全库 23 工程 702 条指令切出 **132 个梯级**，每个梯级都从 `LD` 家族
    开始、栈深度归零——这条规则站得住。

    两个细节：
    - 容器的 MIL **块边界不等于梯级边界**（实测块大小是 5/10/16 条），
      块是存储分块，梯级才是逻辑单位。
    - `P 0` / `I 2` 标号**开新梯级**（它是后面那段代码的名字），而紧跟其后的
      `LD` 不再二次切分；`FEND`/`END`/`SRET`/`IRET` 是终结符，留在前一梯级。

    返回 `[{"number","start","end","count"}]`，`start`/`end` 是**指令下标**。
    """
    if not instructions:
        return []
    rungs = []
    start = 0
    after_label = False
    for index in range(1, len(instructions)):
        op = mnemonic_of(instructions[index])[0]
        if op in _RUNG_LABEL:
            rungs.append({"number": len(rungs) + 1, "start": start,
                          "end": index, "count": index - start})
            start = index
            after_label = True
            continue
        if op in _RUNG_START:
            if after_label:
                # 标号后面紧跟的 `LD` 是同一段的开头，不再切
                after_label = False
                continue
            rungs.append({"number": len(rungs) + 1, "start": start,
                          "end": index, "count": index - start})
            start = index
    rungs.append({"number": len(rungs) + 1, "start": start,
                  "end": len(instructions), "count": len(instructions) - start})
    return rungs


def format_unit_config(project, config):
    """模块配置的可读输出。"""
    lines = []
    lines.append("模块配置 %s ｜ %s" % (
        os.path.basename(project), config.get("config_name") or "-"))
    if not config.get("model"):
        lines.append("  （容器里没有 UnitConfig.dat，或该库没有模块配置表）")
        return "\n".join(lines)
    lines.append("  CPU   %s ｜ %s ｜ %s 点（%s 入 / %s 出）｜ 单元版本 %s" % (
        config["model"], config.get("category") or "-",
        config.get("io_points") if config.get("io_points") is not None else "-",
        config.get("inputs") if config.get("inputs") is not None else "-",
        config.get("outputs") if config.get("outputs") is not None else "-",
        config.get("unit_version") or "-"))
    lines.append("  系列  %s ｜ 通信 IF %s ｜ 厂商码 %s" % (
        config.get("series") or "-", config.get("comm_if") or "-",
        config.get("vendor_code") if config.get("vendor_code") is not None else "-"))
    capacity = config.get("capacity") or {}
    if capacity:
        lines.append("  电源  DC5V %s mA ｜ DC24V %s mA ｜ DC24V(2) %s mA" % (
            capacity.get("dc5v", "-"), capacity.get("dc24v", "-"),
            capacity.get("dc24v2", "-")))
    units = config.get("units") or []
    lines.append("  单元  %d 个（`ParameterUnit` 里 `UnitType != 0` 的行）" % len(units))
    for unit in units:
        # `StartIO` 是 0xFFFF 时表示该单元没有起始 IO 地址（CPU 本体就是这样）
        start_io = "-" if unit["start_io"] in (65535, None) else unit["start_io"]
        lines.append("        type=%s ｜ 起始 IO %s ｜ %s 点（%s 入 / %s 出）" % (
            unit["type"], start_io, unit["io_point"],
            unit["inputs"], unit["outputs"]))
    if len(units) <= 1:
        lines.append("  注：只有 CPU 一个单元（无扩展模块），多模块的渲染未验证")
    return "\n".join(lines)


def report(container, pid, info, data, show_comments=True, by_rung=False):
    comments = container.comments() if show_comments else {}
    lines = []
    kinds = " ".join("%s=%d" % (k, v) for k, v in sorted(info["kinds"].items()))
    model = (container.unit_config() or {}).get("model")
    lines.append("程序 %s ｜ %s块 %d ｜ %s ｜ 来源 %s" % (
        pid, ("%s ｜ " % model) if model else "", info["blocks"], kinds,
        "MilDB 指令表" if data["source"] == "mil" else "LDDB 梯形图网格"))
    if comments:
        lines.append("注释  %d 条（`--no-comments` 关闭）" % len(comments))

    names = []
    for block in data["blocks"]:
        for item in block["instructions"]:
            for operand in item["operands"]:
                if not operand:
                    continue
                if re.match(r"^[A-Z]+[0-9]", operand) or operand in ("TRUE", "FALSE"):
                    continue
                if operand.startswith(("_lid/", "_pouid/", "P")) and operand not in names:
                    continue
                if operand not in names:
                    names.append(operand)
    if names:
        lines.append("变量  %s" % "  ".join(names))

    counter = 0

    def emit(index, item):
        # 注释只挂在**第一个**软元件操作数上：一条指令通常只有一个关键元件，
        # 全挂上去会让行尾挤成一团。
        note = ""
        if comments:
            for operand in item["operands"]:
                text = comments.get(operand)
                if text:
                    note = "  ; %s" % text
                    break
        lines.append("    %3d  %-9s %s%s" % (
            index, item["mnemonic"], " ".join(item["operands"]), note))

    if by_rung:
        # 梯级是**逻辑**单位，容器块是**存储**分块（实测块大小 5/10/16 条），
        # 按梯级重排比按块读起来更像梯形图。
        flat = [item for block in data["blocks"]
                for item in block.get("instructions") or []]
        for rung in split_rungs(flat):
            lines.append("  -- 梯级 %d ｜ %d 条" % (rung["number"], rung["count"]))
            for index in range(rung["start"], rung["end"]):
                emit(index, flat[index])
                counter += 1
        lines.append("  合计 %d 条指令 ｜ %d 个梯级" % (counter, len(split_rungs(flat))))
        if container.comment_unknown:
            lines.append("  ! 未识别的设备编码（注释可能不全）：%s" % " ".join(
                str(code) for code in sorted(container.comment_unknown)))
        return "\n".join(lines)

    for block in data["blocks"]:
        if block["kind"] == "end":
            continue
        if block["kind"] == "st":
            lines.append("  [ST 块] %s" % block.get("st_preview", ""))
            continue
        if block["kind"] == "mil":
            lines.append("  -- MIL 块 %d 条" % block["statements"])
        else:
            dim = block["dim"]
            lines.append("  -- 块 bt=%d%s" % (
                block["blocktype"],
                " 网格 %dx%d" % dim if dim else "",
            ))
        for item in block["instructions"]:
            emit(counter, item)
            counter += 1
        for call in block.get("fb_calls", []):
            lines.append("         └ FB 调用 %s" % call["name"])
        for problem in block.get("problems", []):
            lines.append("         ! %s" % problem)
    lines.append("  合计 %d 条指令" % counter)
    if container.comment_unknown:
        lines.append("  ! 未识别的设备编码（注释可能不全）：%s" % " ".join(
            str(code) for code in sorted(container.comment_unknown)))
    return "\n".join(lines)


# ---------------------------------------------------------------- 跨通道对账

#: 软元件引用（不含 `K`/`E` 常量、`P` 指针标号）
_DEVICE_REF_RE = re.compile(
    r"^(?:SM|SD|SB|SW|S|X|Y|M|L|F|V|B|W|D|R|ZR|Z|T|C|ST|LT|LC)\d+$"
)


def device_refs(sequence):
    """从指令表里抽软元件引用多重集。

    **只比软元件、不比助记符**：MIL 写 `DIV`/`MOV`，XML 写 `DEDIV`/`EMOV`
    （MIL 的操作数带显式类型，XML 把类型编进助记符），逐字比会把两条通道
    全判成不一致。软元件引用是与助记符族无关的硬证据。
    """
    counter = Counter()
    for text in sequence:
        for token in text.split()[1:]:
            if _DEVICE_REF_RE.match(token):
                counter[token] += 1
    return counter


def _xml_side(xml_path):
    """复用 `cross_validate_channels.xml_side`（避免第二份 XML 解析实现）。"""
    from pathlib import Path

    try:
        from cross_validate_channels import xml_side
    except ImportError:  # 以脚本方式运行时 scripts/ 未必在 sys.path 上
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from cross_validate_channels import xml_side
    return xml_side(Path(xml_path))


def compare_with_xml(container, xml_path):
    """容器通道 vs 官方导出 XML：逐程序比**软元件引用多重集**。

    比的是软元件，不是助记符（见 `device_refs` 的说明），所以判定口径写成
    「软元件一致」而不是「一致」——指令条数可以不同而软元件相同。

    配对用**全局按分数降序贪心**，不是按程序顺序各取最近：`起保停` 全是变量、
    一条软元件都没有，按顺序贪心会把它配给 `三角函数`（分数 0），把真正对应的
    那一对挤掉。
    """
    xml = _xml_side(xml_path)
    rows = []
    summary = Counter()

    if not xml.get("ok"):
        return rows, {"error": xml.get("error")}

    candidates = [(index, pou) for index, pou in enumerate(xml["pous"]) if pou["sequence"]]
    mine_by_program = {}
    for pid in container.programs():
        data = describe_program(container, pid)
        mine_by_program[pid] = (data, device_refs(data["sequence"]))

    scored = []
    for pid, (data, mine) in mine_by_program.items():
        for index, pou in candidates:
            theirs = device_refs(pou["sequence"])
            union = sum((mine | theirs).values())
            if union == 0:
                # 两侧都没有软元件（纯变量程序）：给一个高于 0 的分数，
                # 让它们优先互相配对，而不是被随便配给别的 POU
                score = 1.0 if not mine and not theirs else 0.0
            else:
                score = sum((mine & theirs).values()) / union
            scored.append((score, pid, index, pou, theirs))

    scored.sort(key=lambda item: (-item[0], item[1], item[2]))

    taken_programs, taken_pous = set(), set()
    for score, pid, index, pou, theirs in scored:
        if pid in taken_programs or index in taken_pous:
            continue
        data, mine = mine_by_program[pid]
        if score <= 0:
            continue
        taken_programs.add(pid)
        taken_pous.add(index)

        if mine == theirs:
            verdict = "软元件一致"
        elif score >= 0.8:
            verdict = "软元件部分一致"
        else:
            verdict = "软元件不同"
        summary[verdict] += 1

        rows.append({
            "program": pid,
            "pou": pou["name"],
            "verdict": verdict,
            "score": round(score, 3),
            "mine": len(data["sequence"]),
            "theirs": len(pou["sequence"]),
            "only_mine": sorted((mine - theirs).elements())[:8],
            "only_theirs": sorted((theirs - mine).elements())[:8],
        })

    # 没配上的程序：说清是「容器侧没有软元件」还是「XML 侧没有可比对的 POU」
    for pid, (data, mine) in mine_by_program.items():
        if pid in taken_programs:
            continue
        if not mine:
            detail = "容器侧没有软元件引用（纯变量程序），软元件口径比不了"
        elif not candidates:
            detail = "XML 侧没有可比对的 POU"
        else:
            detail = "没有分数大于 0 的候选"
        rows.append({"program": pid, "pou": None, "verdict": "比不了", "detail": detail})
        summary["比不了"] += 1

    rows.sort(key=lambda row: row["program"])
    return rows, dict(summary)


# ---------------------------------------------------------------- CLI

def _find_projects(root):
    out = []
    for directory, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".gx3"):
                out.append(os.path.join(directory, name))
    return sorted(out)


def _scan_all(root):
    """全库扫描：每个工程一行。"""
    rows = []
    for path in _find_projects(root):
        try:
            with Container(path) as container:
                meta = container.meta()
                programs = container.programs()
                total = 0
                problems = 0
                for pid in programs:
                    data = describe_program(container, pid)
                    total += len(data["sequence"])
                    problems += len(data["problems"])
        except (ContainerError, zipfile.BadZipFile, sqlite3.Error) as exc:
            rows.append({"project": os.path.basename(path), "error": str(exc)})
            continue
        rows.append({
            "project": os.path.basename(path),
            "unit": meta["unit"],
            "programs": len(programs),
            "instructions": total,
            "problems": problems,
        })
    return rows


def main(argv=None):
    parser = cli_fail.JsonAwareParser(
        description="离线读取 .gx3 容器（第三条通道，不需要 GX Works3）",
    )
    parser.add_argument("--project", help=".gx3 工程路径")
    parser.add_argument("--root", help="资料库根目录（配合 --all）")
    parser.add_argument("--all", action="store_true", help="扫描 --root 下全部 .gx3")
    parser.add_argument("--compare-xml", metavar="XML", help="与该 XML 对账（比软元件引用）")
    parser.add_argument("--list", action="store_true", help="只列程序清单")
    parser.add_argument("--unit", action="store_true",
                        help="只列模块配置（UnitConfig.dat，含 CPU 完整型号与 IO 点数）")
    parser.add_argument("--program", help="程序 id（见 --list）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--strict", action="store_true", help="对齐失败即报错退出")
    # `MIL` / `LD` 是自然写法（指令表本来就全大写），`choices` 只做精确匹配。
    parser.add_argument("--source", type=str.lower, choices=("mil", "ld"), default="mil",
                        help="mil=指令表侧（默认，自带 LD/OR/AND）；ld=梯形图网格（MIL/LD 也认）")
    parser.add_argument("--no-comments", action="store_true",
                        help="不显示软元件注释（默认显示）")
    parser.add_argument("--rungs", action="store_true",
                        help="按梯级分组显示（默认按容器块；梯级才是逻辑单位）")
    version_info.add_version_argument(parser, "gx3_container.py")
    args = parser.parse_args(argv)

    # --all：不需要单个工程，遍历资料库
    if args.all:
        root = args.root or os.environ.get("MITSUBISHI_ROOT") or "D:/PLC/GXwrok"
        if not os.path.isdir(root):
            return cli_fail.emit(args.json, 2, "目录不存在：%s" % root,
                                 {"root": root, "count": 0, "projects": []})
        rows = _scan_all(root)
        if args.json:
            # 以前这里直接 dump 一个数组。数组挂不住 `error`，失败时要么改形状、
            # 要么空白——改成对象后与 `scan_projects.py --json` 同名同形。
            print(json.dumps({"root": root, "count": len(rows), "projects": rows},
                             ensure_ascii=False, indent=2))
        else:
            print("全库 %s ｜ 工程 %d 个" % (root, len(rows)))
            for row in rows:
                if "error" in row:
                    print("  %-28s 读取失败：%s" % (row["project"], row["error"]))
                    continue
                print("  %-28s %-6s 程序 %-3d 指令 %-4d %s" % (
                    row["project"], row["unit"] or "-", row["programs"],
                    row["instructions"],
                    "" if not row["problems"] else "对齐告警 %d" % row["problems"]))
            total = sum(row.get("instructions", 0) for row in rows)
            bad = sum(row.get("problems", 0) for row in rows)
            print("  合计 指令 %d ｜ 对齐告警 %d" % (total, bad))
        return 0

    if not args.project:
        return cli_fail.emit(args.json, 2, "需要 --project，或改用 --all --root <目录>", _EMPTY)
    if not os.path.isfile(args.project):
        return cli_fail.emit(args.json, 2, "工程不存在：%s" % args.project, _EMPTY)

    before = fingerprint(args.project)
    code = 0
    try:
        code = _read_one(args)
    except ContainerError as exc:
        code = cli_fail.emit(args.json, 3, "读取失败：%s" % exc, _EMPTY)
    # **不要用 `finally: return 4`**：`finally` 里的 `return` 会把 try 里正在
    # 传播的异常整个丢掉，换成「工程文件发生变化」——一个 `KeyError` 被报成
    # 完整性问题，比不报还糟。改成「先拿到结果，再补一句变化提示」。
    if fingerprint(args.project) != before:
        if code == 0:
            print("警告：工程文件在读取期间发生变化（SHA-256/mtime 不一致）", file=sys.stderr)
            code = 4
        else:
            print("（另：工程文件在读取期间也变了，但上面的失败原因优先）", file=sys.stderr)
    return code


def _read_one(args):
    """单工程读取的正文：成功返回 0，程序名不对返回 2。"""
    with Container(args.project) as container:
        programs = container.programs()
        meta = container.meta()

        if args.compare_xml:
            rows, summary = compare_with_xml(container, args.compare_xml)
            if args.json:
                print(json.dumps({"rows": rows, "summary": summary},
                                 ensure_ascii=False, indent=2))
            else:
                print("工程 %s ｜ 对账 XML %s" % (
                    os.path.basename(args.project), os.path.basename(args.compare_xml)))
                for row in rows:
                    line = "  %s  %s" % (row["verdict"], row["program"])
                    if row.get("pou"):
                        line += " ↔ %s（容器 %d 条 / XML %d 条）" % (
                            row["pou"], row["mine"], row["theirs"])
                    if row.get("only_mine"):
                        line += "  仅容器 %s" % " ".join(row["only_mine"])
                    if row.get("only_theirs"):
                        line += "  仅 XML %s" % " ".join(row["only_theirs"])
                    print(line)
                print("  汇总 %s" % " ｜ ".join(
                    "%s %d" % (k, v) for k, v in summary.items()))
            return 0

        if args.unit:
            config = container.unit_config()
            if args.json:
                print(json.dumps({"project": os.path.basename(args.project),
                                  "meta": meta, "unit": config},
                                 ensure_ascii=False, indent=2))
            else:
                print(format_unit_config(args.project, config))
            return 0

        if args.list or not args.program:
            payload = {"project": os.path.basename(args.project),
                       "meta": meta, "programs": programs}
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                model = (container.unit_config() or {}).get("model")
                # 型号里已经含系列（`FX5U-32MR/ES` ⊃ `FX5U`），有型号就不重复打系列
                print("工程 %s ｜ CPU %s（UnitId %s）｜ 程序 %d 个" % (
                    os.path.basename(args.project),
                    model or meta["unit"] or "-",
                    meta["unit_id"] or "-", len(programs)))
                for pid, info in programs.items():
                    kinds = " ".join("%s=%d" % (k, v) for k, v in sorted(info["kinds"].items()))
                    print("  %s  块 %d ｜ %s" % (pid, info["blocks"], kinds))
            return 0

        if args.program not in programs:
            # 工程读得开、只是程序名给错了——这是**参数错（2）**，不是
            # 「读不到工程（3）」。原来退 3，调用方会去查文件权限/损坏。
            return cli_fail.emit(
                args.json, 2, "没有该程序：%s（可用：%s）" % (
                    args.program, "、".join(programs) or "无"),
                {"project": os.path.basename(args.project), "meta": meta,
                 "programs": programs, "requested": args.program})

        data = describe_program(container, args.program, strict=args.strict,
                                source=args.source)
        data["meta"] = meta
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(report(container, args.program, programs[args.program], data,
                         show_comments=not args.no_comments,
                         by_rung=args.rungs))
        return 0



if __name__ == "__main__":
    sys.exit(main())
