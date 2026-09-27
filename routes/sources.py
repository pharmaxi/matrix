"""
routes/sources.py — 数据源直接查询与验证端点

从 server.py 拆分的数据源相关路由：
  - GET  /sources              数据源列表
  - GET  /sources/{name}       直接查询数据源
  - POST /sources/batch        批量查询数据源
  - GET  /api/sources/status   各数据源状态
  - GET  /api/drug/{name}      药品信息（快捷接口）
  - GET  /api/fda/{drug}       FDA数据查询
  - GET  /api/ema/{drug}       EMA数据查询
  - GET  /api/pubmed/{drug}    PubMed文献查询
  - GET  /api/cde/{drug}       CDE参比制剂查询
  - GET  /api/pmda/{drug}      PMDA数据查询
  - GET  /api/nmpa/{drug}      NMPA数据查询
  - GET  /api/ich/{drug}       ICH M13A指南查询
  - GET  /api/dailymed/{drug}  DailyMed标签查询

路由数量：13个
原始位置：server.py L2200-2500+
"""

import asyncio
import logging
import time
from typing import Optional, List

from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from exceptions import make_error_response

logger = logging.getLogger(__name__)

router = APIRouter()


class SourceInfo(BaseModel):
    name: str
    display_name: str
    description: str
    status: str


@router.get("/sources", summary="获取可用数据源列表")
async def list_sources():
    sources = [
        {"name": "fda_drugs", "display_name": "FDA Drugs", "description": "美国FDA药品数据库（openFDA API）"},
        {"name": "ema", "display_name": "EMA", "description": "欧洲药品管理局（EMA）"},
        {"name": "pubmed", "display_name": "PubMed", "description": "生物医学文献数据库"},
        {"name": "cde_reflisted", "display_name": "CDE参比制剂", "description": "中国仿制药参比制剂目录"},
        {"name": "ich_m13a", "display_name": "ICH M13A", "description": "ICH M13A BE指南"},
        {"name": "pmda", "display_name": "PMDA", "description": "日本PMDA药品数据库"},
        {"name": "nmpa", "display_name": "NMPA", "description": "中国国家药监局"},
        {"name": "dailymed", "display_name": "DailyMed", "description": "美国药品标签数据库"},
        {"name": "fda_review", "display_name": "FDA Review", "description": "FDA审评报告"},
        {"name": "fda_guidance", "display_name": "FDA Guidance", "description": "FDA BE研究指南"},
    ]
    return {"count": len(sources), "sources": sources}


@router.get(
    "/sources/{source_name}",
    summary="直接查询指定数据源",
)
async def query_source(source_name: str, drug_name: str = Query(...)):
    source_map = {
        "fda_drugs": ("sources.fda_drugs", "query"),
        "ema": ("sources.ema", "query"),
        "pubmed": ("sources.pubmed", "query"),
        "cde_reflisted": ("sources.cde_reflisted", "query"),
        "ich_m13a": ("sources.ich_m13a", "query"),
        "pmda": ("sources.pmda", "query"),
        "nmpa": ("sources.nmpa", "query"),
        "dailymed": ("sources.dailymed", "query"),
        "fda_review": ("sources.fda_review", "query"),
        "fda_guidance": ("sources.fda_guidance", "query"),
    }

    if source_name not in source_map:
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", f"未知数据源: {source_name}", f"可用数据源: {', '.join(sorted(source_map.keys()))}"),
        )

    if not drug_name or not drug_name.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称参数"),
        )

    module_path, func_name = source_map[source_name]
    try:
        import importlib
        module = importlib.import_module(module_path)
        query_func = getattr(module, func_name)

        start_time = time.time()
        result = await query_func(drug_name)
        elapsed = time.time() - start_time

        return {
            "source": source_name,
            "drug_name": drug_name,
            "result": result,
            "elapsed_seconds": round(elapsed, 2),
        }
    except Exception as e:
        logger.error(f"[SourceQuery] 数据源 {source_name} 查询失败: {type(e).__name__}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", f"数据源 {source_name} 查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.post("/sources/batch", summary="批量查询多个数据源")
async def batch_query_sources(
    drug_name: str = Query(...),
    sources: Optional[str] = Query(None, description="逗号分隔的数据源名称列表"),
):
    if not drug_name or not drug_name.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称参数"),
        )

    if not sources:
        selected = ["fda_drugs", "ema", "pubmed", "cde_reflisted"]
    else:
        selected = [s.strip() for s in sources.split(",")]

    tasks = []
    for src in selected:
        tasks.append(query_source(src, drug_name))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    successful = []
    errors = []
    for i, r in enumerate(results):
        if isinstance(r, Exception):
            errors.append({"source": selected[i], "error": "查询失败"})
        elif isinstance(r, JSONResponse):
            errors.append({"source": selected[i], "error": "查询失败"})
        else:
            successful.append(r)

    return {
        "drug_name": drug_name,
        "total_requested": len(selected),
        "successful": len(successful),
        "failed": len(errors),
        "results": successful,
        "errors": errors[:5],
    }


@router.get("/api/sources/status", summary="各数据源连接状态")
async def sources_status():
    try:
        from health_check import get_health_checker
        checker = get_health_checker()

        checks = await asyncio.gather(
            checker.check_fda_api(),
            checker.check_ema_website(),
            checker.check_pubmed_api(),
            checker.check_llm_api(),
            return_exceptions=True,
        )

        status_map = {
            "fda_drugs": checks[0] if not isinstance(checks[0], Exception) else None,
            "ema": checks[1] if not isinstance(checks[1], Exception) else None,
            "pubmed": checks[2] if not isinstance(checks[2], Exception) else None,
            "llm": checks[3] if not isinstance(checks[3], Exception) else None,
        }

        result = {}
        for name, check in status_map.items():
            if check:
                result[name] = check.to_dict()
            else:
                result[name] = {"status": "unknown", "message": "检查失败"}

        return result
    except Exception as e:
        logger.error(f"获取数据源状态失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取数据源状态失败", "请稍后重试"),
        )


@router.get("/api/drug/{drug_name}", summary="快捷药品查询")
async def quick_drug_info(drug_name: str):
    if not drug_name or not drug_name.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.cde_reflisted import _INN_TO_CHINESE

        inn_lower = drug_name.lower()
        chinese_name = _INN_TO_CHINESE.get(inn_lower, "")

        return {
            "query": drug_name,
            "chinese_name": chinese_name or None,
            "normalized": drug_name.strip().lower(),
            "has_chinese_mapping": bool(chinese_name),
        }
    except Exception as e:
        logger.error(f"[GET /api/drug/{drug_name}] 快捷药品查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "药品查询失败", "请稍后重试"),
        )


@router.get("/api/fda/{drug}", summary="FDA快速查询")
async def fda_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.fda_drugs import query as fda_query
        result = await fda_query(drug)
        return {"source": "fda_drugs", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/fda/{drug}] FDA查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "FDA数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/ema/{drug}", summary="EMA快速查询")
async def ema_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.ema import query as ema_query
        result = await ema_query(drug)
        return {"source": "ema", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/ema/{drug}] EMA查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "EMA数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/pubmed/{drug}", summary="PubMed快速查询")
async def pubmed_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.pubmed import query as pubmed_query
        result = await pubmed_query(drug)
        return {"source": "pubmed", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/pubmed/{drug}] PubMed查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "PubMed数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/cde/{drug}", summary="CDE参比制剂快速查询")
async def cde_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.cde_reflisted import query as cde_query
        result = await cde_query(drug)
        return {"source": "cde_reflisted", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/cde/{drug}] CDE查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "CDE数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/pmda/{drug}", summary="PMDA快速查询")
async def pmda_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.pmda import query as pmda_query
        result = await pmda_query(drug)
        return {"source": "pmda", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/pmda/{drug}] PMDA查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "PMDA数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/nmpa/{drug}", summary="NMPA快速查询")
async def nmpa_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.nmpa import query as nmpa_query
        result = await nmpa_query(drug)
        return {"source": "nmpa", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/nmpa/{drug}] NMPA查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "NMPA数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/ich/{drug}", summary="ICH M13A指南查询")
async def ich_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.ich_m13a import query as ich_query
        result = await ich_query(drug)
        return {"source": "ich_m13a", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/ich/{drug}] ICH查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "ICH数据查询失败", "请稍后重试或尝试其他数据源"),
        )


@router.get("/api/dailymed/{drug}", summary="DailyMed标签查询")
async def dailymed_quick_query(drug: str):
    if not drug or not drug.strip():
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药品名称不能为空", "请提供有效的药品名称"),
        )
    try:
        from sources.dailymed import query as dailymed_query
        result = await dailymed_query(drug)
        return {"source": "dailymed", "data": result}
    except Exception as e:
        logger.error(f"[GET /api/dailymed/{drug}] DailyMed查询失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "DailyMed数据查询失败", "请稍后重试或尝试其他数据源"),
        )
