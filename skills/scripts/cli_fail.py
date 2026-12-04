"""失败出口：人话走 stderr，`--json` 另给一份带 `error` / `exit_code` 的结构。

为什么单独成模块
----------------
`--json` 是给机器读的契约。但这条契约此前只在**成功路径**上成立：13 个带
`--json` 的脚本里，7 个在失败时 stdout 一片空白。调用方 `json.loads(stdout)`
抛 `JSONDecodeError`，比「退出码不对」更难查——退出码至少还能 `echo $?` 拿
到，空白 stdout 连线索都没有。

`review_program.py` 与 `ld_to_instructions.py` 各自写了一份几乎相同的私有
实现（`_emit_failure` / `_fail`），其余五个一处也没写。同一件事写两遍会漂，
写零遍会漏——所以收到这里，全库一份。

约定（1.103.1 起，全库一致）
----------------------------
1. `--json` 下 stdout **必须**是单个可 `json.loads` 的对象，成功失败都一样。
   不许出现「几段 JSON 拼接」（`ld_to_instructions` 1.102.8 修过这个）。
2. 失败对象带 `error`（人话原文）与 `exit_code`（与进程退出码相同），
   这样 `| tee` 之类把退出码吃掉的管道里也能事后判因。
3. 人话同时写 stderr，两者不互相替代——`--json` 不等于「人不用看」。
4. 失败对象给**与成功路径同名的字段**（空值/零值），消费者可以无条件
   `data["rows"]`，再看 `data.get("error")` 有没有值。
5. 不许把第三方工具的原文当唯一信息（`El .gx3 esta...` 那种）——原文可以
   附在 `error` 里，但外面要有本地化的一句「读不了工程」。
6. 本模块顺带管 **stdio 编码**（`utf8_stdio()`，导入即生效）：`--json` 契约
   的前提是「能打印出来」。cp936 下 0 字节的 stdout 比错误的 JSON 更糟。
7. 用 `JsonAwareParser` 代替 `argparse.ArgumentParser`：`--json` 时**参数错误
   也给结构**。1.125.0 之前 12 个脚本在 `--json --bogus` 下 stdout 全是空白。
"""

import argparse
import json
import sys


def utf8_stdio():
    """把 stdout/stderr 钉成 UTF-8。**在 Windows 默认代码页（cp936）下是必需项**。

    ## 为什么不能靠 `chcp 65001`

    `chcp` 只改**交互 shell** 的代码页；管道、重定向、以及被别的进程
    （Claude Code / IDE 任务、`> out.json`）接走时，Python 仍按 `gbk` 编码
    stdout。此时只要输出里出现 GBK 之外的字符（`↔`、韩文、部分符号），
    整个 `print` 就抛 `UnicodeEncodeError`——而且因为缓冲区没刷，
    **stdout 是 0 字节**，用户只看到 Python 堆栈，会以为包坏了。

    实测（ACP=936，v1.117.0）：
      `manual_index.py --list --json` → rc=1，0 字节，`'\\ub3c4'`
      `manual_index.py --help`        → rc=1，`'\\u2194'`
      `PYTHONIOENCODING=utf-8 …`      → rc=0，97 本

    ## 为什么是 `reconfigure` 而不是 `PYTHONIOENCODING`

    环境变量得由**调用方**设，装包的人不会设。`reconfigure` 写在代码里，
    谁跑都生效。代价：cp936 控制台上中文会显示成乱码（编码变了），
    所以 `SKILL.md` 里写明「Windows 控制台建议先 `chcp 65001`」。
    乱码比崩溃好——崩溃时连 `--json` 的契约都没了。

    `errors="replace"` 是最后一道保险：万一还有编码不了的字，输出 `?`
    而不是抛异常。**不许**改成 `errors="strict"`。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            # `redirect_stdout(StringIO)`（测试）没有 reconfigure；
            # 已经是 UTF-8 时再设一次也无害。都不该影响主流程。
            pass


#: 导入即生效：凡是 `import cli_fail` 的脚本，不管从哪个入口进来，
#: stdio 都已经是 UTF-8——`--help`、`--json`、异常栈一并覆盖。
utf8_stdio()


def emit(json_mode, code, message, template=None, **fields):
    """打印失败结果并返回退出码。

    `template` 是成功路径的结构骨架（同名字段、空值）；`fields` 覆盖其中
    个别键。`error` / `exit_code` 最后写入，不许被 `fields` 顶掉。
    """
    if json_mode:
        payload = dict(template or {})
        payload.update(fields)
        payload["error"] = message
        payload["exit_code"] = code
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(message, file=sys.stderr)
    return code


#: argparse 的标准用法退出码。`error()` 默认也退这个。
EXIT_USAGE = 2


class JsonAwareParser(argparse.ArgumentParser):
    """`--json` 在 argv 里时，**argparse 自己的参数错误也走 JSON**。

    ## 为什么这条要单独做

    上面那四条约定（stdout 单个对象 / 带 `error` 与 `exit_code` / 人话同时进 stderr /
    字段与成功路径同名）在 1.103.1 就定下了，但**只覆盖了「跑起来之后」的失败**。
    argparse 的 `error()` 发生在 `parse_args` 内部，那时脚本还没进入自己的逻辑——
    它默认把 usage 打到 stderr、退出 2、**stdout 一片空白**。

    1.125.0 实测 12 个「argparse + `--json`」的脚本全是这样：`--json --bogus`
    的 stdout 是空的。对调用方来说这和「程序崩了」分不出来。

    ## 为什么在 `parse_args` 里探 `--json` 而不是让每个 `main()` 设

    12 个脚本各写一行 `parser.json_mode = ...` 就是 12 个会漂的地方。`parse_args`
    本来就拿到了 argv，在这里探一次就够，且**不读 `sys.argv`**——测试直接调
    `main([...])` 传自己的 argv。

    ## 不改变的行为

    `--help` / `--version` 仍走 argparse 自己的出口（打到 stdout、退 0）。
    没给 `--json` 时仍是 usage 进 stderr、退 2——**终端用户看到的和以前一样**。
    """

    json_mode = False

    def parse_args(self, args=None, namespace=None):
        argv = sys.argv[1:] if args is None else list(args)
        self.json_mode = "--json" in argv
        return super().parse_args(args, namespace)

    def error(self, message):
        if self.json_mode:
            emit(True, EXIT_USAGE, "参数错误：%s" % message)
            raise SystemExit(EXIT_USAGE)
        super().error(message)
