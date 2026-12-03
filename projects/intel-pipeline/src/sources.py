# -*- coding: utf-8 -*-
"""源适配器：把一个外部来源的数据映射成统一条目。

本仓库只实现 FileSource（读本地快照），刻意不发真实请求：
1. 别人 clone 下来就能跑，不需要网络和凭证
2. 真实抓取的目标选择本身就带业务判断，不适合放进通用仓库

要接真实源，实现一个 fetch() 返回 list[dict] 即可，其余流程不用改。
"""
import json
import os
from typing import List

from models import Item, coerce


class Source:
    """源基类。子类只需实现 fetch()。"""

    def __init__(self, cfg: dict):
        self.id = cfg.get("id", "")
        self.name = cfg.get("name", "")
        self.tier = cfg.get("tier", "T2")
        self.cfg = cfg

    def fetch(self) -> List[dict]:
        raise NotImplementedError

    def items(self) -> List[Item]:
        return [coerce(raw, self.cfg) for raw in self.fetch()]

    def __repr__(self):
        return f"<Source {self.id} tier={self.tier}>"


class FileSource(Source):
    """从本地 JSON 快照读条目。用于演示与离线测试。"""

    def fetch(self) -> List[dict]:
        path = self.cfg.get("path", "")
        if not path or not os.path.exists(path):
            # 不静默跳过：源失效必须可见
            raise FileNotFoundError(f"源 {self.id} 的快照不存在: {path}")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"源 {self.id} 的快照应为数组，实际是 {type(data).__name__}")
        return data


KIND_MAP = {
    "file": FileSource,
}


def load_sources(config_path: str) -> List[Source]:
    with open(config_path, encoding="utf-8") as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(config_path))
    out = []
    for s in cfg.get("sources", []):
        kind = s.get("kind", "file")
        cls = KIND_MAP.get(kind)
        if cls is None:
            raise ValueError(f"未知源类型: {kind}（源 {s.get('id')}）")
        # 相对路径一律相对 sources.json 所在目录解析，不依赖调用时的 cwd
        p = s.get("path", "")
        if p and not os.path.isabs(p):
            s = dict(s)
            s["path"] = os.path.normpath(os.path.join(base, p))
        out.append(cls(s))
    if not out:
        raise ValueError("源清单为空")
    return out
