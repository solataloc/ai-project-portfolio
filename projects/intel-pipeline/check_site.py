#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""看板渲染自检：进程内起服务 -> Chrome dump DOM -> 断言关键内容出现。

为什么必须实测：HTML 里拼接字符串写错一个括号，页面就是白屏，
但文件本身"存在且大小正常"。只有渲染一遍才知道是不是真的能用。
"""
import http.server
import os
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")
CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_browser():
    for p in CHROME:
        if os.path.exists(p):
            return p
    return None


def main():
    if not os.path.exists(os.path.join(SITE, "feed.js")):
        print("!! site/feed.js 不存在，请先运行 src/pipeline.py")
        return 1

    browser = find_browser()
    if not browser:
        print("未找到浏览器，跳过")
        return 1

    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=SITE, **kw)
        def log_message(self, *a):
            pass

    srv = socketserver.TCPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    profile = tempfile.mkdtemp(prefix="sitecheck_")

    try:
        url = f"http://127.0.0.1:{port}/index.html"
        r = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-sandbox",
                            f"--user-data-dir={profile}", "--dump-dom", url],
                           capture_output=True, timeout=90)
        html = r.stdout.decode("utf-8", errors="ignore")
        print("dump 字节:", len(html))
        if len(html) < 500:
            print("!! 页面未渲染")
            return 1

        checks = {
            "标题出现": "情报看板" in html,
            "对账链渲染": "进入看板" in html and "进入看板 <b>" in html,
            "条目卡片渲染": html.count('class="item"') >= 5,
            "T0 徽章出现": 'class="tier t0"' in html,
            "过滤表渲染": "被合并的标题" in html or "没有重复条目" in html,
            "无脚本报错残留": "__FEED__" not in html.replace("window.__FEED__", ""),
        }
        print("\n=== 渲染断言 ===")
        ok = True
        for k, v in checks.items():
            print(f"  {'PASS' if v else 'FAIL'}  {k}")
            ok = ok and v

        n_item = html.count('class="item"')
        print(f"  条目卡片数: {n_item}")

        # 零外链（feed.js 是本地相对路径，允许）
        src = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()
        ext = re.findall(r'(?:src|href)=["\'](https?://[^"\']+)', src)
        print(f"  {'PASS' if not ext else 'FAIL'}  零外链（外部 {len(ext)} 个）")
        ok = ok and not ext

        print("\n结论:", "通过" if ok else "存在失败项")
        return 0 if ok else 1
    finally:
        srv.shutdown(); srv.server_close()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
