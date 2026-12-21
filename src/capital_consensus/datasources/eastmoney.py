# -*- coding: utf-8 -*-
"""东财数据中心数据源（已验证）。

filter 语法坑：
    " 在 URL 直传时会被二次编码，导致 9501 参数预处理错误。
    解法：用 SECURITY_CODE + in + 裸数字（数字字段不需要引号），
    整串没有 " 也没有空格：  (SECURITY_CODE in (601138,603986))

分页坑：
    接口按 pageSize 硬截断且不报错（题材全量约 690 行、财务多只票可达数百行），
    只取第一页会静默丢数据，因此统一走 _get_paged 逐页取完。
"""

from __future__ import annotations

import asyncio

import httpx

from .. import config

_HEADERS = {
    "User-Agent": config.UA,
    "Referer": "https://emweb.securities.eastmoney.com/",
}

_BASE = {
    "pageNumber": 1,
    "source": "HSF10",
    "client": "PC",
}

MAX_PAGES = 20      # 防御性上限，避免接口返回异常 pages 时无限翻页


async def _get(params: dict) -> dict:
    last_exc: Exception | None = None
    for _ in range(config.HTTP_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
                r = await client.get(config.EM_F10_FINANCE_URL,
                                     params=params, headers=_HEADERS)
                r.raise_for_status()
                return r.json()
        except (httpx.HTTPError, ValueError) as e:
            last_exc = e
            await asyncio.sleep(0.6)
    raise RuntimeError(f"东财请求失败: {last_exc}") from last_exc


def _codes_filter(codes: list[str]) -> str:
    """(SECURITY_CODE in (601138,002384)) —— 无引号无空格。"""
    nums = [c.lstrip("shzbj").split(".")[0] for c in codes]
    return "(SECURITY_CODE in (" + ",".join(nums) + "))"


async def _get_paged(params: dict, page_size: int) -> list[dict]:
    """逐页取完全部数据行。

    接口返回的 count/pages 是分页依据；某页不足 page_size 或已到最后一页即停。
    """
    rows: list[dict] = []
    page = 1
    while page <= MAX_PAGES:
        resp = await _get({**params, "pageNumber": page, "pageSize": page_size})
        result = resp.get("result") or {}
        batch = result.get("data") or []
        if not batch:
            break
        rows.extend(batch)
        pages = result.get("pages") or 0
        if len(batch) < page_size or (pages and page >= pages):
            break
        page += 1
    return rows


def _finance_params(codes: list[str]) -> dict:
    return {
        **_BASE,
        "reportName": config.EM_REPORT_FINANCE,
        "columns": ("SECUCODE,SECURITY_CODE,REPORT_DATE,REPORT_TYPE,ZCFZL,ROEJQ,"
                    "NETCASH_OPERATE_PK,PARENTNETPROFIT,PARENTNETPROFITTZ,"
                    "TOTALOPERATEREVETZ,EPSJB,BPS"),
        "filter": _codes_filter(codes),
        "sortColumns": "REPORT_DATE",
        "sortTypes": -1,
    }


async def fetch_finance_raw(codes: list[str], page_size: int = 200) -> dict:
    """批量取主要财务指标，返回与接口同形的响应（result.data 为全部行）。

    下游 S7-C 节点直接消费原始响应；需要按代码分组时用 fetch_finance。
    """
    if not codes:
        return {"result": {"data": []}}
    rows = await _get_paged(_finance_params(codes), page_size)
    return {"result": {"data": rows}}


async def fetch_finance(codes: list[str], page_size: int = 200) -> dict:
    """批量取主要财务指标，按代码分组。

    Parameters
    ----------
    codes: 6 位股票代码列表（如 ["601138", "002384"]，带不带前缀都行）。
    page_size: 单页行数，内部会翻页取全。

    Returns
    -------
    {code: [按报告期倒序的财务记录]}，字段含
    ZCFZL 资产负债率 / ROEJQ / NETCASH_OPERATE_PK 经营现金流 /
    PARENTNETPROFIT 归母净利 / TOTALOPERATEREVETZ 营收同比
    """
    if not codes:
        return {}
    resp = await fetch_finance_raw(codes, page_size=page_size)
    out: dict[str, list] = {}
    for row in (resp.get("result") or {}).get("data") or []:
        code = str(row.get("SECURITY_CODE") or "")
        if code:
            out.setdefault(code, []).append(row)
    for rows in out.values():
        rows.sort(key=lambda x: x.get("REPORT_DATE") or "", reverse=True)
    return out


async def fetch_theme_raw(codes: list[str]) -> dict:
    """批量取 F10 核心题材（S1-C），返回原始响应（含 result.data 行）。

    行字段：SECUCODE / SECURITY_CODE / BOARD_NAME。内部翻页取全。
    """
    if not codes:
        return {"result": {"data": []}}
    rows = await _get_paged({
        **_BASE,
        "reportName": config.EM_REPORT_THEME,
        # 注意：该报表没有 FIRST_BOARD_TYPE 字段，加了会报 9501
        "columns": "SECUCODE,SECURITY_CODE,BOARD_NAME",
        "filter": _codes_filter(codes),
        "sortColumns": "SECURITY_CODE",
        "sortTypes": 1,
    }, page_size=500)
    return {"result": {"data": rows}}


async def fetch_theme_tags(codes: list[str]) -> dict[str, list[str]]:
    """fetch_theme_raw 的便捷封装：{code: [题材名, ...]}。"""
    resp = await fetch_theme_raw(codes)
    result = resp.get("result") or {}
    out: dict[str, list[str]] = {}
    for row in result.get("data") or []:
        code = str(row.get("SECURITY_CODE") or "")
        name = row.get("BOARD_NAME")
        if code and name:
            out.setdefault(code, []).append(name)
    return out
