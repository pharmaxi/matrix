#!/usr/bin/env python3
"""Read-only checks for the *fresh*, shareable Windows portable archive.

No application modules, third-party packages, ZIP extraction, network requests or
recipient data are used. A manifest is an integrity record, not a signature,
medical review, vulnerability clearance or authorization to redistribute code.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import stat
import sys
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

MANIFEST = "distribution_manifest.json"
PROGRAM_MANIFEST = "program_manifest.json"
ROOT_FILES = frozenset({MANIFEST, PROGRAM_MANIFEST, "启动Matrix.bat", "停止Matrix.bat",
                        "自检Matrix.bat", "配置模型.bat", "使用说明.html", "LICENSE",
                        "LICENSE.txt", "VERSION", "README.md", "README.txt"})
ROOT_DIRS = frozenset({"program", "runtime", "browsers", "portable", "LICENSES"})
REQUIRED_FILES = frozenset({PROGRAM_MANIFEST, "runtime/python.exe", "portable/launcher.py",
                            "portable/application.py", "program/server.py", "program/config.py",
                            "program/dist/index.html", "portable/README_使用说明.html",
                            "portable/examples/SYNTHETIC_candidate_dossier.json",
                            "启动Matrix.bat", "停止Matrix.bat", "自检Matrix.bat", "配置模型.bat"})
TEXT_SUFFIXES = frozenset({".py", ".json", ".txt", ".md", ".html", ".css", ".js", ".ts",
                            ".bat", ".cmd", ".ps1", ".toml", ".ini", ".cfg", ".pth", ".xml",
                            ".yaml", ".yml", ".map", ".pem"})
SHA = re.compile(r"[0-9a-f]{64}\Z")
REVISION = re.compile(r"[0-9a-f]{40}\Z")
SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN ((?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY)-----"
                              r"\s*[A-Za-z0-9+/=\s]{40,}?\s*-----END \1-----")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("provider_token", re.compile(r"\bsk-(?:proj-|ant-api\d+-)?[A-Za-z0-9_-]{24,}\b")),
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{18,}\.[A-Za-z0-9_-]{18,}\.[A-Za-z0-9_-]{18,}\b")),
)
ASSIGNED_SECRET = re.compile(
    r"(?im)^\s*[\"']?(?:MINIMAX_API_KEY|OPENAI_API_KEY(?:_THIRD)?|ANTHROPIC_API_KEY|"
    r"PUBMED_API_KEY|MINERU_API_KEY|JWT_SECRET|AUTH_ADMIN_API_KEY|REPORT_HMAC_SECRET|"
    r"ALERT_EMAIL_SMTP_PASSWORD)[\"']?\s*[:=]\s*([\"']?)([^\r\n,}#]+)")
LOCAL_PATH = re.compile(r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+[^\\/\s\"'<>]+|"
                        r"[A-Z]:[\\/]+临床试验智能工作平台|[A-Z]:[\\/]+文件修订|"
                        r"(?<![A-Za-z0-9_./-])/(?:home|Users)/[^/\s\"'<>]+|\.codex[\\/]+(?:memories|plugins|skills)|"
                        r"\.cache[\\/]+codex-runtimes)")
PRIVATE_LOCAL_PATH = re.compile(r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+ROG(?:[\\/]|\b)|"
                                r"[A-Z]:[\\/]+(?:临床试验智能工作平台|文件修订)|"
                                r"\.codex[\\/]+(?:memories|plugins|skills)|"
                                r"\.cache[\\/]+codex-runtimes)")
PLACEHOLDERS = frozenset({"", "none", "null", "true", "false", "your-api-key", "your_api_key",
                         "replace-me", "changeme", "<your-api-key>"})
SECRET_NAMES = frozenset({"MINIMAX_API_KEY", "OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY",
                         "PUBMED_API_KEY", "MINERU_API_KEY", "JWT_SECRET", "AUTH_ADMIN_API_KEY",
                         "REPORT_HMAC_SECRET", "ALERT_EMAIL_SMTP_PASSWORD"})
PROVIDER_LABELS = frozenset({"Minimax", "OpenAI", "Anthropic", "第三方OpenAI兼容"})
# The official PyJWT 2.15.1 wheel's METADATA publishes its tutorial JWT.
# Wheel SHA256: 42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193.
# Root's separately retained original wheel is checked by the input builder.
# Only these exact document bytes at this exact location are exempted; changing
# any byte, moving it, or supplying any other third-party token is rejected.
PUBLIC_VENDOR_JWT_DOCUMENTS = {
    "runtime/site-packages/pyjwt-2.15.1.dist-info/METADATA":
        "1ea0c9f139b8c928276b3628af165955f6f764491448a6ad8f103cdcbb382da3",
}


class DistributionError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise DistributionError(message)


def _relative(value):
    _require(isinstance(value, str) and value and "\\" not in value and "\x00" not in value,
             "unsafe relative path")
    path = PurePosixPath(value)
    _require(not path.is_absolute() and all(x not in ("", ".", "..") for x in value.split("/"))
             and ":" not in value, "unsafe relative path")
    for part in path.parts:
        _require(part.rstrip(". ") == part and not any(ord(c) < 32 or c in '<>"|?*' for c in part)
                 and not re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part),
                 "unsafe Windows relative path")
    return value


def _json(raw, label):
    def pairs(rows):
        result = {}
        for key, value in rows:
            _require(key not in result, f"duplicate JSON key in {label}")
            result[key] = value
        return result
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DistributionError(f"invalid UTF-8 JSON: {label}") from exc


def _table(value, label):
    _require(isinstance(value, dict) and value.get("schema_version") == "1.0", f"invalid {label} schema")
    rows = value.get("files")
    _require(isinstance(rows, list) and bool(rows), f"empty {label} files")
    result, names = {}, set()
    for row in rows:
        _require(isinstance(row, dict), f"invalid {label} file record")
        name = _relative(row.get("path"))
        _require(name.casefold() not in names, f"duplicate {label} file path")
        names.add(name.casefold())
        _require(isinstance(row.get("size"), int) and not isinstance(row["size"], bool)
                 and row["size"] >= 0 and isinstance(row.get("sha256"), str)
                 and bool(SHA.fullmatch(row["sha256"])), f"invalid {label} size/hash: {name}")
        result[name] = row
    return result


class Package:
    """Validate metadata before reading files, never extract ZIP members."""
    def __init__(self, path, *, max_total=4_000_000_000, max_files=100_000, max_file=512_000_000):
        self.path = Path(path)
        self.archive = None
        self.entries = {}
        names, total = set(), 0
        if self.path.is_dir():
            _require(not self.path.is_symlink() and not
                     (getattr(self.path.lstat(), "st_file_attributes", 0) & 0x400), "package root is a link")
            for item in self.path.rglob("*"):
                attributes = item.lstat()
                _require(not item.is_symlink() and not (getattr(attributes, "st_file_attributes", 0) & 0x400),
                         "package contains a link/reparse point")
                if item.is_file():
                    name = _relative(item.relative_to(self.path).as_posix())
                    size = attributes.st_size
                    self.entries[name] = item
                    _require(name.casefold() not in names, "duplicate Windows path")
                    names.add(name.casefold())
                    total += size
                    _require(size <= max_file, "file exceeds limit")
        else:
            try:
                self.archive = zipfile.ZipFile(self.path)
                for info in self.archive.infolist():
                    _require(info.orig_filename == info.filename, "ZIP filename was implicitly sanitized")
                    name = _relative(info.orig_filename.rstrip("/"))
                    _require(not info.flag_bits & 1, "encrypted ZIP member")
                    mode = info.external_attr >> 16
                    _require(not stat.S_ISLNK(mode), "ZIP contains a link")
                    _require(name.casefold() not in names, "duplicate Windows ZIP path")
                    names.add(name.casefold())
                    if not info.is_dir():
                        self.entries[name] = info
                        total += info.file_size
                        _require(info.file_size <= max_file, "ZIP file exceeds limit")
                # Parent files cannot also be directories on Windows.
                file_names = {x.casefold() for x in self.entries}
                for name in self.entries:
                    for parent in PurePosixPath(name).parents:
                        _require(str(parent) == "." or str(parent).casefold() not in
                                 file_names, "ZIP file/directory collision")
            except (OSError, zipfile.BadZipFile) as exc:
                self.close()
                raise DistributionError("not a readable ZIP package") from exc
            except DistributionError:
                self.close()
                raise
        if not (bool(self.entries) and len(self.entries) <= max_files and total <= max_total):
            self.close()
            raise DistributionError("empty package or package limits exceeded")
        self.total_size = total

    def read(self, name):
        entry = self.entries[name]
        try:
            return self.archive.read(entry) if self.archive else entry.read_bytes()
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            raise DistributionError(f"cannot read package member: {name}") from exc

    def close(self):
        if self.archive:
            self.archive.close()


def _check_name(name):
    parts = PurePosixPath(name).parts
    _require((len(parts) == 1 and name in ROOT_FILES) or
             (len(parts) > 1 and parts[0] in ROOT_DIRS), f"non-whitelisted package path: {name}")
    folded = [x.casefold() for x in parts]
    _require(not any(x in (".git", ".hmac_secret", "memories", "matrix_working_memory.md",
                           "agents.md", "state.json", "settings.json", "launcher.log")
                     or x.startswith(".env") for x in folded), f"private/runtime file: {name}")
    _require(not name.casefold().endswith((".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".log")),
             f"runtime database/log: {name}")
    if parts[0] == "program":
        _require(not any(x in ("tmp", "output", "cache", "data", "logs", "reference_data",
                               "docs", "tests", ".github", "__pycache__") for x in folded[1:]),
                 f"non-program history or runtime data: {name}")
        if ".agents" in folded:
            _require(len(parts) >= 5 and parts[1:3] == (".agents", "skills") and
                     parts[3] in ("drug-research-report", "drug-research-zh"),
                     f"non-public skill/memory: {name}")


def _check_text(name, raw):
    suffix = PurePosixPath(name).suffix.casefold()
    if suffix not in TEXT_SUFFIXES and PurePosixPath(name).name not in ("METADATA", "LICENSE", "COPYING", "NOTICE"):
        return []
    # Public dependency sources can have non-UTF8 comments. Secret/path scans are
    # ASCII-first and decoded with replacement, not silently skipped on failure.
    content = raw.decode("utf-8", "replace")
    third_party = name.startswith(("runtime/", "browsers/", "LICENSES/"))
    # Public vendor documentation may explain generic /home/user and C:/Users
    # paths. Still reject this publisher's known private workspace/runtime in
    # every component; stricter developer-path scanning applies to first party.
    pattern = PRIVATE_LOCAL_PATH if third_party else LOCAL_PATH
    _require(not pattern.search(content), f"developer-local path in {name}")
    for label, pattern in SECRET_PATTERNS:
        if (label == "jwt_token" and PUBLIC_VENDOR_JWT_DOCUMENTS.get(name) == hashlib.sha256(raw).hexdigest()):
            continue
        _require(not pattern.search(content), f"possible {label} in {name}")
    if suffix == ".py" and not third_party:
        try:
            tree = ast.parse(content)
        except SyntaxError as exc:
            raise DistributionError(f"first-party Python cannot be parsed: {name}") from exc
        if tree is not None:
            def secret_value(key, value, *, provider_label=False):
                if key.upper() not in SECRET_NAMES or not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                    return
                literal = value.value.strip()
                _require(literal.casefold() in PLACEHOLDERS or literal.startswith(("${", "<")) or
                         (provider_label and literal in PROVIDER_LABELS), f"nonempty credential assignment in {name}")
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    _require(not SECRET_PATTERNS[0][1].search(node.value), f"possible private_key in {name}")
                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        key = getattr(target, "id", getattr(target, "attr", ""))
                        secret_value(key, node.value)
                elif isinstance(node, ast.Dict):
                    for key, value in zip(node.keys, node.values):
                        if isinstance(key, ast.Constant) and isinstance(key.value, str):
                            secret_value(key.value, value, provider_label=True)
            return [name]
    for match in ASSIGNED_SECRET.finditer(content):
        value = match.group(2).strip().strip("\"'").strip()
        # Code expressions are not credential literals. JSON/env quoted strings
        # and bare env assignments are inspected without printing the value.
        if match.group(1) or not any(x in value for x in ("(", ")", "[", "]")):
            _require(value.casefold() in PLACEHOLDERS or value.startswith(("${", "<", "os.", "_get_env")),
                     f"nonempty credential assignment in {name}")
    return [name]


def _name(value):
    return re.sub(r"[-_.]+", "-", value).casefold()


def _component_licenses(component, names, rows, label):
    licenses = component.get("license_files")
    _require(isinstance(licenses, list) and bool(licenses), f"missing {label} license inventory")
    for name in licenses:
        _relative(name)
        _require(name in names and name in rows and rows[name]["size"] > 0,
                 f"missing/empty {label} license artifact")


def verify(path, *, expected_manifest_sha256=None):
    package = Package(path)
    try:
        names = set(package.entries)
        _require(MANIFEST in names and REQUIRED_FILES <= names,
                 "missing manifest or required launcher/program/example files")
        manifest_raw = package.read(MANIFEST)
        digest = hashlib.sha256(manifest_raw).hexdigest()
        if expected_manifest_sha256 is not None:
            _require(isinstance(expected_manifest_sha256, str) and bool(SHA.fullmatch(expected_manifest_sha256))
                     and digest == expected_manifest_sha256, "trusted distribution manifest hash mismatch")
        manifest = _json(manifest_raw, MANIFEST)
        rows = _table(manifest, MANIFEST)
        _require(MANIFEST not in rows and set(rows) == names - {MANIFEST}, "distribution manifest coverage mismatch")
        source = manifest.get("source")
        _require(isinstance(source, dict) and source.get("repository") == "https://github.com/pharmaxi/matrix"
                 and isinstance(source.get("revision"), str) and bool(REVISION.fullmatch(source["revision"])),
                 "missing source repository/revision")
        runtime = manifest.get("runtime")
        python = runtime.get("python") if isinstance(runtime, dict) else None
        _require(isinstance(python, dict) and python.get("architecture") == "x64" and
                 isinstance(python.get("version"), str) and
                 str(python.get("source_url", "")).startswith("https://www.python.org/ftp/python/") and
                 isinstance(python.get("archive_sha256"), str) and bool(SHA.fullmatch(python["archive_sha256"])),
                 "missing official Python archive provenance")
        _component_licenses(python, names, rows, "Python")
        if any(name.startswith("browsers/") for name in names):
            browser = runtime.get("browser")
            _require(isinstance(browser, dict) and isinstance(browser.get("version"), str) and
                     bool(browser["version"]) and isinstance(browser.get("source_url"), str),
                     "missing supplied browser archive provenance")
            source_url = urlsplit(browser["source_url"])
            _require(source_url.scheme == "https" and not source_url.username and not source_url.password and
                     source_url.hostname in ("cdn.playwright.dev", "playwright.download.prss.microsoft.com",
                                             "storage.googleapis.com") and
                     isinstance(browser.get("archive_sha256"), str) and
                     bool(SHA.fullmatch(browser["archive_sha256"])),
                     "missing official browser archive provenance")
            _component_licenses(browser, names, rows, "browser")
        pm = _table(_json(package.read(PROGRAM_MANIFEST), PROGRAM_MANIFEST), PROGRAM_MANIFEST)
        actual_program = {x.removeprefix("program/") for x in names if x.startswith("program/")}
        _require(set(pm) == actual_program, "program manifest coverage mismatch")
        hashes, scanned_text, metadata = {}, [], {}
        for name in sorted(names):
            _check_name(name)
            raw = manifest_raw if name == MANIFEST else package.read(name)
            hashes[name] = hashlib.sha256(raw).hexdigest()
            if name != MANIFEST:
                _require(len(raw) == rows[name]["size"] and hashes[name] == rows[name]["sha256"],
                         f"distribution bytes/hash mismatch: {name}")
            if name.startswith("program/"):
                row = pm[name.removeprefix("program/")]
                _require(len(raw) == row["size"] and hashes[name] == row["sha256"],
                         f"program bytes/hash mismatch: {name}")
            scanned_text.extend(_check_text(name, raw))
            if name.startswith("runtime/site-packages/") and name.endswith(".dist-info/METADATA"):
                headers = BytesParser().parsebytes(raw, headersonly=True)
                key = _name(headers.get("Name", ""))
                version = headers.get("Version", "")
                _require(key and version and key not in metadata, "invalid/duplicate installed dependency metadata")
                metadata[key] = version
        dependencies = manifest.get("dependencies")
        _require(isinstance(dependencies, list) and bool(dependencies) and bool(metadata), "missing dependency/license inventory")
        dependencies_seen = {}
        for item in dependencies:
            _require(isinstance(item, dict) and isinstance(item.get("name"), str)
                     and isinstance(item.get("version"), str), "invalid dependency inventory")
            key = _name(item["name"])
            _require(key not in dependencies_seen, "duplicate dependency inventory")
            dependencies_seen[key] = item["version"]
            licenses = item.get("license_files")
            _require(isinstance(licenses, list) and bool(licenses), f"missing license file: {key}")
            for license_path in licenses:
                _relative(license_path)
                _require(license_path in names and rows[license_path]["size"] > 0 and
                         (license_path.startswith("LICENSES/") or ".dist-info/" in license_path),
                         f"missing/empty license artifact: {key}")
        _require(dependencies_seen == metadata, "installed dependency/license inventory mismatch")
        frontend = manifest.get("frontend_dependencies", [])
        if any(name.startswith("program/dist/") and name.endswith(".js") for name in names):
            inventory_path = "LICENSES/frontend/inventory.json"
            _require(isinstance(frontend, list) and bool(frontend) and inventory_path in names,
                     "missing built frontend license inventory")
            _require(_json(package.read(inventory_path), inventory_path) == frontend,
                     "frontend license inventory differs from distribution manifest")
            seen_frontend = set()
            for dependency in frontend:
                _require(isinstance(dependency, dict) and isinstance(dependency.get("name"), str) and
                         isinstance(dependency.get("version"), str), "invalid frontend dependency record")
                identity = (dependency["name"], dependency["version"])
                _require(identity not in seen_frontend, "duplicate frontend dependency record")
                seen_frontend.add(identity)
                _component_licenses(dependency, names, rows, "frontend " + dependency["name"])
                _require(all(path.startswith("LICENSES/frontend/") for path in dependency["license_files"]),
                         "frontend license path is outside retained license directory")
        example = _json(package.read("portable/examples/SYNTHETIC_candidate_dossier.json"), "synthetic example")
        _require(isinstance(example, dict) and example.get("drug") == "SYNTHETIC" and
                 example.get("kind") == "reviewed_evidence_dossier",
                 "public example is not explicitly synthetic")
        _require(isinstance(example.get("sources"), list) and isinstance(example.get("segments"), list)
                 and isinstance(example.get("claims"), list), "public example lacks original dossier structure")
        for segment in example["segments"]:
            _require(isinstance(segment, dict) and
                     segment.get("original_review", {}).get("state") == "pending" and
                     segment.get("translation", {}).get("review", {}).get("state") == "pending",
                     "public example contains a promoted segment review")
        for claim in example["claims"]:
            _require(isinstance(claim, dict) and claim.get("status") == "candidate" and
                     claim.get("support_review") == "not_checked" and claim.get("applicability") == "unknown" and
                     claim.get("report_statement", {}).get("review", {}).get("state") == "pending",
                     "public example contains a promoted claim review")
        def no_human_approval(value):
            if isinstance(value, dict):
                _require(not any(value.get(key) is True for key in
                                 ("human_approved", "professional_approved", "identity_authenticated")),
                         "public example contains a claimed human approval")
                for child in value.values():
                    no_human_approval(child)
            elif isinstance(value, list):
                for child in value:
                    no_human_approval(child)
        no_human_approval(example)
        return {"schema_version": "1.0", "status": "passed", "file_count": len(names),
                "total_uncompressed_bytes": package.total_size, "manifest_sha256": digest,
                "source_revision": source["revision"], "program_files": len(pm),
                "installed_dependencies": len(metadata), "frontend_dependencies": len(frontend),
                "text_files_scanned": len(scanned_text),
                "scope": "fresh archive bytes, paths, manifest coverage, common credential/local-path patterns, license artifacts",
                "limitations": ["not a digital signature or legal license opinion", "not a vulnerability audit",
                                "not a medical/professional approval or recipient Windows acceptance",
                                "pattern scanning cannot prove absence of every possible secret"],
                "human_approved": False}
    finally:
        package.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="fresh package directory or flat ZIP, never a used data directory")
    parser.add_argument("--expected-manifest-sha256", help="optional externally retained trusted manifest hash")
    args = parser.parse_args(argv)
    try:
        result = verify(args.package, expected_manifest_sha256=args.expected_manifest_sha256)
    except (DistributionError, OSError, KeyError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
