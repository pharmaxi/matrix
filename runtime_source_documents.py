"""Bind PDFs acquired by a worker to its source package, without approval.

The caller supplies the operator-owned cache root, never an HTTP path.  Capture
only the named PDF fields of known internal source results.  Downloads consume
the captured binding; they do not rediscover paths in request or raw JSON data.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from urllib.parse import urlsplit


SCHEMA = "matrix-runtime-source-documents/v1"
MAX_DOCUMENT_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_DOCUMENTS = 40
SOURCE_KEYS = frozenset({
    "fda", "fda_drugs", "fda_guidance", "fda_review", "ema", "pmda",
    "pmda_drugfuture", "pubmed", "nmpa", "cde", "cde_reflisted",
    "cde_trials", "cde_consistency", "dailymed", "ich_m13a", "health_canada",
})
PDF_PATH_KEYS = frozenset({"pdf_path", "if_pdf_path"})
_EXCLUDED_CONTAINERS = frozenset({
    "local_file", "local_path", "file_path", "display_path", "reference_library",
    "reference_data", "catalog", "catalog_path", "input", "inputs", "request",
    "request_data", "query_context", "source_query_context", "_persistence_info",
})


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError("runtime_source_documents: " + detail)


def _pointer(parts) -> str:
    return "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def _no_links(path: Path) -> os.stat_result:
    """Check every ancestor before resolving, including Windows reparse points."""
    info = None
    for part in [*reversed(path.parents), path]:
        try:
            info = part.lstat()
        except OSError as exc:
            raise ValueError("runtime_source_documents: missing/inaccessible cache file") from exc
        _require(not stat.S_ISLNK(info.st_mode)
                 and not (getattr(info, "st_file_attributes", 0)
                          & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)),
                 "symlink/junction/reparse point forbidden")
    return info


def _cache_root(cache_root: Path) -> Path:
    root = Path(os.path.abspath(cache_root))
    info = _no_links(root)
    _require(stat.S_ISDIR(info.st_mode), "cache root must be a directory")
    _require(root.resolve(strict=True) == root, "cache root is not canonical")
    return root


def _relative_path(value: str) -> PurePosixPath:
    _require(isinstance(value, str) and bool(value) and "\\" not in value
             and ":" not in value and not any(ord(c) < 32 for c in value),
             "invalid captured relative path")
    path = PurePosixPath(value)
    _require(not path.is_absolute() and all(p not in {".", "..", ""} for p in path.parts)
             and path.as_posix() == value, "relative path traversal/noncanonical path")
    _require(path.suffix.lower() == ".pdf", "only PDF files may be bound")
    return path


def _capture_relative(value: str, root: Path) -> str:
    _require(isinstance(value, str) and bool(value) and not any(ord(c) < 32 for c in value),
             "invalid source PDF path")
    path = Path(value)
    _require(".." not in path.parts, "source path traversal")
    if not path.is_absolute():
        path = root / path
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("runtime_source_documents: source file outside cache root") from exc
    _relative_path(relative)
    return relative


def _opened_path(fd: int) -> Path | None:
    """Verify the opened file itself, so a parent-directory swap cannot escape."""
    if os.name == "nt":
        import msvcrt
        function = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
        function.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32)
        function.restype = ctypes.c_uint32
        buffer = ctypes.create_unicode_buffer(32768)
        count = function(msvcrt.get_osfhandle(fd), buffer, len(buffer), 0)
        _require(0 < count < len(buffer), "cannot verify opened file path")
        value = buffer.value
        if value.startswith("\\\\?\\UNC\\"):
            value = "\\\\" + value[8:]
        elif value.startswith("\\\\?\\"):
            value = value[4:]
        return Path(value)
    if Path("/proc/self/fd").is_dir():
        return Path(os.readlink(f"/proc/self/fd/{fd}"))
    return None


def _read_pdf(root: Path, relative: str, max_bytes: int) -> bytes:
    path = root.joinpath(*_relative_path(relative).parts)
    before = _no_links(path)
    _require(path.resolve(strict=True) == path and path.is_relative_to(root), "noncanonical cache file")
    _require(stat.S_ISREG(before.st_mode), "PDF must be a regular file")
    _require(0 < before.st_size <= max_bytes, "empty/oversized source PDF")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError("runtime_source_documents: cannot open source PDF") from exc
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        _require((opened.st_dev, opened.st_ino, opened.st_size)
                 == (before.st_dev, before.st_ino, before.st_size), "source file changed before read")
        final_path = _opened_path(stream.fileno())
        _require(final_path is None or final_path == path, "opened file escaped expected cache path")
        _no_links(path)
        body = stream.read(max_bytes + 1)
        after = os.fstat(stream.fileno())
        _require((after.st_size, after.st_mtime_ns) == (opened.st_size, opened.st_mtime_ns)
                 and len(body) == opened.st_size, "source file changed during read")
    _no_links(path)
    _require(0 < len(body) <= max_bytes, "empty/oversized source PDF")
    _require(re.match(rb"%PDF-\d\.\d", body[:8]) is not None, "file lacks PDF header")
    return body


def _url(record: dict, path_key: str) -> tuple[str | None, str | None]:
    keys = ("if_pdf_url", "pdf_url") if path_key == "if_pdf_path" else ("pdf_url", "if_pdf_url")
    for key in keys:
        value = record.get(key)
        if not isinstance(value, str) or any(ord(c) <= 32 for c in value):
            continue
        try:
            parsed = urlsplit(value)
            if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password:
                return value, key
        except ValueError:
            pass
    return None, None


def _member(index: int, relative: str) -> str:
    name = PurePosixPath(relative).name
    stem = re.sub(r"[^\w.-]", "_", name[:-4])[:120] or "document"
    return f"source_documents/{index:04d}_{stem}.pdf"


def _envelope(status: str, documents: list, missing: list) -> dict:
    return {"schema_version": SCHEMA, "kind": "runtime_source_document_bindings", "status": status,
            "capture_origin": "worker_owned_source_result", "documents": documents, "not_acquired": missing,
            "professional_review_status": "pending", "medical_approval": False, "human_approval": False}


def capture_documents(raw_data: dict, cache_root: Path, *,
                      max_document_bytes: int = MAX_DOCUMENT_BYTES,
                      max_total_bytes: int = MAX_TOTAL_BYTES) -> dict:
    """Read and bind only worker-acquired PDF paths inside the operator cache."""
    _require(isinstance(raw_data, dict), "raw source results must be an object")
    _require(type(max_document_bytes) is int and max_document_bytes > 0
             and type(max_total_bytes) is int and max_total_bytes > 0, "invalid size limits")
    documents, missing = [], []
    root, total = None, 0

    def walk(node, source_key, parts):
        nonlocal root, total
        if isinstance(node, dict):
            for key, value in node.items():
                pointer = _pointer(parts + (key,))
                if key in PDF_PATH_KEYS:
                    if value is None or value == "":
                        missing.append({"source_key": source_key, "json_pointer": pointer,
                                        "reason": "source_pdf_not_acquired"})
                        continue
                    _require(len(documents) < MAX_DOCUMENTS, "too many source PDFs")
                    root = root or _cache_root(cache_root)
                    relative = _capture_relative(value, root)
                    body = _read_pdf(root, relative, min(max_document_bytes, max_total_bytes - total))
                    total += len(body)
                    source_url, url_key = _url(node, key)
                    documents.append({"source_key": source_key, "json_pointer": pointer,
                                      "relative_path": relative, "bytes": len(body),
                                      "sha256": hashlib.sha256(body).hexdigest(),
                                      "source_url": source_url, "source_url_key": url_key,
                                      "zip_member": _member(len(documents) + 1, relative)})
                elif key not in _EXCLUDED_CONTAINERS:
                    walk(value, source_key, parts + (key,))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, source_key, parts + (index,))

    for source_key, source in raw_data.items():
        if source_key in SOURCE_KEYS and isinstance(source, (dict, list)):
            walk(source, source_key, ("raw_data", source_key))
    if not documents and not missing:
        missing.append({"source_key": None, "json_pointer": "/raw_data",
                        "reason": "no_worker_pdf_path_binding"})
    return _envelope("captured" if documents else "not_acquired", documents, missing)


def export_document_members(bindings: dict | None, cache_root: Path, *,
                            max_document_bytes: int = MAX_DOCUMENT_BYTES,
                            max_total_bytes: int = MAX_TOTAL_BYTES) -> dict[str, bytes]:
    """Recheck stored worker bindings; fail closed on path/content/size drift."""
    if bindings is None:
        missing = _envelope("not_available", [], [{"source_key": None, "json_pointer": "/raw_data",
                                                   "reason": "legacy_task_has_no_worker_capture"}])
        return {"runtime_source_documents.json": (json.dumps(missing, ensure_ascii=False, indent=2) + "\n").encode("utf-8")}
    _require(isinstance(bindings, dict) and bindings.get("schema_version") == SCHEMA
             and bindings.get("kind") == "runtime_source_document_bindings"
             and bindings.get("capture_origin") == "worker_owned_source_result", "missing/unsupported worker capture")
    _require(bindings.get("professional_review_status") == "pending"
             and bindings.get("medical_approval") is False and bindings.get("human_approval") is False,
             "source capture cannot grant approval")
    documents, missing = bindings.get("documents"), bindings.get("not_acquired")
    _require(isinstance(documents, list) and len(documents) <= MAX_DOCUMENTS and isinstance(missing, list),
             "invalid capture document/missing arrays")
    _require(bindings.get("status") == ("captured" if documents else "not_acquired"), "capture status mismatch")
    _require(bool(documents) or bool(missing), "empty capture must explain missing acquisition")
    _require(type(max_document_bytes) is int and max_document_bytes > 0
             and type(max_total_bytes) is int and max_total_bytes > 0, "invalid size limits")
    members, total = {}, 0
    root = _cache_root(cache_root) if documents else None
    pointers = set()
    for index, document in enumerate(documents, 1):
        _require(isinstance(document, dict) and document.get("source_key") in SOURCE_KEYS, "unknown source binding")
        relative = document.get("relative_path")
        _relative_path(relative)
        pointer = document.get("json_pointer")
        _require(isinstance(pointer, str) and pointer.startswith(f"/raw_data/{document['source_key']}/")
                 and pointer.rsplit("/", 1)[-1] in PDF_PATH_KEYS and pointer not in pointers,
                 "invalid/duplicate source pointer")
        pointers.add(pointer)
        _require(type(document.get("bytes")) is int and 0 < document["bytes"] <= max_document_bytes,
                 "invalid bound document size")
        _require(isinstance(document.get("sha256"), str)
                 and re.fullmatch(r"[0-9a-f]{64}", document["sha256"]) is not None, "invalid bound SHA256")
        _require(document.get("zip_member") == _member(index, relative), "source ZIP member drift")
        url, url_key = document.get("source_url"), document.get("source_url_key")
        _require((url is None and url_key is None)
                 or (url_key in {"pdf_url", "if_pdf_url"} and _url({url_key: url}, "pdf_path") == (url, url_key)),
                 "invalid bound source URL")
        body = _read_pdf(root, relative, min(max_document_bytes, max_total_bytes - total))
        _require(len(body) == document["bytes"] and hashlib.sha256(body).hexdigest() == document["sha256"],
                 "source PDF SHA/size drift")
        total += len(body)
        members[document["zip_member"]] = body
    members["runtime_source_documents.json"] = (json.dumps(bindings, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return members
