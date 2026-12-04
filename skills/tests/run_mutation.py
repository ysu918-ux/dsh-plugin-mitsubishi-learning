#!/usr/bin/env python
"""变异测试：在真实工程的指令表上注入一个最小缺陷，看判据报不报。

**为什么不用合成夹具**：夹具是照着判据写的，等于用同一份理解验证同一份理解
——它能证明「该报的会报」，证明不了「判据在真实指令序列上还成立」。真实工程
有合成夹具里没有的东西：`MPS`/`MRD`/`MPP` 分支、`FEND` 分区、`RST M0 M100`
范围复位、定时器梯级、`STL` 步进结构。判据在上面能不能报、报得准不准，只有
拿它试才知道。

**为什么要拿真实工程做底**：`R14` 就是因为这个才被抓出来的——`split_rungs`
把 `END` 归进最后一个梯级，于是「整条梯级只有触点」永远判不成立，这条判据在
全库 23 个工程上**一次都报不出来**。三行合成夹具测不出来（夹具里根本没有
`END` 跟在后面）。

用法：
    python tests/run_mutation.py
    python tests/run_mutation.py --root D:/PLC/GXwrok --verbose

退出码：`0` 全部通过；`1` 有变异没被抓到（或抓到了但附带无关发现）；`2` 一个
工程都读不到。**缺工程时跳过并明说，不静默通过**——「没测」不能算「通过」。
"""
from __future__ import annotations

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import gx3_container as container_mod  # noqa: E402
import review_program as review  # noqa: E402

DEFAULT_ROOT = "D:/PLC/GXwrok"

# 各结构样本：不同判据要的「底」不一样——SFC 判据要带 `STL` 的工程，子程序
# 判据要带 `FEND` + `P` 的工程。用错工程不是「判据坏了」，是「没给它机会」。
SFC = "三菱程序/三菱顺序控制.gx3"
MC = "三菱程序/三菱主控嵌套.gx3"
GEN = "三菱程序/三菱顺序喷泉比较.gx3"
SUB = "三菱程序/三菱子程序.gx3"
ALM = "三菱程序/三菱运料系统.gx3"
PLS = "三菱高速脉冲/三菱高速脉冲-单轴.gx3"
ADC = "我的程序/模拟量输入.gx3"


def instruction(text):
    """构造一条指令。

    **必须带 `mnemonic`/`operands`**：`P 0` 的 `text` 是 `"P0"`（标签不带空格），
    只按文本切会得到助记符 `"P0"`、操作数空，分区判断就全错了——`mnemonic_of`
    的 docstring 写着这条，这里是它的第二个受害者。
    """
    parts = text.split()
    op, operands = parts[0], parts[1:]
    if re.fullmatch(r"[PI]\d+", op):
        op, operands = op[0], [op[1:]]
    return {"text": text, "mnemonic": op, "operands": operands}


def load(root, relative):
    """读一个真实工程，返回 `(指令表, 审查上下文)`。"""
    path = os.path.join(root, relative)
    with container_mod.Container(path) as container:
        pid = sorted(container.programs())[0]
        instructions, _data = review.program_instructions(container, pid)
        meta = container.meta()
        unit = container.unit_config()
        meta["model"] = unit.get("model")
        meta["inputs"] = unit.get("inputs")
        meta["outputs"] = unit.get("outputs")
        meta["params"] = container.param_groups()
        comments = container.comments()
        # `project_ei` 不在 `container.meta()` 里，是 `review_project` 扫完全部
        # 程序才算出来的工程级事实（`EI` 写在哪个程序里都算）。这里自己扫一遍
        # ——不扫就会把「有 EI 的工程」当成「没使能中断」，R26 在基线上就误报。
        # **必须写在 `with` 里**：容器一退出 zip 句柄就关了，再读会
        # `ValueError: Attempt to use ZIP archive that was already closed`。
        project_ei = any(
            review._has_ei(review.program_instructions(container, other)[0])
            for other in container.programs())
    io_range = None
    if unit.get("inputs") or unit.get("outputs"):
        io_range = {"inputs": unit.get("inputs"), "outputs": unit.get("outputs"),
                    "model": unit.get("model")}
    context = {
        "has_end_block": bool(meta.get("has_end")),
        "comments": comments,
        "io_range": io_range,
        "analog": review.analog_config(meta),
        "axes": review.axis_config(meta),
        "interrupts": review.interrupt_config(meta),
        "project_ei": project_ei,
    }
    return instructions, context


def findings_of(instructions, context):
    findings, xref = review.review(
        "mut", instructions, context["has_end_block"], context["comments"],
        context["io_range"], context["analog"], context["axes"],
        context["interrupts"], context["project_ei"])
    return findings, xref


def codes(instructions, context):
    findings, xref = findings_of(instructions, context)
    return {item["code"] for item in findings}, xref


def show(item):
    """打印一条发现的全文——**七个要件都要看**。

    变异测试只断言「码出现了」，码出现了不代表话说对了：`R02` 曾经在
    `OUT`+`SET` 混用时说「以最下面的线圈为准」（`SET` 不是线圈），
    断言全绿、话是错的。所以 `--show` 把 message/证据/反证/改法/验证
    全打出来，靠人读。
    """
    print("      %s %s ｜ %s" % (review._LEVEL_LABEL[item["level"]],
                                item["code"], item["message"]))
    print("      证据：%s" % (" ｜ ".join(item["evidence"]) or "（无）"))
    print("      反证：%s" % (item.get("counter") or "（无）"))
    print("      改法：%s" % (item.get("fix") or "（无）"))
    print("      验证：%s" % (item.get("verify") or "（无）"))


# ---------------------------------------------------------------- 变异算子

def before_end(instructions, extra):
    """插到 `END` 之前（主程序末尾）。"""
    index = next((i for i, item in enumerate(instructions)
                  if item.get("mnemonic") == "END"), len(instructions))
    return instructions[:index] + extra + instructions[index:]


def before_fend(instructions, extra):
    """插到 `FEND` 之前（主程序区末尾）。"""
    index = next(i for i, item in enumerate(instructions)
                 if item.get("mnemonic") == "FEND")
    return instructions[:index] + extra + instructions[index:]


def after_fend(instructions, extra):
    """插到 `FEND` 之后（子程序区开头）。"""
    index = next(i for i, item in enumerate(instructions)
                 if item.get("mnemonic") == "FEND")
    return instructions[:index + 1] + extra + instructions[index + 1:]


def replace_at(instructions, index, text):
    out = list(instructions)
    out[index] = instruction(text)
    return out


def drop_at(instructions, index):
    out = list(instructions)
    del out[index]
    return out


# ---------------------------------------------------------------- 用例
#
# 每条：(判据, 说明, 工程, 变异函数, 允许的附带判据)
# 「允许的附带」= 同一个缺陷必然带出来的另一条真结论（比如「子程序没人调」必然
# 跟着「子程序存在」），不是噪音；没列在这里的附带码就算失败——那说明变异不干净
# 或者判据之间有互相干扰。

CASES = [
    ("R01", "删掉 END 指令、且没有 end 块", GEN,
     lambda t, c: ([i for i in t if i.get("mnemonic") != "END"],
                   {**c, "has_end_block": False}), ()),
    ("R02", "复制一条已有的 OUT", GEN,
     lambda t, c: (before_end(t, [instruction("OUT Y0")]), c), ()),
    ("R03", "两条梯级条件一字不差的 SET", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("SET M900"),
                                  instruction("LD X0"), instruction("SET M900")]), c),
     ("R04",)),
    ("R04", "SET 一个新位、全程没有 RST", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"),
                                  instruction("SET M910")]), c), ()),
    ("R05", "同一个位既 OUT 又 SET", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("OUT M920"),
                                  instruction("LD X1"),
                                  instruction("SET M920")]), c), ()),
    ("R06", "输出点只当触点读、没有驱动", GEN,
     lambda t, c: (before_end(t, [instruction("LD Y3"),
                                  instruction("OUT M930")]), c), ("R17",)),
    ("R08", "CALL 一个不存在的标号", SUB,
     lambda t, c: (before_fend(t, [instruction("CALL P999")]), c), ()),
    ("R09", "同一个 P 标号出现两次", SUB,
     lambda t, c: (after_fend(t, [instruction("P10"), instruction("LD X0"),
                                  instruction("SRET"), instruction("P10"),
                                  instruction("LD X1"), instruction("SRET")]), c),
     ("R12",)),
    ("R10", "子程序段没有 SRET", SUB,
     lambda t, c: (after_fend(t, [instruction("P10"), instruction("LD X0"),
                                  instruction("OUT M940")]), c), ("R12",)),
    ("R11", "FEND 之后有不属于任何子程序的代码", SUB,
     lambda t, c: (after_fend(t, [instruction("LD X0"),
                                  instruction("OUT M950")]), c), ()),
    ("R12", "子程序存在但没人调用", SUB,
     lambda t, c: (after_fend(t, [instruction("P10"), instruction("LD X0"),
                                  instruction("OUT M960"),
                                  instruction("SRET")]), c), ()),
    ("R13", "MPS 没有对应的 MPP", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("MPS"),
                                  instruction("OUT M970")]), c), ()),
    ("R14", "整条梯级只有触点、没有输出", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"),
                                  instruction("AND X1")]), c), ()),
    ("R15", "同一软元件既常开又常闭串联", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("ANI X0"),
                                  instruction("OUT M980")]), c), ()),
    ("R16", "驱动超出 CPU 物理点数", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"),
                                  instruction("OUT Y100")]), c), ("R17",)),
    ("R18", "步内没有转移到下一步", SFC,
     lambda t, c: (replace_at(t, 8, "OUT M990"), c), ("R14",)),
    ("R19", "有 STL 却没有 RETSTL", SFC,
     lambda t, c: (drop_at(t, 16), c), ()),
    ("R20", "SET 跳到没有 STL 定义的步", SFC,
     lambda t, c: (replace_at(t, 8, "SET S9"), c), ("R18",)),
    ("R21", "MC 没有对应的 MCR", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("MC N0 M100"),
                                  instruction("LD X1"),
                                  instruction("OUT M995")]), c), ()),
    ("R22", "主控嵌套第二层用了 N0", MC,
     lambda t, c: (replace_at(t, 5, "MC N0 M1"), c), ()),
    ("R23", "主控触点用了特殊继电器", GEN,
     lambda t, c: (before_end(t, [instruction("LD X0"), instruction("MC N0 SM100"),
                                  instruction("LD X1"), instruction("OUT M996"),
                                  instruction("MCR N0")]), c), ()),
    ("R25", "程序指定轴 3、但该轴没分配输出", PLS,
     lambda t, c: ([_axis3(item) for item in t], c), ("R07", "R17")),
    ("R26", "有中断程序、但整个工程没有 EI", ALM,
     lambda t, c: ([i for i in t if i.get("mnemonic") != "EI"],
                   {**c, "project_ei": False}), ("R11",)),
]

# 这几项不需要变异：真实工程上本来就有这个缺陷，直接断言它报得出来。
# **这是最强的一类证据**——缺陷是真的，判据也是真的。
REAL_CASES = [
    ("R02", "真实工程里同一个输出被两条 OUT 驱动", "我的程序/顺序喷泉比较.gx3"),
    ("R07", "真实工程里中间软元件只读未驱动", "三菱高速脉冲/三菱高速脉冲.gx3"),
    ("R17", "真实工程里输出点没写注释", "三菱高速脉冲/三菱高速脉冲.gx3"),
    ("R24", "真实工程里用了被禁止的模拟量通道", ADC),
]


def _axis3(item):
    """把 `AXIS_INSTRUCTIONS` 里的轴号操作数改成 `K3`。"""
    if item.get("mnemonic") not in review.AXIS_INSTRUCTIONS:
        return item
    operands = list(item.get("operands") or [])
    out = []
    for operand in operands:
        out.append("K3" if re.fullmatch(r"K[1-4]", operand or "") else operand)
    text = item["text"]
    for old, new in zip(operands, out):
        if old != new:
            text = re.sub(r"(?<![A-Za-z0-9])%s(?![0-9])" % re.escape(old), new, text)
    return {"text": text, "mnemonic": item["mnemonic"], "operands": out}


def main(argv=None):
    parser = argparse.ArgumentParser(description="真实工程上的判据变异测试")
    parser.add_argument("--root", default=os.environ.get("MITSUBISHI_ROOT",
                                                         DEFAULT_ROOT),
                        help="资料库根目录（默认 %s）" % DEFAULT_ROOT)
    parser.add_argument("--verbose", action="store_true", help="打印每条的实际码集")
    parser.add_argument("--show", action="store_true",
                        help="打印每条发现的全文（消息/证据/反证/改法/验证），供人读")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.root):
        print("资料库不存在：%s" % args.root, file=sys.stderr)
        return 2

    failures, skipped, passed = [], [], []
    print("变异测试  资料库 %s" % args.root)
    print("-" * 78)
    for code, desc, relative, mutate, allow in CASES:
        path = os.path.join(args.root, relative)
        if not os.path.isfile(path):
            skipped.append((code, "缺工程 %s" % relative))
            print("%-5s %-34s 跳过（缺 %s）" % (code, desc, relative))
            continue
        instructions, context = load(args.root, relative)
        base, _ = codes(instructions, context)
        if code in base:
            failures.append((code, "基线就报 %s，变异前后分不清" % code))
            print("%-5s %-34s 失败（基线已有）" % (code, desc))
            continue
        mutated, mutated_context = mutate(list(instructions), dict(context))
        mutated_findings, _ = findings_of(mutated, mutated_context)
        got = {item["code"] for item in mutated_findings}
        extra = got - base - {code} - set(allow)
        if code not in got:
            failures.append((code, "变异后没报"))
            print("%-5s %-34s 失败（没报）%s" % (
                code, desc, "  实际 %s" % sorted(got) if got else ""))
        elif extra:
            failures.append((code, "附带无关发现 %s" % sorted(extra)))
            print("%-5s %-34s 失败（附带 %s）" % (code, desc, sorted(extra)))
        else:
            passed.append(code)
            print("%-5s %-34s 通过%s" % (
                code, desc,
                "  报出 %s" % sorted(got) if args.verbose else ""))
            if args.show:
                for item in mutated_findings:
                    if item["code"] == code:
                        show(item)

    print("-" * 78)
    for code, desc, relative in REAL_CASES:
        path = os.path.join(args.root, relative)
        if not os.path.isfile(path):
            skipped.append((code, "缺工程 %s" % relative))
            print("%-5s %-34s 跳过（缺 %s）" % (code, desc, relative))
            continue
        instructions, context = load(args.root, relative)
        real_findings, _ = findings_of(instructions, context)
        got = {item["code"] for item in real_findings}
        if code in got:
            passed.append(code)
            print("%-5s %-34s 通过（真实缺陷）" % (code, desc))
            if args.show:
                for item in real_findings:
                    if item["code"] == code:
                        show(item)
        else:
            failures.append((code, "真实工程上没有报出来"))
            print("%-5s %-34s 失败（真实缺陷没报）" % (code, desc))

    total = len(CASES) + len(REAL_CASES)
    print()
    print("通过 %d ｜ 失败 %d ｜ 跳过 %d（共 %d 项）" % (
        len(passed), len(failures), len(skipped), total))
    covered = sorted(set(passed))
    missing = [name for name in sorted(review.FIXES) if name not in covered]
    if missing:
        print("没有被这套用例覆盖的判据：%s" % "、".join(missing))
    if failures:
        for code, reason in failures:
            print("  %s：%s" % (code, reason))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
