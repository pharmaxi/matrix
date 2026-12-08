# 临床资料库接入与使用

Matrix药品调研总入口为`.agents/skills/drug-research-report/SKILL.md`。
其`matrix_context.py`复用本模块生成本地候选包，可显式请求已有索引的正文片段；
不复制目录、原件或索引，不将候选自动变成药品事实。职责与交接见
[调研架构](DRUG_RESEARCH_ARCHITECTURE.md)及[接入契约](../.agents/skills/drug-research-report/references/MATRIX-INTEGRATION.md)。

本模块接入已有 BE、一期临床和跨项目共性工作资料，包含 192 个资料条目、400 个文件记录、399 份按 SHA256 去重的原件。原始文件保留，软件许可证不改变第三方资料的使用条件。

## 本地检索次序

按 [共用导航与渐进检索规程](../.agents/skills/drug-research-report/references/SEARCH-EVIDENCE.md#本地导航与渐进检索) 执行；规程由报告Skill唯一维护。

先明确定位、查全或现行性问题，再从 [可读目录](../reference_data/browse/README.md) 或已知文件ID/原名选择候选；需要条款内容时查询已有正文索引，随后回查原件邻域、表头和脚注。证据不足再扩大检索范围。查全须核分页及未提取材料；现行性另回查原始发布者。以下命令和接口边界保持原有含义。

## 入口

PharmaIntel 顶部新增“临床资料库”。后端提供 `/library` 页面，页面支持登记信息筛选、文件编号查询、原件下载和已提取正文检索。

也可独立运行，无须配置模型或在线药品数据源：

```bash
pip install -r requirements-reference.txt
python -m reference_library verify
python -m reference_library search "M10" --topic 07
python -m reference_library index
python -m reference_library search "incurred sample reanalysis" --fulltext --limit 5
python -m reference_library serve --port 18766
```

独立服务仅监听 `127.0.0.1`，打开 `http://127.0.0.1:18766/library`。完整 PharmaIntel 服务使用原有 `python server.py`，资料库路由与原服务共用监听地址和中间件。Vite 开发模式为资料库入口与 API 配置了代理。

## 融合方式

1. `main.run_query_pipeline` 和 `server.run_pipeline_sync` 在在线来源查询前执行本地目录检索，保留实际药名查询、剂型/规格请求和未执行的身份筛选。
2. 药名关键词候选与跨项目通用参考分别记录。关键词命中不等于该药有产品特定指南，更不等于获批、BCS分类、BE结论或豁免。
3. 保持 `llm_integration.generate_report` / `generate_dual_report` 统一入口和既有翻译审计。原文输入不被修改；资料目录中的题名、ID和版本属于引用元数据，单列在报告附录，不计作指南全文翻译。
4. 自动前置检索只读取登记信息。全文查询由用户明确发起，只返回真实提取的页内片段和PDF物理页码。没有用模型生成引文、翻译全部原件或宣布项目适用性通过。

## 数据结构

- `reference_data/catalog.json`：便携目录，保留原文件ID、题名及依据、版次、来源、日期、语言、发布地区、业务标签、中文状态和未关闭事项。
- `reference_data/files/`：内容地址化原件；同 SHA256 只保存一份，多个原记录仍分别保留。
- `data/reference_index.sqlite`：本机生成的正文索引，不提交 Git。通过文件ID、SHA256和格式组成的索引指纹发现内容变化；只有元数据变化时可继续使用原有文字索引，并展示当前元数据。

可用 `MATRIX_REFERENCE_ROOT` 指向采用本模块 schema 的其他目录，用 `MATRIX_REFERENCE_INDEX` 指定本机索引路径。配置路径缺失会明确报错，不会静默换用另一份资料。无需某台电脑的固定盘符或绝对路径。

导入已有资料库：

```bash
python scripts/import_reference_library.py "<资料库根目录>"
```

仅复制原登记清单中的文件，每份核对大小和SHA256；越界路径、重复ID及相同ID替换为不同内容会拒绝。新增版本应使用新文件ID。

## API

| 路径 | 用途 |
|---|---|
| `GET /api/library` | 数量、主题、筛选项、后续核验事项 |
| `GET /api/library/search?q=M10&topic=07` | 登记信息查询，含分页与实际过滤条件 |
| `GET /api/library/fulltext?q=ISR` | 已提取正文查询，含PDF物理页码与摘录范围 |
| `GET /api/library/files/ICH046-F007` | 按已登记ID返回原件，发送前核对路径与SHA256 |

正文索引不存在、索引内容指纹过期、查询错误与未命中分别返回不同状态。正文模式当前不支持地区/主题过滤，界面相应禁用这些控件，CLI拒绝组合使用，避免把未执行的过滤描述成已执行。

## 解析与资料边界

PDF通过隔离进程逐份提取文字并设置超时，防止单份异常中断整批。索引生成成功不代表OCR、图表结构恢复、全文准确转录或医学语义核准。DOC、XLSX和ZIP原件可下载，但当前不自动提取正文。网页保存本仍是网页快照，只有摘要的论文明确保留摘要身份。

本轮重新尝试核心CDE中文与DSUR附件共9项，均未取得可核验正文，保留失败记录，没有关闭这些缺口。原有中文译稿、TFDA区域中文和MSSO支持文件不因此升级为CDE当前官方译文。

当前功能测试、实际索引覆盖及已知限制见 [接入核验记录](REFERENCE_LIBRARY_VALIDATION_20260928.md)。


## 2026-09-30 提取补充

[31处缺口逐项分流与P0处理](REFERENCE_LIBRARY_GAPS_20260930.md)：P0 7、P1 22、P2 2。7份Word文字进入派生索引，其中M10问答仍缺公式图片；未做OCR、未重跑全库验收。更新代码后须用原有 `python -m reference_library index` 重建索引。

## 2026-10-01 员工查阅候选

[员工入口](../START_HERE.md)与[操作说明](EMPLOYEE_LIBRARY_GUIDE.md)集中提供可读分类目录及原名检索方法。以上9月28日其他格式概括按历史记录保留；当前Word增量以9月30日补充为准。旧导入脚本是快照导入器，不能用仅含新增资料的清单当作安全增量更新。

本候选新增原文件名和原分类路径的员工检索；药品前置查询显式保留原题名/关键词范围，不因文件夹含药名就扩大为产品证据。原件、catalog和专业支持/适用性状态不改变。
