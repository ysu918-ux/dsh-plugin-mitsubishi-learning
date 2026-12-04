#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""version_info.py — 技能版本的**唯一副本**。

## 为什么单独一个文件

版本号原来在四个地方各写一份：`SKILL.md` 的 `version:`、`CHANGELOG.md` 的
最新小节、`scripts/mitsubishi_mcp_cli.py` 的 `VERSION`，以及
`review_program.py` / `diag_timeline.py` / `trace_signal.py` 各自的 `VERSION`。
前两处有 C4 守着，后三处**没有任何检查**——它们就停在了 1.79.0 / 1.60.0 /
1.61.0，而这三个数字**根本没人读**：常量声明了、全文再没出现过一次。

更糟的是**五个脚本没有一个 `--version` 开关**。用户想知道「装的是哪一版」，
只能去翻 `SKILL.md`；脚本自己说不出来。一个没人能问出口的数字，写错了也
不会被发现。

## 三条规矩

1. **只有这里写数字**。其余脚本一律 `from version_info import VERSION`。
   `package_check.py` 的 C4 会扫 `scripts/*.py`，发现别处还有
   `VERSION = "x.y.z"` 字面量就报违规——私藏一份就是下一个漂移点。
2. **每个命令行脚本都挂 `--version`**，能自报。用 `add_version_argument(parser, 名字)`。
   这条以前只是「写着」：17 个带 `ArgumentParser` 的脚本里只有 6 个真挂了，
   而没有任何检查会红。现在 `CliVersionCoverageTests` 守两件事——凡是建了
   `ArgumentParser` 就必须调这个函数；并且真跑一遍 `--version`（「调了但接收者
   写错」，`parser` 写成 `ap`，静态扫不出来，只会抛 `NameError`）。
3. **C4 校验三处一致**：本文件、`SKILL.md` 的 `version:`、`CHANGELOG.md`
   的最新 `## [x.y.z]`。

## 一个例外：MCP 协议版本

`MCP_PROTOCOL_VERSION` 不是本技能的版本，是它说话的协议版本，写在
`mitsubishi_mcp_cli.py` 里不动——两者生命周期完全不同，混在一起改会出事。
"""
from __future__ import annotations

import argparse

#: 技能版本。升版本只改这一行（外加 `SKILL.md` 的 `version:` 与 `CHANGELOG.md`
#: 的新小节，C4 会逼着这三处对齐）。
VERSION = "1.152.48"


def add_version_argument(parser: argparse.ArgumentParser, prog: str) -> None:
    """给 `parser` 挂 `--version`，输出形如 `review_program.py 1.89.0`。

    `prog` 要显式传短名（如 `"review_program.py"`）：argparse 的
    `parser.prog` 默认取 `sys.argv[0]`，被别处 import 时可能是完整路径，
    输出就不可比了。
    """
    parser.add_argument(
        "--version",
        action="version",
        version="%s %s" % (prog, VERSION),
        help="显示版本号并退出",
    )
