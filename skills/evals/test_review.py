#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""静态审查与追踪：`review_program` / `trace_signal` / `diag_timeline` / 机型矩阵。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_review.py`。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class ReviewProgramTests(unittest.TestCase):
    """1.33.0：静态审查。

    检查函数只吃「指令文本列表」，所以不需要造容器——直接给指令就能测。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_review_program", scripts / "review_program.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def review(self, *texts, has_end_block=True, io_range=None, comments=None,
               analog=None, axes=None, interrupts=None, project_ei=False):
        instructions = [{"text": text} for text in texts]
        findings, xref = self.mod.review("p1", instructions, has_end_block,
                                         comments, io_range, analog, axes,
                                         interrupts, project_ei)
        return findings, xref

    def codes(self, *texts, has_end_block=True, io_range=None, analog=None):
        findings, _ = self.review(*texts, has_end_block=has_end_block,
                                  io_range=io_range, analog=analog)
        return [item["code"] for item in findings]

    def rows(self, *texts, comments=None, has_end_block=True):
        """造一份 `review_project` 形状的 rows，供清单/报告用。"""
        findings, xref = self.review(*texts, comments=comments,
                                     has_end_block=has_end_block)
        return [{
            "program": "p1", "instructions": len(texts), "source": "mil",
            "devices": self.mod.count_real_devices(xref),
            "findings": findings, "xref": xref,
        }]

    # -- JSON 通道（1.77.0）----------------------------------------

    def test_jsonable_carries_instruction_texts(self):
        """`--json` 必须给出**完整**指令表，按原顺序。

        补之前 `jsonable` 只有条数、`segments` 和 `xref`，而 `xref` 只索引「用过
        软元件」的指令——操作数全是常量/指针、或者没有操作数的指令一条都没有。
        实测全库 702 条里有 190 条（27%）取不到，缺的正好是骨架（`END`/`FEND`/
        `SRET`/`EI`/`MPS`/`CALL P0`/`PLSY K…`）。一个只读 `--json` 的消费方
        看不到定位指令，也看不到子程序边界。
        """
        rows = self.rows("LD X0", "MPS", "AND X1", "OUT Y0", "MPP",
                         "PLSY K7680 K-1536 K1", "END")
        data = self.mod.jsonable(rows)[0]
        self.assertEqual(data["texts"],
                         ["LD X0", "MPS", "AND X1", "OUT Y0", "MPP",
                          "PLSY K7680 K-1536 K1", "END"])
        # 这几条在 `xref` 里根本不存在——正是补 `texts` 的理由
        for text in ("MPS", "MPP", "PLSY K7680 K-1536 K1", "END"):
            self.assertNotIn(text, {u["text"] for items in data["xref"].values()
                                    for u in items})
            self.assertIn(text, data["texts"])

    def test_jsonable_device_count_matches_real_point_rule(self):
        """`devices`（计数）与 `xref`（映射）**故意不等**，差的就是只做复位/范围的端点。

        `RST Y0 Y100` 里的 `Y100` 不是真实点位，所以不计入 `devices`；但 `xref`
        是全量映射，仍然列它（`role` 标成「范围」）。两个字段各自都对，放在一起
        却不相等——不写清就是陷阱。这条断言把关系钉住：以后谁改了「真实点位」
        的口径，这里会红。
        """
        rows = self.rows("LD X0", "RST Y0 Y100", "OUT Y0")
        data = self.mod.jsonable(rows)[0]
        self.assertIn("Y100", data["xref"], "xref 是全量，端点也要在")
        real = sum(1 for items in data["xref"].values()
                   if not all(item["role"] in ("复位", "范围") for item in items))
        self.assertEqual(data["devices"], real)
        self.assertNotEqual(data["devices"], len(data["xref"]))

    def test_jsonable_is_plain_data(self):
        """`--json` 的输出必须能直接 `json.dumps`——不能把 `Xref` 对象漏出去。"""
        rows = self.rows("LD X0", "OUT Y0")
        data = self.mod.jsonable(rows)
        json.dumps(data, ensure_ascii=False)
        self.assertIsInstance(data[0]["texts"], list)
        self.assertIsInstance(data[0]["xref"], dict)

    # -- 双线圈 ----------------------------------------------------

    def test_double_coil_is_reported_with_both_positions(self):
        findings, _ = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R02"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("Y0", hit[0]["message"])
        self.assertEqual(hit[0]["evidence"], ["第 2 条 OUT Y0", "第 4 条 OUT Y0"])

    def test_double_coil_is_warning_not_error(self):
        """双线圈能编译、能下载、也能运行，只是输出以最下面的线圈为准。"""
        findings, _ = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        self.assertNotIn("error", [item["level"] for item in findings])

    def test_repeated_set_goes_to_r03_not_r02(self):
        """全是 SET 的重复置位归 R03；R02 只管含 OUT 的。

        1.64.0 起 R03 只在**两条梯级条件一字不差**时报（抄重的硬证据），
        所以夹具要用同一个条件写两遍。
        """
        codes = self.codes("LD X0", "SET M0", "LD X0", "SET M0")
        self.assertIn("R03", codes)
        self.assertNotIn("R02", codes)

    def test_parallel_set_with_different_conditions_is_not_r03(self):
        """不同条件下的多处置位是**并联置位**，不是抄重——全库 4 条实测全是这种。"""
        codes = self.codes("LD X0", "SET M0", "LD X1", "SET M0")
        self.assertNotIn("R03", codes)

    def test_sfc_step_relays_are_not_double_coils(self):
        """SFC 里 `SET S0` 多次是正常结构（由 STL/RETSTL 负责复位）。"""
        codes = self.codes("LD M0", "SET S0", "STL S0", "LD M1", "SET S0", "RETSTL")
        self.assertNotIn("R02", codes)
        self.assertNotIn("R03", codes)
        self.assertNotIn("R04", codes)

    # -- SET / RST -------------------------------------------------

    def test_set_without_reset_is_reported(self):
        findings, _ = self.review("LD X0", "SET M0")
        hit = [item for item in findings if item["code"] == "R04"]
        self.assertEqual(len(hit), 1)
        self.assertIn("M0", hit[0]["message"])

    def test_set_with_range_reset_is_not_reported(self):
        """`RST M0 M100` 是范围复位，算作 M0 有复位。"""
        codes = self.codes("RST M0 M100", "LD X0", "SET M0")
        self.assertNotIn("R04", codes)

    def test_set_inside_range_reset_is_not_reported(self):
        """`M1` 落在 `RST M0 M100` 的**中间**——它不在 `uses` 里，但确实被复位。

        这是 `R04` 在真实工程上误报的根因：`RST S1 S2` 只有两个端点会进
        `uses`，中间的软元件一个字都没有。只看 `uses` 等于只看端点。
        """
        codes = self.codes("LD SM8002", "RST M0 M100", "LD X0", "SET M1")
        self.assertNotIn("R04", codes)

    def test_set_outside_range_reset_is_still_reported(self):
        """`M200` 不在 `RST M0 M100` 里——不能因为「有范围复位」就一律不报。"""
        codes = self.codes("LD SM8002", "RST M0 M100", "LD X0", "SET M200")
        self.assertIn("R04", codes)

    def test_range_reset_does_not_cover_other_family(self):
        """`RST M0 M100` 不覆盖 `Y0`——族不同就不算。"""
        codes = self.codes("LD SM8002", "RST M0 M100", "LD X0", "SET Y0")
        self.assertIn("R04", codes)

    def test_out_and_set_on_same_device_is_reported(self):
        codes = self.codes("LD X0", "OUT Y0", "LD X1", "SET Y0")
        self.assertIn("R05", codes)

    def test_out_and_set_mixed_reports_only_r05(self):
        """`OUT` + `SET` 混用只报 R05，不连带 R02/R04。

        原来一条混用会报三条，其中两句在混用语境下都不成立：
        - R02 说「输出以**最下面**的线圈为准」——`SET` 不是线圈，这句话对
          `SET` 没有意义；
        - R04 说「只有 `SET` 没有 `RST`，停机路径要靠断电」——`OUT` 每周期
          就在重写这个位，它本身就是复位路径。
        这个是被变异测试抓出来的：合成夹具里三条各自都「对」，只有拿真实工程
        注入一次混用，才看见它们叠在一起说三遍。
        """
        codes = self.codes("LD X0", "OUT Y0", "LD X1", "SET Y0")
        self.assertIn("R05", codes)
        self.assertNotIn("R02", codes)
        self.assertNotIn("R04", codes)

    def test_out_and_set_mixed_says_which_order(self):
        """`SET` 在 `OUT` 之前/之后，后果不一样，不能一句话说死。

        `SET` 排在 `OUT` 之前 → 每次扫描到 `OUT` 都把置位清掉，`SET` 白写；
        排在之后 → 置位当周期有效，下一周期才被覆盖。原来一句「置位被下一梯级
        清掉」把两种都说死了，而「下一梯级」也不是准确说法（是下一次执行到
        那条 `OUT`）。
        """
        before = [f for f in self.review("LD X0", "SET M0", "LD X1", "OUT M0")[0]
                  if f["code"] == "R05"][0]
        self.assertIn("`SET` 排在 `OUT` 之前", before["message"])
        self.assertIn("实际不起作用", before["message"])
        after = [f for f in self.review("LD X0", "OUT M0", "LD X1", "SET M0")[0]
                 if f["code"] == "R05"][0]
        self.assertIn("`SET` 排在 `OUT` 之后", after["message"])
        self.assertIn("两次扫描之间", after["message"])

    def test_out_and_set_mixed_has_counter(self):
        """反证不能空着——`OUT` 恒不成立时 `SET` 是能保持的。"""
        hit = [f for f in self.review("LD X0", "SET M0", "LD X1", "OUT M0")[0]
               if f["code"] == "R05"][0]
        self.assertIn("恒不成立", hit["counter"])

    def test_double_coil_still_reported_with_two_real_coils(self):
        """两条 `OUT` 是真双线圈，R02 照报——抑制只针对「只有一个线圈」的混用。"""
        codes = self.codes("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        self.assertIn("R02", codes)

    def test_set_without_reset_reported_when_no_other_driver(self):
        """只有 `SET`、没有任何每周期重写的驱动，R04 照报。"""
        codes = self.codes("LD X0", "SET M0")
        self.assertIn("R04", codes)

    # -- 读写失衡 --------------------------------------------------

    def test_output_read_but_never_driven_is_an_error(self):
        """读了 Y0 却没有任何指令驱动它——真错误。"""
        findings, _ = self.review("LD Y0", "OUT M0")
        hit = [item for item in findings if item["code"] == "R06"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")

    def test_output_with_driver_is_fine(self):
        codes = self.codes("LD X0", "OUT Y0", "LD Y0", "OUT M0")
        self.assertNotIn("R06", codes)

    def test_undriven_contacts_are_aggregated_per_program(self):
        """逐设备各报一条会刷出成片噪声，必须按程序聚合成一条。"""
        findings, _ = self.review(
            "LD M0", "OUT Y0", "LD M1", "OUT Y1", "LD M2", "OUT Y2")
        hit = [item for item in findings if item["code"] == "R07"]
        self.assertEqual(len(hit), 1)
        self.assertIn("M0", hit[0]["message"])
        self.assertIn("M2", hit[0]["message"])
        self.assertEqual(hit[0]["level"], "info")

    def test_undriven_contacts_suppressed_in_sfc(self):
        """SFC 的转换条件常由 HMI/上位机置位，不报。"""
        codes = self.codes("LD M0", "SET S0", "STL S0", "LD X0", "OUT Y0")
        self.assertNotIn("R07", codes)

    # -- 触点识别 --------------------------------------------------

    def test_stack_instructions_are_not_contacts(self):
        """`ORB`/`ANB` 是栈指令，不是 `OR`/`AND` 触点。"""
        self.assertIsNone(self.mod.contact_device("ORB", ["M0"]))
        self.assertIsNone(self.mod.contact_device("ANB", ["M0"]))
        self.assertEqual(self.mod.contact_device("OR", ["M0"]), "M0")
        self.assertEqual(self.mod.contact_device("ANI", ["M0"]), "M0")

    def test_compare_contacts_are_contacts(self):
        self.assertEqual(self.mod.contact_device("LD<=", ["T0", "K50"]), "T0")
        self.assertEqual(self.mod.contact_device("AND>", ["D1", "K2"]), "D1")

    def test_input_devices_are_not_reported_as_undriven(self):
        """X 本来就只读（硬件写），不能报「读了没人写」。"""
        codes = self.codes("LD X0", "OUT Y0")
        self.assertNotIn("R06", codes)
        self.assertNotIn("R07", codes)

    # -- END -------------------------------------------------------

    def test_end_block_counts_as_end_even_without_end_instruction(self):
        """`END` 有时是 MIL 里的一条指令，有时只是一个空块——两条都要认。"""
        self.assertNotIn("R01", self.codes("LD X0", "OUT Y0", has_end_block=True))
        self.assertNotIn("R01", self.codes("LD X0", "OUT Y0", "END",
                                           has_end_block=False))

    def test_missing_end_is_reported(self):
        self.assertIn("R01", self.codes("LD X0", "OUT Y0", has_end_block=False))

    # -- 交叉引用 --------------------------------------------------

    def test_xref_marks_role_and_position(self):
        _, xref = self.review("LD X0", "OUT Y0", "RST Y0 Y100")
        self.assertEqual([item["role"] for item in xref.uses["X0"]], ["触点"])
        # RST 是复位，不是驱动——`OUT Y0` + `RST Y0` 是正常写法，不能算双线圈
        self.assertEqual([item["role"] for item in xref.uses["Y0"]], ["驱动", "复位"])
        # 范围终点只记「范围」，既不算触点也不算复位
        self.assertEqual([item["role"] for item in xref.uses["Y100"]], ["范围"])

    def test_exit_code_is_one_when_error_level_reached(self):
        findings, _ = self.review("LD Y0", "OUT M0")
        rows = [{"findings": findings}]
        self.assertTrue(self.mod._threshold_hit(rows, "error"))
        self.assertFalse(self.mod._threshold_hit(rows, "none"))

    # -- 注释可读性（1.34.0）---------------------------------------

    def test_finding_message_carries_device_comment(self):
        """`Y1 被 2 条指令驱动` 不如 `Y1（矿泉水指示灯）被 2 条指令驱动` 直观。"""
        instructions = [{"text": t} for t in ("LD X0", "OUT Y1", "LD X1", "OUT Y1")]
        findings, _ = self.mod.review("p1", instructions, True,
                                      {"Y1": "矿泉水指示灯", "X0": "投币口"})
        hit = [item for item in findings if item["code"] == "R02"][0]
        self.assertIn("Y1（矿泉水指示灯）", hit["message"])

    def test_finding_message_falls_back_without_comment(self):
        instructions = [{"text": t} for t in ("LD X0", "OUT Y1", "LD X1", "OUT Y1")]
        findings, _ = self.mod.review("p1", instructions, True, {})
        hit = [item for item in findings if item["code"] == "R02"][0]
        self.assertIn("Y1 被", hit["message"])
        self.assertNotIn("Y1（", hit["message"])

    # -- 子程序分区（1.35.0） --------------------------------------

    def test_pointer_label_starts_a_subroutine_segment(self):
        _, xref = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "LD X1", "OUT Y1", "SRET", "END")
        self.assertEqual([s["kind"] for s in xref.segments], ["main", "sub"])
        self.assertEqual(xref.segments[1]["label"], "P0")
        self.assertTrue(xref.segments[1]["terminated"])
        self.assertEqual(xref.segments[1]["ret_op"], "SRET")

    def test_no_fend_keeps_whole_program_as_main(self):
        _, xref = self.review("LD X0", "OUT Y0", "END")
        self.assertEqual([s["kind"] for s in xref.segments], ["main"])
        self.assertEqual(xref.fend_at, [])

    def test_call_with_defined_label_is_clean(self):
        codes = self.codes(
            "LD X0", "CALL P0", "FEND", "P 0", "OUT Y1", "SRET", "END")
        self.assertNotIn("R08", codes)

    def test_call_to_missing_label_is_error(self):
        findings, _ = self.review(
            "LD X0", "CALL P5", "FEND", "P 0", "OUT Y1", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R08"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("P5", hit[0]["message"])
        self.assertIn("P0", hit[0]["message"])

    def test_call_to_jump_label_before_fend_is_error(self):
        """FEND 之前的 P 是 CJ 的跳转标号，CALL 不能拿它当子程序。"""
        findings, _ = self.review(
            "LD X0", "P 0", "LD X1", "CALL P0", "FEND", "P 1", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R08"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("CJ", hit[0]["message"])

    def test_duplicate_pointer_label_is_error(self):
        findings, _ = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "SRET", "P 0", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R09"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("2 次", hit[0]["message"])

    def test_missing_sret_is_warning(self):
        findings, _ = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "OUT Y1", "END")
        hit = [item for item in findings if item["code"] == "R10"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("SRET", hit[0]["message"])

    def test_interrupt_segment_with_iret_is_clean(self):
        findings, xref = self.review(
            "LD X0", "FEND", "I 2", "LD SM8000", "RST Y3", "IRET", "END")
        self.assertEqual([s["kind"] for s in xref.segments], ["main", "isr"])
        self.assertNotIn("R10", [item["code"] for item in findings])

    def test_interrupt_segment_with_sret_is_wrong(self):
        findings, _ = self.review(
            "LD X0", "FEND", "I 2", "RST Y3", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R10"]
        self.assertEqual(len(hit), 1)
        self.assertIn("IRET", hit[0]["message"])

    def test_stray_code_after_fend_is_warning(self):
        findings, _ = self.review("LD X0", "FEND", "OUT Y1", "END")
        hit = [item for item in findings if item["code"] == "R11"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("永不执行", hit[0]["message"])

    def test_uncalled_subroutine_is_info(self):
        findings, _ = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "SRET", "P 1", "OUT Y2", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R12"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "info")
        self.assertIn("P1", hit[0]["message"])
        self.assertIn("Y2", hit[0]["message"])

    def test_uncalled_subroutine_names_the_dead_outputs(self):
        """R12 补上 R06 的漏报：死代码里的 OUT 看起来像「已驱动」。"""
        findings, _ = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "SRET", "P 1", "OUT Y2", "SRET", "END")
        self.assertNotIn("R06", [item["code"] for item in findings])
        hit = [item for item in findings if item["code"] == "R12"][0]
        self.assertIn("永不执行", hit["message"])

    def test_double_coil_across_subroutines_gets_scope_note(self):
        findings, _ = self.review(
            "LD X0", "CALL P0", "CALL P1", "FEND",
            "P 0", "OUT Y1", "SRET", "P 1", "OUT Y1", "SRET", "END")
        hit = [item for item in findings if item["code"] == "R02"]
        self.assertEqual(len(hit), 1)
        self.assertIn("互斥", hit[0]["message"])
        self.assertIn("P0", hit[0]["evidence"][0])
        self.assertIn("P1", hit[0]["evidence"][1])

    def test_simple_program_evidence_has_no_scope_prefix(self):
        findings, _ = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R02"][0]
        self.assertEqual(hit["evidence"], ["第 2 条 OUT Y0", "第 4 条 OUT Y0"])

    def test_mnemonic_field_wins_over_text(self):
        """`P 0` 的 text 是 `"P0"`（无空格），按文本切认不出标签。"""
        instructions = [
            {"mnemonic": "LD", "operands": ["X0"], "text": "LD X0"},
            {"mnemonic": "CALL", "operands": ["P0"], "text": "CALL P0"},
            {"mnemonic": "FEND", "operands": [], "text": "FEND"},
            {"mnemonic": "P", "operands": ["0"], "text": "P0"},
            {"mnemonic": "OUT", "operands": ["Y1"], "text": "OUT Y1"},
            {"mnemonic": "SRET", "operands": [], "text": "SRET"},
            {"mnemonic": "END", "operands": [], "text": "END"},
        ]
        findings, xref = self.mod.review("p1", instructions, True)
        self.assertEqual(xref.segments[1]["label"], "P0")
        self.assertNotIn("R08", [item["code"] for item in findings])

    def test_segment_summary_only_when_subroutines_exist(self):
        _, xref = self.review("LD X0", "OUT Y0", "END")
        self.assertEqual(self.mod.format_segments(xref), [])

    def test_segment_summary_marks_uncalled(self):
        _, xref = self.review(
            "LD X0", "CALL P0", "FEND", "P 0", "SRET", "P 1", "SRET", "END")
        text = "\n".join(self.mod.format_segments(xref))
        self.assertIn("P0✓", text)
        self.assertIn("P1×未调用", text)

    # -- 梯级结构（1.36.0） ----------------------------------------

    def test_split_rungs_starts_at_each_ld(self):
        _, xref = self.review(
            "LD X0", "AND X1", "OUT Y0", "LDI X2", "OUT Y1")
        self.assertEqual([r["count"] for r in xref.rungs], [3, 2])

    def test_split_rungs_covers_every_instruction(self):
        _, xref = self.review(
            "LD X0", "MPS", "AND X1", "OUT Y0", "MPP",
            "LD X2", "OUT Y1", "END")
        self.assertEqual(sum(r["count"] for r in xref.rungs), 8)
        self.assertEqual(xref.rungs[0]["start"], 0)
        self.assertEqual(xref.rungs[-1]["end"], 8)

    def test_balanced_stack_is_clean(self):
        codes = self.codes(
            "LD X0", "MPS", "AND X1", "OUT Y0", "MRD",
            "AND X2", "OUT Y1", "MPP", "AND X3", "OUT Y2")
        self.assertNotIn("R13", codes)

    def test_mrd_without_mps_is_error(self):
        findings, _ = self.review("LD X0", "MRD", "AND X1", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R13"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("空栈", hit[0]["message"])

    def test_mpp_without_mps_is_error(self):
        findings, _ = self.review("LD X0", "AND X1", "MPP", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R13"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")

    def test_unclosed_mps_is_warning(self):
        findings, _ = self.review("LD X0", "MPS", "AND X1", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R13"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("没被 MPP 闭合", hit[0]["message"])

    def test_stack_balance_is_per_rung_not_per_program(self):
        """MPS 在梯级 1、MPP 在梯级 2：两个梯级各错一次，不能按程序整体抵消。"""
        findings, _ = self.review(
            "LD X0", "MPS", "AND X1", "OUT Y0", "LD X2", "MPP", "OUT Y1")
        hit = [item for item in findings if item["code"] == "R13"]
        self.assertEqual(len(hit), 2)
        self.assertEqual({item["level"] for item in hit}, {"warn", "error"})

    def test_dangling_rung_is_warning(self):
        findings, _ = self.review("LD X0", "AND X1")
        hit = [item for item in findings if item["code"] == "R14"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("什么也不做", hit[0]["message"])

    def test_dangling_rung_before_end_is_still_reported(self):
        """**梯级末尾跟着 `END` 时也要报**。

        `split_rungs` 的最后一个梯级会把 `END` 包进去（`end` 到指令表末尾），
        于是「整条梯级只有触点」永远判不成立——实测这条判据在全库 23 个工程上
        **一次都报不出来**。原来那条测试用的是没有 `END` 的夹具，所以看不出这
        个问题：合成夹具缺了真实工程里必然存在的收尾指令。
        """
        findings, _ = self.review("LD X0", "OUT Y0", "LD X1", "AND X2", "END")
        hit = [item for item in findings if item["code"] == "R14"]
        self.assertEqual(len(hit), 1)
        self.assertIn("梯级 2", hit[0]["message"])

    def test_dangling_rung_evidence_skips_end(self):
        """证据里不该出现 `END`——它不是这条梯级的指令。"""
        findings, _ = self.review("LD X0", "AND X1", "END")
        hit = [item for item in findings if item["code"] == "R14"]
        self.assertEqual(hit[0]["evidence"], ["第 1 条 LD X0", "第 2 条 AND X1"])

    def test_rung_texts_skips_block_end_by_default(self):
        """梯级证据默认不列 `END`/`FEND`——它们不属于任何梯级。

        `R15` 原来就带着「第 39 条 END」，只是判定没受影响所以没人注意；
        `R14` 是同一个原因导致**永远判不成立**（见 R14 的测试）。
        """
        _, xref = self.review("LD X0", "OUT Y0", "LD X1", "AND X2", "END")
        text = self.mod._rung_texts(xref, xref.rungs[-1])
        self.assertEqual(text, ["第 3 条 LD X1", "第 4 条 AND X2"])

    def test_rung_with_function_output_is_not_dangling(self):
        """`MOV K1 D0` 是功能指令，也是有效输出——不算悬空。"""
        codes = self.codes("LD X0", "AND X1", "MOV K1 D0")
        self.assertNotIn("R14", codes)

    def test_contradictory_series_contacts_is_warning(self):
        findings, _ = self.review("LD X0", "ANI X0", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R15"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("X0", hit[0]["message"])
        self.assertIn("恒为假", hit[0]["message"])

    def test_parallel_same_device_is_not_contradictory(self):
        """`LD X0` + `OR X0` 是并联，不是矛盾。"""
        codes = self.codes("LD X0", "OR X0", "OUT Y0")
        self.assertNotIn("R15", codes)

    def test_contradiction_check_resets_after_or(self):
        """`OR` 之后是另一条路径，前面记的极性不能带过来。"""
        codes = self.codes("LD X0", "OR X1", "ANI X0", "OUT Y0")
        self.assertNotIn("R15", codes)

    def test_contradiction_check_resets_after_mps(self):
        """`MPS` 是分支点，跨分支的极性不合并（宁可漏报也不误报）。"""
        codes = self.codes(
            "LD X0", "MPS", "ANI X0", "OUT Y0", "MPP", "OUT Y1")
        self.assertNotIn("R15", codes)

    def test_contradiction_uses_device_comment(self):
        instructions = [{"text": t} for t in ("LD X0", "ANI X0", "OUT Y0")]
        findings, _ = self.mod.review("p1", instructions, True, {"X0": "启动按钮"})
        hit = [item for item in findings if item["code"] == "R15"][0]
        self.assertIn("X0（启动按钮）", hit["message"])

    def test_review_row_reports_rung_count(self):
        _, xref = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y1", "END")
        self.assertEqual(len(xref.rungs), 2)

    # -- IO 点数范围（1.37.0） -------------------------------------

    IO16 = {"inputs": 16, "outputs": 16, "model": "FX5U-32MR/ES"}

    def test_output_beyond_physical_points_is_info(self):
        """`Y20` 是八进制第 17 点，超过 16 点输出——设备存在但没接线。"""
        findings, _ = self.review("LD X0", "OUT Y20", io_range=self.IO16)
        hit = [item for item in findings if item["code"] == "R16"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "info")
        self.assertIn("Y20", hit[0]["message"])
        self.assertIn("FX5U-32MR/ES", hit[0]["message"])

    def test_output_within_points_is_clean(self):
        codes = self.codes("LD X0", "OUT Y17", io_range=self.IO16)
        self.assertNotIn("R16", codes)

    def test_octal_address_uses_base8(self):
        """`Y17` 是第 16 点（八进制 15），`Y20` 才是第 17 点（八进制 16）。"""
        self.assertNotIn("R16", self.codes("LD X0", "OUT Y17", io_range=self.IO16))
        self.assertIn("R16", self.codes("LD X0", "OUT Y20", io_range=self.IO16))

    def test_range_reset_end_is_not_flagged(self):
        """`RST Y0 Y100` 的 `Y100` 是范围终点，不是「用了第 65 个输出」。"""
        codes = self.codes("LD X0", "RST Y0 Y100", io_range=self.IO16)
        self.assertNotIn("R16", codes)

    def test_input_beyond_points_is_info(self):
        findings, _ = self.review("LD X20", "OUT Y0", io_range=self.IO16)
        hit = [item for item in findings if item["code"] == "R16"]
        self.assertEqual(len(hit), 1)
        self.assertIn("恒 OFF", hit[0]["message"])

    def test_no_io_range_skips_check(self):
        codes = self.codes("LD X0", "OUT Y20")
        self.assertNotIn("R16", codes)

    def test_invalid_octal_address_is_not_flagged_as_range(self):
        """`Y8` 不是合法八进制，但也不是「超范围」——不在这里猜。"""
        codes = self.codes("LD X0", "OUT Y8", io_range=self.IO16)
        self.assertNotIn("R16", codes)

    # -- 软元件清单与报告（1.38.0） --------------------------------

    def test_device_prefix_handles_sm_before_s(self):
        """长前缀必须先匹配，否则 `SM8000` 会被切成 `S`+`M8000`。"""
        self.assertEqual(self.mod.device_prefix("SM8000"), "SM")
        self.assertEqual(self.mod.device_prefix("SD0"), "SD")
        self.assertEqual(self.mod.device_prefix("ZR100"), "ZR")
        self.assertEqual(self.mod.device_prefix("S0"), "S")
        self.assertEqual(self.mod.device_prefix("Y17"), "Y")
        self.assertIsNone(self.mod.device_prefix("K100"))
        # iQ-R 的 X/Y 是十六进制：A–F 不能被当成「不是软元件」。
        self.assertTrue(self.mod.is_device("XA"))
        self.assertTrue(self.mod.is_device("X2FFF"))
        self.assertEqual(self.mod.device_key("XA"), ("X", 10))
        self.assertEqual(self.mod.device_number("XA"), 10)

    def test_device_inventory_groups_by_prefix_in_order(self):
        inventory = self.mod.device_inventory(
            self.rows("LD X0", "OUT Y0", "LD M0", "MOV K1 D0"))
        self.assertEqual([group["prefix"] for group in inventory], ["X", "Y", "M", "D"])

    def test_device_inventory_skips_range_endpoints(self):
        """`RST M0 M100` 的**两个端点**都不是真实点位，都不该进清单。

        `M0` 是范围起点（角色「复位」）、`M100` 是终点（角色「范围」），程序里
        既没读过也没驱动过它们。以前只排了终点，于是 `三菱高速脉冲-单轴.gx3`
        的 IO 分配表里冒出过一行「Y0 ｜ - ｜ 输出 ｜ 复位×1」——`Y0` 只是
        `RST Y0 Y100` 的起点。
        """
        inventory = self.mod.device_inventory(self.rows("LD X0", "RST M0 M100"))
        names = [item["device"] for group in inventory for item in group["devices"]]
        self.assertNotIn("M0", names)
        self.assertNotIn("M100", names)

    def test_device_inventory_keeps_range_endpoint_that_is_also_read(self):
        """范围端点如果**另外**被读过/驱动过，就是真实点位，要保留。"""
        inventory = self.mod.device_inventory(
            self.rows("LD M0", "OUT Y0", "RST M0 M100"))
        names = [item["device"] for group in inventory for item in group["devices"]]
        self.assertIn("M0", names)
        self.assertNotIn("M100", names)

    def test_device_inventory_keeps_reference_only_devices(self):
        """只有「引用」角色的设备是真实点位——`MOV K1 D0` 就是在写 `D0`。"""
        inventory = self.mod.device_inventory(self.rows("LD X0", "MOV K1 D0"))
        names = [item["device"] for group in inventory for item in group["devices"]]
        self.assertIn("D0", names)

    def test_count_real_devices_excludes_range_endpoints(self):
        """`RST M0 M100` 的两个端点都不算真实点位，只剩 `X0`。"""
        _, xref = self.review("LD X0", "RST M0 M100")
        self.assertEqual(len(xref.uses), 3)
        self.assertEqual(self.mod.count_real_devices(xref), 1)

    def test_device_inventory_merges_across_programs(self):
        """`X0` 是同一个物理点，跨程序不能分成两个。"""
        rows = self.rows("LD X0", "OUT Y0") + self.rows("LD X0", "OUT Y1")
        rows[1]["program"] = "p2"
        inventory = self.mod.device_inventory(rows)
        x_group = [g for g in inventory if g["prefix"] == "X"][0]
        self.assertEqual(len(x_group["devices"]), 1)
        self.assertEqual(x_group["devices"][0]["roles"]["触点"], 2)

    def test_device_inventory_sorts_by_number(self):
        inventory = self.mod.device_inventory(
            self.rows("LD X11", "LD X2", "LD X0", "OUT Y0"))
        x_group = [g for g in inventory if g["prefix"] == "X"][0]
        self.assertEqual([item["device"] for item in x_group["devices"]],
                         ["X0", "X2", "X11"])

    def test_role_summary_uses_fixed_order(self):
        summary = self.mod._role_summary({"引用": 4, "触点": 3, "驱动": 1})
        self.assertEqual(summary, "触点×3 驱动×1 引用×4")

    def test_format_devices_shows_comment(self):
        text = self.mod.format_devices(
            "x.gx3", {"model": "FX5U-32MR/ES"},
            self.rows("LD X0", "OUT Y0", comments={"X0": "一元投币口"}),
            {"X0": "一元投币口"})
        self.assertIn("一元投币口", text)
        self.assertIn("FX5U-32MR/ES", text)

    def test_format_devices_marks_system_comment_source(self):
        """SM/SD 那一列是工程注释，**不是手册名称**——要明说并指向手册命令。

        本机实测：GX Works3 给 FX5U 工程内置 2935 条 SM/SD 注释，其中 591 个编号
        在手册 SM/SD 一览里也有，**486 个（82%）措辞不同**（`SM8013` 注释
        「1秒时钟」、手册「1s时钟」）。不说清来源，用户会拿注释去手册里搜。
        """
        text = self.mod.format_devices(
            "x.gx3", {"model": "FX5U-32MR/ES"},
            self.rows("LD SM8013", "OUT Y0"), {"SM8013": "1秒时钟"})
        self.assertIn("1秒时钟", text)
        self.assertIn("不是手册里的名称", text)
        self.assertIn("manual_index.py --device", text)

    def test_format_devices_omits_source_note_without_system_devices(self):
        """没有 SM/SD 的工程不该冒这段注——那不是它的问题。"""
        text = self.mod.format_devices("x.gx3", {}, self.rows("LD X0", "OUT Y0"))
        self.assertNotIn("不是手册里的名称", text)

    def test_format_devices_marks_shared_system_comments(self):
        """一条注释挂两个 SM/SD 编号时要点出来。

        GX Works3 给 `SD10050`/`SD10051` 都写「自节点IP地址」，手册写的是
        「自节点IP地址[低位]」/「[高位]」——清单里两行印同一句话，读的人分不出
        谁是谁。本机 23 个测试工程都没用到这两个（最多 8 个 SM/SD），所以这条
        只能拿合成数据钉住。
        """
        text = self.mod.format_devices(
            "x.gx3", {}, self.rows("MOV SD10050 D0", "MOV SD10051 D1"),
            {"SD10050": "自节点IP地址", "SD10051": "自节点IP地址"})
        self.assertIn("与 SD10051 同名", text)
        self.assertIn("与 SD10050 同名", text)

    def test_format_devices_does_not_flag_shared_io_comments(self):
        """`X`/`Y` 的注释是人写的，两个点都叫「备用」很正常，不标。"""
        text = self.mod.format_devices(
            "x.gx3", {}, self.rows("LD X0", "LD X1", "OUT Y0"),
            {"X0": "备用", "X1": "备用"})
        self.assertNotIn("同名", text)

    def test_csv_device_table_marks_system_comment_source(self):
        """CSV 会离开工具单独传阅，所以「名称不是手册写法」要落到备注列。

        报表没有表下注脚的位置，注只能进单元格——不然现场拿到 `SM8013 1秒时钟`
        会以为手册里就这么写（手册写 `1s时钟`）。
        """
        table = self.mod.csv_device_table(self.rows("LD SM8013"),
                                         {"SM8013": "1秒时钟"})
        row = [item for item in table if item[0] == "SM8013"][0]
        self.assertEqual(row[1], "1秒时钟")
        self.assertIn("非手册写法", row[4])

    def test_report_has_io_allocation_table(self):
        text = self.mod.format_report(
            "投币机.gx3", {"model": "FX5U-32MR/ES", "inputs": 16, "outputs": 16},
            self.rows("LD X0", "OUT Y0", comments={"X0": "一元投币口"}),
            {"X0": "一元投币口"})
        self.assertIn("# 工程体检报告：投币机", text)
        self.assertIn("## 一、IO 分配表", text)
        self.assertIn("| X0 | 一元投币口 | 输入 |", text)
        self.assertIn("| Y0 | - | 输出 |", text)
        self.assertIn("32 点（16 入 / 16 出）", text)

    def test_report_puts_internal_devices_after_io(self):
        text = self.mod.format_report(
            "x.gx3", {}, self.rows("LD X0", "OUT Y0", "LD M0", "MOV K1 D0"))
        io_at = text.index("## 一、IO 分配表")
        inner_at = text.index("## 二、内部软元件清单")
        self.assertLess(io_at, inner_at)
        self.assertNotIn("| M0 |", text[:inner_at])

    def test_report_has_findings_table_with_evidence(self):
        text = self.mod.format_report(
            "x.gx3", {}, self.rows("LD X0", "OUT Y0", "LD X1", "OUT Y0"))
        self.assertIn("## 三、审查发现", text)
        self.assertIn("| 警告 | R02 |", text)
        self.assertIn("### 逐条证据", text)
        self.assertIn("第 2 条 OUT Y0", text)

    def test_report_says_none_when_clean(self):
        text = self.mod.format_report("x.gx3", {}, self.rows("LD X0", "OUT Y0", "END"))
        self.assertIn("没有发现", text)

    def test_io_table_marks_output_without_out_or_set(self):
        """输出点没有 `OUT`/`SET` 时要标出来，不能只写「复位×1 引用×1」。

        `三菱运料系统.gx3` 的 `Y1`（卸料）就是这样——它由 `HSCS K20000 K1 Y1`
        的第 4 操作数置位，工具只记「用了」不记方向。不标的话用户会以为漏写了驱动。
        """
        text = self.mod.format_report(
            "x.gx3", {}, self.rows("LD X0", "RST Y1", "HSCS K20000 K1 Y1"))
        self.assertIn("无 `OUT`/`SET`", text)
        self.assertIn("`HSCS`/`DSZR`/`DRVI`", text)

    def test_io_table_does_not_mark_driven_output(self):
        text = self.mod.format_report("x.gx3", {}, self.rows("LD X0", "OUT Y0"))
        self.assertNotIn("无 `OUT`/`SET`", text)

    def test_terminal_devices_marks_undriven_output(self):
        """`--devices` 和报告是同一份事实，不能只有报告标。

        三个通道（终端清单 / Markdown 报告 / CSV）曾经各写一遍判定，改一处
        漏两处。现在共用 `usage_text`，这条守着终端那一头。
        """
        text = self.mod.format_devices(
            "x.gx3", {}, self.rows("LD X0", "RST Y1", "HSCS K20000 K1 Y1"))
        self.assertIn("复位×1 引用×1（无 OUT/SET）", text)
        # 终端不渲染 Markdown，别把反引号带出来
        self.assertNotIn("`", text)

    def test_terminal_devices_does_not_mark_driven_output(self):
        text = self.mod.format_devices("x.gx3", {}, self.rows("LD X0", "OUT Y0"))
        self.assertNotIn("无 OUT/SET", text)

    def test_report_escapes_pipe_in_finding_message(self):
        """发现里出现 `|` 会撑破 Markdown 表格。"""
        rows = self.rows("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        rows[0]["findings"][0]["message"] = "含 | 竖线"
        text = self.mod.format_report("x.gx3", {}, rows)
        self.assertIn("含 \\| 竖线", text)


    # -- 版本对比（1.39.0）------------------------------------------

    def snap(self, programs, comments=None):
        """造一份 `snapshot` 形状的字典。

        `programs` 形如 `{pid: (instructions, rungs, devices, findings)}`；
        `devices` 是 `{device: {role: count}}`；`findings` 是
        `[(level, code, message)]`。
        """
        return {"meta": {}, "comments": comments or {}, "problems": [],
                "programs": {
                    pid: {"instructions": spec[0], "rungs": spec[1],
                          "devices": spec[2], "findings": spec[3]}
                    for pid, spec in programs.items()}}

    def test_diff_identical_snapshots_has_no_change(self):
        snap = self.snap({"p1": (10, 2, {"X0": {"触点": 1}}, [])})
        result = self.mod.diff_snapshots(snap, snap)
        self.assertEqual(result["programs"]["added"], [])
        self.assertEqual(result["devices"]["changed"], [])
        self.assertEqual(result["findings"]["added"], [])

    def test_diff_reports_added_program(self):
        old = self.snap({"p1": (10, 2, {}, [])})
        new = self.snap({"p1": (10, 2, {}, []), "p2": (7, 1, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([item["program"] for item in result["programs"]["added"]],
                         ["p2"])
        self.assertEqual(result["summary"]["programs"], (1, 2))

    def test_diff_reports_removed_program(self):
        old = self.snap({"p1": (10, 2, {}, []), "p2": (7, 1, {}, [])})
        new = self.snap({"p1": (10, 2, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([item["program"] for item in result["programs"]["removed"]],
                         ["p2"])

    def test_diff_reports_changed_program_instruction_count(self):
        old = self.snap({"p1": (10, 2, {}, [])})
        new = self.snap({"p1": (14, 3, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        hit = result["programs"]["changed"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["instructions"], (10, 14))
        self.assertEqual(hit[0]["rungs"], (2, 3))

    def test_diff_says_rewritten_when_ids_swap_one_for_one(self):
        """程序数不变而 id 全不相交 = **程序对象被整体替换**，不能说成一增一删。

        实测 `三菱练习1.gx3 → 三菱练习2.gx3`：程序数 1 → 1，id 全换，旧输出写
        「（新增程序）」和「（程序已删除）」，读起来像一增一删。

        措辞是 1.76.0 改的：原来写「程序被改写——程序 id 是内容哈希，改一行就
        换一个 id」，前提是错的。id 是程序身份，**改内容它不变**，所以 id 全换
        只能是另一批程序对象。
        """
        old = self.snap({"p1": (10, 2, {}, [])})
        new = self.snap({"p2": (14, 3, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertTrue(result["programs"]["rewritten"])
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("程序对象被替换", text)
        self.assertNotIn("新增程序", text)
        self.assertNotIn("程序已删除", text)

    def test_diff_reports_add_and_remove_when_count_changes(self):
        """程序数变了就还是增删——那时候 id 换了更可能是真的换了程序。"""
        old = self.snap({"p1": (10, 2, {}, [])})
        new = self.snap({"p2": (10, 2, {}, []), "p3": (7, 1, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertFalse(result["programs"]["rewritten"])
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("新增程序", text)

    def test_diff_without_program_change_has_no_section(self):
        """`rewritten` 是布尔标记，不能让「没有程序变化」也打出空标题。"""
        snap = self.snap({"p1": (10, 2, {"X0": {"触点": 1}}, [])})
        result = self.mod.diff_snapshots(snap, snap)
        self.assertFalse(result["programs"]["rewritten"])
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertNotIn("程序变化", text)

    def test_diff_reports_added_and_removed_device(self):
        old = self.snap({"p1": (10, 2, {"X0": {"触点": 1}, "M5": {"驱动": 1}}, [])})
        new = self.snap({"p1": (10, 2, {"X0": {"触点": 1}, "X7": {"触点": 2}}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([i["device"] for i in result["devices"]["added"]], ["X7"])
        self.assertEqual([i["device"] for i in result["devices"]["removed"]], ["M5"])

    def test_diff_reports_changed_device_roles(self):
        old = self.snap({"p1": (10, 2, {"Y0": {"驱动": 1}}, [])})
        new = self.snap({"p1": (10, 2, {"Y0": {"驱动": 2}}, [])})
        result = self.mod.diff_snapshots(old, new)
        hit = result["devices"]["changed"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["before"], {"驱动": 1})
        self.assertEqual(hit[0]["after"], {"驱动": 2})

    def test_diff_merges_devices_across_programs(self):
        """`X0` 在两个程序里各出现一次，合并后是同一个点，不该报「改变」。"""
        snap = self.snap({"p1": (5, 1, {"X0": {"触点": 1}}, []),
                          "p2": (5, 1, {"X0": {"触点": 1}}, [])})
        result = self.mod.diff_snapshots(snap, snap)
        self.assertEqual(result["devices"]["changed"], [])

    def test_diff_sorts_devices_by_prefix_order_then_number(self):
        old = self.snap({"p1": (1, 1, {}, [])})
        new = self.snap({"p1": (1, 1, {"X11": {"触点": 1}, "X2": {"触点": 1},
                                       "Y1": {"驱动": 1}, "M3": {"驱动": 1}}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([i["device"] for i in result["devices"]["added"]],
                         ["X2", "X11", "Y1", "M3"])

    def test_diff_reports_added_and_removed_findings(self):
        old = self.snap({"p1": (5, 1, {}, [("warn", "R02", "Y0 被 2 条指令驱动")])})
        new = self.snap({"p1": (5, 1, {}, [("info", "R04", "M1 只有 SET 没有 RST")])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([i["code"] for i in result["findings"]["added"]], ["R04"])
        self.assertEqual([i["code"] for i in result["findings"]["removed"]], ["R02"])

    def test_diff_counts_repeated_findings(self):
        """同一条发现出现两次，只报一行但带计数。"""
        finding = ("warn", "R02", "Y0 被 2 条指令驱动")
        old = self.snap({"p1": (5, 1, {}, [])})
        new = self.snap({"p1": (5, 1, {}, [finding, finding])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(result["findings"]["added"][0]["count"], 2)

    def test_snapshot_skips_range_only_devices(self):
        """`RST Y0 Y100` 的 `Y100` 不是真实点位，不该进快照。"""
        rows = self.rows("LD X0", "OUT Y0", "RST Y0 Y100")
        original = self.mod.review_project
        self.mod.review_project = lambda path, only=None: (rows, {}, [], {})
        try:
            snap = self.mod.snapshot("dummy.gx3")
        finally:
            self.mod.review_project = original
        devices = snap["programs"]["p1"]["devices"]
        self.assertIn("Y0", devices)
        self.assertNotIn("Y100", devices)

    def test_delta_formats_all_three_cases(self):
        self.assertEqual(self.mod._delta(10, 10), "10 → 10")
        self.assertEqual(self.mod._delta(10, 14), "10 → 14（+4）")
        self.assertEqual(self.mod._delta(14, 10), "14 → 10（-4）")

    def test_format_diff_says_no_difference(self):
        """没比指令原文时说「在已比的口径下没有差别」，**不能**说「没有差别」。

        `MOV K1 D0` → `MOV K5 D0` 条数一个不差、软元件还是 `D0`，默认口径完全
        隐形。把「我没比」讲成「它没变」就是假否定。
        """
        snap = self.snap({"p1": (5, 1, {"X0": {"触点": 1}}, [])})
        result = self.mod.diff_snapshots(snap, snap)
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("在已比的口径下没有差别", text)
        self.assertIn("没比指令原文", text)
        self.assertNotIn("两个版本没有差别", text)

    def test_format_diff_says_no_difference_only_after_comparing_texts(self):
        """真逐条比过（`--lines` 且全部配上）才敢说「两个版本没有差别」。"""
        snap = self.snap({"p1": (5, 1, {"X0": {"触点": 1}}, [])})
        snap["programs"]["p1"]["texts"] = ["LD X0", "OUT Y0"]
        result = self.mod.diff_snapshots(snap, snap)
        self.assertTrue(result["texts_compared"])
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("两个版本没有差别", text)
        self.assertNotIn("没比指令原文", text)

    def test_format_diff_uses_old_comments_for_removed_device(self):
        """已删除的软元件只能从旧注释表里取名字。"""
        old = self.snap({"p1": (5, 1, {"Y5": {"驱动": 1}}, [])},
                        comments={"Y5": "鲜果汁出货"})
        new = self.snap({"p1": (5, 1, {}, [])}, comments={})
        result = self.mod.diff_snapshots(old, new)
        text = self.mod.format_diff("a.gx3", "b.gx3", result,
                                    old["comments"], new["comments"])
        self.assertIn("鲜果汁出货", text)

    def test_format_diff_marks_added_and_removed(self):
        old = self.snap({"p1": (5, 1, {"M5": {"驱动": 1}}, [])})
        new = self.snap({"p1": (5, 1, {"X7": {"触点": 1}}, [])})
        result = self.mod.diff_snapshots(old, new)
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("+ X7", text)
        self.assertIn("- M5", text)


    # -- 指令级差异（1.40.0）----------------------------------------

    def test_diff_instructions_reports_insert(self):
        hunks = self.mod.diff_instructions(["LD X0", "OUT Y0"],
                                           ["LD X0", "NOP", "OUT Y0"])
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["tag"], "insert")
        self.assertEqual(hunks[0]["new"], ["NOP"])
        self.assertEqual(hunks[0]["old"], [])

    def test_diff_instructions_reports_delete(self):
        hunks = self.mod.diff_instructions(["LD X0", "NOP", "OUT Y0"],
                                           ["LD X0", "OUT Y0"])
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["tag"], "delete")
        self.assertEqual(hunks[0]["old"], ["NOP"])

    def test_diff_instructions_reports_replace(self):
        hunks = self.mod.diff_instructions(["LD X0", "MOV K1 D0"],
                                           ["LD X0", "MOV K5 D0"])
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["tag"], "replace")
        self.assertEqual(hunks[0]["old"], ["MOV K1 D0"])
        self.assertEqual(hunks[0]["new"], ["MOV K5 D0"])

    def test_diff_instructions_returns_empty_for_same_sequence(self):
        texts = ["LD X0", "OUT Y0", "END"]
        self.assertEqual(self.mod.diff_instructions(texts, texts), [])

    def test_diff_instructions_insert_does_not_shift_later_lines(self):
        """插入一条不该让后面每条都报「改变」——这是 LCS 对齐的核心价值。"""
        old = ["LD X0", "OUT Y0", "LD X1", "OUT Y1"]
        new = ["LD X0", "OUT Y0", "NOP", "LD X1", "OUT Y1"]
        hunks = self.mod.diff_instructions(old, new)
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["tag"], "insert")

    def test_diff_instructions_disables_autojunk(self):
        """PLC 程序里 `OUT`/`LD` 重复极多，默认 `autojunk` 会把它们当噪声。

        实测 401 条指令里改一条：默认 `autojunk=True` 报「51 条改变」（把后面
        50 条 `OUT Y0` 全算进去），`autojunk=False` 精确报 1 条。
        """
        old = (["LD X%d" % i for i in range(300)] + ["OUT Y0"] * 50
               + ["MOV K10 D0"] + ["OUT Y0"] * 50)
        new = (["LD X%d" % i for i in range(300)] + ["OUT Y0"] * 50
               + ["MOV K20 D0"] + ["OUT Y0"] * 50)
        hunks = self.mod.diff_instructions(old, new)
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["old"], ["MOV K10 D0"])
        self.assertEqual(hunks[0]["new"], ["MOV K20 D0"])

    def test_default_autojunk_would_over_report(self):
        """反证：不关 autojunk 会把一片相同指令报成改变。"""
        old = (["LD X%d" % i for i in range(300)] + ["OUT Y0"] * 50
               + ["MOV K10 D0"] + ["OUT Y0"] * 50)
        new = (["LD X%d" % i for i in range(300)] + ["OUT Y0"] * 50
               + ["MOV K20 D0"] + ["OUT Y0"] * 50)
        default = [op for op in difflib.SequenceMatcher(None, old, new).get_opcodes()
                   if op[0] != "equal"]
        self.assertEqual(len(default), 1)
        # 但被报成 replace 的那段长度远超 1——把 50 条 `OUT Y0` 也算进去了
        self.assertGreater(default[0][2] - default[0][1], 1)

    def test_format_instruction_diff_shows_minus_and_plus(self):
        hunks = self.mod.diff_instructions(["LD X0", "MOV K1 D0"],
                                           ["LD X0", "MOV K5 D0"])
        lines = self.mod.format_instruction_diff("p1", hunks)
        text = "\n".join(lines)
        self.assertIn("指令差异（1 处）", text)
        self.assertIn("- MOV K1 D0", text)
        self.assertIn("+ MOV K5 D0", text)

    def test_format_instruction_diff_labels_tag(self):
        hunks = self.mod.diff_instructions(["LD X0"], ["LD X0", "NOP"])
        text = "\n".join(self.mod.format_instruction_diff("p1", hunks))
        self.assertIn("插 1 条", text)

    def test_format_instruction_diff_truncates_long_hunks(self):
        old = ["LD X0"]
        new = ["LD X0"] + ["NOP"] * 20
        hunks = self.mod.diff_instructions(old, new)
        text = "\n".join(self.mod.format_instruction_diff("p1", hunks, show=3))
        self.assertIn("…共 20 条", text)

    def test_format_instruction_diff_truncates_hunk_count(self):
        old, new = [], []
        for i in range(30):
            old += ["LD X%d" % i, "OUT Y0"]
            new += ["LD X%d" % i, "OUT Y1"]      # 每个梯级都改
        hunks = self.mod.diff_instructions(old, new)
        text = "\n".join(self.mod.format_instruction_diff("p1", hunks, limit=5))
        self.assertIn("还有 %d 处未显示" % (len(hunks) - 5), text)

    def test_snapshot_with_texts_keeps_instruction_texts(self):
        rows = self.rows("LD X0", "OUT Y0")
        original = self.mod.review_project
        self.mod.review_project = lambda path, only=None: (rows, {}, [], {})
        try:
            plain = self.mod.snapshot("dummy.gx3")
            deep = self.mod.snapshot("dummy.gx3", None, True)
        finally:
            self.mod.review_project = original
        self.assertNotIn("texts", plain["programs"]["p1"])
        self.assertEqual(deep["programs"]["p1"]["texts"], ["LD X0", "OUT Y0"])

    def test_diff_without_texts_skips_instruction_diff(self):
        old = self.snap({"p1": (5, 1, {}, [])})
        new = self.snap({"p1": (6, 1, {}, [])})
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(result["instructions"], [])

    def test_diff_with_texts_reports_instruction_hunks(self):
        old = self.snap({"p1": (2, 1, {}, [])})
        new = self.snap({"p1": (2, 1, {}, [])})
        old["programs"]["p1"]["texts"] = ["LD X0", "MOV K1 D0"]
        new["programs"]["p1"]["texts"] = ["LD X0", "MOV K5 D0"]
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(len(result["instructions"]), 1)
        self.assertEqual(result["instructions"][0]["program"], "p1")
        self.assertEqual(result["instructions"][0]["hunks"][0]["new"], ["MOV K5 D0"])

    def test_diff_pairs_single_program_when_rewritten(self):
        """**两边各只有一个程序时直接配对**：id 不相交也要能比。

        这一条和 `test_diff_pairs_same_id_across_versions` 是两个不同的场景，
        别混：**同 id 改内容**走的是那条（真实工程里最常见）；**id 被换掉**走
        这一条（程序对象被替换过，一对一是唯一配法）。1.74.0 曾把后者当成前者
        的唯一出路，理由是「id 是内容哈希、同 id 必然没差异」——那个前提是错的。
        """
        old = self.snap({"oldpid": (2, 1, {}, [])})
        new = self.snap({"newpid": (2, 1, {}, [])})
        old["programs"]["oldpid"]["texts"] = ["LD X0", "MOV K1 D0"]
        new["programs"]["newpid"]["texts"] = ["LD X0", "MOV K5 D0"]
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(len(result["instructions"]), 1)
        self.assertEqual(result["instructions"][0]["program"], "newpid")
        self.assertEqual(result["instructions"][0]["from"], "oldpid")
        self.assertIsNone(result["instructions_note"])

    def test_diff_pairs_same_id_across_versions(self):
        """**同 id、内容不同**必须能配出 hunk——这才是真实工程里最常见的场景。

        1.74.0 认定「id 是内容哈希，所以 id 相同必然没有差异」，据此宣布
        `--lines` 在真实工程上从来不会有输出。实测反例：`三菱高速脉冲.gx3` 与
        `三菱高速脉冲-单轴.gx3` 共用 id `6e6ebe96`，指令数 38 → 69，`--lines`
        正常报出 2 处 hunk。**这个夹具就是那个形状**：同一个 id、内容不同。

        反向样本（同内容、不同 id）在 `三菱练习1.gx3` / `练习1.gx3` 上，两个
        方向合起来才证明「id 与内容无关」。
        """
        old = self.snap({"p1": (2, 1, {}, [])})
        new = self.snap({"p1": (3, 1, {}, [])})
        old["programs"]["p1"]["texts"] = ["LD X0", "MOV K1 D0"]
        new["programs"]["p1"]["texts"] = ["LD X0", "MOV K1 D0", "SET M0"]
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(result["programs"]["changed"][0]["instructions"], (2, 3))
        self.assertEqual(len(result["instructions"]), 1)
        self.assertEqual(result["instructions"][0]["program"], "p1")
        self.assertNotIn("from", result["instructions"][0])
        self.assertEqual(result["instructions"][0]["hunks"][0]["new"], ["SET M0"])

    def test_diff_replacement_text_agrees_with_lines_pairing(self):
        """**同一份输出不能两句话互相打脸**：程序变化段说「不强行配对」，
        紧接着 `--lines` 却把 1↔1 的那一对配了并标出原 id。

        和 1.74.0「只改参数却说两个版本没有差别」是同一个病：两段文案各写各的，
        单看都对，连起来读是矛盾。所以把「措辞与行为一致」写成断言——靠「记得
        改两处」不如靠一条检查。
        """
        old = self.snap({"oldpid": (2, 1, {}, [])})
        new = self.snap({"newpid": (3, 1, {}, [])})
        old["programs"]["oldpid"]["texts"] = ["LD X0", "MOV K1 D0"]
        new["programs"]["newpid"]["texts"] = ["LD X0", "MOV K1 D0", "SET M0"]
        result = self.mod.diff_snapshots(old, new)
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        # 确实配上了
        self.assertIn("（原 oldpid）", text)
        # 那上半段就不能再说「不强行配对」
        head = text.split("指令差异")[0]
        self.assertIn("只在两边各一个程序时按唯一候选", head)
        self.assertNotIn("按 id 配不上对，不强行配对", head)

    def test_diff_notes_partially_unpaired_programs(self):
        """部分配上时也要说「还有 N 个没比」——沉默会被读成「它们没变」。"""
        old = self.snap({"shared": (2, 1, {}, []), "a2": (2, 1, {}, [])})
        new = self.snap({"shared": (2, 1, {}, []), "b2": (2, 1, {}, [])})
        old["programs"]["shared"]["texts"] = ["LD X0", "OUT Y0"]
        new["programs"]["shared"]["texts"] = ["LD X0", "OUT Y1"]
        old["programs"]["a2"]["texts"] = ["LD X2"]
        new["programs"]["b2"]["texts"] = ["LD X3"]
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(len(result["instructions"]), 1)
        self.assertEqual(result["instructions"][0]["program"], "shared")
        note = result["instructions_note"]
        self.assertIsNotNone(note, "有没配上的程序就必须说一句")
        self.assertIn("另有 1 个程序", note)

    def test_diff_explains_why_multi_program_rewrite_is_not_paired(self):
        """多程序且 id 全不相交时配不上对——**要说一句为什么**，不能静默返回空。

        静默的话，用的人会以为「两版指令一模一样」。
        """
        old = self.snap({"a1": (2, 1, {}, []), "a2": (2, 1, {}, [])})
        new = self.snap({"b1": (2, 1, {}, []), "b2": (2, 1, {}, [])})
        for pid in ("a1", "a2"):
            old["programs"][pid]["texts"] = ["LD X0"]
        for pid in ("b1", "b2"):
            new["programs"][pid]["texts"] = ["LD X1"]
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(result["instructions"], [])
        self.assertIn("配不上对", result["instructions_note"])
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("指令差异", text)

    def test_diff_without_lines_has_no_instruction_note(self):
        """没要 `--lines` 就不要解释指令差异——那是答一个没人问的问题。"""
        old = self.snap({"a1": (2, 1, {}, []), "a2": (2, 1, {}, [])})
        new = self.snap({"b1": (2, 1, {}, []), "b2": (2, 1, {}, [])})
        self.assertIsNone(self.mod.diff_snapshots(old, new)["instructions_note"])

    def test_diff_only_param_change_is_not_no_difference(self):
        """只改参数、程序一行没动：**不能同时说「参数组变了」和「两个版本没有差别」**。

        现场调参数是最常见的版本差异，抬头五个数全是 0，读的人会直接判定没改。
        """
        result = {"programs": {"added": [], "removed": [], "changed": [],
                               "rewritten": False},
                  "devices": {"added": [], "removed": [], "changed": []},
                  "findings": {"added": [], "removed": []},
                  "instructions": [],
                  "params": {"added": [], "removed": [],
                             "changed": [{"name": "AnalogInput"}], "details": []},
                  "summary": {"programs": (1, 1), "instructions": (5, 5),
                              "rungs": (1, 1), "devices": (1, 1),
                              "params": (15, 15),
                              "findings": {level: (0, 0) for level in self.mod.LEVELS}}}
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("参数组变化", text)
        self.assertNotIn("两个版本没有差别", text)
        self.assertIn("15 组 ｜ 1 组有变化", text)

    def test_diff_says_no_difference_when_nothing_changed_at_all(self):
        result = {"programs": {"added": [], "removed": [], "changed": [],
                               "rewritten": False},
                  "devices": {"added": [], "removed": [], "changed": []},
                  "findings": {"added": [], "removed": []},
                  "instructions": [],
                  "params": {"added": [], "removed": [], "changed": [],
                             "details": []},
                  "texts_compared": True,
                  "summary": {"programs": (1, 1), "instructions": (5, 5),
                              "rungs": (1, 1), "devices": (1, 1),
                              "params": (15, 15),
                              "findings": {level: (0, 0) for level in self.mod.LEVELS}}}
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("两个版本没有差别", text)
        self.assertIn("15 组", text)
        self.assertNotIn("有变化", text)

    def test_diff_instruction_section_comes_after_findings(self):
        """先看「改了什么软元件」，再落到具体指令。"""
        old = self.snap({"p1": (2, 1, {}, [("warn", "R02", "Y0 被 2 条指令驱动")])})
        new = self.snap({"p1": (2, 1, {}, [])})
        old["programs"]["p1"]["texts"] = ["LD X0", "MOV K1 D0"]
        new["programs"]["p1"]["texts"] = ["LD X0", "MOV K5 D0"]
        text = self.mod.format_diff("a.gx3", "b.gx3", self.mod.diff_snapshots(old, new))
        self.assertLess(text.index("审查结果变化"), text.index("指令差异"))


    # -- CSV 导出（1.41.0）------------------------------------------

    def test_csv_io_table_header(self):
        rows = self.rows("LD X0", "OUT Y0")
        self.assertEqual(self.mod.csv_io_table(rows)[0],
                         ["地址", "信号名称", "方向", "用法", "备注"])

    def test_csv_io_table_only_has_io(self):
        rows = self.rows("LD X0", "OUT Y0", "LD M0", "OUT M1")
        devices = [line[0] for line in self.mod.csv_io_table(rows)[1:]]
        self.assertEqual(devices, ["X0", "Y0"])

    def test_csv_io_table_has_direction(self):
        rows = self.rows("LD X0", "OUT Y0")
        table = self.mod.csv_io_table(rows)
        self.assertEqual(table[1][2], "输入")
        self.assertEqual(table[2][2], "输出")

    def test_csv_io_table_marks_undriven_output(self):
        """CSV 的「用法」列要和报告一样标出「输出点没有 `OUT`/`SET`」。

        1.68.0 只在报告里加了记号，CSV 那一列还是光秃秃的「复位×3 引用×3」——
        同一批事实写了两遍、改一处漏一处。CSV 是发给现场的那一份，漏了就等于
        没做。
        """
        rows = self.rows("LD X0", "RST Y1", "HSCS K20000 K1 Y1")
        row = [line for line in self.mod.csv_io_table(rows) if line[0] == "Y1"][0]
        self.assertEqual(row[3], "复位×1 引用×1（无 OUT/SET）")

    def test_csv_io_table_note_explains_undriven_output(self):
        """CSV 没有表下注脚的位置，原因得落在「备注」列里。

        例子要覆盖两类实测样本：`HSCS`/`DSZR`/`DRVI` 的目标操作数
        （`三菱运料系统` 的 `Y1`）和 `ADPRW` 的存放区（`通信` 的 `Y0`）。
        """
        rows = self.rows("LD X0", "RST Y1", "HSCS K20000 K1 Y1")
        row = [line for line in self.mod.csv_io_table(rows) if line[0] == "Y1"][0]
        self.assertIn("HSCS/DSZR/DRVI", row[4])
        self.assertIn("ADPRW", row[4])
        # 「无 OUT/SET」在「用法」列已经有了，备注里别再说一遍
        self.assertNotIn("无 OUT/SET", row[4])

    def test_csv_io_table_does_not_mark_driven_output(self):
        rows = self.rows("LD X0", "OUT Y0")
        row = [line for line in self.mod.csv_io_table(rows) if line[0] == "Y0"][0]
        self.assertEqual(row[3], "驱动×1")
        self.assertEqual(row[4], "")

    def test_csv_io_table_keeps_findings_beside_undriven_note(self):
        """备注列同时有「没驱动」的解释和审查发现时，两段都要在、不互相盖掉。"""
        rows = self.rows("LD X0", "RST Y1", "HSCS K20000 K1 Y1")
        rows[0]["findings"].append({"level": "warn", "code": "R99",
                                    "message": "Y1 的别的问题"})
        row = [line for line in self.mod.csv_io_table(rows) if line[0] == "Y1"][0]
        self.assertTrue(row[4].startswith("可能由指令的软元件操作数"))
        self.assertIn("R99 Y1 的别的问题", row[4])

    def test_report_and_csv_agree_on_undriven_outputs(self):
        """两个交付通道对「哪个输出点没驱动」的判定必须一模一样。"""
        rows = self.rows("LD X0", "OUT Y0", "RST Y1", "HSCS K20000 K1 Y1",
                         "LD X2", "OUT Y2")
        text = self.mod.format_report("x.gx3", {}, rows)
        table = self.mod.csv_io_table(rows)
        from_csv = {line[0] for line in table[1:] if "无 OUT/SET" in line[3]}
        from_report = {line.split("|")[1].strip() for line in text.splitlines()
                       if line.startswith("| Y") and "无 `OUT`/`SET`" in line}
        self.assertEqual(from_csv, {"Y1"})
        self.assertEqual(from_report, {"Y1"})
        self.assertEqual(from_csv, from_report)

    def test_csv_device_table_excludes_io(self):
        rows = self.rows("LD X0", "OUT Y0", "LD M0", "OUT M1")
        devices = [line[0] for line in self.mod.csv_device_table(rows)[1:]]
        self.assertIn("M0", devices)
        self.assertNotIn("X0", devices)
        self.assertNotIn("Y0", devices)

    def test_csv_device_table_has_type_label(self):
        rows = self.rows("LD M0", "OUT M1")
        table = self.mod.csv_device_table(rows)
        row = [line for line in table if line[0] == "M0"][0]
        self.assertEqual(row[2], "内部继电器")

    def test_csv_finding_table_lists_findings(self):
        rows = self.rows("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        table = self.mod.csv_finding_table(rows)
        self.assertEqual(table[0], ["级别", "编号", "置信度", "程序", "说明",
                                    "证据", "反证", "改法", "验证方法"])
        self.assertEqual(table[1][0], "警告")
        self.assertEqual(table[1][1], "R02")

    def test_device_findings_matches_exactly(self):
        """`Y1` 的发现不能挂到 `Y10` 上。"""
        findings = [{"code": "R02", "level": "warn",
                     "message": "Y1 被 2 条指令驱动", "evidence": []}]
        self.assertEqual(self.mod._device_findings(findings, "Y1"),
                         "R02 Y1 被 2 条指令驱动")
        self.assertEqual(self.mod._device_findings(findings, "Y10"), "")
        self.assertEqual(self.mod._device_findings(findings, "SY1"), "")

    def test_device_findings_prefers_explicit_device_list(self):
        """发现自带 `devices` 时按它挂，不按消息文本正则。

        `R07` 的消息里带一句「它们都只有 `RST M0 M100` 的范围清零」——`M0` 在
        文本里是有的，可它只是**范围起点**，不是被报的点。只靠正则，`M0` 那行
        会贴一条讲 `M25`/`M26`/`M7`/`M8` 的备注，读的人完全对不上。
        """
        findings = [{"code": "R07", "level": "info",
                     "message": "4 个中间软元件被当触点读：M25 M26；"
                                "它们都只有 RST M0 M100 的范围清零",
                     "evidence": [], "devices": ["M25", "M26"]}]
        self.assertIn("R07", self.mod._device_findings(findings, "M25"))
        self.assertEqual(self.mod._device_findings(findings, "M0"), "")
        self.assertEqual(self.mod._device_findings(findings, "M100"), "")

    def test_device_findings_falls_back_to_text_without_device_list(self):
        """没给 `devices` 的老发现仍按文本匹配——`devices` 是可选增强，不是必需项。"""
        findings = [{"code": "R02", "level": "warn",
                     "message": "Y1 被 2 条指令驱动", "evidence": []}]
        self.assertEqual(self.mod._device_findings(findings, "Y1"),
                         "R02 Y1 被 2 条指令驱动")

    def test_finding_defaults_to_empty_device_list(self):
        item = self.mod.finding("info", "R07", "p", "消息")
        self.assertEqual(item["devices"], [])

    def test_write_csv_has_bom_and_crlf(self):
        """Excel 双击打开：没有 BOM 中文乱码，没有 CRLF 会挤成一行。"""
        path = Path(tempfile.mkdtemp()) / "t.csv"
        self.mod.write_csv(str(path), [["地址"], ["X0"]])
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", data)

    def test_write_csv_returns_data_row_count(self):
        path = Path(tempfile.mkdtemp()) / "t.csv"
        self.assertEqual(self.mod.write_csv(str(path), [["h"], ["a"], ["b"]]), 2)

    def test_export_csv_writes_three_files(self):
        rows = self.rows("LD X0", "OUT Y0")
        target = Path(tempfile.mkdtemp())
        written = self.mod.export_csv("demo.gx3", rows, None, str(target))
        self.assertEqual(sorted(name for name, _ in written),
                         ["demo_IO分配表.csv", "demo_审查发现.csv",
                          "demo_软元件清单.csv"])
        for name, _ in written:
            self.assertTrue((target / name).exists())


    # -- 注释覆盖率与 R17（1.42.0）----------------------------------

    def test_is_author_commented_excludes_system_devices(self):
        """`SM8000` 的注释是 GX Works3 内置的，不算作者写的。"""
        comments = {"SM8000": "始终ON", "SD0": "某状态", "X0": "启动按钮"}
        self.assertTrue(self.mod.is_author_commented("X0", comments))
        self.assertFalse(self.mod.is_author_commented("SM8000", comments))
        self.assertFalse(self.mod.is_author_commented("SD0", comments))

    def test_is_author_commented_returns_false_for_empty_text(self):
        self.assertFalse(self.mod.is_author_commented("X0", {"X0": ""}))
        self.assertFalse(self.mod.is_author_commented("X0", {}))

    def test_r17_reports_uncommented_outputs(self):
        findings, _ = self.review("LD X0", "OUT Y0", "OUT Y1",
                                  comments={"X0": "启动按钮"})
        hit = [item for item in findings if item["code"] == "R17"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "info")
        self.assertIn("Y0", hit[0]["message"])
        self.assertIn("Y1", hit[0]["message"])

    def test_r17_skips_when_no_author_comments(self):
        """一个注释都没写的工程不报——那不是「漏了」而是「没这习惯」。"""
        findings, _ = self.review("LD X0", "OUT Y0",
                                  comments={"SM8000": "始终ON"})
        self.assertNotIn("R17", [item["code"] for item in findings])

    def test_r17_only_counts_comments_on_devices_used_here(self):
        """注释表是工程级的，可能残留别的程序的注释，不能当成「本程序写过」。"""
        findings, _ = self.review("LD X0", "OUT Y0",
                                  comments={"D0": "每一度弧度值"})
        self.assertNotIn("R17", [item["code"] for item in findings])

    def test_r17_skips_range_end_devices(self):
        findings, _ = self.review("LD X0", "OUT Y0", "RST Y0 Y100",
                                  comments={"X0": "启动按钮", "Y0": "指示灯"})
        self.assertNotIn("R17", [item["code"] for item in findings])

    def test_r17_does_not_report_commented_outputs(self):
        findings, _ = self.review("LD X0", "OUT Y0",
                                  comments={"X0": "启动按钮", "Y0": "指示灯"})
        self.assertNotIn("R17", [item["code"] for item in findings])

    def test_r17_ignores_internal_devices(self):
        """只管 Y——M/D/T 没注释不进 R17，那些不是 IO 分配表的行。"""
        findings, _ = self.review("LD X0", "OUT M0", "OUT D0",
                                  comments={"X0": "启动按钮"})
        self.assertNotIn("R17", [item["code"] for item in findings])

    def test_report_has_comment_coverage(self):
        rows = self.rows("LD X0", "OUT Y0",
                         comments={"X0": "启动按钮", "Y0": "指示灯"})
        text = self.mod.format_report("x.gx3", {}, rows,
                                      {"X0": "启动按钮", "Y0": "指示灯"})
        self.assertIn("注释覆盖率", text)
        self.assertIn("100.0%（2/2", text)

    def test_report_coverage_excludes_system_devices(self):
        """系统软元件不算进分母——否则覆盖率永远接近 100%。"""
        comments = {"SM8000": "始终ON", "X0": "启动按钮"}
        rows = self.rows("LD X0", "AND SM8000", "OUT Y0", comments=comments)
        text = self.mod.format_report("x.gx3", {}, rows, comments)
        self.assertIn("50.0%（1/2", text)

    # -- SFC / STL 步进结构（1.43.0）--------------------------------

    #: 结构完整的 SFC 流程：每步都有转移、有 `RETSTL`、`SET` 目标都存在。
    #: 照抄 `三菱顺序控制.gx3` 的真实结构（那是全库唯一有 SFC 的工程）。
    SFC_OK = ("LD M0", "SET S0",
              "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S1",
              "STL S1", "LD X1", "OUT Y1", "LD M2", "SET S0",
              "RETSTL", "END")

    def test_sfc_steps_splits_by_stl(self):
        """步的范围是 `STL Sn` 到下一条 `STL`，`sets` 只收步内的 `SET Sn`。"""
        _, xref = self.review(*self.SFC_OK)
        steps, all_sets = self.mod.sfc_steps(xref)
        self.assertEqual([step["label"] for step in steps], ["S0", "S1"])
        self.assertEqual([target for _i, target in steps[0]["sets"]], ["S1"])
        self.assertEqual([target for _i, target in steps[1]["sets"]], ["S0"])
        # 步外那个 `LD M0` + `SET S0` 是初始激活，进 all_sets 不进任何 step
        self.assertEqual([target for _i, target in all_sets], ["S0", "S1", "S0"])

    def test_sfc_complete_flow_has_no_findings(self):
        findings, _ = self.review(*self.SFC_OK)
        self.assertEqual([item["code"] for item in findings], [])

    def test_r18_reports_intermediate_step_without_transition(self):
        findings, _ = self.review(
            "STL S0", "LD X0", "OUT Y0",
            "STL S1", "LD X1", "OUT Y1", "LD M2", "SET S0", "RETSTL")
        hit = [item for item in findings if item["code"] == "R18"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("S0", hit[0]["message"])
        self.assertNotIn("S1", hit[0]["message"])

    def test_r18_does_not_report_last_step(self):
        """最后一步不往外转移是正常写法——流程在那里结束。"""
        findings, _ = self.review(
            "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S1",
            "STL S1", "LD X1", "OUT Y1", "RETSTL")
        self.assertNotIn("R18", [item["code"] for item in findings])

    def test_r18_ignores_single_step(self):
        """只有一个步时谈不上「中间步」。"""
        findings, _ = self.review("STL S0", "LD X0", "OUT Y0", "RETSTL")
        self.assertNotIn("R18", [item["code"] for item in findings])

    def test_r18_does_not_count_set_m_as_transition(self):
        """`SET M0` 不是步转移，只有 `SET Sn` 才算。"""
        findings, _ = self.review(
            "STL S0", "LD X0", "OUT Y0", "LD X2", "SET M0",
            "STL S1", "LD X1", "OUT Y1", "RETSTL")
        self.assertIn("R18", [item["code"] for item in findings])

    def test_r19_reports_missing_retstl(self):
        findings, _ = self.review(
            "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S1",
            "STL S1", "LD X1", "OUT Y1")
        hit = [item for item in findings if item["code"] == "R19"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("第 1 条 STL S0", hit[0]["evidence"])

    def test_r19_accepts_plain_ret(self):
        """`RET` 也能让 LD 点返回左母线——只有 `STL` 在场时才算 SFC 结束。"""
        findings, _ = self.review(
            "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S1",
            "STL S1", "LD X1", "OUT Y1", "RET")
        self.assertNotIn("R19", [item["code"] for item in findings])

    def test_r19_does_not_report_without_stl(self):
        """普通梯形图里的 `RET`/无 `RET` 都不归 R19 管。"""
        findings, _ = self.review("LD X0", "OUT Y0")
        self.assertNotIn("R19", [item["code"] for item in findings])

    def test_r20_reports_set_to_undefined_step(self):
        findings, _ = self.review(
            "LD M0", "SET S0",
            "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S5", "RETSTL")
        hit = [item for item in findings if item["code"] == "R20"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("S5", hit[0]["message"])
        self.assertNotIn("S0", hit[0]["message"])

    def test_r20_counts_set_outside_steps(self):
        """步外的 `SET S9`（初始激活）目标不存在，流程从第一步就断。"""
        findings, _ = self.review(
            "LD M0", "SET S9",
            "STL S0", "LD X0", "OUT Y0", "LD M1", "SET S0", "RETSTL")
        hit = [item for item in findings if item["code"] == "R20"]
        self.assertEqual(len(hit), 1)
        self.assertIn("S9", hit[0]["message"])

    def test_r20_does_not_report_without_stl(self):
        """没有 `STL` 时 `SET S0` 只是个普通位操作，不是步跳转。"""
        findings, _ = self.review("LD M0", "SET S0")
        self.assertNotIn("R20", [item["code"] for item in findings])

    # -- 主控 MC / MCR（1.44.0）-------------------------------------

    #: `三菱主控嵌套.gx3` 的真实结构：N0 里套 N1，后开先闭。
    MC_NESTED = ("LD X0", "MC N0 M0", "LD SM8013", "OUT Y0", "LD X1",
                 "MC N1 M1", "LD SM8013", "OUT Y1", "MCR N1", "MCR N0", "END")

    #: `三菱主控未嵌套.gx3` 的真实结构：两个独立主控区都用 N0。
    #: 手册明确「不嵌套时 N0 可无限次使用」，这是合法的。
    MC_FLAT = ("LD X0", "MC N0 M0", "LD SM8013", "OUT Y0", "MCR N0",
               "LD X1", "MC N0 M1", "LD SM8013", "OUT Y1", "MCR N0", "END")

    def test_mc_nested_real_structure_has_no_findings(self):
        """照抄真实工程：N0 套 N1、逆序闭合，三项全零。"""
        findings, _ = self.review(*self.MC_NESTED)
        self.assertEqual([item["code"] for item in findings], [])

    def test_mc_flat_real_structure_has_no_findings(self):
        """不嵌套时重复用 N0 是合法的——这是 `三菱主控未嵌套.gx3` 的写法。"""
        findings, _ = self.review(*self.MC_FLAT)
        self.assertEqual([item["code"] for item in findings], [])

    def test_mc_frames_records_depth_and_pairing(self):
        _, xref = self.review(*self.MC_NESTED)
        frames, orphans, errors = self.mod.mc_frames(xref)
        self.assertEqual([frame["level"] for frame in frames], ["N0", "N1"])
        self.assertEqual([frame["depth"] for frame in frames], [0, 1])
        self.assertEqual(frames[0]["device"], "M0")
        self.assertIsNotNone(frames[0]["mcr_index"])
        self.assertEqual(orphans, [])
        self.assertEqual(errors, [])

    def test_r21_reports_mc_without_mcr(self):
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD SM8013", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R21"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("N0", hit[0]["message"])
        self.assertEqual(hit[0]["evidence"], ["第 2 条 MC N0 M0"])

    def test_r21_reports_inner_mc_unclosed(self):
        """内层没闭合：只缺 `MCR N1` 时，归因必须是 `MC N1` 而不是外层。"""
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD X1", "MC N1 M1",
            "LD SM8013", "OUT Y1", "MCR N1")
        hit = [item for item in findings if item["code"] == "R21"]
        self.assertEqual(len(hit), 1)
        self.assertIn("N0", hit[0]["message"])
        self.assertEqual(hit[0]["evidence"], ["第 2 条 MC N0 M0"])

    def test_r21_reports_extra_mcr(self):
        findings, _ = self.review("LD X0", "MCR N0", "OUT Y0")
        hit = [item for item in findings if item["code"] == "R21"]
        self.assertEqual(len(hit), 1)
        self.assertIn("找不到对应的 `MC`", hit[0]["message"])

    def test_r22_reports_crossed_close(self):
        """`MCR N0` 想闭外层，但最内层是 N1——必须后开先闭。"""
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD X1", "MC N1 M1",
            "LD SM8013", "OUT Y1", "MCR N0", "MCR N1")
        hit = [item for item in findings if item["code"] == "R22"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        # 交叉闭合会连带出第二条（后面那个 `MCR N1` 也闭错了），改法只有一种
        self.assertEqual(len(hit[0]["evidence"]), 2)
        self.assertIn("第 7 条 MCR N0", hit[0]["evidence"][0])
        self.assertIn("先 `MCR N1` 再 `MCR N0`", hit[0]["evidence"][0])

    def test_r22_reports_skipped_level(self):
        """N0 之后直接开 N2——跳级。"""
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD X1", "MC N2 M2",
            "LD SM8013", "OUT Y1", "MCR N2", "MCR N0")
        hit = [item for item in findings if item["code"] == "R22"]
        self.assertEqual(len(hit), 1)
        self.assertIn("第 2 层应开 `N1`，不是 `N2`", hit[0]["evidence"][0])

    def test_r22_reports_level_out_of_range(self):
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD SM8013", "OUT Y0", "MCR N9")
        hit = [item for item in findings if item["code"] == "R22"]
        self.assertEqual(len(hit), 1)
        self.assertIn("超出 `N0`–`N7`", hit[0]["evidence"][0])

    def test_r22_says_no_active_mc_when_level_has_none(self):
        """级号在范围内但栈里没有对应 `MC`——不能说「先 MCR 内层再外层」。"""
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD SM8013", "OUT Y0", "MCR N5")
        hit = [item for item in findings if item["code"] == "R22"]
        self.assertEqual(len(hit), 1)
        self.assertIn("栈里没有活动的 `MC N5`", hit[0]["evidence"][0])
        self.assertNotIn("后开先闭", hit[0]["evidence"][0])

    def test_r21_suppressed_when_level_mismatched(self):
        """级号写错会把外层弹掉，剩下的「未闭合」只是后果，别重复报。"""
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD X1", "MC N1 M1",
            "LD SM8013", "OUT Y1", "MCR N0", "MCR N0")
        codes = [item["code"] for item in findings]
        self.assertIn("R22", codes)
        self.assertNotIn("R21", codes)

    def test_r23_reports_special_relay_as_mc_contact(self):
        findings, _ = self.review(
            "LD X0", "MC N0 SM8000", "LD SM8013", "OUT Y0", "MCR N0")
        hit = [item for item in findings if item["code"] == "R23"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("SM8000", hit[0]["message"])

    def test_r23_accepts_normal_relay(self):
        findings, _ = self.review(
            "LD X0", "MC N0 M0", "LD SM8013", "OUT Y0", "MCR N0")
        self.assertNotIn("R23", [item["code"] for item in findings])

    def test_mc_checks_silent_without_mc(self):
        """普通程序里没有 `MC`，三项都不该出声。"""
        findings, _ = self.review("LD X0", "OUT Y0")
        self.assertFalse({item["code"] for item in findings} & {"R21", "R22", "R23"})

    # -- 参数组（1.45.0）-------------------------------------------

    @staticmethod
    def param(name, digest, size=100, records=3):
        return {"entry": "%s.w3pa" % digest[:8], "names": [name] if name else [],
                "size": size, "sha256": digest, "records": records}

    def test_param_signature_keys_by_group_name(self):
        """按组名配对，不按文件名——文件名是随机哈希，重存一次就可能变。"""
        signature = self.mod.param_signature(
            [self.param("AnalogInput", "a" * 64)])
        self.assertEqual(signature, {"AnalogInput": "a" * 64})

    def test_param_signature_skips_unnamed_entries(self):
        """没有组名就没有稳定标识，配不上就是配不上，不猜。"""
        self.assertEqual(self.mod.param_signature([self.param(None, "b" * 64)]), {})

    def test_diff_reports_changed_param_group(self):
        old = {"programs": {}, "params": {"AnalogInput": "a" * 64}}
        new = {"programs": {}, "params": {"AnalogInput": "c" * 64}}
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual(result["params"]["changed"], [{"name": "AnalogInput"}])
        self.assertEqual(result["params"]["added"], [])
        self.assertEqual(result["params"]["removed"], [])

    def test_diff_reports_added_and_removed_param_group(self):
        old = {"programs": {}, "params": {"Old": "a" * 64}}
        new = {"programs": {}, "params": {"New": "b" * 64}}
        result = self.mod.diff_snapshots(old, new)
        self.assertEqual([item["name"] for item in result["params"]["added"]], ["New"])
        self.assertEqual([item["name"] for item in result["params"]["removed"]], ["Old"])

    def test_format_diff_marks_group_without_decodable_values(self):
        """组变了但对不出逐项值时，要说「没对出来」，不能装作没有变化。"""
        result = {"programs": {"added": [], "removed": [], "changed": []},
                  "devices": {"added": [], "removed": [], "changed": []},
                  "findings": {"added": [], "removed": []},
                  "instructions": [], "params": {"added": [], "removed": [],
                                                 "changed": [{"name": "HighSpeedIO"}],
                                                 "details": []},
                  "summary": {"programs": (1, 1), "instructions": (5, 5),
                              "rungs": (1, 1), "devices": (1, 1),
                              "findings": {level: (0, 0) for level in self.mod.LEVELS}}}
        text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("参数组变化", text)
        self.assertIn("HighSpeedIO", text)
        self.assertIn("差异在更深的嵌套结构里，未解", text)

    def test_report_lists_param_groups_without_values(self):
        rows = self.rows("LD X0", "OUT Y0")
        meta = {"params": [self.param("AnalogInput", "a" * 64, 2324, 29)]}
        text = self.mod.format_report("x.gx3", meta, rows)
        self.assertIn("五、参数与工程数据", text)
        self.assertIn("AnalogInput", text)
        self.assertIn("2324 字节", text)
        self.assertIn("--params <组名>", text)

    def test_report_skips_empty_param_entries(self):
        """0 字节 0 记录的 `.w3pa` 不含任何信息，列出来只是噪音。

        实测 `三菱运料系统.gx3` 的 20 个 `.w3pa` 里有两个是空的，报告里会多出
        两行「（无组名） ｜ 0 字节 ｜ 0」。
        """
        rows = self.rows("LD X0", "OUT Y0")
        meta = {"params": [self.param("AnalogInput", "a" * 64, 2324, 29),
                           self.param(None, "b" * 64, 0, 0)]}
        text = self.mod.format_report("x.gx3", meta, rows)
        self.assertIn("AnalogInput", text)
        self.assertNotIn("0 字节", text)

    def test_report_says_so_when_no_param_groups(self):
        """全是空 `.w3pa` 时不能说「空表」，要说明为什么没有。"""
        rows = self.rows("LD X0", "OUT Y0")
        meta = {"params": [self.param(None, "b" * 64, 0, 0)]}
        text = self.mod.format_report("x.gx3", meta, rows)
        self.assertIn("没有可读的参数组", text)

    def test_format_params_prints_entry_and_note(self):
        meta = {"params": [self.param("AnalogInput", "a" * 64, 2324, 29)]}
        text = self.mod.format_params("x.gx3", meta)
        self.assertIn("AnalogInput", text)
        self.assertIn("共 1 个（具名 1 个）", text)
        self.assertIn("组名是文件里的明文", text)

    # -- `--json` 的体量与取值通道（1.103.3）-----------------------

    def _mini_project(self):
        """一个最小 `.gx3`：一条梯级，够跑通 `main()` 的参数通道。"""
        rows = [TraceSignalTests.mil(["A", "X", "OUT", "Y"],
                                     [TraceSignalTests.lct("l", 0),
                                      TraceSignalTests.cl(0)])]
        return _build_gx3(self, [("p1", rows)])

    def _run(self, path, *extra):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            code = self.mod.main(["--project", str(path), *extra])
        return code, buf.getvalue()

    def test_meta_for_json_strips_param_items_by_default(self):
        """单工程 `--json` 默认不带参数值：那一块占正文 79%。"""
        group = self.param_group("AnalogInput", [self.param_item(0x1bbd, 1)])
        meta = {"model": "FX5U", "params": [group]}
        projected = self.mod.meta_for_json(meta)
        self.assertEqual(sorted(projected["params"][0]),
                         ["entry", "names", "records", "sha256", "size"])
        self.assertEqual(projected["model"], "FX5U")
        # 原对象不能被改——审查函数（R24/R25）在投影之前已经跑完，但报告、
        # `--params`、`--csv` 都还在用完整 `meta`。
        self.assertIn("items", meta["params"][0])

    def test_meta_for_json_full_keeps_items(self):
        group = self.param_group("AnalogInput", [self.param_item(0x1bbd, 1)])
        meta = {"params": [group]}
        self.assertIn("items", self.mod.meta_for_json(meta, full=True)["params"][0])

    def test_meta_for_json_without_params_is_untouched(self):
        meta = {"model": "FX5U", "unit": "FX5U", "params": []}
        self.assertEqual(self.mod.meta_for_json(meta), meta)

    def test_param_detail_json_matches_text_selection(self):
        """结构化版与文本版**同一套选组判据**（`_param_hits`），不是两套。"""
        group = self.param_group("AnalogInput", [self.param_item(0x1bbd, 1)])
        names = {0x1bbd: "NID_ADChange_01"}
        with patch.object(self.mod.param_db, "node_names", return_value=names), \
                patch.object(self.mod.param_db, "item_kinds", return_value={}):
            payload = self.mod.param_detail_json("x.gx3", [group], "AnalogInput")
        self.assertEqual(payload["groups"][0]["entry"], "aaaa.w3pa")
        item = payload["groups"][0]["items"][0]
        self.assertEqual(item["name"], "NID_ADChange_01")
        self.assertIn("text", item)
        self.assertIn("changed", item)

    def test_param_detail_json_unknown_group_lists_known(self):
        payload = self.mod.param_detail_json(
            "x.gx3", [self.param_group("AnalogInput", [])], "NOSUCH")
        self.assertEqual(payload["groups"], [])
        self.assertIn("AnalogInput", payload["known"])
        self.assertIn("找不到参数组", payload["error"])

    def test_default_json_omits_param_items(self):
        """CLI 级：`--json` 的 `meta.params` 只有元信息，`--full` 才带值。"""
        path = self._mini_project()
        group = self.param_group("AnalogInput", [self.param_item(0x1bbd, 1)])
        with patch.object(self.mod.container_mod.Container, "param_groups",
                          return_value=[group]):
            code, out = self._run(path, "--json")
            self.assertEqual(code, 0)
            keys = sorted(json.loads(out)["meta"]["params"][0])
            self.assertEqual(keys, ["entry", "names", "records", "sha256", "size"])
            code, out = self._run(path, "--json", "--full")
            self.assertIn("items", json.loads(out)["meta"]["params"][0])

    def test_params_unknown_group_exits_2(self):
        """组名给错是**参数错**，不是「有发现」——原来退 0 或 1 取决于审查结果。"""
        path = self._mini_project()
        code, out = self._run(path, "--params", "NOSUCH")
        self.assertEqual(code, 2)
        self.assertIn("找不到参数组", out)

    def test_params_unknown_group_json_exits_2_with_structure(self):
        path = self._mini_project()
        code, out = self._run(path, "--params", "NOSUCH", "--json")
        self.assertEqual(code, 2)
        data = json.loads(out)
        self.assertEqual(data["exit_code"], 2)
        self.assertIn("找不到参数组", data["error"])
        self.assertEqual(data["groups"], [])

    def test_format_params_skips_empty_entries(self):
        """终端列表也要跳过空的 `.w3pa`——1.68.0 只改了报告，终端还列着。

        `三菱运料系统.gx3` 的 20 个 `.w3pa` 里有两个是 0 字节 0 条，`--params`
        会照样打两行「（无组名） 0 字节 0 条」，和报告的口径不一致。
        """
        meta = {"params": [self.param("AnalogInput", "a" * 64, 2324, 29),
                           self.param(None, "b" * 64, 0, 0)]}
        text = self.mod.format_params("x.gx3", meta)
        self.assertIn("AnalogInput", text)
        self.assertNotIn("0 字节", text)
        # 抬头报文件总数（那是事实），空文件数单说——否则「共 2 个」下面只列
        # 一行，读的人会以为丢了一行。
        self.assertIn("共 2 个（具名 1 个，1 个空文件未列出）", text)

    def test_format_params_says_so_when_all_empty(self):
        meta = {"params": [self.param(None, "b" * 64, 0, 0)]}
        text = self.mod.format_params("x.gx3", meta)
        self.assertIn("全是空的", text)
        self.assertNotIn("0 字节", text)

    # -- 参数值解码（1.46.0）---------------------------------------

    @staticmethod
    def param_group(name, items, entry="aaaa.w3pa", size=100):
        return {"entry": entry, "names": [name] if name else [], "size": size,
                "sha256": "a" * 64, "records": len(items), "items": items}

    @staticmethod
    def param_item(node, value, slots=None, elements=None):
        return {"node": node,
                "layout": "array" if elements is not None else "scalar",
                "width": 4 if value is not None and value > 255 else 1,
                "value": value, "elements": elements or {},
                "slots": slots or {1: 1, 2: 0, 3: 0, 4: 0},
                "strings": []}

    def test_format_param_detail_shows_names_and_values(self):
        group = self.param_group("AnalogInput", [
            self.param_item(0x1bbd, 1), self.param_item(0x1bc1, 1000)])
        names = {0x1bbd: "NID_ADChange_01", 0x1bc1: "NID_AVG_Num_01"}
        with patch.object(self.mod.param_db, "node_names", return_value=names):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                text = self.mod.format_param_detail("x.gx3", [group], "AnalogInput")
        self.assertIn("NID_ADChange_01", text)
        self.assertIn("1000", text)

    def test_format_param_detail_marks_group_record(self):
        """组本身那条记录的值是组头字段，不能混成「有个参数等于 11」。"""
        group = self.param_group("AnalogInput", [self.param_item(0x1bbc, 11)])
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1bbc: "NID_AnalogInput"}):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                text = self.mod.format_param_detail("x.gx3", [group], "AnalogInput")
        self.assertIn("组记录", text)
        self.assertNotIn("        11", text)

    def test_format_param_detail_unknown_group_lists_known(self):
        group = self.param_group("AnalogInput", [self.param_item(0x1bbd, 1)])
        text = self.mod.format_param_detail("x.gx3", [group], "NoSuchGroup")
        self.assertIn("找不到参数组", text)
        self.assertIn("AnalogInput", text)

    def test_format_param_detail_matches_partial_name(self):
        group = self.param_group("InputAnswerTime", [self.param_item(0x1, 9)])
        with patch.object(self.mod.param_db, "node_names", return_value={}):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                text = self.mod.format_param_detail("x.gx3", [group], "answer")
        self.assertIn("InputAnswerTime", text)
        self.assertIn("0x0001", text)

    def test_diff_reports_param_value_change(self):
        old = {"programs": {}, "params": {"AnalogInput": "a" * 64},
               "param_items": {"AnalogInput": {"7101": {"value": 0, "slots": {}}}}}
        new = {"programs": {}, "params": {"AnalogInput": "c" * 64},
               "param_items": {"AnalogInput": {"7101": {"value": 1, "slots": {}}}}}
        result = self.mod.diff_snapshots(old, new)
        details = result["params"]["details"]
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["field"], "value")
        self.assertEqual((details[0]["before"], details[0]["after"]), (0, 1))

    def test_diff_reports_param_slot_change(self):
        """标量没变、槽变了也要报——`HighSpeedIO` 就是这种。"""
        old = {"programs": {}, "params": {"HighSpeedIO": "a" * 64},
               "param_items": {"HighSpeedIO": {"7101": {"value": 0,
                                                        "slots": {"1": 32}}}}}
        new = {"programs": {}, "params": {"HighSpeedIO": "c" * 64},
               "param_items": {"HighSpeedIO": {"7101": {"value": 0,
                                                        "slots": {"1": 9675}}}}}
        result = self.mod.diff_snapshots(old, new)
        details = result["params"]["details"]
        self.assertEqual(details[0]["field"], "slot")
        self.assertEqual(details[0]["index"], "1")

    def test_diff_skips_param_details_for_unchanged_group(self):
        same = {"AnalogInput": {"7101": {"value": 0, "slots": {}}}}
        old = {"programs": {}, "params": {"AnalogInput": "a" * 64},
               "param_items": same}
        new = {"programs": {}, "params": {"AnalogInput": "a" * 64},
               "param_items": same}
        self.assertEqual(self.mod.diff_snapshots(old, new)["params"]["details"], [])

    # -- 数组参数（1.47.0）-----------------------------------------

    def test_param_value_text_renders_array(self):
        item = self.param_item(0x396d, None, elements={0: 9, 1: 9, 2: 32})
        self.assertEqual(self.mod._param_value_text(item), "3 项  9 9 32")

    def test_param_value_text_truncates_long_array(self):
        item = self.param_item(0x396d, None,
                               elements={index: index for index in range(16)})
        text = self.mod._param_value_text(item)
        self.assertIn("16 项", text)
        self.assertTrue(text.endswith("…"))

    def test_param_value_text_collapses_uniform_array(self):
        """16 个元素全一样就写「全是 9」——铺 16 个 9 只是刷屏。"""
        item = self.param_item(0x396d, None,
                               elements={index: 9 for index in range(16)})
        self.assertEqual(self.mod._param_value_text(item), "16 项 全是 9")

    def test_param_value_text_lists_combobool_positions(self):
        """8 个通道只开 1 个：报「是：[0]」，不铺「是 否 否 否 …」。"""
        elements = {index: 0 for index in range(8)}
        elements[0] = 1
        item = self.param_item(0x396d, None, elements=elements)
        self.assertEqual(self.mod._param_value_text(item, "ComboBool", "0"),
                         "8 项 是：[0]")

    def test_param_value_text_marks_list_layout(self):
        item = {"node": 1, "layout": "list", "width": 4, "value": None,
                "elements": {}, "slots": {}, "strings": []}
        self.assertEqual(self.mod._param_value_text(item), "（列表）")

    def test_format_param_detail_renders_array_elements(self):
        group = self.param_group("HighSpeedIO", [
            self.param_item(0x396d, None, elements={0: 32, 1: 9675})])
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x396d: "NID_HSIO_ICheck_Interrupt_Rise"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_HSIO_ICheck_Interrupt_Rise":
                                            {"kind": "String", "default": " "}}):
                text = self.mod.format_param_detail("x.gx3", [group], "HighSpeedIO")
        self.assertIn("NID_HSIO_ICheck_Interrupt_Rise", text)
        self.assertIn("2 项", text)
        # 类型是 String 时元素是字符：`0x25cb` 要显示成 `○`，不是 9675。
        self.assertIn("[1]=○", text)
        self.assertNotIn("9675", text)

    def test_diff_reports_param_element_change(self):
        old = {"programs": {}, "params": {"HighSpeedIO": "a" * 64},
               "param_items": {"HighSpeedIO": {"14699": {
                   "value": None, "slots": {}, "elements": {"0": 32, "1": 32}}}}}
        new = {"programs": {}, "params": {"HighSpeedIO": "c" * 64},
               "param_items": {"HighSpeedIO": {"14699": {
                   "value": None, "slots": {}, "elements": {"0": 9675, "1": 32}}}}}
        result = self.mod.diff_snapshots(old, new)
        details = result["params"]["details"]
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["field"], "element")
        self.assertEqual(details[0]["index"], "0")
        self.assertEqual((details[0]["before"], details[0]["after"]), (32, 9675))

    def test_format_diff_labels_element_with_brackets(self):
        result = {"programs": {"added": [], "removed": [], "changed": []},
                  "devices": {"added": [], "removed": [], "changed": []},
                  "findings": {"added": [], "removed": []},
                  "instructions": [],
                  "params": {"added": [], "removed": [],
                             "changed": [{"name": "HighSpeedIO"}],
                             "details": [{"group": "HighSpeedIO", "node": 14699,
                                          "field": "element", "index": "0",
                                          "before": 32, "after": 9675}]},
                  "summary": {"programs": (1, 1), "instructions": (5, 5),
                              "rungs": (1, 1), "devices": (1, 1),
                              "findings": {level: (0, 0) for level in self.mod.LEVELS}}}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={14699: "NID_HSIO_ICheck_Interrupt_Rise"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_HSIO_ICheck_Interrupt_Rise":
                                            {"kind": "String", "default": " "}}):
                text = self.mod.format_diff("a.gx3", "b.gx3", result)
        self.assertIn("NID_HSIO_ICheck_Interrupt_Rise[0]", text)
        # 差异也要按类型渲染：勾选表的 32→9675 是「空格 → ○」，不能原样报数字。
        self.assertIn("（空） → ○", text)

    def test_param_db_missing_file_returns_empty(self):
        """没装 GX Works3（或指错路径）时退化成空字典，不能抛异常。"""
        self.assertEqual(self.mod.param_db.node_names("/no/such/ParameterDB.db"), {})
        self.assertEqual(self.mod.param_db.item_types("/no/such/ParameterDB.db"), {})
        self.assertEqual(self.mod.param_db.item_kinds("/no/such/ParameterDB.db"), {})
        self.assertIsNone(self.mod.param_db.find("/no/such/ParameterDB.db"))

    # -- 参数库缓存（1.58.0）---------------------------------------

    def test_param_db_node_names_cached_per_file_stamp(self):
        """同一个库只读一次：一次审查要问三遍，23 个工程就是 69 遍全表扫描。"""
        db = self.mod.param_db
        db._node_names_cached.cache_clear()
        with patch.object(db, "find", return_value="X:/fake/ParameterDB.db"), \
                patch.object(db, "_stamp", return_value=(1, 100)), \
                patch.object(db, "_read_node_names", return_value={1: "N1"}) as reader:
            first = db.node_names()
            second = db.node_names()
        self.assertEqual(first, {1: "N1"})
        self.assertEqual(second, {1: "N1"})
        self.assertEqual(reader.call_count, 1)

    def test_param_db_cache_invalidates_when_file_changes(self):
        """库被重写（指纹变）时必须重读，不能一直用旧表。"""
        db = self.mod.param_db
        db._node_names_cached.cache_clear()
        with patch.object(db, "find", return_value="X:/fake/ParameterDB.db"), \
                patch.object(db, "_stamp", side_effect=[(1, 100), (2, 100)]), \
                patch.object(db, "_read_node_names",
                             side_effect=[{1: "A"}, {1: "B"}]) as reader:
            self.assertEqual(db.node_names(), {1: "A"})
            self.assertEqual(db.node_names(), {1: "B"})
        self.assertEqual(reader.call_count, 2)

    def test_param_db_returns_fresh_top_level_dict(self):
        """缓存的是内部表；调用方改返回值不能污染下一次查询。"""
        db = self.mod.param_db
        db._node_names_cached.cache_clear()
        with patch.object(db, "find", return_value="X:/fake.db"), \
                patch.object(db, "_stamp", return_value=(1, 1)), \
                patch.object(db, "_read_node_names", return_value={1: "A"}):
            first = db.node_names()
            first[2] = "B"
            second = db.node_names()
        self.assertEqual(second, {1: "A"})

    def test_param_db_item_kinds_cached_per_series(self):
        """系列不同不能共用缓存：同一节点的默认值本来就按系列变。"""
        db = self.mod.param_db
        db._item_kinds_cached.cache_clear()

        def reader(_db, series):
            return {series: series}

        with patch.object(db, "find", return_value="X:/fake.db"), \
                patch.object(db, "_stamp", return_value=(1, 1)), \
                patch.object(db, "_read_item_kinds", side_effect=reader) as spy:
            self.assertEqual(db.item_kinds(series="FX"), {"FX": "FX"})
            self.assertEqual(db.item_kinds(series="FX"), {"FX": "FX"})
            self.assertEqual(db.item_kinds(series="R"), {"R": "R"})
        self.assertEqual(spy.call_count, 2)

    # -- R24 参数 × 程序交叉核对（1.50.0）--------------------------

    ANALOG_META = {"model": "FX5U-32MR/ES", "params": []}

    def analog_meta(self, ad1, ad2, da=1):
        """造一份带 AnalogInput / AnalogOutput 逐项值的 meta。"""
        nodes = {0x1001: "NID_ADChange_01", 0x1002: "NID_ADChange_02",
                 0x1003: "NID_DAChange"}
        items = [self.param_item(0x1001, ad1), self.param_item(0x1002, ad2),
                 self.param_item(0x1003, da)]
        groups = [self.param_group("AnalogInput", items[:2]),
                  self.param_group("AnalogOutput", items[2:])]
        return {"model": "FX5U-32MR/ES", "params": groups}, nodes

    def analog_kinds(self):
        return {"NID_ADChange_01": {"kind": "ComboBool", "default": "1"},
                "NID_ADChange_02": {"kind": "ComboBool", "default": "1"},
                "NID_DAChange": {"kind": "ComboBool", "default": "1"}}

    def test_analog_config_reads_enable_flags(self):
        meta, nodes = self.analog_meta(0, 1)
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value=self.analog_kinds()):
                config = self.mod.analog_config(meta)
        self.assertFalse(config["SD6020"]["enabled"])
        self.assertTrue(config["SD6060"]["enabled"])
        self.assertEqual(config["SD6020"]["channel"], "模拟量输入通道 1")
        self.assertEqual(config["SD6020"]["direction"], "A/D")

    def test_analog_config_skips_unknown_model(self):
        """SD 地址随型号变，认不出型号就不判——猜错会给出错的改法。"""
        meta, nodes = self.analog_meta(0, 1)
        meta["model"] = "R04CPU"
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                self.assertEqual(self.mod.analog_config(meta), {})

    def test_analog_config_skips_missing_node(self):
        """参数里没有该节点（比如这个型号没有模拟量）就不判。"""
        meta = {"model": "FX5U-32MR/ES", "params": []}
        with patch.object(self.mod.param_db, "node_names", return_value={}):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                self.assertEqual(self.mod.analog_config(meta), {})

    def test_analog_config_requires_combobool(self):
        """类型不是 ComboBool 的项不能按 0/1 解释。"""
        meta, nodes = self.analog_meta(0, 1)
        kinds = self.analog_kinds()
        kinds["NID_ADChange_01"] = {"kind": "UInteger", "default": "1"}
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            with patch.object(self.mod.param_db, "item_kinds", return_value=kinds):
                self.assertNotIn("SD6020", self.mod.analog_config(meta))

    def test_check_analog_disabled_flags_used_disabled_channel(self):
        analog = {"SD6020": {"channel": "模拟量输入通道 1", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": False}}
        findings, _ = self.review("MOV SD6020 D0", analog=analog)
        self.assertEqual([item["code"] for item in findings], ["R24"])
        self.assertEqual(findings[0]["level"], "warn")
        self.assertIn("MOV SD6020 D0", findings[0]["evidence"][0])

    def test_check_analog_disabled_silent_when_enabled(self):
        analog = {"SD6020": {"channel": "模拟量输入通道 1", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": True}}
        self.assertNotIn("R24", self.codes("MOV SD6020 D0", analog=analog))

    def test_check_analog_disabled_silent_without_config(self):
        """解不出参数时不能凭空报——22 个没动过模拟量的工程都是这种情况。"""
        self.assertNotIn("R24", self.codes("MOV SD6020 D0"))

    def test_check_analog_disabled_hints_swapped_channel(self):
        """「开着的那个没人读」是最可能的真相：通道配反，不是漏配。"""
        analog = {"SD6020": {"channel": "模拟量输入通道 1", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": False},
                  "SD6060": {"channel": "模拟量输入通道 2", "node": "NID_ADChange_02",
                             "direction": "A/D", "enabled": True}}
        findings, _ = self.review("MOV SD6020 D0", analog=analog)
        self.assertIn("通道配反", findings[0]["message"])
        self.assertIn("SD6060", findings[0]["message"])

    def test_check_analog_disabled_no_swap_hint_when_other_unused_disabled(self):
        """另一路也是关的，就不是「配反」，不该给这个提示。"""
        analog = {"SD6020": {"channel": "模拟量输入通道 1", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": False},
                  "SD6060": {"channel": "模拟量输入通道 2", "node": "NID_ADChange_02",
                             "direction": "A/D", "enabled": False}}
        findings, _ = self.review("MOV SD6020 D0", analog=analog)
        self.assertNotIn("通道配反", findings[0]["message"])

    def test_check_analog_disabled_covers_da(self):
        """DA 侧同一判据：写了 SD6180 但 D/A 转换被禁止。

        **这一支在全库 23 个工程里零样本**（没有一份用过 `SD6180`），只有这条
        夹具。措辞必须和 A/D 分开：输入关掉是「读到无效值」，输出关掉是「写出
        去的不会真的变成电压/电流」——原来一句「读到/写进的值无效」两头都糊。
        """
        analog = {"SD6180": {"channel": "模拟量输出通道 1", "node": "NID_DAChange",
                             "direction": "D/A", "enabled": False}}
        findings, _ = self.review("MOV D0 SD6180", analog=analog)
        self.assertEqual(findings[0]["code"], "R24")
        self.assertIn("D/A", findings[0]["message"])
        self.assertIn("不会真正输出", findings[0]["message"])
        self.assertNotIn("读到的是无效值", findings[0]["message"])

    def test_check_analog_disabled_ad_says_read_is_invalid(self):
        analog = {"SD6020": {"channel": "模拟量输入通道 1", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": False}}
        findings, _ = self.review("MOV SD6020 D0", analog=analog)
        self.assertIn("读到的是无效值", findings[0]["message"])
        self.assertNotIn("不会真正输出", findings[0]["message"])

    def test_review_puts_analog_on_xref(self):
        analog = {"SD6020": {"channel": "x", "node": "NID_ADChange_01",
                             "direction": "A/D", "enabled": False}}
        _, xref = self.review("LD X0", analog=analog)
        self.assertEqual(xref.analog, analog)

    # -- 默认值对比的 CPU 系列维度（1.49.0）------------------------

    def test_series_of_model_reads_prefix(self):
        """型号串的首字母就是产品系列——FX5U 是 FX、R04CPU 是 R。"""
        self.assertEqual(self.mod._series_of("FX5U-32MR/ES"), "FX")
        self.assertEqual(self.mod._series_of("FX3U-48MT"), "FX")
        self.assertEqual(self.mod._series_of("R04CPU"), "R")
        self.assertEqual(self.mod._series_of("L02CPU"), "L")
        self.assertIsNone(self.mod._series_of(""))

    def test_series_of_cpuid_separates_fm2_from_fx(self):
        """`FM2*` 也以 F 开头，但那是另一条产品线，不能并进 FX。"""
        self.assertEqual(self.mod.param_db.series_of_cpuid("FX5UCPU"), "FX")
        self.assertEqual(self.mod.param_db.series_of_cpuid("FSeriesGroup"), "FX")
        self.assertEqual(self.mod.param_db.series_of_cpuid("R04CPU"), "R")
        self.assertEqual(self.mod.param_db.series_of_cpuid("LHSeriesGroup"), "L")
        self.assertIsNone(self.mod.param_db.series_of_cpuid("FM2FLGroup"))
        self.assertIsNone(self.mod.param_db.series_of_cpuid(None))

    def test_param_changes_lists_only_changed_items(self):
        group = self.param_group("AnalogInput", [
            self.param_item(0x1BBD, 0), self.param_item(0x1BC1, 0)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        names = {0x1BBD: "NID_ADChange_01", 0x1BC1: "NID_AVG_Num_01"}
        kinds = {"NID_ADChange_01": {"kind": "ComboBool", "default": "1"},
                 "NID_AVG_Num_01": {"kind": "UInteger", "default": "0"}}
        with patch.object(self.mod.param_db, "node_names", return_value=names):
            with patch.object(self.mod.param_db, "item_kinds", return_value=kinds):
                changes = self.mod.param_changes(meta)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["name"], "NID_ADChange_01")
        self.assertEqual(changes[0]["default"], "1")
        self.assertEqual(changes[0]["group"], "AnalogInput")

    def test_param_changes_passes_series_from_model(self):
        """型号认得出系列就必须把 series 传下去，否则会拿 R 系列的默认值比 FX5。"""
        group = self.param_group("AnalogInput", [self.param_item(0x1BBD, 0)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBD: "NID_ADChange_01"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={}) as kinds:
                self.mod.param_changes(meta)
        kinds.assert_called_once_with(series="FX")

    def test_param_changes_skips_group_record(self):
        """组自己那条记录的值是组头字段，不能当成「改过的参数」。"""
        group = self.param_group("AnalogInput", [self.param_item(0x1BBC, 11)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBC: "NID_AnalogInput"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_AnalogInput":
                                            {"kind": "UInteger", "default": "0"}}):
                self.assertEqual(self.mod.param_changes(meta), [])

    def test_param_changes_empty_without_params(self):
        self.assertEqual(self.mod.param_changes({}), [])
        self.assertEqual(self.mod.param_changes({"params": []}), [])

    def test_csv_param_table_has_header_and_rows(self):
        group = self.param_group("AnalogInput", [self.param_item(0x1BBD, 0)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBD: "NID_ADChange_01"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_ADChange_01":
                                            {"kind": "ComboBool", "default": "1"}}):
                table = self.mod.csv_param_table(meta)
        self.assertEqual(table[0], ["参数组", "参数项", "类型", "当前值", "出厂默认"])
        self.assertEqual(len(table), 2)
        self.assertEqual(table[1][1], "NID_ADChange_01")
        self.assertEqual(table[1][4], "1")

    def test_export_csv_writes_param_table_only_with_meta(self):
        """没有 `.w3pa` 数据时不写「参数改动」表——凭空造空表会被读成「没改过」。"""
        rows = self.rows("LD X0", "OUT Y0")
        with tempfile.TemporaryDirectory() as target:
            without = self.mod.export_csv("demo.gx3", rows, None, target)
            self.assertEqual(len(without), 3)
            with_meta = self.mod.export_csv("demo.gx3", rows, None, target, {"params": []})
            self.assertEqual(len(with_meta), 4)
            self.assertEqual(with_meta[-1][0], "demo_参数改动.csv")

    def test_report_lists_param_changes(self):
        group = self.param_group("AnalogInput", [self.param_item(0x1BBD, 0)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBD: "NID_ADChange_01"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_ADChange_01":
                                            {"kind": "ComboBool", "default": "1"}}):
                text = self.mod.format_report(
                    "x.gx3", meta, self.rows("LD X0", "OUT Y0"))
        self.assertIn("### 参数改动清单", text)
        self.assertIn("`NID_ADChange_01`", text)
        self.assertIn("| 1 |", text)  # 组表里的「改动项」列

    def test_report_says_all_default_when_nothing_changed(self):
        group = self.param_group("AnalogInput", [self.param_item(0x1BBD, 1)])
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBD: "NID_ADChange_01"}):
            with patch.object(self.mod.param_db, "item_kinds",
                              return_value={"NID_ADChange_01":
                                            {"kind": "ComboBool", "default": "1"}}):
                text = self.mod.format_report(
                    "x.gx3", meta, self.rows("LD X0", "OUT Y0"))
        self.assertIn("参数全部为出厂默认值", text)
        self.assertNotIn("### 参数改动清单", text)

    def test_report_truncates_long_param_change_list(self):
        """改动项太多时要截断并指路，不能把审查结论挤到屏幕外。"""
        limit = self.mod.REPORT_PARAM_LIMIT
        items = [self.param_item(0x2000 + index, 0) for index in range(limit + 3)]
        group = self.param_group("AnalogInput", items)
        meta = {"model": "FX5U-32MR/ES", "params": [group]}
        names = {0x2000 + index: "NID_P%d" % index for index in range(limit + 3)}
        kinds = {name: {"kind": "UInteger", "default": "1"} for name in names.values()}
        with patch.object(self.mod.param_db, "node_names", return_value=names):
            with patch.object(self.mod.param_db, "item_kinds", return_value=kinds):
                text = self.mod.format_report(
                    "x.gx3", meta, self.rows("LD X0", "OUT Y0"))
        self.assertIn("还有 3 项未列出", text)

    # -- 按界面类型渲染（1.48.0）-----------------------------------

    def test_as_double_decodes_ieee754(self):
        """`NID_ObserveTime` 的 8 字节是 double 50.0，不是整数 4632233691727265792。"""
        self.assertEqual(self.mod._as_double(4632233691727265792), 50.0)
        self.assertEqual(self.mod._as_double(4647503709213818880), 500.0)

    def test_param_scalar_text_renders_timespan_as_double(self):
        """TimeSpan 必须解成 double，否则界面上「观察时间 50」会变成天文数字。"""
        text = self.mod._param_scalar_text(4632233691727265792, "TimeSpan", 8)
        self.assertEqual(text, "50")

    def test_param_scalar_text_keeps_non_integral_double(self):
        """非整数秒要保留小数，不能悄悄截断成 50。"""
        value = struct.unpack("<Q", struct.pack("<d", 50.5))[0]
        self.assertEqual(self.mod._param_scalar_text(value, "TimeSpan", 8), "50.5")

    def test_param_scalar_text_renders_string_as_char(self):
        """String 项的值是一个 UTF-16 码元：`0x25cb` 是 `○`、`0x20` 是空格。"""
        self.assertEqual(self.mod._param_scalar_text(0x25CB, "String", 4), "○")
        self.assertEqual(self.mod._param_scalar_text(0x20, "String", 4), "（空）")

    def test_param_scalar_text_renders_combo_bool_as_yes_no(self):
        self.assertEqual(self.mod._param_scalar_text(1, "ComboBool", 1), "是")
        self.assertEqual(self.mod._param_scalar_text(0, "ComboBool", 1), "否")

    def test_param_scalar_text_falls_back_to_int_without_kind(self):
        """类型缺失（没装 GX Works3、节点没收录）时退回整数，不猜。"""
        self.assertEqual(self.mod._param_scalar_text(9675, None, 4), "9675")

    def test_param_char_rejects_surrogate_code_unit(self):
        """代理区码元不是一个合法字符，退回 `U+XXXX` 而不是抛异常。"""
        self.assertEqual(self.mod._param_char(0xD800), "U+D800")

    def test_param_value_text_marks_string_array_positions(self):
        """勾选表按「第几格是 ○」报——打 16 个空格出来看不出勾了哪一格。"""
        item = self.param_item(0x396D, None,
                               elements={index: 0x20 for index in range(4)})
        item["elements"][2] = 0x25CB
        text = self.mod._param_value_text(item, "String", " ")
        self.assertIn("4 项", text)
        self.assertIn("[2]=○", text)
        self.assertNotIn("[0]", text)

    def test_param_value_text_marks_all_blank_string_array(self):
        """全空就是全空——`（全空）`，不是 `（全空格）`。

        勾选表里未勾的格子有两种存法：空格 `0x20` 与 `0x00`（`高速计数器.gx3`
        的 `NID_HSIO_ICheck_Counter_CH1` 16 格里 12 格是 `0x00`）。说「全空格」
        是把一半的事实当成了全部。
        """
        item = self.param_item(0x396D, None,
                               elements={index: 0x20 for index in range(16)})
        text = self.mod._param_value_text(item, "String", " ")
        self.assertIn("（全空）", text)

    def test_param_value_text_treats_nul_as_blank(self):
        """`0x00` 也是未勾。不认它就会报 `[2]=` 后面跟一个看不见的字符。"""
        item = self.param_item(0x396D, None,
                               elements={index: 0 for index in range(4)})
        item["elements"][1] = 0x41
        text = self.mod._param_value_text(item, "String", " ")
        self.assertEqual(text, "4 项  [1]=A")

    def test_param_differs_from_default_flags_changed_scalar(self):
        item = self.param_item(0x1BBD, 0)
        self.assertTrue(self.mod._param_differs_from_default(item, "ComboBool", "1"))

    def test_param_differs_from_default_ignores_matching_scalar(self):
        item = self.param_item(0x1BBD, 1)
        self.assertFalse(self.mod._param_differs_from_default(item, "ComboBool", "1"))

    def test_param_differs_from_default_returns_none_without_default(self):
        """没默认值就判断不了——必须返回 None，不能当成「改过」误报。"""
        item = self.param_item(0x1BBD, 0)
        self.assertIsNone(self.mod._param_differs_from_default(item, "ComboBool", None))

    def test_param_differs_from_default_flags_any_array_element(self):
        """勾选表默认全空格，勾上一个格子就算改过。"""
        item = self.param_item(0x396D, None,
                               elements={0: 0x25CB, 1: 0x20})
        self.assertTrue(self.mod._param_differs_from_default(item, "String", " "))

    def test_param_differs_from_default_treats_nul_as_blank(self):
        """`0x00` 与空格都算未勾——只比字面值会把 12 个 `\\x00` 算成「改过」。"""
        item = self.param_item(0x396D, None,
                               elements={index: 0 for index in range(4)})
        self.assertFalse(self.mod._param_differs_from_default(item, "String", " "))

    def test_param_differs_from_default_handles_timespan(self):
        item = {"node": 1, "layout": "scalar", "width": 8,
                "value": 4632233691727265792, "elements": {}, "slots": {},
                "strings": []}
        self.assertFalse(self.mod._param_differs_from_default(item, "TimeSpan", "50"))
        item["value"] = 4636737291354636288  # 100.0
        self.assertTrue(self.mod._param_differs_from_default(item, "TimeSpan", "50"))

    def test_format_param_detail_marks_changed_from_default(self):
        """改过的项行首打 `*`，没改的不打——一眼看出这个工程动了哪些参数。

        标记放在**行首**：值的长短差得远（`1000` / `否` / `16 项 [0]=A [1]=B`），
        行尾标记永远对不齐，反而看不出哪几行改过。行首一列也让 `grep '^\\*'`
        能直接筛出来。
        """
        group = self.param_group("AnalogInput", [
            self.param_item(0x1BBD, 0), self.param_item(0x1BC1, 0)])
        names = {0x1BBD: "NID_ADChange_01", 0x1BC1: "NID_AVG_Num_01"}
        kinds = {"NID_ADChange_01": {"kind": "ComboBool", "default": "1"},
                 "NID_AVG_Num_01": {"kind": "UInteger", "default": "0"}}
        with patch.object(self.mod.param_db, "node_names", return_value=names):
            with patch.object(self.mod.param_db, "item_kinds", return_value=kinds):
                text = self.mod.format_param_detail("x.gx3", [group], "AnalogInput")
        lines = {}
        for line in text.splitlines():
            token = next((word for word in line.split() if word.startswith("NID_")),
                         None)
            if token:
                lines[token] = line
        self.assertTrue(lines["NID_ADChange_01"].startswith("*"))
        self.assertFalse(lines["NID_AVG_Num_01"].startswith("*"))
        self.assertIn("本组 1 项", text)

    def test_format_param_detail_explains_missing_type(self):
        """类型列是 `-` 时要说清为什么，不能让人猜「是不是坏了」。"""
        group = self.param_group("HighSpeedIO", [self.param_item(0x1BBD, 32)])
        with patch.object(self.mod.param_db, "node_names",
                          return_value={0x1BBD: "NID_IOL_OccupationPoint"}):
            with patch.object(self.mod.param_db, "item_kinds", return_value={}):
                text = self.mod.format_param_detail("x.gx3", [group], "HighSpeedIO")
        self.assertIn("NID_IOL_OccupationPoint", text)
        self.assertIn("本组 1 项在参数界面表里没有记录", text)


    # -- 置信度与反证（1.51.0）------------------------------------

    def test_set_without_reset_is_aggregated(self):
        """同一条反证不该重复 N 次——按程序聚合成一条，证据仍逐条列。"""
        findings, _ = self.review("LD X0", "SET M0", "LD X1", "SET M1")
        hit = [item for item in findings if item["code"] == "R04"]
        self.assertEqual(len(hit), 1)
        self.assertIn("M0", hit[0]["message"])
        self.assertIn("M1", hit[0]["message"])
        self.assertEqual(len(hit[0]["evidence"]), 2)
        self.assertIn("SET M0", hit[0]["evidence"][0])

    def test_finding_defaults_to_confirmed(self):
        """默认「确认」——绝大多数检查的判据是程序文本里的确定事实。"""
        item = self.mod.finding("warn", "R02", "p1", "说明")
        self.assertEqual(item["confidence"], "确认")
        self.assertIsNone(item["counter"])
        self.assertEqual(item["evidence"], [])

    def test_confidences_tuple_has_three_levels(self):
        self.assertEqual(self.mod.CONFIDENCES, ("确认", "推断", "无法确认"))

    def test_inferred_finding_must_carry_counter(self):
        """核心不变式：标「推断」就必须写反证——没反证就等于说「我猜的」。"""
        samples = [
            ("LD X0", "SET M0", "END"),                    # R04
            ("LD Y0", "OUT M0", "END"),                    # R06
            ("LD M5", "OUT Y0", "END"),                    # R07
            ("LD X0", "OUT Y20", "END"),                   # R16
            ("LD X0", "OUT Y1", "END"),                    # R17（需注释才判）
        ]
        for texts in samples:
            findings, _ = self.review(*texts, io_range=self.IO16,
                                      comments={"X0": "启动"})
            for item in findings:
                if item["confidence"] != "确认":
                    self.assertTrue(item["counter"],
                                    "%s 标了推断却没写反证" % item["code"])

    def test_external_write_checks_are_inferred(self):
        """「本程序没驱动」不等于「现场不动」——这几项结论可能被外部写入反转。"""
        findings, _ = self.review("LD Y0", "OUT M0", "LD M5", "OUT Y1",
                                  io_range=self.IO16, comments={"X0": "启动"})
        by_code = {item["code"]: item for item in findings}
        for code in ("R06", "R07"):
            self.assertEqual(by_code[code]["confidence"], "推断", code)
            self.assertIn("上位机", by_code[code]["counter"])

    def test_io_range_check_is_inferred(self):
        """超物理点数可能靠扩展模块/远程 IO——三菱的 X/Y 范围远大于物理点数。"""
        findings, _ = self.review("LD X0", "OUT Y20", io_range=self.IO16)
        hit = [item for item in findings if item["code"] == "R16"][0]
        self.assertEqual(hit["confidence"], "推断")
        self.assertIn("扩展模块", hit["counter"])

    def test_pure_text_checks_stay_confirmed(self):
        """双线圈、缺 `END` 这类是程序文本里的事实，不标推断。"""
        findings, _ = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        by_code = {item["code"]: item for item in findings}
        self.assertEqual(by_code["R02"]["confidence"], "确认")
        self.assertIsNone(by_code["R02"]["counter"])

    def test_level_tag_marks_inferred_only(self):
        confirmed = self.mod.finding("warn", "R02", "p1", "x")
        inferred = self.mod.finding("info", "R07", "p1", "x",
                                    confidence="推断", counter="c")
        self.assertEqual(self.mod._level_tag(confirmed), "警告")
        self.assertEqual(self.mod._level_tag(inferred), "提示·推断")

    def test_report_shows_confidence_column(self):
        text = self.mod.format_report("x.gx3", {}, self.rows(
            "LD X0", "OUT Y0", "LD X1", "OUT Y0"))
        self.assertIn("| 级别 | 码 | 置信度 | 程序 | 说明 |", text)
        self.assertIn("| 警告 | R02 | 确认 |", text)

    def test_report_renders_counter_line(self):
        text = self.mod.format_report("x.gx3", {}, self.rows(
            "LD Y0", "OUT M0", "LD M5", "OUT Y1"))
        self.assertIn("**反证**", text)
        self.assertIn("上位机", text)

    def test_report_explains_levels_and_verification(self):
        """报告要自己说清级别映射、P0 不做、以及「静态判据不等于验证」。"""
        text = self.mod.format_report("x.gx3", {}, self.rows(
            "LD X0", "OUT Y0", "LD X1", "OUT Y0"))
        self.assertIn("P1", text)
        self.assertIn("P0", text)
        self.assertIn("安全评审", text)
        self.assertIn("静态判据", text)

    def test_csv_carries_confidence_and_counter(self):
        rows = self.rows("LD Y0", "OUT M0", "LD M5", "OUT Y1")
        table = self.mod.csv_finding_table(rows)
        index = table[0].index("置信度")
        counter = table[0].index("反证")
        r07 = [line for line in table[1:] if line[1] == "R07"][0]
        self.assertEqual(r07[index], "推断")
        self.assertIn("上位机", r07[counter])

    def test_confidence_survives_json(self):
        """`--json` 直接序列化发现字典，新字段要能跟着走。"""
        findings, _ = self.review("LD Y0", "OUT M0", "LD M5", "OUT Y1")
        dumped = json.loads(json.dumps(findings, ensure_ascii=False))
        r07 = [item for item in dumped if item["code"] == "R07"][0]
        self.assertEqual(r07["confidence"], "推断")
        self.assertTrue(r07["counter"])


    # -- 最小改动（1.52.0）----------------------------------------

    def test_fixes_cover_every_check_code(self):
        """26 个码一个都不能漏——新增检查项忘了配改法，这条会红。"""
        expected = {"R%02d" % number for number in range(1, 27)}
        self.assertEqual(set(self.mod.FIXES), expected)

    def test_finding_looks_up_fix_by_code(self):
        item = self.mod.finding("error", "R01", "p1", "没有 END")
        self.assertEqual(item["fix"], self.mod.FIXES["R01"])
        self.assertIn("END", item["fix"])

    def test_fix_is_actionable_not_platitude(self):
        """改法必须落到「动哪条指令」或至少一个动作，不能写成「建议优化」。"""
        for code, text in self.mod.FIXES.items():
            self.assertGreaterEqual(len(text), 12, code)
            self.assertTrue(
                "`" in text
                or any(word in text for word in ("补", "改", "删", "移", "确认", "配")),
                "%s 的改法既没点指令也没有动作：%s" % (code, text))

    def test_fix_present_on_both_confidence_levels(self):
        confirmed = self.mod.finding("warn", "R02", "p1", "x")
        inferred = self.mod.finding("info", "R07", "p1", "x",
                                    confidence="推断", counter="c")
        self.assertTrue(confirmed["fix"])
        self.assertTrue(inferred["fix"])

    def test_report_renders_fix_line(self):
        text = self.mod.format_report("x.gx3", {}, self.rows(
            "LD X0", "OUT Y0", "LD X1", "OUT Y0"))
        self.assertIn("**改法**", text)
        self.assertIn(self.mod.FIXES["R02"], text)

    def test_report_renders_fix_even_without_evidence(self):
        """`R01` 没有证据行，但改法照样要出现——否则「逐条证据」里会缺一条。"""
        text = self.mod.format_report(
            "x.gx3", {}, self.rows("LD X0", "OUT Y0", has_end_block=False))
        self.assertIn("R01", text)
        self.assertIn(self.mod.FIXES["R01"], text)

    def test_csv_has_fix_column(self):
        rows = self.rows("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        table = self.mod.csv_finding_table(rows)
        index = table[0].index("改法")
        r02 = [line for line in table[1:] if line[1] == "R02"][0]
        self.assertEqual(r02[index], self.mod.FIXES["R02"])


    # -- 操作数类型判定（1.53.0）----------------------------------

    def test_k_token_beats_real_slot(self):
        """`vt=Aea` 是槽位声明、不可靠：`PLSY … K1` 的轴号按浮点解会成 1.4e-45。"""
        arg = {"s": "#", "v": "1", "si": "s", "vt": "Aea"}
        self.assertEqual(self.mod.container_mod.decode_constant(arg, "K_1"), "K1")

    def test_real_token_still_decodes_as_real(self):
        arg = {"v": "40490FDC", "vt": "Aea"}
        self.assertEqual(self.mod.container_mod.decode_constant(arg, "E_2n"),
                         "E3.141593")

    def test_denormal_without_token_falls_back_to_int(self):
        """没有可用 token 时，次正规数一律按整数重解——人手写不出 1e-45。"""
        arg = {"v": "64000", "vt": "Aea"}
        self.assertEqual(self.mod.container_mod.decode_constant(arg), "K64000")

    def test_real_zero_stays_real(self):
        """`E0` 是合法的实数零，不能被次正规数规则吃掉。"""
        arg = {"v": "0", "vt": "Aea"}
        self.assertEqual(self.mod.container_mod.decode_constant(arg, "E_2n"), "E0")

    def test_hex_token_wins(self):
        arg = {"v": "64005", "vt": "Aea"}
        self.assertEqual(self.mod.container_mod.decode_constant(arg, "H_1"), "H0FA05")

    # -- R25 定位轴 vs 参数输出确认（1.53.0）----------------------

    def axis_meta(self, marks, suffixes=("Pulse",)):
        """`marks` 形如 `{2: {1: "○"}, 3: {2: "○"}}`：轴号 → {元素序: 值}。

        `suffixes` 指定造哪几张「输出确认」勾选表——默认只造 `PulseOutputPulse`。
        要单独标某张表时，`marks` 的键写成 `(轴号, 后缀)`，例如
        `{(2, "Cw"): {5: "○"}}`；只写轴号的老写法仍然指 `PulseOutputPulse` 那张。

        **三张表必须用不同节点 id**，否则 `values` 会互相覆盖，测出来的是
        「谁后写谁赢」，不是判据行为。
        """
        items, nodes = [], {}
        for axis in range(1, 5):
            for offset, suffix in enumerate(suffixes):
                node = 0x3000 + axis * 10 + offset
                nodes[node] = "NID_HSIO_OCheck_C%dPulseOutput%s" % (axis, suffix)
                picked = marks.get((axis, suffix))
                if picked is None and suffix == "Pulse":
                    picked = marks.get(axis)
                elements = {}
                for index in range(16):
                    elements[index] = (picked or {}).get(index, " ")
                items.append(self.param_item(node, None, elements=elements))
        return ({"model": "FX5U-32MR/ES",
                 "params": [self.param_group("HighSpeedIO", items)]}, nodes)

    def test_axis_config_reads_output_check(self):
        meta, nodes = self.axis_meta({2: {1: "○"}, 3: {2: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        self.assertTrue(config[2]["assigned"])
        self.assertIn("Y1", config[2]["devices"])
        self.assertTrue(config[3]["assigned"])
        self.assertFalse(config[1]["assigned"])
        self.assertFalse(config[4]["assigned"])

    def test_axis_config_skips_unknown_model(self):
        meta, nodes = self.axis_meta({1: {0: "○"}})
        meta["model"] = "R04CPU"
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            self.assertEqual(self.mod.axis_config(meta), {})

    def test_axis_number_reads_k_form_only(self):
        """旧写法 `Y0` 不依赖输出确认表，拿它比会误报——只认 `K1..K4`。"""
        self.assertEqual(self.mod._axis_number("K1"), 1)
        self.assertEqual(self.mod._axis_number("K4"), 4)
        self.assertIsNone(self.mod._axis_number("Y0"))
        self.assertIsNone(self.mod._axis_number("D0"))
        self.assertIsNone(self.mod._axis_number("K5"))

    def test_check_axis_disabled_flags_unassigned_axis(self):
        """程序用轴 1，参数里轴 1 的输出确认表全空——脉冲不会从任何端子出来。"""
        meta, nodes = self.axis_meta({2: {1: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        findings, _ = self.review("LD X0", "DRVI K100 K1000 K1 M0", axes=axes)
        hit = [item for item in findings if item["code"] == "R25"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("轴 1", hit[0]["message"])

    def test_check_axis_disabled_aggregates_per_axis(self):
        """同一个轴的多条指令聚合成一条，不逐条重复。

        实测注入轴号后 `三菱高速脉冲-单轴.gx3` 有 8 条定位指令指向轴 3，逐条报
        就是 8 条一模一样的消息，只有证据行不同——那是噪音。`R04`/`R07` 早就
        按设备聚合了，这里同理。
        """
        meta, nodes = self.axis_meta({2: {1: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        findings, _ = self.review("LD X0", "DRVI K100 K1000 K1 M0",
                                  "LD X1", "PLSY K1000 K500 K1",
                                  axes=axes)
        hit = [item for item in findings if item["code"] == "R25"]
        self.assertEqual(len(hit), 1)
        self.assertIn("2 处", hit[0]["message"])
        self.assertEqual(len(hit[0]["evidence"]), 2)
        self.assertIn("DRVI K100 K1000 K1 M0", hit[0]["evidence"][0])

    def test_check_axis_disabled_silent_when_assigned(self):
        meta, nodes = self.axis_meta({1: {0: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        codes = [item["code"] for item in
                 self.review("LD X0", "DRVI K100 K1000 K1 M0", axes=axes)[0]]
        self.assertNotIn("R25", codes)

    def test_check_axis_disabled_silent_without_config(self):
        """解不出参数（非 FX5U / 没有输出确认表）就不判。"""
        codes = [item["code"] for item in
                 self.review("LD X0", "DRVI K100 K1000 K1 M0", axes=None)[0]]
        self.assertNotIn("R25", codes)

    # -- R25 的三处已知边界（1.142.0）----------------------------
    #
    # 这三条钉的是**当前判不了**，不是「判对了」。钉住的意义：哪天有人动这块，
    # 会先看到这里的说明，而不是以为自己在修一个新 bug。

    def test_axis_direction_only_counts_as_assigned_known_gap(self):
        """已知漏判：只勾方向点（Y4）、没勾脉冲点（Y0）时，判据认为「已分配」。

        `assigned = bool(devices)`，三张勾选表的勾混在一起算。可这个轴实际不会
        从任何端子出脉冲——`DRVI` 执行了也看不到动作，正是 `R25` 想抓的那件事。

        不改的原因：改它要能分清「勾的是脉冲点还是方向点」，而
        `[4]`→`Y4` 这个对应关系只在**实测的四个工程**里成立；手册 27000 对 CPU
        模块只写了范围 `Y0～Y17`，没有逐轴方向点原文。拿类推去收紧判据，会把
        CW/CCW 模式（`Cw`/`Ccw` 两张表）误判成「没勾脉冲点」。
        """
        meta, nodes = self.axis_meta({1: {4: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        self.assertTrue(config[1]["assigned"], config[1])
        self.assertEqual(config[1]["devices"], ["Y4"])

    # -- `Cw`/`Ccw` 两张表（1.152.18）------------------------------
    #
    # 1.152.18 之前 `AXIS_OUTPUT_NODES` 有三张表，而**所有用例只造过第一张**
    # （`PulseOutputPulse`）。后两张一个用例都没跑过——可上面那条「只勾方向点」
    # 的已知缺口，推理恰好依赖「`Cw`/`Ccw` 会被读到」。**推理依赖的东西没人测**，
    # 这就是缺口。

    def test_axis_config_reads_cw_table(self):
        """只勾 `Cw`（正转脉冲）也算已分配——那是 CW/CCW 模式下的出脉冲端子。"""
        meta, nodes = self.axis_meta(
            {(2, "Cw"): {5: "○"}},
            suffixes=("Pulse", "Cw", "Ccw"))
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        self.assertTrue(config[2]["assigned"], config[2])
        self.assertEqual(config[2]["devices"], ["Y5"])

    def test_axis_config_reads_ccw_table(self):
        meta, nodes = self.axis_meta(
            {(3, "Ccw"): {6: "○"}},
            suffixes=("Pulse", "Cw", "Ccw"))
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        self.assertTrue(config[3]["assigned"], config[3])
        self.assertEqual(config[3]["devices"], ["Y6"])

    def test_axis_config_all_three_tables_empty_is_unassigned(self):
        """三张表都在、都空 → 没分配。这条证明**三张都真读了**：

        只读第一张时结果一样（空），所以它单独不够；配合上面两条才闭环——
        读得到、且不是「读到第一张就返回」。
        """
        meta, nodes = self.axis_meta({}, suffixes=("Pulse", "Cw", "Ccw"))
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        for axis in range(1, 5):
            self.assertIn(axis, config, "轴 %d 连表都没被看到" % axis)
            self.assertFalse(config[axis]["assigned"], config[axis])

    def test_axis_config_ignores_other_output_check_tables(self):
        """名字对不上的勾选表不算数——否则任何一张 16 项的勾选表都会被当成脉冲输出。

        只造一张 `NID_HSIO_OCheck_C1PulseOutputX`（勾了第 0 项）：它不在
        `AXIS_OUTPUT_NODES` 里，所以这根轴**根本不该进结果**。若哪天有人把匹配
        放宽成「前缀 `NID_HSIO_OCheck_C%d`」，这里会立刻多出一个 `Y0`。
        """
        meta, nodes = self.axis_meta({(1, "X"): {0: "○"}}, suffixes=("X",))
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.axis_config(meta)
        self.assertEqual(config, {}, "把 `PulseOutputX` 也当成脉冲输出了：%r" % (config,))

    def test_axis_config_skips_fx5s_known_gap(self):
        """已知覆盖缺口：`FX5S` 有定位（手册：`FX5S/FX5U/FX5UC` 都是 `Y0～Y3`），
        但型号前缀只放行 `FX5U*`，FX5S 工程的定位轴**根本不查**。

        扩过去本身安全——节点名不存在时 `seen` 为假、该轴不进结果，行为和今天
        一样；**缺的是一份 FX5S 工程的 `.w3pa`**，用来确认节点名一致。
        """
        meta, nodes = self.axis_meta({1: {0: "○"}})
        meta["model"] = "FX5S-30MT/ES"
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            self.assertEqual(self.mod.axis_config(meta), {})

    def test_check_axis_disabled_skips_y_form(self):
        """`PLSY … Y0` 是兼容写法，不依赖输出确认表——不能拿它报错。"""
        meta, nodes = self.axis_meta({})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        codes = [item["code"] for item in
                 self.review("LD X0", "PLSY K1000 K100 Y0", axes=axes)[0]]
        self.assertNotIn("R25", codes)

    def test_check_axis_disabled_covers_plsy_axis_form(self):
        """FX5U 的 `PLSY … K1` 第三操作数是轴号，一样要判。"""
        meta, nodes = self.axis_meta({})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        codes = [item["code"] for item in
                 self.review("LD X0", "PLSY K1000 K0 K2", axes=axes)[0]]
        self.assertIn("R25", codes)

    def test_axis_instruction_table_positions(self):
        """轴号位置写错的代价是误报，所以这张表要逐条钉住。"""
        self.assertEqual(self.mod.AXIS_INSTRUCTIONS["DSZR"], 2)
        self.assertEqual(self.mod.AXIS_INSTRUCTIONS["DRVI"], 2)
        self.assertEqual(self.mod.AXIS_INSTRUCTIONS["DRVA"], 2)
        self.assertEqual(self.mod.AXIS_INSTRUCTIONS["PLSY"], 2)
        self.assertEqual(self.mod.AXIS_INSTRUCTIONS["PLSR"], 3)
        self.assertNotIn("PWM", self.mod.AXIS_INSTRUCTIONS)
        self.assertNotIn("DRVT", self.mod.AXIS_INSTRUCTIONS)

    def test_review_puts_axes_on_xref(self):
        meta, nodes = self.axis_meta({1: {0: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            axes = self.mod.axis_config(meta)
        _, xref = self.review("LD X0", "OUT Y0", axes=axes)
        self.assertTrue(xref.axes[1]["assigned"])

    # -- R26 中断程序 vs EI 使能（1.55.0）--------------------------

    def interrupt_meta(self, marks):
        """`marks` 形如 `{"rise": {0: "○"}, "both": {2: "○"}}`：表 → {元素序: 值}。"""
        items, nodes = [], {}
        for key, node_name, _label in self.mod.INTERRUPT_INPUT_NODES:
            node = 0x3100 + len(items)
            nodes[node] = node_name
            elements = {}
            for index in range(16):
                elements[index] = (marks.get(key) or {}).get(index, " ")
            items.append(self.param_item(node, None, elements=elements))
        return ({"model": "FX5U-32MR/ES",
                 "params": [self.param_group("HighSpeedIO", items)]}, nodes)

    def test_interrupt_config_reads_checkbox_tables(self):
        """三个节点是**勾选表**（`○`/空格），不是数值表。"""
        meta, nodes = self.interrupt_meta({"rise": {0: "○"}, "fall": {1: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.interrupt_config(meta)
        self.assertTrue(config["available"])
        self.assertEqual(config["rise"], ["X0"])
        self.assertEqual(config["fall"], ["X1"])
        self.assertEqual(config["both"], [])

    def test_interrupt_config_uses_octal_point_numbers(self):
        """元素序是十进制位置、X 编号是八进制：第 8 项是 `X10` 不是 `X8`。"""
        meta, nodes = self.interrupt_meta({"rise": {8: "○", 15: "○"}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.interrupt_config(meta)
        self.assertEqual(config["rise"], ["X10", "X17"])

    def test_interrupt_config_accepts_raw_codepoints(self):
        """真实数据里是原始码元整数（`0x25cb` / `0x20`），不是字符串。"""
        meta, nodes = self.interrupt_meta({"rise": {0: 0x25CB, 1: 0x20}})
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            config = self.mod.interrupt_config(meta)
        self.assertEqual(config["rise"], ["X0"])

    def test_interrupt_config_skips_unknown_model(self):
        meta, nodes = self.interrupt_meta({"rise": {0: "○"}})
        meta["model"] = "R04CPU"
        with patch.object(self.mod.param_db, "node_names", return_value=nodes):
            self.assertFalse(self.mod.interrupt_config(meta)["available"])

    def test_interrupt_config_marks_unavailable_without_nodes(self):
        """没有这三个节点 = 没有数据，不等于没配——`available` 必须是 False。"""
        meta, nodes = self.interrupt_meta({})
        # 三个节点都换成不认识的名字：参数里读到了记录，但对不上这三张表。
        bogus = {node: "NID_SOMETHING_%d" % node for node in nodes}
        with patch.object(self.mod.param_db, "node_names", return_value=bogus):
            config = self.mod.interrupt_config(meta)
        self.assertFalse(config["available"])

    def isr_review(self, project_ei):
        """造一个带 `I2` 中断程序的指令表。

        中断指针要用**结构字段**：真实容器给的是 `mnemonic="I"`、
        `operands=["2"]`，只给 `text="I2"` 会被当成助记符 `"I2"`，切不出分区。
        """
        instructions = [{"text": "LD X0"}, {"text": "OUT Y0"}, {"text": "FEND"},
                        {"text": "I2", "mnemonic": "I", "operands": ["2"]},
                        {"text": "RST Y0"}, {"text": "IRET"}, {"text": "END"}]
        return self.mod.review("p1", instructions, True, None, None, None, None,
                               None, project_ei)

    def test_check_interrupt_disabled_flags_isr_without_ei(self):
        """有 `IRET` 中断程序、全工程没有 `EI`——中断不会被执行。"""
        findings, _ = self.isr_review(project_ei=False)
        hit = [item for item in findings if item["code"] == "R26"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertEqual(hit[0]["confidence"], "确认")
        self.assertIn("I2", hit[0]["message"])

    def test_check_interrupt_disabled_silent_with_ei(self):
        """`EI` 写在哪个程序里都算——这是工程级事实，不是程序级。"""
        codes = [item["code"] for item in self.isr_review(project_ei=True)[0]]
        self.assertNotIn("R26", codes)

    def test_check_interrupt_disabled_silent_without_isr(self):
        codes = [item["code"] for item in
                 self.review("LD X0", "OUT Y0", "END", project_ei=False)[0]]
        self.assertNotIn("R26", codes)

    def test_interrupt_pointer_cause_comes_from_manual_table(self):
        """`I2` 的中断原因按手册查表，不从程序内容猜。

        这条以前叫 `..._is_not_assumed`，钉的是「`I2` 不等于 X2」——理由是
        工程里有 `HSCS`/`HSCR`。**那个理由错了**：FX5 手册 `06008` 的编号表写明
        `I0`～`I15` 是输入中断（`X0`～`X17` 分配为 `I0`～`I15`），高速比较一致
        中断是 `I16`～`I23`。所以 `I2` 就是 `X2` 的输入中断。

        仍然钉住「不拿它和参数配对」：编号这一侧已定，参数侧那一半还没有反例守着。
        """
        instructions = [{"text": "LD X0"}, {"text": "DHSCS K-23536 K1 M4"},
                        {"text": "FEND"},
                        {"text": "I2", "mnemonic": "I", "operands": ["2"]},
                        {"text": "DHCMOV K0 SD4500 K0"}, {"text": "IRET"},
                        {"text": "END"}]
        findings, _ = self.mod.review("p1", instructions, True, None, None,
                                      None, None, None, True)
        self.assertEqual([item["code"] for item in findings if item["code"] == "R26"], [])
        self.assertIn("输入中断", self.mod.interrupt_cause("I2"))
        self.assertIn("高速比较一致", self.mod.interrupt_cause("I16"))
        # 不做配对：没有把指针和参数里的输入点连起来的映射表。
        self.assertFalse(hasattr(self.mod, "INTERRUPT_POINTER_MAP"))

    def test_interrupt_cause_leaves_gaps_empty(self):
        """`I24`～`I27`、`I32`～`I43` 不在 FX5 可指定的四段里，返回 `None`。

        返回 `None` 只表示「不在 FX5 这张表里」，不是「这个号不存在」——
        换型号（iQ-R 有 `I44`/`I45`/`I48`/`I49`）要重核。
        """
        for pointer in ("I24", "I27", "I32", "I43", "I46", "I49", "I178"):
            self.assertIsNone(self.mod.interrupt_cause(pointer), pointer)
        for pointer, want in (("I0", "输入中断"), ("I15", "输入中断"),
                              ("I23", "高速比较一致"), ("I28", "内部定时器"),
                              ("I31", "内部定时器"), ("I50", "来自模块"),
                              ("I177", "来自模块")):
            self.assertIn(want, self.mod.interrupt_cause(pointer), pointer)
        self.assertIsNone(self.mod.interrupt_cause("X0"))
        self.assertIsNone(self.mod.interrupt_cause(""))

    def test_report_renders_interrupt_section(self):
        findings, xref = self.isr_review(project_ei=False)
        rows = [{"program": "p1", "instructions": 7, "source": "mil",
                 "devices": self.mod.count_real_devices(xref),
                 "findings": findings, "xref": xref}]
        meta = {"model": "FX5U-32MR/ES", "interrupts": {
            "rise": ["X2"], "fall": [], "both": [], "available": True},
            "project_ei": False}
        text = self.mod.format_report("x.gx3", meta, rows)
        self.assertIn("## 六、中断配置", text)
        self.assertIn("| 上升沿 | X2 |", text)
        self.assertIn("全工程没有 `EI`", text)
        # 程序侧标出中断原因（手册 06008），但仍不做「指针 ↔ 输入点」配对。
        self.assertIn("中断原因（手册 06008）", text)
        self.assertIn("输入中断", text)
        self.assertIn("仍不做", text)

    def test_report_interrupt_section_absent_when_nothing_to_show(self):
        findings, xref = self.review("LD X0", "OUT Y0", "END")
        rows = [{"program": "p1", "instructions": 3, "source": "mil",
                 "devices": self.mod.count_real_devices(xref),
                 "findings": findings, "xref": xref}]
        text = self.mod.format_report("x.gx3", {"model": "FX5U-32MR/ES"}, rows)
        self.assertNotIn("中断配置", text)

    def test_fixes_cover_r26(self):
        self.assertIn("R26", self.mod.FIXES)
        self.assertIn("`EI`", self.mod.FIXES["R26"])

    # -- 验证方法（1.56.0）----------------------------------------

    def test_verifies_cover_every_check_code(self):
        """验证方法和改法必须**同一个码集**——漏一个码，那条发现就没法验证。"""
        self.assertEqual(set(self.mod.VERIFIES), set(self.mod.FIXES))

    def test_verify_is_actionable_not_platitude(self):
        """验证方法必须说清「在哪看什么」，不能写成「建议进一步验证」。"""
        verbs = ("看", "查", "监控", "仿真", "编译", "搜", "核对", "数", "做")
        for code, text in self.mod.VERIFIES.items():
            self.assertTrue(any(v in text for v in verbs),
                            "%s 的验证方法没有落到动作：%s" % (code, text))
            self.assertNotIn("建议进一步", text)
            self.assertNotIn("建议验证", text)

    def test_verify_differs_from_fix(self):
        """改法答「动什么」、验证答「怎么看它对不对」——两段不能是同一句话。"""
        for code in self.mod.FIXES:
            self.assertNotEqual(self.mod.FIXES[code], self.mod.VERIFIES[code], code)

    def test_verify_can_falsify_inferred_findings(self):
        """标「推断」的码，验证方法要能推翻它——否则只是走过场。

        `R06`/`R07` 的验证是「从 HMI 写一次，会变说明本条不成立」。
        """
        for code in ("R04", "R06", "R07", "R16", "R17"):
            text = self.mod.VERIFIES[code]
            self.assertTrue("不成立" in text or "是不是" in text or "确认" in text,
                            "%s 的验证方法无法证伪：%s" % (code, text))

    def test_finding_carries_verify(self):
        item = self.mod.finding("error", "R01", "p1", "没有 END")
        self.assertEqual(item["verify"], self.mod.VERIFIES["R01"])

    def test_report_renders_verify_line(self):
        findings, xref = self.review("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        rows = [{"program": "p1", "instructions": 4, "source": "mil",
                 "devices": self.mod.count_real_devices(xref),
                 "findings": findings, "xref": xref}]
        text = self.mod.format_report("x.gx3", {"model": "FX5U-32MR/ES"}, rows)
        self.assertIn("**验证方法**：", text)
        self.assertIn("软元件批量监视", text)

    def test_report_renders_verify_even_without_evidence(self):
        """`R01` 没有证据行，验证方法也要出现。"""
        findings, xref = self.review("LD X0", "OUT Y0", has_end_block=False)
        rows = [{"program": "p1", "instructions": 2, "source": "mil",
                 "devices": self.mod.count_real_devices(xref),
                 "findings": findings, "xref": xref}]
        text = self.mod.format_report("x.gx3", {"model": "FX5U-32MR/ES"}, rows)
        self.assertIn("未找到 END 指令", text)

    def test_csv_carries_verify_column(self):
        rows = self.rows("LD X0", "OUT Y0", "LD X1", "OUT Y0")
        table = self.mod.csv_finding_table(rows)
        self.assertEqual(table[0][-1], "验证方法")
        self.assertTrue(table[1][-1])
        self.assertEqual(len(table[0]), 9)


class ReviewEvidenceScopeTests(unittest.TestCase):
    """1.57.0：`--program` 只筛输出，不裁剪工程级证据；批量审查不许假成功。

    这两条都是「把没看到说成没有」——比漏报更危险，因为报告看起来是干净的。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_review_program_scope", scripts / "review_program.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    # -- 夹具 ------------------------------------------------------

    #: 主程序里有 `EI`，中断程序里有 `IRET`——真实工程就是这样分两个 POU 的。
    PROGRAMS = {
        "scan": [{"text": "EI"}, {"text": "END"}],
        "isr": [{"text": "FEND"},
                {"text": "I2", "mnemonic": "I", "operands": ["2"]},
                {"text": "RST Y0"}, {"text": "IRET"}, {"text": "END"}],
    }

    def fake_project(self, programs, unread=()):
        """造一个只认 `programs` 的容器，不碰磁盘。"""
        class FakeContainer:
            def __init__(self, path):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def meta(self):
                return {}

            def comments(self):
                return {}

            def programs(self):
                return {pid: {"kinds": {"end": 1}} for pid in programs}

            def unit_config(self):
                return {"model": "FX5U-32MR/ES"}

            def param_groups(self):
                return []

        def instructions(_container, pid):
            if pid in unread:
                raise self.mod.container_mod.ContainerError("synthetic unreadable")
            return programs[pid], {"source": "synthetic", "problems": []}

        return FakeContainer, instructions

    def review_with(self, programs=None, only=None, unread=()):
        programs = self.PROGRAMS if programs is None else programs
        container, instructions = self.fake_project(programs, unread)
        with patch.object(self.mod.container_mod, "Container", container), \
                patch.object(self.mod, "program_instructions", side_effect=instructions):
            return self.mod.review_project("synthetic.gx3", only)

    def codes(self, rows):
        return [item["code"] for row in rows for item in row["findings"]]

    # -- 证据范围 --------------------------------------------------

    def test_program_filter_keeps_project_level_ei(self):
        """只看中断程序时，`EI` 写在主程序里仍然算数——这是曾经误报 `R26` 的现场。"""
        rows, meta, _problems, _comments = self.review_with(only="isr")
        self.assertEqual([row["program"] for row in rows], ["isr"])
        self.assertTrue(meta["project_ei"])
        self.assertNotIn("R26", self.codes(rows))

    def test_program_filter_still_reports_real_missing_ei(self):
        """反过来也要成立：全工程真没有 `EI` 时，只看中断程序照样要报。"""
        programs = dict(self.PROGRAMS)
        programs["scan"] = [{"text": "LD X0"}, {"text": "END"}]
        rows, meta, _problems, _comments = self.review_with(programs, only="isr")
        self.assertFalse(meta["project_ei"])
        self.assertIn("R26", self.codes(rows))

    def test_unreadable_program_blocks_negative_ei_claim(self):
        """有程序读不出来时，「没找到 `EI`」只能算未知，不能报 `R26`。"""
        programs = {"scan": [{"text": "LD X0"}, {"text": "END"}],
                    "isr": self.PROGRAMS["isr"]}
        rows, meta, problems, _comments = self.review_with(programs, only="isr",
                                                           unread=("scan",))
        self.assertFalse(meta["project_ei"])
        self.assertFalse(meta["project_ei_known"])
        self.assertNotIn("R26", self.codes(rows))
        self.assertTrue(any("synthetic unreadable" in item for item in problems))

    def test_report_says_unknown_instead_of_no_ei(self):
        programs = {"scan": [{"text": "LD X0"}, {"text": "END"}],
                    "isr": self.PROGRAMS["isr"]}
        rows, meta, _problems, _comments = self.review_with(programs, only="isr",
                                                            unread=("scan",))
        text = self.mod.format_report("x.gx3", meta, rows)
        self.assertIn("未能确认", text)
        self.assertNotIn("全工程没有 `EI`", text)

    def test_unknown_program_id_is_a_usage_error(self):
        with self.assertRaises(self.mod.ProgramNotFound):
            self.review_with(only="not-there")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.gx3"
            path.write_bytes(b"PK\x03\x04")
            err = io.StringIO()
            with patch.object(self.mod, "review_project",
                              side_effect=self.mod.ProgramNotFound("工程里没有程序 x")), \
                    patch.object(self.mod.container_mod, "fingerprint",
                                 return_value={"sha256": "a"}), \
                    redirect_stderr(err):
                code = self.mod.main(["--project", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("工程里没有程序 x", err.getvalue())

    def test_format_xref_does_not_claim_all_programs_when_scoped(self):
        rows, _meta, _problems, _comments = self.review_with(only="isr")
        text = self.mod.format_xref(rows, "Y9", {}, "isr")
        self.assertNotIn("全部程序里没有引用", text)
        self.assertIn("所选程序 isr", text)

    # -- 批量审查 --------------------------------------------------

    def run_all(self, files, review_side_effect=None, fingerprints=None):
        """跑 `--all`，返回 `(退出码, stdout, stderr)`。"""
        root = tempfile.mkdtemp()
        kwargs = {}
        if review_side_effect is not None:
            kwargs["side_effect"] = review_side_effect
        else:
            kwargs["return_value"] = ([], {}, [], {})
        out, err = io.StringIO(), io.StringIO()
        with patch("glob.glob", return_value=list(files)), \
                patch.object(self.mod, "review_project", **kwargs), \
                patch.object(self.mod.container_mod, "fingerprint",
                             side_effect=fingerprints or [{"sha256": "a"}] * (2 * len(files) + 2)), \
                redirect_stdout(out), redirect_stderr(err):
            code = self.mod.main(["--all", "--root", root, "--json"])
        return code, out.getvalue(), err.getvalue()

    def test_batch_read_failure_is_not_success(self):
        """唯一一个工程读失败时，以前输出 `[]` 还返回 0——自动化会当成干净。"""
        code, out, err = self.run_all(
            ["C:/fake/a.gx3"],
            review_side_effect=self.mod.container_mod.ContainerError("boom"))
        self.assertEqual(code, 3)
        payload = json.loads(out)
        self.assertEqual(payload["projects"], [])
        self.assertEqual(payload["failures"][0]["project"], "a.gx3")
        self.assertIn("boom", err)

    def test_batch_partial_failure_reports_both_sides(self):
        def review(path, only=None):
            if path.endswith("bad.gx3"):
                raise self.mod.container_mod.ContainerError("bad project")
            return [], {}, [], {}

        code, out, _err = self.run_all(
            ["C:/fake/ok.gx3", "C:/fake/bad.gx3"], review_side_effect=review)
        self.assertEqual(code, 3)
        payload = json.loads(out)
        self.assertEqual([item["project"] for item in payload["projects"]], ["ok.gx3"])
        self.assertEqual([item["project"] for item in payload["failures"]], ["bad.gx3"])

    def test_batch_empty_directory_is_a_usage_error(self):
        """空目录不是「零问题」，是「什么都没查」。"""
        code, _out, err = self.run_all([])
        self.assertEqual(code, 2)
        self.assertIn("没有找到 .gx3", err)

    def test_batch_detects_file_changed_during_review(self):
        """审查期间被改 = 4，不是 3。

        单工程路径对同一件事返回 4，批量以前把它混进 `failed` 一起退 3，
        于是「GX Works3 还开着这个工程」被报成「读取失败」——用户去查文件
        损坏和权限，其实只要关掉软件重跑。两个码混在一起，CI 也没法区分
        「重跑就好」和「文件坏了」。
        """
        code, out, err = self.run_all(
            ["C:/fake/a.gx3"],
            fingerprints=[{"sha256": "a"}, {"sha256": "b"}])
        self.assertEqual(code, 4)
        payload = json.loads(out)
        self.assertEqual(payload["projects"], [])
        self.assertEqual([item["project"] for item in payload["changed"]], ["a.gx3"])
        self.assertEqual(payload["failures"], [])
        self.assertIn("发生变化", err)

    def test_batch_unreadable_wins_over_changed(self):
        """两类「未完成」同时出现时退 3：读不到重跑不会好，别被可重试的盖住。"""
        def review(path, only=None):
            if path.endswith("bad.gx3"):
                raise self.mod.container_mod.ContainerError("bad project")
            return [], {}, [], {}

        # 两个工程：bad 读不到；ok 的指纹前后不一致（第 1、2 次调用成对）。
        code, out, _err = self.run_all(
            ["C:/fake/bad.gx3", "C:/fake/ok.gx3"],
            review_side_effect=review,
            fingerprints=[{"sha256": "a"}, {"sha256": "a"},
                          {"sha256": "b"}, {"sha256": "c"}])
        self.assertEqual(code, 3)
        payload = json.loads(out)
        self.assertEqual([item["project"] for item in payload["failures"]], ["bad.gx3"])
        self.assertEqual([item["project"] for item in payload["changed"]], ["ok.gx3"])

    def test_batch_tail_separates_the_two_reasons(self):
        """收尾文案不许把两类混成一句「未完成（退出码 3）」。

        原文案写死「退出码 3」，而 reason 写的是「审查期间文件发生变化」——
        标题和原因自相矛盾。
        """
        root = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, root, True)
        out = io.StringIO()
        with patch("glob.glob", return_value=["C:/fake/a.gx3"]), \
                patch.object(self.mod, "review_project", return_value=([], {}, [], {})), \
                patch.object(self.mod.container_mod, "fingerprint",
                             side_effect=[{"sha256": "a"}, {"sha256": "b"}]), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = self.mod.main(["--all", "--root", root])
        self.assertEqual(code, 4)
        text = out.getvalue()
        self.assertIn("未完成 1 个", text)
        self.assertIn("审查期间被改", text)
        self.assertIn("退出码 4", text)
        self.assertIn("关掉 GX Works3", text)
        self.assertNotIn("未完成（结果不可信，退出码 3）", text)

    def test_batch_missing_program_is_skipped_not_failed(self):
        """没有该程序 id 的工程只是「跳过」，不算「读失败」（退 3）。

        **但「全部跳过」不等于「干净」**：唯一一个工程也被跳过时，一个都没查，
        退 2（1.102.9 改；原来退 0，输出「工程 0 个 ｜ 合计 错误 0 ｜ 警告 0 ｜
        提示 0」，三行零读起来像「查过了没问题」）。单工程路径对同一件事一直
        是 2，两条路径现在一致。
        """
        code, out, _err = self.run_all(
            ["C:/fake/a.gx3"],
            review_side_effect=self.mod.ProgramNotFound("工程里没有程序 x"))
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload["projects"], [])
        self.assertEqual(payload["failures"], [])   # 跳过不是失败
        self.assertEqual(len(payload["skipped"]), 1)
        self.assertIn("一个都没查", payload["error"])

    def test_batch_partial_skip_still_succeeds(self):
        """只要查成了一个工程，其余跳过就不影响结论——新规矩不能误伤常态。"""
        side_effect = [self.mod.ProgramNotFound("工程里没有程序 x"),
                       ([], {}, [], {})]
        code, out, _err = self.run_all(["C:/fake/a.gx3", "C:/fake/b.gx3"],
                                       review_side_effect=side_effect)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload["projects"]), 1)
        self.assertEqual(len(payload["skipped"]), 1)
        self.assertNotIn("error", payload)

    # -- `--fail-on` 的取值：人话归一化，标识符精确匹配（1.102.5）------

    #: 一条警告级发现，够触发 `--fail-on warn` 而不触发 `--fail-on error`。
    WARN_FINDING = {"code": "R02", "level": "warn", "message": "Y1 被 2 条指令驱动"}

    def run_gate(self, fail_on):
        """跑一次批量审查，只看 `--fail-on` 落到哪个阈值。

        结果行是合成的——`--json` 要求 `xref` 对象，这里只验阈值，所以走文本
        模式；批量壳子（glob / 指纹）全部打桩，不碰磁盘。
        """
        root = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, root, True)
        rows = [{"program": "scan", "findings": [self.WARN_FINDING]}]
        out, err = io.StringIO(), io.StringIO()
        with patch("glob.glob", return_value=["C:/fake/a.gx3"]), \
                patch.object(self.mod, "review_project", return_value=(rows, {}, [], {})), \
                patch.object(self.mod.container_mod, "fingerprint",
                             side_effect=[{"sha256": "a"}] * 4), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                code = self.mod.main(["--all", "--root", root, "--fail-on", fail_on])
            except SystemExit as exit_:
                # argparse 的参数错走 `SystemExit`，不是 `return 2`——进程层面
                # 仍是 2，但直接调 `main()` 的调用方（测试、包装层）得接住。
                code = exit_.code
        return code, out.getvalue(), err.getvalue()

    def test_fail_on_accepts_common_spellings(self):
        """`--fail-on warning` 是最自然的写法，原来被 argparse 拒（退 2）。

        `choices=` 只做精确匹配、判完就丢，没法把 `warning` 变回 `warn`；
        归一化必须放在 `type=`。判据：**人话取值归一化，标识符才精确匹配**
        （子命令、`--tool` 这类名字不放宽——放宽会让「哪个才是真名」变模糊）。
        """
        for value in ("warn", "warning", "WARN", "warnings", "Warning", "warn "):
            code, _out, err = self.run_gate(value)
            self.assertEqual(code, 1, "%r 该命中警告阈值：%s" % (value, err))
        for value in ("error", "errors", "err", "none", "off", "NONE", "never"):
            code, _out, err = self.run_gate(value)
            self.assertEqual(code, 0, "%r 不该命中警告：%s" % (value, err))
        code, _out, _err = self.run_gate("info")
        self.assertEqual(code, 1, "info 比警告更宽，必须命中")

    def test_fail_on_typo_says_what_is_allowed(self):
        """写错时要说「能写什么」，不能只甩一句 `invalid choice`。"""
        code, _out, err = self.run_gate("warnning")
        self.assertEqual(code, 2)
        self.assertIn("不认识的级别", err)
        self.assertIn("warn", err)
        self.assertNotIn("invalid choice", err)


class ModelMatrixTests(unittest.TestCase):
    """1.59.0：机型能力矩阵。

    这批事实最容易「凭印象答」，所以门禁守三件事：每条有出处、文档与数据同步、
    缺省写成「未列出」而不是「没有」。
    """

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "scripts"))
        spec = importlib.util.spec_from_file_location(
            "_model_matrix", root / "scripts" / "model_matrix.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.root = root
        cls.data = cls.mod.load()

    def test_matrix_data_is_self_consistent(self):
        self.assertEqual(self.mod.issues_of(self.data), [])

    def test_rendered_doc_is_in_sync_with_data(self):
        """`references/model-matrix.md` 是渲染产物，手改就会红。"""
        path = self.root / "references" / "model-matrix.md"
        self.assertEqual(path.read_text(encoding="utf-8"),
                         self.mod.render(self.data),
                         "文档与数据不一致：跑 python scripts/model_matrix.py --render "
                         "> references/model-matrix.md 重新生成")

    def test_every_source_is_locatable(self):
        """来源必须能定位：**可点的 https 页**，或**本机 e-Manual 的书号 + 页号**。

        1.136.0 之前这条要求每个来源都有 `https://`，于是「本机手册页」被判成
        不合规——而手册比网页硬，只是没有 URL。逼着给手册补链接，只会逼出一个
        点不开的假链接，那比不写更坏（点不开的链接会被当成「查过了」）。
        """
        for key, source in self.data["sources"].items():
            self.assertTrue(source.get("title"), key)
            if source.get("url"):
                self.assertTrue(source["url"].startswith("https://"), key)
            else:
                self.assertTrue(source.get("manual") and source.get("page"),
                                "%s：既没 url 也没 书号/页号，读者没法核" % key)

    # —— 1.136.0：有值的格子也会带条件，别在渲染时把条件丢掉 ——

    def _synthetic(self, **facts):
        """两三个模型的迷你矩阵，只测渲染形状，不碰真数据。"""
        return {"schema": 1, "retrieved": "x", "sources": {},
                "features": {"pm": "程序容量"},
                "models": {name: {"family": "F", "facts": {"pm": fact}}
                           for name, fact in facts.items()}}

    def test_note_on_a_known_value_is_rendered(self):
        """`note` 不能只给空值用。

        1.136.0 之前 `render()` 只在 `value is None` 时印 note，`format_model`
        却对任何值都印——同一份数据两个视图，矩阵里只剩一个光秃秃的数字。
        `FX5U` 的程序容量就是这么丢掉「默认 / 可设 / 固件闸」三条的。
        """
        out = self.mod.render(self._synthetic(
            A={"value": "64000 步", "note": "默认；可设 128000 步"},
            B={"value": "48K 步"}))
        self.assertIn("64000 步", out)
        self.assertIn("默认；可设 128000 步", out)

    def test_shared_note_is_printed_once_not_per_cell(self):
        """整行同一个条件只印一次。

        iQ-R 五个型号的 I/O 点数都带同一句条件——逐格重复会把 5 列的表读成
        一段散文。格子里留 `※`，条件在表下写一行。
        """
        out = self.mod.render(self._synthetic(
            A={"value": "4096", "note": "物理 I/O 点数"},
            B={"value": "4096", "note": "物理 I/O 点数"},
            C={"value": "4096", "note": "物理 I/O 点数"}))
        self.assertEqual(out.count("物理 I/O 点数"), 1, out)
        self.assertEqual(out.count("4096※"), 3, out)

    def test_fx5_program_capacity_carries_its_condition(self):
        """真数据：`FX5U`/`FX5UC` 不能写成裸的「128K 步」。

        产品页写 `128 k steps`，手册 `JY997D58701-AA` `05001` 写「默认 64000，
        可设 128000，固件 <1.100 不得超 64000」。只抄产品页会把**上限**当**容量**，
        差一倍。

        1.141.0 起上限不再是 `note` 里的一句话，而是 `max` 字段——**它得自带出处**，
        否则「上限 128000」永远只有一句转述，没法单独核。
        """
        for name in ("FX5U", "FX5UC"):
            fact = self.data["models"][name]["facts"]["program_memory"]
            self.assertIsInstance(fact, dict, name)
            self.assertIn("64000", fact["value"], name)
            self.assertNotIn("128K", fact["value"], name)
            self.assertIsInstance(fact.get("max"), dict, name)
            self.assertIn("128000", fact["max"]["value"], name)
            self.assertTrue(fact["max"].get("source"), "%s：上限没有出处" % name)
            self.assertIn(fact["max"]["source"], self.data["sources"], name)

    # —— 1.141.0：第二个口径住进结构，不再住进散文 ——

    def _broken_with(self, fact, sources=None):
        return {"schema": 1, "retrieved": "2026-11-28",
                "sources": sources or {"a": {"title": "t", "url": "https://x"}},
                "features": {"f": "项目"},
                "models": {"M": {"family": "X", "source": "a", "facts": {"f": fact}}}}

    def test_second_caliber_lands_in_the_cell(self):
        """上限必须印在**格子里**，不是只躺在表下的条件行。

        1.140.0 之前渲染出来是 `64000 步※`，第二个数字要去表下找——读者扫表格
        的时候它根本不在。现在格子里直接写 `64000 步（默认，可设上限 128000 步）`。
        """
        out = self.mod.render(self._synthetic(
            A={"value": "64000 步", "qualifier": "默认",
               "max": {"value": "128000 步", "source": "a"}},
            B={"value": "48K 步"}))
        self.assertIn("64000 步（默认，可设上限 128000 步）", out, out)
        self.assertIn("128000 步", out.split("| 程序容量 |")[1].split("|")[0], out)

    def test_max_without_its_own_source_is_rejected(self):
        """上限必须自带 `source`——借 `value` 的等于没核。

        这正是 1.137.0 那条错：`prog-cap-max` 拿默认值的原文去「证明」可设上限。
        """
        problems = self.mod.issues_of(self._broken_with(
            {"value": "64000 步", "max": {"value": "128000 步"}}))
        self.assertTrue(any("必须自带 source" in p for p in problems), problems)

    def test_max_equal_to_value_is_rejected(self):
        """`max` 和 `value` 一样就不是第二个口径，是重复——留着只会让人以为核过了。"""
        problems = self.mod.issues_of(self._broken_with(
            {"value": "64000 步", "max": {"value": "64000 步", "source": "a"}}))
        self.assertTrue(any("不是第二个口径" in p for p in problems), problems)

    def test_second_number_hiding_in_note_is_rejected(self):
        """第二个数字不许住在散文里——住进去就没法单独核、单独渲染。"""
        problems = self.mod.issues_of(self._broken_with(
            {"value": "64000 步", "note": "默认；可设 128000 步"}))
        self.assertTrue(any("请改成 `max` 字段" in p for p in problems), problems)

    def test_note_about_what_a_number_is_not_is_not_a_second_caliber(self):
        """反面：`不是 X/Y 上限；X 软元件到 X2FFF` **不该**被当成第二个口径。

        这条防的是判据自己误报——`_PROSE_NUMBER` 要求「可设/上限/最大」**紧挨着**
        数字。iQ-R 那五行的 note 里「上限」后面接的是分号，不是数字。
        """
        problems = self.mod.issues_of(self._broken_with(
            {"value": "4096", "note": "物理 I/O 点数，不是 X/Y 上限；X 软元件到 X2FFF"}))
        self.assertEqual([p for p in problems if "max" in p], [], problems)

    def test_resolve_uses_longest_prefix(self):
        """`FX5UC-32MT/D` 不能被认成 `FX5U`——差一个字母就是另一种机型。"""
        self.assertEqual(self.mod.resolve("FX5UC-32MT/D", self.data), "FX5UC")
        self.assertEqual(self.mod.resolve("FX5UJ-40MT/ES", self.data), "FX5UJ")
        self.assertEqual(self.mod.resolve("FX5U-32MR/ES", self.data), "FX5U")
        self.assertEqual(self.mod.resolve("R04CPU", self.data), "R04CPU")
        self.assertIsNone(self.mod.resolve("FX3U-32MR/ES", self.data))

    def test_unknown_model_is_a_usage_error(self):
        self.assertEqual(self.mod.main(["--model", "FX9U-32MR"]), 2)

    def test_unknown_cells_render_as_not_listed(self):
        """缺省只能写成「未列出」；而**有来源的**否定结论是事实，必须带 `source`。

        原来这里写的是 `assertNotIn("不支持", text)`——把整篇文档都禁掉了。1.150.0 补
        R00CPU 时撞上：官方产品页明写「R00CPU 不支持 SD 存储卡」，这是**有出处的否定**，
        不是拿缺省推出来的。一刀禁词会让真事实写不进去，于是改成两条更准的：

        1. 渲染出来的**格子里不许有一个正好是「不支持」**（原来要防的就是这个：把
           「来源没写」写成「不支持」，凭空多一个结论）；
        2. **值里带否定词的事实必须带 `source`**——有出处才许说「无 / 不支持」。
        """
        text = self.mod.render(self.data)
        self.assertIn(self.mod.UNKNOWN, text)
        self.assertNotIn("| 不支持 |", text)
        self.assertNotIn("| 无 |", text)

        # 值里出现否定词，就必须能指到一条来源；否则就是「拿缺省当否定证据」。
        negatives = ("不支持", "无（", "无内置")
        for model, entry in self.data["models"].items():
            for field, cell in entry["facts"].items():
                value = cell if isinstance(cell, str) else cell.get("value")
                if not value or not any(word in str(value) for word in negatives):
                    continue
                with self.subTest(model=model, field=field):
                    self.assertIsInstance(cell, dict,
                                          "%s.%s 写了否定结论「%s」，必须写成 {value, source}"
                                          % (model, field, value))
                    self.assertTrue(cell.get("source"),
                                    "%s.%s 的否定结论「%s」没有 source——否定也要有出处"
                                    % (model, field, value))

    def test_fact_pointing_at_missing_source_is_rejected(self):
        broken = {"schema": 1, "retrieved": "2026-11-28",
                  "sources": {"a": {"title": "t", "url": "https://x"}},
                  "features": {"f": "项目"},
                  "models": {"M": {"family": "X", "source": "a",
                                   "facts": {"f": {"value": "v", "source": "nope"}}}}}
        problems = self.mod.issues_of(broken)
        self.assertTrue(any("nope" in item for item in problems))

    def test_empty_cell_without_reason_is_rejected(self):
        """空值必须写清「为什么空」，否则读者会当成「没有」。"""
        broken = {"schema": 1, "retrieved": "2026-11-28",
                  "sources": {"a": {"title": "t", "url": "https://x"}},
                  "features": {"f": "项目"},
                  "models": {"M": {"family": "X", "source": "a",
                                   "facts": {"f": {"value": None}}}}}
        self.assertTrue(any("没写 note" in item for item in self.mod.issues_of(broken)))

    def test_feature_lookup_covers_every_model_that_declares_it(self):
        text = self.mod.format_feature(self.data, "sd_slot")
        self.assertIn("FX5S", text)
        self.assertIn("FX5-SDCD", text)


class DiagTimelineTests(unittest.TestCase):
    """1.60.0：离线时间线。

    守的是「不猜」：列必须显式给、初值不算变化、多因不挑一个、没数据就说没数据。
    """

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "scripts"))
        spec = importlib.util.spec_from_file_location(
            "_diag_timeline", root / "scripts" / "diag_timeline.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    # -- 时间解析 --------------------------------------------------

    def test_clock_and_numeric_time(self):
        self.assertAlmostEqual(self.mod.parse_time("10:00:01.500"), 36001500.0)
        self.assertAlmostEqual(self.mod.parse_time("00:00:00"), 0.0)
        self.assertAlmostEqual(self.mod.parse_time("1500"), 1500.0)
        self.assertAlmostEqual(self.mod.parse_time("1.5", unit="s"), 1500.0)
        self.assertAlmostEqual(self.mod.parse_time("2026-11-28 10:00:01.250"),
                               36001250.0)
        self.assertIsNone(self.mod.parse_time("n/a"))

    def test_column_index_accepts_name_or_position(self):
        header = ["时间", "代码", "说明"]
        self.assertEqual(self.mod.column_index("时间", header, "x"), 0)
        self.assertEqual(self.mod.column_index("3", header, "x"), 2)
        with self.assertRaises(self.mod.InputError):
            self.mod.column_index("不存在", header, "x")
        with self.assertRaises(self.mod.InputError):
            self.mod.column_index("时间", [], "x")

    # -- 初值 ≠ 变化 ------------------------------------------------

    def test_wide_first_sample_is_initial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.csv"
            path.write_text("时间,X0,Y0\n0,ON,OFF\n100,OFF,OFF\n", encoding="utf-8")
            rows = self.mod.load_values_wide(str(path), "1")
        first = {(r["device"], r["initial"]) for r in rows}
        self.assertIn(("X0", True), first)
        self.assertIn(("Y0", True), first)
        # 第二条 X0 变了，Y0 没变（去重后 Y0 只剩初值）
        changes = self.mod.dedupe_changes(rows)
        self.assertEqual([(r["device"], r["value"], r["initial"]) for r in changes],
                         [("X0", "ON", True), ("Y0", "OFF", True), ("X0", "OFF", False)])

    def test_only_initial_values_is_not_a_cause(self):
        """日志刚开始时的状态不是「先变了」——把它当原因，每条事件都会有原因。"""
        entry = {"event": {"time": 1000.0, "code": "1", "message": ""},
                 "before": [{"time": 1000.0, "device": "X0", "value": "ON",
                             "delta": 0.0, "initial": True}],
                 "after": []}
        verdict = self.mod.judge(entry, None)
        self.assertEqual(verdict["status"], "只有初值")
        self.assertEqual(verdict["suspects"], [])

    # -- 先后分类 --------------------------------------------------

    def test_correlate_splits_before_and_after_by_window(self):
        events = [{"time": 1000.0, "code": "E", "message": ""}]
        changes = [{"time": 900.0, "device": "D0", "value": "1"},
                   {"time": 1100.0, "device": "M0", "value": "ON"},
                   {"time": 1600.0, "device": "M1", "value": "ON"}]
        result = self.mod.correlate(events, changes, 200.0)
        self.assertEqual([c["device"] for c in result[0]["before"]], ["D0"])
        self.assertEqual([c["device"] for c in result[0]["after"]], ["M0"])

    # -- 同一次变化落进两个窗口（1.152.38）------------------------

    def test_change_inside_two_windows_is_flagged(self):
        """窗口是固定的：事件密时同一次变化既是「前一条的后续」又是「后一条的先行」。

        屏幕上它是两行（`+50 ms` 和 `-50 ms`），看起来像两个独立动作。
        不标出来，读者会顺着两条线各查一遍。
        """
        events = [{"time": 1000.0, "code": "E1", "message": ""},
                  {"time": 1100.0, "code": "E2", "message": ""}]
        changes = [{"time": 1050.0, "device": "M0", "value": "ON"}]
        verdicts = [self.mod.judge(item, None)
                    for item in self.mod.correlate(events, changes, 200.0)]
        self.assertTrue(verdicts[0]["after"][0]["shared"])
        self.assertTrue(verdicts[1]["before"][0]["shared"])
        text = self.mod.format_timeline(verdicts, "ms", 200.0)
        self.assertIn("另见相邻事件", text)
        self.assertIn("别当成两条线索", text)

    def test_change_in_one_window_only_is_not_flagged(self):
        """只落在一个窗口里就不许标——提示也要守误报抑制。"""
        events = [{"time": 1000.0, "code": "E1", "message": ""},
                  {"time": 5000.0, "code": "E2", "message": ""}]
        changes = [{"time": 1050.0, "device": "M0", "value": "ON"}]
        verdicts = [self.mod.judge(item, None)
                    for item in self.mod.correlate(events, changes, 200.0)]
        self.assertFalse(verdicts[0]["after"][0].get("shared"))
        self.assertNotIn("另见相邻事件", self.mod.format_timeline(verdicts, "ms", 200.0))

    def test_judge_unique_and_multiple(self):
        single = {"event": {"time": 1000.0, "code": "E", "message": ""},
                  "before": [{"time": 900.0, "device": "D0", "value": "1", "delta": -100.0}],
                  "after": []}
        self.assertEqual(self.mod.judge(single, None)["status"], "唯一先行变化")
        many = {"event": {"time": 1000.0, "code": "E", "message": ""},
                "before": [{"time": 900.0, "device": "D0", "value": "1", "delta": -100.0},
                           {"time": 950.0, "device": "M0", "value": "ON", "delta": -50.0}],
                "after": []}
        verdict = self.mod.judge(many, None)
        self.assertEqual(verdict["status"], "多个先行变化")
        self.assertEqual(verdict["suspects"], ["D0", "M0"])

    def test_judge_without_changes_says_so(self):
        entry = {"event": {"time": 1000.0, "code": "E", "message": ""},
                 "before": [], "after": []}
        verdict = self.mod.judge(entry, None)
        self.assertEqual(verdict["status"], "无先行变化")
        self.assertIn("原因不在这份数据里", verdict["note"])

    def test_project_join_names_writer_and_flags_external(self):
        entry = {"event": {"time": 1000.0, "code": "E", "message": ""},
                 "before": [{"time": 900.0, "device": "D0", "value": "1", "delta": -100.0}],
                 "after": []}
        index = {"D0": {"writes": [{"program": "389c0f13", "index": 20,
                                    "role": "驱动", "text": "MOV K1 D0"}],
                        "reads": []}}
        note = self.mod.judge(entry, index)["note"]
        self.assertIn("第 20 条写入", note)
        # 索引里没有这个软元件（工程读到了，但它没被驱动）
        note = self.mod.judge(entry, {})["note"]
        self.assertIn("没有驱动指令", note)

    # -- 覆盖边界：没读到 ≠ 没写（1.152.37）------------------------

    @staticmethod
    def _one_change(device="D0"):
        return {"event": {"time": 1000.0, "code": "E", "message": ""},
                "before": [{"time": 900.0, "device": device, "value": "1",
                            "delta": -100.0}],
                "after": []}

    def test_no_writer_with_unparsed_blocks_does_not_blame_external(self):
        """索引只覆盖梯形图。工程里有 ST 块时，写入可能就在那个块里。

        原来一律说「可能是外部写入」——那是**拿一句真话让人相信了更大的范围**：
        读者会去查外部设备、查通信，而答案可能就在同一个工程的另一个块里。
        """
        note = self.mod.judge(self._one_change(), {}, {"st": 5, "fb": 1})["note"]
        self.assertIn("本工程的梯形图里没有驱动指令", note)
        self.assertIn("5 个 ST 块未解析", note)
        self.assertIn("写入可能在那些块里", note)
        # 「可能是外部写入」这句在不知道覆盖边界时才成立，这里不许出现
        self.assertNotIn("可能是外部写入", note)

    def test_no_writer_without_unparsed_keeps_the_old_wording(self):
        """没有未解析块时，梯形图就是全部程序——说「本工程里」才准。

        到处写「梯形图里」会让读者以为这工具只管梯形图（它读的是整个程序的
        指令表）。与 `trace_signal` 同一口径：**主语跟着覆盖边界走**。
        """
        note = self.mod.judge(self._one_change(), {})["note"]
        self.assertIn("在本工程里没有驱动指令", note)
        self.assertIn("可能是外部写入", note)
        self.assertNotIn("梯形图", note)
        self.assertNotIn("ST 块", note)

    def test_load_index_returns_the_coverage_boundary(self):
        """`load_index()` 的第二个返回值就是结论的边界，不能吞在 meta 里。"""
        rows = self._index_rows()

        def fake(*_a, **_k):
            return rows, {"unparsed": {"st": 3, "fb": 0}}, [], {}

        with patch.object(self.mod.review, "review_project", fake):
            index, unparsed = self.mod.load_index("whatever.gx3")
        self.assertIn("M0", index)
        self.assertEqual(unparsed, {"st": 3, "fb": 0})

    def test_load_index_without_unparsed_blocks_gives_empty_dict(self):
        rows = self._index_rows()

        def fake(*_a, **_k):
            return rows, {}, [], {}

        with patch.object(self.mod.review, "review_project", fake):
            _index, unparsed = self.mod.load_index("whatever.gx3")
        self.assertEqual(unparsed, {})

    def test_timeline_footer_discloses_unparsed_blocks(self):
        """正文末尾必须有一句「只覆盖梯形图」——只写在某条 note 里会被漏读。"""
        verdicts = [self.mod.judge(self._one_change(), {})]
        text = self.mod.format_timeline(verdicts, "ms", 500.0, {"st": 2, "fb": 0})
        self.assertIn("覆盖边界", text)
        self.assertIn("2 个 ST 块未解析", text)
        self.assertIn("只覆盖梯形图", text)
        # 没有未解析块时不加这一行，免得每份输出都挂一句套话
        plain = self.mod.format_timeline(verdicts, "ms", 500.0, {})
        self.assertNotIn("覆盖边界", plain)

    # -- `--project` 的读法与失败口径（1.103.0）---------------------

    def _index_rows(self):
        """假 `review_project` 的返回值：一个程序、两条用法。"""
        class _Xref:
            uses = {"M0": [{"index": 0, "role": "驱动", "text": "OUT M0"},
                           {"index": 1, "role": "触点", "text": "LD M0"}],
                    "M1": [{"index": 2, "role": "驱动", "text": "OUT M1"}]}
        return [{"program": "p1", "xref": _Xref()}]

    def _fixture_csvs(self, tmp, events=6):
        ev = Path(tmp) / "e.csv"
        ev.write_text("time,code,msg\n" + "".join(
            "%d,1080,e%d\n" % (1000 + i * 1000, i) for i in range(events)),
            encoding="utf-8")
        val = Path(tmp) / "v.csv"
        val.write_text("time,device,value\n" + "".join(
            "%d,M%d,1\n" % (900 + i * 1000, i) for i in range(events)),
            encoding="utf-8")
        return ev, val

    def test_project_is_read_once_not_once_per_device(self):
        """6 条事件原来读 **6 遍**工程（每颗先行变化各读一次）。

        每次读都要解 ZIP、开 SQLite、解析全部指令表；事件表越大越慢，而且慢得
        没有理由——同一份工程内容被读了 N 遍。`load_index()` 一次读完建索引。
        """
        with tempfile.TemporaryDirectory() as tmp:
            ev, val = self._fixture_csvs(tmp)
            fake = Path(tmp) / "demo.gx3"
            fake.write_text("x", encoding="utf-8")
            calls = []
            rows = self._index_rows()

            def counted(*_a, **_k):
                calls.append(1)
                return rows, {}, [], {}

            with patch.object(self.mod.review, "review_project", counted):
                code, out, _err = self.run_cli(
                    "--events", str(ev), "--values", str(val),
                    "--project", str(fake), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1, "工程被读了 %d 遍" % len(calls))
        # 索引建对了：M0 既在 writes 又在 reads
        data = json.loads(out)
        self.assertIn("M0 由程序 p1 第 1 条写入", data["events"][0]["note"])

    def test_project_unparsed_reaches_the_json_payload(self):
        """`--json` 里必须有 `unparsed`，否则下游只看到「没有驱动指令」这句。"""
        with tempfile.TemporaryDirectory() as tmp:
            ev, _val = self._fixture_csvs(tmp, events=1)
            # 用一个索引里没有的软元件：这一条才会走到「没有驱动指令」那句
            val = Path(tmp) / "v2.csv"
            val.write_text("time,device,value\n900,D100,1\n", encoding="utf-8")
            fake = Path(tmp) / "demo.gx3"
            fake.write_text("x", encoding="utf-8")
            rows = self._index_rows()

            def fake_review(*_a, **_k):
                return rows, {"unparsed": {"st": 4, "fb": 0}}, [], {}

            with patch.object(self.mod.review, "review_project", fake_review):
                code, out, err = self.run_cli(
                    "--events", str(ev), "--values", str(val),
                    "--project", str(fake), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["unparsed"], {"st": 4, "fb": 0})
        self.assertIn("梯形图里没有驱动指令", data["events"][0]["note"])
        self.assertIn("4 个 ST 块未解析", err)

    def test_unreadable_project_is_not_silent(self):
        """`--project` 读不出来时，原来一个字都不提、退 0。

        `locate()` 把 `ContainerError` 吞成 `None`，而 `judge()` 只在「有先行变化」
        那条分支里才提一句——最常见的「窗口内什么都没变」整份输出不提工程，
        用户以为工程参与判断了。现在退 3（读取失败），跟 `review_program` /
        `gx3_container` 同一个码。
        """
        with tempfile.TemporaryDirectory() as tmp:
            ev, _val = self._fixture_csvs(tmp, events=1)
            fake = Path(tmp) / "fake.gx3"
            with zipfile.ZipFile(fake, "w") as archive:
                archive.writestr("a.txt", "x")
            code, out, err = self.run_cli("--events", str(ev), "--project", str(fake))
        self.assertEqual(code, 3)
        self.assertIn("工程读不出来", err)
        # 时间线照常给出——事件那部分本来就跟工程无关
        self.assertIn("时间线", out)

    def test_missing_project_is_a_param_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            ev, _val = self._fixture_csvs(tmp, events=1)
            code, _out, err = self.run_cli("--events", str(ev),
                                           "--project", "C:/__no__.gx3")
        self.assertEqual(code, 2)
        self.assertIn("工程不存在", err)

    # -- 命令行 ----------------------------------------------------

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.mod.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def write_fixture(self, tmp):
        events = Path(tmp) / "events.csv"
        events.write_text("时间,代码,说明\n10:00:01.000,3501,伺服报警\n",
                          encoding="utf-8")
        values = Path(tmp) / "values.csv"
        values.write_text("时间,软元件,值\n10:00:00.900,D100,1\n", encoding="utf-8")
        return events, values

    def test_unit_accepts_uppercase(self):
        """`--unit MS` 是自然写法（单位符号本来就大写），`choices` 只做精确匹配。"""
        with tempfile.TemporaryDirectory() as tmp:
            events, _values = self.write_fixture(tmp)
            for value, phrase in (("ms", "按毫秒解释"), ("MS", "按毫秒解释"),
                                  ("s", "按秒解释"), ("S", "按秒解释")):
                code, out, err = self.run_cli("--events", str(events),
                                              "--unit", value)
                self.assertEqual(code, 0, err)
                self.assertIn(phrase, out, value)

    def test_cli_json_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, values = self.write_fixture(tmp)
            code, out, _err = self.run_cli("--events", str(events), "--values",
                                           str(values), "--window", "500", "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["window_ms"], 500.0)
        self.assertEqual(payload["events"][0]["status"], "唯一先行变化")
        self.assertEqual(payload["events"][0]["suspects"], ["D100"])

    def test_cli_missing_column_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, _values = self.write_fixture(tmp)
            code, _out, err = self.run_cli("--events", str(events),
                                           "--time-col", "不存在")
        self.assertEqual(code, 2)
        self.assertIn("找不到列", err)

    def test_cli_empty_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "e.csv"
            empty.write_text("", encoding="utf-8")
            code, _out, err = self.run_cli("--events", str(empty))
        self.assertEqual(code, 2)
        self.assertIn("空文件", err)


class TraceSignalTests(unittest.TestCase):
    """1.61.0：上游信号溯源。

    守三件事：① 条件集按 `MPS` 分支切，不把整条梯级都算条件；② 只认「触点」
    角色，`引用`（数据操作数）不追；③ 追不下去时**说清是哪一种**，不把
    「没追到」写成「没有」。
    """

    PID_A = "aaaa0001"
    PID_B = "bbbb0002"

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "scripts"))
        spec = importlib.util.spec_from_file_location(
            "_trace_signal", root / "scripts" / "trace_signal.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    # -- 构造 ------------------------------------------------------

    @staticmethod
    def lct(lt, number, ct="a", vt="Abl"):
        return ("op=lct{op=#:lt=%s:ct=%s:as=[as{vt=%s}]}:as=[d{s=#:a=%s:vt=nn}]"
                % (lt, ct, vt, number))

    @staticmethod
    def cl(number, vt="Abl"):
        return ("op=cl{op=#:ct=a:as=[as{vt=%s}]}:as=[d{s=#:a=%s:vt=nn}]"
                % (vt, number))

    @classmethod
    def mil(cls, tokens, statements):
        head = ":".join(["V1", "2", "1", "27"] + list(tokens))
        body = ":".join("mc{%s}" % s for s in statements)
        return head + ":ms{el=[" + body + "]}"

    def make(self, programs, lddb_rows=None, folder=None, name="demo.gx3"):
        """造一个最小 `.gx3`；实现见模块级 `_build_gx3`（另一个测试类也要用）。"""
        return _build_gx3(self, programs, lddb_rows, folder, name)

    def one(self, tokens, statements):
        """单程序工程：程序 A 里一条梯级。"""
        return self.make([(self.PID_A, [self.mil(tokens, statements)])])

    # -- 条件集：按 MPS 分支切 -------------------------------------

    def test_branch_contacts_are_not_shared(self):
        """`MPS` 之后两个分支各写一个线圈，分支里的触点不能算到别人头上。

        `LD X0 | MPS | ANI X1 | OUT Y0 | MPP | ANI X2 | OUT Y1`
        → Y0 的条件是 X0+X1，Y1 是 X0+X2。共用前缀 `X0` 两边都有，分支触点不串。

        注意 `MPS` 后面**不能跟 `LD`**：`split_rungs` 把 `LD` 家族当梯级起点，
        `MPS | LD …` 会被切成两个梯级。全库 132 个梯级里 `MPS` 后面跟的都是
        `ANI`/`AND` 或比较类 `LD<=`，没有这种写法。
        """
        tokens = ["A", "X", "MPS", "A", "X", "OUT", "Y", "MPP",
                  "A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), "op=cl{op=#:ct=a}",
                      self.lct("a", 1, ct="b"), self.cl(0), "op=cl{op=#:ct=a}",
                      self.lct("a", 2, ct="b"), self.cl(1)]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "Y0")
        self.assertEqual(root["writes"][0]["conditions"], ["X0", "X1"])
        root, _stats = self.mod.trace(str(path), "Y1")
        self.assertEqual(root["writes"][0]["conditions"], ["X0", "X2"])

    def test_rung_without_mps_uses_whole_prefix(self):
        """没有 `MPS` 的梯级整条都是条件——纯串联没有分支歧义。"""
        tokens = ["A", "X", "A", "X", "OUT", "M"]
        statements = [self.lct("l", 0), self.lct("a", 1), self.cl(0)]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "M0")
        self.assertEqual(root["writes"][0]["conditions"], ["X0", "X1"])

    def test_reference_role_is_not_a_condition(self):
        """`MOV K5 D0` 里的 D0 是「引用」，方向未判定，不进条件集。"""
        tokens = ["MOV", "K", "D", "OUT", "Y"]
        statements = [
            "op=cl{op=#:ct=a:as=[as{vt=A16}:as{vt=Ar32}]}"
            ":as=[c{s=#:v=5}:d{s=#:a=0:vt=nn}]",
            self.cl(0),
        ]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "Y0")
        write = root["writes"][0]
        self.assertEqual(write["conditions"], [])
        self.assertIn("D0", write["referenced"])

    # -- 追不下去的四种情况 ----------------------------------------

    def test_external_input_stops_the_chain(self):
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        root, stats = self.mod.trace(str(path), "X0")
        self.assertIn("外部输入", root["note"])
        self.assertEqual(root["writes"], [])
        self.assertEqual(stats["nodes"], 1)

    def test_data_device_is_refused(self):
        path = self.one(["A", "X", "OUT", "Y"],
                        [self.lct("l", 0), self.cl(0)])
        with self.assertRaises(self.mod.TraceError):
            self.mod.trace(str(path), "D100")

    def test_unknown_device_says_no_reference(self):
        """「工程里没这个点」与「没人用线圈写它」是两件事，不能混成一句。"""
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "M99")
        self.assertIn("没有任何引用", root["note"])

    def test_device_without_coil_write_says_so(self):
        """有引用但没人用线圈写它——要说明数据指令可能写，不能断言「没有」。"""
        tokens = ["A", "M", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "M0")
        self.assertIn("无线圈写入", root["note"])
        self.assertIn("可能漏", root["note"])

    # -- 参数驱动的输出点 ------------------------------------------

    def test_axis_output_devices_reads_the_confirm_tables(self):
        """参数里勾了哪些 Y，要能按软元件列出来，并说清是哪根轴、哪张表。

        这是 `trace_signal` 敢说「Y0 由参数驱动」的前提。**数据源只有一处**
        （`AXIS_OUTPUT_NODES`）：`axis_config` 按轴给「有没有分配」（`R25` 用），
        `axis_output_devices` 按软元件给「属于哪根轴」（溯源用）。
        """
        review = self.mod.review
        names = {}
        node = 1
        for template in review.AXIS_OUTPUT_NODES:
            for axis in range(1, 5):
                names[node] = template % axis
                node += 1
        meta = {"model": "FX5U-32MR/ES", "params": [{"items": [
            # 轴1 的脉冲表第 0 项勾上 → Y0；第 4 项没勾（0x20 = 空格）
            {"node": 1, "elements": {0: 0x25cb, 4: 0x20}},
            # 轴3 的脉冲表第 2 项勾上 → Y2（双轴工程的轴号是 K2/K3）
            # 节点号按「表 × 轴」排：1–4 是 Pulse 的轴1–4，5–8 是 Cw，9–12 是 Ccw
            {"node": 3, "elements": {2: 0x25cb}},
        ]}]}
        got = review.axis_output_devices(meta, names)
        self.assertEqual(got, {
            "Y0": {"axis": 1, "kinds": ["Pulse"]},
            "Y2": {"axis": 3, "kinds": ["Pulse"]},
        })

    def test_axis_output_devices_refuses_other_models(self):
        """型号不是 `FX5U*` 就返回空——轴数与 Y 分配随型号变，猜不得。"""
        review = self.mod.review
        names = {1: "NID_HSIO_OCheck_C1PulseOutputPulse"}
        meta = {"model": "FX3U-32MR/ES",
                "params": [{"items": [{"node": 1, "elements": {0: 0x25cb}}]}]}
        self.assertEqual(review.axis_output_devices(meta, names), {})

    def test_param_driven_output_is_explained_not_called_missing(self):
        """参数勾的定位输出点，**不能**报成「编号可能打错」或「没人驱动」。

        `Y0` 在 `三菱高速脉冲-单轴.gx3` 里只有一条 `RST Y0 Y100`：脉冲由硬件从
        `Y0` 出，指令表里根本没有对应写入。工具若只说「只有一条 RST」，用户会
        得出「没人驱动 Y0」的错结论。
        """
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        original = self.mod.review.axis_output_devices
        self.mod.review.axis_output_devices = lambda meta: {
            "Y0": {"axis": 1, "kinds": ["Pulse"]}}
        try:
            root, stats = self.mod.trace(str(path), "Y0")
            text = self.mod.format_tree(root, stats, 3)
        finally:
            self.mod.review.axis_output_devices = original
        self.assertEqual(root.get("param"), {"axis": 1, "kinds": ["Pulse"]})
        self.assertIn("参数驱动", text)
        self.assertIn("轴 1", text)
        self.assertIn("指令表里没有对应的写入", text)

    def test_param_driven_point_without_any_reference_is_not_an_typo(self):
        """程序里一个字都没提的点，也可能是**配置正确**的输出点。

        `三菱高速脉冲-双轴.gx3` 的 `Y2` 就是这样：轴号 `K3` 进了 `DRVI`，脉冲从
        参数勾的 `Y2` 出。说成「编号可能打错」会把对的判成错的。
        """
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        original = self.mod.review.axis_output_devices
        self.mod.review.axis_output_devices = lambda meta: {
            "Y2": {"axis": 3, "kinds": ["Pulse"]}}
        try:
            root, stats = self.mod.trace(str(path), "Y2")
            text = self.mod.format_tree(root, stats, 3)
        finally:
            self.mod.review.axis_output_devices = original
        self.assertIn("不是靠指令驱动的", root["note"])
        self.assertNotIn("编号可能打错", root["note"])
        self.assertIn("轴 3", text)

    # -- 覆盖边界：没找到 ≠ 没写 ------------------------------------

    def test_st_blocks_are_disclosed_in_the_trace(self):
        """工程里有 ST 块没解析时，「梯形图里没有」必须跟着一句覆盖边界。

        `三菱高速脉冲-单轴.gx3` 有 5 个 ST 块。原来只说「工程里没有任何引用」，
        等于把「我没读到」写成「不存在」——`M99` 真写在 ST 里也看不出来。
        """
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.make([(self.PID_A, [self.mil(tokens, statements)])],
                         lddb_rows=[(1, "st_body"), (2, "st_title")])
        root, stats = self.mod.trace(str(path), "M99")
        text = self.mod.format_tree(root, stats, 3)
        self.assertEqual(stats.get("unparsed", {}).get("st"), 2)
        self.assertIn("覆盖边界", text)
        self.assertIn("ST 块未解析", text)
        self.assertIn("梯形图里没有任何引用", root["note"])

    def test_no_st_block_keeps_the_engineering_wide_wording(self):
        """没有未解析块时**不加**那句边界，也别把主语收窄成梯形图。

        反过来更糟：到处都写「梯形图里」，读者会以为这工具只管梯形图——
        它读的本来就是整个程序的 `MilDB` 指令表。
        """
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        root, stats = self.mod.trace(str(path), "M99")
        text = self.mod.format_tree(root, stats, 3)
        self.assertEqual(stats.get("unparsed") or {}, {})
        self.assertNotIn("覆盖边界", text)
        self.assertIn("工程里没有任何引用", root["note"])

    def test_unparsed_counts_reach_the_json_payload(self):
        """`--json` 也要带上覆盖边界——脚本消费方拿到的不能比人看到的少。"""
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.make([(self.PID_A, [self.mil(tokens, statements)])],
                         lddb_rows=[(1, "st_body")])
        _root, stats = self.mod.trace(str(path), "M99")
        self.assertEqual(stats["unparsed"]["st"], 1)

    # -- 多写入方 / 自保持 / 成环 ----------------------------------

    def test_multiple_writers_are_all_listed(self):
        """两个写入点不挑一个——都列出来，并在注里说明。"""
        tokens = ["A", "X", "OUT", "M", "A", "X", "RST", "M"]
        statements = [self.lct("l", 0), self.cl(0),
                      self.lct("l", 1), self.cl(0)]
        path = self.one(tokens, statements)
        root, stats = self.mod.trace(str(path), "M0")
        self.assertEqual(len(root["writes"]), 2)
        self.assertIn("不挑一个", root["note"])
        self.assertEqual(stats["multi"], 1)

    def test_self_hold_is_marked_not_expanded(self):
        tokens = ["A", "M", "OUT", "M"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        root, _stats = self.mod.trace(str(path), "M0")
        tags = [c.get("tag") for c in root["writes"][0]["children"]]
        self.assertIn("自保持", tags)

    def test_cycle_is_detected(self):
        """`LD M1 | OUT M0` + `LD M0 | OUT M1`：链会绕回来，必须停下并标「成环」。"""
        tokens = ["A", "M", "OUT", "M", "A", "M", "OUT", "M"]
        statements = [self.lct("l", 1), self.cl(0),
                      self.lct("l", 0), self.cl(1)]
        path = self.one(tokens, statements)
        root, stats = self.mod.trace(str(path), "M0", depth=5)
        self.assertGreaterEqual(stats["cycles"], 1)
        found = []

        def walk(node):
            for write in node.get("writes") or []:
                for child in write["children"]:
                    found.append(child.get("tag"))
                    walk(child)

        walk(root)
        self.assertIn("成环", found)

    # -- 跨程序 ----------------------------------------------------

    def test_cross_program_write_is_reported(self):
        """程序 A 写 M10、程序 B 用它驱动 Y0——链要跨过去，并标「跨程序」。"""
        path = self.make([
            (self.PID_A, [self.mil(["A", "X", "OUT", "M"],
                                   [self.lct("l", 0), self.cl(10)])]),
            (self.PID_B, [self.mil(["A", "M", "OUT", "Y"],
                                   [self.lct("l", 10), self.cl(0)])]),
        ])
        root, stats = self.mod.trace(str(path), "Y0")
        self.assertEqual(root["writes"][0]["program"], self.PID_B)
        child = root["writes"][0]["children"][0]
        self.assertEqual(child["device"], "M10")
        self.assertEqual(child["writes"][0]["program"], self.PID_A)
        self.assertEqual(child["writes"][0]["conditions"], ["X0"])
        self.assertEqual(stats["cross"], 0)  # M10 只被一个程序写
        self.assertEqual(stats["nodes"], 2)

    def test_cross_program_count_when_two_programs_write(self):
        path = self.make([
            (self.PID_A, [self.mil(["A", "X", "OUT", "M"],
                                   [self.lct("l", 0), self.cl(10)])]),
            (self.PID_B, [self.mil(["A", "X", "OUT", "M"],
                                   [self.lct("l", 1), self.cl(10)])]),
        ])
        _root, stats = self.mod.trace(str(path), "M10")
        self.assertEqual(stats["cross"], 1)


    # -- 覆盖边界：ST 块 --------------------------------------------------

    ST_BLOCK = "st=c{t=#:st=i}:dim=0x1"

    def test_st_blocks_are_counted_not_ignored(self):
        """有 ST 块就要报块数——一个字不说等于默认「全是梯形图」。"""
        path = self.make(
            [(self.PID_A, [self.mil(["A", "X", "OUT", "Y"],
                                    [self.lct("l", 0), self.cl(0)])])],
            lddb_rows=[(2, self.ST_BLOCK), (2, self.ST_BLOCK), (1, self.ST_BLOCK)])
        rows, meta, _problems, _comments = self.mod.review.review_project(str(path))
        self.assertEqual(meta["unparsed"]["st"], 3)
        self.assertEqual(len(rows), 1)

    def test_no_st_block_means_no_boundary_line(self):
        path = self.make([(self.PID_A, [self.mil(["A", "X", "OUT", "Y"],
                                                 [self.lct("l", 0), self.cl(0)])])])
        _rows, meta, _problems, _comments = self.mod.review.review_project(str(path))
        self.assertNotIn("unparsed", meta)
        text = self.mod.review.format_review(str(path), meta, [], [])
        self.assertNotIn("覆盖边界", text)

    def test_boundary_says_unread_not_empty(self):
        """措辞只能是「未解析」——本机没有一份有语句的 ST 样本，
        说不清「空块」和「没解出来」，所以不能写「空」。"""
        path = self.make(
            [(self.PID_A, [self.mil(["A", "X", "OUT", "Y"],
                                    [self.lct("l", 0), self.cl(0)])])],
            lddb_rows=[(2, self.ST_BLOCK)])
        rows, meta, problems, comments = self.mod.review.review_project(str(path))
        text = self.mod.review.format_review(str(path), meta, rows, problems)
        self.assertIn("未解析", text)
        self.assertIn("只在梯形图部分成立", text)
        self.assertNotIn("ST 块为空", text)

    def test_report_carries_the_caveat(self):
        path = self.make(
            [(self.PID_A, [self.mil(["A", "X", "OUT", "Y"],
                                    [self.lct("l", 0), self.cl(0)])])],
            lddb_rows=[(2, self.ST_BLOCK)])
        rows, meta, problems, comments = self.mod.review.review_project(str(path))
        report = self.mod.review.format_report(str(path), meta, rows, comments, problems)
        self.assertIn("覆盖边界", report)
        self.assertIn("这不是「确认没问题」", report)


    def test_batch_json_lists_unparsed_projects(self):
        """批量扫全库时，含未解析块的工程要单独列出来。

        只报「有发现的工程」的话，一个含 ST 块但梯形图干净的工程会整个不出现，
        等于说「这个工程没问题」。
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        rows = [self.mil(["A", "X", "OUT", "Y"], [self.lct("l", 0), self.cl(0)])]
        self.make([(self.PID_A, rows)], folder=folder, name="clean.gx3")
        self.make([(self.PID_A, rows)], lddb_rows=[(2, self.ST_BLOCK)],
                  folder=folder, name="withst.gx3")
        code, out, err = self.run_review("--all", "--root", folder, "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual([item["project"] for item in data["unparsed"]],
                         ["withst.gx3"])
        self.assertEqual(data["unparsed"][0]["blocks"]["st"], 1)

    def test_batch_terminal_prints_the_boundary(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        rows = [self.mil(["A", "X", "OUT", "Y"], [self.lct("l", 0), self.cl(0)])]
        self.make([(self.PID_A, rows)], lddb_rows=[(2, self.ST_BLOCK)],
                  folder=folder, name="withst.gx3")
        code, out, err = self.run_review("--all", "--root", folder, "--fail-on", "none")
        self.assertEqual(code, 0, err)
        self.assertIn("覆盖边界", out)
        self.assertIn("只在梯形图部分成立", out)

    # -- 批量路径的退出码不能被「写文件」带走（1.102.3）---------------

    def _warn_folder(self):
        """造一个带 R02 警告的工程目录：同一个 Y1 被两条 OUT 驱动。"""
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        rungs = [self.lct("l", 1), self.cl(1)]
        rows = [self.mil(["A", "X", "OUT", "Y"], rungs),
                self.mil(["A", "X", "OUT", "Y"], rungs)]
        self.make([(self.PID_A, rows)], folder=folder, name="dup.gx3")
        return folder

    def test_batch_report_does_not_swallow_the_gate(self):
        """`--report` / `--csv` 是「顺手存一份」，不是「提前收工」。

        1.102.3 之前批量路径写完文件后直接 `return 3 if failed else 0`，
        `--fail-on` 整个失效：同一批工程裸跑退 1，加个 `--report` 退 0。
        为了留证据顺手加的 `--report`，正好把 CI 门禁关掉——「假成功」。
        单工程路径早就为这事写过注释，批量路径漏改。
        """
        folder = self._warn_folder()
        bare, _out, _err = self.run_review("--all", "--root", folder,
                                           "--fail-on", "warn")
        self.assertEqual(bare, 1, "样例工程要真带警告，否则这条测试是空转")
        for flag, target in (("--report", os.path.join(folder, "rep")),
                             ("--csv", os.path.join(folder, "csv"))):
            code, _out, err = self.run_review("--all", "--root", folder,
                                              "--fail-on", "warn", flag, target)
            self.assertEqual(code, bare, "%s 改变了退出码：%s" % (flag, err))
        # 反过来也要成立：阈值关掉时三种写法都退 0，不能「加了参数才报错」。
        for extra in ((), ("--report", os.path.join(folder, "rep2"))):
            code, _out, err = self.run_review("--all", "--root", folder,
                                              "--fail-on", "none", *extra)
            self.assertEqual(code, 0, err)

    def test_batch_unreadable_project_still_exits_3_with_report(self):
        """读不到是 3，不是 0——写文件不能把「没读到」盖掉。

        两种「读不到」都要算：① 不是 ZIP（拷了一半）；② 是 ZIP 但里面
        没有工程（改名的压缩包）。第二种原来更糟——`programs()` 扫不到
        `*_MilDB.db` 就返回空，审查结论是「0 个程序、0 条发现」，看着像干净。
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        (Path(folder) / "broken.gx3").write_bytes(b"not a zip")
        with zipfile.ZipFile(Path(folder) / "fake.gx3", "w") as archive:
            archive.writestr("readme.txt", "hello")
        for name in ("broken.gx3", "fake.gx3"):
            self.assertTrue(os.path.isfile(os.path.join(folder, name)))
        bare, _out, err = self.run_review(
            "--all", "--root", folder, "--fail-on", "warn")
        self.assertEqual(bare, 3, err)
        code, _out, err = self.run_review("--all", "--root", folder,
                                          "--report", os.path.join(folder, "rep"))
        self.assertEqual(code, 3, err)
        self.assertIn("不是有效的 .gx3", err)
        self.assertIn("不是 GX Works3 工程", err)

    def test_batch_json_and_report_coexist(self):
        """`--json` 和 `--report` 可以并存：CI 常常两个都要。

        单工程路径一直支持（JSON 打到终端、报告写进文件），批量路径原来
        写成 `if report: ... return`，`--json` 被静默丢掉。

        **1.132.0 更正**：这个用例原来断言 `"已写出" in out`，再
        `json.loads(out[out.index("{"):])` 把前面那行人话切掉——**把「stdout 被
        污染」写成了预期**。切片让它看着没问题，真实调用方
        `json.loads(stdout)` 报 `Extra data: line 2 column 1`。
        现在断言：进度提示在 **stderr**，stdout 是**整段** JSON，不切。
        """
        folder = self._warn_folder()
        code, out, err = self.run_review(
            "--all", "--root", folder, "--fail-on", "warn",
            "--json", "--report", os.path.join(folder, "rep"))
        self.assertEqual(code, 1, err)
        self.assertIn("已写出", err, "进度提示该进 stderr")
        self.assertNotIn("已写出", out, "stdout 是 JSON 通道，不许混人话")
        data = json.loads(out)
        self.assertEqual([item["project"] for item in data["projects"]], ["dup.gx3"])

    # -- 批量路径与单工程路径的口径差（1.102.9）--------------------

    def _one_project_folder(self, name="one.gx3"):
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        rows = [self.mil(["A", "X", "OUT", "Y"], [self.lct("l", 0), self.cl(0)])]
        self.make([(self.PID_A, rows)], folder=folder, name=name)
        return folder

    def test_all_skipped_is_not_clean(self):
        """`--program <id>` 一个工程都没有时，不能退 0。

        原来输出「工程 0 个 ｜ 合计 错误 0 ｜ 警告 0 ｜ 提示 0」并退 **0**——
        三行零读起来是「全库都查过了，干净」，实际一个都没查。而单工程路径对
        同一件事退 2（「工程里没有程序 X」）：同一件事两条路径两个码，且批量
        那个方向是「假干净」。
        """
        folder = self._one_project_folder()
        code, out, _err = self.run_review("--all", "--root", folder,
                                          "--program", "nosuchprog")
        self.assertEqual(code, 2, out)
        self.assertIn("一个都没查", out)
        # 「合计 错误 0 ｜ 警告 0 ｜ 提示 0」是「查过了没问题」的排版，
        # 用在这里等于把「没查」说成「没问题」。
        self.assertNotIn("合计", out)

    def test_all_skipped_json_says_error(self):
        folder = self._one_project_folder()
        code, out, err = self.run_review("--all", "--root", folder,
                                         "--program", "nosuchprog", "--json")
        self.assertEqual(code, 2)
        data = json.loads(out)
        self.assertEqual(data["projects"], [])
        self.assertEqual(data["totals"], {"error": 0, "warn": 0, "info": 0})
        self.assertIn("一个都没查", data["error"])
        # stdout 是机器格式，人话补在 stderr
        self.assertIn("一个都没查", err)

    def test_single_and_batch_agree_when_program_is_missing(self):
        """同一件事两条路径同一个码——1.102.4 立的规矩，批量这条漏了。"""
        folder = self._one_project_folder()
        project = os.path.join(folder, "one.gx3")
        single, _out, _err = self.run_review("--project", project,
                                             "--program", "nosuchprog")
        batch, _out, _err = self.run_review("--all", "--root", folder,
                                            "--program", "nosuchprog")
        self.assertEqual((single, batch), (2, 2))

    def test_batch_json_carries_meta_but_not_the_raw_params(self):
        """批量 JSON 每个工程都要带 `meta`——否则连「这是什么机型」都没有。

        `meta` 里 355 KB 是 `.w3pa` 原始记录，23 个工程全带上会把 147 KB 的
        输出撑到 22.9 MB（155 倍），所以批量路径原来整块丢掉，连带丢了
        `unit`/`model`/`programs_total` 这一层。`meta_summary()` 只取那 315 字节。
        """
        folder = self._one_project_folder()
        code, out, err = self.run_review("--all", "--root", folder,
                                         "--fail-on", "none", "--json")
        self.assertEqual(code, 0, err)
        entry = json.loads(out)["projects"][0]
        self.assertIn("meta", entry)
        self.assertNotIn("params", entry["meta"])
        for key in ("programs_total", "programs_reviewed"):
            self.assertIn(key, entry["meta"])

    def test_meta_summary_keeps_everything_except_records(self):
        meta = {"unit": "FX5U", "model": "FX5U-32MR/ES", "params": [1, 2, 3],
                "unparsed": {"st": 1}, "programs_total": 2}
        self.assertEqual(
            self.mod.review.meta_summary(meta),
            {"unit": "FX5U", "model": "FX5U-32MR/ES", "programs_total": 2})

    def test_batch_text_shows_the_cpu_model(self):
        """批量输出要跟单工程一样带机型。

        `R24`（模拟量通道）这类发现能不能信，取决于这颗 CPU 有没有那个通道。
        单工程路径一直印「CPU FX5U-32MR/ES」，批量路径原来一个字都不说。
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        rungs = [self.lct("l", 1), self.cl(1)]
        rows = [self.mil(["A", "X", "OUT", "Y"], rungs),
                self.mil(["A", "X", "OUT", "Y"], rungs)]
        self.make([(self.PID_A, rows)], folder=folder, name="dup.gx3")
        unit = {"model": "FX5U-32MR/ES", "inputs": 16, "outputs": 16}
        with patch.object(self.mod.review.container_mod.Container,
                          "unit_config", lambda _self: unit):
            code, out, err = self.run_review("--all", "--root", folder,
                                             "--fail-on", "warn")
        self.assertEqual(code, 1, err)
        self.assertIn("FX5U-32MR/ES", out)

    # -- 退出码与 `--depth` 提示（1.103.0）--------------------------

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.mod.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_unreadable_project_exits_3(self):
        """同一个坏工程：`review_program`/`gx3_container` 退 3，这里原来退 2。

        「改命令行」和「去修文件」是两种处置，CI 得能分开。
        """
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "fake.gx3"
            with zipfile.ZipFile(fake, "w") as archive:
                archive.writestr("a.txt", "x")
            code, _out, err = self._run(["--project", str(fake), "--device", "Y0"])
        self.assertEqual(code, 3)
        self.assertIn("读不了工程", err)

    def test_missing_project_exits_2(self):
        code, _out, err = self._run(["--project", "C:/__no__.gx3", "--device", "Y0"])
        self.assertEqual(code, 2)
        self.assertIn("工程不存在", err)

    def test_data_device_is_still_a_param_error(self):
        """读失败改成 3 之后，用法错必须仍然是 2——别把两类搅回去。"""
        path = self.one(["A", "X", "OUT", "Y"], [self.lct("l", 0), self.cl(0)])
        code, _out, err = self._run(["--project", str(path), "--device", "D0"])
        self.assertEqual(code, 2)
        self.assertIn("数据软元件", err)

    def _chain(self, length=10):
        """`M0 ← M1 ← … ← M{length-1}`：每级一条 `LD M(i+1) / OUT Mi`。"""
        rows = [self.mil(["A", "M", "OUT", "M"], [self.lct("l", i + 1), self.cl(i)])
                for i in range(length - 1, -1, -1)]
        return self.make([(self.PID_A, rows)])

    @staticmethod
    def _depth_notes(node):
        notes = []
        for write in node.get("writes") or []:
            for child in write["children"]:
                if child.get("tag") == "深度到顶":
                    notes.append(child["note"])
                notes.extend(TraceSignalTests._depth_notes(child))
        return notes

    def test_depth_cap_does_not_advise_an_impossible_flag(self):
        """到了 `--depth` 上限还说「加 --depth 可继续」，用户照做不会有任何变化。

        `--depth 999` 一样被 `min(args.depth, _MAX_DEPTH)` 夹回上限。提示给出的
        动作必须是**可执行**的，否则它只是在解释「为什么停在这」。

        链长跟着 `_MAX_DEPTH` 走：写死 10 的时候，上限一改成 32 这条就**空转**
        （没有「深度到顶」节点，`assertTrue(notes)` 直接红）——那正是它该有的
        反应，比静默通过好。
        """
        path = self._chain(self.mod._MAX_DEPTH + 2)
        root, _stats = self.mod.trace(str(path), "M0", self.mod._MAX_DEPTH)
        notes = self._depth_notes(root)
        self.assertTrue(notes, "链要够深，否则这条是空转")
        for note in notes:
            self.assertNotIn("可继续", note)
            self.assertIn(str(self.mod._MAX_DEPTH), note)

    def test_depth_below_cap_still_advises(self):
        path = self._chain(10)
        root, _stats = self.mod.trace(str(path), "M0", 3)
        notes = self._depth_notes(root)
        self.assertTrue(notes)
        for note in notes:
            self.assertIn("可继续", note)

    def test_cap_is_deeper_than_a_ten_level_chain(self):
        """上限不能贴着实测最深值——贴着就是零余量。

        本机 23 个工程、115 个有写入点的软元件实测最深 **8 层**，而原来
        `_MAX_DEPTH` 正好写 8：再深一层就撞墙，墙上的话还是「再深要改工具」。
        这里拿一条 10 层的合成链当门槛：上限必须比它深，且 10 层要能一次走完
        （没有「深度到顶」）。
        """
        self.assertGreater(self.mod._MAX_DEPTH, 10)
        path = self._chain(10)
        root, _stats = self.mod.trace(str(path), "M0", 10)
        self.assertEqual(self._depth_notes(root), [],
                         "10 层的链在上限以内，不该出现「深度到顶」")

    def test_cap_does_not_break_cycle_detection(self):
        """上限放大后，成环还得靠 `path` 挡住——不是靠深度。

        `M0 ← M1 ← M0` 在 `_MAX_DEPTH` 下必须立刻停：能停说明终止性来自
        成环判据与节点预算，把深度放到 32 并没有把「无限递归」放进来。
        """
        rows = [self.mil(["A", "M", "OUT", "M"], [self.lct("l", 1), self.cl(0)]),
                self.mil(["A", "M", "OUT", "M"], [self.lct("l", 0), self.cl(1)])]
        path = self.make([(self.PID_A, rows)])
        root, stats = self.mod.trace(str(path), "M0", self.mod._MAX_DEPTH)
        self.assertGreaterEqual(stats["cycles"], 1, "没判出成环，这条是空转")
        self.assertLess(stats["nodes"], 10, "成环没被挡住，节点数炸了")

    # -- 「加到几层才看全」得是跑出来的（1.105.1）-------------------------

    def test_truncation_reports_the_depth_that_shows_everything(self):
        """`--depth 3` 截断时要说「加到几」，而且那个数必须真的够。

        10 级链：3 层截断 → 报 10。**报出来的数由实际再跑一遍验证**，不是
        拿「层数相加」算的（树形会随深度变，`expanded` 的去重顺序跟着变，
        任何公式都会差一两层——第一版就是这么错的）。
        """
        path = self._chain(10)
        root, stats = self.mod.trace(str(path), "M0", 3)
        self.assertEqual(stats["depth_cut"], 1, "链没被截断，这条是空转")
        self.assertEqual(stats["depth_needed"], 10)
        # 自我验证：按它说的深度再跑一遍，必须一处不截断。
        _root2, stats2 = self.mod.trace(str(path), "M0", stats["depth_needed"])
        self.assertEqual(stats2["depth_cut"], 0)

    def test_truncation_summary_lists_cut_branches(self):
        path = self._chain(10)
        code, out, _err = self.run_cli("--project", str(path),
                                       "--device", "M0", "--depth", "3")
        self.assertEqual(code, 0)
        self.assertIn("深度到顶", out)
        self.assertIn("M3", out)
        self.assertIn("`--depth 10` 可看全", out)

    def test_no_cut_means_no_depth_advice(self):
        """没截断就别多嘴——一条 3 级链在 `--depth 3` 下已经看全。"""
        path = self._chain(3)
        _root, stats = self.mod.trace(str(path), "M0", 3)
        self.assertEqual(stats["depth_cut"], 0)
        self.assertNotIn("depth_needed", stats)

    def test_depth_search_is_bounded_and_says_so(self):
        """试不到头就说试不到，不能编一个数。

        20 级链、从 3 层起试：`_DEPTH_TRIES` 封顶，够不着 20，所以
        `depth_needed` 为空，文本要说「仍没到头」而不是给个假深度。
        """
        path = self._chain(20)
        _root, stats = self.mod.trace(str(path), "M0", 3)
        self.assertGreater(stats["depth_cut"], 0)
        self.assertIsNone(stats["depth_needed"])
        code, out, _err = self.run_cli("--project", str(path),
                                       "--device", "M0", "--depth", "3")
        self.assertEqual(code, 0)
        self.assertIn("仍没到头", out)
        self.assertNotIn("可看全", out)

    # -- CLI -------------------------------------------------------

    def run_cli(self, *argv):
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mod.main(list(argv))
        return code, buf.getvalue(), err.getvalue()

    def run_review(self, *argv):
        """跑 `review_program.main`——批量那两条测的是审查入口，不是溯源入口。"""
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mod.review.main(list(argv))
        return code, buf.getvalue(), err.getvalue()

    def test_cli_json_shape(self):
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        code, out, _err = self.run_cli("--project", str(path),
                                       "--device", "y0", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["device"], "Y0")   # 小写输入也归一
        self.assertEqual(data["depth"], 3)
        self.assertIn("stats", data)
        self.assertEqual(data["tree"]["writes"][0]["conditions"], ["X0"])

    def test_cli_data_device_exits_2(self):
        path = self.one(["A", "X", "OUT", "Y"],
                        [self.lct("l", 0), self.cl(0)])
        code, _out, err = self.run_cli("--project", str(path), "--device", "D0")
        self.assertEqual(code, 2)
        self.assertIn("数据软元件", err)

    def test_cli_depth_is_clamped(self):
        tokens = ["A", "X", "OUT", "Y"]
        statements = [self.lct("l", 0), self.cl(0)]
        path = self.one(tokens, statements)
        code, out, _err = self.run_cli("--project", str(path),
                                       "--device", "Y0", "--depth", "99")
        self.assertEqual(code, 0)
        # 不写死 8：夹的是哪个数由 `_MAX_DEPTH` 决定，写死就等着漂。
        self.assertIn("深度 %d" % self.mod._MAX_DEPTH, out)


class FalsePositiveFixTests(unittest.TestCase):
    """1.62.0：三条误报修正（`R03` / `R06` / `R07`）。

    三条都是同一个病根：**`xref.uses` 只记「用了」，不记方向**。拿它当
    「写」或「没写」的证据，就会把 `HSCS … M2`（置位目标）报成「从不驱动」。
    修法是「说不清就不报」，而不是补一张猜出来的方向表。
    """

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_review_program_fp", scripts / "review_program.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def review(self, *texts):
        instructions = [{"text": text} for text in texts]
        findings, _xref = self.mod.review("p1", instructions, True)
        return findings

    def hits(self, code, *texts):
        return [item for item in self.review(*texts) if item["code"] == code]

    # -- R03：SET → RST → SET 是正常的重新置位 ----------------------

    def test_two_sets_with_identical_condition_is_reported(self):
        """两条梯级的条件一字不差——复制粘贴后忘了改条件，是硬证据。"""
        hit = self.hits(
            "R03", "LD X0", "SET M1", "LD X0", "SET M1", "END")
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "warn")
        self.assertIn("一字不差", hit[0]["message"])
        self.assertEqual(len(hit[0]["evidence"]), 1)
        self.assertIn("第 2/4 条", hit[0]["evidence"][0])

    def test_parallel_sets_with_different_conditions_are_not_reported(self):
        """`LD X0 SET M1` + `LD X1 SET M1` 是并联置位，条件不同就不报。

        `SET` 幂等，多处置位本身不出错——全库 4 条实测发现（`三菱运料系统` 的
        `Y2` 在 M1/M2/M3 三个顺序步下、`投币系统` 的 `M0` 在三个并联分支下）
        条件全都不同，旧判据把它们全报了。
        """
        self.assertEqual(self.hits(
            "R03", "LD X0", "SET M1", "LD X1", "SET M1", "END"), [])

    def test_set_reset_set_is_not_reported(self):
        """`SET M1` → `RST M1` → `SET M1` 是「复位后再置位」，不是缺陷。"""
        self.assertEqual(self.hits(
            "R03", "LD X0", "SET M1", "LD X1", "RST M1", "LD X2", "SET M1", "END"), [])

    def test_identical_condition_across_three_sets_counts_once(self):
        """三处条件全一样 → 一组重复，证据里三条都列出来。"""
        hit = self.hits("R03", "LD X0", "SET M1", "LD X0", "SET M1",
                        "LD X0", "SET M1", "END")
        self.assertEqual(len(hit), 1)
        self.assertEqual(len(hit[0]["evidence"]), 1)
        self.assertIn("第 2/4/6 条", hit[0]["evidence"][0])

    def test_old_wording_is_gone(self):
        """旧文案「两次 SET 之间没有 RST」「被 SET 了 N 次」都是错的口径。"""
        hit = self.hits("R03", "LD X0", "SET M1", "LD X0", "SET M1", "END")
        self.assertNotIn("被 SET 了", hit[0]["message"])
        self.assertNotIn("两次 SET 之间", hit[0]["message"])

    # -- R07：以数据操作数出现过的不报 ------------------------------

    def test_data_operand_device_is_not_reported(self):
        """`LD M2` + `HSCS K20000 K1 M2`：既当触点读、又当置位目标。

        这是实测里 4 条 R07 中 3 条的形态——报「从不驱动」是假结论。
        """
        self.assertEqual(self.hits(
            "R07", "LD M2", "OUT Y0", "HSCS K20000 K1 M2", "END"), [])

    def test_reference_only_device_is_not_a_candidate(self):
        """只当数据操作数出现过、从没当触点读的，R07 本来就不该管它。"""
        self.assertEqual(self.hits(
            "R07", "LD X0", "OUT Y0", "HSCS K20000 K1 M2", "END"), [])

    def test_pure_contact_device_is_still_reported(self):
        hit = self.hits("R07", "LD M9", "OUT Y0", "END")
        self.assertEqual(len(hit), 1)
        self.assertIn("M9", hit[0]["message"])
        # 1.63.0 改口径：说「没有置位路径」而不是「没有任何写入」——`RST` 也是写入
        self.assertIn("没有置位路径", hit[0]["message"])
        self.assertIn("连写入痕迹都没有", hit[0]["message"])

    def test_device_name_is_not_repeated_in_r07_message(self):
        """`M9` 已经在主体里列过，不能再出现在「另外 N 个」里。

        1.63.0 的初版文案写的是「另有 N 个（…）连写入痕迹都没有」——`clean` 是
        `undriven` 的子集，同一个名字出现两次。改成「其中 / 另外」的从属说法。
        """
        hit = self.hits("R07", "LD M9", "OUT Y0", "END")
        self.assertEqual(hit[0]["message"].count("M9"), 1)

    def test_range_reset_only_device_says_zeroed_not_never_written(self):
        """`RST M0 M100` 是写入痕迹——不能报「既没有线圈写入、也没有数据操作数引用」。"""
        hit = self.hits("R07", "RST M0 M100", "LD M9", "OUT Y0", "END")
        self.assertEqual(len(hit), 1)
        self.assertIn("范围清零", hit[0]["message"])
        self.assertIn("读到的一直是 0", hit[0]["message"])
        self.assertNotIn("连写入痕迹都没有", hit[0]["message"])

    def test_excluded_devices_are_named_not_silently_dropped(self):
        """排除掉几个也要说出来——静默少报和误报一样糟。"""
        hit = self.hits("R07", "LD M9", "LD M2", "OUT Y0",
                        "HSCS K20000 K1 M2", "END")
        self.assertEqual(len(hit), 1)
        self.assertIn("另有 1 个", hit[0]["message"])
        self.assertIn("M2", hit[0]["message"])
        self.assertIn("未计入", hit[0]["message"])

    def test_no_claim_of_never_driven_when_ambiguous(self):
        hit = self.hits("R07", "LD M9", "LD M2", "OUT Y0",
                        "HSCS K20000 K1 M2", "END")
        self.assertNotIn("从不驱动", hit[0]["message"])

    # -- R06：输出点同理 -------------------------------------------

    def test_output_with_data_operand_is_not_reported(self):
        """`BMOV D0 Y0 K8` 批量写 Y0——角色只是「引用」，不能报「没驱动」。"""
        self.assertEqual(self.hits(
            "R06", "LD Y0", "OUT M0", "BMOV D0 Y0 K8", "END"), [])

    def test_output_without_any_write_is_still_an_error(self):
        hit = self.hits("R06", "LD Y0", "OUT M0", "END")
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["level"], "error")
        self.assertIn("没有置位路径", hit[0]["message"])

    def test_output_only_range_reset_says_zeroed(self):
        """`RST Y0 Y100` 把 `Y1` 清零过——不能报「没有任何写入」。"""
        hit = self.hits("R06", "RST Y0 Y100", "LD Y1", "OUT M0", "END")
        self.assertEqual(len(hit), 1)
        self.assertIn("范围清零", hit[0]["message"])



class CliExitCodeTests(unittest.TestCase):
    """1.62.0：`--csv` 不能再把退出码吞掉。

    以前 `--csv` 分支最后一句是 `return 0`，于是：
    - `--report` 被静默丢掉（两个都写时只出 CSV）；
    - `--fail-on` 完全失效——CI 里 `--csv --fail-on info` 永远退 0，
      是「假成功」，和 v1.57.0 修的批量假成功同一类。
    """

    PID = "cccc0003"

    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        spec = importlib.util.spec_from_file_location(
            "_review_cli", scripts / "review_program.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def dirty(self):
        """双线圈 → 一条警告。"""
        rows = [
            TraceSignalTests.mil(["A", "X", "OUT", "Y"],
                                 [TraceSignalTests.lct("l", 0),
                                  TraceSignalTests.cl(0)]),
            TraceSignalTests.mil(["A", "X", "OUT", "Y"],
                                 [TraceSignalTests.lct("l", 1),
                                  TraceSignalTests.cl(0)]),
        ]
        return _build_gx3(self, [(self.PID, rows)])

    def clean(self):
        rows = [TraceSignalTests.mil(["A", "X", "OUT", "Y"],
                                     [TraceSignalTests.lct("l", 0),
                                      TraceSignalTests.cl(0)])]
        return _build_gx3(self, [(self.PID, rows)])

    def run_review(self, *argv):
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = self.mod.main(list(argv))
        return code, buf.getvalue(), err.getvalue()

    def test_csv_honours_fail_on(self):
        """带 `--csv` 时 `--fail-on` 必须照样生效——否则 CI 永远绿。"""
        with tempfile.TemporaryDirectory() as out:
            code, _o, _e = self.run_review("--project", str(self.dirty()),
                                           "--csv", out, "--fail-on", "warn")
        self.assertEqual(code, 1)

    def test_csv_without_threshold_is_zero(self):
        with tempfile.TemporaryDirectory() as out:
            code, _o, _e = self.run_review("--project", str(self.clean()),
                                           "--csv", out, "--fail-on", "error")
        self.assertEqual(code, 0)

    def test_report_and_csv_both_written(self):
        """两个都给时不能只写一个——以前 `--csv` 提前 return，报告静默消失。"""
        with tempfile.TemporaryDirectory() as out:
            report = Path(out) / "r.md"
            csv_dir = Path(out) / "csv"
            code, stdout, _e = self.run_review(
                "--project", str(self.dirty()), "--csv", str(csv_dir),
                "--report", str(report))
            self.assertEqual(code, 0)
            self.assertTrue(report.exists(), "报告没写出来")
            self.assertTrue(any(csv_dir.glob("*.csv")), "CSV 没写出来")
            self.assertIn("已写出报告", stdout)
            # 写文件时终端不再打审查结果（那是给人看的，报告里已有全文）
            self.assertNotIn("｜ CPU", stdout)

    def test_json_still_prints_alongside_files(self):
        """`--csv --json`：文件要写，JSON 也要打——CI 常常两个都要。"""
        with tempfile.TemporaryDirectory() as out:
            code, stdout, _e = self.run_review(
                "--project", str(self.clean()), "--csv", out, "--json")
            self.assertEqual(code, 0)
            self.assertIn('"project"', stdout)
            self.assertTrue(any(Path(out).glob("*.csv")))

    # ---- 输出路径是目录还是文件（1.102.0） ----

    def test_csv_argument_is_a_directory_not_a_file(self):
        """`--csv x.csv` 不能建出一个名叫 `x.csv` 的目录。

        flag 叫 `--csv`、又要传路径，用户自然会写 `报告.csv`——以前会静默建出
        目录 `报告.csv/`，里面四个 csv，看起来像个坏掉的文件。
        """
        with tempfile.TemporaryDirectory() as out:
            target = Path(out) / "报告.csv"
            code, _o, err = self.run_review(
                "--project", str(self.clean()), "--csv", str(target))
            self.assertEqual(code, 0)
            self.assertFalse(target.exists(), "还是建出了 `报告.csv` 目录")
            self.assertTrue((Path(out) / "报告").is_dir(), "没有按 `报告` 建目录")
            self.assertTrue(any((Path(out) / "报告").glob("*.csv")))
            self.assertIn(".csv", err, "改了目录名要说一声")

    def test_csv_refuses_a_path_that_is_an_existing_file(self):
        """指向已存在的文件要退 2 并说清「这是目录」，不能抛 Python 栈。

        以前 `os.makedirs` 直接抛 `FileExistsError`，用户看到的是 traceback。
        """
        with tempfile.TemporaryDirectory() as out:
            target = Path(out) / "占位.csv"
            target.write_text("已有内容", encoding="utf-8")
            code, stdout, err = self.run_review(
                "--project", str(self.clean()), "--csv", str(target))
            self.assertEqual(code, 2)
            self.assertIn("目录", err)
            self.assertIn("不是文件", err)
            self.assertNotIn("Traceback", stdout + err)
            # 原文件不能被改写
            self.assertEqual(target.read_text(encoding="utf-8"), "已有内容")

    def test_report_refuses_an_existing_directory_for_one_project(self):
        """单工程的 `--report` 是文件；给目录会抛 `IsADirectoryError`。"""
        with tempfile.TemporaryDirectory() as out:
            code, stdout, err = self.run_review(
                "--project", str(self.clean()), "--report", out)
            self.assertEqual(code, 2)
            self.assertIn("不是目录", err)
            self.assertIn("--all", err, "要告诉用户什么时候才是目录")
            self.assertNotIn("Traceback", stdout + err)

    def test_resolve_out_dir_strips_csv_suffix_only(self):
        """只有 `.csv` 后缀会被去掉；`.md` / 普通名字原样当目录。"""
        with tempfile.TemporaryDirectory() as out:
            resolved, note, error = self.mod._resolve_out_dir(
                str(Path(out) / "a.csv"), "--csv", "，里面会写 4 个 csv")
            self.assertEqual(error, "")
            self.assertTrue(resolved.endswith("a"))
            self.assertIn("4 个 csv", note)
            for name in ("b.md", "c"):
                resolved, note, error = self.mod._resolve_out_dir(
                    str(Path(out) / name), "--csv")
                self.assertEqual((note, error), ("", ""))
                self.assertTrue(resolved.endswith(name))
            self.assertNotEqual(
                self.mod._resolve_out_dir("", "--csv")[2], "",
                "空路径要报错，不能当成当前目录")

    def test_check_out_file_rejects_a_directory(self):
        with tempfile.TemporaryDirectory() as out:
            self.assertNotEqual(
                self.mod._check_out_file(out, "--report"), "")
            self.assertNotEqual(
                self.mod._check_out_file("", "--report"), "")
            self.assertEqual(
                self.mod._check_out_file(str(Path(out) / "r.md"), "--report"), "")

if __name__ == "__main__":
    unittest.main(verbosity=2)
