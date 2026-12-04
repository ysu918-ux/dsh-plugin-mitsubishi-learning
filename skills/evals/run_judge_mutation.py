#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""判据变异：把**判据自己**改坏，看它报不报。

## 和 `tests/run_mutation.py` 的分工

| 文件 | 变异对象 | 证明的是 |
|---|---|---|
| `tests/run_mutation.py` | **真实梯形图指令**（注入一条缺陷） | 审查判据在真工程上有效 |
| 本文件 | **判据的源码**（把守卫删掉），或**文档**（改回缺陷形状） | 判据在「代码 / 内容坏了」时真会红 |

两个都不做，就只剩「我手工跑过一次，绿的」这句话——**不可复现的验收**。

## 为什么每个用例要复制整包

在源码目录上做变异，中途被打断（Ctrl-C、超时、机器重启）就留下一个**改坏的
包**，而下一个跑回归的人会以为那是基线。所以：`shutil.copytree` 到临时目录，
在副本上改，跑完删掉。源码目录全程只读。

代价是每次多几百毫秒的复制，换来的是「任何时刻源码目录都是好的」。

## 第二类变异：把**文档**改回缺陷形状

上面那张表里「把守卫删掉」这一手，对**行为类**判据成立，对**内容类**判据不成立：
「参考页在不在 `SKILL.md` 里被点名」「两个文档有没有逐字重复的段落」这类判据，
数据全对时把比较那行删掉，它当然还是绿的——**「删掉一个检查」这种变异永远抓不住**，
它测的是「删了会不会红」，不是「判据咬不咬得住」。

所以这两条改成**把文档改回它上线前的样子**：从 `SKILL.md` 改掉那个入口的文件名、
把收敛掉的那张表放回第二个文件。这正是当初的缺陷形状，判据必须红。

## 为什么每条变异都配一条对照

`test_id` 在**未变异**的副本上必须先跑绿，再在变异副本上跑红。只跑变异那一步
的话，一个**永远红的判据**（比如 import 就崩）也会被当成「抓住了」。

还有第三种坏法：**变异本身无效**（改了个注释、改了个没被执行的分支），于是
判据绿着——如果这时脚本把「绿」当成通过，那它就在自我欺骗。所以有
`--self-test`：故意注入一条**不影响行为**的变异，**必须被判为「没咬住」**。
自检红了，说明这个脚本的「失败」分支是活的。

用法：
    python evals/run_judge_mutation.py
    python evals/run_judge_mutation.py --verbose

退出码：`0` 全部抓住；`1` 有变异没被抓住（或对照就没绿）；`2` 环境不成立
（源码目录读不到、临时目录建不出来）。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIP = {"__pycache__", ".pytest_cache", ".git"}


def _ignore(directory, names):
    return [n for n in names if n in SKIP or n.endswith((".pyc", ".pyo"))]


#: 每条：名字 / 目标文件 / 原文 / 改成 / 该红的用例。
#:
#: **原文必须唯一命中**——命不中说明源码改过了，这条变异已经不在测它以为在测
#: 的东西，直接判错，不许「跳过算过」。
CASES = (
    (
        "print_help 守卫被删",
        "scripts/diag_timeline.py",
        '    if not args.events:\n'
        '        # 与 `manual_index` / `model_matrix` 同一处理（1.131.0）：`--json` 时\n'
        '        # **不许把 usage 打到 stdout**——那是 JSON 通道，`json.loads(usage)` 抛的\n'
        '        # 异常和「程序崩了」分不出来，调用方分不出「参数错」还是「环境缺东西」。\n'
        '        # 帮助留给不带 `--json` 的那条路，而且走 stderr：它是一次失败的输出，\n'
        '        # 不是用户主动要的 `--help`。\n'
        '        if args.json:\n'
        '            return cli_fail.emit(\n'
        '                True, 2, "缺少 --events：需要事件表文件（CSV/TSV）",\n'
        '                {"window_ms": args.window, "unit": args.unit,\n'
        '                 "skipped_event_rows": 0, "events": []})\n',
        '    if not args.events:\n',
        "test_cli_protocol.PrintHelpIsJsonAwareTests",
    ),
    (
        "无 --project 的出口退回裸 stderr",
        "scripts/review_program.py",
        '    if not args.project:\n'
        '        # 这一支 1.103.1 漏掉了：那次把 `return 3` / `return 4` 全改成走\n'
        '        # `_emit_failure`，而这里是 `return 2`，就隔了两行，没被一起改。\n'
        '        # 于是 `--json` 单给（不给 `--project`）时 stdout 是 0 字节。\n'
        '        return _emit_failure(args, 2, "需要 --project，或改用 --all --root <目录>")\n',
        '    if not args.project:\n'
        '        print("需要 --project，或改用 --all --root <目录>", file=sys.stderr)\n'
        '        return 2\n',
        "test_cli_protocol.JsonOnlyInvocationTests",
    ),
    (
        "参数校验出口退回裸 stderr",
        "scripts/manual_index.py",
        '                return _fail(args.json,\n'
        '                             "认不出软元件：%s——写成 `M500` / `D200` / `ST15`，"\n'
        '                             "或只给族 `M`；不给值则整表并排。" % query,\n'
        '                             EXIT_USAGE)\n',
        '                print("认不出软元件：%s——写成 `M500` / `D200` / `ST15`，"\n'
        '                      "或只给族 `M`；不给值则整表并排。" % query, file=sys.stderr)\n'
        '                return EXIT_USAGE\n',
        "test_cli_protocol.JsonUsageErrorTests",
    ),
    (
        "形状判据（新增一处裸 stderr 出口）",
        "scripts/scan_projects.py",
        "    args = ap.parse_args()\n",
        "    args = ap.parse_args()\n"
        "    if not args.root:\n"
        '        print("缺 --root", file=sys.stderr)\n'
        "        return 2\n",
        "test_cli_protocol.NoBareStderrExitTests",
    ),
    (
        "进度提示改回 stdout",
        "scripts/review_program.py",
        '    print(message, file=sys.stderr if getattr(args, "json", False) else sys.stdout)\n',
        "    print(message)\n",
        "test_cli_protocol.JsonWithSideEffectsTests",
    ),
    (
        "成功路径混一行人话",
        "scripts/scan_projects.py",
        "    args = ap.parse_args()\n",
        '    args = ap.parse_args()\n    print("扫描中…")\n',
        "test_cli_protocol.SuccessPathJsonTests",
    ),
    (
        "渲染器丢掉有值的条件",
        "scripts/model_matrix.py",
        '                extra = []\n'
        '                if top:\n'
        '                    # 第二个数字放进格子（1.141.0）：读者扫表格时才看得见，\n'
        '                    # 而「去表下找条件行」这一步本来就不该有。\n'
        '                    extra.append(_max_phrase(top))\n'
        '                if note and not shared:\n'
        '                    extra.append(note)\n'
        '                if extra:\n'
        '                    text = "%s（%s）" % (text, "；".join(extra))\n'
        '                if note and shared:\n'
        '                    text += "※"\n',
        '                if note:\n'
        '                    text += "※"\n',
        "test_review.ModelMatrixTests.test_note_on_a_known_value_is_rendered",
    ),
    (
        "证据台账不归一空白",
        "evals/test_claims.py",
        '    return re.sub(r"\\s+", "", text or "")',
        '    return text or ""',
        "test_claims.ClaimLedgerAgainstManualTests.test_every_needle_is_in_its_page",
    ),
    (
        "探针成功摘要不打印",
        "scripts/package_check.py",
        '        if probe_notes:\n'
        '            # 「跑了并且全对」必须说出来。不说的话，这一行 PASS 和「探针压根没跑」\n'
        '            # 长得一模一样，唯一的区别在耗时上——而耗时不会留在输出里。\n'
        '            print("MCP：探针实测与常量一致 —— " + " / ".join(probe_notes))\n',
        '        if False:\n'
        '            print("MCP：探针实测与常量一致 —— " + " / ".join(probe_notes))\n',
        "test_package_check.PackageCheckTests"
        ".test_probe_success_is_announced_with_counts",
    ),
    (
        "散文里的第二个数字不再判红",
        "scripts/model_matrix.py",
        '            elif note and _PROSE_NUMBER.search(note):\n',
        '            elif False and _PROSE_NUMBER.search(note):\n',
        "test_review.ModelMatrixTests.test_second_number_hiding_in_note_is_rejected",
    ),
    (
        "轴输出确认恒判「已分配」",
        "scripts/review_program.py",
        '            out[axis] = {"assigned": bool(devices), "devices": devices}',
        '            out[axis] = {"assigned": True, "devices": devices}',
        "test_review.ReviewProgramTests.test_axis_config_reads_output_check",
    ),
    (
        "端口表取不到（表格改了名）",
        "evals/test_claims.py",
        '        return text[start:end]',
        '        return ""',
        "test_claims.ClaimLedgerShapeTests"
        ".test_every_port_in_the_table_has_a_decision",
    ),
    (
        "文档命令的选项清单扫不到",
        "evals/test_package_check.py",
        '        flags = set(re.findall(r"""add_argument\\(\\s*["\'](--?[\\w-]+)""", source))',
        '        flags = set()',
        "test_package_check.DocCommandTests"
        ".test_every_documented_command_uses_a_real_script_and_flags",
    ),
    (
        "文档书号不做规范化再查",
        "evals/test_manual_index.py",
        '                book = books.get(self.mi._manual_id(manual))',
        '                book = books.get(manual)',
        "test_manual_index.DocManualQueryTests"
        ".test_documented_books_and_pages_exist",
    ),
    (
        "书号只认 <manual> 不认展示键",
        "evals/test_manual_index.py",
        '            known.add(self.mi._manual_id(book.key))',
        '            pass',
        "test_manual_index.BookCitationTests"
        ".test_every_backticked_book_number_opens",
    ),
    (
        "语法警告不再判红",
        "scripts/package_check.py",
        '        for item in caught:\n'
        '            if issubclass(item.category, SyntaxWarning):',
        '        for item in []:\n'
        '            if issubclass(item.category, SyntaxWarning):',
        "test_package_check.PackageCheckTests.test_syntax_warning_reports_c9",
    ),
    (
        "错误码表比错了字段",
        "evals/test_manual_index.py",
        '        by_code = {row["code"]: row["name"] for row in book.error_codes()}',
        '        by_code = {row["code"]: row["cause"] for row in book.error_codes()}',
        "test_manual_index.ErrorTableTests.test_every_name_matches_the_manual",
    ),
    (
        "清单统计漏掉 SD",
        "evals/test_manual_index.py",
        '            rows = [r for r in book.devices() if r["code"].startswith(("SM", "SD"))]',
        '            rows = [r for r in book.devices() if r["code"].startswith(("SM",))]',
        "test_manual_index.SpecialDeviceStatsTests.test_headline_counts_match",
    ),
    (
        "只差一词的判据退化成全收",
        "evals/test_manual_index.py",
        '                    if self.mi._single_substitution(name_a, name_b) == ("出错", "错误"):',
        '                    if True:',
        "test_manual_index.SpecialDeviceStatsTests.test_variant_counts_match",
    ),
    (
        "单节上限不再扫参考页",
        "evals/_support.py",
        '    docs += sorted((root / "references").glob("*.md"))',
        '    docs += []',
        "test_package_check.SectionLimitClaimTests"
        ".test_documented_section_limit_matches_the_constant",
    ),
    (
        "入口表里的参考页路径打错",
        "SKILL.md",
        "references/error-codes.md",
        "references/error-code.md",
        "test_package_check.ReferenceReachabilityTests"
        ".test_every_reference_page_is_named_in_skill_md",
    ),
    (
        "收敛掉的表格抄回第二个文件",
        "references/special-devices.md",
        "**那张三行表只放在一处**：`interrupt-pointers.md` 第三节（那里连着「这张表只对 FX5 成立」\n"
        "和 `DI`/`EI` 的边界）。这里不重复抄——同一张表抄两份，改一处忘一处就变成两个说法。\n",
        "| 位 | 管哪些指针 | 位数 |\n"
        "| --- | --- | --- |\n"
        "| `SM8050`～`SM8055` | `I0`～`I5` | 6 位 / 6 个指针 |\n"
        "| `SM8059` | `I16`～`I23` | **1 位 / 8 个指针** |\n"
        "| `SM8056`～`SM8058` | `I28`～`I30` | 3 位 / 3 个指针 |\n",
        "test_package_check.DuplicateParagraphTests"
        ".test_no_paragraph_is_duplicated_across_docs",
    ),
    (
        "32 位宿主的 sys.path 又排到 import 之后",
        "scripts/gxw3_open_probe32.py",
        'sys.path.insert(0, str(Path(__file__).resolve().parent))\n'
        '\n'
        'import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）\n'
        'import version_info  # noqa: E402\n',
        'import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）\n'
        'import version_info  # noqa: E402\n'
        'sys.path.insert(0, str(Path(__file__).resolve().parent))\n',
        # 用静态那条：运行时那条要 32 位解释器，而 `copytree` 的副本里没有它，
        # 会 skip——skip 不是红，变异就抓不住。
        "test_package_check.Py32HostTests.test_sys_path_insert_precedes_sibling_imports",
    ),
    (
        "分节标题上的编号范围写错",
        "references/pitfalls.md",
        # 带换行才唯一：目录里也有一模一样的 `（031–063）`。
        "表解析（031–063）\n",
        "表解析（031–062）\n",
        "test_package_check.PitfallGroupTests"
        ".test_group_ranges_match_their_items",
    ),
    (
        "条目编号断了（100 改成 099）",
        "references/pitfalls.md",
        "\n100. **按文件名或文件大小猜",
        "\n099. **按文件名或文件大小猜",
        "test_package_check.PitfallGroupTests.test_item_numbers_are_contiguous",
    ),
    (
        "文档里删掉一个开关名",
        "scripts/README.md",
        # 这个开关只在 README 出现一次——删掉它，判据就该报「脚本里有、文档里没有」。
        "`--no-header`",
        "`(无表头时)`",
        "test_package_check.UndocumentedFlagTests"
        ".test_every_flag_appears_in_some_doc",
    ),
    (
        "导语里的编号上界过期",
        "references/pitfalls.md",
        "节内编号连续（001–337）",
        "节内编号连续（001–334）",
        "test_package_check.PitfallGroupTests"
        ".test_every_stated_range_ends_at_the_last_item",
    ),
    (
        "文档里少写一个 choices 取值",
        "scripts/README.md",
        # `random` 在**活文档**里只出现这一次（CHANGELOG 与 evidence-undated 不算活文档）。
        # 删掉它，`--sim-method` 这个名字仍在，只有取值缺一个——正是 1.152.2 漏掉的那类。
        "三个取值：random（只走①）/ run（只走②）/ both",
        "三个取值：run（只走②）/ both",
        "test_package_check.UndocumentedFlagTests"
        ".test_every_choice_value_appears_in_some_doc",
    ),
    (
        "分卷标题上的节数写错",
        "references/evidence-2026-11-27.md",
        "（45 节）",
        "（44 节）",
        "test_package_check.EvidenceNumberingTests"
        ".test_volume_heading_count_matches_sections",
    ),
    (
        "两卷用了同一个节号",
        "references/evidence-2026-11-26.md",
        "## 三、否定结论",
        "## 二、否定结论",
        "test_package_check.EvidenceNumberingTests"
        ".test_section_numbers_are_unique_and_contiguous",
    ),
    (
        "推翻表指向一个不存在的节",
        "references/evidence-ledger.md",
        "同卷 **§十七**",
        "同卷 **§九十九**",
        "test_package_check.EvidenceNumberingTests"
        ".test_every_cited_section_exists",
    ),
    (
        "正文里引用了不存在的节号",
        "references/open-interface-catalog.md",
        "`evidence-ledger.md` §十七",
        "`evidence-ledger.md` §一百三十一",
        "test_package_check.EvidenceNumberingTests"
        ".test_every_section_pointer_resolves",
    ),
    (
        "验证层阶梯少一层",
        "references/ai-agent-governance.md",
        "\n8. 真机行为",
        "\n",
        "test_package_check.VerificationLayerTests"
        ".test_ladder_is_defined_once_with_eight_layers",
    ),
    (
        "引用了一个不存在的层号",
        "references/ai-agent-governance.md",
        "第 8 层（真机）没做",
        "第 9 层（真机）没做",
        "test_package_check.VerificationLayerTests"
        ".test_no_doc_references_a_layer_outside_the_ladder",
    ),
    (
        "把已证伪的全称判断写回文档",
        "references/communication.md",
        "**只是没有 MX Component 这两本**——不是「全中文」。",
        "（97 本全是中文版）。",
        "test_package_check.FalseClaimTests"
        ".test_no_doc_repeats_a_disproved_universal_claim",
    ),
    (
        "把已被推翻的中断表数量写回正文",
        "references/pitfalls.md",
        "全库 97 本手册里只有 **8 本**印了中断指针表",
        "全库 97 本手册里只有 6 本印了中断指针表",
        "test_package_check.FalseClaimTests"
        ".test_no_doc_repeats_a_disproved_universal_claim",
    ),
    (
        "审查判据条数写成 25",
        "references/error-codes.md",
        "本技能的 26 条",
        "本技能的 25 条",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "CLI 数写成中文「十六」",
        "SKILL.md",
        "17 个 CLI 都挂",
        "十六个 CLI 都挂",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "速查表某行丢了页号",
        "references/special-devices.md",
        "| `SD8063` | 串行通信出错代码（通道1） | `R` | `text/2C014` |  |",
        "| `SD8063` | 串行通信出错代码（通道1） | `R` |  |",
        "test_claims.ClaimLedgerShapeTests"
        ".test_quick_reference_rows_all_carry_a_page",
    ),
    (
        "文档里删掉台账守护的编号",
        "references/special-devices.md",
        "`SM8031`",
        "`SM8099`",
        "test_claims.ClaimLedgerShapeTests"
        ".test_every_claim_still_appears_in_its_doc",
    ),
    (
        "判据编号在 README 里没写",
        "scripts/README.md",
        # 不能写成 `R05x`——那里面**还含 `R05`**，判据照样绿。
        # 第一版就是这么写的，跑出来「没咬住」，是变异自己坏了，不是判据。
        "`R05` `OUT`/`SET` 混用",
        "`Rxx` `OUT`/`SET` 混用",
        "test_package_check.ReviewRuleCoverageTests"
        ".test_every_rule_id_is_named_in_the_readme",
    ),
    (
        "「N 项检查」写错",
        "references/tools.md",
        "**26 项检查 `R01`",
        "**25 项检查 `R01`",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "行内引用打错一个文件名",
        "references/headless-cli.md",
        "`references/tool-limitations.md`",
        "`references/tool-limitation.md`",
        "test_package_check.InlineReferenceTests"
        ".test_every_package_path_exists",
    ),
    (
        "判据注释里的处数写错",
        "evals/test_package_check.py",
        "今天 285 处（186 带前缀 + 99 裸名）",
        "今天 286 处（186 带前缀 + 99 裸名）",
        "test_package_check.JudgeOwnCountTests"
        ".test_stated_counts_match_today",
    ),
    (
        "判据注释里的声明被删掉",
        "evals/test_package_check.py",
        "    #: 今天 285 处（186 带前缀 + 99 裸名）。少于此数说明扫描失效或文档被大删。\n",
        "    #: （处数不写了）\n",
        "test_package_check.JudgeOwnCountTests"
        ".test_stated_counts_match_today",
    ),
    (
        "非 .md 的包内路径打错",
        "references/special-devices.md",
        "`evals/claims.json`",
        "`evals/claim.json`",
        "test_package_check.InlineReferenceTests"
        ".test_every_package_path_exists",
    ),
    (
        "一条事实的声明被改写掉",
        "references/tools.md",
        "**证据台账**——70 条「文档里的数字",
        "**证据台账**——70 项「文档里的数字",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "速查表某行的页号改错",
        "references/special-devices.md",
        "| `SD8000` | 看门狗定时器 | `R/W` | `text/2C014` |",
        "| `SD8000` | 看门狗定时器 | `R/W` | `text/2C013` |",
        "test_claims.QuickReferenceTableTests"
        ".test_every_row_page_matches_a_claim",
    ),
    (
        "速查表某行对应的台账条目没了",
        "evals/claims.json",
        '"id": "dev-sm8040"',
        '"id": "dev-sm8040x"',
        "test_claims.QuickReferenceTableTests"
        ".test_every_row_page_matches_a_claim",
    ),
    (
        "FORBIDDEN 表被清空（空转）",
        "evals/test_package_check.py",
        "    def test_no_doc_repeats_a_disproved_universal_claim(self):",
        "    FORBIDDEN = ()\n\n"
        "    def test_no_doc_repeats_a_disproved_universal_claim(self):",
        "test_package_check.FalseClaimTests"
        ".test_no_doc_repeats_a_disproved_universal_claim",
    ),
    (
        "踩坑清单的标题解析失效（空转）",
        "evals/test_package_check.py",
        '            if line.startswith("## ") or line.startswith("### "):',
        '            if line.startswith("#### "):',
        "test_package_check.PitfallGroupTests"
        ".test_group_ranges_match_their_items",
    ),
    (
        "门禁声明的扫描范围缩了",
        "evals/test_package_check.py",
        '        targets += sorted((self.ROOT / "references").glob("*.md"))',
        "        targets += []",
        "test_package_check.GateCountClaimTests"
        ".test_scan_actually_sees_the_claims",
    ),
    (
        "尺寸声明两处不一致",
        "references/task-routing.md",
        "**主索引，约 28 KB，先在这里按 §N 找卷**",
        "**主索引，约 20 KB，先在这里按 §N 找卷**",
        "test_package_check.FileSizeClaimTests"
        ".test_every_size_claim_is_consistent_and_plausible",
    ),
    (
        "功能指令种数写回旧值",
        "references/task-routing.md",
        "（38 种功能指令 → 工程、软元件 → 工程）",
        "（32 种功能指令 → 工程、软元件 → 工程）",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "轴输出确认少了 Cw 那张表",
        "scripts/review_program.py",
        '    "NID_HSIO_OCheck_C%dPulseOutputCw",\n',
        "",
        "test_review.ReviewProgramTests.test_axis_config_reads_cw_table",
    ),
    (
        "轴输出确认少了 Ccw 那张表",
        "scripts/review_program.py",
        '    "NID_HSIO_OCheck_C%dPulseOutputCcw",\n',
        "",
        "test_review.ReviewProgramTests.test_axis_config_reads_ccw_table",
    ),
    (
        "证据台账条数写回 64",
        "references/tools.md",
        "**证据台账**——70 条「文档里的数字",
        "**证据台账**——64 条「文档里的数字",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "工程数不再核对",
        "scripts/package_check.py",
        "                for match in GX3_COUNT_PATTERN.finditer(line):",
        "                for match in []:",
        "test_package_check.PackageCheckTests"
        ".test_wrong_hardcoded_gx3_count_reports_c11",
    ),
    (
        "文档里的用例总数写回旧值",
        "references/tools.md",
        # 这条锚点**会随用例数变化而失效**——那是设计如此：`JudgeMutationCaseTests`
        # 立刻报「原文命中 0 次」，逼你连锚点一起改。改计数时别忘这里。
        "**合计 1337 项**标准库回归",
        "**合计 1269 项**标准库回归",
        "test_package_check.SuiteSizeTests"
        ".test_stated_total_matches_the_loader",
    ),
    (
        "行内代码少一个反引号",
        "references/manual-library.md",
        "`X、Y、M、L、SM、F、B、SB、S、T、ST`、",
        "X、Y、M、L、SM、F、B、SB、S、T、ST`、",
        "test_package_check.ProseHygieneTests"
        ".test_inline_code_spans_do_not_cross_lines",
    ),
    (
        "错误码表少一条",
        "references/error-codes.md",
        '| `3406H` | 运算出错 | 应用指令中输出结果超出软元件范围 | 修改应用指令指定的数据 |\n',
        "",
        "test_package_check.FactConsistencyTests"
        ".test_counts_in_prose_match_the_source",
    ),
    (
        "散文里写了半角逗号",
        "references/task-routing.md",
        "查手册原文，别凭记忆）",
        "查手册原文,别凭记忆）",
        "test_package_check.ProseHygieneTests.test_no_rule_fires_in_living_docs",
    ),
    (
        "散文里出现功能词叠字",
        "references/pitfalls.md",
        "编号顺序排，每条只写「",
        "编号顺序排的的，每条只写「",
        "test_package_check.ProseHygieneTests.test_no_rule_fires_in_living_docs",
    ),
    (
        "散文里少一个右括号",
        "references/task-routing.md",
        "查手册原文，别凭记忆）",
        "查手册原文，别凭记忆",
        "test_package_check.ProseHygieneTests"
        ".test_brackets_balance_in_every_document",
    ),
    (
        "剥围栏改成贪婪匹配",
        "evals/test_package_check.py",
        '    FENCE_RE = re.compile(r"```.*?```", re.S)',
        '    FENCE_RE = re.compile(r"```.*```", re.S)',
        "test_package_check.ProseHygieneTests"
        ".test_strip_does_not_eat_the_document",
    ),
    (
        "散文规则正则写坏成永不命中",
        "evals/test_package_check.py",
        "[的了是在和与就都也很把被对从向为]",
        "[ZZZ]",
        "test_package_check.ProseHygieneTests"
        ".test_every_rule_catches_its_bad_sample",
    ),
    (
        "测试把 cwd 当路径根",
        "evals/test_package_check.py",
        '        root = Path(kwargs.pop("root", self.ROOT))',
        '        root = Path(kwargs.pop("root", Path(".")))',
        "test_package_check.CwdIndependenceTests"
        ".test_no_test_uses_working_directory_as_root",
    ),
    (
        "脚注行数写回 53",
        "references/pitfalls.md",
        "仅FX5U CPU模块支持。」（54 行）",
        "仅FX5U CPU模块支持。」（53 行）",
        "test_package_check.MergedColumnFactTests.test_every_statement_agrees",
    ),
    (
        "规模分母写回「全库 1097 行」",
        "references/pitfalls.md",
        "FX5 应用篇 1387 行里 **188 行（14%）**",
        "全库 1097 行里 **188 行（17%）**",
        "test_package_check.MergedColumnFactTests.test_every_statement_agrees",
    ),
    (
        "体量声明不带时间点",
        "references/pitfalls.md",
        "240. **「文档偏胖」要按节量，不能凭感觉**。1.150.0 当时量过：",
        "99. **新写的一条**。`SKILL.md` 现在有 20,000 字符。\n\n"
        "240. **「文档偏胖」要按节量，不能凭感觉**。1.150.0 当时量过：",
        "test_package_check.SnapshotClaimTests"
        ".test_size_claims_carry_a_time_marker",
    ),
    (
        "脚本清单里漏掉一个模块",
        "scripts/README.md",
        "| `cli_fail.py` | `emit(json_mode, code, message, template=None, **fields)`",
        "| `cli_fail_x.py` | `emit(json_mode, code, message, template=None, **fields)`",
        "test_package_check.ScriptInventoryTests"
        ".test_every_script_is_named_in_the_readme",
    ),
    (
        "文档写了不存在的脚本",
        "scripts/README.md",
        "| `cli_fail.py` | `emit(json_mode, code, message, template=None, **fields)`",
        "| `cli_fail.py`、`scripts/no_such_script.py` "
        "| `emit(json_mode, code, message, template=None, **fields)`",
        "test_package_check.ScriptInventoryTests"
        ".test_no_documented_script_is_missing",
    ),
    (
        "本机软件版本写错",
        "references/pitfalls.md",
        "本机 1.130L 正常",
        "本机 1.135L 正常",
        "test_package_check.InstalledVersionClaimTests"
        ".test_documented_versions_match_the_installed_ones",
    ),
    (
        "方法数丢掉口径",
        "references/task-routing.md",
        "302 个业务方法签名（类型库口径）看",
        "302 个方法签名看",
        "test_package_check.MethodCountDisciplineTests"
        ".test_every_method_count_carries_its_scope",
    ),
    (
        "文档里的测试计数写错",
        "references/open-interface.md",
        "且有 5 项测试钉住这一点",
        "且有 6 项测试钉住这一点",
        "test_package_check.NamedTestCountClaimTests"
        ".test_stated_test_counts_match_the_classes",
    ),
    (
        "SKILL.md 的 CLI 数写错",
        "SKILL.md",
        "17 个 CLI 都挂",
        "16 个 CLI 都挂",
        "test_cli_protocol.VersionSourceTests"
        ".test_docs_state_the_right_number_of_clis",
    ),
    (
        "带 --json 的脚本数写错",
        "references/tools.md",
        "13 个带 `--json` 的脚本，**成功、失败、每个模式**",
        "12 个带 `--json` 的脚本，**成功、失败、每个模式**",
        "test_cli_protocol.VersionSourceTests"
        ".test_docs_state_the_right_number_of_json_scripts",
    ),
    (
        # 这是最可能被真犯的错：谁拿 `len({r["page"] for r in rows})` 数一遍，
        # 抄进文档的就是 331。`page` 不含书号，跨书同名的 59 页被合并掉了。
        "设备表页数按全局去重写",
        "references/special-devices.md",
        "全库清单 **10 本 / 390 页 / 5517 行**",
        "全库清单 **10 本 / 331 页 / 5517 行**",
        "test_package_check.DeviceInventoryTests"
        ".test_every_statement_agrees",
    ),
    (
        "shape 三分的行数写错",
        "references/manual-library.md",
        "`brief` 726 行（**只印编号和名称**",
        "`brief` 725 行（**只印编号和名称**",
        "test_package_check.DeviceInventoryTests"
        ".test_every_statement_agrees",
    ),
    (
        # 改的是**判据自己的口径**，不是文档：把「按书去重」换成「全局去重」。
        # 如果没人守着，判据会跟着漂到 331 上，然后把正确的文档判成错的——
        # 比不判更糟。这一条验的就是那道守卫。
        "判据把页数改成全局去重",
        "evals/test_package_check.py",
        '            "pages": sum(book_pages(b) for b in by_book),',
        '            "pages": len(page_books),',
        "test_package_check.DeviceInventoryTests"
        ".test_page_count_dedups_per_book_not_globally",
    ),
    (
        # 跨库 `union` 一遍 `CNT_PAGE` 得到的就是 802——照文档原来那句
        # 「要 distinct CNT_PAGE 自己算」跨库算，抄进文档的就是这个数。
        "手册库页号按跨库去重写",
        "references/manual-index-notes.md",
        "（14,204，含 97 个纯图片页）",
        "（802，含 97 个纯图片页）",
        "test_package_check.ManualLibraryScaleTests"
        ".test_every_statement_agrees",
    ),
    (
        # CHANGELOG 记过：曾有复核报告建议「把文档的 14,107 改成 47,355」。
        # 照它改会把对的改成错的，还会掩盖 `--list` 那个 bug。
        "HTML 页数写成资源行数",
        "references/manual-index-notes.md",
        "HTML 页只有 **14,107**",
        "HTML 页只有 **47,355**",
        "test_package_check.ManualLibraryScaleTests"
        ".test_every_statement_agrees",
    ),
    (
        "英文手册本数写错",
        "references/communication.md",
        "本机 97 本里有 13 本英文",
        "本机 97 本里有 12 本英文",
        "test_package_check.ManualLibraryScaleTests"
        ".test_every_statement_agrees",
    ),
    (
        "判据把页号改成跨库去重",
        "evals/test_package_check.py",
        '            "pages": pages_per_book,',
        '            "pages": len(pages_union),',
        "test_package_check.ManualLibraryScaleTests"
        ".test_page_key_must_dedup_per_book",
    ),
    (
        # 1.152.29 之前的原文就是 2064，实测 2066。
        "可查代码数写回旧值",
        "references/pitfalls.md",
        "可查代码 **2413 → 2066**（少 14%）",
        "可查代码 **2413 → 2064**（少 14%）",
        "test_package_check.ErrorTableScaleTests"
        ".test_every_statement_agrees",
    ),
    (
        # 「410 张 / 8487 行」是 1.152.29 核不出来的数——所有口径都落不到 410 上。
        # 这一条验的是「核不出的数不许留在文档里当证据」。
        "错误表张数写回核不出的值",
        "references/pitfalls.md",
        "**47 张 / 7406 行**（42 张有名称列 + 5 张没有）",
        "**410 张 / 8487 行**（42 张有名称列 + 5 张没有）",
        "test_package_check.ErrorTableScaleTests"
        ".test_every_statement_agrees",
    ),
    (
        "判据漏掉无名称列的行数",
        "evals/test_package_check.py",
        '            "rows": rows,\n            "codes": len(codes),',
        '            "rows": named_rows,\n            "codes": len(codes),',
        "test_package_check.ErrorTableScaleTests"
        ".test_two_identities_hold",
    ),
    (
        # 1.152.30 之前文档写的就是 4951——那是**全库**「错误代码」段数，
        # 不是「只用错误代码那 24 本」的合计（2422）。
        "零命中段数写回全库数",
        "references/special-devices.md",
        "这 24 本合计 **2422 段**",
        "这 24 本合计 **4951 段**",
        "test_manual_index.SpecialDeviceStatsTests"
        ".test_search_zero_hit_counts_match",
    ),
    (
        # 原始 bug 的**实现**那一半：把 `stat[a]["total"]`（全库）印在
        # 「这 N 本合计」的位置上。第 1 层（文档 vs CLI）会红，因为文档是对的。
        #
        # 第 3 层（CLI vs 独立重算）只有在**文档也一起错**时才起作用——那是原始
        # bug 的真实形状，但变异机制一次只改一个文件，构造不出来。那一层已手工
        # 验过：同时把实现和文档改回旧值 → 报「CLI 说「另有 24 本合计 4951 段」，
        # 直接查库是 (24, 2422)——全库段数被印在了「这批书」的位置上」。
        "实现把全库段数印成这批的合计",
        "scripts/manual_index.py",
        "                        only_total = sum(c for _, c in only)",
        '                        only_total = stat[a]["total"]',
        "test_manual_index.SpecialDeviceStatsTests"
        ".test_search_zero_hit_counts_match",
    ),
    (
        # 1.149.0 记的 97，今天按 `_same_thing` 算出来是 117。
        "撞号编号数写回旧值",
        "references/manual-index-notes.md",
        "其中 **117 个**至少有一对名称被判",
        "其中 **97 个**至少有一对名称被判",
        "test_manual_index.CollisionCountTests.test_statement_agrees",
    ),
    (
        "多名称编号数写错",
        "references/manual-index-notes.md",
        "**422 个有 ≥2 种名称**",
        "**421 个有 ≥2 种名称**",
        "test_manual_index.CollisionCountTests.test_statement_agrees",
    ),
    (
        # 1.152.38：W11 原来只看 `../mcp.json`，在工作副本里永远返回空——
        # 判据静默失效了十几个版本。这两条钉住「会查」和「没查要说」。
        "W11 只看包上一级",
        "scripts/package_check.py",
        "    return [\n"
        "        root.parent / MCP_CONFIG_NAME,\n"
        "        Path.home() / \".workbuddy-ai\" / MCP_CONFIG_NAME,\n"
        "    ]",
        "    return [\n"
        "        root.parent / MCP_CONFIG_NAME,\n"
        "    ]",
        "test_package_check.PackageCheckTests"
        ".test_global_config_is_the_second_candidate",
    ),
    (
        "W11 没查也不出声",
        "scripts/package_check.py",
        "            if notes is not None:\n"
        "                notes.append(\n"
        "                    \"MCP launcher 在位性（W11）**没查**：找不到 mcp.json（查过 \"",
        "            if False:\n"
        "                notes.append(\n"
        "                    \"MCP launcher 在位性（W11）**没查**：找不到 mcp.json（查过 \"",
        "test_package_check.PackageCheckTests"
        ".test_not_checked_is_reported_through_notes",
    ),
    (
        # 这不是编的：1.152.37 的发布包里就是这个值——上一轮把「1298」批量换成
        # 「1301」，`401298` 里的 `1298` 也被一起换了。现在把那个错值当成变异体。
        "实测浮点值被批量替换改坏",
        "references/gx3-and-tools.md",
        "E1.401298e-45",
        "E1.401301e-45",
        "test_package_check.FloatLiteralConsistencyTests"
        ".test_every_spelling_matches_the_float32_truth",
    ),
    (
        # 1.152.39：`--against` 的判据本身。改成「永远不比内容」之后，那 11 条
        # `CompareWithDiskTests` 必须至少红一条——否则它们测的不是这个函数。
        "--against 永远不比内容",
        "scripts/package_check.py",
        "            if data != real:\n"
        "                different.append((rel, len(data), len(real)))",
        "            if False:\n"
        "                different.append((rel, len(data), len(real)))",
        "test_package_check.CompareWithDiskTests"
        ".test_changed_file_is_reported_as_different",
    ),
    (
        # 1.152.40：缺件提示里「盘上有能补的包」这一支。改成永远不认领，
        # 提示就退回「只说缺、不说怎么补」——那正是这一轮要修的东西。
        # 锚点只用一行：跨行的 `\n` 在这套工具链里被改写坏过两次。
        "缺件提示永远说「没有能补的包」",
        "scripts/package_check.py",
        "        if hits:",
        "        if False:",
        "test_package_check.PackageCheckTests"
        ".test_missing_launcher_points_at_the_bundle",
    ),
    (
        # 1.152.40：把探针失败的归属改回 `mcp.json`——那条用例必须红。
        # 锚点带上下一行，因为 `"file": "scripts/mitsubishi_mcp_cli.py",` 全文件两处。
        "探针把锅挂回 mcp.json",
        "scripts/package_check.py",
        '                "file": "scripts/mitsubishi_mcp_cli.py",\n'
        '                "msg": f"探针连不上 `{key}`（{command}）：{detail}"',
        '                "file": MCP_CONFIG_NAME,\n'
        '                "msg": f"探针连不上 `{key}`（{command}）：{detail}"',
        "test_package_check.PackageCheckTests"
        ".test_probe_failure_names_the_cli_not_mcp_json",
    ),
    (
        # 1.152.41：通道状态把「缺的」也算成「在的」——那行就成了装饰。
        "通道状态全报在位",
        "scripts/check_mitsubishi_tools.py",
        "    present = sorted(k for k, v in oss_tools.items() if v)",
        "    present = sorted(oss_tools)",
        "test_open_interface.ChannelStateTests.test_present_and_missing_are_split",
    ),
    (
        # 1.152.41：架构不匹配时不给下一步——退回「只说约束」。
        "架构不匹配不给下一步",
        "scripts/check_mitsubishi_tools.py",
        '    if not call or call.get("host_compatible", True):',
        "    if True:",
        "test_open_interface.ChannelStateTests.test_arch_mismatch_gives_the_32bit_route",
    ),
)


def _copy_tree(destination):
    shutil.copytree(ROOT, destination, ignore=_ignore)


def _run(test_ids, copy_root):
    """在副本的 `evals/` 下跑——测试模块要能被 import，cwd 就得是那个目录。"""
    if isinstance(test_ids, str):
        test_ids = [test_ids]
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", *test_ids],
        cwd=os.path.join(copy_root, "evals"), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=600,
    )


def _mutate(copy_root, relative, old, new):
    """在副本里替换。**原文必须唯一命中**，否则抛错。"""
    path = os.path.join(copy_root, relative)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    hits = text.count(old)
    if hits != 1:
        raise ValueError("%s 里原文命中 %d 次（要 1 次）——变异已失效" % (relative, hits))
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text.replace(old, new, 1))


def _self_test(base):
    """注入一条**不影响行为**的变异（加一行注释），判据必须仍然是绿的。

    绿 = 脚本会把它判成「没咬住」= 失败分支是活的。
    红 = 这个判据对无关改动也红 = 它的红说明不了任何事。
    """
    work = os.path.join(base, "selftest")
    _copy_tree(work)
    _mutate(work, "scripts/scan_projects.py",
            "    args = ap.parse_args()\n",
            "    args = ap.parse_args()\n    # 自检：这一行不影响任何行为\n")
    proc = _run("test_cli_protocol.SuccessPathJsonTests", work)
    shutil.rmtree(work, ignore_errors=True)
    if proc.returncode == 0:
        print("自检：无效变异被判为「没咬住」——失败分支是活的")
        return 0
    print("自检失败：一条不影响行为的变异让判据红了，这个判据的红没有意义：",
          file=sys.stderr)
    print((proc.stdout + proc.stderr)[-800:], file=sys.stderr)
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="判据变异：改坏判据看它报不报")
    parser.add_argument("--verbose", action="store_true", help="打印每条变异的输出摘要")
    parser.add_argument("--only", help="只跑名字里含该子串的条目")
    parser.add_argument("--self-test", action="store_true",
                        help="注入一条不影响行为的变异，确认「没咬住」这条分支是活的")
    args = parser.parse_args(argv)

    if not os.path.isdir(os.path.join(ROOT, "evals")):
        print("找不到 evals/，请在包根目录下运行", file=sys.stderr)
        return 2

    cases = [c for c in CASES if not args.only or args.only in c[0]]
    if not cases:
        print("没有匹配 --only %r 的条目" % args.only, file=sys.stderr)
        return 2

    try:
        base = tempfile.mkdtemp(prefix="judge-mutation-")
    except OSError as error:
        print("建不了临时目录：%s" % error, file=sys.stderr)
        return 2

    ok = failed = 0
    try:
        if args.self_test:
            return _self_test(base)

        # ---- 对照：未变异的副本上，这些用例必须全绿 ----
        control = os.path.join(base, "control")
        _copy_tree(control)
        proc = _run([c[4] for c in cases], control)
        if proc.returncode != 0:
            print("对照没绿——这些用例在干净副本上就红，变异结果没有意义：",
                  file=sys.stderr)
            print((proc.stdout + proc.stderr)[-1500:], file=sys.stderr)
            return 1
        print("对照：%d 个用例在干净副本上全绿" % len(cases))

        # ---- 逐条变异 ----
        for index, (name, relative, old, new, test_id) in enumerate(cases, 1):
            work = os.path.join(base, "case%02d" % index)
            _copy_tree(work)
            try:
                _mutate(work, relative, old, new)
            except (OSError, ValueError) as error:
                failed += 1
                print("失败 %-28s 变异没写进去：%s" % (name, error))
                continue
            proc = _run(test_id, work)
            caught = proc.returncode != 0
            if caught:
                ok += 1
                print("通过 %-28s %s 报红" % (name, test_id.split(".")[-1]))
            else:
                failed += 1
                print("失败 %-28s %s 在变异后仍然是绿的——判据没咬住"
                      % (name, test_id.split(".")[-1]))
            if args.verbose or not caught:
                tail = (proc.stdout + proc.stderr).strip().splitlines()[-6:]
                for line in tail:
                    print("      | %s" % line)
            shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print("\n通过 %d ｜ 失败 %d（共 %d 条）" % (ok, failed, ok + failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
