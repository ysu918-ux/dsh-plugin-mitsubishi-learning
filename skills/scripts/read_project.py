#!/usr/bin/env python3
"""双通道融合读取：把 MCP 的 ASCII 逆向结果与官方导出的 XML 合起来，逐 POU 输出指令表。

为什么需要它——两个通道**各有盲区**，只用其中一个必然漏：

| 盲区 | 表现 | 谁能补 |
| --- | --- | --- |
| MCP 缺 FB 体 | 含 `FUNCALL` 的程序整段渲染成 `(bloque 'funcs' sin decodificar)`，一条指令都不给；FB 实例调用只给一行 `FB 名字 instancia 实例名` | XML |
| XML 缺函数正文 | `起保停` 的 `<bodyMLD />` 是空的（`rc=6401`），重建工程后重导也一样 | MCP |

所以按 POU 合并，并**逐 POU 标出来源**：看到「仅 XML」就知道那条指令没有第二方
交叉验证，看到「双通道一致」才是两边都对上的。

XML 从哪来：本脚本不自己导（导出要 32 位宿主 + `GXW3Call.dll`），用
`scripts/gxw3_export_all32.py --xml-dir <dir>` 或
`scripts/gxw3_open_probe32.py --file x.gx3 --export-xml <dir>` 先导一次。
不给 `--xml` 时按 `<工程名>.xml` 在工程同目录、`--xml-dir`、`%TEMP%/gx3xml` 依次找。

    python scripts/read_project.py --project D:/PLC/GXwrok/三菱FB.gx3 --xml-dir D:/tmp/xml
    python scripts/read_project.py --project x.gx3 --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import version_info  # noqa: E402

from cross_validate_channels import (          # noqa: E402
    _without_labels,
    align_pous,
    mcp_side,
    normalize_instruction,
    xml_side,
)
import cli_fail  # noqa: E402
import gx3_container as container_mod  # noqa: E402

#: `--json` 失败时给的骨架：与成功路径同名，值为空。
_EMPTY = {"project": "", "xml": "", "pous": [], "counts": {}}

# 来源标签。**顺序有含义**：越靠前可信度越高。
SOURCE_BOTH = "双通道一致"
SOURCE_XML = "仅 XML"
SOURCE_MCP = "仅 MCP"
SOURCE_XML_MORE = "以 XML 为准"
SOURCE_DIFF = "两侧不同"
# 只差指针标号：这不是通道能力差，是 ASCII 把 `P0` 渲染成了 POU 标题注释。
SOURCE_LABELS = "一致（MCP 缺指针标号）"

# `FBCALL` 块的引脚绑定（`EN IN:BOOL`、`输出Y OUT:REAL`）**不是梯形图指令**，
# 它们是 `FBCALL` 这一条指令的参数表。混在指令流里会让「N 条」这个数字失真——
# `三菱FB` 的 ProgPou 按行数是 14，真正的指令只有 10 条 + 4 个引脚。
_PIN_RE = re.compile(r"^\S+\s+(?:IN|OUT|INOUT)\s*:\s*\w+$")
# 三菱在 XML 里塞的分块注释（`;*;FUN BLK START`）
_COMMENT_RE = re.compile(r"^;")


def _find_xml(project: Path, explicit: str | None, xml_dir: str | None) -> Path | None:
    """按「显式指定 → 工程同目录 → --xml-dir → %TEMP%/gx3xml」的顺序找 XML。"""
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    name = project.stem + ".xml"
    candidates = [project.with_name(name)]
    if xml_dir:
        candidates.append(Path(xml_dir) / name)
    temp = os.environ.get("TEMP") or os.environ.get("TMP")
    if temp:
        candidates.append(Path(temp) / "gx3xml" / name)
    return next((path for path in candidates if path.is_file()), None)


def _classify_source(mcp_seq: list[str], xml_seq: list[str]) -> str:
    if mcp_seq and xml_seq and mcp_seq == xml_seq:
        return SOURCE_BOTH
    if not mcp_seq:
        return SOURCE_XML
    if not xml_seq:
        return SOURCE_MCP
    # 只差指针标号（`P0`/`I2`）：ASCII 把它渲染成 POU 标题注释，设了标题就看不见。
    # 这是渲染丢字，不是通道能力差，单独标出来。
    if mcp_seq == _without_labels(xml_seq):
        return SOURCE_LABELS
    if len(xml_seq) > len(mcp_seq):
        return SOURCE_XML_MORE
    return SOURCE_DIFF


def merge(mcp: dict, xml: dict) -> dict:
    """按内容对齐后逐 POU 合并。返回 `{"pous": [...], "counts": {...}}`。

    未对上的两侧也照样输出——用户要的是「这个工程写了什么」，不是「对齐率」。
    `unmatched_pous` 里有完整指令（XML 侧有正文但 MCP 认不出是哪个 POU），
    `unmatched_programs` 里通常什么都没有（MCP 整段未渲染）。
    """
    alignment = align_pous(mcp, xml)
    programs = mcp["programs_detail"]
    pous = xml["pous"]
    entries: list[dict] = []
    used_pous: set[int] = set()

    for program_index, link in sorted(alignment["pairs"].items()):
        program = programs[program_index]
        pou = pous[link["pou"]]
        used_pous.add(link["pou"])
        mcp_seq = [normalize_instruction(item) for item in program["sequence"]]
        xml_seq = [normalize_instruction(item) for item in pou["sequence"]]
        source = _classify_source(mcp_seq, xml_seq)
        # **展示用原始值，比对用归一值**。`normalize_instruction` 会把
        # `E3.141593` 截成 `E3.14159`（`%.6g` 渲染差），拿来展示就是丢精度。
        raw = list(pou["sequence"] or program["sequence"])
        # 这份指令表到底是谁的原文：XML 有正文就用 XML，否则退回 MCP。
        # **必须记下来**：`两侧不同` 那种行（MCP 行数更多）屏幕上照样打印 XML 的
        # 那一份，标签是中性的，读者没法知道手里这份是短的还是长的。
        origin = "xml" if pou["sequence"] else "mcp"
        entries.append({
            "name": pou["name"] or f"（程序 {program['id'][:8]}）",
            "type": pou["type"],
            "source": source,
            "from": origin,
            "how": link["how"],
            "instructions": raw,
            "mcp_count": len(mcp_seq),
            "xml_count": len(xml_seq),
            "mcp_complete": program["complete"],
            "mcp_undecoded": program["undecoded"],
            "mcp_id": program["id"],
            "notes": [],
        })
        # 两个通道都有内容但不一致时，**说清「更长」不等于「更对」**。
        # `以 XML 为准` 这个标签是 1.30.0 定的，依据只是「XML 行数更多」——
        # 那是个观察，不是判决。真正的理由是「XML 是官方导出、MCP 会少渲染」，
        # 所以取 XML 只保证**更全**，不保证**更准**。
        if source == SOURCE_XML_MORE:
            entries[-1]["notes"].append(
                f"XML 比 MCP 多 {len(xml_seq) - len(mcp_seq)} 行：这是「更全」，"
                f"不是「更对」——MCP 少的那几行多半是没渲染"
                f"（FB 体不展开 / 整段 `(bloque … sin decodificar)`）")
        elif source == SOURCE_DIFF:
            entries[-1]["notes"].append(
                f"MCP 比 XML 多 {len(mcp_seq) - len(xml_seq)} 行，但上面打印的"
                f"是 XML 那一份（较短）——逐条对账用 `cross_validate_channels.py "
                f"--sequence`，那里会把两边都列出来")

    # XML 有正文、MCP 侧认不出是哪个 POU 的
    for item in alignment["unmatched_pous"]:
        pou = pous[item["index"]]
        if item["index"] in used_pous or not pou["sequence"]:
            continue          # 正文是空的（如 `起保停`），没有内容可输出
        entries.append({
            "name": pou["name"] or "（无名 POU）",
            "type": pou["type"],
            "source": SOURCE_XML,
            "from": "xml",
            "how": "MCP 侧无法定名",
            "instructions": list(pou["sequence"]),
            "mcp_count": 0,
            "xml_count": len(pou["sequence"]),
            "mcp_complete": None,
            "mcp_undecoded": None,
            "mcp_id": "",
            "notes": ["MCP 侧没有可与之对应的程序（多为整段未渲染）"],
        })

    # MCP 有内容、XML 侧没有对应 POU 的
    for item in alignment["unmatched_programs"]:
        if item.get("undecoded"):
            continue          # 整段占位符，没有内容可输出
        entries.append({
            "name": f"（程序 {item['id'][:8]}）",
            "type": "",
            "source": SOURCE_MCP,
            "from": "mcp",
            "how": "XML 侧没有对应 POU",
            "instructions": list(item["sequence"]),
            "mcp_count": len(item["sequence"]),
            "xml_count": 0,
            "mcp_complete": item["complete"],
            "mcp_undecoded": False,
            "mcp_id": item["id"],
            "notes": [],
        })

    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["source"]] = counts.get(entry["source"], 0) + 1
    return {"pous": entries, "counts": counts}


def _report(project: Path, xml_path: Path, merged: dict) -> None:
    counts = merged["counts"]
    order = (SOURCE_BOTH, SOURCE_LABELS, SOURCE_XML, SOURCE_MCP,
             SOURCE_XML_MORE, SOURCE_DIFF)
    parts = " ｜ ".join(f"{name} {counts[name]}" for name in order if counts.get(name))
    print(f"工程 {project.name} ｜ POU {len(merged['pous'])} 个 ｜ {parts or '无内容'}")
    print(f"XML  {xml_path}")
    for entry in merged["pous"]:
        sequence = entry["instructions"]
        instruction_count = sum(1 for item in sequence
                                if not _PIN_RE.match(item) and not _COMMENT_RE.match(item))
        pin_count = sum(1 for item in sequence if _PIN_RE.match(item))
        kind = entry["type"] or "未知类型"
        print()
        head = (f"## {entry['name']}（{kind}）｜ {instruction_count} 条指令"
                f" ｜ {entry['source']}")
        if pin_count:
            head += f" + {pin_count} 个引脚绑定"
        print(head)
        if entry["source"] != SOURCE_BOTH:
            # **说清这份指令表是谁的原文**。`两侧不同`（MCP 行数更多）那种行，
            # 打印的仍是 XML 那一份；标签中性、行数只给数字，读者没法知道手里
            # 这份是长的还是短的。加一个「来自」比改标签诚实——历史文档里的
            # 「以 XML 为准」是当时的记录，不该回头改写。
            print(f"   指令表来自 {entry['from'].upper()}；对齐方式：{entry['how']}；"
                  f"MCP {entry['mcp_count']} 行 / XML {entry['xml_count']} 行")
        if entry["mcp_complete"] is False:
            print("   注意：MCP 侧有梯级逆向不出来，MCP 计数只是**能逆向的部分**")
        for note in entry["notes"]:
            print(f"   注意：{note}")
        index = 0
        for item in sequence:
            if _PIN_RE.match(item):
                print(f"         └ 引脚 {item}")
            elif _COMMENT_RE.match(item):
                print(f"         （{item}）")
            else:
                print(f"   {index:3d}  {item}")
                index += 1


def _why_unreadable(project: Path):
    """工程读不开就返回原因，读得开返回 None。

    判据直接问容器通道（`gx3_container.Container`），**不在这里另写一份**——
    「什么算 GX Works3 工程」只能有一处定义，两处早晚会漂。这里只用来改
    诊断话术，不改变主流程：读得开就照旧去找 XML。
    """
    try:
        with container_mod.Container(str(project)):
            return None
    except container_mod.ContainerError as error:
        return str(error)
    except OSError as error:
        return str(error)


def main() -> int:
    parser = cli_fail.JsonAwareParser(
        description="双通道融合读取：MCP 逆向 + 官方 XML，逐 POU 输出指令表并标注来源")
    parser.add_argument("--project", required=True, metavar="GX3", help="要读的 .gx3")
    parser.add_argument("--xml", metavar="FILE", help="官方导出的 XML（不给则自动找）")
    parser.add_argument("--xml-dir", metavar="DIR", help="XML 所在目录（自动找时用）")
    parser.add_argument("--timeout", type=int, default=120, help="单次 MCP 调用超时秒数")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    version_info.add_version_argument(parser, "read_project.py")
    args = parser.parse_args()

    project = Path(args.project)
    if not project.is_file():
        return cli_fail.emit(args.json, 2, f"工程不存在：{project}",
                             dict(_EMPTY, project=str(project)))
    xml_path = _find_xml(project, args.xml, args.xml_dir)
    if xml_path is None:
        # 「找不到 XML」在两种情况下含义完全不同：工程是好的、只是没导出过 XML
        # （去导一次就行）；工程本身就是垃圾（导一百次也没用）。原来一律报前者，
        # 拿一个坏 `.gx3` 试，会被指去 `--export-xml`，那是**执行不了的动作**。
        broken = _why_unreadable(project)
        if broken:
            return cli_fail.emit(
                args.json, 3,
                f"工程读不出来：{broken}\n"
                f"（也没有找到 {project.stem}.xml——但工程本身就读不开，先别管 XML）",
                dict(_EMPTY, project=str(project)))
        return cli_fail.emit(
            args.json, 3,
            f"找不到 XML：{project.stem}.xml\n"
            f"先导一次：python scripts/gxw3_open_probe32.py --file \"{project}\" "
            f"--yes --export-xml <dir>\n"
            f"（没有 GX Works3 或 32 位宿主时，这条路走不通——可先用离线容器读指令表："
            f"python scripts/gx3_container.py --project \"{project}\" --source mil。"
            f"容器给不了「逐条标来源」的双通道比对，只给指令表与 CPU 型号）",
            dict(_EMPTY, project=str(project)))

    mcp = mcp_side(project, args.timeout)
    if not mcp.get("ok"):
        return cli_fail.emit(args.json, 4, f"MCP 读取失败：{mcp.get('error')}",
                             dict(_EMPTY, project=str(project), xml=str(xml_path)))
    xml = xml_side(xml_path)
    if not xml.get("ok"):
        return cli_fail.emit(args.json, 4, f"XML 读取失败：{xml.get('error')}",
                             dict(_EMPTY, project=str(project), xml=str(xml_path)))

    merged = merge(mcp, xml)
    if args.json:
        print(json.dumps({
            "project": str(project),
            "xml": str(xml_path),
            "pous": merged["pous"],
            "counts": merged["counts"],
        }, ensure_ascii=False, indent=2))
        return 0
    _report(project, xml_path, merged)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
