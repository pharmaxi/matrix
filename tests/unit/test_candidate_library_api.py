"""Real API candidate contracts with synthetic registered originals only."""
import io
import json
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from reference_library.catalog import ReferenceLibrary
from reference_library.extraction_candidates import sha, source_root_sha256
from reference_library.fulltext import build_index
from routes.reference_library import router


@pytest.fixture
def candidate_api(tmp_path, monkeypatch):
    root = tmp_path / "original"
    (root / "files").mkdir(parents=True)
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w') as z:
        z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>SYNTHETIC registered Word</w:t></w:r></w:p></w:body></w:document>')
    payload = content.getvalue()
    digest = sha(payload)
    asset = "files/" + digest + ".docx"
    (root / asset).write_bytes(payload)
    row = dict(file_id="SYN001-F001", source_id="SYN001", asset_path=asset, bytes=len(payload), sha256=digest,
               format="docx", title="SYNTHETIC reference", source_title="SYNTHETIC", original_filename="source.docx",
               file_version="SYNTHETIC V1", file_status="candidate", keywords=[], topics=[], topic_ids=[],
               language="英文", publishing_jurisdiction="SYNTHETIC", kind="test", is_default=False,
               source_url="https://example.test/original", role="test", acquisition_state="synthetic original")
    catalog = dict(schema_version=1, catalog_version="SYNTHETIC", files=[row], sources=[dict(id="SYN001")],
                   topics=[], unclosed_items=[])
    (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    lib = ReferenceLibrary(root)
    units = []
    for n in (1, 2):
        units.append(dict(unit_id="SYN-"+str(n), location=dict(kind="word_block", block_kind="paragraph", part="word/document.xml", xml_path="/document[1]/body[1]/p[1]"),
                          text="SYNTHETIC original 5% "+str(n), text_sha256=sha("SYNTHETIC original 5% "+str(n)),
                          translation_status="pending", review_status="candidate", human_approved=False,
                          translation=dict(state="provided_candidate", text="合成储备溶液5% "+str(n),
                                           sha256=sha("合成储备溶液5% "+str(n)), review_status="pending")))
    process = dict(tool="SYNTHETIC", tool_version="test", ocr_performed=False,
                   ai_visual_transcription=False, visual_review="not_performed")
    bundle = dict(schema_version="s4-extraction-candidates/v1", bundle_id="SYNTHETIC", created_at="2026-10-05",
                  status="candidate", catalog_sha256=lib.fingerprint, catalog_text_sha256=lib.text_fingerprint,
                  source_root_sha256=source_root_sha256(lib), documents=[dict(file_id=row['file_id'],
                  source_sha256=digest, format="docx", method="native_ooxml", process=process,
                  scope=[u['location'] for u in units], coverage=dict(requested=2, extracted=2, unextracted=0,
                  limitations=["SYNTHETIC selected units only"]), units=units)])
    bundlepath = tmp_path / "bundle.json"
    bundlepath.write_text(json.dumps(bundle), encoding="utf-8")
    index = tmp_path / "candidate.sqlite"
    # One real registered Word paragraph with two candidate units exercises
    # location coverage and independent pagination without inventing pages.
    bundle['documents'][0]['scope'] = [units[0]['location']]
    bundle['documents'][0]['coverage'].update(requested=1, extracted=1)
    bundlepath.write_text(json.dumps(bundle), encoding="utf-8")
    build_index(lib, index, extraction_bundle=bundlepath)
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(root))
    monkeypatch.setenv("MATRIX_REFERENCE_CANDIDATE_BUNDLE", str(bundlepath))
    monkeypatch.setenv("MATRIX_REFERENCE_CANDIDATE_INDEX", str(index))
    monkeypatch.setenv("MATRIX_REFERENCE_INDEX", str(tmp_path / "default.sqlite"))
    app = FastAPI();app.include_router(router)
    return TestClient(app), root, bundlepath, index, bundle


def test_candidate_health_search_pagination_and_original_scope(candidate_api):
    client, root, bundlepath, index, bundle = candidate_api
    before = {p.relative_to(root): sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
    health = client.get('/api/library/candidates/status').json()
    assert health['status'] == 'ready' and health['human_approved'] is False
    assert health['coverage']['candidate_units'] == 2 and health['coverage']['requested_locations'] == 1
    result = client.get('/api/library/candidates/search', params=dict(q='储备溶液', limit=1)).json()
    assert result['total_hits'] == 2 and result['has_more']
    item = result['items'][0]
    assert item['matched_text_kind'] == 'candidate_translation' and item['original_excerpt'].startswith('SYNTHETIC')
    assert item['translation_status'] == 'pending' and item['human_approved'] is False
    second = client.get('/api/library/candidates/search', params=dict(q='储备溶液', limit=1, offset=1)).json()
    assert second['items'][0]['unit_id'] != item['unit_id'] and not second['has_more']
    assert client.get('/api/library/search', params=dict(q='储备溶液')).json()['total_hits'] == 0
    assert client.get('/api/library/fulltext', params=dict(q='储备溶液')).json()['status'] == 'not_indexed'
    assert before == {p.relative_to(root): sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('extra', ['bundle', 'index', 'topic', 'local_file'])
def test_http_caller_cannot_choose_paths_or_claim_filters(candidate_api, extra):
    client, *_ = candidate_api
    assert client.get('/api/library/candidates/search', params=dict(q='储备溶液', **{extra:'../private'})).status_code == 422
    assert client.get('/api/library/candidates/status', params={extra:'../private'}).status_code == 422


def test_missing_config_never_activates_other_index(candidate_api, monkeypatch):
    client, _, _, index, _ = candidate_api
    monkeypatch.delenv('MATRIX_REFERENCE_CANDIDATE_BUNDLE')
    assert client.get('/api/library/candidates/status').status_code == 503
    monkeypatch.delenv('MATRIX_REFERENCE_CANDIDATE_INDEX')
    data = client.get('/api/library/candidates/status').json()
    assert not data['ready'] and data['status'] == 'not_configured'
    monkeypatch.setenv('MATRIX_REFERENCE_CANDIDATE_BUNDLE','unused')
    monkeypatch.setenv('MATRIX_REFERENCE_CANDIDATE_INDEX',str(index.parent/'default.sqlite'))
    assert client.get('/api/library/candidates/status').status_code == 503


def test_missing_candidate_index_does_not_offer_default_index_repair(candidate_api):
    client, _, _, index, _ = candidate_api
    index.unlink()
    result = client.get('/api/library/candidates/search', params=dict(q='储备溶液')).json()
    assert result['status'] == 'not_indexed' and result['scope'] == 'explicit_candidate_extracted_text'
    assert '独立候选索引' in result['note'] and 'python -m reference_library index' not in result['note']
    health = client.get('/api/library/candidates/status').json()
    assert not health['ready'] and health['status'] == 'not_indexed'


@pytest.mark.parametrize('change', ['bundle', 'original', 'database'])
def test_changed_content_disables_view_and_never_returns_hits(candidate_api, change):
    client, root, bundlepath, index, bundle = candidate_api
    if change == 'bundle':
        bundle['documents'][0]['units'][0]['translation']['text'] = 'altered'
        bundlepath.write_text(json.dumps(bundle),encoding='utf-8')
    elif change == 'original':
        next((root/'files').iterdir()).write_bytes(b'changed original')
    else:
        index.write_bytes(b'not SQLite')
    health = client.get('/api/library/candidates/status').json()
    assert not health['ready'] and health['status'] == 'stale_index'
    result = client.get('/api/library/candidates/search', params=dict(q='储备溶液')).json()
    assert result['status'] == 'stale_index' and result['items'] == []
