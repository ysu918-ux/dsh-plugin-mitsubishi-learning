#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""官方手册库查询：编号、范围、锁存、中断、指令操作数、`--json`。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_manual_index.py`。
"""
import contextlib
import io
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class ManualIndexTests(unittest.TestCase):
    """e-Manual 手册库读取（`scripts/manual_index.py`）。

    分两段：**纯解析**用例拿合成 HTML 测，不碰本机手册库；**真库**用例用
    `skipUnless` 守着——手册库是 GX Works3 装的，换台机器没有这个目录时跳过，
    不能因此让回归变红。
    """

    mi = manual_index
    root = MANUAL_ROOT

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_manual_index_review", scripts / "review_program.py")
        cls.review = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.review)

    # ---- 纯解析 ----

    def test_mxml_models_come_from_item_element(self):
        """型号在 `<item types>` 上；`<manual series>` 是平台系列、不是产品系列。

        合成一份最小的 mxml，钉住三件事：`models` 来自 `<item>`、`series` 来自
        `<item>`、`platform_series` 单独存（`JY997D58701` 就是 iQ-F 手册却写着
        `MELSEC iQ-R_Series_SC`，拿它判型号必错）。
        """
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<melsec version="3.0">\n'
            '<manual manual="JY997D58701" version="AA" '
            'series="MELSEC iQ-R_Series_SC" clcd="zh-CN" '
            'title="MELSEC iQ-F FX5用户手册" book="应用篇" />\n'
            '<category projseries="FX5CPU">\n'
            '<item product="MELSEC" series="MELSEC iQ-F" units="CPU" '
            'model="" types="FX5S,FX5UJ,FX5U,FX5UC" />\n'
            '</category>\n'
            '</melsec>\n'
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "JY997D58701_AA.mxml"
            path.write_text(xml, encoding="utf-8")
            meta = self.mi._parse_mxml(path)

        self.assertEqual(meta["models"], ["FX5S", "FX5UJ", "FX5U", "FX5UC"])
        self.assertEqual(meta["series"], ["MELSEC iQ-F"])
        self.assertEqual(meta["projseries"], ["FX5CPU"])
        self.assertEqual(meta["platform_series"], "MELSEC iQ-R_Series_SC")
        self.assertTrue(self.mi._is_fx5_family(meta["series"]))
        self.assertFalse(self.mi._is_fx5_family([meta["platform_series"]]))

    def test_mxml_multiple_items_are_unioned(self):
        """一本手册可以覆盖多个 `<item>`（不同系列/不同型号段），要并起来。

        `SH081316CHN-S` 就有 4 个 `<item>`（普通 CPU / 过程 CPU / 安全 CPU /
        SIL2 过程 CPU）；只取第一个会漏掉后面三段的型号。
        """
        xml = (
            '<melsec><manual manual="SH081316CHN" version="S" '
            'series="MELSEC iQ-R_Series_SC" clcd="zh-CN" title="iQ-R" />\n'
            '<category projseries="RCPU,MXR">\n'
            '<item series="MELSEC iQ-R" types="R04CPU,R08CPU" />\n'
            '<item series="MELSEC iQ-R" types="R08PCPU,R6RFM" />\n'
            '<item series="MELSEC iQ-L" types="L02CPU" />\n'
            '</category></melsec>'
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "SH081316CHN_S.mxml"
            path.write_text(xml, encoding="utf-8")
            meta = self.mi._parse_mxml(path)

        self.assertEqual(meta["models"],
                         ["R04CPU", "R08CPU", "R08PCPU", "R6RFM", "L02CPU"])
        self.assertEqual(meta["series"], ["MELSEC iQ-R", "MELSEC iQ-L"])
        self.assertEqual(meta["projseries"], ["RCPU", "MXR"])
        self.assertFalse(self.mi._is_fx5_family(meta["series"]))

    def test_model_match_is_exact_not_prefix(self):
        """`--model FX5U` 不能把 `FX5UJ`/`FX5UC` 带进来——它们是三个型号。"""

        class _Book:
            def __init__(self, models):
                self.meta = {"models": models}

        book = _Book(["FX5S", "FX5UJ", "FX5U", "FX5UC"])
        self.assertTrue(self.mi._book_matches_model(book, ["FX5U"]))
        self.assertTrue(self.mi._book_matches_model(book, ["FX5UJ"]))
        self.assertFalse(self.mi._book_matches_model(book, ["FX5"]))
        self.assertFalse(self.mi._book_matches_model(_Book(["FX5S"]), ["FX5U"]))

    # ---- 中断表分组 / 去重 / 差异 ----

    @staticmethod
    def _irow(code, cause="x", pri="1", order="1", note="", page="text/0.html"):
        return {"code": code, "cause": cause, "priority": pri,
                "order": order, "note": note, "page": page}

    def test_interrupt_signature_ignores_page(self):
        """同一张表印在不同手册的不同页，页号不同**不代表内容不同**。"""
        a = [self._irow("I0", page="text/06008.html")]
        b = [self._irow("I0", page="text/1A00C.html")]
        self.assertEqual(self.mi._interrupt_signature(a),
                         self.mi._interrupt_signature(b))

    def test_interrupt_signature_sees_one_field(self):
        """只改一个字也必须算不同——`模块之间` / `模块间` 就差一个字。"""
        a = [self._irow("I44", cause="模块之间同步中断")]
        b = [self._irow("I44", cause="模块间同步中断")]
        self.assertNotEqual(self.mi._interrupt_signature(a),
                            self.mi._interrupt_signature(b))

    def test_interrupt_signature_does_not_use_row_count(self):
        """**不能按行数判相同**：同样 25 行的两张表可能有一处措辞不同。"""
        a = [self._irow("I0"), self._irow("I1", cause="A")]
        b = [self._irow("I0"), self._irow("I1", cause="B")]
        self.assertEqual(len(a), len(b))
        self.assertNotEqual(self.mi._interrupt_signature(a),
                            self.mi._interrupt_signature(b))

    def test_interrupt_groups_collapse_identical_tables(self):
        """逐字段相同的表只留一组，但把两本手册都记在 `keys` 里。"""

        class _Book:
            def __init__(self, key, series):
                self.key = key
                self.meta = {"series": series}

        rows = [self._irow("I0"), self._irow("I1")]
        groups = self.mi._interrupt_groups([
            (_Book("A-1", ["MELSEC iQ-R"]), rows),
            (_Book("B-1", ["MELSEC iQ-R"]), [dict(r) for r in rows]),
            (_Book("C-1", ["MELSEC iQ-L"]), [self._irow("I0", pri="5")]),
        ])
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["keys"], ["A-1", "B-1"])
        self.assertEqual(groups[1]["keys"], ["C-1"])

    def test_interrupt_groups_skip_books_without_table(self):
        """没有表的手册不进分组——否则「N 本手册有表」会数成全部手册。"""

        class _Book:
            def __init__(self, key):
                self.key = key
                self.meta = {"series": []}

        groups = self.mi._interrupt_groups([
            (_Book("A-1"), [self._irow("I0")]),
            (_Book("B-1"), []),
        ])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["keys"], ["A-1"])

    def test_interrupt_group_diff_returns_none_for_different_lengths(self):
        """行数不同就不逐行对齐——硬比只会产出错位的「差异」。"""
        a = [self._irow("I0"), self._irow("I1")]
        b = [self._irow("I0")]
        self.assertIsNone(self.mi._interrupt_group_diff(a, b))

    def test_interrupt_group_diff_locates_single_wording_change(self):
        a = [self._irow("I44", cause="模块之间同步中断")]
        b = [self._irow("I44", cause="模块间同步中断")]
        diff = self.mi._interrupt_group_diff(a, b)
        self.assertEqual(len(diff), 1)
        lineno, field, va, vb = diff[0]
        self.assertEqual((lineno, field), (1, "cause"))
        self.assertEqual((va, vb), ("模块之间同步中断", "模块间同步中断"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_real_iqr_tables_differ_by_two_wordings(self):
        """`SH081316CHN-S` 与 `SH082489CHN-H` 同 25 行、只差两处措辞。

        这是**手册改版**留下的痕迹：`模块之间同步中断` → `模块间同步中断`、
        `多CPU之间同步中断` → `多CPU间同步中断`。同一颗 CPU 家族的同一张表，
        不是两个不同的中断。按行数去重会把这两种说法并成一条。
        """
        books = {b.meta["manual"]: b for b in self.mi.catalogs(MANUAL_ROOT)}
        old = books["SH081316CHN"].interrupts(None)
        new = books["SH082489CHN"].interrupts(None)
        for b in books.values():
            b.close()
        self.assertEqual(len(old), len(new))
        diff = self.mi._interrupt_group_diff(old, new)
        # 4 处 = 2 行逐号（`I44`/`I45` 的「原因」列）+ 2 行「按段说明」
        # （同样两个编号，说明文字里的 `之间` 也改了）。收 `说明` 列之前
        # 只看得见前 2 处。
        self.assertEqual(len(diff), 4, diff)
        for _, field, va, vb in diff:
            self.assertEqual(field, "cause")
            self.assertIn("之间", va)
            self.assertNotIn("之间", vb)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_two_books_differ_only_in_the_description_wording(self):
        """`SH082489CHN-H`（可编程控制器CPU）与 `SH082494CHN-F`（过程CPU）
        曾经「逐字段相同」，现在不该并——差在**说明列**的一个「之」字。

        `是模块之间同步功能中…` vs `是模块间同步功能中…`。1.113.0 之前不收
        `说明` 列，两本的指纹一模一样，于是并成一组、其中一本的措辞被静默
        丢掉。**「逐字段相同」的结论只对「被收进来的那些字段」成立**——
        少收一列，就会把不同的表说成相同的。
        """
        books = {b.meta["manual"]: b for b in self.mi.catalogs(MANUAL_ROOT)}
        a = books["SH082489CHN"].interrupts(None)
        b = books["SH082494CHN"].interrupts(None)
        for book in books.values():
            book.close()
        self.assertEqual(len(a), len(b))
        diff = self.mi._interrupt_group_diff(a, b)
        self.assertTrue(diff, "两本现在应该能分出差异")
        for _, field, va, vb in diff:
            self.assertEqual(field, "content", (field, va, vb))
            self.assertIn("之间", va)
            self.assertNotIn("之间", vb)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_groups_still_merge_identical_books(self):
        """两本内容真的一模一样时仍然并成一组（不能因为上面那条就不并了）。"""
        same = [{"code": "I0", "cause": "x", "priority": "1", "order": "1",
                 "note": "", "content": "", "page": "text/0.html"}]

        class _B:
            def __init__(self, key):
                self.key = key
                self.meta = {"series": ["MELSEC iQ-F"]}

        groups = self.mi._interrupt_groups([(_B("A-1"), same), (_B("B-1"), same)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(sorted(groups[0]["keys"]), ["A-1", "B-1"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_interrupt_reports_table_count_not_manual_count(self):
        """「N 本手册有表」不能数成「N 本手册」（全库 97 本只有 6 本有表）。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--interrupt"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("8 本手册有表", out)
        self.assertIn("8 种内容", out)
        self.assertNotIn("97 本", out)
        # **没有两本逐字段相同**：`SH082489CHN-H` 与 `SH082494CHN-F` 以前并成
        # 一组，那是因为 `说明` 列没被收——收了之后两本的
        # `是模块之间同步功能中…` / `是模块间同步功能中…` 就分开了。
        self.assertNotIn("内容逐字段相同", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_language_mix_keeps_chinese_a_majority_but_not_everything(self):
        """「97 本里约七成是中文」——这句话是「搜不到」覆盖面的**事实基础**。

        `manual-library.md` 第一节末写着：中文词只可能命中中文那几十本，所以
        「全库 97 本里搜不到」不等于「手册里没有」。这条口径一旦和真实构成不符，
        那句话就变成了安慰剂。

        ## 为什么不钉死本数

        1.118.0 起文档不写死现场计数（手册库随装机变化）。这里钉**比例带**而不是
        本数：中文（`zh-*`）占比落在 **50%–95%**。

        - 低于 50% ⇒ 文档那句「约七成」错得离谱，「只搜了中文那部分」也不再是
          次要情形，而是**主要情形**；
        - 等于 100% ⇒ 那层语言警告可以删了（现在删不了，所以红）。

        **手工验红**：把判据的上下界临时改成 `0.99–1.0` → 红；改成 `0.0–1.0` → 绿。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        try:
            langs = [(b.meta.get("language") or "") for b in books]
        finally:
            for b in books:
                b.close()
        self.assertGreaterEqual(len(langs), 20, "只读到 %d 本——目录变了？" % len(langs))
        zh = sum(1 for x in langs if x.lower().startswith("zh"))
        ratio = zh / len(langs)
        self.assertGreater(ratio, 0.5,
                           "中文只占 %.0f%%（%d/%d）——「约七成」这句要重写"
                           % (ratio * 100, zh, len(langs)))
        self.assertLess(ratio, 0.95,
                        "中文占 %.0f%%（%d/%d）——几乎全是中文了，"
                        "第一节那段语言警告该删或该改" % (ratio * 100, zh, len(langs)))

    # ---- 错误代码表分组 ----

    @staticmethod
    def _erow(name="x", cause="c", fix="f", page="text/0.html"):
        return {"code": "1800H", "name": name, "cause": cause,
                "fix": fix, "page": page}

    def test_error_signature_ignores_page_and_code(self):
        """同一代码印在不同手册的不同页——页号不同不代表内容不同。"""
        a = [self._erow(page="text/2D005.html")]
        b = [self._erow(page="text/31004.html")]
        self.assertEqual(self.mi._error_signature(a), self.mi._error_signature(b))

    def test_error_signature_sees_fix_wording(self):
        """名称相同、处理措辞不同也要算不同——「应通过工程工具…」与「应确认…」
        是两个不同的处理说明。"""
        a = [self._erow(fix="应通过工程工具的模块诊断确认详细信息")]
        b = [self._erow(fix="应确认详细信息")]
        self.assertNotEqual(self.mi._error_signature(a), self.mi._error_signature(b))

    def test_error_groups_collapse_identical_rows(self):
        class _Book:
            def __init__(self, key, series):
                self.key = key
                self.meta = {"series": series}

        rows = [self._erow()]
        groups = self.mi._error_groups([
            (_Book("A-1", ["MELSEC iQ-R"]), rows),
            (_Book("B-1", ["MELSEC iQ-R"]), [dict(r) for r in rows]),
            (_Book("C-1", ["MELSEC iQ-F"]), [self._erow(name="别的")]),
        ])
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["keys"], ["A-1", "B-1"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_real_error_1800_collapses_and_names_differences(self):
        """`1800H`：FX5 叫「报警器检测」、iQ-R 叫「报警器ON」。

        同一个代码在不同系列里叫法不同，**不是两个错误**。输出要说清这一点，
        否则用户会以为查到了两个不同的错误。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--error", "1800"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("报警器检测", out)
        self.assertIn("报警器ON", out)
        self.assertIn("2 种名称", out)
        self.assertIn("按代码认，不要按名字认", out)
        # 8 本手册里 4 种内容，逐字段相同的要并起来
        self.assertIn("另有 3 本手册内容逐字段相同", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_real_error_summary_says_which_field_differs(self):
        """同名多组时要说清差在哪个字段，不能只列名称。

        `1800H` 有 7 本手册都叫「报警器ON」，但分成 3 种内容——差异在
        「原因」「处理」的措辞（有没有 `•`、有没有「通过工程工具」）。
        只列名称会让这几组看起来一模一样。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--error", "1800"])
        out = buf.getvalue()
        self.assertIn("种写法", out)
        self.assertIn("措辞不同", out)
        self.assertRegex(out, r"（原因、处理|处理、原因|原因）措辞不同")

    # ---- SM/SD 一览的三种表结构 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_sm_sd_tables_come_in_three_shapes(self):
        """SM/SD 一览在库里是**三套表结构**，三种都得解析得出来。

        FX5 应用篇（`JY997D58701-AA`）：`编号|名称|内容|支持的CPU模块×N|R/W`。
        iQ-R/iQ-L/MX 附5「特殊寄存器一览」：`编号|名称|内容|详细内容|设置侧|CPU`。
        第三种只印 `编号|名称`（或 `编号|内容`），iQ-R 的时钟继电器
        （`SM400` 始终 ON）、SFC 继电器（`SM315`～`SM322`）都在这种表里。

        前两种各自被前置过滤挡过一轮：第一种以前只认 FX5 独有的
        `支持的CPU模块`，iQ-R 整片看不到；第三种两个标志列都没有，整张表
        连页都进不来。这条同时钉住「三种都在」和「没有哪一种被静默清零」。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        by_shape = {}
        with_table = []
        for book in books:
            rows = book.devices()
            if rows:
                with_table.append(book.key)
            for row in rows:
                by_shape.setdefault(row["shape"], []).append(row)
        for book in books:
            book.close()
        self.assertEqual(sorted(by_shape), ["brief", "fx5", "register"],
                         "三种表结构必须都有，缺一种是解析器又挑食了")
        self.assertGreaterEqual(len(with_table), 10,
                                "有表的手册数掉了：%s" % with_table)
        self.assertGreaterEqual(len(by_shape["fx5"]), 1000)
        self.assertGreaterEqual(len(by_shape["register"]), 3000)
        self.assertGreaterEqual(len(by_shape["brief"]), 300)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_device_row_has_one_shape(self):
        """两种行必须**同一个形状**：字段名完全一致，靠 `shape` 区分。

        下游（`--device` / `--device-list` / CSV）按字段名取值、不按 `shape`
        分支。少一个键就是 `KeyError`，多一个键就分不清哪套结构。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        keys = None
        shapes = set()
        for book in books:
            for row in book.devices():
                shapes.add(row["shape"])
                if keys is None:
                    keys = set(row)
                else:
                    self.assertEqual(set(row), keys,
                                     "%s 的行字段和别的形状不一致" % book.key)
        for book in books:
            book.close()
        self.assertEqual(shapes, {"fx5", "register", "brief"})
        for field in ("code", "name", "content", "support", "rw",
                      "detail", "setter", "cpu", "notes", "shape", "page"):
            self.assertIn(field, keys)

    def test_code_column_header_need_not_contain_the_word_bianhao(self):
        """编号列的表头可以是 `特殊寄存器 CH1、CH2、CH3、CH4`，不必含「编号」。

        FX5 应用篇 `text/2C013.html` 那张 260 行表就长这样。`_device_table`
        原来用 `"编号" in 表头` 找编号列，这张表直接被判「不是设备表」——
        `--device SD6280` 答「没有这一行」，而那一行就在手册里。
        """
        for head in ("编号", "编号 CH1、CH2", "特殊寄存器 CH1、CH2、CH3、CH4",
                     "特殊软元件", "软元件", "SM编号", "SD编号", "SM/SD编号"):
            self.assertEqual(self.mi._code_column([head, "名称"]), 0, head)
        # 日/英版的写法**故意不认**：同一本 FX5 手册有中/日/英三版，逐行对应，
        # 认了只会把同一行印三遍。
        for head in ("番号", "No.", "特殊リレー", "Special relay", "デバイス"):
            self.assertIsNone(self.mi._code_column([head, "名称"]), head)

    def test_matrix_table_has_more_than_one_code_column(self):
        """`名称|连接位置|特殊继电器×4` 有 4 个编号列——靠这个数把它挡在门外。

        它一列功能名、四列通道，格子里全是 SM 编号，回答的是「某功能在某通道
        是哪个 SM」，不是「某个 SM 是什么」。逐号一览只有 1 个编号列。
        """
        matrix = [["名称", "连接位置", "特殊继电器/特殊寄存器", "特殊继电器/特殊寄存器"],
                  ["A/D转换完成标志", "第1台", "SM6300", "SM6340"],
                  ["A/D转换完成标志", "第2台", "SM6660", "SM6700"]]
        self.assertEqual(self.mi._code_only_columns(matrix), [2, 3])
        brief = [["SM编号", "名称"],
                 ["SM400", "始终ON"],
                 ["SM401", "始终OFF"]]
        self.assertEqual(self.mi._code_only_columns(brief), [0])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_register_table_with_channel_header_is_reachable(self):
        """`SD6280` 必须查得到——它在 `2C013` 那张 260 行表里。

        这条钉的是**数据真的进来了**，不只是 `_code_column` 认得那个表头：
        表头认得、行却没进 `devices()` 的情况一样是漏。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "JY997D58701-AA")
        rows = book.devices(("SD", 6280))
        book.close()
        self.assertEqual([(r["shape"], r["page"], r["name"]) for r in rows],
                         [("fx5", "text/2C013.html", "模块信息")])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_brief_shape_collects_code_plus_name_table(self):
        """只有 `编号 + 名称` 的两列表也得收——iQ-R 的时钟继电器只在那种表里。

        `SM400` 在 `SH081316CHN-S` 的 `text/07003.html` 只有「SM编号|名称」两列，
        以前整张表被前置过滤挡掉（两个标志列都没有），`--device SM400` 在
        iQ-R 上只能给 `register` 那一行。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "SH081316CHN-S")
        rows = book.devices(("SM", 400))
        book.close()
        brief = [r for r in rows if r["shape"] == "brief"]
        self.assertTrue(brief, "SM400 的两列表没被收进来：%r" % rows)
        self.assertEqual((brief[0]["page"], brief[0]["name"]),
                         ("text/07003.html", "始终ON"))
        # 两列表没有支持矩阵也没有 R/W——留空是「表里没这一列」，不是「不支持」。
        self.assertEqual(brief[0]["support"], {})
        self.assertEqual(brief[0]["rw"], "")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_matrix_table_rows_are_not_collected_as_device_rows(self):
        """`SM6300` 只该有 FX5 一览那三行，不该多出 `2A006` 的「第1台/通道1」。

        矩阵表一旦被当逐号一览收进来，`SM6300` 会多出 4 行同名不同通道的行，
        `--device SM6300` 从此答不出「它是什么」。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "JY997D58701-AA")
        rows = book.devices(("SM", 6300))
        book.close()
        self.assertTrue(rows)
        self.assertNotIn("text/2A006.html", [r["page"] for r in rows])
        self.assertEqual({r["page"] for r in rows}, {"text/2B010.html"})

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_brief_row_does_not_fake_a_read_write_answer(self):
        """两列表没有 R/W 列——`--device` 不能印 `读写：?`（会被读成「查不出来」）。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SM8014"])
        out = buf.getvalue()
        self.assertIn("1min时钟", out)
        self.assertNotIn("读写：?", out)
        self.assertIn("没有支持矩阵和 R/W 列", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_same_book_two_wordings_are_both_printed(self):
        """同一本手册里 `SM8000` 两种说法都要印，并点明有两种。

        `text/15002.html`（系统时钟表）写「始终ON」，`text/2B011.html`（FX兼容
        区域一览）写「RUN监视、常开触点，OFF：STOP时 ON：RUN时」。**这不是措辞
        不同，是行为不同**——只读第一段就会按常 ON 写程序。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SM8000"])
        out = buf.getvalue()
        self.assertIn("RUN监视、常开触点", out)
        self.assertIn("始终ON", out)
        self.assertIn("同一个编号有两种说法", out)
        self.assertIn("text/15002.html", out)
        self.assertIn("text/2B011.html", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_page_index_matches_the_parser_prefilter(self):
        """`_device_pages`（`--search` 的指路）必须和 `devices()` 的预筛同一套。

        它原来只按 `支持的CPU模块` / `设置侧` 两个 SQL 标志列筛，`SM编号|名称`
        那类两列表整片不在集合里——`--search` 就不会说「用 `--device` 查」。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        parsed = {}
        for book in books:
            for row in book.devices():
                parsed.setdefault(book.key, set()).add(self.mi._page_key(row["page"]))
        pages = self.mi._device_pages(books)
        for book in books:
            book.close()
        for key, urls in parsed.items():
            self.assertEqual(urls - pages.get(key, set()), set(),
                             "%s 的指路页表漏了" % key)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_iqr_register_codes_are_reachable(self):
        """`SD11` 在 iQ-R 上必须查得到——这条以前是「查不到」。

        不是数据没有：`SH081316CHN-S` 的 `text/35001.html` 里明明白白一行。
        是解析器只认 FX5 表头，把整页丢了。`--series iQ-R` 过滤 + 编号命中，
        两件事一起验。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SD11", "--series", "iQ-R"])
        out = buf.getvalue()
        self.assertIn("SD11", out)
        self.assertIn("自诊断出错代码", out)
        self.assertIn("SH081316CHN-S", out)
        # `设置侧` 原样打出来，不许折算成 `R/W`。
        self.assertIn("设置侧：", out)
        self.assertNotIn("读写：", out)
        # FX5 那本不该混进来。
        self.assertNotIn("JY997D58701-AA", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_axis_split_device_tables_are_skipped_on_purpose(self):
        """轴横过来的表**故意不收**，但那些编号仍查得到。

        `JY997D58901-Y` 的 `text/0C05A.html` 有 8 张 `轴编号×4` 的表：
        编号不在同一列，第 2 行才是 `1|2|3|4`。硬收会把轴号当编号。
        这些编号在 FX5 应用篇的型号列表里有，所以 `--device SM5500` 照样命中——
        「跳过」不等于「查不到」，两件事要分开验。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        target = next(b for b in books if b.key == "JY997D58901-Y")
        con = target._db("C")
        raw = con.execute(
            "select CNT_TEXT from TBL_CONTENT where CNT_URL=?",
            ("text/0C05A.html",)).fetchone()[0]
        multi = [g for g in (self.mi._grid(b) for b in self.mi._TABLE.findall(raw))
                 if g and len([h for h in g[0] if "编号" in h]) > 1]
        for book in books:
            book.close()
        self.assertGreaterEqual(len(multi), 5, "这张页的轴别表不见了")
        for grid in multi:
            self.assertIsNone(self.mi._register_table(grid, {}),
                              "多编号列的表不许被 _register_table 收下")
            self.assertIsNone(self.mi._device_table(grid, {}))
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SM5500"])
        out = buf.getvalue()
        self.assertIn("定位指令驱动中", out)
        self.assertIn("JY997D58701-AA", out)

    def test_mnemonics_splits_compound_names(self):
        """`COS(P)/DCOS(P)` 是一个 h5 里的两条指令，必须拆开。"""
        self.assertEqual(self.mi._mnemonics("COS(P)/DCOS(P)"), ["COS", "DCOS"])
        self.assertEqual(self.mi._mnemonics("MC、MCR"), ["MC", "MCR"])
        self.assertEqual(self.mi._mnemonics("FEND"), ["FEND"])

    def test_mnemonics_drops_operand_variant_suffix(self):
        """`ADPRW[操作数为6个时]` → `ADPRW`：条件后缀不是名字的一部分。"""
        self.assertEqual(self.mi._mnemonics("ADPRW[操作数为6个时]"), ["ADPRW"])
        self.assertEqual(self.mi._mnemonics("DPLSY[指定了FX5操作数的情况]"), ["DPLSY"])

    def test_mnemonics_ignores_non_mnemonic_headings(self):
        """章节标题（`位处理指令`、`设置数据`）不是指令，不能进表。"""
        self.assertEqual(self.mi._mnemonics("位处理指令"), [])
        self.assertEqual(self.mi._mnemonics("CPU模块内置定位及高速脉冲输入输出模块的指令对应表"), [])

    def test_two_tables_separates_operand_and_device_tables(self):
        """两张表的首列表头都叫「操作数」，靠后续列区分。"""
        raw = (
            '<table class="Table1"><thead><tr><th><p>操作数</p></th>'
            '<th><p>内容</p></th><th><p>数据类型</p></th></tr></thead>'
            '<tbody><tr><td>(d)</td><td>轴编号</td><td>无符号BIN16位</td></tr></tbody></table>'
            '<table class="Table1"><thead><tr><th><p>操作数</p></th>'
            '<th><p>X、Y、M、L、SM、F、B、SB、S</p></th></tr></thead>'
            '<tbody><tr><td>(d)</td><td><img src="../img1/iA.gif" alt="" /></td></tr>'
            '</tbody></table>'
        )
        operand_sets, soft_sets = self.mi._two_tables(raw)
        self.assertEqual(len(operand_sets), 1)
        self.assertEqual(len(soft_sets), 1)
        operand = operand_sets[0]
        self.assertEqual(soft_sets[0]["device_marks"], {}, "这张表没有脚注，不该凭空造")
        self.assertEqual(len(operand), 1)
        self.assertEqual(operand[0]["操作数"], "(d)")
        self.assertEqual(operand[0]["内容"], "轴编号")
        self.assertEqual(operand[0]["数据类型"], "无符号BIN16位")
        self.assertEqual(soft_sets[0]["devices"],
                         {"(d)": ["X、Y、M、L、SM、F、B、SB、S"]},
                         "软元件矩阵没取到或勾选没解析")

    def test_cell_turns_symbol_images_into_text(self):
        """符号图换成可读字符：`iA` = ○（可用）、`i21` = —（不可用/无限制）。

        手册大量用 `<img class="fntimg">` 表示符号，`alt` 是空的。不换符号就只能
        得到空字符串，而空字符串会被读成「手册没规定」。
        """
        self.assertEqual(self.mi._cell('<img src="../img1/iA.gif" alt="" />'), "○")
        self.assertEqual(self.mi._cell('<img src="../img1/i21.gif" alt="" />'), "—")
        self.assertEqual(self.mi._cell('<img src="../img1/i13.gif" alt="" />'), "[图]",
                         "未知图片要标 [图]，不能当空")

    def test_device_matrix_reads_checked_cells(self):
        """矩阵勾选带脚注（`○ *1`）也要认出来。"""
        grid = [
            ["操作数", "位", "字", "常数"],
            ["操作数", "X、Y、M", "D", "K、H"],
            ["(s)", "○ *1", "○", "○"],
            ["(d)", "○ *2", "○", "—"],
        ]
        self.assertEqual(self.mi._device_matrix(grid),
                         {"(s)": {"cats": {"X、Y、M": ["*1"], "D": [], "K、H": []},
                                  "figure": False},
                          "(d)": {"cats": {"X、Y、M": ["*2"], "D": []},
                                  "figure": False}},
                         "勾选认出来了，但脚注标记丢了——丢了就只剩一张「全都能用」的矩阵")

    def test_footnotes_reads_asterisk_list(self):
        """`<ol class="Asterisk">` 脚注 → `{"*1": 正文}`。

        脚注正文里的 `<img>`（多为 `i13.gif` 箭头）直接去掉，不换 `[图]`：
        「使用F的情况下 请参阅 OUT F」比「…情况下[图]请参阅…」好读。
        一条 `<li>` 里可以有多段（`*2` 就同时讲了 T/ST 与 C 两种情况），
        多段之间用空格接起来，不能只取第一段。
        """
        html = (
            '<ol class="Asterisk">'
            '<li class="AsteriskList"><p><span class="AsteriskItem" id="a.S1">*1</span>'
            '使用F的情况下<img src="../img1/i13.gif" alt="" />请参阅<a href="x.html">OUT F</a></p></li>'
            '<li class="AsteriskList"><p><span class="AsteriskItem" id="a.S2">*2</span>'
            '使用T的情况下 请参阅 OUT T</p><p>使用C的情况下 请参阅 OUT C</p></li>'
            '</ol>'
            '<ol class="Normal"><li>不是脚注</li></ol>'
        )
        notes = self.mi._footnotes(html)
        self.assertEqual(sorted(notes), ["*1", "*2"])
        self.assertEqual(notes["*1"], "使用F的情况下 请参阅 OUT F")
        self.assertIn("使用T的情况下", notes["*2"])
        self.assertIn("使用C的情况下", notes["*2"], "多段只取了第一段")
        self.assertNotIn("[图]", notes["*1"], "脚注里的箭头图不该变成 [图]")

    def test_marks_extracts_every_footnote_marker(self):
        """一格可以挂多个标记（`○ *1*2`），不能只取第一个。"""
        self.assertEqual(self.mi._marks("○ *1"), ["*1"])
        self.assertEqual(self.mi._marks("○ *1*2"), ["*1", "*2"])
        self.assertEqual(self.mi._marks("○"), [])
        self.assertEqual(self.mi._marks(""), [])

    def test_instr_aliases_strip_comparison_symbols(self):
        """`LD=` → `LD`：手册把比较指令写成 `LD○(_U)`，符号是图片。

        不剥这个尾巴，「`LD=` 查不到」会被读成「手册没有这条指令」——
        而它就在 `text/0B000.html`。纯符号（`+`）剥完是空串，不能当别名，
        否则 `--instr "+"` 会退化成「匹配所有助记符」。
        """
        self.assertEqual(self.mi._instr_aliases("LD="), ["LD"])
        self.assertEqual(self.mi._instr_aliases("AND>="), ["AND"])
        self.assertEqual(self.mi._instr_aliases("D<=>"), ["D"])
        self.assertEqual(self.mi._instr_aliases("+"), [])
        self.assertEqual(self.mi._instr_aliases("="), [])
        self.assertEqual(self.mi._instr_aliases("MOV"), [], "没有符号就不该造别名")

    def test_norm_code_accepts_every_way_of_writing(self):
        """手册写 `1080H`，用户可能敲 `1080`、`H1080`、`0x1080`、`1080h`。

        统一成手册的写法再比，否则「查不到」全是格式问题——而格式问题最容易被
        读成「手册里没有这条」。
        """
        for text in ("1080", "H1080", "0x1080", "1080h", " 1080H ", "h1080"):
            self.assertEqual(self.mi._norm_code(text), "1080H", text)
        self.assertEqual(self.mi._norm_code("1821"), "1821H")
        self.assertEqual(self.mi._norm_code("ZZZZ"), "", "不是十六进制就不是代码")
        self.assertEqual(self.mi._norm_code(""), "")
        self.assertEqual(self.mi._norm_code("123456"), "", "超过 4 位不是错误代码")

    def test_code_cell_hits_compares_ranges_numerically(self):
        """区间 `1821H～182CH` 要按数值比，不能按字符串比。

        `1825H` 落在 `1821H～182CH` 里；字符串比会判成「不在」——而这一行
        覆盖 12 个轴，是定位类错误码里最常见的一条。
        """
        cell = "1821H～182CH"
        self.assertTrue(self.mi._code_cell_hits(cell, "1825H"))
        self.assertTrue(self.mi._code_cell_hits(cell, "1821H"), "下界要算在内")
        self.assertTrue(self.mi._code_cell_hits(cell, "182CH"), "上界要算在内")
        self.assertFalse(self.mi._code_cell_hits(cell, "1820H"), "下界外不能命中")
        self.assertFalse(self.mi._code_cell_hits(cell, "182DH"), "上界外不能命中")
        self.assertTrue(self.mi._code_cell_hits("1080H", "1080H"))
        self.assertTrue(self.mi._code_cell_hits("1080H、1090H", "1090H"),
                        "一格列多个代码要拆开比")
        self.assertFalse(self.mi._code_cell_hits("1800H", "1080H"))

    def test_symbol_matches_split_multi_instruction_cells(self):
        """一览表一格放多条（`LD=、AND=、OR=`），要按 `、` 拆开比。

        纯符号查询（`=`、`+`）再比一次「去掉字母后的剩余」：`LD=` 的符号部分
        就是 `=`，查 `=` 就该命中，否则「比较指令有哪几个」永远查不到。
        """
        cell = "LD=、AND=、OR="
        self.assertTrue(self.mi._symbol_matches(cell, "="), "查 `=` 要命中这一行")
        self.assertTrue(self.mi._symbol_matches(cell, "LD="))
        self.assertFalse(self.mi._symbol_matches("LD", "="), "`LD` 里没有比较符号")
        self.assertTrue(self.mi._symbol_matches("LD<=_U、AND<=_U", "<="))
        self.assertTrue(self.mi._symbol_matches("MOV(P)", "MOV"), "变体名要能对上")
        self.assertTrue(self.mi._symbol_matches("+(P)(_U)", "+"))
        self.assertFalse(self.mi._symbol_matches("", "x"), "空格子不能匹配任何东西")
        self.assertFalse(self.mi._symbol_matches("MOV", ""), "空查询不匹配")

    def test_device_matrix_unions_variant_rows(self):
        """同一操作数的多个变体行取并集。"""
        grid = [
            ["操作数", "位", "常数"],
            ["操作数", "X、Y", "K、H"],
            ["(d)", "○", "—"],
            ["(d)", "—", "○"],
        ]
        self.assertEqual(self.mi._device_matrix(grid),
                         {"(d)": {"cats": {"X、Y": [], "K、H": []}, "figure": False}})

    def test_grid_expands_rowspan(self):
        """`rowspan` 跨行：同一操作数的第二行要补回第一列，不能少一格。

        手册里「一个操作数、两个变体」就是这么写的——`(d)` 跨两行，第二行只有
        变体名与范围。不补就少一格，整行左移。
        """
        body = (
            "<table><thead><tr><th>操作数</th><th>内容</th></tr></thead><tbody>"
            '<tr><td rowspan="2">(d)</td><td>INC(P)</td></tr>'
            "<tr><td>INC(P)_U</td></tr>"
            "</tbody></table>"
        )
        grid = self.mi._grid(body)
        self.assertEqual(len(grid), 3, "表头 + 两行数据")
        self.assertEqual(grid[1], ["(d)", "INC(P)"])
        self.assertEqual(grid[2], ["(d)", "INC(P)_U"], "rowspan 没补回第一列")

    def test_grid_expands_colspan(self):
        """`colspan` 跨列：`<th colspan="2">操作数</th>` 展开成两列同名。"""
        body = (
            "<table><thead><tr>"
            '<th colspan="2">操作数</th><th>内容</th>'
            "</tr></thead><tbody>"
            "<tr><td>(d)</td><td>INC(P)</td><td>进行+1的软元件</td></tr>"
            "</tbody></table>"
        )
        grid = self.mi._grid(body)
        self.assertEqual(grid[0], ["操作数", "操作数", "内容"])
        self.assertEqual(grid[1], ["(d)", "INC(P)", "进行+1的软元件"])

    def test_two_tables_aligns_rows_when_header_spans_two_columns(self):
        """**整表右移一格**的真 bug：表头 5 个 `<th>`、数据行 6 个 `<td>`。

        手册的 `INC` 表就是这种结构。`dict(zip(5, 6))` 会让每个字段都错一位——
        「内容」取到变体名、「范围」取到内容——而且**看起来仍有值**，不会报错。
        实测 414 张操作数表里 66 张（16%）是这种结构。
        """
        raw = (
            '<table class="Table1"><thead><tr>'
            '<th colspan="2"><p>操作数</p></th><th><p>内容</p></th>'
            '<th><p>范围</p></th><th><p>数据类型</p></th>'
            "</tr></thead><tbody>"
            '<tr><td rowspan="2"><p>(d)</p></td><td><p>INC(P)</p></td>'
            '<td rowspan="2"><p>进行+1的软元件</p></td>'
            "<td><p>-32768～+32767</p></td><td><p>有符号BIN16位</p></td></tr>"
            "<tr><td><p>INC(P)_U</p></td><td><p>0～65535</p></td>"
            "<td><p>无符号BIN16位</p></td></tr>"
            "</tbody></table>"
        )
        operand_sets, _soft_sets = self.mi._two_tables(raw)
        self.assertEqual(len(operand_sets), 1)
        operand = operand_sets[0]
        self.assertEqual(len(operand), 2)
        first = operand[0]
        self.assertEqual(first["操作数"], "(d)")
        self.assertEqual(first["操作数(2)"], "INC(P)", "变体列丢了或错位")
        self.assertEqual(first["内容"], "进行+1的软元件", "内容取成了变体名——整表右移一格")
        self.assertEqual(first["范围"], "-32768～+32767")
        self.assertEqual(first["数据类型"], "有符号BIN16位")
        second = operand[1]
        self.assertEqual(second["操作数"], "(d)", "rowspan 没补回")
        self.assertEqual(second["操作数(2)"], "INC(P)_U")
        self.assertEqual(second["数据类型"], "无符号BIN16位")

    def test_unique_keys_keeps_duplicate_header_positions(self):
        """重复表头加序号，不合并——第二列的位置信息不能丢。"""
        self.assertEqual(
            self.mi._unique_keys(["操作数", "操作数", "内容"]),
            ["操作数", "操作数(2)", "内容"])

    def test_two_operand_tables_in_one_block_are_both_kept(self):
        """同段两张「操作数/数据类型」表 → 两份都要在。

        `PLSY/DPLSY` 那种同页两变体：`(s)` 一处 `0～65535`、一处 `0～2147483647`。
        旧代码 `operand = [...]` 直接赋值，只留最后一份。
        """
        def table(dtype):
            return ('<table class="Table1"><thead><tr><th><p>操作数</p></th>'
                    '<th><p>内容</p></th><th><p>数据类型</p></th></tr></thead>'
                    '<tbody><tr><td>(s)</td><td>x</td><td>%s</td></tr>'
                    '</tbody></table>' % dtype)
        operand_sets, soft_sets = self.mi._two_tables(
            table("无符号BIN16位") + table("带符号BIN32位"))
        self.assertEqual([rows[0]["数据类型"] for rows in operand_sets],
                         ["无符号BIN16位", "带符号BIN32位"])
        self.assertEqual(soft_sets, [], "没有矩阵表就不该凭空造")

    def test_matrix_row_of_figure_is_flagged_not_empty(self):
        """整行是 `[图]` 时 `cats` 为空，但 `figure` 要说清是「读到图」不是「没勾」。"""
        grid = [
            ["操作数", "位", "常数"],
            ["操作数", "X、Y", "K、H"],
            ["(d)", "[图]", "[图]"],
        ]
        self.assertEqual(self.mi._device_matrix(grid),
                         {"(d)": {"cats": {}, "figure": True}})

    def test_radix_table_header_with_footnote_is_still_read(self):
        """表头写成 `符号 *1` 也要取得到——判列用子串，取列也必须用子串。"""
        grid = [["分类", "软元件名称", "符号 *1", "标记"],
                ["用户软元件", "输入", "X", "8进制数"],
                ["用户软元件", "链接继电器", "B", "16进制数"]]
        self.assertEqual(self.mi._radix_rows(grid), {"X": 8, "B": 16})
        self.assertEqual(self.mi._radix_rows([["符号", "标记"]]), {},
                         "只有表头没有数据行")
        self.assertEqual(self.mi._radix_rows([["操作数", "内容"]]), {},
                         "不是进制表")

    def test_mxml_parses_manual_whose_book_contains_slash(self):
        """`book="指令/通用FUN/FB篇"` 里有斜杠——正则按 `/>` 收尾才不会被截断。

        这条守着真 bug：早先的正则是 `<manual\\s+([^/>]*)/?>`，遇到 `book` 值里的
        第一个 `/` 就停，于是 FX5 编程手册（指令篇）整本从清单里消失。
        """
        with tempfile.TemporaryDirectory() as td:
            mxml = Path(td) / "JY997D58901_Y.mxml"
            mxml.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<melsec version="3.0">\n'
                '<manual stat="2" dbver="4" manual="JY997D58901" version="Y" '
                'title="MELSEC iQ-F FX5编程手册" book="指令/通用FUN/FB篇" '
                'clcd="zh-CN" types="编程_iQ-F" />\n'
                '</melsec>\n', encoding="utf-8")
            meta = self.mi._parse_mxml(mxml)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["manual"], "JY997D58901")
        self.assertEqual(meta["version"], "Y")
        self.assertEqual(meta["book"], "指令/通用FUN/FB篇")
        self.assertEqual(meta["language"], "zh-CN")

    def test_root_returns_none_when_library_absent(self):
        """没有手册库时返回 None，不能编一个路径出来。"""
        with patch.object(self.mi, "DEFAULT_ROOT", "/nonexistent/ema"), \
                patch.object(self.mi, "ALT_ROOTS", ("/nonexistent/alt",)), \
                patch.dict(os.environ, {"MITSUBISHI_MANUAL_ROOT": "/nonexistent/env"}):
            self.assertIsNone(self.mi._root())

    def test_cli_exits_read_when_library_absent(self):
        """没有库时 CLI 退 3（读取失败），并且说清「是没装」而不是「没搜到」。"""
        with patch.object(self.mi, "DEFAULT_ROOT", "/nonexistent/ema"), \
                patch.object(self.mi, "ALT_ROOTS", ("/nonexistent/alt",)), \
                patch.dict(os.environ, {"MITSUBISHI_MANUAL_ROOT": "/nonexistent/env"}):
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = self.mi.main(["--list"])
        self.assertEqual(code, self.mi.EXIT_READ)
        self.assertIn("没有 e-Manual 手册库", err.getvalue())

    # ---- 真库（本机没有手册库时跳过）----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_catalog_lists_fx5_instruction_manual(self):
        """FX5 编程手册（指令篇）必须出现在清单里，而且带页数与段数。"""
        books = {b.meta["manual"]: b for b in self.mi.catalogs(MANUAL_ROOT)}
        self.assertIn("JY997D58901", books)
        book = books["JY997D58901"]
        self.assertIn("编程手册", book.title)
        counts = book.counts()
        # `C` 是 HTML 页数（`CNT_TYPE='text/html'`），`C_rows` 才是资源总行数。
        # 这本 549 页 / 2,126 资源行（图片占大头）。旧断言拿 `C > 1000` 是照
        # 资源行数写的，改成页口径后必须同步下调，否则测的是旧 bug。
        self.assertGreater(counts["C"], 500, "页数太少，可能是读错了库")
        self.assertGreater(counts["C_rows"], counts["C"],
                           "资源行数必须多于页数（图片/CSS/gxr 各占一行）")
        self.assertGreater(counts["F"], 10000, "段落索引太少")
        book.close()

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_finds_analog_channel_address(self):
        """`SD6020` 是 `R24` 的依据——必须能在手册里搜到，且说的是 ch1 A/D 值。"""
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        hits = book.search("SD6020", 10)
        book.close()
        self.assertTrue(hits, "SD6020 搜不到")
        joined = " ".join(h["text"] for h in hits)
        self.assertIn("A/D", joined)
        self.assertIn("ch1", joined)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_multi_counts_ignore_limit(self):
        """`counts` 数的是**全库段数**，不受 `limit` 影响。

        提示里要说「合计 N 段」，用截断后的长度算会把 863 段说成 1 段。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "SH082645CHN")
        hits, counts, _kept = book.search_multi(["错误代码"], 1)
        book.close()
        self.assertEqual(len(hits["错误代码"]), 1, "limit 没生效")
        self.assertGreater(counts["错误代码"], 100, "计数被 limit 截断了")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_multi_partitions_keywords_in_one_scan(self):
        """两个词一起扫，各归各的桶——不能都算到第一个词头上。

        用 `JY997D58701-AA`（FX5 应用篇）：两种写法都有（104 段 / 121 段），
        是本机少数「两种都用」的书之一。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        hits, counts, _kept = book.search_multi(["出错代码", "错误代码"], 5)
        book.close()
        self.assertGreater(counts["出错代码"], 0)
        self.assertGreater(counts["错误代码"], 0)
        self.assertNotEqual(counts["出错代码"], counts["错误代码"])
        for h in hits["错误代码"]:
            self.assertIn("错误代码", h["text"])
        for h in hits["出错代码"]:
            self.assertIn("出错代码", h["text"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_multi_handles_empty_keyword_list(self):
        """空词表返回空结果，不拼出 `where ` 这种坏 SQL。"""
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        hits, counts, kept = book.search_multi([], 5)
        book.close()
        self.assertEqual((hits, counts, kept), ({}, {}, {}))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_multi_keep_channel_ignores_limit(self):
        """`keep` 收的那一份**不受 `limit` 限制**——这是它存在的唯一理由。

        `出错代码` 全库 3785 段、其中一百多段是名称行，但前 20 段里一个都
        没有。只在前 `limit` 段里挑，提示会得出「没有」，而它们确实在。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        hits, _counts, kept = book.search_multi(
            ["出错代码"], 2, keep=self.mi._name_row_codes)
        book.close()
        self.assertEqual(len(hits["出错代码"]), 2, "limit 没生效")
        self.assertGreater(len(kept["出错代码"]), 2,
                           "keep 也受了 limit 限制")
        for item in kept["出错代码"]:
            self.assertTrue(self.mi._name_row_codes(item["text"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_multi_keep_is_empty_without_a_predicate(self):
        """没给谓词就别白跑正则、也别白占内存。"""
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        _hits, _counts, kept = book.search_multi(["出错代码"], 5)
        book.close()
        self.assertEqual(kept, {"出错代码": []})

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_reports_name_rows_beyond_the_limit(self):
        """名称行全在显示范围之外时，既要说总数、也要说「上面没有」。

        不说总数等于漏报（132 段名称行一个提示都没有）；不说「上面没有」，
        用户会盯着屏幕找那句「上面有 N 段」里说的东西。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--search", "出错代码", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        payload = json.loads(buf.getvalue())
        self.assertGreater(payload["name_row_count"], 20,
                           "名称行被 limit 截断了")
        shown = [self.mi._name_row_codes(h["text"]) for h in payload["hits"]]
        self.assertFalse(any(shown), "这段数据已经变化，用例前提不成立")

        text = io.StringIO()
        with redirect_stdout(text), redirect_stderr(io.StringIO()):
            self.mi.main(["--search", "出错代码"])
        out = text.getvalue()
        self.assertIn("名称行", out)
        self.assertIn("上面显示的 20 段里一段都没有", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_hints_at_invisible_half(self):
        """`--search 出错代码` 要说清有多少本手册在另一个词下才搜得到。

        本机 24 本手册搜「出错代码」**零命中**、搜「错误代码」几十到几百段
        （合计 4951 段）。不提示的话，用户以为「这库没讲出错代码」。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--search", "出错代码", "--limit", "1"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("零命中", out)
        self.assertIn("`--search 错误代码`", out)
        self.assertIn("两次结果不重复", out)
        # 合计段数必须大于 limit，否则说明用了截断后的长度。
        self.assertRegex(out, r"合计 \d{3,} 段")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_without_variant_has_no_hint(self):
        """没有变体词的检索不冒提示段。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--search", "SD6020", "--limit", "3"])
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertNotIn("零命中", buf.getvalue())
        self.assertNotIn("两次结果不重复", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_variant_note_states_both_books_correctly(self):
        """措辞要准：不能说「全库整本统一」——有书两种都用。

        实测 24 本只用「错误代码」、10 本两种都用。说「整本统一」就是过度声称。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--search", "出错代码", "--limit", "1"])
        out = buf.getvalue()
        self.assertIn("两种都用", out)
        self.assertNotIn("整本统一", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_reports_every_variant_spelling(self):
        """一句里有两个变体词时，**两种换法都要报**，不能只报全量换出来的那个。

        `IP地址存储区域清除错误` 的另一批写法有两种：`IP地址存储区域清除出错`
        （4 本，只换「错误」）与 `网络设置存储区域清除错误`（2 本，只换「IP地址」）。
        只算「全部换掉」会得到 `网络设置存储区域清除出错`——那批手册用「错误」
        不换，所以库里零命中，那 2 本永远不会被提示。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--search", "IP地址存储区域清除错误", "--limit", "1"])
        out = buf.getvalue()
        self.assertIn("`--search IP地址存储区域清除出错`", out)
        self.assertIn("`--search 网络设置存储区域清除错误`", out)
        # 全量换出来的混合写法库里不存在，不该出现在建议里。
        self.assertNotIn("`--search 网络设置存储区域清除出错`", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_page_returns_plain_text_without_tags(self):
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        page = book.page("text/0C05B.html")
        book.close()
        self.assertIsNotNone(page)
        self.assertIn("DPLSY", page["text"])
        self.assertNotIn("<p", page["text"], "标签没去干净")
        self.assertNotIn("&lt;", page["text"], "HTML 实体没解码")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instruction_variants_stay_separate_on_one_page(self):
        """`DPLSY` 的两个写法同页：FX3 兼容的 `(d)` 是 Y 编号，FX5 的是轴编号。

        早先整页抓表，两个变体都拿到页面最后那张表，于是 FX3 兼容那份被显示成
        「轴编号 K1～K4」——把两种写法混成一种。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        blocks = [b for b in book.instruction_tables() if "DPLSY" in b["names"]]
        book.close()
        self.assertGreaterEqual(len(blocks), 2, "同页两个变体没拆开")
        last = {}
        for block in blocks:
            if len(block["operands"]) < 3:
                continue
            last[block["raw"]] = block["operands"][2].get("内容", "")
        self.assertIn("位软元件", last.get("DPLSY[指定了FX3兼容操作数的情况]", "缺"))
        self.assertIn("轴编号", last.get("DPLSY[指定了FX5操作数的情况]", "缺"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_matrix_semantics_match_instruction(self):
        """真库守矩阵语义：`OUT` 的目标不能用常数，`MOV` 的源可以用。

        这两条是手册语义的硬事实，矩阵解析错了立刻能看出来——比「有输出」有用。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        # 同名多变体（`MOV(P)` 与 `MOV(P) [KnS /BL \KnS ]`）只认第一个：
        # 后一个变体只接受位指定写法，`(s)` 本来就不含 `K、H`。
        blocks = {}
        for block in book.instruction_tables():
            for name in block["names"]:
                blocks.setdefault(name, block)
        out_block = blocks.get("OUT")
        mov_block = blocks.get("MOV")
        book.close()
        self.assertIsNotNone(out_block, "手册里没有 OUT")
        self.assertIsNotNone(mov_block, "手册里没有 MOV")

        out_devices = out_block["devices"].get("(d)") or []
        self.assertTrue(any("X、Y" in name for name in out_devices),
                        "OUT 的目标连位软元件都不能用，矩阵解析错了")
        self.assertFalse(any("K、H" in name for name in out_devices),
                         "OUT 的目标不可能是常数")

        mov_src = mov_block["devices"].get("(s)") or []
        mov_dst = mov_block["devices"].get("(d)") or []
        self.assertTrue(any("K、H" in name for name in mov_src),
                        "MOV 的源可以用常数，矩阵说不行")
        self.assertFalse(any("K、H" in name for name in mov_dst),
                         "MOV 的目标不可能是常数，矩阵说可以")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_footnote_overrides_matrix_checkmark(self):
        """**矩阵勾了不等于能用**：`SET` 的 `(d)` 在 `T、ST、C` 上都有勾，
        脚注 `*2` 写「不能使用T、ST、C」。

        这条是这一轮最要紧的断言。只给矩阵不给脚注，`--instr SET` 会告诉用户
        「`SET T0` 可以」——有值、有勾、看着没问题，但手册明说不行。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        blocks = {}
        for block in book.instruction_tables():
            for name in block["names"]:
                blocks.setdefault(name, block)
        book.close()
        block = blocks.get("SET")
        self.assertIsNotNone(block, "手册里没有 SET")

        allowed = block["devices"].get("(d)") or []
        self.assertTrue(any("T、ST、C" in name for name in allowed),
                        "矩阵本来在 T、ST、C 上打了勾，现在没读到")
        notes = block["notes"]
        self.assertIn("*2", notes, "脚注没取到")
        self.assertIn("不能使用T、ST、C", notes["*2"],
                      "脚注正文变了——正是这句推翻了矩阵的勾")
        marks = (block.get("device_marks") or {}).get("(d)") or {}
        column = next(name for name in allowed if "T、ST、C" in name)
        self.assertEqual(marks.get(column), ["*2"],
                         "勾所在的列没挂上脚注标记，用户看不到「其实不能用」")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_matrix_footnote_marker_resolves(self):
        """矩阵格子里引用的每个 `*n`，同一节里都要有正文。

        全库实测 246 处引用、246 处有着落、0 处悬空。悬空就意味着用户看到
        `T、ST、C*2` 却翻不到 `*2` 是什么——比不显示标记更糟，因为它看起来
        像是给了个答案。
        """
        dangling = []
        for book in self.mi.catalogs(MANUAL_ROOT):
            for block in book.instruction_tables():
                notes = block.get("notes") or {}
                for per in (block.get("device_marks") or {}).values():
                    for category, marks in per.items():
                        for marker in marks:
                            if marker not in notes:
                                dangling.append("%s %s %s %s"
                                                % (book.meta["manual"],
                                                   block["names"][0], category, marker))
            book.close()
        self.assertEqual(dangling, [], "有脚注标记翻不到正文")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_tables_keeps_grid_structure(self):
        """`--tables` 按网格给表：12 列的表不能压成一行一段。

        `--page` 把整页压成纯文本，2 列表还看得懂，12 列的软元件矩阵就成一团——
        列与列的关系就是内容本身。顺带守住「比较符号是文本」：`指令符号` 表里
        第一列是 `=(_U)` 这样的真符号，`--instr LD=` 的解释就靠它。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        tables = book.tables("text/0B000.html")
        missing = book.tables("text/ZZZZZ.html")
        book.close()
        self.assertIsNone(missing, "没有这一页要返回 None，不能给空列表")
        self.assertTrue(tables, "这一页有 5 张表")
        for table in tables:
            self.assertEqual(table["cols"], max(len(r) for r in table["grid"]))
            for row in table["grid"]:
                self.assertEqual(len(row), table["cols"], "网格不是矩形，列对不上")
        wide = max(tables, key=lambda t: t["cols"])
        self.assertEqual(wide["cols"], 12, "软元件矩阵是 12 列")
        symbols = [t for t in tables if t["grid"][0][0] == "指令符号"]
        self.assertTrue(symbols, "没有指令符号表")
        operators = [row[0] for row in symbols[0]["grid"][1:]]
        self.assertIn("=(_U)", operators, "比较符号取不到，`--instr LD=` 就无从解释")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_instr_accepts_symbol_form(self):
        """`--instr "LD="` 要退到 `LD` 那一节，并且说清「本节覆盖所有比较符号」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--instr", "LD=", "--manual", "JY997D58901",
                                 "--limit", "1"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertIn("LD○", out, "没说明符号是占位图")
        self.assertIn("text/0B000.html", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_instr_unknown_points_to_symbol_and_tables(self):
        """彻底查不到的助记符退 1，并且把三条出路写清（族名 / `--symbol` / `--tables`）。

        `+` 不再走这条路了（一览表里有），所以拿一个真不存在的名字验错误分支。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--instr", "ZZZZ", "--manual", "JY997D58901"])
        self.assertEqual(code, self.mi.EXIT_THRESHOLD)
        text = err.getvalue()
        self.assertIn("--symbol", text)
        self.assertIn("--tables", text)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_overview_lists_pure_symbol_instructions(self):
        """一览表里有纯符号指令，`处理内容` 一列写着操作数形态。

        `+` 在手册里没有按助记符分节的节（`<h5>` 里符号是图），它只在
        「算术运算指令」开头那张「指令符号 / 处理内容 / 参阅目标」表里出现，
        `处理内容` 写着 `(d)+(s) → (d)`（2 个）与 `(s1)+(s2) → (d)`（3 个）——
        **这就是操作数个数**。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        rows = book.overview()
        book.close()
        self.assertGreater(len(rows), 500, "一览表读得太少，表头匹配漏了")
        plus = [r for r in rows if r["symbol"] == "+"]
        self.assertEqual(len(plus), 2, "`+` 应该有 2 个操作数形态")
        shapes = {r["content"] for r in plus}
        self.assertIn("(d)+(s) → (d)", shapes)
        self.assertIn("(s1)+(s2) → (d)", shapes)
        self.assertTrue(all(r["target"].startswith("+(P)") for r in plus),
                        "参阅目标要指向详细节，否则用户还得自己找")
        self.assertTrue(all(r["page"] for r in plus))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_overview_prefilter_does_not_drop_any_row(self):
        """`指令符号` 前置过滤不能漏表——漏了不会报错，只会静默少几行。

        过滤的前提是「凡有这张表的页，原始 HTML 里一定有字面量 `指令符号`」。
        前提哪天不成立（手册改版把表头拆进标签、换了个写法），`overview()`
        照样返回一个看起来正常的列表，只是少了几百行——这种错只能靠
        **和一份不过滤的参照实现逐行比**发现。参照实现在用例里重写一遍，
        不能调用被测代码自己。
        """
        def reference(book):
            con = book._db("C")
            if con is None:
                return []
            out = []
            for url, raw in con.execute(
                    "select CNT_URL, CNT_TEXT from TBL_CONTENT").fetchall():
                if not raw:
                    continue
                for body in self.mi._TABLE.findall(raw):
                    grid = self.mi._grid(body)
                    if len(grid) < 2 or not grid[0]:
                        continue
                    head = grid[0]
                    at_symbol = next((i for i, h in enumerate(head)
                                      if "指令符号" in h), None)
                    if at_symbol is None:
                        continue
                    try:
                        at_content = next(i for i, h in enumerate(head)
                                          if "处理内容" in h)
                        at_target = next(i for i, h in enumerate(head)
                                         if "参阅" in h or "参照" in h)
                    except StopIteration:
                        continue
                    for row in grid[1:]:
                        symbol = row[at_symbol] if at_symbol < len(row) else ""
                        if not symbol:
                            continue
                        out.append({
                            "page": url, "symbol": symbol,
                            "content": row[at_content] if at_content < len(row) else "",
                            "target": row[at_target] if at_target < len(row) else "",
                        })
            return out

        books = self.mi.catalogs(MANUAL_ROOT)
        fast, slow = {}, {}
        for book in books:
            fast[book.key] = book.overview()
        for book in books:
            slow[book.key] = reference(book)
        for book in books:
            book.close()
        self.assertGreater(sum(len(v) for v in fast.values()), 5000,
                           "一览表读得太少，用例前提不成立")
        self.assertEqual({k: len(v) for k, v in fast.items()},
                         {k: len(v) for k, v in slow.items()},
                         "前置过滤改变了行数")
        for key in fast:
            self.assertEqual(fast[key], slow[key], "%s 的行内容不一致" % key)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_symbol_finds_comparison_family(self):
        """`--symbol "="` 要能查到 `LD=、AND=、OR=` 那一行。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--symbol", "=", "--manual", "JY997D58901",
                                 "--limit", "2"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertIn("LD=", out)
        self.assertIn("text/06001.html", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_instr_falls_back_to_overview_for_pure_symbol(self):
        """`--instr "+"` 退到一览表，退 0 而不是 1——它查到了东西。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--instr", "+", "--manual", "JY997D58901"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK, "查到了就该退 0")
        self.assertIn("(d)+(s) → (d)", out)
        self.assertIn("一览表", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_symbol_exits_threshold_when_absent(self):
        """查不到的符号退 1（达阈值），并说清一览表收什么。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--symbol", "ZZZZ", "--manual", "JY997D58901"])
        self.assertEqual(code, self.mi.EXIT_THRESHOLD)
        self.assertIn("一览表", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_error_codes_reads_fx5_master_table(self):
        """FX5 应用篇的错误代码一览：504 行，`1080H` 那条要能原样读出来。

        只收**主表**（首列「出错代码/错误代码」+ 名称 + 原因 + 处理方法）。手册里
        还有大量两列的页内小表（`出错代码(SD0) / 内容`），收进来会让同一个码
        返回几十条重复。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.error_codes()
        one = book.error_codes("1080H")
        book.close()
        self.assertGreater(len(rows), 400, "主表没读全")
        self.assertEqual(len(one), 1, "一个代码在主表里只该出现一次")
        hit = one[0]
        self.assertEqual(hit["name"], "超过ROM写入次数")
        self.assertIn("更换CPU模块", hit["fix"])
        self.assertTrue(hit["page"].startswith("text/"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_error_codes_hits_range_row(self):
        """`1825H` 落在 `1821H～182CH`（轴1～12 RUN中写入出错）这一行里。"""
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.error_codes("1825H")
        book.close()
        self.assertEqual(len(rows), 1)
        self.assertIn("1821H", rows[0]["code"])
        self.assertIn("RUN中写入", rows[0]["name"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_three_column_master_table_is_collected(self):
        """结束代码一览是**三列、没有名称列**，也必须收。

        `SH082170CHN-H text/2D003.html` 表头是
        `错误代码 / 异常内容和原因 / 处理方法`——名称折进了原因里。
        按「必须有名称列」筛，会把 258/241/123/108/106 行这五张主表整张丢掉，
        `--error C051` 于是只答得出一张图。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "SH082170CHN-H")
        rows = book.error_codes("C051H")
        book.close()
        hit = next((r for r in rows if r["page"] == "text/2D003.html"), None)
        self.assertIsNotNone(hit, "三列主表没收到")
        self.assertEqual(hit["name"], "", "这张表没有名称列，不许编一个出来")
        self.assertIn("应修改读取/写入点数", hit["fix"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_nameless_small_table_is_still_dropped(self):
        """没有名称列、又只有十几行的页内提示表，仍然不收。

        放开三列之后最容易出的事就是「顺手全收」，那会让 `--error 1080`
        返回几十条重复。`BCNP59990343-H` 的这类表最大 15 行，仍该是 0 行。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "BCNP59990343-H")
        rows = book.error_codes()
        book.close()
        self.assertEqual(rows, [], "页内小表被收进来了")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_figure_cell_keeps_marker_drops_book_title(self):
        """格印成图时只留 `[图]`，不把手册标题当名称。

        `_cell` 会把 `img` 的 alt 拼在 `[图]` 后面，而这些手册的 alt 就是
        **手册标题**——`名称：[图] MELSEC iQ-R 以太网用户手册(应用篇)` 读起来
        像答案，其实一个字的信息都没有。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.key == "SH081316CHN-S")
        rows = book.error_codes("C051H")
        book.close()
        self.assertTrue(rows)
        self.assertEqual(rows[0]["name"], "[图]")
        self.assertEqual(rows[0]["cause"], "[图]")

    def test_error_main_threshold_sits_in_the_measured_gap(self):
        """阈值必须落在 21 与 106 之间的空档里，不能贴着某一侧。

        实测没有名称列的代码表行数：258 / 241 / 123 / 108 / 106 / **21** / 20 / 19 …
        贴着 21 会把页内小表放进来，贴着 106 会把主表挡在外面。
        """
        self.assertGreater(self.mi._ERROR_MAIN_MIN_ROWS, 21)
        self.assertLess(self.mi._ERROR_MAIN_MIN_ROWS, 106)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_same_book_two_meanings_are_both_printed(self):
        """同一本手册里同一个代码有两种说法时，两种都要印。

        `SH081316CHN-S` 的 `4110H` 既是「CPU模块相关出错」（复位后重试）又是
        「在线模块更换出错」（断电后换模块）——是两件事。原来只取 `rows[0]`，
        第二种直接消失；实测 51 组有这种情况，而文本输出就是用户看到的全部。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--error", "4110", "--manual", "SH081316CHN-S"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertIn("CPU模块相关出错", out)
        self.assertIn("在线模块更换出错", out)
        self.assertIn("同一本手册里的另一种说法", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_shown_equals_printed_blocks(self):
        """`--json` 的 `shown` 必须等于文本模式印出的块数。

        `0000H` 在 `JY997D58701-AA` 里有 5 行、内容逐字段相同，文本只印 1 块。
        `count` 是原始行数、`shown` 是去重后的说法数——只给 `count` 会让人以为
        印漏了，只给 `shown` 又看不出原始命中量。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--error", "0000", "--manual", "JY997D58701"])
        blocks = buf.getvalue().count("  名称：")
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--error", "0000", "--manual", "JY997D58701", "--json"])
        data = json.loads(buf.getvalue())
        self.assertGreater(data["count"], data["shown"], "这个码本来就该有重复行")
        self.assertEqual(data["shown"], blocks, "shown 与文本块数不一致")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_error_accepts_hex_prefixes(self):
        """`--error 0x1080` 与 `--error 1080` 查到同一条。"""
        outs = []
        for form in ("1080", "0x1080", "H1080"):
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = self.mi.main(["--error", form, "--manual", "JY997D58701"])
            self.assertEqual(code, self.mi.EXIT_OK, form)
            outs.append(buf.getvalue())
        self.assertEqual(len(set(outs)), 1, "三种写法给的结果不一样")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_error_says_absent_is_not_nonexistent(self):
        """查不到时说「没查到不等于不存在」，不能给一句「没有这条」。

        FX5 错误代码全表在 CPU 模块用户手册（硬件篇）一类手册里，本机不一定装了；
        把「本机没装」说成「手册没有」，用户会去改本来没问题的程序。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--error", "9FFF", "--manual", "JY997D58701"])
        self.assertEqual(code, self.mi.EXIT_THRESHOLD)
        self.assertIn("没查到不等于不存在", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_error_rejects_non_code(self):
        """不像代码的参数退 2（用法错），不要退 1——那是「查过没有」的意思。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--error", "不是代码", "--manual", "JY997D58701"])
        self.assertEqual(code, self.mi.EXIT_USAGE)
        self.assertIn("不像错误代码", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_range_column_symbol_is_not_empty(self):
        """「范围」列取到的是 `—` 或 `[图]`，**从来不是空**。

        以前文档写「范围列是公式图、取出来是空的」——不准确。FX5 指令篇 1677 格
        一张图都没有、70% 是 `—`；MX 控制器编程手册 71% 是图（记 `[图]`）。
        两本都是 0 格空值：空值会让「手册没规定」和「没解析出来」混成一件事。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        blocks = {name: block for block in book.instruction_tables()
                  for name in block["names"]}
        out_block = blocks.get("OUT")
        book.close()
        row = next(r for r in out_block["operands"] if r.get("操作数") == "(d)")
        self.assertEqual(row.get("范围"), "—",
                         "位软元件没有数值范围，手册写的是「—」不是空")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_range_column_never_blank_across_two_manuals(self):
        """两本口径相反的手册，范围列都**没有一格空值**。

        FX5 指令篇：全是文本，`—` 占多数；MX 控制器：`[图]` 占多数。
        只要有一本出空格，`--instr` 的「范围」就和「手册没规定」分不开了。
        """
        for manual, marker in (("JY997D58901", "—"), ("SH082692CHN", "[图]")):
            book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                        if b.meta["manual"] == manual)
            seen = []
            for block in book.instruction_tables():
                seen += [r["范围"] for r in block["operands"] if "范围" in r]
            book.close()
            self.assertGreater(len(seen), 500, "%s 没读到范围列" % manual)
            self.assertNotIn("", seen, "%s 的范围列出现空值" % manual)
            self.assertIn(marker, seen, "%s 里没有 %s" % (manual, marker))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_prefers_table_with_device_matrix(self):
        """同样多操作数时，带软元件矩阵的表排前面。

        不加这条，`--instr OUT` 第一条是 iQ-R 运动模块手册那张三行简表（没有矩阵），
        用户得自己翻到 FX5。矩阵只有指令篇/编程手册印。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        hits = [b for b in book.instruction_tables() if "OUT" in b["names"]]
        book.close()
        self.assertTrue(hits)
        self.assertTrue(any(b["devices"] for b in hits), "FX5 的 OUT 没有矩阵")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_inc_table_columns_not_shifted(self):
        """真库守 `INC` 表：`(d)` 的内容必须是「进行+1的软元件」。

        这条守着「整表右移一格」的 bug——错位时 `内容` 会取到变体名 `INC(P)`。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        blocks = [b for b in book.instruction_tables() if "INC" in b["names"]]
        book.close()
        self.assertTrue(blocks, "手册里没有 INC")
        rows = [r for b in blocks for r in b["operands"] if r.get("操作数") == "(d)"]
        self.assertTrue(rows, "INC 的操作数表里没有 (d)")
        for row in rows:
            self.assertIn("进行+1的软元件", row.get("内容", ""),
                          "内容取成了变体名——整表右移一格")
            self.assertNotEqual(row.get("内容", ""), row.get("操作数(2)", ""),
                                "内容与变体列相同，说明列没展开")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_operand_table_is_rectangular_after_expanding_spans(self):
        """展开 `rowspan`/`colspan` 后，414 张操作数表的每一行都要等长。

        不等长就意味着 `dict(zip(head, row))` 会错位。带 span 的表实测 76 张。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        con = book._db("C")
        raws = con.execute("select CNT_TEXT from TBL_CONTENT").fetchall()
        tables = ragged = 0
        for (raw,) in raws:
            if not raw:
                continue
            for body in self.mi._TABLE.findall(raw):
                grid = self.mi._grid(body)
                if not grid or not grid[0] or grid[0][0] != "操作数":
                    continue
                if not any("数据类型" in cell for cell in grid[0]):
                    continue
                tables += 1
                if len({len(row) for row in grid}) > 1:
                    ragged += 1
        book.close()
        self.assertGreater(tables, 300, "操作数表太少，可能读错了库")
        self.assertEqual(ragged, 0, "有 %d 张表展开后仍不等长" % ragged)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_axis_position_table_matches_manual(self):
        """`AXIS_INSTRUCTIONS` 的轴号位置必须落在手册的 `(d1)`/`(d)` 上。

        手册给的是操作数表，第 `pos` 行就是程序里第 `pos+1` 个操作数。

        **这一位有两种语义，不能只认一种**：FX5 写法是「轴编号 `K1～K4`」，
        FX3 兼容写法是「输出脉冲的位软元件(Y)编号 `0～3`」。`_axis_number` 只认
        `K([1-4])`，所以实际只处理 FX5 写法——这里断言的是「位置对」，不是
        「两种写法都判」。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        blocks = {}
        for block in book.instruction_tables():
            for name in block["names"]:
                blocks.setdefault(name, []).append(block)
        book.close()
        for cmd, pos in self.review.AXIS_INSTRUCTIONS.items():
            with self.subTest(cmd=cmd):
                found = blocks.get(cmd)
                if not found:
                    # `PLSR`/`DPLSR` 是 FX3 指令，FX5 手册里没有——见附10「代替功能」。
                    self.assertIn(cmd, {"PLSR", "DPLSR"},
                                  "%s 在手册里查不到，但也不在已知的 FX3 遗留名单里" % cmd)
                    continue
                for block in found:
                    if len(block["operands"]) <= pos:
                        continue
                    content = block["operands"][pos].get("内容", "")
                    self.assertTrue(
                        "轴编号" in content or "(Y)" in content,
                        "%s 第 %d 个操作数既不是轴编号也不是 Y 编号：%s"
                        % (cmd, pos + 1, content))


    # ---- 特殊继电器/寄存器（--device）----

    def test_norm_device_is_decimal_not_hex(self):
        """`SM51` 是第五十二号，不是 `0x51`——软元件编号是十进制。

        错误代码是十六进制、软元件编号是十进制，两套混了会静默查错行：
        `_norm_code("SM51")` 会返回空串（`SM` 不是十六进制数），所以这里
        必须另写一个归一化，不能复用 `--error` 那个。
        """
        self.assertEqual(self.mi._norm_device("sm51"), ("SM", 51))
        self.assertEqual(self.mi._norm_device(" SM 51 "), ("SM", 51))
        self.assertEqual(self.mi._norm_device("SD6020"), ("SD", 6020))
        self.assertIsNone(self.mi._norm_device("SM"))
        self.assertIsNone(self.mi._norm_device("51"))

    def test_device_cell_hits_expands_range_by_number(self):
        """`SM1225` 落在 `SM1220～SM1229` 里——区间按数值比，不按字符串比。"""
        cell = "SM1220～SM1229"
        self.assertTrue(self.mi._device_cell_hits(cell, ("SM", 1225)))
        self.assertTrue(self.mi._device_cell_hits(cell, ("SM", 1220)))
        self.assertFalse(self.mi._device_cell_hits(cell, ("SM", 1230)))
        # 前缀不同不算命中：`SD1225` 不是 `SM1225`。
        self.assertFalse(self.mi._device_cell_hits(cell, ("SD", 1225)))

    def test_device_cell_hits_splits_multi_code_cell(self):
        """一格并列多个编号（419 行是这种）：`SM4984、SM4988、…`。"""
        cell = "SM4984、SM4988、SM4992、SM4996"
        self.assertTrue(self.mi._device_cell_hits(cell, ("SM", 4988)))
        self.assertFalse(self.mi._device_cell_hits(cell, ("SM", 4989)))

    def test_support_icon_is_not_a_global_symbol(self):
        """`i8.gif` 在正文里是项目符号，在「支持的CPU模块」列里才是「支持」。

        全库 `i8` 21961 次、`i9` 13011 次，绝大多数是列表圆点。把它加进
        `_SYMBOLS` 会让正文里的圆点全变成 `○`——所以符号表是按**用在哪**
        选的，不是按图选的。
        """
        raw = '<img src="../img1/i8.gif" />'
        self.assertEqual(self.mi._cell(raw), self.mi._MISSING_IMAGE)
        self.assertEqual(self.mi._cell(raw, self.mi._SUPPORT_SYMBOLS), "○")
        self.assertEqual(
            self.mi._cell('<img src="../img1/i9.gif" />', self.mi._SUPPORT_SYMBOLS), "×")

    def test_device_table_finds_model_row_below_group_header(self):
        """表头两层：第 0 行分组、第 1 行型号。按「哪行含 FX5」定位。"""
        grid = [
            ["编号", "名称", "内容", "支持的CPU模块", "支持的CPU模块", "支持的CPU模块", "R/W"],
            ["编号", "名称", "内容", "FX5S", "FX5UJ", "FX5U/ FX5UC", "R/W"],
            ["SM51", "电池过低锁存", "OFF： 正常 ON： 电池过低", "×", "×", "○ *1", "R"],
        ]
        rows = self.mi._device_table(grid, {"*1": "仅FX5U CPU模块支持。"})
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["code"], "SM51")
        self.assertEqual(row["support"],
                         {"FX5S": "×", "FX5UJ": "×", "FX5U/ FX5UC": "○ *1"})
        self.assertEqual(row["rw"], "R")
        # 行里引用了 `*1`，脚注就要跟着走——勾了 ○ 但只对 FX5U 成立。
        self.assertEqual(row["notes"], {"*1": "仅FX5U CPU模块支持。"})

    def test_device_table_keeps_extra_column_from_shifting_fields(self):
        """8 列表（多一列 `默认`）按语义取列，不能整表错位。

        写死列号的话「内容」会取到默认值、「R/W」会取到支持列——每个字段都错
        一位，而且**看起来仍有值**，不会报错。
        """
        grid = [
            ["编号", "名称", "内容", "默认", "支持的CPU模块", "支持的CPU模块",
             "支持的CPU模块", "R/W"],
            ["编号", "名称", "内容", "默认", "FX5S", "FX5UJ", "FX5U/ FX5UC", "R/W"],
            ["SD5020", "脉冲宽度测定", "存储测定值。", "00000000H", "○", "○", "×", "R/W"],
        ]
        row = self.mi._device_table(grid, {})[0]
        self.assertEqual(row["code"], "SD5020")
        self.assertEqual(row["content"], "存储测定值。")
        self.assertEqual(row["rw"], "R/W")
        self.assertEqual(row["support"]["FX5U/ FX5UC"], "×")

    def test_device_table_rejects_grid_without_model_row(self):
        """没有 FX5 型号行的表不是这张表——`编号/名称/内容` 三列的普通表多得是。"""
        grid = [
            ["编号", "名称", "内容", "R/W"],
            ["SM0", "最新自诊断出错", "OFF： 无错误", "R"],
        ]
        self.assertIsNone(self.mi._device_table(grid, {}))

    def test_register_table_reads_iqr_shape(self):
        """iQ-R 附5「特殊寄存器一览」：`编号|名称|内容|详细内容|设置侧|CPU`。

        和 FX5 那张表**不是一套结构**：没有 `R/W`、多一列 `详细内容`、
        `CPU` 是类别（`ALL`/`Rn`/`RnP`）不是具体型号。
        """
        grid = [
            ["编号", "名称", "内容", "详细内容", "设置侧(设置时间)", "CPU"],
            ["SD11", "自诊断出错代码", "自诊断出错代码2",
             "诊断中出错时的出错代码按编号顺序存储。", "S(发生出错时)", "ALL"],
        ]
        rows = self.mi._register_table(grid, {})
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["shape"], "register")
        self.assertEqual(row["code"], "SD11")
        self.assertEqual(row["detail"], "诊断中出错时的出错代码按编号顺序存储。")
        self.assertEqual(row["setter"], "S(发生出错时)")
        self.assertEqual(row["cpu"], "ALL")
        # `设置侧` 不许折算成 `R/W`：说的是「谁写」，不是「你读还是写」。
        self.assertEqual(row["rw"], "")
        self.assertEqual(row["support"], {})

    def test_register_table_rejects_fx5_shape(self):
        """带 `支持的CPU模块` 的表是 FX5 那套，`_register_table` 不许抢。"""
        grid = [
            ["编号", "名称", "内容", "支持的CPU模块", "R/W"],
            ["SM51", "电池过低锁存", "OFF： 正常", "○", "R"],
        ]
        self.assertIsNone(self.mi._register_table(grid, {}))

    def test_register_table_requires_single_code_column(self):
        """轴横过来的表（4 个 `编号` 列）不是这张表——编号不在同一列里。

        FX5 指令篇 `text/0C05A.html` 的定位软元件表就是这种：
        `轴编号|轴编号|轴编号|轴编号|名称|内容`，第 2 行才是 `1|2|3|4`。
        硬收会把轴号当编号，或者把 4 个轴压成一行。
        """
        grid = [
            ["轴编号", "轴编号", "轴编号", "轴编号", "名称", "内容"],
            ["1", "2", "3", "4", "名称", "内容"],
            ["1", "2", "3", "4", "SM5500", "定位指令驱动中"],
        ]
        self.assertIsNone(self.mi._register_table(grid, {}))

    def test_register_table_drops_legend_rows(self):
        """`编号` 列里混着图例行（`项目`/`说明`），只收真像编号的格子。"""
        grid = [
            ["编号", "名称", "内容", "详细内容", "设置侧(设置时间)"],
            ["项目", "说明", "说明", "说明", "说明"],
            ["SM0", "最新自诊断出错", "OFF： 无错误", "上电后清除。", "S"],
            ["SMD0", "链接寄存器", "…", "…", "U"],
        ]
        rows = self.mi._register_table(grid, {})
        self.assertEqual([r["code"] for r in rows], ["SM0", "SMD0"])

    def test_register_table_requires_detail_or_setter(self):
        """既没 `详细内容` 也没 `设置侧` 的 `编号|名称|内容` 表不是这张表。

        列数够（≥5）、有单 `编号` 列、有 `名称` 和 `内容`——只差这两个标志列。
        不认这条就会把 `编号|名称|内容|备注|参照` 这类普通表整片收进来。
        """
        grid = [
            ["编号", "名称", "内容", "备注", "参照"],
            ["SM0", "最新自诊断出错", "OFF： 无错误", "—", "—"],
        ]
        self.assertIsNone(self.mi._register_table(grid, {}))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_devices_reads_special_relay_support_column(self):
        """`SM51 电池过低锁存`：FX5S/FX5UJ 不支持、FX5U/FX5UC 支持、只读。

        这一行是符号表的试金石——三格两图，`×` 出现在前两格说明 `i9.gif`
        真的换成了「不支持」，而不是都落成 `[图]`。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.devices(("SM", 51))
        book.close()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["name"], "电池过低锁存")
        self.assertEqual(row["rw"], "R")
        self.assertEqual(row["support"],
                         {"FX5S": "×", "FX5UJ": "×", "FX5U/ FX5UC": "○"})
        self.assertTrue(row["page"].startswith("text/"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_support_column_is_not_all_checkmarks(self):
        """支持列必须两种符号都有，且**一格都不是 `[图]`**。

        只换 `i8` 不换 `i9`，支持列就变成「全都支持」；两个都不换，整列 `[图]`，
        「FX5UJ 支不支持」这个问题永远查不出来。全库实测 ○ 2898 / × 370。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.devices()
        book.close()
        marks = {}
        for row in rows:
            for value in row["support"].values():
                key = value.split(" ")[0]
                marks[key] = marks.get(key, 0) + 1
        self.assertGreater(len(rows), 1000, "特殊继电器/寄存器一览没读全")
        self.assertGreater(marks.get("○", 0), 2000)
        self.assertGreater(marks.get("×", 0), 300)
        self.assertNotIn("[图]", marks, "支持列还有没换符号的格子")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_range_row_hits_inside_range(self):
        """`SM1225` 落在 `SM1220～SM1229`（数据记录设置）这一行里。"""
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.devices(("SM", 1225))
        book.close()
        self.assertEqual(len(rows), 1)
        self.assertIn("SM1220", rows[0]["code"])
        self.assertIn("数据记录", rows[0]["name"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_rw_column_can_be_a_footnote_marker(self):
        """`R/W` 列可以是 `*2`——权限随锁存器设置变，不是一个固定值。

        4 行是这种（`SD8740` 站号设置）。打 `读写：*2` 等于什么都没说，
        所以显示层要把它翻成「随设置变化」并把脚注带出来。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.devices(("SD", 8740))
        book.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["rw"], "*2")
        self.assertIn("锁存", " ".join(rows[0]["notes"].values()))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_footnote_limits_merged_model_column(self):
        """`FX5U/ FX5UC` 是**一列两型号**，勾了 ○ 也分不出是哪一个。

        1097 行里 188 行（17%）是这种：合并列勾了 ○，脚注却写「仅FX5U CPU模块
        支持」或「FX5UC CPU模块不支持串行通信用CH2的软元件」。只看矩阵会得出
        「FX5UC 也支持」——这是有值、有勾、看不出问题的那一类错。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = book.devices()
        book.close()
        trap = [r for r in rows
                if any("/" in m and "○" in v for m, v in r["support"].items())
                and any("FX5U" in b for b in r["notes"].values())]
        self.assertGreater(len(trap), 150)
        one = next(r for r in trap if r["code"].startswith("SM6020"))
        self.assertIn("仅FX5U", " ".join(one["notes"].values()))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_accepts_lowercase_and_spaces(self):
        """`sm51` / `SM 51` / `SM51` 查到同一条——「查不到」不该是大小写问题。

        只比首行之后的内容：首行会把用户原样敲的查询词回显出来（`「sm51」`），
        那是应该不一样的。
        """
        bodies = []
        for form in ("sm51", "SM51", "SM 51"):
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = self.mi.main(["--device", form, "--manual", "JY997D58701"])
            self.assertEqual(code, self.mi.EXIT_OK, form)
            bodies.append(buf.getvalue().split("\n", 1)[1])
        self.assertEqual(len(set(bodies)), 1, "三种写法给的结果不一样")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_searches_by_name_when_not_a_code(self):
        """不像编号就按名称查——「电池过低是哪个特殊继电器」用户手里没有编号。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "电池过低", "--manual", "JY997D58701"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertIn("SM51", out)
        self.assertIn("SM52", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_says_absent_is_not_nonexistent(self):
        """查不到时说「没查到不等于不存在」，不给一句「没有这个软元件」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "SM99999", "--manual", "JY997D58701"])
        self.assertEqual(code, self.mi.EXIT_THRESHOLD)
        self.assertIn("没查到不等于不存在", err.getvalue())


    # ---- 特殊继电器：两套编号 / 命名反转（1.86.0）----

    def test_device_prefix_hits_matches_each_code_in_cell(self):
        """一格并列多个编号时，前缀要按**每个编号**判，不拿整格文本比。

        整格 `startswith("SM4988")` 是假（格子里先出现的是 `SM4984`），
        但用户要的正是那一行。
        """
        cell = "SM4984、SM4988、SM4992、SM4996"
        self.assertTrue(self.mi._device_prefix_hits(cell, "SM4988"))
        self.assertTrue(self.mi._device_prefix_hits(cell, "sm49"))
        self.assertFalse(self.mi._device_prefix_hits(cell, "SM4990"))

    def test_device_prefix_hits_takes_range_endpoints_only(self):
        """区间只认两端：`SD1000` 命中，`SD1500` 不命中（中间没有单独成行）。"""
        cell = "SD1000～SD1999"
        self.assertTrue(self.mi._device_prefix_hits(cell, "SD1000"))
        self.assertTrue(self.mi._device_prefix_hits(cell, "SD1999"))
        self.assertFalse(self.mi._device_prefix_hits(cell, "SD1500"))
        self.assertFalse(self.mi._device_prefix_hits(cell, "SM1000"))

    def test_device_sort_key_is_numeric_not_lexical(self):
        """按「字母 + 数值」排：`SM8015` 在 `SM900` 后面，字符串排会反过来。"""
        codes = ["SM8015", "SM900", "SM80", "SM8000"]
        self.assertEqual(sorted(codes, key=self.mi._device_sort_key),
                         ["SM80", "SM900", "SM8000", "SM8015"])
        self.assertLess(self.mi._device_sort_key("SM8000"),
                        self.mi._device_sort_key("SM8000、SM8004"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_two_numbering_families_both_exist_with_different_wording(self):
        """`SM400` 与 `SM8000` 两套编号并存，手册给的原话不同。

        这条守的是「把 A 的原话安到 B 头上」：`始终ON` 是 `SM400` 的，
        `SM8000` 的原话是 `RUN监视、常开触点`。两族功能重复、都三型号支持。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        old = book.devices(("SM", 400))
        new = book.devices(("SM", 8000))
        clock_old = book.devices(("SM", 412))
        clock_new = book.devices(("SM", 8013))
        book.close()

        def fx5(rows):
            """只看 FX5 那套结构（`支持的CPU模块 + R/W`）的行。

            15002 页的系统时钟表也印 `SM400、SM8000`，但那是一格挂两号、
            只给名称的两列表——按 `[0]` 取会取到它。
            """
            return [r for r in rows if r["shape"] == "fx5"]

        self.assertEqual([r["name"] for r in fx5(old)], ["始终ON"])
        self.assertEqual([r["name"] for r in fx5(new)], ["RUN监视、常开触点"])
        # 同一个「1 秒时钟」在两个族里各有一个地址。
        self.assertEqual([r["name"] for r in fx5(clock_old)], ["1秒时钟"])
        self.assertEqual([r["name"] for r in fx5(clock_new)], ["1s时钟"])
        for row in (fx5(old)[0], fx5(new)[0], fx5(clock_old)[0], fx5(clock_new)[0]):
            self.assertTrue(all("○" in v for v in row["support"].values()),
                            "%s 三型号该全支持：%s" % (row["code"], row["support"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_sd_naming_is_inverted_from_intuition(self):
        """`SD6020` 手册名是「数字**输出**值」，`SD6180` 才是「数字**输入**值」。

        名字按模块视角起：A/D 把模拟量变数字量，对模块是输出；D/A 反过来。
        按「输入=AD」的直觉去搜会搜到 D/A 那一个。**`R/W` 列能独立判别**：
        只读的是转换结果（你读），读写的是设定值（你写）。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        ad = book.devices(("SD", 6020))
        da = book.devices(("SD", 6180))
        book.close()
        self.assertEqual(len(ad), 1)
        self.assertEqual(ad[0]["name"], "数字输出值")
        self.assertEqual(ad[0]["rw"], "R")
        self.assertIn("仅FX5U", " ".join(ad[0]["notes"].values()))
        self.assertEqual(len(da), 1)
        self.assertEqual(da[0]["name"], "数字输入值")
        self.assertEqual(da[0]["rw"], "R/W")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_sm50_is_error_clear_not_error_occurrence(self):
        """`SM50` = 出错解除（`R/W`），`SM8004` = 发生出错。

        网上流传「SM50 发生出错」把方向弄反了。`R/W` 本身就是旁证——状态量
        不会让你写。按流传说法写 `LD SM50` 判断「有没有错」永远不成立。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        clear = book.devices(("SM", 50))
        occur = book.devices(("SM", 8004))
        book.close()
        self.assertEqual(clear[0]["name"], "出错解除")
        self.assertEqual(clear[0]["rw"], "R/W")
        self.assertEqual(occur[0]["name"], "发生出错")
        self.assertEqual(occur[0]["rw"], "R")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_list_returns_clock_family(self):
        """`--device-list SM80` 一次给出整族，时钟四个周期都在里面。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "SM80", "--manual", "JY997D58701",
                                 "--limit", "60"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        for item in ("SM8011", "10ms时钟", "SM8012", "100ms时钟",
                     "SM8013", "1s时钟", "SM8014", "1min时钟"):
            self.assertIn(item, out)
        # 排序是数值序：SM8000 在 SM8015 前面，SM80 在 SM8000 前面。
        self.assertLess(out.index("SM8000"), out.index("SM8015"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_list_rejects_bad_prefix(self):
        """前缀至少要两个字母——`8` 不像编号前缀，退 2（用法错）不退 1。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "8", "--manual", "JY997D58701"])
        self.assertEqual(code, self.mi.EXIT_USAGE)
        self.assertIn("不像编号前缀", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_list_absent_says_not_nonexistent(self):
        """没有这个前缀时说「不等于不存在」，不给一句「没有」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "ZZ", "--manual", "JY997D58701"])
        self.assertEqual(code, self.mi.EXIT_THRESHOLD)
        self.assertIn("没查到不等于不存在", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_list_has_no_two_identical_lines(self):
        """清单里不许出现两行一模一样的字。

        `SD80` 有 5 行（1 行 FX5 + 4 行 iQ-R/iQ-L/MX），其中两行的 `detail`
        不同、其余字段全同。以前按全字段去重 → 打出**两行一样的 `S(出错时)`**，
        用户看不出差在哪，也不知道为什么重复。

        去重改成按「打印结果」比之后，同一族里任意两行都必须有可见差别，
        且 `×N` 之和要等于抬头报的原始行数。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "SD80", "--limit", "60"])
        self.assertEqual(code, self.mi.EXIT_OK)
        body = [ln for ln in buf.getvalue().splitlines()
                if ln.startswith("  ") and not ln.startswith("  （")]
        self.assertGreaterEqual(len(body), 3)
        self.assertEqual(len(body), len(set(body)),
                         "清单里有重复行：%s" % body)
        total = sum(int(re.search(r"×(\d+)", ln).group(1))
                    if re.search(r"×(\d+)", ln) else 1 for ln in body)
        self.assertIn("共 %d 行" % total, buf.getvalue(),
                      "`×N` 之和与抬头报的行数对不上")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_list_truncation_is_visible(self):
        """截断必须带 `…`，硬切会把半句话冒充成完整短语。

        `设置侧` 不是枚举：最长的是
        `S(电源ON → RUN/STOP → RUN时，每次END *3 )`（34 字）。硬切到 12 字
        剩 `S(电源ON → RU`，读起来像被截断的乱码但没有任何标记；140 行如此。
        """
        self.assertEqual(self.mi.clip_text("abc", 5), "abc")
        self.assertEqual(self.mi.clip_text("abcdef", 5), "abcd…")
        self.assertEqual(self.mi.clip_text(None, 3), "")
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = []
        for book in books:
            rows += book.devices()
        for book in books:
            book.close()
        long_setter = [r for r in rows if len(r["setter"]) > 12]
        self.assertTrue(long_setter, "没有长 `设置侧`，这条守卫失去了对象")
        for row in long_setter[:20]:
            clipped = self.mi.clip_text(row["setter"], 12)
            self.assertEqual(len(clipped), 12)
            self.assertTrue(clipped.endswith("…"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_list_model_names_keep_one_style(self):
        """支持列的型号缩写要一致：要么都带 `FX5` 前缀，要么都不带。

        以前只把 `FX5U/ FX5UC` 缩成 `U/UC`，打出 `FX5S○ FX5UJ○ U/UC○`——
        前两个带前缀、第三个不带，读起来像三种不同粒度。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "SM80", "--manual", "JY997D58701",
                                 "--limit", "40"])
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertNotIn(" U/UC", buf.getvalue())
        self.assertIn("FX5U/UC", buf.getvalue())

    # ---- 跨手册对账：分组 + 差异（1.93.0）----

    def _dev_row(self, **kw):
        """一条最小的 SM/SD 行，字段齐、可覆盖。"""
        row = {"code": "SM51", "name": "电池过低锁存", "content": "OFF： 正常",
               "support": {}, "rw": "", "detail": "", "setter": "", "cpu": "",
               "notes": {}, "shape": "register", "page": "text/1.html",
               "manual": "SH081316CHN-S", "title": "手册"}
        row.update(kw)
        return row

    def test_device_signature_ignores_page_and_manual(self):
        """指纹**不含** `page` / `manual`：同一行印在不同页不代表内容不同。

        含了的话「两本手册印同一张表」永远判不成同一组——它们的页号必然不同。
        """
        a = self._dev_row()
        b = self._dev_row(page="text/9.html", manual="SH082489CHN-H")
        self.assertEqual(self.mi._device_signature(a),
                         self.mi._device_signature(b))
        c = self._dev_row(setter="S(出错时)")
        self.assertNotEqual(self.mi._device_signature(a),
                            self.mi._device_signature(c))

    def test_group_device_hits_merges_identical_rows(self):
        """逐字段相同的并成一组，`count` 数**行**、`keys` 可能重复。"""
        hits = [self._dev_row(),
                self._dev_row(page="text/2.html", manual="SH082489CHN-H"),
                self._dev_row(page="text/3.html", manual="SH082494CHN-F"),
                self._dev_row(setter="S(出错时)", page="text/4.html")]
        groups = self.mi._group_device_hits(hits)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["count"], 3)
        self.assertEqual(groups[0]["keys"],
                         ["SH081316CHN-S", "SH082489CHN-H", "SH082494CHN-F"])
        self.assertEqual(groups[1]["count"], 1)
        self.assertEqual(groups[1]["row"]["setter"], "S(出错时)")

    def test_group_device_hits_keeps_duplicate_manual_in_keys(self):
        """同一本手册印两遍同样的行：`keys` 里出现两次，`count` 才是 2。

        去重成 1 会把「另有 1 行」写成「另有 0 行」，或者干脆不提示。
        """
        hits = [self._dev_row(), self._dev_row(page="text/2.html")]
        groups = self.mi._group_device_hits(hits)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["count"], 2)
        self.assertEqual(groups[0]["keys"],
                         ["SH081316CHN-S", "SH081316CHN-S"])

    def test_device_group_report_skips_single_manual_code(self):
        """只出现在一本手册里的编号不报差异——那不是「两种说法」。

        FX5 应用篇里 `SM6300、SM6340、SM6380、SM6420` 这一个编号格挂着三行
        不同功能（A/D 转换完成 / D/A 允许 / 温度转换完成），名称当然不同。
        拿它报「有 3 种名称」是把「一格三用途」说成「手册说法不一致」。
        """
        hits = [self._dev_row(code="SM6300", name="A/D转换完成标志"),
                self._dev_row(code="SM6300", name="D/A转换允许/禁止设置"),
                self._dev_row(code="SM6300", name="转换完成标志")]
        self.assertEqual(self.mi._device_group_report(hits), [])

    def test_device_group_report_lists_short_values(self):
        """短值全部列出来用 ` ｜ ` 隔开，字段名翻成中文。"""
        hits = [self._dev_row(setter="S(发生出错时)"),
                self._dev_row(setter="S(出错时)", manual="SH082489CHN-H")]
        lines = self.mi._device_group_report(hits)
        self.assertEqual(lines[0], "  SM51「电池过低锁存」2 组 / 2 本")
        self.assertIn("    设置侧：S(发生出错时) ｜ S(出错时)", lines)
        self.assertFalse(any("setter" in ln for ln in lines),
                         "字段名不许漏英文：%s" % lines)

    def test_device_group_report_collapses_long_values(self):
        """长值只报「N 种写法」——`详细内容` 上百字，列全会把真差异淹掉。"""
        hits = [self._dev_row(detail="长" * 40),
                self._dev_row(detail="另" * 40, manual="SH082489CHN-H")]
        lines = self.mi._device_group_report(hits)
        self.assertIn("    详细：2 种写法（`--manual` 逐本看）", lines)

    def test_device_group_report_marks_absent_column(self):
        """一格空着要说「该表未列」，不能空着——空着读起来像「值为空」。"""
        hits = [self._dev_row(cpu="ALL"),
                self._dev_row(cpu="", manual="SH082489CHN-H")]
        lines = self.mi._device_group_report(hits)
        self.assertIn("    CPU：ALL ｜ （该表未列）", lines)

    def test_device_group_report_lists_multiple_names(self):
        """同一编号在库里有两个名称时先报名称，再逐名比字段。"""
        hits = [self._dev_row(code="SD11", name="自诊断出错代码"),
                self._dev_row(code="SD11", name="自诊断错误代码",
                              manual="SH082504CHN-B")]
        lines = self.mi._device_group_report(hits)
        self.assertTrue(any("SD11 有 2 种名称" in ln for ln in lines), lines)
        self.assertTrue(any("自诊断出错代码（1 本）" in ln for ln in lines), lines)

    def _dev_by_code(self, mapping):
        """把 `{名称: books}` / `{名称: (books, detail)}` 拼成 `by_code` 的形状。"""
        out = {}
        for (shape, code), names in mapping.items():
            bucket = {}
            for name, value in names.items():
                if isinstance(value, tuple) and len(value) == 2:
                    books, detail = value
                else:
                    books, detail = value, ""
                if isinstance(books, str):
                    books = (books,)
                bucket[name] = {"books": set(books), "details": {detail}}
            out[(shape, code)] = bucket
        return out

    def test_other_names_lists_names_the_query_cannot_reach(self):
        """名称查询只捞到含查询词的那几种，别的叫法要单独报出来。

        实测 `SM402`：`RUN后仅1个扫描ON`（3 本）、`RUN后仅1次扫描ON`（1 本）、
        `RUN后仅在1个扫描中ON`（1 本）、`RUN后仅在1次扫描中ON`（2 本）。查
        「仅1个扫描」只看到 3 本，另外 4 本的名字里没有这几个字。
        """
        detail = "•RUN后仅在1个扫描中ON。•本继电器只有在扫描执行类型程序中才能使用。"
        by_code = self._dev_by_code({("register", "SM402"): {
            "RUN后仅1个扫描ON": (("A", "B", "C"), detail),
            "RUN后仅1次扫描ON": (("D",), detail),
            "RUN后仅在1个扫描中ON": (("E",), detail),
            "RUN后仅在1次扫描中ON": (("F", "G"), detail),
        }})
        hits = [self._dev_row(code="SM402", name="RUN后仅1个扫描ON",
                              detail=detail, manual=m) for m in ("A", "B", "C")]
        got = self.mi._other_names(hits, [], by_code)
        self.assertEqual(len(got), 1)
        code, same, diff, unsure = got[0]
        self.assertEqual(code, "SM402")
        self.assertEqual((diff, unsure), ([], []))
        # 藏起来 2 本的排最前，同本数按名称排。
        self.assertEqual(same, [("RUN后仅在1次扫描中ON", 2),
                                ("RUN后仅1次扫描ON", 1),
                                ("RUN后仅在1个扫描中ON", 1)])

    def test_other_names_separates_colliding_codes(self):
        """同一编号在别的手册里是**另一件事**时，不能报成「改了叫法」。

        `SD1618` 在 iQ-R 三本里是「在线模块更换出错原因」（`内容`：`0：正常动作
        0以外：出错原因`），在 iQ-L 那本是「轴1当前速度」（`内容`：`当前速度`）。
        两段 `详细` 的字符二元组重合率 0.03——这不是同义写法，是**编号撞车**。
        说成「同一个继电器改了叫法」就是编造。
        """
        r_detail = "存储在线模块更换中发生异常时的出错原因。关于出错时的存储值，请参阅出错代码一览。"
        l_detail = "•存储当前速度。(尾数被忽略。) 范围：0～200000pulse 由于内部的更新周期为1ms。"
        by_code = self._dev_by_code({("register", "SD1618"): {
            "在线模块更换出错原因": (("A", "B"), r_detail),
            "轴1当前速度": (("L",), l_detail),
        }})
        hits = [self._dev_row(code="SD1618", name="在线模块更换出错原因",
                              detail=r_detail, manual="A")]
        code, same, diff, unsure = self.mi._other_names(hits, [], by_code)[0]
        self.assertEqual(code, "SD1618")
        self.assertEqual(same, [])
        self.assertEqual(diff, [("轴1当前速度", 1)])

    def test_other_names_marks_unjudgeable_when_detail_is_empty(self):
        """两边 `详细` 都空时判不了，进「判不了」桶——不猜。"""
        by_code = self._dev_by_code({("register", "SM1"): {
            "甲": ("A", ""), "乙": ("B", ""),
        }})
        hits = [self._dev_row(code="SM1", name="甲", detail="", manual="A")]
        code, same, diff, unsure = self.mi._other_names(hits, [], by_code)[0]
        self.assertEqual((same, diff), ([], []))
        self.assertEqual(unsure, [("乙", 1)])

    def test_other_names_skips_names_reachable_via_variant(self):
        """变体提示已经交代过的那批不再列——同一件事说两次是噪声。

        `--device 出错代码` 命中 4 本，另 4 本通过「错误代码」提示可达；那时
        再列「SM0 还叫 最新自诊断错误…」就是把变体提示又说一遍。
        """
        by_code = self._dev_by_code({("register", "SM0"): {
            "最新自诊断出错(包括报警器ON)": "A",
            "最新自诊断错误(包括报警器ON)": "B",
        }})
        hits = [self._dev_row(code="SM0", name="最新自诊断出错(包括报警器ON)",
                              manual="A")]
        alt_rows = [self._dev_row(code="SM0", name="最新自诊断错误(包括报警器ON)",
                                  manual="B")]
        self.assertEqual(self.mi._other_names(hits, alt_rows, by_code), [])
        # 不给 alt_rows 时它就该被列出来——证明上一条不是「永远返回空」。
        self.assertEqual(len(self.mi._other_names(hits, [], by_code)), 1)

    def test_other_names_ignores_codes_not_in_hits(self):
        """只报**命中过**的编号：别的编号的名字跟这次查询无关。"""
        by_code = self._dev_by_code({("register", "SM999"): {"别的名字": "Z"}})
        hits = [self._dev_row(code="SM402", name="RUN后仅1个扫描ON")]
        self.assertEqual(self.mi._other_names(hits, [], by_code), [])

    def test_other_names_skips_codes_with_multiple_names_in_one_book(self):
        """一格挂多行不同功能的编号不参与——那是「一格三用途」不是「改了叫法」。

        FX5 应用篇里 `SM6300、SM6340、SM6380、SM6420` 这一个编号格对应 A/D 转换
        完成 / D/A 允许 / 温度转换完成三行。把另外两行当成「另一种叫法」会告诉
        用户「同一个继电器有三个名字」，而它们是三件事。
        """
        by_code = self._dev_by_code({("register", "SM6300"): {
            "A/D转换完成标志": "X",
            "D/A转换允许/禁止设置": "X",
            "转换完成标志": "X",
        }})
        hits = [self._dev_row(code="SM6300", name="A/D转换完成标志", manual="X")]
        self.assertEqual(self.mi._other_names(hits, [], by_code), [])

    def test_other_names_returns_nothing_when_all_visible(self):
        """四种写法全都命中过（比如按编号查）时没有可报的。"""
        by_code = self._dev_by_code({("register", "SM402"): {
            "甲": "A", "乙": "B",
        }})
        hits = [self._dev_row(code="SM402", name="甲", manual="A"),
                self._dev_row(code="SM402", name="乙", manual="B")]
        self.assertEqual(self.mi._other_names(hits, [], by_code), [])

    def test_device_group_report_flags_code_collision(self):
        """同一编号在两个系列里是两件事时，要明说「不是同义写法」。

        `SD1618` 在 iQ-R 是「在线模块更换出错原因」、在 iQ-L 是「轴1当前速度」。
        只写「有 3 种名称」会让读者以为它们是同一个寄存器的三种叫法。
        """
        r = "存储在线模块更换中发生异常时的出错原因。关于出错时的存储值，请参阅出错代码一览。"
        l = "•存储当前速度。(尾数被忽略。) 范围：0～200000pulse 由于内部的更新周期为1ms。"
        hits = [self._dev_row(code="SD1618", name="在线模块更换出错原因", detail=r),
                self._dev_row(code="SD1618", name="轴1当前速度", detail=l,
                              manual="SH082170CHN-H")]
        lines = self.mi._device_group_report(hits)
        self.assertTrue(any("编号撞车" in ln for ln in lines), lines)
        self.assertTrue(any("轴1当前速度" in ln for ln in lines), lines)

    def test_device_group_report_no_collision_warning_for_renames(self):
        """只是改了叫法的（`SM402` 四种写法）不该报撞号。

        四条 `详细` 只差 `在`/`中`/`个`/`次`，重合率 0.71～0.89——同一个东西。
        """
        d = "•RUN后仅在1个扫描中ON。•本继电器只有在扫描执行类型程序中才能使用。"
        hits = [self._dev_row(code="SM402", name="RUN后仅1个扫描ON", detail=d),
                self._dev_row(code="SM402", name="RUN后仅在1次扫描中ON", detail=d,
                              manual="SH082170CHN-H")]
        lines = self.mi._device_group_report(hits)
        self.assertFalse(any("撞车" in ln for ln in lines), lines)

    def test_strip_mark_removes_only_trailing_markers(self):
        """`SM8046 *1` → `SM8046`；中间的星号不动。

        脚注标记粘在编号/名称格末尾，不剥就会**假否定**：`--device SM8046`
        拿 `SM8046` 去比 `SM8046 *1` 比不上，回一句「本机没有」。
        """
        self.assertEqual(self.mi._strip_mark("SM8046 *1"), "SM8046")
        self.assertEqual(self.mi._strip_mark("最新的固件更新信息(CPU) *2"),
                         "最新的固件更新信息(CPU)")
        self.assertEqual(self.mi._strip_mark("SM51"), "SM51")
        self.assertEqual(self.mi._strip_mark(""), "")
        self.assertEqual(self.mi._strip_mark(None), "")
        # 括号里的 `(CPU)` 不是标记，中间的星号也不是。
        self.assertEqual(self.mi._strip_mark("a*b"), "a*b")

    def test_name_variant_swaps_only_measured_pairs(self):
        """词形变体只收「整本统一 + 同号异名」实测成立的那几对。

        `软元件`/`设备`、`锁存`/`保持`、`复位`/`清除` 在同一本手册里**共存**，
        而且「同号异名且差在这两组词」的编号是 0 个——把它们也当变体只会
        制造假命中。
        """
        self.assertEqual(self.mi._name_variant("出错代码"), "错误代码")
        self.assertEqual(self.mi._name_variant("错误解除"), "出错解除")
        self.assertIsNone(self.mi._name_variant("电池过低"))
        self.assertIsNone(self.mi._name_variant("复位"))
        self.assertIsNone(self.mi._name_variant("软元件"))

    def test_name_variant_covers_four_measured_pairs(self):
        """收进来的四对：`出错`/`错误`、`函数`/`功能`、`冲击`/`扰动`、`IP地址`/`网络设置`。

        每对都有名称层证据（≥2 个编号只差这一处）+ 段落层证据（有手册只用一侧）：
        `SD648`～`SD651` 函数/功能存储器容量、`SM792`/`SM794` PID无冲击/无扰动处理、
        `SM1523`/`SD1526`/`SD1527` IP地址/网络设置存储区域（同一块系统存储器改名，
        两批手册的 `详细` 都写「(与SM1523联动)」）。
        """
        self.assertEqual(self.mi._name_variant("功能存储器"), "函数存储器")
        self.assertEqual(self.mi._name_variant("函数存储器容量"), "功能存储器容量")
        self.assertEqual(self.mi._name_variant("无扰动处理"), "无冲击处理")
        self.assertEqual(self.mi._name_variant("PID无冲击处理"), "PID无扰动处理")
        self.assertEqual(len(self.mi._NAME_VARIANTS), 4)

    def test_name_variants_covers_each_single_substitution(self):
        """一句里有两个变体词时，**另一批手册未必两个都换过**，所以逐词也换一遍。

        `IP地址存储区域清除错误` 的另一种写法是 `网络设置存储区域清除错误`（那批
        手册用「错误」不用「出错」）。只给全量换出来的 `网络设置存储区域清除出错`
        会零命中，提示就永远不触发——所以 `_name_variant` 只算「最全的那一个」，
        查库必须用 `_name_variants` 把逐个换法都试一遍。
        """
        variants = self.mi._name_variants("IP地址存储区域清除错误")
        self.assertIn("网络设置存储区域清除错误", variants)
        self.assertIn("网络设置存储区域清除出错", variants)
        self.assertNotIn("IP地址存储区域清除错误", variants, "原串不该混进来")
        # 只有一个变体词时，逐词与全量是同一个，不能报两遍。
        self.assertEqual(self.mi._name_variants("出错代码"), ["错误代码"])
        self.assertEqual(self.mi._name_variants("电池过低"), [])

    def test_name_variant_swaps_every_pair_in_one_string(self):
        """一句里有多对时**全部换**，不是只换第一对。

        `函数存储器出错` 的「另一种写法」是 `功能存储器错误`——只换一对会得到
        `功能存储器出错` 这种库里不存在的混合写法，查出来零命中反而更迷惑。
        """
        self.assertEqual(self.mi._name_variant("函数存储器出错"),
                         "功能存储器错误")
        self.assertEqual(self.mi._name_variant("无冲击处理出错"),
                         "无扰动处理错误")

    def test_name_variant_rejects_antonym_pairs(self):
        """`A/D`/`D/A` 差一处、也有单侧手册，但**意思正相反**，不能当变体。

        名称层 12 个编号「只差一处」（`SD6020` 数字输出值=A/D 结果、
        `SD6180` 数字输入值=D/A 设定），段落层也有单侧手册——前两关都过。
        第三关（指同一件事）不过：把「输入值」换成「输出值」会给出反的答案。
        """
        self.assertIsNone(self.mi._name_variant("A/D转换"))
        self.assertIsNone(self.mi._name_variant("D/A输出"))

    def test_name_variant_rejects_single_sample_pairs(self):
        """名称层只有 1 个编号的词对不收——一个样本能被「翻译手滑」解释。

        `标度`/`比例缩放`（`SM755`）、`启用`/`有效化`（`SM1512`）、
        `报警`/`警告`（`SM1467`）各只有 1 个。而且「报警器」与「警告」在手册里
        是两个概念，混用更像翻译不一致，不是系统性换词。
        """
        for word in ("标度", "比例缩放", "启用", "有效化", "报警", "警告"):
            self.assertIsNone(self.mi._name_variant(word), "%s 不该当变体" % word)

    def test_name_variant_rejects_coexisting_pairs(self):
        """`CPU模块`/`控制器` 名称层像、段落层不像，不收。

        名称层 21 个编号只差这个词（iQ-R/iQ-L 把 CPU 改称「控制器」），但段落层
        **61 本两种都用**、只有 3+4 本单侧——搜哪个词都能命中，提示只是噪声。
        """
        self.assertIsNone(self.mi._name_variant("CPU模块"))
        self.assertIsNone(self.mi._name_variant("控制器"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_hint_fires_for_minority_term(self):
        """`--search 扰动` 要提示 18 本手册全书只用「冲击」。

        「扰动」全库只有 10 段，「冲击」228 段——问「PID 无扰动处理」只看到
        10 段就以为手册没细讲，实际 18 本手册用的是「冲击」。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--search", "扰动", "--limit", "1"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("在「冲击」下能搜到", out)
        self.assertIn("`--search 冲击`", out)
        self.assertRegex(out, r"本机有 \d+ 本手册全书一次「扰动」都没有")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_hint_absent_for_majority_term(self):
        """多数词不提示——没有手册「只用少数词」，那一侧本来就不漏。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--search", "冲击", "--limit", "1"])
        self.assertNotIn("零命中", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_hint_omits_zero_both_note(self):
        """没有「两种都有」的手册时不打「另有 0 本」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--device", "错误解除"])
        out = buf.getvalue()
        self.assertIn("只在「出错解除」这种写法下能查到", out)
        self.assertNotIn("另有 0 本", out)

    # ---- 变体候选重推（1.96.0）----

    def test_single_substitution_extracts_middle_span(self):
        """只差一处连续替换时取出那一段：`出错代码` / `错误代码` → `("出错","错误")`。"""
        self.assertEqual(self.mi._single_substitution("出错代码", "错误代码"),
                         ("出错", "错误"))
        self.assertEqual(self.mi._single_substitution("PID无冲击处理", "PID无扰动处理"),
                         ("冲击", "扰动"))
        self.assertIsNone(self.mi._single_substitution("同一个词", "同一个词"))
        # 差一大截的是改写，不是换词。
        self.assertIsNone(self.mi._single_substitution("甲", "甲乙丙丁戊己庚辛"))
        # 一边为空（纯插入）也不算换词。
        self.assertIsNone(self.mi._single_substitution("abc", "abcd"))

    def test_paragraph_split_counts_manuals_not_segments(self):
        """数的是「这本手册用没用这个词」，不是「用了多少次」。

        单侧率判的是**分布**：一本用了 500 次、一本用了 1 次，都算「用了」。
        所以查询只要能回答「有没有」（`select 1 … limit 1`），不必数段数——
        数段数要扫完整张 `TBL_FIND`，12 对 × 97 本实测 2.05s → 0.71s。

        这条用例钉住语义：哪怕把实现换回 `count(*)`，结果也必须一样。
        """
        con = sqlite3.connect(":memory:")
        con.execute("create table TBL_FIND (FND_TEXT text)")
        con.executemany("insert into TBL_FIND values (?)",
                        [("出错代码",), ("出错代码",), ("出错代码",),
                         ("错误代码",), ("完全无关的一段",)])
        self.assertEqual(self.mi._paragraph_split([("A", con)], "出错", "错误"),
                         (0, 0, 1), "两个词都出现，不该算成单侧")
        self.assertEqual(self.mi._paragraph_split([("A", con)], "出错", "不存在"),
                         (1, 0, 0), "出现 1 次也是「用了」")
        self.assertEqual(self.mi._paragraph_split([("A", con)], "不存在1", "不存在2"),
                         (0, 0, 0))
        # 一本两个词都有、另一本只有「错误」 → both=1、只用 b=1
        con2 = sqlite3.connect(":memory:")
        con2.execute("create table TBL_FIND (FND_TEXT text)")
        con2.executemany("insert into TBL_FIND values (?)", [("错误代码",)])
        self.assertEqual(
            self.mi._paragraph_split([("A", con), ("B", con2)], "出错", "错误"),
            (0, 1, 1))
        # 两本各只用一种写法 → 各算 1 本单侧
        con3 = sqlite3.connect(":memory:")
        con3.execute("create table TBL_FIND (FND_TEXT text)")
        con3.executemany("insert into TBL_FIND values (?)", [("出错代码",)])
        con4 = sqlite3.connect(":memory:")
        con4.execute("create table TBL_FIND (FND_TEXT text)")
        con4.executemany("insert into TBL_FIND values (?)", [("错误代码",)])
        self.assertEqual(
            self.mi._paragraph_split([("C", con3), ("D", con4)], "出错", "错误"),
            (1, 1, 0))
        for c in (con, con2, con3, con4):
            c.close()

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_variant_candidates_marks_recorded_pairs(self):
        """重推出来的表里，已收录的四对都标「已收录」。"""
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = self.mi._variant_candidates(books)
        for book in books:
            book.close()
        by_pair = {tuple(r["pair"]): r for r in rows}
        for pair in self.mi._NAME_VARIANTS:
            self.assertIn(pair, by_pair, "%s 没出现在候选表里" % (pair,))
            self.assertEqual(by_pair[pair]["verdict"], "已收录", pair)
            self.assertGreaterEqual(by_pair[pair]["pairs"],
                                    self.mi._VARIANT_MIN_PAIRS, pair)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_variant_candidates_rejects_coexisting_pair(self):
        """`CPU模块`/`控制器` 名称层 21 个，但单侧率 10% → 第 2 关判掉。

        段落层 61 本两种都用，搜哪个词都能命中，提示只是噪声。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = self.mi._variant_candidates(books)
        for book in books:
            book.close()
        row = next(r for r in rows if tuple(r["pair"]) == ("CPU模块", "控制器"))
        self.assertLess(row["ratio"], self.mi._VARIANT_MIN_ONE_SIDED)
        self.assertIn("不达标", row["verdict"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_variant_candidates_blocklists_run_verb_pair(self):
        """`RUN`/`运行` 单侧率 57% 但人工否决——状态名 vs 通用动词。"""
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = self.mi._variant_candidates(books)
        for book in books:
            book.close()
        row = next(r for r in rows if tuple(r["pair"]) == ("RUN", "运行"))
        self.assertIn("人工否决", row["verdict"])
        self.assertIn("状态名", row["verdict"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_variant_candidates_defers_multi_spelling_pair(self):
        """`1次扫描` 有四种写法，判过但暂缓——理由要写在表里，且不能是过期理由。

        上一版的理由是「要先把 `_name_variant` 改成返回列表」——那条 1.96.0 就做完了，
        留着就是假话。现在写的是真原因：差的不止一个词，词对表装不下，已由
        「同一编号在别的手册里还叫别的名字」覆盖。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = self.mi._variant_candidates(books)
        for book in books:
            book.close()
        row = next(r for r in rows if r["pair"][0] == "1次扫描")
        self.assertIn("暂缓", row["verdict"])
        self.assertIn("4 种写法", row["verdict"])
        self.assertIn("词对表装不下", row["verdict"])
        self.assertNotIn("要先把", row["verdict"], "过期理由还在")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_variant_candidates_skips_single_manual_pairs(self):
        """同一本手册里的「只差一处」不算候选——那是合并单元格挂多行。

        FX5 应用篇里 `SM6337、SM6377、SM6417、SM6457` 这一格挂着三行：
        `A/D转换报警清除请求` / `D/A转换报警清除请求` / `转换报警清除请求`
        （FX5-4A-ADP 的 ch1·ch2 是 A/D、ch3·ch4 是 D/A，四个通道并成一格）。
        12 个这样的「A/D→D/A」名称对**全部来自同一本手册**，不是跨手册用词差异。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        rows = self.mi._variant_candidates(books)
        for book in books:
            book.close()
        pairs = {tuple(r["pair"]) for r in rows}
        self.assertNotIn(("A/D", "D/A"), pairs)
        self.assertNotIn(("A/D转换", "D/A输出"), pairs)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_variant_candidates_prints_table(self):
        """`--variant-candidates` 打出表头、门槛与「机器判不了」的说明。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--variant-candidates"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("词对", out)
        self.assertIn("单侧率", out)
        self.assertIn("已收录", out)
        self.assertIn("第 3 关", out)
        self.assertIn("机器判不了", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_single_code_is_grouped(self):
        """`--device SM51` 8 行并成 5 段，并注明「另有 1 行逐字段相同」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "SM51"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("命中 8 行 / 5 段", out)
        self.assertIn("另有 1 行逐字段相同", out)
        # 8 段会打 8 次「内容：」；并段后是 5 次。
        self.assertEqual(out.count("  内容："), 5)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_diff_reports_two_names_for_sd11(self):
        """`SD11` 在库里有两个名称：`自诊断出错代码` 与 `自诊断错误代码`。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "SD11"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("各手册差异", out)
        self.assertIn("SD11 有 2 种名称", out)
        self.assertIn("自诊断出错代码", out)
        self.assertIn("自诊断错误代码", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_diff_absent_for_single_book_code(self):
        """`SM6300` 的三行只在一本手册里，不报差异段。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "SM6300"])
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertNotIn("各手册差异", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_name_query_hints_at_word_variant(self):
        """`--device 出错代码` 要提示「另一批用「错误代码」」并给出命令。

        本机 9 本有表的手册在这个词上**整本统一**：用「出错」的 4 本一次
        「错误」都没有，反之亦然。不提示的话，查一个词就以为看到了全部。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "出错代码"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("只在「错误代码」这种写法下能查到", out)
        self.assertIn("`--device 错误代码`", out)
        # 结果不合并：只报「另有」，不把两批塞进同一个列表。
        self.assertIn("两次结果不重复", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_name_query_lists_other_names_for_same_code(self):
        """`--device 仅1个扫描` 要报出 `SM402` 的另外三种叫法。

        这四种写法差的不止一个词——`在…中` 是**插入**、`个`/`次` 是量词，
        词对表（`_NAME_VARIANTS`）装不下这种改写。按编号反查名称能装下：
        不需要知道差在哪，只要知道是同一个编号。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "仅1个扫描"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("同一编号在别的手册里还叫别的名字", out)
        for name in ("RUN后仅在1次扫描中ON", "RUN后仅1次扫描ON",
                     "RUN后仅在1个扫描中ON"):
            self.assertIn(name, out)
        self.assertIn("SM402 →", out)
        self.assertIn("这不是两个继电器", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_other_names_not_repeated_after_variant_hint(self):
        """变体提示已经交代过的那批，不再在「别的叫法」里说一遍。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--device", "出错代码"])
        self.assertNotIn("还叫别的名字", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_json_carries_other_names(self):
        """`--json` 里要有全部（终端只列前 8 个编号）。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.mi.main(["--device", "仅1个扫描", "--json"])
        data = json.loads(buf.getvalue())
        self.assertIn("other_names", data)
        codes = {item["code"]: item for item in data["other_names"]}
        self.assertIn("SM402", codes)
        names = {n["name"]: n["books"] for n in codes["SM402"]["same"]}
        self.assertEqual(names.get("RUN后仅在1次扫描中ON"), 2)
        # 分桶要在 JSON 里也分得开：`same` / `different` / `unknown` 三个键都在。
        for key in ("same", "different", "unknown"):
            self.assertIn(key, codes["SM402"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_code_query_warns_about_series_collision(self):
        """`--device SD1618` 要提醒：iQ-R 与 iQ-L 里这个编号是两件事。

        本机实测：`SH081316CHN-S`（iQ-R）`在线模块更换出错原因`、
        `SH082170CHN-H`（iQ-L）`轴1当前速度`——同一个 `SD1618` 撞号。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "SD1618"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("编号撞车", out)
        self.assertIn("轴1当前速度", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_name_without_variant_has_no_hint(self):
        """没有变体词的名称查询不该冒出一段提示。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device", "电池过低"])
        self.assertEqual(code, self.mi.EXIT_OK)
        self.assertNotIn("这种写法下能查到", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_footnote_marker_in_code_cell_does_not_hide_row(self):
        """编号格粘着 `*1`（`SM8046 *1`）时照样查得到。

        三行这样（`SM8046 *1`、`SM8047 *1`、`SD8040～SD8047 *1`）。不剥标记
        就会回一句「本机 97 本手册里没有」——**假否定**，而且用户没有任何线索。
        """
        for want in ("SM8046", "SM8047"):
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = self.mi.main(["--device", want])
            self.assertEqual(code, self.mi.EXIT_OK, "%s 查不到" % want)
            self.assertIn(want, buf.getvalue())
            self.assertIn("STL用", buf.getvalue())
        # 标记不丢：脚注正文还在。
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SM8046"])
        self.assertIn("脚注 *1", buf.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_list_includes_rows_with_marker_in_code(self):
        """`--device-list SM804` 要把 `SM8046`/`SM8047` 一起列出来。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--device-list", "SM804", "--limit", "40"])
        self.assertEqual(code, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("SM8046", out)
        self.assertIn("SM8047", out)
        self.assertNotIn("*1", out)


    # ---- 中断指针编号表（1.87.0）----

    def test_norm_interrupt_parses_one_letter_prefix(self):
        """中断指针是一字母 + 十进制（`I2`），不能复用两字母的 `_norm_device`。"""
        self.assertEqual(self.mi._norm_interrupt("i2"), 2)
        self.assertEqual(self.mi._norm_interrupt("I 02"), 2)
        self.assertEqual(self.mi._norm_interrupt("I177"), 177)
        self.assertIsNone(self.mi._norm_interrupt("SM2"))
        self.assertIsNone(self.mi._norm_interrupt("I"))

    def test_interrupt_cell_hits_expands_range(self):
        """`I100` 落在 `I50～I177` 里——按数值比，不按字符串比。"""
        self.assertTrue(self.mi._interrupt_cell_hits("I50～I177", 100))
        self.assertFalse(self.mi._interrupt_cell_hits("I50～I177", 200))
        self.assertTrue(self.mi._interrupt_cell_hits("I0", 0))
        self.assertFalse(self.mi._interrupt_cell_hits("I0", 2))
        self.assertTrue(self.mi._interrupt_cell_hits("I44、I45", 45))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_interrupt_lists_fx5_table(self):
        """FX5 应用篇的中断指针表 33 行，四段编号都在里面。

        33 = 29 行逐号 + 4 行「按编号段说明」（`I0～I15` / `I16～I23` /
        `I28～I31` / `I50～I177` 各一句）。两张表在同一页 `text/06008.html`。
        """
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mi.main(["--interrupt", "--manual", "JY997D58701"])
        out = buf.getvalue()
        self.assertEqual(code, self.mi.EXIT_OK)
        for item in ("I0", "I15", "I16", "I23", "I28", "I31", "I50～I177",
                     "输入中断", "高速比较一致中断", "内部定时器", "来自模块的中断"):
            self.assertIn(item, out)
        self.assertIn("33 行", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_interrupt_same_number_differs_by_manual(self):
        """`I2` 在 FX5 是输入中断，在 iQ-R 是「来自于模块的中断 / 第3点」。

        这条守的是「别拿 iQ-R 的表套 FX5」：两本的 `I0`～`I15` 含义不同，
        iQ-R 还多了 `I44`/`I45`/`I48`/`I49`、上界到 `I1023`。
        """
        def query(manual):
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                code = self.mi.main(["--interrupt", "I2", "--manual", manual])
            self.assertEqual(code, self.mi.EXIT_OK, manual)
            return buf.getvalue()

        fx5 = query("JY997D58701")
        iqr = query("SH081316CHN")
        self.assertIn("输入中断", fx5)
        self.assertIn("来自于模块的中断", iqr)
        self.assertIn("第3点", iqr)
        self.assertNotIn("输入中断", iqr)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_manual_accepts_version_suffix(self):
        """`--manual` 要认 `--list` 打印出来的 `手册号-版本`。

        `--list` 打印的是 `JY997D58701-AA`，而 `--manual` 原来只认
        `JY997D58701`——用户从清单里复制过来必然「没有手册号」。
        """
        outs = []
        for form in ("JY997D58701", "JY997D58701-AA"):
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = self.mi.main(["--interrupt", "I2", "--manual", form])
            self.assertEqual(code, self.mi.EXIT_OK, form)
            outs.append(buf.getvalue())
        self.assertEqual(len(set(outs)), 1, "两种写法给的结果不一样")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_ranges_match_manual(self):
        """`review_program.INTERRUPT_RANGES` 这张写死的表要和手册对得上。

        代码里写死编号表是为了不依赖手册库（`review_program.py` 要能离线跑），
        代价是手册改版时会静默过期。所以这里**有手册就自动对账**：四段区间各取
        下界去查手册，中断原因的关键词必须一致。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        keywords = ["输入中断", "高速比较一致", "内部定时器", "来自模块"]
        ranges = self.review.INTERRUPT_RANGES
        self.assertEqual(len(ranges), len(keywords))
        for (low, high, cause), keyword in zip(ranges, keywords):
            rows = book.interrupts(low)
            self.assertTrue(rows, "手册里查不到 I%d" % low)
            self.assertIn(keyword, rows[0]["cause"],
                          "I%d 手册写的是 %s" % (low, rows[0]["cause"]))
            self.assertIn(keyword, cause)
            self.assertIsNotNone(high)
        book.close()


    # ---- 中断禁止位（1.88.0）----

    def test_interrupt_disable_bits_are_asymmetric(self):
        """禁止位只有三行，粒度不对称——`I6`～`I15` 与 `I31` 没有单独的位。

        `SM8050`～`SM8055` → `I0`～`I5`（6 位对 6 个指针）、
        `SM8059` → `I16`～`I23`（1 位管 8 个指针）、
        `SM8056`～`SM8058` → `I28`～`I30`（3 位）。
        按「每组都有位」推，`I31` 会推到一个不存在的位。
        """
        self.assertEqual(self.mi._interrupt_disable("I0"), "SM8050～SM8055")
        self.assertEqual(self.mi._interrupt_disable("I5"), "SM8050～SM8055")
        self.assertIsNone(self.mi._interrupt_disable("I6"))
        self.assertIsNone(self.mi._interrupt_disable("I15"))
        self.assertEqual(self.mi._interrupt_disable("I16"), "SM8059")
        self.assertEqual(self.mi._interrupt_disable("I23"), "SM8059")
        self.assertEqual(self.mi._interrupt_disable("I28"), "SM8056～SM8058")
        self.assertEqual(self.mi._interrupt_disable("I30"), "SM8056～SM8058")
        self.assertIsNone(self.mi._interrupt_disable("I31"))
        self.assertIsNone(self.mi._interrupt_disable("I50"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_disable_table_matches_manual(self):
        """写死的禁止位表要和手册的 `SM` 一览对得上。

        代码里写死是为了不依赖手册库；代价是手册改版会静默过期，所以这里
        **有手册就自动对账**：每条映射去 `--device-list` 里找一个名称含
        「禁止中断」、编号以它开头的行。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        rows = [r for r in book.devices() if "禁止中断" in r["name"]]
        book.close()
        self.assertEqual(len(rows), 3, "禁止中断位只该有三行")
        for low, high, relay in self.mi._INTERRUPT_DISABLE:
            with self.subTest(relay=relay):
                match = [r for r in rows if r["code"].startswith(relay)]
                self.assertEqual(len(match), 1, "手册里找不到 %s" % relay)
                self.assertIn("I%d" % low, match[0]["name"].replace("～", "～I"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_interrupt_shows_disable_bit(self):
        """`--interrupt I16` 给 `SM8059`；`I6` 明说这一组没有单独的位。"""
        def query(code):
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                rc = self.mi.main(["--interrupt", code, "--manual", "JY997D58701"])
            self.assertEqual(rc, self.mi.EXIT_OK, code)
            return buf.getvalue()

        self.assertIn("SM8059", query("I16"))
        self.assertIn("SM8050～SM8055", query("I2"))
        self.assertIn("没有单独的禁止位", query("I6"))
        self.assertIn("没有单独的禁止位", query("I31"))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_disable_bit_is_not_applied_to_other_families(self):
        """禁止位表是 **FX5** 的，不能贴到 iQ-R 的行上。

        以前 `_interrupt_disable()` 只按指针号查、不看这一行出自哪本手册，
        `--interrupt` 全表把 `SM8050` 印到了 iQ-R 的 96 行上——**那是编的**。
        iQ-R 的 `SH081316CHN-S` 里既没有 `SM8050` 也没有 SM 一览表。
        """
        self.assertIsNone(self.mi._interrupt_disable("I2", ["MELSEC iQ-R"]))
        self.assertIsNone(self.mi._interrupt_disable("I16", ["MELSEC-Q"]))
        # 不给 series 时保持老行为（兼容内部调用）
        self.assertEqual(self.mi._interrupt_disable("I16"), "SM8059")
        # FX5 家族照常给
        self.assertEqual(self.mi._interrupt_disable("I2", ["MELSEC iQ-F"]),
                         "SM8050～SM8055")

        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--interrupt", "I2", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        out = buf.getvalue()
        # 注意：提示语里本来就引用了 `SM8050`（「那是 FX5 的编号」），
        # 所以要断言的是**禁止中断位那一行**没有把 SM8050 当值给出来。
        self.assertNotIn("禁止中断位：SM8050", out,
                         "iQ-R 的行不该把 FX5 的禁止位当值给出")
        self.assertIn("本手册未给", out)
        self.assertIn("MELSEC iQ-R", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_platform_series_is_not_product_series(self):
        """`<manual @series>` 是 e-Manual 平台的系列，**不能拿来判型号**。

        `JY997D58701-AA` 是 iQ-F FX5 手册，`manual/@series` 却写着
        `MELSEC iQ-R_Series_SC`。产品系列在 `<item @series>` 上。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58701")
        book.close()
        self.assertIn("iQ-R", book.meta["platform_series"])
        self.assertIn("MELSEC iQ-F", book.meta["series"])
        self.assertTrue(self.mi._is_fx5_family(book.meta["series"]))
        # 拿平台系列去判会判错——这条钉住「别拿错字段」
        self.assertFalse(self.mi._is_fx5_family([book.meta["platform_series"]]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_models_come_from_item_not_manual(self):
        """型号在 `<item types>` 上，不在 `<manual types>` 上。

        以前 `_parse_mxml` 读 `<manual types=…>`，而 `<manual>` 根本没有
        `types` 属性——97 本手册的 `models` 全是空串，`--list --json` 里那个
        字段从来没填过值。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        filled = [b for b in books if b.meta.get("models")]
        self.assertEqual(len(filled), len(books), "每本都该有型号（97/97）")
        fx5 = next(b for b in books if b.meta["manual"] == "JY997D58701")
        self.assertEqual(fx5.meta["models"], ["FX5S", "FX5UJ", "FX5U", "FX5UC"])
        iqr = next(b for b in books if b.meta["manual"] == "SH081316CHN")
        self.assertIn("R04CPU", iqr.meta["models"])
        self.assertIn("R120CPU", iqr.meta["models"])
        for b in books:
            b.close()

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_filters_by_series_and_model(self):
        """`--series` 子串匹配产品系列；`--model` **精确**匹配型号。"""
        def run(argv):
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                rc = self.mi.main(argv)
            self.assertEqual(rc, self.mi.EXIT_OK, argv)
            return buf.getvalue()

        fx5 = run(["--list", "--series", "iQ-F"])
        self.assertIn("过滤后", fx5)
        self.assertNotIn("MELSEC iQ-R运动模块", fx5)

        # `FX5U` 不能把 `FX5UJ`/`FX5UC` 一起带进来——它们是三个型号
        only_u = run(["--list", "--model", "FX5U"])
        uj = run(["--list", "--model", "FX5UJ"])
        self.assertNotEqual(only_u.splitlines()[-1], uj.splitlines()[-1])

        # 型号 + 系列是「与」关系
        both = run(["--interrupt", "--series", "iQ-F", "--model", "FX5U"])
        self.assertIn("JY997D58701", both)
        self.assertIn("33 行", both)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_unknown_series_lists_known_ones(self):
        """查不到的系列要报「已知系列」，而不是只说没查到。"""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = self.mi.main(["--list", "--series", "iQ-X"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("MELSEC iQ-F", err.getvalue())
        self.assertIn("MELSEC iQ-R", err.getvalue())

    # ---- 两条路径互相指路（1.99.0） ----

    def test_page_url_variants_accepts_bare_page_id(self):
        """`--search` 印 `15002`、`--device` 印 `text/15002.html`，两种都得收。

        `TBL_CONTENT.CNT_URL` 与 `TBL_FIND.FND_HTML` 存的键格式不同，用户把屏幕
        上看到的那串粘给 `--page`，原来有一半会得到「没有手册包含这一页」。
        """
        self.assertEqual(self.mi._page_url_variants("15002"),
                         ["15002", "text/15002.html"])
        self.assertEqual(self.mi._page_url_variants("text/15002.html"),
                         ["text/15002.html"])
        self.assertEqual(self.mi._page_url_variants("  "), [])
        # 反斜杠是 Windows 剪贴板的常态，别让它变成「查不到」
        self.assertEqual(self.mi._page_url_variants("text\\15002.html"),
                         ["text/15002.html"])

    def test_page_key_normalizes_both_forms(self):
        """`_page_key` 是「两种写法归一」的唯一入口，别在两处各写一遍。"""
        self.assertEqual(self.mi._page_key("15002"), "text/15002.html")
        self.assertEqual(self.mi._page_key("text/15002.html"), "text/15002.html")
        self.assertEqual(self.mi._page_key(""), "")

    def test_name_row_codes_only_accepts_sm_sd(self):
        """只认 `SM`/`SD`：`--device` 的软元件表里只有这两族。

        放开到任意两字母的话，`Y0 脉冲输出` 这种指令表里的操作数行也会被当成
        名称行指过去——实测 `脉冲输出` 的 39 段候选里只有 2 段真在表里。
        """
        self.assertEqual(self.mi._name_row_codes("SM412 1秒时钟"), ["SM412"])
        self.assertEqual(
            self.mi._name_row_codes("SM8340、SM8350、SM8360 轴1～3脉冲输出中监视"),
            ["SM8340", "SM8350", "SM8360"])
        self.assertEqual(self.mi._name_row_codes("Y0 脉冲输出"), [])
        self.assertEqual(self.mi._name_row_codes("M8029 脉冲输出完成"), [])
        # 正文里出现编号不算——必须是**开头**
        self.assertEqual(self.mi._name_row_codes("请参照 SM412 的说明"), [])

    def test_name_row_codes_reads_english_comma(self):
        """英文手册用半角逗号：`SM400, SM8000 Always ON` 是两个编号。"""
        self.assertEqual(self.mi._name_row_codes("SM400, SM8000 Always ON"),
                         ["SM400", "SM8000"])

    def test_name_row_note_counts_rows_and_codes_separately(self):
        """「N 段」与「M 个编号」不是一个数。

        一格能挂多个编号（`SM8340、SM8350、SM8360 …` 是一段三个编号），
        `1秒时钟` 是 48 段 6 个编号。把编号数当段数印出去，就是「48 段」被
        说成「6 段」。
        """
        hits = [
            {"manual": "A", "url": "15002", "head": "h",
             "text": "SM412 1秒时钟"},
            {"manual": "A", "url": "2B011", "head": "h",
             "text": "SM8340、SM8350、SM8360 轴1～3脉冲输出中监视"},
            {"manual": "A", "url": "9Z999", "head": "h", "text": "正文提到 SM999"},
        ]
        codes, rows, note = self.mi._name_row_note(
            hits, {"A": {"text/15002.html", "text/2B011.html"}})
        self.assertEqual(rows, 2)
        self.assertEqual(codes, ["SM412", "SM8340", "SM8350", "SM8360"])
        self.assertIn("2 段", note)
        self.assertIn("4 个编号", note)
        self.assertIn("--device SM412", note)

    def test_name_row_note_is_silent_without_device_pages(self):
        """筛不出一览页就一个字都不说——猜「这可能是一条名称行」没有价值。"""
        hits = [{"manual": "A", "url": "15002", "head": "h",
                 "text": "SM412 1秒时钟"}]
        self.assertEqual(self.mi._name_row_note(hits, {}), ([], 0, ""))

    def test_name_row_note_ignores_pages_that_are_not_device_tables(self):
        """同一个编号在指令表页上也出现，但那不是名称行——按页排除。"""
        hits = [{"manual": "A", "url": "1D01D", "head": "h",
                 "text": "SM412 1秒时钟"}]
        codes, rows, note = self.mi._name_row_note(
            hits, {"A": {"text/2B003.html"}})
        self.assertEqual((codes, rows, note), ([], 0, ""))

    def test_device_prose_note_example_uses_the_query_for_name_lookup(self):
        """按名称查就还用那个词举例——用户手里就是它。

        `--device 1秒时钟` 的第一行是 `0.01秒时钟`，拿它举例会让人去搜一个
        自己没问过的词。
        """
        hits = [{"code": "SM409", "name": "0.01秒时钟",
                 "page": "text/2B003.html"}]
        note = self.mi._device_prose_note(hits, "1秒时钟", False)
        self.assertIn("--search 1秒时钟", note)
        self.assertIn("--page <页号>", note)
        self.assertIn("text/2B003.html", note)

    def test_device_prose_note_example_falls_back_to_row_name_for_code(self):
        """按编号查时用户手里没有名称，才退到第一行的名称。"""
        hits = [{"code": "SM412", "name": "1秒时钟", "page": "text/2B003.html"}]
        note = self.mi._device_prose_note(hits, "SM412", True)
        self.assertIn("--search 1秒时钟", note)

    def test_device_prose_note_is_silent_without_pages(self):
        self.assertEqual(self.mi._device_prose_note([], "SM412", True), "")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_accepts_bare_page_id(self):
        """`--page 15002` 与 `--page text/15002.html` 必须给同一页。

        这条以前是红的：`--search` 印的正是裸页号，用户照着粘过来会失败。
        """
        bare = io.StringIO()
        with redirect_stdout(bare), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--page", "15002"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        full = io.StringIO()
        with redirect_stdout(full), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--page", "text/15002.html"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertEqual(bare.getvalue(), full.getvalue())
        self.assertIn("text/15002.html", bare.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_tables_accepts_bare_page_id(self):
        """`--tables` 与 `--page` 是同一个坑，一起修。"""
        bare = io.StringIO()
        with redirect_stdout(bare), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--tables", "15002"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("text/15002.html", bare.getvalue())
        self.assertIn("张表", bare.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_rejects_unknown_page_with_hint(self):
        """真查不到时要把「两种写法都收」说出来，否则用户会以为页号错了。"""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = self.mi.main(["--page", "99999"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("15002", err.getvalue())

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_pages_covers_every_parsed_device_page(self):
        """「只按 SQL 标志列筛页」不能漏掉任何一张软元件表。

        漏了就会把一段真正的名称行判成「不是」，用户搜「电池过低」什么提示
        都没有。反过来多筛几页只让判断偏宽，安全。
        """
        books = self.mi.catalogs(MANUAL_ROOT)
        parsed = {}
        for book in books:
            for row in book.devices():
                parsed.setdefault(book.key, set()).add(self.mi._page_key(row["page"]))
        pages = self.mi._device_pages(books)
        for book in books:
            book.close()
        self.assertTrue(parsed, "一本软元件表都没解析到，用例失去意义")
        for key, urls in parsed.items():
            self.assertTrue(urls <= pages.get(key, set()),
                            "%s 漏了 %d 页" % (key, len(urls - pages.get(key, set()))))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_reports_name_row_codes(self):
        """`--search 1秒时钟` 要给 `--device` 的入口，不能只给段落。

        `--search` 给「哪一页提到过 `SM412`」，`--device` 给「FX5UJ 支不支持、
        能不能写」——这两件事不重叠，不指路就等于让用户自己猜。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--search", "1秒时钟", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        payload = json.loads(buf.getvalue())
        self.assertIn("SM412", payload["name_row_codes"])
        self.assertGreater(payload["name_row_count"], 0)
        # 段数不该等于编号数——那是把「48 段」说成「6 段」的老毛病
        self.assertGreaterEqual(payload["name_row_count"],
                                len(payload["name_row_codes"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_prints_name_row_hint(self):
        """文本模式要真打出那句提示，不能只在 JSON 里有。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--search", "0.01秒时钟"])
        out = buf.getvalue()
        self.assertIn("名称行", out)
        self.assertIn("--device SM409", out)
        self.assertIn("支持型号", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_points_back_to_page_and_search(self):
        """`--device` 印的 `text/2B003.html` 能直接喂给 `--page`，得说出来。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--device", "SM412"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        out = buf.getvalue()
        self.assertIn("--page <页号>", out)
        self.assertIn("--search 1秒时钟", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_device_prose_page_is_actually_readable(self):
        """提示里那句「直接可以传」必须真成立——否则就是一句空话。

        取 `--device SM412` 打出来的页号，原样传给 `--page`，必须能读到正文。
        """
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--device", "SM412"])
        urls = re.findall(r"text/[0-9A-Z]+\.html", buf.getvalue())
        self.assertTrue(urls, "输出里一个页号都没有")
        page = io.StringIO()
        with redirect_stdout(page), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--page", urls[0]])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn(urls[0], page.getvalue())


class ManualBookAddressTests(_ManualLibraryMixin, unittest.TestCase):
    """手册号能不能「收得下」——`--search` 印书号，`--page` 得认。

    `--search` 每行开头是 `IB0300432CHN-H`，而 `--page` 原来只能给页号，
    **没有书号入口**。本机 7140 个不同页里 5095 个（71.4%）在两本以上手册里
    重复、平均 8.9 本、`text/05001.html` 在 42 本里都有——于是用户照着屏幕
    查全文，拿到的是另一本手册的正文，而旧版一个字都不提。

    这与 v1.99.0 修的「`--search` 印 `15002`、`--page` 只认 `text/15002.html`」
    是同一个毛病往上挪了一层：那次是页号写法收不下，这次是书号根本没有入口。
    """

    # ---- 纯解析 ----

    def test_manual_id_treats_dash_underscore_and_case_alike(self):
        """同一本手册三种写法：`-`（展示名）、`_`（磁盘文件名）、不分大小写。

        `mxml` 里是 `JY997D58701-AA`，磁盘上是 `JY997D58701_AA-C.msql`。
        用户从文件夹里抄一个带下划线的过来，`--manual` 原来答「没有手册号」，
        而文件就在那儿。
        """
        for a, b in (("IB0300432CHN-H", "IB0300432CHN_H"),
                     ("jy997d58901-aa", "JY997D58901_AA"),
                     ("  JY997D58701  ", "jy997d58701"),
                     ("BCNP59990361-N", "bcnp59990361_n")):
            self.assertEqual(self.mi._manual_id(a), self.mi._manual_id(b),
                             "%s vs %s" % (a, b))

    def test_manual_id_keeps_other_punctuation(self):
        """只把 `_` 当 `-`，别的字符不能一起糊掉——否则会匹配到不相干的书。"""
        self.assertNotEqual(self.mi._manual_id("JY997D58701-AA"),
                            self.mi._manual_id("JY997D58701AB"))
        self.assertEqual(self.mi._manual_id(None), "")

    # ---- 真库 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_manual_accepts_disk_spelling(self):
        """`--manual IB0300432CHN_H`（下划线）与全小写都要认。"""
        for spelling in ("IB0300432CHN_H", "ib0300432chn-h", "IB0300432CHN-H"):
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                rc = self.mi.main(["--page", "05001", "--manual", spelling])
            self.assertEqual(rc, self.mi.EXIT_OK, "写法 %s 没认出来" % spelling)
            self.assertTrue(buf.getvalue().startswith("IB0300432CHN-H "),
                            "写法 %s 取到了别的书：%s"
                            % (spelling, buf.getvalue()[:60]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_manual_error_names_both_spellings(self):
        """查不到时要说明「两种写法都收」，不能只报一句「没有手册号」。"""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = self.mi.main(["--page", "05001", "--manual", "NOSUCH-BOOK"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        msg = err.getvalue()
        self.assertIn("`-`/`_`", msg)
        self.assertIn("--list", msg)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_says_which_manual_when_page_is_shared(self):
        """不给 `--manual` 时要明说「上面是哪一本的、还有哪些本也有」。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            rc = self.mi.main(["--page", "05001"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        note = err.getvalue()
        self.assertIn("本手册里都有", note)
        self.assertIn("--manual", note)
        # 提示里那个书号必须就是屏幕上印的那本，不能张冠李戴。
        self.assertIn(buf.getvalue().split("  ")[0], note)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_is_silent_about_sharing_when_manual_given(self):
        """指定了 `--manual` 就没有歧义，不该再念叨「还有 41 本」。"""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = self.mi.main(["--page", "05001", "--manual", "IB0300432CHN-H"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertEqual(err.getvalue(), "")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_json_carries_also_in(self):
        """JSON 也要能拿到「还有哪些本」——只印在 stderr 里，脚本就用不上。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--page", "05001", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        payload = json.loads(buf.getvalue())
        self.assertIn("also_in", payload)
        self.assertNotIn(payload["manual"], payload["also_in"])
        self.assertGreater(len(payload["also_in"]), 1)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_page_also_in_is_true(self):
        """`also_in` 里列的书必须真有这一页——列错了就是把人支到空页上。

        这是「说出来的每个书号都得经得起复核」：拿 `has_page` 逐本回查，
        不信列表自己的说法。
        """
        books = {b.key: b for b in self._catalogs()}
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--page", "05001", "--json"])
        payload = json.loads(buf.getvalue())
        self.assertTrue(books[payload["manual"]].has_page(payload["url"]))
        for key in payload["also_in"]:
            self.assertIn(key, books)
            self.assertTrue(books[key].has_page(payload["url"]),
                            "%s 被列进来了却没有 %s" % (key, payload["url"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_has_page_agrees_with_page(self):
        """便宜的存在性快查不能便宜到答错——和真读逐本比。"""
        books = self._catalogs()[:6]
        for url in ("text/05001.html", "text/99999.html"):
            for book in books:
                self.assertEqual(book.has_page(url),
                                 book.page(url) is not None,
                                 "%s %s" % (book.key, url))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_tables_also_warns_when_shared(self):
        """`--tables` 走同一套取页逻辑，不能只有 `--page` 提醒。"""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = self.mi.main(["--tables", "05001"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("本手册里都有", err.getvalue())


class SearchDedupTests(_ManualLibraryMixin, unittest.TestCase):
    """同一页里逐字相同的段只留一次——重复行会吃掉 `--limit` 配额。

    `--search 指令符号` 修之前 20 段全部来自同一本手册的 3 个页面：一页里有
    好几张子表、每张表的表头行一模一样（`指令符号<>处理内容<>参阅目标`）。
    用户看到 20 行同样的字，别的书的命中一条都挤不进来。
    """

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_dedup_does_not_drop_distinct_segments(self):
        """去重只能删「逐字相同」的段，不能少给一条不同的。

        参照实现直接查 `TBL_FIND` 自己做一遍去重，与被测代码比条数——
        **不能拿被测代码自己当参照**，否则两边一起错。
        """
        book = [b for b in self._catalogs()
                if b.key == "IB0300432CHN-H"][0]
        kw = "指令符号"
        rows = book._db("F").execute(
            "select FND_HTML, FND_HEAD, FND_TEXT from TBL_FIND "
            "where FND_TEXT like ?", ("%" + kw + "%",)).fetchall()
        distinct = {(u, h, (t or "").replace("<>", " ").strip())
                    for u, h, t in rows}
        hits, counts, _kept = book.search_multi([kw], 1000)
        self.assertEqual(counts[kw], len(rows), "段数不该被去重改动")
        self.assertEqual(len(hits[kw]), len(distinct),
                         "去重后条数和参照实现不一致")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_dedup_frees_the_limit_budget(self):
        """去重后要覆盖到更多页面——否则配额还是被同一页吃光。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--search", "指令符号", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        payload = json.loads(buf.getvalue())
        triples = [(h["manual"], h["url"], h["head"], h["text"])
                   for h in payload["hits"]]
        self.assertEqual(len(triples), len(set(triples)),
                         "输出里还有逐字重复的段")
        self.assertGreater(len({h["url"] for h in payload["hits"]}), 3,
                           "还是只覆盖 3 个页面，去重没生效")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_search_pointer_includes_manual(self):
        """指路那一句必须带书号，否则用户照着查全文会拿到别的书。"""
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            self.mi.main(["--search", "指令符号"])
        out = buf.getvalue()
        self.assertIn("--manual", out)
        self.assertIn("书号要一起带上", out)


class TruncatedCountTests(_ManualLibraryMixin, unittest.TestCase):
    """`--limit` 截断后的数字不能当总数说。

    四个命令的措辞都是「共 / 有 / 命中」，读起来就是总数，可它是 `--limit`
    的默认值：`--device-list SM` 印「共 5 行」（真实 **1748**）、`--symbol "="`
    印「有 20 行」（真实 **79**）、`--instr "+"` 印「有 20 行」（真实 **209**）、
    `--device 定位` 印「命中 20 行」（真实 **99**）。

    这是 1.100.0 在 `--search` 修过的同一个毛病（**先截断再统计**），当时只修了
    `--search`，没查别的命令。截断后的列表看起来完全正常，只能靠「这两个数
    该不该相等」去发现。
    """

    def _cli_json(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(argv + ["--json"])
        self.assertEqual(rc, self.mi.EXIT_OK, argv)
        return json.loads(buf.getvalue())

    def _cli_text(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(argv)
        self.assertEqual(rc, self.mi.EXIT_OK, argv)
        return buf.getvalue()

    # ---- 纯函数 ----

    def test_truncated_note_is_silent_when_nothing_was_cut(self):
        """没截断就不该多嘴——`--limit 1000` 时加一句「只显示前 79 条」是噪声。"""
        self.assertEqual(self.mi._truncated_note(79, 79), "")
        self.assertEqual(self.mi._truncated_note(3, 20), "")

    def test_truncated_note_names_both_numbers(self):
        """两个数都要给：显示了几条、一共几条，还要给出看全部的办法。"""
        note = self.mi._truncated_note(1748, 5)
        self.assertIn("5", note)
        self.assertIn("1748", note)
        self.assertIn("--limit 1748", note)

    # ---- 真库：`count` 必须是总数 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_count_is_total_not_truncated(self):
        """`count` 要等于「不设上限时拿到几行」——拿另一个 limit 当参照。

        不能拿被测代码自己的默认 limit 当参照：那正是错的来源。这里用
        `--limit 100000` 跑一遍，它不可能截断，`len(rows)` 就是真总数。
        """
        for argv in (["--device", "定位"],
                     ["--device-list", "SM"],
                     ["--symbol", "="]):
            small = self._cli_json(argv)
            big = self._cli_json(argv + ["--limit", "100000"])
            self.assertEqual(small["count"], len(big["rows"]),
                             "%s 的 count 不等于真总数" % argv)
            self.assertEqual(small["count"], big["count"], argv)
            # 默认 limit 下必须真的截断了，否则这条用例什么也没测到。
            self.assertLess(len(small["rows"]), small["count"],
                            "%s 默认 limit 没截断，用例失去意义" % argv)
            self.assertEqual(small["shown"], len(small["rows"]), argv)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_symbol_count_matches_reference_overview(self):
        """`--symbol "="` 的 count 要等于直接数一览表的结果。

        参照实现直接遍历 `overview()`，不经过 `--limit`——**不能拿被测代码
        自己当参照**。
        """
        books = self._catalogs()
        want = "="
        truth = sum(
            1 for b in books for r in b.overview()
            if self.mi._symbol_matches(r["symbol"], want))
        payload = self._cli_json(["--symbol", want])
        self.assertEqual(payload["count"], truth)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_list_count_matches_reference_devices(self):
        """`--device-list SM` 的 count 要等于 `devices(prefix="SM")` 的行数。"""
        books = self._catalogs()
        truth = sum(len(b.devices(prefix="SM")) for b in books)
        payload = self._cli_json(["--device-list", "SM", "--limit", "5"])
        self.assertEqual(payload["count"], truth)

    # ---- 真库：文本模式的抬头 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_text_header_uses_total_and_adds_note(self):
        """抬头那个数必须是总数，并且紧跟一句「只显示了前几条」。

        期望值从 `devices(prefix="SM")` 现算，**不写死数字**——表结构一放开
        （v1.113.0 加了只印编号+名称的第三种），写死的 1748 就必然过期，
        而过期的断言只会被改成新数字，守不住任何东西。
        """
        truth = sum(len(b.devices(prefix="SM")) for b in self._catalogs())
        out = self._cli_text(["--device-list", "SM", "--limit", "5"])
        head = out.splitlines()[0]
        self.assertNotIn("共 5 行", head)
        self.assertIn("共 %d 行" % truth, head)
        self.assertIn("只显示前 5 条", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_symbol_fallback_count_is_not_truncated(self):
        """`--instr "+"` 走一览表回退时，抬头也不能用截断后的数。"""
        small = self._cli_text(["--instr", "+"])
        big = self._cli_text(["--instr", "+", "--limit", "100000"])
        self.assertIn("一览表里有", small)
        # 抬头那行的数字两遍必须一样。
        self.assertEqual(small.splitlines()[0], big.splitlines()[0])
        self.assertIn("只显示前 20 条", small)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_block_count_is_total_not_truncated(self):
        """`--instr AND` 有 21 个块，默认上限 20——`count` 得说 21。

        同一个命令的**符号回退分支**（上面那条）早就是「count=总数 +
        shown=显示数」，按助记符命中的这个分支却是 `count=len(found)`，而
        `found` 已经被 `[:limit]` 截过。`AND` / `OR` 各 21 个块，正好越过
        默认 20，于是报「共 20 个」——少一个，且一个字不提。
        """
        small = self._cli_json(["--instr", "AND"])
        big = self._cli_json(["--instr", "AND", "--limit", "100000"])
        self.assertEqual(small["count"], big["count"])
        self.assertEqual(small["count"], len(big["blocks"]))
        self.assertGreater(small["count"], len(small["blocks"]),
                           "默认 limit 没截断，用例失去意义")
        self.assertEqual(small["shown"], len(small["blocks"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_block_truncation_note_names_both_numbers(self):
        out = self._cli_text(["--instr", "AND"])
        self.assertIn("只显示前 20 条", out)
        self.assertIn("共 21 条", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_without_truncation_adds_no_note(self):
        """`--instr OUT` 只有 7 个块，没截断就不该多嘴。"""
        out = self._cli_text(["--instr", "OUT"])
        self.assertNotIn("只显示前", out)

    # ---- `--instr` 的预筛：先按助记符筛、再解析表格 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_prefilter_returns_the_same_blocks(self):
        """预筛只该省时间，不该改结果——与「不筛」的结果逐块比。

        `instruction_tables()` 会把每个 `<h5>` 段的操作数表和软元件矩阵都展开，
        97 本手册共 2325 段；`--instr OUT` 只命中 4 段。预筛挪到 `_two_tables()`
        之前，命中集合必须一模一样。
        """
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        full = [b for b in book.instruction_tables() if "OUT" in b["names"]]
        book.close()
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        filtered = book.instruction_tables(["OUT"])
        book.close()
        self.assertTrue(filtered, "预筛把命中全筛掉了")
        self.assertEqual(full, filtered)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_prefilter_skips_table_parsing(self):
        """省的是**表格解析**：预筛后 `_two_tables()` 的调用数要掉一个量级。

        只比时间会飘（机器快慢不同），比「贵函数被调了几次」才是硬指标。
        """
        calls = {"n": 0}
        real = self.mi._two_tables

        def counting(raw):
            calls["n"] += 1
            return real(raw)

        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        with patch.object(self.mi, "_two_tables", counting):
            book.instruction_tables(["OUT"])
        filtered = calls["n"]
        book.close()
        calls["n"] = 0
        book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                    if b.meta["manual"] == "JY997D58901")
        with patch.object(self.mi, "_two_tables", counting):
            book.instruction_tables()
        full = calls["n"]
        book.close()
        self.assertLess(filtered * 5, full,
                        "预筛没省下解析：%d vs %d" % (filtered, full))

    # ---- `--search` 的指路要指到走得通的那条路 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_name_hint_points_to_name_query_when_codes_are_many(self):
        """310 个编号逐个查没法用——而 `--device 定位` 一条就看全。

        以前只印 3 个任意编号 + 「共 310 个」，等于指了一条走不通的路。
        """
        out = self._cli_text(["--search", "定位"])
        self.assertIn("--device 定位", out)
        self.assertIn("一次看全", out)
        self.assertNotIn("--device SM8348", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_search_name_hint_lists_codes_when_few(self):
        """编号少的时候逐个列最精确，同时也给按名称一次查全的备选。

        用 `0.01秒时钟` 而不是 `1秒时钟`：后者是 `0.01秒时钟` / `0.1秒时钟`
        的子串，`--search` 一并命中，编号数是 6 不是 2——按「少」分支来钉
        就得挑一个真少的词。
        """
        out = self._cli_text(["--search", "0.01秒时钟"])
        self.assertIn("--device SM409", out)
        self.assertIn("--device 0.01秒时钟", out)


class RangeHitTests(_ManualLibraryMixin, unittest.TestCase):
    """区间命中要说清「你查的号落在这一段里」。

    `--device SD1223` 命中的行，`code` 印出来是 `SD1220～SD1226`——**查询词
    一次都没出现在输出里**。`--interrupt I100` 更彻底：整行只印 `I50～I177`，
    连查的是哪个号都看不出来；后面那句「优先度：2～3」还会被读成这一个号的
    优先级，其实是整段的取值范围。

    这不是边角：本机 1150 行设备表里 **471 行**是区间写法（当次实测）。
    """

    def _cli_json(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(argv + ["--json"])
        self.assertEqual(rc, self.mi.EXIT_OK, argv)
        return json.loads(buf.getvalue())

    def _cli_text(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(argv)
        self.assertEqual(rc, self.mi.EXIT_OK, argv)
        return buf.getvalue()

    # ---- 纯函数：哪算区间命中、哪算逐字命中 ----

    def test_span_of_marks_interior_number(self):
        """段内的中间值只能靠数值推出来，必须报区间。"""
        want = self.mi._norm_device("SD1223")
        self.assertEqual(self.mi._span_of("SD1220～SD1226", want), "SD1220～SD1226")

    def test_span_of_leaves_endpoint_as_exact(self):
        """端点逐字写着，不需要推断——报成区间等于替用户多想一步。"""
        for code in ("SD1220", "SD1226"):
            self.assertEqual(
                self.mi._span_of("SD1220～SD1226", self.mi._norm_device(code)), "",
                code)

    def test_span_of_respects_device_prefix(self):
        """`SM1223` 不在 `SD1220～SD1226` 里——前缀不相等就不是同一个软元件。"""
        self.assertEqual(
            self.mi._span_of("SD1220～SD1226", self.mi._norm_device("SM1223")), "")
        self.assertEqual(
            self.mi._span_of("SD1220～SD1226", self.mi._norm_device("SD12230")), "")

    def test_span_of_accepts_halfwidth_tilde_and_multi_cell(self):
        """半角 `~` 与「一串 + 一个区间」混写都要认（库里两种都有）。"""
        self.assertEqual(self.mi._span_of("SD10~SD25", self.mi._norm_device("SD17")),
                         "SD10~SD25")
        cell = "SM4984、SM4988、SD100～SD199"
        self.assertEqual(self.mi._span_of(cell, self.mi._norm_device("SD150")),
                         "SD100～SD199")
        # 同一格里逐字列出的成员仍是 exact。
        self.assertEqual(self.mi._span_of(cell, self.mi._norm_device("SM4988")), "")

    def test_span_of_handles_interrupt_numbers(self):
        """中断指针是 `I` + 十进制，没有两字母前缀，归一化形状不同。"""
        self.assertEqual(self.mi._span_of("I50～I177", 100, self.mi._norm_interrupt),
                         "I50～I177")
        self.assertEqual(self.mi._span_of("I50～I177", 50, self.mi._norm_interrupt), "")
        self.assertEqual(self.mi._span_of("I50～I177", 178, self.mi._norm_interrupt), "")

    # ---- 端到端：文本要说出来、JSON 要有字段 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_range_hit_says_so_in_text(self):
        """文本里必须出现「查询词」+「区间」两个东西，用户才能对上号。"""
        out = self._cli_text(["--device", "SD1223"])
        self.assertIn("SD1223", out)
        self.assertIn("区间命中", out)
        self.assertIn("SD1220～SD1226", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_range_hit_marks_json(self):
        payload = self._cli_json(["--device", "SD1223"])
        self.assertTrue(payload["rows"])
        for row in payload["rows"]:
            self.assertEqual(row.get("match"), "range", row["code"])
            self.assertEqual(row.get("span"), row["code"], row["code"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_exact_hit_never_claims_range(self):
        """逐字命中加一句「落在区间内」就是造假——守卫这一侧。"""
        payload = self._cli_json(["--device", "SD6020"])
        for row in payload["rows"]:
            self.assertEqual(row.get("match"), "exact", row["code"])
            self.assertNotIn("span", row)
        self.assertNotIn("区间命中", self._cli_text(["--device", "SD6020"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_range_hit_names_the_query(self):
        """`--interrupt I100` 的每一段都要点明「I100 在这一段里」。"""
        out = self._cli_text(["--interrupt", "I100"])
        self.assertIn("I100 落在", out)
        self.assertIn("I50～I177", out)
        self.assertIn("I50～I1023", out)
        payload = self._cli_json(["--interrupt", "I100"])
        self.assertEqual({row.get("match") for row in payload["rows"]}, {"range"})

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_exact_row_has_no_range_note(self):
        """逐号那一行算 `exact`、不挂「落在某段内」；只有「按编号段说明」
        的行才挂，并且要带 `span`。

        1.113.0 起 `--interrupt I2` 会同时命中两类表：`I2` 本身（exact）与
        `I0～I15` 那一段的说明（range）。所以不能再断言「一个 range 都没有」，
        要分开验。
        """
        payload = self._cli_json(["--interrupt", "I2"])
        rows = payload["rows"]
        exact = [r for r in rows if r.get("match") == "exact"]
        ranged = [r for r in rows if r.get("match") == "range"]
        self.assertTrue(exact, rows)
        self.assertTrue(all(r["code"] == "I2" for r in exact))
        self.assertTrue(ranged, rows)
        for row in ranged:
            self.assertEqual(row["span"], "I0～I15")
        out = self._cli_text(["--interrupt", "I2"])
        self.assertIn("I2 落在 I0～I15 内", out)
        # 逐号那一行不能挂区间提示。
        self.assertIn("  I2\n", out)

    # ---- 1.114.0：中断表有四种列结构，不是一种 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_table_without_order_column_keeps_its_priority(self):
        """`中断指针编号 ¦ 中断原因 ¦ 中断原因 ¦ 默认优先度`——只有优先度、没有顺序。

        1.113.0 硬性要求 `优先度` 与 `优先顺序` 两列同时在，这两张表
        （29 行 + 23 行）整张被丢，`--interrupt I0 --manual SH082635CHN-E`
        会答「没有这一行」。缺的那一列要印 `—`，不能印成「本表未列」
        ——那是「两列都没有」的说法。
        """
        out = self._cli_text(["--interrupt", "I0", "--manual", "SH082635CHN-E"])
        self.assertIn("优先度：20", out)
        self.assertIn("优先顺序：—", out)
        payload = self._cli_json(["--interrupt", "I0", "--manual", "SH082635CHN-E"])
        hit = [r for r in payload["rows"]
               if r["priority"] == "20" and not r["order"]]
        self.assertEqual(len(hit), 1, payload["rows"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_code_in_second_column_is_reachable(self):
        """`输入信号 ¦ 中断指针 ¦ 中断优先度 ¦ 中断优先顺序`——编号在第二列。

        1.113.0 固定取 `row[0]`，这一整张 16 行的表被当成「第一列不是中断指针」
        丢掉；`--interrupt I15` 在 iQ-L 上就只剩「按编号段说明」那一句。
        """
        out = self._cli_text(["--interrupt", "I15", "--manual", "SH082170CHN-H"])
        self.assertIn("输入信号 XF", out)
        self.assertIn("优先度：5", out)
        self.assertIn("优先顺序：21", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_reason_to_number_table_is_not_dropped(self):
        """`中断原因 ¦ 中断指针编号 ¦ 内容` 是「原因→编号段」的反查表。

        `中断指针编号` 含「中断指针」三个字，所以表本身能进；但 1.113.0 把编号列
        当成第一列（`中断原因`），逐行都匹配不上 `^I\\d+$`，于是
        `SH082635CHN-E` / `SH082642CHN-D` 两本**整本 0 行**。
        """
        for key in ("SH082635CHN-E", "SH082642CHN-D"):
            with self.subTest(manual=key):
                book = next(b for b in self.mi.catalogs(MANUAL_ROOT)
                            if b.key == key)
                rows = book.interrupts()
                book.close()
                self.assertTrue(rows, key)
                seg = [r for r in rows if r["page"] == "text/16004.html"]
                # 这张表在 1.113.0 上整张是 0 行；具体几行不写死——手册改版
                # 会加行，写死只会让用例变成「跟手册对数字」而不是「判据对不对」。
                self.assertGreaterEqual(len(seg), 4, seg)
                for row in seg:
                    self.assertTrue(row["content"], row)
                    self.assertTrue(row["code"].startswith("I"), row)
                    self.assertFalse(row["priority"], row)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_two_tables_on_one_page_are_both_printed(self):
        """同一页的两张表都要印。

        `06008.html` 上既有一张逐号表（`I0` 优先度 1～3、顺序 1），也有一张
        「按编号段说明」表（`I0～I15`）。1.113.0 的单码分支取 `group["rows"][0]`，
        第二种说法整段消失——1.112.0 在 `--error` 上踩过同一个 `rows[0]` 的坑。
        """
        out = self._cli_text(["--interrupt", "I0", "--manual", "JY997D58701"])
        self.assertIn("输入中断(输入端子", out)
        self.assertIn("I0～I15", out)
        self.assertIn("说明：是在CPU模块的输入中断", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_interrupt_single_code_prints_every_row_with_its_series(self):
        """查一个号时，组里每一行都要有自己的抬头（书号 + 页 + 系列）。

        抬头省掉系列是最贵的一种省略：`I2` 在 iQ-R 与 FX5 上不是一回事。
        """
        payload = self._cli_json(["--interrupt", "I0"])
        want = sum(len(g["rows"]) for g in payload["groups"])
        self.assertGreater(want, 10)
        out = self._cli_text(["--interrupt", "I0"])
        heads = [line for line in out.splitlines() if "｜" in line]
        self.assertEqual(len(heads), want, out)
        for line in heads:
            self.assertTrue(line.split("｜")[1].strip(), line)

    # ---- 全库：不是拿一个样本当判据 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_range_row_in_library_is_recognized(self):
        """把全库每个区间行都拿段内值试一遍——一个样本证明不了判据。

        只挑「两端前缀相同且上界大于下界」的区间：前缀不同的写法（`SD10～SM25`
        这种错排）本来就不该认，认了反而是错答案。
        """
        checked = 0
        for book in self._catalogs():
            for row in book.devices():
                for part in re.split(r"[、,，/／]", row["code"]):
                    bounds = re.split(r"[～~]", part)
                    if len(bounds) != 2:
                        continue
                    low = self.mi._norm_device(bounds[0])
                    high = self.mi._norm_device(bounds[1])
                    if not low or not high or low[0] != high[0]:
                        continue
                    # 只有**严格段内**的值才算区间命中：`SD792～SD793` 没有中间值，
                    # 两个端点都是逐字写着的（`low + 1 == high` 就是端点）。
                    if high[1] - low[1] < 2:
                        continue
                    want = (low[0], low[1] + 1)
                    self.assertEqual(self.mi._span_of(part, want), part.strip(),
                                     row["code"])
                    checked += 1
        # 本机实测 471 个区间 token，去掉「两端只差 1」的还剩 454；
        # 掉到 100 以下说明 `devices()` 已经读不到区间行，这条用例就空转了。
        self.assertGreater(checked, 100, "区间行数异常，用例可能已失效")


class DeviceMissHintTests(_ManualLibraryMixin, unittest.TestCase):
    """`--device` 查不到时指的路要真走得通。

    `SM800` 是「一族的前缀」（`SM8000`～`SM8015`），被当成整号查必然落空。
    原来只指了 `--search "SM800"`——那给的是「哪一页提到过 `SM8002`」，
    不是这一族。而 `--device-list SM800` 有 9 行，一条就够。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_prefix_like_miss_points_to_device_list(self):
        rc, _out, err = self._run(["--device", "SM800"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertIn("--device-list SM800", err)
        # 指的那条路必须真能走：它自己也得有结果，否则就是另一个死胡同。
        rc2, out2, _err2 = self._run(["--device-list", "SM800"])
        self.assertEqual(rc2, self.mi.EXIT_OK)
        self.assertIn("SM8000", out2)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_name_query_miss_does_not_suggest_device_list(self):
        """名称查不到时提「一族」是废话——那不是编号。"""
        rc, _out, err = self._run(["--device", "绝无此名ZZZ"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertNotIn("--device-list", err)


class LatchRangeTests(_ManualLibraryMixin, unittest.TestCase):
    """`--latch`：出厂默认锁存范围。

    这张表只在 iQ-F 手册里（`JY997D58701-AA` 15.2「可锁存的软元件/标签」，
    一页三张表按机型分列），iQ-R/iQ-L/MX 的同名表**没有「锁存范围」列**。
    两种表结构混在一起，最容易犯的错就三个：把「缺列」当成「不锁存」、把三张
    表的机型串了（`FX5U` 是 `FX5UJ` 的前缀）、把 `[图]` 当成「不锁存」。
    三个各有用例守着。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    # ---- 纯解析 ----

    def test_split_latch_code_takes_the_longest_prefix(self):
        """`ST15` 必须切成 `ST`+`15`，不能切成 `S`+`T15`。"""
        cases = {"M500": ("M", 500), "M": ("M", None), "ST15": ("ST", 15),
                 "LC20": ("LC", 20), "ER100": ("ER", 100), "ZR0": ("ZR", 0),
                 "S500": ("S", 500), "T0": ("T", 0), "D200": ("D", 200),
                 "m500": ("M", 500), " M 500 ": ("M", 500)}
        for text, want in cases.items():
            self.assertEqual(self.mi._split_latch_code(text), want, text)
        for bad in ("", "?", "500", "MM500"):
            self.assertEqual(self.mi._split_latch_code(bad), (None, None), bad)

    def test_latch_bounds_rejects_a_mismatched_prefix(self):
        """`C` 的格子拿到 `LC20～LC63` 不能当成 C 的范围——两个编号空间无关。"""
        self.assertEqual(self.mi._latch_bounds("C16～C199", "C"), (16, 199))
        self.assertEqual(self.mi._latch_bounds("M384~M1999", "M"), (384, 1999))
        self.assertIsNone(self.mi._latch_bounds("LC20～LC63", "C"))
        self.assertIsNone(self.mi._latch_bounds("[图]", "T"))
        self.assertIsNone(self.mi._latch_bounds("", "M"))

    def test_latch_rows_pair_two_families_in_one_cell(self):
        """一格管两族时按 `/` 切开**按位置配**，配不上就不硬配。"""
        grid = [["软元件", "指定方法", "锁存范围", "可设置的锁存类型"],
                ["计数器(C)/长计数器(LC)", "设置锁存范围。",
                 "C16～C199/LC20～LC63", "锁存(1)或锁存(2)"],
                ["定时器(T)/累计定时器(ST)", "设置锁存范围。",
                 "[图]/ST0～ST15", "锁存(1)或锁存(2)"],
                ["没有括号的行", "设置锁存范围。", "X0～X1", "锁存(1)或锁存(2)"]]
        rows = self.mi._latch_rows(grid)
        self.assertEqual([r["devices"] for r in rows], [["C", "LC"], ["T", "ST"]])
        self.assertEqual(rows[0]["ranges"], ["C16～C199", "LC20～LC63"])
        self.assertEqual(rows[1]["ranges"], ["[图]", "ST0～ST15"])

    def test_table_without_range_column_is_not_a_zero(self):
        """iQ-R 的表没有范围列——`ranges` 全是 `None`，**不是 0、不是「不锁存」**。"""
        grid = [["软元件", "指定方法", "可设置的锁存类型"],
                ["内部继电器(M)", "设置锁存范围。", "锁存(1)或锁存(2)"]]
        rows = self.mi._latch_rows(grid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ranges"], [None])

    def test_two_families_inside_one_paren_are_both_kept(self):
        """`文件寄存器(R、ZR)` 一格两族，写在**同一个括号里**。

        旧正则 `[（(]([A-Z]{1,3})[)）]` 只认「括号里是一串纯字母」，
        `R、ZR` 里有顿号，整个匹配不上 → 整行被丢 → iQ-R/iQ-L/MX 七本手册
        的 `文件寄存器(R、ZR)` 行**静默消失**，`--latch ZR` 答「没有这一族」。
        """
        grid = [["软元件", "指定方法", "可设置的锁存类型"],
                ["文件寄存器(R、ZR)", "设置点数。", "仅锁存(2)"],
                ["定时器(T)/累计定时器(ST)", "设置锁存范围。", "锁存(1)或锁存(2)"],
                ["设置点数。(将设置的点数部分全部锁存。)", "x", "仅锁存(2)"]]
        rows = self.mi._latch_rows(grid)
        self.assertEqual([r["devices"] for r in rows], [["R", "ZR"], ["T", "ST"]])
        # 括号里是中文句子的那一行没有族，照旧不收——放宽不能把噪声也放进来。
        self.assertEqual(len(rows), 2)

    def test_table_footnote_is_scoped_not_page_level(self):
        """同一页两个 `*1`：只取**这张表之后、下一张表之前**的那一个。

        `SH081316CHN-S` 的 `1C000` 上，第一个 `*1` 属于锁存表（「全部程序中
        使用通用的文件寄存器…」），第二个属于后面「锁存间隔设置」一节。
        页级字典按标记做键，后者覆盖前者——表上的 `*1` 就配错了一句话。
        """
        page = ('<table class="Table1"><tr><td>A</td></tr></table>'
                '<ol class="Asterisk"><li class="AsteriskList"><p>'
                '<span class="AsteriskItem">*1</span>属于这张表。</p></li></ol>'
                '<table class="Table1"><tr><td>B</td></tr></table>'
                '<ol class="Asterisk"><li class="AsteriskList"><p>'
                '<span class="AsteriskItem">*1</span>属于第二张表。</p></li></ol>')
        end = page.index("</table>") + len("</table>")
        self.assertEqual(self.mi._table_footnotes(page, end), {"*1": "属于这张表。"})
        # 页级口径仍然只留最后一个——这就是不能拿它当表级脚注的原因。
        self.assertEqual(self.mi._footnotes(page)["*1"], "属于第二张表。")

    # ---- 真库 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_real_fx5_latch_ranges_match_the_manual(self):
        """三张表的 `M` 范围逐字对上手册：`384～1999` / `384～7679` / `500～7679`。"""
        books = self._catalogs()
        one = [b for b in books if b.meta["manual"] == "JY997D58701"][0]
        tables = [t for t in one.latch_tables() if t["has_range"]]
        got = {self.mi._latch_model(t["section"]): t for t in tables}
        self.assertEqual(sorted(got), ["FX5S", "FX5U/FX5UC", "FX5UJ"])

        def m_range(table):
            for row in table["rows"]:
                if "M" in row["devices"]:
                    return row["ranges"][row["devices"].index("M")]

        self.assertEqual(m_range(got["FX5S"]), "M384～M1999")
        self.assertEqual(m_range(got["FX5UJ"]), "M384～M7679")
        self.assertEqual(m_range(got["FX5U/FX5UC"]), "M500～M7679")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_judges_per_model_not_once(self):
        """`C16` 在 FX5S/FX5UJ 锁存、在 FX5U 不锁存（`C100` 起）。

        只判一次就会给出「一半对的答案」——三张表的范围本来就不同。
        """
        rc, out, _err = self._run(["--latch", "C16"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertRegex(out, r"FX5S\s+C16～C199\s+锁存")
        self.assertRegex(out, r"FX5U/FX5UC\s+C100～C199\s+不锁存")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_cli_model_filter_does_not_swallow_fx5uj(self):
        """`--model FX5U` 不许把 `FX5UJ` 带出来：`FX5U` 是 `FX5UJ` 的前缀。"""
        rc, out, _err = self._run(["--latch", "M500", "--model", "FX5U"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("FX5U/FX5UC", out)
        self.assertNotIn("FX5UJ", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_image_cell_is_unknown_not_unlatched(self):
        """`T` 那一格是图（`i16.gif` 的 `alt` 是空的）。说「不锁存」就是拿缺省当否定。

        断言要看**结论那一列**，不能拿整段文本找「不锁存」——提示语里本来就有
        「别当成「不锁存」」，整段搜会把正确的输出判成错的。
        """
        rc, out, _err = self._run(["--latch", "T5"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("取不到", out)
        self.assertNotRegex(out, r"\[图\]\s+不锁存")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_unknown_family_does_not_borrow_the_iqr_note(self):
        """`X0` 不在表里 → 退 1 说「这一族」；不能因为 iQ-R 那 7 本有表就退 0。

        这一条守的是**判序**：先看「有没有带范围列的表」，再看「有没有只有
        设置方法的表」。反过来的话，默认扫描（含 iQ-R）会把 `X0` 报成
        「这几本手册没有出厂默认范围表」，答非所问。
        """
        rc, out, err = self._run(["--latch", "X0"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertIn("这一族", err)
        self.assertNotIn("没有出厂默认范围表", out + err)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_iqr_says_there_is_no_default(self):
        """iQ-R 没有出厂默认范围，但**必须说出「可锁存」**。

        1.115.0 之前这里只印「这几本手册没有出厂默认范围表」+ 书名，把表里的
        行整批丢了——用户读完不知道 `M` 到底能不能锁存。表名叫「可锁存的
        软元件」，在里面就是可锁存。
        """
        rc, out, _err = self._run(["--latch", "M500", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("没给出厂默认范围", out)
        self.assertIn("可锁存", out)
        self.assertIn("内部继电器(M)", out)
        self.assertIn("锁存(1)或锁存(2)", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_iqr_lists_r_and_zr_as_latchable(self):
        """`ZR` 只在 `文件寄存器(R、ZR)` 那一格里出现，而那一格以前整行被丢。

        症状不是报错，是**答非所问**：`--latch ZR` 会说「这几本手册没有出厂
        默认范围表」，读者以为手册没提 `ZR`；实际它写着 `仅锁存(2)`。
        """
        rc, out, _err = self._run(["--latch", "ZR", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("文件寄存器(R、ZR)", out)
        self.assertIn("仅锁存(2)", out)
        # 四本 iQ-R 的行逐字相同，只印一次 + 并列出处（iQ-L/MX 那三本另算）。
        self.assertIn("出自 4 本手册", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_latch_footnote_reaches_the_screen(self):
        """`文件寄存器(R) *1` 的脚注是**推翻性**的：「仅在使用选项电池时可锁存」。

        没有这句，`--latch R` 会把 `[图]` 读成「这格没数值」，而真相是
        「没电池就不锁存」。同时不能配上同一页另一个 `*1`（锁存间隔设置）。
        """
        rc, out, _err = self._run(["--latch", "R", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("仅在使用选项电池时可锁存", out)
        self.assertNotIn("锁存间隔设置的有效范围", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_unknown_family_answers_the_same_in_every_series(self):
        """同一个事实两种答案：`X0` 在 iQ-F 说「这一族」退 1，在 iQ-R 却说
        「没有出厂默认范围表」退 0。

        1.115.0 之前 `no_family` 只在「扫到了带范围列的表」时才成立，iQ-R
        只有设置方法表，于是落到 `no_default`——**同一个 `X0`，换个系列换个
        答案和退出码**。
        """
        for series in ("iQ-F", "iQ-R", "iQ-L"):
            with self.subTest(series=series):
                rc, out, err = self._run(["--latch", "X0", "--series", series])
                self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
                self.assertIn("这一族", err)
                self.assertNotIn("没有出厂默认范围表", out + err)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_and_text_agree_on_status(self):
        rc, out, _err = self._run(["--latch", "M100", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        data = json.loads(out)
        self.assertEqual(data["count"], 3)
        self.assertEqual({row["status"] for row in data["rows"]}, {"out"})
        self.assertEqual(data["prefix"], "M")
        self.assertEqual(data["number"], 100)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_and_text_agree_on_exit_code(self):
        """同一个事实两条路同码：`X0` 文本退 1，`--json` 也必须退 1。

        原来 `--json` 在「没有行」之前就 return，`rows` 空但 `no_default_range`
        非空（iQ-R 那 7 本也有表），于是退 0——脚本拿它做存在性判断，会把
        「问错了族」读成「查到了」。
        """
        rc_text, _o, _e = self._run(["--latch", "X0"])
        rc_json, out, _e2 = self._run(["--latch", "X0", "--json"])
        self.assertEqual(rc_text, self.mi.EXIT_THRESHOLD)
        self.assertEqual(rc_json, rc_text)
        self.assertEqual(json.loads(out)["outcome"], "no_family")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_device_miss_hint_leads_to_a_real_answer(self):
        """`--device M500` 落空时指的路要真走得通，且旧话不能留着。

        旧话是「本机 97 本手册里没有 M500」——同一份索引里 `--search "M500"`
        就能搜到「M500～M7679 锁存(1)或锁存(2)」，那句话是假的。
        """
        rc, _out, err = self._run(["--device", "M500"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertIn("--latch M500", err)
        self.assertNotIn("本手册里没有", err)
        rc2, out2, _err2 = self._run(["--latch", "M500"])
        self.assertEqual(rc2, self.mi.EXIT_OK)
        self.assertIn("M500～M7679", out2)


class LatchWholeTableTests(_ManualLibraryMixin, unittest.TestCase):
    """`--latch` 不给值：机型 × 软元件族整表并排。

    单族查询结构上看不出「这一行只在某些机型里有」——FX5U/FX5UC 的锁存表多
    `W`/`R` 两行，FX5S/FX5UJ 的表里根本没有；`S` 的范围也不一样（`S0` vs
    `S500`）。跑十二次单族查询能拼出数，但拼不出「谁缺了哪一行」，而现场问的
    正是「我这台机型哪些区掉电保持」。

    三个坑各有用例：把「没有这一行」说成「不锁存」、把 `[图]` 和「没有这一行」
    混成一个记号、整表与单族两条路径对同一个点给出不同的数。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _json(self, argv):
        rc, out, _err = self._run(list(argv) + ["--json"])
        return rc, json.loads(out)

    # ---- 纯函数 ----

    def test_display_width_counts_fullwidth_as_two(self):
        """`～` 占两列却只算一个码位；按 `len()` 对齐会让整表一列一列歪过去。"""
        self.assertEqual(self.mi._display_width("M384～M1999"), 11)
        self.assertEqual(self.mi._display_width("M384"), 4)
        self.assertEqual(self.mi._display_width(""), 0)
        self.assertEqual(self.mi._pad_display("M384", 6), "M384  ")
        # 已经够宽就不补，**也不能截断**：截了就是把手册原文改了。
        self.assertEqual(self.mi._pad_display("M384", 2), "M384")
        self.assertEqual(self.mi._pad_display("～", 2), "～")

    def test_kind_column_says_so_when_models_disagree(self):
        """三个机型在同一族上类型一致时印一次；不一致时如实说「各机型不同」。

        实测 FX5 三个机型每一族都一致，但**不拿实测当契约**：手册换版后某一族
        改了类型，合成一列就会替手册撒谎。
        """
        same = [{"cells": {"M": {"kind": "锁存(1)或锁存(2)"}}},
                {"cells": {"M": {"kind": "锁存(1)或锁存(2)"}}}]
        self.assertEqual(self.mi._latch_kind_column(same, "M"),
                         ("锁存(1)或锁存(2)", True))
        diff = [{"cells": {"M": {"kind": "仅锁存(1)"}}},
                {"cells": {"M": {"kind": "锁存(1)或锁存(2)"}}}]
        text, ok = self.mi._latch_kind_column(diff, "M")
        self.assertFalse(ok)
        self.assertIn("各机型不同", text)

    def test_matrix_does_not_merge_the_same_model_from_two_manuals(self):
        """同一机型在两本手册里各有一张表时**不合并**：合成一列就说不清谁覆盖谁。

        两本书给的数不一样时，人得能看见这是两个来源，而不是一个「被覆盖过的数」。
        """
        def book(key):
            class Fake:
                pass
            fake = Fake()
            fake.key = key
            fake.title = "手册" + key
            return fake

        table = {"page": "text/1.html", "rows": [
            {"devices": ["M"], "ranges": ["M0～M99"], "kind": "锁存(1)"}]}
        scanned = [{"book": book("A-1"), "table": table, "model": "FX5U"},
                   {"book": book("B-1"), "table": table, "model": "FX5U"}]
        columns, families = self.mi._latch_matrix(scanned)
        self.assertEqual(len(columns), 2)
        self.assertEqual([c["manual"] for c in columns], ["A-1", "B-1"])
        self.assertEqual(families, ["M"])

    # ---- 真库 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_lists_each_family_once_in_manual_order(self):
        """族按**手册行序**排，不按字母。

        手册是 M / L / B / F / S / T,ST / C,LC / D / W / R / ER；字母序会把
        `ER` 顶到最前面，用户拿着终端输出回翻手册时行对不上，核起来更慢。
        """
        rc, data = self._json(["--latch", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertEqual(data["outcome"], "table")
        self.assertEqual(data["families"],
                         ["M", "L", "B", "F", "S", "T", "ST", "C", "LC", "D",
                          "ER", "W", "R"])
        self.assertEqual(len(data["families"]), len(set(data["families"])))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_keeps_the_three_models_apart(self):
        """`FX5U` 不许把 `FX5UJ` 并掉——两个机型的 `M` 起点差 116 个点。"""
        rc, data = self._json(["--latch", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertEqual([c["model"] for c in data["columns"]],
                         ["FX5S", "FX5UJ", "FX5U/FX5UC"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_absent_row_and_image_cell_stay_apart(self):
        """「没有这一行」与「格是图」是两件事，JSON 里必须还分得开。

        FX5S 的锁存表根本没有 `W` 这一行（键不存在）；`B` 那一格是图（键在、
        `range` 是 `[图]`）。两者都取不到数值，但前者是「手册没给这个机型的
        这一族范围」，后者是「给了但印成图」。合成一个记号就又会犯「拿缺省
        当否定证据」的老毛病。
        """
        rc, data = self._json(["--latch", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        cells = {c["model"]: c["cells"] for c in data["columns"]}
        self.assertNotIn("W", cells["FX5S"])
        self.assertNotIn("W", cells["FX5UJ"])
        self.assertEqual(cells["FX5S"]["B"]["range"], "[图]")
        self.assertEqual(cells["FX5U/FX5UC"]["W"]["range"], "[图]")
        self.assertEqual(cells["FX5U/FX5UC"]["W"]["status"], "unknown")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_text_legend_never_calls_the_absent_row_unlatched(self):
        """文本里出现 `—` 就必须同时给出「不等于不锁存」的图例。

        `08003` 软元件表写着 FX5S/FX5U/FX5UC 都有 `W0～W7FFF`——所以
        「FX5S 的锁存表没有 W 这一行」绝不能读成「FX5S 没有 W」，更不能读成
        「FX5S 的 W 不锁存」。
        """
        rc, out, _err = self._run(["--latch", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn(self.mi._LATCH_ABSENT, out)
        self.assertIn("不等于「不锁存」", out)
        self.assertIn("[图]", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_agrees_with_single_family_query(self):
        """同一个数，两条取数路径必须一样。

        整表是新写的一条路径，最容易和单族查询分家——分开之后两边各自「看着
        都对」，只有对着同一个点比一次才看得出来。`M` 的起点三机型全不同
        （384 / 384 / 500），`S` 的起点也不同，拿这两族比最灵敏。
        """
        _rc, data = self._json(["--latch", "--manual", "JY997D58701"])
        whole = {c["model"]: c["cells"] for c in data["columns"]}
        for family in ("M", "D", "C", "S", "ST", "L"):
            rc, one = self._json(["--latch", family, "--manual", "JY997D58701"])
            self.assertEqual(rc, self.mi.EXIT_OK, family)
            self.assertTrue(one["rows"], family)
            for row in one["rows"]:
                self.assertEqual(whole[row["model"]][family]["range"],
                                 row["range"], (family, row["model"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_model_filter_drops_fx5uj(self):
        rc, data = self._json(["--latch", "--model", "FX5U"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertEqual([c["model"] for c in data["columns"]], ["FX5U/FX5UC"])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_exit_code_does_not_depend_on_format(self):
        """iQ-R 那几本没有范围列——「手册没给默认值」是答案，两种格式都退 0。

        1.115.0 把 `outcome` 从 `no_default` 改名成 `method`：那几张表不是
        「什么都没有」，而是「有表、只有设置方法」。名字要跟事实一致。
        """
        rc_text, out, _e = self._run(["--latch", "--series", "iQ-R"])
        rc_json, outj, _e2 = self._run(["--latch", "--series", "iQ-R", "--json"])
        self.assertEqual(rc_text, self.mi.EXIT_OK)
        self.assertEqual(rc_json, rc_text)
        self.assertIn("没有出厂默认范围表", out)
        self.assertEqual(json.loads(outj)["outcome"], "method")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_whole_table_with_no_latch_table_at_all_exits_one(self):
        """一本锁存表都没有 → 退 1。跟「手册没给默认值」（退 0）不是一回事。"""
        rc, _out, err = self._run(["--latch", "--series", "MELSERVO"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertIn("没有「可锁存的软元件」表", err)


class SeriesFilterTests(_ManualLibraryMixin, unittest.TestCase):
    """`--series` 按**词**匹配，不按子串。

    `Q` 是 `iQ-R` 的子串，子串匹配让 `--series Q` 把 30 本 iQ-R 全带出来——
    用户问的是 Q 系列，拿到的是别的系列，**而且不报错**。这和
    `_book_matches_model` 里「`FX5U` 是 `FX5UJ` 的前缀」是同一个坑，那边
    早就按精确匹配办了，这边一直没办。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _book(self, series):
        class Fake:
            pass
        fake = Fake()
        fake.meta = {"series": series}
        return fake

    def test_short_series_does_not_match_a_longer_one(self):
        """`Q` 不是 `iQ-R` 的词，只是它的子串——按词比就不该命中。

        单字母族号（`F`/`L`/`R`）本身**就是** `iQ-F`/`iQ-L`/`iQ-R` 的一个词，
        所以 `--series F` 命中 iQ-F 是对的，不能一并当成缺陷改掉。
        """
        self.assertFalse(self.mi._book_matches_series(
            self._book(["MELSEC iQ-R"]), ["Q"]))
        self.assertFalse(self.mi._book_matches_series(
            self._book(["MELSEC iQ-F"]), ["Q"]))
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC-Q"]), ["Q"]))
        # 族号是词，命中是对的
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC iQ-F"]), ["F"]))
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC iQ-R"]), ["iq"]))

    def test_series_name_with_a_dash_still_matches(self):
        """`iQ-F` 里的 `-` 是词分隔符，不是词的一部分。"""
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC iQ-F"]), ["iQ-F"]))
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC iQ-F"]), ["iq-f"]))
        self.assertTrue(self.mi._book_matches_series(
            self._book(["MELSEC iQ-F"]), ["MELSEC", "iQ-F"]))

    def test_short_prefix_still_matches_the_whole_iq_family(self):
        """`iQ` 要能一次命中 iQ-F / iQ-R / iQ-L——这是按词匹配的正当用法。"""
        for name in ("MELSEC iQ-F", "MELSEC iQ-R", "MELSEC iQ-L"):
            self.assertTrue(self.mi._book_matches_series(self._book([name]), ["iQ"]),
                            name)

    def test_cjk_series_falls_back_to_substring(self):
        """切不出 ASCII 词的查询退回子串：`控制器` 得能命中 `MELSEC MX控制器 MX-F型`。

        系列名里混着中文/日文，按词比会一条也匹配不上——那是把一个「查不到」
        换成另一个「查不到」，不算修。
        """
        book = self._book(["MELSEC MX控制器 MX-F型"])
        self.assertTrue(self.mi._book_matches_series(book, ["控制器"]))
        self.assertTrue(self.mi._book_matches_series(book, ["MX"]))
        self.assertFalse(self.mi._book_matches_series(book, ["MX-R型"]))
        jp = self._book(["エンジニアリングソフトウェア"])
        self.assertTrue(self.mi._book_matches_series(jp, ["エンジニアリング"]))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_series_q_does_not_pull_in_iqr(self):
        """真库上验一次：`--series Q` 不许把只标了 iQ 的书带出来。

        `SH082470CHN-J`（强化网络安全参考手册）本身把 `MELSEC-Q` 列进了系列，
        匹配到它是对的——所以这里**不能**按「输出里不许出现 MELSEC iQ-R 字样」
        来判，那会把一本合法命中的跨系列手册判成缺陷。要看的是「只标 iQ 的书
        有没有被带进来」。
        """
        rc, out, _err = self._run(["--list", "--series", "Q"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("SH080946CHN", out)          # QnUDV，MELSEC-Q
        self.assertNotIn("JY997D58701", out)       # FX5 应用篇，只标 MELSEC iQ-F
        self.assertNotIn("SH081316CHN", out)       # iQ-R CPU 应用篇，只标 MELSEC iQ-R


class RangeQueryTests(_ManualLibraryMixin, unittest.TestCase):
    """`--range`：这台机型支持到多少号。

    和 `--latch` 是**两张不同的表**：锁存表（`text/12001.html`）答「掉电保持吗」，
    范围表（`text/08003.html`）答「这个地址存在吗」。社区流传的点数说法几乎全错
    ——拿 FX1N/FX2N 的 `Y000~Y177`（128 点）、`M0~M1535` 当通用值，而手册有
    按机型分列的表。

    这一组守四件事：表头带脚注也要收得到（`使用范围 *1`）、**进制不能猜**、
    「号里含非法数字」要单独一档、判不了要说清是哪种判不了。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    # ---- 纯解析 ----

    def test_scope_cell_accepts_the_four_ways_the_manual_writes_it(self):
        """常规 / 起点前导零 / `SA\\` 前缀带脚注 / 波浪号全半角，四种都要收。

        `SW～SW9A61FF` 是**手册原文下界只写了符号**——按 `SW0` 比，但那是推断
        （见 `test_bare_lower_bound_is_read_as_zero_and_says_so`）。上界写裸符号
        （`SW～SW`）没有任何意义，仍判成取不到，**不能也补个 0**。
        """
        self.assertEqual(self.mi._scope_cell("D0～D7999"), ("0", "7999"))
        self.assertEqual(self.mi._scope_cell("X00～X2FFF"), ("00", "2FFF"))
        self.assertEqual(self.mi._scope_cell("SA\\X0～SA\\X2FFF *1"), ("0", "2FFF"))
        self.assertEqual(self.mi._scope_cell("M0～M67084287 *1"), ("0", "67084287"))
        self.assertEqual(self.mi._scope_cell("X0~X1777"), ("0", "1777"))
        self.assertEqual(self.mi._scope_cell("SW～SW9A61FF"), ("0", "9A61FF"))
        self.assertIsNone(self.mi._scope_cell("SW～SW"))
        self.assertIsNone(self.mi._scope_cell("[图]"))
        self.assertIsNone(self.mi._scope_cell(""))

    def test_scope_symbol_keeps_the_safety_prefix(self):
        """进制表的符号列带解释（`T(触点：TS…)`），取括号前那一段。

        `SA\\D` 与 `D` 是**两个编号空间**，剥掉前缀就会变成「问普通 `D1000`
        却给出安全软元件的 `SA\\D0～SA\\D39935`」——数字差两个量级，用户看不出串了。
        """
        self.assertEqual(self.mi._scope_symbol("C(触点：CS，线圈：CC，当前值：CN)"), "C")
        self.assertEqual(self.mi._scope_symbol("T(触点：TS，线圈：TC，当前值：TN)"), "T")
        self.assertEqual(self.mi._scope_symbol("x"), "X")
        self.assertEqual(self.mi._scope_symbol("SA\\D"), "SA\\D")
        self.assertEqual(self.mi._scope_symbol(""), "")

    def test_split_scope_code_keeps_digits_as_text(self):
        """`X1777` 不许在这里就变成 1777——八进制是 1023，差 754 个点。"""
        self.assertEqual(self.mi._split_scope_code("X1777"), ("X", "1777"))
        self.assertEqual(self.mi._split_scope_code("D1000"), ("D", "1000"))
        self.assertEqual(self.mi._split_scope_code("LT0"), ("LT", "0"))
        self.assertEqual(self.mi._split_scope_code("D"), ("D", None))
        self.assertEqual(self.mi._split_scope_code("SA\\D100"), ("SA\\D", "100"))
        self.assertEqual(self.mi._split_scope_code("??"), (None, None))
        self.assertEqual(self.mi._split_scope_code(""), (None, None))

    def test_radix_is_never_guessed_from_all_digits(self):
        """全数字的范围**不能单凭数字判进制**。

        FX5 的 `X0～X1777` 是八进制、`D0～D7999` 是十进制，两串长得一模一样。
        依据只有三种：手册明写、原文含 A–F、同表内有数值相等的十六进制对照组。
        """
        table = {"X": {"radix": 8, "page": "text/06000.html"}}
        self.assertEqual(self.mi._scope_radix("X", ("0", "1777"), table),
                         (8, "manual"))
        # 手册没给 → 靠 A-F 推断（`F` 不可能是十进制或八进制的数字）
        self.assertEqual(self.mi._scope_radix("X", ("0", "2FFF"), {}),
                         (16, "hex_letter"))
        # 全数字 + 无进制表 + 无对照组 → 判不了
        self.assertEqual(self.mi._scope_radix("D", ("0", "10117631"), {}),
                         (None, None))
        self.assertEqual(self.mi._scope_radix("M", ("0", "94674943"), {}),
                         (None, None))

    def test_twin_pair_proves_the_decimal_radix(self):
        """同表内「十六进制上限 = 十进制上限」是**手册内部的交叉校验**。

        位软元件与字软元件共用同一块容量，手册把同一个数用两种写法印出来：
        `B0～B9A61FFF`（十六进制）与 `M0～M161882111`（十进制）都是 161,882,111。
        所以 `M` 必是十进制——若按十六进制读，上限就是 5,931,557,137，与共享
        同一块容量的 `B` 差 36 倍。
        """
        rows = [{"symbol": "B", "high": "9A61FFF"},
                {"symbol": "M", "high": "161882111"},
                {"symbol": "W", "high": "9A61FF"},
                {"symbol": "D", "high": "10117631"},
                {"symbol": "T", "high": "8993439"}]
        twins = self.mi._scope_twins(rows)
        self.assertEqual(twins.get("M"), "B")
        self.assertEqual(twins.get("D"), "W")
        self.assertNotIn("T", twins)          # 没有对照组就不推
        self.assertEqual(
            self.mi._scope_radix("M", ("0", "161882111"), {}, twins.get("M")),
            (10, "same_table_twin"))
        self.assertEqual(
            self.mi._scope_radix("T", ("0", "8993439"), {}, twins.get("T")),
            (None, None))

    def test_twin_needs_equal_numbers_not_just_a_pair(self):
        """**只有数值真相等才算**。上限不同就是没证据，不能因为「表里有十六进制族」就推。"""
        self.assertEqual(self.mi._scope_twins(
            [{"symbol": "B", "high": "9A61FFF"},
             {"symbol": "M", "high": "32767"}]), {})
        # 全数字的族之间也不能互相当对照组
        self.assertEqual(self.mi._scope_twins(
            [{"symbol": "T", "high": "32767"},
             {"symbol": "C", "high": "32767"}]), {})

    def test_illegal_digit_is_its_own_verdict(self):
        """`X1999` 在八进制里不存在——它不是「太大」，是「没这个号」。

        混成「超出范围」，用户会去把数字改小；正解是改写法（`X1999` 根本不该出现）。
        """
        self.assertEqual(self.mi._scope_verdict(("0", "1777"), "1777", 8)[0], "in")
        self.assertEqual(self.mi._scope_verdict(("0", "1777"), "1999", 8)[0],
                         "bad_digit")
        self.assertEqual(self.mi._scope_verdict(("0", "1777"), "2000", 8)[0], "out")
        self.assertEqual(self.mi._scope_verdict(("0", "7999"), "9000", 10)[0], "out")
        self.assertEqual(self.mi._scope_verdict(("0", "7999"), "7999", 10)[0], "in")
        self.assertIsNone(self.mi._scope_verdict(("0", "7999"), None, 10)[0])
        self.assertIsNone(self.mi._scope_verdict(("0", "7999"), "1000", None)[0])
        self.assertIsNone(self.mi._scope_verdict(None, "1000", 10)[0])

    def test_head_lookup_uses_substring_not_list_membership(self):
        """`"使用范围" in head` 里 `head` 是 **list**，`in` 比的是元素相等。

        iQ-R 的表头写成 `使用范围 *1`（带脚注），于是那 5 张表全被静默跳过——
        `--range` 只少答几本，不报错、不提示。判列一律走 `_head_has`。
        """
        head = ["类型", "软元件名", "符号", "使用范围 *1", "设置单位"]
        self.assertNotIn("使用范围", head)          # 这就是当初的坑
        self.assertTrue(self.mi._head_has(head, "使用范围"))
        self.assertTrue(self.mi._head_has(head, "符号"))
        self.assertFalse(self.mi._head_has(head, "锁存范围"))

    def test_hex_value_starting_with_a_letter_is_not_split_as_a_prefix(self):
        """`BD69FFF` 不能被切成 `BD` + `69FFF`——`BD` 不是软元件族。

        老正则 `^([A-Za-z\\\\]+)([0-9A-F]+)$` 的前缀是**贪婪**的，所以只要上限的
        十六进制数值以 `A`–`F` 开头就必然踩到。iQ-L 一本手册里 `B`/`SB`/`W`/`SW`
        四行（`B0～BD69FFF`、`SB0～SBD69FFF`、`W0～WD69FF`、`SW～SWD69FF`）全被判成
        「取不到」，`--range B50000000 --series iQ-L` 于是答「判不了」——**上限明明
        写在纸上**。改法是拿这张表 `符号` 列里真实出现的族做候选、长的先试。
        """
        symbols = {"B", "SB", "W", "SW"}
        self.assertEqual(self.mi._scope_cell("B0～BD69FFF", symbols), ("0", "D69FFF"))
        self.assertEqual(self.mi._scope_cell("SB0～SBD69FFF", symbols),
                         ("0", "D69FFF"))
        self.assertEqual(self.mi._scope_cell("W0～WD69FF", symbols), ("0", "D69FF"))
        self.assertEqual(self.mi._scope_cell("SW～SWD69FF", symbols), ("0", "D69FF"))
        # 不给符号表时退回老正则：贪不贪婪取决于表里到底有没有这个族
        self.assertIsNone(self.mi._scope_cell("B0～BD69FFF"))

    def test_bare_lower_bound_is_read_as_zero_and_says_so(self):
        """`SW～SW9A61FF`：下界只写了符号，按 `SW0` 比——**这是推断**。

        依据是**手册自己的写法**，不是「设备编号都从 0 起」的常识：
        `SH082504CHN-B` 同一本书里 `text/11000.html` 写 `SW0～SW5A49FF`、
        `text/22001.html` 写 `SW～SW5A49FF`——同一个族、同一个上限，两种写法。
        推断必须在输出里标出来，不能让读者以为手册真写了 `0`。

        上界写裸符号（`SW～SW`）没有任何意义，**不补 0、也不标推断**。
        """
        self.assertEqual(self.mi._scope_cell("SW～SW9A61FF"), ("0", "9A61FF"))
        self.assertEqual(self.mi._scope_bare_low("SW～SW9A61FF"), "SW")
        self.assertEqual(self.mi._scope_bare_low("SW0～SW5A49FF"), "")
        self.assertIsNone(self.mi._scope_cell("SW～SW"))
        self.assertEqual(self.mi._scope_bare_low("SW～SW"), "")

    # ---- 真库 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_table_with_footnote_in_header_is_still_collected(self):
        """带 `*1` 脚注的表头必须收得到（`text/1A001.html` 是 18 行那张）。"""
        books = self._catalogs()
        one = [b for b in books if b.meta["manual"] == "SH081316CHN"][0]
        pages = {t["page"] for t in one.device_scopes()}
        self.assertIn("text/1A001.html", pages)
        self.assertIn("text/28005.html", pages)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_real_fx5_d_range_matches_the_manual(self):
        rc, out, _err = self._run(["--range", "D", "--series", "iQ-F"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertRegex(out, r"FX5S/FX5U/FX5UC\s+D0～D7999")
        self.assertRegex(out, r"FX5UJ\s+D0～D7999")

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_octal_illegal_digit_is_named_not_called_too_big(self):
        """`--range X1999`：FX5 的 X 是八进制，`9` 根本不存在。"""
        rc, out, _err = self._run(["--range", "X1999", "--series", "iQ-F"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("不是合法的 8 进制编号", out)
        self.assertNotIn("超出范围", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_octal_value_is_converted_not_read_as_decimal(self):
        """`X1777` = 八进制 1023，不是十进制 1777。"""
        rc, out, _err = self._run(["--range", "X1777", "--series", "iQ-F"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("十进制 1023", out)
        self.assertNotIn("十进制 1777", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_iqr_decimal_is_proved_by_the_hex_twin(self):
        """iQ-R 没有进制表，但 `D` 能靠「与 `W` 上限同值」坐实是十进制。

        这是本轮把 7 本手册从「判不了」救回来的那一条：`W0～W9A61FF`（十六进制）
        与 `D0～D10117631`（十进制）都是 10,117,631。
        """
        rc, out, _err = self._run(["--range", "D1000", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("在范围内", out)
        self.assertIn("数值相等", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_family_without_a_twin_still_refuses_to_compare(self):
        """`T` 没有十六进制对照组（`T0～T8993439` 是孤零零一个数）——仍然判不了。

        **不能因为「同一张表里别的族能判」就把结论推给所有族**：那正是「一个样本
        + 能被另一种解释讲通」的坑。判不了要说清是哪种判不了，不能只印个空。
        """
        rc, out, _err = self._run(["--range", "T1000", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("判不了", out)
        self.assertIn("T0～", out)
        self.assertIn("不等于「不支持」", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_and_text_agree_on_status_and_exit(self):
        rc_text, _o, _e = self._run(["--range", "D9000", "--series", "iQ-F"])
        rc_json, out, _e2 = self._run(
            ["--range", "D9000", "--series", "iQ-F", "--json"])
        self.assertEqual(rc_text, self.mi.EXIT_OK)
        self.assertEqual(rc_json, rc_text)
        data = json.loads(out)
        self.assertEqual({r["status"] for r in data["rows"]}, {"out"})
        self.assertEqual({r["radix"] for r in data["rows"]}, {10})
        self.assertEqual({r["radix_basis"] for r in data["rows"]}, {"manual"})

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_iql_hex_upper_bound_starting_with_a_letter_is_comparable(self):
        """iQ-L 的 `B` 上限是 `BD69FFF`——**能判，不是判不了**。

        这条守的是「上限写在纸上却被判成取不到」：老正则把 `BD69FFF` 切成
        `BD`+`69FFF`，于是 iQ-L 那四行全部 `low is None`，`--range` 只能说
        「这本手册没给进制」——而真正的毛病在切分，跟进制无关。
        """
        rc, out, _err = self._run(["--range", "B50000000", "--series", "iQ-L"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("超出范围", out)
        self.assertNotIn("判不了", out)
        self.assertIn("B0～BD69FFF", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_column_head_footnote_reaches_the_screen(self):
        """列头 `使用范围 *1` 的脚注必须跟到屏幕上——它是**推翻性的**。

        `*1` 写的是「R120CPU 中安装扩展 SRAM 卡盒(16M字节)时的最大点数」：
        那不是任何机型的通用上限。只印「在范围内 / 超出范围」而不印这句，
        读者会拿一台没装卡盒的 R08 去对这张表。
        """
        rc, out, _err = self._run(["--range", "D1000", "--series", "iQ-R"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("扩展SRAM卡盒", out)
        self.assertIn("只在那条脚注的前提下成立", out)
        rc, out, _err = self._run(
            ["--range", "D1000", "--series", "iQ-R", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        rows = json.loads(out)["rows"]
        self.assertTrue(rows)
        self.assertTrue(all(r["notes"] for r in rows))
        # 标记号按手册走：`*1` 是 R120 装 16M 卡盒、`*2` 是 R120PSF 装 8M 卡盒
        marks = {m for r in rows for m, _t in r["notes"]}
        self.assertTrue(marks <= {"*1", "*2"}, marks)
        self.assertIn("*1", marks)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_unknown_symbol_says_not_listed_not_unsupported(self):
        rc, _out, err = self._run(["--range", "K1"])
        self.assertEqual(rc, self.mi.EXIT_THRESHOLD)
        self.assertIn("没列出来不等于「不支持」", err)


class InstrBlockShapeTests(_ManualLibraryMixin, unittest.TestCase):
    """`--instr`：一个 `<h5>` 段里可能有多份定义、矩阵可能是图。

    `PLSY/DPLSY` 同页四张操作数表（16 位 / 32 位 × `(d)` 是轴编号还是 `Y`），
    `(s)` 一处 `0～65535`、一处 `0～2147483647`。以前 `operand = [...]` 直接赋值，
    **只留最后一份**——`--instr PLSY` 拿到的是 `DPLSY` 的 32 位定义。实测 12 个块、
    丢 129 行操作数 + 55 行矩阵。
    """

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_operand_table_of_a_block_is_printed(self):
        """四份都要印，16 位与 32 位的范围都得出现。"""
        rc, out, _err = self._run(["--instr", "PLSY", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("第 1/4 份", out)
        self.assertIn("第 4/4 份", out)
        self.assertIn("0～65535", out)
        self.assertIn("0～2147483647", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_json_keeps_every_operand_table(self):
        rc, out, _err = self._run(
            ["--instr", "PLSY", "--manual", "JY997D58701", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        block = json.loads(out)["blocks"][0]
        self.assertEqual(len(block["operand_sets"]), 4)
        self.assertEqual(len(block["device_sets"]), 2)
        # 老字段仍在，且给的是**第一份**（PLSY 的 16 位），不是最后一份
        self.assertEqual(block["operands"], block["operand_sets"][0])
        ranges = {row.get("范围") for row in block["operand_sets"][0]}
        self.assertIn("0～65535 (用户单位)", ranges)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_matrix_row_printed_as_figure_is_not_called_unavailable(self):
        """手册那一行印的是图，**不是「一个勾都没有」**。

        全库实测 1183 行是 `○`、3421 行是 `[图]`，没有一行混着。旧输出把这些
        全印成「（全不可用）」——把「我没读到」当成了否定证据。
        """
        rc, out, _err = self._run(["--instr", "PLSY", "--manual", "JY997D58701"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        self.assertIn("别当成「全不可用」", out)
        self.assertNotIn("（全不可用）", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_overview_keeps_table_whose_symbol_column_is_not_first(self):
        """`对象站 / 指令符号 / 处理内容 / 参阅章节`——符号不在第一列也要收。

        iQ-L 模块专用指令篇 `text/03003.html` 18 行（`G.RIRD` 那一族）因为
        `"指令符号" not in head[0]` 被整张丢掉。同 `interrupts()` 的
        `code = row[0]` 是同一个坑。
        """
        book = next(b for b in self.mi.catalogs(self.root)
                    if b.key.startswith("SH082228CHN"))
        self.addCleanup(book.close)
        rows = [r for r in book.overview() if r["page"] == "text/03003.html"]
        self.assertEqual(len(rows), 18)
        self.assertEqual(rows[0]["symbol"], "G.RIRD")
        self.assertIn("缓冲存储器", rows[0]["content"])


class ManualJsonFailureTests(unittest.TestCase):
    """`manual_index.py` 的 `--json` 失败路径也必须给结构——文档这么承诺，就得有判据守着。

    **类名不能叫 `JsonFailureContractTests`**：`test_cli_protocol.py` 里已经有一个
    同名类（22 个用例，横向跑十个脚本）。总入口用 `from X import *` 装模块，后导入
    的同名类会把前一个**覆盖**掉——那 22 个用例会静默消失。1.125.0 我第一版就是这么
    写的，被 `SplitSuiteTests` 的「源码 1111 / 加载 1089」当场抓住。
    `test_no_class_name_is_defined_twice` 现在专门守这件事。

    `references/tools.md` 写着「失败路径也给结构：读不到 / 参数错 / 结果不完整时
    stdout 仍是带 `error` 与 `exit_code` 的 JSON，人话只进 stderr」。

    1.125.0 实测发现**四处都不成立**，其中一处比空输出更坏：

    | 场景 | 改前 |
    |---|---|
    | `--json` 但没给查询动作 | **usage 打到 stdout**，`json.loads` 直接抛 |
    | `--json` + 未知开关 | stdout 空，usage 在 stderr |
    | `--json --search`（缺值） | stdout 空 |
    | `--json --manual NOSUCH --list` | stdout 空 |

    **空 stdout 是最坏的一种失败**：`json.loads("")` 抛的异常和「程序崩了」一模一样，
    调用方分不出「参数写错」还是「库没装」。而 usage 打到 stdout 更糟——它是一段
    能读到的非 JSON 文本。

    这组测试**不需要手册库**（前三条在 argparse 层就退出了），所以不挂 `skipUnless`。
    """

    mi = manual_index

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _json(self, argv):
        rc, out, err = self._run(argv)
        return rc, json.loads(out), err

    def test_no_action_with_json_returns_structure_not_usage(self):
        rc, payload, err = self._json(["--json"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertEqual(payload["exit_code"], self.mi.EXIT_USAGE)
        self.assertIn("没有指定查询动作", payload["error"])
        # **人话同时进 stderr**：`cli_fail.py` 第 3 条约定「`--json` 不等于人不用看」。
        # 1.125.0 我第一版写成「json 时 stderr 保持空」，是错的——那样 `--json`
        # 一旦把结果管道接走，终端里就什么都不剩了。
        self.assertIn("没有指定查询动作", err)

    def test_unknown_flag_with_json_returns_structure(self):
        rc, payload, _err = self._json(["--json", "--bogus"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("--bogus", payload["error"])
        self.assertEqual(payload["exit_code"], self.mi.EXIT_USAGE)

    def test_missing_value_with_json_returns_structure(self):
        rc, payload, _err = self._json(["--json", "--search"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("--search", payload["error"])

    def test_main_always_returns_an_int(self):
        """`--help` / `--version` / 参数错都返回码，不抛 `SystemExit`。

        argparse 的正常出口是 `SystemExit`。不接住的话，`main([...])` 的调用方
        得同时处理「返回值」和「异常」两种失败——1.125.0 之前就是这样。
        """
        for argv, expected in ((["--help"], 0), (["--version"], 0),
                               (["--json", "--bogus"], self.mi.EXIT_USAGE)):
            with self.subTest(argv=argv):
                rc, _out, _err = self._run(argv)
                self.assertEqual(rc, expected)

    def test_text_mode_still_prints_help_to_stdout(self):
        """不给 `--json` 时行为不变：usage 打到 stdout。

        改判据别顺手把正常路径也改了——终端里跑 `manual_index.py` 期待看到用法。
        """
        rc, out, _err = self._run([])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("usage:", out)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_unknown_manual_with_json_returns_structure(self):
        rc, payload, _err = self._json(["--json", "--manual", "NOSUCHBOOK", "--list"])
        self.assertEqual(rc, self.mi.EXIT_USAGE)
        self.assertIn("NOSUCHBOOK", payload["error"])
        self.assertEqual(payload["exit_code"], self.mi.EXIT_USAGE)


class SlmpPointLimitTests(_ManualLibraryMixin, unittest.TestCase):
    """SLMP 一次读多少点：**只认手册写的那一条**。

    1.136.0 之前 `communication.md` / `pitfalls.md` 写「字单位 ≤960，位单位 ≤7168，
    超限返回 `0xC056`」——三个数里只有 960 有出处。这批判据不打算「再抄一遍数字」，
    而是把两件事钉住：

    1. 手册确实写着 **1～3972（位单位）** 与 **`100H`**（`JY997D65001-S` `03004`）；
    2. `7168` 与 `C056` 在 iQ-F 手册里确实**查不到**——这条是**有保质期**的：
       哪天装了新手册把这两个数写进去，它会红，提醒回去改文档，而不是让
       「查不到」这句话悄悄过期。**证据会过期，判据负责报时。**
    """

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_fx5_fb_limits_bit_units_to_3972(self):
        """`M+FX5UCPU-EN_SLMP_DeviceRead_IP` 的 `i_uDevicePoints`：1～960 / 1～3972。"""
        books = {b.meta["manual"]: b for b in self._catalogs()}
        text = books["JY997D65001"].page("text/03004.html")["text"]
        self.assertIn("1～960", text)
        self.assertIn("1～3972", text)
        # 越界时 FB 自己报的错，不是 SLMP 结束代码
        self.assertIn("100H", text)

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_7168_is_not_in_the_fx5_ethernet_manual(self):
        """「位单位 7168」在 FX5 以太网手册里零命中。

        7168 是 Q/L 系 3E 帧的口径。套到 FX5 上会让一次 3973～7168 点的读
        直接失败，而失败原因看起来像「点数没超啊」。
        """
        books = {b.meta["manual"]: b for b in self._catalogs()}
        self.assertEqual(books["JY997D65001"].search("7168", limit=50), [])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_c056_is_absent_from_iq_f_books(self):
        """`C056` 在 11 本 iQ-F 手册里零命中——它不是 FX5 的码。"""
        books = {b.meta["manual"]: b for b in self._catalogs()}
        hits = []
        for book in books.values():
            if "iQ-F" not in (book.meta.get("series") or ""):
                continue
            hits.extend(book.search("C056", limit=50))
        self.assertEqual(hits, [])

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_c056_means_address_overflow_not_point_count(self):
        """`C056` 在 iQ-L 是「超过最大地址」，不是「点数太多」。

        原文：`写入和读取请求超过最大地址`。把点数超限报成 `C056`，
        会把人引去查「起始地址 + 点数有没有越过软元件末尾」——查不到，
        因为病因根本不是这个。
        """
        books = {b.meta["manual"]: b for b in self._catalogs()}
        text = books["SH082170CHN"].page("text/2D003.html")["text"]
        self.assertIn("C056H", text)
        self.assertIn("超过最大地址", text)


class DocManualQueryTests(_ManualLibraryMixin, unittest.TestCase):
    """文档里的 `manual_index.py --manual/--page` 示例，书号和页码必须真存在。

    ## 为什么只查这两样

    1.144.0 给文档命令装了护栏，但只查「选项名存在」。再往前一步就该查参数值了
    ——**但不是所有参数都能查**：

    * `--manual` / `--page`：书号或页码不存在是**无歧义的错**，用户照着敲必然失败。
    * `--device Y0` / `--device M10` / `--device T3`：`scripts/README.md` 里那几条
      是**故意演示「没查到不等于不存在」**的边界例子，要求「查得到」会把正确示例
      判成错的。
    * `--search`：关键词搜不到很正常（手册没写这个词）。

    所以只查「书和页在不在」。这是判据的能力边界，写在这里免得下一个人以为
    它把示例的**内容**也核过了。

    ## 为什么不能直接比字符串

    `--manual JY997D58901_Y` 在 `scripts/README.md` 里是**故意**的：那一行演示
    「下划线/小写也收」。直接拿字符串去库里比会报「没有这本书」，而 CLI 明明
    认（`_manual_id` 把 `_` 当 `-`、不分大小写）。所以这里复用 **CLI 自己的规范化**，
    不另写一套——另写一套就是第二个事实源。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 扫到的「带书号或页号」的命令条数下限。正则一坏就「0 条、全过」。
    MIN_QUERIES = 12

    def _queries(self):
        """`(文档名, 整行, 书号或 None, 页号或 None)`，只看活文档。"""
        pattern = re.compile(r"python(?:\s+-B)?\s+scripts/manual_index\.py([^\n`|]*)")
        docs = [self.ROOT / "SKILL.md", self.ROOT / "scripts" / "README.md"]
        docs += sorted((self.ROOT / "references").glob("*.md"))
        out = []
        for doc in docs:
            if not doc.is_file() or doc.name.startswith("evidence-"):
                continue
            for line in doc.read_text(encoding="utf-8").splitlines():
                match = pattern.search(line)
                if not match:
                    continue
                rest = match.group(1).split("#")[0]
                manual = re.search(r"--manual\s+(\S+)", rest)
                page = re.search(r"--page\s+(\S+)", rest)
                if manual or page:
                    out.append((doc.name, line.strip(),
                                manual.group(1) if manual else None,
                                page.group(1) if page else None))
        return out

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_documented_books_and_pages_exist(self):
        # 一本书有两个可比较的标识：`<manual>` 元素（`JY997D58901`）和展示键
        # （`JY997D58901-Y`，带版本后缀）。`--manual` 两个都收（见
        # `manual_index.py` 里 `want in (…meta…, …key…)` 那一行），这里照抄同样的
        # 规矩——只收一个就会把 `--manual JY997D58901_Y` 判成「没有这本书」，
        # 而 CLI 明明认。
        books = {}
        for book in self._catalogs():
            books[self.mi._manual_id(book.meta["manual"])] = book
            books[self.mi._manual_id(book.key)] = book
        missing = []
        for doc, line, manual, page in self._queries():
            if manual:
                book = books.get(self.mi._manual_id(manual))
                if book is None:
                    missing.append((doc, line[:64], "没有这本书：%s" % manual))
                    continue
                if page and not any(book.has_page(v)
                                    for v in self.mi._page_url_variants(page)):
                    missing.append((doc, line[:64],
                                    "%s 没有 %s 页" % (manual, page)))
            elif not any(book.has_page(v) for book in books.values()
                         for v in self.mi._page_url_variants(page)):
                missing.append((doc, line[:64], "全库都没有 %s 页" % page))
        self.assertEqual(missing, [],
                         "文档里的书号/页码在本机手册库里不存在——用户照着敲"
                         "只会得到「没有手册号」：%r" % (missing[:6],))

    def test_the_scanner_found_enough_queries(self):
        """下限守着「正则坏了」这种情况：扫到 0 条也是「全过」。"""
        queries = self._queries()
        self.assertGreaterEqual(
            len(queries), self.MIN_QUERIES,
            "只扫到 %d 条带书号/页号的命令（下限 %d）——先看扫描是不是失效了，"
            "**不要直接下调下限**" % (len(queries), self.MIN_QUERIES))


class BookCitationTests(_ManualLibraryMixin, unittest.TestCase):
    """全库活文档里**反引号包的书号**，本机必须能打开。

    ## 为什么是「反引号」这条线

    这个包写手册号的约定只有一条，散在几处、从来没写成明文：**反引号 = 本机
    e-Manual 里真能打开的那本**；不带反引号的是官方书号，本机不一定有（`SH-082452`
    硬件篇、`SH-082625` 通信篇、两本英文 MX Component 手册都属这类）。

    1.146.0 先只在 `official-resources.md` 的「关键手册号」一节查，那时导语写的还是
    「括号里是本机版本」——而 `JY997D55801（本机 `JY997D58901-Y`）` 有括号、本机却
    没有 `JY997D55801`，**导语自己就错了**。改成「反引号 = 本机有」之后，这条线可以
    放到全库：21 个反引号书号，比一节的 8 个结实得多。

    ## 为什么扫全文不扫行

    按行查会把同一行的日文/英文书号误判成错（`SH-081214（日）/ SH-081215ENG（英）/
    本机 `SH081271CHN-AR`」——那一行只有第三个是反引号）。按反引号查，正好对上
    这个包自己的写法。

    ## 一条显式例外

    `pitfalls.md` 里有个**反例** `JY997D58701AB`：它在演示「去掉连字符会撞上不相干的
    书」，本来就该不存在。放进 `KNOWN_ABSENT` 并写清原因，**不许默默放过**；另一条
    判据钉住这个例外还有对象，免得哪天反例删了、例外变成死规矩。

    ## 能力边界

    查的是「这本书本机能打开」，不是「这个书号对应哪本手册」。书号对、内容不对
    （拿编程手册去核硬件规格）它看不出来。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 书号形状：`JY997D58901-Y`、`SH081271CHN-AR`、`SH-082452`、`BCNP59990361-N`。
    #:
    #: 第一版写成 `(?:SH|JY|…)\d{5,}`，**漏掉了全部 `JY` 开头的**——`JY997D58901`
    #: 中间那个 `D` 让 `\d{5,}` 匹配不上，于是 30 个书号只扫到 19 个。判据漏一类
    #: 比没有判据更坏：它给人「查过了」的错觉。
    CODE = re.compile(r"\b(?:SH|JY|IB|BCN(?:-P)?)-?\d{3,}[A-Z0-9]*(?:-[A-Z]{1,3})?\b")

    #: 反引号里但本机确实没有的书号 → 为什么这是对的。
    KNOWN_ABSENT = {
        "JY997D58701AB": "pitfalls.md 的反例：演示「去掉连字符会撞上不相干的书」，"
                         "它本来就不该存在",
    }

    #: 反引号书号的数量下限（今天 21 条）。少于此数说明扫描失效了。
    MIN_CODES = 18

    def _living_docs(self):
        docs = [self.ROOT / "SKILL.md", self.ROOT / "scripts" / "README.md"]
        docs += sorted((self.ROOT / "references").glob("*.md"))
        return [d for d in docs if d.is_file() and not d.name.startswith("evidence-")]

    def _backticked_codes(self):
        """`[(文档名, 书号)]`：只取反引号里的——那是「本机有」的记号。"""
        out = []
        for doc in self._living_docs():
            for line in doc.read_text(encoding="utf-8").splitlines():
                for span in re.findall(r"`([^`]+)`", line):
                    out.extend((doc.name, m.group(0)) for m in self.CODE.finditer(span))
        return out

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_backticked_book_number_opens(self):
        known = set()
        for book in self._catalogs():
            # 一本书有两个标识：`<manual>` 元素（`JY997D58901`）和展示键
            # （`JY997D58901-Y`）。只收一个就会把带版本后缀的写法判成不存在。
            known.add(self.mi._manual_id(book.meta["manual"]))
            known.add(self.mi._manual_id(book.key))
        missing = sorted({code for _doc, code in self._backticked_codes()
                          if self.mi._manual_id(code) not in known
                          and code not in self.KNOWN_ABSENT})
        self.assertEqual(missing, [],
                         "这些书号写在反引号里（= 声称本机能打开），实际打不开："
                         "%r——读者照着搜只会以为是自己不会用" % (missing,))

    def test_known_absent_exceptions_are_still_needed(self):
        """例外表不能变成死规矩：每条例外必须在文档里还找得到。"""
        seen = {code for _doc, code in self._backticked_codes()}
        stale = sorted(code for code in self.KNOWN_ABSENT if code not in seen)
        self.assertEqual(stale, [],
                         "这些例外已经不在文档里了——反例删了就把它从 "
                         "KNOWN_ABSENT 里去掉，别留一条没人用的豁免：%r" % (stale,))

    def test_the_scan_found_enough_codes(self):
        codes = self._backticked_codes()
        self.assertGreaterEqual(
            len(codes), self.MIN_CODES,
            "只扫到 %d 个反引号书号（下限 %d）——先看扫描是不是失效了，"
            "**不要直接下调下限**" % (len(codes), self.MIN_CODES))


class ErrorTableTests(_ManualLibraryMixin, unittest.TestCase):
    """`references/error-codes.md` 第二节那张表：**名称列必须与手册原文一致**。

    ## 为什么只判名称

    那张表四列：代码 / 名称 / 原因（摘要）/ 处理（摘要）。后两列是**我们的转述**，
    和原文本来就不该逐字相同（原文是「•至数据存储器的写入次数超过2万次。」，表里写
    「至数据存储器的写入次数超过2万次」）。拿转述去比对，只会逼着人把表改成抄写。

    **名称列不一样**：它是读者拿去对屏幕的字符串。屏幕上是「超过ROM写入次数」，
    表里写成「ROM 写入次数超过」，读者搜不到，会以为查错了手册。

    ## 为什么值得一条常驻判据

    这一列是**抄来的**，而抄写会出错——1.136.0 那轮三个数字错两个，都是「抄」这个动作
    出的错。而且它随手册换版会变：名称改了，表还停在旧写法，没人会发现。

    ## 能力边界

    1. **只认 FX5 应用篇一本**（`JY997D58701`）。别的系列同一个代码名称不同（`1080H`
       在 iQ-R 是 FlashROM 10 万次），表里也标了型号，所以这本就是该对的基准。
    2. **只对名称，不对行归属**。手册表格在文本里是先表头再逐行，名称与原因在文本里
       相邻，所以这条判据顺带证明了「这个名称属于这个代码」；但**不证明「原因那一列
       属于这个代码」**——那要靠 `evals/claims.json` 逐条引原文。
    3. **表里挑的是常见码，不是全表**。21 行对 504 行，所以它证明「挑出来的都对」，
       不证明「手册里没有漏抄」。
    """

    ROOT = Path(__file__).resolve().parents[1]
    DOC = ROOT / "references" / "error-codes.md"

    #: 基准手册：FX5 应用篇（表里第二节标题写的就是它）。
    BOOK = "JY997D58701"

    #: 代码格：`1080H`、`33E0H`、区间写法 `1821H～182CH`。
    #:
    #: 第一版写成 `[0-9A-F]+`，**一行都匹配不到**——`1080H` 末尾那个 `H` 不在类里。
    #: 判据因此「扫到 0 行、全部通过」，和 `MIN_CODES` 防的是同一种空转。
    ROW = re.compile(r"^\| `([0-9A-FH～]+)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", re.M)

    #: 行数下限（今天 21 行）。少于此数说明解析失效了。
    MIN_ROWS = 18

    def _rows(self):
        """`[(代码, 名称)]`：只取第二节「常见错误码」那张表。"""
        text = self.DOC.read_text(encoding="utf-8")
        section = text.split("## 二、常见错误码")[1].split("## 三、")[0]
        return [(code.strip(), name.strip())
                for code, name, _cause, _fix in self.ROW.findall(section)]

    def test_the_table_was_parsed(self):
        """防空转：解析失效时不能「0 行、全过」。"""
        rows = self._rows()
        self.assertGreaterEqual(
            len(rows), self.MIN_ROWS,
            "只解析出 %d 行（下限 %d）——先看正则是不是失效了，"
            "**不要直接下调下限**" % (len(rows), self.MIN_ROWS))

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_every_name_matches_the_manual(self):
        book = next(b for b in self._catalogs() if self.BOOK in b.key)
        by_code = {row["code"]: row["name"] for row in book.error_codes()}
        wrong = []
        for code, name in self._rows():
            actual = by_code.get(code)
            if actual is None:
                wrong.append((code, name, "手册里没有这个代码"))
            elif actual.strip() != name:
                wrong.append((code, name, "手册写的是 %r" % actual.strip()))
        self.assertEqual(wrong, [],
                         "这些行的名称与 %s 原文不一致（代码, 表里写的, 手册原文）：%r"
                         % (book.key, wrong))


class SpecialDeviceStatsTests(_ManualLibraryMixin, unittest.TestCase):
    """`special-devices.md` / `manual-library.md` 里的**清单统计**，必须等于重算值。

    ## 为什么需要这条

    2026-11-29 复核这两个文件的统计数字，**8 个里 5 个已经过期**：

    | 文档写的 | 重算 | 差 |
    |---|---|---|
    | 9 本 / 304 页 / 4438 行（`SM` 1708、`SD` 2730） | 10 本 / 390 页 / 5517 行（2205 / 3312） | +24% |
    | FX5 应用篇 41 页 1097 行 | 45 页 1387 行 | +26% |
    | `--device 出错代码` / `错误代码`：82 行 vs 79 行 | 79 行 vs 98 行 | **方向都反了** |
    | `--search 错误代码` 零命中合计 3219 段 | 3785 段 | +18% |
    | iQ-R/iQ-L/MX 263 页 3341 行 | 294 页 3895 行 | +17% |

    这些数字不会报错、不会崩，只会让人**以为库比实际小**——「只搜到一个词，看来手册
    没写」这种结论，一半是数字过时造成的错觉。而且它们**抄在两个文件里**，改一处不改
    另一处就自相矛盾。

    ## 判据的形状：重算 → 从文档里抠出数字 → 比

    不把数字硬编码在测试里（那样测试会跟着一起过期）。文档是**被检查的一方**，
    手册库是**事实来源**。所以：

    1. 用 `Catalog.devices()` 重算清单规模，用 CLI 自己的出口重算 `--device` / `--search`
       的行数段数（**重算必须走用户看到的那条路**，不能另写一套统计）；
    2. 从两个 `.md` 里把数字抠出来（每条一句正则）；
    3. 对不上就红，报错里同时给「文档写的」与「重算的」。

    ## 一条明确代价：改措辞会红

    正则锚在句子上，**改写那句话就得同步改正则**。这是故意的——统计数字是承诺，
    改措辞时本来就该看一眼数字。真红了先读报错：`找不到那条统计` 与 `数字不一致`
    是两件事，前者改措辞、后者改数字。

    ## 能力边界

    只覆盖**四个口径**：清单规模、FX5 与其余的分摊、两种写法的 `--device` 命中、
    两种写法的 `--search` 零命中。文档里还有别的实测数字（`SM4984、SM4988…` 那类
    举例行数、`仅FX5U` 脚注行数），**没有进这条判据**——它们要么是举例不是统计，
    要么一条判据里塞太多口径反而没人愿意维护。
    """

    ROOT = Path(__file__).resolve().parents[1]
    SPECIAL = ROOT / "references" / "special-devices.md"
    LIBRARY = ROOT / "references" / "manual-library.md"

    #: 基准手册：FX5 应用篇（两个文件都拿它当「FX5 那本」）。
    FX5 = "JY997D58701"

    def _recompute(self):
        """重算清单规模。"""
        per_book = {}
        for book in self._catalogs():
            rows = [r for r in book.devices() if r["code"].startswith(("SM", "SD"))]
            if rows:
                per_book[book.key] = (rows, book.meta.get("series") or [])
        rows_all = [r for rows, _s in per_book.values() for r in rows]
        fx5 = next(rows for key, (rows, _s) in per_book.items() if self.FX5 in key)
        other = sum(len(rows) for _k, (rows, series) in per_book.items()
                    if not any("iQ-F" in s for s in series))
        shapes = {}
        for row in rows_all:
            shapes[row.get("shape")] = shapes.get(row.get("shape"), 0) + 1
        return {
            "books": len(per_book),
            "pages": len({(k, r["page"]) for k, (rows, _s) in per_book.items() for r in rows}),
            "total": len(rows_all),
            "sm": sum(1 for r in rows_all if r["code"].startswith("SM")),
            "sd": sum(1 for r in rows_all if r["code"].startswith("SD")),
            "fx5_rows": len(fx5),
            "fx5_sm": sum(1 for r in fx5 if r["code"].startswith("SM")),
            "fx5_sd": sum(1 for r in fx5 if r["code"].startswith("SD")),
            "fx5_pages": len({r["page"] for r in fx5}),
            "fx5_shape": shapes.get("fx5", 0),
            "fx5_brief": sum(1 for r in fx5 if r.get("shape") == "brief"),
            "register": shapes.get("register", 0),
            "brief": shapes.get("brief", 0),
            "ranges": sum(1 for r in rows_all if "～" in r["code"]),
            "multi": sum(1 for r in rows_all if "、" in r["code"]),
            "other": other,
        }

    def _cli_numbers(self, argv, pattern):
        """跑一遍 CLI（进程内），从它自己的输出里抠出数字。"""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.mi.main(argv)
        found = re.search(pattern, buffer.getvalue())
        self.assertIsNotNone(found, "CLI 输出里没找到 %r：%s"
                             % (pattern, buffer.getvalue()[:300]))
        return tuple(int(g) for g in found.groups())

    def _doc_numbers(self, path, pattern):
        """从文档里抠数字。**抠不到就红**——那说明句子改写了，判据失效。"""
        found = re.search(pattern, path.read_text(encoding="utf-8"))
        self.assertIsNotNone(
            found, "%s 里找不到这条统计（句子改写了？请同步改这条判据的正则）" % path.name)
        return tuple(int(g) for g in found.groups())

    def test_headline_counts_match(self):
        """清单规模：两个文件都得写对，而且**两处不许互相矛盾**。"""
        real = self._recompute()
        # 防空转：重算不出东西时，下面的比较会「碰巧通过」
        self.assertGreaterEqual(real["total"], 4000,
                                "重算只得到 %d 行，先看 devices() 是不是失效了" % real["total"])
        expected = (real["books"], real["pages"], real["total"], real["sm"], real["sd"])

        special = self._doc_numbers(
            self.SPECIAL,
            r"全库清单 \*\*(\d+) 本 / (\d+) 页 / (\d+) 行\*\*（`SM` (\d+)、`SD` (\d+)")
        library = self._doc_numbers(
            self.LIBRARY,
            r"特殊继电器/寄存器一览全库 \*\*(\d+) 本 / (\d+) 页 / (\d+) 行\*\*"
            r"（`SM` (\d+) / `SD` (\d+)")
        for name, got in (("special-devices.md", special), ("manual-library.md", library)):
            self.assertEqual(got, expected,
                             "%s 的清单统计是 %r，重算是 %r（本/页/行/SM/SD）"
                             % (name, got, expected))

    def test_fx5_and_the_rest_match(self):
        """FX5 那本多少行、iQ-R/iQ-L/MX 那批多少行——两个文件各写一处。"""
        real = self._recompute()
        fx5 = self._doc_numbers(
            self.SPECIAL,
            r"FX5 应用篇那本占 \*\*(\d+) 行\*\*（`SM` (\d+)、`SD` (\d+)")
        self.assertEqual(
            fx5, (real["fx5_rows"], real["fx5_sm"], real["fx5_sd"]),
            "special-devices.md 的 FX5 统计是 %r，重算是 %r"
            % (fx5, (real["fx5_rows"], real["fx5_sm"], real["fx5_sd"])))

        other = self._doc_numbers(self.SPECIAL, r"另外 \*\*(\d+) 行\*\*来自")
        self.assertEqual(other, (real["other"],),
                         "special-devices.md 写 iQ-R/iQ-L/MX 是 %d 行，重算是 %d 行"
                         % (other[0], real["other"]))

        split = self._doc_numbers(
            self.LIBRARY,
            r"FX5 应用篇 \*\*(\d+) 页 (\d+) 行\*\* = `fx5` (\d+) \+ `brief` (\d+)")
        self.assertEqual(
            split, (real["fx5_pages"], real["fx5_rows"], real["fx5_shape"], real["fx5_brief"]),
            "manual-library.md 写 FX5 应用篇 %r（页/行/fx5/brief），重算是 %r"
            % (split, (real["fx5_pages"], real["fx5_rows"], real["fx5_shape"], real["fx5_brief"])))
        rest = self._doc_numbers(
            self.LIBRARY, r"iQ-R/iQ-L/MX \*\*(\d+) 页 (\d+) 行\*\*\s*= `register` (\d+) \+ `brief` (\d+)")
        self.assertEqual(rest[1], real["other"],
                         "manual-library.md 写 iQ-R/iQ-L/MX %d 行，重算是 %d 行"
                         % (rest[1], real["other"]))
        self.assertEqual(rest[2] + rest[3], real["other"],
                         "文档里 `register` %d + `brief` %d 加不出 %d 行——两个分量自己就不一致"
                         % (rest[2], rest[3], real["other"]))

        shapes = self._doc_numbers(
            self.LIBRARY, r"`fx5` (\d+) / `register` (\d+) / `brief` (\d+)")
        self.assertEqual(shapes, (real["fx5_shape"], real["register"], real["brief"]),
                         "manual-library.md 写的三种 shape 是 %r，重算是 %r"
                         % (shapes, (real["fx5_shape"], real["register"], real["brief"])))

    def test_range_and_multi_code_counts_match(self):
        """区间行、一格并列多号——文档用它说明「按数值比、按 `、` 拆开比」。"""
        real = self._recompute()
        doc = self._doc_numbers(
            self.LIBRARY, r"区间 (\d+) 行、一格并列多号 (\d+) 行")
        self.assertEqual(doc, (real["ranges"], real["multi"]),
                         "manual-library.md 写 %r（区间/多号），重算是 %r"
                         % (doc, (real["ranges"], real["multi"])))

    def test_device_hit_counts_match(self):
        """两种写法各自命中多少行——文档拿这两个数论证「两次都要查」。"""
        cuo = self._cli_numbers(["--device", "出错代码"],
                                r"「出错代码」命中 (\d+) 行 / (\d+) 段")
        cuowu = self._cli_numbers(["--device", "错误代码"],
                                  r"「错误代码」命中 (\d+) 行 / (\d+) 段")
        doc = self._doc_numbers(
            self.SPECIAL,
            r"`出错代码` \*\*(\d+) 行 / (\d+) 段\*\*、`错误代码` \*\*(\d+) 行 / (\d+) 段\*\*")
        self.assertEqual(doc, cuo + cuowu,
                         "special-devices.md 写 %r，实测 `出错代码` %r、`错误代码` %r"
                         % (doc, cuo, cuowu))

    def _variant_split(self):
        """直接查库重算「只用某一种写法的书」的本数与段数——**不信 CLI 输出**。

        1.152.30 之前这条用例只比「文档 vs CLI 输出」两方。而 CLI 把全库段数
        （4951）印在了「这 24 本」的位置上，文档照抄输出，判据拿输出当基准——
        **三方一起错，永远绿**。补上这一层：基准必须是独立算的。
        """
        only = {"错误代码": [0, 0], "出错代码": [0, 0]}
        both = 0
        for book in self._catalogs():
            con = book._db("F")
            if con is None:
                continue
            try:
                a = con.execute(
                    "select count(*) from TBL_FIND where FND_TEXT like '%错误代码%'"
                ).fetchone()[0]
                b = con.execute(
                    "select count(*) from TBL_FIND where FND_TEXT like '%出错代码%'"
                ).fetchone()[0]
            finally:
                book.close()
            if a and b:
                both += 1
            elif a:
                only["错误代码"][0] += 1
                only["错误代码"][1] += a
            elif b:
                only["出错代码"][0] += 1
                only["出错代码"][1] += b
        return only, both

    def test_search_zero_hit_counts_match(self):
        """`--search` 零命中的本数与段数——「只搜一个词等于只看半库」的量化依据。

        **三方对账**：文档、CLI 输出、独立重算。少任何一方都会让「实现错了、文档
        照抄」这种情况一路绿到底（1.152.30 就是这么发生的）。
        """
        cuo = self._cli_numbers(["--search", "出错代码"],
                                r"另有 (\d+) 本手册.*?合计 (\d+) 段")
        cuowu = self._cli_numbers(["--search", "错误代码"],
                                  r"另有 (\d+) 本手册.*?合计 (\d+) 段")
        doc_cuo = self._doc_numbers(
            self.SPECIAL,
            r"在本机 (\d+) 本手册里\s*\*\*零命中\*\*（它们只用「错误代码」，"
            r"这 \d+ 本合计 \*\*(\d+) 段\*\*）")
        doc_cuowu = self._doc_numbers(
            self.SPECIAL,
            r"`--search 错误代码`\s*又有 (\d+) 本\s*零命中"
            r"（这 \d+ 本合计 \*\*(\d+) 段\*\*")
        self.assertEqual(doc_cuo, cuo, "「出错代码」零命中：文档 %r，实测 %r" % (doc_cuo, cuo))
        self.assertEqual(doc_cuowu, cuowu,
                         "「错误代码」零命中：文档 %r，实测 %r" % (doc_cuowu, cuowu))
        # 第三层：CLI 输出必须与**独立重算**一致。这一层不依赖任何文档。
        only, both = self._variant_split()
        self.assertEqual(
            cuo, tuple(only["错误代码"]),
            "CLI 说「另有 %d 本合计 %d 段」，直接查库是 %r——"
            "**全库段数被印在了「这批书」的位置上**？"
            % (cuo[0], cuo[1], tuple(only["错误代码"])))
        self.assertEqual(
            cuowu, tuple(only["出错代码"]),
            "CLI 说「另有 %d 本合计 %d 段」，直接查库是 %r"
            % (cuowu[0], cuowu[1], tuple(only["出错代码"])))
        self.assertGreater(both, 0, "一本「两种都用」的都没有——口径变了？")

    def test_variant_counts_match(self):
        """`出错`/`错误` 的三个数：**61 个编号 / 59 个只差一词 / 60 对**。

        三个数都真，但**不是一个口径**：

        | 数 | 是什么 |
        |---|---|
        | 61 | 两种写法的清单里都出现过的**编号**（含 `SM953`/`SM959` 那种主语都换了的） |
        | 59 | 其中名称**只差这一个词**的编号 |
        | 60 | `--variant-candidates` 数的**名称对**——一个编号在两套 `shape` 里各算一对 |

        1.149.0 之前文档写「61 个编号只差这一个词」，把三个数揉成了一个。这里三个都钉住：
        谁想改其中一个，得同时解释另外两个。
        """
        names_cuo, names_cuowu = {}, {}
        by_key = {}
        for book in self._catalogs():
            for row in book.devices():
                name = row["name"] or ""
                if "出错" in name:
                    names_cuo.setdefault(row["code"], set()).add(name)
                if "错误" in name:
                    names_cuowu.setdefault(row["code"], set()).add(name)
                by_key.setdefault((row.get("shape"), row["code"]), {}).setdefault(
                    name, set()).add(book.key)

        both = sorted(set(names_cuo) & set(names_cuowu))
        pairs = 0
        only_word = set()
        for (_shape, code), names in by_key.items():
            items = sorted(names.items())
            for i in range(len(items)):
                for k in range(i + 1, len(items)):
                    name_a, books_a = items[i]
                    name_b, books_b = items[k]
                    if books_a == books_b:      # 同一本手册印两种写法，不是跨手册证据
                        continue
                    if self.mi._single_substitution(name_a, name_b) == ("出错", "错误"):
                        pairs += 1
                        only_word.add(code)

        self.assertGreaterEqual(len(both), 50, "只找到 %d 个两种写法都有的编号" % len(both))
        doc = self._doc_numbers(
            self.SPECIAL,
            r"\*\*(\d+) 个编号两种写法都出现，其中 (\d+) 个只差这一个词\*\*"
            r"（`--variant-candidates` 的名称层\s*报 \*\*(\d+) 对\*\*")
        self.assertEqual(doc, (len(both), len(only_word), pairs),
                         "special-devices.md 写 %r（编号/只差一词/名称对），实测 %r"
                         % (doc, (len(both), len(only_word), pairs)))


class CollisionCountTests(unittest.TestCase):
    """「同一编号 ≠ 同一个东西」这组数：**1917 / 422 / 117**。

    ## 为什么要管

    `manual-index-notes.md` 拿这组数论证「`SM1616` 在 iQ-R 是『在线模块更换有效
    标志』、在 iQ-L 是『轴1BUSY』」——**同一个编号在不同系列里是两件事**。这是
    `--device` 那句「注意」提示的依据，写在文档里却零判据。

    1.152.31 复核时发现原来写的是 **97**，而今天无论按哪个口径都算不出 97：

    | 口径 | 结果 |
    |---|---|
    | `_same_thing()` 判假（**代码实际在用的**） | **117** |
    | 两个集合都不相交 | 186 |
    | 集合都不相交 + `details` 过滤空串 | 227 |

    97 是 1.149.0 记的。那一版自己给 `devices()` 加了 `brief` 形状（行数 4531 →
    5517），口径跟着变过——**旧数不能当尺子**。

    ## 判据只认 `_same_thing`

    文档原文说「按『两个集合不相交』判」，但代码里 `--device` 的「注意」提示用的是
    `_same_thing()`（字符二元组重合率取最大值）。**文档描述与实现不符**，这版一并
    改正——判据按实现算，不按文档的说法算。
    """

    ROOT = Path(__file__).resolve().parents[1]
    NOTES = ROOT / "references" / "manual-index-notes.md"

    CLAIM = re.compile(
        r"本机 (\d+) 个 SM/SD 编号里 \*\*(\d+) 个有 ≥2 种名称\*\*，其中 \*\*(\d+) 个\*\*")

    @staticmethod
    def _fields(rows):
        """复刻 `manual_index._fields`——`details` 收空串、`contents` 滤掉图与短串。"""
        info = {"details": set(), "contents": set()}
        for row in rows:
            info["details"].add(row.get("detail") or "")
            content = (row.get("content") or "").strip()
            if content and content != "[图]" and len(content) >= 4:
                info["contents"].add(content)
        return info

    @classmethod
    def _facts(cls):
        """从手册现场算；本机没装手册返回 `None`。"""
        if not MANUAL_ROOT:
            return None
        by_code = {}
        for cat in manual_index.catalogs():
            book = (cat.meta or {}).get("manual") or cat.key
            try:
                for row in cat.devices() or []:
                    by_code.setdefault(row["code"], []).append(
                        {**row, "manual": book})
            finally:
                cat.close()
        if not by_code:
            return None
        multi = 0
        alien = 0
        for rows in by_code.values():
            by_name = {}
            for row in rows:
                by_name.setdefault(row["name"], []).append(row)
            # `multi` **不要求跨手册**：一本里一个编号格挂几行不同名称，也算
            # 「有 ≥2 种名称」。422 就是按这个口径数的。
            if len(by_name) >= 2:
                multi += 1
            # `alien` 才要求**跨手册**——一本里同一个编号格挂几行不同功能
            # （`SM6300` 那一格三行）不是「两种写法」，不该报撞号。
            if len({r["manual"] for r in rows}) < 2:
                continue
            if len(by_name) < 2:
                continue
            base = max(by_name.items(), key=lambda kv: len(kv[1]))[0]
            ref = cls._fields(by_name[base])
            for name, rs in by_name.items():
                if name == base:
                    continue
                if manual_index._same_thing(ref, cls._fields(rs)) is False:
                    alien += 1
                    break
        return {"codes": len(by_code), "multi": multi, "alien": alien}

    def test_counts_derive_from_the_library(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreaterEqual(facts["codes"], 1000, facts)
        self.assertLessEqual(facts["multi"], facts["codes"], facts)
        self.assertLessEqual(facts["alien"], facts["multi"], facts)
        self.assertGreater(facts["alien"], 0,
                           "一个撞号都没数到——`_same_thing` 或 `devices()` 变了？%r"
                           % (facts,))

    def test_statement_agrees(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        text = self.NOTES.read_text(encoding="utf-8")
        found = self.CLAIM.search(text)
        self.assertIsNotNone(
            found, "manual-index-notes.md 里找不到这组数（句子改写了？请同步改正则）")
        got = tuple(int(g) for g in found.groups())
        want = (facts["codes"], facts["multi"], facts["alien"])
        self.assertEqual(got, want,
                         "写 %r（编号/≥2 种名称/不像同一件事），实际 %r" % (got, want))


if __name__ == "__main__":
    unittest.main(verbosity=2)
