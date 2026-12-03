# -*- coding: utf-8 -*-
"""打分与排序。

分数只做一件事：决定同一天的一批条目里，先看哪条。
它不是"重要性判断"，不要拿它当结论用。

构成：信任层级权重 × 时效衰减。
"""
from datetime import date, datetime
from typing import List, Tuple

from models import TIER_WEIGHT, Item

# 半衰期：一条 T1 的新闻，多少天后权重减半
HALF_LIFE_DAYS = 7.0
FLOOR = 0.05


def recency_factor(published: str, today: date = None) -> float:
    """按发布日距今天数做指数衰减，下限 FLOOR，避免旧条目直接归零。"""
    today = today or date.today()
    try:
        d = datetime.strptime(published, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return FLOOR
    days = max((today - d).days, 0)
    f = 0.5 ** (days / HALF_LIFE_DAYS)
    return max(f, FLOOR)


def score_item(item: Item, today: date = None) -> float:
    w = TIER_WEIGHT.get(item.tier, 0.0)
    return round(w * recency_factor(item.published, today), 4)


def rank(items: List[Item], today: date = None) -> List[Item]:
    for it in items:
        it.score = score_item(it, today)
    # 两步：先按时间降序，再稳定按分数降序 -> 分数相同则新的在前，结果可复现
    out = sorted(items, key=lambda x: (x.published, x.url), reverse=True)
    out.sort(key=lambda x: -x.score)
    return out


def filter_min_score(items: List[Item], minimum: float) -> Tuple[List[Item], List[Item]]:
    """低于阈值的不进 feed，但返回出来供调用方记账。不要直接丢弃不说。"""
    keep = [i for i in items if i.score >= minimum]
    drop = [i for i in items if i.score < minimum]
    return keep, drop
