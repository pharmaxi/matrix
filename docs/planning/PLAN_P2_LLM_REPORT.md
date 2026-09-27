---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3046022100886a4c42ef8134a2266874c8a8f31f1ec881c495ea665edec3bb2bb1b36e3adc022100ecd4baa03d5e7f56c23d054c11575f27a70317d11b0ec82f22357ffec412dffc
    ReservedCode2: 3046022100ab88bc4cd3c64129a78636acb6b541ace5ac5c5080789547631bf82a688b2d10022100e033b70c648412c4a257ffdbee0b1a0b864f4f70fca4af8a308509dceb478b28
---

# P2-LLM + P2-Report + P3-E2E 开发计划

> 整理日期：2026-03-26  
> 当前基准：模块层全部完成（10个数据源 + drug_map + db.py）  
> 目标：打通 LLM 摘要 + Word 报告生成，端到端可用

---

## 一、现状盘点

```
✅ 已完成
  ├── 10个数据源模块（全部符合 base.py 契约）
  ├── drug_map.py（INN↔品牌名，零依赖）
  ├── db.py（SQLite 持久化）
  ├── inn_rules.py（300+药品 INN中文对照）
  └── 前端（已部署 https://k5cwe2zpkw4k.space.minimaxi.com）

🔴 待完成（P2-LLM + P2-Report + P3-E2E）
  ├── P2-LLM    MiniMax API 连通验证
  ├── P2-Report Word 报告生成
  └── P3-E2E    main.py 端到端验证

📁 相关文件
  ├── llm_integration.py     # LLM 整合（已写，未实测）
  ├── report_generator.py    # Word 报告生成（已写，未实测）
  ├── main.py                 # CLI 主入口（已写，调 P2-LLM/P2-Report）
  ├── config.py               # API Key 配置
  └── data/pharmaintel.db     # SQLite 数据库（已创建）
```

---

## 二、P2-LLM：MiniMax API Key 连通验证

### 目标
确认 MiniMax API Key 有效，能够完成一次完整的对话补全调用。

### 验证方法

**Step 1：确认 Key 配置**
```python
# config.py 中应有：
MINIMAX_API_KEY = "YOUR_MINIMAX_API_KEY"
MINIMAX_BASE_URL = "https://api.minimax.chat/v1"
MINIMAX_MODEL = "MiniMax-Text-01"
```

**Step 2：单次调用测试**
```python
import asyncio
import httpx

async def test_minimax():
    api_key = "YOUR_MINIMAX_API_KEY"
    url = "https://api.minimax.chat/v1/text/chatcompletion_v2"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "MiniMax-Text-01",
        "messages": [
            {"role": "user", "content": "你好，返回 OK"}
        ],
        "max_tokens": 50,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload, headers=headers)
        print(resp.status_code)
        print(resp.json())
```

**预期结果**：
- `status_code == 200`
- `choices[0].message.content` 包含 "OK"

**失败情况处理**：
| 错误 | 原因 | 应对 |
|------|------|------|
| 401 Unauthorized | Key 无效/过期 | 告知用户更换 Key |
| 403 Forbidden | 无权限/地域限制 | 换用 OpenAI Key |
| 429 Rate Limit | 配额用尽 | 降级：摘要返回空字符串 |
| 500 Internal Error | 服务端问题 | 重试 1 次，仍失败则降级 |

---

## 三、P2-Report：Word 报告生成

### 目标
给定测试数据（nifedipine），生成含真实内容的 `.docx` 文件到 `output/`。

### report_generator.py 现有接口（需确认）

```python
def generate_report(
    drug_name: str,
    results: dict[str, dict],   # {source_name: query_result}
    output_dir: str = "output"
) -> str:  # 返回 .docx 文件路径
```

### 报告必须包含的内容（验收标准）

```
□ 药品通用名（中英双语）
□ 品牌名（所有已上市品牌）
□ 申请人和 NDA 编号（NDA 优先）
□ PK 参数表（Cmax / tmax / t½ / F / 蛋白结合率）
□ 不良反应摘要（前 5 条）
□ 适应症
□ FDA PSG 文件链接（如有）
□ EMA 产品信息（如有）
□ PubMed 文献列表（前 3 篇）
□ ICH M13A BCS 分类结论
□ 所有数据注明来源 URL
```

### 测试流程

```bash
cd /workspace/仿制药开发

# 1. 先运行 P2-LLM 验证（确保 Key 可用）
python -c "from llm_integration import generate_summary; ..."
# ❌ 失败 → 修复 llm_integration.py 或更换 Key

# 2. 准备测试数据（mock 所有数据源结果）
python -c "
import asyncio, json
from main import build_report
results = {
    'fda': {'status': 'success', 'brand_name': 'Adalat', 'generic_name': 'nifedipine',
             'manufacturer': 'Bayer', 'application_number': 'NDA018734',
             'pk_parsed': {'Cmax': '50-75', 'tmax': '0.5-1', 'bioavailability': '45-75',
                           't1/2': '2', 'protein_binding': '92-98'}},
    'fda_guidance': {'status': 'success', 'has_psg': True},
    'pubmed': {'status': 'success', 'count': 3},
    'ema': {'status': 'success', 'products': ['Adalat（ Bayer）']},
    'ich_m13a': {'status': 'success', 'bcs_class': 'II', 'is_low_risk': False},
}
path = asyncio.run(build_report('nifedipine', results))
print('报告生成：', path)
"

# 3. 验证文件
ls -lh output/
# 预期：nifedipine_YYYYMMDD_HHMMSS.docx，> 5KB
```

### 潜在问题

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 中文字体缺失 | Linux 无中文字体 | `apt install fonts-noto-cjk` |
| 关键字段缺失 | 数据源返回 not_found | 报告条件字段，`if field: 写入` |
| LLM 摘要超时 | API 慢/超时 | 5 秒超时降级，空摘要不阻断 |
| 多数据源并行乱序 | gather 结果顺序问题 | main.py 中硬编码顺序 |

---

## 四、P3-E2E：main.py 端到端验证

### 目标
`python main.py` → 输入药品名 → 等待约 30 秒 → `output/` 有可用 `.docx`

### 完整测试用例

| 药品 | 预期结果 | 验证重点 |
|------|---------|---------|
| nifedipine | 成功生成报告 | FDA PSG 有文件 |
| empagliflozin | 成功生成报告 | SGLT-2，PK 数据全 |
| dapagliflozin | 成功生成报告 | NDA202293 多规格 |
| atorvastatin | 成功生成报告 | 品牌名补搜 LIPITOR |
| 达格列净二甲双胍 | 报告生成，内容可能不全 | 组合药边界情况 |

### 端到端验收清单

```
□ main.py 启动无崩溃
□ 输入药名后约 30 秒内生成报告（无永久阻塞）
□ output/ 有 .docx 文件（> 5KB）
□ 报告含：药品通用名（中英文）
□ 报告含：品牌名 + NDA 编号
□ 报告含：至少 1 项 PK 参数（真实数据，非占位符）
□ 报告含：PubMed 文献 ≥ 1 篇
□ 报告含：FDA PSG 链接（如有）
□ 报告含：EMA 产品信息（如有）
□ 报告中所有数据标注来源 URL
□ 无 LLM Key 时：降级不阻断，报告仍生成（纯数据）
```

### main.py 当前实现状态

```
main.py 流程：
  1. input("药名：")
  2. asyncio.gather(
       fda_drugs.query(drug),
       fda_guidance.query(drug),
       fda_review.query(drug),
       pubmed.search(drug),
       ema.query(drug),
       pmda.query(drug),
       nmpa.query(drug),
       cde.query(drug),
       ich_m13a.check_low_risk(drug),
     )
  3. db.save_batch(...)     ← 写入 SQLite
  4. generate_report(...)   ← 生成 Word
  5. 打印文件路径
```

---

## 五、执行顺序

```
Step 1  P2-LLM 验证
         → 跑 test_minimax() 脚本
         → 成功 → 记录到开发者日志
         → 失败 → 降级方案（空摘要 / 换 Key）

Step 2  P2-Report 单测
         → 用 mock 数据调 generate_report()
         → 确认 .docx 生成，内容格式正确

Step 3  P3-E2E 真实数据测
         → python main.py → nifedipine
         → 人工检查报告内容

Step 4  P3-E2E 扩大验证
         → 测试 empagliflozin / atorvastatin / dapagliflozin

Step 5  更新开发者日志 + 手册
         → 本次开发结论写入 DEELOPER_LOG.md
         → 更新 PLAN_v3.md（标记 P2 完成）
```

---

## 六、依赖关系图

```
P2-LLM（Key验证）
    │
    ├── ✅ Key有效 ──→ P2-Report（LLM摘要）
    │                      │
    │                      └── ✅ 成功 ──→ P3-E2E
    │                                           │
    └── ❌ Key无效 ──→ P2-Report（降级：空摘要）──┘
```

---

## 七、风险与降级（已更新）

| 风险 | 概率 | 影响 | 应对 |
|------|------|------|------|
| MiniMax Key 无效/配额用尽 | 高 | 阻断 P2-Report | **降级方案已实现**：generate_summary 返回空字符串，报告仅含原始数据，不阻断 |
| 沙箱网络超时 | 中 | P2-LLM 验证不准 | 以本地执行为准 |
| report_generator.docx 格式乱码 | 低 | 报告不可用 | 安装 fonts-noto-cjk（文档已有说明）|
| server.py 3分钟超时 | 高（沙箱） | 无法沙箱测试 E2E | 本地测试，server.py 轮询改造另计 |
| fda_drugs 偶发超时 | 低 | 报告缺 FDA 数据 | 已有 3 次重试，影响小 |
