window.__FEED__ = {
 "generated_at": "2026-10-22",
 "stats": {
  "sources": 3,
  "raw": 18,
  "invalid": 2,
  "after_dedupe": 13,
  "merged": 3,
  "below_min_score": 1,
  "published": 12
 },
 "sources": [
  {
   "id": "acme-news",
   "name": "Acme 官方公告",
   "tier": "T0",
   "count": 6
  },
  {
   "id": "industry-media",
   "name": "行业媒体（虚构）",
   "tier": "T1",
   "count": 7
  },
  {
   "id": "aggregator",
   "name": "聚合站（虚构）",
   "tier": "T2",
   "count": 5
  }
 ],
 "items": [
  {
   "source_id": "acme-news",
   "source_name": "Acme 官方公告",
   "tier": "T0",
   "url": "https://example.com/acme/news/2026/security-advisory-07",
   "title": "Acme 发布安全公告 SA-2026-07",
   "published": "2026-10-22",
   "summary": "修复一处越权读取问题，建议 7 日内升级到最新版本。",
   "tags": [
    "安全"
   ],
   "score": 1.0,
   "dup_of": null
  },
  {
   "source_id": "acme-news",
   "source_name": "Acme 官方公告",
   "tier": "T0",
   "url": "https://example.com/acme/news/2026/q4-roadmap",
   "title": "Acme 发布第四季度产品路线图",
   "published": "2026-10-21",
   "summary": "涵盖三条产品线的迭代计划，重点在稳定性与可观测性。",
   "tags": [
    "路线图",
    "产品"
   ],
   "score": 0.9057,
   "dup_of": null
  },
  {
   "source_id": "acme-news",
   "source_name": "Acme 官方公告",
   "tier": "T0",
   "url": "https://example.com/acme/news/2026/partner-northwind",
   "title": "Acme 与 Northwind 达成技术合作",
   "published": "2026-10-20",
   "summary": "双方将在数据互通标准上合作，首批接口预计年底开放。",
   "tags": [
    "合作"
   ],
   "score": 0.8203,
   "dup_of": null
  },
  {
   "source_id": "acme-news",
   "source_name": "Acme 官方公告",
   "tier": "T0",
   "url": "https://example.com/acme/news/2026/status-page",
   "title": "Acme 状态页新增区域视图",
   "published": "2026-10-18",
   "summary": "按区域展示可用性，支持订阅单个区域的告警。",
   "tags": [
    "运维"
   ],
   "score": 0.673,
   "dup_of": null
  },
  {
   "source_id": "industry-media",
   "source_name": "行业媒体（虚构）",
   "tier": "T1",
   "url": "https://media.example.org/2026/10/acme-security-sa",
   "title": "Acme 安全公告：越权读取问题已修复",
   "published": "2026-10-22",
   "summary": "媒体转述公告内容，并给出升级建议。",
   "tags": [
    "安全",
    "转载"
   ],
   "score": 0.6,
   "dup_of": null
  },
  {
   "source_id": "industry-media",
   "source_name": "行业媒体（虚构）",
   "tier": "T1",
   "url": "https://media.example.org/2026/10/acme-roadmap-analysis",
   "title": "Acme 第四季度产品路线图解读",
   "published": "2026-10-21",
   "summary": "媒体视角：路线图里的稳定性投入高于新功能，是个信号。",
   "tags": [
    "解读"
   ],
   "score": 0.5434,
   "dup_of": null
  },
  {
   "source_id": "industry-media",
   "source_name": "行业媒体（虚构）",
   "tier": "T1",
   "url": "https://media.example.org/2026/10/contoso-funding",
   "title": "Contoso 完成 B 轮融资",
   "published": "2026-10-19",
   "summary": "融资额未披露，资金将用于海外市场。",
   "tags": [
    "融资"
   ],
   "score": 0.4458,
   "dup_of": null
  },
  {
   "source_id": "industry-media",
   "source_name": "行业媒体（虚构）",
   "tier": "T1",
   "url": "https://media.example.org/2026/10/fabrikam-layoff",
   "title": "Fabrikam 裁员约 8%",
   "published": "2026-10-17",
   "summary": "公司称与业务重组有关，涉及三个部门。",
   "tags": [
    "人事"
   ],
   "score": 0.3657,
   "dup_of": null
  },
  {
   "source_id": "aggregator",
   "source_name": "聚合站（虚构）",
   "tier": "T2",
   "url": "https://agg.example.net/item/9003",
   "title": "行业周报：本周七件事",
   "published": "2026-10-20",
   "summary": "汇编类内容，信息密度低。",
   "tags": [
    "周报"
   ],
   "score": 0.2461,
   "dup_of": null
  },
  {
   "source_id": "aggregator",
   "source_name": "聚合站（虚构）",
   "tier": "T2",
   "url": "https://agg.example.net/item/9002",
   "title": "Acme 与 Northwind 技术合作：三点值得关注",
   "published": "2026-10-20",
   "summary": "评论向，结论与前两家不同。",
   "tags": [
    "评论"
   ],
   "score": 0.2461,
   "dup_of": null
  },
  {
   "source_id": "aggregator",
   "source_name": "聚合站（虚构）",
   "tier": "T2",
   "url": "https://agg.example.net/item/9004",
   "title": "Contoso 融资消息引热议",
   "published": "2026-10-19",
   "summary": "聚合站版本，内容与媒体源重合度高。",
   "tags": [
    "转载"
   ],
   "score": 0.2229,
   "dup_of": null
  },
  {
   "source_id": "acme-news",
   "source_name": "Acme 官方公告",
   "tier": "T0",
   "url": "https://example.com/acme/news/2026/pricing-update",
   "title": "Acme 调整企业版计费方式",
   "published": "2026-10-02",
   "summary": "由按席位改为按调用量阶梯计费，存量客户有过渡期。",
   "tags": [
    "定价"
   ],
   "score": 0.138,
   "dup_of": null
  }
 ]
};
