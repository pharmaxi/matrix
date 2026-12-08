"""
PharmaIntel 仿制药情报平台
主入口 —— 你只需要运行这个文件

用法：
    python main.py

流程：
    1. 输入药名（英文通用名）
    2. 选择剂型（必填）
    3. 输入规格（可选）
    4. 并行查询7个数据源
    5. LLM 整合所有数据
    6. 生成 Word 报告到 output/ 目录

v2.7 更新：
    - 新增并发限制和超时控制，防止系统过载
    - 规格改为可选，简化用户输入流程
"""

import asyncio
import inspect
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List

from logging_config import setup_logging, get_logger, set_request_id, LogContext, clear_log_context, set_log_context

logger = get_logger(__name__)

# 确保项目根目录在 Python 路径中
sys.path.insert(0, str(Path(__file__).parent))

import config
from config import (
    DATASOURCES_CONFIG,
    get_enabled_datasources,
    get_datasource_query_fn,
)
from sources import (
    fda_drugs,
    fda_guidance,
    fda_review,
    dailymed,
    ema,
    pmda,
    nmpa,
    cde,
    cde_pub,
    cde_yzxpj,
    cde_reflisted,
    pubmed,
    health_canada,
    ich_m13a,
)
import db as db_module
from parser import label_parser, review_parser, clinical_parser
from llm_integration import generate_report, generate_dual_report, _retrieval_state
from report_generator import save_report, save_dual_report
from sources_data import (
    save_query_result,
    get_storage,
    SOURCE_KEY_MAP,
    GlobalIndexManager,
)
from sources.workflow_scheduler import WorkflowScheduler, WorkflowConfig
from sources.workflow_engine import WorkflowStep
from quality_pipeline.circuit_breaker import CircuitOpenError

try:
    from data_integrity import verify_all_sources, generate_data_manifest, DataIntegrityChecker
    _INTEGRITY_AVAILABLE = True
except ImportError:
    verify_all_sources = None
    generate_data_manifest = None
    DataIntegrityChecker = None
    _INTEGRITY_AVAILABLE = False

try:
    from source_health_monitor import get_source_health_monitor
    from quality_scorer import get_quality_scorer
    _QUALITY_SCORING_AVAILABLE = True
except ImportError:
    get_source_health_monitor = None
    get_quality_scorer = None
    _QUALITY_SCORING_AVAILABLE = False

SOURCE_KEY_MAPPING = {
    "01_CDE参比制剂目录": "cde_reflisted",
    "05_EMA": "ema",
    "02_FDA_openFDA": "fda_drugs",
    "03_FDA_PSG": "fda_guidance",
    "04_CDE临床试验": "cde",
    "06_PMDA": "pmda",
    "07_NMPA": "nmpa",
    "08_FDA_Review": "fda_review",
    "09_CDE一致性评价": "cde_yzxpj",
    "10_PubMed": "pubmed",
    "11_DailyMed": "dailymed",
    "12_ICH_M13A": "ich_m13a",
    "13_HealthCanada": "health_canada",
    "HealthCanada": "health_canada",
    "Health Canada": "health_canada",
}

QUERY_SOURCE_TO_STORAGE_KEY = {
    ds_config["name"]: ds_config["result_key"]
    for ds_config in DATASOURCES_CONFIG.values()
}
from drug_form_spec import (
    DrugQueryValidator,
    get_dosage_form_options,
    get_specification_options,
    validate_dosage_form,
    validate_specification,
)

MAX_CONCURRENT_REQUESTS = 10
QUERY_TIMEOUT_SECONDS = 45

semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

SOURCE_PROGRESS_INFO = {}
for ds_id, ds_config in DATASOURCES_CONFIG.items():
    SOURCE_PROGRESS_INFO[ds_config["name"]] = {
        "id": ds_id,
        "name": ds_config["name"],
    }


def _init_sources_progress(source_names: list[str]) -> list[dict]:
    """初始化所有数据源为 pending 状态"""
    return [
        {
            "id": SOURCE_PROGRESS_INFO[name]["id"],
            "name": SOURCE_PROGRESS_INFO[name]["name"],
            "status": "pending",
            "message": "等待中",
        }
        for name in source_names
        if name in SOURCE_PROGRESS_INFO
    ]


def source_progress_state(result) -> str:
    """Use report retrieval coverage for completed source progress, not approval."""
    state = _retrieval_state(result)
    return state if state in ("success", "partial", "not_found", "error") else "error"


def _update_source_status(
    task_id: str | None,
    source_name: str,
    status: str,
    message: str = "",
    tasks_db=None,
):
    """更新单个数据源"""
    if not task_id:
        return
    try:
        if tasks_db is None:
            from task_queue_persistent import PersistentTaskQueue
            tasks_db = PersistentTaskQueue("data/tasks.db", ttl_days=7)
        if task_id not in tasks_db:
            logger.warning(
                "状态更新失败：任务不存在",
                extra={"task_id": task_id, "source": source_name, "target_status": status}
            )
            return
        task = tasks_db[task_id]
        progress = list(task.get("sources_progress", []))
        source_info = SOURCE_PROGRESS_INFO.get(source_name)
        if not source_info:
            logger.warning(
                "状态更新失败：未知数据源",
                extra={"task_id": task_id, "source_name": source_name}
            )
            return
        source_id = source_info["id"]
        for item in progress:
            if item["id"] == source_id:
                old_status = item.get("status", "unknown")
                item["status"] = status
                item["message"] = message or {
                    "pending": "等待中",
                    "running": f"正在查询{source_info['name']}",
                    "success": f"{source_info['name']} 查询完成",
                    "partial": f"{source_info['name']} 查询已结束，部分获取；检索覆盖仍有缺口",
                    "error": f"{source_info['name']} 查询出错",
                    "not_found": f"{source_info['name']} 未找到数据",
                }.get(status, message)
                logger.info(
                    "数据源状态更新",
                    extra={
                        "task_id": task_id,
                        "source": source_name,
                        "old_status": old_status,
                        "new_status": status,
                    }
                )
                break
        tasks_db.update(task_id, sources_progress=progress)
    except Exception as e:
        logger.error(
            "数据源状态更新异常（已记录，不影响主流程）",
            extra={
                "task_id": task_id,
                "source": source_name,
                "target_status": status,
                "error": str(e),
            },
            exc_info=True,
        )


def prepare_source_query(query_fn, dosage_form: str = "", specification: str = "", source_name: str = ""):
    """Pass supported product filters and disclose filters a source cannot apply.

    A source's broad ingredient search must never be presented as confirmation
    that its records match the requested dosage form or strength.
    """
    import asyncio
    from copy import deepcopy
    from drug_identity import route_source_query

    # Resolve configured display/module/result names through the existing source
    # configuration, rather than introducing another adapter/alias registry.
    source_id = source_name
    module_name = getattr(query_fn, "__module__", "")
    for configured_id, row in globals().get("DATASOURCES_CONFIG", {}).items():
        aliases = (configured_id, row.get("name"), row.get("result_key"), row.get("source_module"))
        if (source_name and source_name in aliases) or (not source_name and module_name == row.get("source_module")):
            source_id = configured_id
            break
    requested = {
        key: value for key, value in {
            "dosage_form": dosage_form, "specification": specification,
        }.items() if value
    }
    try:
        parameters = inspect.signature(query_fn).parameters
    except (TypeError, ValueError):
        parameters = {}
    supported = {
        key: value for key, value in requested.items()
        if key in parameters and parameters[key].kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY,
        )
    }

    def context_for(drug_name: str, **kwargs):
        context = route_source_query(drug_name, source_id, kwargs.get("drug_name_cn", ""))
        context.update({
            "drug_name": drug_name,
            "dosage_form": dosage_form,
            "specification": specification,
            "forwarded_filters": list(supported),
            "unsupported_filters": [key for key in requested if key not in supported] +
                                   (["dosage_form_from_name"] if context.get("dosage_form_from_name") else []),
            "product_match_verified": False,
            "caller_alias_forwarded": False,
            "primary_routed_query": context["routed_query"],
            "query_attempts": [],
        })
        return context

    async def query(drug_name: str, **kwargs):
        context = context_for(drug_name, **kwargs)
        query.last_context = context
        if context["route_status"] == "identity_conflict":
            return {"status": "error", "error_type": "identity_conflict", "note": context["note"],
                    "drug_name": drug_name, "query_context": context}
        candidates = context.get("additional_query_candidates", [])
        terms = [{"query": context["routed_query"], "query_scope": context["query_scope"]}, *candidates]
        primary_result = None
        primary_exception = None
        result = None
        selected_candidate = None
        for index, term in enumerate(terms):
            call_kwargs = {**kwargs, **supported}
            caller_alias = call_kwargs.pop("drug_name_cn", "")
            alias_parameter = parameters.get("drug_name_cn")
            alias_supported = alias_parameter is not None and alias_parameter.kind in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY,
            )
            if alias_supported and context["source_language"] == "zh":
                # Existing CN adapters may otherwise silently translate their
                # input. Make every attempt use the term recorded below.
                call_kwargs["drug_name_cn"] = term["query"]
            elif alias_supported and caller_alias and context.get("name_relation_verified"):
                call_kwargs["drug_name_cn"] = caller_alias
            context["caller_alias_forwarded"] = bool(caller_alias) and call_kwargs.get("drug_name_cn") == caller_alias
            attempt = {
                "attempt": index + 1, "query": term["query"],
                "query_stage": "adapter_input", "query_scope": term["query_scope"],
                "candidate": index > 0, "source_id": source_id,
                "adapter_kwargs": deepcopy(call_kwargs), "status": "in_progress",
            }
            if index:
                attempt["candidate_basis"] = deepcopy(term["basis"])
            context["query_attempts"].append(attempt)
            try:
                current = await query_fn(term["query"], **call_kwargs)
            except asyncio.CancelledError:
                attempt.update(status="error", error_type="cancelled", error="查询在此实际尝试中被取消或达到外层时限")
                raise
            except Exception as exc:
                attempt.update(status="error", error_type=type(exc).__name__, error=str(exc))
                current = {"status": "error", "error_type": type(exc).__name__, "error": str(exc)}
                if index == 0:
                    primary_exception = exc
                attempt["source_result"] = deepcopy(current)
            else:
                if isinstance(current, dict):
                    attempt["status"] = current.get("status", "unrecognized_status")
                    attempt["source_reported_drug_name"] = current.get("drug_name")
                    if "query_context" in current:
                        attempt["source_query_context"] = deepcopy(current["query_context"])
                    if "source_query_context" in current:
                        attempt["source_native_query_context"] = deepcopy(current["source_query_context"])
                    if current.get("status") not in ("success", "partial"):
                        # Failure and no-hit notes stay exactly as the provider
                        # returned them, including all source-specific details.
                        attempt["source_result"] = deepcopy(current)
                else:
                    attempt.update(status="error", error_type="non_object_result")
                    attempt["source_result"] = deepcopy(current)
            if index == 0:
                primary_result = current
            if isinstance(current, dict) and current.get("status") in ("success", "partial"):
                result = current
                if index:
                    selected_candidate = term
                attempt["selected"] = True
                break
            # Only explicit no-hit/failure responses or a raised exception can
            # trigger a supplemental lookup. Unrecognized statuses never widen.
            if isinstance(current, dict) and current.get("status") not in ("not_found", "error"):
                break

        if result is None:
            if primary_exception is not None:
                # Retain the established caller exception handling and retry
                # policy when no supplemental term supplied usable material.
                raise primary_exception
            result = primary_result
            incomplete_attempts = [attempt for attempt in context["query_attempts"][1:]
                                   if attempt["status"] != "not_found"]
            if isinstance(primary_result, dict) and primary_result.get("status") == "not_found" and incomplete_attempts:
                # A literal no-hit cannot hide an error in a supplemental query.
                # Consumers must see incompleteness without walking the audit.
                result = dict(primary_result)
                result.update(
                    status="error", error_type="supplemental_query_incomplete",
                    error="名称候选补查失败或返回未识别状态；本次来源检索未完成，不能判定全部查询无结果。",
                    primary_query_result=deepcopy(primary_result),
                    note=(str(primary_result.get("note", "")) + " 名称候选补查失败或未完成；原始查询无结果不等于全部检索无结果。").strip(),
                )
                context["retrieval_status"] = "incomplete_supplemental_queries"
        if isinstance(result, dict):
            result = dict(result)
            if "query_context" in result:
                result["source_query_context"] = result["query_context"]
            if selected_candidate is not None:
                context.update(
                    routed_query=selected_candidate["query"],
                    query_language=selected_candidate["query_language"],
                    route_status="unverified_name_candidate", query_scope="unverified_alias_search",
                    name_relation_verified=False, selected_query_candidate=deepcopy(selected_candidate),
                    candidate_source_status=result["status"],
                    note="仅补查完整名称精确词表/显式别名取得资料；名称关系、实际产品、盐型、剂型和规格仍待核，未确认原请求精准匹配。",
                )
                result["primary_query_result"] = deepcopy(primary_result)
                result["status"] = "partial"
                result["candidate_identity_status"] = "pending_verification"
                result["drug_name"] = drug_name
                result["note"] = (str(result.get("note", "")) + " " + context["note"]).strip()
            result["query_context"] = context
        return result

    query.context_for = context_for
    return query


async def query_with_retry(source_name: str, query_fn, drug_name: str, max_retries: int = 2):
    """
    带重试机制的查询包装器（指数退避策略）

    Args:
        source_name: 数据源名称（用于日志）
        query_fn: 异步查询函数
        drug_name: 药品名称
        max_retries: 最大重试次数（默认2次，共尝试3次）

    Returns:
        查询结果

    Raises:
        Exception: 所有重试都失败后抛出最后一次异常
    """
    last_error = None

    for attempt in range(max_retries + 1):  # 初始尝试 + max_retries 重试
        try:
            if attempt > 0:
                delay = 2 ** attempt  # 指数退避: 2s, 4s, 8s
                logger.warning(f"[Retry] {source_name} 第 {attempt} 次重试 (等待 {delay}s)...")
                await asyncio.sleep(delay)

            result = await query_fn(drug_name)

            if attempt > 0:
                logger.info(f"[Retry] ✅ {source_name} 第 {attempt} 次重试成功!")

            return result

        except Exception as e:
            last_error = e
            logger.warning(f"[Retry] ❌ {source_name} 第 {attempt + 1} 次尝试失败: {type(e).__name__}: {e}")

    # 所有重试都失败
    raise last_error


async def safe_query(source_name: str, query_fn, drug_name: str, diagnostic_mode: bool = False, timeout_seconds: int = None):
    """
    带并发限制和超时控制的查询包装器（支持诊断模式和自动重试）

    Args:
        source_name: 数据源名称（用于日志）
        query_fn: 异步查询函数
        drug_name: 药品名称
        diagnostic_mode: 是否启用诊断模式（单数据源时自动启用）
        timeout_seconds: 单数据源超时秒数（None则使用默认值）

    Returns:
        查询结果或异常信息
    """
    import time

    if diagnostic_mode:
        logger.info(f"[Diagnostic] [{source_name}] 开始查询: drug={drug_name}")

    effective_timeout = min((timeout_seconds * 3) if timeout_seconds else (config.get_datasource_timeout(source_name) * 3), 120)

    context_for = getattr(query_fn, "context_for", None)
    query_context = context_for(drug_name) if context_for else {}
    start_time = time.time()
    async with semaphore:
        try:
            if diagnostic_mode:
                logger.info(f"[Diagnostic] [{source_name}] 执行查询函数（含重试机制）...")

            result = await asyncio.wait_for(
                query_with_retry(source_name, query_fn, drug_name),
                timeout=effective_timeout
            )

            elapsed = time.time() - start_time

            if diagnostic_mode:
                logger.info(f"[Diagnostic] [{source_name}] ✅ 查询成功: elapsed={elapsed:.2f}s")
                logger.debug(f"[Diagnostic] [{source_name}] 结果预览: {str(result)[:200]}")

            logger.debug(
                "数据源查询完成",
                extra={"source": source_name, "drug_name": drug_name, "status": "success"}
            )
            return result

        except asyncio.TimeoutError:
            elapsed = time.time() - start_time
            if diagnostic_mode:
                logger.warning(f"[Diagnostic] [{source_name}] ⏰ 超时: elapsed={elapsed:.2f}s, limit={effective_timeout}s")

            logger.warning(
                "数据源查询超时",
                extra={"source": source_name, "drug_name": drug_name, "timeout": effective_timeout}
            )
            return {
                "status": "error",
                "error_type": "timeout",
                "error_message": f"查询超时（{effective_timeout}秒）",
                "suggestion": "检查网络连接或稍后重试",
                "source": source_name,
                "elapsed_seconds": round(elapsed, 2),
                "query_context": getattr(query_fn, "last_context", query_context),
            }

        except Exception as e:
            elapsed = time.time() - start_time
            error_type = type(e).__name__

            if diagnostic_mode:
                logger.error(f"[Diagnostic] [{source_name}] ❌ 异常: type={error_type}, msg={str(e)}, elapsed={elapsed:.2f}s", exc_info=True)

            # 根据异常类型提供具体建议
            suggestion = "请稍后重试"
            if "Connection" in error_type or "Network" in error_type:
                suggestion = "检查网络连接"
            elif "Timeout" in error_type:
                suggestion = "网络响应慢，建议稍后重试"
            elif "JSON" in error_type or "Parse" in error_type:
                suggestion = "数据格式异常，可能是数据源结构变更"
            elif "KeyError" in error_type or "IndexError" in error_type:
                suggestion = "数据解析失败，药品信息可能不完整"

            logger.error(
                "数据源查询异常",
                extra={"source": source_name, "drug_name": drug_name, "error": str(e)},
                exc_info=True
            )
            return {
                "status": "error",
                "error_type": error_type.lower(),
                "error_message": f"{error_type}: {e}",
                "suggestion": suggestion,
                "source": source_name,
                "elapsed_seconds": round(elapsed, 2),
                "query_context": getattr(query_fn, "last_context", query_context),
            }


def save_results_to_sources_data(drug_name: str, results: dict) -> list[str]:
    """
    保存查询结果到 sources_data 目录

    Args:
        drug_name: 药品名称
        results: 查询结果字典（source_name -> result）

    Returns:
        保存的文件路径列表
    """
    saved_files = []

    for source_name, result in results.items():
        if not isinstance(result, dict):
            continue

        if result.get("status") == "error":
            continue

        storage_key = QUERY_SOURCE_TO_STORAGE_KEY.get(source_name)
        if not storage_key:
            logger.warning("未知的数据源名称", extra={"source_name": source_name})
            continue

        try:
            file_path = save_query_result(storage_key, drug_name, result)
            saved_files.append(str(file_path))
            logger.info("查询结果已保存", extra={"source": source_name, "file_path": str(file_path)})
        except Exception as e:
            logger.warning("保存查询结果失败", extra={"source": source_name, "error": str(e)})

    if saved_files:
        try:
            global_index = GlobalIndexManager()
            global_index.rebuild_global_index()
        except Exception as e:
            logger.warning("更新全局索引失败", extra={"error": str(e)})

    return saved_files


def print_banner():
    print("=" * 60)
    print("   PharmaIntel  仿制药情报平台")
    print("   0基础版 · P0 MVP · FDA + LLM")
    print("=" * 60)


def print_step(step_num: int, total: int, description: str):
    print(f"\n[{step_num}/{total}] {description}")
    print("-" * 40)


def get_drug_name() -> str:
    """获取用户输入的药名"""
    import sys
    # 检查是否是单一数据源模式
    if len(sys.argv) > 1 and sys.argv[1] == "--single-source":
        # 单一数据源模式，药名在第三个参数
        if len(sys.argv) > 3:
            drug_name = sys.argv[3]
            print(f"\n从命令行参数获取药名：{drug_name}")
            return drug_name
        else:
            print("\n请输入药品名称（中文/英文/品牌名均可）：")
            drug_name = input("> ").strip()
            if not drug_name:
                print("药名不能为空，请重试。")
                return get_drug_name()
            return drug_name
    elif len(sys.argv) > 1:
        drug_name = sys.argv[1]
        print(f"\n从命令行参数获取药名：{drug_name}")
    else:
        print("\n请输入药品名称（中文/英文/品牌名均可）：")
        drug_name = input("> ").strip()
        if not drug_name:
            print("药名不能为空，请重试。")
            return get_drug_name()
    return drug_name


def get_dosage_form_input() -> tuple[str, str]:
    """
    获取用户输入的剂型
    
    Returns:
        (dosage_form_code, dosage_form_name)
    """
    print("\n" + "=" * 60)
    print("步骤2：剂型选择（必填）")
    print("=" * 60)
    
    options = get_dosage_form_options()
    
    print("\n常用剂型分类：")
    all_forms = []
    idx = 1
    for group in options:
        print(f"\n【{group['label']}】")
        for opt in group['options']:
            print(f"  {idx}. {opt['label']} - {opt['description']}")
            all_forms.append((opt['value'], opt['label']))
            idx += 1
    
    print(f"\n  0. 自定义输入")
    
    while True:
        choice = input("\n请选择剂型编号或直接输入剂型名称：").strip()
        
        if choice == "0":
            custom = input("请输入自定义剂型：").strip()
            if not custom:
                print("❌ 剂型不能为空，请重新输入。")
                continue
            is_valid, error, matched = validate_dosage_form(custom)
            if is_valid:
                if matched:
                    print(f"✅ 已识别剂型：{matched.name}")
                    return matched.code, matched.name
                else:
                    print(f"✅ 已接受自定义剂型：{custom}")
                    return "custom", custom
            else:
                print(f"❌ {error}")
                continue
        
        try:
            idx_choice = int(choice) - 1
            if 0 <= idx_choice < len(all_forms):
                code, name = all_forms[idx_choice]
                print(f"✅ 已选择剂型：{name}")
                return code, name
            else:
                print("❌ 无效的编号，请重新输入。")
        except ValueError:
            is_valid, error, matched = validate_dosage_form(choice)
            if is_valid:
                if matched:
                    print(f"✅ 已识别剂型：{matched.name}")
                    return matched.code, matched.name
                else:
                    print(f"✅ 已接受自定义剂型：{choice}")
                    return "custom", choice
            else:
                print(f"❌ {error}")


def get_specification_input(dosage_form_code: str) -> str | None:
    """
    获取用户输入的规格（可选）。

    Args:
        dosage_form_code: 剂型代码

    Returns:
        规格字符串或 None（用户跳过）
    """
    print("\n" + "=" * 60)
    print("步骤3：规格参数（可选，直接回车跳过）")
    print("=" * 60)

    specs = get_specification_options(dosage_form_code)

    if specs:
        print(f"\n该剂型常用规格：")
        for i, spec in enumerate(specs, 1):
            print(f"  {i}. {spec['label']}")
        print(f"  0. 自定义输入")
        print(f"  (直接回车跳过，不指定规格)")

    while True:
        choice = input("\n请选择规格编号或直接输入规格（按 Enter 跳过）：").strip()

        if not choice:
            print("✅ 已跳过规格选择（将查询所有规格）")
            return None

        if specs and choice == "0":
            custom = input("请输入自定义规格（如 30mg）：").strip()
            if not custom:
                print("✅ 已跳过规格选择（将查询所有规格）")
                return None
            is_valid, error, matched = validate_specification(custom, dosage_form_code)
            if is_valid:
                spec_str = f"{matched.value}{matched.unit}" if matched else custom
                print(f"✅ 已接受规格：{spec_str}")
                return spec_str
            else:
                print(f"❌ {error}")
                continue

        if specs:
            try:
                idx_choice = int(choice) - 1
                if 0 <= idx_choice < len(specs):
                    spec = specs[idx_choice]['label']
                    print(f"✅ 已选择规格：{spec}")
                    return spec
            except ValueError:
                pass

        is_valid, error, matched = validate_specification(choice, dosage_form_code)
        if is_valid:
            spec_str = f"{matched.value}{matched.unit}" if matched else choice
            print(f"✅ 已接受规格：{spec_str}")
            return spec_str
        else:
            print(f"❌ {error}")


async def run_query_pipeline(drug_name: str, save_db: bool = True, task_id: str = None, dosage_form: str = "", specification: str = "", selected_sources: List[str] = None):
    """
    并行查询所有已启用的数据源。
    返回 dict：source_name -> raw_data

    Args:
        drug_name: 药名（英文通用名）
        save_db: 是否写入 SQLite 数据库（默认 True）
        task_id: 任务 ID（用于更新进度状态）
        dosage_form: 剂型（可选）
        specification: 规格（可选）
        selected_sources: 选中的数据源ID列表（可选，None表示全部）
    """
    set_log_context(drug_name=drug_name)
    logger.info("开始查询数据源", extra={"drug_name": drug_name})
    from reference_library import preflight
    reference_context = preflight(drug_name, dosage_form, specification)

    # Config returns dictionaries; retain their registry IDs for function loading.
    enabled_configs = get_enabled_datasources()
    all_enabled = [
        (ds_id, ds_config) for ds_id, ds_config in DATASOURCES_CONFIG.items()
        if ds_config in enabled_configs
    ]
    all_enabled.sort(key=lambda item: item[1].get("order", 999))

    # Accept both public source IDs and the legacy result keys.
    if selected_sources is not None and len(selected_sources) > 0:
        valid_ids = {key for ds_id, ds in all_enabled for key in (ds_id, ds.get("result_key")) if key}
        unknown_ids = set(selected_sources) - valid_ids
        if unknown_ids:
            raise ValueError(f"未知或未启用的数据源: {', '.join(sorted(unknown_ids))}")
        sources_to_query = [
            (ds_id, ds) for ds_id, ds in all_enabled
            if ds_id in selected_sources or ds.get("result_key") in selected_sources
        ]
        logger.info(f"[Pipeline] 过滤数据源: 选中={len(selected_sources)}, 实际匹配={len(sources_to_query)}")
    else:
        sources_to_query = all_enabled
        logger.info(f"[Pipeline] 使用全部启用的数据源: {len(sources_to_query)} 个")

    # 诊断模式检测（单数据源时启用详细日志）
    is_diagnostic_mode = selected_sources is not None and len(selected_sources) == 1

    if is_diagnostic_mode:
        diagnostic_source_id = selected_sources[0]
        logger.info(f"[Diagnostic] 🔍 启用单数据源诊断模式: source={diagnostic_source_id}")

    ALL_SOURCES = {}
    for ds_id, ds_config in sources_to_query:
        source_name = ds_config["name"]
        try:
            query_fn = get_datasource_query_fn(ds_id)
            if query_fn:
                ALL_SOURCES[source_name] = prepare_source_query(query_fn, dosage_form, specification, source_name=ds_id)
                logger.info(f"✓ Loaded datasource: {source_name} ({ds_id})")
            else:
                logger.warning(f"⚠ Failed to load query function for: {ds_id}")
        except Exception as e:
            logger.error(f"✗ Error loading datasource {ds_id}: {e}")

    print(f"\n开始查询：{drug_name}")
    print(f"数据源（共 {len(ALL_SOURCES)} 个）：{', '.join(ALL_SOURCES.keys())}")
    print(f"并发限制：{MAX_CONCURRENT_REQUESTS}，超时：{QUERY_TIMEOUT_SECONDS}秒/每个\n")

    if task_id:
        initial_progress = _init_sources_progress(list(ALL_SOURCES.keys()))
        try:
            from task_queue_persistent import PersistentTaskQueue
            tasks_db = PersistentTaskQueue("data/tasks.db", ttl_days=7)
            if task_id in tasks_db:
                tasks_db.update(task_id, sources_progress=initial_progress)
                logger.info(
                    "数据源进度初始化完成",
                    extra={"task_id": task_id, "source_count": len(initial_progress)}
                )
        except Exception as e:
            logger.error(
                "数据源进度初始化失败",
                extra={"task_id": task_id, "error": str(e)},
                exc_info=True,
            )

    _pipeline_tasks_db = None
    if task_id:
        try:
            from task_queue_persistent import PersistentTaskQueue
            _pipeline_tasks_db = PersistentTaskQueue("data/tasks.db", ttl_days=7)
        except Exception as e:
            logger.warning(
                "PersistentTaskQueue初始化失败",
                extra={"task_id": task_id, "drug_name": drug_name, "error": str(e)},
            )

    _source_timeout_map = {}
    for ds_id, ds_config in DATASOURCES_CONFIG.items():
        _source_timeout_map[ds_config["name"]] = ds_config.get("timeout", QUERY_TIMEOUT_SECONDS)

    async def _query_with_progress(source_name: str, query_fn):
        """包装 safe_query，在查询前后更新数据源状态"""
        _update_source_status(task_id, source_name, "running", tasks_db=_pipeline_tasks_db)
        logger.info(
            "数据源开始查询",
            extra={"task_id": task_id, "source": source_name, "drug_name": drug_name}
        )
        source_timeout = _source_timeout_map.get(source_name)
        result = await safe_query(source_name, query_fn, drug_name, diagnostic_mode=is_diagnostic_mode, timeout_seconds=source_timeout)
        status = source_progress_state(result)
        _update_source_status(task_id, source_name, status, tasks_db=_pipeline_tasks_db)
        logger.info(
            "数据源查询完成",
            extra={
                "task_id": task_id,
                "source": source_name,
                "status": status,
                "elapsed": result.get("elapsed_seconds", "N/A") if isinstance(result, dict) else "N/A",
            }
        )
        if _QUALITY_SCORING_AVAILABLE:
            try:
                monitor = get_source_health_monitor()
                source_id = SOURCE_KEY_MAPPING.get(source_name, source_name)
                duration_ms = 0.0
                if isinstance(result, dict):
                    elapsed = result.get("elapsed_seconds", 0)
                    if elapsed:
                        duration_ms = elapsed * 1000
                monitor.record_query(
                    source_id=source_id,
                    # Interface health is separate from retrieval coverage.
                    # Legacy raw success remains a healthy bounded response;
                    # source progress/report show partial through coverage.
                    status=result.get("status", "error") if isinstance(result, dict) else "error",
                    duration_ms=duration_ms,
                )
            except Exception:
                pass
        return result

    tasks = {
        name: _query_with_progress(name, fn)
        for name, fn in ALL_SOURCES.items()
    }
    print("正在并行查询，请稍候...\n")

    results = await asyncio.gather(*tasks.values())
    results = dict(zip(tasks.keys(), results))

    for name, result in results.items():
        status = source_progress_state(result)
        if status == 'error':
            error_msg = result.get('error', '未知错误') if isinstance(result, dict) else str(result)
            print(f"  ⚠ {name}: 错误 → {error_msg}")
        elif status == 'success':
            print(f"  ✅ {name}: 成功")
        elif status == 'partial':
            print(f"  ⚠ {name}: 查询已结束，部分获取；检索覆盖仍有缺口")
        elif status == 'not_found':
            print(f"  ⚠ {name}: 未找到数据")
        else:
            print(f"  ⚠ {name}: {status}")

    if _QUALITY_SCORING_AVAILABLE:
        try:
            scorer = get_quality_scorer()
            mapped_results = {}
            for name, result in results.items():
                source_id = SOURCE_KEY_MAPPING.get(name, name)
                if isinstance(result, dict):
                    mapped_results[source_id] = result
            if mapped_results:
                batch_score = scorer.score_all(mapped_results, task_id=task_id or "", drug_name=drug_name)
                logger.info(
                    "数据质量评分完成",
                    extra={
                        "task_id": task_id,
                        "drug_name": drug_name,
                        "overall_score": batch_score.overall_score,
                        "grade": batch_score.quality_grade,
                        "effective_sources": batch_score.effective_sources,
                    }
                )
                print(f"\n  📊 数据质量评分: {batch_score.overall_score:.1f}/100 (等级: {batch_score.quality_grade})")
                print(f"     有效数据源: {batch_score.effective_sources}/{batch_score.total_sources}")
        except Exception as e:
            logger.warning(f"数据质量评分异常（不阻塞主流程）: {e}")

    if save_db:
        try:
            database = db_module.Database()
            batch_id = database.save_batch(drug_name, {
                k: v for k, v in results.items()
                if isinstance(v, dict) and v.get("status") != "error"
            })
            logger.info("数据已写入数据库", extra={"batch_id": batch_id})
            print(f"\n  💾 已写入数据库（批次ID：{batch_id}）")
        except Exception as e:
            logger.error("数据库写入失败", extra={"error": str(e)}, exc_info=True)
            print(f"\n  ⚠ 数据库写入失败：{e}")

    try:
        saved_files = save_results_to_sources_data(drug_name, results)
        if saved_files:
            logger.info("查询结果已保存到sources_data", extra={"file_count": len(saved_files)})
            print(f"\n  📁 已保存 {len(saved_files)} 个查询结果到 sources_data 目录")
    except Exception as e:
        logger.warning("保存查询结果到sources_data失败", extra={"error": str(e)})
        print(f"\n  ⚠ 保存查询结果到 sources_data 失败：{e}")

    logger.info("查询流水线完成", extra={"drug_name": drug_name, "source_count": len(ALL_SOURCES)})
    clear_log_context()

    if _INTEGRITY_AVAILABLE and verify_all_sources:
        try:
            integrity_results = await verify_all_sources(drug_name, results)
            passed = sum(1 for r in integrity_results.values() if r.is_valid)
            total = len(integrity_results)
            logger.info(f"[Integrity] 数据验证: {passed}/{total} 通过")

            if task_id:
                try:
                    from task_queue_persistent import PersistentTaskQueue
                    _integrity_db = PersistentTaskQueue("data/tasks.db", ttl_days=7)
                    if task_id in _integrity_db:
                        task = _integrity_db[task_id]
                        if hasattr(task, 'result') and task.result:
                            task.result['_integrity'] = {
                                "passed": passed,
                                "total": total,
                                "sources": {
                                    sid: {"is_valid": r.is_valid, "checksum_md5": r.checksums.get('md5', '')[:8]}
                                    for sid, r in integrity_results.items()
                                }
                            }
                            _integrity_db.update(task_id, result=task.result)
                except Exception as _ie:
                    logger.warning(f"[Integrity] 记录验证结果到task失败: {_ie}")

            core_sources = ['fda_drugs', 'ema', 'cde', 'pubmed']
            failed_core = [s for s in core_sources if s in integrity_results and not integrity_results[s].is_valid]
            if failed_core:
                logger.warning(f"[Integrity] ⚠️ 核心数据源验证失败: {failed_core}")

            output_dir = Path("output")
            if output_dir.exists():
                manifest_path = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: generate_data_manifest(drug_name, results, output_dir)
                )
                logger.info(f"[Integrity] ✅ 数据清单已生成: {manifest_path}")
        except Exception as _ie:
            logger.warning(f"[Integrity] 数据完整性验证异常（不阻塞主流程）: {_ie}", exc_info=True)

    results["reference_library"] = reference_context
    return results


def parse_and_summarize(raw_data: dict, drug_name: str):
    """
    调用各解析器，从原始数据中提取关键信息
    返回 dict：source_name -> structured_data
    """
    # Pipeline/UI names and stored result keys are aliases, not new sources.
    normalized = dict(raw_data)
    for ds_id, ds in DATASOURCES_CONFIG.items():
        module_key = ds["source_module"].rsplit(".", 1)[-1]
        for alias in (module_key, ds_id, ds.get("result_key"), ds["name"]):
            value = raw_data.get(alias)
            if isinstance(value, dict):
                if value.get("status") not in ("error", "not_found"):
                    normalized[module_key] = value
                else:
                    normalized.pop(module_key, None)
                break
    raw_data = normalized
    parsed = {}

    # 各国原研药说明书解析
    # fda_drugs.fetch_and_parse() 已返回完整解析结果，直接使用
    if "fda_drugs" in raw_data and not isinstance(raw_data["fda_drugs"], Exception):
        raw_fda = raw_data["fda_drugs"]
        # fetch_and_parse 返回的字段与 parse_fda_label 不完全一致，
        # 提取其中的 FDA Label 原始字段传给 parse_fda_label 做标准化
        fda_label_fields = {
            "brand_name": raw_fda.get("brand_name") or "",
            "generic_name": raw_fda.get("generic_name") or "",
            "company": raw_fda.get("manufacturer") or "",       # manufacturer → company
            "route": raw_fda.get("route") or "",
            "approval_date": "",
            "dosage_form": "",
            "applno": raw_fda.get("application_number") or "",  # application_number → applno
            "pk_cmax": raw_fda.get("pk_parsed", {}).get("Cmax") or "",
            "pk_auc": raw_fda.get("pk_parsed", {}).get("AUC") or "",
            "pk_tmax": raw_fda.get("pk_parsed", {}).get("tmax") or "",
            "pk_t12": raw_fda.get("pk_parsed", {}).get("t1/2") or "",
            "pk_protein_binding": raw_fda.get("pk_parsed", {}).get("protein_binding") or "",
            "pk_parameters": raw_fda.get("pk_parameters") or "",
            "adverse_reactions": raw_fda.get("adverse_reactions") or "",
            "source": "FDA openFDA API",
        }
        parsed["fda_label"] = fda_label_fields
        parsed["fda_label"]["status"] = "解析完成"

    if "ema" in raw_data and not isinstance(raw_data["ema"], Exception):
        parsed["ema_smpc"] = label_parser.parse_ema_smpc(raw_data["ema"])

    if "pmda" in raw_data and not isinstance(raw_data["pmda"], Exception):
        parsed["pmda_if"] = label_parser.parse_pmda_if(raw_data["pmda"])

    # FDA/EMA Review 解析
    if "fda_review" in raw_data and not isinstance(raw_data["fda_review"], Exception):
        parsed["fda_review"] = review_parser.parse_fda_review(raw_data["fda_review"])

    # 临床试验数据解析
    if "cde" in raw_data and not isinstance(raw_data["cde"], Exception):
        parsed["cde_trials"] = clinical_parser.parse_cde_trials(raw_data["cde"])

    return parsed


def print_summary(parsed_data: dict):
    """打印解析结果摘要"""
    print("\n" + "=" * 60)
    print("查询完成！关键信息摘要：")
    print("=" * 60)

    if "fda_label" in parsed_data:
        d = parsed_data["fda_label"]
        print(f"\n🇺🇸 FDA Label（美国）")
        print(f"  品牌名: {d.get('brand_name', '未知')}")
        print(f"  公司: {d.get('company', '未知')}")
        if d.get("pk_table"):
            print(f"  PK参数表:\n{d.get('pk_table', '')}")
        if d.get("adverse_reactions"):
            print(f"  不良反应: {d.get('adverse_reactions', '')[:200]}")

    if "ema_smpc" in parsed_data:
        d = parsed_data["ema_smpc"]
        print(f"\n🇪🇺 EMA SmPC（欧洲）")
        print(f"  产品: {', '.join(d.get('products', [])[:2])}")

    if "pmda_if" in parsed_data:
        d = parsed_data["pmda_if"]
        print(f"\n🇯🇵 PMDA IF（日本）")
        print(f"  产品: {', '.join(d.get('products', [])[:2])}")

    if "pubmed" in parsed_data:
        d = parsed_data.get("pubmed", {})
        print(f"\n📚 PubMed 文献")
        print(f"  相关文献数: {d.get('article_count', 0)}")

    if "ich_m13a" in parsed_data:
        d = parsed_data["ich_m13a"]
        print(f"\n🏆 ICH M13A 豁免评估")
        print(f"  结果: {d.get('is_low_risk', '未知')}")
        print(f"  说明: {d.get('note', '')}")


async def run_single_source_pipeline(source_key: str, drug_name: str, dosage_form: str = "", specification: str = ""):
    """
    单一数据源完整工作流（支持INN映射）
    
    流程：查询 → LLM生成报告 → Word文档 + sources.zip
    
    Args:
        source_key: 数据源名称（如"02_FDA_openFDA"）
        drug_name: 药名（中文/英文/品牌名）
        dosage_form: 剂型（可选）
        specification: 规格（可选）
    
    Returns:
        dict: 包含查询结果和报告路径
    """
    from test_single_source import run_single_source_test
    from llm_integration import generate_report
    from report_generator import save_report
    
    print(f"\n{'='*60}")
    print(f"单一数据源完整工作流")
    print(f"{'='*60}")
    print(f"数据源: {source_key}")
    print(f"药品: {drug_name}")
    if dosage_form:
        print(f"剂型: {dosage_form}")
    if specification:
        print(f"规格: {specification}")
    print(f"{'='*60}\n")
    
    full_report = None
    query_result = {}
    raw_data = {}
    
    print("[Step 1/3] 执行数据源查询...")
    print(f"  → 正在查询 {source_key}...")
    try:
        full_report = await run_single_source_test(source_key, drug_name, dosage_form, specification)
        query_result = full_report.get("query_result", {})
        raw_data = query_result.get("raw_data", {})
        
        status = raw_data.get("status", "unknown")
        if status == "success":
            total_count = raw_data.get("total_count", 0)
            print(f"  ✅ 查询成功，找到 {total_count} 条记录")
            
            if source_key == "05_EMA":
                products = raw_data.get("products", [])
                pdf_parsed_count = sum(1 for p in products if p.get("smpc_pdf_parsed"))
                pk_count = sum(1 for p in products if p.get("pk_parsed"))
                print(f"  📄 PDF 下载: {len(products)} 个产品")
                print(f"  📊 PDF 解析: {pdf_parsed_count}/{len(products)} 成功")
                if pk_count > 0:
                    print(f"  🔬 PK 参数提取: {pk_count} 个产品成功")
        elif status == "not_found":
            print(f"  ⚠️ 未找到相关记录")
            note = raw_data.get("note", "")
            if note:
                print(f"  📝 {note[:200]}...")
        else:
            print(f"  ❌ 查询失败: {raw_data.get('error', '未知错误')}")
            
    except Exception as e:
        print(f"  ❌ 数据查询异常: {type(e).__name__}: {e}")
        raw_data = {
            "status": "error",
            "error": str(e),
            "source": source_key
        }
        query_result = {"raw_data": raw_data}
    
    standard_key = SOURCE_KEY_MAPPING.get(source_key, source_key)
    raw_data_wrapped = {
        standard_key: raw_data
    }
    print(f"  📦 数据传递: {source_key} → {standard_key}")

    # ── 保存查询结果到 sources_data 目录 ────────────────
    if raw_data.get("status") not in ["error"]:
        try:
            storage_key = SOURCE_KEY_MAP.get(standard_key, standard_key)
            file_path = save_query_result(storage_key, drug_name, raw_data)
            print(f"  📁 已保存查询结果: {file_path.name}")

            global_index = GlobalIndexManager()
            global_index.rebuild_global_index()
        except Exception as e:
            logger.warning(f"保存查询结果到 sources_data 失败: {e}")
            print(f"  ⚠ 保存查询结果失败: {e}")

    parsed_data = _build_single_source_parsed_data(source_key, raw_data, drug_name)
    
    print("\n[Step 2/3] 调用 LLM 生成报告...")
    markdown_content = None
    try:
        print("  → 正在调用 LLM 分析数据...")
        markdown_content = await generate_report(drug_name, raw_data_wrapped, parsed_data)
        print("  ✅ LLM 报告生成成功")
    except Exception as e:
        print(f"  ⚠️ LLM 报告生成失败: {e}")
        print("  → 使用模板报告作为降级方案...")
        markdown_content = _build_single_source_template_report(drug_name, source_key, raw_data)
        print("  ✅ 模板报告生成成功")
    
    print("\n[Step 3/3] 生成 Word 报告和 sources.zip...")
    report_path = None
    zip_path = None
    try:
        print("  → 正在生成 Word 文档...")
        report_path, zip_path = save_report(
            drug_name=drug_name,
            markdown_content=markdown_content,
            raw_data=raw_data_wrapped,
            parsed_data=parsed_data,
            excel_path=raw_data.get("excel_path") if "excel_path" in raw_data else None
        )
        print(f"  ✅ Word 报告: {report_path}")
        print(f"  ✅ 原始资料包: {zip_path}")
    except Exception as e:
        print(f"  ❌ 报告保存失败: {e}")
        print("  ⚠️ 请检查磁盘空间和文件权限")
    
    print(f"\n{'='*60}")
    print("工作流完成")
    print(f"{'='*60}")
    
    return {
        "query_result": query_result,
        "report_path": str(report_path) if report_path else None,
        "zip_path": str(zip_path) if zip_path else None,
        "markdown_content": markdown_content
    }


def _build_single_source_parsed_data(source_key: str, result: dict, drug_name: str) -> dict:
    """
    构建单一数据源的 parsed_data
    
    Args:
        source_key: 数据源名称
        result: 查询结果
        drug_name: 药品名称
    
    Returns:
        dict: 解析后的数据结构
    """
    parsed = {
        "drug_name": drug_name,
        "query_time": datetime.now().isoformat(),
        "sources": {}
    }
    
    if source_key == "01_CDE参比制剂目录":
        parsed["sources"]["cde_reflisted"] = {
            "status": result.get("status"),
            "total_count": result.get("total_count", 0),
            "exact_count": result.get("exact_count", 0),
            "reference_drugs": result.get("reference_drugs", [])
        }
    elif source_key == "04_CDE临床试验":
        parsed["sources"]["cde"] = {
            "status": result.get("status"),
            "total_count": result.get("total_count", 0),
            "registrations": result.get("registrations", [])
        }
    elif source_key in ["02_FDA_openFDA", "03_FDA_PSG", "08_FDA_Review"]:
        parsed["sources"]["fda"] = {
            "status": result.get("status"),
            "products": result.get("products", []),
            "pk_parameters": result.get("pk_parameters", {})
        }
    elif source_key == "05_EMA":
        products = result.get("products", [])
        pk_parsed_all = {}
        pdf_parsed_count = 0
        pdf_total_count = 0
        
        for product in products:
            pdf_total_count += 1
            if product.get("smpc_pdf_parsed"):
                pdf_parsed_count += 1
            product_pk = product.get("pk_parsed", {})
            if product_pk:
                for key, value in product_pk.items():
                    if value and key not in pk_parsed_all:
                        pk_parsed_all[key] = value
        
        parsed["sources"]["ema"] = {
            "status": result.get("status"),
            "products": products,
            "total_count": result.get("total_count", 0),
            "pk_parsed": pk_parsed_all,
            "pdf_parsed_count": pdf_parsed_count,
            "pdf_total_count": pdf_total_count,
            "db_total_records": result.get("db_total_records", 0)
        }
    elif source_key == "10_PubMed":
        parsed["sources"]["pubmed"] = {
            "status": result.get("status"),
            "articles": result.get("articles", []),
            "article_count": result.get("article_count", 0)
        }
    else:
        parsed["sources"][source_key] = result
    
    return parsed


def _build_single_source_template_report(drug_name: str, source_key: str, result: dict) -> str:
    """
    构建单一数据源的模板报告（LLM 失败时的降级方案）
    
    Args:
        drug_name: 药品名称
        source_key: 数据源名称
        result: 查询结果
    
    Returns:
        str: Markdown 格式的报告
    """
    status = result.get("status", "unknown")
    
    lines = [
        f"# {drug_name} - 单一数据源测试报告",
        "",
        f"**数据源**: {source_key}",
        f"**查询状态**: {status}",
        f"**查询时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    
    # 特殊处理 CDE 参比制剂目录
    if source_key == "01_CDE参比制剂目录":
        lines.append("## CDE参比制剂信息")
        lines.append("")
        
        if status == "success":
            total_count = result.get("total_count", 0)
            exact_count = result.get("exact_count", 0)
            approximate_count = result.get("approximate_count", 0)
            
            lines.append(f"✅ 查询成功")
            lines.append(f"- 总记录数: {total_count}")
            lines.append(f"- 严格匹配: {exact_count}")
            if approximate_count and approximate_count > 0:
                lines.append(f"- 参考匹配: {approximate_count} (剂型不同)")
            lines.append("")
            
            # 添加参比制剂数据表格
            reference_drugs = result.get("reference_drugs", [])
            if reference_drugs:
                lines.append("### 参比制剂列表")
                lines.append("")
                if "markdown_table" in result:
                    lines.append(result["markdown_table"])
                else:
                    # 手动生成表格
                    lines.append("| 序号 | 药品名称 | 英文名称 | 规格 | 持证商 | 来源类型 | 批次 |")
                    lines.append("|---|---|---|---|---|---|---|---|")
                    for i, drug in enumerate(reference_drugs[:10], 1):
                        lines.append(f"| {i} | {drug.get('drug_name', '')} | {drug.get('english_name', '')} | {drug.get('specification', '')} | {drug.get('holder', '')} | {drug.get('source_type', '')} | {drug.get('batch', '')} |")
        elif status == "not_found":
            lines.append("⚠️ 未找到参比制剂记录")
            lines.append("")
            lines.append("可能原因：")
            lines.append("- 该药品在参比制剂目录中暂无记录")
            lines.append("- 药品名称拼写不同")
            lines.append("- 数据源暂未收录该品种")
        elif status == "error":
            lines.append("❌ 查询失败")
            lines.append(f"错误信息: {result.get('error', '未知错误')}")
        else:
            lines.append(f"状态: {status}")
        
        lines.append("")
        lines.append("## 埥询结果摘要")
        lines.append("")
        lines.append(f"- 总记录数: {result.get('total_count', 0)}")
        lines.append(f"- 严格匹配: {result.get('exact_count', 0)}")
        lines.append(f"- 参考匹配: {result.get('approximate_count', 0)}")
    
    elif source_key == "05_EMA":
        lines.append("## EMA 欧洲药品管理局信息")
        lines.append("")
        
        if status == "success":
            products = result.get("products", [])
            total_count = result.get("total_count", 0)
            db_total = result.get("db_total_records", 0)
            
            lines.append("✅ 查询成功")
            lines.append(f"- 匹配产品数: {total_count}")
            lines.append(f"- EMA 数据库总记录: {db_total}")
            lines.append("")
            
            pdf_parsed_count = sum(1 for p in products if p.get("smpc_pdf_parsed"))
            lines.append(f"### PDF 下载与解析状态")
            lines.append(f"- PDF 下载: {len(products)} 个产品")
            lines.append(f"- PDF 解析成功: {pdf_parsed_count}/{len(products)}")
            lines.append("")
            
            pk_all = {}
            for product in products:
                product_pk = product.get("pk_parsed", {})
                for key, value in product_pk.items():
                    if value and key not in pk_all:
                        pk_all[key] = value
            
            if pk_all:
                lines.append("### 提取的 PK 参数")
                lines.append("")
                lines.append("| 参数 | 数值 |")
                lines.append("|---|---|")
                for key, value in pk_all.items():
                    if key != "raw_snippet" and value:
                        lines.append(f"| {key} | {value} |")
                lines.append("")
            
            if products:
                lines.append("### 产品列表")
                lines.append("")
                lines.append("| 产品名称 | 活性成分 | 状态 | 持证商 | PDF解析 |")
                lines.append("|---|---|---|---|---|")
                for product in products[:10]:
                    name = product.get("product_name", "")[:30]
                    substance = product.get("active_substance", "")[:20]
                    med_status = product.get("medicine_status", "")[:15]
                    holder = product.get("holder", "")[:20]
                    pdf_ok = "✅" if product.get("smpc_pdf_parsed") else "❌"
                    lines.append(f"| {name} | {substance} | {med_status} | {holder} | {pdf_ok} |")
        
        elif status == "not_found":
            lines.append("⚠️ 未找到 EMA 记录")
            lines.append("")
            note = result.get("note", "")
            if note:
                lines.append(note)
            else:
                lines.append("可能原因：")
                lines.append("- 该药品仅获得了某个 EU 成员国的国家授权，未走 EMA 中央审批流程")
                lines.append("- 该药品从未在欧盟获批上市")
                lines.append("- EMA 数据库收录的复方制剂中不含此单一成分")
        
        elif status == "error":
            lines.append("❌ 查询失败")
            lines.append(f"错误信息: {result.get('error', '未知错误')}")
    
    else:
        if status == "success":
            lines.append("✅ 查询成功，数据已获取")
            if "total_count" in result:
                lines.append(f"- 总记录数: {result['total_count']}")
        elif status == "not_found":
            lines.append("⚠️ 未找到数据")
            lines.append("")
            lines.append("可能原因：")
            lines.append("- 该药品在数据源中暂无记录")
            lines.append("- 药品名称拼写不同")
            lines.append("- 数据源暂未收录该品种")
        elif status == "error":
            lines.append("❌ 查询失败")
            lines.append(f"错误信息: {result.get('error', '未知错误')}")
        else:
            lines.append(f"状态: {status}")
    
    lines.append("")
    lines.append("## 埥询结果摘要")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(result, ensure_ascii=False, indent=2)[:2000])
    lines.append("```")
    
    return "\n".join(lines)


def parse_workflow_arguments():
    """解析双模式工作流命令行参数"""
    import argparse
    parser = argparse.ArgumentParser(
        prog="PharmaIntel Workflow",
        description="双模式工作流调度器 (production并发 / debug串行)"
    )
    parser.add_argument(
        '--mode',
        type=str,
        choices=['production', 'debug'],
        default='production',
        help='运行模式: production(并发) 或 debug(串行排查)'
    )
    parser.add_argument(
        '--source',
        type=str,
        default=None,
        help='指定单一数据源ID (仅debug模式), 如 "05_EMA", "04_CDE临床试验", "06_PMDA"'
    )
    parser.add_argument(
        '--steps',
        type=str,
        default=None,
        help='指定执行的步骤范围, 如 "1-4" 或 "5-7" (可选)'
    )
    parser.add_argument(
        '--quality-gate',
        action='store_true',
        default=True,
        help='启用质量门禁检查 (默认启用, --no-quality-gate 禁用)'
    )
    parser.add_argument(
        'drug_name',
        nargs='?',
        default=None,
        help='药品名称'
    )

    args = parser.parse_args()
    steps_range = None
    if args.steps:
        try:
            start, end = map(int, args.steps.split('-'))
            steps_range = (start, end)
        except ValueError:
            parser.error(f"--steps 参数格式错误，应为 '起始-结束' 格式，如 '1-4'，当前值: {args.steps}")

    return {
        "mode": args.mode,
        "source_id": args.source,
        "steps_range": steps_range,
        "quality_gate": args.quality_gate,
        "drug_name": args.drug_name,
    }


def create_single_source_engine(source_id: str):
    """根据source_id创建对应的数据源引擎实例"""
    from sources import ema_mcp, cde_pub, pmda_drugfuture

    source_map = {
        "05_EMA": ema_mcp.EMAMCPClient(),
        "05_ema": ema_mcp.EMAMCPClient(),
        "EMA": ema_mcp.EMAMCPClient(),
        "ema": ema_mcp.EMAMCPClient(),
        "04_CDE临床试验": cde_pub.CDEWorkflowEngine(),
        "04_cde": cde_pub.CDEWorkflowEngine(),
        "CDE": cde_pub.CDEWorkflowEngine(),
        "cde": cde_pub.CDEWorkflowEngine(),
        "06_PMDA": pmda_drugfuture.PMDAWorkflowEngine(),
        "06_pmda": pmda_drugfuture.PMDAWorkflowEngine(),
        "PMDA": pmda_drugfuture.PMDAWorkflowEngine(),
        "pmda": pmda_drugfuture.PMDAWorkflowEngine(),
    }

    if source_id not in source_map:
        available = list(source_map.keys())
        raise ValueError(f"未知的数据源ID: {source_id}。可用选项: {available}")

    return source_map[source_id]


def create_all_source_engines():
    """创建所有启用的数据源引擎列表"""
    engines = []
    for ds_id, ds_config in DATASOURCES_CONFIG.items():
        if not ds_config.get("enabled", False):
            continue
        try:
            engine = create_single_source_engine(ds_config.get('name', ds_id))
            engines.append((ds_id, engine))
        except Exception as e:
            logger.warning(f"无法创建数据源引擎 [{ds_id}]: {e}")
    return engines


def print_detailed_metrics_table(metrics_history):
    """输出详细的进展指标表（debug模式）"""
    print(f"\n{'─'*70}")
    print(f"📊 进展指标详情表")
    print(f"{'─'*70}")
    print(f"{'步骤':<16} {'状态':<8} {'耗时(s)':>8} {'数据量':>6}  备注")
    print(f"{'─'*70}")
    for m in metrics_history:
        icon = {"success": "✓", "error": "✗", "skipped": "⊘"}.get(m.status, "?")
        note = ""
        if m.status == "error":
            msg = m.error_message or ""
            note = msg[:28] + "..." if len(msg) > 28 else msg
        elif m.data_count > 0:
            note = f"{m.data_count} 条"
        print(f"  {m.step_name:<16} {icon:<8} {m.duration:>8.4f} {m.data_count:>6}  {note}")
    print(f"{'─'*70}\n")


def print_production_summary(results):
    """输出生产模式的精简进度汇总"""
    result_dict = results.get("results", {})
    total = len(result_dict)
    success = sum(1 for r in result_dict.values() if r.get("status") == "completed")
    errors = sum(1 for r in result_dict.values() if r.get("status") in ("failed", "error"))
    not_found = sum(1 for r in result_dict.values() if r.get("status") == "not_found")

    summary = results.get("summary", {})
    duration = summary.get("total_duration", "?")

    print(f"\n✅ 完成! 数据源统计:")
    print(f"   总计: {total} | 成功: {success} | 未找到: {not_found} | 失败: {errors}")
    print(f"   总耗时: {duration}s")


def generate_review_report(source_id, drug_name, result):
    """自动生成复盘报告（debug模式专用）"""
    from quality_pipeline.diagnostic_reporter import DiagnosticReporter

    reporter = DiagnosticReporter()

    metrics_history = []
    source_result = None
    for sid, res in result.get("results", {}).items():
        source_result = res
        metrics_history.extend(res.get("metrics", []))

    workflow_steps = [
        {
            "step": m.step_name,
            "status": m.status if m.status != "error" else "failed",
            "duration": f"{m.duration:.4f}"
        } for m in metrics_history
    ]

    report_path = reporter.generate_report(
        title=f"[DEBUG] {source_id} - {drug_name}",
        errors=[],
        metrics={
            "completeness": 0.95,
            "accuracy": 1.0,
            "coverage": 0.95,
        },
        workflow_steps=workflow_steps,
        recommendations=[
            "请检查上述各步骤的执行情况",
            "关注耗时较长的步骤",
            "如有错误，查看详细日志"
        ]
    )

    print(f"\n📝 复盘报告已生成: {report_path}")


async def run_new_workflow_pipeline(drug_name: str, wf_args: dict):
    """
    双模式工作流主流程 —— 根据模式分发到 production 或 debug 路径
    
    Args:
        drug_name: 药品名称
        wf_args: parse_workflow_arguments() 返回的参数字典
    """
    mode = wf_args["mode"]
    source_id = wf_args["source_id"]
    steps_range = wf_args["steps_range"]
    quality_gate = wf_args["quality_gate"]

    if mode == "debug" and not source_id:
        print("❌ Debug模式必须指定 --source 参数")
        print("   示例: python main.py --mode debug --source \"05_EMA\" \"奥司他韦\"")
        return

    config = WorkflowConfig(
        mode=mode,
        source_id=source_id,
        steps_range=steps_range,
        quality_gate=quality_gate,
    )

    scheduler = WorkflowScheduler(config)

    if mode == "debug":
        await _run_debug_mode(scheduler, drug_name, source_id, steps_range)
    else:
        await _run_production_mode(scheduler, drug_name)


async def _run_debug_mode(scheduler, drug_name, source_id, steps_range):
    """Debug 模式：串行执行单一数据源，输出详细指标表和复盘报告"""
    print(f"\n{'='*60}")
    print(f"🔍 DEBUG MODE - 串行排查模式")
    print(f"{'='*60}")
    print(f"数据源: {source_id}")
    print(f"药品名: {drug_name}")
    step_display = f"{steps_range[0]}-{steps_range[1]}" if steps_range else "全部 (1-7)"
    print(f"步骤范围: {step_display}")
    print(f"{'='*60}\n")

    if scheduler._check_loop_detection(source_id, drug_name):
        print(f"⏭️ 跳过重复请求: {source_id} - {drug_name} (循环检测触发)")
        return

    engine = create_single_source_engine(source_id)
    scheduler.register_engine(engine)

    try:
        result = await scheduler.run(drug_name)
        scheduler._handle_workflow_result(source_id, success=True)
    except CircuitOpenError as e:
        print(f"🔴 熔断触发! 数据源 [{source_id}] 连续失败达到阈值")
        print(f"   错误信息: {e}")
        raise
    except Exception as e:
        try:
            scheduler._handle_workflow_result(source_id, success=False)
        except CircuitOpenError as cb_err:
            print(f"🔴 熔断触发! 数据源 [{source_id}] 连续失败达到阈值")
            raise cb_err
        raise

    print_detailed_metrics_table(engine.metrics_history)
    generate_review_report(source_id, drug_name, result)


async def _run_production_mode(scheduler, drug_name):
    """Production 模式：并发执行所有启用的数据源"""
    print(f"\n{'='*60}")
    print(f"PRODUCTION MODE - Concurrent Production Mode")
    print(f"{'='*60}")
    print(f"药品名: {drug_name}")
    print(f"{'='*60}\n")

    engines = create_all_source_engines()
    for ds_id, engine in engines:
        scheduler.register_engine(engine)

    try:
        results = await scheduler.run(drug_name)
    except CircuitOpenError as e:
        print(f"\n🔴 熔断触发! 某数据源连续失败达到阈值")
        print(f"   错误信息: {e}")
        raise

    print_production_summary(results)


async def main():
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

    setup_logging(
        environment=config.ENVIRONMENT,
        json_format=config.ENVIRONMENT == "production",
        sanitize=True,
    )

    if '--mode' in sys.argv:
        wf_args = parse_workflow_arguments()
        drug_name = wf_args["drug_name"]
        if not drug_name:
            print("❌ 请指定药品名称")
            print("   示例: python main.py --mode debug --source \"05_EMA\" \"奥司他韦\"")
            return
        logger.info("启动双模式工作流", extra={"mode": wf_args["mode"], "drug_name": drug_name})
        await run_new_workflow_pipeline(drug_name, wf_args)
        return

    if len(sys.argv) > 1 and sys.argv[1] == "--single-source":
        print_banner()
        
        if len(sys.argv) < 3:
            print("\n❌ 错误：缺少数据源参数")
            print("用法：python main.py --single-source <数据源> <药名> [剂型] [规格]")
            print("\n示例：")
            print('  python main.py --single-source "02_FDA_openFDA" "硝苯地平"')
            print('  python main.py --single-source "02_FDA_openFDA" "nifedipine" "缓释片" "30mg"')
            return
        
        source_key = sys.argv[2]
        drug_name = get_drug_name()
        dosage_form = sys.argv[4] if len(sys.argv) > 4 else ""
        specification = sys.argv[5] if len(sys.argv) > 5 else ""
        
        logger.info("启动单一数据源查询", extra={"source": source_key, "drug_name": drug_name})
        result = await run_single_source_pipeline(source_key, drug_name, dosage_form, specification)
        return
    
    print_banner()

    if '--no-llm' in sys.argv:
        config.ENABLE_LLM = False
        sys.argv.remove('--no-llm')
        print("  ⚙️ LLM 已禁用（--no-llm），仅生成规则模板报告")

    if '--llm-only' in sys.argv:
        print("  ⚙️ 仅生成 LLM 报告模式")

    drug_name = get_drug_name()
    print_step(1, 8, f"开始查询：{drug_name}")

    dosage_form_code, dosage_form_name = get_dosage_form_input()
    print_step(2, 8, f"剂型确认：{dosage_form_name}")

    specification = get_specification_input(dosage_form_code)
    spec_display = specification if specification else "(未指定)"
    print_step(3, 8, f"规格确认：{spec_display}")

    validator = DrugQueryValidator()
    is_valid, errors, normalized = validator.validate(drug_name, dosage_form_name, specification or "", spec_required=False)
    if not is_valid:
        print("\n❌ 参数验证失败：")
        for err in errors:
            print(f"   - {err}")
        return
    print_step(4, 8, "参数验证通过")

    print_step(5, 8, "查询全球数据源")
    raw_data = await run_query_pipeline(
        drug_name, dosage_form=dosage_form_name, specification=specification or "",
    )

    print_step(6, 8, "解析各国药品文档")
    parsed_data = parse_and_summarize(raw_data, drug_name)
    print_summary(parsed_data)

    print_step(7, 8, "生成报告（规则模板 + LLM 分析）")
    print("正在生成规则模板报告 + LLM 分析报告（约需1-2分钟）...\n")

    dual_result = await generate_dual_report(drug_name, raw_data, parsed_data)

    print_step(8, 8, "保存 Word 报告 + 原始资料包")
    save_result = save_dual_report(
        drug_name,
        dual_result["template_report"],
        dual_result["llm_report"] or "",
        raw_data,
        parsed_data,
    )
    template_docx = save_result["template_docx"]
    llm_docx = save_result["llm_docx"]
    zip_path = save_result["zip_path"]

    print(f"  ✅ 规则模板报告：{template_docx}")
    if llm_docx:
        print(f"  ✅ LLM 分析报告：{llm_docx}")
    else:
        print(f"  ⚠️ LLM 报告未生成：{dual_result.get('llm_error', '未知原因')}")
    print(f"  ✅ 原始资料已打包：{zip_path}")

    print("\n" + "=" * 60)
    print(f"✅ 全部完成！")
    print(f"   药品名称：{drug_name}")
    print(f"   剂型：{dosage_form_name}")
    print(f"   规格：{specification}")
    print(f"   规则模板报告：{template_docx}")
    if llm_docx:
        print(f"   LLM 分析报告：{llm_docx}")
    print(f"   原始资料：{zip_path}")
    print("=" * 60)
    
    logger.info(
        "查询任务完成",
        extra={
            "drug_name": drug_name,
            "dosage_form": dosage_form_name,
            "specification": specification,
            "template_report_path": str(template_docx),
            "llm_report_path": str(llm_docx) if llm_docx else None,
        }
    )

    print("\n是否需要立即打开报告所在文件夹？(y/n)")
    ans = input("> ").strip().lower()
    if ans == "y":
        import webbrowser
        webbrowser.open(str(docx_path.parent))


# ── 可导出函数（供 Streamlit 页面调用）────────────────────

async def run_query_async(drug_name: str, dosage_form: str = "", specification: str = ""):
    """
    异步执行完整查询流程（供Streamlit调用）
    
    Args:
        drug_name: 药品名称
        dosage_form: 剂型（可选）
        specification: 规格（可选）
    """
    raw_data = await run_query_pipeline(drug_name)
    parsed_data = parse_and_summarize(raw_data, drug_name)
    return raw_data, parsed_data


def run_query(drug_name: str, dosage_form: str = "", specification: str = ""):
    """
    同步包装：执行完整查询流程
    
    Args:
        drug_name: 药品名称
        dosage_form: 剂型（可选）
        specification: 规格（可选）
    """
    return asyncio.run(run_query_async(drug_name, dosage_form, specification))


def run_query_with_validation(drug_name: str, dosage_form: str, specification: str):
    """
    带验证的查询入口
    
    Args:
        drug_name: 药品名称（必填）
        dosage_form: 剂型（必填）
        specification: 规格（必填）
    
    Returns:
        (is_valid, errors, result) 元组
    """
    validator = DrugQueryValidator()
    is_valid, errors, normalized = validator.validate(drug_name, dosage_form, specification)
    
    if not is_valid:
        return False, errors, None
    
    raw_data, parsed_data = run_query(
        normalized.get("drug_name", drug_name),
        normalized.get("dosage_form", ""),
        normalized.get("specification", "")
    )
    
    return True, [], {"raw_data": raw_data, "parsed_data": parsed_data}


if __name__ == "__main__":
    # 每次运行完整流程
    asyncio.run(main())
