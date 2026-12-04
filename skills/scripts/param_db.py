"""参数项名的来源：GX Works3 自带的 `ParameterDB.db`。

`.w3pa` 每条记录的头是**节点 ID**（`0x1bbd` 这种数字），节点名（`NID_ADChange_01`
这类）在 GX Works3 安装目录里的一个 SQLite 库里：

```
<GX Works3 安装目录>\\GPPW3\\Service\\Native\\ParameterDB.db
```

表 `NodeIDTbl` 是 `dwNodeID:INTEGER → szNodeName:TEXT`，226 张表里还有
`ParamItemConvInfoTbl`（每项的变量类型/宽度/换算系数）、`ParamDefaultDataTbl`
（默认值）等，都能按需再挖。

**只读打开，不复制、不修改。** 用 `mode=ro` 的 URI 打开，GX Works3 正在跑也
不会互相影响；库不存在时返回空字典，调用方退化成显示节点 ID——不能因为没装
GX Works3 就让整个功能不可用。
"""

import functools
import os
import sqlite3

#: 环境变量可以覆盖库的位置（装在非默认盘符、或者从别的机器拷了一份）。
ENV_VAR = "MITSUBISHI_PARAM_DB"

#: 候选路径从环境变量拼，不写死盘符——换机器、改安装位置都不用手改代码。
CANDIDATES = tuple(
    os.path.join(os.environ[var], "MELSOFT", "GPPW3", "Service", "Native",
                 "ParameterDB.db")
    for var in ("ProgramFiles(x86)", "ProgramFiles")
    if os.environ.get(var)
)


def _stamp(db):
    """参数库的指纹 `(mtime_ns, size)`；拿不到返回 `None`（那时不缓存）。

    **缓存必须带指纹**：GX Works3 升级或改参数时会重写这个库，只按路径缓存会
    让同一进程里的后续查询一直用旧表。`maxsize=8` 顺带把历史指纹挤出去，
    长期运行的宿主进程也不会越攒越多。
    """
    try:
        info = os.stat(db)
    except OSError:
        return None
    return (info.st_mtime_ns, info.st_size)


def find(path=None):
    """找到可用的 `ParameterDB.db`，找不到返回 `None`。

    显式给了 `path` 就**只认它**——给错了直接返回 `None`，不悄悄回落到默认位置。
    静默回落会让人以为「我指的那个库能用」，其实用的是另一个。
    """
    if path:
        return path if os.path.isfile(path) else None
    for candidate in (os.environ.get(ENV_VAR),) + CANDIDATES:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _read_node_names(db):
    """真正去读 `NodeIDTbl` 的那一层，供缓存包装调用。"""
    try:
        uri = "file:%s?mode=ro" % db.replace("\\", "/")
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            out = {}
            for node, name in con.execute(
                    "SELECT dwNodeID, szNodeName FROM NodeIDTbl"):
                # 表里有 NULL 行（实测存在），跳过而不是让整个功能挂掉。
                if node is None or not name:
                    continue
                out[int(node)] = name
            return out
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return {}


@functools.lru_cache(maxsize=8)
def _node_names_cached(db, stamp):
    """按（库路径, 指纹）缓存的节点名表。`stamp` 只参与键，函数体不用它。"""
    return _read_node_names(db)


def node_names(path=None):
    """`{节点ID: 节点名}`。库不在或读不了时返回 `{}`（调用方退化成显示 ID）。

    只读打开：`file:...?mode=ro`。不加 `immutable=1`——GX Works3 开着的时候
    库可能正在写，`immutable` 会让读到的事务视图错乱。

    **结果按「库路径 + 指纹」缓存**：一张 2000 多行的表，一次审查要问三遍
    （模拟量、定位轴、中断输入），23 个工程就是 69 遍全表扫描。缓存后每个库
    只读一次；库被重写时指纹变、自动重读。返回值每次是新的顶层字典，
    调用方可以随意增删自己的键，但**不要修改里面的值**（值是共享的字符串）。
    """
    db = find(path)
    if not db:
        return {}
    stamp = _stamp(db)
    if stamp is None:
        return _read_node_names(db)
    return dict(_node_names_cached(db, stamp))


#: CPUID → 产品系列。**不是猜的映射表，是库里命名规则**：`FX5Group`/`FX5UCPU`/
#: `FX5UJCPU`/`FX5SCPU`/`FX5OverMidGroup` 属 FX 系列，`FSeriesGroup` 是 FX 系列的
#: 通用组；`R04CPU`/`RSeriesGroup`/`RnPGroup` 属 R 系列；`L04HCPU`/`LHSeriesGroup`
#: 属 L 系列。`FM2*` 虽然也以 F 开头，但那是另一条产品线，**不能并进 FX**。
#:
#: 为什么要分系列：同一个节点在不同 CPUID 下默认值可能不同，而**有些节点根本没有
#: 某个系列的行**。拿 R 系列的默认值去比 FX5 工程，结论没有意义。
_SERIES_PREFIX = {"FX": ("FX",), "R": ("R",), "L": ("L",), "Q": ("Q",)}

#: 系列 → 该系列的「通用组」CPUID（不以系列字母开头的那些）。
_SERIES_GROUP = {"FX": ("FSeriesGroup",)}


@functools.lru_cache(maxsize=None)
def series_of_cpuid(cpuid):
    """`FX5UCPU` → `FX`、`R04CPU` → `R`、`L04HCPU` → `L`；认不出返回 `None`。

    纯函数，且**每次扫参数库要问十万次以上**（实测 23 个工程 25 万次），
    所以按参数值缓存。`cpuid` 只有几十个取值，缓存不会涨。
    """
    if not cpuid:
        return None
    for series, groups in _SERIES_GROUP.items():
        if cpuid in groups:
            return series
    for series, prefixes in _SERIES_PREFIX.items():
        if cpuid.startswith(prefixes):
            return series
    return None


def item_kinds(path=None, series=None):
    """`{节点名: {"kind", "default", "variants", "series_rows"}}`，来自两张参数界面表。

    **这一层才决定「值该怎么念」**，比 `item_types()` 的变量类型（UShort/UChar）
    关键得多：`.w3pa` 里存的是原始字节，同一个 32 位整数在不同界面类型下完全
    不是一回事——

    - `TypeItem_TimeSpan`：8 字节 **IEEE-754 双精度**。`NID_ObserveTime` 的 8 字节
      是 `40 49 00 00 00 00 00 00`，按整数读是 4632233691727265792，按 double 读
      正好 `50.0`，和参数界面显示的默认值 `50` 一致。
    - `TypeItem_String`：一个 **UTF-16 码元**。高速 IO 的勾选表就是字符表，
      `0x25cb` = `○`（勾上）、`0x20` = 空格（未勾）。
    - `TypeItem_ComboBool`：`0/1`，是/否。

    **`default` 有两条前置条件，缺一不可**，这是踩了两轮才定下来的：

    1. **该节点在本系列下有定义**（`series_rows > 0`）。`NID_PCSys_Service` 只有
       R/LH/FM2 三个组的行、`NID_PCDev_MemSize_RealTimeMonitor` 只有 RM2/FM2FL
       的行——它们**根本不是 FX5 的参数**，拿 R 系列的默认值去比 FX5 工程是错的。
    2. **所有 CPUID 的默认值只有一个取值**。`NID_PCDev_MemSize_Log1` 在 R 系列是
       `128`、在 FX5 是 `80`；早期按「先到先得」随便取一行，取到了 `128`，于是
       **全库 23 个工程每一个都报这条「改过」**。

    两条都满足才给 `default`，否则置 `None`（`variants` 记有几个取值、`series_rows`
    记本系列有几行，都只供诊断）。

    效果（本机 23 工程）：不加系列过滤会报 187 条、其中 5 条在**每一个**工程里都
    出现（明显是 CPU 相关的固有差异）；加过滤后降到 **72 条**（1.73.0 补回变长数组后
    82 条，多出的 10 条都是真改过的高速 IO 参数），而且 16 个只写梯形图、
    没动过参数的工程**全部归零**，改动全部落在 `HighSpeedIO`/`InputAnswerTime`/
    `AnalogInput`/`AnalogOutput`/`SerialCommModbus_RTU` 这些它们真用到的组上。

    `series` 传 `None`（型号认不出系列）时退化成「只看默认值唯一」的老口径——
    会比加过滤多报，但不会少报，也不至于整个功能消失。

    数组项的边界：逐元素默认值（每个元素默认不同，如 `NID_HSIO_Pos_OutputDevice*`
    的 `0/1/2/3`、`LCounter_CountDevice` 的 `235/236/…`）**不解**，只有「所有元素
    共用一个默认值」时才逐元素比（高速 IO 的勾选表就是这种，16 行默认全是空格）。
    逐元素的映射要理清 `wParallelIndex` 与 `CPUID` 的组合关系，本机样本里同一
    CPUID 下还有重复行，没证据，不猜。

    返回的类型名去掉了 `TypeItem_` 前缀，方便占一列窄的输出。
    """
    db = find(path)
    if not db:
        return {}
    stamp = _stamp(db)
    if stamp is None:
        return _read_item_kinds(db, series)
    # 顶层给副本，调用方可以自己加键；值对象（每个节点的四项小字典）是共享的，
    # 只读——审查代码只取 `kind`/`default`，不写回。
    return dict(_item_kinds_cached(db, stamp, series))


@functools.lru_cache(maxsize=8)
def _item_kinds_cached(db, stamp, series):
    """按（库路径, 指纹, 系列）缓存。`stamp` 只参与键，函数体不用它。"""
    return _read_item_kinds(db, series)


def _read_item_kinds(db, series):
    """真正去扫两张参数界面表的那一层，供缓存包装调用。"""
    kinds, defaults = {}, {}
    series_rows = {}
    try:
        uri = "file:%s?mode=ro" % db.replace("\\", "/")
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            for table in ("ParamWndinfoChannelTbl",
                          "ParamWndinfoSimpleItemTbl"):
                query = ("SELECT dwNodeID, wItemType, szDefaultValue, CPUID "
                         "FROM %s" % table)
                for node, kind, default, cpuid in con.execute(query):
                    if not node or not kind:
                        continue
                    # 类型先到先得（同一节点在两表里类型一致，实测无冲突）；
                    # 默认值要把**所有**行收齐才敢用，见上面的说明。
                    if node not in kinds:
                        kinds[node] = kind.replace("TypeItem_", "", 1)
                    defaults.setdefault(node, set()).add(default)
                    if series and series_of_cpuid(cpuid) == series:
                        series_rows[node] = series_rows.get(node, 0) + 1
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return {}
    out = {}
    for node, kind in kinds.items():
        values = defaults.get(node) or set()
        rows = series_rows.get(node, 0)
        # `None` 也算一个「取值」——有些行本来就没写默认值，那也不能比。
        usable = len(values) == 1 and (not series or rows)
        out[node] = {"kind": kind,
                     "default": next(iter(values)) if usable else None,
                     "variants": len(values),
                     "series_rows": rows}
    return out


def item_types(path=None):
    """`{节点名: (变量类型, 字节宽度)}`，来自 `ParamItemConvInfoTbl`。

    同一节点在不同 CPU 系列下可能重复出现，**先到先得**——这里只用来给输出加一
    列「这是位还是字」，不参与任何判断，所以不纠结用哪一行。
    """
    db = find(path)
    if not db:
        return {}
    out = {}
    try:
        uri = "file:%s?mode=ro" % db.replace("\\", "/")
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            query = ("SELECT dwNodeID, wVariableType, wVariableSize "
                     "FROM ParamItemConvInfoTbl")
            for node, vtype, size in con.execute(query):
                if not node or node in out:
                    continue
                short = (vtype or "").replace("Def_ParamConvVariableType", "")
                out[node] = (short, size)
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return {}
    return out
