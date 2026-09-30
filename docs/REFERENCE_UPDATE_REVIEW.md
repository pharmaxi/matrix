# 文献更新差异与逐条复核：WP2-B

基线：PR #6 / `41aa89426033e90fe91ed66e90abec3e75e90452`。本阶段是待审意见工作页，不是生产发布或签名系统。普通员工继续使用PR #5目录，原入口不变。

## 1. 业务人员会看到什么

维护人员用既有基线、原增量清单和WP2-A封存候选生成一份独立复核包。打开 `review.html` 即可按新增文件、新增来源、候选版本关系阅读，无需运行Python或理解JSON。每项显示题名、文件ID、原名、版本、来源、日期及输入方提供的依据。

版本关系页并排显示旧/新登记字段及存在性；**只比较目录字段，未执行原文逐条比较。**哈希、题名、日期或字段变化不能直接被写成“监管要求发生实质变更”。主文/问答、语言、地区及项目适用性仍需专业人员核对。

支持四种意见：“建议纳入（非批准）”“要求补充或更正”“暂缓判断”“建议不纳入”。未填项目仍显示未复核，不用空白意见充当成功。建议纳入必须填写本项关联文件、真实原文位置及核对说明；程序只检查字段完整，不替代专业阅读。

复核页面内可按题名、原名、ID等字段或对象类型筛选；隐藏不会删除已填写意见。完成后点击“导出本次复核意见”生成JSON，交维护人员核验。关闭前要导出，页面不自动保存。纸面/浏览器打印仅供阅读，不成为电子签名或批准文件。

## 2. 先核实输入，再产生可读差异

复用 `reference_library.incremental.prepare` 和 `verify_candidate`，重算计划并验证候选目录、原件及回执，不相信任意上传的“已通过”标记。复核包绑定：基线文件树、基线目录、增量输入、计划、候选目录和候选回执SHA256。每个复核对象再绑定自己的内容摘要。

文件、来源与版本关系各是一个复核对象。原未关闭事项、获取失败和中文核验记录完整单列，不因新增一份文件就自动关闭。未知日期继续为null，日期依据是输入方陈述，不默认独立核实。

原件仍在候选库，不随HTML复制；按文件ID和校验值回到受控原件。页面提供登记的来源链接，点击前后均不宣称已完成在线可达性检查。页面加载及填写不发网络请求，不载入第三方脚本；打开来源链接是使用者主动操作。

## 3. 维护人员怎么使用

仅在获准的隔离副本操作，不占用正在运行的本地工作流。先按WP2-A取得完整候选库，再生成独立复核包；输出不能位于基线、输入清单目录、候选目录内，也不能覆盖已有输出。

```bash
python -m reference_library.update_review build \
  --base /isolated/base/reference_data \
  --bundle /isolated/inbox/bundle.json \
  --candidate /isolated/candidates/batch-001 \
  --output /isolated/reviews/batch-001-v1
```

这些路径仅为示意。输出目录含 `review.html`、`review.md`、`review.json`、`review-record.json` 和最后生成的 `manifest.json`。`manifest.json`缺失表示未完成，不能凭部分HTML或JSON宣称导出成功。候选库及旧复核包均保持原样。

收到意见JSON后，使用同一基线/增量/候选与当前复核记录核验：

```bash
python -m reference_library.update_review record \
  --base /isolated/base/reference_data \
  --bundle /isolated/inbox/bundle.json \
  --candidate /isolated/candidates/batch-001 \
  --decisions /isolated/submissions/review-proposals.json \
  --prior /isolated/reviews/batch-001-v1/review-record.json \
  --output /isolated/reviews/batch-001-v2
```

首次空白历史可不传prior；后续维护必须传当前权威记录。省略prior不是清空历史的授权。多人同时收到旧工作页时，不静默合并；旧历史摘要的提交会被拒绝，需基于当前记录重新生成页面并确认意见。

`build --prior <当前记录>`可重新生成带历史的工作页。对本人上一条意见的更正，须明确勾选并填写新的理由；系统按自述姓名/角色/意见来源检查supersedes，只允许接续该身份元组的最新意见。旧记录永久保留于新历史文件，未修改旧文件。

姓名和角色没有认证，不能防止冒名；不可把这项结构检查宣传成授权审批。生产级身份管理和不可抵赖签名尚未实现。

## 4. 意见不是放行

JSON意见包含：schema_version、package_sha256、expected_ledger_sha256、reviewer、recorded_at、items。reviewer的kind只能为human_declared或ai_assisted，角色限资料维护/临床/统计/生物分析/质量。记录时间来自填报方，未做可信时间认证。

每项包含subject_id、subject_sha256、decision、rationale、evidence、supersedes。依据只可引用本项关联文件ID；原文位置和核对说明不得为空（建议纳入）。不接受`approved`、`human_approved`、任意身份认证字段或未登记对象。本文档和代码不是医学事实数据库，不向报告claims自动写入新结论。

新记录使用事件摘要链保存顺序和显式更正关系，检测意外修改及错版本复用；**摘要链不是数字签名，掌握全部文件的人仍能重新计算，因此不能证明作者真实性或抵御恶意重写。**当前为受控单一维护人员的离线工作流，不是有中心并发控制的多人服务；两份基于旧历史的分叉输出须人工识别并处理。

进度分别显示：未复核对象、阻塞对象、分歧对象、历史意见总数和当前意见数。一个人建议纳入，不能覆盖另一个人的暂缓或不纳入意见。各自明确更正后保留历史。即使全部建议纳入且没有分歧，workflow_state仍为`proposals_only_pending_authorized_review`，clinical_approval、identity_verified、runtime_switched始终为false。

新旧版本正式替代、现行性确认、项目适用性和对外报告批准仍须既定专业及质量流程。发现证据变化时旧复核包被拒绝，不给新的文献版本继承旧意见。

## 5. 安全与残余限制

复核输出位于候选之外，避免破坏WP2-A封存候选的整包摘要。输入和输出支持符号链接拒绝、排他新目录、最后完成标记、覆盖及并发输入变化检查；失败保留现场但不改源库，不自动清理别人的工作。底层文件系统和受限工作区假设沿用WP2-A；网络盘、断电持久性及恶意进程持续换路径未验收。

HTML将外部文本当作数据，使用转义JSON和textContent，不执行来源中指令；内容安全策略默认禁止网络加载。浏览器导出的JSON仍是不可信输入，必须由record重新验证。不得向页面填写患者、受试者、申办方秘密或其他不必要的敏感数据。生成的复核包继承输入资料的保密限制，不因是HTML就允许公开。

未实现：真实新指南的抓取、正文语义差异、审批认证、旧目录元数据修改、正式替代决定、运行库切换、候选/导航/索引统一发布、自动邮件和共享服务。下一阶段应围绕受控派生包一致性与授权放行接口，不把本阶段的意见记录绕过为自动入库许可。

## 6. 合成演示与验证

```bash
python scripts/demo_update_review.py --output /new/isolated/synthetic-demo
```

该命令生成清楚标注“合成演示”的假数据，只用于操作练习；不向真实文献库增加记录。不能把演示中的名称、日期、意见或URL当监管事实。输出目录须不存在。

```bash
MATRIX_WP2_FULL_CORPUS=1 MATRIX_WP2B_FULL_CORPUS=1 \
  python -m pytest tests/unit/test_reference_incremental.py tests/unit/test_update_review.py -q
python scripts/check_review_browser.py --output /new/isolated/browser-test
```

完整库验收必须在完整仓库检出中执行。浏览器脚本用Chromium实际填写、拦截不完整意见、导出JSON并交Python验证，同时测试筛选不丢意见及来源脚本注入无效；合成UI测试不是员工独立使用或Windows实机验收。具体执行结果见 `REFERENCE_UPDATE_REVIEW_VALIDATION_20261001.md`。
