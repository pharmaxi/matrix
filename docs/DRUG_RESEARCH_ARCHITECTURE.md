# Matrix 药品调研架构与迁移边界

2026-10-01阶段一实施补充：应用现支持显式`evidence_bundle`经原assemble/validate及共享toolkit渲染交接到十四章草稿；报告路由实际挂载，CSRF、签名及整包保留/过期回收分别测试。本次应用本地预查另存完整快照，不覆盖受控包已有local_context。普通药名任务仍不自动产生受控证据，raw/parsed机器翻译审计也不代表正文/原文件专业中译。此补充不将下述历史迁移结果扩为五地查全或专业/Office验收；当前完成标准见[MATRIX_COMPLETION_PLAN](MATRIX_COMPLETION_PLAN_20261001.md)。

日期：2026-09-28。候选版本：`drug-research-report 0.1.2-matrix-candidate`。
Matrix为本能力后续维护的权威仓库；上游PR保留迁移历史，不并行维护另一套活动规则。

## 基线与评审关系

| 位置 | 固定提交 | 用途 |
|---|---|---|
| be-csr-review PR #25 | `1a2678b78e147bcc18457117086b78723916b3a7` | 迁移来源；14份Skill文件＋1份源仓库任务记录 |
| Matrix PR #2 | `9e2f98784686f754d24dbc5292e30cc5300e5efd` | 检索修复、翻译审计和drug-research-zh |
| Matrix PR #3 | `05d0717dba7e7a1acc621105ae6acf15bce743c1` | 包含PR #2；新增本地临床参考资料库，本迁移的直接基线 |
| 本迁移分支 | `codex/port-drug-research-report-20260928` | 叠加于`feature/clinical-reference-library`；PR差异只含本迁移 |
| 组装增量基线（PR #4） | `67a09ea3b5e2c7b260cd7e6c199425600dd4307a` | 延续原Draft PR，新增受控证据到十四章草稿的机械组装 |
| 并行EMA增量（实际提交父节点） | `0ccc0d67c33bf8b929f80b58f3d2d63d9b882e1a` | 推送前发现已进入PR #4；完整保留其五个路径，不覆盖并行成果 |

未合并上游PR、未改main、未部署、未安装客户端。PR #3包含的原件不重新复制或重验为本轮成果。
原仓库的STATUS、ROUTES、冻结映射、CSR审核器、任务治理和接受状态均不迁入。
源PR中的`docs/agents/tasks/TASK-DRUG-RESEARCH-SKILL-20260926.md`明确排除。

## 每项关注点的唯一所有者

| 关注点 | 权威位置 | 消费者/边界 |
|---|---|---|
| 完整调研编排与产品范围 | `.agents/skills/drug-research-report/SKILL.md` | 根AGENTS统一路由；用户一次发起任务 |
| 检索/证据共同规则 | 报告Skill的`references/SEARCH-EVIDENCE.md` | 从PR #2原规则原样迁移；旧路径只作转接 |
| 五地/PubMed策略及官方入口 | 报告Skill的`SOURCE-PLAYBOOK.md`、`config/source_registry.json` | 覆盖规范/离线计划；不是在线适配器开关 |
| 在线检索实现与分派 | 根`config.py`、`sources/*`、既有CLI/Web查询流程 | 沿用真实执行日志；未实现的地区仍需宿主查询 |
| 医学翻译规则 | `.agents/skills/drug-research-zh/references/medical-translation.md` | 该文件原样保留；zh Skill收敛为翻译入口 |
| 翻译分段、数字单位与双语审计 | `translation_quality.py` | 不复制运行时代码，不把机器状态当专业审签 |
| 本地目录、原件、哈希与页索引 | `reference_library`、`reference_data` | 新`matrix_context.py`只调用现有API |
| 报告章节、主张、研究条件、引用和版式 | 报告Skill的`REPORT-SPEC.md`、`config/report_style.json` | 十四章规范唯一维护于此；应用自由文本尚无全量自动映射 |
| 应用报告生成 | `llm_integration.generate_report/generate_dual_report` | 保留翻译审计和本地资料附录 |
| 现有证据到报告契约的组装 | 报告Skill的`scripts/assemble_report.py` | 来源、定位、支持审阅、适用性与coverage由上游给定；显式章节归位，无医学推导 |
| 结构化草稿DOCX/Markdown导出 | 报告Skill的`scripts/toolkit.py` | 不搜索事实、不调用模型、不隐含翻译完成 |
| 科学支持、适用性和最终批准 | 有权限的专业阅读者/项目流程 | 不属于脚本结构校验或哈希校验的自动结论 |

此前翻译审核文档描述的“单一drug-research-zh入口”是PR #2历史状态。
当前采用一个调研总入口＋一个翻译专长入口；翻译不是独立重复检索/报告产品。
两份注册表分别处理覆盖策略与运行时分派，不互相覆盖，不按注册数量推定成功来源数。

## 执行与证据流

1. 报告Skill锁定目标身份及任务边界，通过现有本地库进行目录预查。药名候选和跨项目参考保持分开。
2. `matrix_context.py`生成本地候选包，同时调用原toolkit生成六源/九主题在线计划；后者仍全部未执行。
3. 有明确正文需求时显式查询已有索引。返回真实PDF物理页码、原文片段、摘录/结果截断、文件ID及哈希；不自动OCR、建索引或读取完整文件。
4. 宿主/既有适配器执行逐源在线查询，保留失败、部分获取和未搜索状态。通用指南、本地命中及quote-match不自动成为目标药品结论。
5. 原文交给zh规则和现有翻译实现；保留双语对照与未关闭事项。专业阅读后按REPORT-SPEC整理sources/claims及支持性、适用性和研究条件。
6. 应用仍走统一生成入口。需独立结构化Word时，把已有证据对象及显式section编号交给assemble_report，再用原validate/render。组装器复制identity/coverage/sources，拆分claims与十四章sections，不读应用Markdown、不创造科学判断。candidate保持非支持；矛盾支持状态、缺字段和重复ID拒绝。
7. 完整local_context保存于report.json的assembly附加字段，覆盖/错误状态在第二章作为非支持记录显示。目录/摘要/正文片段不自动进入来源与主张；未提供证据的章节标缺口。原文、翻译审计和双语附件仍随报告保留，不能只交Word而丢失证据链。

详细命令、字段、状态映射和错误语义见
[MATRIX-INTEGRATION](../.agents/skills/drug-research-report/references/MATRIX-INTEGRATION.md)，
本地库使用见[REFERENCE_LIBRARY](REFERENCE_LIBRARY.md)。
组装输入、拒绝规则及操作命令见
[EVIDENCE-ASSEMBLY](../.agents/skills/drug-research-report/references/EVIDENCE-ASSEMBLY.md)。

## 保留与调整

原样保留上游toolkit、27项测试、报告示例、requirements、来源注册表、样式注册表、
SOURCE-PLAYBOOK、REPORT-SPEC、原验证记录及忽略规则。
上述“原样”描述初次迁移时的状态；后续组装增量仅为toolkit补充Word/Markdown排他写入保护，
未复制或改写验证/排版算法。原27项测试保留，另加4项输出保护测试；REPORT-SPEC增加组装契约入口。
SKILL、README和QA-INTEGRATION只调整当前入口、职责、接入及维护位置；CHANGELOG追加迁移记录。
从Matrix原样迁移共享搜索证据规则，医学翻译细则和运行时代码不改。

逐一登记15个上游文件的源Git blob SHA、SHA256、目标路径/处理及移植后哈希：
[迁移清单](provenance/drug-research-report-migration.json)。
该清单记录本次导入，不表示未来修改必须永远保持导入字节不变；后续变更另记提交和验证。
源VALIDATION.md保持2026-09-26历史原文，原样式示例也保留历史语境；本次验证单独记录。

## 实现程度与未关闭事项

- 已实现：可执行的报告辅助工具、保留的测试与格式规范、Matrix本地候选交接，以及现有受控证据到十四章草稿的确定性组装。2026-10-01 S1可选应用证据包导出、S2官方加拿大DPD有界元数据查询及显式指定PubMed基础式/九主题完整题录与可得摘要采集，分别见[MATRIX-INTEGRATION](../.agents/skills/drug-research-report/references/MATRIX-INTEGRATION.md)及[PUBMED-CORPUS](../.agents/skills/drug-research-report/references/PUBMED-CORPUS.md)。
- 未实现：普通药名自动形成受控证据包、应用Markdown到报告JSON的自动全量转换、五地全市场/全部原件自动查全、全文件OCR和医学语义审签。普通PubMed快速查询仍有界，必须显式启动完整采集并取得实际终末核验才能报告对应检索式目录完整。
- 中国来源语言路由、有限分页/选段综合及旧报告器限制仍由原模块负责。EMA近名/复方身份问题已由独立提交0ccc0d6进行有界修复，范围见[EMA记录](EMA_IDENTITY_MATCHING_20260928.md)；本次组装层完整保留该提交，不将其计作组装测试成果。
- PR #3的本地资料版次/地区采用/中文正文缺口继续保留；本地文件存在不证明现行有效。
- 原字体及Windows/Office最终视觉验收、真实单药端到端、在线来源和付费模型调用均未在本迁移验收。

本次测试范围、结果与环境限制见
[迁移验证记录](DRUG_RESEARCH_REPORT_MIGRATION_VALIDATION_20260928.md)。
后续证据组装增量及121项聚焦测试结果见
[组装增量验证](EVIDENCE_REPORT_ASSEMBLY_VALIDATION_20260928.md)。
