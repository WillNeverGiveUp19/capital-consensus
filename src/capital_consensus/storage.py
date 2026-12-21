# -*- coding: utf-8 -*-
"""本地存储：SQLite，按交易日保存原始快照。

表结构：raw_daily(trade_date TEXT, payload TEXT)
只存原始数据不存结果，阈值改了历史可重算。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import config

RETENTION_TRADING_DAYS = 7


def _prune(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM raw_daily WHERE trade_date NOT IN ("
        " SELECT trade_date FROM raw_daily ORDER BY trade_date DESC LIMIT ?"
        ")",
        (RETENTION_TRADING_DAYS,),
    )


def _connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS raw_daily ("
        " trade_date TEXT PRIMARY KEY,"
        " payload TEXT NOT NULL)"
    )
    _prune(conn)
    conn.commit()
    return conn


def write_day(trade_date: str, records: list[dict]) -> None:
    """S2-E1：写当日快照（同日重复写入则覆盖）。"""
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO raw_daily (trade_date, payload) VALUES (?, ?)",
            (trade_date, json.dumps(records, ensure_ascii=False)),
        )
        _prune(conn)
        conn.commit()
    finally:
        conn.close()


def read_recent(days: int = config.LOOKBACK_DAYS) -> list[dict]:
    """S2-E2：取最近 N 个有数据的交易日快照，降序。"""
    conn = _connect()
    try:
        cur = conn.execute(
            "SELECT trade_date, payload FROM raw_daily "
            "ORDER BY trade_date DESC LIMIT ?",
            (days,),
        )
        return [
            {"trade_date": d, "payload": p}
            for d, p in cur.fetchall()
        ]
    finally:
        conn.close()


def count() -> int:
    conn = _connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM raw_daily").fetchone()[0]
    finally:
        conn.close()
