# PharmaIntel 生产环境部署指南

本文档详细说明 PharmaIntel 平台的生产环境 Docker 部署配置和操作流程。

## 目录

- [系统要求](#系统要求)
- [快速部署](#快速部署)
- [配置说明](#配置说明)
- [资源限制](#资源限制)
- [日志管理](#日志管理)
- [健康检查](#健康检查)
- [安全配置](#安全配置)
- [运维操作](#运维操作)
- [故障排查](#故障排查)

---

## 系统要求

### 硬件要求

| 组件 | 最低配置 | 推荐配置 |
|------|----------|----------|
| CPU | 2 核 | 4 核+ |
| 内存 | 4 GB | 8 GB+ |
| 存储 | 20 GB | 50 GB+ SSD |

### 软件要求

- Docker Engine 24.0+
- Docker Compose v2.20+
- OpenSSL (用于生成 SSL 证书)

---

## 快速部署

### 1. 环境变量配置

创建 `.env.production` 文件：

```bash
# 必需配置
MINIMAX_API_KEY=your_api_key_here

# 可选配置
VERSION=2.5.0
LOG_LEVEL=INFO
REDIS_PASSWORD=your_redis_password
```

### 2. SSL 证书配置（可选）

```bash
# 生成自签名证书（测试用）
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/ssl/key.pem \
  -out nginx/ssl/cert.pem \
  -subj "/CN=localhost"

# 生产环境建议使用 Let's Encrypt
# certbot certonly --standalone -d your-domain.com
```

### 3. 启动服务

```bash
# 构建并启动所有服务
docker compose -f docker-compose.prod.yml up -d --build

# 查看服务状态
docker compose -f docker-compose.prod.yml ps

# 查看日志
docker compose -f docker-compose.prod.yml logs -f
```

### 4. 验证部署

```bash
# 健康检查
curl http://localhost/health
curl http://localhost/api/health

# 检查服务状态
docker compose -f docker-compose.prod.yml ps
```

---

## 配置说明

### 服务架构

```
                    ┌─────────────────────────────────────┐
                    │           Nginx (80/443)            │
                    │      反向代理 / 负载均衡 / SSL        │
                    └──────────────┬──────────────────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              │                    │                    │
              ▼                    ▼                    ▼
    ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
    │   Frontend      │  │    Backend      │  │     Redis       │
    │   (React)       │  │   (FastAPI)     │  │    (Cache)      │
    │   Port: 80      │  │   Port: 18765   │  │   Port: 6379    │
    └─────────────────┘  └─────────────────┘  └─────────────────┘
```

### 网络配置

- **网络名称**: `pharmaintel-network`
- **子网**: `172.28.0.0/16`
- **网关**: `172.28.0.1`

### 卷挂载

| 卷名称 | 挂载点 | 用途 |
|--------|--------|------|
| pharmaintel-data | /app/data | 数据库文件 |
| pharmaintel-output | /app/output | 报告输出 |
| pharmaintel-cache | /app/cache | 缓存数据 |
| pharmaintel-logs | /app/logs | 应用日志 |
| pharmaintel-redis | /data | Redis 数据 |

---

## 资源限制

### 服务资源配置

| 服务 | CPU 限制 | 内存限制 | CPU 预留 | 内存预留 |
|------|----------|----------|----------|----------|
| Backend | 2.0 | 2 GB | 0.5 | 512 MB |
| Frontend | 0.5 | 512 MB | 0.1 | 128 MB |
| Redis | 1.0 | 1 GB | 0.25 | 256 MB |
| Nginx | 0.5 | 512 MB | 0.1 | 128 MB |

### 调整资源限制

编辑 `docker-compose.prod.yml` 中的资源配置：

```yaml
deploy:
  resources:
    limits:
      cpus: "2.0"
      memory: 2G
    reservations:
      cpus: "0.5"
      memory: 512M
```

---

## 日志管理

### 日志配置

```yaml
x-logging: &default-logging
  driver: json-file
  options:
    max-size: "50m"      # 单文件最大 50MB
    max-file: "5"        # 保留 5 个日志文件
    compress: "true"     # 压缩旧日志
    labels: "service,environment"
```

### 日志查看

```bash
# 查看所有服务日志
docker compose -f docker-compose.prod.yml logs -f

# 查看特定服务日志
docker compose -f docker-compose.prod.yml logs -f backend

# 查看最近 100 行日志
docker compose -f docker-compose.prod.yml logs --tail=100 backend

# 导出日志
docker compose -f docker-compose.prod.yml logs --no-color > logs.txt
```

### 日志轮转

日志自动轮转配置：
- 单文件最大 50MB
- 保留最近 5 个文件
- 自动压缩归档

---

## 健康检查

### 健康检查配置

| 服务 | 检查间隔 | 超时时间 | 重试次数 | 启动等待 |
|------|----------|----------|----------|----------|
| Backend | 30s | 10s | 3 | 30s |
| Frontend | 30s | 10s | 3 | 5s |
| Redis | 30s | 10s | 3 | 10s |
| Nginx | 30s | 10s | 3 | 10s |

### 健康检查端点

```bash
# Nginx 健康检查
curl http://localhost/health

# Backend 健康检查
curl http://localhost/api/health

# Redis 健康检查（容器内部）
docker exec pharmaintel-redis redis-cli ping
```

### 健康状态查看

```bash
# 查看容器健康状态
docker compose -f docker-compose.prod.yml ps

# 查看详细健康检查日志
docker inspect --format='{{json .State.Health}}' pharmaintel-backend | jq
```

---

## 安全配置

### 容器安全

所有服务已配置以下安全选项：

```yaml
security_opt:
  - no-new-privileges:true  # 禁止提权
read_only: true             # 只读文件系统（部分服务）
cap_drop:
  - ALL                      # 丢弃所有能力
cap_add:
  - NET_BIND_SERVICE         # 仅添加必要能力
```

### 非 root 用户运行

- **Backend**: 用户 `pharmaintel` (UID: 1000)
- **Frontend**: 用户 `nginxuser` (UID: 1000)
- **Redis**: 默认 redis 用户
- **Nginx**: 默认 nginx 用户

### 网络安全

- 内部服务不直接暴露到外部
- 仅 Nginx 对外暴露端口 80/443
- 服务间通信使用内部网络

### SSL/TLS 配置

生产环境 SSL 配置：

```nginx
ssl_protocols TLSv1.2 TLSv1.3;
ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
ssl_prefer_server_ciphers off;
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 1d;
ssl_session_tickets off;
```

---

## 运维操作

### 服务管理

```bash
# 启动服务
docker compose -f docker-compose.prod.yml up -d

# 停止服务
docker compose -f docker-compose.prod.yml down

# 重启服务
docker compose -f docker-compose.prod.yml restart

# 重启单个服务
docker compose -f docker-compose.prod.yml restart backend

# 更新服务
docker compose -f docker-compose.prod.yml up -d --build backend
```

### 扩缩容

```bash
# 扩展后端服务（需要负载均衡器支持）
docker compose -f docker-compose.prod.yml up -d --scale backend=3
```

### 备份与恢复

```bash
# 备份数据卷
docker run --rm -v pharmaintel-data:/data -v $(pwd)/backup:/backup \
  alpine tar czf /backup/data-backup-$(date +%Y%m%d).tar.gz /data

# 恢复数据卷
docker run --rm -v pharmaintel-data:/data -v $(pwd)/backup:/backup \
  alpine tar xzf /backup/data-backup-20260331.tar.gz -C /
```

### 清理操作

```bash
# 清理未使用的镜像
docker image prune -a

# 清理未使用的卷
docker volume prune

# 完整清理（谨慎使用）
docker system prune -a --volumes
```

---

## 故障排查

### 常见问题

#### 1. 服务无法启动

```bash
# 检查日志
docker compose -f docker-compose.prod.yml logs backend

# 检查容器状态
docker compose -f docker-compose.prod.yml ps

# 检查资源使用
docker stats
```

#### 2. 健康检查失败

```bash
# 查看健康检查详情
docker inspect --format='{{json .State.Health}}' pharmaintel-backend | jq

# 手动执行健康检查命令
docker exec pharmaintel-backend curl -f http://localhost:18765/health
```

#### 3. 内存不足

```bash
# 检查容器内存使用
docker stats --no-stream

# 调整内存限制
# 编辑 docker-compose.prod.yml 中的 memory 配置
```

#### 4. 网络问题

```bash
# 检查网络
docker network ls
docker network inspect pharmaintel-network

# 重建网络
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d
```

### 日志分析

```bash
# 搜索错误日志
docker compose -f docker-compose.prod.yml logs backend | grep -i error

# 实时监控日志
docker compose -f docker-compose.prod.yml logs -f --tail=100

# 导出日志进行分析
docker compose -f docker-compose.prod.yml logs --no-color > debug.log
```

---

## 配置文件清单

| 文件 | 用途 |
|------|------|
| `Dockerfile` | 后端镜像构建配置 |
| `pharmaintel-ui/Dockerfile` | 前端镜像构建配置 |
| `docker-compose.prod.yml` | 生产环境编排配置 |
| `nginx/nginx.prod.conf` | Nginx 生产配置 |
| `pharmaintel-ui/nginx.conf` | 前端 Nginx 配置 |
| `.env.production` | 生产环境变量 |

---

## 联系支持

如遇问题，请查看：
- 项目文档：`docs/` 目录
- 开发者手册：`docs/DEVELOPER_MANUAL.md`
- API 错误码：`docs/API_ERROR_CODES.md`
