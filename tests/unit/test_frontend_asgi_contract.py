"""Actual ASGI regression tests; all writes and queued work stay synthetic."""
import os
import subprocess
import sys
from pathlib import Path

def test_json_query_cancel_static_and_report_contract(tmp_path):
    root=Path(__file__).resolve().parents[2]
    script=r'''
import os,sys,json
from pathlib import Path
from unittest.mock import Mock
root=Path(sys.argv[1]);tmp=Path(sys.argv[2]);os.chdir(tmp);sys.path.insert(0,str(root))
os.environ['REPORT_HMAC_SECRET']='synthetic-asgi-contract'
import config
config.ENABLE_LLM=False;config.RATE_LIMIT_ENABLED=False;config.ALERT_ENABLED=False;config.AUTH_ENABLED=False
from task_queue_persistent import PersistentTaskQueue
original=PersistentTaskQueue.__init__
def init(self,db_path='data/tasks.db',ttl_days=7): return original(self,tmp/'tasks.db',ttl_days)
PersistentTaskQueue.__init__=init
import server
from fastapi.testclient import TestClient
server.EXECUTOR=Mock()
server.BASE_DIR=tmp
frontend=tmp/'pharmaintel-ui'/'dist';frontend.mkdir(parents=True);(frontend/'index.html').write_text('<html><body>SYNTHETIC frontend</body></html>')
app=server.create_app()
with TestClient(app) as client:
    def headers():
        res=client.get('/api/csrf-token');assert res.status_code==200,res.text
        return {'X-CSRF-Token':res.json()['csrf_token']}
    assert client.get('/').headers['content-type'].startswith('text/html')
    for path in ['/health','/api/datasources','/api/tasks/recent','/api/drugs/search?q=metformin&auto_external=false']:
        response=client.get(path);assert response.status_code==200,(path,response.text)
        assert response.headers['content-type'].startswith('application/json')
    query={'drug_name':'SYNTHETIC','selected_datasources':['fda'],'dosage_form':'缓释微丸','specification':'37.5 mg/0.5 mL'}
    assert client.post('/query',json=query).status_code==403
    for choice in [[],['unknown-source']]:
        res=client.post('/query',json={**query,'selected_datasources':choice},headers=headers())
        assert res.status_code==400,res.text
    assert not server.EXECUTOR.submit.called
    res=client.post('/query',json=query,headers=headers());assert res.status_code==200,res.text
    task_id=res.json()['task_id'];entry=server.tasks[task_id]
    assert entry['dosage_form']==query['dosage_form'] and entry['specification']==query['specification']
    assert server.EXECUTOR.submit.call_args.args[-2:]==(query['dosage_form'],query['specification'])
    assert client.post('/tasks/'+task_id+'/cancel').status_code==403
    res=client.post('/tasks/'+task_id+'/cancel',headers=headers());assert res.status_code==200,res.text
    assert res.json()['status']=='CANCELLED'
    server.tasks.update(task_id,status='DONE',result={'stale':True})
    state=client.get('/tasks/'+task_id).json();assert state['done'] and state['status']=='CANCELLED' and 'result' not in state
    assert client.post('/tasks/missing/cancel',headers=headers()).status_code==404
    from routes.reports import ReportGenerateRequest
    dto=ReportGenerateRequest(drug_name='SYNTHETIC',format='docx',include_llm_report=False)
    assert dto.drug_name=='SYNTHETIC'
    assert '/api/reports/status/{task_id}' in app.openapi()['paths']
    response=client.post('/api/reports/generate',json={'task_id':task_id,'format':'word'},headers=headers())
    assert response.status_code==400 and 'body.drug_name' in response.text and 'body.task_id' in response.text,response.text
    print('ASGI contracts passed')
'''
    result=subprocess.run([sys.executable,'-c',script,str(root),str(tmp_path)],cwd=tmp_path,env={**os.environ,'PYTHONUTF8':'1'},text=True,encoding='utf-8',capture_output=True,timeout=60)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    assert 'ASGI contracts passed' in result.stdout
