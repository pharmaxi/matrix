"""
routes/query.py — 药品查询与任务管理端点

从 server.py 拆分的查询相关路由：
  - POST /query              提交药品查询任务
  - GET  /tasks/{task_id}     查询任务状态
  - GET  /tasks/{task_id}/report 下载报告
  - GET  /tasks               列出所有任务
  - GET  /tasks/recent        最近任务
  - POST /query/advanced      高级查询（含剂型规格）
  - POST /query/batch         批量查询
  - GET  /api/validate        参数验证
  - GET  /api/dosage-forms    剂型选项
  - GET  /api/specifications 规格选项
  - GET  /api/form-config    表单配置

路由数量：12个
原始位置：server.py L1182-L1675
"""

import os
import uuid
import time
import logging
import concurrent.futures

from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

from validation import (
    sanitize_input,
    validate_drug_name,
    validate_dosage_form,
    validate_specification,
)
from drug_form_spec import (
    get_dosage_form_options,
    get_specification_options,
    generate_genui_form_config,
)
from metrics import record_task_created, update_active_tasks

from exceptions import (
    PharmaError,
    DataSourceError,
    ValidationError,
    handle_exception,
    make_error_response,
)

router = APIRouter()


class QueryRequest(BaseModel):
    drug_name: str = Field(..., min_length=1, max_length=200, description="药品通用名（INN）")
    dosage_form: Optional[str] = Field(None, max_length=100, description="剂型")
    specification: Optional[str] = Field(None, max_length=100, description="规格")
    selected_datasources: Optional[List[str]] = Field(None, description="选中的数据源ID列表")

    @field_validator('drug_name', mode='before')
    @classmethod
    def validate_drug_name_length(cls, v):
        if v and len(v) > 200:
            raise ValueError(f'药品名称过长（{len(v)} 字符），最大允许 200 字符')
        return v

    @field_validator('dosage_form', 'specification', mode='before')
    @classmethod
    def validate_optional_fields(cls, v):
        if v and len(v) > 100:
            raise ValueError(f'参数值过长（{len(v)} 字符），最大允许 100 字符')
        return v


class TaskResponse(BaseModel):
    task_id: str
    status: str
    message: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None


class AdvancedQueryRequest(BaseModel):
    queries: List[QueryRequest] = Field(..., min_items=1, max_items=10, description="批量查询列表")


# 导入全局变量（从server.py共享）
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import config

# 延迟导入避免循环依赖
_tasks = None
_executor = None

def _get_globals():
    global _tasks, _executor
    if _tasks is None:
        from task_queue_persistent import PersistentTaskQueue
        _tasks = PersistentTaskQueue("data/tasks.db", ttl_days=7)
    if _executor is None:
        from concurrent.futures import ThreadPoolExecutor
        _executor = ThreadPoolExecutor(max_workers=10)
    return _tasks, _executor


logger = logging.getLogger(__name__)

PIPELINE_MAX_TIMEOUT = int(os.environ.get("PIPELINE_MAX_TIMEOUT", "180"))


def run_pipeline_sync(drug_name: str, task_id: str, selected_datasources: List[str] = None, max_timeout: int = PIPELINE_MAX_TIMEOUT, dosage_form: str = "", specification: str = "") -> dict:
    """同步执行查询pipeline（在线程池中运行），带全局超时控制

    Args:
        drug_name: 药品名称
        task_id: 任务ID
        selected_datasources: 选中的数据源ID列表（可选，None表示全部）
        max_timeout: 全局超时时间（秒），默认180秒（3分钟）
    """
    import asyncio
    from main import run_query_pipeline
    import concurrent.futures

    logger.info(f"[Pipeline] 🚀 开始执行: task={task_id}, drug={drug_name}, timeout={max_timeout}s, sources={selected_datasources}")

    async def _run_with_timeout():
        """在超时限制内执行pipeline，超时返回部分结果"""
        loop = asyncio.get_event_loop()
        pipeline_coro = run_query_pipeline(
            drug_name, task_id=task_id, selected_sources=selected_datasources,
            dosage_form=dosage_form, specification=specification,
        )
        try:
            result = await asyncio.wait_for(pipeline_coro, timeout=max_timeout)
            return result, False
        except asyncio.TimeoutError:
            logger.warning(
                "[TIMEOUT] Pipeline 超时 (%ds): drug=%s, task=%s",
                max_timeout, drug_name, task_id,
            )
            return None, True
        except PharmaError as e:
            logger.error("[PIPELINE_ERROR] Pipeline PharmaError: drug=%s, code=%s, msg=%s", drug_name, e.code, e.message)
            raise
        except Exception as e:
            logger.error("[PIPELINE_ERROR] Pipeline 异常: drug=%s, error=%s", drug_name, e)
            raise DataSourceError(
                source_id="pipeline",
                message=f"Pipeline执行异常: {e}",
                original_error=e,
                retryable=False,
            )

    try:
        result, timed_out = asyncio.run(_run_with_timeout())

        logger.info(
            f"[Pipeline] ✅ 执行完成: task={task_id}, timed_out={timed_out}, "
            f"result_type={type(result).__name__}, "
            f"result_keys={list(result.keys()) if isinstance(result, dict) else 'N/A'}"
        )

        tasks_store, _ = _get_globals()

        if task_id not in tasks_store:
            logger.error(f"[Pipeline] ❌ Task {task_id} 不存在于任务队列中！可能已被清理或过期")
            return {}

        if timed_out:
            partial_result = result or {}
            partial_result["_timeout"] = True
            partial_result["_timeout_seconds"] = max_timeout

            completed_sources = [k for k, v in partial_result.items()
                                 if isinstance(v, dict) and v.get("status") in ("success", "not_found")]
            failed_sources = [k for k, v in partial_result.items()
                              if isinstance(v, dict) and v.get("status") == "error"]
            pending_sources = [k for k, v in partial_result.items()
                               if k.startswith("_") or (isinstance(v, dict) and v.get("status") not in ("success", "not_found", "error"))]

            logger.warning(
                "[TIMEOUT_SUMMARY] task=%s | 已完成=%d | 失败=%d | 未完成(被截断)=%d | total_timeout=%ds",
                task_id, len(completed_sources), len(failed_sources), len(pending_sources), max_timeout,
            )
            if pending_sources:
                logger.info("[TIMEOUT_PENDING] 未完成数据源: %s", pending_sources)

            warning_msg = (
                f"查询部分完成（{len(completed_sources)}/{len(partial_result) - 2} 个数据源），"
                f"因超过 {max_timeout}秒 全局超时限制而提前返回"
            )

            try:
                tasks_store.update(
                    task_id,
                    status="DONE",
                    message=warning_msg,
                    result=partial_result,
                )
                logger.info(f"[Pipeline] ✅ 超时任务状态更新成功: task={task_id}")
                from metrics import record_task_completed
                record_task_completed()
            except Exception as update_err:
                logger.error(f"[Pipeline] ❌ 超时任务状态更新失败: task={task_id}, error={type(update_err).__name__}: {update_err}", exc_info=True)
                tasks_store.update(task_id, status="DONE", message=warning_msg)
            return partial_result

        logger.info(f"[Pipeline] 📝 准备更新任务状态为 DONE: task={task_id}")
        logger.debug(f"[Pipeline] result 预览 (前500字符): {str(result)[:500]}")

        if task_id in tasks_store:
            try:
                tasks_store.update(task_id, status="DONE", message="查询完成", result=result)
                logger.info(f"[Pipeline] ✅✅✅ 任务状态更新成功: task={task_id}")
                from metrics import record_task_completed
                record_task_completed()
            except Exception as update_err:
                logger.error(f"[Pipeline] ❌ 任务状态更新失败（带result）: task={task_id}, error={type(update_err).__name__}: {update_err}", exc_info=True)
                logger.warning(f"[Pipeline] ⚠️ 尝试不带 result 更新状态...")
                try:
                    tasks_store.update(task_id, status="DONE", message=f"查询完成（结果序列化失败: {update_err}）")
                    logger.info(f"[Pipeline] ✅ 任务状态更新成功（无result）: task={task_id}")
                except Exception as e2:
                    logger.error(f"[Pipeline] ❌❌ 状态更新完全失败: task={task_id}, error={type(e2).__name__}: {e2}", exc_info=True)
                    tasks_store.update(task_id, status="ERROR", message=f"状态更新异常: {e2}")
        else:
            logger.error(f"[Pipeline] ❌ Task {task_id} 在二次检查时不存在！")
        return result

    except PharmaError as e:
        logger.error(f"[Pipeline] 💥 PharmaError: task={task_id}, drug={drug_name}, code={e.code}, msg={e.message}", exc_info=True)
        tasks_store, _ = _get_globals()
        if task_id in tasks_store:
            try:
                tasks_store.update(task_id, status="ERROR", message=f"查询出错 [{e.code}]: {e.message}")
            except Exception as update_err:
                logger.error(f"[Pipeline] ❌ 错误状态更新也失败: {type(update_err).__name__}: {update_err}", exc_info=True)
        import traceback
        traceback.print_exc()
        return {}
    except Exception as e:
        logger.error(f"[Pipeline] 💥 未捕获异常: task={task_id}, drug={drug_name}, error={type(e).__name__}: {e}", exc_info=True)
        tasks_store, _ = _get_globals()
        if task_id in tasks_store:
            try:
                wrapped_error = PharmaError(
                    code="PIPELINE_UNKNOWN_ERROR",
                    message=f"Pipeline未预期异常: {type(e).__name__}: {e}",
                    original_error=e,
                )
                tasks_store.update(task_id, status="ERROR", message=f"查询出错: {wrapped_error.message}")
            except Exception as update_err:
                logger.error(f"[Pipeline] ❌ 错误状态更新也失败: {type(update_err).__name__}: {update_err}", exc_info=True)
        import traceback
        traceback.print_exc()
        return {}


@router.post(
    "/query",
    response_model=TaskResponse,
    summary="提交药品查询任务",
    description="""
提交一个药品查询任务，系统将异步查询多个数据源并生成报告。

**请求参数：**
- `drug_name`: 药品通用名（INN），必填
- `dosage_form`: 剂型，可选
- `specification`: 规格，可选

**返回：**
- `task_id`: 任务 ID，用于后续查询状态
- `status`: 初始状态为 PENDING
""",
    responses={
        400: {"description": "参数错误", "model": ErrorResponse}
    }
)
async def query_drug(req: QueryRequest):
    tasks, _ = _get_globals()

    drug = sanitize_input(req.drug_name, getattr(config, 'MAX_QUERY_LENGTH', 200)).lower()
    if not drug:
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药名不能为空", "请提供有效的药品名称"),
        )

    selected_datasources = req.selected_datasources

    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {
        "status":   "PENDING",
        "message":  "任务已排队，等待执行",
        "drug_name": drug,
        "dosage_form": req.dosage_form or "",
        "specification": req.specification or "",
        "selected_datasources": selected_datasources,
        "result":   None,
        "created_at": time.time(),
    }

    record_task_created()
    update_active_tasks(
        sum(1 for t in tasks.values() if t["status"] in ("PENDING", "RUNNING")),
        "running"
    )

    _, executor = _get_globals()

    def _on_pipeline_complete(future: concurrent.futures.Future):
        """Pipeline 执行完成的回调函数（在线程池线程中运行）"""
        try:
            result = future.result()
            logger.info(f"[Query-Callback] ✅ Pipeline 完成: task={task_id}, result_type={type(result).__name__}")
        except PharmaError as e:
            logger.error(f"[Query-Callback] ❌ Pipeline PharmaError: task={task_id}, code={e.code}, msg={e.message}", exc_info=True)
            tasks_store, _ = _get_globals()
            if task_id in tasks_store:
                try:
                    tasks_store.update(task_id, status="ERROR", message=f"查询执行异常 [{e.code}]: {e.message}")
                    logger.info(f"[Query-Callback] 已标记任务为 ERROR: task={task_id}")
                except Exception as update_err:
                    logger.error(f"[Query-Callback] ❌ 状态更新也失败: {type(update_err).__name__}: {update_err}", exc_info=True)
        except Exception as e:
            logger.error(f"[Query-Callback] ❌ Pipeline 异常: task={task_id}, error={type(e).__name__}: {e}", exc_info=True)
            tasks_store, _ = _get_globals()
            if task_id in tasks_store:
                try:
                    wrapped_error = PharmaError(
                        code="CALLBACK_UNKNOWN_ERROR",
                        message=f"查询执行异常: {type(e).__name__}: {e}",
                        original_error=e,
                    )
                    tasks_store.update(task_id, status="ERROR", message=f"查询执行异常: {wrapped_error.message}")
                    logger.info(f"[Query-Callback] 已标记任务为 ERROR: task={task_id}")
                except Exception as update_err:
                    logger.error(f"[Query-Callback] ❌ 状态更新也失败: {type(update_err).__name__}: {update_err}", exc_info=True)

    future = executor.submit(
        run_pipeline_sync, drug, task_id, selected_datasources,
        dosage_form=req.dosage_form or "", specification=req.specification or "",
    )
    future.add_done_callback(_on_pipeline_complete)

    logger.info(f"[Query-Submit] ✅ 任务已提交到线程池: task={task_id}, drug={drug}, sources={selected_datasources}")

    return TaskResponse(
        task_id=task_id,
        status="PENDING",
        message=f"任务 {task_id} 已创建，药品 {drug}，请在 /tasks/{task_id} 查询结果"
    )


@router.get(
    "/tasks/{task_id}",
    summary="查询任务状态",
    responses={404: {"description": "任务不存在", "model": ErrorResponse}}
)
async def get_task(task_id: str):
    tasks, _ = _get_globals()
    if task_id not in tasks:
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", "任务不存在或已过期", "请检查任务ID是否正确，或使用 /tasks 查看所有任务"),
        )

    task = tasks[task_id]
    result = task.get("result")

    return {
        "task_id":    task_id,
        "status":     task["status"],
        "message":    task["message"],
        "drug_name":  task.get("drug_name"),
        "done":       result is not None,
        "sources_progress": task.get("sources_progress", []),
        **({"result": result} if result else {}),
    }


@router.get(
    "/tasks/{task_id}/report",
    summary="下载报告文件",
    responses={404: {"description": "任务或报告不存在", "model": ErrorResponse}}
)
async def download_report(task_id: str):
    tasks, _ = _get_globals()
    if task_id not in tasks:
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", "任务不存在", "请检查任务ID是否正确"),
        )

    result = tasks[task_id].get("result") or {}
    report_path = result.get("report_path")

    if not report_path or not os.path.exists(report_path):
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", "报告文件不存在", "请确认任务已完成且报告已生成"),
        )

    allowed_dir = os.path.realpath(str(Path(__file__).parent.parent / "output"))
    real_path = os.path.realpath(report_path)
    if not real_path.startswith(allowed_dir):
        logger.warning(f"路径遍历攻击嫌疑: task={task_id}, path={report_path}")
        return JSONResponse(
            status_code=403,
            content=make_error_response("auth_error", "报告文件路径无效", "请联系管理员"),
        )

    filename = os.path.basename(report_path)
    return FileResponse(
        report_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@router.get(
    "/tasks/{task_id}/download-llm",
    summary="下载 LLM 分析报告",
    responses={404: {"description": "任务或LLM报告不存在", "model": ErrorResponse}}
)
async def download_llm_report(task_id: str):
    tasks, _ = _get_globals()
    if task_id not in tasks:
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", "任务不存在", "请检查任务ID是否正确"),
        )

    result = tasks[task_id].get("result") or {}
    llm_report_path = result.get("llm_report_path")

    if not llm_report_path or not os.path.exists(llm_report_path):
        return JSONResponse(
            status_code=404,
            content=make_error_response("not_found", "LLM报告文件不存在", "确认任务已完成且LLM报告已生成"),
        )

    allowed_dir = os.path.realpath(str(Path(__file__).parent.parent / "output"))
    real_path = os.path.realpath(llm_report_path)
    if not real_path.startswith(allowed_dir):
        logger.warning(f"路径遍历攻击嫌疑: task={task_id}, path={llm_report_path}")
        return JSONResponse(
            status_code=403,
            content=make_error_response("auth_error", "报告文件路径无效", "请联系管理员"),
        )

    filename = os.path.basename(llm_report_path)
    return FileResponse(
        llm_report_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@router.get("/tasks", summary="列出所有任务")
async def list_tasks():
    tasks, _ = _get_globals()
    return {
        "count": len(tasks),
        "tasks": [
            {"task_id": k, "status": v["status"], "drug": v.get("drug_name")}
            for k, v in tasks.items()
        ]
    }


@router.get("/tasks/recent", summary="获取最近任务列表")
async def get_recent_tasks(limit: int = Query(20, ge=1, le=100)):
    tasks, _ = _get_globals()
    recent = []
    for task_id, task_data in tasks.items():
        recent.append({
            "task_id": task_id,
            "status": task_data.get("status"),
            "drug": task_data.get("drug_name"),
            "created_at": task_data.get("created_at"),
        })
    recent.sort(key=lambda x: x.get("created_at", 0), reverse=True)
    return recent[:limit]


@router.post(
    "/query/advanced",
    response_model=TaskResponse,
    summary="高级查询（含剂型规格）",
)
async def query_advanced(req: QueryRequest):
    tasks, _ = _get_globals()
    
    drug = sanitize_input(req.drug_name, getattr(config, 'MAX_QUERY_LENGTH', 200)).lower()
    dosage_form = req.dosage_form or ""
    specification = req.specification or ""
    
    if not drug:
        return JSONResponse(
            status_code=422,
            content=make_error_response("validation_error", "药名不能为空", "请提供有效的药品名称"),
        )

    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {
        "status": "PENDING",
        "message": "任务已排队",
        "drug_name": drug,
        "dosage_form": dosage_form,
        "specification": specification,
        "result": None,
        "created_at": time.time(),
    }

    record_task_created()
    _, executor = _get_globals()
    executor.submit(
        run_pipeline_sync, drug, task_id, req.selected_datasources,
        dosage_form=dosage_form, specification=specification,
    )

    return TaskResponse(
        task_id=task_id,
        status="PENDING",
        message=f"任务 {task_id} 已创建，药品：{drug}（{dosage_form}，{specification}）"
    )


@router.post("/query/batch", summary="批量查询")
async def query_batch(req: AdvancedQueryRequest):
    results = []
    for q in req.queries:
        try:
            task_resp = await query_drug(q)
            results.append(task_resp)
        except Exception as e:
            results.append(make_error_response("internal_error", "批量查询中某项失败", "请检查参数后重试"))
    return {"results": results}


@router.get("/api/validate", summary="验证查询参数")
async def validate_query_params(
    drug_name: str = Query(..., description="药品名"),
    dosage_form: str = Query("", description="剂型"),
    specification: str = Query("", description="规格"),
):
    errors = []
    warnings = []
    
    if not drug_name or not drug_name.strip():
        errors.append("药名不能为空")
    elif len(drug_name) > 200:
        errors.append(f"药名过长（{len(drug_name)}/200）")
    
    if dosage_form and len(dosage_form) > 50:
        warnings.append("剂型名称较长，可能影响匹配精度")
    
    if specification and len(specification) > 30:
        warnings.append("规格字符串较长，可能影响匹配精度")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "normalized": {
            "drug_name": drug_name.strip().lower() if drug_name else "",
            "dosage_form": dosage_form.strip(),
            "specification": specification.strip(),
        }
    }


@router.get("/api/dosage-forms", summary="获取可用剂型选项")
async def get_dosage_forms():
    return {"options": get_dosage_form_options()}


@router.get("/api/specifications", summary="获取规格选项")
async def get_specifications(dosage_form: str = Query("")):
    return {"options": get_specification_options(dosage_form)}


@router.get("/api/form-config", summary="获取表单配置")
async def get_form_config():
    return generate_genui_form_config()


@router.get("/api/datasources", summary="获取启用的数据源列表")
async def get_datasources():
    try:
        all_sources = config.DATASOURCES_CONFIG
        enabled = config.get_enabled_datasources()

        return {
            "datasources": [
                {
                    "id": next(
                        (k for k, v in all_sources.items() if v is ds),
                        ""
                    ),
                    "name": ds["name"],
                    "name_en": ds.get("name_en", ""),
                    "icon": ds.get("icon", ""),
                    "enabled": ds["enabled"],
                    "timeout": ds.get("timeout", 30),
                    "order": ds.get("order", 99),
                    "estimated_duration": ds.get("timeout", 30)
                }
                for ds in enabled
            ],
            "total": len(all_sources),
            "enabled_count": len(enabled)
        }
    except PharmaError as e:
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取数据源信息失败", "请稍后重试或检查数据源配置"),
        )
    except Exception as e:
        logger.error(f"[Datasources] 获取数据源信息失败: {type(e).__name__}: {e}")
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取数据源信息失败", "请稍后重试或检查数据源配置"),
        )
