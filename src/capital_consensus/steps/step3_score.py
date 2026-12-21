# -*- coding: utf-8 -*-
"""步骤 3：共识打分（S3-F）。

S3-F 的入参是 records（S2-E2 查出的原始库行）+ watchlist（S2-E3 输出），
注意不是 hits。
"""

from __future__ import annotations

import logging

from .. import storage
from ..compat import run_node

log = logging.getLogger(__name__)


async def run(agg: dict, records: list[dict] | None = None) -> dict:
    """输入 Step2 聚合结果 + 原始库行，输出 scored / picks / passed / strong。

    Parameters
    ----------
    agg: S2-E3 输出（要用它的 watchlist）。
    records: S2-E2 查出的原始库行（trade_date + payload）；
             缺省时自己查一遍库。
    """
    if records is None:
        records = storage.read_recent()

    scored = await run_node("s3f_score",
                            records=records,
                            watchlist=agg.get("watchlist") or [])
    log.info("Step3 打分: strong=%s passed=%s picks=%s",
             scored.get("strong"), scored.get("passed"),
             [p.get("sector") for p in scored.get("picks") or []])
    return scored
