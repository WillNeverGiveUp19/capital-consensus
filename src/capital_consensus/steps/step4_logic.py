# -*- coding: utf-8 -*-
"""步骤 4：产业逻辑（S4-G0/G/G2/H + S4-I）。

逐板块走「拆字段 → 搜索 → 整理 → 大模型」，用 asyncio.gather 并发，
大模型走 LangChain（llm.judge_sector）。
"""

from __future__ import annotations

import asyncio
import logging

from .. import llm
from ..compat import run_node
from ..datasources import search as search_ds

log = logging.getLogger(__name__)


async def _judge_one(pick: dict, search_fn=None) -> dict:
    """单个板块：S4-G0 拆字段 → 搜索 → S4-G2 整理 → 大模型判定。"""
    flat = await run_node("s4g0_flatten", item=pick)
    sector = flat.get("sector") or ""

    fn = search_fn or search_ds.search_news
    try:
        items = await fn(flat.get("query") or sector)
    except Exception as e:                      # 搜索失败不阻断，按无信息处理
        log.warning("板块 %s 搜索失败: %s", sector, e)
        items = []
    fmt = await run_node("s4g2_format", results=items)

    data = await llm.judge_sector(
        sector=sector, stocks=flat.get("stocks") or "",
        pct_avg=flat.get("pct_avg") or 0.0,
        excess=flat.get("excess") or 0.0,
        streak=flat.get("streak") or 1,
        news=fmt.get("news") or "",
    )
    data.setdefault("sector", sector)
    return data


async def run(scored: dict, search_fn=None, concurrency: int = 3) -> dict:
    """并发判定 picks 里每个板块，再经 S4-I 分级。

    Returns
    -------
    S4-I 输出：logic / count_a / count_b / count_c / summary / dropped。
    """
    picks = scored.get("picks") or []
    if not picks:
        log.info("Step4 无候选板块，跳过产业逻辑判定")
        return {"logic": [], "count_a": 0, "count_b": 0, "count_c": 0,
                "dropped": 0, "filled": 0, "reason": "no_candidates",
                "summary": "无候选板块，未进行产业逻辑判定"}

    sem = asyncio.Semaphore(concurrency)

    async def guarded(p: dict) -> dict:
        async with sem:
            try:
                return await _judge_one(p, search_fn)
            except Exception as e:
                log.error("板块 %s 判定失败: %s", p.get("sector"), e)
                return {"sector": p.get("sector") or "（未标注）",
                        "driver": "纯资金", "catalyst": [],
                        "chain": {"upstream": [], "midstream": [], "downstream": []},
                        "shovel": [], "prosperity": "平稳", "duration": "弱",
                        "risk": ["判定流程异常"], "confidence": 30,
                        "one_liner": "判定流程异常", "_error": True}

    results = await asyncio.gather(*[guarded(p) for p in picks])

    # S4-I 逻辑分级
    out = await run_node("s4i_classify", results=results, picks=picks)

    # 判定失败（模型异常/输出无法解析）的板块要显式标注，不能混成业务结论
    failed = {str(x.get("sector") or "") for x in results
              if isinstance(x, dict) and x.get("_error")}
    for item in out.get("logic") or []:
        if item.get("sector") in failed:
            item["judge_error"] = True
    if failed:
        out["summary"] = (f"{out.get('summary', '')}"
                          f"（{len(failed)} 个板块判定失败，结论不可用）")

    log.info("Step4 分级: A=%s B=%s C=%s dropped=%s | %s",
             out.get("count_a"), out.get("count_b"), out.get("count_c"),
             out.get("dropped"), out.get("summary"))
    return out
