# Matrix 检索、输出与中译整合审核

本文件保留PR #2在`9e2f987`的历史评估。后续完整调研入口与职责已迁入
[drug-research-report架构](DRUG_RESEARCH_ARCHITECTURE.md)；本记录中的原入口描述不是当前路由。
原测试结果及未关闭事项不因此改变或自动关闭。

日期：2026-09-28。性质：功能审核及修复候选版，未完成正式业务验收。

## 审核基线与范围

仓库 `pharmaxi/matrix` 的 `main` 此时只有初始README。实际系统位于草稿PR #1的 `codex/initialize-pharmaintel`，基线提交 `aa60aaf3ffe8a9f788c9a3afe5138f02af40eb8f`。本地获取的471个文件逐个与该提交的Git blob SHA比对一致后开始修改；没有拿旧本地项目的不同版本替代基线。

检查集中于12类来源的调度与代表性适配器、CLI/Web/报告下载的调用链、资料解析、模型输入与缓存、中文报告及Word/PDF/ZIP导出。发现采用源码证据和离线复现，不等同所有监管网站、所有药品及全部历史模块的全面运行验收。

## 已修复的关键问题

下表原行号均指上述基线；当前实现以相应文件及回归测试为准。

| 问题 | 基线证据与影响 | 本次处理 |
|---|---|---|
| P1 查询流程不能正常分派 | `main.py:594`把配置字典列表当二元组解包，核心CLI/查询路由会在检索前失败 | 按注册ID正确分派；无效来源不自动扩大查询范围 |
| P1 剂型规格与来源身份丢失 | `routes/query.py:552`拼成`drug\|form\|strength`；Web任务没有把字段传入来源；解析器与来源键名不一致 | 独立传递药名/剂型/规格，支持的参数才转发，其他明确列`unsupported_filters`；统一显示名/ID/result_key与解析键 |
| P1 通用指南推导具体药豁免 | `sources/ich_m13a.py:114-151`对整份通用文件命中药名关键词即推断BCS/低风险 | 删除判定，`is_low_risk`、`is_bcs_1_or_3`为`None`，要求品种证据；取消旧草案自动回退 |
| P1 PubMed摘要与标题丢失 | `sources/pubmed.py:187-200`仅读首个AbstractText并截1000字，标题嵌套标签后文本可丢 | `itertext`保留完整标题及全部带标签摘要；输出检索式、总命中、上限、已取记录和缺失PMID |
| P1 PMDA漏掉有效搜索结果 | `sources/pmda.py:613`先截前15条链接再排除导航，真实第16条被漏掉 | 先检查所有锚点再限制候选；未知页面、HTTP失败不再自动作为未检出 |
| P1 DailyMed错配及假阴性 | `sources/dailymed.py:204-208`无药名匹配仍取首条，异常吞为无结果 | 只接受真实label链接上的匹配，不再兜底首条；失败返回错误 |
| P1 Web报告未统一、降级失败 | `server.py:803/829/889`调用缺参数；严格模式成功分支可没有parsed_data；共享按药名文件可能含上次任务数据 | 用本次任务资料调用统一`generate_dual_report`；修降级签名与返回值；报告导出失败为ERROR |
| P1 翻译缺少独立完整性核验 | 原流程依赖报告提示词，没有段ID覆盖、失败原文和逐项对照 | 增加分段翻译、ID唯一性、漏段/残留语言/数字/单位/数量单位绑定/比较符号检查，失败整字段保留原文；双语对照不截断 |
| P1 非空截断输出误报成功 | 模型接口不检查完成原因，非空半份报告可缓存 | 检查stop_reason/finish_reason；空或截断响应进入失败；同步SDK移至线程避免阻塞事件循环 |
| P1 Word表格错列/漏表 | `report_generator.py:795-870`空单元格被过滤，文末表格未刷新 | 保留空列、额外列、独立表格及文末表格；原始Markdown完整保存 |
| P1 PDF与ZIP内容不完整 | PDF正文首个`##`之前内容被丢；ZIP来源白名单遗漏别名、新来源及审评PDF | 保留序言/无标题正文，转义并渲染Markdown；全量raw_data.json及SHA-256、递归PDF与缺失清单；报告ZIP含中文Word/Markdown |
| P2 溯源与置信度具有误导性 | 仅前200字符计算MD5，生成日期充作获取日期，字段数与未发现文本冲突充作可信度 | 全量内容校验；无获取时间写未记录；只描述获取状态，不宣称医学高可信或已全面一致 |
| P2 缓存串用 | 查询缓存只含来源和英文药名，报告缓存不含解析数据/模型/复方标志 | 查询缓存加入中文名/剂型/规格，错误不缓存；报告缓存包含解析证据、provider/model、模板版本和复方标志 |
| P2 下载格式及范围 | PDF失败可能交付DOCX但仍标PDF；Web预览截50000字符；路径白名单只比较字符串前缀 | PDF失败明确报错；不静默截完整报告；使用真实路径父子关系检查；Markdown附来源快照 |

## 一体化技能和运行方式

统一入口：[drug-research-zh](../.agents/skills/drug-research-zh/SKILL.md)。内部只有一个主技能，按需加载检索/证据规则和医学翻译规则；仓库`AGENTS.md`指向它。

运行时代码：`translation_quality.py`负责可注入异步翻译器、深复制、分段/回包核验和双语对照；`llm_integration.py`在生成正文前翻译，随后附完整原文/候选译文/键路径/机器状态。CLI、Web和报告下载主入口接入，保留既有模型选择。

`ENABLE_LLM=true`、`ENABLE_TRANSLATION=true`并配置当前provider密钥时，翻译会分批调用已有服务，增加时间和费用。默认段1600字符、批4000字符，可在环境配置中调整；这些是字符限额而非精确token预算。没有密钥、关闭模型、服务失败或回包未通过检查时，仍可输出含完整原文和问题清单的资料报告，不能视为已完成中文翻译。

机器通过段仅标`machine_checked_pending_review`，不是医学翻译已审签。数字和单位保留原样（如mg、ng/mL、hours），中文正文应保留其含义；自动门槛保守拒绝单位替换/换算。否定、程度、语境、证据强度与专业术语需要对照原文复核。

## 仍未关闭的事项

| 优先级 | 未关闭事项 | 影响与关闭条件 |
|---|---|---|
| P1 | EMA成分子串及复方识别（代码修复；线上验收待完成） | 原基线先取首词并作子串匹配，离线可复现ibuprofen匹配dexibuprofen。2026-09-28 后续修复改为完整成分集合、显式形式映射及候选/已确认分层，并覆盖 MCP fallback；93 项聚焦测试通过。范围、依据及剩余限制见[EMA身份修复记录](EMA_IDENTITY_MATCHING_20260928.md)，不代表完整产品或线上EMA验收 |
| P1 | 中国来源语言路由和失败分型 | `sources/cde_yzxpj.py:225`英文药名不能匹配纯中文记录，且HTTP状态/解析空结果需细分；NMPA/一致性评价未统一收到已验证中文别名。需中文名映射、语言回退与访问失败的真实源验收 |
| P1 | 正文综合分析仍为选段摘要 | 模型输入保留原模板前5/8条及字段长度限额。已加阅读范围说明、完整外文对照及raw_data快照，但未实现全量分批证据综合。中文后续记录可能只在raw_data中，不能称全部资料已分析 |
| P1 | 原件获取/OCR/表图完整率 | 自动翻译分母仅为已传入并识别的文本；没有自动清点原PDF所有页、图、脚注和附件。需文件清点、OCR/表格提取与页级回查 |
| P1 | 医学语义翻译验收 | 漏否定、重度/严重、因果/不确定性、数据归属等不能被数字一致性证明。需真实英日样本的独立逐段复核，记录审阅人和结果 |
| P2 | 搜索穷尽性 | PubMed仍默认最多10篇且仅`bioequivalence[Title/Abstract]`查询，现已披露有限范围；PK/PD、食物影响、安全性、相互作用等主题尚未自动扩展。FDA默认3标签、CDE200条/最多50页、部分来源仅处理首产品，需分页、去重和多别名覆盖记录 |
| P2 | 旧目录/独立报告器 | `SingleSourceLLMReportGenerator`、`sources/llm_strict_report.py`、`sources/llm_report_builder.py`及两阶段/历史工作流没有全部改接，直接调用可能绕过新翻译层；当前Web已切换至统一入口 |
| P2 | 下载材料可访问性 | Markdown旁保存的来源ZIP/parsed JSON仍为服务器侧文件，没有独立签名下载接口；需要一并下载时选择报告ZIP。缺失的PDF会在清单标明，不能视为已归档 |
| P2 | 真实在线端到端与PDF版式 | 没有调用付费模型或执行真实药品12源查询；WeasyPrint实际PDF生成测试因依赖不可用跳过。Word内容结构测试不等于所有字体、分页和纸面版式已验收 |
| P2 | 既有前端构建/依赖问题 | PR #1记录的Vite依赖引用、pnpm锁文件失配仍未处理，本次未部署；见[导入状态](IMPORT_STATUS.md) |

因此本次可以交付审核结果、修复代码和统一技能，但仍应保留草稿候选状态，不应将当前系统用于无人复核的正式注册结论。

## 验证记录

离线测试采用模拟HTTP/模型回包，不使用真实凭据。新增行为覆盖包括漏段/重ID/数字单位交换/超长文本/输入不变、原文保留、检索分派与筛选上下文、错误来源状态、完整摘要、Word表格、PDF降级、完整ZIP及模型截断。

测试结果和命令见[验证记录](RESEARCH_TRANSLATION_VALIDATION_20260928.md)。统一Skill通过`quick_validate.py`结构校验，并完成[独立模拟前测](TRANSLATION_SKILL_FORWARD_TEST_20260928.md)。这些不构成真实项目、在线模型、监管或翻译准确性的正式验证。

## 原始依据

指南问题先查用户既有资料库索引，再核对[FDA M13A正式页面](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/m13a-bioequivalence-immediate-release-solid-oral-dosage-forms)与[ICH M9原文](https://database.ich.org/sites/default/files/M9_Guideline_Step4_2019_1116.pdf)，用于区分适用范围和产品论证，未替任何具体品种作豁免判断。

模型停止原因按[OpenAI Chat API参考](https://developers.openai.com/api/reference/resources/chat)及[Anthropic停止原因文档](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)核对；兼容接口若未返回可识别完成原因，按未完整响应处理，需服务商适配验收。
