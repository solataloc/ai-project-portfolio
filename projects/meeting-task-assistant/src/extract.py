# -*- coding: utf-8 -*-
"""从会议纪要文本里抽取任务。

关键取舍：**用规则，不用模型。**

理由不是"规则更准"，而是错的方式不同：
- 模型漏抽：你说不出它漏了什么，因为看起来都抽全了
- 规则漏抽：跑一遍就知道匹配了几条，漏的能对着原文人工补

宁可漏、不可错，且漏必须可见。所以本模块强制返回 matched_lines 与
unmatched_lines，让"原文里哪几句没被抽成任务"始终摆在眼前。

抽取三要素：负责人、动作、截止日期。缺负责人的不算任务（无法追踪）。
截止日期缺了仍然入库，但标 no_due，由人去补——不猜。
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import List, Optional

# 负责人：@某人 或 「某人：」开头
# 名字长度允许 1 字（纪要里常用"甲/乙/丙"做匿名代号），但要用停用词挡住"备注："这类结构词
OWNER_AT = re.compile(r"@([\u4e00-\u9fa5A-Za-z]{1,8})")
OWNER_COLON = re.compile(r"^\s*([\u4e00-\u9fa5]{1,4})\s*[:：]")
STOP_NAMES = {
    "备注", "注意", "结论", "补充", "讨论", "参会", "说明", "其他", "其它",
    "总结", "决定", "问题", "风险", "待办", "事项", "议题", "原因", "背景",
}

# 动作关键词：出现才认为是"要做的事"，而非纯讨论
ACTION_WORDS = [
    "负责", "跟进", "完成", "输出", "整理", "同步", "确认", "推进", "安排",
    "核对", "提交", "汇总", "评审", "对接", "落地", "准备", "提供", "更新",
]

# 日期：10月25日 / 10-25 / 10/25 / 2026-10-25 / 本周五 / 下周三 / 明天
DATE_CN = re.compile(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]")
DATE_DASH = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
DATE_SLASH = re.compile(r"(?<!\d)(\d{1,2})[/-](\d{1,2})(?!\d)")
DATE_WEEK = re.compile(r"(本|下)?\s*周([一二三四五六日天])")
DATE_REL = re.compile(r"(今天|明天|后天)")

WEEKDAY = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}


@dataclass
class Draft:
    title: str
    owner: str
    due_date: Optional[str]
    source_sentence: str


@dataclass
class ExtractResult:
    drafts: List[Draft] = field(default_factory=list)
    matched_lines: List[str] = field(default_factory=list)
    unmatched_lines: List[str] = field(default_factory=list)
    no_owner_lines: List[str] = field(default_factory=list)


def parse_date(text: str, today: date) -> Optional[str]:
    """解析截止日期。解析不出返回 None，绝不猜一个。"""
    m = DATE_DASH.search(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return None

    m = DATE_CN.search(text)
    if m:
        y = today.year
        mo, d = int(m.group(1)), int(m.group(2))
        # 跨年：如果算出来的日期比今天早 60 天以上，认为说的是明年
        try:
            cand = date(y, mo, d)
        except ValueError:
            return None
        if (today - cand).days > 60:
            try:
                cand = date(y + 1, mo, d)
            except ValueError:
                return None
        return cand.isoformat()

    m = DATE_WEEK.search(text)
    if m:
        prefix, wd = m.group(1), m.group(2)
        target = WEEKDAY[wd]
        monday = today - timedelta(days=today.weekday())
        if prefix == "下":
            cand = monday + timedelta(days=7 + target)
        elif prefix == "本":
            cand = monday + timedelta(days=target)
        else:
            # 没写本/下：本周该日还没到就算本周，已过则算下周
            cand = monday + timedelta(days=target)
            if cand < today:
                cand += timedelta(days=7)
        return cand.isoformat()

    m = DATE_REL.search(text)
    if m:
        plus = {"今天": 0, "明天": 1, "后天": 2}[m.group(1)]
        return (today + timedelta(days=plus)).isoformat()

    m = DATE_SLASH.search(text)
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        try:
            cand = date(today.year, mo, d)
        except ValueError:
            return None
        if (today - cand).days > 60:
            try:
                cand = date(today.year + 1, mo, d)
            except ValueError:
                return None
        return cand.isoformat()

    return None


def _clean_title(line: str, owner: str) -> str:
    t = line
    t = re.sub(r"@[\u4e00-\u9fa5A-Za-z]{1,8}", "", t)
    if t.startswith(owner):
        t = t[len(owner):]
    t = t.lstrip(":： ,，、-—")
    # 去掉常见前缀词，保留动作主体
    t = re.sub(r"^(请|需要|要|记得|记得要|安排)", "", t).strip()
    return t.strip(" 。；;，,")


def extract(text: str, today: date = None) -> ExtractResult:
    today = today or date.today()
    res = ExtractResult()

    for raw in text.splitlines():
        raw_line = raw.strip()
        if not raw_line:
            continue
        # 剥掉 markdown 列表符与序号：`- 甲：负责…` 里的 `- ` 会让行首锚点失效
        line = re.sub(r"^[-*+]\s+", "", raw_line)
        line = re.sub(r"^\d+[.)]\s+", "", line).strip()
        # 跳过明显不是任务的（标题、纯符号）
        if len(line) < 6 or line.startswith("#"):
            continue

        m_owner = OWNER_AT.search(line) or OWNER_COLON.match(line)
        if m_owner and m_owner.group(1) in STOP_NAMES:
            m_owner = None
        has_action = any(w in line for w in ACTION_WORDS)
        has_date = parse_date(line, today) is not None

        if not m_owner:
            if has_action:
                res.no_owner_lines.append(line)
            else:
                res.unmatched_lines.append(line)
            continue

        owner = m_owner.group(1)
        if not has_action:
            # 有负责人但没动作词：多半是"某某：收到"这类应答，不算任务
            res.unmatched_lines.append(line)
            continue

        title = _clean_title(line, owner)
        if not title:
            res.unmatched_lines.append(line)
            continue

        res.drafts.append(Draft(
            title=title,
            owner=owner,
            due_date=parse_date(line, today),
            source_sentence=raw_line,   # 存原始行，保证可回溯到纪要原文
        ))
        res.matched_lines.append(line)

    return res


def report(res: ExtractResult) -> str:
    """把抽取结果说清楚。这个输出本身就是交付物的一部分。"""
    lines = []
    lines.append(f"抽出任务 {len(res.drafts)} 条")
    with_due = sum(1 for d in res.drafts if d.due_date)
    lines.append(f"  其中带明确截止日期 {with_due} 条，待补 {len(res.drafts) - with_due} 条")
    if res.no_owner_lines:
        lines.append(f"有动作但没写负责人 {len(res.no_owner_lines)} 条（未入库，需人工指定）")
        for l in res.no_owner_lines:
            lines.append(f"    · {l}")
    if res.unmatched_lines:
        lines.append(f"未识别为任务 {len(res.unmatched_lines)} 条（可能只是讨论）")
        for l in res.unmatched_lines[:8]:
            lines.append(f"    · {l}")
    return "\n".join(lines)
