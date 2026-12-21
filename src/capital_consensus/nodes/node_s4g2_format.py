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
节点：S4-G2 结果整理
类型：代码节点
位置：S4-G 搜索(插件) → 【本节点】 → S4-H 大模型

作用
    把搜索插件返回的结果数组压平成一段可读文本，喂给大模型。
    不压平的话，一堆嵌套 JSON 既费 token，模型也容易读串。

输入
    results : Object | Array    ← S4-G 搜索的输出

输出
    news : String    形如「1. 标题｜来源 时间\n   摘要」
    hits : Integer   实际整理出的条数

关于返回结构
    头条搜索实际返回：
        {"news": [ {"title","summary","media_name","time","url","cover","categories"}, ... ]}
    其他插件可能是 {"data": {"doc_results": [...]}}，下面的取值做了兜底。
"""

# ==================== 可调 ====================
MAX_ITEMS = 8          # 最多整理几条
DEDUP_PREFIX = 40      # 摘要前 N 字相同视为重复，去重
# ==============================================


def _pick(d, keys, default=''):
    for k in keys:
        v = d.get(k)
        if v:
            return v
    return default


async def main(args: Args) -> Output:
    params = args.params

    # 输入参数名在不同版本里可能被改成 input / news，这里按顺序取第一个存在的
    res = None
    for key in ('results', 'input', 'news', 'data'):
        if key in params:
            res = params.get(key)
            break

    # 一层层剥开可能的包裹
    items = []
    if isinstance(res, list):
        items = res
    elif isinstance(res, dict):
        data = res.get('data') if isinstance(res.get('data'), dict) else res
        for key in ('news', 'doc_results', 'results', 'list', 'items', 'data'):
            v = data.get(key) if isinstance(data, dict) else None
            if isinstance(v, list):
                items = v
                break

    lines = []
    used = 0
    seen = set()
    for i, it in enumerate(items[:MAX_ITEMS], 1):
        if not isinstance(it, dict):
            lines.append(f'{i}. {it}')
            continue

        title = _pick(it, ('title', 'name', 'headline'))
        summary = _pick(it, ('summary', 'abstract', 'snippet', 'digest', 'content', 'desc'))
        src = _pick(it, ('media_name', 'source', 'site', 'author', 'media'))
        when = _pick(it, ('time', 'publish_time', 'date', 'datetime', 'ptime'))

        if not title and not summary:
            continue

        # 同一篇稿子常被不同媒体同时转发，摘要开头相同就判重
        key = str(summary)[:DEDUP_PREFIX]
        if key and key in seen:
            continue
        seen.add(key)

        used += 1
        head = f'{used}. {title}'
        if src or when:
            head += f'｜{src} {when}'.rstrip()
        lines.append(head)
        if summary:
            lines.append('   ' + str(summary).replace('\n', ' ')[:200])

    ret: Output = {
        'news': '\n'.join(lines) if lines else '（未检索到相关信息）',
        'hits': used,
    }
    return ret
