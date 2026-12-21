# -*- coding: utf-8 -*-
# 本地适配层：节点签名是 async def main(args) -> dict，用 _Args 承载参数。
from typing import Any

class _Args:
    """节点参数容器：args.params['xxx'] / args.params.get(...)。"""
    def __init__(self, **params):
        self.params = params


Args = _Args
Output = dict


"""
节点：S5-A 拆股票池
类型：代码节点
位置：S4-I 逻辑分级 → 【本节点】 → S5-B 批处理取K线

作用
    把「板块 → 股票名」映射成「股票名 → 代码」，展平成一个去重的取数清单，
    同时保留「板块 → 代码列表」的映射，供下游合成指数。

输入
    picks   : Array<Object>   ← S3-F.picks（含 sector 与 stocks 名称数组）
    records : Array<Object>   ← S2-E2.outputList（用来把名称换成代码）

输出
    secids      : Array<String>   给批处理用的纯字符串数组，["sz300308", ...]
    tasks       : Array<Object>   [{"secid":"sz300308","name":"中际旭创","sector":"5G概念"}]
    sector_map  : Array<Object>   [{"sector":"5G概念","secids":["sz300308", ...]}]
    n_tasks     : Integer         去重后的股票数（= 批处理的循环次数）
    missing     : Array<String>   在 records 里找不到代码的股票名

为什么单独给一个 secids
    批处理体与循环体一样，内置变量 item 是 Object 时经常展不开字段，
    没法直接引用 item.secid。把代码做成纯字符串数组后，批处理里直接
    写 {{item}},day,,,60,qfq 即可，不需要展开任何对象。
"""

import json

# ==================== 可调 ====================
MAX_STOCKS_PER_SECTOR = 12     # 每个板块最多取几只票，防止批处理请求过多
# ==============================================


def _payload(r):
    p = r.get('payload') or '[]'
    return json.loads(p) if isinstance(p, str) else p


async def main(args: Args) -> Output:
    params = args.params
    picks = params.get('picks') or []
    records = params.get('records') or []

    # 1) 名称 -> (代码, 市场)，取最新一天的就够
    nmap = {}
    for r in sorted(records, key=lambda x: x.get('trade_date') or ''):
        for s in _payload(r):
            nm = str(s.get('name') or '').replace(' ', '')
            code = str(s.get('code') or '')
            mkt = str(s.get('market') or '')
            if nm and code:
                nmap[nm] = (code, mkt)

    # 2) 展平
    tasks, seen, sector_map, missing = [], set(), [], []

    for p in picks:
        sec = p.get('sector') or ''
        secids = []
        for nm_raw in (p.get('stocks') or [])[:MAX_STOCKS_PER_SECTOR]:
            nm = str(nm_raw).replace(' ', '')
            hit = nmap.get(nm)
            if not hit:
                missing.append(nm)
                continue
            code, mkt = hit
            if mkt not in ('sz', 'sh', 'bj'):
                mkt = 'sz' if code[0] in '03' else 'sh'
            secid = mkt + code
            secids.append(secid)
            if secid not in seen:
                seen.add(secid)
                tasks.append({'secid': secid, 'name': nm, 'sector': sec})
        if sec:
            sector_map.append({'sector': sec, 'secids': secids})

    ret: Output = {
        'secids': [t['secid'] for t in tasks],
        'tasks': tasks,
        'sector_map': sector_map,
        'n_tasks': len(tasks),
        'missing': missing,
    }
    return ret
