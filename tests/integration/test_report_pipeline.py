import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


class TestReportPipelineV5:
    @pytest.mark.integration
    def test_full_pipeline_docx_pdf(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            from report_structure import SourceCitation

            citations = [
                SourceCitation(source_name="FDA Review", url="https://fda.gov/review", page=12, table_id="Table 2.7.2"),
                SourceCitation(source_name="EMA SmPC", url="https://ema.europa.eu/smpc", pdf_file="smpc.pdf", page=5),
            ]

            result = generate_report(
                drug_name="atorvastatin",
                raw_data={
                    "fda_drugs": {"status": "success", "brand_name": "Lipitor"},
                    "ema": {"status": "success", "products": []},
                },
                parsed_data={},
                markdown_content="# Atorvastatin BE Report\n\n## 1. 执行摘要\n\n核心发现。\n\n## 4. 全球获批情况\n\nFDA已批准。",
                formats=["docx", "pdf"],
                citations=citations,
            )

            assert result.docx_path is not None
            assert result.docx_path.exists()
            if result.pdf_path:
                assert result.pdf_path.exists()
                assert result.pdf_path.stat().st_size > 0

    @pytest.mark.integration
    def test_mineru_fallback(self):
        from pdf_parser_router import PDFParserRouter

        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", side_effect=ConnectionError("MinerU down")):
            with patch.object(router, "_fallback_parse", return_value=MagicMock(status="success")):
                result = router.parse("/nonexistent.pdf", "fda_review")
                assert result.source != "mineru"
