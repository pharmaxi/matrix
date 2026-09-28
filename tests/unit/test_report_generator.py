"""
Unit tests for report_generator.py

Test coverage:
- Word document generation
- Markdown conversion
- Source packaging
- File handling
"""

import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
import zipfile
import json
import hashlib

from report_generator import (
    save_report,
    _markdown_to_doc,
    _parse_and_add_table,
    _add_bold_paragraph,
    _extract_first_url,
    _create_sources_zip,
    _write_readme,
)


class TestExtractFirstUrl:
    def test_source_url(self):
        data = {"source_url": "https://example.com"}
        assert _extract_first_url(data) == "https://example.com"
        
    def test_search_url(self):
        data = {"search_url": "https://search.example.com"}
        assert _extract_first_url(data) == "https://search.example.com"
        
    def test_articles_url(self):
        data = {
            "articles": [
                {"url": "https://pubmed.gov/12345"}
            ]
        }
        assert _extract_first_url(data) == "https://pubmed.gov/12345"
        
    def test_no_url(self):
        data = {"status": "success"}
        assert _extract_first_url(data) == ""

    def test_mixed_product_types_and_null_articles(self):
        assert _extract_first_url({"products": ["Product A", None], "articles": None}) == ""
        
    def test_invalid_url(self):
        data = {"url": "not-a-url"}
        assert _extract_first_url(data) == ""


class TestMarkdownToDoc:
    def test_final_table_preserves_empty_cells_and_escaped_pipes(self):
        from docx import Document
        doc = Document()
        _markdown_to_doc(doc, "|指标|FDA|PMDA|\n|---|---|---|\n|Cmax||12 ng/mL|\n|限定|A\\|B||")
        assert len(doc.tables) == 1
        assert [c.text for c in doc.tables[0].rows[1].cells] == ["Cmax", "", "12 ng/mL"]
        assert [c.text for c in doc.tables[0].rows[2].cells] == ["限定", "A|B", ""]

    def test_unstructured_pipe_and_code_are_not_dropped(self):
        from docx import Document
        doc = Document()
        _markdown_to_doc(doc, "|单行原文|\n```\n|code|value|\n```\n>保留首字")
        assert [p.text for p in doc.paragraphs] == ["|单行原文|", "|code|value|", "保留首字"]

    def test_surplus_table_cells_are_preserved(self):
        from docx import Document
        doc = Document()
        _markdown_to_doc(doc, "|参数|\n|---|\n|AUC|12|限定条件|")
        assert [c.text for c in doc.tables[0].rows[1].cells] == ["AUC", "12", "限定条件"]

    def test_horizontal_rule_separates_tables(self):
        from docx import Document
        doc = Document()
        _markdown_to_doc(doc, "|指标|\n|---|\n|AUC|\n---\n|指标|\n|---|\n|Cmax|")
        assert len(doc.tables) == 2

    def test_heading_conversion(self, tmp_path):
        from docx import Document
        doc = Document()
        
        markdown = "# Heading 1\n## Heading 2\n### Heading 3"
        _markdown_to_doc(doc, markdown)
        
        assert len(doc.paragraphs) >= 3
        
    def test_list_conversion(self, tmp_path):
        from docx import Document
        doc = Document()
        
        markdown = "- Item 1\n- Item 2\n- Item 3"
        _markdown_to_doc(doc, markdown)
        
        assert len(doc.paragraphs) >= 3
        
    def test_table_conversion(self, tmp_path):
        from docx import Document
        doc = Document()
        
        markdown = """
| Header 1 | Header 2 |
|----------|----------|
| Cell 1   | Cell 2   |
| Cell 3   | Cell 4   |
"""
        _markdown_to_doc(doc, markdown)
        
        tables = doc.tables
        assert len(tables) >= 1
        
    def test_bold_text(self, tmp_path):
        from docx import Document
        doc = Document()
        
        markdown = "This is **bold** text"
        _markdown_to_doc(doc, markdown)
        
        assert len(doc.paragraphs) >= 1


class TestParseAndAddTable:
    def test_simple_table(self, tmp_path):
        from docx import Document
        doc = Document()
        
        table_rows = [
            "| Name | Value |",
            "|------|-------|",
            "| Test | 123   |"
        ]
        
        _parse_and_add_table(doc, table_rows)
        
        assert len(doc.tables) == 1
        assert doc.tables[0].rows[0].cells[0].text == "Name"
        
    def test_empty_table(self, tmp_path):
        from docx import Document
        doc = Document()
        
        _parse_and_add_table(doc, [])
        
        assert len(doc.tables) == 0


class TestCreateSourcesZip:
    def test_complete_snapshot_aliases_and_no_invented_empty_sources(self, tmp_path):
        raw_data = {"fda": {"status": "success", "text": "完整" * 500}, "nmpa": {"status": "error"}, "new_source": [1, 2]}
        zip_path = tmp_path / "sources.zip"
        _create_sources_zip("test", raw_data, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            assert json.loads(zf.read("raw_data.json")) == raw_data
            assert json.loads(zf.read("fda_drugs.json")) == raw_data["fda"]
            assert "nmpa.json" in zf.namelist()
            assert "ema.json" not in zf.namelist()
            manifest = json.loads(zf.read("sources.json"))
            for item in manifest:
                if item.get("sha256"):
                    assert item["sha256"] == hashlib.sha256(zf.read(item["local_path"])).hexdigest()

    def test_pdf_basename_collisions_and_missing_files_are_explicit(self, tmp_path):
        paths = []
        for name in ("first", "second"):
            directory = tmp_path / name
            directory.mkdir()
            path = directory / "label.pdf"
            path.write_bytes(name.encode())
            paths.append(path)
        raw_data = {"fda_review": {"documents": [{"pdf_path": str(p)} for p in paths] + [{"pdf_path": str(tmp_path / "missing.pdf")} ]}}
        zip_path = tmp_path / "sources.zip"
        _create_sources_zip("test", raw_data, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            pdf_names = [n for n in zf.namelist() if n.endswith(".pdf")]
            assert len(pdf_names) == len(set(pdf_names)) == 2
            assert {zf.read(n) for n in pdf_names} == {b"first", b"second"}
            manifest = json.loads(zf.read("sources.json"))
            assert any(item.get("in_zip") is False and item.get("type") == "pdf" for item in manifest)

    def test_zip_creation(self, tmp_path):
        drug_name = "test_drug"
        raw_data = {
            "fda_drugs": {
                "status": "success",
                "brand_name": "TestDrug"
            },
            "ema": {
                "status": "success",
                "products": []
            }
        }
        
        zip_path = tmp_path / "sources.zip"
        _create_sources_zip(drug_name, raw_data, zip_path)
        
        assert zip_path.exists()
        
        with zipfile.ZipFile(zip_path, 'r') as zf:
            names = zf.namelist()
            assert "sources.json" in names
            
    def test_zip_with_pdfs(self, tmp_path):
        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 fake pdf content")
        
        drug_name = "test_drug"
        raw_data = {
            "ema": {
                "status": "success",
                "products": [
                    {
                        "pdf_path": str(pdf_path),
                        "pdf_url": "https://example.com/test.pdf",
                        "pdf_parsed": True
                    }
                ]
            }
        }
        
        zip_path = tmp_path / "sources.zip"
        _create_sources_zip(drug_name, raw_data, zip_path)
        
        with zipfile.ZipFile(zip_path, 'r') as zf:
            names = zf.namelist()
            pdf_files = [n for n in names if n.endswith('.pdf')]
            assert len(pdf_files) >= 1


class TestWriteReadme:
    def test_readme_creation(self, tmp_path):
        drug_name = "test_drug"
        raw_data = {}
        
        _write_readme(drug_name, raw_data, tmp_path)
        
        readme_path = tmp_path / "README.txt"
        assert readme_path.exists()
        
        content = readme_path.read_text(encoding="utf-8")
        assert "test_drug" in content
        assert "sources.zip" in content


class TestSaveReport:
    def test_drug_label_cannot_escape_output_directory(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            docx_path, _ = save_report("..\\outside\\report", "正文", {}, {})
        assert docx_path.parent.parent.resolve() == tmp_path.resolve()

    def test_missing_pdf_is_not_claimed_as_available(self, tmp_path):
        from report_generator import _get_pdf_status
        data = {"products": ["Drug A", {"pdf_path": str(tmp_path / "missing.pdf"), "pdf_parsed": True}]}
        assert _get_pdf_status(data) == "本地文件 0/1（内容待核对）"

    def test_empty_sources_and_full_markdown_snapshot(self, tmp_path):
        from docx import Document
        markdown = "# 报告\n" + "完整中文数据\n" * 8000
        with patch("config.OUTPUT_DIR", tmp_path):
            docx_path, _ = save_report("test", markdown, {}, {})
        assert docx_path.with_suffix(".md").read_text(encoding="utf-8") == markdown
        text = "\n".join(p.text for p in Document(docx_path).paragraphs)
        assert "质量评分" not in text
        assert "0/0" in text

    def test_provenance_hashes_entire_payload_and_does_not_invent_fetch_time(self, tmp_path):
        from docx import Document
        raw_data = {"fda_drugs": {"a": "x" * 300, "status": "success", "z": "tail"}}
        with patch("config.OUTPUT_DIR", tmp_path):
            docx_path, _ = save_report("test", "正文", raw_data, {})
        doc = Document(docx_path)
        provenance = next(t for t in doc.tables if t.rows[0].cells[2].text == "校验和(MD5)")
        expected = hashlib.md5(json.dumps(raw_data["fda_drugs"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        assert provenance.rows[1].cells[2].text == expected
        assert provenance.rows[1].cells[3].text == "未记录"

    def test_dual_reports_preserve_separate_full_markdown(self, tmp_path):
        from report_generator import save_dual_report
        with patch("config.OUTPUT_DIR", tmp_path):
            result = save_dual_report("test", "模板全部正文", "LLM全部正文", {}, {})
        assert result["template_docx"].with_suffix(".md").read_text(encoding="utf-8") == "模板全部正文"
        assert result["llm_docx"].with_suffix(".md").read_text(encoding="utf-8") == "LLM全部正文"

    def test_report_generation(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            drug_name = "test_drug"
            markdown_content = "# Test Report\n\nThis is a test."
            raw_data = {
                "fda_drugs": {"status": "success"},
                "ema": {"status": "not_found"}
            }
            parsed_data = {}
            
            docx_path, zip_path = save_report(
                drug_name, markdown_content, raw_data, parsed_data
            )
            
            assert docx_path.exists()
            assert zip_path.exists()
            assert docx_path.suffix == ".docx"
            assert zip_path.suffix == ".zip"
            
    def test_report_content(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            drug_name = "metformin"
            markdown_content = """
# Metformin BE Report

## Overview
Metformin is used for diabetes.

## PK Parameters
| Parameter | Value |
|-----------|-------|
| Cmax | 1500 ng/mL |
| t1/2 | 6 hours |
"""
            raw_data = {
                "fda_drugs": {
                    "status": "success",
                    "brand_name": "Glucophage"
                }
            }
            parsed_data = {}
            
            docx_path, zip_path = save_report(
                drug_name, markdown_content, raw_data, parsed_data
            )
            
            from docx import Document
            doc = Document(str(docx_path))
            
            text = "\n".join([p.text for p in doc.paragraphs])
            assert "Metformin" in text or "metformin" in text.lower()


class TestIntegration:
    @pytest.mark.integration
    def test_full_report_workflow(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            drug_name = "atorvastatin"
            markdown_content = """
# Atorvastatin BE Report

## 1. Overview
- Brand: Lipitor
- Generic: atorvastatin calcium
- Manufacturer: Pfizer

## 2. PK Parameters

| Parameter | FDA Label |
|-----------|-----------|
| Cmax | 27 ng/mL |
| t1/2 | 14 hours |

## 3. References
- FDA Label
- EMA SmPC
"""
            raw_data = {
                "fda_drugs": {
                    "status": "success",
                    "brand_name": "Lipitor",
                    "generic_name": "atorvastatin calcium",
                    "source_url": "https://api.fda.gov/drug/label"
                },
                "ema": {
                    "status": "success",
                    "products": []
                },
                "pubmed": {
                    "articles": []
                }
            }
            parsed_data = {}
            
            docx_path, zip_path = save_report(
                drug_name, markdown_content, raw_data, parsed_data
            )
            
            assert docx_path.exists()
            assert zip_path.exists()
            
            from docx import Document
            doc = Document(str(docx_path))
            assert len(doc.tables) >= 1


class TestGenerateReportUnified:
    def test_pdf_renderer_return_without_output_is_failure(self, tmp_path):
        from report_generator import generate_report
        with patch("config.OUTPUT_DIR", tmp_path), patch("report_renderer_html.HTMLReportRenderer.to_pdf", return_value=None):
            with pytest.raises(RuntimeError, match="未写出非空PDF"):
                generate_report("test", {}, {}, "正文", formats=["pdf"])

    def test_formats_share_directory_and_partial_failure_is_reported(self, tmp_path):
        from report_generator import generate_report
        with patch("config.OUTPUT_DIR", tmp_path), patch("report_renderer_html.HTMLReportRenderer.to_pdf", side_effect=RuntimeError("renderer unavailable")):
            result = generate_report("test", {}, {}, "报告正文", formats=["docx", "pdf"])
        assert result.docx_path.parent == result.output_dir == result.zip_path.parent
        assert result.pdf_path is None
        assert result.errors == {"pdf": "renderer unavailable"}

    def test_pdf_only_failure_is_not_success(self, tmp_path):
        from report_generator import generate_report
        with patch("config.OUTPUT_DIR", tmp_path), patch("report_renderer_html.HTMLReportRenderer.to_pdf", side_effect=RuntimeError("missing")):
            with pytest.raises(RuntimeError, match="PDF报告生成失败"):
                generate_report("test", {}, {}, "正文", formats=["pdf"])

    def test_pdf_only_keeps_sources_and_markdown(self, tmp_path):
        from report_generator import generate_report
        def write_fake_pdf(html, path):
            path.write_bytes(b"%PDF")
        with patch("config.OUTPUT_DIR", tmp_path), patch("report_renderer_html.HTMLReportRenderer.to_pdf", side_effect=write_fake_pdf):
            result = generate_report("test", {"new_source": [1]}, {}, "完整正文", formats=["pdf"])
        assert result.pdf_path.exists()
        assert result.zip_path.exists()
        assert (result.output_dir / "report.md").read_text(encoding="utf-8") == "完整正文"

    def test_generate_report_docx_only(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            result = generate_report(
                drug_name="test_drug",
                raw_data={"fda_drugs": {"status": "success"}},
                parsed_data={},
                markdown_content="# Test Report\n\n## 1. 执行摘要\n\nTest content.",
                formats=["docx"],
            )
            assert result.docx_path is not None
            assert result.docx_path.exists()

    def test_generate_report_with_pdf(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            result = generate_report(
                drug_name="test_drug",
                raw_data={"fda_drugs": {"status": "success"}},
                parsed_data={},
                markdown_content="# Test Report\n\n## 1. 执行摘要\n\nTest content.",
                formats=["docx", "pdf"],
            )
            assert result.docx_path is not None
            if result.pdf_path:
                assert result.pdf_path.exists()


class TestCitationScoring:
    def test_citation_coverage_high(self):
        from report_structure import SourceCitation
        from report_generator import calculate_citation_score
        citations = [
            SourceCitation(source_name="FDA Review", url="https://fda.gov", page=12, table_id="Table 2"),
            SourceCitation(source_name="EMA SmPC", url="https://ema.europa.eu", pdf_file="smpc.pdf", page=5),
            SourceCitation(source_name="PMDA IF", url="https://pmda.go.jp", page=8),
        ]
        score = calculate_citation_score(citations, total_data_points=5)
        assert score >= 50

    def test_citation_coverage_low(self):
        from report_structure import SourceCitation
        from report_generator import calculate_citation_score
        citations = [
            SourceCitation(source_name="FDA", url="https://fda.gov"),
        ]
        score = calculate_citation_score(citations, total_data_points=10)
        assert score < 50

    def test_no_citations(self):
        from report_generator import calculate_citation_score
        score = calculate_citation_score([], total_data_points=5)
        assert score == 0
