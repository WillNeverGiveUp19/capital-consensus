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
    """节点：S7-C 估值判定与买区。

    六道门槛：
        ① PE-TTM > 80 淘汰（亏损 PE<0 直接淘汰）
        ② 资产负债率 > 60% 淘汰
        ③ ROE < 8% 淘汰
        ④ 经营现金流/净利润 < 0.5 淘汰
        ⑤ 营收同比 < -20% 淘汰
        ⑥ 近三年现金流有两年为负 淘汰

    买区用 MA20 定（PE 反推在低 PE 股上会得出荒谬的高价）：
        中枢 = MA20；上沿 = MA20×0.97；下沿 = MA20×0.92

    输入: results(S7-B 财务响应) / quotes(S7-A.quotes) / stages(S5-C.stages)
    输出: judged / n_ok / n_cut / summary
    """
    import json

    MAX_DEBT = 60.0
    MAX_PE = 80.0
    MIN_ROE = 8.0
    MIN_CASH_RATIO = 0.5
    MIN_GROWTH = -20.0
    FAIR_PE = 55.0
    BUY_DISCOUNT = 0.97
    CLASS_SIZE = {'A': 1.0, 'B': 0.5, 'C': 0.0}
    STAGE_ORDER = {'启动': 0, '加速': 1, '分歧': 2, '震荡': 3, '退潮': 4}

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

    def _fin_of(resp):
        d = _load(resp)
        if isinstance(d, dict) and 'body' in d and 'result' not in d:
            d = _load(d.get('body'))
        if not isinstance(d, dict):
            return {}
        res = d.get('result')
        if not isinstance(res, dict):
            return {}
        out = {}
        for r in (res.get('data') or []):
            if not isinstance(r, dict):
                continue
            k = r.get('SECUCODE')
            if k:
                out.setdefault(k, []).append(r)
        for k in out:
            out[k].sort(key=lambda x: (x.get('REPORT_DATE') or ''), reverse=True)
        return out

    def _annuals(rows, n=3):
        return [r for r in rows if (r.get('REPORT_TYPE') or '') == '年报'][:n]

    def _judge(q, rows):
        pe = q.get('pe')
        if q.get('loss') or (pe is not None and pe <= 0):
            return '淘汰', ['亏损（PE 为负）']

        latest = rows[0] if rows else {}
        debt = _f(latest.get('ZCFZL'))
        roe = _f(latest.get('ROEJQ'))
        cash = _f(latest.get('NETCASH_OPERATE_PK'))
        profit = _f(latest.get('PARENTNETPROFIT'))
        growth = _f(latest.get('TOTALOPERATEREVETZ'))

        fails, warns = [], []

        if pe is not None and pe > MAX_PE:
            fails.append(f'PE {pe:.0f} 高于 {MAX_PE:.0f}')
        elif pe is not None and pe > FAIR_PE:
            warns.append(f'PE {pe:.0f} 偏贵')

        if debt is None:
            warns.append('负债率缺失')
        elif debt > MAX_DEBT:
            fails.append(f'负债率 {debt:.0f}% 高于 {MAX_DEBT:.0f}%')

        if roe is None:
            warns.append('ROE 缺失')
        elif roe < MIN_ROE:
            fails.append(f'ROE {roe:.1f}% 低于 {MIN_ROE:.0f}%')

        if cash is None or profit in (None, 0):
            warns.append('现金流数据缺失')
        else:
            ratio = cash / profit
            if ratio < MIN_CASH_RATIO:
                fails.append(f'现金流/净利润 {ratio:.2f} 低于 {MIN_CASH_RATIO}')

        if growth is None:
            warns.append('营收增速缺失')
        elif growth < MIN_GROWTH:
            fails.append(f'营收同比 {growth:.1f}% 低于 {MIN_GROWTH:.0f}%')

        ann = _annuals(rows)
        pos_years = sum(1 for r in ann if (_f(r.get('NETCASH_OPERATE_PK')) or 0) > 0)
        if len(ann) >= 2 and pos_years < len(ann) - 1:
            fails.append(f'近{len(ann)}年现金流有{len(ann)-pos_years}年为负')

        if fails:
            return '淘汰', fails + warns
        if len(warns) >= 2:
            return '观察', warns
        return '合格', warns or ['六项门槛均通过']

    def _buy_zone(ma20):
        if not ma20 or ma20 <= 0:
            return None, None, None
        return round(ma20, 2), round(ma20 * 0.92, 2), round(ma20 * BUY_DISCOUNT, 2)

    params = args.params
    results = None
    for key in ('results', 'input', 'fin_list', 'Fin_list'):
        if key in params:
            results = params.get(key)
            break
    results = results or []

    quotes = params.get('quotes') or []
    stages = params.get('stages') or []

    fin = {}
    for r in results:
        for k, v in _fin_of(r).items():
            if k not in fin:
                fin[k] = v

    stage_of = {x.get('sector'): x for x in stages if isinstance(x, dict)}

    judged = []
    for q in quotes:
        rows = fin.get(q.get('secucode')) or fin.get(str(q.get('secucode', '')).split('.')[0]) or []
        verdict, reasons = _judge(q, rows)

        my_stages = [stage_of.get(s) for s in (q.get('sectors') or [])]
        my_stages = [s for s in my_stages if s]
        best = None
        for s in my_stages:
            if best is None or STAGE_ORDER.get(s.get('stage'), 9) < STAGE_ORDER.get(best.get('stage'), 9):
                best = s
        stage = (best or {}).get('stage')
        cls = (best or {}).get('class')

        fair, lo, hi = _buy_zone(q.get('ma20'))

        size = CLASS_SIZE.get(cls, 0.0) if verdict == '合格' else 0.0
        if stage not in ('启动', '加速'):
            size = 0.0

        price = q.get('price')
        ma20 = q.get('ma20')

        if verdict == '淘汰':
            action = '不买（未过门槛）'
        elif verdict == '观察':
            action = '观察，暂不建仓'
        elif size == 0:
            action = '等（逻辑或阶段不支持）'
        elif lo is None:
            action = '数据不足'
        elif price <= lo:
            action = '已破位，放弃'
        elif price <= hi:
            action = '进买区，可分批'
        elif ma20 and price <= ma20 * 1.05:
            action = '接近买区，等回踩'
        else:
            action = '远离买区，等回落'

        latest = rows[0] if rows else {}
        judged.append({
            'name': q.get('name'),
            'secid': q.get('secid'),
            'sectors': q.get('sectors'),
            'price': price,
            'pe': q.get('pe'),
            'pb': q.get('pb'),
            'mktcap': q.get('mktcap'),
            'verdict': verdict,
            'reasons': reasons,
            'stage': stage,
            'class': cls,
            'fair_price': fair,
            'buy_lo': lo,
            'buy_hi': hi,
            'ma20': ma20,
            'ma60': q.get('ma60'),
            'position_max': f'{size*100:.0f}%',
            'action': action,
            'debt': round(_f(latest.get('ZCFZL')), 1) if latest.get('ZCFZL') is not None else None,
            'roe': round(_f(latest.get('ROEJQ')), 1) if latest.get('ROEJQ') is not None else None,
            'report_date': (latest.get('REPORT_DATE') or '')[:10] or None,
        })

    rank = {'合格': 0, '观察': 1, '淘汰': 2}
    judged.sort(key=lambda x: (rank.get(x['verdict'], 9), x['pe'] if x['pe'] else 999))

    ok = [x['name'] for x in judged if x['verdict'] == '合格']
    summary = ('通过估值门槛：' + '、'.join(ok)) if ok else (
        '无个股通过估值门槛' if judged else '未取到估值数据')

    ret: Output = {
        'judged': judged,
        'n_ok': sum(1 for x in judged if x['verdict'] == '合格'),
        'n_cut': sum(1 for x in judged if x['verdict'] == '淘汰'),
        'summary': summary,
    }
    return ret
