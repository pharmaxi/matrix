# 文献库员工操作说明

适用：首批只读查阅候选。资料库原件与目录登记不等于现行有效或项目适用。

## 1. 从哪里开始

打开[员工入口](../START_HERE.md)，进入[可读分类目录](../reference_data/browse/README.md)。不要从 `main` 的旧README或满是哈希名的 `files/` 文件夹开始；本次候选位于独立开发分支。访问私有仓库仍需获授权的GitHub账号。

- 按业务：使用原有十类业务主题；一份文献可出现在多个主题中，原件不重复存储。
- 按原目录：保留 `original_relative_path` 对应的原文件夹分组。
- 按地区：按目录登记的发布地区浏览，不把发布地区当项目适用结论。
- 全文件记录：每页最多50条。网页 Ctrl+F 只查当前页，不能据此称为查全。

点击题名 → 检查记录卡 → 打开原件。题名、原文件名和文件ID共同识别一份记录；同名不同版本不得只看文件名。

## 2. 查 M10 的示例

在业务主题“生物分析与临床检验”中查 M10，区分正式主文、Q&A、FAQ和译文。EMA正式英文主文的记录ID为 `ICH046-F007`，原名为 `M10_EMA_MAIN.pdf`；FDA主文为 `ICH046-F008`。这只是目录定位示例，使用时仍须核实版本及目标地区条件。

需要公式或具体条款时回看相关原件。M10问答 `ICH046-F005` 的公式图片缺口仍未关闭，不能把“文字能检索”当公式已经完整提取。

## 3. 如何检索

| 想查什么 | 方法 | 范围与限制 |
|---|---|---|
| 中文题名、文件ID、原文件名 | 已配置的 `/library` 页面选择“目录与原名” | 元数据匹配，不读取全文 |
| 原来放在哪个文件夹 | 可读目录的“按原目录”；或用原路径关键词查询 | 不显示不合法的绝对机器路径 |
| PDF里的具体词句 | 选择“已提取正文”并输入关键词 | 先由维护人员建索引；PDF标物理页码 |
| Word里的具体词句 | 同一正文入口 | 使用正文块/表格位置，不编造固定页码 |
| 某个文件的历史版本与来源 | 查看目录记录卡及原始发布来源 | 目录中已有状态仅作登记，不自动更新现行性 |

正文模式不执行主题、语言、地区、类别筛选，相应控件会禁用。结果有下一页时继续翻页。多个关键词须同时匹配，不等于同义词/语义检索。

GitHub的 **Go to file** 用于路径或文件名，不是PDF全文查询；代码搜索也不能保证搜索非默认分支、大型JSON或二进制正文。官方限制见 [GitHub Code Search](https://docs.github.com/en/search-github/github-code-search/about-github-code-search)。

## 4. 出现问题怎么办

| 看到的情况 | 正确处理 |
|---|---|
| 404或无访问权限 | 核对账号权限及候选入口；不要把仓库公开 |
| 目录查询未命中 | 缩短关键词、清除筛选、查看原目录；不等于没有收录 |
| `not_indexed` | 本机未建立索引；请维护人员处理，不是零命中 |
| `stale_index` | 索引与内容/派生文字不符；需重建 |
| 公式图片未提取 | 打开原件，交专业人员核对；不得自动补造公式 |
| 原件校验失败 | 停止使用该副本并报告文件ID、版本和错误；不要修改哈希绕过检查 |

## 5. 给维护人员的隔离运行方法

仅在获准的独立副本中执行；不得复用或改动正在运行的本地医药工作流。

```bash
python -m pip install -r requirements-reference.txt
python -m reference_library verify
python -m reference_library search "M10_EMA_MAIN.pdf"
python -m reference_library search "M10" --topic 07
python -m reference_library index
python -m reference_library search "incurred sample reanalysis" --fulltext --limit 5
python -m reference_library serve --port 18766
```

本机服务地址是 `http://127.0.0.1:18766/library`。不要把监听地址改成公网地址；团队共享部署另行做权限与安全验收。

生成/检查GitHub可读导航：

```bash
python scripts/build_reference_navigation.py
python scripts/build_reference_navigation.py --check
```

脚本仅重建 `reference_data/browse/` 派生导航；读取并核对目录与原件，不修改 `catalog.json` 或 `files/`。原目录内有未纳管文件时拒绝覆盖。导航不是另一套权威文献数据库。

## 6. 查到资料之后如何使用

记录文件ID、题名、版本、原始来源、真实页码/段落及用途。GitHub分享应优先使用固定提交链接；页面的分支链接会随维护变化。关键设计、安全性、统计、生物分析或申报主张需专业复核，AI再次检查不等于独立人工批准。
