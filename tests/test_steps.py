# -*- coding: utf-8 -*-
"""步骤层测试：跨节点数据贯通与日报结构。"""

from capital_consensus.steps import step4_logic, step7_valuation, step8_report


def _qt(name: str, code: str, price: float, pe: float, cap: float, pb: float) -> list:
    qt = [""] * 47
    qt[1], qt[2], qt[3], qt[39], qt[45], qt[46] = name, code, price, pe, cap, pb
    return qt


def _kline_response(secid: str, name: str, code: str, price: float, pe: float):
    bars = [[f"d{i}", price, price, price * 1.01, price * 0.99, 1000] for i in range(60)]
    return {"data": {secid: {"qfqday": bars,
                             "qt": {secid: _qt(name, code, price, pe, 500.0, 5.0)}}}}


async def test_step7_feeds_finance_rows_into_judgement(monkeypatch):
    """财务原始响应必须真正喂到六道门槛，不能全读成缺失。"""
    from capital_consensus.datasources import eastmoney

    async def fake_finance_raw(codes, page_size=200):
        return {"result": {"data": [
            {"SECUCODE": "300308.SZ", "REPORT_DATE": "2026-09-30",
             "REPORT_TYPE": "三季报", "ZCFZL": 30.0, "ROEJQ": 20.0,
             "NETCASH_OPERATE_PK": 6e8, "PARENTNETPROFIT": 8e8,
             "TOTALOPERATEREVETZ": 20.0},
            {"SECUCODE": "300308.SZ", "REPORT_DATE": "2025-12-31",
             "REPORT_TYPE": "年报", "ZCFZL": 31.0, "ROEJQ": 21.0,
             "NETCASH_OPERATE_PK": 7e8, "PARENTNETPROFIT": 9e8,
             "TOTALOPERATEREVETZ": 18.0},
        ]}}

    monkeypatch.setattr(eastmoney, "fetch_finance_raw", fake_finance_raw)

    responses = [_kline_response("sz300308", "中际旭创", "300308", 100.0, 30.0)]
    tasks = [{"secid": "sz300308", "name": "中际旭创", "sector": "通信"}]
    sector_map = [{"sector": "通信", "secids": ["sz300308"]}]
    stages = [{"sector": "通信", "stage": "启动", "class": "A"}]

    out = await step7_valuation.run(responses, tasks, sector_map, stages)

    assert out["n_ok"] == 1
    judged = out["judged"][0]
    assert judged["verdict"] == "合格"
    assert judged["debt"] == 30.0
    assert judged["roe"] == 20.0


async def test_step4_reports_missing_candidates_separately():
    out = await step4_logic.run({"picks": []})
    assert out["reason"] == "no_candidates"
    assert out["summary"] == "无候选板块，未进行产业逻辑判定"
    assert out["logic"] == []


def test_report_keeps_fixed_section_numbering():
    text = step8_report.run(
        "2026-11-19",
        {"days_total": 2, "hits": [{"sector": "5G概念"}], "watchlist": []},
        {"picks": [], "strong": 0},
        {"summary": "无候选板块，未进行产业逻辑判定"},
        {"stages": [], "n": 0, "reason": "no_candidates",
         "summary": "无候选板块，未进行阶段判断"},
        None,
    )
    for title in ("一、", "二、", "三、", "四、", "五、", "六、", "七、", "八、"):
        assert title in text
    assert "不足 3 个交易日" in text
    assert "无候选板块，未进行阶段判断" in text
    assert "数据来源" in text


def test_report_renders_full_details():
    """完整版日报应带出打分依据、产业链、阶段指标与估值明细。"""
    step2 = {
        "days_total": 4, "tot_amt": 800.0,
        "hits": [{"sector": "通信", "n": 6, "share": 31.5,
                  "pct_avg": 3.2, "stocks": ["中际旭创", "新易盛"]}],
        "watchlist": [{"sector": "通信", "level": "强候选", "streak": 3,
                       "days": 3, "distinct": 5, "relay": True,
                       "share": 31.5, "trend": 2.1, "alias": ["5G概念"]}],
    }
    step3 = {
        "passed": 1, "strong": 1,
        "scored": [{"sector": "通信", "score": 78.0}],
        "picks": [{
            "sector": "通信", "score": 78.0, "grade": "强共识",
            "streak": 3, "n_today": 6, "share": 31.5, "excess": 2.4,
            "inflow": 18.2, "inflow_ratio": 9.1,
            "dims": {"breadth": 18.0, "flow": 16.0, "strength": 12.0,
                     "trend": 16.0, "health": 16.0},
            "reasons": ["连续3天，5只票接力", "净流入占比9.1%，连续2天为正"],
            "stocks": ["中际旭创", "新易盛"],
        }],
    }
    step4 = {
        "summary": "A类（可给时间）：通信", "count_a": 1, "count_b": 0,
        "count_c": 0,
        "logic": [{
            "sector": "通信", "class": "A", "position": "正常仓位",
            "grade_why": "订单驱动，景气度上行", "driver": "订单",
            "prosperity": "上行", "duration": "强", "confidence": 75,
            "catalyst": ["运营商集采"], "shovel": ["光模块"],
            "chain": {"upstream": ["光芯片"], "midstream": ["光模块"],
                      "downstream": ["云厂商"]},
            "risk": ["海外需求波动"], "one_liner": "算力扩张带动光模块",
        }],
    }
    step5 = {
        "n": 1, "summary": "处在启动/加速阶段：通信",
        "stages": [{"sector": "通信", "stage": "启动", "ret5": 4.1,
                    "ret20": 12.0, "vol_ratio": 1.8, "n_stocks": 6,
                    "low_confidence": False, "detail": "5日+4.1% / 20日+12.0%",
                    "stocks": ["中际旭创"]}],
    }
    step7 = {
        "n_ok": 1, "n_cut": 0, "summary": "通过估值门槛：中际旭创",
        "judged": [{"name": "中际旭创", "verdict": "合格",
                    "action": "进买区，可分批", "price": 100.0, "pe": 30.0,
                    "pb": 5.0, "stage": "启动", "position_max": "100%",
                    "buy_lo": 92.0, "buy_hi": 97.0, "ma20": 100.0,
                    "debt": 30.0, "roe": 20.0, "report_date": "2026-09-30",
                    "reasons": ["六项门槛均通过"]}],
    }

    text = step8_report.run("2026-11-19", step2, step3, step4, step5, step7,
                            narrative="资金集中在通信，逻辑与阶段互相印证。")

    assert "**评分分项：** 广度 18.0" in text
    assert "**产业链：** upstream：光芯片" in text
    assert "| **通信** | 启动 |" in text
    assert "**买区参考：** 92.00 ~ 97.00" in text
    assert "资金集中在通信" in text
    assert "可关注（阶段已启动/加速）：通信" in text


def test_report_marks_evaluation_failure():
    step4 = {"logic": [{"sector": "通信", "class": "C", "position": "只观察，不参与",
                        "judge_error": True, "driver": "纯资金",
                        "prosperity": "平稳", "duration": "弱",
                        "confidence": 30, "grade_why": "纯资金驱动"}],
             "summary": "全部为纯资金炒作，不参与"}
    text = step8_report.run("2026-11-19", {"days_total": 4}, {}, step4, None, None)
    assert "判定失败，结论不可用" in text
