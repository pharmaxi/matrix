# PharmaIntel 本地部署详细指南

## 目录
1. [项目概述](#项目概述)
2. [系统要求](#系统要求)
3. [安装步骤](#安装步骤)
4. [配置说明](#配置说明)
5. [使用指南](#使用指南)
6. [功能详解](#功能详解)
7. [故障排查](#故障排查)
8. [高级配置](#高级配置)

---

## 项目概述

### 什么是 PharmaIntel？

PharmaIntel 是一个**仿制药生物等效性情报平台**，帮助用户快速查询药品信息并生成专业报告。

### 核心功能

| 功能 | 说明 | 数据来源 |
|------|------|----------|
| **FDA 药品查询** | 查询美国 FDA 批准的药品信息 | FDA API |
| **FDA BE 指南** | 获取生物等效性研究指南 | FDA PSG |
| **EMA 欧洲药品** | 查询欧洲药品管理局数据 | EMA EPAR |
| **PubMed 文献** | 搜索相关医学文献 | PubMed |
| **CDE 临床试验** | 查询中国临床试验公示 | CDE 官网 |
| **AI 报告生成** | 自动生成 Word 格式报告 | LLM API |

### 技术架构

```
┌─────────────────────────────────────────────────────────┐
│                    用户界面层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │   查询页面   │  │   状态页面   │  │   报告预览   │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│                         ↑                               │
│                    React + TypeScript                   │
│                         ↑                               │
├─────────────────────────┼───────────────────────────────┤
│                    API 接口层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │  /query     │  │  /api/stats │  │ /api/sources│     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│                         ↑                               │
│                    FastAPI (Python)                     │
│                         ↑                               │
├─────────────────────────┼───────────────────────────────┤
│                    数据处理层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │  数据源查询  │  │  数据解析   │  │  报告生成   │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│                         ↑                               │
│              FDA / EMA / PubMed / CDE                   │
└─────────────────────────┴───────────────────────────────┘
```

---

## 系统要求

### 硬件要求

| 配置项 | 最低要求 | 推荐配置 |
|--------|----------|----------|
| CPU | 双核处理器 | 四核处理器 |
| 内存 | 4 GB | 8 GB |
| 硬盘 | 2 GB 可用空间 | 10 GB 可用空间 |
| 网络 | 宽带连接 | 稳定宽带 |

### 软件要求

| 软件 | 版本要求 | 用途 |
|------|----------|------|
| Python | 3.11+ | 后端服务运行 |
| Node.js | 18+ | 前端构建和运行 |
| 浏览器 | Chrome/Firefox/Edge 最新版 | 访问界面 |

### 操作系统支持

- ✅ Windows 10/11
- ✅ macOS 10.15+
- ✅ Ubuntu 20.04+ / CentOS 7+

---

## 安装步骤

### 第一步：安装 Python

#### Windows 安装

1. **下载 Python**
   - 访问 https://www.python.org/downloads/
   - 点击 "Download Python 3.11.x"

2. **运行安装程序**
   ```
   ☑️ 勾选 "Add Python to PATH"（非常重要！）
   ☑️ 勾选 "Install launcher for all users"
   点击 "Install Now"
   ```

3. **验证安装**
   ```powershell
   # 打开 PowerShell 或 CMD
   python --version
   # 应该显示：Python 3.11.x
   
   pip --version
   # 应该显示：pip x.x.x from ...
   ```

#### macOS 安装

```bash
# 使用 Homebrew 安装（推荐）
brew install python@3.11

# 验证
python3 --version
```

#### Linux 安装

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip

# CentOS/RHEL
sudo yum install python3.11 python3.11-pip

# 验证
python3.11 --version
```

---

### 第二步：安装 Node.js

#### Windows 安装

1. **下载 Node.js**
   - 访问 https://nodejs.org/
   - 下载 LTS（长期支持）版本

2. **运行安装程序**
   - 按照向导提示安装
   - 保持默认选项即可

3. **验证安装**
   ```powershell
   node --version
   # 应该显示：v18.x.x 或更高
   
   npm --version
   # 应该显示：9.x.x 或更高
   ```

#### macOS 安装

```bash
# 使用 Homebrew
brew install node@18

# 验证
node --version
```

#### Linux 安装

```bash
# Ubuntu/Debian
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# 验证
node --version
```

---

### 第三步：获取 API Key

PharmaIntel 需要 LLM API Key 来生成 AI 整合报告。

#### 方案 A：Minimax（推荐，国内可用）

**注册流程：**

1. **访问官网**
   - 打开 https://www.minimaxi.com/
   - 点击右上角 "登录/注册"

2. **注册账号**
   - 使用手机号注册
   - 完成实名认证（需要身份证）

3. **创建应用**
   ```
   1. 登录后进入 "开发者中心"
   2. 点击 "创建应用"
   3. 填写应用名称：PharmaIntel
   4. 选择模型：abab6.5-chat 或 abab6-chat
   5. 点击 "创建"
   ```

4. **获取 API Key**
   ```
   1. 进入应用详情页
   2. 点击 "API Key" 标签
   3. 点击 "创建 API Key"
   4. 复制生成的 Key（格式：eyJhbGciOiJIUzI1NiIs...）
   ```

5. **充值（可选）**
   - 新账号有免费额度
   - 如需更多额度，点击 "充值"

#### 方案 B：OpenAI（需要翻墙）

1. **访问官网**
   - 打开 https://platform.openai.com/
   - 注册/登录账号

2. **创建 API Key**
   ```
   1. 点击右上角个人头像
   2. 选择 "View API keys"
   3. 点击 "Create new secret key"
   4. 复制生成的 Key（格式：sk-...）
   ```

3. **注意事项**
   - 需要绑定信用卡
   - 新账号有 $5 免费额度

---

### 第四步：下载项目代码

#### 方式 A：Git 克隆（推荐）

```bash
# 克隆仓库
git clone https://github.com/your-repo/PharmaIntel.git

# 进入项目目录
cd PharmaIntel
```

#### 方式 B：直接下载

1. 访问项目仓库页面
2. 点击 "Code" → "Download ZIP"
3. 解压到本地目录

---

### 第五步：一键启动

```bash
# 进入项目目录
cd PharmaIntel

# 运行一键启动脚本
python start.py
```

**首次运行流程：**

```
============================================================
PharmaIntel 一键启动
============================================================

ℹ 检查 Python 版本...
✓ Python 3.11.4 ✓

ℹ 检查配置文件...
⚠ 配置文件不存在

============================================================
配置向导
============================================================

ℹ 欢迎使用 PharmaIntel！
ℹ 首次使用需要进行一些基本配置。

步骤 1/2: 配置 LLM API Key
ℹ PharmaIntel 需要 LLM API Key 来生成报告
ℹ 支持的提供商: Minimax, OpenAI, Anthropic

如何获取 API Key:
  1. 访问 https://www.minimaxi.com/ (推荐)
  2. 注册账号并登录
  3. 进入开发者中心创建应用
  4. 复制 API Key

请选择 LLM 提供商 (minimax/openai/anthropic) [默认: minimax]: minimax
请输入 minimax 的 API Key: eyJhbGciOiJIUzI1NiIs...

✓ 配置已保存 ✓

步骤 2/2: 功能开关配置
ℹ 您可以在设置页面随时修改这些配置

是否启用 CDE 临床试验查询? (y/n) [默认: y]: y
是否启用 PubMed 文献查询? (y/n) [默认: y]: y

✓ 配置完成！✓
ℹ 配置文件位置: D:\agent\0.PharmaIntel\.env.local

ℹ 检查 Python 依赖...
⚠ 缺失依赖: playwright

ℹ 正在安装缺失依赖: playwright...
[安装进度显示...]
✓ 依赖安装完成 ✓

ℹ 检查 Playwright 浏览器...
⚠ Chromium 浏览器未安装

ℹ 正在安装 Chromium 浏览器...
ℹ 这可能需要几分钟时间...
[下载进度显示...]
✓ Chromium 浏览器安装完成 ✓

ℹ 检查 Node.js...
✓ Node.js v18.17.0 ✓

ℹ 检查 pnpm...
✓ pnpm 8.6.0 ✓

ℹ 检查前端依赖...
⚠ 前端依赖未安装

ℹ 正在安装前端依赖...
[安装进度显示...]
✓ 前端依赖安装完成 ✓

============================================================
启动服务
============================================================

ℹ 正在启动后端服务...
✓ 后端服务启动成功 ✓
ℹ 后端地址: http://localhost:18765

ℹ 正在启动前端服务...
✓ 前端服务启动成功 ✓
ℹ 前端地址: http://localhost:5173

ℹ 正在打开浏览器...
✓ 浏览器已打开 ✓

============================================================
PharmaIntel 服务状态
============================================================

● 后端服务: http://localhost:18765
● 前端界面: http://localhost:5173
● API 文档: http://localhost:18765/docs

快捷操作:
  - 按 Ctrl+C 停止服务
  - 访问 http://localhost:5173 使用系统
  - 查看 API 文档: http://localhost:18765/docs

服务运行中...
按 Ctrl+C 停止服务
```

---

## 配置说明

### 配置文件详解

配置文件位置：`.env.local`

```ini
# ============================================
# PharmaIntel 本地配置文件
# 生成时间: 2024-01-15 10:30:00
# ============================================

# --------------------------------------------
# LLM API 配置（必填）
# --------------------------------------------
# 提供商选择: minimax / openai / anthropic
LLM_PROVIDER=minimax

# API Key（从对应平台获取）
MINIMAX_API_KEY=eyJhbGciOiJIUzI1NiIs...

# 备用 API Key（可选）
# OPENAI_API_KEY=sk-...
# ANTHROPIC_API_KEY=sk-ant-...

# --------------------------------------------
# 服务配置
# --------------------------------------------
# 后端服务端口（默认 18765）
PORT=18765

# 监听地址
# 127.0.0.1 = 仅本地访问（安全）
# 0.0.0.0   = 允许局域网访问
HOST=127.0.0.1

# --------------------------------------------
# 前端配置
# --------------------------------------------
# 前端连接的后端地址
VITE_API_URL=http://localhost:18765

# --------------------------------------------
# 功能开关
# --------------------------------------------
# ICH M13A 低风险豁免评估
# 需要本地安装 mineru，默认关闭
ENABLE_ICH_M13A=false

# NMPA 中国药监局
# 数据质量较差，默认关闭
ENABLE_NMPA=false

# --------------------------------------------
# 数据源开关
# --------------------------------------------
ENABLE_CDE=true
ENABLE_PUBMED=true
```

### 配置项说明

| 配置项 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| `LLM_PROVIDER` | 是 | - | LLM 提供商：minimax/openai/anthropic |
| `MINIMAX_API_KEY` | 条件 | - | Minimax API Key |
| `OPENAI_API_KEY` | 条件 | - | OpenAI API Key |
| `PORT` | 否 | 18765 | 后端服务端口 |
| `HOST` | 否 | 127.0.0.1 | 监听地址 |
| `ENABLE_CDE` | 否 | true | 启用 CDE 查询 |
| `ENABLE_PUBMED` | 否 | true | 启用 PubMed 查询 |
| `ENABLE_ICH_M13A` | 否 | false | 启用 ICH M13A |
| `ENABLE_NMPA` | 否 | false | 启用 NMPA 查询 |

---

## 使用指南

### 界面导航

```
┌─────────────────────────────────────────────────────────┐
│  💊 PharmaIntel          [查询] [状态]           ● 已连接  │
│  仿制药生物等效性情报平台                                  │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  [查询页面内容] 或 [状态页面内容]                          │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### 查询药品

**步骤：**

1. **输入药品名**
   - 在搜索框输入英文通用名（如 `metformin`）
   - 或点击示例药品快速填充

2. **点击查询**
   - 点击"🚀 查询"按钮
   - 或按 Enter 键

3. **等待结果**
   - 显示进度条和当前状态
   - 通常需要 30-60 秒

4. **查看报告**
   - FDA 药品信息
   - FDA BE 指南
   - EMA 欧洲药品
   - ICH M13A 评估
   - PubMed 文献

5. **下载报告**
   - 点击"下载 Word 报告"按钮
   - 报告保存到 `output/` 目录

### 查看系统状态

**点击"状态"标签，可查看：**

1. **系统统计**
   - 总任务数
   - 运行中任务
   - 已完成任务
   - 存储使用

2. **系统配置**
   - LLM 提供商
   - API Key 状态
   - 服务端口
   - 功能开关

3. **数据源状态**
   - 各数据源启用状态
   - 健康检查结果
   - 响应时间

4. **最近查询**
   - 最近 10 条查询记录
   - 查询状态
   - 查询时间

---

## 功能详解

### 1. FDA 药品查询

**数据来源：** FDA Open API

**查询内容：**
- 品牌名（Brand Name）
- 通用名（Generic Name）
- 生产企业（Manufacturer）
- 申请号（Application Number）
- 剂型（Dosage Form）
- PK 参数（药代动力学）
- 生物利用度（Bioavailability）
- 不良反应（Adverse Reactions）

**示例药品：**
- metformin（二甲双胍）
- empagliflozin（恩格列净）
- atorvastatin（阿托伐他汀）

### 2. FDA BE 指南

**数据来源：** FDA PSG (Product-Specific Guidance)

**查询内容：**
- BE 研究类型
- PSG 文档链接
- 研究要求说明

### 3. EMA 欧洲药品

**数据来源：** EMA EPAR (European Public Assessment Reports)

**查询内容：**
- 产品信息
- 公开评估报告
- 说明书摘要

### 4. PubMed 文献

**数据来源：** PubMed / NCBI E-utilities

**查询内容：**
- 相关文献列表
- 文献标题和摘要
- 文献数量统计

### 5. CDE 临床试验

**数据来源：** CDE 药物临床试验登记与信息公示平台

**查询内容：**
- 临床试验公示信息
- 试验状态和分期
- 申办者和主要研究者

**注意：** 需要 Playwright 浏览器自动化

### 6. AI 报告生成

**工作原理：**

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  查询数据    │ → │  LLM 整合   │ → │  Word 报告  │
│  (JSON)     │    │  (AI 分析)  │    │  (.docx)   │
└─────────────┘    └─────────────┘    └─────────────┘
```

**报告内容：**
1. 执行摘要
2. 药品基本信息
3. PK/PD 参数分析
4. BE 研究要求
5. 文献综述
6. 结论和建议

---

## 故障排查

### 问题 1：Python 版本过低

**症状：**
```
Python 3.10.0
需要 Python 3.11 或更高版本
```

**原因：**
项目使用了 Python 3.11+ 的特性

**解决：**
1. 卸载旧版本 Python
2. 从官网下载 Python 3.11+
3. 安装时勾选 "Add Python to PATH"
4. 重新打开终端验证

---

### 问题 2：Node.js 未安装

**症状：**
```
Node.js 未安装
请访问 https://nodejs.org/ 下载安装 Node.js 18+
```

**解决：**
1. 访问 https://nodejs.org/
2. 下载 LTS 版本
3. 运行安装程序
4. 重新打开终端

---

### 问题 3：依赖安装失败

**症状：**
```
依赖安装失败: Command '['pip', 'install', ...]' returned non-zero exit status 1
```

**可能原因：**
- 网络问题
- pip 版本过旧
- 权限不足

**解决：**
```bash
# 1. 升级 pip
python -m pip install --upgrade pip

# 2. 更换镜像源（国内用户）
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 手动安装依赖
pip install -r requirements.txt

# 4. 安装 Playwright 浏览器
playwright install chromium

# 5. 安装前端依赖
cd pharmaintel-ui
pnpm install
```

---

### 问题 4：端口被占用

**症状：**
```
Address already in use
OSError: [Errno 98] Address already in use
```

**原因：**
端口 18765 已被其他程序占用

**解决：**

**方案 A：查找并关闭占用程序**
```powershell
# Windows
netstat -ano | findstr :18765
taskkill /PID <进程ID> /F

# Mac/Linux
lsof -i :18765
kill -9 <进程ID>
```

**方案 B：修改端口**
```ini
# 编辑 .env.local
PORT=18766
```

---

### 问题 5：API Key 无效

**症状：**
- LLM 状态显示"失败"或"跳过"
- 报告没有 AI 整合内容
- 控制台显示 API 错误

**排查步骤：**

1. **检查配置文件**
   ```bash
   cat .env.local
   # 确认 MINIMAX_API_KEY 或 OPENAI_API_KEY 已设置
   ```

2. **验证 API Key**
   ```bash
   # Minimax 测试
   curl -X POST https://api.minimaxi.chat/v1/text/chatcompletion_v2 \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer $MINIMAX_API_KEY" \
     -d '{"model":"abab6.5-chat","messages":[{"role":"user","content":"Hello"}]}'
   ```

3. **检查网络**
   - 确认能访问 api.minimaxi.com 或 api.openai.com
   - 部分网络需要代理

4. **检查余额**
   - 登录对应平台查看余额
   - 确保有足够额度

---

### 问题 6：前端无法连接后端

**症状：**
- 页面显示"服务器未连接"
- 查询按钮点击无反应
- 浏览器控制台显示网络错误

**排查步骤：**

1. **检查后端是否运行**
   ```bash
   curl http://localhost:18765/health
   # 应该返回 {"status": "ok"}
   ```

2. **检查前端配置**
   ```bash
   cat pharmaintel-ui/.env.development
   # 确认 VITE_API_URL=http://localhost:18765
   ```

3. **检查防火墙**
   - Windows 防火墙可能拦截
   - 尝试关闭防火墙测试

4. **检查跨域**
   - 后端已配置 CORS
   - 如使用代理，检查代理配置

---

### 问题 7：Playwright 浏览器错误

**症状：**
```
Error: Executable doesn't exist at ...\chromium.exe
```

**解决：**
```bash
# 重新安装浏览器
playwright install chromium

# 或安装所有浏览器
playwright install
```

---

### 问题 8：内存不足

**症状：**
```
MemoryError
JavaScript heap out of memory
```

**解决：**

**增加虚拟内存（Windows）：**
1. 右键"此电脑" → 属性 → 高级系统设置
2. 性能 → 设置 → 高级 → 虚拟内存
3. 增加页面文件大小

**减少并发（代码修改）：**
```python
# server.py
EXECUTOR = ThreadPoolExecutor(max_workers=1)  # 改为 1
```

---

## 高级配置

### 1. 使用 Docker 部署

**前提：** 已安装 Docker Desktop

```bash
# 1. 配置环境变量
cp .env .env.local
# 编辑 .env.local 填入 API Key

# 2. 构建并启动
docker-compose up -d --build

# 3. 查看日志
docker-compose logs -f

# 4. 停止服务
docker-compose down
```

### 2. 局域网访问

**场景：** 希望局域网内其他设备也能访问

**配置：**
```ini
# .env.local
HOST=0.0.0.0
```

**访问：**
```
本机：http://localhost:18765
其他设备：http://<你的IP>:18765
```

**查找本机 IP：**
```powershell
# Windows
ipconfig

# Mac/Linux
ifconfig
# 或
ip addr
```

### 3. 使用 Nginx 反向代理

**场景：** 使用域名访问、HTTPS、多服务共存

**nginx.conf：**
```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    location / {
        proxy_pass http://127.0.0.1:5173;
        proxy_set_header Host $host;
    }
    
    location /api {
        proxy_pass http://127.0.0.1:18765;
        proxy_set_header Host $host;
    }
}
```

### 4. 配置 HTTPS

**使用 Let's Encrypt：**

```bash
# 安装 Certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书
sudo certbot --nginx -d your-domain.com

# 自动续期
sudo certbot renew --dry-run
```

### 5. 数据库备份

**手动备份：**
```bash
# 备份数据库
cp data/pharmaintel.db backup/pharmaintel_$(date +%Y%m%d).db

# 备份报告
tar -czf backup/reports_$(date +%Y%m%d).tar.gz output/
```

**自动备份（Linux Cron）：**
```bash
# 编辑 crontab
crontab -e

# 每天凌晨 3 点备份
0 3 * * * cp /path/to/PharmaIntel/data/pharmaintel.db /path/to/backup/pharmaintel_$(date +\%Y\%m\%d).db
```

---

## 性能优化

### 1. 启用缓存

系统已内置缓存机制，查询结果会自动缓存。

**缓存位置：** `cache/`

**清理缓存：**
```bash
rm -rf cache/*
```

### 2. 限制并发

如系统资源有限，可减少并发数：

```python
# server.py
EXECUTOR = ThreadPoolExecutor(max_workers=2)  # 默认 3
```

### 3. 使用更快的 DNS

**Windows：**
```powershell
# 设置 DNS
netsh interface ip set dns "以太网" static 8.8.8.8
netsh interface ip add dns "以太网" 8.8.4.4 index=2
```

**Mac/Linux：**
```bash
# 编辑 /etc/resolv.conf
nameserver 8.8.8.8
nameserver 8.8.4.4
```

---

## 安全建议

### 1. 保护 API Key

- 不要将 `.env.local` 提交到 Git
- 定期更换 API Key
- 使用环境变量而非硬编码

### 2. 限制访问

```ini
# 仅本地访问
HOST=127.0.0.1

# 如需局域网访问，建议添加身份验证
```

### 3. 定期更新

```bash
# 更新依赖
pip install -r requirements.txt --upgrade
cd pharmaintel-ui && pnpm update

# 更新系统
# Windows: Windows Update
# Mac: 系统偏好设置 → 软件更新
# Linux: sudo apt update && sudo apt upgrade
```

---

## 获取帮助

### 文档资源

1. **API 文档：** http://localhost:18765/docs
2. **项目文档：** `docs/` 目录
3. **本指南：** `LOCAL_DEPLOY_DETAILED.md`

### 社区支持

如有问题，可以：
1. 查看故障排查章节
2. 检查日志输出
3. 提交 Issue 到项目仓库

---

## 更新日志

### v1.0.0 (2024-01-15)
- ✅ 一键启动脚本
- ✅ 可视化状态监控
- ✅ 本地部署支持
- ✅ 详细使用文档

---

**祝您使用愉快！** 🎉
