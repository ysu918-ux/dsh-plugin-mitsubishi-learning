# GitHub 优化方向核实（2026-11-27，三菱生态）

本轮只做**一手核实 + 方向提炼**：读 README 正文、LICENSE 正文、commit 元数据、仓库根目录 blob SHA 与仓库元数据。**未安装、未运行任何第三方工具，未启动 GX Works，未连接真机**；搜索结果摘要与清单转述不当上游原文。

## 关键结论

- **官方通道确实存在**：`GXW3Call.dll` 在本机在位、6 类可建对象，本包已用它打通第 6 层，推翻「只能人工点 GX Works3」的旧判断。
- **7 条可迁移方向里 6 条已落地**：第 7 条（用 `rungkit` 做逻辑级自检）暂不采纳，缺 `.gx3 → .ldt` 稳定导出路径。
- **镜像判定第一次有了可核对证据**：`gx-trace` / `gx3-cli-mcp` 属 B 级（8 个根文件同 blob），只算一个来源；其余仓库仍「待确认」。

## 一、快照标识与独立性判定

| 仓库 | 语言 / 星数 | 一手文件 blob SHA | 许可正文 | 最新 commit | 独立性 |
|---|---|---|---|---|---|
| `Wadangzz/py-gxw3call` | Python / 0 | README `51ecb267…`；LICENSE `3d644d19…` | MIT | `132b7890…`（2026-11-17） | 单一作者，创建与推送同日；与已登记仓库无 blob 重合，非镜像 |
| `shaying526/gxworks3-bridge` | PowerShell / 0 | README `8fe1de3b…`；LICENSE `9019b847…`；`cli/` `9c770707…` | MIT | `fbee134a…`（2026-11-11） | 单一作者；与已装 `coder007rahul/gxworks3-mcp-bridge` **名称相近但仓库不同、blob 无重合**，按两个仓库分别登记 |
| `Piyoone3939/rungkit` | Go / 1 | `LICENSE-MIT` `5bd6ee2f…`；`LICENSE`（Apache-2.0 正文） | 双许可：`LICENSE` = Apache-2.0（GitHub 识别为主许可）+ `LICENSE-MIT` = MIT | `146426df…`（2026-11-26，v0.4.1） | 单一作者；三菱只是其 profile 之一，非三菱专用项目 |
| `mlwei1/ai-st-gxworks3` | TypeScript / 0 | README `71684e9b…`；LICENSE `b4dc8156…` | MIT | `d140a0dc…`（2026-11-15） | 单一作者，自述仅 FX5U 验证 |
| `agentthink/gx-trace` | Python / 4 | `LICENSE.txt` `d88a8aa1…`；README `dec36fd9…` | NOASSERTION（与 `purinzan/gx3-cli-mcp` 的 LICENSE **同一 blob**） | `8bacc522…`（2026-09-06，唯一 commit 为 `init`，作者 `Your Name <you@example.com>`） | **B 高度疑似衍生**，按一个来源计（证据见下） |

### 镜像 B 级判定的实际证据

`agentthink/gx-trace` 与已登记的 `purinzan/gx3-cli-mcp` 根目录逐文件比对（Git blob SHA 相同即内容字节级相同）：

| 路径 | 两仓库 blob | 判定 |
|---|---|---|
| `.gitattributes` | `3e2416a6…` | 相同 |
| `.gitignore` | `40c2286c…` | 相同 |
| `AGENTS.md` | `d1a0e831…` | 相同 |
| `Dockerfile` | `a196299c…` | 相同 |
| `LICENSE` / `LICENSE.txt` | `d88a8aa1…` | 相同 |
| `MANIFEST.in` | `1e7157f5…` | 相同 |
| `glama.json` | `30296472…` | 相同 |
| `run_tests.py` | `60a95637…` | 相同 |
| `README.md` | `dec36fd9…` vs `c0e6e1c9…` | 不同 |
| `docs/`、`gx3cli/`、`scripts/`、`skills/`、`tests/` | 目录 SHA 全不同 | 不同 |

8 个根文件（含 LICENSE、AGENTS.md、run_tests.py）完全相同、核心目录不同 → 按 `ai-agent-governance.md` 的三级判定属 **B 高度疑似**（部分文件一致），不是 A 内容镜像（全树一致）。因此：**两个仓库只算一个来源**，star 数 4 与 10 不能相加；不推断谁抄谁，也不评价发布者动机。`init` + 占位作者意味着授权链无法核实，许可标"待确认"。

其余四个候选未做全树比对，独立性按"无重合文件"记，**不等于已证明独立**。

## 二、核心发现

1. **GX Works3 存在官方 Open Interface（`GXW3Call.dll`），可被脚本调用**。`py-gxw3call` 自述"Drive Mitsubishi Electric GX Works3 from Python through its Open Interface (`GXW3Call.dll`)… Every one of its 302 methods can be called here"，`lUserInterfaceMode` 设 2 可让 GX 在隐藏窗口运行，覆盖创建工程、导入 XML、rebuild、仿真、读写软元件。**这条改变了我们对第 6 层（原生编译 / 保存回读）路径的判断**：过去写"只能人工点 GX Works3"，现在应写"存在官方 API 候选，未验证"。同一 README 也明确 "A return code of 0 does not prove success" —— 与我们"返回码不等于结果"的口径一致，可直接引用。
   - **同日追加的本机实测**：该 DLL 在本机真实存在且已注册——`C:\Program Files (x86)\MELSOFT\GPPW3\GXW3Call.dll`（1 006 080 字节，SHA-256 `c6176ad9…`），PE 导出只有 5 个标准 `Dll*` 入口 + `.orpc` 段 ⇒ COM 进程内服务器。**在 32 位宿主里真正建了对象**：6 个 coclass 全部可实例化，共 **321 个 IDispatch 方法**（`Get-Member` 口径，含属性访问器；类型库业务方法口径为 302。Project 104 / Communication 164 / View 29 / Product 14 / Session 9 / Transmitter 1），`GetOpenIFVersion` 返回 **35**（本机 GX Works3 `1.130L`；第三方记录 1.123D 为 33）。**但一个工程都没打开过**：实质方法都要 `byte[32] lpbCallID`，后期绑定一律 `DISP_E_BADVARTYPE`。验证层仍是第 2 层。详见 `evidence-ledger.md` §十四/§十五/§十六 与 `open-interface.md`。
   - **同日后续更新**：该结论已在 `evidence-ledger.md` §十七 被推翻——`byte[32] lpbCallID` 用 32 位 Python + ctypes 早期绑定打通，只读 `OpenProject` 成功，验证层升到第 5 层。本节保留为当时的检索记录。
2. **GX Works3 支持 IEC 61131-10 XML 导入**。`ai-st-gxworks3` 以这条官方缝隙做"生成 ST → 导入工程"，但自述仅 FX5U 系统验证、仅 ST、不生成图形程序、不写 `.gx3`、不下载 PLC；其 297/297 测试是它自己的测试集，不是三菱官方验证。对我们的意义：这是**第 6 层的官方入口之一，但不是第 6 层的证明**。
3. **`.ldt` 可建成串联并联树并在扫描仿真器上跑**。`rungkit` 用 series-parallel tree 表示梯形图，带 `melsec-iqr` / `melsec-fx5` profile、PLCopen XML 导出与 MCP 编辑入口，但明确 "rungkit **does not talk to real PLCs**"。对我们的意义：可作第 7 层的**逻辑级旁证**，不能替代 GX Simulator3 的工程级仿真，也不证明 `.gx3` 语义。
4. **"便携 CLI + agent skill"已是生态常见形态**。`gxworks3-bridge` 提供 `gx3.exe` 便携 CLI 与 `gxworks3-edit` skill，分"文件直改模式 / 编辑器模式"，并明确设备下载、启停、强制 I/O 和仿真在工具范围之外；其输出字段 `compilation=not_run` 表示 CLI 本次未做转换 —— 这是"工具自报未做的事"的措辞范例，比"零写入""无副作用"这类绝对表述更可信。
5. **镜像判定第一次拿到可核对证据**。本轮不再笼统写"三菱生态镜像待确认"：`gx-trace` / `gx3-cli-mcp` 这一对已有 8 个相同 blob，可下 B 级结论；其余仓库仍标"待确认"。证据级别不同就分开写，不为了整齐而统一口径。

## 三、可迁移方向（按优先级）

| # | 方向 | 价值 | 成本 | 本版动作 |
|---:|---|---|---|---|
| 1 | 登记官方 Open Interface 通道，并把"返回码 0 不等于成功"写成硬约束 | 高 | 低 | **已实现**：`ai-agent-governance.md` §四新增登记行；`tool-limitations.md` 新增 Open Interface 段；状态"文档判断 / 未安装未运行" |
| 2 | 把 IEC 61131-10 XML 导入写成第 6 层的**官方入口**而非证明 | 高 | 低 | **已实现**：`headless-cli.md` 能力矩阵新增一行；`pitfalls.md` 新增一条"XML 导入 ≠ 原生编译通过" |
| 3 | `.ldt` 逻辑级仿真 / PLCopen XML 作为第 7 层旁证，不进主链 | 中 | 低 | **已实现**：`tool-limitations.md` 新增 `rungkit` 行，注明"不连真机、不读 `.gx3`" |
| 4 | 借"工具自报未做转换"的措辞纪律（`compilation=not_run`） | 中 | 低 | **已实现**：`headless-cli.md` 用词纪律补一条：写"工具声明没做 X"，不写"保证没有 X" |
| 5 | 镜像 B 级判定实例写进治理页，替代笼统"待确认" | 中高 | 低 | **已实现**：`ai-agent-governance.md` §四镜像段 + 本页 §一 |
| 6 | 用 `GXW3Call.dll` 写"创建工程 → 导入 XML → rebuild → 回读"的可复现脚本，把第 6 层从"人工"变"可脚本" | 高 | 高 | **已实现（1.22.0，2026-11-27 当日）**：走的是**自写 ctypes 早期绑定**这条，没装 `py-gxw3call`。`--build`/`--rebuild N`/`--save-copy` 在 `%TEMP%` 副本上 `rc=0`、三计数全 0，另存件回读 25 条指令一致。**本行原来写的「阻塞已定位……下一步二选一」已过期**，保留这句话只会让人去装一个不需要的包。见 `open-interface.md` 一·第 6 层 |
| 7 | 用 `rungkit` 对生成后的 LD/ST 做逻辑级自检 | 中 | 高 | 暂不采纳：缺 `.gx3 → .ldt` 稳定导出路径，语义不可对齐 |

## 四、明确不采纳

- **不安装 `agentthink/gx-trace` 与 `purinzan/gx3-cli-mcp`**：两者同一 NOASSERTION 许可文件，source-available，不满足"只装开源"；且按 B 级判定只算一个来源。
- **不把 `py-gxw3call` 自述的 302 个方法（第三方 README 口径，本包未复现）当 302 项已验证能力**：README 只证明方法可被调用，不证明语义正确；未逐条核实，也未在本机运行。
- **不把 `ai-st-gxworks3` 的 297/297 测试当三菱官方验证**：那是它自己的测试集，覆盖仅 FX5U、仅 ST。
- **不把 `rungkit` 的 `melsec-fx5` profile 当 FX5U 工程语义**：`.ldt` ≠ `.gx3`，扫描仿真器 ≠ GX Simulator3。
- **不因仓库名相近就合并登记** `shaying526/gxworks3-bridge` 与 `coder007rahul/gxworks3-mcp-bridge`：blob 无重合，按两个仓库分别记录；但都不给"多来源交叉印证"加权。
- **不引入需联网的浏览器版或需登录的托管服务**；星数不作为采纳依据。

## 五、证据纪律

本页所有事实来自上表 blob SHA 对应文件与 GitHub 仓库元数据（2026-11-27 读取）。

- **星数口径**：星数为该日快照（依次 0 / 0 / 1 / 0 / 4），**是流行度提示，不是质量分**，未参与任何采纳判断。
- **候选状态**：三个候选（`ai-st-gxworks3`、`rungkit`、`gxworks3-bridge`）的状态仍为"文档判断 / 未安装未运行"。
- **通道与调用**：`py-gxw3call` 的**通道**已在本机确认为事实（DLL 在位 + 6 coclass 已注册，见 `evidence-ledger.md` §十四），但其方法一次未调用；`gx-trace` 为"B 高度疑似 + 授权链待确认"。
- **本轮未做**：未连接 PLC、未下载软件、未安装第三方工具、未启动 GX Works、未修改 MCP 配置或客户端信任状态。
