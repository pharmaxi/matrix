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
        
    def test_invalid_url(self):
        data = {"url": "not-a-url"}
        assert _extract_first_url(data) == ""


class TestMarkdownToDoc:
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
