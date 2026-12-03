#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""流水线单元测试。用标准库 unittest，不引 pytest。

重点测"会出错的地方"，不测"正常路径能不能跑"：
- 追踪参数是否真的被剥掉
- 转载标题能不能被抓到
- 冲突时是否真的留下更可信的那条
- 数量对账恒等式是否恒成立（这是防静默丢失的唯一机器判据）
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "src"))
sys.path.insert(0, SRC)

from models import Item, TIER_WEIGHT                      # noqa: E402
from dedupe import normalize_url, similarity, dedupe      # noqa: E402
from rank import recency_factor, score_item               # noqa: E402
import pipeline                                            # noqa: E402
from datetime import date                                  # noqa: E402


def mk(url, title, tier="T1", published="2026-10-21"):
    return Item(source_id="s", source_name="S", tier=tier, url=url,
                title=title, published=published)


class TestNormalizeUrl(unittest.TestCase):
    def test_strip_tracking(self):
        a = normalize_url("https://example.com/x?utm_source=a&utm_medium=b")
        b = normalize_url("https://example.com/x")
        self.assertEqual(a, b)

    def test_keep_meaningful_query(self):
        a = normalize_url("https://example.com/x?id=7")
        b = normalize_url("https://example.com/x")
        self.assertNotEqual(a, b, "有意义的查询参数不应被剥掉")

    def test_trailing_slash_and_case(self):
        self.assertEqual(normalize_url("https://Example.COM/X/"),
                         normalize_url("https://example.com/X"))

    def test_fragment_dropped(self):
        self.assertEqual(normalize_url("https://example.com/x#part2"),
                         normalize_url("https://example.com/x"))


class TestSimilarity(unittest.TestCase):
    def test_identical(self):
        self.assertAlmostEqual(similarity("Acme 发布路线图", "Acme 发布路线图"), 1.0)

    def test_repost_prefix(self):
        s = similarity("Acme 发布第四季度产品路线图", "【转载】Acme 发布第四季度产品路线图")
        self.assertGreater(s, 0.72, f"转载标题应被判重，实际相似度 {s}")

    def test_unrelated(self):
        s = similarity("Acme 发布路线图", "Contoso 完成 B 轮融资")
        self.assertLess(s, 0.2, f"无关标题相似度过高：{s}")

    def test_empty_safe(self):
        self.assertEqual(similarity("", "abc"), 0.0)


class TestDedupe(unittest.TestCase):
    def test_url_duplicate(self):
        items = [
            mk("https://e.com/a", "标题一"),
            mk("https://e.com/a?utm_source=x", "标题一"),
        ]
        kept, merges = dedupe(items)
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(merges), 1)
        self.assertEqual(merges[0]["reason"], "url")

    def test_prefers_higher_tier(self):
        """同一篇稿子，T0 与 T2 都有时，留下的必须是 T0。"""
        items = [
            mk("https://agg.com/1", "Acme 发布第四季度产品路线图", tier="T2"),
            mk("https://acme.com/1", "Acme 发布第四季度产品路线图", tier="T0"),
        ]
        kept, _ = dedupe(items)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].tier, "T0", "重复时未优先保留更可信来源")

    def test_keeps_distinct(self):
        items = [mk("https://e.com/a", "标题一"), mk("https://e.com/b", "完全不同的另一件事")]
        kept, merges = dedupe(items)
        self.assertEqual(len(kept), 2)
        self.assertEqual(merges, [])

    def test_merge_log_explains(self):
        items = [mk("https://e.com/a", "标题一"), mk("https://e.com/a", "标题一")]
        _, merges = dedupe(items)
        for m in merges:
            self.assertIn("kept", m)
            self.assertIn("dropped", m)
            self.assertIn("reason", m)


class TestRank(unittest.TestCase):
    def test_tier_beats_tier(self):
        today = date(2026, 10, 22)
        t0 = mk("https://e.com/a", "标题", tier="T0", published="2026-10-22")
        t2 = mk("https://e.com/b", "标题", tier="T2", published="2026-10-22")
        self.assertGreater(score_item(t0, today), score_item(t2, today))

    def test_recency_decays(self):
        today = date(2026, 10, 22)
        new = recency_factor("2026-10-22", today)
        old = recency_factor("2026-09-01", today)
        self.assertGreater(new, old)
        self.assertGreater(old, 0, "旧条目不应归零，否则会被静默过滤掉")

    def test_bad_date_no_crash(self):
        self.assertGreater(recency_factor("", date(2026, 10, 22)), 0)


class TestPipelineReconcile(unittest.TestCase):
    """核心：数量对账必须恒成立。这是"没有静默丢数据"的唯一机器证明。"""

    def test_reconcile_identity(self):
        data = os.path.normpath(os.path.join(HERE, "..", "data"))
        out = os.path.normpath(os.path.join(HERE, "_tmp_out"))
        feed = pipeline.run(data, out, threshold=0.72, min_score=0.10,
                            today=date(2026, 10, 22), verbose=False)
        st = feed["stats"]
        self.assertEqual(
            st["raw"] - st["invalid"] - st["merged"] - st["below_min_score"],
            st["published"],
            f"数量对账失败：{st}",
        )
        self.assertEqual(len(feed["items"]), st["published"])

    def test_invalid_items_are_logged(self):
        data = os.path.normpath(os.path.join(HERE, "..", "data"))
        out = os.path.normpath(os.path.join(HERE, "_tmp_out"))
        feed = pipeline.run(data, out, threshold=0.72, min_score=0.10,
                            today=date(2026, 10, 22), verbose=False)
        self.assertGreater(feed["stats"]["invalid"], 0, "示例数据里有非法条目，应被拦下")
        self.assertGreater(feed["stats"]["merged"], 0, "示例数据里有重复条目，应被合并")

    def test_feed_schema(self):
        data = os.path.normpath(os.path.join(HERE, "..", "data"))
        out = os.path.normpath(os.path.join(HERE, "_tmp_out"))
        feed = pipeline.run(data, out, threshold=0.72, min_score=0.10,
                            today=date(2026, 10, 22), verbose=False)
        for it in feed["items"]:
            for k in ("source_id", "tier", "url", "title", "published", "score"):
                self.assertIn(k, it, f"feed 条目缺少字段 {k}")
            self.assertIn(it["tier"], TIER_WEIGHT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
