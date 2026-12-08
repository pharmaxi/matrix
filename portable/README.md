# Windows 本机便携入口

这是发行打包入口，复用现有 `server.app`、查询 worker、翻译审计和报告导出器。
发行包根目录含 `runtime/python.exe`、`runtime/site-packages/`、`program/`、
`program_manifest.json`、`browsers/`、`portable/`、四个 `.bat` 与使用说明。
本目录中的四个 `.bat` 在发行时复制到包根；不从仓库直接启动它们。

- `启动Matrix.bat`：校验源码清单，在当前解压目录 `data/workspace/<清单SHA256>/` 创建隔离运行区，启动随机端口的 `127.0.0.1` 服务并打开本机首页。
- `停止Matrix.bat`：只向持有本次实例 token 的 HTTP 服务请求优雅停止；不按 PID 杀其他进程。查询或模型请求未必取消，应等查询及导出完成后停止。
- `自检Matrix.bat`：核对程序字节、运行目录、独立配置、前端及 Python 文件存在。不是依赖导入、在线源、浏览器或专业/真人验收。
- `配置模型.bat`：创建并打开 `data/settings.json`。模型和翻译默认关闭、MODEL 和密钥默认空；使用者自行填写当前可用模型 ID、密钥并显式开启，保存后重启。只有所选提供方密钥进入子进程，不继承宿主应用密钥。

显式端口可执行 `runtime\python.exe -I -X utf8 -B portable\launcher.py start --port 端口`。
不指定时直接绑定随机空闲端口，使用状态文件保存真实端口。
所有控制请求禁用 HTTP 代理和重定向。入口只允许准确的 loopback Host/Origin，
拒绝跨站浏览器访问和非本机地址。既有下载签名、CSRF 与候选证据状态规则继续生效。

公开示例为 `portable/examples/SYNTHETIC_candidate_dossier.json`。首页按钮经原
`/api/reports/generate` 和状态/下载 API 生成证据包；示例不代表真实临床证据。
默认本机资料库为空，不带历史报告、证据库、个人记忆或账号。

`data/` 保存查询、报告、模型设置、运行日志和私有签名，不能混入分发包。
发给同事只使用原始发行 ZIP；不要重新压缩已经使用过的目录。
