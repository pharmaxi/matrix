# PharmaIntel 部署指南

本文档提供 PharmaIntel 仿制药情报平台的完整部署指南，涵盖环境要求、部署步骤、配置说明和常见问题。

---

## 目录

1. [系统要求](#1-系统要求)
2. [网络要求](#2-网络要求)
3. [本地开发环境部署](#3-本地开发环境部署)
4. [Docker 部署](#4-docker-部署)
5. [生产环境部署](#5-生产环境部署)
6. [云平台部署](#6-云平台部署)
7. [部署验证](#7-部署验证)
8. [监控与维护](#8-监控与维护)

---

## 1. 系统要求

### 1.1 硬件要求

| 配置项 | 最低要求 | 推荐配置 | 说明 |
|--------|----------|----------|------|
| CPU | 双核处理器 | 四核处理器 | 数据源并行查询需要多核支持 |
| 内存 | 4 GB | 8 GB | Playwright 浏览器需要较多内存 |
| 硬盘 | 5 GB 可用空间 | 20 GB 可用空间 | 报告和缓存会占用磁盘空间 |
| 网络 | 宽带连接 | 稳定宽带 10Mbps+ | 需要访问外部 API |

### 1.2 软件要求

| 软件 | 版本要求 | 用途 | 必需 |
|------|----------|------|------|
| Python | 3.11+ | 后端服务运行 | 是 |
| Node.js | 18+ | 前端构建和运行 | 是 |
| pnpm | 8+ | 前端包管理 | 是 |
| Docker | 20.10+ | 容器化部署 | 可选 |
| Docker Compose | 2.0+ | 多容器编排 | 可选 |

### 1.3 操作系统支持

| 操作系统 | 版本 | 支持状态 | 备注 |
|----------|------|----------|------|
| Windows | 10/11 | ✅ 完全支持 | 推荐 PowerShell 运行 |
| macOS | 10.15+ | ✅ 完全支持 | - |
| Ubuntu | 20.04+ | ✅ 完全支持 | 推荐生产环境 |
| CentOS | 7+ | ✅ 完全支持 | 需要额外配置 |
| Debian | 11+ | ✅ 完全支持 | - |

### 1.4 端口要求

| 端口 | 服务 | 协议 | 说明 |
|------|------|------|------|
| 18765 | 后端 API | HTTP | FastAPI 服务端口 |
| 5173 | 前端开发 | HTTP | Vite 开发服务器 |
| 80 | 前端生产 | HTTP | Nginx 服务端口 |
| 443 | 前端生产 | HTTPS | SSL 加密端口（推荐） |

---

## 2. 网络要求

### 2.1 外部 API 访问

PharmaIntel 需要访问以下外部服务：

| 服务 | 域名 | 用途 | 端口 |
|------|------|------|------|
| Minimax API | api.minimax.chat | LLM 服务 | 443 |
| OpenAI API | api.openai.com | LLM 服务（备选） | 443 |
| FDA API | api.fda.gov | FDA 药品数据 | 443 |
| EMA API | www.ema.europa.eu | 欧洲药品数据 | 443 |
| PubMed API | eutils.ncbi.nlm.nih.gov | 文献数据 | 443 |
| CDE 平台 | www.chinadrugtrials.org.cn | 临床试验数据 | 443 |

### 2.2 网络配置建议

```bash
# 检查网络连通性
curl -I https://api.fda.gov
curl -I https://eutils.ncbi.nlm.nih.gov
curl -I https://www.chinadrugtrials.org.cn

# 如需代理配置
export HTTP_PROXY=http://proxy.example.com:8080
export HTTPS_PROXY=http://proxy.example.com:8080
```

### 2.3 防火墙配置

```bash
# Linux (ufw)
sudo ufw allow 18765/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Linux (firewalld)
sudo firewall-cmd --add-port=18765/tcp --permanent
sudo firewall-cmd --add-port=80/tcp --permanent
sudo firewall-cmd --add-port=443/tcp --permanent
sudo firewall-cmd --reload

# Windows (PowerShell 管理员)
New-NetFirewallRule -DisplayName "PharmaIntel API" -Direction Inbound -Port 18765 -Protocol TCP -Action Allow
```

---

## 3. 本地开发环境部署

### 3.1 环境准备

#### Windows 环境

```powershell
# 1. 安装 Python 3.11+
# 访问 https://www.python.org/downloads/ 下载安装
# 安装时勾选 "Add Python to PATH"

# 2. 验证 Python 安装
python --version
pip --version

# 3. 安装 Node.js 18+
# 访问 https://nodejs.org/ 下载 LTS 版本

# 4. 验证 Node.js 安装
node --version
npm --version

# 5. 安装 pnpm
npm install -g pnpm
pnpm --version
```

#### macOS 环境

```bash
# 1. 安装 Homebrew（如未安装）
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. 安装 Python
brew install python@3.11

# 3. 安装 Node.js
brew install node@18

# 4. 安装 pnpm
npm install -g pnpm

# 5. 验证安装
python3 --version
node --version
pnpm --version
```

#### Linux 环境

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3-pip nodejs npm

# 安装 pnpm
npm install -g pnpm

# CentOS/RHEL
sudo yum install -y python3.11 nodejs npm
npm install -g pnpm
```

### 3.2 项目安装

```bash
# 1. 克隆项目
git clone https://github.com/your-repo/PharmaIntel.git
cd PharmaIntel

# 2. 创建 Python 虚拟环境（推荐）
python -m venv .venv

# Windows 激活
.\.venv\Scripts\activate

# macOS/Linux 激活
source .venv/bin/activate

# 3. 安装 Python 依赖
pip install -r requirements.txt

# 4. 安装 Playwright 浏览器（CDE 模块需要）
playwright install chromium

# 5. 安装前端依赖
cd pharmaintel-ui
pnpm install
cd ..
```

### 3.3 配置环境变量

```bash
# 1. 复制环境变量模板
cp .env.example .env.local

# 2. 编辑配置文件
# Windows
notepad .env.local

# macOS/Linux
nano .env.local
```

**最小配置示例：**

```ini
# 环境标识
ENVIRONMENT=development

# LLM 配置（至少配置一个）
LLM_PROVIDER=minimax
MINIMAX_API_KEY=your-api-key-here

# 服务配置
PORT=18765
HOST=127.0.0.1
```

### 3.4 启动服务

**方式一：分别启动（推荐开发调试）**

```bash
# 终端 1：启动后端
python server.py

# 终端 2：启动前端
cd pharmaintel-ui
pnpm dev
```

**方式二：一键启动**

```bash
# 启动后端（前端需单独启动）
python server.py
```

### 3.5 访问应用

- 前端界面：http://localhost:5173
- 后端 API：http://localhost:18765
- API 文档：http://localhost:18765/docs

---

## 4. Docker 部署

### 4.1 安装 Docker

#### Windows

1. 下载 Docker Desktop：https://www.docker.com/products/docker-desktop
2. 运行安装程序
3. 重启计算机
4. 验证安装：`docker --version`

#### macOS

```bash
brew install --cask docker
open /Applications/Docker.app
```

#### Linux

```bash
# Ubuntu/Debian
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER

# 启动 Docker 服务
sudo systemctl start docker
sudo systemctl enable docker
```

### 4.2 配置环境变量

```bash
# 创建环境变量文件
cp .env.example .env

# 编辑文件，填入 API Key
nano .env
```

### 4.3 构建和运行

**方式一：Docker Compose（推荐）**

```bash
# 构建并启动所有服务
docker-compose up -d --build

# 查看运行状态
docker-compose ps

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

**方式二：单独构建镜像**

```bash
# 构建后端镜像
docker build -t pharmaintel-backend:latest .

# 构建前端镜像
cd pharmaintel-ui
docker build -t pharmaintel-frontend:latest .
cd ..

# 运行后端
docker run -d \
  --name pharmaintel-backend \
  -p 18765:18765 \
  -e MINIMAX_API_KEY=your-api-key \
  -v $(pwd)/output:/app/output \
  -v $(pwd)/cache:/app/cache \
  pharmaintel-backend:latest

# 运行前端
docker run -d \
  --name pharmaintel-frontend \
  -p 80:80 \
  pharmaintel-frontend:latest
```

### 4.4 访问应用

- 前端界面：http://localhost
- 后端 API：http://localhost:18765
- API 文档：http://localhost:18765/docs

### 4.5 Docker 常用命令

```bash
# 查看容器状态
docker-compose ps

# 查看日志
docker-compose logs -f backend
docker-compose logs -f frontend

# 重启服务
docker-compose restart

# 停止并删除容器
docker-compose down

# 重新构建
docker-compose build --no-cache

# 进入容器调试
docker exec -it pharmaintel-backend /bin/bash
```

---

## 5. 生产环境部署

### 5.1 生产环境检查清单

- [ ] 使用 HTTPS（SSL 证书）
- [ ] 配置防火墙规则
- [ ] 设置日志收集
- [ ] 配置监控告警
- [ ] 设置数据备份
- [ ] 配置进程守护
- [ ] 限制资源使用

### 5.2 使用 Systemd 守护进程（Linux）

创建服务文件 `/etc/systemd/system/pharmaintel.service`：

```ini
[Unit]
Description=PharmaIntel API Server
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/pharmaintel
Environment="PATH=/opt/pharmaintel/.venv/bin"
ExecStart=/opt/pharmaintel/.venv/bin/python server.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# 重载 systemd
sudo systemctl daemon-reload

# 启动服务
sudo systemctl start pharmaintel

# 设置开机自启
sudo systemctl enable pharmaintel

# 查看状态
sudo systemctl status pharmaintel
```

### 5.3 Nginx 反向代理配置

创建 `/etc/nginx/sites-available/pharmaintel`：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    # 重定向到 HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL 证书配置
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL 安全配置
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;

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

        # 超时设置（查询可能需要较长时间）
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
}
```

```bash
# 启用站点
sudo ln -s /etc/nginx/sites-available/pharmaintel /etc/nginx/sites-enabled/

# 测试配置
sudo nginx -t

# 重载 Nginx
sudo systemctl reload nginx
```

### 5.4 SSL 证书配置（Let's Encrypt）

```bash
# 安装 Certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书
sudo certbot --nginx -d your-domain.com

# 自动续期测试
sudo certbot renew --dry-run
```

### 5.5 日志管理

```bash
# 创建日志目录
sudo mkdir -p /var/log/pharmaintel
sudo chown www-data:www-data /var/log/pharmaintel

# 配置日志轮转 /etc/logrotate.d/pharmaintel
/var/log/pharmaintel/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 0640 www-data www-data
}
```

### 5.6 数据备份

```bash
# 创建备份脚本 /opt/pharmaintel/scripts/backup.sh
#!/bin/bash
BACKUP_DIR="/opt/backups/pharmaintel"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# 备份数据库
cp /opt/pharmaintel/data/pharmaintel.db $BACKUP_DIR/db_$DATE.db

# 备份报告（最近 7 天）
find /opt/pharmaintel/output -name "*.docx" -mtime -7 -exec cp {} $BACKUP_DIR/ \;

# 清理旧备份（保留 30 天）
find $BACKUP_DIR -type f -mtime +30 -delete

echo "Backup completed: $DATE"
```

```bash
# 添加到 crontab（每天凌晨 3 点执行）
crontab -e
0 3 * * * /opt/pharmaintel/scripts/backup.sh >> /var/log/pharmaintel/backup.log 2>&1
```

---

## 6. 云平台部署

### 6.1 阿里云部署

#### ECS 服务器部署

```bash
# 1. 购买 ECS 实例（推荐配置：2核4G）
# 2. 连接服务器
ssh root@your-ecs-ip

# 3. 安装 Docker
curl -fsSL https://get.docker.com | sh

# 4. 部署应用
git clone https://github.com/your-repo/PharmaIntel.git
cd PharmaIntel
cp .env.example .env
nano .env  # 配置 API Key
docker-compose up -d
```

#### 安全组配置

| 规则 | 端口 | 来源 | 说明 |
|------|------|------|------|
| 入站 | 80 | 0.0.0.0/0 | HTTP |
| 入站 | 443 | 0.0.0.0/0 | HTTPS |
| 入站 | 22 | 管理员 IP | SSH |

### 6.2 腾讯云部署

类似阿里云，使用云服务器 CVM 部署。

### 6.3 AWS 部署

#### EC2 部署

```bash
# 1. 启动 EC2 实例（Amazon Linux 2 或 Ubuntu）
# 2. 连接实例
ssh -i your-key.pem ec2-user@your-ec2-ip

# 3. 安装 Docker
sudo yum update -y
sudo yum install -y docker
sudo service docker start
sudo usermod -a -G docker ec2-user

# 4. 安装 Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# 5. 部署应用
git clone https://github.com/your-repo/PharmaIntel.git
cd PharmaIntel
cp .env.example .env
nano .env
docker-compose up -d
```

### 6.4 Railway 部署

```bash
# 1. 安装 Railway CLI
npm install -g @railway/cli

# 2. 登录
railway login

# 3. 初始化项目
railway init

# 4. 设置环境变量
railway variables set MINIMAX_API_KEY=your-api-key

# 5. 部署
railway up
```

---

## 7. 部署验证

### 7.1 健康检查

```bash
# 检查后端服务
curl http://localhost:18765/health
# 预期返回：{"status": "ok"}

# 检查 API 文档
curl http://localhost:18765/docs
# 预期返回：HTML 内容

# 检查数据源状态
curl http://localhost:18765/api/sources/check
```

### 7.2 功能测试

```bash
# 提交测试查询
curl -X POST http://localhost:18765/query \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "metformin"}'

# 查询任务状态
curl http://localhost:18765/tasks/{task_id}

# 下载报告
curl -O http://localhost:18765/tasks/{task_id}/report
```

### 7.3 性能测试

```bash
# 安装 Apache Bench
sudo apt install apache2-utils

# 并发测试
ab -n 100 -c 10 http://localhost:18765/health

# 响应时间测试
curl -w "@curl-format.txt" -o /dev/null -s http://localhost:18765/api/sources
```

---

## 8. 监控与维护

### 8.1 日志监控

```bash
# 查看后端日志
tail -f /var/log/pharmaintel/app.log

# 查看 Docker 日志
docker-compose logs -f backend

# 查看系统日志
journalctl -u pharmaintel -f
```

### 8.2 性能监控

```bash
# 系统资源监控
htop

# Docker 容器资源
docker stats

# 磁盘使用
df -h
du -sh /opt/pharmaintel/*
```

### 8.3 定期维护

```bash
# 清理缓存（超过 7 天）
find /opt/pharmaintel/cache -type f -mtime +7 -delete

# 清理临时文件
find /opt/pharmaintel/output -name "*.tmp" -delete

# 数据库优化
sqlite3 /opt/pharmaintel/data/pharmaintel.db "VACUUM;"

# 更新依赖（测试后）
pip install -r requirements.txt --upgrade
cd pharmaintel-ui && pnpm update
```

### 8.4 告警配置

建议配置以下监控告警：

| 监控项 | 阈值 | 告警级别 |
|--------|------|----------|
| CPU 使用率 | > 80% | 警告 |
| 内存使用率 | > 85% | 警告 |
| 磁盘使用率 | > 90% | 严重 |
| 服务不可用 | 持续 1 分钟 | 严重 |
| API 响应时间 | > 30 秒 | 警告 |

---

## 相关文档

- [配置参数说明](./CONFIGURATION.md)
- [部署常见问题](./DEPLOYMENT_FAQ.md)
- [部署检查清单](./DEPLOYMENT_CHECKLIST.md)
- [API 文档](./api_guide.md)

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
