"""
routes/health.py — 健康检查与监控端点

从 server.py 拆分的健康检查相关路由：
  - GET /              根路径
  - GET /health       基础健康检查
  - GET /health/detailed 详细健康检查
  - GET /health/ready  就绪探针（K8s）
  - GET /health/live   存活探针（K8s）
  - GET /health/sources 数据源健康检查
  - GET /health/dashboard 数据源健康监控 Dashboard
  - GET /health/dashboard/{source_id} 单数据源健康详情
  - GET /health/dashboard/{source_id}/trend 数据源健康趋势
  - GET /quality/score 数据质量评分摘要
  - GET /quality/score/{source_id} 单数据源质量评分
  - GET /quality/score/{source_id}/history 单数据源评分历史
  - GET /metrics       Prometheus 指标
  - GET /api/metrics/summary 监控摘要

路由数量：14个
"""

import time
import asyncio
import logging
from typing import Optional
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from health_check import (
    quick_health_check,
    detailed_health_check,
    readiness_check,
    liveness_check,
    get_health_checker,
)
from metrics import get_metrics_response, get_metrics_summary
from exceptions import make_error_response
from source_health_monitor import get_source_health_monitor
from quality_scorer import get_quality_scorer

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", include_in_schema=False)
async def root():
    from pathlib import Path
    dist_dir = Path(__file__).parent.parent / "pharmaintel-ui" / "dist"
    if dist_dir.exists():
        return {"message": "PharmaIntel API 运行中", "docs": "/docs"}
    return {"message": "PharmaIntel API 运行中，请访问 /docs 查看接口"}


@router.get(
    "/health",
    summary="健康检查",
    description="""
检查 API 服务是否正常运行。

**使用场景：**
- 监控系统健康状态
- 负载均衡器健康检查
- 服务启动验证

**返回：**
- status: 服务状态 (ok)
- version: 服务版本
- uptime: 运行时间（秒）
""",
)
async def health():
    return await quick_health_check()


@router.get(
    "/health/detailed",
    summary="详细健康检查",
    description="""
获取详细的系统健康检查报告。

**检查项目：**
- 数据库连接状态
- 缓存服务状态
- 外部 API 连接（FDA、EMA、PubMed）
- LLM API 可用性
- Redis 连接（如配置）
- 磁盘空间
- 内存使用
""",
)
async def health_detailed(
    include_external: bool = Query(True, description="是否包含外部 API 检查"),
    include_system: bool = Query(True, description="是否包含系统资源检查"),
):
    try:
        return await detailed_health_check(include_external, include_system)
    except Exception as e:
        logger.error(f"详细健康检查失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "详细健康检查执行失败", "请稍后重试或使用 /health 端点进行基础检查"),
        )


@router.get(
    "/health/ready",
    summary="就绪探针",
    description="Kubernetes 就绪探针端点。",
)
async def health_ready():
    result = await readiness_check()
    if not result.get("ready"):
        from fastapi.responses import JSONResponse
        return JSONResponse(content=result, status_code=503)
    return result


@router.get(
    "/health/live",
    summary="存活探针",
    description="Kubernetes 存活探针端点。",
)
async def health_live():
    return await liveness_check()


@router.get(
    "/health/sources",
    summary="数据源健康检查",
    description="检查各数据源的连接状态。",
)
async def health_sources():
    try:
        checker = get_health_checker()
        checks = await asyncio.gather(
            checker.check_fda_api(),
            checker.check_ema_website(),
            checker.check_pubmed_api(),
            checker.check_llm_api(),
        )
        return {
            "checked_at": time.time(),
            "sources": [c.to_dict() for c in checks],
            "summary": {
                "total": len(checks),
                "healthy": sum(1 for c in checks if c.status.value == "healthy"),
                "degraded": sum(1 for c in checks if c.status.value == "degraded"),
                "unhealthy": sum(1 for c in checks if c.status.value == "unhealthy"),
            }
        }
    except Exception as e:
        logger.error(f"数据源健康检查失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "数据源健康检查执行失败", "请稍后重试或检查数据源配置"),
        )


@router.get("/metrics", include_in_schema=False)
async def metrics_endpoint():
    try:
        from fastapi.responses import Response
        content, content_type = get_metrics_response()
        return Response(content=content, media_type=content_type)
    except Exception as e:
        logger.error(f"获取指标数据失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取监控指标失败", "请稍后重试"),
        )


@router.get(
    "/api/metrics/summary",
    summary="获取监控指标摘要",
    description="获取 Prometheus 监控指标的摘要信息。",
)
async def metrics_summary():
    try:
        return get_metrics_summary()
    except Exception as e:
        logger.error(f"获取监控摘要失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取监控摘要失败", "请稍后重试"),
        )


@router.get(
    "/health/dashboard",
    summary="数据源健康监控 Dashboard",
    description="""
获取所有数据源的健康监控 Dashboard 数据。

**返回数据：**
- overall_health_score: 整体健康评分 (0-100)
- active_sources: 活跃数据源数量
- healthy/degraded/unhealthy_count: 各状态数量
- sources: 每个数据源的详细健康摘要

**数据来源：**
- 基于历史查询记录的滚动健康评分
- 成功率、响应时间、质量评分综合计算
""",
)
async def health_dashboard():
    try:
        monitor = get_source_health_monitor()
        return monitor.get_dashboard_data()
    except Exception as e:
        logger.error(f"健康 Dashboard 获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "健康 Dashboard 获取失败", "请稍后重试"),
        )


@router.get(
    "/health/dashboard/{source_id}",
    summary="单数据源健康详情",
    description="""
获取指定数据源的健康监控详情，包括历史查询记录。

**路径参数：**
- source_id: 数据源标识符（如 fda_drugs, ema, pmda 等）

**查询参数：**
- limit: 返回记录数量（默认 50）
- since: 起始时间戳（Unix timestamp）
""",
)
async def health_dashboard_source(
    source_id: str,
    limit: int = Query(50, description="返回记录数量", ge=1, le=500),
    since: Optional[float] = Query(None, description="起始时间戳"),
):
    try:
        monitor = get_source_health_monitor()
        return monitor.get_source_history(source_id, limit=limit, since=since)
    except Exception as e:
        logger.error(f"数据源健康详情获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", f"数据源 {source_id} 健康详情获取失败", "请稍后重试"),
        )


@router.get(
    "/health/dashboard/{source_id}/trend",
    summary="数据源健康趋势",
    description="""
获取指定数据源的健康趋势数据，按时间分桶聚合。

**路径参数：**
- source_id: 数据源标识符

**查询参数：**
- buckets: 时间分桶数量（默认 12）
""",
)
async def health_dashboard_trend(
    source_id: str,
    buckets: int = Query(12, description="时间分桶数量", ge=1, le=48),
):
    try:
        monitor = get_source_health_monitor()
        return monitor.get_trend_data(source_id, buckets=buckets)
    except Exception as e:
        logger.error(f"数据源健康趋势获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", f"数据源 {source_id} 健康趋势获取失败", "请稍后重试"),
        )


@router.get(
    "/quality/score",
    summary="数据质量评分摘要",
    description="""
获取所有数据源的质量评分摘要。

**返回数据：**
- 每个数据源的最新评分、平均评分
- 评分维度：完整性、准确性、一致性、时效性
- 评分历史统计
""",
)
async def quality_score_summary():
    try:
        scorer = get_quality_scorer()
        return scorer.get_score_summary()
    except Exception as e:
        logger.error(f"质量评分摘要获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "质量评分摘要获取失败", "请稍后重试"),
        )


@router.get(
    "/quality/score/{source_id}",
    summary="单数据源质量评分",
    description="""
获取指定数据源的最新质量评分详情。

**路径参数：**
- source_id: 数据源标识符

**返回：** 评分详情，包含各维度得分和主要问题列表
""",
)
async def quality_score_source(source_id: str):
    try:
        scorer = get_quality_scorer()
        history = scorer.get_score_history(source_id, limit=1)
        if not history:
            return {"source_id": source_id, "message": "暂无评分记录"}
        return history[0]
    except Exception as e:
        logger.error(f"数据源质量评分获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", f"数据源 {source_id} 质量评分获取失败", "请稍后重试"),
        )


@router.get(
    "/quality/score/{source_id}/history",
    summary="单数据源评分历史",
    description="""
获取指定数据源的质量评分历史记录。

**路径参数：**
- source_id: 数据源标识符

**查询参数：**
- limit: 返回记录数量（默认 20）
""",
)
async def quality_score_history(
    source_id: str,
    limit: int = Query(20, description="返回记录数量", ge=1, le=100),
):
    try:
        scorer = get_quality_scorer()
        return {
            "source_id": source_id,
            "records": scorer.get_score_history(source_id, limit=limit),
        }
    except Exception as e:
        logger.error(f"数据源评分历史获取失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", f"数据源 {source_id} 评分历史获取失败", "请稍后重试"),
        )
