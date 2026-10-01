"""Synthetic failure evidence must stay out of employee text search."""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

_spec=importlib.util.spec_from_file_location('matrix_fulltext_failure_fixtures',Path(__file__).with_name('test_reference_incremental.py'))
fx=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(fx)
case=fx.case
from reference_library import fulltext
from reference_library.catalog import ReferenceLibrary


def word_case(c,method):
    row=c['old']['files'][0];old=c['base']/row['asset_path']
    row['format']='doc';row['asset_path']='files/'+row['sha256']+'.doc'
    old.rename(c['base']/row['asset_path']);fx.write_json(c['base']/'catalog.json',c['old'])
    side=dict(schema_version=1,file_id=row['file_id'],source_sha256=row['sha256'],ocr_used=False,
              project_applicability_verified=False,status='text_extracted_layout_unverified',
              units=[dict(text='SYNTHETIC failed extraction phrase',location='Word正文块1')])
    if method!='absent':side['method']=method
    fx.write_json(c['base']/('extracted/'+row['file_id']+'.json'),side)
    return ReferenceLibrary(c['base']),side


@pytest.mark.parametrize('method',['absent',None,'',[],{}])
def test_missing_or_invalid_word_method_records_failure_without_searchable_units(case,method):
    library,_=word_case(case,method);index=case['dest'].parent/'index.sqlite'
    counts=fulltext.build_index(library,index)
    assert counts['errors']==1 and counts['text_units']==0 and counts['units_with_text']==0
    result=fulltext.search_pages(library,index,'failed')
    assert result['status']=='not_found' and not result['items']
    with sqlite3.connect(index) as db:
        assert db.execute('SELECT status,pages,text_pages FROM documents').fetchall()==[('parse_failed',0,0)]


def test_failure_after_collecting_units_does_not_publish_them(case,monkeypatch):
    library,side=word_case(case,'native-sidecar');side.pop('method')
    monkeypatch.setattr(fulltext,'read_word_sidecar',lambda *_:side)
    counts=fulltext.build_index(library,case['dest'].parent/'index.sqlite')
    assert counts['errors']==1 and counts['text_units']==0


def test_legacy_index_failed_units_are_excluded_from_count_and_results(case):
    library,_=word_case(case,'native-sidecar');index=case['dest'].parent/'index.sqlite'
    fulltext.build_index(library,index)
    assert fulltext.search_pages(library,index,'failed')['total_hits']==1
    with sqlite3.connect(index) as db:
        db.execute("UPDATE documents SET status='parse_failed',error='SyntheticFailure'")
    result=fulltext.search_pages(library,index,'failed')
    assert result['status']=='not_found' and result['total_hits']==0 and not result['items']


@pytest.mark.parametrize('literal,query',[
    ('T\nmax','Tmax'),
    ('ＴＭＡＸ','tmax'),
    ('TMAX','ｔｍａｘ'),
    ('临床\n试验','临床试验'),
    ('Cafe\u0301','café'),
    ('\ufb03max','ffimax'),
    ('\u1100\u1161','\uac00'),
    ('Straße','STRASSE'),
])
def test_folded_late_match_excerpt_keeps_literal_source_characters(case,literal,query):
    library,side=word_case(case,'native-sidecar')
    source='SYNTHETIC introduction. '*55+literal+' is the late matching source text.'
    side['units'][0]['text']=source
    fx.write_json(library.root/'extracted'/'SYN001-F001.json',side)
    index=case['dest'].parent/'index.sqlite';fulltext.build_index(library,index)
    result=fulltext.search_pages(library,index,query)
    assert result['status']=='success' and result['total_hits']==1
    excerpt=result['items'][0]['excerpt']
    assert literal in excerpt and excerpt in source


def test_composed_prefix_maps_excerpt_to_original_not_normalized_offset():
    source=('e\u0301'*600)+'T\nmax'+' literal source text.'
    start=fulltext._excerpt_start(source,'Tmax')
    assert start==1080 and 'T\nmax' in source[start:start+650]


def test_multiple_query_tokens_still_require_all_on_the_same_unit(case):
    library,side=word_case(case,'native-sidecar')
    source='SYNTHETIC introduction. '*55+'alpha '+('independent context '*50)+' beta'
    side['units'][0]['text']=source
    fx.write_json(library.root/'extracted'/'SYN001-F001.json',side)
    index=case['dest'].parent/'index.sqlite';fulltext.build_index(library,index)
    result=fulltext.search_pages(library,index,'alpha beta')
    assert result['status']=='success' and result['total_hits']==1
    assert 'alpha' in result['items'][0]['excerpt'] and result['items'][0]['excerpt'] in source
    assert fulltext.search_pages(library,index,'alpha gamma')['status']=='not_found'
