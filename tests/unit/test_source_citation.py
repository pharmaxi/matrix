import pytest
from report_structure import SourceCitation


class TestSourceCitation:
    def test_basic_citation(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://www.accessdata.fda.gov/drugsatfda_docs/nda/2026/",
        )
        assert cit.source_name == "FDA Review"
        assert cit.url.startswith("https://")
        assert cit.pdf_file is None
        assert cit.page is None
        assert cit.confidence == "medium"

    def test_full_citation(self):
        cit = SourceCitation(
            source_name="FDA NDA 020198 Clinical Pharmacology Review",
            url="https://www.accessdata.fda.gov/drugsatfda_docs/nda/",
            pdf_file="clinpharmr.pdf",
            page=12,
            table_id="Table 2.7.2",
            figure_id=None,
            paragraph="Section 2.7.2.1",
            confidence="high",
        )
        assert cit.pdf_file == "clinpharmr.pdf"
        assert cit.page == 12
        assert cit.table_id == "Table 2.7.2"
        assert cit.confidence == "high"

    def test_to_markdown_basic(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://example.com",
        )
        md = cit.to_markdown()
        assert "FDA Review" in md
        assert "https://example.com" in md

    def test_to_markdown_full(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://example.com",
            pdf_file="review.pdf",
            page=12,
            table_id="Table 2.7.2",
        )
        md = cit.to_markdown()
        assert "review.pdf" in md
        assert "第12页" in md
        assert "Table 2.7.2" in md

    def test_to_markdown_no_url(self):
        cit = SourceCitation(
            source_name="Internal Data",
            url="",
        )
        md = cit.to_markdown()
        assert "Internal Data" in md
        assert "🔗" not in md

    def test_confidence_validation(self):
        cit = SourceCitation(source_name="Test", url="", confidence="low")
        assert cit.confidence == "low"
        cit2 = SourceCitation(source_name="Test", url="", confidence="high")
        assert cit2.confidence == "high"

    def test_to_dict(self):
        cit = SourceCitation(
            source_name="EMA SmPC",
            url="https://ema.europa.eu/doc",
            pdf_file="smpc.pdf",
            page=5,
        )
        d = cit.to_dict()
        assert d["source_name"] == "EMA SmPC"
        assert d["page"] == 5
        assert d["pdf_file"] == "smpc.pdf"
