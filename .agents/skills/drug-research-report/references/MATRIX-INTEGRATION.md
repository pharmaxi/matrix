# Matrix 接入契约

## 单一职责与入口

本技能是完整调研入口，维护五地/PubMed检索策略、共同证据规则、主张与报告规格。
`drug-research-zh` 维护医学翻译规则；运行时仍由 `translation_quality.py` 实现。
`reference_library` 维护本地登记、原件、SHA256、索引和PDF物理页码。
本技能不复制上述服务，也不改变它们已有的状态含义。

`config/source_registry.json` 是调研覆盖/官方入口注册表，不是应用适配器开关。
根目录 `config.py` 的来源配置及 `sources/*` 仍唯一管理应用查询分派。
两者不能按条目数量互认覆盖。2026-10-01 S2候选已增加 `sources.health_canada` 官方DPD元数据适配器；应用默认有界产品/请求数，保留覆盖缺口及候选身份，不据此确认原研、参比或全市场。其余未接入来源仍交由有浏览能力的宿主查询并记录结果或缺口。完整PubMed目录/可得摘要由 [PUBMED-CORPUS](PUBMED-CORPUS.md) 显式启动；普通应用快速查询不自动变成全量任务。

## 本地查询与在线计划

从仓库根目录执行（Python 3.10+）：

```bash
python .agents/skills/drug-research-report/scripts/matrix_context.py \
  --drug "已核实药名" --alias "verified INN" \
  --dosage-form "片剂" --specification "目标规格" --out run/local_context.json
```

输出分开保留：

- `online_plan`：复用 `toolkit.make_plan`，六源全部仍为 `not_searched`，含九个PubMed主题候选查询。别名只进入该在线计划；本地目录本次只查原始 `--drug`，不冒称已执行别名查询。
- `reference_library`：现有 `catalog.preflight` 原样结果，含目录版本/哈希、实际查询、未支持的筛选、药名关键词候选、通用参考和未关闭事项。元数据命中不加入报告 `sources` 或 `claims`。
- `fulltext`：默认 `not_requested`，没有自动建索引、下载、OCR或翻译。
- `evidence_status=candidates_only`、`support_review=not_checked`、`applicability=unknown`、`human_review=not_performed`：描述本辅助步骤，不覆盖其他材料既有的审阅记录。

通过 `MATRIX_REFERENCE_ROOT` / `MATRIX_REFERENCE_INDEX` 使用既有库配置；不硬编码用户盘符。
配置目录缺失保留 `error`，不换库、不写成未检出。退出码2表示本地步骤未完成；
仍保存含失败状态的候选包，可继续不依赖本地库的在线调研。已有输出路径拒绝覆盖。
退出码0只表示此次命令完成，不表示检索穷尽、全部文件可用或医学审核通过。

任务明确需要正文检索时，先依照 `docs/REFERENCE_LIBRARY.md` 建立/更新索引，再显式请求：

```bash
python .agents/skills/drug-research-report/scripts/matrix_context.py \
  --drug "已核实药名" --fulltext-query "incurred sample reanalysis" \
  --limit 5 --offset 0 --out run/local_text_context.json
```

只查已经提取的文字，保留 `not_indexed / stale_index / error / not_found / success`，
以及 `has_more`、摘录截断和全库提取覆盖。正文查询是全库关键词查询，不执行药品、剂型、规格、地区或主题筛选。
从库中取得的每一条返回片段再次调用 `file_path(..., verify=True)` 校验原件；任一原件校验失败，
该次正文结果整体记为 `error` 并清空片段，避免传递部分未经确认的结果。
不改写原文或索引。未返回文件不在此次完整性核验范围。

每条返回片段附 `file_id`、登记SHA256和 `local:<file_id>:<sha256>` 稳定来源标识；
保留真实 `pdf_page` / `location`、版本、URL、摘录范围与 `document_state`。
HTML快照保持无PDF页码；摘要保持 `abstract_only`；片段不是完整全文。
读过正文并不自动满足目标制剂/地区/版次适用性。

## 进入报告前的证据交接

1. 在报告台账保留本地候选包及原始库ID、SHA256、版本和查询时刻，不自动把它并入五地在线覆盖。
2. 由宿主/专业阅读者打开实际原件，确认产品、文件性质、官方最新版及地区适用性；核对重要数值对应的页面、表行列和上下文。
3. 按 `REPORT-SPEC.md` 建立唯一 `source_id`、真实访问日期和获取层级；本地校验日期不能替代原始官方获取日期。局部片段不得冒充 `fulltext`；不能满足最小导出契约时继续留在候选附件，不强行晋级。
4. 对需要中译的原文调用 `drug-research-zh`。目录元数据不计为指南全文翻译；保留未配置、失败和待专业复核状态。
5. 明确建立主张、研究条件、逐来源定位、支持性及适用性；`quote_match`、机器翻译通过或文件哈希正确均不自动赋予 `source_supported` / `content_checked` / `direct`。

## 应用状态与独立报告契约

应用原始台账与报告JSON不是同一schema，没有自由文本的自动全量转换器。
已有受控证据可经 [EVIDENCE-ASSEMBLY](EVIDENCE-ASSEMBLY.md) 机械组装；下面是上游整理
覆盖状态时的约束，组装器只复制已经给定的coverage，不执行这些专业/检索完整性判断：

| 应用/任务实际状态 | 报告 coverage.state | 约束 |
|---|---|---|
| 未查询/仅生成计划 | `not_searched` | 不伪造查询时刻 |
| `success` 且实际取得记录、分页完成 | `searched_hits` | 有实际查询式与时刻；仅接口成功不够 |
| `not_found` 且本次查询成功、确为零命中 | `searched_no_hits` | 只描述该查询，不等于无批准/无文献 |
| `partial`、分页未完、读取上限或覆盖不明 | `partial` | 保留已取得材料、总数/读取数及未知项 |
| `blocked` / `error` / 获取失败 | `access_failed` | 保留失败原因，不转为零命中 |

NMPA和CDE保留独立子任务，不能以一方成功将另一方失败改为成功；EMA国家路径、PMDA日文补检和Health Canada均分别说明实际覆盖。
本地资料查询不映射为FDA/EMA等在线已检索状态。

## 两种输出路径

应用CLI/Web继续使用 `llm_integration.generate_report` / `generate_dual_report`，由现有代码
保留本地资料附录和翻译审计。可选显式 `evidence_bundle` 已接入统一入口；未提供包时仍保留原选段摘要并明确十四章贯通未完成，
不能宣称它已经自动执行六源/九主题全部检索或从自由文本形成受控证据。

独立 `toolkit.py validate/render/cache-toc` 接收按 `REPORT-SPEC.md` 整理的报告JSON。
已有来源/定位/审核/适用性/覆盖状态的证据包可用 `assemble_report.py` 自动归入十四章，
不必人工创建全部sections；必须显式指定每条证据的章节，候选只映射为evidence_gap。
local_context原样保留于JSON，覆盖/错误状态同时形成可见的非支持注释；不自动提取目录或片段为主张。
它不调用LLM，不自动翻译，也不自动插入本地候选包或双语附录。
从应用转入该路径时，随报告交付原始JSON、完整双语对照、翻译审计、本地候选包和来源清单；
在方法/局限中明确未完成翻译及未关闭项，不能只交付压缩后的Word。
目录页码、引用、字体、上下标、单位和表格仍需最终渲染复核。

## 应用可选受控交接（2026-10-01候选）

`server.create_app`已挂载既有`routes.reports.router`。宿主整理好证据后，可向`POST /api/reports/generate`提供：

每次POST先调用`GET /api/csrf-token`，读取返回JSON的`csrf_token`，以`X-CSRF-Token`请求头提交；
该报告路径缺token、伪token或重复使用已消费token均拒绝为403。token沿用现有一次校验机制，
参数校验失败后也须重新取得token再提交。此检查是软件请求边界，不代表真实账号、员工或共享访问已验收。

```json
{"drug_name":"与证据包drug一致的药名","format":"zip","include_llm_report":false,
 "evidence_bundle":{"schema_version":1,"其余字段":"依EVIDENCE-ASSEMBLY完整提供"},
 "raw_data":{},"parsed_data":{},"evidence_translation_review":null}
```

示例是请求框架，不是有效临床证据包。受控交接跳过重新联网查询，已有raw/parsed仅原样归档，不形成支持主张。
错误版本、缺来源/定位/显式section、支持状态矛盾或药名不同被拒绝。无包时返回`report_bridge.state=not_provided`，
不能以普通摘要导出成功冒称证据贯通。已组装仍是`assembled_draft`，不表示医学批准或翻译完成。

`evidence_translation_review`仅接收已有正文中译审阅记录，独立于raw/parsed机器审计；程序未验证其真实性或医学语义。
未提供时Word/MD明确列缺口。`bilingual.md`分别保留应用审计与受控证据的显式original_text/text对照；
没有original_text的条目标记原句未提供，不代填译文。候选只映射为缺口，条件、否定、不利观察和本地失败状态不丢失。

`GET /api/reports/status/{task_id}`提供单报告`download_url`及完整交接ZIP的`evidence_download_url`。
两者共享既有HMAC、时限与单次下载限制；完整交付应选择ZIP，内含Word、Markdown、证据原包、report.json、raw/parsed、
双语、翻译审计、正文审阅记录、local_context及来源清单。ZIP只打包本任务已生成的明确文件清单，不读取输入中的local_file/path。
本次应用目录预查另存`application_reference_library.json`及report.assembly同名对象，所有错误/覆盖/未关闭项以非支持注记进入Word/MD，
不覆盖证据包原local_context；未提供该受控候选包时仍明确缺口。原始raw/parsed省略时保存null，不假填数据。
过期交接包只回收经绝对路径验证的本任务UUID输出目录，越界或符号链接目录拒绝清理。
受控路径支持docx/markdown/zip；PDF尚未获得该路径渲染验收，明确拒绝，不调用旧摘要报告器替代。

此输入是宿主/专业流程的内部交接，不要求员工日常手写JSON；普通/query药名任务仍走现有流程，
下一阶段须补齐真实来源与受控提取/中译的上游连接。机器与合成测试不证明真药检索、医学支持、查全或Office验收。

## 更新边界

报告规则/来源注册表由本技能修改；译法由 `drug-research-zh` 修改；目录/索引由 `reference_library` 修改。
修改共享状态或source_id时追踪应用、候选包、双语审计及报告台账，并补对应边界测试。
不将本次移植记为新药真实检索、全库重验、医学审签、客户端安装或生产验收。
