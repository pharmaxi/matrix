#!/usr/bin/env python3
"""Collect Matrix local candidates beside an unexecuted online research plan.

This adapter does not generate reports, translate text, create claims, or index files.
ReferenceLibrary owns retrieval, file identity, integrity checks and page locations.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

MATRIX_ROOT = Path(__file__).resolve().parents[4]
if str(MATRIX_ROOT) not in sys.path:
    sys.path.insert(0, str(MATRIX_ROOT))

from reference_library.catalog import get_library, preflight
from reference_library.fulltext import search_pages
from reference_library.__main__ import index_path

_spec = importlib.util.spec_from_file_location(
    "matrix_report_toolkit", Path(__file__).with_name("toolkit.py"))
_toolkit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_toolkit)


def build_context(drug: str, aliases: list[str] | None = None, *,
                  dosage_form: str = "", specification: str = "",
                  fulltext_query: str | None = None, limit: int = 20,
                  offset: int = 0) -> dict:
    """Keep local lookup independent of regulator coverage and report claims."""
    plan = _toolkit.make_plan(drug, aliases or [])
    local = preflight(drug, dosage_form, specification)
    result = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "online_plan": plan,
        "reference_library": local,
        "fulltext": {"status": "not_requested", "scope": "extracted_text", "items": []},
        "evidence_status": "candidates_only",
        "support_review": "not_checked",
        "applicability": "unknown",
        "human_review": "not_performed",
        "note": "本地目录/正文片段不是产品身份、医学支持或现行适用性确认；在线计划尚未执行。",
    }
    if fulltext_query is None:
        return result
    # Explicit full-text queries are corpus-wide; product filters are not implemented.
    request = {"query": fulltext_query, "limit": limit, "offset": offset,
               "requested_filters": {"dosage_form": dosage_form, "specification": specification},
               "executed_filters": [],
               "unsupported_filters": ["产品身份", "剂型", "规格", "地区", "主题"]}
    failure_stage, snapshot = "open_library", {}
    try:
        library = get_library()
        snapshot = {"catalog_sha256": library.fingerprint,
                    "catalog_version": library.data["catalog_version"]}
        failure_stage = "search_index"
        fulltext = search_pages(library, index_path(), fulltext_query,
                                limit=limit, offset=offset)
        # A catalog/index race must remain visible, never silently combine snapshots.
        failure_stage = "check_catalog_snapshot"
        if local.get("catalog_sha256") and local["catalog_sha256"] != library.fingerprint:
            raise ValueError("catalog_changed_during_lookup")
        fulltext.update(snapshot)
        failure_stage = "verify_returned_files"
        for item in fulltext["items"]:
            record = library.by_id[item["file_id"]]
            # Reuse the library's path and checksum enforcement before handing off text.
            library.file_path(item["file_id"], verify=True)
            item["sha256"] = record["sha256"]
            item["source_id"] = "local:" + item["file_id"] + ":" + record["sha256"]
            item["support_review"] = "not_checked"
            item["applicability"] = "unknown"
        fulltext["query_context"] = request
        result["fulltext"] = fulltext
    except (OSError, ValueError, KeyError, TypeError, sqlite3.DatabaseError) as exc:
        # Do not pass through partially checked snippets after an integrity failure.
        result["fulltext"] = {"status": "error", "scope": "extracted_text", "items": [],
                              "query_context": request, "error_type": type(exc).__name__,
                              "failure_stage": failure_stage, **snapshot,
                              "note": "正文检索或原件校验失败；不得记为未检出，也不保留未经校验的片段。"}
    return result


def incomplete(context: dict) -> bool:
    return (context["reference_library"]["status"] != "success" or
            context["fulltext"]["status"] not in ("not_requested", "success", "not_found"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drug", required=True)
    parser.add_argument("--alias", action="append", default=[])
    parser.add_argument("--dosage-form", default="")
    parser.add_argument("--specification", default="")
    parser.add_argument("--fulltext-query", help="Explicit opt-in; no index is built automatically")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        output = Path(args.out)
        if output.exists():
            raise FileExistsError("输出已存在；请使用新运行路径")
        context = build_context(args.drug, args.alias, dosage_form=args.dosage_form,
                                specification=args.specification, fulltext_query=args.fulltext_query,
                                limit=args.limit, offset=args.offset)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            json.dump(context, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print("本地候选与未执行的在线计划已保存；医学支持及翻译未核验。")
        return 2 if incomplete(context) else 0
    except (OSError, ValueError, TypeError) as exc:
        print("未完成：" + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
