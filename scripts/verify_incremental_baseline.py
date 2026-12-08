"""Fail if WP2 changes any path outside its explicitly reviewed delta."""
import json
import subprocess

BASE = "c79446576f7c62a2fbac29085c08545baea6d83b"
ALLOWED = {
    "reference_library/incremental.py",
    "tests/unit/test_reference_incremental.py",
    "scripts/verify_incremental_baseline.py",
    "docs/REFERENCE_INCREMENTAL.md",
    "docs/REFERENCE_INCREMENTAL_VALIDATION_20261001.md",
    ".github/workflows/reference-incremental.yml",
    ".github/workflows/employee-library.yml",
}


def main():
    changed = set(subprocess.check_output(["git", "diff", "--name-only", BASE, "--"], text=True).splitlines())
    if changed - ALLOWED:
        raise SystemExit("WP2 changed protected paths: " + ", ".join(sorted(changed - ALLOWED)))
    original = subprocess.check_output(["git", "show", BASE + ":.github/workflows/employee-library.yml"], text=True)
    from pathlib import Path
    current = Path(".github/workflows/employee-library.yml").read_text(encoding="utf-8")
    expected = original.replace("  pull_request:\n", "  pull_request:\n    branches: ['codex/port-drug-research-report-20260928']\n", 1)
    if current != expected:
        raise SystemExit("Employee workflow delta exceeds base-branch scoping")
    print(json.dumps({"baseline": BASE, "changed_paths": sorted(changed),
                      "protected_evidence_and_wp1_unchanged": True, "clinical_approval": False}, indent=2))


if __name__ == "__main__":
    main()
