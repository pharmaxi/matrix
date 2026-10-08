# Matrix Windows 本地交付说明

目标为 Windows 10/11（64位 x64）的个人本地运行，以及“程序＋使用说明＋公开示例”的同事交接。使用者解压后独立运行，默认关闭模型整合和专业翻译；本批交付不含历史调研资料、正式资料库、账号密钥或个人记忆。32位或 ARM 设备不在本批 x64 兼容核验范围。

包根提供 `启动Matrix.bat`、`停止Matrix.bat`、`自检Matrix.bat`、`配置模型.bat` 和 `使用说明.html`（同文在 `portable/README_使用说明.html`）。程序与内置 Python、依赖、前端分发，启动器只绑定本机回环地址。解压目录须可写，不在 ZIP 预览内运行；普通试用不需要管理员、Python、Node.js 或 Docker。

## 操作

1. 将完整 ZIP 解压到自己有写入权限的目录。
2. 运行 `自检Matrix.bat`，再运行 `启动Matrix.bat`。
3. 在本地启动页的“公开合成示例”点击“生成公开合成报告”，完成后点击“下载本次合成示例报告与证据包”。
4. 联网检索从原查询界面进入；完成后优先保存“完整数据包”。来源响应和字段完整不能当作查全或专业通过。
5. 等待查询和导出完成，再用 `停止Matrix.bat` 停止本包的 HTTP 服务。正在执行的查询或模型请求不保证随即取消；关闭浏览器不会停止服务。

示例 dossier 为 `portable/examples/SYNTHETIC_candidate_dossier.json`：1 个虚构来源、2 个完整双语选段、2 条候选陈述。所有审阅状态为 pending；没有人工身份、审签声明、私有本机路径或真实药品证据，五地与 PubMed 为 not_searched。示例直接经原 `compile_reviewed_dossier` 和 `assemble_application_evidence` 核验，保留 candidate→缺口投影，不晋级为 source_supported。日期为示例编写日期，不是实际检索截止。启动页构造请求并显式 `include_llm_report:false`、`format:zip`、`raw_data:{}`、`parsed_data:{}`，不新检索或调用模型。源仓库中附有重现脚本，发行包只需 dossier 与公开示例说明。

## 数据与交接

- `program/`、`runtime/` 为发布程序及运行时。
- `portable/examples/` 为公开合成材料。
- `data/` 为首次启动后创建的个人数据，包括运行副本、缓存、任务、报告、临时文件及日志。
- `data/workspace/<发布清单版本>/` 为该版本运行副本；不同解压目录相互独立。
- `data/launcher.log` 为启动日志，转交前须检查药名、文件名、路径等内容。
- `data/settings.json` 为个人模型配置，可能含明文 API 密钥，不转交。
- 浏览器下载的文件保存在其所选下载位置，不自动等同于包内数据目录。

给同事转发未运行过的原始发布 ZIP。不要打包自己的 `data/`、项目资料、历史报告、个人记忆或带密钥配置。备份时先停止应用，再单独保留自己的 `data/` 和下载结果；升级使用新的解压目录，不覆盖旧运行副本。

## 能力边界

默认无模型模式可做公开检索、原有结构化整理与候选导出；不承诺自动完成五地/PubMed查全、全文专业译审或医学证据审签。已有 dossier 路径机械复用原编译、组装和导出器，不调用模型。普通药名任务尚不自动产生专业审签通过的 dossier。

需要模型的使用者分别配置自己的获授权账号：先等任务结束并停止服务，运行 `配置模型.bat`；在生成的 `data/settings.json` 中选 `LLM_PROVIDER`（openai/minimax/anthropic），填写该提供方 `_API_KEY`、账号当前实际可用的 `_MODEL` ID 及适用的 HTTPS `_BASE_URL`；显式设置 `ENABLE_LLM:true`，需要原文模型中译才同时设 `ENABLE_TRANSLATION:true`；保存、自检并重新启动。模板中的模型名和密钥均为空；两开关均默认 false，专业翻译开关依赖 LLM 开关。配置只通过本机文件读取，不接受网页提交密钥；配置日志不应回显密钥。关闭开关后也需重启。

启用模型会将相关输入送往所选服务，可能产生该账号 API 费用。不要共享 API 密钥或上传未经允许的项目资料；不要把用过的 `data/` 发给同事。本批技术检查不使用真实密钥，也不证明付费服务已联通或模型输出通过专业验收。

DOCX生成无需 Microsoft Office；真实 Word 打开、字体、字段、引用、目录、打印和业务用途仍应在目标 Windows/Office 环境核验。PDF与OCR依赖各自路径及组件，不因DOCX成功而默认通过。技术检查或 AI 看图不代替另一实际使用者和专业人员验收。

详细用户说明由 `portable/README_使用说明.html` 复制到发布包根；最终发布清单、运行时来源、哈希、测试和限制记录由本批交付 QA 归档。
