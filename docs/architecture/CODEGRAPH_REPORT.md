# PharmaIntel CodeGraph 分析报告

> 生成时间：2026-06-22 00:44:34
> 项目根目录：`D:\agent\0.PharmaIntel`
> 分析工具：CodeGraph（Python AST + 前端正则解析）

## 图统计概览

| 指标 | 数值 |
|------|------|
| 节点总数 | 1992 |
| 边总数 | 382 |
| Python 节点数 | 1937 |
| 前端节点数 | 55 |
| 模块/组件节点数 | 158 |
| 平均入度 | 2.42 |
| 平均出度 | 2.42 |

## 入度 Top 10 模块

| 排名 | 模块 | 入度 | 语言 |
|------|------|------|------|
| 1 | `config.py` | 22 | python |
| 2 | `sources/base.py` | 17 | python |
| 3 | `http_client_pool.py` | 13 | python |
| 4 | `exceptions.py` | 11 | python |
| 5 | `sources/force_persist.py` | 11 | python |
| 6 | `src/lib/api.ts` | 11 | frontend |
| 7 | `logging_config.py` | 10 | python |
| 8 | `inn_rules.py` | 8 | python |
| 9 | `sources/http_retry.py` | 8 | python |
| 10 | `src/data/drugMappings.ts` | 8 | frontend |

## 出度 Top 10 模块

| 排名 | 模块 | 出度 | 语言 |
|------|------|------|------|
| 1 | `main.py` | 33 | python |
| 2 | `server.py` | 32 | python |
| 3 | `src/App.tsx` | 17 | frontend |
| 4 | `sources/__init__.py` | 12 | python |
| 5 | `routes/sources.py` | 10 | python |
| 6 | `sources/cde_pub.py` | 10 | python |
| 7 | `sources/llm_pipeline/__init__.py` | 9 | python |
| 8 | `sources/cde.py` | 8 | python |
| 9 | `sources/ema_mcp.py` | 8 | python |
| 10 | `sources/llm_pipeline/pipeline.py` | 8 | python |

## 疑似循环依赖

检测到 **2** 个循环依赖（最多展示 50 个）：

1. `sources/ema_mcp.py → sources/ema.py → sources/ema_mcp.py`
2. `inn_extended.py → inn_rules.py → inn_extended.py`

## 孤立节点

入度与出度均为 0 的模块/组件节点：

- `pk_terminology.py` (python)
- `reports/__init__.py` (python)
- `src/components/LazyLoad.tsx` (frontend)
- `src/components/SkeletonLoader.tsx` (frontend)
- `src/hooks/use-mobile.tsx` (frontend)
- `src/test/setup.ts` (frontend)
- `src/vite-env.d.ts` (frontend)

## 数据源模块耦合度对比

针对 `sources/` 目录下的数据源 `.py` 文件（排除基础设施文件）：

| 模块名 | 入度 | 出度 | 总度数 |
|--------|------|------|--------|
| `sources/ema.py` | 6 | 7 | 13 |
| `sources/cde.py` | 4 | 8 | 12 |
| `sources/cde_pub.py` | 2 | 10 | 12 |
| `sources/fda_drugs.py` | 6 | 6 | 12 |
| `sources/ema_mcp.py` | 2 | 8 | 10 |
| `sources/fda_guidance.py` | 3 | 7 | 10 |
| `sources/pmda.py` | 4 | 6 | 10 |
| `sources/ich_m13a.py` | 4 | 5 | 9 |
| `sources/pmda_drugfuture.py` | 2 | 7 | 9 |
| `sources/pubmed.py` | 4 | 5 | 9 |
| `sources/cde_reflisted.py` | 3 | 5 | 8 |
| `sources/dailymed.py` | 3 | 5 | 8 |
| `sources/nmpa.py` | 4 | 4 | 8 |
| `sources/fda_review.py` | 2 | 5 | 7 |
| `sources/cde_yzxpj.py` | 2 | 3 | 5 |

## 分析结论与建议

1. 高入度模块（被大量模块依赖）：`config.py`（入度 22）, `sources/base.py`（入度 17）, `http_client_pool.py`（入度 13）。这些模块是系统的核心枢纽，修改时需评估对依赖方的影响，建议为其编写充分的单元测试以防止回归。
2. 高出度模块（依赖大量其他模块）：`main.py`（出度 33）, `server.py`（出度 32）, `src/App.tsx`（出度 17）。这些模块耦合面较广，建议关注其稳定性与可维护性，必要时可拆分为更小的职责单元。
3. 检测到 2 个循环依赖，循环依赖会增加模块间的耦合度，建议通过依赖倒置、接口抽象或模块重构来打破循环。
4. 数据源模块中耦合度最高的是：`sources/ema.py`（总度数 13）, `sources/cde.py`（总度数 12）, `sources/cde_pub.py`（总度数 12），这些数据源模块承担了较多的依赖关系，是数据采集层的核心。
5. 存在 7 个孤立节点（入度和出度均为 0），可能是入口文件或尚未被集成的模块，建议确认其用途。
