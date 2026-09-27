# PharmaIntel 项目部署准备路线图

> 本文档面向完全没有编程经验的新手，提供从现状到成功部署的完整指南。

---

## 一、项目基本信息

### 1.1 项目类型
**Web 应用（前后端分离架构）**

- **后端**：Python FastAPI 服务，提供 RESTful API
- **前端**：React 单页应用（SPA），提供用户界面
- **数据库**：SQLite 轻量级数据库
- **AI 功能**：集成 LLM（大语言模型）生成专业报告

### 1.2 当前开发阶段
**测试阶段 → 生产部署准备阶段**

项目已完成核心功能开发，正在进行：
- ✅ 单元测试（143 个测试通过）
- ⚠️ 集成测试（部分完成）
- ⚠️ 性能优化（待完善）

### 1.3 技术栈详情

#### 后端技术栈
| 技术 | 版本 | 用途 | 学习难度 |
|------|------|------|----------|
| Python | 3.11+ | 主要编程语言 | ⭐⭐ 中等 |
| FastAPI | 最新 | Web API 框架 | ⭐⭐ 中等 |
| Uvicorn | 最新 | ASGI 服务器 | ⭐ 简单 |
| httpx | 0.25+ | 异步 HTTP 客户端 | ⭐⭐ 中等 |
| SQLite | 3.x | 数据库 | ⭐ 简单 |
| python-docx | 1.0+ | Word 报告生成 | ⭐ 简单 |
| Playwright | 1.40+ | 浏览器自动化 | ⭐⭐⭐ 较难 |
| OpenAI SDK | 1.12+ | LLM 调用 | ⭐⭐ 中等 |

#### 前端技术栈
| 技术 | 版本 | 用途 | 学习难度 |
|------|------|------|----------|
| React | 18.3 | UI 框架 | ⭐⭐⭐ 较难 |
| TypeScript | 5.6 | 类型安全 | ⭐⭐⭐ 较难 |
| Vite | 6.0 | 构建工具 | ⭐⭐ 中等 |
| Tailwind CSS | 3.4 | 样式框架 | ⭐⭐ 中等 |
| Radix UI | 最新 | UI 组件库 | ⭐⭐ 中等 |

### 1.4 功能模块清单

#### ✅ 已完成功能模块（可直接使用）

| 模块 | 文件位置 | 功能说明 |
|------|----------|----------|
| FDA 药品查询 | sources/fda_drugs.py | 查询美国 FDA 药品数据库，获取 PK 参数 |
| FDA BE指南 | sources/fda_guidance.py | 获取仿制药生物等效性研究指南 |
| FDA 审评资料 | sources/fda_review.py | 获取 FDA 审评报告 |
| EMA 欧洲药品 | sources/ema.py | 查询欧洲药品管理局数据 |
| CDE 临床试验 | sources/cde.py | 查询中国 CDE 临床试验公示 |
| CDE 参比制剂 | sources/cde_reflisted.py | 查询仿制药参比制剂目录 |
| PubMed 文献 | sources/pubmed.py | 搜索相关医学文献 |
| DailyMed 说明书 | sources/dailymed.py | 获取药品说明书 |
| LLM 整合 | llm_integration.py | AI 整合数据生成报告 |
| Word 报告生成 | report_generator.py | 生成专业 Word 报告 |
| 数据库存储 | db.py | SQLite 数据持久化 |
| Web API 服务 | server.py | RESTful API 接口 |
| 前端界面 | pharmaintel-ui/ | React 用户界面 |
| 单元测试 | tests/unit/ | 143 个测试用例 |

#### ⚠️ 未完成/待优化模块

| 模块 | 问题 | 优先级 | 建议 |
|------|------|--------|------|
| NMPA 中国药监局 | 默认关闭，数据质量差 | P2 低 | 暂不启用 |
| CDE 一致性评价 | 需浏览器渲染 | P1 中 | 后续完善 |
| ICH M13A | 需本地安装 mineru | P2 低 | 暂不启用 |
| PMDA 日本 | 功能不完整 | P2 低 | 后续完善 |
| 前后端联调 | 需测试验证 | P0 高 | **优先处理** |
| 生产环境配置 | 缺少部署配置 | P0 高 | **优先处理** |

---

## 二、差距分析

### 2.1 功能差距

| 差距项 | 当前状态 | 目标状态 | 差距程度 | 解决难度 |
|--------|----------|----------|----------|----------|
| 核心查询功能 | ✅ 完成 | 生产可用 | 无差距 | - |
| LLM 报告生成 | ✅ 完成 | 生产可用 | 无差距 | - |
| 前端界面 | ✅ 开发完成 | 生产可用 | 需联调 | ⭐⭐ 中等 |
| 用户认证 | ❌ 未实现 | 可选功能 | 中等差距 | ⭐⭐⭐ 较难 |
| 数据缓存 | ✅ 本地缓存 | Redis缓存 | 小差距 | ⭐⭐ 中等 |
| 错误处理 | ⚠️ 基础实现 | 完善处理 | 小差距 | ⭐ 简单 |
| 日志系统 | ⚠️ 基础日志 | 结构化日志 | 小差距 | ⭐ 简单 |

### 2.2 技术差距

| 差距项 | 当前状态 | 目标状态 | 差距程度 | 解决难度 |
|--------|----------|----------|----------|----------|
| 部署配置 | ❌ 无 | Docker + CI/CD | 大差距 | ⭐⭐⭐ 较难 |
| 环境变量 | ⚠️ 部分 | 完整配置 | 小差距 | ⭐ 简单 |
| 数据库迁移 | ❌ 无 | Alembic | 中等差距 | ⭐⭐ 中等 |
| API 文档 | ⚠️ 自动生成 | 完善文档 | 小差距 | ⭐ 简单 |
| 监控告警 | ❌ 无 | Prometheus | 中等差距 | ⭐⭐⭐ 较难 |
| 负载均衡 | ❌ 无 | Nginx | 中等差距 | ⭐⭐ 中等 |

### 2.3 运维差距

| 差距项 | 当前状态 | 目标状态 | 差距程度 | 解决难度 |
|--------|----------|----------|----------|----------|
| 部署文档 | ⚠️ 基础文档 | 完整手册 | 小差距 | ⭐ 简单 |
| 备份策略 | ❌ 无 | 定期备份 | 中等差距 | ⭐ 简单 |
| 安全加固 | ⚠️ 基础 | HTTPS + 认证 | 中等差距 | ⭐⭐ 中等 |
| 性能优化 | ⚠️ 基础 | 生产优化 | 小差距 | ⭐⭐ 中等 |

---

## 三、部署准备任务清单

### 阶段一：环境准备（预计 2-3 天）

#### 任务 1.1：服务器环境配置

**前置条件**：
- 一台云服务器（推荐配置：2核4G，Ubuntu 22.04）
- 或本地电脑（Windows/Mac/Linux）

**具体步骤**：

```bash
# 步骤 1：更新系统（Linux）
sudo apt update && sudo apt upgrade -y

# 步骤 2：安装 Python 3.11+
sudo apt install python3.11 python3.11-venv python3-pip -y

# 步骤 3：安装 Node.js 18+
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install nodejs -y

# 步骤 4：安装 pnpm（前端包管理器）
npm install -g pnpm

# 步骤 5：安装 Nginx（可选，用于生产部署）
sudo apt install nginx -y
```

**验收标准**：
- [ ] `python3 --version` 显示 3.11+
- [ ] `node --version` 显示 18+
- [ ] `pnpm --version` 正常显示

#### 任务 1.2：项目依赖安装

**具体步骤**：

```bash
# 步骤 1：进入项目目录
cd /path/to/PharmaIntel

# 步骤 2：创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或 .venv\Scripts\activate  # Windows

# 步骤 3：安装 Python 依赖
pip install -r requirements.txt

# 步骤 4：安装 Playwright 浏览器（用于 CDE 模块）
playwright install chromium

# 步骤 5：安装前端依赖
cd pharmaintel-ui
pnpm install
```

**验收标准**：
- [ ] `pip list` 显示所有依赖
- [ ] `playwright --version` 正常显示
- [ ] 前端 node_modules 目录存在

#### 任务 1.3：环境变量配置

**具体步骤**：

1. 创建 `.env` 文件（或在 `config.py` 中配置）
2. 填入必要的 API Key：

```python
# config.py 中需要配置的关键项
MINIMAX_API_KEY = "your-api-key-here"  # LLM API 密钥（必填）
```

**验收标准**：
- [ ] API Key 已正确配置
- [ ] 运行测试验证配置正确

---

### 阶段二：代码优化（预计 3-5 天）

#### 任务 2.1：配置管理优化

**具体步骤**：

1. 创建 `.env.example` 模板文件
2. 敏感信息移至环境变量
3. 添加配置验证逻辑

**验收标准**：
- [ ] 敏感信息不在代码中硬编码
- [ ] 配置验证正常工作

#### 任务 2.2：错误处理完善

**具体步骤**：

1. 统一错误响应格式
2. 添加全局异常处理
3. 完善日志记录

**验收标准**：
- [ ] 错误响应格式统一
- [ ] 关键操作有日志记录

#### 任务 2.3：性能优化

**具体步骤**：

1. 添加请求缓存
2. 优化数据库查询
3. 前端资源压缩

**验收标准**：
- [ ] 页面加载时间 < 3秒
- [ ] API 响应时间 < 30秒

---

### 阶段三：测试验证（预计 2-3 天）

#### 任务 3.1：单元测试

**具体步骤**：

```bash
# 运行单元测试
python -m pytest tests/unit/ -v

# 运行测试并生成覆盖率报告
python -m pytest tests/unit/ --cov=. --cov-report=html
```

**验收标准**：
- [ ] 所有 143 个单元测试通过
- [ ] 测试覆盖率 > 80%

#### 任务 3.2：集成测试

**具体步骤**：

1. 启动后端服务：`python server.py`
2. 启动前端服务：`cd pharmaintel-ui && pnpm dev`
3. 测试完整查询流程

**验收标准**：
- [ ] 前后端正常通信
- [ ] 查询流程完整可用
- [ ] 报告生成正常

#### 任务 3.3：性能测试

**具体步骤**：

1. 并发请求测试
2. 内存使用监控
3. 响应时间测试

**验收标准**：
- [ ] 支持 5 个并发请求
- [ ] 内存使用 < 1GB
- [ ] 响应时间 < 30秒

---

### 阶段四：部署配置（预计 2-3 天）

#### 任务 4.1：Docker 容器化（推荐）

**创建 Dockerfile**：

```dockerfile
# 后端 Dockerfile
FROM python:3.11-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 安装 Playwright
RUN playwright install chromium
RUN playwright install-deps chromium

# 复制项目文件
COPY . .

# 暴露端口
EXPOSE 18765

# 启动命令
CMD ["python", "server.py"]
```

**创建 docker-compose.yml**：

```yaml
version: '3.8'

services:
  backend:
    build: .
    ports:
      - "18765:18765"
    volumes:
      - ./data:/app/data
      - ./output:/app/output
    environment:
      - MINIMAX_API_KEY=${MINIMAX_API_KEY}
  
  frontend:
    build: ./pharmaintel-ui
    ports:
      - "80:80"
    depends_on:
      - backend
```

**验收标准**：
- [ ] `docker-compose up` 正常启动
- [ ] 服务可正常访问

#### 任务 4.2：Nginx 配置

**创建 Nginx 配置**：

```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    # 前端静态文件
    location / {
        root /var/www/pharmaintel-ui/dist;
        try_files $uri $uri/ /index.html;
    }
    
    # API 反向代理
    location /api {
        proxy_pass http://127.0.0.1:18765;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

**验收标准**：
- [ ] 前端页面正常访问
- [ ] API 请求正常转发

#### 任务 4.3：进程管理

**创建 Systemd 服务**：

```ini
# /etc/systemd/system/pharmaintel.service
[Unit]
Description=PharmaIntel API Server
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/var/www/pharmaintel
ExecStart=/var/www/pharmaintel/.venv/bin/python server.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**验收标准**：
- [ ] 服务自动启动
- [ ] 崩溃后自动重启

---

### 阶段五：上线发布（预计 1-2 天）

#### 任务 5.1：预发布验证

**检查清单**：
- [ ] 所有功能正常工作
- [ ] 数据备份机制就绪
- [ ] 监控告警配置完成

#### 任务 5.2：正式发布

**具体步骤**：

1. 部署到生产服务器
2. 配置域名解析
3. 启用 HTTPS（使用 Let's Encrypt）

```bash
# 安装 Certbot
sudo apt install certbot python3-certbot-nginx

# 获取 SSL 证书
sudo certbot --nginx -d your-domain.com
```

**验收标准**：
- [ ] 域名正常解析
- [ ] HTTPS 正常工作
- [ ] 用户可正常访问

#### 任务 5.3：监控配置

**推荐工具**：
- Prometheus + Grafana（监控）
- Sentry（错误追踪）
- Uptime Robot（可用性监控）

**验收标准**：
- [ ] 服务状态可监控
- [ ] 异常有告警通知

---

## 四、时间节点规划

```
Week 1: 环境准备 + 代码优化
├── Day 1-2: 服务器环境配置
├── Day 3-4: 项目依赖安装
└── Day 5-7: 代码优化

Week 2: 测试验证 + 部署配置
├── Day 1-2: 单元测试 + 集成测试
├── Day 3-4: Docker 容器化
└── Day 5-7: Nginx + 进程管理

Week 3: 上线发布
├── Day 1: 预发布验证
├── Day 2: 正式发布
└── Day 3-7: 监控 + 优化
```

**总预计时间：2-3 周**

---

## 五、风险评估

| 风险项 | 可能性 | 影响 | 应对措施 |
|--------|--------|------|----------|
| LLM API 不稳定 | 中 | 高 | 添加重试机制和降级方案 |
| CDE 网站变化 | 中 | 中 | 监控并及时更新爬虫 |
| 并发性能不足 | 低 | 中 | 添加缓存和负载均衡 |
| 数据丢失 | 低 | 高 | 定期备份数据库 |
| 安全漏洞 | 低 | 高 | 定期更新依赖，启用 HTTPS |

---

## 六、快速启动指南（新手版）

### 最简单的启动方式

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 安装浏览器
playwright install chromium

# 3. 配置 API Key（编辑 config.py）
# MINIMAX_API_KEY = "your-api-key"

# 4. 启动服务
python server.py

# 5. 访问
# 打开浏览器访问 http://localhost:18765
```

### 命令行方式（无需前端）

```bash
# 直接运行命令行版本
python main.py

# 输入药名，等待报告生成
# 报告保存在 output/ 目录
```

---

## 七、联系与支持

如遇问题，请参考：
- 项目文档：`docs/` 目录
- 测试报告：`docs/PROJECT_CLEANUP_REPORT.md`
- API 文档：启动服务后访问 `/docs`

---

*文档生成日期：2026-03-28*
