"""Offline regressions for dispatch and product context.

Load the actual orchestration functions without importing browser engines,
database stores, or LLM clients; all external work is replaced by async fakes.
"""
import ast
import asyncio
import inspect
import logging
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import List
from unittest.mock import AsyncMock, Mock

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_functions(filename, names, namespace):
    tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
    functions = [node for node in tree.body
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and node.name in names]
    for node in functions:
        node.decorator_list = []
    exec(compile(ast.Module(body=functions, type_ignores=[]), filename, "exec"), namespace)
    return namespace


@pytest.fixture
def pipeline():
    configs = {
        "fda": {"name": "FDA (openFDA)", "result_key": "fda",
                "source_module": "sources.fda_drugs", "enabled": True, "order": 1},
        "clinical": {"name": "CDE Clinical", "result_key": "cde_trials",
                     "source_module": "sources.cde", "enabled": True, "order": 2},
    }
    providers = {key: AsyncMock(return_value={"status": "success"}) for key in configs}

    async def safe_query(name, fn, drug, **kwargs):
        return await fn(drug)

    ns = {
        "asyncio": asyncio, "inspect": inspect, "List": List,
        "logger": logging.getLogger(__name__), "DATASOURCES_CONFIG": configs,
        "get_enabled_datasources": lambda: list(configs.values()),
        "get_datasource_query_fn": providers.get,
        "set_log_context": Mock(), "clear_log_context": Mock(),
        "_update_source_status": Mock(), "safe_query": safe_query,
        "_QUALITY_SCORING_AVAILABLE": False, "_INTEGRITY_AVAILABLE": False,
        "save_results_to_sources_data": Mock(return_value=[]),
        "MAX_CONCURRENT_REQUESTS": 10, "QUERY_TIMEOUT_SECONDS": 45,
        "label_parser": SimpleNamespace(parse_ema_smpc=Mock(), parse_pmda_if=Mock()),
        "review_parser": SimpleNamespace(parse_fda_review=Mock()),
        "clinical_parser": SimpleNamespace(parse_cde_trials=Mock(return_value={"count": 1})),
    }
    load_functions("llm_integration.py", {"_retrieval_state"}, ns)
    load_functions("main.py", {"source_progress_state", "prepare_source_query", "run_query_pipeline", "parse_and_summarize"}, ns)
    return ns, providers


@pytest.mark.asyncio
async def test_partial_coverage_finishes_progress_without_mutating_source_status(pipeline):
    ns, providers = pipeline
    providers["fda"].return_value = {"status": "success", "coverage": {"search_complete": False}}
    result = await ns["run_query_pipeline"]("drug", save_db=False)
    assert result["FDA (openFDA)"]["status"] == "success"
    assert any(call.args[1:3] == ("FDA (openFDA)", "partial") for call in ns["_update_source_status"].call_args_list)
    assert result["reference_library"]["document_state"] == "metadata_only"


@pytest.mark.asyncio
async def test_interface_monitor_keeps_raw_success_while_progress_is_partial(pipeline):
    ns, providers = pipeline
    monitor = SimpleNamespace(record_query=Mock())
    ns.update(_QUALITY_SCORING_AVAILABLE=True, get_source_health_monitor=lambda: monitor,
              get_quality_scorer=lambda: Mock(), SOURCE_KEY_MAPPING={"FDA (openFDA)": "fda", "CDE Clinical": "clinical"})
    providers["fda"].return_value = {"status": "success", "coverage": {"search_complete": False}}
    result = await ns["run_query_pipeline"]("drug", save_db=False)
    assert result["FDA (openFDA)"]["status"] == "success"
    assert any(call.kwargs.get("source_id") == "fda" and call.kwargs.get("status") == "success" for call in monitor.record_query.call_args_list)
    assert any(call.args[1:3] == ("FDA (openFDA)", "partial") for call in ns["_update_source_status"].call_args_list)


def test_health_canada_actual_display_names_use_canonical_monitor_key():
    tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "SOURCE_KEY_MAPPING" for target in node.targets))
    mapping = ast.literal_eval(assignment.value)
    assert {mapping[key] for key in ("13_HealthCanada", "HealthCanada", "Health Canada")} == {"health_canada"}


@pytest.mark.asyncio
async def test_config_dicts_dispatch_all_sources(pipeline):
    ns, providers = pipeline
    result = await ns["run_query_pipeline"]("metformin", save_db=False)
    assert set(result) == {"FDA (openFDA)", "CDE Clinical", "reference_library"}
    assert result["reference_library"]["document_state"] == "metadata_only"
    assert result["reference_library"]["query_context"]["drug_name"] == "metformin"
    for provider in providers.values():
        provider.assert_awaited_once_with("metformin")


@pytest.mark.asyncio
@pytest.mark.parametrize("selected", [["clinical"], ["cde_trials"]])
async def test_source_id_and_result_alias_select_only_requested_source(pipeline, selected):
    ns, providers = pipeline
    result = await ns["run_query_pipeline"]("metformin", save_db=False, selected_sources=selected)
    assert set(result) == {"CDE Clinical", "reference_library"}
    assert result["reference_library"]["document_state"] == "metadata_only"
    assert result["reference_library"]["query_context"]["drug_name"] == "metformin"
    providers["fda"].assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_selection_cannot_expand_to_all_sources(pipeline):
    ns, providers = pipeline
    with pytest.raises(ValueError, match="unknown"):
        await ns["run_query_pipeline"]("metformin", save_db=False, selected_sources=["unknown"])
    for provider in providers.values():
        provider.assert_not_awaited()


@pytest.mark.asyncio
async def test_unimplemented_product_filters_are_visible(pipeline):
    ns, _ = pipeline
    result = await ns["run_query_pipeline"](
        "metformin", save_db=False, dosage_form="extended-release tablet", specification="500 mg",
    )
    context = result["FDA (openFDA)"]["query_context"]
    assert context["dosage_form"] == "extended-release tablet"
    assert context["specification"] == "500 mg"
    assert context["unsupported_filters"] == ["dosage_form", "specification"]
    assert context["product_match_verified"] is False


@pytest.mark.asyncio
async def test_supported_filters_are_forwarded_without_claiming_validation(pipeline):
    ns, _ = pipeline
    seen = []

    async def provider(drug, dosage_form="", specification=""):
        seen.append((drug, dosage_form, specification))
        return {"status": "success"}

    query = ns["prepare_source_query"](provider, "tablet", "500 mg")
    result = await query("metformin")
    assert seen == [("metformin", "tablet", "500 mg")]
    assert result["query_context"]["unsupported_filters"] == []
    assert result["query_context"]["product_match_verified"] is False


def test_source_display_names_reach_parsers(pipeline):
    ns, _ = pipeline
    result = ns["parse_and_summarize"]({
        "FDA (openFDA)": {"status": "success", "brand_name": "Example"},
        "CDE Clinical": {"status": "success", "registrations": [{"reg_no": "CTR1"}]},
    }, "metformin")
    assert result["fda_label"]["brand_name"] == "Example"
    assert result["cde_trials"]["count"] == 1
    assert "fda_review" not in result


def test_failed_source_is_not_relabelled_as_parsed_success(pipeline):
    ns, _ = pipeline
    assert ns["parse_and_summarize"]({"FDA (openFDA)": {"status": "error"}}, "drug") == {}


@pytest.mark.asyncio
async def test_advanced_route_keeps_drug_and_product_fields_separate():
    tasks, executor = {}, Mock()
    ns = {
        "QueryRequest": object, "TaskResponse": SimpleNamespace,
        "_get_globals": lambda: (tasks, executor), "sanitize_input": lambda value, _: value,
        "config": SimpleNamespace(MAX_QUERY_LENGTH=200), "uuid": uuid, "time": time,
        "record_task_created": Mock(), "run_pipeline_sync": Mock(),
    }
    load_functions("routes/query.py", {"query_advanced"}, ns)
    request = SimpleNamespace(drug_name="Metformin", dosage_form="tablet",
                              specification="500mg", selected_datasources=["fda"])
    await ns["query_advanced"](request)
    args, kwargs = executor.submit.call_args
    assert args[1] == "metformin"
    assert args[3] == ["fda"]
    assert kwargs == {"dosage_form": "tablet", "specification": "500mg"}
