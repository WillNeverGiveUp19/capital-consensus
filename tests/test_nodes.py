# -*- coding: utf-8 -*-
"""节点冒烟测试：验证 compat shim 与节点算法。"""

import json

import pytest

from capital_consensus import storage
from capital_consensus.compat import run_node
from capital_consensus.steps import step5_stage


@pytest.fixture
def sample_records():
    """三只票一天的记录（形状与库行一致）。"""
    import json
    payload = [
        {"name": "中际旭创", "code": "300308", "market": "sz", "amount": 220.0,
         "pct": 9.9, "main_in": 5.0, "turnover": 11.0, "amp": 5.0,
         "pe": 30.0, "pb": 5.0, "mktcap": 1000.0, "price": 50.0,
         "tags": ["5G概念", "CPO概念", "光通信模块"]},
        {"name": "新易盛", "code": "300502", "market": "sz", "amount": 160.0,
         "pct": 8.5, "main_in": 6.0, "turnover": 9.0, "amp": 6.0,
         "pe": 30.0, "pb": 5.0, "mktcap": 800.0, "price": 50.0,
         "tags": ["5G概念", "CPO概念"]},
        {"name": "贵州茅台", "code": "600519", "market": "sh", "amount": 60.0,
         "pct": -1.5, "main_in": -2.0, "turnover": 1.2, "amp": 5.0,
         "pe": 30.0, "pb": 5.0, "mktcap": 2000.0, "price": 50.0,
         "tags": ["白酒"]},
    ]
    return [{"trade_date": "2026-11-17", "payload": json.dumps(payload, ensure_ascii=False)}]


async def test_s5a_pool(sample_records):
    picks = [{"sector": "5G概念", "stocks": ["中际旭创", "新易盛"], "score": 80.0}]
    out = await run_node("s5a_pool", picks=picks, records=sample_records)
    assert out["n_tasks"] == 2
    assert out["secids"] == ["sz300308", "sz300502"]
    assert out["missing"] == []
    assert out["sector_map"][0]["secids"] == ["sz300308", "sz300502"]


async def test_step5_stage_resolves_picked_stocks_from_storage(
    sample_records, tmp_path, monkeypatch
):
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "test.db")
    rec = sample_records[0]
    storage.write_day(rec["trade_date"], json.loads(rec["payload"]))
    requested = {}

    async def fake_fetch_klines(secids, bars=60):
        requested["secids"] = secids
        return [{"data": {sid: {"qfqday": _mk_bars(0.0)} for sid in secids}}]

    monkeypatch.setattr(step5_stage.tencent, "fetch_klines", fake_fetch_klines)
    out = await step5_stage.run(
        {"picks": [{"sector": "5G概念", "stocks": ["中际旭创"]}]},
        {"logic": []},
    )

    assert requested["secids"] == ["sz300308"]
    assert out["n"] == 1
    assert out["stages"][0]["stocks"] == ["中际旭创"]


def _mk_bars(trend: float, n: int = 30, last_vol: float = 2.0) -> list:
    bars, price = [], 100.0
    for i in range(n):
        price *= 1 + trend
        vol = 1000 * (last_vol if i >= n - 3 else 1)
        bars.append([f"d{i}", price, price, price * 1.01, price * 0.99, vol])
    return bars


async def test_s5c_stage_trend_down():
    """20 日跌 20% + 距 MA60 跌 25% → 应判「退潮」（深跌分支）。"""
    # 先温和上行再深跌，使 ret20 约 -20%
    bars, price = [], 150.0
    for i in range(60):
        price *= 1.03 if i < 30 else 0.9855
        bars.append([f"d{i}", price, price, price * 1.01, price * 0.99, 1000])
    resp = {"code": 0, "data": {"sz300308": {"qfqday": bars}}}
    tasks = [{"secid": "sz300308", "sector": "测试板块", "name": "中际旭创"}]
    sector_map = [{"sector": "测试板块", "secids": ["sz300308"]}]
    picks = [{"sector": "测试板块", "score": 80.0, "grade": "强共识"}]

    out = await run_node("s5c_stage", results=[resp], tasks=tasks,
                         sector_map=sector_map, logic=[], picks=picks)
    assert out["n"] == 1
    stage = out["stages"][0]
    assert stage["stage"] == "退潮"
    assert stage["ret20"] < -12
    assert stage["stocks"] == ["中际旭创"]


async def test_s7c_valuation():
    """六道门槛：好公司过、亏损淘汰。"""
    quotes = [
        {"secid": "sh600519", "secucode": "600519.SH", "name": "贵州茅台",
         "sectors": ["白酒"], "price": 1400.0, "pe": 21.0, "pb": 6.4,
         "mktcap": 17000.0, "ma20": 1410.0, "ma60": 1380.0, "loss": False},
        {"secid": "sh600641", "secucode": "600641.SH", "name": "亏损股",
         "sectors": ["白酒"], "price": 30.0, "pe": -100.0, "pb": 3.0,
         "mktcap": 300.0, "ma20": 31.0, "ma60": 30.0, "loss": True},
    ]
    fin = {"result": {"data": [
        {"SECUCODE": "600519.SH", "REPORT_DATE": "2026-09-30", "REPORT_TYPE": "三季报",
         "ZCFZL": 15.0, "ROEJQ": 30.0, "NETCASH_OPERATE_PK": 6e9,
         "PARENTNETPROFIT": 8e9, "TOTALOPERATEREVETZ": 15.0},
        {"SECUCODE": "600519.SH", "REPORT_DATE": "2025-12-31", "REPORT_TYPE": "年报",
         "ZCFZL": 14.0, "ROEJQ": 32.0, "NETCASH_OPERATE_PK": 7e9,
         "PARENTNETPROFIT": 9e9, "TOTALOPERATEREVETZ": 14.0},
        {"SECUCODE": "600641.SH", "REPORT_DATE": "2026-09-30", "REPORT_TYPE": "三季报",
         "ZCFZL": 40.0, "ROEJQ": 0.0, "NETCASH_OPERATE_PK": -1e8,
         "PARENTNETPROFIT": -5e8, "TOTALOPERATEREVETZ": -10.0},
    ]}}
    stages = [{"sector": "白酒", "stage": "启动", "class": "A"}]

    out = await run_node("s7c_valuation_judge",
                         results=[{"body": fin}], quotes=quotes, stages=stages)
    assert out["n_ok"] == 1
    assert out["n_cut"] == 1
    ok = next(x for x in out["judged"] if x["verdict"] == "合格")
    assert ok["name"] == "贵州茅台"
    # 阶段=启动 + class=A → 允许买入；现价 1400 在买区内（MA20*0.92~0.97=1297~1367 之外）
    assert ok["action"] in ("进买区，可分批", "接近买区，等回踩", "远离买区，等回落")


async def test_s5c_stage_amplitude_uses_all_component_stocks():
    """三日振幅应是成分股逐日均值，而不是最后一只票的振幅。"""
    secids = ["sz300001", "sz300002", "sz300003"]
    results = []
    for index, secid in enumerate(secids):
        bars = []
        for day in range(30):
            close = 100.0
            spread = 1.10 if index < 2 else 1.005
            high = close * spread if day >= 27 else close * 1.01
            low = close * (2 - spread) if day >= 27 else close * 0.99
            vol = 2500 if day >= 27 else 1000
            bars.append([f"d{day}", close, close, high, low, vol])
        results.append({"data": {secid: {"qfqday": bars}}})

    out = await run_node(
        "s5c_stage", results=results,
        tasks=[{"secid": s, "sector": "测试板块", "name": s} for s in secids],
        sector_map=[{"sector": "测试板块", "secids": secids}],
        logic=[], picks=[],
    )
    detail = out["stages"][0]["detail"]
    # 两只票 20%（±10%）、一只票 1% → 逐日均值约 13.7%，绝非 1.0%
    assert "3日振幅13.7%" in detail
    assert out["stages"][0]["stage"] == "分歧"


async def test_s7c_no_position_for_watch_verdict():
    """观察级个股不应给出仓位。"""
    quotes = [{"secid": "sz300308", "secucode": "300308.SZ", "name": "中际旭创",
               "sectors": ["通信"], "price": 100.0, "pe": 40.0, "pb": 5.0,
               "mktcap": 500.0, "ma20": 100.0, "ma60": 95.0, "loss": False}]
    stages = [{"sector": "通信", "stage": "启动", "class": "A"}]

    out = await run_node("s7c_valuation_judge",
                         results=[{"result": {"data": []}}],
                         quotes=quotes, stages=stages)
    judged = out["judged"][0]
    assert judged["verdict"] == "观察"
    assert judged["position_max"] == "0%"
    assert judged["action"] == "观察，暂不建仓"


async def test_s7c_reads_financial_data_from_raw_response():
    """原始 response 形状应能喂进六道门槛，而不是全部读成缺失。"""
    quotes = [{"secid": "sz300308", "secucode": "300308.SZ", "name": "中际旭创",
               "sectors": ["通信"], "price": 100.0, "pe": 30.0, "pb": 5.0,
               "mktcap": 500.0, "ma20": 100.0, "ma60": 95.0, "loss": False}]
    rows = [
        {"SECUCODE": "300308.SZ", "REPORT_DATE": "2026-09-30", "REPORT_TYPE": "三季报",
         "ZCFZL": 30.0, "ROEJQ": 20.0, "NETCASH_OPERATE_PK": 6e8,
         "PARENTNETPROFIT": 8e8, "TOTALOPERATEREVETZ": 20.0},
        {"SECUCODE": "300308.SZ", "REPORT_DATE": "2025-12-31", "REPORT_TYPE": "年报",
         "ZCFZL": 31.0, "ROEJQ": 21.0, "NETCASH_OPERATE_PK": 7e8,
         "PARENTNETPROFIT": 9e8, "TOTALOPERATEREVETZ": 18.0},
    ]
    stages = [{"sector": "通信", "stage": "启动", "class": "A"}]

    out = await run_node("s7c_valuation_judge",
                         results=[{"result": {"data": rows}}],
                         quotes=quotes, stages=stages)
    judged = out["judged"][0]
    assert judged["verdict"] == "合格"
    assert judged["debt"] == 30.0
    assert judged["roe"] == 20.0
    assert judged["position_max"] == "100%"
