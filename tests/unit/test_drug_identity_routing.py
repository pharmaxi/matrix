"""No-network execution of actual ingredient-name dispatch and failure paths.

These tests verify query behaviour, not medical/product identity or approval.
Provider fakes never retrieve or claim a real market product.
"""

import ast
import asyncio
import concurrent.futures
import inspect
import json
import logging
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import drug_identity as identity

ROOT = Path(__file__).resolve().parents[2]


def load_actual(filename, names, namespace):
    tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
    nodes = [node for node in tree.body
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    assert {node.name for node in nodes} == names
    for node in nodes:
        node.decorator_list = []
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, "exec"), namespace)
    return namespace


def configured_sources():
    tree = ast.parse((ROOT / "config.py").read_text(encoding="utf-8"))
    row = next(node for node in tree.body if isinstance(node, ast.AnnAssign)
               and isinstance(node.target, ast.Name) and node.target.id == "DATASOURCES_CONFIG")
    # Only the enabled switches are environment-derived; names/modules are the
    # literal current production configuration and do not initialize providers.
    row.value = ast.fix_missing_locations(row.value)
    return eval(compile(ast.Expression(row.value), "config.py", "eval"),
                {"ENABLE_ICH_M13A": False, "ENABLE_HEALTH_CANADA": True})


@pytest.fixture
def preparation():
    return load_actual("main.py", {"prepare_source_query"},
                       {"inspect": inspect, "DATASOURCES_CONFIG": configured_sources()})["prepare_source_query"]


@pytest.mark.parametrize("source", ["fda", "fda_guid", "fda_review", "ema", "pubmed", "dailymed", "health_canada"])
def test_official_sodium_name_routes_to_english_candidate_with_trace(source):
    context = identity.route_source_query("华法林钠", source)
    assert context["routed_query"] == "warfarin sodium"
    assert context["requested_name"] == "华法林钠"
    assert context["route_status"] == "source_backed_name_candidate"
    assert context["query_scope"] == "source_backed_ingredient_query_candidate"
    assert context["name_sources"][0]["locator"]
    assert context["name_sources"][0]["url"].startswith("https://pharm.ncmi.cn/")
    assert context["name_sources"][0]["original_sha256"] is None
    assert context["name_sources"][0]["native_acquisition_state"] == "access_failed"
    assert context["salt_match_verified"] is context["product_identity_verified"] is False
    assert context["human_review"] == "not_performed"


@pytest.mark.parametrize("source", ["nmpa", "cde_trials", "cde_yzxpj", "cde_reflisted"])
def test_china_keeps_or_routes_to_chinese_and_never_adds_tablet(source):
    for name in ("华法林钠", "WARFARIN SODIUM"):
        context = identity.route_source_query(name, source)
        assert context["routed_query"] == "华法林钠"
        assert context["requested_name"] == name
        assert context["query_language"] == "zh"


def test_pmda_is_moiety_candidate_and_never_substitutes_potassium():
    context = identity.route_source_query("华法林钠", "pmda")
    assert context["routed_query"] == "ワルファリン"
    assert context["route_status"] == "active_moiety_candidate"
    assert context["query_scope"] == "active_moiety"
    assert context["name_relation_verified"] is False
    assert "sodium_product_in_japan" in context["unresolved"]
    assert "钾盐" in context["note"]
    assert context["name_sources"][-1]["retrieval_level"] == "official_html_selected_sections"


@pytest.mark.parametrize("name", ["未登记的药名", "  MiXeD Unknown  ", "华法林钾", "warfarin potassium",
                                 "ワルファリンカリウム", "warfarin", "华法林", "华法林钠胶囊",
                                 "华法林钠 3 mg", "华法林钠+阿司匹林", "warfarin sodium/aspirin",
                                 "Janumet", "sitagliptin+metformin", "沙库巴曲缬沙坦"])
@pytest.mark.parametrize("source", ["fda", "pmda", "nmpa"])
def test_unbacked_salts_combinations_brands_and_formulations_keep_exact_input(name, source):
    context = identity.route_source_query(name, source)
    assert context["routed_query"] == name
    assert context["route_status"] == "unresolved"
    assert context["query_scope"] == "original_input"
    assert context["name_relation_verified"] is False


def test_legacy_inn_candidate_is_reused_but_cannot_enable_routing():
    context = identity.route_source_query("二甲双胍", "fda")
    assert context["legacy_name_candidate"] == "metformin"
    assert context["legacy_name_candidate_status"] == "unverified_not_routed"
    assert context["routed_query"] == "二甲双胍"


def test_index_only_name_evidence_cannot_rewrite_query(monkeypatch):
    monkeypatch.setitem(identity._SODIUM_NAME_SOURCE, "retrieval_level", "search_index_only")
    context = identity.route_source_query("华法林钠", "fda")
    assert context["routed_query"] == "华法林钠"
    assert context["route_status"] == "unresolved"
    assert context["name_sources"][0]["retrieval_level"] == "search_index_only"


def test_cli_does_not_lowercase_original_drug_input(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", "MiXeD Unknown"])
    ns = load_actual("main.py", {"get_drug_name"}, {})
    assert ns["get_drug_name"]() == "MiXeD Unknown"


def test_component_index_hit_alone_cannot_enable_ingredient_mapping(monkeypatch):
    monkeypatch.setitem(identity._FDA_COMPONENT_SOURCE, "retrieval_level", "search_index_only")
    context = identity.route_source_query("华法林钠", "fda")
    assert context["routed_query"] == "华法林钠" and context["route_status"] == "unresolved"


def test_japanese_index_hit_cannot_enable_moiety_translation(monkeypatch):
    monkeypatch.setitem(identity._PMDA_MOIETY_SOURCE, "retrieval_level", "search_index_only")
    context = identity.route_source_query("华法林钠", "pmda")
    assert context["routed_query"] == "华法林钠" and context["route_status"] == "unresolved"
    assert context["query_language"] == "zh"
    assert "source_specific_name" in context["unresolved"]


def test_target_language_is_not_claimed_as_language_of_an_unresolved_query():
    context = identity.route_source_query("未知药名", "fda")
    assert context["source_language"] == "en"
    assert context["query_language"] == "und"


@pytest.mark.asyncio
async def test_only_explicitly_paired_tablet_name_keeps_its_unapplied_form(preparation):
    provider = AsyncMock(return_value={"status": "success"})
    query = preparation(provider, source_name="fda")
    bare = await query("华法林钠")
    tablet = await query("华法林钠片")
    assert bare["query_context"]["dosage_form"] == ""
    assert "dosage_form_from_name" not in bare["query_context"]
    assert tablet["query_context"]["requested_name"] == "华法林钠片"
    assert tablet["query_context"]["routed_query"] == "warfarin sodium"
    assert tablet["query_context"]["dosage_form_from_name"] == "tablet"
    assert tablet["query_context"]["unsupported_filters"] == ["dosage_form_from_name"]
    assert tablet["query_context"]["formulation_match_verified"] is False


@pytest.mark.asyncio
async def test_actual_main_dispatch_uses_source_config_and_keeps_filters(preparation):
    provider = AsyncMock(return_value={"status": "success", "query_context": {"native_query": "kept"}})
    result = await preparation(provider, "缓释片", "3 mg", source_name="FDA (openFDA)")("华法林钠")
    provider.assert_awaited_once_with("warfarin sodium")
    assert result["source_query_context"] == {"native_query": "kept"}
    context = result["query_context"]
    assert context["source_id"] == "fda"
    assert context["dosage_form"] == "缓释片" and context["specification"] == "3 mg"
    assert context["unsupported_filters"] == ["dosage_form", "specification"]
    assert context["product_match_verified"] is False


@pytest.mark.asyncio
async def test_supported_filters_and_explicit_alias_are_preserved(preparation):
    seen = []

    async def supported(drug, drug_name_cn="", dosage_form="", specification=""):
        seen.append((drug, drug_name_cn, dosage_form, specification))
        return {"status": "not_found"}

    result = await preparation(supported, "片剂", "3 mg", "cde_trials")("warfarin sodium", drug_name_cn="华法林钠")
    assert seen == [("华法林钠", "华法林钠", "片剂", "3 mg")]
    assert result["query_context"]["caller_alias_status"] == "matches_source_backed_name"
    assert result["query_context"]["unsupported_filters"] == []


@pytest.mark.asyncio
async def test_conflicting_alias_blocks_only_provider_branch(preparation):
    provider = AsyncMock()
    result = await preparation(provider, source_name="cde_trials")("warfarin sodium", drug_name_cn="华法林钾")
    provider.assert_not_awaited()
    assert result["status"] == "error" and result["error_type"] == "identity_conflict"
    assert result["query_context"]["requested_name_cn"] == "华法林钾"
    assert result["query_context"]["caller_alias_forwarded"] is False


@pytest.fixture
def server_query(monkeypatch, preparation):
    monkeypatch.setitem(sys.modules, "main", SimpleNamespace(prepare_source_query=preparation))
    entries = {}

    async def get_cached(key):
        return entries.get(key), key in entries

    async def set_cached(key, value, **kwargs):
        entries[key] = value

    cache = SimpleNamespace(get_async=AsyncMock(side_effect=get_cached), set_async=AsyncMock(side_effect=set_cached))
    breaker = SimpleNamespace(can_execute=Mock(return_value=True), _record_success=Mock(), _record_failure=Mock(),
                              get_retry_after=Mock(return_value=10))
    ns = {"asyncio": asyncio, "json": json, "logger": logging.getLogger(__name__),
          "get_cache_manager": lambda: cache, "get_source_circuit_breaker": lambda _: breaker,
          "record_cache_hit": Mock(), "record_cache_miss": Mock(), "SERVER_MAX_CONCURRENT": 2,
          "SERVER_QUERY_TIMEOUT": 0.01, "config": SimpleNamespace(CACHE_TTL=60)}
    load_actual("server.py", {"safe_server_query"}, ns)
    return ns["safe_server_query"], cache, breaker


@pytest.mark.asyncio
async def test_cache_retains_exact_input_trace_across_equivalent_names(server_query):
    query, cache, _ = server_query
    provider = AsyncMock(return_value={"status": "success"})
    for name in ("华法林钠", "Warfarin Sodium", "warfarin sodium", "华法林钠"):
        result = await query("FDA (openFDA)", provider, name)
        assert result["query_context"]["requested_name"] == name
        assert result["query_context"]["routed_query"] == "warfarin sodium"
    assert provider.await_count == 3
    assert len({call.args[0] for call in cache.set_async.await_args_list}) == 3
    assert all(call.args[0].startswith("query:v3:") for call in cache.set_async.await_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "exception", "non_object", "circuit_open"])
async def test_server_failure_paths_keep_route_and_unsupported_filters(server_query, failure):
    query, _, breaker = server_query

    async def provider(drug):
        if failure == "timeout":
            await asyncio.sleep(0.1)
        if failure == "exception":
            raise ValueError("offline synthetic failure")
        return "bad result"

    if failure == "circuit_open":
        breaker.can_execute.return_value = False
    result = await query("PMDA", provider, "华法林钠", dosage_form="片剂", specification="3 mg")
    assert result["status"] == "error"
    assert result["query_context"]["routed_query"] == "ワルファリン"
    assert result["query_context"]["route_status"] == "active_moiety_candidate"
    assert result["query_context"]["unsupported_filters"] == ["dosage_form", "specification"]


@pytest.mark.asyncio
async def test_conflict_does_not_count_as_source_circuit_failure(server_query):
    query, cache, breaker = server_query
    provider = AsyncMock()
    result = await query("CDE 临床试验", provider, "warfarin sodium", drug_name_cn="华法林钾")
    assert result["error_type"] == "identity_conflict"
    provider.assert_not_awaited()
    breaker.can_execute.assert_not_called()
    breaker._record_failure.assert_not_called()
    cache.set_async.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "exception"])
async def test_actual_cli_timeout_and_exception_retain_route_context(preparation, failure):
    async def invoke(name, fn, drug):
        if failure == "timeout":
            raise asyncio.TimeoutError()
        raise ValueError("offline synthetic failure")

    ns = {"asyncio": asyncio, "logger": logging.getLogger(__name__), "semaphore": asyncio.Semaphore(1),
          "query_with_retry": invoke, "config": SimpleNamespace(get_datasource_timeout=lambda _: 1)}
    load_actual("main.py", {"safe_query"}, ns)
    fn = preparation(AsyncMock(), "片剂", "3 mg", "pmda")
    result = await ns["safe_query"]("PMDA", fn, "华法林钠")
    assert result["status"] == "error"
    assert result["query_context"]["routed_query"] == "ワルファリン"
    assert result["query_context"]["unsupported_filters"] == ["dosage_form", "specification"]


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ["query_drug", "query_advanced"])
@pytest.mark.parametrize("name", ["WARFARIN SODIUM", "warfarin potassium", "Janumet", "MiXeD Unknown"])
async def test_actual_web_routes_preserve_original_case_and_combination_names(route, name):
    tasks, executor = {}, Mock()
    ns = {"QueryRequest": object, "TaskResponse": SimpleNamespace, "Query": lambda default, **_: default,
          "_get_globals": lambda: (tasks, executor), "sanitize_input": lambda value, _: value.strip(),
          "config": SimpleNamespace(MAX_QUERY_LENGTH=200), "uuid": uuid, "time": time,
          "record_task_created": Mock(), "update_active_tasks": Mock(), "run_pipeline_sync": Mock(),
          "logger": logging.getLogger(__name__), "concurrent": concurrent}
    load_actual("routes/query.py", {route, "validate_query_params"}, ns)
    request = SimpleNamespace(drug_name=name, dosage_form="tablet", specification="3 mg", selected_datasources=["fda"])
    response = await ns[route](request)
    assert executor.submit.call_args.args[1] == name
    assert tasks[response.task_id]["drug_name"] == name
    validation = await ns["validate_query_params"](name, "tablet", "3 mg")
    assert validation["normalized"]["drug_name"] == name
