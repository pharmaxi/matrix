# 证据到报告草稿组装增量验证

日期：2026-09-28。目标：Matrix PR #4，保持Draft。
增量基线：`67a09ea3b5e2c7b260cd7e6c199425600dd4307a`；
候选版本：`drug-research-report 0.1.2-matrix-candidate`。
推送前远程新增EMA提交 `0ccc0d67c33bf8b929f80b58f3d2d63d9b882e1a`，与本增量无路径冲突；
实际提交以它为父节点，完整保留五个EMA变更路径，不重写原历史。

## 变更与边界

初次迁移已提供报告契约、toolkit及本地候选包，但仍需宿主手工组装十四章JSON。
本次增加 `assemble_report.py`：把已有证据的显式section编号映射到固定章节，
复制identity/coverage/sources和原claim字段，调用原 `toolkit.validate`。
来源正文、定位、review/applicability和章节分配仍须由上游给出。
程序不调用模型、不做翻译/医学整合/BE适用性判断；candidate只变为evidence_gap，
原状态保留，不把review标志、quote_match、哈希或目录命中等同于专业支持。

完整local_context保留在报告JSON，覆盖和失败状态形成第二章可见注释；
来源及主张列表不自动吸收目录/摘要/片段。缺失证据的章节标缺口，不填假来源、
日期、哈希、定位或研究条件。已有错误的支持声明拒绝，不静默修正。
`toolkit.render`仍是唯一导出器，只补充Word/同名Markdown的排他写入保护。

职责及完整输入契约分别见[架构](DRUG_RESEARCH_ARCHITECTURE.md)和
[EVIDENCE-ASSEMBLY](../.agents/skills/drug-research-report/references/EVIDENCE-ASSEMBLY.md)。
本次未改llm_integration、reference_library、matrix_context、drug-research-zh运行时、
在线适配器、source_registry或报告样式配置；原始/双语/翻译审计附件仍由原流程交付。

## 实际测试结果

Python 3.12环境，使用已有聚焦测试依赖环境；没有新增依赖或调用付费/联网模型。
默认Python缺pytest，随后改用已存在的测试环境运行，未把初始环境错误记为通过。

```bash
python -m unittest discover -s .agents/skills/drug-research-report/tests -v
python -m pytest tests/unit/test_translation_quality.py tests/unit/test_reference_library.py tests/unit/test_chinese_report_integration.py -q
```

| 组别 | 实际结果 |
|---|---|
| 原toolkit回归 | 原27项保留并通过 |
| 原matrix_context回归 | 原16项保留并通过 |
| 新证据组装回归 | 25项通过 |
| 新toolkit输出保护回归 | 4项通过 |
| Skill测试合计 | **72项通过，0失败、0跳过** |
| 既有翻译/资料库/中文报告集成 | **49项通过，0失败、0跳过** |
| 聚焦总计 | **121项通过**，即原92项＋新29项 |

Skill frontmatter结构检查通过；`git diff --check`通过；新增/修改文档的相对链接已检查。
测试和复核读取的53份本地基线文件，其Git blob与固定远程head逐一一致。
本地是该基线的聚焦检查副本；远程提交在原完整Git tree上只增加本增量文件，
不以这个局部检查副本覆盖仓库其余文件或原件。

## 确定性用例与预期失败

| 情景 | 检查内容 / 预期 |
|---|---|
| 完整受控映射 | 所有14个section正确归位；identity/coverage/sources/conditions/text不改写；输入不变；复用validate |
| 未复核候选 | candidate→evidence_gap；not_checked/unknown、quote_match/verified原样；不得支持性升级 |
| 支持声明与审阅矛盾 | `支持性未核对；quote_match不可替代:C1` |
| 缺定位 | 已支持和候选均拒绝空/缺定位：`缺原文定位:C2/S1` |
| 摘要支撑关键直接主张 | `关键直接主张不能仅有摘要/元数据:C1`；abstract_only不能借webpage绕过 |
| 目录/片段伪装全文 | `目录/摘要/片段不得声明为fulltext:…`；metadata不能作为直接事实 |
| 本地局部覆盖 | 原catalog版本、哈希、页码、总数/读取数、truncated/has_more、提取失败和未关闭项完整保留 |
| 库不可用与旧索引 | error/stale_index/not_indexed/not_found/not_requested分别保留；不改变六源在线coverage |
| 重复ID | `source_id缺失或重复:S1`、`claim_id缺失或重复:C1`；不自动去重 |
| 缺字段/缺条件 | 不填日期/来源级别/审核/适用性/critical；关键条件缺失由原validator拒绝 |
| 确定性与空章 | 同一JSON产生相同结果；无生成时间/随机ID；无证据的章节只给机械缺口注释 |
| 已有输出 | JSON/Word/Markdown拒绝覆盖；悬空链接不跟随；Markdown并发创建者保留，撤销本次空Word |
| 原导出器集成 | 实际生成DOCX/Markdown；十四章书签、引用及可见错误/覆盖状态保留，medical_approval=false |

## 独立离线使用检查

另一协作线程按仓库Skill，用合成证据fixture、临时缺失资料库目录和显式正文查询执行：
`matrix_context → 证据包local_context → assemble_report → toolkit.validate → toolkit.render`。
实际matrix_context返回2并保存 `reference_library.status=error / fulltext.status=error`；
组装、结构校验和导出均返回0，未吞掉库错误。草稿有14章、17条claim，其中15条为
机械缺口/覆盖注释；C2继续为evidence_gap，原candidate状态另存。
这说明错误状态可以随草稿交付，不代表本地检索成功或来源支持已确认。
产物仅为临时合成流程检查，没有提交真实报告、客户资料或原文附件。

独立线程另将合成DOCX用当前LibreOffice转换为4页PDF并栅格化查看：中文字符不可见，
`fc-match` 将宋体映射到DejaVu Sans、Times New Roman映射到Nimbus Roman。
DOCX仍保留要求的字体声明，未安装字体或编造实际目录页码；本环境视觉检查**未通过**，
不能据此交付正式版面。该结果与上述结构/代码测试通过分别记录。
还观察到既有matrix_context在资料库失败时，reference_library的executed_filters仍有值，
而status=error且note说明未检索。组装层原样保留该状态，不由filters推断成功；
上游描述不一致留作后续reference_library任务，本次不改写它以掩盖失败。
原toolkit的Markdown参考条目仍只显示题名/URL/访问日期，版本和定位保留在JSON及DOCX；
独立Markdown不能代替完整证据包，本增量未另外扩写引用报告器。

## 未验收事项与远程检查

- 不构成医学真实性、语义支持、产品身份、指南适用性、完整覆盖或独立专业批准。
- 不实现应用自由文本抽取、上游证据自动审核、全部五地/PubMed检索或完整双语交付。
- 未验收真实药物端到端、全库原件和Windows/Office字体/分页；当前环境的合成文档视觉检查因中文字体缺失未通过。
- PR #2/#3继承的其他边界不由本增量验收；并行EMA修复及其独立测试见[EMA记录](EMA_IDENTITY_MATCHING_20260928.md)，不混入本次121项结果。
- 聚焦CI沿用原工作流，自动发现新增用例；最终head的真实CI结果在PR中记录，
  不挪用基线67a09ea的旧绿色结果。
- 未合并、未部署、未安装。仓库候选版本不表示客户端安装版本。
