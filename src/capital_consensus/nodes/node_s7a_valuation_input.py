# -*- coding: utf-8 -*-
# 本地适配层：节点签名是 async def main(args) -> dict，用 _Args 承载参数。
from typing import Any

class _Args:
    """节点参数容器：args.params['xxx'] / args.params.get(...)。"""
    def __init__(self, **params):
        self.params = params


Args = _Args
Output = dict


async def main(args: Args) -> Output:
    """节点：S7-A 汇总估值输入。

    从 S5-B 的 K 线响应里直接读 qt 行情快照（PE/PB/市值）并计算 MA20/MA60，
    再拼东财 F10 filter 字符串。不需要额外请求行情接口。

    输入: results(S5-B.Http_list) / tasks(S5-A.tasks) /
          sector_map(S5-A.sector_map) / stages(S5-C.stages)
    输出: filter_str / quotes / n / skip
    """
    import json

    MA_FAST = 20
    MA_SLOW = 60

    def _load(x):
        if isinstance(x, str):
            try:
                return json.loads(x)
            except Exception:
                return None
        return x

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def _parse(resp):
        d = _load(resp)
        if isinstance(d, dict) and 'body' in d and 'data' not in d:
            d = _load(d.get('body'))
        if not isinstance(d, dict):
            return {}
        data = d.get('data')
        if not isinstance(data, dict):
            return {}
        out = {}
        for secid, node in data.items():
            if not isinstance(node, dict):
                continue
            bars = node.get('qfqday') or node.get('day') or []
            close = []
            for b in bars:
                if isinstance(b, list) and len(b) >= 3:
                    c = _f(b[2])
                    if c:
                        close.append(c)
            qt = None
            q = node.get('qt')
            if isinstance(q, dict):
                for v in q.values():
                    if isinstance(v, list) and len(v) > 46:
                        qt = v
                        break
            if qt or close:
                out[secid] = {'qt': qt, 'close': close}
        return out

    def _ma(xs, n):
        if len(xs) < n:
            return None
        return sum(xs[-n:]) / n

    params = args.params
    results = None
    for key in ('results', 'input', 'http_list', 'Http_list'):
        if key in params:
            results = params.get(key)
            break
    results = results or []

    tasks = params.get('tasks') or []
    sector_map = params.get('sector_map') or []
    stages = params.get('stages') or []

    name_of = {t.get('secid'): t.get('name') for t in tasks}

    # 只保留 stages 里出现过的板块的成分股
    want = set(x.get('sector') for x in stages if isinstance(x, dict))
    sectors_of = {}
    for m in sector_map:
        if m.get('sector') in want:
            for sid in (m.get('secids') or []):
                sectors_of.setdefault(sid, []).append(m.get('sector'))
    if not sectors_of:
        for t in tasks:
            sectors_of.setdefault(t.get('secid'), []).append(t.get('sector'))

    parsed = {}
    for r in results:
        parsed.update(_parse(r))

    quotes, skip, nums = [], [], []
    for sid in sectors_of:
        p = parsed.get(sid)
        if not p or not p.get('qt'):
            skip.append(name_of.get(sid) or sid)
            continue
        qt, close = p['qt'], p['close']
        price = _f(qt[3])
        pe = _f(qt[39])
        pb = _f(qt[46])
        cap = _f(qt[45])
        if price is None or pe is None:
            skip.append(name_of.get(sid) or sid)
            continue

        code = str(qt[2] or '')
        if code:
            nums.append(code)

        quotes.append({
            'secid': sid,
            'secucode': (code + '.' + sid[:2].upper()) if code else '',
            'name': name_of.get(sid) or qt[1],
            'sectors': sectors_of.get(sid) or [],
            'price': round(price, 2),
            'pe': round(pe, 2),
            'pb': round(pb, 2) if pb is not None else None,
            'mktcap': round(cap, 2) if cap is not None else None,
            'ma20': round(_ma(close, MA_FAST), 2) if _ma(close, MA_FAST) else None,
            'ma60': round(_ma(close, MA_SLOW), 2) if _ma(close, MA_SLOW) else None,
            'loss': pe <= 0,
        })

    # SECURITY_CODE + in + 裸数字：整串无引号无空格，避开 URL 编码坑
    filter_str = ('(SECURITY_CODE in (' + ','.join(nums) + '))') if nums else ''

    ret: Output = {
        'filter_str': filter_str,
        'quotes': quotes,
        'n': len(quotes),
        'skip': skip,
    }
    return ret
