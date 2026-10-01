# PubMed基础集合与九主题可恢复采集

本入口只补齐原查询计划的文献目录、元数据和全部可得结构化摘要，复用本Skill唯一的 `make_plan`、`parse_pubmed` 和 `EUtils`。不另建报告器；资料获取后的医学支持、盐型/产品直接性、专业中译和报告编制仍按原工作流执行。普通应用药名快速检索默认仍为有界查询，不自动触发完整采集。

## 明确启动及恢复

在Matrix候选仓库根目录执行，Python使用现有运行时；本命令无需新增依赖、key或付费模型：

```powershell
python scripts/collect_pubmed_corpus.py --drug "华法林钠" `
  --verified-name warfarin --verified-name "warfarin sodium" --verified-name Coumadin `
  --mesh-term Warfarin `
  --identity-source "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo=009218" `
  --identity-source "https://www.accessdata.fda.gov/drugsatfda_docs/psg/PSG_009218.pdf" `
  --identity-source "https://meshb.nlm.nih.gov/record/ui?ui=D014859" `
  --out tmp/warfarin-corpus-NEW-RUN
```

命令中的已核实名词来自调用者实际核对及来源登记，不由软件猜测。Warfarin MeSH及活性部分宽集合可能含钾盐、其他制剂/规格、动物、背景或其他间接研究，不能把全体命中改称钠盐直接证据。任意药物不得直接套用本例别名或MeSH。

`--max-requests N`为**逻辑EUtils调用**预算；每次调用内部最多4次HTTP尝试，故该字段不是实际GET总次数。成功响应均留存；失败调用保留公开参数、时刻和错误类型。旧EUtils底层重试未逐HTTP尝试留body/status，因此不得编造实际尝试数或以逻辑预算冒称HTTP次数上限。

达到预算或传输失败时生成 `partial`，用原参数、原目录加 `--resume` 继续。恢复重新校验绑定、每个响应SHA256/长度、解析摘要与PMID清单；读取原UTC技术分段上界，不静默推进截止日期。参数、语义计划、代码/解析器版本或hash变化须另开目录，不能修改绑定使旧证据伪装成新运行。

批次 `binding.json`、`plan.json`、`events` 与原 `responses` 不覆盖；每次运行/恢复各有 `attempts/000N/` 的文献JSON、CSV、RIS、选定PMID表及 `search_log.json`。异常原响应单独保存在对应attempt，失败不能进入缓存。未记录完成的孤立响应触发恢复拒绝，保留原件另开运行。

## 查询覆盖与完整状态

- 实际查询原基础式和九主题。初始不限制发表年份、语言、物种或免费全文；主题只是检索候选标签，不是已读内容分类。
- 超过PubMed可枚举上限时按首次创建日 `crdt` 自适应分段；不是发表年代限制。技术范围补集始终检索，保留未来、异常或无创建日记录，不默默排除。
- 日期子段Count之和须等于父Count；各页无重复、无截断；跨段与跨主题按PMID去重。单日或补集超上限、跨段重叠或计数漂移均保持部分状态。
- 保存实际QueryTranslation、warnings、原请求URL/参数、UTC时刻、原响应SHA256。错误字段/忽略词/短语未命中及缺QueryTranslation不能取得完整状态；正常零命中保留`No items found`提示，不能把网络失败记零。
- 结束时重新请求无条件Count、每个分段Count及全部PMID集合；同数换记录也拒绝完整。动态源不是冻结数据库，记录时间窗不等于将来仍相同。
- EFetch缺选定PMID、返回意外ID/重复/缺ID均列缺口。缺ID和书籍记录原件/解析条目保留，不通过丢弃异常提高通过率。
- 完整仅表示**本次指定检索式命中目录及可得摘要**取得并技术核对，不等于所有相关研究/全文已查全、医学语义正确、当前适用或人工审签。

## 原文到后续报告的交接

`literature.json`保留主摘要完整分节、其他语言 `OtherAbstract`、原文著作权提示、语言、MeSH、文献类型及勘误/撤稿关联；无摘要记录仍为元数据。PMC/DOI链接存在不提升为全文获取。记录仅作 `pending_content_review` / `scientific_support=not_evaluated` / `human_approval=false`，需要后续原文、翻译及证据契约实际核查才能进入报告支持主张。

主摘要与其他语言摘要分开，原文不翻译、不截短或拼接为医学结论。关联原XML事件及hash用于定位；同一研究多篇论文还需后续study-family核查，程序不依题名自动删除不同报告。

## 官方依据与边界

2026-10-01核对[NLM PubMed User Guide](https://pubmed.ncbi.nlm.nih.gov/help/)：创建日是首次建立记录日，发表日可能含跨年份纸版/电子日期；记录语言、完整文献和字段翻译需分别核查。技术分段选择crdt和补集仍须运行时验证，不从文档推定线上通过。

同日核对[NCBI EUtilities使用规则](https://eutilities.github.io/site/API_Key/usageandkey/)：无key有请求速率限制。候选实现以同一宿主临时OS锁及单调时钟控制不快于0.5秒/次，涵盖多个本地进程与旧adapter；该锁不能协调同公网IP的其他机器。

合成反例及真实运行QA分别登记；机器测试、原件hash和完整字段不替代专业审阅。运行原件及项目资料仅保存在本机派生目录，不自动提交、共享、入库或启用定时任务。
