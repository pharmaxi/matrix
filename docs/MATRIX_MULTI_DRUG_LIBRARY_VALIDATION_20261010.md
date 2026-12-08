# Matrix多品种与指南库验证（2026-10-10执行，2026-10-11补核）

基线PR18 fdf77b1，独立Draft PR19。继续个人国际化/国内外临床、医学撰写/高级PM/质量复核定位。技术/目录/机器原文约束不代专业批准、现行性、项目适用性或真人验收。原2026.10.08-portable.1未替换；未合并、部署、共享、自动入库、定时或邮件。

## 实际检索与范围

美国四品种suzetrigine/Journavx、resmetirom/Rezdiffra、donanemab-azbt/Kisunla、xanomeline and trospium chloride/Cobenfy；日本ensitrelvir/ゾコーバ、dotinurad/ユリス、daridorexant hydrochloride/クービビック、deucravacitinib/ソーティクツ。美国成分/品牌字段、日本4药×英文成分/日文名/英文品牌12正例与2反例的取得记录和首次失败均保留。不是逐项补下拉词条。

完整指定PubMed基础+九主题：suzetrigine153条（99有摘要/54仅元数据）、ensitrelvir185条（174/11）；每药终末Count/QueryTranslation/完整PMID集合稳定。原、改文案后各49逻辑及49实际HTTP，4运行196成功响应不累计为新增文献。两药BE主题均0，不能以BE0推无相关研究；全文、所有别名和研究族未查全。

普通Web/worker实测14输入，均DONE且原名保留。下表是“实际应用最终复测_20261011/完整应用多输入汇总.json”的解析隔离前历史结果；最终代表任务JP01已变为partial/parse_failed，见下方收口记录，不能沿用表内success。首次及后续源状态和包记录分别保留；查询结束不等资料完整。

|输入|实际所选来源状态|原输入保留|
|---|---|---|
|suzetrigine|fda:success；pubmed:partial；reference_library:success|True|
|Rezdiffra|fda:success；dailymed:success；reference_library:success|True|
|Kisunla|fda:success；dailymed:success；reference_library:success|True|
|Cobenfy capsules|fda:partial；pubmed:partial；dailymed:partial；reference_library:success|True|
|ensitrelvir|pmda:success；pubmed:partial；reference_library:success|True|
|ドチヌラド|pmda:success；reference_library:success|True|
|daridorexant hydrochloride|pmda:success；pubmed:not_found；reference_library:success|True|
|Sotyktu|pmda:success；reference_library:success|True|
|エンシトレルビル フマル酸|pmda:success；reference_library:success|True|
|URECE|pmda:success；reference_library:success|True|
|Journavx Tablets|fda:partial；pubmed:partial；dailymed:partial；reference_library:success|True|
|daridorexant|pmda:success；pubmed:partial；reference_library:success|True|
|ensitrelvir hydrochloride|pmda:not_found；reference_library:success|True|
|SYNTHETIC-NO-SUCH-DRUG-20261010|fda:not_found；reference_library:success|True|

盐名daridorexant hydrochloride指定PubMed式0，另保独立daridorexant指定式176/取得50（有界partial）。这两个搜索范围不同，不能抹掉盐、自动升级产品同一或称全部文献。Journavx Tablets的原输入/原零结果与原词剂型尾候选补检分开保留。

## 指南库

400登记/399唯一原体全部SHA、长度及远端Git blob匹配；catalog SHA05d1697bd36a8c6963e78a9873209811f5966d345ca9b21587228beb875ea6db不变。原main无reference_data，文件在PR18候选固定fdf提交。旧便携初始空user-library导致0并非没有上传。新源码启动器显式只读连接既有catalog/files，索引与运行数据独立；M10=10、M13A=25、E6=16实际目录命中，本地M10下载SHA匹配。GitHub固定blob链接无密钥；私有库自行登录有读取权限账号，浏览器登录/实际打开未代验。目录不是全文，新独立全文索引未构建。

## 原应用发现与修复

保存首轮裸审计Word：US01 23020段/555005字符，JP01 46743段/867136字符。普通dual Word改审计范围/状态摘要，逐字段原文/候选中译/attempt完整保留translation_audit.json及runtime_candidate_bilingual.md；str-only旧CLI和controlled桥full不删减。v2 Word分别438/439段、23304/11157字符；17/14页逐页技术QA不等真人Office批准。

修复：FDA未知品牌双字段/Count矛盾伪0/目标名称门，PMDA当前官方表单/字段英文发现/段落范围/正Count身份未解/partial契约，DailyMed正确参数/输入未收到/自动跳转/实际drug-label身份容器；未知英文普通剂型仅补整原词候选，保盐/复方/释放限制及未验证关系。

普通报告修CDE未检索不写未找到、unit-only不是PK值、未可靠提取不等源没数据、完整ADR5845字符含874不裸截、eGFR15mL/min不误作药物CL、真实所选FDA标签PK局部绑定/拒解析副本跨产品嫁接/身份元数据不翻写、注册PDF坐标不当磁盘路径、官方/GitHub/实际FDA查询为真实安全链接。原SUZ/M6-SUZ表列不得猜作单标量，研究条件仍待专业核。

日本旧包409：form_fields tuple在JSON变数组使同SHA审计遗漏；改源记录为JSON数组，guard不放松/不就地改旧任务。后续日文包500：Content-Disposition Latin-1，改ASCII fallback+UTF-8 filename*，包含两MD接口。已有IF PDF缺包：正常worker捕获cache内原件的路径/bytes/SHA，下载只消费捕获绑定并重核；不从HTTP输入local_file或下载时rawJSON补猜。PDF进入source_documents/及runtime_source_documents.json，manifest覆盖其SHA，错/漂移拒绝。

最终附件阶段原生Python3.13.16执行曾Fatal“Executing a cache”（pdfplumber当前栈）及服务中断，真实日志未删，根因未充分归属。新PMDA使用原parser独立子进程，超时/Fatal/无效JSON保原PDF/产品并parse_failed/partial；不使用猜测specializer flags、不改变原解析策略。独立同便携Python解析既有4132654B PDF：161页/169895字符/121表，第70页真实提取错误保留、partial；不当全表或OCR完成。

## 验证和待关闭

前端源95 Git blob与fdf一致；F独立18文件172测试、lint0错14警告、TypeScript/1520模块生产构建通过；复用锁匹配依赖，不冒称新安装或全依赖字节核验。原Linux77工具不变；本机Win有3 symlink权限错误，完整Linux CI另核。新增PDF32通过/4本机symlink跳过，真实junction拒绝通过；原文/source/MD/Word/附件SHA闭包均独立核。CI首次旧夹具缺CACHE_DIR与800截断假设失败保留，未降低科学/安全性断言。

最终业务、远端CI及附件/版式核定见下方收口记录。当前仍待：全五地/中国现行批准参比完整说明书、全别名与全文专业筛选/译审、OCR/9图、源内疑义/研究条件/目标项目适用性、普通药名自动专业dossier、旧CLI全包、18项另一实际使用者/Office用途及原生运行异常根因。AI不代签。

本机持续入口：F:/临床试验智能工作平台/Matrix多品种与指南库核验_20261010。原ZIP1457938207fb284856a978faff81376a541a00d06f4a83ce6d12dad409bee2c0保持。

## 2026-10-11最终业务收口核定

最终业务323728db27bcf2a4e27a5905db578bc87de1091a（此前4e390048含解析隔离，323仅修附录一行真实包提示），已原生git push，Draft PR19 open/draft。API首归档2fbb2d5与本机7ed0cee同树c0bb234，原本地引用保留；fetch恢复后父提交已同树同步，不强推。

完整业务CI38119749207实际日志核Linux77原工具/1165pytest+1平台跳过/8live排除；Windows1166/8live排除；前端172/18文件/冻结生产构建/lint0错误14警告。后续323文案CI38120156646/38120154016均success，focused38120156637 success；实际读取38120156646的job114413037613/114413037783/114413037800完整日志，数量和冻结构建相同，原日志与核定JSON保存本机“远端归档与CI”。最终文档归档按远端头再核。相同套件不累计医学完成率。

解析隔离后的最终四个真实任务US01/JP01/JP02/JP05均DONE、所有原输入保留、Word与ZIP字节相同、源PDF/完整台账manifest全一致。JP01/JP05各4132654B PDF d75ebe8627e8a5dbb0152bf7174fde83b662a8e15e1623149e091717acfa6972；dotinurad5674253B PDF 1cae7c4963e1e1022023ce72c73daedab2098038d6044fb6e441589fe87f6761。最终两份代表交付再由实际POST/worker生成；本次JP01独立解析子进程确实异常退出3221225477，pdf_parse_status=parse_failed/source partial，HTTP服务/报告/完整原PDF仍正常。不能沿用前一运行161页/121表当本次解析已完成，不重试抹掉失败；原生运行及解析根因继续待核，隔离只保障服务不被此故障终止。

本机入口与新目录继续保留20261010试点名：最终交付报告复测_20261011、PDF隔离最终应用复测_20261011，模型与翻译关闭。S7原ZIP保持，正式便携包升级尚未发布。当前报告为草稿：部分资料、未完成专业翻译、未可靠参数抽取、条件/现行性/适用性/另人18任务和Office用途签署分别待核；不冒临床医学最终版。

最终v4原生Word16只读更新字段/渲染：US01 15页、JP01 11页共26页独立AI全部看图，根另亲看US第2页、JP第1/9页；Word字段错误0、无观察到裁切/重叠/缺字及机械越界。US3005/JP4939所传原文字段pointer/SHA、四JSON、ZIP内Word字节和manifest均核等；JP原件PDF4132654B确实入包。原Word/ZIP未改，医学/翻译/人类Office批准全false。JP第9页自然稀疏表尾列版式改善，非内容缺失。不能把本次parse_failed写为已读取全文。v4汇总SHA83667bdc60b494397be90f4f88179fe6938468605cf91790212af1fef59825f1。

本机核验版提供独立启动入口，指向原400登记只读库；仅个人核验，不发其使用后data给同事。全部本轮任务结束后自身启动器已停止PID32424/端口58178，原运行环境未调整。原S7ZIP最终只读重核仍1457938207fb284856a978faff81376a541a00d06f4a83ce6d12dad409bee2c0。全球记忆与仓库连续记忆保存本轮定位、通用复发原因和待关闭项，后续按最新GitHub状态核而不沿用静态完成率。
