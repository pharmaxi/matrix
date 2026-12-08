# 来源与中译台账交接到中文报告

S3在原有`evidence_bundle`之前增加`reviewed_evidence_dossier`输入，用同一条链路保留来源、完整所选原文、对应中译、报告陈述和研究条件。名称中的reviewed不代表内容已经获审签；待审原文、译文和陈述可以进入草稿，状态继续为缺口。

## 使用入口

在主页“从已整理证据生成中文报告”中选择本机JSON，核对药名、题名与记录数，然后提交。选择文件只读取本地；提交才发送到当前报告服务。生成后下载Word与完整证据ZIP。服务端仍是`POST /api/reports/generate`，携带`drug_name`及`reviewed_evidence_dossier`，沿用现有CSRF、任务状态与签名下载接口。

此输入与`evidence_bundle`、单独`evidence_translation_review`互斥。无台账时，普通药名检索尚不会自动创建已审阅台账；原检索摘要/目录报告的状态不因增加上传入口而提升。不得要求用户手拼十四章；上游按台账记录显式章节号，由原组装器归位。

## 台账内容

顶层字段为`schema_version: 1`、`kind: reviewed_evidence_dossier`、`title`、`drug`、`as_of`、`identity`、`coverage`、`sources`、`segments`、`claims`，另可保留`local_context`、`machine_checks`与`notes`。未知顶层字段拒绝，避免附件静默丢失。

| 记录 | 必需的追溯内容 |
|---|---|
| sources | 唯一来源ID、真实题名/链接/访问日期/版本、获取层级及来源对象；只有实际取得原件才写真实哈希 |
| segments | 唯一ID、source_id、原文定位、语言、selected_passage或full_document、完整所选原文及UTF-8 SHA256、原文审阅状态、中译对象 |
| translation | provided或not_provided；提供时保留完整所选段中译、SHA256、complete_selected_segment及译审状态；不得把摘要改名为全文译文 |
| claims | 唯一ID、显式section 1至14、segment_ids、候选/支持/推断/缺口状态、critical、支持审阅、适用性、研究条件、报告陈述与所用原文/译文basis |

`report_statement`保留既有中文陈述及SHA256、review、basis；basis逐条绑定segment_id、text_kind和实际文本SHA256。程序不抽取或代写医学陈述。来源/选段/陈述无对应、重复ID、药名不符和正文未与选段绑定均拒绝。

原文与译文完整范围、原件获取层级、报告使用范围分别保留。一个陈述引用不同获取层级材料时，编译结果保留逐来源层级，并按最有限范围传给原质量门；不能让全文源遮蔽摘要或目录源，也不能把不同范围强写成矛盾的同一层级。

## 审阅与变化追踪

原文、译文、陈述、支持性和适用性审阅状态为`pending`、`not_performed`或`caller_declared_reviewed`。后者仅表示调用方提交的专业审阅声明，程序不认证身份或医学质量。不得以`human_approved=true`布尔标记放行，也不得让机器角色声明专业批准。

审阅声明绑定本次文本哈希、来源身份/定位上下文及完整basis指纹。更改来源、原句、译文、陈述或研究条件后，旧声明不得继续生效。`segment_context_sha256`和`statement_basis_sha256`只计算绑定值，不制造审阅记录。合成fixture审阅只允许药名严格为`SYNTHETIC`；不得改名套用于真实药品。

候选、未知、未译或未审材料只能成为`evidence_gap`。未知身份不能宣称直接支持。不同盐型来源只有明确标识`source_role: different_salt_comparator`才可保留，且不能成为目标同盐直接支持。未关闭的证据冲突也不能声明为支持或推断。不能为消除缺口标签而提升状态。

## 原有执行链和附件

`reviewed_evidence_compiler`机械编译为原`evidence_bundle`，经`evidence_report_bridge`、`llm_integration.generate_dual_report`、原`assemble_report.py`与`toolkit.validate/render`生成十四章Word/Markdown草稿。没有第二套报告器。完整台账及编译审计、所选原文/中译、原始输入、本地资料库快照和旧报告附件随同保留。

受控台账路径不调用模型，也不按输入`local_file`读取磁盘；文件路径只是调用方提供的元数据。ZIP使用本任务已生成文件白名单。原不含新台账proof字段的bundle仍兼容；明确携带编译proof的输入不能改走旧入口绕过身份/审阅绑定检查。

生成成功只表示机械交接成立。全文取得、医学语义、地区现行性、目标制剂适用性、Word逐页渲染及真实专业/员工验收继续单列。真实试点来源与Word仅在授权本地目录保存；仓库保存实现、合成样例及核验记录。
