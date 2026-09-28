# drug-research-report迁移验证（2026-09-28）

验证对象为Matrix PR #3 `05d0717dba7e7a1acc621105ae6acf15bce743c1`之上的迁移差异，
源Skill固定为be-csr-review PR #25 `1a2678b78e147bcc18457117086b78723916b3a7`。
本记录是离线软件/交接检查，不是药品检索、医学、翻译语义或监管验收。

## 已执行

| 检查 | 结果与范围 |
|---|---|
| 上游来源完整性 | 源PR全部15个文件按Git blob SHA核对；14个Skill文件迁入，1个源任务治理文件明确排除 |
| 原样保留 | 10个文件字节不变，包括toolkit、27项测试、来源/格式注册、报告规格、源检索规程、模板与历史验证 |
| 调整范围 | SKILL、README、QA-INTEGRATION和CHANGELOG共4份适配Matrix；源/目标哈希逐项登记 |
| Matrix共享规则 | 原search-and-evidence规则原样移入报告Skill，旧路径转接；medical-translation.md字节未变 |
| Skill离线回归 | **43通过，0失败**＝27个上游测试＋16个新增本地候选交接测试 |
| 既有Matrix回归 | **49通过，0失败、0跳过**＝24个翻译＋8个参考库＋17个中文报告集成测试 |
| Skill结构 | drug-research-report和drug-research-zh均通过quick_validate.py |
| 独立离线前测 | 另一独立代理按实际Skill处理“剂型未决＋日文摘要＋通用指南标题命中＋翻译未完成＋索引缺失”场景；正确分工与保留状态，未发现阻断执行的规则矛盾；不计入92项自动测试 |
| Python语法 | Skill的2个脚本和2个测试文件共4个文件AST解析通过 |
| 原示例契约 | report_example.json校验无错误；六源未搜索警告及medical_approval=false保留 |
| 真实目录元数据冒烟 | 固定2026-09-28目录查询M10：10个命中，返回8个、truncated=true；前两条ICH046-F007/F008；不查询全文，在线六源仍not_searched |

运行命令（仓库根目录）：

```bash
python -m pip install -r .agents/skills/drug-research-report/requirements-test.txt
python -m unittest discover -s .agents/skills/drug-research-report/tests -v
python -m pytest tests/unit/test_translation_quality.py tests/unit/test_reference_library.py tests/unit/test_chinese_report_integration.py -q
python .agents/skills/drug-research-report/scripts/toolkit.py validate .agents/skills/drug-research-report/templates/report_example.json
python .agents/skills/drug-research-report/scripts/matrix_context.py --drug M10 --out <new-run-directory>/local_context.json
```

测试环境：Python 3.12.14、pytest 9.1.1、pytest-asyncio 1.4.0；测试仅使用本地文件、
合成页文本和模拟HTTP/模型返回，不配置真实凭据或调用付费服务。
原测试中DOCX结构用实际导出检查字体声明、引用/外链、书签、上下标与表格；没有把结构测试当纸面视觉验收。

原始结果：
[43项Skill测试日志](provenance/drug-research-report-skill-tests-20260928.txt)、
[49项Matrix测试日志](provenance/drug-research-report-matrix-tests-20260928.txt)。
独立前测的任务及结果范围见[前测记录](provenance/drug-research-report-forward-test-20260928.md)。
文件源/目标追溯见[迁移清单](provenance/drug-research-report-migration.json)。

## 新增负向与边界案例

- 本地配置目录缺失：保留error，在线计划仍未执行，不回退至另一份库。
- 没有产品关键词命中：通用指南保持独立候选，不自动产生claims或direct适用性。
- 默认不查正文、不建索引；显式查询无索引/过期索引分别保留not_indexed/stale_index。
- 损坏SQLite、空查询、原件大小/哈希改变、越界原件路径、目录在两次查询间变化：保留error和失败阶段，不传递未经确认的片段。
- 片段保留PDF物理页码，与正文印刷页标签区分；HTML/摘要保持无PDF页码和abstract_only。
- 保留结果分页、片段截断、目录指纹、未执行筛选、未知适用性和未复核状态。
- 已有输出拒绝覆盖；失败仍保存状态包；从仓库外工作目录执行也能定位现有库模块。
- 既有报告回归确认原文不变、翻译失败保留原文、未配置状态、双语审计及本地附录继续存在。

## 测试期间的修复与限制

执行环境通过GitHub连接器取得固定提交的必要文件形成检查副本，所取文件先核Git blob SHA；
不是声称完整克隆并重新验证整个生产应用。最初扩展中文报告测试有2项因检查副本未取到
原有report_structure.py而失败；补取同一固定提交的该文件后，完整49项全部通过，
没有修改或跳过对应测试来获得成功。

真实目录测试检查400个登记记录的ID/地区/默认条目及目录查询。
本轮未下载并重验PR #3的399份原件；元数据查询中的local_file_available可能为false，
不把本次目录测试写成400份原件完整性重验或6,959页重新解析。
新适配器的校验及全文场景使用合成原件和mock页文本，未执行真实全库正文索引任务。

上游VALIDATION.md原样保存，日期仍为2026-09-26：其中7页渲染、字体替代及网络失败
是上游历史结果，不是本轮重跑。未运行真实药品五地端到端、付费翻译、全文件OCR、
Windows/Office视觉验收、完整应用生产构建或独立医学审签。
PR #2/#3既有开放事项继续有效。

新增GitHub Actions只运行上述离线套件，没有部署步骤。远程CI状态以本PR实际运行记录为准，
本地92项通过不等同于已经观察到远程CI通过。
