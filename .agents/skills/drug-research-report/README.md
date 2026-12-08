# 药品调研报告 Skill | 0.1.2-matrix-candidate

Matrix 完整药品调研的入口：本地参考资料预查、五地监管与PubMed主题检索、
证据整合和十四章中文报告。需要医学中译时调用相邻 `drug-research-zh`，
本地文件和检索由现有 `reference_library` 管理。只给药名时先确认身份，
不能默认普通片、单一规格或产品获批状态。

源自 `pharmaxi/be-csr-review` PR #25 的固定提交
`1a2678b78e147bcc18457117086b78723916b3a7`。Matrix为后续维护位置；
原PR保留历史追溯。本次不复制源仓库任务账本或CSR治理文件。
逐文件迁移记录见 [migration manifest](../../../docs/provenance/drug-research-report-migration.json)，
当前架构及能力边界见 [架构说明](../../../docs/DRUG_RESEARCH_ARCHITECTURE.md)。

## 使用

由宿主先读取 [SKILL.md](SKILL.md)。示例任务：

> 调研【药名】，先查本地资料库，再逐源查询FDA、EMA、PMDA、NMPA/CDE、
> Health Canada和PubMed。输出有研究条件、原文定位、蓝色引用及链接的中文Word报告，
> 同时交付检索日志、分类文献、双语证据及未关闭事项。

从仓库根目录运行：

```bash
python -m pip install -r .agents/skills/drug-research-report/requirements.txt
python .agents/skills/drug-research-report/scripts/matrix_context.py --drug "药名" --out run/local_context.json
python .agents/skills/drug-research-report/scripts/toolkit.py plan --drug "药名" --alias "verified INN" --out run/query_plan.json
python .agents/skills/drug-research-report/scripts/toolkit.py pubmed --query 'verified_drug[Title/Abstract] AND bioequivalence[Title/Abstract]' --limit 200 --out run/pubmed_001
python .agents/skills/drug-research-report/scripts/assemble_report.py .agents/skills/drug-research-report/tests/fixtures/evidence_bundle.json --out run/assembled_report.json
python .agents/skills/drug-research-report/scripts/toolkit.py validate run/assembled_report.json
python .agents/skills/drug-research-report/scripts/toolkit.py render run/assembled_report.json --out run/assembled_report.docx
python .agents/skills/drug-research-report/scripts/toolkit.py validate .agents/skills/drug-research-report/templates/report_example.json
python .agents/skills/drug-research-report/scripts/toolkit.py render .agents/skills/drug-research-report/templates/report_example.json --out run/style_example.docx
python -m unittest discover -s .agents/skills/drug-research-report/tests -v
```

`matrix_context` 只执行本地目录预查，在线计划保持未搜索；
正文检索需显式 `--fulltext-query` 且索引已存在。详细环境配置与交接见
[MATRIX-INTEGRATION](references/MATRIX-INTEGRATION.md)。
`plan` 不联网；`pubmed` 会联网到NCBI，保存题录、摘要、XML/JSON/CSV/RIS及分页/截断状态，
不代表全文取得或医学分级。输出目录须新建。
NCBI_EMAIL/NCBI_API_KEY只从环境读取，不写日志、不提交仓库。

`assemble_report` 按显式章节编号将已有证据组装成十四章草稿，保留来源、定位、
审核/适用性/覆盖状态和完整local_context；候选保持非支持，缺字段拒绝，不产生医学结论。
示例输入是合成fixture，真实使用需换成受控证据包；契约见
[EVIDENCE-ASSEMBLY](references/EVIDENCE-ASSEMBLY.md)。
`render` 不调用模型或自动翻译，只导出结构有效的草稿JSON；Word和同名Markdown均拒绝覆盖。
应用仍使用 `llm_integration.generate_report/generate_dual_report`；
显式提供已有`evidence_bundle`时，统一入口复用原组装/validate/render，保留十四章和所有输入状态。
已挂载的`POST /api/reports/generate`支持同一可选交接，并提供本任务Word/MD/JSON、
原始raw/parsed、应用翻译审计、受控原句/现有文字对照及完整local_context的ZIP。
正文中译审阅记录单列；未提供时明确缺口，不能用raw/parsed审计冒称受控正文已中译。
无证据包时返回`not_provided`并明确尚未贯通；无效包被拒绝，不降级成旧摘要冒成功。
该路径没有从应用自由报告自动提取受控证据，不自动获取全文、生成医学结论或完成专业审签。
请求、轮询及一次下载契约见[MATRIX-INTEGRATION](references/MATRIX-INTEGRATION.md)。

Word目录使用书签/PAGEREF域。用Word更新域并保存，或基于最终渲染确认的实际页码运行：

```bash
python .agents/skills/drug-research-report/scripts/toolkit.py cache-toc run/style_example.docx --page-map run/actual_pages.json
```

只填写实际观察到的页码，更新后重新逐页核验。
宋体、Times New Roman、单位斜体、真实上下标、蓝色目录/页眉脚/引用规则保留；
字号、行距、页边距仍是待绑定批准模板的候选值。
缺字体须声明替代渲染，不能声称Windows/Office显示相同。

## 文件与验证

| 内容 | 权威位置 |
|---|---|
| 完整调研与报告规格 | SKILL.md、references/REPORT-SPEC.md |
| 检索/证据与五地/PubMed策略 | references/SEARCH-EVIDENCE.md、SOURCE-PLAYBOOK.md |
| 来源与格式注册 | config/source_registry.json、report_style.json |
| QA质量门、维护约定 | references/QA-INTEGRATION.md |
| Matrix交接、候选与状态边界 | references/MATRIX-INTEGRATION.md |
| 指定基础式及九主题完整题录/可用摘要、日期分段和恢复 | references/PUBMED-CORPUS.md、仓库根scripts/collect_pubmed_corpus.py及sources/pubmed_corpus.py；复用toolkit计划/解析/EUtils |
| 独立辅助工具与原有27项测试 | scripts/toolkit.py、tests/test_toolkit.py |
| Matrix候选适配器与测试 | scripts/matrix_context.py、tests/test_matrix_context.py |
| 证据到十四章草稿的机械组装 | scripts/assemble_report.py、references/EVIDENCE-ASSEMBLY.md、tests/test_assemble_report.py |
| 可选应用受控交接及本任务附件导出 | 根目录evidence_report_bridge.py、llm_integration.py、routes/reports.py、tests/unit/test_evidence_report_bridge.py |
| 上游历史验证 | VALIDATION.md（2026-09-26原文，未改写为本轮结果） |
| 本次验证与未关闭项 | docs/DRUG_RESEARCH_REPORT_MIGRATION_VALIDATION_20260928.md（仓库根目录下） |
| 组装增量验证 | docs/EVIDENCE_REPORT_ASSEMBLY_VALIDATION_20260928.md（仓库根目录下） |

`templates/report_example.json` 保留上游非临床样式示例，描述其历史交付边界；
不是当前Matrix功能清单，不是药物结论。真实五地联通、全文/OCR覆盖、单药端到端、
医学译文审签和最终Word视觉验收均不能由这些离线测试推定完成。
本次不安装客户端、不合并、不部署。
