# -*- coding: utf-8 -*-
"""步骤 2：板块聚合与连击（S2-E1/E2/E3）。

只存原始数据，指标在读取时计算，阈值可调且历史可重算。
"""

from __future__ import annotations

import logging

from .. import storage
from ..compat import run_node

log = logging.getLogger(__name__)


async def run(trade_date: str, records: list[dict] | None = None,
              history: list[dict] | None = None) -> dict:
    """写入当日快照 → 读近 N 天 → 聚合连击。

    Parameters
    ----------
    trade_date: 交易日。
    records: 当日记录；为 None 时不写库（用于只跑聚合、不重新采集）。
    history: 直接指定参与聚合的历史行（离线样例用），缺省读数据库。

    Returns
    -------
    S2-E3 的输出：hits / watchlist / days_total 等。
    """
    if records:
        storage.write_day(trade_date, records)

    recent = history if history is not None else storage.read_recent()
    if not recent:
        log.warning("Step2 无历史数据，跳过聚合")

    # S2-E3 聚合连击
    agg = await run_node("s2e3_aggregate", records=recent,
                         trade_date=trade_date)
    log.info("Step2 连击: hits=%s watchlist=%s days_total=%s",
             len(agg.get("hits") or []), len(agg.get("watchlist") or []),
             agg.get("days_total"))
    return agg
