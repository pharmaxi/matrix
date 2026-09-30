# 文献库安全增量更新：WP2-A 候选快照

状态：开发候选；不合并、不部署、不切换运行库、不启用自动入库或邮件。
基线：PR #5 / `c79446576f7c62a2fbac29085c08545baea6d83b`。

## 对员工和资料管理员分别意味着什么

员工继续用PR #5的可读目录，入口和原件不变。新增文献的收集与专业复核不要求普通员工运行脚本。此增量先解决维护端“不丢库、不覆盖、不误放行”，不是已经开放的一键更新网站。

资料管理员在受限、隔离的输入目录准备已取得且有使用授权的原件和增量清单，先预览，再将整个基线加增量生成到一个新的候选目录。原库从头到尾只读；失败仍使用原库，不能把失败目录当作已入库。

## 已实现与未实现

已实现：追加文件/来源记录、同内容复用、既有ID内容/元数据保护、原名/分类保持、候选版本关联、独立日期依据、预览哈希、输出路径隔离、全文件校验、重复执行复验、并发排他目录、末步发布目录文件、失败保留现场、更新回执与历史链。

未实现：网页抓取、受控库原位修改、旧记录元数据修订、自动删除/替代旧版、人工批准身份验证、专业适用性判断、运行库切换、业务页写入接口、索引/导航自动刷新、共享服务部署、定时任务及邮件。WP2不是全部完成；本次是写入前的安全准备层。

## 命令与状态

在候选代码的隔离副本执行，不能借用正在运行的本地医药工作流。base是资料根目录，包含catalog.json和files/；inbox是另一个受限输入目录；destination必须是二者之外的新目录，父目录应事先存在。

```bash
python -m reference_library.incremental plan \
  --base /approved-copy/reference_data \
  --bundle /isolated-inbox/bundle.json
```

plan只读并输出变更清单和plan_sha256。维护人员检查旧/新数量、拟新增ID、复用ID、版本和缺口后，再使用同一个摘要：

```bash
python -m reference_library.incremental stage \
  --base /approved-copy/reference_data \
  --bundle /isolated-inbox/bundle.json \
  --destination /isolated-candidates/batch-001 \
  --expected-plan-sha256 <刚预览得到的完整SHA256>
```

Windows可将命令写在同一行并给本机路径加双引号；不得使用运行中的目录。

| 状态 | 含义 |
|---|---|
| planned | 预览已完成，未写任何候选文件 |
| staged_pending_review | 新候选库生成完成，尚未专业复核或启用 |
| already_staged | 同一个基线、输入、计划和目标经逐文件复验一致，没有再次追加或写回执 |
| failed / 退出码2 | 无成功结论；查看错误，不得理解为已经入库或没有新文献 |

再次对原基线、同一输入和同一目标运行是幂等的；不能把已生成候选当base后重用原update_id。基线、输入或目标被改动时应重新预览，不跳过冲突检查。

## 增量清单契约

bundle顶层必须且只能有：schema_version（整数1）、update_id（1–64位字母数字下划线/连字符）、base_catalog_sha256、catalog_version（新的目录标签）、sources、files、version_links。缺字段、未知字段、重复JSON键、NaN及重复ID都拒绝。

sources仅增加来源或逐字段一致地重申既有来源。既有来源不得借新增操作改写。新来源需id/title/topics/url/status，status固定为“候选入库，待专业复核”；不能声称旧核验已完成。

files中每项包含record/input_path/dates。record沿用既有catalog.files字段，不另建事实数据库。必须提供读取器所需字段以及ID、原题名/名称/路径、来源URL、格式、字节数、SHA256、分类等。字段清单在 `reference_library/incremental.py` 的FILE_REQUIRED/FILE_OPTIONAL中闭合定义。所有科学内容仍由来源与复核流程负责，不从文件名自动生成。

新record的is_default和project_applicability_verified必须为false；file_status必须为“候选入库，待专业复核”。acquisition_state只能是“已取得文件，全文完整性未核验”“仅摘要”或“网页快照”，不能通过机器入库提升为全文已核准。未知原文件版本填明确的“未核实”，不编造日期或监管结论。新登记的旧式核验日期字段必须留空；本次系统处理时间只写到更新回执。

input_path是相对bundle目录的路径。文件必须实际存在且大小/哈希一致；目标asset_path必须为files/<SHA256>.<格式后缀>。同一内容已在基线时可以input_path=null。复用既有file_id时record须与原记录完全相同且input_path=null；不能替换字节或元数据。新增格式限pdf/doc/docx/xlsx/html-text，不执行文件内容；ZIP和可执行内容不作为本次新增格式。扩展名检查不等于恶意文件扫描或格式完整性鉴定。

日期对象必须显式包含：

```json
{
  "published_on": null,
  "revised_on": null,
  "effective_on": null,
  "retrieved_at": "2026-10-01T09:00:00+08:00",
  "basis": {"retrieved_at": "实际获取日志编号及定位"}
}
```

以上是格式示意，不能作为真实获取日期使用。非空发布日期/修订日期/生效日期各自需要basis。未知保留null；未来生效日期允许登记，不会因此变成当前适用。程序仅核查格式和依据字段存在，未验证依据真实性。

version_links每项为old_file_id/new_file_id/kind/basis。只能连接基线已有记录与本批新记录，kind限revision_candidate、translation_candidate、supplement_candidate；均保留pending。不会自动确认替代关系、改变旧版is_default或中国采用状态。历史报告和已批准方案不改写。

## 写入、恢复与可追溯性

1. 首先校验基线全部登记原件，并对整个基线文件树生成摘要；保留既有sources/files、未关闭事项、获取失败、中文审计及未知扩展字段。
2. 只向排他创建的新目录复制文件，原件不与基线建立硬链接，防止候选编辑影响原库。新候选保留旧提取文件与审计历史；不复制browse/和SQLite旧缓存。
3. 完整目录JSON先写入update_receipts/<update_id>.catalog.json，冲突或任何复制错误立即失败；正式catalog.json此时不存在。发布前复查基线、清单和输入文件是否变化。
4. 写入回执后，用os.link以不覆盖方式最后建立catalog.json名称。已有同名文件或文件系统不支持硬链接即失败，不退化为覆盖写入。这只用于同一候选目录内的目录文件发布；原件全部独立复制。
5. catalog.json尚未发布的目录不是有效候选；即使已有“准备”回执也不能只看回执判断成功。失败目录保留诊断，不自动删除可能存在他人工作的位置，检查后换新目标重试。无需恢复原库，因为没有修改或切换原库。
6. update_receipts记录输入/基线/候选摘要、文件清单和实际系统时间；catalog.incremental_updates保留日期依据和待核版本关系。回执是技术完整性记录，不是数字签名、身份认证或人工审签。

封存候选按回执严格复验。新增导航、索引等派生输出需另行受控生成及记录；修改封存候选文件树后，旧回执不再证明当前整包一致，重复stage会拒绝。这是明确边界，不绕过它伪造幂等成功。运行库切换、相关报告影响分析及受控放行留待后续阶段。

适用环境为有访问控制的本地文件系统，防合作写入并发和常见误操作，不声称抵御恶意进程持续替换父目录。网络盘、断电持久性、FAT等不支持硬链接的文件系统尚未验收，不可声称数据库级事务或生产高可用。

## 验证与下一阶段

本次必须覆盖：400→401合成增量不减少旧记录；同内容多ID；改动旧ID/来源拒绝；基线/输入并发变化拒绝；目录重名、链接路径、半途故障和发布冲突；重复执行；日期未知/未来生效；虚假批准、默认采用和完整性提升被阻断。全库用例必须在完整仓库CI真实执行，不能用测试夹具替代。

CI只读GitHub内容，在临时目录运行测试并保存日志，不提交真实新文献、不提交候选测试库、不自动推送或部署。详细结果见 `REFERENCE_INCREMENTAL_VALIDATION_20261001.md`。

技术参考（实现参考，不是药监强制标准）：[Python os.link与文件操作](https://docs.python.org/3/library/os.html#os.link)、[GitHub Actions permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)。
