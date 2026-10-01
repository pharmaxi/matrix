import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('toolkit', ROOT/'scripts/toolkit.py')
t = importlib.util.module_from_spec(spec); spec.loader.exec_module(t)

XML = b'''<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article><ArticleTitle>Synthetic <i>unit</i> test</ArticleTitle><Journal><Title>Test Journal</Title><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue></Journal><AuthorList><Author><LastName>Example</LastName><Initials>A</Initials></Author></AuthorList><Abstract><AbstractText Label="RESULTS">Synthetic metadata, not clinical evidence.</AbstractText></Abstract><PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList></Article><CommentsCorrectionsList><CommentsCorrections RefType="ErratumIn"/></CommentsCorrectionsList></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.0000/synthetic</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>'''

def example():
    return {'title':'合成测试，不作为临床证据', 'drug':'SYNTHETIC', 'as_of':'2026-09-26','kind':'draft',
     'identity':{'scope':'synthetic fixture'},
     'coverage':{k:{'state':'not_searched'} for k in t.REQUIRED},
     'sources':[{'id':'S1','title':'Synthetic fixture URL, not clinical evidence','url':'https://example.org/fixture', 'accessed_at':'2026-09-26', 'access_level':'webpage'}],
     'claims':[{'id':'C1','text':'C<sub>max</sub>；单位<i>h</i>；面积m<sup>2</sup>，仅测试格式。','status':'source_supported','source_ids':['S1'],'locators':{'S1':'synthetic test-only locator'},'support_review':'content_checked','applicability':'direct','critical':False}],
     'sections':[{'title':'合成样式测试','claim_ids':['C1']} ]}

class ToolkitTests(unittest.TestCase):
    def test_minimal_valid(self): self.assertEqual(t.validate(example())[0],[])
    def test_no_medical_approval_state(self):
        d=example(); d['kind']='approved'; self.assertTrue(t.validate(d)[0])
    def test_missing_source(self):
        d=example();d['sources']=[]; self.assertTrue(t.validate(d)[0])
    def test_missing_locator(self):
        d=example();d['claims'][0]['locators']={};self.assertTrue(t.validate(d)[0])
    def test_duplicate_source_id(self):
        d=example();d['sources'].append(copy.deepcopy(d['sources'][0])); self.assertTrue(t.validate(d)[0])
    def test_duplicate_claim_id(self):
        d=example();d['claims'].append(copy.deepcopy(d['claims'][0])); self.assertTrue(t.validate(d)[0])
    def test_quote_match_not_support(self):
        d=example();d['claims'][0].update(quote_match=True,support_review='not_checked');self.assertTrue(t.validate(d)[0])
    def test_indirect_cannot_be_direct_fact(self):
        d=example();d['claims'][0]['applicability']='indirect';self.assertTrue(t.validate(d)[0])
    def test_inference_is_distinct(self):
        d=example();d['claims'][0].update(status='inference',applicability='indirect');self.assertFalse(t.validate(d)[0])
    def test_critical_abstract_is_not_fulltext(self):
        d=example();d['claims'][0].update(critical=True,conditions={'population':'synthetic'});d['sources'][0]['access_level']='abstract';self.assertTrue(t.validate(d)[0])
    def test_critical_conditions_required(self):
        d=example();d['claims'][0]['critical']=True;self.assertTrue(t.validate(d)[0])
    def test_conditions_must_be_object(self):
        d=example();d['claims'][0]['conditions']='not a structured condition'
        self.assertIn('研究/适用条件必须为对象:C1',t.validate(d)[0])
    def test_render_preserves_declared_conditions_in_prose_and_table(self):
        d=example()
        conditions={'formulation':'SYNTHETIC sustained release capsule','dose':'80 mg',
                    'food':'fed','population':'SYNTHETIC renal impairment',
                    'statistic':'geometric mean','analyte':'SYNTHETIC metabolite',
                    'unmapped_condition':{'original_value':'not reported'},'dispersion':None}
        d['claims'][0].update(critical=True,conditions=conditions)
        d['sections'][0]['tables']=[{'headers':['PK condition test'],
                                     'rows':[[{'claim_id':'C1'}]]}]
        before=copy.deepcopy(d)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'conditions.docx';t.render(d,p)
            with zipfile.ZipFile(p) as z:doc=z.read('word/document.xml').decode()
            md=p.with_suffix('.md').read_text(encoding='utf-8')
            for value in ('SYNTHETIC sustained release capsule','80 mg','fed',
                          'SYNTHETIC renal impairment','geometric mean','SYNTHETIC metabolite',
                          'unmapped_condition','not reported','离散度：null'):
                self.assertEqual(doc.count(value),2)
                self.assertEqual(md.count(value),2)
        self.assertEqual(d,before)
    def test_conditions_do_not_invent_absent_fields(self):
        displayed=t.condition_text({'population':'synthetic only'})
        self.assertIn('人群：synthetic only',displayed)
        self.assertNotIn('剂量',displayed);self.assertNotIn('餐态',displayed)
    def test_all_six_coverage_required(self):
        d=example();del d['coverage']['PMDA'];self.assertTrue(t.validate(d)[0])
    def test_access_failure_preserves_warning(self):
        d=example();d['coverage']['FDA']={'state':'access_failed','query':'synthetic','checked_at':'2026-09-26'}
        errors,warnings=t.validate(d);self.assertFalse(errors);self.assertIn('FDA:access_failed',warnings)
    def test_false_searched_without_log_rejected(self):
        d=example();d['coverage']['FDA']={'state':'searched_no_hits'};self.assertTrue(t.validate(d)[0])
    def test_url_scheme_rejected(self):
        d=example();d['sources'][0]['url']='javascript:alert(1)';self.assertTrue(t.validate(d)[0])
    def test_unbound_numeric_table_rejected(self):
        d=example();d['sections'][0]['tables']=[{'headers':['value'],'rows':[[{'label':'12 mg'}]]}];self.assertTrue(t.validate(d)[0])
    def test_table_width_rejected(self):
        d=example();d['sections'][0]['tables']=[{'headers':['a','b'],'rows':[[{'label':'test'}]]}];self.assertTrue(t.validate(d)[0])
    def test_notes_cannot_bypass_draft_evidence(self):
        d=example();d['claims'][0]['status']='author_note';self.assertTrue(t.validate(d)[0])
    def test_invalid_container(self):
        d=example();d['claims']='bad';self.assertTrue(t.validate(d)[0])
    def test_plan_is_not_search(self):
        p=t.make_plan('药名',['verified English name']);self.assertEqual(len(p['tasks']),6);self.assertEqual(len(p['pubmed_queries']),9);self.assertTrue(all(x['state']=='not_searched' for x in p['tasks']))
    def test_query_injection_rejected(self):
        with self.assertRaises(ValueError):t.make_plan('drug" OR anything',[])
    def test_pubmed_parse_and_correction(self):
        r=t.parse_pubmed(XML)[0];self.assertEqual(r['title'],'Synthetic unit test');self.assertEqual(r['access_level'],'abstract');self.assertTrue(r['retraction_or_correction_review_required']);self.assertEqual(r['scientific_support'],'not_evaluated')
    def test_pubmed_no_abstract_not_fulltext(self):
        x=XML.replace(b'<Abstract><AbstractText Label="RESULTS">Synthetic metadata, not clinical evidence.</AbstractText></Abstract>',b'')
        self.assertEqual(t.parse_pubmed(x)[0]['access_level'],'metadata')
    def test_pubmed_truncation_disclosed(self):
        class Fake:
            def get(self,endpoint,params):
                if endpoint.startswith('esearch'):return json.dumps({'esearchresult':{'count':'8','idlist':['123'],'querytranslation':'synthetic'}}).encode()
                return XML
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'run';result=t.collect_pubmed('synthetic fixture',p,1,Fake())
            self.assertEqual(result['state'],'partial');self.assertTrue(result['truncated']);self.assertEqual(result['total_hits'],8)
            self.assertTrue((p/'literature.ris').exists());self.assertTrue((p/'pubmed_001.xml').exists())
    def test_pubmed_failure_retains_log(self):
        class Fake:
            def get(self,*args):raise RuntimeError('synthetic failure')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'run'
            with self.assertRaises(RuntimeError):t.collect_pubmed('synthetic',p,1,Fake())
            self.assertEqual(t.load(p/'search_log.json')['state'],'access_failed')
    def test_docx_structure(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.docx';t.render(example(),p)
            with zipfile.ZipFile(p) as z:
                doc=z.read('word/document.xml').decode();rels=z.read('word/_rels/document.xml.rels').decode()
                self.assertIn('w:anchor="REF_1"',doc);self.assertIn('w:name="REF_1"',doc);self.assertIn('0000FF',doc)
                self.assertIn('Times New Roman',doc);self.assertIn('宋体',doc);self.assertIn('w:val="subscript"',doc);self.assertIn('w:val="superscript"',doc);self.assertIn('https://example.org/fixture',rels)
            t.cache_toc(p,{'SEC_1':2,'BIB':2})
            self.assertTrue(p.with_suffix('.md').exists())
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.docx';p.write_bytes(b'existing')
            with self.assertRaises(ValueError):t.render(example(),p)
            self.assertEqual(p.read_bytes(),b'existing')
    def test_no_overwrite_existing_markdown_companion(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.docx';md=p.with_suffix('.md');md.write_bytes(b'existing markdown')
            with self.assertRaisesRegex(ValueError,'输出已存在'):t.render(example(),p)
            self.assertEqual(md.read_bytes(),b'existing markdown')
            self.assertFalse(p.exists())
    def test_no_follow_dangling_output_symlinks(self):
        for suffix in ('.docx','.md'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as folder:
                p=Path(folder)/'test.docx';target=Path(folder)/'absent'
                p.with_suffix(suffix).symlink_to(target)
                with self.assertRaisesRegex(ValueError,'输出已存在'):t.render(example(),p)
                self.assertTrue(p.with_suffix(suffix).is_symlink())
                self.assertFalse(target.exists())
    def test_racing_companion_creation_preserves_winner_and_removes_new_docx(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.docx';md=p.with_suffix('.md');original=Path.open
            def racing_open(path, mode='r', *args, **kwargs):
                if path==md and mode=='x':
                    with original(path,'w',encoding='utf-8') as handle:handle.write('race winner')
                return original(path,mode,*args,**kwargs)
            with patch.object(Path,'open',racing_open), self.assertRaises(FileExistsError):
                t.render(example(),p)
            self.assertEqual(md.read_text(),'race winner')
            self.assertFalse(p.exists())
    def test_render_rejects_non_docx_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.md'
            with self.assertRaisesRegex(ValueError,'必须使用.docx'):t.render(example(),p)
            self.assertFalse(p.exists())

if __name__=='__main__':unittest.main()
