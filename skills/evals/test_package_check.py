#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布自检 `package_check.py`：C1–C11 每一条判据与提示级行为。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_package_check.py`。
"""
import ast
import collections
import hashlib
import importlib
import json
import re
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class PackageCheckTests(unittest.TestCase):
    #: 包根。**探针相关用例必须用它，不能用 `Path(".")`**——从 `evals/`
    #: 目录跑时 `./scripts/…` 不存在，探针会先判「找不到 CLI」，于是
    #: 「stdout 是垃圾」「超时」那几条测的是**另一条分支**，绿得没有意义。
    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _module():
        script = Path(__file__).resolve().parents[1] / "scripts" / "package_check.py"
        spec = importlib.util.spec_from_file_location("package_check_under_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _make_pkg(self, root: Path, version: str = "1.20.0") -> None:
        for folder in ("references", "scripts", "evals", "tests"):
            (root / folder).mkdir(parents=True, exist_ok=True)
        (root / "SKILL.md").write_text(
            "---\nname: demo\ndescription: demo\n"
            f"version: {version}\n---\n\n"
            "## 深入内容路由表\n\n"
            "| 你要做的事 | 读这个 |\n|---|---|\n"
            "| 路由 | `references/demo.md` |\n"
            "| CLI | `scripts/mitsubishi_mcp_cli.py` |\n",
            encoding="utf-8",
        )
        (root / "references" / "demo.md").write_text("# demo\n", encoding="utf-8")
        (root / "references" / "task-routing.md").write_text(
            "# 任务路由\n\n| 类 | 触发 | 加载 |\n|---|---|---|\n"
            "| B 例子定位 | demo | `demo.md` |\n",
            encoding="utf-8",
        )
        (root / "scripts" / "mitsubishi_mcp_cli.py").write_text(
            "from version_info import VERSION\n", encoding="utf-8"
        )
        (root / "scripts" / "version_info.py").write_text(
            f'VERSION = "{version}"\n', encoding="utf-8"
        )
        for path in (
            "scripts/scan_projects.py", "scripts/scan_library.py",
            "scripts/scan_instructions.py", "scripts/check_mitsubishi_tools.py",
            "scripts/package_check.py", "evals/run_evals.py",
            "evals/test_mitsubishi_mcp_cli.py", "tests/run_golden.py",
            "tests/record_golden_multi.py",
        ):
            (root / path).write_text("# valid python\n", encoding="utf-8")
        (root / "scripts" / "open_interface_probe.ps1").write_text(
            "# valid powershell\n", encoding="utf-8"
        )
        (root / "scripts" / "gxw3_open_probe32.py").write_text(
            "# valid python\n", encoding="utf-8"
        )
        (root / "scripts" / "plcopen_xml.py").write_text(
            "# valid python\n", encoding="utf-8"
        )
        (root / "scripts" / "gxw3_export_all32.py").write_text(
            "# valid python\n", encoding="utf-8"
        )
        (root / "scripts" / "cross_validate_channels.py").write_text(
            "# valid python\n", encoding="utf-8"
        )
        (root / "scripts" / "ld_to_instructions.py").write_text(
            "# valid python\n", encoding="utf-8"
        )
        (root / "tests" / "golden_gx3_read.json").write_text(
            json.dumps({
                "schema": "mitsubishi-gx3-golden/1",
                "canonical_sha256": "0" * 64,
            }),
            encoding="utf-8",
        )
        (root / "tests" / "golden_multi_project.json").write_text(
            json.dumps({
                "schema": "mitsubishi-gx3-golden-multi/1",
                "canonical_sha256": "0" * 64,
            }),
            encoding="utf-8",
        )
        (root / "CHANGELOG.md").write_text(
            f"## [{version}] — 2026-11-27\n", encoding="utf-8"
        )

    def _ids(self, issues) -> set[str]:
        return {i["id"] for i in issues}

    def test_valid_package_passes(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            self.assertEqual(pkg.check(root), [])

    def test_route_row_without_resource_reports_c6(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            skill = root / "SKILL.md"
            skill.write_text(skill.read_text(encoding="utf-8") + "| 截图 | 看截图 |\n", encoding="utf-8")
            self.assertIn("C6", self._ids(pkg.check(root)))

    def test_broken_reference_reports_c2(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text("见 scripts/nope.py\n", encoding="utf-8")
            self.assertIn("C2", self._ids(pkg.check(root)))

    def test_hardcoded_absolute_path_reports_c3(self):
        """脚本里写死机器盘符必须报 C3。

        这条一直没测试（十一项里 C3、C5 两项都空着），1.125.0 删 `ABS_WHITELIST`
        时才发现的：那个白名单空转，于是「C3 到底会不会响」从来没人验过。
        用正则拼出盘符，避免测试源码本身被 C3 判违规（同 `test_open_interface.py`）。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            drive = "C" + ":" + chr(92) * 2
            (root / "scripts" / "scan_projects.py").write_text(
                'ROOT = "%swork%sdemo"\n' % (drive, drive),
                encoding="utf-8",
            )
            self.assertIn("C3", self._ids(pkg.check(root)))

    def test_absolute_path_in_markdown_is_not_c3(self):
        """文档里出现盘符**不报**——这是有意的决定，不是漏查。

        全包 `.md` 里只有 3 处盘符，没有一处是真缺陷：`open-interface.md` 那处是
        三菱官方安装路径 `<盘符>:/Program Files (x86)/MELSOFT/...`（原页面写的是反斜杠），
        另两处在台账里。
        这个包描述的就是本机资料库，要求文档不含盘符等于要求台账改写历史。

        **钉住它的原因**：`ABS_WHITELIST` 当初就是为「以后扩到文档」准备的，而它列的
        8 个文件里一个盘符都没有。谁想再扩 C3，得先看见这条测试并推翻它，而不是
        顺手加个白名单了事。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            drive = "C" + ":" + chr(92) * 2
            (root / "references" / "demo.md").write_text(
                "# demo\n\nDLL 在 `%sProgram Files (x86)%sMELSOFT%sGXW3Call.dll`。\n"
                % (drive, chr(92), chr(92)),
                encoding="utf-8",
            )
            self.assertNotIn("C3", self._ids(pkg.check(root)))

    def test_url_is_not_an_absolute_path(self):
        """URL **不报** C3——这是「只认反斜杠」这个取舍的守门人。

        `ABS_PATTERN` 是 `[A-Za-z]:\\\\{1,2}`，`https://sg.mitsubishielectric.com/…`
        里的 `s:` + `//` 正好匹配。要是有人把它扩成正斜杠也认，**全包 `.py`/`.json`
        里的 URL 会一次全部点亮**（1.125.0 实测 40+ 行命中，绝大多数是 URL、官方安装
        路径、测试假路径、以及设计如此的 `DEFAULT_ROOT`）。

        判红多了就没人看，真缺陷跟着被忽略。所以这条测试故意钉一个「不报」：
        **扩判据之前，得先处理掉 URL 这一类。**
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "scan_projects.py").write_text(
                'URL = "https://sg.mitsubishielectric.com/fa/products/cnt/plcf/"\n'
                'PORTAL = "https://fa-faq.mitsubishielectric.com/faq/show/39333"\n',
                encoding="utf-8",
            )
            self.assertNotIn("C3", self._ids(pkg.check(root)))

    def test_missing_frontmatter_reports_c5(self):
        """`SKILL.md` 没有 frontmatter 必须报 C5（这一项也一直没测试）。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            skill = root / "SKILL.md"
            body = skill.read_text(encoding="utf-8").split("---", 2)[2]
            skill.write_text(body.lstrip("\n"), encoding="utf-8")
            self.assertIn("C5", self._ids(pkg.check(root)))

    def test_frontmatter_missing_key_reports_c5(self):
        """有 frontmatter 但缺 `name:` / `description:` / `version:` 之一，也要报 C5。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            skill = root / "SKILL.md"
            text = skill.read_text(encoding="utf-8").replace("description: demo\n", "")
            skill.write_text(text, encoding="utf-8")
            self.assertIn("C5", self._ids(pkg.check(root)))

    def test_version_mismatch_reports_c4(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "version_info.py").write_text(
                'VERSION = "1.0.8"\n', encoding="utf-8"
            )
            self.assertIn("C4", self._ids(pkg.check(root)))

    def test_missing_tool_reports_c8(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "scan_projects.py").unlink()
            self.assertIn("C8", self._ids(pkg.check(root)))

    def test_syntax_error_reports_c9(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "evals" / "run_evals.py").write_text(
                "def broken(:\n    pass\n", encoding="utf-8"
            )
            self.assertIn("C9", self._ids(pkg.check(root)))

    def test_syntax_warning_reports_c9(self):
        """**能编译不等于没问题**：非法转义只发 `SyntaxWarning`，不抛异常。

        2026-11-29 我自己写出来过一个：docstring 里 `\\`` 这种转义（想写反引号，
        结果多打了个反斜杠）。`compile()` 一声不响地过了，1192 项回归、十一项自检
        全绿，最后是手工 `ast.parse` 才发现的。

        这条钉住：C9 把 `SyntaxWarning` 当错。否则「语法可编译」这句话只挡住了
        写崩的文件，挡不住写歪的。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "evals" / "run_evals.py").write_text(
                '"""示例：`SA\\` 前缀。"""\n', encoding="utf-8"
            )
            issues = pkg.check(root)
            hits = [i for i in issues if i["id"] == "C9"]
            self.assertTrue(hits, "非法转义只发警告、没判红：%r" % (issues,))
            self.assertIn("警告", hits[0]["msg"])

    def test_stray_version_literal_reports_c4(self):
        """别的脚本私藏 `VERSION = "x.y.z"` 必须报 C4。

        版本号只能有 `scripts/version_info.py` 一份。私藏的那份不会被
        `_version_sources` 读到，也就永远不会有人发现它过期——`review_program.py`
        就这样停在 1.79.0 过了十几版，而没有任何检查、也没有任何读取方。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                'VERSION = "1.2.3"\nCHECKS = ()\n', encoding="utf-8")
            issues = pkg.check(root)
            self.assertIn("C4", self._ids(issues))
            self.assertTrue(
                any("私藏版本号字面量" in i["msg"] for i in issues if i["id"] == "C4"),
                issues,
            )

    def test_version_alias_without_literal_is_allowed(self):
        """`VERSION = version_info.VERSION` 是允许的（带引号的字面量才报）。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                "import version_info\nVERSION = version_info.VERSION\nCHECKS = ()\n",
                encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_real_package_has_single_version_source(self):
        """真包：除 `version_info.py` 外，没有任何脚本私藏版本号字面量。"""
        pkg = self._module()
        issues = pkg.check(Path(__file__).resolve().parents[1])
        stray = [i for i in issues if "私藏版本号字面量" in i.get("msg", "")]
        self.assertEqual(stray, [], stray)

    def test_bad_golden_reports_c10(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "tests" / "golden_gx3_read.json").write_text(
                '{"schema": "wrong", "canonical_sha256": "0"}', encoding="utf-8"
            )
            self.assertIn("C10", self._ids(pkg.check(root)))

    def test_stale_regression_count_reports_c4(self):
        """文档声明的回归项数与源码 test 数不符时必须报 C4。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "evals" / "test_mitsubishi_mcp_cli.py").write_text(
                "def test_one(self):\n    pass\n", encoding="utf-8"
            )
            (root / "references" / "demo.md").write_text("共 82 项回归。\n", encoding="utf-8")
            self.assertIn("C4", self._ids(pkg.check(root)))

    def test_matching_count_passes_c4(self):
        """项数与源码一致时不报错；没声明也不报错。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "evals" / "test_mitsubishi_mcp_cli.py").write_text(
                "def test_one(self):\n    pass\n\ndef test_two(self):\n    pass\n",
                encoding="utf-8",
            )
            (root / "references" / "demo.md").write_text("共 2 项回归。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_stale_check_count_reports_c4(self):
        """文档声明的**判据项数**与 `CHECKS` 元组里的元素数不符时必须报 C4。

        「26 项检查」这类数字以前没人看守——加了判据忘了改文档，数字就悄悄
        过期。按「写进文档的数字要么有检查守着、要么别写具体值」补上这一条。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                "CHECKS = (check_a, check_b)\n", encoding="utf-8")
            (root / "references" / "demo.md").write_text("共 3 项检查。\n", encoding="utf-8")
            self.assertIn("C4", self._ids(pkg.check(root)))

    def test_matching_check_count_passes_c4(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                "CHECKS = (check_a, check_b)\n", encoding="utf-8")
            (root / "references" / "demo.md").write_text("共 2 项检查。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_check_count_ignores_helper_functions(self):
        """`def check_xxx` 的辅助函数不算判据——只数 `CHECKS = (...)` 里的。

        按 `def check_` 数会把 `_set_condition` 这类改过名的辅助算进来、也会
        漏掉改了名的判据；`CHECKS` 元组才是权威。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                "def check_helper(x):\n    return x\n\n"
                "CHECKS = (check_a, check_b)\n", encoding="utf-8")
            (root / "references" / "demo.md").write_text("共 2 项检查。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_history_doc_is_exempt_from_count_checks(self):
        """历史记录里的「N 项检查」是**当时**的数，不该拿来比当前源码。

        台账与 CHANGELOG 记的是沿革，要求它们跟着改等于把台账当说明书。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "scripts" / "review_program.py").write_text(
                "CHECKS = (check_a, check_b)\n", encoding="utf-8")
            (root / "references" / "evidence-ledger.md").write_text(
                "当时共 16 项检查。\n", encoding="utf-8")
            # `references/` 下每个页面都要有路由入口（C6），补一行
            (root / "references" / "task-routing.md").write_text(
                "# 任务路由\n\n| 类 | 触发 | 加载 |\n|---|---|---|\n"
                "| B 例子定位 | demo | `demo.md` |\n"
                "| 台账 | demo | `evidence-ledger.md` |\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    # ---- C11：环境事实 vs 文档声明 ----

    def test_hardcoded_install_claim_reports_c11(self):
        """文档手写「已装某库」必须报 C11。

        这是 1.118.0 那类事故的入口：`gx3-and-tools.md` 写「本机已装
        `pymcprotocol 0.3.0`」，而换一个解释器 `import` 就失败。环境状态归
        `check_mitsubishi_tools.py --json`，文档只引用结果。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n本机已装 `pymcprotocol 0.3.0`（MIT）。\n", encoding="utf-8")
            self.assertIn("C11", self._ids(pkg.check(root)))

    def test_absence_wording_is_not_an_install_claim(self):
        """「未装 / 需先装」不能报——那是**正确**的写法，报了就是把对的改错。

        误报抑制比漏报重要：一条长期误报的规则等于没有规则。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n`pymcprotocol` 未装，需先 `pip install`。\n"
                "`aslmp` 不装也能用离线通道。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_wrong_hardcoded_file_count_reports_c11(self):
        """文件数写死且与现场不符必须报；现场是 2 个文件、文档写 79 个。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.gx3").write_text("x", encoding="utf-8")
            (lib / "b.docx").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库统计：79 个文件，7 份 PDF。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C11"]
            self.assertTrue(issues)
            self.assertTrue(any("79" in i["msg"] for i in issues), issues)
            self.assertTrue(any("PDF" in i["msg"] for i in issues), issues)

    def test_correct_hardcoded_file_count_passes(self):
        """写对了就不报——C11 判的是「说的和现场一致」，不是「不许提数字」。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.gx3").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库统计：1 个文件，0 份 PDF。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    # ---- C11-4 的四种写法（1.152.34）---------------------------------
    #
    # 这一块守的是「判据只认两种写法」那个洞：C11-4 原来只匹配「N 个文件」与
    # 「N 份 PDF」，于是 `SKILL.md` 开篇「当前 23 个 `.gx3` 工程 + 13 份 DOCX 笔记」
    # 与 `references/learning-path.md` 的同一句**一个字都不核**。
    # 更难堪的是同一段紧接着写「文件数、PDF 数、手册数一律不写死」——
    # 判据漏了两种写法，文档就敢在「禁止写死」的下一句里写死。

    def test_wrong_hardcoded_gx3_count_reports_c11(self):
        """工程数写死且与现场不符必须报；现场 1 个 `.gx3`，文档写 9 个。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.gx3").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库当前 9 个 `.gx3` 工程。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C11"]
            self.assertTrue(any("工程数写死 9" in i["msg"] for i in issues), issues)

    def test_wrong_hardcoded_docx_count_reports_c11(self):
        """DOCX 数同理：现场 1 份，文档写 5 份。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.docx").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库：5 份 DOCX 笔记。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C11"]
            self.assertTrue(any("DOCX 数写死 5" in i["msg"] for i in issues), issues)

    def test_pdf_absent_claim_checked_against_live_library(self):
        """「PDF 手册为 0」是**断言现场没有**——现场真有一份时它就是假话。

        `PDF_COUNT_PATTERN` 要求「N 份 PDF」，数字在前，所以这句从没被核过。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.pdf").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库：PDF 手册为 0，别按 PDF 路径找。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C11"]
            self.assertTrue(any("没有 PDF" in i["msg"] for i in issues), issues)

    def test_correct_gx3_and_docx_counts_pass(self):
        """写对了照样不报——新判据不许把正确的页面改成红的。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            lib = Path(td) / "lib"
            lib.mkdir()
            (lib / "a.gx3").write_text("x", encoding="utf-8")
            (lib / "b.docx").write_text("x", encoding="utf-8")
            pkg.LIB_ROOT = lib
            (root / "references" / "demo.md").write_text(
                "# demo\n\n资料库：1 个 `.gx3` 工程 + 1 份 DOCX 笔记，PDF 手册为 0。\n",
                encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_wrong_tool_count_reports_c11(self):
        """工具数必须落在 `MEASURED_MCP_TOOLS` 里；`gx3-mcp` 是 15，不是 99。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n`gx3-mcp`（MIT，99 工具）。\n", encoding="utf-8")
            self.assertIn("C11", self._ids(pkg.check(root)))

    def test_tool_count_belongs_to_nearest_name(self):
        """一行列五个 server 时，数字要归给**前面最近**的那个名字。

        「`gxworks3-mcp-bridge`（…，7 工具）、`gxworks-agent`（…，53 工具）」——
        按「整行出现过某名字」判会把 7 算到 `gx3-mcp` 头上，然后报一条假违规。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n`gx3-mcp`、`gxworks3-mcp-bridge`（MIT，7 工具）、"
                "`gxworks-agent`（AGPL-3.0，53 工具）。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_zip_mode_skips_environment_checks(self):
        """`--zip` 不查 C11：那时查的是包，环境属于本机。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n本机已装 `aslmp`。\n", encoding="utf-8")
            self.assertNotIn("C11", self._ids(pkg.check(root, env=False)))

    def test_missing_mcp_launcher_is_warn_not_violation(self):
        """launcher 缺件只报 W11（提示级），**不许**让退出码变 1。

        2026-11-29 现场：`mcp.json` 里五个 server 的 launcher 全都不在盘上
        （`mcp-servers/*` 是空目录）。这是本机环境，不是包的错——判红会让
        干净机器永远红，红灯多了就没人看。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (Path(td) / "mcp.json").write_text(json.dumps({
                "mcpServers": {"gx3": {"command": str(Path(td) / "nope" / "python.exe")}},
            }), encoding="utf-8")
            issues = pkg.check(root)
            self.assertTrue(any(i["id"] == "W11" for i in issues), issues)
            self.assertEqual([i for i in issues if i.get("level") != "warn"], [])

    def test_existing_mcp_launcher_is_silent(self):
        """launcher 在盘上就不许出声——提示也要守误报抑制。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (Path(td) / "mcp.json").write_text(json.dumps({
                "mcpServers": {"gx3": {"command": sys.executable}},
            }), encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_bare_command_name_is_not_checked(self):
        """`npx` / `python` 这种裸命令名靠 PATH 解析，不查——查了必误报。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (Path(td) / "mcp.json").write_text(json.dumps({
                "mcpServers": {"x": {"command": "npx"}},
            }), encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    # ---- 缺件要说「怎么补」（1.152.40）----

    @staticmethod
    def _servers_fixture(td: str, inner: str | None = None) -> tuple[Path, Path]:
        """造一个 `mcp-servers/` 目录：可选地放一个含 `inner` 条目的 zip。"""
        servers = Path(td) / "mcp-servers"
        servers.mkdir(parents=True, exist_ok=True)
        if inner:
            with zipfile.ZipFile(servers / "bridge.zip", "w") as z:
                z.writestr(inner, b"MZ")
        return servers, servers / "bridge"

    def _launcher_msg(self, pkg, td: str, command: Path, servers: Path) -> str:
        config = Path(td) / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"x": {"command": str(command)}}}),
                          encoding="utf-8")
        issues = pkg.check_mcp_launchers(Path(td), config=config, servers_dir=servers)
        self.assertEqual(len(issues), 1, issues)
        return issues[0]["msg"]

    def test_missing_launcher_points_at_the_bundle(self):
        """缺件时要说「哪个 zip、里面哪一条、解到哪」——一行解压能修的事。

        `gxworks3-mcp-bridge.zip` 在 `mcp-servers/` 里躺了四天，里面的
        `bin/Release/.../GXWorks3Bridge.exe` 正是缺的那一个，而 W11 只报
        「不存在」。**报现象不报修法，等于把下一步留给用户猜。**
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            servers, target = self._servers_fixture(
                td, "bridge-main/bin/Release/net10.0-windows/Bridge.exe")
            msg = self._launcher_msg(
                pkg, td, target / "bin/Release/net10.0-windows/Bridge.exe", servers)
        self.assertIn("bridge.zip", msg)
        self.assertIn("bridge-main/bin/Release/net10.0-windows/Bridge.exe", msg)
        self.assertIn("解压到", msg)

    def test_missing_launcher_says_no_bundle_when_none(self):
        """盘上没有能补的包，也要**明确说出来**——不然和「没找」长得一样。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            servers, target = self._servers_fixture(td, None)
            msg = self._launcher_msg(pkg, td, target / "bin/python.exe", servers)
        self.assertIn("没有能补它的文件", msg)

    def test_launcher_outside_mcp_servers_gets_no_repair_hint(self):
        """路径不在 `mcp-servers/` 下就直说「这里不替它找」，别硬猜。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            servers, _ = self._servers_fixture(td, None)
            msg = self._launcher_msg(pkg, td, Path(td) / "elsewhere" / "x.exe", servers)
        self.assertIn("不在 `mcp-servers/` 下", msg)

    def test_broken_bundle_does_not_crash_the_hint(self):
        """zip 坏了就跳过它，不能把整条 W11 拖成异常。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            servers, target = self._servers_fixture(td, None)
            (servers / "broken.zip").write_bytes(b"not a zip")
            msg = self._launcher_msg(pkg, td, target / "bin/python.exe", servers)
        self.assertIn("没有能补它的文件", msg)

    # ---- W11 从「静默失效」变成「真会跑」（1.152.38）----

    def test_not_checked_is_reported_through_notes(self):
        """找不到 `mcp.json` 时**必须说「没查」**，不能和「查过没问题」长得一样。

        1.129.0 加 W11 时只看 `root.parent / "mcp.json"`。可自检是在工作副本里跑的
        （`…/work/mitsubishi-plc-learning/`），上一级是 `work/`，永远没有那个文件
        ——于是这条判据**一次都没生效过**，而输出仍是
        `PASS：十一项合规自检全部通过`。2026-11-30 实测：本机 6 个 launcher 里
        5 个已经不在盘上，自检一个字都没说。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            notes: list = []
            # 两个候选都不在：包上一级没有，`~/.workbuddy-ai/mcp.json` 也不该存在
            with patch.dict(os.environ, {"USERPROFILE": str(Path(td) / "nohome"),
                                         "HOME": str(Path(td) / "nohome")}):
                issues = pkg.check(root, notes=notes)
            self.assertEqual([i for i in issues if i.get("level") != "warn"], [])
            self.assertEqual(len(notes), 1, notes)
            self.assertIn("没查", notes[0])
            self.assertIn("mcp.json", notes[0])

    def test_not_checked_is_silent_when_caller_does_not_ask(self):
        """调用方不传 `notes` 就不啰嗦——`check()` 的返回契约只有「问题」。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            with patch.dict(os.environ, {"USERPROFILE": str(Path(td) / "nohome"),
                                         "HOME": str(Path(td) / "nohome")}):
                self.assertEqual(pkg.check(root), [])

    def test_global_config_is_the_second_candidate(self):
        """包上一级没有时，回退到客户端全局配置（换机后按默认位置装的那种）。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            (home / ".workbuddy-ai").mkdir(parents=True)
            (home / ".workbuddy-ai" / "mcp.json").write_text(json.dumps({
                "mcpServers": {"gx3": {"command": str(Path(td) / "nope" / "python.exe")}},
            }), encoding="utf-8")
            root = Path(td) / "demo"
            self._make_pkg(root)
            notes: list = []
            with patch.dict(os.environ, {"USERPROFILE": str(home), "HOME": str(home)}):
                issues = pkg.check(root, notes=notes)
            self.assertEqual(notes, [])
            hit = [i for i in issues if i.get("id") == "W11"]
            self.assertEqual(len(hit), 1, issues)
            self.assertIn("gx3", hit[0]["msg"])

    def test_candidates_cover_both_layouts(self):
        """两个候选都要在：`../mcp.json`（本机布局）与 `~/.workbuddy-ai/mcp.json`。"""
        pkg = self._module()
        got = [str(p).replace("\\", "/") for p in pkg.mcp_config_candidates(Path("/x/demo"))]
        self.assertEqual(got[0], "/x/mcp.json")
        self.assertTrue(got[1].endswith("/.workbuddy-ai/mcp.json"), got)

    # ---- C11 的另一半：常量 vs 实测（`--probe-mcp`）----

    def _probe(self, pkg, payload, **kwargs):
        """打桩 `subprocess.run`，让探针读到给定 payload，不真起 server。

        `root` 默认给**包根**，不是 `.`。原来写的 `.` 让这 5 条用例只在
        「从包根跑」时成立：从 `evals/` 目录跑（`cd evals && python -m unittest
        test_package_check`）时 `Path(".")/"scripts"/…` 不存在，探针判 W11
        「找不到探针 CLI」，5 条全红——而包本身没问题。**依赖 cwd 的用例会把
        「跑错目录」报成「包坏了」**，那正是让人不再相信红灯的坏法。
        """
        fake = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout=json.dumps(payload, ensure_ascii=False), stderr="")
        root = Path(kwargs.pop("root", self.ROOT))
        with patch.object(pkg.subprocess, "run", return_value=fake):
            return pkg.probe_mcp_tools(Path(root))

    def _all_ok(self):
        """按当前常量造一份「实测与常量一致」的 payload。"""
        pkg = self._module()
        out = {}
        for command, key in pkg.PROBE_COMMANDS.items():
            out[command] = {"ok": True, "tool_count": sorted(pkg.MEASURED_MCP_TOOLS[key])[0]}
        return pkg, out

    def test_probe_silent_when_constant_matches_reality(self):
        """实测等于常量就不许出声——探针的误报会直接把人赶回去改常量。"""
        pkg, payload = self._all_ok()
        self.assertEqual(self._probe(pkg, payload), [])

    def test_probe_flags_constant_drift_as_violation(self):
        """常量写错必须判 C11 红——这是 `multi-plc` 52→55 那次的漏点。

        C11-5 只比「文档 vs 常量」，两个都写 52 时一路 PASS。探针补的是
        「常量 vs 实测」：常量是唯一事实源，可这个事实源本身没人复跑。
        """
        pkg, payload = self._all_ok()
        payload["multiplc-tools"] = {"ok": True, "tool_count": 55}
        pkg.MEASURED_MCP_TOOLS["multi-plc"] = {52}   # 复现当天的错误常量
        try:
            issues = self._probe(pkg, payload)
            self.assertTrue(issues, "常量 52 vs 实测 55 必须报")
            self.assertEqual([i["id"] for i in issues], ["C11"])
            self.assertIn("55", issues[0]["msg"])
            self.assertIn("52", issues[0]["msg"])
        finally:
            pkg.MEASURED_MCP_TOOLS["multi-plc"] = {55}

    def test_probe_drift_message_names_the_fix(self):
        """报错必须直接给出改法——只报「不一致」还得让人自己去翻常量表。"""
        pkg, payload = self._all_ok()
        payload["gx3-tools"] = {"ok": True, "tool_count": 16}
        issues = self._probe(pkg, payload)
        self.assertEqual([i["id"] for i in issues], ["C11"])
        self.assertIn('MEASURED_MCP_TOOLS["gx3"] = {16}', issues[0]["msg"])

    def test_probe_accepts_any_listed_value_for_multi_mode_server(self):
        """`gxworks-agent` 的 53/54 都对：`--local` 53、完整模式 54。

        实测到集合里任一个都必须静默，否则每换一次模式就红一次。
        """
        pkg, payload = self._all_ok()
        payload["agent-check"] = {"ok": True, "tool_count": 54}
        self.assertEqual(self._probe(pkg, payload), [])

    def test_probe_failure_names_the_cli_not_mcp_json(self):
        """连不上时别把锅挂到 `mcp.json` 上——探针根本没读它。

        `probe_mcp_tools` 跑的是 `mitsubishi_mcp_cli.py all`，那五个 launcher
        路径是**脚本里的常量**（`GX3_PY` / `BRIDGE_EXE` / …），不是 `mcp.json`。
        原来 `file` 写的是 `MCP_CONFIG_NAME`，读者会去查配置——而配置可能完全
        正确，错的是常量。两处各存一份路径、**没有任何判据比对它们**，所以
        至少要说清是谁在说话。2026-11-30 实测就是这种情形：`mcp.json` 里的
        `gxworks3` 路径与常量一致，而另外四个两边都缺。
        """
        pkg, payload = self._all_ok()
        payload["gx3-tools"] = {"ok": False, "error": "缺件：python.exe"}
        issues = self._probe(pkg, payload)
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("mitsubishi_mcp_cli.py", issues[0]["file"])
        self.assertIn("不是 mcp.json", issues[0]["msg"])

    def test_probe_unreachable_server_is_warn_not_violation(self):
        """连不上是**本机没装好**，不是包的错——判红会染红别人的机器。"""
        pkg, payload = self._all_ok()
        payload["bridge-tools"] = {"ok": False, "error": "缺件：python.exe"}
        issues = self._probe(pkg, payload)
        self.assertTrue(issues)
        self.assertEqual([i["id"] for i in issues], ["W11"])
        self.assertTrue(all(i.get("level") == "warn" for i in issues), issues)

    def test_probe_garbage_stdout_is_warn_not_crash(self):
        """探针输出不是 JSON（server 往 stdout 吐日志）不许把自检搞崩。"""
        pkg = self._module()
        fake = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="Traceback: boom\n", stderr="")
        with patch.object(pkg.subprocess, "run", return_value=fake):
            issues = pkg.probe_mcp_tools(self.ROOT)
        self.assertEqual([i["id"] for i in issues], ["W11"])

    def test_probe_timeout_is_warn_not_crash(self):
        """超时同理：慢机器不该把 `--probe-mcp` 变成必失败。"""
        pkg = self._module()
        with patch.object(pkg.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired(cmd="x", timeout=1)):
            issues = pkg.probe_mcp_tools(self.ROOT)
        self.assertEqual([i["id"] for i in issues], ["W11"])

    def test_probe_missing_cli_is_warn(self):
        """探针 CLI 不在就明说「常量未复跑」，不许假装查过了。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            issues = pkg.probe_mcp_tools(Path(td))
        self.assertEqual([i["id"] for i in issues], ["W11"])
        self.assertIn("未复跑", issues[0]["msg"])

    def test_probe_notes_only_list_servers_that_matched(self):
        """摘要里**只能**有真对上常量的 server。

        连不上的那个如果也混进「实测与常量一致」，摘要就从证据变成了安慰——
        比不打印更坏：它让人以为复跑过了。
        """
        pkg, payload = self._all_ok()
        payload["bridge-tools"] = {"ok": False, "error": "缺件：python.exe"}
        notes: list[str] = []
        fake = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout=json.dumps(payload, ensure_ascii=False), stderr="")
        with patch.object(pkg.subprocess, "run", return_value=fake):
            pkg.probe_mcp_tools(self.ROOT, notes=notes)
        self.assertEqual(len(notes), len(pkg.PROBE_COMMANDS) - 1, notes)
        self.assertNotIn("gxworks3", " ".join(notes))

    def test_probe_notes_untouched_when_probe_is_off(self):
        """探针不开时收集器必须空着——否则「没跑」会被打印成「跑了」。"""
        pkg = self._module()
        notes: list[str] = []
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            self.assertEqual(pkg.check(root, probe_notes=notes), [])
        self.assertEqual(notes, [])

    def test_probe_success_is_announced_with_counts(self):
        """跑成功必须在输出里留一行，带 server 名和工具数。

        2026-11-29 实测踩到：探针跑了 10.5 秒、五个全连上、`tool_count` 全命中，
        输出只有一行 `PASS`——和「压根没跑」一模一样，我因此怀疑是判据没接上。
        跳过（`--zip`）会说话、成功却不说话，这个不对称就是误判的来源。
        """
        pkg = self._module()
        notes_seen = []

        def fake_probe(root, timeout=None, notes=None):
            notes_seen.append(notes)
            notes.extend(["gx3 15", "gxworks3 7"])
            return []

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            buf = io.StringIO()
            # `redirect_stdout` 换掉 stdout 后 C11-2（stdio 必须 utf-8）会红——
            # 那是替身不是真环境，打桩掉它，主流程照跑。
            with patch.object(pkg, "PKG", root), \
                    patch.object(pkg, "check_env", return_value=[]), \
                    patch.object(pkg, "probe_mcp_tools", side_effect=fake_probe), \
                    patch.object(sys, "argv", ["package_check.py", "--probe-mcp"]), \
                    redirect_stdout(buf):
                code = pkg.main()
            out = buf.getvalue()
        self.assertEqual(code, 0, out)
        self.assertIn("探针实测与常量一致", out)
        self.assertIn("gx3 15", out)
        self.assertTrue(notes_seen and notes_seen[0] is not None,
                        "main() 必须把收集器传下去，否则摘要永远是空的")

    def test_probe_summary_stays_out_of_json_output(self):
        """`--json` 的清单契约是「问题」。塞一条摘要进去 → `level` 非 warn → 判红。

        所以摘要只走人类可读输出；这条守着别哪天顺手把它 append 进 issues。
        """
        pkg = self._module()

        def fake_probe(root, timeout=None, notes=None):
            notes.append("gx3 15")
            return []

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            buf = io.StringIO()
            with patch.object(pkg, "PKG", root), \
                    patch.object(pkg, "check_env", return_value=[]), \
                    patch.object(pkg, "probe_mcp_tools", side_effect=fake_probe), \
                    patch.object(sys, "argv",
                                 ["package_check.py", "--probe-mcp", "--json"]), \
                    redirect_stdout(buf):
                code = pkg.main()
            out = buf.getvalue()
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out), [])
        self.assertNotIn("探针实测", out)

    def test_probe_mcp_is_off_by_default(self):
        """默认不跑探针：它要起五个子进程，普通自检不该变慢 30 秒。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            with patch.object(pkg, "probe_mcp_tools",
                              side_effect=AssertionError("默认不该跑探针")):
                self.assertEqual(pkg.check(root), [])

    def test_probe_mcp_skipped_in_zip_mode_and_says_so(self):
        """`--zip` 下探针不生效，但必须**说出来**——默默跳过最坏。

        验包验的是解包出来的包，探针连的是**本机**那五个 server，两者无关。
        用户以为跑了实测、实际没跑，比直接不支持更糟。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            archive = Path(td) / "demo.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for path in sorted(root.rglob("*")):
                    if path.is_file():
                        zf.write(path, str(Path("demo") / path.relative_to(root)))
            buf = io.StringIO()
            with patch.object(pkg, "probe_mcp_tools",
                              side_effect=AssertionError("--zip 下不该跑探针")), \
                    patch.object(sys, "argv",
                                 ["package_check.py", "--zip", str(archive), "--probe-mcp"]), \
                    redirect_stdout(buf):
                pkg.main()
            out = buf.getvalue()
            self.assertIn("--probe-mcp 在 --zip 模式下不生效", out)

    def test_aggregator_missing_backend_command_is_listed(self):
        """聚合器后端 `command` 缺件必须列出来。

        2026-11-29 现场：换 `gxworks-agent` 装法后，`config.local.json` 的
        `backends.gxworks2.command` 还指着已删的源码装。后端起不来时聚合器
        **不报错、照常握手**，工具数 55 静默掉到 1，只剩元工具
        `list_plc_backends`。所以 `tool_count` 变小要先看 `backends.missing`。
        """
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.local.json"
            cfg.write_text(json.dumps({"backends": {
                "gxworks2": {"command": str(Path(td) / "gone" / "python.exe")},
                "tia": {"command": str(Path(td) / "gone" / "tia.exe"), "enabled": False},
            }}), encoding="utf-8")
            out = cli._multiplc_backends(cfg)
        self.assertEqual([m["backend"] for m in out["missing"]], ["gxworks2"])
        self.assertEqual(out["checked"], 1)
        self.assertEqual(out["disabled"], 1)

    def test_aggregator_disabled_backend_is_silent(self):
        """显式 `enabled: false` 的后端缺件是正常的——本机十一个里十个是关的。"""
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.local.json"
            cfg.write_text(json.dumps({"backends": {
                "codesys": {"command": str(Path(td) / "nope" / "python.exe"),
                            "enabled": False},
            }}), encoding="utf-8")
            out = cli._multiplc_backends(cfg)
        self.assertEqual(out["missing"], [])
        self.assertEqual(out["checked"], 0)

    def test_aggregator_placeholder_and_bare_name_are_deferred(self):
        """`${VAR}` 占位符与裸命令名静态判不了，必须记成 deferred 而不是 missing。"""
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.local.json"
            cfg.write_text(json.dumps({"backends": {
                "a": {"command": "${GUI_PYTHON}"},
                "b": {"command": "python"},
            }}), encoding="utf-8")
            out = cli._multiplc_backends(cfg)
        self.assertEqual(out["missing"], [])
        self.assertEqual(out["deferred"], 2)
        self.assertEqual(out["checked"], 0)

    def test_aggregator_missing_config_says_not_checked(self):
        """配置不在就明说「未检查」，不许假装查过。"""
        with tempfile.TemporaryDirectory() as td:
            out = cli._multiplc_backends(Path(td) / "nope.json")
        self.assertEqual(out["missing"], [])
        self.assertIn("未检查", out["note"])

    def test_adjacent_counts_not_cross_read(self):
        """"82 项回归 + 17 项 golden" 不能被 golden 规则跨句误读成 82 项 golden。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "evals" / "test_mitsubishi_mcp_cli.py").write_text(
                "def test_one(self):\n    pass\n", encoding="utf-8"
            )
            (root / "tests" / "run_golden.py").write_text(
                "def test_g1(self):\n    pass\n", encoding="utf-8"
            )
            (root / "references" / "demo.md").write_text(
                "先跑 1 项回归 + 1 项 golden。\n", encoding="utf-8"
            )
            self.assertEqual(pkg.check(root), [])

    def test_broken_anchor_reports_c2(self):
        """同文件里引用不存在的章节锚点必须报 C2。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 一、甲\n\n见 §三。\n", encoding="utf-8"
            )
            self.assertIn("C2", self._ids(pkg.check(root)))

    def test_valid_anchor_passes_c2(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 三、丙\n\n见 §三。\n", encoding="utf-8"
            )
            self.assertEqual(pkg.check(root), [])

    def test_cross_file_anchor_not_guessed(self):
        """行内出现别的 .md 文件名时，锚点归属不确定，不应误报 C2。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 一、甲\n\n详见 references/demo.md §九。\n", encoding="utf-8"
            )
            self.assertEqual(pkg.check(root), [])

    def test_markdown_toc_link_resolves(self):
        """`## 目录` 里的 `](#锚点)` 能落地就不许出声。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n"
                "- [甲](#一甲)\n"
                "- [代码段](#二代码段-1)\n"
                "\n## 一、甲\n\n正文。\n\n## 二、代码段 `1`\n\n正文。\n",
                encoding="utf-8",
            )
            self.assertEqual(pkg.check(root), [])

    def test_broken_markdown_toc_link_reports_c2(self):
        """目录链接写错不会报错、只会点了没反应——比缺目录更坏，因为它看着是有的。

        2026-11-29 现场：`scripts/README.md` 的目录里 `#五性能1750--1010-实测`
        少写一个 `1`（标题是 `1.101.0`），手工比对才发现。已加 C2 看守。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [甲](#一乙)\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            issues = [i for i in pkg.check(root) if i["id"] == "C2"]
            self.assertTrue(issues, "坏目录链接必须报 C2")
            self.assertIn("#一乙", issues[0]["msg"])

    def test_cross_file_anchor_is_checked_in_the_target_file(self):
        """`[x](other.md#y)` 要在**目标文件**里查锚点，不是查本文件。

        2026-11-29 之前这条判据只查同文件锚点，跨文件链接一概放过——于是台账主索引
        （整页都是 `evidence-xxx.md#某节`）成了盲区：卷里改了标题、索引没跟着改，
        点了跳到那页顶部，看不出错。现在改成「按目标文件查」，下面两种情形分开验。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "task-routing.md").write_text(
                "# 任务路由\n\n| 类 | 触发 | 加载 |\n|---|---|---|\n"
                "| B 例子定位 | demo | `demo.md` |\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [别处](task-routing.md#一甲)\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            self.assertEqual(pkg.check(root), [])

    def test_cross_file_anchor_missing_in_target_is_reported(self):
        """目标文件里没有那个标题就报 C2——这正是「索引指向不存在的节」的形态。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [别处](task-routing.md#没有这节)\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            issues = [i for i in pkg.check(root) if i["id"] == "C2"]
            self.assertTrue(issues, "跨文件锚点落不了地必须报 C2")
            self.assertIn("没有这节", issues[0]["msg"])

    def test_plain_text_toc_item_is_reported(self):
        """目录写成纯文本必须报 C2——「有目录」不等于「能导航」。

        纯文本目录比死链更坏：它连「锚点对不对」都查不出来（没有链接就没有可查的
        东西）。2026-11-29 查到十个参考页就是这么写的，`pitfalls.md` 还借着它藏了
        3 条指向不存在小节的条目。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- 一、甲\n\n## 一、甲\n\n正文。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C2"]
            self.assertTrue(issues, "纯文本目录必须报 C2")
            self.assertIn("点不动", issues[0]["msg"])

    def test_toc_missing_a_section_is_reported(self):
        """目录少列一节必须报 C2——链接都对，但读者找不到那一节。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [一、甲](#一甲)\n\n## 一、甲\n\n正文。\n\n"
                "## 二、乙\n\n正文。\n", encoding="utf-8")
            issues = [i for i in pkg.check(root) if i["id"] == "C2"]
            self.assertTrue(issues, "目录漏节必须报 C2")
            self.assertIn("没覆盖", issues[0]["msg"])

    def test_container_section_covered_by_its_children(self):
        """`## 条目` 底下全是 `###`、目录按 `###` 列——父节不再单独要求条目。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [甲](#甲)\n- [乙](#乙)\n\n"
                "## 条目\n\n### 甲\n\n正文。\n\n### 乙\n\n正文。\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

    def test_toc_link_syntax_inside_code_is_not_checked(self):
        """文档里要举例说明链接怎么写，代码段里的 `](#锚点)` 不是链接。

        这条是自检抓自己抓出来的：CHANGELOG 里写了「`](#目录锚点)` 两种都查」，
        检查把它当成真链接，报了一条「目录链接落不了地」。**检查不该去查说明书。**
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 一、甲\n\n正文。\n\n"
                "写法是 `](#锚点)`，也可以：\n\n"
                "```markdown\n- [乙](#二乙)\n```\n",
                encoding="utf-8",
            )
            self.assertEqual(pkg.check(root), [])

    def test_duplicate_heading_anchor_gets_numeric_suffix(self):
        """同名标题按 GitHub 规则依次是 `#x`、`#x-1`、`#x-2`。

        `references/evidence-ledger.md` 里就有一份按工程写的子台账，自己用了
        `## 一、`～`## 六、`，与开篇的 `## 一、官方发现` 撞名。不按出现顺序
        加后缀，后出现的那节永远没有可用的锚点。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n"
                "- [第一次](#一甲)\n"
                "- [第二次](#一甲-1)\n"
                "\n## 一、甲\n\n正文。\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            self.assertEqual(pkg.check(root), [])

    def test_duplicate_heading_beyond_occurrences_is_broken(self):
        """只出现两次的标题，`#x-2` 是悬空的，必须报。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [第三次](#一甲-2)\n\n"
                "## 一、甲\n\n正文。\n\n## 一、甲\n\n正文。\n",
                encoding="utf-8",
            )
            self.assertIn("C2", self._ids(pkg.check(root)))

    def test_heading_inside_fence_is_not_a_heading(self):
        """围栏代码块里的 `## 一、` 是 Markdown 示例，不是标题。

        2026-11-29 现场：`evidence-ledger.md` 里贴了一段 `--report` 的报告样例，
        样例中有 `## 一、IO 分配表`～`## 六、中断配置`。按行首认标题会凭空多出
        5 节，与开篇 5 节撞号——看起来像「编号冲突」，实际是解析器在数代码块。
        这 5 个假节还让目录长出 5 条点了没反应的链接。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 目录\n\n- [乙](#一乙)\n\n## 一、甲\n\n报告样例：\n\n"
                "```markdown\n## 一、乙\n```\n",
                encoding="utf-8",
            )
            self.assertIn("C2", self._ids(pkg.check(root)))

    def test_fence_heading_does_not_satisfy_anchor_reference(self):
        """`§九` 只有代码块里那个 `## 九、` 能对上时，仍算锚点不存在。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 一、甲\n\n见 §九。\n\n"
                "```markdown\n## 九、乙\n```\n",
                encoding="utf-8",
            )
            self.assertIn("C2", self._ids(pkg.check(root)))

    def test_anchor_reference_inside_fence_is_not_checked(self):
        """代码块里的 `§九` 是示例文本，不该拿去对章节表。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "demo.md").write_text(
                "# demo\n\n## 一、甲\n\n正文。\n\n"
                "```text\n见 §九 与 §十。\n```\n",
                encoding="utf-8",
            )
            self.assertEqual(pkg.check(root), [])

    def test_reference_without_route_reports_c6(self):
        """参考页在任务分类表里找不到入口时必须报 C6（否则等于死页）。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "orphan.md").write_text("# 孤儿页\n", encoding="utf-8")
            self.assertIn("C6", self._ids(pkg.check(root)))

    def test_missing_task_routing_reports_c6(self):
        """任务分类表缺失时必须报 C6。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            (root / "references" / "task-routing.md").unlink()
            self.assertIn("C6", self._ids(pkg.check(root)))

    def test_long_reference_without_toc_reports_c7(self):
        """超过 100 行的参考页没有目录时必须报 C7。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            body = "# 长页\n\n" + "\n".join(f"行 {i}" for i in range(120)) + "\n"
            (root / "references" / "long.md").write_text(body, encoding="utf-8")
            self.assertIn("C7", self._ids(pkg.check(root)))

    def test_long_reference_with_toc_passes_c7(self):
        """带目录的长页不报 C7；短页即使没目录也不报。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            body = (
                "# 长页\n\n## 目录\n\n- 一、甲\n\n## 一、甲\n\n"
                + "\n".join(f"行 {i}" for i in range(120))
                + "\n"
            )
            (root / "references" / "long.md").write_text(body, encoding="utf-8")
            self.assertNotIn("C7", self._ids(pkg.check(root)))

    def test_host_metadata_dir_is_not_package_content(self):
        """`.workbuddy-ai/` 是**宿主**的元数据，不是包内容——C7 不该管它。

        工作区根恰好就是包根时，记忆文件落在 `.workbuddy-ai/memory/2026-11-29.md`
        （三级），C7 会报「目录层级超过两级」。那是**判据作用域错了**：判据管的是
        「要发出去的东西」，宿主的记忆文件不进发布 zip，也不该受包内规则约束。
        反向也要守：**真的包内容**层级超了仍然要报，否则这条就成了万能豁免。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            deep = root / ".workbuddy-ai" / "memory" / "2026-11-29.md"
            deep.parent.mkdir(parents=True)
            deep.write_text("# 记忆\n", encoding="utf-8")
            self.assertEqual(pkg.check(root), [])

            (root / "misc" / "a" / "b").mkdir(parents=True)
            (root / "misc" / "a" / "b" / "c.md").write_text(
                "# c\n", encoding="utf-8")
            self.assertIn("C7", self._ids(pkg.check(root)))

    def test_fat_skill_section_reports_c7(self):
        """`SKILL.md` 单节过胖必须报 C7。

        这个文件每次对话都要加载，一节胖到两万字符不会报错、只会让回答变浅，
        所以得有人守着。1.102.6 之前最大的两节是 4.2k 与 22k——**没有上限，
        每一轮「补一条实测」都往里加，四十六版加出了 33k 字符的入口文件**。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            skill = (root / "SKILL.md").read_text(encoding="utf-8")
            fat = "\n".join("行 %d" % i for i in range(4000))
            (root / "SKILL.md").write_text(
                skill + "\n## 胖节\n\n" + fat + "\n", encoding="utf-8")
            ids = self._ids(pkg.check(root))
        self.assertIn("C7", ids)

    def test_normal_skill_section_passes_c7(self):
        """正常体量的单节不报——上限是防膨胀，不是逼着把一节拆碎。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            skill = (root / "SKILL.md").read_text(encoding="utf-8")
            body = "\n".join("行 %d" % i for i in range(500))
            (root / "SKILL.md").write_text(
                skill + "\n## 正常节\n\n" + body + "\n", encoding="utf-8")
            ids = self._ids(pkg.check(root))
        self.assertNotIn("C7", ids)

    def test_zip_single_top_and_no_pycache(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "demo"
            self._make_pkg(root)
            archive = Path(td) / "demo.zip"
            with zipfile.ZipFile(archive, "w") as z:
                for f in root.rglob("*"):
                    if f.is_file():
                        z.write(f, f"demo/{f.relative_to(root).as_posix()}")
            self.assertEqual(pkg.check_zip(archive), [])
            with zipfile.ZipFile(archive, "a") as z:
                z.writestr("demo/scripts/__pycache__/demo.pyc", b"x")
            self.assertIn("C1", self._ids(pkg.check_zip(archive)))

    def test_zip_multiple_tops_reports_c1(self):
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "bad.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("a/SKILL.md", "---\n")
                z.writestr("b/SKILL.md", "---\n")
            self.assertIn("C1", self._ids(pkg.check_zip(archive)))


class CompareWithDiskTests(unittest.TestCase):
    """`--against`：zip 与磁盘**逐字节**比。

    ## 这条防的是什么

    `--zip` 只验结构——顶层目录唯一、没有 `__pycache__`、没有越界路径。
    一个**在修 bug 之前打的包**完全满足这三条，十一项全绿，然后被发出去。
    也就是说：发布门禁里从来没有一条判据看着「包是不是最新的」。

    1.152.38 收口时发现过一次：包里 `E1.401298e-45` 还是错值，而磁盘上已经
    改回来了。那次是靠手工 `sha256` 逐个比出来的，**不是判据报的**。

    ## 为什么比字节、不比 mtime

    `zipfile` 写出来本来就不保留有意义的修改时间，比 mtime 只会红得莫名其妙。
    内容相同就是同一个包，时间戳不承载任何语义。
    """

    @staticmethod
    def _module():
        script = Path(__file__).resolve().parents[1] / "scripts" / "package_check.py"
        spec = importlib.util.spec_from_file_location("package_check_against", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def _write(root: Path, rel: str, data) -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")

    def _zip(self, root: Path, archive: Path, skip=()) -> Path:
        """把 `root` 打成 `<archive>`，顶层目录固定叫 `demo`。"""
        with zipfile.ZipFile(archive, "w") as zf:
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                rel = path.relative_to(root).as_posix()
                if rel in skip:
                    continue
                zf.write(path, f"demo/{rel}")
        return archive

    def _pkg(self, td: str, files=None) -> Path:
        root = Path(td) / "demo"
        root.mkdir(parents=True, exist_ok=True)
        for rel, data in (files or {"SKILL.md": "---\nname: demo\n---\n",
                                    "scripts/a.py": "print(1)\n"}).items():
            self._write(root, rel, data)
        return root

    def test_identical_package_has_no_issue(self):
        """原样打包再比：一条都不报。**正向对照**——不然「永远报错」也能绿。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            self.assertEqual(pkg.compare_with_disk(archive, root), [])

    def test_changed_file_is_reported_as_different(self):
        """改了没重打：报「内容不同」，并给出两侧字节数。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            self._write(root, "scripts/a.py", "print(2)\nprint(3)\n")
            issues = pkg.compare_with_disk(archive, root)
        self.assertEqual([i["id"] for i in issues], ["C1"])
        self.assertIn("scripts/a.py", issues[0]["msg"])
        self.assertIn("内容不同", issues[0]["msg"])

    def test_file_only_in_zip_is_reported(self):
        """旧版残留：zip 里有、磁盘上已经删了。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            (root / "scripts" / "a.py").unlink()
            issues = pkg.compare_with_disk(archive, root)
        self.assertEqual(len(issues), 1)
        self.assertIn("zip 里有、磁盘上没有", issues[0]["msg"])

    def test_file_only_on_disk_is_reported(self):
        """忘了打包：磁盘上有、zip 里没有。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            self._write(root, "scripts/b.py", "print(9)\n")
            issues = pkg.compare_with_disk(archive, root)
        self.assertEqual(len(issues), 1)
        self.assertIn("磁盘上有、zip 里没有", issues[0]["msg"])

    def test_more_than_five_differences_are_collapsed(self):
        """差异超过 5 个就不再逐条列——门禁要能一眼看完，但总数不能丢。"""
        pkg = self._module()
        files = {"SKILL.md": "---\n", **{f"scripts/m{i}.py": "x\n" for i in range(7)}}
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td, files)
            archive = self._zip(root, Path(td) / "demo.zip")
            for i in range(7):
                self._write(root, f"scripts/m{i}.py", "y\n")
            issues = pkg.compare_with_disk(archive, root)
        self.assertEqual(len(issues), 6)  # 5 条明细 + 1 条汇总
        self.assertIn("另有 2 个文件内容不同", issues[-1]["msg"])

    def test_skip_dirs_do_not_count(self):
        """`__pycache__` 是编译产物，磁盘上多出来不算「忘了打包」。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            self._write(root, "scripts/__pycache__/a.cpython-311.pyc", b"\x00")
            self.assertEqual(pkg.compare_with_disk(archive, root), [])

    def test_bad_zip_returns_empty(self):
        """不是 zip 就别在这儿再喊一遍——结构问题归 `check_zip`。"""
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            broken = Path(td) / "broken.zip"
            broken.write_bytes(b"not a zip")
            self.assertEqual(pkg.compare_with_disk(broken, Path(td)), [])

    def test_flat_zip_without_top_dir_returns_empty(self):
        """文件直接摊在 zip 根上：结构问题归 `check_zip`，这里不比。

        否则 `packed` 是空的、`only_disk` 是全部——报出「几百个文件都在磁盘上、
        zip 里没有」这种**假清单**。假的不一致清单比没有清单更费时间。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = Path(td) / "flat.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for path in sorted(root.rglob("*")):
                    if path.is_file():
                        zf.write(path, path.relative_to(root).as_posix())
            self.assertEqual(pkg.compare_with_disk(archive, root), [])

    def test_zip_with_workspace_metadata_reports_c1(self):
        """`check()` 跳过 `.workbuddy-ai` / `work` 三枝——**跳过不等于检查通过**。

        1.152.39 做 `--against` 演示时，打包循环没跳 `.workbuddy-ai/`，包里带了
        宿主记忆文件和一份自动化定义。`check_zip` 当时一个字都没说：它只查
        `__pycache__`/`.pyc`。宿主的记忆文件进了发布包，是要发出去的东西。

        同一次还漏了 `work/`——28 个生成的 XML/JSON/日志跟着进包，包从 73 条目
        涨到 101 条目、1.63 MB 涨到 2.35 MB，**同样一个字都没说**：那些文件本身
        不违规，只是不该发出去。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "leak.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("demo/SKILL.md", "---\n")
                z.writestr("demo/.workbuddy-ai/memory/2026-11-30.md", "- 私事\n")
                z.writestr("demo/work/xml/三菱FB.xml", "<x/>\n")
            msgs = [i["msg"] for i in pkg.check_zip(archive)]
        leak = [m for m in msgs if "不该进包的目录" in m]
        self.assertEqual(len(leak), 1, msgs)
        self.assertIn(".workbuddy-ai", leak[0])
        self.assertIn("work", leak[0])

    def test_metadata_in_zip_is_not_reported_as_only_in_zip(self):
        """两侧用同一套排除规则：别把「跳过的」报成「只在 zip 里」。

        报错的措辞是「zip 里有、磁盘上没有」——可文件明明在盘上。**假的不一致
        比不报更费时间**，读的人会去磁盘上找那个「不存在」的文件。
        """
        pkg = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            self._write(root, ".workbuddy-ai/memory/x.md", "- 私事\n")
            archive = Path(td) / "demo.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for path in sorted(root.rglob("*")):
                    if path.is_file():
                        zf.write(path, f"demo/{path.relative_to(root).as_posix()}")
            issues = pkg.compare_with_disk(archive, root)
        self.assertEqual(issues, [])

    def _cli(self, *args):
        script = Path(__file__).resolve().parents[1] / "scripts" / "package_check.py"
        return subprocess.run([sys.executable, "-B", str(script), *args],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)

    def test_against_without_zip_exits_two(self):
        """`--against` 没配 `--zip` 是用法错，不是「比过了、没问题」。"""
        with tempfile.TemporaryDirectory() as td:
            done = self._cli("--against", td)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("C0", done.stdout)

    def test_against_a_non_package_dir_exits_two(self):
        """目录指错时不吐几百条假差异——退 2 说「没比成」。"""
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            empty = Path(td) / "wrong"
            empty.mkdir()
            done = self._cli("--zip", str(archive), "--against", str(empty))
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("不像包根目录", done.stdout)

    def test_cli_reports_a_stale_package(self):
        """端到端：包比磁盘旧 → 输出里有「内容不同」，退出码是 1 不是 2。

        注意**真正的断言是那句话**：这个最小夹具本身还缺路由表、缺 C6 要求的
        参考页，所以退出码 1 有一半是别的判据挣来的。写死 1 只为钉住
        「这是违规、不是参数错」——参数错是 2。
        """
        with tempfile.TemporaryDirectory() as td:
            root = self._pkg(td)
            archive = self._zip(root, Path(td) / "demo.zip")
            self._write(root, "scripts/a.py", "print(2)\n")
            done = self._cli("--zip", str(archive), "--against", str(root))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("内容不同", done.stdout)


class JudgeMutationCaseTests(unittest.TestCase):
    """`evals/run_judge_mutation.py` 的每条变异，**必须还指得准**。

    ## 这条防的是什么

    变异测试的原文是**从源码里抄来的字符串**。源码一重构（换个缩进、补一行注释、
    把 `_fail` 拆成两行），原文就命不中了。命中 0 次时 `run_judge_mutation.py`
    会直接判错——**这是对的**，但前提是有人去跑它。没人跑的时候，「判据变异
    全通过」这句话就变成了历史记录。

    所以这里静态钉两件事，成本是毫秒级：

    1. 每条变异的**原文在目标文件里唯一命中**（命不中或命中多次 → 这条变异已失效）；
    2. 每条变异指向的**用例真的存在**（`test_cli_protocol.JsonUsageErrorTests` 这种
       写错一个字母，跑起来才知道，而写错了会让人以为「判据没咬住」）。

    ## 为什么不在这里真跑变异

    每条 × （复制整包 + 跑用例）要一分钟出头，而且会写临时目录。回归套件是「改一行
    就能跑一遍」的东西，不该塞这种重活——真跑是 `python evals/run_judge_mutation.py`
    这一步，写在 `SKILL.md` 的发布清单第 10 条里。
    """

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _cases():
        import run_judge_mutation
        return run_judge_mutation.CASES

    def test_every_case_anchor_still_hits_exactly_once(self):
        stale = []
        for name, relative, old, _new, _test_id in self._cases():
            path = self.ROOT / relative
            if not path.is_file():
                stale.append((name, relative, "目标文件不存在"))
                continue
            hits = path.read_text(encoding="utf-8").count(old)
            if hits != 1:
                stale.append((name, relative, "原文命中 %d 次" % hits))
        self.assertEqual(stale, [],
                         "这些变异已经指不准源码了——源码重构过，原文要跟着改，"
                         "否则 `run_judge_mutation.py` 一跑就判错：%r" % (stale,))

    def test_every_case_targets_a_real_test(self):
        import importlib
        missing = []
        for name, _relative, _old, _new, test_id in self._cases():
            module_name, _, attr = test_id.partition(".")
            try:
                module = importlib.import_module(module_name)
            except ImportError as error:
                missing.append((name, test_id, "模块导入失败：%s" % error))
                continue
            target = module
            for part in attr.split("."):
                target = getattr(target, part, None)
                if target is None:
                    break
            if target is None or not hasattr(target, "__dict__") \
                    and not callable(target):
                missing.append((name, test_id, "用例/类不存在"))
        self.assertEqual(missing, [],
                         "这些变异指向的用例不存在——写错名字会让人误以为"
                         "「判据没咬住」：%r" % (missing,))


class SplitSuiteTests(unittest.TestCase):
    """拆分后「一个用例都没少」必须能被证明，而不是靠人记得。

    ## 为什么这条必须有

    1.125.0 把 14,158 行的单文件按主题拆成六个模块 + 一个总入口。拆分的风险不是
    「报错」——报错很容易发现；风险是**某个类被漏掉**，于是用例数从 1097 变成 1090，
    C4 跟着把文档里的数字也改小，一路全绿。**少掉的 7 个用例不会有人发现**。

    所以这里用两种口径互相校验：

    1. **源码口径**：六个模块里 `def test_` 的个数合计；
    2. **运行口径**：从总入口实际加载到的用例数。

    两者必须相等。源码口径能过、运行口径过不了，说明模块没被总入口导入；
    反过来说明有 `def test_` 没被收集（比如类名不以 `Test` 开头、被跳过）。

    **注意不能拿「拆前的数字」当基准**——那会把「拆的时候正好删掉一个坏用例」
    也判成错。基准要能从当前源码重新算出来。
    """

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _pattern():
        """用门禁自己的正则，别另抄一份——抄了就会两边漂。"""
        import importlib.util as _ilu
        spec = _ilu.spec_from_file_location(
            "_pkg_for_count", SplitSuiteTests.ROOT / "scripts" / "package_check.py")
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.TEST_DEF_PATTERN

    def _source_count(self):
        pattern = self._pattern()
        total = 0
        for path in sorted((self.ROOT / "evals").glob("test_*.py")):
            total += len(pattern.findall(path.read_text(encoding="utf-8")))
        return total

    def test_source_count_equals_loaded_count(self):
        """源码里 `def test_` 的个数 == 总入口加载到的用例数。"""
        import importlib.util as _ilu
        entry = self.ROOT / "evals" / "test_mitsubishi_mcp_cli.py"
        spec = _ilu.spec_from_file_location("_split_entry", entry)
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        suite = unittest.TestLoader().loadTestsFromModule(mod)
        loaded = []

        def walk(s):
            for t in s:
                if isinstance(t, unittest.TestSuite):
                    walk(t)
                else:
                    loaded.append(t.id())

        walk(suite)
        self.assertEqual(len(loaded), self._source_count(),
                         "源码有 %d 个 test，入口只加载到 %d 个——有模块没被导入，"
                         "或有类没被收集" % (self._source_count(), len(loaded)))
        self.assertEqual(len(set(loaded)), len(loaded), "同一个用例被加载了两次")

    def test_every_split_module_is_imported_by_the_entry_point(self):
        """七个分模块必须都被总入口导入，否则单独跑得通、合并跑就漏。"""
        entry = (self.ROOT / "evals" / "test_mitsubishi_mcp_cli.py").read_text(encoding="utf-8")
        modules = [p.stem for p in sorted((self.ROOT / "evals").glob("test_*.py"))
                   if p.stem != "test_mitsubishi_mcp_cli"]
        self.assertTrue(modules, "没有分模块？")
        for name in modules:
            self.assertIn("from %s import *" % name, entry,
                          "总入口没导入 %s——单独跑得通、合并跑会漏" % name)

    def test_no_class_name_is_defined_twice(self):
        """六个模块之间不许有重名测试类——重名会**静默吞掉**整个类。

        ## 为什么这条比「项数对不对」更有用

        总入口是 `from test_xxx import *`。两个模块都定义 `FooTests` 时，后导入的
        那个会覆盖前一个，于是**前一个类的全部用例一个都不跑**——不报错、不警告、
        退出码 0。`test_source_count_equals_loaded_count` 能发现「少了 N 个」，但
        只说得出数字；这条直接说出「谁跟谁撞了」。

        1.125.0 就是这么撞的：`test_manual_index.py` 里我新写的类也叫
        `JsonFailureContractTests`，把 `test_cli_protocol.py` 里同名的 22 个用例
        全吞了，项数从 1111 掉到 1089。**判据当场抓住，一行代码没上线。**
        """
        seen = {}
        dupes = []
        for path in sorted((self.ROOT / "evals").glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if not isinstance(node, ast.ClassDef):
                    continue
                if node.name in seen:
                    dupes.append((node.name, seen[node.name], path.name))
                else:
                    seen[node.name] = path.name
        self.assertEqual(dupes, [],
                         "这些测试类重名，`from X import *` 会让先定义的那个整个消失：%r"
                         % (dupes,))

    def test_no_orphan_docstring_in_class_or_function_body(self):
        """类/函数体里除了第一条语句，不许有裸字符串表达式——那是「类头被吞」的指纹。

        ## 这条是被自己咬出来的

        1.125.0 往 `test_package_check.py` 里插 `TriggerCoverageTests` 时，替换的文本
        吃掉了紧跟其后的 `class PortFactTests(unittest.TestCase):` 那一行。结果
        `PortFactTests` 的三个方法并进了 `TriggerCoverageTests`，而它原来的类 docstring
        变成类体里一句**裸字符串**——Python 完全不管，`_read()` 和 `ROOT` 恰好两个类都
        有，于是：

        * 语法检查过；
        * `test_no_class_name_is_defined_twice` 过（没有重名，`PortFactTests` 直接消失）；
        * `test_source_count_equals_loaded_count` 过（**项数一个不少**，3 个方法还在）；
        * 十一项门禁全绿。

        抓它的是 `grep "^class "`——**人眼**。这就是为什么必须补一条判据：被吞掉的
        类头在 AST 里的唯一痕迹，就是「类体中间冒出一句没人用的字符串」。

        ## 为什么判据是「非首条」而不是「不许有字符串」

        类/函数的第一条语句如果是字符串，那它就是 docstring，合法。所以只查
        `body[1:]`。这条不会误报——Python 里没有人会在方法之间随手写一句裸字符串。
        """
        offenders = []
        for path in sorted((self.ROOT / "evals").glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.ClassDef, ast.FunctionDef,
                                         ast.AsyncFunctionDef)):
                    continue
                for stmt in node.body[1:]:
                    if (isinstance(stmt, ast.Expr)
                            and isinstance(stmt.value, ast.Constant)
                            and isinstance(stmt.value.value, str)):
                        offenders.append("%s:%d %s 里有一句孤立字符串"
                                         % (path.name, stmt.lineno, node.name))
        self.assertEqual(offenders, [],
                         "这些位置有孤立字符串——大概率是某个 class/def 头被吃掉了，"
                         "它的方法并进了上一个类（项数不变，所有计数判据都发现不了）：%r"
                         % (offenders[:5],))

    def test_known_misplaced_review_tests_do_not_grow(self):
        """`TraceSignalTests` 里混着 10 个 `review_program --all` 的用例——记账，且不许变多。

        ## 这是什么

        1.125.0 拆分时「按类整段搬」，可 `review_program` 的批量用例当初就写在
        trace 类的中间，于是搬完还是混着的：`python evals/test_review.py -k TraceSignal`
        会跑到十个跟 trace 无关的用例。

        ## 为什么不修

        移动 200 行**没有任何行为收益**，而 1.131.0 刚栽过「插类时吃掉下一行类头」
        的坑（见 `test_no_orphan_docstring_in_class_or_function_body`）。为了「类名
        好看」去动 200 行，换来的风险比收益大。

        ## 那这条判据守什么

        守「不再变多」。`CliExitCodeTests` 里的 7 个是**故意的**（那一类就是跨脚本
        比退出码），所以只钉 `TraceSignalTests` 这一个数字。将来有人把 review 用例
        继续往 trace 类里塞，这条会红——那时要么搬走，要么在这里改数字并说明理由。
        """
        source = (self.ROOT / "evals" / "test_review.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        counts = {}
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            hits = 0
            for fn in node.body:
                if not isinstance(fn, ast.FunctionDef) or fn.name == "run_review":
                    continue
                body = ast.get_source_segment(source, fn) or ""
                if "run_review(" in body:
                    hits += 1
            if hits:
                counts[node.name] = hits
        self.assertEqual(counts, {"TraceSignalTests": 10, "CliExitCodeTests": 7},
                         "调用 run_review 的用例分布变了：%r。多出来的那些该放进"
                         "review 相关的类里，而不是继续堆在 TraceSignalTests" % (counts,))

    def test_every_split_module_can_run_on_its_own(self):
        """每个模块都要能 `python evals/test_xxx.py` 直接跑。

        ## 为什么这条比看起来重要

        `references/tools.md` 和 `scripts/README.md` 都写着「想只跑一块就直接跑那个分模块」。
        可**没有 `if __name__ == "__main__": unittest.main()` 的模块被直接执行时，Python
        什么都不做、退出码 0、一行输出都没有**——不是报错，是**静默假绿**。人看到终端
        没红就以为这块过了。

        这正是这个包反复踩的那类坑：**坏了不报错的东西**。所以文档里的这句承诺必须有
        判据守着，否则它只是又一句无法复现的保证。

        只做静态检查（不真跑）：真跑六遍要两分多钟，而这里要防的只是「入口那三行被删掉」。
        各模块能否真跑通由总入口的 1203 项覆盖——它们跑的就是同一批用例。
        """
        modules = sorted((self.ROOT / "evals").glob("test_*.py"))
        self.assertTrue(modules, "evals 下没有 test_*.py？")
        for path in modules:
            text = path.read_text(encoding="utf-8")
            with self.subTest(module=path.name):
                self.assertIn('if __name__ == "__main__":', text,
                              "%s 缺 `if __name__ == \"__main__\":`——直接跑它会静默退 0，"
                              "文档却写着「可单跑单模块」" % path.name)
                self.assertIn("unittest.main(", text,
                              "%s 的 `__main__` 里没调 unittest.main()" % path.name)


class TriggerCoverageTests(unittest.TestCase):
    """description 里列举的每个主题，评测集里都要有正例。

    ## 为什么这条必要

    `SKILL.md` 的 description 用「、」列了一串主题：「凡是三菱 PLC、MELSEC、FX3U、
    FX5U、FX5UC、iQ-F、iQ-R、Q 系列、GX Works2、…、上位机读值，优先加载本 skill」。

    1.125.0 数了一遍：**MELSEC / FX5UC / iQ-F / iQ-R / Q 系列 / 上位机 六个主题
    在 30 条评测里一条都没有**。评测 30/30 全过——因为它测的全是它自己覆盖到的那些。

    **这正是「30/30 通过」最容易骗人的地方**：分母是评测集，不是 description。
    description 承诺覆盖 iQ-R，可没有一条用例问 iQ-R，于是「iQ-R 触发不了」这种
    缺陷永远不会出现在结果里。

    ## 为什么判据从 description 里读主题，而不是在测试里列一份

    在测试里列一份就是又一份会漂的清单（这个包已经因此栽过三次）。这里直接解析
    description 那句枚举：**谁往 description 里加主题，就得同时加一条正例**，
    否则这条测试红。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 单字主题太容易误配（`Q` 会命中任何含 q 的句子），只认长度 ≥2 的候选。
    MIN_LEN = 2

    def _claimed_topics(self):
        desc = ""
        for line in (self.ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines():
            if line.startswith("description:"):
                desc = line
                break
        self.assertTrue(desc, "SKILL.md 里没找到 description 行")
        m = re.search(r"凡是(.+?)，优先加载", desc)
        self.assertIsNotNone(m, "description 的「凡是…，优先加载」枚举段没找到——改写了？")
        return [t.strip() for t in m.group(1).split("、") if t.strip()]

    @staticmethod
    def _candidates(token):
        """一个主题的候选写法：整串，以及按空格/斜杠切开的每一段。"""
        base = token.strip().lstrip(".").lower()
        out = {base}
        for part in re.split(r"[/\s]+", base):
            if part:
                out.add(part)
        return {c for c in out if len(c) >= TriggerCoverageTests.MIN_LEN}

    def test_every_claimed_topic_has_a_positive_case(self):
        cases = json.loads((self.ROOT / "evals" / "triggers.json").read_text(
            encoding="utf-8"))["cases"]
        positives = [c["prompt"].lower() for c in cases if c.get("should_trigger")]
        self.assertGreaterEqual(len(positives), 20, "正例太少，评测集是不是被删了？")

        uncovered = []
        for topic in self._claimed_topics():
            cands = self._candidates(topic)
            if not any(c in prompt for c in cands for prompt in positives):
                uncovered.append(topic)
        self.assertEqual(uncovered, [],
                         "description 声称覆盖、但评测集里没有正例的主题：%r" % (uncovered,))


class CompetitorNegativeTests(unittest.TestCase):
    """每个竞品品牌都得有一条负例，且每条竞品负例都得被粗筛判成「不相关」。

    ## 为什么负例不能只有「完全不相关」的那种

    1.125.0 的 7 条负例是 Excel、C 盘清理、TIA Portal、S7-200 这类。它们**离得太远**：
    Excel 那条连一个 description 关键词都不命中，测不出任何东西。真正的风险是
    **同品类竞品**——欧姆龙 NJ、基恩士 KV、汇川 H5U 的提问里，用的词和本 skill 的
    description 高度重叠（工程、系列、上位机、定位、模拟量）。

    实测（1.126.0 加规则前）：「欧姆龙 NJ 系列怎么建工程」得 2 分、
    「基恩士 KV-8000 怎么连上位机」得 2 分，都被判成相关。七个品牌里两个中招，
    而**评测集里一条这样的用例都没有**，所以 30/30 一路绿。

    ## 判据读的是 `run_evals.COMPETITOR_BRANDS`

    不在这里另列品牌清单：那个字典是规则的唯一数据源，测试直接读它。
    往规则里加品牌而不加负例，这条立刻红。
    """

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _cases():
        return json.loads((CompetitorNegativeTests.ROOT / "evals" / "triggers.json")
                          .read_text(encoding="utf-8"))["cases"]

    def test_every_competitor_brand_has_a_negative_case(self):
        negatives = [c["prompt"].lower() for c in self._cases() if not c["should_trigger"]]
        missing = []
        for brand, markers in run_evals.COMPETITOR_BRANDS.items():
            if not any(m in prompt for m in markers for prompt in negatives):
                missing.append(brand)
        self.assertEqual(missing, [],
                         "这些竞品品牌在评测集里没有负例：%r——粗筛最容易被它们骗到，"
                         "而缺了用例的盲区永远显示「全过」" % (missing,))

    def test_every_competitor_negative_is_judged_irrelevant(self):
        """竞品负例必须真的被判不相关——光加进评测集不算。

        只报**分数够、但没被规则拦住**的那些：分数本来就不够 2 分的竞品负例
        （如「台达 AS228T 的 CANopen 怎么配」得 0 分）不需要规则也过，把它们
        一起列出来只会稀释失败信息。**能定位的判据比只会报警的判据值钱。**
        """
        keys = run_evals.keys_of(run_evals.load_desc())
        bad = []
        for c in self._cases():
            if c["should_trigger"]:
                continue
            if not any(m in c["prompt"].lower() for m in run_evals.COMPETITOR_MARKERS):
                continue
            score, _ = run_evals.score(c["prompt"], keys)
            if score < run_evals.MIN_HITS or run_evals.brand_conflict(c["prompt"]):
                continue
            bad.append("%s（分=%d）" % (c["prompt"], score))
        self.assertEqual(bad, [], "这些竞品负例分够了却没被品牌规则拦住：%r" % (bad,))

    def test_brand_rule_does_not_kill_mitsubishi_positives(self):
        """品牌规则只能否掉「没提三菱」的提问，不许把正例一起否掉。

        `multi-plc-agent 能不能统一驱动三菱和西门子` 里有「西门子」，但问的是
        三菱侧的聚合器——它必须仍然是正例。规则写成「有竞品词就否」就会误杀它。
        """
        killed = [c["prompt"] for c in self._cases()
                  if c["should_trigger"] and run_evals.brand_conflict(c["prompt"])]
        self.assertEqual(killed, [], "品牌规则误杀了这些正例：%r" % (killed,))


class KnownCoarseLimitTests(unittest.TestCase):
    """把粗筛**已知测不了**的三类钉住，而不是假装它们不存在。

    ## 为什么钉「误判」而不是「通过」

    这几条现在就是会误判。钉住的价值是：**谁改进了判据，它们会红**，于是必须
    回头同步 `run_evals.py` docstring 里那段说明。不钉的话，改进之后说明变成谎话，
    而没有任何东西会发现。

    这和 `test_url_is_not_an_absolute_path`、`test_absolute_path_in_markdown_is_not_c3`
    是同一个手法：**故意钉一个「不报」**，让取舍留下痕迹。
    """

    ROOT = Path(__file__).resolve().parents[1]

    @classmethod
    def setUpClass(cls):
        cls.keys = run_evals.keys_of(run_evals.load_desc())

    def _relevant(self, prompt):
        score, _ = run_evals.score(prompt, self.keys)
        return score >= run_evals.MIN_HITS and not run_evals.brand_conflict(prompt), score

    def test_generic_question_is_a_known_false_positive(self):
        """「梯形图是什么」是泛问——粗筛没有「该不该接泛问题」这个维度。"""
        relevant, score = self._relevant("梯形图是什么")
        self.assertTrue(relevant, "「梯形图是什么」不再被判相关（分=%d）——判据改进了，"
                                 "请同步 run_evals.py docstring 的第 1 类说明" % score)

    def test_same_name_different_thing_is_a_known_false_positive(self):
        """「三菱电梯」的双字切分正好落在 description 的「三菱」上。"""
        relevant, score = self._relevant("三菱电梯维保怎么做")
        self.assertTrue(relevant, "「三菱电梯维保」不再被判相关（分=%d）——判据改进了，"
                                 "请同步 run_evals.py docstring 的第 2 类说明" % score)

    def test_rival_mention_with_mitsubishi_subject_stays_relevant(self):
        """第 3 类：提到台达、但问的是三菱——必须仍然相关。

        这条不是「已知误判」，是「已知正确」，和上面两条放在一起是为了说明
        品牌规则为什么写成 `有竞品词 且 无三菱词`，而不是 `有竞品词就否`。
        """
        relevant, score = self._relevant("三菱伺服 MR-J4 和 台达伺服 有什么区别")
        self.assertTrue(relevant, "提到台达但问三菱的提问被判不相关了（分=%d）" % score)


class PortFactTests(unittest.TestCase):
    """端口的「系列区分」不许被简化掉——这条事实错过一次，得有门禁看着。

    ## 为什么给它写测试

    2026-11-29 之前，`SKILL.md` 铁律 5、`pitfalls.md` 014、`communication.md` 的四场景表
    都写着「GX Works3 连仿真器/真机 → TCP 5007」。当天起 FX 模拟器实连才发现：**FX 是
    5562，5007 一个包都不接**。这条错在 iQ-R 上验过，所以看着像通用事实。

    改写后的风险是「下次有人嫌啰嗦，又把它压回一句 5007」。所以这里钉死：
    **讲端口的那几处必须同时出现 5007 与 5562**，且必须出现 `SD10084`（FX5 的真实口径是
    「去读这个寄存器」，不是一个数字）。

    这是**内容断言**，不是格式断言：它不判断句子写得好不好，只判断「FX 与 iQ 分开」这件事
    还在不在。
    """

    ROOT = Path(__file__).resolve().parents[1]

    def _read(self, rel):
        return (self.ROOT / rel).read_text(encoding="utf-8")

    def test_skill_port_rule_keeps_fx_and_iq_apart(self):
        """`SKILL.md` 的端口铁律必须同时给 5007（iQ）与 5562（FX）。"""
        text = self._read("SKILL.md")
        self.assertIn("5007", text)
        self.assertIn("5562", text, "SKILL.md 丢了「FX 不是 5007」这条——5007 只在 iQ 上成立")
        self.assertIn("SD10084", text, "SKILL.md 丢了 FX5 的取值口径（读 SD10084）")

    def test_communication_page_lists_every_series_port(self):
        """端口页必须给全四个数：iQ 的 5007、FX 仿真器的 5562、FX5-EIP 的 5554、FX5 的 SD10084。"""
        text = self._read("references/communication.md")
        for needle in ("5007", "5562", "5554", "SD10084"):
            self.assertIn(needle, text, "端口页缺 %s" % needle)

    def test_pitfalls_entry_does_not_say_5007_is_universal(self):
        """坑 014 不许再写成「GX Works3 连仿真器/真机走 5007」这种通用句。"""
        text = self._read("references/pitfalls.md")
        line = next((ln for ln in text.splitlines() if ln.startswith("014.")), "")
        self.assertTrue(line, "找不到 014 这条坑")
        self.assertIn("5562", line, "014 没提 FX 是 5562")
        self.assertNotIn("连仿真器/真机走 MELSOFT **5007**", line,
                         "014 又把 5007 写成通用事实了")


class ClaimDerivationTests(unittest.TestCase):
    """C4 里两个「数数」的函数，必须经得住它们各自踩过的坑。

    ## 为什么单测这两个函数，而不是只测端到端

    端到端（跑 `check(root)` 看有没有 C4）只能证明「现在对」。这两个函数的错法
    是**多算一两个**——而多算出来的数字，在真实包上恰好等于文档写的数字时，
    端到端就是绿的，错法永远暴露不出来。

    两个坑都是 1.127.0 写的时候实测数错、当场发现的：

    1. `_case_lists_len`：`tests/run_mutation.py` 的条目末尾有个「允许同时出现」
       字段 `("R04",)`，形状和条目开头一模一样，只数 `("Rxx"` 会把 **23 数成 25**。
    2. `_is_cli`：`cli_fail.py` 里有 `class JsonAwareParser(argparse.ArgumentParser)`，
       按「有没有 `ArgumentParser(`」判会把**17 数成 18**。
    """

    ROOT = Path(__file__).resolve().parents[1]

    def test_case_lists_len_ignores_allow_tuples(self):
        """条目末尾的 `("R04",)` 不是一条用例。

        **夹具必须让 allow 元组独占一行**——真实文件里它就是这样写的
        （`tests/run_mutation.py` 第 179 行）。写成行尾的 `c), ("R04",))` 就复现
        不出这个坑：正则要求行首是 `(`，行尾的根本匹配不上，测试会假绿。
        1.127.0 第一版夹具就写错了，变异验证当场没咬住。
        """
        import package_check as pkg
        src = (
            "CASES = [\n"
            '    ("R01", "第一条", GEN,\n'
            "     lambda t, c: (t, c),\n"
            '     ("R04",)),\n'
            '    ("R02", "第二条", GEN,\n'
            "     lambda t, c: (t, c), ()),\n"
            "]\n"
        )
        self.assertEqual(pkg._case_lists_len(src), 2,
                         "把 allow 字段也算成用例了——真实文件里 23 会数成 25")

    def test_case_lists_len_adds_both_lists(self):
        """`CASES` 和 `REAL_CASES` 两处都要数，少一处差 4。"""
        import package_check as pkg
        src = (
            "CASES = [\n"
            '    ("R01", "第一条", GEN, lambda t, c: (t, c), ()),\n'
            "]\n"
            "REAL_CASES = [\n"
            '    ("R02", "真实缺陷一", "a.gx3"),\n'
            '    ("R07", "真实缺陷二", "b.gx3"),\n'
            "]\n"
        )
        self.assertEqual(pkg._case_lists_len(src), 3,
                         "只数了 CASES，REAL_CASES 漏了")

    def test_case_lists_len_returns_zero_when_missing(self):
        """文件没了/格式变了返回 0——由调用方按「文档声明 ≠ 0」报红。"""
        import package_check as pkg
        self.assertEqual(pkg._case_lists_len(""), 0)

    def test_tuple_entries_counts_multiline_entries(self):
        """`run_judge_mutation.CASES` 的条目是**五元组、跨多行**，名字是中文。

        按 `("` 数会把原文里举的例子、注释里的形状也算进去。用 `ast` 数
        `Tuple`/`List` 的元素，一个元素就是一条。
        """
        import package_check as pkg
        src = (
            "CASES = (\n"
            "    (\n"
            '        "守卫被删",\n'
            '        "scripts/x.py",\n'
            '        "if not args.json:\\n"\n'
            '        "    return 4\\n",\n'
            '        "    return 4\\n",\n'
            '        "test_x.Y.test_z",\n'
            "    ),\n"
            "    (\n"
            '        "范围写错",\n'
            '        "references/pitfalls.md",\n'
            '        "（031–063）",\n'
            '        "（031–062）",\n'
            '        "test_a.B.test_c",\n'
            "    ),\n"
            ")\n"
        )
        self.assertEqual(pkg._tuple_entries(src, "CASES"), 2,
                         "多行条目被数错了——真实文件里 25 会数成别的数")

    def test_tuple_entries_returns_zero_on_syntax_error(self):
        """解析不了返回 0：下游按「文档声明 ≠ 0」报红，红得难看但红得对。"""
        import package_check as pkg
        self.assertEqual(pkg._tuple_entries("CASES = (\n", "CASES"), 0)
        self.assertEqual(pkg._tuple_entries("OTHER = (1, 2)\n", "CASES"), 0)

    def test_judge_mutation_count_matches_the_real_table(self):
        """推导值必须等于 `run_judge_mutation.CASES` 的真实长度。

        这是那个计数器的**自检**：`_tuple_entries` 数错时，文档里的
        「N 项判据变异」会跟着算错，而**两边一起错就永远不会红**。
        所以这里拿真模块的真长度对一次。
        """
        import package_check as pkg
        import run_judge_mutation
        text = (self.ROOT / "evals" / "run_judge_mutation.py").read_text(
            encoding="utf-8")
        real = len(run_judge_mutation.CASES)
        self.assertGreaterEqual(real, 20, "用例表只剩 %d 条——表被删了？" % real)
        self.assertEqual(pkg._tuple_entries(text, "CASES"), real,
                         "计数器数出来的条数与真实 CASES 长度不符")

    def test_is_cli_rejects_library_module(self):
        """`cli_fail.py` 定义了 `JsonAwareParser`，它不是 CLI。"""
        import package_check as pkg
        text = ("class JsonAwareParser(argparse.ArgumentParser):\n"
                "    json_mode = False\n")
        self.assertFalse(pkg._is_cli(text),
                         "把库模块当成 CLI 了——真实目录里 17 会数成 18")

    def test_is_cli_requires_both_marker_and_main(self):
        import package_check as pkg
        self.assertFalse(pkg._is_cli("add_version_argument(ap, 'x.py')\n"),
                         "没有 __main__，直接跑它什么都不做")
        self.assertFalse(pkg._is_cli('if __name__ == "__main__":\n    pass\n'),
                         "没挂 --version，不符合本包的统一契约")
        self.assertTrue(pkg._is_cli(
            "add_version_argument(ap, 'x.py')\n"
            'if __name__ == "__main__":\n    raise SystemExit(main())\n'))

    def test_has_json_flag_accepts_both_quote_styles(self):
        """`add_argument("--json", ...)` 与 `add_argument('--json', ...)` 都算。"""
        import package_check as pkg
        self.assertTrue(pkg._has_json_flag('ap.add_argument("--json", action="store_true")'))
        self.assertTrue(pkg._has_json_flag("ap.add_argument('--json', action='store_true')"))
        self.assertFalse(pkg._has_json_flag("# 这里提到 --json 但没有 add_argument"))


class GateCountClaimTests(unittest.TestCase):
    """「十一项自检」这个数字必须等于 `package_check` 真能发出的门禁 ID 个数。

    ## 为什么这条必须有

    `package_check.py` 的 docstring 写「发布前合规自检（十一项）」，PASS 消息写
    「PASS：十一项合规自检全部通过」，`SKILL.md`、`references/tools.md`、
    `references/ai-agent-governance.md`、`scripts/README.md` 也各写了一遍。
    **加第 12 项门禁时，这些地方没有一处会红**——它们只是字符串。

    `references/evidence-2026-11-27.md` 记过同类事故：`SKILL.md` 写「24 个码」、
    源码实际 25 个，**两份文档对不上而十项自检全绿**，因为 C4 只校验「回归/golden
    项数」。当时的结论是「写进文档的数字要么有检查守着、要么别写具体值」——
    这条测试就是把那句话落到「门禁项数」上。

    ## 为什么用扫描而不是列一份位置清单

    列清单就是又一份会漂的清单（这个包因写死清单栽过三次：`--json` 的 `CASES`、
    `SCRIPTS` 五元组、`test_every_cli_has_version_flag`）。这里改成：**凡是
    「N 项」旁边出现「自检 / 门禁 / package_check」的地方，N 都必须等于推导值**。
    新增一处声明，自动被覆盖。

    ## 推导口径

    数 `scripts/package_check.py` 里能发出的门禁 ID（`"id": "C数字"`），
    **排除 `C0`**——它是「没查成」（比如 `--zip` 路径打错），不是一项检查。
    `W11` 是提示级，ID 形如 `W`，天然不进这个集合。
    """

    ROOT = Path(__file__).resolve().parents[1]
    #: 历史记录不改写，里面的「十项自检」是当时的值。与 `package_check` 的
    #: `HISTORY_DOCS` 同口径——但这里不 import 它，避免测试依赖被测实现的常量
    #: （那样改错一处会同时改错两边，判据就失去独立性）。
    HISTORY = {
        "CHANGELOG.md",
        "references/evidence-ledger.md",
        "references/manual-index-notes.md",
        "references/evidence-2026-11-26.md",
        "references/evidence-2026-11-27.md",
        "references/evidence-2026-11-28.md",
        "references/evidence-undated.md",
    }
    CN_DIGITS = "零一二三四五六七八九"
    CLAIM = re.compile(r"([一二三四五六七八九十]{1,4})\s*项")

    @staticmethod
    def _cn_to_int(text):
        """把「十」「十一」「二十」这类写法换成整数；认不出返回 None。"""
        if not text:
            return None
        if text == "十":
            return 10
        if text.startswith("十"):
            tail = GateCountClaimTests.CN_DIGITS.find(text[1:2])
            return 10 + tail if tail > 0 else None
        if "十" in text:
            head, _, tail = text.partition("十")
            tens = GateCountClaimTests.CN_DIGITS.find(head)
            if tens <= 0:
                return None
            ones = GateCountClaimTests.CN_DIGITS.find(tail) if tail else 0
            return tens * 10 + (ones if ones > 0 else 0)
        value = GateCountClaimTests.CN_DIGITS.find(text)
        return value if value > 0 else None

    @classmethod
    def _int_to_cn(cls, n):
        """反向：11 → 十一。只支持 1–99，够用（门禁不可能上百）。"""
        if n <= 10:
            return cls.CN_DIGITS[n] if n < 10 else "十"
        tens, ones = divmod(n, 10)
        head = "" if tens == 1 else cls.CN_DIGITS[tens]
        return head + "十" + (cls.CN_DIGITS[ones] if ones else "")

    def _gate_count(self):
        text = (self.ROOT / "scripts" / "package_check.py").read_text(encoding="utf-8")
        ids = set(re.findall(r'"id":\s*"(C\d+)"', text))
        self.assertIn("C1", ids, "从 package_check.py 里一个门禁 ID 都没扫到——正则坏了？")
        return len(ids - {"C0"})

    def _scan_sites(self):
        """返回 [(文件, 行号, 中文数字)]：所有「N 项」挨着自检/门禁的声明。"""
        targets = [self.ROOT / "SKILL.md", self.ROOT / "scripts" / "package_check.py",
                   self.ROOT / "scripts" / "README.md"]
        targets += sorted((self.ROOT / "references").glob("*.md"))
        sites = []
        for path in targets:
            rel = path.relative_to(self.ROOT).as_posix()
            if rel in self.HISTORY:
                continue
            text = path.read_text(encoding="utf-8")
            for match in self.CLAIM.finditer(text):
                # 「前九项查格式」「后两项…」是**子集**描述，不是总数。实测踩过：
                # `references/tools.md` 写「十一项合规自检。前九项查格式（…）」，
                # 不分这一层就会把 9 报成漂移。
                if match.start() and text[match.start() - 1] in "前后":
                    continue
                # 前窗口取 40 字符：`SKILL.md` 的表格写法是
                # 「| 发布前合规自检 | `scripts/package_check.py`（十一项） |」，
                # 从「十一」往前数到 `package_check` 有 19 个字符，16 不够。
                around = text[max(0, match.start() - 40):match.end() + 10]
                if not any(word in around for word in ("自检", "门禁", "package_check")):
                    continue
                line_no = text.count("\n", 0, match.start()) + 1
                sites.append((rel, line_no, match.group(1)))
        return sites

    def test_scan_actually_sees_the_claims(self):
        """先证明扫描能看到东西——扫不到就「全绿」，那是最坏的一种绿。"""
        sites = self._scan_sites()
        # 1.152.16 从 5 收到**当时的实数 10**。先收到 8 试过，结果「把
        # `references/*.md` 整个从扫描范围里去掉」只掉 2 处、照样 8 ≥ 8 放过去——
        # **松一档就等于没守**。这种「会随文档变动」的数，要么精确到今天的值、
        # 要么别写；写个中间数只是自我安慰。
        #
        # 1.152.39 又踩了同一坑的另一半：文档里多写了四处「十一项自检」
        # （pitfalls 三条 + tools 一处），总数涨到 14，而门槛还是 10——
        # 于是「把 `references/*.md` 去掉」只掉 4 处、**14 − 4 = 10 仍然 ≥ 10**，
        # 判据变异当场报「没咬住」。**门槛不是一次设定就完事**：文档涨了，
        # 门槛也得跟着涨，否则它守的就不再是「范围没缩」，而是「范围别缩太多」。
        self.assertGreaterEqual(
            len(sites), 14,
            "只扫到 %d 处「N 项自检/门禁」声明，今天应是 14 处——扫描范围或"
            "正则退化了，此时 test_every_claim_matches_derived_count 会假绿" % len(sites))

    def test_every_claim_matches_derived_count(self):
        """每一处「N 项自检/门禁」的 N 都必须等于源码里真能发出的门禁个数。"""
        expected = self._gate_count()
        want = self._int_to_cn(expected)
        bad = []
        # 扫描数下限**不在这里**——`test_scan_actually_sees_the_claims` 已经守着。
        # 1.152.16 我在这条里又加了一遍，被自己抓到是重复守卫，已撤。
        for rel, line_no, cn in self._scan_sites():
            got = self._cn_to_int(cn)
            if got != expected:
                bad.append("%s:%d 写「%s项」（=%s），源码实际 %d 项（应为「%s」）"
                           % (rel, line_no, cn, got, expected, want))
        self.assertEqual(bad, [],
                         "门禁项数声明与源码不符——加/删门禁后忘了改这几处：\n  "
                         + "\n  ".join(bad))

    def test_the_pass_message_states_the_derived_count(self):
        """`PASS：…项合规自检全部通过` 这句人话里的数字也要对。

        它不在 `_scan_sites` 的覆盖里（「项」后面跟的是「合规自检」，会被
        `自检` 这个词命中，其实覆盖得到），单独再钉一次是因为**这是用户唯一会
        读到的那句话**——文档错是内部问题，这句错是当众报错。
        """
        expected = self._int_to_cn(self._gate_count())
        text = (self.ROOT / "scripts" / "package_check.py").read_text(encoding="utf-8")
        self.assertIn("PASS：%s项合规自检全部通过" % expected, text,
                      "PASS 消息里的门禁项数不是「%s」" % expected)


class SectionLimitClaimTests(unittest.TestCase):
    """文档里写的「单节超 N 字符即违规」必须等于 `package_check.SKILL_SECTION_LIMIT`。

    ## 为什么单写一条

    1.149.0 批量把回归项数 `1200` 改成 `1202` 时，**顺手把 `≤12000 字符` 改成了
    `≤12020 字符`**——两处（`scripts/README.md`、`references/tools.md`）。改完：
    回归全绿、十一项自检 PASS、判据变异全过。**没有任何东西会红**，因为
    `package_check` 判的是常量，文档里那串只是字符串。

    这正是 `GateCountClaimTests` 记过的那句话的另一半：「写进文档的数字要么有检查
    守着、要么别写具体值」。门禁项数守住了，**门禁自己的阈值没人守**。

    ## 能力边界

    只查「`单节` 后面 6 个字符内出现的 `N 字符`」这一种写法（`单节超 12000 字符`、
    `单节体量（≤12000 字符）` 都命中）。文档里别的 `N 字符`（`316 字符` 的举例、
    `6 字符` 的截断说明）**故意不查**——它们不是在引常量。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 至少两处（README 与 tools.md 各一处）。少于此数说明扫描失效了。
    MIN_HITS = 2

    #: `单节` … `N 字符`：中间允许「超」「体量（≤」这类几个字。
    #:
    #: 数字要收**千分位逗号**：`pitfalls.md` 写的是 `单节 ≤ 12,000 字符`，第一版正则
    #: `(\d+) 字符` 在那里只匹配到 `000`，判据当场报「上限不是 12000（pitfalls.md, 0）」。
    #: 是判据写得窄，不是文档错——**报错里的 0 就是线索**。
    PATTERN = re.compile(r"单节.{0,8}?(\d[\d,]*) 字符")

    @staticmethod
    def _module():
        script = Path(__file__).resolve().parents[1] / "scripts" / "package_check.py"
        spec = importlib.util.spec_from_file_location("package_check_limit_under_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _hits(self):
        out = []
        for path in living_docs(self.ROOT):
            for match in self.PATTERN.finditer(path.read_text(encoding="utf-8")):
                out.append((path.name, int(match.group(1).replace(",", ""))))
        return out

    def test_documented_section_limit_matches_the_constant(self):
        limit = self._module().SKILL_SECTION_LIMIT
        hits = self._hits()
        self.assertGreaterEqual(len(hits), self.MIN_HITS,
                                "只扫到 %d 处「单节…字符」——先看正则是不是失效了"
                                % len(hits))
        wrong = [(name, value) for name, value in hits if value != limit]
        self.assertEqual(wrong, [],
                         "这些地方写的单节上限不是 %d（代码里的 SKILL_SECTION_LIMIT）：%r"
                         % (limit, wrong))


class ReferenceReachabilityTests(unittest.TestCase):
    """`references/` 下每个活文档，**SKILL.md 必须直接点名**（1 跳可达）。

    ## 为什么「1 跳」而不是「能走到就行」

    2026-11-29 数了一遍入链：24 个活文档没有一个孤立，但有 3 个要 **2 跳**才到得了
    ——`error-codes.md`（只能从 `manual-library.md` / `special-devices.md` /
    `task-routing.md` 进）、`manual-library.md`、`manual-index-notes.md`。

    2 跳不是「文档写错了」，是**入口没写**：agent 读 `SKILL.md` 时看到的是一张
    「什么问题看哪个文件」的表，表里没有那一行，它就不知道那份文档存在——除非它先
    打开另一个参考页。而参考页是**按需**打开的，不是通读的。

    `error-codes.md` 尤其典型：114 行、21 个错误码带原文摘要，**用户报错时最需要的那份**，
    却不在入口表里。这一轮补了 6 行（错误码、软元件范围、锁存范围、指令操作数、手册库
    两份），并加这条判据锁住。

    ## 能力边界

    只查「SKILL.md 里出现过这个文件名」。**不查它出现在哪一行、上下文对不对**——
    「提到了但归类错了」这条判据看不出来，那要靠人读那张表。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 今天 22 个（`references/*.md` 去掉 `evidence-*`）。少于此数说明 glob 失效了。
    #: 别和 `living_docs()` 的 24 混：那个还含 `SKILL.md` 和 `scripts/README.md`。
    MIN_PAGES = 20

    def test_every_reference_page_is_named_in_skill_md(self):
        skill = (self.ROOT / "SKILL.md").read_text(encoding="utf-8")
        pages = sorted(p.name for p in (self.ROOT / "references").glob("*.md")
                       if not p.name.startswith("evidence-"))
        self.assertGreaterEqual(len(pages), self.MIN_PAGES,
                                "只找到 %d 个参考页——先看 glob 是不是失效了" % len(pages))
        missing = [name for name in pages if name not in skill]
        self.assertEqual(
            missing, [],
            "这些参考页 SKILL.md 一次都没点名（要 2 跳才到得了）：%r——"
            "在「按问题找答案」那张表里补一行，或在正文里给一条入链" % (missing,))


class DuplicateParagraphTests(unittest.TestCase):
    """两个活文档里**不许出现逐字相同的长段落**——那是「同一件事两个副本」。

    ## 为什么要管

    副本本身不致命，致命的是**改一处忘一处**。2026-11-29 抓到一处：
    `SM8050`～`SM8058` 那张「位 / 管哪些指针 / 位数」的三行表，在
    `interrupt-pointers.md` 与 `special-devices.md` 里**逐字相同**。

    这张表的结论是「粒度不对称，`I31` 没有单独的位」——一旦手册改版或有人补一行，
    两份就会给出不同答案，而**两处都读起来像原文**。已收敛到 `interrupt-pointers.md`
    一处，另一处留结论 + 指针。

    ## 判据形状

    把每个文档按空行切段，去掉所有空白后取 SHA-1，**同一个指纹出现在两个不同文件**
    就是副本。阈值 80 字：短句（「没查到不等于不存在」这类）重复是正常的，不判。

    `ALLOWED` 是显式白名单（`{指纹前 8 位: 理由}`），且另一条判据钉住「白名单里的
    指纹现在还得真存在」——免得哪天副本删了、豁免变成没人用的死规矩。

    ## 能力边界

    只认**逐字相同**。改了两个字的副本（「同一编号」「同一个编号」）抓不到——
    那种要靠人读，或者靠 `--variant-candidates` 那类名称层对齐。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 段落去空白后短于此长度不判（短句重复是正常的）。
    MIN_LEN = 80

    #: 今天扫描到的可判段落数下限。**防空转**：阈值写错或 glob 失效时，
    #: 「0 组重复、全过」看起来和「真的没有重复」一模一样。
    MIN_SCANNED = 200

    #: `{指纹前 8 位: 为什么允许它重复}`。今天为空——收敛之后一处都不剩。
    ALLOWED = {}

    def _living_docs(self):
        return living_docs(self.ROOT)

    def _paragraphs(self):
        """`[(指纹, {文件名}, 正文)]`：只收够长的段落。"""
        groups = {}
        for doc in self._living_docs():
            text = doc.read_text(encoding="utf-8")
            for para in re.split(r"\n\s*\n", text):
                clean = re.sub(r"\s+", "", para)
                if len(clean) < self.MIN_LEN:
                    continue
                digest = hashlib.sha1(clean.encode("utf-8")).hexdigest()
                entry = groups.setdefault(digest, {"names": set(), "text": clean})
                entry["names"].add(doc.name)
        return [(digest, entry["names"], entry["text"]) for digest, entry in groups.items()]

    def test_no_paragraph_is_duplicated_across_docs(self):
        paragraphs = self._paragraphs()
        self.assertGreaterEqual(
            len(paragraphs), self.MIN_SCANNED,
            "只扫到 %d 个可判段落（下限 %d）——先看阈值或 glob 是不是失效了，"
            "**不要直接下调下限**" % (len(paragraphs), self.MIN_SCANNED))
        dup = [(sorted(names), text[:80])
               for digest, names, text in paragraphs
               if len(names) > 1 and digest[:8] not in self.ALLOWED]
        self.assertEqual(
            dup, [],
            "这些段落逐字出现在多个文档里（副本会漂）：%r——"
            "收敛到一处，另一处留结论 + 指针；真要保留两份，加进 ALLOWED 并写清理由" % (dup,))

    def test_allowed_duplicates_are_still_duplicated(self):
        """白名单不能变成死规矩：每条豁免现在还得真有一份副本。"""
        seen = {digest[:8] for digest, names, _text in self._paragraphs() if len(names) > 1}
        stale = sorted(key for key in self.ALLOWED if key not in seen)
        self.assertEqual(stale, [],
                         "这些白名单条目已经不再重复了——副本删了就从 ALLOWED 里去掉：%r"
                         % (stale,))


class PitfallGroupTests(unittest.TestCase):
    """`pitfalls.md` 必须**按主题分节**，且分节标题上的编号范围要与实际条目一致。

    ## 为什么管

    1.150.0 记过账：76,303 字符 / 470 行，**最长节 74,063**——332 条全平铺在
    「四、通信 / 上位机 / 工具解析」一个 `##` 里，没有子分节。`## 目录` 只有四条，
    帮不上忙：**查一条只能 grep**。

    1.151.0 把它按主题切成 13 个 `###`（021–030 / 031–063 / … / 301–332），
    最长节 74,063 → **10,948**。切法是**纯插入**：条目正文一行没动、编号 001–332
    一个没少，只在每组的第一个条目前面加一行标题。

    ## 判据形状

    三条：

    1. 编号 001–N **连续、无缺、无重**（N ≥ 300，防空转）；
    2. 每个 `###` 标题末尾的 `（AAA–BBB）` 必须等于该组**实际**首尾条目号；
    3. 各组**首尾相接**，从 001 一路盖到 N，中间不空也不重叠。

    第 2 条是核心：**范围写在标题上，它就是一条可核的断言**。插条目时忘了改范围、
    或把一条挪进了别的组，都会红——否则范围只是装饰，比不写更坏（读者会信它）。

    ## 能力边界

    只查「编号落在哪一组」。**不查主题分得对不对**——「029 该不该放在四·1」这种
    判断机器做不了，只能人读。判据保证的是：**你按标题上的范围去找，一定找得到**。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 今天 337 条。少于此数说明正则失效了（不是「条目变少了」）。
    MIN_ITEMS = 300

    #: 组标题末尾的范围：`（021–030）`，破折号可能是 en dash 或连字符。
    RANGE_RE = re.compile(r"（(\d{3})[–\-](\d{3})）\s*$")

    #: 正文/目录里不带「行尾」约束的同一形状——导语的 `（001–333）`、目录的
    #: `（021–333）`。这两种写的都是**全表上界**，所以必须等于最后一条的编号。
    ANY_RANGE_RE = re.compile(r"（(\d{3})[–\-](\d{3})）")

    ITEM_RE = re.compile(r"^(\d{3})\.\s")

    def _lines(self):
        return (self.ROOT / "references" / "pitfalls.md").read_text(
            encoding="utf-8").splitlines()

    def _numbers(self):
        return [int(m.group(1)) for m in
                (self.ITEM_RE.match(line) for line in self._lines()) if m]

    def _groups(self):
        """`[(级别, 标题, 声明下界, 声明上界, [实际条目号])]`，按出现顺序。

        级别 2 是 `##`、级别 3 是 `###`。一/二/三节是 `##` 直挂条目，没有子分节，
        所以**不要求**它们写范围；`###` 组必须写——范围是这一层唯一的可核断言。
        """
        out = []
        for line in self._lines():
            if line.startswith("## ") or line.startswith("### "):
                level = 2 if line.startswith("## ") else 3
                title = line.lstrip("#").strip()
                m = self.RANGE_RE.search(title)
                lo = int(m.group(1)) if m else None
                hi = int(m.group(2)) if m else None
                out.append([level, title, lo, hi, []])
                continue
            m = self.ITEM_RE.match(line)
            if m and out:
                out[-1][4].append(int(m.group(1)))
        return [tuple(g) for g in out]

    def test_item_numbers_are_contiguous(self):
        nums = self._numbers()
        self.assertGreaterEqual(
            len(nums), self.MIN_ITEMS,
            "只扫到 %d 条踩坑（下限 %d）——先看正则是不是失效了，**不要下调下限**"
            % (len(nums), self.MIN_ITEMS))
        self.assertEqual(nums, list(range(1, len(nums) + 1)),
                         "编号不连续或有重复：%r" % (nums,))

    def test_group_ranges_match_their_items(self):
        bad = []
        groups = self._groups()
        # 今天 18 组（4 个 `##` + 13 个 `###` 子节 + 1 个容器）。少于此数说明
        # `_groups()` 没解析到标题——那时 `bad` 是空的，看着像「全都对上了」。
        self.assertGreaterEqual(len(groups), 12,
                                "只解析到 %d 组（今天 18 组）——标题解析失效了？"
                                % len(groups))
        for level, title, lo, hi, nums in groups:
            if level != 3:
                continue
            if lo is None or hi is None:
                bad.append((title, "标题末尾没有 `（AAA–BBB）` 范围"))
                continue
            if not nums:
                bad.append((title, "这一组一条都没有"))
                continue
            if (lo, hi) != (nums[0], nums[-1]):
                bad.append((title, "声明 %03d–%03d，实际 %03d–%03d"
                            % (lo, hi, nums[0], nums[-1])))
        self.assertEqual(bad, [],
                         "分节标题上的编号范围与实际条目对不上：%r——"
                         "范围是给读者的承诺，改了条目就得改范围" % (bad,))

    def test_every_stated_range_ends_at_the_last_item(self):
        """导语和目录里的 `（AAA–BBB）` 写的是**全表上界**，BBB 必须等于最后一条。

        这两处是「散文里的数字」：`###` 标题的范围由第 2 条判据守着，导语那句
        「节内编号连续（001–332）」和目录那条「（021–332）」没人守——**加一条踩坑，
        它们就悄悄过期**，而这正是本包反复栽的那类（文档数字无推导）。
        """
        last = self._numbers()[-1] if self._numbers() else 0
        self.assertGreater(last, 0, "一条踩坑都没扫到——先看正则是不是失效了")
        #: 合法区间有两种：某个节/组的真实首尾，或「从某条到最后一条」（导语与
        #: `## 四、` 那条目录项写的就是后者）。
        real = {(items[0], items[-1]) for *_rest, items in self._groups() if items}
        bad = []
        for line in self._lines():
            if line.startswith("#"):
                continue
            for lo, hi in self.ANY_RANGE_RE.findall(line):
                lo, hi = int(lo), int(hi)
                if (lo, hi) in real:
                    continue
                if hi == last and 1 <= lo <= last:
                    continue
                bad.append(line.strip()[:60])
                break
        self.assertEqual(bad, [],
                         "导语/目录里的范围上界不是 %03d：%r——加条目就要改这两处"
                         % (last, bad))

    def test_groups_tile_the_whole_list(self):
        groups = [g for g in self._groups() if g[4]]
        self.assertGreaterEqual(len([g for g in groups if g[0] == 3]), 10,
                                "只找到 %d 个带条目的 `###` 分节——分节被删了？"
                                % len([g for g in groups if g[0] == 3]))
        nums = self._numbers()
        expect = 1
        gaps = []
        for _level, title, _lo, _hi, items in groups:
            if items[0] != expect:
                gaps.append((title, "应从 %03d 开始，实际 %03d" % (expect, items[0])))
            expect = items[-1] + 1
        if expect != nums[-1] + 1:
            gaps.append(("<结尾>", "最后一组到 %03d，实际最后一条是 %03d"
                         % (expect - 1, nums[-1])))
        self.assertEqual(gaps, [],
                         "分节之间有缺口或重叠：%r——每组必须首尾相接盖住全部条目"
                         % (gaps,))


class LedgerIndexTests(unittest.TestCase):
    """台账主索引必须**覆盖**四卷的每一节——这是它的唯一职责。

    ## 为什么单写一条

    `evidence-ledger.md` 整页都是跨文件锚点（`evidence-2026-11-27.md#某节`），
    所以通用门禁里的「目录覆盖本文件各节」对它不生效（它没有自链接）。2026-11-29
    发现 `evidence-undated.md` 有 30 节、索引只链了 21 节——**9 节没有入口**，
    而门禁全绿：链接都能落地，只是没链全。

    这条测试补的就是那个洞：**索引的价值在「全」，不在「对」**。对而不全，
    读者按 §N 找不到那一节，只会以为台账里没有。
    """

    ROOT = Path(__file__).resolve().parents[1]
    VOLUMES = ("evidence-2026-11-26.md", "evidence-2026-11-27.md",
               "evidence-2026-11-28.md", "evidence-undated.md")

    def _toc_links(self):
        import package_check as pkg
        text = (self.ROOT / "references" / "evidence-ledger.md").read_text(encoding="utf-8")
        links = {}
        for target, anchor in pkg.MD_CROSS_ANCHOR_PATTERN.findall(text):
            links.setdefault(target, set()).add(anchor)
        return links

    def test_every_section_has_an_entry_in_the_index(self):
        """四卷的每个 `##` 节都要在索引里有一条链接。"""
        import package_check as pkg
        links = self._toc_links()
        missing = []
        for volume in self.VOLUMES:
            text = (self.ROOT / "references" / volume).read_text(encoding="utf-8")
            for level, title, anchor in pkg._heading_entries(text):
                if level != 2 or title == "目录":
                    continue
                if anchor not in links.get(volume, set()):
                    missing.append("%s :: %s" % (volume, title))
        self.assertEqual(missing, [], "索引漏了这些节：%r" % (missing[:5],))

    def test_section_count_in_prose_matches_reality(self):
        """导语里写的总节数必须等于四卷实际节数之和。"""
        import package_check as pkg
        total = 0
        for volume in self.VOLUMES:
            text = (self.ROOT / "references" / volume).read_text(encoding="utf-8")
            total += sum(1 for level, title, _ in pkg._heading_entries(text)
                         if level == 2 and title != "目录")
        ledger = (self.ROOT / "references" / "evidence-ledger.md").read_text(encoding="utf-8")
        self.assertIn("%d 节分四卷" % total, ledger,
                      "索引导语写的节数与实际（%d）不符" % total)


#: 中文数字 → 整数。只支持 1–999（台账最大 130），够用即可，不为通用性加复杂度。
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def chinese_number(text):
    """「一百二十七」→ 127。认不出来返回 `None`（调用方自己决定是跳过还是报错）。"""
    total = current = 0
    for char in text:
        if char in _CN_DIGITS:
            current = _CN_DIGITS[char]
        elif char == "十":
            total += 10 if current == 0 else current * 10
            current = 0
        elif char == "百":
            total += 100 if current == 0 else current * 100
            current = 0
        else:
            return None
    return total + current


class EvidenceNumberingTests(unittest.TestCase):
    """四卷的节号必须**全局唯一**，索引里指向的 `§N` 必须**真的存在**。

    ## 为什么要管

    `evidence-ledger.md` 的「已被推翻的结论」表用 `§十七` 这样的**纯文本**指路，
    不是 Markdown 链接，所以通用门禁的锚点检查**看不到它**。节号一旦重排或重号，
    表里那 10 个指向会静默指到别处或指空——而读者恰恰是照这张表判断
    「哪句话已经作废」的，**指错比不指更坏**：他会拿旧结论当现行口径。

    另外每条分卷标题上都写着「（N 节）」，这个 N 也是断言：加一节忘了改标题，
    读者按 N 去数会发现对不上，但没人会去数。这条替人数字。

    ## 判据形状

    1. 分卷标题里的 N == 该卷实际 `##` 节数（跳过围栏代码块——卷里贴的报告样例
       含有 `## 一、IO 分配表` 这类**被引用的**标题，数进去就会误判）；
    2. 130 个节号全局无重，且并集正好是 1..130 一段连续；
    3. 推翻表里每个 `§N` / `§A～§B` 都在该卷里找得到对应节。
    """

    ROOT = Path(__file__).resolve().parents[1]
    VOLUMES = LedgerIndexTests.VOLUMES
    HEADING_RE = re.compile(r"^## ([零一二三四五六七八九十百]+)、")
    TITLE_COUNT_RE = re.compile(r"（(\d+) 节）")
    POINTER_RE = re.compile(r"§([零一二三四五六七八九十百]+)(?:～§([零一二三四五六七八九十百]+))?")

    def _sections(self, volume):
        """返回 `[(节号, 标题)]`，**跳过围栏代码块**。"""
        out = []
        fenced = False
        for line in (self.ROOT / "references" / volume).read_text(
                encoding="utf-8").split("\n"):
            if line.startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            match = self.HEADING_RE.match(line)
            if match:
                out.append((chinese_number(match.group(1)), line))
        return out

    def test_volume_heading_count_matches_sections(self):
        """每卷标题上的「（N 节）」必须等于该卷实际节数。"""
        wrong = {}
        for volume in self.VOLUMES:
            title = (self.ROOT / "references" / volume).read_text(
                encoding="utf-8").split("\n", 1)[0]
            stated = self.TITLE_COUNT_RE.search(title)
            self.assertIsNotNone(stated, "%s 的标题里没写「（N 节）」" % volume)
            actual = len(self._sections(volume))
            if int(stated.group(1)) != actual:
                wrong[volume] = {"标题写": int(stated.group(1)), "实际": actual}
        self.assertEqual(wrong, {}, "分卷标题上的节数过期了：%r" % (wrong,))

    def test_section_numbers_are_unique_and_contiguous(self):
        """130 个节号全局无重，并集正好是 1..130。"""
        seen = {}
        for volume in self.VOLUMES:
            for number, line in self._sections(volume):
                seen.setdefault(number, []).append("%s :: %s" % (volume, line[:30]))
        duplicated = {k: v for k, v in seen.items() if len(v) > 1}
        self.assertEqual(duplicated, {}, "这些节号被用了不止一次：%r" % (duplicated,))
        numbers = sorted(seen)
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)),
                         "节号不是 1..%d 连续：缺 %r"
                         % (len(numbers),
                            [n for n in range(1, len(numbers) + 1) if n not in seen][:5]))

    def test_every_cited_section_exists(self):
        """推翻表里每个 `§N` 指向都真实存在（含 `§A～§B` 区间）。"""
        ledger = (self.ROOT / "references" / "evidence-ledger.md").read_text(
            encoding="utf-8")
        self.assertIn("## 已被推翻的结论", ledger, "推翻表不见了，这条判据失去目标")
        table = ledger.split("## 已被推翻的结论")[1].split("\n## ")[0]
        rows = [line for line in table.split("\n") if line.startswith("| `evidence")]
        self.assertGreaterEqual(len(rows), 3, "只解析到 %d 行推翻表" % len(rows))

        available = {volume: {n for n, _ in self._sections(volume)}
                     for volume in self.VOLUMES}
        dangling = []
        for row in rows:
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            source = re.match(r"`([^`]+)`", cells[0])
            self.assertIsNotNone(source, "推翻表第一列没有文件名：%r" % cells[0])
            volume = source.group(1)
            self.assertIn(volume, available, "推翻表指向了不存在的卷：%r" % volume)
            for match in self.POINTER_RE.finditer(cells[0] + " " + cells[2]):
                low = chinese_number(match.group(1))
                high = chinese_number(match.group(2)) if match.group(2) else low
                for number in range(low, high + 1):
                    if number not in available[volume]:
                        dangling.append("%s %s" % (volume, match.group(0)))
        self.assertEqual(dangling, [],
                         "推翻表指向了不存在的节：%r——节号改过而表没跟着改"
                         % (dangling,))

    #: 全包的 `§N` 引用。`§` 后面可能跟「一百零一」这种带 `零` 的写法，
    #: 字符类里漏掉 `零` 会**静默跳过** 101–109 这一整段（我的第一版扫描就这么漏的）。
    POINTER_RE_ALL = re.compile(r"§([零一二三四五六七八九十百]+)")

    #: 今天 182 处。少于此数说明扫描范围缩了（比如又有人把某卷排除掉）。
    #: **这个数是 `JudgeOwnCountTests` 守着的**——正文加一个 `§N` 而没改这里，回归会红。
    MIN_POINTERS = 100

    def _pointer_docs(self):
        """要扫的文档集：活文档 + 四卷 + 台账。**只写这一处**（守卫也用它）。"""
        docs = living_docs(self.ROOT)
        docs += [self.ROOT / "references" / volume for volume in self.VOLUMES]
        docs.append(self.ROOT / "references" / "evidence-ledger.md")
        return docs

    def _pointer_total(self):
        """全包 `§N` 的**出现次数**（不是不同节号数）。"""
        return sum(len(self.POINTER_RE_ALL.findall(path.read_text(encoding="utf-8")))
                   for path in self._pointer_docs())

    def test_every_section_pointer_resolves(self):
        """任何文档里写的 `§N`，都必须是一个**真实存在**的台账节号。

        ## 为什么要管

        全包的 `§N` 引用（今天的确切处数写在 `MIN_POINTERS` 的注释里，由
        `JudgeOwnCountTests` 守着，这里不再抄第二遍）绝大多数是自然语言引用，
        不是 Markdown 链接；推翻表那几行也是纯文本，只是它们另有
        `test_every_cited_section_exists` 单独核过指向。节号一旦重排，正文里这些引用
        **一个都不会红**——它们只是几个汉字。

        ## 能力边界（重要）

        这条只证明「这个编号**存在**」，**不证明它指向你想说的那一节**。
        `ai-agent-governance.md` 写「本页 §四」，指的是它自己的第四节，而台账里
        也有 §四——这条判据会放它过去。**「指对了没有」只能人读**，机器能守的
        只是「别指到不存在的地方」。
        """
        numbers = {number for volume in self.VOLUMES
                   for number, _ in self._sections(volume)}
        self.assertGreaterEqual(len(numbers), 100,
                                "只解析到 %d 个节号，扫描失效了" % len(numbers))
        dangling = []
        total = 0
        for path in self._pointer_docs():
            for match in self.POINTER_RE_ALL.finditer(path.read_text(encoding="utf-8")):
                total += 1
                if chinese_number(match.group(1)) not in numbers:
                    dangling.append("%s: %s" % (path.name, match.group(0)))
        self.assertGreaterEqual(total, self.MIN_POINTERS,
                                "只扫到 %d 处 §引用（下限 %d）——扫描范围缩了？"
                                % (total, self.MIN_POINTERS))
        self.assertEqual(dangling, [],
                         "这些 §引用指向了不存在的节：%r——节号改过，引用没跟着改"
                         % (sorted(set(dangling))[:5],))


class VerificationLayerTests(unittest.TestCase):
    """「第 N 层」这个说法必须有一处**完整定义**，而且没人能引用到定义之外。

    ## 为什么要管

    「已到第 6 层」「第 7 层只到实现」这种话，13 个文档里一共说了 60 多次。
    它们全都指向 `ai-agent-governance.md` 第二节那张 1–8 的编号阶梯——
    **而那张阶梯是这套说法唯一的定义处**。阶梯被删、被改条目、被截断，
    其余 60 处引用不会有一个变红，它们只是几个汉字。

    这和 1.152.5 管的 `§N` 是同一类问题：**自然语言引用没有锚点**。

    ## 能力边界

    只证明「有 1–8 这一串编号」和「没人引用 9 及以上」。**不证明每个引用
    用的是对的那一层**——`gx3-mcp` 到第 5 层、本包 DLL 通道到第 6 层，
    这两个数字对不对，只能读证据。
    """

    ROOT = Path(__file__).resolve().parents[1]
    LADDER_DOC = "ai-agent-governance.md"

    #: `第 N 层`，只认阿拉伯数字——中文「第七层」今天没有，加了再说。
    LAYER_RE = re.compile(r"第\s?(\d)\s?层")
    ITEM_RE = re.compile(r"^(\d)\. ", re.M)

    def _ladder(self):
        """返回阶梯里出现的层号列表（按出现顺序）。"""
        text = (self.ROOT / "references" / self.LADDER_DOC).read_text(encoding="utf-8")
        start = text.find("验证层从低到高")
        self.assertGreaterEqual(start, 0, "找不到「验证层从低到高」，阶梯被挪走了")
        block = text[start:start + 600]
        return [int(number) for number in self.ITEM_RE.findall(block)]

    def test_ladder_is_defined_once_with_eight_layers(self):
        """阶梯必须是 1..8 一串连续编号。"""
        layers = self._ladder()
        self.assertEqual(layers, list(range(1, 9)),
                         "验证层阶梯不是 1..8：%r——60 多处「第 N 层」都指着它" % (layers,))

    def test_no_doc_references_a_layer_outside_the_ladder(self):
        """任何文档里的「第 N 层」，N 都不能超过阶梯的层数。"""
        top = len(self._ladder())
        docs = living_docs(self.ROOT)
        docs += [self.ROOT / "references" / "evidence-ledger.md"]
        out_of_range = []
        total = 0
        for path in docs:
            for match in self.LAYER_RE.finditer(path.read_text(encoding="utf-8")):
                total += 1
                if int(match.group(1)) > top:
                    out_of_range.append("%s: %s" % (path.name, match.group(0)))
        self.assertGreaterEqual(total, 30,
                                "只扫到 %d 处「第 N 层」，扫描失效了" % total)
        self.assertEqual(out_of_range, [],
                         "这些引用超出了 %d 层的阶梯：%r" % (top, sorted(set(out_of_range))))


class FalseClaimTests(unittest.TestCase):
    """这些说法**已经被实测推翻**，不许再写进活文档。

    ## 为什么单列一张表

    1.152.6 之前的 `communication.md` 写着「MX Component 那两本是英文手册，本机手册库没有
    （**97 本全是中文版**）」。结论是对的（那两本确实不在），**理由错得离谱**：
    97 本里 13 本英文、11 本日文、3 本韩/德/意，中文只占七成（1.152.1 量过）。

    这类句子最坏的地方是**它自己带着「证据」**：读者看到「97 本全是中文版」这个前提，
    会以为「本机没法核对外文手册」是环境限制，而不是「这两本恰好没装」。
    一个错的前提会把正确结论也变成不可信的。

    1.152.7 又撞到同一形状的第二例：`pitfalls.md` 第 177 条还写着「全库 97 本手册里
    **只有 6 本**印了中断指针表」，而 1.114.0 起是 **8 本**——`evidence-ledger.md` 的
    「已被推翻的结论」表早就把「六张中断表」标成过期了，**但那条推翻只写进了台账，
    没传播到正文**。台账记着「这句已作废」不等于正文里那句消失了。

    ## 判据形状

    表里每条是 `(正则, 为什么不能这么说)`。命中即红，报错里带上原因和复核命令。
    **这张表只收「已经证伪且以后也不该出现」的句子**，不是「风格禁忌」——
    收进来的每一条都要能被一条命令或一次实测推翻。

    ## 能力边界

    只能守「写回原话」。**换个说法描述同一个错事实，这条抓不住**（比如把「只有 6 本」
    写成「六本手册」）——所以每加一条，都要顺手想一遍还有没有别的写法。
    """

    ROOT = Path(__file__).resolve().parents[1]

    FORBIDDEN = (
        (re.compile(r"全(是|都|为)中文"),
         "97 本里 13 本英文、11 本日文、3 本韩/德/意，中文 70/97（约七成）。"
         "复核：`manual_index.py --list --json` 看 language 列"),
        (re.compile(r"没有英文手册|一本英文(手册)?都没有"),
         "本机有 13 本英文手册（如 `IB0300478ENG-M`）。"
         "复核：`manual_index.py --search latch` 会命中英文手册"),
        (re.compile(r"只有 6 本|六张中断表|两本印了同一张"),
         "1.114.0 起是 8 本手册 / 8 种内容，没有两本逐字段相同。"
         "复核：`manual_index.py --interrupt` 抬头当场数"),
    )

    def test_no_doc_repeats_a_disproved_universal_claim(self):
        # 表被删空 = 判据空转。三条是 1.152.13 定下的，只会多不会少。
        self.assertGreaterEqual(len(self.FORBIDDEN), 3,
                                "`FORBIDDEN` 只剩 %d 条——删表不是修判据"
                                % len(self.FORBIDDEN))
        hits = []
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for pattern, why in self.FORBIDDEN:
                for match in pattern.finditer(text):
                    hits.append("%s: %r —— %s" % (path.name, match.group(0), why))
        self.assertEqual(hits, [],
                         "这些全称判断已被证伪，不要写回去：%r" % (hits,))


class FactConsistencyTests(unittest.TestCase):
    """正文里写死的计数，必须等于**从源码推出来的那个数**。

    ## 为什么要管（这条和 `FalseClaimTests` 差在哪）

    `FalseClaimTests` 靠句式：我想到「只有 6 本」这个写法，就守这一种写法。
    换个说法（「六本手册」）它就漏——**它守的是句子，不是事实**。

    这条换个方向：**先把数从源码里算出来，再去正文里抓所有提到这个事实的句子，
    把里面的数字抽出来比**。同一件事写成「26 条判据」「二十六条审查判据」都跑不掉。

    1.152.2 已经栽过一次同类：三处文档写「23 项判据变异」、源码实际 25 条，
    而自检全绿（`CLAIM_PATTERNS` 里根本没有这一类）。那次补的是 C4 的推导。
    这条管的是**没进 C4 的那几个数**——C4 只核对它认识的那几种说法。

    ## 判据形状

    表里每条是 `(名字, 抓数字的正则, 从源码推导的函数, 推导依据的一句话)`。
    正则的捕获组要能是阿拉伯数字或中文数字，统一用 `chinese_number()` 归一。

    ## 能力边界

    - 只收**能从源码/文件算出来**的事实。要靠跑手册库、跑工程的现场计数（如「97 本」
      「23 个工程」）不进这张表——它们随装机变化，钉死等于让判据依赖环境；
    - 只认句子里的**第一个**数字。写「从 23 涨到 26 条判据」这种沿革句会被判成 23，
      所以**沿革不要写进同一句**（或者写进 `CHANGELOG.md`，那里不算活文档）。
    """

    ROOT = Path(__file__).resolve().parents[1]

    NUMBER = r"([0-9]+|[零一二三四五六七八九十百]+)"

    @staticmethod
    def _rule_ids(root):
        """`review_program.py` 里出现过多少个不同的 `R编号`。"""
        text = (root / "scripts" / "review_program.py").read_text(encoding="utf-8")
        return len(set(re.findall(r'"(R\d{2})"', text)))

    @staticmethod
    def _cli_count(root):
        """`scripts/*.py` 里有多少个文件调了 `add_version_argument(`（不含提供者本身）。"""
        count = 0
        for path in sorted((root / "scripts").glob("*.py")):
            if path.name == "version_info.py":
                continue
            if "add_version_argument(" in path.read_text(encoding="utf-8"):
                count += 1
        return count

    @staticmethod
    def _instruction_kinds(root):
        """`library-instructions.md` 第一节「指令 → 工程」表的数据行数。"""
        text = (root / "references" / "library-instructions.md").read_text(
            encoding="utf-8")
        section = text.split("## 一、")[1].split("\n## ")[0]
        rows = 0
        for line in section.splitlines():
            if not line.startswith("|"):
                continue
            first = line.strip().strip("|").split("|")[0].strip()
            if not first or first.startswith("---") or first == "指令":
                continue
            rows += 1
        return rows

    @staticmethod
    def _error_codes(root):
        """`references/error-codes.md` **表格首列去重后**的条目数。

        三条口径都试过，只有这一条对得上 SKILL.md 的「21 个」：

        - 按行数 = 25：同一个码在「常见码」与「按主题分组」两处各出现一次
          （`33E1H` 就有两行）；
        - 按 `NNNNH` 精确匹配 = 20：`1821H～182CH` 是**一条覆盖 12 个码的区间**，
          尾部的 `～182CH` 让精确匹配漏掉它；
        - 按首列去重 = 21：区间算**一条**。

        「21 个常见码」里的「个」其实是「条」。这个差别写在这里，不写进
        SKILL.md——读者要的是「能查 21 条」，不是区间怎么数。
        """
        text = (root / "references" / "error-codes.md").read_text(encoding="utf-8")
        cells = re.findall(r"\|\s*`([0-9A-F]{4}H[^`]*)`", text)
        return len(set(cells))

    @staticmethod
    def _claims(root):
        """`evals/claims.json` 里 `claims` 数组的条目数。

        台账顶层是 `{schema, note, claims}`，**不是数组**——第一版按数组数，
        数出 3（schema/note/claims 三个键），当场报「3 != 64」。
        """
        data = json.loads((root / "evals" / "claims.json").read_text(encoding="utf-8"))
        return len(data["claims"])

    FACTS = (
        ("审查判据条数", r"(?:条\s*(?:审查)?判据|项\s*检查)", _rule_ids.__func__,
         "`scripts/review_program.py` 里的 `R编号` 个数"),
        ("挂了 --version 的 CLI 数", r"(?:个\s*CLI)", _cli_count.__func__,
         "`scripts/*.py` 里调了 `add_version_argument(` 的文件数"),
        # 1.152.14：`tools.md` 写「36 条」，台账实际 64 条——这个数一直在长，
        # 而没有任何判据看它。凡「条目会变、文档写死条数」的地方都是同一个洞。
        ("证据台账条数", r"条\s*「文档里的数字", _claims.__func__,
         "`evals/claims.json` 的条目数"),
        # 1.152.17：`task-routing.md` 写「32 种功能指令」，而 `library-instructions.md`
        # 自己的表里是 38 条——**同一个数在两处，一处对一处错**。
        ("功能指令种数", r"种\s*功能指令", _instruction_kinds.__func__,
         "`references/library-instructions.md` 第一节表格的数据行数"),
        # 1.152.36：`SKILL.md` 写「21 个常见码」，而没有任何判据看这个数——
        # 加一个码、删一个码都不会有人知道。**「会变的计数」都得有人守**。
        ("错误码条数", r"个\s*常见码", _error_codes.__func__,
         "`references/error-codes.md` 里 `NNNNH` 去重后的个数"),
    )

    def test_counts_in_prose_match_the_source(self):
        wrong = []
        empty = []
        total = 0
        for name, tail, derive, source in self.FACTS:
            expected = derive(self.ROOT)
            self.assertGreater(expected, 0, "%s 从源码推出来是 0——推导写错了" % name)
            pattern = re.compile(self.NUMBER + r"\s*" + tail)
            # **每条事实必须至少命中一次**。1.152.15 栽过：把 `special-devices.md` 的导语
            # 整段重写掉，那句「其中 15 条同时进了…」连同它的数一起消失了，
            # 这条判据**静默放行**——它守的东西没了，却仍然全绿。
            # 「声明被删掉」和「声明写错了」一样要人看一眼。
            hits_here = 0
            for path in living_docs(self.ROOT):
                text = path.read_text(encoding="utf-8")
                for match in pattern.finditer(text):
                    total += 1
                    hits_here += 1
                    # 「加第 26 项检查时请顺带想一下」——这是**序数**，说的是「第几条」，
                    # 不是「共几条」。`pitfalls.md` 第 127 条就是这种句子；不排除它，
                    # 等判据变成 27 条那天，这句历史陈述会被判成错。
                    prefix = text[max(0, match.start() - 2):match.start()]
                    if prefix.endswith("第") or prefix.endswith("第 "):
                        continue
                    raw = match.group(1)
                    stated = int(raw) if raw.isdigit() else chinese_number(raw)
                    # 「一条判据覆盖跳级/同级重复/交叉闭合」是**不定的「一」**，不是计数。
                    # 第一版没排除它，`gx3-and-tools.md` 当场误报「'一条判据' 应为 26」。
                    # 计数写成 1 本来就没有意义，跳过它不会漏掉真错。
                    if stated == 1:
                        continue
                    if stated != expected:
                        wrong.append("%s: %r 应为 %d（依据：%s）"
                                     % (path.name, match.group(0).strip(),
                                        expected, source))
            if hits_here == 0:
                empty.append("%s（正则 `%s`，依据：%s）" % (name, tail, source))
        self.assertGreaterEqual(total, 2,
                                "只扫到 %d 处计数——正则或活文档清单失效了" % total)
        self.assertEqual(empty, [],
                         "这些事实在活文档里一处都没命中——**守卫失去了目标**："
                         "要么那句话被删/改写了，要么正则过期了。删掉这条事实，"
                         "或把声明写回去，别让它空转：%r" % (empty,))
        self.assertEqual(wrong, [],
                         "这些计数和源码对不上：%r" % (wrong,))


class SuiteSizeTests(unittest.TestCase):
    """文档写的「合计 N 项回归」必须等于真实用例数。

    ## 为什么要管

    `1262` 这个数在**四处各写一份**（`SKILL.md`、`references/tools.md`、
    `references/gx3-and-tools.md`、`scripts/README.md`），而**没有任何判据看它**。
    1.152.33 给 `scan_library.py` 的通道降级补了 4 条用例，四处同时该变成 1266，
    却没有任何东西会红——这正是 1.152.14 那次「`tools.md` 写 36 条、台账实际 64 条」
    的同一个洞，只是对象从台账条目换成了测试总数。

    ## 判据形状

    用 `unittest.TestLoader().loadTestsFromModule()` 数**七个分模块**，不数总入口。
    总入口 `test_mitsubishi_mcp_cli.py` 把七个模块的类都 `import` 进了自己的
    命名空间，数它会得到两倍——1.152.33 那会儿是 1262 项，`discover` 报的
    `Ran 2524` 就是同一件事（2524 = 1262 × 2），所以这里显式列出七个模块名。
    这个「两倍」的说法由 `test_the_doubling_claim_stays_true` 守着。

    **只数不跑**：`countTestCases()` 不执行任何用例，代价是 import 七个模块
    （约 2 秒），不会把整套回归拖进门禁。

    ## 能力边界

    只认「N 项」紧跟着「回归 / 协议」的写法。`27 项变异测试`、`88 项判据变异`、
    `17 项 golden` 是别的计数，各有自己的判据，这里不管——**把它们一起管进来，
    改任何一个数都得同时改这条判据，反而更容易漏**。
    """

    ROOT = Path(__file__).resolve().parents[1]

    MODULES = (
        "test_claims",
        "test_cli_protocol",
        "test_manual_index",
        "test_open_interface",
        "test_package_check",
        "test_parsers",
        "test_review",
    )

    #: 四处声明的共同形状：「N 项」紧跟「回归」或「协议」（中间可能隔 `**`）。
    CLAIM_RE = re.compile(r"(\d+)\s*项\*{0,2}\s*(?:标准库回归|回归|协议)")

    @classmethod
    def setUpClass(cls):
        loader = unittest.TestLoader()
        total = 0
        for name in cls.MODULES:
            total += loader.loadTestsFromModule(
                importlib.import_module(name)).countTestCases()
        cls.total = total

    def test_stated_total_matches_the_loader(self):
        self.assertGreaterEqual(
            self.total, 1000,
            "只数到 %d 项用例——模块名写错了，或者用例被大删" % self.total)
        wrong = []
        sites = 0
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.CLAIM_RE.finditer(text):
                sites += 1
                if int(match.group(1)) != self.total:
                    wrong.append("%s: %r 应为 %d"
                                 % (path.name, match.group(0).strip(), self.total))
        self.assertGreaterEqual(
            sites, 3,
            "只扫到 %d 处总数声明（至少应 3 处）——写法变了，守卫失去目标" % sites)
        self.assertEqual(
            wrong, [],
            "文档里的用例总数对不上：%r——加/删用例时顺手改这四处，"
            "或者别写具体数" % (wrong,))

    def test_the_doubling_claim_stays_true(self):
        """「`Ran N tests` 正好是 M×2」——**两个数字必须同时改**。

        ## 这条是怎么来的

        `tools.md` 里写着「`discover` 会把同一批用例再收一遍——`Ran 2570 tests`
        正好是 `1311×2`」。2570 是 1285 项那年实测出来的，后来总数涨到 1311，
        有人把 `1311×2` 改了、`2570` 没改。于是**一句话里两个数互相印证，
        而它们是矛盾的**（2×1311 = 2622 ≠ 2570）。

        上面那条 `test_stated_total_matches_the_loader` 管不着它：它只认
        「N 项回归」的写法，管不到「Ran N tests」这种**推导式**。
        一个数字只要出现在「A = f(B)」的句子里，就必须有人替它算一遍——
        否则它比单独一个数字更危险，因为它看起来被校验过。

        ## 判据形状

        只认同一句里的 `Ran N tests` + `M×2`，且 `N` 必须等于 `2M`、
        `M` 必须等于真实用例数。扫不到就红：写法变了等于判据空转。
        """

        pattern = re.compile(r"Ran (\d+) tests.{0,40}?(\d+)\s*×\s*2")
        checked, problems = 0, []
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                checked += 1
                ran, base = int(match.group(1)), int(match.group(2))
                if ran != base * 2:
                    problems.append("%s: %r——2×%d = %d，不是 %d"
                                    % (path.name, match.group(0).strip(),
                                       base, base * 2, ran))
                elif base != self.total:
                    problems.append("%s: %r——真实用例数是 %d"
                                    % (path.name, match.group(0).strip(),
                                       self.total))
        self.assertGreaterEqual(
            checked, 1,
            "一处「Ran N tests … M×2」都没扫到——写法变了，这条判据已经空转")
        self.assertEqual(
            problems, [],
            "推导式里的数字对不上：%r——**两个数一起改**，别只改一个" % (problems,))


class ReviewRuleCoverageTests(unittest.TestCase):
    """`review_program.py` 的每个判据编号，都要在 `scripts/README.md` 里出现。

    ## 为什么要管

    `references/tools.md` 把逐码含义**明确委托**给了 README：

    > **26 项检查 `R01`–`R26`**，逐码含义、分区要求与闸门见 `scripts/README.md`。

    委托一旦成立，README 就是这 26 条的唯一说明书。**新加一条 `R27` 而不写说明，
    没有任何判据会红**——`tools.md` 那句「`R01`–`R26`」还会顺手把范围说错。
    这是 1.152.2 补 `--flag` 时的同一类（代码做了、文档不知道），只是对象从开关换成了判据。

    ## 判据形状

    扫 `review_program.py` 里出现的 `R编号`，逐个在 README 全文里找字符串。
    **只管「提没提过」，不管说明写得对不对**——那是人读的活。

    ## 能力边界

    - 只查 README。别的文档漏了不报（`tools.md` 本来就只该有范围，不该逐条列）；
    - 不查顺序、不查 `R01`–`R26` 这个范围写法（范围由 `FactConsistencyTests` 管数字）。
    """

    ROOT = Path(__file__).resolve().parents[1]
    ID_RE = re.compile(r'"(R\d{2})"')

    #: 今天 26 条。少于此数说明正则或源码结构变了（不是「判据变少了」）。
    MIN_RULES = 20

    def test_every_rule_id_is_named_in_the_readme(self):
        source = (self.ROOT / "scripts" / "review_program.py").read_text(encoding="utf-8")
        ids = sorted(set(self.ID_RE.findall(source)))
        self.assertGreaterEqual(len(ids), self.MIN_RULES,
                                "只扫到 %d 个判据编号——先看正则是不是失效了" % len(ids))
        readme = (self.ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        missing = [rule for rule in ids if rule not in readme]
        self.assertEqual(missing, [],
                         "这些判据在 `scripts/README.md` 里一个字都没有：%r——"
                         "`tools.md` 把逐码含义委托给了 README，漏一条就等于那条没说明"
                         % (missing,))


class InlineReferenceTests(unittest.TestCase):
    """正文里用反引号写出的**本包文件路径**，文件必须真的存在。

    ## 为什么要管

    全包正文里有一批 `` `references/xxx.md` `` / `` `evals/claims.json` `` /
    `` `README.md` `` 这样的行内引用，它们是**委托**：「这件事详见那份文件」。
    1.152.12 的教训是——委托写下去之后，被委托的那份的完整性就成了正确性的一部分，
    而**没有任何机制保证这条路径指得到**。

    已有两条判据都覆盖不到这里：

    - `ReferenceReachabilityTests` 只查 `SKILL.md` 那张入口表（Markdown 链接）；
    - `DocCommandTests` 只查 `python scripts/xxx.py …` 这类命令。

    一个字母打错（`error-codes.md` 写成 `error-code.md`），Markdown 不会报错、链接检查
    看不见（它不是链接）、读者点不动也搜不到——**这条就是补那个洞**。

    ## 覆盖范围（1.152.14 扩过）

    1.152.13 只认带前缀的 **`.md`**（86 处）；1.152.14 放宽到带前缀的**任何扩展名**
    （180 处：`.py` / `.json` / `.csv` / `.gx3` …），另加裸 `.md`（93 处）。
    放宽的动机很直接：`` `evals/claims.json` `` 打错一个字母和 `` `references/tools.md` ``
    打错一个字母，坏处完全一样，而当时只有后者被守。

    ## 能力边界

    只证明「这个文件存在」，**不证明里面真讲了那件事**。后者只能人读；
    但「指到空气」这一类，机器能全拦。

    **裸文件名只认 `.md`**：`Config.xml`、`GXW3Call.dll`、`_Project.txc` 这些是
    GX Works3 工程内部文件或用户机器上的东西，本包不该有——要求它们存在是错的。

    ## 处数只写一处

    1.152.13 之前这个 docstring 写「137 处」、`MIN_REFS` 注释写「166 处」（括号里拆成
    86 + 80），实测 179 处——**同一个类里两句话互相矛盾，而且两句都错**。
    现在确切处数只在 `MIN_REFS` 的注释里写一次，由 `JudgeOwnCountTests` 守着；
    别的地方要提就提「一批」，别再抄第二个数。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 带目录前缀的引用（`references/tools.md` / `scripts/README.md` / `evals/claims.json` …）。
    #:
    #: **只认 `references/` `scripts/` `tests/` `evals/` 四个前缀**，而且必须是完整路径。
    #: 试过放宽到「任何反引号里的 `x.ext`」，一次扫出 225 条「悬空」，全是误报：
    #: 版本号（`1.130L`）、函数名（`json.loads`）、手册页（`text/2B011.html`）、
    #: 用户机器上的 DLL（`GXW3Call.dll`）、GX Works3 工程内部文件（`_Project.txc`）——
    #: **它们都不该在本包里找到**。前缀是「这是本包的文件」的唯一可靠信号。
    PREFIXED_RE = re.compile(r"`((?:references|scripts|tests|evals)/[A-Za-z0-9_\-./]+\.[A-Za-z0-9]{1,6})`")

    #: 裸文件名（`pitfalls.md` / `SKILL.md` …）。**只认不含 `/` 的**——
    #: `evidence-2026-11-26/27/28.md` 是「三份文件」的缩写，不是路径。
    BARE_RE = re.compile(r"`([A-Za-z0-9_\-]+\.md)`")

    #: 明确**不属于本包**的文件名。`AGENTS.md` 是别家仓库的约定文件，
    #: 本包只是引用了那个约定，不该要求本地有它。
    EXTERNAL = {"AGENTS.md"}

    #: 今天 285 处（186 带前缀 + 99 裸名）。少于此数说明扫描失效或文档被大删。
    #: **这个数是 `JudgeOwnCountTests` 守着的**——文档改动后若它变了，回归会红并打印两边。
    MIN_REFS = 120

    def _refs(self):
        """`[(来源文件名, 引用原文)]`，带前缀的和裸名各算一条。

        **扫描只写这一处**：`JudgeOwnCountTests` 要拿它数处数，抄第二遍就等于
        让「判据数的」和「守卫数的」分成两份事实——那正是本类 docstring 里
        「两句话互相矛盾」那个错的成因。
        """
        out = []
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.PREFIXED_RE.finditer(text):
                out.append((path.name, match.group(1)))
            for match in self.BARE_RE.finditer(text):
                if match.group(1) not in self.EXTERNAL:
                    out.append((path.name, match.group(1)))
        return out

    def test_every_package_path_exists(self):
        search_dirs = [self.ROOT, self.ROOT / "references", self.ROOT / "scripts",
                       self.ROOT / "tests", self.ROOT / "evals"]
        missing = []
        refs = self._refs()
        for source, target in refs:
            if "/" in target:
                if not (self.ROOT / target).is_file():
                    missing.append("%s: %s" % (source, target))
            elif not any((directory / target).is_file() for directory in search_dirs):
                missing.append("%s: %s" % (source, target))
        self.assertGreaterEqual(len(refs), self.MIN_REFS,
                                "只扫到 %d 处行内 `.md` 引用——正则失效了？" % len(refs))
        self.assertEqual(missing, [],
                         "这些行内引用指向不存在的文件：%r" % (sorted(set(missing)),))


class DocCommandTests(unittest.TestCase):
    """文档里的 `python scripts/xxx.py …` 必须**真能跑**：脚本在、选项在。

    ## 为什么要有这一条

    全包 170 条命令行散在 `SKILL.md`、`references/*.md`、`scripts/README.md` 里。
    它们是**用户照着敲的东西**——写错一个选项名，用户拿到的是
    `unrecognized arguments`，然后会怀疑整个包。

    而这类漂移极其安静：改代码时把 `--probe-mcp` 改名成 `--probe`，或者删掉一个
    已经没人用的选项，**没有任何判据会响**——C2 查的是引用与锚点，不是命令行。

    ## 查什么、不查什么

    查：脚本文件在不在；命令里每个 `--flag` 是不是该脚本真有的选项。
    不查：参数值对不对（那要真跑，会读工程、连 MCP），也不查命令能不能成功退出。

    选项清单是**静态扫出来的**：`add_argument("--xxx")` + `add_version_argument`
    带来的 `--version` + `JsonAwareParser` 带来的 `--json` + 少数手写解析的开关。
    静态扫的代价是可能漏掉动态拼出来的选项名——目前 17 个脚本都没有那种写法，
    漏了会在这里报「未知选项」，届时补一条例外，不要放宽成「扫不到就不查」。

    ## `evidence-*.md` 与 `CHANGELOG.md` 不查

    那几份是**带日期的记录**，记的是「当时跑了什么」。今天把选项改名了，
    去改历史记录等于伪造记录。活着的是 `SKILL.md` / `references` 其余各页 /
    `scripts/README.md`，只查这些。

    `CHANGELOG.md` 同理，但**这条边界 1.150.0 真撞过一次**：写 1.150.0 小节时
    顺手写了一句「`python scripts/package_check.py --verbose` 会逐文件打出来」，
    而 `--verbose` **根本不存在**（那个脚本没有这个开关）。自检 PASS、回归全绿、
    判据变异全过——**没有任何东西会红**，因为 `CHANGELOG.md` 不在扫描范围里。
    是回头核这句话时才发现的，改成了复用 `living_docs` 的一行命令。

    量过：`CHANGELOG.md` 里 33 条命令行，其中 3 条是**故意写错的示范**
    （`xxx.py` 占位、`--bogus-flag` 演示「选项不存在要报错」）。所以「把
    `CHANGELOG.md` 加进扫描」技术上可行，**但不做**：历史条目的命令记录的是当时的
    事实，将来 flag 一改名，老条目就会假红，逼人去改历史。**代价是新条目的命令靠人核**
    ——这一条就是记着「人核也会漏」。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 命令行的下限。正则一坏就会「扫到 0 条、全部通过」——那比不查更坏。
    MIN_COMMANDS = 120

    #: 手写解析、`add_argument` 扫不到的开关（目前没有；留位置是为了别放宽判据）。
    EXTRA_FLAGS = {}

    @classmethod
    def _script_sources(cls):
        return {p.name: p.read_text(encoding="utf-8")
                for p in (cls.ROOT / "scripts").glob("*.py")}

    @classmethod
    def _flags_of(cls, name, source):
        flags = set(re.findall(r"""add_argument\(\s*["'](--?[\w-]+)""", source))
        flags |= {"--help", "-h"}
        if "add_version_argument" in source:
            flags.add("--version")
        if "JsonAwareParser" in source:
            flags.add("--json")
        flags |= set(re.findall(r"""["'](--[\w-]+)["']\s+in\s+(?:argv|sys\.argv)""",
                                source))
        flags |= cls.EXTRA_FLAGS.get(name, set())
        return flags

    @classmethod
    def _living_docs(cls):
        return living_docs(cls.ROOT)

    def _commands(self):
        """`(文档名, 整行, 脚本名, 该行的选项集合)`。"""
        pattern = re.compile(r"python(?:\s+-B)?\s+scripts/([\w.]+\.py)([^\n`|]*)")
        out = []
        for doc in self._living_docs():
            for line in doc.read_text(encoding="utf-8").splitlines():
                match = pattern.search(line)
                if not match:
                    continue
                rest = match.group(2).split("#")[0]
                used = set(re.findall(r"(?<!\S)(--?[a-zA-Z][\w-]*)", rest))
                out.append((doc.name, line.strip(), match.group(1), used))
        return out

    def test_every_documented_command_uses_a_real_script_and_flags(self):
        sources = self._script_sources()
        problems = []
        for doc, line, script, used in self._commands():
            if script not in sources:
                problems.append((doc, line[:70], "脚本不存在：%s" % script))
                continue
            unknown = sorted(used - self._flags_of(script, sources[script]))
            if unknown:
                problems.append((doc, line[:70], "未知选项：%r" % (unknown,)))
        self.assertEqual(problems, [],
                         "文档里的命令跑不起来——用户照着敲会报 unrecognized "
                         "arguments：%r" % (problems[:8],))

    def test_the_scanner_is_not_empty(self):
        """扫到的命令数必须够多。正则一坏就「0 条、全过」。"""
        commands = self._commands()
        self.assertGreaterEqual(
            len(commands), self.MIN_COMMANDS,
            "只扫到 %d 条命令（下限 %d）——要么文档结构变了，要么正则坏了；"
            "**不要直接下调下限**，先看是不是扫描本身失效了"
            % (len(commands), self.MIN_COMMANDS))

    def test_evidence_files_are_exempt_on_purpose(self):
        """豁免是有意的：`evidence-*.md` 是带日期的记录，改它等于伪造记录。"""
        evidence = sorted(p.name for p in (self.ROOT / "references").glob("evidence-*.md"))
        self.assertTrue(evidence, "一份 evidence-*.md 都没有——豁免清单该删了")
        living = {d.name for d in self._living_docs()}
        self.assertEqual(living & set(evidence), set(),
                         "带日期的记录不该进「活文档」清单")


class UndocumentedFlagTests(unittest.TestCase):
    """每个脚本的每个 `--flag` 都必须在活文档里**至少出现一次**。

    ## 为什么要管

    1.152.2 通读时发现：`gxw3_open_probe32.py --sim-method run` 已经实现了
    **唯一能读位设备**的通道（`DeviceReadOpen/Run/Close` 85/86/87），而全包文档
    **一个字都没提**——文档还写着「位设备读不了」。这不是笔误，是**代码做了、文档不知道**：
    读者按文档判断会得出「这条路是死路」，而它其实只是「没跑过」。

    同类一共 15 个（83 个不同开关名里；按「脚本 × 开关」数则是 136 处，18 个脚本）：

    - `diag_timeline.py` 的 `--no-header` / `--device-col` / `--value-col` /
      `--value-time-col`——**它们正是「列必须显式指定」那条契约的执行者**，
      契约写在文档里、执行它的开关却不在；
    - `gxw3_open_probe32.py` 的 `--writable` / `--sim-mode`；
    - `--filter`（gx3-read 交叉引用）、`--data`（换矩阵数据）、`--index`（换索引）、
      `--flat` / `--versions`（扫描输出）。

    ## 判据形状

    扫 `scripts/*.py` 的 `add_argument("--xxx"`，逐个在活文档全文里找字符串。
    只管「提没提过」，**不管上下文对不对**——那是人读的活。

    反向（文档里的开关必须真存在）由 `DocCommandTests` 守，两条合起来才是双向。

    ## 能力边界

    - 子命令（`gx3-read` 这类位置参数）不带 `--`，这条管不到；
    - `--help` 是 argparse 自带的，不扫；
    - 真需要「内部开关不写文档」时，加进 `ALLOWED` 并写清理由。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 今天 135 处。**这是「脚本 × 开关」的合计，不是不同名字数**（不同名字 82 个）——
    #: 同一个 `--json` 在 15 个脚本里都有，按名字数会漏掉「某个脚本漏挂了」这类错。
    #: 少于此数说明正则或 glob 失效了（不是「开关变少了」）。
    MIN_FLAGS = 100

    #: `{开关: 为什么不写进文档}`。今天为空——15 个全补上了。
    ALLOWED = {}

    FLAG_RE = re.compile(r'add_argument\(\s*["\'](--[a-z0-9\-]+)')

    def _flags(self):
        out = {}
        for path in sorted((self.ROOT / "scripts").glob("*.py")):
            found = set(self.FLAG_RE.findall(path.read_text(encoding="utf-8")))
            if found:
                out[path.name] = found
        return out

    def test_every_flag_appears_in_some_doc(self):
        flags = self._flags()
        total = sum(len(v) for v in flags.values())
        self.assertGreaterEqual(
            total, self.MIN_FLAGS,
            "只扫到 %d 个开关（下限 %d）——先看正则是不是失效了，**不要下调下限**"
            % (total, self.MIN_FLAGS))
        text = "\n".join(d.read_text(encoding="utf-8") for d in living_docs(self.ROOT))
        missing = {
            name: sorted(f for f in found if f not in text and f not in self.ALLOWED)
            for name, found in flags.items()
        }
        missing = {name: flags for name, flags in missing.items() if flags}
        self.assertEqual(
            missing, {},
            "这些开关一次都没在文档里出现过：%r——脚本里做得到、文档里查不到，"
            "等于没做；补进 `scripts/README.md` 的命令块（或在 ALLOWED 里写清为什么内部）"
            % (missing,))

    #: `choices=(...)` 的**取值**也必须写出来。只写一个取值等于没写——读者知道
    #: 「有这个开关」却不知道「还能填什么」，而 argparse 会在他填错时退 2。
    CHOICE_RE = re.compile(r"choices\s*=\s*[\(\[](.*?)[\)\]]", re.S)
    VALUE_RE = re.compile(r"""["']([^"']+)["']""")
    MIN_VALUES = 10

    def _choice_values(self):
        out = {}
        for path in sorted((self.ROOT / "scripts").glob("*.py")):
            found = set()
            for match in self.CHOICE_RE.finditer(path.read_text(encoding="utf-8")):
                found.update(self.VALUE_RE.findall(match.group(1)))
            if found:
                out[path.name] = found
        return out

    def test_every_choice_value_appears_in_some_doc(self):
        """`--sim-method {random,run,both}` 这种取值集合，每个值都要在文档里出现过。

        1.152.2 补开关时漏了取值：README 只写 `--sim-method both`，
        `random` / `run` 两个值一个都没提——**读者知道有这个开关，不知道能填什么**。
        这一类比「开关整个没提」更隐蔽：字符串 `--sim-method` 确实出现了。
        """
        values = self._choice_values()
        total = sum(len(v) for v in values.values())
        self.assertGreaterEqual(
            total, self.MIN_VALUES,
            "只扫到 %d 个 choices 取值（下限 %d）——正则或 glob 失效了？"
            % (total, self.MIN_VALUES))
        text = "\n".join(d.read_text(encoding="utf-8") for d in living_docs(self.ROOT))
        missing = {
            name: sorted(v for v in found if v not in text and v not in self.ALLOWED)
            for name, found in values.items()
        }
        missing = {name: vals for name, vals in missing.items() if vals}
        self.assertEqual(
            missing, {},
            "这些 choices 取值一次都没在文档里出现过：%r——把取值集合写出来"
            "（如 `--sim-method random|run|both`），不然读者只能靠 argparse 报错去猜"
            % (missing,))


class Py32HostTests(unittest.TestCase):
    """所有含同目录导入的 CLI 的 `sys.path` 顺序必须对，**找到 32 位解释器时还要真跑一次**。

    ## 这条判据是被一次真跑逼出来的

    1.150.0 曾把 32 位解释器收进包，第一次照着文档敲：

        <32位Python>/python.exe -B scripts/gxw3_open_probe32.py --file x.gx3

    → `ModuleNotFoundError: No module named 'cli_fail'`。

    不是路径写错，是**嵌入版 Python 带 `python313._pth`，跑脚本时不把脚本目录放进
    `sys.path`**——它只认 `._pth` 里那两行。而 1.118.0 给 7 个 CLI 补 `import cli_fail`
    时，这两个 32 位脚本的 `sys.path.insert` 排在 `import cli_fail` **之后**（藏在
    `except ImportError` 里），于是救不了。**这条命令从 1.118.0 起就没通过**——当时
    32 位解释器在包外，没人照文档敲过，所以没有任何东西会红。

    ## 两条判据，一条常开一条按需

    * **常开（静态）**：两个脚本里 `sys.path.insert(0, str(Path(__file__)...))` 必须出现在
      `import cli_fail` **之前**。这一条不需要 32 位解释器，任何机器上都跑——因为 1.150.0
      起**包里不带解释器**（约 18 MB，为一条可选链路把包撑大十倍不值）。只留运行时那条的话，
      发布包里它永远是 skipped，「没扫」和「扫过且没问题」在屏幕上长得一样。
    * **按需（运行时）**：找到 32 位解释器就真跑 `--help`——走到 argparse 就退出，
      **不加载 DLL、不打开工程**，但已经把 `cli_fail` / `version_info` / `plcopen_xml` /
      `ctypes` 整条导入链走完了，出问题的正是这条链；另核 `struct.calcsize("P") == 4`，
      确认它真是 32 位（64 位加载 PE32 是 `WinError 193`，那是另一类错）。

    ## 怎么给运行时那条判据找解释器

    依次看：`MITSUBISHI_PY32` 环境变量 → 包内 `tools/py32/python.exe`（老布局）→
    包外兄弟目录 `../tools/py32/python.exe`（现在的布局）。都找不到就 skip，
    **skip 不算通过，报告里能看见**。

    ## 能力边界

    **不验真工程**：`OpenProject` 要起 GX 引擎、要真 `.gx3`，那是 `evidence-*.md` 里的
    实测，不是回归能跑的。本类只保证「文档里那条命令至少能跑到 argparse」。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 所有含同目录导入的 CLI。嵌入版 Python 不把脚本目录放进 `sys.path`，
    #: 只守两个 32 位脚本会漏掉其余入口；这里按实际导入面收全。
    SCRIPTS = (
        "check_mitsubishi_tools.py",
        "cross_validate_channels.py",
        "gx3_container.py",
        "gxw3_export_all32.py",
        "gxw3_open_probe32.py",
        "ld_to_instructions.py",
        "mitsubishi_mcp_cli.py",
        "model_matrix.py",
        "read_project.py",
        "scan_instructions.py",
        "scan_library.py",
        "scan_projects.py",
    )

    #: 找 32 位解释器的地方，按优先级。包里**不带**它（1.150.0 定案）。
    HOST_CANDIDATES = (
        os.environ.get("MITSUBISHI_PY32", ""),
        str(Path(__file__).resolve().parents[1] / "tools" / "py32" / "python.exe"),
        str(Path(__file__).resolve().parents[2] / "tools" / "py32" / "python.exe"),
    )

    @classmethod
    def _host(cls):
        for candidate in cls.HOST_CANDIDATES:
            if candidate and Path(candidate).is_file():
                return Path(candidate)
        return None

    def test_sys_path_insert_precedes_sibling_imports(self):
        """`sys.path.insert` 必须排在同目录导入之前——否则嵌入版宿主一跑就崩。"""
        # 按行找语句，不按字符串找：注释与 docstring 里也可能出现这些词。
        # 接受两种既有写法：Path 版与 os.path 版；关键不是写法，而是顺序。
        import_lines = {"import cli_fail", "import version_info"}
        for name in self.SCRIPTS:
            with self.subTest(script=name):
                lines = (self.ROOT / "scripts" / name).read_text(
                    encoding="utf-8").splitlines()
                insert_at = next(
                    (i for i, line in enumerate(lines)
                     if line.strip().startswith("sys.path.insert(0,")), None)
                sibling_at = [i for i, line in enumerate(lines)
                              if line.strip().split("#", 1)[0].strip() in import_lines]
                self.assertIsNotNone(
                    insert_at, "%s 里没有 `sys.path.insert(0, ...)` 语句" % name)
                self.assertTrue(
                    sibling_at, "%s 里没有 `import cli_fail` / `import version_info`" % name)
                self.assertLess(
                    insert_at, min(sibling_at),
                    "%s：`sys.path.insert` 排在了同目录导入之后。嵌入版 Python"
                    "（带 `python313._pth`）不把脚本目录放进 `sys.path`，于是同目录的 "
                    "`cli_fail` / `version_info` 一个都 import 不到" % name)

    def test_documented_commands_reach_argparse(self):
        host = self._host()
        if host is None:
            self.skipTest("没找到 32 位 Python（包里不带）；设 MITSUBISHI_PY32，"
                          "或放到 ../tools/py32/python.exe 才会真跑")
        # 先核它是**真的** 32 位：`--help` 不加载 DLL，64 位宿主也能过，那就成了假绿。
        probe = subprocess.run(
            [str(host), "-c", "import struct;print(struct.calcsize('P'))"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        self.assertEqual(probe.returncode, 0, (probe.stdout + probe.stderr)[-400:])
        self.assertEqual(
            probe.stdout.strip(), "4",
            "%s 不是 32 位解释器——`GXW3Call.dll` 是 PE32，64 位宿主加载会 `WinError 193`。"
            "`--help` 不碰 DLL，所以它能过，但那证明不了这条链" % host)
        for name in self.SCRIPTS:
            with self.subTest(script=name):
                proc = subprocess.run(
                    [str(host), "-B", "scripts/" + name, "--help"], cwd=str(self.ROOT),
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=120,
                )
                self.assertEqual(
                    proc.returncode, 0,
                    "%s 在 32 位宿主下跑不起来——最可能是 `sys.path.insert` 排在了 "
                    "`import cli_fail` 之后（嵌入版 Python 不把脚本目录放进 `sys.path`）：\n%s"
                    % (name, (proc.stdout + proc.stderr)[-600:]))
                self.assertIn("usage:", proc.stdout, "%s --help 没打出 usage" % name)


class FileSizeClaimTests(unittest.TestCase):
    """文档里写的「N KB」，必须**各处一致**，而且离实际大小不远。

    ## 为什么要管

    1.152.17 通读 `task-routing.md` 时发现，同一份文件在两处有两个尺寸：

    - `SKILL.md`：「`references/evidence-ledger.md`（**主索引 26 KB**，按 §N 找卷）」
    - `task-routing.md`：「`evidence-ledger.md`（**主索引，约 20 KB**…）」

    实际 **28,429 字节 = 28 KB**。两处都错，而且**互相矛盾**。

    这个数不是装饰：它唯一的用途就是告诉 agent「这份很大，别整篇加载」。
    写成 20 KB 会让 agent 觉得「两千行，读就读了」——**低估体量正好害在它想防的那件事上**。

    ## 判据形状

    扫活文档里的每个 `N KB`，往前看 60 个字符找最近的反引号 `.md` 文件名；找到就记一笔
    `{文件: [(文档, 写的数)]}`。两条断言：

    1. 同一个文件在各处写的数必须**完全相同**（这抓的是「两处两个数」）；
    2. 那个数离实际大小不得超过 **±20%**（这抓的是「早就不止这么大了」）。

    ## 能力边界

    只认「反引号 `.md` 文件名 + 同一个句子里有 `N KB`」这一种写法。写「二十多 KB」
    「28 千字节」「不到三万字」都抓不到——**能抓的是最常见的写法，不是所有写法**。
    另外只比大小，不比「主索引」这类描述对不对。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `N KB`。`471 KB` 这种工程体积也在文档里，靠「前面 60 字内有 `.md`」筛掉。
    SIZE_RE = re.compile(r"(\d+)\s*KB")

    #: 往前看多远找文件名。`SKILL.md` 那处是「`references/evidence-ledger.md`（**主索引 26 KB**」，
    #: 文件名到数字有 12 个字符；60 够宽，又不会跨句捡到上一行的文件名。
    WINDOW = 60

    #: **必须允许目录前缀**。第一版只认裸名，于是 `SKILL.md` 里那处
    #: 「`references/evidence-ledger.md`（**主索引 26 KB**」**整个被跳过**，
    #: 判据只看到 `task-routing.md` 一处，「不一致」自然抓不到——
    #: 验红时两条都绿，才发现是扫描器坏了。捕获组只取基名。
    NAME_RE = re.compile(r"`(?:[A-Za-z0-9_\-]+/)*([A-Za-z0-9_\-]+\.md)`")

    #: 允许的偏差。28 KB 写成 26 KB 是 7%，放过；写成 20 KB 是 29%——**先设的 30%
    #: 刚好放过它**（28×0.30 = 8.4 > 8），验红时才发现容差太松。收到 20%。
    #: 「松一档等于没守」这话 1.152.16 刚记过一遍，这里又踩一次。
    TOLERANCE = 0.20

    def test_every_size_claim_is_consistent_and_plausible(self):
        claims = {}
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.SIZE_RE.finditer(text):
                window = text[max(0, match.start() - self.WINDOW):match.start()]
                names = self.NAME_RE.findall(window)
                if not names:
                    continue
                claims.setdefault(names[-1], []).append(
                    (path.name, int(match.group(1))))
        self.assertGreaterEqual(len(claims), 1,
                                "一处「文件名 + N KB」都没扫到——正则失效了？")
        problems = []
        for name, entries in sorted(claims.items()):
            stated = sorted({size for _, size in entries})
            if len(stated) > 1:
                problems.append("%s：各处写的尺寸不一致 %r（%s）"
                                % (name, stated,
                                   "，".join("%s 写 %d" % pair for pair in entries)))
                continue
            actual = round((self.ROOT / "references" / name).stat().st_size / 1024)
            stated_kb = stated[0]
            if abs(stated_kb - actual) > actual * self.TOLERANCE:
                problems.append("%s：写 %d KB，实际 %d KB（%s）"
                                % (name, stated_kb, actual, entries[0][0]))
        self.assertEqual(problems, [],
                         "尺寸声明对不上：%r——这个数是用来劝人「别整篇加载」的，"
                         "写小了正好害在它想防的那件事上" % (problems,))


class JudgeOwnCountTests(unittest.TestCase):
    """判据源码注释里写死的「今天 N」，必须等于**今天真数出来的那个数**。

    ## 为什么要管

    1.152.13 通读时抓到三处：

    - `InlineReferenceTests` 的 docstring 写「全包正文里有 **137 处**」，
      同一个类的 `MIN_REFS` 注释写「今天 166 处」（括号里拆成 86 + 80），
      而实测是 **179 处（86 + 93）**——**同一个类里两句话互相矛盾，而且两句都错**；
    - `MIN_POINTERS` 注释写「今天 180 处」，实测 **182**；
    - `test_every_section_pointer_resolves` 的 docstring 写「只有 10 处（推翻表）
      是链接化过的」，而推翻表只有 **5 行**。

    这三处都不影响任何断言，所以**回归全绿**。它们和 C4 是同一个洞——
    「文档写死的数 vs 源码实际」——只是这次「文档」换成了**判据自己的注释**：
    `living_docs()` 只收 `SKILL.md` / `scripts/README.md` / `references/*.md`，
    不含 `evals/`，所以 C4 和 `FactConsistencyTests` 都扫不到这里。

    ## 判据形状

    表里每条 `(名字, 抓注释原句的正则, 从今天的状态算出来的函数, 依据)`。
    正则的捕获组就是注释里写的数，全部按阿拉伯数字比对。

    **算的部分不另写一份**：`_refs()` / `_flags()` / `_pointer_total()` /
    `_rule_ids()` 都直接问对应的判据类自己。抄第二遍就等于让「判据数的」和
    「守卫数的」分成两份事实——而那正是本类要防的那个错。

    **正则必须唯一命中**：命中 0 次说明那句声明被改写或删掉了（守卫失去目标，
    不能静默放行）；命中多次说明同一句话抄了两份（那就又回到「改一处漏一处」）。

    ## 能力边界

    只守**这一张表里列出的**句子。别的地方再写死一个数，这条看不见——
    所以规矩是：**同一件事只在一处写确切数，别处提「一批」或指过去**。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 判据源码自己。守卫读的就是这份文件里的注释。
    SOURCE = Path(__file__).resolve()

    @staticmethod
    def _pages(root):
        """`references/*.md` 去掉 `evidence-*` 之后的份数。"""
        return len([p for p in (root / "references").glob("*.md")
                    if not p.name.startswith("evidence-")])

    @staticmethod
    def _pitfalls(root):
        """`pitfalls.md` 里 `001. ` 形状的条目数。"""
        lines = (root / "references" / "pitfalls.md").read_text(
            encoding="utf-8").splitlines()
        return sum(1 for line in lines if PitfallGroupTests.ITEM_RE.match(line))

    @staticmethod
    def _pointers(root):
        """全包 `§N` 的出现次数——问 `EvidenceNumberingTests` 自己。"""
        case = EvidenceNumberingTests("test_every_section_pointer_resolves")
        return case._pointer_total()

    @staticmethod
    def _rules(root):
        """`review_program.py` 里不同 `R编号` 的个数。"""
        return FactConsistencyTests._rule_ids(root)

    @staticmethod
    def _refs(root):
        """行内 `.md` 引用的三口径：`(合计, 带前缀, 裸名)`。"""
        case = InlineReferenceTests("test_every_package_path_exists")
        refs = case._refs()
        return (len(refs),
                sum(1 for _, target in refs if "/" in target),
                sum(1 for _, target in refs if "/" not in target))

    @staticmethod
    def _flags(root):
        """开关三口径：`(不同名字数, 脚本×开关处数, 有开关的脚本数)`。"""
        case = UndocumentedFlagTests("test_every_flag_appears_in_some_doc")
        found = case._flags()
        return (len(set().union(*found.values())),
                sum(len(v) for v in found.values()),
                len(found))

    FACTS = (
        ("参考页份数", r"今天 (\d+) 个（`references/\*\.md` 去掉 `evidence-\*`）",
         _pages.__func__, "`references/*.md` 去掉 `evidence-*`"),
        ("踩坑条目数", r"今天 (\d+) 条。少于此数说明正则失效了", _pitfalls.__func__,
         "`pitfalls.md` 里 `001. ` 形状的行数"),
        ("§引用处数", r"今天 (\d+) 处。少于此数说明扫描范围缩了", _pointers.__func__,
         "`_pointer_docs()` 那批文档里 `§N` 的出现次数"),
        ("审查判据条数", r"今天 (\d+) 条。少于此数说明正则或源码结构变了",
         _rules.__func__, "`scripts/review_program.py` 里的 `R编号` 个数"),
        ("行内引用三口径", r"今天 (\d+) 处（(\d+) 带前缀 \+ (\d+) 裸名）",
         _refs.__func__, "`InlineReferenceTests._refs()` 数出来的合计 / 前缀 / 裸名"),
        ("开关三口径",
         r"（(\d+) 个不同开关名里；按「脚本 × 开关」数则是 (\d+) 处，(\d+) 个脚本）",
         _flags.__func__, "`UndocumentedFlagTests._flags()` 的名字数 / 处数 / 脚本数"),
    )

    def test_stated_counts_match_today(self):
        text = self.SOURCE.read_text(encoding="utf-8")
        wrong = []
        for name, pattern, derive, source in self.FACTS:
            expected = derive(self.ROOT)
            expected = expected if isinstance(expected, tuple) else (expected,)
            matches = list(re.finditer(pattern, text))
            self.assertEqual(
                len(matches), 1,
                "%s：这句声明在判据源码里命中 %d 次（应为 1 次）——0 次是声明被改写或"
                "删掉了（守卫失去目标，不能静默放行），多次是同一句话抄了两份"
                % (name, len(matches)))
            stated = tuple(int(group) for group in matches[0].groups())
            if stated != expected:
                wrong.append("%s：注释写 %s，今天实际 %s（依据：%s）"
                             % (name, stated, expected, source))
        self.assertEqual(wrong, [],
                         "判据源码注释里写死的数与今天对不上：%r——"
                         "要么改注释，要么改扫描；**不要改成本判据不认的写法**"
                         % (wrong,))


class ProseHygieneTests(unittest.TestCase):
    """活文档的散文里不许出现四类**机械瑕疵**：半角标点混进中文、功能词叠字、
    括号内侧空格、标点前空格或重复标点。

    ## 为什么要管

    这些不是「文风偏好」，是**生成过程留下的指纹**：模型拼句子时把一个从句插进
    另一个从句中间，就会留下「而且而」；把半角逗号当分隔符用，就会留下「中文,中文」。
    它们不影响任何断言，所以**回归永远绿**——和 1.152.13 那批「判据自己的注释写错数」
    是同一个洞：没有判据的地方，错误就一直躺着。

    通读时的实测（`living_docs()` 全量 24 份，剥掉围栏代码块、行内代码替换成占位符
    `X` 之后）：四类规则**今天全 0**。也就是说这条判据今天不修任何东西，它守的是
    **下一次**——所以它必须能证明自己会红，见下面「正向对照」。

    ## 判据形状

    `RULES` 每条是 `(名字, 正则, 一个必然违规的样本, 一个必然合规的样本)`。

    四条断言：

    1. **每条规则都得咬住自己的坏样本，且放过好样本**——这是防空转的关键。
       只写「今天 0 条」的判据，正则写错成永不命中也是绿的；配上坏样本，
       正则一坏当场红。
    2. **代码里的不算**：行内代码与围栏代码块里的内容一律剥掉。文档里写
       `` `[a,b]` `` 是举语法例子，不是散文瑕疵。
    3. **正文里一条都不许有**。
    4. **括号必须配对**，按整篇数（不按行——中文段落换行会断开一对括号）。
    5. **剥除没把文档吃掉**：每篇剥完至少还剩原长的 30%。

    ## 能力边界

    只管这四类。查不出「句子太长」「术语前后不一致」「该用顿号用了逗号」这类
    需要读懂意思的问题——那些靠人读，判据只挡机械的那一层。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 围栏代码块。**必须整块剥掉**：里面是 Python / JSON / 梯形图指令表。
    FENCE_RE = re.compile(r"```.*?```", re.S)

    #: 行内代码。**替换成占位符而不是删掉**——这是踩过的坑：第一版直接删，
    #: `CHANGELOG.md` 里 `` `「` `` 这种被剥光，括号计数 2444 vs 2443 差一个，
    #: 误报「括号不配对」。占位符保留了「这里原来有个符号」的位置信息。
    #: **剥除与替换不是一回事，计数器类判据必须替换。**
    INLINE_RE = re.compile(r"`[^`\n]*`")

    #: `(名字, 正则, 坏样本, 好样本)`。坏样本要好样本的**最小改动**——
    #: 只差那一处瑕疵，才能证明「红是因为这一处」而不是别的原因。
    RULES = (
        ("中文里的半角标点",
         re.compile(r"[\u4e00-\u9fff][,;:!?](?=[\u4e00-\u9fff])"),
         "先把参数读出来,再判断", "先把参数读出来，再判断"),
        ("功能词叠字",
         re.compile(r"([的了是在和与就都也很把被对从向为])\1"),
         "这是最重的的问题", "这是最重要的问题"),
        ("括号内侧空格",
         re.compile(r"（[ \u3000]|[ \u3000]）"),
         "看手册（ 第 3 页）", "看手册（第 3 页）"),
        ("标点前的空格 / 重复标点",
         re.compile(r"[ \u3000]，|[，。；：]{2,}"),
         "先读参数 ，再判断", "先读参数，再判断"),
    )

    #: 至少扫到这么多篇。今天 24 篇（`living_docs()` 全量）。留 4 篇余量是给
    #: 将来合并页面用的；它的用途只是抓「清单空了 / 路径写错了」这种全盲，
    #: 不是抓「少了一页」——后者由别的判据管。
    MIN_DOCS = 20

    #: 剥完至少还剩原长的这个比例。今天最薄的一篇是 `project-index.md` **43.4%**
    #: （行内代码密集，`X` 占了大半）；`README.md` 53.1%、`open-interface.md` 58.5%。
    #: 30% 是「剥除没有吃掉整篇」的下限，不是精度要求。
    MIN_KEEP = 0.30

    @classmethod
    def body_of(cls, text):
        """剥掉围栏代码块、把行内代码换成 `X`。**只此一处**，四类规则共用。"""
        return cls.INLINE_RE.sub("X", cls.FENCE_RE.sub("\n", text))

    def _bodies(self):
        """`{文档名: 正文}`。"""
        out = {}
        for path in living_docs(self.ROOT):
            out[path.name] = self.body_of(path.read_text(encoding="utf-8"))
        return out

    def test_every_rule_catches_its_bad_sample(self):
        """正向对照：每条规则必须咬住坏样本、放过好样本。

        **没有这条，下面那条「今天 0 处」就是空转放行**——正则写错成永不命中，
        照样全绿。
        """
        for name, pattern, bad, good in self.RULES:
            with self.subTest(rule=name):
                self.assertGreaterEqual(
                    len(pattern.findall(bad)), 1,
                    "规则「%s」咬不住自己的坏样本 %r——正则失效了，"
                    "下面的「今天 0 处」等于没查" % (name, bad))
                self.assertEqual(
                    pattern.findall(good), [],
                    "规则「%s」把好样本 %r 也判成违规了——正则太宽" % (name, good))

    def test_rules_skip_code(self):
        """行内代码和围栏里的内容不算散文。

        举语法例子时写 `a,b` 是对的；把它判成「中文里的半角标点」就成了
        「判据逼人写错文档」。
        """
        inline = self.body_of("看 `中文,中文` 这种写法")
        fenced = self.body_of("```\n中文,中文\n```\n")
        for name, pattern, _, _ in self.RULES:
            with self.subTest(rule=name):
                self.assertEqual(pattern.findall(inline), [],
                                 "规则「%s」没跳过行内代码" % name)
                self.assertEqual(pattern.findall(fenced), [],
                                 "规则「%s」没跳过围栏代码块" % name)

    def test_no_rule_fires_in_living_docs(self):
        """活文档正文里，四类规则一条都不许命中。"""
        bodies = self._bodies()
        self.assertGreaterEqual(
            len(bodies), self.MIN_DOCS,
            "只扫到 %d 篇活文档（至少应 %d 篇）——`living_docs()` 空了或路径变了"
            % (len(bodies), self.MIN_DOCS))
        problems = []
        for name, pattern, _, _ in self.RULES:
            for doc, body in sorted(bodies.items()):
                for match in pattern.finditer(body):
                    problems.append(
                        "%s：%s —— …%s…"
                        % (doc, name,
                           body[max(0, match.start() - 20):match.end() + 20]
                           .replace("\n", "⏎")))
        self.assertEqual(problems[:20], [],
                         "散文里有 %d 处机械瑕疵：%r——这是生成过程留下的指纹，"
                         "改掉它，别把它加进白名单"
                         % (len(problems), problems[:20]))

    def test_brackets_balance_in_every_document(self):
        """整篇的 `（` 与 `）` 必须一样多。

        **按整篇数，不按行数**：中文段落一换行，一对括号就分在上下两行，
        按行数必然误报。
        """
        problems = []
        for doc, body in sorted(self._bodies().items()):
            left, right = body.count("（"), body.count("）")
            if left != right:
                problems.append("%s：`（` %d 个，`）` %d 个" % (doc, left, right))
        self.assertEqual(problems, [],
                         "括号不配对：%r——多半是写句子时插了一个从句忘了收尾"
                         % (problems,))

    def test_inline_code_spans_do_not_cross_lines(self):
        """行内代码必须在一行里收尾：每行的反引号个数是偶数。

        ## 为什么管这个

        1.152.34 我把 `` `gx3_container.with_width_prefix()` `` 折成两行写进
        `scan_instructions.py` 的生成器，页面照抄出两行：

        ```
        `A32` 的由 `gx3_container.
        with_width_prefix()` 补 `D`（`PLSY`→`DPLSY`…
        ```

        Markdown 的行内代码**不跨行**，于是上一行那个孤零零的反引号把下一行的
        `` ` `` 当成收尾，中间那段正文被整段吃进代码——`（` 就此消失，
        `test_brackets_balance_in_every_document` 报「`（` 14 个，`）` 15 个」。
        **真正错的不是括号，是上一行没收尾的反引号**；括号判据只是先撞上了。

        ## 能力边界

        只看 `body_of()` 剥完代码块之后的行——围栏（```）本身不参与计数。
        """
        problems = []
        for doc, body in sorted(self._bodies().items()):
            for no, line in enumerate(body.splitlines(), 1):
                if line.count("`") % 2:
                    problems.append("%s:%d %s" % (doc, no, line.strip()[:60]))
        self.assertEqual(
            problems, [],
            "行内代码跨行了（反引号奇数个）：%r——行内代码不跨行，"
            "下一个反引号会被当成收尾，中间正文整段被吃掉" % (problems[:6],))

    def test_strip_does_not_eat_the_document(self):
        """剥完还得剩东西。

        剥除正则写宽了（比如 `FENCE_RE` 少了个问号变成贪婪匹配），会把两个
        代码块之间的正文整段吞掉——那时上面三条断言全绿，因为它们扫的是一片空白。
        """
        problems = []
        for path in living_docs(self.ROOT):
            raw = path.read_text(encoding="utf-8")
            kept = len(self.body_of(raw))
            if not raw:
                problems.append("%s：空文件" % path.name)
            elif kept < len(raw) * self.MIN_KEEP:
                problems.append("%s：原文 %d 字符，剥完只剩 %d（%.1f%% < %.0f%%）"
                                % (path.name, len(raw), kept,
                                   100.0 * kept / len(raw), 100 * self.MIN_KEEP))
        self.assertEqual(problems, [],
                         "剥除把文档吃掉了：%r——这时上面几条「0 处」全是扫空白的假绿"
                         % (problems,))


class CwdIndependenceTests(unittest.TestCase):
    """测试源码里不许拿**当前工作目录**当路径根。

    ## 为什么要管

    1.152.19 从 `evals/` 目录跑 `python -m unittest test_package_check`，5 条
    `test_probe_*` 红了。查下去是 `_probe()` 里写了 `Path(".")`——探针按它找
    `./scripts/mitsubishi_mcp_cli.py`，从 `evals/` 跑时找不到，判 `W11`。
    全量回归从包根跑，所以**从来没暴露过**。

    更坏的是另外两条（`test_probe_garbage_stdout_is_warn_not_crash` /
    `test_probe_timeout_is_warn_not_crash`）：它们**期望** `W11`，从 `evals/`
    跑时 `W11` 来自「找不到 CLI」而不是「stdout 是垃圾」——**用例绿着，但测的
    是另一条分支**。依赖 cwd 的用例不会大声报错，它会在换目录时悄悄换掉被测对象。

    ## 判据形状

    用 `ast` 走一遍 `evals/*.py` 和 `tests/*.py`，找两类节点：

    - `Path(".")` / `Path("./")` / `Path("..")`（任何以 `Path` 结尾的调用）；
    - `os.getcwd()`。

    **用 `ast` 而不是正则**：正则会把 docstring 里「不许写 `Path(".")`」这句
    自己也抓进来——判据的说明文字里必须能提那个词，否则这条判据没法解释自己。

    ## 能力边界

    只管「把 cwd 当根」这一种写法。`open("x.txt")` 这种隐式相对路径抓不到——
    那需要连调用链一起分析，代价不值。**能抓的是最常见、也最容易写出来的那种。**
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 被当作「根」的常量：`.`、`./`、`..`、`../`。
    BAD_ROOTS = {".", "./", "..", "../"}

    def _offenders(self):
        """`[(相对路径:行号, 写法)]`。"""
        out = []
        for folder in ("evals", "tests"):
            for path in sorted((self.ROOT / folder).glob("*.py")):
                tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    name = getattr(node.func, "id", None) or getattr(
                        node.func, "attr", None)
                    if name == "getcwd":
                        out.append(("%s/%s:%d" % (folder, path.name, node.lineno),
                                    "os.getcwd()"))
                        continue
                    if not (name or "").endswith("Path"):
                        continue
                    args = node.args
                    if not args or not isinstance(args[0], ast.Constant):
                        continue
                    if args[0].value in self.BAD_ROOTS:
                        out.append(("%s/%s:%d" % (folder, path.name, node.lineno),
                                    'Path(%r)' % (args[0].value,)))
        return out

    def test_no_test_uses_working_directory_as_root(self):
        offenders = self._offenders()
        self.assertEqual(
            offenders, [],
            "测试源码把当前工作目录当路径根：%r——换个目录跑，它要么红（报「包坏了」），"
            "要么更坏：**绿着但测的是另一条分支**。改成 `Path(__file__).resolve()"
            ".parents[N]`" % (offenders,))


class MergedColumnFactTests(unittest.TestCase):
    """「`FX5U/ FX5UC` 是一列两型号」这组数，全包只许有**一个口径**。

    ## 为什么要管

    1.152.19 通读时把同一件事在四处的写法并排看，三个数对不上：

    | 位置 | 仅FX5U 脚注 | CH2 脚注 | 规模 |
    |---|---|---|---|
    | `manual-library.md` §6 | 54 行 | 134 行 | FX5 应用篇 1387 行里 188 行（14%） |
    | `manual-index-notes.md` | 54 行 | 134 行 | 188 行（14%，分母 1387） |
    | `pitfalls.md` #158 | **53 行** | 134 行 | **全库 1097 行里 188 行（17%）** |
    | `special-devices.md` §3 | — | — | **全库 188 行** |

    现场复算（`Catalog.devices()` 里 `shape == "fx5"` 最多的那本，即 FX5 应用篇）：
    **1387** 行 / 1357 行有型号列 / 仅FX5U 脚注 **54** 行 / CH2 脚注 **134** 行 /
    合并列勾了 `○` 且脚注只限一个 **188** 行；188 ÷ 1387 = 13.6% → **14%**。

    所以 `pitfalls.md` 三个数全错；`special-devices.md` 把范围写成「全库」也错——
    188 是**一本**手册里的行数，全库 5517 行（见 `manual-index-notes.md`）。
    错的根源是 `pitfalls.md` #162 自己记过的那件事：1097 是「53 张表每张多算一行
    表头」修完的数，**它是另一个口径，被搬来当了分母**。

    ## 判据形状

    两条，共用同一个 `_facts()`：

    1. `test_counts_derive_from_the_library`：真值必须能从手册现场算出来，
       且各口径自洽（`merged` 不能大于 `with_column`、百分比四舍五入对得上）。
    2. `test_every_statement_agrees`：每一处写这组数的句子都必须与真值一致，
       并且**「188 行」那句必须点明范围是 FX5 应用篇**——写成「全库」就是把
       一本手册的数冒充成全库。

    第二条同时要求每类写法**至少命中一次**（今天 188 行 4 处、脚注 3 处）：
    命不中说明句子被改写了，守卫失去目标，不能静默放行。

    ## 能力边界

    只守这一组数。别的事实族（回归项数、台账条数、尺寸）各有自己的判据。
    **没有通用的「同一件事写两处」检测器**——那需要判断两句话在讲同一件事，
    这里能做的是：每次通读发现一组，就给它钉一条。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 「188 行」这类规模声明的下限处数。今天 4 处（`manual-library.md` 两处、
    #: `pitfalls.md` 一处、`special-devices.md` 一处）。少于此数说明句子被改写。
    MIN_SCALE_SITES = 4

    #: 脚注行数声明的下限处数。今天各 3 处（`manual-library.md`、`manual-index-notes.md`、
    #: `pitfalls.md`）。
    MIN_FOOTNOTE_SITES = 3

    @staticmethod
    def _facts():
        """从手册现场算这组数；本机没装手册返回 `None`。

        **不按书号认手册**（书号会随版本变），按「`shape == "fx5"` 行最多」认——
        那是 FX5 应用篇的结构特征。
        """
        if not MANUAL_ROOT:
            return None
        best = None
        for cat in manual_index.catalogs():
            try:
                rows = cat.devices() or []
            finally:
                # 97 本手册各开一个 sqlite 连接；不关会刷一屏
                # `ResourceWarning: unclosed database`，把真正的失败信息淹掉。
                cat.close()
            if not rows:
                continue
            fx5 = [r for r in rows if r.get("shape") == "fx5"]
            if best is None or len(fx5) > best[0]:
                best = (len(fx5), rows, fx5)
        if not best or not best[0]:
            return None
        _, rows, fx5 = best

        def notes(row):
            return " ".join(str(v) for v in (row.get("notes") or {}).values())

        merged = [r for r in fx5
                  if r.get("support", {}).get("FX5U/ FX5UC") == "○"
                  and ("仅FX5U" in notes(r) or "FX5UC" in notes(r))]
        return {
            "total": len(rows),
            "with_column": len(fx5),
            "only_fx5u": sum(1 for r in fx5 if "仅FX5U" in notes(r)),
            "ch2": sum(1 for r in fx5 if "CH2" in notes(r)),
            "merged": len(merged),
            "pct": int(round(len(merged) * 100.0 / len(rows))),
        }

    def test_counts_derive_from_the_library(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreaterEqual(facts["total"], 1000, facts)
        self.assertLessEqual(facts["merged"], facts["with_column"], facts)
        self.assertLessEqual(facts["with_column"], facts["total"], facts)
        self.assertGreaterEqual(facts["merged"], 1,
                                "一行都没数到——表头或 `notes` 结构变了？%r" % (facts,))

    def test_every_statement_agrees(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        scale_re = re.compile(r"188 行")
        #: `」` 与 `（` 之间**允许换行**：`manual-library.md` 里「（134 行）」正好
        #: 在下一行开头，按行扫会漏掉一处（第一版就是这么漏的，下限当场报「只扫到 2 处」）。
        fx5u_re = re.compile(r"仅FX5U CPU模块支持。」\s*（(\d+) 行）")
        ch2_re = re.compile(r"CH2的软元件。」\s*（(\d+) 行）")
        #: 判断「这句话在讲什么范围」时的窗口。120 字够覆盖「FX5 应用篇 1387 行里
        #: 188 行（14%）」整句，又不会跨到下一段的另一件事上。
        WINDOW = 120
        problems = []
        scale_sites = fx5u_sites = ch2_sites = 0
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in scale_re.finditer(text):
                scale_sites += 1
                window = text[max(0, match.start() - WINDOW):match.end() + WINDOW]
                window = window.replace("\n", " ")
                if "全库" in window:
                    problems.append(
                        "%s：「188 行」附近写了「全库」——它是一本手册（FX5 应用篇"
                        " %d 行）里的行数" % (path.name, facts["total"]))
                if "FX5 应用篇" not in window:
                    problems.append(
                        "%s：「188 行」附近没点明范围（应写「FX5 应用篇 … 行里」）"
                        % path.name)
                after = text[match.end():match.end() + 30]
                for pct in re.findall(r"(\d+)%", after):
                    if int(pct) != facts["pct"]:
                        problems.append(
                            "%s：百分比写 %s%%，实际 %d%%（%d ÷ %d）"
                            % (path.name, pct, facts["pct"],
                               facts["merged"], facts["total"]))
            for match in fx5u_re.finditer(text):
                fx5u_sites += 1
                if int(match.group(1)) != facts["only_fx5u"]:
                    problems.append(
                        "%s：仅FX5U 脚注写 %s 行，实际 %d 行"
                        % (path.name, match.group(1), facts["only_fx5u"]))
            for match in ch2_re.finditer(text):
                ch2_sites += 1
                if int(match.group(1)) != facts["ch2"]:
                    problems.append(
                        "%s：CH2 脚注写 %s 行，实际 %d 行"
                        % (path.name, match.group(1), facts["ch2"]))
        self.assertGreaterEqual(
            scale_sites, self.MIN_SCALE_SITES,
            "只扫到 %d 处「188 行」（至少应 %d 处）——句子被改写了，守卫失去目标"
            % (scale_sites, self.MIN_SCALE_SITES))
        self.assertGreaterEqual(
            fx5u_sites, self.MIN_FOOTNOTE_SITES,
            "只扫到 %d 处「仅FX5U…」（N 行）声明（至少应 %d 处）"
            % (fx5u_sites, self.MIN_FOOTNOTE_SITES))
        self.assertGreaterEqual(
            ch2_sites, self.MIN_FOOTNOTE_SITES,
            "只扫到 %d 处「CH2…」（N 行）声明（至少应 %d 处）"
            % (ch2_sites, self.MIN_FOOTNOTE_SITES))
        self.assertEqual(problems, [],
                         "这组数在各处对不上：%r——**同一件事写两处就是两份事实**，"
                         "按手册现场算的那个为准" % (problems,))


class SnapshotClaimTests(unittest.TestCase):
    """写死的**当前体量**必须标明是「当时的快照」。

    ## 为什么要管

    1.152.20 扫百分比时顺手核了一条：`pitfalls.md` #240 写「`SKILL.md` 33,230 字符，
    其中一节占 66%（本地工具 21,992）」。现场数是 **14,987 字符**——那一节后来
    拆走了，这句话就从「记录」变成了**假话**，而且是现在时写的，读的人不会怀疑。

    `FileSizeClaimTests` 守的是 `N KB`，这里守的是 `N 字符`。同一个毛病换个单位。

    ## 为什么不钉死数字

    **钉死会逼着每版改断言**：文档一编辑体量就变，判据跟着红，最后一定有人把它
    放宽或删掉。所以守的是**形式**：这个数可以写，但同一段里必须有时间标记
    （`当时` / `1.1xx.0` / `快照`），读的人才知道它不是现状。

    `pitfalls.md` #242 早就是这个写法（「那组分布数字是**当时的快照，不要拿来对照
    现在**」）——这条判据把那个习惯变成硬约束。

    ## 能力边界

    只查**带文件名、单位是「字符」**的声明，且跳过上限类写法（`≤12000 字符`
    `超 12000 字符`）——那些是阈值不是测量值。写「三十多 KB」「一万五千字」抓不到。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `N 字符`。`12,000` 这种带千分位的要收。
    CHAR_RE = re.compile(r"(\d[\d,]*)\s*字符")

    #: 往前找文件名，和 `FileSizeClaimTests` 同一个窗口宽度。
    NAME_RE = FileSizeClaimTests.NAME_RE
    WINDOW = 60

    #: 上限/阈值类写法的前缀——它们不是「量出来的数」。
    LIMIT_PREFIX = ("≤", "≥", "<", ">", "不超过", "不少于", "最多", "至少",
                    "上限", "下限", "超")

    #: 时间标记。命中任一即认为「已标明是快照」。
    TIME_MARKERS = ("当时", "快照", "1.1", "1.0", "量过一次", "画线时")

    def test_size_claims_carry_a_time_marker(self):
        problems = []
        sites = 0
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.CHAR_RE.finditer(text):
                before = text[max(0, match.start() - self.WINDOW):match.start()]
                names = self.NAME_RE.findall(before)
                if not names:
                    continue
                if any(token in before[-12:] for token in self.LIMIT_PREFIX):
                    continue
                sites += 1
                # 同一段：从上一个空行到下一个空行。
                start = text.rfind("\n\n", 0, match.start())
                end = text.find("\n\n", match.end())
                para = text[start if start >= 0 else 0:
                            end if end >= 0 else len(text)]
                if not any(marker in para for marker in self.TIME_MARKERS):
                    problems.append(
                        "%s：「%s %s 字符」没标时间点——文档一改这个数就是假话"
                        % (path.name, names[-1], match.group(1)))
        self.assertGreaterEqual(sites, 1,
                                "一处「文件名 + N 字符」都没扫到——正则或写法变了？")
        self.assertEqual(problems, [],
                         "写死的体量没标成快照：%r——要么加「当时 / 1.1xx.0」，"
                         "要么别写具体数" % (problems,))


class ScriptInventoryTests(unittest.TestCase):
    """`scripts/` 里每个 `.py` 都必须在 `scripts/README.md` 里出现一次。

    ## 为什么要管

    1.152.22 扫「文档提到的脚本 vs 盘上的脚本」时发现三个模块**一次都没被提过**：

    - `cli_fail.py`——20 个脚本在用它的失败出口；
    - `param_db.py`——`review_program.py` 靠它把 `.w3pa` 的节点 ID 翻成 `NID_*` 名字；
    - `plcopen_xml.py`——3 个脚本靠它解 `ExportProjectXml`。

    三个都有完整 docstring、都在被 import，只是没进 README。**后果不是「少一段说明」，
    是「查的人不会知道它存在」**：`ls scripts/` 不是任何人查能力的第一动作，README 才是。
    而这三个恰好都是「不知道就会重写一遍」的东西——重写第二份实现，就是两份事实。

    ## 判据形状

    两条断言：

    1. 每个 `scripts/*.py` 的**基名**在本文件里出现过（不看路径前缀，README 里写成
       `cli_fail.py` 或 `scripts/cli_fail.py` 都算）；
    2. 本文件里写的 `scripts/xxx.py` 路径**必须真的存在**——防「删了脚本忘了删文档」。

    另加一条下限：至少 21 个脚本（今天 21 个）。少于此数说明 `glob` 没扫到东西，
    那第 1 条就变成「空集合全部满足」。

    ## 能力边界

    只管「提没提」，不管提得对不对（描述写错抓不到）。同名的 `evals/` / `tests/`
    脚本不在此列——它们由别的判据管。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 今天的脚本数。**少于此数说明扫描失效**（空集合会让第 1 条永远成立）。
    MIN_SCRIPTS = 21

    def _disk(self):
        return sorted(p.name for p in (self.ROOT / "scripts").glob("*.py"))

    def test_every_script_is_named_in_the_readme(self):
        readme = (self.ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        disk = self._disk()
        self.assertGreaterEqual(
            len(disk), self.MIN_SCRIPTS,
            "只扫到 %d 个脚本（至少应 %d 个）——`glob` 失效了？"
            % (len(disk), self.MIN_SCRIPTS))
        missing = [name for name in disk if name not in readme]
        self.assertEqual(
            missing, [],
            "这些脚本在 `scripts/README.md` 里一次都没出现：%r——**盘上有、文档里没有，"
            "等于它不存在**；查的人不会去 `ls scripts/`，只会重写一份" % (missing,))

    def test_no_documented_script_is_missing(self):
        readme = (self.ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        named = set(re.findall(r"scripts/([A-Za-z0-9_\-]+\.py)", readme))
        ghost = sorted(name for name in named
                       if not (self.ROOT / "scripts" / name).exists())
        self.assertEqual(ghost, [],
                         "README 里写了这些脚本，盘上没有：%r——删脚本时要一起改文档"
                         % (ghost,))


class InstalledVersionClaimTests(unittest.TestCase):
    """文档写的 GX Works3 / GX Works2 版本，必须等于**本机注册表里的那个**。

    ## 为什么要管

    六处文档写着「本机 GX Works3 `1.130L`」「GX Works2 `1.635M`」（`gx3-and-tools.md`、
    `learning-path.md`、`official-resources.md`、`open-interface.md`）。这些是**环境事实**——
    换一台机器装 1.135L，整包文档就同时在六处过期，而**没有任何检查会红**。
    C11 守的是「工具数 vs 实测」，环境版本这一半一直是空的。

    能核是因为三菱把版本写进了注册表：

    ```
    HKLM\\SOFTWARE\\WOW6432Node\\Mitsubishi\\SWnDN-GPPW3\\CurrentVersion
        MajorVersion = 1      MinorVersion = 130L      →  1.130L
    ```

    GX Works2 同一个结构（`SWnDN-GPPW2` → `1` + `635M` = `1.635M`）。

    ## 判据形状

    两层：

    1. **写了就得不一致**：对每个产品，从注册表拼出 `f"{MajorVersion}.{MinorVersion}"`，
       再扫「`本机` 之后 25 字内的 `1.xxxX` 版本串」逐条比对。
       **只认 `本机` 在前**：`pitfalls.md` 那句「1.085P 以下不兼容；本机 1.130L 正常」
       里两个版本相距 14 字，靠方向才能分开——`1.085P` 是「别人的老版本」，`1.130L` 才是本机。
    2. **没写也不行**：每个已装版本都必须在活文档里出现过。只查「写了但写错」不够——
       机器升到 1.135L、文档一个字没改，第 1 层一句都扫不到。

    没装软件 / 非 Windows 时 `skipTest`——不能因为别人的机器没装就变红。

    ## 能力边界

    只核**「L / M 版本号」**（`1.130L` 这种）。`1.130.04600` 这个 build 号**注册表里没有**，
    只能在「关于」对话框里看，所以它不在这条判据的射程内——**文档里写它就得自己担着**。
    这条判据只保证「换机器后，能被核的那部分一定会被发现不一致」。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 产品名 → 注册表里的产品键。
    PRODUCTS = (("GX Works3", "SWnDN-GPPW3"), ("GX Works2", "SWnDN-GPPW2"))

    #: 注册表路径模板。
    KEY = r"SOFTWARE\WOW6432Node\Mitsubishi\%s\CurrentVersion"

    #: 至少扫到这么多处版本声明。今天 3 处（`learning-path` 1、`official-resources` 1、
    #: `pitfalls` 1）。少于此数说明扫描失效。
    MIN_SITES = 3

    #: 「`本机` 之后多远内的版本」算本机声明。`本机实测：GX Works3 \`1.130L` 是 14 字。
    #: **只认 `本机` 在前**：`pitfalls.md` 那句「1.085P 以下不兼容；本机 1.130L 正常」
    #: 里两个版本相距 14 字，靠方向才能分开——1.085P 是「别人的老版本」，1.130L 才是本机。
    NEAR = 25

    #: 往前找产品名的窗口。
    BACK = 80

    @classmethod
    def _installed(cls):
        """`{产品名: "1.130L"}`；非 Windows 或读不到返回 `None`。"""
        try:
            import winreg
        except ImportError:
            return None
        out = {}
        for name, sub in cls.PRODUCTS:
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                     cls.KEY % sub)
            except OSError:
                continue
            try:
                major = winreg.QueryValueEx(key, "MajorVersion")[0]
                minor = winreg.QueryValueEx(key, "MinorVersion")[0]
            except OSError:
                continue
            finally:
                winreg.CloseKey(key)
            out[name] = "%s.%s" % (major, str(minor).strip())
        return out or None

    @classmethod
    def _claims(cls, text):
        """`[(产品名, 版本串)]`——只收**本机声明**，不收历史版本对照。"""
        out = []
        for mark in re.finditer(r"本机", text):
            tail = text[mark.end():mark.end() + cls.NEAR]
            version = re.search(r"1\.\d{3}[A-Z]", tail)
            if not version:
                continue
            # 产品名可能在「本机」**前面**（`pitfalls.md`「本机 1.130L」的上文是
            # 「老版本 GX Works3」），也可能在**后面**（`official-resources.md`
            # 「本机实测：GX Works3 `1.130L`」）。两头都找，取最近的那个。
            span = text[max(0, mark.start() - cls.BACK):mark.end() + version.start()]
            names = re.findall(r"GX Works[23]", span)
            if not names:
                continue
            out.append((names[-1], version.group(0)))
        return out

    def test_documented_versions_match_the_installed_ones(self):
        installed = self._installed()
        if installed is None:
            self.skipTest("本机没有 GX Works 的注册表项（非 Windows 或没装）")
        problems = []
        sites = 0
        whole = ""
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            whole += text
            for name, version in self._claims(text):
                sites += 1
                expected = installed.get(name)
                if expected is None:
                    continue
                if version != expected:
                    problems.append("%s：写 %s %s，本机注册表是 %s"
                                    % (path.name, name, version, expected))
        # 第二层：**每个已装版本都必须在文档里出现过**。只查「写了但写错」不够——
        # 机器升到 1.135L、文档一个字没改，那种情况上面那条一句都扫不到。
        for name, version in installed.items():
            if version not in whole:
                problems.append("%s：本机是 %s，活文档里一次都没出现——"
                                "软件升级后文档没跟" % (name, version))
        self.assertGreaterEqual(
            sites, self.MIN_SITES,
            "只扫到 %d 处本机版本声明（至少应 %d 处）——正则或写法变了，守卫失去目标"
            % (sites, self.MIN_SITES))
        self.assertEqual(problems, [],
                         "文档里的软件版本与本机不一致：%r——换机器后这几处会同时过期，"
                         "而没有任何别的东西会红" % (problems,))


class MethodCountDisciplineTests(unittest.TestCase):
    """说「302」必须带「类型库」口径，说「321」必须带「`Get-Member` / 32 位宿主」。

    ## 为什么要管

    `open-interface-catalog.md` 第一节和 `open-interface.md` 的引用块都写着同一条纪律：

    > 说「302」时必须说明是类型库口径；说「321」时必须带「GX Works3 1.130L +
    > 32 位宿主 `Get-Member`」。两个数字不能混用，也不能互相否证。

    **这条纪律没有任何判据守着**——它是散文写的规矩，而 `pitfalls.md` #243 早记过
    「规矩写下来了，只对写规矩那天生效」。1.152.24 一量，21 处引用里 2 处确实没带：

    - `task-routing.md`：「`byte[32]` 阻塞与 302 个方法签名看 `open-interface.md`」
    - `github-directions-2026-11-27.md`：「不把 `py-gxw3call` 的 302 个方法当 302 项
      已验证能力」——引用第三方 README 的数，没标「第三方口径、本包未复现」

    两处都不是笔误：**数字单独出现时，读者没法判断它和另一个数是什么关系**，
    于是「302 vs 321 到底哪个对」这个已经解决的问题会被重新问一遍。

    ## 判据形状

    扫每个 `302` / `321`，如果前后 30 字内有「方法」或「签名」，就认为它在讲方法数；
    这时**前后 80 字内必须有一个口径词**：

    | 数字 | 可接受的口径词 |
    |---|---|
    | `302` | `类型库` / `业务方法` / `口径` |
    | `321` | `Get-Member` / `32 位宿主` / `口径` |

    `321` 接受「32 位宿主」是因为那正是它的操作前提（64 位宿主里数不出来）——
    写「32 位宿主里实测 321 个 IDispatch 方法」已经足够定位口径，不必再逼人加 `Get-Member`。

    ## 能力边界

    只管「数字带没带口径」，不管数字本身对不对（302/321 的真值来自类型库与
    `Get-Member` 实测，本机没法复跑）。`pitfalls.md` 里「302.」这种**条目编号**
    不算——正则要求前后不是数字或点。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: 方法数。**前后不能是数字或小数点**，否则 `302.` 这种条目编号会被当成方法数。
    NUMBER_RE = re.compile(r"(?<![\d.])(302|321)(?![\d.])")

    #: 数字前后多远内出现「方法 / 签名」才算「在讲方法数」。
    TOPIC = 30

    #: 找口径词的窗口。
    WINDOW = 80

    #: 每个数字可接受的口径词。
    QUALIFIERS = {
        "302": ("类型库", "业务方法", "口径"),
        "321": ("Get-Member", "32 位宿主", "口径"),
    }

    #: 至少扫到这么多处方法数引用。今天 21 处。少于此数说明扫描失效。
    MIN_SITES = 15

    def test_every_method_count_carries_its_scope(self):
        problems = []
        sites = 0
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.NUMBER_RE.finditer(text):
                around = text[max(0, match.start() - self.TOPIC):
                              match.end() + self.TOPIC]
                if "方法" not in around and "签名" not in around:
                    continue
                sites += 1
                window = text[max(0, match.start() - self.WINDOW):
                              match.end() + self.WINDOW]
                accepted = self.QUALIFIERS[match.group(1)]
                if not any(word in window for word in accepted):
                    problems.append(
                        "%s：%s 附近没有口径词（应含 %s）——…%s…"
                        % (path.name, match.group(1), " / ".join(accepted),
                           around.replace("\n", " ")))
        self.assertGreaterEqual(
            sites, self.MIN_SITES,
            "只扫到 %d 处方法数引用（至少应 %d 处）——正则或写法变了，守卫失去目标"
            % (sites, self.MIN_SITES))
        self.assertEqual(problems, [],
                         "方法数没带口径：%r——**数字单独出现，读者就分不清 302 和 321 "
                         "是什么关系**，这个已经解决的问题会被重新问一遍"
                         % (problems,))


class NamedTestCountClaimTests(unittest.TestCase):
    """文档写「N 项测试」并点了测试类名的，N 必须等于**那个类里 `def test_` 的个数**。

    ## 为什么要管

    `SKILL.md` 两处、`open-interface.md` 一处都写着：

    > 护栏靠槽白名单（**5 项测试**钉住这一点，`GXW3WriteCapabilityTests`）

    今天数出来正好 5。但这是**写死的数**——谁往那个类里加一条用例，三处就同时过期，
    而没有任何检查会红。`pitfalls.md` #243 说过「凡是「每个 X 都 Y」这种话，要么配一条
    检查，要么别写」；写死计数是同一件事的另一种形态。

    `JudgeOwnCountTests` 守的是**判据源码注释**里的数，这里守的是**文档正文**里的数——
    两者扫描范围不重叠（`living_docs()` 不含 `evals/`）。

    ## 判据形状

    扫「`N 项测试`」，在前后 120 字内找 `XxxTests` 这样的类名；找到就 AST 解析定义它的
    那个文件，数类体里 `def test_` 的个数，比对。

    找不到类名的声明**跳过**——「有 5 项测试」不点名是哪个类，没法核，硬要报错只会逼人
    删掉那句话。下限按**能核的**算（今天 3 处）。

    ## 能力边界

    只认「`N 项测试` + 类名」这一种写法。写「五条断言」「几项测试」都抓不到。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `N 项测试`。
    CLAIM_RE = re.compile(r"(\d+)\s*项测试")

    #: 类名。`GXW3WriteCapabilityTests` 这种以 `Tests` 结尾的驼峰名。
    CLASS_RE = re.compile(r"([A-Z][A-Za-z0-9]*Tests)")

    #: 前后多远内找类名。
    WINDOW = 120

    #: 至少能核这么多处。今天 3 处（`SKILL.md` 2、`open-interface.md` 1）。
    MIN_SITES = 3

    def _counts(self):
        """`{类名: 测试数}`——扫 `evals/` 与 `tests/` 下的全部 `.py`。"""
        out = {}
        for folder in ("evals", "tests"):
            for path in sorted((self.ROOT / folder).glob("*.py")):
                tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
                for node in ast.walk(tree):
                    if not isinstance(node, ast.ClassDef):
                        continue
                    out[node.name] = sum(
                        1 for item in node.body
                        if isinstance(item, ast.FunctionDef)
                        and item.name.startswith("test_"))
        return out

    def test_stated_test_counts_match_the_classes(self):
        counts = self._counts()
        problems = []
        sites = 0
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.CLAIM_RE.finditer(text):
                window = text[max(0, match.start() - self.WINDOW):
                              match.end() + self.WINDOW]
                names = self.CLASS_RE.findall(window)
                if not names:
                    continue
                name = names[0]
                if name not in counts:
                    problems.append("%s：提到 %s，但 `evals/` 和 `tests/` 里没有这个类"
                                    % (path.name, name))
                    continue
                sites += 1
                if int(match.group(1)) != counts[name]:
                    problems.append("%s：写 %s 项测试，%s 里实际 %d 个 `def test_`"
                                    % (path.name, match.group(1), name, counts[name]))
        self.assertGreaterEqual(
            sites, self.MIN_SITES,
            "只核到 %d 处「N 项测试 + 类名」（至少应 %d 处）——写法变了，守卫失去目标"
            % (sites, self.MIN_SITES))
        self.assertEqual(problems, [],
                         "文档里的测试计数对不上：%r——加用例时顺手改文档，"
                         "或者别写具体数" % (problems,))


class DeviceInventoryTests(unittest.TestCase):
    """`--device` 清单的规模：**10 本 / 390 页 / 5517 行**（`SM` 2205、`SD` 3312）。

    ## 为什么要管

    这组数在 `manual-library.md`、`special-devices.md`、`manual-index-notes.md`
    三处各写一份，全都没有判据。1.149.0 手工复核过一次（`9 本 / 304 页 / 4438 行`
    → `10 本 / 390 页 / 5517 行`），下一次没人会再比。

    ## 一个真陷阱：页数必须按书去重

    `devices()` 返回的 `page` 是 `text/XXXXX.html`——**不含书号**。两本手册可以各有
    一页叫这个名字（实测 **59 个 url 被两本书共用**，`text/34001.html` 同时出现在
    `SH081316CHN` 与 `SH082504CHN` 里）。于是「有多少页有设备表」有两种算法，差 59：

    | 算法 | 结果 |
    |---|---|
    | 全局 `len({r["page"] for r in rows})` | **331**（错） |
    | 按书 `sum(len(pages[b]) for b in books)` | **390**（对） |

    文档写的是 390。**判据如果也用全局去重，它会把正确的文档判成错的**——判据和
    被判对象一起漂到同一个错误上，是「空转放行」的镜像。所以除了比对数字，还要专门
    断言「390 ≠ 331，且差 == 被多书共用的 url 数」，把口径本身钉住。

    ## 两种切法不能相加

    | 切法 | 分项 | 合计 |
    |---|---|---|
    | 按书 | FX5 应用篇 45 页 1387 行 + 7 本 iQ-R/iQ-L/MX 294 页 3895 行 + 另 2 本 51 页 235 行 | 390 / 5517 |
    | 按 `shape` | `fx5` 1357 + `register` 3434 + `brief` 726 | 5517 |

    两种切法**各自互斥、各自加总等于总数**，但**跨切法不能相加**——`brief` 那 726 行
    里有 510 行就在前面那 8 本书内（FX5 书 30 行、iQ-R/iQ-L/MX 480 行）。
    `manual-index-notes.md` 原来把「另有…简表 726 行」跟在两个按书分项后面，读起来像
    第三类独立内容，实际重叠 510 行——1.152.27 改掉。

    ## 能力边界

    只守这一族数。写「十来本」「几百页」这种模糊说法抓不到；换一种句式（「共 10 册」）
    也抓不到——那时下限会报红，提醒补正则。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `10 本 / 390 页 / 5517 行`，也认「10 本手册 / 390 页 / 5517 行」。
    SCALE_RE = re.compile(
        r"(\d+)\s*本(?:手册)?\s*/\s*(\d+)\s*页\s*/\s*(\d[\d,]*)\s*行")

    #: `SM` 2205、`SD` 3312——两种分隔符（`、` 与 `/`）都用过。
    #: **只在「全库」窗口内收**：同一段里还有「FX5 应用篇那本占 1387 行
    #: （`SM` 528、`SD` 859）」这种**分书**拆分，按形状扫会把 528 当成全库数。
    SM_SD_RE = re.compile(r"`SM`\s*(\d[\d,]*)\s*[、/]\s*`SD`\s*(\d[\d,]*)")

    #: 「全库」这两个字离 `SM` 多远还算这组数——60 字够跨过「10 本 / 390 页 /
    #: 5517 行」（约 25 字），又不会跨到下一句的分书拆分上。
    SCOPE_WINDOW = 60

    #: `1387 行**（`SM` 528、`SD` 859）`——**一本书**的 SM/SD 拆分。
    BOOK_SM_SD_RE = re.compile(
        r"(\d[\d,]*)\s*行\*\*\s*（\s*`SM`\s*(\d[\d,]*)\s*、\s*`SD`\s*(\d[\d,]*)")

    #: `全库按 shape 分：`fx5` 1357 / `register` 3434 / `brief` 726。`
    #: `shape` 上的反引号可有可无（两处写法不同）。
    SHAPE_TOTAL_RE = re.compile(
        r"全库按\s*`?shape`?\s*分：\s*`fx5`\s*(\d[\d,]*)\s*/\s*"
        r"`register`\s*(\d[\d,]*)\s*/\s*`brief`\s*(\d[\d,]*)")

    #: `` `fx5` 1357 行 ``——单条 shape 的行数。
    SHAPE_ROW_RE = re.compile(r"`(fx5|register|brief)`\s*(\d[\d,]*)\s*行")

    #: `45 页 1387 行** = `fx5` 1357 + `brief` 30`（`\s*` 允许跨行）。
    PER_BOOK_RE = re.compile(
        r"(\d+)\s*页\s*(\d[\d,]*)\s*行\*\*\s*=\s*"
        r"`(fx5|register)`\s*(\d[\d,]*)\s*\+\s*`brief`\s*(\d[\d,]*)")

    #: 「这本手册是不是 iQ-R/iQ-L/MX 那批」的阈值。实测 7 本 360～648 行，另一本
    #: 只有 19 行——**阈值 100 落在 19 与 360 之间的空档里**（照 `--error` 那张
    #: 小表「21 与 106 之间有 5 倍空档，阈值 50 落在空档里」的先例）。
    REG_MIN = 100

    #: 各处声明的下限处数。今天：规模 3、`SM`/`SD` 3、shape 单条 3、shape 三分 1、
    #: 按书分项 2。命不中说明句子被改写，守卫失去目标。
    MIN_SCALE = 3
    MIN_SM_SD = 3
    MIN_BOOK_SM_SD = 1
    MIN_SHAPE_ROW = 3
    MIN_SHAPE_TOTAL = 2
    MIN_PER_BOOK = 2

    @classmethod
    def _facts(cls):
        """从手册现场算；本机没装手册返回 `None`。

        **不按书号认手册**（书号会随版本变）——FX5 那本按「有 `shape == "fx5"`
        的行」认，iQ-R/iQ-L/MX 那批按「`register` 行数 ≥ `REG_MIN`」认。
        """
        if not MANUAL_ROOT:
            return None
        by_book = {}
        pages_by_book = {}
        prefix_by_book = {}
        page_books = {}
        prefix = collections.Counter()
        for cat in manual_index.catalogs():
            try:
                rows = cat.devices() or []
            finally:
                # 97 本各开一个 sqlite 连接；不关会刷一屏 ResourceWarning。
                cat.close()
            if not rows:
                continue
            book = cat.meta.get("manual") or cat.key
            counts = by_book.setdefault(book, collections.Counter())
            pages = pages_by_book.setdefault(book, collections.defaultdict(set))
            heads = prefix_by_book.setdefault(book, collections.Counter())
            for row in rows:
                shape = row.get("shape")
                counts[shape] += 1
                pages[shape].add(row["page"])
                page_books.setdefault(row["page"], set()).add(book)
                prefix[row["code"][:2]] += 1
                heads[row["code"][:2]] += 1
        if not by_book:
            return None

        shape_total = collections.Counter()
        for counts in by_book.values():
            shape_total.update(counts)

        def book_pages(book):
            """一本书的页数——**同一本书内**按 url 去重，跨书不合并。"""
            return len(set().union(*pages_by_book[book].values()))

        def bundle(books):
            return {
                "books": len(books),
                "pages": sum(book_pages(b) for b in books),
                "rows": sum(sum(by_book[b].values()) for b in books),
                "fx5": sum(by_book[b]["fx5"] for b in books),
                "register": sum(by_book[b]["register"] for b in books),
                "brief": sum(by_book[b]["brief"] for b in books),
                "sm": sum(prefix_by_book[b]["SM"] for b in books),
                "sd": sum(prefix_by_book[b]["SD"] for b in books),
            }

        fx5_books = [b for b in by_book if by_book[b]["fx5"]]
        reg_books = [b for b in by_book if by_book[b]["register"] >= cls.REG_MIN]
        rest_books = [b for b in by_book
                      if b not in fx5_books and b not in reg_books]

        return {
            "books": len(by_book),
            "pages": sum(book_pages(b) for b in by_book),
            #: 反面对照：全局去重会把跨书同名页合并掉，少算 `shared_extra` 页。
            "pages_global": len(page_books),
            "shared_extra": sum(len(v) - 1 for v in page_books.values() if len(v) > 1),
            "rows": sum(shape_total.values()),
            "sm": prefix["SM"],
            "sd": prefix["SD"],
            "shape": dict(shape_total),
            "fx5_book": bundle(fx5_books),
            "register_books": bundle(reg_books),
            "rest_books": bundle(rest_books),
        }

    def test_counts_derive_from_the_library(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreaterEqual(facts["rows"], 1000, facts)
        # 三种加总必须都等于总行数：按 shape、按 SM/SD 前缀、按书分组。
        self.assertEqual(sum(facts["shape"].values()), facts["rows"], facts)
        self.assertEqual(facts["sm"] + facts["sd"], facts["rows"], facts)
        self.assertEqual(
            sum(facts[k]["rows"] for k in ("fx5_book", "register_books", "rest_books")),
            facts["rows"],
            "按书分组的行数加总对不上总行数：%r" % (facts,))
        # 分组必须**互斥且覆盖**——`fx5` 全在一本书里，`register` 按阈值切开。
        self.assertEqual(facts["fx5_book"]["books"], 1,
                         "有 `shape == \"fx5\"` 的手册不止一本：%r" % (facts,))
        self.assertEqual(facts["fx5_book"]["fx5"], facts["shape"]["fx5"], facts)
        self.assertEqual(
            facts["register_books"]["register"] + facts["rest_books"]["register"],
            facts["shape"]["register"],
            "`register` 行数按 `REG_MIN` 切开后加总对不上：%r" % (facts,))
        self.assertGreaterEqual(facts["shape"].get("brief", 0), 1, facts)

    def test_page_count_dedups_per_book_not_globally(self):
        """**钉住口径本身**：页数按书去重，不能全局去重。

        这一条不是在测文档，是在测 `_facts()` 自己。如果哪天有人把
        `book_pages()` 改成全局去重，`test_every_statement_agrees` 会把正确的文档
        判成错的——那比不判更糟。所以这里独立断言「390 与 331 差 59，差的正是
        被多书共用的 url 数」。
        """
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreater(
            facts["shared_extra"], 0,
            "居然没有跨书同名的页——`page` 字段不含书号这个前提不成立了，"
            "口径判断失去依据，得重新量一遍：%r" % (facts,))
        self.assertEqual(
            facts["pages"] - facts["pages_global"], facts["shared_extra"],
            "按书去重 %d 页、全局去重 %d 页，差 %d；跨书共用 url 多算了 %d 页"
            % (facts["pages"], facts["pages_global"],
               facts["pages"] - facts["pages_global"], facts["shared_extra"]))
        self.assertGreater(facts["pages"], facts["pages_global"],
                           "按书去重的页数不可能少于全局去重：%r" % (facts,))

    def test_every_statement_agrees(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        shape = facts["shape"]
        problems = []
        seen = collections.Counter()
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.SCALE_RE.finditer(text):
                seen["scale"] += 1
                got = (int(match.group(1)), int(match.group(2)),
                       int(match.group(3).replace(",", "")))
                want = (facts["books"], facts["pages"], facts["rows"])
                if got != want:
                    problems.append(
                        "%s：写 %d 本 / %d 页 / %d 行，实际 %d 本 / %d 页 / %d 行"
                        % ((path.name,) + got + want))
            for match in self.SM_SD_RE.finditer(text):
                # 只收「全库」那几句；同一段里还有「FX5 应用篇那本…（SM 528、
                # SD 859）」这种分书拆分，它归 `BOOK_SM_SD_RE` 管。
                before = text[max(0, match.start() - self.SCOPE_WINDOW):match.start()]
                if "全库" not in before:
                    continue
                seen["sm_sd"] += 1
                got = (int(match.group(1).replace(",", "")),
                       int(match.group(2).replace(",", "")))
                if got != (facts["sm"], facts["sd"]):
                    problems.append(
                        "%s：全库 `SM` %d / `SD` %d，实际 %d / %d"
                        % ((path.name,) + got + (facts["sm"], facts["sd"])))
            for match in self.BOOK_SM_SD_RE.finditer(text):
                # 反向排除：全库那句也是「5517 行**（`SM` 2205、`SD` 3312」同一个
                # 形状，不加这道就会把全库数当成分书数（第一版就是这么错的）。
                before = text[max(0, match.start() - self.SCOPE_WINDOW):match.start()]
                if "全库" in before:
                    continue
                seen["book_sm_sd"] += 1
                got = (int(match.group(1).replace(",", "")),
                       int(match.group(2).replace(",", "")),
                       int(match.group(3).replace(",", "")))
                want = (facts["fx5_book"]["rows"],
                        facts["fx5_book"]["sm"], facts["fx5_book"]["sd"])
                if got != want:
                    problems.append(
                        "%s：一本书的 `SM`/`SD` 拆分写 %s，实际 %s（FX5 应用篇）"
                        % (path.name, got, want))
            for match in self.SHAPE_TOTAL_RE.finditer(text):
                seen["shape_total"] += 1
                got = tuple(int(g.replace(",", "")) for g in match.groups())
                want = (shape["fx5"], shape["register"], shape["brief"])
                if got != want:
                    problems.append(
                        "%s：按 shape 分写 %s，实际 %s"
                        % (path.name, got, want))
            for match in self.SHAPE_ROW_RE.finditer(text):
                seen["shape_row"] += 1
                name, number = match.group(1), int(match.group(2).replace(",", ""))
                if number != shape.get(name, 0):
                    problems.append(
                        "%s：`%s` 写 %d 行，实际 %d 行"
                        % (path.name, name, number, shape.get(name, 0)))
            for match in self.PER_BOOK_RE.finditer(text):
                seen["per_book"] += 1
                name = match.group(3)
                bundle = (facts["fx5_book"] if name == "fx5"
                          else facts["register_books"])
                got = (int(match.group(1)), int(match.group(2).replace(",", "")),
                       int(match.group(4).replace(",", "")),
                       int(match.group(5).replace(",", "")))
                want = (bundle["pages"], bundle["rows"],
                        bundle[name], bundle["brief"])
                if got != want:
                    problems.append(
                        "%s：%s 那组分项写 %s，实际 %s（%d 本）"
                        % (path.name, name, got, want, bundle["books"]))
        for key, floor in (("scale", self.MIN_SCALE),
                           ("sm_sd", self.MIN_SM_SD),
                           ("book_sm_sd", self.MIN_BOOK_SM_SD),
                           ("shape_row", self.MIN_SHAPE_ROW),
                           ("shape_total", self.MIN_SHAPE_TOTAL),
                           ("per_book", self.MIN_PER_BOOK)):
            self.assertGreaterEqual(
                seen[key], floor,
                "「%s」只扫到 %d 处（至少应 %d 处）——句子被改写了，守卫失去目标"
                % (key, seen[key], floor))
        self.assertEqual(
            problems, [],
            "`--device` 清单的规模数在各处对不上：%r——**按书现场算的那个为准**，"
            "页数要按书去重（全局去重会少算跨书同名页）" % (problems,))


class ManualLibraryScaleTests(unittest.TestCase):
    """手册库规模：**97 本 / 14,107 个 HTML 页 / 47,355 个资源行 / 14,204 个页号**。

    ## 为什么要管

    `TBL_CONTENT` 是**资源表**：每个 HTML 页一行，每张图片、每个 CSS、每个 `.gxr`
    也各占一行。所以「页数」有两个候选，差 3.4 倍：

    | 口径 | SQL | 本机合计 |
    |---|---|---|
    | HTML 页 | `where CNT_TYPE='text/html'` | **14,107** |
    | 资源行 | `count(*)` | 47,355 |

    1.118.0 之前 `--list` 把后者印在「页」列，一本 34 页的手册显示「页 144」。
    这个 bug 修了，但**文档里那组数一直没有判据**。

    ## 与 `DeviceInventoryTests` 同一个坑：页号也要按书去重

    `CNT_PAGE` 是 `text/34001.html` 这种——**不含书号**。97 本里同名的页到处都是：

    | 算法 | 结果 |
    |---|---|
    | 跨库 `union` 一遍 | **802** |
    | 按书分别 `count(distinct CNT_PAGE)` 再相加 | **14,204** |

    差 13,402 页。`manual-index-notes.md` 原来写「要 `distinct CNT_PAGE`（14,204）
    自己算」——照着做、跨库算一遍，得到的就是 802，比真值少 94%。1.152.28 补上
    「按书分别算再相加」这句，并留一条反面对照钉住。

    ## 三个数必须自洽

    `14,204 = 14,107（含 HTML 的页）+ 97（纯图片页）`——每本手册正好有一个只有图片
    没有正文的页。这个恒等式是判据里最硬的一条：任何一处写错都会破坏它。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `本机 97 本合计 47,355`
    BOOKS_ROWS_RE = re.compile(r"本机\s*(\d+)\s*本合计\s*(\d[\d,]*)")

    #: `真正的 HTML 页只有 **14,107**`
    HTML_RE = re.compile(r"HTML 页只有\s*\*\*(\d[\d,]*)\*\*")

    #: `` `distinct CNT_PAGE`（14,204，含 97 个纯图片页） ``
    PAGE_KEY_RE = re.compile(
        r"`distinct CNT_PAGE`（(\d[\d,]*)，含\s*(\d+)\s*个纯图片页）")

    #: `本机 97 本里有 13 本英文`
    LANG_RE = re.compile(r"(\d+)\s*本里有\s*(\d+)\s*本英文")

    MIN_BOOKS_ROWS = 1
    MIN_HTML = 1
    MIN_PAGE_KEY = 1
    MIN_LANG = 1

    @classmethod
    def _facts(cls):
        """从手册库现场算；本机没装手册返回 `None`。"""
        if not MANUAL_ROOT:
            return None
        books = 0
        rows = 0
        html_rows = 0
        pages_per_book = 0
        pages_union = set()
        img_only = 0
        english = 0
        for cat in manual_index.catalogs():
            con = cat._db("C")
            if con is None:
                continue
            try:
                books += 1
                rows += con.execute(
                    "select count(*) from TBL_CONTENT").fetchone()[0]
                html_rows += con.execute(
                    "select count(*) from TBL_CONTENT "
                    "where CNT_TYPE='text/html'").fetchone()[0]
                distinct = con.execute(
                    "select count(distinct CNT_PAGE) from TBL_CONTENT").fetchone()[0]
                with_html = con.execute(
                    "select count(distinct CNT_PAGE) from TBL_CONTENT "
                    "where CNT_TYPE='text/html'").fetchone()[0]
                pages_per_book += distinct
                img_only += distinct - with_html
                pages_union |= {r[0] for r in con.execute(
                    "select distinct CNT_PAGE from TBL_CONTENT")}
            finally:
                cat.close()
            lang = (cat.meta or {}).get("language") or ""
            if lang.startswith("en"):
                english += 1
        if not books:
            return None
        return {
            "books": books,
            "rows": rows,
            "html": html_rows,
            "pages": pages_per_book,
            #: 反面对照：跨库 union 会把 97 本里同名的页合并掉。
            "pages_union": len(pages_union),
            "img_only": img_only,
            "english": english,
        }

    def test_counts_are_self_consistent(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreaterEqual(facts["books"], 50, facts)
        self.assertGreaterEqual(facts["rows"], 10000, facts)
        # 硬恒等式：页号总数 = 含 HTML 的页 + 纯图片页。
        self.assertEqual(
            facts["pages"], facts["html"] + facts["img_only"],
            "页号总数 != HTML 页 + 纯图片页：%r" % (facts,))
        self.assertGreater(facts["rows"], facts["html"],
                           "资源行不可能不多于 HTML 页：%r" % (facts,))

    def test_page_key_must_dedup_per_book(self):
        """**钉住口径**：`distinct CNT_PAGE` 要按书算再相加，不能跨库 union。"""
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreater(
            facts["pages_union"], 0, "一页都没数到：%r" % (facts,))
        self.assertGreater(
            facts["pages"], facts["pages_union"] * 2,
            "按书相加 %d、跨库 union %d——差得不够大，"
            "「跨书同名页」这个前提可能不成立了：%r"
            % (facts["pages"], facts["pages_union"], facts))

    def test_every_statement_agrees(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        problems = []
        seen = collections.Counter()
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.BOOKS_ROWS_RE.finditer(text):
                seen["books_rows"] += 1
                got = (int(match.group(1)),
                       int(match.group(2).replace(",", "")))
                if got != (facts["books"], facts["rows"]):
                    problems.append(
                        "%s：写 %d 本合计 %d，实际 %d 本合计 %d"
                        % ((path.name,) + got + (facts["books"], facts["rows"])))
            for match in self.HTML_RE.finditer(text):
                seen["html"] += 1
                if int(match.group(1).replace(",", "")) != facts["html"]:
                    problems.append(
                        "%s：HTML 页写 %s，实际 %d"
                        % (path.name, match.group(1), facts["html"]))
            for match in self.PAGE_KEY_RE.finditer(text):
                seen["page_key"] += 1
                got = (int(match.group(1).replace(",", "")), int(match.group(2)))
                want = (facts["pages"], facts["img_only"])
                if got != want:
                    problems.append(
                        "%s：`distinct CNT_PAGE` 写 %s，实际 %s（**按书相加**）"
                        % (path.name, got, want))
            for match in self.LANG_RE.finditer(text):
                seen["lang"] += 1
                got = (int(match.group(1)), int(match.group(2)))
                if got != (facts["books"], facts["english"]):
                    problems.append(
                        "%s：写 %d 本里有 %d 本英文，实际 %d 本里有 %d 本"
                        % ((path.name,) + got + (facts["books"], facts["english"])))
        for key, floor in (("books_rows", self.MIN_BOOKS_ROWS),
                           ("html", self.MIN_HTML),
                           ("page_key", self.MIN_PAGE_KEY),
                           ("lang", self.MIN_LANG)):
            self.assertGreaterEqual(
                seen[key], floor,
                "「%s」只扫到 %d 处（至少应 %d 处）——句子被改写了，守卫失去目标"
                % (key, seen[key], floor))
        self.assertEqual(
            problems, [],
            "手册库规模数在各处对不上：%r——**页号要按书去重再相加**"
            "（跨库 union 会少算一个数量级）" % (problems,))


class ErrorTableScaleTests(unittest.TestCase):
    """`--error` 的规模：**47 张 / 7406 行 / 2413 个不同代码**。

    ## 为什么要管

    这组数写在 `error-codes.md:70`、`manual-library.md:152`、`manual-index-notes.md:116`
    三处，一处判据都没有。它还带一条**证据链**——`pitfalls.md` #296 拿它论证「判据里
    多一个『必须』会少一整片数据」：

    > 旧逻辑「必须有名称列」只收 **42 张 / 6570 行**，丢的正是那 5 张 / **836 行**
    > （258/241/123/108/106），可查代码 **2413 → 2066**（少 14%）。

    1.152.29 复核发现这段原来写的是「全库这类表 410 张 / 8487 行」「2064」——
    **410 与 8487 今天核不出来**：所有可能的口径（代码表形状 249、放宽到不限列 267、
    带「处理方法」页里的全部表 2933）都落不到 410 上。`2064` 实测是 **2066**。
    核不出的数被当成「量过的证据」用，比写错更糟——读者没法复现，也就没法反驳。

    ## 恒等式：两个方向都要对得上

    `6570 + 836 = 7406`（行）、`42 + 5 = 47`（张）。这两个等式进了判据：任何一处
    写错都会破坏它们，而单独看每个数都「挺合理」。
    """

    ROOT = Path(__file__).resolve().parents[1]

    #: `47 张 / 7406 行 / 2413 个不同代码`
    TRIPLE_RE = re.compile(
        r"(\d+)\s*张\s*/\s*(\d[\d,]*)\s*行\s*/\s*(\d[\d,]*)\s*个不同代码")

    #: `47 张 / 7406 行**（42 张有名称列 + 5 张没有）`
    NAMED_RE = re.compile(
        r"(\d+)\s*张\s*/\s*(\d[\d,]*)\s*行\*\*\s*（(\d+)\s*张有名称列\s*\+\s*(\d+)\s*张没有）")

    #: `只收 **42 张 / 6570 行**，丢的正是那 5 张 / **836 行**`
    OLD_RE = re.compile(
        r"只收\s*\*\*(\d+)\s*张\s*/\s*(\d[\d,]*)\s*行\*\*，"
        r"丢的正是那\s*(\d+)\s*张\s*/\s*\*\*(\d[\d,]*)\s*行\*\*")

    #: `可查代码 **2413 → 2066**（少 14%）`
    CODES_RE = re.compile(
        r"可查代码\s*\*\*(\d[\d,]*)\s*→\s*(\d[\d,]*)\*\*\s*（少\s*(\d+)%）")

    MIN_TRIPLE = 3
    MIN_NAMED = 1
    MIN_OLD = 1
    MIN_CODES = 1

    @classmethod
    def _facts(cls):
        """现场重放 `error_codes()` 的两套判据；本机没装手册返回 `None`。"""
        if not MANUAL_ROOT:
            return None
        codes = set()
        old_codes = set()
        tables = rows = 0
        named_tables = named_rows = 0
        for cat in manual_index.catalogs():
            con = cat._db("C")
            if con is None:
                continue
            try:
                for url, raw in con.execute(
                        "select CNT_URL, CNT_TEXT from TBL_CONTENT"):
                    # 与 `error_codes()` 的预筛同一套。
                    if not raw or "处理方法" not in raw:
                        continue
                    for body in manual_index._TABLE.findall(raw):
                        grid = manual_index._grid(body)
                        if len(grid) < 3 or not grid[0]:
                            continue
                        head = grid[0]
                        if not any("出错代码" in h or "错误代码" in h
                                   for h in head[:2]):
                            continue
                        at_name = next((i for i, h in enumerate(head)
                                        if "名称" in h), None)
                        at_cause = next((i for i, h in enumerate(head)
                                         if "原因" in h or "内容" in h), None)
                        at_fix = next((i for i, h in enumerate(head)
                                       if "处理方法" in h), None)
                        if at_cause is None or at_fix is None:
                            continue
                        data = [row for row in grid[1:]
                                if row and row[0].strip()]
                        here = {row[0].strip() for row in data}
                        if at_name is None:
                            # 没有名称列时按行数收，阈值落在数据空档里。
                            if len(data) < manual_index._ERROR_MAIN_MIN_ROWS:
                                continue
                            tables += 1
                            rows += len(data)
                            codes |= here
                        else:
                            if len(head) < 4 or len(grid) < 5:
                                continue
                            tables += 1
                            rows += len(data)
                            codes |= here
                            old_codes |= here
                            named_tables += 1
                            named_rows += len(data)
            finally:
                cat.close()
        if not tables:
            return None
        return {
            "tables": tables,
            "rows": rows,
            "codes": len(codes),
            "named_tables": named_tables,
            "named_rows": named_rows,
            "noname_tables": tables - named_tables,
            "noname_rows": rows - named_rows,
            "old_codes": len(old_codes),
            "drop_pct": int(round((len(codes) - len(old_codes)) * 100.0
                                  / len(codes))),
        }

    def test_two_identities_hold(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        self.assertGreaterEqual(facts["tables"], 20, facts)
        self.assertGreaterEqual(facts["rows"], 1000, facts)
        # 恒等式一：有名称列 + 没有名称列 == 全部（张数与行数各一遍）。
        self.assertEqual(
            facts["named_tables"] + facts["noname_tables"], facts["tables"], facts)
        self.assertEqual(
            facts["named_rows"] + facts["noname_rows"], facts["rows"], facts)
        # 恒等式二：旧逻辑只能收有名称列的那些，所以它 ≤ 全部。
        self.assertLess(facts["old_codes"], facts["codes"], facts)
        self.assertGreater(facts["noname_tables"], 0,
                           "一张无名称列的表都没收到——阈值或判据变了？%r" % (facts,))

    def test_every_statement_agrees(self):
        facts = self._facts()
        if facts is None:
            self.skipTest("本机没有 e-Manual 手册库，这组数算不出来")
        problems = []
        seen = collections.Counter()
        for path in living_docs(self.ROOT):
            text = path.read_text(encoding="utf-8")
            for match in self.TRIPLE_RE.finditer(text):
                seen["triple"] += 1
                got = tuple(int(g.replace(",", "")) for g in match.groups())
                want = (facts["tables"], facts["rows"], facts["codes"])
                if got != want:
                    problems.append("%s：写 %s，实际 %s" % (path.name, got, want))
            for match in self.NAMED_RE.finditer(text):
                seen["named"] += 1
                got = tuple(int(g.replace(",", "")) for g in match.groups())
                want = (facts["tables"], facts["rows"],
                        facts["named_tables"], facts["noname_tables"])
                if got != want:
                    problems.append(
                        "%s：拆分写 %s，实际 %s" % (path.name, got, want))
            for match in self.OLD_RE.finditer(text):
                seen["old"] += 1
                got = tuple(int(g.replace(",", "")) for g in match.groups())
                want = (facts["named_tables"], facts["named_rows"],
                        facts["noname_tables"], facts["noname_rows"])
                if got != want:
                    problems.append(
                        "%s：旧逻辑写 %s，实际 %s" % (path.name, got, want))
            for match in self.CODES_RE.finditer(text):
                seen["codes"] += 1
                got = (int(match.group(1).replace(",", "")),
                       int(match.group(2).replace(",", "")),
                       int(match.group(3)))
                want = (facts["codes"], facts["old_codes"], facts["drop_pct"])
                if got != want:
                    problems.append(
                        "%s：代码数写 %s，实际 %s" % (path.name, got, want))
        for key, floor in (("triple", self.MIN_TRIPLE),
                           ("named", self.MIN_NAMED),
                           ("old", self.MIN_OLD),
                           ("codes", self.MIN_CODES)):
            self.assertGreaterEqual(
                seen[key], floor,
                "「%s」只扫到 %d 处（至少应 %d 处）——句子被改写了，守卫失去目标"
                % (key, seen[key], floor))
        self.assertEqual(
            problems, [],
            "`--error` 规模数在各处对不上：%r——**现场重放一遍那个循环**，"
            "别拿核不出的数当证据" % (problems,))


class FloatLiteralConsistencyTests(unittest.TestCase):
    """实测出来的浮点字面量，全包只许一种写法。

    ## 这条是怎么来的

    1.152.37 的**发布包里**，`E1.401298e-45`（整数 1 的 float32 位模式，
    坑 #125 的原值）被写成了 `E1.401301e-45`——上一轮把文档里的用例总数
    「1298」批量替换成「1301」时，`401298` 里的 `1298` 也被一起换掉了。
    那个数长得像「某个很小的实数」，写错了没人看得出来，也没有任何判据看着它。

    这一类错**批量替换一定会再犯**：计数、行号、页码、位数都是裸数字，
    而正文里到处都是长得像数字的实测值。所以真值不写死，**从代码算**。

    ## 为什么不查 CHANGELOG

    那是历史记录，1.152.38 那节**故意**把写错的值（`E1.401311e-45`）印出来
    当例子。查它等于要求历史记录不能引用错误值。
    """

    #: 只认这一族的写法：`E1.4xxxx e-45` 是 float32 次正规数，人手写不出来。
    PATTERN = re.compile(r"E1\.\d{6}e-45")

    @staticmethod
    def _truth():
        """`struct` 算出来的真值：整数 1 按 float32 解，`%.6e` 渲染。"""
        return "E" + ("%.6e" % struct.unpack("<f", struct.pack("<i", 1))[0])

    def test_every_spelling_matches_the_float32_truth(self):
        truth = self._truth()
        root = Path(__file__).resolve().parents[1]
        docs = living_docs(root) + sorted((root / "scripts").glob("*.py"))
        bad, seen = [], 0
        for path in docs:
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in self.PATTERN.finditer(text):
                seen += 1
                if match.group(0) != truth:
                    bad.append((path.name, match.group(0)))
        # 守卫得先有目标：今天 5 处（README / gx3-and-tools / pitfalls×2 / 容器脚本）。
        # 少到 4 说明有人删了一处，少到 3 说明扫描本身失效了——两者都该红。
        self.assertGreaterEqual(seen, 4, "只扫到 %d 处 `E1.4xxxxe-45`" % seen)
        self.assertEqual(
            bad, [],
            "这些地方写的不是 float32 真值 %s：%r——**批量替换数字时把正文里的"
            "实测值也换了**，改回真值，别改判据" % (truth, bad))


if __name__ == "__main__":
    unittest.main(verbosity=2)
