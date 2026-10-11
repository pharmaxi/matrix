"""Run the existing local PDF parser in a disposable process.

An interpreter/native-library fatal exit must not terminate the HTTP worker.
No parser strategy is silently replaced, and this process never uses a model.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile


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
        if "API_KEY" in key.upper() or key.upper() in {"AUTH_ADMIN_API_KEY", "REPORT_HMAC_SECRET"}:
            env.pop(key, None)
    env.update(PYTHONUTF8="1", PYTHON_DOTENV_DISABLED="1", ENABLE_LLM="false", ENABLE_TRANSLATION="false",
               MINERU_API_KEY="", MINERU_AVAILABLE="false", ALERT_ENABLED="false", ALERT_EMAIL_ENABLED="false",
               ALERT_DINGTALK_ENABLED="false", ALERT_FEISHU_ENABLED="false", REDIS_URL="")
    return env


def _worker_command(pdf_path: Path, output_path: Path, doc_type: str) -> list[str]:
    return [sys.executable, "-B", str(Path(__file__).resolve()),
            "--pdf", str(pdf_path), "--output", str(output_path), "--doc-type", doc_type]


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


def parse_pdf_file_isolated(pdf_path: str | Path, doc_type: str = "", *,
                            timeout: float = DEFAULT_TIMEOUT_SECONDS) -> dict:
    """Return the original parser result or a bounded, source-free failure."""
    if not isinstance(doc_type, str) or doc_type not in {"", "if", "smpc", "psg", "ich_m13a"}:
        raise PDFWorkerError("invalid_doc_type")
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise PDFWorkerError("invalid_timeout")
    path = Path(pdf_path).resolve()
    with tempfile.TemporaryDirectory(prefix="matrix-pdf-worker-") as temporary:
        output = Path(temporary) / "result.json"
        try:
            completed = subprocess.run(_worker_command(path, output, doc_type), env=_safe_environment(),
                                       cwd=temporary, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
                                       timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise PDFWorkerError("timeout", {"timeout_seconds": timeout}) from exc
        except OSError as exc:
            raise PDFWorkerError("process_start_failed", {"exception_type": type(exc).__name__}) from exc
        stderr = completed.stderr or b""
        diagnostics = {"returncode": completed.returncode, "stderr_bytes": len(stderr),
                       "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
                       "fatal_interpreter_exit": b"fatal python error" in stderr.lower()}
        if completed.returncode != 0:
            raise PDFWorkerError("worker_fatal_exit" if diagnostics["fatal_interpreter_exit"] else "worker_exit",
                                 diagnostics)
        try:
            if not output.is_file() or output.stat().st_size > MAX_RESULT_BYTES:
                raise PDFWorkerError("missing_or_oversized_result", diagnostics)
            payload = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise PDFWorkerError("invalid_result_json", diagnostics) from exc
        result = _validate_result(payload)
        return {**result, "process_isolation": {"status": "completed", **diagnostics}}


def _main() -> int:
    import argparse
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--pdf", required=True)
    arguments.add_argument("--output", required=True)
    arguments.add_argument("--doc-type", default="")
    args = arguments.parse_args()
    # Bootstrap the repository package with both normal and embedded Python.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.update(_safe_environment())
    logging.disable(logging.CRITICAL)
    output = Path(args.output)
    source = Path(args.pdf)
    if source.suffix.lower() != ".pdf" or output.suffix.lower() != ".json" or output.resolve() == source.resolve():
        return 2
    try:
        from parser import pdf_parser
        # Local extraction only, including when an inherited configuration file
        # exists. This is not a paid/cloud-parser fallback.
        pdf_parser.MINERU_AVAILABLE = False
        pdf_parser.MINERU_API_KEY = ""
        parsed = pdf_parser.parse_pdf_file(source, doc_type=args.doc_type)
        payload = {"schema_version": SCHEMA, "result": parsed}
        _validate_result(payload)
        output.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        return 0
    except Exception as exc:
        # No source prose or full exception text is printed to console.
        output.write_text(json.dumps({"schema_version": SCHEMA, "error": {
            "code": "parser_exception", "exception_type": type(exc).__name__}}), encoding="utf-8")
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
