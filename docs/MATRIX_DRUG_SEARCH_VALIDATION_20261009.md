# Matrix 自由药名检索验证（2026-10-09）

固定基线PR17 `3b64132cb749c7354e6171b86df7fe48e6071b0d`，独立clone分支 `agent/matrix-free-drug-search-20261009`。本机与远端历史版本同树核对后修改；不替换2026.10.08本地发行或运行环境。

## 已完成检查

- 冻结pnpm11.25.0锁文件安装583包，没有改依赖声明或锁文件；独立Node24.19.0环境。
- 最终前端18文件、172项Vitest通过；TypeScript及production构建通过；ESLint0错误、14个既有警告。增加摘要假参数、缺失计数和专业质量/覆盖错轴的负例。
- 最终CI同范围22个Python测试文件：**651通过、3个live/integration项排除**。原中文报告/台账/绑定/拒绝漂移/Word/便携边界均在该选择中。
- 当前364个Python源码/测试文件AST解析通过，diff whitespace检查通过。
- 独立Windows原报告工具77项运行，保留WinError1314的3个符号链接错误（两个用例含两个子例）；不声称整套在本机通过，不删反例，完整不变套件在Linux CI执行。初次子进程GBK输出问题以`PYTHONUTF8=1`明确复核，不混算通过。

## 实际网页/原应用

使用本任务独立127.0.0.1服务、最终构建前端；模型/翻译关闭，只选PubMed、每式最多2条，保留原资料及候选/待审状态：

1. 初版已修UI的中文“非奈利酮片”与英文“Finerenone Tablets”不选药品下拉，原`POST /query`、原worker、统一报告及Word均完成。实际原输入分别保留，资料是15/16唯一PMID，partial，有界取得，不是查全。
2. 真实首次后第二次观察到旧全局HTTP客户端跨worker loop的`Event loop is closed`，没有因缓存取得报告就掩盖此失败；据此补每loop客户端/锁、owner清理及默认PMDA借用生命周期，并新增对应正反例。
3. 最终构建复载一度浏览器自动审批超时（没有不安全判定），新轮原临时标签/验证进程已结束又出现connection refused；保留这些环境失败，没有绕过浏览器策略。恢复同一授权loopback服务后，再用Cua进入最终页面，中文自由输入成功，单选PubMed进度真实显示**0/1**、未选源不显示pending。任务完成17个唯一记录、partial及Word；这是技术运行观察，不是专业审签。
4. 修复池后连续第二次英文`finerenone tablets`原worker完成16个唯一记录和Word，partial；当前验证会话没有再出现旧`Event loop is closed`。默认PMDA备用借用客户端不自行关池，并以真实decorated调用正反例核对。
5. 浏览器摘要发现旧UI硬编码78%而实际原体无该值，独立追溯后删除，并停止把全文段落当半衰期。原文数字不被新猜值替代。新前端负例要求缺定位/条件时不生成PK标量，partial不显示100%资料覆盖、查询状态不显示专业质量评分。

每式Count/QueryTranslation/PMID/截断/失败/摘要层级在实际JSON保留。初版15/16与最终17是各当次有限样本，不强制改成一样，也不当重复查全。原响应、任务、报告和日志在独立本机QA目录，未提交真实运行产物。

## 原生来源观察

NCBI当次基础名式Count1,232，旧BE式0；表明BE零不能推出该药无研究。openFDA指定generic/brand字段本次404，泛文本首条为VORICONAZOLE（相互作用提及），因此未把泛命中当非奈利酮说明书。PubChem英文Title成功、中文/片名404；名称服务未收录不等药物不存在。NMPAIC/NCMI历史双语名称字段用于精确检索候选，不作当前中国批准证明。

## 可复核门禁

`.github/workflows/matrix-drug-input-20261009.yml`：Windows/Linux实际执行源码新旧回归；Linux执行原报告77项；前端冻结安装、所有交互、lint、production构建。没有新增部署、定时、共享、自动入库或付费模型。

回归包含：无建议中英文原文、仅中文候选、编辑/旧规格/历史闭包/IME、失败建议及过期响应、独立剂型规格、真实静态目录/API/JSON中间件、完整盐/复方/释放限定、补检/冲突/错误归纳、CDE逐页HTTP/MCP失败、BE零而基础/其它主题有研究、100条封顶/去重/缺PMID、连续loop/线程/局部清理、PMDA借用资源及真实decorated调用、完整候选/原文包/漂移拒绝。

技术通过不代替真实五地查全、专业译审/OCR、研究条件/对象匹配、当前批准/指南适用性或人类/员工/Office用途验收。[审核与旧问题状态](MATRIX_DRUG_SEARCH_AUDIT_20261009.md)保持。

远端提交、PR与实际CI日志在完成后记录；未运行的检查不能预填为成功。

## 最终远端核定

独立[Draft PR18](https://github.com/pharmaxi/matrix/pull/18)。业务首次原生commit/push为`f96f8465513e510e8dbc258d959590c4c61684a1`；夹具修正本地提交`3055e7e9251fa17e5658328a3eea332cb709cfda`推送停滞后保留引用，以已授权GitHub接口归档`d83916297605283c75e110490fd9757a4db9c42a`，两者同文件树`b3191916bc9ffb61c8a73ff72d1377f1b4bccb50`。没有强推或覆盖他人变动。

已直接读取最终PR run37950607483的真实job日志：Linux113888083794原工具77 OK/后端651通过排除3；Windows113888084250后端651通过排除3；前端113888084200为18文件172通过、lint0错14警告、TypeScript及生产构建成功。push run37950600297相应三job也completed/success；focused37950607464 success。同套件重复或跨平台不累计为医学完成率。

本段及后续连续记忆仅文档归档，不改已验证业务/夹具。最新PR仍open/draft，未合并/部署，原本地便携ZIP SHA256实际仍`1457938207fb284856a978faff81376a541a00d06f4a83ce6d12dad409bee2c0`。

首轮远端push run37949377947的前端成功；后端翻译模拟用例未显式开启`ENABLE_TRANSLATION`，而新CI明确关闭真实翻译，Windows出现1失败/650通过。保留原失败记录，修夹具同时显式开启两个功能开关（使用注入fake translator），没有删除或放宽“原文保留且中译应用”的断言。修后须重新核Windows/Linux日志，不以本机默认配置通过代替CI。
