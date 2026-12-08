---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3046022100a2e750477ac36b743e0c47677e05904537168a9aaabc115145aeca995faa61190221009e8892c53755173ed189a95ca4d056cc7a4c7b8985a37a8dd668b4b3a8eab9de
    ReservedCode2: 3045022100b179209833307da72a24fabef881a0166654b280fa4c8b05029cb86dbf4b8c0d0220573656c2a904c6a2cf147c8158cee24ed0af44838f9810c3558836d3337bcf7e
---

# FDA drugs.py 模块测试报告 — 阿托伐他汀钙（Atorvastatin）

**日期**：2026-03-26
**模块**：sources/fda_drugs.py
**版本**：v2.0.1
**测试药名**：atorvastatin

---

## 一、测试结果

| 检查项 | 结果 | 说明 |
|--------|------|------|
| API 连通 | ✅ PASS | api.fda.gov 正常 |
| status 返回 | ✅ PASS | `success` |
| 多申请人返回 | ✅ PASS | `products` 列表含 3 条申请人 |
| ANDA/NDA 区分 | ✅ PASS | 准确识别为 ANDA |
| PK 参数提取 | ⚠️ 部分 | bioavailability=14% |
| 适应症文本 | ✅ PASS | 完整段落 |
| 不良反应文本 | ✅ PASS | 完整段落 |

---

## 二、完整返回数据

### 主记录（PK 最丰富的一条）
```
generic_name:        ATORVASTATIN FILM COATED
brand_name:          Atorvastatin Calcium
manufacturer:       NuCare Pharmaceuticals,Inc.
application_number:   ANDA209912
route:               ORAL
bioavailability:     14%（从文字提取）
```

### products 列表（3 条申请人）

| # | 申请人 | 申请号 | 类型 | NDC |
|---|--------|---------|------|-----|
| 1 | Bryant Ranch Prepack | ANDA211933 | ANDA 仿制 | 71335-1336 |
| 2 | NuCare Pharmaceuticals | ANDA209912 | ANDA 仿制 | 68071-3470 |
| 3 | A-S Medication Solutions | ANDA211933 | ANDA 仿制 | 50090-6054 |

---

## 三、关键发现：NDA 优先过滤逻辑验证

### 验证 1：dapagliflozin（NDA 确认存在）

```
搜索词：dapagliflozin
API 返回：4 条记录，全部 NDA202293
NDA 过滤：通过（所有记录均为 NDA）
主记录选取：Prasco Laboratories（PK 文本最长 7662 字符）
```

**发现**：同一 NDA202293 下有多个持证商/包装商：
- AstraZeneca → FARXIGA（原研品牌）
- A-S Medication Solutions → 授权仿制
- Prasco Laboratories → 授权仿制
- Cardinal Health → 授权仿制

**结论**：AstraZeneca 是原研制造商，但 PK 最丰富的标签来自仿制包装商。
这说明**主记录选"最优 PK"而非"原研制造商"**是当前逻辑。
如需严格取原研，应在 `products` 列表中按 `manufacturer` 二次筛选。

### 验证 2：atorvastatin（ANDA 确认）

```
搜索词：atorvastatin
API 返回：3 条记录，全部 ANDA（ANDA209912 / ANDA211933）
NDA 过滤：无 NDA 记录可筛选，降级使用 ANDA
主记录选取：NuCare Pharmaceuticals（PK 最丰富）
```

**结论**：atorvastatin 的原研药（LIPITOR）未出现在 API 结果中，
可能原因：
1. LIPITOR 的 NDA 尚未同步到 openFDA Label API
2. 搜索词 "atorvastatin" 未匹配到辉瑞 NDA 记录

**已知局限（不阻断）**：
- 通用名搜索可能找不到 NDA 原研药
- 应使用品牌名 "LIPITOR" 或 "atorvastatin calcium" 二次查询补充

---

## 四、NDA 优先过滤工作原理（v2.0.1）

```
输入：API 返回 N 条 Label 记录
  ↓
Step 1：逐条检查 application_number 前缀
  → 以 "ANDA" 开头 → 归入 ANDA 组
  → 不以 "ANDA" 开头 → 归入 NDA 组
  ↓
Step 2：若存在至少一条 NDA
  → 仅在 NDA 组内选主记录（忽略所有 ANDA）
  → 若 NDA 组内多条 → 按 PK 关键词评分排序
  ↓
Step 3：若全为 ANDA
  → 在 ANDA 组内按 PK 关键词评分排序
  ↓
输出：主记录 + products 完整列表（保留所有申请人）
```

---

## 五、已知局限

| 场景 | 状态 | 说明 |
|------|------|------|
| ANDA 仿制药查询 | ✅ 正常 | 过滤后选最优一条 |
| NDA 原研优先 | ✅ 生效 | 有 NDA 时忽略 ANDA |
| 通用名搜不到原研 | ⚠️ 边界 | 应补充品牌名二次查询 |
| 同 NDA 多包装商选谁 | ⚠️ PK 最长 | 非"原研持证商"优先 |
| 特殊人群字段（妊娠等） | ❌ ANDA 缺失 | 正常，ANDA 标签内容短 |

---

## 六、架构更新（v2.0.1）

```
改动前：
  主记录选取逻辑：PK 最长优先
  数据存储：内存 dict（不持久化）
  数据源数量：5 个

改动后：
  主记录选取逻辑：NDA 优先 → PK 最长优先
  数据存储：SQLite（data/pharmaintel.db）
  数据源数量：9 个（新增 FDA Review / DailyMed / NMPA / PMDA / CDE）
```
