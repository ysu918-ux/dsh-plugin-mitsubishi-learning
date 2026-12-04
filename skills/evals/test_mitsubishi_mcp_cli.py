#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读 CLI 与发布自检的回归总入口；不访问真实工程或设备。

## 这个文件现在只做一件事：把七块测试装回一个入口

1.125.0 之前它自己装了全部 14,158 行、45 个类——`grep` 一个用例名要扫 727 KB，
改一处先要定位，而且任何人想读一遍都会被上下文吃掉。按主题拆成六个模块后，
**这个文件保留原名与原行为**，所以文档里的 `python evals/test_mitsubishi_mcp_cli.py`、
`python -m unittest evals.test_mitsubishi_mcp_cli` 都不用改。

| 模块 | 管什么 |
|---|---|
| `test_cli_protocol.py` | 握手、错误码、超时、JSON 契约、版本出口 |
| `test_package_check.py` | 发布自检 C1–C11 与提示级行为 |
| `test_open_interface.py` | `GXW3Call.dll` 探针与批量导出 |
| `test_parsers.py` | `.gx3` 容器、XML、指令表、POU 对齐 |
| `test_review.py` | 静态审查、信号追踪、时间线、机型矩阵 |
| `test_manual_index.py` | 官方手册库查询 |
| `test_claims.py` | 证据台账：文档数字 ↔ 手册原文逐字核 |

共享的加载器与夹具在 `_support.py`：`SCRIPT` / `cli` / `manual_index` /
`fake_server_args()` / `_build_gx3()` / `_ManualLibraryMixin`。

**拆分的硬约束是「一个用例都不许少」**，而且这件事必须能被**重新算出来**，不能靠
谁记得。所以校验不拿「拆前的 1097」当基准——那会把「拆的时候正好删掉一个坏用例」
判成对。真正的判据是两种口径互校（`test_package_check.SplitSuiteTests`）：

1. **源码口径**：`evals/test_*.py` 里 `def test_` 的个数合计；
2. **运行口径**：从本文件实际加载到的用例数。

两者必须相等，且七个分模块必须都被本文件导入。少一个就红，而 C4 的文档项数校验
用的是同一个源码口径，所以「用例丢了 + 文档数字跟着改小」这条静默路径也堵住了。

第三条判据管「可单跑单模块」这个承诺：每个模块都必须带
`if __name__ == "__main__": unittest.main()`。**少了它，`python evals/test_review.py`
会静默退 0、一个用例都不跑**——不是报错，是假绿。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _support import *  # noqa: F401,F403,E402
from test_cli_protocol import *  # noqa: F401,F403,E402
from test_package_check import *  # noqa: F401,F403,E402
from test_open_interface import *  # noqa: F401,F403,E402
from test_parsers import *  # noqa: F401,F403,E402
from test_review import *  # noqa: F401,F403,E402
from test_manual_index import *  # noqa: F401,F403,E402
from test_claims import *  # noqa: F401,F403,E402


if __name__ == "__main__":
    unittest.main(verbosity=2)
