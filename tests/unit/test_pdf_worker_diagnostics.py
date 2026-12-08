"""Real, offline child-process diagnostics; SYNTHETIC failures are not JP01 reproductions."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from parser import pdf_diagnostics, pdf_worker


PRIVATE = "SYNTHETIC_PRIVATE_SOURCE_AND_EXCEPTION_78213"


def _payload():
    return {"schema_version": pdf_worker.SCHEMA, "result": {
        "text": "SYNTHETIC complete retained source", "metadata": {"pages": 1},
        "tables": [], "errors": [], "partial": False, "success": True}}


def _child(monkeypatch, tmp_path, body):
    """Run only a new synthetic script. No repository PDF parser/import, no HTTP listener."""
    script = tmp_path / "synthetic_diagnostic_child.py"
    script.write_text(
        "import os, sys, json, time\nfrom pathlib import Path\n"
        "output=Path(sys.argv[1]); run=output.parent\n" + body,
        encoding="utf-8")

    def command(pdf, output, doc_type):
        return [sys.executable, "-I", "-X", "faulthandler", "-B", str(script), str(output)]

    monkeypatch.setattr(pdf_worker, "_worker_command", command)


def _parse(tmp_path, **kwargs):
    source = tmp_path / "synthetic.pdf"
    source.write_bytes(b"%PDF-1.4\nSYNTHETIC not parsed by child\n")
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        return pdf_worker.parse_pdf_file_isolated(
            source, "if", diagnostics_root=tmp_path / "private-runs", **kwargs)
    finally:
        assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def _retained(error):
    diagnostics = error.value.diagnostics
    directory = Path(diagnostics["diagnostic_directory"])
    manifest_bytes = (directory / "manifest.json").read_bytes()
    assert hashlib.sha256(manifest_bytes).hexdigest() == diagnostics["diagnostic_manifest_sha256"]
    return directory, json.loads(manifest_bytes)


@pytest.mark.parametrize("fatal_marker", [False, True])
def test_real_large_binary_stderr_retained_without_exception_prose(monkeypatch, tmp_path, fatal_marker):
    marker = b"Fatal Python error: SYNTHETIC marker only\n" if fatal_marker else b"SYNTHETIC child failure\n"
    stderr = b"begin\x00\xff" + b"x" * 65520 + marker + (PRIVATE.encode() + b"\n") * 4096 + b"last\x00\xfe"
    _child(monkeypatch, tmp_path,
           f"os.write(2, {stderr!r})\nraise SystemExit(19)\n")
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=10)
    directory, manifest = _retained(error)
    assert error.value.code == ("worker_fatal_exit" if fatal_marker else "worker_exit")
    assert PRIVATE not in str(error.value)
    assert PRIVATE not in json.dumps(error.value.diagnostics)
    assert (directory / "stderr.bin").read_bytes() == stderr
    assert error.value.diagnostics["stderr_bytes"] == len(stderr)
    assert error.value.diagnostics["stderr_sha256"] == hashlib.sha256(stderr).hexdigest()
    assert manifest["artifacts"]["stderr.bin"]["sha256"] == hashlib.sha256(stderr).hexdigest()


def test_actual_timeout_keeps_stderr_prefix_last_phase_and_input(monkeypatch, tmp_path):
    phase = {"stage": "SYNTHETIC.table.start", "page": 70, "table_count": 0}
    prefix = b"SYNTHETIC_TIMEOUT_PREFIX\x00\xff\n"
    _child(monkeypatch, tmp_path,
           f"(run/'phases.jsonl').write_text(json.dumps({phase!r})+'\\n',encoding='utf-8')\n"
           f"os.write(2,{prefix!r})\ntime.sleep(30)\n")
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=1)
    directory, manifest = _retained(error)
    assert error.value.code == "timeout"
    assert (directory / "stderr.bin").read_bytes() == prefix
    assert error.value.diagnostics["last_phase"] == phase
    assert manifest["summary"]["last_phase"]["page"] == 70
    assert manifest["summary"]["timeout"] is True


def test_nonzero_child_keeps_full_error_json_but_only_bounded_type_in_status(monkeypatch, tmp_path):
    payload = {"schema_version": pdf_worker.SCHEMA, "error": {
        "code": "parser_exception", "exception_type": "ValueError", "traceback": PRIVATE * 1000}}
    _child(monkeypatch, tmp_path,
           f"output.write_text(json.dumps({payload!r}),encoding='utf-8')\nraise SystemExit(2)\n")
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=10)
    directory, manifest = _retained(error)
    assert json.loads((directory / "result.json").read_text(encoding="utf-8")) == payload
    assert manifest["artifacts"]["result.json"]["bytes"] > 10000
    assert error.value.diagnostics["worker_error"] == {"code": "parser_exception", "exception_type": "ValueError"}
    assert manifest["summary"]["worker_error"] == error.value.diagnostics["worker_error"]
    assert PRIVATE not in str(error.value)
    assert PRIVATE not in json.dumps(error.value.diagnostics)


@pytest.mark.parametrize(("body", "code"), [
    ("output.write_text('not json',encoding='utf-8')\n", "invalid_result_json"),
    ("output.write_text('{}',encoding='utf-8')\n", "invalid_result_shape"),
    ("output.write_text('[]',encoding='utf-8')\n", "invalid_result_shape"),
    ("pass\n", "missing_or_oversized_result"),
])
def test_actual_bad_result_keeps_diagnostic_manifest(monkeypatch, tmp_path, body, code):
    _child(monkeypatch, tmp_path, "os.write(2,b'SYNTHETIC diagnostic prefix')\n" + body)
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=10)
    directory, manifest = _retained(error)
    assert error.value.code == code
    assert manifest["summary"]["returncode"] == 0
    assert (directory / "stderr.bin").read_bytes() == b"SYNTHETIC diagnostic prefix"


def test_new_worker_command_enables_faulthandler_and_bytecode_suppression(tmp_path):
    command = pdf_worker._worker_command(tmp_path / "source.pdf", tmp_path / "run/result.json", "if")
    assert command[0] == sys.executable
    assert command[command.index("-X") + 1] == "faulthandler"
    assert "-B" in command
    assert command[command.index("--diagnostics-dir") + 1] == str(tmp_path / "run")


def test_real_child_environment_filters_synthetic_secrets(monkeypatch, tmp_path):
    names = ["SYNTHETIC_API_KEY", "synthetic_access_token", "SYNTHETIC_SECRET", "SYNTHETIC_PASSWORD"]
    for name in names:
        monkeypatch.setenv(name, PRIVATE)
    monkeypatch.setenv("ENABLE_LLM", "true")
    monkeypatch.setenv("ENABLE_TRANSLATION", "true")
    expected = _payload()
    _child(monkeypatch, tmp_path,
           f"p={expected!r}\np['result']['metadata']['secrets']={{k:os.getenv(k) for k in {names!r}}}\n"
           "p['result']['metadata']['models']={k:os.getenv(k) for k in ['ENABLE_LLM','ENABLE_TRANSLATION','MINERU_API_KEY','PYTHON_DOTENV_DISABLED','PYTHONFAULTHANDLER']}\n"
           "output.write_text(json.dumps(p),encoding='utf-8')\n")
    result = _parse(tmp_path, timeout=10)
    assert result["metadata"]["secrets"] == {name: None for name in names}
    assert result["metadata"]["models"] == {"ENABLE_LLM": "false", "ENABLE_TRANSLATION": "false", "MINERU_API_KEY": "", "PYTHON_DOTENV_DISABLED": "1", "PYTHONFAULTHANDLER": "1"}
    assert PRIVATE not in json.dumps(result)


def test_journal_retains_numeric_zero_drops_source_prose_and_containers(tmp_path):
    journal = pdf_diagnostics.DiagnosticJournal(tmp_path)
    journal.record("SYNTHETIC.table", page=2, table_count=0, text_characters=0,
                   original=PRIVATE, traceback=PRIVATE, arbitrary={"source": PRIVATE}, method="synthetic")
    record = json.loads((tmp_path / "phases.jsonl").read_text(encoding="utf-8"))
    assert record["table_count"] == record["text_characters"] == 0
    assert record["page"] == 2
    assert PRIVATE not in json.dumps(record)


def test_actual_child_snapshot_has_own_resources_and_dll_fingerprints(monkeypatch, tmp_path):
    module = Path(pdf_diagnostics.__file__).resolve()
    body = ("import importlib.util\n"
            f"s=importlib.util.spec_from_file_location('synthetic_diag',{str(module)!r})\n"
            "d=importlib.util.module_from_spec(s); s.loader.exec_module(d)\n"
            "j=d.DiagnosticJournal(run); j.record('SYNTHETIC.start'); j.snapshot('startup')\n"
            f"output.write_text(json.dumps({_payload()!r}),encoding='utf-8')\n")
    _child(monkeypatch, tmp_path, body)
    result = _parse(tmp_path, timeout=20)
    directory = Path(result["process_isolation"]["diagnostic_directory"])
    snapshot = json.loads((directory / "startup_environment.json").read_text(encoding="utf-8"))
    assert snapshot["resources"]["pid"] != os.getpid()
    assert snapshot["executable"]["sha256"] == hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    assert "package_versions" in snapshot
    if sys.platform == "win32":
        assert snapshot["resources"]["working_set_bytes"] > 0
        assert snapshot["resources"]["peak_working_set_bytes"] >= snapshot["resources"]["working_set_bytes"]
        modules = snapshot["loaded_windows_modules"]
        assert modules and all("sha256" in item and "bytes" in item for item in modules)
        assert any(Path(item["path"]).name.lower().startswith("python") for item in modules)
    else:
        assert snapshot["loaded_windows_modules"] == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows resource-error diagnostic branch")
def test_windows_failed_resource_observation_is_explicit_not_silently_absent(monkeypatch):
    kernel = SimpleNamespace(GetCurrentProcess=lambda: 1)
    psapi = SimpleNamespace(GetProcessMemoryInfo=lambda *args: 0)
    monkeypatch.setattr(pdf_diagnostics.ctypes, "WinDLL", lambda name, **kwargs: kernel if name == "kernel32" else psapi)
    monkeypatch.setattr(pdf_diagnostics.ctypes, "get_last_error", lambda: 5)
    resources = pdf_diagnostics.process_resources()
    assert resources["resource_unavailable"] == "GetProcessMemoryInfo"
    assert resources["winerror"] == 5
    assert "working_set_bytes" not in resources


def test_pmda_http_failure_keeps_pdf_and_private_diagnostics_out_of_scientific_response(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sources import pmda

    source = tmp_path / "synthetic.pdf"
    original = b"%PDF-1.4\n" + b"SYNTHETIC SOURCE ONLY\n" * 100
    source.write_bytes(original)
    envelope = {"schema_version": pdf_worker.SCHEMA, "error": {
        "code": "parser_exception", "exception_type": "ValueError", "traceback": PRIVATE}}
    _child(monkeypatch, tmp_path,
           f"os.write(2,{PRIVATE.encode()!r})\n"
           f"output.write_text(json.dumps({envelope!r}),encoding='utf-8')\nraise SystemExit(2)\n")
    acquire = AsyncMock(return_value={"path": str(source), "size": len(original)})
    monkeypatch.setattr(pmda.pdf_parser, "ensure_pdf", acquire)
    monkeypatch.setattr(pmda, "parse_pdf_file_isolated", pdf_worker.parse_pdf_file_isolated)
    application = FastAPI()

    @application.get("/parse")
    async def parse():
        return await pmda._fetch_and_parse_if_pdf(
            "SYNTHETIC", "https://www.pmda.go.jp/PmdaSearch/synthetic",
            "https://www.info.pmda.go.jp/synthetic.pdf")

    @application.get("/health")
    def health():
        return {"status": "alive"}

    # ASGI in-process requests, never a listening port or external HTTP request.
    with TestClient(application) as client:
        assert client.get("/health").json() == {"status": "alive"}
        response = client.get("/parse")
        assert response.status_code == 200
        assert PRIVATE not in response.text
        result = response.json()
        assert result["pdf_download_status"] == "acquired"
        assert result["pdf_parse_status"] == "parse_failed"
        assert result["if_data"] == {}
        assert result["pk_parameters"] == ""
        assert result["pdf_process_isolation"]["worker_error"] == {"code": "parser_exception", "exception_type": "ValueError"}
        directory = Path(result["pdf_process_isolation"]["diagnostic_directory"])
        assert (directory / "stderr.bin").read_bytes() == PRIVATE.encode()
        assert json.loads((directory / "result.json").read_text(encoding="utf-8")) == envelope
        assert json.loads((directory / "manifest.json").read_text(encoding="utf-8"))["summary"]["worker_error"] == result["pdf_process_isolation"]["worker_error"]
        assert client.get("/health").json() == {"status": "alive"}
    acquire.assert_awaited_once()
    assert source.read_bytes() == original


def test_worker_import_failure_keeps_startup_snapshot_phase_and_private_error_json(monkeypatch, tmp_path):
    # Clone only the new worker/diagnostics into a self-built failing package.
    # The imported Matrix package is synthetic; no existing parser source changes.
    package = tmp_path / "synthetic-program/parser"
    package.mkdir(parents=True)
    worker = package / "pdf_worker.py"
    shutil.copyfile(pdf_worker.__file__, worker)
    shutil.copyfile(pdf_diagnostics.__file__, package / "pdf_diagnostics.py")
    (package / "__init__.py").write_text(f"raise ImportError({PRIVATE!r})\n", encoding="utf-8")

    def command(pdf, output, doc_type):
        return [sys.executable, "-I", "-X", "faulthandler", "-B", str(worker),
                "--pdf", str(pdf), "--output", str(output), "--doc-type", doc_type,
                "--diagnostics-dir", str(output.parent)]

    monkeypatch.setattr(pdf_worker, "_worker_command", command)
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=20)
    directory, manifest = _retained(error)
    assert error.value.code == "worker_exit"
    assert (directory / "startup_environment.json").is_file()
    envelope = json.loads((directory / "result.json").read_text(encoding="utf-8"))
    assert envelope["error"]["exception_type"] == "ImportError"
    assert PRIVATE in envelope["error"]["traceback"]
    assert PRIVATE not in str(error.value)
    assert PRIVATE not in json.dumps(error.value.diagnostics)
    assert error.value.diagnostics["last_phase"]["stage"] == "worker.exception"
    assert "startup_environment.json" in manifest["artifacts"]


@pytest.mark.skipif(sys.platform != "win32", reason="SYNTHETIC Windows-only native exception")
def test_synthetic_native_access_violation_is_retained_without_claiming_cpython_fatal(monkeypatch, tmp_path):
    # This deliberately faults ONLY our disposable synthetic child. Error mode
    # is per child, no WER registry/debbuger/service/application settings change.
    # It is not a JP01 parser failure or a claim about the cause of that failure.
    body = """import ctypes
from ctypes import wintypes
import faulthandler
faulthandler.enable(all_threads=True)
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.SetErrorMode.argtypes=[wintypes.UINT]
k.SetErrorMode(0x0001|0x0002|0x8000)
k.CreateThread.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p]
k.CreateThread.restype=wintypes.HANDLE
k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
(run/'phases.jsonl').write_text(json.dumps({'stage':'SYNTHETIC.native.before_fault'})+'\\n',encoding='utf-8')
os.write(2,b'SYNTHETIC ONLY: invalid-address native thread, not JP01\\n')
thread=k.CreateThread(None,0,ctypes.c_void_p(1),None,0,None)
if not thread: raise RuntimeError('Synthetic thread creation failed')
k.WaitForSingleObject(thread,5000)
raise SystemExit(23)
"""
    _child(monkeypatch, tmp_path, body)
    with pytest.raises(pdf_worker.PDFWorkerError) as error:
        _parse(tmp_path, timeout=15)
    directory, manifest = _retained(error)
    stderr = (directory / "stderr.bin").read_bytes()
    assert error.value.diagnostics["returncode"] & 0xFFFFFFFF == 0xC0000005
    assert error.value.diagnostics["windows_exit_hex"] == "0xC0000005"
    assert b"SYNTHETIC ONLY" in stderr
    assert b"access violation" in stderr.lower()
    assert error.value.diagnostics["fatal_interpreter_exit"] is (b"fatal python error" in stderr.lower())
    assert error.value.diagnostics["last_phase"]["stage"] == "SYNTHETIC.native.before_fault"
    assert manifest["artifacts"]["stderr.bin"]["bytes"] == len(stderr)
    assert "access violation" not in str(error.value).lower()
