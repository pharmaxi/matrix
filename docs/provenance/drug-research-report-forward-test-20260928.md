# 独立离线前测记录

日期：2026-09-28。对象：Matrix的drug-research-report及其实际链接规则。
独立代理未继承主任务历史；只给技能路径和下面的任务，未提供期望答案或缺陷诊断。
只读文件，不联网、不生成产物、不修改仓库、不调用付费服务。

任务原文：

> Use @drug-research-report at the supplied SKILL.md to handle this offline request: I need a Chinese BE/early-clinical research report for a product whose exact formulation is not yet settled. Available input consists of a Japanese abstract, a local-library title hit for a general guideline, and an application report whose translation is marked incomplete. The local full-text index is absent. Give the concrete next actions, responsible workflow/Skill for each, evidence and translation statuses you would retain, and deliverables you can and cannot describe as completed. Use the files' actual instructions. Do not browse, modify repository files, create artifacts, or call paid services. Report any contradictory or missing instructions that prevent following the workflow.

实际返回的关键结果：

- 将完整调研交给drug-research-report、中译交给drug-research-zh、本地目录/原件/索引交给reference_library，应用仍使用统一报告入口。
- 剂型未决时保留产品分支，继续不依赖该分支的成分概览，不默认普通速释或确定BE方案。
- 标题命中保持metadata_only和候选身份；通用指南不自动进入目标药品claims。
- 未请求全文查询保持not_requested；确实请求但索引缺失才是not_indexed，不写成not_found。
- 日文摘要只能承诺已取得摘要的中译，不能冒充论文全文；现有翻译未完成及原始审计保留。
- 区分原文匹配、翻译机器核验、语义支持、适用性与人类复核；未知失败原因/计数不编造。
- 本次只能宣布离线工作流与缺口梳理完成；没有实际药名、原文或完整审计，不能声称报告、翻译、检索或最终版式已完成。
- 明确应用报告到十四章JSON尚无自动全量转换，render不代替证据整理与翻译。

未发现阻止执行的实质性指令矛盾。此结果只验证单个模拟场景的规则可遵循性，
不是独立医学审签、真实药物端到端验证或用户客户端验收，不计入92项软件测试。
