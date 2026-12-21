# -*- coding: utf-8 -*-
"""步骤 8：日报（完整版 Markdown）。

把各步骤输出整理成可读日报：板块命中、连击、共识打分分项、产业逻辑、
阶段判定、估值明细、结论与点评。字段缺失时写「未判定/无」，不臆造结论。
"""

from __future__ import annotations

NARRATIVE_HEADING = "八、点评"


def _fmt(value, digits: int = 2, suffix: str = "") -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, (int, float)):
        return f"{value:.{digits}f}{suffix}"
    return f"{value}{suffix}"


def _list(items, empty: str = "—") -> str:
    return "、".join(str(x) for x in items) if items else empty


def _section_hits(step2: dict) -> list[str]:
    days = step2.get("days_total")
    hits = step2.get("hits") or []
    if not days:
        return ["## 一、板块命中", "", "无可用交易日数据。", ""]

    lines = ["## 一、板块命中", "",
             f"> 统计窗口：{days} 个交易日 · 达标板块：{len(hits)} 个 · "
             f"Top20 总成交额：{_fmt(step2.get('tot_amt'), 2, ' 亿')}", ""]
    if days < 3:
        lines.extend(["> ⚠ 不足 3 个交易日，连击与趋势结论参考价值有限。", ""])
    if not hits:
        lines.extend(["无板块达到资金集中度门槛。", ""])
        return lines
    lines.extend(["| 排名 | 板块 | 上榜数 | 成交额占比 | 平均涨幅 | 上榜个股 |",
                  "|---:|---|---:|---:|---:|---|"])
    for i, h in enumerate(hits[:15], 1):
        lines.append(
            f"| {i} | **{h.get('sector')}** | {h.get('n')} | "
            f"{_fmt(h.get('share'), 2, '%')} | {_fmt(h.get('pct_avg'), 2, '%')} | "
            f"{_list(h.get('stocks'))} |"
        )
    if len(hits) > 15:
        lines.extend(["", f"其余 {len(hits) - 15} 个板块略。"])
    return lines + [""]


def _section_watch(step2: dict) -> list[str]:
    watch = step2.get("watchlist") or []
    if not watch:
        return ["## 二、连击板块", "", "无符合条件的连击板块。", ""]
    lines = ["## 二、连击板块", "",
             f"> 共 {len(watch)} 个；仅展示前 15 个。", "",
             "| 板块 | 级别 | 连续/累计 | 接力个股 | 当前份额 | 环比变化 | 近义标签 |",
             "|---|---|---:|---:|---:|---:|---|"]
    for w in watch[:15]:
        relay = "是" if w.get("relay") else "否"
        trend = w.get("trend")
        trend_txt = f"{trend:+.2f} pct" if isinstance(trend, (int, float)) else "—"
        alias = _list(w.get("alias") or [])
        lines.append(
            f"| **{w.get('sector')}** | {w.get('level')} | "
            f"{w.get('streak')}/{w.get('days')} 天 | {w.get('distinct')} 只（{relay}） | "
            f"{_fmt(w.get('share'), 2, '%')} | {trend_txt} | {alias} |"
        )
    if len(watch) > 15:
        lines.extend(["", f"其余 {len(watch) - 15} 个板块略。"])
    return lines + [""]


DIM_NAMES = {"breadth": "广度", "flow": "资金", "strength": "强度",
             "trend": "趋势", "health": "健康"}


def _section_picks(step3: dict) -> list[str]:
    picks = step3.get("picks") or []
    scored = step3.get("scored") or []
    if not scored:
        return ["## 三、共识候选", "", "无板块进入打分。", ""]

    lines = ["## 三、共识候选", "",
             f"> 达观察线 {step3.get('passed', 0)} 个 · 强共识 "
             f"{step3.get('strong', 0)} 个 · 最终入选 {len(picks)} 个", ""]
    if not picks:
        lines.extend(["无板块达到观察门槛（50 分）。", ""])
    for i, p in enumerate(picks, 1):
        lines.append(
            f"### {i}. {p.get('sector')} · {_fmt(p.get('score'), 1)} 分（{p.get('grade')}）"
        )
        lines.append(
            f"- **资金与广度：** 连续 {p.get('streak')} 天 · 今日 {p.get('n_today')} 只 · "
            f"成交额份额 {_fmt(p.get('share'), 2, '%')} · 超额 {_fmt(p.get('excess'), 2, ' pct')}"
        )
        lines.append(
            f"- **资金流：** 主力净流入 {_fmt(p.get('inflow'), 2, ' 亿')} "
            f"（占成交额 {_fmt(p.get('inflow_ratio'), 2, '%')}）"
        )
        dims = p.get("dims") or {}
        if dims:
            lines.append("  - **评分分项：** " + " · ".join(
                f"{DIM_NAMES.get(k, k)} {_fmt(dims.get(k), 1)}" for k in DIM_NAMES))
        reasons = p.get("reasons") or []
        if reasons:
            lines.append("  - **依据：** " + "；".join(str(r) for r in reasons))
        if p.get("stocks"):
            lines.append("  - **成分股：** " + _list(p.get("stocks")))
        lines.append("")
    return lines + [""]


def _section_logic(step4: dict | None) -> list[str]:
    if not step4:
        return ["## 四、产业逻辑", "", "未判定。", ""]
    logic = step4.get("logic") or []
    if not logic:
        return ["## 四、产业逻辑", "",
                f"{step4.get('summary') or '未判定'}"
                + ("（无候选板块）" if step4.get("reason") == "no_candidates" else ""), ""]

    lines = ["## 四、产业逻辑", "",
             f"> {step4.get('summary')} · A {step4.get('count_a', 0)} / "
             f"B {step4.get('count_b', 0)} / C {step4.get('count_c', 0)}", ""]
    for x in logic:
        flag = "（判定失败，结论不可用）" if x.get("judge_error") else ""
        lines.append(
            f"### {x.get('sector')} · {x.get('class')} 类 · {x.get('position')} {flag}"
        )
        lines.append(
            f"- **驱动：** {x.get('driver')} · **景气：** {x.get('prosperity')} · "
            f"**持续性：** {x.get('duration')} · **置信度：** {x.get('confidence')}"
        )
        lines.append(f"- **分级依据：** {x.get('grade_why')}")
        if x.get("catalyst"):
            lines.append("- **催化：** " + _list(x.get("catalyst")))
        chain = x.get("chain") or {}
        chain_txt = " → ".join(
            f"{k}：{_list(chain.get(k), '无')}"
            for k in ("upstream", "midstream", "downstream") if chain.get(k))
        if chain_txt:
            lines.append("- **产业链：** " + chain_txt)
        if x.get("shovel"):
            lines.append("- **卖铲子：** " + _list(x.get("shovel")))
        if x.get("risk"):
            lines.append("- **风险：** " + _list(x.get("risk")))
        if x.get("one_liner"):
            lines.append(f"- **一句话：** {x.get('one_liner')}")
        lines.append("")
    return lines + [""]


def _section_stage(step5: dict | None) -> list[str]:
    if not step5:
        return ["## 五、阶段判断", "", "未判定。", ""]
    stages = step5.get("stages") or []
    if not stages:
        return ["## 五、阶段判断", "", f"{step5.get('summary') or '未判定'}", ""]

    lines = ["## 五、阶段判断", "", f"> {step5.get('summary')}", "",
             "| 板块 | 阶段 | 5日涨幅 | 20日涨幅 | 量比 | 成分股 | 备注 |",
             "|---|---|---:|---:|---:|---:|---|"]
    for s in stages:
        low = "（成分股不足，置信度低）" if s.get("low_confidence") else ""
        lines.append(
            f"| **{s.get('sector')}** | {s.get('stage')} | {_fmt(s.get('ret5'), 2, '%')} | "
            f"{_fmt(s.get('ret20'), 2, '%')} | {_fmt(s.get('vol_ratio'), 2)} | "
            f"{s.get('n_stocks')} | {low or '—'} |"
        )
        if s.get("detail"):
            lines.append(f"\n> **{s.get('sector')} 指标：** {s.get('detail')}")
        if s.get("stocks"):
            lines.append(f"> **成分股：** {_list(s.get('stocks'))}")
    return lines + [""]


def _section_valuation(step7: dict | None) -> list[str]:
    if not step7:
        return ["## 六、估值与价格参考", "", "未判定。", ""]
    judged = step7.get("judged") or []
    if not judged:
        return ["## 六、估值与价格参考", "", f"{step7.get('summary') or '未判定'}", ""]

    lines = ["## 六、估值与价格参考", "",
             f"> {step7.get('summary')} · 合格 {step7.get('n_ok', 0)} / "
             f"观察 {sum(1 for j in judged if j.get('verdict') == '观察')} / "
             f"淘汰 {step7.get('n_cut', 0)}", "",
             "> 买区为均线规则参考，不等同于合理价值或买入建议。", ""]
    for j in judged:
        lines.append(
            f"### {j.get('name')} · {j.get('verdict')} · {j.get('action')}"
        )
        lines.append(
            f"- **现价：** {_fmt(j.get('price'))} · **PE：** {_fmt(j.get('pe'), 1)} · "
            f"**PB：** {_fmt(j.get('pb'), 2)} · **阶段：** {j.get('stage') or '—'} · "
            f"**仓位上限：** {j.get('position_max')}"
        )
        if j.get("buy_lo") and j.get("buy_hi"):
            lines.append(f"- **买区参考：** {_fmt(j.get('buy_lo'))} ~ {_fmt(j.get('buy_hi'))}"
                         f"（MA20 {_fmt(j.get('ma20'))}）")
        if j.get("debt") is not None or j.get("roe") is not None:
            lines.append(f"- **财务：** 负债率 {_fmt(j.get('debt'), 1, '%')} · "
                         f"ROE {_fmt(j.get('roe'), 1, '%')} · "
                         f"报告期 {j.get('report_date') or '—'}")
        if j.get("reasons"):
            lines.append("- **判定依据：** " + "；".join(str(r) for r in j.get("reasons")))
        lines.append("")
    return lines + [""]


def _conclusion(step2: dict, step3: dict, step4: dict | None,
                step5: dict | None, step7: dict | None) -> str:
    days = step2.get("days_total") or 0
    prefix = f"仅 {days} 个交易日数据，连击与阶段结论尚不稳定；" if days < 3 else ""

    # 阶段是最终结论的依据；没跑或没数据时必须如实说明，不能推导成「维持观察」
    if not step5:
        return prefix + "阶段未判定，本次不给结论。"
    stages = step5.get("stages") or []
    if not stages:
        return prefix + f"阶段未判定（{step5.get('summary') or '无有效数据'}）。"

    good = [s["sector"] for s in stages if s.get("stage") in ("启动", "加速")]
    if good:
        return prefix + "可关注（阶段已启动/加速）：" + "、".join(good) + "。"

    reasons = ["无板块处在启动/加速阶段"]
    if not (step3.get("picks") or []):
        reasons.insert(0, "无板块达到共识门槛")
    return prefix + "今日不参与：" + "；".join(reasons) + "。"


def run(date: str, step2: dict, step3: dict, step4: dict | None,
        step5: dict | None, step7: dict | None, narrative: str = "",
        notice: str = "") -> str:
    """把各步骤输出拼成完整日报 Markdown。

    notice: 数据不完整时的说明（例如未执行 Step 1/2），会放在标题下方。
    """
    step2 = step2 or {}
    step3 = step3 or {}

    lines = [f"# 资金共识日报", "", f"> **日期：** {date}  ",
             "> 个人研究工具，不构成投资建议。"]
    lines.append("")
    if notice:
        lines.append(f"> ⚠ **数据不完整**：{notice}")
        lines.append("")

    lines += _section_hits(step2)
    lines += _section_watch(step2)
    lines += _section_picks(step3)
    lines += _section_logic(step4)
    lines += _section_stage(step5)
    lines += _section_valuation(step7)

    lines.extend(["## 七、结论", "",
                  f"> **{_conclusion(step2, step3, step4, step5, step7)}**"])
    lines.append("")
    lines.extend([f"## {NARRATIVE_HEADING}", "",
                  narrative or "未生成（未配置大模型或调用失败）。"])
    lines.append("")
    lines.append("---")
    lines.append("数据来源：腾讯行情、东方财富 F10；新闻：Tavily（可选）。"
                 "分析结果仅供个人研究参考。")
    return "\n".join(lines)
