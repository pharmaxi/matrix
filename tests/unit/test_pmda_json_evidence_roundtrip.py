"""Original PMDA source → audit/ledger → task JSON reload → complete ZIP.

Synthetic HTTP only. Keep all original controls and source text; never weaken
the snapshot gate to accommodate the previously omitted tuple-pair fields.
"""
from copy import deepcopy
import hashlib
import io
import json
from urllib.parse import parse_qs, urlencode
from unittest.mock import AsyncMock
import zipfile

import httpx
import pytest

from sources import pmda
from translation_quality import translate_payloads
from runtime_candidate_ledger import build_runtime_candidate_ledger, export_runtime_candidate_package, runtime_candidate_members

FORM = '''<form id="iyakuSearchForm" action="/PmdaSearch/iyakuSearch" method="POST">
<input name="nameWord" value=""><input name="opaqueControl" value="ORIGINAL-CONTROL">
<select name="ListRows"><option value="10">10</option></select>
<select name="koumoku1Value"><option value=""></option></select><input name="koumoku1Word" value=""></form>'''
ZERO = '<title>医療用医薬品 検索結果</title><p>条件に該当する添付文書はありませんでした。</p>'
RESULT = '''<title>医療用医薬品 検索結果</title><p>検索結果1件／全1ページ</p>
<table id="ResultList"><tr><td><a href="/PmdaSearch/iyakuDetail/GeneralList/SYN">合成新薬</a></td>
<td>合成新薬錠</td><td>合成会社</td><td><a href="/PmdaSearch/iyakuDetail/ResultDataSetPDF/SYN">添付文書</a></td>
<td><a href="https://www.info.pmda.go.jp/go/interview/SYN/IF.pdf">IF</a></td></tr></table>'''
LABEL = '<div id="HDR_PhyschemOfActIngredients"><h3>一般的名称</h3><p>合成新薬（SYNTHETIC novel ingredient）</p></div>'
ORIGINAL_IF = ('The single dose was 10 mg. No clinical approval or serious findings were established. ' * 40) + 'END ORIGINAL IF TEXT.'


@pytest.fixture
def original_source_http(monkeypatch):
    post_bodies = []
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url):
            return httpx.Response(200, text=FORM if url == pmda.PMDA_PRODUCT_SEARCH_URL else LABEL,
                                  request=httpx.Request('GET', url))
        async def post(self, url, **kwargs):
            post_bodies.append(kwargs['content'])
            fields = parse_qs(kwargs['content'])
            text = RESULT if fields.get('nameWord') == ['合成新薬'] or fields.get('koumoku1Value') == ['physchemofactingredients'] else ZERO
            return httpx.Response(200, text=text, request=httpx.Request('POST', url))
    monkeypatch.setattr(pmda.httpx, 'AsyncClient', lambda **kwargs: Client())
    monkeypatch.setattr(pmda, '_fetch_and_parse_if_pdf', AsyncMock(return_value={
        'pdf_path': '', 'pdf_url': 'https://www.info.pmda.go.jp/go/interview/SYN/IF.pdf',
        'pdf_parsed': True, 'if_data': {}, 'if_text': ORIGINAL_IF,
        'text_acquisition_scope': 'synthetic_received_if_text', 'error': None}))
    monkeypatch.setattr('sources.force_persist.force_persist', lambda *args: args[-1])
    return post_bodies


@pytest.mark.asyncio
@pytest.mark.parametrize('name', ['SYNTHETIC novel ingredient', '合成新薬'])
async def test_decorated_source_json_reload_keeps_every_control_and_complete_zip(original_source_http, tmp_path, name):
    # Exercise the public source wrapper, its actual native form parser and
    # attempt generation, not a replacement of _query_pmda_official.
    source = await pmda.query(name)
    assert source['status'] == 'success' and source['products'][0]['if_text'] == ORIGINAL_IF
    posts = [row for row in source['search_attempts'] if row['method'] == 'POST']
    assert len(posts) == len(original_source_http)
    for attempt, body in zip(posts, original_source_http):
        assert all(type(pair) is list and len(pair) == 2 for pair in attempt['form_fields'])
        assert urlencode([tuple(pair) for pair in attempt['form_fields']]) == body
        assert ['opaqueControl', 'ORIGINAL-CONTROL'] in attempt['form_fields']
    raw = {'pmda': source}
    parsed = {'pmda': {'text': ORIGINAL_IF}}
    _, _, audit = await translate_payloads(raw, parsed, translator=None)
    ledger = build_runtime_candidate_ledger(name, raw, parsed, audit)
    task_snapshot = json.loads(json.dumps({'raw': raw, 'parsed': parsed, 'audit': audit, 'ledger': ledger}, ensure_ascii=False))
    raw2, parsed2, audit2, ledger2 = (task_snapshot[key] for key in ('raw', 'parsed', 'audit', 'ledger'))
    assert build_runtime_candidate_ledger(name, raw2, parsed2, audit2) == ledger2
    form_units = [unit for unit in ledger2['units'] if '/form_fields/' in unit['json_pointer']]
    assert len(form_units) == sum(2 * len(attempt['form_fields']) for attempt in posts)
    assert all(unit['original_review'] == 'pending' and not unit['human_approved'] for unit in ledger2['units'])
    fixed_report = b'SYNTHETIC fixed report bytes, not a medical delivery'
    exported = export_runtime_candidate_package(tmp_path / 'package', name, raw2, parsed2, audit2, ledger2,
                                                generated_report=('report.docx', fixed_report))
    with zipfile.ZipFile(exported['zip_path']) as archive:
        assert set(archive.namelist()) == {'raw_data.json', 'parsed_data.json', 'translation_audit.json',
                                         'runtime_candidate_ledger.json', 'runtime_candidate_bilingual.md',
                                         'runtime_candidate_manifest.json', 'report.docx'}
        assert json.loads(archive.read('raw_data.json')) == raw2
        assert json.loads(archive.read('parsed_data.json')) == parsed2
        assert json.loads(archive.read('translation_audit.json')) == audit2
        assert json.loads(archive.read('runtime_candidate_ledger.json')) == ledger2
        assert archive.read('report.docx') == fixed_report
        assert ORIGINAL_IF in archive.read('runtime_candidate_bilingual.md').decode('utf-8')
        manifest = json.loads(archive.read('runtime_candidate_manifest.json'))
        assert manifest['generated_report_included'] and not manifest['medical_approval'] and not manifest['human_approved']
        assert all(hashlib.sha256(archive.read(member['path'])).hexdigest() == member['sha256'] for member in manifest['members'])
    changed = deepcopy(raw2); changed['pmda']['products'][0]['if_text'] += 'CHANGED'
    with pytest.raises(ValueError, match='runtime_candidate_ledger'):
        runtime_candidate_members(name, changed, parsed2, audit2, ledger2)


@pytest.mark.asyncio
async def test_legacy_tuple_omission_still_refused_after_json_not_silently_repaired(original_source_http):
    source = await pmda.query('合成新薬')
    raw = {'pmda': source}
    for attempt in source['search_attempts']:
        if 'form_fields' in attempt:
            attempt['form_fields'] = [tuple(pair) for pair in attempt['form_fields']]
    parsed = {}
    _, _, audit = await translate_payloads(raw, parsed, translator=None)
    ledger = build_runtime_candidate_ledger('合成新薬', raw, parsed, audit)
    stored = json.loads(json.dumps({'raw': raw, 'parsed': parsed, 'audit': audit, 'ledger': ledger}, ensure_ascii=False))
    assert ledger['input_snapshots']['raw_data_sha256'] == hashlib.sha256(
        json.dumps(stored['raw'], ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError, match='audit omitted fields or has unbound segments'):
        runtime_candidate_members('合成新薬', stored['raw'], stored['parsed'], stored['audit'], stored['ledger'])
