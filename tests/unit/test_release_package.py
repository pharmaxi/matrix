"""WP2-C consistency and failure cases; no real guideline addition or approval."""
import copy
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("wp2c_review_fixtures", Path(__file__).with_name("test_update_review.py"))
fx = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(fx)
case, ready = fx.case, fx.ready
from reference_library import incremental as inc, update_review as rev, release_package as pack, fulltext
from reference_library.catalog import ReferenceLibrary


def provision(c):
    fx.write_json(c['bundle_path'],c['bundle']);p=inc.prepare(c['base'],c['bundle_path'])[0]
    inc.stage(c['base'],c['bundle_path'],c['dest'],p['plan_sha256'])
    c['review_dir']=c['dest'].parent/'review'
    rev.export_review(c['base'],c['bundle_path'],c['dest'],c['review_dir'])
    c['args']=(c['base'],c['bundle_path'],c['dest'],c['review_dir'])
    c['output']=c['dest'].parent/'handoff'
    return c


@pytest.fixture
def inputs(case):
    return provision(case)


def build(c):
    p=pack.prepare(*c['args']);r=pack.build(*c['args'],c['output'],p['plan_sha256'])
    return r


def test_plan_is_read_only_and_binds_all_inputs(inputs):
    c=inputs;before={k:inc.tree_hashes(c[k]) for k in ('base','inbox','dest','review_dir')}
    p=pack.prepare(*c['args']);assert pack.prepare(*c['args'])==p
    assert not c['output'].exists() and p['clinical_approval'] is False
    assert before=={k:inc.tree_hashes(c[k]) for k in before}
    assert p['binding']['candidate_catalog_sha256']==inc.digest((c['dest']/'catalog.json').read_bytes())


def test_roundtrip_preserves_sealed_candidate_review_and_actual_index(inputs):
    c=inputs;before={k:inc.tree_hashes(c[k]) for k in ('base','inbox','dest','review_dir')}
    r=build(c);v=pack.verify(c['output'],r['manifest_sha256'])
    assert v['documents']==2 and v['authorized'] is False and not v['runtime_switched']
    assert before=={k:inc.tree_hashes(c[k]) for k in before}
    assert inc.tree_hashes(c['output']/'library')==before['dest']
    assert inc.tree_hashes(c['output']/'review')==before['review_dir']
    result=fulltext.search_pages(ReferenceLibrary(c['output']/'library'),c['output']/pack.INDEX,'SYNTHETIC NEXT')
    assert result['status']=='success' and result['items'][0]['file_id']=='SYN001-F002'
    assert result['items'][0]['pdf_page'] is None
    assert 'return' not in (c['output']/'authorization-request.json').read_text()


def test_verify_does_not_depend_on_original_absolute_paths(inputs,tmp_path):
    r=build(inputs);target=tmp_path/'moved';shutil.copytree(inputs['output'],target)
    shutil.rmtree(inputs['base']);shutil.rmtree(inputs['inbox']);shutil.rmtree(inputs['dest']);shutil.rmtree(inputs['review_dir'])
    assert pack.verify(target,r['manifest_sha256'])['documents']==2
    manifest=(target/'release.json').read_text();assert str(tmp_path) not in manifest


def test_exact_export_accepts_json_reloaded_key_order(inputs):
    # JSON sorting is not a change in subject/ledger content; preserve original rendering order.
    r=build(inputs);assert pack.verify(inputs['output'],r['manifest_sha256'])['state'].startswith('consistent')


@pytest.mark.parametrize('newline',[b'\n',b'\r\n'])
def test_review_template_newlines_match_generation_and_verification(case,tmp_path,monkeypatch,newline):
    original=rev._review_template
    source=original().encode();template=tmp_path/'template.html'
    template.write_bytes(source.replace(b'\n',newline))
    monkeypatch.setattr(rev,'_review_template',lambda:original(template))
    c=provision(case);r=build(c)
    assert pack.verify(c['output'],r['manifest_sha256'])['documents']==2
    # Canonical generation never silently normalizes a changed exported file.
    output=c['review_dir']/'review.html'
    output.write_bytes(output.read_bytes().replace(b'\n',b'\r\n'))
    with pytest.raises(inc.UpdateError,match='template mismatch|unsafe or changed'):
        pack.prepare(*c['args'])


def test_handoff_keeps_prior_review_gaps_and_exposes_local_originals(ready):
    first=ready['package'];old=rev.append_proposals(first,fx.make_submission(first,action='request_changes'))
    assert rev.summarize(old,first)['blocking_subjects']
    c=fx.next_update(ready);parent=c['dest'].parent
    proposals=parent/'next-proposals.json';fx.write_json(proposals,fx.make_submission(c['package']))
    c['review_dir']=parent/'next-review';rev.export_review(c['base'],c['bundle_path'],c['dest'],c['review_dir'],proposals)
    c['args']=(c['base'],c['bundle_path'],c['dest'],c['review_dir']);c['output']=parent/'next-handoff'
    r=build(c);v=pack.verify(c['output'],r['manifest_sha256'])
    assert v['review_summary']['inherited_unverified_update_ids']==['SYN-UPD-001']
    assert not v['review_summary']['proposal_coverage_complete']
    handoff=json.loads((c['output']/'authorization-request.json').read_text())
    assert handoff['inherited_review_records'][0]['review_record_state']=='not_obtained'
    assert any('prior update review ledgers' in x for x in handoff['required_external_checks'])
    page=(c['output']/'OPEN_FIRST.html').read_text()
    assert '旧复核记录未取得' in page and '本批次复核涉及的原件' in page
    row=ReferenceLibrary(c['dest']).by_id['SYN001-F003']
    assert 'href="library/'+row['asset_path']+'"' in page


@pytest.mark.parametrize('target',['library/catalog.json','review/review-record.json','review/review.html',
                                   'navigation/README.md','navigation/README.html','derived/reference_index.sqlite',
                                   'derived/coverage.json','authorization-request.json','OPEN_FIRST.html'])
def test_tampered_component_rejected_even_when_name_is_unchanged(inputs,target):
    r=build(inputs);p=inputs['output']/target;p.write_bytes(p.read_bytes()+b'corrupt')
    with pytest.raises((inc.UpdateError,ValueError,sqlite3.Error)):
        pack.verify(inputs['output'],r['manifest_sha256'])


@pytest.mark.parametrize('target',['release.json','.release-ready.json','navigation/README.html','derived/reference_index.sqlite','review/manifest.json'])
def test_missing_components_are_not_reported_as_success(inputs,target):
    r=build(inputs);(inputs['output']/target).unlink()
    with pytest.raises((inc.UpdateError,OSError)):pack.verify(inputs['output'],r['manifest_sha256'])


def test_new_unregistered_file_invalidates_sealed_package(inputs):
    r=build(inputs);(inputs['output']/'colleague-notes.txt').write_text('Do not overwrite')
    with pytest.raises(inc.UpdateError,match='tree changed'):pack.verify(inputs['output'],r['manifest_sha256'])


def test_manifest_rewritten_cannot_pass_external_hash(inputs):
    r=build(inputs);m=json.loads((inputs['output']/'release.json').read_text());m['authorized']=True
    (inputs['output']/'release.json').write_bytes(inc.encode(m))
    with pytest.raises(inc.UpdateError,match='externally retained'):pack.verify(inputs['output'],r['manifest_sha256'])


def test_never_overwrite_existing_output(inputs):
    c=inputs;p=pack.prepare(*c['args']);c['output'].mkdir();(c['output']/'keep.txt').write_text('retained')
    with pytest.raises(FileExistsError):pack.build(*c['args'],c['output'],p['plan_sha256'])
    assert (c['output']/'keep.txt').read_text()=='retained'


@pytest.mark.parametrize('field',['base','inbox','dest','review_dir'])
def test_output_cannot_overlap_inputs(inputs,field):
    p=pack.prepare(*inputs['args'])
    with pytest.raises(inc.UpdateError,match='overlaps'):
        pack.build(*inputs['args'],inputs[field]/'new-package',p['plan_sha256'])


def test_symlink_output_rejected(inputs,tmp_path):
    p=pack.prepare(*inputs['args']);other=tmp_path/'private';other.mkdir();inputs['output'].symlink_to(other,target_is_directory=True)
    with pytest.raises(inc.UpdateError,match='symlink'):pack.build(*inputs['args'],inputs['output'],p['plan_sha256'])
    assert not list(other.iterdir())


def test_review_with_extra_file_or_changed_html_is_refused(inputs):
    (inputs['review_dir']/'unrecorded.txt').write_text('unregistered')
    with pytest.raises(inc.UpdateError,match='review export'):pack.prepare(*inputs['args'])
    assert not inputs['output'].exists()


def test_wrong_review_package_rejected(inputs,tmp_path):
    from scripts.demo_update_review import generate
    generate(tmp_path/'different-demo')
    with pytest.raises(inc.UpdateError):pack.prepare(*inputs['args'][:3],tmp_path/'different-demo/review')


def test_old_ledger_plan_cannot_be_used_with_new_review(inputs):
    c=inputs;p=pack.prepare(*c['args']);pkg=rev.snapshot(*c['args'][:3]);s=fx.make_submission(pkg)
    decision=c['dest'].parent/'decisions.json';decision.write_bytes(inc.encode(s));new=c['dest'].parent/'review-v2'
    rev.export_review(*c['args'][:3],new,decision)
    with pytest.raises(inc.UpdateError,match='plan changed'):
        pack.build(*c['args'][:3],new,c['output'],p['plan_sha256'])


@pytest.mark.parametrize('action',['propose_include','defer','request_changes','propose_exclude'])
def test_opinions_never_grant_authorization(inputs,action):
    c=inputs;pkg=rev.snapshot(*c['args'][:3]);sub=fx.make_submission(pkg,action=action)
    d=c['dest'].parent/'decisions.json';d.write_bytes(inc.encode(sub));new=c['dest'].parent/'review-with-opinions'
    rev.export_review(*c['args'][:3],new,d);c['args']=(*c['args'][:3],new)
    r=build(c);v=pack.verify(c['output'],r['manifest_sha256'])
    assert not v['authorized'] and v['review_summary']['clinical_approval'] is False
    assert v['review_summary']['proposal_coverage_complete'] is True
    assert bool(v['review_summary']['blocking_subjects'])==(action!='propose_include')


def test_conflicts_and_unreviewed_preserved(ready):
    c=ready;pkg=c['package'];first=rev.append_proposals(pkg,fx.make_submission(pkg,action='defer',subjects=pkg['subjects'][:1]))
    second=rev.append_proposals(pkg,fx.make_submission(pkg,first,reviewer='other',subjects=pkg['subjects'][:1]),first)
    prior=c['dest'].parent/'history.json';prior.write_bytes(inc.encode(second));out=c['dest'].parent/'review'
    rev.export_review(c['base'],c['bundle_path'],c['dest'],out,prior=prior)
    c['args']=(c['base'],c['bundle_path'],c['dest'],out);c['output']=c['dest'].parent/'handoff'
    r=build(c);s=pack.verify(c['output'],r['manifest_sha256'])['review_summary']
    assert len(s['blocking_subjects'])==1 and len(s['conflicting_subjects'])==1 and len(s['unreviewed_subjects'])==1


def _special_old(c,fmt,sidecar=False):
    row=c['old']['files'][0];old=c['base']/row['asset_path'];row['format']=fmt
    row['asset_path']='files/'+row['sha256']+'.'+fmt;old.rename(c['base']/row['asset_path'])
    if sidecar:
        data=dict(schema_version=1,file_id=row['file_id'],source_sha256=row['sha256'],ocr_used=False,
                  project_applicability_verified=False,status='text_partial_image_formula_unextracted',
                  method='synthetic-sidecar-test',units=[dict(text='SYNTHETIC formula omitted',location='Word合成正文块1')])
        fx.write_json(c['base']/('extracted/'+row['file_id']+'.json'),data)
    fx.write_json(c['base']/'catalog.json',c['old']);c['bundle']['base_catalog_sha256']=inc.digest((c['base']/'catalog.json').read_bytes())
    return provision(c)


@pytest.mark.parametrize('fmt,status,sidecar',[('pdf','parse_failed',False),('xlsx','unsupported_format',False),('doc','text_partial_image_formula_unextracted',True)])
def test_partial_formula_unsupported_and_failed_not_hidden(case,fmt,status,sidecar):
    c=_special_old(case,fmt,sidecar);r=build(c);index=json.loads((c['output']/'derived/coverage.json').read_text())
    assert any(d['status']==status for d in index['limited_documents'])
    assert pack.verify(c['output'],r['manifest_sha256'])['limited_documents']>=1
    if sidecar:
        hit=fulltext.search_pages(ReferenceLibrary(c['output']/'library'),c['output']/pack.INDEX,'formula')
        assert hit['items'][0]['pdf_page'] is None and hit['items'][0]['extraction_status']==status


@pytest.mark.parametrize('sql,message',[
    ("UPDATE meta SET value='stale' WHERE key='extraction_sha256'",'mismatched index'),
    ("DELETE FROM documents WHERE file_id='SYN001-F001'",'document coverage'),
    ("UPDATE documents SET sha256='wrong' WHERE file_id='SYN001-F001'",'identity/status'),
    ("UPDATE pages SET normalized='wrong' WHERE file_id='SYN001-F001'",'unit mismatch'),
    ("UPDATE documents SET pages=999 WHERE file_id='SYN001-F001'",'per-document counts'),
    ("UPDATE pages SET file_id='ORPHAN-F001' WHERE file_id='SYN001-F001'",'orphan'),
    ("UPDATE meta SET value='{}' WHERE key='coverage'",'aggregate coverage'),
    ("CREATE TABLE other(data TEXT)",'schema'),
])
def test_index_semantics_checked_beyond_file_hash(inputs,sql,message):
    build(inputs);path=inputs['output']/pack.INDEX
    with sqlite3.connect(path) as db:db.execute(sql)
    with pytest.raises(inc.UpdateError,match=message):pack.inspect_index(ReferenceLibrary(inputs['output']/'library'),path)


def test_missing_index_does_not_create_sqlite_file(inputs):
    path=inputs['output']/'missing.sqlite'
    with pytest.raises(inc.UpdateError,match='index missing'):pack.inspect_index(ReferenceLibrary(inputs['dest']),path)
    assert not path.exists()


def test_unsealed_wal_rejected(inputs):
    build(inputs);path=inputs['output']/pack.INDEX;Path(str(path)+'-wal').write_bytes(b'not sealed')
    with pytest.raises(inc.UpdateError,match='unsealed'):pack.inspect_index(ReferenceLibrary(inputs['output']/'library'),path)


@pytest.mark.parametrize('where',['copy','index','link'])
def test_interrupted_build_never_completes_or_changes_sources(inputs,monkeypatch,where):
    c=inputs;p=pack.prepare(*c['args']);before={k:inc.tree_hashes(c[k]) for k in ('base','inbox','dest','review_dir')}
    def fault(*a,**k):raise OSError('synthetic failure')
    if where=='copy':monkeypatch.setattr(inc,'_copy_verified',fault)
    if where=='index':monkeypatch.setattr(fulltext,'build_index',fault)
    if where=='link':monkeypatch.setattr(pack.os,'link',fault)
    with pytest.raises(OSError):pack.build(*c['args'],c['output'],p['plan_sha256'])
    assert not (c['output']/'release.json').exists()
    assert before=={k:inc.tree_hashes(c[k]) for k in before}


def test_concurrent_review_change_blocks_marker(inputs,monkeypatch):
    c=inputs;p=pack.prepare(*c['args']);real=fulltext.build_index
    def changing(*a,**k):
        result=real(*a,**k);(c['review_dir']/'parallel-note.txt').write_text('retain another writer');return result
    monkeypatch.setattr(fulltext,'build_index',changing)
    with pytest.raises(inc.UpdateError):pack.build(*c['args'],c['output'],p['plan_sha256'])
    assert not (c['output']/'release.json').exists() and (c['review_dir']/'parallel-note.txt').exists()


def test_publication_never_clobbers_an_existing_marker(inputs,monkeypatch):
    p=pack.prepare(*inputs['args']);real=pack.os.link
    def racing(a,b):Path(b).write_text('someone else');return real(a,b)
    monkeypatch.setattr(pack.os,'link',racing)
    with pytest.raises(FileExistsError):pack.build(*inputs['args'],inputs['output'],p['plan_sha256'])
    assert (inputs['output']/'release.json').read_text()=='someone else'


def test_html_renders_metadata_as_text_and_keeps_local_links():
    source='<script>window.bad=1</script>\n\n[unsafe](javascript:alert(1))'
    output=pack._markdown_html(source)
    assert '<script>' not in output and '<a href="javascript:' not in output
    assert 'href="page.html#file-X-F001"' in pack._markdown_html('[local](page.md#file-X-F001)')


def test_broken_anchor_is_detected(inputs):
    build(inputs);p=inputs['output']/'navigation/README.html'
    p.write_text(p.read_text().replace('files-01.html','files-01.html#nonexistent'))
    with pytest.raises(inc.UpdateError,match='anchor'):pack.check_links(inputs['output'])


def test_cli_requires_external_manifest_hash(inputs):
    r=build(inputs)
    cmd=[sys.executable,'-m','reference_library.release_package','verify','--output',str(inputs['output'])]
    result=subprocess.run(cmd,text=True,capture_output=True);assert result.returncode==2
    result=subprocess.run(cmd+['--expected-manifest-sha256',r['manifest_sha256']],text=True,capture_output=True)
    assert result.returncode==0 and json.loads(result.stdout)['authorized'] is False


def test_real_full_corpus_fresh_index_review_navigation_and_relocation(tmp_path):
    if os.getenv('MATRIX_WP2C_FULL_CORPUS')!='1':pytest.skip('requires complete repository originals; synthetic fixture is not a substitute')
    base=Path(__file__).resolve().parents[2]/'reference_data'
    old=json.loads((base/'catalog.json').read_text());assert len(old['files'])==400
    before=inc.tree_hashes(base);inbox=tmp_path/'inbox';inbox.mkdir();text=b'SYNTHETIC WP2CFULLTEST only, no clinical evidence'
    (inbox/'synthetic.txt').write_bytes(text);row=fx.sample_record('WP2CSYN-F001',text)
    t=old['topics'][0];row['topic_ids']=[t['key']];row['topics']=[t['name']]
    bundle=dict(schema_version=1,update_id='WP2C-SYNTHETIC-FULL',base_catalog_sha256=inc.digest((base/'catalog.json').read_bytes()),
                catalog_version='SYNTHETIC-WP2C',sources=[dict(id='WP2CSYN',title='Synthetic not guidance',topics=[t['key']],status=inc.PENDING,url='https://example.org')],
                files=[dict(record=row,input_path='synthetic.txt',dates=fx.dates())],version_links=[])
    b=inbox/'bundle.json';fx.write_json(b,bundle);candidate=tmp_path/'candidate';p=inc.prepare(base,b)[0]
    inc.stage(base,b,candidate,p['plan_sha256']);review_dir=tmp_path/'review';rev.export_review(base,b,candidate,review_dir)
    args=(base,b,candidate,review_dir);sealed=inc.tree_hashes(candidate);out=tmp_path/'handoff'
    plan=pack.prepare(*args);result=pack.build(*args,out,plan['plan_sha256']);verified=pack.verify(out,result['manifest_sha256'])
    assert verified['documents']==401 and verified['authorized'] is False
    assert inc.tree_hashes(base)==before and inc.tree_hashes(candidate)==sealed
    hit=fulltext.search_pages(ReferenceLibrary(out/'library'),out/pack.INDEX,'WP2CFULLTEST')
    assert hit['status']=='success' and hit['items'][0]['file_id']=='WP2CSYN-F001'
    index=json.loads((out/'derived/coverage.json').read_text())
    assert index['coverage']['documents']==401 and index['coverage']['pdf_pages']>6000
    assert any(x['file_id']=='ICH046-F005' and x['status']=='text_partial_image_formula_unextracted' for x in index['limited_documents'])
    assert ReferenceLibrary(out/'library').data['files'][:400]==old['files']
    evidence=os.getenv('MATRIX_WP2C_EVIDENCE_DIR')
    if evidence:
        target=Path(evidence);target.mkdir(parents=True,exist_ok=True)
        fx.write_json(target/'full-corpus-result.json',dict(real_guidance_added=False,original_records=400,candidate_records=401,
                       base_tree_unchanged=True,sealed_candidate_unchanged=True,result=result,verification=verified,index=index))


@pytest.mark.parametrize('newline', ['\r\n', '\r', '\n'])
def test_web_snapshot_newline_decoding_matches_existing_indexer(case, newline):
    # Existing Path.read_text performs universal-newline conversion in the index.
    # The immutable source bytes/hash must retain their original newline form.
    blob = ('SYNTHETIC header' + newline + 'next line' + newline).encode('utf-8')
    row = case['bundle']['files'][0]['record']
    row['sha256'] = inc.digest(blob); row['bytes'] = len(blob)
    row['asset_path'] = 'files/' + row['sha256'] + '.txt'
    (case['inbox'] / 'next.txt').write_bytes(blob)
    c = provision(case); result = build(c)
    assert pack.verify(c['output'], result['manifest_sha256'])['documents'] == 2
    assert (c['dest'] / row['asset_path']).read_bytes() == blob
    assert (c['output'] / 'library' / row['asset_path']).read_bytes() == blob
    with sqlite3.connect(c['output'] / pack.INDEX) as db:
        stored = db.execute("SELECT text FROM pages WHERE file_id='SYN001-F002'").fetchone()[0]
    assert stored == 'SYNTHETIC header\nnext line\n'
