# 证据到报告草稿：受控组装契约 v1

已有完整所选原文、中译和陈述台账时，可使用上游[REVIEWED-DOSSIER](REVIEWED-DOSSIER.md)输入；机械编译后仍经过本契约和原导出器。

`scripts/assemble_report.py` 只消费已经整理的证据对象，生成可直接交给原
`toolkit.py validate/render` 的十四章 `report.json`。它不搜索、读原件、调用模型、
翻译、改写原文、计算参数、推导医学结论或判断BE适用性。
章节由输入明确指定；未指定的证据不能靠关键词猜测归类。

## 输入与输出

输入为一个UTF-8 JSON对象，必需字段如下。合成的可运行示例见
[evidence_bundle.json](../tests/fixtures/evidence_bundle.json)，其中内容不是临床证据。

| 输入 | 输出 / 规则 |
|---|---|
| `schema_version: 1` | 组装输入契约版本；不是医学审核版本 |
| `title`、`drug`、`as_of` | 原样复制；截止日期必须由调用方给出，不读取当前时钟填充 |
| `identity` | 原样复制，未确认身份保持未确认；不推算盐量/规格/制剂 |
| `coverage` | 原样复制六源状态、检索式、时间、分页、子任务及额外限制；不从本地命中推定线上状态 |
| `sources` | REPORT-SPEC来源对象列表，保留ID、URL、访问日期、获取层级及已存在的版本/哈希等；重复ID拒绝，即使内容相同 |
| `evidence` | 现有claim对象列表，每条增加一个整数 `section: 1..14`；拆成 `claims` 和章节的 `claim_ids` |
| 可选 `local_context` | 原始 `matrix_context.py` 完整输出，保存在 `assembly.local_context`；至少包含带status的reference_library和fulltext对象 |

每条证据必须显式提供 `id`、`text`、`status`、非空 `source_ids`、逐来源字符串
`locators`、`support_review`、`applicability`、布尔 `critical` 和 `section`。
`conditions` 等扩展字段如已存在则原样保留；关键主张缺条件由toolkit拒绝。
缺页码、来源访问日期、来源获取层级或审阅状态时拒绝组装，不填“已核实”、假日期、
假哈希或默认适用性。尚不满足契约的目录/片段继续留在local_context附件。
空 `sources/evidence` 列表可生成明确缺证的骨架，不能生成药物事实。
若identity显式给出`drug`，必须与顶层drug一致；INN、别名、活性部分和盐型应分别记录，不自动合并矛盾身份。

输入顶层未知字段会报错，避免无提示地丢失原文或审计附件。
应用原始payload、自由Markdown、PubMed原始候选列表不是这个输入契约；
不得将它们换个字段名就声明为已复核证据。翻译审计和完整原文仍另行随报告保存。

## 状态与拒绝规则

| 输入证据状态 | 输出 | 条件 |
|---|---|---|
| `source_supported` | 不变 | 原validator要求content_checked、direct、来源和定位；关键直接主张不能只靠摘要/元数据 |
| `inference` | 不变 | 必须是输入已存在的推断及其审核状态；组装器不产生推断 |
| `evidence_gap` | 不变 | 保留原文、来源、定位及审阅状态 |
| `candidate` | `evidence_gap` | 唯一状态映射；原candidate保留于assembly.input_status，text/review/applicability不变 |

`quote_match`、旧 `verified=true`、哈希校验或直接适用标记都不能把candidate提升为支持。
`source_supported + not_checked/unknown` 等矛盾组合拒绝，不自动修补或降级掩盖输入问题。
目录metadata不能作为目标的直接支持，即使critical为false。
来源或证据显式为metadata_only、abstract_only、extracted_text_snippet时，不能同时宣称fulltext。
abstract_only不能借webpage层级绕过关键主张的摘要限制。程序只检查这些声明的组合，
显式extracted_text_snippet同样不能成为关键直接支持，即使外层access_level写webpage。
不核实声明本身是否真实；专业支持性/适用性责任仍属于原阅读与审核流程。

所有输出固定为 `kind=draft`。`assembly.section_assignment/input_status` 记录原路由和状态。
组装器只生成以下机械缺口注释，使用保留ID前缀 `ASSEMBLY:`，输入claim不能占用该前缀：

- 空章节：“本节未提供证据条目，待补充；不代表不存在相关研究。”
- 第二章中的原始六源coverage快照和本地候选覆盖快照，标明不构成医学/全文支持。

这些注释以 `evidence_gap/not_checked/unknown` 写入原claim契约，使原toolkit能在Word/Markdown
中显示限制。该缺口标签不把已成功的查询改为失败；查询的实际state保留在快照和coverage中。
不生成医学判断、不补写缺失的研究字段，不把十四章均有条目描述为证据齐备。

`local_context` 的原对象完整保留，包括原件标识、真实页码、截断、总数/读取数、未关闭事项、
索引覆盖以及 `error/stale_index/not_indexed/not_found/not_requested`。展示快照只省去
`items/keyword_matches/general_references` 的候选正文；这些内容仍在JSON附件中。
本地候选不会自动加入sources/claims；局部库状态不覆盖在线coverage。

## 执行

从仓库根目录执行，示例输入仅为合成验证；真实任务换成已经形成的受控证据包：

```bash
python .agents/skills/drug-research-report/scripts/assemble_report.py \
  .agents/skills/drug-research-report/tests/fixtures/evidence_bundle.json --out run/report.json
python .agents/skills/drug-research-report/scripts/toolkit.py validate run/report.json
python .agents/skills/drug-research-report/scripts/toolkit.py render run/report.json --out run/report.docx
```

程序不隐式运行matrix_context；调用方若已有该包，在输入local_context中传入整个对象。
相同输入产生相同report.json，不写生成时刻或随机ID，不修改输入。
组装CLI成功为0；缺字段、契约错误、文件错误或既有输出为2，校验失败不写report.json。
成功只代表机械组装和结构校验完成，局部覆盖失败仍如实保留。
JSON使用排他创建；render要求.docx且同时排他保护Word和同名Markdown，不覆盖既有文件或链接。
最终Word页码、字体、链接和版面仍需原导出流程的视觉复核。

## 职责边界

| 模块 | 责任 |
|---|---|
| `llm_integration` | 应用报告生成入口；可选显式evidence_bundle调用原组装，不自动把自由文本转换为结构化证据；保留应用翻译审计及其范围 |
| `evidence_report_bridge` / `routes.reports` | 显式已有证据交接及本任务Word/MD/JSON/双语/候选附件ZIP；不读取输入local_file，不自动中译或审签受控正文 |
| `reference_library` | 唯一本地目录、原件校验和页级检索实现；组装层不重新查询或建索引 |
| `matrix_context.py` | 生成本地候选交接包和未执行的在线计划；不形成专业主张 |
| `drug-research-zh` / `translation_quality.py` | 翻译规则与双语审计；组装层原样接收已有文字，不推定翻译完成 |
| `assemble_report.py` | 复制证据、按显式section归位、保留状态/缺口、调用既有validate |
| `toolkit.py` | 报告结构校验与唯一Word/Markdown导出；不自动验证医学真实性 |

应用新增的可选受控交接仍遵循本契约，未提供或无效输入不得描述为贯通成功。它不实现自由文本抽取、全文取得、科学审签、自动BE建议或自动部署。普通药名任务尚不自动生成受控证据包；真药试点须继续完成上游来源阅读、主张支持、产品适用性和正文中译审阅。
