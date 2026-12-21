from capital_consensus.scheduler import _latest_trade_date


def test_latest_trade_date_reads_qfq_bars():
    response = {
        "data": {
            "sh000001": {
                "qfqday": [["2026-11-23"], ["2026-11-24"]],
            }
        }
    }

    assert _latest_trade_date(response) == "2026-11-24"


def test_latest_trade_date_returns_none_without_bars():
    assert _latest_trade_date({"data": {"sh000001": {"day": []}}}) is None
