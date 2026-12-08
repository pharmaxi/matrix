# 显式候选提取与双语检索

本入口用于原参考资料库中扫描页、图片公式或其他格式的派生文字交接。原目录、原件、既有Word侧包和默认索引仍由`reference_library`维护；候选文字必须显式指定独立包与独立索引，不自动入库或替换原件。

## 使用方式

```powershell
python -m reference_library index --extraction-bundle run/candidates.json --out run/candidate.sqlite
python -m reference_library search "实际查询词" --fulltext --extraction-bundle run/candidates.json --index run/candidate.sqlite
```

候选结果的`scope=explicit_candidate_extracted_text`只覆盖申请的候选范围，不能算作400文件全库或整份原件查全。默认登记检索和默认正文索引不会隐式使用该包；候选CLI禁止写入默认索引，已存在的输出不覆盖。

原文和已提供候选中译分别匹配完整查询词，同一单位不重复计数。`matched_text_kind`说明命中原文、候选译文或两者，`original_excerpt`与`candidate_translation_excerpt`分别保留。原`excerpt`仍是原文，不能把机器译文冒充原句；候选中译的`provided_candidate`与译审`pending`并存。

## 输入及追溯

顶层`schema_version=s4-extraction-candidates/v1`，含`bundle_id`、`created_at`、`source_root_sha256`、`catalog_sha256`、`catalog_text_sha256`、`status=candidate`和`documents`。根哈希仅用于绑定既有库，不能作为读取路径。文档含登记file_id、source_sha256、format、method、process、scope、coverage和units。混合文档`method=mixed`且`process={}`，每个单位分别给实际方法/处理声明，避免汇总成功标记遮盖未处理范围。

单位含唯一unit_id、结构化location、文字及UTF-8 SHA256、候选/待审状态、人类批准false。可附所选中译及hash、原图hash、完整原OCR文字/hash、前后校正hash和理由。原OCR、AI校正与候选中译分开；方法/语言/字符存在不能自行证明文字正确或专业支持。

| 定位类型 | 独立机械核验和范围 |
|---|---|
| physical_pdf_page | 实际登记PDF的1起物理页，按真实页数检查；印刷页不代物理页 |
| word_block | 真实DOCX的安全部件和XML节点/正文块/表格单元；不编原Word固定物理页 |
| legacy_word_sidecar | 旧v1侧包hash及原定位核对；转换PDF的页码/hash单独保留，只是转换副本坐标 |
| excel_cell / excel_structure | 真实sheet/cell或原OOXML结构节点；不重算公式、不访问外链 |
| zip_member | 真实安全相对成员；可再绑定内部Excel位置，不解压或执行内容；列成员不当读完整正文 |

`coverage`按申请的位置统计候选存在：requested、extracted、unextracted及非空limitations。某页已有部分候选不说明该页全文完整；文字缺口、图形未辨、版次/现行性/项目适用性继续记录，不能靠计数关闭。

## 验证边界

原件只从`ReferenceLibrary.file_path(file_id,verify=True)`获取并保存不可变字节快照。包/原目录/原件改变使候选索引过期；SQLite元数据、行内容和译文列对照原包，读校验与取片段使用同一快照。错误结构/孤立或重复ID/跨文件/越界页/不安全ZIP路径/未知方法/矛盾OCR标志/人工批准/陈旧绑定均拒绝。

入口不重新执行各类原生抽取或逐字认证调用方文字，输出明确`text_source_relation=caller_declared_not_literal_verified`。定位/hash绑定与独立原件/图像读核分开，真实包的字面和语义校对另有记录。目录、当前法规、目标制剂适用性、科学支持和人类专业签审不因候选索引成功而提升。

## 本机Windows OCR适配器

`scripts/ocr_local_images.ps1`以Windows PowerShell 5调用已安装`Windows.Media.Ocr`，只接受显式图片清单和新输出目录，每次1至128输入；不安装语言、不上传、不调用模型。清单登记file_id、source_sha256、image_path/image_sha256，实际引擎语言由`-LanguageTag`选择并检查是否已安装。file_id及可选unit_suffix禁止路径控制符，图片SHA在识别前核验，保留全部未审原文字和边框坐标。

source_sha256/源语言是调用方元数据，不由这个图片引擎认证；登记源关系另由候选包/原件核验。引擎没有置信值接口时记null，不能造高置信。源语言与引擎不匹配应明确记录，日文模型未装不能冒称日文OCR成功。原图、识别输入、校正和中译hash分别保留；原图无法辨清不得猜字。此适配器处理输出是原OCR候选，不是医学批准文字。
