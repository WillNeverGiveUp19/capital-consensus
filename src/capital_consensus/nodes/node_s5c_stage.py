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
节点：S5-C 合成指数与阶段判定
类型：代码节点
位置：S5-B 批处理取K线 → 【本节点】 → 结束

作用
    把每只票的日K按板块分组，等权合成一条指数，算出位置与量能，
    判断板块处在「启动 / 加速 / 分歧 / 退潮」哪一段。

输入
    results : Array         ← S5-B 批处理输出（每项是一条 HTTP 响应，可能是字符串）
    tasks   : Array<Object> ← S5-A.tasks（secid -> name 的映射）
    sector_map : Array<Object> ← S5-A.sector_map（板块 -> 成分股 secid 列表）
                有它才能让一只票同时计入多个板块
    logic   : Array<Object> ← S4-I.logic（带上 class / driver / shovel）
    picks   : Array<Object> ← S3-F.picks（兜底取 pct_avg / share）

输出
    stages  : Array<Object>   每个板块一个，按阶段优先级排序
    n       : Integer
    summary : String          一句话概括

指数怎么合成
    对每个板块，取成分股最近 N 个交易日的收盘价，各自除以首日归一，
    再按等权平均 → 得到一条从 1.0 起步的指数序列。

已知偏差（必须在心里打折）
    1. 只含当日上榜的票，天然比板块真实走势强（选择偏差）
    2. 等权而非市值加权，小票波动被放大
    3. 腾讯 K 线只有成交量没有成交额，量能是「量」口径
    因此成分股少于 MIN_STOCKS 时打 low_confidence 标记。
"""

import json

# ==================== 可调阈值 ====================
LOOKBACK     = 60      # 取多少根日K
MIN_BARS     = 25      # 少于这么多根就不判阶段
MIN_STOCKS   = 3       # 少于这么多只票，标记 low_confidence

RET20_START  = 8.0     # 20 日涨幅低于此值才算「启动」区间
RET20_HOT    = 25.0    # 20 日涨幅高于此值算过热
POS60_HOT    = 35.0    # 距 MA60 高于此值算过热
VOL_START    = 1.5     # 启动要求量比
VOL_HOT      = 2.0     # 分歧要求量比
VOL_DRY      = 0.8     # 退潮要求量比
AMP_CHOP     = 5.0     # 分歧要求近 3 日平均振幅（%）
# =================================================


def _load(x):
    """批处理每项可能直接是 dict，也可能是 JSON 字符串"""
    if isinstance(x, str):
        try:
            return json.loads(x)
        except Exception:
            return None
    return x


def _klines_of(resp):
    """从一条 K 线响应里取出 {secid: {"close":[], "vol":[], "high":[], "low":[]}}"""
    d = _load(resp)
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
        close, vol, high, low = [], [], [], []
        for b in bars:
            if not isinstance(b, list) or len(b) < 6:
                continue
            try:
                close.append(float(b[2]))
                high.append(float(b[3]))
                low.append(float(b[4]))
                vol.append(float(b[5]))
            except (TypeError, ValueError):
                continue
        if close:
            out[secid] = {'close': close, 'high': high, 'low': low, 'vol': vol}
    return out


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _index_series(series):
    """多只票等权合成指数：各自除以首值再平均"""
    n = min(len(s['close']) for s in series)
    if n < MIN_BARS:
        return []
    idx = []
    for i in range(n):
        vals = [s['close'][i] / s['close'][0] for s in series if s['close'][0]]
        idx.append(_mean(vals) if vals else 0.0)
    return idx


def _vol_series(series):
    """成交量：各票量比（当日/前20日均值）再平均"""
    n = min(len(s['vol']) for s in series)
    if n < 21:
        return []
    out = []
    for i in range(20, n):
        ratios = []
        for s in series:
            base = _mean(s['vol'][i - 20:i])
            if base:
                ratios.append(s['vol'][i] / base)
        out.append(_mean(ratios) if ratios else 0.0)
    return out


def _classify(idx, vols, amps):
    """判断阶段，返回 (stage, detail)"""
    if len(idx) < MIN_BARS:
        return '数据不足', 'K线根数不够'

    def ret(k):
        return (idx[-1] / idx[-1 - k] - 1) * 100 if len(idx) > k else 0.0

    ret5, ret20 = ret(5), ret(20)
    ma10 = _mean(idx[-10:])
    ma60 = _mean(idx[-min(60, len(idx)):])
    pos60 = (idx[-1] / ma60 - 1) * 100
    vr = vols[-1] if vols else 1.0
    vr3 = _mean(vols[-3:]) if len(vols) >= 3 else vr
    amp3 = _mean(amps[-3:]) if amps else 0.0

    detail = (f'5日{ret5:+.1f}% / 20日{ret20:+.1f}% / 距MA60{pos60:+.1f}% / '
              f'量比{vr:.2f}（3日均{vr3:.2f}）/ 3日振幅{amp3:.1f}%')

    # 优先级：退潮 > 分歧 > 加速 > 启动 > 震荡
    if idx[-1] < ma10 and ret5 < -3:
        return '退潮', detail
    if vr < VOL_DRY and vr3 < VOL_DRY:
        return '退潮', detail
    if amp3 >= AMP_CHOP and vr >= VOL_HOT:
        return '分歧', detail
    if ret20 >= RET20_START and ret5 > 0:
        if ret20 >= RET20_HOT or pos60 >= POS60_HOT:
            return '分歧', detail
        return '加速', detail
    if -5 <= ret20 < RET20_START and vr >= VOL_START and ret5 > 0:
        return '启动', detail
    return '震荡', detail


async def main(args: Args) -> Output:
    params = args.params

    # 输入参数名在不同版本里可能被改成 input，这里按顺序取第一个存在的
    results = None
    for key in ('results', 'input', 'http_list', 'Http_list'):
        if key in params:
            results = params.get(key)
            break
    results = results or []
    tasks = params.get('tasks') or []
    sector_map = params.get('sector_map') or []
    logic = params.get('logic') or []
    picks = params.get('picks') or []

    # 1) 汇总所有票的K线
    secid_series = {}
    for r in results:
        secid_series.update(_klines_of(r))

    # 2) secid -> 板块
    sec_of = {}
    name_of = {}
    for t in tasks:
        sec_of[t.get('secid')] = t.get('sector')
        name_of[t.get('secid')] = t.get('name')

    # 3) 板块 -> 成分股K线
    #    优先用 sector_map：一只票可能同时属于多个板块（东山精密既是 PCB 又是华为概念），
    #    只按 tasks 一对一映射会把后出现的板块算漏。
    by_sector = {}
    secids_of = {}
    if sector_map:
        for m in sector_map:
            sec = m.get('sector')
            ids = [sid for sid in (m.get('secids') or []) if sid in secid_series]
            secids_of[sec] = ids
            for sid in ids:
                by_sector.setdefault(sec, []).append(secid_series[sid])
    else:
        for secid, s in secid_series.items():
            sec = sec_of.get(secid)
            if sec:
                by_sector.setdefault(sec, []).append(s)

    logic_of = {x.get('sector'): x for x in logic if isinstance(x, dict)}
    pick_of = {x.get('sector'): x for x in picks if isinstance(x, dict)}

    stages = []
    for sec, series in by_sector.items():
        idx = _index_series(series)
        vols = _vol_series(series)
        # 三日振幅 = 逐日「成分股振幅均值」，再取最近 3 日的均值；
        # 不能把所有票的振幅摊平后截尾，否则只剩最后一只票的数据。
        amps = []
        for k in range(min(3, min((len(s['close']) for s in series), default=0)), 0, -1):
            vals = []
            for s in series:
                n = min(len(s['close']), len(s['high']), len(s['low']))
                i = n - k
                if i >= 0 and s['close'][i]:
                    vals.append((s['high'][i] - s['low'][i]) / s['close'][i] * 100)
            if vals:
                amps.append(_mean(vals))

        stage, detail = _classify(idx, vols, amps)
        lg = logic_of.get(sec) or {}
        pk = pick_of.get(sec) or {}

        stages.append({
            'sector': sec,
            'stage': stage,
            'detail': detail,
            'class': lg.get('class'),
            'driver': lg.get('driver'),
            'shovel': lg.get('shovel') or [],
            'score': pk.get('score'),
            'grade': pk.get('grade'),
            'n_stocks': len(series),
            'low_confidence': len(series) < MIN_STOCKS,
            'ret5': round((idx[-1] / idx[-6] - 1) * 100, 2) if len(idx) > 5 else None,
            'ret20': round((idx[-1] / idx[-21] - 1) * 100, 2) if len(idx) > 20 else None,
            'vol_ratio': round(vols[-1], 2) if vols else None,
            'stocks': ([name_of.get(sid) for sid in secids_of.get(sec, [])]
                       if sector_map else
                       [name_of.get(sid) for sid in secid_series if sec_of.get(sid) == sec]),
        })

    # 4) 排序：启动 > 加速 > 分歧 > 震荡 > 退潮 > 数据不足
    order = {'启动': 0, '加速': 1, '分歧': 2, '震荡': 3, '退潮': 4, '数据不足': 5}
    stages.sort(key=lambda x: (order.get(x['stage'], 9), -(x['score'] or 0)))

    good = [x['sector'] for x in stages if x['stage'] in ('启动', '加速')]
    if good:
        summary = '处在启动/加速阶段：' + '、'.join(good)
    elif stages:
        summary = '无板块处在启动/加速阶段，今日不参与'
    else:
        summary = '未取到有效K线，无法判断阶段'

    ret: Output = {
        'stages': stages,
        'n': len(stages),
        'summary': summary,
    }
    return ret
