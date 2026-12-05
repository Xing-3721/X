---
name: nature-academic
description: "学术科研总入口，按任务组织论文写作、文献、审稿、绘图与汇报。 包含开题计划、引用核验、数据可用性、实验日志与专利；旧 nature-* 名称按内部模块路由。"
---

# Nature Academic — Unified Entry

Use this as the primary academic workflow. Internal module directories are siblings of this directory. They contain GUIDE.md reference workflows, not independent skills.

## Routing

1. Infer the requested task from the user's actual goal and supplied materials. Honor explicit module names and the researchwrite alias using the table below.
2. Read only the matching module's GUIDE.md, then its required manifest/core and task-specific references. Do not preload the whole series.
3. Resolve every relative link, script, asset, and manifest path against the selected module directory, never this hub or the user's working directory. Preserve original directories and shared resources.
4. When a module names another nature-* module, read that sibling module's GUIDE.md as needed. Load ../nature-shared/GUIDE.md and exact shared files only when requested by a selected module.
5. For tasks spanning modules, use the smallest necessary set in dependency order. On follow-ups continue the settled task; ask only for material facts or choices that cannot be inferred.
6. Use scientific-toolkit-skill for numerical computation and scientific code; use available documents, presentations, PDF and spreadsheet skills for their corresponding artifact production when the selected module permits it.
7. Never infer the user's discipline from package examples. Preserve evidence boundaries and journal-specific requirements. External actions and optional integrations still require authorization under the current session instructions.

| User goal | Internal guide (relative to this hub) |
|---|---|
| 论文起草、论证重构、首次投稿材料 | [nature-writing](../nature-writing/GUIDE.md) |
| 润色、翻译、精简既有学术文字 | [nature-polishing](../nature-polishing/GUIDE.md) |
| 审稿回复、返修信、返修材料 | [nature-response](../nature-response/GUIDE.md) |
| 模拟审稿、投稿前评估 | [nature-reviewer](../nature-reviewer/GUIDE.md) |
| 研究计划、开题报告、项目申请；旧名 researchwrite | [nature-proposal-writer](../nature-proposal-writer/GUIDE.md) |
| 文献检索、引用管理、检索策略 | [nature-academic-search](../nature-academic-search/GUIDE.md) |
| Nature/CNS 范围的支撑文献 | [nature-citation](../nature-citation/GUIDE.md) |
| 参考文献逐条核验 | [nature-ref-verifier](../nature-ref-verifier/GUIDE.md) |
| 合法获取全文、补充材料、机构访问 | [nature-downloader](../nature-downloader/GUIDE.md) |
| 文献发现、筛选、阅读与归档流水线 | [nature-literature-pipeline](../nature-literature-pipeline/GUIDE.md) |
| 全文阅读、中英对照、来源关联问答 | [nature-reader](../nature-reader/GUIDE.md) |
| 单篇论文方法与证据链精读卡 | [nature-paper-card](../nature-paper-card/GUIDE.md) |
| 论文科研绘图、图形摘要、机制示意图 | [nature-figure](../nature-figure/GUIDE.md) |
| 论文或研究笔记制作学术 PPT | [nature-paper2ppt](../nature-paper2ppt/GUIDE.md) |
| 截图、图片、扫描件还原可编辑 PPT | [nature-image2ppt](../nature-image2ppt/GUIDE.md) |
| 论文转技术交底书、中文专利草稿 | [nature-paper-to-patent](../nature-paper-to-patent/GUIDE.md) |
| 统计方法、重复单位、图注与统计报告审查 | [nature-statistics](../nature-statistics/GUIDE.md) |
| Data/Code Availability、共享与仓库计划 | [nature-data](../nature-data/GUIDE.md) |
| 实验日志整理与原始附件归档 | [nature-experiment-log](../nature-experiment-log/GUIDE.md) |

Shared dependency only: [nature-shared](../nature-shared/GUIDE.md). It is not a standalone user workflow.

## Optional argument and expression references

When the user requests stronger contribution framing, manuscript compression, reduced defensive wording, or explicitly names anti-defensive-writing, read [the narrative guide](../anti-defensive-writing/GUIDE.md) as optional editorial advice. Use it with the selected writing/polishing/response module. Preserve relevant adverse results, limitations, fair comparisons, uncertainty and reporting duties; the guide does not authorize suppressing evidence or overstating claims. Ordinary academic work does not require this extra reference.
