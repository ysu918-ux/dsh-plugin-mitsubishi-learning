#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""官方 Open Interface（`GXW3Call.dll`）与 32 位探针、批量导出。

从 `test_mitsubishi_mcp_cli.py` 拆出（1.125.0）：原文件 14,158 行、45 个类，
一个文件装六件事。拆的时候按类整段搬，代码一行没改；
`test_mitsubishi_mcp_cli.py` 仍作总入口，导入这些模块后行为与拆前完全一致。

**要跑全部**：`python evals/test_mitsubishi_mcp_cli.py`。
**只跑这一块**：`python evals/test_open_interface.py`。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403
from _support import _build_gx3, _ManualLibraryMixin  # noqa: F401


class OpenInterfaceProbeTests(unittest.TestCase):
    """官方 Open Interface 探测：只用注入的假查表与临时文件，不读真实注册表。"""

    @staticmethod
    def _module():
        script = (
            Path(__file__).resolve().parents[1] / "scripts" / "check_mitsubishi_tools.py"
        )
        spec = importlib.util.spec_from_file_location("tool_probe_under_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_missing_dll_returns_none(self):
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "GXW3Call.dll"
            self.assertIsNone(
                module.gxw3call_state(lookup=lambda _c: None, dll=missing)
            )

    def test_counts_only_registered_coclasses(self):
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "GXW3Call.dll"
            fake.write_bytes(b"MZ" + b"\0" * 32)
            registered = {
                module.GXW3CALL_CLSIDS["Project"]: "MELSOFT/GPPW3/GXW3Call.dll",
                module.GXW3CALL_CLSIDS["Session"]: "MELSOFT/GPPW3/GXW3Call.dll",
            }
            state = module.gxw3call_state(
                lookup=registered.get, typelib=lambda _c: None, dll=fake
            )
            self.assertEqual(state["registered"], 2)
            self.assertEqual(state["expected"], len(module.GXW3CALL_CLSIDS))
            self.assertEqual(state["coclasses"], ["Project", "Session"])
            self.assertFalse(state["invoked"])

    def test_digest_and_size_follow_file(self):
        module = self._module()
        payload = b"MZ" + bytes(range(256))
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "GXW3Call.dll"
            fake.write_bytes(payload)
            state = module.gxw3call_state(
                lookup=lambda _c: None, typelib=lambda _c: None, dll=fake
            )
            import hashlib

            self.assertEqual(state["size"], len(payload))
            self.assertEqual(state["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(state["registered"], 0)

    def test_typelib_read_from_project_clsid(self):
        module = self._module()
        seen = []

        def typelib(clsid):
            seen.append(clsid)
            return "{B315BAD7-5F04-4D1B-9689-EA2F41BC5BF4}"

        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "GXW3Call.dll"
            fake.write_bytes(b"MZ")
            state = module.gxw3call_state(
                lookup=lambda _c: None, typelib=typelib, dll=fake
            )
            self.assertEqual(seen, [module.GXW3CALL_CLSIDS["Project"]])
            self.assertEqual(state["typelib"], "{B315BAD7-5F04-4D1B-9689-EA2F41BC5BF4}")

    def test_clsid_table_is_wellformed(self):
        module = self._module()
        table = module.GXW3CALL_CLSIDS
        self.assertEqual(len(table), 6)
        for name, clsid in table.items():
            self.assertTrue(name)
            self.assertEqual(len(clsid), 38, clsid)
            self.assertTrue(clsid.startswith("{") and clsid.endswith("}"), clsid)
            self.assertEqual(clsid, clsid.upper(), clsid)

    @staticmethod
    def _fake_pe(machine: int) -> bytes:
        head = bytearray(0x40)
        head[0:2] = b"MZ"
        head[0x3C:0x40] = (0x40).to_bytes(4, "little")
        return bytes(head) + b"PE\0\0" + machine.to_bytes(2, "little") + b"\0" * 16

    def test_pe_machine_reads_header(self):
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "fake.dll"
            target.write_bytes(self._fake_pe(0x14C))
            self.assertEqual(module._pe_machine(target), "x86")
            target.write_bytes(self._fake_pe(0x8664))
            self.assertEqual(module._pe_machine(target), "x64")

    def test_pe_machine_rejects_non_pe(self):
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "fake.dll"
            target.write_bytes(b"definitely not a PE file")
            self.assertIsNone(module._pe_machine(target))
            self.assertIsNone(module._pe_machine(Path(td) / "missing.dll"))

    def test_host_compatibility_follows_arch(self):
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "GXW3Call.dll"
            target.write_bytes(self._fake_pe(0x14C))
            state = module.gxw3call_state(
                lookup=lambda _c: None, typelib=lambda _c: None, dll=target
            )
            self.assertEqual(state["arch"], "x86")
            self.assertEqual(state["host_bits"], module.host_bits())
            self.assertEqual(state["host_compatible"], module.host_bits() == 32)


class OpenInterfaceScriptTests(unittest.TestCase):
    """open_interface_probe.ps1 的静态约束。不执行脚本，只读文件。"""

    PS1 = Path(__file__).resolve().parents[1] / "scripts" / "open_interface_probe.ps1"
    CLSIDS = (
        "{B8FB0F14-3102-4C45-BC50-DDD931402475}",
        "{6896A2FF-5F4E-4540-A167-00E220C5A521}",
        "{59F35404-36D9-4291-92DE-1E8F5F540F13}",
        "{538F4CA5-CC9D-4E21-AA5E-AE293CDEAF9A}",
        "{8DA501E2-A5C2-48F5-9E18-B396FE88C5DC}",
        "{9B637ECA-AD0C-44A8-A8DC-8D84AA631894}",
    )

    def test_script_exists_with_bom(self):
        self.assertTrue(self.PS1.is_file(), f"缺少 {self.PS1}")
        raw = self.PS1.read_bytes()
        self.assertTrue(
            raw.startswith(b"\xef\xbb\xbf"),
            "脚本必须存为 UTF-8 with BOM，否则 32 位 Windows PowerShell 5.1 按 GBK 解码会解析失败",
        )

    def test_script_lists_all_six_coclasses(self):
        text = self.PS1.read_text(encoding="utf-8-sig")
        for clsid in self.CLSIDS:
            self.assertIn(clsid, text, f"脚本缺少 CLSID {clsid}")

    def test_script_guards_against_64bit_host(self):
        text = self.PS1.read_text(encoding="utf-8-sig")
        self.assertIn("Is64BitProcess", text)
        self.assertIn("need_32bit_host", text)
        self.assertIn("exit 4", text)
        # 不得包含打开工程或写值类调用
        for forbidden in ("OpenProject", "BuildProject", "RebuildProject", "SaveProject", "DeviceWrite"):
            self.assertNotIn(forbidden, text, f"只读普查脚本不应出现 {forbidden}")


class GXW3OpenProbeTests(unittest.TestCase):
    """只读静态检查：确认 32 位探测脚本的安全闸没有被改掉。

    不执行脚本、不加载 COM、不打开任何工程。
    """

    @classmethod
    def setUpClass(cls):
        cls.path = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_open_probe32.py"
        cls.src = cls.path.read_text(encoding="utf-8")

    def test_script_exists(self):
        self.assertTrue(self.path.is_file(), f"缺少 {self.path}")

    def test_rejects_64bit_host(self):
        self.assertIn("sys.maxsize > 2**32", self.src)
        self.assertIn("return 4", self.src)

    def test_requires_explicit_yes(self):
        self.assertIn('"--yes"', self.src)
        self.assertIn("预演", self.src)

    def test_read_only_and_hidden_mode(self):
        self.assertIn("UI_MODE_HIDDEN = 2", self.src)
        # 默认只读；只有显式 --build/--rebuild 才在副本上放开写权限
        self.assertIn("read_only = c_long(0 if want_write else 1)", self.src)

    def test_always_closes_and_cleans_copy(self):
        self.assertIn("VTBL_CLOSE_PROJECT", self.src)
        self.assertIn("CloseProject", self.src)
        self.assertIn("rmtree", self.src)
        self.assertIn("finally:", self.src)

    def test_never_hardcodes_a_library_path(self):
        # 允许经环境变量解析 DLL 安装路径，但不许写死用户的 .gx3 资料库路径。
        # 用正则而不是字面量，避免测试源码本身被 C3（无机器绝对路径）判违规。
        self.assertNotRegex(self.src, r"[A-Za-z]:[\\/]{1,2}PLC[\\/]")
        self.assertIn("default_dll", self.src)
        self.assertIn("ProgramFiles(x86)", self.src)

    def test_vtable_slots_match_measured_catalog(self):
        # 槽位是实测值，换 GX Works3 版本可能变，所以钉死在这里当护栏
        expected = {
            "VTBL_INITIALIZE": 7,
            "VTBL_GET_PLC_TYPE_STRING": 8,
            "VTBL_OPEN_PROJECT": 10,
            "VTBL_CLOSE_PROJECT": 11,
            "VTBL_GET_CULTURE": 12,
            "VTBL_SAVE_PROJECT": 13,
            "VTBL_EXPORT_PROJECT_XML": 24,
            "VTBL_READ_DEVICE_RANDOM": 23,
            "VTBL_START_SIMULATOR": 29,
            "VTBL_STOP_SIMULATOR": 30,
            "VTBL_IS_PROJECT_MODIFIED": 37,
            "VTBL_IS_PROJECT_COMPILED": 38,
            "VTBL_BUILD_PROJECT": 40,
            "VTBL_REBUILD_PROJECT": 41,
            "VTBL_GET_POU_NAMES": 60,
            "VTBL_EXPORT_USED_DEVICE_AND_LABEL": 95,
        }
        for name, value in expected.items():
            self.assertRegex(self.src, rf"{name}\s*=\s*{value}\b",
                             f"{name} 应为 {value}")

    def test_never_compiles_or_saves(self):
        # 所有方法调用都必须经 slot(...) 取 vtable 槽，所以直接断言"用到的槽"
        # 全在允许清单里。比查方法名子串可靠：提示文本里提到 RebuildProject
        # 不会被误判成调用（这个误报已经踩过两次）。
        used = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", self.src))
        readonly = {
            "VTBL_INITIALIZE",
            "VTBL_OPEN_PROJECT",
            "VTBL_CLOSE_PROJECT",
            "VTBL_GET_CULTURE",
            "VTBL_GET_PLC_TYPE_STRING",
            "VTBL_GET_POU_NAMES",
            "VTBL_EXPORT_USED_DEVICE_AND_LABEL",
            "VTBL_EXPORT_PROJECT_XML",
        }
        # 第 6 层的写类槽：允许定义，但只许在 run_build() 里用（见下一个测试）
        write = {
            "VTBL_BUILD_PROJECT",
            "VTBL_REBUILD_PROJECT",
            "VTBL_SAVE_PROJECT",
            "VTBL_IS_PROJECT_COMPILED",
            "VTBL_IS_PROJECT_MODIFIED",
        }
        # 第 7 层的仿真槽：允许定义，但只许在 run_sim() 里用
        sim = {
            "VTBL_START_SIMULATOR",
            "VTBL_STOP_SIMULATOR",
            "VTBL_READ_DEVICE_RANDOM",
        }
        # 第 7 层的只读设备会话槽（`DeviceReadOpen`/`Run`/`Close`）：只读，
        # 只许在 read_devices_run() 里用，由 run_sim 调用。
        read_device = {
            "VTBL_DEVICE_READ_OPEN",
            "VTBL_DEVICE_READ_RUN",
            "VTBL_DEVICE_READ_CLOSE",
        }
        self.assertTrue(used, "没解析到任何 vtable 调用，检查测试本身是否失效")
        allowed = readonly | write | sim | read_device
        self.assertLessEqual(used, allowed,
                             f"出现允许清单外的调用：{used - allowed}")
        # 绝不允许出现"写设备/下载"这类真机副作用方法
        for name in ("VTBL_DEVICE_WRITE", "VTBL_WRITE_DEVICE", "VTBL_DOWNLOAD"):
            self.assertNotIn(f"{name} =", self.src)
        # 只读设备会话只能在 read_devices_run() 里，且只从 run_sim 调一次
        start = self.src.index("def read_devices_run(")
        following = re.search(r"\ndef ", self.src[start + 1:])
        end = start + 1 + following.start() if following else len(self.src)
        outside = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)",
                                 self.src[:start] + self.src[end:]))
        self.assertFalse(read_device & outside,
                         f"只读设备槽漏到 read_devices_run 外面：{read_device & outside}")
        self.assertEqual(len(re.findall(r"(?<!def )read_devices_run\(", self.src)), 1)

    def test_write_slots_are_confined_to_run_build(self):
        """第 6 层的写类槽只能出现在 run_build() 函数体里。

        默认路径（不带 --build/--rebuild）必须仍然全只读。把源码切成
        「run_build 函数体」与「其余部分」，要求写类槽一个都不许漏到外面。
        """
        src = self.src
        start = src.index("def run_build(")
        following = re.search(r"\ndef ", src[start + 1:])
        end = start + 1 + following.start() if following else len(src)
        body, rest = src[start:end], src[:start] + src[end:]

        write_slots = {"VTBL_BUILD_PROJECT", "VTBL_REBUILD_PROJECT", "VTBL_SAVE_PROJECT"}
        in_body = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", body))
        in_rest = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", rest))
        self.assertLessEqual(write_slots, in_body, "run_build 里没找全写类槽")
        self.assertFalse(write_slots & in_rest,
                         f"写类槽漏到 run_build 外面：{write_slots & in_rest}")

    def test_run_build_only_under_explicit_flag(self):
        """run_build 的调用点必须被 --build/--rebuild 守卫包住，且只有一处。"""
        calls = re.findall(r"(?<!def )run_build\(project", self.src)
        self.assertEqual(len(calls), 1, "run_build 应只有一个调用点（def 不算）")
        index = self.src.index("            run_build(project")
        guard = self.src[max(0, index - 200):index]
        self.assertIn("if args.build or args.rebuild:", guard,
                      "run_build 没有被显式开关守卫")

    def test_write_access_only_when_building(self):
        """默认必须只读；可写只由显式开关打开（`--build`/`--rebuild`/`--writable`）。

        `--writable` 是第 7 层加进来的：只读打开时 `StartSimulator` 直接
        `rc=0x1017`，所以仿真前要先把**副本**以可写方式打开。它仍然不编译、
        不保存，默认值也仍是只读——所以这条守的是「默认只读」，不是「永不写」。
        """
        self.assertIn(
            "want_write = bool(args.build or args.rebuild or args.writable)", self.src)
        self.assertIn("read_only = c_long(0 if want_write else 1)", self.src)
        # 三个开关都必须默认关闭：不带参数时 want_write 必为 False
        self.assertRegex(self.src, r'"--build",\s*action="store_true"')
        self.assertRegex(self.src, r'"--writable",\s*action="store_true"')
        self.assertRegex(self.src, r'"--rebuild",[^)]*type=int')
        # --save-copy 不许单独用：没编译就保存等于白复制一份
        self.assertIn("--save-copy 必须和 --build 或 --rebuild 一起用", self.src)
        # 原件指纹必须前后比对，这是"只读承诺"的可验证证据
        self.assertIn("原件 SHA-256(后)", self.src)
        self.assertIn("原件未被写入", self.src)

    def test_sim_slots_are_confined_to_run_sim(self):
        """仿真槽（启停仿真、读软元件）只许出现在 run_sim() 里。

        启停仿真会拉起新进程，读软元件会跟"工程配置的连接"通信。这两件事都
        不该出现在默认路径上，所以和写类槽一样按函数边界圈起来。
        """
        src = self.src
        start = src.index("def run_sim(")
        following = re.search(r"\ndef ", src[start + 1:])
        end = start + 1 + following.start() if following else len(src)
        body, rest = src[start:end], src[:start] + src[end:]

        sim_slots = {"VTBL_START_SIMULATOR", "VTBL_STOP_SIMULATOR",
                     "VTBL_READ_DEVICE_RANDOM"}
        in_body = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", body))
        in_rest = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", rest))
        self.assertLessEqual(sim_slots, in_body, "run_sim 里没找全仿真槽")
        self.assertFalse(sim_slots & in_rest,
                         f"仿真槽漏到 run_sim 外面：{sim_slots & in_rest}")
        # 调用点必须被 --sim 守卫包住，且只有一处
        calls = re.findall(r"(?<!def )run_sim\(", src)
        self.assertEqual(len(calls), 1, "run_sim 应只有一个调用点")
        index = src.index("            run_sim(")
        self.assertIn("if args.sim:", src[max(0, index - 200):index])

    def test_sim_stops_in_finally(self):
        """停仿真必须在 finally 里：否则脚本一崩就留个 GUI 进程给用户。"""
        src = self.src
        start = src.index("def run_sim(")
        following = re.search(r"\ndef ", src[start + 1:])
        end = start + 1 + following.start() if following else len(src)
        body = src[start:end]
        self.assertIn("finally:", body)
        # StopSimulator 必须出现在 finally 之后（按文本顺序近似判断）
        self.assertGreater(body.index("VTBL_STOP_SIMULATOR"), body.index("finally:"))


class GXW3ReadBackTests(unittest.TestCase):
    """`_ST_OBJNAME` 的 pack-1 解析：纯字节操作，不加载 DLL。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_open_probe32.py"
        spec = importlib.util.spec_from_file_location("_probe32", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    @staticmethod
    def _block(name: str, chars: int = 257) -> bytes:
        raw = name.encode("utf-16-le")
        return raw + b"\x00" * (chars * 2 - len(raw))

    def test_struct_size_is_pack1(self):
        # wcNameStr: ushort[257] 按 pack 1 排布 = 514 字节，无对齐填充
        self.assertEqual(self.mod.OBJNAME_CHARS, 257)
        self.assertEqual(self.mod.ST_OBJNAME_SIZE, 514)

    def test_decode_trims_at_nul(self):
        self.assertEqual(self.mod.decode_objname(self._block("ProgPou")), "ProgPou")

    def test_decode_handles_chinese(self):
        # 实测过中文 POU 名（二元一次方程 / 起保停 / 三角函数），UTF-16LE 必须能解
        self.assertEqual(self.mod.decode_objname(self._block("二元一次方程")), "二元一次方程")

    def test_decode_rejects_short_block(self):
        with self.assertRaises(ValueError):
            self.mod.decode_objname(b"\x00" * 10)

    def test_read_objnames_strides_by_struct_size(self):
        # 两个元素紧邻排布，步长必须是 514 而不是自然对齐后的其它值
        blob = self._block("ProgPou") + self._block("三角函数")
        buffer = ctypes.create_string_buffer(blob, len(blob))
        got = self.mod.read_objnames(ctypes.addressof(buffer), 2)
        self.assertEqual(got, ["ProgPou", "三角函数"])

    def test_read_objnames_empty_count(self):
        self.assertEqual(self.mod.read_objnames(0, 0), [])


class GXW3ExportTests(unittest.TestCase):
    """`ExportUsedDeviceAndLabel` 的输出解析：纯文本处理，不加载 DLL。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_open_probe32.py"
        spec = importlib.util.spec_from_file_location("_probe32_export", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.path = path
        cls.src = path.read_text(encoding="utf-8")

    SAMPLE = (
        '{"Records":['
        '{"Name":"X0","Device":"X0","AccessType":1,"DataName":"ProgPou"},'
        '{"Name":"Y0","Device":"Y0","AccessType":2,"DataName":"ProgPou"},'
        '{"Name":"SM8000","Device":"SM8000","AccessType":1,"DataName":"三角函数","Comment":"始终ON"}'
        ']}'
    )

    def test_parses_json_records(self):
        got = self.mod.parse_used_devices(self.SAMPLE)
        self.assertEqual(len(got), 3)
        self.assertEqual(got[0]["Device"], "X0")

    def test_tolerates_bom_and_whitespace(self):
        got = self.mod.parse_used_devices("\ufeff\n  " + self.SAMPLE + "  \n")
        self.assertEqual(len(got), 3)

    def test_returns_empty_on_non_json(self):
        # 导出的扩展名是调用方给的，内容可能是别的格式；不能抛异常
        self.assertEqual(self.mod.parse_used_devices("Name,Device\nX0,1\n"), [])

    def test_returns_empty_when_records_missing(self):
        self.assertEqual(self.mod.parse_used_devices('{"Other":[]}'), [])

    def test_summarize_groups_by_pou(self):
        lines = self.mod.summarize_used_devices(self.mod.parse_used_devices(self.SAMPLE))
        joined = "\n".join(lines)
        self.assertIn("ProgPou", joined)
        self.assertIn("三角函数", joined)
        self.assertIn("始终ON", joined)

    def test_export_is_opt_in(self):
        # 默认路径必须严格只读：不给 --export-devices 就不导出任何文件
        self.assertIn('"--export-devices"', self.src)
        self.assertRegex(self.src, r'"--export-devices"[^)]*default=None')
        self.assertIn("VTBL_EXPORT_USED_DEVICE_AND_LABEL = 95", self.src)


class GXW3XmlExportTests(unittest.TestCase):
    """PLCopen XML 导出的内容判定与指令表解析：纯文本处理，不加载 DLL。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_open_probe32.py"
        spec = importlib.util.spec_from_file_location("_probe32_xml", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.src = path.read_text(encoding="utf-8")

    FILLED = (
        '<project><types><pous><pou name="ProgPou"><body><ld>'
        '<bodyMLD>'
        '<instruction step="0" content="LD SM8013" />'
        '<instruction step="2" content="OUT Y0" />'
        '<instruction step="4" content="CALL P0" />'
        '<instruction step="6" content="FEND" />'
        '<instruction step="8" content="P0" />'
        '<instruction step="10" content="ADPRW K1 H0F K0 K8 X0 M0;*写入从站" />'
        '<instruction step="12" content=";[Title]工位一" />'
        '<instruction step="14" content="END" />'
        '</bodyMLD></ld></body></pou></pous></types></project>'
    )
    EMPTY = (
        '<project><types><pous><pou name="ProgPou"><body><ld>'
        '<bodyMLD />'
        '</bodyMLD></ld></body></pou></pous></types></project>'
    )

    def test_extracts_instruction_contents(self):
        got = self.mod.parse_plcopen_instructions(self.FILLED)
        self.assertEqual(len(got), 8)
        self.assertEqual(got[0], "LD SM8013")

    def test_counts_only_real_instructions(self):
        # 注释行（以 ; 开头）和指针标号（P0）都不算指令
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(self.FILLED))
        self.assertEqual(info["count"], 6)

    def test_pointer_label_is_not_a_mnemonic(self):
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(self.FILLED))
        self.assertNotIn("P0", info["instructions"])

    def test_ld_is_not_mistaken_for_l_device(self):
        # 回归：整行扫设备正则会把 LD 匹配成 L + D（D 是十六进制数字）
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(self.FILLED))
        self.assertNotIn("L", info["devices"])
        self.assertEqual(info["devices"]["SM"], 1)
        self.assertEqual(info["devices"]["Y"], 1)

    def test_functional_excludes_basic_but_keeps_fend(self):
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(self.FILLED))
        self.assertNotIn("LD", info["functional"])
        self.assertNotIn("OUT", info["functional"])
        self.assertIn("FEND", info["functional"])   # golden 口径把它算功能指令
        self.assertIn("CALL", info["functional"])
        self.assertIn("ADPRW", info["functional"])

    def test_device_from_instruction_operands(self):
        # ADPRW 的操作数 X0/M0 也要算进来，这是 XML 通道比 LD 文本多看到的部分
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(self.FILLED))
        self.assertEqual(info["devices"]["X"], 1)
        self.assertEqual(info["devices"]["M"], 1)

    def test_summarize_detects_filled_body(self):
        stats = self.mod.summarize_plcopen_xml(self.FILLED)
        self.assertEqual(stats["body_total"], 1)
        self.assertEqual(stats["body_filled"], 1)
        self.assertEqual(stats["pou_count"], 1)

    def test_summarize_detects_empty_body(self):
        # 未转换工程：返回码 0 但每个 POU 都是空 bodyMLD，必须能识别出来
        stats = self.mod.summarize_plcopen_xml(self.EMPTY)
        self.assertEqual(stats["body_total"], 1)
        self.assertEqual(stats["body_filled"], 0)

    def test_judge_flags_unconverted_project(self):
        verdict = self.mod.judge_plcopen_export(self.mod.summarize_plcopen_xml(self.EMPTY))
        self.assertIn("未转换", verdict)
        self.assertIn("RebuildProject", verdict)

    def test_judge_accepts_filled_project(self):
        verdict = self.mod.judge_plcopen_export(self.mod.summarize_plcopen_xml(self.FILLED))
        self.assertIn("成功", verdict)

    def test_xml_export_is_opt_in(self):
        self.assertIn('"--export-xml"', self.src)
        self.assertRegex(self.src, r'"--export-xml"[^)]*default=None')
        self.assertIn("VTBL_EXPORT_PROJECT_XML = 24", self.src)

    def test_unescapes_xml_entities(self):
        # 比较指令在 XML 里是 LD&gt; X0，不反转义会得到 LD&gt 这种假助记符
        xml = ('<bodyMLD>'
               '<instruction step="0" content="LD&gt; X0" />'
               '<instruction step="2" content="AND&lt; M0" />'
               '</bodyMLD>')
        info = self.mod.summarize_instructions(
            self.mod.parse_plcopen_instructions(xml))
        self.assertEqual(info["functional"], ["AND<", "LD>"])

    def test_interrupt_label_is_not_a_mnemonic(self):
        # I2 是中断指针标号（后面跟 IRET），不是指令
        info = self.mod.summarize_instructions(["I2", "LD X0", "IRET"])
        self.assertNotIn("I2", info["instructions"])
        self.assertIn("IRET", info["functional"])
        self.assertEqual(info["count"], 2)

    def test_fb_interface_declaration_excluded(self):
        # FB 工程里混进 `EN IN:BOOL`、`输入X IN:REAL` 这种接口声明，不是指令
        info = self.mod.summarize_instructions(
            ["LD SM8000", "EN IN:BOOL", "输入X IN:REAL", "ENO OUT:BOOL", "END"])
        self.assertEqual(info["count"], 2)
        self.assertEqual(info["functional"], [])
        self.assertNotIn("EN", info["instructions"])


class BatchExportTests(unittest.TestCase):
    """`gxw3_export_all32.py` 的解析与判定：纯字符串处理，不跑子进程。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_export_all32.py"
        spec = importlib.util.spec_from_file_location("_batch32", path)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.src = path.read_text(encoding="utf-8")

    OK_OUTPUT = """OpenProject hr=0x00000000 rc=0 只读=1 耗时 5.4s
ExportProjectXml hr=0x00000000 rc=0 导出错误=0
  bodyMLD  1/1 有内容
  指令     11 条；功能指令 ADPRW
CloseProject hr=0x00000000 rc=0"""

    PARTIAL_OUTPUT = """OpenProject hr=0x00000000 rc=0 只读=1 耗时 11.6s
ExportProjectXml hr=0x00000001 rc=6401 导出错误=0
  bodyMLD  2/3 有内容
  指令     18 条；功能指令 DCOS, DSIN
CloseProject hr=0x00000000 rc=0"""

    def test_parses_elapsed_and_rc(self):
        got = self.mod.parse_output(self.OK_OUTPUT)
        self.assertTrue(got["opened"])
        self.assertEqual(got["elapsed"], 5.4)
        self.assertEqual(got["export_rc"], 0)

    def test_parses_body_and_instructions(self):
        got = self.mod.parse_output(self.OK_OUTPUT)
        self.assertEqual((got["body_filled"], got["body_total"]), (1, 1))
        self.assertEqual(got["functional"], ["ADPRW"])

    def test_judges_clean_success(self):
        self.assertEqual(self.mod.judge(self.mod.parse_output(self.OK_OUTPUT)), "成功")

    def test_judges_partial_body_export(self):
        # 实测过：hr=S_FALSE(1) + rc=0x1901 + 导出错误=0，但 bodyMLD 2/3
        got = self.mod.parse_output(self.PARTIAL_OUTPUT)
        verdict = self.mod.judge(got)
        self.assertIn("部分 POU 正文为空", verdict)
        self.assertIn("2/3", verdict)

    def test_judges_unconverted_project(self):
        empty = self.OK_OUTPUT.replace("bodyMLD  1/1 有内容", "bodyMLD  0/1 有内容")
        self.assertIn("未转换", self.mod.judge(self.mod.parse_output(empty)))

    def test_judges_open_failure(self):
        self.assertEqual(self.mod.judge(self.mod.parse_output("FAIL：文件不存在")), "打开失败")

    def test_judges_export_failure_with_the_real_rc(self):
        """导出没成功时要说清 `rc`，不能只说「正文状态未知」。

        实测（2026-11-30，本机重导 `三菱FB.gx3`）：`ExportProjectXml hr=1 rc=6400`，
        探针打的是「FAIL：rc=6400 但文件未生成或为空」。批处理层原来把这条换成
        「正文状态未知」——**最有用的一句被删了**，读的人会去查正文解析。
        """
        output = """OpenProject hr=0x00000000 rc=0 只读=1 耗时 5.8s
ExportProjectXml hr=0x00000001 rc=6400 导出错误=0
  FAIL：rc=6400 但文件未生成或为空 -> x.xml
CloseProject hr=0x00000000 rc=0"""
        verdict = self.mod.judge(self.mod.parse_output(output))
        self.assertIn("6400", verdict)
        self.assertIn("导出没生成文件", verdict)
        self.assertNotIn("正文状态未知", verdict)

    def test_unparsed_output_still_says_unknown(self):
        """认不出 `bodyMLD` 行、但导出没报错——这时「状态未知」才是对的。"""
        output = """OpenProject hr=0x00000000 rc=0 只读=1 耗时 5.0s
ExportProjectXml hr=0x00000000 rc=0 导出错误=0
CloseProject hr=0x00000000 rc=0"""
        self.assertEqual(self.mod.judge(self.mod.parse_output(output)), "正文状态未知")

    def test_missing_fields_stay_none(self):
        # 认不出就留空，不猜
        got = self.mod.parse_output("完全无关的输出")
        self.assertFalse(got["opened"])
        self.assertIsNone(got["elapsed"])
        self.assertIsNone(got["body_filled"])

    def test_requires_explicit_yes(self):
        self.assertIn('"--yes"', self.src)
        self.assertIn("预演模式", self.src)

    def test_rejects_64bit_host(self):
        self.assertIn("sys.maxsize > 2**32", self.src)
        self.assertIn("return 4", self.src)

    def test_delegates_to_probe_script(self):
        # 安全闸不在这里重复实现，一律委托给探测脚本
        self.assertIn("gxw3_open_probe32.py", self.src)
        self.assertIn("subprocess.run", self.src)


class GXW3BuildTests(unittest.TestCase):
    """第 6 层（编译 / 重建 / 另存）的开关纪律。

    这一层会写文件，所以护栏重点不是"能不能编译"，而是"默认绝不能写"：
    开关必须显式、写权限只给 %TEMP% 副本、原件指纹前后必须一致。
    真正的编译结果只能在 32 位宿主 + 装了 GX Works3 的机器上验，这里只验纪律。
    """

    @classmethod
    def setUpClass(cls):
        cls.script = Path(__file__).resolve().parents[1] / "scripts" / "gxw3_open_probe32.py"
        cls.src = cls.script.read_text(encoding="utf-8")

    def _run(self, *extra):
        # --file 指向脚本自身即可：参数校验发生在文件检查与 64 位检查之前，
        # 这里要验的就是参数校验，不需要真工程。
        return subprocess.run(
            [sys.executable, "-B", str(self.script), "--file", str(self.script), *extra],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )

    def test_save_copy_requires_build(self):
        # 没编译就保存，等于把原样副本复制一份，没有意义，直接拒绝
        done = self._run("--yes", "--save-copy", "somewhere")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--save-copy 必须和", done.stdout)

    def test_build_and_rebuild_are_exclusive(self):
        done = self._run("--yes", "--build", "--rebuild", "1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("只能选一个", done.stdout)

    def test_default_run_stays_readonly(self):
        """默认跑（不给 `--yes`）必须停在预演，一次 DLL 都不加载。

        ## 为什么按宿主分两支

        位数闸 `if sys.maxsize > 2**32: return 4` **只在 64 位宿主上存在**。
        原来这里写死「`rc` 必须是 4」，在包内 32 位 Python 下跑全量回归就假红：

        ```
        AssertionError: 3 != 4
        ```

        3 不是「没退 4」，而是**它已经真去加载 `GXW3Call.dll`、调了
        `OpenProject`**（返回「没拿到有效 callid」）。那正是这条用例**不该**有的
        副作用——用 32 位宿主去验「64 位宿主会拦住」，验的是另一台机器的行为。

        所以两支各断言**那台机器上真实存在的**那道闸：64 位看 `rc == 4` 与
        「64 位」提示；32 位不给 `--yes`，看它停在预演、明确说「原件不会被写入」。
        """
        if sys.maxsize > 2**32:
            done = self._run("--yes")
            self.assertEqual(done.returncode, 4)
            self.assertIn("64 位", done.stdout)
            return
        # 32 位宿主：位数闸不适用，改用「不给 --yes」验同一件事——不碰引擎。
        preview = self._run()
        self.assertEqual(preview.returncode, 0)
        self.assertIn("预演模式", preview.stdout)
        self.assertIn("原件不会被写入", preview.stdout)

    def test_preview_warns_before_writing(self):
        # 预演里必须明确写出"会写副本"，不能悄悄写
        self.assertIn("会在副本上编译，会写副本", self.src)
        self.assertIn("只写 %TEMP% 下的副本，原件不打开", self.src)

    def test_save_copy_flag_is_optional(self):
        # 不给 --save-copy 就不保存：副本随临时目录一起删，不留垃圾
        self.assertIn("不给 --save-copy 就不保存", self.src)

    def test_build_reads_three_counters(self):
        # 返回码不当结论，error/warning/checkWarning 三个计数才是内容
        self.assertIn(
            "byref(errors), byref(warnings), byref(check_warnings)", self.src
        )
        self.assertIn("错误 {errors.value} ｜ 警告 {warnings.value}", self.src)
        # 三个计数必须进 summary，供批量脚本分级
        for key in ("errors", "warnings", "check_warnings", "build_rc"):
            with self.subTest(key=key):
                self.assertIn(f'summary["{key}"]', self.src)

    def test_compiled_state_probed_before_and_after(self):
        # 0 → 1 才是"编译真的生效"的独立证据，不能只看返回码
        self.assertIn("IsProjectCompiled(前)", self.src)
        self.assertIn("IsProjectCompiled(后)", self.src)
        self.assertIn("编译状态 0 → 1", self.src)


class GXW3WriteCapabilityTests(unittest.TestCase):
    """写能力审计：**接口层面写方法是存在的**，所以护栏必须是代码级的。

    这一组测试的存在理由，本身就是结论：如果接口根本没有写方法，就不需要
    这些断言；正因为 `DeviceWriteOpen/Run/Close`（槽 88/89/90）和
    `Download`（槽 142）都真实存在，"不写值到真机"才必须靠代码纪律来保证。
    """

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.script = root / "scripts" / "gxw3_open_probe32.py"
        cls.src = cls.script.read_text(encoding="utf-8")
        cls.catalog = (root / "references" / "open-interface-catalog.md").read_text(
            encoding="utf-8"
        )

    def test_catalog_really_has_write_methods(self):
        # 这是"护栏为什么必须存在"的依据。目录页要是丢了这些条目，
        # 下面几条断言就变成空转，所以先钉住目录本身。
        for name in ("DeviceWriteOpen", "DeviceWriteRun", "DeviceWriteClose", "Download"):
            with self.subTest(name=name):
                self.assertIn(name, self.catalog)

    def test_probe_never_defines_write_slots(self):
        for name in (
            "VTBL_DOWNLOAD",
            "VTBL_DEVICE_WRITE_OPEN",
            "VTBL_DEVICE_WRITE_RUN",
            "VTBL_DEVICE_WRITE_CLOSE",
            "VTBL_SET_CONNECTION_LIST",
            "VTBL_SET_DEFAULT_CONNECTION",
        ):
            with self.subTest(name=name):
                self.assertNotIn(f"{name} =", self.src)

    def test_probe_never_calls_write_slots(self):
        used = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", self.src))
        forbidden = {
            "VTBL_DOWNLOAD",
            "VTBL_DEVICE_WRITE_OPEN",
            "VTBL_DEVICE_WRITE_RUN",
            "VTBL_DEVICE_WRITE_CLOSE",
            "VTBL_SET_CONNECTION_LIST",
            "VTBL_SET_DEFAULT_CONNECTION",
        }
        self.assertFalse(used & forbidden, f"出现写类调用：{used & forbidden}")

    def test_no_plc_address_parameters(self):
        # 脚本不接受任何 PLC 地址/端口参数，从接口上就堵住"顺手连真机"
        for token in ('"--ip"', '"--host"', '"--port"', '"--plc-address"'):
            with self.subTest(token=token):
                self.assertNotIn(token, self.src)

    def test_read_device_random_is_the_only_device_api(self):
        # 碰软元件值的只允许只读家族：`ReadDeviceRandom`（槽 23）与
        # `DeviceReadOpen/Run/Close`（槽 85/86/87）。写族
        # （`DeviceWriteOpen/Run/Close`、`Download`）一个都不许出现。
        # 注意 VTBL_EXPORT_USED_DEVICE_AND_LABEL 名字里也有 DEVICE，但它是
        # 导出清单、不读写运行时值，所以按"是否碰值"而不是按名字筛。
        used = set(re.findall(r"slot\([^,]+,\s*(VTBL_[A-Z_]+)\)", self.src))
        value_slots = {
            name for name in used
            if "DEVICE" in name and not name.startswith("VTBL_EXPORT")
        }
        self.assertFalse([name for name in value_slots if "WRITE" in name],
                         f"出现写设备调用：{value_slots}")
        for name in value_slots:
            self.assertTrue(
                name == "VTBL_READ_DEVICE_RANDOM" or name.startswith("VTBL_DEVICE_READ_"),
                f"出现只读家族以外的设备调用：{name}")


class ChannelStateTests(unittest.TestCase):
    """「能不能读 .gx3」要有一个说得出**通道**的答案（1.152.41）。

    ## 这条防的是什么

    `check_mitsubishi_tools.py` 的结论原来只有一句
    `可用（至少有 GX Works）`——它回答的是「本机装没装 GX Works」。
    可用户真正要问的是「能不能读 .gx3」，那要走 MCP（五个 server）或离线容器。
    2026-11-30 实测：GX Works 在位、结论「可用」，而五个 MCP server 缺四个，
    `mitsubishi_mcp_cli.py` 一律报「缺件」。**两个工具对同一个问题各给一个答案**，
    用户按「可用」去读，撞墙。

    现在结论句只说它真正证明的事，通道状态单列一行；架构不匹配时也给下一步
    （`gxw3_open_probe32.py` 必须在同架构宿主下跑）。
    """

    @staticmethod
    def _module():
        script = (
            Path(__file__).resolve().parents[1] / "scripts" / "check_mitsubishi_tools.py"
        )
        spec = importlib.util.spec_from_file_location("tool_probe_channels", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_present_and_missing_are_split(self):
        module = self._module()
        state = module.channel_state(
            {"a": True, "b": False, "c": True}, Path("/nowhere"))
        self.assertEqual(state["mcp_present"], ["a", "c"])
        self.assertEqual(state["mcp_missing"], ["b"])

    def test_offline_container_follows_the_package(self):
        """离线容器那条通道看的是包内有没有 `gx3_container.py`。"""
        module = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "scripts").mkdir()
            self.assertFalse(module.channel_state({}, root)["offline_container"])
            (root / "scripts" / "gx3_container.py").write_text("", encoding="utf-8")
            self.assertTrue(module.channel_state({}, root)["offline_container"])

    def test_arch_mismatch_gives_the_32bit_route(self):
        """`不匹配` 后面必须跟下一步——只说约束不说做法，等于把搜索留给用户。"""
        module = self._module()
        advice = module.arch_advice({"host_compatible": False, "arch": "x86"})
        self.assertIn("gxw3_open_probe32.py", advice)
        self.assertIn("x86", advice)

    def test_matching_arch_says_nothing(self):
        module = self._module()
        self.assertEqual(module.arch_advice({"host_compatible": True}), "")

    def test_no_open_interface_says_nothing(self):
        module = self._module()
        self.assertEqual(module.arch_advice(None), "")

    def test_json_carries_the_channel_state(self):
        """`--json` 也要带通道状态，不然机器调用方还是只能看到「usable」。"""
        module = self._module()
        data = module.probe()
        self.assertIn("channels", data)
        self.assertIn("mcp_present", data["channels"])
        self.assertIn("mcp_missing", data["channels"])
        self.assertIn("offline_container", data["channels"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
