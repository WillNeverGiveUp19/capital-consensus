"""macOS daily-report entry point; skips dates without a current A-share session."""

from __future__ import annotations

import asyncio
import logging
from datetime import date

from .datasources import tencent
from .runner import run_pipeline

log = logging.getLogger(__name__)


def _latest_trade_date(response: dict) -> str | None:
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        return None

    dates = []
    for node in data.values():
        if not isinstance(node, dict):
            continue
        bars = node.get("qfqday") or node.get("day") or []
        dates.extend(
            bar[0] for bar in bars
            if isinstance(bar, list) and bar and isinstance(bar[0], str)
        )
    return max(dates) if dates else None


async def run_scheduled() -> bool:
    today = date.today().isoformat()
    response = await tencent.fetch_kline("sh000001", bars=5)
    latest = _latest_trade_date(response)
    if latest != today:
        log.info("今日不是可确认的 A 股交易日（最新指数K线：%s），跳过日报", latest)
        return False

    result = await run_pipeline(trade_date=today)
    log.info("日报已生成：%s", result.get("report_path"))
    return True


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run_scheduled())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
