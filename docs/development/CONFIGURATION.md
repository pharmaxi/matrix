# PharmaIntel 配置参数说明

本文档详细说明 PharmaIntel 的所有配置参数，包括环境变量、Docker Compose 配置、Nginx 配置和监控配置。

---

## 目录

1. [环境变量配置](#1-环境变量配置)
2. [Docker Compose 配置](#2-docker-compose-配置)
3. [Nginx 配置](#3-nginx-配置)
4. [监控配置](#4-监控配置)
5. [配置最佳实践](#5-配置最佳实践)

---

## 1. 环境变量配置

### 1.1 环境标识

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `ENVIRONMENT` | string | `development` | 运行环境：`development` / `staging` / `production` |
| `DEBUG_MODE` | boolean | 自动判断 | 调试模式，开发环境默认开启 |
| `LOG_LEVEL` | string | 自动判断 | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR` |

**配置示例：**

```ini
ENVIRONMENT=production
DEBUG_MODE=false
LOG_LEVEL=INFO
```

### 1.2 LLM API 配置

#### 基础配置

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `LLM_PROVIDER` | string | `minimax` | LLM 提供商选择 |

**支持的 LLM 提供商：**

| 提供商 | 值 | 说明 |
|--------|------|------|
| Minimax | `minimax` | 推荐，国内访问稳定 |
| OpenAI | `openai` | 需要翻墙 |
| Anthropic | `anthropic` | Claude 模型 |
| DeepSeek | `deepseek` | 国内可用 |
| 硅基流动 | `siliconflow` | OpenAI 兼容接口 |

#### Minimax 配置

| 变量名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| `MINIMAX_API_KEY` | string | 条件 | Minimax API 密钥 |
| `MINIMAX_BASE_URL` | string | 否 | API 基础地址 |
| `MINIMAX_MODEL` | string | 否 | 模型名称 |

**获取方式：**
1. 访问 https://www.minimaxi.com/
2. 注册并登录
3. 进入开发者中心创建应用
4. 复制 API Key

**配置示例：**

```ini
LLM_PROVIDER=minimax
MINIMAX_API_KEY=YOUR_MINIMAX_API_KEY
MINIMAX_BASE_URL=https://api.minimax.chat/v1
MINIMAX_MODEL=MiniMax-Text-01
```

#### OpenAI 配置

| 变量名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| `OPENAI_API_KEY` | string | 条件 | OpenAI API 密钥 |
| `OPENAI_MODEL` | string | 否 | 模型名称，默认 `gpt-4o` |

**配置示例：**

```ini
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-4o
```

#### Anthropic 配置

| 变量名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| `ANTHROPIC_API_KEY` | string | 条件 | Anthropic API 密钥 |
| `ANTHROPIC_MODEL` | string | 否 | 模型名称 |

**配置示例：**

```ini
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-20250514
```

#### 第三方 OpenAI 兼容配置

| 变量名 | 类型 | 必需 | 说明 |
|--------|------|------|------|
| `OPENAI_BASE_URL` | string | 否 | 第三方 API 地址 |
| `OPENAI_API_KEY_THIRD` | string | 条件 | 第三方 API 密钥 |

**配置示例（硅基流动）：**

```ini
LLM_PROVIDER=siliconflow
OPENAI_BASE_URL=https://api.siliconflow.cn/v1
OPENAI_API_KEY_THIRD=sk-...
```

### 1.3 服务配置

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `PORT` | int | `18765` | 后端服务端口 |
| `HOST` | string | `0.0.0.0` | 监听地址 |

**HOST 配置说明：**

| 值 | 说明 | 安全性 |
|------|------|--------|
| `127.0.0.1` | 仅本地访问 | 高 |
| `0.0.0.0` | 允许局域网访问 | 中 |
| `特定 IP` | 绑定特定网卡 | 中 |

**配置示例：**

```ini
# 本地开发
PORT=18765
HOST=127.0.0.1

# 生产环境（配合 Nginx）
PORT=18765
HOST=127.0.0.1

# 局域网访问
PORT=18765
HOST=0.0.0.0
```

### 1.4 数据源开关

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `ENABLE_FDA_DRUGS` | boolean | `true` | FDA openFDA 药品数据 |
| `ENABLE_FDA_GUIDANCE` | boolean | `true` | FDA PSG BE 指南 |
| `ENABLE_FDA_REVIEW` | boolean | `true` | FDA 审评资料 |
| `ENABLE_EMA` | boolean | `true` | EMA 欧洲药品数据 |
| `ENABLE_PMDA` | boolean | `true` | PMDA 日本药品数据 |
| `ENABLE_NMPA` | boolean | `false` | NMPA 中国药监局（数据质量较差） |
| `ENABLE_CDE_REF_LISTED` | boolean | `true` | CDE 参比制剂目录 |
| `ENABLE_CDE_PUB` | boolean | `true` | CDE 临床试验公示 |
| `ENABLE_CDE_YYXZPJ` | boolean | `true` | CDE 一致性评价 |
| `ENABLE_PUBMED` | boolean | `true` | PubMed 文献数据库 |
| `ENABLE_ICH_M13A` | boolean | `false` | ICH M13A 低风险豁免（需要 mineru） |

**配置示例：**

```ini
# 完整配置
ENABLE_FDA_DRUGS=true
ENABLE_FDA_GUIDANCE=true
ENABLE_FDA_REVIEW=true
ENABLE_EMA=true
ENABLE_PMDA=true
ENABLE_NMPA=false
ENABLE_CDE_REF_LISTED=true
ENABLE_CDE_PUB=true
ENABLE_CDE_YYXZPJ=true
ENABLE_PUBMED=true
ENABLE_ICH_M13A=false
```

### 1.5 请求控制

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `MAX_CONCURRENT_REQUESTS` | int | `5` | 最大并发请求数 |
| `REQUEST_TIMEOUT_SECONDS` | int | `15` | 单次请求超时（秒） |
| `CACHE_TTL_DAYS` | int | `7` | 缓存有效期（天） |

**调优建议：**

| 场景 | 并发数 | 超时时间 | 说明 |
|------|--------|----------|------|
| 低配置服务器 | 2-3 | 20s | 减少资源占用 |
| 标准配置 | 5 | 15s | 默认配置 |
| 高性能服务器 | 10+ | 10s | 提高吞吐量 |

### 1.6 PDF 配置

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `MAX_PDF_SIZE_MB` | int | `50` | 单个 PDF 最大大小（MB） |

### 1.7 报告配置

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `REPORT_TEMPLATE` | string | `standard` | 报告模板 |
| `INCLUDE_SOURCE_LINKS` | boolean | `true` | 报告中包含来源链接 |
| `OUTPUT_INCLUDE_ZIP` | boolean | `true` | 输出包含 sources.zip |

### 1.8 其他配置

| 变量名 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `PUBMED_API_KEY` | string | - | PubMed API 密钥（提高请求频率） |
| `MINERU_API_KEY` | string | - | MinerU API 密钥（PDF 解析） |

---

## 2. Docker Compose 配置

### 2.1 完整配置文件

```yaml
version: '3.8'

services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: pharmaintel-backend
    ports:
      - "18765:18765"
    volumes:
      - ./data:/app/data
      - ./output:/app/output
      - ./cache:/app/cache
    environment:
      - MINIMAX_API_KEY=${MINIMAX_API_KEY}
      - PORT=18765
      - HOST=0.0.0.0
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import httpx; httpx.get('http://localhost:18765/health')"]
      interval: 30s
      timeout: 10s
      retries: 3

  frontend:
    build:
      context: ./pharmaintel-ui
      dockerfile: Dockerfile
    container_name: pharmaintel-frontend
    ports:
      - "80:80"
    depends_on:
      - backend
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    container_name: pharmaintel-nginx
    ports:
      - "8080:80"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
    depends_on:
      - backend
      - frontend
    restart: unless-stopped
    profiles:
      - full
```

### 2.2 服务配置详解

#### Backend 服务

| 配置项 | 说明 |
|--------|------|
| `build.context` | 构建上下文目录 |
| `build.dockerfile` | Dockerfile 路径 |
| `container_name` | 容器名称 |
| `ports` | 端口映射：主机:容器 |
| `volumes` | 数据卷挂载 |
| `environment` | 环境变量 |
| `restart` | 重启策略 |
| `healthcheck` | 健康检查配置 |

#### Volume 挂载说明

| 路径 | 说明 | 持久化 |
|------|------|--------|
| `/app/data` | SQLite 数据库 | 是 |
| `/app/output` | 生成的报告 | 是 |
| `/app/cache` | API 响应缓存 | 是 |

#### 健康检查配置

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `interval` | 30s | 检查间隔 |
| `timeout` | 10s | 超时时间 |
| `retries` | 3 | 重试次数 |
| `start_period` | 5s | 启动等待时间 |

### 2.3 常用命令

```bash
# 启动所有服务
docker-compose up -d

# 启动完整模式（包含 Nginx）
docker-compose --profile full up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f backend

# 重启服务
docker-compose restart backend

# 停止并删除
docker-compose down

# 重新构建
docker-compose build --no-cache backend
```

---

## 3. Nginx 配置

### 3.1 前端 Nginx 配置

文件位置：`pharmaintel-ui/nginx.conf`

```nginx
server {
    listen 80;
    server_name localhost;
    root /usr/share/nginx/html;
    index index.html;

    # 前端路由支持（单页应用）
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 反向代理到后端
    location /api {
        proxy_pass http://backend:18765;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }

    # 静态资源缓存
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
}
```

### 3.2 统一入口 Nginx 配置

文件位置：`nginx.conf`

```nginx
server {
    listen 80;
    server_name localhost;

    # 前端静态文件
    location / {
        proxy_pass http://frontend:80;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # API 请求转发到后端
    location /api/ {
        proxy_pass http://backend:18765/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # 超时设置（查询可能需要较长时间）
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }

    # 健康检查
    location /health {
        proxy_pass http://backend:18765/health;
        access_log off;
    }
}
```

### 3.3 生产环境 Nginx 配置

```nginx
# HTTP 重定向到 HTTPS
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

# HTTPS 配置
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL 证书
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL 安全配置
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;

    # HSTS
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    # 前端静态文件
    root /opt/pharmaintel/pharmaintel-ui/dist;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 反向代理
    location /api/ {
        proxy_pass http://127.0.0.1:18765/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 超时设置
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }

    # 健康检查
    location /health {
        proxy_pass http://127.0.0.1:18765/health;
        access_log off;
    }

    # 静态资源缓存
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # Gzip 压缩
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml;
    gzip_min_length 1000;
}
```

### 3.4 Nginx 配置参数说明

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| `worker_processes` | 工作进程数 | auto（自动检测 CPU 核心数） |
| `worker_connections` | 每个进程最大连接数 | 1024 |
| `keepalive_timeout` | 保持连接超时 | 65s |
| `client_max_body_size` | 最大请求体大小 | 50M |
| `proxy_connect_timeout` | 代理连接超时 | 300s |
| `proxy_read_timeout` | 代理读取超时 | 300s |

---

## 4. 监控配置

### 4.1 健康检查端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 服务健康状态 |
| `/api/sources/check` | GET | 数据源健康检查 |
| `/api/stats` | GET | 系统统计信息 |

### 4.2 Prometheus 监控配置（可选）

```yaml
# prometheus.yml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'pharmaintel'
    static_configs:
      - targets: ['localhost:18765']
    metrics_path: '/metrics'
```

### 4.3 日志配置

**Python 日志配置：**

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/var/log/pharmaintel/app.log'),
        logging.StreamHandler()
    ]
)
```

**日志格式说明：**

| 字段 | 说明 |
|------|------|
| `asctime` | 时间戳 |
| `name` | 日志记录器名称 |
| `levelname` | 日志级别 |
| `message` | 日志消息 |

### 4.4 告警规则示例

```yaml
# alertmanager/rules.yml
groups:
  - name: pharmaintel
    rules:
      - alert: ServiceDown
        expr: up{job="pharmaintel"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "PharmaIntel 服务不可用"

      - alert: HighResponseTime
        expr: http_request_duration_seconds{job="pharmaintel"} > 30
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "API 响应时间过长"
```

---

## 5. 配置最佳实践

### 5.1 环境分离

```
项目根目录/
├── .env                    # 基础配置
├── .env.development        # 开发环境
├── .env.staging            # 预发布环境
├── .env.production         # 生产环境
└── .env.local              # 本地覆盖（git 忽略）
```

### 5.2 敏感信息管理

**推荐做法：**

1. 使用环境变量而非硬编码
2. 生产环境使用密钥管理服务
3. 定期轮换 API Key
4. 限制 API Key 权限范围

**禁止做法：**

1. 将 API Key 提交到版本控制
2. 在日志中输出敏感信息
3. 使用默认或弱密钥

### 5.3 配置验证

启动时自动验证配置：

```bash
# 验证配置
python -c "from config import validate_config; validate_config()"

# 打印配置摘要
python -c "from config import print_config_summary; print_config_summary()"
```

### 5.4 配置模板

**开发环境模板：**

```ini
ENVIRONMENT=development
DEBUG_MODE=true
LOG_LEVEL=DEBUG

LLM_PROVIDER=minimax
MINIMAX_API_KEY=YOUR_MINIMAX_API_KEY

PORT=18765
HOST=127.0.0.1

ENABLE_ICH_M13A=false
ENABLE_NMPA=false
```

**生产环境模板：**

```ini
ENVIRONMENT=production
DEBUG_MODE=false
LOG_LEVEL=INFO

LLM_PROVIDER=minimax
MINIMAX_API_KEY=YOUR_MINIMAX_API_KEY

PORT=18765
HOST=127.0.0.1

MAX_CONCURRENT_REQUESTS=10
REQUEST_TIMEOUT_SECONDS=15
CACHE_TTL_DAYS=7

ENABLE_ICH_M13A=false
ENABLE_NMPA=false
```

---

## 相关文档

- [部署指南](./DEPLOYMENT_GUIDE.md)
- [部署常见问题](./DEPLOYMENT_FAQ.md)
- [API 文档](./api_guide.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
