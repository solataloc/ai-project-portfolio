# -*- coding: utf-8 -*-
"""条目数据结构与校验。

设计原则：入库前必须校验，宁可丢弃也不让半成品流到下游。
一个字段缺失的条目在流程里造成的伤害，远大于少一条。
"""
from dataclasses import dataclass, field, asdict
from typing import List, Optional
import re

# 信任分层：数值越高越可信。用于打分，不用于"是否采集"。
TIER_WEIGHT = {
    "T0": 1.00,   # 一手来源：官方公告、监管机构、企业年报
    "T1": 0.60,   # 权威二手：主流媒体、行业协会
    "T2": 0.30,   # 一般来源：转载、聚合、社交
}

VALID_TIERS = set(TIER_WEIGHT.keys())

_URL_RE = re.compile(r"^https?://[^\s]+$", re.I)


@dataclass
class Item:
    source_id: str
    source_name: str
    tier: str
    url: str
    title: str
    published: str                      # ISO 日期 YYYY-MM-DD
    summary: str = ""
    tags: List[str] = field(default_factory=list)
    # 以下字段由流水线写入
    score: float = 0.0
    dup_of: Optional[str] = None        # 若被判为重复，指向保留条目的 url

    def validate(self) -> List[str]:
        """返回问题列表，空列表表示通过。"""
        errs = []
        if not self.source_id:
            errs.append("source_id 为空")
        if self.tier not in VALID_TIERS:
            errs.append(f"tier 非法: {self.tier}")
        if not _URL_RE.match(self.url or ""):
            errs.append(f"url 非法: {self.url!r}")
        if not (self.title or "").strip():
            errs.append("title 为空")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", self.published or ""):
            errs.append(f"published 非 ISO 日期: {self.published!r}")
        return errs

    def to_dict(self) -> dict:
        return asdict(self)


def coerce(raw: dict, source: dict) -> Item:
    """把源返回的原始 dict 转成 Item。缺字段补默认值，非法值原样保留以便被校验拦下。"""
    return Item(
        source_id=source.get("id", ""),
        source_name=source.get("name", ""),
        tier=source.get("tier", ""),
        url=(raw.get("url") or "").strip(),
        title=(raw.get("title") or "").strip(),
        published=(raw.get("published") or "").strip()[:10],
        summary=(raw.get("summary") or "").strip(),
        tags=list(raw.get("tags") or []),
    )
