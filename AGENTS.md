# Matrix 药物调研工作约定

处理完整药物调研、检索覆盖、证据整合与中文报告任务时，先读取 `.agents/skills/drug-research-report/SKILL.md`。
它唯一维护调研编排、检索/证据规则与报告规格；英日文中译委托 `.agents/skills/drug-research-zh/SKILL.md`，
后者唯一维护翻译及双语审计。只请求翻译时直接使用 drug-research-zh。用户一次启动即可完成内部交接。

本地参考资料先通过 `reference_library` 查询，保留目录版本、原件SHA256、真实PDF物理页码及未关闭事项。
目录候选、文本片段、专业审阅后的证据分开，不能代替线上五地检索。
新报告技能用 `scripts/matrix_context.py` 复用现有资料库，不复制目录、原件或索引实现。

保持原始证据与译文分离；不得把机器校验或单元测试描述为专业语义审签、线上源验收或监管验证。
修改来源与译文要追踪报告全部关联位置。

运行时使用 `llm_integration.generate_report` / `generate_dual_report` 统一入口。
新入口不得绕过翻译审计和原文保留；直接调用旧目录报告器时，明确其未接入的限制。
独立 `toolkit.py render` 只负责结构化草稿排版；应用材料交接时随报告保留完整原文、翻译审计和双语附件。
已有受控证据通过报告Skill的 `scripts/assemble_report.py` 按显式章节编号组装，复用原validate/render。
它不提升候选/目录/摘要/片段的支持状态，不生成医学结论；输入、状态和缺口规则见该Skill的EVIDENCE-ASSEMBLY。

架构、能力状态和验证范围见 `docs/DRUG_RESEARCH_ARCHITECTURE.md`。
本次候选分支叠加于PR #3，不合并、不部署或安装客户端。
