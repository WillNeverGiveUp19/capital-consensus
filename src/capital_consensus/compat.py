# -*- coding: utf-8 -*-
"""节点本地适配层。

节点签名统一为 ``async def main(args) -> dict``：用 ``_Args`` 承载关键字参数，
返回普通 ``dict``，便于在脚本与测试中直接调用。

用法::

    from capital_consensus.compat import run_node
    out = await run_node("node_s5c_stage", results=[...], tasks=[...])
"""

from __future__ import annotations

import asyncio
import importlib
from typing import Any

_MODULE_PREFIX = "capital_consensus.nodes"


class _Args:
    """节点参数容器：args.params['xxx'] / args.params.get(...)。"""

    def __init__(self, **params):
        self.params = params


Args = _Args
Output = dict


async def run_node(name: str, **params: Any) -> dict:
    """调用一个节点。

    Parameters
    ----------
    name: 节点文件名（不含 ``node_`` 前缀与 ``.py``），例如 ``"s5c_stage"``。
    params: 节点输入参数，键名与节点参数一致。
    """
    module = importlib.import_module(f"{_MODULE_PREFIX}.node_{name}")
    return await module.main(Args(**params))


def run_node_sync(name: str, **params: Any) -> dict:
    """同步封装，方便脚本/测试里直接调用。"""
    return asyncio.run(run_node(name, **params))
