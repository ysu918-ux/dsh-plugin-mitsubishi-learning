# 命令速查与退出码

所有脚本都在 `<SKILL_DIR>/scripts/`，用 `python -B` 调用可避免写 `.pyc`。路径占位符 `<SKILL_DIR>` 指技能包安装目录；资料库可用 `--root` 或 `MITSUBISHI_ROOT` 覆盖，脚本不把盘符写进逻辑判断。

**版本号不写在这一页**——它在 `scripts/version_info.py`，`--version` 现问现答（见下）。

## 目录

| 节 | 内容 | 什么时候读 |
|---|---|---|
| [退出码总则](#退出码总则) | `0/1/2/3` 一致，**`4` 随脚本变** | 写 CI、判断某个退出码要不要重试时 |
| [零、先问「装的是哪一版」](#零先问装的是哪一版) | `--version` 与版本号唯一来源 | 报错、和别人对不上结果时 |
| [一、依赖与工程扫描](#一依赖与工程扫描) | 依赖闸、`scan_*`、`review_program`、`trace_signal`、`diag_timeline`、MCP 白名单读取 | 读工程 / 扫全库 / 静态审查 |
| [二、只读 MCP CLI](#二只读-mcp-cli) | `mitsubishi_mcp_cli.py` 9 个命令 | 诊断五个 server 挂没挂 |
| [三、官方手册库（e-Manual）](#三官方手册库e-manual) | `manual_index.py` 手册库查询 + **判读硬边界表** | 查指令 / 错误码 / 软元件 / 中断 |
| [四、门禁与回归](#四门禁与回归) | `package_check` 十一项、`--probe-mcp`、golden、变异、评测 | 发布前 |
| [五、性能（1.75.0 / 1.101.0 实测）](#五性能1750--11010-实测) | 耗时对照与优化手法 | 嫌慢时 |
| [六、边界](#六边界) | 这套工具**不做**什么 | 回答「能不能…」之前 |

两条外部参考：

- 手册库每条判据的**证据与逐版来历** → [references/manual-index-notes.md](../references/manual-index-notes.md)（26 条，1.79.0 → 1.118.0）
- 每个脚本的**逐条退出码** → 各节末的「退出码」行；**总则见下一节**

## 退出码总则

先读这一节，再看各节的细目。

`0` / `1` / `2` / `3` 全库基本一致，**`4` 不一致**——它不是「第 4 类错误」，是**「没有失败，但结果不可信」**这一类，每个脚本各占一个理由。

| 码 | 含义 | 有没有例外 |
|---|---|---|
| `0` | 做完了，结果可信 | 无 |
| `1` | **有发现 / 没达到预期**，但过程没出错（审查有 `error` 级、查询有命中、`--check` 发现不一致…） | `model_matrix --check` 的 `1` = 有事实没出处 |
| `2` | **参数错**（含「工程不存在」这种「你给的东西不对」） | 无。`--json` 时 stdout 仍给结构（见下） |
| `3` | **读不到**（文件在、但读不出来 / 依赖缺失 / 库没装） | 无 |
| `4` | **结果不可信**，**含义随脚本变** | 见下表，**别跨脚本套用** |

`4` 的含义**按脚本查表，不要记数量**——它随脚本变，也随版本增删。1.125.0 写这一节时
记的是「五种」，实际漏了三个脚本；1.129.0 改成从源码扫出来的全表，并把数量从标题里
去掉——**会漂的数字不如不写**：

| 脚本 | `4` 表示 |
|---|---|
| `scan_library --check` | 索引与磁盘不一致（过期） |
| `review_program` | 审查期间工程文件被改，结论不可信 |
| `ld_to_instructions` | 有梯级逆向不出来，指令表**不完整** |
| `cross_validate_channels` | 两侧通道不一致（含 `--sequence` 的逐条不同），或某一侧读取失败，或 `--sequence` 一个工程都没比成 |
| `read_project` | MCP 侧或 XML 侧读不出来 |
| `gxw3_open_probe32` / `gxw3_export_all32` / `open_interface_probe.ps1` | 当前不是 32 位宿主，做不了 |
| `tests/record_golden_multi.py --check` | 与现有基准不一致 |

**这张表要全**：`evals/test_cli_protocol.py` 的 `ExitFourCoverageTests` 用 AST 扫源码里
所有能退 `4` 的地方（`return 4`、`return 0 if … else 4`、`cli_fail.emit(…, 4, …)`、
PowerShell 的 `exit 4`），漏一个脚本就红；表里写了某个脚本但源码根本退不出 `4`，也红。

**一处必须说明的矛盾**：`read_project` 用 `4` 表示「MCP / XML 侧读不出来」，而总则把
「文件在、但读不出来」归给 `3`。同一个脚本内部也并存——`3` = 找不到 XML，`4` = 找到了
读不出来。**这不是笔误，是不同时间加的两条路径**；改它会让已经写了 `if rc == 4` 的调用方
静默改行为，所以留着并写下来。写 CI 时对 `read_project` 的 `4` 按「结果不可信」处理，
不要按「环境缺东西」处理。

**写 CI 时的正确做法**：`0` 放行、`2` 当配置错误、`3` 当环境问题；**`4` 必须按脚本解释**，不要写一个 `if rc == 4: retry` 就完事——对 `review_program` 重跑可能有用，对 `open_interface_probe32` 重跑一万次也还是 64 位。

`1` 和 `2` 的分界是**「有发现」和「参数错」**，这两件事在 1.103.0/1.103.1 两轮才分开：早先「查不到」既可能退 `1` 也可能退 `2`，调用方分不出「东西没有」还是「参数写错」。

**失败时 stdout 长什么样**：带 `--json` 时**永远是**单个可 `json.loads` 的对象（含 `error` 与 `exit_code`），**包括 argparse 自己的参数错误**（走 `cli_fail.JsonAwareParser`）；人话同时进 stderr。唯一例外是 `package_check --json`，它的输出是违规清单。

## 零、先问「装的是哪一版」

```bash
python scripts/review_program.py --version      # review_program.py <版本>
python scripts/manual_index.py --version        # manual_index.py <版本>
python scripts/mitsubishi_mcp_cli.py --version  # mitsubishi_mcp_cli.py <版本>
```

**`scripts/` 下 17 个 CLI 全挂了 `--version`**（`version_info.py` 是提供 `add_version_argument()` 的那个模块，不是 CLI），输出 `<脚本名> <版本>`。数量由 `VersionSourceTests.test_every_cli_has_version_flag` 守着——新加脚本忘了挂就红。

**这一页不写具体版本号**（本行上面的 `<版本>` 就是占位符）：写死的数字第二天就过期，而且会和「版本号只有一处」这条自相矛盾——1.125.0 之前这里的示例写着 `1.98.0`，而同一页第 5 行正写着「版本号不写在这一页」。

**版本号只有 `scripts/version_info.py` 一份**，其余脚本 `from version_info import VERSION`。这条以前没人守：`review_program.py` / `diag_timeline.py` / `trace_signal.py` 各写一份 `VERSION`，**既没有检查也没有读取方**，分别停在 1.79.0 / 1.60.0 / 1.61.0 过了十几版；而全库**一个 `--version` 开关都没有**，用户问「装的是哪一版」只能去翻 `SKILL.md`。现在 C4 会扫 `scripts/*.py`，别处再出现 `VERSION = "x.y.z"` 字面量就报违规——私藏一份就是下一个漂移点。

`MCP_PROTOCOL_VERSION` 是例外：它是本 CLI 说话的 MCP 协议版本（`2025-06-18`），不是技能版本，仍写在 `mitsubishi_mcp_cli.py` 里。

## 一、依赖与工程扫描

```bash
python scripts/check_mitsubishi_tools.py                 # 只读依赖闸，缺 GX Works 退出 3
python scripts/check_mitsubishi_tools.py --json
python scripts/check_mitsubishi_tools.py --deep         # 全表扫 CLSID，核对 GXW3Call.dll 注册

# 官方 Open Interface 只读普查（必须在 32 位宿主里跑；64 位会报 need_32bit_host 退 4）
# & "$env:SystemRoot\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile `
#   -ExecutionPolicy Bypass -File scripts\open_interface_probe.ps1
python scripts/scan_projects.py 高速计数                  # 按文件名/目录分类，不读梯级
python scripts/scan_projects.py --json --dirs
python scripts/scan_projects.py --flat                    # 不递归子目录
python scripts/scan_projects.py --versions                # 顺带统计工程类型（.gx3/.gxw/...）

# 全库索引：逐个取程序清单，输出 Markdown 或 JSON
python scripts/scan_library.py --out references/library-index.md
python scripts/scan_library.py --json --root D:/PLC/GXwrok
python scripts/scan_library.py --check                          # 索引过期检测，不调 MCP
python scripts/scan_library.py --check --index <别的索引.md>     # 查另一份索引（默认 references/library-index.md）
# --channel auto（默认）先走 MCP、失败降级到离线容器；mcp=只用 MCP，缺件就退 3；
# container=只用离线容器（不装 GX Works3、不调 DLL、不需要 MCP）
python scripts/scan_library.py --channel container --json       # 只用容器通道
python scripts/scan_library.py --channel mcp                    # 只走 MCP，缺件即报错，不静默降级
# 下面几条要 **32 位 Python**（64 位加载 PE32 直接 WinError 193）。包里不带解释器——
# 自己解压一个 python-3.13.x-embed-win32.zip 到任意目录，把 `<32位Python>` 换成那个目录。
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3>        # 预演，不打开
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes  # 只读打开副本，读回 CPU 型号与 POU 名称
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --pou-type 1  # 只列程序
# --writable 显式允许写副本（默认只读）；`--build`/`--rebuild` 会自动打开它
# --sim-mode N 是 StartSimulator 的模式号（默认 0）
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --export-devices <dir>  # 另导出已用软元件清单
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --export-xml <dir>      # 另导出 XML（含梯形图，三菱方言）
<32位Python>/python.exe -B scripts/gxw3_export_all32.py --xml-dir <dir> --yes   # 全库批量导出（串行，每工程独立子进程）
<32位Python>/python.exe -B scripts/gxw3_export_all32.py --xml-dir <dir> --limit 3 --out r.json  # 抽样 3 个并存结果
python scripts/scan_instructions.py --xml-dir <dir>       # 离线分析已导出的 XML，不调 MCP/DLL（17ms/3 工程）

# 机型能力矩阵（数据 references/model-matrix.json，文档由 --render 生成）
python scripts/model_matrix.py --list                    # 已知型号：FX5U/UC/UJ/S + R04…R120
python scripts/model_matrix.py --model FX5S              # 单型号逐项（整机型号也行，按最长前缀解析）
python scripts/model_matrix.py --feature sd_slot         # 按项目横查全部型号
python scripts/model_matrix.py --model FX5U --json
python scripts/model_matrix.py --render > references/model-matrix.md   # 重新生成文档
python scripts/model_matrix.py --check                   # 数据自洽，退出码 1 = 有事实没出处
python scripts/model_matrix.py --data <别的.json> --render  # 换数据文件（默认 references/model-matrix.json）

# 离线时间线：事件历史 × 软元件变化（列必须显式指定，不猜三菱导出格式）
python scripts/diag_timeline.py --events 事件.csv --values 变化.csv
python scripts/diag_timeline.py --events 事件.csv --values 变化.csv --wide       # 宽表：每列一个软元件
python scripts/diag_timeline.py --events 事件.csv --values 变化.csv --window 200 # 窗口毫秒
python scripts/diag_timeline.py --events 事件.csv --values 变化.csv --project <x.gx3>  # 落到程序
# 退出码：0 正常；2 输入/参数错（含工程不存在）；3 工程存在但读不出来（时间线照常给出）
# 「落到程序」只覆盖梯形图：工程里有 ST 块 / FB 体时，「没有驱动指令」后面会跟一句
# 「另有 N 个 ST 块未解析，写入可能在那些块里」——没读到不等于没写
# 同一次变化落进相邻两个事件的窗口时，行尾标「※同一次变化，另见相邻事件」
python scripts/diag_timeline.py --events 事件.csv --time-col 时间 --code-col 代码 --message-col 说明
# 没有表头就 `--no-header`，全部改用 **1 起的列号**：事件表 `--time-col/--code-col/--message-col`，
# 变化表 `--value-time-col/--device-col/--value-col`（长表：一行一个软元件）。`--wide` 时变化表
# 每列一个软元件，`--device-col/--value-col` 不用。
python scripts/diag_timeline.py --events 事件.csv --values 变化.csv --json

# 上游信号溯源：给定位软元件，逐级查「谁写它、写它的那条梯级用了什么」
python scripts/trace_signal.py --project <x.gx3> --device Y0
python scripts/trace_signal.py --project <x.gx3> --device M10 --depth 5
python scripts/trace_signal.py --project <x.gx3> --device T3 --json
# 退出码：0 正常；2 用法错（数据软元件 / 认不出编号 / 工程不存在）；3 工程读不出来

# 第 6 层：在 %TEMP% 副本上编译/重建/另存（会写副本，原件不打开）
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --build --save-copy <dir>
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --rebuild 2 --save-copy <dir>
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x_saved.gx3> --yes --export-xml <dir>  # 回读验证

# 第 7 层：仿真回读（**未完成，会拉起 Sim3Dlg.exe，默认不要跑**）
# 实测：只读打开 rc=0x1017 立即失败；可写打开才 rc=0，但耗时 144.9 秒
# 读值有两条通道，别混为一谈：
#   ① ReadDeviceRandom(23) —— **只收字设备**，位设备（X0/Y0/M0）返回 0x10000032（已实测）
#   ② DeviceReadOpen/Run/Close(85/86/87) —— **位设备只能走这条**，位/字/双字/四字分四组传参，
#      分错组报「设备指定矛盾」；ushort* 的编组类型库没写清，脚本 BSTR* 与 wchar_t** 各试一次
# ②已实现、**一次都没跑过**（每次要 2.5 分钟仿真启动）。所以「第 7 层未完成」= ②未实测，≠ 位设备读不了
# `--sim-method` 三个取值：random（只走①）/ run（只走②）/ both（两条都跑并交叉核对）
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --build --sim --sim-devices "D0,SD0"
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file <x.gx3> --yes --build --sim --sim-method both --sim-devices "X0,Y0,M0,D0"  # 两条通道交叉核对

# 指令对照：逐程序读 LD，提取功能指令与软元件，生成「指令 → 工程」反查表
python scripts/scan_instructions.py --out references/library-instructions.md

# 交叉验证：两条通道对账（MCP 的 ASCII 梯形图 vs 官方导出的 XML）
# 逐 POU 对齐靠内容（指令序列 → 接口变量名），不靠位置——三个通道顺序各不相同
python scripts/cross_validate_channels.py --xml-dir <dir> --root D:/PLC/GXwrok
python scripts/cross_validate_channels.py --xml-dir <dir> --root D:/PLC/GXwrok --sequence --out seq.json
# 退出码按「你要的那件事做成了没有」算：功能指令不一致 / 读取失败 / `--sequence` 有
# 「不同」或一个都没比成 → 4；「比不了」只是覆盖不全，仍 0，看输出里那行「另 M 个整体比不了」

# ASCII 梯形图逆向成指令表（单文件，供上面 --sequence 使用，也可单独跑）
python scripts/ld_to_instructions.py --file <ld.txt>          # 逐梯级打印，标出逆向不出来的形态
python scripts/ld_to_instructions.py --project <x.gx3>        # 直接读工程（内部调只读 MCP）
# 退出码 0 全逆向出来 / 4 有梯级逆向不出来（结果不完整）/ 2 参数错 / 3 读不到
# --json 恒定输出**一份**文档 {"sources", "supported", "total", "complete"}；
# 多程序工程在 sources 里逐个列，单程序取 sources[0]（别指望顶层有 rungs）

# 双通道融合读取：两个通道各有盲区，合并后逐条标来源
# 来源标签：双通道一致 / 一致（MCP 缺指针标号）/ 仅 XML / 仅 MCP / 以 XML 为准 / 两侧不同
# 每个 POU 另给「指令表来自 XML/MCP」——`merge()` 永远优先 XML，标签中性的那两种
# （以 XML 为准 / 两侧不同）光看标签不知道手里这份是长的还是短的
python scripts/read_project.py --project <x.gx3>
python scripts/read_project.py --project <x.gx3> --xml <x.xml>   # 显式指定 XML
python scripts/read_project.py --project <x.gx3> --xml-dir <dir> # 在目录里按工程名找
python scripts/read_project.py --project <x.gx3> --json --timeout 300

# 离线容器读取：不需要 GX Works3，也不调 MCP（.gx3 是 ZIP，内部是 SQLite）
python scripts/gx3_container.py --project <x.gx3> --list          # 程序清单（id 与 listar_programas 一致）
python scripts/gx3_container.py --project <x.gx3> --program <id>  # 指令表（MilDB，自带 LD/OR/AND）
python scripts/gx3_container.py --project <x.gx3> --program <id> --source ld  # 梯形图网格（位置+助记符）
python scripts/gx3_container.py --project <x.gx3> --program <id> --json --strict
python scripts/gx3_container.py --project <x.gx3> --program <id> --no-comments  # 不挂软元件注释
python scripts/gx3_container.py --project <x.gx3> --program <id> --rungs  # 按梯级分组（比容器块可读）
python scripts/gx3_container.py --project <x.gx3> --unit   # 模块配置：完整 CPU 型号、IO 点数、电源

# 静态审查：不编译、不连 PLC（双线圈 / SET 无 RST / 输出读了没人写）
python scripts/review_program.py --project <x.gx3>              # 分级发现 + 逐条证据
python scripts/review_program.py --project <x.gx3> --program <id>
python scripts/review_program.py --project <x.gx3> --device Y0   # 交叉引用：谁读谁写
python scripts/review_program.py --project <x.gx3> --devices      # 软元件清单（带注释与角色计数）
python scripts/review_program.py --project <x.gx3> --report r.md  # Markdown 体检报告（含 IO 分配表）
python scripts/review_program.py --all --root D:/PLC/GXwrok --report <目录>  # 批量写报告
python scripts/review_program.py --diff <旧.gx3> <新.gx3>       # 版本对比：软元件与发现的变化 + 参数组变没变
python scripts/review_program.py --diff <旧> <新> --lines       # 再加指令级差异（LCS 对齐）
python scripts/review_program.py --project <x.gx3> --csv <目录> # 导出交付表格 CSV（3 张）
python scripts/review_program.py --all --root D:/PLC/GXwrok --csv <目录>  # 每工程一套
python scripts/review_program.py --project <x.gx3> --params      # 参数组清单（.w3pa 组名｜大小｜记录数）
python scripts/review_program.py --project <x.gx3> --params AnalogInput  # 某组逐项参数值（节点名 + 类型 + 值）
python scripts/review_program.py --all --root D:/PLC/GXwrok      # 全库体检
python scripts/review_program.py --project <x.gx3> --fail-on warn # 退出码用于 CI
```

`scan_projects.py` 只回答「有没有相关例子」，不是程序内容分析；看梯级走 `gx3-read`。

`review_program.py` 的退出码：`0` 没达到 `--fail-on` 阈值；`1` 达到了（默认 `error`）；`2` 参数错、工程不存在、`--program` 指定的程序不存在（批量里是「一个工程都没有这个程序」），或 `--all` 的目录里一个 `.gx3` 都没有；`3` 读取失败；`4` 审查期间工程文件变化。**`--fail-on` 的取值归一化**：`error`/`warn`/`info`/`none` 之外，`errors`/`err`/`warning`/`warnings`/`off`/`never` 也收，不分大小写、容忍首尾空格（`choices=` 只做精确匹配，`warning` 会被拒——而它才是「警告」最自然的写法）；写错时报「能写什么」而不是 `invalid choice`。**`--all` 把这两类分开算**：有工程读不到（读失败、指纹取不到）退 `3`；都读到了、但有工程在审查期间被改退 `4`；两类同时出现退 `3`（读不到重跑不会好，不该被可重试的错误盖住）。不返回 0——「没读到」不能当成「没问题」。批量结果同时列出完成/跳过/读不到/被改四个数；`--all --json` 输出 `{"root", "projects", "failures", "changed", "skipped", "totals"}`，`failures` 只放读不到的，`changed` 放审查期间被改的；`projects[i]` 是 `{project, meta, rows}`，`meta` 是去掉 `.w3pa` 原始记录后的决策层（机型 / 点数 / 程序数，约 315 字节）——`params` 单个工程就 355 KB，全带上会把输出从 147 KB 撑到 22.9 MB。一个工程都没查成时多一个 `error` 字段。**`--report` 与 `--csv` 可以同时给，两个都会写**（1.62.0 之前 `--csv` 会提前 `return 0`，把 `--report` 静默丢掉、让 `--fail-on` 失效——CI 里 `--csv --fail-on info` 永远退 0）。写文件不影响退出码：退出码照样按 `--fail-on` 算。`--program` 只筛**输出**，不裁剪工程级证据：`EI` 等判据按全部程序取；有程序读不出来时结论标为「未知」，不报 `R26`。它**不是** GX Works3「程序检查」的复刻——只看得到指令文本，看不到参数个数与软元件范围，所以不做机型/范围校验；双线圈按 GX 的实际行为定为「警告」（能编译、能下载、能运行，只是输出以最下面的线圈为准）。

检查项：`R01` 无 `END`、`R02` 双线圈、`R03` 多处置位且梯级条件一字不差（警告）、`R04` `SET` 无 `RST`（范围复位算复位）、`R05` `OUT`/`SET` 混用、`R06` 输出只读未驱动（错误）、`R07` 中间软元件只读未驱动（按程序聚合）、`R08` `CALL` 找不到标号（错误）、`R09` `P` 标号重复（错误）、`R10` 子程序缺 `SRET`/中断缺 `IRET`、`R11` `FEND` 后游离代码、`R12` 子程序未被调用、`R13` 栈指令不配对、`R14` 悬空梯级、`R15` 串联链恒为假、`R16` 驱动超出 CPU 物理点数（提示）、`R17` 输出点没写注释（提示）、`R18` 中间步没有转移条件（警告）、`R19` 有 `STL` 却没 `RETSTL`/`RET`（错误）、`R20` `SET Sn` 跳到没有 `STL` 定义的步（错误）、`R21` `MC`/`MCR` 没配对（错误）、`R22` 主控嵌套级号不对（错误）、`R23` 主控触点用了特殊继电器（错误）、`R24` 程序用了某个模拟量通道但参数里该通道「转换允许」是禁止（警告）、`R25` 程序用 `K{n}` 指定了轴 n 但参数里该轴没分配脉冲输出点（警告）、`R26` 有中断程序（`IRET`）但整个工程没有 `EI` 使能中断（警告）。**`R08`–`R12` 需要分区**：按 `FEND`/`P`/`I`/`SRET`/`IRET` 把指令表切成主程序与各子程序，所以 `FEND` 之前的 `P` 被当成 `CJ` 的跳转标号、不当子程序（否则所有带跳转的程序都会误报）。**`R13`–`R15` 需要梯级**：按 `LD` 家族切分，栈指令只在梯级内配对，所以「梯级 1 的 `MPS` 配梯级 2 的 `MPP`」会被判错而不是互相抵消。**`R16` 需要 `UnitConfig.dat`**：点数读不到就跳过；只看驱动指令，`RST Y0 Y100` 的范围终点不算。**`R17` 需要注释表**：只在本程序用到的软元件里有作者注释时才判（`SM`/`SD` 的注释是 GX Works3 内置的、不算），只判 Y/DY。**`R18`–`R20` 需要 SFC 结构**：步的范围是 `STL Sn` 到下一条 `STL`（最后一步到 `RETSTL`/`END`），只认步内的 `SET Sn` 作转移（步外的 `LD M0`+`SET S0` 是初始激活）；最后一步与单步流程不判 `R18`，没有 `STL` 时不判 `R19`/`R20`，`RET` 只在有 `STL` 时才算 SFC 结束。**`R21`–`R23` 需要主控栈**：判据是「第 `depth` 层的 `MC` 级号必须是 `N{depth}`，`MCR` 级号必须等于栈顶」——一条覆盖跳级、同级重复和交叉闭合；**不嵌套时重复用 `N0` 是合法的**（`N0` 次数无限制），别当重复级号报。`MCR` 级号对不上时不报「未闭合」（那只是写错的后果），只报 `R22`。有子程序时 `--program` 会多打一行分区摘要，未调用的标 `×未调用`；审查头会打梯级数。

**`R24` 是唯一要同时看「参数」和「程序」两侧的检查**（1.50.0），所以它有四道闸，任一不满足就不判：① 型号必须以 `FX5U` 开头——`SD` 地址是**型号相关**的，FX5U 内置 2 路 AD + 1 路 DA（AD1=`SD6020`、AD2=`SD6060`、DA1=`SD6180`），FX5UJ/FX5S 不是这个映射，猜错地址比不报糟得多；② 要能找到 `ParameterDB.db`；③ 参数里**有**该节点且值非空；④ `wItemType` 必须是 `ComboBool`（是/否控件，类型对不上说明认错了项）。判中时如果另有「开着但没人用」的同类通道，会把这条也写进说明——因为**配反比漏配常见**，只说一半会让人去改错地方（实测本机 `模拟量输入.gx3` 就是 `MOV SD6020 D0` 读通道 1、通道 1 关、通道 2 开）。**边界**：只覆盖 FX5U 内置 2AD+1DA；扩展模块的参数项（`NID_ADP_ADChange_CH1..4`、`NID_ADP_DAChange_CH1..4`）在库里存在，但它们的 `SD` 地址没核实，所以不做。只查「程序用了但参数关着」这一个方向——参数开着、程序不用是正常配置，不报。

**哪些判据在真实工程上跑过**（1.70.0 审计，1.71.0 用变异测试补齐）：26 项里只有 `R02`/`R07`/`R17`/`R24` 在 23 个真实工程上真实触发过，其余 22 项**只有合成夹具**——而夹具是照着判据写的，等于用同一份理解验证同一份理解。所以 1.71.0 加了 `tests/run_mutation.py`：**在真实工程的指令表上注入一个最小缺陷**，看判据报不报。现在 26 项全部可达（22 项靠变异、4 项靠工程里本来就有的真缺陷），0 跳过 0 失败。

**但「能报」不等于「报得对」**：变异测试证明的是判据可达，消息内容准不准还得人读。这套东西上线第一天就抓出一个真 bug——`R14`（悬空梯级）在全库 23 个工程上**一次都报不出来**，因为 `split_rungs` 把 `END` 归进了最后一个梯级，「全是触点」永远判不成立；合成夹具里没有 `END` 跟在后面，所以一直看着正常。**这是合成夹具的结构性盲区：它缺了真实工程里必然存在的收尾指令。**

**CSV「备注」列按点挂发现，不能只靠消息文本正则**（1.74.0）：`R07` 的消息里带一句「它们都只有 `RST M0 M100` 的范围清零」，`M0` 在文本里是有的，可它只是**范围起点**——于是 `M0` 那行会贴一条讲 `M25`/`M26`/`M7`/`M8` 的备注，读的人完全对不上（实测双轴工程 7 行贴着同一段、其中 3 行讲的不是自己）。`finding(..., devices=[...])` 现在可以声明「这条发现讲的是哪几个软元件」，`_device_findings()` 优先用它，没给才退回文本正则。正则判不了「这个名字在句子里是主语还是边界」。

**`--params` 与报告的参数组表共用 `readable_param_groups()`**（1.70.0）：`0 字节 0 记录` 的 `.w3pa` 两边都不列（实测 `三菱运料系统.gx3` 的 20 个里有两个是空的）。终端抬头报**文件总数**并单说「N 个空文件未列出」，全空时说「N 个 `.w3pa` 全是空的——没有可读的参数组」——1.68.0 只改了报告，终端还照样列着那两个空组。

**`--diff` 的「程序变化」按 id 判——id 是程序身份，不是内容指纹**（1.76.0 更正）：1.70.0 写成「id 是内容哈希、改一行就换」，1.74.0 又据此宣布 `--lines` 走不通，两句都错。两组反向样本：同一个 id `6e6ebe96` 出现在三个高速脉冲工程里（指令 38 / 69 / 73 条，MilDB 大小与 sha256 全不同）；反过来 `三菱练习1.gx3` 与 `练习1.gx3` 指令逐条相同（25 条）、id 却是 `617048f5` / `8a43c97c`（`三菱简易投币机` / `投币系统` 同样，51 条相同、id 不同）。所以**同一程序改内容，id 不变**（`pitfalls.md` 第 086 条早就实测过「删掉一个 MIL 块后 id 不变」），改内容的程序落进「程序已改」；「程序数不变而 id 全不相交」说明**程序对象被整体替换**，报「程序对象被替换」并用 `→`/`←` 列两侧；`--lines` 只在两边各一个程序时按唯一候选配对，其余**不按排序硬配**（zip 条目顺序不是程序身份，硬配就是编）。程序数变了才是增删。

`--devices` 与 `--report` 的取数口径：软元件按 `X/DX/Y/DY/M/L/B/F/V/S/SM/SD/SB/SW/T/C/D/W/R/ZR/Z/ST/LT/LC` 固定顺序分组，组内按编号排序（`X0` `X2` `X11`，不是字典序），长前缀优先匹配（`SM8000` 归 `SM` 不归 `S`）；同名软元件跨程序**按地址合并**，不按程序重复列；只有「范围」角色的软元件（`RST Y0 Y100` 的 `Y100`）**不是真实点位、不进清单**，审查头与报告的软元件计数也据此计算。

**`--devices` 里 SM/SD 的名字不是手册名称**（1.98.0）。那一列来自工程的软元件注释表，而本机 23 个工程每个都带 **2935 条 GX Works3 内置注释、逐字相同**（两个工程的 `comments` 字典 `==` 为 True，用户一条没写过）。

| 口径 | 数 |
| --- | --- |
| 注释条数（每个工程） | 2935 |
| 编号在手册 SM/SD 一览里也有 | 591 |
| 注释与手册名称不完全相同 | **486（82%）** |
| 去掉空格/全角空格/`(+0)` 偏移/末尾括注后仍不同 | 388（486 的 80%） |

| 编号 | 工程注释 | 手册名称 |
| --- | --- | --- |
| `SM0` | 异常检测 | 最新自诊断出错(包括报警器ON) |
| `SM51` | 电池电量不足检测 (状态保持) | 电池过低锁存 |
| `SD0` | 最新错误代码 | 最新自诊断出错代码 |
| `SD10084` | MELSOFT连接TCP端口号 | MELSOFT连接TCP端口编号 |
| `SD10692` | 通信协议准备就绪 | 通信协议准备完成 |

从 486 条里等距抽 40 条，逐条在 FX5 两本手册的段落索引里搜原文：**37 条（92%）零命中**——`电池电量不足`、`STOP触点ON` 都搜不到。所以三个通道都说清来源：终端清单末尾一段注（只在有 SM/SD 时打）、Markdown 报告内部清单表下同一段注、CSV 落到「备注」列 `名称为工程注释，非手册写法`（交付表会离开工具单独传阅）。**不把手册名称直接印进清单**：那要把 `manual_index` 拉进纯静态审查器（`review_program` 在没装 GX Works3 的机器上也要能用），且 1.2s 的解析对 1–8 个 SM/SD 不值。

**同一条注释可能挂相邻两个编号**（1.98.0）：GX Works3 给 `SD10050`/`SD10051` 都写「自节点IP地址」，手册分「[低位]」「[高位]」——低位高位搞反，组出来的 32 位 IP 就是错的。清单里标 `← 与 SD10051 同名`，只标 SM/SD（`X`/`Y` 两个「备用」是正常现象）。**本机 23 个测试工程一次都没触发过**（每个最多 8 个 SM/SD），所以只有合成数据测过，未在真实工程上验过。`--report` 产 Markdown：IO 分配表（`地址｜信号名称｜方向｜用法`，信号名称取自软元件注释）→ 内部软元件清单 → 审查发现（表格 + 逐条证据）→ 程序结构。`--all --root <目录> --report <输出目录>` 每工程写一份。**三个通道的「用法」列同源**（1.69.0）：终端清单、Markdown 报告、CSV 的 IO 表都调 `usage_text()`，输出点没有「驱动」角色时统一加记号（Markdown 用 ``（无 `OUT`/`SET`）``，纯文本用 `（无 OUT/SET）`）。判定只有一份，渲染各自加各自的反引号——分开写的时候实测出现过「报告标了、CSV 那一列还是光秃秃的」，而 CSV 正是发给现场的那一份。CSV 没有表下注脚的位置，原因写进「备注」列（`可能由指令的软元件操作数写入（HSCS/DSZR/DRVI 的目标、ADPRW 的存放区）…`）。`--json` **不带**这类记号：它输出原始 `rows`，有没有驱动可由 `xref.uses` 的角色表自己算，机器通道不塞人看的措辞。**`--json` 里 `devices`（计数）与 `xref`（映射）故意不等**（1.77.0 写清）：`devices` 只数真实点位，`xref` 是全量（含只做复位/范围的端点），差多少就是这类端点有多少——实测 29 行里 9 行不等。关系是确定的、可核对的：`devices == sum(1 for items in xref.values() if not all(i["role"] in ("复位","范围") for i in items))`，有断言守着。**`texts` 给完整指令表**（1.77.0 补）：`xref` 只索引「用过软元件」的指令，全库 702 条里有 **190 条（27%）**不在里面，缺的正好是骨架——`END`(22)/`MPS`(14)/`MRD`(16)/`MPP`(14)/`SRET`(10)/`CALL P0`(10)/`PLSY K7680 K-1536 K1`(10)/`FEND`(6)/`EI`/`IRET`/`RETSTL`。补之前一个只读 `--json` 的消费方看不到定位指令、看不到子程序边界；而 `--diff --json` 的 hunk 里反倒有原文。体积代价：23 个工程 133,572 → 152,978 字节（+14.5%）。**`segments` 的 `start`/`end` 左闭右开，且 `FEND` 与 `END` 不归入任何段**——它们是例程分隔符与程序结束符，不属于任何例程体（实测 29 行里 6 行有这种空档，缺的都恰好是这两条）。按 `segments` 把指令分组时要留出这两个位置，别当成数据缺失。

`--params` 的取数口径（1.45.0 组名 / 1.46.0 标量值 / 1.47.0 数组 / 1.48.0 类型）：每个工程 20 个 `.w3pa`，**文件名是随机哈希、看不出内容**（`c9c073379bdb8c62.w3pa`），但**组名以 UTF-16LE 明文写在文件正文里**——`param_groups()` 取正文里的 UTF-16LE 串当组名，再用 `_DEVICE_LIKE_RE` 滤掉正文里混着的软元件名（`M1000`/`D490` 这类，不是组名）。**不要按文件名或文件大小猜组名**：同一个组名（`HighSpeedIO`）在不同工程里有三种不同大小。一个 `.w3pa` 可能带多条组名（`FXCPU + EthernetPort`、`/$MELPRJ$ + EVENT`），全部保留、不合并。**三种记录布局**（`layout` 字段）：① `scalar` —— `[ver][flags][宽度][值]`，**值的紧后面必须紧跟索引槽标记 `ff ff ff ff`**；② `array` —— `[ver][flags][宽度][元素数]` + N 个 `[状态][0x80000000|序号][值宽度][值]`；**元素是变长的（`12 + 值宽度`），同一条数组里每个元素的宽度还能不一样**（实测值宽度 1/2/4/6 都有）。1.73.0 之前按固定 16 字节步进，等于假设值恒占 4 字节——全空格勾选表的元素恰好都是 4 字节，所以看着没问题；一旦某格存了 `○`（2 字节）就错位，**整条数组判不出来、落进 `list` 后值全丢**（全库 2346 条，59 种 `ComboBool` + 42 种软元件数组），于是满屏「（全空格）」不是事实，是解析失败的默认脸。修完 `array` 4301 → 6647、`list` 5134 → 2788、`scalar` 38934 不变（没有一条标量被误判成数组）；③ `list` —— 组/列表记录，元素是变长字符串，第 4 个 `u32` 是元素个数**不是参数值**，所以 `value=None`。只看宽度判标量会把 `NID_AnalogOutput` 报成「有个参数等于 12」。节点名来自 GX Works3 自带的 `ParameterDB.db` 的 `NodeIDTbl`（`param_db.node_names()`，`mode=ro` 只读打开），库不在就退化成显示 `0x1bbd` 这种 ID。**值必须按类型渲染**（`param_db.item_kinds()`，来自 `ParamWndinfoChannelTbl` + `ParamWndinfoSimpleItemTbl` 的 `wItemType`）：`TimeSpan` 是 **8 字节 IEEE-754 double**（按整数读会把「观察时间 50」打成 4632233691727267592）、`String` 是**一个 UTF-16 码元**（勾选表里 `0x25cb`=`○`，也有存 `A`/`B` 的表；未勾是 `0x20` 空格**或 `0x00`**——`高速计数器.gx3` 的 `NID_HSIO_ICheck_Counter_CH1` 16 格里 12 格是 `0x00`，只认空格会把它们当成「勾了看不见的字符」并连带误标「改过」）、`ComboBool` 是 0/1 → 是/否，类型缺失时退回整数**不猜**。`szDefaultValue` 是界面默认值，用来标「改过」——标记打在**行首 `*`**：值的长短差得远（`1000` / `否` / `16 项 [0]=A [1]=B`），行尾标记永远对不齐。**比之前必须先过两道闸**（`item_kinds(series=...)`）：① 该参数项**在本系列下有定义**（`series_rows > 0`）——`NID_PCSys_Service` 在库里只有 R/LH/FM2 的行、没有 FX5 的行，拿 R 系列的默认值比 FX5 工程是错的；② **所有 CPUID 的默认值只有一个取值**——`NID_PCDev_MemSize_Log1` 在 FX5 是 `80`、R 系列是 `128`、RM2 是 `1024`，早期按「先到先得」抓到 `128`，于是全库 23 个工程每个都报这条「改过」。系列从型号首字母认（`FX5U-32MR/ES`→FX、`R04CPU`→R），CPUID 归属按库里命名规则（`FX5*` + `FSeriesGroup` 属 FX），**`FM2*` 也以 F 开头但属另一条产品线，不能并进 FX**。判断不了（无默认值/有歧义/本系列没定义/列表记录）返回 `None` 不标。修完全库 789 → 72 条（1.73.0 补回变长数组后 82 条），16 个只写梯形图的工程全部归零；1.73.0 补回变长数组后变 82 条，**归零的 16 个仍然归零**，新增 10 条全落在真用到高速 IO 的 5 个工程上（`三菱高速脉冲-双轴` 22→24、`三菱高速脉冲` 13→15、`三菱高速脉冲-单轴` 13→15、`三菱运料系统` 8→10、`高速计数器` 5→7），且内容对得上程序：`高速计数器.gx3` 报 `Counter_UseSet = 是：[0]`，那个工程正是只用 CH1；`三菱高速脉冲-双轴` 报 `Pos_OPRValid = 是：[0][1][2]`、`Pos_ClearSignOutValid = 是：[3]`。改动清单同时进报告第五节（`param_changes()`）和 CSV 的 `{工程名}_参数改动.csv`（`csv_param_table()`），两边同源不会打架；`export_csv()` 只有拿到 `meta` 才写这张表。三条边界：**通道 1/2 是各自独立的节点**（`_01`/`_02`），不是一条记录的两个槽；**组本身也占一条记录**（`NID_AnalogInput` 的值是组头字段，输出标成「组记录」）；**数组元素的语义没解**——只知道「第 k 个元素从多少变成多少」，不知道它对应哪个输入点（`wParallelIndex` 是 1..N 连续编号，但行序与元素序的对应无证据，不当点位用）。`--diff` 因此能报到「哪个参数从多少变成多少」，标量没变但索引槽变了的也照报。

**参数库读取按「路径 + mtime/size」缓存**（1.58.0）：`node_names()` 与 `item_kinds(series=)` 每进程只读一次，`series_of_cpuid()` 按值缓存；库被 GX Works3 重写后指纹变、自动重读（`lru_cache(maxsize=8)` 兜住历史版本）。返回的顶层字典每次是副本，**值对象是共享的、只读**。实测全库 23 工程 2152 → 1434 ms（P50，−33%），峰值内存不变。

**机型矩阵的口径**（1.59.0）：只收三菱官方产品页 / 官方 FAQ 能直接引的事实，每条都带 `source`；官方没写的显示「未列出」并注明原因——**缺省不是否定证据**，写成「没有」就是多下一个结论。数据只有 `references/model-matrix.json` 一份，`references/model-matrix.md` 是 `--render` 的产物，门禁逐字比对，手改必红。**同一字段的两个口径必须拆开写**（1.141.0）：`value` 是默认值、`max{value,source,note}` 是可设上限，**上限自带出处**；`note` 里藏第二个数字（`可设 128000 步`）会被 `--check` 判红。型号按**最长前缀**解析（`FX5UC-32MT/D` → `FX5UC`，不是 `FX5U`）。覆盖范围只到产品页能引的项目：程序容量 / 本体点数 / 内置模拟量 / SD 槽 / RS-485 / USB / 定位轴数 / 高速计数 / 以太网与 SLMP 帧型 / 连接数；**指令级差异、固件版本要求、扩展模块数量限制不在内**，那些必须查对应手册——矩阵没有的行不代表「没差别」。

**离线时间线的口径**（1.60.0）：**不解析三菱的导出格式、不猜列名**。GX Works3 维护页的事件历史确实「can be exported as a CSV file」（官方原文），但导出列随版本和勾选项变化，本机也没有任何一份真实导出样本——按印象写死列名，等于拿猜的东西当契约。所以列**必须由调用方显式给出**（表头名或 1 起的列号），缺省值只是 `1/2/3` 这样的位置兜底。它做三件事：① 按时间合并排序；② 对每条事件取 ±`--window` 内的变化，分「先行」（可能是原因）与「后续」（可能是结果）；③ 带 `--project` 时复用离线容器的交叉引用，指出先行软元件在哪个程序第几条指令被写、有没有第二个程序也在写、或者**本工程里根本没有驱动指令**（那更可能是外部写入）。三条硬边界：**只讲先后不讲因果**——数据里没有扫描周期与通信轮询的时基，「先行 100 ms」不等于「导致」；**多因不挑一个**——窗口内有多个软元件变化就如实说「无法定位单一原因」并全列出来，挑一个等于编；**初值不是变化**——宽表每个软元件的第一条样本标 `initial`，状态是「只有初值…没有变化——无法判断」。纯数字时间默认按毫秒解释（`--unit s` 可改），这个假设会打进输出抬头，因为「`1234` 是毫秒还是秒」猜错，整条时间线就是错的。输入列对不上、空文件、一行时间都解析不出 → 退 `2` 并说清是哪一列。

**上游信号溯源的口径**（1.61.0）：只跟「**谁写这个软元件**」这一件事，每条边都是真实指令（程序 id + 指令序号 + 原文），可以逐条核对；反过来**不告诉你因果**——中间隔着扫描顺序、双线圈覆盖、外部写入，这些都不在数据里。四条硬边界：① **条件集按 `MPS` 分支切**，`LD X0 | MPS | ANI X1 | OUT Y0 | MPP | ANI X2 | OUT Y1` 里 Y0 的条件是 `X0 X1`、Y1 是 `X0 X2`，整条梯级都算条件会把别的分支的触点算到它头上；② **只认「触点」角色**，比较指令（`LD> D0 K10`）算触点（它确实读了），但 `引用` 角色（`MOV D0 D10` 的数据操作数）**不追**——`uses` 只记「用了」不记方向，拿它当条件就是把「可能写」说成「读」；③ **数据软元件直接拒绝**（`D`/`W`/`R`/`ZR`/`Z`），`MOV`/`BMOV` 的写入方向没有判据，追下去只能猜；④ **多写入点不挑一个**，有几个列几个。追不下去时分四种情况说清：外部输入（`X`）/ 系统软元件（`SM`）/ 无线圈写入（有数据指令可能写它，**不写成「没有」**）/ 工程里根本没这个点（多半是编号打错）。另有三种停法：**自保持**（同梯级读到它自己）、**成环**（已在当前链上）、**见上**（同一软元件已在别处展开）。**本库 23 个工程里跨程序传递的软元件是 0 个**——多程序工程都走 `FUNCALL` 参数，所以跨程序路径只有合成测试覆盖，别当成实测结论。

**覆盖边界的口径**（1.61.0）：`describe_program` 走 `MilDB` 指令表，**LDDB 里的 ST 块与 FB 体不在其中**。全库 33 个 ST 块 + 3 个 FB 调用块分布在 11 个工程，以前一个字不提——等于默认「这工程全是梯形图」，那是「把没看到说成没有」。现在 `meta["unparsed"]` 报块数，终端与报告各出一行「覆盖边界」，报告第三节开头再加一句「这不是「确认没问题」」。**只说「未解析」，不说「空块」**：这 33 个块的正文都是 `st=c{t=#:st=i}`（无 token），但本机**没有一份有语句的样本**，说不清「空块」与「没解出来」的区别——猜一个就是编。

**操作数渲染的口径**（1.53.0）：`K`/`H`/`E` 常量**由平铺流的 token 决定**（`K_*` 整数、`H_*` 十六进制、`E_2n` 实数），`vt=Aea` 只是槽位「允许实数」的声明、不能当类型用——实测 `PLSY K7680 K64000 K1` 三个操作数全带 `vt=Aea`，按浮点解会把轴号渲染成 `E1.401298e-45`。没有可用 token 时退回 `vt`，且**次正规数一律按整数重解**（`0 < |x| < 1.175e-38` 不可能是人手写的实数，那是整数位模式被当 float32 读了）。全库曾 61 个整数常量被误渲染，修复后次正规数 0 处。

**`R25` 的口径**（1.53.0，1.78.0 用官方手册复核）：程序用 `K1..K4` 指定轴，参数里该轴的输出确认表（`NID_HSIO_OCheck_C{n}PulseOutputPulse`/`Cw`/`Ccw`，16 项对应 Y0–Y17）全空 = 没有端子会出脉冲。四道闸：型号 `FX5U*`、参数里有该轴的表、轴号只认 `K1..K4`（`PLSY … Y0` 兼容写法不判，它不依赖这张表）、轴号位置只收 `DSZR`/`DRVI`/`DRVA`/`PLSY`（第 3 个）与 `PLSR`（第 4 个），`DRVT`/`PWM` 不判。**语义证据**：`NID_HSIO_Pos_*` 的 4 项 = 轴1…轴4，`C1–C4` = 轴1–轴4，脉冲点 `Y(轴−1)`、方向点 `Y(轴+3)`；双轴工程用 `K2`/`K3` 与参数 C2→`Y1`、C3→`Y2` 完全对应，四工程零例外。**`NID_HSIO_ICheck_Interrupt_*` 那批仍无证据，不碰。**

**1.78.0 手册复核的结论**：轴号位置全部与 FX5 编程手册 `JY997D58901-Y` 的操作数表一致（`--instr DDRVA` 可复现），而且每个定位指令都分「FX3 兼容操作数」与「FX5 操作数」两个变体——前者这一位是**输出脉冲的 Y 编号 `0～3`**，后者才是**轴编号 `K1～K12`**，位置相同，所以这张表对两种写法都成立，而 `_axis_number` 只认 `K([1-4])` 所以只判 FX5 写法。**但 `PLSR`/`DPLSR` 是 FX3 指令、FX5 不支持**：FX5 用户手册（应用篇）`JY997D58701-AA` 附10「代替功能」原文要求「从PLSR/DPLSR指令调换至DRVI/DDRVI指令」，FX5 编程手册里也查不到这两条。它们在表里只为「读入 FX3 兼容程序时不静默漏判」而留，**不是 FX5 的能力**——别把这句读成「本工具支持 PLSR」。另外手册允许轴号到 `K12`，而参数里只有 `C1–C4` 四张输出确认表，所以 R25 实际只覆盖 CPU 本体 4 轴，轴 5–12 不在判据范围内。

**中断配置的口径**（1.55.0）：输入中断在参数里是**三张 16 项勾选表**——`NID_HSIO_ICheck_Interrupt_Rise` / `_Fall` / `_Both`，元素值 `0x25CB`（`○`）表示勾上、`0x20`（空格）表示没勾，与 `NID_HSIO_OCheck_*` 同构。**元素序是十进制位置、X 编号是八进制**：第 8 项是 `X10` 不是 `X8`。1.53.0 把这批记成「16 项语义无证据」是看错了——不是 16 个节点，是 3 个节点 × 16 元素，全库 23 个工程都同时有这三个节点。

**`R26` 的口径**（1.55.0）：程序里有中断程序（`FEND` 之后、以 `IRET` 结尾的分区），但**整个工程**没有 `EI` → 中断永不执行。手册：PLC 通电运行后默认处于中断禁止状态，需要 `EI` 才响应。**`EI` 是 CPU 全局状态**，写在哪个程序里都算，所以 `review_project` 先扫一遍全部程序再逐程序审查，判据是**工程级**的。**故意不拿中断指针号去和参数里的中断输入对账**：`三菱运料系统.gx3` 的指针是 `I2`、参数里 `ICheck_Interrupt_Rise` 第 2 项也正好勾了，看着就是「`I2` ↔ `X2`」，但同一工程里有 `HSCS`/`HSCR` 各 6 条、中断体里就是 `DHCMOV K0 SD4500`——那个 `I2` 更可能是**高速计数器中断**。1 个样本、又能被另一种解释讲通，就不是证据；按这个映射报警会把正确工程报成错的。

报告因此多一节「六、中断配置」，把「参数里勾了哪些中断输入」「程序里有哪些中断程序」「全工程有没有 `EI`」**并列呈现、不做配对判断**，并在节末注明指针映射未核实。没有中断数据也没有中断程序时这一节整节不出现。

`--diff` 的口径：快照只比「每程序指令/梯级数 + 每软元件角色计数 + 审查发现」，**不比指令原文**——两版之间指令序号没有可比性，插一条后面全位移，按序号比会报出一片假差异。软元件跨程序合并后比，范围终点不产生假差异；已删除的软元件用**旧版**注释表渲染。**「程序 id 在两版间稳定」是对的**（1.76.0 更正；1.74.0 曾把这条改成相反的说法，那是错的）：id 是程序身份，同一程序改内容它不变，所以「程序已改」认得出来；要看改的是哪几条，再用 `--lines` 的指令对比。抬头另有一行 `参数 N 组 ｜ M 组有变化`：参数组数通常不变，变的是组里的内容；**没有这一行时，「只调了参数」的版本对比在抬头看是五个 0，会被读成「没改」**。**有差异是正常结果，退出码仍 0**（只反映读到了没有）；`--json` 输出 `{"old", "new", "diff"}`。

**「没有差别」分两档说（1.76.0）**：默认口径只看条数、软元件角色、审查发现、参数，**不比指令原文**——`MOV K1 D0` → `MOV K5 D0` 这种改法条数一个不差、软元件还是那个 `D0`，在这个口径下完全隐形。所以不带 `--lines` 时只说「**在已比的口径下**没有差别」并点明「没比指令原文」；只有真逐条比过（`--lines` 且两版程序全配上）才说「两个版本没有差别」。**把「我没比」讲成「它没变」是假否定**，和 1.74.0 那个「只改参数却说没差别」是一对。

`--csv` 的口径：导出 `{工程名}_IO分配表.csv`（地址/信号名称/方向/用法/备注）、`_软元件清单.csv`（多「类型」列）、`_审查发现.csv`（级别/编号/**置信度**/程序/说明/证据/**反证**/**改法**/**验证方法**，9 列）、`_参数改动.csv`（读到 `.w3pa` 才写）。「备注」列自动挂该点相关的审查发现，按软元件名**精确**匹配（`Y1` 不命中 `Y10`）。编码 **UTF-8 BOM + CRLF**——没有 BOM 时 Excel 双击打开中文乱码，没有 CRLF 时部分版本会把整个文件挤成一行。

**`--csv` 是目录、`--report` 看有没有 `--all`**（1.101.1）：`--csv` 把 4 个 csv 写进**目录**（单工程）或每工程一套子目录（`--all`）；`--report` 单工程是**文件**、配 `--all` 才是目录（每工程一份 `.md`）。这两个以前都会崩：

| 用法 | 以前 | 现在 |
| --- | --- | --- |
| `--csv 报告.csv` | 静默建出目录 `报告.csv/`，里面 4 个 csv，看着像个坏掉的文件 | 按目录 `报告` 处理，stderr 说明后缀被去掉 |
| `--csv <已存在的文件>` | 抛 `FileExistsError` 栈，**退出码 1**（契约里 1 = 达阈值，等于「崩溃被当成查出了问题」） | 退 **2**，说清「参数是目录，不是文件」 |
| `--report <已存在的目录>`（单工程） | 抛 `IsADirectoryError` 栈 | 退 **2**，并说明「配 `--all` 时才是目录」 |

`--help` 里也改成了 `--report PATH` / `--csv DIR` 并写清是文件还是目录——**flag 名与参数形态不一致时，帮助文本是唯一能拦住用户的地方**。

**`R03`/`R06`/`R07` 的误报闸**（1.62.0）：三条都吃过同一个亏——**`xref.uses` 只记「用了」，不记方向**。① `R03` 只看**相邻两次 `SET` 之间有没有 `RST`/`ZRST`**：`SET→RST→SET` 是正常的「重新置位」（实测 `三菱练习2.gx3` 的 `M1`），旧判据只数 `SET` 次数就报「被 SET 了 2 次」，是假结论。② `R06`/`R07` 只报**既没有线圈写入、也没有数据操作数引用**的设备：`HSCS K20000 K1 M2` 的第 4 操作数是置位目标、`DSZR … K1 M2` 的 `M2` 是原点回归完成位（`三菱高速脉冲-单轴.gx3` 里注释就写着「轴1回原点完成位」），但角色只是「引用」，报「从不驱动」就是编。**不建方向表**——那要逐条指令的语义，建一半比没有更危险。被排除的几个在消息末尾**点名报出**（「另有 5 个（…）以数据操作数出现过、方向未判定，未计入」），静默少报和误报一样糟。改完基线 7 警告 / 12 提示 → **6 警告 / 11 提示**。（`R03` 在 1.65.0 又换了一次判据，见下面「`R03` 收紧成抄重的硬证据」。）

**范围复位的口径**（1.63.0）：`RST M0 M100` 是**范围复位**，一次覆盖 M0..M100。`Xref.uses` 里只会出现两个端点（`M0` 记「复位」、`M100` 记「范围」），**中间的 M1..M99 一个字都没有**。所以 `R04`（`SET` 无 `RST`）只查 `uses` 等于只看端点——实测全库 4 条 `R04` 发现、7 个软元件（`M1` 落在 `RST M0 M100` 里、`Y2` 落在 `RST Y0 Y100` 里）**全是这么误报出来的，一条真的都没有**。现在 `Xref.reset_ranges` 单独留一份完整区间记录，`reset_covered(device)` 回答「这个软元件落在哪些范围复位里」。三条边界：① **族必须相同**——`RST M0 M100` 不覆盖 `D0`；② **编号按十进制比较**，不管 X/Y 是 8 进制还是 16 进制——同一个串按十进制解释总是 ≥ 按八进制解释，区间只会偏宽，偏宽只会多算覆盖（少报一条），不会凭空多报，而这判据的用途就是「别把有复位路径的说成没有」；③ **只回答「有没有可能被复位」，不回答「什么时候复位」**——覆盖了不等于那条复位就落在你想的那一段里，所以需要「某一对指令之间有没有复位」的判据用不了它（1.63.0 的 `R03` 用过带 `low`/`high` 的版本，1.65.0 换判据后没人用了，参数已删）。反证里原本就写着「可能由 `ZRST` 复位」，但判据没去查——**免责声明不能当成已排除**。

**`R03` 收紧成「抄重的硬证据」**（1.63.0 降提示 → 1.65.0 换判据）：`SET` 是**幂等**的，同一个位被三条梯级各置位一次和一条梯级置位一次结果完全一样——多处置位**本身不出错**。1.63.0 因此把它降成提示，但 1.64.0 结束时它仍然占着全库 13 条发现里的 4 条（31%），逐条核过全是噪音：

| 工程 | 软元件 | 三处 `SET` 的条件 |
|---|---|---|
| `三菱运料系统.gx3` | `Y2` | `LD M1` / `LD M2` / `LD M3` 三个顺序步（`M1∧T0`、`M2∧T1`、`M3∧T2`） |
| `投币系统.gx3` | `M0` | 同一 `MPS` 块三个并联分支（`AND Y0` / `AND Y1` / `AND Y2`） |
| `三菱简易投币机.gx3` | `M0` | 同上 |

**没有任何一组条件完全相同**。所以 1.65.0 把判据从「`SET` 了几次」换成**「梯级条件有没有一字不差」**——那才是复制粘贴后忘了改条件的**硬证据**，而不是「多半是抄重」这种推断。条件取「梯级起点到该 `SET` 之间、**排除驱动/复位指令**」的文本序列：排除驱动是为了让「同一条件 + 两个 `SET`」得到同一个序列，否则前一个 `SET` 会把后一个的条件文本撑长、抄重永远比不出来。级别回到**警告**（条件一字不差是可确认的事实）。两条边界：**`MPS` 分支内的抄重会漏报**（后续分支累积了前面分支的文本，两条看起来就不一样了）——宁可漏，只报「整条梯级从头抄到尾」这种确定的形状；**条件差一个字就不是抄重**（`AND Y0` vs `AND Y1` 是并联置位）。改完全库 `R03` **0 命中**，基线 13 条发现 → **9 条**（0 错误 / 2 警告 / 7 提示）。

**置信度与反证的口径**（1.51.0）：`confidence` 三档 **确认 / 推断 / 无法确认**，默认「确认」；`counter` 写「什么情况下这个结论不成立」。判据是**结论会不会被程序之外的东西反转**：`R02` 双线圈、`R08` 缺标号这类是程序文本里的事实，标确认；`R04`（可能由初始化程序/上位机复位——`RST S1 S2` 的范围**已经算进去了**）、`R06`（输出可能由上位机/通信写入）、`R07`（M/L/B 由 HMI 或别的程序写）、`R16`（可能靠扩展模块/远程 IO）、`R17`（项目可能不要求注释）标**推断**。**标推断就必须写反证**——没有反证就不许标推断，这条有测试守着。终端把推断标在行首（`[提示·推断]`），报告发现表加「置信度」列、逐条证据加「**反证**」行。全库 9 条发现里 2 条确认、7 条推断——**别把推断当缺陷报**，这是评审里最容易让报告失去可信度的做法。级别对应评审的 P1–P3（错误/警告/提示），**P0 安全评审不做**。

**改法的口径**（1.52.0）：`FIXES` 按检查码查表，**每个码都必须有一条**，`finding()` 自动带 `fix`，**不是每个调用点各传一份**——31 个调用点共用 25 个码，逐点写必然有漏，查表 + 一条「`set(FIXES)` 必须等于全部码」的测试才能保证新加检查项时不会忘（**所以这里不写具体码数**：写一次就过期一次，1.54.0 刚因「24 个码」这句话栽过）。写法三条：**落到指令**（`R01` 补 `END`、`R13` 说 `MPS`/`MRD`/`MPP` 怎么配，不写「建议优化」）；**改法依赖工艺时给互斥选项 + 先确认什么**（`R24` 是改参数还是改程序取决于现场接哪一路，工具不替用户选）；**反证与改法不重复**（反证答「为什么可能不成立」，改法答「动什么」）。报告「逐条证据」加「**改法**」行——**没有证据行的 `R01` 也会出现**（以前会被跳过）。**终端不加改法**：一条发现已有消息 + 证据 + 反证三行，再加会把交互输出挤成报告；终端负责快速扫，改法在报告与 CSV 里看。

**验证方法的口径**（1.56.0）：`VERIFIES` 与 `FIXES` **同一个码集**（有测试钉住集合相等），`finding()` 自动带 `verify`。三个要件里这一条最容易被写成废话，所以三条规矩：① **落到动作**——说清在 GX Works3 的哪个界面看、监控哪个软元件、仿真里怎么推，不写「建议进一步验证」（有测试扫动词）；② **能证伪**——要能推翻这条结论，否则只是走过场：`R06`/`R07` 的验证就是「从 HMI 写一次，会变说明是外部写入、本条不成立」，`R04` 是「找得到 `RST` 就不成立」；③ **每条独立可读**——**不许写「同上」**，因为 CSV 一行就是一条，读者看不到上一条。改法答「动什么」、验证答「怎么看它对不对」，两段不许是同一句话（有测试）。

`--lines` 的口径：对两版都存在的程序，用 `difflib.SequenceMatcher` 做最长公共子序列对齐，精确到「第 N 条 `- 旧` / `+ 新`」。**`autojunk` 必须设 `False`**——默认会把「出现频率超 1% 且序列超 200」的元素当噪声，而 `OUT`/`LD` 在 PLC 程序里正好命中，实测会把「改 1 条」报成「改 51 条」。对齐后插入不会被误报成「后面每条都改了」。单处超 8 条、总处数超 20 处截断并注明。新删的程序不做指令对比（已在「程序变化」报过）。

**配对规则（1.76.0 更正）**：按程序 id 配对——id 是程序身份，同一程序改内容它不变，这条路本来就走得通。1.74.0 曾认定「id 是内容哈希，所以 `id 相同` 必然没有 hunk、`内容变了` 的配不上对，`--lines` 在真实工程上从来不会有输出」，前提是错的：实测 `三菱高速脉冲.gx3 → 三菱高速脉冲-单轴.gx3`（同 id `6e6ebe96`，指令 38 → 69）正常报出 2 处 hunk。另外**两边各只有一个程序时也直接配对**（一对一是唯一配法），抬头标出原 id（`程序 2439fc52…（原 8a43c97c…）`）；两个以上且 id 不相交时不按顺序硬配（zip 条目顺序不是程序身份），但**要说一句为什么**——现在分两档：一个都没配上说「id 全不相交」，部分配上说「另有 N 个没比」。静默返回空会让人以为「两版指令一模一样」。

`check_mitsubishi_tools.py` 额外探测官方 Open Interface：`GPPW3/GXW3Call.dll` 是否在位、6 个业务 coclass 是否注册、DLL 的 SHA-256。它只读文件与注册表，**不加载 DLL、不建 COM 实例、不调用任何方法**；探测到「在位且已注册」只到第 2 层（依赖在位），不是第 6 层。同时输出 `DLL 架构 / 宿主位数`：该 DLL 是 32 位，64 位 Python 加载会 `WinError 193`，调用前先看 `host_compatible`——**不匹配时会直接给出下一步**（用同架构宿主跑 `gxw3_open_probe32.py`），而不是只丢一个「不匹配」。

**结论句只说它真正证明的事**（1.152.41）：`结论：GX Works 在位` 回答的是「能不能开工程」；「能不能读 .gx3」另有一行 `读 .gx3 的通道 : MCP 1/5 在位（…）；缺 …（逐条修法见 `package_check.py` 的 W11）｜离线容器 可用`。来由：GX Works 在位、结论「可用」，而五个 MCP server 缺四个，`mitsubishi_mcp_cli.py` 一律报「缺件」——**两个工具对同一个问题各给一个答案**，用户按「可用」去读，撞墙。`--json` 里对应 `channels` 三个字段。

### 库内模块（有接口、不直接给命令行）

三个模块**没有 `__main__`**，是给别的脚本 import 的。列在这里是因为「盘上有个文件、文档里
一次没提」等于它不存在——查的人不会去 `ls scripts/`。

| 模块 | 公开接口 | 干什么 | 谁在用 |
|---|---|---|---|
| `cli_fail.py` | `emit(json_mode, code, message, template=None, **fields)`、`utf8_stdio()`、`JsonAwareParser` | 失败出口：人话走 stderr，`--json` 另给一份带 `error`/`exit_code` 的结构。**收进来之前，13 个带 `--json` 的脚本里 7 个在失败时 stdout 一片空白**——调用方 `json.loads(stdout)` 抛的异常和「程序崩了」分不出来 | 20 个脚本 |
| `param_db.py` | `find()`、`node_names()`、`series_of_cpuid()`、`item_kinds()` | 读 GX Works3 自带的 `GPPW3\Service\Native\ParameterDB.db`：`NodeIDTbl` 把 `.w3pa` 记录头里的**节点 ID**（`0x1bbd`）翻成 `NID_*` 名字，`ParamItemConvInfoTbl` 给每项的类型/宽度/换算系数。**只读 SQLite，不加载 DLL** | `review_program.py` |
| `plcopen_xml.py` | `parse_plcopen_instructions()`、`summarize_plcopen_xml()`、`parse_plcopen_pous()`、`judge_plcopen_export()` | 解析 `ExportProjectXml` 的产物。**名字里的 PLCopen 是三菱自己的叫法，不是标准 TC6**——标准用 `<contact>`/`<coil>` 描述元件与连线，GX 导出的是 `<instruction step= content="LD X0"/>` 这种指令清单 | `cross_validate_channels.py`、`gxw3_open_probe32.py`、`scan_instructions.py` |

判据 `ScriptInventoryTests` 钉住「`scripts/*.py` 每一个都在本文件里出现」——**加脚本不改文档会红**。

## 二、只读 MCP CLI

```bash
python scripts/mitsubishi_mcp_cli.py doctor
python scripts/mitsubishi_mcp_cli.py gx3-tools
python scripts/mitsubishi_mcp_cli.py gx3-read --file <project.gx3>
python scripts/mitsubishi_mcp_cli.py gx3-read --file <project.gx3> --tool leer_ld --program <id>
python scripts/mitsubishi_mcp_cli.py gx3-read --file <project.gx3> --tool referencia_cruzada --filter Y0  # 交叉引用只看某个软元件
python scripts/mitsubishi_mcp_cli.py bridge-tools
python scripts/mitsubishi_mcp_cli.py gxworks2-tools
python scripts/mitsubishi_mcp_cli.py multiplc-tools
python scripts/mitsubishi_mcp_cli.py agent-check
python scripts/mitsubishi_mcp_cli.py agent-smoke        # 临时工程副作用
python scripts/mitsubishi_mcp_cli.py all                # 含 agent-smoke
```

退出码：`0` 成功；`3` 运行失败；`2` 参数错误。stdout 只输出 JSON，stderr 单独保留错误尾部。`gx3-read` 只调用六个白名单工具，读取前后核验 SHA-256 / 大小 / `mtime_ns`；`--timeout` 是握手与调用合计时限。

`multiplc-tools` 多一个 `backends` 段：读聚合器配置，静态检查每个**启用**后端的
`command` 在不在盘上。`disabled`（`enabled: false`）、`deferred`（`${VAR}` 占位符或
裸命令名，静态判不了）与 `missing`（真写死路径且文件不在）分三个字段记。
**`tool_count` 变小时先看这里**——聚合器某个后端起不来时它不报错，只是少列那一批工具
（2026-11-29 换 `gxworks-agent` 装法，`multi-plc` 就这样从 55 静默掉到 1）。

## 三、官方手册库（e-Manual）

```bash
python scripts/manual_index.py --list                        # 本机有哪些手册
python scripts/manual_index.py --search SD6020 --limit 5      # 段落级检索
python scripts/manual_index.py --page text/0C05B.html --manual JY997D58901
python scripts/manual_index.py --page 0C05B --manual JY997D58901   # 裸页号也收（1.99.0）
python scripts/manual_index.py --page 0C05B --manual JY997D58901_Y  # 下划线/小写也收（1.102.0）
python scripts/manual_index.py --tables text/0B000.html --manual JY997D58901
python scripts/manual_index.py --instr DPLSY --manual JY997D58901
python scripts/manual_index.py --symbol "+" --manual JY997D58901
python scripts/manual_index.py --error 1080
python scripts/manual_index.py --device SM51
python scripts/manual_index.py --device-list SM80
python scripts/manual_index.py --latch M500          # 出厂默认锁存范围（按机型分列）
python scripts/manual_index.py --latch               # 整表并排（机型 × 软元件族）
python scripts/manual_index.py --range D1000         # 这台机型支持到多少号（按手册进制判）
python scripts/manual_index.py --interrupt I2
python scripts/manual_index.py --interrupt --series iQ-F        # 只看 FX5 的中断表（33 行）
python scripts/manual_index.py --list --series iQ-F             # 产品系列过滤
python scripts/manual_index.py --list --model FX5U              # 型号过滤（精确）
python scripts/manual_index.py --variant-candidates             # 重推词形变体候选（4.4s）
```

手册库是 **GX Works3 装的**（`C:/ProgramData/MELSOFT/e-Manual Viewer/…`），不是本技能自带的。`.msql` 是标准 SQLite（`SQLite format 3\0`），标准库直接 `mode=ro&immutable=1` 只读打开，**不复制、不缓存、不改动**。库不在时退 **3** 并说明「是没装」；`--search` 没命中退 **1**。`MITSUBISHI_MANUAL_ROOT` 可指定别的位置。

### 判读硬边界（细节与证据见 `references/manual-index-notes.md`）

| 容易错的地方 | 正确口径 |
|---|---|
| 把 `--list` 的「页」当 `count(*)` | 页 = `CNT_TYPE='text/html'`；`count(*)` 是**资源行**（含图片/CSS/gxr），本机 14,107 vs 47,355，差 3.4 倍。**47,355 永远不是页数** |
| 只搜一个词就下结论 | `出错`/`错误`、`软元件`/`设备`、`锁存`/`保持`、`复位`/`清除` 在手册层面是两批。命中一批时脚本会另报「另有 N 本」，**别把两批塞进同一个列表** |
| 拿 `--instr` 断言参数个数 | 它给的是「这一节的操作数表」，不是「这条指令的准确参数个数」：一个 `<h5>` 可能放多条指令共用一张表。能核「叫什么、什么类型」，不能核「写错了没」 |
| 拿 iQ-R 的表套 FX5 | `I0`～`I15` 在 iQ-R 是「来自于模块的中断」，在 FX5 是别的东西。手册不同、表结构也不同（设备表三种结构、中断表四种列结构） |
| 把勾选矩阵当文本读 | 勾是图片不是文本：`iA.gif`=`○` 可用、`i21.gif`=`△` 有条件。而 `<ol class="Asterisk">` 脚注会推翻勾——「这一列允许出现」≠「这里能用」 |
| 同一编号当成两个东西 | 本机 1934 个 SM/SD 编号里 214 个有 ≥2 种名称。按编号查会把所有叫法一起列出，那是同一颗继电器改了叫法 |
| 深度/截断提示照做 | 提示里给的每个动作都要能真执行：`--depth` 到上限时「再加 `--depth`」是假提示，已修成说「已到上限 8」 |

逐版记录（1.79.0 → 1.118.0，**26 条**）在 `references/manual-index-notes.md`：每条都写着「当时怎么错的、怎么验的、哪条判据验过没漏」。

## 四、门禁与回归

```bash
python scripts/package_check.py                          # 十一项发布自检
python scripts/package_check.py --zip <path.zip> --json
python scripts/package_check.py --zip <path.zip> --against .   # 再逐字节比一遍：包是不是改之前打的
python scripts/package_check.py --probe-mcp              # 额外真连五个 MCP 复核工具数常量（约 28 秒）
python evals/run_evals.py                                # description 触发粗筛
python evals/run_evals.py --min-hits 3 --json
python evals/test_mitsubishi_mcp_cli.py                  # 1337 项协议/完整性/门禁回归（总入口，= 七个分模块之和）
python evals/test_package_check.py                       # 只跑门禁那一块（拆分后可单模块跑）
python tests/run_golden.py                               # 17 项 golden 断言（单工程 11 + 多工程 6）
python tests/run_mutation.py                             # 27 项变异测试：真实工程上注入缺陷，看判据报不报
python tests/run_mutation.py --root <资料库> --verbose
python evals/run_judge_mutation.py                       # 99 项判据变异：把守卫删掉 / 把文档改回缺陷，看判据报不报
python evals/run_judge_mutation.py --self-test           # 自检：注入一条不影响行为的变异，必须判「没咬住」
```

**加/删用例之后，这几处会连锁报红**（1.152.39 实测：改一个总数，四个门禁各报一次，
我为此重跑了三轮全量回归）。按这个顺序改，一轮就绿：

1. **四处总数声明**——`SKILL.md` 的「N 项回归」、`references/tools.md` 的「**合计 N 项**标准库回归」、
   `references/gx3-and-tools.md` 的「**N 项**协议…」、`scripts/README.md` 的命令注释
   （`SuiteSizeTests.test_stated_total_matches_the_loader` 管这一组）。
2. **`tools.md` 的推导式**——`Ran 2N tests` 与 `N×2` 必须同时改
   （`test_the_doubling_claim_stays_true` 会算给你看：`2×N` 等于多少、`Ran` 写的多少）。
3. **`run_judge_mutation.py` 里「文档里的用例总数写回旧值」的 `old`**——它就是那四个数之一。
4. **`test_package_check.py` 里 `JudgeOwnCountTests` 的自述**（「今天 N 处（M 带前缀 +
   K 裸名）」这类）——它数的是判据自己扫到多少，加用例/加开关就会变。
5. **`run_judge_mutation.py` 里两条依赖上面那句注释的变异锚点**（「判据注释里的处数写错」
   「判据注释里的声明被删掉」）——注释一改，原文就命不中。

漏掉任何一处都不会静默：`JudgeMutationCaseTests` 报「原文命中 0 次」，
`JudgeOwnCountTests` 把「注释写的三元组」和「今天实际的三元组」并排打出来。
**这就是它们该有的样子**——比「文档过期了没人知道」好得多，只是别指望一次就改全。

`package_check.py`：C1 单顶层、C2 引用与同文件章节锚点（`§十四` 与 `](#目录锚点)` 两种都查——目录链接写错了不会报错、只会点了没反应）、C3 机器绝对路径、C4 版本一致且文档项数等于源码 `def test_` 数、C5 frontmatter、C6 路由资源与参考页覆盖、C7 目录层级、长页目录（>100 行须有 `## 目录`）与 `SKILL.md` 单节体量（≤12000 字符）、C8 工具依赖、C9 语法可编译、C10 golden 资产。退出码 `0` 全合规、`1` 有违规、`2` 参数错（`--zip` 路径不存在时报 `C0`，与 C1–C10 的真实违规分开）。

`--zip` 只验**结构**：顶层目录唯一、没有 `__pycache__`、没有越界路径。这些都合法，
**而包里是改 bug 之前的代码**——那种包一样能过全部十一项。所以收口时再加
`--against <包根目录>`：它把 zip 里每个文件与磁盘上的同名文件**逐字节**比一遍，
三种差异各报各的（同名不同内容 = 改了没重打；只在 zip 里 = 旧版残留；只在磁盘上 =
忘了打包）。不给 `--against` 时输出会多一行 `注意：…没和磁盘比`——**不说的话，
「只验结构」和「验了新旧」在屏幕上长得一模一样**，都是那句 `PASS`。`--against`
指到别的目录（没有 `SKILL.md`）时退 `2` 报 `C0`，不吐一份几百条的假差异清单。

**打发布包**（顶层目录固定、跳 `__pycache__`/`.git`/`.workbuddy-ai`/`work`；漏跳会被 `--zip` 报 C1）：

```bash
python -B - <<'PY'
import zipfile, pathlib
skip = {"__pycache__", ".git", ".workbuddy-ai", "work"}   # work/ 是脚本产物
root = pathlib.Path(".")
out = "../mitsubishi-plc-learning-v<版本>.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(root.rglob("*")):
        if p.is_file() and not (set(p.relative_to(root).parts) & skip):
            z.write(p, "mitsubishi-plc-learning/" + p.relative_to(root).as_posix())
PY
python -B scripts/package_check.py --zip <刚打的包> --against .
```

**C11 有个自己看不见的盲区**：它比对的是「文档写的工具数 vs `MEASURED_MCP_TOOLS`」，可常量本身写错时它不响——`multi-plc` 实测 55、文档与常量都写 52，一路 PASS。`--probe-mcp` 补上另一半（常量 vs 实测）：真连五个 server 拿 `tool_count`，对不上判 C11 红并直接给出改法（`MEASURED_MCP_TOOLS["multi-plc"] = {55}`）；连不上判 W11 提示，不染红别人的机器。它要起五个子进程，所以**默认关闭**；`--zip` 下不生效并会明说跳过（验包不验本机环境）。

**W11 报缺件时会连修法一起报**（1.152.40）：按 launcher 路径里 `mcp-servers/` 之后的相对路径，去同目录的 `*.zip` 里找同名条目——找到就说「盘上哪个包、里面哪一条、解到哪」，找不到就说「盘上没有能补它的包」。来由很具体：`gxworks3-mcp-bridge.zip` 在 `mcp-servers/` 里躺了四天，里面 `bin/Release/.../GXWorks3Bridge.exe` 正是缺的那一个，而 W11 每天只报「不存在」——**修法是一行解压，可读到的人不知道**。解压后本机缺件从 5 条降到 4 条，`mitsubishi_mcp_cli.py bridge-tools` 实测 `tool_count: 7`，与 `MEASURED_MCP_TOOLS["gxworks3"] = {7}` 一致。

`run_mutation.py` 是**判据可达性**的门禁，和 golden 分工不同：golden 冻结「解析结果」防退化，变异测试回答「这 26 项判据在真实指令序列上到底能不能报」。做法是拿真实工程的完整指令表，注入一个最小缺陷（删 `END`、复制一条 `OUT`、`SET` 一个没定义的步……），断言「该码出现 + 不出现别的码」。**为什么不用合成夹具**：夹具是照着判据写的，用同一份理解验证同一份理解；而且它缺了真实工程里必然存在的东西（`END`/`FEND` 收尾、`MPS` 分支、范围复位），`R14` 的 bug 就是这么漏了十个版本。缺工程时**跳过并明说**，不静默通过——「没测」不能算「通过」。退出码 `0` 全过、`1` 有变异没抓到、`2` 一个工程都读不到。

`run_judge_mutation.py` 换了个变异对象：`run_mutation.py` 改的是**梯形图**，它改的是
**判据自己的源码**（把 `if args.json:` 删掉、把 `_note` 改回 `print(message)`、塞一处
裸 `print(…, file=sys.stderr); return 2`），然后断言指定用例**变红**。回答的是
「这些判据真会咬吗」——**手工跑过一次、绿的**，那不是验收，是不可复现的一句话。

三条设计约束：①**每条都配一条对照**——`test_id` 先要在未变异的副本上跑绿，否则
一个「永远红」的判据（import 就崩）也会被当成抓住了；②**在副本上改**——`copytree`
到临时目录，源码目录全程只读，中途被打断也不会留下一个改坏的包；③**原文必须唯一
命中**——命不中说明源码改过了，这条变异已经不在测它以为在测的东西，直接判错而不
是「跳过算过」。另有 `--self-test`：故意注入一条**不影响行为**的变异，必须被判成
「没咬住」——自检红了，说明这个脚本的失败分支是活的。退出码 `0` 全抓住、`1` 有
变异没抓住（或对照就没绿）、`2` 环境不成立。

`run_golden.py` 冻结已记录的「练习1.gx3」实读事实，纯文本、不启动 GX Works；它只防退化，不替代原生编译、仿真回读或真机行为。

**散文卫生**（`test_package_check.ProseHygieneTests`，1.152.19）：活文档正文里查四类机械瑕疵——中文里的半角标点、功能词叠字（同一个功能词连写两遍）、括号内侧空格、标点前空格或重复标点，另加「整篇 `（`/`）` 配对」。这些是**生成过程留下的指纹**（拼句子时插了个从句、把半角逗号当分隔符），不影响任何断言，所以回归永远绿。扫之前先剥围栏代码块、把行内代码替换成占位符 `X`——举语法例子时写 `a,b` 是对的。**这类「今天 0 处」的判据必须配正向对照**：每条规则先喂一个必然违规的样本，咬不住就当场红，否则正则写坏成永不命中也是绿的。四类规则在 1.152.19 上线时**全 0**，它守的是下一次。**副作用要知道**：这条判据上线十分钟就抓到了本节第一稿——我为了讲清「叠字」是什么，把那个词连写了两遍当例子，于是自己违规。**说明「叠字」时不许写实例，只能说「同一个词连写两遍」。**

## 五、性能（1.75.0 / 1.101.0 实测）

### 手册查询（1.101.0）

把 12 个命令逐个跑一遍记耗时，`--symbol` 6.11 秒最慢。profile 显示 `overview()` 占 5.45 秒、几乎全在 `_grid()`——它对全库 14107 页的每一张表都跑 12 个正则拆格子，可要的只有表头含「指令符号」的几十张。**同一个模块里 `devices()` / `error_codes()` 早就加了这道前置过滤，`overview()` 一直漏着。**

| 位置 | 做法 | 效果 |
| --- | --- | --- |
| `overview()` | 页级：`"指令符号" not in raw` 跳过整页 | 5.51s → 0.49s（11 倍），6579 行一致 |
| `_two_tables()` | 表级：`"操作数" not in body` 跳过整张表 | 1.56s → 1.14s（1.4 倍），2325 块一致 |
| `_paragraph_split()` | `count(*)` → `select 1 … limit 1`（只问「有没有用这个词」，与用了几次无关） | 2.05s → 0.71s（2.9 倍） |

| 命令 | 改前 | 改后 |
| --- | --- | --- |
| `--symbol +` | 6.11s | **0.80s（7.6 倍）** |
| `--variant-candidates` | 4.28s | **2.16s（2.0 倍）** |
| `--instr DPLSY` | 1.76s | 1.63s |
| `--device SM51` | 1.09s | 1.07s |
| `--error 1080` | 1.12s | 1.10s |

**1.113.0 起 `--device` 变慢了**：设备表行数 4531 → 5517，进程内 0.97s → 1.34s、墙钟 1.39s
（`--device-list SM` 同量级）。上表那两行是 1.101.0 的数，别拿来对照现在的版本。多出来的
时间全在 `_grid()`——预筛页从 396 张放宽到 1148 张，见「设备表有三种结构，不是两种」。

**没有 git 时怎么证明输出没变**：拿安装副本（`~/.workbuddy-ai/skills/` 里还是上一版）当参照实现，两边各跑一遍同一条命令逐字节 `diff`——`--symbol` 5 条、`--instr` 6 条、`--variant-candidates` 全部 IDENTICAL。

**前置过滤有守卫用例**：测试里重写一份不过滤的参照实现，97 本手册逐本逐行比。过滤的前提是「凡有这张表的页，原始 HTML 里一定有字面量 `指令符号`」——前提哪天不成立，`overview()` 照样返回一个看起来正常的列表、只是少几百行，**这种错只能靠和参照实现比才能发现**。

### 工程审查（1.75.0）

`review_program.py --all --root <资料库>`（23 个真实工程）：**1.46 秒 → 0.80 秒**（子进程口径，含解释器启动）；同进程口径 1.27–1.36 秒 → 0.61–0.65 秒。输出逐字节没变。

三处改动，**先测再改，不猜热点**：

| 改动 | 做法 | 省了多少 |
| --- | --- | --- |
| 标量/数组记录不扫 UTF-16 串 | 只有 `list` 记录需要 `utf16_strings`（实测 2788 条里 511 条有串，38934 条标量 + 6647 条数组一条都没有） | 0.14 秒（约一成） |
| 内部 SQLite 库读进内存 | `Connection.deserialize()` 替掉「写临时文件 → connect → rmtree」三次系统调用（129 个库合计 0.42 秒） | 0.55 秒 |
| `_parse_param_body` 一次解四个 u32 | `<III` + 单独取元素数 → 一次 `<IIII`；`len(body)` 缓存成局部变量 | 噪声内（<1%），只为代码更短 |

**别把「快」当成「可以省掉验证」**：改完要证明输出没变。没有 git 拿不到改前文件时，**把回退路径当参照实现**——`_SQLITE_MEMORY_OK = False` 走的就是改前的代码，两条路径各跑一遍全量快照比字节（23 个工程序列化后 10,281,324 字节，完全一致）。

回退分支（老 Python 没有 `deserialize`）有单独一条断言守着：**回退分支没人跑就等于没有**，它坏了不会有人发现，直到有人用 3.10。

## 六、边界

- 真纯 CLI：`doctor`、`check_mitsubishi_tools.py`、`scan_projects.py`、`read_project.py`、`gx3_container.py`、`review_program.py`、`gx3-tools`、`gx3-read`、`bridge-tools`、`gxworks2-tools`、`multiplc-tools`、`agent-check`、全部门禁与回归。
- 有文件副作用：`agent-smoke` / `all` 在系统临时目录创建并清理测试工程。
- IDE 自动化：`gxworks3-mcp-bridge` 的实际 ST 读写依赖 Windows 可见桌面与已打开 POU；工具枚举命令不等于具备该能力。
- 不做：写工程、下载、上传、启停、写软元件、连接真机、改 MCP 信任设置。

详细分层见 `references/headless-cli.md`，能力边界见 `references/tool-limitations.md`。
