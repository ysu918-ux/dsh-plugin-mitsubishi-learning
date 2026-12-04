#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线解析：`.gx3` 容器、XML、指令表、POU 对齐、扫描脚本。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_parsers.py`。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class OfflineXmlScanTests(unittest.TestCase):
    """`scan_instructions.py --xml-dir` 的离线路径：只读临时目录，不碰 MCP/DLL。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "scan_instructions.py"
        spec = importlib.util.spec_from_file_location("_scan_offline", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    FILLED = (
        '<project><types><pous><pou name="ProgPou"><body><ld><bodyMLD>'
        '<instruction step="0" content="LD SM8000" />'
        '<instruction step="2" content="MOV D0 D2" />'
        '<instruction step="4" content="END" />'
        '</bodyMLD></ld></body></pou></pous></types></project>'
    )
    EMPTY = (
        '<project><types><pous><pou name="ProgPou"><body><ld>'
        '<bodyMLD />'
        '</ld></body></pou></pous></types></project>'
    )

    def _make(self, tmp: Path) -> Path:
        (tmp / "good.xml").write_text(self.FILLED, encoding="utf-16")
        (tmp / "bad.xml").write_text(self.EMPTY, encoding="utf-16")
        return tmp

    def _rows(self, tmp: Path) -> dict:
        """跑离线解析并吞掉脚本自己打到 stderr 的进度行。"""
        with redirect_stderr(io.StringIO()):
            rows = self.mod.rows_from_xml(self._make(tmp))
        return {r["name"]: r for r in rows}

    def test_builds_rows_from_xml(self):
        with tempfile.TemporaryDirectory() as raw:
            rows = self._rows(Path(raw))
        self.assertEqual(list(rows), ["bad", "good"])
        self.assertTrue(all(r["source"] == "xml" for r in rows.values()))

    def test_extracts_functional_instructions(self):
        with tempfile.TemporaryDirectory() as raw:
            rows = self._rows(Path(raw))
        self.assertEqual(rows["good"]["instructions"], ["MOV"])

    def test_devices_include_instruction_operands(self):
        # MOV D0 D2 的 D0/D2 在 XML 里是明文；MCP 的 LD 文本看不到
        with tempfile.TemporaryDirectory() as raw:
            rows = self._rows(Path(raw))
        self.assertEqual(rows["good"]["devices"], {"D": 2, "SM": 1})

    def test_unconverted_project_is_marked_failed(self):
        # 未转换工程：导出返回 0 但正文全空，离线扫描必须当失败
        with tempfile.TemporaryDirectory() as raw:
            rows = self._rows(Path(raw))
        self.assertFalse(rows["bad"]["ok"])
        self.assertIn("未转换", rows["bad"]["error"])

    def test_rungs_is_none_offline(self):
        # XML 是扁平指令表，没有梯级概念，不能编一个数字出来
        with tempfile.TemporaryDirectory() as raw:
            rows = self._rows(Path(raw))
        self.assertTrue(all(r["rungs"] is None for r in rows.values()))

    def test_empty_dir_returns_no_rows(self):
        with tempfile.TemporaryDirectory() as raw:
            with redirect_stderr(io.StringIO()):
                self.assertEqual(self.mod.rows_from_xml(Path(raw)), [])


class ScanScriptsTests(unittest.TestCase):
    """scan_library / scan_instructions / record_golden_multi 的核心函数。

    纯函数级测试：不调 MCP、不读真实工程、不写资料库。
    """

    @staticmethod
    def _load(name, path: Path):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]
        cls.ins = cls._load("scan_instructions_under_test", base / "scripts" / "scan_instructions.py")
        cls.lib = cls._load("scan_library_under_test", base / "scripts" / "scan_library.py")
        cls.rec = cls._load("record_golden_under_test", base / "tests" / "record_golden_multi.py")

    def _fake_library(self, td: str, body: bytes = b"A" * 100):
        root = Path(td) / "lib"
        (root / "甲组").mkdir(parents=True)
        gx3 = root / "甲组" / "工程A.gx3"
        gx3.write_bytes(body)
        index = Path(td) / "index.md"
        index.write_text(
            "# 索引\n\n## 二、工程清单\n\n"
            "| 工程 | 目录 | 程序数 | 大小 | SHA-256（前 12） |\n|---|---|---:|---:|---|\n"
            f"| 工程A | `甲组` | 2 | 0 KB | `{self.lib.sha256(gx3)[:12]}` |\n",
            encoding="utf-8",
        )
        return root, index, gx3

    def test_parse_index_extracts_project_rows(self):
        with tempfile.TemporaryDirectory() as td:
            _, index, _ = self._fake_library(td)
            rows = self.lib.parse_index(index.read_text(encoding="utf-8"))
            self.assertEqual(set(rows), {("工程A", "甲组")})
            self.assertEqual(rows[("工程A", "甲组")]["count"], 2)

    def test_check_reports_clean_index(self):
        with tempfile.TemporaryDirectory() as td:
            root, index, _ = self._fake_library(td)
            indexed = self.lib.parse_index(index.read_text(encoding="utf-8"))
            self.assertEqual(self.lib.diff_index(indexed, self.lib.snapshot(root)), [])

    def test_check_detects_content_change(self):
        with tempfile.TemporaryDirectory() as td:
            root, index, gx3 = self._fake_library(td)
            indexed = self.lib.parse_index(index.read_text(encoding="utf-8"))
            gx3.write_bytes(b"B" * 100)
            problems = self.lib.diff_index(indexed, self.lib.snapshot(root))
            self.assertEqual(len(problems), 1)
            self.assertIn("内容已变", problems[0])

    def test_check_detects_added_and_removed(self):
        with tempfile.TemporaryDirectory() as td:
            root, index, gx3 = self._fake_library(td)
            indexed = self.lib.parse_index(index.read_text(encoding="utf-8"))
            (root / "甲组" / "工程B.gx3").write_bytes(b"new")
            gx3.unlink()
            problems = self.lib.diff_index(indexed, self.lib.snapshot(root))
            joined = "\n".join(problems)
            self.assertIn("索引有、文件系统没有", joined)
            self.assertIn("新增未索引", joined)

    # ---- 通道降级（1.152.33）------------------------------------------
    #
    # 这一块守的是「`scan_library.py` 只剩 MCP 一条路」那个洞：MCP 缺件时 23 个
    # 工程全报 `缺件：python.exe`、退 3，而包里明明有离线容器通道。修法有两条
    # 半：① 有容器通道；② 降级时**必须留下 MCP 的失败原因**；③ `--channel mcp`
    # 不许偷偷降级。三条各一条用例，缺一条都会退回原样。

    def test_container_kind_reads_block_types(self):
        """容器看得见块类型，就不该把类型列退化成 `container`。"""
        self.assertEqual(self.lib.container_kind({"ld": 4, "end": 1}), "LD")
        self.assertEqual(self.lib.container_kind({"st": 2, "end": 1}), "ST")
        self.assertEqual(self.lib.container_kind({"ld": 1, "st": 1}), "LD+ST")
        # `end` 不是程序类型，不能让它变成 `END`；一个块都没有时不许瞎猜。
        self.assertEqual(self.lib.container_kind({"end": 1}), "?")
        self.assertEqual(self.lib.container_kind({}), "?")

    def test_auto_falls_back_and_keeps_the_mcp_error(self):
        """`auto` 降级要成，但 MCP 的失败原因必须留下来。"""
        with patch.object(self.lib, "read_programs_mcp",
                          return_value={"ok": False, "programs": [],
                                        "error": "缺件：python.exe"}), \
                patch.object(self.lib, "read_programs_container",
                             return_value={"ok": True,
                                           "programs": [{"id": "a", "kind": "LD"}],
                                           "unchanged": True, "error": None}):
            info = self.lib.read_programs(Path("x.gx3"), channel="auto")
        self.assertTrue(info["ok"])
        self.assertEqual(info["channel"], "container")
        # 这条是关键：降级如果连原因一起吞掉，下次就没人知道 MCP 坏了。
        self.assertEqual(info["mcp_error"], "缺件：python.exe")

    def test_channel_mcp_does_not_fall_back(self):
        """显式 `--channel mcp` 时不许降级——否则「只用 MCP」这句话是假的。"""
        with patch.object(self.lib, "read_programs_mcp",
                          return_value={"ok": False, "programs": [],
                                        "error": "缺件：python.exe"}), \
                patch.object(self.lib, "read_programs_container") as container:
            info = self.lib.read_programs(Path("x.gx3"), channel="mcp")
        self.assertFalse(info["ok"])
        self.assertEqual(info["channel"], "mcp")
        self.assertIsNone(info["mcp_error"])
        container.assert_not_called()

    def test_channel_container_never_touches_mcp(self):
        """`--channel container` 时一次 MCP 都不该调——那是「不碰 MCP」的全部含义。"""
        with patch.object(self.lib, "read_programs_mcp") as mcp, \
                patch.object(self.lib, "read_programs_container",
                             return_value={"ok": True, "programs": [],
                                           "unchanged": True, "error": None}):
            info = self.lib.read_programs(Path("x.gx3"), channel="container")
        self.assertEqual(info["channel"], "container")
        self.assertIsNone(info["mcp_error"])
        mcp.assert_not_called()

    # ---- 指令表的容器通道（1.152.33）----------------------------------
    #
    # 这两条守的是「两条通道口径必须对得上账」：`references/library-instructions.md`
    # 是 MCP 通道的历史产物，里面没有 `LD`/`MPS`/`ANB`/`END`，但有 `OUT`/`SET`/`RST`/
    # `FEND`，且 FB 调用记作 `FB`。容器要能替换它，就得按同一套规则过滤。

    def test_container_instruction_filter_matches_the_mcp_vocabulary(self):
        ins = self.ins.container_instruction_name
        # 触点、栈操作、指针：不进指令表
        for kind, mnemonic in (("lct", "LD"), ("lct", "AND"),
                               ("stack", "MPS"), ("stack", "ANB"),
                               ("pointer", "I")):
            with self.subTest(kind=kind, mnemonic=mnemonic):
                self.assertIsNone(ins({"kind": kind, "mnemonic": mnemonic}))
        # `END` 在容器里属于 `cl`，但 MCP 那条路径不收
        self.assertIsNone(ins({"kind": "cl", "mnemonic": "END"}))
        # 线圈与功能指令：收
        for mnemonic in ("OUT", "SET", "RST", "FEND", "MOV", "ZRST"):
            with self.subTest(mnemonic=mnemonic):
                self.assertEqual(ins({"kind": "cl", "mnemonic": mnemonic}), mnemonic)
        # 空助记符不许变成空字符串混进表里
        self.assertIsNone(ins({"kind": "cl", "mnemonic": ""}))
        self.assertIsNone(ins({"kind": "cl"}))

    def test_container_renames_fbcall_to_fb(self):
        """容器给 `FBCALL`，MCP 的 `parse_ld` 记作 `FB`——不改名两边永远对不上。"""
        self.assertEqual(
            self.ins.container_instruction_name({"kind": "cl", "mnemonic": "FBCALL"}),
            "FB")

    # ---- 生成页面的目录（1.152.34）------------------------------------
    #
    # `to_markdown` 从来没写过 `## 目录`。页面在 1.152.33 因为多了容器通道长到
    # 124 行，越过 `package_check` C7 的 100 行门槛——于是本页自己印的那句
    # 「资料库变动后重跑，不要手改本页」变成了一条**把包弄红的指令**：照做一次，
    # 自检就报 C7。修在生成器里，不修在页面上（页面是产物，改了下次重跑就没了）。

    @staticmethod
    def _fake_rows(per_project: int) -> list:
        """造 2 个工程的假行结构；`per_project` 条指令决定页面长度。"""
        return [{
            "path": f"组/工程{i}.gx3", "name": f"工程{i}", "dir": "组",
            "size": 100, "sha256": "0" * 64, "source": "container",
            "ok": True, "error": None,
            "programs": [{"id": "a", "kind": "LD"}], "rungs": None,
            "instructions": {f"INS{n:03d}" for n in range(per_project)},
            "fb_blocks": set(), "devices": {"X": 1},
        } for i in range(2)]

    def test_long_generated_page_gets_a_toc(self):
        """超阈值必须有目录；没超则不许插——两边用的是同一个数。"""
        long_md = self.ins.to_markdown(self._fake_rows(120), Path("D:/lib"))
        self.assertGreater(len(long_md.splitlines()), self.ins.TOC_THRESHOLD)
        self.assertIn("## 目录", long_md)

        short_md = self.ins.to_markdown(self._fake_rows(1), Path("D:/lib"))
        self.assertLessEqual(len(short_md.splitlines()), self.ins.TOC_THRESHOLD)
        self.assertNotIn("## 目录", short_md)

    def test_generated_toc_anchors_resolve(self):
        """目录链接要能被 `package_check` 自己的锚点规则解出来。

        生成器里的 `_anchor()` 是**有意重复实现**的（不让纯生成脚本去 import
        发布自检）。重复就会漂，所以这条拿 `package_check._heading_anchors`
        当裁判：链接解不出来，C2 会在真包上报「目录链接落不了地」。
        """
        base = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location(
            "_pkg_check_for_toc", base / "scripts" / "package_check.py")
        pkg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pkg)

        md = self.ins.to_markdown(self._fake_rows(120), Path("D:/lib"))
        anchors = pkg._heading_anchors(md)
        links = pkg.MD_LINK_ANCHOR_PATTERN.findall(md)
        self.assertTrue(links, md[:400])
        for link in links:
            self.assertIn(link, anchors, f"目录链接解不出锚点：{link}")

    def test_basic_contacts_and_coil(self):
        text = "R1  |--[X0]--+-[/X1]----(Y0)--"
        r = self.ins.parse_ld(text)
        self.assertEqual(r["rungs"], 1)
        self.assertEqual(r["instructions"], [])
        self.assertEqual(r["devices"], {"X": 2, "Y": 1})
        self.assertIs(r["end_present"], False)

    def test_function_instruction_excludes_operands(self):
        text = "R1  |----------[SM8000]-----------[ADPRW K1 HF K0 K8 X0 M0]-"
        r = self.ins.parse_ld(text)
        self.assertEqual(r["instructions"], ["ADPRW"])
        # X0 / M0 是 ADPRW 的操作数，不是触点，不计入 devices
        self.assertEqual(r["devices"], {"SM": 1})

    def test_fb_call_records_block_name(self):
        text = (
            "R1  [FB 三角函数  instancia 三角函数]\n"
            "        EN := --[SM8000]---(三角函数.EN)-\n"
            "        角度 := D0\n[END]"
        )
        r = self.ins.parse_ld(text)
        self.assertIn("FB", r["instructions"])
        self.assertEqual(r["fb_blocks"], ["三角函数"])
        self.assertEqual(r["devices"], {"SM": 1})
        self.assertIs(r["end_present"], True)

    def test_device_prefix_priority(self):
        self.assertEqual(self.ins.device_kind("SM8000"), "SM")
        self.assertEqual(self.ins.device_kind("SD100"), "SD")
        self.assertEqual(self.ins.device_kind("ZR100"), "ZR")
        self.assertEqual(self.ins.device_kind("S0"), "S")
        self.assertEqual(self.ins.device_kind("X1F"), "X")
        self.assertIsNone(self.ins.device_kind("ADPRW"))

    def test_rung_count(self):
        text = "R1  |--[X0]--(Y0)--\nR2  |--[X1]--(Y1)--\n[END]"
        self.assertEqual(self.ins.parse_ld(text)["rungs"], 2)

    def test_sha256_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.bin"
            p.write_bytes(b"mitsubishi")
            self.assertEqual(
                self.lib.sha256(p), hashlib.sha256(b"mitsubishi").hexdigest()
            )

    def test_read_programs_parses_listing(self):
        payload = {
            "ok": True,
            "text": "8a43c97c82d9e68d  LD  (x)\nabc123  LD  (y)",
            "integrity": {"unchanged": True},
        }
        proc = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(payload), stderr=""
        )
        with patch.object(self.lib.subprocess, "run", return_value=proc):
            r = self.lib.read_programs(Path("demo.gx3"))
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["programs"]), 2)
        self.assertEqual(r["programs"][0], {"id": "8a43c97c82d9e68d", "kind": "LD"})
        self.assertIs(r["unchanged"], True)

    # 下面两条测的是**解析 MCP 子进程输出**这件事，所以显式点名 `read_programs_mcp`。
    # 1.152.33 给 `read_programs` 加了降级（失败就转容器通道）之后，这两条如果还调
    # 它，就会在「MCP 失败」之后真的去读 `demo.gx3` 这个不存在的文件而报
    # `FileNotFoundError`——**用例测的东西没变，是入口名变了**。
    def test_read_programs_reports_cli_error(self):
        payload = {"ok": False, "error": "白名单拒绝：不允许该工具"}
        proc = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(payload), stderr=""
        )
        with patch.object(self.lib.subprocess, "run", return_value=proc):
            r = self.lib.read_programs_mcp(Path("demo.gx3"))
        self.assertFalse(r["ok"])
        self.assertIn("白名单", r["error"])

    def test_read_programs_handles_empty_output(self):
        proc = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="boom")
        with patch.object(self.lib.subprocess, "run", return_value=proc):
            r = self.lib.read_programs_mcp(Path("demo.gx3"))
        self.assertFalse(r["ok"])
        self.assertIn("无输出", r["error"])

    def test_golden_canonical_is_key_order_independent(self):
        data = {"b": 1, "a": [2, 3], "canonical_sha256": "x"}
        first = self.rec.canonical(data)
        second = self.rec.canonical(dict(reversed(list(data.items()))))
        self.assertEqual(first, second)
        self.assertNotIn("canonical_sha256", first)

    def test_two_parse_ld_implementations_agree(self):
        text = (
            "R1  |--[X0]--+-[/X1]----(Y0)--\n"
            "R2  |----[SM8000]----[ADPRW K1 HF K0 K8 X0 M0]-\n[END]"
        )
        a = self.ins.parse_ld(text)
        b = self.rec.parse_ld(text)
        for key in ("rungs", "end_present", "instructions", "devices"):
            with self.subTest(key=key):
                self.assertEqual(a[key], b[key])

    def test_mnemonic_not_eaten_by_device_regex(self):
        """`MC` 拼起来正好是「M 软元件 + 十六进制 C」，曾被设备正则静默吃掉。

        1.23.0 交叉验证发现：两个主控工程的反查表里只剩 `MCR`、没有 `MC`，
        于是有人问「哪个工程演示 MC 主控」会得到「没有」这个错误答案。
        同类拼法还有 `LD`(L+D)、`FB`(F+B)、`MEF`(M+EF)。
        """
        text = "R1  |----[X0]------[MC N0 M0]-\nR3  |-[MCR N0]-\n[END]"
        instructions = self.ins.parse_ld(text)["instructions"]
        self.assertIn("MC", instructions, "MC 又被设备正则吃掉了")
        self.assertIn("MCR", instructions)
        # 纯设备仍然不能被当成指令
        self.assertEqual(
            self.ins.parse_ld("R1 |--[X0]--(Y0)--")["instructions"], []
        )

    def test_two_parsers_agree_on_mnemonic_guard(self):
        """两份 parse_ld 实现必须对助记符守卫给出同样结果。"""
        text = "R1 |--[X0]--[MC N0 M0]--[MEF]--[LD X1]--(Y0)--\n[END]"
        self.assertEqual(self.ins.parse_ld(text)["instructions"],
                         self.rec.parse_ld(text)["instructions"])

    def test_mnemonic_guard_identical_in_both_parsers(self):
        """守卫集合两处必须一模一样，否则两份实现迟早分叉。"""
        self.assertEqual(set(self.ins.MNEMONIC_GUARD),
                         set(self.rec.MNEMONIC_GUARD))


class LdToInstructionsTests(unittest.TestCase):
    """ASCII 梯形图 → 指令序列的逆向。用 XML 真值校准过，不是凭感觉写的。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "ld_to_instructions.py"
        spec = importlib.util.spec_from_file_location("_ld2ins", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_simple_chain(self):
        rungs = self.mod.rungs_from_text("R1  |--[X0]--[/Y1]--(Y0)--\n[END]")
        self.assertEqual(rungs["rungs"][0]["instructions"],
                         ["LD X0", "ANI Y1", "OUT Y0"])
        self.assertTrue(rungs["rungs"][0]["supported"])

    def test_branch_or_comes_before_suffix_ands(self):
        """真值来自 `三菱练习1.gx3` 的 XML：支路 OR 先于主链后缀的 AND。"""
        text = (
            "R1  |--[X0]--+-[/X1]----[/Y2]-----(Y0)--\n"
            "    |--[Y0]--+\n"
            "    |--[X4]--+\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(
            rungs["rungs"][0]["instructions"],
            ["LD X0", "OR Y0", "OR X4", "ANI X1", "ANI Y2", "OUT Y0"],
        )

    def test_instruction_only_rung_gets_no_ld(self):
        """`|-[MCR N0]-` 在 XML 里就是一条 `MCR N0`，不补 LD。"""
        rungs = self.mod.rungs_from_text("R5 |-[MCR N0]-\n[END]")
        self.assertEqual(rungs["rungs"][0]["instructions"], ["MCR N0"])

    def test_and_with_negation_is_ani_not_andi(self):
        """`AND`+`I` 是 `ANI`（吃掉 D），不能靠字符串拼接。"""
        self.assertEqual(self.mod.mnemonic("AND", "I"), "ANI")
        self.assertEqual(self.mod.mnemonic("LD", "I"), "LDI")
        self.assertEqual(self.mod.mnemonic("OR", "I"), "ORI")
        self.assertEqual(self.mod.mnemonic("AND", "P"), "ANDP")

    def test_single_token_all_caps_is_instruction(self):
        """`[RETSTL ]` 只有一个 token，但它是 SFC 指令不是软元件。"""
        rungs = self.mod.rungs_from_text("R10 |-[RETSTL ]-\n[END]")
        self.assertEqual(rungs["rungs"][0]["instructions"], ["RETSTL"])

    def test_nested_branch_uses_stack_instructions(self):
        """两级嵌套支路用 MPS/MRD/MPP 重建。

        真值来自 `三菱运料系统.gx3` 的 R4：
        `LD M1 / MPS / ANI T0 / OUT Y0 / MPP / OUT T0 K100 / AND T0 / …`
        注意栈指令**不是每条支路都发**——`OUT T0 K100` 是纯输出、不改逻辑结果，
        夹在 `MPP` 之后可以不出栈。
        """
        text = (
            "R4  |---------[M1]---------+--------[/T0]-------------------(Y0)--\n"
            "                           +----[OUT T0 K100]-----\n"
            "                           +---------[T0]---------+--------[SET Y2]---\n"
            "                                                  +-[DHSCR K20000 K1 Y2]-\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][0]["supported"])
        self.assertEqual(
            rungs["rungs"][0]["instructions"],
            ["LD M1", "MPS", "ANI T0", "OUT Y0", "MPP", "OUT T0 K100",
             "AND T0", "SET Y2", "DHSCR K20000 K1 Y2"],
        )

    def test_label_contact_uses_ld_family(self):
        """标签 / 变量触点：`[FUN启动1]` → `LD FUN启动1`，`[/FUN停止1]` → `ANI`。

        样例来自 `三菱子程序调用-FUN.gx3` 的 `起保停` 函数体（标准自锁电路）。
        **这条没有该 POU 的直接真值**——`起保停` 在 XML 里 `<bodyMLD />` 是空的。
        依据是三条同类证据：全库 XML 有 12 处 `LD TRUE`（`LD` 接非软元件操作数合法）、
        `LDE<= 二元一次方程_1.X的平方加X的3 E3`（触点类指令接变量名无需转义）、
        以及 `[X0]`→`LD X0` 的 1:1 映射。语义上也自洽：启动 OR 自锁、串停止常闭、出线圈。
        """
        text = (
            "R1  |--[FUN启动1]-+-[/FUN停止1]----(FUN输出1)-\n"
            "    |--[FUN输出1]-+\n"
            "|"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][0]["supported"], rungs["rungs"][0]["reason"])
        self.assertEqual(rungs["rungs"][0]["instructions"],
                         ["LD FUN启动1", "OR FUN输出1", "ANI FUN停止1", "OUT FUN输出1"])

    def test_fb_pin_with_dot_is_not_a_contact(self):
        """带点的（`三角函数.EN`）是 FB 引脚，不能当标签触点。

        标签触点是「单 token、无点、非全大写助记符、非数字开头」。这条守卫
        卡在 `classify` 的最后一步，松一点就会把 FB 引脚吃成 `LD 三角函数.EN`。
        """
        self.assertIsNone(self.mod.classify("三角函数.EN"))
        self.assertIsNone(self.mod.classify("E3.14"))
        self.assertEqual(self.mod.classify("FUN启动1"), ("contact", ""))
        self.assertEqual(self.mod.classify("/FUN停止1"), ("contact", "I"))

    def test_deep_three_level_branch_matches_ground_truth(self):
        """三层分支点 + 支路跨行：`三菱简易投币机.gx3` 的 R4，19 条真值。

        这条同时压住三件事：① 第 2/3 层分支点的 `+` 物理上右偏 5 列（39/54 vs
        34/49），必须归位；② 同一支路跨两行（`OUT Y3` + `SET M0`），四行摊成
        两条支路；③ 栈指令只发给「改逻辑结果且后面还有支路」的那几条。
        """
        text = (
            "R4  |----[↑X4]-----+----[/T0]-----+-----[Y0]-----+-----(Y3)-----\n"
            "    |-----[Y3]-----+--------------+--------------+---[SET M0]---\n"
            "    |-----[Y4]-----+--------------+-----[Y1]-----+-----(Y4)-----\n"
            "    |-----[Y5]-----+--------------+--------------+---[SET M0]---\n"
            "    |                                  +-----[Y2]-----+-----(Y5)-----\n"
            "    |                                  +--------------+---[SET M0]---\n"
            "    |                                  +-[OUT T0 K50]-\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][0]["supported"], rungs["rungs"][0]["reason"])
        self.assertEqual(rungs["rungs"][0]["instructions"], [
            "LDP X4", "OR Y3", "OR Y4", "OR Y5", "ANI T0",
            "MPS", "AND Y0", "OUT Y3", "SET M0",
            "MRD", "AND Y1", "OUT Y4", "SET M0",
            "MRD", "AND Y2", "OUT Y5", "SET M0",
            "MPP", "OUT T0 K50",
        ])

    def test_block_group_uses_ld_orb_anb(self):
        """块组（`ANB`/`ORB`）：`三菱顺序喷泉比较.gx3` 的 R2，30 条真值。

        块组与 MPS 支路是**两套助记符**：块首用 `LD`、块内 `AND`、块间 `ORB`、
        整体 `ANB` 串到主链，输出取首行右边界之后。按 MPS 解会输出一串看着
        合理、实际全错的 `AND`/`MRD`（第一版就是这么错的）。
        """
        text = (
            "R2  |-----[↑X0]-----+-----[/X1]-----+------(M0)-----\n"
            "    |------[M0]-----+---------------+-----[/T0]-------[OUT T0 K250]-\n"
            "    |                                    +--[<= T0 K50]"
            "----------------------------------------------------------------------------------+------(Y0)-----\n"
            "    |                                    +--[> T0 K150]"
            "-------------------------------------[<= T0 K220]---------------------------------+\n"
            "    |                                    +---[> T0 K50]"
            "-------------------------------------[<= T0 K100]---------------------------------+------(Y1)-----\n"
            "    |                                    +--[> T0 K150]"
            "-------------------------------------[<= T0 K220]---------------------------------+\n"
            "    |                                    +---[> T0 K50]"
            "-------------------------------------[<= T0 K150]---------------------------------+------(Y2)-----\n"
            "    |                                    +--[> T0 K170]"
            "-------------------------------------[<= T0 K220]---------------------------------+\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][0]["supported"], rungs["rungs"][0]["reason"])
        self.assertEqual(rungs["rungs"][0]["instructions"], [
            "LDP X0", "OR M0", "ANI X1", "OUT M0",
            "MPS", "ANI T0", "OUT T0 K250",
            "MRD", "LD<= T0 K50", "LD> T0 K150", "AND<= T0 K220",
            "ORB", "ANB", "OUT Y0",
            "MRD", "LD> T0 K50", "AND<= T0 K100", "LD> T0 K150", "AND<= T0 K220",
            "ORB", "ANB", "OUT Y1",
            "MPP", "LD> T0 K50", "AND<= T0 K150", "LD> T0 K170", "AND<= T0 K220",
            "ORB", "ANB", "OUT Y2",
        ])

    def test_misaligned_plus_beyond_tolerance_is_unsupported(self):
        """偏位超过实测容差（5 列）时仍然报错，不硬猜。

        全库相邻分支点间距实测最小值是 15，所以容差取 5 不会并掉真分支点；
        但偏到 6 列以上就不是渲染偏移了，是两条互不相认的支路——这时每一列
        只有一行画 `+`，报「对齐方式认不出」。
        """
        text = (
            "R1  |--[X0]--+--[/X1]--(Y0)--\n"
            "                   +--[/X2]--(Y1)--\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertFalse(rungs["rungs"][0]["supported"])

    def test_branch_with_contact_and_instruction(self):
        """支路里「触点 + 指令」共用一个 AND 家族首触点。

        真值来自 `三菱运料系统.gx3` 的 R1 第六支路：`ANI X2 / SET Y3`。
        """
        text = (
            "R1  |--------[SM8002]-------+-----[ZRST Y0 Y100]----\n"
            "                            +---------[/X2]------------------[SET Y3]-------\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(rungs["rungs"][0]["instructions"],
                         ["LD SM8002", "ZRST Y0 Y100", "ANI X2", "SET Y3"])

    def test_all_contact_branches_get_mps_mrd_mpp(self):
        """三条支路都带触点时，栈指令是 MPS / MRD / MPP。

        真值来自 `三菱简易投币机.gx3` 的 R2。
        """
        text = (
            "R2  |----[/M0]----+----[↑X1]------[MOV K1 D0]-\n"
            "                  +----[↑X2]------[MOV K2 D0]-\n"
            "                  +----[↑X3]------[MOV K3 D0]-\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(
            rungs["rungs"][0]["instructions"],
            ["LDI M0", "MPS", "ANDP X1", "MOV K1 D0", "MRD", "ANDP X2",
             "MOV K2 D0", "MPP", "ANDP X3", "MOV K3 D0"],
        )

    def test_compare_contacts_use_and_family_prefix(self):
        """比较触点 `[>= D1 K2]` 在 XML 里是 `AND>= D1 K2`，不是裸指令。

        之前把它当"看不见的比较指令"，其实 ASCII 里一直有，是提取正则漏了。
        """
        text = (
            "R3  |--[SM8000]--+---[↑X0]-------[INC D1]--\n"
            "                 +-[>= D1 K2]-----------------------------[= D0 K1]---------------------------------(Y0)----\n"
            "                 +-[>= D1 K4]-----------------------------[= D0 K2]---------------------------------(Y1)----\n"
            "                 +-[>= D1 K6]-----------------------------[= D0 K3]---------------------------------(Y2)----\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(
            rungs["rungs"][0]["instructions"],
            ["LD SM8000", "MPS", "ANDP X0", "INC D1",
             "MRD", "AND>= D1 K2", "AND= D0 K1", "OUT Y0",
             "MRD", "AND>= D1 K4", "AND= D0 K2", "OUT Y1",
             "MPP", "AND>= D1 K6", "AND= D0 K3", "OUT Y2"],
        )

    def test_lone_plus_column_is_unsupported(self):
        """只有一行在那一列画 `+`（没有第二条支路），对齐认不出，不能硬解。

        注意：这一列**只有一行**画 `+`，跟「两行偏 2 列被容差归到同列」是
        两回事——后者归位后就是正常的两条支路。
        """
        text = (
            "R1  |--[X0]--+--[/X1]--(Y0)--\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertFalse(rungs["rungs"][0]["supported"])

    def test_parallel_instruction_blocks_put_main_first(self):
        """并联的**功能指令**块顺序与并联触点相反：主链那条先执行。

        真值来自 `高速计数器.gx3` 的 XML：`LD SM8000` 之后是 `MOV`（主链那条），
        再是三条支路指令。原来先发支路、后发主链，顺序正好反了。
        """
        text = (
            "R1  |----------[SM8000]---------+------[MOV input 输入值]------\n"
            "                                +---[INT2FLT 输入值 输入值的浮点值]---\n"
            "                                +--[DEDIV 输入值的浮点值 E40 实际温度]-\n"
            "                                +-[DEDIV 输入值的浮点值 E400 实际电压]-\n"
            "|\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(
            rungs["rungs"][0]["instructions"],
            ["LD SM8000",
             "MOV input 输入值",
             "INT2FLT 输入值 输入值的浮点值",
             "DEDIV 输入值的浮点值 E40 实际温度",
             "DEDIV 输入值的浮点值 E400 实际电压"],
        )

    def test_lone_busbar_line_is_skipped_not_fatal(self):
        """末尾那根孤立竖线是母线，不是支路内容，不能因此丢掉整个梯级。"""
        text = (
            "R1  |--[X0]--+-[/X1]--(Y0)--\n"
            "    |--[Y0]--+\n"
            "|\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][0]["supported"])
        self.assertEqual(rungs["rungs"][0]["instructions"],
                         ["LD X0", "OR Y0", "ANI X1", "OUT Y0"])

    def test_parallel_coils_become_sequential_outs(self):
        """并联多个线圈 = 同一条件连续驱动。

        真值来自 `三菱子程序.gx3` 的 P1 体：`LD SM8013 / OUT Y2 / OUT Y3`。
        """
        text = (
            "R7  |-[SM8013]-+---(Y2)---\n"
            "               +---(Y3)---\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertEqual(rungs["rungs"][0]["instructions"],
                         ["LD SM8013", "OUT Y2", "OUT Y3"])

    def test_mixed_parallel_branch_reports_unsupported(self):
        """触点支路与功能指令支路混在同一个并联点，顺序规则未校准，必须报错。"""
        text = (
            "R1  |--[X0]--+--[/X1]--(Y0)--\n"
            "           +--[MOV K1 D0]--\n"
            "[END]"
        )
        rungs = self.mod.rungs_from_text(text)
        self.assertFalse(rungs["rungs"][0]["supported"])

    def test_full_sequence_matches_recorded_ground_truth(self):
        """`三菱练习1.gx3` 的 25 条指令序列（来自 XML 导出）必须逐条对上。"""
        text = (
            "R1  |--[X0]--+-[/X1]----[/X5]----[/X7]----[/Y2]-----(Y0)--\n"
            "    |--[Y0]--+\n"
            "    |--[X4]--+\n"
            "R2  |--[X2]--+-[/X3]----[/X5]----[/Y3]-----(Y1)--\n"
            "    |--[Y1]--+\n"
            "    |--[X4]--+\n"
            "R3  |-[X10]--+-[/X6]-----(Y2)--\n"
            "    |--[Y2]--+\n"
            "R4  |-[X11]--+-[/X6]-----(Y3)--\n"
            "    |--[Y3]--+\n"
            "[END]"
        )
        expected = (
            "LD X0,OR Y0,OR X4,ANI X1,ANI X5,ANI X7,ANI Y2,OUT Y0,"
            "LD X2,OR Y1,OR X4,ANI X3,ANI X5,ANI Y3,OUT Y1,"
            "LD X10,OR Y2,ANI X6,OUT Y2,"
            "LD X11,OR Y3,ANI X6,OUT Y3,END"
        ).split(",")
        rungs = self.mod.rungs_from_text(text)
        self.assertTrue(rungs["rungs"][-1]["supported"])
        self.assertEqual(self.mod.flatten(rungs), expected)


class PouAlignmentTests(unittest.TestCase):
    """1.27.0：三个通道三种顺序，位置锚点不存在，只能按内容对齐。

    实测（`三菱子程序调用-FUN`）：XML 文件顺序 `起保停`/`三角函数`/`ProgPou`；
    `GetPOUNames` 顺序 `ProgPou`/`起保停`/`三角函数`；`listar_programas` 顺序
    `起保停`/`ProgPou`/`三角函数`。三者互不相同——所以这一组测试全部按内容构造，
    没有任何一条依赖下标相等。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_cross_validate", scripts / "cross_validate_channels.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    @staticmethod
    def program(program_id, sequence, text="", complete=True):
        return {"id": program_id, "text": text, "instructions": [],
                "rungs": "1/1" if complete else "0/1", "complete": complete,
                "undecoded": "(bloque" in text,
                "sequence": list(sequence), "reasons": {}}

    @staticmethod
    def pou(name, sequence, variables=(), empty=False):
        return {"name": name, "type": "function", "empty": empty,
                "variables": list(variables), "sequence": list(sequence)}

    def test_float_literal_is_shortened_to_ascii_precision(self):
        """ASCII 只渲染 6 位有效数字，XML 给 7 位——这是显示精度，不是通道差异。"""
        self.assertEqual(
            self.mod.normalize_instruction("DEDIV E3.141593 E180 每一度弧度值"),
            "DEDIV E3.14159 E180 每一度弧度值")

    def test_float_normalization_is_idempotent_on_ascii_side(self):
        text = "DEDIV E3.14159 E180 X"
        self.assertEqual(self.mod.normalize_instruction(text), text)

    def test_fb_pin_is_not_treated_as_float_literal(self):
        """`三角函数.EN` 里的点不是小数点，不能被浮点归一动到。"""
        self.assertEqual(self.mod.normalize_instruction("三角函数.EN"),
                         "三角函数.EN")

    def test_pous_are_split_by_body_with_names_and_variables(self):
        xml = (
            '<project><types><pous>'
            '<pou name="起保停" pouType="function"><interface>'
            '<variable name="FUN启动1" /><variable name="FUN停止1" />'
            '</interface><body><bodyMLD /></body></pou>'
            '<pou name="三角函数" pouType="function"><interface />'
            '<body><bodyMLD>'
            '<instruction step="0" content="LD SM8000" />'
            '<instruction step="8" content="DEDIV E3.141593 E180 弧度" />'
            '</bodyMLD></body></pou>'
            '<pou name="ProgPou" pouType="program"><interface />'
            '<body><bodyMLD>'
            '<instruction step="0" content="OUT Y0" />'
            '</bodyMLD></body></pou>'
            '</pous></types></project>'
        )
        pous = self.mod.parse_plcopen_pous(xml)
        self.assertEqual([p["name"] for p in pous],
                         ["起保停", "三角函数", "ProgPou"])
        self.assertEqual([p["type"] for p in pous],
                         ["function", "function", "program"])
        self.assertEqual([p["empty"] for p in pous], [True, False, False])
        self.assertEqual(pous[0]["variables"], ["FUN启动1", "FUN停止1"])
        self.assertEqual(len(pous[1]["instructions"]), 2)
        self.assertEqual(len(pous[2]["instructions"]), 1)

    def test_alignment_uses_content_not_position(self):
        """MCP 顺序与 XML 顺序故意相反：只有按内容才能对上名字。"""
        mcp = {"programs_detail": [
            self.program("aaa", ["LD SM8000", "DEDIV E3.14159 E180 弧度"]),
            self.program("bbb", ["LD X0", "OUT Y0"]),
        ]}
        xml = {"pous": [
            self.pou("ProgPou", ["LD X0", "OUT Y0"]),
            self.pou("三角函数", ["LD SM8000", "DEDIV E3.141593 E180 弧度"]),
        ]}
        alignment = self.mod.align_pous(mcp, xml)
        self.assertEqual(alignment["pairs"][0]["pou"], 1)
        self.assertEqual(alignment["pairs"][1]["pou"], 0)
        self.assertIn("指令序列相等", alignment["pairs"][0]["how"])
        self.assertEqual(alignment["unmatched_programs"], [])
        self.assertEqual(alignment["unmatched_pous"], [])

    def test_alignment_falls_back_to_interface_variable_names(self):
        """XML 正文丢了（`<bodyMLD />` 空）时，靠接口变量名定名。"""
        mcp = {"programs_detail": [
            self.program("aaa", [], text="R1 |--[FUN启动1]-+-[/FUN停止1]--(FUN输出1)-",
                         complete=False),
            self.program("bbb", ["LD X0", "OUT Y0"]),
        ]}
        xml = {"pous": [
            self.pou("起保停", [], variables=["FUN启动1", "FUN停止1", "FUN输出1"],
                     empty=True),
            self.pou("ProgPou", ["LD X0", "OUT Y0"]),
        ]}
        alignment = self.mod.align_pous(mcp, xml)
        self.assertEqual(alignment["pairs"][0]["pou"], 0)
        self.assertIn("接口变量名全部命中", alignment["pairs"][0]["how"])
        self.assertEqual(alignment["pairs"][1]["pou"], 1)

    def test_ambiguous_alignment_reports_unmatched_instead_of_guessing(self):
        """两个 POU 内容完全一样时不能挑一个——如实报「无法定名」。"""
        mcp = {"programs_detail": [self.program("aaa", ["LD X0", "OUT Y0"])]}
        xml = {"pous": [self.pou("甲", ["LD X0", "OUT Y0"]),
                        self.pou("乙", ["LD X0", "OUT Y0"])]}
        alignment = self.mod.align_pous(mcp, xml)
        self.assertEqual(alignment["pairs"], {})
        self.assertEqual(len(alignment["unmatched_programs"]), 1)
        self.assertEqual(len(alignment["unmatched_pous"]), 2)

    def test_partial_variable_match_is_not_enough(self):
        """接口变量只命中一半不认——宁可报无法定名，不猜。"""
        mcp = {"programs_detail": [
            self.program("aaa", [], text="[FUN启动1]", complete=False)]}
        xml = {"pous": [self.pou("起保停", [], variables=["FUN启动1", "FUN停止1"])]}
        alignment = self.mod.align_pous(mcp, xml)
        self.assertEqual(alignment["pairs"], {})

    def test_empty_pair_is_never_reported_as_agreeing(self):
        """MCP 逆向不出 + XML 正文为空 → 空对空，不能算「一致」。"""
        mcp = {"programs": 2, "rung_total": 2, "rung_supported": 1,
               "sequence_complete": False, "sequence": [],
               "programs_detail": [
                   self.program("aaa", [], text="[FUN启动1]-[FUN停止1]",
                                complete=False),
                   self.program("bbb", ["LD X0", "OUT Y0"]),
               ]}
        xml = {"pou_count": 2, "pous": [
            self.pou("起保停", [], variables=["FUN启动1", "FUN停止1"], empty=True),
            self.pou("ProgPou", ["LD X0", "OUT Y0"]),
        ]}
        result = self.mod.sequence_check(mcp, xml)
        marks = {item["name"]: item["ok"] for item in result["pous"]}
        self.assertIsNone(marks["起保停"])
        self.assertTrue(marks["ProgPou"])
        self.assertIsNone(result["sequence_ok"])

    def test_one_sided_content_is_not_reported_as_difference(self):
        """XML 丢了正文、MCP 有内容 → 是通道丢内容，不是序列不同。"""
        mcp = {"programs": 2, "rung_total": 2, "rung_supported": 2,
               "sequence_complete": True, "sequence": [],
               "programs_detail": [
                   self.program("aaa", ["LD FUN启动1", "OUT FUN输出1"],
                                text="[FUN启动1]--(FUN输出1)"),
                   self.program("bbb", ["LD X1", "OUT Y1"]),
               ]}
        xml = {"pou_count": 2, "pous": [
            self.pou("起保停", [], variables=["FUN启动1", "FUN输出1"], empty=True),
            self.pou("ProgPou", ["LD X1", "OUT Y1"]),
        ]}
        result = self.mod.sequence_check(mcp, xml)
        marks = {item["name"]: item["ok"] for item in result["pous"]}
        self.assertIsNone(marks["起保停"])
        self.assertIsNot(marks["起保停"], False)

    def test_fb_instance_call_is_not_reported_as_difference(self):
        """`三菱FB`/`三角函数` 的主程序就一个 FB 调用：MCP 一行、XML 十几条。

        差的是展开方式，不是逻辑。报「不同」等于诬告通道。
        """
        mcp = {"programs": 2, "rung_total": 2, "rung_supported": 2,
               "sequence_complete": True, "sequence": [],
               "programs_detail": [
                   self.program("aaa", ["LD SM8000", "FBCALL 三角函数"],
                                text="R1 |--[SM8000]--[FB 三角函数]--"),
                   self.program("bbb", ["LD X0", "OUT Y0"]),
               ]}
        xml = {"pou_count": 2, "pous": [
            self.pou("三角函数", ["LD X0", "OUT Y0"]),
            self.pou("ProgPou", ["LD SM8000", "FUNCALL 三角函数", "EN IN:BOOL",
                                 "角度 IN:REAL", "OUT EN"],
                     variables=["三角函数"]),
        ]}
        result = self.mod.sequence_check(mcp, xml)
        detail = {item["name"]: item for item in result["pous"]}
        self.assertIsNone(detail["ProgPou"]["ok"])
        self.assertFalse(detail["ProgPou"]["ok"] is False)
        self.assertIn("FB", detail["ProgPou"]["why"])

    def test_full_coverage_multi_pou_is_agreeing(self):
        """全部对上且逐条一致时，`sequence_ok` 必须是 True（工程级可比）。"""
        mcp = {"programs": 2, "rung_total": 2, "rung_supported": 2,
               "sequence_complete": True, "sequence": [],
               "programs_detail": [
                   self.program("aaa", ["LD X0", "OUT Y0"]),
                   self.program("bbb", ["LD X1", "OUT Y1"]),
               ]}
        xml = {"pou_count": 2, "pous": [
            self.pou("ProgPou", ["LD X1", "OUT Y1"]),
            self.pou("子程序", ["LD X0", "OUT Y0"]),
        ]}
        result = self.mod.sequence_check(mcp, xml)
        self.assertTrue(result["sequence_ok"])
        self.assertEqual(len(result["pous"]), 2)


class CrossValidateExitCodeTests(unittest.TestCase):
    """1.152.37：退出码要和「逐条到底比没比、比出了什么」对齐。

    `--sequence` 报出「1 个不同」时退出码仍是 `0`（`agreed` 只数功能指令集合），
    而 `scripts/README.md` 的 `4` 表写的是「两侧通道不一致」。**文档、输出、退出码
    三处说的不是一件事**——CI 只看退出码，拿到的是一个假通过。

    另一头也不能反过来：把「比不了」也判成 `4`，门禁会永久红；永久红的门禁
    等于没有门禁。所以「比成了一部分、那部分全一致、其余比不了」仍是 `0`，
    由输出里那行「另 M 个整体比不了」交代覆盖。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_cross_validate_exit", scripts / "cross_validate_channels.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    @staticmethod
    def row(ok=True, sequence_ok="missing"):
        out = {"ok": ok}
        if sequence_ok != "missing":
            out["sequence_ok"] = sequence_ok
        return out

    def test_sequence_difference_returns_four(self):
        """功能指令全一致、逐条不同 → 4。这就是那个假通过。"""
        rows = [self.row(True, True), self.row(True, False)]
        self.assertEqual(self.mod.exit_code(rows, True), 4)

    def test_all_incomparable_returns_four(self):
        """`--sequence` 一个都没比成：要的那件事没做到，不能算「做完了」。"""
        rows = [self.row(True, None), self.row(True, None)]
        self.assertEqual(self.mod.exit_code(rows, True), 4)

    def test_partial_comparison_that_agrees_returns_zero(self):
        rows = [self.row(True, True), self.row(True, None)]
        self.assertEqual(self.mod.exit_code(rows, True), 0)

    def test_without_sequence_the_old_behaviour_holds(self):
        """没加 `--sequence` 就没有逐条结论，不能拿它算账。"""
        rows = [self.row(True), self.row(True, False)]
        self.assertEqual(self.mod.exit_code(rows, False), 0)

    def test_read_failure_still_returns_four(self):
        self.assertEqual(self.mod.exit_code([self.row(False, None)], True), 4)
        self.assertEqual(self.mod.exit_code([self.row(False)], False), 4)

    def test_main_returns_four_when_a_sequence_differs(self):
        """端到端：`main()` 真的用了 `exit_code()`，不只是函数本身对。

        功能指令两边都是 `MOV`（集合一致），逐条第 2 条不同（`OUT Y0` vs
        `OUT Y1`）——这正是 1.152.37 之前退 0 的那种情形。
        """
        mcp = {"ok": True, "programs": 1, "rung_total": 1, "rung_supported": 1,
               "sequence_complete": True, "sequence": ["LD X0", "OUT Y0"],
               "reasons": {}, "functional": {"MOV"}, "devices": {},
               "all_bracket": set(), "programs_detail": [{
                   "id": "aaaa", "text": "[MOV K1 D0]", "undecoded": False,
                   "instructions": ["MOV K1 D0"], "rungs": "1/1",
                   "complete": True, "sequence": ["LD X0", "OUT Y0"],
                   "reasons": {}}]}
        xml = {"ok": True, "functional": {"MOV"}, "devices": {},
               "body_filled": None, "body_total": None, "pou_count": 1,
               "sequence": ["LD X0", "OUT Y1"],
               "pous": [{"name": "P", "type": "program", "empty": False,
                         "variables": [], "sequence": ["LD X0", "OUT Y1"]}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "sub").mkdir(parents=True)
            (root / "sub" / "demo.gx3").write_text("x", encoding="utf-8")
            xml_dir = Path(tmp) / "xml"
            xml_dir.mkdir()
            (xml_dir / "demo.xml").write_text("<project />", encoding="utf-8")
            argv = ["cross_validate_channels.py", "--xml-dir", str(xml_dir),
                    "--root", str(root), "--sequence"]
            out, err = io.StringIO(), io.StringIO()
            with patch.object(self.mod, "mcp_side", lambda *a, **k: mcp), \
                    patch.object(self.mod, "xml_side", lambda *a, **k: xml), \
                    patch.object(sys, "argv", argv), \
                    redirect_stdout(out), redirect_stderr(err):
                code = self.mod.main()
        self.assertEqual(code, 4, out.getvalue() + err.getvalue())
        self.assertIn("不同 1", out.getvalue())

    def test_read_failure_is_not_counted_as_a_difference(self):
        """「读不到」不是「两侧不一样」。

        1.152.37 实测：MCP 后端缺件（`gx3-mcp/.venv` 空了）时 23 个工程全读不到，
        汇总那行原来写「功能指令集合一致 0 ｜ **不一致 23**」——读者会以为两侧
        互相矛盾，其实是同一侧根本没打开。
        """
        row = self.mod.compare("demo", {"ok": False, "error": "缺件：python.exe"},
                               {"ok": True})
        self.assertFalse(row["ok"])
        self.assertTrue(row["read_failed"])
        self.assertIn("读取失败", row["verdict"])
        # 正常比对完的行不该带这个标记
        ok_row = self.mod.compare("demo", {"ok": True, "functional": {"MOV"},
                                          "devices": {}, "programs": 1},
                                  {"ok": True, "functional": {"MOV"}, "devices": {}})
        self.assertFalse(ok_row["read_failed"])

    def test_verdict_counts_the_normalised_set(self):
        """「N 种全一致」的 N 必须是**真正比过的**那 N 个。

        `LDP`/`ANDP` 归成一个 `P`，原来报的是归一前的原始名数——一句话里两个数
        （说的是 3，比的是 2），就是拿真话让人相信更大的范围。
        """
        mcp = {"ok": True, "functional": {"LDP", "ANDP", "MOV"},
               "devices": {}, "programs": 1}
        xml = {"ok": True, "functional": {"LDP", "MOV"}, "devices": {}}
        row = self.mod.compare("demo", mcp, xml)
        self.assertTrue(row["ok"])
        self.assertIn("功能指令 2 种全一致", row["verdict"])
        self.assertTrue(any("归一后" in note for note in row["notes"]))


class ReadProjectTests(unittest.TestCase):
    """1.30.0：双通道融合读取。

    两个通道各有盲区——MCP 缺 FB 体（含 `FUNCALL` 的程序整段渲染成占位符）、
    XML 缺函数正文（`起保停` 的 `<bodyMLD />` 是空的）。所以按 POU 合并，并
    逐 POU 标出来源。这一组全部用构造数据，不依赖真工程。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_read_project", scripts / "read_project.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    @staticmethod
    def program(program_id, sequence, text="", complete=True):
        return {"id": program_id, "text": text, "instructions": [],
                "rungs": "1/1" if complete else "0/1", "complete": complete,
                "undecoded": "(bloque" in text,
                "sequence": list(sequence), "reasons": {}}

    @staticmethod
    def pou(name, sequence, variables=(), empty=False, kind="function"):
        return {"name": name, "type": kind, "empty": empty,
                "variables": list(variables), "sequence": list(sequence)}

    def build(self, programs, pous):
        mcp = {"ok": True, "programs": len(programs), "programs_detail": programs,
               "sequence": [], "rung_total": 0, "rung_supported": 0,
               "sequence_complete": True, "reasons": {},
               "functional": set(), "devices": {}, "all_bracket": set()}
        xml = {"ok": True, "pous": pous, "pou_count": len(pous),
               "sequence": [], "functional": set(), "devices": {},
               "body_filled": None, "body_total": None}
        return mcp, xml

    def test_both_channels_agree(self):
        """两侧序列相同 → 双通道一致，这是唯一有交叉验证的来源。"""
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD X0", "OUT Y0"])],
            [self.pou("P", ["LD X0", "OUT Y0"])]))
        self.assertEqual(merged["pous"][0]["source"], self.mod.SOURCE_BOTH)

    def test_only_xml_when_mcp_undecoded(self):
        """MCP 整段未渲染时，XML 是唯一来源，必须照样输出。"""
        merged = self.mod.merge(*self.build(
            [self.program("aaa", [], text="(bloque 'funcs' sin decodificar)")],
            [self.pou("P", ["LD SM8000", "FBCALL F (F_1)", "END"])]))
        entry = next(e for e in merged["pous"] if e["name"] == "P")
        self.assertEqual(entry["source"], self.mod.SOURCE_XML)
        self.assertEqual(entry["instructions"],
                         ["LD SM8000", "FBCALL F (F_1)", "END"])

    def test_only_mcp_when_xml_body_empty(self):
        """XML 正文为空时 MCP 是唯一来源——不能因为 XML 空就丢掉整个 POU。"""
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD FUN启动1", "OUT FUN输出1"],
                          text="R1 |--[FUN启动1]--(FUN输出1)--")],
            [self.pou("起保停", [], variables=["FUN启动1", "FUN输出1"], empty=True)]))
        entry = next(e for e in merged["pous"] if e["name"] == "起保停")
        self.assertEqual(entry["source"], self.mod.SOURCE_MCP)
        self.assertEqual(entry["instructions"], ["LD FUN启动1", "OUT FUN输出1"])

    # -- 「这份指令表是谁的原文」（1.152.38）------------------------

    def test_merged_entry_records_which_side_the_list_came_from(self):
        """`merge()` 永远优先 XML，所以必须记下 `from`。

        原来只有 `source`（一致 / 仅 XML / 两侧不同…）。`两侧不同` 那种行
        （MCP 行数更多）屏幕上打印的仍是 XML 那一份，标签中性、行数只给数字，
        读者没法知道手里这份是长的还是短的。
        """
        # 靠接口变量名配成一对（一级锚点要求序列完全相等，这里故意不等）
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD V1", "OUT V2", "OUT Y1"],
                          text="R1 |--[V1]--(V2)--")],
            [self.pou("P", ["LD V1", "OUT V2"], variables=["V1", "V2"])]))
        entry = merged["pous"][0]
        self.assertEqual(entry["source"], self.mod.SOURCE_DIFF)
        self.assertEqual(entry["from"], "xml")
        self.assertEqual(entry["instructions"], ["LD V1", "OUT V2"])
        # 行数差要说出来，否则「为什么只有 2 条」得自己数
        self.assertTrue(any("MCP 比 XML 多 1 行" in n for n in entry["notes"]),
                        entry["notes"])

    def test_only_mcp_entry_says_the_list_came_from_mcp(self):
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD X0", "OUT Y0"])],
            [self.pou("P", [], empty=True)]))
        entry = merged["pous"][0]
        self.assertEqual(entry["from"], "mcp")

    def test_xml_more_note_says_complete_not_correct(self):
        """「以 XML 为准」的依据只有「行数更多」——那是观察，不是判决。

        标签是 1.30.0 定的、历史文档里都这么写，不改；但要在 `notes` 里补一句
        「更全 ≠ 更对」，免得读者以为多出来的那几行是 MCP 漏掉的**内容**。
        """
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD V1", "OUT V2"], text="R1 |--[V1]--(V2)--")],
            [self.pou("P", ["LD V1", "OUT V2", "OUT Y1"],
                      variables=["V1", "V2"])]))
        entry = merged["pous"][0]
        self.assertEqual(entry["source"], self.mod.SOURCE_XML_MORE)
        self.assertEqual(entry["from"], "xml")
        joined = " ".join(entry["notes"])
        self.assertIn("更全", joined)
        self.assertIn("不是「更对」", joined)

    def test_agreeing_entry_has_no_provenance_note(self):
        """两边一致时不必说「来自哪一侧」——那是废话，还会让人以为有问题。"""
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD X0", "OUT Y0"])],
            [self.pou("P", ["LD X0", "OUT Y0"])]))
        self.assertEqual(merged["pous"][0]["notes"], [])

    def test_pointer_labels_are_not_a_channel_gap(self):
        """只差指针标号时标「缺指针标号」，不能报「以 XML 为准」。

        `三菱子程序` 原本被报成「仅 XML 1 + 仅 MCP 1」——同一个 POU 输出两遍，
        因为 `align_pous` 的一级锚点没剔除 `P0`/`P1`。修好后是 1 个 POU。
        """
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["LD SM8013", "OUT Y1", "SRET"])],
            [self.pou("P", ["P0", "LD SM8013", "OUT Y1", "SRET"])]))
        entry = merged["pous"][0]
        self.assertEqual(entry["source"], self.mod.SOURCE_LABELS)
        # 展示的是 XML 原始序列（含标号），不是归一后的
        self.assertEqual(entry["instructions"][0], "P0")

    def test_float_precision_is_kept_in_display(self):
        """展示用原始值：`E3.141593` 不能被 `%.6g` 归一成 `E3.14159`。"""
        merged = self.mod.merge(*self.build(
            [self.program("aaa", ["DEDIV E3.14159 E180 R"])],
            [self.pou("P", ["DEDIV E3.141593 E180 R"])]))
        self.assertEqual(merged["pous"][0]["instructions"],
                         ["DEDIV E3.141593 E180 R"])

    def test_pin_lines_are_not_instructions(self):
        """`EN IN:BOOL` 是 FBCALL 的引脚，不是指令——不能算进「N 条」。"""
        self.assertTrue(self.mod._PIN_RE.match("EN IN:BOOL"))
        self.assertTrue(self.mod._PIN_RE.match("ENO OUT:BOOL"))
        self.assertTrue(self.mod._PIN_RE.match("输入X IN:REAL"))
        self.assertFalse(self.mod._PIN_RE.match("LD X0"))
        self.assertFalse(self.mod._PIN_RE.match("OUT Y0"))
        self.assertFalse(self.mod._PIN_RE.match("FBCALL F (F_1)"))


class Gx3ContainerTests(unittest.TestCase):
    """1.31.0：离线读 `.gx3` 容器（第三条通道）。

    `.gx3` 本身就是 ZIP，里面每个程序一个 SQLite 库（`{程序id}_LDDB.db` /
    `_MilDB.db`）。这条通道**不需要 GX Works3**，能读到 MCP 整段渲染不出来的
    程序。这一组全部用临时构造的容器，不依赖真工程。
    """

    PID = "60112a778927b369"

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_gx3_container", scripts / "gx3_container.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    # -- 打不开的包：要报「读不到」，不能崩、也不能说「干净」（1.102.3）----

    def test_width_prefix_restores_d_for_32bit_instructions(self):
        """32 位指令的 `D` 前缀：容器只存基础助记符，位宽在 `types` 的 `A32` 里。

        不补就会印出 `PLSY K7680 K0 K1`、`DRVI K-140800 …` 这种 FX5 上不存在的
        指令（手册 `text/24001.html` / `text/24007.html`：`PLSY`/`DRVI` 是 16 位，
        `DPLSY`/`DDRVI` 才是 32 位）。`K-140800` 落在 16 位范围外，只能是 `DDRVI`。
        """
        f = self.mod.with_width_prefix
        self.assertEqual(f("PLSY", ["A32", "Aea", "Aea"], "cl"), "DPLSY")
        self.assertEqual(f("MOV", ["A32", "A16"], "cl"), "DMOV")
        # 16 位指令不许加 D——加了就是把 `MOV D0 D2` 说成 32 位
        self.assertEqual(f("MOV", ["A16", "A16"], "cl"), "MOV")
        # 本身以 D 开头的（`DHCMOV`/`DSZR`）不许变成 `DDHCMOV`
        self.assertEqual(f("DHCMOV", ["A32"], "cl"), "DHCMOV")
        # 触点不加：32 位比较触点补成 `DLD=` 是错的
        self.assertEqual(f("LD=", ["A32", "A32"], "lct"), "LD=")
        # 非字母助记符（`+`、`=`）不碰
        self.assertEqual(f("+", ["A32"], "cl"), "+")

    def test_broken_zip_raises_container_error(self):
        """拷了一半的 `.gx3`：`BadZipFile` 必须变成 `ContainerError`。

        调用方只接 `ContainerError` / `OSError`，漏出 `BadZipFile` 就是抛栈；
        解释器退出码 1 又和「达阈值 1」撞车，CI 分不清是查出问题还是工具死了。
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.gx3"
            path.write_bytes(b"not a zip")
            with self.assertRaises(self.mod.ContainerError) as ctx:
                self.mod.Container(str(path))
        self.assertIn("不是有效的 .gx3", str(ctx.exception))

    def test_non_project_zip_is_rejected(self):
        """能解压 ≠ 是工程：任意 ZIP 改名成 `.gx3`，原来会被判成「0 条发现」。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake.gx3"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("readme.txt", "hello")
            with self.assertRaises(self.mod.ContainerError) as ctx:
                self.mod.Container(str(path))
        self.assertIn("不是 GX Works3 工程", str(ctx.exception))

    def test_param_only_zip_is_accepted(self):
        """只含 `.w3pa` 的包是真工程，不能被「像不像工程」的判据挡掉。

        判据放到最宽的原因就在这条：只认 `.db` 会把只含参数的合法工程判死。
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "param.gx3"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("aaaa.w3pa", "x")
            container = self.mod.Container(str(path))
            # 必须在 `with tempfile` 里面关掉：Windows 上文件还被 zip 占着时
            # 目录删不掉（`PermissionError: WinError 32`）。
            try:
                self.assertEqual(container.programs(), {})
            finally:
                container.close()

    def test_source_accepts_uppercase(self):
        """`--source MIL` / `LD` 是指令表侧的自然写法（指令表本来就全大写）。

        `choices=("mil", "ld")` 只做精确匹配，`MIL` 直接被拒——而「指令表」
        这个概念的英文缩写就是 MIL，全大写才是它平常的样子。
        """
        path = self.make([self.mil(["A", "X", "OUT", "Y"],
                                   ["op=cl{op=#:ct=a}"])])
        for value in ("mil", "MIL", "Mil", "ld", "LD"):
            with redirect_stdout(io.StringIO()):
                code = self.mod.main(["--project", str(path), "--source", value])
            self.assertEqual(code, 0, value)

    # -- 构造 ------------------------------------------------------

    @staticmethod
    def mil(tokens, statements, layout=("1", "27")):
        head = ":".join(["V1", str(len(layout))] + list(layout) + list(tokens))
        body = ":".join("mc{%s}" % s for s in statements)
        return head + ":ms{el=[" + body + "]}"

    @staticmethod
    def lct(lt, number, ct="a", vt="Abl"):
        return ("op=lct{op=#:lt=%s:ct=%s:as=[as{vt=%s}]}:as=[d{s=#:a=%s:vt=nn}]"
                % (lt, ct, vt, number))

    @staticmethod
    def cl(number, vt="Abl"):
        return ("op=cl{op=#:ct=a:as=[as{vt=%s}]}:as=[d{s=#:a=%s:vt=nn}]" % (vt, number))

    def make(self, mil_rows, label_rows=None, lddb_rows=None, config=None,
             comments=None, unit_config=None):
        """造一个最小 `.gx3`，返回路径。

        `config` 给了就写进 `Config.xml`（明文），用来验证 CPU 型号能离线读到。
        `comments` 是 `(DevCode, 编号, 位, 列号, 文本, DelFlag)` 列表，写进
        `_DC.db`（软元件注释）。
        `unit_config` 给了就写一个 `UnitConfig.dat`（**SQLite 库**），用来验证
        模块配置（完整 CPU 型号、IO 点数）能离线读到。
        """
        temp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, temp, True)
        path = Path(temp) / "demo.gx3"

        label_path = Path(temp) / "LabelData.db"
        con = sqlite3.connect(label_path)
        con.execute("create table LabelTbl (LabelID TEXT, LabelTypeID INTEGER)")
        con.execute("create table RowTbl (LabelID TEXT, RowID TEXT, RowNo TEXT,"
                    " VarType TEXT, BitCount TEXT, StateFlag TEXT, CheckerState TEXT)")
        con.execute("create table ColumnDataTbl (LabelID TEXT, RowID TEXT,"
                    " ColumnID TEXT, ColumnStrValue TEXT, ColumnIntValue TEXT)")
        for label_id, row_id, name in (label_rows or []):
            con.execute("insert into LabelTbl values (?,?)", (label_id, 5125))
            con.execute("insert into RowTbl values (?,?,?,?,?,?,?)",
                        (label_id, row_id, row_id, "1", "0", "0", "0"))
            con.execute("insert into ColumnDataTbl values (?,?,?,?,?)",
                        (label_id, row_id, "2", name, "0"))
        con.commit()
        con.close()

        mil_path = Path(temp) / "mil.db"
        con = sqlite3.connect(mil_path)
        con.execute("create table MIL (id TEXT, pos REAL, data TEXT, ConvTarget INTEGER)")
        for index, data in enumerate(mil_rows):
            con.execute("insert into MIL values (?,?,?,0)",
                        ("g%d" % index, 500000.0 * (index + 1), data))
        con.commit()
        con.close()

        ld_path = Path(temp) / "ld.db"
        con = sqlite3.connect(ld_path)
        con.execute("create table LadderBlocks (id TEXT, pos REAL, blocktype INTEGER,"
                    " data TEXT, rowsize INTEGER, translated INTEGER, ConvTarget INTEGER)")
        for index, (blocktype, data) in enumerate(lddb_rows or []):
            con.execute("insert into LadderBlocks values (?,?,?,?,1,1,0)",
                        ("g%d" % index, 500000.0 * (index + 1), blocktype, data))
        con.commit()
        con.close()

        dc_path = Path(temp) / "dc.db"
        con = sqlite3.connect(dc_path)
        con.execute("create table DEVICE_DATA (SEQ INTEGER PRIMARY KEY, DevCode INTEGER,"
                    " ExtCode INTEGER, ExtNo INTEGER, IsLocal INTEGER,"
                    " DevNoHigh INTEGER, DevNoLow INTEGER, BitNo INTEGER)")
        con.execute("create table COMMENT_DATA (SEQ INTEGER PRIMARY KEY,"
                    " DeviceSEQ INTEGER, CmtNo INTEGER, CmtData TEXT, DelFlag INTEGER)")
        for index, (code, number, bit, cmt_no, text, del_flag) in enumerate(comments or []):
            con.execute("insert into DEVICE_DATA values (?,?,0,0,0,0,?,?)",
                        (index + 1, code, number, bit))
            con.execute("insert into COMMENT_DATA values (?,?,?,?,?)",
                        (index + 1, index + 1, cmt_no, text, del_flag))
        con.commit()
        con.close()

        with zipfile.ZipFile(path, "w") as archive:
            archive.write(mil_path, "%s_MilDB.db" % self.PID)
            archive.write(ld_path, "%s_LDDB.db" % self.PID)
            archive.write(label_path, "LabelData.db")
            archive.write(dc_path, "deadbeef_DC.db")
            if config is not None:
                archive.writestr("Config.xml", config)
            if unit_config is not None:
                unit_path = Path(temp) / "UnitConfig.dat"
                self._write_unit_config(unit_path, unit_config)
                archive.write(unit_path, "UnitConfig.dat")
        return path

    @staticmethod
    def _write_unit_config(path, spec):
        """写一个最小 `UnitConfig.dat`（SQLite），只建 `unit_config()` 会读的表。"""
        con = sqlite3.connect(path)
        con.execute("create table UnitConfigInfo (UnitConfigID INTEGER, Name TEXT)")
        con.execute("insert into UnitConfigInfo values (1, ?)",
                    (spec.get("config_name", "FX5_CONFIGNAME"),))
        con.execute("create table Object (ObjectID INTEGER, ObjectName TEXT)")
        con.execute("insert into Object values (1, ?)", (spec.get("model"),))
        con.execute("create table PropertyProfile (ObjectID INTEGER, FormName TEXT,"
                    " CategoryName TEXT, NumOfIO INTEGER, UnitVersion TEXT,"
                    " VendorCode INTEGER, CommIFTypeID TEXT)")
        con.execute("insert into PropertyProfile values (1,?,?,?,?,?,?)", (
            spec.get("model"), spec.get("category"), spec.get("io_points"),
            spec.get("unit_version"), spec.get("vendor_code"),
            spec.get("comm_if")))
        con.execute("create table PropertyProfileFXV (ObjectID INTEGER,"
                    " SubSeriesName TEXT, NumOfInput INTEGER, NumOfOutput INTEGER,"
                    " CapacityOfDC5V INTEGER, CapacityOfDC24V INTEGER,"
                    " CapacityOfDC24V2 INTEGER)")
        con.execute("insert into PropertyProfileFXV values (1,?,?,?,?,?,?)", (
            spec.get("series"), spec.get("inputs"), spec.get("outputs"),
            spec.get("dc5v"), spec.get("dc24v"), spec.get("dc24v2")))
        con.execute("create table ParameterUnit (ObjectID INTEGER,"
                    " UnitType INTEGER, StartIO INTEGER, IOPoint INTEGER,"
                    " InputPoint INTEGER, OutputPoint INTEGER)")
        for unit in spec.get("units", []):
            con.execute("insert into ParameterUnit values (?,?,?,?,?,?)", (
                unit.get("object_id", 1), unit.get("type", 0),
                unit.get("start_io", 65535), unit.get("io_point", -1),
                unit.get("inputs", 0), unit.get("outputs", 0)))
        con.commit()
        con.close()

    def sequence(self, **kwargs):
        path = self.make(**kwargs)
        with self.mod.Container(path) as container:
            data = self.mod.describe_program(container, self.PID)
        return [item["text"] for item in data["blocks"][0]["instructions"]], data

    # -- 容器 ------------------------------------------------------

    def test_container_is_a_zip(self):
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])])
        self.assertTrue(zipfile.is_zipfile(path))

    def test_program_id_matches_entry_name(self):
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])])
        with self.mod.Container(path) as container:
            self.assertIn(self.PID, container.programs())

    # -- MIL 还原 --------------------------------------------------

    def test_lt_gives_ld_or_and(self):
        tokens = ["A", "M", "A", "M", "B", "M", "OUT", "M"]
        statements = [self.lct("l", 0), self.lct("o", 1),
                      self.lct("a", 2, ct="b"), self.cl(3)]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got, ["LD M0", "OR M1", "ANI M2", "OUT M3"])

    def test_negated_contact_uses_ani_not_and_i(self):
        tokens = ["B", "M", "OUT", "M"]
        statements = [self.lct("a", 0, ct="b"), self.cl(1)]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertIn("ANI M0", got)
        self.assertNotIn("ANDI M0", got)

    def test_compare_contact_combines_lt_and_operator(self):
        """`LE` + `lt=a` → `AND<=`；运算符在头部，LD/OR/AND 在 `lt` 里。"""
        tokens = ["LE", "T", "K_1", "OUT", "Y"]
        statements = [
            "op=lct{op=#:lt=a:ct=a:as=[as{vt=Abl}:as{vt=A16}]}"
            ":as=[d{s=#:a=0:vt=nn}:c{s=#:v=50:si=s}]",
            self.cl(0),
        ]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got[0], "AND<= T0 K50")

    def test_float_constant_comes_from_ieee754_hex(self):
        tokens = ["DIV", "E_2n", "E_2n", "M"]
        statements = [
            "op=cl{op=#:ct=a:as=[as{vt=Aea}:as{vt=Aea}:as{vt=Ar32}]}"
            ":as=[c{s=#:v=40490FDC}:c{s=#:v=43340000}:d{s=#:a=0:vt=nn}]",
        ]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got[0], "DIV E3.141593 E180 M0")

    def test_label_ref_resolves_to_variable_name(self):
        tokens = ["A", "_lid/111/1", "OUT", "_lid/111/2"]
        statements = [
            "op=lct{op=#:lt=l:ct=a:as=[as{vt=Abl}]}:as=[l{id=#}]",
            "op=cl{op=#:ct=a:as=[as{vt=Abl}]}:as=[l{id=#}]",
        ]
        got, _ = self.sequence(
            mil_rows=[self.mil(tokens, statements)],
            label_rows=[("111", "1", "启动"), ("111", "2", "输出")])
        self.assertEqual(got, ["LD 启动", "OUT 输出"])

    def test_stack_instruction_consumes_one_token(self):
        tokens = ["MPS", "A", "M", "OUT", "M"]
        statements = [
            "op=sct{op=#:ct=a}",
            self.lct("l", 0),
            self.cl(0),
        ]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got, ["MPS", "LD M0", "OUT M0"])

    def test_pointer_marker_is_not_an_instruction(self):
        tokens = ["Pointer", "P", "A", "SM", "OUT", "Y"]
        statements = [
            "op=m{op=#:as=[as{vt=p}]}:as=[d{s=#:a=0:vt=nn}]",
            self.lct("l", 8013),
            self.cl(0),
        ]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got[0], "P0")
        self.assertNotIn("Pointer", got[0])

    def test_fb_call_prologue_is_skipped_by_offset_search(self):
        """FB 调用块的平铺流前面多 `1:BOOL:NO`，靠「消费干净」自动定位。"""
        tokens = ["1", "BOOL", "NO", "A", "SM", "OUT", "_lid/111/1"]
        statements = [
            self.lct("l", 8000),
            "op=cl{op=#:ct=a:as=[as{vt=Abl}]}:as=[l{id=#}]",
        ]
        got, data = self.sequence(
            mil_rows=[self.mil(tokens, statements)],
            label_rows=[("111", "1", "EN")])
        self.assertEqual(got, ["LD SM8000", "OUT EN"])
        self.assertEqual(data["problems"], [])

    def test_comment_after_statement_is_skipped(self):
        """语句尾部挂 `<注释>:s`，不跳掉会把注释当助记符。"""
        tokens = ["A", "SM", "OUT", "Y", "比较置位", "s", "A", "SM"]
        statements = [self.lct("l", 8000), self.cl(0), self.lct("l", 8001)]
        got, data = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got, ["LD SM8000", "OUT Y0", "LD SM8001"])
        self.assertEqual(data["problems"], [])

    # -- 显示映射（1.32.0）-----------------------------------------

    def test_sfc_step_relay_displays_as_s(self):
        """容器写 `SfcS`，GX 显示 `S`：`SET SfcS0` 在 XML 侧是 `SET S0`。"""
        tokens = ["A", "M", "SET", "SfcS", "STL", "SfcS", "STLRET", "END"]
        statements = [self.lct("l", 0), self.cl(0), self.cl(0),
                      "op=cl{op=#:ct=a}", "op=cl{op=#:ct=a}"]
        got, data = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got, ["LD M0", "SET S0", "STL S0", "RETSTL", "END"])
        self.assertEqual(data["problems"], [])

    def test_retstl_is_not_written_as_stlret(self):
        """`STLRET` 是容器内部写法，GX 写 `RETSTL`（两个词顺序相反）。"""
        tokens = ["STLRET"]
        statements = ["op=cl{op=#:ct=a}"]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got, ["RETSTL"])
        self.assertNotIn("STLRET", got)

    def test_hex_constant_takes_marker_from_flat_stream(self):
        """网格只给十进制（`v=64005`），`H_` 前缀的 token 才是十六进制权威。"""
        tokens = ["MOV", "H_1", "K_1", "M"]
        statements = [
            "op=cl{op=#:ct=a:as=[as{vt=A16}:as{vt=A16}:as{vt=Abl}]}"
            ":as=[c{s=#:v=64005}:c{s=#:v=6}:d{s=#:a=0:vt=nn}]",
        ]
        got, _ = self.sequence(mil_rows=[self.mil(tokens, statements)])
        self.assertEqual(got[0], "MOV H0FA05 K6 M0")

    def test_x_and_y_addresses_are_hex_not_decimal(self):
        """容器存 `a=16`，GX 显示 `X10`；存 `a=256`，显示 `Y100`。"""
        self.assertEqual(self.mod.format_device("X", "16"), "X10")
        self.assertEqual(self.mod.format_device("Y", "256"), "Y100")
        # 十进制设备不做这个转换
        self.assertEqual(self.mod.format_device("M", "16"), "M16")
        self.assertEqual(self.mod.format_device("D", "256"), "D256")

    def test_ar32_is_integer_not_float(self):
        """`Ar32` 是 32 位整数，当浮点会把 `K1` 解成 `E1.401298e-45`。"""
        self.assertEqual(self.mod.decode_constant({"vt": "Ar32", "v": "1"}), "K1")
        self.assertEqual(self.mod.decode_constant({"vt": "Ar32", "v": "0"}), "K0")
        # 只有 `Aea` 走 IEEE754
        self.assertEqual(
            self.mod.decode_constant({"vt": "Aea", "v": "40490FDC"}), "E3.141593")

    # -- 零依赖元数据（1.32.0）-------------------------------------

    def test_cpu_type_comes_from_plaintext_config(self):
        """`Config.xml` 是明文，CPU 型号不用 32 位宿主 + DLL 也能读。"""
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            config='<?xml version="1.0"?><Config Unit="FX5U" UnitId="528" />')
        with self.mod.Container(path) as container:
            meta = container.meta()
        self.assertEqual(meta["unit"], "FX5U")
        self.assertEqual(meta["unit_id"], "528")

    def test_fb_call_name_comes_from_ladder_token_stream(self):
        """`funcs{fun=fun{dn=#:bd=#}}` 只有占位符，字面名在平铺流第一个 token。"""
        block = ("V1:1:1:三角函数:1:BOOL:NO:cb{fg=fg{dim=1x1:es=[e{s=ce{op=cl{op=#:ct=a}"
                 ":as=[as{vt=Abl}]}:args=[d{s=#:a=0:vt=nn}]}:pos=0,0}]}}"
                 ":funcs{fun=fun{dn=#:bd=#}}")
        path = self.make(mil_rows=[], lddb_rows=[(4, block)])
        with self.mod.Container(path) as container:
            self.assertEqual(container.fb_names(self.PID), ["三角函数"])

    # -- FB 调用块引脚（1.32.0）-------------------------------------

    #: 实测形状：`fbcs{fb=fb{dn=#:in=#:bd=#}:ig=[cbag,vag]:og=[cbag,vag]}`
    FBCS = (
        "V1:2:6:1:DEMO:_lid/111/1:1:_lid/222/-2:c:_lid/111/1:_lid/222/-2"
        ":a:SM:_lid/222/1:D:_lid/222/-3:a:_lid/111/1:_lid/222/-3"
        ":_lid/222/6:D:"
        "fbcs{fb=fb{dn=#:in=#:bd=#}:dim=13x3:"
        "ig=[cbag{l=l{id=#}:fg=fg{dim=6x1:es=["
        "e{s=ce{op=cl{op=#:ct=a:as=[as{vt=Abl}]}"
        ":args=[I{b=l{id=#}:m=l{id=#}}]}:pos=1,0}"
        ":e{s=ce{op=ct{op=#:ct=a:as=[as{vt=Abl}]}"
        ":args=[d{s=#:a=8000:vt=nn}]}:pos=0,0}]}}"
        ":vag{l=l{id=#}:v=d{s=#:a=0:vt=nn}}]:"
        "og=[cbag{l=l{id=#}:fg=fg{dim=6x1:es=["
        "e{s=ce{op=ct{op=#:ct=a:as=[as{vt=Abl}]}"
        ":args=[I{b=l{id=#}:m=l{id=#}}]}:pos=0,0}]}}"
        ":vag{l=l{id=#}:v=d{s=#:a=2:vt=nn}}]}"
    )

    FBCS_LABELS = [("111", "1", "演示_1"), ("222", "-2", "EN"),
                   ("222", "1", "输入X"), ("222", "5", "输入X"),
                   ("222", "-3", "ENO"), ("222", "6", "输出Y")]

    def test_fb_call_block_expands_pins_and_bindings(self):
        """`fbcs` 块：引脚电路 + 输入/输出绑定，方向不同不能写成同一种。"""
        path = self.make(mil_rows=[], label_rows=self.FBCS_LABELS,
                         lddb_rows=[(4, self.FBCS)])
        with self.mod.Container(path) as container:
            data = self.mod.describe_program(container, self.PID)
        block = data["blocks"][0]
        self.assertEqual(block["kind"], "fb_call")
        self.assertEqual(block["problems"], [])
        self.assertEqual([item["text"] for item in block["instructions"]], [
            "OUT 演示_1.EN",
            "LD SM8000",
            "MOV D0 演示_1.输入X",          # ig：值流进 FB
            "FBCALL DEMO (演示_1)",
            "LD 演示_1.ENO",
            "MOV 演示_1.输出Y D2",          # og：值流出 FB
        ])

    def test_fb_call_block_is_not_parsed_as_its_input_circuit(self):
        """`fbcs` 必须抢在 `fg{}` 之前判，否则会把输入引脚的电路当程序正文。"""
        path = self.make(mil_rows=[], label_rows=self.FBCS_LABELS,
                         lddb_rows=[(4, self.FBCS)])
        with self.mod.Container(path) as container:
            block = container.blocks(self.PID)[0]
        self.assertEqual(block["kind"], "fb_call")
        self.assertIsNotNone(block["fb"])
        self.assertEqual(len(block["fb"]["groups"]["ig"]), 2)
        self.assertEqual(len(block["fb"]["groups"]["og"]), 2)

    def test_float_marker_beats_declared_type(self):
        """`E_2n` 比 `vt` 权威：同一个 `Ar32` 既可能是整数也可能是实数比较。"""
        self.assertEqual(
            self.mod.decode_constant({"vt": "Ar32", "v": "40400000"}, "E_2n"), "E3")
        self.assertEqual(
            self.mod.decode_constant({"vt": "Ar32", "v": "1"}, "K_1"), "K1")

    def test_grid_compare_contact_takes_operator_from_head(self):
        """网格的头部直接是 `<=`（MIL 是 `LE`），比较触点要拼出 `LD<=`。"""
        block = ("V1:2:4:1:<=:_lid/111/1:_lid/222/5:E_2n:c:Y"
                 ":cb{fg=fg{dim=4x1:es=[e{s=ce{op=ct{op=#:ct=a"
                 ":as=[as{vt=Ar32}:as{vt=Ar32}]}"
                 ":args=[I{b=l{id=#}:m=l{id=#}}:c{s=#:v=40400000}]}:pos=0,0}"
                 ":e{s=ce{op=cl{op=#:ct=a:as=[as{vt=Abl}]}"
                 ":args=[d{s=#:a=0:vt=nn}]}:pos=3,0}]}}")
        path = self.make(mil_rows=[], label_rows=self.FBCS_LABELS,
                         lddb_rows=[(0, block)])
        with self.mod.Container(path) as container:
            data = self.mod.describe_program(container, self.PID)
        got = [item["text"] for item in data["blocks"][0]["instructions"]]
        self.assertEqual(got, ["LD<= 演示_1.输入X E3", "OUT Y0"])

    # -- 退化 ------------------------------------------------------

    def test_empty_mil_falls_back_to_ld_grid(self):
        grid = ("V1:0:cb{fg=fg{dim=1x1:es=[e{s=ce{op=cl{op=#:ct=a:as=[as{vt=Abl}]}"
                ":args=[d{s=#:a=0:vt=nn}]}:pos=0,0}]}}")
        path = self.make(mil_rows=[],
                         lddb_rows=[(0, grid), (5, "V1:0:cb{fg=fg{dim=-1x1}}")])
        with self.mod.Container(path) as container:
            data = self.mod.describe_program(container, self.PID)
        self.assertEqual(data["source"], "ld")
        self.assertIn("退回", data.get("fallback", ""))

    def test_integrity_is_reported_unchanged(self):
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])])
        before = self.mod.fingerprint(str(path))
        with self.mod.Container(path) as container:
            container.programs()
        self.assertEqual(before, self.mod.fingerprint(str(path)))

    # -- 软元件注释（1.34.0）---------------------------------------

    def test_container_reads_databases_from_memory(self):
        """1.75.0：内部库默认读进内存，不落盘。

        落盘路径要「写临时文件 → `sqlite3.connect` → 用完 `rmtree`」三次系统
        调用，23 个工程 129 个库实测占 `--all` 总耗时三成。改成
        `Connection.deserialize()` 之后 `_temp` 应该一直是 `None`。
        """
        if not self.mod._SQLITE_MEMORY_OK:
            self.skipTest("本机 sqlite3 没有 Connection.deserialize")
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(16, 0, 0, 7, "启动按钮", None)])
        with self.mod.Container(path) as container:
            self.assertEqual(container.comments(), {"X0": "启动按钮"})
            self.assertIsNone(container._temp, "内存库路径不该建临时目录")
            self.assertIsInstance(container._db_source("LabelData.db"), bytes)

    def test_container_falls_back_to_temp_file_without_deserialize(self):
        """老 Python 没有 `deserialize` 时退回临时文件：结果一样，目录要清掉。

        `_SQLITE_MEMORY_OK=False` 走的就是 1.74.0 的路径。留这条是因为**回退
        分支没人跑就等于没有**——它坏了不会有人发现，直到有人用 3.10。
        """
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(16, 0, 0, 7, "启动按钮", None)])
        original = self.mod._SQLITE_MEMORY_OK
        self.mod._SQLITE_MEMORY_OK = False
        self.addCleanup(setattr, self.mod, "_SQLITE_MEMORY_OK", original)

        container = self.mod.Container(path)
        temp = None
        try:
            self.assertEqual(container.comments(), {"X0": "启动按钮"})
            temp = container._temp
            self.assertIsNotNone(temp, "回退路径必须建临时目录")
        finally:
            container.close()
        self.assertFalse(Path(temp).exists(), "关闭后临时目录要删掉")

    def test_labels_accepts_database_bytes(self):
        """`Labels` 能直接吃库的字节，不要求先落盘成一个文件。"""
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            label_rows=[("1", "2", "启动按钮")])
        with self.mod.Container(path) as container:
            data = container._zip.read("LabelData.db")
        labels = self.mod.Labels(data)
        self.addCleanup(labels.close)
        self.assertEqual(labels.name_of("1", "2"), "启动按钮")

    def test_device_comments_are_read(self):
        """`_DC.db` 的 `DEVICE_DATA` + `COMMENT_DATA` 给出软元件注释。"""
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(16, 0, 0, 7, "启动按钮", None),
                      (17, 1, 0, 7, "电机1运行", None),
                      (2, 8002, 0, 7, "RUN后1次扫描ON", None)])
        with self.mod.Container(path) as container:
            comments = container.comments()
        self.assertEqual(comments["X0"], "启动按钮")
        self.assertEqual(comments["Y1"], "电机1运行")
        self.assertEqual(comments["SM8002"], "RUN后1次扫描ON")

    def test_unknown_device_code_is_not_guessed(self):
        """不认识的 `DevCode` 不猜，记进 `comment_unknown`。"""
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(999, 5, 0, 7, "猜不出来", None), (16, 0, 0, 7, "启动", None)])
        with self.mod.Container(path) as container:
            comments = container.comments()
            self.assertEqual(container.comment_unknown, {999})
        self.assertEqual(comments, {"X0": "启动"})

    def test_deleted_comment_is_skipped(self):
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(16, 0, 0, 7, "旧注释", 1), (16, 1, 0, 7, "新注释", None)])
        with self.mod.Container(path) as container:
            comments = container.comments()
        self.assertNotIn("X0", comments)
        self.assertEqual(comments["X1"], "新注释")

    def test_comment_column_seven_wins(self):
        """同一个软元件有多列注释时，取第 7 列（GX 默认显示的那列）。"""
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(16, 0, 0, 1, "第一列", None), (16, 0, 0, 7, "第七列", None)])
        with self.mod.Container(path) as container:
            self.assertEqual(container.comments()["X0"], "第七列")

    def test_bit_comment_gets_bit_suffix(self):
        path = self.make(
            [self.mil(["END"], ["op=cl{op=#:ct=a}"])],
            comments=[(33, 1400, 1, 7, "位注释", None)])
        with self.mod.Container(path) as container:
            self.assertEqual(container.comments()["SD1400.1"], "位注释")

    def test_report_appends_comment_to_instruction(self):
        """`LD SM8002` 后面挂 `; RUN后1次扫描ON`，可读性差别很大。"""
        tokens = ["A", "SM"]
        statements = [self.lct("l", 8002)]
        path = self.make([self.mil(tokens, statements)],
                         comments=[(2, 8002, 0, 7, "RUN后1次扫描ON", None)])
        with self.mod.Container(path) as container:
            data = self.mod.describe_program(container, self.PID)
            text = self.mod.report(container, self.PID,
                                   container.programs()[self.PID], data)
            plain = self.mod.report(container, self.PID,
                                    container.programs()[self.PID], data,
                                    show_comments=False)
        self.assertIn("; RUN后1次扫描ON", text)
        self.assertNotIn("RUN后1次扫描ON", plain)

    # -- 模块配置（1.37.0） ----------------------------------------

    FX5U = {
        "model": "FX5U-32MR/ES", "category": "可编程控制器CPU(FX5U)",
        "series": "FX5U", "io_points": 32, "inputs": 16, "outputs": 16,
        "unit_version": "1.3", "vendor_code": 17, "comm_if": "FXV_Series",
        "dc5v": 900, "dc24v": 400, "dc24v2": 480,
        "config_name": "FX5_CONFIGNAME",
        "units": [{"type": 147, "start_io": 65535, "io_point": 32,
                   "inputs": 16, "outputs": 16}],
    }

    def test_unit_config_reads_full_cpu_model(self):
        """`Config.xml` 只给系列 `FX5U`，`UnitConfig.dat` 给到订货号。"""
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])],
                         unit_config=self.FX5U)
        with self.mod.Container(path) as container:
            config = container.unit_config()
        self.assertEqual(config["model"], "FX5U-32MR/ES")
        self.assertEqual(config["category"], "可编程控制器CPU(FX5U)")
        self.assertEqual(config["io_points"], 32)
        self.assertEqual(config["inputs"], 16)
        self.assertEqual(config["outputs"], 16)
        self.assertEqual(config["unit_version"], "1.3")

    def test_unit_config_reads_power_capacity(self):
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])],
                         unit_config=self.FX5U)
        with self.mod.Container(path) as container:
            config = container.unit_config()
        self.assertEqual(config["capacity"],
                         {"dc5v": 900, "dc24v": 400, "dc24v2": 480})

    def test_unit_config_skips_empty_slots(self):
        """`ParameterUnit` 里 `UnitType=0` 是空槽位，不能算成单元。"""
        spec = dict(self.FX5U)
        spec["units"] = [
            {"type": 147, "start_io": 65535, "io_point": 32,
             "inputs": 16, "outputs": 16},
            {"type": 0, "io_point": -1},
            {"type": 0, "io_point": -1},
        ]
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])],
                         unit_config=spec)
        with self.mod.Container(path) as container:
            config = container.unit_config()
        self.assertEqual(len(config["units"]), 1)

    def test_unit_config_absent_is_empty_not_error(self):
        path = self.make([self.mil(["END"], ["op=cl{op=#:ct=a}"])])
        with self.mod.Container(path) as container:
            config = container.unit_config()
        self.assertIsNone(config["model"])
        self.assertEqual(config["units"], [])

    def test_format_unit_config_renders_dash_for_unassigned_start_io(self):
        """CPU 本体的 `StartIO` 是 0xFFFF（未分配），不能打成 65535。"""
        text = self.mod.format_unit_config("x.gx3", self.FX5U)
        self.assertIn("FX5U-32MR/ES", text)
        self.assertIn("32 点（16 入 / 16 出）", text)
        self.assertNotIn("65535", text)
        self.assertIn("未验证", text)

    # -- 参数组（1.45.0）-------------------------------------------

    def make_param_zip(self, entries):
        """造一个只含 `.w3pa` 的最小容器，返回路径。"""
        import shutil
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        path = Path(temp) / "p.gx3"
        with zipfile.ZipFile(path, "w") as archive:
            for name, blob in entries:
                archive.writestr(name, blob)
        return path

    @staticmethod
    def param_record(rtype, body):
        return struct.pack("<II", 8 + len(body), rtype) + body

    def test_utf16_strings_reads_ascii_in_utf16(self):
        blob = "AnalogInput".encode("utf-16-le")
        self.assertEqual(self.mod.utf16_strings(b"\x00\x00" + blob), ["AnalogInput"])

    def test_utf16_strings_ignores_plain_ascii(self):
        """UTF-8 的 ASCII 串不是 UTF-16LE——`.w3pa` 里组名是 UTF-16，别混了。"""
        self.assertEqual(self.mod.utf16_strings(b"AnalogInput"), [])

    def test_count_param_records_walks_len_type_body(self):
        blob = (self.param_record(0x1bbd, b"\x01\x02\x03")
                + self.param_record(0x1bbe, b"\x04"))
        self.assertEqual(self.mod.count_param_records(blob), 2)

    def test_count_param_records_stops_on_bad_length(self):
        """长度越界就停，不硬往下切——切出来的条数是假的。"""
        blob = struct.pack("<II", 999, 1) + b"abc"
        self.assertEqual(self.mod.count_param_records(blob), 0)

    def test_param_groups_takes_name_from_content_not_filename(self):
        """文件名是随机哈希，组名只能从内容里取。"""
        body = b"\x00" * 4 + "AnalogInput".encode("utf-16-le")
        path = self.make_param_zip([("deadbeefdeadbeef.w3pa",
                                     self.param_record(0x1bbd, body))])
        with self.mod.Container(path) as container:
            groups = container.param_groups()
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["names"], ["AnalogInput"])
        self.assertEqual(groups[0]["records"], 1)
        self.assertEqual(groups[0]["size"], 8 + len(body))

    def test_param_groups_drops_device_like_strings(self):
        """串口参数正文里有 `M1000`/`D490`，那是软元件不是组名。"""
        body = (b"\x00" * 2 + "M1000".encode("utf-16-le") + b"\x00" * 2
                + "SerialCommMELSOFT".encode("utf-16-le"))
        path = self.make_param_zip([("aaa.w3pa", self.param_record(0x1, body))])
        with self.mod.Container(path) as container:
            groups = container.param_groups()
        self.assertEqual(groups[0]["names"], ["SerialCommMELSOFT"])

    def test_param_groups_keeps_every_name_in_a_file(self):
        """`FXCPU` 与 `EthernetPort` 同在一个文件里，两个都要留——挑一个会漏。"""
        body = ("FXCPU".encode("utf-16-le") + b"\x00" * 2
                + "EthernetPort".encode("utf-16-le"))
        path = self.make_param_zip([("bbb.w3pa", self.param_record(0x1, body))])
        with self.mod.Container(path) as container:
            groups = container.param_groups()
        self.assertEqual(groups[0]["names"], ["FXCPU", "EthernetPort"])

    def test_param_groups_reports_unnamed_entries(self):
        """没有组名的条目不编名字，如实返回空列表。"""
        path = self.make_param_zip([("ccc.w3pa", self.param_record(0x1, b"\x01\x02"))])
        with self.mod.Container(path) as container:
            groups = container.param_groups()
        self.assertEqual(groups[0]["names"], [])

    # -- 参数值解析（1.46.0）---------------------------------------

    @staticmethod
    def param_body(value, width=1, slots=None):
        """按实测布局造一条 body：`ver|flags|宽度|值` + 4 组 `ff*4|索引|长度|值`。"""
        body = struct.pack("<III", 1, 1, width) + value.to_bytes(width, "little")
        for index, slot in (slots or {1: 1, 2: 0, 3: 0, 4: 0}).items():
            body += b"\xff\xff\xff\xff" + struct.pack("<II", index, 2)
            body += slot.to_bytes(2, "little")
        return body

    def test_parse_param_records_reads_scalar_and_slots(self):
        """标量值在 `body+0x0c`，后面跟 4 个索引槽——真实样本就是这个布局。"""
        blob = self.param_record(0x1bc1, self.param_body(1000, width=4))
        items = self.mod.parse_param_records(blob)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["node"], 0x1bc1)
        self.assertEqual(items[0]["value"], 1000)
        self.assertEqual(items[0]["width"], 4)
        self.assertEqual(items[0]["slots"], {1: 1, 2: 0, 3: 0, 4: 0})

    def test_parse_param_records_reads_one_byte_value(self):
        blob = self.param_record(0x1bbd, self.param_body(1, width=1))
        items = self.mod.parse_param_records(blob)
        self.assertEqual(items[0]["value"], 1)
        self.assertEqual(items[0]["width"], 1)

    def test_parse_param_records_keeps_group_record_string(self):
        """组记录（`NID_AnalogInput`）带一个 UTF-16 字符串域，要能取出来。

        它的第 4 个 `u32` 是元素个数不是参数值，所以按列表记录处理（`value=None`）
        ——把 11 当「有个参数等于 11」报出去是错的。
        """
        name = "AnalogInput".encode("utf-16-le")
        body = (struct.pack("<III", 1, 1, 4) + (11).to_bytes(4, "little")
                + struct.pack("<III", 1, 2, len(name)) + name)
        items = self.mod.parse_param_records(self.param_record(0x1bbc, body))
        self.assertEqual(items[0]["layout"], "list")
        self.assertIsNone(items[0]["value"])
        self.assertEqual(items[0]["strings"], ["AnalogInput"])

    def test_parse_param_records_survives_short_body(self):
        """body 短于 12 字节时给 `value=None`，不能抛异常把整条通道带塌。"""
        items = self.mod.parse_param_records(self.param_record(0x1, b"\x01\x02\x03"))
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0]["value"])
        self.assertEqual(items[0]["slots"], {})

    def test_parse_param_records_stops_on_bad_length(self):
        self.assertEqual(self.mod.parse_param_records(struct.pack("<II", 4, 1)), [])

    def test_param_groups_carries_items(self):
        path = self.make_param_zip([("ddd.w3pa", self.param_record(
            0x1bbd, self.param_body(1) + "AnalogInput".encode("utf-16-le")))])
        with self.mod.Container(path) as container:
            groups = container.param_groups()
        self.assertEqual(groups[0]["items"][0]["node"], 0x1bbd)
        self.assertEqual(groups[0]["items"][0]["value"], 1)

    # -- 数组记录（1.47.0）-----------------------------------------

    @staticmethod
    def param_array_body(values, flag=0x80000000, slots=True, sizes=None):
        """数组布局：`[ver][flags][宽度][元素数]` + N 个变长元素 + 可选索引槽。

        元素长 `12 + 值宽度`，`sizes` 不给时一律 4 字节。**同一条数组里每个元素
        的宽度可以不一样**——高速 IO 的勾选表就是这样（空格 4 字节、`○` 2 字节）。
        """
        widths = list(sizes) if sizes else [4] * len(values)
        body = struct.pack("<III", 1, 1, 4) + struct.pack("<I", len(values))
        for index, value in enumerate(values):
            width = widths[index]
            body += struct.pack("<III", 1, flag | index, width)
            body += int(value).to_bytes(width, "little")
        if slots:
            for slot_index in (1, 2, 3, 4):
                body += b"\xff\xff\xff\xff" + struct.pack("<II", slot_index, 2)
                body += (1 if slot_index == 1 else 0).to_bytes(2, "little")
        return body

    def test_parse_param_records_reads_array_elements(self):
        """元素头 12 字节：`[状态][0x80000000|序号][值宽度]`，值宽 4 时共 16 字节。"""
        blob = self.param_record(0x396d, self.param_array_body([9, 9, 9, 32]))
        item = self.mod.parse_param_records(blob)[0]
        self.assertEqual(item["layout"], "array")
        self.assertEqual(item["elements"], {0: 9, 1: 9, 2: 9, 3: 32})
        self.assertIsNone(item["value"])

    def test_parse_param_records_reads_variable_width_elements(self):
        """元素长度是 `12 + 值宽度`，**不是固定 16 字节**。

        1.73.0 之前按固定 16 字节步进，等于假设每个元素的值都占满 4 字节。实测
        高速 IO 的勾选表里空格存 4 字节、`○` 存 2 字节，于是按 16 字节走两步就
        错位，整条数组判不出来。
        """
        body = self.param_array_body([0x20, 0x25CB, 0x20, 0x41],
                                     sizes=[4, 2, 4, 1])
        item = self.mod.parse_param_records(self.param_record(0x396d, body))[0]
        self.assertEqual(item["layout"], "array")
        self.assertEqual(item["elements"],
                         {0: 0x20, 1: 0x25CB, 2: 0x20, 3: 0x41})

    def test_parse_param_records_reads_checked_checkbox_array(self):
        """**有勾选的勾选表必须能解出来**——这正是 1.72.0 丢掉的那一批。

        全空格的表元素都是 4 字节，按 16 字节步进照样对；一旦某个格子存了 `○`
        （2 字节），步进就错位，整条落进 `list` 被当成「（列表）」，值一个都读
        不到。于是满屏「（全空格）」看着像事实，其实是「解不开」。
        """
        body = self.param_array_body([0x20, 0x20, 0x25CB, 0x20],
                                     sizes=[4, 4, 2, 4])
        item = self.mod.parse_param_records(self.param_record(0x396d, body))[0]
        self.assertEqual(item["layout"], "array")
        self.assertEqual(item["elements"][2], 0x25CB)

    def test_parse_param_records_rejects_array_with_wrong_index(self):
        """索引字段不是 `0x80000000|k` 就不是数组，别把元素数当值报出去。"""
        body = self.param_array_body([9, 9], flag=0)
        item = self.mod.parse_param_records(self.param_record(0x1, body))[0]
        self.assertNotEqual(item["layout"], "array")
        self.assertEqual(item["elements"], {})

    def test_parse_param_records_marks_list_layout(self):
        """组/列表记录的元素是变长字符串，值字段其实是元素个数——不能当参数值。"""
        name = "AnalogOutput".encode("utf-16-le")
        body = (struct.pack("<III", 1, 1, 4) + struct.pack("<I", 12)
                + struct.pack("<III", 1, 2, len(name)) + name)
        item = self.mod.parse_param_records(self.param_record(0x1bbc, body))[0]
        self.assertEqual(item["layout"], "list")
        self.assertIsNone(item["value"])
        self.assertEqual(item["strings"], ["AnalogOutput"])

    def test_parse_param_records_array_keeps_slots(self):
        blob = self.param_record(0x396d, self.param_array_body([1, 2]))
        item = self.mod.parse_param_records(blob)[0]
        self.assertEqual(item["slots"], {1: 1, 2: 0, 3: 0, 4: 0})

    def test_parse_param_records_skips_string_scan_for_scalar_and_array(self):
        """标量与数组记录**不扫 UTF-16 串**——1.75.0 的性能改动，用断言钉住。

        实测全库 38934 条标量、6647 条数组，body 里一条串都没有；只有 2788 条
        `list` 里的 511 条有（18.3%）。给那 4.5 万条白扫一遍正则等于白烧一成
        耗时，但**不能因此改坏行为**：`strings` 字段仍在，标量/数组仍是空列表。

        这条断言只看「扫了几次」，不看快慢——秒数会随机器浮动，调用次数不会。
        """
        scanned = []
        original = self.mod.utf16_strings
        self.mod.utf16_strings = lambda data: (scanned.append(len(data)), [])[1]
        self.addCleanup(setattr, self.mod, "utf16_strings", original)

        self.mod.parse_param_records(
            self.param_record(0x1bc1, self.param_body(1000, width=4)))
        self.mod.parse_param_records(
            self.param_record(0x396d, self.param_array_body([1, 2])))
        self.assertEqual(scanned, [], "标量/数组不该扫串")

        name = "AnalogInput".encode("utf-16-le")
        body = (struct.pack("<III", 1, 1, 4) + struct.pack("<I", 11)
                + struct.pack("<III", 1, 2, len(name)) + name)
        self.mod.parse_param_records(self.param_record(0x1bbc, body))
        self.assertEqual(len(scanned), 1, "列表记录必须扫，组名就在里面")


if __name__ == "__main__":
    unittest.main(verbosity=2)
