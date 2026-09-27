# PharmaIntel 部署检查清单

本文档提供 PharmaIntel 应用部署前的完整检查清单，确保系统在生产环境中稳定运行。

---

## 1. 环境配置检查清单

### 1.1 运行环境

| 检查项 | 要求 | 检查方法 | 状态 |
|--------|------|----------|------|
| Python 版本 | >= 3.11 | `python --version` | ☐ |
| Node.js 版本 | >= 18 | `node --version` | ☐ |
| npm 版本 | >= 9 | `npm --version` | ☐ |
| 操作系统 | Linux/Windows/macOS | `uname -a` | ☐ |

### 1.2 Python 依赖

| 检查项 | 检查方法 | 状态 |
|--------|----------|------|
| requirements.txt 存在 | `ls requirements.txt` | ☐ |
| 所有依赖已安装 | `pip list` 对比 requirements.txt | ☐ |
| Playwright 浏览器已安装 | `playwright install` | ☐ |

### 1.3 Node.js 依赖

| 检查项 | 检查方法 | 状态 |
|--------|----------|------|
| package.json 存在 | `ls pharmaintel-ui/package.json` | ☐ |
| node_modules 已安装 | `ls pharmaintel-ui/node_modules` | ☐ |
| 前端构建成功 | `npm run build` | ☐ |

### 1.4 环境变量配置

| 变量名 | 必需 | 说明 | 状态 |
|--------|------|------|------|
| `MINIMAX_API_KEY` | 是* | Minimax LLM API 密钥 | ☐ |
| `OPENAI_API_KEY` | 是* | OpenAI API 密钥（备选） | ☐ |
| `ANTHROPIC_API_KEY` | 否 | Anthropic Claude API 密钥 | ☐ |
| `PUBMED_API_KEY` | 否 | PubMed API 密钥（可选，提高稳定性） | ☐ |
| `PORT` | 否 | 服务端口，默认 18765 | ☐ |
| `HOST` | 否 | 服务地址，默认 0.0.0.0 | ☐ |

> *至少配置一个 LLM API 密钥

### 1.5 环境变量配置步骤

```bash
# 1. 复制环境变量模板
cp .env .env.local

# 2. 编辑配置文件
nano .env.local

# 3. 填入 API 密钥
MINIMAX_API_KEY=your-actual-api-key-here

# 4. 验证配置
python -c "import config; print(config.MINIMAX_API_KEY[:10] + '...')"
```

---

## 2. 功能完整性检查清单

### 2.1 API 接口可用性

| 接口 | 方法 | 功能 | 测试方法 | 状态 |
|------|------|------|----------|------|
| `/health` | GET | 健康检查 | `curl http://localhost:18765/health` | ☐ |
| `/query` | POST | 提交查询 | 见下方测试脚本 | ☐ |
| `/tasks/{task_id}` | GET | 查询状态 | `curl http://localhost:18765/tasks/{id}` | ☐ |
| `/tasks/{task_id}/report` | GET | 下载报告 | 浏览器访问 | ☐ |
| `/api/dosage-forms` | GET | 剂型列表 | `curl http://localhost:18765/api/dosage-forms` | ☐ |
| `/api/specifications` | GET | 规格列表 | `curl http://localhost:18765/api/specifications?dosage_form=tablet` | ☐ |
| `/api/validate` | POST | 参数验证 | 见下方测试脚本 | ☐ |
| `/api/sources` | GET | 数据源状态 | `curl http://localhost:18765/api/sources` | ☐ |
| `/api/sources/check` | GET | 数据源健康检查 | `curl http://localhost:18765/api/sources/check` | ☐ |
| `/api/config` | GET | 配置信息 | `curl http://localhost:18765/api/config` | ☐ |
| `/api/stats` | GET | 统计信息 | `curl http://localhost:18765/api/stats` | ☐ |

### 2.2 前端页面检查

| 页面 | 路径 | 检查内容 | 状态 |
|------|------|----------|------|
| 主页 | `/` | 页面正常加载，无 JS 错误 | ☐ |
| 状态页 | `/status` | 显示系统状态 | ☐ |
| 深色模式 | - | 主题切换正常 | ☐ |
| 响应式布局 | - | 移动端适配正常 | ☐ |

### 2.3 数据源连接检查

| 数据源 | 功能 | 测试方法 | 状态 |
|--------|------|----------|------|
| FDA openFDA | 药品信息查询 | 查询 "metformin" | ☐ |
| FDA PSG | BE 指南查询 | 查询 "metformin" | ☐ |
| EMA | 欧洲药品信息 | 查询 "metformin" | ☐ |
| PubMed | 文献搜索 | 查询 "metformin" | ☐ |
| CDE 参比制剂 | 参比制剂目录 | 查询 "硝苯地平" | ☐ |
| CDE 临床试验 | 临床试验公示 | 查询 "硝苯地平" | ☐ |

### 2.4 报告生成检查

| 检查项 | 说明 | 状态 |
|--------|------|------|
| Word 报告生成 | 生成 .docx 文件 | ☐ |
| 报告内容完整 | 包含所有数据源信息 | ☐ |
| 原始资料打包 | 生成 sources.zip | ☐ |
| 报告下载正常 | 通过 API 下载 | ☐ |

---

## 3. 性能检查清单

### 3.1 API 响应时间

| 接口 | 目标响应时间 | 实际响应时间 | 状态 |
|------|--------------|--------------|------|
| `/health` | < 100ms | ___ ms | ☐ |
| `/api/dosage-forms` | < 500ms | ___ ms | ☐ |
| `/api/sources` | < 500ms | ___ ms | ☐ |
| 完整查询流程 | < 60s | ___ s | ☐ |

### 3.2 页面加载性能

| 页面 | 目标加载时间 | 实际加载时间 | 状态 |
|------|--------------|--------------|------|
| 首页首次加载 | < 3s | ___ s | ☐ |
| 首页二次加载 | < 1s | ___ s | ☐ |
| 结果页面渲染 | < 1s | ___ s | ☐ |

### 3.3 资源使用

| 指标 | 目标值 | 实际值 | 状态 |
|------|--------|--------|------|
| 内存使用 | < 1GB | ___ MB | ☐ |
| CPU 使用（空闲） | < 10% | ___ % | ☐ |
| CPU 使用（查询中） | < 80% | ___ % | ☐ |
| 磁盘空间（输出目录） | > 1GB 可用 | ___ GB | ☐ |

### 3.4 并发能力

| 测试场景 | 目标 | 实际结果 | 状态 |
|----------|------|----------|------|
| 5 个并发查询 | 全部成功 | ___ | ☐ |
| 10 个并发查询 | 全部成功 | ___ | ☐ |
| 20 个并发查询 | 90%+ 成功 | ___ | ☐ |

---

## 4. 安全检查清单

### 4.1 敏感信息保护

| 检查项 | 说明 | 状态 |
|--------|------|------|
| API Key 不在代码中硬编码 | 检查所有 .py 文件 | ☐ |
| API Key 通过环境变量配置 | 检查 .env.local | ☐ |
| .env.local 不在版本控制中 | 检查 .gitignore | ☐ |
| 日志不输出敏感信息 | 检查日志文件 | ☐ |

### 4.2 网络安全

| 检查项 | 说明 | 状态 |
|--------|------|------|
| CORS 配置正确 | 生产环境限制具体域名 | ☐ |
| HTTPS 启用（生产环境） | 使用反向代理或云服务 | ☐ |
| 端口访问限制 | 防火墙配置 | ☐ |

### 4.3 依赖安全

| 检查项 | 检查方法 | 状态 |
|--------|----------|------|
| Python 依赖无已知漏洞 | `pip-audit` 或 `safety check` | ☐ |
| Node.js 依赖无已知漏洞 | `npm audit` | ☐ |

### 4.4 安全检查命令

```bash
# Python 依赖安全检查
pip install pip-audit
pip-audit

# Node.js 依赖安全检查
cd pharmaintel-ui
npm audit

# 检查敏感信息泄露
grep -r "API_KEY.*=" --include="*.py" | grep -v "os.getenv"
grep -r "password" --include="*.py" | grep -v "# "
```

---

## 5. 文档检查清单

### 5.1 部署文档

| 文档 | 路径 | 检查内容 | 状态 |
|------|------|----------|------|
| 部署指南 | `docs/dePLOYMENT_ROADMAP.md` | 部署步骤完整 | ☐ |
| 本地部署 | `LOCAL_DEPLOY.md` | 本地运行说明 | ☐ |
| Docker 部署 | `Dockerfile`, `docker-compose.yml` | 容器化配置 | ☐ |

### 5.2 API 文档

| 文档 | 路径 | 检查内容 | 状态 |
|------|------|----------|------|
| API 文档 | `/docs` (FastAPI Swagger) | 接口文档可访问 | ☐ |
| API 指南 | `docs/api_guide.md` | API 使用说明 | ☐ |

### 5.3 用户文档

| 文档 | 路径 | 检查内容 | 状态 |
|------|------|----------|------|
| 用户手册 | `docs/PHARMAINTEL_USER_MANUAL.md` | 使用说明完整 | ☐ |
| 开发者手册 | `docs/DEVELOPER_MANUAL.md` | 开发指南完整 | ☐ |

### 5.4 运维文档

| 文档 | 检查内容 | 状态 |
|------|----------|------|
| 日志位置说明 | 日志文件路径和格式 | ☐ |
| 备份策略 | 数据库和配置备份 | ☐ |
| 监控配置 | 健康检查和告警 | ☐ |
| 故障恢复 | 常见问题和解决方案 | ☐ |

---

## 6. 部署前最终确认

### 6.1 预部署检查脚本

运行预部署检查脚本，确保所有检查通过：

```bash
python scripts/pre_deployment_check.py
```

### 6.2 测试套件运行

运行完整测试套件，确保所有测试通过：

```bash
python scripts/run_all_tests.py
```

### 6.3 最终确认清单

| 确认项 | 状态 |
|--------|------|
| 所有环境检查通过 | ☐ |
| 所有测试通过 | ☐ |
| API 接口正常 | ☐ |
| 前端页面正常 | ☐ |
| 数据源连接正常 | ☐ |
| 报告生成正常 | ☐ |
| 性能达标 | ☐ |
| 安全检查通过 | ☐ |
| 文档完整 | ☐ |
| 备份策略已配置 | ☐ |

---

## 7. 部署后验证

### 7.1 服务启动验证

```bash
# 启动后端服务
python server.py

# 验证服务运行
curl http://localhost:18765/health

# 验证前端可访问
# 浏览器访问 http://localhost:18765
```

### 7.2 功能冒烟测试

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

### 7.3 监控配置

| 监控项 | 配置方法 | 状态 |
|--------|----------|------|
| 健康检查端点 | `/health` | ☐ |
| 日志收集 | 配置日志输出 | ☐ |
| 错误告警 | 配置告警规则 | ☐ |

---

## 8. 回滚方案

### 8.1 版本回滚

```bash
# Git 回滚到上一个版本
git log --oneline -5
git checkout <previous-commit>

# 重新安装依赖
pip install -r requirements.txt
cd pharmaintel-ui && npm install && npm run build

# 重启服务
```

### 8.2 数据库回滚

```bash
# 备份数据库
cp data/pharmaintel.db data/pharmaintel.db.backup

# 恢复数据库
cp data/pharmaintel.db.backup data/pharmaintel.db
```

### 8.3 配置回滚

```bash
# 恢复环境变量
cp .env.local.backup .env.local

# 重启服务
```

---

## 9. 常见问题解答

### Q1: API Key 验证失败怎么办？

检查以下项：
1. API Key 是否正确配置在 `.env.local` 中
2. API Key 是否有效（未过期）
3. 网络是否能访问 API 服务

### Q2: 数据源连接超时怎么办？

检查以下项：
1. 网络连接是否正常
2. 是否需要配置代理
3. 目标服务是否可用

### Q3: 报告生成失败怎么办？

检查以下项：
1. LLM API Key 是否配置
2. 输出目录是否有写入权限
3. 磁盘空间是否充足

### Q4: 前端页面无法加载怎么办？

检查以下项：
1. 前端是否已构建 (`npm run build`)
2. 静态文件目录是否正确
3. 浏览器控制台是否有错误

---

**文档版本**: 1.0  
**最后更新**: 2026-03-31  
**维护者**: PharmaIntel Team
