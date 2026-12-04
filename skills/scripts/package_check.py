#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""package_check.py — 发布前合规自检（十一项）。

C1 单顶层目录；C2 相对引用与同文件章节锚点存在；C3 代码无机器绝对路径；
C4 版本号语义化、跨文件一致、**只许 `scripts/version_info.py` 一份**（别的
   脚本私藏 `VERSION = "x.y.z"` 即违规），且文档声明的回归/golden/**判据**项数
   与源码实际一致（判据数按 `CHECKS = (...)` 的元素个数算；台账与 CHANGELOG
   是历史记录，不参与——它们记的是当时的数）；
C5 frontmatter 完整；C6 路由表每一项都指向存在的文件；C7 目录层级；
C8 工具依赖齐全；C9 所有 .py 语法可编译；C10 golden 资产有效；
**C11 环境事实与文档声明一致**（Python 版本 / stdio 编码 / 三个协议库的安装状态 /
资料库文件数、`.gx3` 工程数、DOCX 数、PDF 数 / 五个第三方 MCP 的工具数）。

`C0` 不是检查项：它表示**没查成**（`--zip` 给的路径不存在）。真实违规是
C1–C11，退出码 1；`C0` 退 2（参数错）——「路径打错」不能报成「包有问题」。

## C11 为什么是「一致性」而不是「装没装」

C1–C10 查的都是**包内**的事，全都自洽也说明不了这个包在这台机器上能跑。
v1.117.0 就是这样：十项全 PASS，同时三个协议库一个都 import 不进来、
`manual_index.py` 在默认代码页下 rc=1 输出 0 字节。

但 C11 **不能**因为「库没装」就 FAIL：这三个库是**可选**依赖，干净机器上必然
没装，长期红灯等于没有灯（误报抑制比漏报重要）。所以 C11 判的是
**文档说的和现场事实是否一致**：

- 文档不许手写「已装」——装没装由 `check_mitsubishi_tools.py` 输出，文档引用结果；
- 文档写了文件数/PDF 数，就必须等于现场数；没写不算错；
- 文档写了工具数，就必须等于 `MEASURED_MCP_TOOLS`（唯一事实源）；
- Python 版本够不够、stdio 是不是 UTF-8，是**代码前提**，不够就是真违规。

## `MEASURED_MCP_TOOLS` 自己也会漂

C11 比对的是「文档 vs 常量」。常量本身写错时它不响——2026-11-29 就是这么漏的：
`multi-plc` 实测 55 工具，文档和常量都写 52，一路 PASS。`--probe-mcp` 补上另一半
（常量 vs 实测）：真去连五个 server 拿 `tool_count`，对不上就判红。它要起五个子
进程，**默认关闭**，只在需要复核常量时显式跑。

用法：python scripts/package_check.py [--zip <path.zip> [--against <包根>]]
      [--json] [--probe-mcp]
退出码：0 全合规；1 有违规；2 参数错（`--zip` 路径不存在 / `--against`
        不像包根 / `--against` 没配 `--zip`）。

`--zip` 只验结构；`--against` 才验「包是不是改之前打的」（逐字节比）。
不加 `--against` 时输出会有一行 `注意：…没和磁盘比`——不说的代价是
旧包与最新包在输出上长得一模一样。
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
import warnings
import zipfile
from pathlib import Path

#: 本脚本要被 importlib 从别处加载（测试就是这么干的），那时 `sys.path[0]`
#: 不是 `scripts/`——兄弟模块会 ImportError。显式插一次，与 `manual_index.py` 同法。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402

HERE = Path(__file__).resolve().parent
PKG = HERE.parent

#: **已删除（1.125.0）**：这里原来有个 `ABS_WHITELIST`，列了 8 个 `.md` 页，注释写着
#: 「以后若把 C3 扩到文档，这些是明确允许写盘符的页」。
#:
#: 删它的理由是实测：**它既空转、内容又是错的**。
#:
#: 1. 空转：C3 的条件是 `name in ABS_WHITELIST or not name.endswith((".py", ".json"))`，
#:    `.md` 在第二个子句就 `continue` 了，白名单永远走不到。
#: 2. 错：那 8 个文件里**一个盘符都没有**；全包 `.md` 里真正有盘符的只有 3 处——
#:    `references/open-interface.md:25`（三菱官方安装路径 `<盘符>:\Program Files (x86)\MELSOFT\GPPW3\GXW3Call.dll`，
#:    本来就固定）、`CHANGELOG.md`、`references/github-directions-2026-11-27.md`
#:    （后两处是台账，不改写历史）。**3 处没有一处是真缺陷。**
#:
#: 所以正确的决定不是「维护一份白名单」，而是**C3 只管代码、不管文档**：这个包描述的
#: 就是本机资料库，要求文档不含盘符等于要求台账改写历史。留一份永远走不到、内容还错的
#: 名单，比没有名单更坏——它看着像护栏。
REF_WHITELIST = {"CHANGELOG.md"}
#: **历史记录类文档**：里面的「N 项回归 / N 项检查」是**当时**的值，不是当前声明。
#: 拿它们去比当前源码，等于要求历史记录跟着改——那是把台账当说明书。
#: 只用于「声明类数字」的校验；C2 引用检查仍按 `REF_WHITELIST`。
HISTORY_DOCS = {
    "CHANGELOG.md",
    "references/evidence-ledger.md",
    # 从 `scripts/README.md` 第三节拆出的手册库逐版设计记录（1.120.0）。
    # 里面的「14107 页」「214 个编号」都是**当时**的实测值；拿它比当前源码或
    # 当前手册库，等于要求历史记录跟着改。
    "references/manual-index-notes.md",
    # `evidence-ledger.md` 按日期拆出的四卷（1.121.0）。台账是**只追加不改写**的
    # 记录：「7 份 PDF」「69 个文件」「52 个工具」都是当时的现场值。拿它们比
    # 当前环境，等于要求历史记录跟着改——那是把台账当说明书。
    "references/evidence-2026-11-26.md",
    "references/evidence-2026-11-27.md",
    "references/evidence-2026-11-28.md",
    "references/evidence-undated.md",
}
#: C3 的路径判据。**只认反斜杠写法**（`<盘符>:\PLC\x`），不认正斜杠（`D:/PLC/x`）。
#:
#: 这是个**代理判据**，不是完整判据，取舍必须写下来：
#:
#: * 反斜杠路径几乎只出现在 Windows 机器绝对路径里，不会出现在 URL、正则、示例语法里
#:   ——所以这一条几乎没有误报，能直接判红。
#: * 把范围扩到正斜杠会**一次点亮 40+ 行**（1.125.0 实测）：`https://…` 全部中招
#:   （`s:` + `//` 正好匹配）、`C:/ProgramData/MELSOFT/…`（e-Manual 官方安装位置）、
#:   `C:/fake/a.gx3`（测试里的假路径，本来就该是假的）、以及十几个
#:   `DEFAULT_ROOT = "D:/PLC/GXwrok"`（CLI 的默认资料库，换机可用 `--root` 或
#:   `MITSUBISHI_ROOT` 覆盖，属于**设计如此**）。
#: * 判红多了就没人看，于是真缺陷跟着一起被忽略——那比漏检更坏。
#:
#: 所以 C3 的准确说法是「**代码里不许出现反斜杠写法的机器路径**」，不是「不许出现
#: 任何机器路径」。`test_url_is_not_an_absolute_path` 钉住了这个取舍：谁想扩范围，
#: 得先看见那条测试并处理掉 URL 那一类。
ABS_PATTERN = re.compile(r"[A-Za-z]:\\{1,2}[^\s\"'<>`]{3,}")
REF_PATTERN = re.compile(
    r"(?:references|scripts|evals|tests)/[A-Za-z0-9_\-./]+\.(?:md|py|json)"
)
SEMVER = r"[0-9]+\.[0-9]+\.[0-9]+"
#: 脚本里私藏的版本号字面量。只许出现在 `scripts/version_info.py`。
#: 以前 `review_program.py` / `diag_timeline.py` / `trace_signal.py` 各写一份，
#: 而这三份**没有任何检查、也没有任何读取方**——它们停在了 1.79.0 / 1.60.0 /
#: 1.61.0 整整十几版，没人发现，因为没人问得出来。
STRAY_VERSION_PATTERN = re.compile(rf"^VERSION\s*=\s*[\"']({SEMVER})[\"']", re.M)
TEXT_SUFFIXES = {".md", ".py", ".json", ".ps1"}
#: 不属于**包内容**的目录，遍历时整枝跳过。
#:
#: `__pycache__` 是编译产物；`.git` 是版本库；`.workbuddy-ai` 是**宿主工具的
#: 工作区元数据**（记忆、自动化定义），既不会进发布 zip，也不该受包内规则约束。
#: 1.152.34 补后两个：工作区根恰好就是包根时，`.workbuddy-ai/memory/2026-11-29.md`
#: 会触发 C7「目录层级超过两级」——那是**判据作用域错了**，不是包坏了。
#: 判据管的是「要发出去的东西」，管到宿主的记忆文件就是越界。
#:
#: 1.152.39 补 `work`：它是**脚本自己的产物目录**（`--xml-dir work/xml`、
#: `cross_validate --out work/cross.json`、`--report work/diag` 都往这里写）。
#: 打发布包时我漏了它，28 个生成的 XML/JSON/日志跟着进了包，包从 73 条目涨到
#: 101 条目、1.63 MB 涨到 2.35 MB，而 `check_zip` 一个字都没说——那些文件
#: 本身不违规，只是**不该发出去**。现在它同时进三处：自检遍历跳过、
#: `--against` 两侧跳过、`check_zip` 发现它在包里就报 C1。
SKIP_DIRS = {"__pycache__", ".git", ".workbuddy-ai", "work"}
# 章节锚点：## 十四、xxx  ⇄  §十四
SECTION_PATTERN = re.compile(r"^##\s+([零〇一二三四五六七八九十百]+)、", re.M)
ANCHOR_PATTERN = re.compile(r"§\s*([零〇一二三四五六七八九十百]+)")
#: 同文件 Markdown 目录链接：`[标题](#锚点)`。只管以 `#` 开头的，跨文件链接不在此列。
MD_LINK_ANCHOR_PATTERN = re.compile(r"\]\(#([^)\s]+)\)")
#: `[标题](另一份.md#锚点)`——跨文件锚点链接（台账主索引、README 的外部参考都用这种）。
MD_CROSS_ANCHOR_PATTERN = re.compile(r"\]\(([^)\s#]+\.md)#([^)\s]+)\)")
# 行内出现 .md 文件名时，锚点可能属于别的文件，归属不确定就不猜。
MD_HINT_PATTERN = re.compile(r"[A-Za-z0-9_\-]+\.md")
# 文档里的项数声明：「82 项…回归」「17 项…golden」。
# 间隔里不允许再出现「项」，否则 "82 项回归 + 17 项 golden" 会被跨句误读。
CLAIM_PATTERNS = {
    "回归": re.compile(r"(\d+)\s*项[^\n。；|项]{0,24}回归"),
    "golden": re.compile(r"(\d+)\s*项[^\n。；|项]{0,24}golden"),
    # 「26 项检查」这种声明以前没人看守——加了判据忘了改文档，数字就悄悄过期。
    # 按「写进文档的数字要么有检查守着、要么别写具体值」补上这一条。
    "检查": re.compile(r"(\d+)\s*项检查"),
    # 「27 项变异测试」同理。`tests/run_mutation.py` 有 **两处** 用例表
    # （`CASES` 注入型 + `REAL_CASES` 真实缺陷型），少算一处就会差 4。
    #
    # **这一条不许留间隔**（不像「回归」「golden」给了 24 字）：文档里
    # 「22 项靠变异」说的是「22 条**判据**的覆盖途径是变异」，不是用例条数。
    # 留间隔就会把这句话读成「22 项变异用例」，于是判据报一个不存在的漂移。
    # 实测踩过：scripts/README.md 第 186 行。
    "变异": re.compile(r"(\d+)\s*项变异"),
    # 「23 项判据变异」——`evals/run_judge_mutation.py` 的条数。这条一直没人看守：
    # 1.150.0 从 22 加到 23 时改了文档，1.152.0 加到 25 时**三处文档都还是 23，
    # 十一项自检全绿**。教训同「变异」那条：数字写进文档就得有推导守着。
    #
    # 与「变异」不冲突：`(\d+)\s*项变异` 要求「项」后紧跟「变」，而这里是
    # 「项判据变异」，前者匹配不到。
    "判据变异": re.compile(r"(\d+)\s*项判据变异"),
    # 「17 个 CLI」「13 个带 `--json`」——这两句在 `SKILL.md`、`references/tools.md`、
    # `references/pitfalls.md`、`scripts/README.md` 各写了一遍，但以前**只有
    # `scripts/README.md` 那一处**有测试守着（`test_readme_states_the_right_number_of_clis`）。
    # 加一个 CLI，README 会红，另外三处继续错。
    "CLI": re.compile(r"(\d+)\s*个\s*CLI"),
    "--json": re.compile(r"(\d+)\s*个带\s*`?--json"),
}
#: 报错时的中文名词。直接拼 `kind + "项数"` 会出「--json项数」「脚本 项数」这种
#: 读不通的话——判据的报错是给人看的，读不通等于没报。
CLAIM_LABELS = {
    "回归": "回归项数", "golden": "golden 项数", "检查": "检查项数",
    "变异": "变异项数", "判据变异": "判据变异条数",
    "CLI": "CLI 个数", "--json": "带 --json 的脚本个数",
}
#: `CHECKS = (check_a, check_b, ...)` 里的元素个数。没有嵌套括号，按第一层 `)`
#: 截断就够；比数 `def check_` 准——后者会把 `_set_condition` 这类辅助函数
#: 也算进来（只要它以 `check_` 开头），或者漏掉改了名的判据。
CHECKS_BLOCK_PATTERN = re.compile(r"^CHECKS\s*=\s*\(([^)]*)\)", re.M | re.S)
CHECK_NAME_PATTERN = re.compile(r"\bcheck_\w+\b")
#: `CASES = [ ("R01", ...), ... ]` 的**列表头**，用来截出用例表正文。
#: 不能用「数 `("R\d+"`」直接扫全文——那样会把注释里举的例子也算进去。
CASE_LIST_HEAD_PATTERN = re.compile(r"^(CASES|REAL_CASES)\s*=\s*\[", re.M)
#: 用例条目形如 `("R01", "删掉 END 指令…", GEN, lambda …)`。
#: **必须要求代码后面跟一个字符串描述**，否则会把条目末尾的「允许同时出现」
#: 字段 `("R04",)` 也算成一条——实测 23 条被数成 25 条（多出的正是 R04/R12
#: 那两个 allow 字段）。用 `[ \t]*` 而不是 `\s*` 打头：`\s` 含换行，`^` 落在
#: 行尾时会跨行重复匹配同一处。
CASE_ENTRY_PATTERN = re.compile(r'^[ \t]*\("R\d+",\s*"', re.M)


def _checks_block(text: str) -> str:
    """取 `CHECKS = (...)` 括号里的内容，取不到返回空串（→ 项数算作 0）。"""
    match = CHECKS_BLOCK_PATTERN.search(text)
    return match.group(1) if match else ""


def _tuple_entries(text: str, name: str) -> int:
    """模块级 `NAME = (...)` 的元素个数；解析不了返回 0。

    **为什么用 `ast` 不用正则**：`evals/run_judge_mutation.py` 的每条用例是
    `("名字", "文件", "原文", "改成", "test_id")`，名字是中文、原文里夹着换行和
    注释。按 `("` 数会把注释里举的例子也算进去——这个包栽过同类：数 `("R` 加
    数字再加 `"` 的形状，把条目末尾「允许同时出现」的字段算成了一条用例
    （23 数成 25）。

    返回 0 时下游会判「文档写 25、源码实际 0」——**红得难看但红得对**，
    比静默放过好（C9 另有语法检查）。
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name) and target.id == name:
            if isinstance(node.value, (ast.Tuple, ast.List)):
                return len(node.value.elts)
    return 0


def _count_scripts(files: dict[str, str], predicate) -> int:
    """数 `scripts/*.py` 里满足 `predicate` 的脚本个数。

    **不写死清单**：这个包已经因为写死清单栽过三次（`--json` 的 `CASES`、
    `SCRIPTS` 五元组、`test_every_cli_has_version_flag`）。清单会漏，
    而漏了的那一项永远显示「通过」。
    """
    return sum(1 for name, text in files.items()
               if name.startswith("scripts/") and name.endswith(".py")
               and predicate(text))


#: 一个脚本算 CLI 的判据：挂了 `--version` 且能直接执行。
#: `version_info.py` 提供 `add_version_argument()` 自己不是 CLI，`cli_fail.py`
#: 提供 `JsonAwareParser` 也不是——两者都没有 `__main__`，天然被排除。
#: **别用「有没有 `ArgumentParser(`」判**：`cli_fail.py` 的
#: `class JsonAwareParser(argparse.ArgumentParser)` 会命中，实测把 17 数成 18。
def _is_cli(text: str) -> bool:
    return "add_version_argument(" in text and "__main__" in text


def _has_json_flag(text: str) -> bool:
    return bool(re.search(r'add_argument\(\s*["\']--json', text))


def _case_lists_len(text: str) -> int:
    """数 `tests/run_mutation.py` 里 `CASES` + `REAL_CASES` 的用例条数。

    按「列表头到行首 `]`」截每一段再数条目，而不是全文数 `("Rxx"`：
    后者会把注释、docstring 里举的例子一起算进来。两处都取不到就返回 0，
    由调用方按「文档声明 ≠ 0」报红——**文件没了和文件空了，对文档都是漂移**。
    """
    total = 0
    for match in CASE_LIST_HEAD_PATTERN.finditer(text):
        tail = text[match.end():]
        end = re.search(r"^\]", tail, re.M)
        body = tail[:end.start()] if end else tail
        total += len(CASE_ENTRY_PATTERN.findall(body))
    return total


TEST_DEF_PATTERN = re.compile(r"^\s*def (test_\w+)", re.M)
# 参考页超过这个行数就必须带目录（官方 skills 最佳实践的门槛）。
TOC_THRESHOLD = 100
TOC_PATTERN = re.compile(r"^##\s*(目录|Contents|TOC)\s*$", re.M)

#: `SKILL.md` 单节字符上限。**这个文件每次对话都要加载**，一节胖到两万字符，
#: 挤掉的是别处的上下文，而且没人会察觉——它不会报错，只会让回答变浅。
#: 12,000 不是拍的：压缩后全库单节中位 1.7k、90% 分位 3.3k，`SKILL.md` 里
#: 最大的两节是 4.2k 与 8.8k，下一个量级是参考页（15k 起，按需读、不受限）。
#: 所以线画在 8.8k 与 15k 之间，留一半余量给正常增长。
SKILL_SECTION_LIMIT = 12000


def _section_sizes(text):
    """按 `## ` 切节，返回 `[(标题, 字符数)]`。"""
    out, title, start = [], None, 0
    lines = text.splitlines()
    for index, line in enumerate(lines, 1):
        if line.startswith("## "):
            if title is not None:
                out.append((title, sum(len(x) + 1 for x in lines[start:index - 1])))
            title, start = line[3:].strip(), index - 1
    if title is not None:
        out.append((title, sum(len(x) + 1 for x in lines[start:])))
    return out
REQUIRED_TOOLS = {
    "scripts/scan_projects.py",
    "scripts/scan_library.py",
    "scripts/scan_instructions.py",
    "scripts/check_mitsubishi_tools.py",
    "scripts/package_check.py",
    "scripts/mitsubishi_mcp_cli.py",
    "scripts/open_interface_probe.ps1",
    "scripts/gxw3_open_probe32.py",
    "scripts/plcopen_xml.py",
    "scripts/gxw3_export_all32.py",
    "scripts/cross_validate_channels.py",
    "scripts/ld_to_instructions.py",
    "evals/run_evals.py",
    "evals/test_mitsubishi_mcp_cli.py",
    "tests/run_golden.py",
    "tests/record_golden_multi.py",
    "tests/golden_gx3_read.json",
    "tests/golden_multi_project.json",
}
GOLDEN_SCHEMA = "mitsubishi-gx3-golden/1"

#: Python 下限。代码里用到 `Path.is_relative_to`（3.9+）、`str | None` 注解
#: （靠 `from __future__ import annotations` 才在 3.9 上合法），所以 3.9 是真下限，
#: 不是拍的。本机实测 3.13.14。
MIN_PYTHON = (3, 9)

#: 三个**可选**协议库。装没装不由文档说，由 `check_mitsubishi_tools.py` 说；
#: 这里只用它们做「文档有没有手写已装」的反查。
OPTIONAL_LIBS = ("pymcprotocol", "aslmp", "plc-comm-slmp", "slmp")

#: 五个第三方 MCP 的**工具数**——文档里写的数字必须等于这里。
#: 这是**唯一事实源**：要改先跑
#:   `python scripts/mitsubishi_mcp_cli.py <gx3-tools|bridge-tools|agent-check|gxworks2-tools|multiplc-tools>`
#: 再改这里，最后才改文档。反过来（先改文档）就是本次要修的那类漂移。
#: `gxworks-agent` 允许 53/54 两个值：`mcp.json` 里配的是 `--local`，实测 53；
#: 完整模式 54。两个数都对，但必须**带模式限定词**写，不能裸写一个数。
MEASURED_MCP_TOOLS = {
    # 2026-11-29 逐个实跑 `mitsubishi_mcp_cli.py <x>` 得到的 tool_count：
    #   gx3-tools 15 / bridge-tools 7 / agent-check 53 / gxworks2-tools 51 / multiplc-tools 55
    # `multi-plc` 从 52 变 55：0.5.0 这一版上游加了 3 个工具（`mitsubishi_*` 族）。
    # **52 与 55 都是本机事实，取决于路由器后端是谁**：后端指 `gxworks2-mcp`
    # （51 + 路由器 1）得 52；后端指 `gxworks-agent`（握手 54 + 1）得 55。
    # 两个值同时认，因为后端是**本机配置选择**，不是包的事实——按当前
    # `multi-plc-agent/config.local.json` 现场实测为准，别把其中一个当永恒。
    # 这个数字只能靠跑出来——C11 比对的是「文档 vs 本表」，本表本身要人工复跑更新。
    "gx3": {15},          # 15 工具
    "gxworks3": {7},      # bridge-tools，7 工具
    "gxworks-agent": {53, 54},   # 53 = --local（mcp.json 配的就是这个），54 = 完整模式
    "gxworks2": {51},     # 51 工具
    "multi-plc": {52, 55},  # 52 = gxworks2-mcp 后端；55 = gxworks-agent 后端（本机现用）
}
#: 文档里的工具名 → `MEASURED_MCP_TOOLS` 的键。长的放前面，避免
#: `multi-plc` 把 `multi-plc-agent` 截断。
MCP_ALIASES = (
    ("gxworks3-mcp-bridge", "gxworks3"),
    ("gxworks2-mcp", "gxworks2"),
    ("multi-plc-agent", "multi-plc"),
    ("gxworks-agent", "gxworks-agent"),
    ("gxworks3-mcp", "gxworks3"),
    ("gx3-mcp", "gx3"),
    ("multi-plc", "multi-plc"),
)
TOOL_COUNT_PATTERN = re.compile(r"(\d+)\s*(?:个)?工具")
INSTALL_CLAIM_PATTERN = re.compile(r"已装|已安装")
FILE_COUNT_PATTERN = re.compile(r"(\d+)\s*个文件")
PDF_COUNT_PATTERN = re.compile(r"(\d+)\s*份?\s*PDF")
#: 资料库的**工程数**与 **DOCX 数**。1.152.34 补：C11-4 原来只认
#: 「N 个文件」与「N 份 PDF」，于是这两句**一个字都不核**——
#: `SKILL.md` 开篇「当前 23 个 `.gx3` 工程 + 13 份 DOCX 笔记」与
#: `references/learning-path.md` 第 3 行的同一句，都没人守。
#:
#: 更难看的是**自相矛盾**：`SKILL.md` 同一段紧接着写「文件数、PDF 数、手册数
#: 一律不写死」，而它自己就把工程数与 DOCX 数写死了。一条判据漏了两种写法，
#: 文档就敢在「禁止写死」的下一句里写死——判据的漏洞会变成文档的胆量。
GX3_COUNT_PATTERN = re.compile(r"(\d+)\s*个\s*`?\.gx3`?")
DOCX_COUNT_PATTERN = re.compile(r"(\d+)\s*份\s*DOCX")
#: 「PDF 手册为 0」「没有 PDF」这类**反向**写法：数字在后面，甚至没有数字。
#: `PDF_COUNT_PATTERN` 要求「N 份 PDF」，所以 `learning-path.md` 那句
#: 「PDF 手册为 0」从没被核过——真放进一份 PDF，它会静默变成假话。
#: 这里只认「说 0 / 说没有」两种；写「7 份 PDF」的仍归 `PDF_COUNT_PATTERN`。
PDF_ABSENT_PATTERN = re.compile(r"PDF[^。；\n]{0,8}?为\s*0(?![0-9])|没有\s*PDF|无\s*PDF")
#: 资料库根目录：只用来核对文档里的文件数。不存在就整条跳过（换机不该误报）。
LIB_ROOT = Path("D:/PLC/GXwrok")

#: MCP 配置。**在包的上一级**（`../mcp.json`），不在包里——它是本机的客户端配置，
#: 随包分发的是「怎么配」的说明，不是配置本身。不存在就整条跳过。
MCP_CONFIG_NAME = "mcp.json"

#: 提示级（`level="warn"`）：**不影响退出码**。用来把「环境漂移」说出来而不判红。
#: 判红会让干净机器永远红（红灯多了就没人看），判绿又等于假装没这回事。
WARN_ID = "W11"

#: `--probe-mcp` 的实测通道：`mitsubishi_mcp_cli.py <子命令>` → `MEASURED_MCP_TOOLS` 的键。
#: `agent-check` 而不是 `agent-smoke`：前者是 CLI 自己按 `--local` 起的那一档（53 工具），
#: 后者走完整模式（54）。**两者都由 `mitsubishi_mcp_cli.py` 的常量决定，与 `mcp.json`
#: 无关**——那条注释原来写成「`mcp.json` 里配的」，同一个含混，只是长在注释里。
PROBE_COMMANDS = {
    "gx3-tools": "gx3",
    "bridge-tools": "gxworks3",
    "gxworks2-tools": "gxworks2",
    "multiplc-tools": "multi-plc",
    "agent-check": "gxworks-agent",
}
#: 探针总超时。五个 server 各起一次进程握手，慢机器上要几十秒。
PROBE_TIMEOUT = 300.0

_META = set("*+?([{|^$.)")
_ESCAPES = set("sSdDwWbBnrtfvZaA")


def looks_like_regex(text: str) -> bool:
    return any(
        m.group(1) in _ESCAPES and m.group(2) in _META
        for m in re.finditer(r"[A-Za-z]:\\{1,2}([A-Za-z])(.)", text)
    )


def _fenced_mask(text: str) -> list[bool]:
    """逐行标记「这一行在围栏代码块里」。

    **为什么必须有这个**：文档里贴一段 Markdown 示例（`--report` 生成的报告长什么样），
    示例里就会有 `## 一、IO 分配表` 这种行。按行首 `##` 认标题，会把它当成真标题——
    于是 `references/evidence-ledger.md` 凭空多出 5 节「§一/§二/§三/§四/§六」，
    与开篇的 5 节撞号，看起来像「编号冲突」，实际是解析器在数代码块。

    围栏行本身算**切换前**的状态：开围栏行属于正文，闭围栏行也属于正文。
    未闭合的围栏一直延续到文件末尾（宁可少认几个标题，也不要把代码当结构）。
    """
    mask = []
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            mask.append(fence)
            fence = not fence
            continue
        mask.append(fence)
    return mask


def _outside_fences(text: str) -> str:
    """只留围栏代码块之外的行（行数不变，围栏内的行换成空行）。"""
    lines = text.splitlines()
    mask = _fenced_mask(text)
    return "\n".join("" if masked else line for line, masked in zip(lines, mask))


def _strip_code(text: str) -> str:
    """去掉围栏代码块与行内代码，只留会被渲染成链接的正文。

    文档里**必然**要举例说明链接怎么写（`](#锚点)` 本身就得写出来），
    不剥掉代码段，检查会去查自己的说明书。
    """
    text = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def _github_anchor(title: str) -> str:
    """按 GitHub 的规则把标题算成锚点。

    规则：转小写 → 去掉行内代码的反引号与强调符 → 去掉标点（保留 CJK、字母数字、
    下划线、空格、连字符）→ 空格转连字符。**下划线必须留**：GitHub 的 slug 规则是
    `[^\\w\\- ]` 一律删、`\\w` 含 `_`，`_DC.db` 算出来是 `_dcdb` 而不是 `dcdb`。

    **同名标题的 `-1` 后缀不在这里做**，见 `_heading_anchors()`——那需要知道
    全文出现顺序，单看一个标题算不出来。
    """
    text = title.strip().lower()
    text = re.sub(r"[`*]", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff \-]", "", text)
    return text.replace(" ", "-")


def _heading_entries(text: str) -> list[tuple[int, str, str]]:
    """全文 `##`/`###` 标题，按出现顺序给出 `(级别, 标题, 锚点)`。

    锚点按 GitHub 规则算，重名加 `-1`/`-2`——后缀取决于**全文出现顺序**，单看一个
    标题算不出来，所以必须整篇扫一遍再分配。

    为什么要处理重名：同一份文档里两节同名（不同来源拼在一起时很常见）时，
    第二个 `#一` 在 GitHub 上其实叫 `#一-1`，文档里写 `#一` 是跳不过去的。
    """
    seen: dict[str, int] = {}
    out: list[tuple[int, str, str]] = []
    for line in _outside_fences(text).splitlines():
        if line.startswith("## "):
            level = 2
        elif line.startswith("### "):
            level = 3
        else:
            continue
        title = line.lstrip("#").strip()
        base = _github_anchor(title)
        count = seen.get(base, 0)
        out.append((level, title, base if count == 0 else f"{base}-{count}"))
        seen[base] = count + 1
    return out


def _heading_anchors(text: str) -> set[str]:
    """全文所有 `##`/`###` 标题的锚点集合（重名带 `-1`/`-2` 后缀）。"""
    return {anchor for _, _, anchor in _heading_entries(text)}


TOC_HEADING = "## 目录"
TOC_TABLE_SEPARATOR = re.compile(r"\|[\s:|-]+\|")


def _toc_span(text: str) -> tuple[int, int] | None:
    """`## 目录` 区的行号区间 `[start, end)`；没有目录返回 `None`。

    区间到下一个 `##` 为止，`###` **不算**边界——台账主索引就是拿 `###`
    分组放链接的，按 `###` 切会把目录切碎。
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() != TOC_HEADING:
            continue
        for j in range(i + 1, len(lines)):
            if lines[j].startswith("## "):
                return i + 1, j
        return i + 1, len(lines)
    return None


def _toc_plain_items(text: str) -> list[str]:
    """目录区里「看起来是条目、却没写成链接」的行。

    两类条目分开判：

    - **列表项**（`- ` / `* `）：每一条都必须含 `](`——**但只限「像目录项」的**。
    - **表格行**：先看这张表里有没有链接。有，则除表头与分隔行外每行都要有；
      整张表都没链接，说明它压根不是目录（是普通说明表），不判。

    为什么要判：目录写成一串纯文本，**看着有目录、点了没反应**。这类缺陷不会
    报错，只能靠「条目里有没有 `](`」去看。

    ## 「像目录项」怎么判（1.125.0 补）

    `## 目录` 区里除了目录，常还挂着两句普通说明（「两条外部参考：」下面那两条）。
    1.125.0 给 `scripts/README.md` 加退出码总则时，其中一条说明没有链接，
    判据就把它当成了「纯文本目录项」——**误报**。

    现在的判据是：**这条列表项的文本要能在标题里找到对应**。取列表项的正文
    （去掉 `- `、`* ` 与 Markdown 强调符号），如果某个 `##`/`###` 标题包含它，
    说明它真是在给那一节做入口，才要求它必须是链接；找不到对应标题的就是普通
    说明，跳过。

    这个方向是**收窄**判据，所以拿原来那 66 条纯文本目录项验过：`- 一、xxx`
    对应的标题是 `## 一、xxx`，仍然全中，一条没漏。
    """
    span = _toc_span(text)
    if span is None:
        return []
    titles = [title for _level, title, _anchor in _heading_entries(text)]
    lines = text.splitlines()[span[0]:span[1]]
    table_has_link = any("](" in l for l in lines if l.strip().startswith("|"))
    out: list[str] = []
    seen_header = False
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s.startswith(("- ", "* ")):
            if "](" in s:
                continue
            # 去掉列表符号与强调符号，看它像不像某个标题
            body = s[2:].replace("**", "").replace("`", "").strip()
            if not any(body and body in title for title in titles):
                continue                # 是普通说明，不是目录项
            out.append(s)
            continue
        if not s.startswith("|"):
            continue
        if TOC_TABLE_SEPARATOR.fullmatch(s):
            continue
        if not table_has_link:
            continue
        if not seen_header:
            seen_header = True          # 表头行不要求带链接
            continue
        if "](" not in s:
            out.append(s)
    return out


def _toc_uncovered(text: str) -> list[str]:
    """目录是「本文件索引」时，哪些 `##` 节没被目录覆盖。

    **只查自索引**：目录里的链接一条都不指向本文件（台账主索引那种按 §N 指到四卷
    的写法），就不查覆盖——它的职责是指路，不是给自己做目录。

    覆盖判据用锚点，不用标题文字：目录里写「二、常见错误码（FX5 应用篇）」、
    标题写「二、常见错误码（FX5，`JY997D58701-AA` 应用篇 `text/2D005.html`）」，
    文字不同但锚点相同，这种缩写是合理的。

    **容器节算覆盖**：一个 `##` 底下如果挂的全是 `###`，而目录是按那些 `###`
    列的（`manual-index-notes.md` 的 `## 条目` 就是这样），父节不再单独要求条目。
    """
    span = _toc_span(text)
    if span is None:
        return []
    body = "\n".join(text.splitlines()[span[0]:span[1]])
    self_links = set(MD_LINK_ANCHOR_PATTERN.findall(_strip_code(body)))
    if not self_links:
        return []
    entries = [e for e in _heading_entries(text) if e[1] != "目录"]
    missing = []
    for idx, (level, title, anchor) in enumerate(entries):
        if level != 2:
            continue
        if anchor in self_links:
            continue
        children = []
        for lv, _, child in entries[idx + 1:]:
            if lv == 2:
                break
            children.append(child)
        if children and all(c in self_links for c in children):
            continue
        missing.append(title)
    return missing


def read_map(root: Path) -> dict[str, str]:
    out = {}
    for f in root.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in f.relative_to(root).parts):
            continue
        out[f.relative_to(root).as_posix()] = f.read_bytes().decode("utf-8-sig", errors="replace")
    return out


def _version_sources(files: dict[str, str]) -> dict[str, str | None]:
    sk = files.get("SKILL.md", "")
    vi = files.get("scripts/version_info.py", "")
    changelog = files.get("CHANGELOG.md", "")
    return {
        "SKILL.md": (
            m.group(1) if (m := re.search(rf"^version:\s*({SEMVER})", sk, re.M)) else None
        ),
        # 版本号的唯一副本。以前这里读 `mitsubishi_mcp_cli.py`，但那个脚本现在
        # 也 `from version_info import VERSION` 了——再读它只会读到 None。
        "scripts/version_info.py": (
            m.group(1) if (m := re.search(
                rf'^VERSION\s*=\s*[\'"]({SEMVER})[\'"]', vi, re.M
            )) else None
        ),
        "CHANGELOG.md": (
            m.group(1) if (m := re.search(rf"^##\s*\[({SEMVER})\]", changelog, re.M)) else None
        ),
    }


def _route_rows(skill_md: str) -> list[list[str]] | None:
    block = re.search(
        r"^##\s+深入内容路由表[^\n]*\n(.*?)(?=^##\s+|\Z)", skill_md, re.M | re.S
    )
    if block is None:
        return None
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in block.group(1).splitlines()
        if line.strip().startswith("|") and not re.match(r"^\s*\|[\s\-:|]+\|\s*$", line)
    ]


def _nearest_mcp(line: str, end: int) -> str | None:
    """数字前面最近的那个 MCP 名字。位置靠后的赢；同一位置取更长的别名。

    「`gxworks3-mcp-bridge`（…，7 工具）、`gxworks-agent`（…，54 工具）」
    这种一行列五个 server 的写法，只能靠**就近归属**判数字属于谁——
    按整行「出现过某个名字」判会把 7 算到 `gx3-mcp` 头上。
    """
    best: tuple[int, int, str] | None = None
    for alias, key in MCP_ALIASES:
        start = line.rfind(alias, 0, end)
        if start < 0:
            continue
        if best is None or start > best[0] or (start == best[0] and len(alias) > best[1]):
            best = (start, len(alias), key)
    return best[2] if best else None


def _lib_claim(text: str) -> list[str]:
    """文档里「某库已装」的手写断言。返回命中的库名列表（去重）。

    判据是**就近**：库名前后 30 字内出现「已装/已安装」，且这段窗口里没有
    「未装/不装/没装」——否则「`pymcprotocol` 未装；`gx3-mcp` 已装」会被误报。
    长的库名先判：`plc-comm-slmp` 命中后不再把里面的 `slmp` 算一遍。
    """
    hits, claimed_spans = [], []
    for lib in sorted(OPTIONAL_LIBS, key=len, reverse=True):
        for match in re.finditer(re.escape(lib), text):
            if any(start <= match.start() and match.end() <= end
                   for start, end in claimed_spans):
                continue
            window = text[max(0, match.start() - 30):match.end() + 30]
            if not INSTALL_CLAIM_PATTERN.search(window):
                continue
            if re.search(r"未装|不装|没装|需先装", window):
                continue
            hits.append(lib)
            claimed_spans.append((match.start(), match.end()))
            break
    return hits


def mcp_config_candidates(root: Path) -> list[Path]:
    """`mcp.json` 的两个可能位置，按优先级。

    1. **包的上一级**（`../mcp.json`）——本包文档写的位置，也是本机实际布局
       （`Desktop/MitsubishiPLCskill/mcp.json` + `…/mitsubishi-plc-learning/`）；
    2. **客户端全局配置**（`~/.workbuddy-ai/mcp.json`）——换机后按客户端默认位置
       装的那种。那份文件里可能还有别的技能的 server，报出来也是真话。

    ## 为什么要有第 2 个候选

    1.129.0 加 W11 时只查第 1 个。但**自检是在工作副本里跑的**
    （`…/work/mitsubishi-plc-learning/`），那里的上一级是 `work/`，永远没有
    `mcp.json` ——于是 `check_mcp_launchers()` 每次都静默返回空。**这条判据从
    加进来那天起一次都没生效过。**

    2026-11-30 实测：本机 `mcp.json` 里 6 个 launcher 有 5 个已经不在盘上
    （`mcp-servers/*` 是空目录），而 `package_check.py` 一直打印
    `PASS：十一项合规自检全部通过`。
    """
    return [
        root.parent / MCP_CONFIG_NAME,
        Path.home() / ".workbuddy-ai" / MCP_CONFIG_NAME,
    ]


def _repair_hint(command: str, servers_dir: Path) -> str:
    """盘上有没有一个 zip 能补上这个缺件 launcher（1.152.40）。

    ## 为什么只报「不存在」不够

    `gxworks3-mcp-bridge.zip` 在 `mcp-servers/` 里躺了四天，而它的 launcher
    一直不存在——**包和桥接器都好好的，只是没人解压**。W11 每天报「不存在」，
    报的是现象；读到的人不知道该去哪找。真实修法是一行解压，可是没人说得出来。

    所以缺件时再往前一步：按 launcher 路径里 `mcp-servers/` 之后的相对路径，
    去同目录的 `*.zip` 里找同名条目。找到就说「哪个包、里面哪一条、解到哪」；
    找不到就说「盘上没有能补它的包」——**两种都要说**，否则「没找到」又和
    「没找」长得一样。

    只在 launcher 缺失时调用，平时不碰 zip。
    """
    parts = Path(command).parts
    try:
        anchor = parts.index("mcp-servers")
    except ValueError:
        return "（不在 `mcp-servers/` 下，这里不替它找补丁）"
    if len(parts) <= anchor + 2:
        return "（路径里没有可比的相对位置）"
    home = parts[anchor + 1]
    rel = "/".join(parts[anchor + 2:])
    if not servers_dir.is_dir():
        return f"（找不到 `{servers_dir}`，没法找补丁）"
    for bundle in sorted(servers_dir.glob("*.zip")):
        try:
            with zipfile.ZipFile(bundle) as archive:
                hits = [n for n in archive.namelist()
                        if n == rel or n.endswith("/" + rel)]
        except (zipfile.BadZipFile, OSError):
            continue
        if hits:
            return (f"盘上的 `{bundle.name}` 里有 `{hits[0]}`——解压到 "
                    f"`{servers_dir / home}` 就能补上（只解压，不用重装）")
    return (f"盘上 `{servers_dir}` 下的 zip 里没有能补它的文件——"
            f"要重新装这个 server，别指望解压现成的")


def check_mcp_launchers(root: Path, config: Path | None = None,
                        notes: list[str] | None = None,
                        servers_dir: Path | None = None) -> list[dict]:
    """W11（**提示级**）：`mcp.json` 里配的 launcher 还在不在。

    ## 为什么这条只是提示

    2026-11-29 实测：`gxworks-agent` 的 `.venv-mcp/Scripts/python.exe` 已经不在，
    而 `references/gx3-and-tools.md` 的表里写着「已安装源码 + 独立 `.venv-mcp`」。
    客户端启到那个 server 只会拿到 `缺件：python.exe`——用户会以为是自己装坏了。
    （那行表已在 1.122.0 改成预编译包；这条留作判据的来由，不是现状。）

    但这是**本机环境**，不是包的错。判红会让干净机器永远红（红灯多了就没人看），
    判绿又等于假装没这回事。所以：**warn，进清单，不进退出码**。

    ## 「没查」和「查过没问题」必须能分开（1.152.38）

    找不到任何 `mcp.json` 时原来直接 `return []`——和「6 个 launcher 全在位」
    在输出里一模一样。现在往 `notes` 里写一条「没查」，由 `main()` 打成
    `注意：…`；`--json` 的清单不受影响（那份契约是「问题」）。单测不传 `notes`，
    所以仍然静默——**要的就是「调用方不问，就不啰嗦」**。

    ## 只查「看起来是路径」的 command

    `npx` / `python` 这种裸命令名靠 PATH 解析，在这里判会误报——本机 PATH 与
    客户端进程的 PATH 不一定一样。只查带分隔符或盘符的绝对路径。

    ## 缺件时要说「怎么补」（1.152.40）

    原来只报「launcher 不存在」。`gxworks3-mcp-bridge.zip` 在同一个目录里
    躺了四天、里面的 `bin/Release/.../GXWorks3Bridge.exe` 正是缺的那一个，
    而报错一个字都没提——**修法是一行解压，但读到的人不知道**。
    现在每条缺件后面跟一句：哪个 zip、里面哪一条、解到哪；找不到就说
    「盘上没有能补它的包」（见 `_repair_hint`）。
    """
    if config is None:
        found = [path for path in mcp_config_candidates(root) if path.is_file()]
        if not found:
            if notes is not None:
                notes.append(
                    "MCP launcher 在位性（W11）**没查**：找不到 mcp.json（查过 "
                    + "、".join(str(path) for path in mcp_config_candidates(root))
                    + "）——launcher 缺件不会被报出来")
            return []
        config = found[0]
    if servers_dir is None:
        servers_dir = Path.home() / ".workbuddy-ai" / "mcp-servers"
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [{"id": WARN_ID, "level": "warn", "file": str(config),
                 "msg": f"读不了：{error}"}]
    out = []
    for name, server in sorted((data.get("mcpServers") or {}).items()):
        command = str((server or {}).get("command") or "")
        if not command or ("/" not in command and "\\" not in command):
            continue
        if Path(command).is_file():
            continue
        out.append({
            "id": WARN_ID, "level": "warn", "file": str(config),
            "msg": f"MCP server `{name}` 的 launcher 不存在：{command}"
                   f"（文档说已配置；`mitsubishi_mcp_cli.py` 会报「缺件」）"
                   f"。{_repair_hint(command, servers_dir)}",
        })
    return out


def probe_mcp_tools(root: Path, timeout: float = PROBE_TIMEOUT,
                    notes: list[str] | None = None) -> list[dict]:
    """`--probe-mcp`：真去连五个 MCP，把**常量**与**实测**对齐。

    ## 这条补的是 C11-5 的另一半

    C11-5 只比对「文档 vs `MEASURED_MCP_TOOLS`」。两个都写错时它**不响**——
    2026-11-29 就是这么漏的：`multi-plc` 实测 55 工具，文档写 52、常量也写 52，
    自检一路 PASS。常量是「唯一事实源」，可这个事实源本身没人复跑。

    探针就是那个复跑动作。它慢（每个 server 起一次进程握手），所以**默认关闭**，
    只在 `--probe-mcp` 时跑。想要「常量还对得上吗」就显式跑一次。

    ## 判级

    - 常量漂移 → **C11 判红**。常量错了就是包在说谎，且这是唯一能自动发现它的地方。
    - 连不上 / 起不来 → **W11 提示**。那是本机没装好，不是包的错，不该染红别人的机器。

    只读：`mitsubishi_mcp_cli.py` 的这五个子命令都只发 `tools/list`，不动工程文件。

    ## 成功也要留痕（`notes`）

    探针全对时返回空列表——和「压根没跑」在屏幕上**一模一样**。2026-11-29 实测
    就是这样：跑了 10.5 秒、五个 server 全连上、`tool_count` 全命中常量，输出只有
    一行 `PASS`，我盯了半天以为「判据没接上」。反过来，`--zip` 模式下跳过探针
    却专门打了一行提示——**跳过会说话、成功不说话**，这个不对称正是让人误判的原因。

    `notes` 是收集器：每命中一个 server 追加一条 `"gx3 15"`，由 `main()` 汇总成
    一行人类可读的实测摘要。默认 `None` 表示调用方不在乎（单测、`check()` 的内部调用）。
    它**不进 `--json` 的清单**——那份清单的契约是「问题」，混进一条 level 非 warn 的
    记录会直接把退出码判红。
    """
    cli = root / "scripts" / "mitsubishi_mcp_cli.py"
    if not cli.is_file():
        return [{"id": WARN_ID, "level": "warn", "file": "scripts/mitsubishi_mcp_cli.py",
                 "msg": "找不到探针 CLI，跳过实测（常量未复跑）"}]
    try:
        proc = subprocess.run(
            [sys.executable, str(cli), "all"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, cwd=str(root),
            # Windows 下不弹黑框；`mitsubishi_mcp_cli.py` 内部同法处理子进程。
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return [{"id": WARN_ID, "level": "warn", "file": "scripts/package_check.py",
                 "msg": f"探针超时（>{timeout:.0f}s），常量未复跑"}]
    except OSError as error:
        return [{"id": WARN_ID, "level": "warn", "file": "scripts/package_check.py",
                 "msg": f"探针起不来：{error}"}]

    try:
        data = json.loads(proc.stdout or "")
    except ValueError:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        return [{"id": WARN_ID, "level": "warn", "file": "scripts/package_check.py",
                 "msg": f"探针输出不是 JSON（rc={proc.returncode}）：{' / '.join(tail)}"}]
    if not isinstance(data, dict):
        return [{"id": WARN_ID, "level": "warn", "file": "scripts/package_check.py",
                 "msg": "探针输出不是对象，跳过"}]

    issues: list[dict] = []
    for command, key in PROBE_COMMANDS.items():
        result = data.get(command) or {}
        if result.get("ok") is not True:
            detail = str(result.get("error") or "未知原因").splitlines()[0][:120]
            issues.append({
                # **别把锅挂到 `mcp.json` 上**：探针跑的是
                # `mitsubishi_mcp_cli.py all`，那五个 launcher 路径是**脚本里的
                # 常量**（`GX3_PY` / `BRIDGE_EXE` / …），不是 `mcp.json`。
                # 原来这里写 `MCP_CONFIG_NAME`，读者会去查配置——而配置可能
                # 完全正确，错的是常量。两处各存一份路径，没有任何判据比对它们，
                # 所以至少要说清是谁在说话（1.152.40）。
                "id": WARN_ID, "level": "warn",
                "file": "scripts/mitsubishi_mcp_cli.py",
                "msg": f"探针连不上 `{key}`（{command}）：{detail}"
                       f"——该 server 的常量未复跑。**探针走的是脚本里的路径常量，"
                       f"不是 mcp.json**（两处各存一份，改一边不生效）",
            })
            continue
        measured = result.get("tool_count")
        if not isinstance(measured, int):
            issues.append({
                "id": WARN_ID, "level": "warn", "file": "scripts/package_check.py",
                "msg": f"`{key}` 探针没给 tool_count，跳过",
            })
            continue
        if measured in MEASURED_MCP_TOOLS[key]:
            if notes is not None:
                notes.append("%s %d" % (key, measured))
            continue
        issues.append({
            "id": "C11", "file": "scripts/package_check.py",
            "msg": f"{key} 常量写 {sorted(MEASURED_MCP_TOOLS[key])}，实测 {measured}："
                   f"改 `MEASURED_MCP_TOOLS[\"{key}\"] = {{{measured}}}`，再同步文档",
        })
    return issues


def check_env(root: Path, files: dict[str, str],
              notes: list[str] | None = None) -> list[dict]:
    """C11：环境事实与文档声明必须一致。**只查「说的和现场是否一致」**。

    `notes` 只收「这条判据没跑成」之类的状态（目前只有 W11 用），不进 `issues`。
    """
    issues: list[dict] = []

    # C11-1 Python 版本：这是代码前提，不够就跑不起来，不是文档问题。
    if tuple(sys.version_info[:2]) < MIN_PYTHON:
        issues.append({
            "id": "C11", "file": "scripts/package_check.py",
            "msg": f"Python {'.'.join(map(str, MIN_PYTHON))}+ 才能跑，"
                   f"当前 {sys.version.split()[0]}",
        })

    # C11-2 stdio 编码：`cli_fail.utf8_stdio()` 是本包所有 CLI 的入口契约。
    # cp936 下没生效的话，`--json` 会 rc=1 且 stdout 0 字节——比报错更难查。
    encoding = (getattr(sys.stdout, "encoding", "") or "").lower()
    if not encoding.startswith("utf-8"):
        issues.append({
            "id": "C11", "file": "scripts/cli_fail.py",
            "msg": f"stdout 编码是 {encoding or '未知'}，不是 utf-8："
                   f"`utf8_stdio()` 没生效，cp936 下 `--json` 会崩且输出 0 字节",
        })

    for name, text in files.items():
        if not name.endswith(".md") or name in HISTORY_DOCS:
            continue
        # 只管「会被当作当前口径读」的两类文档：入口页与参考页。
        if name != "SKILL.md" and not name.startswith("references/"):
            continue

        # C11-3 可选库的安装状态不许手写「已装」。
        for lib in _lib_claim(text):
            issues.append({
                "id": "C11", "file": name,
                "msg": f"手写「已装」断言：{lib}（环境状态归 "
                       f"`check_mitsubishi_tools.py --json`，文档只引用结果）",
            })

        # C11-4 文件数 / PDF 数 / 工程数 / DOCX 数写了就必须等于现场。
        # **按行判**，且只认「在说本机资料库」的行：GitHub 盘点里
        # 「根目录 8 个文件 blob 相同」不是资料库统计，不该被这条抓住。
        if LIB_ROOT.is_dir():
            actual_files = sum(1 for p in LIB_ROOT.rglob("*") if p.is_file())
            actual_pdf = sum(1 for p in LIB_ROOT.rglob("*")
                             if p.is_file() and p.suffix.lower() == ".pdf")
            # 工程数与 DOCX 数（1.152.34）：判据漏了这两种写法，文档就敢写死。
            actual_gx3 = sum(1 for p in LIB_ROOT.rglob("*")
                             if p.is_file() and p.suffix.lower() == ".gx3")
            actual_docx = sum(1 for p in LIB_ROOT.rglob("*")
                              if p.is_file() and p.suffix.lower() == ".docx")
            for line in text.splitlines():
                about_lib = any(k in line for k in ("资料库", "统计", "GXwrok", "手册"))
                if not about_lib:
                    continue
                for match in FILE_COUNT_PATTERN.finditer(line):
                    if int(match.group(1)) != actual_files:
                        issues.append({
                            "id": "C11", "file": name,
                            "msg": f"文件数写死 {match.group(1)}，现场 {actual_files}："
                                   f"改成「以 scan_library.py / 文件系统现场计数为准」",
                        })
                for match in PDF_COUNT_PATTERN.finditer(line):
                    if int(match.group(1)) != actual_pdf:
                        issues.append({
                            "id": "C11", "file": name,
                            "msg": f"PDF 数写死 {match.group(1)}，现场 {actual_pdf}",
                        })
                for match in GX3_COUNT_PATTERN.finditer(line):
                    if int(match.group(1)) != actual_gx3:
                        issues.append({
                            "id": "C11", "file": name,
                            "msg": f"`.gx3` 工程数写死 {match.group(1)}，"
                                   f"现场 {actual_gx3}：改成「以 scan_library.py 现场输出为准」",
                        })
                for match in DOCX_COUNT_PATTERN.finditer(line):
                    if int(match.group(1)) != actual_docx:
                        issues.append({
                            "id": "C11", "file": name,
                            "msg": f"DOCX 数写死 {match.group(1)}，现场 {actual_docx}",
                        })
                # 「PDF 手册为 0 / 没有 PDF」是**断言现场没有**，现场有就是假话。
                if actual_pdf and PDF_ABSENT_PATTERN.search(line):
                    issues.append({
                        "id": "C11", "file": name,
                        "msg": f"文档说「没有 PDF」，现场有 {actual_pdf} 份："
                               f"删掉这句或改成现场数",
                    })

        # C11-5 工具数：文档数字必须落在 MEASURED_MCP_TOOLS 里。
        for line in text.splitlines():
            for match in TOOL_COUNT_PATTERN.finditer(line):
                key = _nearest_mcp(line, match.start())
                if key is None:
                    continue
                claimed = int(match.group(1))
                if claimed not in MEASURED_MCP_TOOLS[key]:
                    issues.append({
                        "id": "C11", "file": name,
                        "msg": f"{key} 工具数写 {claimed}，实测 "
                               f"{sorted(MEASURED_MCP_TOOLS[key])}："
                               f"重跑 `mitsubishi_mcp_cli.py` 再改文档",
                    })

    # C11-6 / W11：MCP launcher 在位性（提示级，不进退出码）。
    issues.extend(check_mcp_launchers(root, notes=notes))
    return issues


def check(root: Path, env: bool = True, probe_mcp: bool = False,
          probe_notes: list[str] | None = None,
          notes: list[str] | None = None) -> list[dict]:
    """C1–C11。`probe_notes` 是探针成功摘要，`notes` 是「哪条判据没跑成」，都不参与判定。"""
    issues: list[dict] = []
    files = read_map(root)

    # C1：目录包只有一个顶层 SKILL.md，且不能出现嵌套技能包。
    skill_files = sorted(name for name in files if Path(name).name == "SKILL.md")
    if "SKILL.md" not in files:
        issues.append({"id": "C1", "file": "SKILL.md", "msg": "根目录缺少 SKILL.md"})
    elif len(skill_files) > 1:
        issues.append({"id": "C1", "file": "SKILL.md", "msg": f"发现多个 SKILL.md：{skill_files}"})

    sk = files.get("SKILL.md", "")
    if not sk.startswith("---"):
        issues.append({"id": "C5", "file": "SKILL.md", "msg": "frontmatter 缺失"})
    else:
        head = sk.split("---", 2)[1]
        for key in ("name:", "description:", "version:"):
            if not re.search(rf"^{key}", head, re.M):
                issues.append({"id": "C5", "file": "SKILL.md", "msg": f"frontmatter 缺 {key}"})
        if not re.search(rf"^version:\s*({SEMVER})", head, re.M):
            issues.append({"id": "C4", "file": "SKILL.md", "msg": "version 非语义化版本"})

    # C4：SKILL.md、CLI 常量、CHANGELOG 最新版本必须一致。
    versions = _version_sources(files)
    present = {k: v for k, v in versions.items() if v is not None}
    if len(set(present.values())) > 1:
        issues.append({
            "id": "C4", "file": "SKILL.md",
            "msg": "版本不一致：" + ", ".join(f"{k}={v}" for k, v in versions.items()),
        })
    elif len(present) < len(versions):
        missing = ", ".join(k for k, v in versions.items() if v is None)
        issues.append({"id": "C4", "file": "SKILL.md", "msg": f"版本源缺失：{missing}"})

    # C4（续）：版本号只许有 `scripts/version_info.py` 一份。
    # 私藏一份就是下一个漂移点——它不会被 `_version_sources` 读到，也就永远
    # 不会有人发现它过期。要留别名请写 `VERSION = version_info.VERSION`（不带引号）。
    for name, text in files.items():
        if not name.startswith("scripts/") or not name.endswith(".py"):
            continue
        if name == "scripts/version_info.py":
            continue
        for stray in STRAY_VERSION_PATTERN.finditer(text):
            issues.append({
                "id": "C4", "file": name,
                "msg": f"私藏版本号字面量 {stray.group(1)}："
                       f"应改为 from version_info import VERSION",
            })

    # C4（续）：文档声明的回归/golden 项数必须等于源码里实际的 test 方法数。
    # 只校验"有声明"的地方；没声明不算错，避免与最小夹具耦合。
    #
    # 回归项数按 `evals/test_*.py` **合计**（1.125.0 起测试按主题拆成六个模块，
    # 总入口 `test_mitsubishi_mcp_cli.py` 只剩导入）。只数一个文件的话，
    # 拆分当天门禁就会把「文档写 1097、源码实际 0」当成漂移报出来——那不是漂移，
    # 是计数口径没跟上结构。
    regression = sum(
        len(TEST_DEF_PATTERN.findall(text))
        for name, text in files.items()
        if name.startswith("evals/test_") and name.endswith(".py")
    )
    derived = {
        "回归": regression,
        "golden": len(TEST_DEF_PATTERN.findall(files.get("tests/run_golden.py", ""))),
        "检查": len(CHECK_NAME_PATTERN.findall(
            _checks_block(files.get("scripts/review_program.py", "")))),
        "变异": _case_lists_len(files.get("tests/run_mutation.py", "")),
        "判据变异": _tuple_entries(
            files.get("evals/run_judge_mutation.py", ""), "CASES"),
        "CLI": _count_scripts(files, _is_cli),
        "--json": _count_scripts(files, _has_json_flag),
    }
    for name, text in files.items():
        if not name.endswith(".md") or name in HISTORY_DOCS:
            continue
        reported: set[str] = set()
        for kind, pattern in CLAIM_PATTERNS.items():
            for match in pattern.finditer(text):
                claimed = int(match.group(1))
                if claimed == derived[kind]:
                    continue
                msg = (f"{CLAIM_LABELS[kind]}与源码不符："
                       f"文档写 {claimed}，源码实际 {derived[kind]}")
                if msg in reported:
                    continue
                reported.add(msg)
                issues.append({"id": "C4", "file": name, "msg": msg})

    # C2：文档中的相对引用必须存在；CHANGELOG 允许保留历史路径。
    c2_missing: set[tuple[str, str]] = set()
    for name, text in files.items():
        if not name.endswith(".md"):
            continue
        for ref in sorted(set(REF_PATTERN.findall(text))):
            if ref in files or name in REF_WHITELIST:
                continue
            c2_missing.add((name, ref))
            issues.append({"id": "C2", "file": name, "msg": f"引用不存在：{ref}"})

    # C2（续）：同文件章节锚点必须能在本文件的 ## 标题里找到。
    # 行内出现 .md 文件名时锚点可能指向别的文件，归属不确定，跳过不猜。
    # **围栏代码块里的 `## 一、` 不是标题**：那是 Markdown 示例。不剥掉的话
    # `evidence-ledger.md` 会凭空多出 5 节，和开篇 5 节撞号。
    sections = {
        name: set(SECTION_PATTERN.findall(_outside_fences(text)))
        for name, text in files.items()
        if name.endswith(".md")
    }
    for name, text in files.items():
        if not name.endswith(".md") or name in REF_WHITELIST:
            continue
        known = sections.get(name, set())
        reported: set[str] = set()
        mask = _fenced_mask(text)
        for line, in_code in zip(text.splitlines(), mask):
            if in_code:
                continue
            anchors = ANCHOR_PATTERN.findall(line)
            if not anchors or MD_HINT_PATTERN.search(line):
                continue
            for anchor in anchors:
                if anchor in known or anchor in reported:
                    continue
                reported.add(anchor)
                issues.append({
                    "id": "C2", "file": name, "msg": f"章节锚点不存在：§{anchor}",
                })

    # C2（续）：Markdown 目录链接 `[标题](#锚点)` 必须能落地。
    # 目录是「导航」，写错了不会报错，只会点了没反应——比缺目录更坏，因为
    # 它看着是有的。`## 目录` 是硬要求（长页必须有），那目录里的链接也得对。
    # 先剥掉代码段：文档里要举例说明链接怎么写，不剥就会去查自己的说明书。
    for name, text in files.items():
        if not name.endswith(".md") or name in REF_WHITELIST:
            continue
        headings = _heading_anchors(text)
        broken: set[str] = set()
        for target in MD_LINK_ANCHOR_PATTERN.findall(_strip_code(text)):
            if target in headings or target in broken:
                continue
            broken.add(target)
            issues.append({
                "id": "C2", "file": name,
                "msg": f"目录链接落不了地：`](#{target})` 没有对应标题",
            })

    # C2（续）：目录条目必须是**链接**，不能是一串纯文本。
    # 「有目录」不等于「能导航」——纯文本目录看着齐整，点了没反应，而且它连
    # 「锚点对不对」都查不出来（没有链接就没有可查的东西）。2026-11-29 查到
    # 十个参考页就是这么写的，其中 `pitfalls.md` 还借着纯文本藏了 3 条指向
    # 不存在小节的条目。
    for name, text in files.items():
        if not name.endswith(".md") or name in REF_WHITELIST:
            continue
        plain = _toc_plain_items(text)
        if plain:
            issues.append({
                "id": "C2", "file": name,
                "msg": f"目录条目是纯文本、点不动：`{plain[0][:40]}`"
                       f"（共 {len(plain)} 条；写成 `- [标题](#锚点)`）",
            })
        missing = _toc_uncovered(text)
        if missing:
            issues.append({
                "id": "C2", "file": name,
                "msg": f"目录没覆盖这一节：`{missing[0][:40]}`"
                       f"（共 {len(missing)} 节无入口）",
            })

    # C2（续）：跨文件锚点 `[标题](另一份.md#锚点)` 也必须能落地。
    # 台账主索引整页都是这种链接（按 §N 指到四卷），只查同文件锚点时它是盲区：
    # 卷里的节改了标题、索引没跟着改，点了就是跳到那页顶部，看不出错。
    for name, text in files.items():
        if not name.endswith(".md") or name in REF_WHITELIST:
            continue
        base = Path(name).parent
        for target, anchor in MD_CROSS_ANCHOR_PATTERN.findall(_strip_code(text)):
            resolved = (base / target).as_posix()
            # `a/../b.md` 这类写法先归一化，再回查。
            parts: list[str] = []
            for seg in resolved.split("/"):
                if seg == "..":
                    if parts:
                        parts.pop()
                elif seg not in ("", "."):
                    parts.append(seg)
            resolved = "/".join(parts)
            target_text = files.get(resolved)
            if target_text is None:
                continue  # 文件本身不在包里，交给上面的相对引用检查报
            if anchor in _heading_anchors(target_text):
                continue
            issues.append({
                "id": "C2", "file": name,
                "msg": f"跨文件锚点落不了地：`{target}#{anchor}` 在该文件里没有对应标题",
            })

    # C6：路由表每一行都必须给出可解析的资源，不能只写自然语言。
    rows = _route_rows(sk)
    if rows is None:
        issues.append({"id": "C6", "file": "SKILL.md", "msg": "缺少深入内容路由表"})
    else:
        for row in rows:
            if row and row[0] in {"你要做的事", "要做什么"}:
                continue
            target = row[-1] if row else ""
            refs = set(REF_PATTERN.findall(target))
            if re.search(r"\bCHANGELOG\.md\b", target):
                refs.add("CHANGELOG.md")
            if not refs:
                issues.append({"id": "C6", "file": "SKILL.md", "msg": f"路由行缺少资源：{target}"})
                continue
            for ref in sorted(refs):
                if ref not in files and ("SKILL.md", ref) not in c2_missing:
                    issues.append({"id": "C6", "file": "SKILL.md", "msg": f"路由目标不存在：{ref}"})

    # C6（续）：每个 references 页都必须能从任务分类表找到入口，否则等于死页——
    # 分类表是"该加载哪个文件"的判据，漏一行，那一页就永远不会被读到。
    routing = files.get("references/task-routing.md")
    if routing is None:
        issues.append({
            "id": "C6", "file": "references/task-routing.md", "msg": "缺少任务分类表",
        })
    else:
        for name in sorted(files):
            if not name.startswith("references/") or not name.endswith(".md"):
                continue
            base = Path(name).name
            if base == "task-routing.md" or base in routing:
                continue
            issues.append({
                "id": "C6", "file": "references/task-routing.md",
                "msg": f"参考页无路由入口：{base}",
            })

    for name, text in files.items():
        if not name.endswith((".py", ".json")):
            continue
        for line in text.splitlines():
            if ABS_PATTERN.search(line) and not looks_like_regex(line) and "DEFAULT_ROOT" not in line:
                issues.append({"id": "C3", "file": name, "msg": "写死机器绝对路径"})
                break

    for name in files:
        if len(Path(name).parts) > 2 and not name.startswith(("references/", "scripts/", "evals/", "tests/")):
            issues.append({"id": "C7", "file": name, "msg": "目录层级超过两级"})

    # C7（续）：超过 100 行的参考页必须带目录，否则长文档无法快速定位。
    for name, text in files.items():
        if not name.startswith("references/") or not name.endswith(".md"):
            continue
        if len(text.splitlines()) <= TOC_THRESHOLD or TOC_PATTERN.search(text):
            continue
        issues.append({
            "id": "C7", "file": name,
            "msg": f"超过 {TOC_THRESHOLD} 行但没有目录（## 目录）",
        })

    # C7（续）：`SKILL.md` 是每次加载进上下文的入口，单节过胖会挤掉别的东西。
    for title, size in _section_sizes(files.get("SKILL.md", "")):
        if size > SKILL_SECTION_LIMIT:
            issues.append({
                "id": "C7", "file": "SKILL.md",
                "msg": f"单节超过 {SKILL_SECTION_LIMIT} 字符（{size}）：{title}",
            })

    # C8：工具链与 golden 资产必须随包齐全。
    for name in sorted(REQUIRED_TOOLS):
        if name not in files:
            issues.append({"id": "C8", "file": name, "msg": "工具依赖缺失"})

    # C9：所有 .py 只编译不执行，语法错误即失败。
    #
    # **`SyntaxWarning` 也算失败**（1.147.0）：`compile()` 对非法转义序列只发警告、
    # 不抛异常，于是 `"\\`"` 这种写法一路 PASS。2026-11-29 我自己就写出来过一个
    # （docstring 里的 `\``），跑完 1192 项回归、十一项自检全绿，是手工 `ast.parse`
    # 才发现的。**「能编译」不等于「没问题」**——警告是 Python 在说「这行你写错了，
    # 我现在还容忍」，容忍会在某个版本取消。
    for name, text in files.items():
        if not name.endswith(".py"):
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                compile(text, name, "exec")
            except SyntaxError as error:
                issues.append({
                    "id": "C9", "file": name,
                    "msg": f"语法错误：line {error.lineno}: {error.msg}",
                })
                continue
        for item in caught:
            if issubclass(item.category, SyntaxWarning):
                issues.append({
                    "id": "C9", "file": name,
                    "msg": f"语法警告：line {item.lineno}: {item.message}",
                })

    # C10：golden 夹具必须是可解析的 JSON，且 schema / 哈希字段有效。
    fixture = files.get("tests/golden_gx3_read.json")
    if fixture is None:
        issues.append({"id": "C10", "file": "tests/golden_gx3_read.json", "msg": "golden 夹具缺失"})
    else:
        try:
            data = json.loads(fixture)
            if not isinstance(data, dict) or data.get("schema") != GOLDEN_SCHEMA:
                raise ValueError(f"schema 非 {GOLDEN_SCHEMA}")
            if not re.fullmatch(r"[0-9a-f]{64}", str(data.get("canonical_sha256", ""))):
                raise ValueError("canonical_sha256 缺失或格式错误")
        except Exception as error:
            issues.append({
                "id": "C10", "file": "tests/golden_gx3_read.json",
                "msg": f"golden 夹具无效：{error}",
            })

    # C11：环境事实。`--zip` 模式不查（那时查的是**解包出来的包**，而这台机器
    # 的环境跟包没关系——在别人的机器上验包，不该因为本机没装库就红）。
    if env:
        issues.extend(check_env(root, files, notes=notes))
        # `--probe-mcp`：真去连五个 server，复跑 `MEASURED_MCP_TOOLS`。
        # 默认关闭——它要起五个子进程，`--zip` 模式更不能跑（解包目录里
        # 的 `mcp.json` 指向的是本机配置，跟这个包无关）。
        if probe_mcp:
            issues.extend(probe_mcp_tools(root, notes=probe_notes))
    return issues


def check_zip(path: Path) -> list[dict]:
    issues: list[dict] = []
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as error:
        # 拷了一半 / 下载中断的包：这是**包本身的问题**（C1），不是参数错。
        # 不接住就抛栈，解释器退 1——码碰巧对，但用户看到的是 Python 栈。
        return [{"id": "C1", "file": path.name, "msg": f"不是有效 zip：{error}"}]
    with archive:
        names = [n for n in archive.namelist() if n and not n.endswith("/")]
        tops = {n.split("/")[0] for n in names}
        if len(tops) != 1:
            issues.append({"id": "C1", "file": path.name, "msg": f"zip 顶层目录 {len(tops)} 个：{sorted(tops)}"})
            return issues
        if any("__pycache__" in n or n.endswith(".pyc") for n in names):
            issues.append({"id": "C1", "file": path.name, "msg": "zip 含 __pycache__/.pyc"})
        # 工作区元数据与版本库：`.workbuddy-ai/memory/*.md` 是**宿主的记忆文件**，
        # `.git/` 是版本库，两者都不该进发布包。1.152.39 自己打包演示时就把它
        # 打了进去，而 `check_zip` 一个字都没说——因为 `check()` 遍历时跳这两枝，
        # **跳过 ≠ 检查通过**，只是没人看。
        top_prefix = next(iter(tops)) + "/"
        leaked = sorted({n[len(top_prefix):].split("/")[0] for n in names
                         if n.startswith(top_prefix)
                         and n[len(top_prefix):].split("/")[0] in SKIP_DIRS})
        if leaked:
            issues.append({"id": "C1", "file": path.name,
                           "msg": f"zip 含不该进包的目录：{leaked}"
                                  f"（脚本产物 / 版本库 / 宿主元数据）"})

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            unsafe = False
            for info in archive.infolist():
                target = (base / info.filename).resolve()
                if not target.is_relative_to(base):
                    unsafe = True
                    break
            if unsafe:
                issues.append({"id": "C1", "file": path.name, "msg": "zip 含越界路径"})
                return issues
            archive.extractall(td)
            # `env=False`：包内的 C1–C10 照查，但 C11 查的是**这台机器**的
            # 环境，验别人的包时它不该参与判红。
            issues.extend(check(base / next(iter(tops)), env=False))
    return issues


def _disk_files(root: Path) -> dict[str, Path]:
    """包根下的所有文件（`SKIP_DIRS` 整枝跳过），键是 posix 相对路径。"""
    out: dict[str, Path] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        out[rel.as_posix()] = path
    return out


def compare_with_disk(path: Path, root: Path) -> list[dict]:
    """zip 里的文件与磁盘上的包**逐字节**相同吗。

    ## 为什么单开一个函数

    `check_zip` 验的是结构：顶层目录唯一、没有 `__pycache__`、没有越界路径。
    这些都合法、十一项全绿，**而这个 zip 是修 bug 之前打的**——那种包一样能
    过全部检查。收口时我是靠手工对 `sha256` 才发现「包比工作副本旧」的，
    也就是说：**发布门禁里没有任何一条判据看着「包是不是最新」**。

    这正是 `pitfalls.md` #335 的形态——判据在跑、在报绿，但它看的不是
    用户以为的那件事。

    ## 口径

    * 只比**文件集合**与**文件内容**，不比时间戳/权限/压缩方式（`zipfile`
      写出来本来就不保留 mtime，比它只会红得莫名其妙）。
    * 磁盘多一个文件（忘了打包）、zip 多一个文件（旧版残留）、同名不同内容
      （改了没重打）——三种都算违规，各报各的。
    * 差异超过 5 个就不再逐条列，改成一行「另有 N 个」：门禁要能一眼看完。
    """
    issues: list[dict] = []
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        # 结构问题由 `check_zip` 报，这里不重复喊。
        return issues

    with archive:
        names = [n for n in archive.namelist() if n and not n.endswith("/")]
        if not names:
            return issues
        # 顶层目录：**每个**条目都得在同一棵子树下才算数。只看第一个条目的
        # 第一段是不够的——文件摊在根上时，第一个条目可能是 `scripts/a.py`，
        # 于是 `top` 被认成 `scripts`、`packed` 变成 `{"a.py"}`，比出来一张
        # 「几百个文件都对不上」的假清单（`sorted()` 在 Windows 上按小写排，
        # 目录会排在 `SKILL.md` 前面，所以这种包恰好会踩到）。
        firsts = {n.split("/")[0] for n in names}
        top = next(iter(firsts))
        prefix = top + "/"
        if len(firsts) != 1 or not all(n.startswith(prefix) for n in names):
            # 摊平或多顶层：结构问题归 `check_zip`，这里不比。
            return issues
        packed = {n[len(prefix):]: n for n in names}
        # 两侧用同一套排除规则：磁盘那边 `_disk_files` 跳 `SKIP_DIRS`，
        # zip 这边也得跳。否则打进去的 `.workbuddy-ai/memory/*.md` 会被报成
        # 「zip 里有、磁盘上没有」——**文件明明在盘上，只是被跳过了**，
        # 这种消息比不报还费时间（1.152.39 自己踩到过）。
        packed = {rel: name for rel, name in packed.items()
                  if not any(part in SKIP_DIRS for part in rel.split("/"))}
        disk = _disk_files(root)

        only_zip = sorted(set(packed) - set(disk))
        only_disk = sorted(set(disk) - set(packed))
        different: list[tuple[str, int, int]] = []
        for rel in sorted(set(packed) & set(disk)):
            try:
                data = archive.read(packed[rel])
            except (KeyError, zipfile.BadZipFile):
                continue
            try:
                real = disk[rel].read_bytes()
            except OSError:
                continue
            if data != real:
                different.append((rel, len(data), len(real)))

    for rel, in_zip, on_disk in different[:5]:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"{rel}：zip {in_zip} 字节 / 磁盘 {on_disk} 字节，"
                              f"**内容不同**——包是改之前打的"})
    if len(different) > 5:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"另有 {len(different) - 5} 个文件内容不同"})
    for rel in only_zip[:5]:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"{rel}：**zip 里有、磁盘上没有**（旧版残留或误打包）"})
    if len(only_zip) > 5:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"另有 {len(only_zip) - 5} 个文件只在 zip 里"})
    for rel in only_disk[:5]:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"{rel}：**磁盘上有、zip 里没有**（改了没重打）"})
    if len(only_disk) > 5:
        issues.append({"id": "C1", "file": path.name,
                       "msg": f"另有 {len(only_disk) - 5} 个文件只在磁盘上"})
    return issues


def main() -> int:
    ap = cli_fail.JsonAwareParser()
    ap.add_argument("--zip", help="检查打包后的 zip")
    ap.add_argument(
        "--against", metavar="DIR",
        help="和这个包根目录**逐字节**比对 zip（必须与 --zip 同用）："
             "验「包是不是改之前打的」。只验结构的话，旧包一样全绿")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--probe-mcp", action="store_true",
        help="额外真连五个 MCP，复跑 MEASURED_MCP_TOOLS（慢，默认关闭；"
             "--zip 模式忽略）")
    version_info.add_version_argument(ap, "package_check.py")
    args = ap.parse_args()

    # 探针成功摘要的收集器：跑没跑、连上几个，必须能从输出里看出来。
    # 声明在分支外——`C0`（路径打错）那条路也要能走到下面的打印。
    probe_notes: list[str] = []
    # 「哪条判据没跑成」的收集器（1.152.38）。**和上面那个分开**：一个是
    # 「跑了并且全对」，一个是「压根没跑」，混在一行里就分不清了。
    notes: list[str] = []

    if args.zip and not Path(args.zip).is_file():
        # 原来直接把路径喂给 `zipfile.ZipFile`：文件不存在抛 `FileNotFoundError`
        # 栈，解释器退 1——而契约里 1 是「查出了问题」。于是「路径打错一个字」
        # 被报成「包违规」，用户去查包内容，问题却在命令行上。`C0` 专表示
        # 「没查成」，与 C1–C10 的真实违规分开；退出码 2（参数错）。
        issues = [{"id": "C0", "file": Path(args.zip).name,
                   "msg": f"文件不存在，未检查：{args.zip}"}]
        code = 2
    elif args.against and not args.zip:
        # `--against` 比的是「zip 与磁盘」，没有 zip 就没得比。默默忽略它
        # 等于让用户以为比过了。
        issues = [{"id": "C0", "file": Path(args.against).name,
                   "msg": "--against 必须和 --zip 一起用（它比的是 zip 与磁盘）"}]
        code = 2
    elif args.against and not (Path(args.against) / "SKILL.md").is_file():
        # 目录打错一个字，逐字节比会报出「几百个文件都对不上」——那看起来像
        # 包坏了。宁可退 2 说「没比成」，也不要给一份假的不一致清单。
        issues = [{"id": "C0", "file": Path(args.against).name,
                   "msg": f"不像包根目录（里面没有 SKILL.md），没比对：{args.against}"}]
        code = 2
    else:
        issues = (check_zip(Path(args.zip)) if args.zip
                  else check(PKG, probe_mcp=args.probe_mcp,
                             probe_notes=probe_notes, notes=notes))
        if args.zip and args.against:
            issues.extend(compare_with_disk(Path(args.zip), Path(args.against)))
        elif args.zip:
            # 结构全绿 ≠ 包是新的。不说这句的话，「只验结构」和「验了新旧」
            # 在输出上完全一样——都是 `PASS：十一项合规自检全部通过`。
            notes.append(
                "zip 只验了结构，**没和磁盘比**：比工作副本旧的包同样全绿——"
                "收口时加 `--against <包根目录>`")
        if args.zip and args.probe_mcp:
            # 说了不做比默默不做强：`--zip` 验的是解包出来的包，探针连的是**本机**
            # 那五个 server，两者无关。用户以为跑了实测、实际没跑，是最坏的。
            issues.append({
                "id": WARN_ID, "level": "warn", "file": Path(args.zip).name,
                "msg": "--probe-mcp 在 --zip 模式下不生效（验包不验本机环境），已跳过实测",
            })
        # 提示级（`level="warn"`，目前只有 W11）**不进退出码**：它是本机环境漂移，
        # 不是包的错。混进 1 的代价是「干净机器永远红」，红灯多了就没人看。
        code = 1 if any(i.get("level") != "warn" for i in issues) else 0

    errors = [i for i in issues if i.get("level") != "warn"]
    warnings = [i for i in issues if i.get("level") == "warn"]

    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        if errors:
            print(f"FAIL：{len(errors)} 项违规")
            for i in errors:
                print(f"  [{i['id']}] {i['file']}: {i['msg']}")
        else:
            print("PASS：十一项合规自检全部通过")
        if probe_notes:
            # 「跑了并且全对」必须说出来。不说的话，这一行 PASS 和「探针压根没跑」
            # 长得一模一样，唯一的区别在耗时上——而耗时不会留在输出里。
            print("MCP：探针实测与常量一致 —— " + " / ".join(probe_notes))
        # 「没跑成」也要说出来，理由同上一条（`pitfalls.md` #332 就是这个坑）。
        for line in notes:
            print(f"注意：{line}")
        if warnings:
            print(f"WARN：{len(warnings)} 条提示（不影响退出码）")
            for i in warnings:
                print(f"  [{i['id']}] {i['file']}: {i['msg']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
