"""Actual ordinary worker/source-download integration, entirely offline."""
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def test_ordinary_worker_and_existing_query_source_download_keep_candidates_task_bound(tmp_path):
    script = r'''
import asyncio, io, json, sys, zipfile
from pathlib import Path
from unittest.mock import AsyncMock
root, out = map(Path, sys.argv[1:3]); sys.path.insert(0,str(root))
import server, routes.reports as reports, main, llm_integration as llm, report_generator
llm.config.ENABLE_LLM=False
llm.config.OUTPUT_DIR=out/'output'; llm.config.OUTPUT_DIR.mkdir()
reports.BASE_DIR=out; reports.REPORTS_DIR=out/'tmp'/'reports'; reports.REPORTS_DIR.mkdir(parents=True)
local={'status':'not_found','keyword_matches':[],'general_references':[]}
llm._with_reference_preflight=lambda drug,raw: {**raw,'reference_library':raw.get('reference_library',local)}
llm._translate_evidence_batch=AsyncMock(side_effect=AssertionError('model forbidden'))
raw={'pubmed':{'status':'success','coverage':{'retrieved':1,'total_hits':50,'truncated':True,'search_complete':False},
               'articles':[{'pmid':'SYN-1','url':'https://example.test/synthetic','abstract':'A synthetic dose of 10 mg was not evaluated.'}]},
     'nmpa':{'status':'error','note':'Synthetic source failure'},
     'Chinese':{'status':'success','text':'中文原句完整保留。'}}
parsed={'parsed_body':{'text':'A parsed synthetic text.'}}
main.run_query_pipeline=AsyncMock(return_value=raw)
main.parse_and_summarize=lambda data,drug: parsed
from httpx import AsyncClient, ASGITransport
async def exercise():
  generated_paths={}
  async with AsyncClient(transport=ASGITransport(app=server.app),base_url='http://testserver') as client:
    for fmt in ('docx','markdown','zip'):
      import uuid
      tid=str(uuid.uuid4())
      task=reports.ReportTask(tid,'SYNTHETIC',fmt,True,False)
      reports._tasks[tid]=task
      await asyncio.to_thread(reports._run_report_generation,tid)
      assert task.status=='completed',(fmt,task.error)
      generated_paths[fmt]=Path(task.file_path)
      status=(await client.get('/api/reports/status/'+tid)).json()
      assert status['report_bridge']['state']=='not_provided'
      assert status['candidate_download_url'] and not status['evidence_download_url']
      if fmt=='zip':
        with zipfile.ZipFile(task.file_path) as z:
          assert {'report.docx','report.md','sources.zip','runtime_candidate_ledger.json','translation_audit.json','parsed_data.json'} <= set(z.namelist())
      url=status['candidate_download_url']
      response=await client.get(url.replace('package=candidates','package=evidence'));assert response.status_code==404,response.text
      response=await client.get(url.replace('package=candidates','package=unknown'));assert response.status_code==400,response.text
      response=await client.get(url.replace('sig=','sig=invalid'));assert response.status_code==403,response.text
      response=await client.get(url); assert response.status_code==200,response.text
      with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        ledger=json.loads(z.read('runtime_candidate_ledger.json'))
        audit=json.loads(z.read('translation_audit.json'))
        assert ledger['drug']=='SYNTHETIC' and ledger['coverage']['clinical_claims_created']==0
        assert json.loads(z.read('raw_data.json'))['pubmed']==raw['pubmed']
        assert json.loads(z.read('parsed_data.json'))==parsed
        assert audit['status']=='unverified'
        assert not ledger['medical_approval']
        assert any(u['original_text']=='中文原句完整保留。' for u in ledger['units'])
        assert all(u['document_state']=='runtime_payload_field' and not u['human_approved'] for u in ledger['units'])
        assert next(s for s in ledger['sources'] if s['source_key']=='pubmed')['coverage']['truncated'] is True
        report_member={'docx':'report.docx','markdown':'report.md','zip':'report.zip'}[fmt]
        assert z.read(report_member)==Path(task.file_path).read_bytes()
        assert json.loads(z.read('runtime_candidate_manifest.json'))['generated_report_included'] is True
        assert 'evidence_bundle.json' not in z.namelist() and 'reviewed_evidence_dossier.json' not in z.namelist()
      response=await client.get(status['download_url']); assert response.status_code==410,response.text
    # Real existing query source route uses only the stored current task objects.
    dual=await llm.generate_dual_report('SYNTHETIC',raw,parsed,allow_llm=False)
    data={**raw,'reference_library':local}
    import hashlib
    query_report=out/'output'/'synthetic-query'/'report.docx';query_report.parent.mkdir()
    query_report.write_bytes(generated_paths['docx'].read_bytes())
    report_binding={'path':str(query_report.resolve()),'member':'report.docx','sha256':hashlib.sha256(query_report.read_bytes()).hexdigest()}
    server.tasks['synthetic-runtime-source']={'status':'DONE','drug_name':'SYNTHETIC','result':{
      'drug_name':'SYNTHETIC','data':data,'parsed_data':parsed,'translation_audit':dual['translation_audit'],
      'runtime_candidate_ledger':dual['runtime_candidate_ledger'],'report_path':str(query_report),
      'runtime_report_binding':report_binding}}
    response=await client.get('/tasks/synthetic-runtime-source/download/sources');assert response.status_code==200,response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
      assert json.loads(z.read('runtime_candidate_ledger.json'))==dual['runtime_candidate_ledger']
      assert json.loads(z.read('parsed_data.json'))==parsed
      assert '中文原句完整保留。' in z.read('runtime_candidate_bilingual.md').decode('utf-8')
      assert z.read('report.docx')==query_report.read_bytes()
    # Ordinary downloads keep real Unicode names and only operator-captured
    # source documents, never paths supplied at download time.
    import copy
    from urllib.parse import unquote
    from runtime_source_documents import capture_documents
    server.config.CACHE_DIR=out/'cache';server.config.CACHE_DIR.mkdir(exist_ok=True)
    pdf=server.config.CACHE_DIR/'synthetic.pdf';pdf.write_bytes(b'%PDF-1.7\nSYNTHETIC-ORIGINAL-PDF')
    for name in ('ドチヌラド','SYNTHETIC中文','plain name'):
      bound_data={**data,'pmda':{'status':'partial','pdf_path':str(pdf),'pdf_url':'https://example.test/original.pdf'}}
      bound_dual=await llm.generate_dual_report(name,bound_data,parsed,allow_llm=False)
      stored=copy.deepcopy(server.tasks['synthetic-runtime-source'])
      stored['drug_name']=name;stored['result'].update(drug_name=name,data=bound_data,
        translation_audit=bound_dual['translation_audit'],runtime_candidate_ledger=bound_dual['runtime_candidate_ledger'],
        runtime_source_documents=capture_documents(bound_data,server.config.CACHE_DIR))
      server.tasks['unicode-source']=stored
      response=await client.get('/tasks/unicode-source/download/sources');assert response.status_code==200,response.text
      disposition=response.headers['content-disposition'];disposition.encode('ascii')
      assert unquote(disposition.split("filename*=UTF-8''",1)[1]).startswith(name+'_sources_')
      with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert z.read('source_documents/0001_synthetic.pdf')==pdf.read_bytes()
        manifest=json.loads(z.read('runtime_candidate_manifest.json'))
        assert all(hashlib.sha256(z.read(row['path'])).hexdigest()==row['sha256'] for row in manifest['members'])
      stored['result']['report_text']='# SYNTHETIC body';server.tasks['unicode-source']=stored
      for suffix in ('standard','llm'):
        response=await client.get('/tasks/unicode-source/report/'+suffix)
        assert response.status_code==200,response.text
        disposition=response.headers['content-disposition'];disposition.encode('ascii')
        assert unquote(disposition.split("filename*=UTF-8''",1)[1]).startswith(name+'_')
    pdf.write_bytes(b'%PDF-1.7\nTAMPERED')
    response=await client.get('/tasks/unicode-source/download/sources');assert response.status_code==409,response.status_code
    stored=server.tasks['synthetic-runtime-source'];stored['result']['parsed_data']={'tampered':'changed'}
    server.tasks['synthetic-runtime-source']=stored
    response=await client.get('/tasks/synthetic-runtime-source/download/sources');assert response.status_code==409,response.status_code
    stored['result']['parsed_data']=parsed;server.tasks['synthetic-runtime-source']=stored
    original_report=query_report.read_bytes();query_report.write_bytes(b'tampered-report')
    response=await client.get('/tasks/synthetic-runtime-source/download/sources');assert response.status_code==409,response.status_code
    query_report.write_bytes(original_report)
    outside=out/'protected.docx';outside.write_bytes(b'NEVER-PACK-UNKNOWN-PATH')
    stored['result']['report_path']=str(outside)
    stored['result']['runtime_report_binding']={'path':str(outside.resolve()),'member':'report.docx','sha256':hashlib.sha256(outside.read_bytes()).hexdigest()}
    server.tasks['synthetic-runtime-source']=stored
    response=await client.get('/tasks/synthetic-runtime-source/download/sources');assert response.status_code==409,response.status_code
    server.tasks['synthetic-runtime-old']={'status':'DONE','result':{'drug_name':'SYNTHETIC','data':raw}}
    response=await client.get('/tasks/synthetic-runtime-old/download/sources');assert response.status_code==200,response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
      assert 'runtime_candidate_ledger.json' not in z.namelist()
      assert json.loads(z.read('runtime_candidates_not_available.json'))['status']=='not_available'
    assert main.run_query_pipeline.await_count==3
    assert llm._translate_evidence_batch.await_count==0
  print('OFFLINE_ORDINARY_RUNTIME_CANDIDATES_OK')
asyncio.run(exercise())
'''
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHON_DOTENV_DISABLED="1", ENABLE_LLM="false", ALERT_ENABLED="false",
               AUTH_ENABLED="false", RATE_LIMIT_ENABLED="false", REPORT_HMAC_SECRET="synthetic-runtime-not-production")
    for key in ("OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY", "MINIMAX_API_KEY"):
        env[key] = ""
    result = subprocess.run([sys.executable, "-c", script, str(ROOT), str(tmp_path)], cwd=tmp_path,
                            env=env, capture_output=True, text=True, encoding="utf-8", timeout=45)
    assert result.returncode == 0, result.stdout[-8000:] + result.stderr[-8000:]
    assert "OFFLINE_ORDINARY_RUNTIME_CANDIDATES_OK" in result.stdout
