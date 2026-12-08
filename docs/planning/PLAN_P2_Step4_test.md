---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022013ccca5f449f40cd402409d2e08f2312893890ec2a35e527ee242c367cc22a710221008637ef0133ef4bae30829a1eef28d3d3ad308e66b6b0424fd04f38af70319de6
    ReservedCode2: 30440220134e6b96dfbe118c3914051bf980c7b1dd065f5c68b47618453636b1926444b202203c404a983ded597764e239841fc74c2f9951be885db6586656d45bbee5894ec1
---

# Step 4 实测计划（pubmed + ich_m13a + dailymed）

> 日期：2026-03-26 夜  
> 目标：Step 4 三模块全部实测验证

---

## 现状

根据 `DEVELOPER_MANUAL.md` v2.1 模块状态表：

| 模块 | 状态 | 备注 |
|------|------|------|
| pubmed.py | ✅ 完成（未实测）| EUtils JSON API |
| ich_m13a.py | ✅ 完成（未实测）| 三级 PDF 解析 |
| dailymed.py | ⚠️ bs4问题？| bs4 在沙箱可能缺失 |
| pmda.py | 🔜 v5.0 | 沙箱网络可能阻断 |
| nmpa.py | 🔜 v5.0 | 默认关闭 |

---

## 执行顺序

```
Step 4.1  pubmed.py → dapagliflozin
Step 4.2  ich_m13a.py → dapagliflozin
Step 4.3  dailymed.py → dapagliflozin（检查 bs4 依赖）
Step 4.4  pmda.py → dapagliflozin（网络可达性）
Step 4.5  P3：cde_reflisted 数据填充（用已知参比制剂）
```

---

## 测试用例

每个模块测 1 个药品（dapagliflozin），确认：
- `status` 为 `success` / `not_found` / `error`
- 有意义的字段有值（非空字符串或非零数字）

### Step 4.1 pubmed.py
```
预期：status=success，articles 列表有内容（PMID/title/journal）
验收标准：
  - articles 总数 > 0
  - 至少 1 条含 title
```

### Step 4.2 ich_m13a.py
```
预期：status=success，bcs_class / is_low_risk 有值
验收标准：
  - status != error
  - bcs_class 或 note 有值
```

### Step 4.3 dailymed.py
```
预期：status=success 或 not_found（bs4 可能缺失）
验收标准：
  - 不报 ImportError
  - status 为 success/not_found/error 其一
```

### Step 4.4 pmda.py
```
预期：status=error（沙箱网络阻断）或 success
验收标准：
  - 不崩溃（无 ImportError/语法错误）
  - error_detail 说明原因
```

---

## 成功标准

- ✅ 所有模块无语法错误
- ✅ 所有模块有明确 status（success/not_found/error）
- ✅ 有数据的模块返回有意义内容
- ✅ 无模块级崩溃（ImportError 等）

---

## 失败处理

| 情况 | 处理 |
|------|------|
| dailymed bs4 缺失 | 改为 lxml 或内置 re 解析 |
| pmda 网络阻断 | 标注为 ⚠️ 沙箱限制，本地可访问 |
| pubmed 返回空 | 调整搜索关键词（INN vs brand）|

---

## P3：cde_reflisted 数据填充

内置缓存为空，导致每次查询返回 not_found。

**方案**：预填充已知参比制剂数据（已知的 NMPA 批次数据）。

**来源**：从 NMPA 已发布通告中手动整理一批参比制剂（20-50 条）。

**待填充数据示例**：
```python
{
    "dapagliflozin": [
        {
            "drug_name": "达格列净",
            "english_name": "Dapagliflozin",
            "brand_name": "安达唐",
            "specification": "10mg",
            "dosage_form": "片剂",
            "holder": "阿斯利康",
            "notes": "原研进口",
            "batch": "第24批",
            "nmpa_url": "..."
        }
    ]
}
```
