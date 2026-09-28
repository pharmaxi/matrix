# 2026-09-28 候选版验证记录

基线：`aa60aaf3ffe8a9f788c9a3afe5138f02af40eb8f`。在与远端471文件blob SHA逐一一致的副本上修改。该记录仅证明下列实际完成检查，不证明线上系统、真实药品或翻译业务已全面验收。

## 结果

- 14个相关测试文件：**248通过、1跳过、6排除**（255项收集、249项执行选择）。
- 跳过：WeasyPrint实际PDF生成，测试环境无该依赖。已执行HTML内容与PDF失败处理测试，但没有最终PDF分页/字体验收。
- 排除：带`integration`标记的6项；没有据此声称联网端到端通过。
- 当前源码285个Python文件全部通过AST语法解析。
- `main`、`server`在隔离依赖环境导入成功；未启动对外服务。
- `git diff --check`通过。
- `drug-research-zh`通过官方技能创建工具的`quick_validate.py`结构校验（Windows以UTF-8模式执行）。
- 完成独立模拟前测，见[前测记录](TRANSLATION_SKILL_FORWARD_TEST_20260928.md)。

## 可复测命令

在已安装仓库及测试依赖的隔离Python环境中，在仓库根运行：

```text
python -X utf8 -m pytest tests/unit/test_chinese_report_integration.py tests/unit/test_translation_quality.py tests/unit/test_search_pipeline_contract.py tests/unit/test_source_evidence_regressions.py tests/unit/test_server_chinese_pipeline.py tests/sources/test_ich_m13a.py tests/sources/test_pubmed.py tests/sources/test_pmda.py tests/sources/test_dailymed.py tests/unit/test_llm_integration.py tests/unit/test_llm_client_pool.py tests/unit/test_report_generator.py tests/unit/test_report_renderer_html.py tests/unit/test_source_citation.py -q -m "not integration" --tb=short --timeout=15
```

本轮环境为Windows/Python 3.12.14，pytest 9.1.1，pytest-asyncio 1.4.0，pytest-httpx 0.36.2，pytest-timeout 2.4.0。依赖安装在本机工作目录外置隔离目录，未修改原项目环境、未安装浏览器二进制、未提交依赖目录或凭据。

## 测试性质

翻译器以注入的模拟响应测试：缺ID/重ID/多余ID、超时、非中文残留、数字变化、数字单位交换、复合单位变化、比较符号、超长片段、整字段回退、原始输入不变及完整双语附录。

查询使用HTTP模拟或真实函数AST隔离：配置分派、来源别名、参数传递、不能执行的筛选、查询失败与未检出区分、导航挤占有效链接、完整结构化摘要和分页覆盖。

报告与Web测试：空列/文末表格、原文快照SHA-256、完整Markdown、中文报告ZIP、路径字符、模型截断、缓存产品区分、Web当前任务数据、50000字符之后的内容、导出失败为ERROR以及PDF失败不以Word冒充。

AST隔离测试运行源码中的真实函数，并用替身替换数据库、HTTP、任务队列和模型；它们不是完整应用部署测试。生成Word进行了内容结构检查，没有对交付业务样稿作全部页面渲染。

未执行：真实模型英日医学译文独立审签、12来源真实药品检索验收、原始PDF/图表OCR全量验收、前端干净构建、部署和监管验证。[待关闭清单](RESEARCH_TRANSLATION_AUDIT_20260928.md)仍有效。
