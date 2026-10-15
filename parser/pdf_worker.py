"""Isolated local PDF extraction with retained, private crash diagnostics.

No models, registry changes, debugger attachment or uploads. A process exit is
never evidence of full document/table/image extraction or medical approval.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone

SCHEMA = "matrix-pdf-worker/v1"
DEFAULT_TIMEOUT_SECONDS = 90
MAX_RESULT_BYTES = 50 * 1024 * 1024


class PDFWorkerError(RuntimeError):
    def __init__(self, code: str, diagnostics: dict | None = None):
        self.code = code
        self.diagnostics = diagnostics or {}
        super().__init__(f"PDF isolated parser failed: {code}")


def _safe_environment() -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        upper = key.upper()
        if any(token in upper for token in ("API_KEY", "SECRET", "TOKEN", "PASSWORD")):
            env.pop(key, None)
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONINSPECT"):
        env.pop(key, None)
    env.update(PYTHONUTF8="1", PYTHONFAULTHANDLER="1", PYTHON_DOTENV_DISABLED="1",
               ENABLE_LLM="false", ENABLE_TRANSLATION="false", MINERU_API_KEY="",
               MINERU_AVAILABLE="false", ALERT_ENABLED="false", ALERT_EMAIL_ENABLED="false",
               ALERT_DINGTALK_ENABLED="false", ALERT_FEISHU_ENABLED="false", REDIS_URL="")
    return env


def _worker_command(pdf_path: Path, output_path: Path, doc_type: str) -> list[str]:
    return [sys.executable, "-I", "-X", "faulthandler", "-B", str(Path(__file__).resolve()),
            "--pdf", str(pdf_path), "--output", str(output_path), "--doc-type", doc_type,
            "--diagnostics-dir", str(output_path.parent)]


def _validate_result(payload: dict) -> dict:
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA:
        raise PDFWorkerError("invalid_result_shape")
    result = payload.get("result")
    if (not isinstance(result, dict) or not isinstance(result.get("text"), str)
            or not isinstance(result.get("metadata"), dict) or not isinstance(result.get("tables"), list)
            or not isinstance(result.get("errors"), list) or type(result.get("partial")) is not bool
            or type(result.get("success")) is not bool):
        raise PDFWorkerError("invalid_result_shape")
    return result


def _fingerprint(path: Path) -> dict:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}


def _retained_context(directory: Path, elapsed: float, **fields) -> dict:
    """Persist diagnostics; raw stderr/child error prose stays in this directory."""
    artifacts = {}
    diagnostic_errors = []
    try:
        paths = sorted(directory.iterdir())
    except OSError as exc:
        paths = []
        diagnostic_errors.append({"operation": "list_artifacts", "exception_type": type(exc).__name__})
    for path in paths:
        try:
            if path.is_file() and not path.is_symlink() and path.name != "manifest.json":
                artifacts[path.name] = _fingerprint(path)
        except OSError as exc:
            diagnostic_errors.append({"operation": "fingerprint", "artifact": path.name,
                                      "exception_type": type(exc).__name__})
    stderr_path = directory / "stderr.bin"
    stderr_info = artifacts.get("stderr.bin")
    if stderr_info is None:
        try:
            stderr_info = {"bytes": stderr_path.stat().st_size, "sha256": None}
        except OSError:
            stderr_info = {"bytes": None, "sha256": None}
        diagnostic_errors.append({"operation": "stderr_fingerprint_unavailable"})
    # Detect only explicit CPython fatal messages, not an arbitrary Windows
    # access violation: its exception code does not attribute a Python module.
    fatal = False
    try:
        if stderr_path.exists():
            with stderr_path.open("rb") as stream:
                overlap = b""
                for chunk in iter(lambda: stream.read(65536), b""):
                    joined = overlap + chunk.lower()
                    fatal = fatal or b"fatal python error" in joined
                    overlap = joined[-32:]
        else:
            fatal = None
    except OSError as exc:
        fatal = None
        diagnostic_errors.append({"operation": "read_stderr", "exception_type": type(exc).__name__})
    last_phase = None
    journal = directory / "phases.jsonl"
    try:
        # Journal is controlled stage/count metadata, never PDF source text.
        with journal.open("r", encoding="utf-8") as stream:
            for line in stream:
                try:
                    candidate = json.loads(line)
                    if isinstance(candidate, dict) and isinstance(candidate.get("stage"), str):
                        last_phase = candidate
                except (ValueError, UnicodeError):
                    pass
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError) as exc:
        diagnostic_errors.append({"operation": "read_phases", "exception_type": type(exc).__name__})
    try:
        child_errors = json.loads((directory / "diagnostic_errors.json").read_text(encoding="utf-8"))
        if isinstance(child_errors, list):
            diagnostic_errors.extend(child_errors)
    except FileNotFoundError:
        pass
    except (ValueError, OSError, UnicodeError) as exc:
        diagnostic_errors.append({"operation": "read_diagnostic_errors", "exception_type": type(exc).__name__})
    result = {"run_id": directory.name, "diagnostic_directory": str(directory),
              "elapsed_seconds": round(elapsed, 6), "stderr_bytes": stderr_info["bytes"],
              "stderr_sha256": stderr_info["sha256"], "fatal_interpreter_exit": fatal,
              "last_phase": last_phase, "diagnostic_errors": diagnostic_errors,
              "diagnostic_status": "incomplete" if diagnostic_errors else "retained", **fields}
    code = result.get("returncode")
    if isinstance(code, int) and sys.platform == "win32":
        result["windows_exit_hex"] = f"0x{code & 0xffffffff:08X}"
    manifest = {"schema": "matrix-pdf-diagnostics/v1", "summary": result, "artifacts": artifacts,
                "scope": "Local private diagnostics, not source semantic/medical completeness. No environment secrets."}
    path = directory / "manifest.json"
    try:
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        result["diagnostic_manifest_sha256"] = _fingerprint(path)["sha256"]
    except OSError as exc:
        result["diagnostic_status"] = "incomplete"
        result["diagnostic_manifest_sha256"] = None
        diagnostic_errors.append({"operation": "write_manifest", "exception_type": type(exc).__name__})
    return result


def parse_pdf_file_isolated(pdf_path: str | Path, doc_type: str = "", *,
                            timeout: float = DEFAULT_TIMEOUT_SECONDS,
                            diagnostics_root: str | Path | None = None) -> dict:
    """Keep every run's stderr, phases, snapshots and child error JSON.

    diagnostics_root is an internal operator/source-adapter argument, never an
    HTTP caller's path. Default runs are retained beside their input in an
    isolated diagnostic subdirectory; no source PDF is changed.
    """
    if not isinstance(doc_type, str) or doc_type not in {"", "if", "smpc", "psg", "ich_m13a"}:
        raise PDFWorkerError("invalid_doc_type")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise PDFWorkerError("invalid_timeout")
    path = Path(pdf_path).resolve()
    root = Path(diagnostics_root) if diagnostics_root is not None else path.parent / ".pdf-diagnostics"
    try:
        if root.is_symlink():
            raise PDFWorkerError("unsafe_diagnostics_root")
        root.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="run-" + uuid.uuid4().hex[:12] + "-", dir=root))
    except OSError as exc:
        raise PDFWorkerError("diagnostics_unavailable", {"exception_type": type(exc).__name__}) from exc
    output = directory / "result.json"
    started = time.monotonic()
    input_fingerprint = _fingerprint(path) if path.is_file() else {}
    (directory / "request.json").write_text(json.dumps(
        {"schema": SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
         "pdf": {"path": str(path), **input_fingerprint},
         "doc_type": doc_type, "timeout_seconds": timeout, "models_enabled": False}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    completed = None
    try:
        with (directory / "stderr.bin").open("wb") as stderr_stream:
            completed = subprocess.run(
                _worker_command(path, output, doc_type), env=_safe_environment(), cwd=directory,
                stdout=subprocess.DEVNULL, stderr=stderr_stream,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
                timeout=timeout, check=False)
            # Keep compatibility with controlled CompletedProcess test doubles.
            if completed.stderr and stderr_stream.tell() == 0:
                stderr_stream.write(completed.stderr)
    except subprocess.TimeoutExpired as exc:
        if exc.stderr and (directory / "stderr.bin").stat().st_size == 0:
            (directory / "stderr.bin").write_bytes(exc.stderr)
        diagnostics = _retained_context(directory, time.monotonic() - started,
                                        timeout_seconds=timeout, timeout=True)
        raise PDFWorkerError("timeout", diagnostics) from exc
    except OSError as exc:
        diagnostics = _retained_context(directory, time.monotonic() - started,
                                        exception_type=type(exc).__name__)
        raise PDFWorkerError("process_start_failed", diagnostics) from exc
    status_fields = {"returncode": completed.returncode}
    if completed.returncode != 0:
        # A worker error envelope is retained even with an unsuccessful exit;
        # never discard it solely because returncode != 0.
        if output.is_file() and output.stat().st_size <= MAX_RESULT_BYTES:
            try:
                error_payload = json.loads(output.read_text(encoding="utf-8"))
                error = error_payload.get("error") if isinstance(error_payload, dict) else None
                if isinstance(error, dict):
                    status_fields["worker_error"] = {k: error[k] for k in ("code", "exception_type") if k in error}
            except (ValueError, UnicodeError, OSError):
                pass
    diagnostics = _retained_context(directory, time.monotonic() - started, **status_fields)
    if completed.returncode != 0:
        raise PDFWorkerError("worker_fatal_exit" if diagnostics["fatal_interpreter_exit"] else "worker_exit", diagnostics)
    try:
        if not output.is_file() or output.stat().st_size > MAX_RESULT_BYTES:
            raise PDFWorkerError("missing_or_oversized_result", diagnostics)
        payload = json.loads(output.read_text(encoding="utf-8"))
        result = _validate_result(payload)
    except PDFWorkerError as exc:
        exc.diagnostics = {**diagnostics, **exc.diagnostics}
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PDFWorkerError("invalid_result_json", diagnostics) from exc
    response = {**result, "process_isolation": {"status": "completed", **diagnostics}}
    # Complete parser output is a single operator-owned attachment; ordinary
    # source payloads can reference it without expanding every technical view.
    try:
        if input_fingerprint.get("sha256"):
            response["extraction_artifact"] = {
                "schema_version": "matrix-pdf-extraction-artifact/v1", "path": str(output),
                **_fingerprint(output), "source_pdf_sha256": input_fingerprint["sha256"],
                "media_type": "application/json"}
    except OSError as exc:
        response["extraction_artifact_error"] = {"exception_type": type(exc).__name__}
    return response


def _main() -> int:
    import argparse
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--pdf", required=True)
    arguments.add_argument("--output", required=True)
    arguments.add_argument("--doc-type", default="")
    arguments.add_argument("--diagnostics-dir")
    args = arguments.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.update(_safe_environment())
    logging.disable(logging.CRITICAL)
    output = Path(args.output); source = Path(args.pdf)
    if source.suffix.lower() != ".pdf" or output.suffix.lower() != ".json" or output.resolve() == source.resolve():
        return 2
    directory = Path(args.diagnostics_dir) if args.diagnostics_dir else output.parent
    directory.mkdir(parents=True, exist_ok=True)
    # Importing parser.pdf_diagnostics normally executes parser/__init__.py,
    # which imports the PDF engines. Bootstrap the stdlib-only journal directly
    # before any package/native dependency import so those crashes are traced.
    journal = None
    diagnostic_failures = []
    try:
        (directory / "phases.jsonl").write_text(json.dumps(
            {"stage": "worker.start", "pid": os.getpid(), "elapsed_seconds": 0,
             "at_utc": datetime.now(timezone.utc).isoformat()}) + "\n", encoding="utf-8")
    except OSError as exc:
        diagnostic_failures.append({"operation": "initial_journal", "exception_type": type(exc).__name__})
        try:
            (directory / "diagnostic_errors.json").write_text(json.dumps(diagnostic_failures), encoding="utf-8")
        except OSError:
            pass

    def diagnostic(operation, *arguments, **fields):
        if journal is None:
            return
        try:
            getattr(journal, operation)(*arguments, **fields)
        except Exception as exc:
            # Diagnostics must not overwrite a valid parsed result. Preserve
            # their own failure separately, without exception/source prose.
            diagnostic_failures.append({"operation": operation, "exception_type": type(exc).__name__,
                                        "stage": arguments[0] if arguments and isinstance(arguments[0], str) else None})
            try:
                (directory / "diagnostic_errors.json").write_text(
                    json.dumps(diagnostic_failures), encoding="utf-8")
            except OSError:
                pass
    try:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "_matrix_pdf_diagnostics", Path(__file__).with_name("pdf_diagnostics.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            journal = module.DiagnosticJournal(directory)
        except Exception as exc:
            diagnostic_failures.append({"operation": "journal_bootstrap", "exception_type": type(exc).__name__})
            try:
                (directory / "diagnostic_errors.json").write_text(json.dumps(diagnostic_failures), encoding="utf-8")
            except OSError:
                pass
        diagnostic("record", "worker.journal_ready")
        diagnostic("snapshot", "startup")
        diagnostic("record", "parser.import.start")
        from parser import pdf_parser
        diagnostic("record", "parser.import.end")
        diagnostic("snapshot", "parser_import")
        pdf_parser.MINERU_AVAILABLE = False; pdf_parser.MINERU_API_KEY = ""
        if journal is not None and hasattr(pdf_parser, "set_progress_callback"):
            pdf_parser.set_progress_callback(lambda stage, **fields: diagnostic("record", stage, **fields))
        parsed = pdf_parser.parse_pdf_file(source, doc_type=args.doc_type)
        payload = {"schema_version": SCHEMA, "result": parsed}
        _validate_result(payload)
        output.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        diagnostic("record", "worker.complete")
        diagnostic("snapshot", "complete")
        return 0
    except Exception as exc:
        import traceback
        error = {"code": "parser_exception", "exception_type": type(exc).__name__,
                 "traceback": traceback.format_exc()}
        output.write_text(json.dumps({"schema_version": SCHEMA, "error": error}, ensure_ascii=False), encoding="utf-8")
        diagnostic("record", "worker.exception")
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
