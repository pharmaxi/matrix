"""Synthetic safety/compatibility cases, never clinical approval fixtures."""
import copy
import hashlib
import io
import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

from reference_library.catalog import ReferenceLibrary
from reference_library.extraction_candidates import SCHEMA, sha, source_root_sha256, validate_bundle
from reference_library.fulltext import build_index, search_pages


def archive(parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return out.getvalue()


def workbook():
    return archive({
        "xl/workbook.xml": '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Hidden" sheetId="1" state="hidden" r:id="rId1"/></sheets><definedNames><definedName name="SYNTHETIC">Hidden!A1</definedName></definedNames></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>SYNTHETIC cell 15.0%</t></is></c><c r="B1"><f>A1*2</f><v>0</v></c></row></sheetData></worksheet>',
    })


def process(method="native_ooxml"):
    return dict(tool="SYNTHETIC parser", tool_version="test", ocr_performed=method.startswith("raw_ocr"),
                ai_visual_transcription=method == "ai_visual_transcription", visual_review="ai_visual_checked" if method == "raw_ocr_visual_corrected" else "not_performed")


def unit(uid, loc, text="SYNTHETIC candidate 15.0%"):
    return dict(unit_id=uid, location=loc, text=text, text_sha256=sha(text),
                translation_status="pending", review_status="candidate", human_approved=False)


@pytest.fixture
def candidates(tmp_path):
    root = tmp_path / "original"
    (root / "files").mkdir(parents=True)
    import pypdfium2 as pdfium
    with pdfium.PdfDocument.new() as pdf:
        p = pdf.new_page(100, 100)
        p.close()
        pdfpath = tmp_path / "synthetic.pdf"
        pdf.save(str(pdfpath))
    word = archive({"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>SYNTHETIC Word</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>SYNTHETIC table</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>'})
    sourcebytes = {"P": ("pdf", pdfpath.read_bytes()), "W": ("docx", word), "X": ("xlsx", workbook()),
                   "Z": ("zip", archive({"inside.xlsx": workbook()})), "D": ("doc", b"SYNTHETIC legacy DOC fixture")}
    rows = []
    for fid, (fmt, payload) in sourcebytes.items():
        digest = sha(payload)
        asset = "files/" + digest + "." + fmt
        (root / asset).write_bytes(payload)
        rows.append(dict(file_id=fid, sha256=digest, bytes=len(payload), asset_path=asset, format=fmt,
                         title="SYNTHETIC " + fid, source_title="SYNTHETIC", file_version="test", file_status="candidate",
                         keywords=[], topics=[], is_default=False, source_url="https://example.test/" + fid))
    (root / "catalog.json").write_text(json.dumps(dict(schema_version=1, catalog_version="SYNTHETIC", files=rows, sources=[])), encoding="utf-8")
    library = ReferenceLibrary(root)
    (root / "extracted").mkdir()
    side = dict(schema_version=1, file_id="D", source_sha256=library.by_id["D"]["sha256"], ocr_used=False,
                project_applicability_verified=False, status="text_partial_image_formula_unextracted", method="SYNTHETIC-v1",
                units=[dict(location="Word合成表1/行1/格1", text="SYNTHETIC old Word")])
    sidepath = root / "extracted/D.json"
    sidepath.write_text(json.dumps(side), encoding="utf-8")
    locs = {"P": dict(kind="physical_pdf_page", page=1),
            "W": dict(kind="word_block", block_kind="table_cell_paragraph", part="word/document.xml", xml_path="/document[1]/body[1]/tbl[1]/tr[1]/tc[1]/p[1]", table=1, row=1, cell=1, paragraph=1),
            "X": dict(kind="excel_cell", sheet="Hidden", cell="A1"),
            "Z": dict(kind="zip_member", member="inside.xlsx", inner_location=dict(kind="excel_cell", sheet="Hidden", cell="B1")),
            "D": dict(kind="legacy_word_sidecar", location=side["units"][0]["location"], sidecar_sha256=sha(sidepath.read_bytes()), derived_pdf_page=3, derived_pdf_sha256="1"*64)}
    methods = dict(P="ai_visual_transcription", W="native_ooxml", X="native_xlsx_xml", Z="native_xlsx_xml", D="ai_visual_transcription")
    docs = []
    for fid, loc in locs.items():
        docs.append(dict(file_id=fid, source_sha256=library.by_id[fid]["sha256"], format=library.by_id[fid]["format"],
                         method=methods[fid], process=process(methods[fid]), scope=[loc],
                         coverage=dict(requested=1, extracted=1, unextracted=0, limitations=["SYNTHETIC limited candidate only"]),
                         units=[unit(fid+"1", loc)]))
    docs[0]["units"][0]["translation"] = dict(state="provided_candidate", text="合成候选15.0%", sha256=sha("合成候选15.0%"), review_status="pending")
    bundle = dict(schema_version=SCHEMA, bundle_id="SYNTHETIC", created_at="2026-10-05", status="candidate",
                  source_root_sha256=source_root_sha256(library), catalog_sha256=library.fingerprint,
                  catalog_text_sha256=library.text_fingerprint, documents=docs)
    bundlepath = tmp_path / "candidates.json"
    def write(value=bundle):
        bundlepath.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return bundlepath
    write()
    return library, bundle, bundlepath, write


def test_explicit_mixed_view_preserves_locations_translation_and_original_defaults(candidates, tmp_path, monkeypatch):
    lib, data, bundle, _ = candidates
    before = {p.relative_to(lib.root): sha(p.read_bytes()) for p in lib.root.rglob("*") if p.is_file()}
    index = tmp_path / "candidate.sqlite"
    built = build_index(lib, index, extraction_bundle=bundle)
    assert built["coverage"]["documents"] == 5 and built["coverage"]["requested_locations"] == 5
    assert search_pages(lib, index, "SYNTHETIC")["status"] == "explicit_candidate_bundle_required"
    hit = search_pages(lib, index, "15.0%", extraction_bundle=bundle)
    assert hit["total_hits"] == 5 and hit["scope"] == "explicit_candidate_extracted_text"
    byid = {i["file_id"]: i for i in hit["items"]}
    assert byid["P"]["pdf_page"] == 1 and byid["P"]["translation"]["state"] == "provided_candidate"
    assert byid["D"]["pdf_page"] is None and "#page=" not in byid["D"]["download_href"]
    assert byid["D"]["location"]["derived_pdf_page"] == 3
    assert byid["Z"]["location"]["inner_location"]["cell"] == "B1"
    assert all(not i["human_approved"] and not i["project_applicability_verified"] for i in hit["items"])
    assert search_pages(lib, index, "150%", extraction_bundle=bundle)["status"] == "not_found"
    assert search_pages(lib, index, "15.0%", limit=2, offset=2, extraction_bundle=bundle)["has_more"]
    assert before == {p.relative_to(lib.root): sha(p.read_bytes()) for p in lib.root.rglob("*") if p.is_file()}
    monkeypatch.setattr("reference_library.fulltext.extract_pdf_pages", lambda _: [(1, "SYNTHETIC original PDF")])
    old = tmp_path / "old.sqlite"
    result = build_index(lib, old)
    assert result["unsupported_formats"] == 3
    assert search_pages(lib, old, "old Word")["items"][0]["extraction_method"] == "SYNTHETIC-v1"
    assert search_pages(lib, old, "15.0%")["status"] == "not_found"


@pytest.mark.parametrize("mutation", [
    "duplicate_file", "duplicate_unit", "unregistered", "wrong_source", "wrong_format", "missing_locator",
    "pdf_overrun", "wrong_word_cell", "word_anchor_disagrees", "word_path_traversal", "excel_wrong_sheet",
    "excel_outside", "zip_traversal", "zip_absent", "legacy_wrong_locator", "text_hash", "translation_hash",
    "false_human", "false_review", "unknown_method", "fake_ocr", "untrusted_local_file", "coverage_overrun",
    "unrequested_page", "ocr_silent_correction", "metadata_authority", "empty_limitations",
])
def test_reject_bad_bindings_bounds_and_approval_claims(candidates, mutation):
    lib, original, _, write = candidates
    data = copy.deepcopy(original)
    d, u = data["documents"][0], data["documents"][0]["units"][0]
    if mutation == "duplicate_file": data["documents"].append(copy.deepcopy(d))
    elif mutation == "duplicate_unit": data["documents"][1]["units"][0]["unit_id"] = u["unit_id"]
    elif mutation == "unregistered": d["file_id"] = "UNKNOWN"
    elif mutation == "wrong_source": d["source_sha256"] = data["documents"][1]["source_sha256"]
    elif mutation == "wrong_format": d["format"] = "docx"
    elif mutation == "missing_locator": u.pop("location")
    elif mutation == "pdf_overrun": u["location"]["page"] = 2
    elif mutation == "wrong_word_cell": data["documents"][1]["units"][0]["location"]["xml_path"] = "/document[1]/body[1]/tbl[1]/tr[1]/tc[2]/p[1]"
    elif mutation == "word_anchor_disagrees": data["documents"][1]["units"][0]["location"]["cell"] = 2
    elif mutation == "word_path_traversal": data["documents"][1]["units"][0]["location"]["part"] = "../secret.xml"
    elif mutation == "excel_wrong_sheet": data["documents"][2]["units"][0]["location"]["sheet"] = "ABSENT"
    elif mutation == "excel_outside": data["documents"][2]["units"][0]["location"]["cell"] = "XFE1"
    elif mutation == "zip_traversal": data["documents"][3]["units"][0]["location"]["member"] = "../secret.xlsx"
    elif mutation == "zip_absent": data["documents"][3]["units"][0]["location"]["member"] = "absent.xlsx"
    elif mutation == "legacy_wrong_locator": data["documents"][4]["units"][0]["location"]["location"] = "原DOC物理第3页"
    elif mutation == "text_hash": u["text"] += "changed"
    elif mutation == "translation_hash": u["translation"]["text"] += "改"
    elif mutation == "false_human": u["human_approved"] = True
    elif mutation == "false_review": u["review_status"] = "professionally_reviewed"
    elif mutation == "unknown_method": d["method"] = "invented"
    elif mutation == "fake_ocr": d["process"]["ocr_performed"] = True
    elif mutation == "untrusted_local_file": d["local_file"] = "/sensitive.txt"
    elif mutation == "coverage_overrun": d["coverage"]["extracted"] = 2
    elif mutation == "unrequested_page": d["scope"][0]["label"] = "whole page"; u["location"]["page"] = 999
    elif mutation == "ocr_silent_correction":
        d["method"] = "raw_ocr"; d["process"] = process("raw_ocr"); u.update(raw_text="SYNTHETIC raw", raw_text_sha256=sha("SYNTHETIC raw"))
    elif mutation == "metadata_authority": u["structural_metadata"] = {"human_approved": True}
    elif mutation == "empty_limitations": d["coverage"]["limitations"] = []
    with pytest.raises((ValueError, KeyError)):
        validate_bundle(lib, write(data))


@pytest.mark.parametrize("changed", ["manifest", "catalog", "source", "sidecar"])
def test_candidate_index_goes_stale_for_changed_input_not_only_cached_catalog(candidates, tmp_path, changed):
    lib, data, bundle, write = candidates
    index = tmp_path / "candidate.sqlite"
    build_index(lib, index, extraction_bundle=bundle)
    if changed == "manifest":
        data["documents"][0]["units"][0]["text"] = "SYNTHETIC changed candidate"
        data["documents"][0]["units"][0]["text_sha256"] = sha("SYNTHETIC changed candidate")
        write()
    elif changed == "catalog": lib.catalog_path.write_bytes(lib.catalog_path.read_bytes()+b"\n")
    elif changed == "source": lib.file_path("W").write_bytes(b"changed source")
    else:
        p = lib.root / "extracted/D.json"; p.write_bytes(p.read_bytes()+b"\n")
    assert search_pages(lib, index, "SYNTHETIC", extraction_bundle=bundle)["status"] == "stale_index"


def test_ocr_raw_visual_correction_and_output_safety(candidates, tmp_path):
    lib, data, bundle, write = candidates
    d, u = data["documents"][0], data["documents"][0]["units"][0]
    d.update(method="raw_ocr_visual_corrected", process=process("raw_ocr_visual_corrected"))
    raw = "SYNTHETIC l5.0%"
    u.update(raw_text=raw, raw_text_sha256=sha(raw), image_sha256="2"*64,
             corrections=[dict(before_text_sha256=sha(raw), after_text_sha256=u["text_sha256"], reason="SYNTHETIC OCR glyph correction")])
    write()
    db = tmp_path / "candidate.sqlite"
    build_index(lib, db, extraction_bundle=bundle)
    r = search_pages(lib, db, "15.0%", extraction_bundle=bundle)
    assert next(i for i in r["items"] if i["file_id"] == "P")["unit_provenance"]["raw_text"] == raw
    with pytest.raises(ValueError, match="new output"):
        build_index(lib, db, extraction_bundle=bundle)
    with pytest.raises(ValueError, match="outside original"):
        build_index(lib, lib.root / "unsafe.sqlite", extraction_bundle=bundle)
    u["corrections"][0]["after_text_sha256"] = "0"*64
    with pytest.raises(ValueError, match="binding"):
        validate_bundle(lib, write())


def test_cli_demands_explicit_bundle_and_output(candidates, tmp_path, monkeypatch):
    lib, _, bundle, _ = candidates
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(lib.root))
    from reference_library.__main__ import main
    monkeypatch.setattr(sys, "argv", ["reference_library", "index", "--extraction-bundle", str(bundle)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    monkeypatch.setattr(sys, "argv", ["reference_library", "search", "SYNTHETIC", "--extraction-bundle", str(bundle)])
    with pytest.raises(SystemExit): main()


def test_changed_sqlite_rows_are_stale_even_if_binding_meta_is_unchanged(candidates, tmp_path):
    lib, _, bundle, _ = candidates
    dbpath = tmp_path / "candidate.sqlite"
    build_index(lib, dbpath, extraction_bundle=bundle)
    with sqlite3.connect(dbpath) as db:
        db.execute("UPDATE candidates SET text='SYNTHETIC invented',normalized='syntheticinvented' WHERE unit_id='P1'")
    assert search_pages(lib, dbpath, "invented", extraction_bundle=bundle)["status"] == "stale_index"


@pytest.mark.parametrize("changed", ["manifest_sha256", "coverage", "not_sqlite"])
def test_changed_index_meta_and_corrupt_database_cannot_publish_candidates(candidates, tmp_path, changed):
    lib, _, bundle, _ = candidates
    dbpath = tmp_path / "candidate.sqlite"
    build_index(lib, dbpath, extraction_bundle=bundle)
    if changed == "not_sqlite":
        dbpath.write_bytes(b"SYNTHETIC not a SQLite database")
    else:
        with sqlite3.connect(dbpath) as db:
            db.execute("UPDATE meta SET value=? WHERE key=?", ("0"*64 if changed == "manifest_sha256" else '{}', changed))
    assert search_pages(lib, dbpath, "SYNTHETIC", extraction_bundle=bundle)["status"] == "stale_index"


def test_zip_member_listing_stays_metadata_and_cannot_claim_inner_text(candidates, tmp_path):
    lib, data, bundle, write = candidates
    doc = data["documents"][3]
    doc.update(method="zip_member_listing", process=process("zip_member_listing"))
    with pytest.raises(ValueError, match="listing"):
        validate_bundle(lib, write())
    loc = dict(kind="zip_member", member="inside.xlsx")
    doc["scope"] = [loc]
    doc["units"] = [unit("Z-name-only", loc, "inside.xlsx")]
    write()
    dbpath = tmp_path / "listing.sqlite"
    build_index(lib, dbpath, extraction_bundle=bundle)
    hit = search_pages(lib, dbpath, "inside.xlsx", extraction_bundle=bundle)["items"][0]
    assert hit["document_state"] == "metadata_only"
    assert hit["candidate_text_status"] == "candidate" and not hit["human_approved"]


def test_candidate_chinese_translation_search_keeps_original_and_single_unit_counts(candidates, tmp_path):
    lib, data, bundle, write = candidates
    unit0 = data["documents"][0]["units"][0]
    chinese = "知情同意与外推 合成候选15.0%"
    unit0["translation"] = dict(state="provided_candidate", text=chinese, sha256=sha(chinese), review_status="pending")
    write()
    dbpath = tmp_path / "bilingual.sqlite"
    build_index(lib, dbpath, extraction_bundle=bundle)
    zh = search_pages(lib, dbpath, "知情同意 外推", extraction_bundle=bundle)
    assert zh["total_hits"] == 1
    hit = zh["items"][0]
    assert hit["matched_text_kind"] == "candidate_translation"
    assert hit["original_excerpt"] == hit["excerpt"] == unit0["text"]
    assert hit["candidate_translation_excerpt"] == chinese
    assert hit["translation_status"] == hit["translation"]["review_status"] == "pending"
    mixed = search_pages(lib, dbpath, "15.0%", extraction_bundle=bundle)
    assert mixed["total_hits"] == 5  # P matches both languages, still one row.
    assert next(i for i in mixed["items"] if i["file_id"] == "P")["matched_text_kind"] == "original_and_candidate_translation"
    assert all(i["matched_text_kind"] == "original" and i["candidate_translation_excerpt"] is None for i in mixed["items"] if i["file_id"] != "P")
    assert search_pages(lib, dbpath, "SYNTHETIC 外推", extraction_bundle=bundle)["total_hits"] == 0
    unit0["translation"].update(text=chinese + "变更", sha256=sha(chinese + "变更"))
    assert search_pages(lib, dbpath, "外推", extraction_bundle=write())["status"] == "stale_index"


def test_translation_column_drift_is_rejected_even_with_original_rows_unchanged(candidates, tmp_path):
    lib, _, bundle, _ = candidates
    dbpath = tmp_path / "bilingual.sqlite"
    build_index(lib, dbpath, extraction_bundle=bundle)
    with sqlite3.connect(dbpath) as db:
        db.execute("UPDATE candidates SET candidate_translation='虚构中译',translation_normalized='虚构中译' WHERE unit_id='P1'")
    assert search_pages(lib, dbpath, "虚构", extraction_bundle=bundle)["status"] == "stale_index"
