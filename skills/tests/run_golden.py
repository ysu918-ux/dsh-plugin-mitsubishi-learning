#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三菱 golden 回归：冻结已记录的 gx3 实读事实。

纯文本、标准库；不启动 GX Works、不访问真实工程、不连 PLC。
只防已记录事实退化，不替代原生编译、仿真回读或真机行为。
"""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "golden_gx3_read.json"
MULTI_FIXTURE = HERE / "golden_multi_project.json"


def canonical(data: dict) -> str:
    payload = {k: v for k, v in data.items() if k != "canonical_sha256"}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class GoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_01_schema_and_source(self):
        self.assertEqual(self.data["schema"], "mitsubishi-gx3-golden/1")
        self.assertEqual(self.data["source"], "我的程序/练习1.gx3")
        self.assertEqual(self.data["program_id"], "8a43c97c82d9e68d")

    def test_02_fingerprint_shape(self):
        fp = self.data["fingerprint"]
        self.assertRegex(fp["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(fp["sha256"], "0ec10479c61ca1fa8fc91602f73ea1d3c0c3206d1011a7caab5d736ae33a873f")
        self.assertEqual(fp["size"], 493039)
        for key in ("unchanged", "content_equal", "metadata_equal"):
            self.assertIs(fp[key], True, key)

    def test_03_rung_count_and_end(self):
        read = self.data["read"]
        self.assertEqual(read["tool"], "leer_ld")
        self.assertEqual(len(read["rungs"]), 4)
        self.assertEqual([r["id"] for r in read["rungs"]], ["R1", "R2", "R3", "R4"])
        self.assertIs(read["end_present"], True)

    def test_04_rung_devices(self):
        expected = {
            "R1": (["X0", "X4", "X1", "X5", "X7", "Y2", "Y0"], "Y0"),
            "R2": (["X2", "X4", "X3", "X5", "X7", "Y3", "Y1"], "Y1"),
            "R3": (["X10", "X6", "Y2"], "Y2"),
            "R4": (["X11", "X6", "Y3"], "Y3"),
        }
        for rung in self.data["read"]["rungs"]:
            devices, output = expected[rung["id"]]
            with self.subTest(rung=rung["id"]):
                self.assertEqual(rung["devices"], devices)
                self.assertEqual(rung["output"], output)

    def test_05_cross_reference_y0(self):
        xref = self.data["read"]["xref_y0"]
        self.assertEqual(xref["filter"], "Y0")
        self.assertEqual(xref["rung"], "R1")
        self.assertEqual(set(xref["roles"]), {"coil", "contact"})

    def test_06_revisar_ld_no_problems(self):
        text = self.data["read"]["revisar_ld"]
        self.assertIn("Sin problemas", text)
        self.assertIn("4 renglones", text)
        self.assertIn("0 lineas ST", text)

    def test_07_labels_no_user_labels(self):
        self.assertIn("no tiene etiquetas", self.data["read"]["labels"])

    def test_08_baseline_counts(self):
        base = self.data["baseline"]
        self.assertEqual(base["gx3_projects"], 23)
        self.assertEqual(base["programs"], 29)
        self.assertEqual(base["ld_programs"], 29)
        self.assertEqual(base["st_programs"], 0)
        self.assertEqual(base["parse_errors"], 0)
        self.assertEqual(base["revisar_no_hints"], 21)
        self.assertEqual(base["revisar_hints"], 8)

    def test_09_tool_counts(self):
        counts = self.data["tool_counts"]
        self.assertEqual(counts, {
            "gx3": 15, "bridge": 7, "gxworks2": 51,
            "multiplc": 52, "agent_check": 53, "agent_smoke": 54,
        })

    def test_10_verification_layer(self):
        layer = self.data["verification"]
        self.assertEqual(layer["reached"], "read_only_project")
        for item in ("native_compile", "simulation_readback", "real_machine"):
            self.assertIn(item, layer["not_reached"])
        self.assertNotIn("native_compile", layer["reached"])

    def test_11_canonical_determinism(self):
        digest = hashlib.sha256(canonical(self.data).encode("utf-8")).hexdigest()
        self.assertRegex(self.data["canonical_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(digest, self.data["canonical_sha256"])


class MultiProjectGoldenTests(unittest.TestCase):
    """多工程 golden：冻结三类语法的实读事实。

    fixture 由 `record_golden_multi.py` 录制。**重录 = 接受当前解析为新基准**，
    只在确认解析正确时才重跑；解析退化被"重新录制"掩盖就失去意义。

    口径：`devices` 只统计触点与线圈，不含功能指令的操作数
    （所以 `通信.gx3` 里 ADPRW 的 X0/Y0/M0 不计入）。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(MULTI_FIXTURE.read_text(encoding="utf-8"))
        cls.by_path = {p["path"]: p for p in cls.data["projects"]}

    def test_12_schema_and_targets(self):
        self.assertEqual(self.data["schema"], "mitsubishi-gx3-golden-multi/1")
        self.assertEqual(
            list(self.by_path),
            ["ModbusRtu/通信.gx3", "我的程序/模拟量输入.gx3", "三菱程序/三菱子程序.gx3"],
        )
        for proj in self.data["projects"]:
            self.assertTrue(proj["purpose"], proj["path"])

    def test_13_fingerprints(self):
        expected = {
            "ModbusRtu/通信.gx3": (
                "14bacbecdfa28629b1c65be793a40b310602852a709deaf5f944b6926a9c1967", 481947),
            "我的程序/模拟量输入.gx3": (
                "ed4c940ebd95a583d6dec4e0e04c97fb6a210413721bbfc7d62624941d6df3fa", 492502),
            "三菱程序/三菱子程序.gx3": (
                "53e4329dd0588d562dae3ccc0a092a6adc3b0bc7779c56598bfc66a4805b3c03", 503203),
        }
        for path, (sha, size) in expected.items():
            proj = self.by_path[path]
            with self.subTest(path=path):
                self.assertRegex(proj["sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(proj["sha256"], sha)
                self.assertEqual(proj["size"], size)

    def test_14_program_shape(self):
        for path, proj in self.by_path.items():
            with self.subTest(path=path):
                self.assertEqual(len(proj["programs"]), 1)
                prog = proj["programs"][0]
                self.assertEqual(prog["kind"], "LD")
                self.assertRegex(prog["id"], r"^[0-9a-f]{16}$")
                self.assertIs(prog["end_present"], True)

    def test_15_rung_counts(self):
        expected = {
            "ModbusRtu/通信.gx3": 3,
            "我的程序/模拟量输入.gx3": 1,
            "三菱程序/三菱子程序.gx3": 8,
        }
        for path, rungs in expected.items():
            with self.subTest(path=path):
                self.assertEqual(self.by_path[path]["programs"][0]["rungs"], rungs)

    def test_16_instruction_sets(self):
        expected = {
            "ModbusRtu/通信.gx3": ["ADPRW"],
            "我的程序/模拟量输入.gx3": ["DEDIV", "INT2FLT", "MOV"],
            "三菱程序/三菱子程序.gx3": ["CALL", "FEND", "SRET"],
        }
        for path, ins in expected.items():
            with self.subTest(path=path):
                self.assertEqual(self.by_path[path]["programs"][0]["instructions"], ins)

    def test_17_verification_and_canonical(self):
        layer = self.data["verification"]
        self.assertEqual(layer["reached"], "read_only_project")
        for item in ("native_compile", "simulation_readback", "real_machine"):
            self.assertIn(item, layer["not_reached"])
        digest = hashlib.sha256(canonical(self.data).encode("utf-8")).hexdigest()
        self.assertEqual(digest, self.data["canonical_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
