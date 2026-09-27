---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022100e7f472c43ca8e5dfc594b4e2c87c58f1b79f985f2ca1b860a3cb037b9235001e022007728549c63bd801f3bb1a6e26a61f81e71f87d987a2d8ff500b957f3875bb9e
    ReservedCode2: 30440220444ed831a416dbe2b29975e006c2accfa3be44c4b7fab37ab4cb0624221d8de80220359939f87a2bfb4f196c3bfdcda90c89600bbe4401ee13e347e4f831d1c8ae35
---

# v2.5 阶段一完成报告

**日期**：2026-03-27 15:30 GMT+8
**测试环境**：沙盒（网络不通，验证代码逻辑）

---

## 完成情况

| 模块 | 状态 | 验证方式 |
|------|------|---------|
| M1: ICH M13A URL | ✅ 完成 | 沙盒验证逻辑，有网验证URL |
| M2: EMA 查询逻辑 | ✅ 完成 | 沙盒验证逻辑，有网验证区分 |
| M3: FDA PSG URL 发现 | ✅ 完成（v2.4已写）| 有网环境验证 |
| M4: CDE 数据源 | ✅ 完成 | yaozh.com 403可识别，有网验证 |

---

## 各模块关键变更

### M1: ICH M13A URL
**变更**：旧URL `M13A_DraftGuideline_2022.pdf`（404）→ 新URL `M13A.pdf`（Final正式版）

**有网验收**：
```bash
curl -I "https://database.ich.org/sites/default/files/M13A.pdf"
# 期望：HTTP 200，Content-Type: application/pdf
```

### M2: EMA 查询逻辑
**变更**：所有EMA失败策略统一追踪 `failure_reason`：
- `antibot_403` → EMA Cloudflare 封禁
- `not_found_404` → URL 不存在
- `no_epar_record` → EMA 数据库真的没有该药（非EU批准药品）
- `network_error` → 网络不通

**有网验收**：
```python
# fluvastatin（美国药，应返回 no_epar_record）
asyncio.run(ema.query("fluvastatin"))
# → status=not_found, failure_reason="no_epar_record"

# nifedipine（EU批准药，应返回 success）
asyncio.run(ema.query("nifedipine"))
# → status=success, products≥1
```

### M3: FDA PSG URL 发现
**变更**（v2.4已写）：
- 移除过时 `KNOWN_PSG_URLS`
- playwright 浏览器从列表页动态提取 PDF URL
- `_build_error_result` / `_build_not_found_result` 含 `failure_reason`

**有网验收**：
```python
asyncio.run(fda_guidance.query("nifedipine"))
# → status=success, psg_url="https://.../Nifedipine_ERtab_19684_RC3-09.pdf"
```

### M4: CDE 数据源
**变更**：
- yaozh.com 403 → 返回 `yaozh_403_blocked`（区分于其他错误）
- `ConnectError` → 返回 `network_blocked_or_geo_restricted`
- not_found 返回值含手动查询路径

**有网验收**：
```python
asyncio.run(cde_reflisted.query("nifedipine"))
# yaozh.com 可用时：status=success, count≥1
# yaozh.com 不可用时：status=error/403, failure_reason="yaozh_403_blocked"
```

---

## 阶段一验收标准（部署到有网环境后必测）

```
□ ICH M13A PDF 下载成功（HTTP 200，>100KB）
□ EMA fluvastatin → failure_reason="no_epar_record"（非 anti-bot）
□ EMA nifedipine → status=success, products≥1
□ FDA PSG nifedipine → status=success, psg_url含有效PDF
□ CDE nifedipine → status=success（yaozh可用时）
□ CDE fluvastatin → yaozh返回403时 failure_reason="yaozh_403_blocked"
```

---

## 变更文件汇总

| 文件 | 变更 |
|------|------|
| `sources/base.py` | 新增 `DataSourceError` 异常类 |
| `sources/ema.py` | 全模块重构：`_fetch_epar`/`_ema_search_strict` 区分错误类型；`query()` 返回 `failure_reason` |
| `sources/fda_guidance.py` | `_build_not_found_result`/`_build_error_result` 含 `failure_reason`；移除过时 KNOWN_PSG_URLS |
| `sources/cde_reflisted.py` | `_fetch_yaozh` 区分 403/网络错误；`query()` 含 `failure_reason` + 手动查询路径 |
| `sources/ich_m13a.py` | URL 更新：`M13A_DraftGuideline_2022.pdf` → `M13A.pdf`；增强 fallback；修复 Content-Type 大小写 |

---

## 下一步

**阶段二（有网环境验证）**：在有外网的环境里：
1. 跑 `test_v24.py` 验证全流程
2. 跑 `gen_formatted_report.py` 生成氟伐他汀报告
3. 验证 M1-M4 的"有网验收标准"（见各 M 文档）

**阶段三（报告）**：在有真实数据后：
1. 确认各数据源 failure_reason 判断正确
2. 接入 LLM（如有 API Key）
3. 生成最终报告
