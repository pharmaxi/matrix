"""Synthetic application handoff tests; no medical, live-source or Office approval."""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock
import zipfile

import pytest

import evidence_report_bridge as bridge
import llm_integration as llm

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / ".agents/skills/drug-research-report/tests/fixtures/evidence_bundle.json"


@pytest.fixture
def controlled():
    bundle = json.loads(FIXTURE.read_text(encoding="utf-8"))
    bundle["evidence"][0].update(
        text="合成中文正文，不能作为华法林证据。10 mg；否定观察：未测定该指标。",
        conditions={"dose": "10 mg", "population": "合成人群", "n": None,
                    "limitations": ["未测定该指标", "不能作为临床证据"]},
        original_text="Synthetic only. 10 mg. This parameter was not measured.",
        local_file="C:/DO_NOT_READ/private.pdf",
    )
    bundle["local_context"] = {
        "reference_library": {"status": "error", "items": [{"id": "never-promote"}],
                              "unclosed_items": [{"id": "G1", "closed": False}]},
        "fulltext": {"status": "stale_index", "items": [{"pdf_page": 17, "text": "END-原文"}],
                     "coverage": {"indexed": 1, "failed": 2}, "has_more": True},
    }
    return bundle


@pytest.fixture(autouse=True)
def no_live_models(monkeypatch):
    monkeypatch.setattr(llm.config, "ENABLE_LLM", False)
    monkeypatch.setattr(llm, "_with_reference_preflight", lambda _, raw: raw if "reference_library" in raw else {
        **raw, "reference_library": {"status": "not_found", "keyword_matches": [], "general_references": []}})


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["single", "dual"])
async def test_both_unified_entries_consume_only_explicit_bundle(controlled, monkeypatch, mode):
    raw = {"FDA": {"status": "success", "note": "Original raw. Do not omit END-raw."}}
    parsed = {"body": "原始解析文本"}
    before = deepcopy((controlled, raw, parsed))
    for name in ("_generate_report_core", "_generate_dual_report_core", "_translate_evidence_batch"):
        monkeypatch.setattr(llm, name, AsyncMock(side_effect=AssertionError("provider/legacy synthesis forbidden")))
    review = {"scope": "S1 / C1 / 所选原句", "professional_review_status": "pending"}
    call = llm.generate_report if mode == "single" else llm.generate_dual_report
    result = await call("SYNTHETIC", raw, parsed, evidence_bundle=controlled,
                        evidence_translation_review=review, allow_llm=False)
    markdown = result if mode == "single" else result["template_report"]
    assert "## 14 参考文献与附件" in markdown
    assert "合成中文正文" in markdown and "剂量：10 mg" in markdown
    assert "未测定该指标" in markdown and "例数：null" in markdown
    assert "【证据缺口】合成候选原文" in markdown
    assert "stale_index" in markdown and "not_searched" in markdown
    assert "Original raw. Do not omit END-raw." in markdown
    assert (controlled, raw, parsed) == before
    if mode == "dual":
        assert result["report_bridge"]["state"] == "assembled_draft"
        assert result["llm_report"] is None
        claim = next(c for c in result["controlled_evidence_bridge"]["report"]["claims"] if c["id"] == "C1")
        assert claim["conditions"] == controlled["evidence"][0]["conditions"]
        assert claim["original_text"] == controlled["evidence"][0]["original_text"]
        assert result["report_bridge"]["evidence_translation_scope"]["review_record"] == review


@pytest.mark.asyncio
async def test_missing_bundle_keeps_legacy_contract_and_explicit_unclosed_state():
    result = await llm.generate_dual_report("SYNTHETIC", {}, {}, allow_llm=False)
    assert result["report_bridge"]["state"] == "not_provided"
    assert result["controlled_evidence_bridge"]["report"] is None
    assert "尚未贯通" in result["template_report"]
    report = await llm.generate_report("SYNTHETIC", {}, {}, allow_llm=False)
    assert isinstance(report, str) and "尚未贯通" in report


@pytest.mark.parametrize("mutation,match", [
    (lambda b: b.update(schema_version=2), "schema_version"),
    (lambda b: b.update(drug="OTHER-SALT"), "drug必须"),
    (lambda b: b["identity"].update(drug="OTHER-SALT", identity_status="confirmed"), "identity.drug"),
    (lambda b: b.update(raw_text="free prose"), "未知字段"),
    (lambda b: b["evidence"][0].pop("section"), "section"),
    (lambda b: b["evidence"][0].update(support_review="not_checked"), "支持性未核对"),
    (lambda b: b["evidence"][0].update(locators={"S1": ""}), "缺原文定位"),
    (lambda b: b["evidence"][0].update(critical=True, conditions={}), "关键主张缺"),
    (lambda b: b["sources"][0].update(access_level="metadata"), "目录元数据"),
    (lambda b: b["sources"][0].update(url="file:///C:/private.pdf"), "URL无效"),
    (lambda b: (b["evidence"][0].update(critical=True), b["sources"][0].update(document_state="extracted_text_snippet")), "摘要/元数据/片段"),
    (lambda b: b["evidence"][0].update(critical=True, document_state="extracted_text_snippet"), "摘要/元数据/片段"),
])
def test_invalid_declarations_cannot_fall_back_or_promote(controlled, mutation, match):
    mutation(controlled)
    with pytest.raises(ValueError, match=match):
        bridge.assemble_application_evidence("SYNTHETIC", controlled)


@pytest.mark.parametrize("owner", ["source", "claim"])
def test_standalone_validator_cannot_accept_critical_excerpt_as_supported(controlled, owner):
    report = bridge.assemble_application_evidence("SYNTHETIC", controlled)["report"]
    claim = next(c for c in report["claims"] if c["id"] == "C1")
    claim["critical"] = True
    target = report["sources"][0] if owner == "source" else claim
    target["document_state"] = "extracted_text_snippet"
    errors, _ = bridge._assembly_module().toolkit.validate(report)
    assert any("摘要/元数据/片段" in error for error in errors)
    claim["status"] = "evidence_gap"
    assert bridge._assembly_module().toolkit.validate(report)[0] == []


@pytest.mark.asyncio
async def test_application_catalog_snapshot_is_independent_of_missing_controlled_local_context(controlled, tmp_path, monkeypatch):
    controlled.pop("local_context")
    snapshot = {"status": "error", "unclosed_items": [{"id": "AUTO-GAP", "closed": False}],
                "keyword_matches": [], "general_references": []}
    monkeypatch.setattr(llm, "_with_reference_preflight", lambda _, raw: {**raw, "reference_library": snapshot})
    result = await llm.generate_dual_report("SYNTHETIC", {}, {}, evidence_bundle=controlled, allow_llm=False)
    assert "local_context" not in result["controlled_evidence_bridge"]["report"]["assembly"]
    assert "未提供受控证据包local_context" in result["template_report"]
    assert "未关闭：1项" in result["template_report"]
    assert "全部标题、原因和明细见完整附件" in result["template_report"]
    generated = bridge.export_application_evidence(result["controlled_evidence_bridge"], tmp_path / "no-local-context",
        raw_data=None, parsed_data=None, translation_audit=result["translation_audit"],
        reference_library_snapshot=result["reference_library"])
    with zipfile.ZipFile(generated["zip_path"]) as archive:
        assert json.loads(archive.read("application_reference_library.json")) == snapshot
        assert json.loads(archive.read("local_context.json")) is None
        assert json.loads(archive.read("raw_data.json")) is None
        assert json.loads(archive.read("parsed_data.json")) is None
        assert json.loads(archive.read("report.json"))["sources"] == controlled["sources"]
        assert json.loads(archive.read("report.json"))["assembly"]["application_reference_library"] == snapshot
        assert "未关闭：1项" in archive.read("report.md").decode("utf-8")
    from docx import Document
    assert "未关闭：1项" in "\n".join(p.text for p in Document(generated["docx_path"]).paragraphs)


def test_application_snapshot_large_issue_ledger_is_readable_and_complete_in_zip(controlled, tmp_path):
    snapshot = {"status": "error", "catalog_version": "synthetic-v1", "catalog_sha256": "b" * 64,
                "snapshot_reused": True, "new_query_performed": False,
                "query_context": {"drug_name": "SYNTHETIC", "unsupported_filters": ["产品身份未核"]},
                "coverage": {"total_hits": 0, "retrieved": 0, "truncated": False, "search_complete": False},
                "error_type": "SyntheticIndexError", "note": "合成索引失败，不能作为无相关全文的结论。",
                "unclosed_items": [{"id": "AUTO-GAP-" + str(i), "title": "合成待关事项" * 50, "closed": False}
                                   for i in range(250)],
                "local_path": "C:/NEVER-READ/private-reference", "keyword_matches": [], "general_references": []}
    before = deepcopy(snapshot)
    result = bridge.assemble_application_evidence("SYNTHETIC", controlled)
    bridge.attach_application_reference_library(result, snapshot)
    note = next(c["text"] for c in result["report"]["claims"] if c["id"] == "ASSEMBLY:application-reference-library")
    for value in ("目录版本：synthetic-v1", "总命中：0", "已取记录：0", "是否截断：否", "查询是否完成：否",
                  "未关闭：250项", "错误类型：SyntheticIndexError", "不能作为无相关全文的结论",
                  "沿用已有快照：是", "本次新查询：否", "产品身份未核", "application_reference_library.json"):
        assert value in note
    assert len(note) < 1200
    for value in ("AUTO-GAP-249", "b" * 64, "C:/NEVER-READ"):
        assert value not in note
    assert snapshot == before
    generated = bridge.export_application_evidence(result, tmp_path / "readable-snapshot", raw_data=None,
        parsed_data=None, translation_audit={"status": "not_performed"})
    with zipfile.ZipFile(generated["zip_path"]) as archive:
        assert json.loads(archive.read("application_reference_library.json")) == before
        report = json.loads(archive.read("report.json"))
        assert report["assembly"]["application_reference_library"] == before
        assert report["assembly"]["local_context"] == controlled["local_context"]
        assert "未关闭：250项" in archive.read("report.md").decode("utf-8")
        assert next(c["status"] for c in report["claims"] if c["id"] == "C2") == "evidence_gap"


@pytest.mark.asyncio
async def test_invalid_bundle_is_rejected_before_any_model_or_translation(controlled, monkeypatch):
    controlled["evidence"][0]["support_review"] = "not_checked"
    prepare = AsyncMock(side_effect=AssertionError("must not get here"))
    monkeypatch.setattr(llm, "_prepare_chinese_evidence", prepare)
    with pytest.raises(ValueError, match="支持性未核对"):
        await llm.generate_dual_report("SYNTHETIC", {}, {}, evidence_bundle=controlled)
    prepare.assert_not_awaited()


@pytest.mark.asyncio
async def test_export_preserves_cross_format_values_and_never_reads_declared_local_paths(controlled, tmp_path):
    raw = {"FDA": {"status": "partial", "note": "Original 10 mg. END-原文末尾", "local_path": "Z:/private.pdf"}}
    parsed = {"dose": "10 mg", "unknown": None}
    dual = await llm.generate_dual_report("SYNTHETIC", raw, parsed, evidence_bundle=controlled, allow_llm=False)
    output = bridge.export_application_evidence(dual["controlled_evidence_bridge"], tmp_path / "new-run",
        raw_data=raw, parsed_data=parsed, translation_audit=dual["translation_audit"])
    markdown = Path(output["markdown_path"]).read_text(encoding="utf-8")
    from docx import Document
    docx = Document(output["docx_path"])
    text = "\n".join(p.text for p in docx.paragraphs)
    for value in ("10 mg", "例数：null", "未测定该指标", "stale_index", "未提供本次受控证据正文", "Synthetic section"):
        assert value in markdown and value in text
    with zipfile.ZipFile(output["zip_path"]) as archive:
        assert json.loads(archive.read("evidence_bundle.json")) == controlled
        assert json.loads(archive.read("raw_data.json")) == raw
        assert json.loads(archive.read("parsed_data.json")) == parsed
        assert json.loads(archive.read("translation_audit.json")) == dual["translation_audit"]
        assert json.loads(archive.read("local_context.json")) == controlled["local_context"]
        assert json.loads(archive.read("evidence_translation_review.json")) is None
        assert archive.read("report.docx") == Path(output["docx_path"]).read_bytes()
        assert "END-原文末尾" in archive.read("bilingual.md").decode("utf-8")
        assert controlled["evidence"][0]["original_text"] in archive.read("bilingual.md").decode("utf-8")
        assert "应用原始数据的机器翻译审计不覆盖此节" in archive.read("bilingual.md").decode("utf-8")
        assert all("private.pdf" not in name and not name.startswith("/") for name in archive.namelist())
        report = json.loads(archive.read("report.json"))
        assert report["coverage"] == controlled["coverage"]
        assert next(c for c in report["claims"] if c["id"] == "C2")["status"] == "evidence_gap"
    with pytest.raises(FileExistsError):
        bridge.export_application_evidence(dual["controlled_evidence_bridge"], tmp_path / "new-run",
            raw_data=raw, parsed_data=parsed, translation_audit=dual["translation_audit"])


def test_actual_server_mount_post_status_and_signed_bundle_download(tmp_path):
    """Real server/route imports in subprocess; external queries/models mocked."""
    script = r'''
import asyncio, io, json, os, sys, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
root = Path(sys.argv[1]); out = Path(sys.argv[2])
sys.path.insert(0, str(root))
import server, routes.reports as reports, llm_integration as llm, main
main.run_query_pipeline = AsyncMock(side_effect=AssertionError('source forbidden'))
reports.BASE_DIR = out; reports.REPORTS_DIR = out/'tmp'/'reports'
reports.REPORTS_DIR.mkdir(parents=True)
llm.config.ENABLE_LLM = False
llm._translate_evidence_batch = AsyncMock(side_effect=AssertionError('model forbidden'))
fixture = json.loads((root/'.agents/skills/drug-research-report/tests/fixtures/evidence_bundle.json').read_text(encoding='utf-8'))
fixture['evidence'][0]['conditions'] = {'dose':'10 mg', 'n':None}
fixture['local_context'] = {'reference_library':{'status':'error','unclosed_items':[{'closed':False}]}, 'fulltext':{'status':'stale_index'}}
from httpx import AsyncClient, ASGITransport
async def exercise():
    assert '/api/reports/generate' in server.app.openapi()['paths']
    async with AsyncClient(transport=ASGITransport(app=server.app), base_url='http://testserver') as client:
        async def fresh_headers():
            response = await client.get('/api/csrf-token')
            assert response.status_code==200, response.text
            token=response.json()['csrf_token']; assert isinstance(token,str) and token
            return {'X-CSRF-Token':token}
        probe={'drug_name':'SYNTHETIC','include_llm_report':False,'evidence_bundle':fixture}
        response = await client.post('/api/reports/generate', json=probe)
        assert response.status_code==403, response.text
        response = await client.post('/api/reports/generate', json=probe, headers={'X-CSRF-Token':'invalid-synthetic-token'})
        assert response.status_code==403, response.text
        assert not reports._tasks
        bad = dict(fixture); bad['schema_version']=2
        headers = await fresh_headers()
        response = await client.post('/api/reports/generate', json={'drug_name':'SYNTHETIC','include_llm_report':False,'evidence_bundle':bad},headers=headers)
        assert response.status_code==400, response.text
        response = await client.post('/api/reports/generate', json=probe,headers=headers)
        assert response.status_code==403, response.text  # The consumed token cannot be reused.
        await asyncio.sleep(1.1)
        response = await client.post('/api/reports/generate', json={'drug_name':'SYNTHETIC','format':'pdf','include_llm_report':False,'evidence_bundle':fixture},headers=await fresh_headers())
        assert response.status_code==400, response.text
        response = await client.post('/api/reports/generate', json={'drug_name':'SYNTHETIC','format':'docx','include_llm_report':False,'evidence_bundle':fixture,'raw_data':{'FDA':{'note':'Original 10 mg. END-ASGI'}},'parsed_data':{'dose':'10 mg'}},headers=await fresh_headers())
        assert response.status_code==200, response.text
        task_id=response.json()['task_id']
        await asyncio.sleep(1.1)
        for _ in range(100):
            response = await client.get('/api/reports/status/'+task_id)
            assert response.status_code==200, response.text
            state=response.json()
            if state['status'] in ('completed','failed'): break
            await asyncio.sleep(0.25)
        assert state['status']=='completed', state
        assert state['report_bridge']['state']=='assembled_draft', state
        assert state['evidence_download_url'], state
        response = await client.get(state['evidence_download_url'].replace('sig=', 'sig=invalid'))
        assert response.status_code==403, response.text
        response = await client.get(state['evidence_download_url'])
        assert response.status_code==200, response.text
        assert response.headers['content-type']=='application/zip'
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            assert json.loads(z.read('evidence_bundle.json'))==fixture
            assert json.loads(z.read('parsed_data.json'))=={'dose':'10 mg'}
            assert 'END-ASGI' in z.read('bilingual.md').decode('utf-8')
            assert 'stale_index' in z.read('report.md').decode('utf-8')
            assert len(json.loads(z.read('report.json'))['sections'])==14
        await asyncio.sleep(1.1)  # Respect the real server's request-per-second limit.
        response = await client.get(state['download_url'])
        assert response.status_code==410, response.text
        # Stored task file path must stay under the permitted generated directories.
        task=reports._get_task(task_id); task.download_count=0; task.file_path=str(root/'README.md')
        await asyncio.sleep(1.1)
        response = await client.get(state['download_url'])
        assert response.status_code==403, response.text
        # Expiry reclaims the complete generated directory, never an outside target.
        import uuid
        generated_dir=Path(task.artifact_dir); assert (generated_dir/'raw_data.json').is_file()
        task.updated_at=0
        protected=out/'protected'/'keep.txt'; protected.parent.mkdir(); protected.write_text('keep',encoding='utf-8')
        outside_id=str(uuid.uuid4())
        reports._tasks[outside_id]=reports.ReportTask(outside_id,'SYNTHETIC','docx',True,False,
            status='failed',updated_at=0,artifact_dir=str(protected.parent),file_path=str(protected))
        assert reports._cleanup_expired_tasks()==2
        assert not generated_dir.exists()
        assert protected.read_text(encoding='utf-8')=='keep'
        assert (root/'README.md').is_file()
        assert main.run_query_pipeline.await_count==0
        assert llm._translate_evidence_batch.await_count==0
        # A finished partial source must count as finished without a green-success promotion.
        server.tasks['synthetic-stage2-partial'] = {'status':'DONE', 'drug_name':'SYNTHETIC',
            'sources_progress':[{'id':'health_canada','status':'partial'}, {'id':'pubmed','status':'success'}]}
        await asyncio.sleep(1.1)
        response = await client.get('/tasks/synthetic-stage2-partial')
        assert response.status_code==200, response.text
        summary = response.json()['progress_summary']
        assert summary['partial']==1 and summary['success']==1 and summary['percentage']==100
        assert summary['pending']==0 and summary['error']==0
    print('ASGI_CONTROLLED_HANDOFF_OK')
asyncio.run(exercise())
'''
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", ALERT_ENABLED="false", ENABLE_LLM="false",
               REPORT_HMAC_SECRET="synthetic-test-hmac", AUTH_ENABLED="false")
    for key in ("OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY", "MINIMAX_API_KEY"):
        env[key] = ""
    result = subprocess.run([sys.executable, "-c", script, str(ROOT), str(tmp_path)],
                            cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=45)
    assert result.returncode == 0, result.stdout[-5000:] + result.stderr[-5000:]
    assert "ASGI_CONTROLLED_HANDOFF_OK" in result.stdout
