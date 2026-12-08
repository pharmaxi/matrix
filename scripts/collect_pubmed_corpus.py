#!/usr/bin/env python3
"""Explicit full PubMed corpus CLI; does not alter normal quick UI searches."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path: sys.path.insert(0, str(REPO))

from sources.pubmed_corpus import collect_pubmed_corpus, get_toolkit


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--drug", required=True, help="Original target, retained separately from search names")
    p.add_argument("--verified-name", action="append", required=True, help="Caller-confirmed English name/alias; repeat per term")
    p.add_argument("--mesh-term", action="append", default=[], help="Caller-confirmed MeSH term, never inferred from input")
    p.add_argument("--identity-source", action="append", required=True, help="Official source/locator for caller's name verification")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--resume", action="store_true", help="Rehash/reparse bound run; retain all previous attempt reports")
    p.add_argument("--page-size", type=int, default=1000)
    p.add_argument("--fetch-size", type=int, default=200)
    p.add_argument("--cap", type=int, default=9999)
    p.add_argument("--creation-start", default="1900-01-01", help="Technical crdt split lower bound; complement always searched")
    p.add_argument("--creation-end", help="Technical crdt split upper bound; defaults to UTC today or original resumed bound")
    p.add_argument("--max-requests", type=int, default=0, help="0 means unlimited; positive budget yields explicit resumable partial")
    args = p.parse_args()
    try:
        plan = get_toolkit().make_plan(args.drug, [], verified_names=args.verified_name,
                                      mesh_terms=args.mesh_term, identity_sources=args.identity_source)
        end = args.creation_end
        if args.resume and end is None:
            end = json.loads((args.out / "binding.json").read_text(encoding="utf-8"))["parameters"]["creation_end"]
        result = collect_pubmed_corpus(plan, args.out, resume=args.resume, page_size=args.page_size,
                                      fetch_size=args.fetch_size, cap=args.cap,
                                      creation_start=args.creation_start, creation_end=end,
                                      max_requests=args.max_requests)
        # Full response log lives in the run directory; do not dump abstracts or credentials.
        compact = {k: result[k] for k in ("state", "search_complete", "unique_selected_pmids", "retrieved",
                                         "new_requests_this_attempt", "problems", "attempt_path")}
        compact["topics"] = {k: {f: v.get(f) for f in ("total_hits", "retrieved", "search_complete", "terminal_membership_stable")}
                             for k, v in result["coverage"].items()}
        print(json.dumps(compact, ensure_ascii=False, indent=2))
        return 0 if result["search_complete"] else 3
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Collection not started: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__": raise SystemExit(main())
