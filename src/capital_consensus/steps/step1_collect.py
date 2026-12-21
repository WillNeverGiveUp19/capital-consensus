# -*- coding: utf-8 -*-
"""步骤 1：采集（S1-A/B/C/D）。

S1-A 榜单(HTTP) → S1-B 归一化 → S1-C F10题材 → S1-D 合并去噪。

注意：榜单接口返回的是实时快照，不支持按历史日期回补。
"""

from __future__ import annotations

import logging

from ..compat import run_node
from ..datasources import eastmoney, tencent

log = logging.getLogger(__name__)


async def run(trade_date: str, rank_rows: list[dict] | None = None) -> list[dict]:
    """执行 Step 1，返回带去噪标签的当日记录（S1-D.stock_tags）。

    Parameters
    ----------
    trade_date: 交易日 YYYY-MM-DD。
    rank_rows: 榜单原始行（data.rank_list）；None 时在线拉取。
    """
    if rank_rows is None:
        rank_rows = await tencent.fetch_rank_list()

    # S1-B 归一化（吃榜单原始响应体）
    s1b = await run_node("s1b_normalize", body={"data": {"rank_list": rank_rows}})
    top20 = s1b.get("top20") or []
    if not top20:
        log.warning("Step1 归一化后为空")
        return []
    log.info("Step1 榜单: n=%s 门槛(第20名成交额)=%.2f亿", s1b.get("n"), s1b.get("cut") or 0)

    # S1-C F10 题材（一次请求全部代码）
    codes = [c for c in (s1b.get("code_in") or "").split(",") if c]
    tag_body = await eastmoney.fetch_theme_raw(codes)

    # S1-D 合并去噪
    s1d = await run_node("s1d_merge_tags", stock_list=top20, tag_body=tag_body)
    records = s1d.get("stock_tags") or []
    log.info("Step1 标签: n_tag_total=%s", s1d.get("n_tag_total"))
    return records
