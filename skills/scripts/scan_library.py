#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_library.py — 资料库全库索引（只读）。

对资料库里每个 .gx3 取一次程序清单，再核一遍文件指纹。输出 Markdown 表或 JSON。

**两条通道，逐行标明走了哪条**：

- `mcp`：只读 MCP CLI 的 `listar_programas`（第三方解析器，验证层第 5 层）。
- `container`：离线容器 `gx3_container.py`（ZIP + 内部 SQLite，不装 GX Works3、
  不调 DLL、不需要 MCP）。**这是 MCP 缺件时的降级通道**。

默认 `--channel auto`：先试 MCP，失败才走容器，并把 MCP 的失败原因留在
`mcp_error` 里——**降级不许把「MCP 坏了」这件事吃掉**，否则下次没人知道要修它。

两条通道的「程序条目」**口径不同**：MCP 给 POU 清单（带类型名），容器只认
`{程序id}_MilDB.db` / `_LDDB.db` 这类内部条目（id + 块数），且**读不到 ST 块与
FB 体**。本机 23 个工程上两边都是 29 条，但那是实测巧合，不是定义等价。

不写任何 .gx3，不改资料库；只读工程 + 读文件元数据。

用法：
  python scan_library.py                        # 默认扫 D:/PLC/GXwrok
  python scan_library.py --root D:/PLC/GXwrok
  python scan_library.py --json                 # 机器可读
  python scan_library.py --out index.md         # 另存 Markdown
  python scan_library.py --channel container    # 强制走离线容器（不碰 MCP）
  python scan_library.py --channel mcp          # 强制只走 MCP（缺件就报错，不降级）
  python scan_library.py --check                # 只核对索引是否过期（不调 MCP，秒级）

退出码：0 全部成功；3 有工程读取失败；2 根目录不存在或索引缺失；
        4（仅 --check）索引与资料库不一致。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

# 嵌入版 Python 不把脚本目录放进 `sys.path`；同目录导入前先补。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402
import version_info  # noqa: E402

DEFAULT_ROOT = "D:/PLC/GXwrok"
CLI = Path(__file__).resolve().parent / "mitsubishi_mcp_cli.py"
CONTAINER = Path(__file__).resolve().parent / "gx3_container.py"
DEFAULT_INDEX = Path(__file__).resolve().parent.parent / "references" / "library-index.md"

#: 通道名。**逐行记录**，不是全局开关：`auto` 下同一批工程可能一部分走 MCP、
#: 一部分走容器（MCP 缺件、或某个工程被第三方解析器读崩）。
CHANNELS = ("mcp", "container")

# 索引页「二、工程清单」的数据行：| 名称 | `目录` | 程序数 | 大小 KB | `sha12` |
INDEX_ROW = re.compile(
    r"^\|\s*(?P<name>[^|]+?)\s*\|\s*`(?P<dir>[^`]+)`\s*\|\s*(?P<count>\d+)\s*\|"
    r"\s*(?P<size>\d+)\s*KB\s*\|\s*`(?P<sha>[0-9a-f]{12})`\s*\|\s*$",
    re.M,
)


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read_programs_mcp(path: Path, timeout: int = 60) -> dict:
    """走 MCP 通道：调只读 CLI 取程序清单。返回 {ok, programs, error}。"""
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI),
                "gx3-read",
                "--file",
                str(path),
                "--tool",
                "listar_programas",
                "--timeout",
                str(timeout),
            ],
            capture_output=True,
            text=True,
            timeout=timeout + 30,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "programs": [], "error": "子进程超时"}

    raw = (proc.stdout or "").strip()
    if not raw:
        return {
            "ok": False,
            "programs": [],
            "error": f"无输出（exit={proc.returncode}）{(proc.stderr or '')[:120]}",
        }
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "programs": [], "error": "输出不是 JSON"}

    if not data.get("ok"):
        return {
            "ok": False,
            "programs": [],
            "error": str(data.get("error") or data.get("text") or "CLI 报错")[:160],
        }

    text = data.get("text") or ""
    programs = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2:
            programs.append({"id": parts[0], "kind": parts[1]})

    integrity = data.get("integrity") or {}
    return {
        "ok": True,
        "programs": programs,
        "unchanged": bool(integrity.get("unchanged")),
        "error": None,
    }


def container_kind(kinds: dict) -> str:
    """从容器给的块类型计数推一个程序类型标签。

    ## 为什么不是一律写 `container`

    容器**看得见块类型**（`blocktype` 1/2 就是 ST 块，见 `gx3_container.BLOCK_KINDS`），
    只是**读不到 ST 正文**。一律把类型列写成 `container`，等于把「这是 LD 程序」
    这条真信息扔掉，索引的可比性就没了——而这一页原本就是拿 MCP 的 `LD`/`ST`
    在跟官方通道对账的。

    所以这里给出类型，由调用方加「（容器）」后缀标明**来源**：类型是真的，
    但它来自块类型推断，不是 MCP 的 POU 类型名。
    """
    tags = sorted({str(k).upper() for k in kinds if str(k).lower() != "end"})
    if not tags:
        return "?"
    return "+".join(tags)


def read_programs_container(path: Path, timeout: int = 180) -> dict:
    """走离线容器通道：`gx3_container.py --list --json`。

    ## 为什么要有这条

    `SKILL.md` 把「文件数、工程数」的现场计数权交给了本脚本（「一律以
    `scripts/scan_library.py` 现场输出为准」）。可它原来只有 MCP 一条路：MCP
    缺件时 **23 个工程全报 `缺件：python.exe`、退出码 3**——一个用来数数的工具，
    在最需要数数的时候一个数都给不出，而包里明明有一条不依赖 MCP 的通道。

    ## 口径差异（写在这里，不许含糊）

    容器数的是 `{程序id}_MilDB.db` / `_LDDB.db` 这类内部条目，**读不到 ST 块与
    FB 体**（见 `SKILL.md`「读得到 ≠ 读懂了」）。所以它的「程序条目」与 MCP 的
    POU 清单**不是同一个定义**，只是本机 23 个工程上恰好都是 29 条。要 POU
    类型名只能走 MCP 或官方通道。

    完整性自己核：读之前算一次 SHA-256、读之后再算一次，**不假设**第三方/容器
    读操作不会碰文件。
    """
    before = sha256(path)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(CONTAINER),
                "--project",
                str(path),
                "--list",
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "programs": [], "error": "容器通道超时"}

    raw = (proc.stdout or "").strip()
    if not raw:
        return {
            "ok": False,
            "programs": [],
            "error": f"容器通道无输出（exit={proc.returncode}）"
                     f"{(proc.stderr or '')[:120]}",
        }
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "programs": [], "error": "容器通道输出不是 JSON"}

    progs = data.get("programs")
    if not isinstance(progs, dict):
        return {"ok": False, "programs": [],
                "error": "容器通道的 programs 不是 {id: {...}} 形状"}

    after = sha256(path)
    return {
        "ok": True,
        "programs": [
            {"id": pid, "kind": container_kind((info or {}).get("kinds") or {})}
            for pid, info in progs.items()
        ],
        "unchanged": before == after,
        "error": None,
        "unit": (data.get("meta") or {}).get("unit"),
    }


def read_programs(path: Path, timeout: int = 60, channel: str = "auto") -> dict:
    """按通道取程序清单。

    `auto` 先 MCP、失败才走容器，但**必须把 MCP 的失败原因留下**（`mcp_error`）：
    降级如果连原因一起吞掉，下次就没人知道 MCP 坏了——那正是 1.152.30 那类
    「两边一起错所以永远绿」的翻版。
    """
    if channel == "container":
        info = read_programs_container(path)
        info["channel"] = "container"
        info["mcp_error"] = None
        return info

    info = read_programs_mcp(path, timeout)
    info["channel"] = "mcp"
    info["mcp_error"] = None
    if info["ok"] or channel == "mcp":
        return info

    fallback = read_programs_container(path)
    fallback["channel"] = "container"
    fallback["mcp_error"] = info["error"]
    return fallback


def scan(root: Path, channel: str = "auto") -> list[dict]:
    rows = []
    for path in sorted(root.rglob("*.gx3")):
        rel = path.relative_to(root).as_posix()
        info = read_programs(path, channel=channel)
        rows.append(
            {
                "path": rel,
                "name": path.stem,
                "dir": path.parent.relative_to(root).as_posix() or ".",
                "size": path.stat().st_size,
                "sha256": sha256(path),
                "ok": info["ok"],
                "unchanged": info.get("unchanged"),
                "program_count": len(info["programs"]),
                "programs": info["programs"],
                "channel": info.get("channel"),
                "mcp_error": info.get("mcp_error"),
                "unit": info.get("unit"),
                "error": info["error"],
            }
        )
        mark = "OK" if info["ok"] else "FAIL"
        print(
            f"  [{mark}] {rel}  程序 {len(info['programs'])}"
            f"（{info.get('channel')}）",
            file=sys.stderr,
        )
    return rows


def parse_index(text: str) -> dict[tuple[str, str], dict]:
    """从索引页的「工程清单」表里取出 (名称, 目录) → 记录的元数据。"""
    out: dict[tuple[str, str], dict] = {}
    for match in INDEX_ROW.finditer(text):
        name = match.group("name").replace("⚠", "").strip()
        out[(name, match.group("dir"))] = {
            "count": int(match.group("count")),
            "size_kb": int(match.group("size")),
            "sha12": match.group("sha"),
        }
    return out


def snapshot(root: Path) -> dict[tuple[str, str], dict]:
    """只走文件系统取 (名称, 目录) → 实际大小与 SHA 前 12 位。不调 MCP。"""
    out: dict[tuple[str, str], dict] = {}
    for path in sorted(root.rglob("*.gx3")):
        rel_dir = path.parent.relative_to(root).as_posix() or "."
        out[(path.stem, rel_dir)] = {
            "path": path.relative_to(root).as_posix(),
            "size": path.stat().st_size,
            "sha12": sha256(path)[:12],
        }
    return out


def diff_index(
    indexed: dict[tuple[str, str], dict],
    actual: dict[tuple[str, str], dict],
) -> list[str]:
    """对比索引记录与文件系统实况。SHA 变化已涵盖大小变化，故不再单列大小。"""
    problems: list[str] = []
    for key in sorted(set(indexed) - set(actual)):
        problems.append(f"索引有、文件系统没有：{key[1]}/{key[0]}")
    for key in sorted(set(actual) - set(indexed)):
        problems.append(f"文件系统有、索引没有（新增未索引）：{key[1]}/{key[0]}")
    for key in sorted(set(indexed) & set(actual)):
        old, new = indexed[key]["sha12"], actual[key]["sha12"]
        if old != new:
            problems.append(f"内容已变：{key[1]}/{key[0]} 索引 {old} → 实际 {new}")
    return problems


def to_markdown(rows: list[dict], root: Path) -> str:
    total = len(rows)
    ok = sum(1 for r in rows if r["ok"])
    progs = sum(r["program_count"] for r in rows)
    n_mcp = sum(1 for r in rows if r["ok"] and r.get("channel") == "mcp")
    n_ct = sum(1 for r in rows if r["ok"] and r.get("channel") == "container")
    # MCP 失败原因去重：23 个工程同一个「缺件」只该说一遍，不该刷 23 行。
    mcp_reasons: dict[str, int] = {}
    for r in rows:
        if r.get("mcp_error"):
            key = str(r["mcp_error"])[:160]
            mcp_reasons[key] = mcp_reasons.get(key, 0) + 1
    out = []
    w = out.append

    w("# 资料库全库索引")
    w("")
    w(f"根目录 `{root.as_posix()}` ｜ 工程 **{total}** 个 ｜ 读取成功 **{ok}** ｜ "
      f"程序条目合计 **{progs}**")
    w("")
    w(f"本轮通道：MCP **{n_mcp}** 个工程 ／ 离线容器 **{n_ct}** 个工程"
      + (f"（MCP 失败：{'；'.join(list(mcp_reasons)[:2])}）" if mcp_reasons else "")
      + "。")
    w("两条通道的「程序条目」口径不同（容器读不到 ST 块与 FB 体），"
      "**只有不带「（容器）」后缀的那一列才是第三方解析器的 POU 清单**。")
    w("")
    # 下面这几段原来**只存在于页面里、生成器不产出**：谁照 `--check` 的提示跑一次
    # `--out`，这几段连同目录会被整段冲掉，而且没有任何提示。现在由生成器输出，
    # 重跑无损。改这里的措辞等于改页面，别在页面里手改。
    w("由 `scripts/scan_library.py` 生成。每行数据来自一次只读调用"
      "（`listar_programas` 或离线容器 `--list`，逐节标注），")
    w("文件 SHA-256 在读取前后核验（`integrity.unchanged`）。")
    w("**资料库变动后请重跑脚本，不要手改本页。**")
    w("不确定索引是否过期就跑 `python scripts/scan_library.py --check`：只走文件系统比对")
    w("工程清单与 SHA，不调 MCP，约 0.3 秒；不一致退出码 4 并列出新增/删除/改动。")
    w("")
    w("**本页只记程序 id（GUID），不记程序名。** 程序名只有官方通道能给：")
    w("`scripts/gxw3_open_probe32.py --file <工程> --yes` 会顺带打印 `GetPOUNames` 的结果")
    w("（含中文名）。2026-11-27 已用 5 个工程交叉验证：**官方通道的 POU 数与下表的程序条目数全部一致**，")
    w("详见 `open-interface.md`「已打通」一节与 `evidence-ledger.md` §十八。")
    w("")
    w("## 目录")
    w("")
    w("- [一、按目录汇总](#一按目录汇总)")
    w("- [二、工程清单](#二工程清单)")
    w("- [三、程序明细](#三程序明细)")
    w("- [四、口径说明](#四口径说明)")
    w("")

    w("## 一、按目录汇总")
    w("")
    w("| 目录 | 工程数 | 程序条目 | 大小 |")
    w("|---|---:|---:|---:|")
    dirs: dict[str, dict] = {}
    for r in rows:
        d = dirs.setdefault(r["dir"], {"n": 0, "p": 0, "s": 0})
        d["n"] += 1
        d["p"] += r["program_count"]
        d["s"] += r["size"]
    for name in sorted(dirs):
        d = dirs[name]
        w(f"| `{name}` | {d['n']} | {d['p']} | {d['s'] / 1024:.0f} KB |")
    w("")

    w("## 二、工程清单")
    w("")
    w("| 工程 | 目录 | 程序数 | 大小 | SHA-256（前 12） |")
    w("|---|---|---:|---:|---|")
    for r in rows:
        name = r["name"] if r["ok"] else f"{r['name']} ⚠"
        w(
            f"| {name} | `{r['dir']}` | {r['program_count']} | "
            f"{r['size'] / 1024:.0f} KB | `{r['sha256'][:12]}` |"
        )
    w("")

    w("## 三、程序明细")
    w("")
    w("「类型」列带 **（容器）** 的，是离线容器从块类型推出来的（`ld`/`st`/…），")
    w("**不是 MCP 的 POU 类型名**——容器能看出「这一块是 ST 块」，但读不到 ST 正文。")
    w("不带后缀的才是第三方解析器给的 POU 类型。两者不可互相替代，比数前先看后缀。")
    w("")
    for r in rows:
        w(f"### {r['name']}（`{r['dir']}`）")
        w("")
        if not r["ok"]:
            w(f"读取失败：{r['error']}")
            w("")
            continue
        if r.get("unit"):
            w(f"CPU 型号（容器 `Config.xml` 离线读出）：`{r['unit']}`")
            w("")
        if not r["programs"]:
            w("无可列出的程序。")
            w("")
            continue
        w("| 程序 id | 类型 |")
        w("|---|---|")
        suffix = "（容器）" if r.get("channel") == "container" else ""
        for p in r["programs"]:
            w(f"| `{p['id']}` | {p['kind']}{suffix} |")
        w("")

    w("## 四、口径说明")
    w("")
    w("- **程序条目**是 `listar_programas` 返回的行数，一行一个 POU/程序。它不等于梯级数，也不等于程序正确性。")
    w("- **通道不同，口径不同**：`mcp` 是第三方解析器的 POU 清单（带类型名）；`container` 只认 "
      "`{程序id}_MilDB.db` / `_LDDB.db` 这类内部条目，**读不到 ST 块与 FB 体**，也给不出 POU 类型名。"
      "两条通道在本机 23 个工程上都是 29 条，但那是实测巧合，不是定义等价——"
      "**换一个含 ST 块的工程就可能分叉**，比数之前先看这一行标的是哪条通道。")
    w("- 读取成功只到**验证层第 5 层**（第三方解析器实读 LD/程序清单），**不是**原生编译、仿真或真机行为。")
    w("- `SHA-256` 是扫描时点的快照。工程被 GX Works3 打开保存后必然变化，不要拿旧值判断完整性。")
    w("- 程序 id 是 `gx3-mcp` 解析出的内部标识，不是 GX Works3 界面上的程序名。要程序名得另调 `leer_etiquetas` 或看 GX 界面。")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = cli_fail.JsonAwareParser(description="资料库全库索引（只读）")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="Markdown 另存路径")
    ap.add_argument("--timeout", type=int, default=60, help="单个工程的调用超时秒数")
    ap.add_argument(
        "--channel", choices=("auto", "mcp", "container"), default="auto",
        help="读工程的通道：auto=先 MCP、失败降级到离线容器（默认）；"
             "mcp=只用 MCP，缺件就报错；container=只用离线容器（不碰 MCP）",
    )
    ap.add_argument("--check", action="store_true", help="只核对索引是否过期，不调 MCP")
    ap.add_argument("--index", default=str(DEFAULT_INDEX), help="索引页路径（配合 --check）")
    version_info.add_version_argument(ap, "scan_library.py")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        return cli_fail.emit(args.json, 2, f"根目录不存在：{root}",
                             {"root": root.as_posix(), "projects": []})

    if args.check:
        index_path = Path(args.index)
        # `--check` 原来**完全没有 `--json` 分支**：成功、失败都只往 stderr 写人话，
        # `--json` 时 stdout 一片空白、退出码 0。自动化拿到的是「空 + 成功」。
        skeleton = {"root": root.as_posix(), "index": str(index_path),
                    "consistent": False, "count": 0, "problems": []}
        if not index_path.is_file():
            return cli_fail.emit(args.json, 2, f"索引不存在：{index_path}", skeleton)
        indexed = parse_index(index_path.read_text(encoding="utf-8"))
        if not indexed:
            return cli_fail.emit(args.json, 2, f"索引里没有解析到工程行：{index_path}", skeleton)
        actual = snapshot(root)
        problems = diff_index(indexed, actual)
        if problems:
            code = cli_fail.emit(args.json, 4, f"索引已过期：{len(problems)} 处不一致",
                                 dict(skeleton, count=len(actual), problems=problems))
            for line in problems:
                print(f"  {line}", file=sys.stderr)
            print("重跑：python scripts/scan_library.py --out references/library-index.md",
                  file=sys.stderr)
            return code
        if args.json:
            print(json.dumps(dict(skeleton, consistent=True, count=len(actual)),
                             ensure_ascii=False, indent=2))
        else:
            print(f"索引与资料库一致：{len(actual)} 个工程", file=sys.stderr)
        return 0

    print(f"扫描 {root} …", file=sys.stderr)
    rows = scan(root, channel=args.channel)

    channels = {
        name: sum(1 for r in rows if r["ok"] and r.get("channel") == name)
        for name in CHANNELS
    }
    if args.json:
        payload = {"root": root.as_posix(), "projects": rows, "channels": channels}
        failed = [r for r in rows if not r["ok"]]
        if failed:
            # 失败时也带 `error` / `exit_code`：整份结果照给（逐工程的 error 都在
            # `projects` 里），另加一句汇总，消费者不必自己数。
            payload["error"] = f"{len(failed)} 个工程读取失败"
            payload["exit_code"] = 3
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        md = to_markdown(rows, root)
        if args.out:
            Path(args.out).write_text(md, encoding="utf-8")
            print(f"已写入 {args.out}", file=sys.stderr)
        else:
            print(md)

    # 降级要在 stderr 上说一句：Markdown 里写了，但跑 `--json`/重定向的人看不到。
    if channels["container"] and args.channel == "auto":
        print(f"提示：{channels['container']} 个工程走的是离线容器通道（MCP 不可用），"
              "程序条目口径与 MCP 不同；要只看 MCP 加 --channel mcp", file=sys.stderr)

    failed = [r for r in rows if not r["ok"]]
    if failed:
        print(f"失败 {len(failed)} 个：", file=sys.stderr)
        for r in failed:
            print(f"  {r['path']}: {r['error']}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
