"""Offline subprocess failures must retain acquired IF PDFs and the service."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from parser import pdf_worker
from sources import pmda


def _result(text="Complete synthetic IF text. " * 20):
    return {"text": text, "tables": [], "metadata": {"pages": 1, "method": "synthetic"},
            "errors": [], "partial": False, "success": True, "doc_type": "if"}


def _mock_child(monkeypatch, *, payload=None, returncode=0, stderr=b"", invalid=False):
    def run(argv, **kwargs):
        assert kwargs["stdout"] == subprocess.DEVNULL
        assert kwargs["env"]["ENABLE_LLM"] == "false"
        assert kwargs["env"]["MINERU_API_KEY"] == ""
        assert not kwargs["env"].get("OPENAI_API_KEY")
        out = Path(argv[argv.index("--output") + 1])
        if payload is not None:
            out.write_text("not-json" if invalid else json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return SimpleNamespace(returncode=returncode, stderr=stderr)
    monkeypatch.setattr(pdf_worker.subprocess, "run", run)


def test_success_preserves_complete_text_and_original_metadata(monkeypatch, tmp_path):
    parsed = _result("Original first. " + "Complete retained text. " * 500 + "Original last.")
    _mock_child(monkeypatch, payload={"schema_version": pdf_worker.SCHEMA, "result": parsed})
    actual = pdf_worker.parse_pdf_file_isolated(tmp_path / "downloaded.pdf", "if")
    for key, value in parsed.items():
        assert actual[key] == value
    assert actual["process_isolation"]["status"] == "completed"


@pytest.mark.parametrize(("returncode", "stderr", "code"), [
    (17, b"synthetic child exit", "worker_exit"),
    (134, b"Fatal Python error: _PyEval_EvalFrameDefault: Executing a cache", "worker_fatal_exit"),
])
def test_child_exit_and_fatal_are_bounded_failures(monkeypatch, tmp_path, returncode, stderr, code):
    _mock_child(monkeypatch, returncode=returncode, stderr=stderr)
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        pdf_worker.parse_pdf_file_isolated(tmp_path / "downloaded.pdf", "if")
    assert error.value.code == code
    assert error.value.diagnostics["returncode"] == returncode
    assert "Executing a cache" not in str(error.value)


def test_child_timeout_is_a_failure(monkeypatch, tmp_path):
    def run(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(pdf_worker.subprocess, "run", run)
    with pytest.raises(pdf_worker.PDFWorkerError, match="timeout"):
        pdf_worker.parse_pdf_file_isolated(tmp_path / "downloaded.pdf", "if", timeout=0.1)


@pytest.mark.parametrize("kind", ["invalid_json", "missing", "wrong_shape", "text_not_string"])
def test_invalid_child_json_and_shape_are_rejected(monkeypatch, tmp_path, kind):
    payload = {"schema_version": pdf_worker.SCHEMA, "result": _result()}
    if kind == "missing":
        payload = None
    elif kind == "wrong_shape":
        payload["result"] = {"text": "Unverified missing metadata"}
    elif kind == "text_not_string":
        payload["result"]["text"] = ["invalid"]
    _mock_child(monkeypatch, payload=payload, invalid=kind == "invalid_json")
    with pytest.raises(pdf_worker.PDFWorkerError):
        pdf_worker.parse_pdf_file_isolated(tmp_path / "downloaded.pdf", "if")


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["worker_fatal_exit", "worker_exit", "timeout", "invalid_result_json", "invalid_result_shape"])
async def test_pmda_parse_failure_retains_downloaded_pdf(monkeypatch, tmp_path, code):
    path = tmp_path / "already_downloaded.pdf"
    path.write_bytes(b"%PDF-1.7\n" + b"SYNTHETIC" * 200)
    original = path.read_bytes()
    monkeypatch.setattr(pmda.pdf_parser, "ensure_pdf", AsyncMock(return_value={"path": str(path), "size": path.stat().st_size}))
    def fail(*a, **k):
        raise pdf_worker.PDFWorkerError(code, {"returncode": 17})
    monkeypatch.setattr(pmda, "parse_pdf_file_isolated", fail)
    result = await pmda._fetch_and_parse_if_pdf("SYNTHETIC", "https://www.pmda.go.jp/PmdaSearch/detail", 
                                                "https://www.info.pmda.go.jp/synthetic.pdf")
    assert result["pdf_path"] == str(path)
    assert result["pdf_url"] == "https://www.info.pmda.go.jp/synthetic.pdf"
    assert result["pdf_download_status"] == "acquired"
    assert result["pdf_parse_status"] == "parse_failed"
    assert result["pdf_parsed"] is False
    assert result["if_data"] == {}
    assert result["pdf_process_isolation"]["code"] == code
    assert path.read_bytes() == original


@pytest.mark.asyncio
async def test_pmda_success_keeps_complete_text_and_metadata(monkeypatch, tmp_path):
    path = tmp_path / "already_downloaded.pdf"
    path.write_bytes(b"%PDF-1.7\n" + b"SYNTHETIC" * 200)
    parsed = _result("Complete IF original. " * 500 + "Final paragraph retained.")
    parsed["process_isolation"] = {"status": "completed"}
    monkeypatch.setattr(pmda.pdf_parser, "ensure_pdf", AsyncMock(return_value={"path": str(path), "size": path.stat().st_size}))
    monkeypatch.setattr(pmda, "parse_pdf_file_isolated", lambda *a, **k: parsed)
    result = await pmda._fetch_and_parse_if_pdf("SYNTHETIC", "https://www.pmda.go.jp/PmdaSearch/detail", 
                                                "https://www.info.pmda.go.jp/synthetic.pdf")
    assert result["if_text"] == parsed["text"]
    assert result["pdf_parse_metadata"] == parsed["metadata"]
    assert result["pdf_download_status"] == "acquired"
    assert result["pdf_parse_status"] == "parsed"
    # A recorded table-strategy error remains visible even when the original
    # parser reports partial=False; it is not proof of complete table coverage.
    parsed["errors"] = [{"page": 70, "strategy": "table_settings", "error": "synthetic table failure"}]
    parsed["partial"] = False
    result = await pmda._fetch_and_parse_if_pdf("SYNTHETIC", "https://www.pmda.go.jp/PmdaSearch/detail",
                                                "https://www.info.pmda.go.jp/synthetic.pdf")
    assert result["pdf_parse_status"] == "partial"
    assert result["pdf_parse_errors"] == parsed["errors"]
    assert result["if_text"] == parsed["text"]


def _synthetic_pdf(text: str) -> bytes:
    stream = f"BT /F1 10 Tf 10 100 Td ({text}) Tj ET".encode("ascii")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 2000 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"]
    body = b"%PDF-1.4\n"; offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(body)); body += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(body)
    body += b"xref\n0 6\n0000000000 65535 f \n"
    body += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    body += f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return body


def test_actual_child_parses_a_synthetic_pdf_without_source_modification(tmp_path):
    text = "Complete synthetic original text begins. " + "Retained words " * 10 + "The final words."
    path = tmp_path / "synthetic.pdf"
    body = _synthetic_pdf(text); path.write_bytes(body)
    result = pdf_worker.parse_pdf_file_isolated(path, "if", timeout=20)
    assert result["text"].strip() == text
    assert result["metadata"]["pages"] == 1
    assert path.read_bytes() == body


@pytest.mark.asyncio
async def test_http_parent_remains_responsive_after_real_child_exit(monkeypatch, tmp_path):
    from fastapi import FastAPI
    application = FastAPI()
    monkeypatch.setattr(pdf_worker, "_worker_command", lambda *a: [sys.executable, "-c",
        "import sys; sys.stderr.write('Fatal Python error: synthetic isolated child exit\\n'); sys.exit(17)"])
    @application.get("/parse")
    def parse():
        try:
            pdf_worker.parse_pdf_file_isolated(tmp_path / "synthetic.pdf", "if", timeout=20)
        except pdf_worker.PDFWorkerError as error:
            return {"status": "parse_failed", "code": error.code}
        return {"status": "unexpected"}
    @application.get("/health")
    def health():
        return {"status": "alive"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://offline.test") as client:
        assert (await client.get("/health")).json() == {"status": "alive"}
        assert (await client.get("/parse")).json() == {"status": "parse_failed", "code": "worker_fatal_exit"}
        assert (await client.get("/health")).json() == {"status": "alive"}
