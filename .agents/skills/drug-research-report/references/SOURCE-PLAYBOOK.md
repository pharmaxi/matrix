# 数据源、检索策略与覆盖边界

登记基线：2026-09-26。下面记录官方入口和工作方法，**不代表每个产品已查询、每个接口已联通**。每次具体药物任务重新验证网页、产品与版本。官方入口清单见config/source_registry.json。

## 1. 五地监管检索矩阵

|来源|必须检索/定位|必提取字段|不能据此作出的推断|
|---|---|---|---|
|FDA|Drugs@FDA产品与审批资料；当前说明书、临床药理/生物药剂审评；PSG；需讨论美国参比时另核Orange Book/RLD/RS；生物制品另查适用目录|商品名、成分、剂型规格、途径、申请号、申请人、批准/补充批准时间、各文档版本、PK/食物影响、品种特异建议|NDC/标识匹配、搜索命中或早年标签均不能代替当前具体产品批准/参比依据|
|EMA/欧盟|EMA medicines/EPAR/product information/assessment；无相关记录时核适用成员国官方目录或其他官方授权渠道|程序、产品、授权/撤销状态、说明书、报告版本；必要时区分EMA科学评价与最终授权机关|无EPAR不等于欧盟未获批；EMA网页不覆盖全部成员国批准产品|
|PMDA/日本|英文审评报告作为入口，补日文药品检索、电子添文、审查报告、适用时IF与再审查资料|日文名、品牌、规格/途径、批准信息、说明书修订、审评研究、族群与给药条件|英文仅选译；无英文报告不等于无日文资料；IF发布者/版本与监管审评报告性质分开|
|NMPA/CDE/中国|NMPA上市药品数据库；CDE指导原则/品种技术要求/参比制剂相关公示及适用信息；登记平台作补充|批准文号、持有人、成分剂型规格、当前批准信息、参比依据、指导原则版本/生效状态、临床登记及结果可得性|数据库访问失败不等于无批准；临床试验登记不等于批准上市；征求意见稿不写成生效强制要求|
|Health Canada|DPD具体产品和Product Monograph；必要时查NOC、SBD/监管决定说明；官方数据抽取用于补充|DIN、品牌/通用名、剂型规格、持有人、批准/上市/休眠/取消状态、PM版本、PK/食物/BE内容|批准、上市、休眠和取消分别保留，不能只按成分合并成单一状态；加拿大参比不自动等于中国参比|

原研、美国RLD/RS、中国参比制剂、加拿大参比等分别设字段。外国品牌相同也不证明各市场制剂完全相同。商业供货情况仅能写有来源和日期的公开信息，不根据批准状态保证可采购。

## 2. 官方来源依据

[1] FDA. About Drugs@FDA. https://www.fda.gov/drugs/drug-approvals-and-databases/about-drugsfda （2026-09-26网页读取）——库包含批准药物信息、部分标签/审评等；历史覆盖有边界，不宣称所有年份/品种全文齐备。

[2] FDA. Product-Specific Guidances for Generic Drug Development. https://www.fda.gov/drugs/guidances-drugs/product-specific-guidances-generic-drug-development （2026-09-26网页读取）——PSG可按成分或RLD/RS申请号检索并有分页；每次检查新旧、草案/终稿、撤回状态。

[3] EMA. National registers of authorised medicines. https://www.ema.europa.eu/en/medicines/national-registers-authorised-medicines （2026-09-26网页读取）——EMA站点仅覆盖其评价药品，国家目录用于补充。

[4] PMDA. Review Reports: Drugs. https://www.pmda.go.jp/english/review-services/reviews/approved-information/drugs/0001.html （2026-09-26网页读取）——英语仅部分译本，日文原文优先；遵守页面再利用条款。

[5] Health Canada. Drug Product Database. https://www.canada.ca/en/health-canada/services/drugs-health-products/drug-products/drug-product-database.html （2026-09-26网页读取）——DPD及人用药PM入口。

[6] Health Canada. DPD data extract. https://www.canada.ca/en/health-canada/services/drugs-health-products/drug-products/drug-product-database/what-data-extract-drug-product-database.html （2026-09-26网页读取）——批准/上市/取消/休眠文件分别提供；提取文件日期独立记录，不把页面访问日期当数据日期。

[7] NLM. PubMed User Guide. https://pubmed.ncbi.nlm.nih.gov/help/ （2026-09-26网页读取）——字段标签/短语、自动映射、筛选及索引限制须考虑。依赖MeSH或出版类型的严格筛选可能漏新入库文章。

[8] NCBI. EUtilities Usage Guidelines and API Key. https://eutilities.github.io/site/API_Key/usageandkey/ （2026-09-26网页读取）——无key通常不超过3请求/秒，有key默认10；批量查询应节流。软件默认单进程间隔0.4秒，共享IP仍需总量控制。

[9] CDE. 首页/信息入口. https://www.cde.org.cn/ （2026-09-26网页读取）；NMPA https://www.nmpa.gov.cn/datasearch/home-index.html （同日自动访问失败，数据状态未判定）。

加拿大API文档入口本次自动访问失败；不要把方法设计当已实现API联通。浏览器页面读取不证明本地爬虫、下载或报表全链成功。

## 3. PubMed检索与文献分类

药名集合：经核实的INN、英文别名、商品名、开发代号；中文作为补充。复方分别检索整体名称、成分A AND 成分B以及具体组合表达。别名须有来源，不能因模型猜名扩大/替换研究对象。

基础集合D：各已核实名称的`[Title/Abstract]` OR 适当`[MeSH Terms]`。必要时增加未标字段查询补足自动映射，保存PubMed实际QueryTranslation和warnings。不要把药名中的连字符、括号、通配符随意删除。

|主题|D AND主题词（同义词用OR；具体检索保留原式）|提取与优先问题|
|---|---|---|
|PK/ADME|pharmacokinetic*、bioavailability、absorption、metabolism、excretion|人体优先；母药/代谢物、半衰期、峰值、暴露、清除、质量平衡|
|BE/相对BA|bioequivalence、bioequivalent、relative bioavailability|设计、N、剂型规格、餐态、T/R、90%CI、CVw的来源与类型、纳入/排除|
|食物/给药方式|food effect、fed、fasting、high fat、administration、crush、sprinkle|餐食定义、给水、时序、剂量、破碎/分散/撒服是否适用|
|相互作用|drug interaction、CYP、transporter、inhibitor、inducer|受试药/合用药身份、变化基准、GMR/CI、机制与临床建议区分|
|生物分析|LC-MS/MS、mass spectrometry、bioanalytical、assay、stability|基质、分析物、LLOQ、处理/保存、稳定性、内标、干扰与验证|
|安全性与实施|safety、tolerability、adverse event、QT、hypotension|人体剂量相关风险、监测依据、异常处置线索；病例不能推人群发生率|
|特殊人群|renal impairment、hepatic impairment、elderly、ethnic、sex、pediatric|人群与健康成人外推边界、剂量调整、暴露比较|
|制剂/溶出/建模|formulation、dissolution、BCS、IVIVC、PBPK|只纳入会影响临床开发的问题，模型预测与实测分开|
|疗效/背景|efficacy、clinical trial、systematic review|疾病背景、适应证与开发定位；不以疗效研究替代BE证据|

文献条目至少含：PMID、DOI、题名、作者、期刊、年份、主题标签（多选）、设计/人群、制剂剂量、全文/摘要/元数据状态、与目标的直接性、方法质量说明、关键结果、局限、可点击PubMed/DOI/合法全文链接及去重组。

**直接性独立轴**：目标制剂/规格/途径直接研究；同成分不同产品的间接证据；组合/单成分交叉推断；外围背景。此轴不是监管证据等级，也不是质量评分。主题关键词自动标签只是筛查候选，需要内容复核。

**查全与去重**：PMID优先，DOI次之，题名/作者/年份兜底；同一研究多篇报告建立study_family_id，不自动删掉不同分析/后续报告。保留初始数、去重数、排除理由、全文获取失败和截断。无需把每篇文献打印全文；交付分类摘要表与链接，全文仅依法取得。没有完整协议/筛选/偏倚评价时不称系统综述。
