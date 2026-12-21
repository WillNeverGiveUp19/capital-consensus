# -*- coding: utf-8 -*-
"""步骤 7：估值与买点（S7-A/B/C，代码已在本地验证过）。

流程：
    S7-A  从 S5-B 的 K 线响应里直接读 qt 行情快照（含 PE/PB/市值）+ 算 MA20/MA60，
          并拼东财 filter 字符串（SECURITY_CODE in 裸数字，避开编码坑）
    S7-B  一次请求批量取 F10 财务（内部翻页取全）
    S7-C  六道门槛判定 + MA20 买区

注意：S7-C 节点消费的是接口原始响应 result.data，不是按代码分组后的 dict，
      所以这里必须传 fetch_finance_raw 的结果，否则财务字段全部读成缺失。
"""

from __future__ import annotations

import logging

from ..compat import run_node
from ..datasources import eastmoney

log = logging.getLogger(__name__)


async def run(kline_responses: list[dict], tasks: list[dict],
              sector_map: list[dict], stages: list[dict]) -> dict:
    """输入 Step5 的原始 K 线响应与阶段结果，输出估值判定 judged。"""
    # S7-A 汇总估值输入（行情快照 + MA + filter）
    s7a = await run_node("s7a_valuation_input",
                         results=kline_responses,
                         tasks=tasks,
                         sector_map=sector_map,
                         stages=stages)
    quotes = s7a.get("quotes") or []
    if not quotes:
        log.warning("Step7 无可用行情快照")
        return {"judged": [], "n_ok": 0, "n_cut": 0, "summary": "未取到估值数据"}

    # S7-B 批量取财务（一次请求、内部翻页，保持接口原始响应形状给 S7-C）
    codes = [q.get("secucode", "").split(".")[0] for q in quotes]
    codes = [c for c in codes if c]
    fin = await eastmoney.fetch_finance_raw(codes)

    # S7-C 估值判定
    judged = await run_node("s7c_valuation_judge",
                            results=[fin],
                            quotes=quotes,
                            stages=stages)
    log.info("Step7 估值: ok=%s cut=%s | %s",
             judged.get("n_ok"), judged.get("n_cut"), judged.get("summary"))
    return judged
