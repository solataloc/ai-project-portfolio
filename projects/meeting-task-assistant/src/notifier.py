# -*- coding: utf-8 -*-
"""通知适配器。

本仓库**不内置任何真实发送渠道**，这不是偷懒，是刻意的：
发到哪里（群机器人、邮件、短信）属于部署决定，写死在通用仓库里会有两个后果——
一是别人 clone 下来第一件事就是删掉你的渠道配置，二是默认值一旦是真实的，误发就收不回来。

所以默认实现是 DryRun：把要发的内容记下来，不真发。
接真实渠道时实现一个 send() 即可，其余流程不用改。
"""
import json
import os
from datetime import datetime
from typing import List


class Notifier:
    name = "base"

    def send(self, title: str, body: str) -> bool:
        raise NotImplementedError

    def __repr__(self):
        return f"<Notifier {self.name}>"


class ConsoleNotifier(Notifier):
    """打印到标准输出。用于本地跑通验证。"""
    name = "console"

    def send(self, title, body):
        print(f"[提醒] {title}\n{body}\n")
        return True


class DryRunNotifier(Notifier):
    """只落盘不发送。默认实现，防止误发。"""
    name = "dry-run"

    def __init__(self, out_path: str = None):
        self.out_path = out_path

    def send(self, title, body):
        rec = {"at": datetime.now().isoformat(timespec="seconds"),
               "title": title, "body": body}
        if self.out_path:
            os.makedirs(os.path.dirname(os.path.abspath(self.out_path)) or ".", exist_ok=True)
            existing = []
            if os.path.exists(self.out_path):
                try:
                    with open(self.out_path, encoding="utf-8") as f:
                        existing = json.load(f)
                except (json.JSONDecodeError, OSError):
                    existing = []
            existing.append(rec)
            with open(self.out_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False, indent=1)
        print(f"[dry-run] 未发送：{title}")
        return True


class MultiNotifier(Notifier):
    """扇出到多个渠道。任一失败不影响其余，但会汇总报告。"""
    name = "multi"

    def __init__(self, notifiers: List[Notifier]):
        self.notifiers = notifiers

    def send(self, title, body):
        ok = True
        for n in self.notifiers:
            try:
                ok = n.send(title, body) and ok
            except Exception as e:
                print(f"!! 渠道 {n.name} 发送失败：{type(e).__name__}: {e}")
                ok = False
        return ok


def build(kind: str = "dry-run", out_path: str = None) -> Notifier:
    if kind == "console":
        return ConsoleNotifier()
    if kind == "dry-run":
        return DryRunNotifier(out_path)
    raise ValueError(f"未知通知渠道: {kind}（通用仓库只提供 console / dry-run）")
