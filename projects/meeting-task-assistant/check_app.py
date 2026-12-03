#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Web 界面渲染自检：进程内起服务 -> Chrome dump DOM -> 断言关键内容。

注意：app.py 里的页面用 str.format 拼装，CSS 的花括号必须转义成 {{ }}。
少转义一个就会 KeyError → 500，而本地看起来"代码没错"。所以必须真渲染一遍。
"""
import http.server
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))

import db          # noqa: E402
import app as webapp   # noqa: E402

CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def main():
    tmp = tempfile.mkdtemp(prefix="mtt_web_")
    dbp = os.path.join(tmp, "t.db")
    db.init_db(dbp)
    with db.session(dbp) as conn:
        db.add_task(conn, "整理版本上线清单", "甲", "2026-10-25", meeting="周会",
                    source_sentence="- 甲：负责整理版本上线清单，10月25日前提交")
        db.add_task(conn, "准备评审材料", "丁", None, meeting="周会",
                    source_sentence="- 丁：负责准备下周评审的材料")

    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = socketserver.TCPServer(("127.0.0.1", port), webapp.make_handler(dbp))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    try:
        # 1. HTTP 层
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
            html = r.read().decode("utf-8")
            code = r.status
        print("GET / ->", code, "| 字节", len(html))

        checks = {
            "页面标题": "会议任务追踪" in html,
            "任务渲染": "整理版本上线清单" in html,
            "原话可回溯": "负责整理版本上线清单" in html,
            "无日期标记": "待补日期" in html,
            "统计卡渲染": html.count('class="stat"') >= 4,
            "无 format 残留": "{stats}" not in html and "{rows}" not in html,
        }

        # 2. 浏览器渲染层
        browser = next((p for p in CHROME if os.path.exists(p)), None)
        if browser:
            prof = tempfile.mkdtemp(prefix="mtt_chrome_")
            dump = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-sandbox",
                                   f"--user-data-dir={prof}", "--dump-dom",
                                   f"http://127.0.0.1:{port}/"],
                                  capture_output=True, timeout=90)
            dom = dump.stdout.decode("utf-8", errors="ignore")
            shutil.rmtree(prof, ignore_errors=True)
            checks["浏览器渲染非空"] = len(dom) > 800
            checks["按钮存在"] = "完成" in dom and "放弃" in dom
        else:
            print("（未找到浏览器，跳过渲染层检查）")

        print("\n=== 断言 ===")
        ok = True
        for k, v in checks.items():
            print(f"  {'PASS' if v else 'FAIL'}  {k}")
            ok = ok and v

        # 3. POST 动作
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/action",
            data=b"id=1&op=done", method="POST")
        try:
            with urllib.request.urlopen(req) as r:
                pass
        except urllib.error.HTTPError as e:
            if e.code != 303:
                raise
        with db.session(dbp) as conn:
            row = conn.execute("SELECT status FROM tasks WHERE id=1").fetchone()
        passed = row["status"] == "done"
        print(f"  {'PASS' if passed else 'FAIL'}  POST /action 把任务置为 done（实际 {row['status']}）")
        ok = ok and passed

        print("\n结论:", "通过" if ok else "存在失败项")
        return 0 if ok else 1
    finally:
        srv.shutdown(); srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
