#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""反例测试：故意把文档改坏，校验器必须报 FAIL。

这是本脚本的存在理由——只测"好文档能过"等于没测。
一个不能报错的校验器，会让所有人误以为格式是对的。

用法：python test_negative.py
退出码：0 = 三处破坏全部被抓到；1 = 有漏检
"""
import json
import os
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from docx import Document

import check_template_alignment as C


SKEL = os.path.join(HERE, "..", "examples", "template-skeleton.json")


def build_broken(path, skel):
    """生成一份故意违反契约的文档。"""
    doc = Document()

    # 破坏 1：第 3 章凭空加一个子节（骨架里 3 章应为空）
    # 破坏 2：5.1 的功能需求表，表头把「需求名称」改成「需求标题」
    # 破坏 3：5.2 的性能需求表，少一列（5 列 → 4 列）
    for ch in skel["chapters"]:
        doc.add_heading(ch["h1"], level=1)
        h2s = list(ch["h2"])
        if ch["h1"].startswith("3 "):
            h2s = ["3.1 不该存在的子节"]
        for h2 in h2s:
            doc.add_heading(h2, level=2)
            for tspec in skel["tables"]:
                if tspec["section"] not in h2:
                    continue
                cols = list(tspec["columns"])
                if "5.1" in h2:
                    cols = ["需求标题" if c == "需求名称" else c for c in cols]
                if "5.2" in h2:
                    cols = cols[:-1]
                t = doc.add_table(rows=2, cols=len(cols))
                for i, c in enumerate(cols):
                    t.rows[0].cells[i].text = c
    doc.save(path)
    return path


def main():
    skel = json.load(open(SKEL, encoding="utf-8"))
    # 输出到临时目录：不污染仓库，也避免同名 docx 被占用导致 PermissionError
    tmpdir = tempfile.mkdtemp(prefix="prd_neg_")
    bad = os.path.join(tmpdir, "bad.docx")
    build_broken(bad, skel)

    struct = C.read_structure(bad)
    passes, fails = C.compare(skel, struct)

    print(f"=== 反例校验：{os.path.basename(bad)} ===")
    for f in fails:
        print("  FAIL ", f)
    print(f"\nPASS={len(passes)} FAIL={len(fails)}")

    joined = " ".join(fails)
    checks = {
        "抓到「第3章凭空多出子节」": "3 术语和定义" in joined or "子节数不一致" in joined,
        "抓到「表头被改写」": "表头不一致" in joined or "需求标题" in joined,
        "抓到「表少一列」": "列数不一致" in joined,
    }
    print("\n=== 漏检检查 ===")
    ok = True
    for k, v in checks.items():
        print(f"  {'PASS' if v else 'MISS'}  {k}")
        ok = ok and v

    print("\n结论：", "三处破坏全部抓到" if ok else "存在漏检，校验器不可靠")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
