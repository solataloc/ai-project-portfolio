# -*- coding: utf-8 -*-
"""到期扫描守护进程。

两个细节决定了这东西能不能长期跑：

1. **幂等**：同一任务同一级别只提醒一次。靠 reminder_log 的 UNIQUE 约束，
   不是靠内存标志位——进程重启、多进程并发都不会重复打扰。
2. **失败不自杀**：单条提醒发送失败只记日志继续，不能因为一个渠道挂了导致
   整个守护进程退出（那样你会以为它在跑，其实早就死了）。
"""
import argparse
import sys
import time
import traceback
from datetime import date, datetime

import db
from notifier import build


LEVEL_DUE_SOON = "due_soon"   # 今天到期
LEVEL_OVERDUE = "overdue"     # 已过期


def scan_once(db_path: str, notifier, as_of: date = None, verbose: bool = True) -> dict:
    as_of = as_of or date.today()
    sent, skipped, failed = 0, 0, 0

    with db.session(db_path) as conn:
        rows = db.due_tasks(conn, as_of)
        for t in rows:
            level = LEVEL_OVERDUE if t["due_date"] < as_of.isoformat() else LEVEL_DUE_SOON
            if db.already_reminded(conn, t["id"], level):
                skipped += 1
                continue
            title = f"{'已逾期' if level == LEVEL_OVERDUE else '今日到期'}：{t['title']}"
            body = (
                f"负责人：{t['owner']}\n"
                f"截止日期：{t['due_date']}\n"
                f"来源会议：{t['meeting'] or '未记录'}\n"
                f"原话：{t['source_sentence'] or '未记录'}\n"
            )
            try:
                ok = notifier.send(title, body)
            except Exception as e:
                failed += 1
                print(f"!! 提醒失败 task#{t['id']}：{type(e).__name__}: {e}")
                continue
            if ok:
                # 只有真发出去才记；发失败不记，下次还会重试
                if db.mark_reminded(conn, t["id"], level):
                    sent += 1
            else:
                failed += 1

    res = {"as_of": as_of.isoformat(), "candidates": len(rows),
           "sent": sent, "skipped": skipped, "failed": failed}
    if verbose:
        print(f"=== 扫描 {res['as_of']} ===")
        print(f"  到期候选 {res['candidates']} / 新发 {sent} / 已提醒过 {skipped} / 失败 {failed}")
        if failed:
            print("  !! 有提醒未发出，下次扫描会重试")
    return res


def main(argv=None):
    here = __file__.rsplit("src", 1)[0]
    ap = argparse.ArgumentParser(description="到期任务扫描")
    ap.add_argument("--db", default=here + "data/tasks.db")
    ap.add_argument("--channel", default="dry-run", choices=["dry-run", "console"])
    ap.add_argument("--dry-out", default=here + "data/reminders.json")
    ap.add_argument("--today", default=None, help="基准日 YYYY-MM-DD（便于测试）")
    ap.add_argument("--once", action="store_true", help="只跑一次")
    ap.add_argument("--interval", type=int, default=300, help="常驻模式扫描间隔（秒）")
    a = ap.parse_args(argv)

    db.init_db(a.db)
    notifier = build(a.channel, a.dry_out if a.channel == "dry-run" else None)
    as_of = date.fromisoformat(a.today) if a.today else None

    if a.once:
        r = scan_once(a.db, notifier, as_of)
        return 0 if r["failed"] == 0 else 1

    print(f"守护进程启动，间隔 {a.interval}s，渠道 {notifier.name}，Ctrl+C 退出")
    try:
        while True:
            try:
                scan_once(a.db, notifier, as_of)
            except Exception:
                # 单次扫描异常不能让进程死掉
                print("!! 本轮扫描异常：")
                traceback.print_exc()
            time.sleep(a.interval)
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
