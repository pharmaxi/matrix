# 华法林钠 S2：中国官方来源与跨地区边界核查

2026-10-01，Asia/Shanghai。父任务确认工作基线8d2afa9（PR #10），独立副本`matrix-audit-20261001`。本轮仅保存检索/获取记录，未修改业务代码、原资料或catalog，未形成BE结论、完整中文药品报告、专业中译审签或人工验收。

先读全局Matrix记忆、仓库AGENTS、drug-research-report及来源/证据/报告/QA规则、本地资料库开始入口和维护规则，沿用阶段一`local_context.json`的目录版本2026-09-28/SHA256 05d1697bd36a8c6963e78a9873209811f5966d345ca9b21587228beb875ea6db。原库仍400文件记录；药名元数据0命中不证明全文无药名。未建新索引或更新资料。

## 本轮取得与未关闭

|子任务|实际观察|状态及用途|
|---|---|---|
|NMPA上市药品数据库|[数据库入口](https://www.nmpa.gov.cn/datasearch/home-index.html) web工具HTTP412；本地公开GET默认Win10013，获执行后TLS EOF|没有成功执行产品查询。中国批准文号、持有人、当前规格/标签保持null；失败不写未批准|
|CDE药品目录/参比|[目录](https://www.cde.org.cn/hymlj/index)、[第53批公告](https://www.cde.org.cn/main/news/viewInfoCommon/b0473d105ad212a6493adf5e631d1535)打开0行；索引仅给公告题名和附件名称|0行不是0药品。第53批实际药品行/附件URL/hash均未取得，不能认定包含华法林|
|第19批参比补检|[陕西省药监官方页](https://mpa.shaanxi.gov.cn/ztzl/ypzcgl/fzyyzxpj/201902/t20190227_2422520.html)搜索索引显示19-13：Marevan华法林钠片3mg/Orion Corporation Orion Pharma；备注“国际公认进口”|新增定位线索，原页面打开失败；尚未取得国家原始公告/附件或核后来调整。不能确认当前中国参比，也不能把“国际公认进口”改写为“原研”|
|国家政务NMPA进口查询|[进口药品查询](https://app.gjzwfw.gov.cn/jmopen/webapp/html5/datasearchjkyp/index.html)入口可读，页面有批准文号/通用名输入和验证码；注明服务由NMPA提供|仅取得入口，无已提交查询或产品记录；未绕验证码|
|其他官方补充|[烟台医院2025Q3药价公示](https://www.yantai.gov.cn/art/2025/7/1/art_90041_3282165.html)索引给3mg×100片、HJ20171095、芬兰奥立安；另一官方药价PDF索引给齐鲁2.5mg/H37021314|价格目录索引只供后续批准文号定向定位；不是当前NMPA批准/MAH或采购确认。正文/表格未取得，规格不能自动并为一个产品|

本轮Web检查窗口13:48:55–13:51:38；工具未给每次请求独立时秒，不虚填。两种GET模式分别保留真实起止时刻于`default_get/manifest.json`和`elevated_get/manifest.json`。各5请求，0重试；全部在HTTP响应前失败，所以HTTP状态、原文件路径/hash保持null。取得的Web工具输出仅存`web_observations.json`，不是已下载官方原件；不为原件填工具输出hash。未使用代理、账号、认证绕过或JS拦截绕过。

## 独立核对发现的报告易错点

1. [FDA华法林钠PSG](https://www.accessdata.fda.gov/drugsatfda_docs/psg/PSG_009218.pdf)实际读取3页解析文本，页1明确May2026、Draft–Not for Implementation。它提供美国草案背景，不自动成为中国强制规定。关键剂量/完整复制设计等具体建议未在本轮转成方案建议，仍需中国项目适用性核实和专业复核。
2. [Drugs@FDA NDA009218](https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo=009218)口服片剂逐规格列RLD Yes、RS No、Discontinued；注射规格另列。美国RLD/RS、中国参比、实际可采购性必须分别保存，不能说RLD即正在销售/可采购。
3. [PMDA电子添文](https://www.pmda.go.jp/PmdaSearch/iyakuDetail/300119_3332001D1023_2_01)实际正文确认2026年4月第4版，§26.1沢井製薬；1mg批准号15700AMZ00805000。§3.1与§19是Warfarin Potassium：钾盐/颗粒各自保留产品分支，不静默替换钠盐。Web find曾返回无匹配，而实际open正文有修订号和公司；检索工具“未匹配”不当无资料证据。
4. [HPRA Warfarin Teva 2mg SmPC](https://assets.hpra.ie/products/Human/28484/Licence_PA2050-001-003_05052026115832.pdf)10页解析文本确认钠盐clathrate、相当于华法林钠2mg。页眉为05 May2026，但物理第10页§10“DATE OF REVISION OF THE TEXT”为January2022；§7 MAH为Sun Pharmaceutical Industries Europe B.V.，§8 PA2050/001/003。**PDF/页眉日期与正文修订日期分开，品牌Teva与MAH分开**。此处应跟踪到来源元数据、中文正文、引文和全部导出，避免把文件时间当标签更新。截图p10 Cache miss；未声称完成逐页视觉、专业语义或全EU覆盖。

## 有界检索记录

按顺序执行15个合理定向Web查询，未以宽检索结果数充当产品总数或查全率。第一、二、四组只用NMPA/CDE官方域，第三组增加`.gov.cn`官方定位；查询成功索引与原始页面获取分别记录。

1. 华法林钠片 批准文号 持有人
2. 华法林钠片 参比制剂
3. 华法林钠 参比制剂 目录 公告
4. 华法林钠片 2026
5. “华法林钠” “参比” “53”
6. “华法林钠” “批准”
7. “华法林钠” “Coumadin”
8. “华法林钠片” “Orion”
9. 华法林钠片 参比制剂 国家药监局 第五十三批
10. 华法林钠片 进口 国药准字
11. 华法林钠片 Orion 持有人
12. 华法林钠片 中美上海施贵宝
13. 华法林钠片 第十九批 19-13 参比制剂
14. HJ20171095 华法林钠片
15. 华法林钠片 3mg 原研 参比 调整

第二组返回空索引；无结果仅描述该查询。目录/公告成功索引不等于产品正文。化妆品禁用目录、历史换号目录等不相关索引未当药品批准证据；台湾TFDA和第三方索引未替代中国批准或参比依据。

## 下一轮具体关闭证据

- CN-01：通过合法官方查询或取得授权批准文件，确认每一中国产品批准文号、盐/剂型/规格、当前MAH及状态，保留版本/访问快照；价格索引不能关闭。
- CN-02：优先定位第19批19-13国家原始公告及实际附件行，再核当前官方目录和后续撤销/变更；同时明确原研/中国参比/境外RLD各自证据。
- CN-03：中国当前批准说明书及版本，绑定CN-01产品。未取得前不从美国、日本或爱尔兰标签替换。
- BND-01：HPRA页眉2026-05-05、§10文字修订2022-01、MAH Sun各自字段贯通至所有报告与附件；按必要专业/视觉核查关闭。

中国状态仍为有界部分获取，不能写五地查全。其获取限制不停止PubMed/加拿大等独立分支，保留明确缺口再向下一阶段交接。详细机读字段见`source_status.json`；原S1失败和本S2观察并存。
