# PharmaIntel 前端候选

服务个人药物调研工作流。完整范围、专业质量边界和当前待关闭事项先看仓库 `docs/MATRIX_WORKING_MEMORY.md`；构建成功不代表五地查全、中文专业审签或员工/Office验收完成。

## 可复现构建

使用 Node.js 24 系列与 `pnpm@11.25.0`。本轮 Windows 实测为 Node.js 24.19.0；Vite 6.4.1、Vitest 1.6.1 延用已有 npm 锁定版本，迁移为唯一的 `pnpm-lock.yaml`。不再维护第二份 npm 锁文件。

在本目录用已可用的 pnpm 运行：

```text
pnpm install --frozen-lockfile
pnpm lint
pnpm build:prod
pnpm test:coverage
```

若需独立副本安装，显式传入本副本内的**绝对** store/cache 路径。Windows PowerShell 示例：

```powershell
$frontendStore = Join-Path (Get-Location).Path '.pnpm-store'
$frontendCache = Join-Path (Get-Location).Path '.pnpm-cache'
pnpm install --frozen-lockfile --store-dir $frontendStore --cache-dir $frontendCache
```

`pnpm-workspace.yaml` 只允许本锁文件内 esbuild 0.21.5 和 0.25.12 的安装脚本；不要求交互式批准所有依赖。`build`、`build:prod`、`build:analyze` 和 `build:cdn` 不含 POSIX 专用环境变量赋值，Windows 与 Linux 使用同一命令。生产构建不注入开发源码定位属性或公开 source map；分析报告写入 `dist/stats.html`，不自动打开浏览器。CDN 资源地址通过 `.env.cdn.local` 的 `VITE_CDN_BASE_URL` 配置后运行 `pnpm build:cdn`。

## API 地址约定

`VITE_API_URL` 是后端 origin，例如 `https://backend.example.invalid`；空值使用同源路径。它在开发与生产中均生效，前端不再把生产后端强制设为用户浏览器所在机器的 localhost。现有调用含 `/api/datasources`，其他调用为 `/query`、`/tasks`、`/health`、`/library`，所以不能把 `/api` 配成 API base，否则会重复或错配路径。旧 `VITE_API_BASE_URL` 已停用。

开发代理覆盖以上根路径，默认目标仍为 `http://localhost:18765`。生产 Nginx 使用对应路径转发到 `backend:18765`，保留原路径。Vite preview 用于查看静态构建；需要实际后端连接时设置明确的 `VITE_API_URL`，不能把静态预览当完整联调。

`.env.example` 仅含公开前端配置；任何 `VITE_` 值会被编入浏览器文件，不能放模型密钥。Docker 使用 Node.js 24 和固定 pnpm，读取相同锁文件及脚本许可；`.dockerignore` 防止本机 node_modules、构建结果、cache和私有 dotenv 覆盖镜像构建材料。镜像构建/部署及访问放行分别记录，不能以本机 production build 代替。

## 报告契约边界

普通 App 仍走查询任务与 `/tasks/...` 下载。所选剂型按原名称传给查询，推荐规格使用原 `specZh`，自定义规格保留实际输入的数字和单位；未指定规格保持缺省，不自动补强度或换算。换药、换剂型与重置清理旧规格。自定义输入的 Enter 只确认该字段，查询快捷键读取当前条件。测试使用真实 App/DownloadPanel 组件并模拟传输，覆盖实际条件传递、表单阻断、提交/轮询、格式路径、失败和重试；不声明真实五地网络或模型调用已经通过。

`src/lib/controlledReports.ts` 提供独立的受控证据交接契约：药名、已有 evidence_bundle、docx/markdown/zip 与现有翻译审阅记录；显式禁用 LLM。每次提交先通过 `/api/csrf-token` 获取新令牌，带 `X-CSRF-Token` 提交，不缓存或复用；令牌获取失败或缺值时不发送报告证据。轮询使用 `/api/reports/status/{task_id}`，完整保留服务端返回的一次性签名下载链接。它不生成或提升医学证据，未接入普通 App 查询流程。

旧 `useReportDownload` 未在 App 使用，其旧 `task_id + word` 生成接口尚未迁移；不能将它描述成受控报告链已接入 UI。员工真实资料查阅、双语专业准确性、Windows/Office人工验收及受控发布继续按阶段台账关闭。
