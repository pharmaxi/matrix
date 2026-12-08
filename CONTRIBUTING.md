# 贡献指南

感谢你对 PharmaIntel 项目的贡献！本文档描述了代码贡献的流程和规范。

---

## 开发环境设置

```bash
git clone https://github.com/your-repo/PharmaIntel.git
cd PharmaIntel
python -m venv .venv
.venv\Scripts\Activate.ps1  # Windows
pip install -r requirements.txt
playwright install chromium
cp .env.example .env.local
```

---

## 分支策略

### 分支类型

| 分支 | 命名规则 | 生命周期 | 说明 |
|------|----------|----------|------|
| `main` | `main` | 永久 | 生产代码，仅通过 PR 合入 |
| `develop` | `develop` | 永久 | 开发集成分支 |
| `feature/*` | `feature/short-description` | 功能完成后删除 | 新功能开发 |
| `bugfix/*` | `bugfix/issue-description` | 修复完成后删除 | 缺陷修复 |
| `hotfix/*` | `hotfix/critical-fix` | 修复完成后删除 | 生产紧急修复 |
| `release/*` | `release/vX.Y.Z` | 发布完成后删除 | 发布准备 |

### 工作流

```
main ──────────────────────────────────────────●───●───●───
       \                                      /       /
develop ───●───●───●───●───●───●───●───●─────●──────●───
            \         /         /         \
feature/a    ●───●───●        /           \
feature/b              bugfix/c  ●───●────●
                                    \
hotfix/x  ●───●───●──────────────────────→ main
```

1. 从 `develop` 创建 `feature/*` 分支
2. 在 feature 分支上开发和测试
3. 提交 Pull Request 到 `develop`
4. Code Review 通过后合入
5. 发布时从 `develop` 创建 `release/*` 分支
6. 测试通过后合入 `main` 和 `develop`
7. 紧急修复从 `main` 创建 `hotfix/*` 分支

---

## 提交规范

使用 [Conventional Commits](https://www.conventionalcommits.org/) 格式：

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Type 类型

| Type | 说明 | 示例 |
|------|------|------|
| `feat` | 新功能 | `feat(sources): add WHO drug database integration` |
| `fix` | 缺陷修复 | `fix(api): resolve timeout in concurrent queries` |
| `docs` | 文档更新 | `docs(readme): update deployment instructions` |
| `style` | 代码格式 | `style(sources): apply black formatting` |
| `refactor` | 重构 | `refactor(pipeline): extract common LLM interface` |
| `perf` | 性能优化 | `perf(cache): implement LRU eviction strategy` |
| `test` | 测试 | `test(sources): add EMA integration tests` |
| `chore` | 构建/工具 | `chore(deps): upgrade playwright to 1.40` |

### Scope 范围

| Scope | 说明 |
|-------|------|
| `sources` | 数据源模块 |
| `api` | FastAPI 路由和服务 |
| `ui` | React 前端 |
| `pipeline` | LLM 处理管道 |
| `report` | 报告生成 |
| `config` | 配置管理 |
| `test` | 测试基础设施 |
| `deploy` | 部署相关 |
| `security` | 安全相关 |
| `deps` | 依赖管理 |

---

## 代码规范

### Python

- 遵循 PEP 8
- 使用 type hints
- 函数/类添加 docstring
- 单行不超过 120 字符
- 使用 `logging` 而非 `print`

### TypeScript / React

- 遵循 ESLint + Prettier 配置
- 使用函数式组件 + Hooks
- Props 定义 TypeScript 接口

### 通用

- 不提交调试代码
- 不提交敏感信息（API Key、密码等）
- 不提交大型数据文件

---

## Pull Request 流程

1. **创建 PR**: 标题遵循提交规范格式
2. **描述变更**: 说明改了什么、为什么改、怎么测试
3. **关联 Issue**: `Closes #123` 或 `Relates to #456`
4. **自检清单**:
   - [ ] 代码通过 lint 检查
   - [ ] 新功能有对应测试
   - [ ] 文档已更新（如需要）
   - [ ] 无安全漏洞引入
5. **Code Review**: 至少一人审核通过
6. **CI 通过**: 所有自动化检查通过
7. **合入**: Squash merge 到目标分支

---

## 版本发布流程

1. 更新 `VERSION` 文件
2. 从 `develop` 创建 `release/vX.Y.Z` 分支
3. 运行完整测试套件
4. 更新 CHANGELOG
5. 合入 `main` 并打 tag `vX.Y.Z`
6. 合回 `develop`
7. 构建并部署

---

*最后更新：2026-05-09*
