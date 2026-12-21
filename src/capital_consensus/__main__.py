# -*- coding: utf-8 -*-
"""CLI 入口。

    uv run python -m capital_consensus --offline
    uv run python -m capital_consensus --steps 1,2,3 --date 2026-11-17
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from .runner import run_pipeline


def main() -> int:
    ap = argparse.ArgumentParser(description="A股资金共识选股工作流（本地版）")
    ap.add_argument("--date", help="交易日 YYYY-MM-DD，缺省今天")
    ap.add_argument("--steps",
                    help="要跑的步骤，可选 1,2,3,4,5,7；缺省全部（日报自动生成）")
    ap.add_argument("--offline", action="store_true",
                    help="用离线样例替代榜单/K线（Step4 仍需 LLM Key）")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    steps = [s.strip() for s in args.steps.split(",") if s.strip()] \
        if args.steps else None

    try:
        result = asyncio.run(run_pipeline(trade_date=args.date,
                                          steps=steps, offline=args.offline))
    except ValueError as e:
        print(f"参数错误：{e}", file=sys.stderr)
        return 2

    print(result.get("report", ""))
    path = result.get("report_path")
    if path:
        print(f"\n日报已保存：{path}")
    if result.get("report_incomplete"):
        print("警告：本次日报数据不完整，未覆盖已有完整日报。", file=sys.stderr)

    print()
    summary_keys = [k for k in result
                    if k not in ("report", "report_path", "step7",
                                 "step5_stages")]
    for k in summary_keys:
        print(f"  {k}: {result[k]}")
    return 2 if result.get("report_incomplete") else 0


if __name__ == "__main__":
    sys.exit(main())
