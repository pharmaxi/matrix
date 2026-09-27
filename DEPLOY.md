# PharmaIntel 快速部署指南

## 最简单的部署方式（推荐新手）

### 方式一：本地开发模式（最快）

**步骤 1：配置环境变量**
```bash
# 编辑 .env 文件，填入你的 API Key
MINIMAX_API_KEY=your-api-key-here
```

**步骤 2：启动后端**
```bash
# 在第一个终端窗口
python server.py
# 服务启动在 http://localhost:18765
```

**步骤 3：启动前端**
```bash
# 在第二个终端窗口
cd pharmaintel-ui
pnpm install  # 第一次需要安装依赖
pnpm dev
# 前端启动在 http://localhost:5173
```

**步骤 4：访问**
打开浏览器访问 http://localhost:5173

---

### 方式二：Docker 一键部署（生产环境）

**什么是 Docker？**
Docker 就像一个"集装箱"，把你的应用和所有依赖打包在一起，无论在谁的电脑上都能一模一样地运行。

**步骤 1：安装 Docker**
- Windows/Mac: 下载 Docker Desktop
- Linux: `sudo apt install docker.io docker-compose`

**步骤 2：配置环境变量**
```bash
# 复制环境变量模板
cp .env .env.local
# 编辑 .env.local，填入你的 API Key
```

**步骤 3：一键启动**
```bash
# 构建并启动所有服务
docker-compose up --build

# 后台运行（推荐）
docker-compose up -d --build
```

**步骤 4：访问**
- 前端：http://localhost
- 后端 API：http://localhost:18765

**常用命令**
```bash
# 查看运行状态
docker-compose ps

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down

# 重启服务
docker-compose restart
```

---

## 核心问题解决说明

### 1. 前后端联调问题 ✅ 已解决

**问题**：前端不知道后端在哪里

**解决方案**：
- 开发环境：前端通过 `VITE_API_URL=http://localhost:18765` 连接后端
- 生产环境：Nginx 将 `/api` 请求转发到后端

**配置文件**：
- `pharmaintel-ui/.env.development` - 开发环境配置
- `pharmaintel-ui/.env.production` - 生产环境配置
- `pharmaintel-ui/nginx.conf` - Nginx 反向代理配置

### 2. 部署配置问题 ✅ 已解决

**已添加的配置文件**：

| 文件 | 作用 |
|------|------|
| `.env` | 环境变量模板 |
| `docker-compose.yml` | Docker 编排配置 |
| `pharmaintel-ui/Dockerfile` | 前端构建配置 |
| `pharmaintel-ui/nginx.conf` | 前端 Nginx 配置 |
| `nginx.conf` | 统一入口 Nginx 配置 |

---

## 最简单的使用流程

### 对于开发者（本地开发）
```bash
# 1. 安装依赖
pip install -r requirements.txt
playwright install chromium

cd pharmaintel-ui
pnpm install

# 2. 配置 API Key
# 编辑 .env 文件

# 3. 启动服务
# 终端 1：python server.py
# 终端 2：cd pharmaintel-ui && pnpm dev

# 4. 访问 http://localhost:5173
```

### 对于运维（生产部署）
```bash
# 1. 配置 API Key
# 编辑 .env 文件

# 2. 一键部署
docker-compose up -d

# 3. 访问 http://localhost
```

---

## 故障排查

### 问题 1：前端无法连接后端
**症状**：页面显示"连接失败"

**解决**：
1. 检查后端是否启动：`curl http://localhost:18765/health`
2. 检查前端配置：`cat pharmaintel-ui/.env.development`
3. 确保 VITE_API_URL 指向正确的后端地址

### 问题 2：Docker 启动失败
**症状**：`docker-compose up` 报错

**解决**：
1. 检查 Docker 是否运行：`docker ps`
2. 检查端口是否被占用：`netstat -an | grep 18765`
3. 查看详细日志：`docker-compose logs`

### 问题 3：API Key 无效
**症状**：查询时报错或返回空结果

**解决**：
1. 检查 .env 文件是否正确配置
2. 检查 config.py 是否正确读取环境变量
3. 测试 API Key 是否有效

---

## 功能差距说明

### ✅ 已实现（可直接使用）
- FDA 药品查询
- FDA BE 指南
- EMA 欧洲药品
- CDE 临床试验
- PubMed 文献
- Word 报告生成
- Web API 服务
- React 前端界面

### ⚠️ 待完善（不影响基本功能）
- NMPA 中国药监局（默认关闭）
- ICH M13A（需要额外配置）
- PMDA 日本（功能不完整）

---

## 总结

现在你有了三种使用方式：
1. **开发模式**：`python server.py` + `pnpm dev`
2. **Docker 模式**：`docker-compose up`
3. **命令行模式**：`python main.py`（无需前端）

推荐新手使用 **Docker 模式**，最简单、最稳定。
