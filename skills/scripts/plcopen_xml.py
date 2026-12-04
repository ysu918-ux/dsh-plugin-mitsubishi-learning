# -*- coding: utf-8 -*-
"""plcopen_xml.py — 解析 GX Works3 `ExportProjectXml` 的产物（纯文本，不加载 DLL）。

**先纠正一个容易误解的叫法**：这份 XML 是三菱自己的方言，**不是标准 PLCopen TC6 XML**。
标准 PLCopen 的梯形图正文用 `<contact>`/`<coil>`/`<block>` 描述元件与连线；
GX 导出的是指令清单，每条一个元素：

    <bodyMLD>
      <instruction step="0" content="LD X0" />
      <instruction step="2" content="MC N0 M0" />
      <instruction step="28" content="END" />
    </bodyMLD>

所以**通用的 PLCopen 工具读不了它**，只能按本模块的方式解析。

编码是 UTF-16（`FF FE` 开头），注释以 `;` 开头混在 `content` 里：
`ADPRW K1 H0F K0 K8 X0 M0;*写入从站`。

五个已实测的解析坑（前两个是 1.19.0 发现的，后三个是 1.21.0 全库 23 工程跑出来的）：

1. **`LD` 会被设备正则误读成 `L` 软元件**。`D` 是十六进制数字，
   `\\bL([0-9A-F]+)\\b` 能匹配 `LD`。必须先切掉助记符，只在操作数里找软元件。
2. **`P0`/`P1` 是指针标号，不是指令**。它们单独占一行，既不算指令也不算软元件。
3. **注释行以 `;` 开头**（`;[Title]主程序`），要先剥掉，否则指令条数虚高。
4. **XML 实体必须反转义**。比较指令在 XML 里是 `LD&gt; X0`、`AND&lt; X0`，
   不反转义会得到 `LD&gt`、`AND&lt` 这种假助记符（全库反查表里冒出过 5 个假项）。
5. **FB 工程里混着接口声明和中断标号**。`EN IN:BOOL`、`输入X IN:REAL` 是 FB
   的参数声明；`I2` 是中断指针标号。两者都不是指令，不剔除会污染功能指令集合。

判定成败**必须看文件内容，不能看返回码**：未转换的工程导出时返回 0，
但每个 POU 都是空的 `<bodyMLD />`。实测还遇到过 `hr=S_FALSE(1)` + `rc=0x1901`
但 `bodyMLD` 少于 POU 数——那种情况是**某个 POU 本身就没写指令**，
不是导出丢内容，但必须逐 POU 核对才能下结论。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

POU_NAME_PATTERN = re.compile(r"<pou\b[^>]*\bname=\"([^\"]*)\"")
# POU 接口/局部变量名。**这是「XML 丢了正文」时唯一还能用的对齐锚点**：
# 函数 POU 的梯形图用接口变量名当操作数（`[FUN启动1]`、`(FUN输出1)`），
# ASCII 侧能直接看到这些名字，XML 侧的 `<variable name="FUN启动1">` 也能读到。
# 1.27.0 实测 `三菱子程序调用-FUN` 里 `起保停` 的 `<bodyMLD />` 是空的，
# 但 MCP 能读出它的梯形图——正文在 XML 里丢了，名字没丢。
POU_VARIABLE_PATTERN = re.compile(r"<variable\b[^>]*\bname=\"([^\"]*)\"")
BODY_MLD_EMPTY_PATTERN = re.compile(r"<bodyMLD\s*/>")
BODY_MLD_OPEN_PATTERN = re.compile(r"<bodyMLD\b[^>]*>")
INSTRUCTION_PATTERN = re.compile(r"<instruction[^>]*\bcontent=\"([^\"]*)\"")
DEVICE_TOKEN_PATTERN = re.compile(
    r"\b(SM|SD|ZR|X|Y|M|L|B|F|S|V|Z|T|C|D|W|R)([0-9A-F]+)\b"
)

# 基本指令不算"功能指令"，与 golden 里 instructions 的口径对齐。
# 注意 FEND 不在此列——golden 把它算作功能指令，口径必须一致。
BASIC_MNEMONICS = {
    "LD", "LDI", "AND", "ANI", "OR", "ORI", "OUT", "SET", "RST", "PLS", "PLF",
    "MPS", "MRD", "MPP", "INV", "NOP", "END", "ANB", "ORB", "MEP", "MEF",
}
# 标号单独占一行，不是指令：
# - `P0`/`P1`… 指针标号（CALL 的目标）
# - `I0`/`I2`… 中断指针标号（后面通常跟 IRET）
# 实测踩过：不排除 `I2` 会让全库反查表里冒出一个假助记符。
# 注意 `INC`/`IRET`/`INT2FLT` 不会被误判——`N`、`R`、`T` 不是十六进制数字。
POINTER_LABEL_PATTERN = re.compile(r"(?:P|I)[0-9A-F]+")
# FB 接口声明混在指令表里：`EN IN:BOOL` / `输入X IN:REAL` / `ENO OUT:BOOL`。
# 形态是「名字 + 方向:类型」，不是指令，必须剔除，否则会污染功能指令集合
# （实测踩过：全库反查表里冒出 EN、ENO、输入X、输出Y 这种假助记符）。
FB_PARAM_PATTERN = re.compile(r"(?:IN|OUT|INOUT):[A-Za-z0-9_]+", re.I)


def read_text_guess(path: Path) -> tuple[str, str]:
    """按常见编码依次试读导出文件，返回 (编码名, 文本)。

    GX 的导出编码不固定：PLCopen XML 是 UTF-16，软元件清单是 UTF-8 with BOM。
    这里按"能解出来且没有替换符"来判，不做魔法猜测。全部失败时用 cp936 +
    replace 兜底，保证不抛异常。
    """
    raw = path.read_bytes()
    if not raw:
        return "empty", ""
    for encoding in ("utf-8-sig", "utf-16", "cp936", "cp932", "utf-8"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\ufffd" not in text:
            return encoding, text
    return "cp936", raw.decode("cp936", errors="replace")


def parse_plcopen_instructions(text: str) -> list[str]:
    """从 XML 里取出梯形图指令表（按出现顺序）。

    `content` 里可能带注释，形如 `ADPRW K1 H0F K0 K8 X0 M0;*写入从站`，
    分号后面的部分是注释，不参与助记符解析。

    **必须反转义 XML 实体**：比较指令在 XML 里是 `LD&gt; X0`、`AND&lt; X0`，
    不反转义会得到 `LD&gt`、`AND&lt` 这种假助记符（实测踩过，全库反查表里
    冒出 5 个假项）。
    """
    return [
        html.unescape(item).strip()
        for item in INSTRUCTION_PATTERN.findall(text)
        if item.strip()
    ]


def summarize_instructions(contents: list[str]) -> dict:
    """把指令表压成「功能指令集合 + 软元件出现次数」。

    软元件只从**操作数**里找，不从助记符里找（见模块文档的坑 1）。
    """
    mnemonics: set[str] = set()
    devices: dict[str, int] = {}
    count = 0
    for line in contents:
        head = line.split(";", 1)[0].strip()   # 分号后是注释
        if not head:
            continue
        parts = head.split(None, 1)
        mnemonic = parts[0]
        operands = parts[1] if len(parts) > 1 else ""
        if POINTER_LABEL_PATTERN.fullmatch(mnemonic):
            continue
        if FB_PARAM_PATTERN.fullmatch(operands.strip()):
            # FB 接口声明（`EN IN:BOOL`），不是梯形图指令
            continue
        count += 1
        mnemonics.add(mnemonic)
        for match in DEVICE_TOKEN_PATTERN.finditer(operands):
            prefix = match.group(1)
            devices[prefix] = devices.get(prefix, 0) + 1
    return {
        "count": count,
        "instructions": sorted(mnemonics),
        "functional": sorted(mnemonics - BASIC_MNEMONICS),
        "devices": dict(sorted(devices.items())),
    }


def parse_plcopen_pous(text: str) -> list[dict]:
    """按 POU 切分，每个 POU 给名字、类型、指令表、正文是否为空。

    **为什么必须按 POU 切**：`parse_plcopen_instructions` 是把全文的
    `<instruction>` 按出现顺序摊平。单 POU 工程这样够用，多 POU 工程就会把
    「三角函数」的 `DEDIV` 和「ProgPou」的 `OUT` 混成一条序列，跟 MCP 侧
    任何一个程序的序列都对不上——1.27.0 之前所有多 POU 工程都被判成
    「顺序不可对齐」而跳过，根因就在这里。

    切分靠 `<pou ` 标签的位置：一个 POU 的范围是它自己的 `<pou ...>` 到下一个
    `<pou ` 之前。**不能用 XML 解析器**——导出文件里混着三菱私有的 `<addData>`
    节点，标准解析器会当成未知元素；而且 1.2 MB 的文件用正则切片比建树快两个
    数量级，这个脚本要在 23 个工程上跑。

    实测的两种 `<pou>` 容器：
    - `<types><pous>` 里的 `pouType="function"`/`"functionBlock"`——FB/函数定义；
    - 程序本体也是 `<pou pouType="program">`，跟定义在同一层。
    两者都要收，否则 `ProgPou` 会漏掉。
    """
    pous: list[dict] = []
    starts = [m.start() for m in re.finditer(r"<pou\s", text)]
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(text)
        chunk = text[start:end]
        header = re.match(r"<pou\s[^>]*>", chunk)
        name_match = POU_NAME_PATTERN.match(chunk)
        type_match = re.search(r'pouType="([^"]*)"', header.group(0)) if header else None
        instructions = parse_plcopen_instructions(chunk)
        pous.append({
            "name": name_match.group(1) if name_match else "",
            "type": type_match.group(1) if type_match else "",
            "instructions": instructions,
            "empty": bool(BODY_MLD_EMPTY_PATTERN.search(chunk)),
            "variables": POU_VARIABLE_PATTERN.findall(chunk),
        })
    return pous


def summarize_plcopen_xml(text: str) -> dict:
    """统计 POU 数与梯形图正文状态。

    **这是判断导出是否真的成功的唯一可靠依据**：未转换的工程导出时
    返回码是 0，但每个 POU 都是空的 `<bodyMLD />`——静默失败。
    """
    pou_names = POU_NAME_PATTERN.findall(text)
    empty = len(BODY_MLD_EMPTY_PATTERN.findall(text))
    opened = len(BODY_MLD_OPEN_PATTERN.findall(text))
    return {
        "pou_count": len(pou_names),
        "pou_names": pou_names,
        "body_total": opened,
        "body_empty": empty,
        "body_filled": max(opened - empty, 0),
        "bytes": len(text.encode("utf-8")),
    }


def judge_plcopen_export(stats: dict) -> str:
    """把统计结果翻成一句人话结论。"""
    if stats["body_total"] == 0:
        return "XML 里没有任何 bodyMLD，可能不是 PLCopen 格式或导出失败"
    if stats["body_filled"] == 0:
        return (f"全部 {stats['body_total']} 个 bodyMLD 都是空的——"
                "工程处于**未转换**状态，需先 RebuildProject（会写文件）才能拿到梯形图")
    return (f"{stats['body_filled']}/{stats['body_total']} 个 bodyMLD 有内容，"
            "梯形图正文导出成功")
