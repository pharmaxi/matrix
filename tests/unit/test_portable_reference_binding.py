"""Explicit existing-library binding without environment leakage or ingestion."""
import json
from pathlib import Path

import pytest

from portable.application import LocalApplication
from portable.launcher import PortableError, SETTINGS_TEMPLATE, child_environment, load_settings


def settings_file(root, values):
    path = root / "data/settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values), encoding="utf-8")


def test_external_catalog_is_read_only_and_index_remains_independent(tmp_path, monkeypatch):
    root, library = tmp_path / "new app", tmp_path / "existing library"
    library.mkdir()
    raw = json.dumps({"schema_version": 1, "catalog_version": "fixture", "sources": [{"id": "TEST"}], "topics": [], "unclosed_items": [],
                      "files": [{"file_id": "synthetic", "title": "SYNTHETIC", "source_title": "fixture",
                                 "file_version": "fixture", "file_status": "candidate", "keywords": [], "topics": [],
                                 "topic_ids": [], "source_id": "TEST", "asset_path": "files/fixture.pdf", "sha256": "a" * 64,
                                 "bytes": 1, "language": "en", "publishing_jurisdiction": "fixture", "kind": "fixture",
                                 "format": "pdf", "is_default": False, "original_filename": "fixture.pdf", "source_url": "https://example.test/fixture"}]}).encode()
    (library / "catalog.json").write_bytes(raw)
    values = {"REFERENCE_LIBRARY_ROOT": str(library), "REFERENCE_GITHUB_REPOSITORY": "owner/repo",
              "REFERENCE_GITHUB_REF": "a" * 40}
    settings_file(root, values)
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REF", "secret-inherited-value")
    settings = load_settings(root)
    environment = child_environment(root, settings)
    assert Path(environment["MATRIX_REFERENCE_ROOT"]) == library.resolve()
    assert Path(environment["MATRIX_REFERENCE_INDEX"]).is_relative_to(root / "data")
    assert environment["MATRIX_REFERENCE_GITHUB_REF"] == "a" * 40
    assert "REFERENCE_LIBRARY_ROOT" not in environment
    assert environment["ENABLE_LLM"] == "false"
    assert (library / "catalog.json").read_bytes() == raw
    assert set(library.iterdir()) == {library / "catalog.json"}
    application = LocalApplication(None, root, {"port": 12345}, settings)
    assert application.library_summary() == ("available", 1)
    from reference_library.catalog import ReferenceLibrary
    catalog = ReferenceLibrary(library)
    assert catalog.stats()["files"] == 1
    assert catalog.search("SYNTHETIC")["total_hits"] == 1


@pytest.mark.parametrize("values", [
    {"REFERENCE_LIBRARY_ROOT": "relative/library"},
    {"REFERENCE_GITHUB_REPOSITORY": "owner/repo", "REFERENCE_GITHUB_REF": "main"},
    {"REFERENCE_GITHUB_REPOSITORY": "https://user:secret@github.com/owner/repo", "REFERENCE_GITHUB_REF": "a" * 40},
    {"REFERENCE_GITHUB_REF": "a" * 40},
    {"REFERENCE_GITHUB_REPOSITORY": "owner.name/repo", "REFERENCE_GITHUB_REF": "a" * 40},
])
def test_invalid_library_or_unpinned_github_configuration_rejected(tmp_path, values):
    settings_file(tmp_path, values)
    with pytest.raises(PortableError):
        load_settings(tmp_path)


def test_no_settings_preserves_empty_coworker_library_and_no_inherited_github(tmp_path, monkeypatch):
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(tmp_path / "private"))
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REPOSITORY", "private/repo")
    environment = child_environment(tmp_path, dict(SETTINGS_TEMPLATE))
    assert Path(environment["MATRIX_REFERENCE_ROOT"]) == tmp_path / "data/user-library"
    assert "MATRIX_REFERENCE_GITHUB_REPOSITORY" not in environment


def test_files_only_catalog_cannot_claim_available(tmp_path):
    library = tmp_path / "broken"
    library.mkdir()
    (library / "catalog.json").write_text('{"files": []}', encoding="utf-8")
    settings_file(tmp_path, {"REFERENCE_LIBRARY_ROOT": str(library)})
    with pytest.raises(PortableError):
        load_settings(tmp_path)
    app = LocalApplication(None, tmp_path, {"port": 12345}, {**SETTINGS_TEMPLATE, "REFERENCE_LIBRARY_ROOT": str(library)})
    assert app.library_summary() == ("unavailable", None)
