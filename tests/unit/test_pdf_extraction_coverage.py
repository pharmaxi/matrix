"""Offline extraction failures must not invent values or hide coverage gaps."""
from types import SimpleNamespace

import pytest

from parser import pdf_parser as parser


class Page:
    def __init__(self, text="Original short page", *, images=None, tables=None,
                 text_error=None, table_error=None, fallback_error=None):
        self.text = text
        self.images = [] if images is None else images
        self.tables = [] if tables is None else tables
        self.text_error = text_error
        self.table_error = table_error
        self.fallback_error = fallback_error

    def extract_text(self):
        if self.text_error:
            raise self.text_error
        return self.text

    def extract_tables(self, **kwargs):
        error = self.table_error if kwargs else self.fallback_error
        if error:
            raise error
        return self.tables


class PDF:
    def __init__(self, pages):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    monkeypatch.setattr(parser, "MINERU_AVAILABLE", False)
    parser.set_progress_callback(None)
    yield
    parser.set_progress_callback(None)


def fake_pdfplumber(monkeypatch, pages):
    import pdfplumber
    monkeypatch.setattr(pdfplumber, "open", lambda *a, **kw: PDF(pages))
    monkeypatch.setattr(parser, "PDFPLUMBER_AVAILABLE", True)


def test_header_comparison_reads_both_headers_and_rejects_blank_and_substring():
    assert parser._headers_match(["Parameter", "Unit"], [" parameter ", "UNIT"])
    assert not parser._headers_match(["AUC", "Cmax"], ["Tmax", "Half life"])
    assert not parser._headers_match(["", ""], ["", ""])
    assert not parser._headers_match(["AUC"], ["AUC0-t"])


def test_none_cells_never_inherit_doses_or_pk_values_and_row_boundaries_survive():
    raw = [["Dose", "AUC"], ["10 mg", "123"], [None, None], [None, "0"], ["2 mg", None]]
    assert parser._clean_table_data(raw) == [
        ["Dose", "AUC"], ["10 mg", "123"], ["", ""], ["", "0"], ["2 mg", ""]]
    assert raw[2] == [None, None]


def test_table_normalization_keeps_numeric_zero():
    assert parser._normalize_mineru_table([["Count"], [0], [None]])["rows"] == [["0"], [""]]


@pytest.mark.parametrize("pages", [(1, 1), (1, 2), (1, 3)])
def test_same_headers_do_not_prove_same_or_adjacent_page_continuation(pages):
    first = [["PK", "Value"], ["AUC", "10"]]
    second = [["PK", "Value"], ["Cmax", "20"]]
    result = parser._merge_cross_page_tables([
        {"page": pages[0], "table_index": 1, "data": first},
        {"page": pages[1], "table_index": 2, "data": second}])
    assert len(result) == 2
    assert result[0]["rows"] == [["AUC", "10"]]
    assert result[1]["rows"] == [["Cmax", "20"]]
    assert [table["page"] for table in result] == list(pages)
    assert not any(table["cross_page_merged"] for table in result)


def test_legacy_unbound_tables_are_also_kept_independent():
    tables = [[["PK"], ["10"]], [["PK"], ["20"]]]
    assert len(parser._merge_cross_page_tables(tables)) == 2


def test_pdfplumber_keeps_page_text_raw_cells_and_table_coordinates(monkeypatch):
    raw = [[" Dose ", "Value"], ["10 mg", "123"], [None, None], ["2 mg", None]]
    fake_pdfplumber(monkeypatch, [Page("First original", tables=[raw, raw]), Page("Second original", tables=[raw])])
    result = parser._pdfplumber_extract(b"SYNTHETIC", "if")
    assert result["text"] == "First original\nSecond original"
    assert [page["text"] for page in result["pages"]] == ["First original", "Second original"]
    assert [(table["page"], table["table_index"]) for table in result["tables"]] == [(1, 1), (1, 2), (2, 1)]
    assert result["tables"][0]["raw_data"] == raw
    assert result["tables"][0]["rows"][-1] == ["2 mg", ""]
    assert result["coverage"]["pages_total"] == result["coverage"]["pages_observed"] == 2
    assert result["coverage"]["document_content_complete"] is False
    assert result["coverage"]["semantic_review"] == "not_performed"


@pytest.mark.parametrize("text,images,text_state,image_state", [
    (None, [{}], "empty", "unreviewed"),
    ("", [], "empty", "none_detected"),
    ("Native text with a figure", [{}], "extracted", "unreviewed"),
])
def test_image_empty_and_mixed_pages_are_partial(monkeypatch, text, images, text_state, image_state):
    fake_pdfplumber(monkeypatch, [Page(text, images=images)])
    result = parser._pdfplumber_extract(b"SYNTHETIC", "if")
    coverage = result["pages"][0]["coverage"]
    assert result["partial"] is True
    assert coverage["text_status"] == text_state
    assert coverage["image_status"] == image_state
    assert result["coverage"]["ocr_performed"] is False
    assert result["coverage"]["native_content_complete"] is False


def test_unknown_image_inventory_is_not_implicitly_image_free(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page(images=object())])
    result = parser._pdfplumber_extract(b"SYNTHETIC", "if")
    assert result["partial"]
    assert result["coverage"]["image_unreviewed_pages"] == 1
    assert result["errors"][0]["strategy"] == "image_inventory"


def test_successful_table_fallback_does_not_erase_primary_failure(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page(table_error=ValueError("primary table failure"),
                                      tables=[[["Parameter"], ["Original value"]]])])
    result = parser._pdfplumber_extract(b"SYNTHETIC", "if")
    assert result["partial"] is True
    assert result["tables"][0]["rows"] == [["Original value"]]
    state = result["coverage"]["pages"][0]
    assert state["table_status"] == "fallback_extracted"
    assert [attempt["status"] for attempt in state["table_attempts"]] == ["failed", "completed"]
    assert result["errors"][0]["page"] == 1
    assert "primary table failure" in result["errors"][0]["error"]
    assert result["coverage"]["table_failure_pages"] == 1


def test_both_table_failures_and_text_failure_remain_page_bound(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page("Original first page"), Page(text_error=RuntimeError("text failed"),
        table_error=ValueError("primary failed"), fallback_error=TypeError("fallback failed"))])
    result = parser._pdfplumber_extract(b"SYNTHETIC", "if")
    assert result["text"] == "Original first page\n"
    assert result["coverage"]["failed_text_pages"] == 1
    assert result["coverage"]["table_failure_pages"] == 1
    assert all(error["page"] == 2 for error in result["errors"])
    assert {error["strategy"] for error in result["errors"]} == {"text", "table_settings", "fallback"}


def test_short_native_text_is_not_discarded_by_length_threshold(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page("Short")])
    monkeypatch.setattr(parser, "_pypdf_extract", lambda *a: pytest.fail("unnecessary fallback"))
    result = parser.parse_pdf_bytes(b"SYNTHETIC", "if")
    assert result["text"] == "Short"
    assert result["metadata"]["method"] == "pdfplumber"
    assert result["success"] is True
    assert result["coverage"]["document_content_complete"] is False


def test_long_text_and_image_never_become_complete_by_length(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page("Original native words " * 1000, images=[{}])])
    result = parser.parse_pdf_bytes(b"SYNTHETIC", "if")
    assert result["partial"] is True
    assert result["success"] is False
    assert result["coverage"]["image_unreviewed_pages"] == 1
    assert result["attempts"][0]["result"]["text"] == result["text"]


def test_pypdf_is_explicitly_text_only_with_empty_and_failed_pages(monkeypatch):
    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", lambda *a: SimpleNamespace(pages=[
        Page("Original text"), Page(None), Page(text_error=ValueError("page three failure"))]))
    result = parser._pypdf_extract(b"SYNTHETIC", "if")
    assert result["text"] == "Original text\n\n"
    assert result["partial"] is True
    assert result["coverage"]["empty_text_pages"] == 1
    assert result["coverage"]["failed_text_pages"] == 1
    assert result["coverage"]["table_status"] == "not_supported"
    assert result["coverage"]["image_review_status"] == "not_performed"
    assert result["errors"][0]["page"] == 3


def test_pypdf_fallback_keeps_prior_original_page_and_failure(monkeypatch):
    import pypdf
    fake_pdfplumber(monkeypatch, [Page(None, table_error=ValueError("original failure"))])
    monkeypatch.setattr(parser, "PYPDF_AVAILABLE", True)
    monkeypatch.setattr(pypdf, "PdfReader", lambda *a: SimpleNamespace(pages=[Page("Fallback original retained " * 30)]))
    result = parser.parse_pdf_bytes(b"SYNTHETIC", "if")
    assert result["metadata"]["method"] == "pypdf"
    assert result["partial"] is True and result["success"] is False
    assert result["attempts"][0]["result"]["pages"][0]["text"] == ""
    assert result["attempts"][1]["result"]["text"] == result["text"]
    assert any(error.get("method") == "pdfplumber" and error.get("page") == 1 for error in result["errors"])
    assert result["coverage"]["attempted_methods"] == ["pdfplumber", "pypdf"]
    assert result["coverage"]["failed_strategies"]


def test_missing_text_fallback_retains_prior_detected_tables(monkeypatch):
    import pypdf
    raw = [["Original heading"], ["Original table cell"]]
    fake_pdfplumber(monkeypatch, [Page(None, tables=[raw])])
    monkeypatch.setattr(parser, "PYPDF_AVAILABLE", True)
    monkeypatch.setattr(pypdf, "PdfReader", lambda *a: SimpleNamespace(pages=[Page("Recovered native text")]))
    result = parser.parse_pdf_bytes(b"SYNTHETIC", "if")
    assert result["text"] == "Recovered native text"
    assert result["attempts"][0]["result"]["tables"][0]["raw_data"] == raw
    assert result["partial"] is True and result["success"] is False


def test_regex_last_resort_retains_all_attempts_and_does_not_become_success(monkeypatch):
    import pypdf
    fake_pdfplumber(monkeypatch, [Page(None)])
    monkeypatch.setattr(parser, "PYPDF_AVAILABLE", True)
    monkeypatch.setattr(pypdf, "PdfReader", lambda *a: SimpleNamespace(pages=[Page(None)]))
    result = parser.parse_pdf_bytes(b"%PDF-1.4\n(Original literal words retained)\nstream\nnot-zlib\nendstream", "if")
    assert result["text"] == "Original literal words retained"
    assert result["metadata"]["method"] == "regex_binary"
    assert result["partial"] is True and result["success"] is False
    assert [attempt["method"] for attempt in result["attempts"]] == ["pdfplumber", "pypdf", "regex_binary"]
    assert result["stream_attempts"][0]["status"] == "decode_failed"
    assert result["coverage"]["pages_observed"] == 0


def test_all_empty_strategies_preserve_known_page_inventory(monkeypatch):
    import pypdf
    fake_pdfplumber(monkeypatch, [Page(None, images=[{}])])
    monkeypatch.setattr(parser, "PYPDF_AVAILABLE", True)
    monkeypatch.setattr(pypdf, "PdfReader", lambda *a: SimpleNamespace(pages=[Page(None)]))
    result = parser.parse_pdf_bytes(b"%PDF-1.4\n", "if")
    assert result["success"] is False and result["partial"] is True
    assert len(result["attempts"]) == 3
    assert result["coverage"]["pages_total"] == 1
    assert result["coverage"]["image_unreviewed_pages"] == 1


def test_progress_has_page_stages_and_counts_without_source_text(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page("PRIVATE ORIGINAL")])
    events = []
    parser.set_progress_callback(lambda stage, **details: events.append((stage, details)))
    result = parser.parse_pdf_bytes(b"SYNTHETIC", "if")
    stages = [stage for stage, details in events]
    for stage in ("parser.start", "parser.attempt.start", "page.text.start", "page.text.end",
                  "page.tables.start", "page.tables.end", "parser.attempt.end", "parser.end"):
        assert stage in stages
    assert all("PRIVATE" not in str(event) for event in events)
    assert all(details["page"] == 1 for stage, details in events if stage.startswith("page."))
    assert result["text"] == "PRIVATE ORIGINAL"


def test_throwing_progress_callback_cannot_change_extraction(monkeypatch):
    fake_pdfplumber(monkeypatch, [Page("Original")])
    def broken_callback(*a, **kw):
        raise RuntimeError("diagnostic write failed")
    parser.set_progress_callback(broken_callback)
    assert parser.parse_pdf_bytes(b"SYNTHETIC")["text"] == "Original"
