# Matrix PDF专项修复与验证

2026-10-15启动，2026-10-16收口编制。目录保留试点日期，日志和原件时间不重写。个人国际化/国内外临床、医学撰写/高级PM/质量复核定位、完整中文与原文/条件/不利观察/字体链接、资料库优先及既有commit/push授权继续。独立Draft PR21，不合并、部署、共享、升级旧包、自动入库、定时或邮件。

## 委托来源与固定基线

用户要求继续其GPT《PDF故障专项复核》更新。已读取该聊天完整可得的一轮用户要求与答复，核对其固定PR19提交009c0f658c6a0a23e55e592ca12e5328585766b3。该轮只做专项审查，明确未改业务源码。本轮独立复现四类问题后修代码，不重复开发已有隔离。聊天中的云端Word/ZIP只有sandbox链接，本机未取得其二进制附件，不声称逐页读完其报告或全部15组证据；聊天与本机重现分别留档。

原本机S8 e623abb与远端009树均6f358cf7fb7eba1eaffa0cc67c0247c296517a74；本轮原生fetch已恢复。先保存旧ref并验证两树相同，soft同步新修复分支基础到009，工作区diff SHA/状态前后不变，不强推旧本机e623。原ref仍保refs/matrix/stage8-local-documentary-20261011。

本轮业务5b6184d1a440d210bc717018934e85cb0f584935；97d1a36只规范行尾空白，51ee85a00777baf51252410ec7221e7e79486455只修测试传输契约/补提取附件CI路径。分支agent/matrix-pdf-remediation-20261015，PR https://github.com/pharmaxi/matrix/pull/21。最终文档归档头及CI按本机“远端归档与CI”最新核定续接。

## 确认问题与代码行为

|问题|修复与证据边界|
|---|---|
|表头比较两次读h1、相邻独立表静默合并|修h2；仅相同表头不能证明连续，默认保独立页/表片段及原始None/0，保page/table_index/raw_data。155片段不是确认155个独立医学表。|
|图像页/空文本页假完整，备用成功清首策略错误|逐页文本、检测表、图像清点、OCR和语义状态分轴；全部方法尝试/错误/页原文保留。图像未核、空/失败或降级仍partial，文本长/rc0不升完整。|
|PDF失败但模拟模型可写全文完整|普通单/双、模板、翻译、缓存、两阶段、旧目录、strict入口前置共享policy；实际消费PDF转确定性原件/候选清单。原/parsed矛盾不能洗白；目录-only不误挡，受控证据桥继续原独立质量门。|
|旧pypdf/regex和默认缺文件可漏类型|识别实际旧方法及统一extraction schema；缺文件zero observed pages明确失败范围，无路径JSON亦不能绕过。技术coverage/attempt/附件不重复充独立PDF；policy仅投影元数据。|
|stderr仅留hash、超时和error JSON丢失|本机私有run目录保完整stderr、请求、错误JSON、阶段、实际解释器/依赖/DLL与资源快照及哈希。Windows访问冲突与CPython Fatal文字分开，不由退出码归属模块；API/Word不放私有stderr正文。|
|诊断自身异常覆盖成功提取|journal bootstrap/初始写入/每阶段snapshot和manifest失败独立登记；不覆盖有效result。未知stderr字节数/hash不伪装空文件。合成故障注入验证。|
|ICH/PSG把dict键数当正文字符数|按结构化text消费，保覆盖/错误/pending；内部已取得PDF按SHA复制到operator cache再绑定完整提取旁件，守原边界，不扩大下载文件根。旧字符串仅候选partial，无coverage不冒成功。|
|原两阶段调用未定义函数|按既有服务配置复用provider dispatcher；禁用、缺key、失败/空响应明确降级，机械结构分不冒专业评分或提升。|
|新全页/多技术视图导致任务JSON约500MB|完整worker/源提取JSON独立绑定，普通payload保完整joined if_text及机械页/表清单；全部原页、原表和尝试不删除。外置字段明确未进入payload翻译分母，不能称已译/已审。|
|受限Word仍BE封面及原始临床字段预览|改PDF候选核对清单标题，显示161/155/33等覆盖记录；受限附录仅来源/附件定位，不把未审PK/正文经预览绕回。仅该模式取消硬分页，普通报告默认不变。|

新source_extractions/*.json按cache边界、无symlink/junction、打开FD、大小/SHA、对应父PDF-SHA和两种明确内部容器schema核验；原worker捕获后下载只消费绑定，不从HTTP参数/local_file/下载rawJSON猜路径。旧任务无附件如实缺失，漂移409。JSON附件身份/结构不是医学语义或人类批准。

用户原目标仍是药名启动后五地/PubMed、完整中文专业报告和可追溯证据贯通。受限清单是现有缺口下的程序约束，不能作为目标已完成或永久缩减为资料打包；原十四章受控证据路径保持，专业获取/OCR/译审/条件与台账贯通仍需继续。

## Windows真实取证和仍未解决的原生问题

使用已取得公开JP01，4132654B/SHA d75ebe8627e8a5dbb0152bf7174fde83b662a8e15e1623149e091717acfa6972；源和冻结代码前后哈希不变。没有真实临床资料。

- 旧冻结解析器副本/Windows嵌入3.13.16单次11.813s、rc0、161页169895字符121合并表。本次未复现原故障，不覆盖历史最终JP01的3221225477/parse_failed。
- bundled Windows3.12.14单次rc2、0.266s，在缺beautifulsoup4/python-dotenv的导入阶段失败，未完成PDF提取。其PDF依赖版本也不同，不能据此判定Python版本原因。
- 新解析器本机同3.13单次13.057s、rc0、161页169895字符、155保页界检测片段；33个含图待核页，原生图像对象合计54，非去重医学插图数。整体partial=true/success=false，OCR/语义未执行。此试验后统一类型marker/诊断和交接又有修复，原结果未被就地重写。
- 全原stderr、实际DLL/版本/SHA及资源采样另存本机。已执行仅自建SYNTHETIC child的真0xC0000005回归，父进程/HTTP存活；这是合成失效验证，绝不是JP01根因复现。
- **后续本机宽回归另出现Windows access violation，栈在re.sub→reference_library.catalog.normalize并含invalid frame；该次未产生完整JUnit。仅获得shell exit1，未单独捕获Python进程返回码，不写成已确认3221225477。此前1329通过不能抹掉该中断；该观察亦不能归因pdfplumber或PDF。** 原日志、SHA与未完成说明已保存。

原生故障根因、最小触发条件/原生dump和相同DLL/依赖严格对照仍待。现有隔离/候选门有效不等于Windows便携运行环境稳定性验收。大文件/并发资源和诊断保存空间仍需专门核，未声称已做负载认证。

## 原应用和文档闭包

最终v4在独立cwd/cache经实际POST /query、原worker、统一入口、原Word导出和下载路由完成两例：公开JP01既有结果离线回放，及SYNTHETIC parse_failed反例。没有重复解析PDF；两案例实际模型/翻译/外网调用0。6个会返回虚假全文完整文本的模型mock均未被调用。ASGI内部请求不是新监管联网检索或员工独立使用验收。

JP01和SYNTHETIC的Word/sourceZIP均HTTP200，同次raw/parsed/audit/ledger/manifest、Word/ZIP字节相等；提取附件漂移409并恢复原字节。JP01附件同时保4,132,654B原PDF和5,722,534B完整worker JSON（SHA dc770ae0e1bd5ea260c86f565b39447e77fde8801028d76b5a2af76612f8b2a6），逐对象text/tables/pages/attempts/coverage/errors一致。完整提取在source_extractions/，不能只读raw_data.json即称全部原表已审。

首个失败试验result JSON513054682B（indent2）；最终实际5293889B（compact），同一最终对象用原indent2为6745027B。只按相同格式比较体量，不把格式变化全归功修复。待译字段83709→1000/片段83967→1107是实际payload范围变化，外置材料未计翻译分母、没有“减少未译即译成”的结论。源if_text仍169895字符，全文专业中译未完成。

最后两Word各4页，共8页独立AI及根均逐页实际看图；原生Word16只读内存更新字段、源不保存，0字段错误/裁切/重叠/缺字/异常空白页。标题、pending、161页/155片段/33含图页、反例parse_failed、完整附件指引及受控门可见；原BE建议、虚假完整性/直接申报文本及附录临床值预览均无。WordZIP等、四文件before/after SHA守卫通过；独立Word已退出。标准renderer缺bundled soffice及沙盒COM80070520失败保留，实际采用独立隐藏Word当前用户上下文，不称LO通过或真人Office用途批准。

隔离示例未配置实际指导原则库，reference_library error明确保留，不写成无指南；未据此回退S8的400条接入能力。原reference_data Git树06b9a9cb50509055bda1818f4825226817323ce2和catalog SHA05d1697b…与基线不变；原S7ZIP SHA1457938207fb284856a978faff81376a541a00d06f4a83ce6d12dad409bee2c0仍相同，未升级旧运行/发行。

## 自动回归与真实失败

本机已完成宽范围一次1329passed/4 Windows链接权限skip/8 live排除；随后frozen宽回归原生中断如上，不能填最终本机全通过。聚焦每次按各自日志核，不累计医学完成率。首轮未收集到尚未生成测试文件、个别夹具/日志目录及早期Word数值未显示失败均保留，非医学失败率。

首次CI四环境都只有同一旧静态页面测试失败：status200/body空。实际新依赖Starlette1.8.0在ASGI<2.4监听客户端disconnect；旧测试一发完request即主动disconnect，FileResponse合法取消。修测试receive生命周期，无sleep，保完整静态文件字节/404/API对象身份/Host-Origin等正反例，不降依赖或改业务静态路由。官方固定源码：https://raw.githubusercontent.com/Kludex/starlette/1.8.0/starlette/responses.py 。后续51ee85a四环境和前端结果按本机远端CI实际日志附核，不预填通过。

51ee85a业务核定：PR运行38776192657 completed/success，job116564337224/116564337468各Linux原77报告+1368pytest、3平台skip/8live排除；job116564337637/116564338112各Windows1371pytest/8live排除。实际解释器分别Linux3.12.15/3.13.16、Windows3.12.10/3.13.16。前端job116564337060实际18文件172、lint0错14警告、1520模块冻结生产构建。完整日志与核定JSON已保存，不跨平台/重复累计医学率。CI通过不抹掉本机嵌入解释器未完成宽回归；CI安装requirements.in范围依赖，并非旧发行包63项二进制锁/字节身份复核。

旧PSG扩大测试因存在未确认mock的下载路径已中止、不计成功；故不笼统称整轮“0网络”，0外网只指明确封网的两应用案例及对应合成测试。本轮未新做五地/当前中国或新药查全/官方现行性核查，未取得云报告原件。

## 待关闭与后续入口

1. Windows间歇原生故障：保新的非PDF路径观察，补同环境最小复现、原生dump和明确归属；不由合成AV/单次PDF成功/CI代替。
2. 33个含图页/54图像对象及全部检测表的物理页、图表公式/脚注和专业语义核对；片段保界不等逻辑研究表重建完成。
3. 完整源全文/专业中译、条件/不利观察与报告证据台账；普通PDF清单不是十四章专业报告，受控路径仍需原质量门及专业复核。
4. EMA与旧PDFParserRouter等尚未统一原生隔离或同一coverage接口；本轮strict/ICH/PSG修复不等所有历史路径闭环。
5. S8指南全文索引、当前中国批准/参比/完整说明书、全五地/所有别名及全文筛选、旧待辨9图/疑义/项目适用性仍继承开放。
6. 另一实际使用者18项/专业及Office用途验收、旧包受控升级发布继续未执行；AI不代签，不自动发送或部署。

本机主入口：F:/临床试验智能工作平台/Matrix_PDF专项修复_20261015/00_PDF专项修复与待关闭事项_20261016.html。完整源/诊断/样例/运行数据库仅本机，Git只含通用源码、合成测试和去项目化记录。
