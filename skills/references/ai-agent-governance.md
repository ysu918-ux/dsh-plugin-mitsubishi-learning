# AI / MCP 工具接入治理（迁移 Smart200 路线，2026-11-27）

本页只回答一件事：把 AI / Agent / MCP 工具接到三菱 `.gx3` / GX Works 工程或 PLC 时，允许做到哪一层、按什么证据报告、哪些仓库不能当独立来源。

**方法来源**：`smart200-learning` 的六关清单、证据状态标签、镜像三级判定与第三方报告模板。这里只迁移治理方法，**不迁移西门子 STL 规则、不调用 TIA/Smart200 工具**。第三方事实沿用 `references/evidence-ledger.md`，没读到一手许可正文或快照 SHA 的一律标"待确认"。

## 关键结论

- **准入不过就停**：六关任何一关不通过，能力不进下一关，也不申请写白名单。
- **只报实测到的层**：报告写到哪一层就停在哪一层；缺证据的字段写"待确认"，不留空。
- **两本账分开记**：本包走到的验证层与第三方工具走到的验证层各记各的，不互相顶替。

## 目录

- [关键结论](#关键结论)
- [一、接入执行六关（任何一关不过就停）](#一接入执行六关任何一关不过就停)
- [二、状态标签与验证层（沿用既有标签，不另起一套）](#二状态标签与验证层沿用既有标签不另起一套)
- [三、确定性检查优先](#三确定性检查优先)
- [四、第三方工具登记与独立性](#四第三方工具登记与独立性)
  - [py-gxw3call 的实测与第三方记录](#py-gxw3call-的实测与第三方记录)
  - [镜像三级判定](#镜像三级判定)
  - [本包现有的证据级别](#本包现有的证据级别)
- [五、明确不迁移](#五明确不迁移)
- [六、第三方能力报告模板（评审时直接填写）](#六第三方能力报告模板评审时直接填写)

## 一、接入执行六关（任何一关不过就停）

| 关 | 判定标准（可核对） | 必须留痕 | 不通过时 | 本包对应 |
|---|---|---|---|---|
| 0 准入 | 记全仓库名、HEAD commit、README/LICENSE 的 blob SHA、许可正文、更新日期；判定独立性；披露利益冲突 | 快照标识 + 许可正文 + 比对结果 | 标"候选/待确认"，不进后续关 | `references/evidence-ledger.md` §四/七/八/九 |
| 1 只读 | 只读接口能连、能枚举、能读；写动词一次也未调用 | 命令与输出摘要、工具名、验证层 | 停在只读，不申请写白名单 | `scripts/mitsubishi_mcp_cli.py` 的 `doctor` / `gx3-tools` / `gx3-read` / `bridge-tools` / `gxworks2-tools` / `multiplc-tools` / `agent-check` |
| 2 原生编译 / 工程有效性 | 不把工具枚举、启发式提示或 ST 语法自检当编译通过；需要 GX Works 原生 Rebuild / 保存 / 回读 | 编译返回码 + 保存回读 + 软件/固件版本 | 写"编译通过但有效性待确认"，不称程序有效 | `references/tool-limitations.md`；`gxworks-agent` 编译通过 ≠ 保存完成 ≠ PLC 运行通过 |
| 3 差异提案 | 有可读 diff、dry-run 与回滚路径，人工批准前不落盘原工程 | diff 文本 + 备份路径 + 批准记录 | 只给提案，不执行 | 本包**没有写类 CLI**，不要虚构 |
| 4 仿真 | GX Simulator3 里跑过并回读；DRVI/PWM、模拟量、HSC 高频、串口/Modbus RTU 按边界排除 | 仿真输入、回读值、GX Works 版本 | 标"仿真通过，真机未验" | `references/communication.md` |
| 5 真机 | 仅用户明确授权、专业人员在场；下载/上传/启停/写值默认关闭，需一次性审批 | 授权条件、作业时间窗、审计记录 | 不做，只报告边界 | `references/task-routing.md` 写操作规则 |

横切约束，每关都适用：工程文件不出本地；许可只认正文，星数不是质量分；每条第三方能力陈述都带状态标签与验证层；安全联锁归 PLC 程序与硬件，AI 输出未经复核不得下载到运行中的控制器。

## 二、状态标签与验证层（沿用既有标签，不另起一套）

标签沿用 `references/task-routing.md` 的四种：**确认事实 / 文档判断 / 假设 / 待确认**。验证层从低到高：

1. 资料可读（README / 手册 / 官方页）
2. 依赖可导入（Python 库、.NET 运行时、venv）
3. 服务可启动（MCP initialize 成功）
4. 工具可枚举（tools/list 返回工具名）
5. 只读工程（程序清单 / LD 文本 / 标签查询 / 交叉引用）
6. 原生编译与保存回读
7. 仿真回读
8. 真机行为

**标签与验证层是两件事**：一个能力可以同时"只读=确认事实（本机实测实读）"和"写=待确认（未安装未运行）"。报告写到哪一层就停在哪一层。当前 `gx3-mcp` 已到第 5 层（样本 LD 实读），未到第 6/7/8 层；`gxworks-agent` 的自检不是第 6 层证明；协议库只能读写软元件，不是第 5 层工程读取。

**本包自己那条通道另算**：`scripts/gxw3_open_probe32.py` 走官方 `GXW3Call.dll`，已到**第 6 层**（原生编译 + 保存回读，1.22.0）；第 7 层（仿真回读）**只到「实现」、一次都没跑过**，第 8 层（真机）没做。**这张阶梯是「本包走到哪」和「第三方工具走到哪」两本账，不要混着读**——上面那句「已到第 5 层」的主语是 `gx3-mcp`，不是本包。

## 三、确定性检查优先

本包选择可复现的本地检查，不靠"让模型看一眼"：

- `scripts/mitsubishi_mcp_cli.py`：JSON 协议、白名单、完整性指纹。
- `scripts/package_check.py`：十一项发布门禁（目录/引用/绝对路径/版本/frontmatter/路由/层级/工具依赖/语法/golden 资产 + **环境事实与文档声明一致**）。
- `evals/run_evals.py` + `evals/triggers.json`：description 触发粗筛。
- `evals/test_mitsubishi_mcp_cli.py`：协议、完整性与门禁回归。
- `tests/run_golden.py`：冻结已记录实读事实的 golden 断言。

确定性四属性：**可复现、可审计、可气隙、源码不出本机**。但门禁只证明包结构和已记录事实没退化，不证明工程有效、编译通过或真机行为。

## 四、第三方工具登记与独立性

当前登记（详见 `references/evidence-ledger.md` §八/§九）：

| 项目 | 许可 | 本包动作 | 证据状态 |
|---|---|---|---|
| `LegnA12/gx3-mcp` | MIT | 已装，只读白名单调用 | 第 5 层；实读程序清单与样本 LD/标签/交叉引用 |
| `coder007rahul/gxworks3-mcp-bridge` | MIT | 已构建，仅枚举 | 第 4 层；ST 读写需可见桌面 |
| `Arienax/gxworks-agent` | AGPL-3.0 | 已装，`--local` | 第 4 层 + 自检；ST 语义未核实 |
| `Links2008/gxworks2-mcp` | MIT | 已装，仅枚举 | 第 4 层；本机无 `.gxw` 样本，无同等级实读 |
| `Wayan123/multi-plc-agent` | Apache-2.0 | 已装，仅枚举 | 第 4 层；多品牌聚合不替代三菱细节核实 |
| `purinzan/gx3-cli-mcp` | source-available / NOASSERTION | 不装 | 不符合"只装开源" |
| `Arienax/dsh-gxworks` | AGPL-3.0 但依赖登录生态 | 不装 | 不符合"不用登录" |
| `Bibin-VR/GXBridge-MCP` | proprietary | 不装 | 源码不公开 |
| `YudaiKitamura/mcpx-mcp-server` | MIT | 暂不装 | 需 Docker + 真机 IP/端口与写配置 |
| `Wadangzz/py-gxw3call` | MIT | 未装未运行 | 方法表已实测、只读打开工程已打通；`measured.json` 属第三方 1.123D 记录，本包未复现（见下） |
| `mlwei1/ai-st-gxworks3` | MIT | 未装未运行 | 文档判断：IEC 61131-10 XML 导入，自述仅 FX5U、仅 ST |
| `Piyoone3939/rungkit` | Apache-2.0 + MIT（双许可） | 未装未运行 | 文档判断：`.ldt` 串联并联树 + 扫描仿真器，不连真机 |
| `shaying526/gxworks3-bridge` | MIT | 未装未运行 | 文档判断：`gx3.exe` 便携 CLI + `gxworks3-edit` skill，自报 `compilation=not_run` |
| `agentthink/gx-trace` | NOASSERTION | 不装 | B 级同源，source-available |

### py-gxw3call 的实测与第三方记录

- **方法表已实测**：本机 32 位宿主建对象成功，6 类共 321 方法（`Get-Member` 口径；类型库业务方法 302，两个口径都对）；`GetOpenIFVersion`=35。
- **只读打开工程已打通**：带 `byte[32] lpbCallID` 的方法在 PowerShell 后期绑定下全部 `DISP_E_BADVARTYPE`，但 32 位 Python + ctypes 早期绑定可传（2026-11-27 实测 `OpenProject`/`GetCulture`/`CloseProject` 全通）。
- **第三方记录**：其 `notes/measured.json` 提供返回码语义，属第三方 1.123D 记录，本包未复现。

### 镜像三级判定

A 内容镜像（确定）= 当前快照全树逐文件 blob SHA、路径、大小一致；B 高度疑似 = 仅 README 或部分文件一致；C 候选 = 只有搜索结果或二手描述。A/B 都按一个来源计，不翻倍；禁止推断谁抄谁、恶意或发布者动机。

### 本包现有的证据级别

本包现有证据级别分开写，不为了整齐统一口径：

- **B 级（已取得部分 blob 证据）**：`agentthink/gx-trace` 与 `purinzan/gx3-cli-mcp` 根目录 8 个文件 blob SHA 完全相同（`.gitattributes` `3e2416a6…`、`.gitignore` `40c2286c…`、`AGENTS.md` `d1a0e831…`、`Dockerfile` `a196299c…`、`LICENSE(.txt)` `d88a8aa1…`、`MANIFEST.in` `1e7157f5…`、`glama.json` `30296472…`、`run_tests.py` `60a95637…`），`README.md` 与 `docs/`、`gx3cli/`、`scripts/`、`skills/`、`tests/` 不同 → 部分文件一致，**只算一个来源**。`gx-trace` 唯一 commit 为 `init`、作者为占位串，授权链标"待确认"。
- **待确认**：其余三菱生态仓库未做全树逐文件比对，不宣称 A 级镜像结论；"没发现重合文件"不等于"已证明独立"。
- 详见 `references/github-directions-2026-11-27.md`。

## 五、明确不迁移

- 不把 IEC 61131-3 ST 规则当三菱 LD 规则；不把 Smart200 STL 规则搬进本包。
- 不调用 TIA / Smart200 工具；不处理西门子、欧姆龙、发那科等其他品牌。
- 不引入商业、Source-available 或需登录的第三方工具。
- 不因为工具列表里有写动词，就说本包能写工程、下载或启停真机。

## 六、第三方能力报告模板（评审时直接填写）

```
工具 / 仓库：
快照：HEAD commit =        ；关键文件 blob SHA =
许可：正文来源 =        ；是否确认开源 =        （没读正文不要写"开源"）
独立性：全树比对级别 = A / B / C / 待确认；是否第二来源 = 否（A/B 均不翻倍）
利益冲突：维护方是否销售同类产品 =
能力矩阵：
  只读 = [状态标签 / 验证层]
  写 / 下载 / 启停 / 写值 = [默认状态 / 授权条件]（未安装未运行写"待确认"）
  原生编译 = [状态标签 / 验证层]；保存回读 = [状态标签 / 验证层]
  仿真 = [状态标签 / 验证层]；真机 = [状态标签 / 验证层]
边界：支持系列与 GX Works 版本 =        ；不适用对象 =
本包动作：登记 / 迁移机制 / 未安装 / 未运行（逐项写清）
未验证项：
```

填不出的字段写"待确认"，不要留空让人误读为已核实。
