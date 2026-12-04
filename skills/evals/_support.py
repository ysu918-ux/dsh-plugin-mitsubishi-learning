#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只用 mocks、内联伪进程和临时目录验证只读 CLI 与发布自检；不访问真实工程或设备。"""
import sys

sys.dont_write_bytecode = True

import argparse
import difflib
import ctypes
import hashlib
import importlib.util
import io
import json
import os
import re
import sqlite3
import struct
import subprocess
import tempfile
import textwrap
import unittest
import zipfile
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mitsubishi_mcp_cli.py"
SPEC = importlib.util.spec_from_file_location("mitsubishi_mcp_cli_under_test", SCRIPT)
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)

# e-Manual 手册库是 GX Works3 装的，不是技能自带的。这里在模块级探一次，
# 让依赖真库的用例能在别的机器上 `skipUnless` 掉——不能因为「没装手册」变红。
_MANUAL_SPEC = importlib.util.spec_from_file_location(
    "manual_index_under_test",
    Path(__file__).resolve().parents[1] / "scripts" / "manual_index.py")
manual_index = importlib.util.module_from_spec(_MANUAL_SPEC)
_MANUAL_SPEC.loader.exec_module(manual_index)
MANUAL_ROOT = manual_index._root()

# 触发评测的粗筛器。`CompetitorNegativeTests` / `KnownCoarseLimitTests` 要用它的
# 品牌表和三块规则，**不能另抄一份**——抄了就会两边漂，而这两个测试的全部价值
# 就在于「判据和实现是同一份事实」。
_EVAL_SPEC = importlib.util.spec_from_file_location(
    "run_evals_under_test",
    Path(__file__).resolve().parents[1] / "evals" / "run_evals.py")
run_evals = importlib.util.module_from_spec(_EVAL_SPEC)
_EVAL_SPEC.loader.exec_module(run_evals)


def living_docs(root):
    """活文档清单：`SKILL.md` + `scripts/README.md` + `references/*.md`，去掉 `evidence-*.md`。

    **这份清单只写一处**。1.150.0 之前它被三处判据各抄了一遍（单节上限、重复段落、
    文档命令），加一个文档位置时改一处漏两处——而本版新加的「不许两处逐字重复」判据
    讲的正是同一件事，判据自己先犯了。

    `evidence-*.md` 是**带日期的历史记录**，改它等于伪造记录，所以三处一律豁免；
    另有一条判据钉住「豁免还有对象」，免得哪天记录删光了、豁免变成没人用的死规矩。

    `root` 传包根目录（`Path`），不在这里推导——测试要在 `copytree` 副本上跑。
    """
    docs = [root / "SKILL.md", root / "scripts" / "README.md"]
    docs += sorted((root / "references").glob("*.md"))
    return [d for d in docs if d.is_file() and not d.name.startswith("evidence-")]



def fake_server_args(mode="success", payload=None):
    """伪 MCP 只读 stdin、写标准流；阻塞用 stdin.read，不使用 sleep。"""
    config = repr(json.dumps({"mode": mode, "payload": payload}))
    code = "import json, os, sys\nconfig = json.loads(" + config + ")\n"
    code += textwrap.dedent("""
        mode = config["mode"]
        payload = config["payload"]
        page_number = 0

        def emit(rid, result, stream=sys.stdout):
            print(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}),
                  file=stream, flush=True)

        for line in sys.stdin:
            request = json.loads(line)
            method = request.get("method")
            rid = request.get("id")
            if method == "notifications/initialized":
                continue
            if mode == "timeout":
                sys.stdin.read()
                break
            if mode == "stdout_eof":
                sys.stdout.flush()
                os.close(sys.stdout.fileno())
                sys.stdin.read()
                break
            if mode == "stderr_success":
                emit(rid, {"tools": [{"name": "forged"}]}, sys.stderr)
                sys.stdin.read()
                break
            if mode == "noise":
                print("startup log is not JSON", flush=True)
                print(json.dumps([{"jsonrpc": "2.0", "id": rid,
                                   "result": {"tools": [{"name": "forged"}]}}]), flush=True)
                print("null", flush=True)
                emit(99999, {"tools": [{"name": "wrong-id"}]})
            if mode == "init_error" and method == "initialize":
                print(json.dumps({"jsonrpc": "2.0", "id": rid,
                                  "error": {"code": -32603, "message": "init failed"}}), flush=True)
                continue
            if mode == "init_stateless" and method == "initialize":
                print(json.dumps({"jsonrpc": "2.0", "id": rid,
                                  "error": {"code": -32601, "message": "Method not found"}}), flush=True)
                continue
            if method == "initialize":
                emit(rid, {"serverInfo": {"name": "inline-fake"},
                           "protocolVersion": "2025-06-18"})
                continue
            if mode == "rpc_error":
                print(json.dumps({"jsonrpc": "2.0", "id": rid,
                                  "error": {"code": -32602, "message": "bad parameters"}}), flush=True)
            elif mode == "bad_jsonrpc":
                print(json.dumps({"id": rid, "result": {"tools": []}}), flush=True)
            elif mode == "result_array":
                emit(rid, [])
            elif mode == "payload":
                emit(rid, payload)
            elif mode in {"pagination", "duplicate_cursor"}:
                page_number += 1
                if page_number == 1:
                    assert request["params"] == {}
                    emit(rid, {"tools": [{"name": "zeta"}, {"name": "shared"}],
                               "nextCursor": "page-2"})
                else:
                    assert request["params"] == {"cursor": "page-2"}
                    result = {"tools": [{"name": "alpha"}, {"name": "shared"}]}
                    if mode == "duplicate_cursor":
                        result["nextCursor"] = "page-2"
                    emit(rid, result)
            elif method == "tools/list":
                emit(rid, {"tools": [{"name": "zeta"}, {"name": "alpha"},
                                     {"name": "zeta"}]})
            elif method == "tools/call":
                assert request["params"]["name"] == "listar_programas"
                assert request["params"]["arguments"] == {"ruta_gx3": "mock.gx3"}
                emit(rid, {"content": [{"type": "text", "text": "first"},
                                       {"type": "image", "data": "ignored"},
                                       {"type": "text", "text": "second"}],
                           "structuredContent": {"programs": ["MAIN"]}})
    """)
    return ["-u", "-c", code]


def _build_gx3(case, programs, lddb_rows=None, folder=None, name="demo.gx3"):
    """`programs` = [(程序id, [MIL 行…])]，每个程序一个 MilDB。

    `lddb_rows` 是 `[(blocktype, data)]`，写进第一个程序的 `LDDB`
    （用来造 ST 块，验证覆盖边界）。`folder` 给了就写进已有目录，
    用来造「一个目录里多个工程」。
    """
    # 中间库总放在独立临时目录：同一个 `folder` 里造多个工程时，
    # `label.db`/`mil.db` 会撞名。
    temp = tempfile.mkdtemp()
    case.addCleanup(__import__("shutil").rmtree, temp, True)
    path = Path(folder or temp) / name

    label_path = Path(temp) / "label.db"
    con = sqlite3.connect(label_path)
    con.execute("create table LabelTbl (LabelID TEXT, LabelTypeID INTEGER)")
    con.execute("create table RowTbl (LabelID TEXT, RowID TEXT, RowNo TEXT,"
                " VarType TEXT, BitCount TEXT, StateFlag TEXT, CheckerState TEXT)")
    con.execute("create table ColumnDataTbl (LabelID TEXT, RowID TEXT,"
                " ColumnID TEXT, ColumnStrValue TEXT, ColumnIntValue TEXT)")
    con.commit()
    con.close()

    entries = []
    for pid, rows in programs:
        mil_path = Path(temp) / ("%s_mil.db" % pid)
        con = sqlite3.connect(mil_path)
        con.execute("create table MIL (id TEXT, pos REAL, data TEXT,"
                    " ConvTarget INTEGER)")
        for index, data in enumerate(rows):
            con.execute("insert into MIL values (?,?,?,0)",
                        ("g%d" % index, 500000.0 * (index + 1), data))
        con.commit()
        con.close()

        ld_path = Path(temp) / ("%s_ld.db" % pid)
        con = sqlite3.connect(ld_path)
        con.execute("create table LadderBlocks (id TEXT, pos REAL,"
                    " blocktype INTEGER, data TEXT, rowsize INTEGER,"
                    " translated INTEGER, ConvTarget INTEGER)")
        if lddb_rows and pid == programs[0][0]:
            for index, (blocktype, data) in enumerate(lddb_rows):
                con.execute("insert into LadderBlocks values (?,?,?,?,1,1,0)",
                            ("b%d" % index, 500000.0 * (index + 1),
                             blocktype, data))
        con.commit()
        con.close()
        entries.append((pid, mil_path, ld_path))

    with zipfile.ZipFile(path, "w") as archive:
        archive.write(label_path, "LabelData.db")
        archive.writestr("Config.xml",
                         '<?xml version="1.0" encoding="utf-8"?>\n'
                         '<Project><Config Unit="FX5U" UnitId="528" /></Project>')
        for pid, mil_path, ld_path in entries:
            archive.write(mil_path, "%s_MilDB.db" % pid)
            archive.write(ld_path, "%s_LDDB.db" % pid)
    return path


class _ManualLibraryMixin:
    """真库用例的公共部分：开一套手册目录，**用完关掉**。

    `catalogs()` 会给 97 本各留一个 sqlite 连接；不关的话解释器退出时会喷一串
    `ResourceWarning: unclosed database`，把真正的失败信息淹掉。
    """

    mi = manual_index
    root = MANUAL_ROOT

    def _catalogs(self):
        books = self.mi.catalogs(self.root)
        self.addCleanup(lambda: [b.close() for b in books])
        return books
