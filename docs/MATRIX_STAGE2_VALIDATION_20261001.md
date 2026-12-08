# 华法林钠第二阶段：真实来源检索与质量记录

2026-10-01。基线为第一阶段Draft PR #10文档提交 `8d2afa9ca6819c98fdcb29abb422297ba5a0aa4a`；独立候选分支 `agent/matrix-stage2-retrieval-20261001`，实现固定为 `31b6772cd18793f0e34137b0a06663b67b5ff5fe`，已push并建立[独立Draft PR #11](https://github.com/pharmaxi/matrix/pull/11)。个人、国际化及国内外临床工作定位和现有commit/push授权继续有效。本批不合并、部署、共享、自动入库、启用定时/邮件或调用付费模型。

## 实际完成范围

1. 增加加拿大官方DPD原生GET适配器，接入原动态查询配置、来源存储、报告附件及前端。成分/强度、剂型、途径、独立状态、公司和实际专论链接保持原字段；公司查询使用公司代码，不能用药品代码代替。正常查询仍为有界候选，不自动取得全文或确认参比。旧源启发评分不作为新增来源或医学验收依据。
2. PubMed共用原 `make_plan` / `parse_pubmed` / `EUtils`，增加显式完整采集入口。无发表年、语言、物种、免费全文限制，首次创建日自适应分段加技术补集；按PMID去重。绑定检索式、代码、参数和UTC分段上界，重算原响应哈希后恢复，最终重新核Count、实际QueryTranslation和全部PMID集合。同数换记录、忽略词、缺QueryTranslation或缺选定记录不能通过。
3. 保留标准摘要、OtherAbstract各语言、著作权提示、书籍记录、文献类型、勘误/撤稿关联；题录、可用摘要、全文、内容分类、科学支持和人类批准分别记录。检索词主题候选不冒充已读分类。
4. 修复加拿大 `products=null/非数组`、URL非字符串会使整份报告中断的问题；异常字段明确列缺口，不改成已取0条。派生观察展示初始/补检来源，不冒充一次新的成功。查询结束与覆盖完整分开，前后端将partial单列并计入结束进度。

## 加拿大实际查询及原件核对

官方成分contains检索 `warfarin sodium` 实际发现60个药品代码，品牌同词检索0；没有在初始查询排除注销产品。原查询418次GET：414个HTTP200、4个产品页ReadTimeout。保留原partial；另做一次8请求有界补检全部HTTP200，合计426，不超过450预算。最新派生观察完成发现集合60/60产品、DIN、成分规格、剂型、途径、状态及公司字段关联；59个页面对应PM链接，DIN00010308明确无电子PM。没有从缺PM制造URL。

状态分布为16 Marketed、34 Cancelled Post Market、7 Cancelled (Unreturned Annual)、3 Cancelled Pre Market，不能把60条均写成在售。名称contains、未文档化分页和未确认全市场总数仍使 `market_wide_complete=false/search_complete=false`；60/60仅描述已发现集合。

- DIN02242929/产品66767：APO-WARFARIN 10 MG，Tablet/Oral/APOTEX，独立状态Marketed/history及original_market_date为2000-10-16；产品更新2026-02-16。PM为 [00083292.PDF](https://pdf.hres.ca/dpd_pm/00083292.PDF)，页面PM日期2026-01-22。
- DIN02245618/产品69718：3 MG，另对应 [00083293.PDF](https://pdf.hres.ca/dpd_pm/00083293.PDF)，页面PM日期同为2026-01-22。两产品/文件不混用。
- 实际保存两PM，视觉核对44页文件封面及物理31–33页、43页文件封面及31–32页。3 mg专论比较研究实际使用10 mg，不能声明3 mg直接BE支持；其中健康男性26名空腹/28名餐后、标准2×2研究条件保留。Tmax为中位数（范围），半衰期为算术均值（CV%），不能改成CVw。表中未给的90%CI不补造，尚未作BE裁决、全篇医学译审或逐页验收。

最终代码对448条此前实际请求记录离线回放通过；这是回放，不是448次新的线上访问。另一只读复核对426个唯一request ID中的422成功原体hash及60产品关联数组/company逐条核对一致，4初始失败保留。真实初始、补检、原响应及各自hash分别保存于本机候选tmp，派生视图不覆盖它们。`derived_view.source_sha256`实际是适配器模块hash `3de9fc91…`，不是原查询结果文件hash。适配器一般返回 `raw_responses_saved=false` 表示它本身未保存；试点CLI注入的响应记录另有实际路径/hash，不由该字段否定或伪造原件。

官方接口约定见 [DPD API说明](https://health-products.canada.ca/api/documentation/dpd-documentation-en.html)。

## PubMed实际运行

已核实名词 `warfarin`、`warfarin sodium`、`Coumadin` 和MeSH `Warfarin`，保留中文原输入与FDA/MeSH依据。实际原基础式和九主题见本机运行 `plan.json`；宽集合包括间接盐型/制剂及其他研究，不是全体钠盐直接证据。初始无条件基础Count为37,188，不能与S1裸 `warfarin[Title/Abstract]` 的30,466混用。

技术分段范围为1900-01-01至UTC2026-10-01；补集初始0仍实际请求，不将分段当发表年份筛选。EFetch实际186批（185×200+188），中间两次IncompleteRead分别保留partial并按相同绑定恢复。传输失败不写成无文献，完整状态须等终末集合核查后记录。运行 `max_requests/new_requests_this_attempt` 是逻辑EUtils调用；底层每调用可有最多4次HTTP尝试，旧transport未逐尝试留状态，不能编造实际GET次数或以逻辑数作HTTP预算。

最终 `attempts/0005/search_log.json` 为 `searched_hits/search_complete=true`：37,188选定PMID、37,188记录、missing/problems均空，基础式及九主题全部终末Count与完整PMID集合一致。449个成功响应（263 ESearch、186 EFetch，共391,978,277原始字节）哈希回读一致，XML自身PMID、请求ID、选定集合及导出全部一致。累计452逻辑EUtils调用，不冒称452次实际HTTP尝试。37,103期刊记录、85书籍记录；30,184有主摘要、295含其他语言摘要（其中22仅额外语言摘要），30,206有任意非空摘要，6,982无可得摘要仅元数据。4,756布尔关联复核标记包含评论/更新等CommentsCorrections，不是4,756撤稿。主题互有交集，下表不能相加为独立文献总数。

| 指定查询 | 命中/取得 | 终末集合一致 |
|---|---:|---|
| 基础集合 | 37,188 | 是 |
| PK/ADME | 3,268 | 是 |
| BE/相对BA | 50 | 是 |
| 进食/给药 | 2,931 | 是 |
| DDI | 7,766 | 是 |
| 生物分析 | 1,211 | 是 |
| 安全性 | 13,411 | 是 |
| 特殊人群 | 3,301 | 是 |
| 制剂/模型 | 254 | 是 |
| 疗效背景 | 11,280 | 是 |

另独立保存MeSH2026实际原HTML，按8个官方entry names做有限补集检查。首式NLM忽略三个无短语索引词，原partial保留；修正后的Aldocumar、Apo-Warfarin、Coumadine、Gen-Warfarin、Marevan、Warfarin Potassium六名词子式实际新增9 PMID（8可得摘要、1仅元数据），与主集合不重合，初末Count/QueryTranslation和全ID一致。Gen-Warfarin使用官方零距邻近技术式 `"Gen Warfarin"[Title/Abstract:~0]`，允许任意词序，不据此认定同产品。

Tedicumar/Warfant已另做不加引号的显式字段补试；响应Count0和QueryTranslation保留，但 `errorlist.phrasesnotfound` 两词仍存在，维持partial，不能写成确认无相关文献。主37,188固定集合与九主题数不变；“六有效名词子式完整”和“全8名词范围未闭”分开。补检7逻辑EUtils调用≤10预算，另3次公开MeSH HTML访问，不造底层HTTP尝试总数。历史v1/v2/v3原件及9条CSV/JSON、独立hash/XML-ID核验在本机交付 `PubMed/别名补漏`，未并入已审阅事实或自动删除间接记录。

完整仅限本次实际指定检索式命中目录及可得摘要；更多名字/拼写/其他文献来源、全文获取、study-family、目标盐型/产品直接性、内容主题分类、专业翻译和项目适用性仍由后续实际复核关闭。普通应用尚未把中文原输入自动变为各地区已核实名词/MeSH计划，本批完整采集CLI显式登记英语名、原中文输入和来源；中国子任务实际使用中文查询。S3继续完成这一身份/语言路由与证据交接，不以CLI试点冒充普通中文药名任务已全自动跑通。

技术依据：[PubMed帮助](https://pubmed.ncbi.nlm.nih.gov/help/)、[MeSH D014859](https://meshb.nlm.nih.gov/record/ui?ui=D014859)、[EUtilities使用规则](https://eutilities.github.io/site/API_Key/usageandkey/)。动态索引不是冻结快照；最终一致不保证未来计数不变。速率锁协调本机旧adapter及采集进程，不协调同公网IP其他机器。

## 中国及跨地区来源的真实缺口

本机已有资料集合先查；目录元数据药名0命中不是全文无药名。原库400条，不新建索引或自动入库。

中国15次定向Web查询、两种执行模式各5次公开GET全部HTTP响应前失败（每组NMPA1、CDE2、陕西1、国家政务1）；NMPA Web入口412、CDE目录/53批0行均不是无批准/无参比。国家政务查询仅取得带验证码入口，未执行或绕过验证。陕西第19批19-13 Marevan3 mg/Orion及官方价格索引批准文号只是定位线索；未取得国家原始附件、当前调整和批准说明书，不能确认现行参比/MAH/采购。详细范围见[MATRIX_STAGE2_CHINA](MATRIX_STAGE2_CHINA_20261001.md)。

跨地区明确保留：FDA华法林钠PSG为May2026 Draft–Not for Implementation，COUMADIN口服规格RLD Yes/RS No/Discontinued不等于可采购；PMDA沢井1 mg为钾盐，2026年4月第4版，不替换钠盐；HPRA Teva2 mg页眉/文件2026-05-05但§10正文修订January2022，§7 MAH是Sun Pharmaceutical Industries Europe B.V.，品牌、MAH及两日期分别追踪。EU国家原件不代表全EU覆盖。专业/视觉边界保留，不把补充源合并成当前五地查全。

## 固定版本与验证

本机首次回归155通过、3个旧断言失败、2个live integration排除；失败是旧测试遗漏已实现的reference_library预查，修订断言后仍核药名/metadata_only和选源隔离。随后203通过，2个live用例明确排除。独立审阅复现缺QueryTranslation误放行、OtherAbstract/著作权遗漏及4种报告坏输入中断，已修复并加负例；没有删除失败反例或以合成结果替代真实检索。修复后冻结版本完整聚焦回归226通过、2个live用例排除（18.77秒），含真实server/app/POST/worker/导出及partial结束进度API；JUnit及日志留本机tmp。实际源获取另有上述真实台账，不由mock伪证。

前端冻结版本Windows完整137项通过（原118＋19新例），生产构建及lint通过，0错误/18本机警告；干净Linux构建为0错误/15警告，不混作同一环境计数或冒称零警告。覆盖partial卡片、完成/成功分母、旧结果和历史复建、本地目录/私有元数据排除及旧别名；App依赖闭包同步修正。接口健康监控继续用原source状态，覆盖partial不当连接故障。Skill结构校验实际通过。原资料目录/原件与原运行分支保持不变。

固定实现31b6772的[PR完整运行36825412727](https://github.com/pharmaxi/matrix/actions/runs/36825412727)及[push运行36825371058](https://github.com/pharmaxi/matrix/actions/runs/36825371058)均completed/success，两个作业均成功；[原报告/资料库聚焦36825412761](https://github.com/pharmaxi/matrix/actions/runs/36825412761)同样success。经GitHub专用job日志工具独立读取核计数：

- 原报告75 unittest通过（包括Windows本机无符号链接权限的反例）；S2后台226 passed/2 deselected，包含真实server/app/POST/worker/导出和进度API，PR用时14.44秒。测试中外部源/模型调用明确mock，没有假app替代。
- Linux冻结安装、生产构建和lint通过；13文件137 tests通过；同一套137跨平台不重复累计。
- 原报告/资料库聚焦另75 unittest及56 pytest通过，覆盖既有库/翻译契约，和S2重复部分不累计为专业完成率。

CI无实际检索、付费模型、员工或Office验收；真实检索凭上述独立原生台账。job日志核对片段及运行/代码绑定保存在本机交付 `CI日志独立核验.json`；后续归档提交只更新文档，不冒称不同业务实现再次验收。

## 下一关口

### 2026-10-02 S3逐表复核补充

上文Tmax与90%CI必须按具体文件/表解释，不能推广到两份专论的全部表。`00083292.PDF`物理32页2 mg研究（2×1 mg）及33页10 mg研究的Tmax为算术均值（CV%），这些表未列90%CI；`00083293.PDF`物理32页虽然所属产品专论为3 mg，比较研究实际使用10 mg，其Tmax为中位数（范围），且Cmax/AUC行确实提供90%CI。后者半衰期为算术均值（CV%）。未列置信区间的单元格仍不补造，表CV不改为CVw；任何表均不自动构成本项目BE裁决。原观察和文件哈希保留，S3报告与台账按这一逐文件口径贯通。

S3按目录筛选、补名字/字段检索、获取全文，逐条绑定研究条件、支持/适用性状态和原文→中文→报告表现位置；继续补中国官方原件，不用境外标签替代。S4保留17个PDF、M10公式及6份其他格式逐页待核；S5专业人员/员工/Office实际参与未发生，不能由本批技术测试代签。完整中文专业报告及正常药名自动受控证据仍未宣称完成。
