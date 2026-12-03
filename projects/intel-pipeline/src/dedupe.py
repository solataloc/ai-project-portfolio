# -*- coding: utf-8 -*-
"""去重：两条判据，URL 归一后相同，或标题相似度超阈值。

为什么需要两套判据：
- 只看 URL：同一篇稿子被不同站点转载，URL 完全不同，漏判
- 只看标题：标题相近但内容不同的两件事会被误合并（例如"某公司发布 A"与"某公司发布 B"）

所以两套并用：URL 相同直接判重；URL 不同才比标题。

为什么不用 embedding：
这个场景的条目量级是每天几十到几百条，bigram + Jaccard 已经够用；
引入向量模型会带来依赖、成本和不可解释性。被判重时你能一眼看出"是因为这两个标题共有的字太多"，
换成向量就只能说"距离近"——出问题时没法解释。规模上去再说。
"""
import re
from typing import Dict, List, Tuple
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from models import TIER_WEIGHT, Item

TRACKING_PREFIXES = ("utm_", "spm", "from", "ref", "share", "_hsenc", "gclid", "fbclid")


def normalize_url(url: str) -> str:
    """去掉协议、追踪参数、fragment、末尾斜杠，host 小写。用于"是否同一链接"的判据。"""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()

    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
         if not k.lower().startswith(TRACKING_PREFIXES)]
    path = p.path.rstrip("/") or "/"
    return urlunsplit(("", p.netloc.lower(), path, urlencode(sorted(q)), ""))


_CJK = r"\u4e00-\u9fff"


def title_tokens(title: str) -> set:
    """中文按字符 bigram，英文/数字按词。不依赖分词库。"""
    t = (title or "").lower()
    t = re.sub(r"[\s\-—_/|·,，。:：;；!！?？\"'“”‘’()（）\[\]【】]+", " ", t)

    tokens = set(re.findall(r"[a-z0-9]{2,}", t))

    # 中文连续片段 -> bigram
    for seg in re.findall(f"[{_CJK}]+", t):
        if len(seg) == 1:
            tokens.add(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.add(seg[i:i + 2])
    return tokens


def similarity(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _keep_preference(item: Item) -> Tuple:
    """冲突时留谁：先看信任层级，再看发布更早（原始出处优先）。"""
    return (-TIER_WEIGHT.get(item.tier, 0.0), item.published, item.url)


def dedupe(items: List[Item], threshold: float = 0.72) -> Tuple[List[Item], List[dict]]:
    """返回 (保留条目, 合并记录)。

    合并记录不是日志噪音——它回答"少的那些去哪了"，没有它就无法解释数量差异。
    """
    kept: List[Item] = []
    by_url: Dict[str, Item] = {}
    merges: List[dict] = []

    for it in items:
        nurl = normalize_url(it.url)
        if nurl in by_url:
            winner = by_url[nurl]
            loser = it
            # 若新来的更可信，换掉原来的
            if _keep_preference(loser) < _keep_preference(winner):
                kept[kept.index(winner)] = loser
                by_url[nurl] = loser
                winner, loser = loser, winner
            loser.dup_of = winner.url
            merges.append({
                "reason": "url",
                "kept": winner.url,
                "dropped": loser.url,
                "dropped_title": loser.title,
                "similarity": 1.0,
            })
            continue

        # 与已保留条目比标题
        hit = None
        best = 0.0
        for k in kept:
            s = similarity(it.title, k.title)
            if s > best:
                best, hit = s, k

        if hit is not None and best >= threshold:
            # 标题判重也必须遵守"更可信者胜"。
            # 早前的实现这里直接 continue 丢弃新条目，导致 T2 聚合站的稿子
            # 把 T0 官方公告挤掉 —— 由单元测试 test_prefers_higher_tier 抓出。
            if _keep_preference(it) < _keep_preference(hit):
                idx = kept.index(hit)
                kept[idx] = it
                by_url.pop(normalize_url(hit.url), None)
                by_url[nurl] = it
                winner, loser = it, hit
            else:
                winner, loser = hit, it
            loser.dup_of = winner.url
            merges.append({
                "reason": "title",
                "kept": winner.url,
                "dropped": loser.url,
                "dropped_title": loser.title,
                "similarity": round(best, 3),
            })
            continue

        kept.append(it)
        by_url[nurl] = it

    return kept, merges
