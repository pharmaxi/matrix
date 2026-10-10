"""Unknown new names remain unverified; no fixture proves clinical identity."""
import pytest
from drug_identity import route_source_query


@pytest.mark.parametrize('name,expected',[
 ('suzetrigine tablets','suzetrigine'),('Journavx Tablets','Journavx'),
 ('Cobenfy capsules','Cobenfy'),
 ('donanemab-azbt injections','donanemab-azbt'),
 ('xanomeline tartrate and trospium chloride capsules','xanomeline tartrate and trospium chloride'),
 ('SYNTHETIC-NEW-COMPOUND tablets','SYNTHETIC-NEW-COMPOUND')])
def test_unknown_literal_form_supplement_is_not_dictionary_or_identity(name,expected):
    result=route_source_query(name,'pubmed')
    assert result['routed_query']==name
    entry=next(x for x in result['additional_query_candidates'] if x['query']==expected)
    assert entry['basis']['type']=='caller_explicit_english_form_tail'
    assert entry['basis']['original_name']==name
    assert entry['basis']['dictionary_status']=='not_resolved'
    assert entry['product_identity_verified'] is False and entry['name_relation_verified'] is False
    assert entry['basis']['formulation_filter_status']=='not_applied_by_name_routing'


def test_existing_resmetirom_dictionary_keeps_its_original_basis():
    result=route_source_query('resmetirom tablets','pubmed')
    assert result['routed_query']=='resmetirom tablets'
    entry=next(x for x in result['additional_query_candidates'] if x['query']=='resmetirom')
    assert entry['basis']['type']=='exact_ingredient_and_explicit_form'
    assert entry['product_identity_verified'] is False


@pytest.mark.parametrize('name',['SYNTHETIC-NEW-COMPOUND XR tablets',
 'SYNTHETIC-NEW-COMPOUND extended release tablets','SYNTHETIC-NEW-COMPOUND modified-release tablets',
 'SYNTHETIC-NEW-COMPOUNDTablets','未知新药片','クービビック錠'])
def test_no_unverified_release_or_foreign_suffix_stripping(name):
    result=route_source_query(name,'pubmed')
    assert result['routed_query']==name
    assert not any(x['basis'].get('type')=='caller_explicit_english_form_tail' for x in result['additional_query_candidates'])


def test_literal_form_never_learns_a_name_across_calls():
    route_source_query('SYNTHETIC-NEW-COMPOUND tablets','pubmed')
    result=route_source_query('SYNTHETIC-NEW-COMPOUND','pubmed')
    assert result['additional_query_candidates']==[]
