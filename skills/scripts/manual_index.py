#!/usr/bin/env python3
"""查本机 e-Manual 手册库 —— 把「我记得手册上写过」换成「手册第几页原文」。

## 为什么要有这个脚本

技能里到处是「依据（官方手册与多个来源一致）」这种话。它的问题不是错，是
**没法核对**：读者不知道是哪本手册、哪一页，也没法判断写这话的人看的是原文
还是二手转述。而三菱的手册其实就在本机——

GX Works3 装的 e-Manual Viewer 会把手册正文下到本地：

```
C:/ProgramData/MELSOFT/e-Manual Viewer/e-Manual DataShare/e-Manual Database/database/e-Manual/
```

每个手册一个目录，每个手册三个库：

| 文件 | 表 | 内容 |
| --- | --- | --- |
| `{手册号}_{版本}-C.msql` | `TBL_CONTENT` | 正文，一页一行，`CNT_TEXT` 是整页 HTML |
| `{手册号}_{版本}-T.msql` | `TBL_TOCS` / `TBL_INDICES` | 目录与索引 |
| `{手册号}_{版本}-F.msql` | `TBL_FIND` | **段落级全文索引**，一段一行 |

**`.msql` 就是标准 SQLite 3**（文件头 `SQLite format 3\\0`），标准库 `sqlite3`
直接能开，不需要任何第三方依赖。本脚本一律 `mode=ro&immutable=1` 只读打开，
**不复制、不缓存、不改动**用户的手册库。

## 三条口径

1. **库在就用，不在就降级**。手册库是 GX Works3 装的，不是本技能自带的。
   换台机器没有这个目录时，本脚本报「本机没有手册库」并退出 3，**不假装查过**。
2. **检索是段落级的，不是全文**。`TBL_FIND` 一段一行，命中就是一段。跨段落
   的结论（「这一章都在讲 X」）本脚本给不了，只能给命中段。
3. **同一手册有多语言版本时优先中文**。`JY997D58901` 是中文指令篇、
   `JY997D55401` 是同内容的英文版；按 `mxml` 里的 `clcd` 挑，挑不到就按
   手册号排序取第一个，并在输出里带上语言，不混着用。

## 已知取不到的东西

- **公式图**。手册里「范围」列大量是 `<img class="fntimg">` 公式图，没有文本。
  这类单元格提取出来是空的，**不是「没有范围」，是「范围在图上」**。
- **符号类指令名**。比较/算术指令的助记符由 `<img>` 拼成（`LD` + `=`），
  `<h5>` 里拿不到完整名字。`--instr` 按名字查时这类指令查不到。
"""

from __future__ import annotations

import argparse
import html as H
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

#: 本脚本不依赖兄弟模块的**业务逻辑**，但版本号与 stdio 编码要取唯一副本：
#: 直接运行 `python scripts/manual_index.py` 时 `sys.path[0]` 就是本目录，
#: 被测试用 importlib 从别处加载时不是——所以显式插一次。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

#: `cli_fail` 在这里只为 `utf8_stdio()`：本脚本 `--list --json` 在 cp936 下
#: 曾 rc=1、stdout 0 字节（`'\\ub3c4'`），`--help` 也崩（`'\\u2194'`）。
#: 导入即生效，`--help` 走 argparse 也能活。
import cli_fail  # noqa: E402
import version_info  # noqa: E402

#: 版本号只有 `version_info.py` 一份（见该文件说明），这里不写字面量。
VERSION = version_info.VERSION

#: 手册库根目录。`e-Manual Viewer` 与 `e-Manual Browser2` 装的是同一批数据，
#: 只是查看器不同，两个位置都探一遍。
DEFAULT_ROOT = (
    "C:/ProgramData/MELSOFT/e-Manual Viewer/e-Manual DataShare/"
    "e-Manual Database/database/e-Manual"
)
ALT_ROOTS = (
    "C:/ProgramData/MELSOFT/e-Manual Browser2/e-Manual DataShare/"
    "e-Manual Database/database/e-Manual",
)

#: 退出码：沿用技能其余脚本的契约（`0` 正常 / `1` 有命中或没命中 / `2` 参数错 /
#: `3` 读不到手册库）。**没有 `4`**——`4` 全库的含义是「结果不可信」，而本脚本
#: 只查一本静态手册库，没有「跑的过程中东西被改了」这种情况。
#:
#: 1.125.0 之前这里有个 `EXIT_CHANGED = 4`，**定义了但一次都没用过**：`grep` 全包
#: 只有定义那一行。留着一个用不到的退出码比没有更坏——读代码的人会以为某条路径
#: 真的会退 4，于是去写「4 就重跑」的重试逻辑，而那条路根本不存在。
EXIT_OK, EXIT_THRESHOLD, EXIT_USAGE, EXIT_READ = 0, 1, 2, 3

_TAG = re.compile(r"<[^>]+>")
_H5 = re.compile(r"<h5[^>]*>(.*?)</h5>", re.S)
_H3 = re.compile(r"<h3[^>]*>(.*?)</h3>", re.S)
_TABLE = re.compile(r'<table class="Table1"[^>]*>(.*?)</table>', re.S)
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_TH = re.compile(r"<th[^>]*>(.*?)</th>", re.S)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_CELL = re.compile(r"<(td|th)([^>]*)>(.*?)</(?:td|th)>", re.S)
_SPAN = re.compile(r'(rowspan|colspan)="(\d+)"')
_MXML_MANUAL = re.compile(r"<manual\s+(.*?)/>", re.S)
#: `<category projseries="FX5CPU">` 与 `<item product=… series=… units=… model=… types=… />`。
#: **型号在 `<item>` 上，不在 `<manual>` 上**——`_parse_mxml` 原来读的是
#: `<manual types=…>`，而 `<manual>` 根本没有 `types` 属性，所以 97 本手册的
#: `models` 全是空串（`--list --json` 里那个字段从来没填过值）。
_MXML_ITEM = re.compile(r"<item\b([^>]*)/?>")
_MXML_CATEGORY = re.compile(r"<category\b([^>]*)/?>")
_ATTR = re.compile(r'(\w+)="([^"]*)"')
_ASTERISK_LI = re.compile(r'<li class="AsteriskList"[^>]*>(.*?)</li>', re.S)
_ASTERISK_ITEM = re.compile(r'<span class="AsteriskItem"[^>]*>(.*?)</span>', re.S)
_ASTERISK_MARK = re.compile(r"\*\d+")

#: 语言优先级：中文 > 英文 > 日文。
_LANG_RANK = {"zh-CN": 0, "zh": 0, "en": 1, "ja": 2}

#: 手册单元格里的**符号图**。手册大量用 `<img class="fntimg">` 表示符号而不是文本，
#: `alt` 是空的，只能靠文件名区分。全库实测只有这两种（415 张软元件矩阵里
#: `i21` 7728 次 / `iA` 5287 次，无第三种）：
#:
#: - `iA.gif` —— 软元件矩阵里的「○」（可用）。
#: - `i21.gif` —— 「—」。在矩阵里是「不可用」，在「范围」列是「无范围限制」，
#:   两处语义一致，都是「无」。
#:
#: 其余图片（`i13.gif` 56 次、`i3A5.gif` 5 次，都在「范围」列）是**公式图**，
#: 取不到文本，统一记成 `[图]`——**不是空，是取不到**。
_SYMBOLS = {"iA.gif": "○", "i21.gif": "—"}
_IMG_SRC = re.compile(r'<img[^>]*?src="[^"]*?/([^"/]+)"[^>]*>')
_MISSING_IMAGE = "[图]"

#: 特殊继电器/寄存器一览里「支持的CPU模块」列的符号。同页图例原文：
#: `•i8.gif：支持` / `•i9.gif：不支持`。
#:
#: **这两个图不能进 `_SYMBOLS`**：`i8`/`i9` 在正文里还被当项目符号用
#: （全库 21961 / 13011 次），一进全局表，正文里的圆点就全变成 `○`。所以
#: 只在解析这张表时局部换（`_grid(body, _SUPPORT_SYMBOLS)`）。
_SUPPORT_SYMBOLS = {"i8.gif": "○", "i9.gif": "×"}

#: 设备一览表里「编号列」的表头写法。同一个语义在中文手册里有五种写法：
#: `编号`（最常见）、`特殊继电器` / `特殊寄存器`（列头直接写软元件类别，
#: 如 `特殊寄存器 CH1、CH2、CH3、CH4`）、`特殊软元件`、`软元件`。
#:
#: **日/英版写 `番号` / `No.` / `特殊リレー` / `Special relay`，故意不收**：
#: 本机 FX5 手册的中/日/英三版（`JY997D58701-AA` / `JY997D54301-AA` /
#: `JY997D55401-AC`）同一张表逐行对应，收了只会把同一行印三遍。
_CODE_HEADS = ("编号", "特殊继电器", "特殊寄存器", "特殊软元件", "软元件")

#: 一个格子是否**只有编号**（单号 / 一串 / 一个区间 / 带位号）。
#: 用来区分「编号列」和「正文里顺带提到编号的列」——后者是长句子，匹配不上。
_CODE_CELL = re.compile(r"^S[MD][0-9]+([、,，～~]\s*S?[MD]?[0-9]+)*(的[位b][0-9]+)?$")

#: `devices()` 的页面级预筛。表头单元格精确匹配（`>软元件</`），不是全文搜
#: 「软元件」——后者命中 4933 页、要解析 27590 张表、3.4 秒；精确匹配只 1148 页。
_DEVICE_MARK = re.compile(
    r">(特殊继电器|特殊寄存器|特殊继电器/特殊寄存器|特殊软元件|软元件|"
    r"SM编号|SD编号|SM/SD编号)</")

#: 二道筛：表体里至少有一个「纯编号格」（`>SM400<`、`>SD1000～SD1999<`）。
#: 页面级预筛只说「这一页有那种表」，页面上别的表不该都去展开——实测 6479 张
#: 表里只有 743 张有这个格子，`_grid` 从 0.64 秒降到 0.22 秒，**解析出的行数
#: 一模一样**（5517）。比「只看表头两行」安全：表头前面多挂一行标题的也保得住。
_DEVICE_CODE_CELL = re.compile(r">\s*S[MD][0-9]")


def _code_columns(head):
    """表头 → 所有「编号列」的下标。

    只认「等于 `编号`」会漏掉两类真表：`编号 CH1、CH2`（带通道后缀）和
    `特殊寄存器 CH1、CH2、CH3、CH4`（列头直接写软元件类别，压根没有「编号」
    二字）。后者是 FX5 应用篇 `text/2C013.html` 那张 260 行的特殊寄存器表——
    整张表被当成「不是设备表」丢掉了。
    """
    out = []
    for i, h in enumerate(head):
        h = (h or "").strip()
        # 前缀（`特殊继电器`/`软元件`/`编号 CH1…`）与后缀（`SM编号`/`SD编号`/
        # `SM/SD编号`/`软元件编号`）**都要认**：`SM编号` 里「编号」在末尾，
        # 只判 `startswith` 会把它当成「没有编号列」，iQ-R 那批两列表照样丢。
        if h and (any(h.startswith(k) for k in _CODE_HEADS)
                  or h.endswith("编号")):
            out.append(i)
    return out


def _code_column(head):
    """表头 → 第一个编号列下标；没有返回 `None`。"""
    cols = _code_columns(head)
    return cols[0] if cols else None


def _code_only_columns(grid, start=1):
    """哪些列的数据格「过半是纯编号」→ 下标列表。

    **这是矩阵表的挡板**：`名称 ¦ 连接位置 ¦ 特殊继电器/特殊寄存器 ×4` 那种表
    一列功能名、四列通道，格子里全是 SM 编号，但它回答的是「某功能在某通道是
    哪个 SM」，不是「某个 SM 是什么」。这种表有 4 个编号列，逐号一览只有 1 个。
    """
    out = []
    for i in range(len(grid[0])):
        vals = [row[i].strip() for row in grid[start:]
                if i < len(row) and row[i].strip()]
        if len(vals) < 2:
            continue
        hit = sum(1 for v in vals if _CODE_CELL.match(v.upper().replace(" ", "")))
        if hit * 2 >= len(vals):
            out.append(i)
    return out


def _text(raw):
    """HTML 片段 → 单行文本。标签换成空格，实体解码，压空白。"""
    return re.sub(r"\s+", " ", H.unescape(_TAG.sub(" ", raw))).strip()


def _cell(raw, symbols=None):
    """单元格内容：**符号图换成可读字符**，其余标签照常去掉。

    「范围」列要么是 `—`（`i21.gif`，无范围限制）要么是公式图（记 `[图]`），
    软元件矩阵的勾选也全是图片。不换就只能得到空字符串，而空字符串会被读成
    「手册没规定」——那是错的，实测两本手册的范围列都是 0 格空值。

    `symbols` 换一套符号表：同一张 `i8.gif` 在正文里是项目符号、在
    「支持的CPU模块」列里是「支持」，语义由**用在哪**决定，不由图决定。
    """
    table = _SYMBOLS if symbols is None else symbols
    marked = _IMG_SRC.sub(lambda m: table.get(m.group(1), _MISSING_IMAGE), raw)
    return re.sub(r"\s+", " ", H.unescape(_TAG.sub(" ", marked))).strip()


def _footnotes(html):
    """`<ol class="Asterisk">` 脚注 → `{"*1": "使用F的情况下 请参阅 OUT F"}`。

    **矩阵勾了 `○` 不等于能用**：`SET` 的 `(d)` 矩阵在 `T、ST、C` 上都打了勾，
    脚注 `*2` 却写「不能使用T、ST、C」。只给矩阵不给脚注，`--instr SET` 会
    告诉用户「`T0` 可以」——这是错得最难看的一种：有值、有勾、看不出问题。

    脚注正文里的 `<img>`（多为 `i13.gif` 那种箭头）直接去掉，不换 `[图]`：
    一句「使用F的情况下 请参阅 OUT F」比「使用F的情况下[图]请参阅 OUT F」好读。
    """
    out = {}
    for li in _ASTERISK_LI.findall(html):
        match = _ASTERISK_ITEM.search(li)
        if not match:
            continue
        marker = _text(match.group(1))
        if not marker:
            continue
        body = _text(li.replace(match.group(0), " "))
        if body:
            out[marker] = body
    return out


def _marks(cell):
    """格子里附带的脚注标记：`○ *1` → `["*1"]`。"""
    return _ASTERISK_MARK.findall(cell or "")


#: 粘在**末尾**的脚注标记（`SM8046 *1`、`最新的固件更新信息(CPU) *2`）。
#: 只认末尾：`(CPU)` 里的括号不是标记，中间带星号的格子全库 0 个。
_TRAILING_MARK = re.compile(r"\s*\*\d+\s*$")


def _strip_mark(text):
    """去掉粘在末尾的脚注标记。

    ## 不去掉会漏查

    手册把 `*1` 印在编号格/名称格里（`SM8046 *1`、`SM8047 *1`、
    `SD8040～SD8047 *1` 三行；名称 126 行）。`--device SM8046` 拿 `SM8046`
    去比 `SM8046 *1` 比不上，回一句「本机 97 本手册里没有」——**假否定**。
    `--device-list SM804` 同样漏掉那三行。

    标记本身不会丢：脚注正文按 `_marks(整行)` 取，取的是**原始**格子，
    所以 `notes` 里仍然有 `*1`，打印时照样给。
    """
    return _TRAILING_MARK.sub("", text or "").strip()


def _norm_code(text):
    """`H2100` / `0x2100` / `2100h` / `2100` → `2100H`；不是代码就返回空串。

    手册写 `1080H`，用户可能敲 `1080`、`H1080`、`0x1080`、`1080h`。
    **统一成手册的写法再比**，否则「查不到」全是格式问题。
    """
    raw = (text or "").strip().upper().replace(" ", "")
    raw = re.sub(r"^0X", "", raw)
    raw = re.sub(r"^H", "", raw)
    raw = raw.rstrip("H")
    return (raw + "H") if re.fullmatch(r"[0-9A-F]{1,4}", raw) else ""


def _code_cell_hits(cell, want):
    """一格是否包含 `want`（已归一化）。

    一格可以是单个代码（`1080H`）、一串（`1080H、1090H`）或一个区间
    （`1821H～182CH`，一行覆盖 12 个轴）。**区间要按数值比，不能按字符串比**——
    字符串比的话 `1825H` 落在 `1821H～182CH` 里会被判成查不到。
    """
    for part in re.split(r"[、,，/／]", cell or ""):
        part = part.strip()
        if not part:
            continue
        bounds = re.split(r"[～~\-−]", part)
        if len(bounds) == 2:
            low, high = _norm_code(bounds[0]), _norm_code(bounds[1])
            if low and high and want:
                if int(low[:-1], 16) <= int(want[:-1], 16) <= int(high[:-1], 16):
                    return True
            continue
        if _norm_code(part) == want and want:
            return True
    return False


_PAGE_URL = re.compile(r"^text/[^/]+\.html$")


def _page_url_variants(url):
    """用户手里那串页号 → 库里真正的 `CNT_URL` 写法，按可能性排序。

    **两个表存的键格式不同**：`TBL_CONTENT.CNT_URL` 是 `text/15002.html`，
    `TBL_FIND.FND_HTML` 只有 `15002`。`--search` 印的是后者（短），
    `--device` 印的是前者——用户把屏幕上看到的直接喂给 `--page`，
    有一半会失败。这不是「查不到」，是**同一页的两种写法**。

    所以 `--page`/`--tables` 两种都收：先按原样试（`text/…` 直接命中），
    再补 `text/….html` 试一次。反过来的情况（给了 `text/x.html` 想查裸号）
    不存在——没人会自己加前缀。
    """
    raw = (url or "").strip().replace("\\", "/")
    if not raw:
        return []
    if _PAGE_URL.match(raw):
        return [raw]
    out = [raw]
    if not raw.endswith(".html"):
        out.append("text/%s.html" % raw)
    return out


_DEVICE_CODE = re.compile(r"^([A-Z]{2})(\d+)$")


def _norm_device(text):
    """`sm51` / `SM 51` / `ＳＭ51` → `("SM", 51)`；不像软元件编号就返回 `None`。

    **软元件编号是十进制不是十六进制**：`SM51` 是第五十二号，不是 `0x51`。
    这里只归一化成「两字母前缀 + 整数」，比的时候前缀要相等、数值按整数比。
    """
    raw = re.sub(r"[\s　]", "", (text or "")).upper()
    match = _DEVICE_CODE.match(raw)
    return (match.group(1), int(match.group(2))) if match else None


def _device_cell_hits(cell, want):
    """一格是否包含 `want`（已归一化）。

    一格可能是单号（`SM0`）、一串（`SM4984、SM4988、SM4992`）或一个区间
    （`SD1000～SD1999`）。**区间按数值比**：字符串比的话 `SD1500` 落在
    `SD1000～SD1999` 里会被判成查不到。全库 1150 行里 112 行是区间写法。
    """
    if not want:
        return False
    for part in re.split(r"[、,，/／]", cell or ""):
        part = part.strip()
        if not part:
            continue
        bounds = re.split(r"[～~]", part)
        if len(bounds) == 2:
            low, high = _norm_device(bounds[0]), _norm_device(bounds[1])
            if low and high and low[0] == high[0] == want[0] and low[1] <= want[1] <= high[1]:
                return True
            continue
        if _norm_device(part) == want:
            return True
    return False


def _span_of(cell, want, norm=None):
    """`want` 落在 `cell` 的哪个区间里 → 区间原文（`SD1220～SD1226`）；否则 `""`。

    ## 为什么要把「区间命中」单独说出来

    `--device SD1223` 命中的行，`code` 印出来是 `SD1220～SD1226`——**查询词
    一次都没出现在输出里**。用户得自己做减法才知道这一行回答的就是 `SD1223`，
    而这个推断依赖「`～` 表示闭区间、编号按十进制比」两条隐含规则。`--interrupt
    I100` 更明显：整行只印 `I50～I177`，连查的是哪个号都看不出来。

    所以命中要分两种：**exact**（`want` 逐字出现在格里，含多号格里的一员）
    与 **range**（靠数值落进段内）。后者要把区间原文带回去。

    ## 单号优先

    `SD1220～SD1226` 里的 `SD1220` 是逐字写着的，算 exact——段**端点**不需要
    任何推断。只有段内中间值才是推出来的，才标 range。
    """
    norm = norm or _norm_device
    if want is None or not cell:
        return ""
    parts = [p.strip() for p in re.split(r"[、,，/／]", cell) if p.strip()]
    # **两遍**：先判逐字，再判区间。写成一遍会先撞上区间——端点本来就在段内，
    # 于是 `SD1220～SD1226` 里的 `SD1220` 被报成「区间命中」。
    for part in parts:
        if len(re.split(r"[～~]", part)) == 1 and norm(part) == want:
            return ""  # 逐字列出的单号
    for part in parts:
        bounds = re.split(r"[～~]", part)
        if len(bounds) != 2:
            continue
        low, high = norm(bounds[0]), norm(bounds[1])
        if low is None or high is None:
            continue
        # 两种归一化形状：软元件是 `("SD", 1220)`（前缀要对上），
        # 中断指针是 `100`（没有前缀可对）。
        if isinstance(want, tuple):
            ok = low[0] == high[0] == want[0] and low[1] <= want[1] <= high[1]
        else:
            ok = low <= want <= high
        if not ok:
            continue
        if want == low or want == high:
            return ""  # 端点逐字写着，不需要推断
        return part
    return ""


_INTERRUPT_CODE = re.compile(r"^I(\d+)$")

#: 一个格子是否**只有中断指针编号**（单号 / 一串 / 一个或几个区间）。
#: 用来确认「这一列真的是编号列」——`中断指针编号` 这个表头在别处也可能出现，
#: 但格子里写的不会是纯编号。
_INTERRUPT_CELL = re.compile(r"^I\d+([、,，～~]\s*I?\d+)*$")


def _norm_interrupt(text):
    """`i2` / `I 2` / `I02` → `2`；不像中断指针就返回 `None`。

    **中断指针是一字母前缀 + 十进制**（`I2`），与软元件的两字母前缀（`SM51`）
    不同，所以不能复用 `_norm_device`——`I` 后面那串是十进制，也不是十六进制。
    """
    match = _INTERRUPT_CODE.match(re.sub(r"[\s　]", "", (text or "")).upper())
    return int(match.group(1)) if match else None


def _interrupt_cell_hits(cell, want):
    """一格是否包含 `want`（已归一化成整数）。

    一格可能是单号（`I0`）、一串（`I44、I45、I48`）或一个区间
    （`I50～I177`）。**区间按数值比**：`I100` 落在 `I50～I177` 里，
    字符串比会判成「不在」。FX5 与 iQ-R 的上界不同（`I177` vs `I1023`），
    所以区间必须真比，不能拿「以 I 开头」糊过去。
    """
    if want is None:
        return False
    for part in re.split(r"[、,，/／]", cell or ""):
        part = part.strip()
        if not part:
            continue
        bounds = re.split(r"[～~]", part)
        if len(bounds) == 2:
            low, high = _norm_interrupt(bounds[0]), _norm_interrupt(bounds[1])
            if low is not None and high is not None and low <= want <= high:
                return True
            continue
        if _norm_interrupt(part) == want:
            return True
    return False


#: 中断指针 → 「禁止中断」位（`SM`）。手册 `text/2B011.html` 里**只有三行**，
#: 粒度不对称，照抄容易以为「每一组都有」：
#:
#: - `SM8050`～`SM8055` → `I0`～`I5`（6 位对 6 个指针）
#: - `SM8059` → `I16`～`I23`（**1 位管 8 个指针**）
#: - `SM8056`～`SM8058` → `I28`～`I30`（3 位，**`I31` 没有禁止位**）
#:
#: 所以 `I6`～`I15` 与 `I31` **没有**单独的禁止位——想屏蔽只能靠 `DI` 或不让它触发。
#:
#: **这张表是 FX5（iQ-F）的，别往别的系列上套。** iQ-R 的
#: `SH081316CHN-S` 里既没有 `SM8050` 也没有 SM 一览表，它的中断允许/禁止走
#: `DI`/`EI` 与模块参数。以前这里不看手册来源，`--interrupt` 全表把
#: FX5 的 `SM8050` 贴到了 iQ-R 的 118 行上——**那是编的**。
_INTERRUPT_DISABLE = (
    (0, 5, "SM8050～SM8055"),
    (16, 23, "SM8059"),
    (28, 30, "SM8056～SM8058"),
)


def _is_fx5_family(series):
    """`series` 是 `<item @series>` 的列表；含 `iQ-F` 才算 FX5 家族。

    **不要拿 `meta["platform_series"]` 判**：`JY997D58701-AA`（iQ-F FX5 手册）
    的 `manual/@series` 写着 `MELSEC iQ-R_Series_SC`。
    """
    return any("iQ-F" in (s or "") for s in (series or []))


def _interrupt_disable(code, series=None):
    """`I16` → `SM8059`；`I6`、`I31` → `None`（手册没给单独的禁止位）。

    返回 `None` 有三种意思，**都不要写成「不存在」**：这一组手册没列禁止位
    （`I6`～`I15`、`I31`）、这个号不在 FX5 的四段里（`I24`）、或者这本手册
    根本不是 FX5 家族（iQ-R 没有这套 `SM` 编号）。

    传了 `series` 就按家族判：**不是 FX5 一律 `None`**——把 FX5 的
    `SM8050` 贴到 iQ-R 的行上是编造，不是「多给一点信息」。
    """
    if series is not None and not _is_fx5_family(series):
        return None
    digits = re.sub(r"^[Ii]", "", (code or "").strip())
    if not digits.isdigit():
        return None
    number = int(digits)
    for low, high, relay in _INTERRUPT_DISABLE:
        if low <= number <= high:
            return relay
    return None


# ---------------------------------------------------------------- 锁存范围

#: 锁存表的特征列。FX5 的「可锁存的软元件」表有 `锁存范围` 列（出厂默认值），
#: iQ-R/iQ-L/MX 的同名表**没有这一列**——只写「设置锁存范围」这个做法。
_LATCH_KIND = "可设置的锁存类型"
_LATCH_RANGE = "锁存范围"

#: 小标题（`■ FX5S CPU模块`）。机型归属只能从这里取：表本身不带机型列，
#: 同一页三张表的列结构完全一样，认错了会把 FX5S 的范围安到 FX5U 头上。
_HEADING = re.compile(r"<h[3-6][^>]*>(.*?)</h[3-6]>", re.S)

#: 软元件族前缀，**长的在前**：`ST15` 必须切成 `ST`+`15`，按短的先试会切成
#: `S`+`T15`（`T15` 不是数字，整条认不出）；`ZR` 排在 `Z` 前同理。
_LATCH_PREFIXES = ("ZR", "ER", "LC", "ST", "SM", "SD", "SB", "SW", "DY",
                   "X", "Y", "M", "L", "B", "F", "S", "T", "C", "D", "W", "R", "Z")

def _split_latch_code(text):
    """`M500` → `("M", 500)`；`M` → `("M", None)`；认不出 → `(None, None)`。"""
    text = re.sub(r"[\s　]", "", (text or "")).upper()
    if not text:
        return None, None
    for prefix in _LATCH_PREFIXES:
        if not text.startswith(prefix):
            continue
        rest = text[len(prefix):]
        if rest == "":
            return prefix, None
        if rest.isdigit():
            return prefix, int(rest)
    return None, None


def _latch_bounds(cell, prefix):
    """锁存范围格 → `(low, high)`；`[图]` / 空 / 前缀对不上 → `None`。

    **前缀必须与要查的族一致**：`C16～C199/LC20～LC63` 按 `/` 切开后靠位置配族，
    位置配错了就会拿 `LC` 的范围去判 `C`——两个编号空间完全无关，比不出来。
    """
    text = re.sub(r"[\s　]", "", cell or "")
    match = re.match(r"^([A-Z]{1,3})(\d+)[～~]([A-Z]{1,3})(\d+)$", text)
    if not match or match.group(1) != prefix:
        return None
    return int(match.group(2)), int(match.group(4))


#: 一格里的软元件族。**一格可能不止一族，有两种写法**：
#: `定时器(T)/累计定时器(ST)`（括号外按 `/` 分开、各带一个括号）与
#: `文件寄存器(R、ZR)`（一个括号里按 `、` 分开）。
#:
#: 旧正则 `[（(]([A-Z]{1,3})[)）]` 只认第一种：`(R、ZR)` 里那一串不是纯字母，
#: 整个匹配不上，于是 iQ-R / iQ-L / MX 七本手册的 `文件寄存器(R、ZR)` 行被
#: **静默丢掉**——`--latch ZR` 于是答「手册没给这一族」，而它就在表里。
_LATCH_PAREN = re.compile(r"[（(]([^（()）]*)[)）]")
_LATCH_FAMILY = re.compile(r"^[A-Z]{1,3}$")


def _latch_devices(cell):
    """一格 → 软元件族列表（按出现顺序、去重）。

    括号里的非软元件文字（`(将设置的点数部分全部锁存。)`）由 `_LATCH_FAMILY`
    挡掉；同一族在一格里出现两次只留一份。
    """
    out = []
    for group in _LATCH_PAREN.findall(cell or ""):
        for token in re.split(r"[、,，/／\s]+", group):
            token = token.strip()
            if token and _LATCH_FAMILY.match(token) and token not in out:
                out.append(token)
    return out


def _table_footnotes(raw, end):
    """一张表**自己的**脚注：表尾之后、下一张表之前的那一段。

    不能用页级 `_footnotes(raw)`：同一个标记在一页里可能出现两次。
    `SH081316CHN-S` 的 `text/1C000.html` 上 `*1` 有两个——第一个属于锁存表
    （「设置为『全部程序中使用通用的文件寄存器』时，所有点数将被登录为
    锁存(2) 的范围」），第二个属于后面「锁存间隔设置」那一节。页级字典按
    标记做键，**后者覆盖前者**，于是表上的 `*1` 被配上一句跟它无关的话。

    按位置切一段再解析，就只拿到这一张表自己的脚注。切到「下一张表」为止，
    不是切到下一个标题——脚注块在 `</table>` 之后、下一个 `<h*>` 之前。
    """
    nxt = len(raw)
    m = _TABLE.search(raw, end)
    if m:
        nxt = m.start()
    return _footnotes(raw[end:nxt])


def _latch_rows(grid, notes=None):
    """一张锁存表 → `[{device, devices, how, ranges, kind, notes}]`。

    `devices` 与 `ranges` **一一对应**：一格可能同时管两族，范围格用 `/` 分开
    （`C16～C199/LC20～LC63`、`[图]/ST0～ST15`）。段数与族数对不上时不硬配，
    整格发给每一族，由 `_latch_bounds` 判成「取不到」——硬配会张冠李戴。

    `notes` 是这张表自己的脚注（见 `_table_footnotes`）。**不能不带**：
    `文件寄存器(R、ZR)` 那行的 `*1` 写「所有点数将被登录为锁存(2) 的范围…
    指定的范围以外将被清零」，只看 `仅锁存(2)` 三个字会以为随便设。
    """
    if not grid:
        return []
    notes = notes or {}
    head = grid[0]
    if _LATCH_KIND not in head or "软元件" not in head or "指定方法" not in head:
        return []
    i_dev = head.index("软元件")
    i_how = head.index("指定方法")
    i_kind = head.index(_LATCH_KIND)
    i_rng = head.index(_LATCH_RANGE) if _LATCH_RANGE in head else None
    out = []
    for row in grid[1:]:
        if len(row) <= max(i_dev, i_how, i_kind):
            continue
        devices = _latch_devices(row[i_dev])
        if not devices:
            continue
        if i_rng is None:
            ranges = [None] * len(devices)
        else:
            parts = [p.strip() for p in (row[i_rng] or "").split("/")]
            if len(parts) == len(devices):
                ranges = parts
            elif len(parts) == 1:
                ranges = parts * len(devices)
            else:
                ranges = [row[i_rng]] * len(devices)
        # 这一行自己引用的脚注：标记可能挂在「软元件」格（`链接寄存器(W) *1`）、
        # 「指定方法」格，也可能挂在「锁存类型」格（`仅锁存(2) *1`）。
        marks = []
        for i in (i_dev, i_how, i_kind, i_rng):
            if i is None:
                continue
            for mark in _marks(row[i]):
                if mark not in marks:
                    marks.append(mark)
        out.append({"device": row[i_dev], "devices": devices, "how": row[i_how],
                    "ranges": ranges, "kind": row[i_kind],
                    "notes": [(m, notes[m]) for m in marks if m in notes]})
    return out


def _latch_model(section):
    """`■ FX5S CPU模块` → `FX5S`；不是机型小标题 → `""`。"""
    text = re.sub(r"^[■□\s　]+", "", section or "").strip()
    text = re.sub(r"\s*CPU\s*模块$", "", text).strip()
    # 「可锁存的软元件」这种节标题不是机型；靠「锁存」二字挡掉，别猜。
    if not text or "锁存" in text:
        return ""
    return text


#: 整表里「这张表根本没有这一行」。**与 `[图]` 是两件事**：前者手册没给这个
#: 机型的这一族范围，后者给了但印成图。两者都取不到数值，都不等于「不锁存」；
#: 合成一个记号就又会犯「拿缺省当否定证据」的老毛病。
_LATCH_ABSENT = "—"

#: 小标题认不出机型时的列名。别写成「未知」——那是「不知道」，而这里的事实是
#: 「这张表前面没有机型小标题」。
_LATCH_NO_MODEL = "（未标机型）"


def _display_width(text):
    """终端显示宽度：中日韩全角算 2 列。

    `len()` 数的是码位，`M384～M1999` 里那个 `～` 占两列却只算一个——整表要
    并排比较，按 `len()` 对齐会一列一列地歪过去。
    """
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1
               for ch in (text or ""))


def _pad_display(text, width):
    return (text or "") + " " * max(0, width - _display_width(text))


def _latch_matrix(scanned):
    """`[{book, table, model}]` → `(columns, families)`。

    `columns` 每项 `{manual, title, model, page, cells}`，**同一机型不合并**：
    同一机型在不同版本的手册里各有一张表，按机型去重会把两张表叠成一列，
    谁覆盖谁就说不清了——两本书给的数不一样时，人得能看见是两个来源。

    `families` 按**手册行序**首次出现的顺序排，不按字母排：用户拿着终端输出
    回翻手册时，行序对得上才核得快（手册是 M / L / B / F / S / T,ST / C,LC /
    D / W / R / ER，字母序会把 `ER` 顶到最前面）。
    """
    columns, families, index = [], [], {}
    for item in scanned:
        model = item["model"] or _LATCH_NO_MODEL
        key = (item["book"].key, model)
        column = index.get(key)
        if column is None:
            column = {"manual": item["book"].key, "title": item["book"].title,
                      "model": model, "page": item["table"]["page"], "cells": {}}
            index[key] = column
            columns.append(column)
        for row in item["table"]["rows"]:
            for family, cell in zip(row["devices"], row["ranges"]):
                if family not in families:
                    families.append(family)
                bounds = _latch_bounds(cell, family)
                column["cells"][family] = {
                    "range": cell or "",
                    "kind": row["kind"],
                    "low": bounds[0] if bounds else None,
                    "high": bounds[1] if bounds else None,
                    # `[图]` 与「认不出」在这里是同一种事实：**没数值**。
                    "status": "range" if bounds else "unknown",
                }
    return columns, families


def _latch_kind_column(columns, family):
    """这一族的「锁存类型」跨机型是否一致 → `(显示文字, 是否一致)`。

    实测三个 FX5 机型在每一族上都一致，但不拿实测当契约：手册换版后某一族
    改了类型，合成一列就会替手册撒谎，所以不一致时如实说「各机型不同」。
    """
    kinds = []
    for column in columns:
        cell = column["cells"].get(family)
        if cell and cell["kind"] not in kinds:
            kinds.append(cell["kind"])
    if len(kinds) == 1:
        return kinds[0], True
    return "（各机型不同）", False


def _print_latch_matrix(columns, families):
    """按「族 × 机型」并排打印。**并排是整表模式的全部意义**：三张表的族集合
    不一样（FX5U 多 `W`/`R` 两行），单族查询结构上永远看不出「这一行只在某些
    机型里有」。"""
    head = ["软元件"] + [c["model"] for c in columns] + ["锁存类型"]
    body, mixed = [], []
    for family in families:
        line = [family]
        for column in columns:
            cell = column["cells"].get(family)
            line.append(cell["range"] if cell else _LATCH_ABSENT)
        text, same = _latch_kind_column(columns, family)
        line.append(text)
        if not same:
            mixed.append(family)
        body.append(line)
    widths = [max(_display_width(row[i]) for row in [head] + body)
              for i in range(len(head))]
    for row in [head] + body:
        print("  " + "  ".join(_pad_display(text, width)
                              for text, width in zip(row, widths)).rstrip())
    for family in mixed:
        parts = []
        for column in columns:
            cell = column["cells"].get(family)
            if cell:
                parts.append("%s=%s" % (column["model"], cell["kind"]))
        print("  %s 的锁存类型按机型：%s" % (family, "；".join(parts)))
    return mixed


def _print_latch_method(rows):
    """「只写设置方法」的那几张表里，这一族怎么写的。

    同一份内容常在多本手册里重复（iQ-R 四本的行逐字相同），按
    `(device, kind, how)` 合并、把出处并列——否则同一句话印七遍。
    """
    order, index = [], {}
    for row in rows:
        sig = (row["device"], row["kind"], row["how"])
        if sig in index:
            index[sig]["manuals"].append(row["manual"])
            continue
        index[sig] = {"manuals": [row["manual"]], "row": row}
        order.append(sig)
    for sig in order:
        item = index[sig]
        row = item["row"]
        print("  %-24s %-16s %s" % (row["device"], row["kind"], row["how"]))
        for mark, text in row.get("notes") or []:
            print("    %s %s" % (mark, text))
        if len(item["manuals"]) > 1:
            print("    出自 %d 本手册：%s"
                  % (len(item["manuals"]), "、".join(item["manuals"])))


def _latch_method_families(method):
    """「只写设置方法」的几张表里，哪些族可锁存、按锁存类型分组。

    返回 `[(kind, [族…])]`，保持首次出现的顺序。多本手册的行逐字相同时
    合并统计——`iQ-R` 四本印的是同一张表，按本累加只会把同一个族数四遍。
    """
    order, groups = [], {}
    for item in method:
        for row in item["table"]["rows"]:
            for dev in row["devices"]:
                kind = row["kind"]
                if kind not in groups:
                    groups[kind] = []
                    order.append(kind)
                if dev not in groups[kind]:
                    groups[kind].append(dev)
    return [(kind, groups[kind]) for kind in order]


def _latch_method_series(method):
    names = []
    for item in method:
        for name in (item["book"].meta.get("series") or []):
            if name not in names:
                names.append(name)
    return names


def _latch_whole(scanned, without, method, args):
    """整表模式：`--latch` 不给值 → 「机型 × 软元件族」并排。

    退出码口径与单点模式一致：**「手册没给默认值」是答案，不是错误**（退 0，
    因为 iQ-R/iQ-L/MX 那 7 本确实只写设置方法）；一本锁存表都没找到才算
    没答案（退 1）。口径不一致的话，同一件事在两种问法下会给出两种退出码。
    """
    columns, families = _latch_matrix(scanned)
    families_kind = _latch_method_families(method)
    outcome = "table" if columns else ("method" if method else "nothing")
    if args.json:
        payload = {"query": "", "whole": True, "outcome": outcome,
                   "count": len(columns), "families": families,
                   "columns": [{"manual": c["manual"], "title": c["title"],
                                "model": c["model"], "page": c["page"],
                                "cells": c["cells"]} for c in columns],
                   "method_families": [{"kind": kind, "families": fams}
                                       for kind, fams in families_kind],
                   "no_default_range": without}
        _emit(payload, True)
        return EXIT_OK if outcome in ("table", "method") else EXIT_THRESHOLD
    if outcome == "nothing":
        return _fail(args.json, "这几本手册里没有「可锁存的软元件」表。",
                     EXIT_THRESHOLD)

    def _method_block():
        if not method:
            return
        series = _latch_method_series(method)
        print("只写设置方法、**没有出厂默认范围**的 %d 张表（%s）："
              % (len(method), "、".join(series) or "系列未登记"))
        for kind, fams in families_kind:
            print("  可锁存的族（%s）：%s" % (kind, "、".join(fams)))
        print("  —— 这几本只规定「怎么设」，范围由工程参数决定，"
              "要逐字原文用 `--latch <族> --series <系列>`。")

    if outcome == "method":
        print("整表 ｜ 这几本手册**没有出厂默认范围表**，但列了「可锁存的软元件」")
        for item in without:
            print("  %s（%s）｜ %s"
                  % (item["manual"], item["title"], item["page"]))
        print()
        _method_block()
        return EXIT_OK
    print("出厂默认锁存范围 ｜ 整表（%d 张表）" % len(columns))
    done = set()
    for column in columns:
        key = (column["manual"], column["page"])
        if key not in done:
            done.add(key)
            print("  手册 %s（%s）｜ %s"
                  % (column["manual"], column["title"], column["page"]))
    print()
    _print_latch_matrix(columns, families)
    print()
    print("  `%s` = 这张表没有这一行（**不等于「不锁存」**，也不等于"
          "该机型没有这个族——`08003` 软元件表里 FX5S 是有 `W`/`R` 的）"
          % _LATCH_ABSENT)
    print("  `[图]` = 手册这一格印成图，取不到数值（同样**不是「不锁存」**）")
    print()
    print("**出厂默认 ≠ 本工程**：锁存范围在「参数 → 软元件设置」里可改，"
          "本工具读不到工程的这项设置。")
    if method:
        print()
        _method_block()
    return EXIT_OK


# ---------------------------------------------------------------- 使用范围

#: 使用范围表的特征列。FX5 的「软元件(高速)设置」表有**两个** `使用范围` 列
#: （FX5S/FX5U/FX5UC 一列、FX5UJ 一列），iQ-R/iQ-L/MX 只有一列且不带机型。
_SCOPE_HEAD = "使用范围"

#: 进制表的特征列。**只有 FX5 手册有这张表**（`text/06000.html`「4.1 软元件一览」），
#: iQ-R/iQ-L/MX 全都没有——所以那几本的「在不在范围内」判不了，只能给原文。
_SCOPE_RADIX = "标记"

#: 范围格 → `(符号, 低位, 高位)`。四种写法都要收：
#: `M0～M7999`（常规）、`X00～X2FFF`（起点前导零）、`SA\X0～SA\X2FFF *1`（符号带
#: `SA\` 前缀 + 脚注）、`SW～SW9A61FF`（**手册原文下界就只写符号**，按 `SW0` 比，
#: 但输出里要标成推断）。
_SCOPE_FOOTNOTE = re.compile(r"\s*\*[\d,]+\s*$")
_SCOPE_SIDE = re.compile(r"^([A-Za-z\\]+)([0-9A-F]+)$")

#: 十六进制数字集。范围格里的编号可能是十六进制，所以 `A`–`F` 也算数字。
_HEX_DIGITS = frozenset("0123456789ABCDEF")

#: 纯符号、不带数字（`SW`）。手册把 `SW0～…` 写成 `SW～…` 时下界就长这样。
_SCOPE_BARE = re.compile(r"^[A-Za-z\\]+$")


def _scope_side(part, prefixes):
    """范围的一侧 → `(族, 数字串)`；数字串为空表示手册写作裸符号（`SW`）。

    **不能只靠 `^([A-Za-z\\\\]+)([0-9A-F]+)$`**：前缀 `[A-Za-z\\\\]+` 是贪婪的，
    `BD69FFF` 会被切成 `BD` + `69FFF`，而 `BD` 不是软元件族——这一格于是判成
    「取不到」。**只要十六进制数值以 `A`–`F` 开头就必然踩到**：

    | 原文 | 贪婪切法 | 正确切法 |
    |---|---|---|
    | `BD69FFF` | `BD` + `69FFF` | `B` + `D69FFF` |
    | `SBD69FFF` | `SBD` + `69FFF` | `SB` + `D69FFF` |
    | `WD69FF` | `WD` + `69FF` | `W` + `D69FF` |
    | `SWD69FF` | `SWD` + `69FF` | `SW` + `D69FF` |

    iQ-L 一本手册就 4 行（`text/28001.html`）。改法：拿**这张表 `符号` 列里真实
    出现的族**做前缀候选、长的先试，切完还要验「剩下的全是十六进制数字」。
    候选都试不通才退回老正则——那时表里没有这个族，贪不贪婪都无所谓。
    """
    for prefix in prefixes:
        if part == prefix:
            return prefix, ""
        if part.startswith(prefix):
            rest = part[len(prefix):]
            if rest and all(ch in _HEX_DIGITS for ch in rest):
                return prefix, rest
    match = _SCOPE_SIDE.match(part)
    if match:
        return match.group(1), match.group(2)
    return None, None


def _scope_cell(cell, symbols=()):
    """范围格 → `(低位, 高位)`；取不到 → `None`。

    **不猜进制**：`X2FFF` 里的 `F` 只能是十六进制，但 `X1777` 全数字，是八进制
    还是十进制说不准。这里只把两端的数字**原样**取出来，进制由调用方按手册的
    进制表决定；没有进制表就不做比较。

    `symbols` 是这张表 `符号` 列里出现过的族，用来正确切分前缀（见 `_scope_side`）。

    **下界写成裸符号时按 `0` 比**（`SW～SW9A61FF`）：同一本手册的另一页
    （`text/28005.html`）就写作 `SW0～SW5A49FF`，两种写法指的是同一个范围。
    这是**手册写法**的证据，不是「设备编号都从 0 起」的推断——后者虽然也对，
    但拿它当判据就是拿常识当证据。上界写裸符号（`SW～SW`）没有意义，仍判成
    取不到，不当 0。
    """
    text = _SCOPE_FOOTNOTE.sub("", (cell or "").strip())
    text = re.sub(r"[\s　]", "", text)
    parts = re.split(r"[～~]", text)
    if len(parts) != 2:
        return None
    prefixes = sorted({s for s in symbols if s}, key=len, reverse=True)
    low = _scope_side(parts[0], prefixes)
    high = _scope_side(parts[1], prefixes)
    # 下界是**裸符号**（`SW～SW9A61FF`）：不靠 `symbols` 也能认——下界全是字母、
    # 且与上界的族同名，就是手册把 `SW0` 写成了 `SW`。这样单测里不必先造符号表。
    if low[0] is None and _SCOPE_BARE.match(parts[0]) and high[0] == parts[0]:
        low = (parts[0], "")
    if not low[0] or not high[0] or low[0] != high[0]:
        return None
    if not high[1]:
        return None
    return low[1] or "0", high[1]


def _scope_bare_low(cell, symbols=()):
    """下界是不是写成了裸符号（`SW～SW9A61FF`）→ 那个符号；否则 `""`。

    只用来在输出里说一句「手册把下界写成 `SW`，按 `SW0` 比」——推断要标出来，
    不能让读者以为手册真写了 `SW0`。

    判法与 `_scope_cell` 里那一段**必须一致**（裸符号 + 与上界同族 + 整格能解析），
    否则会出现「按 `SW0` 比了但不说」或「说了却其实没比」。
    """
    text = _SCOPE_FOOTNOTE.sub("", (cell or "").strip())
    text = re.sub(r"[\s　]", "", text)
    parts = re.split(r"[～~]", text)
    if len(parts) != 2 or not _SCOPE_BARE.match(parts[0]):
        return ""
    return parts[0] if _scope_cell(cell, symbols) is not None else ""


def _head_has(head, needle):
    """表头里有没有某一列（**按子串**）。

    别写 `needle in head`：`head` 是 list，`in` 比的是**元素相等**。iQ-R 的表头
    是 `使用范围 *1`（带脚注），`"使用范围" in head` 是 `False`——那 5 张表会
    被静默跳过，而 `--range` 只会少答几本，不报错。这类「少答了但看着正常」的
    缺陷最难发现，所以判列一律走这个函数。
    """
    return any(needle in (text or "") for text in head)


def _scope_symbol(text):
    """符号列 → 归一后的族名：`C(触点：CS…)` → `C`、`x` → `X`、`SA\\X` → `SA\\X`。

    进制表的符号列会带解释（`T(触点：TS，线圈：TC，当前值：TN)`）——取括号前
    那一段才是符号。

    **`SA\\` 不剥**：安全 CPU 的 `SA\\D` 与普通 `D` 是两个编号空间，剥了就变成
    「问普通 `D1000` 却给出安全软元件的 `SA\\D0～SA\\D39935`」——数字差两个量级，
    用户没法从输出里看出串了。要查安全软元件就写 `--range SA\\D1000`。
    """
    return re.split(r"[（(]", re.sub(r"[\s　]", "", text or "").upper())[0]


def _radix_rows(grid):
    """`符号 + 标记` 表 → `{符号: 进制}`；不是这种表就返回 `{}`。

    只认 `8进制数` / `10进制数` / `16进制数` 这种写法（`^(\\d+)\\s*进制`）。
    **判列与取列都走子串**：判列用 `_head_has()`（表头可能带 `*1`）、取列用
    `next(… if "符号" in text)`。判列放宽、取列用 `head.index("符号")` 精确的话，
    表头一写成 `符号 *1` 就是「判列通过、取列 ValueError」——同一件事两套口径。
    """
    if len(grid) < 2 or not grid[0]:
        return {}
    head = grid[0]
    if not _head_has(head, "符号") or not _head_has(head, _SCOPE_RADIX):
        return {}
    radix_cols = [i for i, text in enumerate(head) if _SCOPE_RADIX in text]
    i_sym = next((i for i, text in enumerate(head) if "符号" in text), None)
    if not radix_cols or i_sym is None:
        return {}
    i_radix = radix_cols[-1]
    out = {}
    for row in grid[1:]:
        if len(row) <= max(i_sym, i_radix):
            continue
        match = re.match(r"^(\d+)\s*进制", row[i_radix] or "")
        symbol = _scope_symbol(row[i_sym])
        if not match or not symbol:
            continue
        out.setdefault(symbol, int(match.group(1)))
    return out


def _scope_model(text):
    """`FX5S/FX5U/FX5UC CPU模块` → `FX5S/FX5U/FX5UC`；不是机型 → `""`。

    与 `_latch_model` 分开写：那张表的小标题是 `■ FX5S CPU模块`（带 `■`），
    这张表的机型在**表头第二行**（不带 `■`），而且这里没有「锁存」二字可当路标。
    """
    text = re.sub(r"\s*CPU\s*模块$", "", (text or "").strip())
    return text if re.match(r"^[A-Za-z0-9/\-]+$", text) else ""


def _split_scope_code(text):
    """`D1000` → `("D", "1000")`；`D` → `("D", None)`；认不出 → `(None, None)`。

    **不转 int**：`X1777` 是八进制 1023、当十进制是 1777——差 754 个点。
    进制得先查手册（`06000` 那张「符号→进制」表），查到之前保持字符串。
    """
    text = re.sub(r"[\s　]", "", (text or "")).upper()
    match = re.match(r"^([A-Za-z\\]+)([0-9A-F]*)$", text)
    if not match:
        return None, None
    return _scope_symbol(match.group(1)), (match.group(2) or None)


def _scope_twins(rows):
    """同表内「十六进制上限 = 十进制上限」的族 → `{十进制族: 十六进制族}`。

    **这是手册内部的交叉校验**，不是猜的：位软元件与字软元件共用同一块存储器
    容量，手册把同一个数用两种写法印出来——

    | 手册 | 十六进制印 | 十进制印 | 两者数值 |
    |---|---|---|---|
    | `SH081316CHN-S` `text/1A001.html` | `B0～B9A61FFF` | `M0～M161882111` | 都是 161,882,111 |
    | 同上 | `W0～W9A61FF` | `D0～D10117631` | 都是 10,117,631 |
    | `JY997D58701-AA` `text/08003.html` | `B0～B7FFF` | `M0～M32767` | 都是 32,767 |

    所以 `M` 必是十进制：若它也按十六进制读，上限就是 5,931,557,137，与共享
    同一块容量的 `B` 差 36 倍。**只有数值真相等才算**，不相等就是没有证据。
    """
    hexes = [(row["symbol"], row["high"]) for row in rows
             if row["high"] and any(ch in "ABCDEF" for ch in row["high"])]
    out = {}
    for row in rows:
        high = row["high"]
        if not high or any(ch in "ABCDEF" for ch in high):
            continue
        for symbol, hex_high in hexes:
            try:
                if int(hex_high, 16) == int(high, 10):
                    out.setdefault(row["symbol"], symbol)
                    break
            except ValueError:
                continue
    return out


def _scope_radix(symbol, bounds, table, twin=None):
    """这一族的进制 → `(进制, 依据)`；判不了 → `(None, None)`。

    依据三种，**都不许猜**：

    | 依据 | 含义 | 结论强度 |
    |---|---|---|
    | `manual` | 手册「符号→进制」表明写着（只有 FX5 有这张表） | 确认 |
    | `hex_letter` | 范围原文含 `A`–`F`（`X0～X2FFF`）——那些字符只可能是十六进制 | 推断 |
    | `same_table_twin` | 同一张表里有个十六进制族的上限与它**数值相等**（`B9A61FFF` ↔ `M161882111`） | 推断 |
    | `None` | 全数字 + 没有以上任一依据 | 判不了 |

    `hex_letter` 是**逻辑必然**：`X2FFF` 里的 `F` 不可能是十进制或八进制的数字。
    但反过来不成立——全数字既可能是十进制也可能是八进制（FX5 的 `X0～X1777` 就是
    八进制），所以全数字只能靠 `twin` 或手册明写。
    """
    if symbol in table:
        return table[symbol]["radix"], "manual"
    if bounds and any(re.search(r"[A-F]", side or "") for side in bounds):
        return 16, "hex_letter"
    if twin:
        return 10, "same_table_twin"
    return None, None


def _scope_verdict(bounds, digits, radix):
    """`(低位, 高位)` + 用户给的数字串 + 进制 → `(结论, 用户值, 低位值, 高位值)`。

    结论四种，**「号里含非法数字」必须单独一档**：`X1999` 在八进制里根本不存在
    （只有 `0`–`7`），用户十有八九是把八进制当十进制写了。把它和「超出范围」
    混成一句，就答非所问——`X1999` 不是「太大」，是「不存在这个号」。
    """
    if bounds is None or digits is None or radix is None:
        return None, None, None, None
    try:
        want, low, high = (int(digits, radix),
                           int(bounds[0], radix), int(bounds[1], radix))
    except ValueError:
        return "bad_digit", None, None, None
    return ("in" if low <= want <= high else "out"), want, low, high


_RADIX_DIGITS = {2: "01", 8: "01234567", 10: "0123456789",
                 16: "0123456789ABCDEF"}


def _range_verdict_text(row, digits):
    """一行结论 → 人话。`digits` 是用户给的原始数字串（`--range D` 时为 `None`）。

    非十进制的族**必须把换算写出来**：同一个 `X1777` 在 FX5 是八进制 1023、
    在 iQ-R 是十六进制 6007——两行都印「在范围内」的话，用户会以为它们是同一个
    号。数字一样、意思不一样，是这一整个功能最容易骗人的地方。
    """
    if digits is None:
        return ""      # 只问了族，没问号——不该多嘴
    status = row["status"]
    if status == "in":
        if row["radix"] == 10:
            return "在范围内（十进制 %d）" % row["value"]
        return "在范围内（`%s` 按 %d 进制 = 十进制 %d）" % (
            digits, row["radix"], row["value"])
    if status == "out":
        over = row["value"] > row["high_num"]
        head = "**超出范围**（%s 十进制 %d" % (
            "上限" if over else "下限",
            row["high_num"] if over else row["low_num"])
        if row["radix"] != 10:
            head += "；`%s` 按 %d 进制 = 十进制 %d" % (
                digits, row["radix"], row["value"])
        return head + "）"
    if status == "bad_digit":
        allowed = _RADIX_DIGITS.get(row["radix"], "?")
        bad = "".join(sorted({ch for ch in digits if ch not in allowed}))
        return ("**`%s` 不是合法的 %d 进制编号**：%d 进制只有 `%s`，"
                "`%s` 不在其中——十有八九是把 %d 进制当十进制写了"
                % (digits, row["radix"], row["radix"],
                   "/".join(allowed), bad, row["radix"]))
    if row["radix"] is None:
        return "判不了（这本手册没给 `%s` 的进制）" % row["symbol"]
    return ""


def _range_radix_note(hits, symbol, digits):
    """整段的进制说明。只管**依据**与**分歧**。

    「判不了」那句话不在这里说——调用方已经按「有能判的 / 全判不了」两种情况
    各说了一遍，这里再说就是第二遍。
    """
    bases = {row["radix_basis"] for row in hits}
    radixes = {row["radix"] for row in hits if row["radix"] is not None}
    lines = []
    if "manual" in bases:
        page = ""
        for row in hits:
            if row["radix_basis"] == "manual":
                page = row["manual"]
                break
        lines.append("`%s` 的进制是**手册明写的**（`%s` `text/06000.html`「4.1 软元件一览」"
                     "的「标记」列），不是从编号猜的。" % (symbol, page))
    if "hex_letter" in bases:
        lines.append("`%s` 的范围里出现了 `A`–`F`（如 `X0～X2FFF`）——那些字符只可能是"
                     "十六进制，所以按 16 进制判（**推断**，不是手册明写）。" % symbol)
    if "same_table_twin" in bases:
        twin = ""
        for row in hits:
            if row["radix_basis"] == "same_table_twin":
                twin = row["manual"]
                break
        lines.append("`%s` 按十进制判，依据是**同一张表里有个十六进制族的上限与它数值相等**"
                     "（如 `B0～B9A61FFF` ↔ `M0～M161882111`，都是 161,882,111）——"
                     "位软元件与字软元件共用同一块容量，手册把同一个数用两种写法印了出来。"
                     "**推断**，不是手册明写。" % symbol)
        if twin:
            lines[-1] += "（依据见 `%s`）" % twin
    if len(radixes) > 1:
        lines.append("**注意：这一族在不同手册里进制不同**（%s）——"
                     "同一个 `%s` 在不同进制下是完全不同的两个号，别把一本书的结论搬到另一本。"
                     % ("、".join("%d 进制" % r for r in sorted(radixes)),
                        (symbol + (digits or ""))))
    if digits and len(radixes) == 1:
        radix = sorted(radixes)[0]
        if radix != 10:
            try:
                lines.append("`%s` 按 %d 进制读 = 十进制 **%d**。"
                             % (digits, radix, int(digits, radix)))
            except ValueError:
                pass
    return "\n".join(lines) if lines else ""


def _device_prefix_hits(cell, prefix):
    """一格是否以 `prefix` 开头（用于「列一族」：`SM800` → `SM8000`～`SM8015`）。

    按格里的**每一个编号**分别判，不拿整格文本比：一格可能是
    `SM4984、SM4988、SM4992、SM4996`，整格 `startswith("SM4988")` 是假，
    但用户要的正是那一行。区间 `SD1000～SD1999` 取两端——`SD1000` 命中，
    `SD1500` 不命中（中间的值没有单独成行，列出来也只能看到区间写法）。
    """
    want = re.sub(r"[\s　]", "", (prefix or "")).upper()
    if not want:
        return False
    for part in re.split(r"[、,，/／]", cell or ""):
        for token in re.split(r"[～~]", part):
            token = re.sub(r"[\s　]", "", token).upper()
            if token and token.startswith(want):
                return True
    return False


def _root():
    """找到本机的手册库根目录；都没有返回 `None`。"""
    override = os.environ.get("MITSUBISHI_MANUAL_ROOT")
    for cand in ((override,) if override else ()) + (DEFAULT_ROOT,) + ALT_ROOTS:
        path = Path(cand)
        if path.is_dir():
            return path
    return None


def _open_msql(path):
    """只读打开一个 `.msql`。`immutable=1` 让 SQLite 不加锁、不建日志。"""
    uri = path.as_uri() + "?mode=ro&immutable=1"
    return sqlite3.connect(uri, uri=True)


def _split_multi(value):
    """`"FX5S,FX5UJ,FX5U"` → `["FX5S", "FX5UJ", "FX5U"]`；空串 → `[]`。

    这些字段都可能是**逗号并列**的（`projseries` 最多见过 6 个系列），
    当标量处理会把 6 个挤成一串、前缀匹配全部失效。
    """
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _parse_mxml(path):
    """`{手册号}_{版本}.mxml` → 元数据字典。

    ## `series` 有两个，别拿错

    `<manual series="MELSEC iQ-R_Series_SC">` 是 **e-Manual 平台**的系列，
    和产品无关——`JY997D58701-AA`（**iQ-F FX5 用户手册**）的 `manual/@series`
    也写着 `MELSEC iQ-R_Series_SC`。拿它判型号会把 FX5 判成 iQ-R。

    产品系列在 `<item series="MELSEC iQ-F">` 上。两者都留着，键名分开：
    `platform_series`（平台，别用来判型号）与 `series`（产品系列）。
    """
    try:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    match = _MXML_MANUAL.search(raw)
    if not match:
        return None
    attrs = dict(_ATTR.findall(match.group(1)))
    items = [dict(_ATTR.findall(m.group(1))) for m in _MXML_ITEM.finditer(raw)]
    categories = [dict(_ATTR.findall(m.group(1)))
                  for m in _MXML_CATEGORY.finditer(raw)]

    def _union(key, source):
        out = []
        for entry in source:
            for value in _split_multi(entry.get(key)):
                if value not in out:
                    out.append(value)
        return out

    return {
        "manual": attrs.get("manual") or "",
        "version": attrs.get("version") or "",
        "title": attrs.get("title") or "",
        "book": attrs.get("book") or "",
        "language": attrs.get("clcd") or attrs.get("language") or "",
        # 产品系列（`MELSEC iQ-F` / `MELSEC iQ-R` / `MELSEC-Q` …），一本可能跨多个。
        "series": _union("series", items),
        # 具体型号（`FX5S,FX5UJ,FX5U,FX5UC` / `R00CPU,…`）。**在 `<item>` 上**。
        "models": _union("types", items),
        # 工程系列（`FX5CPU` / `RCPU` / `LHCPU` …），粗一档，可并列。
        "projseries": _union("projseries", categories),
        # 平台系列：**不是产品系列**，别用来判型号。
        "platform_series": attrs.get("series") or "",
        # 兼容旧字段：以前这里读 `<manual types>`，永远是空串。
        "models_text": ",".join(_union("types", items)),
    }


def _register_table(grid, notes):
    """iQ-R / iQ-L / MX 形状的特殊寄存器表 → 行；不是这种表返回 `None`。

    ## 和 FX5 那张表是**两套结构**，不能套用同一套列位置

    FX5（`JY997D58701-AA`）：

    ```
    编号 | 名称 | 内容 | 支持的CPU模块 ×N | R/W
    ```

    iQ-R（`SH081316CHN-S` 附5「特殊寄存器一览」）：

    ```
    编号 | 名称 | 内容 | 详细内容 | 设置侧(设置时间) | CPU
    ```

    三处**语义不同、不能互换**：

    - **没有 `R/W`**，只有 `设置侧`：`S(发生出错时)` = 系统写、`U` = 用户写、
      `U/S` = 双方都能写。**不要把它翻译成 `R`/`R/W`**——「谁能写」和
      「你读还是写」不是一回事，硬映射会在 `U/S` 上给出错答案。原样给。
    - **`CPU` 列是 CPU 类别不是型号**：`ALL`、`Rn`、`RnP`、`RnPSF`
      （普通 / 过程 / SIL2 过程）。跟 FX5 的 `FX5UJ`/`FX5U` 那种具体型号
      不是同一个粒度，**不要塞进 `support` 当型号用**。
    - **多一列 `详细内容`**：FX5 没有。有些表的 `内容` 只是名称的重复
      （`最新自诊断出错代码`），真正的说明在 `详细内容` 里。

    ## 只认单 `编号` 列的表

    还有一类表把**轴**横过来放：`编号|编号|编号|编号|名称|内容`，第 2 行才是
    `1|2|3|4|名称|内容`（FX5 指令篇 `text/0C05A.html` 的定位软元件表）。
    那种表的编号不在同一列里，本函数**不收**——`devices()` 也不解析。
    它们的编号在 FX5 应用篇的型号列表里都有，所以 `--device` 仍查得到。
    """
    if len(grid) < 2 or len(grid[0]) < 5:
        return None
    head = grid[0]
    at_code = [i for i, h in enumerate(head) if "编号" in h]
    if len(at_code) != 1:
        return None
    at_code = at_code[0]
    at_name = next((i for i, h in enumerate(head) if "名称" in h), None)
    at_body = next((i for i, h in enumerate(head) if h.strip() == "内容"), None)
    if at_name is None or at_body is None:
        return None
    # FX5 那张表由 `_device_table` 负责；这里只收没有型号列的那套结构。
    if any("支持的CPU模块" in h for h in head):
        return None
    at_detail = next((i for i, h in enumerate(head) if "详细内容" in h), None)
    at_setter = next((i for i, h in enumerate(head) if "设置侧" in h), None)
    at_cpu = next((i for i, h in enumerate(head) if h.strip() == "CPU"), None)
    if at_setter is None and at_detail is None:
        return None
    out = []
    for row in grid[1:]:
        if at_code >= len(row) or not row[at_code].strip():
            continue
        # 先剥掉末尾脚注标记再判「像不像编号」——`SM8046 *1` 那种格子
        # 不剥就会被正则挡掉，整行静默丢失。
        code = _strip_mark(row[at_code])
        # 只收真的像编号的格子——这张表的「编号」列里也会混进 `项目`/`说明`
        # 这类图例行（页首那张解释列含义的小表）。
        if not re.fullmatch(r"S[MD][0-9A-Z～、,，]*", code.upper()):
            continue
        used = set(_marks(" ".join(row)) + _marks(" ".join(head)))
        out.append({
            "code": _strip_mark(code),
            "name": _strip_mark(row[at_name] if at_name < len(row) else ""),
            "content": row[at_body] if at_body < len(row) else "",
            "detail": row[at_detail] if at_detail is not None and at_detail < len(row) else "",
            "setter": row[at_setter] if at_setter is not None and at_setter < len(row) else "",
            "cpu": row[at_cpu] if at_cpu is not None and at_cpu < len(row) else "",
            # FX5 那套字段留空，让两种行有同一个形状。
            "support": {},
            "rw": "",
            "notes": {k: v for k, v in notes.items() if k in used},
            "shape": "register",
        })
    return out or None


def _device_table(grid, notes):
    """一张已展开的网格 → 特殊继电器/寄存器行；不是这种表就返回 `None`。

    ## 表头是两层的

    第 0 行是分组（`编号` / `名称` / `内容` / `支持的CPU模块`×N / `R/W`），
    第 1 行才是具体型号（`FX5S` / `FX5UJ` / `FX5U/ FX5UC`）。也有只印一层
    的表，所以按「哪一行含 `FX5` 就是型号行」定位，**不写死下标**。

    型号列会多印（`默认`、`连接顺序`），`编号` 列的表头会带通道限定
    （`编号 CH1、CH2、CH3、CH4`、`编号 通道1～通道4`）——都按列**语义**找
    位置，不按列号。全库实测表头有 7 列与 8 列两种，写死列号会整表错位。
    """
    if len(grid) < 3 or len(grid[0]) < 5:
        return None
    head_at = next((i for i, row in enumerate(grid[:3])
                    if any("FX5" in cell for cell in row)), None)
    if head_at is None:
        return None
    head = grid[head_at]
    at_code = _code_column(head)
    at_name = next((i for i, h in enumerate(head) if "名称" in h), None)
    at_body = next((i for i, h in enumerate(head) if "内容" in h), None)
    at_rw = next((i for i, h in enumerate(head) if h.strip() == "R/W"), None)
    at_model = [i for i, h in enumerate(head) if "FX5" in h]
    if None in (at_code, at_name, at_body, at_rw) or not at_model:
        return None
    out = []
    for row in grid[head_at + 1:]:
        if at_code >= len(row) or not row[at_code].strip():
            continue
        support = {}
        for i in at_model:
            if i >= len(row):
                continue
            # 表头 `FX5U/ FX5UC *1` 的 `*1` 是脚注标记，不是型号名的一部分；
            # 同一行的支持格里也常带这个标记（`○ *1`），所以标记不会丢。
            model = re.sub(r"\s*\*\d+$", "", head[i]).strip()
            support[model] = row[i].strip()
        # 只带这一行/这一列表头里真引用到的脚注，别把整页的脚注都塞进来。
        used = set(_marks(" ".join(row)) + _marks(" ".join(head)))
        out.append({
            "code": _strip_mark(row[at_code].strip()),
            "name": _strip_mark(row[at_name] if at_name < len(row) else ""),
            "content": row[at_body] if at_body < len(row) else "",
            "support": support,
            "rw": row[at_rw].strip() if at_rw < len(row) else "",
            "notes": {k: v for k, v in notes.items() if k in used},
            "shape": "fx5",
            # iQ-R 那套字段留空，让两种行有同一个形状。
            "detail": "",
            "setter": "",
            "cpu": "",
        })
    return out


def _device_brief_table(grid, notes):
    """最小形状的设备表 → 行；不是这种表返回 `None`。

    ## 为什么还要第三种形状

    `_device_table`（FX5）要 `内容` + `R/W` + 型号列，`_register_table`（iQ-R）
    要 `内容` + `设置侧`/`详细内容`。可手册里还有一大批表**只有编号和名称**
    （`SM编号 ¦ 名称`、`特殊继电器 ¦ 名称`），或者**只有编号和内容**
    （`特殊继电器/特殊寄存器 ¦ 内容`）。这两类以前整张表被丢掉，`--device`
    对它们一律答「没有这一行」。

    实测漏掉的是逐号一览表，不是零碎提示：iQ-R 的时钟继电器（`SM400` 始终 ON、
    `SD412` 1 秒计数器）、SFC 相关继电器（`SM315`～`SM322`）、存储器复制
    （`SM1653`～`SM1655`）都只印在这种两列表里。

    ## 两个挡板

    - **编号列必须唯一**（`_code_only_columns` 长度 1）。矩阵表
      `名称 ¦ 连接位置 ¦ 特殊继电器/特殊寄存器 ×4` 有 4 个编号列，格子里全是
      SM 编号，但它回答的是「某功能在某通道是哪个 SM」，不是「某个 SM 是什么」，
      收了会把 628 行塞成一堆语义不对的行。
    - **必须有名称或内容列**。`特殊继电器 ¦ 功能 ¦ HCMOV/DHCMOV指令对应 ×2`
      这类支持矩阵没有名称也没有内容，照样不收。

    `标签名` 也算名称列：iQ-R 定位功能那张表（`分类 ¦ 软元件 ¦ 标签名 ¦ 内容`）
    印的是结构化文本里真正要敲的标签（`LHCPU.stSM.bAfter_RUN1_Scan_ON`）。
    """
    for head_at in (0, 1):
        if head_at >= len(grid) - 1:
            continue
        head = grid[head_at]
        # 便宜的两条先做：绝大多数表既没有名称列也没有内容列，不该为它们
        # 去跑 `_code_only_columns`（那是 列数 × 行数 的循环）。
        at_name = next((i for i, h in enumerate(head)
                        if "名称" in h or "标签名" in h), None)
        at_body = next((i for i, h in enumerate(head) if h.strip() == "内容"), None)
        if at_name is None and at_body is None:
            continue
        at_code = _code_column(head)
        if at_code is None:
            continue
        if len(_code_only_columns(grid, head_at + 1)) != 1:
            continue
        out = []
        for row in grid[head_at + 1:]:
            if at_code >= len(row):
                continue
            code = row[at_code].strip()
            if not _CODE_CELL.match(code.upper().replace(" ", "")):
                continue
            used = set(_marks(" ".join(row)) + _marks(" ".join(head)))
            out.append({
                "code": code,
                "name": _strip_mark(row[at_name]) if at_name is not None
                        and at_name < len(row) else "",
                "content": row[at_body] if at_body is not None
                           and at_body < len(row) else "",
                "support": {},
                "rw": "",
                "notes": {k: v for k, v in notes.items() if k in used},
                "shape": "brief",
                "detail": "",
                "setter": "",
                "cpu": "",
            })
        if len(out) >= 2:
            return out
    return None


class Catalog:
    """一本手册：`-C` 正文库 + `-T` 目录库 + `-F` 检索库。"""

    def __init__(self, meta, base):
        self.meta = meta
        self.base = base
        # 文件名用下划线（`JY997D54301_AA-C.msql`），`mxml` 里用 `-` 拼展示名。
        self.stem = "%s_%s" % (meta["manual"], meta["version"])
        self.key = "%s-%s" % (meta["manual"], meta["version"])
        self._con = {}

    @property
    def title(self):
        book = self.meta["book"]
        return "%s %s" % (self.meta["title"], book) if book else self.meta["title"]

    def _db(self, suffix):
        if suffix in self._con:
            return self._con[suffix]
        path = self.base / ("%s-%s.msql" % (self.stem, suffix))
        if not path.is_file():
            self._con[suffix] = None
            return None
        try:
            con = _open_msql(path)
        except sqlite3.Error:
            self._con[suffix] = None
            return None
        self._con[suffix] = con
        return con

    def close(self):
        for con in self._con.values():
            if con is not None:
                con.close()
        self._con.clear()

    # ---- 元信息 ----

    def counts(self):
        """各库的计数。**库不存在给 `None`**，与「库在但是空」区分开。

        ## `C` 是「页数」，不是「行数」——这两个数必须分开

        `TBL_CONTENT` 是**资源表**：每个 HTML 页一行，但每张图片、每个 CSS、
        每个 `.gxr` 也各占一行。`count(*)` 数出来的是资源行，把它当页数报出去
        会把一本 34 页的手册说成「页 144」。

        本机 97 本实测：总行 47,355 / `text/html` 14,107 / 图片 32,605 /
        css 194 / gxr 410 / txt 39 —— 全库口径差 3.4 倍。

        所以 `C` 只数 `text/html`；总行数另给 `C_rows`。两个字段各说各的，
        **不许拿一个顶替另一个**（历史 bug：`count(*)` 冒充页数）。
        """
        out = {}
        for suffix, table in (("C", "TBL_CONTENT"), ("T", "TBL_TOCS"), ("F", "TBL_FIND")):
            con = self._db(suffix)
            if con is None:
                out[suffix] = None
                out[suffix + "_rows"] = None
                continue
            try:
                out[suffix + "_rows"] = con.execute(
                    "select count(*) from %s" % table).fetchone()[0]
            except sqlite3.Error:
                out[suffix + "_rows"] = None
            if table != "TBL_CONTENT":
                # 目录表/检索表一行就是一个条目，行数就是它自己的口径。
                out[suffix] = out[suffix + "_rows"]
                continue
            try:
                out[suffix] = con.execute(
                    "select count(*) from TBL_CONTENT "
                    "where CNT_TYPE='text/html'").fetchone()[0]
            except sqlite3.Error:
                out[suffix] = None
        return out

    def toc(self, limit=None):
        con = self._db("T")
        if con is None:
            return []
        sql = "select TOC_LEVEL, TOC_TEXT, TOC_MURL from TBL_TOCS order by TOC_ID"
        rows = con.execute(sql).fetchall()
        return [{"level": lv, "text": tx, "url": url} for lv, tx, url in rows][:limit]

    # ---- 检索 ----

    def search(self, keyword, limit=20):
        """在段落级索引里搜。返回 `[{url, head, text}]`。"""
        return self.search_multi([keyword], limit)[0].get(keyword, [])

    def search_multi(self, keywords, limit=20, keep=None):
        """一次扫表搜多个词。返回 `({词: [命中…]}, {词: 全库段数}, {词: [谓词命中…]})`。

        ## 为什么要多词一次扫

        词形变体（`出错`/`错误`）要同时查两份。分两次调用就是把 2–4 万行的
        `like` 做两遍（全库实测 0.42s → 0.84s）。一个 `or` 扫一遍就够。

        ## 为什么还要「全库段数」

        `--search` 的 `--limit` 会截断命中列表，而「另一批有多少段」这个提示
        不能用截断后的长度算——那会把 863 段说成 20 段。所以计数单独数一遍，
        与 `limit` 无关。

        ## `keep`：不受 `limit` 限制的第二条收集线

        `--search` 要在命中里挑出「特殊继电器/寄存器名称行」再指路给
        `--device`。这件事**不能只在前 `limit` 段里挑**：`出错代码` 全库 3785
        段、其中 132 段是名称行，但**前 20 段里一个都没有**——只挑显示的部分
        就会得出「没有」，而它们确实在。

        所以给一个谓词 `keep(text) -> 真值`，凡通过的段另外收一份进第三个
        返回值，与 `limit` 无关。**成本几乎为零**：`like` 已经扫过全表、数据
        都在内存里，多跑一次正则不增加 I/O（实测 `出错代码` 0.25s → 0.15s，
        反而更快——因为省掉了「只取前 20 段就停」的反复调用）。
        """
        keywords = [k for k in keywords if k]
        if not keywords:
            return {}, {}, {}
        con = self._db("F")
        if con is None:
            return ({kw: [] for kw in keywords}, {kw: 0 for kw in keywords},
                    {kw: [] for kw in keywords})
        # `like` 而非 FTS：`TBL_FIND` 没有 FTS 虚拟表，而段落数在 2–4 万量级，
        # 全表 like 一次几十毫秒，不值得为它建索引（建了还要写库，破坏只读）。
        where = " or ".join("FND_TEXT like ?" for _ in keywords)
        rows = con.execute(
            "select FND_HTML, FND_HEAD, FND_TEXT from TBL_FIND where %s "
            "order by FND_ID" % where,
            ["%" + kw + "%" for kw in keywords]).fetchall()
        hits = {kw: [] for kw in keywords}
        counts = {kw: 0 for kw in keywords}
        kept = {kw: [] for kw in keywords}
        # 同一页里逐字相同的段只留一次。**不合并的话 `--limit` 配额会被吃光**：
        # `--search 指令符号` 全库 20 段命中里有 20 段来自同一本手册、只覆盖 3 个
        # 页面（01000 五段、05000 五段、05001 九段），因为一页里有好几张子表、
        # 每张表的表头行一模一样。用户看到 20 行「指令符号 处理内容 参阅目标」，
        # 别的书的命中一条都挤不进来。
        # 只去 `hits`（显示用的那条线），不动 `counts`（段数）和 `kept`（名称行
        # 通道）——那两个数有自己的语义，改了就说不清「全库多少段」。
        seen = {kw: set() for kw in keywords}
        for u, h, t in rows:
            raw = t or ""
            for kw in keywords:
                if kw not in raw:
                    continue
                counts[kw] += 1
                # 前 `limit` 段已经够了、又没有谓词要跑，就不必再造一遍文本。
                if len(hits[kw]) >= limit and keep is None:
                    continue
                text = raw.replace("<>", " ").strip()
                if len(hits[kw]) < limit:
                    ident = (u, h, text)
                    if ident not in seen[kw]:
                        seen[kw].add(ident)
                        hits[kw].append({"url": u, "head": h, "text": text})
                if keep is not None and keep(text):
                    kept[kw].append({"url": u, "head": h, "text": text})
        return hits, counts, kept

    def has_page(self, url):
        """这一页在不在。**只问存在性，不解析 HTML**。

        `page()` 要把整页 HTML 过一遍正则；而「这一页在哪几本手册里都有」
        只需要 `select 1 … limit 1`。97 本全扫实测 107 ms（几乎全是打开
        sqlite 文件的时间），而 `page()` 全扫要 540 ms。
        """
        con = self._db("C")
        if con is None:
            return False
        try:
            return con.execute(
                "select 1 from TBL_CONTENT where CNT_URL=? limit 1", (url,)
            ).fetchone() is not None
        except sqlite3.Error:
            return False

    def page(self, url):
        """取一页正文：`{url, title, text, headings}`。"""
        con = self._db("C")
        if con is None:
            return None
        row = con.execute(
            "select CNT_TEXT from TBL_CONTENT where CNT_URL=?", (url,)).fetchone()
        if not row or not row[0]:
            return None
        raw = row[0]
        body = re.sub(r"<[^>]+>", "\n", raw)
        body = H.unescape(body)
        body = re.sub(r"[ \t]+", " ", body)
        body = re.sub(r"\n\s*\n+", "\n", body).strip()
        return {
            "url": url,
            "title": _text((re.search(r"<title>(.*?)</title>", raw, re.S) or [None, ""])[1]),
            "headings": [_text(m) for m in _H3.findall(raw)],
            "text": body,
        }

    def overview(self):
        """指令一览表 → `[{page, symbol, content, target}]`。

        手册每章开头都有一张「指令符号 / 处理内容 / 参阅目标」表（表头三种写法：
        `参阅目标` / `参阅章节` / `参照目标`），一行一条指令，给一句话说明和
        **指向详细节的节名**。这是**唯一一张不靠助记符索引也能查到指令的表**——
        `+`、`-`、`=` 这些纯符号指令只有这里能查到（`<h5>` 里符号是图片，
        `_mnemonics` 认不出）。

        表头按位置找、不写死列号：有的表多一列「能否使用」，有的把「指令符号」
        写成「指令符号(梯形图、FBD/LD)」。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            # 便宜的前置过滤：这张表的表头一定含「指令符号」，没有这一列就不用
            # 解析表格。**这是本模块最值钱的一行**——`_grid()` 要跑 12 个正则
            # 把每张表拆成格子，而全库 14107 页里只有一小部分有这张表。
            # 实测 5.51s → 0.49s（11 倍），6579 行结果完全一致。
            # `devices()` / `error_codes()` 早就有同款过滤，这里一直漏着。
            if not raw or "指令符号" not in raw:
                continue
            for body in _TABLE.findall(raw):
                grid = _grid(body)
                if len(grid) < 2 or not grid[0]:
                    continue
                head = grid[0]
                # 指令符号**不一定是第一列**：`SH082228CHN-C`（iQ-L 模块专用指令篇）
                # `text/03003.html` 的表头是 `对象站 / 指令符号 / 处理内容 / 参阅章节`
                # ——前面多一列「对象站」，于是 `"指令符号" not in head[0]` 把这张
                # 18 行的表整张丢掉，`--instr G.RIRD` 在那本手册上答「没有以它分节
                # 的指令」。同 `interrupts()` 的 `code = row[0]` 是同一个坑。
                at_symbol = next((i for i, h in enumerate(head) if "指令符号" in h), None)
                if at_symbol is None:
                    continue
                try:
                    at_content = next(i for i, h in enumerate(head) if "处理内容" in h)
                    at_target = next(i for i, h in enumerate(head)
                                     if "参阅" in h or "参照" in h)
                except StopIteration:
                    continue
                for row in grid[1:]:
                    symbol = row[at_symbol] if at_symbol < len(row) else ""
                    if not symbol:
                        continue
                    out.append({
                        "page": url,
                        "symbol": symbol,
                        "content": row[at_content] if at_content < len(row) else "",
                        "target": row[at_target] if at_target < len(row) else "",
                    })
        return out

    def error_codes(self, want=None):
        """错误代码一览 → `[{code, name, cause, fix, page}]`。

        收**两种形状的主表**：

        | 形状 | 表头 | 例 |
        |---|---|---|
        | 四列 | `出错代码 / 出错名称 / 异常内容和原因 / 处理方法` | FX5 应用篇 `2D005` |
        | 三列 | `错误代码 / 异常内容和原因 / 处理方法` | 结束代码一览 `C000H～DFFFH` |

        三列那张**没有名称列**，名称折进了「异常内容和原因」。按「必须有名称列」
        筛会把它们整张丢掉——`SH082635CHN-E 6B005`（258 行）、`SH082642CHN-D
        61004`（241 行）、`SH082170CHN-H 2D003`（123 行）、`SH081322CHN-V 1800B`
        （108 行）、`SH082172CHN-C 1800B`（106 行）全在里面，`--error C051`
        因此只答得出一张图。

        手册里还有大量两列的**页内小表**（`出错代码(SD0) / 内容`），那是「本 FB
        可能出这些错」的提示，不是一览表——收进来只会让 `--error 1080` 返回
        几十条重复。所以**没有名称列时按行数收**：实测这类表的行数是
        258/241/123/108/106，下一档直接掉到 21，**5 倍断档**，阈值取 50 落在
        空档里。这是「阈值要落在数据空档里」，不是贴着某个样本拍的。

        表头写法很不统一（`出错代码` / `错误代码` / `出错代码(SD0)` /
        `出错代码（16进制）`），所以按列**语义**找位置，不按列号。

        `want` 给了就只回命中的行（含区间命中：`1821H～182CH` 覆盖 12 个轴）。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            # 便宜的前置过滤：主表一定带「处理方法」，没有这一列就不用解析表格。
            if not raw or "处理方法" not in raw:
                continue
            for body in _TABLE.findall(raw):
                grid = _grid(body)
                if len(grid) < 3 or not grid[0]:
                    continue
                head = grid[0]
                if not any("出错代码" in h or "错误代码" in h for h in head[:2]):
                    continue
                at_name = next((i for i, h in enumerate(head) if "名称" in h), None)
                at_cause = next((i for i, h in enumerate(head)
                                 if "原因" in h or "内容" in h), None)
                at_fix = next((i for i, h in enumerate(head) if "处理方法" in h), None)
                if at_cause is None or at_fix is None:
                    continue
                data = [row for row in grid[1:] if row and row[0].strip()]
                if at_name is None:
                    if len(data) < _ERROR_MAIN_MIN_ROWS:
                        continue
                elif len(head) < 4 or len(grid) < 5:
                    continue
                for row in data:
                    if want and not _code_cell_hits(row[0], want):
                        continue
                    out.append({
                        "code": row[0].strip(),
                        "name": _strip_fig_alt(row[at_name] if at_name is not None
                                               and at_name < len(row) else ""),
                        "cause": _strip_fig_alt(row[at_cause] if at_cause < len(row) else ""),
                        "fix": _strip_fig_alt(row[at_fix] if at_fix < len(row) else ""),
                        "page": url,
                    })
        return out

    def devices(self, want=None, name=None, prefix=None):
        """特殊继电器 `SM` / 特殊寄存器 `SD` 一览 → `[{code, name, content,
        support, rw, page, notes}]`。

        `prefix` 给了就只回编号以它开头的行（`SM800` → `SM8000`～`SM8015`）。
        「时钟继电器有哪几个、分别是多少周期」这种问题，单号查答不了——
        `SM8013` 只能告诉你它自己是 1s。

        这张表回答的是「`SM51` 是什么、FX5UJ 支不支持、能不能写」——
        `--search` 只能给「哪一页提到过 `SM51`」，给不了这三件事。

        ## 支持/不支持是图片

        `i8.gif` = 支持、`i9.gif` = 不支持（同页图例原文「•[图]：支持
        •[图]：不支持」）。这两个图在正文里还被当项目符号用（全库
        21961 / 13011 次），所以只在解析这张表时局部换符号，不进 `_SYMBOLS`。

        支持格常带脚注（`○ *1`），脚注本身可能是**推翻性**的——
        `text/2C011.html` 的 `*1` 写「仅轴1～轴3支持。」，只给矩阵会得出
        「轴4 也支持」。脚注跟着行一起返回。

        表结构有三种（依次尝试，命中即止）：

        | `shape` | 表头 | 能答什么 |
        |---|---|---|
        | `fx5` | 编号 / 名称 / 内容 / **支持的CPU模块 ×N** / R/W | 支不支持、能不能写 |
        | `register` | 编号 / 名称 / 内容 / 详细内容 / **设置侧** / CPU | 谁写、CPU 类别 |
        | `brief` | 编号 / 名称（或 内容） | 只有「是什么」，**没有**支持与读写 |

        `brief` 不是「缺列当否定」：那张表本来就没印支持矩阵，`support`/`rw`
        留空表示「表里没有这一列」。见 `_device_brief_table`。

        `want` 给了就按编号回（含区间命中），`name` 给了就按名称子串回。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            # 便宜的前置过滤：两种表结构各有一个标志列，都没有就不用解析。
            # 以前只看「支持的CPU模块」（FX5 独有），iQ-R 的「设置侧」页
            # 整片被跳过——全库 4775 行里只能看到 1097 行。
            # 现在还要认「编号列的表头本身」：`SM编号 ¦ 名称`、`软元件 ¦ 名称 ¦ 内容`
            # 这类表两个标志列都没有，整张被跳过。见 `_device_brief_table`。
            if not raw or not (_DEVICE_MARK.search(raw)
                               or "支持的CPU模块" in raw or "设置侧" in raw):
                continue
            notes = _footnotes(raw)
            for body in _TABLE.findall(raw):
                # 二道筛：表体里没有纯编号格就不可能是逐号一览。见 `_DEVICE_CODE_CELL`。
                if not _DEVICE_CODE_CELL.search(body):
                    continue
                grid = _grid(body, _SUPPORT_SYMBOLS)
                rows = (_device_table(grid, notes) or _register_table(grid, notes)
                        or _device_brief_table(grid, notes))
                if not rows:
                    continue
                for row in rows:
                    if want and not _device_cell_hits(row["code"], want):
                        continue
                    if name and name not in row["name"]:
                        continue
                    if prefix and not _device_prefix_hits(row["code"], prefix):
                        continue
                    out.append({**row, "page": url})
        return out

    def latch_tables(self):
        """「可锁存的软元件」→ `[{page, section, has_range, rows}]`。

        两种表结构都收，**因为缺列不是「不锁存」**：

        | 系列 | 表头 | 能给什么 |
        |---|---|---|
        | iQ-F（FX5S/FX5UJ/FX5U/FX5UC） | 软元件 / 指定方法 / **锁存范围** / 可设置的锁存类型 | 出厂默认范围，能判某点锁不锁 |
        | iQ-R / iQ-L / MX | 软元件 / 指定方法 / 可设置的锁存类型 | 只有设置方法，**没有默认值** |

        机型归属取自表前面的小标题（`■ FX5S CPU模块`），不是表内容——同一页
        三张表的列结构一模一样，认错了就会把 FX5S 的 `M384～M1999` 安到
        FX5U 头上，而两个范围差 116 个点。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute(
                "select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            # 便宜的预筛：全库 97 本 14107 页里只有 10 页提到这一列。
            if not raw or _LATCH_KIND not in raw:
                continue
            heads = [(m.start(), _text(m.group(1)))
                     for m in _HEADING.finditer(raw)]
            for body in _TABLE.finditer(raw):
                grid = _grid(body.group(0))
                if not grid or _LATCH_KIND not in grid[0]:
                    continue
                rows = _latch_rows(grid, _table_footnotes(raw, body.end()))
                if not rows:
                    continue
                before = [text for pos, text in heads if pos < body.start()]
                out.append({"page": url,
                            "section": before[-1] if before else "",
                            "has_range": _LATCH_RANGE in grid[0],
                            "rows": rows})
        return out

    def device_scopes(self):
        """软元件使用范围表 → `[{page, section, models, rows}]`。

        两种表结构都收：

        | 系列 | 表头 | 机型 |
        |---|---|---|
        | iQ-F（FX5S/FX5U/FX5UC + FX5UJ） | 类型 / 软元件名 / 符号 / **使用范围** ×2 / 设置单位 ×2 | **表头第二行**给出两列各是谁 |
        | iQ-R / iQ-L / MX | 类型 / 软元件名 / 符号 / **使用范围** / 设置单位 | 表里没有，机型来自手册本身 |

        FX5 那张表把 `FX5S/FX5U/FX5UC` **合成一列**——而锁存表是分开的。所以
        「FX5S 的 `M` 到多少」在范围表里答不了比 FX5U 更细的值，只能答这一列
        共同的 `M0～M32767`。两处口径不同不是矛盾，是两张表的粒度不同。

        ## 上限可能是有条件的

        iQ-R 那几张表的列头写着 `使用范围 *1`，脚注 `*1` 是
        「是 R120CPU 中安装扩展 SRAM 卡盒(16M字节) 时的最大点数。根据所使用的
        CPU 模块的机型、扩展 SRAM 卡盒的使用有无以及类型，而点数有所不同。」
        ——**那不是任何机型的通用上限**，是「装了扩展 SRAM 卡盒的 R120」的上限。

        脚注挂在**列头**上，所以它对整列生效；`notes` 按列取，行行带着。
        不收的话，`--range D1000` 会拿这个上限去判「在范围内」，而用户手上
        可能只是一台没装卡盒的 R08。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute(
                "select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            # 便宜的预筛：14107 页里只有 15 张表有这个表头（7 本手册）。
            if not raw or _SCOPE_HEAD not in raw or "软元件名" not in raw:
                continue
            heads = [(m.start(), _text(m.group(1)))
                     for m in _HEADING.finditer(raw)]
            for body in _TABLE.finditer(raw):
                grid = _grid(body.group(0))
                if len(grid) < 2:
                    continue
                head = grid[0]
                if not _head_has(head, _SCOPE_HEAD) or not _head_has(head, "软元件名"):
                    continue
                if not _head_has(head, "符号"):
                    continue
                notes = _table_footnotes(raw, body.end())
                cols = [i for i, text in enumerate(head) if _SCOPE_HEAD in text]
                # 列头上的脚注标记对**整列**生效：`使用范围 *1` 说的是这一列
                # 的数值有前提，不是某一个格有前提。
                col_notes = {i: [(m, notes[m]) for m in _marks(head[i]) if m in notes]
                             for i in cols}
                # 第二行第 0 格重复表头 → 它是机型行，不是数据行。
                # 只看「像不像机型」会误判：iQ-R 的第一行数据第 0 格是「位」。
                if grid[1][0].strip() == head[0].strip():
                    models = [_scope_model(grid[1][i]) for i in cols]
                    body_rows = grid[2:]
                else:
                    models = [""] * len(cols)
                    body_rows = grid[1:]
                # 列索引也走子串：判列用 `_head_has`（子串）、取列却用
                # `head.index("符号")`（精确）的话，表头一旦写成 `符号 *1`，
                # 判列通过、取列 ValueError——同一件事两套口径必错一处。
                i_sym = next((i for i, text in enumerate(head) if "符号" in text), None)
                if i_sym is None:
                    continue
                # 这张表 `符号` 列里真实出现过的族，给 `_scope_side` 做前缀候选
                # （`BD69FFF` 不能被切成 `BD` + `69FFF`）。
                symbols = {_scope_symbol(r[i_sym]) for r in body_rows
                           if i_sym < len(r)} - {""}
                rows = []
                for row in body_rows:
                    if len(row) <= max([i_sym] + cols):
                        continue
                    symbol = _scope_symbol(row[i_sym])
                    if not symbol:
                        continue
                    for i, model in zip(cols, models):
                        cell = row[i]
                        bounds = _scope_cell(cell, symbols)
                        # 行自己格里的标记（`D0～D7999 *2`）也算，与列头的合并。
                        own = list(col_notes.get(i) or [])
                        for mark in _marks(cell):
                            if mark in notes and (mark, notes[mark]) not in own:
                                own.append((mark, notes[mark]))
                        rows.append({"symbol": symbol, "model": model,
                                     "range": cell,
                                     "low": bounds[0] if bounds else None,
                                     "high": bounds[1] if bounds else None,
                                     "bare_low": _scope_bare_low(cell, symbols),
                                     "notes": own})
                if not rows:
                    continue
                before = [text for pos, text in heads if pos < body.start()]
                out.append({"page": url,
                            "section": before[-1] if before else "",
                            "models": models, "rows": rows})
        return out

    def device_radix(self):
        """符号 → 进制（`8` / `10` / `16`），只有 FX5 手册有这张表。

        `text/06000.html`「4.1 软元件一览」的「标记」列写着 `8进制数` / `10进制数` /
        `16进制数`——**手册自己给的**，不是从编号猜的。iQ-R/iQ-L/MX 没有这张表，
        所以那几本的 `X1777` 到底是几进制无从判定，只能不判。
        """
        con = self._db("C")
        if con is None:
            return {}
        out = {}
        for url, raw in con.execute(
                "select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            if not raw or "进制数" not in raw:
                continue
            for body in _TABLE.finditer(raw):
                for symbol, radix in _radix_rows(_grid(body.group(0))).items():
                    # 同一个族在两本手册里给了不同进制 → 留第一本，并记下来。
                    # 现在是「先到先得」，出现分歧说明手册改了口径，那时得人工看。
                    out.setdefault(symbol, {"radix": radix, "page": url})
        return out

    def interrupts(self, want=None):
        """中断指针编号 → `[{code, cause, priority, order, note, content, page}]`。

        表在 FX5 应用篇 `text/06008.html`「4.9 中断指针(I)」，表头是
        `中断指针编号 / 中断原因 / 中断优先度 / 中断优先顺序 / 备注`，30 行。

        **这张表以前被判定为「FX5 手册里没有」**（`pitfalls.md` 131），实际是
        按「`I00□`～`I50□`」那种 FX 系列写法去搜才搜不到——FX5 写的是
        `I0～I15`、`I16～I23`、`I28～I31`、`I50～I177` 四段，没有 `□` 占位符。

        按表头语义定位，不写死列号：iQ-R 应用篇也有同名表，但列结构与编号范围
        都不同（`I0～I15、I28～I31、I44、I45、I48、I49、I50～I1023`），
        硬套 FX5 的列位置会取错。

        ## 四种列结构都得收

        | 表头 | 能答什么 |
        |---|---|
        | `中断指针编号 / 中断原因 / 中断原因 / 中断优先度 / 中断优先顺序` | 逐号全量（iQ-R 把原因拆两列，第二列是 `第1点`～`第16点`） |
        | `中断指针编号 / 中断原因 / 中断原因 / **默认优先度**` | 逐号，**没有优先顺序列** |
        | `输入信号 / 中断指针 / 中断优先度 / 中断优先顺序` | 逐号，**编号在第二列、原因列叫「输入信号」** |
        | `中断原因 / 中断指针编号 / 内容`（或 `说明`） | **按编号段**给一句说明，不是逐号 |

        以前只认第一种的变体：`优先度`、`优先顺序`、`中断原因` 三列缺一列就
        `continue`，`code` 固定取 `row[0]`。实测 **121 行 / 13 张表**整表消失，
        其中 `SH082635CHN-E` 与 `SH082642CHN-D` **两本手册整本 0 行**——
        `--interrupt I0` 在那两本上答「没有这张表」，而表就在那里。

        ## `content` 与 `cause` 是两件事

        第四种表一行盖一段编号（`I0～I15`），说的是「这一段是干什么的」，
        没有优先度也没有顺序。所以 `content` 单独一个字段，**不塞进 `note`**
        （`note` 是 `备注` 列，语义不同），也不塞进 `cause`。

        `输入信号` 那列进 `cause` 时前面加「输入信号」四个字——否则
        `中断原因：X0` 读起来像「X0 是中断的原因」，而实际是「这一路输入对应
        这个指针」。
        """
        con = self._db("C")
        if con is None:
            return []
        out = []
        for url, raw in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            if not raw or "中断指针" not in raw:
                continue
            for body in _TABLE.findall(raw):
                grid = _grid(body)
                if len(grid) < 3 or len(grid[0]) < 2:
                    continue
                head = grid[0]
                # 编号列：表头含「中断指针」。**不再限定前两列**——
                # `输入信号 ¦ 中断指针 ¦ 优先度 ¦ 顺序` 的编号在第二列，
                # 而 `中断原因 ¦ 中断指针编号 ¦ 内容` 的在第三列。
                at_code = next((i for i, h in enumerate(head) if "中断指针" in h), None)
                if at_code is None:
                    continue
                # 「中断原因」可能是**两列合并表头**：iQ-R 那张表把它拆成
                # `中断原因 / 中断原因`，第二列写 `第1点`～`第16点`。只取第一列
                # 会把 16 个输入中断点压成同一句话，看不出 `I2` 是第 3 点。
                at_causes = [i for i, h in enumerate(head) if "中断原因" in h]
                at_signal = next((i for i, h in enumerate(head) if "输入信号" in h), None)
                at_pri = next((i for i, h in enumerate(head) if "优先度" in h), None)
                at_order = next((i for i, h in enumerate(head) if "优先顺序" in h), None)
                at_note = next((i for i, h in enumerate(head) if "备注" in h), None)
                at_body = next((i for i, h in enumerate(head)
                                if h.strip() in ("内容", "说明")), None)
                # 一列能说明「这个号是干什么的」都没有，就不是中断表。
                if not at_causes and at_signal is None and at_body is None:
                    continue
                rows = []
                for row in grid[1:]:
                    code = row[at_code].strip() if at_code < len(row) else ""
                    # 编号列里也会混进图例/表头行（`中断指针编号` 四个字本身）。
                    if not _INTERRUPT_CELL.match(code.upper().replace(" ", "")):
                        continue
                    if at_causes:
                        cause = " / ".join(row[i] for i in at_causes
                                           if i < len(row) and row[i].strip())
                    elif at_signal is not None and at_signal < len(row):
                        cause = ("输入信号 %s" % row[at_signal].strip()
                                 if row[at_signal].strip() else "")
                    else:
                        cause = ""
                    rows.append({
                        "code": code,
                        "cause": cause,
                        "priority": row[at_pri] if at_pri is not None and at_pri < len(row) else "",
                        "order": row[at_order] if at_order is not None and at_order < len(row) else "",
                        "note": (row[at_note] if at_note is not None and at_note < len(row)
                                 else ""),
                        "content": (row[at_body] if at_body is not None
                                    and at_body < len(row) else ""),
                        "page": url,
                    })
                if not rows:
                    continue
                if want is not None:
                    rows = [r for r in rows if _interrupt_cell_hits(r["code"], want)]
                out.extend(rows)
        return out

    def tables(self, url):
        """取一页里的表，**保留网格**：`[{index, rows, cols, grid}]`。

        `page()` 把整页压成一行一段的纯文本，2 列表还看得懂，12 列的表就成了一团。
        手册里 35% 的表有 4 列以上（软元件矩阵 12 列有 414 张），这类表必须按
        网格给——列与列的关系就是内容本身，压平了就没了。

        只取 `<table class="Table1">`（手册正文的表都是这个 class），页眉页脚的
        版式表不取。
        """
        con = self._db("C")
        if con is None:
            return None
        row = con.execute(
            "select CNT_TEXT from TBL_CONTENT where CNT_URL=?", (url,)).fetchone()
        if not row or not row[0]:
            return None
        out = []
        for index, body in enumerate(_TABLE.findall(row[0]), start=1):
            grid = _grid(body)
            if not grid:
                continue
            out.append({
                "index": index,
                "rows": len(grid),
                "cols": max(len(r) for r in grid),
                "grid": grid,
            })
        return out

    # ---- 指令事实 ----

    def instruction_tables(self, names=None):
        """按「指令分节」提取事实：操作数表 + 软元件矩阵。

        只认 `<h5>` 里是纯助记符的块（`MOV` / `BSET(P)` / `ADPRW[操作数为6个时]`）。
        **符号类指令（`LD=`、`+`、`<=`）取不到**——它们的名字由 `<img>` 拼成，
        `<h5>` 里只剩碎片。

        **一页里可能有多个指令块**（`DPLSY` 的 FX3 兼容与 FX5 两种写法就同页），
        所以表格必须**按 `<h5>` 切段**取，不能整页抓——整页抓会让每个块都拿到
        页面最后那张表，两个变体显示成同一份定义。

        `names` 给了就**先按助记符筛、再解析表格**。全库 97 本手册共 28786 个
        `<h5>` 段，`_two_tables()`（展开 `rowspan`/`colspan`、逐格抽文字）是最
        贵的一步；`--instr OUT` 只命中 4 个块，却要把 2325 个块的表全展开一遍，
        1.5 秒里 1.3 秒花在这上面。筛在 `_two_tables()` **之前**，命中集合与
        筛在之后完全一致（`names` 就是调用方原本用来过滤的那组名字）。
        """
        con = self._db("C")
        if con is None:
            return []
        wanted = set(names) if names else None
        out = []
        for url, raw in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
            if not raw:
                continue
            marks = [(m.start(), m.end()) for m in _H5.finditer(raw)]
            for index, (start, end) in enumerate(marks):
                inner = _h5_inner(raw[start:end])
                block_names = _mnemonics(inner)
                if not block_names:
                    continue
                if wanted is not None and not (wanted & set(block_names)):
                    continue
                stop = marks[index + 1][0] if index + 1 < len(marks) else len(raw)
                segment = raw[end:stop]
                operand_sets, soft_sets = _two_tables(segment)
                block = {
                    "url": url,
                    "names": block_names,
                    "raw": _text(inner),
                    # `operands` / `devices` 仍给**第一份**，保持老字段可用；
                    # 多份时另给 `operand_sets` / `device_sets`。
                    # **别把「第一份」当成「唯一一份」**：`PLSY` 那一节有四份，
                    # 只给最后一份等于拿 `DPLSY` 的 32 位定义答 `PLSY`。
                    "operands": operand_sets[0] if operand_sets else [],
                    "devices": soft_sets[0]["devices"] if soft_sets else {},
                    "device_marks": soft_sets[0]["device_marks"] if soft_sets else {},
                    "device_figures": (soft_sets[0].get("device_figures") or []
                                       if soft_sets else []),
                    "notes": _footnotes(segment),
                }
                if len(operand_sets) > 1:
                    block["operand_sets"] = operand_sets
                if len(soft_sets) > 1:
                    block["device_sets"] = soft_sets
                out.append(block)
        return out


def _h5_inner(tag):
    """`<h5 id="…">DPLSY</h5>` → `DPLSY`。"""
    return re.sub(r"^<h5[^>]*>|</h5>$", "", tag, flags=re.S)


def _mnemonics(raw):
    """`<h5>` 内容 → 助记符列表。复合名按 `/`、`、` 拆，去掉 `[条件]` 与 `(P)`。"""
    text = _text(raw)
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"\([^)]*\)", "", text)
    out = []
    for part in re.split(r"[/／、,，]", text):
        part = part.strip()
        if re.fullmatch(r"[A-Z][A-Z0-9]{0,15}", part):
            out.append(part)
    return out


def _grid(body, symbols=None):
    """把一张 `<table>` 展开成**矩形网格**，处理 `rowspan`/`colspan`。

    ## 为什么必须展开

    手册的操作数表把前两列合并成一个表头（`<th colspan="2">操作数</th>`），
    而数据行里第 2 列放的是**指令变体名**：

    ```
    <th colspan="2">操作数</th><th>内容</th><th>范围</th><th>数据类型</th><th>数据类型(标签)</th>
    <tr><td rowspan="2">(d)</td><td>INC(P)</td><td rowspan="2">进行+1的软元件</td><td>-32768～+32767</td>…
    <tr><td>INC(P)_U</td><td>0～65535</td>…
    ```

    表头展开是 6 列（前两列都叫「操作数」），数据行也是 6 列。**不展开就会
    整表右移一格**：`内容` 取到变体名、`范围` 取到内容、`数据类型` 取到范围——
    每个字段都错一位，而且**看起来仍有值**，不会报错。实测 414 张操作数表里
    66 张（16%）是这种结构。

    返回 `[[单元格文本, …], …]`，每行等长；空行已滤掉。

    `symbols` 透传给 `_cell`：同一张图在不同列里意思不同（`i8.gif` 在正文是
    项目符号、在「支持的CPU模块」列是「支持」）。
    """
    rows = []
    #: 列号 → (文本, 还要往下占几行)。上方 `rowspan` 占住的格子要补进后续行。
    pending = {}
    for tr in _TR.findall(body):
        row = []
        col = 0
        for match in _CELL.finditer(tr):
            # 先把这个位置被上方 rowspan 占住的格子填上
            while col in pending:
                text, left = pending[col]
                row.append(text)
                if left <= 1:
                    del pending[col]
                else:
                    pending[col] = (text, left - 1)
                col += 1
            span = dict(_SPAN.findall(match.group(2)))
            down = int(span.get("rowspan", 1))
            across = int(span.get("colspan", 1))
            text = _cell(match.group(3), symbols)
            for _ in range(across):
                row.append(text)
                if down > 1:
                    pending[col] = (text, down - 1)
                col += 1
        # 行尾：本行没有格子但被上方 rowspan 占住的位置也要补
        while col in pending:
            text, left = pending[col]
            row.append(text)
            if left <= 1:
                del pending[col]
            else:
                pending[col] = (text, left - 1)
            col += 1
        if any(cell for cell in row):
            rows.append(row)
    return rows


def _unique_keys(head):
    """表头去重：同名加 `(2)`、`(3)` 后缀，**保留位置**。

    展开 `colspan` 后「操作数」会出现两次（前两列都是它）。用 `dict` 直接装会
    让后一列覆盖前一列，所以重复的加序号——数据行第 2 列在手册里放的是指令
    变体名，这一列不能丢。
    """
    seen = {}
    out = []
    for name in head:
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else "%s(%d)" % (name, seen[name]))
    return out


def _device_matrix(grid):
    """软元件矩阵 → `{操作数: {"cats": {可用类别: [脚注标记, …]}, "figure": bool}}`。

    矩阵的表头**通常有两层**：第 0 行是分组（`位` / `字` / `双字` / `间接指定` /
    `常数` / `其它`），第 1 行是具体类别（`X、Y、M、L、SM、F、B、SB、S` /
    `T、ST、C、D、W、SD、SW、R` / `K、H` …）。也有只有一层的时候，所以按
    「哪一行含 `X、Y` 就是类别行」来定位，不写死下标。

    **勾选是图片不是文本**：`○` 来自 `iA.gif`（可用），`—` 来自 `i21.gif`（不可用）。
    全库 415 张矩阵只出现这两种图，`alt` 都是空的——不换符号就只剩空字符串。
    格子里常带脚注（`○ *1`），所以用包含判断而不是相等判断。

    **`figure` 是「这一行手册印的是图」**，不是「都不可用」：全库实测 1183 行
    是 `○`、3421 行是 `[图]`，**没有一行混着**。`[图]` 说明那张图里的勾我们读不到
    （多半是带条件的表格图），把 `cats` 为空直接说成「全不可用」是把「我没读到」
    当成否定证据——`--instr PLSY` 的 `(s)` 就是这么被印成「（全不可用）」的。

    **脚注标记要跟着类别一起返回**，因为勾了不代表能用：`SET` 的 `(d)` 在
    `T、ST、C` 上都打了勾，脚注却写「不能使用T、ST、C」。丢掉标记就只剩一张
    「全都能用」的矩阵。

    同一个操作数可能出现在多行（变体），这里取并集；只要有一行读到 `○`，
    `figure` 就是 `False`。
    """
    head_at = None
    for index, row in enumerate(grid[:2]):
        if any("X、Y" in cell for cell in row):
            head_at = index
            break
    if head_at is None or len(grid) <= head_at + 1:
        return {}
    labels = grid[head_at][1:]
    out = {}
    for row in grid[head_at + 1:]:
        if not row or not row[0]:
            continue
        cells = list(zip(labels, row[1:]))
        picked = {name: _marks(cell) for name, cell in cells if "○" in cell}
        figure = not picked and any("[图]" in cell for _name, cell in cells)
        if row[0] in out:
            for name, marks in picked.items():
                if name not in out[row[0]]["cats"]:
                    out[row[0]]["cats"][name] = marks
            if picked:
                out[row[0]]["figure"] = False
        else:
            out[row[0]] = {"cats": picked, "figure": figure}
    return out


def _two_tables(raw):
    """一个指令段里的「操作数/数据类型」表与「可用软元件」矩阵，**可能不止一份**。

    两张表的表头第一列都叫「操作数」，靠后续列区分：前者有「数据类型」，
    后者有「X、Y、M、L…」。

    返回 `(operand_sets, soft_sets)`：

    | 返回 | 形状 | 含义 |
    |---|---|---|
    | `operand_sets` | `[[{列: 值}]]` | 每张「操作数/数据类型」表一份 |
    | `soft_sets` | `[{"devices": …, "device_marks": …}]` | 每张矩阵表一份 |

    **必须是列表**：一个 `<h5>` 段里常常有多份定义。`PLSY/DPLSY` 同页四张
    （16 位 / 32 位 × `(d)` 是轴编号还是 `Y`），`数据类型` 与 `范围` 各不相同
    ——`(s)` 一处是 `0～65535`、另一处是 `0～2147483647`。以前 `operand = [...]`
    直接赋值，**只留最后一份**，于是 `--instr PLSY` 拿 DPLSY 的 32 位定义当答案。
    实测 12 个块、丢 129 行操作数 + 55 行矩阵。

    类别列表是**给显示用的干净名字**，标记单独一份——两个字段拼在一起，
    名字就没法直接比对了（`K、H` 与 `K、H*1` 是同一个类别的两种情况）。
    """
    operand_sets, soft_sets = [], []
    for body in _TABLE.findall(raw):
        # 便宜的前置过滤：这两张表的首列表头都叫「操作数」，没有就不用拆格子。
        # `_grid()` 是这里唯一的成本（一个指令块里常有 5 张表，只有 2 张是
        # 我们要的）。实测全库 2325 块 1.56s → 1.14s（1.4 倍），结果一致。
        if "操作数" not in body:
            continue
        grid = _grid(body)
        if not grid:
            continue
        head = grid[0]
        if not head or head[0] != "操作数":
            continue
        rows = [row for row in grid[1:] if any(row)]
        if any("数据类型" in cell for cell in head):
            keys = _unique_keys(head)
            operand_sets.append([
                dict(zip(keys, row + [""] * (len(keys) - len(row))))
                for row in rows
            ])
        elif any("X、Y" in cell for row in grid[:2] for cell in row):
            # 软元件矩阵的表头有两层：第 0 行是分组（位/字/双字…），第 1 行才是
            # 具体类别（`X、Y、M…`）。只查第 0 行会漏判。
            matrix = _device_matrix(grid)
            soft_sets.append({
                "devices": {name: list(v["cats"]) for name, v in matrix.items()},
                "device_marks": {name: {cat: m for cat, m in v["cats"].items() if m}
                                 for name, v in matrix.items()
                                 if any(v["cats"].values())},
                # 这一行手册印的是图 → 输出要说「读不到」，不能说「全不可用」。
                "device_figures": [name for name, v in matrix.items() if v["figure"]],
            })
    return operand_sets, soft_sets


def catalogs(root=None):
    """列出本机全部手册，按语言优先级排序。"""
    root = root or _root()
    if root is None:
        return []
    found = []
    for mxml in sorted(root.glob("*/*.mxml")):
        meta = _parse_mxml(mxml)
        if not meta or not meta["manual"]:
            continue
        found.append(Catalog(meta, mxml.parent))
    found.sort(key=lambda c: (_LANG_RANK.get(c.meta["language"], 9), c.meta["manual"]))
    return found


# ---------------------------------------------------------------- CLI

def _emit(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    return obj


def _fail(as_json, message, code):
    """失败出口。**转调 `cli_fail.emit`**，不自己实现。

    ## 为什么要单独一个函数

    `references/tools.md` 承诺「失败路径也给结构：读不到 / 参数错 / 结果不完整时
    stdout 仍是带 `error` 与 `exit_code` 的 JSON」。可 1.125.0 实测发现**四处都
    只往 stderr 写人话、stdout 空**：手册库目录不存在、`--manual/--series` 选不出
    书、argparse 的参数错误、以及「`--json` 但没给动作」——最后这种更坏，它把
    **usage 打到了 stdout**，`json.loads(usage)` 抛的异常和「程序崩了」分不出来。

    ## 为什么不在这里写打印逻辑

    `scripts/cli_fail.py` 就是为「同一件事写两遍会漂、写零遍会漏」建的，它规定了
    四条（stdout 单个对象 / 带 `error` 与 `exit_code` / **人话同时写 stderr** /
    字段与成功路径同名）。本函数只负责补 `as_json` 这个参数形状——argparse 还没
    跑完时（参数错误）根本没有 `args` 对象，只能传布尔。

    参数是 `as_json` 而不是 `args`，理由同上。
    """
    return cli_fail.emit(as_json, code, message)


def _print_grid(grid):
    """把矩形网格按列对齐打印。**列宽按列数收缩**，超宽截断加 `…`。

    12 列的表每列给 24 字就是 300 字一行，终端里会折成一团——比压平还难读。
    所以总宽固定，列宽 = 总宽 / 列数，下限 6 字。截断只发生在显示层，
    `--json` 给的是完整格子。
    """
    cols = max(len(r) for r in grid) if grid else 0
    if not cols:
        return
    room = max(6, 168 // cols)
    widths = []
    for i in range(cols):
        longest = max((len(r[i]) for r in grid if i < len(r)), default=0)
        widths.append(max(4, min(longest, room)))
    for row in grid:
        cells = []
        for i, width in enumerate(widths):
            text = row[i] if i < len(row) else ""
            cells.append(text if len(text) <= width else text[:width - 1] + "…")
            cells[-1] = cells[-1].ljust(width)
        print("  " + "  ".join(cells).rstrip())


def _instr_aliases(want):
    """`LD=` → `LD`、`AND>=` → `AND`。纯符号（`+`、`<>`）没有别名。

    手册把比较指令写成 `LD○(_U)`，`○` 是图片，`<h5>` 里只剩 `LD`。所以
    「`LD=` 查不到」不是手册没有，是**这一节的名字里没有那个符号**。
    """
    base = re.sub(r"[=<>≤≥≠]+$", "", want).strip()
    return [base] if base and base != want else []


def _print_symbol_rows(rows):
    """一览表命中行的打印：符号 + 处理内容 + 参阅目标 + 出处。

    「处理内容」里写着 `(d)+(s) → (d)` / `(s1)+(s2) → (d)`——**这就是操作数个数**，
    纯符号指令没有操作数表，只能从这一列看出来。

    列宽按内容算、超宽截断：一格符号可能是 `LD<=_U、AND<=_U、OR<=_U`（25 字），
    写死 `%-8s` 会把后面的列全挤乱。
    """
    if not rows:
        return
    w_sym = min(max(len(r["symbol"]) for r in rows), 28)
    w_con = min(max(len(r["content"]) for r in rows), 44)

    def clip(text, width):
        return text if len(text) <= width else text[:width - 1] + "…"

    for row in rows:
        print("  %s  %s  %s"
              % (clip(row["symbol"], w_sym).ljust(w_sym),
                 clip(row["content"], w_con).ljust(w_con),
                 row["target"]))
        print("  %s  %s  %s"
              % ("".ljust(w_sym), "".ljust(w_con),
                 "%s  %s" % (row["manual"], row["page"])))


def _print_device_rows(groups):
    """特殊继电器/寄存器命中段的打印：编号 + 名称 + 内容 + 型号支持 + 读写。

    参数是 `_group_device_hits()` 的产物（**每组一段**），不是裸行。逐字段相同
    的多行并成一段、其余手册号写在抬头后面——`SM51` 在 7 本 iQ-R 手册里各印
    一遍，打 8 段里有 4 段一模一样。

    支持列用 `○`（支持）/`×`（不支持）——同一张 `i8.gif` 在正文里是项目符号，
    这里才是「支持」，所以符号在解析时局部换过，打印时不用再翻译。

    两处必须写明白，否则会读出错结论：

    - **`FX5U/ FX5UC` 是一列两型号**。手册把两个 CPU 并成一列，勾了 `○` 也
      分不出是哪一个；脚注才写「仅FX5U CPU模块支持。」/「FX5UC CPU模块不支持
      串行通信用CH2的软元件。」。FX5 那 1097 行里 188 行（17%）是这种。
    - **`R/W` 列可以是 `*2`**（4 行）。那不是权限，是「随 GX Works3 的锁存器
      设置变」，打 `读写：*2` 等于什么都没说。
    """
    warned = False
    # 一段里混了几种表结构？混着的时候每段都要标出「这一段没印支持/R/W」——
    # 只在抬头说一次不够，`SM8000` 那种「一张表说始终ON、一张表说RUN监视」的
    # 命中，两段的字段本来就不一样。
    mixed = len({g["row"].get("shape") for g in groups}) > 1
    for group in groups:
        row = group["row"]
        extra = ""
        if group["count"] > 1:
            # 手册号可能重复（同一本里印了两遍同样的行），显示时去重，
            # 但「另有 N 行」的 N 数的是**行**，不是手册。
            others = [k for k in dict.fromkeys(group["keys"][1:])]
            extra = "  （另有 %d 行逐字段相同：%s）" % (
                group["count"] - 1, "、".join(others))
        print("\n%s  %s  %s%s" % (row["manual"], row["page"], row["code"], extra))
        print("  %s" % row["name"])
        if row.get("shape") == "brief":
            # 这张表**没有**支持矩阵和 R/W 两列。空着是「表里没这一列」，
            # 不是「不支持」——所以既不能印 `读写：?`（读成「查不出来」），
            # 也不能让 `支持` 行消失得不明不白。
            if row.get("content"):
                print("  内容：%s" % row["content"])
            if mixed:
                print("  （这张表只印了编号和%s，没有支持矩阵和 R/W 列）"
                      % ("名称" if not row.get("content") else "内容"))
            for marker, body in (row.get("notes") or {}).items():
                print("  脚注 %-3s %s" % (marker, body))
            continue
        print("  内容：%s" % row["content"])
        if row.get("shape") == "register":
            # iQ-R / iQ-L / MX 那套结构：没有 `R/W`，只有 `设置侧`；
            # `CPU` 是类别（`ALL`/`Rn`/`RnP`/`RnPSF`）不是型号。
            if row.get("detail"):
                print("  详细：%s" % row["detail"])
            if row.get("setter"):
                print("  设置侧：%s" % row["setter"])
            if row.get("cpu"):
                print("  CPU：%s（类别，不是具体型号）" % row["cpu"])
            for marker, body in (row.get("notes") or {}).items():
                print("  脚注 %-3s %s" % (marker, body))
            continue
        support = row.get("support") or {}
        if support:
            print("  支持：%s" % "  ".join("%s %s" % (m, v or "?")
                                          for m, v in support.items()))
            # 只在脚注真的按型号做了限定时才提示——脚注讲的是「轴1～轴3」这种
            # 非型号限定，就把提示留白，别让每行都挂一句无关的警告。
            if (not warned and any("/" in m for m in support)
                    and any("FX5U" in b for b in (row.get("notes") or {}).values())):
                print("        注意：「FX5U/ FX5UC」是一列两型号，勾了 ○ 也分不出"
                      "是哪一个——下面这条脚注只对其中一个成立。")
                warned = True
        rw = row.get("rw") or "?"
        marks = _marks(rw)
        if marks:
            print("  读写：随设置变化，见脚注 %s（不是一个固定的 R/W）" % "、".join(marks))
        else:
            print("  读写：%s" % rw)
        for marker, body in (row.get("notes") or {}).items():
            print("  脚注 %-3s %s" % (marker, body))


#: 一条 `SM`/`SD` 行里参与「内容是否相同」比较的字段。`page` / `manual` 不算——
#: 同一行印在不同手册的不同页，页号不同不代表内容不同。
_DEVICE_ROW_FIELDS = ("code", "name", "content", "detail", "setter", "cpu",
                      "support", "rw")


def _device_signature(row):
    """一条 `SM`/`SD` 行的指纹。`support` 是 dict，按排好序的项拼进指纹。"""
    return tuple(
        ("|".join("%s=%s" % kv for kv in sorted((row.get(f) or {}).items()))
         if f == "support" else str(row.get(f) or ""))
        for f in _DEVICE_ROW_FIELDS)


def _group_device_hits(hits):
    """同一编号的多行按**逐字段指纹**分组，内容相同的并成一组。

    返回 `[{"row": 首行, "keys": [手册号…], "count": N}]`，顺序按首次出现。
    `keys` 里可能有重复（同一本手册印了两遍同样的行）——`count` 数的是**行**。
    """
    groups = []
    index = {}
    for row in hits:
        sig = _device_signature(row)
        if sig in index:
            group = groups[index[sig]]
            group["keys"].append(row["manual"])
            group["count"] += 1
            continue
        index[sig] = len(groups)
        groups.append({"row": row, "keys": [row["manual"]], "count": 1})
    return groups


#: 差异报告里字段的中文名。打 `detail：` 没人看得懂，也跟输出里的 `详细：` 对不上。
_DEVICE_FIELD_LABELS = {
    "content": "内容",
    "detail": "详细",
    "setter": "设置侧",
    "cpu": "CPU",
    "rw": "读写",
    "support": "支持",
}


def _device_field_text(field, value):
    """把一条行的某个字段变成能打的一行字。`support` 是 dict，要拼开。"""
    if field == "support":
        return " ".join("%s%s" % (m, v or "?") for m, v in (value or {}).items())
    return str(value or "")


def _device_group_report(hits):
    """跨手册差异：同一编号 + 同一名称的组之间，哪些字段说法不同。

    返回**已排好版的行**（`[]` 表示没有可报的差异）。

    ## 为什么要「同一编号 + 同一名称」两个条件

    只按编号会误报：`SM6300、SM6340、SM6380、SM6420` 这一个编号格在 FX5 应用篇
    里对应**三行不同功能**（A/D 转换完成 / D/A 允许 / 温度转换完成），它们共用
    同一个编号格是因为那张表把四个通道并成一格。拿它们互相比只会得出「名称、
    内容全不同」——那不是手册说法不一致，是同一编号格的三种用途。

    加上「名称相同」这一条，剩下的才是**同一件事的两种写法**：`SM51` 在 8 本
    手册里都叫「电池过低锁存」，只有 `详细` 和 `设置侧` 措辞不同。

    ## 值的显示规则

    短值（≤ 24 字）全部列出来用 ` ｜ ` 隔开；长值只报「N 种写法」并指向
    `--manual`——`详细内容` 动辄上百字，列全了没人看，还会把真正的差异淹掉。
    """
    by_code = {}
    for row in hits:
        by_code.setdefault((row.get("shape"), row["code"]), []).append(row)
    lines = []
    for (shape, code), rows in by_code.items():
        # **跨手册**才比。只出现在一本里的编号不算「说法不一致」——那多半是
        # 同一张表把编号格合并了、下面挂着几行不同功能：FX5 应用篇里
        # `SM6300、SM6340、SM6380、SM6420` 这一个编号格对应三行（A/D 转换完成 /
        # D/A 允许 / 温度转换完成），名称当然不同，但那不是两个手册的两种写法。
        manuals_all = {r["manual"] for r in rows}
        if len(manuals_all) < 2:
            continue
        by_name = {}
        for row in rows:
            by_name.setdefault(row["name"], []).append(row)
        if len(by_name) > 1:
            parts = ["%s（%d 本）" % (name or "（无名）",
                                    len({r["manual"] for r in rs}))
                     for name, rs in sorted(by_name.items(), key=lambda kv: -len(kv[1]))]
            lines.append("  %s 有 %d 种名称：%s" % (code, len(by_name), " ｜ ".join(parts)))
            # 名称不同有两种可能：**改了叫法**（iQ-R/iQ-L 的用词差异）与
            # **编号撞车**（同一个编号在不同系列里是另一个寄存器）。`详细` 说得像
            # 才是前者——`SD1618` 在 iQ-R 是「在线模块更换出错原因」、在 iQ-L 是
            # 「轴1当前速度」，两段 `详细` 的字符二元组重合率只有 0.03。
            base = max(by_name.items(), key=lambda kv: len(kv[1]))[0]

            def _fields(rows):
                info = {"details": set(), "contents": set()}
                for row in rows:
                    info["details"].add(row.get("detail") or "")
                    content = (row.get("content") or "").strip()
                    if content and content != "[图]" and len(content) >= 4:
                        info["contents"].add(content)
                return info

            ref = _fields(by_name[base])
            alien = [name for name in by_name if name != base
                     and _same_thing(ref, _fields(by_name[name])) is False]
            if alien:
                lines.append("  **注意**：「%s」与其余名称的 `详细`/`内容` 差很远——"
                             "**可能是不同系列里编号撞车，也可能只是改写**，"
                             "看 `内容` 列判断，别直接当同义写法。"
                             % "」「".join(alien))
        for name, rs in by_name.items():
            sigs = {}
            for row in rs:
                sigs.setdefault(_device_signature(row), []).append(row)
            manuals = {r["manual"] for r in rs}
            if len(sigs) < 2 or len(manuals) < 2:
                continue
            lines.append("  %s「%s」%d 组 / %d 本" % (code, name, len(sigs), len(manuals)))
            for field in _DEVICE_ROW_FIELDS:
                if field in ("code", "name"):
                    continue
                values = {}
                for row in rs:
                    values.setdefault(_device_field_text(field, row.get(field)), 0)
                    values[_device_field_text(field, row.get(field))] += 1
                if len(values) < 2:
                    continue
                shown = [v or "（该表未列）" for v in values]
                label = _DEVICE_FIELD_LABELS.get(field, field)
                if all(len(v) <= 24 for v in shown):
                    lines.append("    %s：%s" % (label, " ｜ ".join(shown)))
                else:
                    lines.append("    %s：%d 种写法（`--manual` 逐本看）"
                                 % (label, len(shown)))
    return lines


def _device_same_book_variants(groups):
    """**同一本手册里**同一个编号印了几种不同名称 → 提示行（没有就 `[]`）。

    `_device_group_report` 只管跨手册，单本内的差异它跳过——可单本内也会打架：

    - `JY997D58701-AA` 的 `SM8000`，`text/15002.html`（系统时钟表）写
      「始终ON」，`text/2B011.html`（FX兼容区域一览）写「RUN监视、常开触点，
      OFF：STOP时 ON：RUN时」。**这不是措辞不同，是行为不同**——一个是常 ON，
      一个是只在 RUN 时 ON。用户只读第一段就会按常 ON 写程序。
    - `SM6300、SM6340、SM6380、SM6420` 一格挂四号，在 FX5 应用篇里对应三行
      不同功能（A/D 转换完成 / D/A 允许 / 温度转换完成）——那种是同一编号格
      的多种用途，不是矛盾。

    两种都照原样印、都点出来，**不替手册裁决哪个对**。
    """
    by_book = {}
    for group in groups:
        row = group["row"]
        by_book.setdefault(row["manual"], []).append(row)
    out = []
    for manual, rows in by_book.items():
        names = {}
        for row in rows:
            name = row.get("name")
            if name:
                names.setdefault(name, row["page"])
        if len(names) < 2:
            continue
        detail = " / ".join("`%s` @ %s" % (n, p) for n, p in names.items())
        out.append("  %s 里同一个编号有两种说法：%s——两段都照原样印，"
                   "别只读第一段。" % (manual, detail))
    return out


# ------------------------------------------------------------ 两条路径互相指路

#: `--search` 的命中正文以特殊继电器/寄存器编号开头——`SM412 1秒时钟` 这种。
#: **只认 `SM`/`SD`**：`--device` 的软元件表里只有这两族，`Y0 脉冲输出` 那种
#: 是指令表里的操作数行，指过去查不到东西（实测放开到任意两字母，`脉冲输出`
#: 的 39 段候选里只有 2 段真在表里）。
_NAME_ROW = re.compile(r"^\s*(?:SM|SD)\d{2,5}(?:\s*[、,，/]\s*(?:SM|SD)\d{2,5})*\s")
_CODE_IN_ROW = re.compile(r"(?:SM|SD)\d{2,5}")
#: 提示里最多举几个编号。`1秒时钟` 一次命中 48 段、涉及 6 个编号，全列会把
#: 「用 --device 查」这句话本身挤没。
_XREF_EXAMPLES = 3


def _page_key(url):
    """任何写法的页号 → 库里 `CNT_URL` 的那一种（`text/15002.html`）。"""
    variants = _page_url_variants(url)
    return variants[-1] if variants else ""


def _name_row_codes(text):
    """段落正文开头是不是「编号 + 名称」——是就返回里面所有编号，否则 `[]`。"""
    match = _NAME_ROW.match(text or "")
    return _CODE_IN_ROW.findall(match.group(0)) if match else []


def _device_pages(books):
    """`{手册: {页}}`——软元件一览表所在的页。实测 0.6s。

    **只按页面标志筛页、不解析表**：`--search` 只需要回答「这一段是不是
    一览表里的一行」，不需要那几列的内容。

    判据必须和 `devices()` 的预筛**同一套**（`_DEVICE_MARK` + 两个中文标志列），
    否则 `devices()` 收得进的表这里标不出来，`--search` 就漏了「用 `--device`
    查」的指路。原来只按 `支持的CPU模块` / `设置侧` 两个 SQL 标志列筛，
    `SM编号 ¦ 名称` 那类两列表整片不在集合里。

    实测覆盖：`devices()` 解析出的页 **100% 被这个筛子抓到**；反过来筛子会多出
    一些页（有标志列但整页是说明文字、解析不出行）。多出来的只会让「这一段是
    一览行」判得偏宽，不会漏判——所以这个方向是安全的。
    """
    out = {}
    for book in books:
        con = book._db("C")
        if con is None:
            continue
        pages = set()
        for (url, text) in con.execute("select CNT_URL, CNT_TEXT from TBL_CONTENT"):
            if not text:
                continue
            if (_DEVICE_MARK.search(text) or "支持的CPU模块" in text
                    or "设置侧" in text):
                pages.add(_page_key(url))
        if pages:
            out[book.key] = pages
    return out


def _name_row_note(hits, device_pages, shown=None, query=None):
    """`--search` 命中里哪些是一览表里的名称行 → `(编号表, 段数, 提示)`。

    `hits` 是**全部**名称行候选（不受 `--limit` 限制）；`shown` 是实际打印
    出来的那几段，用来在「一段都没显示」时补一句——否则用户看着屏幕想
    「上面哪来的名称行」。

    这一段要存在，是因为两条命令给的东西**不重叠**：`--search` 给「哪一页提到
    过 `SM412`」，`--device` 给「FX5UJ 支不支持、能不能写、`详细` 写了什么」。
    用户搜「电池过低」拿到 16 段名称行，那 16 段里一个支持型号都没有。

    **段数和编号数要分开数**：一格能挂多个编号（`SM8340、SM8350、SM8360
    轴1～3脉冲输出中监视` 是一段三个编号），`1秒时钟` 是 48 段 6 个编号。
    把编号数说成段数，就是「48 段」被印成「6 段」。
    """
    codes = []
    rows = 0
    name_books = []
    if device_pages:
        for hit in hits:
            if _page_key(hit["url"]) not in device_pages.get(hit["manual"], ()):
                continue
            found = _name_row_codes(hit["text"])
            if not found:
                continue
            rows += 1
            if hit["manual"] not in name_books:
                name_books.append(hit["manual"])
            for code in found:
                if code not in codes:
                    codes.append(code)
    if not codes:
        return [], 0, ""
    shown_note = ""
    if shown is not None and not any(
            _name_row_codes(h["text"])
            and _page_key(h["url"]) in device_pages.get(h["manual"], ())
            for h in shown):
        shown_note = "（上面显示的 %d 段里一段都没有，它们排在更后面）" % len(shown)
    shown_codes = "、".join("`--device %s`" % c for c in codes[:_XREF_EXAMPLES])
    more = "" if len(codes) <= _XREF_EXAMPLES else "（共 %d 个编号）" % len(codes)
    if len(codes) <= _XREF_EXAMPLES:
        # 编号少：逐个列最精确。
        pointer = shown_codes
        if query:
            pointer += "（也可按名称一次查全：`--device %s`）" % query
    elif query:
        # 编号多（`--search 定位` 是 310 个）时，逐个查没法用——**而 `--device`
        # 本身就认名称**，一条 `--device 定位` 就把 99 行完整信息全给了。
        # 以前这里照样只印 3 个编号 + 「共 310 个」，等于指了一条走不通的路。
        pointer = ("`--device %s` **一次看全**（`--device` 不给编号时按名称查；"
                   "共 %d 个编号，逐个查没法用）" % (query, len(codes)))
        more = ""
    else:
        pointer = shown_codes + more
        more = ""
    return codes, rows, (
        "这次命中里有 %d 段是特殊继电器/寄存器的**名称行**（`SM412 1秒时钟` 这种，"
        "来自 %d 本手册、共 %d 个编号）%s，那是一览表里的一行，只有编号和名称。\n"
        "完整行（支持型号、读写属性、`详细` 内容）用 %s%s。"
        % (rows, len(name_books), len(codes), shown_note, pointer, more))


def _device_prose_note(hits, query, is_code):
    """`--device` 的结果页 → 「怎么读整页原文」那一段（没有就空串）。

    `--device` 印的是 `text/2B003.html`，那串**可以直接喂给 `--page`**，但输出
    里没有任何地方说过这件事；`--search` 印的是裸页号 `15002`，而 `--page`
    原来只认 `text/…` 那种——两条命令各印一种写法、谁都不说另一种也能用。

    举例用哪个词搜：按名称查就还用那个词（用户手里就是它），按编号查才退到
    第一行的名称——`--device 1秒时钟` 举 `--search 0.01秒时钟` 是错的例子，
    那行只是恰好排在第一。
    """
    pages = []
    for hit in hits:
        url = hit.get("page")
        if url and url not in pages:
            pages.append(url)
    if not pages:
        return ""
    example = (hits[0].get("name") or "") if is_code else query
    return ("正文段落用 `--search <名称>`（如 `--search %s`）；整页原文用 "
            "`--page <页号>`——上面那些 `%s` 直接可以传。"
            % (example or "<名称>", pages[0]))


#: 「同一编号还有别的叫法」最多列几个编号。超过就只报总数——`--json` 里是全部。
#: 实测 `出错代码` 那一族有 61 个编号两种叫法，全列出来会把真正的结果挤出屏幕。
_OTHER_NAMES_SHOWN = 8
#: 两段 `详细` 算「同一件事的两种说法」的重合率门槛（字符二元组 Jaccard）。
#: 实测两侧离得很开：`SM402` 四种写法之间 0.71～0.89，
#: `SD1618` 的「在线模块更换出错原因」与「轴1当前速度」只有 0.03。
_TEXT_ALIKE = 0.4


def _bigrams(text):
    """字符二元组集合；太短（判不了）返回 `None`。"""
    text = re.sub(r"\s+", "", text or "")[:240]
    if len(text) < 8:
        return None
    return {text[i:i + 2] for i in range(len(text) - 1)}


def _same_thing(ref, other):
    """两个名称是不是在说同一件事。`ref` / `other` 形如
    `{"details": {…}, "contents": {…}}`。

    返回 `True`（像）/ `False`（完全不像）/ `None`（没有可比的正文字段）。

    ## 为什么按 `详细` 而不只按 `内容`

    `内容` 列大量是 `[图]`（时序图）：`SM6300、SM6340…` 那一格里 A/D 转换完成、
    D/A 允许、温度转换完成三种功能**都印 `[图]`**，按 `内容` 比会得出「三个名字
    是同一件事」。所以 `[图]` 与过短的 `内容` 一律不进比较。

    ## 为什么两个字段都要试、取最大值

    有些改写只动 `内容`、有些只动 `详细`：`SD1350`「CPU模块的备份执行中标志」与
    「控制器备份执行中标志」的 `详细` 差很远，但 `内容` 逐字相同（1.00）；
    `SM402` 的四种写法相反——`内容` 都是 `[图]`，`详细` 才一样（0.71～0.89）。
    只看一个字段会漏掉另一半。

    ## 为什么要取「所有非空组合的最大值」

    同一个名称在不同手册里 `详细` 有详有略（`SM402` 的 `RUN后仅1个扫描ON` 有一本
    就空着）。只比第一本会得出「判不了」，而其实另一本写得很清楚。
    """
    best = None
    for field in ("details", "contents"):
        for left in ref.get(field) or ():
            for right in other.get(field) or ():
                if not left or not right:
                    continue
                gl, gr = _bigrams(left), _bigrams(right)
                if not gl or not gr:
                    continue
                ratio = len(gl & gr) / float(len(gl | gr))
                best = ratio if best is None else max(best, ratio)
    if best is None:
        return None
    return best >= _TEXT_ALIKE


def _other_names(hits, alt_rows, by_code):
    """同一编号在别的手册里还有哪些**别的叫法**——排除已经能看到的那些。

    返回 `[(编号, 同一件事, 不是同一件事, 判不了), …]`，后三项都是
    `[(名称, 本数), …]`；整体按「藏起来的本数」降序。

    ## 为什么名称查询需要这个、按编号查询不需要

    `--device SM402` 会把 7 本手册里 `SM402` 的行全捞出来，「各手册差异」那一段
    自然数出「有 4 种名称」。但 `--device 仅1个扫描` 只捞**名称含这几个字**的行，
    另外三种写法一次都看不到——用户以为这一族只有 3 本手册有。

    实测 `SM402`：`RUN后仅1个扫描ON`（3 本）、`RUN后仅1次扫描ON`（1 本）、
    `RUN后仅在1个扫描中ON`（1 本）、`RUN后仅在1次扫描中ON`（2 本）。四种写法差
    的不止一个词——`在…中` 是**插入**、`个`/`次` 是量词，词对表装不下这种改写。
    按编号反查名称能装下：**不需要知道差在哪，只要知道是同一个编号。**

    ## 为什么还要分「同一件事」和「不是同一件事」

    同一个编号在不同系列里**可能指两件不同的事**。`SD1618` 在 iQ-R 三本里是
    「在线模块更换出错原因」（`内容`：`0：正常动作 0以外：出错原因`），在另一本
    里是「轴1当前速度」（`内容`：`当前速度`）——这不是改了叫法，是两个寄存器
    撞了号。把两者都说成「同一个继电器改了叫法」是**编造**，比不报更糟。

    ## 为什么要排除「已经能看到的」

    `--device 出错代码` 会命中 4 本，另 4 本通过变体提示（`错误代码`）已经交代过。
    再列一遍那 4 本的名称就是同一件事说两次。`alt_rows` 传进来正是为了排除它们。

    ## 一本手册里同一个编号有两个名字的，不参与

    FX5 应用篇里 `SM6300、SM6340、SM6380、SM6420` 这一个编号格挂着三行不同功能
    （A/D 转换完成 / D/A 允许 / 温度转换完成）——那是**一格三用途**，不是「改了
    叫法」。一本手册给同一编号印了两个以上名字时，它的名字不能当「另一种叫法」的
    证据，所以那本整个剔出去。
    """
    shown = {}
    ref = {}
    for row in hits:
        key = (row.get("shape"), row["code"])
        shown.setdefault(key, set()).add(row["manual"])
        bucket = ref.setdefault(key, {"details": set(), "contents": set()})
        bucket["details"].add(row.get("detail") or "")
        content = (row.get("content") or "").strip()
        if content and content != "[图]" and len(content) >= 4:
            bucket["contents"].add(content)
    for row in alt_rows:
        shown.setdefault((row.get("shape"), row["code"]), set()).add(row["manual"])
    out = []
    for key, names in by_code.items():
        if key not in shown:
            continue
        # 每本手册在这个编号下印了几个名字；>1 的就是「一格多用途」，整本剔掉。
        per_book = {}
        for info in names.values():
            for book in info["books"]:
                per_book[book] = per_book.get(book, 0) + 1
        same, diff, unsure = [], [], []
        for name, info in names.items():
            clean = {b for b in info["books"] if per_book.get(b) == 1}
            if not clean or (clean & shown[key]):
                continue
            verdict = _same_thing(ref.get(key, {}), info)
            bucket = same if verdict else (unsure if verdict is None else diff)
            bucket.append((name, len(clean)))
        if not (same or diff or unsure):
            continue
        for bucket in (same, diff, unsure):
            bucket.sort(key=lambda kv: (-kv[1], kv[0]))
        out.append((key[1], same, diff, unsure))
    out.sort(key=lambda item: (-sum(n for _n, n in item[1] + item[2] + item[3]),
                                item[0]))
    return out


#: 名称查询的**词形变体**。收进来的每一对都要过四道关（见 `_name_variant`）。
#:
#: ## 三道关能自动查，一道关只能人判
#:
#: 1. **名称层有同号异名**：至少 2 个编号在库里只差这一处（`SM0` 最新自诊断
#:    出错/错误、`SD648` 函数/功能存储器容量…）。只有 1 个的不收——**一个样本
#:    能被「翻译手滑」完整解释，不是系统性用词差异**。
#: 2. **段落层有单侧手册**：存在「只用 A、一次 B 都没有」的手册，否则搜哪个词
#:    都能命中，提示是噪声。
#: 3. **两词在这些行里指同一件事**——这条只能人看原文，机器判不了。
#: 4. **不是反义或不同通道**：`A/D`/`D/A` 的「差一处」形状完全一样，意思正相反。
#:
#: ## 收进来的三对
#:
#: - `出错` / `错误`：名称层 59 个编号只差这个词（**60 对**——一个编号在两套表结构里
#:   各算一对，所以「对」永远 ≥「编号」）。段落层 24 本只用「错误代码」、
#:   27 本只用「出错代码」（各 4951 / 3219 段），只有 10 本两种都用。
#: - `函数` / `功能`：名称层 5 个（`SD648`～`SD651` 函数/功能存储器容量、
#:   `SD1200` 数据记录 函数/功能存储器使用状况）。段落层「函数存储器」271 段、
#:   「功能存储器」105 段，6 本只用前者、0 本只用后者。
#: - `冲击` / `扰动`：名称层 2 个（`SM792` PID无冲击/无扰动处理、`SM794` 同）。
#:   段落层「冲击」228 段、「扰动」10 段，18 本只用前者、0 本只用后者——
#:   搜「扰动」会漏掉 18 本。
#: - `IP地址` / `网络设置`：名称层 3 个（`SM1523`、`SD1526`、`SD1527`），是**同一块
#:   系统存储器改了名**——`SD1527` 的 `详细` 在两批手册里都写「(与SM1523联动)」，
#:   `0H`/`200H`/`400H` 三个值的意思也逐字相同（无出错/清除出错/正在执行写入处理），
#:   只有区域名从「IP地址存储区域」换成「网络设置存储区域」。段落层 23 本只用
#:   「IP地址」、1 本只用「网络设置」、10 本两种都用——搜「网络设置」会漏掉 23 本。
#:
#: ## 试过但不收的
#:
#: - `CPU模块` / `控制器`：名称层 21 个编号只差这个词（`SM1351` CPU模块/控制器的
#:   备份执行请求…），是 iQ-R/iQ-L 把 CPU 改称「控制器」。但段落层 **61 本两种
#:   都用**、只有 3+4 本单侧——搜哪个词都能命中，提示是噪声。**名称层像、段落层
#:   不像，就不收。**
#: - `报警` / `警告`、`启用` / `有效化`、`标度` / `比例缩放`：名称层各只有 **1 个**
#:   编号。单样本不收（第 1 关）。而且「报警器」与「警告」在手册里是两个概念，
#:   混用更像翻译不一致而不是系统性换词。
#: - `软元件` / `设备`、`锁存` / `保持`、`复位` / `清除`：名称层同号异名 **0 个**，
#:   三对都在同一本手册里共存（第 1 关就不过）。
#: - `A/D` / `D/A`：名称层 12 个「只差一处」，段落层也有单侧手册——前两关都过，
#:   **第 4 关拦下**。这两个是模拟量输入/输出的两个方向，`SD6020` 是 A/D 结果、
#:   `SD6180` 是 D/A 设定，当成变体会把「输入值」换成「输出值」，给出反的答案。
_NAME_VARIANTS = (("出错", "错误"), ("函数", "功能"), ("冲击", "扰动"),
                  ("IP地址", "网络设置"))


def _name_variant(text):
    """把 `text` 里的**所有**变体词都换成另一种写法；一个都没换返回 `None`。

    `出错代码` → `错误代码`、`功能存储器` → `函数存储器`、`无扰动处理` → `无冲击处理`。

    含多对时全部替换：`函数存储器出错` → `功能存储器错误`——那正是「另一批手册的
    写法」。**但只换全量并不够**：`IP地址存储区域清除错误` 全量换出来是
    `网络设置存储区域清除出错`，而另一批手册实际写的是 `网络设置存储区域清除错误`
    （它们用「错误」不换）。所以查的时候要**逐个变体都试**，见 `_name_variants`。
    """
    out = text
    for a, b in _NAME_VARIANTS:
        if a in out:
            out = out.replace(a, b)
        elif b in out:
            out = out.replace(b, a)
    return None if out == text else out


def _name_variants(text):
    """`text` 的**所有**变体写法（不含原串），逐个变体词各换一次 + 全量换一次。

    为什么要「逐个」而不只「全量」：一句里有两个变体词时，另一批手册未必两个都
    换过。`IP地址存储区域清除错误` 的另一种写法是 `网络设置存储区域清除错误`
    ——只给全量换出来的 `网络设置存储区域清除出错` 会零命中，提示就永远不触发。

    顺序：先单个替换（长的词优先），再全量替换。去重、去掉原串。
    """
    variants = []
    for a, b in _NAME_VARIANTS:
        if a in text:
            variants.append(text.replace(a, b))
        elif b in text:
            variants.append(text.replace(b, a))
    full = _name_variant(text)
    if full:
        variants.append(full)
    out = []
    for item in variants:
        if item != text and item not in out:
            out.append(item)
    return out


#: 第 1 关的数值门槛：名称层至少几**对**只差这一处。
#: 定成 2 是因为**一个样本能被「翻译手滑」完整解释**，不需要「系统性换词」这个假设。
#: 数的是名称对不是编号——字段原名 `codes`，1.149.0 改成 `pairs`：一个编号在两套
#: 表结构里各算一对，叫 `codes` 会让人把它当编号数。
_VARIANT_MIN_PAIRS = 2
#: 第 2 关的数值门槛：段落层「单侧手册」占「用到这个词对的手册」的比例下限。
#: 低于四分之一就是噪声——搜哪个词都能命中，提示只是多打几行。
#: 实测：`出错`/`错误` 41%、`函数`/`功能` 67%、`冲击`/`扰动` 82%、
#: `CPU模块`/`控制器` 10%（判掉）、`个`/`次` 22%（判掉）。
_VARIANT_MIN_ONE_SIDED = 0.25
#: 第 4 关的**人工黑名单**：形状过关但意思不是一回事，机器判不了正反。
_VARIANT_BLOCKLIST = {
    ("A/D", "D/A"): "模拟量输入/输出的两个方向，`SD6020` 是 A/D 结果、`SD6180` 是 D/A 设定",
    ("报警", "警告"): "「报警器」与「警告」在手册里是两个概念",
    ("RUN", "运行"): "「RUN」是状态名（RUN/STOP），「运行」是通用动词，正文里大量非对应出现",
}
#: 判过但**暂缓**收录的：证据够，卡在别处。理由必须写清，否则下次又得重判一遍。
_VARIANT_DEFERRED = {
    ("1次扫描", "在1个扫描中"):
        "同一个编号在 7 本手册里有 4 种写法（`RUN后仅1个扫描ON` / `…1次扫描ON` / "
        "`…在1个扫描中ON` / `…在1次扫描中ON`），差的不止一个词——`在…中` 是插入、"
        "`个`/`次` 是量词，词对表装不下；已由「同一编号在别的手册里还叫别的名字」"
        "覆盖（1.97.0）",
    ("1次扫描", "在1次扫描中"): "同上",
}


def _single_substitution(a, b):
    """`a`、`b` 只差一处连续替换时返回 `(旧, 新)`，否则 `None`。

    取公共前缀与公共后缀之外的那一段，两段都非空、且长度都 ≤6 才算
    「一个词换成了另一个词」——差一大截的是改写，不是换词。
    """
    if a == b:
        return None
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    old, new = a[i:len(a) - j], b[i:len(b) - j]
    if not old or not new or len(old) > 6 or len(new) > 6:
        return None
    return (old, new)


def _paragraph_split(cons, a, b):
    """段落层：`(只用 a 的手册数, 只用 b 的, 两个都能搜到的)`。

    `cons` 是 `[(手册号, F 库连接)]`——一次算完所有候选词对，不重复开库。

    **只要「有没有」，不要「有多少段」**，所以用 `select 1 … limit 1` 而不是
    `count(*)`：`count(*)` 必须扫完整张 `TBL_FIND`（2–5 万行），而存在性查询
    命中第一行就停。候选词对多的时候差别很明显——12 对 × 97 本实测
    2.05s → 0.71s（2.9 倍），三个计数完全一致。

    这里**不能**改成「数段数再比」：单侧率判的是「这本手册有没有用这个词」，
    与用了多少次无关——一本用了 500 次、一本用了 1 次，都算「用了」。
    """
    only_a = only_b = both = 0
    for _key, con in cons:
        na = con.execute(
            "select 1 from TBL_FIND where FND_TEXT like ? limit 1",
            ("%" + a + "%",)).fetchone() is not None
        nb = con.execute(
            "select 1 from TBL_FIND where FND_TEXT like ? limit 1",
            ("%" + b + "%",)).fetchone() is not None
        if na and nb:
            both += 1
        elif na:
            only_a += 1
        elif nb:
            only_b += 1
    return only_a, only_b, both


def _variant_candidates(books):
    """把变体表**重新推一遍**：名称层对齐 → 段落层单侧率 → 结论。

    这是 `_NAME_VARIANTS` 的可复现来源。表里那三对不是凭印象列的，是跑这个
    函数跑出来的；`--variant-candidates` 就是它的输出口。

    ## 为什么不能自动收录

    第 1、2 关是数出来的，第 3、4 关不是：**两词在这些行里指同一件事**、**不是
    反义**——`A/D`/`D/A` 前两关全过，第 4 关只能人拦。所以这个函数只出候选表，
    收录仍要人改 `_NAME_VARIANTS`。

    返回 `[{"pair", "pairs", "samples", "only_a", "only_b", "both",
    "ratio", "verdict"}]`，按名称层样本数降序。
    """
    # 1. 同一编号在不同手册里的名称，两两比出「只差一处」的
    by_code = {}
    for book in books:
        for row in book.devices():
            by_code.setdefault((row.get("shape"), row["code"]), {}).setdefault(
                row["name"], set()).add(book.key)
    tally = {}
    for _key, names in by_code.items():
        items = sorted(names.items())
        for i in range(len(items)):
            for k in range(i + 1, len(items)):
                name_a, books_a = items[i]
                name_b, books_b = items[k]
                # 同一本手册印了两种写法，不是跨手册证据。
                if books_a == books_b:
                    continue
                got = _single_substitution(name_a, name_b)
                if got:
                    tally.setdefault(got, []).append((name_a, name_b))
    if not tally:
        return []
    # 2. 段落层只算过了第 1 关的候选——每对两个词，全部候选一起算，
    #    单本 20 词实测 0.23s（最大那本 53837 段）。
    candidates = [(pair, samples) for pair, samples in tally.items()
                  if len(samples) >= _VARIANT_MIN_PAIRS]
    cons = []
    for book in books:
        con = book._db("F")
        if con is not None:
            cons.append((book.key, con))
    out = []
    for (a, b), samples in candidates:
        only_a, only_b, both = _paragraph_split(cons, a, b)
        used = only_a + only_b + both
        ratio = (only_a + only_b) / float(used) if used else 0.0
        if (a, b) in _NAME_VARIANTS or (b, a) in _NAME_VARIANTS:
            verdict = "已收录"
        elif (a, b) in _VARIANT_BLOCKLIST or (b, a) in _VARIANT_BLOCKLIST:
            reason = _VARIANT_BLOCKLIST.get((a, b)) or _VARIANT_BLOCKLIST[(b, a)]
            verdict = "人工否决：%s" % reason
        elif (a, b) in _VARIANT_DEFERRED or (b, a) in _VARIANT_DEFERRED:
            reason = _VARIANT_DEFERRED.get((a, b)) or _VARIANT_DEFERRED[(b, a)]
            verdict = "暂缓：%s" % reason
        elif ratio < _VARIANT_MIN_ONE_SIDED:
            verdict = "不达标（第 2 关：搜哪个词都能命中）"
        else:
            verdict = "候选（第 3、4 关要人看原文）"
        out.append({"pair": (a, b), "pairs": len(samples), "samples": samples[:3],
                    "only_a": only_a, "only_b": only_b, "both": both,
                    "ratio": ratio, "verdict": verdict})
    out.sort(key=lambda d: (-d["pairs"], -d["ratio"]))
    return out


def _device_sort_key(code):
    """按「字母前缀 + 数值」排，不按字符串：`SM8015` 要排在 `SM900` 后面。

    多号并列的行（`SM8000、SM8004`）取第一个号，同号时短的排前面——
    单号那行才是「本体」，并列行是「同一功能在多个通道上」。
    """
    match = re.match(r"([A-Z]{2})(\d+)", (code or "").upper())
    if not match:
        return ("", 0, len(code or ""))
    return (match.group(1), int(match.group(2)), len(code or ""))


def clip_text(text, width):
    """截断到 `width` 个字符，**截了就带 `…`**。

    硬切（`text[:width]`）最坏：`S(电源ON → RUN/STOP → RUN时，每次END *3 )`
    会剩 `S(电源ON → RU`，看起来像完整短语，用户不会知道还有后半句。
    """
    text = text or ""
    return text if len(text) <= width else text[:width - 1] + "…"


def _device_list_projection(row):
    """`--device-list` 那一行**打出来**的样子。合并去重就按这个比。

    ## 为什么按「打印结果」而不是按全字段

    以前按全字段（含 `detail`）比：`SD80` 有 5 行，其中两行的 `detail` 不同、
    其余字段全同，于是打成**两行一模一样的字**——`S(出错时)` 出现两次。
    用户看到的重复不是信息，是噪声；而且没有任何提示说「这两行哪里不一样」。

    清单视图本来就不打 `detail`，所以按打印结果合并**不丢信息**——差异在
    `--device SD80` 里逐行给出。合并后标 `×N` 的含义是「库里有 N 行印出来是
    这个样子」，跟「N 行完全一样」是两件事，别混。
    """
    if row.get("shape") == "register":
        # `设置侧` 不是枚举（最长 34 字），`CPU` 可能为空——都按**截断后**比，
        # 否则「打印一样、实际不同」的两行还是会被分开。
        return ("register", row.get("code"), row.get("name"),
                clip_text(row.get("setter") or "—", 12),
                clip_text(row.get("cpu") or "", 14))
    return ("fx5", row.get("code"), row.get("name"), row.get("rw") or "?",
            " ".join("%s%s" % (m.replace("FX5U/ FX5UC", "FX5U/UC"),
                               v.replace(" ", ""))
                     for m, v in (row.get("support") or {}).items()))


def _print_device_list(rows):
    """一族的紧凑清单：一行一个编号。返回**合并后**打出来的行数。

    「时钟继电器有哪几个」这种问题要看**整族**，`_print_device_rows` 每行四段
    会把 16 个时钟继电器打成 80 行，反而看不出规律。

    打出来一样的行只打一次：同一个 `SM80` 在 6 本手册里各印一遍，打六行只是
    噪声。合并后在末尾标 `×6`。去重按 `_device_list_projection`（打印结果），
    不按全字段——见那个函数的说明。
    """
    if not rows:
        return 0
    # 先按打印结果合并，再排版——列宽要按合并后的行算。
    merged = []
    index = {}
    for row in rows:
        sig = _device_list_projection(row)
        if sig in index:
            merged[index[sig]]["count"] += 1
            continue
        index[sig] = len(merged)
        merged.append({"row": row, "count": 1})

    w_code = min(max(len(m["row"]["code"]) for m in merged), 26)
    w_name = min(max(len(m["row"]["name"]) for m in merged), 34)

    for item in merged:
        row = item["row"]
        tail = "×%d" % item["count"] if item["count"] > 1 else ""
        if row.get("shape") == "register":
            # 没有 `R/W`，`设置侧` 顶那一列；`CPU` 是类别（ALL/Rn/RnP）不是型号。
            print("  %s  %s  %-12s %-14s %s"
                  % (clip_text(row["code"], w_code).ljust(w_code),
                     clip_text(row["name"], w_name).ljust(w_name),
                     clip_text(row.get("setter") or "—", 12),
                     clip_text(row.get("cpu") or "", 14), tail))
            continue
        # 型号名缩写要**一致**：只把 `FX5U/ FX5UC` 缩成 `U/UC` 会得到
        # `FX5S○ FX5UJ○ U/UC○`，前两个带前缀、第三个不带，读起来像三种粒度。
        support = " ".join(
            "%s%s" % (m.replace("FX5U/ FX5UC", "FX5U/UC"), v.replace(" ", ""))
            for m, v in (row.get("support") or {}).items())
        print("  %s  %s  %-4s %s%s"
              % (clip_text(row["code"], w_code).ljust(w_code),
                 clip_text(row["name"], w_name).ljust(w_name),
                 row.get("rw") or "?", support, tail))
    return len(merged)


def _symbol_matches(cell, want):
    """一览表「指令符号」格是否命中查询符号。

    一格常放多条：`LD=、AND=、OR=` 一行覆盖三个。所以除了整格相等，还要按
    `、`/`/` 拆开逐个比。**纯符号查询**（`=`、`+`）再比一次「去掉字母后的剩余」——
    `LD=` 的符号部分是 `=`，用户查 `=` 就该命中，否则「比较指令有哪几个」这个问题
    永远查不到。
    """
    if not want:
        return False
    if cell == want:
        return True
    pure = not re.search(r"[A-Za-z]", want)
    for token in re.split(r"[、/／]", cell):
        # `MOV(P)`、`+(P)(_U)` 的括号是变体标记，`LD=_U` 的 `_U` 也是。
        # 去掉之后 `LD=(_U)` 剩 `LD=`、`+(P)(_U)` 剩 `+`——符号部分才露出来。
        token = re.sub(r"\([^()]*\)", "", token.strip())
        token = re.sub(r"_[UP]$", "", token)
        if token == want:
            return True
        if pure and re.sub(r"[A-Za-z]", "", token) == want:
            return True
    return False


#: 中断表的一行里参与「内容是否相同」比较的字段。`page` 不算——同一张表印在
#: 不同手册的不同页，页号不同不代表内容不同。
_INTERRUPT_ROW_FIELDS = ("code", "cause", "priority", "order", "note", "content")

#: 错误代码表的一行里参与比较的字段。**`page` 同样不算**；`code` 也不比——
#: 查的就是同一个代码，比它恒真。
_ERROR_ROW_FIELDS = ("name", "cause", "fix")

#: 没有「名称」列的代码表，行数到多少才算**一览表**而不是页内提示。
#: 实测这类表的行数分布是 258 / 241 / 123 / 108 / 106 / **21** / 20 / 19 …
#: ——21 与 106 之间有 5 倍空档，50 落在空档里。见 `Catalog.error_codes`。
_ERROR_MAIN_MIN_ROWS = 50


def _strip_fig_alt(text):
    """`[图] 手册标题` → `[图]`。

    格印成图时 `_cell` 会把 `img` 的 alt 拼在后面，而这些手册的 alt 就是
    **手册标题**——印出来像答案（`名称：[图] MELSEC iQ-R 以太网用户手册`），
    其实是噪声。只剥开头的那个，中间出现的 `[图]` 不动。
    """
    text = text or ""
    return "[图]" if text.startswith("[图]") else text


def _row_signature(rows, fields):
    """若干行的指纹：逐行逐字段。同指纹 = 内容完全相同。

    **为什么不按行数比**：`SH081316CHN-S` 与 `SH082489CHN-H` 都是 25 行，
    但 `I44` 一个叫「模块之间同步中断」、一个叫「模块间同步中断」——行数
    相同、内容不同。按行数去重会把两条不同的说法并成一条。
    """
    return tuple(
        tuple((row.get(f) or "") for f in fields)
        for row in rows
    )


def _row_groups(entries, fields):
    """`[(book, rows)]` → 按内容分组，保持首次出现的顺序。

    同一份内容被多本手册收录时只留一组：`SH082489CHN-H`（可编程控制器CPU）
    与 `SH082494CHN-F`（过程CPU）的中断表逐字段完全相同；错误代码更常见——
    同一系列的应用篇与用户手册会把同一张表各印一遍。
    """
    groups = []
    index = {}
    for book, rows in entries:
        if not rows:
            continue
        sig = _row_signature(rows, fields)
        if sig in index:
            group = groups[index[sig]]
            group["keys"].append(book.key)
            group["rows_by_manual"][book.key] = rows
            continue
        index[sig] = len(groups)
        groups.append({
            "keys": [book.key],
            "series": book.meta.get("series") or [],
            "rows": rows,
            "rows_by_manual": {book.key: rows},
        })
    return groups


def _row_group_diff(a_rows, b_rows, fields):
    """两组的差异：`[(行号, 字段, A 值, B 值)]`；行数不同返回 `None`。

    行数不同就没法逐行对齐，**不硬比**——那只会产出一堆错位的「差异」。
    """
    if len(a_rows) != len(b_rows):
        return None
    out = []
    for i, (ra, rb) in enumerate(zip(a_rows, b_rows)):
        for field in fields:
            va, vb = ra.get(field) or "", rb.get(field) or ""
            if va != vb:
                out.append((i + 1, field, va, vb))
    return out


def _interrupt_signature(rows):
    """中断表的指纹。见 `_row_signature`。"""
    return _row_signature(rows, _INTERRUPT_ROW_FIELDS)


def _interrupt_groups(entries):
    """中断表分组。见 `_row_groups`。"""
    return _row_groups(entries, _INTERRUPT_ROW_FIELDS)


def _interrupt_group_diff(a_rows, b_rows):
    """中断表差异。见 `_row_group_diff`。"""
    return _row_group_diff(a_rows, b_rows, _INTERRUPT_ROW_FIELDS)


def _error_signature(rows):
    """错误代码表的指纹。见 `_row_signature`。"""
    return _row_signature(rows, _ERROR_ROW_FIELDS)


def _error_groups(entries):
    """错误代码表分组。见 `_row_groups`。"""
    return _row_groups(entries, _ERROR_ROW_FIELDS)


def _manual_id(text):
    """手册号的比较形态：`-`/`_` 视为同一个，不分大小写。

    同一本手册在三个地方有三种写法：

    * `mxml` 里的展示名 / `--list` 输出：`JY997D58701-AA`（`Catalog.key`）
    * 磁盘文件名：`JY997D58701_AA-C.msql`（`Catalog.stem`）
    * `<manual>` 元素：`JY997D58701`

    `--manual` 原来只认前两种，用户从文件夹里抄一个带下划线的过来就会得到
    「没有手册号」——而文件就在那儿。这与 `_page_url_variants` 是同一类问题：
    **同一个标识有多种写法，入口只收一种**。
    """
    return (text or "").strip().replace("_", "-").upper()


def _series_tokens(text):
    """系列名切成 ASCII 词：`MELSEC iQ-F` → `["melsec","iq","f"]`、`MELSEC-Q` → `["melsec","q"]`。

    `-`、空格都算词分隔符——`iQ-F` 里的 `-` 是分隔符，不是词的一部分，
    这样 `--series iQ-F` 与 `--series iQ` 都能说通。
    """
    return [t.lower() for t in re.split(r"[^0-9A-Za-z]+", text or "") if t]


def _book_matches_series(book, wanted):
    """手册的产品系列里有没有任一个 `wanted`。

    比的是 `<item @series>`（`MELSEC iQ-F`），**不是** `platform_series`
    （`MELSEC iQ-R_Series_SC`）——后者连 FX5 手册都写成 iQ-R。

    **按词比，不按子串**：`Q` 是 `iQ-R` 的子串，子串匹配会让 `--series Q`
    把 30 本 iQ-R 全带出来——用户问的是 Q 系列，拿到的是别的系列，而且
    不报错（`--list` 照常印一张表，看起来像是查到了）。这和
    `_book_matches_model` 里「`FX5U` 是 `FX5UJ` 的前缀」是同一个坑，那边
    早就按精确匹配办了。

    切不出 ASCII 词时（`控制器`、`エンジニアリング`）退回子串：系列名里混着
    中文/日文，按词比会一条也匹配不上——那是把一个「查不到」换成另一个
    「查不到」，不算修。
    """
    series = book.meta.get("series") or []
    for want in wanted:
        tokens = _series_tokens(want)
        if not tokens:
            if any((want or "").lower() in s.lower() for s in series):
                return True
            continue
        for name in series:
            have = set(_series_tokens(name))
            if all(token in have for token in tokens):
                return True
    return False


def _book_matches_model(book, wanted):
    """型号**精确**匹配 `<item @types>`。

    不做前缀匹配：`FX5U` 是 `FX5UJ`、`FX5UC` 的前缀，前缀匹配会让
    `--model FX5U` 把 FX5UJ / FX5UC 也算进来——那是三个不同型号。
    """
    models = {(m or "").upper() for m in (book.meta.get("models") or [])}
    return any(w.upper() in models for w in wanted)


def _shared_page_books(url, chosen, all_books):
    """除了 `chosen` 之外，还有哪几本手册有这一页。

    **为什么必须报**：`--page 05001` 只给页号时没法知道用户要哪一本，代码
    默默取第一个命中的手册。本机 7140 个不同页里 **5095 个（71.4%）在两本
    以上手册里重复**，平均 8.9 本，`text/05001.html` 在 **42 本**里都有。
    于是屏幕上那段正文可能来自一本完全不相干的手册，而输出里一个字都没提。

    这与 v1.99.0 的 `--page 15002` 是同一类问题往上挪了一层：那次是**页号
    写法**收不下，这次是**书号**根本没有入口。既然没法知道用户想要哪本，
    就退一步——**说清「上面是哪一本的、还有哪些本也有、怎么指定」**。
    """
    return [b for b in all_books if b.key != chosen.key and b.has_page(url)]


def _truncated_note(total, shown):
    """`--limit` 截断后补一句。**「共 N 行」必须用截断前的 N**。

    `--device-list SM --limit 5` 印「以「SM」开头的共 5 行」，本机其实
    **1748** 行；`--symbol "=" --limit 20` 印「有 20 行」，真实 **79**；
    `--instr "+"` 印「有 20 行」，真实 **209**；`--device 定位` 印
    「命中 20 行」，真实 **99**。四个命令的措辞都是「共 / 有 / 命中」——
    读起来就是总数，可它是 `--limit` 的默认值。

    这是 1.100.0 在 `--search` 修过的同一个毛病（**先截断再统计**），
    当时只修了 `--search`，没查别的命令。截断后的列表看起来完全正常，
    所以只能靠「这两个数该不该相等」去发现。
    """
    if total <= shown:
        return ""
    return "只显示前 %d 条，共 %d 条（`--limit %d` 看全部）" % (shown, total, total)


def _print_shared_page_note(chosen, others, total):
    # 提示走 stderr、正文走 stdout。不先 flush 的话，管道里 stderr 会抢在
    # 正文前面印出来，读起来像「先说有 42 本、然后才是正文」，顺序是反的。
    sys.stdout.flush()
    head = "、".join(b.key for b in others[:3])
    if len(others) > 3:
        head += " 等"
    print("这一页在 %d 本手册里都有，上面是 %s 的；另有 %d 本：%s"
          % (len(others) + 1, chosen.key, len(others), head), file=sys.stderr)
    print("指定手册用 `--manual %s`（`--list` 看全部 %d 本）。"
          % (others[0].key, total), file=sys.stderr)


def _select_books(books, args):
    """按 `--manual` / `--series` / `--model` 过滤。返回 `(books, 错误说明)`。

    三个条件是**与**关系：`--series iQ-F --model FX5U` = 「FX5 系列里覆盖 FX5U 的手册」。
    报错里的「已知系列」取自传入的**全量**列表，不是过滤后的残余。
    """
    all_books = books

    if args.manual:
        # `--list` 打印的是 `手册号-版本`（`JY997D58701-AA`），而 `--manual` 原来
        # 只认 `JY997D58701`——用户从 `--list` 复制过来必然「没有手册号」。两种都认。
        # 第三种写法是**磁盘文件名**里的下划线（`JY997D58701_AA-C.msql`），所以
        # 比较前统一成 `-` 且不分大小写。见 `_manual_id`。
        want = _manual_id(args.manual)
        books = [b for b in books
                 if want in (_manual_id(b.meta["manual"]), _manual_id(b.key))]
        if not books:
            return [], ("没有手册号 %s（`-`/`_` 与大小写都不计较；"
                        "`--list` 看全部 %d 本）" % (args.manual, len(all_books)))

    if args.series:
        wanted = _split_multi(args.series)
        books = [b for b in books if _book_matches_series(b, wanted)]
        if not books:
            known = sorted({s for b in all_books for s in (b.meta.get("series") or [])})
            return [], ("没有产品系列含「%s」的手册。本机已知系列：%s"
                        % (args.series, "、".join(known) or "（空）"))

    if args.model:
        wanted = _split_multi(args.model)
        books = [b for b in books if _book_matches_model(b, wanted)]
        if not books:
            return [], ("没有手册覆盖型号「%s」。**没查到不等于不存在**："
                        "手册的 `<item types>` 只列该手册针对的机型，"
                        "换一本手册可能就有。" % args.model)
    return books, None


def main(argv=None):
    # `cli_fail.JsonAwareParser`：`--json` 时参数错误也走 JSON。1.125.0 我原来在这里
    # 自己写了一份，写完才发现「12 个脚本都有这个问题」——`cli_fail.py` 存在的理由
    # 就是「同一件事写两遍会漂、写零遍会漏」，所以那份收上去了，这里直接用共享的。
    parser = cli_fail.JsonAwareParser(
        description="查本机 e-Manual 手册库（官方手册原文，只读）")
    version_info.add_version_argument(parser, "manual_index.py")
    parser.add_argument("--list", action="store_true", help="列出手册清单")
    parser.add_argument("--search", metavar="KW", help="在段落级索引里搜关键字")
    parser.add_argument("--page", metavar="URL",
                        help="取某页正文（URL 形如 text/0C05B.html）")
    parser.add_argument("--tables", metavar="URL",
                        help="取某页里的表，按网格输出（保留行列关系）")
    parser.add_argument("--instr", metavar="MNEMONIC",
                        help="查某条指令的操作数定义（如 DPLSY）")
    parser.add_argument("--symbol", metavar="SYM",
                        help="按符号查指令一览表（如 +、=、LD），纯符号指令只能这么查")
    parser.add_argument("--error", metavar="CODE",
                        help="按错误代码查（1080 / H1080 / 0x1080 都认）")
    parser.add_argument("--device", metavar="CODE",
                        help="查特殊继电器/特殊寄存器（SM51 / SD6020；不像编号时按名称关键字查）")
    parser.add_argument("--device-list", metavar="PREFIX",
                        help="列出以某前缀开头的全部编号（SM800 列一族，SM 列全部）")
    parser.add_argument("--latch", nargs="?", const="", metavar="CODE",
                        help="查**出厂默认锁存范围**：`M500` 判某点、`M` 列一族、"
                             "不给值则整表并排（机型 × 软元件族）")
    parser.add_argument("--range", metavar="CODE",
                        help="查**软元件使用范围**（这台机型支持到多少号）："
                             "`D1000` 判在不在、`D` 列范围。`X`/`Y` 的**进制不猜**："
                             "手册明写就按手册（FX5 是八进制）、编号含 `A`–`F` 按十六进制，"
                             "两条都不沾只给原文不判")
    parser.add_argument("--interrupt", nargs="?", const="", metavar="CODE",
                        help="中断指针编号 <=> 中断原因（I2；不给编号则列全表）")
    parser.add_argument("--variant-candidates", action="store_true",
                        help="重推变体表：名称层对齐 + 段落层单侧率，输出候选与结论")
    parser.add_argument("--manual", metavar="NO",
                        help="限定手册号，如 JY997D58901；不填则查全部中文手册")
    parser.add_argument("--series", metavar="TEXT",
                        help="按产品系列过滤（iQ-F / iQ-R / Q / L，子串匹配，"
                             "可并列 `iQ-F,iQ-R`）")
    parser.add_argument("--model", metavar="CODE",
                        help="按具体型号过滤（FX5U / R04CPU，精确匹配 `<item types>`）")
    parser.add_argument("--limit", type=int, default=20, help="每条查询的命中上限（默认 20）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse 的正常出口也是 `SystemExit`（`--help` 退 0、参数错退 2）。
        # 这里接住并返回码，让 `main()` **永远返回整数**——否则 `main([...])`
        # 的调用方（测试、别的脚本）得同时处理「返回值」和「异常」两种失败。
        code = exc.code if isinstance(exc.code, int) else EXIT_USAGE
        return code

    root = _root()
    if root is None:
        return _fail(
            args.json,
            "本机没有 e-Manual 手册库——这个目录不存在：" + DEFAULT_ROOT
            + "。装了 GX Works3 并从 e-Manual 下载过手册才会有；"
            "可以用 MITSUBISHI_MANUAL_ROOT 指定别的位置。",
            EXIT_READ)

    books = catalogs(root)
    # `--page` / `--tables` 要回答「这一页还在别的哪些本里」，那必须问**全量**，
    # 不是 `--manual` 过滤后的残余。`_select_books` 会就地替换 `books`，所以先留一份。
    all_books = books
    books, problem = _select_books(books, args)
    if problem:
        return _fail(args.json, problem, EXIT_USAGE)

    try:
        if args.variant_candidates:
            rows = _variant_candidates(books)
            _emit({"candidates": rows}, args.json)
            if not rows:
                # 退出码跟输出格式无关：`--json` 模式也要退 1。
                if not args.json:
                    print("没有名称层只差一处、且出现 2 次以上的词对。")
                return EXIT_THRESHOLD
            if not args.json:
                print("变体候选（名称层对齐 → 段落层单侧率）：\n")
                print("  %-20s %-6s %-6s %-6s %-6s %-6s %s"
                      % ("词对", "名称对", "只用A", "只用B", "都用", "单侧率", "结论"))
                for row in rows:
                    a, b = row["pair"]
                    print("  %-20s %-6d %-6d %-6d %-6d %5.0f%% %s"
                          % ("%s/%s" % (a, b), row["pairs"], row["only_a"],
                             row["only_b"], row["both"], row["ratio"] * 100,
                             row["verdict"]))
                print("\n名称对 ≠ 编号数：一个编号在两套表结构里各算一对"
                      "（`出错`/`错误` 今天 60 对 / 59 个编号）。"
                      "门槛：名称对 ≥%d 对；单侧率 ≥%.0f%%（低于就是噪声，"
                      "搜哪个词都能命中）。" % (_VARIANT_MIN_PAIRS,
                                              _VARIANT_MIN_ONE_SIDED * 100))
                print("第 3 关（两词指同一件事）、第 4 关（不是反义）机器判不了——"
                      "候选要人看原文才能收进 `_NAME_VARIANTS`。")
            return EXIT_OK

        if args.list:
            rows = []
            for book in books:
                counts = book.counts()
                rows.append({
                    "manual": book.key,
                    "title": book.title,
                    "language": book.meta["language"],
                    # 产品系列（`MELSEC iQ-F`）。**不是** `platform_series`
                    # （那个连 FX5 手册都写 `MELSEC iQ-R_Series_SC`）。
                    "series": book.meta.get("series") or [],
                    "projseries": book.meta.get("projseries") or [],
                    # 具体型号（`FX5S`/`FX5U`/`R04CPU`…），取自 `<item @types>`。
                    # 以前这里是空串：`_parse_mxml` 读的是不存在的 `<manual types>`。
                    "models": book.meta.get("models") or [],
                    "pages": counts["C"],
                    # 资源行数（含图片/CSS/gxr）。**不是页数**，单独给字段，
                    # 免得有人再把 47,355 当成 14,107 的替代品。
                    "rows": counts["C_rows"],
                    "toc": counts["T"],
                    "segments": counts["F"],
                })
            _emit({"root": str(root), "count": len(rows), "manuals": rows}, args.json)
            if not args.json:
                with_body = [r for r in rows if r["pages"]]
                print("手册库：%s" % root)
                print("清单 %d 本，其中 %d 本有正文（其余只登记了标题，正文没下载）"
                      % (len(rows), len(with_body)))
                print("%-16s %-6s %7s %7s %7s %-12s %s"
                      % ("手册号", "语言", "页", "资源行", "段", "系列", "标题"))
                for r in with_body:
                    print("%-16s %-6s %7d %7d %7d %-12s %s"
                          % (r["manual"], r["language"], r["pages"], r["rows"],
                             r["segments"],
                             (r["series"][0] if r["series"] else "—")[:12],
                             r["title"]))
                if args.series or args.model:
                    print("\n过滤后 %d 本（`--series %s` `--model %s`）"
                          % (len(rows), args.series or "-", args.model or "-"))
            return EXIT_OK

        if args.search:
            keyword = args.search.strip()
            # 词形变体（`出错`/`错误`）一起扫：本机有 24 本手册搜「出错代码」
            # 零命中、搜「错误代码」几十到几百段，只查一个词就等于只看半库。
            # 一句里有两个变体词时换法不止一种（`IP地址存储区域清除错误` →
            # `网络设置存储区域清除错误` / `…清除出错`），所以是**一组**写法。
            alts = _name_variants(keyword)
            keywords = [keyword] + alts
            hits = []
            # 名称行单独收一份，**不受 `--limit` 限制**：`出错代码` 全库 132 段
            # 名称行、前 20 段里一个都没有，只在前 20 段里挑就会得出「没有」。
            name_hits = []
            # 每个变体各记一份账。**不能合并成一个数**：`IP地址`/`网络设置`
            # 那两个异体加起来 300 段，用户没法拿它去换词。
            stat = {a: {"only": [], "both": 0, "total": 0} for a in alts}
            for book in books:
                got, counts, kept = book.search_multi(
                    keywords, args.limit, keep=_name_row_codes)
                for item in got.get(keyword, []):
                    hits.append({"manual": book.key, "title": book.title, **item})
                for item in kept.get(keyword, []):
                    name_hits.append({"manual": book.key, "title": book.title,
                                      **item})
                base = counts.get(keyword, 0)
                for a in alts:
                    n = counts.get(a, 0)
                    if not n:
                        continue
                    stat[a]["total"] += n
                    # 两边都命中就不报——那一本没有漏。
                    if base:
                        stat[a]["both"] += 1
                    else:
                        stat[a]["only"].append((book.key, n))
            # 名称行用 `name_hits`（不受 `--limit` 限制）来数，不用 `hits`。
            cand_books = {h["manual"] for h in name_hits}
            device_pages = _device_pages(
                [b for b in books if b.key in cand_books]) if cand_books else {}
            hits = hits[:args.limit]
            name_codes, name_rows, name_note = _name_row_note(
                name_hits, device_pages, shown=hits, query=keyword)
            _emit({"keyword": keyword, "count": len(hits), "hits": hits,
                   "variants": [dict(variant=a, **stat[a]) for a in alts],
                   "name_row_codes": name_codes,
                   "name_row_count": name_rows}, args.json)
            if not args.json:
                if not hits:
                    print("没搜到「%s」。" % keyword)
                    print("注意：这是段落级索引，命中就是一段；同义写法（`SD6020` / "
                          "「A/D转换」）要分别搜。", file=sys.stderr)
                for h in hits:
                    print("\n%s  %s  %s" % (h["manual"], h["url"], h["head"]))
                    print("  " + h["text"][:300])
                if hits:
                    # 每行开头就是书号，而 `--page` 只给页号时会在**第一个**有这页
                    # 的手册里取正文——本机 71% 的页号在两本以上重复，于是用户照
                    # 屏幕上那段查全文，拿到的是**另一本手册**的正文，而且旧版一个
                    # 字都不提。所以指路必须带书号。
                    print("\n看某一段的全文：`--page %s --manual %s`"
                          "（每行开头的书号要一起带上——同一页号常有多本手册都有）。"
                          % (hits[0]["url"], hits[0]["manual"]))
                if name_note:
                    print("\n%s" % name_note)
                for a in alts:
                    only, both = stat[a]["only"], stat[a]["both"]
                    if only:
                        # **`total` 是全库段数，不是这 N 本的合计**。原来直接把
                        # `total` 印在「另有 N 本手册…」后面，读起来是「这 N 本
                        # 合计 N 段」——实测 27 本只用「出错代码」的书合计 2850 段，
                        # 而全库 37 本（27 + 10 本两种都用的）才是 3785 段。
                        # 两个数都印，各说各的：这批的合计 + 全库的总数。
                        only_total = sum(c for _, c in only)
                        shown = "、".join("%s（%d 段）" % (k, c) for k, c in only[:5])
                        more = "" if len(only) <= 5 else "…等 %d 本" % len(only)
                        if hits:
                            print("\n另有 %d 本手册在「%s」下能搜到、在「%s」下**零命中**："
                                  "%s%s（这 %d 本合计 %d 段）。"
                                  % (len(only), a, keyword, shown, more,
                                     len(only), only_total))
                        else:
                            # 一句「没搜到」之后不能接着「另有」——那读起来像前面
                            # 有东西。这里明说是**换个写法就有**。
                            print("\n但「%s」在 %d 本手册里能搜到（这 %d 本合计 %d 段）："
                                  "%s%s。"
                                  % (a, len(only), len(only), only_total, shown, more))
                        if both:
                            # 全库总数只在有「两种都用」的书时才提——否则「全库」
                            # 与「这批」是同一个集合，说两遍只是噪声。
                            print("全库「%s」共 %d 段（%d 本 = 上面 %d 本 + %d 本两种都用）。"
                                  % (a, stat[a]["total"], len(only) + both,
                                     len(only), both))
                        # 措辞要准：不是「全库整本统一」——本机有 %d 本两种都用，
                        # 那些书两个词都搜得到。只说「这 %d 本一次都没有」。
                        both_note = ("（另有 %d 本两种都用）" % both) if both else ""
                        print("本机有 %d 本手册全书一次「%s」都没有%s，"
                              "所以只搜一个词会漏掉那 %d 本。"
                              % (len(only), keyword, both_note, len(only)))
                        print("换 `--search %s` 查那一批（两次结果不重复、都要看）。" % a)
            return EXIT_OK if hits else EXIT_THRESHOLD

        if args.page:
            # `--search` 印 `15002`、`--device` 印 `text/15002.html`——两种都收。
            # 只认一种的话，用户把屏幕上那串粘过来会得到「没有手册包含这一页」，
            # 而那一页其实在库里。
            for url in _page_url_variants(args.page):
                for book in books:
                    page = book.page(url)
                    if page is None:
                        continue
                    # `--manual` 没给时，这一页可能在几十本里都有——说清是哪本的。
                    others = ([] if args.manual
                              else _shared_page_books(url, book, all_books))
                    payload = {"manual": book.key, **page}
                    if others:
                        payload["also_in"] = [b.key for b in others]
                    _emit(payload, args.json)
                    if not args.json:
                        print("%s  %s" % (book.key, page["url"]))
                        print(page["text"])
                        if others:
                            _print_shared_page_note(book, others, len(all_books))
                    return EXIT_OK
            return _fail(args.json,
                         "没有手册包含这一页：%s\n"
                         "页号两种写法都收：`text/15002.html` 与 `15002`"
                         "（`--search` 印的是后者）。" % args.page,
                         EXIT_USAGE)

        if args.tables:
            for url in _page_url_variants(args.tables):
                for book in books:
                    tables = book.tables(url)
                    if tables is None:
                        continue
                    others = ([] if args.manual
                              else _shared_page_books(url, book, all_books))
                    payload = {"manual": book.key, "url": url,
                               "count": len(tables), "tables": tables}
                    if others:
                        payload["also_in"] = [b.key for b in others]
                    _emit(payload, args.json)
                    if not args.json:
                        print("%s  %s  %d 张表" % (book.key, url, len(tables)))
                        for table in tables:
                            print("\n表 %d（%d 列 × %d 行）"
                                  % (table["index"], table["cols"], table["rows"]))
                            _print_grid(table["grid"])
                        if others:
                            _print_shared_page_note(book, others, len(all_books))
                    return EXIT_OK
            return _fail(args.json,
                         "没有手册包含这一页：%s\n"
                         "页号两种写法都收：`text/15002.html` 与 `15002`。"
                         % args.tables,
                         EXIT_USAGE)

        if args.error:
            want = _norm_code(args.error)
            if not want:
                return _fail(args.json,
                             "「%s」不像错误代码——手册写 4 位十六进制，"
                             "如 `1080H`。" % args.error, EXIT_USAGE)
            entries = []
            for book in books:
                got = book.error_codes(want)
                if got:
                    entries.append((book, got))
            groups = _error_groups(entries)[:args.limit]
            rows = [
                {"manual": key, "title": next(b.title for b, _ in entries
                                              if b.key == key), **row}
                for group in groups
                for key in group["keys"]
                for row in group["rows_by_manual"][key]
            ]
            _emit({"code": want, "count": len(rows),
                   "shown": sum(len({tuple(r.get(f) or "" for f in _ERROR_ROW_FIELDS)
                                     for r in g["rows"]}) for g in groups),
                   "groups": [{"manuals": g["keys"], "series": g["series"],
                               "rows": g["rows"]} for g in groups],
                   "rows": rows}, args.json)
            if not rows:
                # 退出码跟输出格式无关：`--json` 模式也要退 1。
                if not args.json:
                    print("本机 %d 本手册里没有 %s。" % (len(books), want), file=sys.stderr)
                    print("**没查到不等于不存在**：错误代码全表在「CPU 模块用户手册"
                          "（硬件篇）」一类手册里，本机不一定装了。可以再用 "
                          "`--search \"%s\"` 或 `--tables` 核一遍。" % want,
                          file=sys.stderr)
                return EXIT_THRESHOLD
            if not args.json:
                for group in groups:
                    # 同一个代码常被同一系列的多本手册各印一遍，逐字段相同的
                    # 只打一份——`1800H` 原来打 8 段 40 行，其中 6 段几乎一样。
                    #
                    # 但**同一本手册里**也可能有两种说法：`4110H` 既是
                    # 「CPU模块相关出错」又是「在线模块更换出错」，是两件事。
                    # 原来只取 `rows[0]`，第二种说法直接消失——实测 51 组如此，
                    # 而文本输出就是用户看到的全部，丢掉就是答少了。
                    variants, seen = [], set()
                    for row in group["rows"]:
                        sig = tuple(row.get(f) or "" for f in _ERROR_ROW_FIELDS)
                        if sig in seen:
                            continue
                        seen.add(sig)
                        variants.append(row)
                    for at, row in enumerate(variants):
                        if at:
                            print("  ↑ 同一本手册里的另一种说法（%s）" % row["page"])
                        else:
                            print("\n%s  %s  %s  ｜ %s"
                                  % (group["keys"][0], row["page"], row["code"],
                                     "、".join(group["series"]) or "（系列未登记）"))
                            if len(group["keys"]) > 1:
                                print("  （另有 %d 本手册内容逐字段相同：%s）"
                                      % (len(group["keys"]) - 1,
                                         "、".join(group["keys"][1:])))
                        name = row["name"]
                        if not name:
                            # 三列主表没有名称列，名称折在原因里。别印「名称：」留白，
                            # 那读起来像「这个码没有名称」。
                            print("  名称：（这张表没有名称列，名称折在下面的原因里）")
                        elif name.startswith("[图]"):
                            # 名称格印成图时 `_cell` 会把 img 的 alt 拼进来，而这里的
                            # alt 是**手册标题**——印出来像答案，其实是噪声。
                            print("  名称：[图]（这一格印成图，文字版取不到——回原页看）")
                        else:
                            print("  名称：%s" % name)
                        print("  原因：%s" % row["cause"])
                        print("  处理：%s" % row["fix"])
                # 同一代码在不同系列里叫法不同是常态（FX5 `报警器检测` / iQ-R
                # `报警器ON`）。不说清会让人以为查到了两个错误。
                #
                # 但「名称相同、原因/处理措辞不同」也是常态——只列名称会让几个
                # 组看起来一模一样。所以按**名称**归并，再算出到底哪个字段不同。
                if len(groups) > 1:
                    by_name = {}
                    for group in groups:
                        by_name.setdefault(group["rows"][0]["name"] or "—", []).append(group)
                    print("\n同一代码在各手册里说法不同（%d 种名称 / %d 种内容）："
                          % (len(by_name), len(groups)))
                    for name, same in by_name.items():
                        manuals = [k for g in same for k in g["keys"]]
                        if len(same) == 1:
                            print("  · %-20s %d 本手册  %s"
                                  % (name[:20], len(manuals),
                                     "、".join(same[0]["series"]) or "—"))
                            continue
                        # 同名的几组差在哪些字段上
                        fields = set()
                        base = same[0]["rows"][0]
                        for other in same[1:]:
                            for field in _ERROR_ROW_FIELDS:
                                if (base.get(field) or "") != (other["rows"][0].get(field) or ""):
                                    fields.add({"name": "名称", "cause": "原因",
                                                "fix": "处理"}.get(field, field))
                        print("  · %-20s %d 本手册，%d 种写法（%s 措辞不同）"
                              % (name[:20], len(manuals), len(same),
                                 "、".join(sorted(fields)) or "—"))
                    print("  **按代码认，不要按名字认**——同一个错误在不同系列里"
                          "叫法不同，不是两个错误。")
            return EXIT_OK

        if args.latch is not None:
            query = (args.latch or "").strip()
            # 不给值 = 整表。现场问的是「我这台机型哪些区掉电保持」，那不是
            # 某一个族的问题；跑十二次 `--latch M` / `--latch D` … 才能拼出答案，
            # 而且拼出来的东西看不出「某机型根本没有这一行」。
            whole = not query
            prefix, number = (None, None) if whole else _split_latch_code(query)
            if not whole and prefix is None:
                return _fail(args.json,
                             "认不出软元件：%s——写成 `M500` / `D200` / `ST15`，"
                             "或只给族 `M`；不给值则整表并排。" % query,
                             EXIT_USAGE)
            wants = [w.upper() for w in _split_multi(args.model)] if args.model else []
            scanned, without, method = [], [], []
            for book in books:
                for table in book.latch_tables():
                    model = _latch_model(table["section"])
                    # `--model FX5U` 时书级过滤只筛到「这本书覆盖 FX5U」，筛不到
                    # 「这张表是谁的」——同一页上 FX5S/FX5UJ/FX5U 三张表的列结构
                    # 完全一样，不按小标题筛就会把 FX5S 的范围当成 FX5U 的。
                    if wants and model:
                        # **按 `/` 切开逐段比，不用子串**：`FX5U` 是 `FX5UJ` 的前缀，
                        # 子串匹配会把 FX5UJ 那张表也带出来——两个机型的范围不同
                        # （`M384` vs `M500`），带错了就是给错答案。
                        tokens = [t.strip().upper() for t in model.split("/")]
                        if not any(w in tokens for w in wants):
                            continue
                    if not table["has_range"]:
                        without.append({"manual": book.key, "title": book.title,
                                        "page": table["page"],
                                        "series": book.meta.get("series") or []})
                        # **行不能丢**：这张表没有「锁存范围」列，但它列的就是
                        # 「可锁存的软元件」——在里面 = 可锁存，还写着能设哪几种
                        # 锁存类型、怎么设。以前只把书名记进 `without`，于是
                        # `--latch M --series iQ-R` 答「没有出厂默认范围表」，
                        # 读者以为手册什么都没说。
                        method.append({"book": book, "table": table, "model": model})
                        continue
                    scanned.append({"book": book, "table": table, "model": model})
            if whole:
                return _latch_whole(scanned, without, method, args)
            rows, range_tables = [], []
            for item in scanned:
                book, table, model = item["book"], item["table"], item["model"]
                range_tables.append(table)
                for row in table["rows"]:
                    if prefix not in row["devices"]:
                        continue
                    cell = row["ranges"][row["devices"].index(prefix)]
                    bounds = _latch_bounds(cell, prefix)
                    if bounds is None:
                        # `[图]` 与「认不出」在这里是同一种事实：**没数值**。
                        # 说成「不锁存」就是拿缺省当否定证据。
                        status, low, high = "unknown", None, None
                    elif number is None:
                        status, low, high = "range", bounds[0], bounds[1]
                    else:
                        low, high = bounds
                        status = "in" if low <= number <= high else "out"
                    rows.append({"manual": book.key, "title": book.title,
                                 "page": table["page"],
                                 "section": table["section"], "model": model,
                                 "device": row["device"], "range": cell,
                                 "kind": row["kind"], "status": status,
                                 "low": low, "high": high,
                                 "notes": row.get("notes") or []})
            # 只有「设置方法」的那几张表也要按族匹配。**不并进 `rows`**：
            # 那些行的 `range` 根本不存在，混进去会让 `status` 变成第四个取值，
            # 读者分不清「没数值」和「没这一列」。
            method_rows = []
            for item in method:
                book, table, model = item["book"], item["table"], item["model"]
                for row in table["rows"]:
                    if prefix not in row["devices"]:
                        continue
                    method_rows.append({"manual": book.key, "title": book.title,
                                        "page": table["page"],
                                        "section": table["section"], "model": model,
                                        "device": row["device"], "how": row["how"],
                                        "kind": row["kind"],
                                        "notes": row.get("notes") or []})
            # **先定结论，再按格式印**：退出码跟输出格式无关。原来 `--json`
            # 在 `not rows` 之前就 return，于是 `--latch X0 --json` 退 0
            # （因为 iQ-R 那 7 本也有表），文本模式退 1——同一个事实两种答案。
            #
            # 四种结论要**按顺序**判，混着判会给错答案：
            # ① 扫到了「带范围列」的表，且里面有这一族 → 给出厂默认范围；
            # ② 只有「设置方法」表，但这一族**在**里面 → 可锁存、没默认值；
            # ③ 表有，但哪一张里都没这一族 → 族问错了（`X0`）；
            # ④ 什么都没有 → 这一堆书里根本没有锁存表。
            #
            # ②③ 分开是为了修一个「同一个事实两种答案」：`--latch X0` 带
            # `--series iQ-F` 说「没有这一族」退 1，带 `--series iQ-R` 却说
            # 「没有出厂默认范围表」退 0——X0 在两边都不在表里，答案该一样。
            if rows:
                outcome = "ranges"
            elif method_rows:
                outcome = "method"
            elif scanned or method:
                outcome = "no_family"
            else:
                outcome = "nothing"
            known = []
            for table in range_tables + [m["table"] for m in method]:
                for row in table["rows"]:
                    for dev in row["devices"]:
                        if dev not in known:
                            known.append(dev)
            if args.json:
                payload = {"query": query, "prefix": prefix, "number": number,
                           "count": len(rows), "rows": rows,
                           "method_rows": method_rows,
                           "no_default_range": without, "outcome": outcome}
                if outcome == "no_family":
                    payload["families"] = sorted(known)
                _emit(payload, True)
                return (EXIT_OK if outcome in ("ranges", "method")
                        else EXIT_THRESHOLD)
            if outcome == "no_family":
                return _fail(args.json,
                             "锁存表里没有「%s」这一族。\n"
                             "表里有的族：%s\n"
                             "**没列出来不等于「不锁存」**：这张表只列"
                             "「可锁存」的族，`X`/`Y` 这类本来就不在其中。"
                             % (query, "、".join(sorted(known)) or "（空）"),
                             EXIT_THRESHOLD)
            if outcome == "nothing":
                return _fail(args.json, "这几本手册里没有「可锁存的软元件」表。",
                             EXIT_THRESHOLD)
            if outcome == "method":
                print("%s ｜ 可锁存，但手册**没给出厂默认范围**" % query)
                _print_latch_method(method_rows)
                print()
                print("**「可锁存」不等于「默认锁存」**：这几本只写设置方法"
                      "（在里面就说明这一族能锁存），实际范围由**工程参数**决定，"
                      "本工具读不到。")
                return EXIT_OK
            print("%s ｜ 出厂默认锁存范围" % query)
            done = set()
            for row in rows:
                key = (row["manual"], row["page"])
                if key not in done:
                    done.add(key)
                    print("  手册 %s（%s）｜ %s"
                          % (row["manual"], row["title"], row["page"]))
                if row["status"] == "in":
                    verdict = "锁存（%s）" % row["kind"]
                elif row["status"] == "out":
                    verdict = "不锁存（%s 不在 %s 内）" % (query, row["range"])
                elif row["status"] == "range":
                    verdict = "锁存范围（%s）" % row["kind"]
                else:
                    verdict = "取不到（手册这一格是图，**别当成「不锁存」**）"
                print("    %-12s %-14s %s"
                      % (row["model"] or row["device"], row["range"], verdict))
                for mark, text in row.get("notes") or []:
                    print("      %s %s" % (mark, text))
            print()
            print("**出厂默认 ≠ 本工程**：锁存范围在「参数 → 软元件设置」里可改，"
                  "本工具读不到工程的这项设置。")
            if without:
                series = []
                for item in without:
                    for name in (item["series"] or []):
                        if name not in series:
                            series.append(name)
                print()
                print("另有 %d 本手册的同名表**没有「锁存范围」列**（%s）——"
                      "只写「设置锁存范围」，没有出厂默认值。"
                      % (len(without), "、".join(series) or "系列未登记"))
                print("  「未列出」不等于「不锁存」：那几本里的实际范围由工程参数决定。")
            if method_rows:
                print()
                print("这几本也把 %s 列在「可锁存的软元件」表里"
                      "（只写设置方法、没有出厂默认范围）：" % query)
                _print_latch_method(method_rows)
            return EXIT_OK

        if args.range is not None:
            query = args.range.strip()
            symbol, digits = _split_scope_code(query)
            if symbol is None:
                return _fail(args.json,
                             "认不出软元件：%s——写成 `D1000` / `X1777` / `M` / "
                             "`SA\\X0`。" % query, EXIT_USAGE)
            hits, scanned_books = [], 0
            for book in books:
                tables = book.device_scopes()
                if not tables:
                    continue
                scanned_books += 1
                radix_table = book.device_radix()
                for table in tables:
                    twins = _scope_twins(table["rows"])
                    for row in table["rows"]:
                        if row["symbol"] != symbol:
                            continue
                        bounds = (row["low"], row["high"])
                        radix, basis = _scope_radix(
                            symbol, bounds, radix_table, twins.get(symbol))
                        status, value, low_num, high_num = _scope_verdict(
                            bounds, digits, radix)
                        hits.append({"manual": book.key, "title": book.title,
                                     "page": table["page"], "model": row["model"],
                                     "symbol": symbol, "range": row["range"],
                                     "radix": radix, "radix_basis": basis,
                                     "status": status, "value": value,
                                     "low": row["low"], "high": row["high"],
                                     "low_num": low_num, "high_num": high_num,
                                     "bare_low": row.get("bare_low") or "",
                                     "notes": row.get("notes") or []})
            # 先定结论，再按格式印——两种格式同一个退出码（1.102.2 起的老规矩）。
            # 「这本手册没给进制」不是错误，是**答案的一部分**：退 0，并把话说清。
            if not hits:
                if not scanned_books:
                    print("这几本手册里没有「软元件使用范围」表。", file=sys.stderr)
                else:
                    known = []
                    for book in books:
                        for table in book.device_scopes():
                            for row in table["rows"]:
                                if row["symbol"] not in known:
                                    known.append(row["symbol"])
                    print("使用范围表里没有「%s」这一族。" % query, file=sys.stderr)
                    print("表里有的族：%s" % ("、".join(sorted(known)) or "（空）"),
                          file=sys.stderr)
                    print("**没列出来不等于「不支持」**：这张表只列软元件，"
                          "`K`/`H` 这类常数不在其中。", file=sys.stderr)
                return EXIT_THRESHOLD
            if args.json:
                _emit({"query": query, "symbol": symbol, "digits": digits,
                       "count": len(hits), "rows": hits}, True)
                return EXIT_OK
            radixes = {row["radix"] for row in hits if row["radix"] is not None}
            head = "%s ｜ 软元件使用范围" % query
            if digits and len(radixes) == 1 and sorted(radixes)[0] != 10:
                radix = sorted(radixes)[0]
                try:
                    head += "（%d 进制 → 十进制 %d）" % (radix, int(digits, radix))
                except ValueError:
                    pass
            print(head)
            # 能判的逐行印，判不了的收成一句。不这么做的话，问 `D1000` 会被七本
            # iQ-R 的「判不了」淹掉——而那两行 FX5 才是用户要的答案。
            decided = [r for r in hits if r["status"] is not None]
            undecided = [r for r in hits if r["status"] is None]
            shown = decided or undecided
            done = set()
            for row in shown:
                key = (row["manual"], row["page"])
                if key not in done:
                    done.add(key)
                    print("  手册 %s（%s）｜ %s"
                          % (row["manual"], row["title"], row["page"]))
                print(("    %-24s %-18s %s"
                       % (row["model"] or "—", row["range"],
                          _range_verdict_text(row, digits))).rstrip())
                # 脚注跟行一起印。iQ-R 那几张的列头写着 `使用范围 *1`，`*1` 是
                # 「R120 装扩展 SRAM 卡盒时的最大点数」——不印这句，读者会把它
                # 当成通用上限。
                for mark, text in row.get("notes") or []:
                    print("      %s %s" % (mark, text))
            # 下界写成裸符号的行要**单独交代**：`SW～SW9A61FF` 手册没写 `SW0`，
            # 我们按 `SW0` 比——这是推断，不能让读者以为手册真写了 0。
            # 收成一段而不是逐行加注：同一本书里往往整族都这么写，逐行说就是噪声。
            bare = [r for r in shown if r.get("bare_low")]
            if bare:
                marks = sorted({r["bare_low"] for r in bare})
                pages = []
                for row in bare:
                    tag = "%s｜%s" % (row["manual"], row["page"])
                    if tag not in pages:
                        pages.append(tag)
                print()
                print("  有 %d 行把下界写成了**裸符号**（%s），本工具按 `%s0` 比——"
                      "**这是推断，不是手册原文**：同一本手册的另一页写作 "
                      "`%s0～…`，两种写法指同一个范围。原文：%s"
                      % (len(bare), "、".join("`%s～…`" % m for m in marks),
                         marks[0], marks[0],
                         "、".join(pages[:3]) + ("…" if len(pages) > 3 else "")))
            # 脚注印出来了，还得说清它**影响结论**：`*1` 那种「装了扩展 SRAM
            # 卡盒时的最大点数」一出现，「超出范围」就只对装了卡盒的机型成立。
            # 不点破的话，读者会把结论当成对所有机型都成立。
            if any(r.get("notes") for r in shown):
                print()
                print("  **带上限脚注的行，结论只在那条脚注的前提下成立**："
                      "iQ-R 那几张的 `*1`/`*2` 说的是「装扩展 SRAM 卡盒时的最大点数」，"
                      "没装卡盒的机型到不了这个数——所以「超出范围」不等于"
                      "「这个型号一定不支持」，要按你实际机型的前提读。")
            if decided and undecided:
                pages = []
                for row in undecided:
                    tag = "%s｜%s" % (row["manual"], row["page"])
                    if tag not in pages:
                        pages.append(tag)
                print()
                print("另有 %d 张表**判不了**（没有进制表、范围是全数字、表内也没有"
                      "同值的十六进制对照组）：%s"
                      % (len(pages), "、".join(pages[:4])
                         + ("…" if len(pages) > 4 else "")))
                print("  「判不了」不等于「不支持」——那几本手册没写 `%s` 是几进制，"
                      "表内也没有上限同值的十六进制族可对照，拿十进制硬比就是猜。"
                      "要看原文加 `--series` 收窄。" % symbol)
            elif undecided and not decided:
                # 全是「判不了」时也必须说这句：满屏「判不了」最容易被读成
                # 「这些型号都不支持」——那是把「我没法判」当成了否定证据。
                print()
                print("**「判不了」不等于「不支持」**：上面每一行都给的是手册原文范围，"
                      "只是这几本手册没写 `%s` 是几进制（只有 FX5 手册有「符号→进制」表），"
                      "表内也没有上限同值的十六进制族可对照。" % symbol)
                print("  要判在不在里面，得先知道进制——本工具不替你猜。")
            print()
            # 全是「判不了」时，上面那段已经把话说完了——再让 `_range_radix_note`
            # 说一遍同样的意思就是噪声。
            note = _range_radix_note(hits, symbol, digits) if decided else ""
            if note:
                print(note)
                print()
            print("**给的是这个型号的上限，不是本工程用到了多少**："
                  "实际用了多少看「软元件使用一览」或工程参数。")
            return EXIT_OK

        if args.device:
            query = args.device.strip()
            want = _norm_device(query)
            alts = [] if want else _name_variants(query)
            hits = []
            alt_hits = {a: [] for a in alts}
            by_code = {}
            for book in books:
                # 像编号就按编号查（含区间）；不像编号就当名称关键字——「电池过低
                # 是哪个特殊继电器」这种问法，用户手里没有编号。
                if want:
                    for row in book.devices(want=want):
                        hits.append({"manual": book.key, "title": book.title, **row})
                    continue
                # 名称查询：**只扫一遍**，查询词与所有异体一起筛。分几遍扫会把
                # 4438 行的解析做几遍（1.2s → 2.4s），而解析是这里唯一的成本。
                # 这一遍顺手攒「同一编号的全部叫法」——字典不大（4438 行），
                # 但能回答「这一族在别的手册里还叫什么」，那是词对表装不下的。
                for row in book.devices():
                    item = {"manual": book.key, "title": book.title, **row}
                    info = by_code.setdefault((row.get("shape"), row["code"]), {}) \
                        .setdefault(row["name"], {"books": set(), "details": set(),
                                                  "contents": set()})
                    info["books"].add(book.key)
                    info["details"].add(row.get("detail") or "")
                    content = (row.get("content") or "").strip()
                    if content and content != "[图]" and len(content) >= 4:
                        info["contents"].add(content)
                    if query in row["name"]:
                        hits.append(item)
                        continue
                    # 一行可能同时被多个异体命中（`IP地址存储区域清除错误` 的两个
                    # 换法只差最后一个词），每个异体各自记账——提示是「换这个词能
                    # 查到」，两个词都能查到就该报两次。
                    for a in alts:
                        if a in row["name"]:
                            alt_hits[a].append(item)
            # 命中分两种：逐字命中 / 落在区间里。`code` 印的是区间原文，
            # 不带这个标记的话，输出里根本没有用户查的那个号（见 `_span_of`）。
            if want:
                for item in hits:
                    span = _span_of(item["code"], want)
                    item["match"] = "range" if span else "exact"
                    if span:
                        item["span"] = span
            # 词形变体提示：只在这一查看不到的那批上说话，不猜、不合并结果。
            variant_notes = []
            if alts:
                seen = {(h["manual"], h["page"], h["code"]) for h in hits}
                for a in alts:
                    extra = [h for h in alt_hits[a]
                             if (h["manual"], h["page"], h["code"]) not in seen]
                    if not extra:
                        continue
                    alt_books = {h["manual"] for h in extra}
                    # 「两种都有」的手册数要数出来：不能说「整本统一」——那是
                    # 只对 `出错`/`错误` 在 SM/SD 名称层验过的结论，换一对词就
                    # 未必成立（`函数`/`功能` 就有 3 本两种都用）。
                    both = {h["manual"] for h in hits} & alt_books
                    # 只在真有「两种都有」的手册时才提，避免打出「另有 0 本」。
                    both_note = ("（另有 %d 本两种写法都有）" % len(both)) if both else ""
                    variant_notes.append(
                        "另有 %d 行只在「%s」这种写法下能查到，来自 %d 本手册%s。\n"
                        "换 `--device %s` 查那一批（两次结果不重复、都要看）。"
                        % (len(extra), a, len(alt_books), both_note, a))
            # 同一编号在别的手册里还叫别的名字。**只在名称查询时报**：按编号查时
            # 全部行都在 `hits` 里，「各手册差异」那一段已经数出「有 N 种名称」。
            other_names = [] if want else _other_names(
                hits, [h for a in alts for h in alt_hits[a]], by_code)
            if want:
                # 整格就是这个编号的排最前，区间行（`SD1220～SD1226`）排后面。
                hits.sort(key=lambda r: (r["code"].upper().replace(" ", "") != query.upper().replace(" ", ""),
                                         len(r["code"])))
            # 总数必须在截断**之前**数：`--device 定位` 真实 99 行，默认
            # `--limit 20` 一截就印成「命中 20 行」，读起来像「手册里只有 20 行」。
            total_rows = len(hits)
            total_groups = len(_group_device_hits(hits))
            range_spans = []
            range_rows = 0
            for item in hits:
                if item.get("match") == "range":
                    range_rows += 1
                    if item["span"] not in range_spans:
                        range_spans.append(item["span"])
            hits = hits[:args.limit]
            _emit({"device": query, "count": total_rows, "shown": len(hits),
                   "rows": hits,
                   "other_names": [
                       {"code": code,
                        "same": [{"name": n, "books": c} for n, c in same],
                        "different": [{"name": n, "books": c} for n, c in diff],
                        "unknown": [{"name": n, "books": c} for n, c in unsure]}
                       for code, same, diff, unsure in other_names]}, args.json)
            if not hits:
                # 退出码跟输出格式无关：**`--json` 模式也要退 1**。以前这段写在
                # `if not args.json:` 里面，于是脚本查一个不存在的编号拿到 0
                # （「成功」），而人工查同一个编号拿到 1（「没查到」）——同一个
                # 事实两种答案，脚本没法用它做存在性判断。
                if not args.json:
                    # 原来写的是「本机 97 本手册里没有 M500」——**这句是假的**：
                    # 同一份索引里 `--search "M500"` 能搜到「M500～M7679 锁存(1)
                    # 或锁存(2)」。设备表只收逐号列出的 SM/SD，普通软元件按范围
                    # 印在别的表里，把「这张表里没有这一行」说成「手册里没有」，
                    # 就是拿缺省当否定。
                    print("本机的设备表（SM/SD 一览）里没有「%s」这一行。" % query,
                          file=sys.stderr)
                    print("**别读成「手册里没有 %s」**：设备表只收逐号列出的特殊"
                          "继电器/寄存器，`M`/`X`/`Y`/`D` 这些普通软元件在手册里"
                          "按**范围**印，不逐号成行。" % query, file=sys.stderr)
                    print("**没查到不等于不存在**，三条边界：", file=sys.stderr)
                    print("  ① `--device` 认三种表结构：FX5 的"
                          "「支持的CPU模块 + R/W」、iQ-R/iQ-L/MX 的"
                          "「详细内容 + 设置侧 + CPU」，以及只印"
                          "「编号 + 名称/内容」的。", file=sys.stderr)
                    print("  ② **轴别表不解析**：`编号|编号|编号|编号|名称…` 那种"
                          "把轴横过来放的表（FX5 指令篇定位软元件表）不收，"
                          "那些编号在应用篇的型号列表里另有。", file=sys.stderr)
                    print("  ③ 特殊继电器一览印在「CPU 模块用户手册（硬件篇）」一类"
                          "手册里，本机不一定装了。", file=sys.stderr)
                    if want:
                        # `SM800` 这种「一族的前缀」被当成整号查，必然落空——
                        # 而 `--device-list SM800` 有 9 行（`SM8000`～）。原来只
                        # 指了 `--search`，那给的是「哪一页提到过」，不是这一族。
                        print("如果是要看以它开头的**一族**（`SM800` → `SM8000`），"
                              "用 `--device-list %s`——`--device` 只认整号或区间。"
                              % query, file=sys.stderr)
                    # 普通软元件（`M500`/`D200`）走的是**名称查询**这条路，`want`
                    # 是 `None`，所以这条提示不能写在 `if want:` 里面——写在里面
                    # 就正好漏掉唯一需要它的那类查询。
                    prefix, _number = _split_latch_code(query)
                    if prefix and prefix not in ("SM", "SD"):
                        print("要问「%s 掉电是否保持」，用 `--latch %s`——"
                              "锁存表按机型分列了出厂默认范围。" % (query, query),
                              file=sys.stderr)
                    print("可以再用 `--search \"%s\"` 核一遍。" % query, file=sys.stderr)
                return EXIT_THRESHOLD
            if not args.json:
                shapes = {r.get("shape") for r in hits}
                if shapes == {"fx5"}:
                    legend = ("○ 支持 / × 不支持；R 读取专用 / W 写入专用 / R/W 读写")
                elif shapes == {"register"}:
                    legend = ("`设置侧`：S=系统侧设置 / U=用户侧设置 / U/S=双方；"
                              "`CPU` 是类别（ALL/Rn/RnP/RnPSF）不是具体型号")
                elif shapes == {"brief"}:
                    legend = ("这张表只印了编号和名称/内容，**没印支持矩阵也没有 R/W**"
                              "——空着是「表里没有这一列」，不是「不支持」")
                else:
                    legend = ("三种表结构混在一起——FX5 用 ○/× + R/W，"
                              "iQ-R/iQ-L/MX 用 `设置侧` + `CPU` 类别，"
                              "还有只印编号和名称/内容的，别互相套")
                groups = _group_device_hits(hits)
                print("「%s」命中 %d 行 / %d 段（%s）："
                      % (query, total_rows, total_groups, legend))
                if range_rows:
                    # `code` 印的是区间原文，不点明的话输出里没有用户查的那个号。
                    shown_spans = "、".join(range_spans[:3])
                    if len(range_spans) > 3:
                        shown_spans += " 等 %d 段" % len(range_spans)
                    print("其中 %d 行是**区间命中**：手册只写区间（%s），没有逐号列。"
                          "「%s」落在段内，但**段内各号未必同名同内容**——"
                          "拿不准就 `--page` 看原文。"
                          % (range_rows, shown_spans, query))
                _print_device_rows(groups)
                note = _truncated_note(total_rows, len(hits))
                if note:
                    print(note)
                for line in _device_same_book_variants(groups):
                    print("\n%s" % line)
                report = _device_group_report(hits)
                if report:
                    print("\n各手册差异（同一编号 + 同一名称之间比，"
                          "逐字段相同的已并段）：")
                    for line in report:
                        print(line)
                if variant_notes:
                    for note in variant_notes:
                        print("\n%s" % note)
                if other_names:
                    alias = [(code, same + unsure) for code, same, _d, unsure
                             in other_names if same or unsure]
                    other = [(code, diff) for code, _s, diff, _u in other_names if diff]
                    if alias:
                        print("\n同一编号在别的手册里还叫别的名字"
                              "（名称里没有「%s」，所以没出现在上面）：" % query)
                        for code, rest in alias[:_OTHER_NAMES_SHOWN]:
                            print("  %s → %s" % (code, " ｜ ".join(
                                "%s（%d 本）" % (name, n) for name, n in rest)))
                        if len(alias) > _OTHER_NAMES_SHOWN:
                            print("  …共 %d 个编号（`--json` 有全部）" % len(alias))
                        print("**这不是两个继电器**：同一个编号改了叫法。"
                              "按编号查会把所有叫法一起列出。")
                    if other:
                        print("\n**名称差很远，未必是同一个东西**"
                              "（`详细`/`内容` 都对不上）：")
                        for code, rest in other[:_OTHER_NAMES_SHOWN]:
                            print("  %s → %s" % (code, " ｜ ".join(
                                "%s（%d 本）" % (name, n) for name, n in rest)))
                        if len(other) > _OTHER_NAMES_SHOWN:
                            print("  …共 %d 个编号（`--json` 有全部）" % len(other))
                        print("**同一个编号不等于同一个东西**：可能是不同系列里编号"
                              "撞车，也可能只是改写——看 `--device <编号>` 的 "
                              "`内容` 列再下结论。")
                # 这条必须放最后：它是「下一步还能查什么」，不是结论。
                prose = _device_prose_note(hits, query, bool(want))
                if prose:
                    print("\n%s" % prose)
            return EXIT_OK

        if args.interrupt is not None:
            want = None
            if args.interrupt.strip():
                want = _norm_interrupt(args.interrupt)
                if want is None:
                    return _fail(args.json,
                                 "「%s」不像中断指针——手册写 `I` + 数字，"
                                 "如 `I2`、`I28`。" % args.interrupt,
                                 EXIT_USAGE)
            rows = []
            entries = []
            for book in books:
                got = book.interrupts(want)
                entries.append((book, got))
                series = book.meta.get("series") or []
                for row in got:
                    # 标记挂**两份**：`rows` 是给 `--json` 的新 dict，而文本模式
                    # 打印的是 `groups[i]["rows"]`——那是 `got` 里的原对象。
                    # 只挂一边的话，JSON 有、屏幕上没有（这里第一次就踩了）。
                    # 指纹只取 `_INTERRUPT_ROW_FIELDS`，多两个键不会把同一张表
                    # 拆成两组。
                    if want is not None:
                        span = _span_of(row["code"], want, _norm_interrupt)
                        row["match"] = "range" if span else "exact"
                        if span:
                            row["span"] = span
                    item = {"manual": book.key, "title": book.title,
                            "series": series,
                            "models": book.meta.get("models") or [],
                            **row}
                    rows.append(item)
            groups = _interrupt_groups(entries)
            _emit({"interrupt": args.interrupt.strip(), "count": len(rows),
                   "groups": [{"manuals": g["keys"], "series": g["series"],
                               "rows": g["rows"]} for g in groups],
                   "rows": rows}, args.json)
            if not rows:
                # 退出码跟输出格式无关：`--json` 模式也要退 1。
                if not args.json:
                    print("本机 %d 本手册里没有中断指针 %s 的编号表。"
                          % (len(books), args.interrupt), file=sys.stderr)
                    print("**没查到不等于不存在**：iQ-R 与 FX5 的编号范围不同"
                          "（`I50～I1023` vs `I50～I177`），别互相套。", file=sys.stderr)
                return EXIT_THRESHOLD
            if not args.json:

                def _group_head(group):
                    """一组表打一行出处。多本手册内容相同时把它们并列出来。"""
                    first = group["keys"][0]
                    series = "、".join(group["series"]) or "（系列未登记）"
                    page = group["rows"][0]["page"]
                    print("  %s  %s  ｜ %s" % (first, page, series))
                    if len(group["keys"]) > 1:
                        print("    （另有 %d 本手册内容逐字段相同：%s）"
                              % (len(group["keys"]) - 1,
                                 "、".join(group["keys"][1:])))

                if want is None:
                    # 逐字段相同的表只打一份：`SH082489CHN-H` 与 `SH082494CHN-F`
                    # 是两本手册印了同一张表，打两遍只是噪声。
                    total = sum(len(g["rows"]) for g in groups)
                    with_table = len([e for e in entries if e[1]])
                    print("中断指针编号表（%d 行，%d 本手册有表，%d 种内容）："
                          % (total, with_table, len(groups)))
                    for group in groups:
                        _group_head(group)
                        for row in group["rows"]:
                            if row["content"] and not row["priority"]:
                                # 「按编号段给一句说明」那种表：一行盖一段
                                # （`I0～I15`），没有优先度也没有顺序，塞进
                                # 定宽表只会变成一排空格。
                                print("    %-14s %s" % (row["code"], row["cause"]))
                                print("      %s" % row["content"])
                                continue
                            relay = (_interrupt_disable(row["code"], group["series"])
                                     or "—")
                            print("    %-14s %-26s 优先度%-7s 顺序%-6s 禁止位 %s"
                                  % (row["code"], row["cause"][:26],
                                     row["priority"] or "—", row["order"] or "—",
                                     relay))
                else:
                    def _one_interrupt(row, series):
                        print("    %s" % row["code"])
                        if row.get("span"):
                            # 整行只印 `I50～I177` 的话，输出里没有用户查的号。
                            print("    （%s 落在 %s 内；下面几行是**这一段的整体值**，"
                                  "不是这一个号的值）"
                                  % (args.interrupt.strip(), row["span"]))
                        print("  中断原因：%s" % row["cause"])
                        if row["priority"] or row["order"]:
                            print("  优先度：%s   优先顺序：%s"
                                  % (row["priority"] or "—", row["order"] or "—"))
                        else:
                            # 这张表本来就没有优先度/顺序两列——写「空」会被
                            # 读成「手册没规定」，而事实是「这一版表不印」。
                            print("  优先度/顺序：本表未列")
                        if row["content"]:
                            print("  说明：%s" % row["content"])
                        relay = _interrupt_disable(row["code"], series)
                        if relay:
                            print("  禁止中断位：%s（置 ON 即禁止这一组中断）" % relay)
                        elif _is_fx5_family(series):
                            print("  禁止中断位：手册未列——这一组没有单独的禁止位")
                        else:
                            # 这里以前会说「这一组没有单独的禁止位」，等于把
                            # FX5 的表当成通用规则。iQ-R 用 `DI`/`EI` 与模块参数。
                            print("  禁止中断位：本手册未给——`SM8050` 系是 **FX5** 的编号，"
                                  "别套到本系列上")
                        if row["note"]:
                            print("  备注：%s" % row["note"])

                    for group in groups:
                        # **一段里可能有多行**：同一本手册里同一个编号会同时出现在
                        # 「按编号段给一句说明」和「逐号一览」两张表里。以前这里
                        # 取 `group["rows"][0]`，第二种说法整段消失——1.112.0 在
                        # `--error` 上刚踩过同一个 `rows[0]` 的坑。
                        if len(group["rows"]) > 1:
                            # 逐号那一行（有优先度/顺序）比「按段说明」更贴近
                            # 用户问的那个号，先印它。
                            ordered = sorted(
                                group["rows"],
                                key=lambda r: 0 if (r["priority"] or r["order"]) else 1)
                            for at, row in enumerate(ordered):
                                if at:
                                    print()
                                # 系列名不能省：`I2` 在 iQ-R 和 FX5 上是两回事，
                                # 少了「｜ MELSEC iQ-R」，用户会把这一行当成 FX5 的。
                                print("  %s  %s  ｜ %s"
                                      % (group["keys"][0], row["page"],
                                         "、".join(group["series"]) or "（系列未登记）"))
                                _one_interrupt(row, group["series"])
                        else:
                            _group_head(group)
                            _one_interrupt(group["rows"][0], group["series"])

                # 多种内容并存时说清差在哪。**只比行数相同的两组**——行数不同
                # 就不是同一张表，逐行对齐只会产出错位的「差异」，而「行数不同」
                # 从上面的清单一眼能看出来，不必再报一遍。
                #
                # 只在**全表**视图打这一段：查单个指针时每组只印一行，差异已经
                # 逐组摆在上面了，再列一遍是重复。
                if want is None and len(groups) > 1:
                    print("\n各手册差异（共 %d 种内容）：" % len(groups))
                    for group in groups:
                        others = len(group["keys"]) - 1
                        print("  · %-22s %2d 行  %s%s"
                              % (group["keys"][0], len(group["rows"]),
                                 "、".join(group["series"]) or "—",
                                 "（另 %d 本内容相同）" % others if others else ""))
                    pairs = [(a, b)
                             for i, a in enumerate(groups)
                             for b in groups[i + 1:]
                             if len(a["rows"]) == len(b["rows"])]
                    for a, b in pairs:
                        diff = _interrupt_group_diff(a["rows"], b["rows"]) or []
                        if not diff:
                            continue
                        print("  %s 与 %s：同 %d 行，仅 %d 处不同"
                              % (a["keys"][0], b["keys"][0], len(a["rows"]), len(diff)))
                        for lineno, field, va, vb in diff[:5]:
                            print("    第%d行 %s：%s ｜ %s" % (lineno, field, va, vb))
                        if len(diff) > 5:
                            print("    ……另有 %d 处" % (len(diff) - 5))
            return EXIT_OK

        if args.device_list:
            prefix = args.device_list.strip().upper()
            if not re.fullmatch(r"[A-Z]{2}\d*", prefix):
                return _fail(args.json,
                             "「%s」不像编号前缀——至少两个字母（`SM`、`SD`），"
                             "可带数字（`SM800`）。" % args.device_list,
                             EXIT_USAGE)
            rows = []
            for book in books:
                for row in book.devices(prefix=prefix):
                    rows.append({"manual": book.key, "title": book.title, **row})
            rows.sort(key=lambda r: _device_sort_key(r["code"]))
            # 总数在截断前数：`--device-list SM --limit 5` 以前印「共 5 行」，
            # 本机其实 1748 行。
            total = len(rows)
            rows = rows[:args.limit]
            _emit({"prefix": prefix, "count": total, "shown": len(rows),
                   "rows": rows}, args.json)
            if not rows:
                # 退出码跟输出格式无关：`--json` 模式也要退 1。
                if not args.json:
                    print("本机手册里没有以「%s」开头的特殊继电器/寄存器。" % prefix,
                          file=sys.stderr)
                    print("**没查到不等于不存在**：清单只收「有名字的」，"
                          "编号空间里没列出来的地址不代表不存在。", file=sys.stderr)
                return EXIT_THRESHOLD
            if not args.json:
                shapes = {r.get("shape") for r in rows}
                if shapes == {"fx5"}:
                    legend = "○ 支持 / × 不支持；R 读取专用 / W 写入专用 / R/W 读写"
                elif shapes == {"register"}:
                    legend = ("`设置侧`：S=系统侧 / U=用户侧 / U/S=双方；"
                              "`CPU` 是类别不是型号")
                elif shapes == {"brief"}:
                    legend = "只印了编号和名称/内容，没有支持矩阵也没有 R/W"
                else:
                    legend = ("三种表结构混在一起——FX5 用 ○/× + R/W，"
                              "iQ-R/iQ-L/MX 用 `设置侧` + `CPU` 类别，"
                              "还有只印编号和名称/内容的")
                print("以「%s」开头的共 %d 行（%s）：" % (prefix, total, legend))
                shown = _print_device_list(rows)
                note = _truncated_note(total, len(rows))
                if note:
                    print(note)
                if shown != len(rows):
                    # 措辞要跟实现对上：去重按**打印结果**，不是按全字段——
                    # 所以 `×N` 是「库里有 N 行印出来是这个样子」，
                    # 不能说成「N 本手册写法一样」（同一本里也可能印两遍）。
                    print("  （打印出来一样的已合并，行尾 `×N` 是「库里有几行印成这样」）")
            return EXIT_OK

        if args.symbol:
            want = args.symbol.strip()
            rows = []
            for book in books:
                for row in book.overview():
                    if _symbol_matches(row["symbol"], want):
                        rows.append({"manual": book.key, "title": book.title, **row})
            # 整格相等的排前面，变体（`+P`、`+_U`）排后面——用户查 `+` 时
            # 先看到的就是 `+` 本身那两行（2 个操作数 / 3 个操作数）。
            # 整格相等的排最前，其次按符号长度（越短越像「本体」），
            # 否则查 `=` 会先撞上 `BKCMP=P_U、BKCMP<>P_U…` 那种长名字。
            rows.sort(key=lambda r: (r["symbol"] != want, len(r["symbol"]),
                                     r["symbol"]))
            # 总数在截断前数：`--symbol "="` 真实 79 行，默认 limit 一截就印「有 20 行」。
            total = len(rows)
            rows = rows[:args.limit]
            _emit({"symbol": want, "count": total, "shown": len(rows),
                   "rows": rows}, args.json)
            if not rows:
                # 退出码跟输出格式无关：`--json` 模式也要退 1。
                if not args.json:
                    print("一览表里没有符号「%s」。" % want, file=sys.stderr)
                    print("一览表只收「指令符号 / 处理内容 / 参阅目标」那种表；"
                          "按助记符查请用 `--instr`。", file=sys.stderr)
                return EXIT_THRESHOLD
            if not args.json:
                print("符号「%s」在一览表里有 %d 行：" % (want, total))
                _print_symbol_rows(rows)
                note = _truncated_note(total, len(rows))
                if note:
                    print(note)
            return EXIT_OK

        if args.instr:
            want = args.instr.upper()
            # `LD=` 在手册里写作 `LD○(_U)`，`○` 是图片，`<h5>` 只剩 `LD`。
            # 去掉尾部的比较符号再查一次——不这么做，「`LD=` 查不到」会被读成
            # 「手册没有这条指令」，而它其实就在 `text/0B000.html`。
            names = [want] + _instr_aliases(want)
            found = []
            matched = set()
            for book in books:
                for block in book.instruction_tables(names):
                    for name in names:
                        if name in block["names"]:
                            matched.add(name)
                            found.append({"manual": book.key, "title": book.title,
                                          **block})
                            break
            # 操作数表行数多的排前面：指令篇给的是完整定义（`(s)(n)(d1)(d2)`），
            # 应用篇/模块篇里往往是「只列本模块用得到的几个」的简表。
            # 行数一样时带软元件矩阵的排前面——矩阵是「这个操作数能放哪些软元件」，
            # 只有指令篇/编程手册才印，简表没有。不加这条，`--instr OUT` 会被
            # 运动模块手册那种只有三行的简表挤到后面。
            found.sort(key=lambda b: (-len(b["operands"]),
                                      -len(b.get("devices") or {}),
                                      b["manual"]))
            # **总数在截断前数**。原来这里是 `found = found[:args.limit]`，然后
            # `count = len(found)`——`--instr AND` 全库 21 个块、默认上限 20，
            # 报「共 20 个」且不加提示，读起来就是「全库只有 20 处定义」。
            # 同一条命令的纯符号回退分支早就是 `count`=总数 + `shown`=显示数，
            # 两个分支对同一个键给了两种含义。
            total = len(found)
            # 别叫 `shown`：下面每个操作数那层已经用了 `shown`（可用软元件清单），
            # 内层一覆盖，尾部的截断提示就会拿错数。
            visible = found[:args.limit]
            # 纯符号指令（`+`、`-`、`=`）没有按助记符分节，但每章开头那张
            # 「指令符号 / 处理内容 / 参阅目标」一览表里有——`处理内容` 一列写着
            # `(d)+(s) → (d)`，操作数个数就在里面。
            # **这个回退必须两种输出模式都跑**：以前它整个写在 `if not args.json:`
            # 里面，于是 `--instr "+" --json` 返回 `{"count": 0, "blocks": []}` 并
            # 退 0，而文本模式给 209 行——同一条命令两种答案，脚本用不了。
            if not visible:
                rows = []
                for book in books:
                    for row in book.overview():
                        if _symbol_matches(row["symbol"], want):
                            rows.append({"manual": book.key, **row})
                if not rows:
                    _emit({"mnemonic": want, "count": 0, "blocks": []}, args.json)
                    if not args.json:
                        print("手册里没有以「%s」分节的指令。" % want, file=sys.stderr)
                        print("三类查不到，原因不同：", file=sys.stderr)
                        print("  · 比较指令按族分节：`--instr LD` 能查到 `LD○`"
                              "（○ = `=`、`<>`、`>`、`<`、`>=`、`<=`）。", file=sys.stderr)
                        print("  · 纯符号指令（`+`、`-`、`*`）用 `--symbol \"+\"` 查一览表。",
                              file=sys.stderr)
                        print("  · 整页的表用 `--tables text/06002.html`。", file=sys.stderr)
                    return EXIT_THRESHOLD
                # 总数在截断前数：`--instr "+"` 真实 209 行。
                total = len(rows)
                shown = rows[:args.limit]
                _emit({"mnemonic": want, "count": total, "shown": len(shown),
                       "blocks": [], "fallback": "overview",
                       "symbol_rows": shown}, args.json)
                if not args.json:
                    print("「%s」是纯符号指令，没有按助记符分节；"
                          "一览表里有 %d 行：" % (want, total))
                    _print_symbol_rows(shown)
                    note = _truncated_note(total, len(shown))
                    if note:
                        print(note)
                return EXIT_OK
            _emit({"mnemonic": want, "count": total, "shown": len(visible),
                   "blocks": visible}, args.json)
            if not args.json:
                alias = sorted(matched - {want})
                if alias:
                    print("「%s」在手册里写作「%s○」，本节覆盖所有比较符号"
                          "（○ = `=`、`<>`、`>`、`<`、`>=`、`<=`）。"
                          % (want, alias[0]))
                for block in visible:
                    print("\n%s  %s  %s" % (block["manual"], block["url"], block["raw"]))
                    print("  %s" % block["title"])
                    groups = block.get("operand_sets") or (
                        [block["operands"]] if block["operands"] else [])
                    if not groups:
                        print("  （这一节没有操作数表）")
                        continue
                    # 一个 `<h5>` 段里可能有多份操作数定义（`PLSY`/`DPLSY` 同页，
                    # 16 位与 32 位的类型和范围都不同）。**逐份都印**：只印一份
                    # 会让用户拿 `DPLSY` 的 `0～2147483647` 去写 `PLSY`。
                    for at, rows in enumerate(groups, start=1):
                        if len(groups) > 1:
                            print("  操作数表 第 %d/%d 份（同一节里有多份定义，"
                                  "**类型和范围可能不同**）：" % (at, len(groups)))
                        # 列按表头原样打。展开 `colspan` 后会出现两列「操作数」，
                        # 第 2 列在手册里放的是指令变体名——两列都要显示，否则
                        # 「同一操作数在不同变体下范围不同」这件事就看不出来。
                        keys = list(rows[0].keys())
                        widths = [max(len(k), *(len(r.get(k, "")) for r in rows))
                                  for k in keys]
                        widths = [min(w, 34) for w in widths]
                        print("  " + "  ".join(k[:w].ljust(w)
                                               for k, w in zip(keys, widths)))
                        for row in rows:
                            cells = [row.get(k, "")[:w].ljust(w)
                                     for k, w in zip(keys, widths)]
                            print("  " + "  ".join(cells))
                    dev_groups = block.get("device_sets") or [
                        {"devices": block.get("devices") or {},
                         "device_marks": block.get("device_marks") or {},
                         "device_figures": block.get("device_figures") or []}]
                    if any(g.get("devices") for g in dev_groups):
                        print("  可用软元件（○ = 手册勾选，*n = 见下面脚注）：")
                    for at, group in enumerate(dev_groups, start=1):
                        devices = group.get("devices") or {}
                        if not devices:
                            continue
                        if len(dev_groups) > 1:
                            print("    第 %d/%d 份" % (at, len(dev_groups)))
                        marks = group.get("device_marks") or {}
                        figures = set(group.get("device_figures") or [])
                        # 整份都是图时收成一句：逐行重复同一句提示只会把表淹掉。
                        if devices and all(not allowed and operand in figures
                                           for operand, allowed in devices.items()):
                            print("    （这一份的操作数行手册印的是图，勾选读不到——"
                                  "**别当成「全不可用」**）")
                            continue
                        for operand, allowed in devices.items():
                            if not allowed and operand in figures:
                                # 手册这一行印的是图，不是「一个勾都没有」。
                                print("    %-6s （这一行手册是图，**别当成「全不可用」**）"
                                      % operand)
                                continue
                            per = marks.get(operand) or {}
                            shown = ["%s%s" % (name, "".join(per.get(name, [])))
                                     for name in allowed]
                            print("    %-6s %s"
                                  % (operand, "、".join(shown) if shown else "（全不可用）"))
                    notes = block.get("notes") or {}
                    if notes:
                        # 勾了不代表能用：`SET` 的 `(d)` 在 `T、ST、C` 上都打了勾，
                        # 脚注 `*2` 写「不能使用T、ST、C」。脚注必须跟着矩阵一起给。
                        print("  脚注（矩阵勾了也要看）：")
                        for marker in sorted(notes, key=lambda s: int(s[1:] or 0)):
                            print("    %-4s %s" % (marker, notes[marker]))
                note = _truncated_note(total, len(visible))
                if note:
                    print(note)
            return EXIT_OK
    finally:
        for book in books:
            book.close()

    # 走到这里说明没给任何查询动作。**`--json` 时不能把 usage 打到 stdout**：
    # 那是 JSON 通道，`json.loads(usage)` 抛的异常和「程序崩了」分不出来。
    if args.json:
        return _fail(True, "没有指定查询动作（--list / --search / --page / --device …）",
                     EXIT_USAGE)
    parser.print_help()
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
