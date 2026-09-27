# PharmaIntel 本地部署指南

> 最简单的部署方式，适合个人本地使用

## 快速开始（3 步）

### 第 1 步：准备环境

**需要安装：**
- Python 3.11+ （必须）
- Node.js 18+ （必须）

**检查是否已安装：**
```bash
python --version    # 应该显示 3.11 或更高
node --version      # 应该显示 18 或更高
```

**如果未安装：**
- Python: https://www.python.org/downloads/
- Node.js: https://nodejs.org/

---

### 第 2 步：获取 API Key

PharmaIntel 需要 LLM API Key 来生成报告。

**推荐：Minimax（国内可用）**
1. 访问 https://www.minimaxi.com/
2. 注册账号并登录
3. 进入开发者中心 → 创建应用
4. 复制 API Key

**备选：OpenAI**
1. 访问 https://platform.openai.com/
2. 注册并登录
3. 进入 API Keys 页面
4. 创建新的 API Key

---

### 第 3 步：一键启动

```bash
# 1. 进入项目目录
cd PharmaIntel

# 2. 运行一键启动脚本
python start.py
```

**首次运行会：**
1. 检查环境依赖
2. 引导你输入 API Key
3. 自动安装缺失的依赖
4. 启动前后端服务
5. 自动打开浏览器

**访问地址：**
- 前端界面：http://localhost:5173
- 后端 API：http://localhost:18765
- API 文档：http://localhost:18765/docs

---

## 使用说明

### 查询药品

1. 在首页输入药品英文通用名（如 `metformin`）
2. 点击"🚀 查询"按钮
3. 等待查询完成（约 30-60 秒）
4. 查看结果并下载 Word 报告

### 查看系统状态

点击顶部导航栏的"状态"标签，可以查看：
- 系统统计（任务数、存储使用）
- 数据源健康状态
- 最近查询记录
- 系统配置信息

### 示例药品

系统内置了一些示例药品，点击即可快速查询：
- **metformin**（二甲双胍）
- **empagliflozin**（恩格列净）
- **atorvastatin**（阿托伐他汀）
- 等等...

---

## 常用命令

```bash
# 一键启动（推荐）
python start.py

# 仅启动后端
python server.py

# 仅启动前端（需要另一个终端）
cd pharmaintel-ui
pnpm dev

# 运行测试
python -m pytest tests/unit/ -v
```

---

## 配置说明

### 配置文件位置

首次运行后会生成 `.env.local` 文件，位于项目根目录。

### 修改配置

编辑 `.env.local` 文件：

```ini
# LLM API 配置
LLM_PROVIDER=minimax
MINIMAX_API_KEY=your-api-key-here

# 功能开关
ENABLE_CDE=true        # CDE 临床试验查询
ENABLE_PUBMED=true     # PubMed 文献查询
ENABLE_ICH_M13A=false  # ICH M13A（需要额外配置）
ENABLE_NMPA=false      # NMPA（数据质量较差）
```

### 配置生效

修改配置后，需要重启服务：
1. 按 `Ctrl+C` 停止当前服务
2. 重新运行 `python start.py`

---

## 故障排查

### 问题 1：Python 版本过低

**症状：**
```
Python 3.10.0
需要 Python 3.11 或更高版本
```

**解决：**
1. 从 https://www.python.org/downloads/ 下载 Python 3.11+
2. 安装时勾选 "Add Python to PATH"
3. 重新打开终端，运行 `python start.py`

---

### 问题 2：Node.js 未安装

**症状：**
```
Node.js 未安装
请访问 https://nodejs.org/ 下载安装 Node.js 18+
```

**解决：**
1. 访问 https://nodejs.org/
2. 下载 LTS 版本（长期支持版）
3. 安装后重新打开终端

---

### 问题 3：依赖安装失败

**症状：**
```
依赖安装失败: ...
```

**解决：**
```bash
# 手动安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium

# 安装前端依赖
cd pharmaintel-ui
pnpm install
```

---

### 问题 4：端口被占用

**症状：**
```
Address already in use
```

**解决：**
```bash
# 查找占用端口的进程（Windows）
netstat -ano | findstr :18765

# 或修改端口，编辑 .env.local
PORT=18766
```

---

### 问题 5：API Key 无效

**症状：**
- 查询时 LLM 状态显示"失败"或"跳过"
- 生成的报告没有 AI 整合内容

**解决：**
1. 检查 `.env.local` 文件中的 API Key 是否正确
2. 确认 API Key 是否有效（可在对应平台测试）
3. 检查网络连接（部分 API 需要翻墙）

---

### 问题 6：前端无法连接后端

**症状：**
- 页面显示"服务器未连接"
- 查询按钮点击无反应

**解决：**
1. 确认后端服务已启动（`python server.py`）
2. 检查防火墙设置
3. 检查 `pharmaintel-ui/.env.development` 中的 `VITE_API_URL` 是否正确

---

## 数据存储

### 数据位置

所有数据都存储在本地：

```
PharmaIntel/
├── data/              # 数据库和缓存
│   └── pharmaintel.db # SQLite 数据库
├── output/            # 生成的报告
│   └── *.docx         # Word 报告文件
└── cache/             # 查询缓存
```

### 备份数据

如需备份，直接复制上述目录即可。

### 清理数据

```bash
# 删除所有报告
rm -rf output/*

# 删除缓存
rm -rf cache/*

# 删除数据库（会丢失历史记录）
rm data/pharmaintel.db
```

---

## 高级配置

### 使用 Docker 部署

如果你熟悉 Docker，可以使用 Docker 一键部署：

```bash
# 1. 配置环境变量
cp .env .env.local
# 编辑 .env.local 填入 API Key

# 2. 启动 Docker
docker-compose up -d

# 3. 访问 http://localhost
```

### 局域网访问

默认情况下，服务只能在本地访问。如需局域网内其他设备访问：

1. 编辑 `.env.local`：
```ini
HOST=0.0.0.0
```

2. 重启服务

3. 在其他设备上访问 `http://<你的IP>:18765`

---

## 常见问题（FAQ）

### Q: 支持哪些药品？

A: 支持所有在 FDA、EMA 等数据库中有记录的药品。英文通用名（INN）查询效果最佳。

### Q: 查询需要多长时间？

A: 通常 30-60 秒，取决于网络状况和数据源响应速度。

### Q: 生成的报告可以商用吗？

A: 报告中的数据来自公开数据库，但仅供参考，不构成医疗建议。商用前请咨询专业人士。

### Q: 如何更新到最新版本？

A: 
```bash
# 拉取最新代码
git pull

# 更新依赖
pip install -r requirements.txt
cd pharmaintel-ui && pnpm install

# 重启服务
python start.py
```

### Q: 可以离线使用吗？

A: 不可以。查询需要连接 FDA、EMA 等在线数据库。

### Q: 数据安全吗？

A: 所有数据都存储在本地，不会上传到第三方服务器（除查询时的 API 调用外）。

---

## 获取帮助

如有问题，可以：

1. 查看 API 文档：http://localhost:18765/docs
2. 检查日志输出
3. 提交 Issue 到项目仓库

---

## 许可证

本项目仅供学习和研究使用。
