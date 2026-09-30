"""Prove scoped integration with pinned Git objects; not clinical validation."""
import json
import subprocess

BASE = "c4d556805f4df07ef1ea2478e0f96f068a6ad2f2"
WORD = "61e20f0a175390c7958e747515b83425b3e1cfa3"
COPIED = [
    "docs/REFERENCE_LIBRARY_GAPS_20260930.md",
    "docs/REFERENCE_LIBRARY_VALIDATION_20260928.md",
    "reference_data/extracted/CN001-F002.json",
    "reference_data/extracted/CN001-F003.json",
    "reference_data/extracted/CN016-F002.json",
    "reference_data/extracted/CN035-F002.json",
    "reference_data/extracted/ICH046-F004.json",
    "reference_data/extracted/ICH046-F005.json",
    "reference_data/extracted/ICH046-F006.json",
    "reference_data/extraction_audit_20260930.json",
    "reference_data/extraction_manifest_20260930.json",
    "reference_library/fulltext.py",
    "scripts/extract_reference_word.py",
    "tests/unit/test_reference_library.py",
]
OWN = {
    "AGENTS.md", "START_HERE.md", "reference_data/README.md",
    "docs/REFERENCE_LIBRARY.md", "docs/EMPLOYEE_LIBRARY_GUIDE.md",
    "docs/EMPLOYEE_LIBRARY_PILOT.md", "docs/MATRIX_CANDIDATE_STATUS.md",
    "docs/EMPLOYEE_NAVIGATION_VALIDATION_20261001.md",
    "reference_library/catalog.py", "reference_library/web/index.html",
    "scripts/build_reference_navigation.py", "scripts/verify_employee_baseline.py",
    "tests/unit/test_employee_navigation.py", ".github/workflows/employee-library.yml",
}

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def main():
    for path in COPIED:
        if git("hash-object", path) != git("rev-parse", WORD + ":" + path):
            raise SystemExit("Integrated Word increment differs: " + path)
    protected = ["reference_data/catalog.json", "reference_data/files", ".agents", "sources",
                 "translation_quality.py", "llm_integration.py"]
    subprocess.run(["git", "diff", "--exit-code", BASE, "--", *protected], check=True)
    changed = set(git("diff", "--name-only", BASE, "HEAD").splitlines())
    unknown = {p for p in changed if p not in OWN and p not in COPIED and not p.startswith("reference_data/browse/")}
    if unknown:
        raise SystemExit("Out-of-scope paths: " + ", ".join(sorted(unknown)))
    # Preserve both documentation additions rather than choosing one side.
    from pathlib import Path
    doc = Path("docs/REFERENCE_LIBRARY.md").read_text(encoding="utf-8")
    assert "matrix_context.py" in doc and "2026-09-30 提取补充" in doc
    print(json.dumps({"base_pr4": BASE, "word_pr3": WORD, "copied_paths": len(COPIED),
                      "protected_paths_unchanged": True, "out_of_scope_paths": [],
                      "clinical_approval": False}, indent=2))

if __name__ == "__main__":
    main()
