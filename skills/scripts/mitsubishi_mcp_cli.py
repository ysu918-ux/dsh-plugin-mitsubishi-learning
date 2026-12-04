#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三菱 MCP 诊断与 gx3 白名单只读入口。

直接走 stdio，不改变客户端信任设置，不启动 GX Works、不连接真机。
agent-smoke 是上游临时工程冒烟，会创建临时工程；不是零文件写入。
gx3-read 对原工程做读取前后 SHA-256 和元数据校验；这不是防写沙箱。

用法：
  python mitsubishi_mcp_cli.py doctor
  python mitsubishi_mcp_cli.py gx3-tools
  python mitsubishi_mcp_cli.py gx3-read --file <project.gx3>
  python mitsubishi_mcp_cli.py gx3-read --file <project.gx3> --tool leer_ld --program <id>
  python mitsubishi_mcp_cli.py bridge-tools
  python mitsubishi_mcp_cli.py gxworks2-tools
  python mitsubishi_mcp_cli.py multiplc-tools
  python mitsubishi_mcp_cli.py agent-check
  python mitsubishi_mcp_cli.py agent-smoke
  python mitsubishi_mcp_cli.py all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402

#: 版本号只有 `version_info.py` 一份（见该文件说明），这里不写字面量。
VERSION = version_info.VERSION

# 本 CLI 走**有状态**握手：initialize → notifications/initialized → 业务方法。
# MCP 2026-07-28（第 5 版）已改为无状态核心：取消 initialize 握手、移除会话 ID、
# 协议版本与客户端能力改由每个请求的 _meta 携带。本 CLI **未实现**该路径，
# 原因是指向的服务器（gx3-mcp 等）仍在 2025-06-18 / 2025-11-25 上。
# 若某天连到严格实现 2026-07-28 的服务器，initialize 会返回 -32601（Method not found），
# 下面的 request() 会在错误里附带这个判断提示，而不是让用户去猜。
MCP_PROTOCOL_VERSION = "2025-06-18"
MCP_STATELESS_SPEC = "2026-07-28"

BASE = Path.home() / ".workbuddy-ai"
SERVERS = BASE / "mcp-servers"
STATE = BASE / "mcp-state" / "gxworks-agent"
PY_NAME = "python.exe" if os.name == "nt" else "python"
GX3_PY = SERVERS / "gx3-mcp" / ".venv" / "Scripts" / PY_NAME
GX3_ENTRY = SERVERS / "gx3-mcp" / "gx3mcp" / "gx3_mcp.py"
BRIDGE_EXE = (
    SERVERS / "gxworks3-mcp-bridge" / "bin" / "Release"
    / "net10.0-windows" / ("GXWorks3Bridge.exe" if os.name == "nt" else "GXWorks3Bridge")
)
AGENT_PY = SERVERS / "gxworks-agent" / ".venv-mcp" / "Scripts" / PY_NAME
AGENT_ENTRY = SERVERS / "gxworks-agent" / "scripts" / "mcp_entry.py"
AGENT_SMOKE = SERVERS / "gxworks-agent" / "scripts" / "mcp_smoke.py"
#: 官方预编译包（解包即用）。**没有 C 编译器时这是唯一能拿到 ST 前端的装法**：
#: 上游只发语法源码，编译要 MSVC；预编译包把编译好的扩展冻结在里面。
#: 两种装法都认，预编译包优先——`--check` 输出与源码装完全一致（53 工具、local）。
AGENT_BUNDLE_DIR = SERVERS / "gxworks-agent-bundle"
AGENT_BUNDLE_EXE = AGENT_BUNDLE_DIR / (
    "gxworks-agent-mcp.exe" if os.name == "nt" else "gxworks-agent-mcp"
)
GXWORKS2_PY = SERVERS / "gxworks2-mcp" / ".venv" / "Scripts" / PY_NAME
GXWORKS2_DIR = SERVERS / "gxworks2-mcp"
MULTIPLC_EXE = SERVERS / "multi-plc-agent" / ".venv" / "Scripts" / (
    "multi-plc-agent.exe" if os.name == "nt" else "multi-plc-agent"
)
MULTIPLC_DIR = SERVERS / "multi-plc-agent"
MULTIPLC_CONFIG = MULTIPLC_DIR / "config.local.json"
READ_ONLY_GX3_TOOLS = frozenset({
    "listar_programas", "leer_st", "leer_ld", "leer_etiquetas",
    "revisar_ld", "referencia_cruzada",
})


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _pump(stream: Any, out: queue.Queue) -> None:
    """只接收 stdout；None 表示 EOF，让服务提前退出及时失败。"""
    try:
        for line in iter(stream.readline, ""):
            out.put(line)
    finally:
        out.put(None)


def _pump_stderr(stream: Any, tail: deque) -> None:
    try:
        for line in iter(stream.readline, ""):
            tail.append(line.rstrip()[:2000])
    except (OSError, ValueError):
        pass


def _send(proc: subprocess.Popen, payload: dict[str, Any]) -> None:
    if proc.stdin is None:
        raise RuntimeError("MCP stdin 不可用")
    proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
    proc.stdin.flush()


def _await(q: queue.Queue, wanted_id: int, timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"MCP id={wanted_id} 超时")
        try:
            line = q.get(timeout=remaining)
        except queue.Empty:
            raise TimeoutError(f"MCP id={wanted_id} 超时") from None
        if line is None:
            raise EOFError(f"MCP 在 id={wanted_id} 响应前关闭 stdout")
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(message, dict) or message.get("id") != wanted_id:
            continue
        if message.get("jsonrpc") != "2.0":
            raise RuntimeError("MCP 响应缺少有效 jsonrpc 版本")
        if "error" in message:
            raise RuntimeError(f"MCP id={wanted_id} 错误：{message['error']}")
        result = message.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"MCP id={wanted_id} 返回格式异常")
        return result


@contextmanager
def _stdio_session(command: str | Path, args: list[str], cwd: Path | None, tail: deque):
    proc = None
    threads: list[threading.Thread] = []
    try:
        proc = subprocess.Popen(
            [str(command), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            bufsize=1, cwd=str(cwd) if cwd is not None else None,
            creationflags=_no_window_flags(),
        )
        q: queue.Queue = queue.Queue()
        threads = [
            threading.Thread(target=_pump, args=(proc.stdout, q), daemon=True),
            threading.Thread(target=_pump_stderr, args=(proc.stderr, tail), daemon=True),
        ]
        for thread in threads:
            thread.start()
        yield proc, q
    finally:
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
            finally:
                for thread in threads:
                    thread.join(timeout=0.2)
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        try:
                            stream.close()
                        except (OSError, ValueError):
                            pass


def _mcp_exchange(
    command: str | Path, args: list[str], method: str, params: dict[str, Any],
    timeout: float, cwd: Path | None = None,
) -> dict[str, Any]:
    tail: deque = deque(maxlen=12)
    try:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout 必须是有限正数")
        deadline = time.monotonic() + timeout
        with _stdio_session(command, args, cwd, tail) as (proc, q):
            def request(rid: int, name: str, values: dict[str, Any]):
                _send(proc, {"jsonrpc": "2.0", "id": rid, "method": name, "params": values})
                try:
                    return _await(q, rid, deadline - time.monotonic())
                except RuntimeError as error:
                    # -32601 = Method not found。initialize 被拒最可能的原因是
                    # 服务器实现了无状态的 2026-07-28 规范，给一句可操作的提示。
                    if name == "initialize" and "-32601" in str(error):
                        raise RuntimeError(
                            f"{error}｜该服务器可能实现了无状态 MCP {MCP_STATELESS_SPEC} 规范"
                            f"（已取消 initialize 握手），本 CLI 只走有状态 {MCP_PROTOCOL_VERSION} 路径"
                        ) from None
                    raise

            init = request(1, "initialize", {
                "protocolVersion": MCP_PROTOCOL_VERSION, "capabilities": {},
                "clientInfo": {"name": "mitsubishi-mcp-cli", "version": VERSION},
            })
            _send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
            result = request(2, method, params)
            if method == "tools/list":
                tools = []
                cursors: set[str] = set()
                rid = 2
                while True:
                    page = result.get("tools")
                    if not isinstance(page, list) or any(
                        not isinstance(t, dict) or not isinstance(t.get("name"), str)
                        or not t["name"] for t in page
                    ):
                        raise RuntimeError("tools/list 的 tools 格式异常")
                    tools.extend(t["name"] for t in page)
                    cursor = result.get("nextCursor")
                    if cursor is None:
                        break
                    if not isinstance(cursor, str) or not cursor or cursor in cursors:
                        raise RuntimeError("tools/list 分页游标异常或重复")
                    cursors.add(cursor)
                    rid += 1
                    result = request(rid, method, {"cursor": cursor})
                names = sorted(set(tools))
                return {
                    "ok": True, "server": (init.get("serverInfo") or {}).get("name"),
                    "protocol_version": init.get("protocolVersion"),
                    "tool_count": len(names), "tools": names,
                }
            content = result.get("content", [])
            if not isinstance(content, list):
                raise RuntimeError("tools/call 的 content 格式异常")
            if result.get("isError"):
                return {"ok": False, "tool": params["name"], "error": content}
            texts = []
            for item in content:
                if not isinstance(item, dict):
                    raise RuntimeError("tools/call 的 content 项格式异常")
                if item.get("type") == "text":
                    if not isinstance(item.get("text"), str):
                        raise RuntimeError("tools/call 的 text 格式异常")
                    texts.append(item["text"])
            return {
                "ok": True, "tool": params["name"], "text": "\n".join(texts),
                "structured": result.get("structuredContent"),
            }
    except Exception as error:
        failure: dict[str, Any] = {"ok": False, "error": f"{type(error).__name__}: {error}"}
        if tail:
            failure["stderr_tail"] = list(tail)
        return failure


def mcp_list_tools(
    command: str | Path, args: list[str], timeout: float = 20.0,
    cwd: Path | None = None,
) -> dict[str, Any]:
    return _mcp_exchange(command, args, "tools/list", {}, timeout, cwd)


def mcp_call_tool(
    command: str | Path, args: list[str], tool: str, arguments: dict[str, Any],
    timeout: float = 60.0,
) -> dict[str, Any]:
    if tool not in READ_ONLY_GX3_TOOLS:
        return {"ok": False, "error": f"工具不在只读白名单：{tool}"}
    return _mcp_exchange(
        command, args, "tools/call", {"name": tool, "arguments": arguments}, timeout,
    )


def _exists_or_error(path: Path) -> str | None:
    return None if path.exists() else f"缺件：{path.name}"


def _fingerprint(path: Path) -> dict[str, Any]:
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError("工程在哈希计算过程中发生变化，请关闭编辑后重试")
    return {"sha256": digest.hexdigest(), "size": after.st_size, "mtime_ns": after.st_mtime_ns}


def run_doctor() -> dict[str, Any]:
    from check_mitsubishi_tools import probe
    result = probe()
    return {"ok": bool(result.get("usable")), "doctor": result}


def run_gx3_tools() -> dict[str, Any]:
    missing = _exists_or_error(GX3_PY) or _exists_or_error(GX3_ENTRY)
    return {"ok": False, "error": missing} if missing else mcp_list_tools(GX3_PY, [str(GX3_ENTRY)])


def run_gx3_read(args: argparse.Namespace) -> dict[str, Any]:
    tool = args.tool
    if tool not in READ_ONLY_GX3_TOOLS:
        return {"ok": False, "error": f"工具不在只读白名单：{tool}"}
    if not args.file:
        return {"ok": False, "error": "gx3-read 需要 --file <.gx3 路径>"}
    if tool in {"leer_st", "leer_ld", "revisar_ld"} and not args.program:
        return {"ok": False, "error": f"{tool} 需要 --program <程序 id>"}
    try:
        path = Path(args.file).expanduser().resolve(strict=True)
        if path.suffix.lower() != ".gx3" or not path.is_file():
            raise ValueError("--file 必须是存在的 .gx3 普通文件")
        before = _fingerprint(path)
    except Exception as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}
    missing = _exists_or_error(GX3_PY) or _exists_or_error(GX3_ENTRY)
    if missing:
        return {"ok": False, "error": missing}
    call_args: dict[str, Any] = {"ruta_gx3": str(path)}
    if tool in {"leer_st", "leer_ld", "revisar_ld"}:
        call_args["programa"] = args.program
    elif tool == "referencia_cruzada":
        call_args["filtro"] = args.filter
    try:
        result = mcp_call_tool(
            GX3_PY, [str(GX3_ENTRY)], tool, call_args, timeout=getattr(args, "timeout", 60.0),
        )
    except Exception as error:
        result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    integrity: dict[str, Any] = {"before": before, "after": None, "unchanged": False}
    try:
        after = _fingerprint(path)
        integrity.update({
            "after": after, "content_equal": before["sha256"] == after["sha256"],
            "metadata_equal": (before["size"], before["mtime_ns"]) == (after["size"], after["mtime_ns"]),
            "unchanged": before == after,
        })
    except Exception as error:
        integrity["error"] = f"{type(error).__name__}: {error}"
    result.update({"file": str(path), "integrity": integrity})
    if not integrity["unchanged"]:
        if not result.get("ok"):
            result["tool_error"] = result.get("error")
        result.update({"ok": False, "error": "工程读取前后不一致或完整性无法复核；停止后续操作，不自动回滚"})
    return result


def run_bridge_tools() -> dict[str, Any]:
    missing = _exists_or_error(BRIDGE_EXE)
    return {"ok": False, "error": missing} if missing else mcp_list_tools(BRIDGE_EXE, [])


def _run_json(
    command: str | Path, args: list[str], timeout: float = 120.0,
    cwd: Path | None = None,
) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [str(command), *args], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, creationflags=_no_window_flags(),
            check=False, cwd=str(cwd) if cwd else None,
        )
        if proc.returncode != 0:
            tail = (proc.stdout.strip().splitlines() or proc.stderr.strip().splitlines() or [""])[-1]
            return {"ok": False, "error": f"exit={proc.returncode} {tail}"}
        try:
            parsed = json.loads(proc.stdout)
        except json.JSONDecodeError:
            parsed = json.loads(proc.stdout.strip().splitlines()[-1])
        if not isinstance(parsed, dict) or not isinstance(parsed.get("ok"), bool):
            raise ValueError("自检输出必须是含布尔 ok 字段的 JSON 对象")
        return parsed
    except Exception as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}


def run_gxworks2_tools() -> dict[str, Any]:
    missing = _exists_or_error(GXWORKS2_PY) or _exists_or_error(GXWORKS2_DIR)
    if missing:
        return {"ok": False, "error": missing}
    return mcp_list_tools(GXWORKS2_PY, ["-X", "utf8", "-m", "gxworks2_mcp"], cwd=GXWORKS2_DIR)


def _multiplc_backends(config: Path | None = None) -> dict[str, Any]:
    """读聚合器配置，静态检查每个**启用**后端的 `command` 在不在盘上。

    ## 为什么要这一步

    `multi-plc-agent` 是聚合器：它按 `backends.*.command` **再起子进程**。某个后端
    起不来时，它**不报错、照常握手**，只是少列那一批工具——2026-11-29 换
    `gxworks-agent` 装法时踩的就是这个：`config.local.json` 的
    `backends.gxworks2.command` 写死了源码装路径，源码装一删，`tool_count` 从 55
    静默掉到 1，只剩元工具 `list_plc_backends`。当时 `agent-check`、`agent-smoke`、
    依赖闸、十项自检**全绿**，只有真起进程数工具的 `--probe-mcp` 报了红。

    所以：**`tool_count` 变小不等于「上游改版」，先看这一段**。这里只做静态检查
    （`is_file()`），不起进程，便宜且不联网。

    ## 三种后端会被跳过

    - `enabled: false`：显式关掉的，缺件是正常的（本机九个后端里八个是关的）。
    - `command` 带 `${...}`：环境变量占位符靠运行时展开，静态判不了。
    - `command` 是裸命令名（无分隔符）：走 PATH 解析，本机 PATH 与客户端进程的
      PATH 不一定一样，判了必误报。
    """
    path = config or MULTIPLC_CONFIG
    if not path.is_file():
        return {"config": str(path), "note": "配置不存在，未检查", "missing": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return {"config": str(path), "error": f"读不了：{error}", "missing": []}
    backends = data.get("backends") or {}
    if not isinstance(backends, dict):
        return {"config": str(path), "error": "backends 不是对象", "missing": []}
    checked = disabled = deferred = 0
    missing: list[dict[str, str]] = []
    for name, backend in sorted(backends.items()):
        if not isinstance(backend, dict):
            continue
        if backend.get("enabled") is False:
            disabled += 1
            continue
        command = str(backend.get("command") or "")
        if not command or "${" in command or ("/" not in command and "\\" not in command):
            deferred += 1
            continue
        checked += 1
        if not Path(command).is_file():
            missing.append({"backend": name, "command": command})
    return {
        "config": str(path),
        "configured": len(backends),
        "checked": checked,
        "disabled": disabled,
        "deferred": deferred,
        "missing": missing,
    }


def run_multiplc_tools() -> dict[str, Any]:
    missing = _exists_or_error(MULTIPLC_EXE) or _exists_or_error(MULTIPLC_DIR) or _exists_or_error(MULTIPLC_CONFIG)
    if missing:
        return {"ok": False, "error": missing}
    result = mcp_list_tools(MULTIPLC_EXE, ["--config", str(MULTIPLC_CONFIG)], cwd=MULTIPLC_DIR, timeout=40.0)
    # 后端健康与工具数一起给：`tool_count` 变小时，第一个该看的就是这里。
    result["backends"] = _multiplc_backends()
    return result


def _agent_launcher() -> tuple[Path | None, list[str], Path]:
    """`gxworks-agent` 的入口：**预编译包优先，其次源码装**。

    返回 `(可执行文件, 前缀参数, 工作目录)`；两者都不在时第一项为 `None`。
    预编译包是单个 exe（无前缀参数），源码装是 `python.exe mcp_entry.py`。
    """
    if AGENT_BUNDLE_EXE.exists():
        return AGENT_BUNDLE_EXE, [], AGENT_BUNDLE_DIR
    if AGENT_PY.exists() and AGENT_ENTRY.exists():
        return AGENT_PY, [str(AGENT_ENTRY)], SERVERS / "gxworks-agent"
    return None, [], SERVERS / "gxworks-agent"


def _run_st_self_test(command: Path, prefix: list[str], cwd: Path) -> dict[str, Any]:
    """跑 `--self-test-st`，把结果压成一句人话。

    这个开关**不在 `--help` 里**（上游内部自检），但预编译包接受它，返回
    `{"syntax": "passed"|"failed", "frontend": "...@<commit>", ...}`。
    它没有布尔 `ok` 字段，所以不能走 `_run_json`。
    """
    try:
        proc = subprocess.run(
            [str(command), *prefix, "--self-test-st"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120.0, cwd=str(cwd), creationflags=_no_window_flags(), check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    try:
        data = json.loads(tail)
    except json.JSONDecodeError:
        return {"ok": False, "error": f"exit={proc.returncode} {tail[:120]}"}
    if not isinstance(data, dict):
        return {"ok": False, "error": "自检输出不是对象"}
    return {
        "ok": data.get("syntax") == "passed",
        "syntax": data.get("syntax"),
        "frontend": data.get("frontend"),
        "native_compile": data.get("native_compile"),
    }


def run_agent_check() -> dict[str, Any]:
    command, prefix, cwd = _agent_launcher()
    if command is None:
        return {"ok": False, "error": "缺件：gxworks-agent（预编译包与源码装都不在）"}
    return _run_json(command, [
        *prefix, "--local", "--workspace", str(STATE / "workspace"),
        "--state-dir", str(STATE / "state"), "--approval-mode", "ask", "--check",
    ], cwd=cwd)


def run_agent_smoke() -> dict[str, Any]:
    command, prefix, cwd = _agent_launcher()
    if command is None:
        return {"ok": False, "error": "缺件：gxworks-agent（预编译包与源码装都不在）"}
    # 源码装有 `mcp_smoke.py`（跑一次保存回读）。预编译包**没有**这个脚本，
    # 只能做 `tools/list` 握手 + ST 自检——所以把 `smoke` 字段写成
    # `bundle-handshake`，**不假装跑过保存回读**。
    if command == AGENT_BUNDLE_EXE:
        listed = mcp_list_tools(command, [
            *prefix, "--local", "--workspace", str(STATE / "workspace"),
            "--state-dir", str(STATE / "state"), "--approval-mode", "ask",
        ], timeout=90.0, cwd=cwd)
        if listed.get("ok") is not True:
            return listed
        st = _run_st_self_test(command, prefix, cwd)
        return {
            "ok": True,
            "mode": "local",
            "server": "gxworks-agent",
            "tool_count": listed.get("tool_count"),
            "smoke": "bundle-handshake",
            "st_frontend": st,
        }
    missing = _exists_or_error(AGENT_SMOKE)
    if missing:
        return {"ok": False, "error": missing}
    return _run_json(AGENT_PY, [str(AGENT_SMOKE), "--local"], timeout=180.0)


def _positive_timeout(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("timeout 必须是有限正数") from None
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("timeout 必须是有限正数")
    return parsed


def _safe_run(fn, *args) -> dict[str, Any]:
    try:
        return fn(*args)
    except Exception as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}


def main() -> int:
    parser = argparse.ArgumentParser(description="三菱 MCP 诊断与 gx3 白名单只读 CLI")
    version_info.add_version_argument(parser, "mitsubishi_mcp_cli.py")
    parser.add_argument("command", choices=(
        "doctor", "gx3-tools", "gx3-read", "bridge-tools", "gxworks2-tools",
        "multiplc-tools", "agent-check", "agent-smoke", "all",
    ))
    parser.add_argument("--file", help="gx3-read：.gx3 工程路径")
    parser.add_argument("--program", help="gx3-read：leer_ld/leer_st/revisar_ld 所需程序 id")
    parser.add_argument("--filter", default="", help="gx3-read：referencia_cruzada 软元件过滤")
    parser.add_argument("--tool", choices=sorted(READ_ONLY_GX3_TOOLS), default="listar_programas")
    parser.add_argument("--timeout", type=_positive_timeout, default=60.0, help="gx3-read：握手与调用合计超时秒数")
    args = parser.parse_args()
    runners = {
        "doctor": run_doctor, "gx3-tools": run_gx3_tools, "bridge-tools": run_bridge_tools,
        "gxworks2-tools": run_gxworks2_tools, "multiplc-tools": run_multiplc_tools,
        "agent-check": run_agent_check, "agent-smoke": run_agent_smoke,
    }
    if args.command == "gx3-read":
        result = _safe_run(run_gx3_read, args)
    elif args.command == "all":
        result = {name: _safe_run(fn) for name, fn in runners.items()}
        result["ok"] = all(v.get("ok") is True for v in result.values())
    else:
        result = _safe_run(runners[args.command])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") is True else 3


if __name__ == "__main__":
    raise SystemExit(main())
