# -*- coding: utf-8 -*-
"""离线管线测试：用内置样例跑 Step 1→3（不联网、不需要 LLM）。"""

import json

import pytest

from capital_consensus import config, storage
from capital_consensus.compat import run_node
from capital_consensus.runner import run_pipeline

SAMPLE = config.SAMPLE_RECORDS


@pytest.fixture
def sample_days(tmp_path, monkeypatch):
    """把样例数据灌进临时 SQLite。"""
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "test.db")
    days = json.loads(SAMPLE.read_text(encoding="utf-8"))
    for rec in days:
        d = rec.get("trade_date")
        payload = rec["payload"]
        records = json.loads(payload) if isinstance(payload, str) else payload
        storage.write_day(d, records)
    return [r.get("trade_date") for r in days]


async def test_offline_pipeline(sample_days):
    recent = storage.read_recent()
    assert len(recent) >= 2

    agg = await run_node("s2e3_aggregate", records=recent,
                         trade_date=sample_days[-1])
    assert agg["days_total"] >= 2
    assert isinstance(agg.get("hits"), list)

    scored = await run_node("s3f_score", records=recent,
                            watchlist=agg.get("watchlist") or [])
    assert scored["passed"] >= 0
    assert len(scored["picks"]) <= 3
    assert scored["scored"], "应至少有一个板块被打分"


async def test_step2_write_and_read(sample_days):
    """写库读库往返一致。"""
    records = json.loads(json.dumps(
        [{"name": "测试股", "code": "600000", "market": "sh",
          "amount": 100.0, "tags": ["测试"]}]))
    storage.write_day("2026-11-18", records)
    got = storage.read_recent(days=1)
    assert got[0]["trade_date"] == "2026-11-18"
    assert json.loads(got[0]["payload"])[0]["name"] == "测试股"


def test_storage_retains_seven_latest_trading_days(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "retention.db")
    dates = [f"2026-11-{day:02}" for day in range(1, 10)]

    for trade_date in dates:
        storage.write_day(trade_date, [])

    assert [row["trade_date"] for row in storage.read_recent(days=20)] == list(
        reversed(dates[-7:])
    )

    storage.write_day("2026-10-31", [])
    assert [row["trade_date"] for row in storage.read_recent(days=20)] == list(
        reversed(dates[-7:])
    )


async def test_offline_run_does_not_touch_database(tmp_path, monkeypatch):
    """离线模式用样例历史，不应把样例写进正式库。"""
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "offline.db")
    out = await run_pipeline(steps=["1", "2", "3"], offline=True)

    assert out["offline"] is True
    assert out["step2_days_total"] >= 2
    assert out["date"] == "2026-10-28"
    assert storage.count() == 0


async def test_pipeline_without_step1_skips_sample(tmp_path, monkeypatch):
    """不跑 Step1 时不能偷偷回落到离线样例，也不应写入数据库。"""
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "empty.db")
    monkeypatch.setattr(config, "SAMPLE_RECORDS", tmp_path / "missing.json")

    out = await run_pipeline(trade_date="2026-11-19", steps=["2", "3"])

    assert out["step2_days_total"] == 0
    assert out["step3_picks"] == []
    assert storage.count() == 0


async def test_pipeline_writes_report_file(tmp_path, monkeypatch):
    """日报应落盘到 REPORT_DIR，并在返回值里给出路径。"""
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "offline.db")
    monkeypatch.setattr(config, "REPORT_DIR", tmp_path / "reports")
    monkeypatch.setattr(config, "REPORT_NARRATIVE", False)

    out = await run_pipeline(steps=["1", "2", "3", "7"], offline=True)

    path = out["report_path"]
    assert path.endswith("2026-10-28.md")
    saved = (tmp_path / "reports" / "2026-10-28.md").read_text(encoding="utf-8")
    assert saved == out["report"]
    assert "## 八、点评\n\n未生成" in saved
    assert "离线模式跳过（无真实 K 线响应）" in saved


async def test_unknown_step_is_rejected():
    with pytest.raises(ValueError, match="未知步骤"):
        await run_pipeline(steps=["8"], offline=True)


async def test_incomplete_report_does_not_overwrite_full_report(tmp_path, monkeypatch):
    """未跑采集/聚合时只写 -incomplete 文件，避免把完整日报覆盖成空壳。"""
    monkeypatch.setattr(storage.config, "DB_PATH", tmp_path / "empty.db")
    monkeypatch.setattr(config, "REPORT_DIR", tmp_path / "reports")
    monkeypatch.setattr(config, "REPORT_NARRATIVE", False)

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    full = reports_dir / "2026-11-19.md"
    full.write_text("完整日报占位", encoding="utf-8")

    out = await run_pipeline(trade_date="2026-11-19", steps=["3"])

    assert out["report_incomplete"] is True
    assert out["report_path"].endswith("2026-11-19-incomplete.md")
    assert full.read_text(encoding="utf-8") == "完整日报占位"
    assert "数据不完整" in out["report"]
