"""Explicit, resumable PubMed bibliographic collection; no report or clinical synthesis.

The report Skill owns the sole query plan, XML parser, and EUtils transport. This
collector traverses that plan without year/language/free-full-text restrictions.
crdt partitions are technical pagination only; a complement retains out-of-range
or missing creation dates. Stable counts and a fresh terminal PMID-set comparison
are required before claiming completion of the *specified queries*.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLKIT_PATH = REPO_ROOT / ".agents/skills/drug-research-report/scripts/toolkit.py"
PUBMED_ENDPOINT = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def get_toolkit():
    """Cache the one Skill implementation; never duplicate plan/parser/report code."""
    name = "matrix_shared_drug_research_toolkit"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, TOOLKIT_PATH)
        if spec is None or spec.loader is None:
            raise RuntimeError("Matrix drug-research-report toolkit unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[name] = module
    return sys.modules[name]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _write_new(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


class CollectionIncomplete(RuntimeError):
    """The retained evidence is partial; neither zero hits nor retrieval completion."""


class PubMedCorpusCollector:
    def __init__(self, plan: dict, out: Path, *, resume: bool = False, client=None,
                 page_size: int = 1000, fetch_size: int = 200, cap: int = 9999,
                 creation_start: str = "1900-01-01", creation_end: str | None = None,
                 max_requests: int = 0):
        if not 1 <= page_size <= cap <= 9999:
            raise ValueError("1 <= page_size <= cap <= 9999 required (PubMed 10,000 cap)")
        if not 1 <= fetch_size <= 200 or max_requests < 0:
            raise ValueError("fetch_size must be 1..200; max_requests >= 0")
        if plan.get("identity_status") != "caller_confirmed_terms" or not plan.get("identity_sources"):
            raise ValueError("Complete collection requires explicit caller-confirmed terms and identity sources")
        queries = plan.get("pubmed_queries")
        if not isinstance(queries, dict) or set(queries) != set(get_toolkit().TOPICS):
            raise ValueError("Use the original report Skill nine-topic make_plan")
        base = plan.get("pubmed_base_query")
        if not isinstance(base, str) or not base.strip() or any(not isinstance(v, str) or not v.strip() for v in queries.values()):
            raise ValueError("Query plan lacks valid base or topic query")
        if any(v != f"{base} AND ({get_toolkit().TOPICS[k]})" for k, v in queries.items()):
            raise ValueError("Topic query differs from original make_plan; create a separate documented plan revision")
        self.out = Path(out)
        self.plan = plan
        self.queries = {"base": base, **queries}
        self.page_size, self.fetch_size, self.cap = page_size, fetch_size, cap
        self.start = date.fromisoformat(creation_start)
        self.end = date.fromisoformat(creation_end or datetime.now(timezone.utc).date().isoformat())
        if self.start > self.end: raise ValueError("creation_start is after creation_end")
        semantic_plan = {k: v for k, v in plan.items() if k != "created_at"}
        self.binding = {
            "version": VERSION, "plan": semantic_plan, "plan_sha256": _sha(_canonical(semantic_plan)),
            "collector_sha256": _sha(Path(__file__).read_bytes()), "toolkit_sha256": _sha(TOOLKIT_PATH.read_bytes()),
            "parameters": {"page_size": page_size, "fetch_size": fetch_size, "cap": cap,
                           "creation_start": self.start.isoformat(), "creation_end": self.end.isoformat(),
                           "partition_field": "crdt", "limits": "none; date range is technical, complement always included"},
        }
        self.client = client or get_toolkit().EUtils(include_credentials=False)
        self.max_requests = max_requests
        self.requests = 0
        self.events: dict[str, dict] = {}
        self.response_events: list[dict] = []
        self.problems: list[str] = []
        self.coverage: dict[str, dict] = {}
        self.selected: dict[str, set[str]] = {}
        self.records: dict[str, dict] = {}
        if resume:
            existing = json.loads((self.out / "binding.json").read_text(encoding="utf-8"))
            if existing != self.binding:
                raise ValueError("Resume binding differs (query/identity/parameters/version/code hash); use a new run directory")
            self._verify_archive()
        else:
            self.out.mkdir(parents=True, exist_ok=False)
            _write_new(self.out / "binding.json", self.binding)
            _write_new(self.out / "plan.json", plan)
        previous = list((self.out / "attempts").glob("*")) if (self.out / "attempts").exists() else []
        self.attempt_number = max([int(p.name) for p in previous if p.name.isdigit()] + [0]) + 1
        self.attempt = self.out / "attempts" / f"{self.attempt_number:04}"
        self.attempt.mkdir(parents=True, exist_ok=False)
        self.started_at = _now()

    def _verify_archive(self) -> None:
        """Rehash every saved response, reparse PMID lists/records, reject forged cache."""
        folder = self.out / "events"
        for path in sorted(folder.glob("*.json")) if folder.exists() else []:
            if path.is_symlink(): raise ValueError("Resume event is symlinked")
            event = json.loads(path.read_text(encoding="utf-8"))
            if event.get("endpoint") not in ("esearch.fcgi", "efetch.fcgi"):
                raise ValueError("Resume endpoint not allowed")
            key = _sha(_canonical({"phase": event["phase"], "endpoint": event["endpoint"], "params": event["params"]}))
            if event["key"] != key or path.stem != key or key in self.events:
                raise ValueError("Resume event key/parameters corrupted")
            relative = Path(event["response_path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Resume response path escapes run directory")
            response = self.out / relative
            if response.is_symlink() or not response.is_file(): raise ValueError("Resume response missing or symlinked")
            raw = response.read_bytes()
            if _sha(raw) != event["response_sha256"] or len(raw) != event["response_bytes"]:
                raise ValueError("Resume response hash/length mismatch")
            if self._response_summary(event["endpoint"], raw) != event["parsed_summary"]:
                raise ValueError("Resume parsed count/ID/metadata summary mismatch")
            self.events[key] = event
        responses = self.out / "responses"
        for path in responses.glob("*") if responses.exists() else []:
            if path.stem not in self.events:
                raise ValueError("Resume archive has orphaned raw response; preserve it and use a new bound run")

    @staticmethod
    def _parse_search(raw: bytes) -> dict:
        document = json.loads(raw)
        search = document.get("esearchresult")
        if not isinstance(search, dict) or any(search.get(k) for k in ("error", "ERROR", "errorlist")):
            raise CollectionIncomplete("ESearch rejected query or returned invalid esearchresult/errorlist")
        try: count = int(search["count"])
        except (KeyError, TypeError, ValueError): raise CollectionIncomplete("ESearch lacks valid Count") from None
        ids = search.get("idlist")
        if count < 0 or not isinstance(ids, list) or any(not isinstance(p, str) or not re.fullmatch(r"[1-9][0-9]*", p) for p in ids):
            raise CollectionIncomplete("ESearch contains invalid Count/PMIDs")
        if len(set(ids)) != len(ids): raise CollectionIncomplete("ESearch page contains duplicate PMIDs")
        if not isinstance(search.get("querytranslation"), str) or not search["querytranslation"].strip():
            raise CollectionIncomplete("ESearch lacks QueryTranslation; effective query cannot be traced")
        warnings = search.get("warninglist", {})
        if isinstance(warnings, dict) and any(warnings.get(k) for k in ("phrasesignored", "quotedphrasesnotfound", "fieldsnotfound")):
            raise CollectionIncomplete("ESearch warns terms/fields were ignored or not found; query semantics need revision")
        return {"count": count, "ids": ids, "query_translation": search.get("querytranslation"),
                "warnings": warnings, "retstart": search.get("retstart"),
                "retmax": search.get("retmax")}

    @classmethod
    def _response_summary(cls, endpoint: str, raw: bytes) -> dict:
        if endpoint == "esearch.fcgi": return cls._parse_search(raw)
        records = get_toolkit().parse_pubmed(raw)
        return {"records_sha256": _sha(_canonical(records)), "pmids": [r["pmid"] for r in records],
                "record_types": [r["record_type"] for r in records]}

    def _request(self, endpoint: str, params: dict, phase: str, *, cached: bool = True) -> tuple[bytes, dict]:
        signature = {"phase": phase, "endpoint": endpoint, "params": params}
        key = _sha(_canonical(signature))
        if cached and key in self.events:
            event = self.events[key]
            self.response_events.append({"key": key, "reused": True})
            return (self.out / event["response_path"]).read_bytes(), event
        if self.max_requests and self.requests >= self.max_requests:
            raise CollectionIncomplete("Request budget reached; resume this same bound run explicitly")
        self.requests += 1
        checked_at = _now()
        try:
            raw = self.client.get(endpoint, params)
        except Exception as exc:
            _write_new(self.attempt / ("failed_request_" + key + ".json"),
                       {**signature, "checked_at": checked_at, "error_type": type(exc).__name__,
                        "state": "access_failed", "note": "Network failure is not zero hits"})
            raise CollectionIncomplete(f"{endpoint}: {type(exc).__name__}; request incomplete, not no-hits") from None
        # Archive raw bytes even when parse fails; no failed response can enter cache.
        extension = ".json" if endpoint == "esearch.fcgi" else ".xml"
        response_path = Path("responses") / (key + extension)
        try:
            summary = self._response_summary(endpoint, raw)
        except Exception:
            invalid_path = self.attempt / ("invalid_response_" + key + extension)
            with invalid_path.open("xb") as handle: handle.write(raw)
            _write_new(self.attempt / ("invalid_response_" + key + "_metadata.json"),
                       {**signature, "response_path": invalid_path.relative_to(self.out).as_posix(),
                        "response_sha256": _sha(raw), "checked_at": checked_at})
            raise
        (self.out / "responses").mkdir(exist_ok=True)
        with (self.out / response_path).open("xb") as handle: handle.write(raw)
        event = {**signature, "key": key, "checked_at": checked_at, "completed_at": _now(),
                 "response_path": response_path.as_posix(), "response_sha256": _sha(raw),
                 "response_bytes": len(raw), "parsed_summary": summary,
                 "url": PUBMED_ENDPOINT + endpoint + "?" + urlencode(params)}
        _write_new(self.out / "events" / (key + ".json"), event)
        self.events[key] = event
        self.response_events.append({"key": key, "reused": False})
        return raw, event

    def _search(self, query: str, phase: str, *, retstart: int = 0, retmax: int = 0, fresh: bool = False) -> dict:
        params = {"db": "pubmed", "term": query, "retmode": "json", "retstart": retstart,
                  "retmax": retmax, "sort": "pub date"}
        raw, event = self._request("esearch.fcgi", params, phase, cached=not fresh)
        summary = self._parse_search(raw)
        summary["event_key"] = event["key"]
        return summary

    @staticmethod
    def _range_query(query: str, start: date, end: date) -> str:
        return f'({query}) AND ("{start:%Y/%m/%d}"[crdt] : "{end:%Y/%m/%d}"[crdt])'

    def _split(self, original: str, start: date, end: date, expected: int, label: str) -> list[dict]:
        query = self._range_query(original, start, end)
        if expected <= self.cap:
            return [{"query": query, "count": expected, "creation_start": start.isoformat(), "creation_end": end.isoformat()}]
        if start == end:
            raise CollectionIncomplete(f"{label}: one creation day exceeds cap ({expected}); cannot assert completeness")
        midpoint = start + timedelta(days=(end - start).days // 2)
        left = self._search(self._range_query(original, start, midpoint), f"acquire:{label}:counts")
        right = self._search(self._range_query(original, midpoint + timedelta(days=1), end), f"acquire:{label}:counts")
        if left["count"] + right["count"] != expected:
            raise CollectionIncomplete(f"{label}: creation partition counts changed or do not sum to parent")
        return (self._split(original, start, midpoint, left["count"], label)
                + self._split(original, midpoint + timedelta(days=1), end, right["count"], label))

    def _leaves(self, query: str, count: int, label: str) -> list[dict]:
        if count <= self.cap: return [{"query": query, "count": count, "partition": "unrestricted"}]
        range_query = self._range_query(query, self.start, self.end)
        dated = self._search(range_query, f"acquire:{label}:counts")
        complement_query = f"({query}) NOT ({range_query})"
        complement = self._search(complement_query, f"acquire:{label}:counts")
        if dated["count"] + complement["count"] != count:
            raise CollectionIncomplete(f"{label}: dated + complement counts differ from unrestricted Count")
        if complement["count"] > self.cap:
            raise CollectionIncomplete(f"{label}: creation-date complement exceeds cap; retained partial, no silent exclusion")
        return self._split(query, self.start, self.end, dated["count"], label) + [
            {"query": complement_query, "count": complement["count"], "partition": "creation_date_complement"}]

    def _page_ids(self, leaf: dict, phase: str, *, fresh: bool = False) -> set[str]:
        ids: set[str] = set()
        for offset in range(0, leaf["count"], self.page_size):
            expected_size = min(self.page_size, leaf["count"] - offset)
            page = self._search(leaf["query"], phase, retstart=offset, retmax=expected_size, fresh=fresh)
            if page["count"] != leaf["count"] or len(page["ids"]) != expected_size:
                raise CollectionIncomplete("ESearch Count/page size drift or truncation during pagination")
            if ids.intersection(page["ids"]):
                raise CollectionIncomplete("Duplicate PMID across pages; changing index or pagination failure")
            ids.update(page["ids"])
        return ids

    def _enumerate_queries(self) -> None:
        for label, query in self.queries.items():
            item = self.coverage.setdefault(label, {"query": query, "state": "partial", "checked_at": _now(),
                                                    "total_hits": None, "search_complete": False,
                                                    "limits": "no publication-year/language/free-full-text filter"})
            root = self._search(query, f"acquire:{label}:counts")
            item.update(total_hits=root["count"], query_translation=root["query_translation"],
                        warnings=root["warnings"], root_event_key=root["event_key"])
            leaves = self._leaves(query, root["count"], label)
            item["partitions"] = leaves
            ids: set[str] = set()
            for leaf in leaves:
                leaf_ids = self._page_ids(leaf, f"acquire:{label}:pages")
                leaf["unique_ids"] = len(leaf_ids)
                if ids.intersection(leaf_ids): raise CollectionIncomplete(f"{label}: overlapping creation partitions")
                ids.update(leaf_ids)
            if len(ids) != root["count"]: raise CollectionIncomplete(f"{label}: deduplicated PMIDs differ from unrestricted Count")
            self.selected[label] = ids
            item.update(selected_ids=len(ids), selected_pmids_sha256=_sha(_canonical(sorted(ids, key=int))), enumeration_complete=True)

    def _fetch_records(self) -> None:
        selected = sorted(set().union(*self.selected.values()) if self.selected else set(), key=int)
        orphan_records: list[dict] = []
        for offset in range(0, len(selected), self.fetch_size):
            wanted = selected[offset:offset + self.fetch_size]
            raw, event = self._request("efetch.fcgi", {"db": "pubmed", "id": ",".join(wanted), "retmode": "xml"}, "acquire:fetch")
            records = get_toolkit().parse_pubmed(raw)
            actual = [r["pmid"] for r in records]
            missing = sorted(set(wanted) - set(actual), key=int)
            unexpected = sorted(set(actual) - set(wanted))
            if missing or unexpected or len(actual) != len(set(actual)):
                self.problems.append(f"EFetch {event['key']}: missing={missing}; unexpected={unexpected}; duplicates={len(actual)-len(set(actual))}")
            for record in records:
                pmid = record["pmid"]
                record["retrieval"] = {"response_event_key": event["key"], "response_sha256": event["response_sha256"],
                                       "checked_at": event["checked_at"], "record_locator": f"{record['record_type']} PMID={pmid or '<missing>'}"}
                record["topic_candidates"] = [label for label, ids in self.selected.items() if label != "base" and pmid in ids]
                if pmid in wanted: self.records[pmid] = record
                else: orphan_records.append(record)
        if orphan_records: _write_new(self.attempt / "unmatched_efetch_records.json", orphan_records)

    def _terminal_verify(self) -> None:
        """Fresh counts AND fresh ID sets detect same-count membership changes."""
        phase = f"terminal:{self.attempt_number}"
        for label, ids in self.selected.items():
            item = self.coverage[label]
            root = self._search(item["query"], f"{phase}:{label}:counts", fresh=True)
            item["terminal_count"] = root["count"]
            item["terminal_query_translation"] = root["query_translation"]
            item["terminal_warnings"] = root["warnings"]
            item["terminal_root_event_key"] = root["event_key"]
            if root["count"] != item["total_hits"] or root["query_translation"] != item["query_translation"]:
                raise CollectionIncomplete(f"{label}: terminal unrestricted Count/QueryTranslation changed")
            terminal: set[str] = set()
            for leaf in item["partitions"]:
                leaf_root = self._search(leaf["query"], f"{phase}:{label}:leaf_counts", fresh=True)
                if leaf_root["count"] != leaf["count"]:
                    raise CollectionIncomplete(f"{label}: terminal partition Count changed")
                current = self._page_ids(leaf, f"{phase}:{label}:pages", fresh=True)
                if terminal.intersection(current): raise CollectionIncomplete(f"{label}: terminal partition overlap")
                terminal.update(current)
            if terminal != ids:
                item["terminal_added_pmids"] = sorted(terminal - ids, key=int)
                item["terminal_removed_pmids"] = sorted(ids - terminal, key=int)
                raise CollectionIncomplete(f"{label}: terminal PMID membership changed even if Count unchanged")
            item["terminal_pmids_sha256"] = _sha(_canonical(sorted(terminal, key=int)))
            item["terminal_verified_at"] = _now()
            item["terminal_membership_stable"] = True

    def run(self) -> dict:
        failure = None
        try:
            self._enumerate_queries()
            self._fetch_records()
            self._terminal_verify()
        except (Exception, KeyboardInterrupt) as exc:
            # Transport errors contain sanitized messages. Do not save arbitrary
            # exception URLs/headers from injectable clients or credentials.
            failure = str(exc) if isinstance(exc, CollectionIncomplete) else f"{type(exc).__name__}: collection stopped; inspect public response events"
            self.problems.append(failure)
        all_selected = set().union(*self.selected.values()) if self.selected else set()
        missing = sorted(all_selected - self.records.keys(), key=int)
        if missing: self.problems.append(f"Missing EFetch PMIDs: {len(missing)}")
        query_complete = len(self.coverage) == len(self.queries) and all(v.get("terminal_membership_stable") for v in self.coverage.values())
        complete = query_complete and not self.problems and not missing and len(all_selected) == len(self.records)
        for label, item in self.coverage.items():
            selected = self.selected.get(label, set())
            retrieved = selected.intersection(self.records)
            item.update(retrieved=len(retrieved), missing_pmids=sorted(selected - self.records.keys(), key=int),
                        search_complete=bool(complete), truncated=not complete,
                        state=("searched_hits" if selected else "searched_no_hits") if complete else "partial")
        records = [self.records[k] for k in sorted(self.records, key=int)]
        _write_new(self.attempt / "literature.json", records)
        self._write_tables(records)
        _write_new(self.attempt / "selected_pmids.json", {k: sorted(v, key=int) for k, v in self.selected.items()})
        log = {"version": VERSION, "state": ("searched_hits" if all_selected else "searched_no_hits") if complete else "partial",
               "started_at": self.started_at, "completed_at": _now(), "binding_sha256": _sha(_canonical(self.binding)),
               "search_complete": complete, "scope": "Specified base + nine topic queries; PubMed metadata and complete available abstracts only",
               "coverage": self.coverage, "queries_not_enumerated": sorted(set(self.queries) - set(self.selected)),
               "unique_selected_pmids": len(all_selected), "retrieved": len(records), "missing_pmids": missing,
               "new_requests_this_attempt": self.requests, "response_events": self.response_events,
               "problems": self.problems, "fulltext_retrieved": False, "scientific_support": "not_evaluated",
               "human_approval": False, "topic_classification": "search-term candidates; content review pending",
               "identity_applicability": (
                   "Target input: " + json.dumps(self.plan.get("drug_input"), ensure_ascii=False)
                   + "; caller-confirmed search terms: "
                   + json.dumps(self.plan.get("verified_names_declared", []), ensure_ascii=False)
                   + ". Search-name hits and acquired metadata/abstracts do not establish product identity, "
                   "salt/formulation relevance, study conditions or target-project applicability; professional review pending."
               ),
               "snapshot_limit": "Live NCBI index, not a frozen snapshot; counts, ID sets and retrieval times are recorded and compared at termination",
               "attempt_path": str(self.attempt)}
        _write_new(self.attempt / "search_log.json", log)
        return log

    def _write_tables(self, records: list[dict]) -> None:
        fields = ["pmid", "doi", "title", "authors", "journal", "year", "record_type", "access_level",
                  "document_state", "url", "topic_candidates", "retraction_or_correction_review_required", "classification_status"]
        with (self.attempt / "literature.csv").open("x", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader()
            for record in records:
                row = {k: "; ".join(record[k]) if isinstance(record[k], list) else str(record[k]) for k in fields}
                writer.writerow({k: "'" + value if value.startswith(("=", "+", "-", "@")) else value for k, value in row.items()})
        lines = []
        clean = lambda value: re.sub(r"[\r\n]+", " ", str(value))
        for r in records:
            lines += ["TY  - " + ("CHAP" if r["record_type"] == "PubmedBookArticle" else "JOUR"), "ID  - " + r["pmid"], "TI  - " + clean(r["title"])]
            lines += ["AU  - " + clean(a) for a in r["authors"]]
            lines += ["JO  - " + clean(r["journal"]), "PY  - " + clean(r["year"]), "DO  - " + clean(r["doi"]), "UR  - " + r["url"], "ER  - ", ""]
        with (self.attempt / "literature.ris").open("x", encoding="utf-8") as handle: handle.write("\n".join(lines))


def collect_pubmed_corpus(plan: dict, out: Path, **kwargs) -> dict:
    return PubMedCorpusCollector(plan, out, **kwargs).run()
