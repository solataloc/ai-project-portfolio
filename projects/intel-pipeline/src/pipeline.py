# -*- coding: utf-8 -*-
"""流水线主流程：源 -> 条目 -> 校验 -> 去重 -> 打分 -> feed.json

设计要点（全部来自真实踩坑）：
1. 每个阶段都打印数量。任何"悄悄少了 N 条"都必须立刻可见。
2. 校验失败的条目单独落盘，不静默丢。
3. 去重记录单独落盘，回答"少的那些去哪了"。
4. 任何源整体失败 -> 非零退出码，不产出半成品 feed。
"""
import argparse
import json
import os
import sys
from datetime import date

from dedupe import dedupe
from rank import filter_min_score, rank
from sources import load_sources


def run(data_dir: str, out_dir: str, threshold: float, min_score: float,
        today: date = None, verbose: bool = True) -> dict:
    cfg_path = os.path.join(data_dir, "sources.json")
    sources = load_sources(cfg_path)

    raw_items = []
    source_stats = []
    for s in sources:
        items = s.items()
        source_stats.append({"id": s.id, "name": s.name, "tier": s.tier, "count": len(items)})
        raw_items.extend(items)

    # 1. 校验
    valid, invalid = [], []
    for it in raw_items:
        errs = it.validate()
        if errs:
            invalid.append({"source_id": it.source_id, "title": it.title,
                            "url": it.url, "errors": errs})
        else:
            valid.append(it)

    # 2. 去重
    kept, merges = dedupe(valid, threshold=threshold)

    # 3. 打分排序
    ranked = rank(kept, today=today)

    # 4. 低分过滤
    final, dropped = filter_min_score(ranked, min_score)

    feed = {
        "generated_at": (today or date.today()).isoformat(),
        "stats": {
            "sources": len(sources),
            "raw": len(raw_items),
            "invalid": len(invalid),
            "after_dedupe": len(kept),
            "merged": len(merges),
            "below_min_score": len(dropped),
            "published": len(final),
        },
        "sources": source_stats,
        "items": [i.to_dict() for i in final],
    }

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "feed.json"), "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, indent=1)
    # 同时写一份 feed.js：让静态看板能直接双击打开（file:// 下 fetch 会被 CORS 拦）
    with open(os.path.join(out_dir, "feed.js"), "w", encoding="utf-8") as f:
        f.write("window.__FEED__ = ")
        json.dump(feed, f, ensure_ascii=False, indent=1)
        f.write(";\n")
    with open(os.path.join(out_dir, "merge_log.json"), "w", encoding="utf-8") as f:
        json.dump(merges, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "invalid_log.json"), "w", encoding="utf-8") as f:
        json.dump(invalid, f, ensure_ascii=False, indent=1)

    if verbose:
        st = feed["stats"]
        print("=== 流水线统计 ===")
        for s in source_stats:
            print(f"  源 {s['id']:10s} {s['name']:22s} {s['tier']}  {s['count']:3d} 条")
        print(f"  原始条目      {st['raw']}")
        print(f"  校验失败      {st['invalid']}")
        print(f"  去重合并      {st['merged']}")
        print(f"  低分过滤      {st['below_min_score']}")
        print(f"  最终输出      {st['published']}")
        # 数量对账：必须成立，否则说明有环节在静默吞数据
        lhs = st["published"]
        rhs = st["raw"] - st["invalid"] - st["merged"] - st["below_min_score"]
        print(f"  对账 {st['raw']} - {st['invalid']} - {st['merged']} - "
              f"{st['below_min_score']} = {rhs}  期望 {lhs}  "
              f"{'OK' if lhs == rhs else '!! 不一致'}")
        if lhs != rhs:
            raise AssertionError("数量对账失败，流水线有静默丢失")
        print(f"  输出目录      {out_dir}")

    return feed


def main(argv=None):
    ap = argparse.ArgumentParser(description="多源情报采集流水线（离线演示版）")
    ap.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "..", "data"),
                    help="数据目录（含 sources.json）")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "site"),
                    help="输出目录")
    ap.add_argument("--threshold", type=float, default=0.72, help="标题判重阈值")
    ap.add_argument("--min-score", type=float, default=0.10, help="最低分，低于则不进 feed")
    ap.add_argument("--today", default=None, help="基准日 YYYY-MM-DD，默认今天（便于测试复现）")
    a = ap.parse_args(argv)

    today = date.fromisoformat(a.today) if a.today else None
    try:
        run(os.path.abspath(a.data), os.path.abspath(a.out), a.threshold, a.min_score, today)
    except Exception as e:
        print(f"!! 流水线失败：{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
