#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_projects.py — 按主题扫描本机三菱工程库（只读，不解析 .gx3 内容）。

用法：
  python scan_projects.py 高速计数
  python scan_projects.py --json
  python scan_projects.py --dirs
  python scan_projects.py --versions
  python scan_projects.py --root D:/some/path
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

DEFAULT_ROOT = "D:/PLC/GXwrok"
EXTS = (".gx3", ".gx2", ".gxw", ".mwp", ".usl")

THEMES = {
    "基础顺序": ("练习", "顺序", "喷泉", "投币", "运料"),
    "主控子程序FB": ("主控", "子程序", "FUN", "FB"),
    "数据运算": ("方程", "三角", "函数", "运算"),
    "高速计数": ("高速计数", "编码器", "计数"),
    "高速脉冲定位": ("高速脉冲", "定位", "DRVI", "PWM", "单轴", "双轴"),
    "通信Modbus": ("Modbus", "通信", "通讯", "SLMP", "以太网"),
    "模拟量": ("模拟量", "温度", "AD", "DA"),
}

VERSION_HINT = {"gx3": "GX Works3", "gx2": "GX Works2", "gxw": "GX Works", "mwp": "GX Developer", "usl": "库文件"}


def classify(text: str) -> list[str]:
    low = text.lower()
    return [name for name, keys in THEMES.items() if any(k.lower() in low for k in keys)] or ["未分类"]


def scan(root: Path, recursive: bool = True) -> list[dict]:
    pat = "**/*" if recursive else "*"
    out = []
    for p in root.glob(pat):
        if not p.is_file() or p.suffix.lower() not in EXTS:
            continue
        rel = p.relative_to(root).as_posix()
        out.append({
            "path": rel,
            "kind": p.suffix.lower().lstrip("."),
            "software": VERSION_HINT.get(p.suffix.lower().lstrip("."), "未知"),
            "themes": classify(rel),
        })
    return sorted(out, key=lambda x: x["path"])


def main() -> int:
    ap = cli_fail.JsonAwareParser(description="扫描三菱工程库并按主题分类（只读）")
    ap.add_argument("query", nargs="?", help="主题关键词，如 高速计数")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="资料库根目录")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dirs", action="store_true", help="按主题列目录")
    ap.add_argument("--versions", action="store_true", help="统计工程类型")
    ap.add_argument("--flat", action="store_true", help="不递归")
    version_info.add_version_argument(ap, "scan_projects.py")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.exists():
        # 这行原来是 `print(f"资料库不存在：{root}")`——**写在 stdout**。两个后果：
        # `--json` 下 stdout 里是一句中文，`json.loads` 直接抛 `JSONDecodeError`；
        # 而重定向到文件时，人话和机器可读内容混在一个流里，谁也分不开。
        # 现在人话一律走 stderr，`--json` 另给一份带 `error` 的结构。
        return cli_fail.emit(args.json, 3, f"资料库不存在：{root}",
                             {"root": str(root), "count": 0, "projects": []})

    items = scan(root, recursive=not args.flat)
    if args.query:
        q = args.query.lower()
        items = [x for x in items if q in x["path"].lower() or any(q in t.lower() for t in x["themes"])]

    if args.versions:
        result = dict(Counter(x["kind"] for x in items))
    elif args.dirs:
        by_theme: dict[str, list[str]] = {}
        for x in items:
            for t in x["themes"]:
                by_theme.setdefault(t, []).append(x["path"])
        result = by_theme
    else:
        result = {"root": str(root), "count": len(items), "projects": items}

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    # `--dirs` / `--versions` 原来在**不带 `--json`** 时也直接 dump JSON：用户没要
    # 机器格式，却拿到一坨花括号，还得自己数。两种模式各有各的排版。
    if args.versions:
        total = sum(result.values())
        print(f"资料库：{root}  工程 {total} 个")
        for kind, count in sorted(result.items(), key=lambda kv: (-kv[1], kv[0])):
            print(f"  {kind:<5} {count:>4} 个  {VERSION_HINT.get(kind, '未知')}")
    elif args.dirs:
        print(f"资料库：{root}  主题 {len(result)} 个")
        for theme in sorted(result, key=lambda t: (-len(result[t]), t)):
            print(f"  {theme}（{len(result[theme])}）")
            for rel in result[theme]:
                print(f"    {rel}")
    else:
        print(f"资料库：{root}  匹配 {result['count']} 个")
        for x in result["projects"]:
            print(f"  {x['path']}  [{', '.join(x['themes'])}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
