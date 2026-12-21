# -*- coding: utf-8 -*-
"""步骤 5：板块阶段判定（S5-A/B/C）。

S5-A 拆股票池（代码）→ S5-B 并发取 K 线 → S5-C 合成指数判定。
"""

from __future__ import annotations

import logging

from .. import storage
from ..compat import run_node
from ..datasources import tencent

log = logging.getLogger(__name__)


async def run(scored: dict, logic: dict,
              records: list[dict] | None = None) -> dict:
    """输入 Step3 打分结果 + Step4 逻辑分级，输出 stages / n / summary。

    records 用于把板块里的股票名称映射成代码；缺省读数据库。
    """
    picks = scored.get("picks") or []
    if records is None:
        records = storage.read_recent()

    # S5-A 拆股票池
    pool = await run_node("s5a_pool", picks=picks, records=records)
    secids = pool.get("secids") or []
    if not secids:
        log.warning("Step5 无可取的股票池")
        return {"stages": [], "n": 0, "reason": "no_candidates",
                "summary": "无候选板块，未进行阶段判断",
                "pool": pool, "responses": []}

    # S5-B 批处理取 K 线（60 根，qfq）
    responses = await tencent.fetch_klines(secids, bars=60)

    # S5-C 合成指数 + 阶段判定
    stages = await run_node(
        "s5c_stage",
        results=responses,
        tasks=pool.get("tasks") or [],
        sector_map=pool.get("sector_map") or [],
        logic=logic.get("logic") or [],
        picks=picks,
    )
    log.info("Step5 阶段: %s", stages.get("summary"))
    stages["pool"] = pool
    stages["responses"] = responses
    return stages
