"""Ordinary report output checks; synthetic data, no clinical/Office approval."""
from copy import deepcopy
import json
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn
import pytest

import report_generator as reports


@pytest.mark.parametrize("dual", [False, True])
def test_partial_retrieval_is_consistent_in_word_and_original_zip(tmp_path, monkeypatch, dual):
    monkeypatch.setattr(reports.config, "OUTPUT_DIR", tmp_path)
    raw = {"pubmed": {"status": "success", "coverage": {"retrieved": 2, "total_hits": 10},
                      "raw_text": "Synthetic original, not clinical evidence."},
           "health_canada": {"status": "error", "error": "synthetic failure"}}
    before = deepcopy(raw)
    if dual:
        result = reports.save_dual_report("SYNTHETIC", "# 合成检查\n未完成全文。", "", raw, {})
        path, package = result["template_docx"], result["zip_path"]
    else:
        path, package = reports.save_report("SYNTHETIC", "# 合成检查\n未完成全文。", raw, {})
    doc = Document(path)
    source_row = doc.tables[0].rows[1].cells
    assert "partial" in source_row[1].text and "部分获取" in source_row[1].text
    assert "✅" not in source_row[1].text
    provenance = doc.tables[1].rows[1].cells
    assert provenance[1].text == "partial"
    assert "不得视为查全" in provenance[4].text
    assert "获取状态：partial；原始status：success" in "\n".join(p.text for p in doc.paragraphs)
    with ZipFile(package) as z:
        assert json.loads(z.read("raw_data.json")) == raw
    assert raw == before


def test_word_uses_shared_font_authority_and_preserves_scientific_text(tmp_path, monkeypatch):
    monkeypatch.setattr(reports.config, "OUTPUT_DIR", tmp_path)
    body = ("# 合成版式检查\n"
            "**PK参数** C<sub>max</sub> 10 ng/mL；10 mg；单位 mL，2<sup>2</sup>；未评价。[1]\n"
            "- [原文](https://example.test/source)；完整所选段。\n"
            "| 参数 | 值 |\n|---|---|\n| C<sub>max</sub> | 10 ng/mL |")
    path, _ = reports.save_report("SYNTHETIC", body, {}, {})
    with ZipFile(path) as z:
        xml = z.read("word/document.xml").decode()
        rels = z.read("word/_rels/document.xml.rels").decode()
        styles = z.read("word/styles.xml").decode()
        assert 'w:eastAsia="宋体"' in styles
        assert 'w:ascii="Times New Roman"' in styles
        assert 'w:val="subscript"' in xml and 'w:val="superscript"' in xml
        assert '<w:i/>' in xml and 'https://example.test/source' in rels
        assert 'w:val="0000FF"' in xml
        assert '<sub>' not in xml and '&lt;sub&gt;' not in xml
        assert 'PAGE' in z.read("word/footer1.xml").decode()
    doc = Document(path)
    paragraph = next(p for p in doc.paragraphs if "PK参数" in p.text)
    assert paragraph.text == "PK参数 Cmax 10 ng/mL；10 mg；单位 mL，22；未评价。[1]"
    assert any(r.text == "mg" and r.italic for r in paragraph.runs)
    assert any(r.text == "max" and r.font.subscript for r in paragraph.runs)


@pytest.mark.parametrize("url", ["https://user:secret@example.test/source", "https://[invalid/source"])
def test_unsafe_or_invalid_markdown_links_remain_text(url):
    doc = Document(); reports._set_document_styles(doc)
    p = doc.add_paragraph()
    literal = "[测试](" + url + ")"
    reports._inline(p, literal)
    assert p.text == literal
    assert not p._p.findall(qn("w:hyperlink"))
