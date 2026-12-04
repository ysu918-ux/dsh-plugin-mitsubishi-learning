#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据台账：文档里的关键数字，回手册逐字核。

## 为什么要有这一块

1.136.0 那一轮是**手工**核的：三个数字抄错了（FX5U 程序容量写成 `128K 步`、
SLMP 点数写成 `7168`、iQ-R 写成 `X/Y 点数容量 4096`），靠人拿手册一页一页翻才发现。
核完的结论散在对话里，下一个人要重做一遍，而且**不知道当时核的是哪一页**。

这一块把「文档 → 书号 + 页号 + 原文片段」写成表（`evals/claims.json`），
让同一次核对可以无限次复跑。**台账不是文档，是判据的输入**。

## 三条判据分别守什么

1. `test_every_claim_is_well_formed`：表本身要完整——五个字段齐全、`id` 不重复、
   `doc` 真存在、`needle` 够长。**太短的 needle 等于没判**（`1` 能在任何一页里找到）。
2. `test_every_claim_cites_a_book_its_doc_names`：`doc` 里必须出现这个书号。
   否则就是「台账说有出处、文档里根本没引」——**那种出处比没有更坏**，
   它让读者以为已经核过了。
3. `test_every_needle_is_in_its_page`：真去手册里找。找不到就红——要么手册换了版，
   要么我们记错了页码，要么这句话本来就是编的。

换台机器没装 e-Manual 时第 3 条跳过（`skipUnless`），**不静默通过**：
前两条不需要手册库，永远跑。

## 台账的能力边界：它证明「这页有这句话」，不证明「这句话属于那一列」

手册表格在文本里是**先表头、再逐行**：

```
FX5S/FX5U/FX5UC CPU模块  FX5UJ CPU模块  …   ← 表头
M  M0～M32767  M0～M7679                      ← 数据行
```

表头和它的数据行在文本里不相邻，所以「FX5UJ 的 M 到 M7679」这种**列归属**结论，
台账只能证明「两档上限都印在这一页」，归属仍要人看表头。

**判据的能力边界要写在判据旁边**——不然下一个人会以为「台账过了 = 归属也对」，
而 1.136.0 的三个错里，有两个恰恰是「数字对、口径错」。

## 一条刻意的「不判」

**不判 `claim` 的文字和 `needle` 的措辞是否一致。** 前者是我们的转述（「默认 64000 步」），
后者是手册原话（`64000步`），两者本来就不该逐字相同。拿它做判据只会逼着人把转述改成
抄写——而**抄写正是 1.136.0 出错的方式**（把产品页的 `128 k steps` 抄进矩阵，没看默认值）。
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import MANUAL_ROOT, _ManualLibraryMixin  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "evals" / "claims.json"

#: `needle` 去掉空白后的最短长度。**短于此等于没判**——`1`、`I0`、`960` 这类串
#: 在几十页里都能找到，判据会永远绿，而绿的原因和「文档对」无关。
MIN_NEEDLE = 6


def _norm(text):
    """比对用的归一：去掉**所有**空白。

    手册正文是从 HTML 抽出来的，表格的一格会拆成好几行——
    `5007` / `138FH` / `MELSOFT通信端口(TCP/IP)` 各占一行。不归一的话，
    表里写 `5007 138FH MELSOFT通信端口(TCP/IP)` 永远找不到，
    于是人会去把 needle 改成只写 `5007`——判据就这么被改弱了。
    """
    return re.sub(r"\s+", "", text or "")


def load_ledger():
    return json.loads(LEDGER.read_text(encoding="utf-8"))


class ClaimLedgerShapeTests(unittest.TestCase):
    """台账本身的形状——不需要手册库，任何机器都跑。"""

    @classmethod
    def setUpClass(cls):
        cls.data = load_ledger()
        cls.claims = cls.data["claims"]

    def test_ledger_has_a_floor(self):
        """条目数有下限：**删条目就能全绿**是最省事的作弊。

        这条不追求「越多越好」——它只保证「有人把它砍到三五条」时会被发现。
        真要减，先改这个下限，并在 CHANGELOG 里写清为什么。
        """
        self.assertGreaterEqual(len(self.claims), 30,
                                "台账只剩 %d 条——删条目不是修判据" % len(self.claims))

    def test_every_claim_is_well_formed(self):
        """五个字段齐全、`id` 不重复、`doc` 真存在、`needle` 够长。"""
        seen = set()
        for claim in self.claims:
            cid = claim.get("id")
            self.assertTrue(cid, "有条目没有 id：%r" % (claim,))
            self.assertNotIn(cid, seen, "id 重复：%s" % cid)
            seen.add(cid)
            for field in ("doc", "claim", "manual", "page", "needle"):
                self.assertTrue(claim.get(field), "%s 缺 %s" % (cid, field))
            self.assertTrue((ROOT / claim["doc"]).is_file(),
                            "%s 的 doc 不存在：%s" % (cid, claim["doc"]))
            self.assertTrue(claim["page"].startswith("text/")
                            and claim["page"].endswith(".html"),
                            "%s 的 page 写法不对：%s" % (cid, claim["page"]))
            length = len(_norm(claim["needle"]))
            self.assertGreaterEqual(length, MIN_NEEDLE,
                                    "%s 的 needle 去掉空白只剩 %d 个字符，太短等于没判"
                                    % (cid, length))

    def test_every_claim_cites_a_book_its_doc_names(self):
        """`doc` 里必须出现这个书号——**台账说有出处、文档里没引**，比没出处更坏。"""
        for claim in self.claims:
            text = _norm((ROOT / claim["doc"]).read_text(encoding="utf-8"))
            # 书号后三位是语言/版次（`-AA` / `-S` / `-H`），文档里写法不统一，
            # 只比前 11 位（`JY997D58701` / `SH082170CHN`）。
            self.assertIn(_norm(claim["manual"])[:11], text,
                          "%s：%s 里没引用 %s" % (claim["id"], claim["doc"], claim["manual"]))

    #: `claim` 里的「带数字的关键 token」：`SM8031` / `2C014` / `5007` / `0x138F` 这类。
    #: 纯数字收 3 位以上——`5549～5569` 这种区间没有字母，靠它才认得出。
    TOKEN = re.compile(r"[A-Za-z]{1,6}\d{1,5}|\d{1,5}[A-Za-z]{1,3}|\d{3,}")

    def test_every_claim_still_appears_in_its_doc(self):
        """台账说「这份文档写了这件事」——那就得**真的还在文档里**。

        ## 为什么这条必要（前三条都覆盖不到）

        - `test_every_claim_cites_a_book_its_doc_names`：只查文档**提到了书号**；
        - `test_every_needle_is_in_its_page`：只查**手册**里有这句话。

        两条加起来仍然允许这样一种坏状态：**手册没变、书号还在，但文档里那句话被删了**。
        台账继续全绿，而它守护的那个事实已经不在文档里了——**台账成了自我循环的证据**。

        这条把两端连起来：`claim` 里那个带数字的关键 token（`SM8031`、`2C014`、`5007`），
        必须在 `doc` 里还能找到。

        ## 能力边界

        只证明「这个编号/地址还在文档里」，**不证明文档对它的描述和 `claim` 一致**
        （写成「SM8031 = 锁存存储器全部清除」也照样绿）。描述对不对，还是得人读——
        这也是为什么 `claim` 一栏要写成完整句子，而不是只写编号。
        """
        missing = []
        checked = 0
        skipped = []
        for claim in self.claims:
            text = _norm((ROOT / claim["doc"]).read_text(encoding="utf-8"))
            tokens = {token for token in self.TOKEN.findall(claim["claim"])}
            if not tokens:
                skipped.append(claim["id"])
                continue
            checked += 1
            if not any(_norm(token) in text for token in tokens):
                missing.append("%s：%s 里已经没有 %r 中的任何一个"
                               % (claim["id"], claim["doc"], sorted(tokens)[:3]))
        self.assertGreaterEqual(checked, 50,
                                "只有 %d 条带数字 token——`claim` 写法退化了？" % checked)
        self.assertLessEqual(len(skipped), 5,
                             "这些条目的 `claim` 里一个数字都没有，判不了：%r" % (skipped,))
        self.assertEqual(missing, [],
                         "台账守护的事实已经不在文档里了：%r" % (missing,))

    def test_quick_reference_rows_all_carry_a_page(self):
        """`special-devices.md` 第五节那张速查表，**每一行都要有页号**。

        ## 为什么要管

        那张页的开头写着「手册号与页码都在。**没有核对过的编号不写进来**」。
        1.152.9 之前这句话是**空头承诺**：18 行里只有 3 行在正文提到过页号，
        其余 15 行的页码只存在于作者当时的脑子里。

        **「有出处」和「写出出处」是两件事**。写不出页号的依据，下一个人没法复核，
        等于没写——这正是本包第 132 条踩坑（「凡是依据一栏写不出手册号和页码，
        就等于没写依据」）说的同一件事。

        ## 能力边界

        只查「这一格有没有页号」，**不查页号对不对**。页号对不对由
        `test_every_needle_is_in_its_page` 对台账里那 11 条负责；没进台账的行
        仍然只能靠人用 `--device <编号>` 现查。
        """
        text = (ROOT / "references" / "special-devices.md").read_text(encoding="utf-8")
        self.assertIn("## 五、其他常用", text, "速查表那一节被改名了？")
        block = text.split("## 五、其他常用")[1].split("\n###")[0]
        rows = [line for line in block.split("\n") if line.startswith("| `")]
        self.assertGreaterEqual(len(rows), 15,
                                "只解析到 %d 行速查表——表格形状变了？" % len(rows))
        missing = [line[:40] for line in rows if "`text/" not in line]
        self.assertEqual(missing, [],
                         "这些行没有页号，读者没法复核：%r" % (missing,))

    def test_analog_map_addresses_have_claims(self):
        """`R24` 的映射表里每个地址，台账都得有一条原文。

        `R24` 是全包唯一「参数 × 程序」交叉检查，它给出的改法直接落到用户的 `SD`
        地址上——**地址错了，改法就错了**。这条检查原来的依据写的是「官方手册与
        多个来源一致」，正是 `references/official-resources.md` 第 4 节说不能写的
        那种话：没法核对。

        现在要求：`review_program.ANALOG_CHANNELS` 里出现的每个 `SD` 地址，台账里
        必须有一条 `needle` 含这个地址。改代码或改台账，任何一边单独动都会红。
        """
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "_review_for_claims", ROOT / "scripts" / "review_program.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        needles = [_norm(c["needle"]) for c in self.claims]
        missing = [row[0] for row in mod.ANALOG_CHANNELS
                   if not any(row[0] in needle for needle in needles)]
        self.assertEqual(missing, [],
                         "R24 用了这些地址，但台账里没有原文出处：%r" % (missing,))

    def test_matrix_upper_limits_have_claims(self):
        """矩阵里每个 `max`（第二个口径）都得在台账里有原文。

        `model_matrix.issues_of` 只要求 `max` **自带 source**——它管不了那个 source
        里到底有没有这句话。上限是「同一字段的第二个数字」，正是 1.136.0 把产品页
        的 `128 k steps` 当容量的地方；只靠一句转述，等于把核对的责任又交回给人。

        所以这里要求：`max.value` 里的数字串，台账里必须有一条 `needle` 含它。
        **矩阵和台账任何一边单独改都会红。**
        """
        data = json.loads((ROOT / "references" / "model-matrix.json")
                          .read_text(encoding="utf-8"))
        needles = [_norm(c["needle"]) for c in self.claims]
        missing, sampled = [], 0
        for name, model in data["models"].items():
            for feature, raw in model["facts"].items():
                if not isinstance(raw, dict) or not isinstance(raw.get("max"), dict):
                    continue
                sampled += 1
                value = str(raw["max"].get("value") or "")
                digits = re.findall(r"\d{4,}", value)
                if not digits:
                    missing.append((name, feature, "上限里没有可核的数字：%r" % value))
                elif not any(d in needle for d in digits for needle in needles):
                    missing.append((name, feature, value))
        self.assertEqual(missing, [],
                         "这些上限在台账里没有原文出处：%r" % (missing,))
        self.assertGreater(sampled, 0,
                           "矩阵里一条 max 都没有——这条判据现在是空的，"
                           "要么数据退回了散文，要么 `max` 被改名了")

    #: 端口表里**有手册原文**的端口 → 台账 id。
    #:
    #: 端口是这个包里最贵的数字：5007 套到 FX 上，包发出去了一个包都不回。
    #: 所以每个字面端口都得有一条台账，或者一条写清原因的例外。
    PORT_BACKING = {
        "5007": "port-5007",
        "5006": "port-5006",
        "5008": "port-5008",
        "5554": "port-5554",
        "5555": "port-5555",
    }

    #: 端口表里**不可能有本机台账**的端口 → 原因。
    #:
    #: 「不可能」分三种：手册里根本没这句话（实测得来）、手册是英文的不在本机库、
    #: 或者它压根不是端口而是公式里的基数。三种都要写在明面上，**不许默默放过**。
    PORT_UNBACKED = {
        "5562": "本机实测（FX 仿真器只监听它）；手册里没有「仿真器用 5562」这句话",
        "5511": "`SH-081084ENG` 是英文手册，本机库没有；正文已注明是手册口径、不是连出来的",
        "5500": "MX Component 端口公式 `5500 + System×10 + Unit` 的基数，不是固定端口",
    }

    def _port_table(self):
        """`communication.md` 里那张「场景 / 连接方式 / 端口 / 站号」表。"""
        text = (ROOT / "references" / "communication.md").read_text(encoding="utf-8")
        start = text.index("| 场景 | 连接方式 | 端口 | 站号 |")
        end = text.index("\n\n", start)
        return text[start:end]

    def test_every_port_in_the_table_has_a_decision(self):
        """端口表里每个字面端口，要么有台账，要么有一条写清原因的例外。

        1.143.0 之前 `5554`/`5555` 就卡在中间：文档写了「FX5-EIP 模块手册写
        5554/5555」，**没有书号也没有页码**——正是 `official-resources.md` 第 4 节
        说的那种「没法核对」的话。这一轮补了 `SH082710CHN-B` `11001` 的原文。

        这条判据不查「端口对不对」（那要连一次真机），它查**「每个端口都有个交代」**：
        新增一个端口却不进台账、也不写例外，就红。

        ## 能力边界

        匹配用的是子串，所以 `5562` 会被 `5549～5569` 这种**范围串**顺带命中——
        「在台账里出现过」不等于「台账说的是同一件事」。最后那段「不能空转」的
        断言就是在拦这个：如果例外表里的端口全都能被范围串命中，说明例外分支已经
        失效，判据只剩个空壳。
        """
        table = self._port_table()
        claims = {c["id"]: c for c in self.claims}

        # 有台账的那几个：台账必须在、needle 里必须有这个端口、文档里也必须还在用它。
        missing = []
        for port, claim_id in self.PORT_BACKING.items():
            claim = claims.get(claim_id)
            if claim is None:
                missing.append((port, "台账里没有 %s" % claim_id))
            elif port not in claim["needle"]:
                missing.append((port, "%s 的 needle 不含这个端口" % claim_id))
            if port not in table:
                missing.append((port, "文档端口表里已经没有它了，台账该删或改指向"))
        self.assertEqual(missing, [], "这些端口没有交代：%r" % (missing,))

        # 例外的那几个：原因不能空、端口必须还在文档里（否则例外是陈的）。
        stale = []
        for port, reason in self.PORT_UNBACKED.items():
            if not reason.strip():
                stale.append((port, "例外没写原因"))
            if port not in table:
                stale.append((port, "文档里已经没有它了，例外该删"))
        self.assertEqual(stale, [], "这些例外已经对不上文档：%r" % (stale,))

        # 判据自己不能空转：例外表必须真被用到（今天 5562/5511/5500 都靠它）。
        needles = [_norm(c["needle"]) for c in self.claims]
        unbacked = [p for p in self.PORT_UNBACKED
                    if not any(p in needle for needle in needles)]
        self.assertTrue(unbacked,
                        "例外表里的端口全都能在台账里找到——判据的例外分支在空转，"
                        "要么台账乱收了，要么例外表该删")


class ClaimLedgerAgainstManualTests(_ManualLibraryMixin, unittest.TestCase):
    """真去手册里找——没装手册库的机器整块跳过。"""

    @classmethod
    def setUpClass(cls):
        cls.data = load_ledger()

    def _page_texts(self, wanted):
        """只开台账点到的书，读完就关。

        97 本全开一轮没必要：台账是**点对点**的，不是全库扫描。
        """
        books = {}
        for book in self.mi.catalogs(self.root):
            if book.meta["manual"] in wanted:
                books[book.meta["manual"]] = book
        self.addCleanup(lambda: [b.close() for b in books.values()])
        return books

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_needle_is_in_its_page(self):
        """逐条回手册：这一页里有没有这句话。

        红了的三种可能，都要人去看，**不许改 needle 了事**：
        ① 手册换版、正文措辞变了 → 更新 needle，并在 CHANGELOG 记一句；
        ② 页码记错了 → 改成正确页号（说明当初记的时候就错了）；
        ③ 这句话本来就是编的 → 改文档，别改台账。
        """
        wanted = {c["manual"] for c in self.data["claims"]}
        books = self._page_texts(wanted)
        missing = []
        for claim in self.data["claims"]:
            book = books.get(claim["manual"])
            if book is None:
                missing.append((claim["id"], "本机没有 %s" % claim["manual"]))
                continue
            if not book.has_page(claim["page"]):
                missing.append((claim["id"], "%s 没有 %s 页"
                                % (claim["manual"], claim["page"])))
                continue
            if _norm(claim["needle"]) not in _norm(book.page(claim["page"])["text"]):
                missing.append((claim["id"], "该页里找不到「%s」" % claim["needle"]))
        self.assertEqual(missing, [], "台账有 %d 条对不上手册：%r" % (len(missing), missing))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_the_two_claim_books_are_the_ones_we_think(self):
        """书号必须真的能打开——**「本机没有这本书」和「这一页没这句话」是两回事**。

        前一条判据把两种情况都报成「对不上」。分开报一次，是为了让人一眼看出
        该去补手册还是该去改台账。
        """
        wanted = {c["manual"] for c in self.data["claims"]}
        books = self._page_texts(wanted)
        absent = sorted(wanted - set(books))
        self.assertEqual(absent, [], "台账引用了本机没有的手册：%r" % (absent,))


class QuickReferenceTableTests(unittest.TestCase):
    """`special-devices.md` 第五节速查表：**每一行的页号都要有一条台账条目**。

    ## 为什么管

    那张表 18 行，每行都写着「这条在 `JY997D58701` 的哪一页」。1.152.15 之前只有
    15 条进了台账，其余 4 行（`SM8040～SM8047` / `SM8048`、`SM8049` /
    `SM8056～SM8058` / `SD8000`）的页号是**当时用 `--device` 现查的、之后再没人核过**——
    手册改版、或者手抄错一个字母，没有任何东西会红。

    （先说清楚：那 4 行的页号 1.152.15 逐页去手册里查过，**全是对的**。
    这条判据不是为了修错，是为了让「对」这件事从今以后有东西守着。）

    ## 判据形状

    逐行取编号列的第一个设备记号（`SM8040～SM8047` 取 `SM8040`），按台账 id 的两种
    写法找条目（`dev-sm8040` 或 `sm8040`），再要求**那条的 `page` 等于这一行写的页号**。

    三种错都会红：新增一行没补台账、页号改了台账没跟着改、编号写错到对不上条目。

    ## 能力边界

    只比对**页号**，不比对这一行的「名称 / 读写 / 备注」写得对不对——那是人读的活。
    台账的 `needle` 由 `ClaimLedgerAgainstManualTests` 回手册逐字核，两条合起来才完整。
    """

    ROOT = Path(__file__).resolve().parents[1]

    DOC = "references/special-devices.md"

    #: 第五节的表头。**改表结构就得改这里**——找不到它就说明表被换掉了，直接红。
    HEADER = "| 编号 | 手册名 | 读写 | 页（`JY997D58701-AA`） | 备注 |"

    #: 设备记号：两个字母 + 数字（`SM8040` / `SD5500`）。
    TOKEN = re.compile(r"[A-Z]{2}\d+")

    def _rows(self):
        """`[(编号原文, 设备记号, 页号)]`。"""
        text = (self.ROOT / self.DOC).read_text(encoding="utf-8")
        lines = text.splitlines()
        start = lines.index(self.HEADER) if self.HEADER in lines else -1
        self.assertNotEqual(start, -1,
                            "`%s` 里找不到速查表表头——表被换掉了，这条判据失去目标"
                            % self.DOC)
        rows = []
        for line in lines[start + 1:]:
            if not line.startswith("|"):
                break
            if line.startswith("| ---"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            self.assertEqual(len(cells), 5, "速查表有一行不是 5 列：%r" % (line,))
            match = self.TOKEN.search(cells[0])
            self.assertIsNotNone(match, "编号列里没有设备记号：%r" % (cells[0],))
            rows.append((cells[0], match.group(0), cells[3].strip("`")))
        return rows

    def test_every_row_page_matches_a_claim(self):
        claims = {claim["id"]: claim for claim in load_ledger()["claims"]}
        rows = self._rows()
        self.assertGreaterEqual(len(rows), 15,
                                "只解析到 %d 行——表结构变了？" % len(rows))
        problems = []
        for raw, token, page in rows:
            claim = (claims.get("dev-" + token.lower())
                     or claims.get(token.lower()))
            if claim is None:
                problems.append("%s：台账里没有这条（试过 dev-%s / %s）"
                                % (raw, token.lower(), token.lower()))
            elif not claim["page"].startswith(page):
                problems.append("%s：表里写 %s，台账写 %s"
                                % (raw, page, claim["page"]))
        self.assertEqual(problems, [],
                         "速查表这些行没有台账守着：%r——"
                         "每一行的页号都该能回手册核，别只写个数字" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
