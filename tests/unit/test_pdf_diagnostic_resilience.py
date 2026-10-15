"""Diagnostic I/O failures must not erase a valid extraction."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest
from parser import pdf_parser, pdf_worker


@pytest.mark.parametrize("failure", ["bootstrap", "startup", "parser_import", "complete", "record", "initial_journal"])
def test_diagnostic_failures_do_not_override_valid_result(monkeypatch, tmp_path, failure):
    source = tmp_path / "synthetic.pdf"
    source.write_bytes(b"%PDF-1.4 SYNTHETIC not actually parsed")
    output = tmp_path / "result.json"
    parsed = {"text": "SYNTHETIC valid retained extraction", "tables": [], "metadata": {"pages": 1},
              "partial": False, "success": True, "errors": []}

    class Journal:
        def __init__(self, directory): pass
        def record(self, stage, **fields):
            if failure == "record": raise OSError("SYNTHETIC private diagnostic failure")
        def snapshot(self, stage):
            if stage == failure: raise OSError("SYNTHETIC private diagnostic failure")
    class Loader:
        def exec_module(self, module):
            if failure == "bootstrap": raise OSError("SYNTHETIC bootstrap failure")
            module.DiagnosticJournal = Journal

    spec = SimpleNamespace(loader=Loader())
    original_spec = importlib.util.spec_from_file_location
    original_module = importlib.util.module_from_spec
    monkeypatch.setattr(importlib.util, "spec_from_file_location",
                        lambda name, path: spec if name == "_matrix_pdf_diagnostics" else original_spec(name, path))
    monkeypatch.setattr(importlib.util, "module_from_spec",
                        lambda value: SimpleNamespace() if value is spec else original_module(value))
    monkeypatch.setattr(sys, "argv", ["worker", "--pdf", str(source), "--output", str(output),
                                      "--diagnostics-dir", str(tmp_path)])
    monkeypatch.setattr(pdf_parser, "parse_pdf_file", lambda *a, **k: parsed.copy())
    monkeypatch.setattr(pdf_parser, "set_progress_callback", lambda callback: None)
    monkeypatch.setattr(pdf_parser, "MINERU_AVAILABLE", False)
    monkeypatch.setattr(pdf_parser, "MINERU_API_KEY", "")
    if failure == "initial_journal":
        original_write = Path.write_text
        def deny_journal(path, *args, **kwargs):
            if path.name == "phases.jsonl":
                raise PermissionError("SYNTHETIC initial journal denied")
            return original_write(path, *args, **kwargs)
        monkeypatch.setattr(Path, "write_text", deny_journal)
    assert pdf_worker._main() == 0
    assert json.loads(output.read_text(encoding="utf-8"))["result"] == parsed
    errors = json.loads((tmp_path / "diagnostic_errors.json").read_text(encoding="utf-8"))
    assert errors and all("exception_type" in error for error in errors)
    assert "private diagnostic failure" not in json.dumps(errors)


def test_manifest_write_failure_remains_an_explicit_diagnostic_limit(monkeypatch, tmp_path):
    (tmp_path / "stderr.bin").write_bytes(b"")
    original = Path.write_text
    def write(path, *args, **kwargs):
        if path.name == "manifest.json": raise PermissionError("SYNTHETIC manifest denied")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", write)
    diagnostics = pdf_worker._retained_context(tmp_path, 1, returncode=17)
    assert diagnostics["diagnostic_status"] == "incomplete"
    assert diagnostics["diagnostic_manifest_sha256"] is None
    assert diagnostics["diagnostic_errors"][-1]["operation"] == "write_manifest"


def test_fingerprint_failure_does_not_replace_process_failure(monkeypatch, tmp_path):
    (tmp_path / "stderr.bin").write_bytes(b"SYNTHETIC child failure")
    original = pdf_worker._fingerprint
    def fingerprint(path):
        if path.name == "stderr.bin": raise PermissionError("SYNTHETIC fingerprint denied")
        return original(path)
    monkeypatch.setattr(pdf_worker, "_fingerprint", fingerprint)
    diagnostics = pdf_worker._retained_context(tmp_path, 1, returncode=17)
    assert diagnostics["returncode"] == 17
    assert diagnostics["diagnostic_status"] == "incomplete"
    assert diagnostics["diagnostic_errors"][0]["operation"] == "fingerprint"
    assert diagnostics["stderr_sha256"] is None
    assert diagnostics["stderr_bytes"] == len(b"SYNTHETIC child failure")


def test_missing_stderr_is_unknown_not_an_empty_retained_stream(tmp_path):
    diagnostics = pdf_worker._retained_context(tmp_path, 1, returncode=17)
    assert diagnostics["stderr_bytes"] is None
    assert diagnostics["stderr_sha256"] is None
    assert diagnostics["fatal_interpreter_exit"] is None
    assert diagnostics["diagnostic_status"] == "incomplete"


def test_restricted_report_renders_actual_coverage_counts_and_correct_title():
    from pdf_report_policy import assess_pdf_report_policy, render_pdf_restricted_report
    from report_generator import _document_title
    raw = {"pmda": {"pdf_parse_status": "partial", "pdf_parse_coverage": {
        "schema_version": "matrix-pdf-extraction-coverage/v1", "pages_total": 161, "pages_observed": 161,
        "text_pages": 161, "image_unreviewed_pages": 33, "detected_table_fragments": 155,
        "empty_text_pages": 0, "failed_text_pages": 0, "table_failure_pages": 0}}}
    markdown = render_pdf_restricted_report("SYNTHETIC", assess_pdf_report_policy(raw))
    assert "总页数 161" in markdown and "含未核对图像 33 页" in markdown and "检测表格片段 155" in markdown
    assert _document_title(markdown) == "PDF资料原件与候选核对清单"
    assert _document_title("# Ordinary report", "（规则模板）") == "仿制药生物等效性情报报告（规则模板）"


@pytest.mark.parametrize("new_page", [False, True])
def test_inventory_appendix_may_flow_while_ordinary_default_stays_new_page(new_page):
    from docx import Document
    from report_generator import _add_raw_data_appendix
    document = Document()
    _add_raw_data_appendix(document, {"pmda": {"status": "partial"}}, {}, new_page=new_page)
    heading = next(p for p in document.paragraphs if p.text.startswith("附录"))
    assert heading.paragraph_format.page_break_before is new_page


def test_restricted_appendix_does_not_reintroduce_medical_fields():
    from docx import Document
    from report_generator import _add_raw_data_appendix
    raw = {"pmda": {"status": "partial", "pk_parameters": "SYNTHETIC_UNREVIEWED_PK_VALUE",
                    "if_text": "SYNTHETIC_COMPLETE_ORIGINAL_TEXT"}}
    document = Document()
    _add_raw_data_appendix(document, raw, {}, new_page=False)
    text = "\n".join(p.text for p in document.paragraphs)
    assert "SYNTHETIC_UNREVIEWED_PK_VALUE" not in text
    assert "SYNTHETIC_COMPLETE_ORIGINAL_TEXT" not in text
    assert "source_extractions/" in text and "raw_data.json" in text
    assert raw["pmda"]["if_text"] == "SYNTHETIC_COMPLETE_ORIGINAL_TEXT"

