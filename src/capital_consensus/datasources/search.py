# -*- coding: utf-8 -*-
"""新闻搜索接口（S4-G）：Tavily 实现。

返回项的字段与 S4-G2 整理节点对齐：title / summary / media_name / time。

Key 放 .env（TAVILY_API_KEY）；国内直连不通时在 .env 里配
TAVILY_PROXY=http://127.0.0.1:10808。
"""

from __future__ import annotations

import logging

import httpx

from .. import config

log = logging.getLogger(__name__)


def _fmt_date(raw: str) -> str:
    """Tavily 返回 RFC 日期（Fri, 23 Oct 2026 ...），统一成 YYYY-MM-DD。"""
    if not raw:
        return ""
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(raw).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        import re
        m = re.search(r"(\d{4}-\d{2}-\d{2})", raw)
        return m.group(1) if m else raw[:10]


def _domain(url: str) -> str:
    try:
        return url.split("/")[2].replace("www.", "")
    except (IndexError, AttributeError):
        return ""


async def search_news(query: str, limit: int = 5) -> list[dict]:
    """Tavily 新闻搜索。

    失败时返回空列表（Step 4 会按「无信息」处理并如实判纯资金，
    不会阻断整条链）。
    """
    if not config.TAVILY_API_KEY:
        log.warning("未配置 TAVILY_API_KEY（.env），按无搜索结果处理")
        return []

    try:
        async with httpx.AsyncClient(timeout=30, proxy=config.TAVILY_PROXY) as client:
            r = await client.post(config.TAVILY_URL, json={
                "api_key": config.TAVILY_API_KEY,
                "query": query,
                "topic": "news",
                "days": config.TAVILY_DAYS,
                "max_results": limit,
                "search_depth": "basic",
            })
            r.raise_for_status()
            data = r.json()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("Tavily 搜索失败（query=%r）: %s", query, e)
        return []

    items = []
    for it in data.get("results", [])[:limit]:
        items.append({
            "title": it.get("title") or "",
            "summary": (it.get("content") or "")[:200],
            "media_name": it.get("source") or _domain(it.get("url") or ""),
            "time": _fmt_date(it.get("published_date") or ""),
        })
    log.info("Tavily 搜索 %r → %d 条", query, len(items))
    return items
