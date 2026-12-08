# 变更记录

## 0.1.0-candidate | 2026-09-26
- 依据用户本次授权形成独立药品调研Skill：五地监管＋PubMed、专业整合、可溯源导出与GitHub协作。
- 复用已确认中文宋体/西文TNR、单位斜体、真实上下标及蓝色引用/目录/页眉脚；未绑定的版式参数明确候选。
- 将旧quote-match意义的verified与支持性、适用性、人工复核分开；保留失败、缺口及相反证据。
- 增加来源检索方法、十四章报告规格、原PharmaIntel接入/QA、来源状态配置。
- 实现辅助计划、PubMed元数据/摘要采集、证据结构检查与Word/Markdown导出；实际测试范围见VALIDATION。
- 不改CSR应用/冻结映射、不迁移数据库、不安装、不自动合并；本地原引擎当前版本及五地端到端仍待接入验收。

## 0.1.1-matrix-candidate | 2026-09-28
- 从固定PR #25 head移植到Matrix .agents/skills；保留toolkit、27项测试、注册表、样式、报告规格、源检索规程与历史验证原文。
- 完整调研/证据/报告由drug-research-report维护；drug-research-zh收敛为中译，旧搜索规则路径转接到共享权威文件。
- 增加matrix_context本地候选适配器、异常/边界回归和Matrix架构/逐文件迁移追溯。
- 候选包不自动晋级科学事实；未改应用报告入口，不宣称已完成线上全流程、医学审签、安装、合并或部署。

## 0.1.2-matrix-candidate | 2026-09-28
- 在Matrix PR #4 head 67a09ea3b5e2c7b260cd7e6c199425600dd4307a上新增确定性证据组装：显式章节归位，复制已有identity/coverage/sources/claims，空节标缺口。
- candidate只映射为evidence_gap并保留原状态；缺定位/缺字段/重复ID/矛盾支持状态拒绝，不生成医学判断或BE适用性，不把目录/摘要/片段当全文。
- 完整保留matrix_context及本地不完整覆盖、stale/error/not-indexed等；本地命中不修改在线coverage。
- 复用toolkit.validate/render；补齐Word/Markdown同名输出和并发创建的排他保护，未创建第二套报告器。
- 新增25项组装测试和4项导出保护测试，保留92项既有聚焦测试；结果和边界见仓库组装增量验证记录。
