#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""机型能力矩阵：回答「这个型号到底有没有这项能力」，每条都带官方来源。

数据在 `references/model-matrix.json`，**那里是唯一权威副本**；本脚本只做查询、
校验和渲染。`references/model-matrix.md` 由 `--render` 生成，改它没用——门禁会
比对两边，手改就红。

为什么要有这个：型号差异（内置模拟量、SD 槽、轴数、程序容量、以太网连接数）
是最容易「凭印象答」的一类问题，而答错的代价是程序下载不进去或参数根本无效。
所以每条事实必须能指到三菱官方产品页或官方 FAQ；官方没写的写 `未列出`，
**不等于没有**——缺省不是否定证据。

用法：
    python scripts/model_matrix.py --list
    python scripts/model_matrix.py --model FX5S
    python scripts/model_matrix.py --model FX5U-32MR/ES
    python scripts/model_matrix.py --feature sd_slot
    python scripts/model_matrix.py --check          # 校验数据自洽，退出码 1 = 有问题
    python scripts/model_matrix.py --render         # 打印 Markdown（文档由此生成）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    os.pardir, "references", "model-matrix.json")

#: 表格里「官方来源没写」的写法。**不要换成「无」或「不支持」**——那是两个结论。
UNKNOWN = "未列出"


def _width(text):
    """终端显示宽度：中日韩全角算 2 列。`len()` 算的是码位，对不齐。"""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1
               for char in text)


def _pad(text, width):
    return text + " " * max(0, width - _width(text))


def load(path=None):
    with open(path or DATA, encoding="utf-8") as handle:
        return json.load(handle)


def families(data):
    """按首次出现顺序分组：`{"iQ-F": ["FX5U", ...], "iQ-R": [...]}`。"""
    out = {}
    for name, model in data["models"].items():
        out.setdefault(model["family"], []).append(name)
    return out


def resolve(model, data):
    """型号串 → 矩阵里的键。按**最长前缀**匹配，所以 `FX5UC` 不会被认成 `FX5U`。"""
    text = (model or "").strip().upper()
    if not text:
        return None
    if text in data["models"]:
        return text
    for key in sorted(data["models"], key=len, reverse=True):
        if text.startswith(key.upper()):
            return key
    return None


def max_of(model, feature):
    """第二个口径（可设上限）。没有就返回 `None`。

    为什么单独成字段（1.141.0）：`FX5U` 的程序容量**有两个都正确的数字**——
    出厂默认 64000 步、可设上限 128000 步。1.136.0 之前产品页的 128k 被当成了
    容量，差的正好是这两者。修的时候把上限塞进了 `note` 散文里，于是：

    * 渲染上它只出现在表下的条件行，扫表格看不到；
    * 判据上它没法单独核——`note` 是一句话，不是一条事实。

    现在是 `max: {value, source, note}`：**上限有自己的一份出处**，可以单独被台账
    钉住。`value` 仍是默认值（`qualifier` 说明是哪种口径）。
    """
    raw = model["facts"].get(feature)
    if not isinstance(raw, dict):
        return None
    top = raw.get("max")
    return top if isinstance(top, dict) else None


def fact(model, feature):
    """取一条事实 → `(值或 None, 来源 id, 备注)`。字符串写法用型号的默认来源。"""
    raw = model["facts"].get(feature)
    if raw is None:
        return None, None, None
    if isinstance(raw, str):
        return raw, model.get("source"), None
    return raw.get("value"), raw.get("source") or model.get("source"), raw.get("note")


def _max_phrase(top):
    """`（默认，可设上限 128000 步）` 里括号内的那截。"""
    head = top.get("qualifier") or "默认"
    return "%s，可设上限 %s" % (head, top["value"])


#: `note` 里「可设 / 上限 / 最大」**紧挨着**数字 —— 那就是第二个口径住在散文里。
#: 中间允许空格（手册写「可设 128000 步」），但**不许跨标点**：
#: `不是 X/Y 上限；X 软元件到 X2FFF` 这种「上限」后面接分号的，说的是「这不是上限」，
#: 不是「上限是 2FFF」。
_PROSE_NUMBER = re.compile(r"(?:可设|上限|最大)[^，。；、\n]{0,4}\d")


def issues_of(data):
    """数据自洽检查。返回问题列表，空列表 = 通过。"""
    problems = []
    sources = data.get("sources") or {}
    features = data.get("features") or {}
    if data.get("schema") != 1:
        problems.append("schema 必须是 1")
    if not data.get("retrieved"):
        problems.append("缺少 retrieved（取回日期）")
    for key, source in sources.items():
        # 来源必须能定位：可点的 https 页，或本机 e-Manual 的「书号 + 页号」。
        # 1.136.0 起允许后者——手册比网页硬，但它没有 URL，逼着补链接只会逼出假链接。
        if not source.get("title"):
            problems.append("来源 %s：缺 title" % key)
        if not source.get("url") and not source.get("manual"):
            problems.append("来源 %s：既没 url 也没 manual，读者没法核" % key)
    for name, model in (data.get("models") or {}).items():
        if not model.get("family"):
            problems.append("%s：缺 family" % name)
        if model.get("source") and model["source"] not in sources:
            problems.append("%s：默认来源 %s 不在 sources 里" % (name, model["source"]))
        for feature, raw in (model.get("facts") or {}).items():
            if feature not in features:
                problems.append("%s：事实 %s 没在 features 里声明" % (name, feature))
            if isinstance(raw, str):
                if not model.get("source"):
                    problems.append("%s.%s：字符串写法但没有默认来源" % (name, feature))
                continue
            value, source, note = raw.get("value"), raw.get("source"), raw.get("note")
            if source and source not in sources:
                problems.append("%s.%s：来源 %s 不在 sources 里" % (name, feature, source))
            if value is None and not note:
                # 空值必须写清「为什么空」，否则读者会当成「没有」
                problems.append("%s.%s：值为空但没写 note" % (name, feature))
            if value is None and source is None and not note:
                problems.append("%s.%s：既没值也没来源也没备注" % (name, feature))
            top = raw.get("max")
            if top is not None:
                problems.extend(_max_problems(name, feature, value, top, sources))
            elif note and _PROSE_NUMBER.search(note):
                # 形状判据：第二个数字不许住在散文里。住进去就没法单独核出处，
                # 也没法单独渲染到格子里——1.136.0 的「128K 当容量」就是这么来的。
                problems.append(
                    "%s.%s：note 里带着第二个数字（%r），请改成 `max` 字段"
                    % (name, feature, _PROSE_NUMBER.search(note).group(0)))
    return problems


def _max_problems(name, feature, value, top, sources):
    """`max` 的约束。**上限必须自带出处**——借 `value` 的等于没核。"""
    if not isinstance(top, dict):
        return ["%s.%s：max 必须是对象" % (name, feature)]
    problems = []
    if not top.get("value"):
        problems.append("%s.%s.max：缺 value" % (name, feature))
    if value is None:
        problems.append("%s.%s：值为空时不该有 max（上限依附于默认值）" % (name, feature))
    elif top.get("value") == value:
        problems.append("%s.%s.max：与 value 相同（%r），那不是第二个口径"
                        % (name, feature, value))
    if not top.get("source"):
        problems.append("%s.%s.max：必须自带 source，不许借 value 的" % (name, feature))
    elif top["source"] not in sources:
        problems.append("%s.%s.max：来源 %s 不在 sources 里"
                        % (name, feature, top["source"]))
    return problems


def render(data):
    """生成 Markdown。**输出必须稳定**——门禁拿它和文件逐字比对。"""
    lines = ["# 机型能力矩阵", "",
             "> 本文件由 `python scripts/model_matrix.py --render` 生成，**不要手改**；"
             "改 `references/model-matrix.json` 再重新渲染。",
             "> %s" % data.get("caveat", ""),
             "> 数据取回：%s ｜ 来源清单见文末。" % data.get("retrieved", "-"),
             ""]
    notes = []
    conditions = []
    for family, names in families(data).items():
        keys = [k for k in data["features"] if any(
            k in data["models"][name]["facts"] for name in names)]
        lines.append("## %s（%s）" % (family, " / ".join(names)))
        lines.append("")
        lines.append("| 项目 | %s |" % " | ".join(names))
        lines.append("| --- | %s |" % " | ".join("---" for _ in names))
        for feature in keys:
            label = data["features"][feature]
            values, row_notes = [], []
            for name in names:
                value, _source, note = fact(data["models"][name], feature)
                top = max_of(data["models"][name], feature)
                if value is None:
                    values.append((UNKNOWN, None, None))
                    if note:
                        notes.append("- `%s` / %s：%s" % (name, label, note))
                else:
                    values.append((value, note, top))
                    if note or (top and top.get("note")):
                        # 条件行 = 上限自己的条件 + 这一格的条件，别丢任何一条。
                        row_notes.append(
                            (name, "；".join(p for p in (top.get("note") if top else None,
                                                         note) if p)))
            # 有值也可能带条件（1.136.0）。原来只在 `format_model` 里印 note、
            # 表里丢掉——`FX5U` 的程序容量就会只剩一个数字，看不出「默认」、
            # 看不出「可设 128000」、更看不出固件闸。
            # 整行同一个条件时只写一次（否则五个格子重复同一句），格子里留 `※`。
            shared = len(row_notes) > 1 and len({n for _, n in row_notes}) == 1
            cells = []
            for _name, (text, note, top) in zip(names, values):
                extra = []
                if top:
                    # 第二个数字放进格子（1.141.0）：读者扫表格时才看得见，
                    # 而「去表下找条件行」这一步本来就不该有。
                    extra.append(_max_phrase(top))
                if note and not shared:
                    extra.append(note)
                if extra:
                    text = "%s（%s）" % (text, "；".join(extra))
                if note and shared:
                    text += "※"
                cells.append(text)
            lines.append("| %s | %s |" % (label, " | ".join(cells)))
            if shared:
                conditions.append("- %s（%s）：%s"
                                  % (label, " / ".join(n for n, _ in row_notes),
                                     row_notes[0][1]))
        lines.append("")
    if conditions:
        lines.append("### 带 `※` 的值：条件")
        lines.append("")
        lines.extend(conditions)
        lines.append("")
    if notes:
        lines.append("### 标「%s」的原因" % UNKNOWN)
        lines.append("")
        lines.extend(notes)
        lines.append("")
    lines.append("## 来源")
    lines.append("")
    for key, source in (data.get("sources") or {}).items():
        # 来源不一定是网页：本机 e-Manual 只有书号 + 页号，没有可点的 URL。
        # 硬塞一个假 URL 比不写更坏——点不开的链接会被当成「查过了」。
        url = source.get("url")
        if url:
            tail = " — <%s>" % url
        elif source.get("manual"):
            tail = " — 本机 e-Manual `%s` 页 `%s`" % (source["manual"],
                                                      source.get("page", "-"))
        else:
            tail = ""
        lines.append("- `%s` — %s%s" % (key, source["title"], tail))
    lines.append("")
    return "\n".join(lines)


def format_model(data, key):
    model = data["models"][key]
    source = data["sources"].get(model.get("source") or "")
    head = "%s ｜ 系列 %s" % (key, model["family"])
    if source:
        head += " ｜ 默认来源 %s（%s）" % (model["source"], source["url"])
    lines = [head]
    width = max(_width(label) for label in data["features"].values())
    for feature, label in data["features"].items():
        value, src, note = fact(model, feature)
        top = max_of(model, feature)
        if value is None and not note:
            continue
        if value is None:
            lines.append("  %s %s（%s）" % (_pad(label, width), UNKNOWN, note))
        else:
            text = "%s（%s）" % (value, _max_phrase(top)) if top else value
            if note:
                text += "（%s）" % note
            tail = "  ← %s" % src if src and src != model.get("source") else ""
            lines.append("  %s %s%s" % (_pad(label, width), text, tail))
    return "\n".join(lines)


def format_feature(data, feature):
    label = data["features"].get(feature)
    if not label:
        return None
    lines = [label]
    width = max(_width(name) for name in data["models"])
    for name, model in data["models"].items():
        value, src, note = fact(model, feature)
        top = max_of(model, feature)
        if value is None and not note:
            continue
        cell = UNKNOWN if value is None else value
        if top:
            cell += "（%s）" % _max_phrase(top)
        if note:
            cell += "（%s）" % note
        lines.append("  %s %s" % (_pad(name, width), cell))
    return "\n".join(lines)


def feature_rows(data, feature):
    """`--feature --json` 的结构版：每型号一行，值 / 出处 / 备注分开给。

    `format_feature()` 是给人看的（对齐补空格、`—` 占位、括号里塞备注）。
    机器读不了补空格，所以另给一份字段化的——**不是把文本塞进 JSON**。
    """
    rows = []
    for name, model in data["models"].items():
        value, src, note = fact(model, feature)
        top = max_of(model, feature)
        if value is None and not note:
            continue
        rows.append({"model": name, "value": value, "source": src, "note": note,
                     # 第二个口径单列一栏：机器读的是「上限是多少、出处在哪」，
                     # 不是把 `（默认，可设上限 128000 步）` 当字符串再切一遍。
                     "max": top})
    return rows


def main(argv=None):
    parser = cli_fail.JsonAwareParser(
        description="机型能力矩阵查询（数据源：references/model-matrix.json）")
    parser.add_argument("--model", help="型号或整机型号，如 FX5S / FX5U-32MR/ES")
    parser.add_argument("--feature", help="按项目查全部型号，如 sd_slot")
    parser.add_argument("--list", action="store_true", help="列出已知型号")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--render", action="store_true", help="打印 Markdown（文档由此生成）")
    parser.add_argument("--check", action="store_true", help="校验数据自洽")
    parser.add_argument("--data", help="改用别的数据文件（默认 references/model-matrix.json）")
    version_info.add_version_argument(parser, "model_matrix.py")
    args = parser.parse_args(argv)

    try:
        data = load(args.data)
    except (OSError, ValueError) as error:
        return cli_fail.emit(args.json, 2, "读不了矩阵数据：%s" % error,
                             {"models": {}, "features": [], "sources": {}})

    if args.check:
        problems = issues_of(data)
        if problems:
            code = cli_fail.emit(
                args.json, 1, "FAIL：%d 项问题" % len(problems),
                {"models": sorted(data["models"]), "features": list(data["features"]),
                 "problems": problems})
            for item in problems:
                print("  - %s" % item, file=sys.stderr)
            return code
        if args.json:
            print(json.dumps({"models": sorted(data["models"]),
                              "features": list(data["features"]),
                              "sources": len(data.get("sources") or {}),
                              "problems": []}, ensure_ascii=False, indent=2))
        else:
            print("PASS：%d 个型号 / %d 条来源，事实全部有出处"
                  % (len(data["models"]), len(data.get("sources") or {})))
        return 0

    if args.render:
        sys.stdout.write(render(data))
        return 0

    if args.list:
        # `--list` / `--feature` 原来**根本看都不看 `--json`**：给的是人话、
        # 退出码还是 0。调用方 `json.loads(stdout)` 直接崩在**成功路径**上——
        # 比失败路径空白更坏，因为退出码说「没事」。
        if args.json:
            print(json.dumps({"families": families(data),
                              "models": sorted(data["models"])},
                             ensure_ascii=False, indent=2))
        else:
            for family, names in families(data).items():
                print("%s：%s" % (family, "、".join(names)))
        return 0

    if args.feature:
        text = format_feature(data, args.feature)
        if text is None:
            return cli_fail.emit(
                args.json, 2, "没有这个项目：%s；可用：%s"
                % (args.feature, "、".join(data["features"])),
                {"feature": args.feature, "models": [], "features": list(data["features"])})
        if args.json:
            print(json.dumps({"feature": args.feature,
                              "rows": feature_rows(data, args.feature)},
                             ensure_ascii=False, indent=2))
        else:
            print(text)
        return 0

    if args.model:
        key = resolve(args.model, data)
        if key is None:
            return cli_fail.emit(
                args.json, 2, "认不出型号：%s；已知：%s"
                % (args.model, "、".join(data["models"])),
                {"model": args.model, "family": "", "facts": {}})
        if args.json:
            print(json.dumps({"model": key, "family": data["models"][key]["family"],
                              "facts": {f: {"value": fact(data["models"][key], f)[0],
                                            "source": fact(data["models"][key], f)[1],
                                            "note": fact(data["models"][key], f)[2],
                                            "max": max_of(data["models"][key], f)}
                                        for f in data["features"]
                                        if f in data["models"][key]["facts"]}},
                             ensure_ascii=False, indent=2))
        else:
            print(format_model(data, key))
        return 0

    if args.json:
        # `--json` 下打帮助文本等于把「用法」当结果交出去，退出码还是 2 而不是 0，
        # 两处都不对。给结构化的一句，帮助留给不带 `--json` 的那条路。
        return cli_fail.emit(
            True, 2, "需要 --model / --feature / --list / --check / --render 之一",
            {"models": sorted(data["models"]), "features": list(data["features"])})
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
