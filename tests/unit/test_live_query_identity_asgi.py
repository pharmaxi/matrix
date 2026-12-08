"""Real server.app requests in a disposable source copy, without workers.

The subprocess isolates import-time task stores and app singletons. HTTP POSTs
only capture EXECUTOR submissions. Selected captured tasks are then explicitly
replayed synchronously through the actual pipeline with fake HTTP and report
export dependencies; no network, paid model, service port or Office is used.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def reset_config():
    """The app/config exist only in the disposable child process.

    Shadow the repository's in-process reset fixture here: importing production
    config in the parent would create cache/output paths before isolation.
    This test module neither imports nor mutates that parent singleton.
    """
    yield

PROBE = r'''
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import server
import config
import main
import reference_library
import report_generator
from sources import fda_drugs

submissions = []
server.EXECUTOR = SimpleNamespace(submit=lambda *args, **kwargs: submissions.append((args, kwargs)))
captures = []
negative_cases = []

async def csrf(client):
    result = await client.get('/api/csrf-token')
    assert result.status_code == 200
    return {'X-CSRF-Token': result.json()['csrf_token']}

async def requests():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url='http://testserver') as client:
        for endpoint in ('/query', '/api/drug-query'):
            route = next(row for row in server.app.routes if getattr(row, 'path', '') == endpoint)
            assert route.endpoint.__module__ == 'server', 'Exercise create_app handlers, not the unmounted split router'
            for name in ('MiXeD Unknown', 'Warfarin Sodium', '华法林钠'):
                payload = {'drug_name': name, 'dosage_form': '片剂', 'specification': '3 mg'}
                if endpoint == '/query':
                    payload['selected_datasources'] = ['fda']
                response = await client.post(endpoint, json=payload, headers=await csrf(client))
                assert response.status_code == 200, response.text
                task_id = response.json()['task_id']
                args, kwargs = submissions[-1]
                assert args[0] is server.run_pipeline_sync
                assert kwargs == {}
                assert server.tasks[task_id]['drug_name'] == args[1] == name
                assert args[2] == task_id
                if endpoint == '/query':
                    assert args[3] == ['fda']
                captures.append({'endpoint': endpoint, 'name': name, 'task_id': task_id,
                                 'submission': len(submissions) - 1,
                                 'stored_name': server.tasks[task_id]['drug_name'],
                                 'dispatched_name': args[1], 'source_ids': args[3]})

        before = len(submissions)
        for endpoint, payload, expected in (
            ('/query', {'drug_name': ''}, 400),
            ('/query', {}, 422),
            ('/api/drug-query', {'drug_name': 'Warfarin Sodium', 'dosage_form': '片剂', 'specification': 'invalid'}, 400),
        ):
            response = await client.post(endpoint, json=payload, headers=await csrf(client))
            assert response.status_code == expected, response.text
            negative_cases.append({'endpoint': endpoint, 'status': response.status_code})
        for endpoint in ('/query', '/api/drug-query'):
            response = await client.post(endpoint, json={'drug_name': 'Warfarin Sodium', 'dosage_form': '片剂',
                                                        'specification': '3 mg'}, headers={'X-CSRF-Token': 'invalid'})
            assert response.status_code == 403, response.text
            negative_cases.append({'endpoint': endpoint, 'status': response.status_code})
        assert len(submissions) == before, 'Invalid requests must not dispatch a worker'

        response = await client.post('/query', json={'drug_name': 'MiXeD Unknown', 'selected_datasources': ['not-a-source']},
                                     headers=await csrf(client))
        assert response.status_code == 400
        negative_cases.append({'endpoint': '/query', 'status': response.status_code})
        assert len(submissions) == before, 'Unknown datasource must be rejected before worker dispatch'

asyncio.run(requests())

# No worker was executed by either HTTP handler. For the end-to-end dispatch
# contract, explicitly replay only captured /query tasks through actual code.
# All outbound HTTP is replaced at the final FDA transport dependency, so the
# adapter itself still builds/preserves native API parameters and identities.
http_calls = []
async def fake_http(url, params, timeout):
    http_calls.append({'url': url, 'params': dict(params)})
    payload = {'meta': {'results': {'total': 1}}, 'results': [{'openfda': {
        'generic_name': ['WARFARIN SODIUM'], 'substance_name': ['WARFARIN SODIUM'],
        'brand_name': ['SYNTHETIC'], 'application_number': ['NDA000000']}}]}
    return httpx.Response(200, json=payload, request=httpx.Request('GET', url, params=params))

fda_drugs._fetch_with_retry_async = fake_http
fda_drugs._FDA_CACHE = {}
config.ENABLE_LLM = False
reference_library.preflight = lambda drug, form='', strength='': {
    'status': 'unavailable', 'document_state': 'metadata_only',
    'query_context': {'drug_name': drug, 'dosage_form': form, 'specification': strength},
    'note': 'Isolated test has no real reference library'}
server.generate_dual_report = AsyncMock(return_value={
    'template_report': '# Synthetic offline export fixture', 'llm_report': None,
    'llm_status': 'disabled', 'translation_audit': {'status': 'not_performed'}})
fake_docx = config.OUTPUT_DIR / 'offline-test-export.docx'
fake_docx.parent.mkdir(parents=True, exist_ok=True)
fake_docx.write_bytes(b'not a real Office deliverable; unit test only')
report_generator.save_dual_report = lambda *args, **kwargs: {'template_docx': fake_docx, 'llm_docx': None}

routing_results = []
for capture in (row for row in captures if row['endpoint'] == '/query' and row['name'] != 'MiXeD Unknown'):
    args, kwargs = submissions[capture['submission']]
    result = args[0](*args[1:], **kwargs)
    assert result['status'] == 'DONE', result
    assert result['drug_name'] == capture['name']
    assert set(result['data']) == {'fda', 'reference_library'}, 'Selected source cannot expand to other adapters'
    source = result['data']['fda']
    context = source['query_context']
    native = source['native_queries'][0]
    assert context['requested_name'] == capture['name']
    assert context['routed_query'] == native['requested_name'] == 'warfarin sodium'
    assert native['params']['search'] == 'openfda.generic_name:"warfarin sodium"'
    assert context['unsupported_filters'] == ['dosage_form', 'specification']
    assert context['product_identity_verified'] is False
    assert source['identity_status'] == 'candidate_only'
    assert source['products'][0]['api_identity']['generic_name'] == ['WARFARIN SODIUM']
    assert server.tasks[capture['task_id']]['result']['data']['fda']['query_context']['requested_name'] == capture['name']
    routing_results.append({'requested_name': context['requested_name'], 'routed_query': context['routed_query'],
                            'native_requested_name': native['requested_name'], 'native_search': native['params']['search'],
                            'unsupported_filters': context['unsupported_filters'],
                            'product_identity_verified': context['product_identity_verified']})

assert len(http_calls) == 1, 'The source cache can reuse canonical input while request context remains distinct'
before = len(http_calls)
server.tasks['direct-invalid'] = {'status': 'PENDING', 'drug_name': 'MiXeD Unknown'}
invalid_result = server.run_pipeline_sync('MiXeD Unknown', 'direct-invalid', ['not-a-source'], '', '片剂', '3 mg')
assert invalid_result['status'] == 'ERROR' and 'not-a-source' in invalid_result['error_detail']
assert len(http_calls) == before, 'Unknown source IDs cannot fall back to all adapters'
print('ASGI_IDENTITY_RESULT=' + json.dumps({'scope': 'real isolated app, no worker/network/model/Office',
      'captures': captures, 'negative_cases': negative_cases, 'routing_results': routing_results,
      'fake_http_calls': http_calls, 'invalid_selection_status': invalid_result['status']}, ensure_ascii=False))
'''


@pytest.fixture(scope="module")
def actual_app_result(tmp_path_factory):
    directory = tmp_path_factory.mktemp("actual-query-app")
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8").split("\0")
    relative_paths = {Path(name) for name in tracked if name and Path(name).suffix in {".py", ".json", ".yaml", ".yml"}
                      and not name.startswith(("tests/", "docs/", "tmp/", "cache/", "output/"))}
    relative_paths.update({Path("drug_identity.py"), Path("reviewed_evidence_compiler.py"), Path("task_lifecycle.py")})
    for relative in relative_paths:
        source = ROOT / relative
        if source.is_file():
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    environment = os.environ.copy()
    environment.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", ALERT_ENABLED="false", ENABLE_LLM="false",
                       AUTH_ENABLED="false", RATE_LIMIT_ENABLED="false", METRICS_ENABLED="false",
                       CACHE_ENABLED="true", CACHE_TYPE="memory", REDIS_URL="",
                       REPORT_HMAC_SECRET="synthetic-isolated-query-test")
    for key in ("OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY", "MINIMAX_API_KEY",
                "PUBMED_API_KEY", "MINERU_API_KEY", "AUTH_ADMIN_API_KEY"):
        environment[key] = ""
    completed = subprocess.run([sys.executable, "-c", PROBE], cwd=directory, env=environment,
                               capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert completed.returncode == 0, completed.stdout[-5000:] + completed.stderr[-6000:]
    marker = next(line for line in completed.stdout.splitlines() if line.startswith("ASGI_IDENTITY_RESULT="))
    return json.loads(marker.split("=", 1)[1])


@pytest.mark.parametrize("endpoint", ["/query", "/api/drug-query"])
@pytest.mark.parametrize("name", ["MiXeD Unknown", "Warfarin Sodium", "华法林钠"])
def test_actual_app_retains_requested_and_dispatched_name(actual_app_result, endpoint, name):
    capture = next(row for row in actual_app_result["captures"] if row["endpoint"] == endpoint and row["name"] == name)
    assert capture["stored_name"] == capture["dispatched_name"] == name


def test_actual_http_to_pipeline_to_adapter_preserves_routing_and_native_trace(actual_app_result):
    assert {row["requested_name"] for row in actual_app_result["routing_results"]} == {"Warfarin Sodium", "华法林钠"}
    assert all(row["routed_query"] == row["native_requested_name"] == "warfarin sodium"
               for row in actual_app_result["routing_results"])
    assert len(actual_app_result["fake_http_calls"]) == 1


def test_actual_invalid_request_csrf_and_source_selection_stay_enforced(actual_app_result):
    assert [row["status"] for row in actual_app_result["negative_cases"]] == [400, 422, 400, 403, 403, 400]
    assert actual_app_result["invalid_selection_status"] == "ERROR"
