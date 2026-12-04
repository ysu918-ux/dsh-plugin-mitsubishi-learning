# 官方 Open Interface 调用前置与实测边界（实测基线 2026-11-27）

一句话结论：**通道存在、对象可建、方法表已实测、只读打开工程已打通** —— `byte[32] lpbCallID` 用 32 位 Python + ctypes 早期绑定（直接调 vtable）于 2026-11-27 实测成立；后期绑定确实无解。已能在只读前提下读回 CPU 型号、POU 名称、已用软元件清单，并把**完整梯形图指令表**导出成 PLCopen XML。**第 6 层（原生编译 + 保存回读）1.22.0 已打通**；第 7 层（仿真回读）只跑到一半、第 8 层（真机）未触及——两层都明确标注，别把「能启动仿真器」当成「能读回值」。

证据来源分三层，本页严格区分：**本机实测**（本包自己跑的）/ **第三方 dump**（`py-gxw3call` 仓库里的类型库导出）/ **第三方实测**（同仓库 `notes/measured.json` 的作者记录）。三者不混算。

---

## 目录

- [一、本机实测（2026-11-27，32 位宿主）](#一本机实测2026-11-2732-位宿主)
- [二、TypeLib 签名（第三方 dump，非本机解析）](#二typelib-签名第三方-dump非本机解析)
- [三、Project 类 104 个方法里，真正对应六关的那些](#三project-类-104-个方法里真正对应六关的那些)
- [四、第三方实测的行为语义（二手，标注来源）](#四第三方实测的行为语义二手标注来源)
- [四·五、第三方封装的架构与已暴露的厂商缺陷（审计，未安装未运行）](#四五第三方封装的架构与已暴露的厂商缺陷审计未安装未运行)
- [五、四条可行路径（成本与风险对比）](#五四条可行路径成本与风险对比)
- [六、安全调用阶梯（用户授权后按此顺序，任一步异常即停）](#六安全调用阶梯用户授权后按此顺序任一步异常即停)
- [七、复现命令](#七复现命令)
- [八、报告模板（填不出写"待确认"）](#八报告模板填不出写待确认)

## 一、本机实测（2026-11-27，32 位宿主）

| 项 | 值 |
|---|---|
| DLL | `C:\Program Files (x86)\MELSOFT\GPPW3\GXW3Call.dll` |
| 大小 / SHA-256 | 1 006 080 字节 / `c6176ad943ff6964cd33495371e21db4570706b6c5f57109a308b100080b8aae` |
| 架构 | **PE32 / x86**，节含 `.orpc`（COM 进程内服务器） |
| 导出 | 仅 5 个 `Dll*` 标准入口，**无业务导出** |
| GX Works3 | `1.130.04600`（1.130L） |
| 32 位宿主 | `%SystemRoot%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`（系统自带，**无需另装 32 位 Python**） |

### 方法表实测（6 类全部实例化成功，无弹窗、无 GX 进程残留）

| 类 | CLSID | IDispatch 方法数 |
|---|---|---:|
| `GXW3CallProject` | `{B8FB0F14-3102-4C45-BC50-DDD931402475}` | **104** |
| `GXW3CallCommunication` | `{59F35404-36D9-4291-92DE-1E8F5F540F13}` | **164** |
| `GXW3CallView` | `{9B637ECA-AD0C-44A8-A8DC-8D84AA631894}` | 29 |
| `GXW3CallProduct` | `{8DA501E2-A5C2-48F5-9E18-B396FE88C5DC}` | 14 |
| `GXW3CallSession` | `{6896A2FF-5F4E-4540-A167-00E220C5A521}` | 9 |
| `GXW3CallTransmitter` | `{538F4CA5-CC9D-4E21-AA5E-AE293CDEAF9A}` | 1 |
| **合计（`Get-Member` 口径）** | | **321** |
| **合计（类型库口径，不含 IDispatch 7 槽）** | | **302** |

> **302 与 321 都对，只是口径不同（已核实）。**
> - **类型库口径 302**：六个业务接口去掉 `IUnknown`/`IDispatch` 那 7 个槽之后，共 302 个 `FUNC` —— 这就是第三方 README 那个数字的来源，有依据。
> - **`Get-Member` 口径 321**：32 位宿主在 6 个 coclass 实例上看到 321 个方法，多出的 19 个集中在 Project（+15）、View（+3）、Communication（+1），属属性访问器一类。
>
> 分接口对照与全部方法签名（含 vtable 索引）见 `references/open-interface-catalog.md`。引用时**必须说明口径**：说 302 要说"类型库"，说 321 要带"GX Works3 1.130L + 32 位宿主 `Get-Member`"。两个数字不能混用，也不能互相否证。

### 唯一成功调用的业务方法

```c
GetOpenIFVersion([out] long* lplVersion)     // 无 callid 参数
```

- 本机 GX Works3 `1.130L` → 返回 **35**。
- 第三方 `notes/measured.json` 记录：GX Works3 `1.123D` → 返回 **33**。
- ⇒ 该值随 GX Works3 版本增长，可作**版本对照探针**：35 对应 1.130L，33 对应 1.123D。

### 失败的部分（如实记录）

| 尝试 | 结果 |
|---|---|
| `Initialize($null)` | 空引用异常（`NullReferenceException`） |
| `GetCulture(callid, ...)`，`byte[]` 直接传 | `DISP_E_BADVARTYPE` (0x80020008) |
| `GetCulture([ref]callid, ...)` | `DISP_E_BADVARTYPE` |
| `GetPlcSeriesList(callid, ...)` | `DISP_E_BADVARTYPE` |
| `OpenProject(path, 30, 2, [ref]callid, [ref]ro, [ref]rc)` | `DISP_E_BADVARTYPE` |

**根因**：`lpbCallID` 的类型是 `byte[32]`（`BYVAL` 固定数组）。PowerShell 的 COM 后期绑定走 `IDispatch::Invoke` + `VARIANT`，无法表达"32 字节定长数组"，一律报 `DISP_E_BADVARTYPE`。这与权限、架构、注册状态都无关——**是绑定层的能力缺口**。

失败发生在参数封送阶段，GX Works3 进程未启动（事后查无残留进程）。所以这几次尝试没有产生任何副作用。

> **2026-11-27 补充**：以上是"PowerShell 后期绑定走不通"的记录，结论仍然成立，但 `byte[32]` 本身**不是死路**。见下一节。

### 已打通：32 位 Python + ctypes 早期绑定（2026-11-27）

PowerShell 卡在**后期绑定**（`IDispatch::Invoke` + `VARIANT`）表达不了定长数组。换**早期绑定**——按 vtable 槽直接调用，参数走 C 调用约定、完全不经 `VARIANT`——`byte[32]` 就只是一个 32 字节缓冲区，ctypes 可以原样传。

**环境**：要跑这条链，得有一个 **32 位 Python**——64 位解释器加载 PE32 直接 `WinError 193`。**包里不带**（一个 embeddable win32 解释器约 18 MB，为一条可选链路把包撑大十倍不值），自己装一个即可：官方 `python-3.13.x-embed-win32.zip` 解压到任意目录，免安装、不写注册表、不改 PATH、不碰系统 Python。下面命令里的 `<32位Python>` 就指那个目录。

**实测结果**（工程为 `%TEMP%` 下的副本，只读，`lUserInterfaceMode=2` 隐藏启动）：

| 步骤 | 调用 | 结果 |
|---|---|---|
| 1 | `Project.Initialize(NULL)` | `hr=0x0` |
| 2 | `Project.OpenProject(副本, 5000, 2, callid, ro=1, rc)` | `hr=0x0`、`rc=0`、只读=1、**5.3 秒** |
| 3 | 读 `callid` 缓冲区 | **非零**：`fc81000000000000080e3900…01000000` —— DLL 确实写进了 32 字节 |
| 4 | `Product.Initialize(NULL)` | `hr=0x0` |
| 5 | `Product.GetCulture(callid, 5000, &name, &rc)` | `hr=0x0`、`rc=0`、区域 **`en-US`** |
| 6 | `Project.GetPlcTypeString(callid, &bstr, &rc)` | `hr=0x0`、`rc=0`、CPU **`FX5U`** |
| 7 | `Project.GetPOUNames(callid, 0, &count, &names, &rc)` | `hr=0x0`、`rc=0`、**按工程返回 1/2/3 个** |
| 8 | `Project.CloseProject(callid, 0, &rc)` | `hr=0x0`、`rc=0` |

**两个关键坑，都是实测撞出来的**：

1. **每个 coclass 都要先 `Initialize`**。第一版漏了 `Product.Initialize`，`GetCulture` 直接 `access violation reading 0x00000000`——不是参数错，是对象没初始化。而 `Initialize(NULL)` 自己返回 `hr=0`、不报错，所以极易漏。
2. **零 callid 会让 DLL 内部空指针崩**。拿全零 32 字节去调 `GetCulture` 同样崩在 `0x0`，**不能据此判断"封送失败"**。必须先 `OpenProject` 拿到真实 callid。这条误判我第一版就写错过，已纠正。

#### 只读读回：CPU 型号与 POU 名称

拿到 callid 后，`Project` 接口上还有一批纯只读方法可以直接用，不需要 `BuildProject`、不写任何文件。已实测两个：

| 方法 | vtable 槽 | 签名要点 | 返回 |
|---|---|---|---|
| `GetPlcTypeString` | 8 | `(callid, BSTR* out, long* rc)` | CPU 型号字符串，本机为 `FX5U` |
| `GetPOUNames` | 60 | `(callid, long lPOUType, ulong* count, _ST_OBJNAME** names, long* rc)` | `count` 是**元素个数**（不是字节数），`names` 指向服务端分配的数组 |

`_ST_OBJNAME` 只有一个字段 `wcNameStr: ushort[257]`，按 **pack 1** 排布 = **514 字节**，没有对齐填充，所以步长可以直接 `257 × 2` 手算。解码按 UTF-16LE、遇到 NUL 截断。

**五个工程的读数与离线解析交叉验证**（两条完全独立的通道）：

| 工程 | 官方通道 POU 数 | 离线 `.gx3` 解析程序数 | 官方通道读到的名字 |
|---|---|---|---|
| `三菱FB` | 2 | 2 | `ProgPou`、`二元一次方程` |
| `三菱子程序调用-FUN` | 3 | 3 | `ProgPou`、`起保停`、`三角函数` |
| `三菱主控嵌套` | 1 | 1 | `ProgPou` |
| `三菱主控未嵌套` | 1 | 1 | `ProgPou` |
| `三菱子程序` | 1 | 1 | `ProgPou` |

程序数**五项全一致**，且中文名解码正确——证明读的是真数据而不是常量。注意：离线索引只记程序 **id**（GUID），**不记名字**，所以名字这一维只有官方通道能给，无法交叉验证。

`lPOUType` 试过 `0/1/2/3/4`，在单程序工程上四个值返回完全相同（都是 `ProgPou` 一个），**在这批样本里没有观察到差异**。上游记录称 `0/2/4` 列全部、`1/3` 只列程序，本机未能复现该区分。

**两个只读侧的硬警告**（来自上游实测，本机未复现，照抄以免踩雷）：
- **结构体尺寸不可信**。原生侧按 pack 1 排布，部分方法写入**远超声明尺寸**——`GetDefaultConnection` 声明 504 字节，实际写了 3.5 KB 以上，4.6 KB 缓冲区曾直接把宿主搞崩。读任何结构体前先留足余量。
- **返回码 0 不证明成功**。有些调用返回非零也正常工作，有些返回 0 却什么都没做。**必须把结果读回来核对**。

**数组内存归属未明**。`GetPOUNames` 返回的数组由服务端分配，文档没说谁释放。本包**不主动释放**——GX 进程随 `CloseProject` 退出，让进程退出回收比猜错释放方式更安全。

#### 只读导出：已用软元件与标签

`ExportUsedDeviceAndLabel`（vtable **95**）是上游标为 works 且**零警告**的方法，签名极简：

```
HRESULT ExportUsedDeviceAndLabel(byte[32] lpbCallID, BSTR bstrExportFilePath, long* lplReturnCode)
```

它把工程里用到的软元件导出成一个文件，**不修改工程**。因为它要落盘，本包把它做成**显式开关** `--export-devices <目录>`，默认不执行——默认路径仍然严格只读。

**坑一：扩展名是调用方给的，内容由 GX 决定。** 本机实测，路径写成 `.csv`，导出文件里装的却是 **JSON**（UTF-8 with BOM、单行 `{"Records":[...]}`）。所以解析不能信扩展名，要先嗅内容。

**坑二：`AccessType` 的语义（上一轮我判错过，这里更正）。** 单个记录长这样：

```json
{"Name":"SM8000","Device":"SM8000","AccessType":1,"ProgramFile":"MAIN",
 "DataType":"Program","DataName":"ProgPou","Comment":"始终ON","SymbolTypeId":1}
```

上一轮只看软元件类型：`三菱主控嵌套` 里 `X` 全是 1、`Y`/`M` 全是 2，很像"1=读、2=写"；但 `通信` 里 `X0` 是 **2**，于是判定"假设被证伪"。

**这个判断是错的，错在只看软元件类型没看指令上下文。** 导出 XML 后看到真相：

- `三菱主控嵌套`：`X0` 出现在 `LD X0` —— 纯触点，**读**，值 1。
- `通信`：`X0` 出现在 `ADPRW K1 H0F K0 K8 X0 M0` —— 是**块写入的目标起始软元件**，值 2。

同一个 `X0` 值不同，是因为**用法不同**，不是因为它叫 X。

按指令上下文重新核对 14 条记录（两个工程），全部自洽：

| 软元件 | 指令 | 用法 | `AccessType` |
|---|---|---|---|
| `X0`/`X1` | `LD X0` | 触点，只读 | 1 |
| `SM8013`/`SM8000` | `LD SM8013` | 触点，只读 | 1 |
| `N0`/`N1` | `MC N0 M0` / `MCR N1` | 嵌套号，只读 | 1 |
| `M0`/`M1` | `MC N0 M0` | 被 MC 置位 | 2 |
| `Y0`/`Y1` | `OUT Y0` | 线圈，写入 | 2 |
| `X0`/`M0`/`Y0`/`M3` | `ADPRW ... X0 M0` | 块写入目标 | 2 |

**结论：`AccessType` 1 = 只读引用、2 = 涉及写入，是与"用法"相关而非与"软元件类型"相关的标记。** 依据是 14 条记录 + 对应指令全部自洽；**但仍属推断，厂商没有文档确认**。做严格判断时以指令表为准，这个字段只作参考。

**其余字段可直接用**：`Device`（软元件名）、`DataName`（所属 POU）、`ProgramFile`（`MAIN`/`FUNFILE`）、`DataType`（`Program`/`FUN`）、`Comment`（软元件注释，如"始终ON""1秒时钟"）。没有用到软元件的 POU **不会出现在记录里**——`三菱子程序调用-FUN` 有 3 个 POU，记录只覆盖 2 个。

**这个能力解决了一个真实痛点**：以前要知道某个工程用了哪些软元件、注释是什么，只能读梯形图或翻索引；现在一条只读调用就能拿到结构化清单，可做软元件占用表、跨工程冲突检查。

#### 只读导出：GX 自己的 XML（含梯形图指令表）

`ExportProjectXml`（vtable **24**）能把整个工程导出成 XML，**梯形图正文就在里面**：

```
HRESULT ExportProjectXml(byte[32] lpbCallID, BSTR bstrExportFilePath,
                         long bFormat, long* lplExportErrors, long* lplReturnCode)
```

`bFormat` 上游只验证过 **1**（其余值从未测过，不能断言 1 是唯一合法值）。同样做成显式开关 `--export-xml <目录>`，默认不执行，不修改工程。

**路径必须是绝对路径**（1.152.37 实测）：`--export-xml work/xml` 这种相对写法会得到 `ExportProjectXml hr=0x00000001 rc=6400 导出错误=0` 且**文件不生成**；同一工程换绝对路径是 `hr=0 rc=0`、1.28 MB 正常写出。DLL 按**它自己的**工作目录解析相对路径，和我们这一侧 `is_file()` 的 cwd 不是一个。所以 `gxw3_open_probe32.py` 里凡是要交给 DLL 的路径都先 `resolve()`（`dll_path()`），`gxw3_export_all32.py` 传给子进程的也是绝对路径。**`rc=6400` 目前没有第一手解释**，只知道它伴随「文件没生成」——别把它当「工程未转换」（那是 `rc=0` + 每个 POU 都空）。

> **叫法要纠正**：上游文档和本文之前都叫它 "PLCopen XML"，但**它不是标准 PLCopen TC6 XML**。标准 PLCopen 的梯形图正文用 `<contact>`/`<coil>`/`<block>` 描述元件与连线；GX 导出的是**指令清单**，每条一个 `<instruction content="LD X0" />`。本机导出的标签普查里**没有** `contact`/`coil`/`block`，只有 `instruction`/`device`/`comment` 等。
>
> **所以通用的 PLCopen 工具读不了它**，只能按 `scripts/plcopen_xml.py` 的方式解析。这点必须说清楚，否则会有人拿标准 PLCopen 解析器去读，然后得出"导出是坏的"的错误结论。

**导出物长什么样**（本机实测，`三菱主控嵌套` 1.27 MB）：

```xml
<bodyMLD>
  <instruction step="0"  content="LD X0" />
  <instruction step="2"  content="MC N0 M0" />
  <instruction step="7"  content="LD SM8013" />
  <instruction step="9"  content="OUT Y0" />
  <instruction step="11" content="LD X1" />
  <instruction step="13" content="MC N1 M1" />
  <instruction step="18" content="LD SM8013" />
  <instruction step="20" content="OUT Y1" />
  <instruction step="22" content="MCR N1" />
  <instruction step="25" content="MCR N0" />
  <instruction step="28" content="END" />
</bodyMLD>
```

**编码是 UTF-16**（`FF FE` 开头），不是 UTF-8。注释以 `;` 开头混在 `content` 里（`ADPRW K1 H0F K0 K8 X0 M0;*写入从站`）。

**三方对账：官方 XML 通道 ↔ 既有 MCP 通道**

golden 记录（来自 MCP `gx3-read`）与官方 XML 导出，两条完全独立的通道：

| 工程 | golden 记录的功能指令 | XML 导出的功能指令 | 一致 |
|---|---|---|---|
| `通信` | `ADPRW` | `ADPRW` | ✓ |
| `模拟量输入` | `DEDIV`、`INT2FLT`、`MOV` | `DEDIV`、`INT2FLT`、`MOV` | ✓ |
| `三菱子程序` | `CALL`、`FEND`、`SRET` | `CALL`、`FEND`、`SRET` | ✓ |

**三个工程全一致。** 这是官方通道与既有通道第一次在"程序内容"层面互相印证——之前只验证过工程能不能打开。

**软元件口径差异（不是矛盾，是能力优势）**：

| 工程 | golden 软元件 | XML 软元件 |
|---|---|---|
| `通信` | `{SM: 3}` | `{SM: 3, X: 1, Y: 2, M: 3}` |
| `模拟量输入` | `{SM: 1}` | `{SM: 1, D: 7, SD: 1}` |
| `三菱子程序` | `{SM: 3, X: 2, Y: 4}` | `{SM: 3, X: 2, Y: 4}` |

golden 的解析器只数**触点 `[...]` 和线圈 `(...)`**，看不到指令操作数；XML 里 `ADPRW ... X0 M0`、`MOV D0 D2` 的操作数都是明文。所以 `通信` 和 `模拟量输入` 的 XML 软元件更多，`三菱子程序`（全部是触点/线圈）两者相同。**要软元件全貌，XML 通道更全。**

**三个解析坑**：

1. **`LD` 会被设备正则误读成 `L` 软元件**。`D` 是十六进制数字，`\bL([0-9A-F]+)\b` 能匹配 `LD`。必须先切掉助记符，只在操作数里找软元件。
2. **`P0`/`P1` 是指针标号，不是指令**。它们单独占一行，既不算指令也不算软元件。
3. **注释行以 `;` 开头**（`;[Title]主程序`），要先剥掉再解析。

**两段式用法：导出一次（贵），分析很多次（便宜）**

打开工程是唯一慢的一步——每个工程要起一个 GX 进程，实测 **5.4~11.1 秒**。导出后的 XML 分析是纯文本，实测 **3 个工程 17 毫秒**。所以正确用法是把它拆成两段：

```bash
# 第一段：每个工程导出一次（慢，需要 32 位宿主 + GX 在位）
<32位Python>/python.exe -B scripts/gxw3_open_probe32.py \
    --file <x.gx3> --yes --export-xml <缓存目录>

# 第二段：反复分析，不碰 DLL、不碰 MCP、秒级
python -B scripts/scan_instructions.py --xml-dir <缓存目录>
```

`scan_instructions.py --xml-dir` 复用 `scripts/plcopen_xml.py` 的解析，产出与 MCP 通道同样的"指令 → 工程"反查表。**3 个工程的功能指令集合与 golden 记录全一致**（见上）。

代价是**没有梯级数**——XML 是扁平指令表，没有 rungs 概念，输出里这一列显示 `—`，不编数字。

#### 全库批量实测（23 个工程）

`scripts/gxw3_export_all32.py` 把上面第一段批量化。**串行 + 每个工程独立子进程**——上游明确记录"每个打开的工程会起独立 GX 进程"，没有公开的并发经验可循，所以不并发；子进程隔离保证某个工程崩了不拖垮整批，安全闸也不在这里重复实现（一律委托探测脚本）。

| 指标 | 实测值 |
|---|---|
| 工程数 | 23 |
| 成功 / 需人工看 / 失败 | **23 / 1 / 0** |
| 总墙钟 | **214.3 秒**（约 3.6 分钟） |
| 其中 GX 打开累计 | 136.0 秒 |
| 平均每工程 | **9.3 秒** |
| 产出 | 23 个 XML，POU 合计 **29** 个 |
| 全库功能指令 | **43** 种 |

**原件零改动**：23 个 `.gx3` 的 SHA-256 前 12 位逐个与 `library-index.md` 比对，**全部一致**；无 GX 进程残留、无 `%TEMP%` 探针目录残留。

**POU 合计 29 与索引的"程序条目合计 29"完全一致**——这是全库级别的交叉验证，比上一轮 5 个工程的抽样更进一步（当时的数据见 `references/evidence-ledger.md` §十八）。

> 耗时波动值得记一笔：同一批工程第一次跑是 299.4 秒（平均 13.0 秒），第二次 214.3 秒（平均 9.3 秒）。差异来自冷启动与磁盘缓存，**不要拿单次耗时当基准**。

#### `0x1901` 到底是什么（实测撞上了）

上游只说"可能返回 `0x1901` 但文件有效"，没解释原因。全库跑下来，唯一命中的是 `三菱子程序调用-FUN`：

```
ExportProjectXml hr=0x00000001  rc=6401  导出错误=0
bodyMLD  2/3 有内容
```

- `hr = 0x00000001` 是 **`S_FALSE`**——"成功但有警告"，不是失败。
- `rc = 6401` = **`0x1901`**。
- `导出错误 = 0`——错误计数器是干净的。

逐 POU 拆开看，空的那个是 `起保停`，**它本来就没有任何指令**（0 条 `<instruction>`）。两条独立证据支持"它本身就是空 POU"：

1. 本次导出里 `起保停` 的 `bodyMLD` 是空的、指令数为 0；
2. 1.18.0 那轮用 `ExportUsedDeviceAndLabel` 导软元件，这个工程只覆盖 2 个 POU（`ProgPou`、`三角函数`），`起保停` 一条记录都没有。

**结论：`0x1901` + `S_FALSE` + `bodyMLD 少于 POU 数` 表示"有 POU 正文为空"。本机那个 POU 恰好本身就是空的，所以内容没丢。但不能推广成"`0x1901` 一定无害"——必须逐 POU 核对才能下结论。** 批量脚本因此把这种情况单独报成"部分 POU 正文为空（2/3）"，而不是笼统的"成功"或"可疑"。

#### 全库跑出来的三个新解析坑

单跑几个工程时都没暴露，23 个工程一起跑才冒出来：

1. **XML 实体没反转义**。比较指令在 XML 里是 `LD&gt; X0`、`AND&lt; X0`，反查表里冒出 `LD&gt`、`AND&lt`、`AND&gt`、`LDE&lt` 四个假助记符。修法：`html.unescape`。
2. **中断指针标号 `I2` 被当成指令**。`P0`/`P1` 早就排除了，但 `I0`/`I2` 是另一类标号（后面跟 `IRET`）。扩展成 `(?:P|I)[0-9A-F]+`——注意 `INC`/`IRET`/`INT2FLT` 不会被误判，因为 `N`/`R`/`T` 不是十六进制数字。
3. **FB 接口声明混在指令表里**。`EN IN:BOOL`、`输入X IN:REAL`、`ENO OUT:BOOL`、`输出Y OUT:REAL` 是 FB 的参数声明，不是梯形图指令。不剔除的话功能指令集合里会冒出 `EN`、`ENO`、`输入X`、`输出Y`。判定用 `(?:IN|OUT|INOUT):类型` 形态。

**这三个坑说明一件事：小样本验证通过不等于解析器对。** 5 个工程时反查表是干净的，23 个工程立刻暴露三类问题。

**静默失败警告（本机未复现，代码已防御）**：上游明确记录，**未转换的工程导出时返回码是 0，但每个 POU 都是空的 `<bodyMLD />`**。所以判定成败必须数"有内容的 bodyMLD"，不能看返回码。本包在 `plcopen_xml.py` 里实现了 `summarize_plcopen_xml` + `judge_plcopen_export`，离线扫描时遇到全空会直接把该工程标为失败。

**但"空正文"不止一种成因**。1.22.0 用 `RebuildProject` 证伪了"空正文 = 未转换"这个唯一解释：`三菱子程序调用-FUN.gx3` 重建并保存后仍然 `2/3`、`rc` 仍 `6401`，空的那个 `起保停` 是"声明了接口但没写实现的空函数块"（见一·第 6 层）。所以判定要分三档：**全空** ⇒ 大概率未转换，标失败；**部分空** ⇒ 需人工看，可能是没实现的 POU；**全有内容** ⇒ 正常。

**副作用核查**：原工程 SHA-256 与 `mtime_ns` 前后一致（4 个工程逐个比对）；调用结束后无 GX 相关进程残留；临时副本已删除。**没有触碰资料库原件。**

**验证层**：官方通道从第 2 层升到**第 5 层（只读打开工程）**，并在同一层加厚到"能读回 CPU 型号、POU 名称、已用软元件清单，并导出梯形图指令表"；**第 6 层（原生编译 + 保存回读）已在 1.22.0 打通**，见下一节。**第 7 层（仿真回读）1.23.0 只跑到一半**：能启动仿真器，但读值未成功（位设备被 `0x10000032` 拒），明确标"未完成"。第 8 层（真机）未触及。

### 第 6 层：原生编译与保存回读（**1.22.0 已打通**，2026-11-27 续）

前几轮一直把这一层标成"会写文件，需单独授权"。实际做下来发现：**写权限可以只给 `%TEMP%` 副本，原件从头到尾不被打开**。所以这一层不需要"授权写用户工程"，只需要"授权在沙箱副本上写"。

**开关**（都在 `gxw3_open_probe32.py` 上，默认全关）：

| 开关 | 调用的方法 | 说明 |
|---|---|---|
| `--build` | `BuildProject`（槽 40） | 读 `error`/`warning`/`checkWarning` 三个计数 |
| `--rebuild N` | `RebuildProject`（槽 41） | `N` 是 `lLabelAssignmentType`；`bCheckProgram` 固定传 1 |
| `--save-copy DIR` | `SaveProject`（槽 13） | 落盘后把副本另存到 `DIR`，供回读比对 |

给了 `--build` 或 `--rebuild` 之一，`pbIsReadOnly` 才从 1 变 0——**这是整个脚本唯一改只读标志的地方**，且写的是副本。

**实测（三个工程）**：

| 工程 | 动作 | 返回 | 三个计数 | 耗时 | 原件 SHA |
|---|---|---|---|---|---|
| 三菱练习1 | `BuildProject` | `hr=0` `rc=0` | 0 / 0 / 0 | 0.2s | 未变 |
| 三菱FB | `RebuildProject(1,1)` | `hr=0` `rc=0` | 0 / 0 / 0 | 4.5s | 未变 |
| 三菱子程序调用-FUN | `RebuildProject(2,1)` | `hr=0` `rc=0` | 0 / 0 / 0 | 4.4s | 未变 |

**保存回读是硬证据**：`三菱练习1.gx3` 原件 491 394 字节 → `SaveProject` 后另存件 492 137 字节（+743，保存元数据）。回读另存件导出 XML，与原件的 XML **逐条比对 25 条指令完全一致**（`LD X0` / `OR Y0` / `OR X4` …），软元件 `X×14, Y×10` 也一致。文件大小差 12 字节（1 280 160 → 1 280 172），但**指令序列一字不差**——所以"大小不同"不能当成"内容变了"。

**`IsProjectCompiled` 前后都是 1**：本机三个工程打开时就已经是已编译状态（这也是它们能导出完整梯形图的原因）。所以"编译前后状态相同"**不能**推出"编译没生效"——它本来就是 1。脚本会把这句话打出来，避免误读。

**`RebuildProject` 的 `lLabelAssignmentType` 本机实测**：`1`（保留现有标签分配）与 `2`（重新分配）都返回 `rc=0`，都能在已转换工程上跑通。上游记录的 `0`/`3` 返回 `0x1001`、未转换工程用 `1` 返回 `0x1aa6`，**本机没复现**（样本全是已转换工程）。

**顺手证伪了一个假设**：上一轮猜"空 `bodyMLD` 可能是未转换工程"。这轮对 `三菱子程序调用-FUN.gx3` 做 `RebuildProject(2,1)` + `SaveProject`，回读导出**仍然 `bodyMLD 2/3`、`rc` 仍是 `6401`**。所以：

- 空正文**不是**"没转换"造成的（刚重建过还是空）；
- 也不是"非梯形图语言"（三个 POU 的 body 全是 `bodyMLD`，没有 `bodyST`/`bodyFBD`）；
- `起保停` 是 `pouType="function"`、有 2 个输入变量（`FUN启动1`/`FUN停止1`）、正文确实为空，而同类 `三角函数` 有内容——**它是"声明了接口但没写实现"的空函数块**。

**`0x1901` 因此可以定性了**：它和"某个 POU 的梯形图正文为空"强相关，与"是否已编译"无关，且**可复现**（重建前后完全一致）。它落在 `hr=S_FALSE(1)` 上，属警告级，不是失败。

**仍未验证**：`BuildProject` 遇到**真有错误**的工程会怎么报（本机样本都是 0 错误，没有坏工程可用）；`CreateNewProject` 造一个"从未编译过"的工程需要猜 `dwPlcSeries`/`dwPlcType`，本轮没做；第 7 层（仿真）只跑到一半（见下节）、第 8 层（真机）未触及。

### 第 7 层：仿真回读（**只跑到一半**：位设备通道已实现、未实测）

**为什么停在这里**：本机接着一台真实的西门子 S7-200 SMART PLC，用户担心启动三菱仿真器会波及它。停之前先把"有没有影响"查清了，结论见下。**这一层没有跑通，下面记的是实测到哪一步。**

**已确认的三条事实**（都有返回码）：

| 观察 | 返回 | 说明 |
|---|---|---|
| 只读打开 + `StartSimulator(0)` | `hr=1` `rc=0x1017`，0.0 秒 | **只读打开时仿真起不来**，立即失败 |
| 可写打开（`--build`）+ `StartSimulator(0)` | `hr=0` `rc=0`，**144.9 秒** | 仿真器真的启动了，但**极慢** |
| 可写打开 + `ReadDeviceRandom("X0,Y0,M0,D0")` | `hr=1` `rc=0x10000032` | **设备指定矛盾**——位设备读不了 |

**`0x10000032` 是位设备的限制**，不是仿真没连上。上游也记过同一条：`ReadDeviceRandom` 只支持字设备（D、SD），位设备 `SM400` 返回 `0x10000032`。所以我当时拿 `X0,Y0,M0` 去读，方向就错了；换成字设备（D/SD/W/R）才有意义。**这个修正没来得及实测**——用户在下一轮叫停了仿真。

**停仿真正常**：`StopSimulator` 在可写场景下 `hr=0` `rc=0`；只读场景下 `rc=0x1020`（状态不对，因为本来就没起来）。两次跑完都核过：**无 `Sim3Dlg.exe` 残留、无 GX 进程残留**。

**对真实 PLC 有无影响（核查结论：无）**：

1. **厂商与协议都不通**。GX Simulator3 是三菱虚拟 CPU，只走 GX Works3 内部虚拟连接路径；S7-200 SMART 走西门子 S7 协议（TCP 102）/PROFINET。两者没有共同协议栈。
2. **脚本没有网络入口**。实际用到的 vtable 槽里没有 `Download`(142)、没有 `DeviceWrite*`(88/89/90)、没有 `SetConnectionList`/`SetDefaultConnection`，也不接受 IP/端口参数（有测试钉住）。
3. **唯一的设备访问在参数校验阶段就失败了**（`0x10000032`），根本没进通信阶段。
4. **只作用于 `%TEMP%` 副本**，原件 SHA-256 前后一致。

**边界**：没在仿真器运行时抓包，所以不能 100% 排除它发起无关网络请求；但从代码路径看它拿不到任何 PLC 地址，也没触发下载。**唯一确定可观测的副作用是占用 CPU/内存约 145 秒、可能弹 GUI 窗口。**

**位设备有第二条通道，脚本已实现、但一次都没跑过**（1.152.2 补记，之前这段只写「位设备读不了」）：
`ReadDeviceRandom`(23) 只收字设备，而 `DeviceReadOpen`(85) → `DeviceReadRun`(86) →
`DeviceReadClose`(87) 是**唯一能读位设备**的通道，`gxw3_open_probe32.py --sim-method run`
已经把它接上：

- 位/字/双字/四字**分四组传参**，分错组直接报「设备指定矛盾」——所以脚本按地址前缀分组，
  认不出的（`T`/`C`）**跳过不猜**；
- `ushort*` 那个参数的编组类型库没写清（`BSTR*` 还是 `wchar_t**`，同族的
  `ReadDeviceRandom` 写的是 `BSTR*`，这个没写），脚本**两种都试**，以实测为准；
- 三个槽**全是读**，同族的 `DeviceWriteOpen`/`DeviceWriteRun` 一个都不碰。

**所以「第 7 层未完成」的准确含义是「通道二未实测」，不是「位设备读不了」。** 这两句话
差别很大：前一句是「待办」，后一句是「死路」。要接着做只有一条路——接受每次 2.5 分钟
的仿真启动，跑一次 `--sim-method both` 看两条通道是否一致。

**结论：第 7 层标"未完成"。**

### 一个必须说清的更正：接口层面**有**写能力

前几轮本包在表述上容易让人以为"官方接口只读，所以写不了真机"。**这是错的**，1.23.0 审计时发现：

| 方法 | 槽 | 作用 |
|---|---|---|
| `DeviceWriteOpen` | 88 | 打开软元件写入会话 |
| `DeviceWriteRun` | 89 | **按位/字/双字/四字批量写软元件值** |
| `DeviceWriteClose` | 90 | 关闭写入会话 |
| `Download` | 142 | **把工程下载到 PLC** |
| `SetConnectionList` / `SetDefaultConnection` | 68 / 22 | 改连接目标（可指向真机 IP） |

所以「不写值到真机」**不是接口做不到，而是这份代码选择不做**。这直接影响护栏设计：护栏不能依赖"接口没有这个方法"，必须靠**代码级的槽白名单**——`scripts/gxw3_open_probe32.py` 不定义、不调用上述任何槽，且有 5 项测试钉住这一点（`GXW3WriteCapabilityTests`）。

**教训**：把"我们没做"写成"做不到"，是把自己的选择伪装成客观限制。这种表述一旦进文档，会让后来的人误判风险等级。

---

## 二、TypeLib 签名（第三方 dump，非本机解析）

来源：`py-gxw3call` 仓库 `src/gxw3call/data/GXW3Call_tlb.txt`（108 KB，TypeLib 文本导出）。本包**没有**自己解析 MSFT 二进制，此节数据属第三方整理，标注为**二手**。

关键签名（`lpbCallID` 一律是 `[out] byte[32]`）：

```c
// Project
Initialize([in] IUnknown* lpCommandSender)
OpenProject([in] BSTR bstrProjectPath, [in] ushort wTimeOut, [in] long lUserInterfaceMode,
            [out] byte[32] lpbCallID, [inout] long* pbIsReadOnly, [out] long* lplReturnCode)
CloseProject([in] byte[32] lpbCallID, [in] long lOption, [out] long* lplReturnCode)
SaveProject([in] byte[32] lpbCallID, [out] long* lplReturnCode)
BuildProject([in] byte[32] lpbCallID, [out] ulong* lpdwError, [out] ulong* lpdwWarning,
             [out] ulong* lpdwCheckWarning, [out] long* lplReturnCode)
RebuildProject([in] byte[32] lpbCallID, [in] long lLabelAssignmentType, [in] long bCheckProgram,
               [out] ulong* lpdwError, [out] ulong* lpdwWarning, [out] ulong* lpdwCheckWarning,
               [out] long* lplReturnCode)
IsProjectCompiled([in] byte[32] lpbCallID, [out] long* lpbIsCompiled, [out] long* lplReturnCode)
GetPlcTypeString([in] byte[32] lpbCallID, [out] BSTR* lpszPlcTypeString, [out] long* lplReturnCode)
GetPOUNames([in] byte[32] lpbCallID, [in] long lPOUType, [out] ulong* lpdwSize,
            [out] _ST_OBJNAME** lppstNames, [out] long* lplReturnCode)
GetProgramNo([in] byte[32] lpbCallID, [in] BSTR bstrProgramName, [out] ushort* lpwProgramNo,
             [out] long* lplReturnCode)
ExportObjectXml([in] byte[32] lpbCallID, [in] BSTR bstrExportFilePath, [in] long bFormat,
                [in] BSTR bstrObjectName, [in] long lObjectType,
                [out] long* lplExportErrors, [out] long* lplReturnCode)

// Product（只有它有不带 callid 的方法）
GetOpenIFVersion([out] long* lplVersion)
GetPlcSeriesList([in] byte[32] lpbCallID, [in] ushort wTimeOut,
                 [out] ulong* lpdwPlcSeriesSize, [out] ST_PRODUCT_INFO** lpstPlcSeriesArray,
                 [out] long* lplReturnCode)
```

**`pbIsReadOnly` 是 `[inout] long*`** —— 说明**只读打开是设计内能力**，不是变通。这一点直接支持"只读关"的操作化。

---

## 三、Project 类 104 个方法里，真正对应六关的那些

（104 是 `Get-Member` 口径；类型库口径为 89。完整 302 个签名见 `references/open-interface-catalog.md`。）

| 关卡 | 方法 | 说明 |
|---|---|---|
| 只读 | `OpenProject`（`pbIsReadOnly=1`）、`CloseProject`、`GetPlcTypeString`、`GetPOUNames`、`GetProgramNo`、`GetLabels`、`GetGlobalLabelListNames` | 打开 + 枚举结构 |
| 只读（导出） | `ExportObjectXml`、`ExportProjectXml`、`ExportObjectCsv`、`ExportLadderXmlForCodeClone`、`ExportProgramViewHtml`、`ExportUsedDeviceAndLabel` | 结构化导出，比截图强 |
| 原生编译 | `BuildProject`、`RebuildProject`、`IsProjectCompiled`、`IsProjectModified` | 返回 error/warning/checkWarning 三个计数 |
| 差异提案 | `SimpleVerifyProject`、`SimpleVerifyProjectDiff`、`SimpleVerifyProjectDiffExt`、`CalcDataCRC` | 官方差异比对 |
| 仿真 | `GetSimulatorNo`（`StartSimulator` 在 View 类，槽 29；`StopSimulator` 槽 30） | 仿真器编号 / 启停；**启动要可写打开，实测 144.9 秒** |
| 写值 | `DeviceWriteOpen`(88) / `DeviceWriteRun`(89) / `DeviceWriteClose`(90) | **接口层面存在**，本包不定义、不调用 |
| 下载 | `Download`(142)、`SetConnectionList`(68)、`SetDefaultConnection`(22) | **接口层面存在**，可把工程下发到真机；本包不定义、不调用 |
| 状态 | `GetProjectStatus`、`GetProjectStatusExt`、`IsProjectOpened` | 是否打开 / 是否改动 |

**这些方法的存在不等于可用。** 全部需要 `byte[32] lpbCallID`，而该参数当前传不进去。方法存在只说明"接口定义了"，不说明"本机可调用成功"。

---

## 四、第三方实测的行为语义（二手，标注来源）

以下全部来自 `py-gxw3call` 的 `notes/measured.json`，作者在 GX Works3 **1.123D** 上实测，**本包未复现**：

| 项 | 记录 |
|---|---|
| `Initialize` | 传 `null` 就够，不需要 command sender 对象 |
| `OpenProject` 的 `lUserInterfaceMode` | `2` = 隐藏启动，`CloseProject` 后进程退出；`0`/`1` = 显示窗口且不退出。每次调用启动**一个新 GX 进程**（一工程一进程），耗时 5–9 秒 |
| `ProjectOpen`（Session 类） | `Connect` 后用 `lUserInterfaceMode=2` 返回 `0x1001`；在 `Connect` 启动的 GX 里打不开工程 |
| `CreateNewProject` | `lSaveType=0` + `dwLanguageType=1`(Ladder) 成功；`dwLanguageType=0` 返回 `0x1001`。语言码：1 Ladder / 2 ST / 3 SFC / 4 FBD-LD |
| `RebuildProject` 的 `lLabelAssignmentType` | `1` 保留现有标签分配（从未转换过的工程返回 `0x1aa6`）；`2` 重新分配（XML 导入后可用）；`0`/`3` 返回 `0x1001`。`bCheckProgram=1` 同时跑程序检查并填 `lpdwCheckWarning`。约 3 秒 |
| `StartSimulator` | `lStartUpMode=0`；可能返回 `0x1026` 但仿真器实际已启动 |
| `ReadDeviceRandom` | 支持字设备（D、SD）；位设备 `SM400` 返回 `0x10000032`（设备指定矛盾） |

**用法纪律**：这些是第三方在一台机器、一个版本上的记录。引用时必须带"第三方实测 / 1.123D / 未复现"。特别是 `0x1026` 那种"返回码非 0 但实际成功"的记录——**不能反过来推论"返回码非 0 就是失败"或"返回码 0 就是成功"**，两个方向都不成立。

---

## 四·五、第三方封装的架构与已暴露的厂商缺陷（审计，未安装未运行）

审计对象：`py-gxw3call` 0.1.1 的 `worker.py` / `client.py` / `typelib.py` / `pyproject.toml`。只读源码，**未安装、未运行**。

**架构**：64 位主进程 + 32 位 worker 子进程，socket 回连（`--connect <port>`），一行一个 JSON。worker 里 `CoCreateInstance` 建对象，按 vtable 索引直调函数指针，`byte[32]` 用 `create_string_buffer(..., 32)` 传。

**依赖**：`dependencies = []` —— **零依赖**，不用 comtypes、不用 pywin32，纯 `ctypes` + `ctypes.wintypes`。`requires-python = ">=3.10"`。

**32 位 Python 来源**：`find_python32()` 只认两处 —— 环境变量 `GXW3CALL_PYTHON32`，或 `%APPDATA%\uv\python\cpython-*-windows-x86-none\python.exe`。本机两者都没有，所以**要用这个包就得先装一个 32 位 Python**（`uv python install cpython-3.12-windows-x86` 或官方 32 位安装包）。注意本包走的是 D 路、不依赖它，这句只描述它自己的取用方式。

**审计发现的两个厂商缺陷**（都写在源码注释里，属作者实测记录，本包未复现）：

1. **越界写**。`OUT_STRUCT_PAD = 1 << 16` 的注释原文：*"The callee may write far more than the type library size: GetDefaultConnection declares 504 bytes and writes past 4600, which killed the worker with a 4 KB pad."*
   ⇒ `GetDefaultConnection` 按类型库只声明 504 字节，实际写到 4600 字节以外，4 KB 缓冲直接让 worker 崩溃。现在靠 64 KB padding 硬扛。
   **这不是第三方包的 bug，是厂商 DLL 的缓冲区缺陷。** 任何自己封装这条路的人都会撞上，且撞上时表现为进程崩溃、没有错误码。
2. **句柄继承**。注释原文：*"GXW3.exe keeps inherited handles open and a reader on that pipe never sees EOF."*
   ⇒ 子进程若继承了管道，`GXW3.exe` 会一直持有，读端永远等不到 EOF。所以 worker 的 stdout/stderr 必须重定向到文件，不能走管道。

**其他实测细节**（同属第三方记录）：

- `plc_file_entry`：`_ST_PLC_FILE_DATA` 类型库按自然对齐算 568 字节，**原生侧按 pack 1 读 561 字节**。写这个结构体必须用 561 字节布局。
- `export_xml` 允许 `0x1901`：返回码非 0 但**文件有效**。⇒ 再次印证"返回码 0 不证明成功，非 0 也不必然失败"。
- 路径必须反斜杠：`ImportPlcFormatData` 传正斜杠返回 `0x0601100b`。client 里对所有 `*Path`/`*Folder` 参数自动 `abspath`。
- `NO_CALL_ID = '00' * 32`：Product 类的列表查询用全零 callid 就能跑，不需要打开工程。
- `UI_HIDDEN = 2`，且"一个 GX 进程服务一个工程"。

**结论**：代码质量扎实（零依赖、vtable 直调、对越界写有防护、失败路径都有 traceback 回传），但**它跑的是有缓冲区缺陷的厂商 DLL**。要装就得接受"可能进程崩溃"这个前提，并保证崩溃不影响正在编辑的工程——这也是为什么第六节第 2 步强制"副本 + 备份 + SHA 核对"。

## 五、四条可行路径（成本与风险对比）

**先说结论，因为这张表在 1.21.0 是「推荐 A / 默认 C」，1.22.0 之后两句都不成立了**：
本包走的是**第四条路——自写 `ctypes` 早期绑定**，`scripts/gxw3_open_probe32.py` 已经把只读打开、
导出、编译、保存回读全部做完（第 6 层），而且**没有装 `py-gxw3call`**。所以今天：

- **默认 = D 路**（包里就有脚本，开关全关，要用再开）；
- **A 路不必装**——只在需要它那个「64 位主进程 + 32 位 worker」隔离结构时才有意义；
- **C 路退成退路**（没有 32 位 Python 时的最低档）。

| 路径 | 做法 | 成本 | 风险 | 本包态度 |
|---|---|---|---|---|
| **D. 自写 `ctypes` 早期绑定（本包实现）** | 直接按 vtable 索引调函数指针，`byte[32]` 用 `create_string_buffer(..., 32)`；封装在 `scripts/gxw3_open_probe32.py` / `gxw3_export_all32.py` 里，开关默认全关 | 已完成 | 与 A 路同一批厂商 DLL 缺陷（见第四·五节）；**只在 `%TEMP%` 副本上写** | **当前默认**，已到第 6 层 |
| **A. 32 位 Python + `py-gxw3call`** | 装 32 位 Python（`uv python install cpython-3.12-windows-x86`），装该包（MIT，零依赖），用它封装好的 worker | 低（装两样东西） | 第三方代码执行厂商 COM；**厂商 DLL 有越界写缺陷**（见第四·五节）；崩溃时无错误码 | **不必装**：本包已自写同一层封装。需要「64 位主进程 + 32 位 worker」隔离时才考虑 |
| **B. 自写 C# 强类型接口** | 按 TypeLib dump 生成 `IGXW3CallProject` 等接口，`Add-Type` 编译，`byte[32]` 用 `[MarshalAs(UnmanagedType.ByValArray, SizeConst=32)]` | 高（96+170+21+16+33 个方法签名，vtable 顺序错一个就崩） | 崩溃风险高，调试成本大 | **不推荐**，除非要做长期产品 |
| **C. 停在探测层** | 只保留 `open_interface_probe.ps1` 的普查能力 | 零 | 零 | **退路**：本机没有 32 位 Python 时只能到这里（`--help` 之外的开关一个都跑不了） |

**明确不做的**：用 `IDispatch::Invoke` 手写 `VARIANT` 去凑 `byte[32]`。这条路要构造 `VT_ARRAY|VT_UI1` 的 `SAFEARRAY` 并处理逆序参数，试错次数不可控，且失败时错误码不区分"参数构造错"和"接口拒绝"——投入产出比最差。

---

## 六、安全调用阶梯（用户授权后按此顺序，任一步异常即停）

| 步 | 动作 | 观察点 | 停止条件 |
|---:|---|---|---|
| 0 | 跑 `open_interface_probe.ps1` 确认 6 类可建；**目标工程先备份并核 SHA-256** | 方法数、`GetOpenIFVersion` | 任一失败、备份 SHA 不一致 |
| 1 | 只建 `GXW3CallProduct`，读 `GetOpenIFVersion` | 返回值 | 出现登录/授权窗口 |
| 2 | `OpenProject` **`pbIsReadOnly=1`** + `lUserInterfaceMode=2`，打开**副本** | 耗时、是否残留进程、原文件 SHA 是否变 | 挂起 > 30 秒；原文件 SHA 变化 |
| 3 | `GetPlcTypeString` + `GetPOUNames`，与 `gx3-read` 实读结果对比 | 两者是否一致 | 不一致即停，记差异，不解释为"某方错误" |
| 4 | `BuildProject` / `RebuildProject` 只在副本上，另存新文件名，回读比对（**1.22.0 已执行，见一·第 6 层**） | 返回码 + 三个计数 + 文件指纹 | 返回码 0 但回读不一致 ⇒ 记"未生效" |
| 5 | 下载 / 启停 / 写值：**默认不做**（注意：`Download`、`DeviceWrite*` 在接口里**是有的**，不做是选择不是限制） | — | 按六关第 3、5 关走提案与审批 |

第 2 步的"副本"不是可选项。`OpenProject` 即使只读，也可能在工程目录生成临时文件；原工程一旦被写，回滚成本高。

---

## 七、复现命令

```powershell
# 64 位 pwsh 里执行，自动转到 32 位宿主
& "$env:SystemRoot\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" `
  -NoProfile -ExecutionPolicy Bypass `
  -File scripts\open_interface_probe.ps1

# JSON 输出（供脚本消费）
& "$env:SystemRoot\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" `
  -NoProfile -ExecutionPolicy Bypass `
  -File scripts\open_interface_probe.ps1 -Json
```

```bash
python scripts/check_mitsubishi_tools.py          # DLL 在位 + 6 coclass 注册 + SHA-256 + 架构匹配
python scripts/check_mitsubishi_tools.py --deep   # 全表扫 CLSID
```

**脚本编码要求**：`open_interface_probe.ps1` 必须存为 **UTF-8 with BOM**。32 位 Windows PowerShell 5.1 对无 BOM 的 UTF-8 按 GBK 解码，中文注释会破坏解析。

---

## 八、报告模板（填不出写"待确认"）

```
通道：GXW3Call.dll（GX Works3 官方 Open Interface）
快照：SHA-256 =        ；大小 =        ；GX Works3 版本 =        ；OpenIF 版本号 =
注册：coclass 命中 =   /6 ；TypeLib =        ；ProgID = 无
宿主：32 位 =        ；宿主程序 =        ；方法总数 =        （分类：P/C/V/Prod/S/T =  / / / / / ）
能力矩阵（未调用就写"未调用"，不要写"支持"）：
  只读打开工程 = ；读 POU 清单 = ；导出 XML = ；Build = ；Rebuild = ；保存回读 = ；下载/启停/写值 = 不做
验证层：6（原生编译 + 保存回读）；未到 7/8 层
未验证项：第 7 层仿真读值（`--sim-method run` 那条通道没跑过；
          ReadDeviceRandom 拒位设备是已知事实，不是待办）、第 8 层真机、
          坏工程的 BuildProject 报错、CreateNewProject 的 dwPlcSeries/dwPlcType
```

**这份示例是按今天的状态填的**（1.151.0）。原来的示例还停在「验证层 2、未到 5/6/7 层、
callid 封送未验证」——那是 2026-11-27 首次探测时的填写，1.22.0 打通第 6 层之后没人回头改，
照抄就会把「已经做到的事」报成「没做」。**模板里的示例也是断言，同样会过期。**
