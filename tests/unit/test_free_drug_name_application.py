"""Real ASGI endpoints; optional suggestions are not a query admission gate."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def test_literal_chinese_and_english_submit_when_no_suggestions(tmp_path):
    script = r'''
import asyncio, json, sys
from pathlib import Path
from unittest.mock import AsyncMock
root,out=map(Path,sys.argv[1:3]);sys.path.insert(0,str(root))
import server
from httpx import AsyncClient,ASGITransport
server.BASE_DIR=out
(out/'dist').mkdir();(out/'dist'/'index.html').write_text('<html>synthetic frontend</html>',encoding='utf-8')
app=server.create_app()
server._search_inn_database=lambda query,limit: []
server._drug_matcher.match=lambda query: {'level':0}
server.fda_drugs.search_drug_by_name=AsyncMock(side_effect=RuntimeError('synthetic retrieval failure'))
server.ema.search_medicine=AsyncMock(return_value=[])
server.pmda.search_drug=AsyncMock(return_value=[])
submitted=[]
class CapturingExecutor:
 def submit(self,fn,*args):submitted.append(args)
server.EXECUTOR=CapturingExecutor()
async def run():
 async with AsyncClient(transport=ASGITransport(app=app),base_url='http://testserver') as client:
  async def csrf():
   token=await client.get('/api/csrf-token');assert token.status_code==200,token.text
   return {'X-CSRF-Token':token.json()['csrf_token']}
  page=await client.get('/');assert page.status_code==200 and 'synthetic frontend' in page.text
  assert (await client.post('/query',json={'drug_name':'Omaveloxolone'})).status_code==403
  for name in ['非奈利酮片','未收录药物甲','Omaveloxolone','Finerenone Tablets']:
   hints=(await client.get('/api/drugs/search',params={'q':name,'limit':5})).json()
   assert hints['results']==[],hints
   assert hints['suggestions_required_for_query'] is False
   assert any(row['status']=='error' for row in hints['external_attempts'])
   body={'drug_name':name,'dosage_form':'自定义剂型','specification':'10 mg','selected_datasources':['pubmed']}
   if any('\u4e00'<=char<='\u9fff' for char in name):body['drug_name_cn']=name
   response=await client.post('/query',json=body,headers=await csrf())
   assert response.status_code==200,response.text
   assert response.json()['status']=='PENDING'
   assert submitted[-1][0]==name
   assert submitted[-1][-2:]==('自定义剂型','10 mg')
  assert len(submitted)==4
  invalid=await client.post('/query',json={'drug_name':'  '},headers=await csrf())
  assert invalid.status_code==400
asyncio.run(run())
'''
    environment={**os.environ, 'ENABLE_LLM':'false','ENABLE_TRANSLATION':'false',
                 'RATE_LIMIT_ENABLED':'false','REPORT_HMAC_SECRET':'synthetic-only-free-name-test'}
    result=subprocess.run([sys.executable,'-X','utf8','-c',script,str(ROOT),str(tmp_path)],
                          cwd=tmp_path,env=environment,text=True,capture_output=True,timeout=45)
    assert result.returncode == 0, result.stdout + result.stderr
