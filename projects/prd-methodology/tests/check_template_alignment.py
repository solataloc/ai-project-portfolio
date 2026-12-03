#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
校验一份 .docx 的章节树与表格，是否与 template-skeleton.json 契约一致。

用法：
    # 生成一份符合骨架的样例（用于自测脚本本身是否工作）
    python check_template_alignment.py --make-sample sample.docx

    # 校验
    python check_template_alignment.py --doc sample.docx --skeleton ../examples/template-skeleton.json

    # 附带粗筛：含数值但无来源标注的段落
    python check_template_alignment.py --doc x.docx --skeleton s.json --suspicious

退出码：0 = 通过，1 = 有不一致项，2 = 输入错误。

依赖：python-docx
"""
import argparse
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

try:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn
except ImportError:
    print("缺少依赖：pip install python-docx")
    sys.exit(2)


def iter_block_items(doc):
    """按文档真实顺序交替产出 Paragraph / Table。

    坑：doc.paragraphs 与 doc.tables 是两个独立列表，无法得知某张表
    位于哪一段之后。必须遍历 body 的子元素，否则「表格属于哪一节」
    会全部错记成最后一个标题。
    """
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield Table(child, doc)


# ---------------------------------------------------------------- 读取文档结构

def read_structure(path):
    """返回 {'chapters': [(h1, [h2...])], 'tables': {seq: [cols]}, 'table_sections': {seq: 所在标题}}"""
    doc = Document(path)

    chapters = []           # [(h1_text, [h2_text, ...])]
    cur_h1 = None
    tables = {}             # 表序号 -> 列头
    table_sections = {}     # 表序号 -> 其前最近一个标题文本

    last_heading = ""
    ti = 0
    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            style = (block.style.name or "") if block.style is not None else ""
            text = block.text.strip()
            if not text:
                continue
            if style.startswith("Heading 1"):
                cur_h1 = (text, [])
                chapters.append(cur_h1)
                last_heading = text
            elif style.startswith("Heading 2"):
                if cur_h1 is None:
                    chapters.append(("", []))
                    cur_h1 = chapters[-1]
                cur_h1[1].append(text)
                last_heading = text
            elif style.startswith("Heading"):
                last_heading = text
        else:  # Table
            cols = [c.text.strip() for c in block.rows[0].cells] if block.rows else []
            tables[ti] = cols
            table_sections[ti] = last_heading
            ti += 1

    return {"chapters": chapters, "tables": tables, "table_sections": table_sections}


# ---------------------------------------------------------------- 生成样例

def make_sample(path, skeleton):
    doc = Document()
    for ch in skeleton["chapters"]:
        doc.add_heading(ch["h1"], level=1)
        for h2 in ch["h2"]:
            doc.add_heading(h2, level=2)
            # 在需求类章节下放一张符合契约的表
            for tspec in skeleton["tables"]:
                if tspec["section"] in h2:
                    _add_table(doc, tspec["columns"], rows=2)
    doc.save(path)
    return path


def _add_table(doc, columns, rows=2):
    t = doc.add_table(rows=1 + rows, cols=len(columns))
    for i, c in enumerate(columns):
        t.rows[0].cells[i].text = c
    for r in range(1, 1 + rows):
        for i, _ in enumerate(columns):
            t.rows[r].cells[i].text = f"r{r}c{i}"
    return t


# ---------------------------------------------------------------- 比对

def compare(skel, struct):
    fails, passes = [], []

    want = [(c["h1"], c["h2"]) for c in skel["chapters"]]
    got = struct["chapters"]

    # A1 H1 数量
    if len(want) == len(got):
        passes.append(f"A1 H1 数量一致（{len(want)}）")
    else:
        fails.append(f"A1 H1 数量不一致：期望 {len(want)}，实际 {len(got)}")

    # A2/A3/A4/A5 逐章
    for i in range(min(len(want), len(got))):
        w_h1, w_h2 = want[i]
        g_h1, g_h2 = got[i]
        if w_h1 != g_h1:
            fails.append(f"A3 第{i+1}章标题不一致：期望「{w_h1}」实际「{g_h1}」")
        else:
            passes.append(f"A3 第{i+1}章标题一致")
        if len(w_h2) != len(g_h2):
            fails.append(
                f"A2 「{w_h1}」子节数不一致：期望 {len(w_h2)}（{w_h2}）实际 {len(g_h2)}（{g_h2}）"
            )
        else:
            diff = [k for k in range(len(w_h2)) if w_h2[k] != g_h2[k]]
            if diff:
                for k in diff:
                    fails.append(
                        f"A3 「{w_h1}」第{k+1}子节不一致：期望「{w_h2[k]}」实际「{g_h2[k]}」"
                    )
            else:
                passes.append(f"A2/A3 「{w_h1}」子节 {len(w_h2)} 个且文字一致")

    # B1/B2 表格列数与表头
    specs = skel.get("tables", [])
    for ti, cols in struct["tables"].items():
        sec = struct["table_sections"].get(ti, "")
        match = [s for s in specs if s["section"] in sec]
        if not match:
            fails.append(f"B1 表#{ti}（位于「{sec}」）在骨架中没有对应契约")
            continue
        spec = match[0]
        if len(cols) != len(spec["columns"]):
            fails.append(
                f"B1 「{spec['name']}」列数不一致：期望 {len(spec['columns'])} 实际 {len(cols)}"
            )
        elif cols != spec["columns"]:
            fails.append(f"B2 「{spec['name']}」表头不一致：期望 {spec['columns']} 实际 {cols}")
        else:
            passes.append(f"B1/B2 「{spec['name']}」列数 {len(cols)} 且表头逐字一致")

    return passes, fails


# ---------------------------------------------------------------- 粗筛编造数值

NUM = re.compile(r"(?<!\w)(\d+(?:\.\d+)?)\s*(W|kW|V|A|mA|mm|cm|m|kg|g|s|ms|min|h|℃|°C|%|dB|Hz|kPa|L|mL)\b")
SRC_HINT = re.compile(r"(来源|依据|出处|参照|实测|标准|规范|Q\d+|留痕|推定|默认)")


def scan_suspicious(path):
    doc = Document(path)
    hits = []
    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        if not t:
            continue
        if NUM.search(t) and not SRC_HINT.search(t):
            hits.append((i, t[:110]))
    for ti, t in enumerate(doc.tables):
        for r in t.rows:
            for c in r.cells:
                txt = c.text.strip()
                if NUM.search(txt) and not SRC_HINT.search(txt):
                    hits.append((f"表{ti}", txt[:110]))
                    break
    return hits


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc")
    ap.add_argument("--skeleton")
    ap.add_argument("--make-sample")
    ap.add_argument("--suspicious", action="store_true")
    a = ap.parse_args()

    if a.make_sample:
        if not a.skeleton:
            print("--make-sample 需要同时给 --skeleton")
            return 2
        skel = json.load(open(a.skeleton, encoding="utf-8"))
        out = make_sample(a.make_sample, skel)
        print("已生成样例:", out)
        return 0

    if not a.doc or not a.skeleton:
        print("需要 --doc 与 --skeleton")
        return 2
    if not os.path.exists(a.doc):
        print("文件不存在:", a.doc)
        return 2

    skel = json.load(open(a.skeleton, encoding="utf-8"))
    struct = read_structure(a.doc)
    passes, fails = compare(skel, struct)

    print(f"=== 校验：{os.path.basename(a.doc)} vs {skel['template_name']} ===")
    for p in passes:
        print("  PASS ", p)
    for f in fails:
        print("  FAIL ", f)
    print(f"\n合计 PASS={len(passes)} FAIL={len(fails)}")

    if a.suspicious:
        hits = scan_suspicious(a.doc)
        print(f"\n=== 粗筛：含数值但无来源标注的段落 {len(hits)} 条 ===")
        for loc, txt in hits[:30]:
            print(f"  [{loc}] {txt}")

    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
