#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""核心测试。

优先测三类东西：
1. 日期解析——错了不会报错，只会静默算出错误的截止日，是最危险的错
2. 幂等——提醒重复发是这类工具最常见的事故
3. 状态机——非法状态必须炸，不能静默写入
"""
import os
import sys
import tempfile
import unittest
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "src"))
sys.path.insert(0, SRC)

import db                                  # noqa: E402
import extract as ex                       # noqa: E402
import daemon                              # noqa: E402
from notifier import DryRunNotifier, ConsoleNotifier   # noqa: E402


THU = date(2026, 10, 22)   # 2026-10-22 是周四


class TestParseDate(unittest.TestCase):
    def test_cn_date(self):
        self.assertEqual(ex.parse_date("10月25日前提交", THU), "2026-10-25")

    def test_iso_date(self):
        self.assertEqual(ex.parse_date("截止 2026-11-03", THU), "2026-11-03")

    def test_next_week(self):
        """下周三 = 下个自然周的周三 = 10-28。这个算错过一次，必须锁死。"""
        self.assertEqual(ex.parse_date("下周三前给出结论", THU), "2026-10-28")

    def test_this_week(self):
        # 周四所在周的周五是 10-23
        self.assertEqual(ex.parse_date("本周五完成", THU), "2026-10-23")

    def test_bare_weekday_past_rolls_to_next(self):
        # 周四提到"周三"（已过）应理解为下周 10-28
        self.assertEqual(ex.parse_date("周三前", THU), "2026-10-28")

    def test_bare_weekday_future(self):
        # 周四提到"周五"应理解为本周 10-23
        self.assertEqual(ex.parse_date("周五前", THU), "2026-10-23")

    def test_relative(self):
        self.assertEqual(ex.parse_date("明天反馈", THU), "2026-10-23")
        self.assertEqual(ex.parse_date("后天反馈", THU), "2026-10-24")

    def test_none_when_absent(self):
        self.assertIsNone(ex.parse_date("下周评审的材料", THU))

    def test_invalid_no_crash(self):
        self.assertIsNone(ex.parse_date("13月45日", THU))


class TestExtract(unittest.TestCase):
    def test_basic(self):
        r = ex.extract("- 甲：负责整理清单，10月25日前提交", THU)
        self.assertEqual(len(r.drafts), 1)
        d = r.drafts[0]
        self.assertEqual(d.owner, "甲")
        self.assertEqual(d.due_date, "2026-10-25")

    def test_markdown_bullet_stripped(self):
        """列表符不剥掉会让行首锚点失配，负责人全军覆没。"""
        for prefix in ("- ", "* ", "1. "):
            r = ex.extract(f"{prefix}乙：负责跟进问题", THU)
            self.assertEqual(len(r.drafts), 1, f"前缀 {prefix!r} 导致抽取失败")

    def test_at_owner(self):
        r = ex.extract("@丙 负责输出文档，10月28日完成", THU)
        self.assertEqual(len(r.drafts), 1)
        self.assertEqual(r.drafts[0].owner, "丙")
        self.assertNotIn("@", r.drafts[0].title, "标题里不应残留 @ 标记")

    def test_stop_name_not_owner(self):
        r = ex.extract("备注：负责整理材料", THU)
        self.assertEqual(len(r.drafts), 0, "结构词被误当成负责人")

    def test_no_owner_reported(self):
        r = ex.extract("需要有人对接法务确认授权条款", THU)
        self.assertEqual(len(r.drafts), 0)
        self.assertEqual(len(r.no_owner_lines), 1, "缺负责人的行必须单独报出来")

    def test_ack_not_task(self):
        r = ex.extract("乙：收到", THU)
        self.assertEqual(len(r.drafts), 0, "纯应答不应被当成任务")

    def test_source_sentence_preserved(self):
        line = "- 甲：负责整理版本上线清单，10月25日前提交"
        r = ex.extract(line, THU)
        self.assertEqual(r.drafts[0].source_sentence, line, "原话必须逐字保留以便回溯")

    def test_every_draft_has_source(self):
        text = open(os.path.join(HERE, "..", "data", "sample_minutes.txt"),
                    encoding="utf-8").read()
        r = ex.extract(text, THU)
        self.assertGreater(len(r.drafts), 0)
        for d in r.drafts:
            self.assertTrue(d.source_sentence.strip(), "存在没有原话依据的任务")
            self.assertTrue(d.owner.strip())


class TestDbAndDaemon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mtt_test_")
        self.dbp = os.path.join(self.tmp, "t.db")
        db.init_db(self.dbp)

    def test_status_machine_rejects_bad(self):
        with db.session(self.dbp) as conn:
            tid = db.add_task(conn, "任务", "甲", "2026-10-20")
        with db.session(self.dbp) as conn:
            with self.assertRaises(ValueError):
                db.set_status(conn, tid, "finished")   # 非法状态必须炸

    def test_reminder_idempotent(self):
        with db.session(self.dbp) as conn:
            tid = db.add_task(conn, "任务", "甲", "2026-10-20")
            self.assertTrue(db.mark_reminded(conn, tid, "overdue"))
            self.assertFalse(db.mark_reminded(conn, tid, "overdue"), "同一级别不能提醒两次")

    def test_scan_twice_only_sends_once(self):
        with db.session(self.dbp) as conn:
            db.add_task(conn, "已逾期任务", "甲", "2026-10-20")
        n = DryRunNotifier(os.path.join(self.tmp, "r.json"))
        r1 = daemon.scan_once(self.dbp, n, as_of=THU, verbose=False)
        r2 = daemon.scan_once(self.dbp, n, as_of=THU, verbose=False)
        self.assertEqual(r1["sent"], 1)
        self.assertEqual(r2["sent"], 0, "第二次扫描不应重复发送")
        self.assertEqual(r2["skipped"], 1)

    def test_done_task_not_reminded(self):
        with db.session(self.dbp) as conn:
            tid = db.add_task(conn, "已完成任务", "甲", "2026-10-20")
            db.set_status(conn, tid, "done")
        n = ConsoleNotifier()
        r = daemon.scan_once(self.dbp, n, as_of=THU, verbose=False)
        self.assertEqual(r["sent"], 0, "已完成任务不应被提醒")

    def test_no_due_not_reminded(self):
        with db.session(self.dbp) as conn:
            db.add_task(conn, "无日期任务", "甲", None)
        r = daemon.scan_once(self.dbp, ConsoleNotifier(), as_of=THU, verbose=False)
        self.assertEqual(r["sent"], 0, "没有截止日期的任务不应被当作逾期")

    def test_future_task_not_reminded(self):
        with db.session(self.dbp) as conn:
            db.add_task(conn, "未来任务", "甲", "2026-12-01")
        r = daemon.scan_once(self.dbp, ConsoleNotifier(), as_of=THU, verbose=False)
        self.assertEqual(r["sent"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
