"""Ordinary Word summarizes audit; same-run objects retain every original."""
import copy
import json
from pathlib import Path

from docx import Document
import pytest

import llm_integration as llm
import report_generator as report
import translation_quality as tq
from runtime_candidate_ledger import runtime_candidate_members


def large_source():
    source={f"paragraph_{index:04d}":f"Complete original narrative paragraph {index:04d} remains retained with final marker END_{index:04d}."
            for index in range(1000)}
    return {"SYNTHETIC_SOURCE":source,"reference_library":{"status":"success","source":"SYNTHETIC",
            "catalog_version":"SYNTHETIC","coverage":{"total_hits":0,"retrieved":0},
            "keyword_matches":[],"general_references":[],"unclosed_items":[]}}


@pytest.mark.asyncio
async def test_thousand_original_fields_do_not_expand_ordinary_markdown_or_word_and_package_is_complete(tmp_path,monkeypatch):
    raw=large_source();before=copy.deepcopy(raw)
    result=await llm.generate_dual_report("SYNTHETIC",raw,{},allow_llm=False)
    markdown=result["template_report"]
    assert len(markdown)<50_000 and "### 翻译片段 " not in markdown
    assert "中文翻译完整性与核验摘要" in markdown and "待译字段 1000" in markdown
    assert "专业语义复核：待完成" in markdown and "单独Word不包含这些附件" in markdown
    assert "translation_audit.json" in markdown and "runtime_candidate_bilingual.md" in markdown
    assert result["translation_audit"]["coverage"]["candidate_fields"]==1000
    audit_originals={field["original"] for field in result["translation_audit"]["fields"]}
    assert audit_originals==set(raw["SYNTHETIC_SOURCE"].values())
    candidate_raw={**raw,"reference_library":result["reference_library"]}
    members=runtime_candidate_members("SYNTHETIC",candidate_raw,{},result["translation_audit"],result["runtime_candidate_ledger"])
    assert json.loads(members["raw_data.json"])==raw
    assert json.loads(members["translation_audit.json"])==result["translation_audit"]
    bilingual=members["runtime_candidate_bilingual.md"].decode("utf-8")
    assert all(original in bilingual for original in raw["SYNTHETIC_SOURCE"].values())
    assert all(segment["original"] in bilingual for segment in result["translation_audit"]["segments"])
    monkeypatch.setattr(report.config,"OUTPUT_DIR",tmp_path)
    output,_=report.save_report("SYNTHETIC",markdown,raw,{}, {})
    word=Document(output)
    assert len(word._element.xpath(".//w:p"))<800
    assert "### 翻译片段 " not in "\n".join(p.text for p in word.paragraphs)
    assert raw==before


@pytest.mark.asyncio
async def test_full_formatter_and_controlled_evidence_keep_full_segment_originals():
    from tests.unit.test_reviewed_evidence_compiler import synthetic_dossier
    raw=large_source()
    result=await llm.generate_dual_report("SYNTHETIC",raw,{},allow_llm=False,
                                        reviewed_evidence_dossier=synthetic_dossier())
    audit=result["translation_audit"]
    full=tq.format_translation_audit_markdown(audit)
    assert full.count("### 翻译片段 ")==1000
    assert result["controlled_evidence_bridge"]["report"] is not None
    assert full in result["template_report"]
    assert all(original in full for original in raw["SYNTHETIC_SOURCE"].values())


@pytest.mark.asyncio
async def test_legacy_string_only_entry_keeps_full_audit_until_package_handoff_exists():
    raw={"FDA":{"medical_text":"An original paragraph with the final ending retained. END_SYNTHETIC."},
         "reference_library":{"status":"success","coverage":{"total_hits":0,"retrieved":0},
                              "keyword_matches":[],"general_references":[],"unclosed_items":[]}}
    markdown=await llm.generate_report("SYNTHETIC",raw,{},allow_llm=False)
    assert "### 翻译片段 " in markdown and raw["FDA"]["medical_text"] in markdown


@pytest.mark.asyncio
async def test_http_form_fields_are_original_metadata_while_medical_prose_is_translated():
    fields=[["nameWord","エンシトレルビル フマル酸"],["koumoku1Word","ensitrelvir"],["ListRows","100"]]
    raw={"PMDA":{"search_attempts":[{"form_fields":fields}],"medical_text":"Patients were not studied."}}
    original=copy.deepcopy(raw);requests=[]
    async def translate(request):
        requests.append(request)
        assert all(segment["text"]=="Patients were not studied." for segment in request["segments"])
        return {"segments":[{"id":segment["id"],"translation":"未研究患者。"} for segment in request["segments"]]}
    converted,_,audit=await tq.translate_payloads(raw,{},translate)
    assert requests and converted["PMDA"]["medical_text"]=="未研究患者。"
    assert converted["PMDA"]["search_attempts"][0]["form_fields"]==fields and raw==original
    assert all("form_fields" not in field["path"] for field in audit["fields"])
    assert audit["professional_review_status"]=="pending"
