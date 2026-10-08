# Matrix 员工查阅入口

> 首批只读查阅候选 · 2026-10-01。未合并主分支、未部署共享服务、未批准专业报告对外交付。

## 我只想找一份指导原则

**[进入可读资料目录：按业务分类、原文件夹或地区查找](reference_data/browse/README.md)**

目录显示文献题名、原文件名、文件编号和版本。先点题名进入记录卡，再点“打开原件”。原件仍以校验值存储，不需要自行重命名。

[第一次使用：操作说明](docs/EMPLOYEE_LIBRARY_GUIDE.md) · [版本与允许用途](docs/MATRIX_CANDIDATE_STATUS.md) · [员工试用记录](docs/EMPLOYEE_LIBRARY_PILOT.md)

## 已经有本机资料库界面

由维护人员在隔离的候选副本启动后，访问该电脑的 `http://127.0.0.1:18766/library`。这个地址不是共享服务，也不能直接用于同事的电脑。不要为试用而改动运行中的工作流。

2026-10-08候选增补：在维护人员明确配置独立候选包/索引后，可显式选择“候选原文与中文”，查看所选原文、候选译文及原件位置。配置/只读范围见[候选查阅说明](docs/MATRIX_CANDIDATE_USE.md)，最新范围见[S5 QA](docs/MATRIX_STAGE5_VALIDATION_20261008.md)。用户已选择由另一实际使用者执行独立任务；模板准备不等实际通过。

“目录与原名”支持题名、原文件名、原分类路径和编号；“已提取正文”只覆盖已建立索引的内容。索引未建立、过期、访问失败与未命中不是同一状态。

## 我负责维护或专业复核

维护先看[候选版本状态](docs/MATRIX_CANDIDATE_STATUS.md)，再看[资料库技术说明](docs/REFERENCE_LIBRARY.md)。专业使用前核对原件、版本、地区、相关条件及[提取缺口](docs/REFERENCE_LIBRARY_GAPS_20260930.md)。

新增指南的自动入库、项目适用性判断、报告批准、共享服务权限与部署均不在本次放行范围。

若“可读资料目录”尚未生成，查看本分支 **Employee library candidate checks** 的结果；失败不能称为完成。维护人员也可在隔离副本运行 `python scripts/build_reference_navigation.py`。不要使用旧导入脚本追加几份新文件。
