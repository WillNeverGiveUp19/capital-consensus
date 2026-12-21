# -*- coding: utf-8 -*-
"""腾讯行情数据源。

已验证：
    K 线  web.ifzq.gtimg.cn/appstock/app/fqkline/get
    每根   [日期, 开, 收, 高, 低, 成交量]（无成交额），响应里的 qt 字段
    含 88 元素行情快照，索引 3=现价 39=PE-TTM 46=PB 45=总市值(亿)

已验证：
    成交额榜 getBoardRankList（2026-11-17 实测通过）。
"""

from __future__ import annotations

import asyncio
import json

import httpx

from .. import config

_HEADERS = {"User-Agent": config.UA, "Referer": "https://stockapp.finance.qq.com/"}


async def _get(url: str, params: dict) -> dict:
    """GET + 重试，返回解析后的 JSON。"""
    last_exc: Exception | None = None
    for _ in range(config.HTTP_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
                r = await client.get(url, params=params, headers=_HEADERS)
                r.raise_for_status()
                return r.json()
        except (httpx.HTTPError, json.JSONDecodeError) as e:
            last_exc = e
            await asyncio.sleep(0.6)
    raise RuntimeError(f"请求失败 {url}: {last_exc}") from last_exc


def _to_secid(code: str, market: str | None) -> str:
    """(000858, sz) -> sz000858；market 缺失时按代码规则猜。"""
    code = code.strip()
    if market in ("sz", "sh", "bj"):
        return market + code
    if code and code[0] in "03":
        return "sz" + code
    if code and (code[0] in "69" or code.startswith("9")):
        return "sh" + code
    return "sz" + code


async def fetch_kline(secid: str, bars: int = 60, fq: str = "qfq") -> dict:
    """取单只票日 K。返回原始响应 dict（含 data.<secid>.qfqday 和 qt）。"""
    return await _get(config.TENCENT_KLINE_URL,
                      {"param": f"{secid},day,,,{bars},{fq}"})


async def fetch_klines(secids: list[str], bars: int = 60) -> list[dict]:
    """并发取多只票，并发数用于防限流。"""
    sem = asyncio.Semaphore(config.KLINE_CONCURRENCY)

    async def one(secid: str) -> dict:
        async with sem:
            return await fetch_kline(secid, bars)

    return await asyncio.gather(*[one(s) for s in secids])


def parse_kline(resp: dict) -> dict[str, dict]:
    """响应 -> {secid: {"bars": [...], "qt": [...]}}。

    K 线可能带第 7 个元素（分红信息 dict），调用方只取前 6 个。
    """
    out: dict[str, dict] = {}
    data = (resp or {}).get("data")
    if not isinstance(data, dict):
        return out
    for secid, node in data.items():
        if not isinstance(node, dict):
            continue
        bars = node.get("qfqday") or node.get("day") or []
        qt = None
        q = node.get("qt")
        if isinstance(q, dict):
            for v in q.values():
                if isinstance(v, list) and len(v) > 46:
                    qt = v
                    break
        out[secid] = {"bars": bars, "qt": qt}
    return out


async def fetch_rank_list(count: int = 50) -> list[dict]:
    """成交额榜（S1-A，2026-11-17 实测验证）。

    返回 data.rank_list，行字段（与 S1-B 节点消费的一致）：
        code="sz300308"  zxj 现价  zdf 涨跌幅
        turnover 成交额（万元，S1-B 里 /1e4 转亿元）
        hsl 换手  pe_ttm  pn=PB  zsz 总市值  zdf_d5/d20 阶段涨幅
    """
    _RANK_PARAMS = {
        "board_code": "aStock",
        "sort_type": "turnover",
        "direct": "down",
        "offset": 0,
        "count": count,
    }
    resp = await _get(config.TENCENT_RANK_URL, _RANK_PARAMS)
    if resp.get("code") not in (0, "0"):
        raise RuntimeError(f"榜单接口返回异常：{resp.get('msg')}")
    data = resp.get("data") or {}
    return data.get("rank_list") or []
