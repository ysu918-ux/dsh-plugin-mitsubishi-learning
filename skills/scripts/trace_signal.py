#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""上游信号溯源：给定一个位软元件，逐级回答「谁写它、写它的那条梯级用了什么」。

**只跟「谁写」这类事实，不做因果推断。** 每一条边都是一条真实指令（程序 id +
指令序号 + 原文），所以链路可以逐条核对；反过来，工具**不会**告诉你「因为 M0
所以 Y0 动作」——那是把逻辑链当成因果关系，中间还隔着扫描顺序、双线圈覆盖、
外部写入这些没在数据里的东西。

三条口径：

1. **条件集 = 该梯级的共用前缀 + 该线圈所在的 `MPS`/`MRD`/`MPP` 段**。
   一整条梯级不能都算条件：`MPS` 之后每个分支各算各的线圈，分支里的触点
   不会影响别的分支的线圈。共用前缀（第一个 `MPS` 之前）对所有分支都成立。
2. **只认「触点」角色**。比较指令（`LD> D0 K10`）也算触点——它确实读了该
   软元件。`引用` 角色（`MOV D0 D10` 这种数据操作数）**不追**：`uses` 只记
   「用了」，没记方向，拿它当条件就是把「可能写」说成「读」。
3. **数据软元件不在范围内**。`MOV`/`BMOV` 等写 `D`/`M` 的方向没有判据，
   所以 `D`/`W`/`R`/`ZR`/`Z` 直接拒绝，`M`/`L`/`B` 上会注明「数据指令的写入
   方向未判定，可能漏」。

**参数驱动的输出点单独标**：`DRVI`/`DSZR`/`PLSY` 只写轴号，脉冲从哪个 `Y` 出，
由参数「高速IO → 输出功能 → 定位 → 输出确认」决定——**指令表里没有对应写入**。
这类点标 `参数驱动` 并写明是哪根轴，**不写成「没人驱动」**：`三菱高速脉冲-单轴.gx3`
的 `Y0` 只有一条 `RST Y0 Y100`，可它是轴 1 的脉冲输出点；`三菱高速脉冲-双轴.gx3`
的 `Y2` 在程序里一个字都没提，可它是轴 3 的输出点（轴号 `K3` 进了 `DRVI`）。
把它判成「编号可能打错」，就是把一个**配置正确**的点判成错。

**覆盖边界跟着结果一起出去**：工程里有 ST 块 / FB 体没解析时，输出多一行
「覆盖边界：本工程另有 N 个 ST 块未解析——这些块里的写入看不到」。同一件事说在
两处：口径区一行，结论里那句「没有任何引用」的主语收窄成「**梯形图里**」。
`三菱高速脉冲-单轴.gx3` 有 5 个 ST 块，原来那句「工程里没有任何引用」等于把
「我没读到」写成「不存在」。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli_fail  # noqa: E402
import review_program as review  # noqa: E402
import version_info  # noqa: E402

#: 版本号只有 `version_info.py` 一份（见该文件说明），这里不写字面量。
VERSION = version_info.VERSION

#: 栈指令：分支边界。`MPS` 压栈、`MRD` 回读、`MPP` 弹栈——三者都开新分支。
_BRANCH_OPS = frozenset({"MPS", "MRD", "MPP"})

#: 外部输入：程序不写它，链到这里就是物理世界的边界。
_EXTERNAL = frozenset({"X", "DX"})

#: 系统软元件：由 CPU 改写，不是程序写的。
_SYSTEM = frozenset({"SM", "SD", "SB", "SW"})

#: 数据软元件：`MOV` 等指令的写入方向没有判据，不追。
_DATA = frozenset({"D", "W", "R", "ZR", "Z"})

#: 算「写」的角色。`驱动` = `OUT`/`SET`/`PLS`/`PLF`/`ALT`，`复位` = `RST`/`ZRST`。
_WRITE_ROLES = frozenset({"驱动", "复位"})

#: 算「读」的角色。`触点` 含位触点和比较指令的操作数。
_READ_ROLES = frozenset({"触点"})

#: `--depth` 的上限。**必须只有一处**：`main()` 拿它夹参数，`build()` 拿它决定
#: 「深度到顶」那条提示该不该说「加 `--depth` 可继续」——到了上限还说这句，
#: 用户加了也没用（`--depth 999` 一样被夹回上限），提示就成了空话。
#:
#: ## 为什么是 32，不是 8
#:
#: 原来写的是 8，而**本机 23 个工程、115 个有写入点的软元件里，最深的链正好
#: 是 8 层**（`三菱高速脉冲-双轴` 的 `M22`；分布 1:10 / 2:57 / 3:15 / 4:13 /
#: 5:7 / 6:7 / 7:5 / 8:1）。上限与实测最大值**恰好相等**，等于零余量：再深一层
#: 就撞墙，而墙上的话是「再深要改工具」。阈值贴着样本定，就是这个下场。
#:
#: 取 4 倍余量（32）。**真正的边界不是这里，是 `--max-nodes`（默认 200）**：
#: 递归深度不会超过节点数，`path` 与 `expanded` 又各自挡住了成环与重复展开，
#: 所以把 `--depth` 放到 32 不会让任何一棵树失去边界。
_MAX_DEPTH = 32

#: 「加到几层才看全」最多试几趟。每趟是一次重建（几十毫秒），8 趟封顶——
#: 试不到就直说「加到 N 还没到头」，不猜。
_DEPTH_TRIES = 8


class TraceError(ValueError):
    """目标不是位软元件、工程不存在——属于用法/输入问题，不是「没发现问题」。"""


class TraceReadError(TraceError):
    """工程存在但读不出来——**「读取失败」（退 3），不是「参数错」（退 2）**。

    原来 `collect()` 把 `ContainerError` 一律包成 `TraceError`，于是「工程坏了」
    和「你命令行写错了」都是 2。同一个坏工程：`review_program` 退 3、
    `gx3_container` 退 3、这里退 2——CI 分不清「改命令行」和「去修文件」，
    而这两件的处置完全不同。
    """


def rung_of(xref, index):
    """指令下标 → 所在梯级。找不到返回 None（不该发生，留作兜底）。"""
    for rung in xref.rungs:
        if rung["start"] <= index < rung["end"]:
            return rung
    return None


def condition_indices(xref, rung, index):
    """线圈所在的条件区间：共用前缀 + 该线圈所在分支（都截到线圈为止）。

    没有 `MPS` 的梯级整条都是条件——那是纯串联/并联，没有分支歧义。
    """
    first = None
    for i in range(rung["start"], rung["end"]):
        if xref.mnemonics[i] in _BRANCH_OPS:
            first = i
            break
    if first is None or index < first:
        return list(range(rung["start"], index))
    start = first
    for i in range(first, index):
        if xref.mnemonics[i] in _BRANCH_OPS:
            start = i
    return list(range(rung["start"], first)) + list(range(start, index))


def devices_in(xref, indices):
    """这些指令里被**当触点读**的软元件，按指令顺序去重。"""
    wanted = set(indices)
    order = {}
    for device, items in xref.uses.items():
        for item in items:
            if item["index"] in wanted and item["role"] in _READ_ROLES:
                order[device] = min(order.get(device, item["index"]), item["index"])
    return sorted(order, key=lambda d: (order[d], d))


def referenced_in(xref, indices):
    """同区间里被**引用**（方向未判定）的软元件，只用于提示，不追。"""
    wanted = set(indices)
    out = []
    for device, items in xref.uses.items():
        if any(item["index"] in wanted and item["role"] == "引用" for item in items):
            out.append(device)
    return sorted(out, key=lambda d: (review.device_number(d), d))


def collect(project):
    """读工程，建「软元件 → 写入点」与「程序 → 交叉引用」两张表。"""
    # 「路径打错」和「文件坏了」要分开：前者退 2（改命令行），后者退 3（修文件）。
    # `review_program` / `gx3_container` 一直是这么分的，这里原来一律退 2。
    if not os.path.isfile(project):
        raise TraceError("工程不存在：%s" % project)
    try:
        rows, _meta, _problems, _comments = review.review_project(project)
    except review.container_mod.ContainerError as error:
        raise TraceReadError("读不了工程：%s" % error)
    except OSError as error:
        raise TraceReadError("读不了工程：%s" % error)
    xrefs = {row["program"]: row["xref"] for row in rows}
    writers = {}
    for program, xref in xrefs.items():
        for device, items in xref.uses.items():
            for item in items:
                if item["role"] not in _WRITE_ROLES:
                    continue
                writers.setdefault(device, []).append({
                    "program": program,
                    "index": item["index"] + 1,
                    "op": item["op"],
                    "text": item["text"],
                    "role": item["role"],
                })
    for device in writers:
        writers[device].sort(key=lambda w: (w["program"], w["index"]))
    seen = set()
    for xref in xrefs.values():
        seen.update(xref.uses)
    # 参数里勾的定位输出点：这些 Y 的「写入」不在指令表里，见 `_param_note`。
    axis = review.axis_output_devices(_meta)
    # 没读到的块（ST 块 / FB 体）：**没找到 ≠ 没写**，这句话得跟着结果一起出去。
    unparsed = _meta.get("unparsed") or {}
    return xrefs, writers, seen, axis, unparsed


#: 输出确认表的三张表 → 人话。表名来自 `review.AXIS_OUTPUT_NODES` 的后缀。
_KIND_LABEL = {"Pulse": "脉冲输出", "Cw": "CW 输出", "Ccw": "CCW 输出"}


def _param_note(device, entry, short=False):
    """参数驱动的解释。**这条不是「没找到」，是「不在指令表里」**。

    `short=True` 给「条件」行内联用（`←` 后面只有一行的位置）；长版只在目标
    那一行下面展开——那句「下面若有线圈写入也不代表被程序驱动」正是目标行才
    需要的提醒，挂在某个条件后面反而看不懂。
    """
    kinds = "、".join(_KIND_LABEL.get(k, k) for k in entry.get("kinds") or []) or "输出"
    if short:
        return ("参数驱动：轴 %d 的%s点，脉冲由硬件出，指令表里没有写入"
                % (entry.get("axis", 0), kinds))
    return ("参数驱动：%s 是轴 %d 的%s点（参数「高速IO → 输出功能 → 定位 → 输出确认」"
            "里勾的）。`DRVI`/`DSZR`/`PLSY` 只写轴号，脉冲由硬件从这点出，"
            "**指令表里没有对应的写入**——下面若有线圈写入，那只是程序还动过它"
            "（比如范围 `RST`），不代表它是被程序驱动的。"
            % (device, entry.get("axis", 0), kinds))


def tag_of(prefix, writers, device):
    """短标签，给「条件」行内联用。长解释由 `why_not` 给。"""
    if prefix in _EXTERNAL:
        return "外部"
    if prefix in _SYSTEM:
        return "系统"
    if prefix in _DATA:
        return "数据"
    if device not in writers:
        return "无线圈写入"
    return None


def why_not(prefix, writers, device):
    """追不下去的原因。**没追到不等于没有**——每种情况都要说清是哪种。"""
    if prefix in _EXTERNAL:
        return "外部输入，程序不写"
    if prefix in _SYSTEM:
        return "系统软元件，CPU 改写"
    if prefix in _DATA:
        return "数据软元件，不追"
    if device not in writers:
        return "无线圈写入（数据指令写入方向未判定，可能漏）"
    return None


def _new_state():
    """一趟遍历的状态：统计与「已展开过」的记忆各自独立。

    要试「加到几层才看全」时，每一趟必须各有各的 `expanded`——共用一个的话，
    第二趟会把第一趟展开过的节点全判成「见上」，量出来的树是假的。
    """
    return {"stats": {"nodes": 0, "truncated": False, "cycles": 0, "multi": 0,
                      "cross": 0, "leaves": 0, "depth_cut": 0},
            "expanded": {}}


def _cut_devices(node, out=None):
    """被 `--depth` 截断的软元件清单（按出现顺序去重）。"""
    out = [] if out is None else out
    for write in node.get("writes") or []:
        for child in write["children"]:
            if child.get("tag") == "深度到顶" and child["device"] not in out:
                out.append(child["device"])
            if child.get("writes"):
                _cut_devices(child, out)
    return out


def trace(project, device, depth=3, max_nodes=200):
    """从 `device` 往上追，返回 `(根节点, 统计)`。"""
    device = device.strip().upper()
    prefix = review.device_prefix(device)
    if prefix is None:
        raise TraceError("认不出软元件：%s" % device)
    if prefix in _DATA:
        raise TraceError(
            "%s 是数据软元件，不在溯源范围内——`MOV`/`BMOV` 等指令的写入方向"
            "没有判据，追下去只能猜。本工具只追位软元件（线圈 + 触点）。" % device)
    xrefs, writers, referenced, axis, unparsed = collect(project)

    def build(target, level, path, state, limit):
        stats = state["stats"]
        expanded = state["expanded"]
        stats["nodes"] += 1
        node = {"device": target, "writes": [], "note": ""}
        found = writers.get(target) or []
        param = axis.get(target)
        if param:
            node["param"] = param
        if not found:
            # 「工程里根本没这个软元件」与「有这个软元件但没人用线圈写它」
            # 是两件不同的事：前者多半是编号打错，后者才需要看数据指令。
            if target not in referenced:
                # 参数驱动的输出点经常「程序里一个字都不提」——双轴工程里
                # `Y2` 就是这样：轴号 `K2` 进了 `DRVI`，脉冲从参数勾的 `Y2` 出。
                # 说成「编号可能打错」会把一个**配置正确**的点判成错。
                #
                # 还有一层：**这句话只对梯形图成立**。工程里有 ST 块没解析时，
                # 说「工程里没有任何引用」是把「我没读到」写成「不存在」——
                # 1.152.36 把主语改成「梯形图」，并让覆盖边界跟着结果一起出去。
                if param:
                    node["note"] = "程序里没有任何引用——但它不是靠指令驱动的，见下"
                elif unparsed.get("st") or unparsed.get("fb"):
                    node["note"] = ("梯形图里没有任何引用（编号可能打错，或该点只被未解析的"
                                    "块使用——见下面的覆盖边界）")
                else:
                    node["note"] = "工程里没有任何引用（编号可能打错，或该点未被使用）"
            elif param:
                node["note"] = _param_note(target, param)
            else:
                node["note"] = why_not(review.device_prefix(target), writers, target)
            return node
        if len(found) > 1:
            stats["multi"] += 1
            node["note"] = "%d 个写入点，不挑一个" % len(found)
        if len({w["program"] for w in found}) > 1:
            stats["cross"] += 1
            node["note"] = (node["note"] + "；" if node["note"] else "") + \
                "写入点跨 %d 个程序" % len({w["program"] for w in found})
        # 参数驱动的说明不塞进 `note`：那一行已经够长，改由 `format_tree` 在
        # 「目标」行下面单独展开（见 `_param_block`）。
        for write in found:
            xref = xrefs[write["program"]]
            rung = rung_of(xref, write["index"] - 1)
            entry = dict(write, conditions=[], referenced=[], children=[])
            if rung is not None:
                indices = condition_indices(xref, rung, write["index"] - 1)
                entry["conditions"] = devices_in(xref, indices)
                entry["referenced"] = referenced_in(xref, indices)
            for cond in entry["conditions"]:
                if cond == target:
                    entry["children"].append({"device": cond, "tag": "自保持",
                                              "note": "同梯级读到它自己"})
                    continue
                if cond in path:
                    stats["cycles"] += 1
                    entry["children"].append({"device": cond, "tag": "成环",
                                              "note": "已在链上，不重复展开"})
                    continue
                if cond not in writers:
                    stats["leaves"] += 1
                    param = axis.get(cond)
                    entry["children"].append({
                        "device": cond,
                        "tag": ("参数驱动" if param else
                                tag_of(review.device_prefix(cond), writers, cond) or ""),
                        "note": (_param_note(cond, param, short=True) if param else
                                 why_not(review.device_prefix(cond), writers, cond))})
                    continue
                if cond in expanded:
                    entry["children"].append({"device": cond, "tag": "见上",
                                              "note": "同一软元件已在别处展开"})
                    continue
                if level >= limit:
                    # 到了上限还说「加 --depth 可继续」是空话：`--depth 999` 一样
                    # 被夹回 `_MAX_DEPTH`，用户照做不会有任何变化。
                    stats["depth_cut"] += 1
                    entry["children"].append({
                        "device": cond, "tag": "深度到顶",
                        "note": ("加 `--depth` 可继续" if limit < _MAX_DEPTH
                                 else "已到 `--depth` 上限 %d，再深要改工具" % _MAX_DEPTH)})
                    continue
                if stats["nodes"] >= max_nodes:
                    stats["truncated"] = True
                    entry["children"].append({"device": cond, "tag": "截断",
                                              "note": "节点数到顶"})
                    continue
                expanded[cond] = True
                entry["children"].append(build(cond, level + 1, path + [target],
                                               state, limit))
            node["writes"].append(entry)
        return node

    state = _new_state()
    root = build(device, 1, [], state, depth)
    stats = state["stats"]
    # 覆盖边界跟着统计一起回：`format_tree` 与 `--json` 都从 `stats` 取，
    # 不必给两个出口各加一个参数。
    stats["unparsed"] = unparsed
    if stats["depth_cut"]:
        # 「加 `--depth` 可继续」只说了一半：加到几？**不推、不估，直接试**。
        # 每多一层重建一趟（每趟几十毫秒），试到没有截断为止——这样报出来的
        # 那个数是被跑出来的，不是算出来的。树形会随深度变（`expanded` 的去重
        # 顺序跟着变），所以任何「层数相加」的公式都会差一两层。
        stats["depth_cut_devices"] = _cut_devices(root)
        stats["depth_needed"] = None
        for trial in range(depth + 1, min(depth + 1 + _DEPTH_TRIES, _MAX_DEPTH + 1)):
            probe = _new_state()
            probe_root = build(device, 1, [], probe, trial)
            if not probe["stats"]["depth_cut"]:
                stats["depth_needed"] = trial
                stats["depth_needed_exact"] = not probe["stats"]["truncated"]
                break
    return root, stats


def _short_tag(child):
    """条件标签：能展开的标 `↓`，其余标追不下去的原因（图例里统一解释）。"""
    if child.get("writes"):
        return "↓"
    return child.get("tag") or ""


def _param_block(device, entry):
    """把参数驱动说明折成两行，挂在「目标」行下面。

    **不折的话这一行能到 200 字**：`目标 Y0 ← 参数驱动：…（参数「高速IO → 输出
    功能 → 定位 → 输出确认」里勾的）…`——读者要在一行里找「所以到底谁驱动它」。
    """
    text = _param_note(device, entry)
    out = []
    for seg in textwrap.wrap(text, 78, break_long_words=False,
                             break_on_hyphens=False):
        out.append("  " + seg)
    return out


def format_tree(root, stats, depth):
    lines = ["上游溯源 ｜ 目标 %s ｜ 深度 %d" % (root["device"], depth), ""]
    lines.append("口径：只跟「谁写这个软元件」，每条边都是一条真实指令；"
                 "条件集 = 梯级共用前缀 + 该线圈所在的 MPS/MRD/MPP 段。")
    lines.append("      只认「触点」角色（含比较指令）；数据软元件与「引用」角色不追。"
                 "**先行不等于因果**。")
    unparsed = stats.get("unparsed") or {}
    if unparsed.get("st") or unparsed.get("fb"):
        lines.append("      覆盖边界：本工程另有 %s——**这些块里的写入看不到**，"
                     "「没找到」不等于「没写」。" % review.unparsed_text(unparsed))
    lines.append("")

    marks = "①②③④⑤⑥⑦⑧⑨"

    def render_writes(node, prefix):
        total = len(node["writes"])
        for order, write in enumerate(node["writes"], 1):
            if total == 1:
                mark = " "
            else:
                mark = marks[order - 1] if total <= 9 else "#%d" % order
            lines.append(prefix + "%s %-18s 程序 %s 第 %d 条 [%s]" % (
                mark, write["text"], write["program"][:8], write["index"], write["role"]))
            conds = []
            for child in write["children"]:
                tag = _short_tag(child)
                conds.append(child["device"] + ("（%s）" % tag if tag else ""))
            lines.append(prefix + "    条件：%s"
                         % ("  ".join(conds) if conds else "（无触点，无条件）"))
            if write["referenced"]:
                lines.append(prefix + "    另有引用（方向未判定，不追）：%s"
                             % " ".join(write["referenced"]))
            expandable = [c for c in write["children"] if c.get("writes")]
            for k, child in enumerate(expandable, 1):
                last = k == len(expandable)
                lines.append(prefix + ("└ " if last else "├ ") + child["device"] + " ←"
                             + (" " + child["note"] if child.get("note") else ""))
                render_writes(child, prefix + ("  " if last else "│ "))

    if root.get("writes"):
        lines.append("目标 %s%s" % (root["device"],
                                    "  ← " + root["note"] if root.get("note") else ""))
        if root.get("param"):
            lines.extend(_param_block(root["device"], root["param"]))
        render_writes(root, "")
    else:
        lines.append("目标 %s → %s" % (root["device"], root["note"]))
        if root.get("param"):
            lines.extend(_param_block(root["device"], root["param"]))

    lines.append("")
    lines.append("图例：↓ = 还有上一级，已展开 ｜ 外部输入 = 程序不写 ｜ 系统 = CPU 改写"
                 " ｜ 数据 = 不在范围 ｜ 无线圈写入 = 只有数据指令可能写它（方向未判定）")
    lines.append("      参数驱动 = 该 Y 是参数里勾的定位输出点，脉冲由硬件出，"
                 "指令表里没有对应写入（别当成「没人驱动」）")
    lines.append("      自保持 = 同梯级读到它自己 ｜ 成环 = 已在当前链上 ｜ 见上 = 别处已展开"
                 " ｜ 深度 = 到 `--depth` 上限")
    tail = ["节点 %d" % stats["nodes"]]
    if stats["multi"]:
        tail.append("多写入点 %d 处" % stats["multi"])
    if stats["cross"]:
        tail.append("跨程序写入 %d 处" % stats["cross"])
    if stats["cycles"]:
        tail.append("成环 %d 处" % stats["cycles"])
    if stats["leaves"]:
        tail.append("追到底 %d 个" % stats["leaves"])
    if stats["truncated"]:
        tail.append("**已截断**")
    lines.append("")
    lines.append("合计 " + " ｜ ".join(tail))
    cut = stats.get("depth_cut_devices") or []
    if cut:
        # 「M15（深度到顶）」只说了「没展开」，没说「加到几」。那个数是**试出来的**
        # （见 `trace()`），所以这里可以直说；试不到就说试不到。
        shown = "、".join(cut[:6]) + (" 等 %d 支" % len(cut) if len(cut) > 6 else "")
        need = stats.get("depth_needed")
        if need:
            lines.append("深度到顶 %d 支：%s —— `--depth %d` 可看全%s"
                         % (len(cut), shown, need,
                            "" if stats.get("depth_needed_exact")
                            else "（该深度下节点数也到顶了，未必全）"))
        else:
            tried = min(depth + _DEPTH_TRIES, _MAX_DEPTH)
            lines.append("深度到顶 %d 支：%s —— 加到 `--depth %d` 仍没到头，"
                         "上限 %d" % (len(cut), shown, tried, _MAX_DEPTH))
    return "\n".join(lines)


def main(argv=None):
    parser = cli_fail.JsonAwareParser(
        description="上游信号溯源：给定位软元件，逐级查「谁写它、写它的梯级用了什么」")
    version_info.add_version_argument(parser, "trace_signal.py")
    parser.add_argument("--project", required=True, help=".gx3 工程")
    parser.add_argument("--device", required=True, help="目标位软元件（Y0 / M10 / T3）")
    parser.add_argument("--depth", type=int, default=3,
                        help="展开深度（默认 3，上限 %d）" % _MAX_DEPTH)
    parser.add_argument("--max-nodes", type=int, default=200, help="节点上限（默认 200）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    depth = max(1, min(args.depth, _MAX_DEPTH))
    # `--json` 失败时给的骨架：与成功路径同名，值为空。
    empty = {"project": os.path.basename(args.project or ""), "device": args.device,
             "depth": depth, "stats": {}, "tree": {}}
    try:
        root, stats = trace(args.project, args.device, depth, args.max_nodes)
    except TraceReadError as error:
        return cli_fail.emit(args.json, 3, "溯源中止：%s" % error, empty)
    except TraceError as error:
        return cli_fail.emit(args.json, 2, "溯源中止：%s" % error, empty)
    if args.json:
        print(json.dumps({"project": os.path.basename(args.project),
                          "device": root["device"], "depth": depth,
                          "stats": stats, "tree": root},
                         ensure_ascii=False, indent=2))
    else:
        print(format_tree(root, stats, depth))
    return 0


if __name__ == "__main__":
    sys.exit(main())
