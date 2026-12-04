# -*- coding: utf-8 -*-
"""gxw3_open_probe32.py — 只读打开工程副本，验证官方 Open Interface 的 callid 通路，
并顺带读回 CPU 型号与 POU 名称；加显式开关后可在副本上编译/重建/另存（第 6 层）。

必须在 **32 位** Python 里运行（`GXW3Call.dll` 是 PE32）。默认只做预演，
加 `--yes` 才真的打开工程。

默认路径只调用只读方法，**不做任何写操作**：
`OpenProject` → `GetCulture` → `GetPlcTypeString` → `GetPOUNames` → `CloseProject`。
不编译、不保存、不下载、不连 PLC。

第 6 层（编译 / 重建 / 保存）**必须显式开关**：
- `--build`：在副本上跑 `BuildProject`，回显 error/warning/checkWarning 三个计数；
- `--rebuild N`：跑 `RebuildProject(N, 1)`，`N` 是 `lLabelAssignmentType`；
- `--save-copy DIR`：`SaveProject` 后把副本另存到 `DIR`，供下一轮回读比对。
给了这三个开关中的前两个之一，副本会以 `pbIsReadOnly = 0` 打开——**写权限只给
`%TEMP%` 下的副本，原件从头到尾没被打开**。脚本跑完会打印原件编译前后的
SHA-256，两者必须一致。

第 7 层（仿真回读）**必须显式开关**：
- `--sim`：`View.StartSimulator` 启动 GX Simulator3，再用
  `Communication.ReadDeviceRandom` 只读监控 `--sim-devices` 指定的软元件，
  最后在 `finally` 里 `StopSimulator`。**这是全脚本唯一会拉起新进程的地方**
  （`Sim3Dlg.exe`）。
只调 `ReadDeviceRandom`（只读）。同类的 `DeviceWriteOpen`/`DeviceWriteRun`/
`DeviceWriteClose`（槽 88/89/90）与 `Download`（槽 142）**接口层面存在，本脚本
不定义、不调用**——不写值到真机靠的是这份代码，不是接口缺失。

安全约束（硬编码，不提供关闭开关）：
- 只复制到系统临时目录再打开，**永不打开原件**；
- 默认 `pbIsReadOnly = 1`；只有 `--build`/`--rebuild` 才在副本上给 0；
- `lUserInterfaceMode = 2`（隐藏启动，CloseProject 后进程退出）；
- 无论成败都尝试 `CloseProject`，并删除临时副本（`--save-copy` 的另存件除外）。

用法：
  python gxw3_open_probe32.py --file <project.gx3>          # 预演，不打开
  python gxw3_open_probe32.py --file <project.gx3> --yes    # 真的打开副本
  python gxw3_open_probe32.py --file <p.gx3> --yes --build --save-copy <dir>

**路径必须给绝对路径**（`--file` 以外都行，但给了相对路径会先 `resolve()`）：
`--export-xml` / `--export-devices` 的路径会原样交给 GX DLL，而 DLL 按**它自己的**
工作目录解析相对路径。实测 `--export-xml work/xml` 得到
`ExportProjectXml hr=0x00000001 rc=6400`、**文件不生成**；换绝对路径 `hr=0 rc=0`。
所以 `dll_path()` 统一先 `resolve()`，并在用相对写法时打一行「已解析为 …」。

退出码：0 成功；2 参数/环境错误；3 打开或读取失败；4 非 32 位宿主。
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from ctypes import (
    POINTER, byref, c_long, c_ubyte, c_uint64, c_ulong, c_ushort, c_void_p,
)
from pathlib import Path

# 嵌入版 Python（官方 `embed-win32` 包，带 `python313._pth`）跑脚本时**不把脚本目录
# 放进 `sys.path`**——它只认 `._pth` 里那两行。所以下面几个同目录的 `import cli_fail`
# 一个都找不到。1.150.0 照着文档在 32 位宿主上真跑了一次才暴露：
# **这条命令从 1.118.0 起就没通过。**
# 这一行必须在 `import cli_fail` 之前，否则 `except ImportError` 也救不了。
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli_fail  # noqa: E402  （导入即把 stdio 钉成 UTF-8，见 cli_fail.utf8_stdio）
import version_info  # noqa: E402
from plcopen_xml import (  # noqa: E402
    judge_plcopen_export,
    parse_plcopen_instructions,
    read_text_guess,
    summarize_instructions,
    summarize_plcopen_xml,
)


def default_dll() -> Path:
    """按系统环境变量定位 GXW3Call.dll，不写死盘符。

    GX Works3 装在 32 位程序目录下，因此优先 `ProgramFiles(x86)`，
    退而用 `ProgramFiles`（个别环境会把 MELSOFT 装到 64 位目录）。
    """
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if not base:
            continue
        candidate = Path(base) / "MELSOFT" / "GPPW3" / "GXW3Call.dll"
        if candidate.is_file():
            return candidate
    return Path("MELSOFT") / "GPPW3" / "GXW3Call.dll"


DLL = default_dll()

CLSID_PROJECT = "{B8FB0F14-3102-4C45-BC50-DDD931402475}"
IID_PROJECT = "{E08D3C60-12E5-4F3C-9A79-315CFBFE3389}"
CLSID_PRODUCT = "{8DA501E2-A5C2-48F5-9E18-B396FE88C5DC}"
IID_PRODUCT = "{7AD9A457-0428-4B0D-9BB0-7DD3267821F6}"
CLSID_VIEW = "{9B637ECA-AD0C-44A8-A8DC-8D84AA631894}"
IID_VIEW = "{8BC7E5AD-7B5D-443D-8BD7-08A098327080}"
CLSID_COMMUNICATION = "{59F35404-36D9-4291-92DE-1E8F5F540F13}"
IID_COMMUNICATION = "{69F228F8-5EC3-4DC6-B870-63DC1A258AEE}"
IID_IUNKNOWN = "{00000000-0000-0000-C000-000000000046}"

VTBL_INITIALIZE = 7
VTBL_OPEN_PROJECT = 10
VTBL_CLOSE_PROJECT = 11
VTBL_GET_CULTURE = 12
VTBL_GET_PLC_TYPE_STRING = 8
VTBL_GET_POU_NAMES = 60
VTBL_EXPORT_USED_DEVICE_AND_LABEL = 95
VTBL_EXPORT_PROJECT_XML = 24
VTBL_SAVE_PROJECT = 13
VTBL_IS_PROJECT_MODIFIED = 37
VTBL_IS_PROJECT_COMPILED = 38
VTBL_BUILD_PROJECT = 40
VTBL_REBUILD_PROJECT = 41
# View 类：启停仿真。这两个是唯一会拉起新进程（Sim3Dlg.exe）的方法。
VTBL_START_SIMULATOR = 29
VTBL_STOP_SIMULATOR = 30
# Communication 类：只读软元件监控。注意同一类里还有 DeviceWriteOpen/Run/Close
# （槽 88/89/90）和 Download（槽 142）——**接口层面写能力是存在的**，
# 不写值到真机靠的是代码纪律，不是接口缺失。本脚本不定义那些槽。
VTBL_READ_DEVICE_RANDOM = 23
#: 位设备读通道：`ReadDeviceRandom`(23) 只支持**字**设备，位设备直接返回
#: `0x10000032`（设备指定矛盾）。要读 `X`/`Y`/`M` 必须走这三个槽：
#: 开读会话 → 按位/字/双字/四字分组批量读 → 关会话。
VTBL_DEVICE_READ_OPEN = 85
VTBL_DEVICE_READ_RUN = 86
VTBL_DEVICE_READ_CLOSE = 87
EXPORT_FORMAT_PLCopen = 1

# 隐藏启动：CloseProject 后 GX 进程退出。0/1 会显示窗口且不退出。
UI_MODE_HIDDEN = 2

# _ST_OBJNAME：唯一字段 wcNameStr: ushort[257]，按 pack 1 排布 = 514 字节。
# 本结构没有对齐填充，声明尺寸与实际步长一致；别的结构体不一定（见模块文档）。
OBJNAME_CHARS = 257
ST_OBJNAME_SIZE = OBJNAME_CHARS * 2

def parse_used_devices(text: str) -> list[dict]:
    """解析 `ExportUsedDeviceAndLabel` 的输出。

    坑：**文件扩展名是调用方给的，内容却由 GX 决定**。本机实测导出成 `.csv`
    的文件里装的是 JSON（UTF-8 with BOM，单行 `{"Records":[...]}`）。所以这里
    先按 JSON 试，失败再当分隔文本处理，两种情况都不抛异常。
    """
    stripped = text.lstrip("\ufeff").strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            return []
        records = data.get("Records")
        return [r for r in records if isinstance(r, dict)] if isinstance(records, list) else []
    return []


def summarize_used_devices(records: list[dict], limit: int = 12) -> list[str]:
    """把软元件记录压成可读摘要：按 POU 分组，标注访问类型。"""
    if not records:
        return ["  （没有解析出软元件记录）"]
    by_pou: dict[str, list[dict]] = {}
    for item in records:
        by_pou.setdefault(str(item.get("DataName") or "?"), []).append(item)
    out = [f"  软元件记录 {len(records)} 条，涉及 {len(by_pou)} 个 POU/文件"]
    for pou, items in by_pou.items():
        devices = []
        for item in items[:limit]:
            access = item.get("AccessType")
            comment = item.get("Comment")
            piece = f"{item.get('Device')}[{access}]"
            if comment:
                piece += f"({comment})"
            devices.append(piece)
        more = f" …+{len(items) - limit}" if len(items) > limit else ""
        out.append(f"    {pou}: {', '.join(devices)}{more}")
    return out


def summarize_export(path: Path, head_lines: int = 5) -> list[str]:
    """把导出文件压成几行可打印摘要：编码、字节数、行数、前几行。"""
    encoding, text = read_text_guess(path)
    lines = [line for line in text.splitlines() if line.strip()]
    out = [
        f"  文件     {path.name}（{path.stat().st_size} 字节，编码 {encoding}）",
        f"  有效行数 {len(lines)}",
    ]
    for line in lines[:head_lines]:
        out.append(f"    {line[:120]}")
    if head_lines > 0 and len(lines) > head_lines:
        out.append(f"    …（还有 {len(lines) - head_lines} 行）")
    return out


def decode_objname(block: bytes) -> str:
    """从 `_ST_OBJNAME` 的 pack-1 字节块解出名称。

    UTF-16LE、NUL 结尾、定长 257 个宽字符。不用 `wstring_at`，因为
    数组元素之间没有长度字段，只能按固定步长切。
    """
    if len(block) < ST_OBJNAME_SIZE:
        raise ValueError(f"字节块太短：{len(block)} < {ST_OBJNAME_SIZE}")
    text = block[:ST_OBJNAME_SIZE].decode("utf-16-le", errors="replace")
    return text.split("\x00", 1)[0]


def read_objnames(base: int, count: int) -> list[str]:
    """按固定步长从服务端返回的数组里读 count 个名称。

    步长按 pack 1 手算，**不信类型库的声明尺寸**——上游实测过某些结构
    声明 504 字节却写了 3.5 KB。`_ST_OBJNAME` 恰好声明与实际一致。
    """
    if count <= 0:
        return []
    raw = ctypes.string_at(base, ST_OBJNAME_SIZE * count)
    return [
        decode_objname(raw[i * ST_OBJNAME_SIZE:(i + 1) * ST_OBJNAME_SIZE])
        for i in range(count)
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def of(cls, text: str) -> "GUID":
        parts = text.strip().strip("{}").split("-")
        guid = cls()
        guid.Data1 = int(parts[0], 16)
        guid.Data2 = int(parts[1], 16)
        guid.Data3 = int(parts[2], 16)
        for index, byte in enumerate(bytes.fromhex(parts[3] + parts[4])):
            guid.Data4[index] = byte
        return guid


def slot(pointer: c_void_p, index: int):
    """取接口指针第 index 个 vtable 槽。早期绑定的关键：绕开 IDispatch/VARIANT。"""
    return ctypes.cast(pointer, POINTER(POINTER(c_void_p))).contents[index]


def create(dll, clsid: str, iid: str) -> c_void_p:
    factory = c_void_p()
    hr = dll.DllGetClassObject(
        byref(GUID.of(clsid)), byref(GUID.of(IID_IUNKNOWN)), byref(factory)
    )
    if hr != 0 or not factory:
        raise RuntimeError(f"DllGetClassObject hr=0x{hr & 0xFFFFFFFF:08X}")
    instantiate = ctypes.WINFUNCTYPE(
        c_long, c_void_p, c_void_p, POINTER(GUID), POINTER(c_void_p)
    )(slot(factory, 3))
    unknown = c_void_p()
    hr = instantiate(factory, None, byref(GUID.of(IID_IUNKNOWN)), byref(unknown))
    if hr != 0 or not unknown:
        raise RuntimeError(f"CreateInstance hr=0x{hr & 0xFFFFFFFF:08X}")
    query = ctypes.WINFUNCTYPE(c_long, c_void_p, POINTER(GUID), POINTER(c_void_p))(
        slot(unknown, 0)
    )
    target = c_void_p()
    hr = query(unknown, byref(GUID.of(iid)), byref(target))
    if hr != 0 or not target:
        raise RuntimeError(f"QueryInterface hr=0x{hr & 0xFFFFFFFF:08X}")
    return target


def sha256_of(path: Path) -> str:
    """算文件指纹。用于证明「原件没被写过」，也用于对比保存前后的副本。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dll_path(spec) -> Path:
    """交给 GX DLL 的路径**必须先变成绝对路径**。

    实测（1.152.37，本机 `三菱FB.gx3`）：

    | `--export-xml` | 结果 |
    | --- | --- |
    | `work/xml`（相对） | `ExportProjectXml hr=0x00000001 rc=6400 导出错误=0`，**文件不生成** |
    | `C:/…/work/xml`（绝对） | `hr=0x00000000 rc=0`，`1 284 138` 字节的 XML 正常写出 |

    原因：DLL 按**它自己的**工作目录解析相对路径，而我们在 Python 这一侧用
    `Path(spec)` 去 `is_file()`——两边 cwd 不是一个，「导出失败」和「文件在哪」
    于是同时错。用户看到的只有 `rc=6400`，和「工程坏了」长得一模一样。

    所以：先 `resolve()` 再交给 DLL，并在用相对路径时明说已解析成哪个绝对路径。
    """
    path = Path(spec)
    return path.resolve()


def _note_relative(spec, resolved: Path) -> None:
    """相对路径已经改写成绝对路径时，把这件事说给用户听。"""
    if not Path(spec).is_absolute():
        print(f"  注意：{spec} 是相对路径，已按当前目录解析为 {resolved}"
              f"（GX DLL 不认相对路径，实测会 rc=6400 且不生成文件）")


def run_build(project, callid, oleaut32, args, copy: Path) -> dict:
    """第 6 层：编译 / 重建 / 保存。**只在 `--build` 或 `--rebuild` 时被调用。**

    这个函数是整个脚本里唯一会写东西的地方，而且写的是 `%TEMP%` 下的副本：
    `BuildProject`/`RebuildProject` 会更新副本内部的编译结果，`SaveProject`
    会把副本落盘。原件从头到尾没被打开过。

    返回码一律不当结论：`BuildProject` 的 error/warning/checkWarning 三个计数
    才是内容，返回码 0 不证明编译通过、非 0 也不证明失败。
    """
    summary: dict = {}

    # 编译前先问一次状态，编译后再问一次——0 → 1 才是「编译真的生效」的证据。
    try:
        is_compiled = ctypes.WINFUNCTYPE(
            c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long), POINTER(c_long)
        )(slot(project, VTBL_IS_PROJECT_COMPILED))
        before = c_long(-1)
        rc_before = c_long(-1)
        hr_before = is_compiled(project, callid, byref(before), byref(rc_before))
        print(f"IsProjectCompiled(前) hr=0x{hr_before & 0xFFFFFFFF:08X} "
              f"rc={rc_before.value} 已编译={before.value}")
        summary["compiled_before"] = before.value
    except OSError as error:
        print(f"IsProjectCompiled(前) 崩溃 -> {error}")
        summary["compiled_before"] = None

    errors = c_long(-1)
    warnings = c_long(-1)
    check_warnings = c_long(-1)
    rc_build = c_long(-1)

    if args.rebuild is not None:
        # lLabelAssignmentType：1 保留现有标签分配、2 重新分配（XML 导入后用）。
        # 上游记录 0/3 返回 0x1001；这里不猜，原样回显返回码。
        try:
            rebuild = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte), c_long, c_long,
                POINTER(c_long), POINTER(c_long), POINTER(c_long), POINTER(c_long),
            )(slot(project, VTBL_REBUILD_PROJECT))
            started = time.monotonic()
            hr_build = rebuild(
                project, callid, args.rebuild, 1,
                byref(errors), byref(warnings), byref(check_warnings), byref(rc_build),
            )
            elapsed = time.monotonic() - started
            print(f"RebuildProject(labelType={args.rebuild}, check=1) "
                  f"hr=0x{hr_build & 0xFFFFFFFF:08X} rc={rc_build.value} "
                  f"耗时 {elapsed:.1f}s")
        except OSError as error:
            print(f"RebuildProject 崩溃 -> {error}")
            summary["build"] = "crash"
            return summary
    else:
        try:
            build = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte),
                POINTER(c_long), POINTER(c_long), POINTER(c_long), POINTER(c_long),
            )(slot(project, VTBL_BUILD_PROJECT))
            started = time.monotonic()
            hr_build = build(
                project, callid,
                byref(errors), byref(warnings), byref(check_warnings), byref(rc_build),
            )
            elapsed = time.monotonic() - started
            print(f"BuildProject hr=0x{hr_build & 0xFFFFFFFF:08X} "
                  f"rc={rc_build.value} 耗时 {elapsed:.1f}s")
        except OSError as error:
            print(f"BuildProject 崩溃 -> {error}")
            summary["build"] = "crash"
            return summary

    print(f"  错误 {errors.value} ｜ 警告 {warnings.value} ｜ "
          f"检查警告 {check_warnings.value}")
    summary["errors"] = errors.value
    summary["warnings"] = warnings.value
    summary["check_warnings"] = check_warnings.value
    summary["build_rc"] = rc_build.value

    # 编译后再问状态。这一步是「编译是否真的生效」的独立证据。
    try:
        is_compiled = ctypes.WINFUNCTYPE(
            c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long), POINTER(c_long)
        )(slot(project, VTBL_IS_PROJECT_COMPILED))
        after = c_long(-1)
        rc_after = c_long(-1)
        hr_after = is_compiled(project, callid, byref(after), byref(rc_after))
        print(f"IsProjectCompiled(后) hr=0x{hr_after & 0xFFFFFFFF:08X} "
              f"rc={rc_after.value} 已编译={after.value}")
        summary["compiled_after"] = after.value
        if summary.get("compiled_before") == 0 and after.value == 1:
            print("  证据：编译状态 0 → 1，说明编译结果真的落进了工程")
        elif summary.get("compiled_before") == after.value:
            print("  注意：编译前后状态相同，不能据此认为编译未生效"
                  "（可能本来就是已编译状态）")
    except OSError as error:
        print(f"IsProjectCompiled(后) 崩溃 -> {error}")
        summary["compiled_after"] = None

    # 保存：把副本落盘。**只有显式给了 --save-copy 才存**，否则副本随临时目录一起删。
    if args.save_copy:
        try:
            save = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long)
            )(slot(project, VTBL_SAVE_PROJECT))
            rc_save = c_long(-1)
            started = time.monotonic()
            hr_save = save(project, callid, byref(rc_save))
            elapsed = time.monotonic() - started
            print(f"SaveProject hr=0x{hr_save & 0xFFFFFFFF:08X} "
                  f"rc={rc_save.value} 耗时 {elapsed:.1f}s")
            summary["save_rc"] = rc_save.value
            if rc_save.value == 0 and copy.is_file():
                out_dir = Path(args.save_copy)
                out_dir.mkdir(parents=True, exist_ok=True)
                saved = out_dir / f"{copy.stem}_saved{copy.suffix}"
                shutil.copy2(copy, saved)
                print(f"  已另存 {saved}（{saved.stat().st_size} 字节）")
                print(f"  SHA-256 {sha256_of(saved)[:16]}…")
                print("  回读验证：对新文件再跑一次本脚本（不带 --build）即可")
                summary["saved"] = str(saved)
            else:
                print(f"  FAIL：rc={rc_save.value} 但副本未落盘")
        except OSError as error:
            print(f"SaveProject 崩溃 -> {error}")
            summary["save_rc"] = None

    return summary


#: 位软元件前缀（长的排前面，否则 `SM8000` 会被切成 `S`+`M8000`）。
_BIT_PREFIXES = ("SM", "SB", "ST", "LT", "LC", "DX", "DY",
                 "X", "Y", "M", "L", "B", "F", "V", "S")
#: 字软元件前缀。
_WORD_PREFIXES = ("SD", "SW", "ZR", "D", "W", "R", "Z")


def device_group(address: str):
    """`X0` → `"bit"`、`D100` → `"word"`；**认不出返回 `None`，不猜**。

    `DeviceReadRun` 按位/字/双字/四字分四组传参，**分错组直接报「设备指定矛盾」**，
    所以宁可跳过也不硬塞。`T`/`C` 按当前值算字设备，但它们在位/字两种用法上都
    合法，这里不收——判不准就不判。
    """
    upper = (address or "").strip().upper()
    for prefix in _BIT_PREFIXES:
        if upper.startswith(prefix):
            return "bit"
    for prefix in _WORD_PREFIXES:
        if upper.startswith(prefix):
            return "word"
    return None


def _string_array(names, marshal, oleaut32):
    """构造 `DeviceReadRun` 的 `ushort*` 参数。

    类型库对这个参数的描述只有 `ushort*`，**不足以断定是 `wchar_t**` 还是 `BSTR*`**
    （同族的 `ReadDeviceRandom` 写的是 `BSTR*`，这个没写）。所以两种编组都支持，
    由调用方各试一次、以实测为准——这正是本项目一贯的做法：不猜，试。
    """
    if not names:
        return None, None
    if marshal == "bstr":
        array = (c_void_p * len(names))()
        for index, name in enumerate(names):
            array[index] = oleaut32.SysAllocString(name)
        return array, None
    buffers = [ctypes.create_unicode_buffer(name) for name in names]
    array = (c_void_p * len(names))(
        *[ctypes.cast(buffer, c_void_p) for buffer in buffers])
    return array, buffers


def read_devices_run(comm, callid, bits, words, marshal, oleaut32) -> dict:
    """`DeviceReadOpen`(85) → `DeviceReadRun`(86) → `DeviceReadClose`(87)。

    这是**唯一能读位设备**的通道。`ReadDeviceRandom`(23) 只支持字设备，位设备
    返回 `0x10000032`（设备指定矛盾）——那是「这个法子不适用」，不是「仿真没连上」，
    两者别混判。

    只读：`DeviceRead*` 三个槽全是读；同族的 `DeviceWriteOpen`/`DeviceWriteRun`
    一个都不碰。
    """
    out: dict = {"marshal": marshal, "bits": {}, "words": {}}
    read_open = ctypes.WINFUNCTYPE(
        c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long)
    )(slot(comm, VTBL_DEVICE_READ_OPEN))
    read_close = ctypes.WINFUNCTYPE(
        c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long)
    )(slot(comm, VTBL_DEVICE_READ_CLOSE))
    read_run = ctypes.WINFUNCTYPE(
        c_long, c_void_p, POINTER(c_ubyte), c_long,
        c_ulong, c_ulong, c_ulong, c_ulong,
        c_void_p, c_void_p, c_void_p, c_void_p,
        POINTER(c_ushort), POINTER(c_ushort),
        POINTER(c_ulong), POINTER(c_uint64), POINTER(c_long),
    )(slot(comm, VTBL_DEVICE_READ_RUN))

    rc = c_long(-1)
    hr_open = read_open(comm, callid, byref(rc))
    print(f"  DeviceReadOpen  hr=0x{hr_open & 0xFFFFFFFF:08X} rc={rc.value}")
    out["open_rc"] = rc.value
    if hr_open != 0 or rc.value != 0:
        print("  FAIL：读会话没打开")
        return out

    bit_array, bit_keep = _string_array(bits, marshal, oleaut32)
    word_array, word_keep = _string_array(words, marshal, oleaut32)
    bit_values = (c_ushort * max(1, len(bits)))()
    word_values = (c_ushort * max(1, len(words)))()
    rc_run = c_long(-1)
    try:
        hr_run = read_run(
            comm, callid, 0,
            len(bits), len(words), 0, 0,
            bit_array, word_array, None, None,
            bit_values, word_values, None, None, byref(rc_run),
        )
    finally:
        if marshal == "bstr":
            for array in (bit_array, word_array):
                if not array:
                    continue
                for index in range(len(array)):
                    if array[index]:
                        oleaut32.SysFreeString(array[index])
        del bit_keep, word_keep
    print(f"  DeviceReadRun({marshal}) 位 {len(bits)} 个 / 字 {len(words)} 个 "
          f"hr=0x{hr_run & 0xFFFFFFFF:08X} rc={rc_run.value}")
    out["run_rc"] = rc_run.value
    if hr_run == 0 and rc_run.value == 0:
        out["bits"] = {name: bit_values[i] for i, name in enumerate(bits)}
        out["words"] = {name: word_values[i] for i, name in enumerate(words)}
    rc_close = c_long(-1)
    hr_close = read_close(comm, callid, byref(rc_close))
    print(f"  DeviceReadClose hr=0x{hr_close & 0xFFFFFFFF:08X} rc={rc_close.value}")
    out["close_rc"] = rc_close.value
    return out


def run_sim(project, callid, oleaut32, args, dll) -> dict:
    """第 7 层：启动 GX Simulator3 → 只读监控几个软元件 → 停掉仿真。

    **只在 `--sim` 时被调用，而且这是全脚本唯一会拉起新进程的地方**
    （`Sim3Dlg.exe`）。停仿真放在 `finally` 里，无论读值成功与否都会执行。

    读值走两条通道：`ReadDeviceRandom`（槽 23，**只支持字设备**，位设备返回
    `0x10000032` 设备指定矛盾）与 `DeviceReadOpen/Run/Close`（槽 85/86/87，
    位字都能读）。同类的 `DeviceWriteOpen`/`Run`/`Close` 与 `Download` 一律不碰
    ——**接口层面写能力是存在的，不写靠的是这份代码**。
    """
    summary: dict = {"started": False}
    view = None
    try:
        view = create(dll, CLSID_VIEW, IID_VIEW)
        ctypes.WINFUNCTYPE(c_long, c_void_p, c_void_p)(slot(view, VTBL_INITIALIZE))(
            view, None
        )
        start_sim = ctypes.WINFUNCTYPE(
            c_long, c_void_p, POINTER(c_ubyte), c_long, POINTER(c_long)
        )(slot(view, VTBL_START_SIMULATOR))
        rc_start = c_long(-1)
        started_at = time.monotonic()
        hr_start = start_sim(view, callid, args.sim_mode, byref(rc_start))
        elapsed = time.monotonic() - started_at
        # 调用过就算"已尝试启动"，StopSimulator 必须执行（重复停无害）
        summary["started"] = True
        summary["start_rc"] = rc_start.value
        print(f"StartSimulator(mode={args.sim_mode}) "
              f"hr=0x{hr_start & 0xFFFFFFFF:08X} rc={rc_start.value} "
              f"耗时 {elapsed:.1f}s")
        # 上游记录 0x1026 可能"返回非 0 但仿真器实际已启动"，所以不按返回码断言失败
        if rc_start.value not in (0, 0x1026):
            print(f"  注意：rc={rc_start.value} 非 0，但上游记录过"
                  "「0x1026 但仿真器实际已启动」，继续尝试读值")

        addresses = [item.strip() for item in args.sim_devices.split(",") if item.strip()]
        if not addresses:
            print("  没给 --sim-devices，跳过读值")
            return summary

        bits, words, skipped = [], [], []
        for address in addresses:
            group = device_group(address)
            if group == "bit":
                bits.append(address)
            elif group == "word":
                words.append(address)
            else:
                skipped.append(address)
        print(f"  位设备 {bits or '（无）'} ｜ 字设备 {words or '（无）'}"
              + (f" ｜ 跳过 {skipped}（前缀认不出，不猜）" if skipped else ""))

        comm = create(dll, CLSID_COMMUNICATION, IID_COMMUNICATION)
        ctypes.WINFUNCTYPE(c_long, c_void_p, c_void_p)(
            slot(comm, VTBL_INITIALIZE)
        )(comm, None)

        random_values: dict = {}
        # ---- 通道一：ReadDeviceRandom(23)，**只支持字设备** ----
        if args.sim_method in ("random", "both") and words:
            read_random = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte), POINTER(c_void_p),
                c_ulong, POINTER(c_ushort), POINTER(c_long),
            )(slot(comm, VTBL_READ_DEVICE_RANDOM))
            # BSTR 数组：每个元素单独 SysAllocString，读完逐个 SysFreeString
            array = (c_void_p * len(words))()
            for index, address in enumerate(words):
                array[index] = oleaut32.SysAllocString(address)
            values = (c_ushort * len(words))()
            rc_read = c_long(-1)
            try:
                hr_read = read_random(
                    comm, callid, ctypes.cast(array, POINTER(c_void_p)),
                    len(words), values, byref(rc_read),
                )
            finally:
                for index in range(len(words)):
                    if array[index]:
                        oleaut32.SysFreeString(array[index])
            print(f"  ReadDeviceRandom({len(words)} 个字设备) "
                  f"hr=0x{hr_read & 0xFFFFFFFF:08X} rc={rc_read.value}")
            summary["read_rc"] = rc_read.value
            if hr_read == 0 and rc_read.value == 0:
                random_values = {a: values[i] for i, a in enumerate(words)}
                for address, value in random_values.items():
                    print(f"    {address:<8} = {value}")
            else:
                print("    FAIL：这个通道读不到（位设备本来就该走 DeviceReadRun）")

        # ---- 通道二：DeviceReadRun(86)，位/字都能读 ----
        if args.sim_method in ("run", "both") and (bits or words):
            for marshal in ("wchar", "bstr"):
                print(f"  DeviceReadRun 编组尝试：{marshal}")
                run = read_devices_run(comm, callid, bits, words, marshal, oleaut32)
                summary["run"] = run
                if run.get("run_rc") == 0:
                    for address, value in run["bits"].items():
                        print(f"    {address:<8} = {value}")
                    for address, value in run["words"].items():
                        print(f"    {address:<8} = {value}")
                    # 两个字设备通道都成功时交叉核对——同一批值两个独立方法读到
                    # 相同结果，才说明读值链路真的通了，而不是某个方法自己编的。
                    shared = [a for a in run["words"] if a in random_values]
                    if shared:
                        same = [a for a in shared
                                if int(run["words"][a]) == int(random_values[a])]
                        print(f"    交叉核对：{len(same)}/{len(shared)} 一致"
                              + ("" if len(same) == len(shared)
                                 else f"  不一致：{[a for a in shared if a not in same]}"))
                        summary["cross_check"] = {
                            "shared": len(shared), "same": len(same)}
                    break
                print(f"    {marshal} 编组不成立，换下一种")
        return summary
    except (OSError, RuntimeError) as error:
        print(f"仿真回读失败 -> {error}")
        summary["error"] = str(error)
        return summary
    finally:
        if view is not None and summary.get("started"):
            try:
                stop_sim = ctypes.WINFUNCTYPE(
                    c_long, c_void_p, POINTER(c_ubyte), POINTER(c_long)
                )(slot(view, VTBL_STOP_SIMULATOR))
                rc_stop = c_long(-1)
                hr_stop = stop_sim(view, callid, byref(rc_stop))
                print(f"StopSimulator hr=0x{hr_stop & 0xFFFFFFFF:08X} "
                      f"rc={rc_stop.value}")
            except OSError as error:
                print(f"StopSimulator 崩溃 -> {error}")
                print("  如果 Sim3Dlg.exe 还在，请手动结束它")


def main() -> int:
    parser = argparse.ArgumentParser(description="只读打开工程副本，验证 callid 通路")
    parser.add_argument("--file", required=True, help="要打开的 .gx3（只读副本）")
    parser.add_argument("--yes", action="store_true", help="确认真的打开（默认只预演）")
    parser.add_argument("--timeout", type=int, default=5000, help="wTimeOut 毫秒")
    parser.add_argument("--pou-type", type=int, default=0,
                        help="GetPOUNames 的 lPOUType（0/2/4 列全部，1/3 只列程序）")
    parser.add_argument("--export-devices", metavar="DIR", default=None,
                        help="额外导出「已用软元件与标签」CSV 到 DIR（默认不导出）")
    parser.add_argument("--export-xml", metavar="DIR", default=None,
                        help="额外导出 PLCopen XML 到 DIR（默认不导出；未转换工程会得到空正文）")
    parser.add_argument("--build", action="store_true",
                        help="第 6 层：在副本上跑 BuildProject（需同时给 --yes）")
    parser.add_argument("--rebuild", metavar="LABEL_TYPE", type=int, default=None,
                        help="第 6 层：跑 RebuildProject(LABEL_TYPE, 1)；1=保留标签分配，2=重新分配")
    parser.add_argument("--save-copy", metavar="DIR", default=None,
                        help="第 6 层：SaveProject 后把副本另存到 DIR（需 --build 或 --rebuild）")
    parser.add_argument("--sim", action="store_true",
                        help="第 7 层：启动 GX Simulator3 并只读监控软元件（**会拉起新进程**）")
    parser.add_argument("--sim-mode", type=int, default=0,
                        help="StartSimulator 的 lStartUpMode（上游记录 0 可用）")
    parser.add_argument("--sim-devices", default="X0,Y0,M0,D0",
                        help="要读的软元件，逗号分隔（默认 X0,Y0,M0,D0）")
    parser.add_argument("--sim-method", choices=("random", "run", "both"),
                        default="both",
                        help="读值通道：random=ReadDeviceRandom（只支持字设备）、"
                             "run=DeviceReadRun（位/字都能读）、both=两条都跑并交叉核对")
    parser.add_argument("--writable", action="store_true",
                        help="只把副本以可写方式打开（pbIsReadOnly=0），**不编译、不保存**。"
                             "第 7 层需要它：只读打开时 StartSimulator 直接 rc=0x1017")
    version_info.add_version_argument(parser, "gxw3_open_probe32.py")
    args = parser.parse_args()

    if args.save_copy and not (args.build or args.rebuild):
        print("FAIL：--save-copy 必须和 --build 或 --rebuild 一起用"
              "（没有编译过就保存，等于把原样副本复制一份，没有意义）")
        return 2
    if args.build and args.rebuild is not None:
        print("FAIL：--build 与 --rebuild 只能选一个")
        return 2

    if sys.maxsize > 2**32:
        print("FAIL：这是 64 位解释器，GXW3Call.dll 是 PE32，加载会 WinError 193。")
        print("      请用 32 位 Python（包里不带解释器，见 references/open-interface.md）")
        return 4

    source = Path(args.file)
    if not source.is_file():
        print(f"FAIL：文件不存在 {source}")
        return 2
    if not DLL.is_file():
        print(f"FAIL：DLL 不存在 {DLL}")
        return 2

    # 可写打开与「编译」是两件事：第 7 层只要可写权限，不该顺带编译。
    want_write = bool(args.build or args.rebuild or args.writable)

    if not args.yes:
        print("预演模式（未打开任何工程）：")
        print(f"  源文件   {source}（{source.stat().st_size} 字节）")
        if want_write:
            print("  将复制到系统临时目录后以 **可写** 方式打开副本"
                  "（pbIsReadOnly=0），lUserInterfaceMode=2（隐藏启动）")
        else:
            print("  将复制到系统临时目录后以只读方式打开"
                  "（pbIsReadOnly=1），lUserInterfaceMode=2（隐藏启动）")
        print("  会调用 Project.OpenProject → Product.GetCulture → "
              "Project.GetPlcTypeString → Project.GetPOUNames → Project.CloseProject")
        if args.build or args.rebuild:
            print("  **第 6 层：会在副本上编译，会写副本**")
            print("    只写 %TEMP% 下的副本，原件不打开；跑完打印原件 SHA-256 前后对比")
            if args.build:
                print("    BuildProject（读 error/warning/checkWarning 三个计数）")
            else:
                print(f"    RebuildProject(labelType={args.rebuild}, check=1)")
            print("    IsProjectCompiled 编译前后各问一次，0→1 才算编译真的生效")
            if args.save_copy:
                print(f"    SaveProject 后另存副本到 {args.save_copy}")
            else:
                print("    不给 --save-copy 就不保存，副本随临时目录一起删")
        elif args.writable:
            print("  副本以 **可写** 方式打开（pbIsReadOnly=0），但 **不编译、不保存**"
                  "——只为让第 7 层的 StartSimulator 能用")
        else:
            print("  全部为只读方法：不写工程、不改设备、不编译、不下载")
        if args.export_devices:
            print(f"  额外：导出「已用软元件与标签」CSV 到 {args.export_devices}"
                  "（只写这一个 CSV，不碰工程）")
        if args.export_xml:
            print(f"  额外：导出 PLCopen XML 到 {args.export_xml}"
                  "（只写这一个 XML，不碰工程）")
        if not args.export_devices and not args.export_xml:
            print("  默认不导出任何文件；要导出加 --export-devices / --export-xml <目录>")
        if args.sim:
            print("  **第 7 层：会启动 GX Simulator3（拉起 Sim3Dlg.exe 新进程）**")
            print(f"    StartSimulator(mode={args.sim_mode}) → 读值 → StopSimulator")
            print(f"    读值通道 {args.sim_method}："
                  "ReadDeviceRandom(23) 只喂字设备（位设备会被 0x10000032 拒）；"
                  "DeviceReadOpen/Run/Close(85/86/87) 位字都喂，"
                  "两种编组（wchar/bstr）依次试")
            print(f"    软元件（{args.sim_devices}）按前缀分组，"
                  "认不出的前缀跳过、不猜")
            print("    只读软元件，不写值、不下载；停仿真在 finally 里，"
                  "无论成败都会执行")
        print("  原件不会被写入。确认执行请加 --yes")
        return 0

    work = Path(tempfile.mkdtemp(prefix="gxw3probe_"))
    copy = work / source.name
    source_sha_before = sha256_of(source)
    shutil.copy2(source, copy)
    print(f"原件 SHA-256(前) {source_sha_before[:16]}…")

    oleaut32 = ctypes.WinDLL("oleaut32")
    oleaut32.SysAllocString.restype = c_void_p
    oleaut32.SysAllocString.argtypes = [ctypes.c_wchar_p]
    oleaut32.SysFreeString.argtypes = [c_void_p]

    dll = ctypes.WinDLL(str(DLL))
    dll.DllGetClassObject.restype = c_long
    dll.DllGetClassObject.argtypes = [POINTER(GUID), POINTER(GUID), POINTER(c_void_p)]

    callid = (c_ubyte * 32)(*([0] * 32))
    project = None
    rc = c_long(-1)
    try:
        project = create(dll, CLSID_PROJECT, IID_PROJECT)
        # 每个 coclass 都必须先 Initialize，漏了会在业务方法里空指针崩
        ctypes.WINFUNCTYPE(c_long, c_void_p, c_void_p)(slot(project, VTBL_INITIALIZE))(
            project, None
        )

        open_project = ctypes.WINFUNCTYPE(
            c_long, c_void_p, c_void_p, c_ushort, c_long,
            POINTER(c_ubyte), POINTER(c_long), POINTER(c_long),
        )(slot(project, VTBL_OPEN_PROJECT))
        read_only = c_long(0 if want_write else 1)
        bstr = oleaut32.SysAllocString(str(copy))
        started = time.monotonic()
        hr = open_project(project, bstr, args.timeout, UI_MODE_HIDDEN,
                          callid, byref(read_only), byref(rc))
        elapsed = time.monotonic() - started
        oleaut32.SysFreeString(bstr)

        print(f"OpenProject hr=0x{hr & 0xFFFFFFFF:08X} rc={rc.value} "
              f"只读={read_only.value} 耗时 {elapsed:.1f}s")
        if hr != 0 or rc.value != 0 or not any(bytes(callid)):
            print("FAIL：没拿到有效 callid")
            return 3
        print(f"callid = {bytes(callid).hex()}")

        product = create(dll, CLSID_PRODUCT, IID_PRODUCT)
        ctypes.WINFUNCTYPE(c_long, c_void_p, c_void_p)(slot(product, VTBL_INITIALIZE))(
            product, None
        )
        get_culture = ctypes.WINFUNCTYPE(
            c_long, c_void_p, POINTER(c_ubyte), c_ushort,
            POINTER(c_void_p), POINTER(c_long),
        )(slot(product, VTBL_GET_CULTURE))
        name = c_void_p()
        rc2 = c_long(-1)
        hr2 = get_culture(product, callid, args.timeout, byref(name), byref(rc2))
        culture = ctypes.wstring_at(name.value) if name.value else ""
        if name.value:
            oleaut32.SysFreeString(name)
        print(f"GetCulture hr=0x{hr2 & 0xFFFFFFFF:08X} rc={rc2.value} 区域={culture!r}")

        ok = hr2 == 0 and rc2.value == 0

        # ---- 以下全部是只读方法，不写工程、不改设备、不编译 ----
        try:
            get_plc_type = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte),
                POINTER(c_void_p), POINTER(c_long),
            )(slot(project, VTBL_GET_PLC_TYPE_STRING))
            plc = c_void_p()
            rc4 = c_long(-1)
            hr4 = get_plc_type(project, callid, byref(plc), byref(rc4))
            model = ctypes.wstring_at(plc.value) if plc.value else ""
            if plc.value:
                oleaut32.SysFreeString(plc)
            print(f"GetPlcTypeString hr=0x{hr4 & 0xFFFFFFFF:08X} rc={rc4.value} "
                  f"CPU={model!r}")
        except OSError as error:
            print(f"GetPlcTypeString 崩溃 -> {error}")
            model = ""

        try:
            get_pou_names = ctypes.WINFUNCTYPE(
                c_long, c_void_p, POINTER(c_ubyte), c_long,
                POINTER(c_ulong), POINTER(c_void_p), POINTER(c_long),
            )(slot(project, VTBL_GET_POU_NAMES))
            count = c_ulong(0)
            names = c_void_p()
            rc5 = c_long(-1)
            hr5 = get_pou_names(project, callid, args.pou_type,
                                byref(count), byref(names), byref(rc5))
            print(f"GetPOUNames(type={args.pou_type}) "
                  f"hr=0x{hr5 & 0xFFFFFFFF:08X} rc={rc5.value} 个数={count.value}")
            if hr5 == 0 and rc5.value == 0 and names.value and count.value:
                found = read_objnames(names.value, count.value)
                for index, item in enumerate(found, 1):
                    print(f"  {index:>2}. {item}")
                print(f"  合计 {len(found)} 个 POU")
            # 数组由服务端分配，归属未在文档中说明；GX 进程随 CloseProject 退出，
            # 此处不主动释放，避免释放方式猜错反而崩宿主。
        except (OSError, ValueError) as error:
            print(f"GetPOUNames 失败 -> {error}")

        # 可选：导出已用软元件与标签。**只有显式给了 --export-devices 才执行**，
        # 默认路径严格只读。导出目标是调用方指定目录下的一个 CSV，不碰工程本身。
        if args.export_devices:
            try:
                target_dir = dll_path(args.export_devices)
                target_dir.mkdir(parents=True, exist_ok=True)
                _note_relative(args.export_devices, target_dir)
                target = target_dir / f"{source.stem}_used_devices.csv"
                export_used = ctypes.WINFUNCTYPE(
                    c_long, c_void_p, POINTER(c_ubyte), c_void_p, POINTER(c_long),
                )(slot(project, VTBL_EXPORT_USED_DEVICE_AND_LABEL))
                # 上游提示路径必须用反斜杠
                path_bstr = oleaut32.SysAllocString(str(target).replace("/", "\\"))
                rc6 = c_long(-1)
                hr6 = export_used(project, callid, path_bstr, byref(rc6))
                oleaut32.SysFreeString(path_bstr)
                print(f"ExportUsedDeviceAndLabel hr=0x{hr6 & 0xFFFFFFFF:08X} "
                      f"rc={rc6.value}")
                # 返回码 0 不证明成功：必须读回文件核对内容
                if target.is_file() and target.stat().st_size > 0:
                    for line in summarize_export(target, head_lines=0):
                        print(line)
                    _, text = read_text_guess(target)
                    for line in summarize_used_devices(parse_used_devices(text)):
                        print(line)
                else:
                    print(f"  FAIL：rc={rc6.value} 但文件未生成或为空 -> {target}")
            except (OSError, ValueError) as error:
                print(f"ExportUsedDeviceAndLabel 失败 -> {error}")

        # 可选：导出 PLCopen XML。同样只在显式给参数时执行。
        # 注意上游警告：未转换的工程**返回 0 但每个 POU 都是空 bodyMLD**，
        # 所以成败一律以文件内容判定，不看返回码。
        if args.export_xml:
            try:
                xml_dir = dll_path(args.export_xml)
                xml_dir.mkdir(parents=True, exist_ok=True)
                _note_relative(args.export_xml, xml_dir)
                xml_target = xml_dir / f"{source.stem}.xml"
                export_xml = ctypes.WINFUNCTYPE(
                    c_long, c_void_p, POINTER(c_ubyte), c_void_p,
                    c_long, POINTER(c_long), POINTER(c_long),
                )(slot(project, VTBL_EXPORT_PROJECT_XML))
                xml_bstr = oleaut32.SysAllocString(
                    str(xml_target).replace("/", "\\")
                )
                errors = c_long(-1)
                rc7 = c_long(-1)
                hr7 = export_xml(project, callid, xml_bstr,
                                 EXPORT_FORMAT_PLCopen, byref(errors), byref(rc7))
                oleaut32.SysFreeString(xml_bstr)
                print(f"ExportProjectXml hr=0x{hr7 & 0xFFFFFFFF:08X} "
                      f"rc={rc7.value} 导出错误={errors.value}")
                if rc7.value != 0:
                    # **只对真正记录过的那个码说「上游见过」**。1.152.37 之前
                    # 一律写「上游记录过 0x1901 伴随有效文件」，于是 rc=6400
                    # 也被这句话安抚成「继续判定就行」——而 6400 是本机实测
                    # 文件根本不会生成的那种。
                    hint = ("（= 0x1901，上游记录过「返回码非 0 但文件有效」）"
                            if rc7.value == 6401 else "")
                    print(f"  注意：返回码 {rc7.value} 非 0{hint}，继续按文件内容判定")
                if xml_target.is_file() and xml_target.stat().st_size > 0:
                    _, xml_text = read_text_guess(xml_target)
                    stats = summarize_plcopen_xml(xml_text)
                    print(f"  文件     {xml_target.name}"
                          f"（{xml_target.stat().st_size} 字节）")
                    print(f"  POU 数   {stats['pou_count']}："
                          f"{', '.join(stats['pou_names'][:8]) or '（未解析到名字）'}")
                    print(f"  bodyMLD  {stats['body_filled']}/{stats['body_total']} 有内容")
                    print(f"  判定     {judge_plcopen_export(stats)}")
                    info = summarize_instructions(
                        parse_plcopen_instructions(xml_text)
                    )
                    if info["count"]:
                        print(f"  指令     {info['count']} 条；功能指令 "
                              f"{', '.join(info['functional']) or '无'}")
                        print("  软元件   " + (", ".join(
                            f"{k}×{v}" for k, v in info["devices"].items()
                        ) or "无"))
                else:
                    print(f"  FAIL：rc={rc7.value} 但文件未生成或为空 -> {xml_target}")
            except (OSError, ValueError) as error:
                print(f"ExportProjectXml 失败 -> {error}")

        # ---- 第 6 层：编译 / 重建 / 另存。只有显式给了 --build 或 --rebuild 才进来 ----
        if args.build or args.rebuild:
            print("--- 第 6 层：编译（只写 %TEMP% 副本）---")
            run_build(project, callid, oleaut32, args, copy)

        # ---- 第 7 层：仿真回读。只有显式给了 --sim 才进来 ----
        if args.sim:
            print("--- 第 7 层：仿真回读（会启动 GX Simulator3）---")
            run_sim(project, callid, oleaut32, args, dll)

        return 0 if ok else 3
    except OSError as error:
        print(f"FAIL：COM 调用崩溃 -> {error}")
        return 3
    except RuntimeError as error:
        print(f"FAIL：{error}")
        return 3
    finally:
        if project is not None and any(bytes(callid)):
            try:
                close_project = ctypes.WINFUNCTYPE(
                    c_long, c_void_p, POINTER(c_ubyte), c_long, POINTER(c_long)
                )(slot(project, VTBL_CLOSE_PROJECT))
                rc3 = c_long(-1)
                hr3 = close_project(project, callid, 0, byref(rc3))
                print(f"CloseProject hr=0x{hr3 & 0xFFFFFFFF:08X} rc={rc3.value}")
            except OSError as error:
                print(f"CloseProject 崩溃 -> {error}")
        # 只读承诺的证据：原件指纹必须一字不差。变了就是出了大问题，要显式喊出来。
        try:
            source_sha_after = sha256_of(source)
            if source_sha_after == source_sha_before:
                print(f"原件 SHA-256(后) {source_sha_after[:16]}… 一致，原件未被写入")
            else:
                print(f"FAIL：原件 SHA-256 变了！前 {source_sha_before[:16]}… "
                      f"后 {source_sha_after[:16]}…")
        except OSError as error:
            print(f"原件复核失败 -> {error}")
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
