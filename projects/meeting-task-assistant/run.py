# -*- coding: utf-8 -*-
"""CLI 入口：把一份会议纪要抽成任务并入库。

刻意先打印抽取报告再入库，且入库前不做任何"智能补全"：
漏抽的任务会出现在报告的未识别列表里，由人决定要不要手工补。
"""
import argparse
import os
import sys
from datetime import date

# run.py 位于项目根，模块在 src/ 下
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import db
import extract as ex


def main(argv=None):
    here = __file__.rsplit("src", 1)[0]
    ap = argparse.ArgumentParser(description="从会议纪要抽取任务")
    ap.add_argument("--minutes", required=True, help="纪要文本文件路径")
    ap.add_argument("--meeting", default=None, help="会议标识，默认用文件名")
    ap.add_argument("--db", default=here + "data/tasks.db")
    ap.add_argument("--today", default=None, help="基准日 YYYY-MM-DD（影响相对日期解析）")
    ap.add_argument("--dry", action="store_true", help="只抽取不写库")
    ap.add_argument("--owner", default=None, help="只导入某个负责人的任务")
    a = ap.parse_args(argv)

    if not os.path.exists(a.minutes):
        print(f"!! 文件不存在：{a.minutes}", file=sys.stderr)
        return 2

    today = date.fromisoformat(a.today) if a.today else date.today()
    text = open(a.minutes, encoding="utf-8").read()
    meeting = a.meeting or os.path.splitext(os.path.basename(a.minutes))[0]

    res = ex.extract(text, today=today)
    print(f"=== 抽取报告（会议：{meeting}，基准日 {today}）===")
    print(ex.report(res))
    print()

    drafts = res.drafts
    if a.owner:
        drafts = [d for d in drafts if d.owner == a.owner]
        print(f"按负责人过滤，保留 {len(drafts)} 条\n")

    if a.dry:
        print("--dry：未写库")
        for d in drafts:
            print(f"  {d.owner:6s} {d.due_date or '待补':12s} {d.title}")
        return 0

    db.init_db(a.db)
    added = 0
    with db.session(a.db) as conn:
        for d in drafts:
            db.add_task(conn, d.title, d.owner, d.due_date,
                        meeting=meeting, source_sentence=d.source_sentence)
            added += 1
    print(f"已入库 {added} 条 -> {a.db}")
    with db.session(a.db) as conn:
        print("当前统计：", db.stats(conn))
    return 0


if __name__ == "__main__":
    sys.exit(main())
