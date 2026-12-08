import ast
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent

TARGET_FILES = [
    "config.py",
    "db.py",
    "cache_manager.py",
    "auth.py",
    "start.py",
]

def _find_bare_excepts(filepath: Path) -> list[tuple[int, str]]:
    source = filepath.read_text(encoding="utf-8")
    tree = ast.parse(source)
    bare = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            bare.append((node.lineno, source.splitlines()[node.lineno - 1].strip()))
    return bare

@pytest.mark.parametrize("filename", TARGET_FILES)
def test_no_bare_except(filename):
    filepath = PROJECT_ROOT / filename
    if not filepath.exists():
        pytest.skip(f"{filename} not found")
    bare = _find_bare_excepts(filepath)
    assert bare == [], f"{filename} still has bare except at: {bare}"

def test_all_target_files_checked():
    for filename in TARGET_FILES:
        assert (PROJECT_ROOT / filename).exists(), f"Missing target: {filename}"
