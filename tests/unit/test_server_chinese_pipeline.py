"""Offline execution tests for Web query, Chinese-report and export boundaries.

Compile actual functions from their source AST to avoid application startup,
Windows stdout changes, persistent task databases and provider initialization.
External queries/models are fakes; export branches write only pytest temp files.
"""

import ast
import asyncio
import hashlib
import inspect
import json
import logging
import os
import secrets
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import List
from unittest.mock import AsyncMock, Mock

import pytest


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_MEMBERS = {
    "raw_data.json", "parsed_data.json", "translation_audit.json", "runtime_candidate_ledger.json",
    "runtime_candidate_bilingual.md", "runtime_candidate_manifest.json",
}


async def candidate_reports(drug_name, raw, parsed, reports):
    """Use the real S6 audit/ledger contract; only provider/report text is fake."""
    from runtime_candidate_ledger import build_runtime_candidate_ledger
    from translation_quality import translate_payloads
    _, _, audit = await translate_payloads({k: v for k, v in raw.items() if k != "reference_library"}, parsed)
    candidate_raw = dict(raw)
    candidate_raw["reference_library"] = raw.get("reference_library")
    reports.update(translation_audit=audit, reference_library=candidate_raw["reference_library"],
                   runtime_candidate_ledger=build_runtime_candidate_ledger(drug_name, candidate_raw, parsed, audit))
    return reports


def assert_candidate_package(path, raw, parsed, reports, report_member, report_bytes):
    """Read every fixed member and verify this run's report and evidence bytes."""
    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == CANDIDATE_MEMBERS | {report_member}
        assert archive.read(report_member) == report_bytes
        expected_raw = dict(raw)
        expected_raw["reference_library"] = reports.get("reference_library")
        assert json.loads(archive.read("raw_data.json")) == expected_raw
        assert json.loads(archive.read("parsed_data.json")) == parsed
        assert json.loads(archive.read("translation_audit.json")) == reports["translation_audit"]
        ledger = json.loads(archive.read("runtime_candidate_ledger.json"))
        assert ledger == reports["runtime_candidate_ledger"]
        assert ledger["coverage"]["clinical_claims_created"] == 0
        assert ledger["medical_approval"] is False and ledger["human_approved"] is False
        assert all(unit["status"] == "candidate" and unit["human_approved"] is False for unit in ledger["units"])
        manifest = json.loads(archive.read("runtime_candidate_manifest.json"))
        assert manifest["generated_report_included"] is True
        assert manifest["medical_approval"] is False and manifest["human_approved"] is False
        assert {item["path"] for item in manifest["members"]} == set(archive.namelist()) - {"runtime_candidate_manifest.json"}
        for member in manifest["members"]:
            assert member["sha256"] == hashlib.sha256(archive.read(member["path"])).hexdigest()


def load_actual_functions(filename, names, namespace, constants=()):
    tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
    selected = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            node.decorator_list = []
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in constants for target in node.targets
        ):
            selected.append(node)
    found = {node.name for node in selected if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert found == set(names), "Tests must execute the named production functions"
    exec(compile(ast.Module(body=selected, type_ignores=[]), filename, "exec"), namespace)
    return namespace


class FakeTaskStore:
    def __init__(self):
        self.records = {}
        self.updates = []

    def update(self, task_id, **values):
        self.updates.append((task_id, values.copy()))
        self.records.setdefault(task_id, {}).update(values)

    def __getitem__(self, task_id):
        return self.records[task_id]


@pytest.fixture
def safe_query(monkeypatch):
    preparation = load_actual_functions("main.py", {"prepare_source_query"}, {"inspect": inspect})
    monkeypatch.setitem(sys.modules, "main", SimpleNamespace(prepare_source_query=preparation["prepare_source_query"]))
    entries = {}

    async def get_cached(key):
        return entries.get(key), key in entries

    async def set_cached(key, value, **kwargs):
        entries[key] = value

    cache = SimpleNamespace(get_async=AsyncMock(side_effect=get_cached), set_async=AsyncMock(side_effect=set_cached))
    breaker = SimpleNamespace(can_execute=Mock(return_value=True), _record_success=Mock(), _record_failure=Mock())
    namespace = {
        "asyncio": asyncio, "json": json, "logger": logging.getLogger(__name__),
        "get_cache_manager": lambda: cache, "get_source_circuit_breaker": lambda _: breaker,
        "record_cache_hit": Mock(), "record_cache_miss": Mock(),
        "SERVER_MAX_CONCURRENT": 3, "SERVER_QUERY_TIMEOUT": 1,
        "config": SimpleNamespace(CACHE_TTL=60),
    }
    load_actual_functions("server.py", {"safe_server_query"}, namespace)
    return namespace, cache, breaker


@pytest.mark.asyncio
async def test_product_form_and_strength_are_forwarded_and_isolate_cache_entries(safe_query):
    ns, cache, breaker = safe_query
    calls = []

    async def provider(drug, dosage_form="", specification=""):
        calls.append((drug, dosage_form, specification))
        return {"status": "success", "requested": [dosage_form, specification]}

    query = ns["safe_server_query"]
    for form, strength in [("tablet", "10 mg"), ("extended-release tablet", "10 mg"), ("tablet", "20 mg")]:
        result = await query("FDA", provider, "Drug", dosage_form=form, specification=strength)
        assert result["requested"] == [form, strength]
        assert result["query_context"]["forwarded_filters"] == ["dosage_form", "specification"]
    await query("FDA", provider, "Drug", dosage_form="tablet", specification="10 mg")
    assert calls == [("Drug", "tablet", "10 mg"), ("Drug", "extended-release tablet", "10 mg"),
                     ("Drug", "tablet", "20 mg")]
    assert len({call.args[0] for call in cache.set_async.await_args_list}) == 3
    assert cache.set_async.await_count == breaker._record_success.call_count == 3
    ns["record_cache_hit"].assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("returned", [{"status": "error"}, {"status": "blocked"},
                                      {"status": "unknown"}, "invalid non-object result"])
async def test_failed_provider_results_are_neither_cached_nor_counted_success(safe_query, returned):
    ns, cache, breaker = safe_query
    provider = AsyncMock(return_value=returned)
    result = await ns["safe_server_query"]("FDA", provider, "drug")
    assert result["status"] != "success"
    cache.set_async.assert_not_awaited()
    breaker._record_success.assert_not_called()
    breaker._record_failure.assert_called_once()


@pytest.fixture
def web_pipeline(monkeypatch, tmp_path):
    tasks = FakeTaskStore()
    configs = {"fda": {"name": "FDA (openFDA)", "result_key": "fda",
                       "enabled": True, "source_module": "sources.fda_drugs"}}
    config = SimpleNamespace(DATASOURCES_CONFIG=configs, ENABLE_LLM=False, OUTPUT_DIR=tmp_path, CACHE_DIR=tmp_path / "cache",
                             get_enabled_datasources=lambda: list(configs.values()),
                             get_datasource_query_fn=Mock(return_value=AsyncMock()))
    parsed = {"fda_label": {"translated_test_marker": "解析数据已定义"}}
    parse = Mock(return_value=parsed)
    main = SimpleNamespace(_init_sources_progress=Mock(return_value=[]), _update_source_status=Mock(),
                           parse_and_summarize=parse)
    long_report = "# 完整中文调研\n\n" + "完整译文与追溯信息。" * 6000 + "\nEND-完整尾段"
    reports = {"template_report": long_report, "llm_report": None, "llm_status": "disabled",
               "translation_audit": {"status": "unverified", "source": "current task"}}
    async def prepare_reports(drug_name, raw, current_parsed, **kwargs):
        return await candidate_reports(drug_name, raw, current_parsed, reports)

    dual = AsyncMock(side_effect=prepare_reports)
    docx_path = tmp_path / "report.docx"
    docx_path.write_bytes(b"offline export fixture")
    exporter = Mock(return_value={"template_docx": docx_path, "llm_docx": None})
    for name, module in {
        "config": config, "main": main,
        "task_queue_persistent": SimpleNamespace(PersistentTaskQueue=lambda *a, **k: {}),
        "report_generator": SimpleNamespace(save_dual_report=exporter),
        "metrics": SimpleNamespace(record_task_completed=Mock()),
        "data_quality_validator": SimpleNamespace(
            validate_all_datasources=Mock(return_value={}), format_validation_log=Mock(return_value="offline"),
            generate_quality_report=Mock(return_value=SimpleNamespace(overall_score=0, to_dict=lambda: {"test": True}))),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    persistence = SimpleNamespace(
        ensure_sources_dir=Mock(return_value=tmp_path), save_json_data=Mock(return_value=None),
        get_source_path=Mock(return_value=tmp_path / "source.json"), save_metadata=Mock(return_value=None),
        update_readme_index=Mock(return_value=None),
    )
    ns = {
        "asyncio": asyncio, "json": json, "time": time, "List": List, "Path": Path,
        "logger": logging.getLogger(__name__), "config": config, "tasks": tasks,
        "data_persistence": persistence, "SERVER_MAX_CONCURRENT": 2,
        "safe_server_query": AsyncMock(return_value={"status": "success", "body": "Current task original evidence"}),
        "generate_dual_report": dual, "_check_llm_rate_limit": AsyncMock(return_value=False),
        "save_report": Mock(side_effect=RuntimeError("fallback export failed")),
        "traceback": SimpleNamespace(print_exc=Mock()),
    }
    load_actual_functions("llm_integration.py", {"_retrieval_state"}, ns)
    load_actual_functions("server.py", {"run_pipeline_sync"}, ns)
    return SimpleNamespace(ns=ns, tasks=tasks, parse=parse, parsed=parsed, dual=dual, exporter=exporter,
                           reports=reports, long_report=long_report, config=config)


def test_main_web_uses_current_parsed_data_and_shared_chinese_pipeline_without_truncation(web_pipeline):
    fx = web_pipeline
    result = fx.ns["run_pipeline_sync"]("drug", "task-1", ["fda"], dosage_form="tablet", specification="10 mg")
    assert result["status"] == "DONE"
    fx.parse.assert_called_once_with(result["data"], "drug")
    fx.dual.assert_awaited_once_with("drug", result["data"], fx.parsed, allow_llm=False)
    assert len(result["report_text"]) > 50000
    assert result["report_text"] == fx.long_report
    assert result["report_text"].endswith("END-完整尾段")
    assert result["translation_audit"] == fx.reports["translation_audit"]
    assert fx.exporter.call_args.args == ("drug", fx.long_report, "", result["data"], fx.parsed)
    assert result["query_context"] == {"dosage_form": "tablet", "specification": "10 mg"}
    query_kwargs = fx.ns["safe_server_query"].await_args.kwargs
    assert query_kwargs == {"dosage_form": "tablet", "specification": "10 mg"}
    assert fx.tasks["task-1"]["result"]["report_text"] == fx.long_report
    assert result["runtime_candidate_ledger"] == fx.reports["runtime_candidate_ledger"]
    ledger = result["runtime_candidate_ledger"]
    assert ledger["coverage"]["clinical_claims_created"] == 0
    assert ledger["human_approved"] is False and ledger["medical_approval"] is False
    assert any(unit["original_text"] == result["data"]["fda"]["body"] for unit in ledger["units"])
    binding = result["runtime_report_binding"]
    assert binding["path"] == str(Path(result["report_path"]).resolve())
    assert binding["member"] == "report.docx"
    assert binding["sha256"] == hashlib.sha256(Path(result["report_path"]).read_bytes()).hexdigest()


def test_web_export_failure_marks_error_and_cannot_report_done(web_pipeline):
    fx = web_pipeline
    fx.exporter.side_effect = OSError("primary export failed")
    result = fx.ns["run_pipeline_sync"]("drug", "export-error", ["fda"])
    assert result["status"] == "ERROR"
    assert "报告导出失败" in result["error_detail"]
    assert fx.tasks["export-error"]["status"] == "ERROR"
    assert not any(update.get("status") == "DONE" for _, update in fx.tasks.updates)
    fx.ns["save_report"].assert_called_once()


def test_unknown_web_source_does_not_expand_to_all_providers(web_pipeline):
    fx = web_pipeline
    result = fx.ns["run_pipeline_sync"]("drug", "invalid-source", ["does-not-exist"])
    assert result["status"] == "ERROR"
    assert "does-not-exist" in result["error_detail"]
    fx.config.get_datasource_query_fn.assert_not_called()
    fx.ns["safe_server_query"].assert_not_awaited()
    fx.parse.assert_not_called()
    fx.dual.assert_not_awaited()


@pytest.fixture
def report_route(monkeypatch, tmp_path):
    raw = {"fda": {"status": "success", "body": "Original evidence", "dose": "10 mg"},
           "new_source": {"status": "partial", "note": "Original key must be archived"}}
    parsed = {"fda_label": {"dose": "10 mg", "body": "原始解析内容"}}
    markdown = "# 中文调研报告\n\n" + "完整原文及中文追溯。" * 5000 + "\nEND-译文末段"
    task = SimpleNamespace(drug_name="drug", fmt="markdown", include_llm_report=False,
                           client_ip="offline-test", status="pending", file_path=None)
    updates = []

    def update_task(task_id, **values):
        updates.append(values.copy())
        for key, value in values.items():
            setattr(task, key, value)

    sources_ns = {
        "Path": Path, "json": json, "zipfile": zipfile, "hashlib": hashlib,
        "datetime": datetime, "config": SimpleNamespace(VERSION="offline-test"),
    }
    load_actual_functions(
        "report_generator.py",
        {"_create_sources_zip", "_source_data", "_source_checksum", "_source_fetch_time", "_extract_first_url"},
        sources_ns, constants={"SOURCE_ALIASES"},
    )
    source_zip = Mock(wraps=sources_ns["_create_sources_zip"])
    generated_dir = tmp_path / "output" / "generated"
    generated_dir.mkdir(parents=True)
    docx_path = generated_dir / "report.docx"
    docx_path.write_bytes(b"offline docx content")
    zip_path = generated_dir / "sources.zip"
    sources_ns["_create_sources_zip"]("drug", raw, zip_path)
    generated = SimpleNamespace(output_dir=generated_dir, docx_path=docx_path, zip_path=zip_path, pdf_path=None)
    exporter = Mock(return_value=generated)
    reports = asyncio.run(candidate_reports("drug", raw, parsed, {"template_report": markdown, "llm_report": None}))
    dual = AsyncMock(return_value=reports)
    query = AsyncMock(return_value=raw)
    parse = Mock(return_value=parsed)
    monkeypatch.setitem(sys.modules, "main", SimpleNamespace(run_query_pipeline=query, parse_and_summarize=parse))
    monkeypatch.setitem(sys.modules, "llm_integration", SimpleNamespace(generate_dual_report=dual))
    monkeypatch.setitem(sys.modules, "report_generator", SimpleNamespace(generate_report=exporter, _create_sources_zip=source_zip))
    ns = {
        "Path": Path, "os": os, "json": json, "secrets": secrets, "datetime": datetime,
        "time": time, "BASE_DIR": tmp_path, "REPORTS_DIR": tmp_path / "tmp" / "reports",
        "MAX_FILE_SIZE_BYTES": 50 * 1024 * 1024, "logger": logging.getLogger(__name__),
        "_get_task": lambda _: task, "_update_task": update_task,
        "_generate_download_url": Mock(return_value=("offline://download", "signature", 123)),
        "_add_audit_log": Mock(), "AuditEntry": SimpleNamespace,
    }
    load_actual_functions("routes/reports.py", {"_run_report_generation"}, ns)
    return SimpleNamespace(ns=ns, task=task, updates=updates, raw=raw, parsed=parsed,
                           markdown=markdown, dual=dual, parse=parse, query=query,
                           exporter=exporter, source_zip=source_zip, generated=generated, reports=reports)


def test_markdown_route_exports_chinese_content_and_complete_evidence_snapshots(report_route):
    fx = report_route
    fx.ns["_run_report_generation"]("markdown-task")
    assert fx.task.status == "completed"
    path = Path(fx.task.file_path)
    assert path.read_text(encoding="utf-8") == fx.markdown
    assert len(fx.markdown) > 50000
    assert json.loads(path.with_suffix(".parsed.json").read_text(encoding="utf-8")) == fx.parsed
    with zipfile.ZipFile(path.with_suffix(".sources.zip")) as archive:
        assert json.loads(archive.read("raw_data.json")) == fx.raw
        assert "new_source" in json.loads(archive.read("raw_data.json"))
        manifest = json.loads(archive.read("sources.json"))
        snapshot = next(item for item in manifest if item.get("local_path") == "raw_data.json")
        assert snapshot["sha256"] == hashlib.sha256(archive.read("raw_data.json")).hexdigest()
    fx.dual.assert_awaited_once_with("drug", fx.raw, fx.parsed, allow_llm=False)
    fx.source_zip.assert_called_once()
    fx.exporter.assert_not_called()
    assert_candidate_package(fx.task.candidate_package_path, fx.raw, fx.parsed, fx.reports,
                             "report.md", path.read_bytes())


def test_zip_route_bundles_the_chinese_report_not_only_raw_sources(report_route):
    fx = report_route
    fx.task.fmt = "zip"
    fx.ns["_run_report_generation"]("zip-task")
    assert fx.task.status == "completed"
    with zipfile.ZipFile(fx.task.file_path) as archive:
        # S6 appends the complete candidate handoff; all three original report
        # members and their exact bytes remain required.
        assert set(archive.namelist()) == {"report.docx", "report.md", "sources.zip"} | CANDIDATE_MEMBERS
        assert archive.read("report.md").decode("utf-8") == fx.markdown
        assert archive.read("report.docx") == fx.generated.docx_path.read_bytes()
        assert archive.read("sources.zip") == fx.generated.zip_path.read_bytes()
    assert fx.exporter.call_args.kwargs["markdown_content"] == fx.markdown
    assert fx.exporter.call_args.kwargs["parsed_data"] == fx.parsed
    assert_candidate_package(fx.task.candidate_package_path, fx.raw, fx.parsed, fx.reports,
                             "report.zip", Path(fx.task.file_path).read_bytes())


def test_candidate_ledger_drift_cannot_mark_the_report_download_completed(report_route):
    fx = report_route
    fx.reports["runtime_candidate_ledger"]["units"][0]["original_text"] = "different task evidence"
    fx.ns["_run_report_generation"]("candidate-drift")
    assert fx.task.status == "failed"
    assert fx.task.phase == "error"
    assert fx.task.file_path is None
    assert not any(update.get("status") == "completed" for update in fx.updates)
    fx.ns["_generate_download_url"].assert_not_called()


def test_pdf_export_failure_does_not_offer_a_docx_as_a_completed_pdf(report_route):
    fx = report_route
    fx.task.fmt = "pdf"
    assert fx.generated.docx_path.is_file()
    fx.generated.pdf_path = None
    fx.ns["_run_report_generation"]("pdf-task")
    assert fx.task.status == "failed"
    assert fx.task.phase == "error"
    assert fx.task.file_path is None
    assert not any(update.get("status") == "completed" for update in fx.updates)
    assert fx.exporter.call_args.kwargs["formats"] == ["docx", "pdf"]
    fx.ns["_generate_download_url"].assert_not_called()
