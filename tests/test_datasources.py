# -*- coding: utf-8 -*-
"""数据源测试：分页必须取全，避免静默截断。"""

import pytest

from capital_consensus.datasources import eastmoney


@pytest.fixture
def fake_pages(monkeypatch):
    """模拟东财两页返回（count/pages 如实给出）。"""
    rows = [{"SECURITY_CODE": str(i), "BOARD_NAME": f"题材{i}"} for i in range(693)]

    async def fake_get(params):
        page = params["pageNumber"]
        size = params["pageSize"]
        chunk = rows[(page - 1) * size: page * size]
        pages = -(-len(rows) // size)
        return {"result": {"count": len(rows), "pages": pages, "data": chunk}}

    monkeypatch.setattr(eastmoney, "_get", fake_get)
    return rows


async def test_theme_fetch_walks_all_pages(fake_pages):
    resp = await eastmoney.fetch_theme_raw(["600000"])
    got = resp["result"]["data"]
    assert len(got) == len(fake_pages) == 693
    assert got[-1]["SECURITY_CODE"] == "692"


async def test_finance_fetch_walks_all_pages(fake_pages):
    raw = await eastmoney.fetch_finance_raw(["600000"])
    assert len(raw["result"]["data"]) == 693

    grouped = await eastmoney.fetch_finance(["600000"])
    assert sum(len(v) for v in grouped.values()) == 693
