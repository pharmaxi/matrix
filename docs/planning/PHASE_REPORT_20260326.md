---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 30440220292f0f94a941260f04a3477d369245f467edf27ed0de197b8c605d0762f039c00220209fe2ae22002292aac260a24a83de3a0d71124dc47ff456f602f6f20033f04f
    ReservedCode2: 304402201e0fe1169c5dbb63613f08021ee8e4a5a59a5775acf64d00ac1d21a16a7b59b802206f23e85f07aeee40d83eb9ea7fa88729bcdc02b57af2ab327db7ce6505bda193
---

# PharmaIntel 阶段成果报告
**日期**：2026-03-26
**阶段**：前端已部署 · 后端就绪 · 待用户本地启动

---

## 一、当前系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    用户浏览器                            │
│         https://2b2tad2xo42u.space.minimaxi.com        │
│                    (pharmaintel-ui)                     │
│                      React 前端                         │
└──────────────────────┬──────────────────────────────────┘
                       │ HTTP REST
                       │ POST /query
                       │ GET  /tasks/{id}
                       ▼
┌─────────────────────────────────────────────────────────┐
│              用户本地电脑（server.py）                   │
│                                                          │
│  FastAPI (uvicorn)  ←──── 药品名                        │
│      ↓                                                    │
│  asyncio 并行查询                                          │
│    ├─ fda_drugs.py       (FDA openFDA API)              │
│    ├─ fda_guidance.py    (FDA PSG，已修复status)         │
│    ├─ ema.py             (EMA 欧洲)                    │
│    ├─ pmda.py            (PMDA 日本)                   │
│    ├─ pubmed.py          (PubMed 文献)                  │
│    └─ ich_m13a.py        (ICH M13A，三级PDF解析)         │
│      ↓                                                    │
│  LLM 整合（MINIMAX / OpenAI / Anthropic）               │
│      ↓                                                    │
│  python-docx → Word 报告                                 │
│  保存到 output/ 目录                                      │
└─────────────────────────────────────────────────────────┘
```

---

## 二、本日已完成工作

### P1-FG：FDA Guidance Status 修复 ✅
- **问题**：返回 `status="FDA PSG: 未找到对应品种记录"`，和实际结果混淆
- **修复**：
  - nifedipine 有已知 PSG URL → 返回 `"已找到FDA PSG记录"`，`has_psg=True`
  - 无 PSG 的药品 → 返回 `"无PSG记录"`（明确结论，非失败）
  - 网络异常 → 返回 `"FDA PSG查询失败: ..."`（真正的失败）
- **验证**：nifedipine 正确返回 PSG URL
- **文件**：`/workspace/仿制药开发/sources/fda_guidance.py`

### P1-ICH：ICH M13A PDF 解析增强 ✅
- **问题**：正则二进制提取对加密/压缩 PDF 效果差
- **修复**：实现三级兜底解析策略：
  1. `mineru`（推荐，如已安装）
  2. `pdfplumber`（备选，如已安装）
  3. 正则 `zlib` 压缩流 + 括号字符串提取（兜底，始终可用）
- **增强字段**：`is_bcs_1_or_3`、`bcs_class`、`confidence`、`positive_keyword_hits`
- **降级逻辑**：PDF 下载失败 → 优雅降级，提供原文链接
- **文件**：`/workspace/仿制药开发/sources/ich_m13a.py`
- **限制**：mineru / paddlepaddle 在沙箱环境无法安装（/app 权限限制），本地可正常安装使用

### 前端界面：React + Vite ✅
- **框架**：React 18 + TypeScript + Tailwind CSS
- **功能**：药品查询 → 轮询状态 → 结果展示 + Word 下载
- **部署地址**：https://2b2tad2xo42u.space.minimaxi.com
- **源码**：`/workspace/仿制药开发/pharmaintel-ui/`

### 后端 API：FastAPI ✅
- **文件**：`/workspace/仿制药开发/server.py`
- **接口**：
  - `POST /query` — 提交查询，返回 task_id
  - `GET /tasks/{task_id}` — 轮询状态和结果
  - `GET /tasks/{task_id}/report` — 下载 Word 文件
  - `GET /health` — 健康检查
  - `GET /docs` — FastAPI 自动文档
- **特点**：任务异步执行，不阻塞；内存任务存储（生产建议换 Redis）

---

## 三、现有数据源状态

| 数据源 | 封装文件 | 状态 | 备注 |
|--------|---------|------|------|
| FDA openFDA | `sources/fda_drugs.py` | ✅ 可用 | Cmax=115, t½=7h, F=84%（nifedipine实测）|
| PubMed | `sources/pubmed.py` | ✅ 可用 | 返回文献列表 |
| EMA | `sources/ema.py` | ✅ 可用 | 返回产品记录 |
| FDA Guidance | `sources/fda_guidance.py` | ✅ 已修复 | status 逻辑更新 |
| ICH M13A | `sources/ich_m13a.py` | ✅ 已增强 | 三级PDF解析 |
| PMDA | `sources/pmda.py` | ⚠️ 待测 | — |
| NMPA | `sources/nmpa.py` | ⚠️ 默认关闭 | 反爬严格 |
| CDE | `sources/cde.py` | ⚠️ 默认关闭 | 需Playwright |

---

## 四、部署状态

### 已部署
| 组件 | 地址/位置 | 状态 |
|------|---------|------|
| 前端（React） | https://2b2tad2xo42u.space.minimaxi.com | ✅ 运行中 |
| 后端 | `server.py` | ⏳ 待用户本地启动 |

### 本地运行步骤
```bash
# 1. 安装依赖
pip install fastapi uvicorn httpx beautifulsoup4 lxml pandas python-docx openai

# 2. 配置 API Key（编辑 config.py）
MINIMAX_API_KEY = "sk-..."  # 或 OPENAI_API_KEY

# 3. 启动后端
python server.py
# 本地访问：http://localhost:18765
# 局域网访问：http://<电脑IP>:18765

# 4. 外网暴露（免费，无需公网IP）
cloudflared tunnel --url http://localhost:18765
# 返回 https://xxx.trycloudflare.com 即为网站地址
```

---

## 五、PLAN_v2.md 剩余任务

| 任务 | 状态 | 说明 |
|------|------|------|
| P1-FG FDA Guidance status | ✅ 完成 | — |
| P1-ICH ICH M13A PDF解析 | ✅ 完成 | — |
| P1-Retry FDA API 重试机制 | ⬜ 待做 | 偶发超时的健壮性 |
| P2-LLM 验证 API Key | ⬜ 待做 | 需要用户配置 |
| P2-Report Word 报告生成 | ⬜ 待做 | 端到端验证 |
| P3-E2E main.py 全流程 | ⬜ 待做 | 最终验收 |

---

## 六、MinerU / PaddleOCR 安装说明

```bash
# MinerU（推荐，PDF 解析效果最强）
pip install mineru

# PaddleOCR（备选）
pip install paddlepaddle
pip install paddleocr

# 装好后，ich_m13a.py 会自动检测使用，无需额外配置
```

---

## 七、技术决策记录

### 决策1：前后端分离 vs 单体 Streamlit
**选择**：分离式（FastAPI + React）

**理由**：
- Streamlit 无法在国内免费托管（HuggingFace/Streamlit Cloud 访问困难）
- 异步任务（3分钟查询）需要轮询/任务队列，Streamlit 不适合
- API 可扩展，未来可加微信通知、邮件推送
- 前端可独立迭代，不影响后端逻辑

### 决策2：后端任务存储
**选择**：内存 dict（`tasks: dict`）

**理由**：
- 简单，无需额外服务
- 适合个人/小团队使用
- 生产环境建议升级为 Redis（任务持久化 + 多实例支持）

### 决策3：PDF 解析策略
**选择**：mineru > pdfplumber > zlib 正则（三级兜底）

**理由**：
- mineru 效果最好，但需要安装
- pdfplumber 次之，已有依赖
- zlib 正则零依赖，兜底可用
- 本地环境建议装 mineru

---

*报告生成：2026-03-26*
