# -*- coding: utf-8 -*-
"""最小 Web 界面。用标准库 http.server，不引 Flask。

为什么不用框架：这个工具的界面只有"看列表 + 点完成"两个动作，
为它引入一个 Web 框架，收益是省 30 行代码，代价是别人多装一个依赖。

界面刻意做得朴素。它要解决的是"这件事有没有人跟"，不是好看。
"""
import argparse
import html
import json
import os
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import db

PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>会议任务追踪</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--line:#e4e7ec;--text:#1f2733;--muted:#6b7280;--blue:#2563eb;--red:#dc2626;--green:#059669}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6;padding:26px 18px 60px}}
.wrap{{max-width:900px;margin:0 auto}}
h1{{font-size:19px;font-weight:650;margin-bottom:4px}}
.sub{{color:var(--muted);font-size:13px;margin-bottom:18px}}
.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:16px}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:9px;padding:11px 13px}}
.stat .n{{font-size:20px;font-weight:650}}
.stat .l{{font-size:11.5px;color:var(--muted)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 16px}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}
th{{text-align:left;font-size:11px;color:var(--muted);font-weight:600;padding:9px 8px;border-bottom:1px solid var(--line)}}
td{{padding:11px 8px;border-bottom:1px solid #f1f3f6;vertical-align:top}}
tr:last-child td{{border-bottom:none}}
.t{{font-weight:600}}
.src{{font-size:11.5px;color:var(--muted);margin-top:3px}}
.pill{{display:inline-block;padding:1px 8px;border-radius:20px;font-size:11px;font-weight:500}}
.p-open{{background:#dbeafe;color:#1e40af}}
.p-done{{background:#d1fae5;color:#065f46}}
.p-drop{{background:#f3f4f6;color:#4b5563}}
.p-over{{background:#fee2e2;color:#991b1b}}
.p-nodue{{background:#fef3c7;color:#92400e}}
button{{font-family:inherit;font-size:12px;cursor:pointer;border-radius:6px;border:1px solid var(--line);background:#fff;padding:3px 10px;color:var(--text)}}
button:hover{{background:#f9fafb}}
button.done{{color:var(--green);border-color:#a7f3d0}}
button.drop{{color:var(--muted)}}
.empty{{text-align:center;color:var(--muted);padding:34px;font-size:13px}}
.note{{background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:11px 14px;font-size:12.5px;color:#92400e;margin-top:16px}}
</style></head><body><div class="wrap">
<h1>会议任务追踪</h1>
<p class="sub">会议纪要抽出来的任务，以及它们现在的状态。数据来自本机 SQLite。</p>
<div class="stats">{stats}</div>
<div class="card">{rows}</div>
<div class="note">提醒默认走 dry-run（只落盘不发送）。要真发，在 <code>notifier.py</code> 里实现 send()。</div>
</div></body></html>"""


def render(db_path: str) -> str:
    with db.session(db_path) as conn:
        rows = db.list_tasks(conn)
        st = db.stats(conn)

    today = date.today().isoformat()
    if not rows:
        body = '<div class="empty">还没有任务。用 <code>python run.py --minutes data/sample_minutes.txt</code> 先导入一份纪要。</div>'
    else:
        trs = []
        for r in rows:
            status = r["status"]
            due = r["due_date"] or ""
            if status == "open" and not due:
                badge = '<span class="pill p-nodue">待补日期</span>'
            elif status == "open" and due and due < today:
                badge = '<span class="pill p-over">已逾期</span>'
            elif status == "open":
                badge = '<span class="pill p-open">进行中</span>'
            elif status == "done":
                badge = '<span class="pill p-done">已完成</span>'
            else:
                badge = '<span class="pill p-drop">已放弃</span>'

            acts = ""
            if status == "open":
                acts = (f'<form method="post" action="/action" style="display:inline">'
                        f'<input type="hidden" name="id" value="{r["id"]}">'
                        f'<input type="hidden" name="op" value="done">'
                        f'<button class="done">完成</button></form> '
                        f'<form method="post" action="/action" style="display:inline">'
                        f'<input type="hidden" name="id" value="{r["id"]}">'
                        f'<input type="hidden" name="op" value="drop">'
                        f'<button class="drop">放弃</button></form>')
            trs.append(
                f'<tr><td><div class="t">{html.escape(r["title"])}</div>'
                f'<div class="src">原话：{html.escape(r["source_sentence"] or "—")}</div></td>'
                f'<td>{html.escape(r["owner"])}</td>'
                f'<td>{due or "—"}</td>'
                f'<td>{badge}</td>'
                f'<td style="text-align:right;white-space:nowrap">{acts}</td></tr>'
            )
        body = ('<table><thead><tr><th>任务</th><th>负责人</th><th>截止</th>'
                '<th>状态</th><th></th></tr></thead><tbody>'
                + "".join(trs) + "</tbody></table>")

    stats_html = "".join(
        f'<div class="stat"><div class="n">{v}</div><div class="l">{k}</div></div>'
        for k, v in [("总数", st.get("total", 0)),
                     ("进行中", st.get("open", 0)),
                     ("已完成", st.get("done", 0)),
                     ("待补日期", st.get("no_due", 0))]
    )
    return PAGE.format(stats=stats_html, rows=body)


def make_handler(db_path: str):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionAbortedError):
                # 客户端（含无头浏览器、刷新中的页面）提前断开是常态，不该刷一屏 traceback
                pass

        def do_GET(self):
            if self.path.startswith("/api/tasks"):
                with db.session(db_path) as conn:
                    rows = [dict(r) for r in db.list_tasks(conn)]
                self._send(200, json.dumps(rows, ensure_ascii=False),
                           "application/json; charset=utf-8")
                return
            self._send(200, render(db_path))

        def do_POST(self):
            if self.path != "/action":
                self._send(404, "not found")
                return
            n = int(self.headers.get("Content-Length", 0))
            form = parse_qs(self.rfile.read(n).decode("utf-8"))
            try:
                tid = int(form.get("id", ["0"])[0])
                op = form.get("op", [""])[0]
            except ValueError:
                self._send(400, "bad request")
                return
            status = {"done": "done", "drop": "dropped"}.get(op)
            if not status:
                self._send(400, "bad op")
                return
            with db.session(db_path) as conn:
                db.set_status(conn, tid, status)
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

        def log_message(self, *a):
            pass

    return H


def main(argv=None):
    here = __file__.rsplit("src", 1)[0]
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=here + "data/tasks.db")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)

    db.init_db(a.db)
    srv = HTTPServer((a.host, a.port), make_handler(a.db))
    print(f"http://{a.host}:{a.port}  (Ctrl+C 停止)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
