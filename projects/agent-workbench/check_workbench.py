#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""无头自检：进程内起静态服务 -> Chrome dump DOM -> 解析自检面板 -> 关服务。

不依赖 playwright，不依赖外部进程常驻。
用法：python check_workbench.py
退出码：0 = 全部通过；1 = 有失败项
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
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_browser():
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def serve(directory, port):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=directory, **kw)

        def log_message(self, *a):
            pass

    srv = socketserver.TCPServer(("127.0.0.1", port), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def dump_dom(browser, url, profile):
    cmd = [
        browser, "--headless=new", "--disable-gpu", "--no-sandbox",
        f"--user-data-dir={profile}", "--dump-dom", url,
    ]
    r = subprocess.run(cmd, capture_output=True, timeout=90)
    return r.stdout.decode("utf-8", errors="ignore")


def parse_panel(html):
    i = html.find('id="selftest"')
    j = html.find('id="view"', i + 1)
    if i < 0 or j < 0:
        return None
    seg = html[i:j]
    rows = re.findall(r'<div class="row"><span>(.*?)</span><span class="(\w+)">(.*?)</span></div>',
                      seg, re.S)
    plain = re.findall(r'<div class="row"><span>(.*?)</span><span>(.*?)</span></div>', seg, re.S)
    return {"rows": rows, "plain": plain, "raw_len": len(seg)}


def main():
    browser = find_browser()
    if not browser:
        print("未找到 Chrome/Edge，跳过无头自检")
        return 1
    print("浏览器:", browser)

    port = free_port()
    srv = serve(HERE, port)
    profile = tempfile.mkdtemp(prefix="wbcheck_")
    url = f"http://127.0.0.1:{port}/index.html?selftest=1"
    print("测试地址:", url)

    try:
        html = dump_dom(browser, url, profile)
        print("dump 字节:", len(html))
        if len(html) < 500:
            print("!! dump 内容异常，前 300 字符：")
            print(html[:300])
            return 1

        panel = parse_panel(html)
        if not panel:
            print("!! 未解析到自检面板")
            return 1

        ok = True
        print("\n=== 自检面板 ===")
        for label, cls, val in panel["rows"]:
            label = re.sub(r"<[^>]+>", "", label).strip()
            val = re.sub(r"<[^>]+>", "", val).strip()
            mark = "PASS" if cls == "ok" else "FAIL"
            if cls != "ok":
                ok = False
            print(f"  {mark}  {label}: {val}")
        for label, val in panel["plain"]:
            label = re.sub(r"<[^>]+>", "", label).strip()
            val = re.sub(r"<[^>]+>", "", val).strip()
            print(f"  ----  {label}: {val}")

        # 附加静态检查：无外链
        print("\n=== 附加检查 ===")
        src = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
        ext = re.findall(r'(?:src|href)=["\'](https?://[^"\']+)', src)
        print(f"  {'PASS' if not ext else 'FAIL'}  零外链（外部资源 {len(ext)} 个）")
        if ext:
            ok = False
            print("      ", ext)

        size = os.path.getsize(os.path.join(HERE, "index.html"))
        print(f"  PASS  文件体积 {size/1024:.1f} KB（单文件）")

        print("\n结论:", "全部通过" if ok else "存在失败项")
        return 0 if ok else 1
    finally:
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
