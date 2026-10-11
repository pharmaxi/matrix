# Matrix 多品种与指导原则库审查（2026-10-10）

## 委托、基线与用途

用户要求继续核查前一日GitHub优化：多试美国、日本新品种，包括下拉建议未收录的输入；防止再次出现不能搜、假零结果或遗漏。同时核对本地检索是否实际连接既有指导原则参考库，并支持从GitHub打开已上传的原件。

本批基线为PR18 `fdf77b1ab970ec309f646df0c603f857eb863675`，在独立分支`agent/matrix-drug-library-validation-20261010`工作。继续个人、国际化及国内外临床工作、医学撰写／高级项目经理／质量复核定位；保留原文、盐与复方、条件、数字单位、否定与不利观察。检索成功、目录完整、文件指纹和程序测试不代替专业译审、产品同一性、现行性、项目适用性或人类批准。

下拉仍是建议，不是白名单。此次修复采用通用名称字段、实际站点表单、错误分型及覆盖契约，没有以添加这八个药的下拉词条作为关闭条件。新修改按既有授权归档；本文件不宣称最终应用、CI、真人或发布验收已完成。最终固定代码、实际运行及CI结果由`MATRIX_MULTI_DRUG_LIBRARY_VALIDATION_20261010.md`记录。

## 八品种及正反例范围

|地区|成分／正式名称字段|商品名及其他实际输入|需要保持的区别|
|---|---|---|---|
|美国|suzetrigine|Journavx|通用名与新品牌分别检索，不依赖旧drug_map|
|美国|resmetirom|Rezdiffra|药名、剂型候选、标签记录和历史批准分别登记|
|美国|donanemab-azbt|Kisunla|生物制品后缀保留，不自动把无后缀词认定为同一产品|
|美国|openFDA：XANOMELINE AND TROSPIUM CHLORIDE|Cobenfy|FDA快照另写xanomeline tartrate and trospium chloride；原盐表达／两成分保留，不推断盐量或剥成单方|
|日本|ensitrelvir；エンシトレルビル フマル酸|Xocova|フマル酸、现／旧制品与规格字段保留；错盐ensitrelvir hydrochloride另作反例|
|日本|dotinurad；ドチヌラド|Urece|英文INN、日文名称和英文销售名分别核对|
|日本|daridorexant hydrochloride；ダリドレキサント塩酸塩|QUVIVIQ|完整盐名不被路由或补检改成游离成分／其他盐|
|日本|deucravacitinib；デュークラバシチニブ|SOTYKTU|其他药说明书相互作用中的提及不能充作目标标签|

FDA名称关系核查入口为[Drug Trials Snapshots](https://www.fda.gov/drugs/drug-approvals-and-databases/drug-trials-snapshots)。日本来源包括当前PMDA公开产品检索表单、取得的目标标签名称块及[ensitrelvir官方审评导航](https://www.pmda.go.jp/drugs/2024/P20240306001/navi.html)。核实名词用于固定检索，不自动确认每条结果的产品／盐／制剂／研究适用性。

日本轻量原入口实际核查四品种的十二种中英日成分／品牌输入，加错盐与不存在名两种反例，共十四输入；不能把十四输入或十二种名称当十四／十二个药。美国原FDA适配器八个成分／品牌输入及DailyMed四品牌均已取得有界目标资料，后续原POST／worker及多种完整制剂名的运行属于独立验证范围。

## 实际断点及纠正

|发现|影响与原因|本批处理及反例|
|---|---|---|
|未知英文完整片名只保原词，没有可用成分候选|允许提交仍可能查不到；只给非奈利酮加映射不能解决新药|`drug_identity.py`对明确普通剂型尾部生成有界词候选，原输入仍先查；全盐／复方保留，缓释／特殊释放不擅自删除。候选身份仍未核实|
|FDA新品牌不在旧drug_map时只查generic字段|Journavx等的generic字段为明确404，旧程序当网络失败；正确brand字段实际有标签|`sources/fda_drugs.py`只认官方JSON `NOT_FOUND / No matches found!`，再以同一原词查另一名称字段一次。无出处别名不自动执行，网络／HTTP拦截／畸形体不能作零结果|
|FDA Count缺失／相互矛盾可能被默认为0或完整|未取得有效总数不等于0；空列表与正Count不能报告未检出|正Count空列表、Count小于已取记录、未知Count等分别保守处理，Count未知保持未知和partial；不靠返回首条或文本提及补出目标|
|FDA标签选择与报告身份对象可能不同|原NDA／精确名优先选择的正文可能来自后面的记录，而下游误用`products[0]`身份|初版编制时正在补所选标签的`selected_label_identity`、原`/results/N`定位及查询上下文绑定；最终原所选身份和报告消费绑定已修并验证，依据见validation。不能仅凭商品名相似或申请号字段提升身份|
|DailyMed旧`search/type=brand`不是官方当前参数|HTTP200页面明确“did not enter a keyword”，却被空输入页的0 results误报负检出；三个药甚至取得相同空页原体|`sources/dailymed.py`使用官方`query/labeltype=human`，完整原词编码；未接收关键词页为error。明确有效零结果与访问失败分开|
|DailyMed单命中自动跳到目标标签|旧代码把标签页当搜索列表，在图像／导航锚里找药，反而报未匹配；固定旧详情URL还可能访问失败|仅官方标签URL与实际Label H1内`drug-label`名称容器匹配才接受直接原体；列表使用真正官方标签链接。搜索／验证／访问错误H1和正文相互作用提及拒绝|
|PMDA旧猜测GET搜索URL和简化POST|旧URL真实404；最小POST即使200也只是表单；英文名称在日文名称字段可以明确0|`sources/pmda.py`识别当前`iyakuSearchForm`并保必要默认字段，按官方POST执行；英文一般名在第19节范围发现，英文品牌有界发现后必须核对`販売名英語表記`|
|PMDA真实零页有空ResultList表|“有表就有结果”或“不见行就是零”都会错|识别结果页、具体零消息与无产品行；零消息与产品行矛盾、未识别表单／页面结构、网络失败均拒绝为负检出|
|PMDA正Count却名称过滤为空|原Count1可以被过滤成`not_found`，变成假零|正Count但目标名称未解决保持error；原Count、原行数、匹配行数和每式状态保留，不将取得0当官方Count0|
|PMDA用h3.parent整块绑定名称|一般名称后同级小节的另一药提及可能被误读为名称|只读该标题之后、下一标题之前的字段，嵌套标题也截止。一般名称与英文销售名字段分开，盐与复方原值保留|
|PMDA覆盖字段未接原报告消费契约|只有`retrieval_status=partial`，原`_retrieval_state`仍读成success；Count／取得数也显示未记录|补原`state/total_hits/retrieved/truncated/search_complete`，每式Count单列；末式Count不冒聚合总量，不把首100行／前10标签检查称查全|
|PMDA内存表单tuple与JSON保存回读不同|真实原应用JP01／JP02任务DONE且Word取得，但原件包409；三输入SHA及Word绑定均一致，审计／台账先忽略tuple，JSON回读为list后新增340／170表单文字字段|原来源提前把`attempt.form_fields`保存为JSON `list[list]`，原POST继续使用原表单pairs；新增公开源wrapper→审计／台账→JSON回读→完整ZIP的反例。保持遗漏／漂移拒绝，旧任务及稿件不就地重绑；新任务与显式恢复另行核验，不把Word取得当完整附件成功|
|通用完整PubMed采集器提示仍硬写warfarin／sodium-salt|新药计划和实际查询正确，但输出适用性说明串药|先冻结两药初版原件及旧源码，再改为实际`drug_input/verified_names_declared`和未核适用性；另开新绑定重跑，不修改旧binding冒充新版|

FDA完整原API对象、实际请求、原体SHA、Count及返回身份保留；主要结构化字段／摘要仍只是候选，全部原标签数组另随`raw_api_responses`交接。DailyMed完整取得的搜索页、目标标签HTML／文本及其指纹保留。PMDA完整收到的IF提取文本通过`if_text`保留，轻量建议检索与真实IF获取分别记录。

## 原生检索证据和完整PubMed核验

美国第一次指定generic／brand原生GET八次均返回200，各指定式Count1／取1标签；原FDA适配器中新品牌均保留原词generic零后brand成功的过程。DailyMed先保错误参数下的假零和连接失败，再修正常参数、自动跳转及名称容器，四品牌目标原标签均已取得。记录的美国分阶段原生／适配器HTTP总数与失败详见本机汇总，不混入网页工具、根任务应用请求或旧测试夹具意外请求，不累计为查全率。

日本十四输入的最终轻量原入口留存54成功HTTP原体：24 GET及30 POST；十二正例与两指定式明确零分别保留。后续针对名称范围／伪零／覆盖契约修正，对这些**已有原体**逐METHOD、URL、表单体离线精确回放，十四输入目标集合保持、54原体重新核指纹；这是离线复核，没有另加54次线上取得。未以此回放宣称下载或审阅所有IF。

两药使用原`scripts/collect_pubmed_corpus.py`及唯一报告Skill的基础＋九主题计划，未限制发表年份、语言、物种或免费全文；使用已核英文名的Title/Abstract范围，没有猜测MeSH／别名。

|最终独立运行|指定基础Count／取得|可得摘要|仅元数据|指定BE主题Count|本次逻辑调用／实际HTTP|
|---|---:|---:|---:|---:|---:|
|suzetrigine|153／153|99|54|0|49／49|
|ensitrelvir|185／185|174|11|0|49／49|

各基础及九主题初始／终末Count、QueryTranslation和完整PMID集合一致；原EFetch完整摘要、其它语言摘要、分节及关联字段回读保持。BE主题0不说明无药或无研究，基础集合和其它主题仍有结果。主题是检索词候选，不能把主题Count相加作为独立研究数；两个最终集合没有共享PMID，并集338也只是目录ID去重，不是研究family核实。

旧文案初版和修后两新运行各49实际HTTP且均200，无须恢复；合计196次仅作重复技术运行记录，不把重复题录累计为新增文献。旧314文件及原错误说明保持；修后每个主题的集合在本轮时间窗恰好相同，不保证未来不变。**完整仅指这次指定检索式题录和全部可得摘要**，不是全别名、全部相关证据／全文、五地或专业批准。普通快速查询仍有界，不能冒称运行了完整Corpus。

## 本地指导原则库与GitHub原件

“本地检索无结果”需要分别判断三种情况：本程序连接的是哪个目录；当前检索的是目录字段、已提取正文还是显式候选双语包；输入药名是否应该在通用指导原则目录出现。便携发行按用户选择只含程序、说明和公开示例，初始`data/user-library`为空，原400条指南目录没有自动接入。药名在目录无命中也不能替代M10／M13A／E6等通用原则检索；未建正文索引必须显示未就绪，不能当全文零结果。

本次先核原库，再核候选源码中的`reference_data/catalog.json`与`reference_data/files/`。目录仍400登记／399唯一内容，catalog SHA256 `05d1697bd36a8c6963e78a9873209811f5966d345ca9b21587228beb875ea6db`未变。在固定基线`fdf77b1...`捕获的完整GitHub树未截断，399原件blob与400登记本地实体的Git blob指纹／大小一致；本批没有重新下载399份远端原体，也没有将其描述为官方现行性核实。M10／M13A／E6目录分别有10／25／16命中，非奈利酮片为0，后者不证明没有相关通用指导原则。

本机已读取的`origin/main`仅README；具备完整程序／指南库的是已核候选提交，不能因文件不在main就认定没有上传，也不能用main原件链接代替候选固定版本。本批链接设置要求已核对的40位提交SHA；动态分支名和权限错误均须另核，不永久沿用本次远端状态。

改进复用原`reference_library`：

- `reference_library/github_links.py`从登记`asset_path`构造固定提交的GitHub blob原件链接，禁止任意URL、路径穿越和凭据链接；函数不联网、不下载、不重建目录，不将“生成链接”改写为“远端原体已核”。
- `reference_library/catalog.py`、`routes/reference_library.py`给原目录／正文结果补链接及本地原件可用状态；不另建GitHub检索引擎或第二份权威库。
- `reference_library/web/index.html`提供“本地原件”“GitHub原件”，显示原文件名、登记版次与来源／当前核查边界；正文／候选范围与缺索引状态分开。
- `portable/launcher.py`、`portable/application.py`增加显式既有目录设置：`REFERENCE_LIBRARY_ROOT`须指向含有效`catalog.json`及登记原件的绝对目录；原件只读、索引和新运行数据仍独立。原始文档文件夹没有既有目录结构时，不能仅填路径即假装已接入。
- `REFERENCE_GITHUB_REPOSITORY`及`REFERENCE_GITHUB_REF`只绑定原件链接。私有库在浏览器用有读取权限的本人GitHub账号打开；登录／权限404不能当指南不存在。没有自动发送、授予同事权限、公开仓库或共享服务。

旧`2026.10.08-portable.1`发行未替换，不支持本批新增设置；不能把新配置直接填入旧包后宣称已更新。操作方式见`portable/README_使用说明.html`及本机指南库连接说明；新源码独立运行验证与重新发行另记录。

## 防复发门禁与未关闭边界

相关实现和反例包括`tests/unit/test_new_drug_literal_forms.py`、`test_custom_name_routing.py`、`test_fda_literal_identity.py`、`test_fda_new_names.py`、`test_dailymed_query_contract.py`、`test_pmda_native_form.py`、`test_pmda_json_evidence_roundtrip.py`、`test_library_github_links.py`、`test_portable_reference_binding.py`及`tests/sources/test_pubmed_corpus.py`。前端指南原件动作见`tests/unit/library_github_ui.test.cjs`；原应用与生产构建门禁继续由`.github/workflows/matrix-drug-input-20261009.yml`承担。原应用初版12输入、后续14输入（含2反例）及最终代表补核分别保留；与日本轻量适配器的12正例不同。最终合集、固定业务SHA、应用运行及CI以本轮validation实际记录为准。

仍分别保留：

- PMDA首100行／英文前10名称块及仅首产品IF，FDA有限标签、五地全部产品／制剂／版本和别名补漏；不能把零／partial改为全地区不存在或查全。
- 原收到的IF文本保留不等于图表、公式、全部PDF页提取或医学译审完成；结构化PK是正则候选，分析物、剂型／盐、剂量、餐态、人群、统计量和物理页定位须实际复核。完整标签／IF与研究条件仍待专业交接。
- 继承的日文别名有`declared_search_alias`且无来源定位；命中名称候选不自动确立与原输入同一。明确错误盐、复方组分不全、不同释放型继续拒绝静默合并。
- 中国当前批准／国家参比／完整说明书、全部全文专业译审、9幅未辨图、源内疑义、目标项目适用性、普通药名自动专业dossier、旧单源CLI及另一实际使用者18任务／Office用途验收沿用原待关闭事项。
- 指导原则版本、地区采用／生效日期、完整附件与项目适用性；400登记和Git blob身份不能替代这些判断。GitHub本人／同事浏览器权限和实际打开原件的用途验收另做。

## 可追溯入口

仓库既有入口：`docs/MATRIX_WORKING_MEMORY.md`、`docs/MATRIX_DRUG_SEARCH_AUDIT_20261009.md`、`docs/MATRIX_DRUG_SEARCH_VALIDATION_20261009.md`、`.agents/skills/drug-research-report/SKILL.md`及其`references/PUBMED-CORPUS.md`。本文件是审查发现／修复说明；最终验证记录和连续工作记忆由主审分别更新。

本机本轮成果在`F:/临床试验智能工作平台/Matrix多品种与指南库核验_20261010/`：`美国检索/美国4新品种_FDA_DailyMed_核验汇总.json`、`日本检索/日本14输入最终源入口验证.json`、`PubMed完整题录核验/两新品种完整指定题录_独立核验.json`、`指南库连接/400登记原件与399GitHub原体身份核验_20261010.json`及`独立专业流程核查/`的原反例、修后复核和冻结响应回放。真实原体、题录、运行产物及个人配置仅留本机，不随源码审查文档上传。
