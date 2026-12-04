# 工具提示与自检边界（实测基线 2026-11-27）

本页回答："`revisar_ld` 没报警 / ST 自检语法通过 / 工具枚举成功，是不是说明程序没问题？"**答案是否定的**。这些结果只说明"某个工具在某个范围内看到了什么"，不是官方编译、不是语义证明、不是真机行为。

方法来源：`smart200-learning` 的 rule-limitations 写法（每条写清抓什么 / 不抓什么），只迁移写法，不迁移西门子规则条目。

## 一、全局限制（先读）

- **无流分析**：启发式检查不知道软元件运行时值，不判断分支可达性，不判断扫描周期时序，也不判断 SFC 跳转意图。
- **非官方语义**：`.gx3` 没有官方公开格式；第三方解析结果只证明实际返回内容，不替代 GX Works3 的语义、参数与编译。
- **范围有限**：一次只读调用只看指定程序、指定过滤条件；参数、标签覆盖、注释、模块配置、固件差异不在默认读取范围。
- **提示不等于缺陷**：`revisar_ld` 的提示需要人工在 GX Works3 复核；SFC 的 SET 无 RST 等可能是正常结构。
- **验证层要分开说**：工具枚举 / 实读 / 原生编译 / 仿真回读 / 真机行为是五件不同的事，不能合并成"验证通过"。
- **返回码不等于结果**：即使是官方 Open Interface，返回码 0 也只表示调用返回，不证明操作生效；rebuild 之后仍要保存回读，仿真与真机再分层验证。

## 二、逐项能力边界

| 工具 / 检查 | 抓什么 | 不抓什么 |
|---|---|---|
| `gx3-mcp listar_programas` | 程序清单、程序数、LD/ST 类型；本机 23 工程共 29 程序实读成功 | 参数完整性、标签、注释、编译状态、真机行为 |
| `leer_ld` | 指定程序的梯形图文本；「练习1.gx3」实读 4 个梯级 + END | 梯形图语义、互锁是否正确、SFC/ST 混合程序、未指定程序的漏读；不展开 FB/函数体；含 `FUNCALL` 块的程序整段不渲染。四处实测经过见下方「`leer_ld` 的实测细节」 |
| `leer_st` | 指定程序的 ST 文本（样本库无 ST 程序） | ST 语义、原生编译、跨 POU 引用 |
| `leer_etiquetas` | 用户标签查询结果；「练习1.gx3」返回"无用户标签" | "无标签"不证明带标签工程能完整解析；不覆盖系统标签与模块标签 |
| `referencia_cruzada` | 指定软元件过滤条件下的交叉引用；Y0 在 R1 同时作线圈与常开触点 | 未给定过滤条件时的全量覆盖；运行时值；跨程序动态引用 |
| `revisar_ld` | 双线圈、SET 无 RST、输出只读未写等启发式提示；29 程序中 21 无提示、8 有提示 | 不判断程序是否正确；不覆盖 SFC 正常 SET/RST 结构；不替代 GX Works3 编译 |
| `gx3-read`（本包 CLI） | 六个白名单工具的只读结果；读取前后 SHA-256/大小/mtime_ns 指纹；`integrity.unchanged` | 不是防写沙箱；不约束直接调用第三方 MCP；不保证工具没有别的副作用 |
| `gxworks-agent --self-test-st` | `tree-sitter` 语法前端可用性；本机（官方预编译包）`syntax: passed`，前端 `tree-sitter-iec61131-3-st@00e24f5…` | 语义项 `unverified`（FX3U `EXPT`/`=` 缺 source-bound 事实）；`native_compile: unverified`（本机无任何 C 编译器）；开关**不在 `--help` 里**、返回体**无布尔 `ok`**，只能看 `syntax` 字段 |
| `gxworks3-mcp-bridge` | 已打开 POU 的 ST 读写、preview→confirm→verify、单次 token + 状态哈希 | 只处理 ST，不处理 LD；依赖 Windows 可见桌面；不得两个客户端同时驱动同一 IDE |
| `gxworks2-mcp` / `multi-plc-agent` | 本机 MCP 初始化与工具枚举（51 / 55 工具；后端是 `gxworks2-mcp` 时 52） | 本机无 `.gxw`/`.gx2` 样本，未做同等级实读；多品牌聚合不替代三菱细节核实 |
| `pymcprotocol` / `aslmp` / `plc-comm-slmp` | 软元件读写；FX5U 3E 帧、协议一致性模拟 | 不能读梯形图；SLMP 默认无认证/加密/完整性保护，但可配远程口令/IP 过滤器；不等于工程编辑器 |
| `GX Simulator3` | 定时器/计数器、D/W/R、算术比较、CJ/CALL/FOR/NEXT、SFC/STL、RTC 的逻辑仿真 | 不执行 DRVI/PWM 脉冲定位；`Un\G` 不随输入变化；HSC 约 10 kHz；串口/Modbus RTU/特殊模块参数无效；**不实现 SLMP/MC 服务器（2026-11-29 实测：FX 仿真器只监听 `127.0.0.1:5562`，5007/5006/5000 全不通；5562 上 SLMP 3E 二进制 / 3E ASCII / 4E 二进制读 `D0` 全部 `TimeoutError`——不是错误码，是根本不回）**；**端口按系列分**：L/MX/R 仿真器默认 5007，**FX 仿真器默认 5562**，`FSimRun3.exe` 里搜不到 5007 |
| `package_check.py` / `run_evals.py` / golden | 包结构、引用、版本、路由、工具依赖、语法、golden 事实、触发粗筛 | 不证明工程有效、编译通过、仿真通过或真机可用 |
| `GXW3Call.dll`（官方 Open Interface） | 方法表已实测：32 位宿主 6 个 coclass 可实例化、**321 个 IDispatch 方法**、`GetOpenIFVersion`=**35**；第 5 层只读打开工程、第 6 层原生编译与保存回读已打通 | 第 7 层仿真读值（`--sim-method run` 一次都没跑过）、第 8 层真机、标签与结构体类输出；接口层面有写能力。分层细节见下方「`GXW3Call.dll` 的实测细节」 |
| IEC 61131-10 XML 导入（经 `ai-st-gxworks3`） | GX Works3 支持导入 IEC 61131-10 XML；可作为"生成 ST → 官方导入"的入口 | 仅 FX5U 系统验证、仅 ST、不生成图形程序、不写 `.gx3`、不下载 PLC；导入成功不等于原生编译通过，更不等于程序正确 |
| `rungkit`（`.ldt` 串联并联树 + 扫描仿真器） | 逻辑级结构与逐扫描周期行为；`melsec-iqr` / `melsec-fx5` profile；PLCopen XML 导出 | 明确 "does not talk to real PLCs"；不读 `.gx3`；`.ldt` ≠ `.gx3` 工程语义；不能替代 GX Simulator3 的工程级仿真 |

### `leer_ld` 的实测细节

- **一处真能力差（1.24.0 全库交叉验证实测）**：不展开 FB/函数体——只给 `[FB 名字]`，XML 才展开成 `FBCALL`/`FUNCALL` + 体内指令（`EMOV`/`DEADD`）。这类指令因此**只有 XML 一个来源**。
- **两处曾被误判为"看不见"，1.26.0 更正**：① 比较指令（`[>= D1 K2]`、`[E<= X E3]`）**在 ASCII 里一直有**，是 `RE_INSTR` 只认字母开头漏掉了，已修；② 脉冲触点（`[↑X3]`）同理，箭头一直在方括号里，已加 `edge_contacts()`。这两类**现在能交叉验证**，前缀（`AND`/`LD`/`OR`）按运算符归一。
- **两处渲染丢字**：③ 指针/中断标号 `P0`/`I2` 被渲染成 POU 标题注释——没设标题时是 `// P0`（能还原），设了标题就只剩 `// [Title]工位一`，标号彻底不在文本里；④ 没有 POU 名，只有不透明哈希 id。
- **④ 已在 1.27.0 绕过**：id 没有名字，但程序**内容**有——先按指令序列、再按接口变量名做内容对齐，多 POU 工程已能逐 POU 比对（实测 10 个 POU 定名）。
- **还有一类整段未渲染**：含 `FUNCALL` 块的程序只给一行 `(bloque 'funcs' sin decodificar)`，一条指令都不给——这跟「程序是空的」必须分开看，`三菱子程序调用-FUN` 的 `ProgPou` 在 XML 里有 18 条指令。

### `GXW3Call.dll` 的实测细节

- **方法表**：32 位宿主里 6 个 coclass 全部可实例化，共 **321 个 IDispatch 方法**（Project 104 / Communication 164 / View 29 / Product 14 / Session 9 / Transmitter 1，GX Works3 `1.130L`）；`GetOpenIFVersion` 实测返回 **35**（第三方记录 1.123D 为 33）。
- **第 5 层（只读打开工程并读回内容，2026-11-27）**：`byte[32] lpbCallID` 在 32 位 Python + ctypes 早期绑定下可传，`OpenProject`（副本、只读、隐藏）→ `GetCulture` → `GetPlcTypeString`（CPU 型号）→ `GetPOUNames`（POU 名称）→ `ExportUsedDeviceAndLabel`（已用软元件清单）→ `ExportProjectXml`（含梯形图指令表的 XML，三菱方言非标准 PLCopen）→ `CloseProject` 全通，后两个需显式开关。
- **第 6 层已打通（1.22.0）**：`BuildProject`/`RebuildProject`/`SaveProject` 在 `%TEMP%` 副本上 `rc=0`、三计数全 0，保存后回读逐条比对 25 条指令一致。
- **接口层面有写能力**：`DeviceWriteOpen/Run/Close`(88/89/90)、`Download`(142)、`SetConnectionList`(68) 都真实存在——"不写值到真机"是代码选择，不是接口限制。
- **仍未验证**：第 7 层仿真读值（`StartSimulator` 能起，但要可写打开且耗时 144.9 秒；`ReadDeviceRandom` 只支持字设备、位设备返回 `0x10000032`——**位设备另有通道** `DeviceReadOpen/Run/Close`(85/86/87)，`--sim-method run` 已实现但**一次都没跑过**）、第 8 层真机；标签与结构体类输出。
- **两个口径都对**：PowerShell 后期绑定仍一律 `DISP_E_BADVARTYPE`；第三方 README 称 302 方法、本机 `Get-Member` 口径 321（含属性访问器）；PE 导出只有 5 个 `Dll*`，必须按 CLSID 建实例（无 ProgID）；DLL 是 32 位，64 位宿主 `WinError 193`；"返回码 0 不证明成功"。

## 三、确定性属性

1. **可复现**：相同输入、相同版本，输出逐字节一致；由 `evals/test_mitsubishi_mcp_cli.py` 与 `tests/run_golden.py` 断言。
2. **可审计**：CLI 返回 JSON，`gx3-read` 带 `integrity` 段，工具名与参数在白名单里。
3. **可气隙**：本地 Python 标准库与已装 venv，不调用模型端点；`doctor` 不联网。
4. **源码不出本机**：`.gx3` 与工程文本只在本地读取与输出。

## 四、待验证候选（尚未成为结论）

- **带标签的 `.gx3` 完整解析**：目前只有"样本无用户标签"实证，不能推广到所有工程。
- **参数与模块配置：能读，但读到的不是「设置」**。`gx3_container.py` 能列出参数组
  （每个 `.w3pa` 一个组）、解出每条记录的**节点 ID + 原始值**，再用 GX Works3 自带的
  `ParameterDB.db` 把 ID 翻成 `NID_ADChange_01` 这种名字；`UnitConfig.dat` 也能读出
  CPU 完整型号与 IO 点数。**没接的是语义**：`ParamItemConvInfoTbl` 里的换算系数、
  每项的取值范围与「这个值等于哪种设置」都还没做。所以可以说「这一项的值是 5」，
  **不能说「模拟量通道 1 设成了 0–10V」**——后者仍要 GX Works3 参数页截图。
- **ST 语义核实**：前端语法通过不代表语义通过；严格断言仍退出 1。
- **原生编译：已到第 6 层，但样本单一**。`BuildProject` / `RebuildProject` 在本机**三个
  已转换工程**上 `rc=0`、三计数全 0、另存回读 25 条指令一致。**没验的是另外两种工程**：
  从未编译过的（要 `CreateNewProject` 并猜 `dwPlcSeries`/`dwPlcType`）、以及**带真错误
  的**（本机没有坏工程可用，不知道它会怎么报）。所以「编译能过」这句话只对本机样本成立。
- **真机行为**：本包不下载、不上传、不启停、不写值；所有现场结论必须由用户实测。

遇到上述问题，按 `references/task-routing.md` 打"待确认"标签并要求 GX Works3 导出、截图或用户实测，不要补一段猜测。
