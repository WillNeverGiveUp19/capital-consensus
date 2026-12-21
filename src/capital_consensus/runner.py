# -*- coding: utf-8 -*-
"""整条工作流的编排器：按步骤顺序调度各模块。

离线模式用内置样例数据构造 history，不写数据库，避免污染正式快照。
"""

from __future__ import annotations

import json
import logging
from datetime import date as _date

from . import config, llm, report
from .steps import (step1_collect, step2_aggregate, step3_score,
                    step4_logic, step5_stage, step7_valuation,
                    step8_report)

log = logging.getLogger(__name__)

ALL_STEPS = ["1", "2", "3", "4", "5", "7"]
# Step 8（日报）是流程收尾，自动执行，不接受通过 --steps 单独指定
VALID_STEPS = {"1", "2", "3", "4", "5", "7"}


def _sample_history() -> list[dict]:
    """离线样例：按日期去重（同日保留最后一条），返回库行形状的记录。"""
    if not config.SAMPLE_RECORDS.exists():
        raise FileNotFoundError(f"离线样例不存在: {config.SAMPLE_RECORDS}")
    days = json.loads(config.SAMPLE_RECORDS.read_text(encoding="utf-8"))
    by_date: dict[str, list[dict]] = {}
    for rec in days:
        d = rec.get("trade_date")
        if not d:
            continue
        payload = rec.get("payload")
        records = json.loads(payload) if isinstance(payload, str) else payload
        by_date[d] = records
    return [{"trade_date": d,
             "payload": json.dumps(by_date[d], ensure_ascii=False)}
            for d in sorted(by_date)]


async def run_pipeline(trade_date: str | None = None,
                       steps: list[str] | None = None,
                       offline: bool = False) -> dict:
    """跑整条链（或指定步骤），返回各步输出。

    Parameters
    ----------
    trade_date: 交易日，缺省用今天（离线模式缺省用样例最后一天）。
    steps: 要跑的步骤，如 ["1","2","3","5"]；缺省全部。
    offline: True 时用内置样例替代榜单与历史，不写数据库（Step 4 仍需 LLM Key）。
    """
    from . import storage  # 延迟导入，便于测试里替换 DB_PATH

    steps = list(steps) if steps else list(ALL_STEPS)
    unknown = [s for s in steps if s not in VALID_STEPS]
    if unknown:
        raise ValueError(
            f"未知步骤 {unknown}；可选：{','.join(ALL_STEPS)}"
            "（日报属于流程收尾，会自动生成，无需指定 8）")
    history: list[dict] | None = None
    records: list[dict] | None = None

    if offline:
        history = _sample_history()
        records = json.loads(history[-1]["payload"])
        trade_date = trade_date or history[-1]["trade_date"]

    trade_date = trade_date or _date.today().isoformat()
    out: dict = {"date": trade_date, "offline": offline}

    # ---- Step 1 采集 ----
    if "1" in steps:
        if not offline:
            records = await step1_collect.run(trade_date)
        out["step1_n"] = len(records or [])
        log.info("Step1 采集 %s 条", out["step1_n"])

    # ---- Step 2 聚合 ----
    # 离线模式只借用样例历史，不回写数据库
    agg: dict = {}
    if "2" in steps:
        agg = await step2_aggregate.run(
            trade_date, None if offline else records, history=history)
        out["step2_days_total"] = agg.get("days_total")
        out["step2_hits"] = len(agg.get("hits") or [])
        out["step2_watchlist"] = len(agg.get("watchlist") or [])

    # 后续步骤需要的历史行：离线用样例，在线读库
    recent = history if history is not None else storage.read_recent()

    # ---- Step 3 打分 ----
    scored: dict = {}
    if "3" in steps and agg:
        scored = await step3_score.run(agg, records=recent)
        out["step3_strong"] = scored.get("strong")
        out["step3_picks"] = [p.get("sector") for p in scored.get("picks") or []]

    # ---- Step 4 逻辑 ----
    logic: dict | None = None
    if "4" in steps and scored:
        logic = await step4_logic.run(scored)
        out["step4_summary"] = logic.get("summary")

    # ---- Step 5 阶段 ----
    stages: dict | None = None
    if "5" in steps and scored:
        stages = await step5_stage.run(scored, logic or {"logic": []},
                                       records=recent)
        out["step5_summary"] = stages.get("summary")
        out["step5_stages"] = stages.get("stages")

    # ---- Step 7 估值 ----
    judged: dict | None = None
    if "7" in steps and scored:
        if offline:
            judged = {"judged": [], "n_ok": 0, "n_cut": 0,
                      "summary": "离线模式跳过（无真实 K 线响应）"}
            out["step7"] = judged["summary"]
        else:
            judged = await _run_step7(scored, stages, records=recent)
            out["step7"] = {"summary": judged.get("summary"),
                            "n_ok": judged.get("n_ok"),
                            "n_cut": judged.get("n_cut")}

    # ---- Step 8 日报 ----
    # 没有采集/聚合数据时，日报只能是空壳：明确提示，且不覆盖已有的完整日报
    notice = ""
    if "1" not in steps and "2" not in steps:
        notice = "本次未执行数据采集与聚合（Step 1/2 未运行），日报不含行情内容。"
    elif not agg.get("days_total"):
        notice = "数据库没有可用的交易日快照，日报不含行情内容。"

    incomplete = bool(notice)
    if incomplete:
        log.warning("日报数据不完整 %s", notice)

    narrative = ""
    if config.REPORT_NARRATIVE:
        narrative = await llm.build_day_narrative(
            _narrative_facts(trade_date, agg, scored, logic, stages, judged))

    text = step8_report.run(trade_date, agg, scored, logic, stages, judged,
                            narrative=narrative, notice=notice)
    out["report"] = text
    out["report_incomplete"] = incomplete
    if incomplete:
        out["report_path"] = str(report.save(trade_date, text,
                                             suffix="-incomplete"))
    else:
        out["report_path"] = str(report.save(trade_date, text))
    log.info("日报已保存: %s", out["report_path"])
    return out


def _narrative_facts(trade_date: str, agg: dict, scored: dict,
                     logic: dict | None, stages: dict | None,
                     judged: dict | None) -> str:
    """把当日关键结论压成一段紧凑事实，喂给点评模型。"""
    lines = [f"交易日：{trade_date}",
             f"参与统计的交易日数：{agg.get('days_total') or 0}"]

    hits = agg.get("hits") or []
    if hits:
        lines.append("板块命中前五：" + "；".join(
            f"{h.get('sector')}（{h.get('n')} 只、占比 {h.get('share')}%、"
            f"均涨 {h.get('pct_avg')}%）" for h in hits[:5]))

    watch = agg.get("watchlist") or []
    if watch:
        lines.append("连击板块：" + "；".join(
            f"{w.get('sector')}（{w.get('level')}，连续 {w.get('streak')} 天）"
            for w in watch[:6]))
    else:
        lines.append("连击板块：无")

    picks = scored.get("picks") or []
    if picks:
        lines.append("共识候选：" + "；".join(
            f"{p.get('sector')} {p.get('score')} 分（{p.get('grade')}）" for p in picks))
        lines.append("打分依据示例：" + "；".join(
            f"{p.get('sector')}——{'，'.join(p.get('reasons') or [])}" for p in picks[:2]))
    else:
        lines.append("共识候选：无板块达到门槛")

    if logic is None:
        lines.append("产业逻辑：未判定")
    else:
        items = logic.get("logic") or []
        lines.append("产业逻辑：" + (logic.get("summary") or "未判定"))
        for x in items[:3]:
            lines.append(
                f"  - {x.get('sector')}：{x.get('class')} 类，驱动 {x.get('driver')}，"
                f"景气 {x.get('prosperity')}，持续性 {x.get('duration')}，"
                f"置信度 {x.get('confidence')}")

    if stages is None:
        lines.append("阶段：未判定")
    else:
        st = stages.get("stages") or []
        if st:
            lines.append("阶段：" + "；".join(
                f"{s.get('sector')}={s.get('stage')}" for s in st))
        else:
            lines.append("阶段：" + (stages.get("summary") or "未判定"))

    if judged:
        lines.append(f"估值：合格 {judged.get('n_ok')} 只，淘汰 "
                     f"{judged.get('n_cut')} 只；{judged.get('summary')}")
        goods = [j.get("name") for j in judged.get("judged") or []
                 if j.get("verdict") == "合格"]
        if goods:
            lines.append("通过门槛个股：" + "、".join(goods))
    else:
        lines.append("估值：未判定")
    return "\n".join(lines)


async def _run_step7(scored: dict, stages: dict | None,
                     records: list[dict] | None = None) -> dict:
    """复用 Step 5 的 K 线响应与股票池；未跑 Step 5 时才自行取数。"""
    from . import storage
    from .compat import run_node
    from .datasources import tencent

    stages = stages or {}
    pool = stages.get("pool") or {}
    responses = stages.get("responses") or []

    if not pool:
        picks = scored.get("picks") or []
        pool = await run_node("s5a_pool", picks=picks,
                              records=records if records is not None
                              else storage.read_recent())
    if not responses:
        responses = await tencent.fetch_klines(pool.get("secids") or [], bars=60)

    return await step7_valuation.run(responses, pool.get("tasks") or [],
                                     pool.get("sector_map") or [],
                                     stages.get("stages") or [])
