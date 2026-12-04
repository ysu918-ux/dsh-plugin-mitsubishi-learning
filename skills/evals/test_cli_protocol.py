#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读 CLI 的协议层：握手、错误码、超时、JSON 契约、版本出口。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_cli_protocol.py`。
"""
import ast
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class MCPTests(unittest.TestCase):
    # 常规用例给足 5 秒，避免 Windows 冷启动把协议失败误报成超时；
    # 刻意验证超时的用例仍显式传 0.3/0.4 秒。
    def list_tools(self, mode="success", payload=None, timeout=5.0):
        return cli.mcp_list_tools(sys.executable, fake_server_args(mode, payload), timeout=timeout)

    def call_tool(self, mode="success", payload=None, timeout=5.0):
        return cli.mcp_call_tool(
            sys.executable, fake_server_args(mode, payload), "listar_programas",
            {"ruta_gx3": "mock.gx3"}, timeout=timeout,
        )

    def assert_failure(self, result, error_fragment):
        self.assertIsInstance(result, dict)
        self.assertIs(result.get("ok"), False)
        self.assertIn(error_fragment, result["error"])
        json.dumps(result)

    def test_write_tools_rejected_before_process_start(self):
        with patch.object(cli.subprocess, "Popen") as popen:
            for tool in ("escribir_ld", "write_project", "delete_program", "", "leer_ld "):
                with self.subTest(tool=tool):
                    result = cli.mcp_call_tool("unused", [], tool, {})
                    self.assert_failure(result, "只读白名单")
            popen.assert_not_called()

    def test_process_start_failure_is_json_dictionary(self):
        with patch.object(cli.subprocess, "Popen", side_effect=OSError("mock startup failure")):
            result = cli.mcp_list_tools("unused", [])
        self.assert_failure(result, "OSError: mock startup failure")

    def test_list_success_sorts_and_deduplicates(self):
        result = self.list_tools()
        self.assertIs(result["ok"], True)
        self.assertEqual(result["server"], "inline-fake")
        self.assertEqual(result["protocol_version"], "2025-06-18")
        self.assertEqual(result["tools"], ["alpha", "zeta"])
        self.assertEqual(result["tool_count"], 2)

    def test_call_success_joins_text_and_keeps_structured_content(self):
        result = self.call_tool()
        self.assertIs(result["ok"], True)
        self.assertEqual(result["tool"], "listar_programas")
        self.assertEqual(result["text"], "first\nsecond")
        self.assertEqual(result["structured"], {"programs": ["MAIN"]})

    def test_stdout_noise_arrays_scalars_and_wrong_ids_are_ignored(self):
        result = self.list_tools("noise")
        self.assertIs(result["ok"], True)
        self.assertEqual(result["tools"], ["alpha", "zeta"])

    def test_stderr_fake_success_is_never_accepted(self):
        result = self.list_tools("stderr_success", timeout=0.4)
        self.assert_failure(result, "TimeoutError")
        self.assertIn("forged", "\n".join(result.get("stderr_tail", [])))
        self.assertNotIn("tools", result)

    def test_stdout_eof_fails_without_waiting_for_live_process(self):
        result = self.list_tools("stdout_eof", timeout=5.0)
        self.assert_failure(result, "EOFError")
        self.assertIn("关闭 stdout", result["error"])
        self.assertNotIn("TimeoutError", result["error"])

    def test_initialize_json_rpc_error(self):
        self.assert_failure(self.list_tools("init_error"), "init failed")

    def test_initialize_method_not_found_hints_stateless_spec(self):
        """initialize 返回 -32601 时，错误里要带无状态规范的判断提示。"""
        result = self.list_tools("init_stateless")
        self.assert_failure(result, "Method not found")
        self.assertIn(cli.MCP_STATELESS_SPEC, result["error"])
        self.assertIn(cli.MCP_PROTOCOL_VERSION, result["error"])

    def test_protocol_version_constant_is_stateful(self):
        """握手版本必须是常量且有状态路径，防止被无意改成别的值。"""
        self.assertEqual(cli.MCP_PROTOCOL_VERSION, "2025-06-18")
        self.assertNotEqual(cli.MCP_PROTOCOL_VERSION, cli.MCP_STATELESS_SPEC)

    def test_tool_request_json_rpc_error(self):
        self.assert_failure(self.call_tool("rpc_error"), "bad parameters")

    def test_response_requires_jsonrpc_2(self):
        self.assert_failure(self.list_tools("bad_jsonrpc"), "jsonrpc")

    def test_response_result_must_be_object(self):
        self.assert_failure(self.list_tools("result_array"), "返回格式异常")

    def test_tools_call_is_error_returns_failure_content(self):
        content = [{"type": "text", "text": "read denied"}]
        result = self.call_tool("payload", {"content": content, "isError": True})
        self.assertIs(result["ok"], False)
        self.assertEqual(result["tool"], "listar_programas")
        self.assertEqual(result["error"], content)

    def test_call_content_must_be_list(self):
        self.assert_failure(self.call_tool("payload", {"content": {}}), "content 格式异常")

    def test_call_content_items_must_be_objects(self):
        self.assert_failure(self.call_tool("payload", {"content": ["bad"]}), "content 项格式异常")

    def test_call_text_must_be_string(self):
        result = self.call_tool("payload", {"content": [{"type": "text", "text": 7}]})
        self.assert_failure(result, "text 格式异常")

    def test_call_text_must_not_be_missing(self):
        result = self.call_tool("payload", {"content": [{"type": "text"}]})
        self.assert_failure(result, "text 格式异常")

    def test_tools_list_must_be_list(self):
        self.assert_failure(self.list_tools("payload", {"tools": {}}), "tools 格式异常")

    def test_tools_list_items_must_have_nonempty_string_names(self):
        for item in (None, "bad", {}, {"name": 7}, {"name": ""}):
            with self.subTest(item=item):
                self.assert_failure(self.list_tools("payload", {"tools": [item]}), "tools 格式异常")

    def test_pagination_merges_sorts_and_deduplicates_all_pages(self):
        result = self.list_tools("pagination")
        self.assertIs(result["ok"], True)
        self.assertEqual(result["tools"], ["alpha", "shared", "zeta"])
        self.assertEqual(result["tool_count"], 3)

    def test_repeated_cursor_is_failure(self):
        self.assert_failure(self.list_tools("duplicate_cursor"), "游标异常或重复")

    def test_cursor_must_be_nonempty_string(self):
        for cursor in ("", 3, []):
            with self.subTest(cursor=cursor):
                self.assert_failure(
                    self.list_tools("payload", {"tools": [], "nextCursor": cursor}),
                    "游标异常或重复",
                )

    def test_blocking_process_times_out(self):
        self.assert_failure(self.list_tools("timeout", timeout=0.3), "TimeoutError")

    def test_exchange_rejects_invalid_timeout_before_process_start(self):
        with patch.object(cli.subprocess, "Popen") as popen:
            for value in (0, -1, float("inf"), float("nan")):
                with self.subTest(timeout=value):
                    self.assert_failure(cli.mcp_list_tools("unused", [], timeout=value), "有限正数")
            popen.assert_not_called()


class RunJSONTests(unittest.TestCase):
    def run_json(self, stdout, returncode=0, stderr=""):
        completed = subprocess.CompletedProcess(["unused"], returncode, stdout, stderr)
        with patch.object(cli.subprocess, "run", return_value=completed) as run:
            result = cli._run_json("unused", ["--check"], timeout=0.5)
        self.assertEqual(run.call_args.kwargs["timeout"], 0.5)
        self.assertIs(run.call_args.kwargs["check"], False)
        return result

    def test_multiline_pretty_json(self):
        payload = {"ok": True, "details": {"syntax": "passed"}}
        self.assertEqual(self.run_json(json.dumps(payload, indent=2)), payload)

    def test_noise_followed_by_single_line_json(self):
        self.assertEqual(self.run_json('startup log\n{"ok": false, "error": "self-check"}\n'),
                         {"ok": False, "error": "self-check"})

    def test_non_object_json_is_rejected(self):
        for output in ('[]', 'null', 'true', '7', '"text"'):
            with self.subTest(output=output):
                result = self.run_json(output)
                self.assertIs(result["ok"], False)
                self.assertIn("含布尔 ok 字段的 JSON 对象", result["error"])

    def test_ok_must_be_boolean(self):
        for payload in ({}, {"ok": 1}, {"ok": 0}, {"ok": "true"}, {"ok": None}):
            with self.subTest(payload=payload):
                result = self.run_json(json.dumps(payload))
                self.assertIs(result["ok"], False)
                self.assertIn("含布尔 ok 字段的 JSON 对象", result["error"])

    def test_nonzero_exit_cannot_report_success(self):
        result = self.run_json('{"ok": true}', returncode=7)
        self.assertIs(result["ok"], False)
        self.assertIn("exit=7", result["error"])

    def test_nonzero_exit_uses_stderr_when_stdout_empty(self):
        result = self.run_json("", returncode=4, stderr="first line\nlast diagnostic\n")
        self.assertIs(result["ok"], False)
        self.assertEqual(result["error"], "exit=4 last diagnostic")

    def test_run_process_failure_is_returned(self):
        with patch.object(cli.subprocess, "run", side_effect=OSError("mock run failure")):
            result = cli._run_json("unused", [])
        self.assertIs(result["ok"], False)
        self.assertIn("OSError: mock run failure", result["error"])


class GX3ReadTests(unittest.TestCase):
    def setUp(self):
        self.args = argparse.Namespace(
            file="mock-project.gx3", tool="listar_programas", program=None,
            filter="", timeout=0.5,
        )
        self.project = Path("mock-project.gx3")
        self.before = {"sha256": "a" * 64, "size": 42, "mtime_ns": 10}
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.resolve = stack.enter_context(patch.object(cli.Path, "resolve", return_value=self.project))
        self.is_file = stack.enter_context(patch.object(cli.Path, "is_file", return_value=True))
        self.fingerprint = stack.enter_context(patch.object(
            cli, "_fingerprint", side_effect=[self.before.copy(), self.before.copy()],
        ))
        self.exists = stack.enter_context(patch.object(cli, "_exists_or_error", return_value=None))
        self.call = stack.enter_context(patch.object(
            cli, "mcp_call_tool", return_value={"ok": True, "tool": "listar_programas", "text": "MAIN"},
        ))

    def assert_preflight_failure(self, fragment):
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIn(fragment, result["error"])
        self.call.assert_not_called()
        return result

    def test_missing_file_argument_rejected_before_resolving(self):
        self.args.file = None
        self.assert_preflight_failure("需要 --file")
        self.resolve.assert_not_called()
        self.fingerprint.assert_not_called()

    def test_missing_program_rejected_before_resolving(self):
        for tool in ("leer_ld", "leer_st", "revisar_ld"):
            with self.subTest(tool=tool):
                self.args.tool = tool
                self.assert_preflight_failure("需要 --program")
        self.resolve.assert_not_called()
        self.fingerprint.assert_not_called()

    def test_missing_file_on_disk_rejected(self):
        self.resolve.side_effect = FileNotFoundError("mock missing project")
        self.assert_preflight_failure("FileNotFoundError")
        self.resolve.assert_called_once_with(strict=True)
        self.fingerprint.assert_not_called()

    def test_non_gx3_extension_rejected(self):
        self.resolve.return_value = Path("mock-project.gxw")
        self.assert_preflight_failure(".gx3 普通文件")
        self.fingerprint.assert_not_called()
        self.is_file.assert_not_called()

    def test_non_regular_file_rejected(self):
        self.is_file.return_value = False
        self.assert_preflight_failure(".gx3 普通文件")
        self.fingerprint.assert_not_called()

    def test_write_tool_rejected_before_resolving(self):
        self.args.tool = "escribir_ld"
        self.assert_preflight_failure("只读白名单")
        self.resolve.assert_not_called()

    def test_initial_fingerprint_failure_prevents_tool_call(self):
        self.fingerprint.side_effect = OSError("mock fingerprint denied")
        self.assert_preflight_failure("mock fingerprint denied")
        self.exists.assert_not_called()

    def test_missing_dependency_prevents_tool_call(self):
        self.exists.return_value = "缺件：mock python"
        self.assert_preflight_failure("缺件：mock python")
        self.assertEqual(self.fingerprint.call_count, 1)

    def test_equal_fingerprints_preserve_success_and_call_arguments(self):
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], True)
        self.assertIs(result["integrity"]["unchanged"], True)
        self.assertIs(result["integrity"]["content_equal"], True)
        self.assertIs(result["integrity"]["metadata_equal"], True)
        self.assertEqual(result["integrity"]["before"], result["integrity"]["after"])
        self.assertEqual(result["file"], str(self.project))
        self.resolve.assert_called_once_with(strict=True)
        self.assertEqual(self.fingerprint.call_count, 2)
        self.call.assert_called_once_with(
            cli.GX3_PY, [str(cli.GX3_ENTRY)], "listar_programas",
            {"ruta_gx3": str(self.project)}, timeout=0.5,
        )

    def test_program_is_forwarded_for_ladder_read(self):
        self.args.tool = "leer_ld"
        self.args.program = "MAIN"
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], True)
        self.assertEqual(self.call.call_args.args[3], {"ruta_gx3": str(self.project), "programa": "MAIN"})

    def test_cross_reference_filter_is_forwarded(self):
        self.args.tool = "referencia_cruzada"
        self.args.filter = "D100"
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], True)
        self.assertEqual(self.call.call_args.args[3], {"ruta_gx3": str(self.project), "filtro": "D100"})

    def test_hash_change_turns_tool_success_into_failure(self):
        after = dict(self.before, sha256="b" * 64)
        self.fingerprint.side_effect = [self.before, after]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIs(result["integrity"]["unchanged"], False)
        self.assertIs(result["integrity"]["content_equal"], False)
        self.assertIs(result["integrity"]["metadata_equal"], True)
        self.assertIn("停止后续操作", result["error"])

    def test_mtime_change_turns_tool_success_into_failure(self):
        self.fingerprint.side_effect = [self.before, dict(self.before, mtime_ns=11)]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIs(result["integrity"]["unchanged"], False)
        self.assertIs(result["integrity"]["content_equal"], True)
        self.assertIs(result["integrity"]["metadata_equal"], False)

    def test_size_change_turns_tool_success_into_failure(self):
        self.fingerprint.side_effect = [self.before, dict(self.before, size=43)]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIs(result["integrity"]["metadata_equal"], False)

    def test_after_fingerprint_failure_turns_tool_success_into_failure(self):
        self.fingerprint.side_effect = [self.before, OSError("mock after fingerprint failure")]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIs(result["integrity"]["unchanged"], False)
        self.assertIsNone(result["integrity"]["after"])
        self.assertIn("mock after fingerprint failure", result["integrity"]["error"])

    def test_tool_failure_and_hash_change_preserve_original_tool_error(self):
        self.call.return_value = {"ok": False, "error": "mock original tool failure"}
        self.fingerprint.side_effect = [self.before, dict(self.before, sha256="b" * 64)]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["tool_error"], "mock original tool failure")
        self.assertIn("完整性无法复核", result["error"])

    def test_tool_failure_and_after_fingerprint_failure_preserve_error_content(self):
        tool_error = [{"type": "text", "text": "mock read failed"}]
        self.call.return_value = {"ok": False, "error": tool_error}
        self.fingerprint.side_effect = [self.before, OSError("mock after failure")]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["tool_error"], tool_error)
        self.assertIn("mock after failure", result["integrity"]["error"])

    def test_tool_failure_with_unchanged_project_preserves_failure(self):
        self.call.return_value = {"ok": False, "error": "mock read failed"}
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertIs(result["integrity"]["unchanged"], True)
        self.assertEqual(result["error"], "mock read failed")
        self.assertNotIn("tool_error", result)

    def test_tool_exception_still_rechecks_integrity_and_preserves_error(self):
        self.call.side_effect = RuntimeError("mock tool exception")
        self.fingerprint.side_effect = [self.before, dict(self.before, mtime_ns=11)]
        result = cli.run_gx3_read(self.args)
        self.assertIs(result["ok"], False)
        self.assertEqual(self.fingerprint.call_count, 2)
        self.assertEqual(result["tool_error"], "RuntimeError: mock tool exception")


class PositiveTimeoutTests(unittest.TestCase):
    def test_finite_positive_timeout_is_accepted(self):
        self.assertEqual(cli._positive_timeout("0.5"), 0.5)

    def test_zero_negative_infinity_nan_and_invalid_values_are_rejected(self):
        for value in ("0", "-1", "inf", "-inf", "nan", "not-a-number"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    cli._positive_timeout(value)


class JsonModeParityTests(_ManualLibraryMixin, unittest.TestCase):
    """`--json` 只该改「怎么印」，不该改「查不查、退几」。

    七个命令里都写过 `if not args.json:` 包住整段逻辑，于是同一条命令在两种
    输出模式下行为不同：`--device NOSUCHTHING` 文本退 **1**（没查到）、
    `--json` 退 **0**（成功）；`--instr "+"` 文本给 209 行、`--json` 给
    `{"count": 0, "blocks": []}`。脚本用 `--json` 是为了解析，结果连「查没查到」
    都问不出来。
    """

    # ---- 静态守卫：这一类缺陷不该再靠逐个命令写用例去兜 ----

    def test_json_mode_does_not_change_control_flow(self):
        """`if not args.json:` 块里不许出现 `return`。

        直接读源码按缩进找作用域。**它防的是「又有人把逻辑写进格式判断里」**，
        比逐个命令写用例更能兜住以后新加的代码——新命令照抄这个坏模式时，
        这条会立刻红。

        **1.130.0 把范围从 `manual_index.py` 扩到全部 13 个带 `--json` 的脚本。**
        原来只读那一个文件：另外 12 个脚本照抄同一个坏模式，这条判据看不见。
        「判据只管一个文件」和「清单写死」是同一种毛病——**范围写死，范围外就
        永远绿**。扩之前先扫了一遍全库：13 个脚本、0 处命中，所以这不是「顺手
        放宽到能过」，是「本来就该全绿的范围一直没被检查」。
        """
        def indent(s):
            return len(s) - len(s.lstrip())

        scripts = sorted((Path(__file__).resolve().parents[1] / "scripts").glob("*.py"))
        found, checked = [], 0
        for path in scripts:
            src = path.read_text(encoding="utf-8")
            if "--json" not in src:
                continue
            checked += 1
            lines = src.splitlines()
            for i, line in enumerate(lines):
                if line.strip() != "if not args.json:":
                    continue
                base = indent(line)
                j = i + 1
                while j < len(lines):
                    cur = lines[j]
                    if cur.strip() and indent(cur) <= base:
                        break
                    if "return " in cur:
                        found.append("%s:%d %s" % (path.name, j + 1, cur.strip()))
                    j += 1
        self.assertGreaterEqual(checked, 10,
                                "只扫到 %d 个带 --json 的脚本——扫描退化了？" % checked)
        self.assertEqual(found, [],
                         "文本模式块里有 return，JSON 会走出不同结果：%r" % (found,))

    # ---- 退出码必须两种模式一致 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_exit_code_matches_between_text_and_json(self):
        """同一条「查不到」的命令，两种模式必须退同一个码。

        只挑三个形状不同的：`--device`（按编号/名称查表）、`--error`（分组表）、
        `--instr`（还有一览表回退）。`--device-list` / `--symbol` 是同一种
        「空结果 → 退 1」写法，静态守卫已经兜住；每条都要跑两次全库扫描，
        全列进来会让套件多花十几秒。
        """
        for argv in (["--device", "NOSUCHTHING"],
                     ["--error", "9999"],
                     ["--instr", "NOSUCH"]):
            codes = []
            for extra in ([], ["--json"]):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    codes.append(self.mi.main(argv + extra))
            self.assertEqual(codes[0], codes[1],
                             "%s 两种模式退出码不同：%r" % (argv, codes))
            self.assertEqual(codes[0], self.mi.EXIT_THRESHOLD,
                             "%s 查不到应当退 EXIT_THRESHOLD" % argv)

    # ---- 回退能力 JSON 也要有 ----

    @unittest.skipUnless(MANUAL_ROOT is not None, "本机没有 e-Manual 手册库")
    def test_instr_symbol_fallback_available_in_json(self):
        """`--instr "+"` 的一览表回退不能只在文本模式跑。

        同一条命令两种模式读同一份数据，所以两条路的总数必须一样——一次跑两遍
        比分开写两条用例省一次全库扫描。
        """
        text = io.StringIO()
        with redirect_stdout(text), redirect_stderr(io.StringIO()):
            self.assertEqual(self.mi.main(["--instr", "+"]), self.mi.EXIT_OK)
        text_total = int(re.search(r"一览表里有 (\d+) 行", text.getvalue()).group(1))

        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            rc = self.mi.main(["--instr", "+", "--json"])
        self.assertEqual(rc, self.mi.EXIT_OK)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["fallback"], "overview")
        self.assertTrue(payload["symbol_rows"], "symbol_rows 是空的")
        self.assertEqual(payload["blocks"], [])
        self.assertEqual(payload["shown"], len(payload["symbol_rows"]))
        self.assertGreater(payload["count"], 20)
        self.assertEqual(payload["count"], text_total,
                         "JSON 的总数与文本抬头不一致")


class VersionSourceTests(unittest.TestCase):
    """版本号只有一个副本，且每个脚本都能自报版本。

    以前五个脚本里只有 `mitsubishi_mcp_cli.py` 的 `VERSION` 被 C4 看着，另外
    三个（`review_program` / `diag_timeline` / `trace_signal`）各写一份、
    **没有检查也没有读取方**，分别停在 1.79.0 / 1.60.0 / 1.61.0。而全库
    **一个 `--version` 开关都没有**——用户问「装的是哪一版」只能去翻 SKILL.md。
    """

    #: **已删除（1.125.0）**：这里原来有个
    #: `SCRIPTS = ("review_program.py", "diag_timeline.py", "trace_signal.py",
    #: "manual_index.py", "mitsubishi_mcp_cli.py")` 五元组，被
    #: `test_every_cli_has_version_flag` 用。可 `scripts/` 下实际有 **17** 个 CLI
    #: ——名字写着「every」，查的是五分之一，另外 12 个从没验证过 `--version`。
    #: 现在由 `_cli_names()` 扫出来。留一个没人用的元组等于留一份「谁都可以改、
    #: 改了也没影响」的清单——那比没有清单更坏。

    def test_all_modules_share_one_version(self):
        """五个模块的 `VERSION` 必须都等于 `version_info.VERSION`。"""
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        if str(scripts) not in sys.path:
            sys.path.insert(0, str(scripts))
        import diag_timeline  # noqa: PLC0415
        import review_program  # noqa: PLC0415
        import trace_signal  # noqa: PLC0415
        import version_info  # noqa: PLC0415

        self.assertRegex(version_info.VERSION, r"^\d+\.\d+\.\d+$")
        for name, module in (
            ("review_program", review_program),
            ("diag_timeline", diag_timeline),
            ("trace_signal", trace_signal),
            ("manual_index", manual_index),
            ("mitsubishi_mcp_cli", cli),
        ):
            with self.subTest(module=name):
                self.assertEqual(module.VERSION, version_info.VERSION)

    def _cli_names(self):
        """扫出来的 CLI 清单：挂了 `add_version_argument(` 且有 `__main__` 的脚本。

        **不写死**。这个方法以前是 `SCRIPTS = (...)` 一个五元组，而 `scripts/` 下
        实际有 17 个 CLI——**12 个从没被 `--version` 验证过**。名字叫
        `test_every_cli_has_version_flag`，查的却是五分之一。
        同一个毛病在 `--json` 那批判据上也犯过一次，见
        `test_json_flag_errors_emit_structure_for_every_script`。
        """
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        names = []
        for path in sorted(scripts.glob("*.py")):
            if path.name == "version_info.py":
                continue  # 提供 `add_version_argument()` 的那个模块，不是 CLI
            text = path.read_text(encoding="utf-8", errors="replace")
            if "add_version_argument(" in text and 'if __name__ == "__main__":' in text:
                names.append(path.name)
        return names

    def test_every_cli_has_version_flag(self):
        """**每个** CLI 都要有 `--version`，输出 `<脚本名> <版本>`。"""
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        names = self._cli_names()
        self.assertGreaterEqual(len(names), 15, "扫到的 CLI 太少，扫描逻辑是不是坏了？")
        for name in names:
            with self.subTest(script=name):
                proc = subprocess.run(
                    [sys.executable, str(scripts / name), "--version"],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=120,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                out = (proc.stdout + proc.stderr).strip()
                self.assertIn(name, out)
                self.assertRegex(out, r"\d+\.\d+\.\d+")

    #: 文档里「N 个 CLI」「N 个命令行脚本」两种写法。1.152.26 之前判据只认
    #: `scripts/README.md` 里的「N 个 CLI」——`SKILL.md`「17 个 CLI 都挂」和
    #: `tools.md`「17 个命令行脚本全都挂」两处**一直是没人看的**。
    CLI_CLAIM_RE = re.compile(r"(\d+)\s*个\s*(?:CLI|命令行脚本)")

    #: 「N 个带 `--json` 的脚本」。**这个数以前一处判据都没有。**
    JSON_CLAIM_RE = re.compile(r"(\d+)\s*个带\s*`--json`\s*的脚本")

    #: 历史叙述的标记——带这些词的句子讲的是「当年有几个」，不是「现在有几个」。
    HISTORICAL = ("之前", "当时", "以前")

    #: 「现在时」还得是个**规范句**（说该怎样），否则它只是叙事。
    #: `pitfalls.md` 那句「13 个脚本各喂一个必然失败的输入」没有这几个词，会被跳过。
    NORMATIVE = ("都", "全", "必须")

    def _json_names(self):
        """带 `--json` 且有 `__main__` 的脚本。**与 `_cli_names()` 同一套判法**。"""
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        names = []
        for path in sorted(scripts.glob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            if '"--json"' in text and 'if __name__ == "__main__":' in text:
                names.append(path.name)
        return names

    def _scan(self, pattern):
        """`[(文档, 行号, 写的数)]`——只收**现在时的规范句**。

        判「现在时」看的是**匹配点前后 60 字**，不是整行：`tools.md` 那一行很长，
        句尾还有「（1.125.0 之前 13 个脚本全是这样）」——按整行判会把一句现在时的
        规范话当成历史叙述丢掉。**窗口要围着证据，不要围着排版。**
        """
        out = []
        for path in living_docs(Path(__file__).resolve().parents[1]):
            text = path.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                window = text[max(0, match.start() - 60):match.end() + 60]
                if any(word in window for word in self.HISTORICAL):
                    continue
                if not any(word in window for word in self.NORMATIVE):
                    continue
                line = text.count("\n", 0, match.start()) + 1
                out.append((path.name, line, int(match.group(1))))
        return out

    def test_docs_state_the_right_number_of_clis(self):
        """**每个**活文档写的「N 个 CLI / N 个命令行脚本」都必须等于实际。"""
        total = len(self._cli_names())
        sites = self._scan(self.CLI_CLAIM_RE)
        self.assertGreaterEqual(
            len(sites), 3,
            "只扫到 %d 处「N 个 CLI」声明（至少应 3 处）——写法变了，守卫失去目标"
            % len(sites))
        problems = ["%s:%d 写 %d 个，实际 %d 个" % (doc, line, claimed, total)
                    for doc, line, claimed in sites if claimed != total]
        self.assertEqual(problems, [],
                         "CLI 数量写错了：%r——**这个数不影响任何人跑命令，只影响人相信文档**"
                         % (problems,))

    def test_docs_state_the_right_number_of_json_scripts(self):
        """「N 个带 `--json` 的脚本」同理。历史叙述（「当时 13 个里 7 个空白」）不算。"""
        total = len(self._json_names())
        sites = self._scan(self.JSON_CLAIM_RE)
        self.assertGreaterEqual(
            len(sites), 2,
            "只扫到 %d 处「N 个带 `--json` 的脚本」声明（至少应 2 处）" % len(sites))
        problems = ["%s:%d 写 %d 个，实际 %d 个" % (doc, line, claimed, total)
                    for doc, line, claimed in sites if claimed != total]
        self.assertEqual(problems, [],
                         "带 `--json` 的脚本数写错了：%r" % (problems,))

    def test_version_flag_works_when_other_args_required(self):
        """`trace_signal.py` 的 `--project`/`--device` 是必填——`--version` 仍要赢。

        argparse 的 `action="version"` 在必填校验之前触发，这条钉住这个顺序：
        改了实现（比如把版本判断挪到 parse 之后）会立刻红。
        """
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        proc = subprocess.run(
            [sys.executable, str(scripts / "trace_signal.py"), "--version"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("required", (proc.stdout + proc.stderr).lower())


class ExitFourCoverageTests(unittest.TestCase):
    """退出码 `4` 那张表必须覆盖所有真会退 4 的脚本——两个方向都要。

    ## 为什么这条必须有

    `scripts/README.md` 的退出码总则里有一张「`4` 表示什么」的表。1.125.0 写它的
    时候标题是「`4` 的五个不同含义」，而源码里**九处能退 4**：
    `cross_validate_channels`、`gxw3_export_all32`、`read_project` 三个从头到尾
    没被写进去。

    那张表的用处恰恰是「写 CI 时按脚本解释 `4`」。漏一个脚本，读者就会以为它没有
    `4` 这个退出码，于是把 `4` 当成 0 放行——**而这正是最危险的一种 `4`**：
    「没失败，但结果不可信」。

    ## 为什么用 AST 而不是 grep

    `grep 'return 4'` 会命中三类假阳性，全都实测过：`gx3_container.py` 注释里那句
    「不要用 `finally: return 4`」、`review_program.py` docstring 里的
    「`return 3` / `return 4`」、`manual_index.py` 里 `match.group(4)` 这种无关算术。
    AST 只看真语句，一条都不误报。

    ## 为什么表标题里不许写「五个」

    数量会变。1.129.0 补表时本来想改「五个」→「七个」，但下一个人加脚本还得再改一次。
    **会漂的数字不如不写**——表本身就是清单，判据负责让它全。
    """

    ROOT = Path(__file__).resolve().parents[1]
    #: 只截这一块，避免把「写 CI 时的正确做法」里的举例也算成表项。
    SECTION_START = "`4` 的含义"
    SECTION_END = "写 CI 时的正确做法"

    @staticmethod
    def _returns_four(tree):
        """AST 里所有「返回 4 / emit(…, 4, …) / exit(4)」的行号。"""
        for node in ast.walk(tree):
            if isinstance(node, ast.Return) and node.value is not None:
                value = node.value
                if isinstance(value, ast.Constant) and value.value == 4:
                    yield node.lineno
                # `return 0 if ok else 4`
                if (isinstance(value, ast.IfExp)
                        and isinstance(value.orelse, ast.Constant)
                        and value.orelse.value == 4):
                    yield node.lineno
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
                if name in ("emit", "exit") and len(node.args) >= 2:
                    arg = node.args[1]
                    if isinstance(arg, ast.Constant) and arg.value == 4:
                        yield node.lineno

    def _exiting(self):
        """{脚本 stem: [行号]}——真会退 4 的文件。"""
        found = {}
        for path in sorted(list((self.ROOT / "scripts").glob("*.py"))
                           + list((self.ROOT / "tests").glob("*.py"))):
            hits = sorted(set(self._returns_four(ast.parse(path.read_text(encoding="utf-8")))))
            if hits:
                found[path.stem] = hits
        for path in sorted((self.ROOT / "scripts").glob("*.ps1")):
            text = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"^\s*exit\s+4\b", text, re.M):
                found[path.stem] = ["exit 4"]
        return found

    def _table_block(self):
        text = (self.ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        start = text.find(self.SECTION_START)
        self.assertGreaterEqual(start, 0, "README 里找不到「`4` 的含义」那张表——改写了吗？")
        end = text.find(self.SECTION_END, start)
        self.assertGreater(end, start, "找不到表的结束标记「写 CI 时的正确做法」")
        return text[start:end]

    @staticmethod
    def _names_in(block):
        """表里反引号包着的脚本名，统一成 stem（去掉路径与扩展名）。"""
        out = set()
        for span in re.findall(r"`([^`]+)`", block):
            token = span.strip().split()[0] if span.strip() else ""
            token = token.rsplit("/", 1)[-1]
            for ext in (".py", ".ps1"):
                if token.endswith(ext):
                    token = token[: -len(ext)]
            out.add(token)
        return out

    def test_scan_is_not_empty(self):
        """先证明扫描能看到东西——扫不到就「全绿」，那是最坏的一种绿。"""
        exiting = self._exiting()
        self.assertGreaterEqual(
            len(exiting), 5,
            "只扫到 %d 个会退 4 的脚本（%r）——AST 扫描退化了？"
            % (len(exiting), sorted(exiting)))

    def test_every_script_that_exits_four_is_in_the_table(self):
        names = self._names_in(self._table_block())
        missing = ["%s（第 %s 行）" % (stem, ", ".join(str(n) for n in lines))
                   for stem, lines in sorted(self._exiting().items()) if stem not in names]
        self.assertEqual(missing, [],
                         "这些脚本能退 4、但退出码总则的表里没有——读者会把它的 4 "
                         "当成 0 放行：%r" % (missing,))

    def test_table_does_not_name_scripts_that_cannot_exit_four(self):
        """反向：表里点名了某个脚本，它就得真能退 4。"""
        stems = {p.stem for p in (self.ROOT / "scripts").glob("*.py")}
        stems |= {p.stem for p in (self.ROOT / "scripts").glob("*.ps1")}
        stems |= {p.stem for p in (self.ROOT / "tests").glob("*.py")}
        exiting = set(self._exiting())
        bogus = sorted(n for n in self._names_in(self._table_block())
                       if n in stems and n not in exiting)
        self.assertEqual(bogus, [], "表里写了这些脚本，但源码里它们退不出 4：%r" % (bogus,))


class McpCommandCountTests(unittest.TestCase):
    """文档说 `mitsubishi_mcp_cli.py` 有几个命令，必须等于 `choices` 里真有的个数。

    ## 为什么这条必须有

    `scripts/README.md` 的目录表写着「`mitsubishi_mcp_cli.py` 七个命令」，
    而 `parser.add_argument("command", choices=(...))` 里是 **9 个**
    （`gx3-tools` 和 `all` 是后来加的，数字没跟着改）。这个数字不影响任何人
    跑命令，只影响人相信文档——**所以它最容易漂，而且漂了没人发现**。

    ## 为什么从 `choices` 数，不在这里列一份

    列一份就是又一份会漂的清单（这个包因写死清单栽过三次）。`choices` 是
    argparse 唯一的事实源：加一个命令必须加进 `choices`，否则命令行根本收不下。
    判据读它，等于读「真能跑的命令」。

    ## 为什么单写一条测试，而不是塞进 C4 的 `CLAIM_PATTERNS`

    C4 的模式是「N 项/N 个 + 某个词」，对它生效的文档范围是全库。而「N 个命令」
    这个写法只对**这一个脚本**成立——`manual_index.py` 的命令数按「查询动作」
    和「示例行」数出来是两个数（13 / 19），口径有歧义。塞进 C4 会把将来任何
    一句「某脚本有 N 个命令」都误判成漂移，**判红多了就没人看**。
    """

    ROOT = Path(__file__).resolve().parents[1]
    #: 历史记录不改写，里面的旧数字是当时的现场值。
    HISTORY = {
        "CHANGELOG.md", "references/evidence-ledger.md",
        "references/manual-index-notes.md",
        "references/evidence-2026-11-26.md", "references/evidence-2026-11-27.md",
        "references/evidence-2026-11-28.md", "references/evidence-undated.md",
    }

    def _choices(self):
        text = (self.ROOT / "scripts" / "mitsubishi_mcp_cli.py").read_text(encoding="utf-8")
        match = re.search(
            r'add_argument\(\s*"command"\s*,\s*choices\s*=\s*\((.*?)\)\s*\)',
            text, re.S)
        self.assertIsNotNone(
            match, '找不到 `add_argument("command", choices=(...))`——命令定义换写法了？')
        return re.findall(r'"([a-z0-9\-]+)"', match.group(1))

    def test_choices_are_scanned(self):
        """先证明扫描能看到命令——扫不到就「全绿」，那是最坏的一种绿。"""
        names = self._choices()
        self.assertGreaterEqual(len(names), 5,
                                "只扫到 %d 个命令（%r）——正则退化了？" % (len(names), names))

    def test_every_doc_claim_matches_choices(self):
        names = self._choices()
        claim = re.compile(r"`mitsubishi_mcp_cli\.py`\s*(\d+)\s*个命令")
        docs = [self.ROOT / "SKILL.md", self.ROOT / "scripts" / "README.md"]
        docs += sorted((self.ROOT / "references").glob("*.md"))
        bad, seen = [], 0
        for path in docs:
            rel = path.relative_to(self.ROOT).as_posix()
            if rel in self.HISTORY:
                continue
            text = path.read_text(encoding="utf-8")
            for match in claim.finditer(text):
                seen += 1
                if int(match.group(1)) != len(names):
                    line = text.count("\n", 0, match.start()) + 1
                    bad.append("%s:%d 写 %s 个，实际 %d 个"
                               % (rel, line, match.group(1), len(names)))
        self.assertGreaterEqual(seen, 1, "一处「N 个命令」声明都没扫到——这句被改写了吗？")
        self.assertEqual(bad, [], "命令个数与 `choices` 不符：%r" % (bad,))


class JsonFlagIsNotDeadTests(unittest.TestCase):
    """凡是收 `--json` 的脚本，都必须**真的读这个开关**、并且**真能吐出 JSON**。

    ## 这条防的是什么

    「`--json` 被静默忽略」有两种形态，一个功能用例都测不出来：

    1. **开关是死的**：`add_argument("--json")` 写了，但全文件没有一处读
       `args.json`。用户传了、程序收了、行为不变——退出码 0，人以为成功了。
    2. **只声明不输出**：读了 `args.json`，但全文件没有 `json.dumps`，
       于是「JSON 模式」输出的还是人话。

    两种都满足「不报错、不警告、退 0」，正是这个包反复踩的那类。
    `test_no_success_mode_silently_ignores_json` 只钉了 `model_matrix` 的三种模式和
    `scan_library --check`——**其余脚本靠这条静态判据兜住**。

    ## 为什么是静态判据而不是功能用例

    功能用例要真实输入（工程、手册库），13 个脚本 × 每个模式跑一遍，成本高且在
    没装的机器上只能跳过——**「没测」不能算「通过」**。静态判据证明的是必要条件：
    没有 `args.json` 或没有 `json.dumps` 的脚本，**不可能**兑现契约。
    """

    ROOT = Path(__file__).resolve().parents[1]

    def _json_scripts(self):
        out = {}
        for path in sorted((self.ROOT / "scripts").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if re.search(r'add_argument\(\s*["\']--json', text):
                out[path.name] = text
        return out

    def test_scan_finds_the_json_scripts(self):
        """先证明扫描能看到东西。"""
        self.assertGreaterEqual(len(self._json_scripts()), 10,
                                "只扫到 %d 个带 --json 的脚本——正则退化了？"
                                % len(self._json_scripts()))

    def test_every_json_flag_is_read(self):
        dead = [name for name, text in self._json_scripts().items()
                if not re.search(r"\bargs\.json\b", text)]
        self.assertEqual(dead, [],
                         "这些脚本收了 --json 却从不读它——开关是死的，用户传了没反应：%r"
                         % (dead,))

    def test_every_json_script_can_emit_json(self):
        dumb = [name for name, text in self._json_scripts().items()
                if "json.dumps" not in text]
        self.assertEqual(dumb, [],
                         "这些脚本收了 --json 却从不 json.dumps——「JSON 模式」吐的还是人话：%r"
                         % (dumb,))


class PrintHelpIsJsonAwareTests(unittest.TestCase):
    """每个 `parser.print_help()` 的出口，都必须先问一句 `args.json`。

    ## 这条防的是什么

    「没给必填参数 → 打 help → 退 2」是很自然的写法，但它在 `--json` 模式下
    **把 help 文本写进 stdout**。那是 JSON 通道：`json.loads(usage)` 抛的异常和
    「程序崩了」分不出来，调用方也就分不出「参数错」还是「环境缺东西」。

    这个包栽过三次，每次都是同一个形状：

    1. `manual_index.py`（1.125.0 修）——没给查询动作；
    2. `model_matrix.py`（1.127.0 修）——没给 `--model`/`--feature`/…；
    3. `diag_timeline.py`（1.131.0 修）——没给 `--events`。

    第三次能活这么久，是因为横向失败判据里 `diag_timeline` 用的是
    `--events <不存在的文件>`——那条走 `InputError` 分支，**那个分支给 JSON**。
    **同一个脚本的不同失败分支，测了一条不等于测了这个脚本。**

    ## 为什么用「向上 15 行内有没有 args.json」而不是精确 AST

    三个修好的样子都是「`if args.json: return emit(...)` 紧接着
    `parser.print_help()`」。精确到 AST 要判「这个 `print_help` 所在的 `If` 分支
    是否可能在有 `--json` 时到达」——那需要控制流分析，而这里要防的只是
    「写的时候忘了这一层」。15 行足够覆盖正常写法，误报时人能一眼看懂为什么红。
    """

    ROOT = Path(__file__).resolve().parents[1]
    WINDOW = 15

    def test_scan_finds_the_print_help_sites(self):
        sites = [(p.name, n) for p in sorted((self.ROOT / "scripts").glob("*.py"))
                 for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
                 if "print_help(" in line]
        self.assertGreaterEqual(len(sites), 2,
                                "只找到 %d 处 print_help——扫描退化了？" % len(sites))

    def test_every_print_help_is_guarded_by_json(self):
        unguarded = []
        for path in sorted((self.ROOT / "scripts").glob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for index, line in enumerate(lines):
                if "print_help(" not in line:
                    continue
                window = "\n".join(lines[max(0, index - self.WINDOW):index])
                if "args.json" not in window:
                    unguarded.append("%s:%d %s" % (path.name, index + 1, line.strip()))
        self.assertEqual(unguarded, [],
                         "这些 print_help 出口没问 `--json`——`--json` 模式下会把 "
                         "help 文本写进 stdout，`json.loads` 直接崩：%r" % (unguarded,))


class SuccessPathJsonTests(unittest.TestCase):
    """**成功路径**也必须给单个可解析对象——不是「失败时给」就够了。

    ## 为什么这条必须有

    `references/tools.md` 承诺「成功、失败、**每个模式**下 stdout 都必须是单个可
    `json.loads` 的对象」。失败路径有两条横向判据守着
    （`test_failure_paths_*`），而成功路径原来只有 `model_matrix` 三种模式 +
    `scan_library --check` 有功能用例——**13 个带 `--json` 的脚本里 11 个的成功
    路径没有任何功能级覆盖**。

    `JsonFlagIsNotDeadTests` 证明的是必要条件（有 `args.json`、有 `json.dumps`），
    不是「跑起来真给 JSON」。这一条补的就是那一步。

    ## 为什么用临时夹具而不是真工程

    依赖 `D:/PLC/GXwrok` 的用例换台机器就得 `skipUnless` 掉，而**「没测」不能算
    「通过」**。`_build_gx3()` 造一个只含 `LD X0 / OUT Y0` 的最小工程，`--root`
    指向空临时目录——两边都是确定的，在任何机器上都跑同一件事。

    ## 覆盖边界（说清楚，不假装全了）

    没进这张表的三个，各有各的去处（**不是「没覆盖」**）：

    * `package_check.py`：输出是**违规清单**（数组），单独一条用例钉形状更清楚；
    * `manual_index.py`：要真手册库，见 `test_manual_list_json` 的 `skipUnless`；
    * `read_project.py`：见 `ReadProjectSuccessPathTests`——打桩 MCP CLI + 合成 XML。

    **两次更正，都关于「夹具造不出」这句话**：

    1. 1.134.0：原来写着「`ld_to_instructions.py` 的 `--file` 要 ASCII 梯形图文本，
       夹具造不出」。**错的**——只要一个文本文件（`R0 |--[X0]--(Y0)--`）。
    2. 1.135.0：原来写着「`read_project.py` 要真 MCP 子进程 + GXW3Call 导出的 XML，
       两样都不是夹具能造的」。**也是错的**——`.gx3` 用 `_build_gx3()` 造，XML 是
       纯文本，MCP 那一侧换成桩就行。

    **「夹具造不出」这种判断要试过才能下；抄上一版的结论，代价是一条路径几版没人跑。**
    """

    def setUp(self):
        self.scripts = Path(__file__).resolve().parents[1] / "scripts"
        self.gx3 = _build_gx3(self, [("p1", ["LD X0", "OUT Y0"])])
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = holder.name
        # `diag_timeline` 要一份事件表。两行就够——它证明的是「成功路径给 JSON」，
        # 不是「时间线算得对」（算法另有 `test_review.py` 的用例）。
        self.events = os.path.join(self.tmp, "events.csv")
        with open(self.events, "w", encoding="utf-8", newline="") as handle:
            handle.write("12:00:00.000,100,start\n12:00:01.500,200,stop\n")
        # `ld_to_instructions --file` 要 ASCII 梯形图。**行内联**：`R<n>` 后面必须
        # 跟空白再接梯级（`RUNG_RE = ^R(\d+)\s`），把梯级画在下一行会被当成孤立行
        # 整段丢掉——退出码 0、梯级 0 条，看着像「跑通了」。这个格式是 1.134.0
        # 写夹具时试出来的，之前一直以为「夹具造不出」。
        self.ld = os.path.join(self.tmp, "ld.txt")
        with open(self.ld, "w", encoding="utf-8") as handle:
            handle.write("R0 |--[X0]--(Y0)--\n"
                         "R1 |--[X1]--[Y1]--(Y2)--\n"
                         "[END]\n")

    def _cases(self):
        return (
            ("check_mitsubishi_tools.py", ["--json"]),
            ("gx3_container.py", ["--json", "--project", str(self.gx3), "--list"]),
            ("scan_projects.py", ["--json", "--root", self.tmp]),
            ("scan_library.py", ["--json", "--root", self.tmp]),
            ("scan_instructions.py", ["--json", "--root", self.tmp]),
            ("review_program.py", ["--json", "--project", str(self.gx3)]),
            ("trace_signal.py", ["--json", "--project", str(self.gx3),
                                 "--device", "Y0"]),
            ("model_matrix.py", ["--json", "--list"]),
            # 1.131.0 补：它的**失败**分支上一轮刚修过 help 泄漏，成功分支却一直
            # 没人跑——「同一个脚本的不同分支」这个坑，修的时候容易只修被咬的那条。
            ("diag_timeline.py", ["--json", "--no-header", "--events", self.events]),
            # 1.134.0 补：`--file` 只要一个文本文件，夹具造得出来。之前两版都写着
            # 「要 ASCII 梯形图文本，夹具造不出」——**那句话是错的**，代价是它
            # 的成功路径一直没人跑。
            ("ld_to_instructions.py", ["--json", "--file", self.ld]),
        )

    def _run(self, name, argv):
        return subprocess.run(
            [sys.executable, "-B", str(self.scripts / name), *argv],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=180,
        )

    def test_scan_covers_most_json_scripts(self):
        """先证明覆盖面——只跑两三个就「全绿」是假象。"""
        self.assertGreaterEqual(len(self._cases()), 6,
                                "成功路径用例少于 6 个，覆盖退化了")

    def test_every_json_script_has_success_coverage(self):
        """13 个带 `--json` 的脚本，**每个都要有成功路径的实跑用例**。

        ## 为什么这条比「用例数 ≥ 6」有用

        「至少 6 个」这种门槛，删掉一条用例照样过——**覆盖面缩水不会响**。
        1.134.0 之前就是这样：`ld_to_instructions` 不在表里，而表里有 9 条，
        门槛早就满足了，谁也不会注意到少一个。

        这条把「覆盖清单」本身变成断言：**名字必须逐个对上**。少一个就红，想红
        就得在这里改名单——**改名单的时候，人才会问一句「为什么」**。

        `package_check` / `manual_index` 不在 `_cases()` 里，但有各自的专用用例
        （违规清单形状 / `skipUnless` 手册库）；`read_project` 在
        `ReadProjectSuccessPathTests` 里（打桩 MCP + 合成 XML）。三个都算覆盖。
        """
        json_scripts = set()
        for path in self.scripts.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            if '"--json"' in text and "add_version_argument(" in text \
                    and "__main__" in text:
                json_scripts.add(path.name)
        covered = {name for name, _ in self._cases()} \
            | {"package_check.py", "manual_index.py", "read_project.py"}
        missing = json_scripts - covered
        self.assertEqual(
            missing, set(),
            "这些脚本的成功路径没有任何实跑用例：%r。补用例，或者在这条判据里"
            "写明为什么它不可能被夹具覆盖（并配上替代判据）" % (sorted(missing),))

    def test_success_path_emits_one_json_document(self):
        broken = []
        for name, argv in self._cases():
            with self.subTest(script=name):
                proc = self._run(name, argv)
                if proc.returncode != 0:
                    broken.append((name, proc.returncode, "退出码不是 0",
                                   proc.stderr.strip().splitlines()[:1]))
                    continue
                out = proc.stdout.strip()
                if not out:
                    broken.append((name, 0, "stdout 空白", []))
                    continue
                try:
                    data = json.loads(out)
                except ValueError as error:
                    broken.append((name, 0, "不是单个 JSON：%s" % error,
                                   [out[:80]]))
                    continue
                if not isinstance(data, (dict, list)):
                    broken.append((name, 0, "顶层不是对象/数组：%r" % type(data), []))
        self.assertEqual(broken, [],
                         "成功路径没兑现「单个可 json.loads 的对象」：%r" % (broken,))

    def test_package_check_json_is_a_violation_list(self):
        """`package_check --json` 是文档里写明的例外：输出是**违规清单**（数组）。

        钉住这个形状，免得以后有人「统一一下」把它包成 `{"issues": [...]}`——
        那会让所有已经在解析数组的调用方静默拿到错误结构。
        """
        proc = self._run("package_check.py", ["--json"])
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIsInstance(data, list, "package_check --json 的顶层必须是数组")
        for item in data:
            self.assertIn("id", item, "违规清单里每项都要自带 id")

    @unittest.skipUnless(MANUAL_ROOT, "本机没装 GX Works3 手册库")
    def test_manual_list_json(self):
        proc = self._run("manual_index.py", ["--json", "--list"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data, "`--list --json` 返回空")


class ReadProjectSuccessPathTests(unittest.TestCase):
    """`read_project.py` 的**成功路径**：MCP 与 XML 两个通道都得通。

    ## 为什么必须打桩，而不是 `skipUnless`

    `read_project.main()` 里 `mcp_side()` 一失败就 `emit(4, "MCP 读取失败")` 直接
    返回——**MCP 不可用时根本没有「成功路径」可走**。用
    `skipUnless(本机有 MCP)` 的话，没装 MCP 的机器上这条永远跳过，而
    **「没测」不能算「通过」**（这个包在手册库那类用例上已经吃过一次）。

    所以：`copytree` 整包到临时目录，把 `scripts/mitsubishi_mcp_cli.py` 换成只回
    两份固定 JSON 的桩（`gx3-read --tool listar_programas` / `leer_ld`），XML 侧
    写一份合成的三菱方言（`<instruction content="LD X0" />`）。两边都是确定的，
    任何机器上跑同一件事。

    ## 桩只造「输入」，不造「结论」

    桩负责让 `call_tool()` 拿到它本来会从真 server 拿到的形状（`ok` + `text`），
    剩下的事——合并、标来源、算计数、输出 JSON——全是 `read_project` 自己的代码
    在跑。**所以这条测的是它，不是桩。**

    ## 为什么之前一直没做

    1.131.0/1.132.0 的 CHANGELOG 都写着「`read_project` 要真 `.gx3` + GXW3Call
    导出的 XML，夹具造不出」。**前半句对，后半句错**：`.gx3` 用 `_build_gx3()`
    造，XML 是纯文本（`plcopen_xml.py` 自己写着格式），MCP 那一侧打桩就行。
    和 `ld_to_instructions` 那次是同一个毛病——**「夹具造不出」要试过才能下**。
    """

    #: 只实现 `call_tool()` 真正用到的两个工具，其余一律报错（不静默返回空）。
    STUB = '''# -*- coding: utf-8 -*-
"""测试桩：替掉真 MCP CLI，只回 `call_tool()` 需要的两份固定 JSON。"""
import json
import sys

argv = sys.argv
tool = argv[argv.index("--tool") + 1] if "--tool" in argv else ""
if tool == "listar_programas":
    payload = {"ok": True, "text": "0001 MAIN",
               "integrity": {"unchanged": True}}
elif tool == "leer_ld":
    payload = {"ok": True, "text": "R0 |--[X0]--(Y0)--",
               "integrity": {"unchanged": True}}
else:
    payload = {"ok": False, "error": "桩不支持的工具：%s" % tool}
print(json.dumps(payload, ensure_ascii=False))
'''

    XML = ('<?xml version="1.0" encoding="utf-16"?>\n'
           '<project>\n'
           '  <pou name="MAIN" type="program">\n'
           '    <bodyMLD>\n'
           '      <instruction step="0" content="LD X0" />\n'
           '      <instruction step="2" content="OUT Y0" />\n'
           '      <instruction step="4" content="END" />\n'
           '    </bodyMLD>\n'
           '  </pou>\n'
           '</project>\n')

    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = holder.name
        self.copy = os.path.join(self.tmp, "pkg")
        shutil.copytree(self.root, self.copy,
                        ignore=shutil.ignore_patterns(
                            "__pycache__", "*.pyc", ".pytest_cache"))
        with open(os.path.join(self.copy, "scripts", "mitsubishi_mcp_cli.py"),
                  "w", encoding="utf-8", newline="") as handle:
            handle.write(self.STUB)
        self.gx3 = _build_gx3(self, [("p1", ["LD X0", "OUT Y0"])])
        self.xml = os.path.join(self.tmp, "MAIN.xml")
        with open(self.xml, "w", encoding="utf-16") as handle:
            handle.write(self.XML)

    def _run(self):
        return subprocess.run(
            [sys.executable, "-B",
             os.path.join(self.copy, "scripts", "read_project.py"),
             "--json", "--project", str(self.gx3), "--xml", self.xml,
             "--timeout", "30"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300,
        )

    def test_success_path_emits_one_json_document(self):
        proc = self._run()
        self.assertEqual(proc.returncode, 0,
                         "成功路径退出码不是 0：%s" % proc.stderr[-800:])
        data = json.loads(proc.stdout.strip())
        self.assertIsInstance(data, dict)
        self.assertIn("pous", data)
        self.assertTrue(data["pous"], "`pous` 是空的——两个通道都没进来？")
        sources = {pou.get("source") for pou in data["pous"]}
        self.assertTrue(sources, "每个 POU 都要标来源")
        for pou in data["pous"]:
            self.assertIn("instructions", pou)

    def test_stub_is_actually_used(self):
        """先证明桩生效——桩没生效时 `read_project` 会退 4（MCP 读取失败），
        上面那条就会变成「在测真 server」，换台机器就红。"""
        proc = self._run()
        self.assertNotIn("MCP 读取失败", proc.stderr,
                         "桩没生效：read_project 仍然走了真 MCP")


class JsonOnlyInvocationTests(unittest.TestCase):
    """**一个参数都不给**、只给 `--json`——这条路上的 stdout 必须是 JSON。

    ## 为什么这条是独立的一组

    失败路径已经有两层判据：`JsonFailureContractTests`（横向 CASES，给的是
    「**错的**参数」）和 `PrintHelpIsJsonAwareTests`（静态扫 `print_help`）。
    两层都绕开了同一个出口：**「必填参数一个都没给」**。

    它和「给了错参数」走的是不同的分支。`parse_args()` 之后、干活之前，每个
    脚本自己有一小段 `if not args.project:` / `if not args.events:`，那段代码
    是手写的，argparse 的 `JsonAwareParser` 管不到；而横向 CASES 为了让用例
    「走到业务逻辑」，总是把必填参数填上——**填上了就永远不经过这段**。

    ## 1.132.0 实测抓到的

    `review_program.py --json`（不给 `--project`）：退出码 2、**stdout 0 字节**、
    提示只打在 stderr 上。调用方 `json.loads("")` 抛 `Expecting value: line 1
    column 1`，和「程序崩了」分不出来。

    更值得记的是它为什么能活到现在：`_emit_failure()` 的 docstring 里**写着
    这个 bug**——「单工程路径却在 `return 3` / `return 4` 之前就退出了，`--json`
    时 stdout 一片空白」，1.103.1 为此把所有 `return 3` / `return 4` 都改成走
    `_emit_failure`。而 `if not args.project:` 那一支**就在被修的两行上面**，
    它不是 `return 3` 也不是 `return 4`，是 `return 2`——**修的是被报出来的
    那条路，不是这一类路**。

    ## 为什么排除两个扫描器

    `scan_instructions.py` / `scan_library.py` 没有必填参数，只给 `--json` 会去
    扫默认根目录（本机实测 52.8s / 22.5s）。它们的**成功**路径已由
    `SuccessPathJsonTests` 用 `--root <空临时目录>` 覆盖，这里再加一遍只是把
    回归时间翻倍。排除是记账，不是漏掉。
    """

    #: 只给 `--json` 就会真去扫默认根目录的两个，成功路径另有用例（见 docstring）。
    SLOW_SCANNERS = {"scan_instructions.py", "scan_library.py"}

    def setUp(self):
        self.scripts = Path(__file__).resolve().parents[1] / "scripts"

    def _json_scripts(self):
        names = []
        for path in sorted(self.scripts.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if '"--json"' in text and "add_version_argument(" in text \
                    and "__main__" in text:
                names.append(path.name)
        return names

    def test_scope_covers_the_whole_package(self):
        """先证明扫的是全包——写死三五个脚本就「全绿」是假象。"""
        names = [n for n in self._json_scripts() if n not in self.SLOW_SCANNERS]
        self.assertGreaterEqual(len(names), 10,
                                "只扫到 %d 个脚本：%r" % (len(names), names))

    def test_json_alone_emits_a_parseable_document(self):
        broken = []
        for name in self._json_scripts():
            if name in self.SLOW_SCANNERS:
                continue
            with self.subTest(script=name):
                proc = subprocess.run(
                    [sys.executable, "-B", str(self.scripts / name), "--json"],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=300,
                )
                out = proc.stdout.strip()
                if not out:
                    broken.append((name, proc.returncode,
                                   "stdout 0 字节", proc.stderr.strip()[:60]))
                    continue
                try:
                    data = json.loads(out)
                except ValueError as error:
                    broken.append((name, proc.returncode, "不是单个 JSON：%s" % error,
                                   out[:60]))
                    continue
                if not isinstance(data, (dict, list)):
                    broken.append((name, proc.returncode,
                                   "顶层不是对象/数组：%r" % type(data), out[:60]))
        self.assertEqual(broken, [],
                         "只给 `--json` 时 stdout 不是单个可解析文档——这条路上"
                         "调用方 `json.loads` 会崩，且分不出「参数错」还是「崩了」："
                         "%r" % (broken,))


def _int_consts(tree):
    """模块级整数常量（含 `a, b, c = 0, 1, 2` 这种元组赋值）。

    退出码在源码里几乎从不写字面量，写的是 `EXIT_USAGE` / `EXIT_THRESHOLD`。
    解析不出来就等于「所有出口都是 `return None`」，扫描器静默全绿——**这正是
    1.132.0 第一次扫 `manual_index.py` 报 0 处的原因**（当时只认单个赋值的
    `ast.Constant`，漏了元组赋值那一行）。
    """
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = []
        for target in node.targets:
            if isinstance(target, ast.Name):
                names.append(target.id)
            elif isinstance(target, ast.Tuple):
                names.extend(e.id for e in target.elts if isinstance(e, ast.Name))
        value = node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, int) \
                and len(names) == 1:
            out[names[0]] = value.value
        elif isinstance(value, ast.Tuple):
            numbers = [e.value for e in value.elts
                       if isinstance(e, ast.Constant) and isinstance(e.value, int)]
            if len(numbers) == len(names):
                out.update(dict(zip(names, numbers)))
    return out


def _bare_stderr_exits(source):
    """找「`print(…, file=sys.stderr)` 紧接 `return <非零>`」的出口。

    返回 `[(函数名, 行号, 退出码)]`。这是**形状**判据，不判可达性：1.132.0 的
    15 处里有一处（`_latch_whole` 的 `nothing`）在 `--json` 下确实走不到，但它
    和另外 14 处长得一模一样——**要人逐处读控制流才能区分，那就等于没有判据**。
    统一改成 `_fail()` / `_emit_failure()` 之后，形状本身就消失了。
    """
    tree = ast.parse(source)
    consts = _int_consts(tree)
    owners = {}
    for func in ast.walk(tree):
        if isinstance(func, ast.FunctionDef):
            for node in ast.walk(func):
                if isinstance(node, ast.Return):
                    owners.setdefault(node.lineno, func.name)

    def blocks(node):
        for _, value in ast.iter_fields(node):
            if isinstance(value, list) and value \
                    and all(isinstance(item, ast.stmt) for item in value):
                yield value
            for item in (value if isinstance(value, list) else [value]):
                if isinstance(item, ast.AST):
                    yield from blocks(item)

    hits = []
    for block in blocks(tree):
        for index, node in enumerate(block[:-1]):
            nxt = block[index + 1]
            if not isinstance(nxt, ast.Return) or nxt.value is None:
                continue
            value = nxt.value
            code = value.value if isinstance(value, ast.Constant) \
                else consts.get(getattr(value, "id", None))
            if code in (None, 0):
                continue
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                    and getattr(node.value.func, "id", "") == "print"
                    and any(k.arg == "file" for k in node.value.keywords)):
                hits.append((owners.get(nxt.lineno, "?"), node.lineno, code))
    return hits


class NoBareStderrExitTests(unittest.TestCase):
    """带 `--json` 的脚本里，**不许有「只写 stderr 就退非零」的出口**。

    ## 这条防的是什么

    `cli_fail.emit()` / `manual_index._fail()` / `review_program._emit_failure()`
    都是「stdout 给结构 + stderr 给人话 + 返回退出码」三件事一起做。绕过它们
    直接 `print(..., file=sys.stderr); return 2`，在 `--json` 下就是**退出码对、
    stdout 空**——调用方 `json.loads("")` 崩掉，和「程序崩了」分不出来。

    ## 1.132.0 实测：15 处

    | 文件 | 处数 | 形状 |
    |---|---|---|
    | `review_program.py` | 5 | `--all` 目录不存在 / 空目录 / `--report`·`--csv` 目录解析错 ×3 / 无 `--project` |
    | `manual_index.py` | 10 | 七种查询的入参校验（`--latch` / `--page` / `--error` / `--range` / `--interrupt` / `--device-list`）+ 两种「没答案」 |

    **两个文件都有现成的正确出口，只是没全走。** `review_program._emit_failure`
    的 docstring 就写着这个 bug（「`--json` 时 stdout 一片空白」），1.103.1 把
    `return 3` / `return 4` 全改了，**隔两行的 `return 2` 没改**；
    `manual_index._fail` 同样，1.125.0 改了四处，七种查询里的入参校验没改。

    **「有个正确的函数」不等于「所有出口都走它」**——这条判据守的是后半句。
    """

    ROOT = Path(__file__).resolve().parents[1]
    #: `cli_fail.py` 就是这个形状的**实现**，它自己没有 `--json` 开关，扫不到。
    EXCLUDE = {"cli_fail.py"}

    def _scripts(self):
        found = []
        for path in sorted((self.ROOT / "scripts").glob("*.py")):
            if path.name in self.EXCLUDE:
                continue
            text = path.read_text(encoding="utf-8")
            if '"--json"' in text:
                found.append((path, text))
        return found

    def test_scanner_detects_the_shape(self):
        """扫描器自己先得有牙——否则「0 处」只说明它没在扫。"""
        sample = (
            "import sys\n"
            "EXIT_USAGE = 2\n"
            "def main():\n"
            "    print('坏了', file=sys.stderr)\n"
            "    return EXIT_USAGE\n"
        )
        self.assertEqual(_bare_stderr_exits(sample), [("main", 4, 2)])

    def test_no_bare_stderr_exit_in_json_scripts(self):
        offenders = []
        for path, text in self._scripts():
            for func, line, code in _bare_stderr_exits(text):
                offenders.append("%s:%d %s() 退 %s" % (path.name, line, func, code))
        self.assertEqual(offenders, [],
                         "这些出口只往 stderr 写、stdout 空——`--json` 下调用方 "
                         "`json.loads('')` 直接崩。改用 `cli_fail.emit()` 或本文件"
                         "已有的失败助手：%r" % (offenders,))


class JsonUsageErrorTests(unittest.TestCase):
    """**参数校验**这一层的失败出口，`--json` 下也必须给结构。

    和 `JsonOnlyInvocationTests` 的分工：那一组问「一个参数都不给」，这一组问
    「参数给了但不合法」。两者都是 `parse_args()` 之后、干活之前手写的那段
    `if`，argparse 的 `JsonAwareParser` 管不到——**而横向 CASES 为了让用例走到
    业务逻辑，永远把参数填对，所以这一层从来没人测**。

    1.132.0 实测 15 处（`review_program` 5、`manual_index` 10），全部「退出码对、
    stdout 0 字节」。下面这张表挑其中 11 条：`review_program` 的「无 `--project`」
    由 `JsonOnlyInvocationTests` 覆盖，`manual_index` 的两种「没答案」只测一种
    （另一处同一个 `_fail` 出口，测两遍不加信息）。
    """

    def setUp(self):
        self.scripts = Path(__file__).resolve().parents[1] / "scripts"
        self.gx3 = _build_gx3(self, [("p1", ["LD X0", "OUT Y0"])])
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = holder.name
        self.empty = os.path.join(self.tmp, "empty")
        os.makedirs(self.empty)
        self.not_dir = os.path.join(self.tmp, "a_file.txt")
        with open(self.not_dir, "w", encoding="utf-8") as handle:
            handle.write("x")

    def _cases(self):
        missing = os.path.join(self.tmp, "nope")
        return (
            # --- review_program：`--all` 与输出路径解析 ---
            ("review_program.py", ["--json", "--all", "--root", missing]),
            ("review_program.py", ["--json", "--all", "--root", self.empty]),
            ("review_program.py", ["--json", "--project", str(self.gx3),
                                   "--report", self.empty]),
            ("review_program.py", ["--json", "--project", str(self.gx3),
                                   "--csv", self.not_dir]),
            # --- manual_index：七种查询的入参校验（要手册库） ---
            ("manual_index.py", ["--json", "--latch", "乱写"]),
            ("manual_index.py", ["--json", "--page", "999999"]),
            ("manual_index.py", ["--json", "--error", "zzz"]),
            ("manual_index.py", ["--json", "--range", "乱写"]),
            ("manual_index.py", ["--json", "--interrupt", "乱写"]),
            ("manual_index.py", ["--json", "--device-list", "1"]),
            ("manual_index.py", ["--json", "--latch", "ZZ"]),
        )

    def test_covers_both_scripts(self):
        names = {name for name, _ in self._cases()}
        self.assertEqual(names, {"review_program.py", "manual_index.py"},
                         "覆盖面退化了：%r" % (sorted(names),))

    def test_usage_errors_emit_parseable_json(self):
        needs_manual = {"manual_index.py"}
        broken = []
        for name, argv in self._cases():
            if name in needs_manual and not MANUAL_ROOT:
                continue
            with self.subTest(script=name, argv=argv):
                proc = subprocess.run(
                    [sys.executable, "-B", str(self.scripts / name), *argv],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=300,
                )
                out = proc.stdout.strip()
                if not out:
                    broken.append((name, argv[-2:], proc.returncode, "stdout 0 字节"))
                    continue
                try:
                    data = json.loads(out)
                except ValueError as error:
                    broken.append((name, argv[-2:], proc.returncode,
                                   "不是单个 JSON：%s" % error))
                    continue
                if not isinstance(data, dict) or "error" not in data:
                    broken.append((name, argv[-2:], proc.returncode,
                                   "缺 error 字段：%r" % (list(data)[:5],)))
                    continue
                if data.get("exit_code") != proc.returncode:
                    broken.append((name, argv[-2:], proc.returncode,
                                   "exit_code 对不上：%r" % (data.get("exit_code"),)))
        self.assertEqual(broken, [],
                         "参数校验的失败出口没给结构（`error` + `exit_code`）：%r"
                         % (broken,))


class JsonWithSideEffectsTests(unittest.TestCase):
    """`--json` 叠**写文件**时，stdout 仍然只许有 JSON。

    ## 这条防的是什么

    「结果打终端 + 顺手写份文件」是最常见的 CI 用法。写文件那段代码里通常跟着
    一句进度提示——`已写出报告 xxx.md（2136 字符）`。那句提示如果走 stdout，
    `--json` 下 stdout 就是「一行中文 + 一整份 JSON」，`json.loads` 报
    `Extra data: line 2 column 1`。

    **比「stdout 空」更难发现**：退出码 0，文件也真写出来了，`| tee out.json`
    看着还挺成功。1.132.0 实测 `review_program` 三处：`--report` 单工程、
    `--csv` 单工程（每份 csv 一行）、`--all --report` 的批量收尾。

    `scan_library` / `scan_instructions` 的同类提示早就写的 `file=sys.stderr`，
    所以这不是「新规矩」，是 `review_program` 三处没跟上。
    """

    def setUp(self):
        self.scripts = Path(__file__).resolve().parents[1] / "scripts"
        self.gx3 = _build_gx3(self, [("p1", ["LD X0", "OUT Y0"])])
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = holder.name

    def _cases(self):
        return (
            ("review_program.py",
             ["--json", "--project", str(self.gx3),
              "--report", os.path.join(self.tmp, "r.md")]),
            ("review_program.py",
             ["--json", "--project", str(self.gx3),
              "--csv", os.path.join(self.tmp, "csv")]),
            ("review_program.py",
             ["--json", "--all", "--root", os.path.dirname(str(self.gx3)),
              "--report", os.path.join(self.tmp, "batch")]),
        )

    def test_covers_report_and_csv(self):
        joined = " ".join(" ".join(argv) for _, argv in self._cases())
        for flag in ("--report", "--csv", "--all"):
            self.assertIn(flag, joined, "覆盖面退化了，少了 %s" % flag)

    def test_side_effects_do_not_pollute_stdout(self):
        broken = []
        for name, argv in self._cases():
            with self.subTest(argv=argv):
                proc = subprocess.run(
                    [sys.executable, "-B", str(self.scripts / name), *argv],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=300,
                )
                out = proc.stdout.strip()
                try:
                    json.loads(out)
                except ValueError as error:
                    broken.append((argv[-2], proc.returncode,
                                   "不是单个 JSON：%s" % error, out[:70]))
        self.assertEqual(broken, [],
                         "`--json` 叠加写文件时 stdout 被进度提示污染了：%r"
                         % (broken,))


class JsonFailureContractTests(unittest.TestCase):
    """`--json` 是机器契约：**失败路径也得给结构**，stdout 不许混人话（1.102.8）。

    这一组守「`--json` 只在成功路径成立」这一类毛病。三处实测缺陷：

    1. `review_program.py` 单工程：读不到 / 审查期间被改时直接 `return 3` / `4`，
       stdout 一片空白；而**批量路径**的 JSON 里 `failures` / `changed` 都写着。
       同一件事两条路径不一致，正是 1.102.4 修过的那个毛病换了个出口。
    2. `ld_to_instructions.py`：多程序工程逐个 `print` 一份独立 JSON，几段首尾
       相接，`json.loads` 报 `Extra data`——而退出码是 0。本机 23 个工程里 5 个
       含 2–3 个程序，全部中招，且「解析失败」这件事没人报。
    3. `scan_projects.py`：`资料库不存在` 打在 **stdout** 上，`--json` 下就是一句
       中文，`json.loads` 抛 `JSONDecodeError`。

    顺带钉住两个同源缺陷：`all()` 短路吞掉后续程序（只印第一个）、
    `package_check --zip <不存在>` 抛 `FileNotFoundError` 栈退 1（1 = 有违规）。
    """

    BAD = "C:/__no_such_path__"

    #: 每个脚本一条「必然失败」的调用。这里只要求 stdout **不是人话**——参数错
    #: （退出码 2）时留空是可以的，argparse 自己也这样；但不能是一句中文。
    CASES = (
        ("scan_projects.py", ["--root", BAD]),
        ("read_project.py", ["--project", BAD + ".gx3"]),
        ("trace_signal.py", ["--project", BAD + ".gx3", "--device", "Y0"]),
        ("diag_timeline.py", ["--events", BAD + ".csv"]),
        ("scan_instructions.py", ["--root", BAD]),
        ("scan_library.py", ["--root", BAD]),
        ("ld_to_instructions.py", ["--file", BAD + ".txt"]),
        ("gx3_container.py", ["--project", BAD + ".gx3"]),
        ("review_program.py", ["--project", BAD + ".gx3"]),
        ("package_check.py", ["--zip", BAD + ".zip"]),
        # 1.125.0 补：`manual_index.py` 一直不在这个清单里，所以它的失败路径坏了
        # 很久没人发现——`--json` 但没给查询动作时，**usage 被打印到 stdout**，
        # `json.loads` 直接崩。这一条不依赖手册库：argparse 层就退出了。
        ("manual_index.py", []),
        # 1.131.0 补：同一类毛病的第三个受害者。`diag_timeline.py` 缺 `--events`
        # 时走 `parser.print_help(); return 2`——**help 打到 stdout、退出码 2、
        # 一个 JSON 都没有**。它一直没被抓到，是因为上面那条 `diag_timeline` 用的
        # 是 `--events <不存在>`（走 InputError 分支，那个分支给 JSON）。
        # **同一个脚本的不同失败分支，测了一条不等于测了这个脚本。**
        ("diag_timeline.py", []),
    )

    @classmethod
    def setUpClass(cls):
        cls.scripts = Path(__file__).resolve().parents[1] / "scripts"
        if str(cls.scripts) not in sys.path:
            sys.path.insert(0, str(cls.scripts))
        spec = importlib.util.spec_from_file_location(
            "ld2ins_contract", cls.scripts / "ld_to_instructions.py")
        cls.ld = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.ld)

    def _run(self, name, argv):
        return subprocess.run(
            [sys.executable, "-B", str(self.scripts / name), *argv],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )

    # ---- 横向：任何脚本的失败路径都不许往 stdout 写人话 ----

    def test_failure_paths_never_put_prose_on_stdout(self):
        broken = []
        for name, argv in self.CASES:
            with self.subTest(script=name):
                proc = self._run(name, argv + ["--json"])
                out = proc.stdout.strip()
                if not out:
                    continue
                try:
                    json.loads(out)
                except ValueError as error:
                    broken.append((name, proc.returncode, out[:80], str(error)[:40]))
        self.assertEqual(broken, [], "这些脚本在 --json 下把非 JSON 写进了 stdout：%r"
                                    % (broken,))

    def test_failure_paths_actually_emit_structure(self):
        """1.103.1：上面那条只要求「不是人话」，于是**空白也算过**。

        实测 13 个带 `--json` 的脚本里 7 个失败时 stdout 一片空白
        （`gx3_container` / `read_project` / `trace_signal` / `scan_library` /
        `scan_instructions` / `model_matrix` / `diag_timeline`）。空白对
        `json.loads` 来说和中文一样是 `JSONDecodeError`，但退出码 2/3 分不出来
        「参数错」还是「读不到」——契约等于没写。

        判据按形状分两支，因为 `package_check` 的输出本来就是**违规清单**：
        清单里每项自带 `id`（`C0` = 没查成），挂不住顶层 `error`。
        """
        broken = []
        for name, argv in self.CASES:
            with self.subTest(script=name):
                proc = self._run(name, argv + ["--json"])
                out = proc.stdout.strip()
                if not out:
                    broken.append((name, proc.returncode, "stdout 空白"))
                    continue
                try:
                    data = json.loads(out)
                except ValueError as error:
                    broken.append((name, proc.returncode, str(error)[:60]))
                    continue
                if isinstance(data, list):
                    if not data or any("id" not in item for item in data):
                        broken.append((name, proc.returncode, "清单项缺 id"))
                    continue
                if not isinstance(data, dict):
                    broken.append((name, proc.returncode, "顶层不是对象"))
                elif not data.get("error"):
                    broken.append((name, proc.returncode, "缺 error"))
                elif data.get("exit_code") != proc.returncode:
                    broken.append((name, proc.returncode,
                                   "exit_code=%r" % (data.get("exit_code"),)))
        self.assertEqual(broken, [], "这些脚本的 --json 失败路径给不出结构：%r" % (broken,))

    def test_json_flag_errors_emit_structure_for_every_script(self):
        """**每个**带 `--json` 的脚本，参数错误都要给结构。

        ## 为什么清单是**扫出来的**，不是写死的

        上一条（`test_failure_paths_actually_emit_structure`）用的是写死的 `CASES`，
        于是 `manual_index.py` 漏在清单外好几年，它的失败路径坏了没人发现。
        **写死的清单会漏，漏了就永远漏。**

        这条改成扫 `scripts/*.py`：凡是源码里出现 `"--json"` 的脚本，自动纳入。
        新加一个带 `--json` 的脚本却忘了用 `cli_fail.JsonAwareParser`，这条立刻红。

        ## 判据

        `--json --bogus-flag-xyz` → 退出码 2、stdout 是**单个对象**、有 `error`、
        `exit_code` 等于退出码。1.125.0 之前 12 个脚本的 stdout 全是空白。
        """
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        # 条件是「有 `--json` **且**真的在注册参数」：`cli_fail.py` 里也出现
        # `"--json"` 和 `parse_args(`（那是 `JsonAwareParser.parse_args` 的**定义**），
        # 但它不是 CLI，跑起来什么都不做、退 0——前两版就是这么误报的。
        # **判据的条件要照着「它是不是一个 CLI」写，不是照着字符串写。**
        targets = sorted(
            p.name for p in scripts.glob("*.py")
            if '"--json"' in (text := p.read_text(encoding="utf-8", errors="replace"))
            and "add_argument(" in text
        )
        self.assertGreaterEqual(len(targets), 10, "扫到的脚本太少，扫描逻辑是不是坏了？")
        broken = []
        for name in targets:
            proc = self._run(name, ["--json", "--bogus-flag-xyz"])
            if proc.returncode != 2:
                broken.append((name, "退出码 %d" % proc.returncode))
                continue
            out = proc.stdout.strip()
            if not out:
                broken.append((name, "stdout 空白"))
                continue
            try:
                data = json.loads(out)
            except ValueError as error:
                broken.append((name, "不是 JSON：%s" % str(error)[:40]))
                continue
            if not isinstance(data, dict) or not data.get("error"):
                broken.append((name, "顶层不是带 error 的对象"))
            elif data.get("exit_code") != proc.returncode:
                broken.append((name, "exit_code=%r" % (data.get("exit_code"),)))
        self.assertEqual(broken, [],
                         "这些脚本的 `--json` 参数错误给不出结构：%r" % (broken,))

    def test_no_success_mode_silently_ignores_json(self):
        """`--json` 在**成功路径**被忽略比失败路径空白更坏：退出码说「没事」。

        `model_matrix --list --json` / `--feature X --json` 原来直接打人话、
        退 0；`scan_library --check --json` 更彻底，连 `--json` 分支都没有，
        stdout 空白、退 0。调用方 `json.loads` 崩在「一切正常」的那次调用上。
        """
        cases = (
            ("model_matrix.py", ["--list"], ("families", "models")),
            ("model_matrix.py", ["--feature", "sd_slot"], ("feature", "rows")),
            ("model_matrix.py", ["--check"], ("models", "problems")),
        )
        for name, argv, keys in cases:
            with self.subTest(script=name, argv=argv):
                proc = self._run(name, argv + ["--json"])
                self.assertEqual(proc.returncode, 0, proc.stderr)
                data = json.loads(proc.stdout)
                for key in keys:
                    self.assertIn(key, data)

    def test_scan_library_check_json_on_consistent_index(self):
        """`--check` 原来**没有 `--json` 分支**：成功也空白，退 0。

        夹具自己造一个 1 工程的资料库 + 一份 SHA 对得上的索引，不依赖本机
        `D:/PLC/GXwrok`——门禁要在解包出来的包上也能跑。
        """
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "lib"
            root.mkdir()
            payload = b"x" * 10
            (root / "a.gx3").write_bytes(payload)
            sha = hashlib.sha256(payload).hexdigest()[:12]
            index = Path(td) / "idx.md"
            index.write_text(f"| a | `.` | 1 | 1 KB | `{sha}` |\n", encoding="utf-8")
            proc = self._run("scan_library.py", ["--check", "--root", str(root),
                                                 "--index", str(index), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["consistent"])
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["problems"], [])

    def test_scan_library_check_stale_index_gives_json(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "lib"
            root.mkdir()
            (root / "a.gx3").write_bytes(b"x" * 10)
            index = Path(td) / "idx.md"
            index.write_text("| a | `.` | 1 | 1 KB | `000000000000` |\n", encoding="utf-8")
            proc = self._run("scan_library.py", ["--check", "--root", str(root),
                                                 "--index", str(index), "--json"])
        self.assertEqual(proc.returncode, 4, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse(data["consistent"])
        self.assertEqual(len(data["problems"]), 1)
        self.assertEqual(data["exit_code"], 4)

    # ---- gx3_container ----

    def test_gx3_container_missing_program_is_param_error(self):
        """程序名给错 = 参数错（2）。原来退 3，调用方会去查文件损坏。

        夹具自己捏一个「能打开、但没有程序」的最小 `.gx3`（一个 `Config.xml`
        条目就够，容器认它），不依赖本机资料库。
        """
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "a.gx3"
            with zipfile.ZipFile(project, "w") as zf:
                zf.writestr("Config.xml", "<?xml version='1.0'?><Config/>")
            proc = self._run("gx3_container.py",
                             ["--project", str(project), "--program", "NOPE", "--json"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("没有该程序", data["error"])
        self.assertEqual(data["exit_code"], 2)

    def test_gx3_container_all_json_is_an_object(self):
        """`--all --json` 原来是裸数组——数组挂不住 `error`，失败只能改形状。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "x.gx3").write_text("not a zip", encoding="utf-8")
            proc = self._run("gx3_container.py", ["--all", "--root", str(root), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["root"], str(root))
        self.assertEqual(data["count"], 1)
        self.assertIsInstance(data["projects"], list)

    def test_gx3_container_does_not_mask_exception_as_changed_file(self):
        """`finally: return 4` 会**丢掉正在传播的异常**，换成「文件变了」。

        `finally` 里的 `return` 不是「再补一个返回值」，是「取消异常」。于是
        `describe_program` 里一个 `KeyError` 会被报成完整性问题（4），堆栈也
        没了——比不报更难查。
        """
        import gx3_container  # noqa: PLC0415

        class FakeContainer:
            def __init__(self, *_a, **_k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def programs(self):
                return {"P1": {"blocks": 1, "kinds": {"LD": 1}}}

            def meta(self):
                return {}

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "a.gx3"
            project.write_bytes(b"PK\x03\x04")
            with patch.object(gx3_container, "Container", FakeContainer), \
                    patch.object(gx3_container, "fingerprint",
                                 return_value={"sha256": "a"}), \
                    patch.object(gx3_container, "describe_program",
                                 side_effect=RuntimeError("boom")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                with self.assertRaises(RuntimeError):
                    gx3_container.main(["--project", str(project), "--program", "P1"])

    def test_gx3_container_still_reports_changed_file_as_4(self):
        """不遮异常，但「读完文件变了」这条仍要报 4——两件事不能一起丢。"""
        import gx3_container  # noqa: PLC0415

        class FakeContainer:
            def __init__(self, *_a, **_k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def programs(self):
                return {"P1": {"blocks": 1, "kinds": {"LD": 1}}}

            def meta(self):
                return {"unit": "FX5U", "unit_id": "900", "model": "FX5U-32MR/ES"}

            def unit_config(self):
                return {"model": "FX5U-32MR/ES"}

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "a.gx3"
            project.write_bytes(b"PK\x03\x04")
            out, err = io.StringIO(), io.StringIO()
            with patch.object(gx3_container, "Container", FakeContainer), \
                    patch.object(gx3_container, "fingerprint",
                                 side_effect=[{"sha256": "a"}, {"sha256": "b"}]), \
                    redirect_stdout(out), redirect_stderr(err):
                code = gx3_container.main(["--project", str(project), "--list"])
        self.assertEqual(code, 4)
        self.assertIn("发生变化", err.getvalue())

    # ---- read_project 的诊断 ----

    def test_read_project_says_broken_project_not_missing_xml(self):
        """坏 `.gx3` 原来报「找不到 XML」，还劝去导一次——那动作执行不了。"""
        with tempfile.TemporaryDirectory() as td:
            broken = Path(td) / "broken.gx3"
            broken.write_text("not a zip", encoding="utf-8")
            proc = self._run("read_project.py",
                             ["--project", str(broken), "--json"])
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn("工程读不出来", proc.stderr)
        self.assertNotIn("找不到 XML", proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("工程读不出来", data["error"])

    # ---- diag_timeline 的输入错 ----

    def test_diag_timeline_input_error_gives_json(self):
        proc = self._run("diag_timeline.py",
                         ["--events", self.BAD + ".csv", "--json"])
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout)
        self.assertIn("输入有问题", data["error"])
        self.assertEqual(data["exit_code"], 2)
        self.assertEqual(data["events"], [])

    # ---- scan_library --check ----

    def test_scan_library_check_missing_index_gives_json(self):
        with tempfile.TemporaryDirectory() as td:
            proc = self._run("scan_library.py",
                             ["--check", "--root", td,
                              "--index", str(Path(td) / "nope.md"), "--json"])
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout)
        self.assertIn("索引不存在", data["error"])
        self.assertEqual(data["exit_code"], 2)

    # ---- scan_projects ----

    def test_scan_projects_puts_the_reason_on_stderr(self):
        proc = self._run("scan_projects.py", ["--json", "--root", self.BAD])
        self.assertEqual(proc.returncode, 3)
        # stdout 整段就是 JSON——有一行人话混进来这里就解析不了。
        self.assertTrue(proc.stdout.lstrip().startswith("{"), proc.stdout)
        data = json.loads(proc.stdout)
        self.assertIn("资料库不存在", data["error"])
        self.assertEqual((data["count"], data["projects"]), (0, []))
        self.assertIn("资料库不存在", proc.stderr)

    def test_scan_projects_dirs_speaks_prose_without_json(self):
        """`--dirs` 不带 `--json` 时不能直接 dump JSON——用户没要机器格式。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "高速计数器.gx3").write_text("x", encoding="utf-8")
            proc = self._run("scan_projects.py", ["--dirs", "--root", str(root)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse(proc.stdout.lstrip().startswith("{"), proc.stdout)
            self.assertIn("高速计数", proc.stdout)

    # ---- ld_to_instructions ----

    def _drive_ld(self, argv, listing, texts):
        """驱动 `main()`，把只读 MCP 换成假实现（不连工程、不开 PLC）。"""
        import scan_instructions  # noqa: PLC0415

        def fake(_project, tool, arg, _timeout):
            if tool == "listar_programas":
                return {"ok": True, "text": listing}
            return {"ok": True, "text": texts[arg]}

        out, err = io.StringIO(), io.StringIO()
        old = sys.argv
        sys.argv = ["ld_to_instructions.py"] + argv
        try:
            with patch.object(scan_instructions, "call_tool", fake), \
                    redirect_stdout(out), redirect_stderr(err):
                code = self.ld.main()
        finally:
            sys.argv = old
        return code, out.getvalue(), err.getvalue()

    GOOD_RUNG = "R1  |--[X0]--(Y0)--\n[END]"
    #: 偏位 6 列，超出实测容差 → 报 unsupported（见 `test_misaligned_...`）。
    BAD_RUNG = ("R1  |--[X0]--+--[/X1]--(Y0)--\n"
                "                   +--[/X2]--(Y1)--\n"
                "[END]")

    def _project_file(self, folder):
        target = Path(folder) / "demo.gx3"
        target.write_text("x", encoding="utf-8")
        return target

    def test_multi_program_json_is_one_document(self):
        with tempfile.TemporaryDirectory() as td:
            project = self._project_file(td)
            code, out, _err = self._drive_ld(
                ["--json", "--project", str(project)],
                "PRG1 0\nPRG2 0\nPRG3 0",
                {"PRG1": self.GOOD_RUNG, "PRG2": self.GOOD_RUNG,
                 "PRG3": self.GOOD_RUNG})
        self.assertEqual(code, 0)
        data = json.loads(out)  # 几段拼接时这里就报 Extra data
        self.assertEqual(len(data["sources"]), 3)
        self.assertTrue(data["complete"])
        self.assertEqual(data["supported"], data["total"])

    def test_every_program_is_reported_even_when_the_first_fails(self):
        """`all(...)` 会短路：第一个程序不合格，后面两个连标题都不印。"""
        with tempfile.TemporaryDirectory() as td:
            project = self._project_file(td)
            code, out, _err = self._drive_ld(
                ["--project", str(project)],
                "PRG1 0\nPRG2 0\nPRG3 0",
                {"PRG1": self.BAD_RUNG, "PRG2": self.GOOD_RUNG,
                 "PRG3": self.GOOD_RUNG})
        self.assertEqual(code, 4)
        self.assertEqual(out.count("== "), 3, out)
        self.assertIn("PRG2", out)
        self.assertIn("PRG3", out)

    def test_incomplete_json_says_so(self):
        with tempfile.TemporaryDirectory() as td:
            project = self._project_file(td)
            code, out, _err = self._drive_ld(
                ["--json", "--project", str(project)],
                "PRG1 0\nPRG2 0",
                {"PRG1": self.BAD_RUNG, "PRG2": self.GOOD_RUNG})
        self.assertEqual(code, 4)
        data = json.loads(out)
        self.assertFalse(data["complete"])
        self.assertEqual(len(data["sources"]), 2)

    def test_missing_file_reports_json_and_stderr(self):
        proc = self._run("ld_to_instructions.py",
                         ["--json", "--file", self.BAD + ".txt"])
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stdout.lstrip().startswith("{"), proc.stdout)
        data = json.loads(proc.stdout)
        self.assertIn("文件不存在", data["error"])
        self.assertEqual(data["sources"], [])
        self.assertIn("文件不存在", proc.stderr)

    # ---- review_program 单工程 ----

    def test_single_project_failure_gives_json_like_batch_does(self):
        proc = self._run("review_program.py",
                         ["--json", "--project", self.BAD + ".gx3"])
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout)
        self.assertEqual(data["exit_code"], 2)
        self.assertIn("工程不存在", data["error"])
        # 字段跟成功路径对齐，消费者可以无条件读 `rows`
        for key in ("project", "meta", "rows", "comments", "problems"):
            self.assertIn(key, data)
        self.assertEqual(data["rows"], [])
        self.assertIn("工程不存在", proc.stderr)

    def test_single_project_read_failure_exits_3_with_json(self):
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "fake.gx3"
            with zipfile.ZipFile(fake, "w") as archive:
                archive.writestr("a.txt", "x")
            proc = self._run("review_program.py", ["--json", "--project", str(fake)])
        self.assertEqual(proc.returncode, 3)
        data = json.loads(proc.stdout)
        self.assertEqual(data["exit_code"], 3)
        self.assertIn("读取失败", data["error"])

    # ---- package_check ----

    def test_missing_zip_is_a_param_error_not_a_violation(self):
        """`--zip` 路径打错不能报成「包有问题」——那是退出码 1。"""
        proc = self._run("package_check.py", ["--json", "--zip", self.BAD + ".zip"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        issues = json.loads(proc.stdout)
        self.assertEqual([item["id"] for item in issues], ["C0"])

    def test_corrupt_zip_is_a_real_violation(self):
        with tempfile.TemporaryDirectory() as td:
            broken = Path(td) / "broken.zip"
            broken.write_text("not a zip", encoding="utf-8")
            proc = self._run("package_check.py", ["--json", "--zip", str(broken)])
        self.assertEqual(proc.returncode, 1)
        issues = json.loads(proc.stdout)
        self.assertEqual(issues[0]["id"], "C1")
        self.assertIn("不是有效 zip", issues[0]["msg"])


class CliVersionCoverageTests(unittest.TestCase):
    """每个命令行脚本都得能自报版本（1.102.7）。

    `version_info.py` 的说明写着「**每个脚本都挂 `--version`**」，但 17 个带
    `ArgumentParser` 的脚本里只有 6 个真的挂了——规矩写下来了，没有检查守着，
    就等于只对写规矩那天生效。而 SKILL.md 又把它写成「五个用户脚本都挂」，
    两个数字都不对。

    这一组守两件事：① 源码里凡是建了 `ArgumentParser` 的，必须调
    `add_version_argument`；② 真的跑一遍 `--version`——因为「调了但接收者
    写错」（`parser` vs `ap`）静态扫不出来，只会抛 `NameError`。
    """

    @classmethod
    def setUpClass(cls):
        cls.scripts = Path(__file__).resolve().parents[1] / "scripts"

    def _cli_sources(self):
        for path in sorted(self.scripts.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if "ArgumentParser(" in text:
                yield path, text

    def test_every_cli_declares_version_flag(self):
        missing = [path.name for path, text in self._cli_sources()
                   if "add_version_argument(" not in text]
        self.assertEqual(missing, [], "这些脚本有 argparse 但没挂 --version：%r" % (missing,))

    def test_every_cli_prints_version(self):
        """跑一遍真命令——接收者写错（`parser` vs `ap`）只有跑起来才看得见。

        比对的是 `version_info.VERSION` 而不是字面量前缀：这条原来写死 `"1.102"`，
        升到 1.103.0 那天**17 个脚本一起红**——脚本没问题，是断言把版本号抄了
        一份。`C4` 只允许版本号有一处副本，测试里也不该有第二处。
        """
        if str(self.scripts) not in sys.path:
            sys.path.insert(0, str(self.scripts))
        import version_info  # noqa: PLC0415

        broken = []
        for path, _text in self._cli_sources():
            proc = subprocess.run(
                [sys.executable, str(path), "--version"],
                capture_output=True, text=True, timeout=60)
            out = (proc.stdout or "") + (proc.stderr or "")
            if (proc.returncode != 0 or path.name not in out
                    or version_info.VERSION not in out):
                broken.append((path.name, proc.returncode, out.strip()[:120]))
        self.assertEqual(broken, [], "这些脚本的 --version 跑不出来：%r" % (broken,))

    def test_version_flag_is_not_a_stray_literal(self):
        """`--version` 的字符串来自 `version_info`，不是各写一份字面量。"""
        for path, text in self._cli_sources():
            if "add_version_argument(" not in text:
                continue
            self.assertNotRegex(
                text, r'version\s*=\s*"[^"]*\d+\.\d+\.\d+',
                "%s 私藏了版本号字面量" % path.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
