"""WP2-A fail-closed contracts. Fixtures are explicitly synthetic, not guidance."""
from __future__ import annotations

import copy
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from reference_library.catalog import ReferenceLibrary
from reference_library import incremental as inc


def sample_record(fid, data, name="synthetic.txt"):
    sha = inc.digest(data)
    return dict(file_id=fid, source_id=fid.rsplit("-F", 1)[0], title="合成记录，不是指导原则",
                source_title="合成来源", original_filename=name,
                original_relative_path="98_原文库/合成/" + name,
                asset_path="files/" + sha + ".txt", sha256=sha, bytes=len(data), format="html-text",
                file_version="synthetic-v1", file_status=inc.PENDING, keywords=["合成"],
                topics=["合成主题"], topic_ids=["01"], language="中文", publishing_jurisdiction="测试地区",
                kind="测试", is_default=False, role="支持文档", acquisition_state="已取得文件，全文完整性未核验",
                source_url="https://example.org/synthetic", download_url="https://example.org/synthetic.txt",
                publisher="合成机构", project_applicability_verified=False)


def dates():
    return dict(published_on=None, revised_on=None, effective_on=None,
                retrieved_at="2026-09-30T00:00:00Z", basis={"retrieved_at": "synthetic test fixture creation log"})


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(inc.encode(value))


@pytest.fixture
def case(tmp_path):
    base, inbox, dest = tmp_path/"base", tmp_path/"inbox", tmp_path/"candidate"
    (base/"files").mkdir(parents=True); inbox.mkdir()
    b = b"SYNTHETIC BASE - not guidance"
    row = sample_record("SYN001-F001", b)
    old = dict(schema_version=1, catalog_version="synthetic-base", scope="test only",
               sources=[dict(id="SYN001",title="合成来源",status="保留旧状态",topics=["01"],url="https://example.org")],
               files=[row], topics=[dict(key="01",name="合成主题")],
               unclosed_items=[dict(id="G1",state="download_failed",closed=False)],
               retrieval_attempts=[dict(id="A1",outcome="download_failed")],
               chinese_audit=[dict(id="ZH1",state="pending")], import_verified_on="historical-date",
               arbitrary_old_metadata={"preserve": ["unknown future field"]})
    write_json(base/"catalog.json",old);(base/row["asset_path"]).write_bytes(b)
    (base/"extracted").mkdir();(base/"extracted/previous.json").write_text('{"historical":true}')
    (base/"browse").mkdir();(base/"browse/README.md").write_text("stale navigation, must not copy")
    (base/"old_index.sqlite").write_bytes(b"stale index, must not copy")
    incoming=b"SYNTHETIC NEXT - not guidance";(inbox/"next.txt").write_bytes(incoming)
    bundle=dict(schema_version=1,update_id="SYN-UPD-001",base_catalog_sha256=inc.digest((base/"catalog.json").read_bytes()),
                catalog_version="synthetic-candidate",sources=[],version_links=[],
                files=[dict(record=sample_record("SYN001-F002",incoming,"next.txt"),input_path="next.txt",dates=dates())])
    bundle_path=inbox/"bundle.json";write_json(bundle_path,bundle)
    return dict(base=base,inbox=inbox,dest=dest,old=old,bundle=bundle,bundle_path=bundle_path)


def save(c):
    write_json(c["bundle_path"],c["bundle"])


def plan(c):
    save(c); return inc.prepare(c["base"],c["bundle_path"])[0]


def run(c):
    p=plan(c)
    return inc.stage(c["base"],c["bundle_path"],c["dest"],p["plan_sha256"])


def test_plan_has_no_writes_and_is_deterministic(case):
    save(case);before=inc.tree_hashes(case["base"])
    one=inc.prepare(case["base"],case["bundle_path"])[0]
    two=inc.prepare(case["base"],case["bundle_path"])[0]
    assert one==two and one["before_files"]==1 and one["after_files"]==2
    assert not case["dest"].exists() and before==inc.tree_hashes(case["base"])


def test_candidate_preserves_every_old_record_log_and_unknown_field(case):
    before=inc.tree_hashes(case["base"]); result=run(case)
    assert result["state"]=="staged_pending_review" and not result["runtime_switched"]
    lib=ReferenceLibrary(case["dest"])
    assert lib.data["files"][0]==case["old"]["files"][0]
    assert lib.data["sources"]==case["old"]["sources"]
    for key in set(case["old"])-{"catalog_version","files"}:
        assert lib.data[key]==case["old"][key]
    assert (case["dest"]/"extracted/previous.json").read_bytes()==(case["base"]/"extracted/previous.json").read_bytes()
    assert not (case["dest"]/"browse").exists() and not (case["dest"]/"old_index.sqlite").exists()
    assert inc.tree_hashes(case["base"])==before
    event=lib.data["incremental_updates"][-1]
    assert event["date_metadata"][0]["published_on"] is None
    assert event["review_state"]=="pending"
    assert lib.search("next.txt")["items"][0]["file_id"]=="SYN001-F002"
    inc.verify_candidate(case["dest"],plan(case))


def test_replay_is_idempotent_and_does_not_rewrite_receipt(case):
    p=plan(case);inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
    before=inc.tree_hashes(case["dest"])
    assert inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])["state"]=="already_staged"
    assert inc.tree_hashes(case["dest"])==before


def test_duplicate_content_retains_ids_without_duplicate_asset(case):
    old=case["old"]["files"][0]; entry=case["bundle"]["files"][0]
    entry["record"]=copy.deepcopy(old);entry["record"]["file_id"]="SYN001-F002";entry["input_path"]=None
    p=run(case);assert p["after_files"]==2 and p["unique_assets_after"]==1
    assert len(list((case["dest"]/"files").iterdir()))==1


def test_existing_exact_record_can_be_reused_without_changing_old_status(case):
    case["bundle"]["files"].append(dict(record=case["old"]["files"][0],input_path=None,dates=dates()))
    assert run(case)["reused_file_ids"]==["SYN001-F001"]


def test_new_source_and_version_relationship_are_candidates(case):
    case["bundle"]["sources"]=[dict(id="SYN002",title="new",topics=["01"],url="https://example.org/new",status=inc.PENDING)]
    row=case["bundle"]["files"][0]["record"];row["file_id"]="SYN002-F001";row["source_id"]="SYN002"
    case["bundle"]["version_links"]=[dict(old_file_id="SYN001-F001",new_file_id="SYN002-F001",kind="revision_candidate",basis="synthetic test relation")]
    case["bundle"]["files"][0]["dates"].update(effective_on="2027-01-01")
    case["bundle"]["files"][0]["dates"]["basis"]["effective_on"]="explicit synthetic future date"
    run(case);d=ReferenceLibrary(case["dest"]).data
    assert d["files"][0]==case["old"]["files"][0]
    assert d["files"][-1]["is_default"] is False
    assert d["incremental_updates"][-1]["version_links"][0]["review_state"]=="pending"


@pytest.mark.parametrize("mutation,message", [
    (lambda b:b.update(delete_ids=["SYN001-F001"]),"bundle contract"),
    (lambda b:b.update(schema_version=True),"bundle contract"),
    (lambda b:b.update(base_catalog_sha256="0"*64),"base catalog conflict"),
    (lambda b:b.update(catalog_version="synthetic-base"),"new catalog version"),
    (lambda b:b.update(update_id="../bad"),"invalid update ID"),
    (lambda b:b["files"].append(copy.deepcopy(b["files"][0])),"duplicate incoming ID"),
    (lambda b:b["files"][0]["record"].update(is_default=True),"cannot be default"),
    (lambda b:b["files"][0]["record"].update(project_applicability_verified=True),"cannot be default"),
    (lambda b:b["files"][0]["record"].update(human_approved=True),"unsupported file fields"),
    (lambda b:b["files"][0]["record"].update(file_status="正式采用"),"pending review"),
    (lambda b:b["files"][0]["record"].update(acquisition_state="完整全文，已核准"),"acquisition state"),
    (lambda b:b["files"][0]["record"].pop("title"),"unsupported file fields"),
    (lambda b:b["files"][0]["record"].update(bytes=True),"byte count"),
    (lambda b:b["files"][0]["record"].update(bytes=0),"byte count"),
    (lambda b:b["files"][0]["record"].update(bytes=inc.MAX_ASSET+1),"byte count"),
    (lambda b:b["files"][0]["record"].update(bytes=2),"checksum mismatch"),
    (lambda b:b["files"][0]["record"].update(topic_ids=["99"]),"unknown or duplicate topic"),
    (lambda b:b["files"][0]["record"].update(topics=["invented label"]),"topic labels differ"),
    (lambda b:b["files"][0]["record"].update(source_id="MISSING"),"unknown source"),
    (lambda b:b["files"][0]["record"].update(file_id="OTHER-F002"),"file/source ID mismatch"),
    (lambda b:b["files"][0]["record"].update(format="exe"),"unsupported incoming format"),
    (lambda b:b["files"][0]["record"].update(asset_path="../outside"),"asset path/hash"),
    (lambda b:b["files"][0]["record"].update(original_filename="../../bad.txt"),"unsafe relative path"),
    (lambda b:b["files"][0]["record"].update(source_url="javascript:alert(1)"),"source URL"),
    (lambda b:b["files"][0]["record"].update(source_url="https://u:p@example.org"),"source URL"),
    (lambda b:b["files"][0]["record"].update(download_url="https://example.org?token=secret"),"credential-like"),
    (lambda b:b["files"][0]["record"].update(inventory_checked_on="2026-01-01"),"auto-asserted"),
    (lambda b:b["files"][0]["dates"].update(published_on="2026-02-30"),"invalid date"),
    (lambda b:b["files"][0]["dates"].update(published_on="2026-01-01"),"own basis"),
    (lambda b:b["files"][0]["dates"].update(retrieved_at="2026-01-01"),"retrieval timestamp"),
    (lambda b:b["files"][0].update(input_path=None),"needs input_path"),
    (lambda b:b.update(version_links=[dict(old_file_id="SYN001-F001",new_file_id="SYN001-F002",kind="supersedes",basis="bad")]),"no automatic supersession"),
])
def test_invalid_input_rejected_without_any_output(case,mutation,message):
    before=inc.tree_hashes(case["base"]);mutation(case["bundle"]);save(case)
    with pytest.raises(inc.UpdateError,match=message):inc.prepare(case["base"],case["bundle_path"])
    assert inc.tree_hashes(case["base"])==before and not case["dest"].exists()


@pytest.mark.parametrize("field",["sha256","title","is_default"])
def test_same_file_id_cannot_replace_bytes_or_metadata(case,field):
    e=case["bundle"]["files"][0];e["record"]=copy.deepcopy(case["old"]["files"][0]);e["input_path"]=None
    e["record"][field]= "changed" if field!="is_default" else True
    with pytest.raises(inc.UpdateError,match="existing file ID"):plan(case)


def test_same_source_cannot_be_changed(case):
    s=copy.deepcopy(case["old"]["sources"][0]);s["title"]="changed";case["bundle"]["sources"]=[s]
    with pytest.raises(inc.UpdateError,match="existing source"):plan(case)


@pytest.mark.parametrize("path",["../escape.txt","/tmp/escape","C:\\secret\\x.pdf","a/../x","NUL.txt"])
def test_incoming_paths_confined(case,path):
    case["bundle"]["files"][0]["input_path"]=path
    with pytest.raises((inc.UpdateError,FileNotFoundError)):plan(case)


def test_symlink_input_and_destination_never_followed(case,tmp_path):
    (case["inbox"]/"link.txt").symlink_to(case["inbox"]/"next.txt")
    case["bundle"]["files"][0]["input_path"]="link.txt"
    with pytest.raises(inc.UpdateError,match="symlink"):plan(case)
    case["bundle"]["files"][0]["input_path"]="next.txt";p=plan(case)
    target=tmp_path/"private";target.mkdir();case["dest"].symlink_to(target,target_is_directory=True)
    with pytest.raises(inc.UpdateError,match="symlink"):
        inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
    assert list(target.iterdir())==[]


@pytest.mark.parametrize("where",["base","base_child","inbox","ancestor"])
def test_output_must_be_disjoint(case,where):
    p=plan(case)
    d={"base":case["base"],"base_child":case["base"]/"nested","inbox":case["inbox"]/"out","ancestor":case["base"].parent}[where]
    with pytest.raises(inc.UpdateError,match="overlaps"):
        inc.stage(case["base"],case["bundle_path"],d,p["plan_sha256"])


def test_optimistic_plan_guard_detects_new_base_metadata(case):
    p=plan(case);d=copy.deepcopy(case["old"]);d["unclosed_items"].append({"id":"new"});write_json(case["base"]/"catalog.json",d)
    with pytest.raises(inc.UpdateError,match="base catalog conflict"):
        inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])


def test_plan_token_binds_even_unrelated_base_files(case):
    p=plan(case);(case["base"]/"new-audit.txt").write_text("parallel audit")
    with pytest.raises(inc.UpdateError,match="plan conflict"):
        inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])


@pytest.mark.parametrize("failure",["copy","incoming_changed","base_changed","publish"])
def test_interrupted_stage_cannot_damage_active_library(case,monkeypatch,failure):
    p=plan(case);before=inc.tree_hashes(case["base"]);original=inc._copy_verified;count=0
    def copy_fault(src,dst,sha):
        nonlocal count
        count+=1
        if failure=="copy":raise OSError("synthetic disk full")
        original(src,dst,sha)
        if count==1 and failure=="incoming_changed":(case["inbox"]/"next.txt").write_text("tampered")
        if count==1 and failure=="base_changed":(case["base"]/"parallel.txt").write_text("other writer; must preserve")
    monkeypatch.setattr(inc,"_copy_verified",copy_fault)
    if failure=="publish":monkeypatch.setattr(inc.os,"link",lambda *a,**k:(_ for _ in ()).throw(OSError("unsupported filesystem")))
    with pytest.raises((OSError,inc.UpdateError)):
        inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
    assert not (case["dest"]/"catalog.json").exists()
    after=inc.tree_hashes(case["base"])
    for k,v in before.items():assert after[k]==v
    if failure!="base_changed":assert after==before
    else:assert (case["base"]/"parallel.txt").exists()


def test_existing_unmanaged_directory_is_not_deleted(case):
    case["dest"].mkdir();(case["dest"]/"colleague.txt").write_text("retain")
    with pytest.raises((OSError,inc.UpdateError)):run(case)
    assert (case["dest"]/"colleague.txt").read_text()=="retain"


def test_tampered_candidate_cannot_be_reported_as_idempotent_success(case):
    run(case);p=plan(case);(case["dest"]/"extracted/previous.json").write_text("tamper")
    with pytest.raises(inc.UpdateError,match="tree changed"):
        inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])


def test_no_clobber_final_publication(case,monkeypatch):
    p=plan(case);real_link=inc.os.link
    def race(src,dst):
        Path(dst).write_text("other writer")
        return real_link(src,dst)
    monkeypatch.setattr(inc.os,"link",race)
    with pytest.raises(FileExistsError):inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
    assert (case["dest"]/"catalog.json").read_text()=="other writer"


@pytest.mark.parametrize("raw",[b'{"x":1,"x":2}',b'{"x":NaN}',b'[]',b'{broken'])
def test_ambiguous_json_rejected(raw):
    with pytest.raises(inc.UpdateError):inc._json(raw)


def test_cli_preview_and_missing_commit_token(case):
    command=[sys.executable,"-m","reference_library.incremental","plan","--base",str(case["base"]),"--bundle",str(case["bundle_path"])]
    r=subprocess.run(command,capture_output=True,text=True)
    assert r.returncode==0 and json.loads(r.stdout)["state"]=="planned"
    command[3]="stage"
    r=subprocess.run(command,capture_output=True,text=True)
    assert r.returncode==2 and "requires destination" in r.stderr
    assert not case["dest"].exists()


def test_full_repository_append_retains_all_400_records_when_requested(tmp_path):
    if os.environ.get("MATRIX_WP2_FULL_CORPUS")!="1":
        pytest.skip("full repository corpus not requested in isolated unit workspace")
    base=Path(__file__).resolve().parents[2]/"reference_data"
    assert (base/"catalog.json").is_file(), "full-corpus CI must not silently skip missing data"
    old=json.loads((base/"catalog.json").read_text(encoding="utf-8"))
    assert len(old["files"])==400, "pinned baseline changed; rebaseline explicitly"
    before=inc.tree_hashes(base)
    root=tmp_path/"inbox";root.mkdir();b=b"SYNTHETIC WP2 FULL-CORPUS TEST; NOT CLINICAL EVIDENCE";(root/"synthetic.txt").write_bytes(b)
    r=sample_record("WP2SYN-F001",b);t=old["topics"][0];r["topic_ids"]=[t["key"]];r["topics"]=[t["name"]]
    u=dict(schema_version=1,update_id="full-corpus-synthetic",base_catalog_sha256=inc.digest((base/"catalog.json").read_bytes()),
           catalog_version="synthetic-wp2-only",sources=[dict(id="WP2SYN",title="synthetic",status=inc.PENDING,topics=[t["key"]],url="https://example.org")],
           files=[dict(record=r,input_path="synthetic.txt",dates=dates())],version_links=[])
    write_json(root/"bundle.json",u);p=inc.prepare(base,root/"bundle.json")[0]
    destination=tmp_path/"candidate";result=inc.stage(base,root/"bundle.json",destination,p["plan_sha256"])
    assert result["before_files"]==400 and result["after_files"]==401
    new=ReferenceLibrary(destination).data
    assert new["files"][:400]==old["files"] and new["sources"][:len(old["sources"])]==old["sources"]
    assert inc.tree_hashes(base)==before
    inc.verify_candidate(destination,p)
    assert inc.stage(base,root/"bundle.json",destination,p["plan_sha256"])["state"]=="already_staged"


def test_second_candidate_preserves_first_receipt_and_history(case,tmp_path):
    run(case)
    first=case["dest"];first_catalog=ReferenceLibrary(first).data
    second=tmp_path/"candidate2"
    bundle=copy.deepcopy(case["bundle"])
    bundle["base_catalog_sha256"]=inc.digest((first/"catalog.json").read_bytes())
    bundle["update_id"]="SYN-UPD-002";bundle["catalog_version"]="synthetic-candidate-2"
    bundle["files"][0]["record"]["file_id"]="SYN001-F003"
    write_json(case["bundle_path"],bundle)
    p=inc.prepare(first,case["bundle_path"])[0]
    inc.stage(first,case["bundle_path"],second,p["plan_sha256"])
    result=ReferenceLibrary(second).data
    assert len(result["files"])==3 and len(result["incremental_updates"])==2
    assert result["files"][:2]==first_catalog["files"]
    assert result["incremental_updates"][0]==first_catalog["incremental_updates"][0]
    assert (second/"update_receipts/SYN-UPD-001.json").read_bytes()==(first/"update_receipts/SYN-UPD-001.json").read_bytes()
    inc.verify_candidate(second,p)


def test_duplicate_version_relation_refused(case):
    link=dict(old_file_id="SYN001-F001",new_file_id="SYN001-F002",kind="revision_candidate",basis="synthetic")
    case["bundle"]["version_links"]=[link,copy.deepcopy(link)]
    with pytest.raises(inc.UpdateError,match="duplicate version"):plan(case)


def test_reuse_only_does_not_write_new_version(case):
    case["bundle"]["files"]=[dict(record=case["old"]["files"][0],input_path=None,dates=dates())]
    with pytest.raises(inc.UpdateError,match="no new file"):plan(case)


def test_casefold_collision_file_ids_blocked_by_source_contract(case):
    case["bundle"]["files"][0]["record"]["file_id"]="syn001-F002"
    with pytest.raises(inc.UpdateError,match="invalid file ID"):plan(case)


def test_orphan_source_rejected(case):
    case["bundle"]["sources"]=[dict(id="ORPHAN",title="orphan",topics=["01"],url="https://example.org",status=inc.PENDING)]
    with pytest.raises(inc.UpdateError,match="orphan new source"):plan(case)


def test_stage_requires_plan_hash_and_reports_partial_directory(case,monkeypatch):
    p=plan(case)
    with pytest.raises(inc.UpdateError,match="plan conflict"):
        inc.stage(case["base"],case["bundle_path"],case["dest"],"0"*64)
    assert not case["dest"].exists()
    def fail(*_):raise OSError("disk full")
    monkeypatch.setattr(inc,"_copy_verified",fail)
    with pytest.raises(OSError):inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
    assert case["dest"].is_dir() and not (case["dest"]/"catalog.json").exists()
    with pytest.raises(OSError):inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])


def test_optional_metadata_cannot_smuggle_review_objects(case):
    case["bundle"]["files"][0]["record"]["chinese_status"]={"human_approved":True}
    with pytest.raises(inc.UpdateError,match="metadata must be text"):plan(case)


def test_corrupt_base_original_blocks_planning(case):
    (case["base"]/case["old"]["files"][0]["asset_path"]).write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="checksum mismatch"):plan(case)
    assert not case["dest"].exists()


def test_parallel_writers_share_no_partial_success(case,monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    p=plan(case);copy_started=threading.Event();allow_copy=threading.Event();original=inc._copy_verified
    def paused_copy(src,dst,sha):
        copy_started.set();assert allow_copy.wait(5);return original(src,dst,sha)
    monkeypatch.setattr(inc,"_copy_verified",paused_copy)
    with ThreadPoolExecutor(max_workers=1) as ex:
        first=ex.submit(inc.stage,case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
        assert copy_started.wait(5)
        try:
            with pytest.raises((OSError,inc.UpdateError)):
                inc.stage(case["base"],case["bundle_path"],case["dest"],p["plan_sha256"])
        finally:allow_copy.set()
        assert first.result()["state"]=="staged_pending_review"
    inc.verify_candidate(case["dest"],p)
