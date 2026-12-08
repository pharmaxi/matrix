"""Employee navigation contracts; synthetic tests are not medical acceptance."""
import copy
import hashlib
import importlib.util
import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from reference_library.catalog import ReferenceLibrary, original_library_path, preflight

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("employee_navigation_builder", ROOT / "scripts/build_reference_navigation.py")
nav = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nav)


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path / "reference_data"
    (root / "files").mkdir(parents=True)
    blob = b"synthetic guidance asset; not clinical evidence"
    sha = hashlib.sha256(blob).hexdigest()
    (root / "files" / (sha + ".txt")).write_bytes(blob)
    record = dict(file_id="SYN001-F001", source_id="SYN001", title="合成导航主文", source_title="导航测试",
                  original_filename="old_filing_name_v1.txt", original_relative_path="98_原文库/02_原分类/old_filing_name_v1.txt",
                  asset_path="files/" + sha + ".txt", sha256=sha, bytes=len(blob), format="html-text",
                  file_version="测试V1", file_status="仅合成数据", keywords=["检索"], topics=["示例主题"],
                  topic_ids=["01"], language="中文", publishing_jurisdiction="合成地区", kind="测试",
                  is_default=True, role="指导原则正文", acquisition_state="合成全文", source_url="https://example.org/source",
                  publisher="合成机构", project_applicability_verified=False)
    data = dict(schema_version=1, catalog_version="synthetic-v1", topics=[dict(key="01",name="示例主题")],
                sources=[dict(id="SYN001",title="合成来源")], files=[record],
                unclosed_items=[dict(id="G1",title="未核实事项",state="待核",next_action="人工复核",closed=False)])
    (root / "catalog.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
    return root, data


def save(corpus):
    root, data = corpus
    (root / "catalog.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
    return ReferenceLibrary(root)


@pytest.mark.parametrize("query", ["old_filing_name_v1.txt", "old filing name v1.txt", "98_原文库/02_原分类", "98_原文库\\02_原分类", "SYN001-F001", "合成导航主文"])
def test_original_names_paths_titles_and_ids(corpus, query):
    result = save(corpus).search(query)
    assert result["items"][0]["file_id"] == "SYN001-F001"
    assert result["scope"] == "metadata"
    assert result["original_names_searched"] is True
    assert result["items"][0]["project_applicability_verified"] is False


def test_preflight_does_not_expand_to_path_only_candidates(corpus, monkeypatch):
    corpus[1]["files"][0]["original_relative_path"] = "98/warfarin/old.txt"
    save(corpus)
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT",str(corpus[0]))
    assert ReferenceLibrary(corpus[0]).search("warfarin")["total_hits"] == 1
    result = preflight("warfarin")
    assert result["coverage"]["total_hits"] == 0
    assert result["product_identity_verified"] is False


@pytest.mark.parametrize("value", ["C:\\private\\name.pdf", "/home/user/file.pdf", "../../private.pdf", "a/../private", "x\nsecret", "//server/share/file.pdf"])
def test_machine_or_unsafe_paths_not_displayed(value):
    assert original_library_path(value) == ""


def test_path_display_is_relative_and_legacy_private_key_stays_hidden(corpus):
    r = save(corpus).search("")["items"][0]
    assert r["library_relative_path"].startswith("98_原文库/")
    assert "original_relative_path" not in r and "asset_path" not in r


def test_filters_and_pagination_preserved(corpus):
    _, data = corpus
    r = copy.deepcopy(data["files"][0]); r["file_id"]="SYN001-F002";r["is_default"]=False;r["file_version"]="测试V2"
    data["files"].append(r)
    lib=save(corpus)
    first=lib.search("old_filing",limit=1)
    second=lib.search("old_filing",limit=1,offset=1)
    assert first["has_more"] and not second["has_more"]
    assert first["items"][0]["file_id"] != second["items"][0]["file_id"]
    assert lib.search("old_filing",language="英文")["status"] == "not_found"


def test_complete_navigation_duplicate_content_ids_and_reproducibility(corpus):
    root, data = corpus
    r=copy.deepcopy(data["files"][0]);r["file_id"]="SYN001-F002";r["file_version"]="测试V2";data["files"].append(r)
    lib=save(corpus);before=(root/"catalog.json").read_bytes();assets={p.name:p.read_bytes() for p in (root/"files").iterdir()}
    result=nav.build(root)
    assert result["file_records"]==2 and result["unique_assets"]==1
    assert result["assets_verified"] and not result["clinical_approval"]
    assert nav.build(root,check=True)==result
    assert nav.build(root)==result
    assert (root/"catalog.json").read_bytes()==before
    assert {p.name:p.read_bytes() for p in (root/"files").iterdir()}==assets
    card=(root/"browse/files-01.md").read_text()
    for r in data["files"]:
        assert 'id="file-'+r["file_id"]+'"' in card
    assert "原分类路径" in card and "目录登记状态" in card
    assert lib.fingerprint==result["catalog_sha256"]


@pytest.mark.parametrize("separator", ["/", "\\"])
def test_directory_navigation_is_identical_with_windows_and_posix_path_flavours(corpus,monkeypatch,separator):
    root,data=corpus
    data["files"][0]["original_relative_path"]=separator.join(
        ["98_原文库","02_原分类","old_filing_name_v1.txt"])
    save(corpus)
    monkeypatch.setattr(nav,"Path",PurePosixPath)
    posix=nav.render_navigation(root)
    monkeypatch.setattr(nav,"Path",PureWindowsPath)
    windows=nav.render_navigation(root)
    # Compare every output and manifest hash, not just a prettified header.
    assert windows==posix
    assert "98\\_原文库/02\\_原分类" in windows["directories.md"]
    assert json.loads(windows["manifest.json"])["assets_verified"] is True


@pytest.mark.parametrize("mode", ["missing", "checksum", "duplicate", "unknown_topic", "bad_path", "unknown_source"])
def test_fail_before_publication(corpus,mode):
    root,data=corpus
    r=data["files"][0]
    if mode=="missing":(root/r["asset_path"]).unlink()
    if mode=="checksum":(root/r["asset_path"]).write_bytes(b"different")
    if mode=="duplicate":data["files"].append(copy.deepcopy(r))
    if mode=="unknown_topic":r["topic_ids"]=["not-known"]
    if mode=="bad_path":r["asset_path"]="../outside.txt"
    if mode=="unknown_source":r["source_id"]="unknown"
    save_path=root/"catalog.json";save_path.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises((ValueError,OSError)):
        nav.build(root)
    assert not (root/"browse").exists()


def test_check_rejects_stale_and_unknown_files(corpus):
    root,_=corpus;nav.build(root)
    (root/"browse/README.md").write_text("tampered",encoding="utf-8")
    with pytest.raises(ValueError,match="stale"):
        nav.build(root,check=True)
    (root/"browse/colleague_notes.txt").write_text("do not delete")
    with pytest.raises(ValueError,match="unmanaged"):
        nav.build(root)
    assert (root/"browse/colleague_notes.txt").read_text()=="do not delete"


def test_symlink_destination_rejected(corpus,tmp_path):
    root,_=corpus;other=tmp_path/"private";other.mkdir();(root/"browse").symlink_to(other,target_is_directory=True)
    with pytest.raises(ValueError,match="symlink"):
        nav.build(root)
    assert list(other.iterdir())==[]


def test_metadata_is_not_executable(corpus):
    root,data=corpus
    data["files"][0]["title"]='<script>alert(1)</script> [bad](javascript:alert(2)) | name'
    data["files"][0]["source_url"]='javascript:alert(2)'
    save(corpus);pages=nav.render_navigation(root)
    assert "<script>" not in pages["files-01.md"]
    assert "[原始发布来源](javascript:" not in pages["files-01.md"]
    assert "来源链接未登记或格式待核" in pages["files-01.md"]
    assert "&#" in pages["files-01.md"] or "&lt;" in pages["files-01.md"]


def test_ui_preserves_word_partial_formula_and_failure_visibility():
    ui=(ROOT/"reference_library/web/index.html").read_text()
    assert "原文件名：" in ui and "原分类路径：" in ui
    assert "text_partial_image_formula_unextracted" in ui
    assert "不是“没有相关资料”" in ui
    assert "innerHTML" not in ui
    assert "127.0.0.1" not in ui  # No substitution of a deployment address.


def test_whole_catalog_when_available():
    root=ROOT/"reference_data"
    if not (root/"catalog.json").is_file():
        pytest.skip("Full repository corpus absent in this isolated synthetic workspace")
    before=(root/"catalog.json").read_bytes()
    pages=nav.render_navigation(root)
    manifest=json.loads(pages["manifest.json"])
    lib=ReferenceLibrary(root)
    assert manifest["file_records"]==len(lib.files)
    assert {r["file_id"] for r in manifest["targets"]}==set(lib.by_id)
    assert before==(root/"catalog.json").read_bytes()
    for r in lib.files:
        result=lib.search(r["file_id"])
        assert result["items"][0]["file_id"]==r["file_id"]
