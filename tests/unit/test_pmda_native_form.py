"""PMDA native name discovery, target-label proof, and failure boundaries."""
import hashlib
from unittest.mock import AsyncMock
import httpx
import pytest
from sources import pmda

FORM='''<form id="iyakuSearchForm" action="/PmdaSearch/iyakuSearch" method="POST">
<input name="nameWord" value=""><select name="ListRows"><option value="10">10</option></select>
<select name="koumoku1Value"><option value=""></option></select><input name="koumoku1Word" value="">
<select name="howtoRdSearchSel"><option value="or">or</option></select></form>'''

def result_page(generic='ドチヌラド',brand='ユリス錠',total=1,pages=1):
 return f'''<title>医療用医薬品 検索結果</title><p>検索結果{total}件／全{pages}ページ</p>
<table id="ResultList"><tr><th>一般名</th></tr><tr><td><a href="/PmdaSearch/iyakuDetail/GeneralList/1">{generic}</a></td>
<td>{brand}</td><td>Manufacturer</td><td><a href="/PmdaSearch/iyakuDetail/ResultDataSetPDF/1_2_3">PDF</a></td>
<td><a href="https://www.info.pmda.go.jp/go/interview/1/1_2_3_1F.pdf">IF</a></td></tr></table>'''

ZERO='<title>医療用医薬品 検索結果</title><p>条件に該当する添付文書はありませんでした。</p>'
LABEL='''<div id="HDR_PhyschemOfActIngredients"><div><h3>一般的名称</h3>ドチヌラド（Dotinurad）</div></div>
<div id="HDR_ApprovalEtc"><div><h3>販売名英語表記</h3>URECE Tablets 0.5mg</div></div>'''

def test_form_preserves_required_defaults_and_uses_real_document_columns():
 fields=pmda._pmda_form_data(FORM,'Dotinurad','physchemofactingredients')
 assert ('howtoRdSearchSel','or') in fields
 assert ('nameWord','') in fields and ('koumoku1Value','physchemofactingredients') in fields
 assert ('koumoku1Word','Dotinurad') in fields and ('ListRows','100') in fields
 assert ('dispColumnsList[2]','3') in fields

@pytest.mark.parametrize('html',['<html>empty</html>',FORM,'<title>医療用医薬品 検索結果</title><table id="ResultList"></table>'])
def test_form_or_unrecognized_result_is_failure_never_negative(html):
 with pytest.raises(ValueError):pmda._parse_pmda_product_page(html,'drug')

def test_explicit_zero_is_only_specific_query_negative():
 result=pmda._parse_pmda_product_page(ZERO+'<table id="ResultList"><tr><th>一般名</th></tr></table>','NONEXISTENT')
 assert result['explicit_zero'] and result['reported_total']==0

def test_zero_message_with_product_rows_is_inconsistent_failure():
 with pytest.raises(ValueError,match='conflicts'):
  pmda._parse_pmda_product_page(result_page()+'条件に該当する添付文書はありませんでした','ドチヌラド')

def test_name_row_retains_two_product_variants_and_if_numeric_url():
 html=result_page(brand='ゾコーバ錠125mg（旧製品：凸錠）',generic='エンシトレルビル　フマル酸',total=2)
 result=pmda._parse_pmda_product_page(html,'エンシトレルビル フマル酸')
 assert result['products'][0]['generic_name']=='エンシトレルビル　フマル酸'
 assert '旧製品' in result['products'][0]['brand_name']
 assert '/go/interview/' in result['products'][0]['if_pdf_url']
 assert result['reported_total']==2

def test_direct_name_does_not_use_interactions_or_navigation():
 html=result_page(generic='別の薬',brand='OtherDrug')+'<div>Dotinurad interaction</div>'
 assert not pmda._parse_pmda_product_page(html,'Dotinurad')['products']

def test_links_refuse_non_official_or_script_destination():
 html=result_page().replace('/PmdaSearch/iyakuDetail/ResultDataSetPDF/1_2_3','https://evil.example/drug.pdf')
 assert pmda._parse_pmda_product_page(html,'ドチヌラド')['products'][0]['label_pdf_url']==''
 assert pmda._official_url('javascript:void(0)',pmda.PMDA_PRODUCT_SEARCH_URL)==''

def test_general_name_strict_field_accepts_english_without_handwritten_alias():
 assert 'dotinurad' not in pmda._DRUG_NAME_MAPPING
 basis=pmda._pmda_label_name_basis(LABEL,'Dotinurad','physchemofactingredients')
 assert basis['matched'] and basis['identity_match_status']=='candidate' and not basis['human_approved']
 assert basis['matching_fields'][0]['locator']=='#HDR_PhyschemOfActIngredients/h3=一般的名称'

def test_brand_discovery_accepts_only_explicit_english_sales_name():
 assert pmda._pmda_label_name_basis(LABEL,'URECE','allsearch')['matched']
 assert not pmda._pmda_label_name_basis(LABEL+'<div>VORICONAZOLE interactions mention SOTYKTU</div>','SOTYKTU','allsearch')['matched']

@pytest.mark.parametrize('scope,block,header', [
 ('physchemofactingredients','HDR_PhyschemOfActIngredients','一般的名称'),
 ('allsearch','HDR_ApprovalEtc','販売名英語表記'),
])
@pytest.mark.parametrize('sibling', [
 '<h3>他の資料</h3><p>SYNTHETIC TARGET interaction.</p>',
 '<div><h3>他の資料</h3><p>SYNTHETIC TARGET interaction.</p></div>',
])
def test_name_field_stops_before_direct_or_nested_sibling_heading(scope,block,header,sibling):
 html=f'<div id="{block}"><h3>{header}</h3><p>OtherDrug</p>{sibling}</div>'
 basis=pmda._pmda_label_name_basis(html,'SYNTHETIC TARGET',scope)
 assert not basis['matched']
 assert basis['name_fields'][0]['value_original']=='OtherDrug'
 assert 'SYNTHETIC TARGET' not in basis['name_fields'][0]['original']

def test_nested_markup_name_value_keeps_complete_salt_and_components():
 html='<div id="HDR_PhyschemOfActIngredients"><h3>一般的名称</h3><div><p>Drug One <em>Fumaric Acid</em> AND Drug Two Hydrochloride</p></div><h3>化学名</h3><p>unrelated.</p></div>'
 basis=pmda._pmda_label_name_basis(html,'Drug One Fumaric Acid AND Drug Two Hydrochloride','physchemofactingredients')
 assert basis['matched'] and 'Hydrochloride' in basis['matching_fields'][0]['value_original']
 assert not pmda._pmda_label_name_basis(html,'Drug One Potassium','physchemofactingredients')['matched']

def test_explicit_wrong_salt_and_prefix_drug_are_rejected():
 label=LABEL.replace('Dotinurad','Ensitrelvir Fumaric Acid')
 assert pmda._pmda_label_name_basis(label,'ensitrelvir','physchemofactingredients')['matched']
 assert not pmda._pmda_label_name_basis(label,'ensitrelvir hydrochloride','physchemofactingredients')['matched']
 assert not pmda._pmda_label_name_basis(label,'sitrelvir','physchemofactingredients')['matched']

@pytest.fixture
def fake_http(monkeypatch):
 posts=[]; gets=[]; options={'label':LABEL,'fail_get':False}
 class Client:
  async def __aenter__(self):return self
  async def __aexit__(self,*args):pass
  async def get(self,url):
   gets.append(url)
   if options['fail_get']:raise httpx.ConnectError('native fetch failed')
   return httpx.Response(200,text=FORM if url==pmda.PMDA_PRODUCT_SEARCH_URL else options['label'],request=httpx.Request('GET',url))
  async def post(self,url,**kwargs):
   posts.append(kwargs['content'])
   from urllib.parse import parse_qs
   fields=parse_qs(kwargs['content'])
   text=result_page() if fields.get('koumoku1Value') else ZERO
   return httpx.Response(200,text=text,request=httpx.Request('POST',url))
 monkeypatch.setattr(pmda.httpx,'AsyncClient',lambda **kw:Client())
 return posts,gets,options

@pytest.mark.asyncio
async def test_native_english_zero_then_generic_section_proof(fake_http):
 result=await pmda._query_pmda_official('Dotinurad')
 assert len(result['products'])==1 and result['products'][0]['generic_name']=='ドチヌラド'
 post=[a for a in result['attempts'] if a['method']=='POST']
 assert post[0]['explicit_zero'] and post[1]['scope']=='physchemofactingredients'
 assert result['products'][0]['name_basis']['source_url'].startswith('https://www.pmda.go.jp/PmdaSearch/iyakuDetail/')
 assert len(result['products'][0]['name_basis']['response_sha256'])==64

@pytest.mark.asyncio
async def test_native_unrelated_discovery_never_accepted(fake_http):
 fake_http[2]['label']=LABEL.replace('Dotinurad','OtherDrug').replace('URECE','OtherBrand')
 result=await pmda._query_pmda_official('Dotinurad')
 assert not result['products']
 assert any(a.get('rejected_rows') for a in result['attempts'])

@pytest.mark.asyncio
async def test_network_error_is_not_found_false(fake_http):
 fake_http[2]['fail_get']=True
 result=await pmda._query_pmda_official('Dotinurad')
 assert result['error'] and result['reported_total'] is None

@pytest.mark.asyncio
async def test_positive_count_filtered_unmatched_is_unresolved_error_not_negative(monkeypatch):
 class Client:
  async def __aenter__(self):return self
  async def __aexit__(self,*args):pass
  async def get(self,url):return httpx.Response(200,text=FORM,request=httpx.Request('GET',url))
  async def post(self,url,**kwargs):return httpx.Response(200,text=result_page(generic='別薬',brand='別製品'),request=httpx.Request('POST',url))
 monkeypatch.setattr(pmda.httpx,'AsyncClient',lambda **kw:Client())
 result=await pmda.query('SYNTHETIC日本新薬')
 assert result['status']=='error' and 'identity unresolved' in result['last_error']
 assert result['coverage']['total_hits']==1 and result['coverage']['retrieved']==0
 assert result['coverage']['per_query_counts'][0]['reported_rows']==1
 assert result['coverage']['per_query_counts'][0]['target_name_state']=='unresolved'
 assert result['search_attempts'][-1]['explicit_zero'] is False

@pytest.mark.asyncio
async def test_query_status_partial_contract_and_no_thirdparty_shortcut(monkeypatch):
 official={'products':[{'title':'ユリス','url':'https://www.pmda.go.jp/product','if_pdf_url':'https://www.info.pmda.go.jp/go/interview/1/1F.pdf'}],
           'error':'','attempts':[{'method':'POST','url':pmda.PMDA_PRODUCT_SEARCH_URL}], 'reported_total':110,'reported_pages':2}
 monkeypatch.setattr(pmda,'_query_pmda_official',AsyncMock(return_value=official))
 monkeypatch.setattr(pmda,'_fetch_and_parse_if_pdf',AsyncMock(return_value={'if_data':{},'if_text':'Complete selected IF extracted text','error':None}))
 import sources.force_persist
 monkeypatch.setattr(sources.force_persist,'force_persist',lambda *args:args[-1])
 result=await pmda.query('dotinurad')
 assert result['coverage']['retrieval_status']=='partial' and not result['coverage']['all_pmda_products_complete']
 assert result['products'][0]['if_text']=='Complete selected IF extracted text'
 assert result['coverage']['reported_pages']==2 and result['products'][0]['professional_review_state']=='pending'
 from llm_integration import _retrieval_state
 assert _retrieval_state(result)=='partial'
 assert result['coverage']['total_hits']==110 and result['coverage']['retrieved']==1
 assert result['coverage']['truncated'] is True and result['coverage']['search_complete'] is False
