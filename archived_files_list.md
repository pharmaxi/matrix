# PharmaIntel 项目文件归档清单

> **归档时间**: 2026-04-02 20:12:00  
> **操作类型**: Task 1 - 文件归档（Archive）  
> **总归档文件数**: 246 个文件/目录  
> **释放空间**: 19.22 MB  

---

## 归档目录结构

```
archive/
├── logs/          # 日志文件 (4个, 0.02 MB)
├── debug/         # 调试脚本 (2个, 0.04 MB)
├── scripts/       # 废弃脚本 (8个, 0.03 MB)
├── temp_data/     # 临时数据文件 (17个, 0.18 MB)
└── outputs/       # 历史输出报告 (215个, 18.95 MB)
```

---

## 1. 日志文件归档 (archive/logs/) - 4 个文件

| 原始路径 | 归档路径 | 归档原因 |
|---------|---------|---------|
| `logs/pharmaintel.log` | `archive/logs/pharmaintel.log` | 应用运行日志 |
| `logs/pharmaintel_error.log` | `archive/logs/pharmaintel_error.log` | 应用错误日志 |
| `debug.log` | `archive/logs/debug.log` | 根目录调试日志 |
| `main_run.log` | `archive/logs/main_run.log` | 主程序运行日志 |

**小计**: 4 个文件，0.02 MB

---

## 2. 调试脚本归档 (archive/debug/) - 2 个文件

| 原始路径 | 归档路径 | 归档原因 |
|---------|---------|---------|
| `debug_yaozh.py` | `archive/debug/debug_yaozh.py` | 药智网数据调试脚本 |
| `test_edge(1).py` | `archive/debug/test_edge(1).py` | 边缘测试调试脚本 |

**小计**: 2 个文件，0.04 MB

---

## 3. 废弃测试/报告生成脚本归档 (archive/scripts/) - 8 个文件

| 原始路径 | 归档路径 | 归档原因 |
|---------|---------|---------|
| `generate_cde_report.py` | `archive/scripts/generate_cde_report.py` | CDE报告一次性生成脚本 |
| `generate_melatonin_report.py` | `archive/scripts/generate_melatonin_report.py` | 褪黑素专项报告生成脚本 |
| `test_melatonin_full.py` | `archive/scripts/test_melatonin_full.py` | 褪黑素全流程测试脚本 |
| `test_onebyone.py` | `archive/scripts/test_onebyone.py` | 逐个药品测试脚本 |
| `test_cde_lhm.py` | `archive/scripts/test_cde_lhm.py` | CDE LHM 测试脚本 |
| `test_cde_markdown.py` | `archive/scripts/test_cde_markdown.py` | CDE Markdown 输出测试 |
| `test_combination_drug.py` | `archive/scripts/test_combination_drug.py` | 复方药测试脚本 |
| `test_quality_scorer.py` | `archive/scripts/test_quality_scorer.py` | 质量评分器测试 |

**小计**: 8 个文件，0.03 MB

---

## 4. 临时 Excel 数据文件归档 (archive/temp_data/) - 17 个文件

| 文件名 | 说明 |
|-------|------|
| CDE_瑞舒伐他汀_20260328_0929.xlsx | 瑞舒伐他汀 CDE 导出 |
| CDE_瑞舒伐他汀_20260328_0936.xlsx | 瑞舒伐他汀 CDE 导出 |
| CDE_瑞舒伐他汀_20260328_0954.xlsx | 瑞舒伐他汀 CDE 导出 |
| CDE_罗红霉素片_20260329_221027.xlsx | 罗红霉素片 CDE 导出 |
| CDE_罗红霉素片_20260329_221045.xlsx | 罗红霉素片 CDE 导出 |
| CDE_罗红霉素片_20260329_221129.xlsx | 罗红霉素片 CDE 导出 |
| CDE_罗红霉素片_20260329_221316.xlsx | 罗红霉素片 CDE 导出 |
| CDE_罗红霉素片_20260329_221728.xlsx | 罗红霉素片 CDE 导出 |
| CDE_罗红霉素片_20260329_222843.xlsx | 罗红霉素片 CDE 导出 |
| CDE_褪黑素颗粒_20260329_003114.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_163045.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_163106.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_221133.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_221414.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_222247.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_褪黑素颗粒_20260329_222449.xlsx | 褪黑素颗粒 CDE 导出 |
| CDE_阿司匹林_20260329_165232.xlsx | 阿司匹林 CDE 导出 |

**小计**: 17 个文件，0.18 MB

---

## 5. 历史输出报告归档 (archive/outputs/) - 41 个目录 + 散落文件

### 5.1 按日期归档的旧报告目录（早于 2026-03-31）

| 目录名 | 日期 | 说明 |
|-------|------|------|
| dapagliflozin_20260328_102853 | 03-28 | 达格列净旧报告 |
| dapagliflozin_20260328_103109 | 03-28 | 达格列净旧报告 |
| dapagliflozin_20260328_124213 | 03-28 | 达格列净旧报告 |
| dapagliflozin_20260328_124251 | 03-28 | 达格列净旧报告 |
| dapagliflozin_20260330_083846 | 03-30 | 达格列净旧报告 |
| nifedipine_20260328_214608 | 03-28 | 硝苯地平旧报告 |
| nifedipine_20260330_083831 | 03-30 | 硝苯地平旧报告 |
| rosuvastatin_20260328_005131 | 03-28 | 瑞舒伐他汀旧报告 |
| rosuvastatin_20260328_005843 | 03-28 | 瑞舒伐他汀旧报告 |
| rosuvastatin_20260328_094330 | 03-28 | 瑞舒伐他汀旧报告 |
| rosuvastatin_20260328_094332 | 03-28 | 瑞舒伐他汀旧报告 |
| rosuvastatin_20260328_094334 | 03-28 | 瑞舒伐他汀旧报告 |
| rosuvastatin_20260328_094336 | 03-28 | 瑞舒伐他汀旧报告 |
| 奥司他韦_20260330_084608 | 03-30 | 奥司他韦旧报告 |
| 奥司他韦_20260330_090235 | 03-30 | 奥司他韦旧报告 |
| 奥司他韦_20260330_094047 | 03-30 | 奥司他韦旧报告 |
| 奥司他韦_20260330_094412 | 03-30 | 奥司他韦旧报告 |
| 奥司他韦_20260330_095220 | 03-30 | 奥司他韦旧报告 |
| 奥司他韦_20260330_095829 | 03-30 | 奥司他韦旧报告 |
| 奥氮平片_20260329_234802 | 03-29 | 奥氮平片旧报告 |
| 格列齐特缓释片_20260329_232856 | 03-29 | 格列齐特缓释片旧报告 |
| 罗红霉素片_20260329_221728 | 03-29 | 罗红霉素片旧报告 |
| 罗红霉素片_20260329_222843 | 03-29 | 罗红霉素片旧报告 |
| 美洛加巴林口崩片_20260329_233702 | 03-29 | 美洛加巴林口崩片旧报告 |
| 褪黑素颗粒_20260329_230142 | 03-29 | 褪黑素颗粒旧报告 |
| 褪黑素颗粒_20260329_232037 | 03-29 | 褪黑素颗粒旧报告 |
| 达格列净片_20260329_230158 | 03-29 | 达格列净片旧报告 |
| 达格列净片_20260329_231828 | 03-29 | 达格列净片旧报告 |

### 5.2 特殊目录归档

| 目录名 | 说明 |
|-------|------|
| code_review_20260330 | 代码审查结果 |
| melatonin_test | 褪黑素专项测试输出 |
| review | 项目阶段评审报告 |
| roi-analysis | ROI 分析报告集 |
| single_source_tests | 单源测试历史记录 |

### 5.3 散落文件归档

| 文件名 | 说明 |
|-------|------|
| edge_test_screenshot.png | 边缘测试截图 |
| edge_verification.png | 边缘验证截图 |
| performance_test_final_report.json | 性能测试最终报告 |
| performance_test_report.json | 性能测试报告 |
| pre_deployment_report.json | 预部署检查报告 |
| test_report.json | 测试汇总报告 |
| HIGH_ROI_IMPROVEMENT_REPORT.md | 高ROI改进分析报告 |
| PharmaIntel_High_ROI_Professional.pptx | ROI 专业演示文稿 |

**小计**: 215 个文件，18.95 MB

---

## 6. 缓存清理记录

### __pycache__ 清理 (24 个目录)

清理位置：
- 根目录 `/__pycache__/`
- `parser/__pycache__/`
- `quality_pipeline/__pycache__/`
- `reports/__pycache__/`
- `routes/__pycache__/`
- `sources/__pycache__/`
- `sources_data/__pycache__/`
- `tests/__pycache__/`
- `tests/api/__pycache__/`
- `tests/data_quality/__pycache__/`
- `tests/e2e/__pycache__/`
- `tests/integration/__pycache__/`
- `tests/integration/comprehensive_e2e/__pycache__/`
- `tests/integration/comprehensive_e2e/domains/__pycache__/`
- `tests/integration/comprehensive_e2e/reporters/__pycache__/`
- `tests/integration/comprehensive_e2e/validators/__pycache__/`
- `tests/integration/real_e2e/__pycache__/`
- `tests/legacy/__pycache__/`
- `tests/performance/__pycache__/`
- `tests/quality_assessment/__pycache__/`
- `tests/security/__pycache__/`
- `tests/sources/__pycache__/`
- `tests/unit/__pycache__/`
- `tests/workflow_bottleneck/__pycache__/`

### .pytest_cache 清理 (1 个目录)

- `.pytest_cache/` — pytest 运行时缓存

---

## 保留内容说明

以下内容保留在原位，未进行归档：

| 类别 | 保留原因 |
|-----|---------|
| output/ 中 2026-03-31 ~ 2026-04-02 的报告 | 最近3天生成的有效报告 |
| FINAL_E2E_DELIVERABLES_20260402_* | 最新端到端交付物 |
| real_test_results_20260402_* | 最新真实测试结果 |
| test_results_20260402_* | 最新单元测试结果 |
| comprehensive_e2e_20260402_* | 最新综合 E2E 测试 |
| sources/, routes/, parser/, reports/ | 核心业务模块代码 |
| config.py, .env* | 配置文件 |
| main.py, server.py, app.py | 主入口文件 |
| cache/, data/ | 运行时必要数据 |
| docs/ | 项目文档 |
| pharmaintel-ui/ | 前端 UI 工程 |

---

## 统计汇总

| 分类 | 文件数 | 大小 |
|-----|-------|------|
| 日志文件 (logs) | 4 | 0.02 MB |
| 调试脚本 (debug) | 2 | 0.04 MB |
| 废弃脚本 (scripts) | 8 | 0.03 MB |
| 临时数据 (temp_data) | 17 | 0.18 MB |
| 历史报告 (outputs) | 215 | 18.95 MB |
| **合计** | **246** | **19.22 MB** |

---

## 注意事项与警告

1. **无错误或警告**: 所有归档操作均成功完成
2. **核心代码未受影响**: 未移动任何 sources/, routes/, parser/, reports/ 等核心模块
3. **配置文件完整**: 所有 .env*, config.py 等配置文件均保留在原位
4. **可恢复性**: 所有文件均通过 Move-Item 移动至 archive/ 目录，可随时恢复
5. **建议**: archive/ 目录应加入 .gitignore 以避免提交至版本库
