"""Local, process-owned PDF diagnostics. Never an HTTP file-path interface.

The journal contains stages/counts, not PDF prose. Full stderr and exception
records remain in the private run directory; only their fingerprints travel
with the public parser status. No registry changes, uploads or model calls.
"""
from __future__ import annotations

import ctypes
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys
import time
from datetime import datetime, timezone


def fingerprint(path: Path) -> dict:
    try:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return {"bytes": path.stat().st_size, "sha256": digest}
    except OSError as exc:
        return {"unavailable": type(exc).__name__}


def process_resources() -> dict:
    result = {"pid": os.getpid(), "elapsed_monotonic": time.monotonic()}
    if os.name == "nt":
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (key, ctypes.c_size_t) for key in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        try:
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            counters = Counters(); counters.cb = ctypes.sizeof(counters)
            if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                result.update(working_set_bytes=counters.WorkingSetSize,
                              peak_working_set_bytes=counters.PeakWorkingSetSize,
                              pagefile_bytes=counters.PagefileUsage)
            else:
                result.update(resource_unavailable="GetProcessMemoryInfo", winerror=ctypes.get_last_error())
        except (OSError, ValueError) as exc:
            result["resource_unavailable"] = type(exc).__name__
    else:
        try:
            import resource
            result["maxrss_platform_units"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        except (ImportError, OSError) as exc:
            result["resource_unavailable"] = type(exc).__name__
    return result


def loaded_windows_modules() -> list[dict]:
    """Read only this child process's actual module map, with file hashes."""
    if os.name != "nt":
        return []
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.EnumProcessModules.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    modules = (wintypes.HMODULE * 2048)(); needed = wintypes.DWORD()
    process = kernel.GetCurrentProcess()
    if not psapi.EnumProcessModules(process, modules, ctypes.sizeof(modules), ctypes.byref(needed)):
        return [{"unavailable": "EnumProcessModules", "winerror": ctypes.get_last_error()}]
    records = []
    for module in modules[:min(len(modules), needed.value // ctypes.sizeof(wintypes.HMODULE))]:
        name = ctypes.create_unicode_buffer(32768)
        if psapi.GetModuleFileNameExW(process, module, name, len(name)):
            path = Path(name.value)
            records.append({"path": str(path), "base_address": int(module or 0), **fingerprint(path)})
    return records


class DiagnosticJournal:
    def __init__(self, directory: Path):
        self.directory = directory
        self.path = directory / "phases.jsonl"
        self.started = time.monotonic()

    def record(self, stage: str, **fields):
        # Drop arbitrary prose/containers: callbacks must not spill PDF text or
        # caller credentials to a diagnostic journal.
        allowed = {"method", "page", "pages_total", "table_count", "text_characters", "status", "error_type",
                   "strategy", "image_count", "bytes_count", "error_count"}
        safe = {key: value for key, value in fields.items() if key in allowed and
                isinstance(value, (int, float, bool, str)) and (not isinstance(value, str) or len(value) <= 100)}
        item = {"stage": stage[:100], "at_utc": datetime.now(timezone.utc).isoformat(),
                "elapsed_seconds": round(time.monotonic() - self.started, 6),
                **safe, "resources": process_resources()}
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
            stream.flush()

    def snapshot(self, stage: str):
        versions = {}
        for package in ("pdfplumber", "pdfminer.six", "pypdf", "pypdfium2", "Pillow", "cryptography", "cffi"):
            try:
                versions[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                versions[package] = None
        body = {"schema": "matrix-pdf-environment/v1", "stage": stage,
                "at_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version,
                "implementation": platform.python_implementation(), "platform": platform.platform(),
                "architecture": platform.machine(), "executable": {"path": sys.executable, **fingerprint(Path(sys.executable))},
                "flags": {key: getattr(sys.flags, key, None) for key in
                          ("debug", "optimize", "isolated", "utf8_mode", "dev_mode", "ignore_environment", "safe_path")},
                "package_versions": versions, "loaded_windows_modules": loaded_windows_modules(),
                "resources": process_resources(), "scope": "Current isolated parser only. No environment values or source text."}
        (self.directory / (stage + "_environment.json")).write_text(
            json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
