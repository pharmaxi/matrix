"""End-to-end synthetic convergence regression suite (EZAI dossier + 4 counterexamples).

Covers the unified candidate baseline (#21 + #20 + #12):
1. Controlled reviewed_evidence_dossier -> ASGI /api/reports/generate worker -> 14-chapter
   report assembly -> split DOCX / Markdown / ZIP downloads + query task split downloads.
2. Counterexample 1: Cancelled terminal state never resurrects on late worker updates,
   and worker event-loop cancellation still runs HTTP transport cleanup.
3. Counterexample 2: Bounded/incomplete source coverage remains `partial` end-to-end
   without green `success` inflation.
4. Counterexample 3: Mutating original source text invalidates prior review bindings
   in both compiler gates and ASGI `/api/reports/generate` (even if original_sha256 is re-computed).
5. Counterexample 4: Consumed PDF parse failure or unreviewed image pages enforce
   `pdf_report_policy` restricted mode across Markdown and Word outputs.

Synthetic fixtures only; no live network, external APIs, or LLM calls.
"""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock, Mock
import zipfile

from docx import Document
import pytest

import evidence_report_bridge as bridge
import llm_integration as llm
from pdf_report_policy import assess_pdf_report_policy
import report_generator
from reviewed_evidence_compiler import (
    compile_reviewed_dossier,
    segment_context_sha256,
    statement_basis_sha256,
    text_sha256,
)


ROOT = Path(__file__).resolve().parents[2]


def _synthetic_review(text: str, *, reviewed: bool = True) -> dict:
    if not reviewed:
        return {"state": "pending", "note": "Synthetic pending record; no professional approval."}
    return {
        "state": "caller_declared_reviewed",
        "actor_type": "synthetic_fixture",
        "record_id": "SYNTHETIC-CONVERGENCE-E2E",
        "reviewed_text_sha256": text_sha256(text),
        "note": "Synthetic fixture declaration for mechanical E2E convergence verification only.",
    }


def _bind_synthetic_dossier(dossier: dict) -> dict:
    assert dossier["drug"] == "SYNTHETIC"
    for segment in dossier["segments"]:
        ctx_hash = segment_context_sha256(dossier, segment)
        if segment["original_review"]["state"] == "caller_declared_reviewed":
            segment["original_review"].update(
                reviewed_original_sha256=segment["original_sha256"],
                reviewed_context_sha256=ctx_hash,
            )
        translation = segment["translation"]
        if translation["review"]["state"] == "caller_declared_reviewed":
            translation["review"].update(
                reviewed_original_sha256=segment["original_sha256"],
                reviewed_translation_sha256=translation["sha256"],
                reviewed_context_sha256=ctx_hash,
            )
    for claim in dossier["claims"]:
        basis_hash = statement_basis_sha256(dossier, claim)
        for record in (claim["report_statement"]["review"], *claim["review_records"].values()):
            if record["state"] == "caller_declared_reviewed":
                record["reviewed_basis_sha256"] = basis_hash
    return dossier


def build_synthetic_dossier() -> dict:
    original = "Synthetic controlled passage. 10 mg single dose. Endpoint X was not measured. END-ORIGINAL"
    translation = "合成受控选段。10 mg 单次给药。未测定指标 X。完整所选段末尾。"
    statement = "合成受控陈述：10 mg 单次给药下未测定指标 X；仅用于机械验收，不构成临床证据。"
    candidate_original = "Synthetic untranslated candidate observation on page 9. END-CANDIDATE"

    source = {
        "id": "S1",
        "title": "Synthetic Regulatory Assessment Fixture",
        "url": "https://example.test/synthetic-assessment",
        "accessed_at": "2026-11-13",
        "access_level": "fulltext",
        "language": "en",
        "identity": {"salt_form": "synthetic-sodium"},
        "local_file": "C:/NEVER_OPEN_PRIVATE/synthetic_private.pdf",
    }
    seg_supported = {
        "id": "SEG1",
        "source_id": "S1",
        "locator": "Synthetic PDF physical page 5 / Section 2.1",
        "language": "en",
        "selected_scope": "selected_passage",
        "original_text": original,
        "original_sha256": text_sha256(original),
        "original_review": _synthetic_review(original),
        "translation": {
            "status": "provided",
            "text": translation,
            "sha256": text_sha256(translation),
            "scope": "complete_selected_segment",
            "review": _synthetic_review(translation),
        },
    }
    seg_candidate = {
        "id": "SEG2",
        "source_id": "S1",
        "locator": "Synthetic PDF physical page 9 / Appendix B",
        "language": "en",
        "selected_scope": "selected_passage",
        "original_text": candidate_original,
        "original_sha256": text_sha256(candidate_original),
        "original_review": _synthetic_review(candidate_original, reviewed=False),
        "translation": {
            "status": "not_provided",
            "text": None,
            "sha256": None,
            "review": {"state": "not_performed"},
        },
    }
    claim_supported = {
        "id": "C1",
        "section": 6,
        "segment_ids": ["SEG1"],
        "status": "source_supported",
        "critical": True,
        "support_review": "content_checked",
        "applicability": "direct",
        "conditions": {"dose": "10 mg", "population": "synthetic-healthy-adults", "n": None, "food": "fasting"},
        "numeric_units": [
            {"original_value": "10", "original_unit": "mg", "translation_value": "10", "translation_unit": "mg"}
        ],
        "review_records": {
            "support": _synthetic_review(statement),
            "applicability": _synthetic_review(statement),
        },
        "report_statement": {
            "text": statement,
            "sha256": text_sha256(statement),
            "review": _synthetic_review(statement),
            "basis": [{"segment_id": "SEG1", "text_kind": "translation", "text_sha256": text_sha256(translation)}],
        },
    }
    candidate_stmt = "合成未中译候选记录，保留为证据缺口，不作直接支持。"
    claim_candidate = {
        "id": "C2",
        "section": 13,
        "segment_ids": ["SEG2"],
        "status": "candidate",
        "critical": False,
        "support_review": "not_checked",
        "applicability": "unknown",
        "conditions": {"dose": "10 mg", "population": "synthetic-healthy-adults", "n": None, "food": "unknown"},
        "numeric_units": [],
        "review_records": {
            "support": {"state": "not_performed"},
            "applicability": {"state": "not_performed"},
        },
        "report_statement": {
            "text": candidate_stmt,
            "sha256": text_sha256(candidate_stmt),
            "review": {"state": "pending"},
            "basis": [{"segment_id": "SEG2", "text_kind": "original", "text_sha256": text_sha256(candidate_original)}],
        },
    }
    coverage = {name: {"state": "not_searched"} for name in ("FDA", "EMA", "PMDA", "NMPA_CDE", "HealthCanada", "PubMed")}
    return _bind_synthetic_dossier({
        "schema_version": 1,
        "kind": "reviewed_evidence_dossier",
        "title": "Synthetic Unified Convergence Dossier",
        "drug": "SYNTHETIC",
        "as_of": "2026-11-13",
        "identity": {"drug": "SYNTHETIC", "salt_form": "synthetic-sodium", "identity_status": "confirmed"},
        "coverage": coverage,
        "sources": [source],
        "segments": [seg_supported, seg_candidate],
        "claims": [claim_supported, claim_candidate],
        "local_context": {
            "reference_library": {"status": "error", "unclosed_items": [{"id": "REF-GAP-1", "closed": False}]},
            "fulltext": {"status": "stale_index", "items": [{"text": "NEVER-PROMOTE-RAW-SNIPPET"}]},
        },
        "machine_checks": {"state": "synthetic_only", "human_approval": False},
    })


def _isolated_env() -> dict:
    env = os.environ.copy()
    env.update(
        PYTHONUTF8="1",
        ENABLE_LLM="false",
        ENABLE_TRANSLATION="false",
        ALERT_ENABLED="false",
        AUTH_ENABLED="false",
        RATE_LIMIT_ENABLED="false",
        REPORT_GENERATE_RATE_LIMIT="50",
        REPORT_HMAC_SECRET="synthetic-convergence-e2e-hmac-not-production",
    )
    for key in ("OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY", "MINIMAX_API_KEY"):
        env[key] = ""
    return env


def test_synthetic_dossier_asgi_e2e_14_chapters_and_split_format_downloads(tmp_path):
    """Controlled dossier -> server/worker -> 14-chapter assembly -> DOCX/Markdown/ZIP split downloads."""
    dossier = build_synthetic_dossier()
    dossier_file = tmp_path / "dossier.json"
    dossier_file.write_text(json.dumps(dossier, ensure_ascii=False), encoding="utf-8")

    script = r"""
import asyncio, hashlib, io, json, os, sys, zipfile
from pathlib import Path
from unittest.mock import AsyncMock
from docx import Document
from httpx import ASGITransport, AsyncClient

root = Path(sys.argv[1])
work = Path(sys.argv[2])
dossier = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
work.mkdir(parents=True, exist_ok=True)
os.chdir(work)
sys.path.insert(0, str(root))

import config
config.ENABLE_LLM = False
config.ENABLE_TRANSLATION = False
config.RATE_LIMIT_ENABLED = False
config.ALERT_ENABLED = False
config.AUTH_ENABLED = False
config.OUTPUT_DIR = work / "output"
config.CACHE_DIR = work / "cache"
config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
config.CACHE_DIR.mkdir(parents=True, exist_ok=True)

from task_queue_persistent import PersistentTaskQueue
_orig_ptq_init = PersistentTaskQueue.__init__
def _isolated_ptq_init(self, db_path="data/tasks.db", ttl_days=7):
    return _orig_ptq_init(self, work / "tasks.db", ttl_days)
PersistentTaskQueue.__init__ = _isolated_ptq_init

import server, routes.reports as reports, llm_integration as llm, main, reference_library, data_persistence
main.run_query_pipeline = AsyncMock(side_effect=AssertionError("live pipeline forbidden in dossier mode"))
llm._translate_evidence_batch = AsyncMock(side_effect=AssertionError("model translation forbidden"))
empty_ref = {"status": "not_found", "keyword_matches": [], "general_references": []}
reference_library.preflight = lambda drug, form="", strength="": dict(empty_ref)
llm._with_reference_preflight = lambda _, raw: {**raw, "reference_library": dict(empty_ref)}
data_persistence.ensure_sources_dir = lambda: work / "sources_out"
reports.BASE_DIR = work
reports.REPORTS_DIR = work / "tmp" / "reports"
reports.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
server.BASE_DIR = work
server.RESULTS_DIR = config.OUTPUT_DIR
server.tasks = PersistentTaskQueue()

app = server.create_app()

async def run():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        async def csrf_headers():
            tok = await client.get("/api/csrf-token")
            assert tok.status_code == 200, tok.text
            return {"X-CSRF-Token": tok.json()["csrf_token"]}

        async def generate_and_wait(fmt: str):
            res = await client.post(
                "/api/reports/generate",
                json={
                    "drug_name": "SYNTHETIC",
                    "format": fmt,
                    "include_llm_report": False,
                    "reviewed_evidence_dossier": dossier,
                },
                headers=await csrf_headers(),
            )
            assert res.status_code == 200, (fmt, res.text)
            tid = res.json()["task_id"]
            for _ in range(80):
                st = await client.get(f"/api/reports/status/{tid}")
                assert st.status_code == 200, st.text
                body = st.json()
                if body["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)
            assert body["status"] == "completed", (fmt, body)
            assert body["report_bridge"]["input_kind"] == "reviewed_evidence_dossier"
            assert body["report_bridge"]["state"] == "assembled_draft"
            assert body["report_bridge"]["medical_approval"] is False
            return body

        # 1) DOCX primary download
        docx_state = await generate_and_wait("docx")
        docx_res = await client.get(docx_state["download_url"])
        assert docx_res.status_code == 200, docx_res.text
        assert docx_res.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert docx_res.content[:4] == b"PK\x03\x04"
        word_doc = Document(io.BytesIO(docx_res.content))
        word_text = "\n".join(p.text for p in word_doc.paragraphs) + "\n" + "\n".join(
            cell.text for tbl in word_doc.tables for row in tbl.rows for cell in row.cells
        )
        assert "参考文献与附件" in word_text, word_text[:600]
        assert "10 mg" in word_text and "未测定指标 X" in word_text, word_text[:600]
        assert "尚未完整中译" in word_text and "未认证" in word_text, word_text[:600]
        # Single-use download token enforced
        assert (await client.get(docx_state["download_url"])).status_code == 410

        # 2) Markdown primary download (must be distinct UTF-8 Markdown, NOT docx bytes)
        md_state = await generate_and_wait("markdown")
        md_res = await client.get(md_state["download_url"])
        assert md_res.status_code == 200, md_res.text
        assert md_res.headers["content-type"].startswith("text/markdown")
        assert not md_res.content.startswith(b"PK\x03\x04")
        md_text = md_res.content.decode("utf-8")
        assert "## 14 参考文献与附件" in md_text
        assert "合成受控陈述：10 mg 单次给药下未测定指标 X" in md_text
        assert "尚未完整中译" in md_text

        # 3) ZIP primary + signed evidence package download
        zip_state = await generate_and_wait("zip")
        ev_res = await client.get(zip_state["evidence_download_url"])
        assert ev_res.status_code == 200, ev_res.text
        assert ev_res.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(ev_res.content)) as zf:
            assert json.loads(zf.read("reviewed_evidence_dossier.json")) == dossier
            audit = json.loads(zf.read("dossier_compilation_audit.json"))
            assert audit["medical_approval"] is False
            assert audit["caller_declarations_authenticated"] is False
            report_json = json.loads(zf.read("report.json"))
            assert len(report_json["sections"]) == 14
            c1 = next(c for c in report_json["claims"] if c["id"] == "C1")
            c2 = next(c for c in report_json["claims"] if c["id"] == "C2")
            assert c1["status"] == "source_supported"
            assert c2["status"] == "evidence_gap"
            assert report_json["assembly"]["dossier_compilation"]["statement_provenance"]["C1"][0]["segment_id"] == "SEG1"
            bilingual = zf.read("bilingual.md").decode("utf-8")
            assert "END-ORIGINAL" in bilingual and "完整所选段末尾" in bilingual
            assert "【未提供中译，缺口保留】" in bilingual
            assert all("synthetic_private.pdf" not in name for name in zf.namelist())

        # 4) Query-task split downloads (/report -> docx, /report/standard -> md, /download/sources -> zip)
        async def fake_fda_query(drug_name: str, **kwargs):
            return {
                "status": "success",
                "drug_name": drug_name,
                "generic_name": "SYNTHETIC",
                "indications": "Synthetic controlled query result for split download check.",
                "coverage": {"total_hits": 1, "retrieved": 1, "truncated": False, "search_complete": True},
            }

        config.get_datasource_query_fn = lambda ds_id: fake_fda_query if ds_id in ("fda", "fda_drugs") else None
        q_res = await client.post(
            "/query",
            json={"drug_name": "SYNTHETIC", "selected_datasources": ["fda"]},
            headers=await csrf_headers(),
        )
        assert q_res.status_code == 200, q_res.text
        q_tid = q_res.json()["task_id"]
        for _ in range(100):
            polled = (await client.get(f"/tasks/{q_tid}")).json()
            if polled["done"]:
                break
            await asyncio.sleep(0.05)
        assert polled["status"] == "DONE", polled

        r_docx = await client.get(f"/tasks/{q_tid}/report")
        assert r_docx.status_code == 200 and r_docx.content[:4] == b"PK\x03\x04"
        assert r_docx.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

        r_std = await client.get(f"/tasks/{q_tid}/report/standard")
        assert r_std.status_code == 200 and r_std.headers["content-type"].startswith("text/markdown")
        assert not r_std.content.startswith(b"PK\x03\x04")
        assert "SYNTHETIC" in r_std.content.decode("utf-8")

        r_zip = await client.get(f"/tasks/{q_tid}/download/sources")
        assert r_zip.status_code == 200 and r_zip.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(r_zip.content)) as qzf:
            names = set(qzf.namelist())
            assert {"README.md", "metadata.json", "report.docx", "runtime_candidate_ledger.json", "runtime_candidate_manifest.json"} <= names
            expected_sha = polled["result"]["runtime_report_binding"]["sha256"]
            assert hashlib.sha256(qzf.read("report.docx")).hexdigest() == expected_sha

    print("E2E_DOSSIER_AND_SPLIT_DOWNLOADS_OK", flush=True)

try:
    asyncio.run(run())
finally:
    server.EXECUTOR.shutdown(wait=False, cancel_futures=True)
    server.BROWSER_EXECUTOR.shutdown(wait=False, cancel_futures=True)
    if reports._executor is not None:
        reports._executor.shutdown(wait=False, cancel_futures=True)
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(ROOT), str(tmp_path / "work"), str(dossier_file)],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + "\n" + proc.stderr[-4000:]
    assert "E2E_DOSSIER_AND_SPLIT_DOWNLOADS_OK" in proc.stdout


def test_counterexample_1_cancelled_terminal_state_never_resurrects_and_cleans_http(tmp_path):
    """Counterexample 1: POST /tasks/{id}/cancel stops live worker loop, cleans HTTP pool, and blocks resurrection."""
    script = r"""
import asyncio, os, sys, threading
from pathlib import Path
from fastapi.testclient import TestClient

root = Path(sys.argv[1])
work = Path(sys.argv[2])
work.mkdir(parents=True, exist_ok=True)
os.chdir(work)
sys.path.insert(0, str(root))

import config
config.ENABLE_LLM = False
config.ENABLE_TRANSLATION = False
config.RATE_LIMIT_ENABLED = False
config.ALERT_ENABLED = False
config.AUTH_ENABLED = False
config.OUTPUT_DIR = work / "output"
config.CACHE_DIR = work / "cache"
config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
config.CACHE_DIR.mkdir(parents=True, exist_ok=True)

from task_queue_persistent import PersistentTaskQueue
_orig_ptq_init = PersistentTaskQueue.__init__
def _isolated_ptq_init(self, db_path="data/tasks.db", ttl_days=7):
    return _orig_ptq_init(self, work / "tasks.db", ttl_days)
PersistentTaskQueue.__init__ = _isolated_ptq_init

import http_client_pool, server, reference_library, data_persistence
reference_library.preflight = lambda drug, form="", strength="": {"status": "not_found", "keyword_matches": [], "general_references": []}
data_persistence.ensure_sources_dir = lambda: work / "sources_out"
started = threading.Event()
cleanup_called = threading.Event()
worker_done = threading.Event()

_orig_cleanup = http_client_pool.cleanup_http_client
async def _tracked_cleanup():
    cleanup_called.set()
    await _orig_cleanup()
http_client_pool.cleanup_http_client = _tracked_cleanup

async def blocking_fda_query(drug_name: str, **kwargs):
    started.set()
    await asyncio.sleep(30)
    return {"status": "success", "drug_name": drug_name}

config.get_datasource_query_fn = lambda ds_id: blocking_fda_query if ds_id in ("fda", "fda_drugs") else None
server.BASE_DIR = work
server.RESULTS_DIR = config.OUTPUT_DIR
server.tasks = PersistentTaskQueue()

orig_submit = server.EXECUTOR.submit
futures = []
def tracked_submit(fn, *args, **kwargs):
    fut = orig_submit(fn, *args, **kwargs)
    fut.add_done_callback(lambda _: worker_done.set())
    futures.append(fut)
    return fut
server.EXECUTOR.submit = tracked_submit

app = server.create_app()
with TestClient(app) as client:
    def csrf_headers():
        r = client.get("/api/csrf-token")
        assert r.status_code == 200, r.text
        return {"X-CSRF-Token": r.json()["csrf_token"]}

    res = client.post(
        "/query",
        json={"drug_name": "SYNTHETIC", "selected_datasources": ["fda"]},
        headers=csrf_headers(),
    )
    assert res.status_code == 200, res.text
    task_id = res.json()["task_id"]
    assert started.wait(timeout=10), "worker did not reach source query"

    # Cancel without CSRF must be rejected (403)
    assert client.post(f"/tasks/{task_id}/cancel").status_code == 403

    # Cancel with valid CSRF stops the live worker coroutine
    cancel_res = client.post(f"/tasks/{task_id}/cancel", headers=csrf_headers())
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["status"] == "CANCELLED"

    assert worker_done.wait(timeout=10), "cancelled worker coroutine did not terminate promptly"
    assert cleanup_called.is_set(), "worker HTTP cleanup finally-hook did not execute on cancellation"
    assert futures[0].result(timeout=2)["status"] == "CANCELLED"

    # Attempt late resurrection via update() and __setitem__()
    server.tasks.update(task_id, status="DONE", message="late completion", result={"resurrected": True})
    server.tasks.update(task_id, status="ERROR", message="late failure")
    server.tasks[task_id] = {**server.tasks[task_id], "status": "DONE", "result": {"resurrected": True}}

    polled = client.get(f"/tasks/{task_id}")
    assert polled.status_code == 200, polled.text
    body = polled.json()
    assert body["status"] == "CANCELLED", body
    assert body["done"] is True
    assert "result" not in body, body

print("COUNTEREXAMPLE_1_CANCEL_FINALITY_OK", flush=True)
orig_submit.__self__.shutdown(wait=False, cancel_futures=True)
server.BROWSER_EXECUTOR.shutdown(wait=False, cancel_futures=True)
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(ROOT), str(tmp_path / "cancel_work")],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + "\n" + proc.stderr[-4000:]
    assert "COUNTEREXAMPLE_1_CANCEL_FINALITY_OK" in proc.stdout


def test_counterexample_2_partial_coverage_preserved_without_green_inflation(tmp_path):
    """Counterexample 2: Incomplete/truncated source coverage stays `partial` and is never promoted to `success`."""
    script = r"""
import asyncio, io, json, os, sys, zipfile
from pathlib import Path
from httpx import ASGITransport, AsyncClient

root = Path(sys.argv[1])
work = Path(sys.argv[2])
work.mkdir(parents=True, exist_ok=True)
os.chdir(work)
sys.path.insert(0, str(root))

import config
config.ENABLE_LLM = False
config.ENABLE_TRANSLATION = False
config.RATE_LIMIT_ENABLED = False
config.ALERT_ENABLED = False
config.AUTH_ENABLED = False
config.OUTPUT_DIR = work / "output"
config.CACHE_DIR = work / "cache"
config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
config.CACHE_DIR.mkdir(parents=True, exist_ok=True)

from task_queue_persistent import PersistentTaskQueue
_orig_ptq_init = PersistentTaskQueue.__init__
def _isolated_ptq_init(self, db_path="data/tasks.db", ttl_days=7):
    return _orig_ptq_init(self, work / "tasks.db", ttl_days)
PersistentTaskQueue.__init__ = _isolated_ptq_init

import server, llm_integration as llm, reference_library, data_persistence
empty_ref = {"status": "not_found", "keyword_matches": [], "general_references": []}
reference_library.preflight = lambda drug, form="", strength="": dict(empty_ref)
llm._with_reference_preflight = lambda _, raw: {**raw, "reference_library": dict(empty_ref)}
data_persistence.ensure_sources_dir = lambda: work / "sources_out"

async def bounded_partial_fda_query(drug_name: str, **kwargs):
    # Even when source dict claims status='success', truncated/incomplete coverage must be classified as 'partial'
    return {
        "status": "success",
        "drug_name": drug_name,
        "note": "仅返回前 3 条记录，未穷尽全部批准文号",
        "coverage": {"total_hits": 15, "retrieved": 3, "truncated": True, "search_complete": False},
    }

config.get_datasource_query_fn = lambda ds_id: bounded_partial_fda_query if ds_id in ("fda", "fda_drugs") else None
server.BASE_DIR = work
server.RESULTS_DIR = config.OUTPUT_DIR
server.tasks = PersistentTaskQueue()

app = server.create_app()

async def run():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        tok = (await client.get("/api/csrf-token")).json()["csrf_token"]
        q = await client.post(
            "/query",
            json={"drug_name": "SYNTHETIC", "selected_datasources": ["fda"]},
            headers={"X-CSRF-Token": tok},
        )
        assert q.status_code == 200, q.text
        tid = q.json()["task_id"]
        for _ in range(100):
            state = (await client.get(f"/tasks/{tid}")).json()
            if state["done"]:
                break
            await asyncio.sleep(0.05)

        assert state["status"] == "DONE", state
        progress = state["sources_progress"]
        assert len(progress) == 1
        assert progress[0]["status"] == "partial", progress
        summary = state["progress_summary"]
        assert summary["partial"] == 1 and summary["success"] == 0, summary
        assert summary["percentage"] == 100.0

        zip_res = await client.get(f"/tasks/{tid}/download/sources")
        assert zip_res.status_code == 200, zip_res.text
        with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
            ledger = json.loads(zf.read("runtime_candidate_ledger.json"))
            assert ledger["medical_approval"] is False
            assert ledger["status"] == "candidate_pending_review"
            fda_entries = [item for item in ledger.get("sources", []) if item.get("source_key") == "fda"]
            assert fda_entries and fda_entries[0]["coverage"]["search_complete"] is False, fda_entries
            assert fda_entries[0]["coverage"]["truncated"] is True
            assert fda_entries[0]["human_approved"] is False

    print("COUNTEREXAMPLE_2_PARTIAL_NOT_INFLATED_OK", flush=True)

try:
    asyncio.run(run())
finally:
    server.EXECUTOR.shutdown(wait=False, cancel_futures=True)
    server.BROWSER_EXECUTOR.shutdown(wait=False, cancel_futures=True)
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(ROOT), str(tmp_path / "partial_work")],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + "\n" + proc.stderr[-4000:]
    assert "COUNTEREXAMPLE_2_PARTIAL_NOT_INFLATED_OK" in proc.stdout


def test_counterexample_3_mutated_original_invalidates_review_binding_in_compiler_and_asgi(tmp_path):
    """Counterexample 3: Mutating original_text invalidates old review bindings (raw edit & re-hashed original)."""
    # Case 3a: Raw edit without re-computing sha256
    raw_mutated = build_synthetic_dossier()
    raw_mutated["segments"][0]["original_text"] = (
        "Synthetic controlled passage. 20 mg single dose. Endpoint X WAS measured. END-ORIGINAL"
    )
    with pytest.raises(ValueError, match="sha256不一致"):
        compile_reviewed_dossier("SYNTHETIC", raw_mutated)
    with pytest.raises(ValueError, match="sha256不一致"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=raw_mutated)

    # Case 3b: Caller re-computes original_sha256 and refreshes original_review,
    # attempting to carry over prior translation.review and claim statement review bindings!
    rehashed_mutated = build_synthetic_dossier()
    seg0 = rehashed_mutated["segments"][0]
    revised_original = "Synthetic revised source text. 20 mg dose. Endpoint X WAS measured. END-REVISED"
    seg0["original_text"] = revised_original
    seg0["original_sha256"] = text_sha256(revised_original)
    seg0["original_review"] = _synthetic_review(revised_original)
    seg0["original_review"].update(
        reviewed_original_sha256=seg0["original_sha256"],
        reviewed_context_sha256=segment_context_sha256(rehashed_mutated, seg0),
    )
    with pytest.raises(ValueError, match="审阅绑定过期|reviewed_original_sha256"):
        compile_reviewed_dossier("SYNTHETIC", rehashed_mutated)
    with pytest.raises(ValueError, match="审阅绑定过期|reviewed_original_sha256"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=rehashed_mutated)

    # Verify ASGI /api/reports/generate also rejects both mutated dossiers with HTTP 400 and queues nothing
    payload_file = tmp_path / "mutated_cases.json"
    payload_file.write_text(
        json.dumps({"raw_mutated": raw_mutated, "rehashed_mutated": rehashed_mutated}, ensure_ascii=False),
        encoding="utf-8",
    )
    script = r"""
import asyncio, json, os, sys
from pathlib import Path
from httpx import ASGITransport, AsyncClient

root = Path(sys.argv[1])
work = Path(sys.argv[2])
cases = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
work.mkdir(parents=True, exist_ok=True)
os.chdir(work)
sys.path.insert(0, str(root))

import config
config.ENABLE_LLM = False
config.RATE_LIMIT_ENABLED = False
config.ALERT_ENABLED = False
config.AUTH_ENABLED = False

import server, routes.reports as reports
reports.BASE_DIR = work
reports.REPORTS_DIR = work / "tmp" / "reports"
reports.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
reports._tasks.clear()
app = server.create_app()

async def run():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        for label, bad_dossier in cases.items():
            tok = (await client.get("/api/csrf-token")).json()["csrf_token"]
            res = await client.post(
                "/api/reports/generate",
                json={
                    "drug_name": "SYNTHETIC",
                    "format": "docx",
                    "include_llm_report": False,
                    "reviewed_evidence_dossier": bad_dossier,
                },
                headers={"X-CSRF-Token": tok},
            )
            assert res.status_code == 400, (label, res.status_code, res.text)
        assert not reports._tasks, f"unexpected queued tasks: {list(reports._tasks)}"
    print("COUNTEREXAMPLE_3_MUTATED_ORIGINAL_REJECTED_OK")

asyncio.run(run())
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(ROOT), str(tmp_path / "mutate_work"), str(payload_file)],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + "\n" + proc.stderr[-4000:]
    assert "COUNTEREXAMPLE_3_MUTATED_ORIGINAL_REJECTED_OK" in proc.stdout


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case_name,pdf_record",
    [
        (
            "parse_failed",
            {
                "name": "SYNTHETIC PMDA IF",
                "pdf_path": "C:/NEVER_OPEN_PRIVATE/pmda_if.pdf",
                "pdf_url": "https://www.pmda.go.jp/synthetic_if.pdf",
                "pdf_download_status": "acquired",
                "pdf_parse_status": "parse_failed",
                "pdf_parsed": False,
                "professional_review_state": "pending",
                "error": "worker subprocess parse failure",
                "if_text": "Retained raw text tail. END-RAW-PDF-TEXT",
            },
        ),
        (
            "image_page_unreviewed",
            {
                "name": "SYNTHETIC PMDA IF IMAGE GAP",
                "pdf_path": "C:/NEVER_OPEN_PRIVATE/pmda_if_img.pdf",
                "pdf_url": "https://www.pmda.go.jp/synthetic_if_img.pdf",
                "pdf_download_status": "acquired",
                "pdf_parse_status": "parsed",
                "pdf_parsed": True,
                "professional_review_state": "pending",
                "pdf_parse_coverage": {
                    "schema_version": "matrix-pdf-extraction-coverage/v1",
                    "pages_total": 2,
                    "pages_observed": 2,
                    "text_complete": True,
                    "tables_complete": True,
                    "images_reviewed": False,
                    "image_unreviewed_pages": [2],
                    "native_content_complete": True,
                    "document_content_complete": False,
                    "semantic_review": "not_performed",
                    "ocr_performed": False,
                },
            },
        ),
    ],
)
async def test_counterexample_4_pdf_failure_and_unreviewed_image_trigger_restricted_report(
    tmp_path, monkeypatch, case_name, pdf_record
):
    """Counterexample 4: PDF parse failure or image-page gap enforces restricted report in Markdown & DOCX."""
    unsafe_claim = "已证实生物等效性与临床安全性，可直接按本报告处方给药。"
    raw = {"pmda": {"status": "partial", "products": [deepcopy(pdf_record)]}}
    parsed = {"fda_label": {"indications": unsafe_claim}}

    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    monkeypatch.setattr(llm.config, "ENABLE_TRANSLATION", True)
    monkeypatch.setattr(llm, "_provider_has_key", lambda: True)
    monkeypatch.setattr(
        llm,
        "_with_reference_preflight",
        lambda _, data: {
            **data,
            "reference_library": {"status": "not_found", "keyword_matches": [], "general_references": []},
        },
    )
    forbidden_llm = AsyncMock(return_value=unsafe_claim)
    forbidden_trans = AsyncMock(return_value=unsafe_claim)
    monkeypatch.setattr(llm, "_call_llm", forbidden_llm)
    monkeypatch.setattr(llm, "_translate_evidence_batch", forbidden_trans)
    monkeypatch.setattr(llm, "_get_llm_cache", Mock(side_effect=AssertionError("PDF gate must precede LLM cache")))

    policy = assess_pdf_report_policy(raw)
    assert policy["restricted"] is True, (case_name, policy)
    assert policy["llm_report_allowed"] is False
    assert policy["medical_approval"] is False

    dual = await llm.generate_dual_report("SYNTHETIC", raw, parsed, allow_llm=True)
    assert dual["llm_status"] == "pdf_restricted"
    assert dual["llm_report"] is None
    assert dual["pdf_report_policy"]["restricted"] is True
    assert dual["pdf_report_policy"]["enforced"] is True
    assert "PDF资料原件与候选清单（受限模式）" in dual["template_report"]
    assert unsafe_claim not in dual["template_report"]
    forbidden_llm.assert_not_awaited()
    forbidden_trans.assert_not_awaited()

    out_dir = tmp_path / case_name
    out_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(report_generator.config, "OUTPUT_DIR", out_dir)
    saved_docx, _ = report_generator.save_report("SYNTHETIC", dual["template_report"], raw, parsed, {})
    doc = Document(saved_docx)
    doc_text = "\n".join(p.text for p in doc.paragraphs) + "\n" + "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    assert "受限模式" in doc_text and "pending" in doc_text
    assert unsafe_claim not in doc_text
