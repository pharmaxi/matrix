"""Portable package checks use synthetic bytes, never a user's real runtime."""
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from scripts.verify_portable_distribution import DistributionError, Package, verify
import scripts.verify_portable_distribution as verifier


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def record(name, raw):
    return {"path": name, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def fresh_files():
    files = {
        "runtime/python.exe": b"SYNTHETIC not executable",
        "runtime/LICENSE.txt": b"SYNTHETIC Python license fixture",
        "runtime/site-packages/demo-1.0.dist-info/METADATA": b"Name: demo\nVersion: 1.0\n",
        "runtime/site-packages/demo-1.0.dist-info/LICENSE": b"SYNTHETIC license fixture",
        "portable/launcher.py": b"# synthetic launcher\n",
        "portable/application.py": b"# synthetic application\n",
        "portable/README_使用说明.html": "<p>合成测试，非医学批准。</p>".encode(),
        "portable/examples/SYNTHETIC_candidate_dossier.json": encode({"drug": "SYNTHETIC",
            "kind": "reviewed_evidence_dossier", "sources": [], "segments": [], "claims": []}),
        "program/server.py": b"# synthetic server\n",
        "program/config.py": b'OPENAI_API_KEY = ""\n',
        "program/dist/index.html": b"<html>SYNTHETIC</html>",
    }
    files.update({name: b"@echo off\r\n" for name in
                  ("启动Matrix.bat", "停止Matrix.bat", "自检Matrix.bat", "配置模型.bat")})
    return files


def manifests(files, mutate_manifest=None, mutate_program=None):
    pm = {"schema_version": "1.0", "files": [record(n[8:], r) for n, r in files.items() if n.startswith("program/")]}
    if mutate_program:
        mutate_program(pm)
    files["program_manifest.json"] = encode(pm)
    manifest = {"schema_version": "1.0", "files": [record(n, r) for n, r in files.items()],
                "source": {"repository": "https://github.com/pharmaxi/matrix", "revision": "a" * 40},
                "runtime": {"python": {"architecture": "x64", "version": "3.13.16",
                    "source_url": "https://www.python.org/ftp/python/3.13.16/python-3.13.16-embed-amd64.zip",
                    "archive_sha256": "b" * 64, "license_files": ["runtime/LICENSE.txt"]}},
                "dependencies": [{"name": "demo", "version": "1.0",
                    "license_files": ["runtime/site-packages/demo-1.0.dist-info/LICENSE"]}]}
    if mutate_manifest:
        mutate_manifest(manifest)
    files["distribution_manifest.json"] = encode(manifest)
    return files


def write_directory(tmp_path, files):
    for name, raw in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    return tmp_path


def write_zip(tmp_path, files):
    target = tmp_path / "synthetic.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    return target


@pytest.mark.parametrize("writer", [write_directory, write_zip])
def test_fresh_package_hashes_and_bounds_are_read_only(tmp_path, writer):
    files = manifests(fresh_files())
    package = writer(tmp_path, files)
    expected = hashlib.sha256(files["distribution_manifest.json"]).hexdigest()
    before = {str(x): x.read_bytes() for x in tmp_path.rglob("*") if x.is_file()}
    result = verify(package, expected_manifest_sha256=expected)
    assert result["status"] == "passed"
    assert result["human_approved"] is False
    assert result["installed_dependencies"] == 1
    assert {str(x): x.read_bytes() for x in tmp_path.rglob("*") if x.is_file()} == before


@pytest.mark.parametrize("extra", [
    "data/tasks.db", ".hmac_secret", ".env", "program/data/sources.json", "program/reference_data/catalog.json",
    "program/docs/MATRIX_WORKING_MEMORY.md", "portable/settings.json", "program/AGENTS.md", "runtime/existing.log",
    "program/.agents/skills/personal-project/SKILL.md", "program/__pycache__/server.pyc", "mystery.bin",
])
def test_manifest_cannot_authorize_private_or_unlisted_paths(tmp_path, extra):
    files = fresh_files()
    files[extra] = b"SYNTHETIC"
    with pytest.raises(DistributionError):
        verify(write_zip(tmp_path, manifests(files)))


@pytest.mark.parametrize("content", [
    "key=ghp_" + "a" * 36,
    "key=sk-" + "b" * 38,
    "-----BEGIN RSA PRIVATE KEY-----\n" + "A" * 64 + "\n-----END RSA PRIVATE KEY-----",
    "key=AKIA" + "A" * 16,
    "JWT_SECRET = 'nonempty-secret-value'",
    'OPENAI_API_KEY="actual-nonempty-value"',
    r"runtime=C:\Users\PRIVATE_PERSON\AppData\Local\runtime",
    "workspace=F:/临床试验智能工作平台/private",
    "runtime=C:/tools/.cache/codex-runtimes/private",
    "history=.codex/memories/project.md",
])
def test_common_secret_and_developer_path_leaks_are_rejected_without_echo(tmp_path, content):
    files = fresh_files()
    files["portable/leak.txt"] = content.encode()
    with pytest.raises(DistributionError) as caught:
        verify(write_zip(tmp_path, manifests(files)))
    assert content not in str(caught.value)


@pytest.mark.parametrize("relative", ["../escape.txt", "/absolute.txt", "C:/evil.txt", "portable\\evil.txt",
    "portable/../evil.txt", "portable/CON.txt", "portable/name. ", "portable/name:alternate", "portable/file?.txt"])
def test_archive_traversal_rejected_before_extracting(tmp_path, relative):
    package = write_zip(tmp_path, {relative: b"never extract"})
    if "\\" in relative:
        # zipfile on Windows sanitizes names when *creating* an archive; inject
        # the actual hostile bytes into both headers to test its read path.
        package.write_bytes(package.read_bytes().replace(relative.replace("\\", "/").encode(), relative.encode()))
    with pytest.raises(DistributionError):
        Package(package)
    assert not (tmp_path.parent / "escape.txt").exists()


def test_duplicate_windows_case_names_rejected(tmp_path):
    package = write_zip(tmp_path, {"portable/one.txt": b"one", "portable/ONE.txt": b"two"})
    with pytest.raises(DistributionError, match="duplicate"):
        Package(package)


def test_rejected_archive_releases_its_handle(tmp_path, monkeypatch):
    package = write_zip(tmp_path, {"portable/one.txt": b"one", "portable/ONE.txt": b"two"})
    original, opened = zipfile.ZipFile, []
    def tracked(*args, **kwargs):
        archive = original(*args, **kwargs)
        opened.append(archive)
        return archive
    monkeypatch.setattr(zipfile, "ZipFile", tracked)
    with pytest.raises(DistributionError, match="duplicate"):
        Package(package)
    assert opened and opened[0].fp is None


def test_archive_file_directory_collision_rejected(tmp_path):
    package = write_zip(tmp_path, {"portable/item": b"file", "portable/item/child.txt": b"child"})
    with pytest.raises(DistributionError, match="collision"):
        Package(package)


def test_archive_symlink_rejected(tmp_path):
    target = tmp_path / "link.zip"
    with zipfile.ZipFile(target, "w") as archive:
        link = zipfile.ZipInfo("portable/link")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        archive.writestr(link, "../../private")
    with pytest.raises(DistributionError, match="link"):
        Package(target)


def test_truncated_bytes_and_external_head_mismatch_fail(tmp_path):
    files = manifests(fresh_files())
    directory = write_directory(tmp_path, files)
    with pytest.raises(DistributionError, match="trusted"):
        verify(directory, expected_manifest_sha256="0" * 64)
    (directory / "program/server.py").write_bytes(b"changed")
    with pytest.raises(DistributionError, match="bytes/hash"):
        verify(directory)


@pytest.mark.parametrize("mutation", [
    lambda manifest: manifest["files"].pop(),
    lambda manifest: manifest["files"].append(dict(manifest["files"][0])),
    lambda manifest: manifest["source"].update(revision="uncommitted"),
    lambda manifest: manifest["runtime"]["python"].update(source_url="https://untrusted.invalid/python.zip"),
    lambda manifest: manifest["runtime"]["python"].update(license_files=[]),
    lambda manifest: manifest.update(dependencies=[]),
    lambda manifest: manifest["dependencies"][0].update(version="2.0"),
    lambda manifest: manifest["dependencies"][0].update(license_files=[]),
    lambda manifest: manifest["dependencies"][0].update(license_files=["LICENSES/missing.txt"]),
])
def test_manifest_cannot_hide_missing_provenance_or_licenses(tmp_path, mutation):
    with pytest.raises(DistributionError):
        verify(write_zip(tmp_path, manifests(fresh_files(), mutation)))


def test_program_manifest_cannot_hide_source_drift(tmp_path):
    def change(pm):
        pm["files"][0]["sha256"] = "0" * 64
    with pytest.raises(DistributionError, match="program bytes/hash"):
        verify(write_zip(tmp_path, manifests(fresh_files(), mutate_program=change)))


def test_non_synthetic_example_is_not_an_approved_public_example(tmp_path):
    files = fresh_files()
    files["portable/examples/SYNTHETIC_candidate_dossier.json"] = encode({"drug_name": "a real project"})
    with pytest.raises(DistributionError, match="synthetic"):
        verify(write_zip(tmp_path, manifests(files)))


def test_public_example_cannot_smuggle_claimed_human_review(tmp_path):
    files = fresh_files()
    files["portable/examples/SYNTHETIC_candidate_dossier.json"] = encode({"drug": "SYNTHETIC",
        "kind": "reviewed_evidence_dossier", "sources": [], "segments": [],
        "claims": [{"status": "source_supported", "support_review": "checked", "applicability": "confirmed"}]})
    with pytest.raises(DistributionError, match="promoted"):
        verify(write_zip(tmp_path, manifests(files)))


def test_public_example_cannot_claim_authenticated_human_approval(tmp_path):
    files = fresh_files()
    example = json.loads(files["portable/examples/SYNTHETIC_candidate_dossier.json"])
    example["nested"] = {"identity_authenticated": True}
    files["portable/examples/SYNTHETIC_candidate_dossier.json"] = encode(example)
    with pytest.raises(DistributionError, match="human approval"):
        verify(write_zip(tmp_path, manifests(files)))


def test_vendor_generic_paths_are_distinct_from_private_publisher_paths(tmp_path):
    files = fresh_files()
    files["runtime/site-packages/demo/README.txt"] = b"Examples use /home/user/tmp or C:/Users/username/Documents."
    assert verify(write_zip(tmp_path, manifests(files)))["status"] == "passed"
    files = fresh_files()
    files["runtime/site-packages/demo/README.txt"] = b"C:/Users/ROG/private"
    with pytest.raises(DistributionError, match="developer-local"):
        verify(write_zip(tmp_path, manifests(files)))


def test_relative_vendor_home_paths_and_credential_parameter_names_are_not_leaks(tmp_path):
    files = fresh_files()
    files["program/auth.py"] = b'JWT_SECRET: str\ndef init(jwt_secret: str):\n    return dict(jwt_secret=jwt_secret)\nlabels={"OPENAI_API_KEY":"OpenAI"}\n'
    files["program/logging.ini"] = b'[redaction]\nopenai_api_key=true\n'
    files["runtime/site-packages/demo/resources/home/files.py"] = b'PEM_HEADER=b"-----BEGIN OPENSSH PRIVATE KEY-----"\n'
    assert verify(write_zip(tmp_path, manifests(files)))["status"] == "passed"


@pytest.mark.parametrize("literal", [
    'OPENAI_API_KEY="actually-secret"',
    'values={"JWT_SECRET":"actually-secret"}',
    'key="-----BEGIN RSA PRIVATE KEY-----\\n' + 'A'*64 + '\\n-----END RSA PRIVATE KEY-----"',
])
def test_literal_credentials_and_escaped_private_keys_in_python_remain_rejected(tmp_path, literal):
    files = fresh_files()
    files["program/credential.py"] = literal.encode()
    with pytest.raises(DistributionError, match="credential|private_key"):
        verify(write_zip(tmp_path, manifests(files)))


def test_published_metadata_jwt_exception_is_bound_to_exact_document_bytes_and_location(tmp_path, monkeypatch):
    token = "eyJ" + "a" * 30 + "." + "b" * 30 + "." + "c" * 30
    files = fresh_files()
    metadata = "runtime/site-packages/demo-1.0.dist-info/METADATA"
    files[metadata] += ("\nPublic tutorial JWT: " + token).encode()
    monkeypatch.setattr(verifier, "PUBLIC_VENDOR_JWT_DOCUMENTS", {metadata: hashlib.sha256(files[metadata]).hexdigest()})
    assert verify(write_zip(tmp_path, manifests(dict(files))))["status"] == "passed"
    files["portable/user-token.txt"] = token.encode()
    with pytest.raises(DistributionError, match="jwt_token"):
        verify(write_zip(tmp_path, manifests(dict(files))))
    files.pop("portable/user-token.txt")
    files[metadata] += b"\nmodified body"
    with pytest.raises(DistributionError, match="jwt_token"):
        verify(write_zip(tmp_path, manifests(dict(files))))


def test_unknown_third_party_metadata_tokens_remain_rejected(tmp_path):
    files = fresh_files()
    files["runtime/site-packages/demo-1.0.dist-info/METADATA"] += ("\nJWT: eyJ" + "a"*30 + "." + "b"*30 + "." + "c"*30).encode()
    with pytest.raises(DistributionError, match="jwt_token"):
        verify(write_zip(tmp_path, manifests(files)))


def test_duplicate_json_keys_do_not_override_an_untrusted_manifest(tmp_path):
    files = manifests(fresh_files())
    files["distribution_manifest.json"] = b'{"schema_version":"0", "schema_version":"1.0"}'
    with pytest.raises(DistributionError, match="duplicate JSON"):
        verify(write_zip(tmp_path, files))


def test_explicit_package_size_limit(tmp_path):
    with pytest.raises(DistributionError, match="limit"):
        Package(write_zip(tmp_path, {"portable/big.txt": b"x" * 101}), max_total=100)


@pytest.mark.parametrize("missing", [None, "archive_sha256", "license_files"])
def test_supplied_browser_needs_actual_archive_and_license_records(tmp_path, missing):
    files = fresh_files()
    files["browsers/chromium/chrome.exe"] = b"SYNTHETIC browser"
    files["browsers/chromium/LICENSE"] = b"SYNTHETIC browser license"
    def browser_manifest(manifest):
        manifest["runtime"]["browser"] = {"version": "123.0.0.0",
            "source_url": "https://cdn.playwright.dev/builds/chromium/archive.zip",
            "archive_sha256": "c" * 64, "license_files": ["browsers/chromium/LICENSE"]}
        if missing:
            manifest["runtime"]["browser"].pop(missing)
    archive = write_zip(tmp_path, manifests(files, browser_manifest))
    if missing:
        with pytest.raises(DistributionError):
            verify(archive)
    else:
        assert verify(archive)["status"] == "passed"


@pytest.mark.parametrize("problem", [None, "missing_inventory", "drift", "missing_license"])
def test_built_frontend_retains_bound_dependency_license_inventory(tmp_path, problem):
    files = fresh_files()
    files["program/dist/assets/main.js"] = b"// SYNTHETIC frontend"
    files["LICENSES/frontend/demo-ui/LICENSE"] = b"SYNTHETIC frontend license"
    frontend = [{"name": "demo-ui", "version": "1.0", "license_files": ["LICENSES/frontend/demo-ui/LICENSE"]}]
    if problem != "missing_inventory":
        files["LICENSES/frontend/inventory.json"] = encode(frontend)
    if problem == "missing_license":
        files.pop("LICENSES/frontend/demo-ui/LICENSE")
    def inventory(manifest):
        manifest["frontend_dependencies"] = frontend
        if problem == "drift":
            manifest["frontend_dependencies"] = [{**frontend[0], "version": "2.0"}]
    archive = write_zip(tmp_path, manifests(files, inventory))
    if problem:
        with pytest.raises(DistributionError, match="frontend"):
            verify(archive)
    else:
        assert verify(archive)["frontend_dependencies"] == 1
