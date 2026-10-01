# Matrix阶段一构建与证据交接验证

日期：2026-10-01（Asia/Shanghai）。用户已授权按阶段实施并选华法林钠试点。基线为PR #9 `8cbafe71383d417f863246f25f26612074e50604`，候选分支`agent/matrix-stage1-build-20261001`。

## 本批具体结果

1. 保留已有48个直接依赖的锁定版本，迁移为唯一pnpm锁文件，固定pnpm 11.25.0 / Node24。清除无import的Radix分块引用；生产/分析/CDN脚本跨平台，API origin在生产实际生效，Compose/Docker/CI一致。
2. 前端真实App/DownloadPanel替代测试文件内的自造组件，修复错误组件条件Hook及失败不能重试；推荐/自定义剂型规格沿原输入交接，不换算或默认药品条件。
3. 显式受控证据经统一生成入口、真实POST及原组装器/校验/Word/Markdown渲染到十四章草稿，ZIP保留原始输入、研究条件、定位、双语对照、正文审阅范围及两个本地快照。原始自由文本、目录/摘要不自动生成科学支持。
4. 身份显式冲突、关键片段直接支持、无效契约、路径越界均拒绝；候选不晋级。新增报告接口要求fresh CSRF，单次签名下载及过期整包清理实际验证。
5. 华法林钠来源重查取得加拿大官方APO-WARFARIN PM入口及44页解析正文。后续有界原生GET确认加拿大DIN02242929产品/独立状态接口及NCBI ESearch/EFetch联通，表格视觉与专业中译仍未完成。FDA、爱尔兰国家路径和PMDA产品重核仍是局部取得；中国和PubMed完整原生分页尚未关闭。本批不计为五地查全。

## 固定版本及CI记录

已验实现提交：`f242c8fb3ecf705f1885847610ca32db381670da`；独立Draft [PR #10](https://github.com/pharmaxi/matrix/pull/10)。结果归档仅文档变更，不冒充再次代码验收。

| 验证对象 | 实际结果 |
|---|---|
| 本机Node24.19.0/pnpm11.25.0 | 绝对隔离缓存下干净冻结安装成功；生产构建成功，118/118前端测试，lint0错误/18警告 |
| Linux前端 | [PR运行36812379914](https://github.com/pharmaxi/matrix/actions/runs/36812379914) job110210048995：冻结安装/lint/生产build/coverage成功，11文件/118测试通过，0错误/18警告 |
| Windows前端 | 同运行job110210049190：同一冻结流程/脚本成功，11文件/118测试通过，0错误/18警告 |
| 原报告Skill及真实应用交接 | job110210049081：原75个unittest成功；133个pytest通过，包括真实server/create_app/worker/原导出器及CSRF/签名下载/安全回收；无外部适配器或假app替代 |
| 实际容器 | job110210492638：Node24/pnpm11.25前端Docker image实际构建成功；Nginx `-t`成功；镜像未发布、未运行用户服务 |
| 同一提交的另一触发 | [push运行36812314688](https://github.com/pharmaxi/matrix/actions/runs/36812314688)四个作业success；[报告技能聚焦运行36812379911](https://github.com/pharmaxi/matrix/actions/runs/36812379911)success，不把重跑计为新测试覆盖 |
| 内容/配置检查 | 18个构建文件/7个JS/4组gzip与brotli压缩，4入口资产存在、压缩逐字解压一致，无公开source map/开发标记/固定localhost API；自定义API origin另有本机实际构建检查 |
| 结构及保护 | 两个Skill结构有效，7个变更Python文件AST通过；原件/catalog/原导航与基线无差异；原工作checkout保持feature/clinical-reference-library且干净 |

远端计数通过GitHub专用job日志工具实际取得、解码并核对，日志保存本机QA证据；没有把作业绿灯单独当测试计数。双平台118为相同用例在不同环境执行，不重复相加。

## 华法林钠S2有界联通探测

旧11:27–11:31网页记录不覆盖。11:54默认沙箱4次请求均在套接字权限处阻止，无HTTP响应；获得公开GET网络工具批准后11:55另4次均HTTP200，合计8次后停止。间隔至少0.5秒、每次timeout15秒、TLS验证开启、无key/账号/代理绕封锁。

- [NCBI ESearch实际式](https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=warfarin%5BTitle%2FAbstract%5D&retstart=0&retmax=5&retmode=json)：`warfarin[Title/Abstract]`当时Count30,466；真实QueryTranslation取得，仅5个PMID。它不是最终MeSH/别名集合、钠盐专题或九主题查全数。
- [EFetch实际请求](https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=42816231%2C42813714&retmode=xml&rettype=abstract)：仅前2条元数据/摘要；非全文或目标钠盐制剂直接支持。
- [加拿大产品](https://health-products.canada.ca/api/drug/drugproduct/?din=02242929&lang=en&type=json)：实际DIN02242929→drug_code66767/APO-WARFARIN/APOTEX INC；不从ai_group_no臆推成分剂量，响应未含剂型/途径/PM链接。
- [独立状态](https://health-products.canada.ca/api/drug/status/?id=66767&lang=en&type=json)：Marketed，history_date/original_market_date2000-10-16；产品last_update_date2026-02-16不是状态日期。只关闭这个DIN的状态获取，3 mg及其他产品仍待核。

4个实际响应的URL、时刻、状态、原始字节和SHA256均保存并重算一致。Count超过10,000边界，下一批采用可复现分主题/日期分段计数、PMID去重与完整取得记录；不能只retstart递增声称取完。

## 本机诊断与未掩盖的边界

- 原冻结安装实际报`ERR_PNPM_OUTDATED_LOCKFILE`；旧pnpm条目与当前声明失配。迁移参考已有匹配npm锁版本，不借修复浮动升级框架。
- 一次pnpm安装因相对store路径解析偏离隔离目录，触及既有`F:\.pnpm-store`缓存；已停止此配置，未删除或清理共享目录。后续使用绝对候选tmp store/cache，重新清空本候选node_modules并完成干净冻结安装。本轮不声称最初所有缓存写入都在隔离目录。
- 原前端套件真实出现11失败和1未处理rejection；修复mock缺失、与实际折叠/文案失配的交互及真实失败恢复逻辑，未删负例或降低lint规则。初期19项警告，关闭快捷键闭包遗漏后最终18项，仍不冒称零警告。
- 原报告Skill Windows符号链接反例仍受WinError1314限制；以UTF-8明确消除编码误报后保留权限限制，由Linux完成。实际ASGI只替换外部检索/模型调用，无adapter或假app替代；认证关闭为隔离软件测试，不能当账号/共享权限验收。
- 原件、catalog及既有导航不改，未启动用户运行服务；无付费模型调用、实际员工测试、Office视觉验收或生产发布。下载的依赖在候选副本中使用，未安装全局客户端。

## 下一阶段及保留状态

本批实现的是显式受控交接基础；普通查询不自动产生完整证据包，受控正文中译记录是调用方声明且未认证，不能将机器字段审计冒称专业翻译完成。`sources.status`等扩展字段的获取失败/历史可读缓存语义仍待S2统一，不从未经统一定义的字段推导科学支持。

下一批按华法林钠S2执行真实源与PubMed原生分页、获取层级及可恢复记录，再交S3做原文/事实/译文/报告映射。17个待OCR/专业核对PDF页、M10公式及6份其他格式继续逐项关闭；独立使用者、专业负责人和Office实际参与在S5记录，AI不代签。

构建约定核对了[pnpm冻结安装](https://pnpm.io/cli/install)、[锁文件导入](https://pnpm.io/cli/import)及[Vite环境/模式](https://vite.dev/guide/env-and-mode)官方说明；软件依赖、构建结果和医学证据验收分别记录。
