"""Update-review opinions are not approvals. Tests use labelled synthetic data."""
import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Load the existing WP2-A fixtures by exact sibling path; pytest may import
# this file as a package in a full checkout but as a top-level file in isolation.
_spec = importlib.util.spec_from_file_location("matrix_wp2a_review_fixtures", Path(__file__).with_name("test_reference_incremental.py"))
_fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fixtures)
case, dates, sample_record, write_json = _fixtures.case, _fixtures.dates, _fixtures.sample_record, _fixtures.write_json
from reference_library import incremental as inc
from reference_library import update_review as rev


@pytest.fixture
def ready(case):
    c = case
    c['bundle']['version_links'] = [dict(old_file_id='SYN001-F001', new_file_id='SYN001-F002',
                                         kind='revision_candidate', basis='SYNTHETIC relation; not actual revision')]
    write_json(c['bundle_path'], c['bundle'])
    p = inc.prepare(c['base'], c['bundle_path'])[0]
    inc.stage(c['base'], c['bundle_path'], c['dest'], p['plan_sha256'])
    c['package'] = rev.snapshot(c['base'], c['bundle_path'], c['dest'])
    return c


def make_submission(package, prior=None, reviewer='SYN reviewer', action='propose_include', subjects=None):
    prior = rev.blank_ledger(package) if prior is None else prior
    return dict(schema_version=1, package_sha256=package['package_sha256'], expected_ledger_sha256=prior['ledger_sha256'],
                reviewer=dict(name=reviewer,role='quality',kind='human_declared'), recorded_at='2026-10-01T10:00:00+08:00',
                items=[dict(subject_id=s['subject_id'],subject_sha256=s['subject_sha256'],decision=action,
                            rationale='SYNTHETIC opinion only; independently verify actual evidence',
                            evidence=[dict(file_id=s['file_ids'][0],locator='synthetic block 1',note='test-only locator')],
                            supersedes=None) for s in (package['subjects'] if subjects is None else subjects)])


def next_update(c):
    """Chain a second synthetic update without smuggling first-batch opinions."""
    parent=c['dest'].parent; inbox=parent/'inbox-next';inbox.mkdir()
    data=b'SYNTHETIC SECOND UPDATE; NOT REGULATORY EVIDENCE'
    (inbox/'next.txt').write_bytes(data)
    bundle=dict(schema_version=1,update_id='SYN-UPD-002',
                base_catalog_sha256=inc.digest((c['dest']/'catalog.json').read_bytes()),
                catalog_version='synthetic-second-candidate',sources=[],version_links=[],
                files=[dict(record=sample_record('SYN001-F003',data,'next.txt'),input_path='next.txt',dates=dates())])
    bp=inbox/'bundle.json';write_json(bp,bundle);plan=inc.prepare(c['dest'],bp)[0]
    candidate=parent/'candidate-next';inc.stage(c['dest'],bp,candidate,plan['plan_sha256'])
    return dict(base=c['dest'],inbox=inbox,bundle=bundle,bundle_path=bp,dest=candidate,
                package=rev.snapshot(c['dest'],bp,candidate))


def test_prior_update_opinions_cannot_disappear_into_zero_gap_summary(ready):
    first=ready['package'];old_ledger=rev.append_proposals(first,make_submission(first,action='request_changes'))
    assert rev.summarize(old_ledger,first)['blocking_subjects']
    second=next_update(ready)['package'];ledger=rev.append_proposals(second,make_submission(second))
    summary=rev.summarize(ledger,second)
    assert summary['current_update_proposal_coverage_complete']
    assert not summary['blocking_subjects']  # Correctly scoped to the new batch.
    assert summary['review_scope']=='current_update_only'
    assert summary['inherited_unverified_update_ids']==['SYN-UPD-001']
    assert not summary['inherited_review_history_complete'] and not summary['proposal_coverage_complete']
    prior=second['inherited_limits']['prior_update_reviews'][0]
    assert prior['registered_review_state']=='pending' and prior['review_record_state']=='not_obtained'
    assert prior['state']=='unknown_pending_verification'
    with pytest.raises(inc.UpdateError,match='package_sha256'):
        rev.validate_ledger(old_ledger,second)
    html=rev.render_html(second,ledger)
    assert '旧复核记录未随本包取得' in html and '上述数字不代表整库复核状态' in html


def test_build_binds_real_plan_and_preserves_every_input(ready):
    c=ready; before={k:inc.tree_hashes(c[k]) for k in ('base','inbox','dest')}
    out=c['dest'].parent/'review'
    result=rev.export_review(c['base'],c['bundle_path'],c['dest'],out)
    assert result['unreviewed_subjects']==[s['subject_id'] for s in c['package']['subjects']]
    assert result['workflow_state']==rev.STATE and not result['clinical_approval']
    assert result['output_state']=='exported_proposals_only'
    assert (out/'manifest.json').is_file()
    assert rev.snapshot(c['base'],c['bundle_path'],c['dest'])==c['package']
    assert before=={k:inc.tree_hashes(c[k]) for k in before}
    m=inc._json((out/'manifest.json').read_bytes())
    for path,sha in m['files'].items():assert inc.digest((out/path).read_bytes())==sha
    p=inc._json((out/'review.json').read_bytes())
    assert p['counts']['before_files']==1 and p['counts']['after_files']==2
    relation=next(s for s in p['subjects'] if s['kind']=='relation')
    assert relation['data']['old_record']==c['old']['files'][0]
    assert relation['data']['body_comparison']=='not_performed'
    assert p['inherited_limits']['retrieval_attempts']==c['old']['retrieval_attempts']
    assert p['subjects'][0]['data']['dates']['published_on'] is None


def test_new_source_is_a_separate_review_subject(case):
    c=case;r=c['bundle']['files'][0]['record'];r['file_id']='SYN002-F001';r['source_id']='SYN002'
    c['bundle']['sources']=[dict(id='SYN002',title='SYN source',status=inc.PENDING,topics=['01'],url='https://example.org')]
    write_json(c['bundle_path'],c['bundle']);p=inc.prepare(c['base'],c['bundle_path'])[0]
    inc.stage(c['base'],c['bundle_path'],c['dest'],p['plan_sha256'])
    pack=rev.snapshot(c['base'],c['bundle_path'],c['dest'])
    assert [s['kind'] for s in pack['subjects']]==['file','source']
    assert pack['subjects'][1]['file_ids']==['SYN002-F001']


def test_partial_opinions_cannot_claim_complete_review(ready):
    p=ready['package'];sub=make_submission(p,subjects=p['subjects'][:1]);ledger=rev.append_proposals(p,sub)
    summary=rev.summarize(ledger,p)
    assert len(summary['unreviewed_subjects'])==1
    assert not summary['proposal_coverage_complete'] and not summary['clinical_approval']


def test_all_include_still_never_approves_or_switches(ready):
    p=ready['package'];l=rev.append_proposals(p,make_submission(p));s=rev.summarize(l,p)
    assert s['proposal_coverage_complete'] and not s['blocking_subjects']
    assert s['workflow_state']==rev.STATE and s['identity_verified'] is False and s['clinical_approval'] is False
    assert s['runtime_switched'] is False


@pytest.mark.parametrize('action',['request_changes','defer','propose_exclude'])
def test_other_reviewers_blockers_are_not_overwritten(ready,action):
    p=ready['package'];one=rev.append_proposals(p,make_submission(p,action=action))
    two=rev.append_proposals(p,make_submission(p,one,reviewer='SYN other'),one)
    result=rev.summarize(two,p)
    assert len(result['blocking_subjects'])==len(p['subjects'])
    assert len(result['conflicting_subjects'])==len(p['subjects'])
    assert two['events'][:len(one['events'])]==one['events']


def test_explicit_same_declared_reviewer_correction_keeps_history(ready):
    p=ready['package'];first=rev.append_proposals(p,make_submission(p,action='request_changes'))
    sub=make_submission(p,first)
    for i,e in zip(sub['items'],first['events']):i['supersedes']=e['event_sha256']
    second=rev.append_proposals(p,sub,first)
    assert second['events'][:len(first['events'])]==first['events']
    summary=rev.summarize(second,p)
    assert not summary['blocking_subjects'] and summary['total_history_events']==4 and summary['active_opinions']==2
    assert not summary['clinical_approval']


def test_cannot_correct_other_reviewer(ready):
    p=ready['package'];first=rev.append_proposals(p,make_submission(p))
    sub=make_submission(p,first,reviewer='SYN other')
    sub['items'][0]['supersedes']=first['events'][0]['event_sha256']
    with pytest.raises(inc.UpdateError,match='latest opinion'):rev.append_proposals(p,sub,first)


def test_same_name_different_role_does_not_silently_replace(ready):
    p=ready['package'];first=rev.append_proposals(p,make_submission(p,action='defer'))
    sub=make_submission(p,first);sub['reviewer']['role']='clinical'
    second=rev.append_proposals(p,sub,first)
    assert rev.summarize(second,p)['conflicting_subjects']


def test_repeat_submission_requires_explicit_history_hash(ready):
    p=ready['package'];sub=make_submission(p);first=rev.append_proposals(p,sub)
    with pytest.raises(inc.UpdateError,match='history conflict'):rev.append_proposals(p,sub,first)


@pytest.mark.parametrize('mutation,message',[
    (lambda s:s.update(approved=True),'unsupported decision'),
    (lambda s:s.update(schema_version=True),'submission version'),
    (lambda s:s.update(package_sha256='0'*64),'package changed'),
    (lambda s:s.update(expected_ledger_sha256='0'*64),'history conflict'),
    (lambda s:s.update(items=[]),'empty'),
    (lambda s:s['reviewer'].update(identity_verified=True),'identity fields'),
    (lambda s:s['reviewer'].update(name=''),'reviewer name'),
    (lambda s:s['reviewer'].update(role='administrator'),'reviewer role'),
    (lambda s:s['reviewer'].update(kind='human_approved'),'reviewer role'),
    (lambda s:s.update(recorded_at='2026-10-01'),'timezone'),
    (lambda s:s['items'][0].update(subject_id='file:MISSING-F001'),'unknown review subject'),
    (lambda s:s['items'][0].update(subject_sha256='0'*64),'subject version'),
    (lambda s:s['items'][0].update(decision='approved'),'never approval'),
    (lambda s:s['items'][0].update(rationale=' '),'rationale'),
    (lambda s:s['items'][0].update(evidence=[]),'needs original locator'),
    (lambda s:s['items'][0]['evidence'][0].update(file_id='SYN001-F099'),'does not belong'),
    (lambda s:s['items'][0]['evidence'][0].update(locator=''),'original locator'),
    (lambda s:s['items'][0]['evidence'][0].update(note=''),'evidence note'),
    (lambda s:s['items'][0]['evidence'][0].update(human_approved=True),'evidence fields'),
    (lambda s:s['items'][0].update(supersedes='0'*64),'latest opinion'),
])
def test_invalid_or_fabricated_approval_rejected(ready,mutation,message):
    p=ready['package'];s=make_submission(p);mutation(s)
    with pytest.raises(inc.UpdateError,match=message):rev.append_proposals(p,s)


def test_duplicate_subject_rejected(ready):
    p=ready['package'];s=make_submission(p);s['items'][1]=copy.deepcopy(s['items'][0])
    with pytest.raises(inc.UpdateError,match='duplicate subject'):rev.append_proposals(p,s)


def test_ai_opinion_remains_ai_not_human_approval(ready):
    p=ready['package'];s=make_submission(p);s['reviewer']['kind']='ai_assisted';l=rev.append_proposals(p,s)
    assert all(e['reviewer']['kind']=='ai_assisted' for e in l['events'])
    assert not l['identity_verified'] and not l['clinical_approval']


@pytest.mark.parametrize('kind',['ledger_hash','event_hash','event_order','approval','binding'])
def test_ledger_tampering_and_fabricated_release_flags_fail(ready,kind):
    p=ready['package'];l=rev.append_proposals(p,make_submission(p));body={k:v for k,v in l.items() if k!='ledger_sha256'}
    if kind=='ledger_hash':l['ledger_sha256']='0'*64
    else:
        if kind=='event_hash':body['events'][0]['proposal']['rationale']='tamper'
        if kind=='event_order':body['events']=list(reversed(body['events']))
        if kind=='approval':body['clinical_approval']=True
        if kind=='binding':body['package_sha256']='0'*64
        l=rev.signed(body,'ledger_sha256')
    with pytest.raises(inc.UpdateError):rev.validate_ledger(l,p)


@pytest.mark.parametrize('where',['base','candidate','bundle'])
def test_changed_inputs_invalidate_the_whole_review_package(ready,where):
    c=ready
    if where=='base':(c['base']/'audit-change.txt').write_text('parallel change')
    if where=='candidate':(c['dest']/'extra.txt').write_text('candidate changed')
    if where=='bundle':c['bundle']['files'][0]['dates']['basis']['retrieved_at']='new basis';write_json(c['bundle_path'],c['bundle'])
    with pytest.raises((inc.UpdateError,ValueError,OSError)):
        rev.snapshot(c['base'],c['bundle_path'],c['dest'])


def test_incomplete_candidate_rejected(ready):
    c=ready;(c['dest']/'catalog.json').unlink()
    with pytest.raises(OSError):rev.snapshot(c['base'],c['bundle_path'],c['dest'])


@pytest.mark.parametrize('where',['base','inbox','candidate','parent'])
def test_output_cannot_overlap_inputs(ready,where):
    c=ready;o={'base':c['base']/'reviews','inbox':c['inbox']/'reviews','candidate':c['dest']/'reviews','parent':c['base'].parent}[where]
    with pytest.raises(inc.UpdateError,match='overlaps'):rev.export_review(c['base'],c['bundle_path'],c['dest'],o)


def test_existing_output_and_symlinks_are_not_overwritten(ready,tmp_path):
    c=ready;o=tmp_path/'exists';o.mkdir();(o/'mine.txt').write_text('keep')
    with pytest.raises(FileExistsError):rev.export_review(c['base'],c['bundle_path'],c['dest'],o)
    link=tmp_path/'alias';link.symlink_to(o,target_is_directory=True)
    with pytest.raises(inc.UpdateError,match='symlink'):rev.export_review(c['base'],c['bundle_path'],c['dest'],link)
    assert (o/'mine.txt').read_text()=='keep'


@pytest.mark.parametrize('error',['write','publish'])
def test_failure_never_claims_complete_export_or_changes_candidate(ready,monkeypatch,error):
    c=ready;before=inc.tree_hashes(c['dest']);o=c['dest'].parent/'failed'
    if error=='write':monkeypatch.setattr(inc,'_write_new',lambda *a:(_ for _ in ()).throw(OSError('disk full')))
    else:monkeypatch.setattr(rev.os,'link',lambda *a:(_ for _ in ()).throw(OSError('link unsupported')))
    with pytest.raises(OSError):rev.export_review(c['base'],c['bundle_path'],c['dest'],o)
    assert not (o/'manifest.json').exists() and inc.tree_hashes(c['dest'])==before


def test_html_escapes_source_injection_and_has_no_external_dependencies(ready):
    p=copy.deepcopy(ready['package']);p['subjects'][0]['title']='</script><script>window.PWNED=1</script>'
    l=rev.blank_ledger(p);text=rev.render_html(p,l)
    assert '</script><script>window.PWNED' not in text
    assert '\\u003c/script' in text
    assert 'connect-src \'none\'' in text and 'innerHTML' not in text and 'fetch(' not in text
    assert '<script src=' not in text
    assert 'window.print()' in text
    assert '未认证' in text and '不是正式放行页' in text


def test_record_produces_new_outputs_without_mutating_prior(ready):
    c=ready;p=c['package'];parent=c['dest'].parent;d=parent/'decisions.json';write_json(d,make_submission(p))
    first=parent/'review1';rev.export_review(c['base'],c['bundle_path'],c['dest'],first,decisions=d)
    l=inc._json((first/'review-record.json').read_bytes());before=inc.tree_hashes(first)
    second_input=make_submission(p,l,reviewer='other',action='request_changes');write_json(d,second_input)
    second=parent/'review2';result=rev.export_review(c['base'],c['bundle_path'],c['dest'],second,decisions=d,prior=first/'review-record.json')
    assert result['conflicting_subjects'] and before==inc.tree_hashes(first)
    assert len(inc._json((second/'review-record.json').read_bytes())['events'])==4


def test_cli_actual_build_record_and_no_approval_command(ready):
    c=ready;parent=c['dest'].parent;o=parent/'cli'
    args=[sys.executable,'-m','reference_library.update_review','build','--base',str(c['base']),'--bundle',str(c['bundle_path']),'--candidate',str(c['dest']),'--output',str(o)]
    r=subprocess.run(args,capture_output=True,text=True);assert r.returncode==0,r.stderr
    args[3]='approve';r=subprocess.run(args,capture_output=True,text=True);assert r.returncode!=0
    args[3]='record';r=subprocess.run(args,capture_output=True,text=True);assert r.returncode==2 and 'needs decisions' in r.stderr


def test_actual_full_corpus_review_keeps_400_records_and_closes_no_gaps(tmp_path):
    if os.environ.get('MATRIX_WP2B_FULL_CORPUS')!='1':
        pytest.skip('Full repository corpus not mounted in isolated local workspace')
    base=Path(__file__).resolve().parents[2]/'reference_data';old=inc._json((base/'catalog.json').read_bytes())
    assert len(old['files'])==400,'Pinned corpus changed; explicit rebaseline required'
    before=inc.tree_hashes(base);inbox=tmp_path/'inbox';inbox.mkdir();data=b'SYNTHETIC WP2B TEST; NOT REGULATORY EVIDENCE'
    (inbox/'synthetic.txt').write_bytes(data);r=sample_record('WP2BSYN-F001',data);t=old['topics'][0];r['topic_ids']=[t['key']];r['topics']=[t['name']]
    b=dict(schema_version=1,update_id='WP2B-SYNTHETIC-ONLY',base_catalog_sha256=inc.digest((base/'catalog.json').read_bytes()),catalog_version='synthetic-review-only',
           sources=[dict(id='WP2BSYN',title='synthetic source',status=inc.PENDING,topics=[t['key']],url='https://example.org')],
           files=[dict(record=r,input_path='synthetic.txt',dates=dates())],version_links=[])
    bp=inbox/'bundle.json';write_json(bp,b);p=inc.prepare(base,bp)[0];candidate=tmp_path/'candidate';inc.stage(base,bp,candidate,p['plan_sha256'])
    pack=rev.snapshot(base,bp,candidate);output=tmp_path/'review';rev.export_review(base,bp,candidate,output)
    assert pack['counts']['after_files']==401 and pack['counts']['old_records_changed']==0
    assert pack['inherited_limits']['unclosed_items']==old['unclosed_items']
    proposal=tmp_path/'proposals.json';write_json(proposal,make_submission(pack,action='defer'))
    result=rev.export_review(base,bp,candidate,tmp_path/'review2',decisions=proposal)
    assert len(result['blocking_subjects'])==2 and not result['clinical_approval']
    inc.verify_candidate(candidate,p);assert inc.tree_hashes(base)==before
