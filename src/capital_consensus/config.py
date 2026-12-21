# -*- coding: utf-8 -*-
"""全局配置：阈值集中在这里，避免散落在各节点顶部。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录（pyproject.toml 所在）
ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")

# ---------- 数据源 ----------
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

TENCENT_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
TENCENT_RANK_URL = ("https://proxy.finance.qq.com/cgi/cgi-bin/rank/hs/getBoardRankList")
EM_F10_FINANCE_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EM_REPORT_FINANCE = "RPT_F10_FINANCE_MAINFINADATA"
EM_REPORT_THEME = "RPT_F10_CORETHEME_BOARDTYPE"

HTTP_TIMEOUT = 15.0
HTTP_RETRIES = 2
KLINE_CONCURRENCY = 3      # 并发取 K 线数，防腾讯限流
TOP_N = 20                 # 成交额榜取前 N

# ---------- 存储 ----------
DB_PATH = Path(os.getenv("DB_PATH", ROOT / "data" / "raw_daily.db"))
LOOKBACK_DAYS = 6          # S2-E2 查库天数（含当日）

# ---------- LLM ----------
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_TEMPERATURE = 0.3
LLM_TIMEOUT = 60

# ---------- 提示词 ----------
PROMPT_S4H = ROOT / "prompts" / "s4h_industry_logic.md"

# ---------- 日报 ----------
REPORT_DIR = Path(os.getenv("REPORT_DIR", ROOT / "reports"))
REPORT_NARRATIVE = os.getenv("REPORT_NARRATIVE", "1") != "0"

# ---------- 离线样例 ----------
SAMPLE_RECORDS = Path(os.getenv("SAMPLE_RECORDS",
                                ROOT / "tests" / "fixtures" / "sample_records.json"))

# ---------- 新闻搜索（Tavily）----------
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
TAVILY_URL = "https://api.tavily.com/search"
TAVILY_DAYS = 30          # 提示词硬约束 3：只采纳近 30 天信息
TAVILY_PROXY = os.getenv("TAVILY_PROXY") or None   # 国内访问需代理，如 http://127.0.0.1:10808
