import ast
import textwrap
from pathlib import Path

import pytest

CDE_PATH = Path(__file__).resolve().parent.parent.parent / "sources" / "cde.py"


def _find_blocking_sleep_in_async(source: str, filename: str) -> list[dict]:
    tree = ast.parse(source, filename=filename)
    violations: list[dict] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        func_name = node.name
        for child in ast.walk(node):
            if not isinstance(child, ast.Call):
                continue
            func = child.func
            matched = False
            sleep_name = ""
            if isinstance(func, ast.Attribute) and func.attr == "sleep":
                if isinstance(func.value, ast.Name) and func.value.id in ("_time", "time"):
                    matched = True
                    sleep_name = f"{func.value.id}.sleep()"
            elif isinstance(func, ast.Name) and func.id == "sleep":
                matched = True
                sleep_name = "sleep()"
            if matched:
                violations.append({
                    "function": func_name,
                    "line": child.lineno,
                    "call": sleep_name,
                })

    return violations


def test_no_blocking_sleep_in_async_functions():
    source = CDE_PATH.read_text(encoding="utf-8")
    violations = _find_blocking_sleep_in_async(source, str(CDE_PATH))
    if violations:
        lines = [
            f"  - async function '{v['function']}' at line {v['line']} "
            f"contains blocking {v['call']}"
            for v in violations
        ]
        pytest.fail(
            "Found blocking sleep calls in async functions in cde.py:\n"
            + "\n".join(lines)
            + "\nUse 'await asyncio.sleep()' instead, or run the sync "
            "function in a thread pool via run_in_executor."
        )


def test_detector_catches_violations():
    bad_code = textwrap.dedent("""\
        import time as _time
        import asyncio

        async def bad_func():
            _time.sleep(5)

        async def another_bad():
            import time
            time.sleep(2)

        async def good_func():
            await asyncio.sleep(1)
    """)
    violations = _find_blocking_sleep_in_async(bad_code, "fake.py")
    assert len(violations) == 2
    assert violations[0]["function"] == "bad_func"
    assert violations[0]["call"] == "_time.sleep()"
    assert violations[1]["function"] == "another_bad"
    assert violations[1]["call"] == "time.sleep()"
