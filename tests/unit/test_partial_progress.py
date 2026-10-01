"""Finished retrieval gaps are not success or ongoing work/medical approval."""
import ast
import logging
from pathlib import Path

import pytest
from models.query_request import QueryRequest, QueryResult, QueryStatus, StandardizedQueryResponse

ROOT = Path(__file__).resolve().parents[2]


def actual_functions(filename, names, namespace):
    tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in nodes} == names
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), namespace)


@pytest.mark.parametrize('result,expected', [
    ({'status': 'success', 'coverage': {'state': 'partial'}}, 'partial'),
    ({'status': 'success', 'coverage': {'search_complete': False}}, 'partial'),
    ({'status': 'success', 'coverage': {'truncated': True}}, 'partial'),
    ({'status': 'success', 'coverage': {'retrieved': 2, 'total_hits': 20}}, 'partial'),
    ({'status': 'success'}, 'success'),
    ({'status': 'not_found', 'coverage': {'search_complete': False}}, 'not_found'),
    ({'status': 'error', 'coverage': {'state': 'partial'}}, 'error'),
    ({'status': 'unknown'}, 'error'), (None, 'error'),
])
def test_main_progress_reuses_report_retrieval_criteria(result, expected):
    ns = {}
    actual_functions('llm_integration.py', {'_retrieval_state'}, ns)
    actual_functions('main.py', {'source_progress_state'}, ns)
    assert ns['source_progress_state'](result) == expected


def test_actual_progress_message_describes_finished_partial():
    class Store(dict):
        def update(self, task_id, **values):
            self[task_id].update(values)
    tasks = Store({'synthetic': {'sources_progress': [{'id': 'health_canada', 'status': 'running'}]}})
    ns = {'logger': logging.getLogger(__name__), 'SOURCE_PROGRESS_INFO': {'Health Canada': {'id': 'health_canada', 'name': 'Health Canada'}}}
    actual_functions('main.py', {'_update_source_status'}, ns)
    ns['_update_source_status']('synthetic', 'Health Canada', 'partial', tasks_db=tasks)
    progress = tasks['synthetic']['sources_progress'][0]
    assert progress['status'] == 'partial'
    assert '查询已结束' in progress['message'] and '覆盖仍有缺口' in progress['message']


def test_partial_only_response_is_finished_partial_not_running_or_success():
    response = StandardizedQueryResponse(QueryRequest('synthetic'))
    assert response.overall_status == QueryStatus.PENDING
    response.add_result(QueryResult('synthetic', 'health_canada', status=QueryStatus.PARTIAL))
    response.finalize()
    assert response.overall_status == QueryStatus.PARTIAL
    assert response.success_count == 0 and response.partial_count == 1
    assert response.to_dict()['partial_count'] == 1


def test_partial_plus_running_remains_running_until_all_end():
    response = StandardizedQueryResponse(QueryRequest('synthetic'))
    response.add_result(QueryResult('synthetic', 'fda', status=QueryStatus.PARTIAL))
    response.add_result(QueryResult('synthetic', 'ema', status=QueryStatus.RUNNING))
    assert response.overall_status == QueryStatus.RUNNING
