#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""离线时间线：把「事件历史」和「软元件变化」按时间排在一起，列出候选原因。

**本工具不解析三菱的导出格式，也不猜列名。** 列由调用方显式指定（表头名或
1 起的列号），因为 GX Works3 / GX LogViewer 的导出列随版本和功能变化，本机
又没有任何一份真实导出样本——按印象写死列名，等于拿猜的东西当契约。

它做三件事，每件都能逐条举证：

1. **排序**：事件与软元件变化按时间合并成一条时间线；
2. **先后**：对每条事件，取 ±窗口 内的变化，分成「先行」（可能是原因）与
   「后续」（可能是结果）——**只讲先后，不讲因果**；
3. **落到程序**（可选 `--project`）：拿离线容器里已有的交叉引用，指出先行变化
   的软元件在哪个程序、第几条指令被写，以及有没有第二个程序也在写它。

它明确不做的：不从扫描周期/通信轮询推时序（数据里没有时基）、不判断报警是否
真实（只排序）、不在多个先行变化里挑一个（会列出全部并说明无法定位）。

**「落到程序」的覆盖边界**：交叉引用来自梯形图（`MilDB` 指令表），工程里的 ST 块
与 FB 体读不到。所以「本工程的梯形图里没有驱动指令」后面必须跟上「另有 N 个 ST 块
未解析」——否则「没读到」会被读成「没写」，把排查方向引到外部设备上去。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli_fail  # noqa: E402
import review_program as review  # noqa: E402
import version_info  # noqa: E402

#: 版本号只有 `version_info.py` 一份（见该文件说明），这里不写字面量。
VERSION = version_info.VERSION

#: 时钟写法：`12:34:56`、`12:34:56.789`、`2026-11-28 12:34:56.789`。
_CLOCK_RE = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})(?:[.,](\d{1,6}))?$")


class InputError(ValueError):
    """输入列对不上、文件读不了——属于用法错误，不是「没发现问题」。"""


def read_rows(path, has_header=True):
    """读 CSV → `(表头, 行列表)`。空文件直接报错，不静默返回空。"""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
    except OSError as error:
        raise InputError("读不了 %s：%s" % (path, error))
    if not rows:
        raise InputError("%s 是空文件" % path)
    header = rows[0] if has_header else []
    return header, (rows[1:] if has_header else rows)


def column_index(spec, header, what):
    """列定位：`"时间"` 走表头名，`"3"` 走 1 起的列号。找不到就报错。"""
    text = str(spec).strip()
    if text.isdigit():
        index = int(text) - 1
        if index < 0:
            raise InputError("%s 的列号必须从 1 开始：%s" % (what, spec))
        return index
    if not header:
        raise InputError("%s 用的是列名 %s，但这个文件没有表头——改用列号"
                         % (what, spec))
    if text not in header:
        raise InputError("%s 找不到列 %s；表头是：%s"
                         % (what, spec, "、".join(header)))
    return header.index(text)


def parse_time(text, unit="ms"):
    """时间 → 毫秒（float）。认时钟写法与纯数字，认不出返回 `None`。

    纯数字的单位不猜：默认毫秒，`--unit s` 可改；调用方要把这个假设打进输出。
    """
    raw = (text or "").strip().replace(",", ".")
    if not raw:
        return None
    match = _CLOCK_RE.search(raw)
    if match:
        hour, minute, second = (int(match.group(i)) for i in (1, 2, 3))
        fraction = float("0." + (match.group(4) or "0"))
        return ((hour * 60 + minute) * 60 + second + fraction) * 1000.0
    try:
        value = float(raw)
    except ValueError:
        return None
    return value * 1000.0 if unit == "s" else value


def load_events(path, time_col, code_col, message_col, unit="ms", has_header=True):
    header, rows = read_rows(path, has_header)
    t_index = column_index(time_col, header, "事件时间")
    c_index = column_index(code_col, header, "事件代码") if code_col else None
    m_index = column_index(message_col, header, "事件说明") if message_col else None
    out, skipped = [], 0
    for row in rows:
        if t_index >= len(row):
            skipped += 1
            continue
        stamp = parse_time(row[t_index], unit)
        if stamp is None:
            skipped += 1
            continue
        out.append({
            "time": stamp,
            "code": (row[c_index].strip() if c_index is not None and c_index < len(row) else ""),
            "message": (row[m_index].strip() if m_index is not None and m_index < len(row) else ""),
            "raw": row,
        })
    if not out:
        raise InputError("%s 里没有一行能解析出时间（列 %s）；检查列号或 --unit"
                         % (path, time_col))
    return out, skipped


def load_values_long(path, time_col, device_col, value_col, unit="ms", has_header=True):
    header, rows = read_rows(path, has_header)
    t_index = column_index(time_col, header, "变化时间")
    d_index = column_index(device_col, header, "软元件")
    v_index = column_index(value_col, header, "值")
    out = []
    for row in rows:
        if max(t_index, d_index, v_index) >= len(row):
            continue
        stamp = parse_time(row[t_index], unit)
        device = row[d_index].strip()
        if stamp is None or not device:
            continue
        out.append({"time": stamp, "device": device.upper(),
                    "value": row[v_index].strip()})
    return out


def load_values_wide(path, time_col, unit="ms", has_header=True):
    """宽表：第一列（或 `--time-col`）是时间，其余每列是一个软元件。

    **每个软元件的第一条样本标 `initial`**：那是日志开始时的状态，不是「变化」。
    把它当先行变化，会让每条事件都「有原因」——最典型的是窗口内所有点都显示
    「在事件前 100 ms 变化」，其实只是第一条记录。
    """
    header, rows = read_rows(path, has_header)
    t_index = column_index(time_col, header, "变化时间")
    if not header:
        raise InputError("宽表必须有表头（每列一个软元件名）")
    devices = [(i, name.strip().upper()) for i, name in enumerate(header)
               if i != t_index and name.strip()]
    out, seen = [], set()
    for row in rows:
        if t_index >= len(row):
            continue
        stamp = parse_time(row[t_index], unit)
        if stamp is None:
            continue
        for index, name in devices:
            if index < len(row) and row[index].strip():
                out.append({"time": stamp, "device": name,
                            "value": row[index].strip(),
                            "initial": name not in seen})
                seen.add(name)
    return out


def dedupe_changes(changes):
    """同一个软元件连续相同的值只留第一次，避免宽表把整段静默期灌满。"""
    last, out = {}, []
    for item in sorted(changes, key=lambda x: x["time"]):
        if last.get(item["device"]) == item["value"]:
            continue
        last[item["device"]] = item["value"]
        out.append(item)
    return out


def _flag_shared_changes(entries):
    """同一次变化同时落进相邻两个事件的窗口时，给它标 `shared`。

    固定窗口不是错，但**读者会把「A 的后续」和「B 的先行」当成两件事**——
    屏幕上它们就是两行，一行 `+80 ms`、一行 `-20 ms`，看起来像两个独立的动作。
    实测最容易出现的场景：事件密（间隔小于 2×窗口）而某个点一直在抖。
    """
    seen = {}
    for index, entry in enumerate(entries):
        for item in entry["before"] + entry["after"]:
            seen.setdefault((item["device"], item["time"]), []).append(index)
    for (device, stamp), owners in seen.items():
        if len(owners) < 2:
            continue
        for index in owners:
            for item in entries[index]["before"] + entries[index]["after"]:
                if item["device"] == device and item["time"] == stamp:
                    item["shared"] = True


def correlate(events, changes, window):
    """给每条事件配先行/后续变化。**只按时间先后，不做因果推断。**"""
    out = []
    for event in sorted(events, key=lambda x: x["time"]):
        before, after = [], []
        for change in changes:
            delta = change["time"] - event["time"]
            if -window <= delta <= 0:
                before.append(dict(change, delta=delta))
            elif 0 < delta <= window:
                after.append(dict(change, delta=delta))
        out.append({"event": event, "before": before, "after": after})
    _flag_shared_changes(out)
    return out


def load_index(project):
    """**读一次**工程，返回 `(索引, 覆盖边界)`。

    原来 `locate()` 每次调用都 `review.review_project(project)`——而 `judge()` 对
    「先行变化」里的**每一颗**软元件各调一次。6 条事件实测 **6 次完整读工程**
    （每事件 1 颗；一颗 3 颗就是 18 次），而每次读都要解 ZIP、开 SQLite、
    解析全部指令表。事件表越大越慢，且慢得毫无理由：同一份工程内容被读了 N 遍。

    改成一次读完全部软元件，之后只查字典。**口径不变**：`writes` 只收 `驱动`、
    `reads` 只收 `触点`，其余角色（`引用`）不参与——方向和 `locate()` 原来一致。

    第二个返回值是 `meta["unparsed"]`（`{"st": n, "fb": m}`，没有未解析块时是
    `{}`）。**它不是附赠信息，是结论的边界**：索引只覆盖梯形图（MilDB 指令表），
    ST 块与 FB 体里的写入根本读不到。`judge()` 说「没有驱动指令」时必须带上它，
    否则「没读到」又会被说成「没写」。
    """
    rows, meta, _problems, _comments = review.review_project(project)
    index = {}
    for row in rows:
        for device, items in row["xref"].uses.items():
            slot = index.setdefault(device, {"writes": [], "reads": []})
            for item in items:
                entry = {"program": row["program"], "index": item["index"] + 1,
                         "role": item["role"], "text": item["text"]}
                if item["role"] == "驱动":
                    slot["writes"].append(entry)
                elif item["role"] == "触点":
                    slot["reads"].append(entry)
    return index, dict(meta.get("unparsed") or {})


def locate(index, device):
    """在已读好的索引里查这个软元件。`index` 为 None（没给 `--project`）时返回 None。"""
    if index is None:
        return None
    return index.get(device) or {"writes": [], "reads": []}


def _no_writer_why(unparsed):
    """「索引里没有写入」到底是「没写」还是「没读到」——取决于覆盖边界。

    `load_index()` 只覆盖梯形图（MilDB 指令表）。工程里有 ST 块或 FB 调用块时，
    写入完全可能就在那些块里。1.152.37 之前一律说「可能是外部写入」，
    那是**拿一句真话让人相信了范围更大的结论**：读者会去查外部设备、查通信，
    而答案可能就在同一个工程的另一个块里。
    """
    blocks = review.unparsed_text(unparsed) if unparsed else ""
    if blocks:
        return "另有 %s，写入可能在那些块里，也可能来自外部" % blocks
    return "可能是外部写入"


def judge(entry, index, unparsed=None):
    """把一条事件配成「候选原因」或「无法定位」，并说清依据。

    `unparsed` 是 `load_index()` 的第二个返回值（覆盖边界）。不给就是「不知道
    有没有未解析块」——这时措辞停在「梯形图里没有」，**不越过梯形图去断言**。
    """
    before = entry["before"]
    changes = [item for item in before if not item.get("initial")]
    initials = [item for item in before if item.get("initial")]
    verdict = {"event": entry["event"], "before": before, "initial": initials,
               "after": entry["after"], "status": "", "suspects": [], "note": ""}
    if not changes:
        if initials:
            # 只有初值不算原因：那是日志开始时的状态，不是「先变了」
            verdict["status"] = "只有初值"
            verdict["note"] = ("窗口内只有 %s 的初值（日志开始时的状态），没有变化——"
                               "无法判断" % "、".join(sorted({x["device"] for x in initials})))
        else:
            verdict["status"] = "无先行变化"
            verdict["note"] = ("窗口内没有任何被记录的软元件先变化——原因不在这份数据里"
                               "（可能没记这个点，也可能在窗口之外）")
        return verdict
    devices = sorted({item["device"] for item in changes})
    verdict["suspects"] = devices
    if len(devices) == 1:
        verdict["status"] = "唯一先行变化"
        verdict["note"] = "%s 在事件前 %.0f ms 变化，是本窗口内唯一先行项" % (
            devices[0], -changes[-1]["delta"])
    else:
        verdict["status"] = "多个先行变化"
        verdict["note"] = ("%d 个软元件在窗口内先行变化，无法定位单一原因：%s"
                           % (len(devices), "、".join(devices)))
    if index is not None:
        # 主语跟着覆盖边界走：有未解析块才把话说小到「梯形图」；没有时
        # 梯形图就是全部程序，说「本工程里」才是准的（到处写「梯形图里」会让
        # 人以为这工具只管梯形图）。与 `trace_signal` 同一口径。
        where = "本工程的梯形图里" if unparsed else "本工程里"
        for device in devices:
            found = locate(index, device)
            if not found["writes"]:
                verdict["note"] += "；%s 在%s没有驱动指令（%s）" % (
                    device, where, _no_writer_why(unparsed))
            elif len({w["program"] for w in found["writes"]}) > 1:
                verdict["note"] += "；%s 被多个程序写，写入方不唯一" % device
            else:
                writer = found["writes"][0]
                verdict["note"] += "；%s 由程序 %s 第 %d 条写入" % (
                    device, writer["program"][:8], writer["index"])
    return verdict


#: 同一次变化落进两个事件窗口时的行尾标记。**要短**：它挂在一行已经有
#: 时间、软元件、值的信息后面，太长会把那一行的重点挤掉。
_SHARED_MARK = "  ※同一次变化，另见相邻事件"


def format_timeline(verdicts, unit="ms", window=0.0, unparsed=None):
    lines = ["时间线 ｜ 事件 %d 条 ｜ 窗口 ±%.0f ms ｜ 纯数字时间按%s解释"
             % (len(verdicts), window, "毫秒" if unit == "ms" else "秒")]
    for item in verdicts:
        event = item["event"]
        lines.append("")
        lines.append("  [%s] %s %s" % (_stamp(event["time"]), event["code"] or "-",
                                       event["message"] or ""))
        for change in item["initial"]:
            lines.append("    初值        %-8s = %s" % (change["device"], change["value"]))
        for change in item["before"]:
            if change.get("initial"):
                continue
            lines.append("    先行 %+7.0f ms  %-8s → %s%s" % (
                change["delta"], change["device"], change["value"],
                _SHARED_MARK if change.get("shared") else ""))
        for change in item["after"]:
            lines.append("    后续 %+7.0f ms  %-8s → %s%s" % (
                change["delta"], change["device"], change["value"],
                _SHARED_MARK if change.get("shared") else ""))
        lines.append("    → %s：%s" % (item["status"], item["note"]))
    lines.append("")
    lines.append("  说明：只按时间先后排序，不做因果推断；扫描周期与通信轮询的时基"
                 "不在数据里，别把「先行」当成「导致」。")
    if any(change.get("shared") for item in verdicts
           for change in item["before"] + item["after"]):
        # 窗口是固定的，事件密的时候同一次变化会同时算作「前一条的后续」和
        # 「后一条的先行」。**不标出来，屏幕上就是两件独立的事。**
        lines.append("  标 %s 的行：同一次变化同时落在相邻两个事件的窗口内——"
                     "它不是两个动作，别当成两条线索。" % _SHARED_MARK.strip())
    if unparsed:
        lines.append("  覆盖边界：本工程另有 %s——「没有驱动指令」只覆盖梯形图，"
                     "那些块里的写入看不到。" % review.unparsed_text(unparsed))
    return "\n".join(lines)


def _stamp(ms):
    """毫秒 → `HH:MM:SS.mmm`（超过一天就退回原始毫秒数，不编日期）。"""
    if ms < 0 or ms >= 86400000:
        return "%.0f ms" % ms
    total = int(ms)
    hour, rest = divmod(total, 3600000)
    minute, rest = divmod(rest, 60000)
    second, milli = divmod(rest, 1000)
    return "%02d:%02d:%02d.%03d" % (hour, minute, second, milli)


def main(argv=None):
    parser = cli_fail.JsonAwareParser(
        description="离线时间线：事件历史 × 软元件变化，列出候选原因（不做因果推断）")
    version_info.add_version_argument(parser, "diag_timeline.py")
    parser.add_argument("--events", help="事件历史 CSV")
    parser.add_argument("--time-col", default="1", help="事件时间列（表头名或 1 起列号）")
    parser.add_argument("--code-col", default="2", help="事件代码列")
    parser.add_argument("--message-col", default="3", help="事件说明列")
    parser.add_argument("--values", help="软元件变化 CSV")
    parser.add_argument("--wide", action="store_true",
                        help="变化表是宽表（每列一个软元件），否则按 time/device/value 长表")
    parser.add_argument("--value-time-col", default="1", help="变化表时间列")
    parser.add_argument("--device-col", default="2", help="长表的软元件列")
    parser.add_argument("--value-col", default="3", help="长表的值列")
    # `type=str.lower` 而不是只写 `choices`：`--unit MS` 是自然写法，而 `choices`
    # 只做精确匹配。单位是「人话取值」，容忍大小写；子命令/工具名那种标识符
    # 仍然精确匹配（放宽会让「哪个才是真名」变模糊）。
    parser.add_argument("--unit", type=str.lower, choices=("ms", "s"), default="ms",
                        help="纯数字时间的单位（默认毫秒，MS/S 也认）")
    parser.add_argument("--window", type=float, default=500.0,
                        help="前后窗口（毫秒，默认 500）")
    parser.add_argument("--project", help=".gx3 工程：把先行变化的写入方落到程序")
    parser.add_argument("--no-header", action="store_true", help="文件没有表头，全用列号")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--limit", type=int, default=0, help="只输出前 N 条事件")
    args = parser.parse_args(argv)

    if not args.events:
        # 与 `manual_index` / `model_matrix` 同一处理（1.131.0）：`--json` 时
        # **不许把 usage 打到 stdout**——那是 JSON 通道，`json.loads(usage)` 抛的
        # 异常和「程序崩了」分不出来，调用方分不出「参数错」还是「环境缺东西」。
        # 帮助留给不带 `--json` 的那条路，而且走 stderr：它是一次失败的输出，
        # 不是用户主动要的 `--help`。
        if args.json:
            return cli_fail.emit(
                True, 2, "缺少 --events：需要事件表文件（CSV/TSV）",
                {"window_ms": args.window, "unit": args.unit,
                 "skipped_event_rows": 0, "events": []})
        parser.print_help(sys.stderr)
        return 2

    try:
        events, skipped = load_events(args.events, args.time_col, args.code_col,
                                      args.message_col, args.unit,
                                      has_header=not args.no_header)
        changes = []
        if args.values:
            if args.wide:
                changes = load_values_wide(args.values, args.value_time_col,
                                           args.unit, has_header=not args.no_header)
            else:
                changes = load_values_long(args.values, args.value_time_col,
                                           args.device_col, args.value_col, args.unit,
                                           has_header=not args.no_header)
            changes = dedupe_changes(changes)
    except InputError as error:
        return cli_fail.emit(args.json, 2, "输入有问题：%s" % error,
                             {"window_ms": args.window, "unit": args.unit,
                              "skipped_event_rows": 0, "events": []})

    if args.limit:
        events = sorted(events, key=lambda x: x["time"])[:args.limit]

    # **`--project` 读不出来不能静默**。原来 `locate()` 把 `ContainerError` 吞成
    # `None`，而 `judge()` 只在「有先行变化」那条分支里才提一句「工程读不出来」
    # ——没有先行变化时（最常见的「窗口内什么都没变」）整份输出一个字都不提工程，
    # 还退 0。用户以为工程参与判断了，其实那次 `--project` 等于没给。
    # 现在：读一次、失败就明说，并退 3（读取失败）——跟 `review_program` /
    # `gx3_container` 同一个码；「文件根本不存在」仍是 2（参数错）。
    index, unparsed, project_error, project_code = None, {}, None, 0
    if args.project:
        if not os.path.isfile(args.project):
            project_error, project_code = "工程不存在：%s" % args.project, 2
        else:
            try:
                index, unparsed = load_index(args.project)
            except review.container_mod.ContainerError as error:
                project_error, project_code = "工程读不出来：%s" % error, 3
            except OSError as error:
                project_error, project_code = "工程读不出来：%s" % error, 3
    if project_error:
        print("%s（时间线照常给出，「落到程序」这一步没做）" % project_error,
              file=sys.stderr)
    elif unparsed and args.json:
        # 只在 `--json` 时走 stderr：人读的那条路，正文末尾已经有一行「覆盖边界」，
        # 两处都写就成了同一句话说两遍。
        print("注意：本工程另有 %s，其中的写入看不到——「没有驱动指令」只覆盖梯形图。"
              % review.unparsed_text(unparsed), file=sys.stderr)

    verdicts = [judge(item, index, unparsed) for item in
                correlate(events, changes, args.window)]

    if args.json:
        payload = {"window_ms": args.window, "unit": args.unit,
                   "skipped_event_rows": skipped,
                   "events": verdicts}
        if unparsed:
            # 与 `review_program --json` 同一个键名：**覆盖边界只有一个说法**。
            payload["unparsed"] = unparsed
        if project_error:
            # `project_error` 是本脚本原有的字段名，保留；再补一个全库统一的
            # `error`，这样「读工程失败」在哪个脚本里都是同一个键。
            payload["project_error"] = project_error
            payload["error"] = project_error
            payload["exit_code"] = project_code
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if skipped:
            print("注意：有 %d 行事件没解析出时间，已跳过" % skipped, file=sys.stderr)
        print(format_timeline(verdicts, args.unit, args.window, unparsed))
    return project_code


if __name__ == "__main__":
    sys.exit(main())
