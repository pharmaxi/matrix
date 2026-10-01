# Matrix本轮质量验证记录

日期：2026-10-01（Asia/Shanghai）。原基线PR #8 `72a0d0c829117dcf0b2947d382849c19c83c27cd`。

## 固定版本及结果

- 第一批九类修复代码：`222ed89054b489a9b5f3804d619fa481b1b42176`。
- 第十类导航平台修复：`542010c9ab444b9329f5088bc2e6f5e797e53b64`。未改原件、catalog或既有导航。
- 独立Draft [PR #9](https://github.com/pharmaxi/matrix/pull/9)，基于PR #8，不合并、不部署。

| 验证范围 | 实际结果与限制 |
|---|---|
| Windows冻结代码222ed89：既有员工/资料库/增量/意见/交接/翻译/中文报告/EMA及新增反例 | JUnit独立解析：401通过，0失败、0错误、0跳过；另4项符号链接权限用例明确未执行，不算通过。耗时208秒 |
| 完整真实基线合成实验 | 显式启用WP2、WP2-B、WP2-C完整库变量；400条原记录加1条合成候选，候选/意见/实际新建全文索引/导航/交接及迁移校验通过；没有新增真实指南 |
| 冻结代码222ed89报告/证据unittest在Windows | 75项执行；2个测试方法产生3次WinError1314错误，均为无法创建符号链接；其余73个方法通过。未删测试、未降低断言、不冒称全套本机通过 |
| Linux九类修复完整质量流程 | [push运行36808606757](https://github.com/pharmaxi/matrix/actions/runs/36808606757)、[PR运行36808654427](https://github.com/pharmaxi/matrix/actions/runs/36808654427)均success；完整库、报告/证据、聚焦回归、真实Chromium两类页面操作、原导航重现及保护检查成功 |
| Linux报告技能聚焦流程 | [运行36808654467](https://github.com/pharmaxi/matrix/actions/runs/36808654467)success，绑定222ed89 |
| 第十类导航修复正反例 | 原代码2项红例；仅内存PurePosix修改后2项绿例；正式导航套件28通过、1项Windows符号链接权限用例未执行。所有23个既有导航输出匹配，400记录/399原件验证通过 |
| 原件及主数据保护 | `reference_library verify`实际核对400份登记记录，全部通过；Git比较原件/catalog/派生原导航无差异 |
| 真实DOCX/Markdown输出 | 实际合成导出保留条件、扩展键、空值及研究/适用性限制；不把结构成功当语义或医学审签 |
| Word视觉流程 | 按documents技能调用render_docx；诊断为本机缺少LibreOffice soffice.exe。未取得页图，不交付合成Word为专业药品报告终版，也未安装渲染软件 |

不重复合计不同轮次/重跑的同一套件。Linux作业状态及步骤已通过GitHub API核对；连接器不提供本轮job日志/二进制JUnit下载，所以未冒称独立复算远端具体通过/跳过计数。具体401/28计数来自本机实际JUnit；远端完整质量成功另行列示。

## 失败诊断与关闭

1. Windows初诊暴露CRLF模板比对失败，随后统一模板读取及精确导出核验。初診运行中工作树还在修订，未作为固定版本验收。
2. 中间完整库实验发现版本发生变化，保护正确报`inputs changed during package build; do not release`。当时全量运行另有符号链接权限错误，未计作通过；冻结222ed89后全库重新执行成功。
3. 真实Windows原导航重现暴露原目录Path分隔符差异，仅directories.md/manifest不同。改PurePosix后全部现有导航一致，不靠重建基准获得通过。
4. Windows符号链接权限限制保留；Linux CI执行原有负测试，不删、不放宽。资料库正确校验和技术测试均不能代替专业身份/版本/项目适用性判断。

## 独立AI辅助复核

报告修复覆盖单药、复方、EMA专项、内嵌模块及关联提示词。第二阅读者独立复现FDA原始error/partial被解析结果覆盖的过程快照遗漏，随后最终实际完整函数按fda_drugs和fda两种键回放4项均关闭。旧批次外部复核记录不猜测为已批准或已关闭；解析失败搜索过滤和HTML比较符检查不提升科学支持状态。

原文及结构完整性、五地真实线上源、PubMed全量分类/分页、专业译文、指南现行性、员工独立使用、Office视觉和受控发布仍为未关闭事项，见[审查报告](MATRIX_QUALITY_AUDIT_20261001.md)。

## 最终导航兼容性代码的CI

最终代码为 `542010c9ab444b9329f5088bc2e6f5e797e53b64`。

- [完整PR质量运行36809150301](https://github.com/pharmaxi/matrix/actions/runs/36809150301)与[push质量运行36809146160](https://github.com/pharmaxi/matrix/actions/runs/36809146160)均success；全部作业步骤成功，包括完整库、既有报告/证据、聚焦回归、Chromium复核及交接页面、原件/目录及原导航保护。
- [报告技能聚焦运行36809150306](https://github.com/pharmaxi/matrix/actions/runs/36809150306)success，绑定同一最终代码。
- 产物 `11138454713`，ZIP摘要 `a53ef9f6ea88668b88b94a012d83f24983b0d0780640191cfe6d5d16be33c1f3`，227,207字节；这些来自GitHub元数据，没有冒称下载后独立复验。
- 14个变更Python文件AST解析成功，Git差异检查通过。Windows完整实验及两个平台导航反例分别保留，不重复相加。
- 本机完整实验实际新建401候选索引：241个PDF记录、6,959个物理页/6,914有文字页、7,838文字单元/7,793非空、6个未支持格式、0解析失败；475个负载文件、2,801个包内链接/锚点核验。21个有限制文档仍保留，OCR及科学全文核实标志为false。

此后结果归档提交只改审查/QA/连续记忆文档，不改已验代码，不冒充新的代码验收。本机原工作checkout仍为feature/clinical-reference-library，工作文件未改；全局记忆按用户要求更新。
