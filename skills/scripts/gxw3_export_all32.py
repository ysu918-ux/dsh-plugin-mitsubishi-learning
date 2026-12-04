# -*- coding: utf-8 -*-
"""gxw3_export_all32.py — 批量把资料库里的 .gx3 导出成 XML（只读，串行）。

**为什么是串行 + 独立子进程**：上游明确记录「每个打开的工程会起独立的 GX 进程」，
没有公开的批量/并发经验可循。所以这里做最保守的设计：

- **串行**：一次只开一个工程，不并发（并发会同时起多个 GX 实例，行为未知）。
- **每个工程一个子进程**：调用 `gxw3_open_probe32.py`，DLL 崩了只影响那一个，
  整批继续跑。安全闸（临时副本 / 只读 / 隐藏 / 必 Close / 必清理）都在那个脚本里，
  不在这里重复实现。
- **不动原件**：子脚本只碰 `%TEMP%` 下的副本。

必须在 **32 位** Python 里运行（`GXW3Call.dll` 是 PE32）。

用法：
  python gxw3_export_all32.py --xml-dir <目录>                  # 预演，列出工程
  python gxw3_export_all32.py --xml-dir <目录> --yes            # 真的跑
  python gxw3_export_all32.py --xml-dir <目录> --yes --limit 3  # 只跑前 3 个
  python gxw3_export_all32.py --xml-dir <目录> --yes --out result.json

退出码：0 全部成功；3 有工程失败；4 非 32 位宿主；2 参数/目录错误。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# 嵌入版 Python（官方 `embed-win32` 包，带 `python313._pth`）跑脚本时不把脚本目录放进
# `sys.path`，同目录的 `import cli_fail` 会 `ModuleNotFoundError`。这一行必须在它之前。
# 详见 `gxw3_open_probe32.py` 同一处的注释。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402

DEFAULT_ROOT = os.environ.get("MITSUBISHI_ROOT", "D:/PLC/GXwrok")
PROBE = Path(__file__).resolve().parent / "gxw3_open_probe32.py"

RE_ELAPSED = re.compile(r"耗时\s*([\d.]+)s")
RE_EXPORT_RC = re.compile(r"ExportProjectXml hr=0x([0-9A-Fa-f]+)\s+rc=(-?\d+)")
RE_BODY = re.compile(r"bodyMLD\s+(\d+)/(\d+) 有内容")
RE_INSTR = re.compile(r"指令\s+(\d+) 条；功能指令\s*(.*)")
RE_FAIL = re.compile(r"^(FAIL|  FAIL)", re.M)


def collect_projects(root: Path) -> list[Path]:
    """列出根目录下所有 .gx3，按路径排序（顺序稳定，便于对比两次运行）。"""
    return sorted(root.rglob("*.gx3"))


def parse_output(stdout: str) -> dict:
    """从子进程输出里提取结构化结果。

    只认已经实测出现过的行格式；认不出就留空，**不猜**。
    """
    result = {
        "opened": False,
        "elapsed": None,
        "export_rc": None,
        "export_hr": None,
        "body_filled": None,
        "body_total": None,
        "instructions": None,
        "functional": [],
        "failed": bool(RE_FAIL.search(stdout)),
    }
    if "OpenProject hr=0x00000000" in stdout:
        result["opened"] = True
    m = RE_ELAPSED.search(stdout)
    if m:
        result["elapsed"] = float(m.group(1))
    m = RE_EXPORT_RC.search(stdout)
    if m:
        result["export_hr"] = int(m.group(1), 16)
        result["export_rc"] = int(m.group(2))
    m = RE_BODY.search(stdout)
    if m:
        result["body_filled"] = int(m.group(1))
        result["body_total"] = int(m.group(2))
    m = RE_INSTR.search(stdout)
    if m:
        result["instructions"] = int(m.group(1))
        tail = m.group(2).strip()
        result["functional"] = [] if tail in ("", "无") else [
            item.strip() for item in tail.split(",") if item.strip()
        ]
    return result


def judge(row: dict) -> str:
    """给单个工程下一个结论。宁可报可疑，也不假装成功。

    实测校准过的一种情况：`hr=1`（S_FALSE）+ `rc=0x1901` + `导出错误=0`，
    但 `bodyMLD` 少于 POU 数。查下来是那个 POU **本身就是空的**（没写指令），
    不是导出丢内容。所以这里把"部分为空"单独报出来，而不是笼统写"可疑"。
    """
    if not row["opened"]:
        return "打开失败"
    if row["export_rc"] is None:
        return "没有导出结果"
    filled, total = row["body_filled"], row["body_total"]
    rc = row["export_rc"]
    if filled is None:
        # **导出根本没成功时，「正文状态未知」是句废话**：真正的信息是
        # `ExportProjectXml rc=6400`（实测：本机 2026-11-30 重导 `三菱FB.gx3`
        # 就是这个码，文件没生成）。探针已经打了 `FAIL：rc=6400 但文件未生成或为空`，
        # 批处理层把它丢掉、换成「状态未知」，等于把最有用的一句删了。
        if rc not in (None, 0):
            return f"导出没生成文件（ExportProjectXml rc={rc}）"
        return "正文状态未知"
    if filled == 0:
        return f"正文全空（工程未转换）rc={rc}"
    if total is not None and filled < total:
        # 部分 POU 正文为空：可能是空 POU，也可能是导出不完整，需人工确认
        return f"部分 POU 正文为空（{filled}/{total}）rc={rc}"
    if rc != 0:
        return f"正文完整但 rc={rc}（需人工看）"
    return "成功"


def run_one(path: Path, xml_dir: Path, timeout: int) -> dict:
    """跑一个工程：调用探测脚本导出 XML，返回结果行。"""
    started = time.monotonic()
    command = [
        sys.executable, "-B", str(PROBE),
        "--file", str(path), "--yes",
        # **绝对路径**：GX DLL 按自己的工作目录解析相对路径，实测
        # `--export-xml work/xml` 会 `rc=6400` 且不生成文件（1.152.37）。
        # 这里先 resolve，用户怎么打字都不影响。
        "--export-xml", str(xml_dir.resolve()),
    ]
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        stdout, stderr, code = proc.stdout or "", proc.stderr or "", proc.returncode
    except subprocess.TimeoutExpired:
        stdout, stderr, code = "", f"超时 {timeout}s", -1
    wall = time.monotonic() - started

    parsed = parse_output(stdout)
    row = {"path": path.as_posix(), **parsed, "wall": round(wall, 1),
           "exit": code}
    row["verdict"] = judge(row)
    # ok  = 导出的正文可用（非空且能解析）
    # warn = 能用但需要人看一眼（部分 POU 为空 / rc 非 0）
    row["ok"] = (
        row["opened"]
        and row["export_rc"] is not None
        and (row["body_filled"] or 0) > 0
        and code == 0
    )
    row["warn"] = bool(row["ok"] and row["verdict"] != "成功")
    if code != 0:
        row["ok"] = False
        row["verdict"] += f"（子进程退出码 {code}）"
    if not row["ok"] and stderr.strip():
        row["error_tail"] = stderr.strip().splitlines()[-1][:200]
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description="批量导出 .gx3 为 XML（只读，串行）")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--xml-dir", required=True, help="XML 输出目录")
    ap.add_argument("--out", help="结果 JSON 路径（可选）")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 个（0=全部）")
    ap.add_argument("--timeout", type=int, default=120, help="单个工程超时秒数")
    ap.add_argument("--yes", action="store_true", help="确认真的执行")
    version_info.add_version_argument(ap, "gxw3_export_all32.py")
    args = ap.parse_args()

    if sys.maxsize > 2**32:
        print("FAIL：这是 64 位解释器，GXW3Call.dll 是 PE32。")
        print("      请用 32 位 Python（包里不带解释器，见 references/open-interface.md）")
        return 4

    root = Path(args.root)
    if not root.is_dir():
        print(f"FAIL：根目录不存在 {root}")
        return 2
    projects = collect_projects(root)
    if not projects:
        print(f"FAIL：{root} 下没有 .gx3")
        return 2
    if args.limit:
        projects = projects[:args.limit]

    print(f"根目录 {root}")
    print(f"工程 {len(projects)} 个，串行执行，每个独立子进程")
    # 打印解析后的绝对路径：交给 GX DLL 的就是它，用户得看见同一个数
    print(f"XML 输出到 {Path(args.xml_dir).resolve()}")
    print("每个工程都会：复制到 %TEMP% → 只读 + 隐藏打开 → 导出 → CloseProject → 删副本")
    print("原件不会被写入。")
    if not args.yes:
        print("\n预演模式（没有打开任何工程）。确认执行请加 --yes。")
        for path in projects[:5]:
            print(f"  {path.relative_to(root).as_posix()}")
        if len(projects) > 5:
            print(f"  …（还有 {len(projects) - 5} 个）")
        return 0

    xml_dir = Path(args.xml_dir).resolve()
    xml_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    started = time.monotonic()
    for index, path in enumerate(projects, 1):
        rel = path.relative_to(root).as_posix()
        print(f"[{index}/{len(projects)}] {rel} …", end="", flush=True)
        row = run_one(path, xml_dir, args.timeout)
        row["index"] = index
        rows.append(row)
        print(f" {row['verdict']}（{row['wall']}s）")
    total = time.monotonic() - started

    ok = [r for r in rows if r["ok"]]
    bad = [r for r in rows if not r["ok"]]
    warned = [r for r in ok if r.get("warn")]
    elapsed_sum = sum(r["elapsed"] or 0 for r in rows)
    print("\n===== 汇总 =====")
    print(f"工程 {len(rows)} 个 ｜ 成功 {len(ok)} ｜ 其中需人工看 {len(warned)} ｜ 失败 {len(bad)}")
    print(f"总墙钟 {total:.1f}s ｜ 其中 GX 打开累计 {elapsed_sum:.1f}s")
    if rows:
        print(f"平均每工程 {total / len(rows):.1f}s")
    if warned:
        print("需人工看（正文可用但有异常）：")
        for row in warned:
            print(f"  {row['path']} -> {row['verdict']}")
    if bad:
        print("失败清单：")
        for row in bad:
            print(f"  {row['path']} -> {row['verdict']}")
    instructions = sorted({i for r in rows for i in r["functional"]})
    print(f"全库功能指令 {len(instructions)} 种：{', '.join(instructions) or '无'}")

    payload = {
        "root": root.as_posix(),
        "xml_dir": xml_dir.as_posix(),
        "total_projects": len(rows),
        "ok": len(ok),
        "warned": len(warned),
        "failed": len(bad),
        "wall_seconds": round(total, 1),
        "gx_seconds": round(elapsed_sum, 1),
        "functional_instructions": instructions,
        "projects": rows,
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"结果已写入 {args.out}")
    return 0 if not bad else 3


if __name__ == "__main__":
    raise SystemExit(main())
