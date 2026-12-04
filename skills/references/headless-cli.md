# 纯 CLI / IDE 自动化边界（实测基线 2026-11-27）

本页回答："能不能不打开 GX Works，就把 `.gx3` 读一遍 / 枚举工具 / 跑自检？"结论必须按命令分层说，不能笼统说"能"或"不能"。

方法来源：`smart200-learning` 的 headless-cli 分层表，事实全部换成三菱本机工具。

## 关键结论

- **真纯 CLI 能做的**：探测本机依赖、枚举工具、读 `.gx3` 的程序清单 / LD 文本 / 标签 / 交叉引用。但读工程走的是第三方解析，不是官方语义。
- **要 GX Works 在位或要可见桌面的**：ST 读写与 Rebuild 走 bridge（IDE 自动化）；脚本化建工程 / rebuild / 仿真走官方 DLL 通道，两者都不算「纯 CLI 改工程」。
- **一句话判据**：**"工具能枚举"不等于"纯 CLI 能改工程"，"CLI 读到了 LD"不等于"官方编译通过"**。这是工具链事实，不是实现偷懒。

## 一、能力矩阵（先按这张表回答）

| 诉求 | 能否真纯 CLI | 实际路径与边界 |
|---|---:|---|
| 探测本机 GX Works / 协议库 / 已装 MCP 是否齐全 | **能，真纯 CLI** | `scripts/check_mitsubishi_tools.py`、`mitsubishi_mcp_cli.py doctor`；只读探测，不联网、不启动软件 |
| 二进制 `.gx3` 程序清单 / LD 文本 / 标签 / 交叉引用 | **能，真纯 CLI（第三方解析）** | `mitsubishi_mcp_cli.py gx3-tools` / `gx3-read`；走 MCP stdio，不启动 GX Works；但 `.gx3` 无官方格式，解析结果非官方语义 |
| GX Works3 ST 读写 / Rebuild | **不能纯 CLI** | `gxworks3-mcp-bridge` 依赖 Windows 可见桌面与已打开的 POU；`bridge-tools` 只做工具枚举，不代表具备 ST 读写 |
| GX Works2 原生能力（`.gxw` 编译、仿真 trace） | **本包 CLI 只枚举** | `gxworks2-tools` / `multiplc-tools` 只做 initialize + tools/list；不调用原生编译或仿真 |
| `gxworks-agent` 本地自检 / 冒烟 | **本机 CLI，但有文件副作用** | `agent-check` 只读检查；`agent-smoke` 在临时目录创建工程并清理，不是零文件写入；`--local` 无 Web/登录 |
| 上位机读 PLC 软元件 | **能，但不是工程读取** | `pymcprotocol` / `aslmp` / `plc-comm-slmp` 只读写软元件，不能读梯形图；SLMP 默认无认证，但可配远程口令/IP 过滤器 |
| 生成 ST 后送进 GX Works3 | **不能纯 CLI，但有官方导入通道** | GX Works3 支持 IEC 61131-10 XML 导入（`ai-st-gxworks3` 自述仅 FX5U、仅 ST）；导入是官方入口，不是原生编译证明，也不写 `.gx3` |
| 脚本化创建工程 / rebuild / 仿真 | **不能纯 CLI，但有官方 DLL 通道** | 官方 Open Interface `GXW3Call.dll`：32 位宿主 6 个 coclass 可实例化、实测 **321 方法**、`GetOpenIFVersion`=35；第 5 层只读打开、第 6 层原生编译 + 保存回读已打通，第 7 层只到「实现」、一次都没跑过。分层与命令见下方「官方 DLL 通道走到第几层」 |

### 官方 DLL 通道走到第几层

- **方法表**：32 位宿主里 6 个 coclass 可实例化、实测 **321 方法**（`Get-Member` 口径；类型库业务方法口径为 302）、`GetOpenIFVersion`=35（`open_interface_probe.ps1` 可复现）。
- **第 5 层（2026-11-27 已用 32 位 Python + ctypes 早期绑定打通）**：只读 `OpenProject` 打开副本成功、`GetCulture` 返回 `en-US`、`GetPlcTypeString` 读回 CPU 型号、`GetPOUNames` 读回 POU 名称、`ExportUsedDeviceAndLabel`（显式开关）导出已用软元件清单、`ExportProjectXml`（显式开关）导出含梯形图指令表的 XML（三菱方言，非标准 PLCopen）、`CloseProject` 正常。
- **第 6 层（原生编译 + 保存回读）1.22.0 已打通**：`--build`/`--rebuild N` 在 `%TEMP%` 副本上编译（三计数全 0）、`--save-copy` 另存后回读逐条比对一致，原件 SHA 前后不变。
- **第 7 层（仿真里读位设备）只到「实现」、一次都没跑过**：`--sim-method run` 走 `DeviceReadOpen`(85) / `DeviceReadRun`(86) / `DeviceReadClose`(87)，细节见 `open-interface.md` 第 7 层。
- **仍受的限**：PowerShell 后期绑定仍 `DISP_E_BADVARTYPE`。

### 用词纪律

只有 `doctor`、`gx3-tools`、`gx3-read`、`bridge-tools`、`gxworks2-tools`、`multiplc-tools`、`agent-check` 可说"只读 CLI 入口"。

- `agent-smoke` 必须同时说临时文件副作用。
- bridge 的 ST 读写必须说"IDE 自动化，不是纯 CLI"。
- 任何命令都不要宣称"零文件写入"或"绝对不启动任何进程"，除非该命令的实测范围明确覆盖。
- 借生态里的做法：写"工具自报本次没做转换"（如 `compilation=not_run`）比写"保证没有副作用"更可信——前者是可核对字段，后者是承诺。

## 二、为什么工程类命令不能都当纯 CLI

- 三菱没有官方公开的 `.gx3` 格式，离线读取依赖第三方 `gx3-mcp` 的解析实现。**但「没有工程 API」的旧表述要修正**：GX Works3 有官方 Open Interface（`GXW3Call.dll`）与 IEC 61131-10 XML 导入两条官方通道。Open Interface 已实测到方法表（类型库口径 302 个业务方法 / `Get-Member` 口径 321 个，6 类可建），且 2026-11-27 已只读打开工程、取到 callid 并成功调用 `GetCulture`（第 5 层），1.22.0 又打通了原生编译与保存回读（第 6 层）；第 7 层（仿真里读位设备）**只到「实现」，一次都没跑过**。XML 导入仍是文档判断。两者都需要 GX Works3 在位、不是离线文件解析，因此都不算「纯 CLI 改工程」。
- `gxworks3-mcp-bridge` 通过 Windows UI Automation 驱动已打开的 GX Works3，必须依赖可见桌面与已打开 POU；它不是离线文件解析器。
- `gxworks-agent` 的原生编译 / 保存 / 仿真能力依赖本机合法 GX Works2；本包 CLI 只调用它的 `--local --check` 与冒烟入口，不调用写类或原生编译工具。
- GX Simulator3 只仿真逻辑；上位机直连仿真器需要 MX Component（商业授权），`aslmp` 模拟器只测协议帧。

四条事实合起来就是「关键结论」里那条判据。

## 三、命令速查

```bash
python scripts/check_mitsubishi_tools.py                # 依赖闸，缺件退出 3
python scripts/mitsubishi_mcp_cli.py doctor             # 汇总诊断
python scripts/mitsubishi_mcp_cli.py gx3-tools          # gx3-mcp 工具枚举
python scripts/mitsubishi_mcp_cli.py gx3-read --file <project.gx3>                    # 程序清单 + 完整性指纹
python scripts/mitsubishi_mcp_cli.py gx3-read --file <project.gx3> --tool leer_ld --program <id>
python scripts/mitsubishi_mcp_cli.py bridge-tools       # GX Works3 bridge 工具枚举
python scripts/mitsubishi_mcp_cli.py gxworks2-tools     # GX Works2 MCP 工具枚举
python scripts/mitsubishi_mcp_cli.py multiplc-tools     # multi-plc-agent 工具枚举
python scripts/mitsubishi_mcp_cli.py agent-check        # gxworks-agent 本地自检
python scripts/mitsubishi_mcp_cli.py agent-smoke        # 临时工程冒烟，有文件副作用
python scripts/mitsubishi_mcp_cli.py all                # 汇总，含 agent-smoke
```

- **退出码**：有效命令失败退出 3，参数错误退出 2。
- **输出**：stdout 只输出 JSON，stderr 单独保留错误尾部。
- **时限**：`gx3-read --timeout` 是握手与调用合计时限，退出收尾另有短暂等待。
- **枚举**：工具枚举支持分页合并去重。

## 四、安全规则（任何情况下不得绕过）

1. 工程只读：`gx3-read` 只调用六个白名单工具，写工具在启动服务前拒绝。
2. 指纹核验不是防写沙箱：SHA-256 / 大小 / `mtime_ns` 不一致即失败，不自动回滚，也不归因变化一定来自服务。
3. 不直接调用第三方服务的写工具；白名单只约束本 CLI，不约束客户端直接调用。
4. 不启动 GX Works UI、不连真机、不下载、不上传、不启停、不写值；需要时由用户确认并自行负责。
5. 报告必须如实给出 `pure_cli` / `file_side_effects` / `verification_layer`，不得因想要"通过"而改写观测值。

详细工具边界见 `references/tool-limitations.md`；治理与能力标签规则见 `references/ai-agent-governance.md`。

## 五、MCP 协议版本边界（2026-11-27 核实）

本包 CLI 是**自写的 MCP 客户端**，它说的是哪个版本的协议必须写清楚，否则连不上时会归错因。

- **本 CLI 走有状态路径**：`initialize`（`protocolVersion` = `2025-06-18`）→ `notifications/initialized` → 业务方法。版本号是常量 `MCP_PROTOCOL_VERSION`，不是散落在代码里的字面量。
- **MCP 2026-07-28（第 5 版）已改为无状态核心**：取消 `initialize` 握手、移除会话 ID 使每个请求独立、协议版本与客户端能力改由每个请求的 `_meta` 携带（`io.modelcontextprotocol/protocolVersion` 等），并引入版本化扩展框架。
- **本 CLI 未实现无状态路径**。原因不是偷懒：它指向的服务器（`gx3-mcp` 等）仍在 `2025-06-18` / `2025-11-25` 上，先支持新版没有实际收益。
- **故障识别**：若某天连到严格实现 `2026-07-28` 的服务器，`initialize` 会返回 `-32601 Method not found`。此时 CLI 的错误信息会直接附上"该服务器可能实现了无状态 MCP 2026-07-28 规范"，不用使用者自己去猜。
- **未验证**：本机没有 `2026-07-28` 的服务器样本，这条判断来自规范文本与错误码语义，**没有实跑过**。要接新版服务器，需要另写一条无状态请求路径，不能只改常量。
