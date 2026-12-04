# 更新日志

遵循语义化版本，格式参考 Keep a Changelog。

## [1.152.48] — 2026-12-01

### 精简分发包 + frontmatter 示例按平台规则裁剪

WorkBuddy 上传实测卡了两关，两关都不是包本身的质量问题，是平台规则：

1. **解压后总大小 ≤ 3 MB**（3,145,728 B）。本包解压总量 4,689,753 B，超 1.54 MB。
   平台报的 3,145,756 B 是「解压到第 N 个文件时累计越线」的值——**按 zip 大小压没用**，
   必须真减重。做法（`工作/build_dist.py`，可复现）：只裁开发门禁，不碰本体——
   - 保留 `references/` 28 个、`scripts/` 23 个（技能干活的本体，一个不动）；
   - 裁掉 `evals/` 里 6 个大型测试模块 + `run_judge_mutation.py`（1.14 MB，发布自检用）；
   - `CHANGELOG.md` 932 KB → 104 KB（留最近 25 节，其余指向开发落点）。
   结果解压总量 **2,676,094 B**，余量 470 KB。

   **关键：裁文件必须同时改文档。** 本包 `package_check.py` 的 C4 是拿 `evals/` 现场
   算回归项数的，C2 查引用是否存在——只删不改，包会自相矛盾（正是 `pitfalls.md` #336
   那个坑：门禁验的是「包里有没有违规」，没人验「包里是不是磁盘上那份」）。所以精简是
   **构建步骤**：先裁，再把受影响的 5 处数字声明与 5 处悬空引用改成裁剪后的真值。
   首轮构建报 15 项违规，逐项修到 PASS。

2. **`examples_zh` 最多 3 条，且必须与 `examples_en` 条数一致**。原来 7 条中文 / 2 条英文，
   平台直接拒收。现两边各 3 条、一一对应，覆盖排查类（高速计数器）/ 通信类（MC 协议端口）/
   工程类（gx3-mcp 读程序）——正好对应路由表三个入口。

### 门禁

精简包解压后单独跑：`package_check.py` 十一项 PASS ｜ `run_golden.py` 17 OK ｜
`test_mitsubishi_mcp_cli.py` 11 OK ｜ `run_evals.py` 43/43 ｜ 冒烟真读 `通信.gx3`
（FX5U-32MR/ES，块 4）、`manual_index.py --list`（97 本）、`mitsubishi_mcp_cli.py gx3-tools`
（`ok:true, tool_count 15`）全通过。开发落点仍保留完整 1337 项回归。

## [1.152.47] — 2026-12-01

### 双落点表述 + 导出 WorkBuddy 可上传的技能包

- 「本机环境」由「DSH 安装」单一落点改成**双落点表**：WorkBuddy 个人技能 `C:\Users\Administrator\.workbuddy-ai\skills\mitsubishi-plc-learning`、DSH 工作区技能 `D:\DeepSeek\Mitsubishi\.dsh\skills\mitsubishi-plc-learning`，加母本回退点一行；并写明「改哪边都要同步另一边」。
- MCP 那条口径补上两边的差别：DSH 侧 `mcp.json` 在技能目录上一级（W11 真查）；WorkBuddy 侧按约定应是 `C:\Users\Administrator\.workbuddy-ai\mcp.json`，**本机没有这个文件**，所以从 WorkBuddy 装的那份跑自检时 W11 标「没查」——不是包坏了。
- 门禁基线同步这一差别。
- 导出可上传包 `mitsubishi-plc-learning-v1.152.47.zip`（单顶层目录 `mitsubishi-plc-learning/`，73 个文件，剔除 `__pycache__`/`*.pyc`，**不含 `_user_meta.json`**——那是 WorkBuddy 导入时自己写的）；包体解压后单独跑过十一项自检与 golden。

## [1.152.46] — 2026-11-30

### 技能改成工作区级安装：只在 `D:\DeepSeek\Mitsubishi` 的会话加载

- 用户要求（2026-11-30，原话「三菱的技能只在当前工作区的对话才会加载」）：跟 bridge 里 `tia-plc` 一个做法——装在工作区的 `.dsh\skills\` 下，不装 `%USERPROFILE%\.dsh\skills\`。
- 落点变更：`C:\Users\Administrator\.dsh\skills\mitsubishi-plc-learning` → **`D:\DeepSeek\Mitsubishi\.dsh\skills\mitsubishi-plc-learning`**（73 文件）；`mcp.json` 同步搬到 `D:\DeepSeek\Mitsubishi\.dsh\skills\mcp.json`（1951 B）——W11 按「技能目录的上一级」找，搬完仍然真查，不退回「没查」。
- 为什么必须搬：`~/.dsh/skills` 是**用户级**，任何工作区的会话都会看到这个技能；`.dsh\skills` 是**工作区级**，只有 cwd 在该目录时才加载。放在用户级等于「在 TIA 工程里也给人推荐 GX Works」，是错的。
- `SKILL.md` 四处口径同步：安装目录那一行改成工作区级并写明「放用户级是错的」；MCP 通道现状与门禁基线里的 `mcp.json` 路径改成工作区级；「原生挂载 vs 包内 `mcp.json`」的措辞不再指向 `~/.dsh/skills`；能力表那行改「工作区级 `mcp.json` 已配」。
- 工作区规矩跟着落一份：`D:\DeepSeek\Mitsubishi\AGENTS.md`（本工作区专用，写明技能路径、MCP 现状、产物目录、仿真/出图/梯形图口径），别的目录不会读到。
- 回滚：把 `.dsh\skills\mitsubishi-plc-learning` 与 `.dsh\skills\mcp.json` 搬回 `C:\Users\Administrator\.dsh\skills\`，并把 `SKILL.md` 里的路径改回用户级。

## [1.152.45] — 2026-11-30

### 补上 `gxworks-agent`（五个 MCP server 全齐），`multi-plc` 工具数回到 55

- `gxworks-agent` 落地：官方预编译包 `GXWorks-Agent-MCP-windows-x64.zip`（389,053,389 B，`v0.4.4-20261129`，AGPL-3.0，1200 个文件）。**该 zip 顶层多一层 `GXWorks-Agent-MCP/`，解压时要剥掉**，`gxworks-agent-mcp.exe`（19.7 MB）才会落在 `C:\Users\Administrator\.workbuddy-ai\mcp-servers\gxworks-agent-bundle\` 根上——`mcp.json` 里配的就是这个路径，不剥这层会指向不存在的 exe。GitHub 直连约 50 KB/s，389 MB 基本下不动，最后由用户手动下载。
- 实测：`mitsubishi_mcp_cli.py agent-check` → `ok:true, tool_count 53, mode local, approval ask`；`agent-smoke` → `tool_count 54`，`st_frontend: {ok: true, syntax: "passed", frontend: "tree-sitter-iec61131-3-st@00e24f50…"}`。
- `multi-plc` 后端从 `gxworks2-mcp` 换成 `gxworks-agent`（`config.local.json` 的 `backends.gxworks2.command` → `gxworks-agent-mcp.exe`，`args --local --workspace …/mcp-state/gxworks-agent/workspace --state-dir …/state --approval-mode ask`）：`--check` 报 `running / tools_exposed 54`，`multiplc-tools` → **55** 工具。
- **修正 1.152.44 的一条口径**：那版把 `MEASURED_MCP_TOOLS["multi-plc"]` 写死成 `{52}` 并声称「52 才是本机事实」——错在把「后端配置」当成了「包的事实」。现改为 `{52, 55}`：后端指 `gxworks2-mcp`（51 + 路由器 1）得 52，指 `gxworks-agent`（54 + 1）得 55，两者都是本机可能状态；文档统一写成「55，后端是 agent」，并在括号里注明换回去是 52。
- 依赖闸 `optional["gxworks-agent-st-frontend"]` 由 false → **true**：ST 的**语法项**现在可以说 passed；**语义项与 `native_compile` 仍是 unverified**，两者不可混说（`SKILL.md` 依赖闸那条已按此改写）。
- `SKILL.md` 同步五处：开篇「MCP 通道现状」改五个全绿（15 / 7 / 51 / 53(54) / 55）+ bundle 解压要点；依赖闸改 true；门禁基线改 **0 条 W11**；「重装落点」补 agent 包来源与剥层；能力表「5 个 launcher 全部在位」；漂移段改 15 / 51 / 55。`references/gx3-and-tools.md`、`references/tool-limitations.md` 的 multi-plc 数字同步回 55。
- 回滚点：`D:\DeepSeek\Mitsubishi\工作\backup_before_dsh_patch\config.local.json.pre-bak`（路由器配置改前的副本）；补丁脚本 `D:\DeepSeek\Mitsubishi\工作\bump_15245.py`。

### 门禁

- `scripts/package_check.py` → **PASS 十一项，0 条 W11**（五个 launcher 全部在位）。
- `--probe-mcp` → 探针实测与常量一致：gx3 15 / gxworks3 7 / gxworks2 51 / gxworks-agent 53 / multi-plc 55。
- `tests/run_golden.py` 17 OK；`evals/` 八文件合计 **2674 tests OK**（skipped 2）；`run_evals.py` **43/43**；`run_judge_mutation.py` **99/99**。
- 踩坑记录：`python -m unittest discover -s evals` 报 `Start directory is not importable`（`evals/` 故意没有 `__init__.py`），逐文件跑才对。

## [1.152.44] — 2026-11-30

### 装上用户级 `mcp.json`，把四个 MCP server 补回盘上

- `C:\Users\Administrator\.dsh\skills\mcp.json` 已落地（1951 B，6 个 stdio server：smart200 / gx3 / gxworks3 / gxworks-agent / gxworks2 / multi-plc）。此前 DSH 技能目录没有这个文件，`package_check.py` 的 W11 只能标「没查」——现在 W11 真查，缺件会逐条点名。
- 当天 `.workbuddy-ai\mcp-servers\` 下 `gx3-mcp` / `gxworks2-mcp` / `multi-plc-agent` 三个目录是空壳（源码与 `.venv` 都没了），只有 `gxworks3-mcp-bridge` 与 `Smart200MCP` 有内容。按下面的落点逐个重装并实测：
  - `gx3-mcp`：`git clone`（`0c74f502039efbfab0d8a1742111ecb33e698f9c`，MIT）+ `python -m venv .venv` + `pip install "mcp>=2"`（mcp 2.3.0）→ `gx3-tools` **15** 工具。
  - `gxworks2-mcp`：codeload tar 包（`Links2008/gxworks2-mcp` main，MIT，0.2.0）+ `pip install -e ".[ui,native]"`（mcp 2.3.0 / pywinauto 0.6.9 / pywin32 312）→ `gxworks2-tools` **51** 工具。
  - `multi-plc-agent`：codeload tar 包（`Wayan123/multi-plc-agent` main，Apache-2.0，0.5.0，核心只依赖标准库）+ `pip install .` + 自建 `config.local.json`（只开 `gxworks2` 后端，后端命令指向上面那个 `gxworks2-mcp` 的 venv）→ `multiplc-tools` **52** 工具、`--check` 报 `running`。
  - `gxworks3-mcp-bridge` 与 `Smart200MCP` 本就在位，未动。
- **仍缺**：`gxworks-agent`。上游（`Arienax/gxworks-agent`，AGPL-3.0）只发预编译包，`v0.4.4-20261129` 的 `GXWorks-Agent-MCP-windows-x64.zip` 有 **389 MB**，2026-11-30 实测只有 ~50 KB/s（预计 2 小时），当天没取完。所以 W11 会一直点名这一个：这是真话，不是包坏了。

### 修正：`multi-plc` 的工具数常量从 55 回到 52

- 2026-11-29 那次实测的 55，是拿 `gxworks-agent`（54 工具）当后端算出来的（54 + 路由器自己的 `list_plc_backends` = 55）。当天 `gxworks-agent` 不在，后端换成 `gxworks2-mcp`（51 工具）后实测就是 **1 + 51 = 52**。
- 按「常量只能靠跑出来」的规矩，先跑 `mitsubishi_mcp_cli.py multiplc-tools` 拿到 52，再改 `package_check.py` 的 `MEASURED_MCP_TOOLS["multi-plc"] = {52}`，最后才改文档（`SKILL.md` 工具表、`references/gx3-and-tools.md` 两处、`references/tool-limitations.md` 一处）——顺序反了就是 C11 要抓的那类漂移。
- 三处文档都写清了 52 与 55 的差别在哪（后端不同），不留一个孤零零的数字让人猜。

### 修正：`SKILL.md` 的「MCP 通道现状」等四条改成当天事实

- 「MCP 通道现状」原写「只有 `gxworks3` 在位，其余四个缺件」。现改成实测四绿一缺（gx3 15 / gxworks3 7 / gxworks2 51 / multi-plc 52，`gxworks-agent` 缺件），并保留「说已挂载之前先跑 CLI」这条纪律。
- 「门禁基线」原写 `mcp.json` 不在所以 W11 标「没查」。现改成 W11 真查、只报 `gxworks-agent` 一条缺件；并补一行 `--probe-mcp` 的用法与预期输出。
- 第三方 MCP 能力表「launcher 在位」改为「5 个里 4 个在位（agent 缺件）」；漂移段落补上当天补回三个 server 的过程，明确「一周内漂移两次」。
- 新增「重装落点（本次实测可复用）」一条：三个 server 的确切装法 + 两个踩坑（GitHub 直连常 `Connection was reset` 要用 codeload；MSYS `tar` 解中文文件名报 `Invalid empty pathname` 要用 python `tarfile`）。下次再被清掉，照这条抄即可，不必重新摸索。

### 门禁

- `scripts/package_check.py`：十一项 **PASS**，W11 只报 `gxworks-agent`（预期）。`--probe-mcp` 真连四个 server：**「MCP：探针实测与常量一致 —— gx3 15 / gxworks3 7 / gxworks2 51 / multi-plc 52」**，第五个（agent）连不上，按设计只记 W11 不判红。
- `tests/run_golden.py` 17 OK；`evals/` 全量 **2674 tests OK**（2 skip）；`run_evals.py` 触发词 43/43；`run_judge_mutation.py` **99/99**。
- `SKILL.md` 本轮多了一条带路径的行内引用，`InlineReferenceTests` 的处数从「284 处（185 带前缀 + 99 裸名）」同步成「285 处（186 带前缀 + 99 裸名）」，`JudgeMutationCaseTests` 的两条变异锚点（改数、删句）跟着改——**文档一改，判据注释与变异锚点必须同轮改**，否则 `test_stated_counts_match_today` 会红。
- `multi-plc` 常量这一改，`--probe-mcp` 才有了咬合点：不加这一行，52 与 55 谁对没人知道。

## [1.152.43] — 2026-11-30

### 新增：DSH 安装副本的「本机环境」章节

- 本包复制进 DSH 技能目录 `C:\Users\Administrator\.dsh\skills\mitsubishi-plc-learning`（剔除 `__pycache__`，73 个文件），由 DSH 按目录名发现。安装副本在 `SKILL.md` 正文开头新增「本机环境（DSH 安装 · 2026-11-30 实测）」，把当天现场实测写进入口页：安装目录与母本回退点、Python 3.13.17 路径、资料库 `D:/PLC/GXwrok` 计数（23 个 `.gx3`、13 份 DOCX、PDF 0 份）、GX Works3/2 与 GX Simulator3 路径、`GXW3Call.dll`（x86 / 6 coclass）、e-Manual 手册库 97 本。
- 同节写清四条**会变**的口径，免得下次照着旧结论说话：MCP 只有 `gxworks3` 在位（其余四个 launcher 缺件，默认走离线容器）、`gxworks-agent-st-frontend` 为 false 所以 ST 语法项也不能说 passed、三个协议库现场 false 不能 import、所有 CLI 先 `PYTHONIOENCODING=utf-8`。
- 与 DSH 全局规矩衔接：产物落 `D:\DeepSeek\<项目>\交付` 与 `工作`，不往资料库写文件；程序交付优先梯形图；默认不出图；仿真程序由用户自己启动。
- **报告口径**：结论的写法指向 `D:\PLC\PLC技能\工程认知与行动总纲_记忆版.txt`（八心法、证据三态、A–F 分级、七列报告），划清「总纲管怎么说、本包管三菱的事实是什么」，事实一律以本包脚本的现场输出为准。

### 修正：两处过期的一手状态断言

- `SKILL.md:135`（ST 前端可用性）原写「依赖闸 `optional["gxworks-agent-st-frontend"]` 现为 True」。2026-11-30 实测为 false（`gxworks-agent-bundle` 缺件）。这正是「把环境状态写进规范正文」的老毛病：换机或重装后没人守，文档会自动变成假话。现在改成引用现场 `check_mitsubishi_tools.py --json` 的结果，并明说本机不可声明语法通过。
- `SKILL.md:176`（MCP launcher 在位性）原写「2026-11-29 …已全部重装并逐个实测」。2026-11-30 复测只剩 `gxworks3` 一个在位（`gx3` / `gxworks-agent` / `gxworks2` / `multi-plc` 缺件）。改成记录漂移事实并重申「每次都先跑 CLI 再说话」，不再留「已全部修好」这种会过期的完成态断言。

### 门禁

- 安装副本 `scripts/package_check.py`：十一项 PASS。`~/.dsh/skills/` 下没有包的上一级 `mcp.json`，W11 明确标「没查」（不是静默通过）；复核 launcher 请回母本目录跑。
- 新增一节带了一条 `references/communication.md` 行内引用，`InlineReferenceTests.MIN_REFS` 注释里的处数随之从「283 处（184 带前缀 + 99 裸名）」更新为「284 处（185 带前缀 + 99 裸名）」，`JudgeMutationCaseTests` 的两条变异锚点（改数、删句）同步改成新原文——这是判据自己守自己，改文档后必须一起动，否则回归会红。
- `tests/run_golden.py` 17 tests OK；`evals/` 七个测试文件（`test_mitsubishi_mcp_cli` 1337 / `test_review` 465 / `test_cli_protocol` 112 / `test_package_check` 187 / `test_parsers` 146 / `test_open_interface` 80 / `test_claims` 11）全部 OK；`run_evals.py` 触发词 43/43；`evals/run_judge_mutation.py` 99/99（每条变异都被对应判据咬住）。

## [1.152.42] — 2026-11-30

### 门禁自己的正则认不出「一百零一」

`package_check.py` 的 C2 校验两件事：正文里的 `§N` 指不指得到真小节、目录锚点落不落得地。
它用两条正则取编号：

```python
SECTION_PATTERN = re.compile(r"^##\s+([一二三四五六七八九十百]+)、", re.M)
ANCHOR_PATTERN  = re.compile(r"§\s*([一二三四五六七八九十百]+)")
```

字符类里**没有 `零` 和 `〇`**。于是 `## 一百零一、` 整条标题匹配不上——C2 眼里那一节根本
不存在；而 `§一百零一` 会被截成 `§一百`，去和一个叫「一百」的节对账。本机四卷证据里
101–109 共 9 节，从这条判据加进来起一直在盲区：它们既不被要求进目录，正文引它们也只会
撞出「章节锚点不存在」。

**怎么发现的**：不是读代码读出来的，是试图给证据卷重排编号时撞出来的——重排把引用推到
`§一百零二`，C2 立刻报红，而报的锚点是 `§一百`。判据说「这个锚点不存在」，实际不存在的是
它自己的字符类。

修法：两条正则都补 `零〇`。修完 130 节全部可见，C2 对四卷仍 PASS——说明原先不是「碰巧
没错」，是「那 9 节没被查」。同类的账还有一笔：`evidence-2026-11-27.md` 里 5 个 `##` 级
标题（`一、IO 分配表`／`二、内部软元件清单`／`三、审查发现`／`四、程序结构`／`六、中断配置`）
其实是某节内部的报告小节，被写成了二级标题——那卷 `##` 计数是 50 而索引写 45，多出来的
5 个还占用了已经用掉的编号。降到 `###` 后回到 45。

### 锚点算法把下划线当成了强调符

`_github_anchor()` 里有这一行：`text = re.sub(r"[`*_]", "", text)`，把 `_` 和反引号、
星号一起当 Markdown 强调符剥掉。**GitHub 不这么算**：它的 slug 规则是 `[^\w\- ]` 一律删，
而 `\w` 含下划线——`_DC.db` 算出来是 `_dcdb`，不是 `dcdb`。

于是「软元件注释：`_DC.db` 里藏着 2935 行注释」那节的目录链接，在 GitHub 上点得动、在门禁
里落不了地；索引页那条跨卷链接同理。**门禁报「目录链接落不了地」没说错，错的是它自己的
算法。** 修法：从字符类里去掉 `_`。全库只有这 1 节标题带下划线，受影响的是 2 条链接
（卷内目录 1 + 索引跨卷 1），不是原先估的「130 条」。

### 证据卷编号：查过之后决定**不重排**

`evidence-ledger.md` 的分工表写着 28 卷是「两段」（§57–§95，再 §126–§130），而 §96–§125
在 `evidence-undated.md`。按卷读出来是 1…95 → 126…130 → 96…125，`§96` 不在 `§95` 后面，
看着像错号。

**实际不是。** 原编号按**工作先后**排：undated 那 30 节记的是 1.96–1.102 期间的活儿，确实
早于 28 卷尾那批 1.15x 的手册表工作。按卷顺序重排（28 卷尾→§96–100、undated→§101–130）
会把 1.96 排到 1.15x 之后——**那是把时间线倒过来**，还会让本日志里 6 处历史引用
（`§一百二十七` 等）全部失效。

所以这轮做的是把话说清，不是把号改顺：`evidence-ledger.md` 的「四卷分工」加了一段编号
走向图，明说「号大的不一定在同一卷」、找节一律走目录。**能靠一句说明解决的歧义，不值得
用 35 个标题 + 40 条锚点的改动去换。**（该方案曾完整实现并验证过 1–130 严格连续，随后
整体回退——见本节。）

### 参考页与 1.152.41 基线合并

上一轮梳理做在 1.152.31 的工作副本上，而发布基线已到 1.152.41（36 个文件不同）。这轮以
zip 里的 1.152.41 为骨架，把上一轮的重排成果逐份套回去，只吸收上游增量：

| 文件 | 上游增量 |
|---|---|
| `tools.md` | 9 处：`scan_library` 双通道、`diag_timeline` 覆盖边界、`trace_signal` 参数驱动、`read_project` 的 `from` 字段、W11 双候选路径与逐条修法、`check_mitsubishi_tools` 输出分两截、DLL 路径必须 `resolve()`、项数 1262→1337 / 68→70 / 87→99 |
| `communication.md` | SLMP「默认无认证」+ 远程口令 / IP 过滤器 |
| `headless-cli.md`、`tool-limitations.md` | 同一处 SLMP 口径 |
| `gx3-and-tools.md` | 回归项数 1262→1337 |
| `manual-library.md` | 跨行断开的行内代码收回一行 |
| `pitfalls.md`、`open-interface.md`、`library-index.md`、`library-instructions.md` | 直接取基线（上一轮没动过 / 是脚本产物） |

合并后 `_factdiff` 记号零丢失；两份生成页与 `scan_library.py` / `scan_instructions.py` 的
现场输出逐字一致（各差一个末尾空行）。**回归 1337 项 OK、golden 17 项 OK、十一项自检 PASS。**

## [1.152.41] — 2026-11-30

### 两个工具对「能不能读工程」各给一个答案，而它们不一致

`check_mitsubishi_tools.py` 的最后一行是：

```
结论：可用（至少有 GX Works）
```

它回答的是「本机装没装 GX Works」。用户真正要问的是「**能不能读 .gx3**」——那要走
MCP（五个 server）或者离线容器通道。同一个时刻，`package_check.py` 说：

```
WARN：4 条提示（不影响退出码）
  [W11] … MCP server `gx3` 的 launcher 不存在 …
```

**一个说「可用」，一个说四条缺件。** 用户按「可用」去读，撞墙；撞完回来看第二个工具，
才发现读工程的通道缺了五分之四。两个工具都对，但**它们回答的不是同一个问题**，
而屏幕上没有一句话说明这一点。

修法不是让哪个工具闭嘴，是让结论句**只说它真正证明的事**：

```
  读 .gx3 的通道    : MCP 1/5 在位（gxworks3-mcp-bridge）；缺 gx3-mcp、gxworks-agent、
                      gxworks2-mcp、multi-plc-agent（逐条修法见 `package_check.py` 的 W11）｜离线容器 可用

结论：GX Works 在位——这一句只说「能不能开工程」；「能不能读 .gx3」看上一行通道。
```

`--json` 同步加 `channels`（`mcp_present` / `mcp_missing` / `offline_container`），
机器调用方不用再靠 `usable` 猜。判据：`channel_state()` 是纯函数，
`ChannelStateTests` 六条用例不碰真环境。

### 同一处还有一个「只说约束不说做法」

```
DLL 架构 / 宿主    : x86 / Python 64 位（不匹配：调用需同架构宿主）
```

不匹配说对了，可下一步呢？`gxw3_open_probe32.py` 就是为这条路写的，而它没被提到。
现在后面跟一行：

```
→ 用 x86 宿主跑 `scripts/gxw3_open_probe32.py`（本机 `tools/py32/python.exe`），64 位调不动
```

这是 #337 的同一个形状：**诊断的最后一句必须回答「下一步做什么」**。同一天里
第二次撞到，所以这次把它做成了纯函数（`arch_advice`），可以单独测、单独变异。

### 联网

查了 GX Works3 版本与工程格式的新消息：只有社区/百科级线索（「2026 年 1 月更新至
1.123D」），**E 级，不进正文**——本包的版本事实只认本机注册表与 e-Manual。
SLMP/MC 协议侧无新一手材料。本轮没有可落地的外部结论。

### 门禁

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` + `注意：W11 没查…` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1337 tests in 204.206s` / `OK (skipped=1)` |
| 全量回归（32 位） | `tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1337 tests in 219.454s` / `OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.003s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0 ｜ 跳过 0（共 27 项）` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 99 ｜ 失败 0（共 99 条）` |
| 环境体检（真机） | `python -B scripts/check_mitsubishi_tools.py` | `MCP 1/5 在位` + `→ 用 x86 宿主跑 …` |

## [1.152.40] — 2026-11-30

### 缺件提示只报现象，不报修法——而修法是一行解压

`~/.workbuddy-ai/mcp-servers/gxworks3-mcp-bridge.zip` 在盘上躺了四天。它里面
`bin/Release/net10.0-windows/GXWorks3Bridge.exe` 正是 `mcp.json` 找的那个文件，
只是从来没人解压过。W11 每天照报：

```
[W11] mcp.json: MCP server `gxworks3` 的 launcher 不存在：…/gxworks3-mcp-bridge/bin/Release/net10.0-windows/GXWorks3Bridge.exe
```

**报的是现象，读到的人不知道该去哪找。** 而实际修法是 `unzip` 一次，三十秒。

现在每条 W11 后面跟一句：按 launcher 路径里 `mcp-servers/` 之后的相对路径，
去同目录的 `*.zip` 里找同名条目——

```
…（文档说已配置；`mitsubishi_mcp_cli.py` 会报「缺件」）。盘上的
`gxworks3-mcp-bridge.zip` 里有 `gxworks3-mcp-bridge-main/bin/Release/net10.0-windows/GXWorks3Bridge.exe`
——解压到 `…\mcp-servers\gxworks3-mcp-bridge` 就能补上（只解压，不用重装）
```

找不到也要**明说**「盘上没有能补它的包」，否则「没找到」又和「没找」长得一样
（同 #335 那条的老毛病）。

### 解压之后：这个通道四天来第一次活过来

按提示解压（118 个文件，只解压、不启动、不改 `mcp.json`），W11 从 **5 条降到 4 条**，
然后真连了一次：

```
$ python -B scripts/mitsubishi_mcp_cli.py bridge-tools
{"ok": true, "server": "GXWorks3Bridge", "protocol_version": "2025-06-18",
 "tool_count": 7, "tools": ["attach_and_list_pous", "compile_and_get_errors", …]}
```

`tool_count: 7` 与 `MEASURED_MCP_TOOLS["gxworks3"] = {7}` 一致——**这条常量第一次
拿到活体证据**（此前只有 2026-11-29 的一次人工实跑记录）。剩下 4 个 server
（`gx3` / `gxworks-agent` / `gxworks2` / `multi-plc`）盘上没有任何能补的包，
W11 现在会照实说「要重新装」。

### 变异锚点只用单行：跨行 `\n` 在这套工具链里被改写坏过两次

第 96 条变异（「缺件提示永远说没有能补的包」）第一版原文是两行带 `\n` 的字符串，
写进文件后变成字面量 `//n`，命中 0 次、`JudgeMutationCaseTests` 当场报
「原文命中 0 次」。这已经是同一台机器上第二次（1.152.38 那次是 `//n` 混进
`package_check.py`）。

**所以规矩改成：变异原文只用一行。** 一行足以唯一定位（`        if hits:` 全文件
只出现一次），而跨行字符串每次都要跟工具链的转义搏斗一次，赢两次不算赢。

### 其余

* `pitfalls.md` 新增 **#337**：诊断只说「是什么坏了」、不说「下一步做什么」——
  报错文本的价值等于它替用户省掉的搜索次数。
* 新增 5 条用例（`PackageCheckTests` 的「缺件要说怎么补」一组 4 条：找到补丁 /
  没有补丁 / 路径不在 `mcp-servers/` 下 / zip 坏了不拖崩提示；另加 1 条
  「探针失败归属」）；
  判据变异加到 97 条（新增「缺件提示永远说没有能补的包」「探针把锅挂回 mcp.json」）。
* `SKILL.md` 第 12 条、`references/tools.md`、`scripts/README.md` 三处同步修法说明。

### 顺手发现：探针连不上时，锅挂在了 `mcp.json` 头上

`--probe-mcp` 第一次真跑出成功行之后，剩下四条都是这样：

```
[W11] mcp.json: 探针连不上 `gx3`（gx3-tools）：缺件：python.exe——该 server 的常量未复跑
```

**探针根本没读 `mcp.json`。** 它跑的是 `mitsubishi_mcp_cli.py all`，那五个 launcher
路径是**脚本里的常量**（`GX3_PY` / `BRIDGE_EXE` / `AGENT_BUNDLE_EXE` / `GXWORKS2_PY` /
`MULTIPLC_EXE`）。读者照着 `[W11] mcp.json:` 去查配置，很可能发现配置完全正确——
错的是常量。**两处各存一份路径，而没有任何判据比对它们**，所以至少要说清是谁在说话。

改成 `file: scripts/mitsubishi_mcp_cli.py`，消息里加一句「探针走的是脚本里的路径常量，
不是 mcp.json（两处各存一份，改一边不生效）」；注释里「`agent-check` 是 `mcp.json`
里配的 `--local` 模式」也一并改成「CLI 自己按 `--local` 起」——同一个含混，只是长在注释里。

> 两处路径的**比对**没做：`mcp.json` 不在包里，做不成判据。真要收口，得让
> `mitsubishi_mcp_cli.py` 从 `mcp.json` 读路径（一处事实源），而不是各存一份——
> 那是接口改动，不在补丁位范围内，留作候选。

### 门禁

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` + `注意：W11 没查…` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1331 tests in 189.530s` / `OK (skipped=1)` |
| 全量回归（32 位） | `tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1331 tests in 206.442s` / `OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0 ｜ 跳过 0（共 27 项）` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 97 ｜ 失败 0（共 97 条）` |
| W11 在真配置上 | `check_mcp_launchers(…, config=Desktop/mcp.json)` | `4 条`（解压前 5 条） |
| gxworks3 活体 | `mitsubishi_mcp_cli.py bridge-tools` | `tool_count: 7`，与常量一致 |

## [1.152.39] — 2026-11-30

### 发布门禁里没有一条判据看着「包是不是最新的」

收口 1.152.38 时，`--zip` 报 `PASS：十一项合规自检全部通过`，而我手里的包是
**改完 `E1.401298e-45` 之前打的**——结构全合法：顶层目录唯一、没有 `__pycache__`、
没有越界路径。十一项看的是「包里有没有违规」，**没有一项看「包里是不是磁盘上那份」**。

那次是我手工逐个 `sha256` 比出来的，不是判据报的。也就是说：**同一类错误会
再发生，而下一次没人手工比。**

补 `--against <包根目录>`：把 zip 里每个文件与磁盘同名文件逐字节比，三种差异各报各的——

| 现象 | 说明 |
|---|---|
| 同名、内容不同 | 改了没重打（最常见） |
| 只在 zip 里 | 旧版残留，或误打包 |
| 只在磁盘上 | 忘了打包 |

```
$ python -B scripts/package_check.py --zip v1.152.39.zip --against .
PASS：十一项合规自检全部通过
```

在包里那一份的 `references/tools.md` 末尾加一个换行（磁盘 31764 字节，包内还是 31762）：

```
$ python -B scripts/package_check.py --zip v1.152.39.zip --against .
FAIL：1 项违规
  [C1] v1.152.39.zip: references/tools.md：zip 31762 字节 / 磁盘 31764 字节，**内容不同**——包是改之前打的
```

只比文件集合与内容，**不比时间戳/权限/压缩方式**：`zipfile` 写出来本来就不保留
有意义的 mtime，比它只会红得莫名其妙。

### 打包时踩到的第二个洞：zip 里多出 28 个文件

第一次做这个演示，我的打包循环没跳 `.workbuddy-ai/`，于是包里带了
`.workbuddy-ai/memory/2026-11-29.md` 和一份自动化定义的 `memory.md`。而
`check_zip` **一个字都没说**——因为 `check()` 遍历时会跳过 `SKIP_DIRS` 那几枝
（`__pycache__` / `.git` / `.workbuddy-ai`），**跳过不等于检查通过**，只是没人看。
`__pycache__`/`.pyc` 倒是有专门一条判据，另外两枝没有。

补上之后打正式包，`--against` 又当场报出第二条：

```
FAIL：2 项违规
  [C1] …v1.152.39.zip: zip 含不该进包的目录：['work']（脚本产物 / 版本库 / 宿主元数据）
  [C1] …v1.152.39.zip: scripts/package_check.py：zip 80872 字节 / 磁盘 81510 字节，**内容不同**——包是改之前打的
```

`work/` 是**脚本自己的产物目录**（`--xml-dir work/xml`、`cross_validate --out
work/cross.json`、`--report work/diag` 都往这里写）。漏跳它，28 个生成的
XML/JSON/日志跟着进包：**73 条目 → 101 条目，1.63 MB → 2.35 MB**，而结构自检
全绿——那些文件本身不违规，只是不该发出去。`--against` 第二条则说明这个包
是我改 `package_check.py` **之前**打的：**两个判据各抓一个，一个都没漏。**

修法：`work` 进 `SKIP_DIRS`（自检遍历跳过、`--against` 两侧跳过、`check_zip`
发现它在包里就报 C1）；打包片段也同步跳它。`compare_with_disk` 两侧用**同一套**
排除规则——否则打进去的产物文件会被报成「zip 里有、磁盘上没有」，**而文件明明
在盘上，只是被跳过了**，那种消息比不报还费时间。

`--against` 的三种用法错都退 `2` 报 `C0`，不吐假清单：

* 只给 `--against` 不给 `--zip`（没东西可比）；
* `--against` 指到不是包根的目录（里面没有 `SKILL.md`）——**这时逐字节比会报出
  几百条「都对不上」，看起来像包坏了**，所以宁可退 2 说「没比成」；
* `--zip` 路径不存在（1.152.38 之前就有）。

不给 `--against` 时输出多一行 `注意：zip 只验了结构，**没和磁盘比**：比工作副本旧的包
同样全绿——收口时加 --against <包根目录>`。理由和 W11 那条一样：**「只验结构」和
「验了新旧」在屏幕上长得一模一样**，都是那句 `PASS`。

### 同一句话里的两个数互相印证，而它们是矛盾的

`tools.md` 里写着：

> `discover` 会把同一批用例再收一遍——`Ran 2570 tests` 正好是 `1311×2`

2570 是 1285 项那年实测出来的。总数后来涨到 1311，有人把 `1311×2` 改了、
`2570` 没改。**2×1311 = 2622 ≠ 2570**——一句话里两个数彼此作证，而它们是假的。

`test_stated_total_matches_the_loader` 管不着它：那条只认「N 项回归」的写法，
管不到「`Ran N tests` … `M×2`」这种**推导式**。数字只要出现在 `A = f(B)` 的句子里，
就必须有人替它算一遍——**它比单独一个数字更危险，因为它看起来被校验过**。

新增 `SuiteSizeTests.test_the_doubling_claim_stays_true`：同一句里 `Ran N tests`
与 `M×2` 必须满足 `N == 2M` 且 `M` 等于真实用例数。扫不到就红（写法变了等于判据空转）。

同一条句子还有个**第二个数**：`gx3-and-tools.md` 写「**1312 项**协议…（…合计
1311 项…）」——括号里那个没人改。两个数字隔了二十几个字，各自的判据都没扫到
（`1311 项；` 后面不是「回归/协议」，正则不认）。改法不是再加一条正则，是
**把那句重复的数字删掉**：一个数只说一次，就没有「两个数对不上」这回事。

### 改一个计数，四个门禁各报一次

给 `--against` 加 13 条用例，总数从 1312 变成 1326。这一路上被四条判据分别拦下：

| 拦下它的判据 | 说什么 |
|---|---|
| `SuiteSizeTests` | 四处「N 项回归」声明对不上（`1312` 应为 `1326`） |
| `test_the_doubling_claim_stays_true` | 推导式对不上（`2×1326 = 2652`，`Ran` 写的 `2624`） |
| `JudgeMutationCaseTests` | 两条变异锚点「原文命中 0 次」（锚点里含旧计数） |
| `JudgeOwnCountTests` | 判据注释自述的 (275, 180, 95) 已变成 (280, 183, 97) |

**每一条都该红**——它们的职责就是这个。但连起来意味着：改一个数要动 **8 处**。
我把这个顺序写进了 `scripts/README.md` 的四、门禁与回归（加/删用例之后先看那张清单），
下一轮照单改，一轮就能绿。

### 其余

* `scripts/README.md` 补 `--against` 的命令与口径（`UndocumentedFlagTests` 立刻
  抓到过一次：新开关没进文档 = 等于没做）。
* 新增 14 条用例：`CompareWithDiskTests` 13 条（一致 / 内容不同 / 只在 zip /
  只在磁盘 / 超 5 条折叠 / `__pycache__` 不计 / 坏 zip / 摊平 zip / 元数据不进比对 /
  `check_zip` 报元数据泄漏 / 端到端 / `--against` 的 2 条用法错）+
  `test_the_doubling_claim_stays_true` 1 条。
* 判据变异加到 95 条：新增「`--against` 永远不比内容」，证明那 13 条用例真的咬得住
  这个函数（改成 `if False:` 之后至少红一条）。

### 门禁

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` + `注意：MCP launcher 在位性（W11）没查…` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1326 tests in 165.674s` / `OK (skipped=1)` |
| 全量回归（32 位） | `tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1326 tests in 176.469s` / `OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0 ｜ 跳过 0（共 27 项）` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 95 ｜ 失败 0（共 95 条）` |
| W11 在真配置上 | `check_mcp_launchers(…, config=Desktop/mcp.json)` | `5 条 W11`（gx3 / gxworks-agent / gxworks2 / gxworks3 / multi-plc） |
| `--against` 一致 | `package_check.py --zip … --against .` | `PASS`（退出码 0） |
| `--against` 包旧了 | 同上，包里那份多一个字节 | `[C1] …：zip 31762 字节 / 磁盘 31764 字节，**内容不同**`（退出码 1） |

## [1.152.38] — 2026-11-30

### W11 这条判据，从加进来那天起一次都没生效过

```
$ python -B scripts/package_check.py
PASS：十一项合规自检全部通过
```

而本机 `mcp.json` 里 **6 个 launcher 有 5 个不在盘上**：

```
gx3              False  …/mcp-servers/gx3-mcp/.venv/Scripts/python.exe
gxworks-agent    False  …/mcp-servers/gxworks-agent-bundle/gxworks-agent-mcp.exe
gxworks2         False  …/mcp-servers/gxworks2-mcp/.venv/Scripts/python.exe
gxworks3         False  …/mcp-servers/gxworks3-mcp-bridge/bin/Release/…/GXWorks3Bridge.exe
multi-plc        False  …/mcp-servers/multi-plc-agent/.venv/Scripts/multi-plc-mcp.exe
smart200         True   …/binaries/python/versions/3.13.12/Scripts/smart200-mcp.exe
```

原因只有一行：`check_mcp_launchers()` 查的是 `root.parent / "mcp.json"`——
那是**包本体所在的布局**（`Desktop/MitsubishiPLCskill/mcp.json` +
`…/mitsubishi-plc-learning/`）。可自检天天是在**工作副本**里跑的
（`…/work/mitsubishi-plc-learning/`），那里的上一级是 `work/`，永远没有那个文件，
于是每次都静默 `return []`。**「查过没问题」和「没查」在屏幕上长得一模一样**，
而这一行 `PASS` 还额外提供了「已经查过了」的错觉。

**为什么一直没被发现**：W11 是提示级（不影响退出码），提示级的东西不响的时候
没人会去问它响没响。真正把它暴露出来的是另一条路——
`cross_validate_channels.py` 报 `MCP 读取失败：缺件：python.exe`，我去查
`mcp-servers/` 才发现五个目录是空的。

修法两条，缺一条都还会栽：

- `mcp_config_candidates()`：**候选路径要覆盖实际会遇到的布局**——包上一级
  （本机布局）+ `~/.workbuddy-ai/mcp.json`（客户端默认位置）；
- **一个候选都不存在时必须说「没查」**：往 `notes` 里写一条，`main()` 打成
  `注意：…`。`notes` 与 `probe_notes` 分开——一个是「跑了并且全对」，
  一个是「压根没跑」，混在一行里就分不清了（`pitfalls.md` #332 的同一个坑）。
  单测不传 `notes`，所以仍然静默：**调用方不问，就不啰嗦**。

修完在真实 `mcp.json` 上跑，判据立刻咬住 5 条：

```
$ python -c "…check_mcp_launchers(Path('x'), config=Path('…/Desktop/MitsubishiPLCskill/mcp.json'))"
5 条 W11
 - MCP server `gx3` 的 launcher 不存在：…/gx3-mcp/.venv/Scripts/python.exe
 …
```

### `read_project` 说「以 XML 为准」，依据只有「XML 行数更多」

`merge()` 里 `raw = pou["sequence"] or program["sequence"]`——**永远优先 XML**。
于是 `两侧不同`（MCP 行数更多）那种行，屏幕上打印的仍是 XML 那一份（较短），
标签中性、行数只给数字，读者没法知道手里这份是长的还是短的。

- 每个条目加 `from` 字段（`xml` / `mcp`），记下打印的是哪一侧原文；
- 报告里非「双通道一致」的行都明说 `指令表来自 XML；对齐方式：…`；
- `以 XML 为准` 这个标签不改（1.30.0 定的，历史文档里都这么写，不该回头改写），
  但 `notes` 里补一句：**「更全」不等于「更对」**——多出来的那几行多半是 MCP
  没渲染（FB 体不展开 / 整段 `(bloque … sin decodificar)`）；
- `两侧不同` 的行再补一句「上面打印的是 XML 那一份（较短）」。

### 时间线：同一次变化被当成两条线索

窗口是固定的。事件密的时候（间隔 < 2×窗口），同一次变化既是前一条事件的「后续」，
又是后一条事件的「先行」——屏幕上它是两行（`+50 ms` 和 `-50 ms`），看起来像两个
独立的动作，读者会顺着两条线各查一遍。

```
    后续     +50 ms  M0       → ON  ※同一次变化，另见相邻事件
    …
    先行     -50 ms  M0       → ON  ※同一次变化，另见相邻事件
  标 ※同一次变化，另见相邻事件 的行：同一次变化同时落在相邻两个事件的窗口内——
  它不是两个动作，别当成两条线索。
```

只在真跨窗口时标（`shared` 字段，进 `--json`），落在一个窗口里不标。

### 验收（全部在本机实跑，跑在最后一次写入之后）

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` + `注意：MCP launcher 在位性（W11）没查…` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1311 tests … OK (skipped=1)` |
| 全量回归（32 位） | `Desktop/MitsubishiPLCskill/tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1311 tests … OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests … OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 93 ｜ 失败 0`（新增 2 条：W11 只看包上一级 / 没查也不出声） |
| W11 在真配置上 | `check_mcp_launchers(…, config=Desktop/mcp.json)` | `5 条 W11`（gx3 / gxworks-agent / gxworks2 / gxworks3 / multi-plc） |
| W11 在工作副本里 | `package_check.py` | 打一行 `注意：…没查`，退出码仍 0（提示级） |
| 时间线跨窗口 | 构造两条相隔 100 ms 的事件 + 窗口 200 ms | 两行都带 `※同一次变化，另见相邻事件` + 脚注 |

新增 10 条用例：`PackageCheckTests` 的 `test_not_checked_is_reported_through_notes` /
`test_not_checked_is_silent_when_caller_does_not_ask` /
`test_global_config_is_the_second_candidate` / `test_candidates_cover_both_layouts`；
`ReadProjectTests` 的 `test_merged_entry_records_which_side_the_list_came_from` /
`test_only_mcp_entry_says_the_list_came_from_mcp` /
`test_xml_more_note_says_complete_not_correct` /
`test_agreeing_entry_has_no_provenance_note`；`DiagTimelineTests` 的
`test_change_inside_two_windows_is_flagged` /
`test_change_in_one_window_only_is_not_flagged`。

`pitfalls.md` 新增 **#335**：判据只在「某种目录布局」下才生效，等于没有判据。

### 顺手记一笔：裸数字替换连吃了两次实测值

`references/gx3-and-tools.md` 与 `scripts/README.md` 里有一条实测常量
**`E1.401298e-45`**——整数 `1` 的 float32 位模式被当次正规数解读的结果，
坑 #125 的原值。它连续两轮被误伤，机制完全一样：

| 轮次 | 替换 | `401298` 变成 | 结果 |
|---|---|---|---|
| 1.152.37 | `1298` → `1301` | `40` + `1301` = `401301` | `E1.401301e-45` |
| 1.152.38 | `1301` → `1311` | `40` + `1311` = `401311` | `E1.401311e-45` |

`1298` 是「401298」的**后四位**，`1301` 是「401301」的后四位——计数长了什么样，
实测值就跟着长什么样，两轮都没被察觉，因为**替换本身不报错**。

已全部改回 `E1.401298e-45`。**教训**：改文档里的计数只能用带上下文的锚点
（`做 **1311 项**协议`、`Ran 1311 tests`），且每条替换先
`assert text.count(old) == 1`。裸数字全局替换在文档里永远不安全。

光靠「下次注意」不够，所以补了两道机器门禁：

* `FloatLiteralConsistencyTests`——用 `struct` 现算 float32 真值，再扫全包
  `E1\.\d{6}e-45` 形态的常量是否与真值一致（当前 335 处）。写死期望值没有意义，
  真值必须从二进制算出来。
* 判据变异第 94 条——把实测常量批量改坏，看 `package_check.py` 是否**真的**红。

## [1.152.37] — 2026-11-30

### `--export-xml work/xml` 导出「失败」，换成绝对路径立刻成功

```
$ …/py32/python.exe -B scripts/gxw3_export_all32.py --xml-dir work/xml --yes --limit 3 …
[1/3] 三菱FB.gx3 … 正文状态未知（10.1s）
[2/3] 三菱主控嵌套.gx3 … 正文状态未知（8.6s）
[3/3] 三菱主控未嵌套.gx3 … 正文状态未知（8.2s）
工程 3 个 ｜ 成功 0 ｜ 失败 3
```

单跑探针能看到真正的原因：

```
ExportProjectXml hr=0x00000001 rc=6400 导出错误=0
  注意：返回码 6400 非 0，但上游记录过「0x1901 伴随有效文件」，继续按内容判定
  FAIL：rc=6400 但文件未生成或为空 -> work\xml\三菱FB.xml
```

**工程没坏，GX 也没坏——是路径。** 同一个工程、同一次会话，只把
`--export-xml` 换成绝对路径：

```
ExportProjectXml hr=0x00000000 rc=0 导出错误=0
  文件     三菱FB.xml（1284138 字节）
  bodyMLD  2/2 有内容
  指令     16 条；功能指令 DEADD, DEMUL, EMOV, FBCALL
```

`ExportProjectXml` 拿的是 `BSTR` 路径，**DLL 按它自己的工作目录解析相对路径**；
我们在 Python 这一侧用 `Path(spec).is_file()` 去查——两边 cwd 不是一个，
于是「导出失败」和「文件在哪」同时错，而屏幕上只剩一个 `rc=6400`。

**为什么一直没被发现**：以前的实测记录都用绝对路径（`D:/tmp/xml`、
`%TEMP%/gx3xml`），**没人用相对路径跑过**。而 `rc=6400` 在全部文档里没有对应
解释，探针那句「上游记录过 0x1901 伴随有效文件」还顺带把它安抚成「继续按内容
判定」——于是「导出没成」被读成「工程未转换」或「GX 装了但坏了」。

修法：

- `gxw3_open_probe32.py` 新增 `dll_path()`：**凡是要交给 DLL 的路径一律先
  `resolve()`**（`--export-xml`、`--export-devices` 两处），并在用户写相对路径时
  打一行「已按当前目录解析为 …」——把这个假设显式说出来；
- `gxw3_export_all32.py` 传给子进程的 `--export-xml` 也用绝对路径，打印的
  「XML 输出到 …」改成解析后的同一个数；
- 探针那句提示只在 `rc == 6401` 时才提「0x1901 伴随有效文件」，其余返回码
  只报数——**没记录过的码不给它编解释**。

修完同一批 23 个工程：

```
工程 23 个 ｜ 成功 23 ｜ 其中需人工看 1 ｜ 失败 0
需人工看：三菱子程序调用-FUN.gx3 -> 部分 POU 正文为空（2/3）rc=6401
全库功能指令 43 种：ADPRW, AND<=, AND=, AND>=, ANDP, CALL, DCOS, …
```

那个 `2/3` 是 1.22.0 就查清的 `起保停`（声明了接口、没写实现的空函数块），
不是新问题。

### 「读不到」被算成「不一致」，「不同」又不进退出码

一次全库交叉验证（MCP 后端此刻缺件）打出这两行：

```
工程 23 个 ｜ 功能指令集合一致 0 ｜ 不一致 23
逐条序列：可比 0 个工程 ｜ 完全一致 0 ｜ 不同 0
```

第一行**是假的**：23 个工程一个都没读到，两侧根本没有可比的东西，而
`不一致 = 总数 − 一致` 把「读取失败」整批算成了「两侧矛盾」。第二行更糟——
`--sequence` 报出「1 个不同」时退出码仍是 `0`（`agreed` 只数功能指令集合），
而 `scripts/README.md` 的 `4` 表写的是「两侧通道不一致」。**文档、输出、退出码
三处说的不是一件事**，CI 只看退出码，拿到的是一个假通过。

修法：

- `compare()` 多一个 `read_failed` 字段，汇总改三分类：
  `一致 X ｜ 不一致 Y ｜ 读取失败 Z`，并在 Z>0 时明说「这 Z 个**没有参与**
  一致/不一致判断——那是没读到，不是两侧矛盾」；
- 退出码单独成函数 `exit_code(rows, sequence)`：功能指令不一致 / 读取失败 /
  `--sequence` 有「不同」/ `--sequence` 一个都没比成 → `4`；**「比不了」仍退
  `0`**——那是覆盖不全，不是不一致。把它也算成 `4` 会让门禁永久红，
  永久红的门禁等于没有门禁；
- 「功能指令 N 种全一致」的 N 改成**归一后**的条数。原来取
  `len(mcp["functional"])`，是归一前的原始名数：`LDP`/`ANDP`/`ORP` 归成一个
  `P`，`AND>=`/`LD>=` 归成一个 `>=`，一句话里两个数（说的是 3、比的是 2）；
- `--out` 的 JSON 补 `differ` / `read_failed` / `exit_code` 三个键。

### `diag_timeline` 说「没有驱动指令（可能是外部写入）」，工程里有 5 个 ST 块

和 1.152.36 的 `trace_signal` 同一个病，换了个工具：交叉引用只来自梯形图
（`MilDB` 指令表），ST 块与 FB 体读不到，而结论说成「本工程里没有」。

```
修前：M99 在本工程里没有驱动指令（可能是外部写入）
修后：M99 在本工程的梯形图里没有驱动指令（另有 5 个 ST 块未解析，
      写入可能在那些块里，也可能来自外部）
```

- `load_index()` 返回 `(索引, 覆盖边界)`，第二个值就是 `meta["unparsed"]`；
- 主语跟着边界走：**有**未解析块才把话说小到「梯形图」；没有时梯形图就是全部
  程序，仍说「本工程里」（到处写「梯形图里」会让人以为这工具只管梯形图）；
- 正文末尾加一行「覆盖边界：本工程另有 N 个 ST 块未解析——「没有驱动指令」只
  覆盖梯形图」；`--json` 补 `unparsed` 键（与 `review_program` 同一个键名）。

### `rc=6400` 被批处理层翻译成「正文状态未知」

探针明明打了 `FAIL：rc=6400 但文件未生成或为空`，`gxw3_export_all32.judge()`
只看 `body_filled is None` 就返回「正文状态未知」——**最有用的一句被删了**，
读的人会去查正文解析。现在 `filled is None` 且 `export_rc` 非 0 时报
`导出没生成文件（ExportProjectXml rc=6400）`；`export_rc` 为 0 但认不出正文行时
才是「正文状态未知」。

### 验收（全部在本机实跑，跑在最后一次写入之后）

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1301 tests in 212.759s` / `OK (skipped=1)` |
| 全量回归（32 位） | `Desktop/MitsubishiPLCskill/tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1301 tests in 209.080s` / `OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 91 ｜ 失败 0` |
| 导出（相对路径，修前） | `gxw3_export_all32.py --xml-dir work/xml --limit 3` | `成功 0 ｜ 失败 3`，逐个 `rc=6400` |
| 导出（相对路径，修后） | 同上 | `成功 3 ｜ 失败 0` |
| 导出（全库） | `gxw3_export_all32.py --xml-dir work/xml --root D:/PLC/GXwrok` | `工程 23 个 ｜ 成功 23 ｜ 需人工看 1 ｜ 失败 0`，43 种功能指令 |
| 时间线（有 ST 块） | `diag_timeline.py --project …三菱高速脉冲-单轴.gx3` | 结论收窄到「本工程的梯形图里」+ 覆盖边界一行 |
| 时间线（无 ST 块） | 同上（`通信.gx3`） | 仍是「本工程里没有驱动指令（可能是外部写入）」，不加边界行 |
| 交叉验证（MCP 缺件） | `cross_validate_channels.py --xml-dir work/xml --root … --sequence` | `一致 0 ｜ 不一致 0 ｜ 读取失败 23`，退出码 `4` |
| 打包 | `package_check.py --zip …v1.152.37.zip` | 73 条目，`PASS：十一项合规自检全部通过`，逐文件哈希与磁盘一致（SHA-256 记在审计报告里——**包内文件写自己的哈希会自相矛盾**） |

新增 16 条用例：`CrossValidateExitCodeTests`（8 条，含端到端
`test_main_returns_four_when_a_sequence_differs`）、`DiagTimelineTests` 的
`test_no_writer_with_unparsed_blocks_does_not_blame_external` /
`test_no_writer_without_unparsed_keeps_the_old_wording` /
`test_load_index_returns_the_coverage_boundary` /
`test_load_index_without_unparsed_blocks_gives_empty_dict` /
`test_timeline_footer_discloses_unparsed_blocks` /
`test_project_unparsed_reaches_the_json_payload`、`BatchExportTests` 的
`test_judges_export_failure_with_the_real_rc` /
`test_unparsed_output_still_says_unknown`。

### 没做到的（写在这里，别当成已做）

- **`--sequence` 的真数据演示没跑成**：本机 MCP 后端缺件
  （`~/.workbuddy-ai/mcp-servers/gx3-mcp/` 是空目录，`mcp.json` 指向的
  `.venv/Scripts/python.exe` 不存在），`mcp_side()` 一律报「缺件：python.exe」。
  退出码改动由端到端用例钉住，**但没有在 23 个真工程上复现过「逐条不同 → 4」**。
- **`rc=6400` 的含义仍然不知道**：只知道它伴随「文件没生成」，且**与相对路径
  强相关**；绝对路径下再没出现过。没有第一手解释，所以文档里只写现象。

## [1.152.36] — 2026-11-29

### 5 个 ST 块没读，工具却说「工程里没有任何引用」

```
$ python -B scripts/trace_signal.py --project …/三菱高速脉冲-单轴.gx3 --device M99
目标 M99 → 工程里没有任何引用（编号可能打错，或该点未被使用）
```

**「工程里」是假的**：这个工程有 5 个 ST 块，`describe_program` 只走 `MilDB`
指令表，**ST 块里的写入根本没读到**。`M99` 真写在 ST 里，这句话也一字不差。
`review_program` 早就在报「覆盖边界：5 个 ST 块未解析」，**溯源这一侧不知道**——
又是「事实只有一份、消费者各读各的」，与 1.152.35 的 `Y0` 同源。

**为什么没被发现**：这句话看着像结论，其实是**一个只对梯形图成立的判断**被写成了
全工程判断。判据也帮不上忙：没有任何断言检查「结论的主语有没有超出数据范围」——
它不假，只是**范围被说大了**。

修法（两处一起说，缺一处都还会误导）：

- `format_tree` 在口径区加一行「覆盖边界：本工程另有 N 个 ST 块未解析——这些块里的
  写入看不到，「没找到」不等于「没写」」；
- 结论的主语收窄：有未解析块时说「**梯形图里**没有任何引用（…或该点只被未解析的
  块使用）」，没有时才说「工程里」；
- 措辞只有一份：`review_program.unparsed_text()` 公开出来（原来是 `_unparsed_text`，
  另一个模块要用它就得 import 下划线名，等于把内部实现当契约）；
- `--json` 的 `stats.unparsed` 带上块数——脚本消费方拿到的不能比人看到的少。

**没有未解析块时不加这句**：到处都写「梯形图里」，读者会以为这工具只管梯形图，
而它读的本来就是整个程序的 `MilDB` 指令表。

### 「21 个常见码」这个数，没人守

`SKILL.md` 写「`references/error-codes.md`（21 个常见码带原文摘要）」。加一个码、
删一个码，都不会有人知道——和 1.152.33 那次「1262 项回归写在四处没人守」同一个洞。

补进 `FactConsistencyTests.FACTS`（这一处**加事实不改用例数**，判据本身早就有了），
配一条判据变异 `错误码表少一条`（删掉 `3406H` 那一行，`test_counts_in_prose_match_the_source` 必须报红）。

**「21」是怎么数出来的，值得写下来**——三种口径差得很远：

| 口径 | 数 | 为什么 |
|---|---:|---|
| 表格行数 | 25 | 同一个码在「常见码」与「按主题分组」各出现一次（`33E1H` 两行） |
| `NNNNH` 精确匹配 | 20 | `1821H～182CH` 是**一条覆盖 12 个码的区间**，尾缀让它漏掉 |
| 首列去重 | **21** | 区间算一条——与 SKILL.md 对得上 |

所以「21 个」里的「个」其实是「条」。这个差别写在推导函数的 docstring 里，
**不写进 SKILL.md**：读者要的是「能查 21 条」，不是区间怎么数。

### 验收（全部在本机实跑，跑在最后一次写入之后）

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1285 tests … OK (skipped=1)` |
| 全量回归（32 位） | `Desktop/MitsubishiPLCskill/tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1285 tests … OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 91 ｜ 失败 0` |
| 有 ST 块的工程 | `trace_signal.py --device M99`（单轴） | 口径区出现「本工程另有 5 个 ST 块未解析」；结论「梯形图里没有任何引用…」 |
| 无 ST 块的工程 | 同上（`通信.gx3`） | 不加边界行；结论仍是「工程里没有任何引用」 |

新增 3 条用例：`test_st_blocks_are_disclosed_in_the_trace`、
`test_no_st_block_keeps_the_engineering_wide_wording`、
`test_unparsed_counts_reach_the_json_payload`。

## [1.152.35] — 2026-11-29

### `trace_signal` 说「Y0 只有一条 RST」，可它是定位轴 1 的脉冲输出点

```
$ python -B scripts/trace_signal.py --project …/三菱高速脉冲-单轴.gx3 --device Y0
目标 Y0
  RST Y0 Y100        程序 6e6ebe96 第 2 条 [复位]
    条件：SM8002（系统）
合计 节点 1 ｜ 追到底 1 个
```

读者只能得出「没人驱动 Y0」。**但 Y0 是轴 1 的脉冲输出点**：参数「高速IO →
输出功能 → 定位 → 输出确认」里 `C1` 的脉冲表第 0 项是勾上的（`NID_HSIO_OCheck_
C1PulseOutputPulse`，`0x25cb` = `○`），`DRVI`/`DSZR`/`PLSY` 执行时脉冲由硬件从
`Y0` 出——**指令表里根本没有对应写入**，所以「只有一条 RST」是**正常现象**。

更难看的是双轴工程的 `Y2`：

```
目标 Y2 → 工程里没有任何引用（编号可能打错，或该点未被使用）
```

`Y2` 是轴 3 的输出点（`C3` 脉冲表第 2 项勾上），程序里轴号 `K3` 进了 `DRVI`，
本来就不需要提 `Y2`。**把一个配置正确的点判成「编号打错」**，比不回答更糟。

**为什么没被发现**：`trace_signal` 原来那四种「追不下去」——外部输入 / 系统软元件 /
无线圈写入 / 工程里没这个点——**全都是程序内的原因**。参数驱动的输出是**程序外**的
第五种，而工具只看得到程序。同一个事实包里早就有第二个消费者：`review_program`
的 `R25` 一直在读这三张输出确认表（`AXIS_OUTPUT_NODES`），**只有溯源这一侧不知道它**。
这正是本包反复栽的那一类：**事实只有一份，消费者各读各的，新加的那个没接上。**

修法：

- `review_program.axis_output_devices(meta, names=None)`：按**软元件**给
  `{Y0: {"axis": 1, "kinds": ["Pulse"]}}`。与 `axis_config()` **同一套节点名**
  （`AXIS_OUTPUT_NODES`），区别只在形状——那个按轴给「有没有分配」（`R25` 用），
  这个按软元件给「属于哪根轴」（溯源用）。型号不是 `FX5U*` 返回空，同一条边界。
- `trace_signal` 标 `参数驱动`：目标行下面单独折行展开（一行能到 200 字，塞进
  `←` 后面读者找不到重点）；条件里的参数点用短版一句；图例补第 5 类；
  `--json` 的 `tree.param` 给结构化字段。
- **「没引用」不再一律说成打错**：有参数驱动时改成「程序里没有任何引用——但它不是
  靠指令驱动的，见下」。

### 验收（全部在本机实跑，跑在最后一次写入之后）

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过` |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1282 tests … OK (skipped=1)` |
| 全量回归（32 位） | `Desktop/MitsubishiPLCskill/tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1282 tests … OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | `通过 27 ｜ 失败 0` |
| 判据变异 | `python -B evals/run_judge_mutation.py` | `通过 90 ｜ 失败 0` |
| 单轴 `Y0` | `trace_signal.py --device Y0` | 目标行下出现「参数驱动：Y0 是轴 1 的脉冲输出点…」 |
| 双轴 `Y2` | `trace_signal.py --device Y2` | 「程序里没有任何引用——但它不是靠指令驱动的，见下」+ 轴 3 说明 |

新增 4 条用例：`test_axis_output_devices_reads_the_confirm_tables`、
`test_axis_output_devices_refuses_other_models`、
`test_param_driven_output_is_explained_not_called_missing`、
`test_param_driven_point_without_any_reference_is_not_an_typo`。

## [1.152.34] — 2026-11-29

### 上一轮把中间产物留在包里，包从此过不了自己的 C6/C7

`references/_new_instr.md`（`scan_instructions.py --out` 的候选页）留在了 `references/` 里：

```
$ python -B scripts/package_check.py
FAIL：2 项违规
  [C6] references/task-routing.md: 参考页无路由入口：_new_instr.md
  [C7] references/_new_instr.md: 超过 100 行但没有目录（## 目录）
```

而 1.152.33 记录的验收是 `PASS`——那是这个文件出现**之前**跑的（验收 22:40，文件 22:44）。

**为什么没被发现**：验收表记的是「跑过」，不是「跑在最后一次写入之后」。生成候选页 →
比对 → 忘了删，是这类脚本的常规动作；只要自检不再跑一遍，留在包里的东西就一直没人看见。
**自检不是发布前的一道闸，是每次写完都要重跑的一道闸。**

### 生成器不产出目录，页面长过 100 行就红

`scan_instructions.py` 的 `to_markdown()` 从来不写 `## 目录`。页面在 1.152.33 因为多了
容器通道长到 124 行，越过 C7 的 100 行门槛——于是本页自己印的那句
「资料库变动后重跑，不要手改本页」变成了一条**把包弄红的指令**：照做一次，自检就红。

**为什么没被发现**：C7 的判据一直在，页面一直是 98 行，谁也想不到它会因为「多加一列通道」
长过 100。**门槛类判据的危险不在判据本身，在于被判对象会自己长过门槛。**

修在生成器里，不修在页面上（页面是产物，改了下次重跑就没了）：`_insert_toc()` 只在
超过 `TOC_THRESHOLD=100` 时插目录——**与 C7 用同一个数**，不会出现「生成器觉得不用、
自检觉得必须有」。`_anchor()` 复刻 GitHub 的锚点规则，重复实现是有意的（纯生成脚本不该
为了排版去 import 发布自检），所以拿 `package_check._heading_anchors` 当裁判：
`test_generated_toc_anchors_resolve` 解不出锚点就红。

### 32 位指令的 `D` 前缀被容器吃掉，页面印出 FX5 上不存在的指令

```
$ python -B scripts/gx3_container.py --project …/三菱高速脉冲-单轴.gx3 --program … --json
DRVI K-140800 K12800 K1 M17
PLSY K7680 K0 K1
```

`K-140800` 落在 16 位范围外。手册（**A 级，本机 e-Manual 原文**）：

| 手册页 | 16 位（无前缀） | 32 位（`D` 前缀） |
|---|---|---|
| `JY997D58701` `text/24007.html` | `DRVI` s1 = -32768～+32767（带符号BIN16位） | `DDRVI` s1 = -2147483648～+2147483647（带符号BIN32位） |
| `JY997D58701` `text/24001.html` | `PLSY` | `DPLSY` |

所以那两条**只能是** `DDRVI` / `DPLSY`。容器只存**基础助记符**，位宽记在操作数的
`types` 里（`A32`）。

**为什么没被发现**：旧页是 MCP 通道产的（读 GX 渲染出来的 LD 文本），一直是 `DDRVI`；
1.152.33 换成容器通道后，没有人拿新页去跟旧页逐条对名字——只对了**条数**（29 个程序
两边都是 29，看着就放心了）。**条数相等不等于内容相等。**

修法 `with_width_prefix()`：`op=cl`、助记符不以 `D` 开头、`types` 含 `A32` → 补 `D`。
触点不补（32 位比较触点补成 `LD=` 是错的），非字母助记符不补。

**只补得回一半，这一半明确写在页面上**：容器对定位指令（`DRVI`/`DRVA`/`DSZR`）**不标**
32 位（`types` 给的是 `A16`），所以本页仍显示 16 位写法。补不回的那几条不猜、不硬改，
页面口径里直接写「去 GX Works3 里按实际助记符搜，别拿本页当唯一依据」。
`references/task-routing.md` 的「38 种功能指令」按页面数据行数计，补 `D` 后仍是 38。

### C11-4 只认两种写法，工程数与 DOCX 数没人守

`SKILL.md` 开篇：「当前 23 个 `.gx3` 工程 + 13 份 DOCX 笔记」，
`references/learning-path.md` 第 3 行同一句。这两句**一个字都不核**——C11-4 只匹配
「N 个文件」与「N 份 PDF」。更难看的是 `SKILL.md` 同一段紧接着写
「文件数、PDF 数、手册数**一律不写死**」：**判据漏了两种写法，文档就敢在「禁止写死」
的下一句里写死。**

`learning-path.md` 的「PDF 手册为 0」同样从没被核过：`PDF_COUNT_PATTERN` 要求数字在
`PDF` 前面，而这句话数字在后面。

**为什么没被发现**：C11-4 有 PASS 记录，而 PASS 只说明「已经写出来的那两种写法对得上」，
不说明「该核的都核了」。**一条判据的覆盖面，只有拿它去撞反例才知道。**

修法：`GX3_COUNT_PATTERN`（`N 个 .gx3`）、`DOCX_COUNT_PATTERN`（`N 份 DOCX`）、
`PDF_ABSENT_PATTERN`（`PDF…为 0` / `没有 PDF`——现场真有 PDF 就红）。四条用例
（三错一对）+ 一条判据变异（`工程数不再核对`：把 `GX3_COUNT_PATTERN` 的循环改成
`for match in []:`，`test_wrong_hardcoded_gx3_count_reports_c11` 必须报红）。

### 行内代码跨行，先把括号判据撞红了

给上面那段 `D` 前缀口径补证据时，我把 `` `with_width_prefix()` `` 折成两行写进生成器：

```
`A32` 的由 `gx3_container.
with_width_prefix()` 补 `D`（`PLSY`→`DPLSY`…
```

页面照抄出来，`test_brackets_balance_in_every_document` 当场报
`library-instructions.md：`（` 14 个，`）` 15 个`。

**真正的错不在括号**：Markdown 的行内代码**不跨行**，上一行那个孤零零的反引号把
下一行的 `` ` `` 当成收尾，中间那段正文被整段吃进代码——`（` 就此消失。括号判据
数的是**被吃掉之后的正文**，所以它先撞上，报出来的位置却是无辜的括号。

**为什么没被发现**：跨行行内代码**不会报错**，渲染出来只是少一段格式；两个判据
（括号、半角逗号）都只看自己那一种字符，谁也没看「反引号有没有配对」。这跟
1.152.14 那次「台账 36 条 vs 64 条」是同一类洞：**判据都在，缺的是「把对象本身
当成一个整体去数」的那一条。**

修法：生成器不再跨行拆行内代码；新增
`ProseHygieneTests.test_inline_code_spans_do_not_cross_lines`——扫 `body_of()` 剥完
围栏之后的正文，**每行反引号个数必须是偶数**；配一条判据变异
（`行内代码少一个反引号`：删掉 `manual-library.md` 里清单行开头那个反引号，必须报红）。

顺手撞出两处同病（手写文档，此前从没被任何判据看过）：

| 文件 | 跨行的地方 | 后果 |
|---|---|---|
| `references/communication.md` | `03007` 段原文的引文 | 句号 `。` 掉在代码外面 |
| `references/manual-library.md` | `--instr OUT` 的软元件清单 | 后半截 `C、D、…U\G` 不在代码里 |

### 验收（全部在本机实跑，跑在最后一次写入之后）

| 项 | 命令 | 结果 |
|---|---|---|
| 发布自检 | `python -B scripts/package_check.py` | `PASS：十一项合规自检全部通过`，EXIT=0 |
| 全量回归（64 位） | `python -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1278 tests … OK (skipped=1)` |
| 全量回归（32 位） | `Desktop/MitsubishiPLCskill/tools/py32/python.exe -B evals/test_mitsubishi_mcp_cli.py` | `Ran 1278 tests … OK (skipped=1)` |
| golden | `python -B tests/run_golden.py` | `Ran 17 tests in 0.001s` / `OK` |
| 梯形图变异 | `python -B tests/run_mutation.py` | 通过 27 ｜ 失败 0 |
| 判据变异 | `python -B evals/run_judge_mutation.py` | 通过 **90** ｜ 失败 0（新增 2 条） |
| 页面目录 | `scan_instructions.py --channel container --out references/library-instructions.md` | 125 行，带 `## 目录`，C2 锚点全部可解 |
| 32 位前缀 | 同上 | `DPLSY K7680 K-1536 K1`、`DHSCR`/`DHSCS`/`DMOV` 已补 `D`；`DRVI`/`DRVA`/`DSZR` 仍为 16 位写法（容器不标 32 位，已在页面口径写明） |

## [1.152.33] — 2026-11-29

### 数数的工具，在最需要数数的时候一个数都给不出

`SKILL.md` 把「文件数、工程数」的现场计数权交给了 `scan_library.py`：

> 文件数、PDF 数、手册数**一律不写死**：以 `scripts/scan_library.py` 与文件系统现场计数为准

可它在**没有 MCP 的机器上**是这样：

```
$ python -B scripts/scan_library.py --json
  [FAIL] ModbusRtu/通信.gx3  程序 0
  [FAIL] 三菱程序/三菱FB.gx3  程序 0
  …23 个工程全 FAIL，每行 error 都是「缺件：python.exe」…  退出码 3
```

**23 个工程、29 个程序，一个都没数出来。** 而包里明明有一条不需要 MCP 的通道
（`gx3_container.py`，ZIP + 内部 SQLite），SKILL.md 第 3 条自己就写着「全部起不来时
能力降级到离线容器通道」——**通道存在，但从没接到这个脚本上**。

#### 为什么一直没被发现

三层都看不见：

1. `scan_library.py` 的用例只测**纯函数**（`parse_index` / `diff_index` / `snapshot`），
   `scan()` 那条真正干活的路径**一条用例都没有**；
2. 真机上跑出来的 23 行 `FAIL` 看起来像「环境问题」，不像「包的问题」——
   连我自己上一轮也是这么归因的；
3. 降级这件事写在**别处的文档**里（`SKILL.md` 第 3 条讲 MCP 全挂时怎么办），
   和 `scan_library.py` 的文档**从来没连起来过**。

#### 修：`--channel`，逐行标明走了哪条

```
--channel auto       先 MCP，失败才走容器（默认）
--channel mcp        只走 MCP，缺件直接退 3（不静默降级）
--channel container  只走容器，一次都不碰 MCP
```

`auto` 降级时**必须把 MCP 的失败原因留下来**（`mcp_error` 字段 + Markdown 首段 +
stderr 一句提示）。降级如果连原因一起吞掉，下次就没人知道 MCP 坏了——那正是
1.152.30 那类「两边一起错所以永远绿」的翻版。

容器通道顺手多给两样：**自己核 SHA-256**（读前读后各一次，不假设容器不碰文件）、
**类型列不退化**。容器看得见块类型（`blocktype` 1/2 就是 ST 块），所以类型列给
`LD`/`ST` 并加「（容器）」后缀标明来源——一律写 `container` 等于把「这是 LD 程序」
这条真信息扔掉，而这一页原本就是拿 `LD`/`ST` 在跟官方通道对账的。

**口径差异写进了函数与页面**：容器读不到 ST 正文，两条通道的「程序条目」不是同一个
定义，本机 23 个工程上恰好都是 29 条，那是实测巧合，不是等价。

### 生成器不产出页面上手写的段落，重跑一次就整段冲掉

`scan_library.py --check` 在索引过期时会提示：

```
重跑：python scripts/scan_library.py --out references/library-index.md
```

照做会**删掉三样东西**：`--check` 的那段提示、`本页只记程序 id（GUID）` 那段
（含 2026-11-27 官方通道交叉验证的结论）、以及整个目录。因为这三段是**手写进页面、
生成器不产出**的——`to_markdown()` 从来没写过它们。

修法不是「重跑时保留未知段落」（那要写脆弱的段落匹配），而是**把它们搬进生成器**：
页面从此完全由脚本产出，重跑无损，手改会被下一次重跑覆盖（页面本来就写着
「不要手改本页」）。

### 文档写「1262 项回归」四处，没有任何判据看它

`SKILL.md`、`references/tools.md`、`references/gx3-and-tools.md`、`scripts/README.md`
各写一份总数，**四处都没有判据**。本版给 `scan_library.py` 的降级补了 4 条用例，
四处同时该变成 1266 而**不会有任何东西变红**——这正是 1.152.14 那次
「`tools.md` 写 36 条、台账实际 64 条」的同一个洞，只是对象从台账条目换成了测试总数。

新增 `SuiteSizeTests`：用 `TestLoader().loadTestsFromModule()` **只数不跑**七个分模块，
不数总入口（总入口把七个模块的类都 `import` 进了自己的命名空间，数它会得到两倍——
`discover` 报的 `Ran 2524` 就是同一件事）。判据落地时当场咬住四处，改完是 **1267**
（判据自己也占 1 项）。同时加一条判据变异（`文档里的用例总数写回旧值`，87 → 88 条），
证明它真会红。

### `--range` 的帮助文本与实现互相矛盾

`manual_index.py --range` 的帮助写「`X`/`Y` 按八进制判」，`SKILL.md` 的路由表照抄。
可实现是对的、而且比这行字聪明得多：

```
$ python -B scripts/manual_index.py --range X --series iQ-R
  …X0～X2FFF…
  **「判不了」不等于「不支持」**：这几本手册没写 `X` 是几进制…本工具不替你猜。
```

iQ-R 的 X/Y 是**十六进制**（SKILL.md 第 4 条自己就这么写）。一句「按八进制判」既
违背第 4 条，也违背实现。两处文案改成「进制不猜：手册明写才判（FX5 八进制），
含 `A`–`F` 按十六进制，都不沾只给原文」。

### 验收

| 项 | 结果 |
|---|---|
| 系统 Python 全量回归（64 位宿主） | `Ran 1267 tests … OK (skipped=1)` |
| py32 全量回归（32 位宿主） | `Ran 1267 tests … OK (skipped=1)` |
| `package_check.py`（C1–C11） | `PASS：十一项合规自检全部通过`，EXIT=0 |
| `scan_library.py --json`（MCP 缺件） | 退出码 **0**；23 工程 / 29 程序；`channels={"mcp":0,"container":23}` |
| `scan_library.py --channel mcp` | 退出码 **3**、`error="23 个工程读取失败"`（**不静默降级**） |
| `scan_library.py --channel container` | 23 工程全走容器，合计 29 |
| `scan_library.py --check` | `索引与资料库一致：23 个工程`，rc=0 |
| 判据变异（新条目） | `文档里的用例总数写回旧值` → `test_stated_total_matches_the_loader` 报红 |
| golden / 梯形图变异 / 判据变异 | 17 / 27 / **88** 全通过 |

## [1.152.32] — 2026-11-29

### 审计修复：先让入口能起来，再让 iQ-R 点能被看见

这一版做七件事，全部有可复现命令：

1. **补 1.152.31 缺失的版本记录**：工作树此前已是 1.152.31，但 `CHANGELOG.md`
   没有对应小节，`package_check.py` 的 C4 因此判红。本版把审计修复作为 1.152.32
   收口，三处版本重新对齐。
2. **嵌入 Python 导入引导**：与包并列的 `tools/py32/python.exe` 带 `python313._pth`，
   不把脚本目录放进 `sys.path`。给 `check_mitsubishi_tools.py`、`cross_validate_channels.py`、
   `gx3_container.py`、`ld_to_instructions.py`、`model_matrix.py`、`read_project.py`、
   `scan_instructions.py`、`scan_library.py`、`scan_projects.py` 在最早的
   同目录导入前补 `sys.path.insert`。`read_project.py` 原先的引导排在
   `import version_info` 之后，这次一并前移。
3. **守卫扩面**：`evals/test_package_check.py` 的 `Py32HostTests.SCRIPTS` 从
   2 个 32 位脚本扩到 12 个含同目录导入的入口；判据改为按行检查
   `sys.path.insert(0, ...)` 是否早于 `import cli_fail` / `import version_info`，
   不再只认一种写法。
4. **iQ-R 十六进制 X/Y**：`review_program.py` 的 `_DEVICE_RE` 允许 X/Y/DX/DY
   使用 `A–F`；`device_key()` / `device_number()` 对这几族按十六进制解析，
   `XA`、`X2FFF`、`Y1FFF` 不再被静默跳过。iQ-F 的八进制点只用 `0–7`，
   同一族内排序仍一致。
5. **台账条数同步（68 → 70）**：安全表述纠偏那一项给 `claims.json` 新增了两条
   （远程口令 `SD10270`/`SD10271`、IP 过滤器），台账从 68 条变 70 条。
   `references/tools.md` 那句「68 条「文档里的数字」」是**被判据钉住的声明**
   （`FactConsistencyTests.test_counts_in_prose_match_the_source`），不改就红。
   同段「1.152.22 量过，68 条里 12 条在多页都能命中」一并按 70 条**复量**：
   仍是 12 条，最长的一条 `port-range` 仍是 7 页——所以这句改的是条数与日期，
   不是结论。
6. **变异锚点跟着改**：`evals/run_judge_mutation.py` 有两条变异拿
   「`**证据台账**——68 条「文档里的数字`」当定位串，而它自己的第三条约束是
   **原文必须唯一命中**——文档改了、锚点不改，脚本判的是「命不中」而不是
   「没咬住」。两条锚点同步到 70 条（一条改成「70 项」验声明被改写，一条
   改回「64 条」验计数写回旧值）。
7. **位数闸用例按宿主分支**：`test_default_run_stays_readonly` 原来写死
   `rc == 4`，在包内 32 位 Python 下跑全量回归是**假红**：

   ```
   AssertionError: 3 != 4
   ```

   3 的来路不是「没退 4」，而是**它真的加载了 `GXW3Call.dll`、调了
   `OpenProject`**——用 32 位宿主去验「64 位宿主会拦住」，验的是另一台机器的
   行为，还顺手给用例添了副作用。现在两支各断言本机真实存在的那道闸：
   64 位看 `rc == 4` 与「64 位」提示；32 位不给 `--yes`，看它停在预演、
   明确说「原件不会被写入」。

另外把 `SKILL.md` 的 `description` 去掉了两处本机断言（「23 个 `.gx3` 工程」、
「全库 23 工程只读批量导出」），MCP 挂载从「内置…」改成「server 是否已挂载
以现场探测为准」——`package_check.py` 的 W11 说的是 launcher 不在本机，
描述不该替它打包票。W11 保持 WARN 语义，不改成 FAIL。

### 验收

| 项 | 结果 |
|---|---|
| 系统 Python 全量回归（64 位宿主） | `Ran 1262 tests … OK (skipped=1)` |
| py32 全量回归（32 位宿主） | `Ran 1262 tests … OK (skipped=1)` |
| 12 个 CLI 的 `--version`（py32） | 全部 rc=0 |
| `Py32HostTests` | 2 项通过（含 12 个入口） |
| `package_check.py`（C1–C11） | `PASS：十一项合规自检全部通过`，EXIT=0 |
| 台账 needle 复量（70 条） | 12 条跨页命中，最长 `port-range` 7 页 |
| iQ-R 设备解析 | `is_device('XA')=True`、`device_key('XA')=('X', 10)`、`device_number('X2FFF')=12287` |

## [1.152.30] — 2026-11-29

### 一个三方一起错的判据

`--search` 有个「变体提示」：搜「出错代码」时，如果另有书只用「错误代码」，会补一句

> 另有 24 本手册在「错误代码」下能搜到、在「出错代码」下**零命中**：…（合计 4951 段）。

**4951 是全库「错误代码」的段数（34 本），不是这 24 本的合计（2422 段）。**

怎么一直没被发现：**三方一起错**。

| 一方 | 状态 |
|---|---|
| 实现 `manual_index.py` | `total = stat[a]["total"]`（全库）印在「这 N 本」的位置上 |
| 文档 `special-devices.md` / `manual-index-notes.md` | 照抄输出 |
| 判据 `test_search_zero_hit_counts_match` | 拿 **CLI 输出**当基准 |

判据比的是「文档 vs CLI」，两边都错就一致，**永远绿**。这正是 1.152.27 / 1.152.28
里反复写的「判据和被判对象一起漂」——那两次是假设，这次是真的。

### 修：三个数各说各的

实现改成：

```
另有 27 本手册在「出错代码」下能搜到、在「错误代码」下**零命中**：…（这 27 本合计 2850 段）。
全库「出错代码」共 3785 段（37 本 = 上面 27 本 + 10 本两种都用）。
```

「这批的合计」与「全库总数」分开印，并写出加总关系（`37 = 27 + 10`）。只有存在
「两种都用」的书时才印全库那行——否则两个集合相同，说两遍是噪声。

### 判据加第三层：不信 CLI 输出

`test_search_zero_hit_counts_match` 从两方对账变成**三方**：

1. 文档 vs CLI 输出（原来就有）；
2. **CLI 输出 vs 独立重算**（新增）——`_variant_split()` 直接查 `TBL_FIND` 数，
   不经过 CLI。

第二层才是关键。手工验过：同时把实现和文档改回旧值（原始 bug 的形状），报

> CLI 说「另有 24 本合计 4951 段」，直接查库是 (24, 2422)——**全库段数被印在了
> 「这批书」的位置上**？

### 数据

| 口径 | 本数 | 段数 |
|---|---|---|
| 只用「错误代码」 | 24 | **2422** |
| 只用「出错代码」 | 27 | **2850** |
| 两种都命中 | 10 | — |
| 全库含「错误代码」 | 34 = 24 + 10 | **4951** |
| 全库含「出错代码」 | 37 = 27 + 10 | **3785** |

### 变异 +2（85）

- 零命中段数写回全库数（改文档，2422 → 4951）；
- 实现把全库段数印成这批的合计（改源码）。

**第 3 层的双文件变异构造不出来**（机制一次只改一个文件），已手工验过并写进变异
注释——如实记边界，不假装覆盖了。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1260**（不变） |
| `discover` | **2520**（不变） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **85 / 85**（+2） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.29] — 2026-11-29

### 一个核不出来的数被当成「量过的证据」

`pitfalls.md` #296 讲「判据里多一个『必须』就少一整片数据」，用一组数当证据：

> 全库这类表 **410 张 / 8487 行**，被它排掉 5 张 / 836 行，可查代码 2413 → **2064**（少 14%）。

现场重放 `error_codes()` 的循环，**410 和 8487 核不出来**：

| 口径 | 张 / 行 |
|---|---|
| 代码表形状（`出错代码`/`错误代码` 打头 + 有原因 + 有处理方法） | 249 / 8326 |
| 上面放宽到不限列 | 267 / 8374 |
| 带「处理方法」的页里的全部表 | 2933 / 23164 |
| **实际收进来的** | **47 / 7406** |

没有一条落到 410 上。「2064」实测是 **2066**（差 2）。

**核不出的数比写错更糟**：读者没法复现，也就没法反驳。所以换掉，并写清为什么换：

> 今天全库收到 **47 张 / 7406 行**（42 张有名称列 + 5 张没有）；旧逻辑「必须有名称列」
> 只收 **42 张 / 6570 行**，丢的正是那 5 张 / **836 行**（`258+241+123+108+106`），
> 可查代码 **2413 → 2066**（少 14%）。

### 两个恒等式，两个方向都对得上

`6570 + 836 = 7406`（行）、`42 + 5 = 47`（张）。单独看每个数都「挺合理」，**只有加总
才露馅**。这两个等式进了判据。

### 判据 `ErrorTableScaleTests`

1. `test_two_identities_hold`——两条加总等式；旧逻辑的代码数必须严格小于全部；
2. `test_every_statement_agrees`——四种声明形状（`47 张 / 7406 行 / 2413 个不同代码`
   三处、拆分、旧逻辑、`2413 → 2066` 含百分比），每处都要与现场重放的结果一致。

判据里**重放了一遍 `error_codes()` 的循环**，而不是调用它——因为需要同时拿到「有名称
列」和「没有名称列」两半，函数只返回合并后的结果。

### 变异 +3（83）

- 可查代码数写回旧值（2066 → 2064）；
- 错误表张数写回核不出的值（47 → 410）——验「核不出的数不许留在文档里当证据」；
- **判据漏掉无名称列的行数**（`rows` → `named_rows`，恒等式当场红）。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1260**（+2） |
| `discover` | **2520** = 1260×2（实跑确认） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **83 / 83**（+3） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.28] — 2026-11-29

### 同一族的第二个样本：页号也要按书去重

1.152.27 刚把「`devices()` 的页数要按书去重」钉成判据（`pitfalls.md` #333）。这一轮
顺手核手册库规模，**同一个坑又踩了一次**，而且是同一份索引：

| 口径 | 跨库 `union` | 按书相加 |
|---|---|---|
| `distinct CNT_PAGE` | **802** | **14,204** |

差 13,402 页——`CNT_PAGE` 是 `text/34001.html` 这种，**不含书号**，97 本里同名的页
到处都是。

**这次错在文档教的做法上**，不只是数字。原文写：

> **47,355 永远不是页数**。要 `distinct CNT_PAGE`（14,204，含 97 个纯图片页）自己算，
> 脚本不提供。

照这句跨库算一遍，得到 802，比真值少 94%。补上「按书分别算再相加」，并把 802 这个
反例写进文档——**反例比正例更能防住下一次**。

### 三个数自洽，一个都不许单独漂

`14,204 = 14,107（含 HTML 的页）+ 97（纯图片页）`——每本手册正好一个只有图片没有正文的
页。这个恒等式进了判据，任何一处写错都会破坏它。

### 判据 `ManualLibraryScaleTests`

1. `test_counts_are_self_consistent`——三个数必须满足上面的恒等式，且资源行 > HTML 页；
2. `test_page_key_must_dedup_per_book`——**不测文档测自己**：按书相加必须比跨库 `union`
   大一个数量级（今天 14,204 vs 802，差 17.7 倍）；
3. `test_every_statement_agrees`——四种声明形状：

| 形状 | 今天命中 |
|---|---|
| `本机 N 本合计 N` | 1 |
| `HTML 页只有 **N**` | 1 |
| `` `distinct CNT_PAGE`（N，含 N 个纯图片页） `` | 1 |
| `N 本里有 N 本英文` | 1 |

**每处都只有一份权威声明**（那 30 处「97 本」是别的语境，不在这族里）。

### 变异 +4（80）

- 手册库页号按跨库去重写（14,204 → 802）；
- HTML 页数写成资源行数（14,107 → 47,355）——CHANGELOG 记过曾有复核报告建议这么改，
  照它改会把对的改成错的，还会掩盖 `--list` 那个 bug；
- 英文手册本数写错（13 → 12）；
- **判据把页号改成跨库去重**（改源码，验第二条用例）。

### 又一次自己抓到自己

新增的 docstring 里多引用了一个 `pitfalls.md`，把「行内引用三口径」从 274（181+93）
撑到 275（181+94）。`JudgeOwnCountTests` 当场红——**1.152.23 那次同款，这是第三次**。
两条变异锚点（`今天 274 处…`）也跟着改。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1258**（+3） |
| `discover` | **2516** = 1258×2（实跑确认） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **80 / 80**（+4） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.27] — 2026-11-29

### 先把计数声明列全，不再逐个碰运气

前八个版本（1.152.19–1.152.26）都是「通读时恰好撞见一个错数」。这一轮换做法：把活
文档里所有「数量 + 名词」的形状一次性扫出来。

```
(\d[\d,]*)\s*(个|条|项|份|本|处|张|页|种|类)([^\s，。；、|（）()「」`*]{0,10})
```

**348 组**。Top：`个`(129)、`本`(59)、`条`(56)、`张`(20)、`项`(16)、`处`(14)、`页`(14)。
348 组太散，收窄到**会随环境变的**那几个：手册本数（10 处）、工程数（多处）、
`--device` 规模（4 处）。这一轮做 `--device`。

### 负结果：390 页是对的，我算错的是 331

`--device` 的规模写在三处（`manual-library.md:186`、`special-devices.md:30`、
`manual-index-notes.md:128`），都是 **10 本 / 390 页 / 5517 行**。行数、`SM` 2205、
`SD` 3312 现场复算全部吻合——只有页数我数出 **331**。

差 59。原因是 `devices()` 返回的 `page` 是 `text/34001.html` 这种——**不含书号**：

| 算法 | 结果 |
|---|---|
| 全局 `len({r["page"] for r in rows})` | 331 |
| 按书 `sum(len(pages[b]) for b in books)` | **390** |

实测 **59 个 url 被两本书共用**（`text/34001.html` 同时在 `SH081316CHN` 与
`SH082504CHN` 里）。文档的 390 是对的。**这条差点让我把对的改成错的**，所以进了
`pitfalls.md` #333。

### 真错：两种切法混在一句话里

`manual-index-notes.md:128` 原来这么写：

> 全库 **10 本手册 / 390 页 / 5517 行**…FX5 应用篇 45 页 1387 行、iQ-R/iQ-L/MX 的
> 「特殊寄存器一览」294 页 3895 行、**另有**只印编号和名称的简表 726 行。

「另有」读起来是第三类独立内容，实际：

| 切法 | 分项 | 合计 |
|---|---|---|
| 按书 | 45 页 1387 行 + 294 页 3895 行 + 51 页 235 行 | 390 / 5517 |
| 按 `shape` | `fx5` 1357 + `register` 3434 + `brief` 726 | 5517 |

`brief` 那 726 行里 **510 行就在前面那 8 本书内**（FX5 书 30 + iQ-R/iQ-L/MX 480）。
两种切法各自互斥、各自加总等于总数，**跨切法不能相加**。`manual-library.md:190-196`
本来是对的（两种口径分开写、加总写清），只有这一处混了。

### 判据：三条，其中一条不测文档

`DeviceInventoryTests`：

1. `test_counts_derive_from_the_library`——真值从手册现场算，三种加总必须都等于 5517
   （按 `shape`、按 `SM`/`SD` 前缀、按书分组）；
2. `test_page_count_dedups_per_book_not_globally`——**不测文档，测自己**：断言
   「390 − 331 == 跨书共用 url 数」。判据如果也用全局去重，会把写对的文档判成错的，
   比没有判据更糟；
3. `test_every_statement_agrees`——六种声明形状，每处都要与真值一致。

| 形状 | 今天命中 | 下限 |
|---|---|---|
| `N 本 / N 页 / N 行` | 3 | 3 |
| 全库 `SM` / `SD` | 3 | 3 |
| 一本书的 `SM`/`SD` 拆分 | 1 | 1 |
| `全库按 shape 分：` 三分 | 2 | 2 |
| 单条 `` `fx5` N 行 `` | 3 | 3 |
| `N 页 N 行 = shape + brief` | 2 | 2 |

**六条全部压在下限上**——少一处就红，这是有意的：句子被改写时守卫要立刻叫。

### 两次误报，都是「分不清全库和分书」

- `SM_SD_RE` 第一版把 `special-devices.md`「FX5 应用篇那本占 1387 行（`SM` 528、
  `SD` 859）」判成「全库 SM/SD 写错」。修法：只收 `SM` 前 60 字内有「全库」的。
- 加 `BOOK_SM_SD_RE` 之后，全库那句 `5517 行**（`SM` 2205、`SD` 3312` 也是同一个
  形状，被当成「一本书的拆分」。修法：反向排除——前 60 字内有「全库」就跳过。

同一个窗口，两个方向各用一次。

### 变异 +3（76）

- 设备表页数按全局去重写（390 → 331）；
- `shape` 三分的行数写错（`brief` 726 → 725）；
- **判据把页数改成全局去重**（改的是源码，验第二条用例能不能发现口径被换）。

### 顺带修：pitfalls 目录上界

新增 #333 后，导语「（001–332）」、目录「（021–332）」「（301–332）」三处上界要跟到
333，「第四节有 312 条」→ 313。改的时候 `JudgeMutationCaseTests` 当场抓到一条变异
锚点过期（`节内编号连续（001–332）` 命中 0 次）、`JudgeOwnCountTests` 抓到注释里的
332——**两条都是判据自己抓到自己**。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1255**（+3） |
| `discover` | **2510** = 1255×2（实跑确认，不是乘出来的） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **76 / 76**（+3） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.26] — 2026-11-29

### 同一个数写在三处，判据只看一处

`test_readme_states_the_right_number_of_clis` 这个名字就写着它的边界：**只看 README**。
而「17 个 CLI」这个事实写在三个地方：

| 位置 | 写法 | 被守？ |
|---|---|---|
| `scripts/README.md:77` | 「17 个 CLI 全挂了 `--version`」 | ✅ |
| `SKILL.md:139` | 「17 个 CLI 都挂 `--version`」 | ❌ |
| `references/tools.md:27` | 「17 个命令行脚本全都挂 `--version`」 | ❌ |

判据的正则 `(\d+)\s*个\s*CLI` 也认不出第三种写法。**同一条事实，三种措辞，一条判据。**

「13 个带 `--json` 的脚本」更彻底：**一处判据都没有**，而它写在 `SKILL.md` 和
`tools.md` 两处现在时的规范句里。

### 改成扫全包，两种写法都认

`test_docs_state_the_right_number_of_clis` + `test_docs_state_the_right_number_of_json_scripts`，
扫 `living_docs()` 全量，正则认 `N 个 CLI` 和 `N 个命令行脚本`。

### 难点是分清「现在有几个」和「当年有几个」

同一句话里既有现在时也有历史：

- `tools.md:28`「13 个带 `--json` 的脚本，**成功、失败、每个模式**下 stdout 都必须是…」
  是现在时的规范句，可**句尾还有**「（1.125.0 之前 13 个脚本全是这样）」；
- `pitfalls.md` 和 `manual-index-notes.md` 各有「13 个脚本各喂一个必然失败的输入，
  7 个 stdout 空白」——那是**叙事**，讲当年实测，数变了也不该红。

两个过滤器，都只作用在**匹配点前后 60 字**：

1. 含 `之前` / `当时` / `以前` → 判为历史，跳过；
2. 不含 `都` / `全` / `必须` → 判为叙事，跳过。

第一版按**整行**判，`tools.md:28` 那行太长、句尾的「之前」把整句现在时的话判成了历史，
下限当场报「只扫到 1 处」。**窗口要围着证据，不要围着排版**——这是 1.152.19 那条
「按行切会错」的第三次出现。

变异 +2（73）：`SKILL.md` 的 17 改 16 / `tools.md` 的 13 改 12，两条都必须红。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1252**（净 +1：CLI 数扫全包、`--json` 数新增） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **73 / 73**（+2：CLI 数 / `--json` 数） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.25] — 2026-11-29

### 「5 项测试钉住」——三处写死，没人守

`SKILL.md` 两处、`open-interface.md` 一处都写着「护栏靠槽白名单（**5 项测试**钉住）」。

今天数出来正好 5。但这是**写死的数**：谁往 `GXW3WriteCapabilityTests` 里加一条用例，
三处同时过期，而没有任何检查会红。`pitfalls.md` #243 说过「凡是「每个 X 都 Y」这种话，
要么配一条检查，要么别写」——**写死计数是同一件事的另一种形态**。

`JudgeOwnCountTests` 守的是**判据源码注释**里的数，这一批是**文档正文**里的数。
两者扫描范围不重叠（`living_docs()` 不含 `evals/`），所以前者一直看不见它们。

### 顺带发现：两处连类名都没点

写判据时才发现 `SKILL.md` 那两处只写了「5 项测试」，**没说是哪个类**——读者没法核，
判据也没法核。补上 `GXW3WriteCapabilityTests`（`open-interface.md` 本来就有）。

**点了名才可核，可核才谈得上守。** 这不是为了判据方便——一条「有 5 项测试」的声明
如果找不到那 5 项，它对读者和对判据一样没用。

### 判据：`NamedTestCountClaimTests`

扫「`N 项测试`」，前后 120 字内找 `XxxTests` 类名；找到就 AST 解析定义它的文件，
数类体里 `def test_` 的个数，比对。**找不到类名的声明跳过**——「有 5 项测试」不点名，
硬报错只会逼人删掉那句话；下限只按**能核的**算（今天 3 处）。

变异 +1（71）：把 `open-interface.md` 的 5 改成 6，判据必须红。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1251**（+1：文档测试计数） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **71 / 71**（+1：测试计数写错） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.24] — 2026-11-29

### 写了纪律，没人守

`open-interface-catalog.md` 和 `open-interface.md` 都写着同一条硬纪律：

> 说「302」时必须说明是类型库口径；说「321」时必须带「GX Works3 1.130L +
> 32 位宿主 `Get-Member`」。两个数字不能混用，也不能互相否证。

**这条纪律一条判据都没有。** 而 `pitfalls.md` #243 早就记过「规矩写下来了，只对写规矩
那天生效」——同一个毛病，换了个位置。

量了 22 处方法数引用，2 处确实没带口径：

| 位置 | 原文 | 问题 |
|---|---|---|
| `task-routing.md` | 「`byte[32]` 阻塞与 302 个方法签名看 `open-interface.md`」 | 路由行里裸写 302 |
| `github-directions-2026-11-27.md` | 「不把 `py-gxw3call` 的 302 个方法当 302 项已验证能力」 | 引用第三方 README 的数，没标「第三方口径、本包未复现」 |

两处都不是笔误，是**数字单独出现时读者没法判断它和另一个数是什么关系**——于是
「302 vs 321 到底哪个对」这个已经解决的问题会被重新问一遍。

### 判据：`MethodCountDisciplineTests`

扫每个 `302` / `321`，前后 30 字内有「方法」或「签名」就算它在讲方法数，此时
前后 80 字内必须有口径词：

| 数字 | 可接受的口径词 |
|---|---|
| `302` | `类型库` / `业务方法` / `口径` |
| `321` | `Get-Member` / `32 位宿主` / `口径` |

`321` 接受「32 位宿主」是有意的：那正是它的**操作前提**（64 位宿主里根本数不出来），
写「32 位宿主里实测 321 个 IDispatch 方法」已经足够定位口径，不必再逼人加 `Get-Member`。
**判据要守的是「读者分得清」，不是「字面完全符合某句话」。**

`pitfalls.md` 里「302.」这种**条目编号**不算——正则加了前后不是数字或点的断言。

变异 +1（70）：把 `task-routing.md` 那处口径词删掉，判据必须红。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1250**（+1：方法数要带口径） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **70 / 70**（+1：方法数丢掉口径） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.23] — 2026-11-29

### 环境版本六处写死，没有一个检查会红

`gx3-and-tools.md`、`learning-path.md`、`official-resources.md`、`open-interface.md` 里写着
「本机 GX Works3 `1.130L`」「GX Works2 `1.635M`」。这是**环境事实**——换一台装 1.135L 的
机器，整包文档同时在六处过期，而**没有任何检查会红**。C11 守的是「工具数 vs 实测」，
环境版本这一半一直是空的。

能核是因为三菱把版本写进了注册表：

```
HKLM\SOFTWARE\WOW6432Node\Mitsubishi\SWnDN-GPPW3\CurrentVersion
    MajorVersion = 1      MinorVersion = 130L      →  1.130L
HKLM\SOFTWARE\WOW6432Node\Mitsubishi\SWnDN-GPPW2\CurrentVersion
    MajorVersion = 1      MinorVersion = 635M      →  1.635M
```

现场读出来：`1.130L` / `1.635M`，与文档一致。

### 判据两层

`InstalledVersionClaimTests`：

1. **写了就得对**：扫「`本机` 之后 25 字内的 `1.xxxX`」，与注册表比对。
2. **没写也不行**：每个已装版本都必须在活文档里出现过。只查「写了但写错」不够——
   机器升到 1.135L、文档一个字没改，第 1 层一句都扫不到。

没装软件或非 Windows 时 `skipTest`，不染红别人的机器。

### 第一版把历史版本全判成错

第一版按「产品名之后 60 字内的所有 `1.xxxX`」扫，一次报 6 条「不一致」：

```
open-interface.md：写 GX Works3 1.123D，本机注册表是 1.130L   ← 第三方记录
pitfalls.md：写 GX Works3 1.085P，本机注册表是 1.130L        ← 「1.085P 以下不兼容」
```

这些全是**历史对照**，不是本机声明。而 `pitfalls.md` 那句最刁：「1.085P 以下不兼容；
本机 1.130L 正常」——两个版本相距 14 字，**靠距离分不开，只能靠方向**：`本机` 在前，
所以只认「`本机` 之后」的那个。

还有一处反方向：`official-resources.md` 写「本机实测：GX Works3 `1.130L`」——产品名在
`本机` **之后**。所以产品名的查找窗口取「本机之前 80 字 + 到版本之前」，两头都找。

**这条判据的两次返工都是同一个原因：自然语言的语序不固定。** 判据要能容忍「本机…GX Works3」
和「GX Works3…本机」两种写法，而只拒绝「1.085P 以下…本机 1.130L」这种。

### `1.130.04600` 这个 build 号核不了

注册表里只有 `1.130L`，`04600` 在注册表、`AddonInfo`、`GXW3.exe` 版本资源里都找不到——
它只能来自「关于」对话框。所以：

- 判据**只核 L / M 版本号**，不核 build 号；
- `official-resources.md` 那处改成写清**每个数从哪来**（注册表键名可复跑 / build 号只在对话框），
  而不是含糊的「本机实测」。

**核不了的数不要用「实测」两个字裹着**——那会让人以为复跑过。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1249**（+1：本机软件版本） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **69 / 69**（+1：本机版本写错） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.22] — 2026-11-29

### 盘上有、文档里没有，等于它不存在

扫「文档提到的脚本 vs 盘上的脚本」时，反过来查了一遍：`scripts/*.py` 里 **21 个脚本，
`scripts/README.md` 一次没提的有 3 个**。

| 模块 | 干什么 | 谁在用 |
|---|---|---|
| `cli_fail.py` | 失败出口：人话走 stderr，`--json` 另给一份带 `error`/`exit_code` 的结构 | **20 个脚本** |
| `param_db.py` | 读 GX Works3 的 `ParameterDB.db`，把 `.w3pa` 的节点 ID 翻成 `NID_*` 名字 | `review_program.py` |
| `plcopen_xml.py` | 解析 `ExportProjectXml` 的产物（三菱方言，不是标准 PLCopen TC6） | 3 个脚本 |

三个都有完整 docstring、都在被 import。**后果不是「少一段说明」，是「查的人不会知道它存在」**：
`ls scripts/` 不是任何人查能力的第一动作，`README` 才是。而这三个恰好都是「不知道就会
重写一遍」的东西——`cli_fail.py` 的 docstring 里就写着，收进来之前 `review_program.py`
和 `ld_to_instructions.py` 各写了一份几乎相同的私有实现。**重写第二份实现，就是两份事实。**

### 补一节「库内模块」

`scripts/README.md` 第一节末尾新增「库内模块（有接口、不直接给命令行）」表：模块 / 公开接口 /
干什么 / 谁在用。**公开接口一栏是给 `grep` 用的**——想看 `param_db` 能干什么，不用打开文件。

### 判据：`ScriptInventoryTests`

两条：

1. 每个 `scripts/*.py` 的**基名**必须在 `scripts/README.md` 里出现（写成 `cli_fail.py`
   或 `scripts/cli_fail.py` 都算）。另加下限「至少 21 个」——否则 `glob` 扫空时
   「空集合全部满足」会让这条判据永远绿。
2. 本文件里写的 `scripts/xxx.py` 路径**必须真的存在**——防「删了脚本忘了删文档」。

变异两条（66 → **68**）：把 `cli_fail.py` 那一行的名字改掉（漏一个模块）/ 在表里塞一个
`scripts/no_such_script.py`（文档写了不存在的）。`--only 脚本清单` 与
`--only 文档写了不存在` 分别验过。

### 顺带核过的负结果

`SKILL.md` 里有 6 个脚本没被提到（`cross_validate_channels.py`、`gxw3_export_all32.py`、
`ld_to_instructions.py`、`param_db.py`、`plcopen_xml.py`、`scan_instructions.py`）。
**这不判为缺陷**：入口文件不该列全部脚本（它已经有「能力 → 去哪看」的路由表），
脚本清单的权威副本是 `scripts/README.md`。**两处都列才是两份事实。**

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1248**（+2：每个脚本都要点名 / 文档不许写不存在的脚本） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **68 / 68**（+2：漏一个模块 / 塞一个不存在的） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.21] — 2026-11-29

### 写死的「当前体量」会变成假话

扫百分比声明时顺手核了一条：`pitfalls.md` #240 写

> `SKILL.md` 33,230 字符，其中**一节占 66%**（本地工具 21,992）

现场数：**14,987 字符**。那一节后来拆走了，这句话就从「记录」变成了**假话**——
而且是**现在时**写的，读的人不会怀疑，也不会去量。

`FileSizeClaimTests` 守的是 `N KB`，这是同一个毛病换个单位（`N 字符`）。

### 不钉死数字，守形式

**钉死会逼着每版改断言**：文档一编辑体量就变，判据跟着红，最后一定有人把它放宽或删掉
——那就是 1.152.17 记过的「松一档等于没守」的反面：**守不住的东西不如不守，改成守得住的形式**。

所以 `SnapshotClaimTests` 守的是：**带文件名、单位是「字符」的声明，同一段里必须有时间标记**
（`当时` / `1.1xx.0` / `快照` / `量过一次`）。数可以写，但读的人要知道它不是现状。

`pitfalls.md` #242 早就是这个写法（「那组分布数字是**当时的快照，不要拿来对照现在**」）——
这条判据把那个已经存在的习惯变成硬约束。

跳过两类：上限类写法（`≤12000 字符`、`超 12000 字符`）是阈值不是测量值；没有文件名的
泛称（「一万五千字」）抓不到。

### 顺带

#240 改成「1.150.0 当时量过：…」并在句末补一句「那三个数是当时的快照，不要拿来对照现在」。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1246**（+1：体量声明要标快照） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **66 / 66**（+1：体量声明不带时间点） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.20] — 2026-11-29

### 同一件事写在四处，三个数对不上

上一版收尾时我换了个透镜：不查「有没有写」，查**跨文档的近似重复句子**——把活文档切成
句子（跳过表格、引用、标题行，行内代码换成 `X`），两两算 `difflib` 相似度 ≥ 0.85 的对。
26 对里绝大多数是 `open-interface-catalog.md` 的方法表行（不同方法数自然相似），但有一对
是真东西：

```
0.976  pitfalls.md | special-devices.md
   A: 所以 **X～X 与 X 没有单独的禁止位**——想屏蔽只能靠 X 或不让它触发。
   B: 所以 **X～X 和 X 没有单独的禁止位**——想屏蔽只能靠 X 或不让它触发。
```

顺着查下去，同一件事（`FX5U/ FX5UC` 一列两型号）在四处写了**三个不同的数**：

| 位置 | 仅FX5U 脚注 | CH2 脚注 | 规模 |
|---|---|---|---|
| `manual-library.md` §6 | 54 行 | 134 行 | FX5 应用篇 1387 行里 188 行（14%） |
| `manual-index-notes.md` | 54 行 | 134 行 | 188 行（14%，分母 1387） |
| `pitfalls.md` #158 | **53 行** | 134 行 | **全库 1097 行里 188 行（17%）** |
| `special-devices.md` §3 | — | — | **全库 188 行** |

### 现场复算，才知道谁对

不能靠「三比一」投票。写脚本从手册算：`Catalog.devices()` 里 `shape == "fx5"` 最多的
那本（FX5 应用篇）——

```python
merged = [r for r in fx5
          if r["support"].get("FX5U/ FX5UC") == "○"
          and ("仅FX5U" in notes(r) or "FX5UC" in notes(r))]
```

| 量 | 复算值 |
|---|---|
| 该本总行数 | **1387** |
| 有型号列的行（`shape == "fx5"`） | 1357 |
| 脚注「仅FX5U CPU模块支持。」 | **54** 行 |
| 脚注「…CH2的软元件。」 | **134** 行 |
| 合并列 ○ 且脚注只限一个 | **188** 行 |
| 188 ÷ 1387 | **13.6% → 14%** |

**四个数全对得上 `manual-library.md`，`pitfalls.md` #158 三处全错。** 而错的根源它自己
记过：`pitfalls.md` #162 写着「第一次数出来 1150 行，实际解析出 1097 行——差的 53 正好是
53 张表每张多算了一行型号表头」。**1097 是另一个口径（去表头后的解析行数），被搬来当了
「全库」的分母**；188 和 17% 都是照着这个错分母算出来的。

`special-devices.md` 的错法不同：数字对，**范围错**——188 是**一本**手册里的行数，
写成「全库」等于把一本的数冒充成全部。

### 修法与判据

三处改成与复算一致（53→54、1097→1387、17%→14%、「全库」→「FX5 应用篇 … 行里」）。
另加 `MergedColumnFactTests` 两条：

1. `test_counts_derive_from_the_library`：真值必须能**现场从手册算出来**，且自洽
   （`merged ≤ with_column ≤ total`）。**按结构认手册不按书号认**——书号随版本变，
   「`shape == "fx5"` 行最多」才是 FX5 应用篇的特征。没装手册就 `skipTest`，不染红别人的机器。
2. `test_every_statement_agrees`：每一处写这组数的句子都要与真值一致，且
   **「188 行」那句必须点明范围是 FX5 应用篇**（附近 120 字里不许出现「全库」）。

两条共用同一个 `_facts()`——**「判据数的」和「守卫数的」不许分成两份事实**，
这正是本版要防的那个错。

### 又踩一次「按行扫」

`test_every_statement_agrees` 第一版按行扫，下限当场报「只扫到 2 处 CH2 声明（至少 3 处）」。
原因是 `manual-library.md` 里「（134 行）」正好在**下一行开头**——中文段落折行把一句话
断在两行。改成整篇正则 + `\s*` 允许换行 + 前后 120 字窗口判范围。

**同一版里「按行扫」错了两次**（上一版是括号配对，这一版是脚注声明）。规律很清楚：
**只要判据关心的是「一句话」，就不能按行切；中文散文的换行位置由排版决定，不由语义决定。**

### 顺带核过的负结果

- 文档里点名的 19 个 `test_` 名字，9 个「找不到定义」——全是**模块名**（`test_claims.py`
  之类）和参数名 `test_id`，没有悬空引用；
- `open-interface-catalog.md` 内部那些 0.99 相似度的对，是不同方法的方法数表格行，
  不是重复事实（`X 个业务方法` 里的数字本来就该不同）。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1245**（+2：真值复算 / 各处一致） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **65 / 65**（+2：脚注写回 53 / 分母写回「全库 1097 行」） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.19] — 2026-11-29

### 「今天 0 处」这条判据，怎么才不是空转

前十八版补的都是「有东西但没守」。这一版补的是**另一头**：`SKILL.md`、`scripts/README.md`、
`references/*.md` 这 24 份活文档，**正文里一处机械瑕疵都没有**——半角标点混进中文 0 处、
功能词叠字 0 处、括号内侧空格 0 处、标点前空格与重复标点 0 处。**全 0。**

问题来了：写一条「这四类必须 0 处」的判据，今天当然是绿的，可它**凭什么证明自己会红**？
正则写错成永不命中，它也是绿的。这正是 1.152.16 那轮「空转放行」审计抓的东西，
只不过这次是我自己要写一条**天生 0 命中**的判据。

### 正向对照：每条规则先喂一个坏样本

`RULES` 每条从 `(名字, 正则)` 变成 `(名字, 正则, 坏样本, 好样本)`：

```python
("中文里的半角标点",
 re.compile(r"[\u4e00-\u9fff][,;:!?](?=[\u4e00-\u9fff])"),
 "先把参数读出来,再判断", "先把参数读出来，再判断"),
("功能词叠字",
 re.compile(r"([的了是在和与就都也很把被对从向为])\1"),
 "这是最重的的问题", "这是最重要的问题"),
```

`test_every_rule_catches_its_bad_sample` 断言两件事：坏样本**必须**命中 ≥1，好样本**必须**
命中 0。坏样本是好样本的最小改动——只差那一处瑕疵，红的时候才确定是因为这一处。

**这是这条判据唯一能自证的地方**。把叠字正则的字符类改成 `[ZZZ]`（永不命中），
四条规则里只有它一条红，报：

```
AssertionError: 0 not greater than or equal to 1 : 规则「功能词叠字」咬不住自己的坏样本
'这是最重的的问题'——正则失效了，下面的「今天 0 处」等于没查
```

### 剥除与替换不是一回事

第一版为了「代码里的不算散文」，把行内代码**直接删掉**：

```python
re.sub(r"`[^`\n]*`", "", text)      # 错
```

于是 `CHANGELOG.md` 里 `` `「` `` 这种被剥得只剩空，括号计数 **2444 vs 2443** 差一个，
判据报「括号不配对」——**而文档是对的，是扫描器把证据删了**。改成替换成占位符 `X`
立刻归零：

```python
re.sub(r"`[^`\n]*`", "X", text)     # 对
```

占位符保留了「这里原来有个符号」的位置信息。**剥除会改变计数，替换不会——凡是要数
配对、数长度、数位置的判据，都必须替换。**

### 一个变异顺手抓到了「假绿」

验「剥除没把文档吃掉」这条时，把 `FENCE_RE` 的 `.*?` 改成贪婪的 `.*`：

```
AssertionError: ['README.md：原文 40730 字符，剥完只剩 5092（12.5% < 30%）']
```

`README.md` 从 40,730 字符被吃到 5,092。**关键是：另外四条断言全绿**——它们扫的是一片
空白，「0 处瑕疵」当然成立。所以 `test_strip_does_not_eat_the_document` 不是锦上添花，
它是**上面三条「0 处」的前提**：剥完得还剩东西，那三条才算查过。

保留比例的下限取 30%：今天最薄的一篇是 `project-index.md` **43.4%**（行内代码密集，
`X` 占了大半），`README.md` 53.1%、`open-interface.md` 58.5%。30% 是「没吃掉整篇」的
下限，不是精度要求。

### 括号按整篇数，不按行数

中文段落一换行，一对括号就分在上下两行，按行数必然误报。改成整篇数 `（` 与 `）`
的个数，今天 24 篇全配对。验红：删掉 `task-routing.md` 里一个 `）` →

```
AssertionError: ['task-routing.md：`（` 23 个，`）` 22 个']
```

### 五条用例

| 用例 | 钉住的事 |
|---|---|
| `test_every_rule_catches_its_bad_sample` | 每条规则咬得住坏样本、放得过好样本（防空转） |
| `test_rules_skip_code` | 行内代码与围栏里的 `中文,中文` 不算瑕疵 |
| `test_no_rule_fires_in_living_docs` | 24 篇正文四类规则全 0，且扫到的篇数 ≥ 20 |
| `test_brackets_balance_in_every_document` | 整篇 `（`/`）` 个数相等 |
| `test_strip_does_not_eat_the_document` | 每篇剥完至少剩原长 30% |

变异六条（`run_judge_mutation.py`，57 → **63**）：散文里写半角逗号 / 出现叠字 / 少一个
右括号 / 剥围栏改成贪婪 / 叠字正则写坏成永不命中 / 测试把 cwd 当路径根。
`--only 散文`、`--only 剥围栏`、`--only cwd` 分别验过。

### 顺带更正的两个派生数

`references/tools.md` 里有一句「`Ran 2474 tests` 正好是 1237×2」——**它是 1237 的派生副本**。
回归涨到 1242 时这句话不会自己变，所以一起改成 2484 / 1242×2。**派生数比原始数更危险：
它看上去是「算出来的」，其实也是手抄的。**

### 顺手修掉：五条用例依赖 cwd

改完文档后我按习惯从 `evals/` 目录跑 `python -m unittest test_package_check`，
6 条红：5 条 `test_probe_*` + 我新写的散文判据。散文那条是真违规（见下），
但 **5 条 probe 跟我改的东西毫无关系**。

查下去：`_probe()` 用 `Path(".")` 找探针 CLI，从 `evals/` 跑时 `./scripts/…`
不存在，探针判 `W11 找不到探针 CLI`。还有一处 `test_probe_notes_only_list_servers_that_matched`
直接写了 `probe_mcp_tools(Path("."), notes=notes)`。全量回归从包根跑，所以这两处
**从来没暴露过**。

改成 `Path(__file__).resolve().parents[1]`（包根）。两个 cwd 各跑一遍，都是
**139 项 OK**。

**这类缺陷的坏处不是「跑不起来」，是「跑错目录被报成包坏了」**——红灯一多就没人看了，
而这次我自己就被骗了一下，先去怀疑刚写的判据。

改完再加一条守卫 `CwdIndependenceTests`：用 `ast` 走 `evals/*.py` 与 `tests/*.py`，
找 `Path(".")` / `Path("..")` / `os.getcwd()`。**用 `ast` 不用正则**，是因为正则会把
这条判据自己 docstring 里「不许写 `Path(".")`」那句也抓进来——判据的说明文字里必须
能提那个词，否则它没法解释自己。

写这条守卫时又发现两处更隐蔽的：`test_probe_garbage_stdout_is_warn_not_crash` 与
`test_probe_timeout_is_warn_not_crash` 也传 `Path(".")`。它们**期望** `W11`，所以从
`evals/` 跑照样绿——但 `W11` 来自「找不到 CLI」，不是「stdout 是垃圾」。
**用例绿着，测的是另一条分支。** 这种绿比红危险得多：红会有人查，绿的没人查。

### 判据十分钟就抓到了我

`scripts/README.md` 那段散文卫生说明的第一稿，我为了讲清「叠字」是什么，把那个词
连写了两遍当例子：

```
AssertionError: ['README.md：功能词叠字 —— …功能词叠字（「的的」「而且而」）…']
```

**讲一条规则的时候原样抄了一遍违规样本**，于是自己违规。这和 1.152.13 那条教训
（「引用一个错句子，会把错句子变成第二份副本」）是同一件事的镜像。

改法不是给判据开白名单（`「」` 里的内容跳过多方便，也就会漏掉真正抄在引号里的瑕疵），
而是**改措辞**：说明「叠字」时只说「同一个功能词连写两遍」，不写实例。
**判据逼你不许把瑕疵原样抄进文档，这个副作用是好的**——抄一遍就多一份可被复制传播的坏样本。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1243**（+6：散文卫生五条 + cwd 守卫一条），165 秒 |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **63 / 63**（+6：半角逗号 / 叠字 / 少括号 / 贪婪剥除 / 正则失效 / cwd 当根） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.18] — 2026-11-29

### 三张勾选表，只测过一张

`review_program.py` 的 `AXIS_OUTPUT_NODES` 有三张「输出确认」表：

```python
AXIS_OUTPUT_NODES = (
    "NID_HSIO_OCheck_C%dPulseOutputPulse",
    "NID_HSIO_OCheck_C%dPulseOutputCw",
    "NID_HSIO_OCheck_C%dPulseOutputCcw",
)
```

而 `test_review.py` 的 `axis_meta()` 夹具**只造第一张**（`PulseOutputPulse`）。
后两张一个用例都没跑过——`grep -rn "Cw\|Ccw" evals/*.py` 只命中一处，还是
那条「已知缺口」用例里的**注释文字**。

这不只是「覆盖率少一点」。上面那条已知缺口
（`test_axis_direction_only_counts_as_assigned_known_gap`）**不改的理由**是：

> 拿类推去收紧判据，会把 CW/CCW 模式（`Cw`/`Ccw` 两张表）误判成「没勾脉冲点」。

**这条推理依赖「`Cw`/`Ccw` 确实会被读到」，而这件事没人测过。** 推理依赖的东西
没人守着，等于整条理由悬空。

### 补四条用例，夹具按后缀造表

`axis_meta()` 加了 `suffixes` 参数（默认 `("Pulse",)`），`marks` 的键可以写成
`(轴号, 后缀)` 单独标某一张表。**三张表必须用不同节点 id**，否则 `values` 互相覆盖，
测出来的是「谁后写谁赢」。

新增四条：

| 用例 | 钉住的事 |
|---|---|
| `test_axis_config_reads_cw_table` | 只勾 `Cw` 也算已分配（CW/CCW 模式的出脉冲端子） |
| `test_axis_config_reads_ccw_table` | 同上，`Ccw` 那张 |
| `test_axis_config_all_three_tables_empty_is_unassigned` | 三张都在、都空 → 未分配（证明三张都真读了，不是读到第一张就返回） |
| `test_axis_config_ignores_other_output_check_tables` | 名字对不上的 `…PulseOutputX` 不算数（防「放宽成前缀匹配」） |

**写的时候踩了两次**：先把名字拼成 `NID_HSIO_OCheck_C%dPulseOutput%s` 又给后缀带了
`PulseOutput` 前缀，拼出 `…PulseOutputPulseOutputPulse`；改对了前缀又忘了后缀应该是
`Pulse` 而不是 `PulseOutputPulse`。两次都是**跑用例才发现**——夹具拼错时，用例是红
而不是静默通过，这点比什么都强。

变异两条（`run_judge_mutation.py`）：从 `AXIS_OUTPUT_NODES` 里删掉 `Cw` 那行 / 删掉
`Ccw` 那行，对应用例必须红。跑 `--only "轴输出确认"` → **通过 3 ｜ 失败 0**。

### 顺带关掉一个旧待办

「R25 只勾方向点也算已分配」这条，我之前一直记成「缺样本」。实际它**已经有用例**
（`test_axis_direction_only_counts_as_assigned_known_gap`），而且写了不改的完整理由。
是我自己的待办清单过期了，不是包缺东西。**待办也要对账，不然它会一直占着位置。**

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1237**（+4：Cw / Ccw / 三张都空 / 名字对不上） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **57 / 57**（+2：少了 Cw 表 / 少了 Ccw 表） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.17] — 2026-11-29

### 同一份文件，两处两个尺寸

`references/evidence-ledger.md` 是「约 20 KB」还是「26 KB」？文档里两个答案：

- `SKILL.md`：「`references/evidence-ledger.md`（**主索引 26 KB**，按 §N 找卷）」
- `task-routing.md`：「`evidence-ledger.md`（**主索引，约 20 KB**…）」

实际 **28,429 字节 = 28 KB**。两处都错，而且互相矛盾。

这个数不是装饰——它唯一的用途就是劝 agent「这份很大，别整篇加载」。写成 20 KB
会让 agent 觉得「两千行，读就读了」，**低估体量正好害在它想防的那件事上**。
已统一成 28 KB。

### 顺着查出「32 种功能指令」也是旧的

`task-routing.md` 的 M 行写「`library-instructions.md`（**32 种功能指令** → 工程）」，
而 `library-instructions.md` 自己第 94 行写着「全库共出现 **38** 种功能指令」，
第一节表格也正好 38 行数据。已改 32 → 38，并把「种功能指令」加进
`FactConsistencyTests`（推导方式是数第一节表格的数据行，不是抄那个数字）。

### 新判据：尺寸声明必须一致，而且不离谱

`FileSizeClaimTests`：扫每个 `N KB`，往前 60 字找最近的反引号 `.md`，记一笔
`{文件: [(文档, 写的数)]}`。两条断言——**同一文件各处写的数必须完全相同**，
**且离实际大小不超过 ±20%**。

### 两处判据自己的错，都是验红时才暴露的

1. **漏扫 `SKILL.md`**：`NAME_RE` 第一版只认裸文件名（不含 `/`），而 `SKILL.md` 那处写的是
   `` `references/evidence-ledger.md` ``——**带目录前缀，整条被跳过**。于是判据只看到
   `task-routing.md` 一处，「不一致」当然抓不到。验红时两条都是绿的，才发现是扫描器坏了。
   （这是 1.152.5 那条老教训的复现：**扫描器报「没事」时，先怀疑扫描器**。）

2. **容差太松**：第一版 `TOLERANCE = 0.30`。28 KB 写成 20 KB 差 28.6%，
   `28 × 0.30 = 8.4 > 8`，**刚好放过**。收到 0.20 才咬住：

   ```
   两处都写 20 KB → ['evidence-ledger.md：写 20 KB，实际 28 KB（SKILL.md）']
   ```

   「松一档等于没守」这话 1.152.16 刚记过一遍，隔一版又踩一次。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1233**（+1：尺寸声明） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **55 / 55**（+2：尺寸不一致 / 功能指令种数写回 32） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.16] — 2026-11-29

### 系统查一遍「空转放行」

1.152.15 的教训是「守卫失去目标却仍然全绿」。那就把这一类**系统查一遍**：写了个脚本
遍历 `evals/test_*.py` 的每个 `test_` 方法，找出「有循环、断言某个列表为空、但没校验
扫到了多少」的形状。

一次列出 30 条，逐条读过之后——**大部分是误报**（那些用例本来就该断言空：
`test_empty_dir_returns_no_rows`、`test_diff_identical_snapshots_has_no_change`…），
或者兄弟用例已经守着扫描数。真正没守的只有两条：

| 判据 | 空转后果 | 今天 |
|---|---|---|
| `FalseClaimTests` | `FORBIDDEN` 表被删空 → 一条都不查，全绿 | 3 条 |
| `PitfallGroupTests.test_group_ranges_match_their_items` | `_groups()` 解析不到标题 → `bad` 为空，看着像「全都对上了」 | 18 组 |

两条各补一条下限，验红（monkeypatch 把扫描函数换成返回空，不改文件）：

```
[scan_sites 空]  0 not greater than or equal to 8
[FORBIDDEN 空]   0 not greater than or equal to 3 : `FORBIDDEN` 只剩 0 条——删表不是修判据
[_groups 空]     0 not greater than or equal to 12 : 只解析到 0 组（今天 18 组）
```

### 我自己加的第三条守卫是重复的

审计脚本还把 `GateCountClaimTests.test_every_claim_matches_derived_count` 报了出来
（扫 10 处「N 项自检」，断言全对，没下限）。我给它加了一条 `>= 8`——**加完才发现
同一个类里早就有 `test_scan_actually_sees_the_claims` 在守这件事**。

这正是本包一直在批评的「同一件事写两处」：两处守卫，改一处漏一处。已撤掉我加的那条，
改成把既有的那条收紧。

### 松一档等于没守

既有那条的下限原来是 **5**（今天 10 处）。先收到 8 试，然后拿「把 `references/*.md`
整个从扫描范围里去掉」当变异去试——**只掉 2 处，8 ≥ 8，放过去了**。

改成**今天的实数 10** 才咬住：

```
通过 门禁声明的扫描范围缩了    test_scan_actually_sees_the_claims 报红
```

**一个中间数只是自我安慰**：它挡住「全崩」，挡不住「掉了一块」。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1232**（不变：只加下限，不增用例） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **53 / 53**（+3：FORBIDDEN 清空 / 标题解析失效 / 扫描范围缩了） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.15] — 2026-11-29

### 那张速查表的页号，有一半没人核过

`references/special-devices.md` 第五节是 18 行的 `SM` / `SD` 速查表，每行都写着
「这条在 `JY997D58701` 的哪一页」。台账里有 15 条 `doc` 指向这份文档——看上去
「基本都覆盖了」。逐行对了一遍才发现，**这 15 条里有 4 条说的是别的章节**
（`SD6020`、`SD6180`、`SM400`、`SM8000`），表里真正进台账的是 11 行。

剩下 7 行的情况还分两种：

| 行 | 台账里有吗 | 在哪 |
|---|---|---|
| `SM0` / `SM1`、`SM56`、`SD5500` | **有** | 但 `doc` 是 `error-codes.md` / `communication.md`，不是这张表 |
| `SM8040～SM8047`、`SM8048`/`SM8049`、`SM8056～SM8058`、`SD8000` | **没有** | 页号是当时 `--device` 现查的，之后没人核过 |

先逐页去手册里查了那 4 行——**页号全是对的**：

```
text/2B000.html  SM0 → 命中   SM56 → 命中
text/2B011.html  SM8040 → 命中   SM8048 → 命中   SM8056 → 命中
text/2C014.html  SD8000 → 命中
```

（`SM8057` 单独搜不中，因为手册写的是区间 `SM8056～SM8058`，只印端点。
这不是错，是**区间行本来就只能核端点**。）

### 补进台账，然后把「表 ↔ 台账」焊住

4 行各补一条（`dev-sm8040` / `dev-sm8048` / `dev-sm8056` / `dev-sd8000`），
`needle` 全部取手册原文，例如：

- `SM8040STL用：禁止转移`
- `SM8048报警器动作SM8049为ON且任意报警器(F)ON时为ON`
- `SD8000看门狗定时器看门狗定时器将被存储`

台账 64 → **68 条**。然后加判据 `QuickReferenceTableTests`：逐行取编号列的
第一个设备记号（`SM8040～SM8047` 取 `SM8040`），按 `dev-sm8040` / `sm8040` 两种 id
写法找条目，再要求**那条的 `page` 等于这一行写的页号**。

三种错都会红，两种验过：

```
改页号：['`SD8000`：表里写 text/2C013，台账写 text/2C014.html']
删条目：['`SM8040`～`SM8047`：台账里没有这条（试过 dev-sm8040 / sm8040）']
```

### 一个自己踩的坑：按 id 过滤会把原有的那条一起删掉

第一次补台账时我按「新加的 7 个 id」过滤回退，结果 `dev-sm0` 和 `dev-sm56`
**原本就存在**（`doc` 是 `error-codes.md`），一过滤两条一起没了，条数从 64 掉到 62。
发现方式是 `test_claims` 报 `id 重复：dev-sm0` ——**加之前没查重，加之后才报**。
已从 v1.152.14 的包里取回原始台账重做。教训：**改台账前先 `grep` 一下这个 id 在不在**。

### 更严重的一处：守卫失去了目标，却仍然全绿

改导语时我把「其中 15 条同时进了 `evals/claims.json`」整段重写掉了。那句话是
`FactConsistencyTests` 里一条事实的**唯一目标**——句子没了，那条事实就再也匹配不到
任何东西，于是它**空转，而且全绿**。

`FactConsistencyTests` 原来只统计总命中数（`total >= 2`），一条事实挂零不影响它。
现在**每条事实必须至少命中一次**，挂零直接红：

```
AssertionError: Lists differ:
['证据台账条数（正则 `条\s*「文档里的数字`，依据：`evals/claims.json` 的条目数）'] != []
```

那条失去目标的「`special-devices` 进台账的条数」事实已删掉——它想守的东西
（每一行都有台账）现在由 `QuickReferenceTableTests` 逐行守，比数总数强。
连带删掉两条重复/失效的变异（`48 → 50` 净增 2 条）。

**这一类洞和 1.152.13 的 `JudgeOwnCountTests` 是同一条**：`JudgeOwnCountTests` 从
一开始就要求「正则唯一命中，0 次也红」，而 `FactConsistencyTests` 没有——同一个包里的
两条判据，一条守住了这个洞，另一条没守。**判据之间的这种不一致，本身就是缺陷。**

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1232**（+1：速查表逐行对台账） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **50 / 50**（净 +2：+页号改错 +台账条目没了 +台账条数写回 64 +声明被改写；−2 失效/重复） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.14] — 2026-11-29

### 打错 `.json` 和打错 `.md` 一样坏，但只有后者被守

1.152.13 的 `InlineReferenceTests` 只认带前缀的 **`.md`**（86 处）。可正文里还有一批
同形状的委托：`` `evals/claims.json` ``、`` `scripts/review_program.py` ``、
`` `tests/golden/xxx.gx3` ``——**打错一个字母，坏处完全一样**。

放宽正则到「带前缀的任意扩展名（1–6 位）」之后：**180 处带前缀 + 93 处裸 `.md` = 273 处**，
今天 0 悬空。守的是下一次。

### 一次值得记下来的失败：不能放宽到「任何 `x.ext`」

第一版试过最省事的写法——只要反引号里像个文件名就要求它存在。结果扫出 **225 条「悬空」，
全是误报**：

| 误报类型 | 例子 | 为什么不该在本包里 |
|---|---|---|
| 版本号 | `1.130L`、`1.635M`、`1.130.04600` | 它不是文件 |
| 函数名 / 属性 | `json.loads`、`parser.error`、`G.RIRD` | 它是代码里的符号 |
| 手册页 | `text/2B011.html`、`i21.gif` | 在 e-Manual 库里，不在本包 |
| 用户机器上的 DLL / EXE | `GXW3Call.dll`、`Sim3Dlg.exe`、`cl.exe` | 本包不该有 |
| GX Works3 工程内部文件 | `_Project.txc`、`ParameterDB.db`、`UnitConfig.dat` | 是工程里的，不是本包的 |

所以边界定在**前缀**：`references/` `scripts/` `tests/` `evals/` 是「这是本包的文件」
的唯一可靠信号。裸文件名仍然只认 `.md`——那 93 处是文档之间互相点名，可靠；
再放宽就变成上面那张表。

### 台账条数：一直在长的数，没人看它

`references/tools.md` 写「`evals/claims.json`：**36 条**」，实际 **64 条**；
`references/special-devices.md` 写「其中 **11 条**同时进了 `evals/claims.json`」，
实际 **15 条**。两个数都随着 1.152.10 那一轮补页号涨过，**没有任何判据看它们**。

已把两条纳入 `FactConsistencyTests`（现在四条事实）：台账总条数、`doc` 指向
`special-devices.md` 的条数。验红：

```
tools.md 改回 36     → ["tools.md: '36 条「文档里的数字' 应为 64（依据：`evals/claims.json` 的条目数）"]
special-devices 改回 11 → ["special-devices.md: '11 条同时进了' 应为 15（依据：…）"]
```

**顺手记一个自己踩的坑**：`claims.json` 顶层是 `{schema, note, claims}`，**不是数组**。
第一版 `len(data)` 数出 3（三个键），当场报「3 != 64」。改成 `len(data["claims"])`。

### 把注释里的数改对，变异就指不准了

1.152.13 那两条变异把「今天 179 处（86 带前缀 + 93 裸名）」当锚点。这版把注释改成
「今天 273 处（180 带前缀 + 93 裸名）」，两条变异的锚点**当场命中 0 次**，
`JudgeMutationCaseTests.test_every_case_anchor_still_hits_exactly_once` 报红：

```
[('判据注释里的处数写错', 'evals/test_package_check.py', '原文命中 0 次'),
 ('判据注释里的声明被删掉', 'evals/test_package_check.py', '原文命中 0 次')]
```

**这正是 1.152.13 那条教训的反面**：那时说「引用一个错句子，会把错句子变成第二份副本」；
这次是「引用一个**对**句子，等于把那个数变成第二份副本」——数一变，副本就失效。
好在锚点唯一性有判据守着，失效是**响的**，不是静默跳过。锚点已同步到 273 / 180。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1231**（不变：只改判据覆盖面，不增用例） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **48 / 48**（+3：非 `.md` 路径打错 / 台账条数写回 36 / 写回 11） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.13] — 2026-11-29

### 判据自己的注释也在说事实，而没人守它

1.152.12 写完 `InlineReferenceTests`，它的 docstring 里写着「全包正文里有 **137 处**」
行内 `.md` 引用；同一个类的 `MIN_REFS` 注释写着「今天 166 处（86 带前缀 + 80 裸名）」。
实测是 **179 处（86 + 93）**——**同一个类里两句话互相矛盾，而且两句都错**。

顺着这条线把全包「今天 N」的说法逐个数了一遍，又抓到三处：

| 位置 | 注释写的 | 今天实际 | 差在哪 |
|---|---|---|---|
| `MIN_PAGES` | 今天 24 个 | **22** | 24 是 `living_docs()` 的总数（22 个参考页 + `SKILL.md` + `scripts/README.md`），这条判据数的是参考页 |
| `MIN_POINTERS` | 今天 180 处 | **182** | 1.152.4/1.152.5 加了几处 `§N` 引用，注释没跟 |
| `test_every_section_pointer_resolves` docstring | 只有 10 处（推翻表）是链接化过的 | 推翻表 **5 行** | 10 这个数没有出处，5 行是能数的 |

**这四处都不影响任何断言**，所以回归一路全绿。它们和 C4 是同一个洞——「文档写死的数
vs 源码实际」——只是这次「文档」换成了**判据自己的注释**：`living_docs()` 只收
`SKILL.md` / `scripts/README.md` / `references/*.md`，**不含 `evals/`**，
所以 C4 和 `FactConsistencyTests` 都扫不到这里。

### 新判据：注释里的数必须等于今天算出来的

`JudgeOwnCountTests` 一张表，六条事实：

| 名字 | 注释里那句 | 依据 |
|---|---|---|
| 参考页份数 | 今天 22 个 | `references/*.md` 去掉 `evidence-*` |
| 踩坑条目数 | 今天 332 条 | `pitfalls.md` 里 `001. ` 形状的行数 |
| §引用处数 | 今天 182 处 | `_pointer_docs()` 那批文档里 `§N` 的出现次数 |
| 审查判据条数 | 今天 26 条 | `review_program.py` 的 `R编号` 个数 |
| 行内引用三口径 | 今天 179 处（86 带前缀 + 93 裸名） | `InlineReferenceTests._refs()` |
| 开关三口径 | 81 个名字 / 133 处 / 18 个脚本 | `UndocumentedFlagTests._flags()` |

两条设计约束：

1. **算的部分不另写一份**。为此把三处扫描抽成方法（`InlineReferenceTests._refs()`、
   `EvidenceNumberingTests._pointer_docs()` / `_pointer_total()`），守卫直接问对应的
   判据类要数。抄第二遍就等于让「判据数的」和「守卫数的」分成两份事实——
   而那正是本版要防的那个错。
2. **正则必须唯一命中**。命中 0 次 = 声明被改写或删掉了（守卫失去目标，不能静默
   放行）；命中多次 = 同一句话抄了两份（又回到「改一处漏一处」）。

规矩也随之定下：**同一件事只在一处写确切数，别处提「一批」或指过去**。
`InlineReferenceTests` 的 docstring 已改成「有一批」，确切处数只留在 `MIN_REFS` 注释里。

### 守卫第一次跑就抓到了我自己

`JudgeOwnCountTests` 首版报「行内引用三口径：命中 2 次」。原因是**我在新类的
docstring 里引用旧错句时，把「今天 166 处（86 带前缀 + 80 裸名）」原样抄了进去**，
于是同一形状在文件里出现两次。改成「（括号里拆成 86 + 80）」后通过。

紧接着又报「参考页份数：注释写 24，实际 22」——`MIN_PAGES` 那处 24 本来就是错的，
是这张表把 1.152.9 之后一直没人发现的一个数翻了出来。

**手工验红**两条（均已还原）：

```
# 把 179 改成 178
AssertionError: Lists differ: ['行内引用三口径：注释写 (178, 86, 93)，今天实际 (179, 86,[53 chars]裸名）'] != []

# 把那句声明删掉
AssertionError: 0 != 1 : 行内引用三口径：这句声明在判据源码里命中 0 次（应为 1 次）——
0 次是声明被改写或删掉了（守卫失去目标，不能静默放行），多次是同一句话抄了两份
```

两条也都进了 `run_judge_mutation.py`，跑 `--only "判据注释"` → **通过 2 ｜ 失败 0**。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1231**（+1：注释计数守卫；另两处是 `_refs`/`_pointer_total` 抽取，不增项） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **45 / 45**（+2：注释处数写错 / 声明被删） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |



## [1.152.12] — 2026-11-29

### 委托出去了，就得保证被委托的那份是全的

`references/tools.md` 把 26 条判据的逐码含义**明确委托**给了 README：

> **26 项检查 `R01`–`R26`**，逐码含义、分区要求与闸门见 `scripts/README.md`。

委托一旦成立，README 就是这 26 条的唯一说明书。**新加一条 `R27` 而不写说明，
没有任何判据会红**——`tools.md` 那句「`R01`–`R26`」还会顺手把范围说错。
这是 1.152.2 补 `--flag` 时的同一类（代码做了、文档不知道），只是对象从开关换成了判据。

今天 26 条**全都在 README 里**（R05/R09/R10/R11/R14 只出现 1 次，但确实有）。
所以这条判据今天是绿的——它守的是下一次。

新判据 `ReviewRuleCoverageTests`：扫 `review_program.py` 的 `R编号`，逐个在 README 里找。
**手工验红**用的是最真实的场景：把源码里的 `"R26"` 改成 `"R27"`（模拟新增一条判据、
README 没动）→ `['R27'] != []`；已还原。

### 顺手把「N 项检查」纳入数字一致性

`FactConsistencyTests` 原来只认「N 条判据」，现在也认「N 项检查」——`SKILL.md`、
`tools.md`、`pitfalls.md` 三处「26 项检查」现在都被守着。

**一个必须排除的写法**：`pitfalls.md` 第 127 条有一句「加**第** 26 项检查时请顺带想一下」——
这是**序数**（第几条），不是计数（共几条）。不排除它，等判据变成 27 条那天，
这句历史陈述会被判成错。判据里用 `prefix.endswith("第")` 跳过，并写了注释。

两条都验过：`**26 项检查 `R01`` → `25` **红**；`加第 26 项检查` → `加第 25 项检查` **绿**（正确跳过）。

### 变异自己坏了，也是变异抓出来的

第一版「判据编号在 README 里没写」这条变异，我把 `` `R05` `` 改成了 `` `R05x` ``——
**`R05x` 里还含 `R05`**，判据照样绿，跑出来是「没咬住」。

按本包的规矩，「没咬住」要先怀疑**变异**而不是判据。改成 `` `Rxx` `` 之后立刻抓住。
**变异本身也是代码，也会写错**；`run_judge_mutation.py` 里那句「原文必须唯一命中」
只挡得住「命中 0 次或多次」，挡不住「改完还包含原串」这种语义失效。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1229**（+1：判据编号覆盖） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **42 / 42**（+2：README 漏判据编号 / N 项检查写错） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.11] — 2026-11-29

### 台账成了自我循环的证据

`evals/claims.json` 有两条判据在守：

- `test_every_claim_cites_a_book_its_doc_names`——**文档提到了这个书号**；
- `test_every_needle_is_in_its_page`——**手册那一页有这句话**。

两条都绿，仍然允许一种坏状态：**手册没变、书号还在，但文档里那句话被删了**。
台账继续全绿，而它守护的事实已经不在文档里——**台账变成了自我循环的证据**：
它证明「手册里确实这么写」，却不再证明「我们这么写了」。

新判据 `test_every_claim_still_appears_in_its_doc` 把两端连起来：`claim` 里那个带数字的
关键 token（`SM8031` / `2C014` / `5007` / `0x138F`）必须在 `doc` 里还能找到。
今天 **63 条有 token、0 条失配**，1 条（`frame-code`）因为 `claim` 里一个数字都没有被跳过
（跳过数上限 5，写死在判据里）。

**手工验红**：把 `special-devices.md` 里的 `SM8031` 全换成 `SM8099` →
`["dev-sm8031：references/special-devices.md 里已经没有 ['SM8031'] 中的任何一个"] != []`；
已还原。判据变异 +1（39 → **40**）。

**能力边界（写进 docstring）**：只证明「这个编号/地址还在文档里」，**不证明文档对它的描述
和 `claim` 一致**（写成「SM8031 = 锁存存储器全部清除」也照样绿）。描述对不对还得人读——
这也是为什么 `claim` 一栏要写成完整句子，而不是只写编号。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1228**（+1：台账与文档的双向连接） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **40 / 40**（+1：文档里删掉台账守护的编号） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.10] — 2026-11-29

### 「有出处」和「写出出处」是两件事

`special-devices.md` 开头写着「本文件里的每一行都来自本机 e-Manual 原文…**手册号与页码都在。
没有核对过的编号不写进来**」。翻开第五节那张 18 行的速查表——**只有 3 行在正文提到过页号**，
其余 15 行的页码只存在于当初那个人的脑子里。

这就是本包自己第 132 条踩坑说的：「凡是依据一栏写不出手册号和页码，就等于没写依据」。
**写不出页号的依据，下一个人没法复核**，和没有依据一样。

### 补的不是页号，是可复跑的核对

两条一起做：

1. **18 行全部补上页号**（`text/2B000` / `2B011` / `2C011` / `2C014`），每行都是
   `manual_index.py --device <编号>` 现查出来的，不是回忆；
2. **11 条进 `evals/claims.json`**（台账 53 → **64** 条）：SM8031 / 8032 / 8033 / 8034 /
   8039 / 8050 / 8059、SD8001 / 8010 / 8013 / 8063。`needle` 用手册原名，
   `python -m unittest test_claims` 会回手册**逐字**找一遍——找不到就红。

这一步的意义在于：页号抄对了也没人验，而 `test_every_needle_is_in_its_page` 是**真的去翻那一页**。
跑完 8 项全绿，说明 11 条 needle 都在它声明的那一页上。

### 新判据：速查表每行都得有页号

`test_claims.ClaimLedgerShapeTests.test_quick_reference_rows_all_carry_a_page`——
解析第五节那张表，每行必须有 `text/…` 页号。**手工验红**：删掉 `SD8063` 那行的页号 →
`['| \`SD8063\` | 串行通信出错代码（通道1） | \`R\` |  |'] != []`；已还原。判据变异 +1（38 → **39**）。

**能力边界（写进 docstring）**：只查「这一格有没有页号」，**不查页号对不对**。
对不对由台账那 11 条负责，其余行仍只能靠人用 `--device` 现查。

### 一个自己造的错，当场修了

第一次给表格加列时，我用 `line.rstrip("|").split("|")` 拆单元格，只取了第 1 和第 4 个，
**把「手册名」和「读写」两列整个吞掉**——表格从 4 列变 3 列，而文件语法完全合法、
自检也不会红（没有判据查「这张表有几列」）。发现方式是**改完立刻把那段打印出来看**。
重建成 5 列之后才提交。**这类「改完看着对、其实少了两列」的错，只能靠改完立刻读一遍。**

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1227**（+1：速查表页号判据） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **39 / 39**（+1：速查表某行丢了页号） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.9] — 2026-11-29

### 从「守句子」改成「守事实」

`FalseClaimTests` 的毛病是它守的是**句式**：我想到「只有 6 本」这个写法就守这一种，
换个说法（「六本手册」）立刻漏。1.152.8 的 docstring 里我自己写了这条边界，
这一版把它往前推一格。

`FactConsistencyTests` 换方向：**先把数从源码算出来，再去正文里抓所有提到这个事实的句子，
把数字抽出来比**。同一件事写成「26 条判据」还是「二十六条审查判据」，都跑不掉。

今天收两条（都能从源码算，不依赖装机环境）：

| 事实 | 源码推导 | 正文里几处 |
|---|---|---|
| 审查判据条数 | `review_program.py` 里的 `R编号` 个数 = **26** | 1 处（`error-codes.md`） |
| 挂了 `--version` 的 CLI 数 | `scripts/*.py` 里调 `add_version_argument(` 的文件数 = **17** | 2 处（`SKILL.md`、`scripts/README.md`） |

**手工验红**（三条，均已还原）：

| 变异 | 报错原文 |
|---|---|
| `26 条`→`25 条` | `["error-codes.md: '25 条\n判据' 应为 26（依据：…R编号 个数）"]` |
| `17 个 CLI`→`16 个 CLI` | `["README.md: '16 个 CLI' 应为 17（依据：…文件数）"]` |
| `17 个 CLI`→`十六个 CLI` | `["SKILL.md: '十六个 CLI' 应为 17"]` |

而把 `17 个 CLI` 改成**正确的**中文写法「十七个 CLI」→ **绿**。这正是这条判据比句式判据强的地方：
**它认数字，不认写法**。

### 第一版当场误报了一次

`gx3-and-tools.md` 有一句「一条判据覆盖跳级/同级重复/交叉闭合」——「一条」是**不定的「一」**，
不是计数。第一版没排除它，判据直接报「'一条判据' 应为 26」。

修法：`stated == 1` 跳过。理由写进注释——**计数写成 1 本来就没有意义**，跳过它不会漏掉真错。
这是「结构化判据」的代价：它比句式判据更容易误伤，每加一条都要先跑一遍看有没有 `一条` 这种不定用法。

### 顺手修第 242 条的现场计数

`pitfalls.md` 第 242 条讲「上限要从分布里取」，例子是「全库 380 节中位 1.7k、90% 分位 3.3k」。
这个数在 1.150.0 是真的，**现在文档改过好几轮，早就不是 380 了**——而它正是那条踩坑
自己反对的「把现场计数抄进正文」。

改成「1.150.0 画线时量过一次…」并点明「**那组分布数字是当时的快照，不要拿来对照现在**，
能留下来的只有方法：看分位数，不看最大值」。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1226**（+1：`FactConsistencyTests`） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **38 / 38**（+2：判据条数 / CLI 数写成中文十六） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.8] — 2026-11-29

### 台账说「这句已作废」，正文里那句还在

`evidence-ledger.md` 的「已被推翻的结论」表里，第三行明明白白写着：

> `evidence-2026-11-28.md` §九十一 | 「六张中断表：两本印了同一张」已过期 | 同卷 §一百二十七
> （收齐 `说明` 列后发现那两本差一个「之」字，全库已扩到 8 本 / 8 种内容）

而 `pitfalls.md` 第 177 条**还在教人这个错数**：「全库 97 本手册里只有 **6 本**印了中断指针表」。

这条踩坑记录本身没错（它讲的是「N 本手册有表 ≠ N 本手册」这个口径），错的是它拿了一个
**已经过期的具体数**当例子。台账记着「这句已作废」，**不等于正文里那句消失了**——
推翻表是索引，不是橡皮擦。

修法：改成 8 本，并补一句「**这个数还会变**：8 是 `--interrupt` 当场数出来的，别在别处
写死（写死就会像本条一样，等下一次扩面时过期）」。这才是这条踩坑该留下的东西：
**别把现场计数抄进正文**，不是「把 6 改成 8」。

### `FalseClaimTests` 扩到三条

1.152.7 收了两条（`全(是|都|为)中文`、`没有英文手册`）。这次加第三条，一次管三种写法：

```
只有 6 本 | 六张中断表 | 两本印了同一张
```

**手工验红**：把 8 本改回 6 本 → `["pitfalls.md: '只有 6 本' —— 1.114.0 起是 8 本手册…"] != []`；
已还原。判据变异 +1（35 → **36**）。

**能力边界写进 docstring**：这条只能守「写回原话」。**换个说法描述同一个错事实抓不住**
（把「只有 6 本」写成「六本手册」就漏了）——所以每加一条都要顺手想一遍还有没有别的写法。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | 1225（本版没加用例，只改了 `FORBIDDEN` 表） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **36 / 36**（+1：把已被推翻的中断表数量写回正文） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.7] — 2026-11-29

### 一个错的前提，把正确结论也变成不可信的

`communication.md` 讲 MX Component 那两个端口公式的来源，写着：

> 这两本是英文手册，本机手册库没有（**97 本全是中文版**），所以「0–1023」与
> 「5500 + System×10 + Unit」在本机**无法逐字核对**

**结论是对的**（那两本确实不在本机），**理由错得离谱**——1.152.1 刚量过：97 本里
13 本英文、11 本日文、3 本韩/德/意，中文 70/97。而且这句错话会误导判断方向：
读者会以为「本机核不了外文手册」是**环境限制**，从而不去搜；真相是「这两本恰好没装，
别的英文手册有 13 本」。

**修法**：改成可复现的理由——`manual_index.py --search 081084` 与 `--search 082395`
都零命中，并点明「本机有 13 本英文、11 本日文，只是没有这两本」。

### 新判据 `FalseClaimTests`（1 项）

表里每条是 `(正则, 为什么不能这么说)`，命中即红，报错里带上原因与复核命令。
今天收两条：`全(是|都|为)中文`、`没有英文手册`。

**这张表只收「已经证伪、以后也不该出现」的句子**，不是风格禁忌——收进来的每一条
都要能被一条命令或一次实测推翻。**手工验红**：把旧句子写回 → `["communication.md:
'全是中文' —— 97 本里 13 本英文…"] != []`；已还原。判据变异 +1（34 → **35**）。

### 「133 个开关」这个数，口径是混的

1.152.2 的通读写着「把 133 个开关全扫了一遍」。实际是：**81 个不同开关名**，
散在 18 个脚本里，按「脚本 × 开关」算是 **133 处**。`--json` 在 15 个脚本里都有，
所以两个数差得远。

判据本身用的就是「处」（这样能抓住「某个脚本漏挂 `--version`」），**这没错**；
错的是把它写成「133 个开关」，读者按名字数只会数出 81，然后怀疑整段。
已在 `UndocumentedFlagTests` 的两处 docstring 里写清两个口径与**为什么按处算**。

### 一处排版错

`error-codes.md` 的「按第 §四 第 1 条办」是两种编号写法混在一起（`第 N 节` 与 `§N`），
改成「按 §四 第 1 条办」。全包扫了一遍，只此一处。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1225**（+1：`FalseClaimTests`） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **35 / 35**（+1：把已证伪的全称判断写回文档） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.6] — 2026-11-29

### 阶梯的定义处，自己没写本包走到哪一层

`ai-agent-governance.md` 第二节是**「第 N 层」这套说法唯一的定义处**（1–8 的编号阶梯），
全包 13 个文档、60 多处「已到第 6 层」「第 7 层只到实现」都指着它。而它讲完阶梯之后，
只列了三个**第三方工具**的层位：

> 当前 `gx3-mcp` 已到第 5 层（样本 LD 实读），未到第 6/7/8 层；`gxworks-agent` 的自检
> 不是第 6 层证明；协议库只能读写软元件，不是第 5 层工程读取。

**没提本包自己那条 `GXW3Call.dll` 通道**——而它才是走得最远的那条（第 6 层已打通）。
读者读完这一段，会得出「本包最高第 5 层」，而 `open-interface.md` 明明写着第 6 层已打通。
和 1.152.4 那处同页矛盾是同一个形状：**一个事实在 A 页更新了，B 页是它的「总纲」却没动**。

修法：加一段「**本包自己那条通道另算**」——第 6 层已打通、第 7 层只到实现未实测、
第 8 层没做，并写明「这张阶梯是**两本账**，不要混着读」。

### 新判据 `VerificationLayerTests`（2 项）

`§N` 那一套（1.152.5）管的是编号引用，这套管**层号引用**——同一类问题：
自然语言引用没有锚点。

1. `test_ladder_is_defined_once_with_eight_layers`——阶梯必须是 1..8 一串连续编号。
   阶梯被删、被截断、被重排，60 多处引用不会有一个变红，它们只是几个汉字；
2. `test_no_doc_references_a_layer_outside_the_ladder`——任何文档的「第 N 层」，
   N 都不能超过阶梯层数。今天扫到 **63 处**，阈值 30。

**手工验红**：删掉 `8. 真机行为` → `[1,2,3,4,5,6,7] != [1..8]`；
`第 8 层（真机）没做` → `第 9 层（真机）没做` → `['ai-agent-governance.md: 第 9 层'] != []`。
判据变异 +2（32 → **34**）。

**能力边界（写进 docstring）**：只证明「有 1–8 这串编号」和「没人引用 9 及以上」。
**不证明每个引用用的是对的那一层**——`gx3-mcp` 到第 5 层、本包 DLL 通道到第 6 层，
这两个数字对不对只能读证据。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1224**（+2：`VerificationLayerTests`） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **34 / 34**（+2：阶梯少一层 / 引用第 9 层） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.5] — 2026-11-29

### 180 处 `§N` 引用，只有 10 处是链接

1.152.4 把推翻表那 10 处 `§N` 管住了，顺手数了全包：**一共 180 处 `§N`**，
分布在校验之外的 13 个文档里（`evidence-2026-11-28.md` 79 处、`11-27` 46 处、
`ledger` 22 处……）。除了推翻表那 10 处，**其余全是自然语言引用**——它们只是
几个汉字，节号重排后不会让任何判据变红。

新判据 `EvidenceNumberingTests.test_every_section_pointer_resolves`：任何文档里
（活文档 + 四卷 + 索引）的 `§N`，都必须是一个真实存在的台账节号。
阈值 `MIN_POINTERS = 100` 防空转，今天扫到 **180** 处。

**手工验红**：`open-interface-catalog.md` 的 `` `evidence-ledger.md` §十七 `` 改成
`§一百三十一` → `['open-interface-catalog.md: §一百三十一'] != []`；已还原。

### 一个正则细节：字符类里漏掉「零」会静默跳过 101–109

第一次扫节号时我用的是 `[一二三四五六七八九十百]+`，结果报「130 个节号里缺 101–109」。
**不是台账缺节，是正则匹配不上「一百零一」**——`零` 不在字符类里，`+` 在 `零` 处
断开，后面又要求紧跟「、」，于是整条不匹配。补上 `零` 之后是完整的 1–130、无重。
这条写进了 `POINTER_RE_ALL` 的注释：**扫描器报「缺数据」时，先怀疑扫描器**。

### 能力边界（写在 docstring 里，不是只在这里）

这条只证明「这个编号**存在**」，**不证明它指向你想说的那一节**。
`ai-agent-governance.md` 写「本页 §四」指的是它自己的第四节，而台账里也有 §四——
判据会放它过去。「指对了没有」只能人读；机器能守的只是「别指到不存在的地方」。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1222**（+1：`§N` 引用解析） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **32 / 32**（+1：正文里引用了不存在的节号） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.4] — 2026-11-29

### 同一页里两句话互相打脸

读 `references/headless-cli.md` 时撞见：第 16 行的能力矩阵说「**第 6 层（原生编译 +
保存回读）1.22.0 已打通**：`--build`/`--rebuild N` 在 `%TEMP%` 副本上编译（三计数全 0）」
——同一页第 22 行却写「已只读打开工程、取到 callid 并成功调用 `GetCulture`（第 5 层），
**但编译一次未执行**」。

两句都在讲同一件事，一个说打通了、一个说没执行。这是 1.22.0 打通第 6 层时只改了能力矩阵、
没回头改第二节留下的。**读者读到哪句取决于他先看哪一节**，而这种矛盾不会让任何判据变红：
两句话各自都「有出处」，C4 只查数字，锚点检查只查链接。

修法：第 22 行改成「1.22.0 又打通了原生编译与保存回读（第 6 层）；第 7 层（仿真里读位设备）
**只到「实现」，一次都没跑过**」，并给能力矩阵那一行补上第 7 层的现状
（`--sim-method run` 走 `DeviceReadOpen/Run/Close` 85/86/87）。

### 推翻表用的是纯文本 `§N`，锚点检查看不见它

`evidence-ledger.md` 的「已被推翻的结论」表用 `同卷 **§十七**` 这种写法指路——**不是链接**，
所以 `ReferenceReachabilityTests` 与门禁的锚点检查都覆盖不到。节号一旦重排或重号，
表里 10 个指向会**静默指到别处或指空**。而读者恰恰是照这张表判断「哪句话已作废」的，
**指错比不指更坏**：他会拿旧结论当现行口径。

新判据 `EvidenceNumberingTests`（3 项）：

1. `test_volume_heading_count_matches_sections`——分卷标题上的「（N 节）」== 该卷实际节数。
   **必须跳过围栏代码块**：卷里贴着报告样例，样例里有 `## 一、IO 分配表` 这类**被引用的**
   标题，数进去会误判（我的第一版扫描就栽在这里，45 节数成 50 节）。
2. `test_section_numbers_are_unique_and_contiguous`——130 个节号全局无重，并集正好 1..130。
3. `test_every_cited_section_exists`——推翻表里每个 `§N` / `§A～§B` 都在该卷里找得到。

**手工验红**（三条各验一次，均已还原）：

| 变异 | 报错原文 |
|---|---|
| `（45 节）`→`（44 节）` | `{'evidence-2026-11-27.md': {'标题写': 44, '实际': 45}} != {}` |
| `## 三、否定结论`→`## 二、否定结论` | `{2: ['evidence-2026-11-26.md :: ## 二、本机实测…']} != {}` |
| `同卷 **§十七**`→`同卷 **§九十九**` | `['evidence-2026-11-27.md §九十九'] != []` |

判据变异 +3（28 → **31**）。

### 顺手把「节号不能反推卷号」写进台账

`2026-11-28` 那一卷同时装着 §57–95 和 §126–130（中间 96–125 是未标日期那批，写完它之后
11-28 才接着补 126–130）。**想按编号猜卷，猜 §100 会猜错**。这条以前只体现在目录里，
现在写进「怎么读」第 1 条：以目录为准，别按编号反推。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1221**（+3：`EvidenceNumberingTests`） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **31 / 31**（+3：节数 / 重号 / 悬空指向） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.3] — 2026-11-29

### 补完开关名之后，取值还是空的

1.152.2 把 15 个「一次都没被提到」的开关补进文档，补完当场撞见下一层：
`scripts/README.md` 里 `--sim-method` 只出现在一个示例 `--sim-method both` 里，
而脚本写的是 `choices=("random", "run", "both")`。**开关名有了，取值还缺两个。**

这比「开关整个没提」更隐蔽——`test_every_flag_appears_in_some_doc` 是**绿的**，
它找的是字符串 `--sim-method`，那确实出现过。读者知道有这个开关，却不知道
还能填 `random`（只走 `ReadDeviceRandom`）和 `run`（只走 `DeviceReadOpen/Run/Close`），
只能靠 argparse 在他填错时退 2 去猜。

全包 133 个开关里只有 `gxw3_open_probe32.py --sim-method` 这一处有 `choices`，
缺口就是这一个值。**修法**：README 第 7 层命令块补一行

```
# `--sim-method` 三个取值：random（只走①）/ run（只走②）/ both（两条都跑并交叉核对）
```

### 新判据：`UndocumentedFlagTests` 第 2 项

扫 `choices=(...)` / `choices=[...]` 里的每个字符串字面量（`CHOICE_RE` + `VALUE_RE`，
`re.S` 让跨行写法也算），逐个在活文档全文里找。阈值 `MIN_VALUES = 10` 防空转。

- **手工验红**：删掉 README 那行 → `FAILED (failures=1)`，报错原文
  `{'gxw3_open_probe32.py': ['random']}——把取值集合写出来（如 --sim-method random|run|both），
  不然读者只能靠 argparse 报错去猜`；已还原；
- 变异用例 +1（「文档里少写一个 choices 取值」），27 → **28**。
  打靶用 `三个取值：random（只走①）/ run（只走②）/ both` 整段——
  `random` 在**活文档**里只有这一处（`CHANGELOG.md` 与 `evidence-undated.md` 不算活文档，
  否则这个变异永远抓不住）。

### 顺带修正一处算术

`references/tools.md` 里「`Ran 2416 tests` 正好是 1217×2」——项数从 1217 变成 1218，
这个乘法也得跟着变成 **2436 / 1218×2**。**这类「文档里的乘法没人守着」**：
C4 只查「回归项数」这个数字本身，查不到别处拿它做的算术。靠改项数时顺手搜一遍。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1218**（+1：choices 取值判据） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **28 / 28**（+1：文档里少写一个 choices 取值） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.2] — 2026-11-29

### 代码做到了、文档不知道：15 个开关「存在但没人知道」

通读 `gxw3_open_probe32.py` 时撞见一个：`--sim-method run` 已经实现了
**唯一能读位设备**的通道（`DeviceReadOpen`(85) / `DeviceReadRun`(86) / `DeviceReadClose`(87)），
位/字/双字/四字分四组传参、`ushort*` 的编组 `BSTR*` 与 `wchar_t**` 两种都试——
**而全包文档一个字都没提**，`open-interface.md` 第 7 层还写着「位设备读不了」。

这两句话差别很大：**「未实测」是待办，「读不了」是死路**。读者按后者判断，会直接放弃
第 7 层。

顺着这条线把 133 个开关全扫了一遍，**15 个在文档里一次都没出现过**：

| 脚本 | 没被提到的开关 |
|---|---|
| `diag_timeline.py` | `--no-header`、`--device-col`、`--value-col`、`--value-time-col` |
| `gxw3_open_probe32.py` | `--writable`、`--sim-mode` |
| `mitsubishi_mcp_cli.py` | `--filter` |
| `model_matrix.py` | `--data` |
| `scan_library.py` | `--index` |
| `scan_projects.py` | `--flat`、`--versions` |

`diag_timeline` 那四个最讽刺：文档里「**列必须显式指定，不猜三菱导出格式**」这条契约
写得很重，而执行它的开关（列号 + `--no-header`）一个都没写出来。

**修法**：15 个全补进 `scripts/README.md` 的命令块（`--no-header` 那条还写清了「长表
用 `--device-col/--value-col`、`--wide` 时不用」）。

### 新判据 `UndocumentedFlagTests`（1 项）

反向由 `DocCommandTests` 守（文档里的开关必须真存在），这一条守正向：
**脚本里的每个 `--flag` 必须在活文档里至少出现一次**。两条合起来才是双向。

- 阈值 `MIN_FLAGS = 100` 防空转（正则坏了会「0 个、全过」）；
- `ALLOWED` 留给「确实该内部」的开关，今天为空——15 个全补上了；
- **手工验红**：把 README 里唯一一处 `--no-header` 删掉 →
  `{'diag_timeline.py': ['--no-header']} != {}`；
- 变异用例 +1（「文档里删掉一个开关名」），26 → **27**。

### 顺带修正第 7 层的三处表述

1. `open-interface.md` 第 7 层：补一整段写清**两条通道**、为什么 `ReadDeviceRandom` 拒
   位设备、`DeviceReadRun` 的分组与编组不确定性，并点明**「第 7 层未完成」= 通道二未实测**；
2. 同页小节标题从「只跑到一半，明确标注未完成」改成「**只跑到一半**：位设备通道已实现、
   未实测」；
3. `SKILL.md` 铁律 16、`tool-limitations.md` 的 `GXW3Call.dll` 行、`scripts/README.md`
   第 7 层命令块同步；报告模板的「未验证项」改成
   「`--sim-method run` 那条通道没跑过；`ReadDeviceRandom` 拒位设备是**已知事实，不是待办**」。

**没有跑仿真**：`--sim` 会拉起 `Sim3Dlg.exe`、每次 2.5 分钟，本包自己的规矩是「默认不要跑」，
上一轮也已按用户要求停在这里。**能做的只有把话说准**，跑不跑是下一个决定。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1217**（+1：`UndocumentedFlagTests`） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **27 / 27**（+1：文档里删掉一个开关名） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.1] — 2026-11-29

### 手册库「97 本」少了一层口径：语言

本机 e-Manual 库 **97 本，但不是 97 本中文**。实测 `--list` 的语言列：

| 语言 | 本数 |
|---|---:|
| `zh-CN` | 69 |
| `zh-TW` | 1 |
| `ja` / `ja-JP` | 11 |
| `en` / `en-US` | 13 |
| `ko-KR` / `de-DE` / `it-IT` | 3 |

中文 **70/97 = 72%**。这不影响「97 本」这个数，但影响**「搜不到」这句话的覆盖面**：
`--search 锁存` 用的是中文词，命中只可能来自中文那 70 本；日/英/韩/德/意那 27 本里
写着同一件事，工具不会告诉你。

`manual-library.md` 补两处：

- 第一节末（「97 本」那句话旁边）写清分布，并给出扩面办法：**换英文关键词再搜一次**
  （实测 `--search latch` 能命中英文手册 `IB0300478ENG-M`，也命中中文手册里的双语段
  `Memory/Device Setting(存储器/软元件设置)`——所以两个方向都搜一遍最稳）；
- 第四节第 1 条硬边界（「不是全文检索，是段落级」）补一句语言层：「97 本里没有」
  先分清是「真的没有」还是「只搜了中文那部分」。

**没有写死本数**（只在第一节写「约七成」）：1.118.0 起文档不写死现场计数。
但**「约七成」这个比例有判据守着**——`test_language_mix_keeps_chinese_a_majority_but_not_everything`
钉住 `zh-*` 占比落在 **50%–95%**：低于 50% 说明「约七成」错得离谱，高于 95% 说明那层
语言警告该删了。**手工验红**：上下界临时改成 `0.99–1.0` → `中文只占 72%（70/97）——
「约七成」这句要重写`。

### 为什么这条值得单开一版

同一个库，`--device M500` 曾经答「本机 97 本手册里没有 M500」，而 `--search "M500"`
当场搜得到（1.110.0 的账）。那次暴露的是**索引覆盖**问题；这次是**语种覆盖**问题——
同一个形状的错：**「全库没有」这句话，分母到底是什么**。分母写对了，否定结论才立得住。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1216**（+1：语言比例判据） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | 26 / 26 |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.152.0] — 2026-11-29

### 332 条踩坑清单从「一整节」切成 13 个主题子节

1.150.0 记过这笔账：`references/pitfalls.md` 76,303 字符 / 470 行，**最长节 74,063**——
332 条全平铺在「四、通信 / 上位机 / 工具解析」一个 `##` 里，没有子分节。`## 目录` 只有
四条，帮不上忙：**查一条只能 grep**。

这一版把它切成 13 个 `###`：

| 子节 | 范围 | 字符 |
|---|---|---:|
| 四·1 通信 / 上位机 / 协议通道 | 021–030 | 1,017 |
| 四·2 梯形图与指令表解析 | 031–063 | 7,462 |
| 四·3 程序审查与发现口径 | 064–080 | 3,096 |
| 四·4 软元件清单、注释与版本对比 | 081–093 | 2,899 |
| 四·5 SFC 与 MC/MCR | 094–099 | 1,357 |
| 四·6 参数组与模拟量映射 | 100–122 | 6,348 |
| 四·7 报告与文档一致性 | 123–130 | 2,837 |
| 四·8 手册检索与表格解析 | 131–170 | 10,948 |
| 四·9 判据设计与数据工程 | 171–210 | 9,306 |
| 四·10 命令行契约、退出码与门禁 | 211–250 | 9,859 |
| 四·11 输出、截断与实现纪律 | 251–280 | 6,591 |
| 四·12 手册口径与统计量 | 281–300 | 4,730 |
| 四·13 检索工具实现细节 | 301–332 | 7,525 |

**最长节 74,063 → 10,948（降 85%）**，条目正文**一行没动**、编号 001–332 一个没少。

**切法**：纯插入。在每组第一个条目前面加一行 `### …（AAA–BBB）`，范围**写在标题上**。
这既是给读者的路标，也是给判据的断言——否则「分节」只是一层排版，改坏了没人知道。

### 新判据 `PitfallGroupTests`（4 项）

1. 编号 001–N **连续、无缺、无重**（N ≥ 300，防空转）；
2. 每个 `###` 标题末尾的 `（AAA–BBB）` 必须等于该组**实际**首尾条目号；
3. 各组**首尾相接**盖住全部条目，中间不空也不重叠；
4. 导语那句「节内编号连续（001–332）」和目录那条「（021–332）」里的上界必须等于最后
   一条——这两处是**散文里的数字**，前三条都管不到。加第 4 条时才发现：第 2 条只管
   `###` 标题，散文里那两个 332 一直是裸的。

`##` 节（一/二/三）不要求写范围——它们是 `##` 直挂条目、没有子分节，规则只管 `###` 这一层。

**手工验红五条**（都在真文件上改、跑完即还原）：范围写错 `063→062` → 第 2 条红；删掉
`### 四·3` 标题 → 第 2 条红（该组变成 031–080）；编号 `031→030` → 第 1 条红；导语上界
`332→331` 与目录上界 `332→330` → 第 4 条红。另验：**目录里删掉一条子节链接**时这四条
**不红**，红的是自检 `C2`（目录没覆盖）——两条判据各守一段，都不空转。

**能力边界写进 docstring**：只查「编号落在哪一组」，**不查主题分得对不对**。
「029 该不该在四·1」这种判断机器做不了；判据保证的是「按标题上的范围去找，一定找得到」。

### 顺带查出一个没人看守的数字：「N 项判据变异」

加到第 25 条判据变异时，`SKILL.md`、`scripts/README.md`、`references/tools.md` 三处**都还写着 23**，
而十一项自检**全绿**——`CLAIM_PATTERNS` 里只有「N 项变异」（`tests/run_mutation.py`），
没有「N 项**判据**变异」（`evals/run_judge_mutation.py`）。这正是本包自己那条坑
（「写进文档的数字要么有检查守着、要么别写具体值」）。

修法不是改三个数字了事：

- C4 加一类 `判据变异`，推导值用 `ast` 数 `evals/run_judge_mutation.py` 的 `CASES` 元素个数
  （不用正则：条目是五元组、跨多行、原文里夹着引号和注释，按 `("` 数会把注释里的例子算进去——
  这个包栽过同类，23 数成 25）；
- **给计数器配自检**（`ClaimDerivationTests` +3 项）：多行条目要数对、语法错要返回 0、
  以及**拿真模块的 `len(CASES)` 对一次**。数错了而文档跟着一起错，端到端永远不会红。

加完立刻见效：三条 C4 同时报「文档写 23、源码实际 25」。

### 过期状态五处（通读发现）

1. **`references/open-interface.md` 第五节「三条可行路径」整张表过期了**：表里写
   「A. 32 位 Python + `py-gxw3call` —— **推荐**」「C. 停在探测层 —— **当前默认**」。
   而 1.22.0 走的是**第四条路：自写 `ctypes` 早期绑定**（`scripts/gxw3_open_probe32.py`），
   已经到第 6 层，**没装 `py-gxw3call`**。照这张表办事的人，要么去装一个不需要的包，
   要么以为包里没有脚本化能力。
   改成四条：**D（自写 ctypes）= 当前默认**、A = 不必装、C = 没有 32 位 Python 时的退路。
   标题、目录锚点、四·五节那句「A 路必须装」一起改。
2. **`references/github-directions-2026-11-27.md` 的方向表第 6 行**还写着「**阻塞已定位**……
   下一步二选一——装 32 位 Python + `py-gxw3call`（推荐），或自写 C# 强类型接口」。
   实际 1.22.0 走的是**自写 ctypes 早期绑定**、**没装那个包**，第 6 层早就通了。
   照这行做的人会去装一个不需要的包。改成「已实现」并写明走的是哪条路。
   同页正文第 1 条早有「已在 §十七 被推翻，本节保留为当时的检索记录」的更正块，
   **只有这张表没跟上**——表里的状态列是会被当现状读的。
3. **`references/open-interface.md` 第 6 层小节标题**只写「（2026-11-27 续）」，而第 7 层标题
   写着「**只跑到一半，明确标注未完成**」。两层并列时，读者会以为第 6 层也悬着。
   改成「（**1.22.0 已打通**，2026-11-27 续）」。
4. **`pitfalls.md` 第四节标题还叫「通信 / 上位机 / 工具解析」**，可它现在装着 13 个子节：
   判据设计、命令行契约、文档一致性、手册检索……名字只覆盖了头 10 条。改成
   「通信 / 上位机 / 工具解析**与工程纪律**（021–332）」，目录锚点同步。

### 第五处：`tool-limitations.md` 的「待验证候选」把已经做到的事列成没做

§四 原来四条，其中两条过期：

| 原写 | 实际 |
|---|---|
| **完整参数 / 模块配置读取**：未实证；不要在回答里编造参数值 | `review_program.py --params <组名>` 已能列组、列逐项值；`UnitConfig.dat` 能读 CPU 完整型号与 IO 点数 |
| **ST 语义核实与原生编译**：… | 原生编译 1.22.0 已到第 6 层；只有 ST 语义仍空 |

第二条尤其坏：它把「已打通」和「没做」并成一条，读者只会记住后半句。而第一条教 agent
**「不要在回答里编造参数值」**——这半句本身对，可它紧挨着「未实证」，读起来像**参数根本
读不出来**，于是本该读的也不去读。

改写成四条，每条给出**能到哪一步**：

- 参数与模块配置**能读**：组名、节点 ID → 名字（靠 GX Works3 的 `ParameterDB.db`）、
  原始值、与出厂默认的差异；**没接的是语义**（`ParamItemConvInfoTbl` 的换算系数没做），
  所以能说「这一项的值是 5」，不能说「模拟量通道 1 设成了 0–10V」；
- 原生编译**已到第 6 层但样本单一**：三个已转换工程 `rc=0`、三计数 0；从未编译过的
  （要猜 `dwPlcSeries`/`dwPlcType`）与带真错误的工程**没验过**。

**这两条是跑出来的，不是想出来的**：`--params` 在 `模拟量输入.gx3` 上列出 20 个组、
`--params AnalogInput` 打出 29 条逐项值（`NID_ADChange_01 ComboBool 否` …）。
写「能读」之前先跑一次，写「不能读什么」之前先看代码里有没有那个换算。

`gx3-and-tools.md` 同一句「未实证完整参数…原生编译」加了限定：**那句的主语是
`gx3-mcp`**，本包另有通道——不然读者会拿第三方工具的边界当本包的能力。

### 两个入口补「加载纪律」

`pitfalls.md` 77 KB，可 `SKILL.md` 的「你要做的事」表里只写了文件名——**没有任何加载纪律**。
台账那行早就写着「主索引 26 KB，按 §N 找卷，只读需要的那一节」，同样是几十 KB 的踩坑清单
却没有。两处各补一句：

- `SKILL.md` 路由表：`references/pitfalls.md`（**大文件**：第四节按主题分成多个子节、
  每个子节标题带编号范围——**先按主题定位再读那一段，不要整篇加载**）；
- `task-routing.md` 的 E 排错行：同上。

**两处都没写具体数字**（不写「332 条 / 13 个子节」）。理由是本包自己那条规矩：
写进文档的数字要么有检查守着、要么别写具体值。这两句是**加载纪律**，不需要数字也成立；
写了数字，加一条踩坑就变成两个过期数字。

### 量过但不动：剩下三个「大而平」的节，各有不拆的理由

顺手把全部活文档的节体量量了一遍，超过 12,000 字符且**没有子节**的三处：

| 文件 | 节 | 字符 | 为什么不拆 |
|---|---|---:|---|
| `references/open-interface-catalog.md` | `## 通信（Communication）` | 39,380 | 它是 **164 个方法的 vtbl 顺序表**，机器 dump 的性质，找一条靠 grep 方法名。按功能切要逐条读语义，切错比不切坏——「这条属于读写还是监视」判错了，读者按新目录找会找不到 |
| `scripts/README.md` | `## 一、依赖与工程扫描` | 26,800 | 整节是**一个 105 行的 bash 代码块**，组与组之间已经是 `#` 注释分段。要拆就得把代码块切成十几块，**代价是「一次复制整段」这个用法没了** |
| `references/tools.md` | `## 逐脚本边界` | 13,789 | 每个脚本一段、段首就是脚本名，长度已接近可读上限；再拆只剩「一节一个脚本」，目录会比正文长 |

`pitfalls.md` 那个 74,009 是**父节含 13 个子节**的口径，叶子节最大 10,948——已解决。

**记账**：这三处不是缺陷，是取舍；写下来的用处是**下一个人不必再量一遍**，也不会
以为「大节」都是没做过的活。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1215**（+7：`PitfallGroupTests` 4 + `ClaimDerivationTests` 3） |
| golden | 17 |
| 梯形图变异 | 27 / 0 / 0 |
| 判据变异 | **26 / 26**（+3：分节范围写错、条目编号断了、导语上界过期） |
| 评测 | 43 / 43 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |
| `pitfalls.md` | 332 条 / 515 行 / 最长节 **10,948** |

## [1.151.0] — 2026-11-29

### 机型矩阵缺了三个真实型号：R00 / R01 / R02

矩阵原来写「iQ-R：R04CPU … R120CPU」，9 个型号。但 iQ-R 的 CPU 线是 **R00 起**——R00CPU /
R01CPU / R02CPU 是官方产品页归在「中规模」那三款，手册里有、产品页有、矩阵里没有。补上之后
**12 个型号**。

三个数都指得出来源：

| 项 | 值 | 来源 |
|---|---|---|
| 程序容量 | 10K / 15K / 20K 步 | 本机 e-Manual `SH082489CHN-H` 页 `0A000`「5.1 CPU模块 硬件规格」——13 列型号按 **8 档容量**归并（R04 与 R04EN 同档） |
| 软元件范围 | R00–R02：X0～X1FFF / Y0～Y1FFF；R04 及以上：X0～X2FFF / Y0～Y2FFF | `SH081316CHN-S` 页 `0D000` |
| SD 槽 / 物理 I/O 点数 | R00 **无** SD 槽（也不支持扩展 SRAM 卡盒与数据记录）；R01 起有。8 款物理 I/O 都是 4096 | 官方产品页 `iqr-cpu` |

**顺带钉住一处口径陷阱**：R00–R02 的「物理 I/O 点数 4096」与「X 软元件到 X1FFF」是两个口径，
不是矛盾——物理点数是实际能接的点，软元件范围是可编址范围，后者更大。矩阵 `※` 注里写清了。

第一次渲染时踩了个坑：我按型号分别写了注（R00–R02 一版、R04 以上一版），结果渲染器**不再**
把这些注收进表下的 `※` 节，而是把整段文字摊进每个单元格，表格当场没法读。渲染器只把
「所有型号一致」的注提到表下——所以注文必须逐字统一。

### 一条判据把真事实挡在外面

`test_unknown_cells_render_as_not_listed` 原来写的是 `assertNotIn("不支持", text)`——整篇文档
禁这三个字。补 R00CPU 时撞上：官方产品页明写「R00CPU **不支持** SD 存储卡」，这是**有出处的
否定**，不是拿缺省推出来的。一刀禁词的结果是**真事实写不进去**。

改成两条更准的：

1. 渲染出来的**格子里不许有一个正好是「不支持」或「无」**——原来要防的就是这个：把「来源
   没写这一项」写成「不支持」，凭空多一个结论；
2. **值里带否定词的事实必须带 `source`**——有出处才许说「无 / 不支持」。

**手工验红**：把 `R00CPU.sd_slot` 的 `source` 抽掉 →
`R00CPU.sd_slot 的否定结论「无（不支持 SD 存储卡…）」没有 source——否定也要有出处`。

### 一处过期否定断言：结论比正文落后两个版本

`references/open-interface.md` 的「一句话结论」写着「下一层（**编译/保存回读**）未验证」。
可同一页 1.22.0 就写了第 6 层（原生编译 + 保存回读）已打通，1.23.0 还做了第 7 层。**开头那句
是 1.21.0 之前的结论，之后没人回头改。**

同一页「仍未验证」清单里还有「第 7 层（仿真）、第 8 层（真机）未触及」，而下面就有
「第 7 层：仿真回读（**只跑到一半**）」整节。两处都改了。

**这一类没有判据，记账**：`未验证 / 未触及 / 只跑到一半` 是语义判断，硬写成正则只会误报
（第 7 层本来就既算「跑到一半」又算「未完成」）。能防的只有一条——**写完否定断言就在
CHANGELOG 里留一句「做到哪一层了」**，做完了回头改。这次是靠通读发现的。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | **1208**（判据改的是断言，不是条数） |
| 机型矩阵 | `--check` PASS：**12 个型号 / 7 条来源**，事实全部有出处 |
| 渲染同步 | `model-matrix.md` 与 `--render` 一致（有判据钉着） |
| 判据变异 | 23 条不变 |

## [1.150.0] — 2026-11-29

### 先量三样东西，不预设结论

这一轮不问「哪里可能坏」，问三个能数的量：**参考页入链跳数**、**跨文件逐字重复**、
**`manual_index.py` 的选项在入口页覆盖了几个**。三项里三项都命中了，其中两处是
「看着有、走不到」——和 1.120.0 那批死目录是同一个形状。

#### 1. `error-codes.md` 要 2 跳才到得了

24 个活文档**没有一个是孤立的**，所以「有没有孤儿」这个视角永远是绿的。改成数**跳数**：

| 从 `SKILL.md` 出发 | 个数 | 谁 |
|---|---:|---|
| 1 跳 | 21 | 其余全部 |
| **2 跳** | **3** | `error-codes.md`、`manual-library.md`、`manual-index-notes.md` |

2 跳不是「文档写错了」，是**入口没写**。agent 读 `SKILL.md` 时看到的是一张「什么问题
看哪个文件」的表，表里没有那一行，它就不知道那份文档存在——除非它先打开另一个参考页，
而参考页是**按需**打开的，不是通读的。

`error-codes.md` 尤其典型：114 行、21 个错误码带原文摘要、1.148.0 刚给它补了 10 条台账，
**用户报错时最需要的那一份**，却不在入口表里。补了 6 行（错误码、`--range` 软元件范围、
`--latch` 锁存范围、`--instr`/`--symbol` 指令操作数、手册库两份）。补完 23 个非根文档
**全部 1 跳**。

顺手量了 `manual_index.py` 的 **18 个选项**，`SKILL.md` 只覆盖 **5 个**。补到 10 个；
剩下 8 个（`--device-list` / `--limit` / `--manual` / `--model` / `--page` / `--series` /
`--tables` / `--variant-candidates`）在 `manual-library.md` 与 `tools.md` 里，**这两个文件
都是 1 跳**——`SKILL.md` 是入口不是手册，不重复抄。

#### 2. 同一张三行表抄在两个文件里

`SM8050`～`SM8058` 那张「位 / 管哪些指针 / 位数」三行表，在 `interrupt-pointers.md`
与 `special-devices.md` 里**逐字相同**。

副本本身不致命，致命的是**改一处忘一处**。这张表的结论是「粒度不对称，`I31` 没有单独的
位」——手册改版或有人补一行，两份就会给出不同答案，而**两处都读起来像原文**。已收敛到
`interrupt-pointers.md` 第三节，另一处留一句结论 + 指针：「同一张表抄两份，改一处忘一处
就变成两个说法。」

#### 3. 两条新判据（+3 项）

* **`ReferenceReachabilityTests`（1 项）**：`references/*.md` 里每个活文档都必须在
  `SKILL.md` 里被点名。`MIN_PAGES = 20` 防空转（glob 失效时「0 个缺失」和「真的不缺」
  在屏幕上一样）。
* **`DuplicateParagraphTests`（2 项）**：按空行切段 → 去所有空白 → SHA-1，**同一个指纹
  出现在两个不同文件**就是副本；阈值 80 字（短句重复是正常的）。`ALLOWED` 是显式白名单，
  另一条判据钉住「白名单里的指纹现在还得真存在」——免得哪天副本删了、豁免变成没人用的
  死规矩。

**能力边界**（写进 docstring）：只查「文件名出现过」，不查出现在哪一行、归类对不对；
只认**逐字相同**，改两个字的副本抓不到。

**手工验红**：删掉 `SKILL.md` 错误码那一行 → 红；把表格放回 `special-devices.md` → 红。

### 这两条判据的变异，第一版是无效的

加进 `evals/run_judge_mutation.py` 时撞上和 1.148.0 一模一样的坑：这类**内容类**判据，
「把守卫删掉」这种变异**永远抓不住**——数据全对时把比较那行删掉，它当然还是绿的。
它测的是「删了会不会红」，不是「判据咬不咬得住」。

改成**把文档改回缺陷形状**：

| 变异 | 目标 | 结果 |
|---|---|---|
| 入口表里的参考页路径打错 | `SKILL.md` 的 `references/error-codes.md` → `error-code.md` | `ReferenceReachabilityTests` 报红 |
| 收敛掉的表格抄回第二个文件 | 把三行表插回 `special-devices.md` | `DuplicateParagraphTests` 报红 |

这是本文件里的**第二类变异**（第一类是改判据源码，第二类是改文档），已写进
`run_judge_mutation.py` 的 docstring：内容类判据只能这么验。

### 判据变异表抓到了我自己刚犯的重复

两条新判据加完，跑全量回归，`JudgeMutationCaseTests` 报：

```
('单节上限不再扫参考页', 'evals/test_package_check.py', '原文命中 2 次')
```

原因：`DuplicateParagraphTests._living_docs()` 与 `SectionLimitClaimTests._hits()` 里那份
「`SKILL.md` + `scripts/README.md` + `references/*.md`，去掉 `evidence-*`」的清单**逐字相同**
——我在「禁止两处逐字重复」的这个版本里，自己抄了一份（`DocCommandTests` 里还有第三份）。

修法不是改锚点绕开，是**把清单收成一份**：`evals/_support.py` 的 `living_docs(root)`，
三处都调它。**判据自己先犯的错，就按判据的规矩改。**

### 写进 `CHANGELOG.md` 的命令没有判据查，这一轮就漏了一条

`DocCommandTests` 查「文档里的 `python scripts/xxx.py --flag` 真能跑」，扫的是
`SKILL.md` / `references/*.md` / `scripts/README.md`——**`CHANGELOG.md` 不在里面**。

写本版小节时顺手写了一句「`python scripts/package_check.py --verbose` 会逐文件打出来」，
**`--verbose` 根本不存在**，那个脚本没有这个开关。自检 PASS、回归全绿、判据变异全过——
没有任何东西会红。是回头核这句话时才发现的，改成复用 `living_docs` 的一行命令。

**量了一下，加门禁是可行的，但故意不加**：`CHANGELOG.md` 里 33 条命令行，其中 3 条是
**故意写错的示范**（`xxx.py` 占位、`--bogus-flag` 演示「选项不存在要报错」）。真加进去，
将来 flag 一改名，老条目就假红，逼人去改历史记录——那和 `evidence-*.md` 不查是同一条理由。
**代价是新条目的命令靠人核**，这条边界写进了 `DocCommandTests` 的 docstring，连同这次漏掉的经过。

### 记账：量出来但这一轮不动

| 文件 | 体量 | 问题 |
|---|---|---|
| `pitfalls.md` | 76,303 字符 / 470 行，最长节 **74,063** | 332 条**平铺在一个节里**，没有子分节。查一条要趟过整页，`## 目录` 也帮不上——目录只有四个 `##` |
| `open-interface-catalog.md` | 74,782 字符 / 605 行，最长节 39,549 | 同上，但节更短，暂可忍 |
| `manual-index-notes.md` | 45,972 字符 / 935 行，最长节 44,276 | 同上 |

`pitfalls.md` 要改得重排 332 条并同步锚点，属结构重排，本轮不做。**它是全包唯一一份
「按条查」的文档**，现在只能靠 `grep` 定位——记账，不假装已经解决。

**上面这些数字怎么复算**：入链跳数与逐字重复已固化成判据（`ReferenceReachabilityTests` /
`DuplicateParagraphTests`），跑回归就能复现「0 个 2 跳」「0 组重复」。体量一行就够
（复用判据自己那份清单，不另抄）：

```
python -c "import sys;sys.path.insert(0,'evals');from _support import living_docs;from pathlib import Path;[print(p.name,len(p.read_text(encoding='utf-8'))) for p in living_docs(Path('.'))]"
```

条目数 `grep -c '^[0-9]*\. \*\*' references/pitfalls.md` → **332**。本轮用的两个一次性
审计脚本（`_audit_docs.py` / `_audit_reach.py`）**没有进包，已删**——量一次的东西留在包外，
下次要量就重写，别让它变成第二份「看起来是事实源」的代码。

### 清理：技能目录里没有可删的，删的全在包外

用户要求「清理技能文件夹，过时的、不需要的都删掉」。先量再动：

| 检查项 | 结果 |
|---|---|
| `__pycache__` / `*.pyc` / `*.bak` / `*.orig` / `*.tmp` / `.DS_Store` | **0 个** |
| 包内文件逐个反查引用（73 个） | **0 个零引用** |
| `scripts/README.md`(69K) 与 `references/tools.md`(28K) 逐字重叠 | **0 行**——一份是命令速查、一份是逐脚本判据，互补不是副本 |
| `manual-library.md` 与 `manual-index-notes.md` 逐字重叠 | **0 行** |
| 四卷 `evidence-*.md`（620K） | 全部在 `evidence-ledger.md` 的目录里，无悬空卷 |

所以**技能目录里没有可删的东西**——这是量出来的，不是没找。真正该动的是**包外**：

**1. `tools/py32/`（18 MB 32 位解释器）：收进去过，又拿出来了。** 文档写的是
`tools/py32/python.exe -B scripts/gxw3_open_probe32.py`，而这个目录一直挂在**包外的兄弟
目录**，zip 里只有 73 个 `mitsubishi-plc-learning/` 条目——**解包的人照着敲，`tools/` 不存在**。
第一版把它收进包，包 1.4 MB → 10.7 MB（解压 22 MB）；用户当场否掉：**为一条可选链路把包
撑大十倍不值**。

最终做法是**文档里写成一句话要求**：要跑这条链就自己准备一个 32 位 Python。命令里的前缀
改成 `<32位Python>/python.exe`，并在 `scripts/README.md`、`references/open-interface.md`、
`SKILL.md` 三处各写一句「**包里不带解释器**」。包回到 **73 个文件 / 1.4 MB**。

顺带说明：收进去那半天里撞出的 `sys.path` bug（下一节）和「带不带解释器」是两件事——
**bug 照修、判据照留**，只是运行时那条判据改成「找得到 32 位解释器才真跑，找不到就 skip」。

**2. 删五个文件，都给出了具体理由：**

| 文件 | 为什么删 |
|---|---|
| `tools/_probe_manual_index.py`（40 行） | 一次性探针：数 `TBL_CONTENT` 的两种写法。结论早已进文档 |
| `tools/_probe_simport.py`（25 行） | 一次性探针：在 GX Simulator3 三个 exe 里找 `5007`/`5511`。**源码里写死 `C:` 盘路径** |
| `tools/gxw3_probe32.py` / `gxw3_call32.py` / `gxw3_open32.py` | 32 位早期绑定的三个原型。功能**全部收进** `scripts/gxw3_open_probe32.py`（后者还带 `--file`/`--yes`/`--pou-type`/`--export-xml`/`--build`/`--rebuild`）；**全包零引用**；三个都把 DLL 路径钉在 `C:` 盘 → 收进包后 C3 连判三条红 |

那三条 C3 红是本轮唯一一次「门禁先于我发现问题」：

```
[C3] tools/gxw3_call32.py: 写死机器绝对路径
[C3] tools/gxw3_open32.py: 写死机器绝对路径
[C3] tools/gxw3_probe32.py: 写死机器绝对路径
```

**修法不是给 C3 开豁免，是删掉被取代的副本**——正式脚本用 `ProgramFiles(x86)` /
`ProgramFiles` 环境变量定位 DLL，本来就该这么写。原型里的实测事实（6/6 coclass 可实例化、
`GetOpenIFVersion` = 35、零 callid 崩在 DLL 内部）**是证据不是代码**，搬进 `tools/README.md`
保留，并注明它们出自已删的原型。

**3. `tools/README.md` 补一句「包里不带」。** 原文写「本目录不属于技能包、不会被扫描、
不会打进 zip」——收进去那半天里这三句不成立，拿回来之后又成立，但**读者不知道现在到底哪种**。
已改成一开头就说清：**包里不带它，要跑这条链自己准备 32 位 Python**，并记下这次反复的取舍。
（这页在包外，`package_check.py` 不扫它，所以只能靠人写对。）

**4. 删两个旧发布包** `v1.148.0.zip` / `v1.149.0.zip`（2.79 MB）。源码目录与 `CHANGELOG.md`
完整记录了两个版本的改动，删掉不丢信息。

### 收进包之后第一次真跑，撞出一个从 1.118.0 起就没通过的 bug

把 `tools/py32/` 移进包之后，照着文档原样敲：

```
tools/py32/python.exe -B scripts/gxw3_open_probe32.py --file x.gx3
```

```
ModuleNotFoundError: No module named 'cli_fail'
```

不是路径写错。**嵌入版 Python 带 `python313._pth`，跑脚本时根本不把脚本目录放进
`sys.path`**——它只认 `._pth` 里那两行（实测 `sys.path` 只有 `python313.zip` 和
`tools/py32/`）。而 1.118.0 给 7 个 CLI 补 `import cli_fail` 时，这两个 32 位脚本的
`sys.path.insert` 藏在 `import plcopen_xml` 的 `except ImportError` 里——**排在
`import cli_fail` 之后，永远轮不到**。

所以这条命令**从 1.118.0 起就没通过**。没人发现，因为 32 位解释器一直在包外：文档里写的
`tools/py32/` 解包后不存在，没人照着敲过；而 64 位回归里 `scripts/` 本来就在 `sys.path` 上，
一切正常。**「环境事实」类的错，只有真在那个环境里跑一次才会现形。**

修法：两个脚本都把 `sys.path.insert(0, str(Path(__file__).resolve().parent))` 挪到
`import cli_fail` 之前，`try/except ImportError` 那层退化成一句普通 `import`。

**判据**：新增 `Py32HostTests`（2 项），一条常开、一条按需：

* **常开（静态）**：两个脚本里 `sys.path.insert(...)` 必须在 `import cli_fail` **之前**。
  不需要 32 位解释器，任何机器都跑。**包里既然不带解释器，这条才是唯一的常设守卫**——
  只留运行时那条的话，发布包里它永远 skipped，而「没扫」和「扫过没问题」在屏幕上一样。
* **按需（运行时）**：找得到 32 位解释器（`MITSUBISHI_PY32` → 包内 `tools/py32` →
  包外 `../tools/py32`）才真跑。先核 `struct.calcsize("P") == 4`（`--help` 不加载 DLL，
  64 位宿主也能过，那就成了假绿），再按文档原样跑两个脚本的 `--help`——走到 argparse
  就退出，但已经把 `cli_fail` / `version_info` / `plcopen_xml` / `ctypes` 整条导入链走完了。

写这条判据时自己踩了一次：第一版用 `text.index("import cli_fail")` 定位，命中的是**注释里**
那四个字（注释正在解释「为什么这一行必须在前」），于是判据把说明当成了代码、当场红。
改成找 `"\nimport cli_fail"`（行首）才对。**判据自己也得对着源码读一遍。**

**手工验红**：把 `sys.path.insert` 挪回 `import cli_fail` 之后 → `FAILED (failures=1)`，
报错就是那句 `ModuleNotFoundError: No module named 'cli_fail'`；挪回来 → 绿。

**变异表 +1（22 → 23）**：`32 位宿主的 sys.path 又排到 import 之后`。改的是源码顺序、
不是文档，所以这条属于第一类变异。

### 验收

| 项 | 结果 |
|---|---|
| 回归 | 1203 → **1208**（+1 可达性 +2 重复段落 +2 32 位宿主） |
| 判据变异 | 20 → **23**（两条内容类改文档、一条改源码顺序） |
| 台账 | 53 条不变 |
| 入链 | 23 个非根文档**全部 1 跳**（改前 3 个 2 跳） |
| 跨文件逐字重复 | 1 组 → **0 组** |
| 锚点落空 | 0 处（改前改后都是 0） |
| 包 | **73 个文件 / 1.4 MB**（收进去又拿出来了；`tools/py32/` 留在包外） |

## [1.149.0] — 2026-11-29

### 复核两个文件里的清单统计：8 个数字里 5 个过期

`references/special-devices.md` 和 `references/manual-library.md` 各写了一份「特殊继电器/
寄存器一览有多大」。这一轮拿 `Catalog.devices()` 重算了一遍：

| 文档写的 | 重算 | 差 |
|---|---|---|
| 9 本 / 304 页 / 4438 行（`SM` 1708、`SD` 2730） | **10 本 / 390 页 / 5517 行**（`SM` 2205、`SD` 3312） | +24% |
| FX5 应用篇 41 页 1097 行 | **45 页 1387 行** | +26% |
| iQ-R/iQ-L/MX 263 页 3341 行 | **294 页 3895 行** | +17% |
| `--device 出错代码` / `错误代码`：82 行 vs 79 行 | **79 行 vs 98 行** | **方向都反了** |
| `--search 错误代码` 零命中合计 3219 段 | **3785 段** | +18% |
| 61 个编号「只差这一个词」 | 61 个两种写法都出现，**59 个只差一个词** | 措辞过宽 |

这些数字**不会报错、不会崩**。它们只会让人以为库比实际小——「只搜到一个词，看来手册
没写」这种结论，一半是数字过时造成的错觉。而 `--device` 那一对连**方向都反了**：文档
拿它论证「两次都要查」，读者却看到「出错」那批更多。

### 一处顺带查出来的错：FX5 的 SM/SD 不止在 `2B0xx`/`2C0xx`

原文写「FX5 那 1097 行在 `text/2B000`～`2B0xx`（SM）与 `text/2C001`～`2C0xx`（SD）」。
实际那本里 SM 528 行 / SD 859 行，**还有 26 行来自 `text/15002.html` 的时钟一览**
（编号格里写着 `SM400、SM8000` 这种两个编号挤一格），`text/1A002`/`1A004` 另有 4 行。
所以那句话只能当**大概范围**，当边界用会漏页。

### 判据：重算 → 从文档里抠数字 → 比

新增 `SpecialDeviceStatsTests`（6 项）。**数字不硬编码在测试里**——那样测试会跟着一起
过期。文档是被检查的一方，手册库是事实来源：

1. `Catalog.devices()` 重算清单规模；`--device` / `--search` 的行数段数**走 CLI 自己的
   出口**（`manual_index.main()` + 抓 stdout），不另写一套统计——两套统计迟早会分家；
2. 每条统计一句正则，从 `.md` 里把数字抠出来；
3. 对不上就红，报错里同时给「文档写的」与「重算的」。

**一条明确代价**：正则锚在句子上，改写那句话就得同步改正则。这是故意的——统计数字是
承诺，改措辞时本来就该看一眼数字。真红了先分清两种报错：`找不到那条统计` 是措辞变了，
`数字不一致` 是数字错了。

**能力边界**写进 docstring：只覆盖五个口径（清单规模、FX5 与其余的分摊、三种 `shape`、
区间/多号计数、两种写法的 `--device` 与 `--search` 命中）。`SM4984、SM4988…` 那类举例
行数、`仅FX5U` 脚注行数、`设置侧` 分布**没进判据**——一条判据里塞太多口径，维护的人
只会把它删掉。

### 两个文件各抄一份，判据逼它们一致

`special-devices.md` 与 `manual-library.md` 写的是同一件事。判据对两处**都**抠数字，
再和同一个重算值比——改一处不改另一处会立刻红。

`manual-library.md` 与 `manual-index-notes.md` 里更细的三个数也一并修了：区间行
470 → **480**、一格并列多号 419 → **707**、`仅FX5U CPU模块支持` 53 → **54** 行；
「188 行（17%）」的分母从旧的 1097 改成 1387，占比 **14%**（188 这个数本身是对的，
它只数 FX5 那本）。

`references/evidence-2026-11-28.md` **不改**：那是带日期的记录，当时就是 4438 行，
改它等于伪造记录。两处数字不一致的原因写在 `manual-library.md` 那一行（「2026-11-29
复核」）。

### 同一批数字抄在**三个**文件里

`manual-index-notes.md` 也抄了一份（`--device` 那一节）。它比另两处更旧：`--device`
示例输出里的「另有 82 行」是 1.85.0 时的数字，今天是 **98 行**；`--search` 的 3219 段
同理 → **3785**；清单还是 9 本 / 304 页 / 4438 行；`设置侧` 的 834 / 649 / 399 行
→ **882 / 660 / 411**。

### 「两种表结构」其实是三种

这一节一直写「两种表结构（FX5 / register）」。把 `shape` 字段数一遍，是**三种**：

| shape | 行数 | 长什么样 |
|---|---|---|
| `fx5` | 1357 | `编号/名称/内容/支持的CPU模块×N/R/W`（FX5 应用篇主表） |
| `register` | 3434 | `编号/名称/内容/详细内容/设置侧/CPU`（iQ-R/iQ-L/MX） |
| `brief` | 726 | **只印编号和名称**——时钟一览、指令表里顺带列的 `SM400、SM8000` 那种 |

`brief` 就是 1.147.0 那轮发现「FX5 的 SM/SD 不止在 `2B0xx`」的来源：它没有支持矩阵也
没有 `R/W`，**查它答不了「这台支不支持」**，所以必须单独说，不能混进主表的统计里。

### `--variant-candidates` 的 `codes` 字段，数的其实是**名称对**

文档写「61 个编号只差这一个词」。复核发现这句话把三个数揉成了一个：

| 数 | 是什么 | 今天 |
|---|---|---|
| 编号 | 两种写法的清单里都出现过（含 `SM953`/`SM959` 那种主语都换了的） | **61** |
| 只差一词的编号 | 名称把「出错」换成「错误」就对得上 | **59** |
| 名称对 | `--variant-candidates` 数的那个——一个编号在两套 `shape` 里各算一对 | **60** |

那个字段原来叫 `codes`，`"codes": len(samples)` 里 `samples` 是**名称对**。字段名、
表头（`名称层`）和源码注释（`59 个编号`）三个说法互相对不上。1.149.0 改名：
`codes` → **`pairs`**、表头 → **`名称对`**、门槛常量 `_VARIANT_MIN_CODES` →
`_VARIANT_MIN_PAIRS`，并在表下加一行「名称对 ≠ 编号数」。三个数现在都写进判据里钉住。

### 一处**复算不出来**的旧数字，换成可复现的口径

原文：「本机 1934 个 SM/SD 编号里 214 个有 ≥2 种名称，其中 26 个有一对名称的 `详细`/`内容`
完全对不上」。1.98.0 那套判法我复现不出来（试了两种定义，得到 185 和 97，都不是 26）。

**不猜，改口径并写明**：今天按「两个集合不相交」这条能复现的定义重算，写成
**1917 个编号 / 422 个有 ≥2 种名称 / 97 个至少有一对名称的 `详细` 与 `内容` 都对不上**。
这不是「数字变了」，是**换了一把尺子**——所以句子里把尺子写出来了，而不是只改数字。

### 批量替换数字时，我自己把 `12000` 改成了 `12020`

把回归项数 `1200` 改成 `1202` 用的是一次性批量替换，结果 `scripts/README.md` 和
`references/tools.md` 里的 `SKILL.md 单节体量（≤12000 字符）` 变成了 `≤12020 字符`。

**没有任何东西会红**：`package_check` 判的是常量 `SKILL_SECTION_LIMIT = 12000`，
文档里那串只是字符串。回归绿、十一项自检 PASS、判据变异全过——和 1.147.0 那个
`SyntaxWarning` 一样，**错的是一句没人检查的话**。

发现方式是改完 grep 一遍上下文（`grep -n "1202"` 逐条看），不是判据抓的。所以补一条：

`SectionLimitClaimTests`（1 项）：扫 `SKILL.md` + `scripts/README.md` + `references/*.md`
里「`单节` … `N 字符`」的写法，N 必须等于 `SKILL_SECTION_LIMIT`。三处声明都被覆盖
（README 的 `≤12000 字符`、tools.md 的 `单节超 12000 字符`、pitfalls.md 的
`单节 ≤ 12,000 字符`）。**`MIN_HITS = 2` 防空转**。

正则第一版写 `(\d+) 字符`，在 `12,000` 那里只吃到 `000`，判据当场报
`('pitfalls.md', 0)`——**报错里那个 0 就是线索**：不是文档错，是判据收不了千分位。
改成 `(\d[\d,]*) 字符` 再 `replace(",", "")`。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1196 → **1203**（+6 `SpecialDeviceStatsTests`、+1 `SectionLimitClaimTests`） |
| 统计 | 8 个数字全部重算并对齐；**三个**文件互相一致 |
| 表结构 | 两种 → **三种**（补 `brief` 726 行） |
| 判据变异 | 17/17 → **20/20**（新增「清单统计漏掉 SD」「只差一词的判据退化成全收」「单节上限不再扫参考页」） |
| 手工验红 | 把清单统计改回 `9 本 / 304 页 / 4438 行` → `(9, 304, 4438, 2205, 3312) != (10, 390, 5517, 2205, 3312)`；把 `≤12000 字符` 改成 `≤12020` → `SectionLimitClaimTests` 红 |
| golden / 梯形图变异 | 17 OK / 27-0-0 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.148.0] — 2026-11-29

### `error-codes.md` 是唯一一份「全是硬编号、却一条台账都没有」的文档

量了一遍台账的分布：43 条落在 7 个文件上（`communication.md` 15、`model-matrix.md` 7、
`interrupt-pointers.md` 7、`manual-index-notes.md` 5、`special-devices.md` 4、
`pitfalls.md` 3、`review_program.py` 2）。

`references/error-codes.md` 是 **0 条**。而这份文档里全是硬编号：21 个错误码 + 7 个
特殊继电器/寄存器，一个都不能错。它又是**用户报错时第一眼看的东西**——表错了，用户会
照着改错方向。

### 21 行的名称，逐行回手册核了一遍

写了个一次性脚本，把第二节表里 21 行拿去 `manual_index.py --error <code> --manual
JY997D58701` 逐条对名称：**21/21 一致**，全部落在 `text/2D005.html`。

这是这份表第一次被真核过。之前它是抄来的——而 1.136.0 那轮三个数字错两个，错的都是
「抄」这个动作。

### 一次性脚本不算验收，所以做成常驻判据

`evals/test_manual_index.py` 新增 `ErrorTableTests`（2 项）：

| 判据 | 守什么 |
|---|---|
| `test_every_name_matches_the_manual` | 名称列必须与 `JY997D58701-AA` 原文逐字相同 |
| `test_the_table_was_parsed` | 至少解析出 18 行（今天 21）——防空转 |

**只判名称，不判原因/处理**：后两列是摘要（原文「•至数据存储器的写入次数超过2万次。」，
表里写「至数据存储器的写入次数超过2万次」）。拿摘要去比对，只会逼着人把表改成抄写——
而抄写正是 1.136.0 出错的方式。

能力边界写进 docstring 三条：① 只认 FX5 应用篇一本（`1080H` 在 iQ-R 是 FlashROM 10 万次，
拿错书就全红）；② 只对名称，**不对行归属**（「原因那一列属于这个代码」靠台账逐条引原文）；
③ 21 行对 504 行，证明「挑出来的都对」，不证明「手册里没漏抄」。

**正则第一版一行都匹配不到**：写成 `[0-9A-F]+`，而 `1080H` 末尾那个 `H` 不在字符类里。
于是「扫到 0 行、全部通过」——和 1.145.0 那个 `JY997D58901_Y` 是同一类空转，靠
`MIN_ROWS` 那条兜住。

### 台账 43 → 53 条：`error-codes.md` 从 0 到 10

| 条目 | 手册页 | 原文（去空白后） |
|---|---|---|
| `dev-sd0` | `2C001` | `SD0最新自诊断出错代码最新自诊断出错代码将被存储。` |
| `dev-sm0` / `dev-sm1` | `2B000` | `SM0最新自诊断出错(包括报警器ON)` / `…(不包括报警器ON)` |
| `dev-sm50` | `2B000` | `SM50出错解除` —— 钉住「SM50 不是发生出错」 |
| `dev-sm56` | `2B000` | `SM56运算出错` |
| `dev-sd8067` | `2C014` | `SD8067运算出错的出错代码编号` |
| `dev-sm8004` | `2B011` | `SM8004发生出错` |
| `err-1080h` | `2D005` | `1080H超过ROM写入次数•至数据存储器的写入次数超过2万次。` |
| `err-1821h` | `2D005` | `1821H～182CH轴1～12RUN中写入出错` |
| `err-3400h` | `2D005` | `3400H运算出错•应用指令中除数输入为0。` |

**手工验过判据会响**：把 `dev-sm50` 的 needle 改成网上流传的说法 `SM50发生出错`：

```
+ [] : 台账有 1 条对不上手册：[('dev-sm50', '该页里找不到「SM50发生出错」')]
```

改回即绿。

### 一条变异写了两次：第一版是无效变异

第一版写「把名称比较整个删掉」（`elif actual.strip() != name:` → `elif False:`）。
harness 判：`在变异后仍然是绿的——判据没咬住`。

**这次不是判据的错**：数据本身全对，删掉比较当然还是绿的。**「删掉一个检查」在数据正确
时永远抓不住**——它测的是「删了会不会红」，而答案永远是「不会」。那种变异不是「判据的
变异」，是「判据的删除」。

改成「比错字段」：`{row["code"]: row["name"]}` → `{row["code"]: row["cause"]}`，模拟列
错位（手册表格的列位置本来就只能按语义找）。判据立刻红。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1194 → **1196**（+2：`ErrorTableTests`） |
| 台账 | 43 → **53** 条，`error-codes.md` 覆盖 0 → 10 |
| 错误码表 | 21 行名称 **21/21** 与 `2D005` 原文一致 |
| 判据变异 | 16/16 → **17/17**（新增「错误码表比错了字段」） |
| golden | 17 OK |
| 梯形图变异 | 27/0/0 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.147.0] — 2026-11-29

### 我自己写出了非法转义，十一项自检全绿

`evals/test_package_check.py` 里有个 docstring 在讲 C3 为什么不扫文档，为了举例写了三菱
官方安装路径。原文用的是反斜杠：

```text
三菱官方安装路径 `<盘符>:\Program Files (x86)\MELSOFT\GXW3Call.dll`
```

`\P` 不是合法转义。Python 对此**只发 `SyntaxWarning`，不抛异常**，于是：

- `python -m unittest` 1192 项全绿
- `package_check.py` 十一项自检 PASS（C9 用的是 `compile()`，警告被吞掉）
- 屏幕上多出一行 `SyntaxWarning: invalid escape sequence '\P'`，夹在几百行 `ok` 中间

最后是手工 `ast.parse` 才发现的。**能编译不等于没问题**——警告是 Python 在说「这行你写
错了，我现在还容忍」，而容忍会在某个版本取消。

两处修：

| 改哪 | 怎么改 |
|---|---|
| docstring 本身 | 改用正斜杠，并注明「原页面写的是反斜杠」——不为了举例去跟转义搏斗 |
| 测试里真要反斜杠的地方 | `chr(92)` 拼，不写字面量（`test_absolute_path_in_markdown_is_not_c3` 现在这么写） |

### 但真正该修的是 C9：`SyntaxWarning` 也算失败

改掉那一处转义只是把这一次的错改掉了，**下一个同样的错还是没人拦**。所以 C9 从「能
`compile`」升级为「能 `compile` 且不报警告」：

```python
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    try:
        compile(text, name, "exec")
    except SyntaxError as error:
        issues.append({"id": "C9", "file": name,
                       "msg": f"语法错误：line {error.lineno}: {error.msg}"})
        continue
for item in caught:
    if issubclass(item.category, SyntaxWarning):
        issues.append({"id": "C9", "file": name,
                       "msg": f"语法警告：line {item.lineno}: {item.message}"})
```

`simplefilter("always")` 不是凑数：`SyntaxWarning` 默认**按（消息、类别、行号）只报一次**，
而 `catch_warnings` 里的过滤状态是进程级的——不加这句，同一个文件第二次编译就静默了，
判据会随运行顺序时灵时不灵。

### 「括号里是本机版本」这句话本身就是错的

1.146.0 给「关键手册号」一节写了条导语：「括号里是本机 e-Manual 的实际版本」。这一轮想
把判据从那一节扩到全库，第一件事是拿这条规则去套——**它自己就不成立**：

```text
- FX5 编程手册（指令、标准 FUN/FB 篇）：JY997D55801（本机 `JY997D58901-Y`，2025-10 版）
```

有括号，但括号里说的是「这一本本机没有，本机有的是另一本」。照「括号 = 本机有」去查，
`JY997D55801` 立刻被判成缺书——**判据对、规则错**。

真正的约定是**反引号**：反引号里的书号 = 本机能打开；不带反引号的是官方书号，本机不一定
有。这条约定散在好几处、从来没写成明文，1.146.0 那版导语把它写歪了。改成：

> 关键手册号（**反引号里 = 本机能打开的书号**；正文里不带反引号的是官方书号，
> 本机不一定有，没有的会明写「本机没有」）

### 判据从一节扩到全库：8 → 21 个书号

原来只查 `official-resources.md` 的「关键手册号」一节（8 个反引号书号）。规则改对之后
这条线可以放到全库：`SKILL.md` + `scripts/README.md` + `references/*.md`（`evidence-*.md`
除外，那是带日期的记录，改它等于伪造记录）。

量出来 **119 处反引号书号引用、去重 21 个**：

| 文档 | 处数 |
|---|---|
| `manual-index-notes.md` | 30 |
| `interrupt-pointers.md` | 26 |
| `pitfalls.md` | 16 |
| `communication.md` | 12 |
| `special-devices.md` | 9 |
| `manual-library.md` / `official-resources.md` | 8 / 8 |
| `error-codes.md` / `README.md` / `model-matrix.md` / `tools.md` / `gx3-and-tools.md` | 3 / 2 / 2 / 2 / 1 |

**扫全文不扫行**：`SH-081214（日）/ SH-081215ENG（英）/ 本机 `SH081271CHN-AR`` 写在同一行，
只有第三个在反引号里——按行查会把前两个误判成缺书。

**一条显式例外**：`pitfalls.md` 里的反例 `JY997D58701AB`（演示「去掉连字符会撞上不相干的
书」，它本来就该不存在）进 `KNOWN_ABSENT` 并写清原因；另一条判据钉住「这个例外在文档里
还找得到」，免得哪天反例删了、豁免变成没人用的死规矩。

`MIN_CODES = 18`（今天 21）：正则坏了会「扫到 0 个、全部通过」，所以报错里写死「先看扫描
是不是失效了，**不要直接下调下限**」。

### 两本英文手册：书号给了，本机没有

`communication.md` 讲 GX Simulator3 的端口时引了两本英文手册：

```text
来源：MX Component 手册 SH-081084ENG §8.12（GX Simulator3 通信）、SH-082395ENG
（Communication Settings Utility：逻辑站号 0–1023、端口公式）
```

书号是真的，**本机一本都打不开**——本机 97 本手册全是中文版。而这一节讲的正是
`5500 + System×10 + Unit = 5511` 这个公式和「逻辑站号 0–1023」这两个数，读者最可能拿
书号去核的就是这两处。补一句「本机没有」并说清后果：

> ——**这两本是英文手册，本机手册库没有**（97 本全是中文版），所以「0–1023」与
> 「5500 + System×10 + Unit」在本机**无法逐字核对**，只能引书号；MELSOFT 端口号见
> `SH082170CHN-H`（iQ-L）附10 与 `SH082710CHN-B`（FX5-EIP）附7。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1192 → **1194**（+2：C9 收警告、扫描下限各一条），157 秒 |
| 判据变异 | 15/15 → **16/16**（新增「语法警告不再判红」） |
| 书号 | 全库 21 个反引号书号，本机全部能打开；例外表 1 条且仍有对象 |
| golden | 17 OK |
| 梯形图变异 | 27/0/0 |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.146.0] — 2026-11-29

### 文档里引了 6 本本机打不开的手册，其中 2 本没说

`references/official-resources.md` 有一节「关键手册号」，是**用户找书的地方**。量了
一遍全包（不含 `evidence-*.md`）的书号引用：**30 个书号，8 个本机打不开**。

其中 6 个是这一节里的：

| 书号 | 本机 | 原文怎么写的 |
|---|---|---|
| `SH-082452`（硬件篇） | **没有** | 只写书号，没提本机有没有 |
| `SH-082625`（通信篇） | **没有** | 只写书号，没提本机有没有 |
| `SH-081214`（日） | 没有 | 与「本机 `SH081271CHN-AR`（中文）」写在同一行，靠反引号区分 |
| `SH-081215ENG`（英） | 没有 | 同上 |
| `SH-081084ENG` | 没有 | 在 `communication.md`，正文写了「本机未装 MX Component」 |
| `SH-082395ENG` | 没有 | 同上 |

前两本是**真问题**：一节里 5 条，另外 3 条都老老实实写了本机版本（`JY997D58901-Y`、
`JY997D58701-AA`、`SH081271CHN-AR`），唯独硬件篇和通信篇只给书号。读者拿
`SH-082452` 去 e-Manual Viewer 里搜，搜不到只会以为是自己不会用。

改法：把这一节**隐含的约定写成明文**，并给这两本标明本机没有 + 替代查法：

> 关键手册号（括号里是本机 e-Manual 的实际版本；**没有括号 = 本机没有这本**，
> 读者核不了，只能去官网下载）
> - FX5S/FX5UJ/FX5U/FX5UC 用户手册（硬件）：SH-082452 —— **本机没有**（端子接线、
>   规格这类内容只能查官网 PDF；本机的 `JY997D58701-AA` 是应用篇，不是硬件篇）
> - FX5 用户手册（通信）：SH-082625 —— **本机没有**；端口号那类问题本机能核的是
>   `JY997D65001-S`（Ethernet/EtherNet/IP/CC-Link IE FB 参考）与 `JY997D58901-Y`

### 判据第一版漏掉了全部 `JY` 开头的书号

第一版正则写的是 `(?:SH|JY|IB|BCN(?:-P)?)\d{5,}…`。`SH-081214` 能匹配（`081214`
是 6 位数字），`JY997D58901` **匹配不上**——`JY` 后面是 `997`，只有 3 位数字，
`\d{5,}` 过不去。于是「30 个书号」被量成「19 个」，而**判据漏一类比没有判据更坏**：
它给人「查过了」的错觉。

改成 `-?\d{3,}[A-Z0-9]*`，`JY997D58901-Y` / `SH081271CHN-AR` / `BCNP59990361-N` 全部命中。

### 只查「关键手册号」一节、只查反引号

- **只查这一节**：`pitfalls.md` 里有个**反例** `JY997D58701AB`，在演示「去掉连字符
  会撞上不相干的书」——它本来就该不存在。扫全文会把这条正确的反例判成错，和
  `--device Y0` 是同一类问题。
- **只查反引号**：反引号在这个文件里就是「本机版本」的记号；同一行的日文/英文书号
  不加反引号，本机也确实没有。按行查会误判。

### 手工验了一次

把 `本机 \`JY997D58701-AA\`` 改成 `-AZ`：

```
AssertionError: … 本机打不开：['JY997D58701-AZ']
```

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1190 → **1192**（`test_manual_index.py` +2，新增 `BookCitationTests`） |
| 书号 | 关键手册号一节 8 个反引号书号，全部本机可打开 |
| 判据变异 | 14/14 → **15/15**（新增「书号只认 `<manual>` 不认展示键」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.145.0] — 2026-11-29

### 文档命令从「选项存在」再往前一步：书号和页码

1.144.0 给 167 条文档命令装了护栏，但只查「选项名存在」。这一轮试着查**参数值**，
第一件事是先量「哪些参数值能查、哪些不能」——**结果一半不能查**：

| 参数 | 能查吗 | 为什么 |
|---|---|---|
| `--manual` / `--page` | **能** | 书号或页码不存在是无歧义的错，用户照着敲必然失败 |
| `--device Y0` / `M10` / `T3` | **不能** | `scripts/README.md` 里那几条是**故意演示「没查到不等于不存在」**的边界例子，要求「查得到」会把正确示例判成错的 |
| `--search` | **不能** | 关键词搜不到很正常（手册没写这个词） |
| `--model` | 能，但只有 2 条 | 两条都指向矩阵里真有的型号 |

`--device` 那条实测过：三条都返回「设备表里没有这一行」加一段边界说明，**这正是它们
被写进文档的原因**。判据要是要求它们「查得到」，就得把这三条正确的示例删掉。

### 第一版判据是错的，被 `JY997D58901_Y` 抓出来

写完第一版，`scripts/README.md` 第 329 行立刻红了：

```
('README.md', '... --manual JY997D58901_Y', '没有这本书：JY997D58901_Y')
```

而那一行是**故意**的——它在演示「下划线/小写也收」。跑一遍 CLI 确认：

```
$ python scripts/manual_index.py --page 0C05B --manual JY997D58901_Y
JY997D58901-Y  text/0C05B.html
BIN32位脉冲输出
```

**判据对、实现错**：我拿字符串直接去库里比，而 CLI 有一套规范化。查了
`manual_index.py` 的匹配那一行：

```python
want in (_manual_id(b.meta["manual"]), _manual_id(b.key))
```

一本书有两个可比较的标识：`<manual>` 元素（`JY997D58901`）和展示键
（`JY997D58901-Y`，带版本后缀）。第一版只收了前者，于是「带版本后缀的写法」被判成
不存在。**复用 CLI 自己的规范化，不另写一套**——另写一套就是第二个事实源。

### 手工验了两次它真会响

把一条文档命令的页号改成 `text/0C05Z.html`：

```
AssertionError: ... 'JY997D58901 没有 text/0C05Z.html 页'
```

改回去就绿。

### 两条下限

`MIN_QUERIES = 12`（今天扫到 19 条带书号/页号的命令）；报错文案同样写死「先看扫描
是不是失效了，不要直接下调下限」。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1188 → **1190**（`test_manual_index.py` +2，新增 `DocManualQueryTests`） |
| 文档书号/页码 | 19 条全部存在（含 `JY997D58901_Y` 这种带版本后缀的写法） |
| 判据变异 | 13/13 → **14/14**（新增「文档书号不做规范化再查」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.144.0] — 2026-11-29

### 文档里的 170 条命令，没人查过它们能不能跑

`SKILL.md` / `references/*.md` / `scripts/README.md` 里散着 **167 条**
`python scripts/xxx.py …`。这些是**用户照着敲的东西**——写错一个选项名，用户拿到
`unrecognized arguments`，然后会怀疑整个包。

而这类漂移极其安静：把 `--probe-mcp` 改名成 `--probe`、或者删掉一个没人用的选项，
**没有任何判据会响**。C2 查的是引用与锚点，C4 查版本与项数，都不是命令行。

先跑了一遍现状：**167 条全过，0 个未知选项**。所以这条判据不是修 bug，是**装护栏**。

### 判据查什么、不查什么

查两件事：脚本文件在不在；命令里每个 `--flag` 是不是该脚本真有的选项。

不查参数值对不对（那要真跑，会读工程、连 MCP），也不查命令能不能成功退出。

选项清单是**静态扫出来的**：`add_argument("--xxx")` + `add_version_argument` 带来的
`--version` + `JsonAwareParser` 带来的 `--json` + 少数手写解析的开关（`"--x" in argv`）。
静态扫的代价是可能漏掉动态拼出来的选项名——目前 17 个脚本都没有那种写法；真漏了会
报「未知选项」，届时补一条例外，**不要放宽成「扫不到就不查」**。

### 手工验了一次它真会响

改一条文档命令加个不存在的选项：

```
$ python -m unittest evals.test_package_check.DocCommandTests
AssertionError: ... ('README.md',
  'python scripts/model_matrix.py --render --bogus-flag > …',
  "未知选项：['--bogus-flag']")
```

改回去就绿。**判据自己也得被验一次**，否则「167 条全过」和「压根没扫」在屏幕上一样。

### 两条防空转的下限

1. `MIN_COMMANDS = 120`：正则一坏就「扫到 0 条、全部通过」——那比不查更坏。
   报错文案里写死了「不要直接下调下限，先看是不是扫描本身失效了」。
2. `evidence-*.md` **故意豁免**：那几份是带日期的记录，记的是「当时跑了什么」。
   今天把选项改名了去改历史记录，等于伪造记录。另一条判据钉住这个豁免还有对象，
   免得哪天 evidence 文件全删了、豁免清单变成一条死规矩。

### 顺带改准一句自己写的推断

1.143.0 我在端口表里写了「EIP 模块的 5554/5555 是模块手册写死的，**不是 `SD10084`**」。
这话是推断，得核：查了 `--device SD10084`（`JY997D58701-AA` `2C016`「MELSOFT连接TCP
端口编号」，只存值、手册不给常量、FX5S/FX5UJ/FX5U/FX5UC 支持），又用 `--search SD10084
--manual SH082710CHN` 确认**EIP 手册的段落索引里搜不到它**。推断站得住，但措辞改成
可核的形式：

> 模块手册的端口表列为**固定值**，不走 `SD10084`

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1185 → **1188**（`test_package_check.py` +3，新增 `DocCommandTests`） |
| 文档命令 | 167 条全部通过（脚本在、选项在） |
| 判据变异 | 12/12 → **13/13**（新增「文档命令的选项清单扫不到」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.143.0] — 2026-11-29

### 想量「台账覆盖率」，量出来的结论是「这个指标不能用」

上一轮留了个方向：给台账加覆盖率下限。先量了一遍：

```
文档里的数字/地址 token：1579
被台账 needle 命中：      266   （16.8%）
```

看着像个可以挂下限的数字，但拆开就散了：`evidence-*.md` 是历史证据日志，本来就
不该进台账；`special-devices.md` 是一整张 `SD`/`SM` 表，全进台账要几百条低价值条目。
**按文档算覆盖率，只会逼着人往台账里塞凑数的条目**——那比没有下限更坏。

换了个更准的问法：**凡是说「默认 / 上限 / 最大 + 数字」的句子，有没有出处？**
量下来 42 句命中、34 句没出处——但逐条看，绝大多数是 `默认不带参数值（1.103` 这种
**版本号**和「上限不该贴着数据边界」这种**讲行为的话**。句子级判据要分清这两类，
得靠语义理解，做不成判据。**两条路都放弃了，理由记在这里**，免得下次有人再走一遍。

### 换成能判的那一类：端口

端口是这个包里最贵的数字——5007 套到 FX 上，包发出去了一个包都不回。而且端口
是**有限的、字面的、没有歧义**的一类，适合做判据。

一查就查出缺口：`communication.md` 写着「FX5-EIP 模块手册写 **5554**（TCP）/
**5555**（UDP）」，**没有书号也没有页码**——正是 `official-resources.md` 第 4 节
说的那种「没法核对」的话。补上了 `SH082710CHN-B` `11001` 的三条原文：

| 结论 | 原文 |
|---|---|
| TCP 5554 | `5554 15B1H MELSOFT通信端口(TCP/IP)` |
| UDP 5555 | `5555 15B2H MELSOFT通信端口(UDP/IP)` |
| 可指定范围 | `1～2221、2223～5548、5570～44817、44819～49511` |

### 顺带查出一个口径缺失：EIP 模块的端口范围不是 65534

同一页给了范围，和文档里已有的那个**不是一个口径**：

| 场景 | 可指定范围 |
|---|---|
| CPU 模块内置以太网 | `1～5548`、`5570～65534`（`5549～5569` 整段系统占用） |
| EtherNet/IP 模块 | `1～2221`、`2223～5548`、`5570～44817`、`44819～49511` |

差别在两头：**EIP 的上限是 49511**，按 65534 去配会失败；它还把 `2222`（`0x8AE`）
和 `44818`（`0xAF12`，EtherNet/IP 自己的端口）摘了出去。系统占用那段两处写法也不同：
CPU 口径是整段，EIP 表把 `5552`（自动 UDP）/ `5554`/`5555`（MELSOFT）/ `5561` 单列
——**都是「不要占」，但原因不一样**。已写成两张并排的表。

### 新判据：每个字面端口都得有个交代

`test_every_port_in_the_table_has_a_decision`：端口表里的端口，要么进台账
（`PORT_BACKING`），要么进例外表并写清原因（`PORT_UNBACKED`）：

```python
PORT_UNBACKED = {
    "5562": "本机实测（FX 仿真器只监听它）；手册里没有「仿真器用 5562」这句话",
    "5511": "`SH-081084ENG` 是英文手册，本机库没有；正文已注明是手册口径、不是连出来的",
    "5500": "MX Component 端口公式的基数，不是固定端口",
}
```

「不可能有本机台账」分三种：手册里根本没这句话（实测得来）、手册是英文的不在本机库、
或者它压根不是端口而是公式里的基数。**三种都写在明面上，不许默默放过。**

判据自己也有下限：`assertTrue(unbacked, ...)` ——如果例外表里的端口全都能在台账里
找到，说明例外分支已经失效，判据只剩个空壳。

### 能力边界：子串匹配会让范围串「顺带命中」

`5562` 会被 `5549～5569` 这种范围串命中。所以这条判据保证的是**「有个交代」**，
不是「交代的是同一件事」。写进了 docstring——不然下一个人会以为它比实际更硬。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1184 → **1185**（`test_claims.py` 7 → 8 项） |
| 台账 | 40 → **43 条**（`port-5554` / `port-5555` / `port-range-eip`） |
| 判据变异 | 11/11 → **12/12**（新增「端口例外判断失效」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.142.0] — 2026-11-29

### `R25` 的轴→脉冲输出点，找到手册页了

上一轮清单里挂着一条「`R25` 的轴→脉冲输出点映射：还没找到手册页」。`R25` 的
docstring 当时写的是「**脉冲点 `Y(轴-1)`、方向点 `Y(轴+3)`**，四工程零例外」——
`Y(轴-1)` 有四个真实工程撑着，`Y(轴+3)` 只有实测，两者被并列写在同一句里。

在手册库里搜到了，而且**两条命中的分量不一样**：

| 结论 | 手册原文 | 页 |
|---|---|---|
| 脉冲点 = `Y(轴-1)` | `固定为轴编号-1的输出软元件(Y)` | `JY997D58701-AA` `23000` 轴通用参数脚注 |
| 轴1–4 = `Y0`–`Y3` | `脉冲输出端PULSE(脉冲串)Y0Y1Y2Y3` | `JY997D58701-AA` `27000` 35.1 的 LED 逐轴表 |
| 方向点 = `Y(轴+3)` | **没有逐轴原文** | 同页对 CPU 模块只写范围 `Y0～Y17`，`Y+4`/`Y+5` 只给了扩展模块 |

所以这一轮把两条有原文的进了台账（38 → 40 条），把没有原文的那条**在文档里降级**：

> 「方向点 = `Y(轴+3)`」**没有逐轴原文**：同一页把 CPU 模块的方向输出写成范围
> `Y0～Y17`，只对高速脉冲输入输出模块给了 `Y+4`/`Y+5`（基址+4/+5）。所以
> `Y(轴+3)` 是「模块基址+4」加四工程实测的类推，**不是手册逐字结论**。

这不影响判据——`assigned` 只看勾选表非空，不解析方向点。但**写在同一句里就没人
分得清哪条硬、哪条软**，而下一个人很可能拿「方向点」去做新判据。

### 顺着写文档，把三处「判不了」钉成已知边界

改 docstring 时必须回答「那到底能判到什么程度」，于是把边界一条条写清、各配一条
测试钉住：

1. **只勾方向点也算「已分配」**（`test_axis_direction_only_counts_as_assigned_known_gap`）。
   `assigned = bool(devices)`，三张勾选表的勾混在一起。用户只勾 `[4]`（Y4，方向）
   没勾 `[0]`（Y0，脉冲）时，判据不报，而这个轴实际不会出脉冲——**正是 `R25` 想
   抓的那件事，漏了**。不改的理由：要分清「勾的是脉冲点还是方向点」，就得依赖
   `[4]`→`Y4` 这个只有实测支撑的对应关系，拿类推收紧判据会把 CW/CCW 模式
   （`Cw`/`Ccw` 两张表）误判成「没勾脉冲点」。**缺的是一份「只勾方向」的真实样本。**
2. **只认 `K1..K4`**（原有测试）。手册里 FX5 写法的轴号是 `K1～K12`，`K5`–`K12`
   是扩展模块的轴，一律不判。
3. **只判 `FX5U*` 前缀**（`test_axis_config_skips_fx5s_known_gap`）。手册写明
   `FX5S/FX5U/FX5UC` 都是 `Y0～Y3`、`FX5UJ` 是 `Y0～Y2`，但 `FX5S` 不匹配这个
   前缀，FX5S 工程的定位轴**根本不查**。扩过去本身安全（节点名不存在时 `seen`
   为假、该轴不进结果），**缺的是样本，不是代码**。

三条都是「钉住现状」而不是「修好」。钉住的价值在于：哪天有人动这块，会先看到
说明，而不是以为自己发现了一个新 bug、顺手「修」成更坏的东西。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1182 → **1184**（`test_review.py` +2） |
| 台账 | 38 → **40 条**（`axis-pulse-offset` / `axis-pulse-led`，两条都已回手册逐字核过） |
| 判据变异 | 10/10 → **11/11**（新增「assigned 恒为真」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.141.0] — 2026-11-29

### 第二个口径从散文里搬进结构

`FX5U` 的程序容量**有两个都对的数字**：出厂默认 64000 步、可设上限 128000 步。
1.136.0 之前的错就是拿后者当容量。修的时候把上限塞进了 `note`：

```json
"program_memory": {
  "value": "64000 步",
  "note": "默认；可设 128000 步，需固件 ≥1.100 且执行时间变长。产品页的 128k steps 是可设上限…"
}
```

当时看着能用，两个数字都在。但它有两个后果，都是事后才看清的：

1. **渲染上，第二个数字只在表下的条件行里**。格子里是 `64000 步※`，读者扫表格时
   128000 根本不在视野里——「去表下找条件行」这一步本来就不该有。
2. **判据上，上限没法单独核**。`note` 是一句话，不是一条事实：`issues_of` 能查
   「来源在不在 `sources` 里」，查不了「这句话里的 128000 有没有出处」。

现在是：

```json
"program_memory": {
  "value": "64000 步",
  "source": "fx5-manual",
  "qualifier": "默认",
  "max": {"value": "128000 步", "source": "fx5-manual",
          "note": "需固件 ≥1.100，且执行时间变长"},
  "note": "产品页的 128k steps 是可设上限，不是出厂容量"
}
```

表格变成 `64000 步（默认，可设上限 128000 步）※`，条件行只留固件闸和口径说明。

### 四条新判据，一条防误报

| 判据 | 守什么 |
|---|---|
| `max` 必须自带 `source` | 借 `value` 的出处等于没核——这正是 1.137.0 `prog-cap-max` 那条错 |
| `max.value` ≠ `value` | 相同就不是第二个口径，是重复；留着让人以为核过了 |
| `value is None` 时不许有 `max` | 上限依附于默认值，没有默认值就没有上限 |
| `note` 里「可设/上限/最大」**紧挨着**数字 → 判红 | 第二个数字不许住在散文里 |

第四条是形状判据，风险是**误报**。`iQ-R` 五行的 note 是「物理 I/O 点数，不是 X/Y
上限；X 软元件到 X2FFF」——「上限」后面接的是分号，说的是「这不是上限」。所以正则
要求关键字与数字之间**不许跨标点**，并专门配了一条反面判据
（`test_note_about_what_a_number_is_not_is_not_a_second_caliber`）钉住它不响。

第一版正则写成 `[^，。；、\s]{0,4}\d`，漏了「可设 **128000**」中间那个空格，
正面判据当场红——**判据对、实现错**，改的是实现。

### 上限接到了台账上

`test_matrix_upper_limits_have_claims`：矩阵里每个 `max.value` 的数字串，台账里必须
有一条 `needle` 含它。`issues_of` 只管「有没有写 source」，管不了「那个 source 里到底
有没有这句话」——**这一层只有台账能管**。矩阵或台账任何一边单独改都会红。

判据自己也有下限：`assertGreater(sampled, 0)`——一条 `max` 都没有时它直接报「这条判据
现在是空的」，不许静默通过。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1176 → **1182**（`test_review.py` +5、`test_claims.py` +1） |
| 判据变异 | 9/9 → **10/10**（新增「散文里的第二个数字不再判红」） |
| 十一项自检 | PASS（源码 + zip + 解包副本） |

## [1.140.0] — 2026-11-29

### 探针跑成功了，却一句话都不说

清单 §15.4 第一条是「`--probe-mcp` 实测一次」。跑了：

```
$ python scripts/package_check.py --probe-mcp
PASS：十一项合规自检全部通过
```

**十秒返回，零 `WARN`。** 按设计，五个 server 连不上时应该各出一条 `W11`。什么都没有，
于是我怀疑是「判据写了但没接上」——这个形状在本包出现过三次（`_emit_failure` 漏改
`return 2`、`PortFactTests` 类头被吞、`R24` 的依据含糊），每次都成立。

这次不成立。直接跑 `mitsubishi_mcp_cli.py all`：

```
gx3-tools 15 / bridge-tools 7 / gxworks2-tools 51 / multiplc-tools 55 / agent-check 53
```

五个 `ok: true`，`tool_count` 全部命中 `MEASURED_MCP_TOOLS`。**零 `W11` 是对的**：
探针真连上了，常量也真对得上。

### 但「对了」这件事，输出里看不见

屏幕上 `PASS：十一项合规自检全部通过` 这一行，**探针跑了是这个样，压根没跑也是这个样**。
唯一的区别在耗时上，而耗时不会留在输出里。这就是我盯了半天的原因——不是我不信判据，
是判据没给我信它的凭据。

更刺眼的是不对称：`--zip` 模式下探针被跳过，专门打一行
`--probe-mcp 在 --zip 模式下不生效…已跳过实测`；**跳过会说话，成功不说话**。
这个包的规矩是「说了不做比默默不做强」，反过来同样成立——**做了不说，等于没做**。

修法：`probe_mcp_tools(..., notes=None)` 收一个收集器，每命中一个 server 追加
`"gx3 15"`；`check()` 透传；`main()` 汇总成一行

```
PASS：十一项合规自检全部通过
MCP：探针实测与常量一致 —— gx3 15 / gxworks3 7 / gxworks2 51 / multi-plc 55 / gxworks-agent 53
```

**摘要只列真对上常量的那几个。** 连不上的混进「一致」里，摘要就从证据变成了安慰——
比不打印更坏，它让人以为复跑过了。这条单独有判据守着
（`test_probe_notes_only_list_servers_that_matched`）。

`--json` 里**不塞**这行摘要：那份清单的契约是「问题」，塞一条 `level` 非 `warn` 的记录进去，
`code = 1 if any(i.get("level") != "warn")` 会直接把退出码判红。所以摘要只走人类可读输出，
也有一条判据守着（`test_probe_summary_stays_out_of_json_output`）。

### 顺手量出来的一个漂移

`references/tools.md` 和 `SKILL.md` 都写着「要起五个子进程（本机约 28 秒）」。
本轮三次实测：**10.5 / 10.8 / 10.8 秒**。差了三倍——28 秒大概是某次冷启动
（`npx` 首次拉包）留下的数字，之后一直被复制。改成实测值并标日期。

### 顺带：C3 抓了我自己

排查时我把探针原始输出落到 `probe_all.json` 想慢慢看，跑下一次自检就红了：

```
FAIL：1 项违规
  [C3] probe_all.json: 写死机器绝对路径
```

文件里确实有 `C:\Program Files (x86)\MELSOFT\...`。判据没错，是我不该往包根目录扔临时文件。
**这条记在这里，是因为它是「判据保护了包」的正面样本**——包括保护包不受我自己的手。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1172 → **1176**（`test_package_check.py` 70 → 74 项） |
| 判据变异 | 8/8 → **9/9**（新增「探针成功摘要不打印」） |
| 探针实测 | 五个 server 全连上，`tool_count` 与常量一致 |
| golden / 梯形图变异 / 十一项自检 | 17 OK ｜ 27/0/0 ｜ PASS |

## [1.139.0] — 2026-11-29

### `R24` 的映射终于有了页码

`R24` 是全包唯一「参数 × 程序」交叉检查：程序读了某个模拟量通道，参数里那个通道的
「转换允许」却是禁止 → 读到的是**无效值而不是 0**，看着像有数。它给出的改法直接落到
用户的 `SD` 地址上，**地址错了，改法就错了**。

而它的依据原来写的是：

> 依据（官方手册与多个来源一致）：AD 通道 1 的数字值在 `SD6020`、通道 2 在 `SD6060`、
> DA 输出值在 `SD6180`

**「官方手册与多个来源一致」正是这个包自己在 `official-resources.md` 第 4 节里说不能写的
那种话**——没法核对。判据盯着别人，自己脚底下这块却是虚的。

现在有页码了：`JY997D58701-AA` `29000`「36.1 规格」的「软元件分配」三行原文

```
SD6020(ch1的A/D转换后的输入数据)
SD6060(ch2的A/D转换后的输入数据)
SD6180(通道1的输出设定数据)
```

顺带解决了上一轮留下的问题：**通道归属**（谁是 ch1、谁是 ch2）原来只有「名字」这一层，
现在三条台账把地址、通道、方向都锚住了。

### 新判据：代码里的地址必须能在台账里找到

`test_analog_map_addresses_have_claims`：`review_program.ANALOG_CHANNELS` 里出现的每个
`SD` 地址，台账里必须有一条 `needle` 含它。**改代码或改台账，任何一边单独动都会红。**

变异验证：把 `SD6020` 改成 `SD6021`，判据报
`R24 用了这些地址，但台账里没有原文出处：['SD6021']`。

这条判据的形状值得记：它不查「地址对不对」（那要人看手册），它查**「代码声称的依据还在不在」**。
`R24` 的三条地址现在有两个独立来源（代码常量 + 台账原文），**任何一个单独漂移都会红**。

### 台账 36 → 38 条

新增 `ad-ch2`、`da-ch1`；`sd6020-alias` 的 `claim` 改成写明「且点明是通道 1」。

### 验收

| 项 | 内容 |
|---|---|
| 回归 | 1171 → **1172**（`test_claims.py` 5 → 6 项） |
| 台账 | 36 → **38 条** |
| 判据变异 | 8/8（未新增条目；新判据的变异在 CHANGELOG 里手工记了） |
| golden / 梯形图变异 / 十一项自检 | 17 OK ｜ 27/0/0 ｜ PASS |

## [1.138.0] — 2026-11-29

### 台账从 21 条扩到 36 条

上一轮建的 `evals/claims.json` 只覆盖了那三个错数字周边。这一轮把**文档里反复被引用、
又最容易抄错的数字**补进去：

| 组 | 条目 | 出处 |
|---|---|---|
| 软元件上限 | `D0～D7999`、`M0～M32767`、`M0～M7679` | `JY997D58701-AA` `08003` |
| `SD` 编号 | `SD5500`（轴1 定位当前地址低位）、`SD10086`（MELSOFT 直接连接端口）、`SD6020` 的第二个名字 | `2C011` / `2C016` / `29000` |
| `SM` 两族 | `SM400` 始终 ON、`SM8000` RUN 监视常开 | `2B003` / `2B011` |
| 中断四段 | FX5 的 `I0～I15` 输入 / `I16～I23` 高速比较 / `I28～I31` 内部定时器 / `I50～I177` 模块；iQ-R 上界 `I1023` | `06008` / `1A00C` |
| 程序容量 | R04CPU `40K步(160K字节)`、R120CPU `1200K步(4800K字节)` | `SH082489CHN-H` `0A000` |

中断那四条用的是**带语义的 needle**（`I0～I15是在CPU模块的输入中断`），不是光秃秃的
`I0～I15`——后者在那一页里出现三次，证明不了是哪一段。

### 顺带补了一处来源：iQ-R 的程序容量原来只有产品页

`model-matrix.json` 的 iQ-R 五档容量一直只引产品页。手册 `SH082489CHN-H` `0A000`
的硬件规格表里写着 `10K步(40K字节) 15K步(60K字节) … 1200K步(4800K字节)`——
**这张表带字节数，而产品页不带**。补上之后多出一个能自查的判据：

> iQ-R 是 **4 字节/步**（40K步 = 160K字节），FX5 是 **2 字节/步**（64K步 = 128K字节）。

这正好解释 1.136.0 那个错为什么看着像对的：产品页写 FX5 `128 k steps`，而 FX5 的程序存储器
就是 128K **字节**——**「128K」在两个不同单位上都成立**，只有回手册看默认值才分得开。

### 台账的边界：它证明「这页有这句话」，不证明「这句话属于那一列」

手册表格在文本里是**先表头、再逐行**：`FX5S/FX5U/FX5UC CPU模块  FX5UJ CPU模块 …`
之后才是 `M  M0～M32767  M0～M7679`。表头和它的数据行在文本里不相邻，
所以「FX5UJ 的 M 到 M7679」这种**列归属**结论，台账只能证明「两档上限都在这一页」，
归属仍要人看表头。

这条写进了 `test_claims.py` 的 docstring。**判据的能力边界要写在判据旁边**，
不然下一个人会以为「台账过了 = 归属也对」。

### 下限从 15 提到 30

`test_ledger_has_a_floor` 原来定 15，是因为当时只有 21 条。现在 36 条，
下限提到 30——**「砍到三五条就能全绿」的窗口要跟着收**，否则防作弊的判据自己会变成摆设。

## [1.137.0] — 2026-11-29

### 把上一轮的手工核对，做成能反复跑的台账

1.136.0 那三个错数字是**手工**核出来的：拿手册一页一页翻，核完把结论写进文档，
对话一关就散。**「我核过」这句话不可复现**——下一个人要么信，要么重做一遍，
而且不知道当时核的是哪一页。

这一轮把它变成数据：`evals/claims.json`，21 条，每条四个字段

```json
{"id": "prog-cap-default", "doc": "references/model-matrix.md",
 "claim": "FX5U/FX5UC 程序容量默认 64000 步",
 "manual": "JY997D58701", "page": "text/05001.html", "needle": "•64000步•128000步"}
```

`evals/test_claims.py` 把这张表跑一遍。三条判据分别守：

1. **表本身完整**——五字段齐全、`id` 不重复、`doc` 真存在、`needle` 够长。
2. **`doc` 里必须出现这个书号**——「台账说有出处、文档里根本没引」比没出处更坏，
   它让读者以为已经核过了。
3. **真去手册里找那句话**——找不到就红。

### 判据第一次跑，抓的是我自己的台账

`sd6020` 的 `needle` 我写成 `数字输出值`——去掉空白只剩 **5 个字符**。而同一页上
`SD6180` 叫「数字输入值」，两个编号共用一页，5 个字的串在这页里出现两次以上。
**这条判据如果留着，它永远绿，而且绿的原因跟「文档对」没关系。** 改成
`SD6020、SD6060数字输出值`（带上编号本身），才真正锚在那一行上。

同一轮还发现 `prog-cap-max` 的 `needle` 是 `64000步`——那也是**默认值**的串，
用它「证明」可设 128000 步，等于用 A 的证据支持 B。换成
`选择了128000步时动作将发生`，另外补了一条 `prog-cap-fw`（固件闸原文）。

**这就是「台账」和「我核过」的区别**：前者会被判据咬，后者不会。

### 第 2 条判据逼出一处「有结论、没出处」

`communication.md` 写「5549–5569 为系统占用」，但那一行只引了 `JY997D65001-S`（FX5
以太网参考），**这句其实出自 `JY997D58901-Y` `12000`**（`SP.SOCOPEN`：
`5549～5569(15ADH～15C1H)已被系统使用,请勿指定`）。台账要求 `doc` 里出现书号，
这条当场过不去——于是补了出处。

**判据不只查「说得对不对」，也查「出处是不是真在那儿」。**

### 一处刻意的「不判」

**不判 `claim` 的措辞和 `needle` 是否一致。** 前者是转述（「默认 64000 步」），
后者是手册原话（`•64000步•128000步`），本来就不该逐字相同。拿它做判据只会逼人
把转述改成抄写——而**抄写正是 1.136.0 出错的方式**：把产品页的 `128 k steps`
抄进矩阵，没看默认值。

### 一条防作弊的下限

`test_ledger_has_a_floor`：条目数 ≥ 15。**删条目就能全绿**是最省事的作弊——
把 21 条砍到 3 条，剩下三条当然都过。下限不追求「越多越好」，只保证「砍到三五条」
会被发现；真要减，先改这个数并在 CHANGELOG 写清为什么。

### 判据与验收

| 项 | 内容 |
|---|---|
| 新增模块 | `evals/test_claims.py`（5 项）+ `evals/claims.json`（21 条）；总入口从六块变**七块** |
| 回归 | 1166 → **1171** |
| 判据变异 | 7 → **8**（新增「证据台账不归一空白」：把 `_norm` 改成原样返回，跨格 needle 全找不到，判据红） |
| 十一项自检 | PASS |
| golden / 变异 | 17 OK ｜ 27/0/0 |

`needle` 的比对要**去掉所有空白**：手册表格会把一格拆成好几行（`5007` / `138FH` /
`MELSOFT通信端口(TCP/IP)` 各占一行）。不归一的话，人会去把 needle 改成只写 `5007`
——**判据就这么被改弱了**。所以第 8 条变异专门守这一行。

## [1.136.0] — 2026-11-29

### 三处「抄了产品页、没回手册」的数字

这一轮不改代码，**拿本机 e-Manual 去核对矩阵和通信页**。三处对不上。

**① FX5U / FX5UC 程序容量写成「128K 步」。**

产品页原文是 `Program memory 128 k steps`。本机 `JY997D58701-AA` `05001`
（3.2 程序容量设置）写的是：

> 设置范围 •64000步 •128000步 ｜ 默认 64000步
> 选择了128000步时动作将发生如下所示变化。…各指令的执行时间将延长。
> 对固件版本低于"1.100"的CPU模块，请勿写入超过64000步的程序。

`128K` 是**可设上限**，出厂 64000，还带固件闸和性能代价。矩阵把上限当容量，差一倍。
**产品页没错**——它说的是「program memory」的上限。两个数字都对，混用才错，
和 302/321 个方法那次同一个形状：**写清哪个是默认，别只留一个数**。

**② 「位单位 ≤7168，超限返回 `0xC056`」。**

`--search 7168` 与 `--search C056` 在 11 本 iQ-F 手册里**零命中**。FX5 的 SLMP FB
（`JY997D65001-S` `03004`/`03005`）写的是：

> i_uDevicePoints 软元件点数 1～960、1～3972
> •子指令的第0位为0的情况下:1～960 •子指令的第0位为1的情况下:1～3972
> 出错代码 100H i_uDevicePoints(软元件点数)的设定值不在范围内

`7168` 是 Q/L 系 3E 的口径；`0xC056` 在 iQ-L/MX 手册（`SH082170CHN-H` `2D003`）里是
「**超过最大地址**」——`写入和读取请求超过最大地址`。把它当点数超限的标志，
会把「一次读太多」误诊成「地址越界」，然后去查一个根本不存在的地址问题。
**错误码指错方向比没有错误码更贵。**

**③ iQ-R 的「X/Y 点数容量 4096」。**

产品页规格表确实写着 `Number of I/O points (X/Y) 4096`——但那是**物理 I/O 点数**。
软元件范围在 `SH081316CHN-S` `0D000`：

> 输入 •R00CPU、R01CPU、R02CPU:X0～X1FFF(8192点) •上述以外的CPU模块:X0～X2FFF(12288点)

问「iQ-R 的 X 能用到几号」的人，4096 会让他以为 `X1000` 就超了。行名改成
「I/O 点数（X/Y）」，条件写进表下的条件区。

### 渲染器把「有值的条件」静默吃了

`render()` 只在 `value is None` 时印 `note`，`format_model()` 却对任何值都印——
同一份 JSON 两个视图，矩阵里只剩一个光秃秃的数字。`model-matrix.json` 早就支持
`{value, note}`，**是渲染这一层把它丢掉的**。现在：

- 有值的格子带 `（note）`；
- 整行同一个条件只印一次（iQ-R 五个型号逐格重复同一句会把表读成散文），
  格子标 `※`，条件集中写在表下的「带 `※` 的值：条件」。

来源侧同时松了一格：**允许没有 URL**。本机 e-Manual 只有书号 + 页号，
原来 `test_every_source_has_title_and_url` 要求每个来源都 `https://`，等于逼着给手册
编一个点不开的链接——**点不开的链接比没有链接更坏**，它会被当成「查过了」。
现在判「能定位」：`url` 或 `manual`+`page`，两者都没有才红；`issues_of()` 同步加这条。

### 新判据 7 项（1159 → 1166）

`ModelMatrixTests` 从 8 项到 11 项：

- `test_note_on_a_known_value_is_rendered`——合成两个模型，一个有 note 一个没有，
  断言 note 出现在渲染结果里。**这是渲染器那条缺陷的直接判据**。
- `test_shared_note_is_printed_once_not_per_cell`——三个模型同一个条件，断言全文只出现
  一次、三个格子都带 `※`。
- `test_fx5_program_capacity_carries_its_condition`——真数据：`FX5U`/`FX5UC` 的
  `program_memory` 必须是 `{value: "64000 步", note: "…128000…"}`，且 `value` 里不许
  出现 `128K`。

`test_manual_index.py` 新增 `SlmpPointLimitTests` 4 项：

- `test_fx5_fb_limits_bit_units_to_3972`——`03004` 页里同时有 `1～960`、`1～3972`、`100H`。
- `test_7168_is_not_in_the_fx5_ethernet_manual`——`JY997D65001` 全文搜 `7168` 零命中。
- `test_c056_is_absent_from_iq_f_books`——11 本 iQ-F 手册搜 `C056` 零命中。
- `test_c056_means_address_overflow_not_point_count`——`2D003` 页里 `C056H` 与
  「超过最大地址」同时出现。

后三条是**有保质期的判据**：它们守的不是「数字对不对」，是「这句『查不到』还成不成立」。
哪天装了新手册把 `7168` / `C056` 写进 iQ-F，这三条会红，提醒回去改文档——
**证据会过期，判据负责报时**。`skipUnless(MANUAL_ROOT)` 守着，换台没装手册库的机器跳过。

变异验证：把 `render()` 里印 note 的两行改成 `if False`，`ModelMatrixTests` 12 项里
**3 项红**（两个渲染判据 + 文档同步）。这条变异已经作为**第 7 条**进
`evals/run_judge_mutation.py`（原来 6 条），`--self-test` 与 7 条对照全过——
**判据不只要绿，还要能证明它会红**。

### 一条踩坑：别用 `discover` 跑这个包

```
python -m unittest discover -s evals -p "test_*.py"   # Ran 2318 tests, 6 分钟
python evals/test_mitsubishi_mcp_cli.py               # Ran 1166 tests, 2 分 50 秒
```

总入口已经 `import` 了六个分模块，`discover` 会把同一批用例再收一遍——**2318 正好是
1159×2**，看着像「测试翻倍了」，其实是同一批跑两遍。写进 `references/tools.md`。

## [1.135.0] — 2026-11-29

### 上一轮那句「这次是真的」，也是错的

1.134.0 的结尾写着：

> **剩下一个 `read_project.py` 这次是真的**：`--project` 要真 `.gx3`，内部还要起
> 只读 MCP 子进程拿 ASCII 梯级，`--xml` 要 GXW3Call 导出的 XML——`evals/_support.py`
> 里的假 server 走的是**协议层**，不是这里要的 POU 指令表。

三句话里两句是错的：

* `.gx3` 不用真的——`_build_gx3()` 就能造；
* XML 不用 GXW3Call 导——`plcopen_xml.py` 的 docstring 自己写着格式
  （`<instruction step="0" content="LD X0" />`），纯文本，`utf-16` 就行；
* MCP 那一侧**确实**要一个 server，但 `scan_instructions.CLI` 是个常量
  （`Path(__file__).parent / "mitsubishi_mcp_cli.py"`）——**换成桩就行**。

### 于是 13 个带 `--json` 的脚本，现在 13 个都有成功路径覆盖

新增 `ReadProjectSuccessPathTests`（2 项）：`copytree` 整包到临时目录，把
`scripts/mitsubishi_mcp_cli.py` 换成只回两份固定 JSON 的桩（`gx3-read --tool
listar_programas` → `0001 MAIN`，`leer_ld` → `R0 |--[X0]--(Y0)--`），XML 侧写一份
合成的三菱方言，`.gx3` 用 `_build_gx3()`。

**桩只造「输入」，不造「结论」**：它负责让 `call_tool()` 拿到本来会从真 server 拿到
的形状（`ok` + `text`），合并、标来源、算计数、输出 JSON 全是 `read_project` 自己的
代码在跑。所以这条测的是它，不是桩。

为什么打桩而不是 `skipUnless(本机有 MCP)`：`read_project.main()` 里 `mcp_side()` 一
失败就 `emit(4, "MCP 读取失败")` 直接返回——**MCP 不可用时根本没有「成功路径」**。
用 `skipUnless` 的话，没装 MCP 的机器上这条永远跳过，而「没测」不能算「通过」。

还配了一条 `test_stub_is_actually_used`：断言 stderr 里没有「MCP 读取失败」——桩没
生效时，上面那条会退化成「在测真 server」，换台机器就红。

变异验证：往 `read_project.main()` 开头塞一句 `print("读取中…")` → 报
`Expecting value: line 1 column 1 (char 0)`。

### 判据跟着收紧：未覆盖清单从「必须恰好是 read_project」改成「必须是空」

`test_only_read_project_is_uncovered` → `test_every_json_script_has_success_coverage`：
13 个脚本减去表里的和三个专用用例，**剩下的必须是空集**。少一个就红，要红就得改
名单——**改名单的时候人才会问一句「为什么」**。

### 同一个错误，第三次

`ld_to_instructions`（1.134.0）和 `read_project`（1.135.0）是同一句话的两次误判：
**「夹具造不出」**。两次都是照着上一版结论抄，两次都是真去试才发现只要几步。

教训不是「要试」，是更具体的一条：**「造不出」这种判断必须写出「造哪一部分、卡在
哪一步」**——写「要真 MCP 子进程 + GXW3Call 导出的 XML」时，只要问一句「那个 XML
是什么格式」，就会看到 `plcopen_xml.py` 的 docstring 里已经写着答案。

### 项数 1157 → 1159

`+2` `read_project` 成功路径（JSON 契约 + 桩生效）。

## [1.134.0] — 2026-11-29

### 「夹具造不出」这个判断，我下错了

1.131.0 的 CHANGELOG 里写着：

> 仍未覆盖的两个（如实记账）：
> * `ld_to_instructions.py`：`--project` 走 MCP，`--file` 要 ASCII 梯形图文本；

这一轮去补，发现**只要一个文本文件**：

```
R0 |--[X0]--(Y0)--
R1 |--[X1]--[Y1]--(Y2)--
[END]
```

`python scripts/ld_to_instructions.py --json --file ld.txt` 直接给完整 JSON，
退出码 0，两条梯级都逆向对了。**没有任何外部依赖。**

### 为什么试了才发现：格式的坑正好让「跑通」和「什么都没跑」长得一样

第一次按「`R0` 一行、梯级画在下一行」写夹具：

```
R0
|--[X0]--(Y0)--
```

输出是 `梯级 0/0 可逆向（0%）`，**退出码 0**。因为 `RUNG_RE = ^R(\d+)\s`
要求 `R<n>` 后面**行内**就跟空白，梯级画在下一行时它是「孤立行」，被静默丢掉。

**「0 条梯级、退出码 0」和「2 条梯级全逆向、退出码 0」在只看退出码时一模一样。**
我要是只跑一遍看它没报错，就会写下「已覆盖」——那比不覆盖更糟。

### 结果：13 个带 `--json` 的脚本，12 个有功能覆盖

`SuccessPathJsonTests._cases()` 从 9 条加到 10 条（新增 `ld_to_instructions --file`），
加上两个专用用例（`package_check` 的违规清单形状、`manual_index --list` 的
`skipUnless`），13 个里 **12 个**的成功路径有实跑覆盖。

**剩下一个 `read_project.py` 这次是真的**：`--project` 要真 `.gx3`，内部还要起
只读 MCP 子进程拿 ASCII 梯级，`--xml` 要 GXW3Call 导出的 XML——`evals/_support.py`
里的假 server 走的是**协议层**（握手/分页/错误码），不是这里要的 POU 指令表。
理由写进了 `SuccessPathJsonTests` 的 docstring，不是「忘了」。

### 顺带更正一句历史

1.131.0 那段「仍未覆盖的两个」是**照着上一版的结论抄的**，没有自己试。代价是
`ld_to_instructions` 的成功路径又空了两个版本。已在该版 CHANGELOG 下方标注更正
指向本节——**历史不改写，但要能看见它是错的**。

### 新增：未覆盖清单本身有判据了

补完 `ld_to_instructions` 才发现，`SuccessPathJsonTests` 原来只有一条
「用例数 ≥ 6」的门槛——**删掉一条照样过**，覆盖面缩水不会响。这正是
`ld_to_instructions` 能空两个版本的原因：表里 9 条，门槛早就满足了。

新增 `test_only_read_project_is_uncovered`：把 13 个带 `--json` 的脚本算出来，
减去表里的和两个专用用例（`package_check` / `manual_index`），**剩下的必须
恰好是 `{"read_project.py"}`**。多一个未覆盖就红，要红就得改这份名单——
**改名单的时候人才会问一句「为什么」**。

变异验证：把 `ld_to_instructions` 那条用例删掉 → 报
`未覆盖清单变了：['ld_to_instructions.py', 'read_project.py']`。

### 项数 1156 → 1157

`+1` 未覆盖清单判据。

## [1.133.0] — 2026-11-29

这一轮不加判据，给判据加**自检**。

### 「我手工跑过一次、绿的」不是验收

1.131.0 和 1.132.0 一共修了 17 处 JSON 契约缺陷，每处都在 CHANGELOG 里写了
「变异验证：删掉守卫 → 报 `xxx`」。但那些验证是**我在终端里敲的**：没有一条能
被别人复现，也没有一条会在下次改坏时自动报警。**不可复现的验收，和没做差不多。**

`tests/run_mutation.py` 解决不了这件事——它变异的是**梯形图指令**（证明审查判据
在真工程上有效），不是判据源码。

### 新增 `evals/run_judge_mutation.py`：6 项判据变异

| 变异 | 改哪里 | 该红的用例 |
|---|---|---|
| `print_help` 守卫被删 | `diag_timeline.py` 的 `if args.json:` | `PrintHelpIsJsonAwareTests` |
| 无 `--project` 退回裸 stderr | `review_program.py` | `JsonOnlyInvocationTests` |
| 参数校验退回裸 stderr | `manual_index.py` 的 `_fail` | `JsonUsageErrorTests` |
| 塞一处裸 stderr 出口 | `scan_projects.py` | `NoBareStderrExitTests` |
| 进度提示改回 stdout | `review_program._note` | `JsonWithSideEffectsTests` |
| 成功路径混一行人话 | `scan_projects.py` | `SuccessPathJsonTests` |

三条设计约束，每条都是被现实逼出来的：

* **每条配一条对照**：`test_id` 先在**未变异**的副本上跑绿，再在变异副本上跑红。
  否则一个「永远红」的判据（import 就崩）也会被当成「抓住了」。
* **在副本上改**：`copytree` 到临时目录，源码目录全程只读。在源码上变异，中途
  被 Ctrl-C 就留下一个改坏的包，而下一个跑回归的人会以为那是基线。
* **原文必须唯一命中**：命不中说明源码重构过，这条变异已经不在测它以为在测的
  东西——直接判错，不「跳过算过」。

### 对照那条不是形式主义，它两次抓到的是 harness 自己

第一次跑，对照就红了：

```
ModuleNotFoundError: No module named 'test_cli_protocol'
```

`cwd` 设成了包根，而测试模块在 `evals/` 下。改成 `cwd=<副本>/evals` 之后又红：

```
AttributeError: module 'test_cli_protocol' has no attribute
                'PrintHelpIsJsonAwareTests test_cli_protocol'
```

多个 `test_id` 被 `" ".join()` 拼成了一个参数。

**两次都是 harness 的 bug，两次都会被「只跑变异那一步」的做法记成「判据没咬住」。**
`--self-test` 再补一层：注入一条**不影响行为**的变异（加一行注释），必须被判成
「没咬住」——自检红了，说明失败分支是活的。

### 新增 `JudgeMutationCaseTests`（2 项）：毫秒级的静态钉

`CASES` 里的原文是从源码抄的字符串，源码一重构就命不中。命不中时脚本会判错，
**前提是有人去跑它**。所以回归里静态钉两件事：每条原文在目标文件里**唯一命中**、
每条 `test_id` **真能解析到用例**。

为什么不真跑：6 条 ×（复制整包 + 跑用例）要一分钟出头，回归套件不该塞这种重活。
真跑是发布清单第 10 条那一步。

变异验证（对判据自己）：把第一条原文的 `if not args.events:` 多打一个空格 →
报 `原文命中 0 次`。

### 扫了但没有缺陷（记账）

* **文档示例里的参数名**：全库 104 行 `python scripts/xxx.py …`，每个 `--flag`
  逐个对 `add_argument` 核过，**0 处漂移**（4 条 `--help`/`--version` 是
  `add_version_argument` 加的，不是 `add_argument`）；
* **退出码越界**：AST 扫 13 个 `--json` 脚本全部 `return`/`emit`，**没有 0–4
  之外的值**；
* **文档引用的文件**：`SKILL.md` + `references/*.md` + `scripts/README.md` 里
  所有 `references/…`、`scripts/…`、`tests/…`、`evals/…` 路径，**0 个不存在**；
* **`help` 里的「默认 X」**：扫出 16 处，逐处核过只有 1 处看起来不对
  （`--sim-devices` 写「默认 X0」、代码 `"X0,Y0,M0,D0"`）——**是正则被逗号截断**，
  原文写的是「默认 X0,Y0,M0,D0」，代码对。误报。

### 项数 1154 → 1156

`+2` 变异锚点与用例存在性。

## [1.132.0] — 2026-11-29

1.131.0 修 `diag_timeline` 时写下那句「同一个脚本的不同失败分支，测了一条不等于
测了这个脚本」。这一轮顺着这句话往下走，撞到的是它的加强版：**同一个包里有
正确的失败助手，不等于所有出口都走了它**——15 处没走。

### 15 处「退出码对、stdout 空」

| 文件 | 处数 | 形状 |
|---|---|---|
| `review_program.py` | 5 | 无 `--project`；`--all` 目录不存在 / 空目录 / `--report`·`--csv` 解析错 ×2 |
| `manual_index.py` | 10 | 七种查询的入参校验（`--latch`/`--page`/`--error`/`--range`/`--interrupt`/`--device-list`）+ 两处「没答案」 |

全部是 `print(…, file=sys.stderr)` 紧跟 `return 2`：`--json` 下 stdout **0 字节**，
调用方 `json.loads("")` 抛 `Expecting value: line 1 column 1`，和「程序崩了」
分不出来。

**两个文件都早就有正确的助手，而且 docstring 里就写着这个 bug**：

* `review_program._emit_failure()`：「单工程路径却在 `return 3` / `return 4`
  之前就退出了，`--json` 时 stdout 一片空白」——1.103.1 把 `return 3` / `return 4`
  全改了，**隔两行的 `return 2` 没改**；
* `manual_index._fail()`：「1.125.0 实测发现**四处**都只往 stderr 写人话」——
  四处改了，七种查询里的入参校验没改。

**「有个正确的函数」和「所有出口都走它」是两件事**，中间那段没人守，就会一直漏。

### 三层判据都绕开了这一层

| 判据 | 覆盖的 | 为什么漏 |
|---|---|---|
| `JsonFailureContractTests` | 给**错**参数 | 横向 CASES 为了让用例走到业务逻辑，**总是把必填参数填对** |
| `PrintHelpIsJsonAwareTests` | `print_help` 出口 | 这 15 处不打 help |
| `JsonOnlyInvocationTests`（本轮新增） | **一个参数都不给** | 这 15 处是「给了但不合法」 |

三层各守一段，合起来仍有一个洞：**`parse_args()` 之后、干活之前，脚本自己手写
的那段 `if`**。argparse 的 `JsonAwareParser` 管不到它，因为它不是 argparse 报的错。

### 新增 `JsonUsageErrorTests`（2 项）

11 条实跑：4 条 `review_program` + 7 条 `manual_index`（要手册库，没装则跳过）。
`review_program` 的第 5 处（无 `--project`）由 `JsonOnlyInvocationTests` 覆盖，
不在这里重复跑。
断言四件事：stdout 非空、单个可解析文档、**带 `error` 字段**、`exit_code` 与真实
退出码一致——最后两条是 `cli_fail.emit` 的四条约定里最容易只做一半的。

修前诊断：

```
[('review_program.py', ['--root', '…\\nope'], 2, 'stdout 0 字节'),
 ('review_program.py', ['--report', '…\\empty'], 2, 'stdout 0 字节'),
 ('manual_index.py', ['--latch', '乱写'], 2, 'stdout 0 字节'), … 共 11 条]
```

### 新增 `NoBareStderrExitTests`（2 项）：形状判据

功能用例只证明「我列的那 12 条好了」。要防「下次又写一处」，得守**形状**：
带 `--json` 的脚本里，不许出现「`print(…, file=sys.stderr)` 紧跟 `return 非零`」。

不判可达性——15 处里有一处（`_latch_whole` 的 `nothing`）在 `--json` 下确实走不到，
但它和另外 14 处长得一模一样。**要人逐处读控制流才能区分，那就等于没有判据**；
统一改成 `_fail()` / `_emit_failure()` 之后，形状本身就消失了。

**扫描器第一次报「0 处」，差点让我相信 `manual_index` 是干净的。** 原因：
`EXIT_OK, EXIT_THRESHOLD, EXIT_USAGE, EXIT_READ = 0, 1, 2, 3` 是**元组赋值**，
第一版只认 `ast.Assign` 的单名 `Constant`，解析不出退出码 → 所有出口都被当成
`return None` → 静默全绿。所以配套加了 `test_scanner_detects_the_shape`：拿一段
合成源码喂给扫描器，必须报出 `[("main", 4, 2)]`。**没有这条自检的「0 处」毫无
意义。**

### 修完的两侧行为

* `--json`：stdout 给 `{"error": …, "exit_code": …}`（`--all` 分支给
  `{"root": …, "projects": []}`，与批量成功路径同形）；
* 文本模式：人话照旧进 stderr，退出码照旧——`cli_fail.emit` 本来就是两个通道一起写。

### 顺带抓到：`--json` 叠写文件时，进度提示污染 stdout

改完上面 15 处，回头测「`--json` 和 `--report` 一起用」（CI 最常见的写法）
——`review_program` 三处：

```
已写出报告 …\r.md（2136 字符）
{
  "project": "三菱FB.gx3",
```

**比「stdout 空」更难发现**：退出码 0、文件真写出来了、`| tee out.json` 看着还
挺成功，只有下游 `json.loads` 报 `Extra data: line 2 column 1`。

三处分别是单工程 `--report`、单工程 `--csv`（每份 csv 一行）、`--all --report`
的批量收尾。`scan_library` / `scan_instructions` 的同类提示**早就写的
`file=sys.stderr`**——所以这不是新规矩，是三处没跟上。

新增 `_note(args, message)`：`--json` 时进 stderr，否则进 stdout（**文本模式的
输出位置一点没变**，避免为了修 JSON 通道去动已经在被 `| less` 读的东西）。
`_print_batch_tail()` 加 `stream=` 参数，调用处传 `sys.stderr if args.json`。

判据 `JsonWithSideEffectsTests`（2 项）：`--report` / `--csv` / `--all --report`
三种组合，stdout 必须是单个 JSON。修前诊断：

```
('--report', 0, '不是单个 JSON：Expecting value: line 1 column 1 (char 0)',
 '已写出报告 …\\r.md（318 字符）\n{\n')
```

### 一个用例把缺陷写成了预期

改完上面三处，`test_batch_json_and_report_coexist` 红了——它断言：

```python
self.assertIn("已写出", out)
data = json.loads(out[out.index("{"):])
```

**「先污染、再切片」**：切片让这个用例看起来一切正常，而真实调用方
`json.loads(stdout)` 报 `Extra data`。用例不但没抓到缺陷，还把缺陷**固化成了
验收标准**——后来的人改对了反而会红。

已改成断言 stdout 是**整段** JSON、进度提示在 stderr。**这是这一轮最值得记的
一条**：判据写错方向比没有判据更糟，因为它会挡住修复。

### 顺带记账：`TraceSignalTests` 里混着 10 个 review 用例

1.125.0 拆分时「按类整段搬」，而 `review_program` 的批量用例当初就写在 trace
类的中间。**不修**：移动 200 行没有行为收益，而 1.131.0 刚栽过「插类时吃掉下一行
类头」的坑。只加一条 `test_known_misplaced_review_tests_do_not_grow` 把它钉住，
**不让它变多**（`CliExitCodeTests` 里的 7 个是故意的，那一类就是跨脚本比退出码）。

### 项数 1145 → 1154

`+2` 「只给 `--json`」、`+2` 参数校验出口、`+2` 形状判据、`+2` 写文件不污染 stdout、
`+1` 类归属记账。

## [1.131.0] — 2026-11-29

这一轮两个缺陷，都出在「**判据的覆盖面**」上，而不是判据写错了：一个脚本的
**另一个失败分支**没人测，十一个脚本的**成功路径**没人测。

### `diag_timeline.py` 缺 `--events` 时把 help 打进了 stdout

`references/tools.md` 承诺「成功、失败、每个模式下 stdout 都必须是单个可
`json.loads` 的对象」。这条在 `--json` 模式下不是风格问题——调用方拿到的是
`usage: diag_timeline.py ...`，`json.loads` 抛的异常和「程序崩了」长得一模一样，
**分不出「参数错」还是「环境缺东西」**。

按惯例先让它红：把 `diag_timeline.py` 加进 `JsonFailureContractTests.CASES`
（只给 `--json`，不给 `--events`），诊断精确到一行：

```
- [('diag_timeline.py', 2, 'Expecting value: line 1 column 1 (char 0)')]
```

修法和 `manual_index.py`（1.125.0）/ `model_matrix.py`（1.127.0）一致——同一句
话第三个地方：

```python
if not args.events:
    if args.json:
        return cli_fail.emit(True, 2, "缺少 --events：需要事件表文件（CSV/TSV）",
                             {"window_ms": args.window, "unit": args.unit,
                              "skipped_event_rows": 0, "events": []})
    parser.print_help(sys.stderr)
    return 2
```

### 教训：同一个脚本的不同失败分支，测了一条不等于测了这个脚本

这是这一轮真正学到的东西，比上面那个 bug 重要。

横向失败判据里 `diag_timeline` **一直是有用例的**，用的是
`--events <不存在的文件>`——那条走 `InputError` 分支，而 `InputError` 分支
**本来就给 JSON**。于是这个脚本在表里是绿的，缺参数那条分支从来没被走过。

所以「按脚本列一张用例表」这个做法本身有漏洞：**表是按脚本索引的，缺陷是按
分支发生的**。一个脚本有几个失败出口，表里只有一个名字，那一条绿的只证明了
那一个出口。

这次没有把 13 个脚本 × 每条失败分支穷举（组合爆炸），而是加了静态判据
`PrintHelpIsJsonAwareTests`（2 项）：扫 `scripts/` 里每一处 `print_help(`，
**向上 15 行内必须出现 `args.json`**。三处修好的写法都是「`if args.json: return
emit(...)` 紧接着 `print_help()`」，15 行足够覆盖正常写法；误报时人能一眼看懂
为什么红。用静态判据而不是穷举功能用例，理由和 1.130.0 的 `JsonFlagIsNotDeadTests`
一样：**「没测」不能算「通过」，但静态判据能证明必要条件**。

变异验证：删掉 `diag_timeline.py` 里那段 `if args.json:` 保护 → 报

```
['diag_timeline.py:335 parser.print_help(sys.stderr)']
```

### 成功路径 JSON 只覆盖了 2 个脚本，现在 11 个

1.130.0 的结尾记着一条缺口：「成功路径 JSON 契约的功能级覆盖仍只有
`model_matrix` 三种模式 + `scan_library --check`；其余脚本靠静态必要条件兜着，
但『每个模式都真给 JSON』只有实跑能证明。」

探针先确认这 9 个脚本成功路径**确实**都真给 JSON（`check_mitsubishi_tools` /
`gx3_container` / `scan_projects` / `scan_library` / `scan_instructions` /
`review_program` / `trace_signal` / `model_matrix` / `diag_timeline`），再写成
`SuccessPathJsonTests`（4 项）。

**用临时夹具，不用真工程**：依赖 `D:/PLC/GXwrok` 的用例换台机器就得
`skipUnless` 掉，而「没测」不能算「通过」。`_build_gx3()` 造一个只含
`LD X0 / OUT Y0` 的最小工程，`--root` 指向空临时目录，`diag_timeline` 给一份
两行的事件 CSV——两边都是确定的，任何机器上跑同一件事。

**写这张表的时候，我自己数错了自己的表**。docstring 初稿写「13 个带 `--json`
的脚本里 **10 个**没有功能级覆盖」——实际是 11 个（13 − 2）。更要紧的是
「没进这张表的**四个**」下面列了 `read_project` / `ld_to_instructions` /
`package_check` / `manual_index`，而漏了 `diag_timeline`——**它既不在表里，
也没在「没进表」的名单里，就这么从两个清单之间漏过去了**。补进 `_cases()` 后
「四个」才对得上。

一个描述覆盖缺口的段落，自己把数数错了、还漏了一项——**这说明「清单」这种
东西天然会漂，写的时候必须当场对着源码数，不能凭印象列**。

变异验证：往 `diag_timeline.py` 的 `main()` 里塞一句 `print("时间线计算中…")`
→ 报

```
('diag_timeline.py', 0, '不是单个 JSON：Expecting value: line 1 column 1 (char 0)',
 ['时间线计算中…\n{\n  "window_ms": 500.0, ...'])
```

### 仍未覆盖的两个（如实记账）

> **1.134.0 更正**：下面第二条是错的。`ld_to_instructions.py --file` 只要一个
> 文本文件（`R0 |--[X0]--(Y0)--`），没有任何外部依赖，1.134.0 已补进
> `SuccessPathJsonTests`。**当时是照着上一版结论抄的，没有自己试。** 历史不改写，
> 留在这里让「抄结论」这件事看得见。

* `read_project.py`：成功路径要先有 GXW3Call 导出的 XML，夹具造不出那个产物；
* ~~`ld_to_instructions.py`：`--project` 走 MCP，`--file` 要 ASCII 梯形图文本；
  它的**失败**路径（`--file` 不存在）已有 JSON 覆盖。~~（**已更正**，见上）

这两条不是「忘了」，是**当前夹具能力不够**。记在这里，免得下一轮又当新发现。

### 项数 1139 → 1145

`+2` `print_help` 的 JSON 守卫，`+4` 成功路径 JSON 契约。

## [1.130.0] — 2026-11-29

这一轮是审计，不预设结论。扫了四类：命令数声明、测试跳过数、死代码、成功路径
JSON 覆盖。两类命中，两类干净——**干净的那两类也记下来，否则下一个人还得重扫**。

### 「七个命令」实际是 9 个

`scripts/README.md` 的目录表写「`mitsubishi_mcp_cli.py` 七个命令」，而
`parser.add_argument("command", choices=(...))` 里是 **9 个**：

```
doctor / gx3-tools / gx3-read / bridge-tools / gxworks2-tools /
multiplc-tools / agent-check / agent-smoke / all
```

`gx3-tools` 和 `all` 是后来加的，数字没跟着改。`--help` 的输出里也印着九个，
**所以这是个「跑一次就能发现」的错，只是没人跑**。

新增 `McpCommandCountTests`（2 项）：从 `choices` 现算，扫所有非历史文档里
「`` `mitsubishi_mcp_cli.py` `` N 个命令」的声明。变异验证：改回「7 个」→ 报
`scripts/README.md:14 写 7 个，实际 9 个`。

**为什么这条不塞进 C4**：C4 的模式是全库生效的，而「N 个命令」只对这一个脚本
成立——`manual_index.py` 的命令数按「查询动作」数是 13、按「示例行」数是 19，
口径本来就有歧义。塞进 C4 会把将来任何一句「某脚本有 N 个命令」误判成漂移，
**判红多了就没人看**。

### `manual_index.py` 的命令数在三个地方是三个数

| 位置 | 说法 |
|---|---|
| `scripts/README.md` 目录表 | 19 条命令 |
| `references/manual-library.md` 小节标题 | 十条命令 |
| 源码实际（去重后的查询动作） | 13 个 |

19 数的是**示例行数**（`--page` 三个变体、`--latch` 两个、`--interrupt` 两个、
`--list` 三个），不是命令数。同一个事实、三个数字、**单位还不一样**。

处理方式和退出码 `4` 那张表一致：**能数清就修正，数不清（单位歧义）就删掉数字**。

* `scripts/README.md`：「19 条命令」→「手册库查询」（删数字，下面第三节就是清单）
* `references/manual-library.md`：「## 二、十条命令」→「## 二、常用命令」，TOC 与锚点同步

### 判据只扫一个文件，等于范围外永远绿

`test_json_mode_does_not_change_control_flow` 防的是「把业务逻辑写进 `if not
args.json:` 里」——但**只读 `manual_index.py` 一个文件**。另外 12 个带 `--json`
的脚本照抄同一个坏模式，这条判据看不见。

**「判据只管一个文件」和「清单写死」是同一种毛病**：范围写死，范围外就永远绿。

已扩到全部 13 个脚本。扩之前先扫了一遍全库：13 个脚本、0 处命中——所以这不是
「顺手放宽到能过」，是「本来就该全绿的范围一直没被检查」。

变异验证：往 `scan_library.py` 里塞 `if not args.json: return 4` → 报
`scan_library.py:287 return 4`；**老版本会漏掉这一处**，因为它只读 `manual_index.py`。

### 新增：「`--json` 开关是死的」静态判据

「`--json` 被静默忽略」有两种形态，一个功能用例都测不出来：

1. **开关是死的**：`add_argument("--json")` 写了，但全文件没有一处读 `args.json`；
2. **只声明不输出**：读了 `args.json`，但没有 `json.dumps`，「JSON 模式」吐的还是人话。

两种都满足「不报错、不警告、退 0」。`JsonFlagIsNotDeadTests`（3 项）静态钉住：
13 个脚本都必须既有 `args.json` 又有 `json.dumps`。

**为什么是静态判据而不是功能用例**：功能用例要真实输入（工程、手册库），
13 个脚本 × 每个模式跑一遍成本高，而且在没装的机器上只能跳过——**「没测」不能
算「通过」**。静态判据证明的是必要条件：没有 `args.json` 的脚本**不可能**兑现契约。

变异验证：把 `scan_projects.py` 的 `args.json` 改成 `args.jsn` → 报
`['scan_projects.py']`。

### 两处扫了但没有缺陷（记账，免得下次重扫）

* **死代码**：AST 扫 `scripts/` + `evals/` + `tests/` 全部模块级函数，全库文本引用
  次数 ≤1 的：**0 个**。上一轮删掉的 `STACK_MNEMONICS` / `EXIT_CHANGED` /
  `ABS_WHITELIST` 之后，这一类目前是干净的。
* **测试跳过数**：本机跑 1139 项，**0 skipped**（手册库和 23 个工程都在）。
  换到没装手册库的机器上，手册相关用例会 `skipUnless` 掉——那时「全绿」不等于
  「全测」，这一点 `references/tools.md` 已写明，此处只记账。

### 项数 1134 → 1139

`+2` 命令数判据，`+3` 开关死活判据。

## [1.129.0] — 2026-11-29

### 退出码 `4` 那张表，漏了三个脚本

`scripts/README.md` 的退出码总则里有一张「`4` 表示什么」的表，标题写着
「`4` 的**五个**不同含义（1.125.0 实测）」。

用 AST 扫源码里所有真能退 `4` 的地方，**九处**：

| 脚本 | 形式 | 在表里？ |
|---|---|---|
| `scan_library --check` | `cli_fail.emit(…, 4, …)` | ✅ |
| `review_program` | `return 4` | ✅ |
| `ld_to_instructions` | `return 0 if all_ok else 4` | ✅ |
| `gxw3_open_probe32` | `return 4` | ✅ |
| `open_interface_probe.ps1` | `exit 4` | ✅ |
| `tests/record_golden_multi.py` | `return 4` ×2 | ✅ |
| `cross_validate_channels` | `return 0 if agreed == len(rows) else 4` | ❌ |
| `gxw3_export_all32` | `return 4` | ❌ |
| `read_project` | `cli_fail.emit(…, 4, …)` ×2 | ❌ |

漏的三个都不是边角：`gxw3_export_all32` 自己的 docstring 就写着「`4` 非 32 位宿主」，
而表里只有 `gxw3_open_probe32`——**同一件事的两个脚本，只写了一个**。

**这张表的用处恰恰是「写 CI 时按脚本解释 `4`」**。漏一个脚本，读者就会以为它没有
`4` 这个退出码，把 `4` 当 0 放行——而 `4` 是「没失败，但结果不可信」，恰恰是最不该
放行的那一类。

已补全七行，并**把「五个」从标题里删掉**：数量会变，1.129.0 改「五个」→「七个」，
下一个人加脚本还得再改一次。**会漂的数字不如不写**——表本身就是清单，判据负责让它全。

### 判据：AST 扫，不用 grep

`ExitFourCoverageTests`（3 项）两个方向都管：漏一个脚本红；表里点名了某个脚本但它
根本退不出 `4` 也红。

**为什么必须用 AST**：`grep 'return 4'` 有三类假阳性，全都实测过——

* `gx3_container.py` 注释里那句「不要用 `finally: return 4`」；
* `review_program.py` docstring 里的「`return 3` / `return 4`」；
* `manual_index.py` 里 `match.group(4)` 这种无关算术。

AST 只看真语句，一条都不误报。覆盖的形态：`return 4`、`return 0 if … else 4`
（`ast.IfExp` 的 `orelse`）、`cli_fail.emit(…, 4, …)`、`sys.exit(4)`、PowerShell 的
`exit 4`。

**变异验证**：删掉表里 `cross_validate_channels` 那行 → 报
`['cross_validate_channels（第 725 行）']`；往表里塞一行 `scan_projects`（源码退不出 4）
→ 报 `['scan_projects']`。

### 顺手记下一处语义矛盾，不偷偷改

`read_project` 用 `4` 表示「MCP 侧或 XML 侧读不出来」，而总则把「文件在、但读不出来」
归给 `3`。同一个脚本内部也并存：`3` = 找不到 XML，`4` = 找到了读不出来。

**这不是笔误，是不同时间加的两条路径。** 改它会让已经写了 `if rc == 4` 的调用方
静默改行为——那比文档里多一句解释坏得多。所以在表下面写清楚：写 CI 时对
`read_project` 的 `4` 按「结果不可信」处理，不要按「环境缺东西」处理。

### 项数 1131 → 1134

## [1.128.0] — 2026-11-29

### 「17 个 CLI」「13 个带 `--json`」只在一处有判据

1.127.0 把「N 项」类数字收进了 C4，但漏了另一类写法：**「N 个」**。

`SKILL.md` 铁律区写「17 个 CLI 都挂 `--version`；13 个带 `--json` 的脚本…」，
`references/tools.md`、`references/pitfalls.md`、`scripts/README.md` 各写了一遍。
**只有 `scripts/README.md` 那一处**有测试守着
（`test_readme_states_the_right_number_of_clis`）。加一个 CLI，README 会红，
另外三处继续错下去。

现在两条都进 C4：`(\d+)\s*个\s*CLI` 与 `(\d+)\s*个带\s*\`?--json`，`derived`
从 `scripts/*.py` 现算。

**变异验证**：往 `scripts/` 放一个真的 CLI（挂了 `--version`、有 `__main__`、
带 `--json`），**四个文件五处同时红**：

```
[C4] SKILL.md: CLI 个数与源码不符：文档写 17，源码实际 18
[C4] SKILL.md: 带 --json 的脚本个数与源码不符：文档写 13，源码实际 14
[C4] references/pitfalls.md: 带 --json 的脚本个数… 13 → 14
[C4] references/tools.md: 带 --json 的脚本个数… 13 → 14
[C4] scripts/README.md: CLI 个数与源码不符：文档写 17，源码实际 18
```

删掉假脚本后复绿。

### 两个「数数」函数，各自踩过一个坑

判据要准，先得把「数什么」定死。两个函数都在写的时候实测数错过：

| 函数 | 错法 | 后果 |
|---|---|---|
| `_case_lists_len` | 只认行首 `("Rxx"` | `tests/run_mutation.py` 条目末尾的「允许同时出现」字段 `("R04",)` 形状一样，**23 数成 25** |
| `_is_cli` | 只认 `ArgumentParser(` | `cli_fail.py` 的 `class JsonAwareParser(argparse.ArgumentParser)` 命中，**17 数成 18** |

`_is_cli` 的准确口径是「挂了 `add_version_argument(` **且** 有 `__main__`」：
`version_info.py` 提供这个函数、`cli_fail.py` 提供 `JsonAwareParser`，两者都没有
`__main__`，天然被排除。

### 夹具没复现缺陷形状，等于没测

新增 `ClaimDerivationTests`（6 项）单测这两个函数——**端到端测不出来**：多算一两个
的数字，在真实包上恰好等于文档写的数字时，端到端就是绿的。

第一版 `test_case_lists_len_ignores_allow_tuples` 的合成夹具把 allow 元组写在
**行尾**（`c), ("R04",))`），而真实文件里它**独占一行**（第 179 行）。正则要求行首
是 `(`，行尾的匹配不上——**变异验证当场没咬住**（改成不要求描述的正则，测试仍绿）。

把夹具改成 allow 元组独占一行后，变异立刻报 `3 != 2`。

这条和 `tests/run_mutation.py` docstring 里那句「合成夹具是照着判据写的，用同一份
理解验证同一份理解」是同一件事的第二种形态：**夹具形状不对，测的就是别的东西。**

### 项数 1125 → 1131

`+6` 推导单元判据。`CLAIM_LABELS` 顺带理顺了报错文案——原来拼出来是
「带 --json 的脚本 项数与源码不符」，双空格还读不通。

## [1.127.0] — 2026-11-29

### 「27 项变异测试」是个没人看守的数字

`SKILL.md` 铁律 10 写着「先跑 1116 项回归 + 17 项 golden + 27 项变异测试 + 十一项
自检」。C4 校验前两个（回归、golden），**后两个从来没人管**。

这不是理论风险。`references/evidence-2026-11-27.md` 记过一模一样的事故：`SKILL.md`
写「`FIXES` 覆盖 24 个码」、源码实际 25 个，**两份文档对不上而十项自检全绿**，
因为 C4 只校验「回归/golden 项数」。当时的结论是「写进文档的数字要么有检查守着、
要么别写具体值」——那句话一直没落地。

**现在落地了**：`CLAIM_PATTERNS` 加「变异」，`derived` 从
`tests/run_mutation.py` 现算。

算的时候踩了两个坑，都写进注释了：

1. **用例表有两处**。`CASES`（注入型，23 条）+ `REAL_CASES`（真实缺陷型，4 条）
   = 27。只数一处就差 4。
2. **不能数 `("Rxx"` 就算一条**。条目末尾有个「允许同时出现」字段
   `("R04",)`，形状和条目开头一样——实测 23 条被数成 25 条（多出的正是 R04/R12
   那两个 allow 字段）。改成必须「代码后面跟一个字符串描述」
   `^[ \t]*\("R\d+",\s*"` 才对。

判据上线第一件事就抓到真漂移：`scripts/README.md` 第 186 行写着「22 项靠变异」。
那句不是用例条数，是「22 条**判据**的覆盖途径是变异」——**另一种语义**。所以
「变异」这条模式**不留间隔**（不像「回归」「golden」给了 24 字）：留了就会把
「22 项靠变异」读成「22 项变异用例」，报一个不存在的漂移。

变异验证两方向：文档改成 28 → 红；源码 `CASES` 加一条 → 红（`SKILL.md` 与
`scripts/README.md` 同时报）。

### 「十一项自检」也一样，而且它出现在八处

`package_check.py` 的 docstring、PASS 消息、`SKILL.md`（两处）、
`references/tools.md`、`references/ai-agent-governance.md`、`scripts/README.md`
（两处）——**加第 12 项门禁时，这八处没有一处会红**。

新增 `GateCountClaimTests`（3 项）：

* 门禁数**从源码现算**：数 `package_check.py` 里能发出的 `"id": "C数字"`，
  排除 `C0`（它是「没查成」，不是一项检查）；
* 用**扫描**而不是列位置清单——凡是「N 项」旁边出现「自检 / 门禁 /
  package_check」的地方，N 都必须等于推导值。列清单就是又一份会漂的清单
  （这个包因写死清单栽过三次）；
* 单独钉一次 PASS 消息：那是**用户唯一会读到的那句话**，文档错是内部问题，
  这句错是当众报错。

写这条判据时踩了两次自己：

1. `references/tools.md` 写「十一项合规自检。**前**九项查格式（…）」——「前九项」
   是子集描述，被当成总数报红。加了「前/后」排除。
2. 前窗口取 16 字符时漏掉 `SKILL.md` 的表格写法
   （`| 发布前合规自检 | \`scripts/package_check.py\`（十一项） |`）——从「十一」
   往前数到 `package_check` 有 19 个字符。放宽到 40 后覆盖 8 处，无假阳性。

另加 `test_scan_actually_sees_the_claims`：**先证明扫描能看到东西**。扫不到就
「全绿」，那是最坏的一种绿。

变异验证：往 `package_check.py` 塞一个 `C12` → 八处全部点名。

### 评测集 7 条负例里，零个竞品

1.126.0 补了 6 条正例，负例还是原来 7 条：Excel、C 盘清理、TIA Portal、S7-200、
Python requests、PLC 培训班、三菱空调。

**它们离得太远**。Excel 那条连一个 description 关键词都不命中，测不出任何东西。
真正的风险是**同品类竞品**——欧姆龙 NJ、基恩士 KV、汇川 H5U 的提问里，用的词和
本 skill 的 description 高度重叠（工程、系列、上位机、定位、模拟量）。

拿 14 条竞品/泛问去打当前 description，**5 条被判成「相关」**：

| 提问 | 分 | 命中 | 判定 |
|---|---:|---|---|
| 欧姆龙 NJ 系列怎么建工程 | 2 | 工程、系列 | **误判** |
| 基恩士 KV-8000 怎么连上位机 | 2 | 上位、位机 | **误判** |
| 三菱伺服 MR-J4 和台达伺服有什么区别 | 4 | j4、mr、三菱、伺服 | 正确（问的是三菱） |
| 三菱电梯维保怎么做 | 2 | 三菱、菱电 | **误判** |
| 梯形图是什么 | 2 | 梯形、形图 | **误判**（泛问） |

七个品牌里两个中招，而**评测集里一条这样的用例都没有**——所以 30/30、36/36
一路绿。**缺了用例的盲区永远显示「全过」**，这是评测集能骗人的第二种方式
（第一种是 1.126.0 记的「零分母」）。

### 品牌冲突规则：可精确实现，不是调阈值

> 出现竞品品牌标记、且**没有**三菱标记 → 直接判不相关。

这条不靠调参：它描述的是「问的不是三菱」，与关键词分数无关。阈值调不动它，
加新正例也不会让它失效。

两个条件必须同时成立。只出现竞品词不算冲突——「`multi-plc-agent` 能不能统一
驱动三菱和西门子」里有「西门子」，但问的是三菱侧的聚合器，必须仍是正例。

`COMPETITOR_BRANDS`（8 个品牌 → 标记）是**唯一数据源**，测试直接读它：
往规则里加品牌而不加负例，`test_every_competitor_brand_has_a_negative_case` 立刻红。

补 7 条竞品负例（西门子已有两条），评测集 36 → **43 条（29 正 / 14 负）**，
43/43 通过，其中 9 条按品牌冲突判不相关。

变异验证：把 `brand_conflict` 改成恒 `False` → 欧姆龙、基恩士两条立刻 `FAIL`。
**规则是承重的，不是装饰。**

### 粗筛测不了的三类，钉住而不是藏着

剩下三条误判改不掉，因为它们不是关键词问题：

1. **泛问**：「梯形图是什么」得 2 分。语义上它该由本 skill 回答，但它不是「触发」
   问题，是「泛问题该不该接」问题——粗筛没有这个维度。
2. **同名不同物**：「三菱电梯」的双字切分正好落在 description 的「三菱」上。
3. **主体在竞品、比的是三菱**：「三菱伺服 MR-J4 和台达伺服有什么区别」得 4 分，
   这条**应该**触发。

`KnownCoarseLimitTests`（3 项）把它们钉住：**现在就是会误判**。谁改进了判据，
这三条会红，逼着回头同步 `run_evals.py` docstring 里的说明。不钉的话，改进之后
说明变成谎话，而没有任何东西会发现。

这和 `test_url_is_not_an_absolute_path`、`test_absolute_path_in_markdown_is_not_c3`
是同一个手法：**故意钉一个「不报」，让取舍留下痕迹**。

### 项数 1116 → 1125，`evals/_support.py` 多导出一个模块

`+3` 门禁项数判据，`+6` 竞品负例与已知局限。`evals/_support.py` 里加了
`run_evals` 的加载——**不能另抄一份品牌表**，抄了就会两边漂，而这两个测试的
全部价值就在于「判据和实现是同一份事实」。

## [1.126.0] — 2026-11-29

### 评测集 30/30 全过——因为分母是评测集，不是 description

`python evals/run_evals.py` 一直报 **30/30 通过**。但 `SKILL.md` 的 description 用「、」
列了十二个主题，其中 **MELSEC / FX5UC / iQ-F / iQ-R / Q 系列 / 上位机 六个在 30 条
用例里一条都没有**。

**这正是「30/30 通过」最容易骗人的地方**：分母是评测集，不是 description。description
承诺覆盖 iQ-R，可没有一条用例问 iQ-R，于是「iQ-R 触发不了」这种缺陷永远不会出现在
结果里——它是**零分母**，不是零失败。

补 6 条正例，30 → **36 条（29 正 / 7 负）**，36/36 通过：

| 新增正例 | 覆盖的主题 |
|---|---|
| `MELSEC iQ-R 的 R04CPU 在 GX Works3 里怎么新建工程` | MELSEC、iQ-R |
| `iQ-R 的 CC-Link 模块怎么配` | iQ-R |
| `FX5UC 的定位指令怎么用` | FX5UC |
| `iQ-F 系列和 FX3U 的指令有什么区别` | iQ-F |
| `Q 系列程序怎么移植到 iQ-R` | Q 系列 |
| `MELSEC 上位机读值走什么协议` | MELSEC、上位机 |

### 判据从 description 里读主题，不在测试里再列一份

新增 `TriggerCoverageTests`（1 项）：正则 `凡是(.+?)，优先加载` 从 description 里解出
枚举段，**每个主题都要在 `evals/triggers.json` 的正例里出现**（整串，或按空格/斜杠
切开的每一段；长度 ≥2 才认——单字 `Q` 会命中任何含 q 的句子）。

在测试里再列一份主题清单就是又一份会漂的清单，这个包已经因此栽过三次。现在
**谁往 description 里加主题，就得同时加一条正例**，否则这条红。

**变异验证**：把两条 iQ-R 正例改成负例 → 判据报
`['iQ-R'] : description 声称覆盖、但评测集里没有正例的主题`，改回复绿。

### 事故：我插一个新类，吃掉了下一个类的类头

往 `evals/test_package_check.py` 里插 `TriggerCoverageTests` 时，替换的文本多带了
一个换行，**把紧跟其后的 `class PortFactTests(unittest.TestCase):` 那一行吃掉了**。
后果是 `PortFactTests` 的三个方法（端口铁律必须同时给 5007 与 5562、端口页四个数、
坑 014 不许把 5007 写成通用事实）并进了 `TriggerCoverageTests`，而它原来的类 docstring
变成类体里一句**裸字符串**。

Python 完全不管这件事，而且当时**所有判据都是绿的**：

| 判据 | 结果 | 为什么没抓住 |
|---|---|---|
| 语法 / `py_compile` | 过 | 语法本来就合法 |
| `test_no_class_name_is_defined_twice` | 过 | 没有重名，`PortFactTests` 是**消失**不是重复 |
| `test_source_count_equals_loaded_count` | 过 | **项数一个不少**，3 个方法还在，只是换了宿主 |
| 十一项门禁 | 全绿 | 门禁不看类边界 |

抓它的是 `grep -n "^class "` —— **人眼**。而且它能「跑通」纯属巧合：那三个方法用了
`self._read()` 和 `self.ROOT`，恰好 `TriggerCoverageTests` 两个都有。**要是属性名不
撞车，这里会抛 `AttributeError`，反而早就发现了——最坏的情况是「刚好都能跑」。**

已把类头补回，`PortFactTests` 恢复为独立类（3 项）。

### 新判据：类/函数体中间不许有孤立字符串

被吞掉的类头在 AST 里的**唯一痕迹**，就是「类体中间冒出一句没人用的字符串」。所以
`SplitSuiteTests` 加第 4 项 `test_no_orphan_docstring_in_class_or_function_body`：

* 遍历 `evals/test_*.py` 里所有 `ClassDef` / `FunctionDef` / `AsyncFunctionDef`；
* 只查 `body[1:]` —— 第一条是 docstring 就合法，**这条不会误报**（Python 里没人会
  在方法之间随手写一句裸字符串）；
* 报错时直接给 `文件名:行号 类名`。

**变异验证**：把 `class PortFactTests(unittest.TestCase):` 那行再删一次 → 判据报
`test_package_check.py:1279 TriggerCoverageTests 里有一句孤立字符串`，还原后复绿。

### 记账：项数 1114 → 1116，四处文档同步

`+1` 是 `TriggerCoverageTests`，`+1` 是上面那条孤立字符串判据。`SKILL.md`、
`references/tools.md`、`references/gx3-and-tools.md`（两处）、`scripts/README.md`
已同步；`test_every_split_module_can_run_on_its_own` 的 docstring 里那句「由总入口的
1099 项覆盖」是拆分当时写下的**过期数字**，一并改成 1116。

## [1.125.0] — 2026-11-29

### 14,158 行的单文件拆成六块：改一处不再先 `grep`

`evals/test_mitsubishi_mcp_cli.py` 一直是个单文件：**14,158 行 / 727 KB / 45 个类 /
1097 个用例**。它是全包最大的文件，也是唯一「读不完」的文件——想知道「门禁 C4 怎么
测的」得先 `grep` 出 `PackageCheckTests` 的行号，再往前找类边界。这不是用户能看见的
缺陷，但每次改判据都要多花几分钟定位。

按主题拆成六个模块，**按类整段搬，代码一行没改**：

| 模块 | 行数 | 用例 | 管什么 |
|---|---:|---:|---|
| `test_cli_protocol.py` | 1,067 | 84 | 握手、错误码、超时、JSON 契约、版本出口 |
| `test_package_check.py` | 1,130 | 72 | 发布自检 C1–C11 与提示级行为 |
| `test_open_interface.py` | 803 | 72 | `GXW3Call.dll` 探针与批量导出 |
| `test_parsers.py` | 1,801 | 125 | `.gx3` 容器、XML、指令表、POU 对齐 |
| `test_review.py` | 4,570 | 436 | 静态审查、信号追踪、时间线、机型矩阵 |
| `test_manual_index.py` | 4,794 | 310 | 官方手册库查询 |
| `test_mitsubishi_mcp_cli.py` | 44 | — | **总入口**，只导入上面六块 |
| `_support.py` | 201 | — | `SCRIPT` / `cli` / `manual_index` / `fake_server_args()` / `_build_gx3()` / `_ManualLibraryMixin` |

**总入口保留原名、原行为**：`python evals/test_mitsubishi_mcp_cli.py` 与
`python -m unittest evals.test_mitsubishi_mcp_cli` 都不用改，跑它等于跑全部。要只跑
一块就直接跑那个分模块（`python evals/test_package_check.py -k SplitSuite` 这种也行）。

### 拆分的风险不是报错，是「少了一个没人发现」

报错很容易发现。真正的风险是**某个类被漏掉**：用例数从 1097 变成 1090，C4 一报「文档
写 1097、源码只有 1090」，人就顺手把文档改成 1090——**一路全绿，少掉的 7 个用例再也没
人跑**。

所以新增 `SplitSuiteTests`（2 项），用两种口径互校：

1. **源码口径**：`evals/test_*.py` 里 `def test_` 的个数合计（用门禁自己的
   `TEST_DEF_PATTERN`，不另抄一份正则——抄了就会两边漂）；
2. **运行口径**：从总入口实际 `loadTestsFromModule` 到的用例数。

两者必须相等；另加一条「六个分模块必须都被总入口导入」。**不拿「拆前的 1097」当基准**
——那会把「拆的时候正好删掉一个坏用例」也判成错，基准必须能从当前源码重新算出来。
C4 的文档项数校验用的是同一个源码口径，所以「用例丢了 + 文档数字跟着改小」这条静默
路径也一并堵住了。

### 第三条：文档说「可单跑单模块」，得有判据守着

拆完我在 `references/tools.md` 和 `scripts/README.md` 里写了「想只跑一块就直接跑那个
分模块」。这句话当时是真的（六个模块都实测跑过），但**它没有任何东西守着**。

危险在于失败方式：模块被删掉 `if __name__ == "__main__": unittest.main()` 之后，
`python evals/test_review.py` **什么都不做、退出码 0、一行输出都没有**。不是报错，是
**静默假绿**——人看到终端没红就以为这块过了。这跟这个包反复踩的「坏了不报错」是同一类。

所以 `SplitSuiteTests` 加了第三项：每个 `evals/test_*.py` 都必须有那两行。只做静态检查，
不真跑六遍（要两分多钟），而各模块能否真跑通已经由总入口的 1100 项覆盖——跑的是同一批
用例。**变异验证过**：临时删掉 `test_open_interface.py` 的 `__main__`，判据立刻报
`AssertionError`；还原后复绿。

### 拆到一半撞上的：7 个 `NameError`

拆完第一次跑，7 个 error 全是 `NameError: name 'TraceSignalTests' is not defined`。
原因：`CliExitCodeTests` 借了 `TraceSignalTests` 的 `mil()` 当夹具，而我把两个类分进了
不同模块。**修法不是补一个 `import`，是把整个 `TraceSignalTests`（151 行）按 AST 搬进
`test_review.py`**——它本来就该在那儿，`CliExitCodeTests` 只是顺手用了一下。

这条记下来的理由：跨类借用夹具在单文件里完全无害，一拆就变成跨模块依赖；而且它不在
「按主题分」的任何一类里，只能靠跑一遍才暴露。

### 更正：拆的时候我把三个数字写错了

拆完我在新模块的 docstring 里写了「原文件 14,157 行、48 个类、738 KB」。这三个数都是
**估的**，实测是 **14,158 行 / 45 个类 / 727 KB**（`unzip -p v1.124.0.zip ... | wc -l`
和 `grep -c "^class "`）。已改。同一个 docstring 里还写着「拆前存了 1097 个用例 ID，
拆后逐条比对」——那个快照文件（`_ids_before.json`）已经删了，因为新判据不依赖它。
**描述一种已经不存在的校验方法，比不描述更坏**，所以整段重写成了现在这套双口径。

### 删 `ABS_WHITELIST` 时才发现：C3 和 C5 一项测试都没有

`ABS_WHITELIST` 是个空转的白名单（C3 只扫 `.py`/`.json`，它列的全是 `.md`），注释里
写着「以后若把 C3 扩到文档，这些是明确允许写盘符的页」。真要删的时候我去量了一遍：

| 问 | 答 |
|---|---|
| 全包 `.md` 里有几处盘符？ | **3 处** |
| 其中几处是真缺陷？ | **0 处**（`open-interface.md` 那处是三菱官方安装路径 `C:\Program Files (x86)\MELSOFT\...`；另两处在台账，不改写历史） |
| 白名单那 8 个文件里有盘符吗？ | **一个都没有** |

所以它不只是空转，**内容还是错的**：真要有盘符的 3 个文件全不在名单上。已删，并在原处
写清「C3 只管代码、不管文档」这个决定和上面的实测——**留一份永远走不到、内容还错的
名单，比没有名单更坏，它看着像护栏。**

顺着这个问题往下查，才发现更该记的一条：**十一项门禁里 C3 和 C5 一项测试都没有。**
`grep '"C3"' evals/*.py` 零命中，`"C5"` 也是零。也就是说「C3 会不会响」这件事从来没被
验过——`ABS_WHITELIST` 能空转这么久，正是因为没人试过它旁边的判据。

补 4 项：

| 测试 | 钉什么 |
|---|---|
| `test_hardcoded_absolute_path_reports_c3` | `.py` 里写死盘符 → 必须报 C3 |
| `test_absolute_path_in_markdown_is_not_c3` | `.md` 里出现盘符 → **不报**，且把「为什么」写进 docstring |
| `test_missing_frontmatter_reports_c5` | `SKILL.md` 无 frontmatter → C5 |
| `test_frontmatter_missing_key_reports_c5` | 缺 `description:` 这类单键 → C5 |

第二条是**故意钉一个「不报」**：谁想再把 C3 扩到文档，得先看见这条测试并推翻它，而不是
顺手加个白名单了事——上一份白名单就是这么来的。

### C3 只认反斜杠路径——这个取舍一直没写下来

`ABS_PATTERN` 是 `[A-Za-z]:\\{1,2}`，只匹配 `D:\PLC\x`，**不匹配 `D:/PLC/x`**。全包
`.py`/`.json` 里有 40 多行正斜杠路径，C3 一个都不报。

不是漏写，是**故意的**——但注释里从没说过为什么。实测把范围扩到正斜杠会一次点亮 40+
行，其中绝大多数根本不该报：

| 类别 | 例子 | 该报吗 |
|---|---|---|
| URL | `https://sg.mitsubishielectric.com/…`（`s:` + `//` 正好匹配） | **不该** |
| 官方安装位置 | `C:/ProgramData/MELSOFT/e-Manual Viewer/…` | 不该 |
| 测试假路径 | `C:/fake/a.gx3`、`C:/__no_such_path__` | 不该（本来就该是假的） |
| CLI 默认资料库 | `DEFAULT_ROOT = "D:/PLC/GXwrok"`（可 `--root` / `MITSUBISHI_ROOT` 覆盖） | 不该 |

**判红多了就没人看，真缺陷跟着被忽略——那比漏检更坏。** 所以 C3 的准确说法是「代码里
不许出现**反斜杠写法**的机器路径」，是个精确的代理判据，不是完整判据。

补两件事：

1. 把这段取舍写进 `ABS_PATTERN` 的注释（含上面这张表），说明「为什么只认反斜杠」和
   「扩范围的代价」；
2. 加 `test_url_is_not_an_absolute_path` 钉住这个取舍——**故意钉一个「不报」**。变异
   验证过：把 `ABS_PATTERN` 改成 `[A-Za-z]:[\\/]{1,2}`，这条测试立刻
   `AssertionError: 'C3' unexpectedly found in {'C3'}`；改回去复绿。

顺带修掉一处真的机器绑定：`tests/record_golden_multi.py` 的 `LIBRARY` 原来是写死的
`Path("D:/PLC/GXwrok")`，换台机器就录不了基准。改成
`Path(os.environ.get("MITSUBISHI_ROOT") or "D:/PLC/GXwrok")`——`scripts/` 下五个脚本
都是这个约定，录制脚本没理由特殊。改完 `--check` 仍报「与现有基准一致」。

**又一次被自己的判据抓住**：写注释时我用了 `D:\PLC\x` 举例，`package_check` 立刻报
C3 命中 `scripts/package_check.py`。改成 `<盘符>:\PLC\x`。**判据扫的是文本，注释也算
文本——给注释开白名单是白名单长出来的地方。**

### 顺手复核：测试的机器可移植性

`evals/` 里 100+ 个用例依赖真手册库（e-Manual），全用 `@unittest.skipUnless(MANUAL_ROOT
is not None, …)` 逐个守着。用 AST 扫了一遍：**真正读 `self.root` / `self._catalogs()`
却没加跳过保护的，0 个**。另有 32 个用例也带 `_ManualLibraryMixin`，但它们只调
`self.mi` 的纯解析函数（`_span_of` / `_split_latch_code` 这类），不碰数据库——不跳是
对的，跳了反而少测。**这一项没查出缺陷，但「查过了、结论是没有」也要记。**

### `manual_index.py` 的 `--json` 失败契约四处都不成立

`references/tools.md` 写着「失败路径也给结构：读不到 / 参数错 / 结果不完整时 stdout
仍是带 `error` 与 `exit_code` 的 JSON，人话只进 stderr」。实测 `manual_index.py`
**四处都没做到**，其中一处比空输出更坏：

| 场景 | 改前 | 改后 |
|---|---|---|
| `--json` 但没给查询动作 | **usage 打到 stdout**，`json.loads` 直接抛 | `{"error": ..., "exit_code": 2}` |
| `--json` + 未知开关 | stdout 空 | 同上 |
| `--json --search`（缺值） | stdout 空 | 同上 |
| `--json --manual NOSUCH --list` | stdout 空 | 同上 |

**空 stdout 是最坏的一种失败**：`json.loads("")` 抛的异常和「程序崩了」一模一样，
调用方分不出「参数写错」还是「库没装」。usage 打到 stdout 更糟——它是一段**能读到
的非 JSON 文本**，比空白更像「正常输出」。

改法三件事：

1. `_fail(as_json, message, code)` **转调 `cli_fail.emit`**，不自己实现——那个模块
   就是为「同一件事写两遍会漂、写零遍会漏」建的，它规定了四条（stdout 单个对象 /
   带 `error` 与 `exit_code` / **人话同时写 stderr** / 字段与成功路径同名）。
   参数是布尔而不是 `args`：argparse 还没跑完时根本没有 `args`。
2. `_JsonAwareParser(ArgumentParser)` 重写 `error()`：`--json` 在 argv 里就走 JSON。
   `json_mode` 由 `main()` 在 `parse_args` 之前设好——**读传进来的 argv，不读
   `sys.argv`**，因为测试直接调 `main([...])`。
3. `main()` 接住 `parse_args` 的 `SystemExit` 并返回码，**永远返回整数**。否则调用方
   得同时处理「返回值」和「异常」两种失败。

`JsonFailureContractTests`（6 项）钉住这四条，**不挂 `skipUnless`**（前三条在 argparse
层就退出，不需要手册库）。变异验证：把 `_fail` 的 JSON 分支改成 `pass`，立刻 4 个
`JSONDecodeError`。

### 横向契约漏了 `manual_index.py`——顺便补上

`test_failure_paths_actually_emit_structure` 横向跑十个脚本的失败路径，**清单里一直没有
`manual_index.py`**，所以它的失败路径坏了很久没人发现。已加 `("manual_index.py", [])`
——`--json` 但没给动作，正好是「usage 打 stdout」那一格。

### 又一次被自己的判据抓住，这次抓的是「类名撞了」

写上面那 6 项时，我把新类也命名为 `JsonFailureContractTests`——`test_cli_protocol.py`
里已经有一个同名类（22 个用例）。总入口用 `from X import *` 装模块，**后导入的同名类
把前一个整个覆盖**，那 22 个用例一个都不跑：不报错、不警告、退出码 0。

`SplitSuiteTests` 的「源码 1111 / 加载 1089」当场抓住，**一行代码没上线**。修了两处：

1. 改名成 `ManualJsonFailureTests`；
2. 加 `test_no_class_name_is_defined_twice` ——项数判据只说得出「少了 22 个」，这条
   直接说出「`JsonFailureContractTests` 在 `test_cli_protocol.py` 和
   `test_manual_index.py` 里各有一个」。**能定位的判据比只会报警的判据值钱。**

### 顺出来的更大一条：13 个脚本的 `--json` 参数错误全都不给结构

`references/tools.md` 第 28 行早就写着「13 个带 `--json` 的脚本，**成功、失败、每个
模式**下 stdout 都必须是单个可 `json.loads` 的对象」。「每个模式」当然包括 argparse
自己的参数错误——可实测 `--json --bogus`：

| | 改前 | 改后 |
|---|---|---|
| 13 个脚本 | stdout **全空白**，usage 在 stderr，退 2 | `{"error": "参数错误：…", "exit_code": 2}` |

原因很直接：`cli_fail.emit()` 管的是「脚本跑起来之后」的失败，而 argparse 的 `error()`
发生在 `parse_args` 内部，那时脚本还没进入自己的逻辑。

修法是**把判据收上去**，不是逐个打补丁：`cli_fail.py` 加 `JsonAwareParser`，
重写 `parse_args` 探一次 `--json`（**不读 `sys.argv`**——测试直接调 `main([...])`），
重写 `error()` 在 `--json` 时走 `emit()`。13 个脚本各改一个类名，`main()` 一行没动。

`--help` / `--version` 仍走 argparse 自己的出口；不给 `--json` 时终端看到的和以前一样。

**这正是 `cli_fail.py` 存在的理由**：我上一轮先在 `manual_index.py` 里自己写了一份
`_JsonAwareParser`，写完才发现「12 个脚本都有这个问题」。那份已删，只留共享的一份——
**同一件事写两遍会漂、写零遍会漏，这次是「写了一遍才发现另外十二遍」**。

### 横向判据的清单要**扫出来**，不能写死

上一轮补 `manual_index.py` 进 `CASES` 时，我把它写成手写清单里的第 11 项。可写死的
清单正是它当初漏掉的原因——**漏一次就会一直漏**。

新加的 `test_json_flag_errors_emit_structure_for_every_script` 改成扫
`scripts/*.py`：凡是「有 `--json` 且真的在 `add_argument`」的脚本自动纳入，逐个跑
`--json --bogus-flag-xyz`，断言退出码 2 + stdout 是带 `error` 与 `exit_code` 的对象。

写这条时踩了两版误报，都记在注释里：

1. 第一版条件只查 `"--json"` → `cli_fail.py` 的注释里也有这个词，跑它退 0，误报；
2. 第二版加 `"parse_args("` → `cli_fail.py` 里有 `JsonAwareParser.parse_args` 的
   **定义**，还是命中；
3. 第三版改成 `"add_argument("` —— 这才是「它是不是一个 CLI」。

**判据的条件要照着「它是不是那类东西」写，不是照着字符串写。** 变异验证：把
`model_matrix.py` 退回 `argparse.ArgumentParser`，判据立刻报
`[('model_matrix.py', 'stdout 空白')]`；改回复绿。

### `scripts/README.md` 自己打自己的脸

第 5 行写着「**版本号不写在这一页**」，第 27–30 行的示例却明明白白写着 `1.98.0`（当前
1.125.0，差 27 个小版本）。同一页上下矛盾，而两处都没人看——因为**没有人会去数一个
自己不用的数字**。

示例里的版本号已改成 `<版本>` 占位符。**占位符比「记得更新」可靠**：它没有过期的可能。

顺带发现同一页另一句：「**五个**用户脚本（`review_program` / `diag_timeline` /
`trace_signal` / `manual_index` / `mitsubishi_mcp_cli`）都挂了 `--version`」——实际是
**17 个**。已改，并加了 `test_readme_states_the_right_number_of_clis`：README 里
「N 个 CLI」的 N 必须等于扫出来的实际个数。

### `test_every_cli_has_version_flag` 只查了五分之一

这个测试的名字叫 **every**，实现却是 `for name in self.SCRIPTS` ——一个写死的五元组。
`scripts/` 下有 17 个 CLI，**另外 12 个从没被 `--version` 验证过**。

**这是「写死清单」第三次咬人**：先是 `--json` 的 `CASES` 漏了 `manual_index.py`，
再是手写 `CASES` 本身，现在是这个五元组。已改成 `_cli_names()` 扫出来（挂了
`add_version_argument(` 且有 `__main__` 的脚本，排除提供该函数的 `version_info.py`），
死掉的 `SCRIPTS` 元组一并删掉——留一个没人用的清单比没有清单更坏，谁都可以改它，
改了也没有任何影响。

### 退出码「总则」指向一个没有退出码的文件

`scripts/README.md` 第 22 行：「退出码契约（`0/1/2/3/4` 各表示什么、失败时 stdout
长什么样）→ 各节末的「退出码」行；**总则见 `references/headless-cli.md`**」。

`headless-cli.md` 里**一个「退出码」字都没有**。链接能点开、承诺不落地——C2 查不出
这种（它只查文件在不在）。而这一页的标题本来就是「**命令速查与退出码**」，总则本该
在这里。

补了「退出码总则」一节，把散在各节的东西收拢。写的时候才发现一件之前没人说过的事：
**`4` 在包里至少有五种含义**——

| 脚本 | `4` 表示 |
|---|---|
| `scan_library --check` | 索引与磁盘不一致 |
| `review_program` | 审查期间工程被改 |
| `ld_to_instructions` | 有梯级逆向不出来，结果不完整 |
| `gxw3_open_probe32` / `open_interface_probe.ps1` | 不是 32 位宿主 |
| `record_golden_multi --check` | 与基准不一致 |

`0/1/2/3` 全库一致，**`4` 是「没有失败，但结果不可信」这一类，理由随脚本变**。这
不是缺陷，是**必须写下来的不一致**：写 CI 的人若写 `if rc == 4: retry`，对
`review_program` 可能有用，对 `open_interface_probe32` 重跑一万次也还是 64 位。

### `manual_index.EXIT_CHANGED` 定义了但从没用过

`EXIT_OK, EXIT_THRESHOLD, EXIT_USAGE, EXIT_READ, EXIT_CHANGED = 0, 1, 2, 3, 4`——
全包 `grep` 只有定义那一行。本脚本只查一本静态手册库，没有「跑的过程中东西被改了」
这种情况。已删。

**留一个用不到的退出码比没有更坏**：读代码的人会以为某条路径真会退 4，于是去写
「4 就重跑」的重试逻辑，而那条路根本不存在。

### 判据误报：普通说明被当成目录项

给 README 加「退出码总则」时，`## 目录` 区里「两条外部参考：」下面那两条普通说明
被 C2 判成「目录条目是纯文本、点不动」——**误报**。

原判据是「`## 目录` 区里每一条列表项都必须含 `](`」，它假设了那一段里只有目录。
实际常挂着两句说明。已收窄：**列表项的正文要能在某个 `##`/`###` 标题里找到对应，
才当成目录项**；找不到对应标题的是普通说明，跳过。

收窄判据有风险（可能把该抓的也放过去），所以验了两头：把 `error-codes.md` 的一条
目录链接改回纯文本 `- 四、四条边界`，C2 仍然报「目录条目是纯文本」**并且**报
「目录没覆盖这一节」；改回去复绿。原来那 66 条纯文本目录项的形状是 `- 一、xxx`，
对应标题 `## 一、xxx`，一条没漏。

### 门禁

回归 **1097 → 1114**（+3 项 `SplitSuiteTests` +4 项 C3/C5 +1 项 URL 反例 +1 项类名唯一
+6 项 `--json` 失败契约 +1 项横向参数错契约 +1 项 README 的 CLI 计数）；
`SKILL.md`、`references/tools.md`、`references/gx3-and-tools.md`、`scripts/README.md`
四处项数声明同步。`package_check` 十一项 PASS。

## [1.124.0] — 2026-11-29

### 十个参考页的目录是纯文本：看着有，点了没反应

拿新判据扫全包，发现 **10 个文件有 `## 目录`，但目录条目一条链接都没有**——就是一串
`- 一、xxx`。它们**看起来齐整**，长页门禁（C7）也一直是绿的，因为 C7 只数「有没有
`## 目录` 这个标题」。

| 文件 | 目录条目 |
|---|---|
| `references/ai-agent-governance.md` | 6 |
| `references/error-codes.md` | 4 |
| `references/gx3-and-tools.md` | 7 |
| `references/interrupt-pointers.md` | 11 |
| `references/library-index.md` | 4 |
| `references/manual-library.md` | 6 |
| `references/open-interface-catalog.md` | 10 |
| `references/open-interface.md` | 9 |
| `references/pitfalls.md` | 7 |
| `scripts/README.md` | 2 |

**纯文本目录比死链更坏**：死链至少能被「链接落不了地」抓到，纯文本连查都没得查——
没有链接就没有可查的东西。所以它藏住了下面两条真缺陷。

### 藏住的第一条：`pitfalls.md` 承诺了 3 个不存在的节

目录列了「四之二、离线解析与溯源的坑」「五、交付前正向检查清单」「六、修正记录」，
导语也写「第五节是交付前的正向清单，第六节记本条目的修订来源」。**这三节在文件里
从来不存在。** 目录还写着「四、通信（021–131）」，实测是 **021–331**（311 条）。

已删掉那 3 条、改导语（修订来历指向 `CHANGELOG.md`）、范围改成 021–331，并在导语下面
留一段更正说明——**不悄悄改掉，因为下一个人会以为是本来就这样。**

### 藏住的第二条：台账索引漏了 9 节，`121 节` 这个数也是错的

`evidence-undated.md` 实际 **30 节**，台账主索引只链了 **21 节**——§一百零一 到
§一百零九 这 9 节没有入口。四卷实际合计 **130 节**，索引导语写的是 121。

- 索引补 9 条；`undated` 卷自己的目录也补 9 条
- `121 节` → `130 节`（三处）、`（21 节）` → `（30 节）`（三处）、`25.9 KB` → `26.2 KB`
- `evidence-ledger.md` 里 `## 目录` **写了两遍**（拆卷时留下的），删掉一个

### 新增三条判据（都挂在 C2 下）

| 判据 | 抓什么 |
|---|---|
| 目录条目必须是链接 | `## 目录` 区里的列表项 / 表格数据行必须含 `](`；表格先看有没有链接，整张没链接的不判（那是普通说明表） |
| 目录必须覆盖每一节 | 自索引型目录（有 `](#` 自链接）里，每个 `##` 节都要有入口；**容器节算覆盖**——`## 条目` 底下全是 `###`、目录按 `###` 列的（`manual-index-notes.md`），父节不再单独要求 |
| 跨文件锚点要在目标文件里查 | `[标题](另一份.md#锚点)` 之前只查同文件锚点，台账主索引整页都是这种链接，是盲区 |

第三条是这次把旧测试改掉的：原来那条叫 `test_toc_link_to_other_file_not_checked`，
断言「跨文件链接不查」。现在拆成两条——**对得上要静默、对不上要报**。判据变了，
测试就得跟着变，不能留着一条断言旧行为的用例。

另加 `LedgerIndexTests`（2 项）：四卷每节都要在索引里有链接；导语写的总节数要等于实际。

### 门禁

回归 **1091 → 1097**（+3 项目录判据、+1 项由「不查」拆成「查」的两条）；`package_check`
十一项 PASS。

## [1.123.0] — 2026-11-29

### 我上一版写进文档的「5007 是 PLC 以太网端口默认值」，只对一半机型成立

1.122.0 的结论是：GX Simulator3 里三个模拟器 exe 的 `--tcp` 默认值都是
`127.0.0.1:5007`，所以 5007 是「PLC 的 Ethernet 端口」的默认值。

**漏了一个。** GX Simulator3 有**四个**模拟器目录，我查了 L / MX / R 三个，没查
`FSimRun/FSimRun3.exe`——而那是 **FX 系列**的模拟器，也就是这个包唯一的服务对象。

| 文件 | `--tcp` 默认值 | 偏移（cp932） |
|---|---|---|
| `LSimRun/LSimRun3.exe`（L） | `127.0.0.1:5007` | 645030 |
| `MXSimRun/MXSimRun3.exe`（MX） | `127.0.0.1:5007` | 144204 |
| `RSimRun/RSimRun3.exe`（iQ-R） | `127.0.0.1:5007` | 666002 |
| **`FSimRun/FSimRun3.exe`（FX）** | **`127.0.0.1:5562`** | **243222** |

`FSimRun3.exe` 里**搜不到 `127.0.0.1:5007` 这个串**。所以上一版那句「5007 是 PLC
以太网端口默认值」的真实范围是「iQ-R / iQ-L / MX」，**不包括 FX**——而 `SKILL.md`
铁律 5、`pitfalls.md` 014、`communication.md` 的四场景表，原来都把它写成了通用事实。

这条错的性质：**它在一个机型上验过，就被当成了跨机型结论。** 而这个包专门讲 FX5U。

### 真的起了一次，真连了一次

`FSimRun3.exe --sys 1 --phs 00 --switch-run` 起 FX 模拟器后：

| 检查 | 结果 |
|---|---|
| `Get-NetTCPConnection -OwningProcess <PID>` | 只监听 **`127.0.0.1:5562`**（TCP/Listen），UDP 一个都没有 |
| TCP 连 `5562` | **通**（三次握手成功） |
| TCP 连 `5007` / `5006` / `5000` | **全不通**（`TimeoutError`） |
| 5562 发 SLMP **3E 二进制**读 `D0`/`D100`/`M0` | **全部 `TimeoutError`**——不是错误码，是根本不回 |
| 5562 发 SLMP **3E ASCII** / **4E 二进制** | **同样 `TimeoutError`** |

两件事从「手册推断」升级为「本机实测」：

1. **FX 仿真器的 PLC 以太网口是 5562，不是 5007。**
2. **GX Simulator3 不开 SLMP/MC 服务器。** 端口在、TCP 能连、四种帧全不回。
   上位机直连仿真器读软元件这条路**本机走不通**；要读值走 GX Works3 的「读取软元件」
   或 MX Component。

### 手册口径对得上，而且给出了正确答法

| 说法 | 出处 |
|---|---|
| `5007 138FH MELSOFT通信端口(TCP/IP)`、`5006 138EH`、`5008 1390H 直接连接` | `SH082170CHN-H`（iQ-L）附10 |
| `5554 MELSOFT通信端口(TCP/IP)`、`5555 (UDP/IP)` | `SH082710CHN-B`（FX5-EIP）附7 |
| `5549～5551、5553、5556～5560、5562～5569 系统用` | 同上 |
| FX5 SLMP 自节点端口号 `1～5548、5570～65534` | `JY997D65001-S`（FX5 Ethernet 参考）03000 |
| `SD10084 MELSOFT连接TCP端口编号`、`SD10086 MELSOFT直接连接端口编号` | `JY997D58701-AA`（FX5 应用篇）2C016 |

**FX5 的 MELSOFT 端口是运行时值**：手册只说「它存在 `SD10084` 里」，不说「它是 XXXX」。
所以对 FX5U 问「端口多少」，正确答法是**去工程参数或读 `SD10084`**，不是报一个数字。

### 改了四处，加了三项门禁

- `SKILL.md` 铁律 5：从「四个场景」改成「按系列分」，iQ 一条（5007/5006/5008）、
  FX 一条（5562 / 5554-5555 / `SD10084`）、MX Component 一条（`5500+System×10+Unit`）
- `references/pitfalls.md` 014：拆开写，并把「把 5007 套到 FX5U 上」列成第 4 种死法
- `references/communication.md`：四场景表拆成两行 + 小节重写（含实连表与手册对照表）
- `references/tool-limitations.md`：`GX Simulator3` 行补实测结论与按系列的端口

新增 `PortFactTests`（3 项）：`SKILL.md` 必须同时出现 5007 / 5562 / `SD10084`；
端口页必须给全 5007 / 5562 / 5554 / `SD10084`；坑 014 不许再写成
「连仿真器/真机走 5007」这种通用句。**这是内容断言——它不判句子好不好，只判
「FX 与 iQ 分开」这件事还在不在。**

### 门禁

回归 **1088 → 1091**（+3 项端口事实）；`package_check` 十一项 PASS。

## [1.122.0] — 2026-11-29

### ST 前端：我上一轮说的「不装 MSVC 没法往下推」是错的

上一版把「`gxworks-agent` 的 ST 前端没构建」列为剩余缺陷 P1，解法写的是「装 MSVC
Build Tools（勾 Desktop development with C++）」。这一版查了五步，第五步把前四步
全推翻了：

| 查什么 | 结果 |
|---|---|
| `pip download --only-binary=:all: tree-sitter-iec61131-3-st` | `No matching distribution`——PyPI 上只有 sdist |
| 上游 Release 资产 | 只有一个 `parser.c`，要自己编 |
| `vswhere -products *`、`cl`、`gcc`、`zig`、msys64、Strawberry、Rtools | **一个都没有**——本机零 C 编译器 |
| `tree-sitter-language-pack`（371 个可下载语言） | 不含 IEC61131-3，第三条路也断 |
| `GXWorks-Agent-MCP-windows-x64.zip`（371 MB，展开 1.6 GB） | **带 `tree_sitter_iec61131_3_st/_binding.pyd`** |

真相是：**上游已经把语法前端编好发出去了**，装法一直是「下载 zip」，不是「编译
parser.c」。我把「源码编不出来」直接推成了「必须装编译器」，中间漏了一步——去上游
Release 页看一眼有没有预编译产物。

这条值得单独记一句：**`pip` 上 `No matching distribution` 只说明没有 wheel，不说明
没有二进制。** 这两件事在 GitHub Release 里是分开的，而中文/日文 PLC 工具圈的开源
项目发 Windows 二进制是常态。

### 换装：源码装 → 官方预编译包

| | 源码装（已删） | 官方预编译包（现在） |
|---|---|---|
| 入口 | `.venv-mcp/Scripts/python.exe mcp_entry.py` | `gxworks-agent-bundle/gxworks-agent-mcp.exe` |
| 体积 | 703 MB | 1.6 GB |
| `--check` 工具数 | 53 | **53**（与源码装完全一致） |
| 冒烟工具数 | 54（含一次保存回读） | 54（只有 `tools/list` 握手） |
| ST 语法前端 | 需自备 C 编译器 | **自带 `_binding.pyd`，`syntax: passed`** |

实测输出：

```
--self-test-st → {"frontend": "tree-sitter-iec61131-3-st@00e24f50…",
                  "syntax": "passed", "native_compile": "unverified"}
--check --local → {"ok": true, "mode": "local", "tool_count": 53}
```

`mcp.json` 的 `command` 已指向 exe；被取代的源码装（703 MB）已删除，删前确认
`agent-check` 走的是新入口。

### CLI 三处改动（都是为了「不假装」）

1. **`_agent_launcher()`** —— 认两种装法，返回 `(可执行文件, 前缀参数, 工作目录)`。
   预编译包是单个 exe（无前缀参数），源码装是 `python.exe mcp_entry.py`。以前路径
   写死源码装，删了源码装就报 `缺件：python.exe`。
2. **`_run_st_self_test()`** —— 这个开关**不在 `--help` 里**（上游内部自检），返回体
   **没有布尔 `ok` 字段**，所以走不了 `_run_json`，只能按 `syntax == "passed"` 判。
3. **`agent-smoke` 在预编译包下写 `"smoke": "bundle-handshake"`** —— 包里没有
   `mcp_smoke.py`，**就不假装跑过保存回读**。字段值本身就是在说「只做了握手」。

依赖闸 `gxworks-agent-st-frontend` 也认两种装法：源码装看
`.venv-mcp/Lib/site-packages/tree_sitter_iec61131_3_st*`，预编译包看包根的
`tree_sitter_iec61131_3_st/_binding.pyd`。本机现在是后者，`True`。

### 换装打断了下游：`multi-plc` 从 55 个工具静默退化成 1 个

这是 `--probe-mcp` 上线以来抓到的第一个真实故障，而且是**我自己这一版造成的**。

`multi-plc-agent` 是个聚合器：它按 `config.local.json` 里的 `backends.gxworks2.command`
**再起一个子进程**。那份配置里写的是源码装的绝对路径：

```
gxworks-agent/.venv-mcp/Scripts/python.exe  gxworks-agent/scripts/mcp_entry.py --local
```

源码装一删，这个 backend 起不来。`multi-plc-agent` 不会因此报错退出——它**照常握手、
照常列工具**，只是少了一个后端的 54 个，只剩元工具 `list_plc_backends`。

于是当时的状态是：

| 检查 | 结果 |
|---|---|
| `agent-check` | `{"ok": true, "tool_count": 53}` —— 绿 |
| `agent-smoke` | `{"ok": true, "tool_count": 54}` —— 绿 |
| `check_mitsubishi_tools` | `oss_tools` 五项全 `true` —— 绿 |
| `package_check`（十项） | PASS —— 绿 |
| `package_check --probe-mcp` | **`multi-plc 常量写 [55]，实测 1`** |

**四个门禁全绿，一个探针报红。** 差别在于前四个查的都是「文件在不在、常量对不对」，
只有探针**真的把 server 起起来数工具**。这也印证了 v1.119.0 加探针时写的理由：
常量是常量，现实是现实。

修法：把 `config.local.json` 的 `backends.gxworks2` 指向预编译包
（`gxworks-agent-mcp.exe`，`args` 去掉入口脚本、`cwd` 改到包目录）。改完复测 **55**，
探针 PASS。原配置备份为 `config.local.json.bak-20261129`。

**顺带加了诊断**：`multiplc-tools` 的输出多一个 `backends` 段——读聚合器配置，静态
检查每个**启用**后端的 `command` 在不在盘上。三种后端会被跳过并计入不同字段：
`enabled: false`（本机十一个里十个）记 `disabled`；`${VAR}` 占位符与裸命令名记
`deferred`（静态判不了，判了必误报）；只有真写死路径且文件不在的才进 `missing`。
**这样 `tool_count` 变小时，第一个该看的地方就在同一个 JSON 里**，不必等人去翻别人的
配置文件。四条测试覆盖：缺件列出、关掉的不出声、占位符算 deferred、配置不在就说「未检查」。

**教训**：换装法时，**「装的东西」和「引用它的东西」是两处**。我改了 `mcp.json`
（直接引用），漏了 `config.local.json`（间接引用）——后者是别的包的配置文件，不在
本包目录里，扫本包永远扫不到。**被引用方换路径，要按 `grep` 找全部引用方，不是只改
自己记得的那一个。**

### 5007 第一次在本机有除手册外的证据

> **本小节结论已被 1.123.0 更正。** 这里只查了 L / MX / R 三个模拟器，漏了 FX 的
> `FSimRun3.exe`（它是 **5562**）。「5007 是 PLC 以太网端口默认值」的真实范围是
> 「iQ-R / iQ-L / MX」，**不含 FX**。原文保留作记录，见上方 1.123.0。

GX Simulator3 三个模拟器 exe 的帮助文本里，`--tcp` 的**默认值就写着 5007**：

```
--tcp      [IPアドレス:]ポート 既定値: 127.0.0.1:5007
    シーケンサのEthernetポートとして、指定のIPアドレス、ポートを使用します.
```

| 文件 | 偏移（cp932） | `--config` 默认值 |
|---|---|---|
| `GXSimulator3/LSimRun/LSimRun3.exe` | 645030 | `04200,4000,,*4804-CPU1` |
| `GXSimulator3/MXSimRun/MXSimRun3.exe` | 144204 | `04200,4000,,*48EF-CPU1` |
| `GXSimulator3/RSimRun/RSimRun3.exe` | 666002 | `04200,4000,,*4804-CPU1` |

**能证明**：在本机这套工具里，5007 是「PLC 的 Ethernet 端口」的默认值——仿真器把
自己的 PLC 侧以太网口开在 `127.0.0.1:5007`。
**不能证明**：「FX5U 真机 SLMP 默认 5007」。真机内置以太网的 SLMP 端口是工程参数，
逐连接指定、默认空白。仿真器的默认值不搬到真机上。

**5511 仍然只有手册口径。** 把整个 `GXSimulator3/` 按 cp932 与 utf-16-le 双编码扫
`5511`，零命中；`5500` 三处全在二进制数据里（`C1.Win.C1FlexGrid.4.dll`、
`FX5CCLGNMS.dll`、`RJ71GN11.dll`），不是可读端口串。

### 文档同步

- `references/gx3-and-tools.md`：MCP 表的 `gxworks-agent` 行改成预编译包；ST 段落
  重写成「两条装法对照 + 两个坑 + `bundle-handshake` 说明」
- `references/tool-limitations.md`：`--self-test-st` 行写清「不在 `--help` 里」
  「返回体无布尔 `ok`」「`native_compile: unverified`」
- `references/communication.md`：新增「5007 的本机证据」小节，含偏移表与复现方法
- `NOTICE`：补预编译包的 AGPL-3.0 说明——它装在包外，**再分发那个包的义务在分发者，
  不在本包**
- `SKILL.md` 铁律 3 与铁律 8 已在上一轮按预编译包改写，本版未再动

### 门禁

回归 **1084 → 1088**（+4 项聚合器后端诊断）；`package_check` 十一项 PASS；
`--probe-mcp` 五个 server 实测与常量一致（`gx3` 15 / `bridge` 7 / `gxworks2` 51 /
`multi-plc` **55** / `agent` 53）。

## [1.121.0] — 2026-11-29

### 上一版说的「编号冲突」是我自己的解析器造的

v1.120.0 把 `evidence-ledger.md` 的物理拆分挂起，理由是：`## 一、` `## 二、` `## 三、`
`## 四、` `## 六、` **各出现两次**，152 处 `§N` 引用有一批无法判断指向哪一节，直接拆
会让引用静默指错。

这一版去查那 5 个重复节，发现它们**全在围栏代码块里**——是 `--report` 生成的报告
样例（「IO 分配表 / 内部软元件清单 / 审查发现 / 程序结构 / 中断配置」）。按行首 `##`
认标题的解析器把示例当成了结构。

所以真相是：**文件本身没有编号冲突，真节 121 个，编号全局唯一**。上一版那个「必须先
重新编号」的前置条件不存在。我在 CHANGELOG 里把它写成了「必须先解决的地方」，
这个判断是错的，原因是我没去看那几行长什么样。

### 先修解析器，再拆

C2 的两处判断都改成先剥围栏代码块（`_fenced_mask` / `_outside_fences`）：

| 判断 | 以前 | 现在 |
|---|---|---|
| `§N` 能不能对上 `## N、` | 把代码块里的 `## 一、` 当真标题 | 只认真标题 |
| 目录 `](#锚点)` 能不能落地 | 同上 | 同上 |

修完立刻暴露：v1.120.0 生成的那份目录里有 **5 条假条目**（`#一io-分配表` 等），
全部指向代码块。门禁把**我自己上一版造的错**报了出来。目录重建为 121 条真节。

### 拆分：主索引 + 四卷

| 文件 | 节数 | 体量 | 内容 |
|---|---|---|---|
| `evidence-ledger.md` | — | **25.9 KB** | 读法 + 已被推翻的结论表 + 121 条全量目录 |
| `evidence-2026-11-26.md` | 11 | 16.5 KB | 开篇主题小节 + 当日 |
| `evidence-2026-11-27.md` | 45 | 212.8 KB | §十二 → §五十六 |
| `evidence-2026-11-28.md` | 44 | 233.6 KB | §五十七 → §九十五、§一百二十六 → §一百三十 |
| `evidence-undated.md` | 21 | 156.1 KB | §九十六 → §一百二十五 |

**「读台账」从 621 KB 降到 25.9 KB。** 要某一节，先在主索引按 §N 找到卷，再到卷里
`grep -n "^## 一百二十七、"` 取行号，只读那一段。

跨卷 `§N` 引用改写为 `evidence-YYYY-MM-DD.md §N`（23 处），同卷保持裸 `§N`。
改写副作用 `§十/§十一` 一度变成 `X.md §十/X.md §十一`，已合并回 `X.md §十/§十一`。

**独立校验**（不只靠门禁）：节号集合与原文件完全一致 121/121；146 处裸引用 +
8 处带文件名引用，解析失败 **0**；同文件与跨文件链接，落地失败 **0**；非空行
6474 → 6638（增量全是新增的标题、目录、说明）。

### 顺手发现：`ABS_WHITELIST` 是个空集

C3 只扫 `.py` / `.json`（「代码无机器绝对路径」），而这个白名单里列的全是 `.md`——
`endswith((".py", ".json"))` 先返回 False，循环直接 `continue`，永远走不到白名单
判断。它现在**不保护任何东西**。加了注释说清楚，别让下一个人以为它是护栏。

（没改行为：把 C3 扩到文档会一次点亮几十个文件，那是另一个决定。）

### 测试

回归 **1081 → 1084**（+3 项）：代码块里的 `## 一、` 不算标题；只有代码块里能对上的
`§九` 仍算锚点不存在；代码块里的 `§九` 不参与检查。

---

## [1.120.0] — 2026-11-29

### `scripts/README.md` 拆开：一页速查表，一页证据簿

1244 行、143KB，`## 三、官方手册库` 一节就占 **895 行**——从 1.79.0 到 1.118.0
逐版累积的设计记录。想查一条命令，得先趟过 26 条「当时为什么这么改」。

拆成两页：

| 文件 | 现在 | 内容 |
|---|---|---|
| `scripts/README.md` | **1244 → 382 行 / 143KB → 63KB**（-55%） | 命令、退出码、**判读硬边界表** |
| `references/manual-index-notes.md` | 934 行 / 83KB（新建） | 26 条逐版证据，带 `## 目录` |

README 里那 895 行换成一张 **7 行硬边界表**——只留在回答里真会被用错的口径：

- 把 `--list` 的「页」当 `count(*)` → 页是 14,107，47,355 是**资源行**（差 3.4 倍）
- 只搜一个词就下结论 → `出错`/`错误` 在手册层面是两批，脚本会另报「另有 N 本」
- 拿 `--instr` 断言参数个数 → 它给的是「这一节的操作数表」，一个 `<h5>` 可能多指令共表
- 拿 iQ-R 的表套 FX5 → `I0`～`I15` 意思不同，设备表三种结构、中断表四种列结构
- 把勾选矩阵当文本读 → 勾是图片（`iA.gif`=`○`），脚注会推翻勾
- 同一编号当成两个东西 → 1934 个 SM/SD 里 214 个有 ≥2 种名称
- 深度/截断提示照做 → 到上限时「再加 `--depth`」是假提示

### 顺手修掉的三处漂移

- README 标题写死 `（1.98.0）`，实际早已 1.119.0——改成不写版本，指向 `--version`。
  「标题上的版本」是最典型的「写了但没人守」。
- `### 手册查询（1.101.0）` 一节里 `overview()` 的优化记在性能节，位置是对的，未动。
- 新页加进 `HISTORY_DOCS`：它的「14107 页」「214 个编号」是**当时**的实测值，
  拿它比当前手册库等于要求历史记录跟着改。这条和 `evidence-ledger.md` 同一性质。

### 新 C2：目录链接也要能落地

写这一版的目录时手滑了一次：标题是 `1.101.0`，锚点写成 `#五性能1750--1010-实测`
少一个 `1`。**这种错不会报任何错，只会点了没反应**——比没有目录更坏，因为它看着是有的。

C2 原来只查 `§十四` 那种中文序号锚点，不查 Markdown 目录链接。补上：
`](#锚点)` 必须能在本文件的 `##`/`###` 标题里找到（按 GitHub 规则算：转小写、去反引号
与标点、空格转连字符）。三条边界：

- `[x](other.md#y)` 跨文件链接不查——本文件没有那个标题不算错。
- 代码段里的 `](#锚点)` 不查。这条是被自检自己抓出来的：CHANGELOG 里写了
  「`](#目录锚点)` 两种都查」，检查把它当成真链接报了一条。**检查不该去查说明书。**
- 重名标题按 GitHub 规则依次是 `#x`、`#x-1`、`#x-2`。`evidence-ledger.md` 里就有
  一份按工程写的子台账，自己用了 `## 一、`～`## 六、`，与开篇的 `## 一、官方发现` 撞名。

### `evidence-ledger.md` 的目录只到「九十一」

查这条时顺手发现的真缺陷：**126 节，目录只有 91 条，后面 35 节没有任何入口**。
文件头还挂着「读前必看」的五条推翻关系，读者按目录找不到那五条指向的节。

重建为 126 条，按日期分四组（11-26 六节 / 11-27 四十五节 / 11-28 四十四节 /
标题未标日期三十一节），全部带链接——这样以后再缺一节，C2 会报。

文件头补三行「怎么读这一页」：**621 KB / 9,845 行，不要整篇读**；先看目录定位节号，
再 `grep -n "^## 一百二十七、"` 取行号只读那一段；要「这台机器现在怎么样」别查这里，
现跑工具。

**完整的物理拆分（`evidence/*.md`）没做**，卡在一个必须先解决的编号冲突上：

`## 一、` `## 二、` `## 三、` `## 四、` `## 六、` **各出现两次**——文件中间嵌了一份
按工程写的子台账（「IO 分配表」「内部软元件清单」「审查发现」「程序结构」「中断配置」），
用了自己的一套一二三四六。全文件 152 处 `§N` 交叉引用，指向 `§一` 时无法判断是
「官方发现」还是「IO 分配表」。

所以顺序只能是：**先给子台账重新编号（例如 §附一～§附六）→ 再拆卷**。直接拆会让
152 处引用里的一批静默指错，而 `§N` 指错不会报错，只会给出另一节的证据——比缺节更坏。

这一版只做到「目录覆盖全部 126 节 + 头部三行读法」，物理拆分留给下一版。

### 校验

拆分用脚本做，切点先断言（`## 三、` / 第一个 `###` / `## 四、` 三处对得上才动手），
拆完逐行比对：**搬走 895 行，未在新文件出现的非空行 0 条**；原 6 个 `##` 标题一个不少，
新增的只有 `## 目录`。`task-routing.md` 的 R 行补上入口，否则 C6 会报「参考页无路由入口」。

回归 **1075 → 1081**（+6 项：目录链接能落地、写错报 C2、跨文件链接不查、代码段里的链接语法不查、重名标题 `-1` 后缀、超出次数报 C2）。
新 C2 判据用「把锚点改成 `#五性能1750--999-实测`」验证过确实会红。

---

## [1.119.0] — 2026-11-29

### 这一版修的是一盏灯自己照不到的地方

上一版加了 C11（环境事实 vs 文档声明），五项 MCP 的工具数从此有了看守。可是看守
本身有个盲区：C11 比对的是「**文档** 写的数字 vs `MEASURED_MCP_TOOLS`」，两个都
写错时它一句话都不说。

这不是假设。上一版就是照这个盲区漏的：`multi-plc` 实测 **55** 工具，文档写 52、
常量也写 52，`package_check` 一路 PASS——直到逐个手跑 `mitsubishi_mcp_cli.py`
才发现。常量被写成「唯一事实源」，可这个事实源自己没人复跑。

### `--probe-mcp`：让常量自己去对一次现场

```text
python scripts/package_check.py --probe-mcp
```

真去连五个 server（`mitsubishi_mcp_cli.py all`，只发 `tools/list`，不碰工程文件），
拿回 `tool_count` 与常量比。三条判级规则：

| 情况 | 判级 | 理由 |
|---|---|---|
| 常量 ≠ 实测 | **C11 判红**，并直接给出改法 | 常量错了就是包在说谎，而这是唯一能自动发现它的地方 |
| server 连不上 / 起不来 | **W11 提示** | 本机没装好，不是包的错，不该染红别人的机器 |
| 探针输出不是 JSON / 超时 | **W11 提示** | 慢机器与 server 吐日志都不该让自检崩掉 |

报错带完整改法，不用回表里翻：

```text
[C11] scripts/package_check.py: multi-plc 常量写 [52]，实测 55：
      改 `MEASURED_MCP_TOOLS["multi-plc"] = {55}`，再同步文档
```

**默认关闭**：要起五个子进程，本机实测 **28.4 秒**，普通自检不该为它变慢。
`--zip` 下不生效——验包验的是解包出来的包，探针连的是**本机**那五个 server，
两者无关；但会**明说跳过**，因为「以为跑了实测、实际没跑」比不支持更糟。

`gxworks-agent` 的 53/54 是多模式，实测到集合里任一个都静默——否则每换一次模式
就红一次。

### 顺手清掉重装留下的东西

上一版重装五个 MCP 时留了两处我自己造的残留：

- `mcp-servers/gx3-mcp-src/`（61K，只有 `.git`，克隆失败的空壳；与完整的
  `gx3-mcp/` 并列，下一个人会不知道该用哪个）
- `gxworks-agent/requirements/_mcp_nost.txt`（我为绕开 ST 前端构建临时剔行生成的
  依赖清单；正式路径仍是 `pip install -r requirements/mcp.txt`）

删前确认 `mcp.json` 两处都不引用（0 命中），删后五个 server 逐个复测：
`gx3` 15 / `bridge` 7 / `gxworks2` 51 / `multi-plc` 55 / `agent` 53(local)·54(smoke)，
与常量完全一致。

### 测试与门禁

- 回归 **1065 → 1075**，新增 10 项全在探针上：常量一致时静默、漂移判红、报错带
  改法、53/54 多模式都收、连不上判 warn、垃圾 stdout 判 warn、超时判 warn、
  CLI 缺失判 warn、默认不跑、`--zip` 下跳过且出声。
- 探针测试全部打桩 `subprocess.run`，不真起 server——回归总时长没变（4.4 秒）。
- C4 自己抓到了这次项数变化（四处文档写 1065、源码 1075），按设计报红后同步。

---

## [1.118.0] — 2026-11-29

### 改动从哪来

这一轮不是「修完一处扫同类」，是**审计**。基线：`package_check` 十项全 PASS、1055 项回归 / 17 项 golden / 27 项变异 / 30 条评测全绿——而同时，用户按文档第一次跑就会撞三堵墙：

```text
python scripts/manual_index.py --list --json   → rc=1，stdout 0 字节
python -c "import slmp"                        → ModuleNotFoundError（文档写「已装」）
MX Component 连仿真器，照文档填 5007 / 站号 1024  → 连不上（官方是 5500+System×10+Unit / 0–1023）
```

**结构层扎实，事实层在烂**。十项自检一项都没盯着「文档说的和现场是不是一回事」，所以文档可以一直错下去，而且全绿。本轮把这一类都收进第 11 项门禁。

### 一、页数口径：`count(*)` 冒充「页数」（工具 bug，不是文档 bug）

`Catalog.counts()` 对 `TBL_CONTENT` 用 `select count(*)`，然后把它输出到名为「页」的列。但 `TBL_CONTENT` 是**资源表**：每个 HTML 页一行，每张图片、每个 CSS、每个 `.gxr` 也各占一行。逐库实测：

| 口径 | 本机 97 本合计 |
|---|---|
| `count(*)`（旧「页数」） | 47,355 |
| `count(*) where CNT_TYPE='text/html'` | **14,107** |
| `image/*` | 32,605 |
| `text/css` / `application/gxr` / `text/plain` | 194 / 410 / 39 |

第一本手册因此显示「页 144」，实际 HTML 只有 34 页——**全库差 3.4 倍**。改法：`pages` 只数 `text/html`，总行数另给 `rows` 字段（JSON）与「资源行」列（文本），两个数各说各的。`SKILL.md` 与台账里的 14,107 **保持不变**（它们本来就是对的）。

> 曾有一份复核报告建议「把文档的 14,107 改成 47,355」。照它改会把对的改成错的，还会掩盖这个工具 bug。**47,355 是含图片的资源行数，永远不是页数。**

### 二、端口与逻辑站号：四段式重写

`5007` 全包 6 处、`5511` 0 处、`逻辑站号 1024` 3 处。官方的三件事被压成了一件：

| 场景 | 端口 | 站号 |
|---|---|---|
| GX Works3 连仿真器/真机 | MELSOFT TCP **5007**（0x138F） | — |
| MX Component 连 GX Simulator3 | **`5500 + System No.×10 + Unit No.`**（System=1/Unit=1 → 5511） | 逻辑站号 **0–1023** |
| 真机 FX5U 内置以太网 SLMP | 工程「外部设备配置」逐连接指定 | — |

5007 是 MELSOFT 工程连接口，**不是** MX Component 的端口；5511 是公式结果，**不是**「默认端口」；1024 越界（官方原文 "can be registered from 0 to 1023"）。来源 SH-081084ENG §8.12、SH-082395ENG——**本机未装 MX Component，属手册正文而非实测**，这一点在文档里也写明了。

### 三、CP936 崩溃：`--json` 契约在默认代码页下直接失效

```text
python scripts/manual_index.py --list --json
  → rc=1, stdout 0 字节, UnicodeEncodeError: 'gbk' codec can't encode '\ub3c4'
python scripts/manual_index.py --help
  → rc=1, '\u2194'
```

管道、重定向、被别的进程接走时 Python 仍按 `gbk` 编码 stdout；只要出现 GBK 之外的字符，整个 `print` 抛异常，**缓冲区没刷，stdout 是 0 字节**——用户看到 Python 栈，会以为包坏了。`chcp 65001` 救不了管道。

改法：`cli_fail.utf8_stdio()`，**导入即生效**，10 个已 import 的脚本自动覆盖；另外 7 个 CLI（`manual_index` / `mitsubishi_mcp_cli` / `package_check` / `check_mitsubishi_tools` / `cross_validate_channels` / `gxw3_export_all32` / `gxw3_open_probe32`）补上 import。`--help` 里的 `↔` 同时换成 `<=>`（cp936 打不出来，`errors="replace"` 只是兜底）。

验收（**默认代码页、不要先 chcp**）：`--list --json`、`--help`、`scan_instructions --help` 全部 rc=0。

### 四、三个协议库：从「已装」改成「可选，先自检」

`pymcprotocol` / `aslmp` / `plc-comm-slmp`（导入名 `slmp`）——`gx3-and-tools.md` 与 `SKILL.md` 都写着「本机已装」，而审计时 `import` 三个全失败、`pip show` 三个 not found，用户照文档直接导入必失败。

**但根因不是「文档写错了」，是「文档没写是哪个解释器」**。收尾复验时换了个入口，`check_mitsubishi_tools.py` 又报三个 `true`。查下去：

| 解释器 | 三个库 |
|---|---|
| `…\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe`（PATH 第一个） | 全都在（0.3.0 / 0.2.0 / 5.2.0） |
| `…\AppData\Local\Programs\Python\Python313\python.exe`（3.13.17） | 三个都 `find_spec` 为 None |

同一台机器、同一天，两个 Python 给出相反答案。所以「本机已装」和「本机没装」**都可能是对的**——错的是这句话没带主语。这也解释了为什么审计报告和复验报告在这条上打架：它们量的不是同一个解释器。

改法：删掉全部「已装」断言，改成「装没装只认 `check_mitsubishi_tools.py --json`，而且必须用你实际在用的那个解释器跑」，并把两个解释器的对照表写进 `gx3-and-tools.md` 当证据。**环境状态由工具输出，文档只引用结果**——第 11 项门禁守着这条规矩。

> 这条是本轮最有价值的一课：**「A 与 D 冲突」有时两个都是 D，只是没标范围**。审计报告写「三个都没装」、文档写「本机已装」，两者都不是错的，缺的是「在哪个解释器下」。凡结论带环境状态，必须带解释器路径。

### 五、文件数与 PDF 数：从写死改成现场计数

文档写「79 个文件 / 7 份 PDF」，实测 **72 个文件 / 0 份 PDF**；`project-index.md` 还列着 6 个 `3-手册/*.pdf` 死路径，`D:/PLC/手册/手册/三菱/` 与 `…/三菱伺服/` 两个目录**整个不存在**。`3-手册/` 只剩 3 张 PNG。

改法：五处删掉硬编码，改成「以 `scan_library.py` / 文件系统现场计数为准」；6 个 PDF 路径删掉，改指 `manual_index.py`（手册在 e-Manual 库里，97 本，可给页码）；两个不存在的目录标注「已核实不存在」。

### 六、`package_check` 加第 11 项：环境事实 vs 文档声明

十项查的全是**包内**的事，自洽也说明不了这个包在这台机器上能跑。新增 C11，判的是**一致性**而不是「装没装」：

| 子项 | 判据 |
|---|---|
| Python 版本 | ≥ 3.9（`Path.is_relative_to` 是真下限），不够即 FAIL |
| stdio 编码 | `sys.stdout.encoding` 必须以 `utf-8` 开头（守着第三节的修复） |
| 可选库 | 文档里**不许**手写「已装」（±30 字就近判，避开「未装」误报） |
| 文件数 / PDF 数 | 写了就必须等于现场；没写不算错 |
| MCP 工具数 | 必须落在 `MEASURED_MCP_TOOLS` 里（唯一事实源，`gxworks-agent` 允许 53/54 并需带模式限定） |

**为什么不因为「库没装」就红**：三个库是可选依赖，干净机器必然没有，长期红灯等于没有灯（误报抑制比漏报重要）。`--zip` 模式不查 C11——那时查的是包，环境属于本机。

**门禁自己也要有门禁**：新增 7 项测试钉住 C11 的判据（1055 → **1062** 项回归）——手写「已装」必报、「未装」不许报（防误报）、文件数写错必报、写对不报、工具数写错必报、一行多 server 时数字要归给最近的名字、`--zip` 必须跳过。**没有这些测试，C11 就是一段「看起来在检查」的代码**——本轮的教训是「自检全绿 ≠ 正确」，那门禁本身也必须能被证伪。

顺带修掉 `gxworks-agent` 的「54 工具」：`mcp.json` 里配的是 `--local`，实测 53；完整模式才是 54。现在写成「53 工具（`--local` 模式；完整模式 54）」。

### 七、入口页减半：工具明细搬到 `references/tools.md`

`SKILL.md` 43,263 字节 / 23,133 字符，其中工具表 11,977 字符——**每次对话都整篇加载**，而且已经顶到「单节 12,000 字符」门禁的 23 字符余量内。拆出 `references/tools.md`（逐脚本边界与判据），入口页只留六条**会改变回答**的硬边界 + 两份索引。

结果：**23,133 → 12,986 字符**，单节最大 **12,148 → 4,629**。路由表与 `task-routing.md` 都补了入口（C6 守着，漏一行那页就成了死页）。

### 八、打包与卫生

- 加 `LICENSE`（MIT）+ `NOTICE`（五个第三方 MCP 的许可、三个协议库、`tools/py32` 的 PSF 许可、官方资料的版权归属、AGPL-3.0 的再分发提示）。**之前 zip 里一个许可文件都没有。**
- 包根的 `_probe.py`（调试残留、不在 zip 里，说明「工作目录」与「发布物」已经漂移）挪到 `../tools/_probe_manual_index.py`。
- **没有改** `mcp.json` 的 13 处 `C:/Users/...`：MCP 客户端不对 `command` 做环境变量展开，改成 `%USERPROFILE%` 会把 6 个 server 全弄坏。换机请用 `check_mitsubishi_tools.py` 定位实际路径后手工替换——**宁可留一个要手改的绝对路径，也不要留一个看起来可移植、实际起不来的配置**。
- **第三方 MCP 的「本机状态」表加了时效声明**：`gx3-and-tools.md` 那张表里的「已安装源码 + 独立 `.venv-mcp`」是 2026-11-27 的快照，2026-11-29 复验时 `gxworks-agent` 的 launcher 已经不在（`agent-check` 报 `缺件：python.exe`）。表头改成「本机状态（2026-11-27 记录，非当前）」，并写明「现在能不能用只认 `mitsubishi_mcp_cli.py <x>-tools`」。**和三个协议库是同一条规矩：环境状态由工具输出，文档只引用结果。**

### 验收（本轮实跑，全部通过）

```text
manual_index --list --json        97 本 / pages 14,107 / rows 47,355   ← 口径分开
默认代码页下 --list --json / --help / scan_instructions --help  rc=0
grep 逻辑站号 1024 → 0 处；grep 5511 → ≥3 处且都带公式
package_check（十一项）           PASS
evals/test_mitsubishi_mcp_cli.py  1065 项 OK（含 10 项 C11/W11 判据测试）
tests/run_golden.py               17 项 OK
tests/run_mutation.py             27 项 OK（0 失败 0 跳过）
evals/run_evals.py                30/30
SKILL.md                          43,263 → 23,439 字节（23,133 → 12,986 字符）
```

### 没做的（明确记账，不是忘了）

- **`references/evidence-ledger.md`（631 KB / 9,845 行）没拆**。它按主题拆成 `evidence/*.md` 是对的，但跨文件 `§十四` 这类锚点会被 C2 判红，拆完要重建全部锚点映射——风险大于收益，留待单独一轮。
- **`CHANGELOG.md`（563 KB）没归档**。历史记录不影响回答，只影响仓库体积。
- **`evals/` 没加 30 条对抗集**。现有 30 条是关键词粗筛，不是模型评测；对抗集要真跑模型才有意义，属于另一个量级的投入。
- **description 没压到 200 字符**。它现在 495 字符，远低于常见上限；压到 200 会丢掉大半触发词，把 30 条关键词评测一起打掉。**描述是发现入口，不是上下文成本项。**

### 九、MCP 全栈缺件：从「静默降级」变成「看得见的提示」

收尾复验时按「MCP launcher 还在不在」查了一遍 `../mcp.json`，结果比预期严重：

```text
[W11] mcp.json: MCP server `gx3` 的 launcher 不存在：…/gx3-mcp/.venv/Scripts/python.exe
[W11] mcp.json: MCP server `gxworks3` 的 launcher 不存在：…/GXWorks3Bridge.exe
[W11] mcp.json: MCP server `gxworks-agent` 的 launcher 不存在：…/.venv-mcp/Scripts/python.exe
[W11] mcp.json: MCP server `gxworks2` 的 launcher 不存在：…/gxworks2-mcp/.venv/Scripts/python.exe
[W11] mcp.json: MCP server `multi-plc` 的 launcher 不存在：…/multi-plc-agent/.venv/Scripts/multi-plc-agent.exe
```

**六个 server 里五个缺件**，`~/.workbuddy-ai/mcp-servers/*` 五个目录**全是空的**（只剩目录壳，没有 `.venv`、没有源码）。也就是说：文档说的「已装五个开源 MCP + `gx3-read` 实读」，在这台机器上**此刻全部不可用**。

这也解释了 `scan_library.py` 为什么 23 个工程全报 `[FAIL] 程序 0`——它默认走 MCP 通道，MCP 全没了。而 `review_program.py` / `trace_signal.py` / `gx3_container.py` 照常工作，因为它们走**离线容器通道**（ZIP + 内部 SQLite），不需要 MCP：

```text
工程 练习1.gx3 ｜ CPU FX5U-32MR/ES（UnitId 528）｜ 程序 1 个
审查 练习1.gx3 ｜ 25 条指令 ｜ 4 个梯级 ｜ 14 个软元件 ｜ 来源 MilDB ｜ 无发现
```

**处理方式：不静默、也不判红。**

- 新增 `W11`（**提示级**）：读 `../mcp.json`，凡 `command` 是路径且不在盘上就报一条。裸命令名（`npx` / `python`）不查——靠 PATH 解析，查了必误报。
- **warn 不进退出码**：`code = 1 if any(level != "warn")`。判红会让干净机器永远红，红灯多了就没人看；判绿等于假装没这回事。所以输出里 `PASS` 与 `WARN` 可以同时出现。
- 3 项测试钉住（1062 → **1065**）：缺件必须报、在位不许出声、裸命令名不查。
- `SKILL.md` 验收清单加第 12 条：**回答「能不能读工程」之前先跑一次 `package_check.py`**，有 W11 就说「本机 MCP 没装好，走离线通道」，**不说「已挂载」，也不说「包不能用」**。

> 这条是「静默降级」的典型：能力已经掉了一半，而所有自检全绿——因为自检查的是包内文件，不查「包调用的东西还在不在」。**能力依赖链的末端也必须被观测。**

### 十、五个 MCP 全部重装（2026-11-29 收尾）

第九节查出来的「五个 launcher 缺件」已经**全部补齐**，逐个用 CLI 验过，不靠「应该好了」：

| server | 恢复方式 | 实测 |
|---|---|---|
| `gxworks3`（bridge） | 从留存的 `mcp-servers/gxworks3-mcp-bridge.zip` 解包还原（zip 里带 Release/net10.0-windows 预编译 exe） | `bridge-tools` **7 工具** |
| `gx3` | `git clone LegnA12/gx3-mcp` + `.venv` + `pip install "mcp>=2"` | `gx3-tools` **15 工具** |
| `gxworks2` | `git clone Links2008/gxworks2-mcp` + `.venv` + `pip install ".[ui,native]"`（PyPI 上没有这个包，必须从源码装） | `gxworks2-tools` **51 工具** |
| `gxworks-agent` | `git clone Arienax/gxworks-agent` + `.venv-mcp` + `pip install -r requirements/mcp.txt` | `agent-check` **53 工具**、`agent-smoke` **54 工具** `status=saved` `workbench_required=false` |
| `multi-plc` | `git clone Wayan123/multi-plc-agent` + `.venv` + `pip install .`，再按 `config.example.json` 生成 `config.local.json`（只启用 GX Works2 后端，路径指向 gxworks-agent 的 `.venv-mcp`） | `multiplc-tools` **55 工具** |

端到端验证（这才叫通了）：`scan_library.py --json` → **23 工程 / 29 程序**，`error` 为空——修之前是 23 个 `[FAIL] 程序 0`。

**两个必须记账的差异**：

1. **`multi-plc` 是 55 工具，不是文档写的 52**。0.5.0 这一版上游加了 3 个 `mitsubishi_*` 工具。已改 `MEASURED_MCP_TOOLS["multi-plc"] = {55}` 与三处文档（`SKILL.md`、`gx3-and-tools.md` 表 + 复测段、`tool-limitations.md`）。**C11 当时就报了这条**——因为文档写 52、常量也写 52，它比对的是「文档 vs 常量」，抓不到「常量 vs 现实」。所以常量的注释里写明「只能靠跑出来，要人工复跑更新」。
2. **ST 前端没构建**：`tree-sitter-iec61131-3-st` 上游只发源码，要 C 编译器。`CC=zig cc` 被 setuptools 忽略（它仍调 `cl.exe`，报 `[WinError 2]`）。所以 `optional["gxworks-agent-st-frontend"]` 现在是 **False**，`--self-test-st` 是 `unavailable`——而 2026-11-27 的记录写着 YES。`SKILL.md` 与 `gx3-and-tools.md` 都改成「先跑依赖闸看这一项；前端未构建时连『语法通过』也不能说」。补齐只需装 MSVC Build Tools 后重跑 `pip install -r requirements/mcp.txt`。

> 重装过程中最有用的一条经验：**先看有没有留存物**。`gxworks3-mcp-bridge.zip` 里带着预编译 exe，省掉一次 .NET 构建；`gxworks2-mcp` 在 PyPI 上根本不存在，`pip install gxworks2-mcp` 只会得到 `No matching distribution`，必须 clone 后 `pip install .`。

## [1.117.0] — 2026-11-28

### 改动从哪来

「修完一处扫一遍同类」继续往下：1.113.0 `devices()` → 1.114.0 `interrupts()` → 1.115.0 `latch_tables()` → 1.116.0 `device_scopes()` → 这轮 `instruction_tables()` / `overview()` / `device_radix()`（都是 `--instr` / `--symbol` 的地基）。

这一轮的形状与前几轮不同：**表收进来了、行也都在，但同一个位置有多份定义时只留了最后一份**，以及**把「读到图」当成了「一个勾都没有」**。

### 一、`PLSY` 拿到了 `DPLSY` 的操作数

`PLSY/DPLSY` 同页（`JY997D58701-AA` `text/24001.html`）有**四张**「操作数/数据类型」表：

| 份 | `(s)` 范围 | 数据类型 | `(d)` |
|---|---|---|---|
| 1 | `0～65535` | 无符号BIN16位 | 轴编号 `K1～K4` |
| 2 | `0～65535` | 无符号BIN16位 | 位软元件 `Y0～Y3` |
| 3 | `0～2147483647` | 带符号BIN32位 | 轴编号 `K1～K4` |
| 4 | `0～2147483647` | 带符号BIN32位 | 位软元件 `Y0～Y3` |

`_two_tables()` 在循环里 `operand = [...]` **直接赋值**，于是只剩第 4 份。`--instr PLSY` 因此拿 DPLSY 的 32 位定义当答案——`(s)` 上限从 65535 变成 2147483647，**差 32768 倍**，而屏幕上看不出任何异常。

改成返回列表（`operand_sets` / `soft_sets`），全部份数带出去：文本模式逐份印「第 k/N 份」，JSON 多 `operand_sets` / `device_sets`。老字段 `operands` / `devices` 保留、给第一份。

实测 **12 个块**受影响（`PLSY/DPLSY`、`DSZR/DDSZR`、`DRVI/DDRVI`、`DRVA/DDRVA`、`DVIT/DDVIT`、`PLSV/DPLSV`、`TBL`），丢 **129 行操作数 + 55 行矩阵**。

### 二、3421 行「（全不可用）」全是误读

软元件矩阵的勾是图片（`○` = `iA.gif`、`—` = `i21.gif`），但还有第三种格 **`[图]`**。全库实测：**1183 行是 `○`、3421 行是 `[图]`，没有一行混着**。

旧代码只收含 `○` 的格，`[图]` 行于是 `cats` 为空，输出印「（全不可用）」——`--instr PLSY` 的 `(s)(n)(d)` 三行全是这样。**把「我没读到」当成否定证据**，和 `--latch` 里「格是图 ≠ 不锁存」是同一个坑。

`_device_matrix()` 现在多返回 `figure`，输出改成「这一份的操作数行手册印的是图，勾选读不到——**别当成「全不可用」**」；整份都是图时收成一句。

### 三、`指令符号` 不在第一列，整张表消失

`overview()` 要求 `"指令符号" in head[0]`。iQ-L 模块专用指令篇 `SH082228CHN-C` `text/03003.html` 的表头是 `对象站 / 指令符号 / 处理内容 / 参阅章节`——前面多一列「对象站」，18 行（`G.RIRD`、`GP.RIRD`、`G.RIWT`…）整张丢掉，`--instr G.RIRD` 在那本手册上答「没有以它分节的指令」。

全库 **6579 → 6597 行**（+18，1 张表）。现在按子串找列、符号从那一列取。

### 四、判列用子串、取列用精确（同类收尾）

`device_radix()` 判列走 `_head_has()`（子串）、取列却是 `head.index("符号")`（精确）——表头一写成 `符号 *1`，判列通过、取列 `ValueError`。这与 1.116.0 在 `device_scopes()` 修的是同一处形状，这次抽成 `_radix_rows(grid)`，判列取列都走子串，并可用假表头单测。

### 规模

| 指标 | 1.116.0 | 1.117.0 |
|---|---|---|
| 一览表行数 | 6579 | **6597** |
| 多份定义的块 | 只印最后 1 份 | **全部印**（12 块，+129 行操作数 +55 行矩阵） |
| 印成「全不可用」的图行 | 3421 | **0** |
| `--instr` 墙钟 | 0.79s | 0.80s |

### 用例

**1048 → 1055 项**。新增 7 条，**全部在 1.116.0 包上验红**（3 ERROR：`_two_tables` 返回值元数变了、`operand_sets` 不存在、`_radix_rows` 不存在；4 FAIL）：

| 用例 | 挡的是 |
|---|---|
| `test_two_operand_tables_in_one_block_are_both_kept` | 只留最后一份 |
| `test_matrix_row_of_figure_is_flagged_not_empty` | `[图]` 当成空 |
| `test_radix_table_header_with_footnote_is_still_read` | 判列/取列两套口径 |
| `test_every_operand_table_of_a_block_is_printed` | `--instr PLSY` 只印 1/4 |
| `test_json_keeps_every_operand_table` | JSON 丢 `operand_sets` |
| `test_matrix_row_printed_as_figure_is_not_called_unavailable` | 「（全不可用）」 |
| `test_overview_keeps_table_whose_symbol_column_is_not_first` | 符号不在第一列 |

改 4 条老用例（形状变了）：`_two_tables` 两处解包、`_device_matrix` 两处断言。另有一条**没改代码却红了**的用例——`test_overview_prefilter_does_not_drop_any_row` 里复制了一份 `overview()` 当「不过滤的参照实现」，主实现改了列判据、参照没改，于是两边行数不一致（157 vs 139）。**复制实现当参照就会漂**，这次是被这条用例自己抓到的。

## [1.116.0] — 2026-11-28

### 改动从哪来

接着「修完一处扫一遍同类」。1.113.0 `devices()`、1.114.0 `interrupts()`、1.115.0 `latch_tables()`，这轮轮到 `device_scopes()`（`--range`）。

这次四种缺陷都不是「表丢了」，而是**数字没取到、取错了、或者取到了但没告诉读者它有前提**。全库使用范围表 **15 张 / 8 本 / 233 行**，改前有 **8 行 `low is None`**——行在、格里的字也在，就是判不出上下限。

### 一、列头 `使用范围 *1` 的脚注，一条都没收

iQ-R 那几张表的列头写着 `使用范围 *1`，脚注 `*1` 是：

> 是 R120CPU 中安装扩展 SRAM 卡盒(16M字节)(NZ2MC-16MBS)时的最大点数。根据所使用的
> CPU 模块的机型、扩展 SRAM 卡盒的使用有无以及类型，而点数有所不同。

**那不是任何机型的通用上限**，是「装了扩展 SRAM 卡盒的 R120」的上限。不收的话，`--range D1000` 会拿它去答「在范围内」，而用户手上可能只是一台没装卡盒的 R08——**答案对了，前提错了**。

脚注挂在**列头**上，所以它对该列每一行都生效（不是某一行有前提）。现在 `notes` = 列头标记（对整列）+ 行格自己的标记，行行带着，文本模式跟行印，末尾再补一句「结论只在那条脚注的前提下成立」。全库 **148/233 行**带脚注。

### 二、前缀贪婪：只要十六进制数值以 `A`–`F` 开头就必然踩到

`^([A-Za-z\\]+)([0-9A-F]+)$` 里前缀是贪婪的，`BD69FFF` 被切成 `BD` + `69FFF`——`BD` 不是软元件族，于是整格判「取不到」。iQ-L 一本手册 4 行全中（`text/28001.html`）：

| 原文 | 贪婪切法 | 正确切法 |
|---|---|---|
| `B0～BD69FFF` | `BD` + `69FFF` | `B` + `D69FFF` |
| `SB0～SBD69FFF` | `SBD` + `69FFF` | `SB` + `D69FFF` |
| `W0～WD69FF` | `WD` + `69FF` | `W` + `D69FF` |
| `SW～SWD69FF` | `SWD` + `69FF` | `SW` + `D69FF` |

改法是拿**这张表 `符号` 列里真实出现的族**做前缀候选、长的先试，切完再验「剩下的全是十六进制数字」；候选都不通才退回老正则（那时表里没有这个族，贪不贪婪都无所谓）。

**症状是「上限明明写在纸上，工具却说判不了」**：`--range B50000000 --series iQ-L` 以前答「这本手册没给 `B` 的进制」——真正的毛病在切分，跟进制无关。

### 三、下界写裸符号：按 `0` 比，但必须标「推断」

五本手册把 `SW0～SW9A61FF` 写成 `SW～SW9A61FF`（下界的 `0` 没印）。以前的判据是「判成取不到，不许替它补一个 0」——谨慎是对的，但**把手册写清楚了的东西也一起丢掉了**。

依据不是「编号都从 0 起」的常识，是**手册自己的写法**：

| 手册 | 页 | 写法 |
|---|---|---|
| `SH082504CHN-B` | `text/11000.html` | `SW0～SW5A49FF` |
| `SH082504CHN-B` | `text/22001.html` | `SW～SW5A49FF` |

同族、同上限、两种写法，同一本书里各出现一次。所以按 `SW0` 比，并在输出里标「这是推断，不是手册原文」。**上界写裸符号（`SW～SW`）没有意义，仍判取不到**——不补 0。

### 四、判列用子串、取列却用精确匹配

判列早就改成 `_head_has()`（子串，因为表头带 `*1`），但紧接着 `head.index("符号")` 是**精确**匹配。表头一旦写成 `符号 *1`，判列通过、取列 `ValueError` 崩栈。同一件事两套口径，必错一处——现在取列也走子串。

### 规模

| 指标 | 1.115.0 | 1.116.0 |
|---|---|---|
| 使用范围表 / 手册 | 15 / 8 | 15 / 8（不变） |
| 行数 | 233 | 233（不变） |
| `low is None` 的行 | **8** | **0** |
| 标「裸下界」的行 | — | 5 |
| 带脚注的行 | 0 | **148** |

`--range` 墙钟无明显变化（只多扫一遍脚注段）。

### 用例

**1044 → 1048 项**。新增 4 条，**全部在 1.115.0 上验红**（1 ERROR：`_scope_cell` 不接受 `symbols`；3 FAIL）：

| 用例 | 挡的是 |
|---|---|
| `test_hex_value_starting_with_a_letter_is_not_split_as_a_prefix` | `BD69FFF` 被切成 `BD`+`69FFF` |
| `test_bare_lower_bound_is_read_as_zero_and_says_so` | 裸下界、裸上界混为一谈 |
| `test_iql_hex_upper_bound_starting_with_a_letter_is_comparable` | 上限在纸上却答「判不了」 |
| `test_column_head_footnote_reaches_the_screen` | 条件性上限没到屏幕 |

另改 1 条老用例：`test_scope_cell_accepts_the_four_ways_the_manual_writes_it` 原来断言 `_scope_cell("SW～SW9A61FF") is None`——那正是被修掉的旧行为。**保留意图、改断言**（`SW～SW` 仍为 `None`），docstring 写清为什么变。

## [1.115.0] — 2026-11-28

### 改动从哪来

接着「修完一处扫一遍同类」。1.113.0 修 `devices()`、1.114.0 修 `interrupts()`，这轮往下走是 `latch_tables()`（`--latch`）。

这次不是「表被整张跳过」，而是**表收进来了、行悄悄少一行**：iQ-R/iQ-L/MX 七本手册的 `文件寄存器(R、ZR)` 那一行，1.114.0 及以前**一直是丢的**。表 10 行、解析 9 行，差的那一行没有报错、没有日志。

### 一、一格两族写在同一个括号里

`_latch_rows()` 取软元件族用的是 `re.findall(r"[（(]([A-Z]{1,3})[)）]", 格)`——只认「括号里是一串纯字母」。

手册里两种写法：

| 写法 | 例子 | 旧正则 |
|---|---|---|
| 括号外按 `/` 分开、各带一个括号 | `定时器(T)/累计定时器(ST)` | 认，得 `[T, ST]` |
| **一个括号里按 `、` 分开** | `文件寄存器(R、ZR)` | **不认，整行丢** |

改成 `_latch_devices()`：先按括号取出每一段，再按 `、`/`,`/`/` 切词，只留 `^[A-Z]{1,3}$` 的。括号里是中文句子的（`(将设置的点数部分全部锁存。)`）照旧挡掉——放宽判据不能把噪声也放进来，有用例守着。

**症状不是报错，是答非所问**：`--latch ZR` 会说「这几本手册没有出厂默认范围表」，读者以为手册没提 `ZR`；实际它写着 `仅锁存(2)`、`设置点数`。

### 二、「只写设置方法」的表，行信息整批被丢

扫描时 `has_range == False` 的表只往 `without` 里记一个书名，**行一条都没留下**。于是 `--latch M --series iQ-R` 只答「这几本手册没有出厂默认范围表」，用户读完不知道 `M` 到底能不能锁存。

那几张表的标题就是「**可锁存的软元件**」——在里面就是可锁存，只是没有出厂默认范围。现在新增 `method_rows`：按族匹配，印「格原文 + 锁存类型 + 设置方法」，再补一句「『可锁存』不等于『默认锁存』」。整表视图末尾也加了「只写设置方法的 7 张表里可锁存的族」，按锁存类型分组：

```
可锁存的族（锁存(1)或锁存(2)）：M、B、F、V、T、LT、ST、LST、C、LC、D、W
可锁存的族（仅锁存(2)）：L、R、ZR
```

七本手册的行逐字相同，按 `(device, kind, how)` 合并后只印一次 + 并列出处。

### 三、同一个 `X0`，换个系列换个答案和退出码

`no_family` 只在「扫到了带范围列的表」时才成立。iQ-R 只有设置方法表，于是落到 `no_default`：

| 命令 | 1.114.0 | 现在 |
|---|---|---|
| `--latch X0 --series iQ-F` | 「这一族」退 **1** | 「这一族」退 1 |
| `--latch X0 --series iQ-R` | 「没有出厂默认范围表」退 **0** | 「这一族」退 1 |

`X0` 在两边都不在表里，答案该一样。判序改成四步：`ranges` → `method` → `no_family` → `nothing`，`known`（表里有的族）也从**所有**表里取——以前只从带范围列的表取，iQ-R 单独查时「表里有的族」是空的。

### 四、锁存表的脚注，一条都没收

`文件寄存器(R) *1` 的 `*1` 写「**仅在使用选项电池时可锁存**」——推翻性的。不收脚注，`--latch R` 只印 `[图] 取不到`，读者会以为「这一格手册没画清楚」，而真相是「没电池就不锁存」。

补了 `notes`，顺带修了一个更隐蔽的问题：**页级 `_footnotes()` 按标记做键，同页两个 `*1` 后一个覆盖前一个**。`SH081316CHN-S` 的 `text/1C000.html` 上第一个 `*1` 属于锁存表（「全部程序中使用通用的文件寄存器…指定的范围以外将被清零」），第二个属于后面「锁存间隔设置」一节——页级字典留下的正是**后一个**，印出来跟锁存表无关。

新增 `_table_footnotes(raw, end)`：只取「表尾之后、下一张表之前」那一段。有单元用例钉住「页级口径拿到的是错的那个」。

### 规模

| 指标 | 1.114.0 | 1.115.0 |
|---|---|---|
| 锁存行数 | 92 | **99**（+7） |
| 带脚注的行 | 0 | **9** |
| 有表的手册 / 张数 | 8 / 10 | 8 / 10（不变） |

`--latch` 墙钟无明显变化（锁存表全库只有 10 张）。

### 用例

**1039 → 1044 项**。新增 5 条，**全部在 1.114.0 上验红**（1 ERROR：`_table_footnotes` 不存在；4 FAIL）：

| 用例 | 挡的是 |
|---|---|
| `test_two_families_inside_one_paren_are_both_kept` | `(R、ZR)` 一格两族 |
| `test_table_footnote_is_scoped_not_page_level` | 页级脚注配错表 |
| `test_iqr_lists_r_and_zr_as_latchable` | `ZR` 答「没有这一族」 |
| `test_latch_footnote_reaches_the_screen` | 推翻性脚注没到屏幕 |
| `test_unknown_family_answers_the_same_in_every_series` | 同一事实两种答案两种退出码 |

另改 2 条老用例（`test_iqr_says_there_is_no_default`、`test_whole_table_exit_code_does_not_depend_on_format`）：它们断言的正是被修掉的旧行为（只印书名、`outcome == "no_default"`），**保留意图、改断言**，并在文档字符串里写清为什么变。`outcome` 从 `no_default` 改名 `method`——那几张表不是「什么都没有」，是「有表、只有设置方法」。

---

## [1.114.0] — 2026-11-28

### 改动从哪来

接着「修完一处扫一遍同类」。1.113.0 把 `devices()` 的四处病修完了，按 `Catalog` 的 19 个取表方法往下走，下一个是 `interrupts()`——它比 `devices()` 还窄，**四种列结构只认一种**。

一量：`--interrupt` 原来只覆盖 **6 本手册、5 种内容、169 行**，现在 **8 本、8 种、268 行**。而且 `SH082635CHN-E`／`SH082642CHN-D` 这两本 MX 控制器手册**整本 0 行**——表就印在 `text/1B00C.html` 和 `text/16004.html` 上。

### 一、`优先度` 与 `优先顺序` 不再是「必须两列都在」

旧代码要求表头同时有 `优先度` 与 `优先顺序` 才认。`SH082635CHN-E`／`SH082642CHN-D` 的表头是：

```
中断指针编号 ¦ 中断原因 ¦ 中断原因 ¦ 默认优先度
```

**只有默认优先度，没有顺序**——29 行 + 23 行共 **52 行**整张被丢。现在只要有一列就收，缺的那一列印 `—`（不是「本表未列」：那是「两列都没有」的说法，会被读成「手册没规定」）。

### 二、编号列不再固定取第一列

旧代码 `code = row[0]`。两种表因此全丢：

| 表头 | 编号在第几列 | 丢的行 |
|---|---|---|
| `输入信号 ¦ 中断指针 ¦ 中断优先度 ¦ 中断优先顺序` | 第 2 列 | `SH082170CHN-H` `22000` 的 16 行 |
| `中断原因 ¦ 中断指针编号 ¦ 内容` | 第 2 列 | `SH082635CHN-E`／`SH082642CHN-D` `16004` 的反查表 |

改成按表头找「含 `中断指针` 的那一列」，位置不限。`中断指针编号` 也含这三个字，所以反查表能进——**但旧代码即使让表进了，`row[0]` 也永远匹配不上 `^I\d+$`**。

### 三、「原因→编号段」反查表整类不收

`中断原因 ¦ 中断指针编号 ¦ 内容` 是**反着查**的：给原因，问落在哪些号上。这一类和「逐号一览」在结构上是一回事（都有编号列），但旧代码还额外要求 `中断原因` 在**第一列**——反查表的 `中断原因` 确实在第一列，编号却在第二列，所以两条要求同时踩中。

放开后这两本从 **0 行变成 37 / 32 行**，`I0` 在它们里面同时有逐号行（优先度 `20`／`32`）和按段说明（`I0～I15 内置输入中断`）。

### 四、查单个号时，组里每一行都要印

旧代码取 `group["rows"][0]`。`06008.html` 上既有一张逐号表（`I0` 优先度 `1～3`、顺序 `1`），也有一张按段说明表（`I0～I15`）——两种说法并进一组，第二种整段消失。

**这和 1.112.0 在 `--error` 上踩的是同一个 `rows[0]` 的坑**，隔了两个版本又出现一次。现在逐行印、每行带自己的页码与系列，逐号那一行排在前面。

抬头里的**系列名不能省**：`I2` 在 iQ-R 与 FX5 上不是一回事，少了「｜ MELSEC iQ-R」，用户会把这一行当成 FX5 的。这一条是被用例 `test_interrupt_disable_bit_is_not_applied_to_other_families` 挡下来的——改完逐行打印时抬头丢了系列，红了。

### 规模与代价

| 指标 | 1.113.0 | 1.114.0 | |
|---|---|---|---|
| 行数 | 169 | **268** | +99（+58.6%） |
| 有表的手册 | 6 本 | **8 本** | +`SH082635CHN-E`／`SH082642CHN-D` |
| 不同内容 | 5 种 | **8 种** | |
| 涉及页 | — | **12 页** | |
| `--interrupt` 墙钟 | 0.91s | **0.97s** | +6% |

**「逐字段相同」的结论只对「被收进来的那些字段」成立**。`SH082489CHN-H` 与 `SH082494CHN-F` 在 1.113.0 被并成一组，收了 `说明` 列之后才发现差一个「之」字（`是模块之间同步功能中…` vs `是模块间同步功能中…`）。少收一列就会把不同的表说成相同。

### 用例

**1033 → 1039 项**。新增 5 条，**全部在 1.113.0 上验红**（5 条 `FAIL`）：

| 用例 | 挡的是 |
|---|---|
| `test_interrupt_table_without_order_column_keeps_its_priority` | 只有优先度的表被丢 |
| `test_interrupt_code_in_second_column_is_reachable` | 编号在第二列 |
| `test_interrupt_reason_to_number_table_is_not_dropped` | 反查表整本 0 行 |
| `test_interrupt_two_tables_on_one_page_are_both_printed` | `rows[0]` 只印第一种说法 |
| `test_interrupt_single_code_prints_every_row_with_its_series` | 抬头丢系列 |

写新用例时自己写错了两处，都改掉了：① 断言 `优先度/顺序：本表未列` 不该出现在多表查询里——同一本书的按段说明表本来两列都没有；② 断言「16004 有 5 行」——实际 4 行，改成 `assertGreaterEqual` 并去掉写死数字。

---

## [1.113.0] — 2026-11-28

### 改动从哪来

用户反复强调的那条工作法：**修完一处扫一遍同类**。1.111.0 修的是 `error_codes()`「判据过窄静默漏表」，1.112.0 修的是同一个函数里的「只印第一种说法」。这轮把 `Catalog` 的 **19 个取表方法全过一遍**，找同一种病。

一量就发现 `devices()` 病得比 `error_codes()` 还重：**`--device SD6280` 答「本机设备表里没有这一行」，而那一行就印在 FX5 应用篇 `text/2C013.html` 里**。

### 一、编号列的表头不必含「编号」二字

`_device_table()` 用 `"编号" in 表头` 找编号列。FX5 应用篇 `text/2C013.html` 那张 **260 行**特殊寄存器表的列头写的是 `特殊寄存器 CH1、CH2、CH3、CH4`——整张表被判「不是设备表」，`SD6280`／`SD6640`／`SD6642` 一族全部查不到。

改成 `_code_column()`：认前缀（`编号`／`特殊继电器`／`特殊寄存器`／`特殊软元件`／`软元件`）与后缀（`SM编号`／`SD编号`／`SM/SD编号`／`软元件编号`）。

**日/英版故意不收**：`番号`／`No.`／`特殊リレー`／`Special relay` 一律不认。本机 FX5 手册的中/日/英三版（`JY997D58701-AA` / `JY997D54301-AA` / `JY997D55401-AC`）同一张表逐行对应，收了只会把同一行印三遍——实测日文版仅这一处就 559 + 260 + 188 + 143 + 46 + 44 + 36 + 15×2 + 12 + 11 + 7×2 = 1603 行重复。

### 二、第三种表结构：只有编号和名称（或内容）

`_device_table()` 要 `内容` + `R/W` + 型号列，`_register_table()` 要 `内容` + `设置侧`/`详细内容`。手册里还有一大批表**只有 `编号 + 名称`**（`SM编号 ¦ 名称`、`特殊继电器 ¦ 名称`）或**只有 `编号 + 内容`**（`特殊继电器/特殊寄存器 ¦ 内容`）。这两类以前整张表被丢，`--device` 对它们一律答「没有这一行」。

实测漏掉的是逐号一览，不是零碎提示——iQ-R 的时钟继电器（`SM400` 始终 ON、`SD412` 1 秒计数器）、SFC 相关继电器（`SM315`～`SM322`）、存储器复制（`SM1653`～`SM1655`）都只印在这种两列表里。

新增 `_device_brief_table()`，`shape: "brief"`。两个挡板：

| 挡板 | 挡的是 |
|---|---|
| **编号列必须唯一**（`_code_only_columns` 长度 1，按数据格算不按表头） | `名称 ¦ 连接位置 ¦ 特殊继电器/特殊寄存器 ×4` 那种矩阵表——一列功能名、四列通道，格子里全是 SM 编号，回答的是「某功能在某通道是哪个 SM」 |
| **必须有名称或内容列** | `特殊继电器 ¦ 功能 ¦ HCMOV/DHCMOV指令对应 ×2` 那种支持矩阵，既没名称也没内容 |

`support`/`rw` 留空是**表里没这一列**，不是「不支持」——文本模式也不印 `读写：?`（那会被读成「查不出来」），只在混排时标一句「这张表只印了编号和名称」。

### 三、同一本手册里同一个编号的两种说法，现在两段都印

这一条是被上面两处改动**顶出来的**：`SM8000` 在 `text/15002.html`（系统时钟表）写「始终ON」，在 `text/2B011.html`（FX兼容区域一览）写「RUN监视、常开触点，OFF：STOP时 ON：RUN时」。

**这不是措辞不同，是行为不同**——一个是常 ON，一个是只在 RUN 时 ON。只读第一段就会按常 ON 写程序。原来 `_device_group_report()` 只管跨手册，单本内的差异直接跳过。

新增 `_device_same_book_variants()`：同一本手册里同一个编号出现两种名称时点明两段页码。全库实测 **145 个编号**有这种情况，其中 `SM6300、SM6340、SM6380、SM6420` 那种是**一格挂四号对应三种功能**（A/D 转换完成 / D/A 允许 / 温度转换完成），不是矛盾——两种都照原样印、都点出来，**不替手册裁决哪个对**。

### 四、`_device_pages()` 与解析器用同一套判据

`--search` 靠 `_device_pages()` 判断「这一段是不是一览表里的一行」，据此给 `--device <编号>` 的指路。它原来只按 `支持的CPU模块` / `设置侧` 两个 SQL 标志列筛——和 `devices()` 的老预筛是同一套，所以两列表一放开，它就漏页（`--search` 不说「用 --device 查」）。

改成同一个 `_DEVICE_MARK` + 两个中文标志列。SQL LIKE 版本实测 **1.64s**（10 个 LIKE 子句），Python 正则版 **0.61s**，选后者。

### 规模与代价

| 指标 | 1.112.0 | 1.113.0 | |
|---|---|---|---|
| 设备表行数 | 4531 | **5517** | +986（+21.8%） |
| 其中 SM / SD | 1748 / 2783 | **2205 / 3312** | |
| 区间写法行数 | 471 | **480** | |
| 覆盖手册 | 9 本 | **10 本** | 新增 `JY997D58901-Y`（FX5 指令篇） |
| 解析出的页 | 304 | **390** | |
| `devices()` 进程内 | 0.97s | **1.34s** | +38% |
| `--device-list SM` 墙钟 | — | **1.39s** | |

代价全在 `_grid`：页面级预筛从 396 页放宽到 1148 页（`_DEVICE_MARK` 精确匹配表头单元格，不是全文搜「软元件」——后者 4933 页、27590 张表、3.4 秒）。加了二道筛 `_DEVICE_CODE_CELL`（表体里至少有一个 `>SM400<` 这样的纯编号格），`_grid` 从 6479 张表降到 743 张、0.64s → 0.22s，**解析出的行数一模一样**。比「只看表头两行」安全：表头前面多挂一行标题的也保得住。

### 用例

**1025 → 1033 项**。新增 8 条，其中 6 条在 1.112.0 上验红（2 条 `AttributeError`：`_code_column`／`_code_only_columns` 不存在；4 条 `FAIL`），另 2 条是守门用例（矩阵表不收、页表与预筛同源）——改前本来就该绿。

顺带把两条老用例的**写死数字**改成现算：`test_text_header_uses_total_and_adds_note` 原来断言「共 1748 行」，表结构一放开必然过期，而过期的断言只会被改成新数字、守不住任何东西。

### 修正的过期数字

`4531`／`471`／`1748`／`2783` 在 `scripts/README.md`、`references/evidence-ledger.md` §117、`references/pitfalls.md` 265/224 条里都写死了，全部更新。§99 的性能对照表（0.87s / 4531 行 / 304 页）**保留原样**——那是 1.99.x 当时的实测记录，改了就成编的。

---

## [1.112.0] — 2026-11-28

### 改动从哪来

1.111.0 收尾时自己列了四条「未解决」，第一条是「`--error` 同书同码多行在 JSON 里会全返回、文本模式只印第一行」——就在上一轮刚改过的函数里，先量它到底丢了多少信息。

### 一、同一本手册里同一个码的第二种说法，原来直接消失

`--error` 的文本分支取的是 `row = group["rows"][0]`。分组是按「整本书的结果」做的，所以**同一本书里同一个码有两种说法时，只印第一种，第二种没有任何提示地消失**。

实测全库有 **51 组**这种情况，其中有些是两件完全不同的事：

| 手册 | 代码 | 说法 A | 说法 B |
|---|---|---|---|
| `SH081316CHN-S` | `4110H` | CPU模块相关出错（复位后重试） | 在线模块更换出错（断电后换模块） |
| `SH081316CHN-S` | `4202H` | 在线模块更换功能出错 | 在线模块更换出错 |
| `JY997D58701-AA` | `1A7[图]H` | 比例缩放上下限值设置错误 | 标度上下限值设置错误 |

文本输出就是用户看到的全部，丢掉就是答少了。现在**逐种都印**，第二种起标「同一本手册里的另一种说法（页码）」；组内按 `(name, cause, fix)` 去重，逐字段相同的仍只印一份。

### 二、`count` 与文本块数对不上，补 `shown`

修完上一条后暴露了老问题：`--json` 的 `count` 是**原始行数**，文本印的是**去重后的说法数**，两个数不一样：

| 代码 | `count` | 文本块数 |
|---|---|---|
| `0000H` | 5 | 1 |
| `4110H` | 9 | 7 |
| `1080H` | 9 | 9 |

只给 `count` 会让人以为印漏了。按全库既有约定（`--device` / `--instr` 早就是 `count` + `shown`）补一个 `shown`，**恒等于文本印出的块数**，有用例守着。

### 三、先确认不会输出爆炸

同一本书里「3 种以上说法」的组有 11 个，最多的一组 35 种——但那些是 `SH082710CHN-B` 里 `41H(扫描器) 51H(适配器)` 这种**一格塞多个码**的行，`_norm_code` 归一不出纯十六进制，`--error` 根本命中不到。把「能被 `--error` 命中」作为条件再量一遍：**可命中码里没有任何一个超过 2 种说法**。所以最坏情况就是多印一块。

### 四、门禁

- 新增 2 条用例：`test_same_book_two_meanings_are_both_printed`（`4110H` 两种说法都要出现）、`test_json_shown_equals_printed_blocks`（`shown` 必须等于文本块数，且 `0000H` 的 `count > shown`）。
- 回归 **1023 → 1025 项**。改前代码（安装副本 1.111.0）上实跑 **2 红**（`failures=1`：第二种说法没印；`errors=1`：JSON 里没有 `shown`）。

## [1.111.0] — 2026-11-28

### 改动从哪来

这一轮不是「找新功能」，是**通读全包找「代码做的比文档少」的地方**。从社区帖子里挑了两个高频场景去核：FX5U 下载/上载报错、MC 协议帧格式。核第一个时撞上了本轮最大的洞。

### 一、`--error` 漏掉 5 张「错误代码一览」主表（+349 个代码查得到）

`Catalog.error_codes()` 的取表条件里有一条「**必须有名称列**」：

```python
at_name = next((i for i, h in enumerate(head) if "名称" in h), None)
if at_name is None or at_cause is None or at_fix is None:
    continue
```

而手册里最全的那几张表，表头是 **3 列、没有名称列**——名称折进了「异常内容和原因」：

```
['错误代码', '异常内容和原因', '处理方法']
```

于是它们被**静默跳过**：不报错、不提示，只是答案少了一截。被跳过的五张全是主表：

| 手册 | 页 | 行数 | 内容 |
|---|---|---|---|
| `SH082635CHN-E` | `6B005` | **258** | 通过自诊断以外检测出的错误代码(C000H～DFFFH) |
| `SH082642CHN-D` | `61004` | **241** | 同上 |
| `SH082170CHN-H` | `2D003` | **123** | 同上(C000H～CFFFH) |
| `SH081322CHN-V` | `1800B` | **108** | 数据库访问指令中发生的出错代码一览 |
| `SH082172CHN-C` | `1800B` | **106** | 同上 |

**现场后果**：`--error C051`（SLMP 结束代码）只答得出两行「名称：[图]」加一行「以太网通信异常」，而这三本手册里写着完整的原因和「应修改读取/写入点数后再次发送」。

**修法**：名称列从「必须」改成「可选」，没有名称列时**按行数收**。阈值不是拍的——实测这类表的行数是 `258/241/123/108/106/21/20/19…`，**21 与 106 之间有 5 倍断档**，`_ERROR_MAIN_MIN_ROWS = 50` 落在空档里。放开三列后最容易出的事是「顺手全收」，那会让 `--error 1080` 返回几十条重复；`BCNP59990343-H`（这类表最大 15 行）仍该是 0 行，有用例钉住。

| 量 | 修前 | 修后 |
|---|---|---|
| 收到的主表 | 42 张 | **47 张** |
| 行数 | 6,570 | **7,406** |
| 不同代码 | 2,064 | **2,413（+349，+16.9%）** |

### 二、图格的 `alt` 是手册标题，别当名称印

修完上面那条，`--error C051` 里那行变成：

```
名称：[图] MELSEC iQ-R 以太网用户手册(应用篇)
```

`_cell` 遇到 `<img>` 会拼 `[图]` + `alt`，而这些手册的 `alt` 就是**手册标题**。看起来像答案，其实一个字的信息都没有——更糟的是它会让「同一代码多种说法」的汇总把书名当成一种「说法」。新增 `_strip_fig_alt()`：只剥开头的 `[图]` 后面那串，中间出现的 `[图]` 不动。现在印的是：

```
名称：[图]（这一格印成图，文字版取不到——回原页看）
```

### 三、文档把「工具能查多少」写成了「库里有多少」

`error-codes.md` / `manual-library.md` / `scripts/README.md` 三处都写着：

> FX5 应用篇这张主表实测 **504 行**，全库（97 本手册）共 **6570 行**。

两个数各错一半，而且是同一个错法——**把某个口径的数说成了另一个口径**：

| 原话 | 实况 |
|---|---|
| 「FX5 应用篇这张主表 504 行」 | `2D005` 那一**页**有 **9 张**表、合计 504 行；其中带「处理方法」的 7 张共 226 行，`--error` 收的才是这些 |
| 「全库共 6570 行」 | 那是**工具收到**的行数。库里这类表共 **410 张 / 8,487 行** |

「全库共 6570 行」读起来像「手册里只有 6570 行错误代码」，下一轮算覆盖率就会拿错的分母。三处都改成三个口径并列（那一页 / 库里共有 / 工具收到），并明写主语。

### 四、`3E`/`4E` 与二进制/ASCII 是两个维度

社区（CSDN）流传「3E 帧使用二进制编码，4E 帧使用 ASCII 编码」。手册不是这么说的——`BCNP59990361-N` `03007` 把两者分成两个参数：

> 通信数据代码 位 ON、OFF 设置使用的通信代码。•OFF: **二进制代码** •ON: **ASCII代码**

`3E`/`4E` 是**帧格式**（按 CPU 家族与报文头：QnA 兼容用 3E，iQ-R 起用 4E），二进制/ASCII 是「通信数据代码」。照着那句流传的话选帧会选错——3E 照样能用 ASCII。`communication.md` 补了一段把两个维度分开，并写清「选帧看 CPU 家族，选编码看通信数据代码」。

### 五、门禁

- 新增 4 条用例：`test_three_column_master_table_is_collected`（三列主表必须收、名称不许编）、`test_nameless_small_table_is_still_dropped`（放开三列后小表仍挡在外面）、`test_figure_cell_keeps_marker_drops_book_title`（只留 `[图]`）、`test_error_main_threshold_sits_in_the_measured_gap`（阈值必须落在 21–106 空档里，贴着哪一侧都错）。
- 回归 **1019 → 1023 项**。改前代码（安装副本 1.110.0）上实跑 **3 红**（`failures=2`：三列主表收不到、`[图]` 后面还挂着书名；`errors=1`：`_ERROR_MAIN_MIN_ROWS` 不存在）+ **1 绿**（小表守卫，本来就该绿）。
- 既有 `test_error_codes_reads_fx5_master_table` 断言「一个代码在主表里只该出现一次」——实测 `JY997D58701-AA` 不在那五本里，`1080H` 仍是一行，未被破坏。

## [1.110.0] — 2026-11-28

### 改动从哪来

1.109.0 的结论是「iQ-R/iQ-L/MX 那 7 本没有『符号→进制』表，所以 `--range` 在那几本上只能给原文」。这一轮先把这句话本身查了一遍：在 97 本手册里搜 `16进制数` / `8进制` / `10进制数` / `二进制`，命中全是别的语境（数值表示、指令操作数），**确认没有第二张进制表**——原判断没错。

但「没有进制表」不等于「判不了」。iQ-R 的 `1A001` 那张 18 行表里，有两个族的上限**数值相等、写法不同**：

| 十六进制族 | 十进制族 | 验算 |
|---|---|---|
| `B0～B9A61FFF` | `M0～M161882111` | `0x9A61FFF` = **161,882,111** |
| `W0～W9A61FF` | `D0～D10117631` | `0x9A61FF` = **10,117,631** |

位软元件 `B` 与字软元件 `W` 共用同一块容量，手册只是把同一个上限换了个写法印两遍。这是**手册内部的交叉校验**——比外部推测硬，比「看起来像」硬得多。FX5 的 `08003` 同样成立（`B0～B7FFF` ↔ `M0～M32767` = 32,767）。

### 一、第三种进制依据：`same_table_twin`

`_scope_twins(rows)` 在**同一张表内**找「上限数值相等、一边带 `A`–`F`、一边全数字」的配对，返回 `{十进制族: 十六进制族}`；`_scope_radix()` 多收一个 `twin` 参数，命中时给 `radix=10, basis="same_table_twin"`。

判定顺序没变，仍然是**先看手册表、再看字母、最后看对照组**：

| 依据 | 强度 | 说明 |
|---|---|---|
| `manual` | 确认 | FX5 `06000` 的「标记」列 |
| `hex_letter` | 推断 | 范围原文出现 `A`–`F` |
| `same_table_twin` | **推断** | 同表内有上限同值的十六进制族 |
| 无 | 判不了 | 三条都不沾 |

### 二、真正变了的只有 `M` 和 `D`

**这条必须写准**：不是「六个族全部从判不了变成能判」。实测 iQ-R `1A001` 逐族过一遍：

| 族 | 依据 | 变了吗 |
|---|---|---|
| `B` `SB` `W` `SW` | `hex_letter`（`9A61FFF` / `9A61FF` 带字母） | 没变，本来就判得了 |
| `M` | `same_table_twin` ← `B` | **变了** |
| `D` | `same_table_twin` ← `W` | **变了** |
| `SA\M` `SA\D` | `same_table_twin` ← `SA\B` / `SA\W` | **变了**（3 张表里有） |
| `T` `ST` `LT` `LST` `C` `LC` `F` `V` `S` `L` | 无 | 仍判不了 |
| `SW` | 无 | 仍判不了（手册漏了低位 `SW0`，取不到上限） |

`T0～T8993439` 这种**孤零零一个数**没有对照组，照旧只给原文。

### 三、对照组只在同一张表内找

跨表拼是错的：`08003` 的 `M0～M32767` 与 `1A001` 的 `M0～M161882111` 是两台机器，拿 `1A001` 的 `B` 去证 `08003` 的 `M` 会把 32,767 读成 1.6 亿。所以 `_scope_twins()` 的入参是**一张表的 rows**，不是全库。

同理，**全数字族之间不能互为对照组**：两个都不知道进制的数摆在一起，谁也不是谁的证据。配对的一边必须带 `A`–`F`。

### 四、全库对账

| 量 | 实测 |
|---|---|
| 手册总数 | 97 |
| 「软元件使用范围」表 | 15 张 |
| 表内找到同值对照组的 | **14 张** |
| 找不到的 | 1 张（`SH082170CHN-H` `text/28001.html`，表里 `B`/`SB`/`W`/`SW` 全是空单元格） |

那一张不是缺陷，是**这本手册根本没印十六进制族**——没有对照组就是没有证据，照旧判不了。

### 五、门禁

- `RangeQueryTests` **13 → 16 条**：
  - 新增 `test_twin_pair_proves_the_decimal_radix`（`B9A61FFF`↔`M161882111`、`W9A61FF`↔`D10117631` 成立；`T` 无对照组不成立）
  - 新增 `test_twin_needs_equal_numbers_not_just_a_pair`（上限不等就是没证据；全数字族之间不许互证）
  - 新增 `test_family_without_a_twin_still_refuses_to_compare`
  - `test_iqr_gives_the_range_but_refuses_to_compare` 换成 `test_iqr_decimal_is_proved_by_the_hex_twin`
  - `test_radix_is_never_guessed_from_all_digits` 改为按三种依据断言
- 回归 **1016 → 1019 项**。
- 3 条在改前代码（安装副本 1.109.0）上**实测会红**：`errors=2`（`_scope_twins` 不存在）+ `failures=1`（`D1000 --series iQ-R` 印的是「判不了」）。另 13 条是防回归守卫，**实测绿**——不是推的。
- 顺手改准两处**文案**：`--range` 里「另有 N 张表判不了（没有进制表，范围又是全数字）」和「这几本手册没写 X 是几进制」都补上「表内也没有上限同值的十六进制族可对照」。原来那两句在 1.110.0 之后是**半对**——把「没查过对照组」说成了「没有依据」。

### 六、更正 1.109.0 的两处过度声称

| 位置 | 原话 | 实况 |
|---|---|---|
| `CHANGELOG.md` [1.109.0] 二 | 「`hex_letter` 是唯一允许的推断」 | 现在有 `same_table_twin` |
| `CHANGELOG.md` [1.109.0] 二 | 「全数字一律不判」 | 应为「全数字且表内无对照组才不判」 |
| `references/evidence-ledger.md` §122.3 | 「依据只有两种」 | 三种 |
| `SKILL.md` / `scripts/README.md` | 同 | 同 |

**这不是笔误，是当时的真实认知边界**——1.109.0 交付时确实只有两条依据。但文档留着不改，下一个读它的人就会照着「全数字一律不判」写代码，把已经能判的 `M`/`D` 又打回判不了。所以原话保留、就地标注更正，而不是悄悄改掉。

## [1.109.0] — 2026-11-28

### 改动从哪来

按惯例先联网找方向。搜「FX5U 软元件点数 / 软元件设定值不正确」，撞见两条互相矛盾的社区说法：CSDN 拿 **FX1N/FX2N 的资料**当通用值（`Y000~Y177` 共 128 点、`M000~M1535`），百度知道说 FX5U-80MT 的 `M` 共 8000 点、`T`/`C` 各 512 点。而手册 `08003`「6.4 软元件设置」有一张按机型分列的范围表。

现场报「软元件设定值不正确 → 超出 PLC 型号支持范围」问的就是这个，而工具此前一个字都答不了：`--device D1000` 是查特殊寄存器逐号清单，`--latch D1000` 是查掉电保持——都不答「这个地址存在吗」。

### 一、`--range`：这台机型支持到多少号

`D1000` 判在不在、`D` 只列范围。手册 `08003` 那张表有两种结构：

| 系列 | 列 | 机型 |
|---|---|---|
| iQ-F | 类型 / 软元件名 / 符号 / **使用范围 ×2** / 设置单位 ×2 | 表头**第二行**给出两列各是谁 |
| iQ-R / iQ-L / MX | 类型 / 软元件名 / 符号 / **使用范围** / 设置单位 | 表里没有，机型来自手册本身 |

**范围表和锁存表不是同一张，粒度也不同**：范围表把 `FX5S/FX5U/FX5UC` 合成一列（`M0～M32767`），锁存表是分开的（`M384～M1999`）。一张问「能设多少点」，一张问「出厂默认哪些点掉电保持」，两件事。

### 二、进制不许猜

同一个 `X1777`，在 FX5 是八进制 **1023**、在 iQ-R 是十六进制 **6007**——差 5 倍。所以「在不在范围内」不能拿字符串比：

| 依据 | 来源 | 强度 |
|---|---|---|
| `manual` | FX5 手册 `06000`「4.1 软元件一览」的「标记」列：`X`/`Y` = **8 进制**、`B`/`SB`/`W`/`SW` = 16 进制、其余 10 进制 | 确认 |
| `hex_letter` | 范围原文出现 `A`–`F`（`X0～X2FFF`） | 推断 |
| 无 | 全数字 + 手册没有进制表 | 判不了 |

> **本条已被 [1.110.0] 更正**：上表只列了两种依据，并写着「`hex_letter` 是唯一允许的推断」——那是当时的实况，不是定论。1.110.0 找到了第三种（`same_table_twin`，同表内十六进制族与十进制族上限数值相等），iQ-R 的 `D`/`M`/`B`/`SB`/`W`/`SW` 因此从「判不了」变成「推断为十进制」。**「全数字一律不判」这句话现在是错的**，正确说法是「全数字且表内无对照组才不判」。

**全数字一律不判**：FX5 的 `X0～X1777` 是八进制、`D0～D7999` 是十进制，两串长得一模一样。iQ-R/iQ-L/MX 共 7 本没有「符号→进制」表（实测全库只有 `JY997D58701-AA` 一本有），所以那几本只给范围原文，并明说「判不了不等于不支持」。

### 三、四种结论，「非法数字」单独一档

| 结论 | 例子 | 输出 |
|---|---|---|
| `in` | `--range D1000`（FX5） | 在范围内（十进制 1000） |
| `out` | `--range D9000`（上限 `D7999`） | **超出范围**（上限 十进制 7999） |
| `bad_digit` | `--range X1999`（8 进制没有 `9`） | **`1999` 不是合法的 8 进制编号** |
| 判不了 | `--range T1000 --series iQ-R` | 判不了（这本手册没给 `T` 的进制） |

`bad_digit` 混进 `out` 就是答非所问：`X1999` 不是「太大」，是「没这个号」——说成太大，用户会去把数字改小，而正解是改写法。

### 四、两个解析坑

- **`"使用范围" in grid[0]` 静默漏掉 5 张表**：`grid[0]` 是 **list**，`in` 比的是元素相等，而 iQ-R 的表头写成 `使用范围 *1`（带脚注）。表现是 `--range` 只少答几本、不报错。判列改走 `_head_has()`。
- **`SW～SW9A61FF`** 是手册原文就漏了低位（应为 `SW0`）。判成「取不到」，**不许替它补一个 0**。

### 五、一条**没有**写进结论的对照

社区的「`M` 共 8000 点」与手册的 `M0～M32767` 对不上，但**不能说社区错**：`08003` 的页标题是「6.4 软元件设置」、小标题是「软元件点数的使用范围」——它答的是「最多能设多少」，社区说的多半是「某个配置下设了多少」。两个量不同，直接比就是我自己犯错。只有 CSDN 那条能判（`Y000~Y177` 明写「`Fx1N` 是 128 点」，是 FX1N 的资料）。

### 六、门禁

- 新增 `RangeQueryTests` **13 条**：纯解析 6 条（四种范围写法 + `SW` 缺字不许补 + 符号带括号解释 + `SA\` 前缀不许剥 + 不提前转 int + 进制三种依据 + 四种结论 + `in` 对 list 的坑）+ 真库 7 条（带脚注的表头要收得到、FX5 的 `D` 范围逐字对、`X1999` 报非法八进制、`X1777` 换算出 1023、iQ-R 给原文但拒绝对比、JSON 与文本同码、`K1` 说「没列出来不等于不支持」）。
- 回归 **1003 → 1016 项**，13 条在改前代码（安装副本 1.108.0）上**全部会红**（`errors=13`，`--range` 当时还不存在，argparse 直接退 2）。

## [1.108.0] — 2026-11-28

### 改动从哪来

上轮收尾时按惯例先联网找方向，搜到一批社区流传的「FX5U/FX3U 默认锁存范围」，正好可以拿上一轮刚做的 `--latch` 当尺子量。量出两件事：一条社区说法确实抄错了一位，另一件更要紧——**`--latch` 只能一个族一个族地问，而三张表的族集合本来就不一样**，跑十二次也拼不出「谁缺了哪一行」。

### 一、`--latch` 不给值 = 整表并排（机型 × 软元件族）

现场问的是「我这台机型哪些区掉电保持」，那不是某一个族的问题。跑十二次单族查询能拼出数，却拼不出差异——三张表**不是同一套族的子集关系**：

| 差异 | FX5S | FX5UJ | FX5U/FX5UC |
|---|---|---|---|
| `W` / `R` 行 | **表里没有** | **表里没有** | 有（格是 `[图]`） |
| `S` | `S0～S4095` | `S0～S4095` | `S500～S4095` |
| `F` | `F0～F99` | `F0～F99` | `[图]` |
| `D` | `D128～D1999` | `D128～D7999` | `D200～D7999` |

这些差异只有并排才看得见。单族查询只会说「这一族不在表里」，读起来像「不锁存」。

两种「取不到」在整表里**仍然分开记**，这是 1.107.0 那条口径的延续：

| 记号 | 事实 | 不能读成 |
|---|---|---|
| `—` | 这张表没有这一行 | 「不锁存」；也**不等于该机型没有这个族** |
| `[图]` | 行在，范围格印成图（`i16.gif`，`alt` 是空串） | 「不锁存」 |

`—` 那条尤其容易读错：`08003`「软元件(高速)设置」表 1 里 `FX5S/FX5U/FX5UC` 那一列明明写着 `W0～W7FFF`、`R0～R32767`，锁存表却没有 `W` 这一行——**族存在，手册只是没给这个机型的默认锁存范围**。所以图例里把这句话写死了。

族按**手册行序**排（`M`/`L`/`B`/`F`/`S`/`T,ST`/`C,LC`/`D`/`W`/`R`/`ER`），不按字母：字母序把 `ER` 顶到最前，回翻手册时对不上行。对齐按**显示宽度**算（`～` 占两列却只算一个码位），按 `len()` 对齐会一列一列歪过去。

### 二、`--series Q` 曾经把全库 60 本都带出来

查 `--latch --series iQ-R` 时顺手发现：`--series Q` 返回 60 本（全库）。根因是 `--series` 一直是**子串匹配**，而 `Q` 是 `iQ-R` 的子串——`--list` 照常印一张表，**看起来像是查到了**，不报错。

这和 `_book_matches_model` 里「`FX5U` 是 `FX5UJ` 的前缀，前缀匹配会把三个型号混成一个」是同一个坑，那边早就按精确匹配办了，`--series` 一直没办。

改成按**词**比：`MELSEC iQ-F` → `["melsec","iq","f"]`、`MELSEC-Q` → `["melsec","q"]`，查询词切词后要求全部命中。`--series Q` 从 60 本降到 4 本，`--series iQ` 仍一次命中 iQ-F/iQ-R/iQ-L。

两处**不能一起改掉**：

- 单字母族号 `F`/`L`/`R` 本身**就是** `iQ-F`/`iQ-L`/`iQ-R` 的一个词，`--series F` 命中 iQ-F 是对的。
- `SH082470CHN-J`（强化网络安全参考手册）把四个系列全列进了 `<item @series>`，所以它出现在 `--series Q` 里**是合法命中**——判据要落在 `series` 集合上，不能落在显示文本上。

切不出 ASCII 词时（`控制器`、`エンジニアリング`）退回子串：系列名里混着中日文，按词比会一条也匹配不上。

### 三、核到的一条社区错值（只核到一条）

| 来源 | 说法 | 手册原文 |
|---|---|---|
| 百度文库《三菱FX5U标签锁存设置步骤详解》 | FX5U 默认 `D200-D799` | **`D200～D7999`** |

`--search "D799"` 在整库里的命中只有 `D0～D7999`（`08003`）、`D128～D7999` 与 `D200～D7999`（`12001`），**没有一处写 `D200～D799`**——是抄漏了一位。

另外两条社区说法（FX3U 默认 `D200-D7999` / `D1000~D7999`）**互相矛盾，而本机 97 本手册里没有一本 FX3U**，判不了，不写结论。同源的「`X000~X177` 共 128 点」「`M0~M1535`」也对不上 `08003` 的 `X0～X1777` / `M0～M32767`，但那本表把 `FX5S` 与 `FX5U` 合在一列（锁存表是分开的），「谁对」得先问是哪个型号。

### 四、门禁

- 新增 `LatchWholeTableTests` **11 条** + `SeriesFilterTests` **5 条**，共 16 条。
- 整表组守四件事：族按手册行序且不重复、三机型不合并、`—` 与 `[图]` 在 JSON 里仍分得开（前者键不存在）、**整表与单族两条取数路径对同一个点给出同一个数**。最后那条最要紧——整表是新写的一条路径，分家之后两边各自「看着都对」。
- 回归 **987 → 1003 项**，其中 **13 条在改前代码（安装副本 1.107.0）上会红**（11 errors 是 `--latch` 当时必须带参数、3 个新函数还不存在；2 failures 是 `--series` 子串匹配把全库带出来）。
- 剩下 3 条（`--series` 的「不能一起改掉」那三条：族号 `F`/`L`/`R` 本来就是 `iQ-*` 的词、中日文查询退回子串、`--series iQ` 仍命中全族）**在改前代码上实跑是绿的**——它们是防回归的守卫，不是新行为用例。按「新用例必须在改前代码上会红」这条老规矩，它们不算数，但少了它们，把按词匹配改成「只认完整系列名」时不会有人拦。

## [1.107.0] — 2026-11-28

### 改动从哪来

上轮收尾挂着三条：iQ-R/iQ-L 的注释没有样本、`--device` 已到 I/O 下限、`--instr` 剩 0.34s 的 `fetchall`。三条都不是这轮能动的，于是先联网找方向。

社区/博客里反复出现的新手错误排序是：**双线圈**（已覆盖，`R02`）、**自保持回路漏串常闭**（没有判据）、定时器未复位、沿检测位置。第二条本来是个好目标，量完放弃了——见下文「三」。

真正撞上的洞是另一件事：`--device M500` 直接答「本机 97 本手册里没有 M500」。**这句话是假的**，同一份索引里 `--search "M500"` 就能搜到「M500～M7679 锁存(1)或锁存(2)」。顺着这条线找到了手册 15.2「可锁存的软元件/标签」——「这个点掉电保持吗」正是工程辅导里最常被问的一类，而工具一个字都答不了。

### 一、`--latch`：出厂默认锁存范围，按机型分列

手册那一页有**三张表**，按机型分列，列结构完全一样（`软元件 / 指定方法 / 锁存范围 / 可设置的锁存类型`）：

| 机型 | `M` 的出厂默认锁存范围 |
|---|---|
| FX5S | `M384～M1999` |
| FX5UJ | `M384～M7679` |
| FX5U/FX5UC | `M500～M7679` |

机型**只写在表前的小标题里**（`■ FX5S CPU模块`），表本身不带机型列。这是本轮最容易出错的地方：三张表长得一模一样，认错了就把 FX5S 的范围安到 FX5U 头上。实测差别是真的——`C16` 在 FX5S/FX5UJ 锁存，在 FX5U 不锁存（`C100` 起）。

所以：

- **逐机型分开判**，一条输出里三行并排，不给「一个数」；
- `--model` 按 `/` 切段**精确比**：`FX5U` 是 `FX5UJ` 的前缀，子串匹配会把 FX5UJ 那张表也带出来（`M384` vs `M500`，差 116 个点）；
- `--series iQ-R` 时给的是另一句话——见下。

### 二、两种「没有」不能混着说

| 情形 | 输出 | 为什么 |
|---|---|---|
| iQ-R / iQ-L / MX 的同名表**没有「锁存范围」列** | 「这几本手册没有出厂默认范围表」+「未列出 ≠ 不锁存」 | 那 7 本只写「设置锁存范围」，实际范围由**工程参数**决定 |
| 范围格画成图（`T`/`B`/`W`/`R`；`i16.gif` 的 `alt` 是**空的**） | 「取不到」 | 说「不锁存」就是拿缺省当否定证据 |
| 这一族不在表里（`X0`） | 退 1，列出表里有的族 | 表只列「可锁存」的族，`X`/`Y` 本来就不在其中 |

这三种要**按顺序**判。第一版把 `--json` 的返回写在「有没有行」之前，于是 `--latch X0 --json` 退 0（因为 iQ-R 那 7 本也有表）、文本模式退 1——同一个事实两种答案，正是 `1.102.2` 修过的老病。现在先定结论再按格式印。

**给的是出厂默认，不是本工程的值**：锁存范围可在「参数 → 软元件设置」里改，而 `.w3pa` 的字段值解不出来——这句话跟着每一份输出。

### 三、试过没做的：`R27` 自保持漏串常闭

社区排第二的坑是「自锁回路漏串常闭，按一下就再也停不下来」。想法很直接：梯级里有 `OUT d`、`d` 又在同梯级当触点读（自保持），而整条梯级没有任何串联常闭（`LDI`/`ANI`）→ 报。

**量完放弃**。23 个工程 133 个梯级里，「自保持」候选 33 个、其中整条梯级无常闭的 8 个——逐个打开看，**8 个全是假象**：`OUT T1 K100` 后面跟 `AND T1`（定时器完成位，不是自保持），或者 `MPS`/`MRD`/`MPP` 把多个输出分支并进了一个梯级。真正的起保停（`LD X0` + `OR Y0` + `ANI X1` + `OUT Y0`）都带 `ANI`，**一例漏串都没有**。

要判得对，条件集必须按 `MPS` 分支切——那正是 `trace_signal` 干的事，而 `trace_signal` 反过来 import 了 `review_program`，在 `review_program` 里再实现一遍就是第三份同源逻辑。**一个在真实数据上 0 次触发、判定又需要分支级条件、还会引入第三份实现的判据，不加**。记在这里，免得下一轮又想去加。

### 四、门禁

- `LatchRangeTests` **13 条**：纯解析 4 条（`_split_latch_code` 取最长前缀、`_latch_bounds` 拒绝前缀不符、一格两族按位置配、无范围列不是 0）+ 真库 9 条（三张表的 `M` 范围逐字对、逐机型判、`--model` 不带出 FX5UJ、`[图]` 不判成不锁存、`X0` 不借 iQ-R 的话、iQ-R 说「没有默认值」、JSON 与文本同码同结论、`--device` 指的路真能查到）。
- 回归 **974 → 987 项**，13 条在改前代码（安装副本 1.106.0）上**全部会红**（12 errors + 1 failure）。那条 failure 是 `--device M500` 的提示——它不报错，只是没指路，所以是「红得最轻」的一条，也最容易被漏掉。

## [1.106.0] — 2026-11-28

### 改动从哪来

上轮收尾挂着「默认 `--depth 3` 值得再想」：115 个有写入点的软元件里，**41 个（35.7%）在 3 层下被截断**——默认深度下这部分用户先看到的是「加 `--depth` 可继续」。

这个数改过三回，前两回都错，错的是同一件事：**用公式推，不是跑一遍**。第一次写「25 个（22%）」，漏加 `4:13` 那一档；第二次「更正」成 33 个（28.7%），补的是同一张公式表上的加法——而那张表本身口径就不严（把「无写入点的叶子」也算一层，跑起来叶子从不触发截断）。按工具的判据真跑一遍，是 41 个。**表算得再仔细也不如跑一遍**，这轮就是这么栽的，详见下文「三」。

真要解决的是「加 `--depth` 可继续」这句话：它只说了一半，**加到几没人知道**。默认 3 层时用户得盲试 4、5、6……

### 一、截断提示改成「加到几层可看全」，且那个数是跑出来的

`trace_signal` 被 `--depth` 截断时，现在会多打一行：

```
合计 节点 5 ｜ 多写入点 2 处 ｜ 成环 1 处 ｜ 追到底 6 个
深度到顶 2 支：M15、T0 —— `--depth 6` 可看全
```

**这个 6 不是算出来的，是试出来的**：从 `depth + 1` 起逐层重建，直到某一层不再出现截断；试到 `_DEPTH_TRIES`（8）趟还没头，就说「加到 `--depth 11` 仍没到头，上限 32」。

**为什么不能用公式**：第一版按「父层 + 子树层数」算，`M22` 在 3 层时算出「加 `--depth 7`」——而实测 `--depth 6` 就已经一处不截断了。原因是**树形会随深度变**：`expanded` 的去重顺序跟着深度变，深的那支被展开后，别的支就变成「见上」，整棵树并不随深度单调变大。任何「层数相加」的公式都会差一两层。

代价：只在真被截断时才多跑几趟（每趟几十毫秒），没截断一趟都不多跑。

### 二、门禁

- `test_truncation_reports_the_depth_that_shows_everything`：10 级链在 `--depth 3` 下报 10，**并按它说的深度再跑一遍断言零截断**——自验证，不靠另一个公式当参照。
- `test_truncation_summary_lists_cut_branches`：文本里要有「深度到顶」、被截断的软元件名、以及「`--depth 10` 可看全」。
- `test_no_cut_means_no_depth_advice`：没截断就不许多嘴（`stats` 里连 `depth_needed` 都不该有）。
- `test_depth_search_is_bounded_and_says_so`：20 级链从 3 层起试，够不着就 `depth_needed=None`，文本说「仍没到头」——**不许编一个假深度**。

回归 **970 → 974 项**，4 条在改前代码上**全部会红**（1 failure + 3 errors：`stats` 里没有 `depth_cut`/`depth_needed`，文本里没有那句）。golden 17、变异 27、触发器 30/30、十项自检 PASS。

### 三、更正：上一版那张深度分布表是公式推的

[1.105.0] 里写「上游链深度分布 `1:10 / 2:57 / 3:15 / 4:13 / 5:7 / 6:7 / 7:5 / 8:1`，最深 8 层是 `M22`」，并据此说「上限 8 与实测最大值恰好相等，**零余量**」。

按工具自己的判据（`depth_cut`）重跑同样的 115 支，实际是 **`1:49 / 2:19 / 3:6 / 4:8 / 5:6 / 6:16 / 7:11`**，最深 **7 层**——`三菱练习2` 的 `M5`/`T0`/`T1`/`T2`/`T3`/`Y1`/`Y2`/`Y3`/`Y4` 与 `三菱高速脉冲-单轴` 的 `T0`/`T1`，共 11 支。`M22` 要 **6 层**，不是 8：`--depth 6 / 7 / 32` 三者输出逐字相同（9 节点、成环 2、追到底 11）。

差在哪：旧表用 `depth(d) = 1 + max(depth(条件))`、**「无写入点算 1 层」**。可叶子在 `build()` 里根本不触发截断（先判 `cond not in writers`，再判 `level >= limit`），所以旧表把每支链都多算了一层。更麻烦的是它连「同一个公式」都不稳定：无记忆的写法给 8，带 `path` 记忆的写法给 12，而跑一遍给 7——**三个数里只有跑出来的那个可复现**。

结论不变的部分：上限 8 对 7 层数据只多一层（14%），而用户改不了这个常量，仍然该抬高、仍然该把真正的边界交给 `--max-nodes`。变的是理由——**「零余量」这个词不能再用**，它是按错表算出来的。


## [1.105.0] — 2026-11-28

### 改动从哪来

上轮收尾挂着「`--depth` 上限 8 本身没有依据」。这轮把它量了，量出来的比「没依据」更糟：**8 正好是全库最深的链路**。

对 23 个工程、115 个有写入点的软元件逐个算上游链深度（`depth(d) = 1 + max(depth(条件))`，成环按 `path` 截断，与 `trace()` 的口径一致）：

| 深度 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 设备数 | 10 | 57 | 15 | 13 | 7 | 7 | 5 | **1** |

最深的是 `三菱高速脉冲-双轴` 的 `M22`，正好 **8 层**——`--depth 8` 时它一次走到底（9 节点、无「深度到顶」），`--depth 3` 时只剩 5 节点。也就是说：**上限与实测最大值恰好相等，零余量**。再深一层就撞墙，而墙上的话是「再深要改工具」。

顺带更正两条旧记录：台账 §113 写「本机没有任何工程的链路深到 8 层」、以及「全库最深链路只有 3–4 层」——**两句都是没量过就写的**，当次实测最深就是 8。

### 一、上限改成 32，真正的边界交给 `--max-nodes`

`_MAX_DEPTH` 8 → **32**（4 倍余量）。这个数不是新的拍脑袋：

- **终止性不靠深度**：`path` 挡住成环、`expanded` 挡住重复展开，两者都在，所以放大上限不会把「无限递归」放进来。
- **规模不靠深度**：`--max-nodes`（默认 200）才是节点预算，递归深度不会超过节点数。
- 上限只防「`--depth 999999` 这种手滑」，它本来就不该卡在数据的边界上。

到顶提示照旧：「已到 `--depth` 上限 32，再深要改工具」——现在这句**在 32 之前永远说不出口**，而 8 层时代它正好落在最深的那条链上。

### 二、门禁

- 新增 `test_cap_is_deeper_than_a_ten_level_chain`：上限必须 > 10，且 10 层合成链在 `--depth 10` 下一次走完（无「深度到顶」）。**改前代码上红**（`8 not greater than 10`）。
- 新增 `test_cap_does_not_break_cycle_detection`：`M0 ← M1 ← M0` 在 `_MAX_DEPTH` 下立刻停（`cycles ≥ 1`、`nodes < 10`）——证明终止性来自成环判据，不是来自深度。改前改后都该绿，是守卫。
- 两条既有用例跟着常量走：`test_depth_cap_does_not_advise_an_impossible_flag` 的链长改成 `_MAX_DEPTH + 2`（写死 10 的话，上限一改它就空转——`assertTrue(notes)` 会直接红，这正是它该有的反应）；`test_cli_depth_is_clamped` 不再写死「深度 8」。

回归 **968 → 970 项**，golden 17、变异 27、触发器 30/30、十项自检 PASS。

## [1.104.0] — 2026-11-28

### 改动从哪来

上轮收尾挂着两条：`--device` 的 1.1 秒、`--depth` 上限 8 没依据。这轮先量 `--device`，量出来的结论是**它已经接近下限**——所以没去动它，转而修同一批命令里更要紧的一件事。

`cProfile --device SD6020`（1.39s，带 profiler 开销）：

| 去处 | 耗时 | 说明 |
|---|---|---|
| `fetchall` 读 97 本全部页正文 | 0.37s | 14107 页，I/O 边界，除非建索引否则动不了 |
| `_grid()` 展开表 | 0.28s | 1005 张表全展开 |
| `_footnotes()` | 0.13s | 逐页抽脚注 |
| 97 次 `sqlite3.connect` | 0.07s | 每本一个库 |

顺手验了一个表级预筛（表里没有 `编号`+`名称` 就不展开）：全库 97 本、1005 张表穷举一遍，**322 张真出行的表全部含这两个字面量，0 例外**——判据是成立的。但 1005 → 389 张只省 **0.09–0.15 秒**（1.10s → 约 0.97s），收益不抵复杂度，本轮不做，记在台账 §117.2 备查。

真正值得改的是量的时候撞见的一件事：**`--device SD1223` 的输出里没有 `SD1223`。**

### 一、区间命中不声明「你查的号在哪一段」

本机 1150 行设备表里 **471 个区间 token**（`SD1220～SD1226` 这种写法，占四成），`--interrupt` 的 9 张表也全是区间。命中这类行时，`code` 印出来是区间原文：

```
「SD1223」命中 7 行 / 4 段（…）：

JY997D58701-AA  text/2C009.html  SD1220～SD1226
  数据记录设置No.2
```

**查询词一次都没出现。** 用户要做两件隐含的推断才能把「这一行就是答案」对上号：`～` 是闭区间、编号按十进制比。`--interrupt I100` 更彻底——整行只印 `I50～I177`，连查的是哪个号都看不出来，而后面的「优先度：2～3」还会被读成**这一个号**的优先级，实际是整段的取值范围。

改法是把命中分成两类，并让两类都说得出来：

- 新增 `_span_of(cell, want, norm)`：`want` 落在哪个区间里就返回区间原文，否则 `""`。
- **两遍判**：先判逐字（含多号格里的一员），再判区间。写成一遍会先撞上区间——端点本来就在段内，`SD1220～SD1226` 里的 `SD1220` 会被报成「区间命中」（第一版就是这么错的，被自己的用例抓住）。
- 按编号查时 `--json` 每行多 `match`（`exact`/`range`）与 `span`；文本在抬头后补一句「其中 N 行是**区间命中**：手册只写区间（…），没有逐号列」。
- `--interrupt` 命中区间时点明「`I100` 落在 `I50～I177` 内；下面两行是**这一段的整体值**，不是这一个号的值」。

**端点算 `exact`**：`SD1220` 逐字写着，不需要推断；只有段内中间值才标 `range`。

**逐字命中的输出逐字节不变**（`--device SD6020` / `--device-list SM` / `--interrupt` / `--interrupt I2` / `--error 1080` 五份与改前 `diff` 全 IDENTICAL）。

**踩到的坑**：`--interrupt` 的文本打的是 `groups[i]["rows"]`，而 `--json` 打的是另一批新建的 dict——标记只挂一边时「JSON 有、屏幕上没有」。指纹只取 `_INTERRUPT_ROW_FIELDS`，所以挂在分组之前不会把同一张表拆成两组，但两份对象必须都挂。

### 二、查不到时指的路，也得走得通

`--device SM800` 必然落空——`SM800` 是「一族的前缀」（`SM8000`～`SM8015`），而 `--device` 只认整号或区间。原来只指了一条路：`--search "SM800"`。那给的是「哪一页提到过 `SM8002`」，不是这一族；而 `--device-list SM800` **有 9 行**，一条就够。

漏查提示补一句：「如果是要看以它开头的**一族**（`SM800` → `SM8000`），用 `--device-list SM800`——`--device` 只认整号或区间」。名称查询（`--device 绝无此名`）不提这句——那不是编号，提了是废话。

这与 1.103.1 那条「诊断信息指向的动作必须能执行」同源：**提示里给的动作要真能给出答案**，不只是「能跑」。

### 三、门禁

`RangeHitTests` 11 条：`_span_of` 的 5 条纯函数（段内值 / 端点 / 前缀不符 / 半角 `~` 与混写格 / 中断编号形状）、4 条端到端（`--device SD1223` 文本与 JSON、`--device SD6020` 不许声称区间、`--interrupt I100` 文本与 JSON、`--interrupt I2` 不许有区间提示）、1 条**全库穷举**（把 454 个「严格段内可测」的区间 token 逐个拿段内值试一遍——一个样本证明不了判据）、1 条 `_span_of` 的边界守卫。

`DeviceMissHintTests` 2 条：漏查提示要给 `--device-list`，**且那条路自己也得有结果**（连跑一遍 `--device-list SM800` 验它不是另一个死胡同）；名称查询不许提这句。

回归 **955 → 968 项**，13 条新用例在改前代码上**全部会红**（`RangeHitTests` 11 条：5 failures + 6 errors；`DeviceMissHintTests` 1 failure + 1 条两侧都绿的守卫）。golden 17、变异 27、触发器 30/30、十项自检 PASS。

## [1.103.3] — 2026-11-28

### 改动从哪来

上轮收尾挂着「`rows.xref` 634 KB 的大头，精简档没想清楚」。这轮先把这句话量一遍——**它是错的**。

| 工程 | `--json` 总长 | `meta.params` | `comments` | `rows.xref` |
|---|---|---|---|---|
| 三菱高速脉冲-双轴 | 945,316 | **355,289** | 85,108 | 4,525 |
| 三菱高速脉冲-单轴 | 945,268 | 355,569 | 85,070 | 4,436 |
| 三菱运料系统 | 941,901 | 355,552 | 85,089 | 3,714 |

`rows.xref` 只有 2–4.5 KB，全库最大也不过 4,525。真正的大头是 **`meta.params`（占正文 79%）**，其次是 `comments`（9%）。台账里那个「634 KB」不知道从哪来的——**没跟着代码量过就写进台账的数字，就是编的**。已在台账 §116.1 里更正并写明来历。

### 一、单工程 `--json` 默认不带参数值

`meta.params` 是工程里 20 个 `.w3pa` 的**全量解析结果**（每个组带 `items` 数组，最大的 `HighSpeedIO` 一项就 91 KB）。而取值本来就有专门入口 `--params <组名>`。

新增 `meta_for_json(meta, full=False)`：保留 `entry` / `names` / `size` / `records` / `sha256` 五个元信息字段，去掉 `items`。

| | 改前 | 改后 | `--full` |
|---|---|---|---|
| 单工程 `--json`（字符） | 945,316 | **115,806** | 945,316 |
| 单工程 `--json`（字节） | 1,042,840 | **176,202** | 1,042,840 |

**字符 8.2 倍 / 字节 5.9 倍**——两个数不同是因为去掉的 `items` 几乎全是 ASCII 数字，留下的正文里有大量中文（每字 3 字节）。报体量时说清单位。`--full` 的输出与改前**逐字节相同**（拿安装副本 v1.103.2 的输出 `diff` 确认），所以这是一次「默认值搬家」，不是丢功能。文本模式、`--report`、`--csv`、`--devices`、`R24`/`R25` 全不受影响——投影只发生在 JSON 输出那一刻，`meta` 原对象没被改。

保留元信息而不是整块丢掉，是因为 `--diff` 按 `sha256` 比参数组、`--params` 靠 `names` 找组——这两件事都不需要 `items`。

### 二、`--params <组名> --json` 以前根本走不到

```python
    if args.json:
        print(...整份审查结果...)
    elif args.params is not None:
        print(format_params(...))       # ← 永远轮不到
```

`--json` 分支排在前面，`--params` 被**静默忽略**。加上第一条改动，「用 JSON 取参数值」就成了死路——除非 `--full` 把整份 945 KB 都拿走。

现在 `--params <组名> --json` 给结构化明细：`{project, detail, groups:[{entry, names, size, records, items:[{node, name, kind, text, default, group_record, changed}]}]}`。选组判据与文本模式**共用 `_param_hits()`**，不另写一份。

### 三、组名给错退 2

原来文本模式对「找不到参数组」退 **0 或 1**——取决于这次审查有没有发现，跟组名对不对**毫无关系**。参数错（2）和「有发现」（1）是两件事。

现在两条路都退 2：文本模式打完「找不到参数组 `X`。已知组名：…」后返回 2；`--json` 给带 `error` / `exit_code` 的结构（走 `cli_fail.emit`，与 1.103.1 的统一出口一致）。

### 四、门禁

8 条，**在改前代码上全部会红**（5 errors + 3 failures）：

- `meta_for_json` 三个方向：默认剥 `items`、`--full` 保留、没有 `params` 时原样返回。
- `test_meta_for_json_strips_param_items_by_default` 额外断言**原对象没被改**——投影写成了 `out["params"] = [...]`，若哪天有人改成原地 `group.pop("items")`，报告和 `--csv` 会跟着坏，这条能拦住。
- `param_detail_json` 与文本同选组、未知组列出 `known`。
- CLI 级：默认无 `items` / `--full` 有 `items` / 组名错退 2（两条路各一条）。

回归 **947 → 955 项**，golden 17、变异 27、触发器 30/30、十项自检 PASS。

## [1.103.2] — 2026-11-28

### 改动从哪来

上轮收尾时挂着「`--instr` 1.59s」。先联网找方向，拿到两条可用的对照：

1. **中文 FTS5 是个陷阱**：`unicode61` 分词器对中文不切词，英文测试全绿、中文搜索框永远空，且**不报错**。所以「换 FTS5 提速」这条路对本库（中文手册正文）不成立——顺手确认了我们没有依赖任何分词行为，检索是段落级 `LIKE`。
2. 真正的抓手是 `cProfile`：`--instr OUT` 的 2.35 秒里，**1.31 秒花在 `_two_tables()`**——它被调了 **2325 次**，而这条命令只命中 4 个块。

### 一、`--instr` 先按助记符筛、再解析表格

`Catalog.instruction_tables()` 遍历每本手册的每个 `<h5>` 段，**先把操作数表展开**（`rowspan`/`colspan` 逐格抽文字，最贵的一步），再由调用方按名字过滤。全库 97 本手册共 28786 个 `<h5>`、2325 个段需要展开。

改成接受 `names` 参数，筛在 `_two_tables()` **之前**：

| 查询 | 改前 | 改后 |
|---|---|---|
| `--instr OUT` | 1.55s | **0.85s** |
| `--instr DPLSY` / `MOV` / `LD=` / `INC` / `SPD` | 1.52–1.60s | **0.83–0.87s** |

**输出逐字节相同**：6 个助记符 × 文本/JSON 两种模式共 12 份输出，改前改后 `diff` 全部 IDENTICAL。命中集合与「先全解析再过滤」完全一致——因为传进去的 `names` 就是调用方原本用来过滤的那组名字。

剩下的 0.85 秒里 0.34 秒是 `fetchall`（97 本手册全页正文），要再快得建索引，收益不抵复杂度，停在这里。

### 二、顺手撞出同一片区域的 `count` 截断

改完性能回头查同一个分支的数字，发现 `--instr` 按助记符命中的这条路上：

```python
            found = found[:args.limit]
            ...
            _emit({"mnemonic": want, "count": len(found), ...})
```

`count` 是**截断后**的条数。`AND` / `OR` 全库各 **21** 个块，默认上限 20——报「共 20 个」，少一个且一个字不提。而**同一条命令的纯符号回退分支**（`--instr "+"`）早就是 `count`=总数 + `shown`=显示数 + 一句「只显示前 N 条」。

这正是 1.100.0 在 `--search` 修过的「先截断再统计」，当时只修了 `--search`，后来又修了 `--device` / `--device-list` / `--symbol`，**这一条一直漏着**。

改法与符号分支对齐：`total` 在截断前算，`visible = found[:args.limit]`，JSON 给 `count` / `shown`，文本末尾加 `_truncated_note()`。

**改的时候踩到一个坑**：局部变量不能叫 `shown`——下面每个操作数那层已经用 `shown` 存「可用软元件清单」，内层一覆盖，尾部的截断提示就会拿错数。所以外层叫 `visible`。

### 三、试过但没做：`--device` 不能按字符串预筛

`--device SD6020` 也是 1.1 秒，看着同样能预筛。**但预筛在这里不安全**：

- `_norm_device()` 会剥空格与全角空格再比，`SD 6020` / `ＳＤ6020` 都算命中；
- 更要命的是**区间写法**：全库 1150 行里有 **112 行**是 `SD1000～SD1999` 这种，`SD1500` 命中该行，而页面里根本不含 `SD1500` 这个字符串。

所以任何「页面里有这个串才解析」的预筛都会**漏报**，而漏报在这类查询里是最坏的结果（用户会以为手册没写）。`--device` 保持全解析。

### 四、门禁

- `test_instr_block_count_is_total_not_truncated`：`--instr AND` 的 `count` 必须等于 `--limit 100000` 时的块数，且默认上限下真的截断了（否则用例失去意义）。
- `test_instr_block_truncation_note_names_both_numbers` / `test_instr_without_truncation_adds_no_note`：该说时说全两个数，没截断就别说。
- `test_instr_prefilter_returns_the_same_blocks`：预筛结果与不筛结果**逐块相等**。
- `test_instr_prefilter_skips_table_parsing`：比「`_two_tables()` 被调了几次」而不是比时间——时间随机器飘，调用次数是硬指标（预筛后要少于全解析的 1/5）。

**5 条里 4 条在改前代码上会红**（2 failures + 2 errors），第 5 条是「别多嘴」的守卫，改前改后都该绿。

回归 **942 → 947 项**，golden 17、变异 27、触发器 30/30、十项自检 PASS。

## [1.103.1] — 2026-11-28

### 改动从哪来

1.102.8 把「`--json` 只在成功路径成立」当成问题修了，门禁也加了——但那条门禁只断言**「stdout 不是人话」**，于是**空白算过**。这轮把 13 个带 `--json` 的脚本按「模式 × 路径」全跑一遍，发现门禁绿着，契约还在漏。

| 脚本 | 失败路径改前 | 成功路径忽略 `--json` |
|---|---|---|
| `gx3_container.py` | 空白 | — |
| `read_project.py` | 空白 | — |
| `trace_signal.py` | 空白 | — |
| `scan_library.py` | 空白 | `--check` 连成功都空白、退 0 |
| `scan_instructions.py` | 空白 | — |
| `model_matrix.py` | 空白 | `--list` / `--feature` 打人话、退 **0** |
| `diag_timeline.py` | 空白 | — |

**7 / 13 在失败时 stdout 一片空白。** 空白与中文对 `json.loads` 是一回事，区别在于空白连线索都没有——退出码 2 和 3 都分不出「参数错」还是「读不到」。

### 一、失败出口收成一份实现（`scripts/cli_fail.py`）

原来 `review_program._emit_failure` 与 `ld_to_instructions._fail` 各写一份几乎相同的逻辑，其余五个脚本一处没写。三份会漂、零份会漏，所以收进一个模块：

```python
cli_fail.emit(json_mode, code, message, template=None, **fields)
```

约定写进模块文档：① `--json` 下 stdout 必须是**单个**可解析对象（不许几段拼接）；② 失败对象带 `error` 与 `exit_code`（等于进程退出码，管道吃掉退出码后仍可判因）；③ 人话同时进 stderr，两者不互相替代；④ 失败对象给**与成功路径同名**的字段，消费者可无条件取；⑤ 第三方工具原文可以进 `error`，但外面要有本地化的一句。

七个脚本逐个接上，`scan_projects` 补 `exit_code`，`scan_library` / `scan_instructions` 在有工程读失败时也给汇总 `error`。

### 二、成功路径静默忽略 `--json`（比失败空白更坏）

```python
if args.list:
    for family, names in families(data).items():
        print("%s：%s" % (family, "、".join(names)))
    return 0                      # args.json 一次都没看
```

`model_matrix --list --json` / `--feature X --json` 打人话、退 **0**；`scan_library --check` 更彻底，连 `--json` 分支都没有。失败时空白至少还有退出码兜着，**成功时给人话，调用方是崩在「一切正常」的那次调用上**。

`--feature` 的结构另给 `feature_rows()`：值 / 出处 / 备注分开，不把 `format_feature()` 的对齐补空格塞进 JSON。

### 三、`gx3_container` 的三处

1. **`--program <不存在>` 退 3 → 2**。工程读得开、只是名字给错，让人去查文件损坏是错的。
2. **`finally: return 4` 会吃掉异常**：

```python
    except ContainerError as exc:
        return 3
    finally:
        if fingerprint(...) != before:
            return 4        # ← 异常在这里被换成 4
```

`finally` 里的 `return` 不是「再补一个返回值」，是**取消异常**。`describe_program` 里一个 `KeyError` 会被报成「工程文件在读取期间发生变化」，堆栈也没了。改成先拿结果、再补一句变化提示；两者都有时**真实原因优先**，变化只作补充说明。

3. **`--all --json` 原来是裸数组**。数组挂不住 `error`，失败时只能改形状或空白。改成 `{"root", "count", "projects"}`，与 `scan_projects.py --json` 同名同形。

### 四、`read_project` 的诊断指错方向

拿坏 `.gx3` 试，报的是：

```
找不到 XML：broken.xml
先导一次：python scripts/gxw3_open_probe32.py --file "..." --yes --export-xml <dir>
```

**那个动作执行不了**——工程本身就读不开，导一百次也导不出来。现在先问容器通道「工程读得开吗」：读不开就说「工程读不出来：<原因>」，把 XML 降为补充说明。判据**只问 `gx3_container.Container`**，不在这里另写一份「什么算 GX Works3 工程」——两处定义早晚会漂。

### 五、门禁

- `test_failure_paths_actually_emit_structure`：10 个脚本逐个断言「能解析 + 有 `error` + `exit_code` 等于进程退出码」。`package_check` 的输出是**违规清单**（每项自带 `id`，`C0` = 没查成），清单挂不住顶层 `error`，按「每项有 `id`」判。
- `test_no_success_mode_silently_ignores_json`：守成功路径。
- 另有 5 条钉住 `gx3_container` 的退出码 / 形状 / 不遮异常、`read_project` 的诊断、`diag_timeline` 的输入错、`scan_library --check` 的三条路径。

**11 条在改前代码上逐条确认会红**（拿安装副本 v1.103.0 当参照：3 failures + 8 errors）。

回归 **931 → 942 项**，golden 17、变异 27、触发器 30/30、十项自检 PASS。

## [1.103.0] — 2026-11-28

### 改动从哪来

前几轮一直在修 `review_program` 的退出码契约。这轮换个入口：拿同一个**存在但打不开**的 `.gx3`（只有 `a.txt` 的假 ZIP），喂给每个读工程的脚本，记退出码。

| 脚本 | 坏工程 | 文件不存在 |
|---|---|---|
| `review_program.py` / `gx3_container.py` | **3** | 2 |
| `trace_signal.py` | **2** | 2 |
| `diag_timeline.py --project` | **0**，且一个字不提工程 | 0 |

### 一、`trace_signal` 把「读不到」塌成「参数错」

`collect()` 把 `ContainerError` 一律包成 `TraceError`，而 `main()` 只认 `TraceError → 2`。CI 从 `review_program` 拿到 3（去修文件）、从 `trace_signal` 拿到 2（去改命令行）——**处置完全不同，码却分不开**。

改法：新增 `TraceReadError(TraceError)`，读工程前先 `os.path.isfile` 分流（不存在 → 2），读失败 → **3**。用法错（数据软元件、认不出编号）仍是 2。

### 二、`diag_timeline` 的「静默成功」

```python
def locate(project, device):
    try:
        rows, ... = review.review_project(project)
    except review.container_mod.ContainerError:
        return None          # 吞掉
```

```python
def judge(entry, project):
    if not changes:
        return verdict       # 提前返回，locate() 根本没被调用
```

两个漏洞叠起来：`--project <坏工程>` **退出码 0、输出里一个字都不提工程**。最常见的「窗口内什么都没变」正好走提前返回那条路。用户以为工程参与判断了，其实那次 `--project` 等于没给。

改法：工程错误提到顶层，写进 stderr 和 `--json` 的 `project_error`，读失败退 **3**、不存在退 **2**；时间线照常给出（事件那部分本来跟工程无关），但明说「「落到程序」这一步没做」。

### 三、顺带：工程被读了 N 遍

`locate()` 每调用一次就完整读一遍工程，而 `judge()` 对每颗先行变化各调一次：

| 输入 | 改前 | 改后 |
|---|---|---|
| 6 条事件 × 1 颗先行变化 | **6 次**完整读，0.16s | **1 次**，0.05s |
| 6 条事件 × 3 颗 | 18 次 | 1 次 |

`load_index()` 一次读完建 `{软元件: {writes, reads}}`，之后只查字典。**输出逐字节相同**——拿安装副本（改前代码）当参照，文本与 `--json` 两种模式 `diff` 均 IDENTICAL。

### 四、一句不可执行的提示

`trace_signal --depth` 上限 8，到顶仍提示「加 `--depth` 可继续」——而 `--depth 20` 一样被夹回 8。上限抽成 `_MAX_DEPTH`（夹参数、判断提示、`--help` 三处共用），到顶改说「已到上限 8，再深要改工具」。

这条是读代码读出来的，本机没有深到 8 层的链路。为让它可测，用合成夹具造了一条 10 级链（`M0 ← M1 ← … ← M9`）。

### 五、门禁

回归 **923 → 931 项**（+8）。六条新用例在改前代码上**逐条确认会红**（把安装副本的两个脚本换进来跑：4 failures + 2 errors）。golden 17、变异 27、触发器 30/30、十项自检 PASS。17 个 CLI 逐个 `--version`：全部输出 `<脚本名> 1.103.0`。

**顺带修了一条测试自己抄的版本号**：`test_every_cli_prints_version` 写的是 `"1.102" not in out`——1.102.3 → 1.102.9 六版都没跨过这个前缀，所以它看起来一直是对的；升到 1.103.0 那天 **17 个脚本一起红**，而脚本一个都没问题。改成比对 `version_info.VERSION`。「版本号只许一处副本」的规矩只扫 `scripts/*.py`，测试目录不在射程内。

**版本号说明**：`trace_signal` / `diag_timeline` 的退出码是**对外契约**，从 2 改到 3 会改变调用方的分支——按语义化版本升 minor（1.102.9 → 1.103.0），不是 patch。

**这轮没做的**：没写「全库退出码一览」的自动化检查（这轮靠人工拿坏工程挨个喂，四个脚本就查出两个不一致）；`read_project --project <坏工程>` 退 3 是因为「找不到 XML」而不是「工程读不出来」，要不要分开报还没定；`--depth` 上限 8 本身没有数据依据；iQ-R/iQ-L 工程注释仍未验（本机 23 个工程全是 FX5U）。

## [1.102.9] — 2026-11-28

### 改动从哪来

上轮挂着「`--json` 与文本的说明性字段还没逐项对齐」。顺着「两条路径口径差」往下查，发现批量路径的问题不是字段少，是**结论方向偏了**：

| 情形 | 单工程 `--project` | 批量 `--all`（改前） |
|---|---|---|
| `--program <id>` 一个工程都没有 | 退 **2**「工程里没有程序 X」 | 退 **0**，输出「工程 0 个 ｜ 合计 错误 0 ｜ 警告 0 ｜ 提示 0」 |
| 机型 | 抬头「CPU FX5U-32MR/ES」 | 一个字都不说 |
| `--json` 的 `meta` | 有 | 整块没有 |

### 一、三行零读起来是「干净」

```
$ python scripts/review_program.py --all --root D:/PLC/GXwrok --program NOSUCHPROG
全库 D:/PLC/GXwrok ｜ 工程 0 个
  合计 错误 0 ｜ 警告 0 ｜ 提示 0
  完成 0 个 ｜ 跳过 23 个 ｜ 未完成 0 个
$ echo $?
0
```

「工程 0 个」诚实、「跳过 23 个」也诚实，但夹在中间的「合计 错误 0 ｜ 警告 0 ｜ 提示 0」是**「查过了没问题」的排版**。三行连起来读就是「全库干净」，而实际一个都没查；退出码 0 让它进了 CI 绿灯。

改法：`rows_all` 为空时退 **2**（跟单工程对齐）、不印「合计」那一行、`--json` 多一个 `error` 字段。**只判「全部跳过」**——只要查成了一个工程，其余跳过照旧不影响结论。

原来那条 `test_batch_missing_program_is_skipped_not_failed` 断言 `code == 0`，等于把错误固化成了契约。它的文档字符串说的是「不该算失败」，断言写的却是「算成功」——「跳过不算失败（不退 3）」保留，「全跳过算干净（退 0）」推翻。

### 二、`meta` 是个混装容器

先量了单工程 `--json` 有多大：

```
单工程 --json 总字节      989709
  其中 meta.params        355553  (35.9%)
  meta 其余字段                315
```

315 字节是 `unit`/`model`/`inputs`/`outputs`/`programs_total`/`programs_reviewed`/`scope` 这一层——**判读结论必需的**；另一头 355 KB 是 `.w3pa` 原始记录。批量路径面对「整块带上 = 22.9 MB（155 倍）/ 整块丢掉 = 机型全没」，选了丢掉。

正确的动作是**把容器拆成两层**，而不是在「全带」和「全丢」之间选。新增 `meta_summary(meta)`，按**排除法**取（去掉 `params` 与 `unparsed`）：白名单在 `meta` 新增字段时不会自动跟上，那个字段就在批量结果里静默消失，而这种缺失没有门禁能发现。

| 指标 | 改前 | 改后 |
|---|---|---|
| `--all --json` | 147,288 字节 | 158,738 字节（+7.8%） |
| 每工程 `meta` | 无 | 约 315 字节 |
| 整块带上（含 `params`） | — | 22.9 MB（155 倍） |

批量文本也补了机型列：`R24`（模拟量通道）这类发现能不能信，取决于这颗 CPU 有没有那个通道。

**依据边界**：本机 23 个工程全是 `FX5U-32MR/ES`，「混机型时看不出来」**没有样本可证**，不作为依据。能证的只有一件——`--all --json` 的 `projects[i]` 里没有 `meta` 这个键。

### 三、门禁

回归 **916 → 923 项**（+7）：全跳过退 2 / 全跳过 JSON 带 `error` / 两条路径同一个码 / 批量 JSON 带 `meta` 不带 `params` / `meta_summary` 只排除记录层 / 批量文本带机型 / 部分跳过仍退 0。另把 `test_batch_missing_program_is_skipped_not_failed` 的期望从 0 改为 2。

五条新用例在改前代码上**逐条确认会红**（临时回退三处改动跑了一遍，5 failures）。golden 17、变异 27、触发器 30/30、十项自检 PASS。17 个 CLI 逐个 `--version`：全部输出 `<脚本名> 1.102.9`。

**这轮没做的**：`meta.params` 仍留在单工程 `--json` 里（那是参数审查的真实数据，挪走会破坏消费者）；`rows` 里的 `xref` 仍是 634 KB 的大头，精简档还没想清楚；`--all` 部分跳过时的「合计」仍不标注「只统计了 N 个工程」；iQ-R/iQ-L 工程注释仍未验（本机 23 个工程全是 FX5U）。

## [1.102.8] — 2026-11-28

### 改动从哪来

上一轮结尾挂着一条没做的：**「`--json` 与文本的说明性字段还没逐项对齐」**。这轮想动手，先做了件更基础的事——**把 13 个带 `--json` 的脚本各喂一个必然失败的输入**，看退出码、stdout 能不能 `json.loads`、stderr 首行。

结果不是「字段没对齐」，是 **`--json` 只对成功路径成立**。

| 脚本 | 失败输入 | 改前 stdout | 退出码 |
|---|---|---|---|
| `review_program.py` | `--project <不存在>` | 空 | 2 |
| `review_program.py` | `--project <假 ZIP>` | 空 | 3 |
| `ld_to_instructions.py` | `--project <3 个程序的工程>` | **3 段 JSON 拼接**，`Extra data` | **0** |
| `ld_to_instructions.py` | `--file <不存在>` | `FAIL：文件不存在 …` | 2 |
| `scan_projects.py` | `--root <不存在>` | `资料库不存在：…` | 3 |
| `package_check.py` | `--zip <不存在>` | **`FileNotFoundError` 栈** | **1**（= 有违规） |

### 一、失败路径也要给结构

`review_program.py` 加 `_emit_failure(args, code, message, **fields)`：人话照样进 stderr，`--json` 另给一份带 `error` + `exit_code` 的结构，字段与成功路径对齐（`project`/`meta`/`rows`/`comments`/`problems`），消费者可以无条件读 `data["rows"]`，再看 `data.get("error")` 有没有值。

批量路径一直是两边都给（`failures` / `changed`），单工程路径却在 `return 3` / `return 4` 之前就退出了——**同一件事两条路径不一致**，正是 1.102.4 修过的那个毛病换了个出口。`--diff` 路径上同样的三处一起改。

`ld_to_instructions.py` 加 `_fail(as_json, code, message)`，四处 `print(f"FAIL：…")`（**写在 stdout**）全部改成 stderr + 结构化 JSON。

`scan_projects.py` 的 `print(f"资料库不存在：{root}")` 补上 `file=sys.stderr`，`--json` 时另给 `{"root","count","projects","error"}`。

### 二、一份文档，不是几份

`ld_to_instructions.py --json` 原来在 `_report()` 里**逐条** `print(json.dumps(...))`：单程序合法，多程序就是几段首尾相接，`json.loads` 报 `Extra data: line 24 column 1`，而退出码是 **0**。本机 23 个工程里 5 个含 2–3 个程序，全部中招。

改成汇总后一次输出：

```json
{"sources": [{"source", "rungs", "supported", "total"}, …],
 "supported": 12, "total": 12, "complete": true}
```

单程序取 `sources[0]`，不在顶层再平铺一份 `rungs`——同一批事实抄两遍，早晚有一处过期。

### 三、`all()` 短路吞掉后面的程序

```python
all_ok = all(_report(label, result, args.json) for label, result in results)
```

`all()` 遇到第一个 falsy 就停，而 `_report()` 带打印副作用——**第一个程序只要有一条梯级逆向不出来，后面所有程序连标题都不打印**。改成先列表推导、再 `all`。本机 5 个多程序工程碰巧全逆向得出来，所以从没暴露；靠合成用例（假 `call_tool` 造 3 个程序、第一个不合格）才抓得住。

### 四、`C0`：没查成 ≠ 有违规

`package_check.py --zip <不存在>` 直接把路径喂给 `zipfile.ZipFile`，`FileNotFoundError` 没人接，解释器退 **1**——契约里 1 是「有违规」。于是「路径打错一个字」被报成「包有问题」。这是 1.101.1（`FileExistsError`）和 1.102.3（`BadZipFile`）的**同一类**：让异常自己决定退出码。

现在：`C0` = 没查成（退 2），C1–C10 = 真实违规（退 1）；`check_zip` 也接住 `BadZipFile`，坏包报 `C1` 而不是抛栈。

### 五、顺带修的口径混乱

`scan_projects.py --dirs` / `--versions` **不带 `--json`** 时也直接 dump JSON——用户没要机器格式，却拿到一坨花括号还得自己数。现在两种模式各有排版：

```
$ python scripts/scan_projects.py --versions
资料库：D://PLC//GXwrok  工程 25 个
  gx3     23 个  GX Works3
  usl      2 个  库文件
```

### 六、门禁

回归 **905 → 916 项**（+11，`JsonFailureContractTests`）：

- 横向跑 10 个脚本的失败路径，断言 stdout 要么空、要么是合法 JSON；
- `scan_projects` 的 stderr/JSON 分工、`--dirs` 人话排版；
- `ld_to_instructions` 的单文档、全程序打印、`complete` 字段、失败 JSON；
- `review_program` 单工程的 2 / 3 两条出口；
- `package_check` 的 `C0` 与坏包 `C1`。

golden 17、变异 27、触发器 30/30、十项自检 PASS。17 个 CLI 逐个 `--version`：全部输出 `<脚本名> 1.102.8`。

**这轮没做的**：参数错（2）时仍留空的 7 个脚本没补结构（argparse 自己也这样，收益低）；`--json` 与文本的说明性字段逐项对齐（`meta` 在批量 JSON 里被丢掉、`comments` 批量两边都没有）仍未做；iQ-R/iQ-L 工程注释仍未验（本机 23 个工程全是 FX5U）。

## [1.102.7] — 2026-11-28

### 改动从哪来

上一轮重写了 `SKILL.md` 里 9,000 字符的「声称」，按项目规矩该验一遍：**文档声称的比代码做的多，比缺功能更糟**。于是把入口文件里可数的断言逐条对着代码点。

两条数不对，一条是真缺功能。

### 一、`--version` 的规矩只对写规矩那天生效

`scripts/version_info.py` 的说明写着：

> 2. **每个脚本都挂 `--version`**，能自报。

`SKILL.md` 写的是「**五个用户脚本**都挂 `--version`」。实测：17 个带 `ArgumentParser` 的脚本里，**只有 6 个真挂了**，11 个没有。两个数字都不对——而且没人会发现，因为**没有检查守着**。

补齐 11 个（`check_mitsubishi_tools` / `cross_validate_channels` / `gx3_container` / `gxw3_export_all32` / `gxw3_open_probe32` / `ld_to_instructions` / `model_matrix` / `package_check` / `read_project` / `scan_instructions` / `scan_library` / `scan_projects`），17/17 现在都能自报：

```
$ python scripts/gx3_container.py --version
gx3_container.py 1.102.7
```

补的时候踩了一个：有 6 个脚本的解析器变量叫 `ap` 不叫 `parser`，我按 `parser` 插进去，`--version` 直接抛 `NameError`。**静态扫描抓不到这一类**，只有真跑起来才知道。

### 二、`--model` 过滤器在入口文件里根本没提

`SKILL.md` 说「**十个查询入口**」「**三个过滤器** = `--manual` / `--series` / `--limit`」。对着代码点：

- 查询入口是 **11 个**（漏了 `--variant-candidates`）；
- 过滤器是 `--manual` / `--series` / `--model`——**`--model` 被写成了 `--limit`**。

而 `--model` 是**会改变答案**的那个：精确匹配 `<item @types>`，`FX5U` 是 `FX5UJ`/`FX5UC` 的前缀，前缀匹配会把三个型号混成一个。`--limit` 只管显示几条。`scripts/README.md` 和 `references/manual-library.md` 都是对的，**只有入口文件错**——而入口文件才是每次加载的那个。

### 三、把「每个脚本都挂 `--version`」变成检查

`CliVersionCoverageTests` 三条：

1. 凡源码里出现 `ArgumentParser(`，必须调 `add_version_argument`；
2. **真跑一遍** `--version`（这条抓「调了但接收者写错」）；
3. 不许私藏版本号字面量（和 C4 互补：C4 扫 `VERSION =`，这里扫 `version=` 参数）。

### 验证

- 回归 **902 → 905 项**（+3）、golden 17、变异 27、触发器 30/30、十项自检 PASS。
- 17 个 CLI 逐个 `--version`：全部输出 `<脚本名> 1.102.7`。

## [1.102.6] — 2026-11-28

### 改动从哪来

上一轮结尾记了一条：「`SKILL.md` 已 3.3 万字符、偏胖，可做一轮瘦身」。量了一下，问题比「偏胖」具体得多：

| 节 | 字符 |
|---|---|
| 本地工具（scripts/） | **21,992（66%）** |
| 最要命的规则 | 4,182 |
| 深入内容路由表 | 2,524 |
| 其余六节合计 | 4,532 |

而 `SKILL.md` 是**每次对话都要加载进上下文**的入口文件。官方 Agent Skills 实践的建议也是同一个方向：入口文件只作概述与导航，细节拆到按需读的文件里。

### 一、21,992 里有 8,277 是「版本沿革」

带版本号的 bullet 合计 8,277 字符，绝大多数形如「（1.102.0）以前会怎样、现在怎样、实测数字是多少」——这些内容在 `CHANGELOG.md` 和 `references/evidence-ledger.md` 里都有完整记录，入口文件里再写一遍，等于同一批事实三处副本。

按「入口只留能做什么 / 不能做什么 / 判据是什么」重写整节，**21,992 → 9,222 字符**，`SKILL.md` 整体 **33,230 → 20,377（-38.7%）**。

删掉的是沿革与实测过程，留下的是判据。压缩后逐条核对过：

- 20 个脚本一个都没少提及；
- 「7 个证据要件」「误报抑制」「覆盖边界」「只讲先后不讲因果」「不把「没追到」写成「没有」」「缺省不是否定证据」「写权限只给副本」「默认不要跑」「不是标准 PLCopen」全部还在；
- 被删的细节（`SM`/`SD` 两套表结构、`SD1618` 跨系列不同义、变体词、脚注标记、`<item @types>`）逐条 grep 确认在 `references/` 里有副本，并在入口补了一条总指针。

`R01`–`R26` 的逐码说明从入口移走——`scripts/README.md` 早有一份更完整的（含每类结构的分区要求与闸门）。

### 二、给「别膨胀」装上检查

**没有检查守着的约束必然过期**。C7 原来只管「目录层级」和「长页须有 `## 目录`」，现在多管一件事：**`SKILL.md` 单节 ≤ 12,000 字符**。

上限不是拍的：压缩后全库 380 个节，中位 1.7k、90% 分位 3.3k；`SKILL.md` 里最大的两节是 4.2k 与 9.2k，下一个量级是参考页（15k 起，按需读、不受限）。线画在 9.2k 与 15k 之间，留 2.8k 余量给正常增长。

报错直接指到节名：

```
[C7] SKILL.md: 单节超过 12000 字符（26895）：胖节
```

### 三、重写时踩的坑：整段替换会静默吞掉尾部

用「按行号切片替换」重写整节时，切片终点算错了一行，**把紧随其后的三条 bullet（回归项数、golden 断言、MCP 配置）一起删掉了**——文件仍然语法正确、自检照样 PASS（C4 只查项数文字，不查条目是否存在），是核对「旧节提到的 20 个脚本 vs 新文件」时才发现少了一条。

现在补回来了。**这类错误没有门禁能抓**：删掉一整条 bullet，剩下的文档读起来仍然通顺。所以重写长节必须做「条目清单对账」，不能只看自检绿。

### 验证

- 回归 **900 → 902 项**（+2：单节过胖报 C7、正常体量放行）、golden 17、变异 27、触发器 30/30、十项自检 PASS。
- 解包后独立跑 902 项 OK。

## [1.102.5] — 2026-11-28

### 改动从哪来

上一轮结尾自己记了一条候选：「`--fail-on warning` 被 argparse 拒（只认 `warn`）」。实测五种最自然的写法，全被拒：

| 写法 | 结果 |
|---|---|
| `--fail-on warn` | 1 |
| `--fail-on warning` | **2**（`invalid choice`） |
| `--fail-on WARN` | **2** |
| `--fail-on errors` | **2** |
| `--fail-on off` | **2** |

`warning` 是「警告」最自然的英文写法，`warn` 反而是缩写。文档里说「警告」，参数里只认 `warn`——**等于让用户去猜缩了几笔**。而这条参数是给 CI 用的，写错的代价是整条流水线停在 `usage:` 那一屏。

### 一、`choices=` 判完就丢，归一化必须放 `type=`

```python
parser.add_argument("--fail-on", choices=LEVELS + ("none",), ...)   # 只能判「在不在」
```

`choices` 只回答「这个值在不在集合里」，判完就把原值丢掉，没法把 `warning` 变回 `warn`。改成 `type=_fail_on`：

```python
_FAIL_ON_ALIASES = {"error": "error", "errors": "error", "err": "error",
                    "warn": "warn", "warning": "warn", "warnings": "warn",
                    "info": "info", "information": "info",
                    "none": "none", "off": "none", "never": "none"}
```

不分大小写、容忍首尾空格。写错时的报错也换成人话：

```
error: argument --fail-on: 不认识的级别：'warnning'（可写 error / warn / info / none；
warning、errors、off 这类常见写法也收，不分大小写）
```

用户已经知道自己写错了，需要的是「能写什么」，不是 `invalid choice` 加一整屏 usage。

### 二、顺手扫了全库六处 `choices=`

| 位置 | 取值 | 处理 |
|---|---|---|
| `review_program --fail-on` | 级别 | 别名 + 大小写 |
| `diag_timeline --unit` | `ms` / `s` | `type=str.lower`（`MS` / `S` 也认） |
| `gx3_container --source` | `mil` / `ld` | `type=str.lower`（`MIL` / `LD` 也认） |
| `mitsubishi_mcp_cli` 子命令 | `gx3` / `gxworks3` … | **不动** |
| `mitsubishi_mcp_cli --tool` | 工具名 | **不动** |
| `gxw3_open_probe32 --sim-method` | `random` / `run` / `both` | **不动**（会拉起 `Sim3Dlg.exe`，默认不跑） |

判据：**人话取值归一化，标识符精确匹配**。`MS` 是单位符号本来的样子、`MIL` 是「指令表」的缩写本来的样子，容忍大小写不会带来歧义；而子命令和工具名是标识符，放宽会让「哪个才是真名」变模糊——`gx3` 和 `GX3` 都能用之后，帮助文本里的那个就不再是唯一写法了。

### 验证

- 回归 **896 → 900 项**（+4）：`--fail-on` 六种写法各落到正确阈值 + 写错时给人话、`--source MIL`、`--unit MS`。
- 真库：`--fail-on warn` 退 1、`--fail-on errors` 退 0、`--fail-on nosuch` 退 2 且报「不认识的级别」；`--unit S` 把 0.5 秒正确解释成 `00:00:00.500`。

## [1.102.4] — 2026-11-28

### 改动从哪来

上轮把「`--fail-on` 被 `--report` 关掉」修完之后，把 `review_program.py` 里全部 21 处 `return` 逐个对了一遍批量与单工程两条路径。同一件事两个码：

| 场景 | 单工程 | 批量 |
|---|---|---|
| 审查期间文件被改 | **4** | **3** |
| 读不到 / 指纹取不到 | 3 | 3 |

`4` 在批量模式下**永远不可达**——而 SKILL.md 当时把这件事写成了契约：「批量里有工程未完成也返回 3」。文档承认了降级，但降级的后果没人算过。

### 一、GX Works3 开着工程跑全库，被报成「读取失败」

批量路径把「审查期间文件发生变化」塞进 `failed` 列表，和读失败共用一句话：

```
  xxx.gx3    读取失败：...            ← 标题说读取失败
  yyy.gx3    审查期间文件发生变化（…）  ← 原因说文件在变
  未完成（结果不可信，退出码 3）：…
```

`_print_batch_tail` 的标题写死「退出码 3」，reason 却写着「文件发生变化」——文案自相矛盾。用户看到「读取失败」会去查文件损坏、权限、磁盘，实际原因只是 GX Works3 正开着这个工程，关掉重跑就好。

现在分开记：`failed` 只放读不到的，`changed` 放审查期间被改的。退出码 `3` / `4` 各归各的，**两个都有时退 3**——读不到重跑不会好，不该被可重试的错误盖住。

```
  完成 20 个 ｜ 跳过 0 个 ｜ 未完成 3 个
  读不到（退出码 3）：a.gx3
  审查期间被改，结果不可信（退出码 4，关掉 GX Works3 重跑）：b.gx3、c.gx3
```

汇总行的「未完成」是两类之和（只数一类会出现「未完成 0 个」紧跟着列出 1 个工程）。

### 二、`--all --json` 多一个 `changed`

```json
{"root": …, "projects": […], "failures": […], "changed": […], "skipped": […], "totals": …}
```

`failures` 只放读不到的，`changed` 放审查期间被改的。这是一处**结构变更**：以前「被改」的工程混在 `failures` 里，靠 `reason` 文字区分。靠文案区分等于让调用方解析中文，改对了。

### 验证

- 回归 **894 → 896 项**（+2）：`test_batch_detects_file_changed_during_review` 改断言 4 + `changed` 字段；新增 `test_batch_unreadable_wins_over_changed`（两类同时出现退 3）、`test_batch_tail_separates_the_two_reasons`（文案不许写死「退出码 3」）。
- 真库 23 工程批量仍退 1（错误 0 ｜ 警告 2 ｜ 提示 7），单工程仍退 1——改动只影响「未完成」这条线。

## [1.102.3] — 2026-11-28

### 改动从哪来

上一轮刚立了一条规矩：**修完一处要扫一遍同一类代码**。于是把 v1.102.2 的静态守卫（「文本模式块里不许有 `return`」）推到全库其它脚本，结果为空——`read_project.py` / `scan_projects.py` / `trace_signal.py` / `diag_timeline.py` 的 `--json` 都只改「怎么印」，退出码一致。

那就换个方向扫：`review_program.py` 有自己的退出码契约（0/1/2/3/4），是同类风险的集中地。拿真库跑「同一批工程、加不加 `--report`」，两个退出码不一样。

### 一、`--report` / `--csv` 把批量门禁整个关掉

批量路径（`--all --root`）写完文件后直接 `return 3 if failed else 0`，`--fail-on` 从未参与。实测同一批 23 个工程：

| 命令 | 退出码 |
|---|---|
| `--all --root … --fail-on info` | **1**（命中 2 警告 7 提示） |
| `--all --root … --report DIR --fail-on info` | **0** |
| `--all --root … --csv DIR --fail-on info` | **0** |
| `--all --root … --json --fail-on info` | 1 |

`--json` 是对的，只有「往磁盘写东西」这条路把门禁带走。这正是代码里自己注释警告过的「假成功」——单工程路径为这事写过注释（`--csv` 不能提前 `return 0`），批量路径漏改。而 CI 里为了留证据顺手加的 `--report`，恰好就是关掉门禁的那个参数。

修法：把「写文件」降级成纯副作用，退出码只由「读没读到」和「达没达阈值」决定。

### 二、`--json` 和 `--report` 在批量路径上互斥

单工程路径一直是「JSON 打终端、报告写文件」两者并存（CI 常常两个都要），批量路径写成 `if report: … return`，`--json` 被静默丢掉。一并改成并存。

### 三、顺带撞出来的两个「读不到」没被当成读不到

给第一节写回归测试时，用「一个坏 `.gx3` + 一个改名的普通 ZIP」当夹具，结果：

1. **拷了一半的 `.gx3` 抛 Python 栈**。`Container.__init__` 直接 `zipfile.ZipFile(path)`，`BadZipFile` 不是 `ContainerError`，而调用方只接 `ContainerError` / `OSError`。整批扫描崩掉，解释器退出码 1 又正好和「达阈值 1」撞车——CI 分不清是查出问题还是工具自己死了。现在包成 `ContainerError`（`OSError` 一并收，文件被占用同理）。
2. **改名的普通 ZIP 被判「干净」**。能解压就算打开成功，`programs()` 扫不到 `*_MilDB.db` 返回空字典，审查结论是「工程 1 个、错误 0」。这比崩掉更糟：用户以为查过了。现在 `Container` 打开时先看条目里有没有工程内部文件（`.db` / `.w3pa` / `.dat` / `.version` / `Config.xml`），一个都没有就报「不是 GX Works3 工程」。

判据刻意放到最宽：只认 `.db` 会把「只含参数文件（`.w3pa`）的合法工程」判死，测试里专门留了一条守这个。两边代价不对等——误判真工程，用户拿不出证据反驳；漏判只是退回旧行为。

### 验证

- 回归 **894** 项（+6）：`TraceSignalTests` 3 条（写文件不改退出码 / 两种读不到都退 3 / JSON 与报告并存）、`Gx3ContainerTests` 3 条（坏 ZIP / 假 ZIP / 只有 `.w3pa` 的包要放行）。
- 真库 23 个工程回归：结论不变（错误 0 ｜ 警告 2 ｜ 提示 7，退出码 1），`gx3_container --project … --list` 正常。

## [1.102.2] — 2026-11-28

### 改动从哪来

上一轮留了一条：「`--instr` 的纯符号回退只在文本模式跑，`--json` 拿不到那些行」。按上一轮刚立的规矩——**修完一处要扫一遍同一类代码**——把 `if not args.json:` 全部扫了一遍，发现这不是 `--instr` 一家的问题。

### 一、`--json` 改变了「查不查」，而不只是「怎么印」

七个命令都把整段逻辑写在 `if not args.json:` 里。最直接的后果是退出码：

| 命令 | 文本模式 | `--json` |
|---|---|---|
| `--device NOSUCHTHING` | **1**（没查到） | **0**（成功） |
| `--device-list ZZ` | 1 | 0 |
| `--symbol NOSUCH` | 1 | 0 |
| `--instr NOSUCH` | 1 | 0 |
| `--error 9999` | 1 | 0 |
| `--variant-candidates`（无候选） | 1 | 0 |

**同一个事实两种答案。** 脚本用 `--json` 正是为了解析，结果连「查没查到」都问不出来——`if rc != 0` 永远不成立。

### 二、`--instr "+"` 的 JSON 少了一整块能力

```
$ python manual_index.py --instr "+"
「+」是纯符号指令，没有按助记符分节；一览表里有 209 行：…

$ python manual_index.py --instr "+" --json
{"mnemonic": "+", "count": 0, "blocks": []}
```

回退整段写在 `if not args.json:` 里面，JSON 模式根本没执行。现在两种模式都跑，JSON 多两个字段：

```json
{"mnemonic": "+", "count": 209, "shown": 20, "blocks": [],
 "fallback": "overview", "symbol_rows": [...]}
```

`fallback: "overview"` 说明 `blocks` 为空是「走了一览表回退」而不是「没找到」。

### 三、改法

把「空结果 → 退 1」的判断提到格式判断之外，打印仍留在里面：

```python
if not hits:
    if not args.json:          # 只影响「说不说」
        print("本机没有…")
    return EXIT_THRESHOLD      # 两种模式都退 1
if not args.json:              # 只影响「怎么印」
    ...
```

### 四、守卫：一条静态检查

这类缺陷不该再靠逐个命令写用例去兜。`test_json_mode_does_not_change_control_flow` 直接读 `manual_index.py` 源码，按缩进找出每个 `if not args.json:` 的作用域，**块内出现 `return` 就失败**。新命令照抄这个坏模式时会立刻红。

### 门禁

回归 **885 → 888 项**、golden 17、变异 27、触发器 30/30、十项自检 PASS。

### 没做的

- 没把 `--json` 与文本的**字段**逐项对齐（文本里有而 JSON 里没有的说明性文字不算能力，没有补）。
- `--interrupt I999` 退 0 是对的（命中区间 `I50～I1023`），不是缺陷。

## [1.102.1] — 2026-11-28

### 改动从哪来

上一轮收尾时看 `--search 定位` 的提示，它说「共 310 个编号」却只给 3 个 `--device` 例子——310 个编号逐个查没法用。去试 `--device 定位`，一条命令就把 99 行完整信息全给了，说明提示指错了路。顺手核对 `--device 定位` 抬头那句「命中 20 行」，发现**它也是错的**。

### 一、「共 N 行」用的是 `--limit` 截断后的数

四个命令的抬头都写着「命中 / 共 / 有 N 行」，而那个 N 是截断后的长度：

| 命令 | 抬头印的 | 真实 |
|---|---|---|
| `--device-list SM --limit 5` | 共 **5** 行 | **1748** |
| `--symbol "="`（默认 limit 20） | 有 **20** 行 | **79** |
| `--instr "+"`（一览表回退） | 有 **20** 行 | **209** |
| `--device 定位`（默认 limit 20） | 命中 **20** 行 | **99** |

措辞是「共 / 有 / 命中」——读起来就是总数，而它是 `--limit` 的默认值 20。**任何超过 20 条的结果，用户看到的都是一个假数**，而且他没有任何办法从输出里看出这一点。

这是 1.100.0 在 `--search` 修过的同一个毛病（**先截断再统计**），当时只修了 `--search`，没查别的命令。

改法：总数在截断**之前**数，抬头给总数，紧跟一句「只显示前 N 条，共 M 条（`--limit M` 看全部）」。`--json` 的 `count` 改成总数，并新增 `shown`（实际返回了几条）。

### 二、310 个编号逐个查没法用，而 `--device` 认名称

`--search 定位` 命中 70 段名称行、共 310 个编号，提示以前是这样：

```
完整行（支持型号、读写属性、`详细` 内容）用 `--device <编号>`：`--device SM8348`、
`--device SM8358`、`--device SM8368`（共 310 个编号）。
```

3 个任意挑的编号 + 一个没法用的总数。而 `--device` 本身就认名称——`--device 定位` 一条就把 99 行全给了。现在：

```
完整行（支持型号、读写属性、`详细` 内容）用 `--device 定位` **一次看全**
（`--device` 不像编号时按名称查；共 310 个编号，逐个查没法用）。
```

编号少（≤3）时仍然逐个列最精确，另外加一句按名称查全的备选：

```
完整行（…）用 `--device SM409`、`--device SM410`、`--device SM412`
（也可按名称一次查全：`--device 1秒时钟`）。
```

### 门禁

回归 **876 → 885 项**（+9）、golden 17、变异 27、触发器 30/30、十项自检 PASS。

### 没做的

- `--instr` 的纯符号回退分支只在文本模式跑，`--json` 拿不到那些行（`found` 为空时直接 `emit` 了）。这是另一件事，没动。
- `--error` 不印总数，所以没有这个毛病，没改。

## [1.102.0] — 2026-11-28

### 改动从哪来

上一轮收尾时顺手跑了几条手册查询，`--search 指令符号` 打出来的 20 段正文全是同一行「指令符号 处理内容 参阅目标」。看着像「手册里没有指令表」，其实指令表就在同一页的表格里——那一段只是表头行。顺着查下去，撞出两个更硬的问题。

### 一、页号能传了，书号还传不了

1.99.0 修的是「`--search` 印裸页号 `15002`、`--page` 只认 `text/15002.html`」——**收的是页号写法**。可 `--search` 每行开头还印了一个书号：

```
IB0300432CHN-H  05001  算术运算指令
```

而 `--page` 的实现是「第一个有这页的手册就返回」，**书号根本没有入口**：

```
$ python manual_index.py --page 05001
BCNP59990361-N  text/05001.html     ← 不是 --search 印的那本
```

量了一下规模：

| 事实 | 数 |
|---|---|
| 不同页 | 7140 |
| 在两本以上手册里重复 | **5095（71.4%）** |
| 重复页平均出现在 | **8.9 本** |
| `text/05001.html` | **42 本** |
| `text/cover.html` | 97 本（全部） |

**71% 的页号不是唯一的**，所以照着屏幕查全文有一多半概率拿到别的书，而旧版一个字都不提。这是 1.99.0 那条判据往上挪了一层：那次是写法收不下，这次是根本没有这个入口。

改三处：

- 多本共有页在 stderr 说明：「这一页在 42 本手册里都有，上面是 BCNP59990361-N 的；另有 41 本：…」+「指定手册用 `--manual <书号>`」。**不说「选错了」**（判不出来），只说这是哪一本的、还有哪些本也有、怎么指定。
- `--search` 的指路句带上书号：`--page 05001 --manual IB0300432CHN-H`，照着粘就对。
- `--json` 多一个 `also_in`；给了 `--manual` 时不查也不算、不打印。

### 二、一本手册有三种写法，`--manual` 只认两种

`--list` 印 `JY997D58701-AA`、`<manual>` 元素是 `JY997D58701`，而**磁盘文件名是 `JY997D58701_AA-C.msql`**：

```
$ python manual_index.py --page 05001 --manual IB0300432CHN_H
没有手册号 IB0300432CHN_H
```

文件就在那儿。新增 `_manual_id()`：`_` 与 `-` 视为同一个、不分大小写。只剥这一个差异，别的字符不糊掉（`JY997D58701-AA` 与 `JY997D58701AB` 仍必须不同）。

### 三、逐字重复的段吃光了 `--limit`

`--search 指令符号` 修前 20 段命中的分布：`01000` 五段（各不相同，真的五段提到「指令符号」）、`05000` 五段、`05001` 九段、`05002` 一段——后 15 段正文全是同一行表头。**20 个名额全被一本手册的 3 个页面吃光，别的书一条都挤不进来。**

原因是一页里有好几张子表、每张表的表头行逐字相同。现在同页 + 同标题 + 同正文只留一次：

| `--search 指令符号` | 修前 | 修后 |
|---|---|---|
| 20 段命中来自 | 1 本手册 / 3 个页面 | 2 本手册 / **17 个页面** |
| 逐字重复的行 | 11 / 20 | 0 |

**只去显示那条线**：`counts`（全库段数）与 `kept`（名称行通道）都不动——那两个数有自己的语义，一起改就会把「全库 43 段」说成「9 段」。守卫用例直接查 `TBL_FIND` 自己做一遍去重当参照实现，比条数。

### 成本

| 命令 | 改前 | 改后 |
|---|---|---|
| `--page 05001`（不给 `--manual`） | 452 ms | 500 ms（+11%） |
| `--page 05001 --manual …` | — | 313 ms（给了书号就不查） |
| `--search 指令符号` | 604 ms | 561 ms |

+48 ms 全在「这一页在几本里」：新增 `has_page()` 用 `select 1 … limit 1`，97 本 **107 ms**；若用 `page()` 全扫要 **540 ms**。只问「在不在」就不解析 HTML。

### 门禁

回归 **863 → 876 项**（+13）、golden 17、变异 27、触发器 30/30、十项自检 PASS。

### 没做的

- 没给 `--instr` / `--symbol` / `--error` 加同类提示：它们跨书聚合、每行带书号，没有「取错一本」的问题。
- 没自动展开表头行：那等于把 `--search` 变成 `--tables`，输出会长到没法看。指路比代劳合适。
- `--instr` 仍 1.59s，要再快得建索引而手册库只读。
- iQ-R/iQ-L 工程注释仍未验（本机 23 个工程全是 FX5U，没有样本）。

## [1.101.1] — 2026-11-28

### 改动从哪来

上一轮把 12 个命令逐个跑一遍记耗时，顺手发现 `review_program.py --report` 和 `--csv` 我调用错了（它们要路径参数）。补上路径再跑，撞出两个真缺陷。

### 一、崩溃被当成了「查出了问题」

```
$ python review_program.py --project x.gx3 --csv 已存在的文件.csv
Traceback (most recent call last):
  ...
FileExistsError: [WinError 183] 当文件已存在时，无法创建该文件。
$ echo $?
1
```

`export_csv()` 把 `--csv` 的参数当**目录**（`os.makedirs`），指向一个已存在的普通文件就抛 `FileExistsError`。**而 Python 崩溃的退出码正好是 1——契约里 1 的含义是「达到 `--fail-on` 阈值」**。

也就是说：CI 里 `--csv 报告.csv` 写错一个路径，管道看到的是「**这个工程有问题**」，而不是「命令没跑起来」。这比崩溃本身糟得多——崩溃至少会有人看栈，退出码 1 会被当成审查结论。

`--report` 单工程给一个目录路径，同理抛 `IsADirectoryError`、同样退 1。

### 二、`--csv 报告.csv` 会建出一个名叫 `报告.csv` 的目录

flag 叫 `--csv`、又要传路径，用户自然会写 `报告.csv`。以前的结果：

```
$ python review_program.py --project x.gx3 --csv 报告.csv
已写出 报告_IO分配表.csv（4 行）
...
$ ls
报告.csv/            ← 这是目录
  报告_IO分配表.csv
  报告_软元件清单.csv
  ...
```

一个叫 `报告.csv` 的目录，双击打不开、看着像坏掉的文件。

### 三、三处修法

| 用法 | 以前 | 现在 |
| --- | --- | --- |
| `--csv 报告.csv` | 静默建出目录 `报告.csv/` | 按目录 `报告` 处理，stderr 说明后缀被去掉 |
| `--csv <已存在的文件>` | `FileExistsError` 栈 + **退出码 1** | 退 **2**，说清「参数是目录，不是文件」 |
| `--report <已存在的目录>`（单工程） | `IsADirectoryError` 栈 + 退出码 1 | 退 **2**，并说明「配 `--all` 时才是目录」 |

另外 `--help` 从 `--report REPORT` / `--csv CSV` 改成 `--report PATH` / `--csv DIR`，并把「单工程是文件、`--all` 是目录」「`--csv` 是目录、写 4 个 csv」写进帮助文本。**flag 名与参数形态不一致时，帮助文本是唯一能拦住用户的地方。**

`--all --report x.csv` 同样按目录 `x` 处理（那里 `--report` 本来就是目录），说明文案按 flag 分开写——`--report` 写的是 Markdown，说「里面会写 4 个 csv」是错的。

### 四、验收

| 门禁 | 结果 |
| --- | --- |
| 回归 | **863 项**（858 + 5） |
| golden | 17 项 |
| 变异 | 27 项 |
| 触发器 | 30/30 |
| 十项自检 | PASS |

新增五条：`--csv x.csv` 不建同名目录、`--csv` 拒绝已存在文件且不改写它、`--report` 拒绝目录、`_resolve_out_dir` 只剥 `.csv` 后缀、`_check_out_file` 拒绝目录与空值。三条 CLI 用例都断言 `Traceback` 不出现在输出里——**「用户看到 Python 栈」本身就是缺陷**。

### 五、版本号为什么是 patch

修的是两个缺陷（崩溃 + 退出码语义错），没有新增能力。按语义化版本这是 patch。

### 六、这轮没做的

- **没给 `--report` 加「已存在就拒绝」**。覆盖报告是正常用法（CI 每次重写），而覆盖 CSV 也一样——只有「文件当目录」这种形态错才拦。
- **没查其它脚本的同类问题**。`cross_validate_channels.py --out`、`scan_library.py --out`、`scan_instructions.py --out` 都是文件（JSON/Markdown），与 flag 语义一致；全库只有 `review_program.py` 用 `os.makedirs`。
- **iQ-R/iQ-L 工程的注释仍未验**（1.98.0 留下）。本机 23 个工程全是 FX5U。

## [1.101.0] — 2026-11-28

### 改动从哪来

把 12 个命令逐个跑了一遍，记下耗时——**`--symbol` 6.11 秒，是所有命令里最慢的**，比第二慢的 `--variant-candidates`（4.28 秒）还慢 40%。查一个符号要等 6 秒，这不对。

### 一、先看热点，不猜

profile 的结果很干脆：`--symbol` 6.11 秒里，`overview()` 占 5.45 秒，而 5.45 秒几乎全花在 `_grid()` 上——它对**全库 14107 页的每一张表**都跑 12 个正则拆格子，可真正要的只有表头含「指令符号」的那几十张。

**同一个模块里另外两个函数早就加了这道前置过滤**：`devices()` 查 `支持的CPU模块` / `设置侧`、`error_codes()` 查 `处理方法`。`overview()` 一直漏着——它是唯一一张「不靠助记符索引也能查到指令」的表，用得少，所以慢得没人发现。

### 二、三处改动，输出逐字节没变

| 位置 | 做法 | 效果 |
| --- | --- | --- |
| `overview()` | 页级前置过滤：`"指令符号" not in raw` 就跳过整页 | **5.51s → 0.49s（11 倍）**，6579 行完全一致 |
| `_two_tables()` | 表级前置过滤：`"操作数" not in body` 就跳过整张表（一个指令块常带 5 张表，只有 2 张是我们要的） | 1.56s → 1.14s（1.4 倍），2325 块一致 |
| `_paragraph_split()` | `select count(*)` → `select 1 … limit 1`。这里只问「这本手册有没有用这个词」，与用了多少次无关 | 2.05s → 0.71s（2.9 倍），三个计数一致 |

端到端：

| 命令 | 改前 | 改后 |
| --- | --- | --- |
| `--symbol +` | 6.11s | **0.80s（7.6 倍）** |
| `--variant-candidates` | 4.28s | **2.16s（2.0 倍）** |
| `--instr DPLSY` | 1.76s | 1.63s |

回归套件也跟着快了：856 项 **69.7s** → 858 项 **64.1s**。注意新增的两条用例里有一条本身要跑 6.4 秒（97 本手册逐行比），所以**净省约 12 秒**。

### 三、怎么证明「输出没变」

这个项目没有 git，拿不到改前文件。用的是**安装副本当参照实现**——`~/.workbuddy-ai/skills/` 里那份还是 1.100.0 的代码，两边各跑一遍同一条命令，`diff` 逐字节比：

```
IDENTICAL  --symbol +
IDENTICAL  --symbol =
IDENTICAL  --symbol MOV
IDENTICAL  --symbol +P
IDENTICAL  --symbol LD=
IDENTICAL  --instr DPLSY / MOV / OUT / SET / + / ADPRW
IDENTICAL  --variant-candidates
```

另外给 `overview()` 的前置过滤加了一条**守卫用例**：在测试里重写一份不过滤的参照实现，97 本手册逐本逐行比。过滤的前提是「凡有这张表的页，原始 HTML 里一定有字面量 `指令符号`」——前提哪天不成立（手册改版把表头拆进标签），`overview()` 照样返回一个看起来正常的列表，只是少几百行，**这种错只能靠和参照实现比才能发现**。

### 四、验收

| 门禁 | 结果 |
| --- | --- |
| 回归 | **858 项**（856 + 2） |
| golden | 17 项 |
| 变异 | 27 项 |
| 触发器 | 30/30 |
| 十项自检 | PASS |

### 五、版本号为什么是 1.101.0（不是 1.100.1）

**没有东西是坏的**——输出本来就对，只是慢。patch 版本意味着「修了个 bug」，会让人以为之前的输出有问题。用户能感知到的改进（最慢的命令快 7.6 倍）按 minor 记。

### 六、这轮没做的

- **没继续优化 `--instr`**（1.63s）。profile 显示剩下的成本在 `fetchall`（0.33s，14107 页正文）与 `_grid`，要再快得改数据组织方式（比如给 `TBL_FIND` 建索引），而库是只读的、不能写。
- **没给所有 `_grid` 调用点加前置过滤**。`_device_matrix`、`tables()` 是单页调用，本来就不慢；`_two_tables` 已经加了。
- **没验 iQ-R/iQ-L 工程的注释**（1.98.0 留下的）。本机 23 个工程全是 FX5U，没样本。

## [1.100.0] — 2026-11-28

### 改动从哪来

§九十九 99.8 留着一条：「`--search` 的 `--limit` 会限制提示覆盖面，`出错代码` 那 108 段名称行排在前 20 段之后，所以不出提示」。当时写的是「**没解决，只是没有说谎**」——这轮把它解决掉。

### 一、量出来的缺口比预想的大

| 查询 | 全库命中 | 其中名称行 | **显示的前 20 段里** |
| --- | --- | --- | --- |
| `出错代码` | 3785 段 | **132** | **0** |
| `脉冲输出` | 632 段 | 39 | 7 |
| `1秒时钟` | 48 段 | 48 | 48 |

`出错代码` 是极端但真实的一例：**一条提示都发不出来**，而库里明明有 132 段名称行。

### 二、`search_multi` 加一条不受 `limit` 限制的收集线

原来只有两条线：`hits`（截断到 `limit`）和 `counts`（全库段数，但只有数字、没有内容）。现在加第三个返回值 `kept`——给一个谓词 `keep(text) -> 真值`，凡通过的段另外收一份，**与 `limit` 无关**。

**成本几乎为零**：`like` 已经扫过全表、数据都在内存里，多跑一次正则不增加 I/O。实测 `出错代码` 0.25s → 0.15s，反而更快——因为省掉了「只取前 20 段就停」的反复调用。端到端 `--search` 0.53s → 0.73s（多出来的是 `_device_pages` 要筛更多本手册）。

### 三、提示要说清「上面一段都没有」

名称行全在显示范围之外时，如果只说「这次命中里有 108 段是名称行」，用户会盯着屏幕找——上面根本没有。所以补一句：

```
这次命中里有 108 段是特殊继电器/寄存器的**名称行**（`SM412 1秒时钟` 这种，来自 4 本手册、
共 61 个编号）（上面显示的 20 段里一段都没有，它们排在更后面），那是一览表里的一行，
只有编号和名称。
完整行（支持型号、读写属性、`详细` 内容）用 `--device <编号>`：`--device SD9300`、`--device SD9301`、`--device SD9302`（共 61 个编号）。
```

顺带加了「来自 N 本手册」——原来只说段数和编号数，用户不知道分散在哪几本。

### 四、验了一个可能漏判的方向，结论是没漏

「编号必须在正文开头」这条判据看起来脆弱（万一前面有项目符号、全角空格、序号就会漏）。量了一遍：把判据放宽到 `^[^\w]{0,3}(SM|SD)…`，在全库软元件页的 4915 段名称行上**额外命中 0 段**。所以不放宽——放宽只会让 `Y0`、`第3章 SM412` 这类东西混进来。

### 五、验收

| 门禁 | 结果 |
| --- | --- |
| 回归 | **856 项**（853 + 3） |
| golden | 17 项 |
| 变异 | 27 项 |
| 触发器 | 30/30 |
| 十项自检 | PASS |

新增三条：`keep` 通道不受 `limit` 限制、没给谓词时 `kept` 为空、以及 `出错代码` 在「显示里没有名称行」时仍报总数并说明「上面一段都没有」。

### 六、版本号为什么是 1.100.0 而不是 2.0.0

这个改动是**纯新增**（`search_multi` 多返回一个值、提示多两句），没有破坏性变更。按语义化版本，`2.0.0` 意味着调用方需要改代码——那是假信号。`1.99.0` 之后按 semver 本来就该是 `1.100.0`。

### 七、这轮没做的

- **iQ-R/iQ-L 工程的注释未验**：本机 23 个工程全是 FX5U，1.98.0 那个「82% 措辞不同」在别的系列上是否成立还不知道。没有样本，做不了。
- **不给名称行直接印完整内容**：那要 `devices()` 的完整解析（0.87s），而 `--search` 一次可能有 310 个编号（`定位`），把 310 行印出来没有意义。指路比代劳合适。
- **`定位` 这类宽查询会报「310 个编号」**：数字是真的，但对「我想找定位相关的继电器」帮助有限。没做阈值——按编号数砍会砍掉真正需要的那个。

## [1.99.0] — 2026-11-28

### 改动从哪来

§九十八 98.8 留着一条：`--search` 与 `--device` 之间还没互相指路。动手前先量了一遍，发现缺口比预想的硬——**不是「提示得不够」，是「照着屏幕上印的东西操作会失败」**。

### 一、`--search` 印的页号，`--page` 不认

两张表存的键格式不同：

| 表 | 列 | 写法 |
| --- | --- | --- |
| `TBL_CONTENT` | `CNT_URL` | `text/15002.html` |
| `TBL_FIND` | `FND_HTML` | `15002` |

`--search` 走 `TBL_FIND`，印裸页号；`--page` 走 `TBL_CONTENT`，`where CNT_URL=?` **精确匹配**。实测：

```
$ python manual_index.py --search 1秒时钟
JY997D58701-AA  15002  系统时钟中使用的特殊继电器
$ python manual_index.py --page 15002
没有手册包含这一页：15002          ← 而这一页就在库里
```

也就是说 **`--search` 印出来的每一个页号，用户都传不进 `--page`**。`--tables` 同一个坑。这正是 1.97.0 记过的那条坑（跨表比先对齐键格式）——那次是**我自己量覆盖面时踩的**，这次是**用户照着输出操作时踩的**，同一个根因。

修法：`_page_url_variants()` 两种写法都试（`text/…` 直接命中，否则补 `text/….html` 再试一次），`--page` 与 `--tables` 都走它；真查不到时把两种写法说出来，别让人以为页号错了。

### 二、两条命令给的东西不重叠

| 命令 | 回答什么 |
| --- | --- |
| `--search 电池过低` | 哪一页提到过这几个字（16 段名称行） |
| `--device 电池过低` | `SM51`/`SM52`，FX5S ×、FX5UJ ×、FX5U/UC ○，`R` |

搜名称拿到的那 16 段里**一个支持型号都没有**——而「这颗 CPU 支不支持」正是用户下一步要问的。所以 `--search` 命中名称行时补一句：

```
这次命中里有 24 段是特殊继电器/寄存器的**名称行**（`SM412 1秒时钟` 这种，共 3 个编号），
那是一览表里的一行，只有编号和名称。
完整行（支持型号、读写属性、`详细` 内容）用 `--device <编号>`：`--device SM409`、`--device SM410`、`--device SM412`。
```

`--device` 末尾反过来给：

```
正文段落用 `--search <名称>`（如 `--search 1秒时钟`）；整页原文用 `--page <页号>`
——上面那些 `text/2B003.html` 直接可以传。
```

### 三、判「是不是名称行」按页判，不按编号猜

候选 = 段落正文以 `SM`/`SD` 编号开头。这个正则单独用**精度只有 71%**（`脉冲输出` 的 39 段候选里只有 2 段真在表里——`Y0 脉冲输出` 是指令表里的操作数行）。所以再加一道**页**的判断：这一页是不是软元件一览表。

| 做法 | 成本 | 覆盖 |
| --- | --- | --- |
| 全量解析 `devices()` | 0.87s | 4531 行 / 304 页 |
| **SQL 标志列筛页**（`支持的CPU模块` / `设置侧`） | **0.35s** | **304/304 = 100%** |

筛子多出 92 页（有标志列但整页是说明文字），多出来只让判断偏宽、不漏判——这个方向是安全的。而且「只解析标志页」与「全量解析」的结果**完全一致**（4323 个键、行数也一致），所以没必要为 0.16s 去解析全库。

三处实测：

- **只认 `SM`/`SD`**：放开到任意两字母，`脉冲输出` 精确率 18%；收窄后 82%，其余九个查询全 100%。
- **只筛有候选的那几本**：97 本全筛 0.35s，`脉冲输出` 只有 4 本有候选——全筛等于为一句不会打印的话付钱。实测 `--search` 从 0.47s → **0.55～0.60s**（只加 0.10s），没有候选的查询仍是 0.44s。
- **名称行要在全部命中里数**：`出错代码` 有 108 段名称行、全排在显示的前 20 段之后，只数显示的部分会得出「没有」。

### 四、段数与编号数不是一个数

第一版把编号数印成段数：

```
上面有 3 段是…名称行        ← 实际是 48 段、3 个编号
```

一格能挂多个编号（`SM8340、SM8350、SM8360 轴1～3脉冲输出中监视` 是一段三个编号）。**「48 段」被说成「6 段」，比不说更糟**——用户会以为只有 6 处提到过。现在两个数分开印：`24 段 … 共 3 个编号`。

### 五、验收

| 门禁 | 结果 |
| --- | --- |
| 回归 | **853 项**（835 + 18） |
| golden | 17 项 |
| 变异 | 27 项 |
| 触发器 | 30/30 |
| 十项自检 | PASS |

基线不变：0 错误 / 2 警告 / 7 提示。自检 C4 当场抓到三处文档还写着「835 项」——这正是它该做的。

### 六、这轮没做的

- **`--device` 命中 0 行时不给反向提示**：那种情况已经有三条边界说明 + 「可以再用 `--search` 核一遍」，再加一句是噪声。
- **注释 → 手册名称的映射表**：98.6 已记理由，本轮没有新证据推翻它。
- **iQ-R/iQ-L 工程的注释未验**：本机 23 个工程全是 FX5U，82% 那个数在别的系列上是否成立还不知道。

## [1.98.0] — 2026-11-28

### 改动从哪来

§九十七 97.11 挂着「没把撞号表做成数据」——那条不该做（会过期）。于是换了个问法：**`--devices` 印出来的 SM/SD 名字，是从哪来的？**

答案是**工程的软元件注释表**，不是手册。而那张表是 GX Works3 自带的：本机 23 个工程**每个都是 2935 条 SM/SD 注释，逐字相同**——用户一个字都没写过。

### 一、两套名字，多数不一样

拿这 2935 条注释和手册 SM/SD 一览比：

| 口径 | 数 |
| --- | --- |
| 工程注释条数（每个工程） | 2935 |
| 其中编号在手册 SM/SD 一览里也有 | 591 |
| 注释与手册名称**不完全相同** | **486（82%）** |
| 去掉空格/全角空格/`(+0)` 偏移/末尾括注后仍然不同 | 388（占 486 的 80%） |

也就是说**只有两成是格式差异，八成是真的换了个说法**：

| 编号 | 工程注释 | 手册名称 |
| --- | --- | --- |
| `SM0` | 异常检测 | 最新自诊断出错(包括报警器ON) |
| `SM51` | 电池电量不足检测 (状态保持) | 电池过低锁存 |
| `SM56` | 指令执行异常检测 | 运算出错 / 执行指令异常 |
| `SD0` | 最新错误代码 | 最新自诊断出错代码 |
| `SD10` | 错误代码 [0] | 自诊断出错代码 |
| `SD10084` | MELSOFT连接TCP端口号 | MELSOFT连接TCP端口编号 |
| `SD10692` | 通信协议准备就绪 | 通信协议准备完成 |

### 二、照抄注释去手册里搜，九成搜不到

从 486 条里等距抽 40 条，逐条在 FX5 的两本手册里搜原文：**37 条（92%）零命中**。

```
电池电量不足    → 没搜到
STOP触点ON      → 没搜到
IP地址重复时之前连接的节点MAC地址 (+0)  → 没搜到（手册写「先连接的」，且不带 (+0)）
```

**这就是 `--devices` 只印注释的问题**：用户拿到 `SM8013 1秒时钟`，去手册里搜「1秒时钟」搜不到（手册写 `1s时钟`），会以为手册没讲这个继电器。

### 三、还有一类更隐蔽：一条注释挂两个编号

GX Works3 给 `SD10050` 与 `SD10051` 写的是**同一个**「自节点IP地址」，而手册写「自节点IP地址[低位]」与「[高位]」。清单里两行印同一句话，读的人分不出哪个是低位。

现在清单里会标：

```
    SD10050    自节点IP地址         引用×1  ← 与 SD10051 同名
    SD10051    自节点IP地址         引用×1  ← 与 SD10050 同名
```

只对 SM/SD 标：`X`/`Y` 的注释是人写的，两个点都叫「备用」很正常。

**这条在本机 23 个测试工程里一次都没触发过**（每个工程最多用到 8 个 SM/SD，没有撞上的），所以测试只能拿合成数据钉住——文档里如实写「未在真实工程上验过」。

### 四、三个通道都说清来源

- **终端**：`--devices` 末尾加一段注（只在工程里出现 SM/SD 时打）：「SM/SD 这一列是工程的软元件注释（GX Works3 自带 2935 条内置注释），**不是手册里的名称**…查手册用 `manual_index.py --device <编号>`」。
- **Markdown 报告**：内部软元件清单表下面同一段注。
- **CSV**：报表没有表下注脚的位置，所以落到「备注」列：`名称为工程注释，非手册写法`。

CSV 那句是必须的——**交付表会离开这个工具单独传阅**，现场拿到 `SM8013 1秒时钟` 而没有任何提示，就会当成手册原话。

### 改了什么

- **`format_devices()`**：SM/SD 存在时加来源注；`_shared_system_comments()` 标「与 XX 同名」
- **`format_report()`**：Markdown 内部清单表后加同一段注
- **`csv_device_table()`**：SM/SD 行的「备注」列加「名称为工程注释，非手册写法」

### 测试

回归 **830 → 835 项**（+5）：4 条 `format_devices`（有 SM/SD 时打来源注 / 没有时不打 / 一条注释挂两个编号要点出来 / `X`/`Y` 同名不标）、1 条 `csv_device_table`（备注列带「非手册写法」）。

## [1.97.0] — 2026-11-28

### 改动从哪来

§九十六 96.10 挂着两条「没做」：**没把「一对多」写进变体表结构**、**没验 `1次扫描` 那对**。

去看 `1次扫描` 时发现它根本不是「一个词有两种写法」——`SM402` 在 7 本手册里有 **4 种写法**：

| 写法 | 本数 |
| --- | --- |
| `RUN后仅1个扫描ON` | 3 |
| `RUN后仅在1次扫描中ON` | 2 |
| `RUN后仅1次扫描ON` | 1 |
| `RUN后仅在1个扫描中ON` | 1 |

差的不止一个词——`在…中` 是**插入**、`个`/`次` 是量词。词对表（`_NAME_VARIANTS`）按「A 换成 B」建模，装不下这种改写。所以这轮不做「一对多」，改做一件更通用的事：**按编号反查名称**。

### 一、`--device <名称>` 新增「同一编号还叫别的名字」

名称查询只捞**名称含查询词**的行。查 `仅1个扫描` 只看到 3 本，另外 4 本的名字里没有这几个字——用户以为这一族只有 3 本手册有。

现在会在结果后面补一段：

```
同一编号在别的手册里还叫别的名字（名称里没有「仅1个扫描」，所以没出现在上面）：
  SM402 → RUN后仅在1次扫描中ON（2 本） ｜ RUN后仅1次扫描ON（1 本） ｜ RUN后仅在1个扫描中ON（1 本）
**这不是两个继电器**：同一个编号改了叫法。按编号查会把所有叫法一起列出。
```

按编号查（`--device SM402`）时**不报**这一段——那时所有行都在结果里，「各手册差异」已经数出「有 4 种名称」。

### 二、但「同一个编号」不等于「同一个东西」

做完上面那段，随手用 `--device 出错` 试了一下，报出来的第一条是：

```
SD1618 → 轴1当前速度（1 本）
```

而 `SD1618` 在 iQ-R 三本里是**在线模块更换出错原因**（`内容`：`0：正常动作 0以外：出错原因`）。这不是改名，是**编号撞车**——`SH082170CHN-H` 是 **iQ-L** 手册，iQ-L 里 `SD1618` 是另一个寄存器。

按「同一个继电器改了叫法」报出去就是编造。所以加了区分：

- `_same_thing()`：比两个名称的 `详细` 与 `内容`，字符二元组重合率 ≥ 0.4 算「同一件事」。
- `[图]` 与过短的 `内容` 不参与比较——`SM6300、SM6340…` 那一格里 A/D 转换完成、D/A 允许、温度转换完成**都印 `[图]`**，按 `内容` 比会得出「三个名字是同一件事」。
- 两个字段取最大值：`SD1350`「CPU模块的备份执行中标志」与「控制器备份执行中标志」的 `详细` 差很远、`内容` 却逐字相同（1.00）；`SM402` 相反，`内容` 都是 `[图]`、`详细` 才一样（0.71～0.89）。

判成「对不上」的单独一段，措辞是**hedged** 的：

```
**名称差很远，未必是同一个东西**（`详细`/`内容` 都对不上）：
  SD1618 → 轴1当前速度（1 本）
**同一个编号不等于同一个东西**：可能是不同系列里编号撞车，也可能只是改写——看 `--device <编号>` 的 `内容` 列再下结论。
```

为什么 hedge：30 个「对不上」的名称对里，`SM1512`「有效化」/「启用」其实是同一件事的改写——**判据有假阴性，所以不下结论，只把疑点摆出来**。

### 三、撞号有多少

| 口径 | 数 |
| --- | --- |
| 本机 SM/SD 编号总数 | 1934 |
| 有 ≥2 种名称的编号 | 214 |
| 其中跨 ≥2 本手册 | 170 |
| 其中有一对名称 `详细`/`内容` 对不上 | **26** |

撞号主要发生在 iQ-R 与 iQ-L / MX 之间（`SM1616` 在线模块更换有效标志 vs 轴1BUSY、`SM953` CPU模块的有无备份出错标志 vs 控制器的备份错误有无标志…）。**同一个编号在不同系列里含义可能完全不同**——这条以前没写进文档，现在 `--device <编号>` 的「有 N 种名称」后面会跟一句「注意」。

### 四、把 `1次扫描` 的暂缓理由改成真话

`_VARIANT_DEFERRED` 原来写「要先把 `_name_variant` 改成返回列表」——那条 **1.96.0 就做完了**，留着就是假话（而且没人会去核对）。现在写的是真原因：

> 同一个编号在 7 本手册里有 4 种写法…差的不止一个词——`在…中` 是插入、`个`/`次` 是量词，词对表装不下；已由「同一编号在别的手册里还叫别的名字」覆盖

补了一条测试钉住 `assertNotIn("要先把", …)`：**理由过期要能被门禁抓住**，不能只靠下次有人翻到。

### 五、顺手量了 `--search` 的覆盖面

一直没人量过 `TBL_FIND`（段落索引）到底覆盖了多少正文。这轮量了：

| 口径 | 数 |
| --- | --- |
| `TBL_CONTENT` 里的 HTML 页 | 14107 |
| 没进 `TBL_FIND` 的 | 336 |
| 其中正文 ≤50 字（章节扉页） | 319 |
| 其中封面（57～72 字标题/文件号） | 17 |

**正文没有漏**：未索引的全是空页与封面。`--search` 的「段落级」限制是「跨段落结论给不了」，不是「有些页搜不到」。

（中途量错过一次：`FND_HTML` 是 `08000`、`CNT_URL` 是 `text/08000.html`，没归一化直接比得出「只覆盖 17% 字符、29% 页面」——那是键格式不同，不是覆盖缺口。**两库对同一页的标识格式要先对齐再比。**）

### 改了什么

- **`_other_names()`**：同一编号的「别的叫法」，分 `same` / `different` / `unknown` 三桶；排除已命中、变体可达、以及「一本手册里该编号有多个名字」（一格多用途）
- **`_same_thing()` / `_bigrams()`**：`详细` + `内容` 的字符二元组 Jaccard，阈值 `_TEXT_ALIKE = 0.4`；`[图]` 与 <4 字的 `内容` 不参与
- **`_device_group_report()`**：`有 N 种名称` 后面加「注意」行（名称差很远时）
- **`--device` 名称查询**：一遍解析顺手攒 `by_code`（编号 → 名称 → 本数/详细/内容），不额外开库，耗时 1.17s → 1.12s
- **`--json`**：多 `other_names` 字段，每项含 `code` / `same` / `different` / `unknown`
- **`_VARIANT_DEFERRED`**：`1次扫描` 的理由改成真话

### 测试

回归 **817 → 830 项**（+13）：8 条 `_other_names`（列出查不到的叫法 / 撞号分桶 / 判不了分桶 / 变体可达的不重复报 / 无关编号不报 / 一格多用途剔除 / 全部可见时为空 / `_dev_by_code` 辅助）、2 条 `_device_group_report`（撞号要提示 / 改名不误报）、3 条真库（`--device 仅1个扫描` 列出三种叫法 / `--device SD1618` 提示撞号 / `--device 出错代码` 不重复报 / `--json` 三桶都在）、1 条改写的暂缓理由测试（含 `assertNotIn("要先把")`）。

## [1.96.0] — 2026-11-28

### 改动从哪来

§九十五 95.9 挂着一条「没做」：**第 2 关没有比例阈值**。`函数`/`功能` 是 6 本单侧 vs 3 本两种都用，`CPU模块`/`控制器` 是 7 本单侧 vs 61 本两种都用——两者都「有单侧」，结论却相反，靠人看着判够不够多。

这轮先把这条变成代码，顺手做成一条能重推候选的命令，结果立刻揪出一对**已在库里、但一半写法提示不到**的词。

### 一、第 2 关有了比例阈值：单侧率 ≥ 25%

「有单侧手册」这个判据太宽——几乎任何一对近义词都能找到一两本只用一侧的。真正决定「提示有没有用」的是**单侧占多大比例**：

```
单侧率 = (只用 A 的本数 + 只用 B 的本数) / (用到这个词对的本数)
```

定在 `_VARIANT_MIN_ONE_SIDED = 0.25`。实测四个点定出的位置：

| 词对 | 单侧率 | 结论 |
| --- | --- | --- |
| `冲击`/`扰动` | 82% | 收 |
| `IP地址`/`网络设置` | 71% | 收 |
| `函数`/`功能` | 59% | 收 |
| `出错`/`错误` | 41% | 收 |
| `个`/`次` | 22% | 判掉 |
| `CPU模块`/`控制器` | 10% | 判掉 |
| `定`/`置`、`出`/`行` | 0% | 判掉 |

收的四对最低 41%，判掉的三对最高 22%，中间留了 19 个点——阈值落在这个空档里，不是贴着某个样本定的。

### 二、`--variant-candidates`：候选从数据里重推

新增命令，把「找候选」从手工查库变成一条能复跑的命令（全库 4.4s）：

```
$ --variant-candidates
词对                   名称层    只用A    只用B    都用     单侧率    结论
出错/错误                59     13     15     40        41% 已收录
CPU模块/控制器            21      3      4     61        10% 不达标（第 2 关）
函数/功能                5      0     41     29        59% 已收录
IP地址/网络设置            3     23      1     10        71% 已收录
个/次                  3      5     13     63        22% 不达标（第 2 关）
冲击/扰动                2     18      0      4        82% 已收录
1次扫描/在1个扫描中          2     13      5      6        75% 暂缓：…
RUN/运行               2     26     21     36        57% 人工否决：…
1次扫描/在1次扫描中          2     10      0      9        53% 暂缓：同上
CPU模块的/控制器           2      1     15     50        24% 不达标（第 2 关）
定/置                  2      0      0     81         0% 不达标（第 2 关）
出/行                  2      0      0     81         0% 不达标（第 2 关）
```

「结论」列把四关的判定**当场写出来**，不达标的注明卡在第几关、暂缓/否决的带理由——下次不用重新判一遍。

### 三、新收一对：`IP地址` / `网络设置`

名称层 3 个编号（`SM1523`、`SD1526`、`SD1527`），是**同一块系统存储器改了名**：

- `SD1527` 的 `详细` 在两批手册里都写「(与SM1523联动)」——区域名换了、联动关系没换。
- `0H`/`200H`/`400H` 三个值的意思逐字相同：无出错 / 清除出错 / 正在执行写入处理，因此不能执行清除处理。
- 段落层：**23 本只用「IP地址」**、1 本只用「网络设置」、10 本两种都用，单侧率 71%。

第 3 关（两词指同一件事）靠的是**联动编号与值含义对得上**，不是靠名字像。顺带一提：`SM1523` 的 `内容` 列在两批里确实不同（「无出错」vs「无错误」）——**同一列里出现的差异正是这一对词本身**，拿它当「两处相同」的证据会自我循环。

### 四、`RUN` / `运行` 进黑名单

名称层 2 个编号、单侧率 57%，**数字全部达标**。判掉的理由不在数字里：`RUN` 是状态名（`RUN`/`STOP`），`运行` 是通用动词，正文里大量非对应出现——搜「运行」会把「运行中」「运行模式」全捞进来，那不是同一个词的两种写法。

**四道关里第 3 关（指同一件事）只能人看原文，这条就是它的实例。**

### 五、`1次扫描` 的两个异体暂缓

`1次扫描` 有**两个**异体写法：`在1个扫描中`、`在1次扫描中`。`_NAME_VARIANTS` 每词只存一个异体，要支持「一对多」才能收——本轮只把「多写法」的能力做出来了（见下一节），这对留到下一轮验。

### 六、真 bug：一句里两个变体词时，一半写法提示不到

`_name_variant` 是「全部换掉」：`IP地址存储区域清除错误` → `网络设置存储区域清除出错`。

但**另一批手册未必两个词都换过**——它们用「IP地址存储区域」+「出错」，或者「网络设置存储区域」+「错误」，库里**没有** `网络设置存储区域清除出错` 这个混合写法。于是：

| 写法 | 本机段数 | 旧代码提示 |
| --- | --- | --- |
| `IP地址存储区域清除错误`（用户搜的） | 1 | — |
| `IP地址存储区域清除出错` | 7（4 本） | 提示到 |
| `网络设置存储区域清除错误` | 4（2 本） | **一次都提示不到** |
| `网络设置存储区域清除出错` | **0** | 旧代码换出来的就是它 |

`alt_total = 0` → 整段提示不打印。**2 本手册的写法静默隐形**，而且用户完全没有任何线索。

改成 `_name_variants(text)` 返回**一组**写法：逐个变体词各换一次，再补上全量换一次，去重去原串。`--search` 与 `--device` 都改成遍历这一组、**各自记账**（不能把两个异体的段数加起来——用户没法拿一个和去换词）。

修复后：

```
另有 4 本手册在「IP地址存储区域清除出错」下能搜到、在「IP地址存储区域清除错误」下**零命中**：…
另有 2 本手册在「网络设置存储区域清除错误」下能搜到、在「IP地址存储区域清除错误」下**零命中**：…
```

### 改了什么

- **`_VARIANT_MIN_ONE_SIDED = 0.25`**：第 2 关从「有没有单侧」变成「单侧占比够不够」
- **`_variant_candidates()` + `--variant-candidates`**：候选从名称对齐重推，四关结论当场打出
- **`_NAME_VARIANTS`**：3 对 → 4 对（加 `IP地址`/`网络设置`）
- **`_VARIANT_BLOCKLIST`**：加 `RUN`/`运行`
- **`_VARIANT_DEFERRED`**：加 `1次扫描` 的两个异体，附「卡在哪」的理由
- **`_name_variants()`**：新增，返回一组写法；`_name_variant()` 保留为「最全的那一个」
- **`--search` / `--device`**：遍历全部变体，逐个别报；`--search --json` 的 `variant`/`variant_total` 两个字段换成 `variants` 数组（每个变体一份 `only`/`both`/`total`）

### 测试

回归 **808 → 817 项**（+9）：6 条 `--variant-candidates`（已收录对标注 / 共存对判掉 / `RUN` 黑名单 / 多写法暂缓 / 单本手册对跳过 / CLI 打表）、1 条 `_name_variants` 逐个换法（含「只有一个变体词时不报两遍」）、1 条真库（`--search IP地址存储区域清除错误` 两种换法都提示、混合写法不提示）、1 条 `--search` 措辞（`both=0` 时不打「另有 0 本两种都用」）。

## [1.95.0] — 2026-11-28

### 改动从哪来

§九十四 94.9 挂着一条「没做」：**没验 `--search` 的词形漏检是不是只有 `出错`/`错误` 这一对**。这轮先立判据、再从数据里找候选，不靠猜。

### 一、四道关，三道能自动查

| 关 | 判据 | 能不能自动查 |
| --- | --- | --- |
| 1 | 名称层有 **≥2 个**编号只差这一处 | 能 |
| 2 | 段落层存在「只用 A、一次 B 都没有」的手册 | 能 |
| 3 | 两词在这些行里**指同一件事** | **只能人看原文** |
| 4 | 不是反义或不同通道 | 能（靠人判定的黑名单） |

第 1 关的「≥2 个」是这轮定的：**一个样本能被「翻译手滑」完整解释，不是系统性用词差异**。

### 二、候选怎么来的：从名称对齐里反推

不猜词，反过来做——对同一编号在不同手册里的名称两两比对，取出「只差一处连续替换」的部分，再统计：

```
出错 → 错误            59 个编号
CPU模块 → 控制器        21
A/D → D/A              12
函数 → 功能             5
A/D转换 → D/A输出       4
个 → 次                 3
IP地址 → 网络设置        3
标度 → 比例缩放          1
启用 → 有效化            1
报警 → 警告              1
```

### 三、过了关的：加两对

- **`函数` / `功能`**：名称层 5 个（`SD648`～`SD651` 函数/功能存储器容量、`SD1200` 数据记录 函数/功能存储器使用状况）。段落层「函数存储器」271 段、「功能存储器」105 段，**6 本只用前者**、0 本只用后者。搜「功能存储器」漏 6 本。
- **`冲击` / `扰动`**：名称层 2 个（`SM792` PID无冲击/无扰动处理、`SM794` 同）。段落层「冲击」228 段、「扰动」**只有 10 段**，**18 本只用「冲击」**、0 本只用「扰动」。问「PID 无扰动处理」只看到 10 段就以为手册没细讲，实际 18 本手册用的是「冲击」。

### 四、没过关的，每一对都有理由

- **`A/D` / `D/A`**：第 1 关过（12 个编号）、第 2 关过（有单侧手册）、**第 4 关拦下**。这是模拟量输入/输出的两个方向——`SD6020` 是 A/D 结果、`SD6180` 是 D/A 设定。当变体会把「输入值」换成「输出值」，给出**反的答案**。形状一样、意思相反，这是最容易混进去的一类。
- **`CPU模块` / `控制器`**：第 1 关过（21 个编号，iQ-R/iQ-L 把 CPU 改称「控制器」）、**第 2 关不过**——段落层 **61 本两种都用**，只有 3+4 本单侧。搜哪个词都能命中，提示只是噪声。**名称层像、段落层不像，就不收。**
- **`报警` / `警告`**、**`启用` / `有效化`**、**`标度` / `比例缩放`**：第 1 关不过，各只有 **1 个**编号。而且「报警器」与「警告」在手册里是两个概念，混用更像翻译不一致。
- **`软元件` / `设备`**、**`锁存` / `保持`**、**`复位` / `清除`**：第 1 关不过，同号异名 **0 个**，三对都在同一本手册里共存。

### 五、多对一起换

`_name_variant` 原来命中第一对就返回。现在**全部换**：`函数存储器出错` → `功能存储器错误`——只换一对会得到 `功能存储器出错` 这种库里不存在的混合写法，查出来零命中反而更迷惑。

### 六、顺手把两处「整本统一」改成数出来的

`--device` 与 `--search` 的提示原来都带一句「本机手册在这个词上是**整本统一**的」。这句只对 `出错`/`错误` 在 SM/SD 名称层验过（8 本零交叉），换一对词就未必成立——`函数`/`功能` 就有 3 本两种都用。

现在改成：

- `--search`：「本机有 18 本手册全书一次「扰动」都没有（**另有 4 本两种都用**）」——两个数都是查出来的。
- `--device`：「另有 6 行只在「出错解除」这种写法下能查到，来自 4 本手册」+ 仅当真有「两种都有」时才附「（另有 N 本两种写法都有）」，避免打出「另有 0 本」。

### 改了什么

- **`_NAME_VARIANTS`**：从 1 对扩到 3 对，每对附名称层与段落层的实测数字，以及**不收的那几对为什么不收**
- **`_name_variant()`**：全部替换，不再「命中第一对就返回」
- **`--device` / `--search` 提示**：删掉「整本统一」，改成数出来的「另有 N 本两种都用」

### 测试

回归 **800 → 808 项**（+8）：6 条纯函数（三对都认 / 一句多对全换 / 反义对 `A/D`·`D/A` 不收 / 单样本对不收 / 共存对 `CPU模块`·`控制器` 不收 / 旧的三对仍不收）、2 条真库（`--search 扰动` 提示 18 本 / 多数词不提示 / `--device` 不打「另有 0 本」）。

## [1.94.0] — 2026-11-28

### 改动从哪来

§九十三 93.10 挂着一条「没做」：**没把变体提示推广到 `--error` 与 `--search`**。这轮先去看 `--search`——它是段落级全文检索，词形差异的影响应该比 `--device` 更大。

比预想的大得多：**半个库是隐形的**。

### 一、先排除 `--error`

`--error` 只接受 4 位十六进制（`--error 1080`），不接受名称：

```
$ --error 出错代码
「出错代码」不像错误代码——手册写 4 位十六进制，如 `1080H`。
```

按编号查不受用词影响，**不需要变体提示**。93.10 里把两个并列，实际只有 `--search` 需要。

### 二、`--search` 的漏检规模

`--search 出错代码` 与 `--search 错误代码` 逐本对比（段数）：

| 只在「错误代码」下命中 | 段数 | 只在「出错代码」下命中 | 段数 |
| --- | --- | --- | --- |
| `SH082645CHN-D` | 863 | `SH081322CHN-V` | 491 |
| `SH082172CHN-C` | 512 | `IB0300534CHN-H` | 375 |
| `BCNP59991224-A` | 143 | `JY997D65001-S` | 313 |
| …（共 24 本） | 合计 4951 | …（共 27 本） | 合计 3219 |

**搜「出错代码」时 24 本手册完全隐形，搜「错误代码」时 27 本完全隐形。** 两边都能命中的只有 10 本。

### 三、`--device` 的结论不能直接搬过来

上一轮测的是 **SM/SD 一览表的名称**，结论是「8 本零交叉」。全文层面**不是**这样：

- 只用「出错」的：`JY997D58901-Y`（1500 段 / 61 段）、`SH081322CHN-V`（1564 / 26）、`IB0300534CHN-H`（683 / 1）……
- 只用「错误」的：`SH082635CHN-E`（73 / 2861）、`SH082172CHN-C`（623 / 941）……
- 两种都用的：FX5 应用篇（601 / 462）、`SH081316CHN-S`（1540 / 47）……

所以提示的措辞不能写「整本统一」——那是**过度声称**，实际有 10 本两种都用。现在写的是「本机有 24 本手册整本只用「错误代码」、一次「出错代码」都没有（**另有 10 本两种都用**）」，两个数都是**查出来的**，不是写死的。

### 四、提示长什么样

```
另有 24 本手册在「错误代码」下能搜到、在「出错代码」下**零命中**：
BCNP59990355-D（38 段）、BCNP59990358-D（34 段）、BCNP59990571-D（24 段）、
BCNP59991212-C（73 段）、BCNP59991215-A（97 段）…等 24 本（合计 4951 段）。
本机有 24 本手册整本只用「错误代码」、一次「出错代码」都没有（另有 10 本两种都用），
所以只搜一个词会漏掉那 24 本。
换 `--search 错误代码` 查那一批（两次结果不重复、都要看）。
```

三条口径：

- **只报「零命中」的书**。两边都能搜到的那 10 本不报——那些书没有漏，报了只是噪声。
- **段数是全库段数，不受 `--limit` 影响**。用截断后的长度算会把 863 段说成 1 段。所以 `search_multi` 同时返回 `hits` 与 `counts`，计数单独数一遍。
- **零命中场景改口径**。原来的「没搜到」后面接「另有」读起来像前面有东西——现在分两支：有命中时说「另有 N 本」，一个都没命中时说「但「错误代码」在 N 本手册里能搜到」。

### 五、一次扫表，不扫两遍

变体要同时查两份。分两次调用 `search` 就是把 2–4 万行的 `like` 做两遍（全库实测 0.42s → 0.84s）。改成 `search_multi(keywords, limit)`：一个 `or` 扫一遍，再在 Python 里按词分桶。`search()` 保留，退化成单词调用。

### 改了什么

- **`Catalog.search_multi(keywords, limit)`**：一次扫表搜多词，返回 `({词: [命中…]}, {词: 全库段数})`
- **`Catalog.search()`**：改为 `search_multi([keyword], limit)[0].get(keyword, [])`，签名与返回值不变（8 处调用与 1 条测试都没动）
- **`--search` 分支**：词形变体一起扫；收集「只在变体下命中」的手册与段数；`--json` 多两个字段 `variant` / `variant_total`
- **零命中分支**：从「没搜到」一句，变成「没搜到」+「但另一个写法有 N 段」

### 测试

回归 **794 → 800 项**（+6）：4 条 `search_multi` 真库（计数不受 `limit` 影响 / 两个词各归各的桶 / 空词表不拼坏 SQL / `search` 仍返回裸列表）、3 条 CLI（提示段出现且合计段数 > `limit` / 无变体词不提示 / 措辞含「两种都用」且不含「整本统一」）。

### 一个自己抓到的过度声称

第一版提示写的是「本机手册在这个词上是**整本统一**的——用「出错」的那几本一次「错误」都没有，反之亦然」。这话在 `--device` 上成立（8 本零交叉），在全文层面**不成立**：10 本两种都用。写测试时专门加了一条 `assertNotIn("整本统一", out)` 钉住它——**上一轮成立的结论，换个层面就不一定成立**，措辞要跟着数据走。

## [1.93.0] — 2026-11-28

### 改动从哪来

§九十二 92.11 挂着两条「没做」：**`SM`/`SD` 的跨手册逐字段对账**（`SD11` 在 4 本 iQ-R 手册里措辞不同，能并排看到但没做差异定位）、**错误代码表没往双形状结构上靠**。这轮做前者。

做之前先量了一遍「同一编号在库里出现几次、几次真的一样」：748 组多行，只有 48 组逐字段全同。看起来该做的差异报告规模很大——但真正有价值的只有一类。

### 一、先排除「一格多用途」这种假差异

FX5 应用篇里 `SM6300、SM6340、SM6380、SM6420` 这一个编号格挂着**三行不同功能**：

```
A/D转换完成标志        监视A/D转换的状态。 对象： FX5-4A-ADP(CH1、CH2)、FX5-4AD-ADP
D/A转换允许/禁止设置    设置是允许还是禁止D/A转换。 对象： FX5-4A-ADP(CH3、CH4)…
转换完成标志           监视温度转换的状态。 对象： FX5-4AD-PT-ADP、FX5-4AD-TC-ADP
```

三行共用一个编号格，是因为那张表把四个通道并成一格。拿它们互相比会得出「名称、内容全不同」——**那不是手册说法不一致，是一格三用途**。

判据：**只有跨手册才比**。一个编号只出现在一本手册里，就不存在「两种写法」这回事。

### 二、剩下的才是真差异：`SD11` 有两个名称

```
SD11 有 2 种名称：自诊断出错代码（3 本） ｜ 自诊断错误代码（4 本）
SD11「自诊断出错代码」3 组 / 3 本
  详细：3 种写法（`--manual` 逐本看）
  设置侧：S(发生出错时) ｜ S(出错时)
  CPU：ALL ｜ （该表未列）
SD11「自诊断错误代码」2 组 / 4 本
  详细：2 种写法（`--manual` 逐本看）
```

`SM51` 更典型：8 本手册都叫「电池过低锁存」，只有 `详细` 和 `设置侧` 措辞不同——`CPU模块的电池电压` / `控制器的电池电压`、`S(发生出错时)` / `S(发生错误时)` / `S(出错时)`。

### 三、「出错」和「错误」是整本手册统一选的

顺着 `SD11` 的两个名称查下去，发现一件比差异报告更有用的事：**用词是按整本手册统一的，不是按条目随机**。

| 用「出错」 | 次数 | 用「错误」 | 次数 |
| --- | --- | --- | --- |
| `JY997D58701-AA`（FX5） | 89 | `SH082170CHN-H`（iQ-L） | 63 |
| `SH081316CHN-S` | 68 | `SH082642CHN-D` | 50 |
| `SH082494CHN-F` | 55 | `SH082635CHN-E` | 48 |
| `SH082489CHN-H` | 52 | `SH082504CHN-B`（SIL2） | 43 |

**8 本手册零交叉**：用「出错」的四本一次「错误」都没有，反之亦然。**61 个编号**在两批手册里只差这一个词（`SM0` 最新自诊断出错/错误、`SM50` 出错解除/错误解除、`SM61` 输入输出模块校验出错/错误…），零例外。

后果：`--device 出错代码` 只看得到「出错」那批，`--device 错误代码` 只看得到另一批，**两批不重叠**，而用户无从知道。现在查询后会说：

```
另有 82 行只在「错误代码」这种写法下能查到，来自 5 本手册。本机手册在这个词上是
**整本统一**的——用「出错代码」的那几本一次「错误代码」都没有，反之亦然，所以换
一个词查会看到另一批。
换 `--device 错误代码` 查那一批（两次结果不重复、都要看）。
```

**不合并结果**：报「另有 N 行」并给出命令，不把两批塞进同一个列表——它们是两个词，不是同义词的两种拼写。

### 四、为什么不把「复位/清除」也算变体

试过三对：`软元件`/`设备`、`锁存`/`保持`、`复位`/`清除`。三对都**在同一本手册里共存**，而且「同号异名且差在这两组词」的编号是 **0 个**。把它们当变体只会制造假命中。变体表只收实测成立的那一对，并在注释里写明为什么另三对不收。

### 五、顺手挖出一个假否定：编号格粘着脚注标记

做分组时发现 `SM953` 有「3 种名称」，第三种是 `CPU模块的有无备份出错标志 *1`——`*1` 是脚注标记，不是名称的一部分。

再一查：**3 行**的编号格、**126 行**的名称格末尾粘着 `*1`/`*2`。于是：

```
$ python scripts/manual_index.py --device SM8046
本机 97 本手册里没有「SM8046」。
```

而 `text/2B011.html` 里明明白白一行 `SM8046 *1 | STL用：有STL状态ON`。`--device-list SM804` 同样漏掉 `SM8046`/`SM8047`。

**这是假否定，而且是最坏的那种**——输出还附了三段「没查到不等于不存在」的边界说明，看起来像查过了。

修法：解析时剥掉**末尾**的脚注标记（`_strip_mark`），中间的星号不动（全库 0 个）。标记本身不丢——`notes` 是按**原始**行取的，`脚注 *1 仅使用STL指令时有效。` 照样打印。

### 改了什么

- **`_DEVICE_ROW_FIELDS` / `_device_signature()`**：一条 `SM`/`SD` 行的指纹，**不含 `page`/`manual`**（同一行印在不同页不代表内容不同）
- **`_group_device_hits()`**：逐字段相同的并成一组；`count` 数**行**、`keys` 可重复（同一本印两遍是两行，不是一本）
- **`_device_group_report()`**：只比**跨手册**的组；先报「N 种名称」，再逐名比字段；短值（≤24 字）全列、长值报「N 种写法」
- **`_DEVICE_FIELD_LABELS`**：字段名翻中文，跟输出里的 `详细：`/`设置侧：` 对得上
- **`_print_device_rows()`** 改成接收**组**：一段一行，其余手册号写在抬头后（`（另有 1 行逐字段相同：SH082494CHN-F）`）
- **`_NAME_VARIANTS` / `_name_variant()`**：名称查询的词形变体提示；**只扫一遍**（两个词一起筛），分两遍扫会把 4438 行的解析做两次（1.2s → 2.4s）
- **`_strip_mark()`**：剥掉粘在末尾的脚注标记，`_device_table` / `_register_table` 都用
- **抬头**：`命中 8 行` → `命中 8 行 / 5 段`

### 测试

回归 **777 → 794 项**（+17）：9 条纯函数（指纹忽略页码 / 合并同内容 / `keys` 可重复 / 单本不报差异 / 短值全列 / 长值折叠 / 空列标「该表未列」 / 多名称先报 / 剥标记只剥末尾 / 变体只认实测的那一对）、8 条真库（`SM51` 8 行并 5 段 / `SD11` 两种名称 / `SM6300` 不报差异 / 词形提示 / 无变体不提示 / `SM8046` 可查 / 脚注不丢 / `--device-list` 含标记行）。

## [1.92.0] — 2026-11-28

### 改动从哪来

§九十一 挂着一条「没做」：**这套「逐字段指纹 + 差异定位」现在只用在中断表上，`SM`/`SD` 一览（1097 行）和错误代码表（6570 行）都还没做过跨手册对账**。这轮去做 `SM`/`SD`。

结论不是「说法不一致」，是**一千五百多个编号压根没被解析到**。

### 一、1503 个编号在表里，但 `--device` 查不到

`--device` 声称覆盖「全库 41 页 / 53 张表 / 1097 行」。拿手册原文反查：iQ-R 附5「特殊寄存器一览」里明明白白印着 `SD11`，`--device SD11 --series iQ-R` 却回「没查到」。

原因是 `devices()` 的前置过滤只认一个词：

```python
if "支持的CPU模块" not in raw:   # 1.92.0 之前
    continue
```

`支持的CPU模块` 是 **FX5 那张表独有**的列名。iQ-R 的页标题写的是「特殊寄存器一览」，一个都不命中——**整页跳过，不是解析失败**。全库 4775 行里只看得到 1097 行。

上一轮 §八十七 写下的结论「非 FX5 系列手册里没有 SM 一览表」**是错的**。当时用 `"特殊继电器" in raw` 去搜，搜不到就记成「没有」——页标题叫「特殊寄存器一览」，差一个词。

### 二、两套表结构，不是一套

| | FX5 应用篇（`shape="fx5"`） | iQ-R/iQ-L/MX 附5（`shape="register"`） |
| --- | --- | --- |
| 表头 | `编号/名称/内容/支持的CPU模块×N/R/W` | `编号/名称/内容/详细内容/设置侧(设置时间)/CPU` |
| 行数 | 1097（1 本，41 页） | 3341（8 本，263 页） |
| 型号粒度 | `FX5S`/`FX5UJ`/`FX5U/ FX5UC` 逐型号 ○/× | `CPU` 列是**类别**：`ALL`/`Rn`/`RnP`/`RnPSF` |
| 读写 | `R`/`W`/`R/W` | **没有**，只有 `设置侧`：`S(...)`/`U`/`U/S` |

三处语义不同、**不能互换**：

- **`设置侧` 不是 `R/W`**：`S(发生出错时)` = 系统写、`U` = 用户写、`U/S` = 双方都能写。「谁能写」和「你读还是写」不是一回事，硬映射会在 `U/S` 上给出错答案。`rw` 留空、`setter` 原样给。
- **`CPU` 列不是型号**：`Rn` 是一族 CPU 的类别，不是 `R04CPU`。塞进 `support` 就等于把类别冒充型号。3341 行里只有 666 行印了这列。
- **多一列 `详细内容`**：FX5 没有。有些行的 `内容` 只是名称重复（`最新自诊断出错代码`），真说明在 `详细内容` 里。

### 三、`设置侧` 不是枚举，也不是短词

`S(状态变化)` 835 行、`S(初始)` 649 行、`U` 399 行，但还有 **126 行直接写「与设置No.1的构成相同」**、95 行 `S(状态变化)/U`。最长 34 字：

```
S(电源ON → RUN/STOP → RUN时，每次END *3 )
```

清单视图截到 12 字，硬切剩 `S(电源ON → RU`——看起来像完整短语，140 行都这样。改成带 `…`。

### 四、清单里出现两行一模一样的字

`SD80` 有 5 行（1 行 FX5 + 4 行 iQ-R/iQ-L/MX）。其中两行的 `detail` 不同、其余字段全同。旧去重按**全字段**比，于是打出两行一样的 `S(出错时)`——用户看不出差在哪，也不知道为什么重复。

改成按 `_device_list_projection()`（**打印结果**）比：清单本来就不打 `detail`，按打印结果合并不丢信息（差异在 `--device SD80` 里逐行给）。`×N` 的含义也随之改了——是「库里有 N 行印成这样」，**不是**「N 本手册写法一样」（同一本也可能印两遍）。

### 五、型号缩写前后不一致

只把 `FX5U/ FX5UC` 缩成 `U/UC`，打出 `FX5S○ FX5UJ○ U/UC○`——前两个带 `FX5` 前缀、第三个不带，读起来像三种不同粒度。改成 `FX5U/UC`。

### 六、轴横过来的表故意不收

FX5 指令篇 `text/0C05A.html` 有 8 张 `轴编号|轴编号|轴编号|轴编号|名称|内容` 的表，第 2 行才是 `1|2|3|4`。编号不在同一列，硬收会把轴号当编号。这些编号在应用篇型号列表里都有，`--device SM5500` 照样命中——**「跳过」不等于「查不到」**，两件事分开验。

### 改了什么

- **`_register_table()`**：解析 iQ-R 形状。只认**单 `编号` 列**（`len(at_code) != 1` 直接 `None`），排除含 `支持的CPU模块` 的表，要求有 `详细内容` 或 `设置侧`，编号正则 `S[MD][0-9A-Z～、,，]*`（挡掉图例行的 `项目`/`说明`）
- **`devices()` 双形状**：前置过滤改成 `("支持的CPU模块" not in raw and "设置侧" not in raw)`；`rows = _device_table(...) or _register_table(...)`
- **`shape` 字段**：两种行字段名完全一致（`code/name/content/support/rw/detail/setter/cpu/notes/shape`），另一套留空。有测试守着「每行的键集相同」
- **`_print_device_rows()`**：`shape=="register"` 打「详细/设置侧/CPU（类别，不是具体型号）」，并跳过 FX5 分支
- **`_print_device_list()`**：按 shape 分列；`clip_text()` 截断带 `…`；按打印结果去重
- **图例按 `shapes` 集合动态给**：只有 fx5 / 只有 register / 两种混着，三段不同说法

### 一个数错了（第二次）

`--device-list` 的页脚一度写「逐字段相同的已合并，行尾 `×N` 是「几本手册写法一样」」。改成按打印结果去重之后，这句话**两处都错**：不是逐字段，也不是按手册数。文案跟着实现改。

### 测试

回归 **760 → 777 项**（+17）。删掉两条前提已失效的守卫（`test_only_one_manual_has_sm_sd_tables` 断言「只有 FX5 一本有表」、`test_no_sm_table_is_silently_skipped` 断言「没有表被静默跳过」——两条都被这轮的发现推翻，留着就是**用错的判据守门**）。新增：5 条 `_register_table` 纯函数、4 条真库（两种形状都在 / 字段集一致 / iQ-R 编号可达 / 轴别表故意跳过）、3 条清单视图（无重复行 / 截断可见 / 型号缩写一致）。

## [1.91.0] — 2026-11-28

### 改动从哪来

§九十 90.9 挂着一条「没做」：**iQ-R 那几本手册的中断表内容重复但措辞不同，要不要判定「是不是同一张表」并合并**。这轮去回答它。

### 一、先数清有几张表

实际是 **6 本**（上一轮记成 5 本，漏了 iQ-L 那本），**行数就有 5 种**：

| 手册 | 系列 | 行数 |
| --- | --- | --- |
| `JY997D58701-AA` | MELSEC iQ-F | 29 |
| `SH081316CHN-S` | MELSEC iQ-R | 25 |
| `SH082489CHN-H` | MELSEC iQ-R | 25 |
| `SH082494CHN-F` | MELSEC iQ-R | 25 |
| `SH082170CHN-H` | MELSEC iQ-L | 22 |
| `SH082504CHN-B` | MELSEC iQ-R（SIL2） | 21 |

「全都一样、合并掉」这个假设一开始就不成立。

### 二、两本印了逐字段相同的一张表

按 `(code, cause, priority, order, note)` 逐行做指纹：

```
34e0c7ec20 -> ['SH082489CHN-H', 'SH082494CHN-F']   | 25 行
```

`SH082489CHN-H`（iQ-R **可编程控制器CPU模块**）与 `SH082494CHN-F`（iQ-R **过程CPU模块**）的中断表**逐字段完全相同**——两本手册讲同一颗 CPU 家族的不同型号，中断表原样复用。

### 三、另两本只差两处措辞

`SH081316CHN-S` 与 `SH082489CHN-H` 都是 25 行，逐行对齐后只有 2 处不同：

```
第21行 cause：模块之间同步中断 ｜ 模块间同步中断
第22行 cause：多CPU之间同步中断 ｜ 多CPU间同步中断
```

**编号、优先度、优先顺序全部一致，只删了一个「之」字。** 这是手册改版的编辑痕迹，不是两个不同的中断。

**这条最容易误报**：按行数去重会把两种说法并成一条（读的人以为一本印错）；按「有差异就是冲突」报出去又会让人以为手册互相矛盾。

### 四、真正不同的是另外两张

- `SH082504CHN-B`（SIL2 过程CPU）：21 行，`来自模块的中断`（无「于」），内部定时器那组优先度 **4**
- `SH082170CHN-H`（iQ-L）：22 行，`I0`～`I15` 优先度是 **`5`** 而不是 `5～8`，顺序从 6 起

这两张不能合并，也不是措辞问题。

### 改了什么

- **`_interrupt_signature()`**：逐行逐字段指纹，**不含 `page`**（同一张表印在不同页，页号不同不代表内容不同）
- **`_interrupt_groups()`**：按指纹分组，相同的只打一份，其余并列成「（另有 N 本手册内容逐字段相同：…）」
- **`_interrupt_group_diff()`**：逐行比，**行数不同返回 `None`**（不硬对齐，那只会产出错位的「差异」）
- **`--interrupt` 全表抬头**：从「N 行」改成「N 行，M 本手册有表，K 种内容」；末尾加「各手册差异」，只比行数相同的组
- **单条查询不打差异段**：每组只印一行，差异已经逐组摆在上面

### 一个数错了

抬头一度写成「97 本手册」——数的是传进来的全部手册，不是真的有表的那几本。全库 97 本里只有 6 本印了这张表，`len(entries)` 与 `len([e for e in entries if e[1]])` 差 91。

### 测试

回归 **750 → 760 项**（+10）：7 条纯函数 + 3 条真库。顺手修了一处 `ResourceWarning`——`interrupts()` 会给每本手册都开一次 `-C` 库连接，测试里只 close 有表的那几本会留下几十个未关闭的句柄。

## [1.90.0] — 2026-11-28

### 改动从哪来

§八十七 与 §八十八 连续两轮挂着同一条「没做」：**`--interrupt` 不带过滤时会把 FX5 与 iQ-R 两套表连在一起**（147 行），同一个 `I2` 出现两次、意思完全不同。做过滤要先坐实「手册号 → 型号」。

做之前先看输出，撞见了更要紧的东西。

### 一、iQ-R 的行被贴上了 FX5 的禁止位

`--interrupt` 全表里，iQ-R 的 96 行**也带着 `禁止位 SM8050～SM8055`**。

`_interrupt_disable()` 只接受指针号，**不看这一行出自哪本手册**。那张表是 FX5 的（`JY997D58701-AA` `text/2B011.html` 三行），被无条件贴到了 iQ-R 上。

去 iQ-R 手册核：

```
$ python scripts/manual_index.py --device-list SM --manual SH081316CHN
本机手册里没有以「SM」开头的特殊继电器/寄存器。

$ python scripts/manual_index.py --search "SM8050" --manual SH081316CHN
没搜到「SM8050」。
```

`SH081316CHN-S` 里既没有 SM 一览表、也没有 `SM8050`——iQ-R 的中断允许/禁止走 `DI`/`EI` 与模块参数。**那些行本来不该有这一列。**

这不是「信息不全」，是**编造**。缺功能用户会自己去找；编出来的数用户会直接信。

### 二、型号数据一直在，只是读错了标签

```python
"models": attrs.get("types") or "",   # attrs 来自 <manual>
```

`<manual>` **没有 `types` 属性**。型号在 `<item>` 上：

```xml
<manual manual="JY997D58701" version="AA" series="MELSEC iQ-R_Series_SC"
        title="MELSEC iQ-F FX5用户手册" book="应用篇" />
<category projseries="FX5CPU">
<item series="MELSEC iQ-F" types="FX5S,FX5UJ,FX5U,FX5UC" />
</category>
```

所以 **97 本手册的 `models` 一本不落地全是空串**。`--list --json` 里那个字段从来没填过值。

**没人发现的原因**：它只出现在 JSON 输出里，文本表格不打印；也没有任何测试断言过它非空。「解析出来是空」和「本来就没有」看起来一样。

### 三、`series` 有两个，一个是陷阱

`<manual @series>` 在 `JY997D58701-AA`（**iQ-F FX5** 手册）上写着 `MELSEC iQ-R_Series_SC`——它描述的是 **e-Manual 平台**怎么装载文档，不是文档讲什么产品。拿它判型号会把 FX5 判成 iQ-R。

| 字段 | 例 | 能不能判型号 |
| --- | --- | --- |
| `<manual @series>` | `MELSEC iQ-R_Series_SC` | **不能**（FX5 手册也写 iQ-R） |
| `<item @series>` | `MELSEC iQ-F` | 能，产品系列 |
| `<item @types>` | `FX5S,FX5UJ,FX5U,FX5UC` | 能，具体型号 |
| `<category @projseries>` | `FX5CPU` | 能，粗一档 |

### 改了什么

- **`_parse_mxml` 改读 `<item>` / `<category>`**：`models`（型号列表）、`series`（产品系列列表）、`projseries`、`platform_series`（平台系列，另存不混用）。
- **`_interrupt_disable(code, series=None)` 按家族判**：非 FX5 一律 `None`。
- **`--interrupt` 输出区分家族**：分组头带 `｜ MELSEC iQ-F`；FX5 的 `I6` 说「手册未列——这一组没有单独的禁止位」，非 FX5 说「本手册未给——`SM8050` 系是 **FX5** 的编号，别套到本系列上」。
- **新增 `--series TEXT` 与 `--model CODE`**，对所有查询命令生效、可叠加。`--series` 子串匹配产品系列；`--model` **精确**匹配型号——`FX5U` 是 `FX5UJ`/`FX5UC` 的前缀，前缀匹配会把三个型号混成一个。
- **`--list` 加「系列」列**；`--list --json` 的 `models` 现在 97/97 都有值。

### 实测数据

- 产品系列分布：`MELSEC iQ-R` 46、`MELSEC iQ-L` 19、`MELSEC-Q` 15、`MELSEC iQ-F` 13、`MELSERVO-J5` 12、空 10 ……
- **7 本手册跨多个 `<item>` 系列**（`QnUDVCPU/LCPU用户手册` 同属 Q 与 L；`强化网络安全参考手册` 同属 iQ-F/iQ-L/iQ-R/Q），所以 `series` 必须是列表。
- `projseries` 最多 **6 个并列**（`MXR,MXF,RCPU,LCPU,QCPU,FX5CPU`）。
- 中断表实际在 **5 本**手册里：FX5 一本（29 行）、iQ-R 四本（各 24 行左右，措辞有 `来自模块的中断` / `来自于模块的中断` 的差异）。

### 测试

回归 **742 → 750 项**（+8）：3 条纯解析（合成 mxml，不依赖手册库）、5 条走真库。

## [1.89.0] — 2026-11-28

### 改动从哪来

v1.88.0 收尾时做了一件以前没做过的事：**同步完安装副本，顺手核对两个目录的版本号**。结果发现 `review_program.py` 是 `VERSION = "1.79.0"`，`diag_timeline.py` 是 `1.60.0`，`trace_signal.py` 是 `1.61.0`——三个脚本各自落后了十几版。

再往下查，问题比「忘了改」更根本。

### 一、三个 `VERSION` 常量没人读

这三个常量**声明之后全文再没出现过一次**。不是「写了但没同步」，是**从头到尾的死代码**：没有检查读它（C4 只读 `SKILL.md` / `mitsubishi_mcp_cli.py` / `CHANGELOG.md` 三处），没有输出打印它，没有测试断言它。所以它们停在哪个版本，永远不会有人知道。

**一个没人读的数字，写错了也不会被发现。** 它和「文档里写死的数字没人守」是同一个问题，只是藏得更深——至少文档里的数字还有人看，死常量连看的人都没有。

### 二、全库一个 `--version` 都没有

比死常量更实际的问题是：**用户问不出「装的是哪一版」**。五个脚本没有一个 `--version` 开关，唯一的办法是去翻 `SKILL.md` 的 frontmatter——而 `SKILL.md` 可能是缓存里的旧副本。

这正是三个死常量的镜像：**该有的出口没有，不该有的副本倒有三份。**

### 三、一个数字写五遍，就一定有一遍是错的

原来的分布：

| 位置 | 有检查？ | 有人读？ | 实际值 |
| --- | --- | --- | --- |
| `SKILL.md` `version:` | C4 | 人 | 1.88.0 |
| `CHANGELOG.md` 最新节 | C4 | 人 | 1.88.0 |
| `mitsubishi_mcp_cli.py` | C4 | MCP `clientInfo` | 1.88.0 |
| `review_program.py` | **无** | **无** | ~~1.79.0~~ |
| `diag_timeline.py` | **无** | **无** | ~~1.60.0~~ |
| `trace_signal.py` | **无** | **无** | ~~1.61.0~~ |

六份里三份过期。**过期的正好是没人守的那三份**——不是巧合。

### 改了什么

- **新建 `scripts/version_info.py`**：`VERSION` 的**唯一副本**，外加 `add_version_argument(parser, prog)` 辅助函数。
- **五个脚本改成 `from version_info import VERSION`**：`review_program` / `diag_timeline` / `trace_signal` / `manual_index` / `mitsubishi_mcp_cli`。留 `VERSION = version_info.VERSION` 的别名（不带引号）兼容 `module.VERSION` 的老用法。
- **五个脚本都挂 `--version`**，输出 `<脚本名> <版本>`：

  ```
  $ python scripts/review_program.py --version
  review_program.py 1.89.0
  ```

  `trace_signal.py` 的 `--project`/`--device` 是必填，`--version` 仍要赢——`argparse` 的 `action="version"` 在必填校验之前触发，有测试钉住这个顺序。
- **C4 新增「私藏版本号」检查**：扫 `scripts/*.py`，除 `version_info.py` 外出现 `VERSION = "x.y.z"` 字面量即报违规。**私藏一份就是下一个漂移点**——它不会被 `_version_sources` 读到，也就永远不会有人发现它过期。
- **C4 的版本源从 `mitsubishi_mcp_cli.py` 换成 `scripts/version_info.py`**（前者现在也 import 了，再读它只会读到 `None`）。

### 一个例外：`MCP_PROTOCOL_VERSION` 不动

`MCP_PROTOCOL_VERSION = "2025-06-18"` 留在 `mitsubishi_mcp_cli.py`。它**不是本技能的版本**，是它说话的协议版本，生命周期完全不同——技能升到 1.90 也不会让协议版本变。混在一起改会出事。

### 一个以前没改到的错

顺手发现 `SKILL.md` 的 `R26` 那段还写着「那个工程里 `HSCS`/`HSCR`/`DHCMOV` 一堆」——**v1.88.0 已确认 FX5 没有 `HSCS`/`HSCR`**（只有 `DHSCS`/`DHSCR`/`DHCMOV`），改了 `pitfalls.md` 和 `review_program.py` docstring，**唯独漏了 `SKILL.md` 这一处**。这轮的教训正好适用：改一处结论，要把所有副本都找出来——所以才需要「同一批事实只留一处权威副本」。

### 测试

- 回归 **736 → 742 项**（+6）：
  - `test_stray_version_literal_reports_c4`——别的脚本私藏字面量要报 C4
  - `test_version_alias_without_literal_is_allowed`——`VERSION = version_info.VERSION` 允许
  - `test_real_package_has_single_version_source`——真包无一处私藏
  - `test_all_modules_share_one_version`——五个模块的 `VERSION` 必须相等
  - `test_every_cli_has_version_flag`——五个 CLI 都能自报
  - `test_version_flag_works_when_other_args_required`——必填参数不影响 `--version`
- 测试夹具 `_make_pkg` 改为写 `scripts/version_info.py`（原来写 `mitsubishi_mcp_cli.py`），`test_version_mismatch_reports_c4` 同步改。

## [1.88.0] — 2026-11-28

### 改动从哪来

上一轮结尾我猜「`I16`～`I23` 与 `HSCS`/`HSCR` 之间有一张『高速比较表 No. ↔ 指针号』的映射表等着挖」。**这个猜测是错的**，而错得有价值——它带出三件真事。

### 一、`I16`～`I23` 的指针由程序指定，没有映射表

`DHSCS` 的操作数表（`JY997D58901-Y` `text/10000.html`）：

| 操作数 | 内容 | 范围 |
| --- | --- | --- |
| `(s1)` | 与高速计数器当前值比较的数据 | -2147483648～+2147483647 |
| `(s2)` | 高速计数器的通道编号 | `K1`～`8` |
| `(d)` | 一致时置 ON 的位软元件编号 | `—`（位） |

`(d)` 的脚注写「**只能使用 `I16`～`I23`**」。所以 `DHSCS K10 K1 I16` = 「CH1 计到 10 触发 `I16`」，写 `M4` 就只是置位、不产生中断。ST/FBD 里指定指针要用 `DHSCS_I`。

**「哪个通道第几次一致对应哪个指针」是程序自由度，手册只约束取值范围。** 想找那张映射表，找多久都找不到——因为它不存在。

### 二、FX5 里没有 `HSCS`／`HSCR`

| FX3 | FX5 |
| --- | --- |
| `HSCS` | `DHSCS` |
| `HSCR` | `DHSCR` |
| `HCMOV` | `DHCMOV` |
| —（ST/FBD 指定指针） | `DHSCS_I` |

技能文档里一直写着「`三菱运料系统.gx3` 里有 `HSCS`/`HSCR` 各 6 条」——**实际是 `DHSCS`/`DHSCR` 各 6 条**，少了 `D`。`--instr HSCS` 会退「手册里没有以 HSCS 分节的指令」，看起来像「FX5 不支持高速比较」，其实是名字写错。

这类错最隐蔽：**它不报错，只是查不到，而「查不到」会被读成「不支持」**（同 1.87.0 那个坑）。

### 三、屏蔽中断的位，粒度不对称

「禁止中断」位在 `text/2B011.html`，**只有三行**：

| 位 | 管哪些指针 | 位数 |
| --- | --- | --- |
| `SM8050`～`SM8055` | `I0`～`I5` | 6 位 / 6 个指针 |
| `SM8059` | `I16`～`I23` | **1 位 / 8 个指针** |
| `SM8056`～`SM8058` | `I28`～`I30` | 3 位 / 3 个指针 |

所以 **`I6`～`I15` 和 `I31` 没有单独的禁止位**——想屏蔽只能靠 `DI` 或不让它触发。

按「每组都有位」去推，`I31` 会推到一个不存在的位；按「一组八个」去推，`I6`～`I15` 会推出八个不存在的位。上一轮我在 `special-devices.md` 里只写了 `SM8050`～`SM8055` 一行，**漏掉了另外两行**——因为当时用 `--device-list SM800` 列的是 `SM800` 前缀，`SM805x` 根本不在那个前缀下。

### 改了什么

- **`--interrupt` 每条加「禁止中断位」**：`--interrupt I16` 给 `SM8059`；`I6`、`I31` 明说「手册未列——这一组没有单独的禁止位」。全表列出一并带 `禁止位` 列。
- **`special-devices.md` 补 `SM8056`～`SM8058`、`SM8059`** 两行 + 一张粒度表。
- **`interrupt-pointers.md` 补两节**：怎么屏蔽中断、`I16`～`I23` 的指针谁定；另补 FX5 无 `HSCS` 的对照表。
- **`pitfalls.md` 168–170**：FX5 功能指令带 `D`、禁止位粒度不对称、指针由程序指定。
- **测试夹具里的 `HSCS` 改成 `DHSCS`**（原来那条用例用的是 FX3 的写法）。

### 又一个「写死 + 自动对账」

禁止位映射写死在 `_INTERRUPT_DISABLE` 里（审查/查询要能离线跑），配一条 `test_interrupt_disable_table_matches_manual`：有手册就去 `SM` 一览里找名称含「禁止中断」、编号以它开头的行，必须恰好三行、每条都能对上。没装手册库时跳过。

### 门禁

- 回归 **733 → 736 项**（+3），全绿。
- golden 17 项 OK、变异 27 项全过、触发器 30/30、十项自检 PASS。
- 基线不变：**0 错误 / 2 警告 / 7 提示**。

## [1.87.0] — 2026-11-28

### 改动从哪来

上一轮拿 `--device` 核了自己的文档，三条不对。这一轮用同样的办法核**另一条自己写的「查不到」结论**——`pitfalls.md` 131 写着：

> **FX5U 的中断指针编号在官方手册里缺失，别从 iQ-R 手册照抄**

依据是「搜 `I00□`～`I50□` 零命中」+ 论坛上有人说「FX5U 的文档里没有写，在 iQ-R 的文档有写」。

**这条是错的。表就在手册里。**

### 表在哪

FX5 应用篇 `JY997D58701-AA` `text/06008.html`「4.9 中断指针(I)」，29 行，表头 `中断指针编号 / 中断原因 / 中断优先度 / 中断优先顺序 / 备注`。

| 中断原因 | 编号 | 优先度 | 优先顺序 | 要点 |
| --- | --- | --- | --- | --- |
| 输入中断 | `I0`～`I15` | 1～3 | 1～16 | `X0`～`X17` 分配为 `I0`～`I15`；**最多可使用 8 点** |
| 高速比较一致中断 | `I16`～`I23` | 1～3 | 17～24 | |
| 内部定时器中断 | `I28`～`I31` | 1～3 | **28/27/26/25** | 顺序是**倒的**，`I31` 最先 |
| 来自模块的中断 | `I50`～`I177` | 2～3 | 29～156 | `I50` 最高、`I177` 最低 |

**搜不到的原因**：FX5 **不用 `□` 占位符**，它把编号写成四段不带占位符的区间。拿 FX3 的 `I00□` 去搜，当然一条都没有。

### 顺带推翻的第二条

`pitfalls.md` 128 当时判「`三菱运料系统.gx3` 的 `I2` 更可能是高速计数器中断，跟 X2 没关系」——理由是那个工程里有 `HSCS`/`HSCR` 各 6 条、中断体第一行是 `DHCMOV K0 SD4500`。

**错在从程序内容去猜编号含义**。高速比较一致中断是 `I16`～`I23`，与 `I2` 无关。`I2` 就是 `X2` 的输入中断。

**「一个样本 + 能被另一种解释讲通 = 不是证据」仍然成立**——当时不该猜。但**「猜不出」不等于「查不到」**，该做的是去手册里找编号表，而不是停在「没有证据」上把检查砍掉。「查不到」也是结论，也需要证据。

### 改了什么

**新命令 `--interrupt [CODE]`**：

```
$ python scripts/manual_index.py --interrupt I2 --manual JY997D58701
JY997D58701-AA  text/06008.html  I2
  中断原因：输入中断(输入端子：X0～X17)
  优先度：1～3   优先顺序：3
  备注：•优先度的默认值为2。 •X0～X17被分配为I0～I15。 •输入中断延迟功能中…

$ python scripts/manual_index.py --interrupt I2 --manual SH081316CHN
SH081316CHN-S  text/1A00C.html  I2
  中断原因：来自于模块的中断 / 第3点
  优先度：5～8   优先顺序：11
```

**别拿 iQ-R 的表套 FX5**：iQ-R 里 `I0`～`I15` 是「来自于模块的中断」第 1～16 点、**没有** `I16`～`I23`、多了 `I44`/`I45`/`I48`/`I49`、上界 `I1023`、优先度 1～8。同一个 `I2` 意思完全不同。「别照抄」这半句仍然对，而且比原来更该强调。

**`review_program.py` 的报告多了「中断原因」列**：程序侧每个 `I` 指针标出它是什么中断（来自写死的 `INTERRUPT_RANGES`，因为审查脚本要能离线跑）。**仍不做「指针 ↔ 参数里第几个输入点」的配对**——编号这一侧已定，参数侧那一半没有反例守着。

**`--manual` 现在认带版本号的写法**：`--list` 打印的是 `JY997D58701-AA`，而 `--manual` 原来只认 `JY997D58701`——用户从清单里复制过来必然「没有手册号」。

### 一个自保的设计

代码里写死编号表，代价是手册改版时会静默过期。所以加了一条**有手册就自动对账**的测试：四段区间各取下界去查手册，中断原因的关键词必须一致（`test_interrupt_ranges_match_manual`）。没装手册库时跳过，不会因此变红。

### 门禁

- 回归 **726 → 733 项**（+7），全绿。其中 1 条是**改写过时用例**：原来那条叫 `test_interrupt_pointer_mapping_is_not_assumed`，断言「`I2` 不等于 X2」——现在反过来钉「`I2` 是输入中断」。
- golden 17 项 OK、变异 27 项全过、触发器 30/30、十项自检 PASS。
- 基线不变：**0 错误 / 2 警告 / 7 提示**。

## [1.86.0] — 2026-11-28

### 改动从哪来

上一轮刚把 `--device` 做出来，正好可以**用它核对技能自己写的东西**。技能里关于 `SM`/`SD` 的硬断言有十几处，从没跟手册对过。

一核，三条不对。

### 三条实锤

**1. FX5 里有两套编号并存，技能只提过一套。**

| 功能 | `SM400` 系（手册原文） | `SM8000` 系（手册原文） |
| --- | --- | --- |
| RUN 中常 ON | `SM400` 始终ON | `SM8000` RUN监视、常开触点 |
| RUN 后 1 个扫描 ON | `SM402` RUN后仅1个扫描ON | `SM8002` 初始脉冲、常开触点 |
| 1 秒时钟 | `SM412` 1秒时钟 | `SM8013` 1s时钟 |
| 10ms 时钟 | `SM409` 0.01秒时钟 | `SM8011` 10ms时钟 |

两族**都支持、三型号全支持**，写哪个都能跑。但技能里写的是「`SM8000`=始终ON」——**「始终ON」是 `SM400` 的原话**，`SM8000` 的原话是「RUN监视、常开触点」。语义没错，错在把 A 的原话安到 B 头上：按这个说法去手册里搜「始终ON」，只会找到 `SM400`。`pitfalls.md` 071、092 两处都改了。

**2. `SD6020` 的手册名是「数字输出值」，不是「数字输入值」。**

| 地址 | 手册名 | 读写 | 实际 |
| --- | --- | --- | --- |
| `SD6020`、`SD6060` | 数字**输出**值 | `R` | FX5U 内置 **A/D** ch1/ch2 结果（你读） |
| `SD6180` | 数字**输入**值 | `R/W` | FX5U 内置 **D/A** ch1 设定（你写） |

名字按**模块视角**起：A/D 把模拟量变数字量，对模块是输出。所以**按「输入=AD」的直觉去搜会搜到 D/A 那一个**。同一地址在 `29000` 段还有第二个名字「`SD6020`(ch1的A/D转换后的输入数据)」——名字不同、地址相同。

技能原来的写法（AD1=`SD6020`、DA1=`SD6180`）地址是对的，但没写这一层，用户按名字去找必然找反。**靠 `R/W` 列判别最稳**：只读的是结果，读写的是设定。

**3. `SM50` 不是「发生出错」，是「出错解除」。**

网上流传「SM50 发生出错」，手册原文 `SM50` = **出错解除**（`R/W`），`SM8004` 才是**发生出错**。`R/W` 本身就是旁证——状态量不会让你写。按流传说法写 `LD SM50` 判断「有没有错」，读到的其实是「我有没有请求清错」，逻辑永远不成立，而且**编译不报错、仿真不一定报错**。

同类：`SM8001` 不是「首次扫描脉冲」（那是 `SM8002`/`SM8003`），是 RUN 监视常闭触点。

### 改了什么

**新命令 `--device-list PREFIX`**：单号查只能回答「这一个是什么」。

```
$ python scripts/manual_index.py --device-list SM80 --limit 40
以「SM80」开头的共 40 行（○ 支持 / × 不支持；R 读取专用 / W 写入专用 / R/W 读写）：
  SM8000         RUN监视、常开触点                   R    FX5S○ FX5UJ○ U/UC○
  SM8001         RUN监视、常闭触点                   R    FX5S○ FX5UJ○ U/UC○
  SM8002         初始脉冲、常开触点                    R    FX5S○ FX5UJ○ U/UC○
  SM8011         10ms时钟                       R    FX5S○ FX5UJ○ U/UC○
  SM8012         100ms时钟                      R    FX5S○ FX5UJ○ U/UC○
  SM8013         1s时钟                         R    FX5S○ FX5UJ○ U/UC○
  SM8014         1min时钟                       R    FX5S○ FX5UJ○ U/UC○
```

三个细节：① 前缀按格里的**每个编号**分别判（一格可能是 `SM4984、SM4988、SM4992、SM4996`，整格 `startswith` 是假，但用户要的正是那一行）；② 区间只取两端（`SD1000` 命中、`SD1500` 不命中——中间没有单独成行）；③ 排序按「字母 + 数值」不按字符串，否则 `SM8015` 排到 `SM900` 前面。

**新增 `references/special-devices.md`**：常用 `SM`/`SD` 速查（每行带手册原文名、读写、页码）+ 两套编号对照表 + `SD` 命名反转 + 三条误记 + 四条边界。`task-routing.md` 加 S 类路由，`error-codes.md` 加 `SM50` 提醒。

### 门禁

- 回归 **717 → 726 项**（+9），全绿。
- golden 17 项 OK、变异 27 项全过、触发器 30/30、十项自检 PASS。
- 基线不变：**0 错误 / 2 警告 / 7 提示**。

## [1.85.0] — 2026-11-28

### 改动从哪来

前七轮挖的都是**指令面**：操作数、矩阵、脚注、一览表、纯符号、错误代码。但「`SM51` 是什么」这个问题一直答不了——`--search SM51` 只能给「哪一页提到过」，给不了三件事：**叫什么、哪个 CPU 支持、能不能写**。

这三件事印在同一张表里。FX5 应用篇 `text/2B000.html`（SM）、`text/2C001`～`2C004`（SD），全库 **41 页 / 53 张表 / 1097 行**。

### 表长什么样

```
编号   名称                  内容                        FX5S  FX5UJ  FX5U/ FX5UC  R/W
SM0    最新自诊断出错(包括报警器ON)  OFF： 无错误 ON： 有错误      ○     ○        ○        R
SM51   电池过低锁存             OFF： 正常 ON： 电池过低       ×     ×        ○        R
SM6020、SM6060  A/D转换完成标志  OFF： A/D转换未完成…         ×     ×        ○ *1     R
```

支持/不支持是图片，同页图例原文：`•i8.gif：支持` / `•i9.gif：不支持`。

### 改了什么

**`--device CODE`**：

```
$ python scripts/manual_index.py --device SM51
「SM51」命中 1 行（○ 支持 / × 不支持；R 读取专用 / W 写入专用 / R/W 读写）：

JY997D58701-AA  text/2B000.html  SM51
  电池过低锁存
  内容：OFF： 正常 ON： 电池过低
  支持：FX5S ×  FX5UJ ×  FX5U/ FX5UC ○
  读写：R
```

四件事：

1. **编号是十进制，不是十六进制**。`SM51` 是第五十二号。`_norm_code`（`--error` 用的）会把 `SM51` 归一成空串——`SM` 不是十六进制数，所以另写 `_norm_device`。区间 `SD1000～SD1999`（112 行）按**数值**命中，一格并列多号（419 行）按 `、` 拆开逐个比。不像编号就按名称查（`--device 电池过低` 回 `SM51`、`SM52`）。
2. **支持/不支持是图片，但这两张图不能进全局符号表**。`i8`/`i9` 全库出现 **21961 / 13011** 次，绝大多数是正文里的列表圆点（`•FB：FB调用时机`）。第一反应是往 `_SYMBOLS` 里加 `i8→○`，那会让正文所有圆点变成 `○`。改法：`_cell(raw, symbols=None)` 加参数，只在解析这张表时传 `_SUPPORT_SYMBOLS`。**一张图的意思由「用在哪」决定，不由图决定。**
3. **`FX5U/ FX5UC` 是一列两型号**。手册把两个 CPU 并成一列，勾了 `○` 也分不出是哪一个。真正的限定在脚注：「仅FX5U CPU模块支持。」（53 行）、「FX5UC CPU模块不支持串行通信用CH2的软元件。」（134 行）。**1097 行里 188 行（17%）是「合并列勾了 ○、脚注只对其中一个成立」**——`SM6020 A/D转换完成标志` 就是，只看列会告诉用户「FX5UC 也能用 A/D」。这是 §八十一「勾了不等于能用」的第二次出现，形式从「同一列内的类别被否掉」变成「一列代表两个型号」。
4. **`R/W` 列可以是脚注标记**。4 行印的是 `*2`（`SD8740 站号设置` → 「锁存设置无效：R、锁存设置有效：R/W」）。打「读写：*2」等于什么都没说，显示层翻成「随设置变化，见脚注」。

表头按语义定位：**两层**（第 0 行分组、第 1 行型号，按「哪行含 `FX5`」找），另有 8 列变体多印一列（`默认`、`连接顺序`），`编号` 表头会带通道限定（`编号 CH1、CH2、CH3、CH4`）——写死列号会整表错位。

### 一条不能说的话

清单**不是全集**。手册只列「有名字的」特殊继电器/寄存器，`SM`/`SD` 编号空间里没被列出来的地址不代表不存在。查不到退 **1** 并明写「没查到不等于不存在」。

### 没有新增判据

按「没有样本就不写判据」，扫了 23 个工程的原始文本找 `SM`/`SD`：命中 6 处（`SD8`×2、`SM8`、`SM9`、`SD0`、`SD7`），全是疑似误命中——**没有一条是真正的引用**。所以这轮只做「怎么查」，不加 `R` 项。

### 门禁

- 回归 **702 → 717 项**（+15），全绿。
- golden 17 项 OK、变异 27 项全过、十项自检 PASS。
- 基线不变：**0 错误 / 2 警告 / 7 提示**。
- 文档：`references/manual-library.md`（六条命令 → 七条，硬边界五条 → 六条）、`references/evidence-ledger.md` §八十五、`references/pitfalls.md` 157–163、`scripts/README.md`、`SKILL.md`。

## [1.84.0] — 2026-11-28

### 改动从哪来

前六轮都在挖手册的「指令」面：操作数、矩阵、脚注、一览表。但用户拿着 PLC 报错来问的时候，问的不是指令——是**一个十六进制数**。技能里此前一个字都没有：搜「错误代码」只在台账里命中过两次，没有一份能查的资料。

而手册里就有，还很大：FX5 应用篇一张 **504 行**的主表，全库 **6570 行**。

### 表长什么样

`JY997D58701-AA` `text/2D005.html`：

```
出错代码      出错名称          异常内容和原因            停止/继续运行  处理方法        详细信息    诊断时机
1080H        超过ROM写入次数     •至数据存储器的写入次数超过2万次  继续运行      •更换CPU模块    次数信息    写入时
1821H～182CH  轴1～12 RUN中写入出错  •对执行中的定位指令，进行RUN中写入  继续运行    •…           程序位置信息  执行END指令时
33E1H        程序结构出错       •MPS/MRD/MPP的关系非法    继续运行      •再次进行程序文件的写入  程序位置信息  执行END指令时
```

### 改了什么

**`--error CODE`**：

```
$ python scripts/manual_index.py --error 1825
JY997D58701-AA  text/2D005.html  1821H～182CH
  名称：轴1～12 RUN中写入出错
  原因：•对执行中的定位指令，进行RUN中写入(变更或删除)。
  处理：•…确认脉冲输出处于停止状态后，通过将驱动触点OFF → ON，开始定位指令动作。
```

三个细节：

1. **写法归一化**。`1080` / `H1080` / `0x1080` / `1080h` 都变成 `1080H` 再比——不归一化的话，「查不到」全是格式问题，而格式问题最容易被读成「手册里没有这条」。
2. **区间按数值比**。`1821H～182CH` 一行覆盖 12 个轴，字符串比会让 `1825H` 判成「不在」。下界、上界都要算在内。
3. **只收主表**。手册里还有 173 张两列的页内小表（`出错代码(SD0) / 内容`），那是「本 FB 可能出这些错」的提示。收进来，同一个码会返回几十条重复，用户以为查到了几十种解释。

### 一条必须说清的话

查不到时不能只说「没有」。FX5 的完整错误代码表在**CPU 模块用户手册（硬件篇）**，本机 97 本里没有——所以「本机没查到」和「手册没有这个代码」是两件事。输出里明写：

> **没查到不等于不存在**：错误代码全表在「CPU 模块用户手册（硬件篇）」一类手册里，本机不一定装了。

参数不像代码（`--error 不是代码`）退 **2**（用法错），不退 1——退 1 是「查过，没有」的意思，两件事不能混。

### 顺带把两个「同一件事的两面」对上

手册的运行时报错和本技能的静态判据，讲的是同一条规则：

| 错误码 | 手册说什么 | 判据 |
| --- | --- | --- |
| `33E1H` | `MPS`/`MRD`/`MPP` 关系非法 | `R13` 栈指令不配对 |
| `33E4H` | `MC` 与 `MCR` 关系非法 | `R21` `MC`/`MCR` 没配对 |
| `33E5H` | `STL` 与其他指令关系非法 | `R19` 有 `STL` 却没 `RETSTL`/`RET` |

**也发现一个缺口**：`33E3H`（`FOR`/`NEXT` 不配对）手册有，本技能的 26 条判据里没有。查了 23 个样本工程，`FOR`/`NEXT` 一条都没有——没有样本就不写判据（同 §八十 的口径），所以只在 `references/error-codes.md` 里写明这个缺口：**`FOR`/`NEXT` 写错的程序能过审查，但 PLC 会报 `33E3H`**。

### 新增 `references/error-codes.md`

- 怎么查（四种写法、退出码）。
- 常见 21 条代码的原文摘要（表直接从手册抽，不手打）。
- 代码 ↔ 判据对应，含上面那个缺口。
- 三条边界：没查到≠不存在 / 代码格里有图（`1D1[图]H`）/ 同一代码不同手册解释不同（`1080H` 在 FX5 是 2 万次、在 iQ-R 是 10 万次）。

`references/task-routing.md` 的 E 排错路由改成「报了错误代码先查代码」。

### 测试

回归 695 → **702 项**（+7：`_norm_code` 六种写法 1、区间数值比较与多码同格 1、真库主表 504 行且 `1080H` 原文 1、区间命中 `1825H` 1、`--error` 三种写法结果一致 1、查不到说「不等于不存在」1、非代码参数退 2 1）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。基线不变 **0 错误 / 2 警告 / 7 提示**。

## [1.83.0] — 2026-11-28

### 改动从哪来

1.82.0 结尾留了个口子：纯符号指令（`+`、`-`、`=`）查不到，只能让用户自己去 `--tables text/06002.html` 翻一览表。而那张表里其实已经把答案写好了——`处理内容` 一列就是操作数形态。

### 手册里的第三张表

每章开头都有一张「指令符号 / 处理内容 / 参阅目标」表：

```
指令符号          处理内容           参阅目标
+                (d)+(s) → (d)     +(P)(_U) [操作数为2个的情况下]
+P               (d)+(s) → (d)     +(P)(_U) [操作数为2个的情况下]
+                (s1)+(s2) → (d)   +(P)(_U) [操作数为3个的情况下]
```

`(d)+(s) → (d)` 是 2 个操作数、`(s1)+(s2) → (d)` 是 3 个——**纯符号指令没有操作数表，操作数个数只能从这一列看出来**。这张表也是唯一不靠助记符索引就能查的入口：`<h5>` 里符号是图片，`_mnemonics` 认不出 `+`。

表头三种写法（`参阅目标` 1066 张 / `参阅章节` 368 张 / `参照目标` 336 张），所以按「含 `处理内容`」+「含 `参阅` 或 `参照`」定位，**不写死列号**——有的表还多一列「能否使用」。

### 改了什么

1. **`Catalog.overview()`**：把全库的这类表读成 `[{page, symbol, content, target}]`。FX5 指令篇 **962 行**。

2. **新命令 `--symbol SYM`**：

   ```
   $ python scripts/manual_index.py --symbol "+" --manual JY997D58901
   符号「+」在一览表里有 3 行：
     +   (d)+(s) → (d)    +(P)(_U) [操作数为2个的情况下]
                          JY997D58901-Y  text/06002.html
     +   (s1)+(s2) → (d)  +(P)(_U) [操作数为3个的情况下]
                          JY997D58901-Y  text/06002.html
     +P  (d)+(s) → (d)    +(P)(_U) [操作数为2个的情况下]
   ```

3. **`--instr "+"` 自动退到一览表**，退 **0** 不退 1——它查到了东西。用户不必记两个命令。

### 匹配是这一轮真正的难点

一格常放多条：`LD=、AND=、OR=` 一行覆盖三个指令。所以：

- 按 `、`/`/` 拆开逐个比。
- **纯符号查询再比一次「去掉字母后的剩余」**：`LD=` 的符号部分是 `=`，用户查 `=` 就该命中——否则「比较指令有哪几个」这个问题永远查不到。
- 变体括号 `(P)`、`(_U)` 先去掉再比：`+(P)(_U)` 要能对上 `+`。

第一版漏了 `(_U)`（正则只写了 `\((?:P|U)\)`），`+(P)(_U)` 去掉后剩 `+()`，对不上 `+`——测试立刻抓住。

排序也踩了一次：`--symbol "="` 按符号字母序排，`BKCMP=P_U、BKCMP<>P_U…` 排到 `LD=、AND=、OR=` 前面，`--limit 2` 直接把用户要的那行切掉。改成 `(是否整格相等, 符号长度, 符号)`——越短越像「本体」。

### 测试

回归 690 → **695 项**（+5：`_symbol_matches` 拆格与去变体 1、真库一览表 962 行且 `+` 两种形态 1、`--symbol "="` 命中比较族 1、`--instr "+"` 退一览表退 0 1、`--symbol` 查不到退 1 1）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。基线不变 **0 错误 / 2 警告 / 7 提示**。

顺带改了一条过时用例：原来断言「`--instr "+"` 退 1 并指路 `--tables`」，现在它退 0 了——错误分支改用 `ZZZZ` 验，仍然守着「三条出路都写清」。

## [1.82.0] — 2026-11-28

### 改动从哪来

三条硬边界里有一条是「**符号类指令名取不到**（`LD=`、`+`），查不到属正常」。这一轮去核对它，发现这句话**一半是错的**。

### 先纠错：`--instr LD` 一直是能用的

比较指令的 `<h5>` 长这样：

```html
<h5 id="JY997D58901-28B">LD<img src="../img1/i3.gif" /> (_U)、AND<img src="../img1/i3.gif" /> (_U)、OR<img src="../img1/i3.gif" /> (_U)</h5>
```

`i3.gif` 是**占位图**（手册用 `○` 表示「这里填一个比较符号」）。`_text` 把图换成空格，`_mnemonics` 去掉 `(_U)` 之后，剩下的 `LD`、`AND`、`OR` **是合法助记符**——所以 `--instr LD` 一直能查到这一节：操作数 `(s1)(s2)(EN)(ENO)`、软元件矩阵、脚注全在。

查不到的只有 `--instr "LD="`——因为这一节的名字里**没有**那个符号。上一版写「查不到属正常」，把「按族名查得到」这件事一起否掉了。

### 改了什么

1. **`--instr "LD="` 退到族名**。`_instr_aliases` 剥掉尾部的 `= < > ≤ ≥ ≠` 再查一次，命中后明说：

   ```
   「LD=」在手册里写作「LD○」，本节覆盖所有比较符号（○ = `=`、`<>`、`>`、`<`、`>=`、`<=`）。
   ```

   纯符号（`+`、`=`）剥完是空串，**不给别名**——否则 `--instr "+"` 会退化成「匹配所有助记符」。

2. **`--tables URL`：表按网格给**。`--page` 把整页压成一行一段的纯文本，2 列表还看得懂，12 列的表就成一团——**列与列的关系就是内容本身，压平了就没了**。手册 531 页有表、共 3251 张，**35%（1138 张）有 4 列以上**，软元件矩阵 12 列的有 414 张。

   ```
   表 5（3 列 × 13 行）
     指令符号    条件           比较运算结果
     =(_U)   (s1)=(s2)    导通状态
     <>(_U)  (s1) ≠ (s2)  导通状态
   ```

   终端按列对齐，总宽固定 168 字（列宽 = 168 ÷ 列数，下限 6，超宽截断加 `…`）；`--json` 给完整格子、不截断。没有这一页返回 `None` 而不是空列表——**「没有这一页」和「这页没有表」要分开**。

3. **纯符号指令指路**。`--instr "+"` 查不到时不再只说「没有」，而是给两条原因和出路：

   ```
   两类查不到，原因不同：
     · 比较指令按族分节：`--instr LD` 能查到 `LD○`（○ = `=`、`<>`、`>`、`<`、`>=`、`<=`）。
     · 纯符号指令（`+`、`-`、`*`）在一览表里，用 `--tables text/06002.html`。
   ```

### 顺带发现：符号其实是文本，只有标题里那个是图

`--tables text/0B000.html` 的「指令符号」表给出 `=(_U)`、`<>(_U)`、`>(_U)`、`<=(_U)`、`<(_U)`、`>=(_U)`——**全是文本**。所以「符号取不到」不是全库性的：标题里那个 `i3.gif` 是占位图，表里的符号是字。这一条让 `--instr LD=` 的解释有了出处。

### 测试

回归 686 → **690 项**（+4：`_instr_aliases` 剥符号与纯符号不给别名 1、真库 `--tables` 网格矩形且 12 列 1、真库 `--instr "LD="` 退族名 1、纯符号指路 `--tables` 1）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。基线不变 **0 错误 / 2 警告 / 7 提示**。

## [1.81.0] — 2026-11-28

### 改动从哪来

1.80.0 把软元件矩阵接进 `--instr`，然后在硬边界里写了一句「型号例外靠脚注，**脚本没取**」。这一轮就是去把脚注取了——取完发现，那句话低估了问题：**脚注不是补充说明，它会推翻矩阵的勾**。

`SET` 的手册原文：

```
可用软元件（矩阵）
  (d)    X、Y、M、L、SM、F、B、SB、S   T、ST、C   D、W、SD、SW、R   U\G   其它(DY)
          ○                          ○          ○                ○     ○
脚注
  *2   不能使用T、ST、C。
```

矩阵在 `T、ST、C` 上**打了勾**，脚注说**不能使用**。1.80.0 的 `--instr SET` 会输出「`(d)` 可用 … `T、ST、C` …」——用户看到有值、有勾、格式整齐，得出「`SET T0` 可以」。手册明说不行。

`PLS` 一样（`*1 不能使用T、ST、C。`），`RST` 的 `*2` 是「位指定仅可使用FX5智能模块」。也就是说：**「可以」的最终口径是勾 + 脚注，不是勾。**

### 脚注长什么样

```html
<td><img src="../img1/iA.gif" /><a href="#X-207.S1" class="AsteriskReference">*1</a></td>
…
<ol class="Asterisk">
  <li class="AsteriskList"><p><span class="AsteriskItem" id="X-207.S1">*1</span>
      使用F的情况下<img src="../img1/i13.gif" />请参阅<a href="0A006.html">OUT F</a></p></li>
</ol>
```

格子里的 `<a>` 文字是标记，`<ol class="Asterisk">` 里按 `AsteriskItem` 给正文。一条 `<li>` 可以有多段（`OUT` 的 `*2` 同时讲了 T/ST 与 C 两种情况），多段要接起来，只取第一段会丢一半。

**按 `<h5>` 切段取**，和表同一段——整页取会把上一节的脚注挂到下一节的表上。

### 改了什么

- `_footnotes(html)`：`<li class="AsteriskList">` → `{*1: 正文}`。正文里的 `<img>`（多为 `i13.gif` 箭头）**直接去掉**，不换 `[图]`：一句「使用F的情况下 请参阅 OUT F」比「…情况下[图]请参阅…」好读。
- `_marks(cell)`：格子里 `re.findall(r"\*\d+")`，一格可以挂多个标记。
- `_device_matrix` 返回值从 `{操作数: [类别]}` 变成 `{操作数: {类别: [标记]}}`；`_two_tables` 再拆成两份——`devices` 给干净名字、`device_marks` 给标记。**不把标记拼进名字**：`K、H` 与 `K、H*1` 是同一个类别的两种情况，拼在一起就没法直接比对了。
- `instruction_tables()` 每个块多两个字段：`notes`（本节脚注）、`device_marks`。
- `--instr` 输出：

```
JY997D58901-Y  text/0A007.html  SET
  操作数  内容                      范围  数据类型  数据类型(标签)
  (d)  设置(ON)的位软元件编号/字软元件的位指定  —   位     ANY_BOOL
  可用软元件（○ = 手册勾选，*n = 见下面脚注）：
    (d)    X、Y、M、L、SM、F、B、SB、S*1、T、ST、C、D、W、SD、SW、R*2、U\G*3、其它(DY)
  脚注（矩阵勾了也要看）：
    *1   使用F的情况下 请参阅 SET F 。
    *2   不能使用T、ST、C。
    *3   仅可使用FX5智能模块。
```

### 量化

| 口径 | 数 |
| --- | ---: |
| 全库带 `<ol class="Asterisk">` 的页 | 4861 / 14152（34%） |
| 指令节带脚注 | 1290 / 2325（55%） |
| FX5 指令篇带脚注的指令节 | 248 / 399（62%） |
| 矩阵里引用的脚注标记 | 246 |
| 其中能在同节找到正文的 | **246（0 处悬空）** |

最后一行是这一轮的验收线：标记显示出来但翻不到正文，**比不显示更糟**——它看起来像给了答案。

### 测试

回归 682 → **686 项**（+4：`_footnotes` 解析（多段要接、箭头图不换 `[图]`）1、`_marks` 多标记 1、真库 `SET` 的勾被脚注推翻 1、真库「246 处标记 0 处悬空」1）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。基线不变 **0 错误 / 2 警告 / 7 提示**。

## [1.80.0] — 2026-11-28

### 改动从哪来

1.79.0 把表格错位修完，操作数表终于可信了。但表只回答「这个操作数**是什么**」（`(d)` = 传送目标软元件编号），不回答「能填**什么**」——`(d)` 能不能填 `D100`？能不能填 `K10`？

答案就在表下面，一张勾选矩阵，1.78.0 和 1.79.0 都把它当噪声丢了。矩阵长这样：

```
        位          字        双字   常数
(d)     ○          ○         ○      —
(s)     ○          ○         ○      ○
```

### 勾是图片，不是文字

矩阵里的勾 `<img src="iA.gif">`、横线 `<img src="i21.gif">`，`alt` 都是空的。**不换符号，格子内容就是空字符串**——和「这个格子不存在」分不开。全库 415 张矩阵只出现这两种图（`i21.gif` 7728 次、`iA.gif` 5287 次），所以映射是完备的，不用猜。

格子里常带脚注（`○ *1`），所以判「有没有勾」用包含判断，不用相等判断。

### 接进 `--instr`

```
JY997D58901-Y  text/0A002.html  OUT
  操作数  内容            范围  数据类型  数据类型(标签)
  (d)  ON/OFF的软元件编号  —   位     ANY_BOOL
  可用软元件（○ = 手册勾选）：
    (d)    X、Y、M、L、SM、F、B、SB、S、T、ST、C、D、W、SD、SW、R、U\G、其它(DY)
```

`MOV` 的 `(s)` 比 `(d)` 多一个 `K、H`（常数）——这就是「传送源可以是常数、传送目标不行」。规模：全库 **2325 张指令表里 1721 张（74%）带矩阵**，FX5 指令篇 399 张里 334 张（84%），共 4274 个操作数行有矩阵数据。

**这两条被写成回归断言**（`OUT` 目标不能放常数、`MOV` 源可以）：矩阵解析错了立刻能看出来，比「有输出」有用得多。

### 顺手推翻自己 1.78.0 写的一句话

1.78.0 的硬边界第 2 条写的是：

> 「范围」列大量是 `<img>` 公式图，**这类单元格提取出来是空的**——不是「没有范围」，是「范围在图上」。

前半句对，后半句错。实测：

| 手册 | 范围列格数 | `—` | `[图]` | **空** |
| --- | ---: | ---: | ---: | ---: |
| FX5 编程手册 指令篇 `JY997D58901` | 1677 | 1183（70%） | **0** | **0** |
| MX 控制器编程手册 `SH082692CHN` | 1452 | — | 1025（71%） | **0** |

FX5 指令篇**一张公式图都没有**，`—` 占七成（意思是「无范围限制」）；MX 控制器反过来，七成是图。**两本都没有一格是空的**——取不到就记 `[图]`。所以「空」从来不是「手册没规定」，是「符号图没解析」。这句话把两件事混成了一个，在 SKILL.md、`scripts/README.md`、`references/manual-library.md` 三处挂了整整两个版本。

### 排序加一条 tie-break

`--instr` 按操作数行数降序。行数一样时按「有没有矩阵」再排——矩阵只有指令篇/编程手册才印。不加这条，`--instr OUT` 第一条是 iQ-R 运动模块手册那张三行简表（没有矩阵），用户得自己翻到 FX5。

### 矩阵不管什么

写进 `references/manual-library.md` 的第五条硬边界，因为这是最容易越界的地方：

- **不管数值范围**。矩阵说 `(d)` 可以填 `D`，不说 `D` 能到多少——那是「范围」列。
- **不管型号例外**。FX5S/FX5U/FX5UC/FX5UJ 的差异，手册在矩阵格子里加脚注（`○ *1`），脚注正文在页面下方。脚本只判「有没有 `○`」，脚注没取。
- **不管占用**。矩阵说「可以填 `D100`」，不代表 `D100` 在这段程序里没被别的指令写过。

另外矩阵里的 `其它(DY)`、`其它 (BL\S)` 是**类别名不是软元件名**，别拿它当地址搜。

### 测试

回归 675 → **682 项**（+7）。这一轮真正新增的断言四条：矩阵语义对得上指令（`OUT` 目标不放常数 / `MOV` 源放）、范围列两本手册都 0 空值、`--instr` 排序把带矩阵的表排前、`INC` 表列不位移（这条原来挤在别的用例里，拆出来单列）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。

## [1.79.0] — 2026-11-28

### 改动从哪来

1.78.0 接上手册库后，我想拿它做一件更有用的事：**用官方手册的操作数个数，反过来校验自己的解析器**。第一版探测跑出来 8 种指令对不上，看着像解析有问题。查下去发现，**问题出在手册表格的读法上**。

手册的操作数表是这样写的：

```html
<th colspan="2">操作数</th><th>内容</th><th>范围</th><th>数据类型</th><th>数据类型(标签)</th>
<tr><td rowspan="2">(d)</td><td>INC(P)</td><td rowspan="2">进行+1的软元件</td><td>-32768～+32767</td>…
<tr><td>INC(P)_U</td><td>0～65535</td>…
```

表头 5 个 `<th>`（「操作数」`colspan="2"`），数据行 6 个 `<td>`。`dict(zip(表头, 数据行))` 的结果是**整表右移一格**：

| 列 | 应该是什么 | 旧解析给出什么 |
| --- | --- | --- |
| 操作数 | `(d)` | `(d)` ✅ |
| 内容 | 进行+1的软元件 | **`INC(P)`**（那是变体名） |
| 范围 | -32768～+32767 | **进行+1的软元件** |
| 数据类型 | 有符号BIN16位 | **-32768～+32767** |
| 数据类型(标签) | ANY16_S | **有符号BIN16位** |

**每个字段都错一位，而且看起来仍有值**——不会抛异常、不会空、`--instr` 输出得整整齐齐。这比报错糟得多。

量化：**414 张操作数表里 76 张（18%）带 `rowspan`/`colspan`，其中 66 张（16%）表头列数与数据行不等**。也就是说每六张表就有一张是错的，而错的恰好是「一个操作数有多种变体」的那种——最需要看清的表。

### 改了什么

- `_grid(body)`：把 `<table>` 展开成**矩形网格**，处理 `rowspan`（跨行时把上方格子补进后续行）与 `colspan`（跨列时复制成多列）。
- `_unique_keys(head)`：展开后「操作数」会出现两次，重复表头加序号（`操作数`、`操作数(2)`），**不合并**——数据行第 2 列是变体名，位置信息不能丢。
- `_two_tables` 改用网格。`--instr` 输出改成按表头动态列，两列「操作数」都打出来：

```
操作数  操作数(2)    内容              范围             数据类型
(d)    INC(P)     进行+1的软元件     -32768～+32767   有符号BIN16位
(d)    INC(P)_U   进行+1的软元件     0～65535         无符号BIN16位
EN     EN         执行条件                          位
```

修完**414 张表展开后全部等长**（0 张不等），`ADD`/`DIV`/`MUL` 的手册操作数个数从 0 变回 3（原来那三张表解析成了 0 个操作数）。

### 校验出来的一条硬边界

修完表格后重新跑「手册操作数个数 vs 程序实际操作数个数」，23 个工程 702 条指令、55 种助记符里**只剩 4 种对不上**：

| 指令 | 手册 | 工程 | 原因 |
| --- | ---: | ---: | --- |
| `MCR` | 2 | 1 | 复合 `<h5>`：`MC、MCR` 共用一张表，`(N)`+`(d)` 是 `MC` 的 |
| `RETSTL` | 1 | 0 | 复合 `<h5>`：`STL、RETSTL` 共用表，`(d)` 是 `STL` 的 |
| `OUT` | 1 | 2 | `OUT T0 K50`（定时器设定值）——手册表只列 `(d)` |
| `RST` | 1 | 2 | `RST M0 M100`（范围复位）——手册表只列 `(d)` |

**没有一个是解析错。** 两类原因都写进了 `references/manual-library.md` 的「四条硬边界」：

1. **一个 `<h5>` 里可能放多条指令、共用一张表**（实测 39 处），表列的是这一组用到的全部操作数，推不出单条指令的参数个数。
2. **手册的操作数表不含扩展写法**，扩展写法在「功能」一节的正文里。

所以 `--instr` **能**用来核对「操作数叫什么、什么类型」，**不能**用来断言「程序里参数个数写错了」。这条写进 SKILL.md、`scripts/README.md`、`manual-library.md` 三处——**因为它是这个工具最容易被误用的地方**。

### 测试

回归 669 → **675 项**（+6：`_grid` 跨行/跨列各 1、重复表头 1、合成 HTML 的整表错位 1、真库 `INC` 表字段不位移 1、真库 414 张表展开后等长 1）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。

## [1.78.0] — 2026-11-28

### 改动从哪来

前几轮反复在文档里写「依据（官方手册与多个来源一致）」。这话的问题不是错，是**没法核对**——读者不知道是哪本手册、哪一页，也分不清写这话的人看的是原文还是二手转述。而三菱的手册一直就在本机。

`C:/ProgramData/MELSOFT/e-Manual Viewer/` 下面 **1.6 GB**，`e-Manual Database/database/e-Manual/` 里每个手册三个 `.msql`。`.msql` 的文件头是 `SQLite format 3\0` —— **它就是标准 SQLite**，标准库 `sqlite3` 直接能开，零第三方依赖。本机实测 **97 本手册**，与本技能相关的核心几本：

| 手册号 | 语言 | 页 / 段 | 标题 |
| --- | --- | ---: | --- |
| `JY997D58901-Y` | zh-CN | 2126 / 38447 | FX5编程手册 指令/通用FUN/FB篇 |
| `JY997D58701-AA` | zh-CN | 1168 / 25519 | FX5用户手册 应用篇 |
| `JY997D63101-K` | zh-CN | 120 / 1883 | FX5 CPU模块FB参考 |
| `JY997D65001-S` | zh-CN | 492 / 6675 | FX5 Ethernet / EtherNet/IP / CC-Link IE FB参考 |

三张表分工清楚：`-C` 是正文（`TBL_CONTENT`，一页一行，`CNT_TEXT` 是整页 HTML）、`-T` 是目录（`TBL_TOCS` 690 行）、`-F` 是**段落级全文索引**（`TBL_FIND` 38447 行）。

### 改了什么

- 新增 `scripts/manual_index.py`：`--list` / `--search KW` / `--page URL` / `--instr MNEMONIC`，都支持 `--json`。一律 `mode=ro&immutable=1` 只读打开，**不复制、不缓存、不改动**用户的手册库。
- 新增 `references/manual-library.md`：库在哪、有什么、三条命令、**三条硬边界**。
- `references/official-resources.md` 把本机手册库提到证据优先级第一位，并补上本机实际版本号（`JY997D55801` → 实机 `JY997D58901-Y`，2025-10 版）。
- `references/task-routing.md` 新增路由 **R 官方手册查证**；证据优先级表把「本机 e-Manual 原文（可给页码）」放第一。

### 三条硬边界（先写下来，免得以后当能力吹）

1. **检索是段落级，不是全文**。`TBL_FIND` 一段一行，命中就是一段。跨段落结论（「这一章都在讲 X」）给不了，同义写法（`SD6020` 与「A/D转换」）要分别搜。
2. **「范围」列大量是 `<img class="fntimg">` 公式图**，没有文本。这类单元格提取出来是空的——**不是「手册没规定」，是「在图上」**。看到空值别当成没约束。
3. **符号类指令名取不到**。`LD=`、`+`、`<=` 的助记符由 `<img>` 拼成，`<h5>` 里只剩碎片。它们在「7.1 比较运算指令」（`text/0B000.html`）里是整页一张大表，不在按助记符分节的结构里。

### 用它复核出来的两件事

**一、`AXIS_INSTRUCTIONS` 的轴号位置是对的，但每一格都有两种语义。** FX5 编程手册给每个定位指令**两个变体**：「指定了FX3兼容操作数」时第 3 个操作数是**输出脉冲的位软元件(Y)编号 `0～3`**，「指定了FX5操作数」时才是**轴编号 `K1～K12`**。两种变体位置相同，所以 `{"DSZR": 2, "DRVA": 2, "PLSY": 2, …}` 对两种写法都成立；而 `_axis_number` 只认 `K([1-4])`，实际只处理 FX5 写法——**与 1.53.0 写的「`PLSY … Y0` 兼容写法不判」一致，现在有了手册依据**。

**二、`PLSR`/`DPLSR` 是 FX3 指令，FX5 不支持。** FX5 用户手册（应用篇）`JY997D58701-AA` 附10「代替功能」原文：

> 从PLSR/DPLSR指令调换至DRVI/DDRVI指令……可用DRVI/DDRVI指令调换FX3的PLSR/DPLSR(带加减速的脉冲输出)指令。

而 FX5 编程手册 38447 段里 `PLSR` **零命中**。所以 `AXIS_INSTRUCTIONS` 里的 `"PLSR": 3, "DPLSR": 3` 是 **FX3 遗留的死条目**：留着只为「读入 FX3 兼容程序时不静默漏判」，**不是 FX5 的能力**。`scripts/README.md` 原来那句「轴号位置只收 … 与 `PLSR`（第 4 个）」会被读成「本工具支持 PLSR」，已补一段说清。

顺带写清一条覆盖边界：手册允许轴号到 `K12`，而参数里只有 `C1–C4` 四张输出确认表（`NID_HSIO_OCheck_C{1..4}PulseOutput*`，实测 16 个节点），**R25 实际只覆盖 CPU 本体 4 轴**，轴 5–12 不在判据范围内。

### 修的 bug

`_parse_mxml` 的正则原来是 `<manual\s+([^/>]*)/?>`。`JY997D58901_Y.mxml` 的 `book="指令/通用FUN/FB篇"` 里**有个斜杠**，正则遇到第一个 `/` 就停，于是 **FX5 编程手册（指令篇）整本从清单里消失**——清单只有 69 本，少了 28 本。改成按 `/>` 收尾后是 97 本。有测试守着（`test_mxml_parses_manual_whose_book_contains_slash`）。

另一个：`instruction_tables()` 原来整页抓表，而 `DPLSY` 的 FX3 兼容与 FX5 两个变体**同页**，于是两个块都拿到页面最后那张表，FX3 兼容那份被显示成「轴编号 K1～K4」——把两种写法混成一种。改成按 `<h5>` 切段取表。

### 测试

回归 657 → **669 项**（+12：纯解析 6 项拿合成 HTML 测、不碰真库；真库 6 项用 `skipUnless` 守着——手册库是 GX Works3 装的，换机器没有就跳过，不能因此让回归变红）。golden 17 项 OK、变异 27 项全过、十项自检 PASS。

## [1.77.0] — 2026-11-28

### 改动从哪来

上一轮把「`--json` 不给指令表」记成了「加进去要把体积翻倍」，然后没做。这轮先量了一下那个数字：**全库 702 条指令、原文共 5,711 字符，加进去约 1 万字节**——相对 133 KB 的 JSON 是 7.5%。**「翻倍」是编的，没量过。**

数字站不住，就得看缺口到底多大。实测：`xref` 只索引「用过软元件」的指令，全库 702 条里 **190 条（27%）取不到**，而缺的恰好是骨架：

| 指令 | 条数 | 是什么 |
| --- | --- | --- |
| `END` | 22 | 程序结束 |
| `MRD` / `MPS` / `MPP` | 16 / 14 / 14 | 栈指令——`R13` 判的就是这一组 |
| `LD` | 12 | 操作数是标号/比较，不是软元件 |
| `CALL P0` | 10 | 子程序调用 |
| `SRET` | 10 | 子程序返回 |
| `PLSY K7680 K-1536 K1` | 10 | **定位指令，高速脉冲工程的核心** |
| `FEND` | 6 | 主程序结束 |
| `P0` / `P1` | 5 / 5 | 标号 |
| `EI` / `IRET` / `RETSTL` | 各 1 | 中断允许 / 中断返回 / 步进结束 |

也就是说：**一个只读 `--json` 的消费方看不到定位指令、看不到子程序边界、看不到 `EI`**。而同一个工具的 `--diff --json` 的 hunk 里反倒有原文——两条机器通道口径不一。

### 改了什么

- `jsonable()` 增加 `texts`：完整、有序的指令表。体积 133,572 → **152,978 字节（+14.5%）**。
- **写清 `devices` 与 `xref` 为什么不等**：`devices` 只数真实点位，`xref` 是全量（含只做复位/范围的端点）。实测 29 行里 **9 行不等**，两个字段各自都对、放在一起却不相等——不写清就是陷阱。关系是确定的：`devices == sum(1 for items in xref.values() if not all(i["role"] in ("复位","范围") for i in items))`，29 行全部命中。
- **写清 `segments` 的空档**：`FEND` 与 `END` 不归入任何段（它们是例程分隔符与程序结束符）。实测 29 行里 6 行有这种空档，缺的都恰好是这两条。按 `segments` 分组时要留出这两个位置，别当成数据缺失。

### 顺带发现：`--json` 一条测试都没有

`grep jsonable evals/` 是空的。机器通道——也就是 agent 消费的那条——**从来没被测过**。所以「补上指令表」这件事没有任何断言会发现它缺，改坏了也不会有人知道。这轮补了 3 条：

- `test_jsonable_carries_instruction_texts`（完整、有序，且明确断言 `MPS`/`MPP`/`PLSY K…`/`END` 在 `xref` 里不存在但在 `texts` 里存在——这就是补 `texts` 的理由）；
- `test_jsonable_device_count_matches_real_point_rule`（`devices` 与 `xref` 的关系，口径一改就红）；
- `test_jsonable_is_plain_data`（能直接 `json.dumps`，不把 `Xref` 对象漏出去）。

### 没做

- **`--diff --json` 的 `old`/`new` 仍是 `basename`**：它只是两个标签，不承载快照；`diff` 键里已经有全部内容。同名不同目录的两个工程会看起来一样——但 `--diff` 本来就是「你给我的这两个文件」，路径在命令行里，不重复塞进去。
- **没给 `--json` 加开关**：`texts` 一律输出。加 `--no-texts` 这类旋钮会让「默认看不见程序」重新变成可能，而那个默认正是这轮要修的东西。

## [1.76.0] — 2026-11-28

### 改动从哪来

上一轮做性能，这轮本来想找「软元件容量越界」这类新判据，先查样本：全库最大编号只有 `D6` / `M100` / `T3`，写出来一条都触发不了——按「没有样本就不写判据」放弃。转去读唯一没完整读过的输出通道 `--json`，在那里撞到一条**和文档相反**的事实。

### 发现：程序 id 不是内容哈希

`--json` 里同一份汇总出现两个刺眼的地方：`三菱高速脉冲` / `-单轴` / `-双轴` 三个工程共用程序 id `6e6ebe96`，指令数却是 38 / 69 / 73；`三菱顺序喷泉比较` 与 `三菱顺序控制` 共用 `270fdc7a`，指令数 36 / 18。

可代码注释、README、测试 docstring 里都写着「程序 id 是内容哈希，改一行就换」。两组反向样本直接把这句话推翻：

| 方向 | 样本 | 结果 |
| --- | --- | --- |
| 同 id、不同内容 | `6e6ebe96` 出现在三个高速脉冲工程 | 指令 38 / 69 / 73，MilDB 大小与 sha256 全不同 |
| 同内容、不同 id | `三菱练习1.gx3` vs `练习1.gx3` | 指令**逐条相同**（25 条），id `617048f5` / `8a43c97c` |
| 同内容、不同 id | `三菱简易投币机.gx3` vs `投币系统.gx3` | 指令逐条相同（51 条），id `5118646d` / `7138b06a` |

**所以 id 是「程序对象」的身份，与内容无关。** 至于它究竟是什么（GUID / 名称哈希 / 别的），**没有直接证据，不猜**——能说的只有「与内容无关」，而这一条已经够用。

更刺眼的是：`references/pitfalls.md` 第 086 条**早就实测过**「删掉一个 MIL 块后 id 不变」，那句是对的。1.70.0 / 1.74.0 后来又写了两句相反的，同一个文件里三句话互相打架，没人回头对过。

### 这条错事实造成的后果

1. **`--lines` 被误判成「结构性失效」**。1.74.0 的推理链是「id 是内容哈希 → `id 相同` 必然没差异 → `内容变了` 的配不上对 → 这个功能在真实工程上从来不会有输出」，据此给一个**本来正常工作**的功能加了一层特例配对。实测：`三菱高速脉冲.gx3 → -单轴.gx3`（同 id，指令 38 → 69）按 id 配对**正常报出 2 处 hunk**。
2. **用户可见的提示文案在讲错的理由**：`两版程序数相同、但程序 id 全不相交（id 是内容哈希，改一行就换），配不上对`。
3. **`rewritten` 的措辞**：`程序被改写——程序 id 是内容哈希，改一行就换一个 id`。

### 改了什么

- **文案与注释按实测重写**：`--lines` 的「配不上对」理由、`程序对象被替换` 的说明、`diff_snapshots` 与配对处的大段注释、README 三处、pitfalls 两处（并把第 086 条那句对的补一句「1.76.0 已改回」）。
- **`--lines` 部分配对也要说清**：原来只在「一个都没配上」时解释，部分配上时没比的程序**一声不吭**，读的人会以为它们没变。现在分两档——全不相交说「id 全不相交」，部分配上说「另有 N 个程序没比」。**沉默会被读成结论**，这是同一堵墙第四次。
- **「没有差别」分两档说**（另一个假否定，同族）：默认口径只看条数、软元件角色、审查发现、参数，**不比指令原文**——`MOV K1 D0` → `MOV K5 D0` 条数一个不差、软元件还是那个 `D0`，在这个口径下完全隐形，旧文案却直接说「两个版本没有差别」。现在不带 `--lines` 只说「**在已比的口径下**没有差别」并点明没比原文；只有真逐条比过（`--lines` 且两版程序全配上）才说「两个版本没有差别」。
- **一处自相矛盾**：`程序变化` 段写「不强行配对」，紧接着 `--lines` 却把 1↔1 那一对配了并标出原 id。改成「`--lines` 只在两边各一个程序时按唯一候选配对，其余不强行配」，并加一条断言钉住「措辞与行为一致」。

### 新增 4 项断言

- `test_diff_pairs_same_id_across_versions`（**同 id、内容不同必须出 hunk**——真实工程里最常见的场景，1.74.0 认定它不可能）；
- `test_diff_replacement_text_agrees_with_lines_pairing`（同一份输出不能两句话互相打脸）；
- `test_diff_notes_partially_unpaired_programs`（部分配上要说「另有 N 个没比」）；
- `test_format_diff_says_no_difference_only_after_comparing_texts`（真比过原文才敢说没差别）。

### 没做

- **id 究竟是什么，不查了**：能证明「与内容无关」就够 `--diff` 用；再往下要拆 `!ProjectExInfo.dat`（100 字节，非 SQLite）与加密的 `*.txc`，没有证据链。
- **`--json` 仍然不给指令表**：`rows` 里只有条数、`segments`、`xref`（带 `text`）。机器通道要逐条指令只能自己拼 `xref`，而 `END`/`FEND`/`SRET`/`EI` 这类不碰软元件的指令根本取不到。这是一处真实的能力缺口，但加进去要把 `--json` 的体积翻倍，且得先想清楚谁在消费它——**这轮只记下，不改**。

## [1.75.0] — 2026-11-28

### 改动从哪来

原始要求里一直有一条「**性能更优异**」，从 1.63.0 到 1.74.0 十二个版本都没量化过——每一轮都在补覆盖面和判据，没人量过 `--all` 到底跑多久。这轮先测再改，不猜热点。

### 起点

`review_program.py --all --root D:/PLC/GXwrok`（23 个真实工程）**1.46 秒**；`cProfile` 下 2.057 秒 / 371 万次调用。`tottime` 前三名是 `_parse_param_body`（4.8 万次）、`_scan_param_slots`（4.6 万次）、`utf16_strings`（4.2 万次）——全在 `.w3pa` 参数解析里。

### 改动一：标量/数组记录不再扫 UTF-16 串

`_parse_param_body` 原来对**每一条**记录都调 `utf16_strings(body)`，而只有 `list` 记录的元素是变长字符串、需要它取组名。实测全库：**38934 条标量、6647 条数组，body 里一条串都没有；2788 条 `list` 里才有 511 条（18.3%）**。结构上也对得上——标量的值是定宽整数，数组元素也是定宽整数，变长字符串只出现在列表记录的元素里。

`utf16_strings` 调用 42182 → **3248** 次。省 0.14 秒（约一成）。

### 改动二：内部 SQLite 库读进内存，不落盘

`.gx3` 里每个程序一个 SQLite 库。原来每个库都是「写临时文件 → `sqlite3.connect` → 用完 `rmtree`」三次系统调用；`--all` 跑 23 个工程要开 129 个库，`nt.remove` 一项就 0.136 秒、`open` 0.132 秒、`connect` 0.151 秒，合计 **0.42 秒占整轮三成**。

改成 `Connection.deserialize()`（Python 3.11+）直接读进内存。库都不大——全库 179 个条目，**最大 397 KB、中位 80 KB、合计 21 MB**。

`_SQLITE_MEMORY_OK` 为假时退回临时文件的老路：**功能一样，只是慢，不能因此报错**。这条回退分支有单独一条断言守着——回退分支没人跑就等于没有，它坏了不会有人发现，直到有人用 3.10。

### 改动三：`_parse_param_body` 一次解四个 u32

原来分两次 `unpack_from`（`<III` 取前三个、再单独取元素数），现在一次 `<IIII`。顺带把 `len(body)` 缓存成局部 `total` 并传给 `_scan_param_slots`——`builtins.len` 的调用从 152 万次降到 73.5 万次。**这一项的收益在测量噪声内（<1%）**，保留是因为代码更短，不是为了快。

### 实测

同一台机器、同一份 `--all` 负载、同一进程内：

| 版本 | 耗时 |
| --- | --- |
| 1.74.0 原样 | 1.271 / 1.360 s |
| + 改动一（标量不取串） | 1.128 / 1.188 s |
| + 改动一 + 改动二（内存库） | 0.614 / 0.654 s |

**-52%**。子进程口径（含解释器启动）1.46 → **0.80 秒**。

**输出逐字节没变**：23 个工程的 `programs` / `blocks` / `comments` / `unit_config` / `meta` / `labels` / `param_groups` 全量序列化后 **10,281,324 字节，两条路径完全一致**；`--all` 的终端输出 1618 字节，改前改后一样。

### 怎么验证的

没有 git，拿不到改前的那份文件，所以**用回退路径当参照实现**：`_SQLITE_MEMORY_OK = False` 走的就是 1.74.0 的代码，两条路径各跑一遍全量快照比字节。这比「看一眼觉得对」强，也比「照记忆重写一遍再比」可靠——参照实现就是真的那份代码。

### 没做

- `_parse_param_body` 仍是 4.8 万次调用、每条建 3 个字典，占剩余耗时的大头。再快要靠改 API（按需解析，或让 `param_groups` 只给 `param_changes` 真正要的节点），那是接口变更，不是优化。
- `.gx3` 解压本身 633 次 `zlib.decompress`、0.048 秒，跑不掉。
- `Container` 仍整条 `zip.read`，没改成流式。

## [1.74.0] — 2026-11-28

### 方向从哪来

1.73.0 读完了 `--params`，剩下两个通道没完整读过：`--diff`（参数对比那一段）和 `--csv`（四张交付表）。这两处正好都受解析器修复影响，而且都是**用户直接拿走的东西**。读完发现三处问题，其中一处是**功能在真实数据上从来不会输出**。

### 改动一（真 bug）：`--lines` 结构性失效，十个版本没输出过

`--diff --lines` 的指令级对比只对「两版有同一个程序 id」的程序做。而**程序 id 是内容哈希**——改了内容就换 id。于是：

- `id 相同` → 内容一字不差 → `diff_instructions` 必然没有 hunk；
- `内容变了` → id 换了 → 永远配不上对。

**这个功能在真实 `.gx3` 上不可能有输出。** 而单元测试两边用的是同一个 id `p1`（真实文件里造不出「id 相同而内容不同」），所以它绿了十个版本。这跟 1.71.0 的 `R14` 哑判据是同一类坑：**夹具能证明「该报的会报」，证明不了「真实数据能走到这条路径」**。

修法分两档：

- **两边各只有一个程序时直接配对**——一对一是唯一的配法，不需要判断「哪个是哪个」，`programs["rewritten"]` 也已经下过「同一批程序被改写」的结论。抬头标出原 id：`程序 2439fc52…（原 8a43c97c…）`。
- **两个以上不配对**——zip 条目顺序不是程序身份，按顺序硬配就是猜。但要**说一句为什么**：原来静默返回空列表，用的人会以为「两版指令一模一样」。现在打一行「两版程序数相同、但程序 id 全不相交……配不上对」。

实测：`练习1.gx3 → 模拟量输入.gx3`（1↔1）现在能报出「改 24 条」并逐条列出 `- LD X0` / `+ LD SM8000`；`三角函数.gx3 → 二元一次方程.gx3`（2↔2）报出配不上对的原因。

### 改动二（真 bug）：只改参数时说「两个版本没有差别」

`format_diff` 结尾的「没有差别」判定漏了 `params`：

```python
if (not any(programs.values()) and not any(devices.values())
        and not any(findings.values()) and not result.get("instructions")):
```

只调参数、程序一行没动的版本对比（现场调参数是最常见的一种），会先打出「参数组变化：`AnalogInput` 内容变了、`NID_ADChange_01` 否 → 是」，紧接着打「两个版本没有差别」——**同一份输出里两句话互相打脸**。

两处一起补：

1. 判定加上 `not any(params.values())`；
2. 抬头加一行 `参数 15 组 ｜ 3 组有变化`。参数组数通常不变、变的是组里的内容，所以报「几组有变化」。没有这一行时，抬头五个数全是 0，读的人会直接判定「没改」。

### 改动三：CSV「备注」列按点挂发现，不再靠消息文本正则

双轴工程的软元件清单里，7 行贴着同一段 400 字的 `R07` 备注，其中 **3 行讲的不是自己**：

| 行 | 备注 |
| --- | --- |
| `M0`（触点×1 驱动×1 复位×3） | `R07 4 个中间软元件被当触点读…：M25 M26 M7 M8；它们都只有 RST M0 M100 的范围清零` |
| `M2`（触点×1 引用×1） | 同上 |
| `M23`（触点×1 引用×1） | 同上 |

根因：`_device_findings()` 用正则匹配消息文本，而 `R07` 的消息里带一句「它们都只有 `RST M0 M100` 的范围清零」——`M0` 确实在文本里，但它是**范围起点**，不是被报的点。正则判不了「这个名字在句子里是主语还是边界」。

修法：`finding(..., devices=[...])` 声明「这条发现讲的是哪几个软元件」，`_device_findings()` 优先用它，没给才退回文本正则（老发现不用改，行为不变）。`R07` 传 `[device for device, _, _ in undriven]`。

修后：只有 `M7`/`M8`/`M25`/`M26` 四行带备注，`M0`/`M2`/`M23` 清空。

### 改动四：一处文档写反了方向

`parse_param_records` 的说明写「`模拟量输入.gx3` 的 A/D 转换允许 **0→1**、平均处理 0→1、平均次数 0→1000」，实际是 **1→0**（`练习1` 是允许、`模拟量输入` 是禁止）。方向反了不只是笔误：**`模拟量输入.gx3` 被 `R24` 报出来的原因正是它禁止**——文档和工具结论相反。改成「`练习1` → `模拟量输入`：1→0、0→1、0→1000」并写明这条就是 `R24` 的样本。

顺带把 `（空格）` 改成 `（空）`：未勾的格子有两种存法（`0x20` 与 `0x00`），写「空格」对 `0x00` 那些是错的（与 1.73.0 的 `（全空）` 统一）。

### 验证

- 回归 638 → **646 项**（新增 8 项：1↔1 配对、多程序配不上对要说明、没要 `--lines` 不解释、只改参数不算没差别、真没差别仍说没差别、`devices` 优先 / 退回正则 / 默认空表）。
- 全库 23 工程基线不变 **0 错误 / 2 警告 / 7 提示**；17 golden、27 变异、30 触发器、十项自检全绿。

### 没做的事

- **多程序工程仍不配对**。要配对得有程序身份，而 `.gx3` 里的程序名还没解出来（`Config.xml` 只有型号，`StepInfo.db` 只有块/步，`LabelData.db` 的 POU 名走 `LabelID` 与程序 id 对不上）。`scan_library.py` 早就记着「程序 id 不是界面上的程序名」，这条边界没变。要解它得先把 POU 名与程序 id 的对应关系理出来——那是另一件事。
- **CSV 的「程序」列仍是哈希**。同上，没有名字可填。报告那边截 8 位、CSV 用全 id，是为了报告表格窄、CSV 要能对得上——两处不一致是有意的，不强行统一。

## [1.73.0] — 2026-11-28

### 方向从哪来

1.72.0 把七个输出通道读完了六个，剩下 `--params <组名>` 一直没完整读过——因为「节点名翻不成中文」这条边界早就确认过，看着没什么可看。这轮把 `--params HighSpeedIO` 的 230 行从头读到尾，三处不对：

1. 230 行里 `（列表）` 占了一大片，而且正好是最有用的那些——轴参数、PID 软元件分配、比较表输出软元件；
2. `类型` 列有 56 行是 `-`，没说为什么；
3. 值长的行（`16 项 [0]=A [1]=B`）把行尾的「≠默认」挤到看不清的位置。

第 1 条不是文案问题，是解析器丢了数据。

### 改动一（真 bug）：数组元素是变长的，固定 16 字节步进把「有勾选的那张表」全丢了

`.w3pa` 的数组记录，元素结构是 `[状态:u32][0x80000000|序号:u32][值宽度:u32][值:值宽度字节]`——**元素总长是 `12 + 值宽度`，不是 16**。1.47.0 定这个布局时按「值恒占 4 字节」写成固定 16 字节步进，全库 4296 条数组记录逐条验过「索引字段 = `0x80000000|k`」，零例外——所以一直以为是对的。

漏掉的是**值宽度不是 4 的那批**：

- 高速 IO 的勾选表里，未勾的格子存 4 字节（`0x20`），勾上的存 2 字节（`○` = `0x25CB`）；
- 8 通道的 `ComboBool` 数组（`NID_HSIO_Pos_OPRValid`、`Counter_UseSet`…）每个元素 1 字节；
- 软元件数组（`NID_HSIO_CmpTbl_OutputDev`、`NID_CpuPID_*_Device`…）每个元素 2 字节；
- `NID_HSIO_Pos_AddDogSignDevice` 6 字节。

按 16 字节走两步就错位，索引校验失败 → 整条落进 `list` 分支 → 报「（列表）」，**值一个都读不到**。

**最刺眼的一点**：全空格的勾选表元素恰好都是 4 字节，按 16 字节步进照样对。所以满屏的「（全空格）」不是事实，是**解析失败之后的默认脸**——恰恰是有内容的那几条被丢了。

改成按 `12 + 值宽度` 逐元素步进后：

| | 修前 | 修后 |
| --- | --- | --- |
| `array` | 4301 | **6647** |
| `list` | 5134 | **2788** |
| `scalar` | 38934 | 38934（**一条没变**，没有标量被误判成数组） |

补回 2346 条记录（59 种 `ComboBool` 数组 + 42 种软元件数组）。原来那 4296 条按新算法逐元素复算，**4296 一致 / 0 不同**——不是换了一套算法，是把边界补上。

### 改动二：`0x00` 也是「未勾」

修好解析立刻露出第二个问题：`高速计数器.gx3` 的 `NID_HSIO_ICheck_Counter_CH1` 16 个格子里 12 个存的是 `0x00`，只有 2 个是 `A`/`B`。原代码只把 `0x20`（空格）当未勾，于是：

- 输出成 `[2]= ` 后面跟一个看不见的字符；
- `_value_equals_default` 把 12 个 `0x00` 当成「和默认值 `" "` 不同」→ 整行误标「改过」。

抽 `_PARAM_BLANK_CHARS = {" ", "\x00"}` 与 `_is_blank_char()`，渲染与比对两处共用。`（全空格）` 一并改成 `（全空）`——说「空格」是把一半的事实当成全部。

### 改动三：「≠默认」挪到行首

值的长短差得远（`1000` / `否` / `16 项 [0]=A [1]=B` / `16 项 全是 9`），行尾标记永远对不齐，扫一眼反而看不出哪几行改过。改成**行首 `*`**：占固定一列，`grep '^\*'` 也能直接筛。逐项默认值仍在 `--report` 的「参数改动清单」里，不重复。

### 改动四：数组值折叠

230 行里 100 多条是「16 个元素全相同」，逐项铺开既刷屏又看不出这条有没有内容：

- 全一样 → `16 项 全是 9`；
- `ComboBool` 不一样 → `8 项 是：[0]`（只报勾上的位置，不铺 8 个「否」）。

### 改动五：`类型 -` 给个交代

`NID_IOL_*` 这类节点在 `ParamWndinfoChannelTbl`/`ParamWndinfoSimpleItemTbl` 里没有记录——它们不是参数界面上的可编辑项（是总线槽位信息）。原来只写「类型缺失时退回整数，不猜」，读的人分不清「坏了」和「本来就没有」。现在报数量并说明来源。

### 验证

- **判定没变脏**：`param_changes()` 全库 72 → **82 条**，16 个「只写梯形图、没动过参数」的工程**仍然全部归零**；新增 10 条全落在真用到高速 IO 的 5 个工程上（`三菱高速脉冲-双轴` 22→24、`三菱高速脉冲` 13→15、`三菱高速脉冲-单轴` 13→15、`三菱运料系统` 8→10、`高速计数器` 5→7）。
- **内容对得上程序**：`高速计数器.gx3` 报 `Counter_UseSet = 是：[0]`（那个工程正是只用 CH1）、`ICheck_Counter_CH1 = [0]=A [1]=B`（CH1 走 A/B 相）；`三菱高速脉冲-双轴` 报 `Pos_OPRValid = 是：[0][1][2]`、`Pos_ClearSignOutValid = 是：[3]`、`PNumPerRotation = 4 项 6400 6400 6400 2000`。
- **全库基线不变**：23 工程 0 错误 / 2 警告 / 7 提示。
- 回归 631 → **638 项**（新增 7 项：变长元素、有勾选的勾选表能解、统一值折叠、`ComboBool` 位置、`0x00` 当空白 ×2、类型缺失说明），17 项 golden、27 项变异、十项自检全绿。

### 没做的事

- **软元件编码不翻译**。2 字节的 `BuiltInUnitDevice` 值域和 `szDefaultValue` 对得上（`NID_HSIO_Pos_OutputDevicePC` 默认 `0/1/2/3`、`NID_HSIO_LCounter_CountDevice` 默认 `235/236/…`），看着像「只有编号、字母在节点名里」；但 6 字节的 `Pos_AddDogSignDevice` 是 `0x300058`，量级完全不同。两种编码并存，没有对照样本，**只报原始值**。
- **`（列表）` 剩下的 2788 条不硬解**。它们是 `NID_DeviceName*`、`NID_ProgramSetting_List` 这类变长字符串列表，`utf16_strings()` 在这些记录里取不到串——取不到就说取不到，不拿元素个数冒充值。
- **230 行不分页/不筛选**。行首 `*` 加值折叠后已经能扫，再加 `--params 组名:过滤` 是另一种接口设计，等真有需求再说。

## [1.72.0] — 2026-11-28

### 方向从哪来

上一轮的变异测试证明「判据能报」，没证明「报得对」。这轮给 `tests/run_mutation.py` 加 `--show`，把 27 条变异触发的发现**全文**（消息/证据/反证/改法/验证）打出来，一条条读。**读输出，不只读断言**——这是第三次用同一个办法，三次都有收获。

### 改动一：软元件名和后文粘在一起（4 处）

```
Y1被 2 条指令驱动…          ← 该是「Y1 被」
M900有 1 组 SET…            ← 该是「M900 有」
M920既用 OUT 又用 SET…      ← 该是「M920 既用」
Y3被当触点读了 1 次…        ← 该是「Y3 被当」
```

模板写的是 `"%s被"`，`_label()` 在没有注释时返回裸软元件名，于是粘连；有注释时返回 `Y1（卸料）`，全角括号自带间隔，所以只在「没写注释的工程」上看得见。`R15` 一直是 `"%s 在"`（带空格），所以**同一个文件里两种写法混着**。

### 改动二：`R25` 一条指令报一次

注入轴号后 `三菱高速脉冲-单轴.gx3` 有 8 条定位指令指向轴 3，逐条报就是 **8 条一模一样的消息**，只有证据行不同。改成按轴聚合：「程序用了轴 3 的定位指令（8 处）…」+ 8 条证据。`R04`/`R07` 早就按设备聚合了，这里当时漏了。

### 改动三：`R07` 的验证方法里混进了开发者备注

```
从 HMI 或通信侧手动写一次这个软元件——会变就说明是外部写入、本条不成立；
再查工程里别的程序有没有写它（导出成 CSV 后每条要能独立读，所以这里不写「同上」）
                                                              ↑ 这是写给维护者的
```

1.56.0 定了「验证方法不许写『同上』」的规矩，为了过测试，**把规矩本身写进了用户可见的文案**。改成真正的动作：「`--all --root <目录> --csv <输出>` 导出后按软元件名搜『用法』列」。

### 改动四：证据行只给助记符，还得回去数第几条

```
R02 证据：第 19 条 OUT ｜ 第 36 条 OUT          ← 哪个软元件？
```

改成完整原文：「第 19 条 OUT Y0 ｜ 第 36 条 OUT Y0」。`R02`/`R05`/`R16` 三处都只取了 `op`，其余判据用的是 `xref.texts[index]`——同一份输出里两种格式。

### 改动五：`R15` 的证据里带着 `END`

```
R15 证据：第 36 条 LD X0 ｜ 第 37 条 ANI X0 ｜ 第 38 条 OUT M980 ｜ 第 39 条 END
                                                                  ↑ 不属于这条梯级
```

和 `R14` 同一个根因（`split_rungs` 把 `END` 包进最后一个梯级），只是 `R15` 的判定没受影响，所以一直没人注意。改成 `_rung_texts` **默认跳过** `_BLOCK_END_OPS`，所有调用点一起受益。

### 改动六：`R05` 的结论没提顺序，反证是空的

原来一句话说死：「混用会出现『置位被下一梯级清掉』」。实际上：

- `SET` 排在 `OUT` **之前** → 每次扫描到那条 `OUT` 都把置位清掉，`SET` 白写；
- `SET` 排在 `OUT` **之后** → 置位当周期有效，下一周期才被覆盖。

而且「下一梯级」也不是准确说法（是**下一次执行到那条 `OUT`**）。现在按 `drives` 里的下标比出顺序，给两种结论；反证补上「如果那条 `OUT` 的梯级恒不成立（被跳转/主控跳过），`SET` 是能保持的」。

### 改动七：两处措辞

- `R03`「有 1 **处** SET」→「有 1 **组** SET（共 2 条）」——一组里可能不止两条。
- `R16`「超出 CPU 的 16 点输出」→「超出 CPU 的**物理输出点数**（16 点，型号）」——原话读不出「物理」这层，而这条判据的全部意义就在「设备存在但没端子」。

### 验收

- 回归 **631 项**（+4：`R05` 两种顺序、`R05` 反证非空、`R25` 按轴聚合、`_rung_texts` 默认跳过 `END`），全绿；
- 变异测试 **27 项**、golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**（改的全是文案与证据格式，不动判定）。

## [1.71.0] — 2026-11-28

### 方向从哪来

上一轮算出「26 项判据里只有 4 项在真实工程上触发过，其余 22 项只有合成夹具」。这轮不补夹具——夹具是照着判据写的，用同一份理解验证同一份理解。改成**在真实工程的指令表上注入缺陷**：变异测试。

### 改动一：`tests/run_mutation.py`（新文件）

拿真实工程的完整指令表，注入一个最小缺陷，断言「该码出现 + 不出现别的码」：

```
R01 删掉 END 指令、且没有 end 块             通过
R02 复制一条已有的 OUT                     通过
...
R26 有中断程序、但整个工程没有 EI              通过
--------------------------------------------------------------
R02 真实工程里同一个输出被两条 OUT 驱动          通过（真实缺陷）
R07 真实工程里中间软元件只读未驱动               通过（真实缺陷）
R17 真实工程里输出点没写注释                  通过（真实缺陷）
R24 真实工程里用了被禁止的模拟量通道             通过（真实缺陷）

通过 27 ｜ 失败 0 ｜ 跳过 0（共 27 项）
```

按工程能力选底：SFC 判据用带 `STL` 的工程、子程序判据用带 `FEND` + `P` 的工程、轴判据用高速脉冲工程——**用错工程不是「判据坏了」，是「没给它机会」**。缺工程时跳过并明说，不静默通过。

### 改动二：抓到 `R14` 一个十版本的哑判据

变异测试第一天就抓出真 bug：

**`R14`（整条梯级只有触点、没有输出）在全库 23 个工程上一次都报不出来。**

`split_rungs` 的最后一个梯级会把 `END` 包进去（`end` 到指令表末尾），于是 `ops` 里永远有个 `END`，「全是触点」判不成立。原来那条单元测试用的是 `review("LD X0", "AND X1")`——**没有 `END`**，所以一直看着正常。**这是合成夹具的结构性盲区：它缺了真实工程里必然存在的收尾指令。**

修法：`_BLOCK_END_OPS = {"END", "FEND"}`，判据和证据渲染都排掉它们。

### 改动三：`OUT` + `SET` 混用不再报三条，而且不再说错话

一条 `OUT M0` + `SET M0` 原来报 R02、R04、R05 三条，其中两句在混用语境下**都不成立**：

- `R02` 说「输出以**最下面**的线圈为准」——`SET` 不是线圈，这句话对 `SET` 没有意义；
- `R04` 说「只有 `SET` 没有 `RST`，停机路径要靠断电」——`OUT` 每周期就在重写这个位，它本身就是复位路径。

修法：`R02` 要求「至少两个线圈」（`len(coil) < 2` 跳过），`R04` 在「还有非 `SET` 驱动」时跳过。两条 `OUT` 的真双线圈照报，只有 `SET` 的照报 R04。

### 改动四：变异脚本自己也踩了两个坑（记下来）

- **重建指令表时只传 `{"text": ...}` 会让 `P0` 解析成助记符 `P0`**：`mnemonic_of` 优先用结构字段，`P 0` 的 text 恰好是 `"P0"`（标签不带空格），按文本切就全错了。表现是「插入两条无关指令后所有 P 标号都消失」，R08/R11 成片误报。变异必须保留原始指令 dict。
- **`project_ei` 不在 `container.meta()` 里**：它是 `review_project` 扫完全部程序才算的工程级事实，而且要写在 `with Container(...)` 块**内**——容器一退出就把解包出来的临时目录删了。

### 验收

- 回归 **627 项**（+5：带 `END` 的悬空梯级、证据不含 `END`、混用只报 R05、两条 OUT 照报 R02、只有 SET 照报 R04），全绿；
- **变异测试 27 项**（22 项注入 + 4 项真实缺陷 + `R02` 两种都算），全绿，0 跳过；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**（`R14` 修好后全库没有悬空梯级，混用抑制也不影响这 23 个工程）。

## [1.70.0] — 2026-11-28

### 方向从哪来

上一轮修了「报告标了、CSV 没标」。这轮接着把**还没读过的输出通道**读一遍（`--params`、`--diff`），并顺手做了一次「判据 × 样本」的账。

### 改动一：`--params` 也在列空 `.w3pa`

1.68.0 只在报告里跳过了 `0 字节 0 记录` 的空组，终端没改：

```
  共 20 个（具名 13 个）
  （无组名）  0 字节  0 条  49de8f30508bf3cd.w3pa
  （无组名）  0 字节  0 条  6d629f724cbdd4ca.w3pa
```

抽出 `readable_param_groups()` 给报告和终端共用。抬头改成报**文件总数**并单说空文件数：

```
参数组 三菱运料系统.gx3 ｜ FX5U-32MR/ES ｜ 共 20 个（具名 13 个，2 个空文件未列出）
```

——否则「共 20 个」下面只列 18 行，读的人会以为丢了两行。全空时输出「N 个 `.w3pa` 全是空的——没有可读的参数组」。

### 改动二：`--diff` 把「改写」说成了「增删」

程序 id 是**内容哈希**，同一个程序改一行，id 就整个换掉。所以：

```
三菱练习1.gx3 → 三菱练习2.gx3（程序数 1 → 1）

程序变化
  + 07c1bd4be5dcec8c  53 条指令 ｜ 7 个梯级（新增程序）   ← 假的
  - 617048f519f8f2ce  原 25 条指令 ｜ 4 个梯级（程序已删除） ← 假的
```

读起来像一增一删，实际是同一个 MAIN 被改写。现在程序数不变而 id 完全不相交时报：

```
程序变化
  程序被改写——程序 id 是内容哈希，改一行就换一个 id，所以不是新增也不是删除（按 id 配不上对，不强行配对）
  → 07c1bd4be5dcec8c  53 条指令 ｜ 7 个梯级
  ← 617048f519f8f2ce  原 25 条指令 ｜ 4 个梯级
```

**不按排序硬配对**——id 配不上就是配不上，硬配出来的「旧 p1 → 新 p2」是编的。程序数变了才还是增删。

### 改动三：`R24` 的 A/D 与 D/A 后果分开说

原来一句「读到/写进的值无效」把两头糊在一起。输入通道关掉是「读到的是无效值」，输出通道关掉是「写进去的数不会真正输出成电压/电流」。

### 改动四：把「哪些判据真跑过」算清楚，如实写进文档

对 26 项判据统计「全库真实命中次数」与「测试夹具数」：

| | 数量 | 是哪些 |
| --- | --- | --- |
| 真实触发过 | **4** | `R02`、`R07`、`R17`、`R24` |
| 只有合成夹具 | **22** | 其余全部 |

夹具是**受控阳性对照**（证明「该报的会报」），全库零误报证明「不该报的不报」——但两者加起来**仍不等于「判据在真实缺陷上验证过」**，因为「没触发」也可能只是因为工程本身都是对的。所以基线里的「0 错误」应读作「26 项对着这 23 个工程都没乱报，其中 4 项真报过」，不是「26 项都验过」。

顺带查了三个想加但**没有样本**的方向，按「没样本不写判据」放弃：定时器设定后没人读（全库 4 个 `T` 全被读）、计数器（全库 0 个 `C`）、同一 `D` 被 16 位与 32 位指令混用（修正 `startswith("D")` 把 `DIV` 误判后为 0）、跨程序双线圈（23 个工程全是单程序）。

### 验收

- 回归 **622 项**（+6：终端跳过空组 / 全空说明 / diff 改写 / 数目变才增删 / 无变化不出空标题 / R24 两侧措辞），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**（改的是输出措辞与参数列表，不动判据）。

## [1.69.0] — 2026-11-28

### 方向从哪来

上一轮（1.68.0）只在**报告**里加了「输出点没有 `OUT`/`SET`」的记号，当时没检查另外两个通道。这轮把同一个工程分别用 `--report` / `--csv` / `--devices` 导一遍对照，发现：

```
报告    | Y1 | 卸料 | 输出 | 复位×3 引用×3（无 `OUT`/`SET`） |
CSV     Y1,卸料,输出,复位×3 引用×3,          ← 备注列空，什么都没说
终端     Y1  卸料   复位×3 引用×3            ← 同上
```

同一批事实写了三遍，改一处漏两处。CSV 是**发给现场的那一份**，漏了就等于没做。

### 改动一：判定抽成一份，三个通道共用

新增 `io_direction(prefix)`、`_is_undriven_output(item, direction)`、`usage_text(item, direction, markdown=False)`，`format_devices` / `format_report` / `csv_io_table` 全部改为调用它们。区别只剩两处，都是渲染层的：

- Markdown 加反引号（`（无 \`OUT\`/\`SET\`）`），终端与 CSV 是纯文本（`（无 OUT/SET）`）；
- CSV 没有表下注脚的位置，原因落进「备注」列：`可能由指令的软元件操作数写入（HSCS/DSZR/DRVI 的目标、ADPRW 的存放区），也可能是真的漏了驱动`。

`--json` 不动：它输出的是原始 `rows`（含 `xref.uses` 的完整角色表），「有没有驱动」是可从原始数据派生的判断，机器通道不该塞人看的措辞。

### 改动二：注脚举例补 `ADPRW`（全库扫描发现的）

改完拿 23 个工程全跑一遍，标出来的输出点只有 3 个：

| 工程 | 点 | 用法 | 实际写入路径 |
| --- | --- | --- | --- |
| `三菱运料系统` | `Y1` 卸料 | 复位×3 引用×3 | `HSCS K20000 K1 Y1` 第 4 操作数 |
| `高速计数器` | `Y0` | 引用×2 | `HSCS K3000 K1 Y0` / `HSCR K5000 K1 Y0` |
| `通信` | `Y0` | 引用×2 | `ADPRW K1 H1 K0 K8 Y0 M3` 的存放区 |

第三个是原注脚解释不了的——1.68.0 只写了「`HSCS`/`DSZR`/`DRVI` 这类指令的第 4 操作数」。`ADPRW` 的 `Y0` 是 Modbus 读回的**目标缓冲**（本仓库早在 v1.2x 就核过这条：`ADPRW K1 H1 K0 K8 Y0 M3` 里 `Y0` 是存放区），也是「没有 `OUT`/`SET` 但确实会动」的点。注脚改成「指令的**软元件操作数**」并列举两类，不再假装只有定位指令会这样。

56 个输出点里 3 个（5%）命中，逐个核过都是真「没有 `OUT`/`SET`」，没有误标。

### 验收

- 回归 **616 项**（+7：终端标注 / 终端不标有驱动的 / CSV 用法列标注 / CSV 备注解释 / CSV 不标有驱动的 / 备注与发现共存 / **报告与 CSV 判定必须一致**），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**（改的是渲染层，不动判据）。

## [1.68.0] — 2026-11-28

### 方向从哪来

上一轮「真的去读一遍生成的报告」抓出了 IO 分配表里的假点位。这轮用同一个办法把**整份报告从头读到尾**（112 行，五节全看），又抓到两处。

### 改动一：输出点没有 `OUT`/`SET` 时标出来

`三菱运料系统.gx3` 的 IO 分配表里有一行：

```
| Y1 | 卸料 | 输出 | 复位×3 引用×3 |
```

`Y1` 是「卸料」，用法里却**没有「驱动」**。看程序才明白：

```
29  HSCS K20000 K1 Y1    ← 置位 Y1（第 4 操作数是目标）
36  RST Y1
43  HSCS K32000 K1 Y1
50  RST Y1
```

它由 `HSCS` 置位、`RST` 复位，而 `HSCS` 的操作数角色只是「引用」——工具只记「用了」不记方向（v1.62.0 定下的规矩）。所以「没有驱动」是**工具的能力边界**，不是程序漏写。

但用户看到那行只会有一个反应：「卸料怎么没驱动？」现在标注出来：

```
| Y1 | 卸料 | 输出 | 复位×3 引用×3（无 `OUT`/`SET`） |
```

并在表下加脚注说明可能是哪类指令驱动的、也可能真的漏了。和 v1.64.0 给 `R07` 分「只有范围清零 / 无写入痕迹」是同一个思路：**把「我看到了什么」和「我没看到什么」分开说**。

### 改动二：跳过 0 字节 0 记录的空 `.w3pa`

参数组表里有这么两行：

```
| （无组名） | 0 字节 | 0 | - |
| （无组名） | 0 字节 | 0 | - |
```

`三菱运料系统.gx3` 的 20 个 `.w3pa` 里有 2 个是空的。空文件不含任何信息，列出来只是噪音——现在跳过（20 → 18 行）。

顺带补了一个「全空」分支：如果所有 `.w3pa` 都是空的，输出「（本工程没有可读的参数组——`.w3pa` 文件都不存在或全为空）」而不是一张空表。**空表看起来像解析失败，实际是「本来就没有」**。

### 验收

- 回归 **609 项**（+4：IO 表标注无驱动的输出点、有驱动的输出点不标、跳过空参数组、全空时说明原因），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**（这两处改的是报告渲染，不动判据）。

## [1.67.0] — 2026-11-28

### 方向从哪来

`R17` 一直提「IO 分配表的信号名称取自注释」。这轮实际去看了一眼生成的报告，发现第一节里有一行：

```
| Y0 | - | 输出 | 复位×1 |
```

`Y0` 在这个工程里**从来没被驱动过**——它只是 `RST Y0 Y100` 的范围**起点**。

这是 v1.63.0 那根病根的**第三个表现**：范围复位的两个端点都被当成真实点位。前两轮修的是「判据看不见区间中间」（`R04`）和「谎称没有写入」（`R06`/`R07`），这次是「把区间端点当成点」。

### 影响面：4 处，同一个口径错误

`RST M0 M100` 里 `M0` 是范围起点（角色「复位」）、`M100` 是终点（角色「范围」），程序里既没读过也没驱动过它们。代码里只排除了 `{"范围"}`，漏了 `{"复位"}`：

| 位置 | 后果 |
|---|---|
| `device_inventory()` | IO 分配表里出现「Y0 ｜ 输出 ｜ 复位×1」这种假点位 |
| `check_missing_output_comment()`（`R17`） | 报「Y0 没写注释」——`Y0` 根本不是输出点 |
| `count_real_devices()` | 报告头「软元件」计数多算 |
| `_fingerprint()`（`--diff` 用） | 指纹里含假点位，`--diff` 会多报「软元件变化」 |

统一改成 **`roles <= {"复位", "范围"}`**——只有这两个角色的才排除。

### 一处差点改过头

初版写成 `not (roles & {"触点", "驱动"})`（「没有触点也没有驱动就排除」），跑测试立刻红了：`MOV K1 D0` 里的 `D0` 角色只是「**引用**」，按那个条件会被排掉——可它明明是被写的真实点位。

正确条件是「**只有**复位/范围角色」，不是「没有触点/驱动角色」。两者的差别就在「引用」这一类上。

### 效果

- IO 分配表：`Y0` 那行消失，只剩真正被驱动的 `Y4`；
- `R17` 的 4 条发现内容变准：`Y0 Y4` → `Y4`、`Y0 Y5 Y6` → `Y5 Y6`、`Y0 Y4` → `Y4`（顺序喷泉的 `Y0` 保留，因为它有 `OUT Y0`，是真点位）；
- 发现数不变（9 条），但**每条的内容不再含假点位**。

### 验收

- 回归 **605 项**（+2：范围端点如果另外被读过要保留、只有「引用」角色的设备要保留），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**。

## [1.66.0] — 2026-11-28

### 方向从哪来

`SKILL.md` 里写着「**26 项检查**」，`package_check.py` 的 C4 只校验「回归/golden 项数」。也就是说**判据项数这个数字没人看守**——加一条判据忘了改文档，数字就悄悄过期，而自检照样 PASS。

这正是自己定的规矩里那条：**写进文档的数字要么有检查守着、要么别写具体值**。

### 改动：C4 增加「判据项数」一类

- `CLAIM_PATTERNS` 加 `"检查": re.compile(r"(\d+)\s*项检查")`；
- 实际值从 `CHECKS = (...)` 元组的元素个数算——**不数 `def check_`**：那会把 `_set_condition` 这类辅助函数算进来，也会漏掉改了名的判据。`CHECKS` 才是权威；
- 验证过它真能抓错：把 `SKILL.md` 的 26 改成 25 → 退出码 1、准确报出「文档写 25，源码实际 26」；改回 → PASS。

### 顺带修正一个口径错误

新检查一上线就报了 3 条，全在 `references/evidence-ledger.md` 里——「16 项检查」「19 项检查」「25 项检查」。那**不是当前声明**，是台账记录当时有几项判据。

原来的 `REF_WHITELIST` 只豁免 `CHANGELOG.md`，靠它顺便挡住历史数字是巧合而不是设计（`CHANGELOG.md` 里的「回归 591 → 595 项」恰好不匹配 `回归` 的正则，才没报）。

新增 `HISTORY_DOCS = {"CHANGELOG.md", "references/evidence-ledger.md"}`，专门用于「声明类数字」的豁免。**拿历史记录去比当前源码，等于要求台账跟着改——那是把台账当说明书。** C2 引用检查仍按原 `REF_WHITELIST`，两者不混。

### 验收

- 回归 **603 项**（+4：判据项数不符报 C4、一致时通过、辅助函数不计数、历史文档豁免），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 7 提示**。

## [1.65.0] — 2026-11-28

### 方向从哪来

`R03` 在 1.63.0 被降成提示，但降级只是承认它「够不上警告」，没解决它**根本不构成缺陷**这件事。1.64.0 结束时它仍占着全库 13 条发现里的 4 条——**31% 的输出是噪音**。

### 实测：4 条发现，没有一组条件完全相同

| 工程 | 软元件 | 三处 `SET` 的条件 |
|---|---|---|
| `三菱运料系统.gx3` | `Y2` | `LD M1` / `LD M2` / `LD M3` 三个顺序步（`M1∧T0`、`M2∧T1`、`M3∧T2`） |
| `投币系统.gx3` | `M0` | 同一 `MPS` 块三个并联分支（`AND Y0` / `AND Y1` / `AND Y2`） |
| `三菱简易投币机.gx3` | `M0` | 同上 |

`SET` 幂等，多处置位**本身不出错**。三条都能被「并联置位」这一个解释完整讲通——按「一个样本 + 能被另一种解释完整讲通 = 不是证据」，它们连提示都不该是。

### 改动：判据从「`SET` 了几次」换成「条件有没有一字不差」

**条件 = 梯级起点到该 `SET` 之间、排除驱动/复位指令的文本序列。**

排除驱动是必需的：不排除的话前一个 `SET` 会把后一个的条件文本撑长，「同一条件 + 两个 `SET`」永远比不出相同——判据就废了。

```
LD X0
SET M1        ← 条件 = ('LD X0',)
LD X0
SET M1        ← 条件 = ('LD X0',)   ← 相同 → 报
```

「条件一字不差」是复制粘贴后忘了改条件的**硬证据**，不是「多半是抄重」这种推断。级别从提示回到**警告**。

### 两条边界

- **`MPS` 分支内的抄重会漏报**：后续分支的条件文本累积了前面分支的（`AND Y0 MRD AND Y1`），两条看起来就不一样了。宁可漏——判据只报「整条梯级从头抄到尾」这种确定的形状；
- **条件差一个字就不是抄重**：`AND Y0` vs `AND Y1` 是并联置位，不是抄重。这条正是把 4 条噪音挡在外面的那道闸。

### 顺带删掉死参数

1.63.0 给 `reset_covered(device, low, high)` 加了 `low`/`high`，用途只有一个：让 `R03` 判「这一对 `SET` 之间有没有范围复位」。判据换掉后没有调用者了，参数删除、docstring 里写明「需要判『某一对指令之间有没有复位』的，这个接口帮不上忙」。

### 验收

- 回归 **599 项**（`R03` 的四条旧测试全部重写：条件相同才报、条件不同不报、三处相同算一组、旧文案消失；另加「并联置位不报 `R03`」与「全是 `SET` 归 `R03` 不归 `R02`」），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线：**0 错误 / 2 警告 / 11 提示 → 0 错误 / 2 警告 / 7 提示**（发现 13 → 9，`R03` 归零）。

## [1.64.0] — 2026-11-28

### 方向从哪来

上一轮修了 `R04` 因范围复位覆盖而**误报**。但同一根病根还有**另一半**没修：`R06`/`R07` 的消息写着「本程序里既没有线圈写入、也没有数据操作数引用」——`RST M0 M100` 明明就是写入。

这是上一轮自己在验收里点出「措辞不准」却留下没动的地方。**消息声称的比代码做的多，比缺功能更糟**：用户读到「没有任何写入」，会以为工具已经查过全部写入痕迹。

### 实测：15 个软元件，15 个都在范围复位里

| 工程 | `R07` 报的设备 | 范围覆盖 |
|---|---|---|
| `三菱高速脉冲-单轴.gx3` | `M4` `M5` `M6` `M7` `M8` | `RST M0 M100` |
| `三菱高速脉冲-双轴.gx3` | `M25` `M26` `M7` `M8` | `RST M0 M100` ×2 |
| `三菱高速脉冲.gx3` | `M0` `M4` `M5` `M6` `M7` `M8` | `RST M0 M100`、`RST M0 M3` |

**没有一个是「真的没有任何写入」**——旧消息对每一条都不准确。

### 改动：分两类说

- **只有范围清零**：「它们都只有 `RST M0 M100` 的范围清零——清零之后没人置位，读到的一直是 0」。结论仍然成立（这正是 `R07` 想说的），只是不再谎称「没有写入」；
- **连写入痕迹都没有**：「多半是编号打错」——这才是原消息真正适用的场景。

`R06`（输出点，错误级）同一条规矩：「整个程序没有置位路径（`OUT`/`SET`/`PLS` 一个都没有）——只有 `RST Y0 Y100` 的范围清零，清零后没人置位，读到的一直是 0」。

### 顺带修两个真 bug

- **`R06` 的「另有 N 个」数错了**：那段写在 `for` 循环内部，而 `ambiguous` 是**累积**的——第一个设备报的时候列表还是空的，后续设备会带上前面累积的。现在移到循环外，只追加到第一条消息（跨设备的信息塞进每一条会重复 N 次）。
- **`R07` 的消息重复点名同一个设备**：初版把「连写入痕迹都没有」写成「**另有** N 个（…）」，但 `clean` 是 `undriven` 的子集、主体已经列过它们——实测 `M9` 在一条消息里出现了两次。改成「其中 / 另外」的从属说法，并加了 `message.count("M9") == 1` 的测试钉住。

### 为什么没做 `R04` 的判据强度升级

想过让它区分「初始化清零」和「运行中复位」（`三菱运料系统.gx3` 的 `M1` 被 `SET@15` 置位后，唯一复位是 `LD SM8002` 下的 `RST M0 M100`，很可能是个真缺陷）。但这条路撞上同一个老问题：`M1` 和 `Y2` 都以**「引用」角色**出现在 `HSCR K20000 K1 M1` / `HSCR K20000 K1 Y2` 里，而 `HSCR` 的操作数语义（哪个是计数器号、哪个是被复位的软元件）**没有逐条核对的依据**。按「没有样本就不写解析器」的规矩，不建这张表——判据强度停在「有没有复位路径」，比编一个方向表安全。

### 验收

- 回归 **598 项**（+3：`R07` 改断言、设备名不重复、范围清零说「读到的一直是 0」、`R06` 同两条），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 2 警告 / 11 提示**（这轮改的是措辞与聚合逻辑，没有增减发现）。

## [1.63.0] — 2026-11-28

### 方向从哪来

上一轮修了 `R03`/`R07`/`R06` 三条判据，但只核了「方向」这一根病根。这轮把剩下的 17 条发现逐条摊开核了一遍，查出**另一根同族的病根**：**判据只看得见它自己会解析的那部分数据，剩下的当成「不存在」**。

### 病根：`RST M0 M100` 是范围复位，中间那 99 个软元件不在 `uses` 里

```
RST M0 M100   →  uses["M0"]   = [{"op": "RST", "role": "复位"}]
                 uses["M100"] = [{"op": "RST", "role": "范围"}]
                 uses["M1"] .. uses["M99"]  ← 一个字都没有
```

代码注释里早就写着「后续操作数是范围终点（`RST M0 M100`），记成「范围」而不是「复位」」——**说明作者知道这是范围复位**。但 `R03`/`R04` 判「有没有复位路径」时只查 `uses[device]`，等于**只看区间的两个端点**。

后果：`R04`（`SET` 无 `RST`）全库 4 条发现、涉及 7 个软元件，**逐条核对全是误报**：

| 工程 | 被报的软元件 | 实际复位路径 |
|---|---|---|
| `三菱运料系统.gx3` | `M1` | `RST M0 M100`@第 3 条 |
| `三菱运料系统.gx3` | `Y2` | `RST Y0 Y100`@第 2 条 |
| `三菱高速脉冲-单轴.gx3` | `M1` | `RST M0 M100`、`RST M0 M3` |
| `三菱高速脉冲-双轴.gx3` | `M1` `M18` `M9` | `RST M0 M100`@第 3 条 |
| `三菱高速脉冲.gx3` | `M1` | `RST M0 M100`、`RST M0 M3` |

**一条真的都没有。** 而且 `R04` 的反证里本来就写着「可能由 `ZRST`/初始化程序/上位机复位」——**免责声明里提到的路径，判据根本没去查**。这比误报本身更糟：读者看到反证里有 `ZRST`，会以为已经排除过了。

### 改动一：`Xref.reset_ranges` + `reset_covered()`

- `add()` 里对 `RST`/`ZRST` 的双操作数形式单独留一份完整区间记录（`{"index","op","start","end","text"}`）；
- `reset_covered(device, low=None, high=None)` 回答「这个软元件落在哪些范围复位里」，`low`/`high` 限定指令下标区间供 `R03` 用；
- 三条边界写在方法 docstring 里：**族必须相同**（`RST M0 M100` 不覆盖 `D0`）、**编号按十进制比较**（X/Y 的进制取决于机型，不去猜——同一串按十进制解释总是 ≥ 按八进制解释，区间只会偏宽，偏宽只会**少报**一条，而这条判据的用途就是「别把有复位路径的说成没有」）、**只回答「有没有可能被复位」不回答「什么时候复位」**。

### 改动二：`R03` 从警告降为提示

`SET` 是**幂等**的。同一个位被三条梯级各置位一次，和一条梯级置位一次，结果完全一样——多处置位**本身不出错**。全库 3 条 `R03` 发现逐条核过：

- `三菱运料系统.gx3` 的 `Y2`：`SET@25`/`@39`/`@53` 分别在 `M1`/`M2`/`M3` 三个顺序步下——**顺序步各自置位同一动作**；
- `投币系统.gx3` / `三菱简易投币机.gx3` 的 `M0`：三条 `SET` 在同一个 `MPS` 块的三个并联分支下（`AND Y0` / `AND Y1` / `AND Y2`）——**任一件商品出货都置位**。

每一条都能被「并联置位」这一个解释完整讲通。按「一个样本 + 能被另一种解释完整讲通 = 不是证据」，不能当警告报。真正有**覆盖关系**的是 `OUT` 双线圈（`R02`，后者覆盖前者）和 `OUT`/`SET` 混用（`R05`）——那两个才危险，这里是幂等关系。

结论句也跟着改：「同一时刻两条梯级都能置位它，多半是梯级抄重或漏了互锁」是个没有依据的推断，现在改成事实 + 两种可能，反证里点名写出「这三处就是正常的并联置位」。

### 核过但没动的三条

- **`R02`**（`顺序喷泉比较.gx3` 的 `Y1`）：两条 `OUT` 在 `MPS`(第 10 条)…`MPP`(第 28 条) 的**同一个并联块**里，@27 和 @35 都会执行，后者覆盖前者——**真双线圈**，且 `segment_of` 已确认两条都在主程序（不在子程序/中断里），分区抑制逻辑没被绕过。
- **`R24`**（`模拟量输入.gx3`）：`NID_ADChange_01 = 0`（禁止）、`_02 = 1`（允许），程序 `MOV SD6020 D0` 读通道 1——参数与用法都是硬事实，「通道配反」用的是疑问句不是断言。
- **`R17`**（4 条「输出点没写注释」）：先怀疑是注释取数不全，查了 `_DC.db` 原始 `DEVICE_DATA` 的 `DevCode` 分布——`DevCode=17`（Y）**一条记录都没有**，`comment_unknown` 也是空集。注释表 2942 条里 2935 条是 GX Works3 自带的 `SM`/`SD` 系统注释，作者真的没写 Y 注释。**判得对**。

### 验收

- 回归 **595 项**（+4：`R03` 级别改断言 + 新文案、`RST M0 M100` 覆盖 `M1` 不算无复位、`M200` 在区间外照报、`RST M0 M100` 不覆盖 `Y0`），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线：**0 错误 / 6 警告 / 11 提示 → 0 错误 / 2 警告 / 11 提示**（发现 17 → 13：`R04` 4 条误报清零，`R03` 3 条从警告降提示；确认 6 → 2、推断 11 不变）。

### 没做什么

- **没有改 `R04` 的判据强度**。它现在只回答「有没有任何复位路径」，回答不了「复位得对不对」。`三菱运料系统.gx3` 的 `M1` 被 `SET@15` 置位后，唯一的复位是初始化段的 `RST M0 M100`——这在逻辑上很可能是个真缺陷（M1 应该在某步结束时复位），但**判据没有能力区分「初始化清零」和「运行中复位」**，所以不报。宁可漏。
- 数据软元件、`ST` 块、跨程序传递仍然不在范围内（`ST` 那条路上一轮已彻底封死）。

## [1.62.0] — 2026-11-28

### 方向从哪来

上一轮把「条件集」算准了，但没回头查**判据本身**准不准。这轮逐条核了库里 19 条发现，查出**两条判据在真实数据上会误报**——而且是同一类错：把「我说不清」写成「事实就是这样」。

### 病根：`xref.uses` 只记「用了」，不记方向

```
M2  uses = [{'op': 'HSCS', 'role': '引用', 'text': 'HSCS K20000 K1 M2'},
            {'op': 'LD',   'role': '触点', 'text': 'LD M2'}]
```

`HSCS K20000 K1 M2` 的第 4 操作数是**置位目标**（计数到设定值时置位 `M2`），`DSZR K19200 K7680 K1 M2` 的 `M2` 是**原点回归完成位**——在 `三菱高速脉冲-单轴.gx3` 里它带着注释「轴1回原点完成位」，完成位只能由指令写。

但 `uses` 把两者都记成「引用」。于是 `R07`（中间软元件只读未驱动）报「本程序里从不驱动」——**4 条 R07 里 3 条是这么来的，全是假结论**。

修法不是补一张「哪个操作数是目的地」的方向表——那要逐条指令的语义，猜错一次就换一批新误报。修法是**承认判不了**：以「引用」角色出现过的一律不计入，宁可漏报。

### 改动一：`R07` / `R06` 不再把「方向未判定」说成「从不驱动」

- 只在**既没有线圈写入、也没有数据操作数引用**时才报，措辞跟着改准；
- 被排除的几个**在消息末尾点名报出来**（「另有 5 个（M11 M14 M17 M2 M20）以数据操作数出现过、方向未判定，未计入」）——静默少报和误报一样糟；
- `R06`（输出点）同一条规矩：`BMOV D0 Y0 K8` 这类批量写入也不进驱动表，同样不报。

### 改动二：`R03` 只报「两次 `SET` 之间没有 `RST`」

`三菱练习2.gx3` 的 `M1` 是 `SET@8 → RST@14 → SET@47`——先复位再按新条件置位，是正常的「重新置位」写法。旧判据只数 `SET` 的次数，直接报「被 SET 了 2 次」，是假结论。

新判据看**相邻两次 `SET` 之间有没有 `RST`/`ZRST`**：有就是重新置位、不报；没有才是「同一时刻两条梯级都能置位它」，多半是抄重或漏互锁。证据精确到「哪一对 SET 之间没有 RST」。

### 改动三：`--csv` 不再吞掉退出码

顺手核到一个「假成功」：

```python
if args.csv:
    ...
    return 0        # ← --report 被静默丢掉，--fail-on 完全失效
```

后果有两个：`--csv --report` 只写 CSV、报告无声消失；`--csv --fail-on info` **永远退 0**——CI 里用 `--csv` 出交付物的工程，红了也看不出来。和 v1.57.0 修的批量假成功是同一类。

现在两个文件都写，退出码最后统一算。实测 `--csv --fail-on info` 从 0 → 1，`--csv --report` 两个都落地。

### 实测影响

| 项 | 修前 | 修后 |
|---|---|---|
| `R03` | 5 条 | 4 条（`三菱练习2` 的 `M1` 不再报） |
| `R07` | 4 条 | 3 条（`三菱运料系统` 的 `M2 M3 M4` 全是方向未判定，整条不再报） |
| 全库基线 | 0 错误 / 7 警告 / 12 提示 | **0 错误 / 6 警告 / 11 提示** |

`R07` 剩下的 3 条（`三菱高速脉冲` 三个变体）里，`M4`–`M8` 这些「点动正转/反转」既没线圈写入也没数据操作数引用，仍按「可能是 HMI 写」报提示——那类确实是外部写入，报出来有用。

### 验收

- 回归 **591 项**（+15：`SET→RST→SET` 不报、无 RST 报且证据精确到对、只数未复位的那一对、旧文案不再出现、数据操作数设备不报、纯触点设备照报、排除项点名、不断言「从不驱动」、只引用不算候选、`R06` 同两条、`--csv` 遵守 `--fail-on`、`--csv` 不吞报告、干净工程仍退 0、`--json` 与写文件并存），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线：**0 错误 / 6 警告 / 11 提示**。

### 没做什么

- **没有建「操作数方向表」**。那需要逐条指令的语义，本机没有能逐条核对的依据；建一半的表比没有表更危险——它会让人以为「没报就是没问题」。
- 数据软元件（`D`/`W`）仍然不在 `R06`/`R07` 范围内，理由同上。

## [1.61.0] — 2026-11-28

### 方向从哪来

路线图写的是「跨 POU 信号溯源与 ST/FB 混合工程」。动手前先把这两件事在真实数据里量了一遍，结果和设想不一样。

### 实测：跨 POU 的**设备**传递全库 0 例

23 个工程里 5 个是多程序（2–3 个 POU），但它们**没有一个**用共享软元件跨程序传递——数据全走 `FUNCALL` 参数（`三菱子程序调用-FUN.gx3` 的 `FUNCALL 三角函数`）和标签。按「一个样本 + 能被另一种解释讲通 = 不是证据」的规矩，**0 个样本连一个都没有**，就不能按设想宣称「跨 POU 溯源已支持」。

所以这轮改做**上游信号溯源**：它靠的是「谁写这个软元件」这类事实，单程序里就有大量真实样本，跨程序只是同一段代码多迭代一次。

### 主要改动

**`scripts/trace_signal.py`（新）**：给一个位软元件，逐级回答「谁写它、写它的那条梯级用了什么」。每条边都是真实指令（程序 id + 指令序号 + 原文），可以逐条核对。

四条硬边界，每条都有测试守着：

1. **条件集按 `MPS`/`MRD`/`MPP` 分支切**。`LD X0 | MPS | ANI X1 | OUT Y0 | MPP | ANI X2 | OUT Y1` 里 Y0 的条件是 `X0 X1`、Y1 是 `X0 X2`。整条梯级都算条件，会把别的分支的触点算到它头上——那是假的依赖关系。
2. **只认「触点」角色**。比较指令（`LD> D0 K10`）算触点，它确实读了该软元件；`引用` 角色（`MOV D0 D10` 的数据操作数）**不追**——`uses` 只记「用了」不记方向，拿它当条件就是把「可能写」说成「读」。
3. **数据软元件直接拒绝**（`D`/`W`/`R`/`ZR`/`Z`）。`MOV`/`BMOV` 的写入方向没有判据，追下去只能猜。
4. **多写入点不挑一个**。`Y0` 在 `三菱顺序喷泉比较.gx3` 里有 `RST Y0 Y100`（上电复位）和 `OUT Y0`（喷泉逻辑）两个写入点，都列出来——挑「最像」的那个等于把猜测伪装成结论。

追不下去时分四种情况说清，**不把「没追到」写成「没有」**：外部输入（`X`）/ 系统软元件（`SM`）/ **无线圈写入**（有数据指令可能写它，明写「可能漏」）/ 工程里根本没这个点（多半是编号打错）。另有三种停法：**自保持**、**成环**、**见上**（同一软元件已在别处展开）。

### 顺带补的：覆盖边界

`describe_program` 走 `MilDB` 指令表，**LDDB 里的 ST 块与 FB 体根本不在其中**。全库 **33 个 ST 块 + 3 个 FB 调用块，分布在 11 个工程**（8 个有 ST、3 个有 FB），以前一个字不提——等于默认「这工程全是梯形图」。

现在 `meta["unparsed"]` 报块数，终端与报告各出一行「覆盖边界」，报告第三节开头再加一句「这不是「确认没问题」」。

**只说「未解析」，不说「空块」**：这 33 个块的正文都是 `st=c{t=#:st=i}`（无 token），但本机**没有一份有语句的样本**，说不清「空块」与「没解出来」的区别。猜一个就是编。

### 一个被测试揪出来的约束

`MPS` 后面**不能跟 `LD`**：`split_rungs` 把 `LD` 家族当梯级起点，`MPS | LD …` 会被切成两个梯级，共用前缀就丢了。第一版合成夹具正好这么写，测试直接红。

核对全库 132 个梯级：`MPS` 后面跟的都是 `ANI`/`AND` 或比较类 `LD<=`，没有 `MPS | LD` 这种写法——所以这不是待修的 bug，是**夹具用了库里不存在的写法**。测试改成真实模式，并把这个约束写进注释。

### 验收

- 回归 **576 项**（+21：分支不串、无 `MPS` 整条前缀、`引用` 不进条件、外部输入止步、数据软元件退 2、无引用 vs 无线圈写入、多写入点全列、自保持、成环、跨程序两条、CLI 三条、ST 块计数、无 ST 不出边界行、措辞只说「未解析」、报告带声明、批量 JSON 列出含未解析块的工程、批量终端印覆盖边界），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库审查基线不变：**0 错误 / 7 警告 / 12 提示**。

### 没做什么

- **没有 ST 解析器**——没有一份有语句的样本，写出来就是猜；
- **跨程序溯源路径只有合成测试覆盖**，库内 0 例，文档里明写，别当实测结论；
- 数据软元件的溯源（`MOV` 的方向判定）需要逐条指令的操作数语义表，风险大于收益，不做。

## [1.60.0] — 2026-11-28

### 方向从哪来

前三轮修的是「读得对不对」和「答得快不快」。这一轮补的是**故障之后**的那一步：现场拿到的往往不是工程文件，而是两份 CSV——GX Works3 导出的**事件历史**，和软元件监控导出的**变化记录**。问的是「报警前哪个点先动」。这个动作以前只能人肉对表。

### 官方依据只到「能导出」，不到「列名是什么」

GX Works3 维护页原文确认事件历史 **can be exported as a CSV file**。但导出列随版本和勾选项变化，**本机没有任何一份真实导出样本**。

所以这轮的**关键设计决定是「不猜」**：`diag_timeline.py` 不内置三菱的列名，列**必须由调用方显式给出**（表头名或 1 起的列号），缺省值只是 `1/2/3` 的位置兜底。按印象写死列名，等于拿猜的东西当契约——等真样本一到，第一个报错的是用户。

### 三件事，每件都能逐条举证

1. **排序**：事件与变化按时间合并成一条时间线；
2. **先后**：每条事件取 ±`--window` 内的变化，分「先行」（可能是原因）与「后续」（可能是结果）；
3. **落到程序**（`--project`）：复用离线容器的交叉引用，指出先行软元件在哪个程序第几条指令被写、有没有第二个程序也在写、或者**本工程里根本没有驱动指令**——最后这条通常意味着外部写入（HMI / 通信 / 上位机），那比「找不到」有用得多。

### 三条硬边界（这轮的主要工作量在这里）

- **只讲先后，不讲因果**。数据里没有扫描周期与通信轮询的时基，「先行 100 ms」不等于「导致」。输出末尾固定印这一句，不因为看起来很像就省掉。
- **多因不挑一个**。窗口内有多个软元件变化，如实报「无法定位单一原因」并全部列出。挑一个最像的，是把猜测伪装成结论。
- **初值不是变化**。宽表里每个软元件的第一条样本是**日志开始时的状态**，不是「先变了」。首轮试跑就栽在这：所有事件都显示「在事件前 100 ms 变化」，其实那只是第一条记录。现在标 `initial`，状态给「只有初值…没有变化——无法判断」。

### 验收

- 回归 **555 项**（+11：长表/宽表解析、列名与列号两种定位、缺列退 2、时钟写法与纯数字时间、`initial` 不被当先行、唯一先行/多个先行/只有初值/无先行四种状态、`--project` 落到程序、`--json` 结构），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库审查基线不变：**0 错误 / 7 警告 / 12 提示**。

### 没做什么

- **不解析三菱的导出格式**（见上），也不做「一键导入 GX Works3 维护页导出」——没有样本就没有解析器；
- **不从扫描周期推时序**、**不判断报警是否真实**、**不做波形图**。这些要么缺时基、要么属于另一类工具。

## [1.59.0] — 2026-11-28

### 方向从哪来

上轮结案性能后定的下一步：**机型 / 固件 / 模块兼容矩阵**。这类问题（「FX5S 有没有内置模拟量」「FX5UJ 几轴」）最容易凭印象答，而答错的代价是程序下载不进去、参数根本无效。

### 只收官方能引的，缺省写成「未列出」

三菱官方 iQ-F CPU 产品页把四个型号分段列了规格，iQ-R CPU 页有程序容量与端口表，FAQ 39333 直接回答 FX5S 的数据记录。矩阵就建在这些上面，共 **9 个型号 / 11 个项目 / 5 条来源**。

顺带确认了几条容易说错的：

- **FX5S 没有内置 SD 槽**——FAQ 39333 说数据记录要 `FX5-SDCD` + SD 卡，不是「插张卡就行」；
- **FX5UJ 只有 3 轴 200 kHz，FX5S 是 4 轴 100 kHz**——都不是 FX5U 的 4 轴 200 kHz；
- **FX5UJ / FX5S 没有内置 RS-485**（FX5U / FX5UC 有）；
- **FX5UC 的产品页没有模拟量段**。这一格写成「未列出」并注明原因，**不写成「没有」**——产品页没列 ≠ 硬件没有，那是两个结论。

### 设计：一份数据，文档是渲染产物

- `references/model-matrix.json` 是**唯一权威副本**，每条事实带 `source`；
- `references/model-matrix.md` 由 `python scripts/model_matrix.py --render` 生成，**门禁逐字比对**，手改必红；
- 空值必须写 `note` 说明「为什么空」，否则校验不过；
- 型号按**最长前缀**解析：`FX5UC-32MT/D` → `FX5UC`，不会被认成 `FX5U`（差一个字母就是另一种机型）。

### 没做什么（说清楚，别当成已覆盖）

- **指令级差异、固件版本要求、扩展模块数量上限**不在矩阵里——产品页给不了，得查对应手册；
- **X/Y 地址进制没进矩阵**：这轮只在官方网页找到产品规格，没找到能直接引的进制说明；手册编号能指（SH-082452 / SH-081264），但正文没逐字核对。**按「一个样本 + 能被另一种解释讲通 = 不是证据」的规矩，不拿「大家都知道」当出处。** `SKILL.md` 里那条规则维持原状，矩阵不替它背书。

### 验收

- 回归 **544 项**（+9：数据自洽、文档同步、最长前缀、未知型号退 2、缺省不写成「没有」、来源缺失、空值缺原因、按项目横查、来源清单完整），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库审查基线不变：**0 错误 / 7 警告 / 12 提示**。

## [1.58.0] — 2026-11-28

### 方向从哪来

上轮留了个悬案：内存 SQLite 原型能让全库快 **18.6%**，但没覆盖标签库、峰值内存和旧版 Python 回退，所以没落地。这轮先把账算清楚——**不猜瓶颈，先剖析**。

### 剖析：最大的开销不在 SQLite

`cProfile` 跑全库 23 工程（含剖析开销 2.94 s）：

| 位置 | 累计耗时 | 说明 |
|---|---|---|
| `analog_config` → `param_db.item_kinds` | **1.00 s** | 两次全表扫描，每次 2000+ 行 |
| `param_db.node_names` | 0.30 s | 69 次调用，每次重读 `NodeIDTbl` |
| `series_of_cpuid` | 0.21 s | **25.1 万次**调用 |
| `sqlite3.Connection.execute` 全部 | 0.23 s | 真正的 SQL 执行 |

根因很朴素：一次审查要问三遍同一个库——模拟量通道、定位轴、中断输入各问一次；23 个工程就是 **69 遍全表扫描**，而库在这期间根本没变。SQLite 本身只占 8%，换内存库当然只能省一点。

### 落地：按指纹缓存，不换数据路径

`param_db.py` 三处：

1. `node_names()` 与 `item_kinds(series=)` 按 **（库路径, `mtime_ns`, `size`, 系列）** 走 `lru_cache(maxsize=8)`；
2. `series_of_cpuid()` 加按值缓存（纯函数，CPUID 只有几十个取值）；
3. 返回的顶层字典每次是**副本**，调用方可以随意增删自己的键；值对象共享、只读。

**指纹是必须的**：GX Works3 升级或改参数会重写这个库，只按路径缓存会让同一进程一直用旧表。`maxsize=8` 让历史指纹自然淘汰，长期运行的宿主进程也不会越攒越多。

### 实测：P50 −33.4%，峰值内存不变

交替执行 8 轮（首轮预热丢弃，抵消系统漂移）：

| 场景 | 改前 P50 / P95 | 改后 P50 / P95 |
|---|---|---|
| 全库 23 工程 | 2152 / 2213 ms | **1434 / 1456 ms**（−33.4%） |
| 单工程 | 268 / 294 ms | 256 / 269 ms（−4.6%） |

单工程只省 4.6%，因为收益来自「同一个库被反复问」——单个工程只有 3 次，省下 2 次。

峰值内存 `tracemalloc` 两次都是 **4.5 MB**（不变），跑完常驻 +1.1 MB（缓存本身）。

### 等价性：逐字节一致，不是「差不多」

- `--all --json`：改前改后 **125,446 字节完全相同**；
- 23 个工程逐个 `--project --json`（含 `meta`、参数组、逐项值）：**23/23 一致**；
- 原件指纹未变（审查全程只读）。

### 结论：内存 SQLite 不做了

33% 来自三处缓存，**零新数据路径**；内存 SQLite 那 18.6% 还要额外管标签库、峰值内存和旧版回退。同一个收益量级，维护成本差一个数量级——不做。这条记进 `references/evidence-ledger.md` 五十八，免得下轮又有人把它当「已知优化」重提。

### 验收

- 回归 **535 项**（+4：缓存命中、指纹失效重读、返回值副本、按系列分缓存），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 7 警告 / 12 提示**。

## [1.57.0] — 2026-11-28

### 方向从哪来

上轮调研留下两个「已复现但没修」的问题，都属于同一类错误：**把「没看到」说成「没有」**。报告看起来是干净的，所以没人会去查。

### 问题一：`--program` 裁剪了工程级证据

`review_project()` 先按 `--program` 过滤程序、再算 `project_ei`。`EI` 是 CPU 的**全局**中断允许状态，写在哪个 POU 里都算，于是：

- 全工程审查（不传 `--program`）→ 看到主程序的 `EI`，不报 `R26`；
- 只看中断程序（`--program <isr>`）→ 只扫到中断程序，判定「没有 `EI`」，**误报 `R26`**。

合成夹具（主程序 `EI` + 中断程序 `IRET`）两种调用方式结果不一致，这是判据本身的 bug，不是显示问题。

**修法**：`--program` 只筛**输出**，不裁证据。先解析要审查的程序，再逐个补其余程序找 `EI`，找到即停。同时把结论改成三态——有程序读不出来或有对齐失败时，`project_ei_known=False`，报告写「未能确认」，**不报 `R26`**。没有证据就不下结论，比多报一条更有用。

### 问题二：批量审查假成功

`--all` 的循环里，`ContainerError` 只打一行 stderr 就 `continue`。模拟「唯一一个工程读失败」，`--all --json` 输出 `[]`，**退出码仍是 0**——自动化调用方会把「一个都没读到」当成「一个问题都没有」。

**修法**：逐工程记录**完成 / 跳过 / 未完成**三种结果，并把 `before/after` 指纹搬进批量与 `--diff`（原来只有单工程有）。规则：

- 读失败、指纹对不上、审查期间文件被改 → 计入 `failures`，**退出码 3**；
- `--program` 指定的程序在某个工程里不存在 → 计入 `skipped`，不算失败（扫全库时本来就会遇到）；
- 目录里一个 `.gx3` 都没有 → 退出码 2（「什么都没查」不是「零问题」）；
- `--all --json` 输出 `{"root", "projects", "failures", "skipped", "totals"}`。

顺带修掉单工程分支的一个真 bug：`return 4` 写在 `finally` 里，会**吞掉** `try` 里的异常并覆盖 `return 3`。改成正常顺序判断。

### 门禁自己也是红的

跑全量回归时发现 **3 项既有失败**，与本次改动无关，是门禁与实现脱节：`gxw3_open_probe32.py` 后来加了 `--writable` 和第 7 层的 `DeviceReadOpen/Run/Close`（只读），但三条断言还按旧文本/旧白名单写。

处理方式不是放宽约束，而是把断言改成**按意图**校验：默认仍必须 `pbIsReadOnly=1`（三个开关都 `store_true`/默认 `None`）、写族槽（`DeviceWrite*`、`Download`）一个都不许出现、只读设备槽只许出现在 `read_devices_run()` 且只被 `run_sim()` 调一次。红着的门禁等于没有门禁。

### 通信口径纠正

官方 iQ-F 以太网规格表写的是 **`SLMP server (3E/1E frame)`**（FX5U/UC/UJ/S 同表），入口原来只写「FX5U 走 3E」，把 1E 漏了。另外 FX5 的 `Port No.` 设置项**默认是空白**（范围 1–5548、5570–65534，5549–5569 为系统占用），所以「FX5U 默认 5000、iQ-R 默认 2000」不成立——那是常见示例，不是默认值。`SKILL.md`、`communication.md`、`learning-path.md`、`pitfalls.md` 四处同步改成「端口由工程参数逐连接指定，没有跨机型默认值」。

### 性能：这轮不动热路径

同机 7 次中位：单工程 **268.7 ms**、单工程带 `--program` **260.6 ms**、全库 23 工程 **2037.1 ms**（1.56.0 为 260 ms / 1990 ms，同量级）。上一轮测出的内存 SQLite 原型（全库 −18.6%）**没有落地**：它没覆盖标签库、峰值内存和旧版 Python 回退，收益也不足以抵消新增一条数据路径的维护成本。先把「读没读到」说清楚，再谈快不快。

### 验收

- 回归 **531 项**（+11：证据范围 6 项、批量 5 项），全绿；
- golden **17 项**、发布自检 **10 项**，全绿；
- 全库基线不变：**0 错误 / 7 警告 / 12 提示**，退出码 0。

## [1.56.0] — 2026-11-27

### 方向从哪来

上轮留下的候选是「把 `I` 前缀的编号体系从手册坐实」。查了，结论是**手册里没有**：

> 「FX5U 的文档里没有写，在 iQ-R 的文档有写！」——工控人家园

社区里还有人用 `I0` 配了 X0 中断、`EI` 也加了、`SD1400` 状态 `#FF`，中断程序就是不执行。**FX5U 的中断指针编号在官方手册里缺失**，从 iQ-R 手册照抄是陷阱。这条坐实不了，反而印证了 1.55.0「不拿指针号对账」是对的——已记进 `pitfalls.md` 131。

于是换个方向：回头核对「7 个证据要件」到底做到几个。

### 发现：第 6 个要件只在文档里存在

`SKILL.md` 从 1.51.0 起就写着「每条发现带齐 7 个证据要件：级别、证据、失败场景、置信度、最小改动、**验证方法**、反证」。

去代码里找「验证方法」被赋值的行，**只有一处**：

```python
out.append("> **验证方法**：全部是静态判据，不编译、不连机；要证实得靠仿真逐扫描"
           "推演或真机试验，编译结论只信 GX Works3。")
```

一句**全局**话，挂在报告第三节末尾。**没有任何一条发现带自己的验证方法。** 置信度（1.51.0）、反证（1.51.0）、最小改动（1.52.0）都真做了，第 6 个要件只在文档里存在，十个版本没人发现——因为这句话读起来完全合理。

这类问题比缺功能更糟：读文档的人会以为自己拿到了这个东西，于是没人去补。1.54.0 刚栽过同类（文档写「`FIXES` 24 个码」、源码 25 个）。

**判据**：凡是文档里写「每条都带 X」，就去代码里找 X 在哪一行被赋值。找不到就是过度声称。

### 落地：`VERIFIES` 与 `FIXES` 同码集

`finding()` 自动带 `verify`，与 `fix` 一样按码查表（**不写具体码数**，写一次过期一次）。三条规矩，与 `FIXES` 平行：

1. **落到动作**——说清在 GX Works3 的哪个界面看、监控哪个软元件、仿真里怎么推。不写「建议进一步验证」，有测试扫动作动词。
2. **能证伪**——要能推翻这条结论，否则只是走过场：`R06`/`R07` 是「从 HMI 写一次，会变说明是外部写入、本条不成立」，`R04` 是「找得到 `RST` 就不成立」，`R17` 是「项目本来不要求注释就不成立」。
3. **每条独立可读**——**不许写「同上」**。

### 测试抓出来的两个真问题

**① `R04` 没写「什么情况下不成立」**——原文「一条都没有就是本条」，读者得自己反推。改成「找得到就不成立（可能是别的程序或 `ZRST` 复位的），一条都没有才是本条」。

**② `R07` 用了「同上」**——在报告里挨着 `R06` 还能读，但 **CSV 一行就是一条**，导出后「同上」指向的上一行早就不在了。改成自足表述。

两段文字读起来都通顺，是断言「能证伪」那条测试逼出来的。`pitfalls.md` 记了 130：**凡是会单独成行的字段，都不许依赖上下文**。

### 实测

报告「逐条证据」每条现在是：证据 → **改法** → **验证方法**（`R01` 这种没有证据行的也会出现）。CSV `_审查发现.csv` 8 列 → **9 列**。

全库基线不变 **0 错误 / 7 警告 / 12 提示**。回归 512 → **520 项**（8 项：码集相等 1 + 落到动作 1 + 不与改法重复 1 + 推断类能证伪 1 + `finding` 带字段 1 + 报告渲染 2 + CSV 列 1）。golden 17 项 OK，十项自检 PASS。

### 至此 7 个要件真的齐了

| 要件 | 什么时候做的 | 落点 |
| --- | --- | --- |
| 级别 | 1.0 起 | `level`，P1–P3（P0 安全评审明确不做） |
| 证据 | 1.0 起 | `evidence`，逐条给指令位置与原文 |
| 失败场景 | 1.0 起 | 写进 `message`（「指令会执行，脉冲却不会从任何端子输出」） |
| 置信度 | 1.51.0 | `confidence` 三档，推断必须配反证 |
| 最小改动 | 1.52.0 | `FIXES` 按码查表 |
| 反证 | 1.51.0 | `counter` |
| **验证方法** | **1.56.0** | **`VERIFIES` 按码查表** |

## [1.55.0] — 2026-11-27

### 方向从哪来

1.53.0 留了一句「`NID_HSIO_ICheck_Interrupt_*` 那批 16 项仍无证据，不碰」。这轮想解它，先去 `ParameterDB.db` 把节点名列全——**发现前提就错了**。

### 更正：3 个节点 × 16 元素，不是 16 个节点

```
0x396d NID_HSIO_ICheck_Interrupt_Rise
0x396e NID_HSIO_ICheck_Interrupt_Fall
0x396f NID_HSIO_ICheck_Interrupt_Both
```

只有 3 个节点（上升沿 / 下降沿 / 两沿），所谓「16 项」是每个节点的**元素数**。全库 23 个工程逐个 dump，取值只有两种：`32`（`0x20` 空格，未勾）和 `9675`（`0x25CB` `○`，已勾）——**与 `NID_HSIO_OCheck_*` 同构的勾选表**。

`模拟量输入.gx3` 是最清楚的样本，它刻意把三种触发方式各勾一个点做演示：

```
Rise {0: ○}  → 第 0 项（X0）上升沿
Fall {1: ○}  → 第 1 项（X1）下降沿
Both {2: ○}  → 第 2 项（X2）两沿
```

元素序是十进制位置、X 编号是八进制，所以**第 8 项是 `X10` 不是 `X8`**。

### 差点写错的检查：`I2` 不是 X2

下一步很自然：程序里有中断指针 `I2`，参数里 `Rise{2}` 也勾了 → 「`I2` ↔ `X2`」，再写一条「中断指针对应的输入点没配中断」，和 `R24`/`R25` 凑成参数 × 程序三件套。

**查了这个工程再决定：**

```
三菱运料系统.gx3：EI ×1  IRET ×1  指针 I2
                  HSCS ×6  HSCR ×6  DHCMOV ×2
                  中断体：RST Y3 / DHCMOV K0 SD4500 K0 / RST M0 / IRET
```

中断体第一行就是 `DHCMOV K0 SD4500`，而 `HSCS` 有 6 条——**这个 `I2` 更可能是高速计数器中断，跟 X2 一点关系没有**。巧合在于「第 2 项也正好勾了」，仅此而已。

判据：**一个样本 + 能被另一种解释完整讲通 = 不是证据**。按这个映射报警，会把正确工程报成错的。

### 落地：只判纯文本的那一半

**`R26`**：程序里有中断程序（`FEND` 之后、以 `IRET` 结尾的分区），但**整个工程**没有 `EI` → 中断永不执行。

依据是手册（多来源一致）：「PLC 通电运行后默认处于中断禁止状态，需要 `EI` 才响应」。`三菱运料系统.gx3` 同时有 1 条 `EI` 和 1 条 `IRET`，与判据一致。

`EI` 是 **CPU 全局状态**，写在哪个程序里都算，所以 `review_project` 先扫一遍全部程序算出 `project_ei` 再逐程序审查——只看当前程序会误判。**这是本项目第一条工程级判据**，其余 25 条都是程序级。

**参数侧只呈现不判断**：报告新增「六、中断配置」，并列「参数里勾了哪些中断输入」「程序里有哪些中断程序」「全工程有没有 `EI`」，节末写明「指针 ↔ 输入点映射未核实，本节不做配对判断」。没有中断数据也没有中断程序时整节不出现。

### 实测

全库 **0 命中**（唯一带中断程序的工程有 `EI`），基线不变 **0 错误 / 7 警告 / 12 提示**。回归 500 → **512 项**（12 项：勾选表读取 1 + 八进制编号 1 + 原始码元 1 + 型号闸 1 + 无数据闸 1 + `R26` 正/反/无中断 3 + 指针映射不假设 1 + 报告渲染 2 + `FIXES` 覆盖 1）。golden 17 项 OK，十项自检 PASS。

### 顺手把「会过期的数字」清掉

`references/gx3-and-tools.md` 里「`FIXES` 24 码全覆盖」这类**具体数字**改成「每个检查码都必须有一条、有集合相等的测试守着，所以这里不写具体数字」——1.54.0 刚因为同一句话栽过一次（文档写 24、源码 25）。数字写一次就过期一次，能指向检查就别写值。

## [1.54.0] — 2026-11-27

### 方向从哪来

1.49.0 把 `SKILL.md` 从 31,788 压到 21,271，之后四轮加检查项又涨到 **23,051**（+1,780）。用户明确说过「精炼一下内容，有点大了」，方向不对就该回头，而不是继续往上堆。

这轮**只做精简，不加任何新检查**——加内容会立刻抵消掉精简的效果，两件事不能同版本做。

### 先量，再删

不凭感觉删。按章节量了一遍，问题一眼能看出来：

```
frontmatter+head           1,742
开工第一步：任务路由            283
使用原则（优先级最高）          785
最要命的规则                5,803
核心学习法                    354
边界                         237
路径占位符说明                 182
深入内容路由表               1,933
本地工具                   10,880   ← 47%，主目标
验收清单                      852
```

最长行 `L51` 单行 1,650 字符，`L64` 1,177，`L128` 1,140。**单行上千字符的 bullet 不是"信息密度高"，是没有分层**——把三件事写进一个自然段，读者只能整段读，没法只取需要的。

### 三处删的是重复，不是信息

**① 第 3 条与第 16 条讲同一件事。** 两条都在讲官方 Open Interface：方法数 302/321、`GetOpenIFVersion`=35、`byte[32] lpbCallID` 怎么打通——同一批事实写了两遍。拆成：第 3 条只答「**有没有**官方通道、装了哪些第三方 MCP」（判断性内容），第 16 条只答「官方通道**验证到第几层**、边界在哪」（证据性内容）。

**② `scripts/README.md`（23,671 字符）与 `references/gx3-and-tools.md`（21,981 字符）已经完整覆盖了「本地工具」一节的参数、退出码、逐项取数口径与实测证据。** SKILL.md 里那份是第二份副本。主文件只留三样会影响回答的东西——**能做什么 / 不能做什么 / 判据是什么**，其余指向 README。

**③ 逐版本沿革移出主文件。** `（1.30.0）`「1.31.0 又实测到」这类标记属于 CHANGELOG 的职责，留在主文件里只是让行变长。

### 顺带修掉一处真错

精简时逐条核对，发现 `SKILL.md` 写「`FIXES` 按检查码查表，**24 个码**全覆盖」——源码实际是 **25** 个（`R01`–`R25`）。1.53.0 加 `R25` 时只改了 `FIXES` 和测试，没回头改这句话。`scripts/README.md` 里写的是对的（25 个码 / 31 个调用点），**两份文档对不上，说明这句话没有任何检查守着**。

### 效果

```
                1.53.0    1.54.0      变化
总字符          23,051    16,452    -6,599  (-28.6%)
总行数             173       162        -11
最要命的规则     5,803     4,087    -1,716
本地工具        10,880     5,995    -4,885
```

比 1.49.0 精简后的 21,271 还低 **4,819**，也低于「不超过 21,000」的预定目标。

**没有丢判据。** 复核清单：25 个 `R` 码全部仍在、`R24`/`R25` 的四道闸与 `PLSY … Y0` 不判的理由仍在、FX5U 模拟量映射 `SD6020`/`SD6060`/`SD6180` 仍在、`702 条指令`/`28 一致`/`306 个软元件 139 注释`/`7 确认 12 推断`/`175/175 梯级`/`19 一致`/`214.3 秒` 这些结论数字全在、16 条铁律与 11 项验收的编号连续。

### 为什么是 minor 而不是 patch

发布包内容变了（`SKILL.md` 结构重排 + 一处事实修正），下游若按章节定位会受影响；但工具行为、检查项、回归项数都没变——`500` 项回归、`17` 项 golden、全库基线 `0 错误 / 7 警告 / 12 提示` 全部保持。

## [1.53.0] — 2026-11-27

### 方向从哪来

1.52.0 之后想接着做定位轴检查，先去看真实工程的轴号——结果看到的是这个：

```
DSZR K19200 K7680 E1.401298e-45 M2
PLSY K7680 E5.739719e-40 E1.401298e-45
DRVI K-1536 K12800 E1.401298e-45 M11
```

轴号没了，变成 `E1.401298e-45` 这种数。**先把渲染修好，再谈新检查。**

### 根因：`vt` 是槽位声明，不是这个操作数的类型

`decode_constant()` 原来的判据是「`vt == 'Aea'` 就是实数」。抓原始参数一看：

```
token=K_1    vt=Aea  v=1         -> E1.401298e-45
token=K_2    vt=Aea  v=64000     -> E5.739719e-40
token=E_2n   vt=Aea  v=40490FDC  -> E3.141593     ← 真实数，同一个 vt
```

`PLSY K7680 K64000 K1` 的三个操作数**全部带 `vt=Aea`**——`vt` 描述的是这个指令槽位「允许实数」，不是这个操作数「是实数」。真正的类型在**平铺流的 token** 里：`E_2n` 是实数、`K_*` 是整数、`H_*` 是十六进制。

旧代码写的是 `if vt == "Aea" or token.startswith("E_")`——`vt` 在前，于是 `K_1` 也被当实数。改成 token 优先，`vt` 只作兜底。

### 兜底那道闸：次正规数不可能是人写的

没有可用 token 时仍要靠 `vt`。加一条自明的判据：**float32 的次正规数**（`0 < |x| < 1.17549435e-38`，最近的也是 `1.4e-45`）不可能是工程师写的实数常量——它一定是整数位模式被当浮点读了。落到这一段就按整数重解。

`E0` 不受影响：真实数零的 token 是 `E_2n`，走的是 token 分支。

### 效果

```
修复前  DSZR K19200 K7680 E1.401298e-45 M2
修复后  DSZR K19200 K7680 K1 M2        ; 轴1回原点完成位
        DRVI K-1536 K12800 K1 M11
        PLSY K7680 K0 K1
```

全库 **61 个整数常量**曾被渲染成实数，修复后**次正规数残留 0 处**；真实实数（`E3.141593`、`E180`、`E4`、`E2.5`）全部不受影响。梯形图网格通道（`--source ld`）给出的 `DDSZR … K1 M2` 与修复后的 MIL 通道一致，这是交叉验证，不是自说自话。

### 顺手把一个悬了几轮的问题解了一半：数组元素是什么

轴号能读了，就能拿它和参数对账。三个脉冲工程的程序轴号与参数「输出确认」表：

| 工程 | 程序用轴号 | `PulseOutputMode` | 输出确认表勾选 |
| --- | --- | --- | --- |
| 三菱高速脉冲-双轴 | `K2` `K3` | `0 1 1 0` | C2→`Y1`（方向 `Y5`）、C3→`Y2`（`Y6`） |
| 三菱高速脉冲-单轴 | `K1` | `1 0 0 0` | C1→`Y0`（`Y4`） |
| 三菱高速脉冲 | `K1` | `1 0 0 0` | C1→`Y0`（`Y4`） |
| 高速计数器 | 无 | `0 0 0 0` | 全空 |

**四工程零例外**。由此坐实两条：

1. `NID_HSIO_Pos_*` 的 **4 项 = 轴1…轴4**（元素序 = 轴号 − 1）。
2. `NID_HSIO_OCheck_C{n}PulseOutput*` 的 **16 项 = Y0…Y17**，`C1–C4` 就是轴1–轴4，脉冲点 `Y(轴−1)`、方向点 `Y(轴+3)`。

这是「数组元素语义」这个悬了几轮的问题里**第一个有交叉证据的答案**。**但只解了这一族**：`NID_HSIO_ICheck_Interrupt_Rise` 那批 16 项到底对应什么，仍然没有证据，不碰。

### 新检查：`R25` 用了某轴，但参数里那根轴没分配脉冲输出点

`R24` 查模拟量通道，这条查定位轴，同一类「参数 × 程序对账」。

判据是**输出确认表全空**——参数里 `NID_HSIO_OCheck_C{n}PulseOutputPulse`（以及 `Cw`/`Ccw`，视输出模式）一张 16 项勾选表，勾上的元素就是分配到的 Y 点。表全空 = 这根轴没有任何端子会出脉冲，`DRVI` 执行了也看不到动作。

四道闸：

1. 型号必须 `FX5U*`（轴数与 `Y` 分配随型号变）。
2. 参数里**有**该轴的输出确认表（没有就不判，不是「没配」而是「没这数据」）。
3. 轴号只认 `K1..K4`。**`PLSY … Y0` 那种兼容写法不判**——旧写法不依赖输出确认表，拿它比会误报。
4. 轴号所在的操作数位置必须确定：只收 `DSZR`/`DRVI`/`DRVA`/`PLSY`（第 3 个）与 `PLSR`（第 4 个）。**`DRVT`（表格运行）轴号在别处、`PWM` 不是定位**，一律不判。

全库跑下来 **0 条命中**——三个脉冲工程用的轴都分配了输出点。这条检查在本机没有抓到东西，价值在换工程时；判定逻辑由 8 项测试守着。

顺带记一个差点踩的坑：`PLSY` 的第三操作数写成 `K1` 一度被当成「输出点写成常量」的缺陷，查了手册才知道 FX5U 支持**轴号写法**（`K1`）与**兼容写法**（`Y0`），两者等效。差点把一个正确写法报成错误。

### 实测

全库 23 工程基线不变：**0 错误 / 7 警告 / 12 提示**（这轮只修渲染、加一条不命中的检查）。回归 485 → **500 项**（15 项：操作数类型判定 5 + `axis_config` 2 + `_axis_number` 1 + `R25` 判定 5 + 轴号位置表 1 + 接线 1）。golden 17 项全 OK。

### 为什么是 1.53.0

`decode_constant()` 的判据变了（会改变已输出文本）、`review()`/`build_xref()` 多一个 `axes` 参数、检查项 24 → 25。既修 bug 又加能力，次要版本。

## [1.52.0] — 2026-11-27

### 方向从哪来

1.51.0 拿工程评审清单量了自己：7 类检查项覆盖 6 类，7 个证据要件补到 6.5 个。**剩下半个是「最小改动」**——只有 `R08`/`R16` 这类会指出改法方向，`R06` 之类只报事实。

原文那句「只写『这里不规范』的报告没人能修」是这轮要解决的。改法写不出来，报告就只是清单，不是交付物。

### 落地：24 个码，每个一条改法

用**查表**而不是在每个调用点各传一份：

```python
FIXES = {
    "R01": "在主程序末尾补 `END`——`FEND` 只是分区标记，不是程序结束",
    "R02": "各分支用 `OR`/中间位汇总后只留一个 `OUT`；确需保持语义就改 `SET`+`RST`",
    ...
    "R24": "二选一：把该通道「转换允许」改成允许，或把程序改成读已启用的通道"
           "——先确认现场接的是哪一路",
}
```

`finding()` 按检查码自动取，31 个调用点不用各写一遍。**理由很实际**：31 个调用点共用 24 个码，逐点写必然有漏；查表 + 一条「`set(FIXES)` 必须等于 24 个码」的测试，才能保证以后加第 25 项检查时不会忘了配改法。

几条能看出写法要求：

```
R04  补一条 `RST`（放在停机/复位路径），或在初始化里用 `ZRST` 按区段复位
R06  先确认是否由上位机/通信写入；若不是，补驱动梯级，或改用 `M` 这类中间位
R08  补 `P<n>` 子程序段并以 `SRET` 结尾；标号不能与 `CJ` 共用，要另起号
R13  每多一层分支加一个 `MPS`，中间用 `MRD` 回读，分支读完用 `MPP` 弹栈
R22  第 k 层用 `N<k>`：嵌套时级号递增，`MCR` 用当前栈顶的级号
R24  二选一：把该通道「转换允许」改成允许，或把程序改成读已启用的通道——先确认现场接的是哪一路
```

三条规矩：

1. **落到指令**，不写「建议优化」。`R01` 说补 `END`、`R13` 说 `MPS`/`MRD`/`MPP` 怎么配，不说「检查栈指令使用」。
2. **改法依赖工艺时给互斥选项 + 先确认什么**，不替用户选。`R24` 是「改参数」还是「改程序」取决于现场接的是哪一路，工具不知道，所以给两条路并说明先确认哪件事。
3. **反证与改法不重复**。加完之后发现 `R04`/`R07` 的反证尾巴和改法说的是同一件事，删掉反证里的行动建议——反证回答「为什么可能不成立」，改法回答「动什么」。

### 输出变化

报告第三节「逐条证据」每条加一行「**改法**：…」。顺带修了一个小洞：以前**没有证据行的发现会被跳过**（`R01` 就一条都没有），现在有了改法，这类发现也会出现在逐条证据里，不再缺一条。

CSV `_审查发现.csv` 从 7 列变 8 列，多「改法」。

终端**不加**改法：一条发现已经有消息 + 证据 + 反证三行，再加改法会把交互输出挤成报告。终端负责「快速扫」，改法在报告和 CSV 里看——这个分工写进了 `scripts/README.md`。

### 实测

全库 19 条发现**全部带改法**（19/19），其中实际出现的检查码 6 个（`R02`/`R03`/`R04`/`R07`/`R17`/`R24`），另外 18 个码的改法在本机工程里没有触发，但由测试守着不许缺。

全库基线不变：**0 错误 / 7 警告 / 12 提示**（这轮只加字段，不动判据）。回归 478 → **485 项**（7 项：24 码全覆盖 1 + 查表 1 + 改法不许是废话 1 + 两类置信度都有改法 1 + 报告渲染 2 + CSV 列 1）。

### 为什么是 1.52.0

`finding()` 多一个字段，报告多一行，CSV 多一列——既有调用方全部兼容，判据一条没改。新增能力，次要版本。

## [1.51.0] — 2026-11-27

### 方向从哪来

1.50.0 之后检查项到 24 条，继续加第 25 条边际收益在下降。于是先去找「别人怎么评审 PLC 程序」，拿一份可对照的清单来量自己。

找到一篇 2026-11 的《PLC 程序评审清单：7 类检查项、7 个证据要件与 P0–P3 分级》。它的核心不是检查项本身，而是那句：**编译器只查语法和一致性，不查「没箱子的时候这条带子该不该动」**。以及一个更刺的判断——**把「看起来像问题」当成「已确认的缺陷」，是这类审查里最常见的失败方式**，它会让报告失去可信度，也会把真正的 P1 埋在噪声里。

### 对照结果：类别够，证据不全

拿它的 7 类检查项对我们 24 条逐条对：

| 类别 | 覆盖 |
| --- | --- |
| 1 结构与调用 | `R08`–`R12` ✓ |
| 2 状态与保持 | `R03`/`R04`/`R05` ✓ |
| 3 时序与扫描 | `R02` 双线圈 ✓（边沿存储位复用 ✗，要看 `PLS`/`LDP` 的存储位语义，未做） |
| 4 互锁与安全 | `R21`–`R23` 主控 ✓（急停/安全回路 ✗，**明确不做**——程序审查不能替代安全评审） |
| 5 数据与地址 | `R16` 超物理点数、`R24` 参数 × 程序 ✓（类型越界 ✗，容器里没有变量类型信息） |
| 6 可维护性 | `R17` 输出点没注释 ✓ |
| 7 可测试性 | ✗ 不做（PLC 语境下没有「可注入测试点」，仿真验证是另一条路） |

**7 类里覆盖 6 类**，缺的那两类各有明确理由，不是漏了。

但按它的 **7 个证据要件** 量，差距就出来了：证据 ✓、失败场景 ✓、严重级别 ✓、置信度 **✗**、最小改动 部分、验证方法 **✗**、反证 **✗**。

只有 5 个。缺的两个恰好是它特别强调的——**反证是最容易被跳过、也最容易出错的一环**。

### 落地：每条发现带「置信度」和「反证」

`finding()` 加两个字段：

- `confidence`：**确认** / **推断** / **无法确认**，默认「确认」。
- `counter`：反证——有没有别的写入、别的程序、工艺要求让这个结论反转。

一条硬约束：**标「推断」就必须写反证**，没有反证就不许标推断（那等于说「我猜的」）。这条写成了测试，遍历五类容易误判的检查，任何一条标了推断却没写反证就失败。

哪几项标「推断」——判据是「结论可能被**程序之外**的东西反转」：

| 检查 | 反证（什么情况下结论不成立） |
| --- | --- |
| `R04` SET 无 RST | 该位可能本来就该保持到断电，或由 `ZRST`/初始化程序/上位机复位 |
| `R06` 输出只读未驱动 | 该输出可能由上位机/通信/其他站直接写入，或本就是外部给定的状态点 |
| `R07` 中间软元件只读未驱动 | M/L/B 由 HMI、上位机或别的程序写入是完全正常的写法 |
| `R16` 超物理点数 | 该点可能靠扩展模块/远程 IO 驱动，也可能只是预留未接线 |
| `R17` 输出点没注释 | 项目本来就不要求输出点注释 |

`R02` 双线圈、`R08` 缺标号这些是程序文本里的事实，不标推断。

### 全库实测：63% 的发现依赖程序之外的信息

```
级别   错误 0 ｜ 警告 7 ｜ 提示 12
置信度 确认 7 ｜ 推断 12
  R02 确认 1      R03 确认 5      R24 确认 1
  R04 推断 4      R07 推断 4      R17 推断 4
```

**19 条发现里只有 7 条是「程序里确定的事实」，另外 12 条（63%）依赖程序之外的信息。** 这个比例本身就是结论：把这些一律当「缺陷」报出去，报告的可信度就没了。现在读报告的人一眼能分清哪些能直接改、哪些得先问现场。

### 顺手把 R04 聚合成一条

加了反证之后暴露一个问题：`三菱高速脉冲-双轴.gx3` 有 3 个位只有 `SET` 没有 `RST`，于是同一条反证重复了 3 遍——正是文章说的「噪声盖住真正的 P1」。

改成按程序聚合成一条（`R07` 早就是这么做的），消息里列出全部软元件，证据仍逐条列。全库提示 15 → 12，少的这 3 条是重复，不是漏报。

### 输出变化

终端：`[提示·推断] R04 3 个软元件只有 SET 没有 RST：M1 M18 M9——…`，反证单独一行。

报告第三节：发现表加「置信度」列，表后加一段口径说明（级别对应 P1–P3、**P0 不做**、静态判据不等于验证），逐条证据里加「**反证**：…」。

CSV `_审查发现.csv`：从 5 列变 7 列，多「置信度」「反证」。

### 实测

全库 23 工程基线 0 错误 / 7 警告 / 15 提示 → **0 错误 / 7 警告 / 12 提示**（少的是 R04 聚合，不是漏报）。回归 465 → **478 项**（13 项：默认值 1 + 三档 1 + 推断必带反证 1 + 五类推断判定 3 + 标签 1 + 报告 3 + CSV 1 + JSON 1 + 聚合 1）。

### 为什么是 1.51.0

`finding()` 加两个带默认值的参数，报告与 CSV 各多一列，终端多一个标记——既有调用方全部兼容，没改任何判据的判定结果。新增能力，次要版本。

## [1.50.0] — 2026-11-27

### 方向从哪来

1.46.0 到 1.49.0 四轮全在解同一件事：**参数到底是什么**（数组怎么摊平、9675 是字符、TimeSpan 是 double、默认值要按 CPU 系列比）。参数侧越解越细，但**从来没和「程序怎么用」对过一次账**。

这是最容易出事的地方。参数里写着「允许」，程序里却按「禁止」在用——两边单看都合法，合起来是错的，而且编译不报错、仿真也不一定报错，只能靠人工看出来。

所以这一轮把两侧接上。挑的第一个切入点是**模拟量**：它有硬规则、有明确的寄存器映射、又恰好是本机工程里真在用的一块。

### 先联网把映射坐实

动手前先查了 FX5U 内置模拟量的数字值寄存器（多个来源一致）：

```
AD 通道 1 → SD6020    0–10V 对应 0–4000
AD 通道 2 → SD6060
DA 通道 1 → SD6180
```

配套的硬规则只有一句，但很致命：**必须在 GX Works3 参数里把「A/D 转换允许」设为允许，否则 `SD6020` 读到的是无效值**——不是 0，是「无效」，看起来像有数。

`SD` 地址是**型号相关**的：FX5U 内置 2 路 AD + 1 路 DA，FX5UJ、FX5S 不是这个数。所以这条检查的第一道闸就是型号必须 `FX5U` 开头，认不出就不判。

### R24：程序用的通道，参数里是关的

四道闸，任一不满足就不判：

1. 型号以 `FX5U` 开头（`SD` 地址随型号变，猜错地址比不报糟得多）。
2. 能找到 `ParameterDB.db`。
3. 参数里**有**该节点且值不为 `None`。
4. `wItemType` 必须是 `ComboBool`（是/否控件；类型对不上说明我认错了项）。

判出来之后不止报「关着」，还会把**开着的那个没人读**一起点出来——因为「配反」比「漏配」常见得多，只说一半会让人去改错地方。

### 实测：全库唯一一处，正好是配反

```
[警告] R24 2439fc5282ad9057 ｜ 程序用了 SD6020（模拟量输入通道 1），但参数里
「A/D 转换允许」是**禁止**——读到/写进的值无效；反过来 SD6060（模拟量输入通道 2）
是「允许」但程序从不碰——先确认是不是通道配反了
       第 2 条 MOV SD6020 D0
```

对回去看参数，严丝合缝：

```
NID_ADChange_01  ComboBool  否    ← 通道 1，程序读的就是它
NID_ADChange_02  ComboBool  是    ← 通道 2，没人读
```

程序 `MOV SD6020 D0` 读通道 1，而通道 1 是关的、通道 2 是开的。**不是漏配，是配反。**

全库 23 工程扫下来只有这一个工程用 `SD6xxx`（`xref.uses` 里只有 `['SD6020']`），其余 22 个解不出 `analog`，`check_analog_disabled` 直接返回空——**不会误报**。

### 覆盖边界（说清楚，不夸大）

- **只覆盖 FX5U 内置的 2 路 AD + 1 路 DA**。扩展模块那套参数项（`NID_ADP_ADChange_CH1..4`、`NID_ADP_DAChange_CH1..4`）在库里确实存在，但它们的 `SD` 地址我**没有核实**，所以不做——宁可少一条检查，也不给一个可能错的改法。
- 只查「程序用了但参数关着」这一个方向。参数开着、程序不用（比如预留通道）是正常配置，不报。
- 不改参数、不改程序，只出结论。

### 实测

全库 23 工程基线 0 错误 / 6 警告 / 15 提示 → **0 错误 / 7 警告 / 15 提示**。多出来的那一条就是上面这个真发现，不是新增噪声。回归 454 → **465 项**（11 项：`analog_config` 的四道闸 4 + `R24` 的判定与提示 6 + 接线 1）。

### 为什么是 1.50.0

`review()`/`build_xref()` 加了 `analog` 参数，`Xref` 多一个 `analog` 字段，`CHECKS` 多一条，报告与终端输出都多一类发现——属于新增能力（检查项 23 → 24）。但没改任何既有判据的行为，也没动输出结构，所以是次要版本。

## [1.49.0] — 2026-11-27

### 方向从哪来

1.48.0 加了「≠默认」，但只在 `--params` 的终端输出里看得到。交付文档（报告、CSV）里没有——而交付文档恰恰是最需要它的地方：行业里的做法是**「参数级修正回写到该项目的参数记录，后续维修、改造才有据可查」**，出厂默认值不用逐条抄，只记改过的那几项。

所以这一轮做两件事：把「≠默认」接进报告和 CSV，以及——先把它做对。

### 先发现它算错了：31 条假改动

打算往报告里接的时候，先拿全库量了一下规模，结果不对劲：

```
三菱高速脉冲-双轴.gx3   54 条
模拟量输入.gx3        41 条
练习1.gx3           31 条      ← 这个工程只写了梯形图，参数一个没动
三菱FB.gx3          31 条
```

**16 个只写梯形图的工程，每一个都报 31 条「改过参数」。** 把出现次数 ≥23（即每个工程都有）的项拉出来，全是这一类：

```
NID_PCDev_MemSize_Log1        值=80     默认=128
NID_PCDev_Label_Capa          值=12288  默认=30720
NID_PCRas_ErrorRunMode_Calc   值=是      默认=0
NID_PCSys_Service             值=0      默认=1
```

根因在 `item_kinds()`：它是**跨 CPUID 先到先得**，随便抓了第一行。而 `ParameterDB.db` 里同一个参数项在不同 CPUID 下默认值根本不同：

```
NID_PCDev_MemSize_Log1    FX5Group='80'  FX5UJCPU='80'  RnENGroup='128'  RM2Group='1024'
NID_PCDev_Label_Capa      FX5Group='12288'  R04CPU='30720'  R32CPU='92160'  RM2Group='1896448'
NID_PCRas_ErrorRunMode_Calc  FX5Group='1'   RSeriesGroup='0'
```

先抓到的是 R 系列那一行，于是 FX5 工程的 `80` 被当成「把 128 改成 80」。

更糟的是 `NID_PCSys_Service`：它在库里**只有 R/LH/FM2 三个组的行，压根没有 FX5 的行**——拿 R 系列的默认值去比 FX5 工程，这个比较本身就不成立。

### 修法：加一个「系列」维度

判据两条，缺一不可：

1. **该参数项在本系列下有定义**（`series_rows > 0`）。没有 FX 行的项直接不比。
2. **所有 CPUID 的默认值只有一个取值**。`MemSize_Log1` 有 80/128/1024 三个值，判不了就不判。

系列从型号串首字母认（`FX5U-32MR/ES` → FX、`R04CPU` → R），CPUID 归属按库里的命名规则（`FX5Group`/`FX5UCPU`/`FX5UJCPU`/`FX5SCPU`/`FX5OverMidGroup` 属 FX，`FSeriesGroup` 是 FX 的通用组）。**`FM2*` 虽然也以 F 开头，但那是另一条产品线，不能并进 FX**——这条单独写了测试。

### 修完的效果

```
三菱高速脉冲-双轴.gx3   22 条   {HighSpeedIO: 16, InputAnswerTime: 6}
三菱高速脉冲.gx3       13 条   {HighSpeedIO: 10, InputAnswerTime: 3}
三菱高速脉冲-单轴.gx3    13 条   {HighSpeedIO: 10, InputAnswerTime: 3}
模拟量输入.gx3         10 条   {AnalogInput: 3, HighSpeedIO: 4, InputAnswerTime: 3}
三菱运料系统.gx3         8 条   {AnalogOutput: 2, HighSpeedIO: 3, InputAnswerTime: 3}
高速计数器.gx3          5 条   {AnalogOutput: 2, HighSpeedIO: 1, InputAnswerTime: 2}
通信.gx3              1 条   {SerialCommModbus_RTU: 1}
其余 16 个工程          0 条
```

全库 789 → **72 条**。而且归零的那 16 个正是只写梯形图、没动过参数的工程；有改动的 6 个，改动全落在 `HighSpeedIO`/`InputAnswerTime`/`AnalogInput`/`AnalogOutput`/`SerialCommModbus_RTU`——**全是它们真用到的功能**。零系统性误报，这才敢往交付文档里放。

### 接进交付物

**报告第五节**多一列「改动项」，并单列一张清单：

```
| 参数组 | 大小 | 记录 | 改动项 |
| `AnalogInput` | 2324 字节 | 29 | 3 |
| `HighSpeedIO` | 122709 字节 | 230 | 4 |

### 参数改动清单

| 参数组 | 参数项 | 类型 | 当前值 | 出厂默认 |
| AnalogInput | `NID_ADChange_01` | ComboBool | 否 | 1 |
| AnalogInput | `NID_AVG_Num_01` | UInteger | 1000 | 0 |
| HighSpeedIO | `NID_HSIO_ICheck_Interrupt_Rise` | String | 16 项  [0]=○ | 空格 |
| InputAnswerTime | `NID_IATime_X0_X0` | ComboUInt | 3 | 9 |
```

一项都没改的工程写一句「**参数全部为出厂默认值**」——这本身也是交付信息。清单超过 40 行截断并指路 `--params`/CSV（本机最多 22 行，但换台设备可能改几十项，一张表太长会把上面的审查结论挤下去）。

**CSV** 从三张变四张，多一张 `{工程名}_参数改动.csv`。只有真读到 `.w3pa` 时才写——**没有参数数据时凭空造一张空表，会被读成「这个工程参数没改过」**。

### 一个被顺带排除的方向

想给参数组加「GX Works3 参数页的中文名」，查了 `ParamWndinfoGroupTbl`：`szItemName` 是整数 `300130097`，把全库 226 张表的每一列都拿这个值扫了一遍，**只有它自己那一列命中**——说明那是 MFC 的**资源字符串 ID**，文本在 DLL 资源里，DB 里没有。此路不通，记下来不浪费时间。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**（这一轮只动参数侧，审查结论不受影响）。回归 443 → **454 项**（11 项：系列识别 2 + 改动清单 4 + 报告 3 + CSV 2）。

### 为什么是 1.49.0

`item_kinds()` 加了 `series` 参数并改变返回结构（tuple → dict，带 `variants`/`series_rows`），`export_csv()` 加 `meta` 参数，报告第五节和 CSV 各多一块内容。新增能力 + 修掉一个会误报的判据，次要版本。

## [1.48.0] — 2026-11-27

### 方向从哪来

1.47.0 把数组元素的位置和值都解出来了，输出长这样：

```
NID_HSIO_ICheck_Interrupt_Rise   16 项  9675 32 32 32 …
```

「9675」和「32」看着像两个数字，但没人知道 9675 是什么意思。这一轮就是回答这个。

### 9675 是什么：一个字符

`ParameterDB.db` 里还有两张**参数界面**表——`ParamWndinfoChannelTbl`（带通道的项，6062 行）和 `ParamWndinfoSimpleItemTbl`（不带通道的项，4852 行）。它们有一列 `wItemType`，记录 GX Works3 参数页上这个格子**用什么控件画**：

```
NID_HSIO_ICheck_Interrupt_Rise   TypeItem_String    默认 ' '   16 行（wParallelIndex 1..16）
NID_HSIO_Interrupt_Catch_X       TypeItem_ComboUInt 默认 '0'   16 行
```

`TypeItem_String`。再看那两个「数字」：

```
0x25cb = '○'
0x20   = ' '
```

不是数字，是**字符**。那张表在 GX Works3 里就是一排 16 个格子，勾上是 `○`、没勾是空格。

全库验一遍：**1769 条 String 数组、30880 个元素，只有 3 种取值**——

```
空格   27916   （未勾）
'0'     2944   （全部来自 NID_HSIO_MPoint_OutputData_Hex——那是个 16 位十六进制文本框，不是勾选表）
'○'       20   （勾上）
```

零个越界码元。这才敢当字符渲染。

### 顺手挖出来的坑：TimeSpan 是 double

做「值 vs 默认值」对比时冒出来一行：

```
NID_ObserveTime   '4632233691727265792'   (默认 '50')
```

`0x4049000000000000` 正是 IEEE-754 的 `50.0`。`TypeItem_TimeSpan` 的项（观察时间、出错检查时间、超时时间这些）存的是**双精度**，不是整数；而 `_parse_param_body` 只按 `width` 字节读整数，把 8 字节 double 读成了天文数字。

改成按类型解之后：

```
NID_ObserveTime        TimeSpan   50
NID_ErrCheckTime       TimeSpan   500
NID_SlaveTimeOut       TimeSpan   3000
```

全库 **920 条 TimeSpan 记录，宽度全部是 8**，解出来全是干净的整数秒/毫秒，其中 **897 条与 GX Works3 自己写的默认值逐条相等**。这是验证，不是猜。

### 新能力：一眼看出这个工程改了哪些参数

有了 `szDefaultValue`，就能标「这一项和 GX Works3 参数页的默认值不一样」：

```
$ python scripts/review_program.py --project 模拟量输入.gx3 --params AnalogInput
  NID_ADChange_01                    ComboBool    否  ≠默认 1
  NID_ADChange_02                    ComboBool    是
  NID_AVG_Set_01                     ComboUInt    1  ≠默认 0
  NID_AVG_Num_01                     UInteger     1000  ≠默认 0
  ...
        「≠默认」= 与参数界面的默认值不同，本组 3 项（共 29 项）。
```

这 3 项正好是 1.46.0 用「`模拟量输入.gx3` vs `练习1.gx3` 逐条对比」找出来的那 3 条（`ADChange_01`、`AVG_Set_01`、`AVG_Num_01`）。**两条完全独立的路得出同一个答案**——一条靠两工程对比，一条靠与厂商默认值对比。这比单一路径可信得多。

判断不了的时候返回 `None`、**不标**：默认值缺失、默认值不是数字（`IPAdress` 那类）、列表/组记录、界面表里没这一项。宁可少报也不误标「你改过」。全库 48369 条记录里 8058 条可比，不可比的 4560 条里 2568 条是「界面表里没这一项」（单元内部项）、948 条是列表/组记录、912 条无默认值、132 条默认值非数字。

### 差异输出也跟着改

```
$ python scripts/review_program.py --diff 练习1.gx3 模拟量输入.gx3
  ~ AnalogInput  内容变了
      NID_ADChange_01                    是 → 否
      NID_AVG_Set_01                     0 → 1
      NID_AVG_Num_01                     0 → 1000
  ~ HighSpeedIO  内容变了
      NID_HSIO_ICheck_Interrupt_Rise[0]  （空格） → ○
      NID_HSIO_Interrupt_Catch_X[0]      0 → 1
```

原来报 `32 → 9675`，现在报 `（空格） → ○`。

### 仍然没做

- **元素序号对应哪个输入点**。只知道「第 k 个格子」，不知道那格子是 `X0` 还是 `X1`。`wParallelIndex` 是 1..16 的连续编号、看着像行号，但**行序与元素序的对应关系没有证据**，不当点位用。
- **`○` 在 `_Rise`/`_Fall`/`_Both` 三张表里分别是第 0、1、2 个格子**——这个「错位」模式仍然没解释。
- **IP 不渲染**。`TypeItem_IPAdress` 的 22 条记录 body 全是 0 或 1（枚举索引），真实 IP 在 `UnitConfig.dat`（`c0 a8 03 fa` = 192.168.3.250）。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**。回归 428 → **443 项**（15 项新增：类型渲染 7 + 默认值对比 5 + 边界 3），另改 2 项老断言——它们原本写死「渲染出 9675」，现在正确的行为是渲染出 `○`。

### 为什么是 1.48.0

新增按 `wItemType` 渲染、修掉 TimeSpan 按整数读的 bug、新增「≠默认」标记。`_param_value_text` 加了 `kind`/`default` 两个可选参数（旧的单参数调用行为不变）。次要版本。

## [1.47.0] — 2026-11-27

### 方向从哪来

1.46.0 把标量参数解开了，但留了一句「`HighSpeedIO` 是多元素结构，只报「变了」不报「变成什么」」。这一轮就把这句话消掉。

### 摊开字节：第三种布局

`HighSpeedIO` 的记录 336 字节（body 328），和标量记录（77/80）完全不同。逐字节看：

```
+000  01 00 00 00 01 00 00 00 04 00 00 00 10 00 00 00   ver=1 flags=1 宽度=4 元素数=16
+010  01 00 00 00 00 00 00 80 04 00 00 00 09 00 00 00   元素0: 状态 0x80000000 宽4 值9
+020  01 00 00 00 01 00 00 80 04 00 00 00 09 00 00 00   元素1: 状态 0x80000001 宽4 值9
+030  01 00 00 00 02 00 00 80 04 00 00 00 09 00 00 00   元素2: 状态 0x80000002 宽4 值9
```

也就是：

```
数组 := [ver][flags][宽度][元素数] + 元素数 × 16 字节 + 索引槽
元素 := [状态:u32][0x80000000|序号:u32][宽度:u32][值:u32]
```

`0x80000000` 那一位不是随机的——它把「这是第 k 个元素」直接写在字段里，正好可以拿来自证。

### 判据不靠猜：全库 4296 条逐条验

判据是「元素 0 的索引字段必须正好等于 `0x80000000`，后面每个元素依次是 `0x80000000|k`」。拿这条跑全库：

```
数组记录：索引/宽度全对 4296 条 ｜ 索引不对 0 ｜ 宽度不对 0 ｜ 状态非 1 的元素 0
```

零例外。这才敢写进代码。

### 顺带修掉一个会误报的判据

原来判标量只看「宽度是 1/2/4/8」，可组/列表记录（`NID_AnalogOutput`、`NID_ProgramSetting_List`、`NID_DevRangeM`）的第 4 个 `u32` 也是个小整数——那是**元素个数**，不是参数值。按老判据 `NID_AnalogOutput` 会报成「有个参数等于 12」。

现在要求**值的紧后面必须就是索引槽标记** `ff ff ff ff`，否则判 `layout="list"`、`value=None`。全库 5134 条落进这一类。顺带一个好处：标量的值本身是 `0xffffffff` 时也不会被误判（判的是值**后面**那 4 字节，不是值本身）。

### 现在能看到什么

```
$ python scripts/review_program.py --project 模拟量输入.gx3 --params HighSpeedIO
  NID_HSIO_ICheck_ResponseTime  UChar  16 项  9 9 9 9 9 9 9 9 …
  NID_HSIO_ICheck_Interrupt_Rise -     16 项  9675 32 32 32 32 32 32 32 …
  NID_HSIO_ICheck_Interrupt_Fall -     16 项  32 9675 32 32 32 32 32 32 …
```

```
$ python scripts/review_program.py --diff 练习1.gx3 模拟量输入.gx3
  ~ HighSpeedIO  内容变了
      NID_HSIO_ICheck_Interrupt_Rise[0] 32 → 9675
      NID_HSIO_ICheck_Interrupt_Fall[1] 32 → 9675
      NID_HSIO_ICheck_Interrupt_Both[2] 32 → 9675
      NID_HSIO_Interrupt_Catch_X[0]     0 → 1
      NID_HSIO_Interrupt_Catch_X[1]     0 → 2
      NID_HSIO_Interrupt_Catch_X[2]     0 → 3
```

**元素的语义仍然不猜**：只知道「第 k 个元素从多少变成多少」，不知道那个元素对应哪个输入点、9675 是什么意思。三张中断表（`_Rise`/`_Fall`/`_Both`）在两个工程里分别变的是第 0、1、2 个元素，这个模式本身也还没解释——所以输出只说位置和值，不说含义。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**。分类统计：标量 38934 条、数组 4301 条、列表 5134 条。回归 418 → **428 项**（4 项数组解析 + 6 项渲染/diff）。

### 为什么是 1.47.0

新增数组布局解析与元素级 diff，`layout` 字段是新增的（旧调用方读 `value`/`slots` 不受影响），列表记录从「误报一个值」变成「明确说没有值」。次要版本。

## [1.46.0] — 2026-11-27

### 方向从哪来

1.45.0 的结论是「`.w3pa` 的组名解出来了，值没解——要 GX Works3 改参数存盘做对照」。这一轮用户解除了「不启动 GX Works3」的约束，本该直接开 UI 做实验。

但**开不了**：独立桌面（child_session）要 Windows 登录密码，这台机器是自动登录、没有密码，`gui_permission_status` 一直是 `requires_credential`。而 `WORKBUDDY_COMPUTER_USE_BACKGROUND_DISABLED=1` + 默认独立桌面开关开着，意味着**所有 GUI 操作都会路由到独立桌面**，前台模式也用不了。

于是回到离线侧。这次不是「绕过限制」，而是**换了个更根本的问法**：GX Works3 自己怎么知道 `0x1bbd` 是「A/D 转换允许」？那个对照表一定在它自己的安装目录里。

### 找到了：ParameterDB.db

`<安装目录>\GPPW3\Service\Native\ParameterDB.db`，16.7 MB，SQLite，**226 张表**。

```
NodeIDTbl              3060 行   dwNodeID:INTEGER → szNodeName:TEXT
ParamItemConvInfoTbl  11701 行   每项的变量类型/宽度/换算系数，按 CPUID 分组
ParamDefaultDataTbl   11955 行   每项的默认值
ParamWndinfoGroupTbl   1354 行   参数页分组
BlockDataTypeTbl        313 行   块类型码 → 符号名
```

关键是 `NodeIDTbl`：`0x1bbd → NID_ADChange_01`。而 `.w3pa` 记录头的第二个 `u32` **就是节点 ID**。所以「随机哈希文件名 + 一串数字类型码」一下子全有名字了。

```
7100  NID_AnalogInput            ← 组本身
7101  NID_ADChange_01            ← 通道 1：A/D 转换允许
7102  NID_ADChange_02            ← 通道 2
7103  NID_AVG_Set_01             ← 通道 1：平均处理
7105  NID_AVG_Num_01             ← 通道 1：平均次数
7119  NID_Scaling_Set_01
7121  NID_Scaling_MaxValue_01
7129  NID_AnalogInputInfo        ← 下一个组
```

7101–7128 正好 28 项 = 14 项 × 2 通道，就是 FX5U 模拟量输入参数页的全部内容。

### 记录布局（实测，不是猜的）

```
record := len:u32 + 节点ID:u32 + body(len-8)
body   := [ver:u32][flags:u32][宽度:u32][值:宽度字节]
          + 4 组 [ff ff ff ff][索引:u32][长度:u32][值:长度字节]
```

`宽度` 只有 1（位项）和 4（数值项）两种。

**验证方式**：`模拟量输入.gx3` 与 `练习1.gx3` 的 `AnalogInput` 只差 3 条记录，且**都差在 `body+0x0c`**——正好是「值」那个位置。解出来：

| 记录 | 变化 | 含义 |
| --- | --- | --- |
| `NID_ADChange_01` | 0 → 1 | 通道 1 A/D 转换允许 |
| `NID_AVG_Set_01` | 0 → 1 | 通道 1 平均处理 |
| `NID_AVG_Num_01` | 0 → 1000 | 通道 1 平均次数 |

**和程序内容完全吻合**：那个工程只用 `SD6020`（通道 1），所以只有通道 1 的三项被改。1.45.0 卡住的「为什么改 3 条记录却只有 1 个通道」也就说通了——不是 3 个通道，是**同一个通道的 3 个参数**。

`InputAnswerTime` 同样对上了：`NID_IATime_X0_X0/X1/X2` 从 9 改成 3。

### 三个不能想当然的地方

**① 通道 1/2 是各自独立的节点，不是同一条记录的两个槽。** `NID_ADChange_01` 和 `NID_ADChange_02` 是两条记录。看到 `_01`/`_02` 就去猜「一条记录管两个通道」会全错。

**② 组本身也占一条记录。** `NID_AnalogInput` 的值是 11——那是组头字段，不是参数。不区分的话输出里会多一行「有个参数等于 11」，比不显示还误导。输出里标成「组记录 ｜（组头）」。

**③ `HighSpeedIO` 是另一种结构。** 它的记录 328 字节，值在 `+0x1c`/`+0x2c`/`+0x3c`、步长 `0x10`，不是标量布局。这一组只报「变了」并注明「差异在更深的嵌套结构里，未解」——**宁可说不知道，也不把 328 字节里的某两个字节硬说成「轴 1 的某个参数」**。

### 新增能力

```bash
python scripts/review_program.py --project <x.gx3> --params AnalogInput
```

```
参数组明细 模拟量输入.gx3 ｜ AnalogInput ｜ 29 条 ｜ 2324 字节
  参数项                          类型                值
  NID_ADChange_01              BitOfWord         0
  NID_AVG_Set_01               UShort            1
  NID_AVG_Num_01               UShort         1000
  …
  NID_AnalogInput              组记录            （组头）
```

`--diff` 也从「哪组变了」进到「哪个参数从多少变成多少」：

```
参数组变化（`.w3pa`）
  ~ AnalogInput  内容变了
      NID_ADChange_01            1 → 0
      NID_AVG_Set_01             0 → 1
      NID_AVG_Num_01             0 → 1000
  ~ HighSpeedIO  内容变了
      （组变了，但标量和索引槽都没对出差异——差异在更深的嵌套结构里，未解）
  ~ InputAnswerTime  内容变了
      NID_IATime_X0_X0           9 → 3
      NID_IATime_X0_X1           9 → 3
      NID_IATime_X0_X2           9 → 3
```

标量没变但**索引槽**变了的也照报（`HighSpeedIO` 就是这种，报成 `NID_xxx 槽2  32 → 9675`）。

### 新模块 param_db.py

`mode=ro` 只读打开，不复制、不修改；GX Works3 正在跑也不影响。

两条边界：

- **库不在就退化**，不抛异常——没装 GX Works3 的机器上 `--params` 仍然能列出组和记录数，只是参数项显示成 `0x1bbd`。
- **显式指错路径返回 `None`，不静默回落到默认位置**。静默回落会让人以为「我指的那个库能用」，其实用的是另一个。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**。回归 404 → **418 项**（7 项容器解析 + 7 项审查/参数库）。

### 为什么是 1.46.0

1.45.0 的「值未解」被推翻，`--params` 多了一个位置参数（`--params` 不带值仍然是原来的组清单，向后兼容），`--diff` 多一段明细。次要版本。

## [1.45.0] — 2026-11-27

### 方向从哪来

1.41.0 摸 `.w3pa` 时结论是「要 GX Works3 改参数存盘做对照实验，而硬约束是不开 UI」，于是绕去做 CSV。这一轮用户**解除了「不启动 GX Works3」这条硬约束**——正好是这个卡了好几轮的缺口。

但解除约束不等于必须马上开 UI。**先想有没有零风险的办法**：`.w3pa` 是明文（不像 `_Project.txc` 是加密的），库里又有 23 个工程，那就有天然对照样本。

### 零风险路线：库内 23 工程做天然对照

把全库 23 个工程 × 20 个 `.w3pa` 全部算哈希分组，立刻看出结构：

- **多数工程共用同一份内容** → 那就是默认值（没人改过）；
- **少数工程不一样** → 天然对照样本，且**同尺寸可直接逐字节比**，不需要开 UI。

逐字节差分定位到四组具体偏移：

| 组 | 差异位置 | 值变化 |
| --- | --- | --- |
| `AnalogInput` | 3 处 `+0x14` | `01` → `00` |
| `InputAnswerTime` | 3 处 | `09` → `03` |
| `HighSpeedIO` | 3 处 2 字节 + 3 处 1 字节（间隔 `0x10`） | `2000` → `cb25`；`00` → `01`/`02`/`03` |
| `AnalogOutput` | — | 出现 `e803`（=1000） |

### 但语义对不上，所以不猜

`模拟量输入.gx3` 的程序**只用 `SD6020` 一个通道**，可 `AnalogInput` 却改了 3 条记录。数量和通道数对不上——说明「这 3 条记录 = 3 个通道」的推断是错的。

**样本能证明「哪里变了」，证明不了「那个字节叫什么」。** 差分的价值到此为止，再往下推就是编。所以本轮**不写字段语义进报告**。

### 解出组一级结构：组名是 UTF-16LE 明文

文件名是随机哈希（`c9c073379bdb8c62.w3pa`），本来以为内容也认不出来。实际打开一看，**组名以 UTF-16LE 明文写在正文里**：

```
2324 字节   → AnalogInput
984 字节    → AnalogOutput
122709 字节 → HighSpeedIO
34538 字节  → InputAnswerTime
28913 字节  → FXCPU + EthernetPort
22860 字节  → ExSerialCommMELSOFT
10692 字节  → RemotePasswordRemote
905 字节    → DEVSTORE
672 字节    → MemoryCard
925 字节    → CPU 型号（FX5U-32MR/ES）
706 字节    → MAIN
3248 字节   → /$MELPRJ$ + EVENT
```

记录结构也走通了：`record := len:u32 + type:u32 + body(len-8 字节)`，body 头是 `[u32 version][u32 flags][u32 count]` + `[u32 len][len 字节]` 字段序列。`AnalogInput` 是 29 条记录（77/80 字节，类型码 `0x1bbd`–`0x1bd8`）。

### 两个坑

**① 组名不能按文件名或大小猜。** 同一个 `HighSpeedIO` 在不同工程里有**三种不同大小**——按大小反查会张冠李戴。只能读正文。

**② 组名会混进正文里的软元件名。** `SerialCommMELSOFT` 的正文带 `M1000`/`M8000`/`D490`，被 `utf16_strings()` 一起当组名捞出来了。加 `_DEVICE_LIKE_RE` 滤掉：`^(SM|SD|SB|SW|S|X|Y|M|L|F|V|B|W|D|R|ZR|Z|T|C|ST|LT|LC)\d+$`。

### 新增能力

```
python scripts/review_program.py --project <x.gx3> --params
```

```
参数组 模拟量输入.gx3 ｜ FX5U-32MR/ES ｜ 共 20 个（具名 13 个）
  /$MELPRJ$ + EVENT               3248 字节    41 条  81e406dcc4f02177.w3pa
  AnalogInput                     2324 字节    29 条  17b956f0bf122a01.w3pa
  AnalogOutput                     984 字节    12 条  999add177ec1a378.w3pa
  HighSpeedIO                   122709 字节   230 条  c9c073379bdb8c62.w3pa
  InputAnswerTime                34538 字节   433 条  6d0990851e614e9c.w3pa
  …
  说明：组名是文件里的明文（UTF-16LE）；文件名是随机哈希，看不出内容。
        字段值未解——需要 GX Works3 改参数存盘做对照实验。
```

`--diff` 也加了参数组段，**只判「变没变」**（按组名做 SHA-256，不按文件名——文件名是随机的，换个工程就全变）：

```
参数组变化（`.w3pa`）
  ~ AnalogInput  内容变了
  ~ HighSpeedIO  内容变了
  ~ InputAnswerTime  内容变了
    说明：只判「变没变」，不报具体哪个参数——字段语义未解。
```

**这三个组正好与逐字节差分找到的那三个一致**，两条独立路径互相印证——说明 `--diff` 的参数组对比是可信的，只是没有下钻到字段。

`--report` 多一节「五、参数与工程数据（`.w3pa`）」。

### UI 那条路还是走不通

`create_task` 返回 `credential_required`：独立桌面需要用户在授权卡片里输 Windows 登录密码，`gui_permission_status` 是 `setup_state: requires_credential`。这个不能代劳，也不该绕过（不自行提权、不降级截图）。所以本轮只做离线部分，如实标注「值未解」。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**（`--params` 是新读法，不进检查项）。实验只用 `%TEMP%/w3pa_exp/` 副本，三个原工程 SHA-256 前后核对全部一致（`ed4c940ebd95a583` / `591d20cdc6918038` / `3e2daabd7e1b8326`）。回归 389 → **404 项**（7 项容器 + 7 项审查）。

### 为什么是 1.45.0

新增 `--params` 命令、报告第五节、`--diff` 参数组段，全部向后兼容；输出口径明确标注「只到组一级」，不改变已有结论。次要版本。

## [1.44.0] — 2026-11-27

### 方向从哪来

1.43.0 做完 SFC 之后，19 项检查里还剩一类完全没碰：**主控指令**。`MC`/`MCR` 从头到尾只是被当成「不是软元件」跳过，结构对不对没人管。

先探数据：全库 `CJ` / `FOR` / `NEXT` / `JMP` **一个都没有**，但 `MC` 4 条 / `MCR` 4 条，分布在两个工程——`三菱主控嵌套.gx3` 和 `三菱主控未嵌套.gx3`。

**这两个正好是一对教学对照样本**：

```
三菱主控嵌套：  MC N0 M0 → MC N1 M1 → MCR N1 → MCR N0
三菱主控未嵌套：MC N0 M0 → MCR N0 → MC N0 M1 → MCR N0
```

一个有嵌套、一个没有，但都合法。这意味着判据必须能同时接受两种结构——这比只有一种样本更能压出真判据。

### 联网核实的五条规则

搜 `MC`/`MCR` 的嵌套规则，五个独立来源说法一致：

1. `MC N_ S_` 的 `N` 是嵌套级号，取 **`N0`–`N7`**，最多 8 级；
2. **不嵌套时可以统一用 `N0`，且 `N0` 的使用次数无限制**；
3. 嵌套时级号必须按 `N0`→`N1`→… 顺序增大，**不跳级**；
4. 每级的返回用对应的 `MCR`，**从编号大的嵌套级开始复位**（后开先闭）；
5. `MC` 和 `MCR` **一定要配对使用**。

第 2 条是关键——它把「重复用 `N0`」从误报名单里划掉了，`三菱主控未嵌套.gx3` 那种写法是合法的。

### 判据压成一条

五条规则里，②③④ 可以合成一条：

> **第 `depth` 层的 `MC` 级号必须是 `N{depth}`；`MCR` 的级号必须等于栈顶。**

- `MC N0` → `MC N1` → `MCR N1` → `MCR N0`：每层都对 ✓
- `MC N0` → `MCR N0` → `MC N0` → `MCR N0`：深度回到 0，第二层又是 `N0`，也对 ✓
- `MC N0` → `MC N2`：第 1 层该是 `N1`，跳级 ✗
- `MC N0` → `MC N1` → `MCR N0`：栈顶是 `N1`，交叉 ✗

一条判据覆盖三种错法，不用分三套逻辑。

### 一个归因陷阱：别让 R21 指错位置

第一版把栈里剩下的 `MC` 全报成「没有 `MCR`」。跑「删掉 `MCR N1`」这个场景时，报的是 **`MC N0` 没有 `MCR`（第 2 条）**——但用户明明写了 `MCR N0`。

原因：`MCR N0` 级号对不上栈顶 `N1`，按栈逻辑照样把它弹掉了，于是外层 `N0` 剩下没闭合。**「未闭合」只是那个写错的后果，不是独立的错。**

改法：**有级号对不上时，不报「未闭合」**，只报 `R22` 指向写错的那一条，并在证据里写清改法（「先 `MCR N1` 再 `MCR N0`」）。用户看到的是「第 9 条 `MCR N0` 想闭 `N0`，但当前最内层是 `N1`」，照着改就对了——比再多一条指错行的 `R21` 有用。

### 第二个归因陷阱：级号在不在栈里

`MCR N5` 这种写错级号的情况，第一版给的建议是「先 `MCR N0` 再 `MCR N5`」——**完全胡说**，因为压根没有 `MC N5`。

要分两种：

- 级号**在**栈里 → 交叉闭合，改法是「先闭内层再闭外层」；
- 级号**不在**栈里 → 写错级号，改法是「栈里没有活动的 `MC N5`」。

混着说会给错建议，比不报还糟。

### 新增三项

```
[错误] R21 1 个 `MC` 没有对应的 `MCR`：N0——主控不解除，后面的程序全在主控条件下执行
[错误] R22 1 处主控嵌套级号不对——级号取 `N0`–`N7`，嵌套时从 `N0` 起逐级递增、每级用对应的 `MCR` 从编号大的开始复位
       第 9 条 MCR N0：想闭 `N0`，但当前最内层是 `N1`——嵌套必须后开先闭（先 `MCR N1` 再 `MCR N0`）
[错误] R23 1 处主控触点用了特殊继电器（SM8000）——手册规定主控触点不可用特殊继电器，主控条件由系统改写，什么时候断不可预测
```

三项都定**错误**：缺 `MCR` 时后面的程序全在主控条件下，行为「一定不对」；交叉闭合和级号越界是结构断裂；`SM8000` 当主控触点等于主控形同虚设。

### 真实文件验证（1.40.0 的做法）

不满足于合成测试——**改副本的 MIL `ms{}` 造真缺陷**，四种都验证：

| 改动 | 期望 | 实测 |
| --- | --- | --- |
| `MCR N1` → `MCR N0` | 交叉闭合 | `R22` 第 9 条，建议「先 `MCR N1` 再 `MCR N0`」✓ |
| 删掉 `MCR N1` | 同上是交叉 | `R22` 第 9 条 ✓ |
| 删掉最后一条 `MCR N0` | 真的缺 `MCR` | `R21` 指向第 2 条 `MC N0 M0` ✓ |
| `MCR N0` → `MCR N5` | 级号无对应 `MC` | `R22`「栈里没有活动的 `MC N5`」✓ |

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**，两个真实主控工程三项零命中。回归 375 → **389 项**（14 项主控测试）。

## [1.43.0] — 2026-11-27

### 方向从哪来

1.41.0 试过两条深挖都堵死了（`.w3pa` 要 GX Works3 改参数存盘做对照实验，而硬约束是不开 UI；程序名缺哈希↔数字 id 映射），转去做 CSV 交付表。1.42.0 做注释覆盖率。这一轮回到**审查项本身**——19 项检查里覆盖了 END、双线圈、SET/RST、子程序、梯级、IO 点数、注释，唯独 **SFC 步进结构**只做了「误报抑制」（SFC 里的 `S` 不判双线圈），没做「结构对不对」。

### 先探数据，全库只有 1 个 SFC 工程

`--all --root D:/PLC/GXwrok` 扫下来只有 `三菱顺序控制.gx3` 有 `STL`，18 条指令：

```
LD M0 / SET S0 / STL S0 / LD X0 / OUT Y0 / LD SM8013 / OUT Y1
LD M1 / SET S1 / STL S1 / LD X1 / OUT Y2 / LD SM8013 / OUT Y3
LD M2 / SET S0 / RETSTL / END
```

结构完整——每步都有转移、有 `RETSTL`、`SET S0`/`SET S1` 都有对应 `STL`。**这是好事也是坏事**：说明教学程序写得规整，但也意味着真实样本无法验证「能不能抓到错」，只能靠合成测试。

### 联网核实三条硬规则

搜 SFC/STL 的写法规范，拿到三条可以直接变成判据的话：

1. **「转移条件和转移目标缺一不可，否则程序无法完成步进切换」**——中间某步没有 `SET Sn`，流程卡死，后面的步永不执行 → `R18`。
2. **「所有 STL 流程结束后，必须使用 RET 指令使 LD 点返回左母线，确保后续普通梯形图程序能够正常执行」**——缺 `RETSTL`/`RET`，后面的普通梯形图跑不起来 → `R19`。
3. 步转移的目标步必须真实存在 → `R20`。

### 解析口径：三个「不判」是防误报的关键

写 `sfc_steps()` 时踩到三个会让检查变成噪声的地方：

**① 步外的 `SET Sn` 是初始激活，不是转移。** `LD M0` + `SET S0` 在第一个 `STL` 之前。如果把它算进「第一步的转移」，那**每个流程的第一步都「有转移」**，`R18` 永远抓不到「第一步没写转移」这个最常见的错。所以 `step["sets"]` 只收步内的，`all_sets` 才收全部（`R20` 要用——初始激活的目标步不存在同样是断的）。

**② 最后一步不判 `R18`。** 流程在最后一步结束是正常写法，不需要往外转移。不豁免的话每个规整的 SFC 都会报一条。

**③ `SET M0`/`SET Y0` 不是步转移。** 只认 `device_prefix(target) == "S"` 的。`SET M0` 只是普通置位，拿它当转移会漏报真的「没写转移」。

还有一条在 `R19` 里：**`RET` 只在有 `STL` 的上下文里才当成 SFC 结束**。平时 `RET` 是子程序返回，无条件认了会把所有「有 `SRET` 没 `RET`」的程序误报成缺 `RETSTL`。

### 新增三项

```
[警告] R18 1 个步没有转移条件（`SET`）：S0——流程会卡在这些步，后面的步永不执行
[错误] R19 有 `STL` 但没有 `RETSTL`/`RET`——步进流程不返回左母线，后面的普通梯形图不会执行
[错误] R20 1 处 `SET` 跳到了没有 `STL` 定义的步：S5——目标步不存在，流程断在这里
```

`R19`/`R20` 定**错误**（结构断了，程序行为不是「可能不对」而是「一定不对」），`R18` 定**警告**（有些流程故意停在那等条件，静态判不了意图）。

### 实测

全库 23 工程基线**仍是 0 错误 / 6 警告 / 15 提示**，`三菱顺序控制.gx3` 三项零命中。回归 363 → **375 项**，其中 12 项是新增的 SFC 合成测试（步切分、缺转移、最后一步豁免、单步豁免、`SET M` 不算转移、缺 `RETSTL`、`RET` 也算结束、无 `STL` 不判、`SET` 目标不存在、步外 `SET` 也算）。

## [1.42.0] — 2026-11-27

### 方向从哪来

联网查 IO 分配表的规范列，搜到一句关键的话：IO 表要「信号名称、设备代号、PLC 地址、信号类型、信号方向、备注」，而另一条讲验收的写着「**程序备份、注释、IO 点表、参数设置记录**，这些东西在调试过程中顺手整理好，别等验收前一天晚上补。尤其是程序注释，别人接手时看不懂，甲方后期维护会反复找你」。

**注释是交付硬指标**。而 1.34.0 就做了注释读取，却只用来「让发现更可读」，从没把它当成交付质量来度量。

### 先探数据，发现判据要加两道闸

全库扫了一遍「输出点缺注释」，第一版判据是「工程注释表非空就判」，结果**误报了 `三菱子程序.gx3`**——这工程作者注释明明是 0%。

查下去发现两个坑：

**① `comments` 里 2900+ 条是系统注释。** `SM8000=始终ON`、`SD0=...` 这些是 GX Works3 内置的，不排除的话「一个注释都没写」的工程会显得像「写了几千个」，覆盖率和判据全错。排除 `SM`/`SD`/`SB`/`SW` 后，`三菱子程序.gx3` 只剩 6 条作者注释。

**② 注释表是工程级的，会残留别的程序的注释。** 那 6 条是 `D0=每一度弧度值`、`D2=角度`、`D6=正弦`……（工程大概是从 `三角函数` 那个另存来的），但本程序只用 `Y0`–`Y3`，**一条都用不上**。

所以判据改成：**本程序实际用到的软元件里有作者注释**才判。改完 `三菱子程序` 不再误报。

### 新增 `R17`：输出点没写注释（提示）

```
[提示] R17 2 个输出点没写注释：Y0 Y1——IO 分配表的信号名称取自注释，缺了这些点这张表就缺一半
```

只判 `Y`/`DY`（`M`/`D`/`T` 不进 IO 分配表），跳过范围终点（`RST Y0 Y100` 的 `Y100`）。

全库实测 **4 处命中**：

| 工程 | 缺注释的输出 |
| --- | --- |
| `三菱高速脉冲-单轴` | `Y0` `Y4` |
| `三菱高速脉冲-双轴` | `Y0` `Y5` `Y6` |
| `三菱高速脉冲` | `Y0` `Y4` |
| `顺序喷泉比较` | `Y0` `Y1` |

缺的全是 `Y0`–`Y6` 这种最基础的输出点——不是「高级功能没写注释」，是「最该写的没写」。

提示从 11 增到 **15**，错误 0 / 警告 6 不变。

### 报告加「注释覆盖率」

```
| 注释覆盖率 | 93.3%（14/15，不含系统软元件） |
```

分母**只算作者软元件**（排除 `SM`/`SD`/`SB`/`SW`），否则覆盖率永远接近 100%、看不出真实情况。

全库实测：作者软元件 **237** 个，有注释 **93** 个 = **39.2%**；其中 **11 个工程是 0%**（`通信`、`三菱FB`、`三菱主控嵌套`、`三菱主控未嵌套`、`三菱子程序`、`三菱子程序调用-FUN`、`三菱顺序控制`、`三角函数`、`二元一次方程`、`子程序`、`高速计数器`）。

写注释的工程里，最高是 `三菱简易投币机`/`投币系统` 93.3%、`练习1`/`三菱练习1` 85.7%、`模拟量输入` 75%。

### 回归

353 → **363**（+10，`ReviewProgramTests` 现 122 项）。覆盖：`is_author_commented` 排除系统软元件、空注释返回 False、R17 报缺注释输出、无作者注释不报、残留注释不误判、跳过范围终点、已注释不报、只管 Y、报告含覆盖率、覆盖率排除系统软元件。

### 边界

- `R17` 只判输出点。输入点没注释同样影响 IO 表，但输入点通常比输出点多、报出来更长，这轮只挑最要紧的一半。
- 覆盖率是「有注释的软元件数 / 作者软元件数」，不区分注释质量（「Y0」写个「输出」也算有注释）。
- 不做「注释与方向矛盾」的检查（比如 X 点注释叫「指示灯」）——命名不规范会成片误报，宁可漏报。
- IO 表仍按地址序，没按功能区块分组。

## [1.41.0] — 2026-11-27

### 先试了两条深挖的路，都堵死了

**① `.w3pa` 的参数值。** 1.40.0 之后 `.w3pa` 是「有戏的线」——里面扫到过 `AnalogInput`/`HighSpeedIO`/`InputAnswerTime`/`DEVSTORE` 这些参数项名，而联网核实「参数设置记录」确实是交付文档的必备项。

这轮把结构解出来了：

```
record := len:u32  type:u32  body(len-8 字节)
```

`b080aa257b3c8be5.w3pa` 是 11 条记录，类型码 `0x0c1c`–`0x0c2d`，只有 `0x0c2d`（108 字节）含明文 `DEVSTORE`。body 头部是 `[u32 version][u32 flags][u32 count]`，后面是 `[u32 len][len 字节]` 字段序列。

**结构清楚了，值解不出来。** 80 字节那批记录 body 里全是 `0`/`1`/`-1`，分不清哪个字段是值、哪个是 UI 元数据；要确认「`0x0c20` 是哪个参数、值怎么编码」必须在 GX Works3 里改参数存盘对比字节——**硬约束是不启动 GX Works3 UI**。没有对照样本，硬猜只会造出一张错表。**主动放弃，不猜。**

**② 程序名。** 找到一条真线索：`ConvertData/Progress.txt` 是明文日志，直接写着程序名——

```
程序(三角函数)检查中...
程序(ProgPou)检查中...
```

全库探了一遍：**21/23 工程名字数等于程序数**，2 个不等的差异总是「程序数 > 名字数」（多的是 FUN/FB 里的 POU）。内容也能对上：`F_SIN`/`F_COS`/`F_TAN` 那个就是 `三角函数`。

**但缺最后一环：哈希 id ↔ 数字 id。** 程序 id 是 `6c725fd5bf21234b`，`PouLinkOrder.info` 用的是 `14461392885839930783`。试了 6 种哈希（MD5/SHA1/SHA256/SHA512/blake2b/blake2s 的前 8、后 8、反转）对 `Program.qpg`/`Pcode`/`.info`/`.bin` 全算了一遍，**没有命中**——程序 id 是内部对象 id，不对外暴露。按顺序配对能凑出来，但万一顺序不对就把程序名张冠李戴了，**比不显示更糟**。也放弃。

### 转向：补「最后一公里」

两条深挖都堵死，回头看 1.38.0 的 `--report` 产的是 Markdown，而联网核实的一句话点破了问题：

> IO 表是交付文档里用得最多的部分，没有之一。

实际工作格式是 **Excel**，不是 Markdown。甲方拿到 `.md` 还得自己转，转的时候表格边框、列宽全丢。

### 新增 `--csv <目录>`

| 文件 | 列 |
| --- | --- |
| `{工程名}_IO分配表.csv` | 地址 / 信号名称 / 方向 / 用法 / **备注** |
| `{工程名}_软元件清单.csv` | 地址 / 信号名称 / **类型** / 用法 / 备注 |
| `{工程名}_审查发现.csv` | 级别 / 编号 / 程序 / 说明 / 证据 |

**备注列自动挂该点相关的审查发现**，交付时就是「这个点要注意什么」，不用回头翻发现清单。实测 `三菱简易投币机`：

```
M0,出货标志,内部继电器,触点×1 驱动×3 复位×1,R03 M0（出货标志）被 SET 了 3 次——…
```

IO 表那 11 行备注全空——这工程只有 `M0` 有问题，不涉及 X/Y。**空不是 bug。**

`--all --csv <目录>` 每工程一套，实测 23 工程写出 **69 个文件**。

### 两个编码坑（都是实测）

**① 必须带 BOM。** Excel 双击打开 UTF-8 无 BOM 的 CSV，中文全乱码——不是文件坏了，是 Excel 默认按本地代码页（简体中文是 GBK）解释。用 `encoding="utf-8-sig"`。

**② 行尾必须 `\r\n`。** `csv.writer` 默认 `\n`，部分 Excel 版本会把整个文件挤成一行。显式 `lineterminator="\r\n"`，配合 `open(..., newline="")` 防二次转换。

两个都不用装第三方库。

### 一个匹配坑

备注列要按软元件名挂发现，第一版想用 `if device in message`——**不行**：`"Y10 被 2 条指令驱动"` 里也含 `Y1`。改成词边界：

```python
re.compile(r"(?<![A-Za-z0-9])" + re.escape(device) + r"(?![0-9])")
```

左边挡字母数字、右边只挡数字。右边不挡字母是有意的——`SY1` 不是合法软元件名，挡字母反而会漏掉合法的 `M1`/`D1`。

### 回归

343 → **353**（+10，`ReviewProgramTests` 现 112 项）。覆盖：IO 表表头/只含 X Y/方向列、软元件表排除 IO/类型列、发现表表头与内容、备注精确匹配（`Y1` 不命中 `Y10`/`SY1`）、BOM + CRLF、行数返回、三文件产出。

### 边界

- 只导 CSV，不导 `.xlsx`——写 xlsx 要第三方库，不为一个导出格式引依赖。
- 备注列只挂审查发现，不挂跨程序引用（哪个程序用了这个点）。
- IO 表仍是地址序，没按功能区块分组——区块划分需要人工判断。
- 程序名仍只有哈希 id。

## [1.40.0] — 2026-11-27

### 接着上一版的边界往下做

1.39.0 边界里写着：「`OUT Y0` 改成 `OUT Y1` 能看出来，但 `K10` 改成 `K20` 看不出来——同一个软元件、同样角色计数。要看到这一层得逐条比指令文本，得先解决『序号位移』。」

先联网确认参照物：GX Works3 自己有「工程校验」做离线对比，但是 GUI、要开软件，结果是「一览表」不告诉你具体哪条指令变了。这块有独立价值。

### 新增 `--diff ... --lines`

```
程序 5118646d758fd3c2 指令差异（1 处）
  @@ 第 9 条 ↔ 第 9 条 @@（改 1 条）
    - MOV K1 D0
    + MOV K5 D0
```

「序号位移」的解法不是自己发明对齐算法，用 `difflib.SequenceMatcher`——它就是最长公共子序列，`get_opcodes()` 直接给出 `equal`/`replace`/`delete`/`insert`。

### 差点毁掉功能的一行默认值

第一版写完看着挺对，然后按老规矩**先探数据**——造 401 条指令的合成序列（300 `LD` + 50 `OUT Y0` + 1 条 `MOV K10 D0` + 50 `OUT Y0`），只改那一条：

| `autojunk` | 报出的差异 |
| --- | --- |
| `True`（默认） | `replace` 51 条：`['MOV K10 D0', 'OUT Y0', …共 51 条]` → `['MOV K20 D0', 'OUT Y0', …共 51 条]` |
| `False` | `replace` 1 条：`['MOV K10 D0']` → `['MOV K20 D0']` |

**默认值把后面 50 条 `OUT Y0` 全算进「改变」里了。** 原因：autojunk 启发式会把「出现频率超 1% 且序列长度超 200」的元素当噪声忽略——这是为**文本 diff** 设计的（大文件里空行、`}` 不该参与对齐），但 PLC 程序里 `OUT`/`LD`/`AND` 出现极多，正好命中。

这个坑很隐蔽：小样本（十几条）测不出来，序列超 200 条且高频指令占比超 1% 才触发。真实程序动辄几百条，一定踩。

修法就一个参数：`SequenceMatcher(None, a, b, autojunk=False)`。

### 对齐效果：插入不再污染后面

删掉 `三菱简易投币机.gx3` 里 `pos` 居中的那个块（16 条，不是末尾）：

```
程序 5118646d758fd3c2 指令差异（1 处）
  @@ 第 16 条 @@（删 16 条）
    - LD SM8000
    - MPS
    - AND X0
    …
```

**只有 1 处**。按序号对齐的话会是「第 16 条到第 35 条每条都改了」。

### 顺带发现：MIL 的 `data` 有两份冗余数据

改 `data` 前半的扁平流（`MOV:K_1:D` → `MOV:K_5:D`），文件确实变了，但**指令文本没变**、diff 报「没有差别」。说明 `zip_mil()` 读的是后半的 `ms{el=[mc{...}]}` 结构描述，扁平流不参与渲染。要改常量得改 `ms{}` 里的 `c{s=#:v=1:si=s}`。

### 命名：`--deep` → `--lines`

第一版叫 `--deep`，写 README 时发现同一份 README 里 `check_mitsubishi_tools.py --deep` 已是「全表扫 CLSID」，同名不同义会误导。改成 `--lines`。

### 输出控制

- 单处差异超 8 条 → 只列前 8 条 + `…共 N 条`
- 总处数超 20 → 只列前 20 处 + `…还有 N 处未显示`

### 回归

328 → **343**（+15，`ReviewProgramTests` 现 102 项）。覆盖：insert/delete/replace 三种、同序列无差异、插入不污染后续、**autojunk 关闭的精确性 + 默认值会过报的反证**、格式化输出、两种截断、快照 `with_texts`、无原文时跳过指令对比、有原文时产出 hunks、指令段排在审查段之后。

全库 23 工程 `--lines` 自比 **23/23 无差异**（对齐是确定性的）。

### 边界

- 只在**同一程序 id** 内对齐；程序改名/复制成新 id 后不做跨 id 的指令对比。
- 不对齐「梯级结构」——`FEND`/`P`/`SRET` 只是普通指令参与 LCS，不做结构感知对齐。
- 不比软元件注释的变化（改注释不改指令，diff 看不出来）。
- LCS 最坏 O(n·m)。702 条指令全库无压力，单程序上万条会慢，没做优化。

## [1.39.0] — 2026-11-27

### 这轮干了什么

按惯例先联网找方向。两条线索都指向同一个需求：**版本对比**——「编译旧版本导出交叉引用表作基准，编译新版本生成当前表，用对比工具分析新增/删除」。这是交付/运维的刚需：改了一版程序，怎么知道动了哪些软元件。

顺手探的两个方向都否掉了：

| 方向 | 结论 |
| --- | --- |
| 跨程序双线圈（同一输出在两个程序里 OUT） | 联网确认是真隐患，但**全库 5 个多程序工程零命中**——这些工程是「主程序 + 几个功能块」，互相不共享软元件 |
| `R07` 跨程序误报（A 读 B 写是正常传值） | 实测同样**零命中** |

零命中不代表检查没用，但这轮优先做**有真实数据能验证**的东西。

### 新增 `--diff <旧.gx3> <新.gx3>`

```
工程对比  三菱简易投币机.gx3 → 三菱练习2.gx3

  程序    1 → 1
  指令    51 → 53（+2）
  梯级    4 → 7（+3）
  软元件   17 → 22（+5）
  审查    警告 1 → 1

程序变化
  + 07c1bd4be5dcec8c  53 条指令 ｜ 7 个梯级（新增程序）
  - 5118646d758fd3c2  原 51 条指令 ｜ 4 个梯级（程序已删除）

软元件变化
  + X5   复位按钮   触点×1
  - Y5   鲜果汁出货  原 触点×1 驱动×1
  ~ Y0   阀门A     触点×1 驱动×1 复位×1 → 驱动×1 复位×1

审查结果变化
  +    [警告] R03 M1被 SET 了 2 次——重复置位通常意味着漏了 RST 或梯级抄重
  -    [警告] R03 M0（出货标志）被 SET 了 3 次——重复置位通常意味着漏了 RST 或梯级抄重
```

### 写代码之前先验了一条

**程序 id 稳不稳。** 如果 id 是按内容哈希算的，改一条指令 id 就变，diff 会把「改了 3 条」报成「删一个程序、加一个程序」，整套功能没意义。

做法：复制工程到 `%TEMP%`，从 `_MilDB.db` 删掉 `pos` 最大的那行（`END` 块），存回 ZIP 再读：

```
删除前: 5118646d758fd3c2
删除后: 5118646d758fd3c2   ← 没变
```

**id 是稳定的**，所以「同一程序改了几条指令」认得出来。这条不先验，写完才发现会变就全得推翻。

### 快照只比聚合量，不比指令原文

第一版想过逐条比指令文本。**不能这么做**——插一条指令后面全位移：

```
旧: LD X0 / OUT Y0 / LD X1 / OUT Y1
新: LD X0 / OUT Y0 / NOP    / LD X1 / OUT Y1
```

按序号比会报「第 3 条 `LD X1` → `NOP`」「第 4 条 `OUT Y1` → `LD X1`」，全是假的。真实变化只有「多了一条 `NOP`」。

所以快照只存三层：程序（指令数/梯级数）、软元件（角色计数）、发现（`(level, code, message)`）。软元件跨程序合并后再比，和清单/统计同一口径，`RST Y0 Y100` 的范围终点不产生假差异。

### 一个渲染坑：注释要按方向取

「删除的软元件」那行想显示注释，自然会写 `comments.get(device)`。但只有一份注释表——传新版的话，已删除的软元件在新版里没注释，全打成 `-`，看着像「旧版也没写」。

改成两张表都传、按方向取。修之前 `- Y5  -`、`- D0  -`、`- D1  -`；修之后 `- Y5  鲜果汁出货`、`- D0  模式选择`、`- D1  投币次数`。

### 退出码：有差异不是失败

有差异时仍返回 0。diff 的语义是「报告差异」，差异是正常输出。只有读不到（工程不存在 → 2、容器异常 → 3）才算失败。想拿 diff 做 CI 门禁应解析 `--json` 的 `diff` 字段，而不是靠退出码。

### 回归

313 → **328**（+15，全在 `ReviewProgramTests`，现 87 项）。覆盖：同快照无差异、程序增删改、软元件增删改、跨程序合并不误报、按前缀顺序+编号排序、发现增删、重复发现计数、快照跳过范围终点、`_delta` 三种格式、无差异文案、删除软元件用旧注释、`+`/`-` 标记。

### 边界

- **只比聚合量，不比指令内容**。`OUT Y0` 改 `OUT Y1` 看得出来（软元件变了），但 `K10` 改 `K20` 看不出来——同一软元件、同样角色计数。要看到这层得逐条比文本，先得解决「序号位移」（按梯级内相对位置对齐），这轮没做。
- 程序增删按 id 判，id 稳定是 1 个样本的实测结论，换 GX Works3 大版本要重新验。
- 不比参数/模块配置变化（`UnitConfig.dat` 层面）。
- 不产 Markdown 版 diff，只有终端与 `--json`。

## [1.38.0] — 2026-11-27

### 这轮干了什么

前面几十版一直在解格式：能读指令、能读注释、能读型号、能切梯级、能跑 16 项检查。但这些都是散在五个命令里的能力，**甲方要的不是命令，是文档**。

先联网核实 PLC 工程的交付文档构成，结论很直接：最核心的是 **IO 分配表**（信号名称 / 设备代号 / PLC 地址 / 信号类型 / 方向 / 备注），设计阶段理清硬件资源匹配、施工阶段作接线依据、运维阶段作故障定位索引。

关键一条：**「信号名称」就是软元件注释**，不是变量表里的标签名。注释在 1.34.0 就通了，标签表反而没用（`LabelData.db` 全库 23 个工程只有 7 个有分配、最多 21 条）。

所以这版不挖新格式，**把攒下的能力拼成交付物**。

### 新增 `--devices`：软元件清单

```
软元件清单 三菱简易投币机.gx3 ｜ FX5U-32MR/ES ｜ 程序 1 个 ｜ 软元件 17 个
  X（输入）              5 个
    X0         一元投币口                触点×1
    Y0         矿泉水指示灯               触点×1 驱动×1 复位×1
  M（内部继电器）           1 个
    M0         出货标志                 触点×1 驱动×3 复位×1
```

按 `X/DX/Y/DY/M/L/B/F/V/S/SM/SD/SB/SW/T/C/D/W/R/ZR/Z/ST/LT/LC` 固定顺序分组，组内按**编号**排序（`X0` `X2` `X11`，字典序会把 `X11` 排到 `X2` 前面），长前缀优先匹配（`SM8000` 归 `SM` 不归 `S`）。

### 新增 `--report`：Markdown 体检报告

四段，顺序有讲究：

| 段 | 内容 | 为什么在这个位置 |
| --- | --- | --- |
| 一、IO 分配表 | `地址｜信号名称｜方向｜用法` | 交付物主体，必须第一 |
| 二、内部软元件清单 | 按组列出 M/D/T/C 等 | 辅助信息 |
| 三、审查发现 | 表格 + 逐条证据 | 质量证明 |
| 四、程序结构 | 主程序 / 各子程序 / 梯级数 | 背景 |

把审查发现排前面，报告读起来就像「错误清单」，不像「交付文档」。`--all --root <目录> --report <输出目录>` 每工程写一份，实测 23 工程写出 23 份。

### 两条口径修正（差点把数字搞错）

**① 范围终点不是点位。** 第一版数出 19 个软元件，但工程只有 5 入 6 出。查下去是 `RST Y0 Y100` 的 `Y100`（区间终点，复位整个 Y 区）和 `RST M0 M100` 的 `M100` 被当成真实点位了。判据：角色集合**只有**「范围」就整条跳过。19 → 17。

顺带一致性问题：审查头也打软元件数，只在清单里滤掉会变成「头 19、清单 17」，读的人会怀疑有 bug。抽出 `count_real_devices(xref)`，让头、清单、报告三处共用。

**② 同名软元件跨程序按地址合并。** `X0` 在 3 个程序里用到是一行、角色计数累加（`触点×3`），不是列三遍。

### 回归

300 → **313**（+13，全部落在 `ReviewProgramTests`，现 72 项）。新增覆盖：长前缀优先、分组顺序、跳过范围终点、`count_real_devices` 排除范围终点、跨程序合并、按编号排序、`_role_summary` 固定顺序、注释显示、报告段序、证据表格、干净时提示、`|` 转义。

### 边界

- 报告只写 Markdown，不产 `.xlsx`/`.docx`——不为排版引依赖。
- IO 分配表只列 X/Y；扩展模块的 IO 未验证（`ParameterUnit` 多模块渲染仍未验证）。
- 注释缺失时「信号名称」列是 `-`，不做推断。**注释写得糙，这张表就是废的**，这不是工具能补的。
- `_Project.txc`、`*.qpg`、`*.pcode`、`.w3pa`、`UNIT.PRM` 仍未解。

## [1.37.0] — 2026-11-27

### 这轮干了什么

从 1.31.0 起，「参数 / 模块配置读不到」一直是写在边界里的老账：`_Project.txc` 加密、`*.qpg` 和 `*.pcode` 是私有二进制。这轮翻容器条目时注意到一个从没打开过的 **`UnitConfig.dat`**（81920 字节）——

**它是 SQLite。**

```
SQLite format 3\x00...
```

### 能读到什么

37 张表。挑出有用的几张，读出的是：

```
模块配置 三菱简易投币机.gx3 ｜ FX5_CONFIGNAME
  CPU   FX5U-32MR/ES ｜ 可编程控制器CPU(FX5U) ｜ 32 点（16 入 / 16 出）｜ 单元版本 1.3
  系列  FX5U ｜ 通信 IF FXV_Series ｜ 厂商码 17
  电源  DC5V 900 mA ｜ DC24V 400 mA ｜ DC24V(2) 480 mA
  单元  1 个（`ParameterUnit` 里 `UnitType != 0` 的行）
        type=147 ｜ 起始 IO - ｜ 32 点（16 入 / 16 出）
```

关键差别：**`Config.xml` 只给系列 `FX5U`，`UnitConfig.dat` 给到订货号 `FX5U-32MR/ES`**。以前想知道具体型号只能开 GX Works3 看。

| 表 | 给什么 |
| --- | --- |
| `Object` | `ObjectName` = `FX5U-32MR/ES` |
| `PropertyProfile` | 类别、IO 点数、单元版本、厂商码、通信 IF |
| `PropertyProfileFXV` | 子系列、输入/输出点数、DC5V/24V 容量与消耗 |
| `ParameterUnit` | 每个单元的起始 IO 与 IO 分配 |
| `UnitConfigInfo` | 配置名（`FX5_CONFIGNAME`） |

### 两个渲染坑

**`ParameterUnit` 里 `UnitType=0` 是空槽位**。这个工程有 3 行，只有 1 行 `UnitType=147`（CPU 本体），另 2 行是空槽。不滤掉的话「单元数」会按槽位数算成 3。

**CPU 本体的 `StartIO` 是 `0xFFFF`**（65535），意思是「没有起始 IO 地址」——直接打成 `起始 IO 65535` 会让人以为地址就是 65535。渲染成 `-`。

### 顺手解锁一项检查：`R16`

有了 IO 点数，「地址超出物理点数」终于能判了——这是以前明确写在边界里的「不做范围校验」。

但**先探数据才敢写**，结果救了一次：

全库有 9 个工程出现 `RST Y0 Y100`。按「超出 16 点输出」报警，这 9 处全是误报——`Y100` 是**范围终点**（复位整个 Y 区），不是「用了第 65 个输出」。而三菱的 X/Y **设备范围远大于物理点数**，`Y20` 这个设备本来就存在，只是没接线。

所以 `R16` 定为**提示**（不是错误），且只看驱动指令：

```
[提示] R16 Y20 超出 CPU 的 16 点输出（FX5U-32MR/ES）——该点没有物理端子，
       若靠扩展模块/远程 IO 驱动请确认，否则是编号写错
```

X/Y 编号是**八进制**：`Y17` 是第 16 点（八进制 15），`Y20` 才是第 17 点（八进制 16）。含 8/9 的编号不是合法八进制，不在「超范围」里猜。

### 实测

全库 23 工程**全部是 `FX5U-32MR/ES`**、32 点（16 入 / 16 出）、单元版本 1.3、只有 CPU 一个单元（无扩展模块）。所以：

- 多模块的渲染**未验证**，只按表结构如实返回
- `R16` 全库零命中（所有驱动都在 16 点内），靠 7 项合成测试覆盖

审查仍是 **0 错误 / 6 警告 / 11 提示**。`--list`、`--program` 头部、审查头现在都打完整型号而不是只打系列。

### 回归与发布

288 → **300 项**（+12 模块配置与 R16 测试），全绿；golden 17 OK；evals 30/30；十项自检 PASS（含 `--zip`）。

## [1.36.0] — 2026-11-27

### 这轮干了什么

1.33.0 起审查一直有**两个层级**：指令级（`OUT Y0` 在哪条）和程序级（整个程序有没有 `END`）。中间缺了**梯级**——梯形图的真正逻辑单位。

没有梯级，「栈指令配不配对」根本判不了：`MPS` 在第 5 条、`MPP` 在第 40 条，按程序整体数一数正好抵消，可它们中间隔着三条梯级。

### 梯级怎么切

三菱的每个梯级以 `LD` 家族开头，栈指令 `MPS`/`MRD`/`MPP` **只在梯级内使用**。按这个切，全库 29 程序 702 条指令切出 **133 个梯级**，平均 5.3 条/梯级，每个梯级栈深度都归零——规则站得住。

**容器的 MIL 块边界不是梯级边界**。实测块大小是 5/10/16 条，那是存储分块；按块读程序，逻辑被切在奇怪的地方。`--rungs` 改成按梯级显示：

```
  -- 梯级 3 ｜ 3 条
      4  LD        X1
      5  CALL      P1
      6  FEND
  -- 梯级 4 ｜ 4 条
      7  P         0
      8  LD        SM8013  ; 1秒时钟
      9  OUT       Y1
     10  SRET
```

两个细节：`P 0`/`I 2` 标号**开新梯级**（它是后面那段代码的名字），紧跟的 `LD` 不再二次切分；`FEND`/`END`/`SRET`/`IRET` 是终结符、留在前一梯级——这样 `LD … OUT … SRET` 才读成一条完整梯级。

### 三项新检查

| 码 | 判据 | 级别 |
| --- | --- | --- |
| `R13` | 栈指令在梯级内不配对（空栈读/弹=错误，`MPS` 没闭合=警告） | 错误/警告 |
| `R14` | 整条梯级只有触点、没有输出——什么也不做 | 警告 |
| `R15` | 同一条串联链上同一软元件既常开又常闭——恒为假 | 警告 |

`R13` 分两级的理由：**空栈是结构上不可能成立的写法**（`MRD` 前面没 `MPS` 就是错），而「`MPS` 没闭合」有可能是我梯级切分没切对，留一点余地。

`R15` **只判纯串联链**：`LD X0` + `ANI X0` 串联恒假，这个能证明。遇到 `OR`（并联）/`MPS`（分支点）/`ANB`（块与）就断开重算——跨分支的布尔矛盾不判，那要真做布尔化简，猜错就会成片误报。

### 实测：133 个梯级零误报

全库仍是 **0 错误 / 6 警告 / 11 提示**，与 1.35.0 完全一致。教学程序写得规整，三项新检查一个都没命中——所以靠 15 项合成测试覆盖，包括「`MPS` 在梯级 1、`MPP` 在梯级 2 要报两次而不是互相抵消」这种按程序整体数会漏掉的情况。

审查头多打梯级数：

```
程序 389c0f1321cbd36a ｜ 73 条指令 ｜ 8 个梯级 ｜ 21 个软元件 ｜ 来源 MilDB ｜ 警告 2  提示 3
```

### 回归与发布

273 → **288 项**（+15 梯级结构测试），全绿；golden 17 OK；evals 30/30；十项自检 PASS（含 `--zip`）。

## [1.35.0] — 2026-11-27

### 这轮干了什么

上一轮把指令表读成了可读文档，这一轮补上**结构**——从「这条指令是什么」到「这段代码在哪个子程序里、有没有被调用」。

起因是 1.33.0 就记下的一个缺口：审查把整个程序当成一条扁平的指令流，`P0` 里 `OUT Y0` 和 `P1` 里 `OUT Y0` 会被报成双线圈，可它们可能压根不会在同一个扫描里执行。

### 联网核实：子程序的三条硬规则

动手前先把规则查清楚，避免按印象写：

1. **子程序写在 `FEND` 之后、`END` 之前**，以 `P`（子程序）或 `I`（中断）标号开头，以 `SRET` / `IRET` 结尾。缺返回时执行到段尾会**继续往下走**，串到下一个子程序里。
2. **`CALL` 与 `CJ` 不能共用同一标号**——`P` 指针是同一套编号空间。
3. **`FEND` 之前的 `P` 是 `CJ` 的跳转标号，不是子程序。**

第 3 条直接否掉了我原本想加的检查项。原计划是「`P` 标号出现在 `FEND` 之前就报错」，但那样**所有带 `CJ` 的程序都会误报**——跳转标号本来就该写在主程序区里。静态分析分不清用户是想写子程序还是想写跳转，所以这条检查**不做**，改成按位置把 `P` 分类：`FEND` 之后记 `sub`，之前记 `jump`，只在 `CALL` 指向 `jump` 时才报「那是跳转标号，`CALL` 用不了」。

### 两个格式陷阱

**`P 0` 的 `text` 是 `"P0"`**（标签不带空格），而 `CALL P0` 带前缀。按文本切会得到助记符 `"P0"`、操作数空——结构判断全错。第一次跑就是这么翻车的：`P 0` 被当成游离代码，`CALL P0` 报「找不到标号」。改成走 `mnemonic`/`operands` 字段（`kind=pointer`）才对。

**操作数格式不一致**：`CALL P0` 的操作数是 `P0`，标签 `P 0` 的操作数是 `0`。比对前必须归一成数字，否则永远匹配不上。

### 五项新检查

| 码 | 判据 | 级别 |
| --- | --- | --- |
| `R08` | `CALL` 找不到对应标号（分「压根没有」/「标号在 `FEND` 前是跳转标号」两种） | 错误 |
| `R09` | `P` 标号重复定义（`CALL` 只跳第一个，其余永不执行） | 错误 |
| `R10` | 子程序缺 `SRET` / 中断缺 `IRET`，或返回指令用错 | 警告 |
| `R11` | `FEND` 之后有不属于任何标号的游离代码（永不执行） | 警告 |
| `R12` | 子程序没被任何 `CALL` 调用（死代码） | 提示 |

`R12` 顺带补上 `R06` 的一个**已知漏报**：死代码里的 `OUT Y2` 看起来像「已驱动」，`R06` 就不会报「Y2 读了没人写」。所以 `R12` 直接点名其中永不执行的软元件。

### 双线圈：标位置，但不下结论

`R02`/`R03`/`R05` 的证据改成带位置（`P0 第 6 条 OUT`）。跨子程序的双线圈会补一句：

> 若这几个子程序互斥调用则可接受，静态判不了

**级别没有下调**。曾经想过「跨子程序降成提示」，但主程序里 `OUT Y0` 两次和 `P0`/`P1` 各一次是完全不同的问题，静态分析判不了互斥——**降级等于把真问题静音**，比误报更糟。标出位置让用户自己判断。

### 实测：新检查零误报

全库 23 工程仍是 **0 错误 / 6 警告 / 11 提示**，与 1.34.0 完全一致。6 个带子程序的工程结构全对：

```
子程序.gx3        主程序 6 条 ｜ 子程序 2 个（P0 P1）  调用：P0✓ P1✓
三菱运料系统.gx3   主程序 65 条 ｜ 子程序 1 个（I2）
三菱高速脉冲-单轴  主程序 24 条 ｜ 子程序 2 个（P0 P1）  调用：P0✓ P1✓
```

`三菱运料系统` 的 `I 2` + `IRET` 是中断子程序，被正确识别成 `isr` 段而不是普通子程序——这条以前完全看不见。

### 回归与发布

256 → **273 项**（+17 子程序分区测试），全绿；golden 17 OK；evals 30/30；十项自检 PASS（含 `--zip`）。

## [1.34.0] — 2026-11-27

### 这轮干了什么

上一轮做出了「看得出的问题」，但发现读起来还是干巴巴的：

```
LD  SM8002
AND X1
MOV K1 D0
```

这行代码是「一秒时钟 / 矿泉水选择 / 模式选择」，还是「某个中间量 / 某个寄存器」？**光看指令表看不出来。**

这轮把容器里一直没挖的一张表挖出来了：**软元件注释**。

### 发现：`{哈希}_DC.db` 就是注释表

翻容器条目清单时注意到一个 397 KB 的 `b36a12f57e13a9ab_DC.db`，之前一直跳过了。打开是两张表：

```sql
DEVICE_DATA (SEQ, DevCode, ExtCode, ExtNo, IsLocal, DevNoHigh, DevNoLow, BitNo)
COMMENT_DATA(SEQ, DeviceSEQ, CmtNo, CmtData, DelFlag)
```

`三菱简易投币机` 里 2935 行注释。`DevCode` 是容器内部的设备类型编码，**没有公开文档**，只能靠内容反推。

### 反推 `DevCode`：只认能验证的

用两条独立证据交叉确认，最后只收录七个：

| DevCode | 前缀 | 依据 |
| --- | --- | --- |
| `2` | SM | `SM8000=始终ON`、`SM8002=RUN后1次扫描ON`、`SM8013=1秒时钟` —— 三条全对 |
| `33` | SD | `SD0=最新错误代码`，且 2085 条正好是 FX5U 的 SD 注释集 |
| `16` | X | `AND X1 → MOV K1 D0`（模式 1）对上注释「矿泉水选择」 |
| `17` | Y | `D0=1` 时 `OUT Y0` 对上「矿泉水指示灯」 |
| `1` | M | `M0` 对上「出货标志」，程序里 `RST M0 M100` / `LDI M0` |
| `32` | D | `D0` 对上「模式选择」、`D1` 对上「投币次数」 |
| `101` | P | `P0`/`P1` 对上「手动程序/自动程序」 |

**其余编码一律不猜**：不认识的 `DevCode` 记进 `comment_unknown`，在报告里显式提示「注释可能不全」。宁缺毋滥——猜错一个编码，`X0` 就会顶着别人的注释出现，比没有注释糟得多。

三个字段的坑：

- `CmtNo` 是**注释列号**（GX 有 16 列）。同一软元件可能有多列，**优先第 7 列**（GX 默认显示的那列），否则取列号最小的。
- `DelFlag` 非空的注释是已删除的，必须跳过。
- `BitNo` 非零是**位注释**（如 `SD1400.1`），拼成 `设备号.位`。

### 效果：指令表变成可读文档

`--program` 默认在行尾挂注释：

```
LD  SM8002  ; RUN后1次扫描ON
AND X1      ; 矿泉水选择
MOV K1 D0   ; 模式选择
AND>= D1 K2 ; 投币次数
OUT Y0      ; 矿泉水指示灯
```

注释只挂在**第一个**软元件操作数上——一条指令通常只有一个关键元件，全挂上去会让行尾挤成一团。`--no-comments` 可关。

### 审查发现也带注释

`review_program.py` 的措辞从设备号升级成设备号+注释：

| 之前 | 现在 |
| --- | --- |
| `M0被 SET 了 3 次` | `M0（出货标志）被 SET 了 3 次` |
| `6 个中间软元件被当触点读…M23 M25 M26 M7 M8` | `…M2（轴1回原点完成位） M23 M25（轴3点动反转） M26（轴3点动正转）…` |

没有注释时退回纯设备名，**不留空括号**。`--device` 交叉引用也在头部显示注释。

### 实测：注释覆盖率

全库 306 个程序用到的软元件里，139 个有注释（**45.4%**）。但分布很不均：

| 类型 | 覆盖率 | 工程 |
| --- | --- | --- |
| 作者写了注释 | **84–86%** | `三菱简易投币机` 84.2%、`练习1` 85.7%、`模拟量输入` 83.3% |
| 只写了少量 | 47–60% | `三菱练习2` 50.0%、`三菱运料系统` 47.6%、`高速计数器` 60.0% |
| 完全没写 | 8–25% | `三菱顺序控制` 8.3%、`三菱主控嵌套` 14.3%、`通信` 20.0% |

没写注释的工程只剩系统 SM/SD 注释——这也解释了为什么 `三菱顺序控制` 只有 8.3%：它的程序里全是 `S0`/`M0`/`X0` 这类用户软元件，作者一个注释都没加。

### 回归

248 → **256 项**，新增 8 项：注释读取、未知编码不猜、已删除注释跳过、第 7 列优先、位注释后缀、`report` 挂注释、发现带注释、无注释时不留空括号。

### 边界

- `DevCode` 只收录 7 个验证过的；L/B/F/V/S/T/C/W/R/ZR/ST/LT/LC 等**尚未验证**，遇到会提示而不是猜。
- 注释是**工程里存的**，不是从程序语义推出来的；作者没写就没有。
- 只读 `CmtNo=7` 优先，多列注释的完整语义（16 列各有用途）没有展开。
- 第 7 层（仿真读值）与第 8 层（真机）按用户要求继续搁置。

## [1.33.0] — 2026-11-27

### 这轮干了什么

前三轮一直在解决「读不出来」：MCP → XML → 容器。到 1.32.0，三条通道都能读了，全库 702 条指令零告警、与官方 XML 对账 28 一致。

**但「读出来」不等于「看得出问题」。** 这轮换了问法：拿到一份别人写的梯形图，怎么判断它有没有坑？

新增 `scripts/review_program.py`——建在离线容器通道上的静态审查，**不编译、不连接 PLC、不启动 GX Works3**。

### 先找方向：工业界的口径

联网核实后定了两条口径，直接决定了分级设计：

1. **双线圈是「能编译、能下载、也能运行」的**，不是错误。危险在于**输出以「最下面的线圈」为准**（扫描从上往下），前面的被静默覆盖。所以它是「警告」，不是「错误」——把它报成 error 会让人以为程序下不进去。
2. **`SET` 默认算双线圈检查对象**，GX Works3 可以在「工具→选项→程序检查」里关掉。而 **SFC 里 `SET S0` 多次是正常结构**（由 `STL`/`RETSTL` 负责复位），不抑制就会刷一片假问题。

### 检查项

| 代码 | 级别 | 判据 |
| --- | --- | --- |
| R01 | 警告 | 既没有 `END` 指令也没有 `end` 块 |
| R02 | 警告 | 双线圈：同一软元件被 ≥2 条含 `OUT`/`PLS`/`PLF`/`ALT` 的指令驱动 |
| R03 | 警告 | 同一软元件被 `SET` ≥2 次 |
| R04 | 提示 | `SET` 了但全程序没有 `RST` |
| R05 | 警告 | 同一软元件既 `OUT` 又 `SET`（语义不同，置位会被下一梯级清掉） |
| R06 | **错误** | 输出软元件被当触点读，但没有任何指令驱动它 |
| R07 | 提示 | 中间软元件（M/L/B）被当触点读但本程序从不驱动（按程序聚合） |

**R06 是唯一报「错误」的**：读了 Y 却没人写，读到的是外部写入值或恒定状态，逻辑几乎肯定不对。

### 误报抑制（这轮一半的工作量在这里）

| 情况 | 不抑制的后果 | 处理 |
| --- | --- | --- |
| SFC 里 `SET S0` 多次、无 `RST` | `三菱顺序控制` 直接刷 3 条假问题 | 有 `STL` 的程序里 `S` 不判 R02/R03/R04/R07 |
| `OUT Y0` + `RST Y0` | 把正常复位当成双线圈 | `RST`/`ZRST` 记「复位」，不进驱动表 |
| `RST M0 M100` | `M100` 被当成「读了没人写」 | 后续操作数记「范围」，既不算触点也不算复位 |
| `X`/`SM`/`SD` | 每个输入点都报「读了没人写」 | 输入类软元件不参与读写失衡判定 |
| `ORB`/`ANB` | 栈指令被当成 `OR`/`AND` 触点，去读一个不存在的软元件 | 触点正则写成 `(?:LD|AN|OR)(?:D)?(?:[IPFE])?(?:[=<>]=?)?`，`B` 不在后缀表里 |

**触点正则里的 `AN(?:D)?` 是个坑**：三菱的常闭触点是 **`ANI`**（`AN`+`I`），不是 `ANDI`。按 `AND` 打头会把**所有常闭触点漏掉**，读写分析整体失真。

### 实测：全库 23 工程

**错误 0 ｜ 警告 6 ｜ 提示 11**，零假阳性到目前确认。

| 工程 | 发现 | 核对 |
| --- | --- | --- |
| `顺序喷泉比较` | R02 `Y1` 双线圈（第 27、35 条 `OUT`） | 与既有记录一致 |
| `三菱简易投币机` | R03 `M0` 被 `SET` 3 次（第 40/44/48 条） | 交叉引用核对 |
| `投币系统` | R03 `M0` 被 `SET` 3 次 | 交叉引用核对 |
| `三菱运料系统` | R03 `Y2` 3 次、`Y3` 2 次；R04 `M1`/`Y2` | `Y2` 每次 `SET` 后跟一条 `HSCR`，三轴独立 |
| `三菱练习2` | R03 `M1` 2 次 | 交叉引用核对 |
| `三菱高速脉冲` 系列 | R04 `M1`/`M9`/`M18`；R07 聚合 | 教学例程，M0–M8 是手动条件 |

### 顺手纠正了第三方工具的两处误报

既有账本记录第三方 `gx3-mcp` 的 `revisar_ld` 报「`通信.gx3` 与 `高速计数器.gx3` 的 Y0 只读未写」。这轮用交叉引用逐条核对：

```
通信.gx3        ADPRW K1 H1 K0 K8 Y0 M3      ← Y0 是 Modbus 读的目标缓冲
高速计数器.gx3   HSCS K3000 K1 Y0 / HSCR K5000 K1 Y0   ← Y0 是高速计数比较输出
```

两处 Y0 都是**功能指令自己驱动的**，第三方启发式只看「有没有 `OUT Y0`」，把功能指令的目标操作数当成了「没被驱动」。**这是误报，不是缺陷。**

这条也定下了本脚本的口径：**不猜参数位次**。除了触点类与驱动类，其余指令（`MOV`/`ADD`/`ADPRW`/`HSCR`…）的操作数只记「引用」，不判读写——猜错就会把「范围终点」「目标缓冲」当成「读取」，产生成片误报。

### 交叉引用 `--device`

排错时最常用的是「这个软元件到底谁读谁写」：

```
程序 5118646d758fd3c2
  第   3 条  复位     RST M0 M100
  第   6 条  触点     LDI M0
  第  40 条  驱动     SET M0
  第  44 条  驱动     SET M0
  第  48 条  驱动     SET M0
合计 5 处引用
```

角色分四类：`触点`（读）、`驱动`（写）、`复位`、`范围`（范围终点）、`引用`（其余指令的操作数）。

### 回归

230 → **248 项**，新增 `ReviewProgramTests` 18 项：双线圈带位置、双线圈是警告不是错误、重复 `SET` 归 R03、SFC 抑制、`SET` 无 `RST`、范围复位不算无复位、`OUT`/`SET` 混用、输出只读未驱动是错误、有驱动时不报、R07 按程序聚合、SFC 下 R07 抑制、栈指令不是触点、比较触点算触点、输入软元件不报、`END` 空块也算、缺 `END` 要报、交叉引用角色与位置、退出码阈值。

### 边界（明确不做）

- **不是 GX Works3「程序检查」的复刻**。它知道每条指令的参数个数、软元件范围、机型限制；本脚本只看得到指令文本，所以**不做范围/机型校验**（`D1000` 超没超、`T0` 设定值合不合法，一概不判）。
- **只看单个程序**。`M0` 由别的程序写、由 HMI 写，容器判不了——所以 R07 只报提示，不报警告。
- **不同 `CALL` 子程序里同元件各一次**是合法的，当前**没有区分**（未做子程序作用域）。
- `--source ld` 的网格通道也能审，但拓扑是简化规则，复杂块组以 MIL 为准。
- 第 7 层（仿真读值）与第 8 层（真机）按用户要求继续搁置。

## [1.32.0] — 2026-11-27

### 这轮干了什么

1.31.0 把第三条通道（读 `.gx3` 容器）立起来了，但只是「能读出指令」。这轮补三件事：**证明它真的是零依赖**、**把最后一块解不出来的结构解出来**、**和官方 XML 逐程序对账**。

一句话结果：**对账从「15 一致 / 11 部分一致 / 1 不同 / 2 比不了」改善到「28 一致 / 0 不同 / 1 比不了」**，全库 702 条指令零对齐告警。

### 零依赖：CPU 型号不用 DLL 也能读

以前拿 CPU 型号只有一条路：`GXW3Call.GetPlcTypeString`，要 32 位宿主 + 三菱 DLL。但容器里的 **`Config.xml` 是明文 XML**：

```xml
<Config Unit="FX5U" UnitId="528" />
```

新增 `Container.meta()`，全库 23 工程一次读完，**全是 `FX5U` / `UnitId 528`**。这条把「离线」从「能读指令」扩到「能读工程元数据」——判机型、选指令集不再需要开 GX Works3。

### FB 调用块：`fbcs{...}` 按引脚展开

`blocktype=4` 的 FB 调用块在容器里是 `fbcs{fb=fb{dn=#:in=#:bd=#}:ig=[…]:og=[…]}`，`dn`/`in`/`bd` 全是 `#` 占位符。以前 `_find_brace(data,"fg")` 会先找到 `ig` 里那个小电路的网格，**把「输入引脚的电路」当成程序正文**，输出这种东西：

```
LD 二元一次方程_1        ← 实例名被当成触点
1  EN
E_2n c0
```

现在按 `ig`/`og` 两组展开，每组 = 一小块电路 + 一个值绑定：

```
OUT 二元一次方程_1.EN
LD  SM8000
MOV D0 二元一次方程_1.输入X      ← ig：值流进 FB
FBCALL 二元一次方程 (二元一次方程_1)
LD  二元一次方程_1.ENO
MOV 二元一次方程_1.输出Y D2      ← og：值流出 FB
```

与 XML 侧 `FBCALL 二元一次方程 (二元一次方程_1)` + 引脚表完全对应。两个要点：

- **引脚 token 在电路之前**。不先消费掉，线圈头 `c` 会被当成引脚名。
- **格子按声明顺序消费，不能按 `pos` 排序**。线圈在网格里排在触点右边（`pos=1,0` / `pos=0,0`），但 token 流里线圈在前。

FB 名字另有一条路：`funcs{fun=fun{dn=#:bd=#}}` 只有占位符，但同一个块的**平铺流第一个 token 就是字面名**（`三角函数`）。MIL 侧只有 `_pouid/14211346457642883974`，两边按出现顺序配对。

### 网格通道补齐三处（都是被真实工程逼出来的）

| 缺口 | 症状 | 修法 |
| --- | --- | --- |
| `I{b=实例:m=成员}` 没按两 token 消费 | `LD 实例` + `成员` 拆成两条 | 与 MIL 通道同款处理，拼成 `实例.成员` |
| 比较触点运算符在头部 | 输出 `LD`，运算符丢了 | 网格头部直接是 `<=`（MIL 是 `LE`），加 `_COMPARE_OPERATORS` 反向判定 |
| `E_2n` 浮点标记没认 | `E3` 变成 `K1077936128` | 标记比 `vt` 权威：同一个 `Ar32` 既可能是整数寄存器也可能是实数比较 |

### 显示映射：容器写法 ≠ GX 显示

| 容器 | GX Works3 | 说明 |
| --- | --- | --- |
| `SfcS0` | `S0` | SFC 步进继电器 |
| `STLRET` | `RETSTL` | 两个词顺序相反 |

这是全库对账里最后一个「软元件不同」，改完归零。

### 跨通道对账 `--compare-xml`

只比**软元件引用多重集**，不比助记符：MIL 写 `DIV`/`MOV`，XML 写 `DEDIV`/`EMOV`（MIL 操作数带显式类型，XML 把类型编进助记符）。三态判定：`软元件一致` / `软元件部分一致` / `软元件不同`，外加 `比不了`。

配对用**全局按分数降序贪心**，不是按程序顺序各取最近：`起保停` 全是变量、一条软元件都没有，按顺序贪心会把它配给 `三角函数`，把真正对应的一对挤掉。

### 全库结果

| 判定 | 1.31.0 起点 | 1.32.0 |
| --- | --- | --- |
| 软元件一致 | 15 | **28** |
| 软元件部分一致 | 11 | 0 |
| 软元件不同 | 1 | **0** |
| 比不了 | 2 | **1** |

唯一剩下的「比不了」是 `三菱子程序调用-FUN` 里的 `起保停`——纯变量程序，一条软元件都没有，**在软元件轴上本来就无可比**，这是正确判定而不是缺陷。

### 回归

219 → **230 项**，新增 11 项：SFC 显示映射 ×2、`H_` 常量 ×1、X/Y 十六进制地址 ×1、`Ar32` 不是浮点 ×1、CPU 型号离线读 ×1、FB 字面名 ×1、FB 调用块引脚展开 ×2、`E_2n` 标记优先 ×1、网格比较触点 ×1。

### 边界（仍然没做到的）

- `_Project.txc`、`*.qpg`、`*.pcode` 没碰 → 参数、模块配置、编译状态仍读不到。
- `fbcs` 的引脚**值绑定**已展开，但 `ig`/`og` 里电路的多行拓扑仍是简化规则，未与 ASCII 引擎逐条对账。
- ST 块只报「有正文」，不解析语法。
- 第 7 层（仿真读值）与第 8 层（真机）按用户要求继续搁置。

## [1.31.0] — 2026-11-27

### 这轮干了什么

前几轮一直绕着两条通道转（MCP 的 ASCII、官方导出的 XML），两条都有硬前提：MCP 靠第三方工具、XML 靠 GX Works3 + 32 位宿主 + `GXW3Call.dll`。这轮换了个问法——**GX Works3 自己把程序存在哪儿？**

答案：**`.gx3` 文件本身就是 ZIP**（文件头 `PK\x03\x04`）。里面每个程序一个 **SQLite** 库。于是多了一条**完全离线、不需要任何三菱软件**的第三条通道，新增 `scripts/gx3_container.py`。

全库 23 工程 **29 程序 698 条指令全部解出，零对齐告警**。

### 容器里有什么

| 条目 | 内容 |
| --- | --- |
| `{程序id}_LDDB.db` | 梯形图网格（SQLite，`LadderBlocks` 表） |
| `{程序id}_MilDB.db` | 指令表侧（SQLite，`MIL` 表） |
| `LabelData.db` | 变量/标签表（SQLite） |
| `_Project.txc`、`*.qpg`、`*.pcode` | 加密/私有二进制，不碰 |
| `.h/e/.t/…` | 内嵌一个 git 仓库骨架 |

**`{程序id}` 与 MCP `listar_programas` 返回的 id 完全一致**（如 `60112a778927b369`），所以是能与既有通道对账的独立来源，不是另一套编号。

### 为什么 MIL 比 ASCII 逆向省事

`MIL` 表的 `mc` 里带 `lt=l/o/a`——**直接就是 load/or/and**；`MPS`/`MRD`/`MPP`/`ORB`/`ANB` 是**显式 token**。所以拓扑**完全不用推**。§二十九 为了从 ASCII 里补出三种支路画法花了一整版，这里直接读到。

### 与校准真值对账

**① 喷泉比较 R2 的块组**（§二十九 的难点）：

```
LD<= T0 K50 / LD> T0 K150 / AND<= T0 K220 / ORB / ANB / OUT Y0
```

逐条一致，包括 `ORB`/`ANB` 位置。

**② 投币机 R4**：19 条、3 个 `OUT`、3 个 `SET`，全对。

**③ 起保停**：`LD FUN启动1 / OR FUN输出1 / ANI FUN停止1 / OUT FUN输出1`，变量名全部解析。

**④ ProgPou（MCP 整段渲染不出来的那个）**：12 条完整读出——`LD SM8000 / OUT EN / OUT ENO / LD EN / MOV D0 角度 / FUNCALL …`。

### 五个必须处理的细节（每个都曾让整块错位）

1. **`mc` 有两层 `as`**：外层是参数、内层是类型。按「找第一个 `as=[`」会拿到类型表，症状是 `LD SM` 丢编号、常量全变 `K0`。
2. **常量类型按 `as` 位置取**：`c{v=40490FDC}` 是 IEEE754 float32 → `E3.141593`；取错就把 π 显示成 `K1078530012`。
3. **FB 调用块前面多三个 token**（`1:BOOL:NO`）。硬编码从 0 开始整块错三位，症状是 `LD OUT8000`。改成按「恰好消费干净 + 不像指令的地方最少」自动试偏移。
4. **语句尾部挂 `<注释>:s`**，不跳掉会把中文注释当助记符。
5. **比较触点的运算符在头部**：`LE`+`lt=a` → `AND<=`。只按 `lt` 输出会得到 `LD T0 K50`，把比较关系整个丢掉。

### 三条通道现在的分工

| | MCP（ASCII） | XML（官方导出） | **离线容器** |
| --- | --- | --- | --- |
| 前提 | 第三方工具 | GX Works3 + DLL | **无** |
| 含 `FUNCALL` 的程序 | 整段占位符 | 有 | **有** |
| 拓扑 | 要逆向三种画法 | 现成 | **现成（`lt` + `ORB`/`ANB`）** |
| 速度 | 秒级/程序 | 9.3 秒/工程 | **毫秒级** |

### 回归

新增 `Gx3ContainerTests` 13 项，回归 **206 → 219**。

### 边界（必须说清）

- **这是逆向结果，不是官方支持**。三菱没有公开 `.gx3` 格式文档；换 GX Works3 大版本要重新核对 `blocktype`/`op`/`lt` 的取值。
- **`_Project.txc`、`*.qpg`、`*.pcode` 没碰**，所以参数、模块配置、编译状态仍读不到。
- ST 块只报「有正文」，不解析 ST 语法；`funcs{...}` 的 FB 引脚绑定没展开（只报 `_pouid`）。
- `--source ld` 的拓扑是简化规则，复杂块组以 `--source mil` 为准。
- 第 7 层（仿真读值）未完成，第 8 层（真机）未触及。

## [1.30.0] — 2026-11-27

### 这轮干了什么

前两轮一直在提高**单通道**的覆盖率（MCP 的 ASCII 逆向从 97% 到 100%）。这轮换问题：**两个通道的盲区不是同一个**，任何单通道都读不全。新增 `scripts/read_project.py` 做双通道融合，按 POU 合并两侧结果，**每条指令标出来源**。全库 23 工程 29 个 POU 全部读到。

### 为什么必须融合（两个通道各缺一块，且缺的不是同一块）

| 工程 / POU | MCP 侧 | XML 侧 |
| --- | --- | --- |
| `三菱子程序调用-FUN` / `ProgPou` | 整段 `(bloque 'funcs' sin decodificar)`，20 条一条不给 | 完整 |
| `三菱子程序调用-FUN` / `起保停` | 4 条（梯形图能读） | `<bodyMLD />` 空 |
| `三菱FB` / `ProgPou` | 4 行，`FBCALL` 块不展开 | 14 行，含 4 个引脚绑定 |

**结论：没有单一通道能读全 29 个 POU。** 单看 MCP 会漏掉整个含 `FUNCALL` 的程序；单看 XML 会漏掉 `起保停` 的函数体。

### 来源标签（这是本版的核心产出）

合并结果里每一条指令都带一个来源标签，事后能分清「哪条是两侧校准过的」「哪条只有单边证据」：

| 标签 | 含义 |
| --- | --- |
| `双通道一致` | 两侧序列完全相同，最硬的证据 |
| `一致（MCP 缺指针标号）` | 剔除 `P0`/`P1` 这类渲染成注释的标号后一致 |
| `仅 XML` | MCP 侧整段未渲染 |
| `仅 MCP` | XML 侧正文为空 |
| `以 XML 为准` | 两侧都有内容但条数不同，取 XML（含操作数的完整形式） |
| `两侧不同` | 同条数但内容不一致，逐条列出差异 |

**不标来源的合并结果是不能用的**——它把校准过的和推断出来的混在一张表里，事后无法区分。这是坑 050。

### 全库结果

| 来源 | POU 数 |
| --- | ---: |
| 双通道一致 | 19 |
| 一致（MCP 缺指针标号） | 5 |
| 以 XML 为准 | 3 |
| 仅 XML | 1 |
| 仅 MCP | 1 |
| **合计** | **29** |

**23 工程 / 29 POU 全部读到，没有一个 POU 是「两个通道都空」。** 单边证据只有 2 个 POU（`起保停` 仅 MCP、`ProgPou` 仅 XML），其余 27 个都有两侧或多条内容可比。

### 三个实现细节

1. **比对用归一值，展示用原始值**。融合时为了比会把浮点压到 6 位有效数字、剔掉指针标号；第一版顺手拿归一结果输出，`三角函数` 就显示成 `E3.14159`（真值 `E3.141593`）。两份数据在合并时就分开存（坑 051）。
2. **引脚绑定不当指令**。`FBCALL` 的引脚渲染成 `└ 引脚 EN IN:BOOL`，用 `_PIN_RE` 单独识别，头部写「N 条指令 + M 个引脚绑定」，不混进指令计数。
3. **`align_pous` 一级锚点必须剔指针标号**。ASCII 把 `P0`/`P1` 渲染成 POU 标题注释，同一个 POU 在两侧各被数成一个独立程序，`三菱子程序` 被报成「仅 XML 1 + 仅 MCP 1」两组假缺口，POU 合计虚高到 34；剔完是 29（坑 052）。

### 回归

新增 `ReadProjectTests` 6 项：双通道一致 / MCP 未渲染时取 XML / XML 空正文时取 MCP / 指针标号不算通道缺口 / 浮点精度在展示里保留 / 引脚行不当指令。回归 **200 → 206**。

### 仍然没验证的

- 4 个功能指令差异全是 FB 体（`EMOV`/`DEADD`/`FUNCALL`），只有 XML 一个来源。
- `ProgPou` 整段被渲染成占位符，MCP 一条指令都不给。
- 第 7 层（仿真读值）未完成，第 8 层（真机）未触及。

## [1.29.0] — 2026-11-27

### 这轮干了什么

上一轮把逆向覆盖率推到 99%，只剩 1 条：`三菱子程序调用-FUN` 的 R1，首元素 `[FUN启动1]`。这轮把它拿下来——**梯级逆向 174/175 → 175/175（100%）**。同时确认 `起保停` 已被变量名锚点定名（3/3），只是 MCP 有 4 条、XML 侧 0 条，属「通道丢内容」而非「序列不同」。

**但这条与前 174 条性质不同：它没有该 POU 的直接真值，是映射规则外推。** 下面写清依据链和为什么拿不到真值。

### 检索依据

按提示查了三菱官网、e-learning、论坛与日文关键词（`ラベル接点 命令語`、`ラベル オペランド`），**仍未找到「标签触点 → 助记符」的一手说明**：

- 三菱官网 e-learning 只有课程目录，没有命令语对照表。
- 日文检索返回的是 FB 库手册 PDF 与产品页，没有「ラベル接点」的指令表写法。
- 三菱 FAQ 站没有命中相关条目。

所以结论仍然来自本机证据，但**证据类型从「真值校准」降级为「同类证据推断」**——这一点必须写清楚，不能混为一谈。

### 这三个名字是什么

`起保停` 是 `pouType="function"`，`<inputVars>` 里三个 `<variable name="FUN启动1">`、`FUN停止1`、`FUN输出1`，类型都是 `<BOOL />`。所以 `[FUN启动1]` 是**函数的 BOOL 输入变量当触点用**——和 `[X0]` 同一种东西，只是操作数从软元件换成变量名。

`[/FUN停止1]` 带 `/`，照旧常闭；`[FUN输出1]` 在第 2 行支路左侧，照旧 `OR`。整条是标准自锁：

```
LD FUN启动1 / OR FUN输出1 / ANI FUN停止1 / OUT FUN输出1
```

### 为什么拿不到直接真值（三条路都试了）

| 尝试 | 结果 |
| --- | --- |
| `ExportUsedDeviceAndLabel`（槽 95） | 只导出**软元件**（`SM8000`/`D0`/`D2`/`D4`/`D6` 共 6 条），不含标签；`起保停` 一条记录都没有 |
| 扫全库 XML 找 `pouType="function"` | 只有 2 个：`起保停`（0 条）、`三角函数`（6 条，全是 `DEDIV`/`DEMUL`/`DSIN`，触点只有 `LD SM8000`） |
| 重导该工程 XML | `<bodyMLD />` 就是空的，`rc=6401` |

注意：同一工程里 `三角函数`（也是 `function`）有 6 条正文——所以「XML 有正文」不是按 POU 类型决定的，只能逐 POU 数。

### 依据链（三条同类证据）

| 证据 | 说明 |
| --- | --- |
| 全库 XML 有 **12 处 `LD TRUE`** | `LD` 接**非软元件**操作数（常量）合法且实际存在，助记符不变 |
| `LDE<= 二元一次方程_1.X的平方加X的3 E3` | 触点类指令接**变量名**操作数，不需要转义或特殊写法 |
| `[X0]`→`LD X0`、`(Y0)`→`OUT Y0` 的 1:1 映射 | ASCII 与指令表是同一份数据的两种渲染，形状相同就映射到同一家族 |

三条合起来，`LD FUN启动1` 是唯一自洽的映射；语义上也是标准自锁电路。**但它是推断，不是校准。**

### 判据与守卫

**单 token、无点、非全大写助记符、非数字开头** → 标签/变量触点。

- 带点的一律排除（`三角函数.EN` 是 FB 引脚）；
- 全大写两字母以上归助记符（`EN`/`RET`/`EI`）；
- 数字开头是常量。

`/` 前缀照旧映射成 `variant="I"`（`ANI`）。

### 顺带确认：`起保停` 定名成功

`align_pous` 的二级锚点（接口变量名全部命中）把 `26913247`（4 条）定名为 `起保停`，3/3、唯一最高。它「定名但比不了」——MCP 4 条 / XML 0 条，是**通道丢内容**，不是序列不同。`60112a77`（整段占位符）仍无法定名、`ProgPou`（18 条）仍没被对上，两者是同一个 POU 的两面。

### 全库结果

| 指标 | 1.28.0 | 1.29.0 |
| --- | ---: | ---: |
| 功能指令集合一致 | 19 / 23 | 19 / 23 |
| 逐条序列可比工程 | 19 | 19 |
| 其中逐条完全一致 | 19 | 19 |
| 逐条序列「不同」 | 0 | 0 |
| 逐 POU 定名并比对 | 10 | 10（6 一致 / 4 比不了） |
| 梯级可逆向 | 174 / 175（99%） | **175 / 175（100%）** |

### 改动清单

- `scripts/ld_to_instructions.py`：`classify()` 末尾新增标签/变量触点分支（单 token、无点、非全大写、非数字开头），`/` 前缀映射成 `ANI`。
- `evals/test_mitsubishi_mcp_cli.py`：新增 2 项（标签触点走 `LD` 家族 4 条、带点的是 FB 引脚不是触点）。回归 **198 → 200**。
- `references/pitfalls.md`：新增坑 048（把变量名触点当认不出）、049（以为函数体一定在 XML 里）。
- `references/evidence-ledger.md`：新增 §三十（三条取真值路径都失败、依据链、判据守卫、定名确认）。
- `SKILL.md`：版本 1.29.0，脚本说明改「支持标签/变量触点 + 100%」，回归项数同步。

### 边界（这轮没解决的，写清楚）

- **`起保停` 那 4 条是全库唯一一处「推断而非校准」**。前 174 条都有 XML 逐条真值，这 1 条没有。
- **4 个功能指令差异全是 FB 体**（`EMOV`/`DEADD`/`FUNCALL`），只有 XML 一个来源。
- **主链是触点、支路是功能指令**的混排顺序未校准（反方向有真值），报 unsupported。
- **`ProgPou` 整段未渲染**（`(bloque 'funcs' sin decodificar)`），MCP 一条指令都不给，无法定名也无法比对。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.28.0] — 2026-11-27

### 这轮干了什么

上一轮把「逐 POU 对齐」做完，边界里剩下的最大一条是「5 条梯级逆向不出来」。这轮把其中 4 条拿下来——**不是补规则，是发现三种支路画法只认了两种**。梯级可逆向 **170/175（97%）→ 174/175（99%）**，逐条序列可比工程 **15 → 19、19 个全部一致**，「不同」保持 0。

### 检索依据

联网检索**没有找到「ASCII 画法 → 助记符」的一手资料**，这一点如实记下：

- 三菱官方手册不公开 ASCII 梯形图渲染规则，中/日文检索返回的全是软件操作教程与产品页。
- 三菱教学资料里只有概念级对照：`ANB` = 块与（两个并联块串联）、`ORB` = 块或（两个串联块并联）。这与实测方向一致，但**没有给出 ASCII 里怎么画**。
- 唯一沾边的是 CSDN 一篇讲「梯形图本质是 DAG」的文章，说明线性数组存不下分支信息——但那是通用讨论，没有三菱方言的具体规则。

所以**本轮每条结论都来自本机真值反推**（`三菱简易投币机` R4 的 19 条、`三菱顺序喷泉比较` R2 的 30 条、`三菱运料系统` R4 的 9 条）。检索的作用是确认「没有现成答案」。

### 核心发现一：ASCII 会把整行 `+` 右偏 5 列

把失败梯级的每个 `+` 和每个元素的区间打出来，问题一眼可见：

```
三菱简易投币机 R4
行0 plus [19, 34, 49]
行4 plus [39, 54]        ← 第 2/3 个分支点整行右偏 5
```

`三菱顺序喷泉比较` R2 一模一样（36 vs 41）。所以「一个分支点」物理上是两列，`_branch_columns` 数出 5 个列，后面全乱。

处理方式选最保守的：**只挪 `+` 这一个字符**（目标位改 `+`、原位改 `-`），元素区间一个字节不动。容差取 5 有依据——扫全库 19 条多列梯级，相邻分支点间距实测是 15/16/22/23/24/25/31/33/45/96，**最小值 15**，3 倍余量。另加偏移上限：偏超 5 列不挪，否则会把相距很远的两条支路硬拽到一起。

### 核心发现二：三种画法，三种助记符

| 画法 | ASCII 特征 | 助记符 | 真值 |
| --- | --- | --- | --- |
| 并联触点 | 支路在 `+` **左侧** | `OR` 到前缀 | `三菱练习1` R1 |
| 独立回路 | 支路在 `+` **右侧** | `MPS`/`MRD`/`MPP` | `三菱运料系统` R4 |
| **块组** | 更右列的 `+` **右边没有元素** | `LD` + `ORB` + `ANB` | `三菱顺序喷泉比较` R2 |

第三种是这轮补的。真值 `LD<= T0 K50 / LD> T0 K150 / AND<= T0 K220 / ORB / ANB / OUT Y0`：块首 `LD`、块内 `AND`、块间 `ORB`、整体 `ANB` 串到主链。

**这是本轮唯一一次「假成功」，也是这轮最重要的教训**：按 MPS 支路解会输出 `AND<= T0 K50 / OUT Y0 / MRD / AND> T0 K150 …`——每一条都是合法助记符、语法全对、语义全错，而且**不报错**。发现后先改回 `unsupported`，拿到完整 30 条真值再实现。

判据是硬的：**某行在更右列画 `+`、且那个 `+` 右边什么都没有 → 它是块组非首块**。有这种行，本列那些「右边界之后还有输出」的行才是块组首行；没有这种行就是普通 MPS 支路（`三菱简易投币机` R4 第 2 层就是后者，同样有 `(Y3)`/`(Y4)`/`(Y5)` 在右边界之后，但一个非首块都没有）。

### 核心发现三：支路可以跨行

`三菱简易投币机` R4 第 3 层四行四个 `+`，真值只有**两条**支路——`OUT Y3`+`SET M0` 算一条。判据：某行在那一列画 `+` 但**本列右侧没有元素** → 续行，并进上一条支路。不合并会多出 3 条空支路，`MPS`/`MRD`/`MPP` 位置全错。

另补一条：**只在更右列画 `+`、本列不占位的行，层级上属于前面那条支路**。`三菱运料系统` R4 的第 4 行（`+-[DHSCR K20000 K1 Y2]-`）就是这样——不归进去递归时整行丢掉（第一版丢了 `DHSCR`，回归测试抓到的）。

### 核心发现四：恢复指令挂在支路之前

上一轮把 `MPS`/`MRD`/`MPP` 挂在支路**之后**，等价于「下一条之前」，**除了最后一条**——它没有「下一个」。`三菱顺序喷泉比较` R2 的最后一个块组前是 `MPP`，按「之后」会输出到 `END` 前一位。

统一改成挂在**需要它的那条支路之前**：第一条发 `MPS`；其余发 `MRD`，只有「最后一条且也是最后一条支路」用 `MPP`；若最后一条需要栈的支路后面还有支路，`MPP` 挂在那条支路之前。三种形态各有真值。

### 核心发现五：并联触点右侧还有分支点时不能摊平

上一轮直接报 unsupported。`三菱简易投币机` R4 证明可解：各支路左侧照旧 `OR`；**主支路到下一个分支点之前**是**公共后缀**（所有 OR 支路汇合后都要过，例如 `ANI T0`）；再往右交给递归。摊平会把第 2/3 层重复算进第 1 层。递归时必须**只把这一支路的行**交给下一层，传整段会重复展开 N 次。

### 全库结果

| 指标 | 1.27.0 | 1.28.0 |
| --- | ---: | ---: |
| 功能指令集合一致 | 19 / 23 | 19 / 23 |
| 逐条序列可比工程 | 15 | **19** |
| 其中逐条完全一致 | 15 | **19** |
| 逐条序列「不同」 | 0 | **0** |
| 逐 POU 定名并比对 | 10 | 10（6 一致 / 4 比不了） |
| 梯级可逆向 | 170 / 175（97%） | **174 / 175（99%）** |

### 改动清单

- `scripts/ld_to_instructions.py`：
  - 新增 `_BRANCH_TOLERANCE = 5`、`_snap_columns()`；`_branch_columns()` 改为按容差聚类。
  - 新增 `_emit_block_group()`（块组 `LD`/`ORB`/`ANB`）。
  - `_emit_group()` 改为按「支路组」处理：续行合并、只在更右列画 `+` 的行归入前一组的、块组识别、递归只传本支路的行、恢复指令移到支路之前。
  - `_or_branches()` 去掉「嵌套不支持」守卫，改为「公共后缀 + 递归」。
  - `rung_to_instructions()` 先 `_snap_columns` 再判断。
  - `rungs_from_text()` 的每条梯级多返回 `lines`（报错时能直接打现场）。
  - 新增 `_BASIC_INSTRUCTIONS` 与混排守卫（主链是触点、支路是功能指令 → 报错）。
- `evals/test_mitsubishi_mcp_cli.py`：新增 3 项（三层分支+跨行 19 条、块组 30 条、偏位超容差报错）；修正 2 项名不副实的测试。回归 **195 → 198**。
- `references/pitfalls.md`：新增坑 044（`+` 右偏 5 列）、045（支路跨行）、046（块组当 MPS 支路 = 假成功）、047（恢复指令挂在支路之前）。
- `references/evidence-ledger.md`：新增 §二十九（列坐标实测、三种画法对照表、块组判据、跨行判据、恢复指令位置、全库结果）。
- `SKILL.md`：版本 1.28.0，脚本说明重写（三种画法、容差归位、99%），回归项数同步。

### 边界（这轮没解决的，写清楚）

- **标签触点仍逆向不出**（`[FUN启动1]` 这种以变量名当操作数）。唯一带这种画法的 POU（`起保停`）**XML 正文是空的**，没有真值校准助记符，不实现。剩下那 1 条就是它。
- **主链是触点、支路是功能指令**的混排顺序未校准（反方向有真值，正方向没有），报 unsupported。
- **4 个功能指令差异全是 FB 体**（`EMOV`/`DEADD`/`FUNCALL`），只有 XML 一个来源。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.27.0] — 2026-11-27

### 这轮干了什么

上一轮把逆向覆盖率推到 97%，边界里最大的一条是「**逐 POU 无法对齐**」：`listar_programas` 只给不透明哈希 id + 语言类型，5 个多 POU 工程整份退出逐条比对。这轮把这条边界拆了——**先证伪「按位置对齐」这个显然的假设，再改用按内容对齐**，逐 POU 定名并比对 **0 → 10 个**，逐条序列可比工程 **14 → 15、15 个全部一致**，「不同」保持 0。

### 检索依据

联网检索**没有找到可用的一手资料**，这一点如实记下：

- 三菱官方 Open Interface 手册不公开 `GetPOUNames` 返回的顺序与 `listar_programas` 程序 id 之间的对应关系；中/日文检索（`GetPOUNames`、`POU 名 プログラム 一覧`）返回的全是软件安装教程与产品页。
- PLCopen / IEC 61131-3 侧只有一条可用的概念对照：POU 是工程的最小组织单位，FB 调用在 XML 里展开成 `FBCALL` + 接口变量绑定（CODESYS 的 PLCopenXML 导入文档同理）。这条只能解释「为什么两边条数差十几倍」，不能提供对齐方法。
- 所以**本轮的每一条结论都来自本机实测**，不引用二手推断。检索的作用是确认「没有现成答案」，不是找依据。

### 核心发现一：三个通道三种顺序，位置锚点根本不存在

同一个工程 `三菱子程序调用-FUN`：

| 来源 | 顺序 |
| --- | --- |
| XML 文件（`<pou>` 出现顺序） | `起保停` / `三角函数` / `ProgPou` |
| `GetPOUNames(type=0)`（vtable 槽 60） | `ProgPou` / `起保停` / `三角函数` |
| `listar_programas`（按内容判定） | `起保停` 的体 / `ProgPou` / `三角函数` |

**没有任何两个一致。** `GetPOUNames` 确实有中文名（`ProgPou`/`起保停`/`三角函数` 解码正确），但拿不到它跟程序 id 的对应关系；哈希 id 在 `.gx3` 原始字节里搜得到，但 `.gx3` 是 ZIP、id 落在压缩流内部，周围没有可读上下文。

上一轮我一度以为「MCP 顺序 == `GetPOUNames` 顺序」，**本轮被内容证据证伪**（`起保停` 的体在第一位，而 `GetPOUNames` 第一位是 `ProgPou`）。

### 核心发现二：只能按内容对齐，两级锚点

| 级别 | 判据 | 用在哪 |
| --- | --- | --- |
| 一级 | **指令序列完全相等**且候选唯一 | 绝大多数情况。硬证据：能唯一相等就一定是同一个 POU |
| 二级 | **接口变量名命中**且得分唯一最高 | MCP 逆向不出、或 XML 正文丢了的时候 |

二级锚点用 `_boundary_re` 卡标识符边界（`FUN启动1` 不会命中 `FUN启动10`），门槛**分档**：

- 普通程序要求**全部**变量命中（1.0）——命中一半就认，误配的代价是把两个不同 POU 的序列拿来比，凭空报「不同」；
- 含 FB 实例调用的程序（文本里有 `instancia`）放宽到 **0.5**——这类程序本来就「比不了」，定错名字不会产生假的「不同」，而定对名字能把「无法定名」变成「是哪个 POU」。实测 `我的程序/二元一次方程` 的 `ProgPou` 声明 2 个变量、MCP 只看得见 1 个，1.0 的门槛会白丢这个 POU。

定不下来的**如实报「无法定名」**，不按数量排除、不猜。

### 核心发现三：三个新坑（都写进 `pitfalls.md`）

1. **`ExportProjectXml` 返回码非 0 不等于整份失败**。`三菱子程序调用-FUN` 导出 `rc=6401`，但 3 个 POU 里 2 个有正文——`起保停` 的 `<bodyMLD />` 是空的。反过来未转换的工程 `rc=0` 却每个 POU 都空。判据只能是**逐 POU 数正文**。
2. **实数常量精度是渲染差**。XML `DEDIV E3.141593 E180`（7 位有效数字），ASCII 渲染成 `E3.14159`（6 位，`%.6g`）。不归一，`三角函数` 这种用圆周率的 POU 永远差一条——它此前就是被这一条卡住的。
3. **`(bloque 'funcs' sin decodificar)` 是整段未渲染，不是「程序是空的」**。含 `FUNCALL` 块的程序 MCP 只给这一行占位符，18 条指令一条不给。所以「MCP 看不见 FB 体」要拆开说：**函数体本身能读**（`三角函数` 6 条、`起保停` 的梯形图都在），读不到的是**含 `FUNCALL` 块的那个程序整段**。

### 方法论修正：空对空不算「一致」

`起保停` 那对是「MCP 逆向不出（0 条）+ XML 正文为空（0 条）」，两边相等是巧合。第一版据此报了「逐条一致」，第二版又因为「一边空一边有内容」把 `三菱FB` 和 `三角函数` 两个工程报成「序列不同」——**两次都是错的方向**。最终改成三态：

- `True` 一致：全部对上且逐条相等，无遗留；
- `False` 不同：至少一对逐条不同；
- `None` 比不了：定名了但内容不可比（FB 调用 / 一侧为空 / 逆向不出），或还有 POU 没对上。

「一边空一边有内容」单独报成「**通道丢内容**」，不报「不同」。`sequence_ok` 的三态直接决定工程级统计口径，不能含糊。

### 全库结果

| 指标 | 1.26.0 | 1.27.0 |
| --- | ---: | ---: |
| 功能指令集合一致 | 19 / 23 | 19 / 23 |
| 逐条序列可比工程 | 14 | **15** |
| 其中逐条完全一致 | 14 | **15** |
| 逐条序列「不同」 | 0 | **0** |
| 逐 POU 定名并比对 | 0 | **10**（6 一致 / 4 定名但比不了） |
| 程序无法定名 | — | 1 |
| POU 没被对上 | — | 1 |
| 梯级可逆向 | 170 / 175（97%） | 170 / 175（97%） |

5 个多 POU 工程：`高速计数器` **两个 POU 都逐条一致**（工程级判「一致」）；`三菱FB`、`我的程序/二元一次方程`、`我的程序/三角函数` 各有一个函数体 POU 逐条一致、主程序因 FB 调用「比不了」；`三菱子程序调用-FUN` 的 `三角函数` 逐条一致、`起保停` 比不了（XML 丢了正文）、`ProgPou` 无法定名（整段未渲染）。

### 改动清单

- `scripts/plcopen_xml.py`：新增 `parse_plcopen_pous()`（按 `<pou` 位置切分，给名字/类型/指令/正文是否为空/接口变量名）与 `POU_VARIABLE_PATTERN`。**不用 XML 解析器**：导出文件混着三菱私有 `<addData>` 节点，且 1.2 MB 文件正则切片比建树快两个数量级。
- `scripts/cross_validate_channels.py`：`mcp_side` 增 `programs_detail`（逐程序的正文/梯级/逆向序列/未渲染标记）；`xml_side` 增 `pous`；新增 `align_pous()`（两级锚点）、`has_fb_call()`、`is_undecoded()`、`_short_float()`；`sequence_check()` 改为按内容对齐后逐 POU 三态比对；`normalize_instruction()` 增实数精度归一；输出增逐 POU 明细与「无法定名」原因，汇总增逐 POU 口径。
- `evals/test_mitsubishi_mcp_cli.py`：新增 `PouAlignmentTests` 12 项。回归 **183 → 195**。
- `references/pitfalls.md`：新增坑 039（三通道三顺序）、040（导出返回码非 0）、041（实数精度）、042（整段未渲染）、043（空对空当一致）。
- `references/tool-limitations.md`：`leer_ld` 行更正——「没有 POU 名」已在 1.27.0 绕过，另补「整段未渲染」这一类。
- `references/evidence-ledger.md`：新增 §二十八（三通道三顺序表、两级锚点、门槛分档理由、全库结果、5 个多 POU 工程逐个结果）。
- `SKILL.md`：版本 1.27.0，脚本说明与回归项数同步。

### 边界（这轮没解决的，写清楚）

- **`三菱子程序调用-FUN` 的 `ProgPou` 仍然无法定名**：整段被渲染成 `(bloque 'funcs' sin decodificar)`，没有任何内容可比。按数量排除能推出来，但那是猜，没做。
- **4 个功能指令差异全是 FB 体**（`EMOV`/`DEADD`/`FUNCALL`），只有 XML 一个来源。
- **标签触点仍逆向不出**（`[FUN启动1]` 这种以变量名当操作数的触点）。MCP 里确实有这种画法，但唯一带它的 POU（`起保停`）**XML 正文是空的**，拿不到真值校准助记符——所以不实现，不猜。剩下 5 条逆向不出来的梯级里，1 条就是它。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.26.0] — 2026-11-27

### 这轮干了什么
上一轮把梯级逆向做到 **135/175（77%）**，剩下 40 条大多卡在「多分支点要 MPS/MRD/MPP」。这轮把它推到 **170/175（97%）**：逐条序列可比工程 **9 → 14，14 个全部逐条一致**。顺带揪出**两处跟 `MC` 同性质的提取 bug**——1.24.0 记的「通道看不见比较指令/脉冲触点」，其实是**我们自己的正则漏了**，ASCII 里一直有。

### 检索依据
- 算法方向参考：王炜新、周凯、毛飞龙《基于AOV和广义表的梯形图转指令表的转换算法》，《清华大学学报（自然科学版）》2019, 59(12): 1039-1044，DOI `10.16511/j.cnki.qhdxxb.2019.26.028`。该文的核心是「AOV 图 + 广义表 + 带输出标志位的深度优先搜索」，**重点解决多线圈输出**——正是本轮的痛点。
- 上游仓库仍只有 2026-11-17 一个提交，无新进展。
- 结论不靠论文推，靠 **XML 真值逐条校准**：4 个新导出的工程（`三菱简易投币机`、`三菱练习2`、`三菱运料系统`、`三菱高速脉冲-单轴`），共 246 条指令。

### 关键发现：GX 的栈指令**不是每条支路都发**

这是本轮最重要的规则。教科书式写法是「N 条支路 → MPS / MRD ×(N-2) / MPP」，但 GX 不是这么生成的。真值显示：

```
三菱运料系统 R4：
LD M1 / MPS / ANI T0 / OUT Y0 / MPP / OUT T0 K100 / AND T0 / MPS / MEP / SET Y2 / MPP / DHSCR …
```

`OUT T0 K100` 是**纯输出支路**，夹在 `MPP` 之后、`AND T0` 之前——它根本没进栈。真实规则是：

- 只有「**支路会改掉逻辑结果**」**且**「**后面还有支路**」的支路，才需要在它之后恢复；
- `MPS` 打在**第一条这样的支路之前**，不是整组之前；
- 每个恢复点，最后一次用 `MPP`，之前的用 `MRD`。

「改掉逻辑结果」不只是触点：`MEP`/`MEF`/`INV`/`ANB`/`ORB` 也算。`OUT`/`SET`/`RST`/`MOV`/`DHSCR` 这类只消费结果、不改结果，可以不出栈。

三条独立真值同时印证：`三菱运料系统` R4（单次恢复）、R5（两次恢复 → `MRD`+`MPP`）、`三菱练习2` R6（`RST M4 / MPS / AND M5` —— `MPS` 在纯输出支路**之后**）。

### 第二种画法：并联触点 vs 独立回路

ASCII 里支路画在 `+` **左侧**还是**右侧**，是两种不同语义：

| 画法 | 例子 | 生成 |
| --- | --- | --- |
| 左侧 = 并联触点 | `\|--[Y0]--+` | `OR Y0` 接到前缀 |
| 右侧 = 独立回路 | `+----[OUT T0 K100]--` | `MPS`/`MRD`/`MPP` 包起来 |

上一轮把两者混成一套规则，所以只能支持单分支点。分开之后多级嵌套就能递归处理。

并联触点还有一个反直觉点：**各支路右侧的内容也按行序摊平**，不只是主链后缀。`三菱简易投币机` R1 就是 `LD SM8002 / OR T0 / ZRST M0 M100 / ZRST Y0 Y100 / FMOV K0 D0 K255`。

### 揪出的两个真 bug（跟 `MC` 同性质）

1. **比较指令**：`[>= D1 K2]` 在 ASCII 里一直都在，`RE_INSTR = \[([A-Z][A-Z0-9]{1,7})\s` 只认字母开头，`>`/`<`/`=` 进不来。1.24.0 据此写下「MCP 看不见比较指令，这是通道能力差」——**错的是我们的正则**。
2. **脉冲触点**：`[↑X3]` 同理，`↑` 不在 `[A-Z]` 里。1.24.0 写「ASCII 用符号渲染，方括号里没有助记符」——**方括号里明明有箭头**。
3. 附带：`[ME ]` 被当成 M 软元件（`M` + 十六进制 `E`），跟 `MC` 是同一个坑；它在 XML 里是 `MEP`，已加别名。

修法：两份 `RE_INSTR` 都补比较运算符（含浮点 `E<=`）；新增 `edge_contacts()` 单独提脉冲标记；比对时把 `AND>=`/`LDE<=`/`E<=` 归一成运算符、`LDP`/`ANDP`/`ORP` 归一成 `P`。

**结果：功能指令集合一致数 10 → 19（共 23 个工程）。** 1.24.0 记的 13 个差异里，**9 个是我们自己的漏提**，只有 4 个是真正的通道能力差（全是 FB 体）。

**教训**：这跟 1.23.0 那条「把'我们没做'写成'做不到'」是同一类错误，只是方向反过来——**把「我们没解析」写成「通道没有」**。断言某个通道"看不见"某类指令之前，先去 ASCII 里搜一下它到底在不在。

### 全库结果（23 个工程）

| 指标 | 1.25.0 | 1.26.0 |
| --- | ---: | ---: |
| 功能指令集合一致 | 10 / 23 | **19 / 23** |
| 逐条序列可比工程 | 9 | **14** |
| 其中逐条完全一致 | 9 | **14** |
| 梯级可逆向 | 135 / 175（77%） | **170 / 175（97%）** |

**剩下 5 条逆向不出来的梯级**：

| 条数 | 形态 |
| ---: | --- |
| 4 | 并联触点支路里还套着更右的分支点（`三菱简易投币机` R4、`三菱顺序喷泉比较` R2、`投币系统`、`顺序喷泉比较`） |
| 1 | 分支点前第一个元素是**标签**不是软元件（`[FUN启动1]`） |

那 4 条里至少 2 条的 ASCII 渲染本身就不完整（`三菱简易投币机` R4 的真值有 `OUT T0 K50`，ASCII 里完全没有），所以不硬做是对的。

**剩下 4 个功能指令不一致的工程全是 FB 类**：ASCII 只给 `[FB 名字]`，XML 展开成 `FBCALL` + 体内指令（`EMOV`/`DEADD`）。这是真能力差，不展开函数体就消不掉。

### 改动清单
- `scripts/ld_to_instructions.py`：重写为「并联触点 / 独立回路」双模式 + 递归栈重建；新增比较触点（含浮点 `E<=`）、`ME`→`MEP` 别名、`LOGIC_INSTRUCTIONS` 判定。
- `scripts/scan_instructions.py` + `tests/record_golden_multi.py`：`RE_INSTR` 补比较运算符；新增 `edge_contacts()`（**不放进 `parse_ld` 返回**，否则要重录 6 项 golden）。
- `scripts/cross_validate_channels.py`：新增 `strip_compare_prefix()` / `normalize_functional()`；`mcp_side` 合并脉冲标记；`explain()` 文案更正。
- `references/library-instructions.md`：重生成（比较指令与浮点比较进表）。
- `evals/test_mitsubishi_mcp_cli.py`：逆向测试 12 → 16 项（嵌套栈、触点+指令支路、三支路 MPS/MRD/MPP、比较触点、单列 `+` 拒绝）。回归 **180 → 183**。
- `references/pitfalls.md`：新增坑 036（栈指令不是每条支路都发）、037（并联触点与独立回路两种画法）、038（把「我们没解析」写成「通道没有」）。
- `references/tool-limitations.md`：`leer_ld` 行的「看不见比较指令/脉冲触点」两条**更正**为「能看见，是提取正则曾漏掉」。
- `SKILL.md`：版本 1.26.0；交叉验证与逆向器条目改写。
- `scripts/README.md`、`references/evidence-ledger.md`（新增 §二十七）。

### 边界（这轮没做的事）
- **逐 POU 仍然比不了**（无 POU 名）。14 个多 POU 工程退出逐条比对。
- 97% 不是 100%。剩下 5 条要支持「并联触点 + 右侧子分支」混排，或标签触点。
- **比较指令/脉冲触点现在能交叉验证了**（本轮新增），但 **FB 体内指令仍然只有 XML 一个来源**。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.25.0] — 2026-11-27

### 这轮干了什么
上一轮（1.24.0）写下「逐条指令比对**做不到**」。这轮把它**做到了，但只做到一部分**：写了个逆向器，把 MCP 的 ASCII 梯形图还原成指令表，再与 XML 逐条对账。**全库可比 9 个工程，9 个逐条完全一致，0 个不同**；梯级逆向覆盖率 **135/175（77%）**，剩下 40 条按 7 类形态如实报 unsupported。

### 检索依据
- 上游仓库仍只有 2026-11-17 一个提交，无新进展。
- 本轮同样由上一轮自己留的 TODO 驱动，不由网络驱动。

### 先把上一轮的话更正掉
1.24.0 写的是「逐条指令比对做不到，要解决得让 MCP 侧暴露 POU 名，或把 ASCII 梯形图逆向成指令序列（含 MPS/MRD/MPP 分支重建），是另一个量级的工程」。

**前半句仍然成立**（POU 名确实拿不到），**后半句是我高估了难度**：不需要完整支持 MPS/MRD/MPP，只要**支持单分支点**这一种形态，就能覆盖全库大部分梯级。实测单分支点 + 并联功能指令 + 并联线圈 + 指令-only 梯级这几条规则，就把 77% 的梯级还原出来了。

### 拿三个 XML 真值校准，全部逐条对上

| 工程 | XML 指令数 | 逆向结果 | 梯级 | 结论 |
| --- | ---: | ---: | --- | --- |
| `三菱练习1` | 25 | 25 | 5/5 | 逐条完全一致 |
| `三菱主控嵌套` | 11 | 11 | 7/7 | 逐条完全一致 |
| `高速计数器` | 13 | 13 | 4/4（2 个程序分别 8 + 5） | 按程序逐段完全一致 |

先看样本、拿真值、再写转换器——这个顺序救了好几次，见下一节。

### 写的过程中被真值打脸 5 次（都值得记）

| 错误 | 症状 | 修法 |
| --- | --- | --- |
| 字符串拼助记符 | `LD`+`D` 拼成 `ORD`、`AND`+`I` 拼成 `ANDI`（正确是 `ANI`，吃掉 D） | 改**显式查表** `MNEMONIC_TABLE`，不拼字符串 |
| `_emit_chain` 带 `first` 参数 | `[X0]--[/Y1]` 变成 `LD X0 / LD Y1`（第二个触点又发一次 LD） | 删掉 `first`，触点一律 AND 家族；调用方负责首条 LD |
| 并联功能指令顺序反了 | 发的是「支路先、主链后」，真值是「**主链那条先**、支路从上到下」 | 功能指令并联与触点并联**两套顺序规则**，不能混用 |
| 孤立竖线当支路行 | 末尾一根 `\|`（母线）被判成「`+` 不在第 N 列」，**整条梯级作废** | 没有元素也没有 `+` 的行直接跳过 |
| `if "." in text` 判 FB 引脚 | 浮点常量 `DEDIV E3.14159 E180 …` 被当成 FB 引脚，整条作废 | 先认助记符、再按「首 token 带点」兜底 |

最后一条的教训最直接：**一个为了识别 FB 引脚写的宽泛兜底，会把完全正常的指令吃掉**。兜底条件越短越危险。

### 归一化：把「两种写法」和「真的不一样」分开
第一版全库比对是 5/8 一致，3 个"不同"经查全是**同一台设备的两种叫法**：

| 差异 | MCP 侧 | XML 侧 | 处理 |
| --- | --- | --- | --- |
| SFC 软元件 | `SET SfcS0` | `SET S0` | 归一：去掉 `Sfc` 前缀 |
| 十六进制常量 | `ADPRW K1 HF …` | `ADPRW K1 H0F …` | 归一：去前导零 |
| 指针标号 | 注释行 `// P0` 或 `// [Title]工位一` | 独立指令 `P0` | **单独识别，不当"不同"** |

归一后 5 → 7 → 8 → **9**。指针标号那条最微妙：GX 把标号渲染成 POU 标题注释，**设了标题就把标号丢了**（`三菱子程序` 里只剩 `// [Title]工位一`，`P0` 完全不在 ASCII 里）。所以它不是"两边指令不同"，是渲染丢字；脚本把它单独标成「一致（除 2 个指针标号 P0/P1）」，而不是笼统判"不同"。

### 全库结果（23 个工程）

**功能指令集合**（与 1.24.0 相同，未退化）：一致 **10**，不一致 13，13 个差异全部归入三类通道限制（比较指令 / 脉冲触点 / FB 体）。

**逐条指令序列**（本轮新增）：

| 项 | 数 |
| --- | ---: |
| 可比工程（单程序 + 单 POU） | **9** |
| 逐条完全一致 | **9** |
| 不同 | **0** |
| 梯级可逆向 | **135 / 175（77%）** |

**40 条逆向不出来的梯级，形态分布**（脚本直接打出来，不藏）：

| 条数 | 形态 |
| ---: | --- |
| 15 | 支路行自身有多个 `+`（嵌套支路） |
| 9 | 支路是「触点 + 指令」，触点画在 `+` 右侧 |
| 5 | 支路是「触点 + 指令」，触点画在 `+` 左侧 |
| 4 | 并联功能指令 + 主链后缀带线圈（谁先谁后无真值可校准） |
| 2 | 支路形态认不出（`+` 左 0 个、右 3 个元素） |
| 4 | 多分支点（需 MPS/MRD/MPP 重建） |
| 1 | 分支点前第一个元素不是触点 |

**为什么宁可少还原也不猜**：重建错一条指令，就会在交叉验证里产生假的"通道不一致"，比不比对更糟。覆盖率可以低，正确率不能低。第 4 类（并联功能指令 + 主链后缀带线圈）本来被我"猜"过一版，4 条梯级能多还原，但顺序无真值可校准，后来改成报 unsupported。

### 改动清单
- 新增 `scripts/ld_to_instructions.py`（ASCII → 指令表逆向器，含 CLI：`--file` / `--project`）。
- `scripts/cross_validate_channels.py`：新增 `--sequence`、`sequence_check()`、`clean_xml_instructions()`、`normalize_instruction()`、逆向失败形态统计；模块文档头从"逐条指令比不了"改为"有条件的能比"。
- `scripts/package_check.py`：`REQUIRED_TOOLS` 17 → **18**。
- `evals/test_mitsubishi_mcp_cli.py`：新增 `LdToInstructionsTests` 12 项（含并联指令顺序、并联线圈、孤立母线、指针标号、浮点常量、混排拒绝）；夹具补新脚本。回归 **168 → 180**。
- `references/pitfalls.md`：新增坑 033（并联功能指令与并联触点顺序相反）、034（浮点常量 `E3.14159` 被 FB 引脚兜底吃掉）、035（指针标号被 POU 标题注释替换）；第四节标题补「工具解析」。
- `references/tool-limitations.md`：`leer_ld` 行补「指针标号可能被 POU 标题注释替换」。
- `SKILL.md`：版本 1.25.0；脚本清单加逆向器并更正交叉验证脚本的能比/不能比；回归项数 180。
- `scripts/README.md`：加逆向器与 `--sequence` 命令，头部版本号 1.20.0 → 1.25.0（此前漏更）。

### 边界（这轮没做的事）
- **逐 POU 仍然比不了**。`listar_programas` 只给不透明哈希 id + 语言类型，没有 POU 名；多 POU 时 XML 按 POU 顺序拼、MCP 按 id 顺序拼，没有共同顺序。14 个多 POU 工程因此退出逐条比对。
- **77% 不是 100%**。剩下 40 条要支持 MPS/MRD/MPP 或 ANB/ORB 才能还原，本轮没做。
- 比较指令、脉冲触点、FB 体内指令**仍然只有 XML 一个来源**，没有交叉验证——这三类在 ASCII 里根本没有可解析的文本，逆向器也变不出来。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.24.0] — 2026-11-27

### 这轮干了什么
把 1.21.0 留的缺口「逐 POU 与 MCP 通道逐条比对」**查清了为什么做不到**，退一层做**全库功能指令集合交叉验证**。结果：**揪出一个真 bug**——`MC` 被软元件正则静默吃掉，已发布的指令反查表漏掉了两个主控工程。

### 检索依据
- 上游仓库仍只有 2026-11-17 一个提交，无新进展。
- 本轮不由网络驱动，由 1.21.0 自己留的 TODO 驱动。

### 先说结论：逐 POU / 逐条指令比对**做不到**，不是没做

实测两条硬限制：

1. **没有 POU 名称锚点**。`listar_programas` 只返回不透明哈希 id + 语言类型（`LD`）。`三菱子程序调用-FUN` 有 3 个 POU（`起保停`/`三角函数`/`ProgPou`），MCP 返回三行一模一样的 `LD`。`leer_ld` 也只有纯 ASCII 梯形图，没有名字。**逐 POU 对不上号。**
2. **基本指令拿不到序列**。ASCII 梯形图里基本指令是**图形化**的（`[X0]` 触点、`(Y0)` 线圈），现有解析器只能从方括号块里提功能指令，拿不到 `LD`/`AND`/`OR`/`OUT` 的序列；XML 那边是明文 `<instruction content="LD X0">`。**两边维度不对齐。**

这两条限制已经写进 `cross_validate_channels.py` 的输出里，避免下次又有人以为"只是没跑"。

### 比法第一版是错的（值得记）

第一版直接拿 MCP 的 `instructions` 与 XML 的 `functional` 求差集，结果 **14/23 不一致**。但其中一大批是假差异：

- MCP 侧把方括号里**一切**都算指令，包含 `[SET Y0]`/`[RST M0]` 这类基本指令；
- XML 侧 `summarize_instructions` 已按 `BASIC_MNEMONICS` 排除了基本指令。

**不归一化就比，等于拿"含基本指令"和"不含基本指令"两个口径对撞。** 修正后（MCP 侧也过一遍 `BASIC_MNEMONICS`）结果变成 **10/23 一致**，13 个差异**全部**能归入三类通道限制，无一例无法解释。

### 全库交叉验证结果（23 个工程）

| 类别 | 工程数 | 原因 |
| --- | ---: | --- |
| 完全一致 | **10** | 两个通道都看得见的东西，结论一致 |
| 比较指令差异 | 8 | `LD=`/`AND>`/`OR<` 里的 `=`/`>`/`<` 进不了 `[A-Z0-9]` 正则，MCP 看不见 |
| 脉冲触点差异 | 10 | `LDP`/`ANDP`/`ORP` 在 ASCII 图里是符号渲染，方括号里没有助记符 |
| FB/函数体差异 | 4 | ASCII 只给 `[FB 名字]`，XML 展开成 `FBCALL`/`FUNCALL` + 体内指令（`EMOV`/`DEADD`） |

（三类有重叠，所以加起来大于 13。）

**没有任何一例差异是"某方解析错了"。** 这本身是个有价值的结论：两条通道在能力交集内是一致的。

### 揪出的真 bug：`MC` 被当成 M 软元件

`RE_DEVICE = ^(?:SM|SD|...|M|...)[0-9A-F]+$`，而 **`MC` 拼起来正好是「M 软元件 + 十六进制 C」**，于是被当成设备过滤掉，**静默消失**。同类拼法还有 `LD`(L+D)、`FB`(F+B)、`MEF`(M+EF)——`FB` 因为被提前特判才侥幸活下来。

**用户可见的后果**：`references/library-instructions.md` 里 `三菱主控嵌套`、`三菱主控未嵌套` 两个工程只显示 `MCR`，**没有 `MC`**。有人问「哪个工程演示 MC 主控指令」，这份已发布的参考页会答"没有"。

修法与验证：
- 两份 `parse_ld` 实现（`scan_instructions.py` 与 `record_golden_multi.py`）都加 `MNEMONIC_GUARD` 白名单，助记符判定先于软元件判定；
- 加 3 项测试：`MC` 不再被吃、两份实现结果一致、两处守卫集合必须相同；
- 用修好的解析器**重生成** `library-instructions.md`（全库 MCP 扫描 62 秒）：`MC` 回到表里，两个主控工程变成 `MC`、`MCR`。

### 改动清单
- 新增 `scripts/cross_validate_channels.py`（两通道交叉验证，含差异归类；把"不能比的部分"打在输出里）。
- `scripts/scan_instructions.py` + `tests/record_golden_multi.py`：加 `MNEMONIC_GUARD`，修 `MC`/`LD`/`FB`/`MEF` 被当软元件的 bug。
- `references/library-instructions.md`：重生成，补回 `MC`。
- `references/pitfalls.md`：新增坑 031（`MC` 被当 M 软元件）、032（两通道「功能指令」口径不同）。
- `scripts/package_check.py`：`REQUIRED_TOOLS` 16 → **17**。
- `evals/test_mitsubishi_mcp_cli.py`：新增 3 项助记符守卫测试；夹具补新脚本。回归 **165 → 168**。
- `SKILL.md`：版本 1.24.0；脚本清单加交叉验证脚本；回归项数 168。

### 边界（这轮没做的事）
- **逐 POU、逐条指令比对仍然做不到**——这轮只是查清了为什么，不是解决了。要解决得让 MCP 侧暴露 POU 名，或把 ASCII 梯形图逆向成指令序列（含 MPS/MRD/MPP 分支重建），是另一个量级的工程。
- 比较指令与脉冲触点这两类，MCP 侧完全看不见，所以**这两类指令的正确性只有 XML 一个来源**，没有交叉验证。
- FB 体内指令只有 XML 一个来源，同理。
- 第 7 层（仿真读值）仍未完成，第 8 层（真机）未触及。

## [1.23.0] — 2026-11-27

### 这轮干了什么
原本要推第 7 层（仿真回读），**跑到一半被叫停**——本机接着一台真实的西门子 S7-200 SMART PLC，用户担心启动三菱仿真器会波及它。所以这轮做了三件事：**核查对真实 PLC 有没有影响**、**把第 7 层如实标成未完成**、**修掉一个把"我们没做"写成"做不到"的表述错误**。

### 检索依据
- 上游仓库仍只有 2026-11-17 一个提交，无新进展。
- 三菱 Open Interface 的仿真文档公开网络同样查不到（要 FA 会员），所以本轮全部结论来自本机实测。

### 第 7 层：只跑到一半，明确标"未完成"

| 观察 | 返回 | 说明 |
| --- | --- | --- |
| 只读打开 + `StartSimulator(0)` | `hr=1` `rc=0x1017`，0.0 秒 | **只读打开时仿真起不来**，立即失败 |
| 可写打开（`--build`）+ `StartSimulator(0)` | `hr=0` `rc=0`，**144.9 秒** | 仿真器真的启动了，但极慢 |
| 可写打开 + `ReadDeviceRandom("X0,Y0,M0,D0")` | `hr=1` `rc=0x10000032` | **设备指定矛盾**——位设备读不了 |
| `StopSimulator`（可写场景 / 只读场景） | `rc=0` / `rc=0x1020` | 正常停 / 本来就没起来 |

**`0x10000032` 是我的方向错误**：`ReadDeviceRandom` **只支持字设备**（D/SD/W/R），位设备被拒。上游也记过同一条（`SM400` → `0x10000032`）。我拿 `X0,Y0,M0` 去读，从一开始就错了。换字设备的验证**没做**——用户叫停了仿真。

两次跑完都核过：**无 `Sim3Dlg.exe` 残留、无 GX 进程残留**。中断那一次留了个 `%TEMP%/gxw3probe_*` 副本目录（`finally` 没跑完），已清。

### 对真实 PLC 有无影响：核查结论「无」

1. **厂商与协议都不通**。GX Simulator3 是三菱虚拟 CPU，只走 GX Works3 内部虚拟连接路径；S7-200 SMART 走西门子 S7 协议（TCP 102）/PROFINET。
2. **脚本没有网络入口**。实际用到的 vtable 槽里没有 `Download`(142)、没有 `DeviceWrite*`(88/89/90)、没有 `SetConnectionList`/`SetDefaultConnection`，也不接受 IP/端口参数。
3. **唯一的设备访问在参数校验阶段就失败**（`0x10000032`），根本没进通信阶段。
4. **只作用于 `%TEMP%` 副本**，原件 SHA-256 前后一致。

**边界（如实说）**：没在仿真器运行时抓包，不能 100% 排除它发起无关网络请求。唯一确定可观测的副作用是占用 CPU/内存约 145 秒、可能弹 GUI 窗口。

### 修掉一个表述错误：接口层面**有**写能力

审计时发现，本包此前的表述容易让人以为"官方接口只读，所以写不了真机"。**这是错的**：

| 方法 | 槽 | 作用 |
| --- | --- | --- |
| `DeviceWriteOpen` | 88 | 打开软元件写入会话 |
| `DeviceWriteRun` | 89 | 批量写位/字/双字/四字软元件值 |
| `DeviceWriteClose` | 90 | 关闭写入会话 |
| `Download` | 142 | 把工程下载到 PLC |
| `SetConnectionList` / `SetDefaultConnection` | 68 / 22 | 改连接目标，可指向真机 |

所以「不写值到真机」**不是接口做不到，是这份代码选择不做**。这直接影响护栏设计：护栏不能依赖"接口没有这个方法"，必须靠代码级槽白名单。

**教训**：把"我们没做"写成"做不到"，是把自己的选择伪装成客观限制。这种表述一旦进文档，会让后来的人误判风险等级——本来需要严防的事，被当成"物理上不可能"。

### 改动清单
- `evals/test_mitsubishi_mcp_cli.py`：新增 `GXW3WriteCapabilityTests` 5 项（目录里确实有写方法、脚本不定义/不调用写类槽、无 PLC 地址参数、碰值的只有 `ReadDeviceRandom`）；新增仿真槽边界 2 项（`run_sim` 圈禁、`StopSimulator` 必须在 `finally` 后）；`test_vtable_slots_match_measured_catalog` 补 23/29/30。回归 **158 → 165**。
- `references/open-interface.md`：新增「第 7 层：仿真回读（只跑到一半）」与「一个必须说清的更正：接口层面有写能力」两节；验证层表述升级；方法表加"写值""下载"两行；阶梯表第 5 步加注。
- `references/open-interface-catalog.md`：使用纪律补写能力、`ReadDeviceRandom` 只支持字设备、仿真启停要可写打开。
- `references/evidence-ledger.md`：新增 **§二十四**。
- `SKILL.md`：版本 1.23.0；铁律 16 补第 7 层现状与"接口有写能力"；探测脚本条目补 `--sim` 警示；回归项数 165。
- `scripts/README.md`：加第 7 层命令并标注"未完成、默认不要跑"。

### 边界（这轮没做的事）
- **仿真读值完全没验**（换字设备能不能读到，用户叫停）。
- 144.9 秒是不是固定开销、有没有更快的 `lStartUpMode`（只试了 0），没验。
- 第 8 层（真机行为）未触及。
- 没有在仿真器运行时抓包，所以"对真实 PLC 无影响"是基于代码路径与协议栈的推断，不是抓包实证。

## [1.22.0] — 2026-11-27

### 这轮干了什么
把一直标着"会写文件、需单独授权"的**第 6 层（原生编译 + 保存回读）**做掉了，而且**没有碰任何用户工程**。顺手用重建实验证伪了上一轮的一个假设。

### 检索依据
- 上游仓库仍只有 2026-11-17 一个提交，无新进展。
- 检索 GX Works3 Open Interface 的 `BuildProject`/`RebuildProject`/`SaveProject` 官方文档——**公开网络查不到**（三菱这块要 FA 会员）。搜索返回的全是 GX Works3 界面教程，与本任务无关。
- 所以本轮方向不由网络驱动，改由**本机已导出的类型库目录**驱动：`references/open-interface-catalog.md` 里五个方法的签名早就齐了（槽 13/37/38/40/41），只是从未执行。

### 关键认识：这一层不需要"授权写用户工程"
之前几轮把第 6 层当成"要用户签字才能做的高危操作"。实际拆开看：**写权限可以只给 `%TEMP%` 副本**，原件从头到尾不被打开。所以真正需要的只是"授权在沙箱副本上写"，风险等级和第 5 层差不多。

三个显式开关（默认全关）：

| 开关 | 方法（槽） | 说明 |
| --- | --- | --- |
| `--build` | `BuildProject`(40) | 读 error/warning/checkWarning 三个计数 |
| `--rebuild N` | `RebuildProject`(41) | `N` = `lLabelAssignmentType`；`bCheckProgram` 固定 1 |
| `--save-copy DIR` | `SaveProject`(13) | 落盘后把副本另存到 DIR 供回读 |

给了 `--build` 或 `--rebuild` 之一，`pbIsReadOnly` 才从 1 变 0——**这是整个脚本唯一改只读标志的地方**。

### 实测（三个工程，全部 `rc=0`、三计数 0/0/0）

| 工程 | 动作 | 耗时 | 原件 SHA |
| --- | --- | --- | --- |
| 三菱练习1 | `BuildProject` | 0.2s | 未变 |
| 三菱FB | `RebuildProject(1,1)` | 4.5s | 未变 |
| 三菱子程序调用-FUN | `RebuildProject(2,1)` | 4.4s | 未变 |

### 保存回读：比内容，不比大小
`三菱练习1.gx3` 原件 491 394 → 另存件 492 137 字节（+743）；XML 1 280 160 → 1 280 172（+12）。**但 25 条指令逐条比对完全一致**（`LD X0`/`OR Y0`/`OR X4`…），软元件 `X×14, Y×10` 一致。

**教训：文件大小和 XML 字节数都会因时间戳/元数据变化，只有内容级比对才算回读验证。**

### `IsProjectCompiled` 前后都是 1
本机三个工程打开时就已经是已编译状态（所以它们才能导出完整梯形图）。"前后相同"**不能**推出"编译没生效"。脚本会显式打印这句话，避免把正常情况读成失败。

### 顺手证伪了上一轮的假设
1.21.0 猜"空 `bodyMLD` 可能是未转换工程"。这轮对 `三菱子程序调用-FUN.gx3` 做 `RebuildProject(2,1)` + `SaveProject`，回读导出**仍然 `bodyMLD 2/3`、`rc` 仍 `6401`**。

三条排除：
1. **不是"没转换"**——刚重建过还是空；
2. **不是"非梯形图语言"**——三个 POU 的 body 全是 `bodyMLD`，没有 `bodyST`/`bodyFBD`；
3. **不是"function 类型都不导出"**——同类 `三角函数`（也是 `pouType="function"`）有内容。

真相：`起保停` 是 `pouType="function"`、有 2 个输入变量（`FUN启动1`/`FUN停止1`）、正文确实为空——**声明了接口但没写实现的空函数块**。

### `0x1901` 定性
与"某个 POU 的梯形图正文为空"强相关，与"是否已编译"无关，且**可复现**（重建前后完全一致：`hr=1` + `rc=6401` + `导出错误=0` + `2/3`）。落在 `S_FALSE` 上，属警告级。判定因此分三档：**全空** ⇒ 大概率未转换、标失败；**部分空** ⇒ 需人工看；**全有内容** ⇒ 正常。

### 护栏改造
`test_never_compiles_or_saves` 原来断言"源码里不许出现写类槽常量"。功能变了，这个断言必须改，但**不能整体放宽**——否则以后谁在默认路径加一行 `BuildProject` 都查不出来。改成两层：
1. 允许清单含写类槽；
2. **写类槽只许出现在 `run_build()` 函数体内**（把源码切成函数体与其余部分分别扫）。

另加：`run_build` 单调用点 + 守卫检查、`pbIsReadOnly` 条件赋值检查、`--save-copy` 依赖检查、原件指纹比对检查。新增 `GXW3BuildTests` 7 项。回归 **148 → 158**。

### 改动清单
- `scripts/gxw3_open_probe32.py`：新增槽常量 13/37/38/40/41；新增 `run_build()`（唯一写路径）与 `sha256_of()`；新增 `--build`/`--rebuild`/`--save-copy`；`read_only` 改为条件赋值；`finally` 里打印原件 SHA 前后对比；文档头重写。
- `evals/test_mitsubishi_mcp_cli.py`：重写 `test_never_compiles_or_saves`，新增 4 项护栏测试 + `GXW3BuildTests` 7 项；`test_vtable_slots_match_measured_catalog` 补齐 7 个槽；`test_read_only_and_hidden_mode` 跟着改。
- `references/open-interface.md`：新增「第 6 层：原生编译与保存回读」整节；验证层表述升级；阶梯表第 4 步标已执行；删掉一段重复的"副作用核查"；"空正文"警告改写为三档判定。
- `references/evidence-ledger.md`：新增 **§二十三**；页头注明 §二十二 的 `0x1901` 结论已由 §二十三 独立验证。
- `references/open-interface-catalog.md`：使用纪律补编译/保存类的实测结论。
- `references/gx3-and-tools.md`、`references/headless-cli.md`：把"仍未验证"改成实测结论。
- `SKILL.md`：版本 1.22.0；铁律 16 补第 6 层；探测脚本条目补三个开关；回归项数 158。
- `scripts/README.md`：加第 6 层三条命令。

### 边界（这轮没做的事）
- **`BuildProject` 遇到真有错误的工程会怎么报，没验**——本机样本全是 0 错误，没有坏工程可用。所以"三计数全 0"只证明**这些工程**没错误，不证明"能检出错误"。
- **`CreateNewProject` 造"从未编译过"的工程没做**——要猜 `dwPlcSeries`/`dwPlcType`，本轮不冒这个险。所以"空 bodyMLD = 未转换"这条上游警告**仍然没有真实样本**。
- 上游记录的 `0x1001`（labelType 0/3）、`0x1aa6`（未转换工程用 1）**本机没复现**。
- 第 7 层（仿真回读）、第 8 层（真机行为）未触及。

## [1.21.0] — 2026-11-27

### 这轮干了什么
把只读导出从「单工程手动跑」推到**全库批量实测**：新增 `scripts/gxw3_export_all32.py`，串行跑完 23 个 `.gx3`，**23 成功 / 1 需人工看 / 0 失败**，总墙钟 214.3 秒。同时查清了上一轮遗留的 `rc=0x1901` 到底是什么，并在全库样本上又揪出**三个解析坑**。

### 检索依据
- 上游仓库仍只有 2026-11-17 一个提交，**无新进展**，本轮方向不由上游驱动。
- 复查标准 PLCopen TC6 梯形图的表示方式（`<contact>`/`<coil>`/`<block>`），再次确认 GX 导出的 `<instruction content="LD X0">` 是**三菱方言**，不是标准 PLCopen。这决定了本轮不引入任何通用 PLCopen 解析器，继续用自研的 `plcopen_xml.py`。
- 批量脚本没有现成参照物，按「串行 + 每工程独立子进程」自己定：单工程崩溃不能带倒整批，且安全闸只在探测脚本里实现一份。

### 为什么是「串行 + 子进程」而不是并发
- GX Works3 的 Open Interface 是**进程内 COM 服务器**，同一时刻多开工程会争同一个 GX 进程状态，风险不可控。
- 每个工程起一个独立子进程委托 `gxw3_open_probe32.py`，**安全闸不重复实现**：64 位退 4、只碰 `%TEMP%` 副本、`pbIsReadOnly=1`、`lUserInterfaceMode=2`、`finally` 必 `CloseProject` 并删副本，全部沿用已验证的那一份。
- 代价是慢：23 个工程 214.3 秒，其中 GX 打开累计 136.0 秒（占 63%），平均每工程 9.3 秒。慢的是打开工程，不是分析。

### 全库批量实测（两次，不拿单次当基准）
| 轮次 | 总墙钟 | 结果 | 说明 |
| --- | --- | --- | --- |
| 第一次 | 299.4s | 22 成功 / 1 可疑 | 旧代码，`rc=0x1901` 被误判成失败 |
| 第二次 | **214.3s** | **23 成功 / 1 需人工看 / 0 失败** | 最终代码，加入「部分 POU 正文为空」分级 |

两次差 85 秒主要来自机器负载，**不能拿 214.3 秒当硬指标**，只能说「全库一轮 3~5 分钟量级」。

跑完逐项核查：
- **23 个原件 SHA-256 与 `library-index.md` 全部一致**，只读承诺兑现。
- 无 `GXW3Call` 进程残留、无 `%TEMP%` 探针目录残留。
- 全库离线分析：POU 合计 **29**，与索引「程序条目合计 29」**完全吻合**（两条独立通道互证）；功能指令 **43** 种、指令总条数 686。

### `rc=0x1901` 的真面目
上一轮把 `三菱子程序调用-FUN.gx3` 标成可疑，这轮查清了：

- `hr=0x00000001` 是 **`S_FALSE`（成功但有警告）**，不是失败。之前把它当失败是误判。
- `rc=0x1901` 同时伴随 `导出错误=0`、`bodyMLD 2/3`，空的是 `起保停` 这个 POU。
- **两条独立证据**支持「它本来就是空的」：① 本次导出里该 POU 正文为空；② 1.18.0 的 `ExportUsedDeviceAndLabel` 只覆盖 2 个 POU，也把它漏了。
- 所以 `judge()` 新增一档「部分 POU 正文为空（2/3）rc=6401」，归入**需人工看**而非失败；`ok`（正文能用）与 `warn`（不是完全干净）分开记。

### 全库样本暴露的三个新解析坑
小样本（3~5 个工程）时反查表是干净的，跑到 23 个工程立刻冒出假数据。三个坑都修在 `plcopen_xml.py`：

1. **XML 实体未反转义**：`LD&gt;`、`AND&lt`、`AND&gt`、`LDE&lt` 四个假助记符。修法 `html.unescape`。修复前后功能指令都是 44 种，但**内容变了**——说明只看「种类数」这种聚合指标发现不了错误。
2. **`P0`/`P1`/`I2` 被当指令**：它们是跳转/中断标号，不是指令。修法 `(?:P|I)[0-9A-F]+` 整词剔除；验证 `INC`/`IRET`/`INT2FLT` 不受影响（前缀不是纯 `P`/`I`）。
3. **FB 接口声明混进指令表**：`EN IN:BOOL`、`输入X IN:REAL`、`ENO OUT:BOOL`、`输出Y OUT:REAL` 被当指令，反查表冒出 `EN`、`ENO`、`输入X`、`输出Y`。修法用 `(?:IN|OUT|INOUT):类型` 形态剔除。

### 改动清单
- 新增 `scripts/gxw3_export_all32.py`（串行批量 + 六级 `judge` + `--limit`/`--out`/`--timeout`）。
- `scripts/plcopen_xml.py`：加 `html.unescape`、`POINTER_LABEL_PATTERN`、`FB_PARAM_PATTERN`；模块文档从「三个坑」扩为「五个坑」。
- `scripts/package_check.py`：`REQUIRED_TOOLS` 14 → **16**，加入 `plcopen_xml.py` 与 `gxw3_export_all32.py`。
- `evals/test_mitsubishi_mcp_cli.py`：回归 135 → **148** 项，新增 `BatchExportTests`（10 项）；`_make_pkg` 夹具补齐两个新脚本。
- `references/open-interface.md`：新增「全库批量实测（23 个工程）」节，含 `0x1901` 真相与三个新坑。
- `references/evidence-ledger.md`：新增 **§二十二**，页头注明旧结论不追改。
- `SKILL.md`：版本 1.21.0；铁律 16 补批量实测数据；脚本清单加批量脚本条目；回归项数 148。
- `scripts/README.md`：加批量导出命令两行。

### 边界（这轮没做的事）
- **空 `bodyMLD`（未转换工程）路径仍无真实样本**。要造样本必须先 `RebuildProject`，那是第 6 层、会写文件，需单独授权。
- **并发未试**，也暂不打算试：COM 进程内服务器多开会争状态。
- **逐 POU 未与 MCP 逐条比对**：只比了「POU 数量合计」与「功能指令集合」两个聚合口径，没做到每条指令一一对照。
- `BuildProject`/`RebuildProject`/`SaveProject`/保存回读仍未验证，第 7 层（仿真）、第 8 层（真机）未触及。

## [1.20.0] — 2026-11-27

### 这轮干了什么
把上一轮验证过的 XML 导出**接进日常工具链**：`scan_instructions.py` 新增 `--xml-dir` 离线模式。**3 个工程 17 毫秒**解析完（DLL 通道每个工程要 5.4~11.1 秒）。同时**纠正了一个叫法错误**。

### 检索依据
- 上游仓库只有 2026-11-17 一个提交，**无新进展**，本轮方向不由上游驱动。
- 检索"标准 PLCopen XML 梯形图怎么表示"，公开资料一致：标准用 `<contact>`/`<coil>`/`<block>` 描述元件与连线。

**由此发现必须纠正的叫法**：GX 的 `<bodyMLD>` 里是 `<instruction step="N" content="LD X0" />`，**不是** `contact`/`coil`/`block`。本机导出的标签普查里只有 `instruction`/`device`/`comment`/`html`/`data`/`ld`/`fbd`/`sfc`/`types`，**没有任何 `contact`/`coil`/`block`**。

**结论：GX 导出的 XML 是三菱自己的方言，不是标准 PLCopen TC6 XML。通用 PLCopen 工具读不了它。** 前几轮沿用上游的"PLCopen XML"叫法不准确，已在 `open-interface.md`、目录页、`SKILL.md` 与各参考页统一更正。

### 架构：导出一次（贵），分析很多次（便宜）
打开工程是唯一慢的一步——每个工程起一个 GX 进程，实测 5.4~11.1 秒。导出后的 XML 分析是纯文本：

| 方式 | 3 个工程耗时 |
|---|---|
| DLL 通道（逐工程开 GX） | 约 30 秒 |
| 离线 XML 通道（`--xml-dir`） | **17 毫秒** |

```bash
# 第一段：每个工程导出一次（慢，需 32 位宿主 + GX 在位）
tools/py32/python.exe -B scripts/gxw3_open_probe32.py \
    --file <x.gx3> --yes --export-xml <缓存目录>

# 第二段：反复分析，不碰 DLL、不碰 MCP
python -B scripts/scan_instructions.py --xml-dir <缓存目录>
```

### 代码改动
- **新增 `scripts/plcopen_xml.py`**：把 XML 解析从探测脚本抽出，成为**单一实现**，两个脚本共用（`read_text_guess` / `parse_plcopen_instructions` / `summarize_instructions` / `summarize_plcopen_xml` / `judge_plcopen_export`）。探测脚本用 `try/except ImportError` + `sys.path` 兜底，保证按路径加载也能导入。
- `scan_instructions.py` 新增 `rows_from_xml()` 与 `--xml-dir`，产出与 MCP 通道相同的行结构；`to_markdown` 按来源切换口径说明。
- `REQUIRED_TOOLS` 14 → **15**，加入 `plcopen_xml.py`。

### 验收（与 golden 对账）
| 工程 | golden 功能指令 | 离线 XML | 一致 |
|---|---|---|---|
| `通信` | `ADPRW` | `ADPRW` | ✓ |
| `模拟量输入` | `DEDIV`、`INT2FLT`、`MOV` | 同 | ✓ |
| `三菱子程序` | `CALL`、`FEND`、`SRET` | 同 | ✓ |

### 保留的口径差异（不能抹平）
- **软元件更多**：XML 能看到指令操作数（`MOV D0 D2` 的 D0/D2、`ADPRW ... X0 M0`），MCP 的 LD 文本只能看到触点/线圈。两个通道的软元件计数**不应相等**，相等才是巧合。
- **没有梯级数**：XML 是扁平指令表，输出里 rungs 列显示 `—`，**不编数字**。
- **未转换工程**：离线扫描把 bodyMLD 全空的工程直接标为失败，不当成"解析成功但没内容"。

### 新增（回归）
- 新增 `OfflineXmlScanTests` 6 项：行结构、功能指令提取、操作数软元件、未转换工程判失败、rungs 为 None、空目录。
- 测试里用 `redirect_stderr` 吞掉脚本进度行，保持输出干净。
- 回归总数 **129 → 135**。

### 验证
- 135 项回归 `OK`（10.8s）。
- 3 个工程实跑：离线 17 ms，功能指令集合与 golden 全一致。
- 十项自检 PASS；17 项 golden 通过；触发粗筛 30/30；`scan_library.py --check` 一致。

### 边界
- **空 bodyMLD 路径仍无真实样本**（本机全是已转换工程），只有单元测试的构造数据覆盖。
- **全库 23 个工程的批量导出没跑过**——按 5.4~11.1 秒/个估算约 2~4 分钟，未实测。
- `ExportProjectXmlExt`（槽 29）、`ExportObjectXml`（槽 25）未试。
- 第 6/7/8 层未触及。

## [1.19.0] — 2026-11-27

### 这轮干了什么
接 `ExportProjectXml`（vtable **24**），**把梯形图指令表导出来了**。这是本包第一次从官方通道拿到**程序内容**，而不只是工程元信息。三个工程的"功能指令集合"与既有 MCP 通道的 golden 记录**完全一致**。

### 检索依据
上游 `docs/API.md`：状态 works，`bFormat` 只验证过 **1**（其余值从未测过，不能断言 1 唯一）。两条警告直接决定了实现方式：

- **未转换工程返回 0 但每个 POU 都是空 `<bodyMLD />`** —— 静默失败；
- 可能返回 `0x1901` 但文件有效。

所以判定成败**一律按文件内容，不看返回码**。

### 实测（4 个工程，全部 `hr=0x0` / `rc=0` / `导出错误=0`）
| 工程 | XML 大小 | POU | bodyMLD | 指令条数 |
|---|---|---|---|---|
| `三菱主控嵌套` | 1 272 888 | 1 | 1/1 有内容 | 11 |
| `通信` | 1 273 438 | 1 | 1/1 有内容 | 7 |
| `模拟量输入` | — | 1 | 1/1 有内容 | 6 |
| `三菱子程序` | 1 276 372 | 1 | 1/1 有内容 | 15 |

产物是 **UTF-16** PLCopen XML，梯形图在 `<bodyMLD>` 里，每条指令一个 `<instruction step="N" content="LD X0" />`，注释以 `;` 混在 `content` 里。

### 三方对账：官方 XML 通道 ↔ 既有 MCP 通道
| 工程 | golden 功能指令 | XML 功能指令 | 一致 |
|---|---|---|---|
| `通信` | `ADPRW` | `ADPRW` | ✓ |
| `模拟量输入` | `DEDIV`、`INT2FLT`、`MOV` | 同 | ✓ |
| `三菱子程序` | `CALL`、`FEND`、`SRET` | 同 | ✓ |

**三项全一致。** 之前只验证过"工程能不能打开"，这是第一次在程序内容层面互相印证。

### 软元件口径差异（能力优势，不是矛盾）
`通信` golden 只有 `{SM: 3}`，XML 有 `{SM: 3, X: 1, Y: 2, M: 3}`；`模拟量输入` golden `{SM: 1}`，XML 多出 `D: 7, SD: 1`。原因：**golden 的解析器只数触点和线圈，看不到指令操作数**；XML 里 `ADPRW ... X0 M0`、`MOV D0 D2` 的操作数是明文。`三菱子程序` 全是触点/线圈，两者恰好相同。要软元件全貌，XML 通道更全。

### 重要更正：`AccessType` 上一轮判错了
上一轮（1.18.0）我写的是「`AccessType` 1=读/2=写 **已被证伪**」，理由是 `X0` 在两个工程里一个 1 一个 2。

**这个判断是错的，错在只看软元件类型没看指令上下文。** 导出 XML 后看到真相：

- `三菱主控嵌套`：`X0` 在 `LD X0` 里 —— 触点，只读 → 1
- `通信`：`X0` 在 `ADPRW K1 H0F K0 K8 X0 M0` 里 —— **块写入目标** → 2

同一软元件值不同，是因为**用法不同**，不是因为它是 X。按指令上下文核对 14 条记录全部自洽：`LD`/`MC`/`MCR` 的操作数 = 1，`OUT`/`MC` 目标/`ADPRW` 块目标 = 2。

**更正为：1 = 只读引用，2 = 涉及写入；与"用法"相关，与"软元件类型"无关。** 仍是推断，厂商无文档，严格判断以指令表为准。

教训：**"证伪"比"证实"更需要上下文。** 只凭字段值 + 设备类型就宣布一个假设被推翻，和只凭一个样本就宣布它成立，是同一种错误。

### 三个解析坑
1. **`LD` 被设备正则误读成 `L` 软元件**。`D` 是十六进制数字，`\bL([0-9A-F]+)\b` 能匹配 `LD`。第一版统计出 `L×3`、`L×5` 全是假的。修法：先切助记符，只在操作数里找软元件。
2. **`P0`/`P1` 是指针标号不是指令**。不排除的话功能指令集合会多出 `P0`、`P1`，与 golden 对不上。
3. **注释行以 `;` 开头**，要先剥掉，否则指令条数虚高（三菱子程序 20 → 15）。

### 新增（`--export-xml <目录>`，默认关闭）
新增纯函数 `parse_plcopen_instructions`、`summarize_instructions`、`summarize_plcopen_xml`、`judge_plcopen_export`。默认路径仍严格只读，不给参数一个文件都不写。

### 新增（回归）
- 新增 `GXW3XmlExportTests` 11 项：指令提取、注释/标号排除、`LD` 不误判为 L 软元件、`FEND` 保留为功能指令、操作数软元件、空/非空 bodyMLD 判定、未转换提示、导出必须 opt-in。
- **改写** `test_never_compiles_or_saves`：原来查方法名子串，被自己的提示文本（`judge_plcopen_export` 返回「需先 RebuildProject」）判违规。改成**断言 `slot(...)` 用到的 vtable 槽全在只读白名单内**——比查名字可靠。这个误报已经踩过两次。
- 回归总数 **118 → 129**。

### 验证
- 129 项回归 `OK`（9.5s）。
- 四个工程实跑导出，均 `rc=0`、文件非空、bodyMLD 有内容、指令表可解析。
- 十项自检 PASS；17 项 golden 通过；触发粗筛 30/30；`scan_library.py --check` 一致。
- 副作用：四个工程 SHA-256 与 `mtime_ns` 前后一致；无 GX 进程残留；无 `%TEMP%` 探针目录残留。

### 边界
- **空 bodyMLD 路径没有真实样本**。本机四个工程都是已转换的（GX Works3 保存过），所以"未转换 → 空正文"只在单元测试里用构造数据覆盖，**没实测过**。要实测必须先 `RebuildProject`——那是第 6 层，会写文件。
- `0x1901` 返回码未遇到（本机全是 `rc=0`）；`bFormat` 其他取值未试。
- `ExportProjectXmlExt`（槽 29，`lExportMode` 0~3 差异未分析）、`ExportObjectXml`（槽 25，单对象导出）未试。
- 第 6/7/8 层未触及。

## [1.18.0] — 2026-11-27

### 这轮干了什么
按上一轮定的方案 2 走：接上 `ExportUsedDeviceAndLabel`（vtable **95**），**导出已用软元件清单**。拿到的东西比预期有用——软元件名、所属 POU、注释都在里面，等于一条只读调用就能做软元件占用表，不用读梯形图。

### 检索依据
上游 `docs/API.md` 里这个方法状态 **works**、**零警告**，签名极简：`(byte[32] lpbCallID, BSTR bstrExportFilePath, long* lplReturnCode)`，没有 flags、没有格式参数。同页的三条通用警告照样适用：结构体按 pack 1、**返回码 0 不证明成功**、路径必须用反斜杠。

选它而不选结构体类方法（`GetSystemHardwareConfiguration` 等）的理由：**不碰不可信的结构体尺寸**，风险最低。

### 新增（`--export-devices <目录>`，默认关闭）
- 因为它要落盘，做成**显式开关**。**默认路径仍然严格只读**，不给这个参数就一个文件都不写。
- 只写调用方指定目录下的**一个文件**，绝不写进工程目录。
- 新增四个纯函数：`parse_used_devices`（嗅内容再解析）、`summarize_used_devices`（按 POU 分组摘要）、`read_text_guess`（按 utf-8-sig → utf-16 → cp936 → cp932 → utf-8 依次试，全失败才兜底）、`summarize_export`。

### 实测（4 个工程，全部 `hr=0x0` / `rc=0`）
| 工程 | 记录数 | 覆盖 POU |
|---|---|---|
| `三菱子程序调用-FUN` | 6 | 2（共 3 个 POU） |
| `三菱FB` | 5 | 2 |
| `三菱主控嵌套` | 9 | 1 |
| `通信` | 5 | 1 |

文件 767~1349 字节。**没有用到软元件的 POU 不出现在记录里**——所以记录里的 POU 数不能当 POU 总数。

### 两个坑
1. **扩展名与内容不一致**。路径给 `.csv`，导出的却是 **JSON**（UTF-8 BOM、单行 `{"Records":[...]}`）。结论：**扩展名是调用方给的，内容由 GX 决定**，解析前必须嗅内容。
2. **`AccessType` 语义未确认，而我的猜测被自己的数据证伪了**。看到 `三菱主控嵌套` 里 `X` 全是 1、`Y`/`M` 全是 2，很自然下"1=读、2=写"的结论（很像触点/线圈）。但 `通信` 工程里 **`X0` 是 2**——同一软元件在两个工程里值不同，**"1=读/2=写"不成立**。确切含义未知，已在文档里明确写"不要用它判断读写方向"。

这条值得单独记一笔：**如果只测一个工程就下结论，这条错误认知会一路传下去。** 多测一个样本的成本很低，收益是避免把一个假结论写进文档。

### 新增（回归）
- 新增 `GXW3ExportTests` 6 项：JSON 解析、BOM/空白容错、非 JSON 不抛异常、缺 `Records` 键、按 POU 分组摘要、**导出必须 opt-in**（默认 `None`）。
- 回归总数 **112 → 118**。

### 文档更新
- `references/open-interface.md`：新增「只读导出：已用软元件与标签」整节，含两个坑与 `X0` 反证表。
- `references/evidence-ledger.md`：新增 **§十九**。
- `references/open-interface-catalog.md` §五：补 `ExportUsedDeviceAndLabel` 的两个坑。
- `SKILL.md` 铁律 3/16、脚本说明、回归项数；`headless-cli.md`、`gx3-and-tools.md`、`tool-limitations.md`、`scripts/README.md` 同步。

### 验证
- 118 项回归 `OK`（10.7s）。
- 四个工程实跑导出，均 `rc=0` 且文件非空、JSON 可解析。
- 十项自检 PASS；17 项 golden 通过；触发粗筛 30/30；`scan_library.py --check` 一致。
- 副作用：四个工程 SHA-256 与 `mtime_ns` 前后一致；无 GX 进程残留；无 `%TEMP%` 探针目录残留。

### 边界
- **`AccessType` 语义仍未确认**，只证伪了最简单的假设，没找到正确答案。
- `ExportProjectXml`（槽 24）没做——上游警告**可能返回 `0x1901` 但文件有效**，且**梯形图正文只为已转换的 POU 写入**，未转换项目导出空正文。这个坑值得单独一轮。
- `ExportPlcFormatData`（槽 55）未转换项目返回 `0x5202`，需先 `RebuildProject`（第 6 层，会写文件）。
- 第 6/7/8 层未触及。

## [1.17.0] — 2026-11-27

### 这轮干了什么
1.16.0 只是"能打开工程"。这轮在**同一条只读通路**上又往前走了一步：**读回 CPU 型号与 POU 名称**，并用 5 个工程与离线解析做交叉验证。验证层仍是第 5 层，但从"能打开"加厚到"能读出内容"——**全程不写任何文件**。

### 检索依据
查了上游 `Wadangzz/py-gxw3call` 的 `docs/API.md`（该仓库把 302 个方法的实测状态逐条记了）。三个直接决定本轮做法的收获：

- `GetPOUNames`（vtable **60**）实测 **works**：`(callid, lPOUType, ulong* count, _ST_OBJNAME** names, long* rc)`。
- `GetPlcTypeString`（vtable **8**）实测 **works**：返回 `BSTR*`，例如 `R16`。
- **结构体尺寸不可信**：原生侧按 pack 1 排布，`GetDefaultConnection` 声明 504 字节却写入 3.5 KB 以上，4.6 KB 缓冲区曾把宿主搞崩。

另外该仓库反复强调 **返回码 0 不证明成功**——有些调用返回非零也正常，必须把结果读回来核对。这条被写进了目录页的使用纪律。

### 新增能力（仍是只读）
`scripts/gxw3_open_probe32.py` 在原有 callid 验证之后，继续调两个只读方法：

| 步骤 | 调用 | 本机实测 |
|---|---|---|
| 6 | `Project.GetPlcTypeString`（槽 8） | `hr=0x0`、`rc=0`、CPU **`FX5U`** |
| 7 | `Project.GetPOUNames`（槽 60，`--pou-type` 可切） | `hr=0x0`、`rc=0`、按工程返回 1/2/3 个 |
| 8 | `Project.CloseProject`（槽 11） | `hr=0x0`、`rc=0` |

**`_ST_OBJNAME` 手写 pack-1 解析**：结构只有一个字段 `wcNameStr: ushort[257]`，按 pack 1 = `257 × 2` = **514 字节**，无对齐填充，步长可直接手算。不能用 `wstring_at`——数组元素之间没有长度字段，只能按固定步长切。新增两个纯函数 `decode_objname` / `read_objnames`。

### 交叉验证（两条独立通道）
| 工程 | 官方通道 POU 数 | 离线 `.gx3` 程序数 | 官方通道读到的名字 |
|---|---|---|---|
| `三菱FB` | 2 | 2 | `ProgPou`、`二元一次方程` |
| `三菱子程序调用-FUN` | 3 | 3 | `ProgPou`、`起保停`、`三角函数` |
| `三菱主控嵌套` | 1 | 1 | `ProgPou` |
| `三菱主控未嵌套` | 1 | 1 | `ProgPou` |
| `三菱子程序` | 1 | 1 | `ProgPou` |

**五项全一致**，中文名解码正确——证明读的是真数据而非常量。两处限制照实写进文档：离线索引只记程序 **id**（GUID）不记名字，所以名字这一维**无法交叉验证**；`lPOUType` 试过 `0/1/2/3/4`，在单程序工程上四个值返回完全相同，上游所说的 `0/2/4` 与 `1/3` 区分**本机未复现**，样本不足不作结论。

### 副作用核查（全部通过）
- 四个工程的 SHA-256 与 `mtime_ns` 前后一致（`三菱主控嵌套` 为 `6ac88d55…4668` / `1792716848829576900`）。
- 无 GX/MELSOFT 进程残留；`%TEMP%` 无 `gxw3probe_*` 残留。

### 新增（回归）
- `GXW3OpenProbeTests` 新增 2 项：vtable 槽位钉死（7/8/10/11/12/60）、代码里不得出现 `BuildProject`/`SaveProject`/`DeviceWrite` 等写方法。
- 新增 `GXW3ReadBackTests` 6 项：结构体 pack-1 尺寸、NUL 截断、中文解码、短块拒绝、固定步长遍历、空计数。
- 回归总数 **104 → 112**。

### 踩到的坑（自测时）
- **`test_never_compiles_or_saves` 被自己的 docstring 判违规**：脚本里写着"不编译（`BuildProject`）"，纯子串匹配把它当成真调用。修法是先剥掉 docstring 与注释再查。这和之前 CHANGELOG 死链误报、C3 绝对路径误报是同一类问题：**检查器要区分"提到"与"使用"**。

### 文档更新
- `references/open-interface.md`：实测表从 6 步扩到 8 步，新增「只读读回：CPU 型号与 POU 名称」整节（含交叉验证表与两条只读侧硬警告）。
- `references/evidence-ledger.md`：新增 **§十八** 完整记录。
- `references/open-interface-catalog.md` §五：补「结构体尺寸按 pack 1 手算，不信声明」与已实测可用的只读方法清单。
- `SKILL.md` 铁律 3、铁律 16、脚本说明、回归项数；`headless-cli.md`、`gx3-and-tools.md`、`tool-limitations.md`、`library-index.md`、`scripts/README.md` 同步。

### 验证
- 112 项回归 `OK`（6.6s）。
- 五个工程实跑：CPU 全部 `FX5U`，POU 数 2/3/1/1/1，与离线索引一致。
- 十项自检 PASS；17 项 golden 通过；触发粗筛 30/30；`scan_library.py --check` 一致。

### 边界
- **第 6 层（`BuildProject` / `RebuildProject` / `SaveProject` / 保存回读）仍未验证**——会写文件，需单独授权。
- 结构体类输出除 `_ST_OBJNAME` 外**一个都没试**。原因是尺寸不可信，需要先做缓冲区余量实验，不能直接按声明尺寸读。
- `GetLabels`（槽 61，上游标 unclear）、`GetSystemHardwareConfiguration`（槽 42）、`GetUnitDataListAll`（Product 槽 20）、`ExportUsedDeviceAndLabel`（槽 95）都还没调。
- 数组内存归属未明，本包**不主动释放**（GX 进程随 `CloseProject` 退出，让进程回收比猜错释放方式安全）。

## [1.16.0] — 2026-11-27

### 这轮干了什么（先说结论）
**把长期阻塞的 `byte[32] lpbCallID` 打通了**，官方 Open Interface 通道的验证层从**第 2 层（依赖在位）升到第 5 层（只读打开工程）**。这是本包自建立以来官方通道第一次真正打开一个工程。

### 检索依据
- 1.15.0 那轮已检索过「`byte[32] lpbCallID` 怎么传」，公开资料只有通用 ctypes 教程，**没有现成解法**。这轮**没有新检索成果**，突破不是靠搜到的答案。
- 突破来自换两个变量：**换宿主**（64 位 → 32 位）+ **换绑定方式**（`IDispatch::Invoke` 后期绑定 → 直接取 vtable 槽的早期绑定）。
- 依据的通用原理是公开且稳定的：`VARIANT` 无法承载「32 字节 BYVAL 定长数组」，但 C 调用约定下它只是一个 32 字节缓冲区指针。这一点在 1.15.0 的 `DISP_E_BADVARTYPE` 实测里已经指向了正确方向，只是当时缺 32 位宿主这个前提。
- 32 位 Python 用 **embeddable 免安装包**（无 installer、不写注册表、不改 PATH、无 pip），放 `tools/py32/`，**在技能包目录之外**——不进 zip、不被 `package_check.py` 扫描、删掉即 `rm -rf`。

### 打通过程（6 步，全部实测）
| 步骤 | 调用 | 结果 |
|---|---|---|
| 1 | `CoInitialize` + `LoadLibrary` DLL | OK |
| 2 | 按 CLSID 建 `Project` 实例 | OK |
| 3 | `Project.Initialize(NULL)`（槽 7） | `hr=0` |
| 4 | `Project.OpenProject(副本, 30, 2, callid, &ro, &rc)`（槽 10） | **`hr=0` / `rc=0` / `ro=1` / 5.3 秒**，callid 被 DLL 写入 `fc81000000000000080e3900…01000000` |
| 5 | `Product.Initialize` + `Product.GetCulture`（槽 12） | **`hr=0` / `rc=0` / `'en-US'`** |
| 6 | `Project.CloseProject`（槽 11） | `hr=0` / `rc=0` |

### 踩到的两个坑（都已写进参考页）
1. **每个 coclass 必须先调自己的 `Initialize`**。`Project` 和 `Product` 各有独立的 `Initialize`（都在槽 7）。漏调 `Product.Initialize` 时，`GetCulture` 会**直接在 DLL 内部崩 `access violation reading 0x00000000`**，而不是返回错误码。更阴的是 `Initialize(NULL)` 自己返回 `hr=0`、不报任何异常，所以漏调极难发现。
2. **不能拿全零 callid 去调业务方法**。第一版脚本用全零 callid 调 `GetCulture`，崩在 `0x0`。当时的错误判断是「`byte[32]` 还是过不去」，实际是**崩溃点在 DLL 内部解引用空指针**，不是 ctypes 参数转换失败。教训：**区分「ctypes 报错」和「DLL 内部崩溃」**，前者是参数封送问题，后者是前置条件没满足。

### 新增脚本 `scripts/gxw3_open_probe32.py`
- 32 位宿主下**只读打开工程副本**，验证 callid 通路。默认**预演**，`--yes` 才真执行。
- 四道安全闸：① 64 位宿主直接退 `4`；② 只碰 `%TEMP%` 下的副本，绝不动原工程；③ `pbIsReadOnly=1` + `uiMode=2`（隐藏，不弹 GX Works3 界面）；④ `finally` 里必 `CloseProject` 并 `shutil.rmtree` 副本。
- 不硬编码资料库路径（可用 `--src` 覆盖），不写用户工程。

### 副作用核查（全部通过）
- 原工程 `子程序.gx3`：SHA-256 `26e23dce…51f5` 与 `mtime_ns 1792919245270739200` 调用前后**完全一致**。
- 无 GX Works3 / MELSOFT 进程残留。
- `%TEMP%` 无 `gxw3probe_*` 残留目录。

### 文档更正（6 处旧结论 + 4 处表格/快照页）
把「一个工程都没打开过 / 验证层第 2 层」统一改为「已打通到只读打开工程 / 第 5 层」：
- `SKILL.md` 铁律 3、铁律 16；
- `references/headless-cli.md` 能力矩阵与协议边界；
- `references/gx3-and-tools.md` 工具现状；
- `references/open-interface.md` 顶部一句话结论（原来还写着"还没成功打开过工程"）；
- `references/tool-limitations.md` 限制表；
- `references/ai-agent-governance.md` 第三方仓库表；
- `references/open-interface-catalog.md` §五 使用纪律（补「已于 2026-11-27 实测成立」+ 漏 `Initialize` 的坑）；
- `references/github-directions-2026-11-27.md`：保留当日快照原文，末尾加「同日后续更新」注；
- `references/evidence-ledger.md`：新增 **§十七** 完整记录；页头加「读前必看」，说明 §十四～§十六 的旧结论已被 §十七 推翻、原文保留不追改。

### 新增（回归）
- `GXW3OpenProbeTests` 6 项静态检查（不真跑 DLL）：拒绝 64 位宿主、必须 `--yes` 才执行、只读+隐藏模式、必调 `CloseProject`、必清理临时目录、不硬编码资料库路径。
- `REQUIRED_TOOLS` 从 13 项扩到 **14 项**，加入 `gxw3_open_probe32.py`。
- 回归总数 **98 → 104**。

### 验证
- 104 项回归 `OK`（6.08s）。
- 32 位探测实跑：`OpenProject hr=0x00000000 rc=0 只读=1 耗时 5.3s` / `GetCulture hr=0x00000000 rc=0 区域='en-US'` / `CloseProject hr=0x00000000 rc=0`。
- 十项自检 PASS；17 项 golden 通过；触发粗筛 30/30；`scan_library.py --check` 一致。

### 边界（这轮没做的）
- **第 6 层（`BuildProject` / `RebuildProject` / `SaveProject` / 保存回读）仍未验证**。它会**写文件**，属于另一类风险，需单独授权。
- 第 7 层（仿真回读）、第 8 层（真机行为）未触及。
- 只验证了 `Project` 与 `Product` 两个 coclass；`Communication`（163 方法）、`View`、`Session`、`Transmitter` 仍未调用。
- 32 位 Python 是**本机环境**的一部分，不是技能包的一部分。别的机器要用这套脚本，得自己准备 32 位解释器。
- `GetOpenIFVersion`=35 对应 GX Works3 `1.130L`；换版本后 vtable 索引可能变，必须重跑目录页的生成逻辑核对。

## [1.15.0] — 2026-11-27

### 检索结论（先说没做的）
先查了上一轮提出的「原生封装调 `GXW3Call.dll`」这条路：`byte[32] lpbCallID` **没有找到现成解法**，公开资料只有通用 ctypes 教程。而且本机 Python 是 64 位、没有 32 位 Python，走这条路必须先装环境，属于越界。**本轮不做，也不假装能做。**

转向另一处真实缺陷：`references/library-index.md` 页头写着"资料库变动后请重跑脚本"，但**没有任何机制检查它是否过期**。用户往 `D:/PLC/GXwrok/` 里加一个工程、或在 GX Works3 里保存了某个工程，索引就会静默失真——和我们一直在治的"文档与事实脱节"是同一类病。

### 新增（`scan_library.py --check`）
- 只走**文件系统**：遍历 `*.gx3`，算 SHA-256 前 12 位，与索引页「二、工程清单」里记录的 SHA 比对。**不调 MCP、不启动 GX Works、不写任何文件。**
- 实测 **0.3 秒**比对完 23 个工程（相比全量重扫的约 85 秒）。
- 三类漂移都能报：
  - `内容已变：目录/工程 索引 xxxx → 实际 yyyy`
  - `文件系统有、索引没有（新增未索引）`
  - `索引有、文件系统没有`
- 退出码沿用既有约定：`0` 一致；`4` 不一致；`2` 根目录或索引缺失、索引里解析不到工程行。
- 新增三个纯函数便于测试：`parse_index` / `snapshot` / `diff_index`。

### 修正
- 索引页页头补一句用法，指向 `--check`，并写明"约 0.3 秒、不一致退出码 4"。
- `SKILL.md`、`scripts/README.md` 的 `scan_library.py` 说明补上 `--check`。

### 新增（回归）
- `ScanScriptsTests` 新增 4 项，回归总数 **94 → 98**：
  - `test_parse_index_extracts_project_rows`：能从 Markdown 表里取出 (工程, 目录) 与程序数。
  - `test_check_reports_clean_index`：一致时零问题。
  - `test_check_detects_content_change`：改文件内容 → 报「内容已变」。
  - `test_check_detects_added_and_removed`：新增 + 删除同时发生 → 两类都报。

### 验证
- 对真实资料库实跑：`索引与资料库一致：23 个工程`，0.308 秒，退出码 0。
- 临时目录构造三类漂移，均正确检出（未触碰真实资料库）。
- 十项自检 PASS；98 项回归通过；17 项 golden 通过；触发粗筛 30/30。

### 边界
- 只比对**文件指纹**，不比对程序清单内容。工程被保存后 SHA 变了但程序没变，它也会报"内容已变"——这是有意的保守设计，宁可误报也不漏报。
- 索引里记的是 SHA 前 12 位（48 bit），碰撞概率极低但不是零；这是索引页既有的展示口径，未改。
- 它只能告诉你"索引过期了"，不会自动更新；重跑仍需 `--out references/library-index.md`。

## [1.14.0] — 2026-11-27

本轮联网检索发现 **MCP 已于 2026-07-28 发布第 5 版规范，从有状态转向无状态核心**。本包 CLI 是自写 MCP 客户端，它说的是哪个协议版本此前从未写明，连不上时会归错因。

### 依据（2026-07-28 规范变更）
- 取消 `initialize` / `notifications/initialized` 握手，协议变为完全无状态。
- 移除会话 ID，每个请求独立，可部署在无服务架构上。
- 协议版本与客户端能力改由每个请求的 `_meta` 携带（`io.modelcontextprotocol/protocolVersion`、`io.modelcontextprotocol/clientCapabilities`）。
- 引入版本化扩展框架（MCP Apps、Tasks），强化 OAuth 2.0 适配。

### 修正（协议版本写成常量并标注边界）
- 原代码把 `"2025-06-18"` 直接写在 `initialize` 的参数字面量里。现提为常量 `MCP_PROTOCOL_VERSION`，另设 `MCP_STATELESS_SPEC = "2026-07-28"`，并在常量上方注明：本 CLI 走有状态路径，未实现无状态路径，原因是目标服务器（`gx3-mcp` 等）仍在 `2025-06-18` / `2025-11-25`。
- **故障识别**：`initialize` 返回 `-32601 Method not found` 时，错误信息追加"该服务器可能实现了无状态 MCP 2026-07-28 规范（已取消 initialize 握手），本 CLI 只走有状态 2025-06-18 路径"。此前这种情况只会抛一个裸的 JSON-RPC 错误，使用者无从判断。

### 新增（文档）
- `references/headless-cli.md` 新增 **五、MCP 协议版本边界**：写清本 CLI 的握手顺序、2026-07-28 的无状态变更、为什么暂不实现、以及**这条判断没有在真实 2026-07-28 服务器上实跑过**。
- 同页能力矩阵里"实测 321 方法"补上口径限定（`Get-Member` 口径；类型库业务方法为 302），与 `open-interface-catalog.md` 的引用纪律对齐。

### 新增（回归）
- `MCPTests` 新增 2 项，回归总数 **92 → 94**：
  - `test_initialize_method_not_found_hints_stateless_spec`：伪服务器对 `initialize` 返回 `-32601` → 错误里必须同时出现 `2026-07-28` 与 `2025-06-18`。
  - `test_protocol_version_constant_is_stateful`：常量必须是有状态版本，且不等于无状态版本号。
- 伪服务器新增 `init_stateless` 模式复现该错误码。

### 验证
- 十项自检 PASS；94 项回归通过；17 项 golden 通过；触发粗筛 30/30。
- 实际握手未变（仍是 `initialize` → `notifications/initialized`），`protocol_version` 字段仍回报 `2025-06-18`。

### 边界
- **未在真实的 2026-07-28 服务器上验证过**。本机没有这种样本，提示文案来自规范文本与 `-32601` 的语义推断。
- 要真正接入无状态服务器，必须另写一条无状态请求路径（每个请求带 `_meta`、不发 `initialize`），**只改常量是不够的**。
- 常量提取不改变任何行为，属于可读性与可测试性改进，不是兼容性升级。

## [1.13.0] — 2026-11-27

本轮先联网对齐 Anthropic 官方《Skill 编写最佳实践》，再按它的硬指标体检本包。结论：元数据全合规，**6 个参考页违反"超过 100 行必须有目录"**。

### 对齐依据（官方硬指标）
从 `platform.claude.com/docs/zh-CN/agents-and-tools/agent-skills/best-practices` 取到的可量化阈值：

| 项 | 要求 | 本包实测 |
|---|---|---|
| `name` 长度 | ≤ 64 字符，仅 `[a-z0-9-]`，不含 `anthropic`/`claude` | 23 字符，合规 |
| `description` 长度 | 非空，≤ 1,024 字符，不含 XML 标签 | 464 字符，合规 |
| `SKILL.md` 正文 | < 500 行 | 116 行，合规 |
| 参考文件目录 | **超过 100 行时须加目录** | **6 个不合规** |
| 引用嵌套深度 | 只有一层 | 合规（16 页全部直连 SKILL.md 路由表） |
| 路径分隔符 | 只用正斜杠 | 合规 |

### 修正（参考页缺目录）
给 6 个超过 100 行的参考页补 `## 目录`，条目由脚本从真实 `##` 标题生成，不手抄：

| 文件 | 行数 | 目录条目 |
|---|---|---|
| `open-interface-catalog.md` | 577 → 590 | 10 |
| `evidence-ledger.md` | 331 → 350 | 16 |
| `open-interface.md` | 228 → 240 | 9 |
| `library-index.md` | 197 → 204 | 4 |
| `gx3-and-tools.md` | 139 → 149 | 7 |
| `ai-agent-governance.md` | 101 → 110 | 6 |

生成脚本跳过围栏代码块，避免把 `open-interface.md` 里的 `# 64 位 pwsh 里执行` 这类 shell 注释误当标题。

### 新增（门禁 C7 扩展：长页目录）
- C7 从「目录层级」扩成「**目录层级 + 长页目录**」：`references/*.md` 超过 100 行且没有 `## 目录`/`## Contents`/`## TOC` 即报错。
- 阈值 100 直接取自官方文档，写在常量 `TOC_THRESHOLD` 里并注明出处。

### 新增（回归）
- `PackageCheckTests` 新增 2 项，回归总数 **90 → 92**：
  - `test_long_reference_without_toc_reports_c7`：120 行无目录 → 必须报 C7。
  - `test_long_reference_with_toc_passes_c7`：带 `## 目录` 的长页 → 不报 C7。

### 验证
- 反向验证：造一个 120 行无目录的参考页 → `[C7] 超过 100 行但没有目录（## 目录）`；删除后 PASS。
- 十项自检 PASS；92 项回归通过；17 项 golden 通过；触发粗筛 30/30。

### 边界
- 目录检查只看有没有 `## 目录` 这一节，**不校验目录条目与正文标题是否一致**——目录写歪、漏项、条目顺序错，它都看不出来。
- 100 行阈值是官方建议值，不是错误线；文件接近阈值时应当考虑拆分而不是硬加目录，这一点门禁无法判断。

## [1.12.0] — 2026-11-27

修一个**功能性缺陷**，不是文案问题：任务分类表漏了 4 个参考页，导致这些页永远不会被按需加载。

### 修正（路由覆盖缺口）
- `references/task-routing.md` 的任务分类表只写到 1.6.0 为止的参考页，1.7.0 之后新增的 4 页**没有入口**：
  - `library-index.md`（23 工程全库清单）
  - `library-instructions.md`（32 种功能指令 → 工程反查）
  - `open-interface.md`（官方 Open Interface 调用前置与阻塞）
  - `open-interface-catalog.md`（302 个方法签名）
- 后果很实际：用户问「库里哪些工程用了 ADPRW」或「`GXW3Call.dll` 怎么调」时，分类表给不出加载路径，只能靠 SKILL.md 的长段落里顺带提一句，命中率低。
- 补法：新增 **M 全库检索 / 指令反查** 一类（指向 `library-index.md` + `library-instructions.md`，并注明重扫脚本）；**J 工具治理** 追加 `open-interface.md`、`open-interface-catalog.md`。

### 新增（门禁 C6 扩展：参考页覆盖）
- C6 从「路由表每项指向的文件存在」单向检查，扩成**双向**：既查「路由目标不能悬空」，也查「每个 `references/*.md` 必须在任务分类表里出现」。
- 理由写进代码注释：分类表是「该加载哪个文件」的唯一判据，漏一行，那一页就永远不会被读到——等于死页。
- 任务分类表本身缺失时也报 C6，不再默认放过。

### 新增（回归）
- `PackageCheckTests` 新增 2 项，回归总数 **88 → 90**：
  - `test_reference_without_route_reports_c6`：加一个孤儿参考页 `orphan.md` → 必须报 C6。
  - `test_missing_task_routing_reports_c6`：删掉 `task-routing.md` → 必须报 C6。
- 测试夹具 `_make_pkg` 补建 `references/task-routing.md`，否则所有 C6 断言都会因"缺分类表"而假通过。

### 验证
- 反向验证：临时放一个孤儿参考页 `_orphan_test.md` → `[C6] 参考页无路由入口：_orphan_test.md`；删除后 PASS。
- 十项自检 PASS；90 项回归通过；17 项 golden 通过；触发粗筛 30/30。

### 边界
- 覆盖检查只看「文件名是否在 task-routing.md 里出现过」，不判断它被放进了哪一类、分到的那一类对不对。路由**分得准不准**仍需人读。
- 它防的是"新增参考页忘了挂入口"，不防"挂了但挂错类别"。

## [1.11.0] — 2026-11-27

把「人工读出来的缺陷」变成「机器每次都会拦的断言」。上一轮修掉的两类问题——文档写「71 项」而实际 82、`§章节` 引用指向不存在的节——此前全靠肉眼比对，这一轮改成门禁的一部分。

### 新增（门禁 C4 扩展：项数自证）
- `package_check.py` 的 C4 从「版本号一致」扩到「**版本 + 项数一致**」：直接从源码数 `def test_` 个数（`evals/test_mitsubishi_mcp_cli.py` → 回归项数，`tests/run_golden.py` → golden 项数），再扫所有 `.md` 里的「N 项…回归」「N 项…golden」声明，不等即报错。
- 设计取舍：**只校验有声明的地方**。没写项数不算错，这样最小测试夹具不必为了通过门禁而编造数字，门禁也不会与夹具耦合。
- 间隔字符类排除「项」，否则「82 项回归 + 17 项 golden」会被 golden 规则跨句读成「82 项 golden」——这个误报在开发时真的出现了，已修并加断言守住。

### 新增（门禁 C2 扩展：章节锚点）
- C2 从「相对引用存在」扩到「**相对引用 + 同文件章节锚点存在**」：扫 `§十四` 这类引用，对照本文件 `## 十四、` 标题，对不上即报错。
- 归属规则：行内出现别的 `.md` 文件名时**跳过不猜**。因为 `§十五` 可能属于被引用的 `evidence-ledger.md` 而不是当前文件，猜错会制造误报。代价是跨文件锚点未被覆盖，这一点写进边界。

### 新增（回归）
- `PackageCheckTests` 新增 6 项，回归总数 **82 → 88**：
  - `test_stale_regression_count_reports_c4`：文档写 82、源码只有 1 个 test → 必须报 C4。
  - `test_matching_count_passes_c4`：项数一致、以及完全不声明项数 → 都不报错。
  - `test_adjacent_counts_not_cross_read`：「1 项回归 + 1 项 golden」不得被跨句误读。
  - `test_broken_anchor_reports_c2`：`§三` 但只有 `## 一、` → 必须报 C2。
  - `test_valid_anchor_passes_c2`：锚点存在 → 不报。
  - `test_cross_file_anchor_not_guessed`：行内出现别的 md 文件名时不得误报。

### 验证
- 新增检查先在真实包上跑出**唯一一处**误报（跨句读 golden），修完再跑：PASS。
- 反向验证两条都成立：把 `gx3-and-tools.md` 的「82 项」改回「71 项」→ `[C4] 回归项数与源码不符：文档写 71，源码实际 82`；把 `§十五` 改成 `§二十` → `[C2] 章节锚点不存在：§二十`。两者均已还原。
- 加完 6 项测试后未改文档时，门禁**自动列出全部 3 处待同步位置**（`SKILL.md`、`gx3-and-tools.md`、`scripts/README.md`），这正是它要替代的人工 grep。
- 十项自检 PASS；88 项回归通过；17 项 golden 通过；触发粗筛 30/30。

### 边界
- 项数检查只覆盖「回归」和「golden」两类，且依赖「N 项…关键字」这一中文句式；换写法（如「测试共 88 条」）不会被识别，等于漏检而非误检。
- 跨文件章节锚点未校验；锚点是否指对了那一节，仍需人读。
- 这是**文档自洽性**检查，不验证任何工程行为。它防的是「说明和实现对不上」，不是「实现本身错」。

## [1.10.0] — 2026-11-27

本轮不做功能扩展，只做**质量收敛**：把 1.7.0–1.9.0 新增的三个脚本纳入门禁与回归，修掉文档里的版本漂移与数字漂移。

### 新增（回归覆盖）
- `evals/test_mitsubishi_mcp_cli.py` 新增 `ScanScriptsTests` 共 **11 项**，直接加载 `scan_library.py` / `scan_instructions.py` / `record_golden_multi.py` 做纯函数级测试，不碰 GX Works：
  - `scan_instructions.parse_ld`：触点、线圈、功能指令、FB 调用块名、软元件前缀优先级（`SM`/`SD` 先于 `S`/`D`）。
  - `scan_library.read_programs`：正常列表解析、CLI 报错透传、空输出不崩。
  - `record_golden_multi`：canonical 序列化与 key 顺序无关。
  - 两个 `parse_ld` 实现（`scan_instructions` 与 `record_golden_multi`）返回结构必须一致。
- 回归总数 **71 → 82 项**。

### 修正
- `scan_instructions.parse_ld` 补 `end_present` 字段，与 `record_golden_multi.parse_ld` 对齐；否则两份解析结果无法直接比对。
- `scripts/package_check.py`：
  - `TEXT_SUFFIXES` 加入 `.ps1`，否则 `open_interface_probe.ps1` 不被收集，C8 会误报"工具依赖缺失"。
  - `REQUIRED_TOOLS` 从 8 项扩到 **13 项**，补齐 `scan_library.py`、`scan_instructions.py`、`open_interface_probe.ps1`、`record_golden_multi.py`、`golden_multi_project.json`。
- 测试夹具 `_make_pkg` 同步补齐 5 个新必需资产，默认版本改为 `1.10.0`（否则 C8 扩展后 2 项回归失败）。
- **302/321 口径自相矛盾（重要）**：`SKILL.md` 铁律 3 还留着 1.5.0 的错误结论——"第三方 README 称 302 个方法，与本机 321 不一致，本包以实测为准"，等于用 321 否证 302；而同一文件的铁律 16 已按 1.6.0 的结论写成"两个口径都对、不能混用"。读者先撞上铁律 3 就会得出错误判断。现统一为：类型库口径 **302** 个业务方法、`Get-Member` 口径 **321** 个（多出 19 个属性访问器），并指向 `references/open-interface-catalog.md` §一。
- **引用纪律补齐**：`headless-cli.md` 只写"321 方法"、`github-directions-2026-11-27.md` 只写"321 个 IDispatch 方法"，都缺口径限定，违反 catalog 自定的"说 321 必须带 GX Works3 1.130L + 32 位宿主 `Get-Member`"纪律。两处均补上口径说明。
- **标题版本漂移**：`open-interface.md` 写「（1.5.0）」但 1.6.0 已改过内容；`headless-cli.md`、`tool-limitations.md` 写「（1.2.0）」已落后 8 个版本。三处标题的版本号统一换成「（实测基线 2026-11-27）」，避免再随版本升级而失效。
- `SKILL.md`、`scripts/README.md`、`references/gx3-and-tools.md` 的「71 项」统一改为「82 项」。

### 验证
- 目录与 zip 十项自检 PASS；**82 项回归通过**；**17 项 golden 通过**；触发粗筛 30/30。
- 回归实跑：`Ran 82 tests in 5.068s` / `OK`。

### 边界
- 新增的 11 项是**纯函数测试**，只验证解析规则，不验证 GX Works3 的真实编译语义。它们能挡住"正则改坏"，挡不住"规则本身就理解错了"。
- 标题里的日期是实测基线，不是内容冻结日；内容改动靠 CHANGELOG 追溯，不靠标题版本号。

## [1.9.0] — 2026-11-27

### 新增（多工程 golden）
- `tests/record_golden_multi.py`：录制多工程基准。`--check` 只比对不写文件（退出码 4 表示与现有基准不一致）。脚本头部明确写"重录 = 接受当前解析为新基准"，防止解析退化被"重新录制"掩盖。
- `tests/golden_multi_project.json`：冻结三类语法的实读事实。
  - `ModbusRtu/通信.gx3` → 3 梯级，指令 `ADPRW`，SHA `14bacbec…`
  - `我的程序/模拟量输入.gx3` → 1 梯级，指令 `DEDIV`/`INT2FLT`/`MOV`，SHA `ed4c940e…`
  - `三菱程序/三菱子程序.gx3` → 8 梯级，指令 `CALL`/`FEND`/`SRET`，SHA `53e4329d…`
- `tests/run_golden.py` 新增 `MultiProjectGoldenTests`（6 项：schema 与目标、指纹、程序形状、梯级数、指令集合、验证层与 canonical 确定性）。**原有 11 项断言与 `golden_gx3_read.json` 完全未改**，零回归风险。
- golden 总数 **11 → 17 项**。

### 修正
- `references/gx3-and-tools.md` 里写"65 项回归"，实际早已是 71 项，改为 71。
- `SKILL.md` 与 `scripts/README.md` 的 golden 项数同步为 17。

### 已排除的方向
- **不做 docx 笔记索引**。实测这些笔记主体是截图：`FX5U模拟量.docx` 有 0.5 MB 却只有 10 个段落；`三菱FX5U笔记.docx` 有 61.8 MB、251 张图，而 `word/document.xml` 仅 0.4 MB。没有 Word 标题样式（`pStyle` 为空），文字层提取不出内容，做索引无意义。

### 验证
- 目录与 zip 十项自检 PASS；71 项回归通过；**17 项 golden 通过**；触发粗筛 30/30。
- `record_golden_multi.py --check` 实跑：与现有基准一致（canonical `fa3ea9ce…`）。

### 边界
- 多工程 golden 锁的是**解析结果**（梯级数、指令集合、SHA），不是程序正确性。工程被 GX Works3 保存后 SHA 必变，应重录而非改断言。
- `devices` 统计只含触点与线圈，**不含功能指令的操作数**（`通信.gx3` 里 ADPRW 的 X0/Y0/M0 不计入）。

## [1.8.0] — 2026-11-27

### 新增（指令对照）
- `scripts/scan_instructions.py`：逐工程 `listar_programas` + 逐程序 `leer_ld`，从 ASCII 梯形图提取功能指令助记符与软元件类型，输出「指令 → 工程」反查表。识别三类语法：基本触点 `[X0]`/`[/X1]`、功能指令 `[ADPRW K1 ...]`、FB 调用 `[FB 名 ...]`。
- `references/library-instructions.md`：首份指令对照快照。**23 个工程全部成功，提取 32 种功能指令**。
  - 高频：`ZRST` 9、`OUT` 8、`SET` 8、`MOV` 7、`FEND` 6、`CALL` 5、`DHCMOV` 5、`FMOV` 5、`RST` 5、`SRET` 5
  - 专项：`ADPRW`（Modbus，仅 `通信`）、`DDRVI`/`DDRVA`/`DDSZR`/`DPLSY`（定位，仅高速脉冲组）、`DHSCR`/`DHSCS`/`HIOEN`（高速计数器）、`EI`/`IRET`（中断，仅 `三菱运料系统`）、`STL`/`RETSTL`（步进，仅 `三菱顺序控制`）、`DSIN`/`DCOS`/`DTAN`/`DEDIV`/`DEMUL`/`INT2FLT`（浮点）
  - `MCR` 只在 `三菱主控嵌套`/`三菱主控未嵌套` 成对出现，正好是主控指令的教学样本
  - `三菱练习1` 与 `我的程序/练习1` 无功能指令，纯触点/线圈，适合讲组合逻辑与自锁
- 附「软元件 → 工程」反查：`SM` 21 个工程、`Y` 17、`X` 14、`M` 10。

### 验证
- 目录与 zip 十项自检 PASS；71 项回归通过；11 项 golden 通过；触发粗筛 30/30。
- 全库扫描实跑：23/23 成功，梯级数合计与各工程 `leer_ld` 输出一致。

### 边界
- 属**验证层第 5 层**（第三方解析器实读 LD）。指令助记符来自文本正则，不代表编译通过、不代表程序正确。
- FB 只记块名（`三角函数`、`二元一次方程`），不展开内部实现。
- 梯级数来自 `R<n>` 行计数，跳转/分支结构可能让实际梯级数与显示行数不完全对应。

## [1.7.0] — 2026-11-27

### 新增（全库索引）
- `scripts/scan_library.py`：扫描资料库全部 `.gx3`，逐个调只读 `listar_programas`，输出 Markdown 索引或 JSON。读前后核 SHA-256，不改工程。单个工程失败不中断，退出码 3 汇总失败清单。
- `references/library-index.md`：首份全库快照。**23 个工程全部读取成功，29 个程序条目**，分 4 个目录（`三菱程序` 11 个 / `我的程序` 8 个 / `三菱高速脉冲` 3 个 / `ModbusRtu` 1 个）。含按目录汇总、工程清单（大小 + SHA-256 前 12）、每个工程的程序 id 明细。
- 索引页明确标注口径：程序条目 = `listar_programas` 返回行数，不等于梯级数、不等于程序正确；读取成功只到**验证层第 5 层**；SHA 是扫描时点快照，GX 保存后必变。

### 修正
- 资料库目录里混入一个 `三菱练习1.gx3.bak-20261127-140326`（1.5.0 那次只读打开的备份）。已核对与原文件 SHA 一致后移出资料库，资料库内无 `.bak` 残留。

### 验证
- 目录与 zip 十项自检 PASS；71 项回归通过；11 项 golden 通过；触发粗筛 30/30。
- 全库扫描实跑：23/23 成功，`我的程序/练习1.gx3` 的 SHA 前 12 位 `0ec10479c61c` 与 golden 记录一致。

### 边界
- 索引只记录"有几个程序条目"，**不记录程序内容**。要看梯级得按工程单独调 `leer_ld`。
- 程序 id 是 `gx3-mcp` 解析出的内部标识，不是 GX Works3 界面上的程序名。

## [1.6.0] — 2026-11-27

### 修正（重要）
- **上一版说「302 这个数字不成立」是错的。** 用 `py-gxw3call` 的 `typelib.py` 解析规则在本机重算类型库（纯文本解析，64 位 Python 即可，不加载 DLL），六个业务接口的业务方法合计 **89+163+14+1+9+26 = 302** —— 第三方 README 那个数字有依据。
- **两个数字都对，只是口径不同**：类型库口径 **302**（去掉 `IUnknown`/`IDispatch` 的 7 个槽）；32 位宿主 `Get-Member` 口径 **321**（多 19 个，集中在 Project +15、View +3、Communication +1）。今后引用必须说明口径。

### 新增
- `references/open-interface-catalog.md`（73 KB）：**302 个业务方法的完整签名**，带 vtable 索引与参数方向；**120 个结构体索引**（含 7 个关键结构体的逐字段表：`ST_PRODUCT_INFO`、`_ST_OBJNAME`、`_ST_GXW3_DEVNAME`、`_ST_UNIT_DATA`、`_ST_PLC_FILE_DATA`、`_ST_CONNECTION_INFO` 等）；含 302/321 口径对照表与使用纪律。
- `open-interface.md` 新增第四·五节「第三方封装的架构与已暴露的厂商缺陷」：64 位主 + 32 位 worker + socket；零依赖（纯 `ctypes` vtable 直调）；`find_python32()` 只认 `GXW3CALL_PYTHON32` 或 uv 的 `cpython-*-windows-x86`（本机都没有，故 A 路必须装）。

### 审计发现的两个厂商 DLL 缺陷（第三方实测记录，本包未复现）
- **越界写**：`GetDefaultConnection` 按类型库只声明 504 字节，实际写到 4600 字节以外，4 KB 缓冲直接把 worker 打崩；现靠 64 KB padding 硬扛。这是厂商 DLL 的缓冲区缺陷，不是第三方包的 bug。
- **句柄继承**：`GXW3.exe` 持有继承来的句柄不放，管道读端永远等不到 EOF；worker 的 stdout/stderr 必须重定向到文件。

### 其他记录
- `_ST_PLC_FILE_DATA` 类型库按自然对齐算 568 字节，**原生侧按 pack 1 读 561 字节**，写结构体必须用 561 布局。
- `ExportProjectXml` 返回 `0x1901` 时**文件有效** ⇒ 再次印证"返回码 0 不证明成功，非 0 也不必然失败"。
- `ImportPlcFormatData` 传正斜杠路径返回 `0x0601100b`；client 对所有 `*Path`/`*Folder` 参数自动 `abspath`。
- Product 类列表查询用全零 callid 即可，不需要打开工程。

### 验证
- 目录与 zip 十项自检 PASS；71 项回归通过；11 项 golden 通过；触发粗筛 30/30。
- 类型库重算结果：8 个接口、120 个结构体、302 个业务方法。

### 边界
- 验证层仍是**第 2 层**（依赖在位 + 对象可建），工程一次未打开。
- 未安装 `py-gxw3call`、未装 32 位 Python、未运行任何新工具；审计只读源码。

## [1.5.0] — 2026-11-27

### 新增（方法表实测）
- **在 32 位宿主里真正建了对象**：6 个 coclass 全部实例化成功，共 **321 个 IDispatch 方法** —— Project 104 / Communication 164 / View 29 / Product 14 / Session 9 / Transmitter 1（GX Works3 `1.130L`）。耗时 1–217 ms，无弹窗、无 GX 进程残留。
- **`GetOpenIFVersion` 实测返回 35**。第三方记录 1.123D 为 33 ⇒ 该值随 GX Works3 版本增长，可作版本对照探针。这也是唯一一个不带 `byte[32] lpbCallID` 的业务方法，所以只有它能调通。
- `scripts/open_interface_probe.ps1`：32 位宿主里做只读普查（6 类方法数 + `GetOpenIFVersion`），64 位宿主直接报 `need_32bit_host` 退 4。不打开工程、不调带 callid 的方法、不写文件。**须存 UTF-8 with BOM**。
- `references/open-interface.md` 全面重写：实测数据 / 第三方 dump / 第三方实测三层来源分开标注；关键 TypeLib 签名；Project 104 方法按六关分类；三条可行路径成本对比；安全阶梯更新为"`pbIsReadOnly=1` + 副本"。

### 修正
- **`302` 这个数字不成立**。本机实测 **321**（含每类 7 个 `IDispatch` 基础方法）。第三方 README 与实测差 19，可能是版本或统计口径差异，**不判定谁对**；今后引用必须带版本号与来源。
- 上一版说"调用必须换 32 位宿主"，容易被读成"得装 32 位 Python"。实际本机 SysWOW64 自带 32 位 Windows PowerShell 就够，**无需另装解释器**。
- 上一版说"方法名拿不到"已过时：方法表已实测，签名从第三方 TypeLib dump 取得（标注二手）。

### 已定位的阻塞
- **`byte[32] lpbCallID` 是硬阻塞**。所有实质方法都带这个定长数组参数，后期绑定（`IDispatch::Invoke` + `VARIANT`）无法表达，四种传法全部 `DISP_E_BADVARTYPE (0x80020008)`。`Initialize($null)` 另报空引用。失败发生在封送阶段，GX Works3 未启动，**无副作用**。这不是权限/架构/注册问题，是绑定层能力缺口。
- 因此 `OpenProject` / `BuildProject` / `RebuildProject` / `GetPOUNames` **全部未验证**，一次工程都没打开过。

### 验证
- 目录与 zip 十项自检均 PASS；**71 项回归通过**（新增 3 项：脚本存在且带 BOM、6 个 CLSID 齐全、64 位守卫且不含 Open/Build/Save/DeviceWrite）；11 项 golden 通过；触发粗筛 30/30。
- 实测记录：`Project 104 / Session 9 / Communication 164 / Transmitter 1 / Product 14 / View 29 / 合计 321`，`GetOpenIFVersion = 35`。

### 边界
- 验证层仍是**第 2 层**（依赖在位 + 对象可建），未到第 5/6/7 层。
- 本机 `GPPW3\Doc` 下 57 本 `.ema` 官方手册全是 FB 参考/编程/用户手册，**没有 Open Interface 参数手册**，参数语义无法从本机文档取得。
- 旁证：`GPPW3\LLVM\18.1.6` 表明 GX Works3 内置 Clang 18.1.6 作 ST 编译后端；这只说明后端存在，不说明任何一次编译成功。
- 未安装 `py-gxw3call`，未装 32 位 Python，未下载任何软件，未改 MCP 配置。

## [1.4.0] — 2026-11-27

### 新增（Open Interface 调用前置）
- `references/open-interface.md`：把"通道在位"变成"能不能调、怎么安全调"。含已确认事实表、7 个 CLSID、三条硬约束（`Programmable` ⇒ IDispatch、无 ProgID/Interface 键 ⇒ 只能 CLSID+IID、Apartment ⇒ 调用线程须 STA）、**32 位宿主硬前提**、五步安全调用阶梯（含每步观察点与停止条件）、"还没做到什么"与报告模板。
- **架构阻塞（确认事实）**：`GXW3Call.dll` 是 PE32（x86），本机 Python 3.13.14 为 64 位，按名字加载直接 `OSError [WinError 193] %1 不是有效的 Win32 应用程序`（在 `LoadLibrary` 架构检查处失败，未进入 `DllMain`）。⇒ 调用必须换 32 位宿主，这是架构边界不是配置问题。
- **注册脚本一手数据**：解析 DLL 的 7 个 `REGISTRY` 资源（`DllRegisterServer` 要写的键），确认 6 个业务类均带 `ForceRemove Programmable`，`CompReg` 没有；全部 Apartment；脚本内无 ProgID、无 Interface 键、无 TypeLib 项。
- `scripts/check_mitsubishi_tools.py`：新增 `_pe_machine()` 与 `host_bits()`，输出 `arch` / `host_bits` / `host_compatible`，不匹配时明确提示"调用需同架构宿主"。纯 PE 头读取，不加载 DLL。
- `references/evidence-ledger.md` §十五：记录注册脚本结论、类型库资源（143 968 字节 `MSFT`）、名称表启发式扫描失败、架构阻塞与 `WinError 193` 原文。
- 回归 65 → **68 项**：新增 3 项（PE 头架构识别、非 PE 与缺失文件返回 None、宿主兼容性随架构变化），用合成 PE 头字节，不碰真实 DLL。

### 修正
- 上一版多处写"未加载 DLL"，本轮精确化为：**未加载成功**（一次按名字加载被架构检查挡在 `LoadLibrary` 前，`WinError 193`，未进入 `DllMain`），仍不宣称任何方法可用。
- 不再尝试手工解析 `MSFT` 类型库：名称表启发式只捞到 1 段连续标识符（`CompRegW`），不可靠 ⇒ **"302 方法"仍标文档判断**，包内不出现任何"已验证方法数"。

### 验证
- 目录与 zip 十项自检均 PASS；68 项回归通过；11 项 golden 通过；触发粗筛 30/30 通过。
- `check_mitsubishi_tools.py` 实跑：`6/6 coclass 已注册`、`DLL 架构 x86 / Python 64 位（不匹配）`。

### 边界
- 验证层仍是第 2 层（依赖在位），未 CoCreateInstance、未调用任何方法、未启动 GX Works3。
- 未安装 `py-gxw3call`、未下载软件、未改 MCP 配置或信任状态、未连接真机。

### 为什么是 1.4.0
新增一份操作化前置页与一个架构探测能力（含 3 项回归），把"能不能调"从猜测变成可核对判断；属向后兼容增量。

## [1.3.0] — 2026-11-27

### 新增（官方 Open Interface 本机确认）
- **事实升级**：`C:\Program Files (x86)\MELSOFT\GPPW3\GXW3Call.dll` 本机在位（1 006 080 字节，SHA-256 `c6176ad943ff6964cd33495371e21db4570706b6c5f57109a308b100080b8aae`，2026-10-02）；注册表 8 个 CLSID 的 `InprocServer32` 指向它，其中 6 个业务 coclass（Project / Session / Communication / Transmitter / Product / View）均为 Apartment、Version 1.0、共用 TypeLib `{B315BAD7-5F04-4D1B-9689-EA2F41BC5BF4}`、**无 ProgID**。GX Works3 `1.130.04600`、GX Works2 `1.635.00001`。
- **PE 导出表澄清**：该 DLL 只导出 5 个标准 `Dll*` 入口且有 `.orpc` 段 ⇒ 是 COM 进程内服务器；"302 方法"是 COM 接口方法，**不是 C 导出函数**，不能按名字直接 `ctypes` 调用，必须先 `DllGetClassObject` / `CoCreateInstance` 并按 CLSID 建实例。
- `scripts/check_mitsubishi_tools.py`：新增官方 Open Interface 探测（DLL 在位 + 6 coclass 注册 + SHA-256 + TypeLib），`--deep` 全表扫 CLSID（本机约 0.6 秒）用于换 GX Works3 版本后核对 GUID。只读文件与注册表，**不加载 DLL、不建 COM 实例、不调用任何方法**。
- `references/evidence-ledger.md` §十四：完整记录版本、DLL 指纹、8 个 CLSID 表、"证明了什么 / 没证明什么"、可复现命令。
- 回归测试 60 → **65 项**：新增 `OpenInterfaceProbeTests` 五项（缺 DLL 返回 None、只计已注册类、摘要与大小随文件、TypeLib 取自 Project CLSID、CLSID 表格式），全部用注入查表与临时文件，不读真实注册表。

### 修正
- `py-gxw3call` 状态从"文档判断 / 未安装未运行"改为"**通道确认事实 / 方法未调用**"；302 方法与语义仍属文档判断。
- `SKILL.md` 铁律 3 / 16、`tool-limitations.md`、`headless-cli.md`、`ai-agent-governance.md`、`github-directions-2026-11-27.md` 同步该分级，避免把"通道在位"读成"能力可用"。

### 验证
- 目录与 zip 十项自检均 PASS；65 项回归通过；11 项 golden 通过；触发粗筛 30/30 通过（新增 2 个官方接口正例，description 补 `GXW3Call.dll` 关键词）。
- `check_mitsubishi_tools.py` 实跑：`6/6 coclass 已注册`；`--deep` 扫出 8 个 CLSID，与 PowerShell 独立核对结果一致。

### 边界
- 验证层仍是**第 2 层（依赖在位）**，不是第 6 层：未加载 DLL、未建 COM 实例、未调用任何方法、未启动 GX Works3。
- 未安装 `py-gxw3call`，未下载任何软件，未改 MCP 配置或信任状态，未连接真机。

### 为什么是 1.3.0
新增一个可复现探测能力（依赖闸 + 5 项回归）并修正一处事实分级，属向后兼容增量；不改工具白名单与真机边界。

## [1.2.0] — 2026-11-27

### 新增（GitHub 一手核实 → 方向落档）
- `references/github-directions-2026-11-27.md`：五个仓库的快照标识（README / LICENSE / 根目录 blob SHA、HEAD commit、星数）、镜像判定证据、五条核心发现、七项可迁移方向与优先级、六条明确不采纳。
- **修正旧结论**：此前多处写"没有官方 Openness 式工程 API"。准确说法是**没有官方工程 MCP**，但 GX Works3 有官方 Open Interface（`GXW3Call.dll`）与 **IEC 61131-10 XML 导入**两条官方通道。`SKILL.md` 铁律 3、`headless-cli.md` §二、`pitfalls.md` 003 已同步改写。
- 新增铁律 16「官方通道也要过六关」：返回码 0 只表示调用返回；XML 导入成功只表示工程接受了文本，不是原生编译、不是程序正确、不是真机行为。
- `ai-agent-governance.md` §四新增 5 行登记（`py-gxw3call`、`ai-st-gxworks3`、`rungkit`、`gxworks3-bridge` 为"文档判断 / 未装未运行"；`gx-trace` 为"不装"），并把镜像段从笼统"待确认"改为**分级陈述**。
- **镜像 B 级首次实证**：`agentthink/gx-trace` 与 `purinzan/gx3-cli-mcp` 根目录 8 个文件 blob SHA 完全相同（含 `LICENSE`、`AGENTS.md`、`run_tests.py`），核心目录不同 → B 高度疑似，两个仓库只算一个来源，star 4 与 10 不相加。
- `tool-limitations.md`：新增 Open Interface / XML 导入 / `rungkit` 三行能力边界，全局限制补一条"返回码不等于结果"。
- `headless-cli.md`：能力矩阵新增"生成 ST 送进 GX Works3""脚本化创建工程 / rebuild"两行；用词纪律补"写工具自报未做转换（`compilation=not_run`）胜过承诺无副作用"。
- `pitfalls.md`：新增 029「XML 导入 ≠ 编译通过」、030「返回码 0 ≠ 操作成功」；修正 003 与现行实读结论冲突的旧表述。

### 验证
- 目录与 zip 十项自检均 PASS；60 项回归通过；11 项 golden 通过；触发粗筛 28/28 通过。
- 桌面副本与用户级安装副本同步，新版 zip 排除 `__pycache__`。

### 边界
- 本轮只升级"路径认知"（第 6 层从"只能人工"改为"有官方 API 候选，未验证"），**不升级任何验证层**：`gx3-mcp` 仍是第 5 层，其余仍是第 4 层。
- 未安装、未运行任何新工具；未启动 GX Works、未连接真机、未改 MCP 配置或信任状态。
- 星数是 2026-11-27 快照，仅作流行度提示，未参与任何采纳判断。

### 为什么是 1.2.0
新增方向页与官方通道边界，并修正一处事实性旧结论，属向后兼容的能力与准确性增量；不改工具白名单与真机边界。

## [1.1.0] — 2026-11-27

### 新增（迁移 Smart200 优化路线）
- `references/ai-agent-governance.md`：六关执行清单（准入/只读/原生编译/差异提案/仿真/真机）、状态标签与八级验证层、镜像三级判定、第三方能力报告模板。只迁移治理方法，不引入西门子规则或商业/登录工具。
- `references/tool-limitations.md`：逐项写清 `gx3-mcp` 各工具、`gx3-read`、`gxworks-agent` ST 自检、bridge / GX Works2 MCP、协议库与 GX Simulator3 抓什么 / 不抓什么；明确"工具提示不等于缺陷"。
- `references/headless-cli.md` + `scripts/README.md`：命令速查、退出码与"真纯 CLI / IDE 自动化 / 临时文件副作用"分层表；bridge 的 ST 读写不再被工具枚举冒充。
- `tests/run_golden.py` + `tests/golden_gx3_read.json`：11 项 golden 断言，冻结「练习1.gx3」已记录的实读事实（4 梯级 + END、SHA-256、29 程序基线、工具枚举数、验证层边界）；纯文本、不启动 GX Works。
- `package_check.py` 从七项扩到十项：新增 C8 工具依赖齐全、C9 所有 `.py` 语法可编译（只编译不执行）、C10 golden 夹具 schema/哈希有效；回归测试从 57 增至 60 项。

### 验证
- 目录与 zip 十项自检均 PASS；60 项回归通过；11 项 golden 通过；触发粗筛 28/28 通过。
- 桌面副本与用户级安装副本同步，新版 zip 排除 `__pycache__`。

### 边界
- golden 只防已记录事实退化，不替代 GX Works3 原生编译、仿真回读或真机行为；第三方仓库未取得全树 blob SHA，镜像结论保持"待确认"。
- 不变：学习路径、工具白名单、不下载/不上传/不启停/不写值、MCP 信任设置。

### 为什么是 1.1.0
新增治理、限制清单、golden 门禁与命令速查，属向后兼容的能力增量；不改既有技术结论和真机边界。

## [1.0.9] — 2026-11-27

### 加固
- 发布自检补齐 zip 单顶层 / 越界路径 / `.pyc` 检查、SKILL/CLI/CHANGELOG 跨文件版本一致检查、路由表资源解析；C2 同时检查 `.md` 里的 `.py` / `.json` 引用。新增 6 个临时目录单测。
- 回归测试常规超时从 1 秒提到 5 秒，刻意超时用例保留原值；连续三次全绿，用例数从 51 增至 57。
- 触发评测支持 `--min-hits` 与 JSON 汇总，新增 4 正例 + 2 反例，24/24 通过。
- 环境探测修正过时的 ST 前端缺件文案，并明确“语法前端可用”不等于语义核实或原生编译通过。

### 为什么是 1.0.9
只改自检、测试、评测与文案，不改学习路径、工具白名单或真机边界，属向后兼容补丁。

## [1.0.8] — 2026-11-26

### 加固
- 合并 stdio 会话处理；分离 stdout 协议与 stderr 日志，及时检测 EOF；启动失败、JSON-RPC error、畸形结果均返回结构化失败，退出收尾等待并关闭管道。
- 工具枚举支持分页合并去重并拒绝重复游标；统一客户端版本号，支持 gx3-read 合计超时参数。
- gx3-read 在服务启动前执行工具白名单和文件/程序 id 预检，读取前后核验 SHA-256、大小、mtime_ns；不一致或无法复核时停止，不自动回滚。
- 自检 JSON 支持多行对象并校验布尔 ok；all 单项异常不再中断其余检查。

### 回归与实读
- 新增 `evals/test_mitsubishi_mcp_cli.py`：51 个标准库回归测试全部通过，使用 mocks 和内联伪 MCP，不访问真实工程或设备。
- 「练习1.gx3」实读 4 个梯级和 END；读取前后 SHA-256、493039 字节大小及修改时间一致，integrity.unchanged=true。

### 文档修正
- task-routing.md 删除“gx3 不可离线解析”旧结论，明确官方手册优先，工程文件名只用于定位。
- 纠正协议库数量及标签证据口径；明确 agent-smoke 会创建临时工程，白名单只约束 CLI、完整性检测不是防写沙箱。
- 用户级安装副本作为维护源，桌面副本与新版本压缩包同步；不更改 MCP 信任设置或真机配置。

## [1.0.7] — 2026-11-26

### 新增
- `mitsubishi_mcp_cli.py` 增加 `gx3-read` 命令，可通过 MCP stdio 调用白名单只读工具：`listar_programas`、`leer_st`、`leer_ld`、`leer_etiquetas`、`revisar_ld`、`referencia_cruzada`。写程序、写 PLC、删梯级等工具一律不在白名单。
- 实测 `gx3-read` 可输出程序清单、完整梯形图文本、标签结果与 Y0 交叉引用，均为 JSON。
- 新增实读证据：「练习1.gx3」无用户标签；Y0 在 R1 同时作为线圈和常开触点出现。

### 变更
- SKILL.md 路由表与本地工具段加入 `gx3-read`；`references/gx3-and-tools.md` 与 `evidence-ledger.md` 同步 CLI 用法和实读证据。

### 为什么是 1.0.7
只增加只读 CLI 入口和证据，不改变学习路径或工具边界，属向后兼容补丁。

## [1.0.6] — 2026-11-26

### 新增：从工具枚举升级到实读验证
- `gx3-mcp` 对本机 `D:/PLC/GXwrok/` 的 **23 个 `.gx3` 全部 `listar_programas` 成功**：共 29 个程序，全部为 LD，无 ST，零解析错误。
- 对「我的程序/练习1.gx3」实读 `leer_ld`，得到 4 个梯级文本（X0/X1/X5/X7/Y2 → Y0，X2/X3/X5/X7/Y3 → Y1，X10/X6 → Y2，X11/X6 → Y3），并调用 `revisar_ld` 得「Sin problemas en 4 renglones」。
- 对 29 个程序跑 `revisar_ld`：21 个无提示，8 个有启发式提示（双线圈、SET 无 RST、输出只读未写等）。这些是工具提示，不等于缺陷，须在 GX Works3 复核。
- 本地资料库确认无 `.gxw`/`.gx2` 工程，因此 GX Works2 侧工具没有可做同等级实读的本机样本；不虚构读取结果。

### 变更
- SKILL.md 使用原则与铁律 2 从"尚未实读"改为"已实读程序清单与梯形图文本，但不夸大参数/标签/编译状态"。
- `references/gx3-and-tools.md` 与 `references/evidence-ledger.md` 增加实读证据与限制。

### 为什么是 1.0.6
只把已验证能力写得更准确，不改变学习路径和工具边界，属向后兼容补丁。

## [1.0.5] — 2026-11-26

### 新增
- 继续核实证据台账剩余 MCP 候选并安装符合条件的：
  - `Links2008/gxworks2-mcp` 0.1.1（MIT）装到独立 venv（`ui,native` extras），MCP 初始化通过，51 工具；
  - `Wayan123/multi-plc-agent` 0.5.0（Apache-2.0）装核心包，配置仅启用 GX Works2 后端后，MCP 初始化通过，52 工具。
- `scripts/mitsubishi_mcp_cli.py` 增加 `gxworks2-tools`、`multiplc-tools` 两个只读命令；`all` 汇总覆盖五个工程 MCP。
- `scripts/check_mitsubishi_tools.py` 的 `oss_tools` 增加 `gxworks2-mcp` 与 `multi-plc-agent` 探测。
- 用户级 `mcp.json` 追加 `gxworks2` 与 `multi-plc` stdio server，保留原有 `smart200`、`gx3`、`gxworks3`、`gxworks-agent` 四项。

### 明确不装
- `Bibin-VR/GXBridge-MCP`：仓库明确写 proprietary、源码不公开。
- `YudaiKitamura/mcpx-mcp-server`：MIT，但需 Docker + Docker Compose，并要求真机 PLC IP/端口与写软元件配置；当前无真机，暂不装。

### 为什么是 1.0.5
只新增经许可筛选和只读验证的本地 MCP 与 CLI 能力，不改变学习路径和既有边界规则，属向后兼容补丁。

## [1.0.4] — 2026-11-26

### 新增
- `scripts/mitsubishi_mcp_cli.py`：统一只读 CLI。`doctor / gx3-tools / bridge-tools / agent-check / agent-smoke / all` 用标准库直接走 MCP stdio，绕过 WorkBuddy 客户端信任状态；`all` 实测 `ok=true`，工具清单 15 / 7 / 53 / 54。
- 补装 `plc-comm-slmp 5.2.0`（MIT）。早期按仓库名 `plc-comm-slmp-python` 搜 PyPI 未找到，实际 pip 包名是 `plc-comm-slmp`、导入名 `slmp`；`check_mitsubishi_tools.py` 的 `PY_LIBS` 同步改正。
- SKILL.md frontmatter、examples、路由表、本地工具段与 `references/gx3-and-tools.md`、`references/evidence-ledger.md` 同步新 CLI 与协议库事实。
- `evals/triggers.json` 新增 2 个正例（gx3-mcp 列程序、绕过 WorkBuddy 跑只读自检），共 10 正例 + 4 反例，全部通过。

### 变更
- Microsoft C++ Build Tools 通过 winget 与直接安装器均未完成安装（winget 退出码 5002，引导器下载未落地）；改走 PyPI `ziglang` 作为替代 C 编译器，成功构建 `tree-sitter-iec61131-3-st 0.1.2` 并安装到 `gxworks-agent` 的 `.venv-mcp`。依赖闸 `gxworks-agent-st-frontend` 由 NO 变 YES。
- ST 自检实测：`--self-test-st` 的 `available=true`、语法 `passed`，但语义 `unverified`（FX3U `EXPT`/`=` 缺 source-bound 事实），严格断言退出 1；`--local --check` 与本地冒烟仍为 ok。

### 边界
- 统一 CLI 只做 initialize / tools/list / 自带自检，不执行任何写工具，不启动 GX Works，不写真机。
- `plc-comm-slmp` 与 `pymcprotocol`、`aslmp` 一样只能读写软元件，不能读梯形图。
- ST 前端可用不等于 ST 语义验证通过；遇到 ST 深度校验须报告"语法过 / 语义未核实 / 原生编译未跑"。

### 为什么是 1.0.4
只新增本地只读工具与缺失协议库，不改变学习路径和既有边界规则，属向后兼容补丁。

## [1.0.3] — 2026-11-26

### 新增
- 按用户"只装开源的、不用登录的"要求完成第三方工具筛选与安装：
  - `pymcprotocol 0.3.0`（MIT）、`aslmp 0.2.0`（Apache-2.0）；
  - `LegnA12/gx3-mcp`（MIT）安装 venv 与 `mcp>=2`，MCP 初始化通过，15 工具；
  - `coder007rahul/gxworks3-mcp-bridge`（MIT）用 .NET 10 构建，MCP 初始化通过，7 工具；
  - `Arienax/gxworks-agent`（AGPL-3.0）安装源码与独立 `.venv-mcp`，`--local --check` 与本地端到端冒烟通过（53/54 工具，无需 Web/登录）。
- 用户级 `mcp.json` 追加 `gx3`、`gxworks3`、`gxworks-agent`，保留 `smart200`。
- `scripts/check_mitsubishi_tools.py` 新增已装开源 MCP 与 ST 前端可选能力探测；`gx3-cli` 明确标注"非开源许可，按要求不装"。

### 明确不装
- `purinzan/gx3-cli-mcp`：source-available / NOASSERTION，不符合"只装开源"。
- `Arienax/dsh-gxworks`：依赖 DeepSeek Harness 登录生态，不符合"不用登录"。
- `plc-comm-slmp-python`：PyPI 未找到可安装包。

### 已知限制
- `gxworks-agent` 的 ST 前端依赖 `tree-sitter-iec61131-3-st` 源码编译；本机缺 Microsoft C++ Build Tools，未装该可选能力。梯形图/工程工具与本地冒烟不受影响。
- 三个工程 MCP 只做了启动/工具枚举/本地冒烟；尚未对本地 `.gx3` 实际读取，也未做真机下载上传启停写值。

### 为什么是 1.0.3
只新增经许可筛选和只读验证的本地工具与证据，不改变既有学习路径和边界规则，属向后兼容补丁。

## [1.0.2] — 2026-11-26

### 重大修正
- GitHub 第二轮检索推翻两条早期结论：① "没有可靠 `.gx3` 解析库" → 存在第三方只读/读写工具；② "GitHub 上只有协议库、没有工程 MCP" → 存在多个 GX Works 工程 MCP/CLI 与 SKILL.md 形态技能。
- 证据台账新增 §七：`Arienax/gxworks-agent`、`purinzan/gx3-cli-mcp`、`LegnA12/gx3-mcp`、`coder007rahul/gxworks3-mcp-bridge`、`Wayan123/multi-plc-agent`、`YudaiKitamura/mcpx-mcp-server`、`Arienax/dsh-gxworks`、`cuiziyang-070509/plc-programming-skill` 等；记录 stars、能力、许可与验证边界。

### 变更
- SKILL.md 铁律 2/3、使用原则、边界、路由表修正；`references/gx3-and-tools.md` 增加第三方工程工具表。
- `scripts/check_mitsubishi_tools.py` 只读探测新增 `gx3-cli` 命令；当前未安装，如实显示。
- **不安装**任何第三方工程 MCP/CLI；避免把未核实工具引入本机。需要时先做许可确认、备份和隔离验证。

### 为什么是 1.0.2
知识边界发生重大修正（从"没有"到"有第三方但未验证"），向后兼容，升补丁版本。

## [1.0.1] — 2026-11-26

### 新增
- 核实并补入三菱官网总入口：中国 FA 官网、全球 FA 官网、日本 FA 官网、MELSEC 各系列全球产品页、中文资料中心/软件下载/e-Learning/FAQ 入口。
- `evidence-ledger.md` 记录官网核实结论；明确官网域名识别口径，避免把 CSDN/elecfans 等当官方来源。

### 为什么是 1.0.1
只补官方入口证据，不改变知识边界，属向后兼容补丁。

## [1.0.0] — 2026-11-26

### 新增
- 按 TIA / Smart200 工程化范式从零建立 `mitsubishi-plc-learning`，直接交付在桌面 `MitsubishiPLCskill` 目录。
- `SKILL.md`：铁律前置（型号分代、`.gx3` 封闭、无工程 MCP、X/Y 进制、端口、仿真边界、SLMP 安全、四版迭代），五段式结构。
- `references/`：task-routing、learning-path（六阶段）、project-index（本地 23 个 `.gx3` + 笔记手册索引）、official-resources、evidence-ledger、pitfalls（28 条编号坑 + 正向检查）、communication、gx3-and-tools。
- `scripts/`：scan_projects.py（主题扫描）、check_mitsubishi_tools.py（只读依赖闸）、package_check.py（七项合规）。
- `evals/`：8 正例 + 4 反例触发粗筛。

### 依据
- 本机资料：`D:/PLC/GXwrok/`（23 `.gx3`、13 DOCX、7 PDF、2 `.usl`、32 PNG）；本机 GX Works3 1.130L、GX Works2 1.635M、GX Simulator2/3。
- 联网核实：三菱中国 e-Learning / 软件下载 / FAQ、日本与美国手册门户、GitHub `slmp` topic 与协议库、GX Simulator3 通信边界资料。检索日期 2026-11-26。

### 边界
- 不解析 `.gx3`、不生成 `.gx3`、不假装工程 MCP。
- MC/SLMP 协议库只能读写软元件，不能读梯形图。
- GX Simulator3 只做逻辑仿真；上位机连仿真需 MX Component（商业）或 `aslmp` 协议一致性模拟器（不跑梯形图）。
- 不做真机下载、上传、启停、写值。

### 为什么是 1.0.0
首版交付，按语义化版本从 1.0.0 起。
