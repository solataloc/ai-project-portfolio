# AI 应用工程实践集

> 这里放的是方法论和可运行的骨架，不是产品截图堆。

## 这是什么

一个 AI 产品/AI 应用方向的实践集合，围绕同一个问题：

**怎么让 AI 参与产出，但产出的东西是能验、能查、能维护的。**

具体拆成四层：

| 层 | 问题 | 本仓库的答案 |
|---|---|---|
| 提示词层 | 怎么让 AI 按固定格式稳定产出，而不是每次自由发挥 | `skills/` 下 10 个方法论 Skill |
| 原型层 | 怎么在没后端的情况下证明交互走通 | `projects/agent-workbench/` |
| 数据层 | 怎么让"今天少了 5 条"这件事可回答 | `projects/intel-pipeline/` |
| 执行层 | 怎么让提醒不重复、不漏、不乱发 | `projects/meeting-task-assistant/` |

## 这不是什么

- **不含任何真实业务数据。** 所有机构名、人名、数值、域名均为虚构。
- **不是公司项目的截图集。** 四个项目都是按通用问题**重写**的，不是原项目代码的脱敏复制。
- **没有编造指标。** 全文没有"提升 300%""准确率 98%""服务 X 万用户"这类话。有测试的地方写测试，没验证的地方写"未验证"。
- **不是教程。** 每份文档的重点是"为什么这么选"和"哪里会死"，不是"第一步第二步"。

## 目录

```
ai-project-portfolio/
├── README.md                  ← 本文件
├── SECURITY.md                ← 边界与排除声明
├── .gitignore
├── skills/                    ← 10 个方法论 Skill（可被 AI 助手直接加载）
├── projects/
│   ├── prd-methodology/       ← 模板驱动的规格文档撰写 + 可运行校验器
│   ├── agent-workbench/       ← 单文件多角色工作台原型 + 自检
│   ├── intel-pipeline/        ← 多源采集 + 对账 + 静态看板
│   └── meeting-task-assistant/ ← 纪要抽取 + 幂等提醒 + 最小 Web
└── docs/
    └── PROCESS_LOG.md         ← 处理记录：每个项目做了什么、排除了什么
```

## Skills 索引

这些是给 AI 编码助手用的方法论提示词（`SKILL.md` 格式）。每条都来自真实踩坑，不是通用套话。

| # | Skill | 解决什么 | 一句话说清为什么值钱 |
|---|---|---|---|
| 1 | [dlp-safe-source-patch](skills/dlp-safe-source-patch/) | 在文件被透明加密的机器上安全改源码 | 当 Edit 工具说"成功"但磁盘没变时，知道该信什么 |
| 2 | [frozen-layer-copy-patch](skills/frozen-layer-copy-patch/) | 在不能动的单文件上做增量扩展 | 副本交付 + 锚点补丁 + 三重验证，冻结层可证不被碰 |
| 3 | [silent-credential-loss-forensics](skills/silent-credential-loss-forensics/) | 凭证突然失效，没人记得删过 | 从"谁改的"转成"哪段代码删的"，含空闲页取证思路 |
| 4 | [batch-verify-reconciliation](skills/batch-verify-reconciliation/) | 批量操作后数量对不上账 | 把"上游故障"和"自己的 bug"严格分开，别乱改代码 |
| 5 | [spec-claim-audit](skills/spec-claim-audit/) | 方案里写得像真的，其实没实现 | 逐条核实"引用既有实现"的断言，抓幻觉工具名与不存在的字段 |
| 6 | [structured-extractor-recall-upgrade](skills/structured-extractor-recall-upgrade/) | 抽取器漏太多 | 提召回不降精确率，且不靠"多抽一堆垃圾"凑数 |
| 7 | [single-file-demo-prototype](skills/single-file-demo-prototype/) | 单文件 HTML 演示稿怎么做才不假 | 每个入口有去处、每个按钮有反应；含分节对账与假绿识别 |
| 8 | [ui-copy-dejargon-sweep](skills/ui-copy-dejargon-sweep/) | 界面文案全是"熔断/兜底/探针" | 去行话但不把测试搞红 |
| 9 | [windows-detached-background-service](skills/windows-detached-background-service/) | 关掉窗口服务就停 | 脱离终端常驻 + 开机自启 + 崩溃自愈 |
| 10 | [workbuddy-workspace-merge](skills/workbuddy-workspace-merge/) | 工作空间散成几十个想合并 | 默认只预览、确认后才写，且知道备份要备份哪个文件 |

## Projects 索引

| 项目 | 类型 | 可运行 | 实测结果 |
|---|---|---|---|
| [prd-methodology](projects/prd-methodology/) | 方法论 + Python 校验器 | ✅ | 正例 18 PASS；反例 3 处破坏全部抓到 |
| [agent-workbench](projects/agent-workbench/) | 单文件 HTML 原型 | ✅ 双击即开 | 9 路由全可渲染、25/25 按钮有动作、零外链 |
| [intel-pipeline](projects/intel-pipeline/) | Python 流水线 + 静态看板 | ✅ 零依赖 | 18 单测通过；数量对账恒等式成立 |
| [meeting-task-assistant](projects/meeting-task-assistant/) | Python 服务 + 最小 Web | ✅ 零依赖 | 23 单测通过；Web 9 项渲染断言通过 |

**每一个都能在本机跑起来，测试结果都是实跑的，不是写的。**

## 能力对照（求职用）

| 招聘方关心 | 对应材料 |
|---|---|
| AI 产品需求分析与流程设计 | `projects/prd-methodology/`（模板契约、提问设计、留痕机制）；`projects/agent-workbench/`（角色划分与 AI 建议的三态交互） |
| Prompt / Skill 工作流设计 | `skills/` 全部 10 个；`projects/prd-methodology/SKILL.md` |
| AI 应用原型搭建与迭代 | `projects/agent-workbench/`（9 页面单文件 + 零依赖自检） |
| Python / 数据处理 / 大模型应用 | `projects/intel-pipeline/`（采集-去重-打分-对账）；`projects/meeting-task-assistant/`（抽取-状态机-守护进程） |
| 项目文档、测试与问题排查 | 每个 README 的"测试与限制"节；`docs/PROCESS_LOG.md` 的 bug 记录 |

如果只给面试官看一样东西，我建议是这个：

> **`projects/intel-pipeline/` 里那个对账恒等式**。
> `原始 − 校验失败 − 去重合并 − 低分过滤 = 输出` 不成立就抛异常。
> 大多数数据管线不写这个，于是"今天为什么少了 5 条"永远查不出来。

## 全部实测结果汇总

| 项目 | 测试 | 结果 |
|---|---|---|
| prd-methodology | 结构校验器正例 | 18 PASS / 0 FAIL |
| prd-methodology | 反例（3 处故意破坏） | 3/3 全部被抓到 |
| agent-workbench | 路由 + 按钮 + 外链 | 9 路由 / 25 按钮 / 0 外链，全通过 |
| intel-pipeline | unittest | 18 tests OK |
| intel-pipeline | 看板渲染 | 6 项断言全 PASS |
| intel-pipeline | 数量对账 | 18 − 2 − 3 − 1 = 12，成立 |
| meeting-task-assistant | unittest | 23 tests OK |
| meeting-task-assistant | Web 渲染 + POST | 9 项断言全 PASS |

## 三个被测试抓出来的真 bug

诚实地说，下面三个都不是设计时预见到的，是实现完跑起来才发现的。写出来是因为**它们比"我做成了什么"更能说明这套方法在起作用**：

1. **校验器读错了"表格属于哪一节"**——`doc.paragraphs` 与 `doc.tables` 是两个独立列表，用前者判断位置会把所有表都归到最后一个标题下。由反例测试暴露。
2. **去重时低质来源挤掉了高质来源**——URL 判重路径写了"更可信者胜"，标题判重路径忘了写。两条并行路径逻辑不对称。
3. **「下周三」算成了 13 天后**——`(target - weekday) % 7 + 7` 在周四会得到 13。正确算法是以周一为基准，不是以当天为基准。

第 3 个最危险：它不报错，只是静默算出错误的截止日。

## 环境与依赖

| 项目 | 依赖 |
|---|---|
| skills/ | 无（纯 Markdown 提示词） |
| prd-methodology | `python-docx` |
| agent-workbench | 无（浏览器即可）；自检需 Chrome/Edge |
| intel-pipeline | 无（纯标准库）；看板自检需 Chrome/Edge |
| meeting-task-assistant | 无（纯标准库）；界面自检需 Chrome/Edge |

Python 3.9+。

## 边界

详见 [SECURITY.md](SECURITY.md)。一句话版：

**这里能学到"怎么让 AI 的产出可验证"，学不到"某家公司是怎么做的"。后者本来也不该出现在这里。**
