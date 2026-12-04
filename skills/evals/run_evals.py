#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_evals.py — description 触发覆盖粗筛（不调模型、不花钱）。

默认阈值 MIN_HITS=2：单一关键词命中不算证据，可用 --min-hits 调整。
正例被判"不相关"或反例被判"相关"时退出 1。这是粗筛，不能代替模型实跑。

## 品牌冲突规则（1.126.0）

纯关键词计数有个结构性毛病：description 里那些**通用词**（工程、系列、上位机、
梯形图、定位、模拟量、温度控制）本身就是别的品牌提问里最常见的词。实测：
「欧姆龙 NJ 系列怎么建工程」得 2 分、「基恩士 KV-8000 怎么连上位机」得 2 分，
都被判成「相关」。

所以加一条**可精确实现**的硬规则，而不是调阈值：

> 出现竞品品牌标记、且**没有**三菱标记 → 直接判不相关。

这条不靠调参：它描述的是「问的不是三菱」，与关键词分数无关。阈值调不动它，
也不会因为加了新正例就失效。

## 粗筛测不了的三类（故意不放进 `triggers.json`）

1. **泛问**：「梯形图是什么」得 2 分（梯形、形图）。语义上它确实该由本 skill 回答，
   但它不是「触发」问题，是「泛问题该不该接」问题——粗筛没有这个维度。
2. **同名不同物**：「三菱电梯维保怎么做」得 2 分（三菱、菱电），因为「三菱电梯」
   的双字切分正好落在 description 的「三菱」上。
3. **主体在竞品、比的是三菱**：「三菱伺服 MR-J4 和台达伺服有什么区别」得 4 分，
   这条**应该**触发（问的是三菱），所以品牌规则不能把「有竞品词」一律否掉。

这三类由 `evals/test_package_check.py` 的 `KnownCoarseLimitTests` 钉住：**它们现在
就是会误判**，谁改进了判据，那条测试会红，逼着同步改这里的说明。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
SKILL_MD = PKG / "SKILL.md"
EVALS = HERE / "triggers.json"

MIN_HITS = 2

RE_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9]{1,}")
RE_CJK = re.compile(r"[\u4e00-\u9fff]+")
STOP = {"the", "and", "for", "with", "use", "not", "but", "of", "to", "in", "on", "a", "an"}

#: 竞品品牌 → 该品牌的识别标记（小写）。**这是唯一数据源**：
#: `CompetitorNegativeTests` 直接读它，要求每个品牌在 `triggers.json` 里至少
#: 有一条负例。往这里加品牌而不加负例，测试会红。
COMPETITOR_BRANDS = {
    "西门子": ("西门子", "s7-1200", "s7-1500", "s7-200", "s7-300", "tia portal",
             "step 7", "博途"),
    "欧姆龙": ("欧姆龙", "omron", "cp1h", "cj2m", "nj501", "nx1p"),
    "汇川": ("汇川", "inovance", "h5u", "am400"),
    "台达": ("台达", "as228", "dvp"),
    "基恩士": ("基恩士", "keyence", "kv-8000", "kv-7500"),
    "倍福": ("倍福", "beckhoff", "twincat"),
    "罗克韦尔": ("罗克韦尔", "rockwell", "micro850", "compactlogix", "controllogix"),
    "施耐德": ("施耐德", "schneider", "m241", "m258"),
}
COMPETITOR_MARKERS = tuple(m for ms in COMPETITOR_BRANDS.values() for m in ms)

#: 三菱侧标记。**只收品牌/系列/工具/专有协议**，不收通用词——收进「plc」
#: 「梯形图」「定位」就等于没这条规则（那些词竞品提问里也有）。
MITSUBISHI_MARKERS = (
    "三菱", "mitsubishi", "melsec", "fx1n", "fx2n", "fx3u", "fx5u", "fx5uc",
    "iq-r", "iq-f", "q 系列", "q系列",
    "gx works", "gxworks", "gx simulator", "gxsimulator", "gx3",
    "cc-link", "cclink", "mr-j4", "melservo", "sd10084",
)


def brand_conflict(prompt: str) -> bool:
    """问的是别的品牌、且没提三菱 → True（判不相关）。

    两个条件必须同时成立：只出现竞品词不算冲突（「三菱和西门子哪个好」是要问的），
    只出现三菱词也不算（「三菱」本来就该触发）。
    """
    low = prompt.lower()
    has_rival = any(m in low for m in COMPETITOR_MARKERS)
    has_mine = any(m in low for m in MITSUBISHI_MARKERS)
    return has_rival and not has_mine


def load_desc() -> str:
    s = SKILL_MD.read_text(encoding="utf-8")
    m = re.search(r"^description:\s*(.+)$", s, re.M)
    return m.group(1).strip() if m else ""


def keys_of(text: str) -> set[str]:
    ks: set[str] = set()
    for w in RE_LATIN.findall(text):
        w = w.lower()
        if w not in STOP and len(w) > 1:
            ks.add(w)
    for run in RE_CJK.findall(text):
        if len(run) == 1:
            ks.add(run)
        for i in range(len(run) - 1):
            ks.add(run[i:i + 2])
    return ks


def score(prompt: str, desc_keys: set[str]) -> tuple[int, list[str]]:
    hit = sorted(keys_of(prompt) & desc_keys)
    return len(hit), hit


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desc", help="覆盖 SKILL.md 里的 description，用于试验")
    ap.add_argument("--min-hits", type=int, default=MIN_HITS, help=f"触发粗筛阈值，默认 {MIN_HITS}")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.min_hits < 1:
        ap.error("--min-hits 必须是正整数")

    desc = args.desc or load_desc()
    dk = keys_of(desc)
    cases = json.loads(EVALS.read_text(encoding="utf-8"))["cases"]
    results, failed = [], 0
    for c in cases:
        s, hit = score(c["prompt"], dk)
        # 品牌冲突优先于分数：分够了也不相关（规则见模块 docstring）。
        conflict = brand_conflict(c["prompt"])
        expected_hit = s >= args.min_hits and not conflict
        ok = expected_hit == c["should_trigger"]
        if not ok:
            failed += 1
        results.append({
            "prompt": c["prompt"],
            "should_trigger": c["should_trigger"],
            "score": s,
            "brand_conflict": conflict,
            "coarse_relevant": expected_hit,
            "ok": ok,
            "hits": hit[:8],
        })

    summary = {
        "total": len(results),
        "passed": len(results) - failed,
        "failed": failed,
        "min_hits": args.min_hits,
        "description_keys": len(dk),
        "brand_conflict_cases": sum(1 for r in results if r["brand_conflict"]),
    }
    if args.json:
        print(json.dumps(
            {"description": desc, "summary": summary, "cases": results},
            ensure_ascii=False, indent=2,
        ))
    else:
        print(f"description 关键词数：{len(dk)}，阈值：{args.min_hits}")
        for r in results:
            flag = "OK " if r["ok"] else "FAIL"
            mark = " [品牌冲突]" if r["brand_conflict"] else ""
            print(f"[{flag}] 分={r['score']:<2} 期望={r['should_trigger']!s:<5} {r['prompt']}{mark}")
            if r["hits"]:
                print(f"        命中：{', '.join(r['hits'])}")
        print(f"\n汇总：{summary['passed']}/{summary['total']} 通过，失败 {summary['failed']}"
              f"（其中 {summary['brand_conflict_cases']} 条按品牌冲突判不相关）。")
        print("注意：这是关键词覆盖粗筛，不能代替模型实跑。")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
