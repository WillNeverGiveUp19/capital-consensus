# -*- coding: utf-8 -*-
"""LangChain ChatModel 工厂 + S4-H 提示词装配。

默认接 DeepSeek（OpenAI 兼容协议），通过 .env 可换成任何兼容端点
（通义/豆包/本地 vLLM）。
"""

from __future__ import annotations

import json
import logging
import re

import httpx
from langchain_openai import ChatOpenAI

from . import config

log = logging.getLogger(__name__)


def get_llm() -> ChatOpenAI:
    """按 .env 配置创建 ChatModel。

    Qwen 思考模式开启，并将 thinking_budget 限制为 1024 token，
    作为低深度思考的预算设置；trust_env=False 忽略系统代理，直连端点。
    """
    api_key = config.LLM_API_KEY
    if not api_key:
        raise RuntimeError(
            "未配置 LLM_API_KEY：请复制 .env.example 为 .env 并填入 API Key。"
            "Step 4 需要大模型；只跑 1/2/3/5/7 时不需要。"
        )
    return ChatOpenAI(
        model=config.LLM_MODEL,
        api_key=api_key,
        base_url=config.LLM_BASE_URL,
        temperature=config.LLM_TEMPERATURE,
        request_timeout=120,
        max_retries=2,
        extra_body={"enable_thinking": True, "thinking_budget": 1024},
        http_async_client=httpx.AsyncClient(trust_env=False, timeout=120),
    )


def load_s4h_prompt() -> str:
    """读取提示词模板（使用 {{var}} 占位，避免与 JSON 花括号冲突）。"""
    text = config.PROMPT_S4H.read_text(encoding="utf-8")
    # 取 markdown 里 ``` 代码块中的正文
    m = re.search(r"```\n(.*?)```", text, re.S)
    return m.group(1) if m else text


def render_s4h_prompt(**vars_: str) -> str:
    """渲染提示词：把 {{sector}} 等占位替换为实际值。"""
    prompt = load_s4h_prompt()
    for key, value in vars_.items():
        prompt = prompt.replace("{{" + key + "}}", str(value))
    return prompt


def extract_json(text: str) -> dict | None:
    """从模型输出里抠 JSON（容忍 ```json 围栏和前后废话）。"""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return None


async def judge_sector(sector: str, stocks: str, pct_avg: float,
                       excess: float, streak: int, news: str) -> dict:
    """S4-H 大模型判定：单板块产业逻辑。"""
    llm = get_llm()
    prompt = render_s4h_prompt(
        sector=sector, stocks=stocks, pct_avg=f"{pct_avg:.2f}",
        excess=f"{excess:.2f}", streak=str(streak), news=news or "（未检索到相关信息）",
    )
    resp = await llm.ainvoke(prompt)
    data = extract_json(resp.content)
    if data is None:
        log.warning("S4-H 输出无法解析为 JSON（sector=%s），标记为判定失败", sector)
        data = {"sector": sector, "driver": "纯资金", "catalyst": [],
                "chain": {"upstream": [], "midstream": [], "downstream": []},
                "shovel": [], "prosperity": "平稳", "duration": "弱",
                "risk": ["模型输出解析失败"], "confidence": 30,
                "one_liner": "模型输出解析失败", "_error": True}
    if not data.get("sector"):
        data["sector"] = sector   # 提示词约束失效时的兜底
    return data


NARRATIVE_PROMPT = """你是 A 股复盘助手。下面是一次「资金共识」工作流的当日结构化结果。
请用中文写一段 3~5 句的点评，要求：
1. 只依据给出的数据，不要编造新闻、个股或数字；
2. 先说资金集中到哪里，再说产业逻辑与阶段是否互相印证；
3. 若数据不足（如交易日少于 3 天）或某环节未判定，必须明确指出，不要把「数据不足」说成「没有机会」；
4. 结尾用一句风险提示，不要给出具体买卖建议。

当日数据：
{facts}
"""


async def build_day_narrative(facts: str) -> str:
    """让大模型写日报点评；失败时返回空串，不影响日报主体。"""
    if not config.LLM_API_KEY or not facts.strip():
        return ""
    try:
        llm = get_llm()
        resp = await llm.ainvoke(NARRATIVE_PROMPT.format(facts=facts))
    except Exception as e:                      # 点评是增强项，失败不阻断
        log.warning("日报点评生成失败: %s", e)
        return ""
    return (resp.content or "").strip()
