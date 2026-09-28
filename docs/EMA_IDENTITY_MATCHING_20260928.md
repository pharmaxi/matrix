# EMA 成分身份匹配修复与验证

日期：2026-09-28。性质：离线回归验证，不是完整产品身份、临床语义或监管验收。

## 基线与范围

- PR #2：`9e2f98784686f754d24dbc5292e30cc5300e5efd`，分支 `codex/research-translation-audit-20260928`。
- PR #4 stack：`67a09ea3b5e2c7b260cd7e6c199425600dd4307a`，分支 `codex/port-drug-research-report-20260928`。
- 两个基线的 `sources/ema.py` / `sources/ema_mcp.py` / 原 EMA 测试文件 Git blob 完全相同。代码、回归测试和本记录可原样应用到两条分支；审计记录只更新 EMA 对应一行，保留各分支自己的架构文字。
- 原审计已复现 `ibuprofen` 匹配 `dexibuprofen`。本次再次对固定基线运行复现；首词截断和裸子串命中均有失败用例。
- 运行时代码只涉及 EMA 匹配、结果分层及调用同一匹配函数的 MCP 接缝。不修改中国来源、分页、OCR、报告生成器、全局依赖或其他 Skill。保留草稿，不合并、不部署。

## 匹配规则

`_IngredientSet` 分别记录完整规范化成分名（`components`）、显式映射后的成分主体（`moieties`）及字段完整性（`complete`）。大小写、Unicode 兼容形式和空白可以规范化，多词成分、立体构型、酯型及未知修饰词不会只留首词。

字符串成分列表按 `/`、`;`、`+`、`,`、换行或独立的 `and` 分隔，按集合比较，顺序不影响结果。仅对查询的每一组分清理末尾规格/剂型词，禁止规格清理吞掉后续组分。盐型/溶剂化形式采用下面的完整名称映射，禁止对所有药物通用删除 `sodium`、`hydrochloride` 等词。

`active_substance` 与 `inn` 同时存在时，二者的完整成分集合必须一致；一个字段的精确命中不能覆盖另一个字段的冲突、复方成员或不完整内容。仅有 INN 时，可确认它明确表示的成分集合。明确查询某盐型时，优先要求 `active_substance` 提供该形式；缺失该字段时，明确写出的同盐型 INN 可作成分名称依据，只有游离成分 INN 不够。

| 情况 | `identity_match.status` | `identity_match.basis` | 处理 |
|---|---|---|---|
| 完整规范化成分集合精确一致 | `identity_confirmed` | `exact` | 进入 `products` |
| 未指定具体盐型，完整集合经显式形式映射一致 | `identity_confirmed` | `salt_equivalent` | 进入 `products`；原始形式仍保留 |
| 目标是记录复方的真子集 | `candidate` | `combination_member` | 保留候选，不能充作目标单方 |
| 名称命中但活性成分不符，或成分字段互相冲突 | `candidate` | `ingredient_conflict` | 保留可解释冲突，不提升身份 |
| 仅产品名命中，无成分依据 | `candidate` | `product_name_only` | 待核验候选 |
| 明确请求盐型，但记录没有证明该形式 | `candidate` | `salt_form_unconfirmed` | 待核验候选 |
| 成分列表残缺、类型不支持或多种形式折叠为同一主体 | `candidate` | `incomplete_ingredients` | 不确认身份 |
| 成分无精确成员交集，名称也无边界命中 | 无返回记录 | — | 不作为相关候选 |

产品名采用词边界命中，只加少量排序分；身份层级先于分数。取消相对于最高分的 60% 截断，避免精确单方把复方候选挤掉。`_match_records` 返回新字典，原 EMA 数据库/缓存记录不被添加查询特有状态。

## 显式形式映射及依据

映射仅用于成分主体检索，不证明不同盐型、制剂、规格、释放特征或给药途径可互换，也不构成 BE 等价判断。`salt_equivalent` 是匹配类别名，其中 dapagliflozin 项实际为溶剂化形式。

| 输入完整形式 | 成分主体 | 来源定位 |
|---|---|---|
| fluvastatin sodium | fluvastatin | [EMA Lescol Annex I–III](https://www.ema.europa.eu/en/documents/referral/lescol-article-30-referrals-annex-i-iii_en.pdf)，定性定量组成中 sodium/free acid 对应 |
| metformin hydrochloride | metformin | [EMA Xigduo](https://www.ema.europa.eu/en/medicines/human/EPAR/xigduo)，Product details 的 Active substance / INN |
| atorvastatin calcium | atorvastatin | [EMA PIP EMEA-001085-PIP01-10](https://www.ema.europa.eu/en/medicines/human/paediatric-investigation-plans/emea-001085-pip01-10)，决定标题的 atorvastatin (calcium) |
| amlodipine besylate / amlodipine besilate | amlodipine | 上述 PIP；[EMA Rasilamlo assessment report](https://www.ema.europa.eu/en/documents/assessment-report/rasilamlo-epar-public-assessment-report_en.pdf)，活性成分描述中的两种拼写 |
| dapagliflozin propanediol monohydrate | dapagliflozin | [EMA Forxiga](https://www.ema.europa.eu/en/medicines/human/EPAR/forxiga)，Product details 的 Active substance / INN |

2026-09-28 获取范围：Forxiga/Xigduo 产品详情正文已读取；Lescol/PIP/Rasilamlo 的相关名称通过官网来源检索片段核对，全文访问失败/受限，未完成全文归档。上述映射保留并收窄原测试已要求的形式，不新增通用盐型推断。besylate/besilate 仅对 amlodipine 显式归一；已列形式也接受括号写法。今后扩大表时，应补官方原文定位、正向测试及相近成分/盐型误配负向测试，不能靠末词删除扩大命中。

## 返回契约和调用链

- 每条匹配记录及转出的产品保留 `identity_match`：状态、依据、目标完整成分/主体、两来源字段的完整成分、记录主体集合、产品类型、名称是否命中。字段冲突或不完整时 `product_type=unknown`，不把矛盾字段的并集误称为复方。
- `products` / `total_count` 只含成分身份已确认的记录。`candidate_products` / `candidate_count` 保留未确认候选及其理由。只有 `products` 进入标准查询的 SmPC 下载与 PK 提取。
- 顶层 `identity_status` 为 `identity_confirmed`、`candidate_only` 或 `not_found`；未评估的 MCP 结果为 `unassessed`。`status=success` 只表示检索返回了相关记录，候选独有时仍可为 success，不能据此判断身份已确认。
- MCP API fallback 的 EPAR 首产品只能从 `products` 中选取；SmPC 路径也只能来自该集合。统一 MCP 结果保留上述状态及候选，不再丢失层级。
- 标准 `ema.query()` 不再凭 MCP 的 `success` 直接短路：只有 EPAR/SmPC 都来自内部 API fallback、且成分身份已确认时才接受该结果。原生 MCP 没有同等身份契约时，回到标准 JSON 核验；没有把未经核验的原生 MCP 内容复制为目标产品证据。
- 成分范围固定为 `scope=active_ingredient_set`。这不是某个商品、批准状态、剂型或特定参比制剂的完整身份确认。

## 验证

环境：Python 3.12.14；pytest 9.1.1；pytest-asyncio 1.4.0；httpx 0.28.1；pdfplumber 0.11.8。测试使用 mock 数据和阻断未模拟 HTTP 的 fixture，无实际 EMA 查询、PDF下载或模型调用。测试夹具中的虚拟产品编号不代表真实批准信息。

新测试：`tests/unit/test_ema_identity.py`，68 项，覆盖审计复现、双向相近前后缀、多词名保留、明确形式映射及未知盐型、不同分隔符、组合集合完整性、字段冲突、产品名误导、盐型证据不足、残缺/非字符串字段、空输入、排序、输入不变、产品转换、持久化状态、只处理已确认产品、默认入口与 MCP fallback。

保留原有 25 项归一化、匹配、产品筛选和记录转换测试。聚焦总计 **93 项通过，无失败、无跳过**：

```bash
python -m pytest tests/unit/test_ema_identity.py \
  tests/unit/test_ema.py::TestNormalizeInn \
  tests/unit/test_ema.py::TestMatchRecords \
  tests/unit/test_ema.py::TestRecordToProduct \
  tests/sources/test_ema.py::TestProductSearchAndFiltering \
  tests/sources/test_ema.py::TestEparDataRetrieval \
  --import-mode=importlib -q -o addopts=''
```

回放固定旧基线，选择 `audited_ibuprofen_dexibuprofen_reproducer` 和 `normalization_retains_complete_unmapped_names`，得到 **6 项预期失败**：前者仍返回 dexibuprofen，后者 5 项均被截为首词。修复后这些相同用例全部通过。代码语法编译和 `git diff --check` 通过。

验证不覆盖完整线上 EMA 数据库、所有成分命名语法、原生 MCP 工具合同、页面/文件身份核实、PDF/OCR、报告或医学专业审签。复杂化学名称中的分隔符、未登记别名和新盐型需要后续明确解析规则与原件证据，当前不自动补全；本次未运行全仓库回归。两个 PR 原有其他未关闭事项继续保留。
