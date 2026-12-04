# `.gx3` 工程边界与本机工具

## 目录

- [一、`.gx3` 能不能读（2026-11-26 修正）](#一gx3-能不能读2026-11-26-修正)
  - [容器层：不靠任何第三方工具也能读（1.31.0 → 1.46.0）](#容器层不靠任何第三方工具也能读1310--1460)
- [二、本机软件探测结果（2026-11-26）](#二本机软件探测结果2026-11-26)
- [三、Python 协议库（三个开源库，**可选**，装没装先自检）](#三python-协议库三个开源库可选装没装先自检)
- [四、GitHub 第三方工程 MCP / CLI（开源筛选后）](#四github-第三方工程-mcp--cli开源筛选后)
  - [本机开源安装结果（2026-11-26）](#本机开源安装结果2026-11-26)
- [五、依赖闸](#五依赖闸)
- [六、统一只读 CLI](#六统一只读-cli)
- [七、本地 `.gx3` 实读证据（2026-11-26）](#七本地-gx3-实读证据2026-11-26)
  - [v1.0.8 完整性实测](#v108-完整性实测)

## 一、`.gx3` 能不能读（2026-11-26 修正）

没有官方公开格式，也没有官方 Openness 式 API。早期结论"没有可靠离线解析库"在 GitHub 第二轮检索后被修正：出现了第三方只读/读写工具。

- `purinzan/gx3-cli-mcp`：声称只读解析 `.gx3`，可 `doctor`、索引交叉引用、追线圈、导出梯形图 SVG；源码可见，**source-available 而非开源**，禁止再分发/SaaS/嵌入付费产品。
- `LegnA12/gx3-mcp`：声称直接读写 `.gx3`，含 ST/LD 读写、标签读取、双线圈审查、实时读取与可配置 PLC 写入；**非官方，自述在实验室环境验证**，写 PLC 需显式白名单环境变量。
- `coder007rahul/gxworks3-mcp-bridge`：通过 Windows UI Automation 驱动已打开的 GX Works3，只处理 ST，带 preview→confirm→verify 写安全。

三者都**非三菱官方**。2026-11-26 按"只装开源、不用登录"筛选后，`gx3-mcp`（MIT）与 `gxworks3-mcp-bridge`（MIT）已安装并完成 MCP 启动/工具枚举；`gx3-cli-mcp` 为 source-available，未安装。默认做法仍是：

- 按文件名、目录、截图定位例子。
- 让用户在 GX Works3 里导出清单、截图、复制指令表。
- MCP 初始化/工具枚举成功只证明服务能起，不证明读懂了某个具体工程；没跑出实际程序内容前，不得声称"我读到了 `.gx3` 里的梯形图/参数"。
- 不得凭文件名编造程序内容。

### 容器层：不靠任何第三方工具也能读（1.31.0 → 1.46.0）

上面三条都是「别人写的工具」。还有第四条路，不需要装任何东西：**`.gx3` 文件头是 `PK\x03\x04`，它本身就是 ZIP**。

里面每个程序一个 SQLite 库（`{程序id}_LDDB.db` 梯形图网格 / `_MilDB.db` 指令表），外加 `LabelData.db` 变量表和明文的 `Config.xml`。`scripts/gx3_container.py` 用标准库 `zipfile` + `sqlite3` 就能读，**不需要 GX Works3、不需要 DLL、不需要 32 位宿主**。

容器层逐项能读到什么（版本号是该项落地时的本包版本）：

- **程序清单与 id** —— ZIP 条目名，与 MCP `listar_programas` 的 id 一致。
- **指令表（含 `ORB`/`ANB` 拓扑）** —— `MIL` 表的 `mc` 带 `lt=l/o/a` 与显式栈指令 token。
- **梯形图网格与位置** —— `LadderBlocks` 表的 `fg{}` 网格。
- **变量名** —— `LabelData.db` 的 `LabelTbl`/`RowTbl`/`ColumnDataTbl`。
- **CPU 型号与 UnitId** —— `Config.xml` 明文（`Unit="FX5U" UnitId="528"`）。
- **FB 调用块的引脚绑定** —— `fbcs{fb=fb{...}:ig=[...]:og=[...]}`。
- **软元件注释** —— `{哈希}_DC.db` 的 `DEVICE_DATA`+`COMMENT_DATA`（1.34.0）。
- **梯级边界** —— 按 `LD` 家族重切；容器块是存储分块（5/10/16 条），**不是**逻辑梯级（1.36.0）。
- **模块配置与完整 CPU 型号** —— `UnitConfig.dat` 是 **SQLite 库**（37 张表）：`Object.ObjectName`=`FX5U-32MR/ES`、`PropertyProfile` 给类别/IO 点数/单元版本、`PropertyProfileFXV` 给电源容量（1.37.0）。
- **软元件清单与交付报告** —— `--devices` 分组清单（带注释与角色计数）、`--report` 产 Markdown 体检报告，首段就是 IO 分配表（信号名称取自软元件注释）；跨程序按地址合并、范围终点不算点位（1.38.0）。
- **版本对比与 CSV 交付表** —— `--diff` 比两版聚合量（程序 id 跨版稳定）、`--lines` 做 LCS 指令级对齐（`autojunk` 必须关）、`--csv` 导 IO 分配表/软元件清单/审查发现（UTF-8 BOM + CRLF）（1.39.0–1.41.0）。
- **SFC/STL 步进结构** —— 按 `STL Sn` 到下一条 `STL` 切步，只认步内 `SET Sn` 作转移；查缺转移（`R18`）、缺 `RETSTL`/`RET`（`R19`）、`SET` 目标步不存在（`R20`）（1.43.0）。
- **主控 `MC`/`MCR` 结构** —— 按级号维护嵌套栈：第 `depth` 层的 `MC` 必须是 `N{depth}`、`MCR` 必须等于栈顶，一条判据覆盖跳级/同级重复/交叉闭合；查未配对（`R21`）、级号不对（`R22`）、特殊继电器当主控触点（`R23`）（1.44.0）。
- **参数组名与参数值** —— `--params` 取 `.w3pa` 的组名（UTF-16LE 明文，文件名是随机哈希）；`--params <组名>` 解逐项值——记录头第二个 `u32` 是**节点 ID**，节点名来自 GX Works3 自带的 `ParameterDB.db` 的 `NodeIDTbl`。
  - 三种布局：标量 `[ver][flags][宽度][值]`、数组 `[ver][flags][宽度][元素数]` + N 个 `[状态][0x80000000|序号][值宽度][值]`、列表（组记录，值字段是元素个数不是参数）。
  - **数组元素是变长的（`12 + 值宽度`），同一条数组里每个元素的宽度也能不一样**——1.73.0 之前按固定 16 字节步进，等于假设值恒占 4 字节，结果「有勾选的勾选表」整条判不出来，落进列表分支后值全丢（全库 2346 条），满屏「（全空格）」其实是解析失败的默认脸。
  - 值按 `wItemType` 渲染（`TimeSpan`=8 字节 double、`String`=一个 UTF-16 码元、`ComboBool`=是/否），并与界面默认值比对标出「改过」（行首 `*`）——**比之前要过两道闸**：该参数项在本系列（FX/R/L）下有定义、且全库默认值无歧义，否则不判（1.45.0–1.49.0）；改动清单进报告第五节与 CSV 的「参数改动」表。
- **参数 × 程序交叉核对** —— `R24`：程序用了某个模拟量通道（`SD` 地址）但参数里该通道「转换允许」是禁止——FX5U 内置 AD1=`SD6020`、AD2=`SD6060`、DA1=`SD6180`，参数没开允许时读到的是「无效值」而不是 0。四道闸：型号 `FX5U*`（`SD` 地址型号相关）、能找到 `ParameterDB.db`、参数里有该节点且值非空、`wItemType` 是 `ComboBool`。判中时若另有开着的同类通道没人用，会点出「可能是配反了」（1.50.0）。
- **常量类型判定** —— `K`/`H`/`E` 由平铺流 token 决定（`K_*`/`H_*`/`E_2n`），**`vt=Aea` 只是槽位声明不能当类型用**——实测 `PLSY K7680 K64000 K1` 三个操作数全带 `vt=Aea`，按浮点解会把轴号渲染成 `E1.401298e-45`；无 token 时兜底并**把次正规数按整数重解**（人手写不出 `1e-45`）。全库修掉 61 处（1.53.0）。
- **定位轴 × 参数输出确认** —— `R25`：程序用 `K{n}` 指定轴 n，参数里该轴 `NID_HSIO_OCheck_C{n}PulseOutput*`（16 项 = Y0–Y17）全空 → 脉冲不会从任何端子出。顺带坐实 `NID_HSIO_Pos_*` 的 4 项 = 轴1–轴4、`C1–C4` = 轴1–轴4、脉冲点 `Y(轴−1)`、方向点 `Y(轴+3)`（四工程零例外）（1.53.0）。
  - **1.142.0 补出处**：脉冲点有两处手册原文（`JY997D58701-AA` `23000` 脚注「固定为轴编号-1的输出软元件(Y)」、`27000` 的 LED 逐轴表 `Y0Y1Y2Y3`）；方向点**没有逐轴原文**——同一页对 CPU 模块只写范围 `Y0～Y17`，`Y(轴+3)` 是「模块基址+4」加实测的类推。
- **中断程序 × `EI` 使能** —— `R26`：程序里有中断程序（`FEND` 后以 `IRET` 结尾的分区），但**整个工程**没有 `EI` → 中断永不执行（手册：通电后默认禁止中断）。`EI` 是 CPU 全局状态，写在哪个程序里都算，所以判据是工程级——先扫全部程序再逐程序审查。**故意不拿指针号与参数里的中断输入对账**：`I2` 看着对应 `X2`，但同工程有 `HSCS`/`HSCR`/`DHCMOV`，那个中断更可能是高速计数器中断；1 个样本 + 另一种解释成立 = 不是证据（1.55.0）。
- **中断配置的语义** —— 输入中断在参数里是**三张 16 项勾选表**（`NID_HSIO_ICheck_Interrupt_Rise`/`_Fall`/`_Both`），`0x25CB`=`○` 已勾、`0x20`=空格 未勾，与 `OCheck_*` 同构；元素序是十进制位置、X 编号是八进制（第 8 项 = `X10`）。报告「六、中断配置」并列呈现参数侧与程序侧，**不做配对判断**（1.55.0）。
- **每条发现的置信度与反证** —— 对齐工程评审的 7 个证据要件。
  - `confidence` 三档（确认/推断/无法确认，默认确认）、`counter` 写「什么情况下结论不成立」。判据是**结论会不会被程序之外的东西反转**——`R04`/`R06`/`R07`/`R16`/`R17` 标推断且必须写反证（有测试守着「没反证不许标推断」）。
  - 终端标 `[提示·推断]`，报告加「置信度」列与「反证」行，CSV 9 列。级别映射 P1–P3，**P0 安全评审不做**。
  - 另配「改法」：`FIXES` 按码查表，**每个检查码都必须有一条**、有集合相等的测试守着，所以这里不写具体数字；落到指令级；依赖工艺时给互斥选项不替用户选（1.51.0–1.52.0）。
  - 另配「验证方法」：`VERIFIES` 同码集，说清在哪看什么、且要能**证伪**这条结论，`R06` 的验证就是「从 HMI 写一次，会变说明本条不成立」；每条独立可读、不许写「同上」（1.56.0）。

全库实测：23 工程 29 程序 **702 条指令**、零对齐告警；与官方导出 XML 对账 **28 一致 / 0 不同 / 1 比不了**（剩的那个是纯变量程序，软元件轴上无可比）。按 `LD` 家族切出 **133 个梯级**（平均 5.3 条/梯级），栈深度全部归零。

**这是逆向结果，不是官方支持。** 三菱没有公开 `.gx3` 格式文档；换 GX Works3 大版本要重新核对 `blocktype`、`op`、`lt` 的取值。`_Project.txc`、`*.qpg`、`*.pcode`、`UNIT.PRM` 是加密/私有二进制。

**设备参数（`.w3pa`）现在能读了**（1.46.0–1.48.0）——不是靠破解格式，而是借 GX Works3 自己的定义库 `ParameterDB.db` 把节点 ID 翻译成名字、把 `wItemType` 当类型表；标量项、数组项（如 `HighSpeedIO`，16 个变长元素）、字符表项都能解出值，还能和界面默认值比对标出「这个工程改了哪些参数」。

但**数组元素的语义仍未知**（只知道「第 k 个元素从多少变成多少」，不知道对应哪个输入点），**IP 地址也不在 `.w3pa` 里**（body 全是枚举索引，真实 IP 在 `UnitConfig.dat`）。

## 二、本机软件探测结果（2026-11-26）

- GX Works3：`1.130L` / `1.130.04600`，安装目录 `C:/Program Files (x86)/MELSOFT/`。
- GX Works3 主程序：`GPPW3/GXW3.exe`。
- GX Works2：`1.635M` / `1.635.00001`，目录 `GPPW2/`。
- GX Simulator3：`GPPW3/GXSimulator3/`，含 `FSimRun3.exe`、`RSimRun3.exe`、`LSimRun3.exe`、`MXSimRun3.exe`。
- GX Simulator2：`GPPW2/GX Simulator2/`，含 `FXSimRun2.exe`、`QnSimRun2.exe` 等。
- e-Manual Viewer：`MELSOFT/e-Manual Viewer/`。

**官方 Open Interface（2026-11-27 实测更新）**：`GPPW3/GXW3Call.dll` 在位（1 006 080 字节，SHA-256 `c6176ad9…`），PE 导出只有 5 个 `Dll*` 入口 ⇒ COM 进程内服务器。

**32 位宿主里实测**：6 个 coclass 全部可实例化，共 **321 个 IDispatch 方法**（Project 104 / Communication 164 / View 29 / Product 14 / Session 9 / Transmitter 1），`GetOpenIFVersion` 返回 **35**（GX Works3 `1.130L`）。

**2026-11-27 已打通只读打开工程**：`byte[32] lpbCallID` 在 32 位 Python + ctypes 早期绑定下可传（PowerShell 后期绑定仍 `DISP_E_BADVARTYPE`）。实测逐项：

- `OpenProject`（副本、只读、隐藏启动）成功
- `GetCulture` 返回 `en-US`
- `GetPlcTypeString` 读回 CPU 型号（本机 `FX5U`）
- `GetPOUNames` 读回 POU 名称（含中文名，5 个工程与离线解析程序数全一致）
- `ExportUsedDeviceAndLabel`（显式开关）导出已用软元件清单（软元件名/所属 POU/注释）
- `ExportProjectXml`（显式开关）导出含梯形图指令表的 XML（三菱方言非标准 PLCopen；三个工程的功能指令集合与 golden 记录完全一致，导出后可离线用 `scan_instructions.py --xml-dir` 分析）
- `CloseProject` 正常

**第 6 层（原生编译 + 保存回读）已在 1.22.0 打通**：`BuildProject` 与 `RebuildProject(1)/(2)` 三个工程均 `rc=0`、三计数全 0，`SaveProject` 后回读**逐条比对 25 条指令完全一致**，写权限只给 `%TEMP%` 副本、原件 SHA 前后一致。它属于官方软件自带通道，不是第三方 MCP，也不能当离线纯 CLI。

用 `scripts/open_interface_probe.ps1`（32 位宿主）与 `scripts/check_mitsubishi_tools.py` 复现；调用阶梯见 `references/open-interface.md`，证据见 `references/evidence-ledger.md` §十四/§十五/§十六。

## 三、Python 协议库（三个开源库，**可选**，装没装先自检）

- `pymcprotocol`：FX5U 用 `Type3E()`；示例：
  ```python
  import pymcprotocol
  plc = pymcprotocol.Type3E()
  plc.connect("192.168.1.10", 5000)
  words = plc.batchread_wordunits(headdevice="D100", readsize=10)
  bits = plc.batchread_bitunits(headdevice="M0", readsize=16)
  plc.close()
  ```
- `aslmp`：异步、零依赖，Apache-2.0；带协议一致性模拟器；FX5U-32MT/DS 固件 1.065 硅验证。
- `plc-comm-slmp`：类型严格，3E/4E，明确支持 iQ-F；pip 包名 `plc-comm-slmp`，导入名 `slmp`（MIT）。早期按仓库名搜 PyPI 未找到，属包名误判。

**三个库都是可选依赖，本包不预装，文档也不写「已装」**——装没装只有一个判据，而且**必须用你实际要用的那个解释器去问**：

```bash
python -c "import sys; print(sys.executable)"       # 先确认问的是哪个解释器
python scripts/check_mitsubishi_tools.py --json      # 看 python_libs 三项
pip install pymcprotocol aslmp plc-comm-slmp         # 缺哪个装哪个
```

**为什么强调「哪个解释器」**：2026-11-29 本机实测，同一台机器上两个 Python 给出相反答案——

| 解释器 | `pymcprotocol` / `aslmp` / `slmp` |
|---|---|
| `…\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe`（PATH 第一个） | 三个都能导入（0.3.0 / 0.2.0 / 5.2.0 在它的 site-packages 里） |
| `…\AppData\Local\Programs\Python\Python313\python.exe`（3.13.17） | 三个都 `find_spec` 为 None |

所以「本机已装」和「本机没装」都可能是**对的**——错的是没写是哪个解释器。文档一律不写状态，写状态就是制造这种歧义。

这些库只能读写软元件，**不能读梯形图**。使用前需在 GX Works3 里把以太网端口设为 SLMP 连接，设好 TCP/UDP 与端口。

## 四、GitHub 第三方工程 MCP / CLI（开源筛选后）

| 项目 | 定位 | 关键能力 | 风险 / 边界 |
|---|---|---|---|
| `purinzan/gx3-cli-mcp` | 只读 CLI + MCP | 解析、交叉引用、梯形图导出、死逻辑与 lint（命令与缓存路径见下） | source-available，不可再分发/SaaS；加密容器不解密；输出为建议，需 GX Works3 复核 |
| `LegnA12/gx3-mcp` | `.gx3` 读写 MCP + skill | 列程序、读/改 ST、读 LD、标签/结构、增删梯级、双线圈审查、交叉引用、SLMP/Modbus 只读预览、`simular_ld` 逐周期仿真；写 PLC 需 `GX3_ESCRITURA_PERMITIDA` | 非官方；删除梯级未在 GX Works3 验证；不能写标签/结构；Modbus 地址映射假定 FX5 默认；写程序仍需 GX Works3 验证 |
| `coder007rahul/gxworks3-mcp-bridge` | GX Works3 UI Automation MCP | 读/写 ST、Rebuild All、结构化编译错误；preview→confirm→verify、单次 token + 状态哈希、写后回读校验 | 只处理已打开的 POU；Windows 可见桌面；.NET 10；非官方 API；不得同时两个客户端驱动同一 IDE |
| `Arienax/gxworks-agent` | GX Works2 MCP + workbench + skill | `.gxw` 离线读写、GX Works2 原生编译/保存/重开、GX Simulator2 trace、CPU-scoped RAG、`skills/gxworks-mcp-router` | 明确支持 GX Works2 `1.635.0.1`，未声明 GX Works3；编译通过不等于保存或 PLC 运行通过 |
| `Wayan123/multi-plc-agent` | 多品牌 MCP | 一个 MCP 面向 GX Works2、TIA、CX-Programmer、CODESYS 等 9 种工具 | 多品牌聚合，三菱细节需单独核实 |
| `Links2008/gxworks2-mcp` | GX Works2 原生/离线 MCP | 51 工具，覆盖 `.gxw` 库存、梯形图/SFC 读写、CSV 导入导出、仿真控制、PLC 端口探测 | MIT，无登录；原生能力依赖本机合法 GX Works2/GX Simulator2；服务本身有写工具，需按审批使用 |
| `YudaiKitamura/mcpx-mcp-server` | MC 协议 MCP | 通过 MC 协议实时访问 Mitsubishi PLC | MIT 但需 Docker + 真机 PLC IP/端口与写软元件配置；是设备通信 MCP，不是工程编辑器 |
| `Bibin-VR/GXBridge-MCP` | GX Works3 + PLC MCP | 宣称 46 工具，含下载/启停/在线监控 | proprietary，源码不公开；按"只装开源"排除 |

`gx3-cli-mcp` 的命令：`doctor`、`index-lite`、`xref where-used`、`trace-device`、`rung-text`、`ladder-export-svg`、`dead-logic`、`lint`、`diff`；`.gx3` 解到 `.gx3_cache/<sha256>/` 只读分析。

**注意**：`YudaiKitamura/McpX`、`ping9719/McProtocol`、`masahase0117/PySLMPClient`、`fa-yoshinobu/plc-comm-slmp`（pip 包名，仓库名带 `-python`）等是 MC/SLMP 协议库，不是 MCP server，也不能读梯形图。

### 本机开源安装结果（2026-11-26）

| 工具 | 许可 | 本机状态（**快照，非当前**） | 只读验证 |
|---|---|---|---|
| `LegnA12/gx3-mcp` | MIT | 已安装，写 PLC 白名单 `GX3_ESCRITURA_PERMITIDA` 未配置 | MCP 初始化通过，15 个工具可枚举 |
| `coder007rahul/gxworks3-mcp-bridge` | MIT | 已用 .NET 10 构建 | MCP 初始化通过，7 个工具可枚举 |
| `Arienax/gxworks-agent` | AGPL-3.0 | **2026-11-29 换成官方预编译包** `gxworks-agent-bundle/gxworks-agent-mcp.exe`，仅 `--local` 模式（源码装已删，见下文「ST 前端」） | `--check` 53 工具 / 冒烟 54 工具，`st_frontend` 通过；未接 Web、未登录 |
| `purinzan/gx3-cli-mcp` | source-available（NOASSERTION） | **不安装** | 不符合"只装开源" |
| `Links2008/gxworks2-mcp` | MIT | 已装 0.1.1，独立 venv + `ui,native` extras | MCP 初始化通过，51 个工具可枚举 |
| `Wayan123/multi-plc-agent` | Apache-2.0 | 已装核心 0.5.0，后端配成本机的 `gxworks-agent` bundle | MCP 初始化通过，**55** 个工具可枚举（含 `list_plc_backends`）；后端换回 `gxworks2-mcp` 则是 52 |
| `Arienax/dsh-gxworks` | AGPL-3.0 但依赖 DSH 生态 | **不安装** | 不符合"不用登录" |
| `Bibin-VR/GXBridge-MCP` | proprietary | **不安装** | 源码不公开，不符合"只装开源" |
| `YudaiKitamura/mcpx-mcp-server` | MIT | **暂不安装** | 需 Docker 与真机 PLC 配置，当前无真机 |

> **「本机状态」这一列是某一天的快照，不是现在。** 2026-11-29 复验时 `gxworks-agent`
> 的 launcher（`.venv-mcp/Scripts/python.exe`）已经不在，`agent-check` 直接报
> `缺件：python.exe`——而当时表里写着「已安装源码 + 独立 `.venv-mcp`」。同一台机器，
> 两天，两样事实。（那一行已按当天实际装法改成预编译包，见下文「ST 前端」。）
>
> 所以：**判断某个 MCP 现在能不能用，只认 `mitsubishi_mcp_cli.py <x>-tools` 的输出**
> （`gx3-tools` / `bridge-tools` / `agent-check` / `gxworks2-tools` / `multiplc-tools`），
> 表里这列只当历史证据看。这一条与「三个协议库不写已装」是同一条规矩：
> **环境状态由工具输出，文档只引用结果**。

`gxworks-agent` 的 ST 前端依赖 `tree-sitter-iec61131-3-st`，**上游只发源码、不发 wheel**
（PyPI 上 `--only-binary=:all:` 会直接报 `No matching distribution`）。要它可用有两条路，
**只有第二条在没有 C 编译器的机器上走得通**：

| 装法 | 入口 | ST 前端 | 前置 |
|---|---|---|---|
| 源码装 | `.venv-mcp\Scripts\python.exe scripts\mcp_entry.py` | 需自己编译语法扩展 | **C 编译器**（MSVC Build Tools，或让 setuptools 认的 clang 系） |
| **官方预编译包** | `gxworks-agent-bundle\gxworks-agent-mcp.exe` | **已冻结在包里** | 无（解包即用，371 MB 压缩 / 1.6 GB 展开） |

预编译包地址：`https://github.com/Arienax/gxworks-agent/releases` →
`GXWorks-Agent-MCP-windows-x64.zip`。`--check` 输出与源码装**完全一致**
（`ok:true, mode:local, tool_count:53, local_autosave:true, approval_mode:ask`）。

**踩过的两个坑，都记下来免得重走**：

- **2026-11-27**：MSVC Build Tools 安装失败后改用 PyPI `ziglang` 编译器，当时构建成功、
  `--self-test-st` 语法项 `passed`。但那条路不可复现——`CC=zig cc` 会被 setuptools 忽略，
  它仍去找 `cl.exe`。
- **2026-11-29 重装后**：新建的 `.venv-mcp` 里 ST 前端**没构建**，依赖闸报 `False`，
  `--self-test-st` 是 `unavailable`。**当天改为装官方预编译包，ST 前端恢复可用**，
  源码装目录已删除。

**现在怎么说 ST**：依赖闸 `optional["gxworks-agent-st-frontend"]` = **True**，
`agent-smoke` 的 `st_frontend` 字段给出 `syntax: passed` + 钉住的 commit。
即便如此，三件事仍要分开写：**语法项 `passed` ／ 语义项 `unverified`（FX3U 的 `EXPT`/`=`
表达式缺 source-bound 事实，属上游事实覆盖限制）／ 原生编译未跑**。
`--self-test-st` 返回的 `native_compile` 永远是 `unverified`——它只证明语法树能建起来，
**不证明这段 ST 能在真 CPU 上编译通过**。

**预编译包没有 `mcp_smoke.py`**，所以 `agent-smoke` 在包上只做 `tools/list` 握手 + ST 自检，
返回里 `"smoke": "bundle-handshake"`——**不假装跑过保存回读**。要那一步得回到源码装。

**换装法时要改两处，第二处不在本包里。** `multi-plc-agent` 是聚合器，它按
`~/.workbuddy-ai/mcp-servers/multi-plc-agent/config.local.json` 里的
`backends.gxworks2.command` **再起一个子进程**指向 `gxworks-agent`。源码装一删，这个
backend 起不来，而聚合器**不报错、照常握手、工具数从 55 掉到 1**（只剩元工具
`list_plc_backends`）。四个门禁全绿，只有 `package_check --probe-mcp` 报
`multi-plc 常量写 [55]，实测 1`。改完指向 `gxworks-agent-mcp.exe`（`args` 去掉入口脚本、
`cwd` 改到包目录）后复测 55。**换路径要按 `grep` 找全部引用方——间接引用常在别人的配置文件里。**

**安全边界**：以上工具都未对真机下载、上传、启停或写值；`gx3-mcp` 的 PLC 写入关闭，`gxworks-agent` 用 `--approval-mode ask`。真正改工程前仍要备份，并在 GX Works 中复核编译结果。

## 五、依赖闸

`scripts/check_mitsubishi_tools.py` 只读探测：

- Windows 平台
- GX Works2 / GX Works3 可执行文件
- GX Simulator2 / GX Simulator3
- Python 协议库是否可导入
- 已装开源 MCP（`gx3-mcp`、`gxworks3-mcp-bridge`、`gxworks-agent`、`gxworks2-mcp`、`multi-plc-agent`）是否具备入口
- `gxworks-agent` 的 ST 前端是否可用（当前应为 YES）
- 第三方 `gx3-cli` 命令是否存在（按要求应为"未安装"）
- 本地资料库根目录是否存在

不联网、不安装、不启动软件。缺件时退出码 3，并说明缺什么。

## 六、统一只读 CLI

`scripts/mitsubishi_mcp_cli.py` 提供不依赖客户端挂载的直接 stdio 入口，但不更改 WorkBuddy 的信任设置。工具枚举只做 initialize + tools/list，`gx3-read` 调六个白名单只读工具，自检调用上游检查脚本。`agent-smoke` 会创建临时测试工程，不能把整个 CLI 说成零文件写入。输出 JSON：

```bash
python scripts/mitsubishi_mcp_cli.py doctor
python scripts/mitsubishi_mcp_cli.py gx3-tools
python scripts/mitsubishi_mcp_cli.py gx3-read --file D:/path/to/project.gx3
python scripts/mitsubishi_mcp_cli.py gx3-read --file D:/path/to/project.gx3 --tool leer_ld --program <id>
python scripts/mitsubishi_mcp_cli.py bridge-tools
python scripts/mitsubishi_mcp_cli.py gxworks2-tools
python scripts/mitsubishi_mcp_cli.py multiplc-tools
python scripts/mitsubishi_mcp_cli.py agent-check
python scripts/mitsubishi_mcp_cli.py agent-smoke
python scripts/mitsubishi_mcp_cli.py all
```

2026-11-29 复测（五个 server 全部重装后逐个实跑）：

- `gx3-tools` 15 工具
- `bridge-tools` 7 工具
- `gxworks2-tools` 51 工具
- `multiplc-tools` **52** 工具（后端 = `gxworks2-mcp` 51 + 路由器 `list_plc_backends` 1；把后端换成 `gxworks-agent` 的 54 工具才会到 55——本机没装那个 bundle，所以 52 是本机事实）
- `agent-check` 53 工具
- `agent-smoke` 54 工具且 `workbench_required=false`
- `all` 汇总 `ok=true`

工具枚举和 `gx3-read` 不调用写工具，不启动 GX Works、不连接真机；`agent-smoke` 会在系统临时目录创建并清理测试工程。白名单只约束本 CLI，直接调用第三方服务仍可能暴露写能力。

`gx3-read` 进一步允许实际调用工具，但**只允许白名单**：`listar_programas`、`leer_st`、`leer_ld`、`leer_etiquetas`、`revisar_ld`、`referencia_cruzada`。`editar_st`、`agregar_renglon_ld`、`borrar_renglon_ld`、`escribir_plc` 等写工具不在白名单，CLI 在启动服务前拒绝。

从 v1.0.8 起，先验证文件存在、扩展名和所需程序 id，再计算原工程 SHA-256 / 大小 / mtime_ns；服务调用结束（包括失败）后再次核验。返回 `integrity.unchanged`、`content_equal`、`metadata_equal`，不一致或无法复核时 `ok=false`，不自动回滚。读取访问时间不参与判定。该机制检测变化，不是文件防写沙箱，不能归因变化一定来自服务。

`gx3-read --timeout 60` 为握手与调用的合计时限（秒），只接受有限正数；退出收尾另有短暂等待。stdout 协议与 stderr 日志分离，启动失败、提前 EOF、JSON-RPC error、`isError`、协议格式异常、重复分页游标均返回失败。有效命令运行失败退出 3；参数解析失败退出 2。成功工具枚举支持分页，合并去重。

运行 `python -B evals/test_mitsubishi_mcp_cli.py` 做 **1337 项**协议、完整性与发布自检回归测试（这个文件只是总入口，用例在 `evals/test_*.py` 七个分模块里；想只跑一块就直接跑那个分模块，如 `python -B evals/test_package_check.py`）。

`python -B tests/run_golden.py` 做 17 项已记录实读事实的 golden 断言（单工程 11 项 + 多工程 6 项）。两者使用内联伪服务、mocks 和临时目录，不依赖 GX Works 或 PLC。

治理与能力边界见 `references/ai-agent-governance.md`、`references/tool-limitations.md`、`references/headless-cli.md`。

## 七、本地 `.gx3` 实读证据（2026-11-26）

已从"工具能启动"推进到"确实读到了内容"，全程只读：

- `listar_programas` 对 `D:/PLC/GXwrok/` 的 **23 个 `.gx3` 全部成功**，共 **29 个程序**，全部为 LD，无 ST，零解析错误。
- 「我的程序/练习1.gx3」`leer_ld` 实读到 4 个梯级：
  - R1：`X0` 自保持 / `X4` 并联，串 `[/X1][/X5][/X7][/Y2]` → `Y0`
  - R2：`X2` 自保持 / `X4` 并联，串 `[/X3][/X5][/X7][/Y3]` → `Y1`
  - R3：`X10` 自保持，串 `[/X6]` → `Y2`
  - R4：`X11` 自保持，串 `[/X6]` → `Y3`
- `revisar_ld` 对该工程返回「Sin problemas en 4 renglones y 0 lineas ST」。
- `leer_etiquetas` 返回「El proyecto no tiene etiquetas de usuario」，该工程无用户标签；`referencia_cruzada(..., filtro="Y0")` 显示 Y0 在 R1 同时作为线圈和常开触点出现。
- 对 29 个程序批量 `revisar_ld`：**21 个无提示、8 个有启发式提示**（双线圈、SET 无 RST、输出只读未写）。例如「我的程序/顺序喷泉比较.gx3」Y1 双线圈，「ModbusRtu/通信.gx3」与「我的程序/高速计数器.gx3」Y0 只读未写。这些是工具提示，**不等于程序缺陷**，SFC 的 S0/S1 SET 无 RST 等可能是正常结构，须在 GX Works3 中复核。
- 本地资料库无 `.gxw`/`.gx2` 工程，只有 2 个 `.usl`；因此 GX Works2 侧工具没有可做同等级实读的本机样本，保持"未验证"口径。

结论：`gx3-mcp` 已实证可读程序清单、样本 LD 文本、样本标签查询结果与 Y0 交叉引用；“该工程无用户标签”不证明带标签工程的完整解析。未实证完整参数、标签覆盖、原生编译或真机行为。

**注意这句的主语是 `gx3-mcp`**：原生编译本包另有通道（官方 Open Interface，1.22.0 到第 6 层，见 `open-interface.md`），参数读取本包也能做（`gx3_container.py` + `param_db.py`）——那是**本包**的能力，不是这个第三方工具的。

### v1.0.8 完整性实测

同一「我的程序/练习1.gx3」`gx3-read --tool leer_ld --program 8a43c97c82d9e68d` 返回 4 个梯级和 `[END]`；读取前后 SHA-256 均为 `0ec10479c61ca1fa8fc91602f73ea1d3c0c3206d1011a7caab5d736ae33a873f`，大小均为 493039 字节，mtime_ns 不变，`integrity.unchanged=true`。这证明该次前后检查一致，不是原生编译验证。
