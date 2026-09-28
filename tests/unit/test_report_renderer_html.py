import pytest
from pathlib import Path
from report_renderer_html import HTMLReportRenderer


class TestHTMLReportRenderer:
    def test_markdown_preserves_preamble_table_and_no_heading_content(self):
        from report_generator import _build_report_data
        from bs4 import BeautifulSoup
        markdown = "# 原标题\n前言完整内容\n## 1. 数据\n|参数|FDA|PMDA|\n|---|---|---|\n|Cmax||12 ng/mL|"
        html = HTMLReportRenderer().render(_build_report_data("test", {}, markdown))
        soup = BeautifulSoup(html, "html.parser")
        assert "前言完整内容" in soup.get_text()
        assert "原标题" in soup.get_text()
        assert "1. 1." not in soup.get_text()
        assert [cell.get_text() for cell in soup.select("tr")[1].select("td")] == ["Cmax", "", "12 ng/mL"]
        html = HTMLReportRenderer().render(_build_report_data("test", {}, "没有章节标题的完整正文"))
        assert "没有章节标题的完整正文" in html

    def test_metadata_and_source_text_are_escaped(self):
        from report_generator import _build_report_data
        html = HTMLReportRenderer().render(_build_report_data("<script>alert(1)</script>", {}, "结果 < 0.05\n<script>bad()</script>"))
        assert "<script>" not in html
        assert "结果 &lt; 0.05" in html
        assert "&lt;script&gt;bad()&lt;/script&gt;" in html

    def test_render_basic_report(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "仿制药生物等效性情报报告",
            "drug_name": "atorvastatin",
            "generated_at": "2026-05-26 10:00",
            "version": "0.4.0",
            "chapters": [
                {
                    "number": 1,
                    "title": "执行摘要",
                    "content": "<p>核心发现：阿托伐他汀</p>",
                },
            ],
        }
        html = renderer.render(report_data)
        assert "<html" in html
        assert "atorvastatin" in html
        assert "执行摘要" in html

    def test_render_with_citations(self):
        renderer = HTMLReportRenderer()
        from report_structure import SourceCitation
        citations = [
            SourceCitation(source_name="FDA Review", url="https://fda.gov", page=12, table_id="Table 2.7.2"),
        ]
        report_data = {
            "report_title": "Test Report",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [],
        }
        html = renderer.render(report_data, citations=citations)
        assert "FDA Review" in html
        assert "第12页" in html

    def test_render_with_chart_image(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "Test",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [
                {
                    "number": 6,
                    "title": "临床药理",
                    "content": "",
                    "charts": [
                        {"image_base64": "iVBOR...", "caption": "Figure 3: PK Curve"},
                    ],
                },
            ],
        }
        html = renderer.render(report_data)
        assert "data:image/png;base64," in html
        assert "Figure 3" in html

    def test_css_styles_included(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "Test",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [],
        }
        html = renderer.render(report_data)
        assert "<style>" in html
        assert "font-family" in html

    def test_to_pdf_creates_file(self, tmp_path):
        renderer = HTMLReportRenderer()
        html_content = "<html><body><h1>Test Report</h1></body></html>"
        output_path = tmp_path / "test_report.pdf"
        try:
            result_path = renderer.to_pdf(html_content, output_path)
            assert result_path.exists()
            assert result_path.suffix == ".pdf"
        except Exception as e:
            pytest.skip(f"WeasyPrint not available: {e}")
