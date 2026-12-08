"""Synthetic hostile pagination/cache cases; not medical or live-source approval."""
import copy
import hashlib
import json
import re
from http.client import IncompleteRead
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from sources.pubmed_corpus import PubMedCorpusCollector, collect_pubmed_corpus, get_toolkit

t = get_toolkit()


def plan():
    return t.make_plan("SYNTHETIC sodium", [], verified_names=["SYNTHETIC", "SYNTHETIC sodium", "SYNTHETIC brand"],
                       mesh_terms=["SYNTHETIC mesh"], identity_sources=["https://example.org/synthetic-identity-only"])


class FakeNCBI:
    """crdt has one value or missing/future; publication dates intentionally irrelevant."""
    def __init__(self):
        self.data = {"1": "2000-01-01", "2": "2000-01-01", "3": "2000-01-02", "4": "2001-01-01",
                     "5": "2002-01-01", "6": None, "7": "2030-01-01"}
        self.calls = []
        self.fail_at = None
        self.change_membership_after_fetch = False
        self.missing_fetch = set()
        self.duplicate_page = False
        self.single_day_overflow = False
        self.fetch_seen = False
        self.errorlist = False

    def _ids(self, query):
        data = dict(self.data)
        if self.fetch_seen and self.change_membership_after_fetch:
            data["9"] = data.pop("1")
        if self.single_day_overflow: data = {k: "2000-01-01" for k in data}
        # One synthetic topic is empty; the others are broad overlapping candidates.
        if t.TOPICS["efficacy_background"] in query: return []
        dates = re.search(r'"(\d{4}/\d{2}/\d{2})"\[crdt\] : "(\d{4}/\d{2}/\d{2})"\[crdt\]', query)
        if dates:
            lower, upper = (date.fromisoformat(x.replace("/", "-")) for x in dates.groups())
            ranged = {k for k, v in data.items() if v and lower <= date.fromisoformat(v) <= upper}
            data = {k: v for k, v in data.items() if (k not in ranged if ") NOT (" in query else k in ranged)}
        return sorted(data, key=int)

    @staticmethod
    def xml(pmid):
        if pmid == "2":
            return f'<PubmedBookArticle><BookDocument><PMID Version="1">{pmid}</PMID><ArticleTitle>Book chapter</ArticleTitle><Book><BookTitle>Book source</BookTitle><PubDate><Year>2020</Year></PubDate></Book><Abstract><AbstractText>Full book abstract; not full text.</AbstractText></Abstract></BookDocument><PubmedBookData><ArticleIdList><ArticleId IdType="doi">10.0000/book</ArticleId></ArticleIdList></PubmedBookData></PubmedBookArticle>'
        abstract = "" if pmid == "3" else '<Abstract><AbstractText Label="RESULTS">Not bioequivalent; &lt;2.0 mg.</AbstractText><AbstractText NlmCategory="CONCLUSIONS">Negative findings retained.</AbstractText></Abstract>'
        corrections = '<CommentsCorrectionsList><CommentsCorrections RefType="RetractionIn"><PMID>99</PMID><Note>Review needed</Note></CommentsCorrections></CommentsCorrectionsList>' if pmid == "1" else ""
        return f'<PubmedArticle><MedlineCitation><PMID Version="2">{pmid}</PMID><Article><ArticleTitle>=SYNTHETIC title {pmid}</ArticleTitle><Journal><Title>Test Journal</Title><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue></Journal>{abstract}<Language>jpn</Language><AuthorList><Author><LastName>Test</LastName><ForeName>Full Name</ForeName></Author></AuthorList></Article>{corrections}</MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC123</ArticleId></ArticleIdList></PubmedData></PubmedArticle>'

    def get(self, endpoint, params):
        self.calls.append((endpoint, copy.deepcopy(params)))
        if self.fail_at == len(self.calls): raise RuntimeError("synthetic network failure https://key.example/?api_key=SECRET")
        if endpoint == "esearch.fcgi":
            ids = self._ids(params["term"])
            start = params.get("retstart", 0); maximum = params.get("retmax", 0)
            page = ids[start:start + maximum]
            if self.duplicate_page and start > 0 and page: page[0] = ids[0]
            search = {"count": str(len(ids)), "idlist": page, "querytranslation": params["term"],
                      "warninglist": {"outputmessages": ["SYNTHETIC warning retained"]}, "retstart": str(start), "retmax": str(maximum)}
            if self.errorlist: search["errorlist"] = {"fieldsnotfound": ["badfield"]}
            return json.dumps({"esearchresult": search}).encode()
        self.fetch_seen = True
        ids = params["id"].split(",")
        return ("<PubmedArticleSet>" + "".join(self.xml(p) for p in ids if p not in self.missing_fetch) + "</PubmedArticleSet>").encode()


def collect(tmp_path, fake=None, **kwargs):
    return collect_pubmed_corpus(plan(), tmp_path / "run", client=fake or FakeNCBI(), page_size=2, cap=3,
                                 fetch_size=2, creation_start="2000-01-01", creation_end="2002-12-31", **kwargs)


def test_partition_complement_dedup_and_terminal_membership(tmp_path):
    result = collect(tmp_path)
    assert result["search_complete"] is True
    assert result["unique_selected_pmids"] == result["retrieved"] == 7
    assert len(result["coverage"]) == 10
    base = result["coverage"]["base"]
    assert base["total_hits"] == 7 and base["terminal_count"] == 7
    assert base["selected_pmids_sha256"] == base["terminal_pmids_sha256"]
    assert base["partitions"][-1]["partition"] == "creation_date_complement"
    assert base["partitions"][-1]["count"] == 2  # no date AND future date, retained
    assert base["query_translation"] and base["warnings"]
    assert result["coverage"]["efficacy_background"]["state"] == "searched_no_hits"
    records = json.loads((Path(result["attempt_path"]) / "literature.json").read_text())
    by_id = {r["pmid"]: r for r in records}
    assert by_id["1"]["retraction_or_correction_review_required"] is True
    assert by_id["1"]["correction_relationships"][0]["pmid"] == "99"
    assert by_id["2"]["record_type"] == "PubmedBookArticle"
    assert by_id["3"]["access_level"] == "metadata"
    assert by_id["1"]["abstract_sections"][1]["label"] == "CONCLUSIONS"
    assert "Not bioequivalent; <2.0 mg." in by_id["1"]["abstract"]
    assert by_id["1"]["languages"] == ["jpn"]
    assert all(not r["fulltext_retrieved"] and r["scientific_support"] == "not_evaluated" for r in records)
    assert all(r["retrieval"]["response_sha256"] and r["retrieval"]["checked_at"] for r in records)
    assert "'=SYNTHETIC" in (Path(result["attempt_path"]) / "literature.csv").read_text(encoding="utf-8-sig")
    assert "TY  - CHAP" in (Path(result["attempt_path"]) / "literature.ris").read_text()


@pytest.mark.parametrize("original,names", [
    ("SYNTHETIC NEW TABLET", ["SYNTHETIC new ingredient", "SYNTHETIC new brand"]),
    ("SYNTHETIC 日本の新成分", ["SYNTHETIC Japanese ingredient"]),
    ("SYNTHETIC potassium", ["SYNTHETIC potassium"]),
])
def test_applicability_note_uses_actual_plan_without_prior_drug_or_salt(tmp_path, original, names):
    actual_plan = t.make_plan(original, [], verified_names=names, identity_sources=["https://example.org/synthetic-identity-only"])
    result = collect_pubmed_corpus(actual_plan, tmp_path / "new-drug", client=FakeNCBI(), page_size=2, cap=3,
                                   fetch_size=2, creation_start="2000-01-01", creation_end="2002-12-31")
    note = result["identity_applicability"]
    assert original in note and all(name in note for name in names)
    assert "warfarin" not in note and "sodium-salt" not in note
    assert "do not establish product identity" in note and "professional review pending" in note
    assert result["human_approval"] is False and result["scientific_support"] == "not_evaluated"


def test_single_day_over_cap_never_claims_complete(tmp_path):
    fake = FakeNCBI(); fake.single_day_overflow = True
    result = collect(tmp_path, fake)
    assert result["state"] == "partial" and not result["search_complete"]
    assert any("one creation day exceeds cap" in x for x in result["problems"])


def test_same_count_membership_change_at_termination_is_partial(tmp_path):
    fake = FakeNCBI(); fake.change_membership_after_fetch = True
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert any("membership changed" in x for x in result["problems"])
    assert result["coverage"]["base"]["terminal_added_pmids"] == ["9"]
    assert result["coverage"]["base"]["terminal_removed_pmids"] == ["1"]


def test_count_drift_within_page_is_partial(tmp_path):
    fake = FakeNCBI(); original = fake.get
    def drift(endpoint, params):
        raw = original(endpoint, params)
        if endpoint == "esearch.fcgi" and params.get("retmax"):
            data = json.loads(raw); data["esearchresult"]["count"] = "999"; return json.dumps(data).encode()
        return raw
    fake.get = drift
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert any("Count/page size drift" in x for x in result["problems"])


def test_missing_fetch_record_is_preserved_as_explicit_gap(tmp_path):
    fake = FakeNCBI(); fake.missing_fetch = {"2"}
    result = collect(tmp_path, fake)
    assert result["missing_pmids"] == ["2"]
    assert result["retrieved"] == 6 and not result["search_complete"]
    assert any("missing=['2']" in x for x in result["problems"])


def test_missing_pmid_book_record_not_silently_ignored(tmp_path):
    fake = FakeNCBI(); original = fake.xml
    fake.xml = lambda pmid: original(pmid).replace('<PMID Version="1">2</PMID>', "") if pmid == "2" else original(pmid)
    result = collect(tmp_path, fake)
    assert not result["search_complete"] and result["missing_pmids"] == ["2"]
    orphan = json.loads((Path(result["attempt_path"]) / "unmatched_efetch_records.json").read_text())
    assert orphan[0]["record_type"] == "PubmedBookArticle" and orphan[0]["pmid"] == ""


def test_duplicate_across_pages_fails(tmp_path):
    fake = FakeNCBI(); fake.duplicate_page = True
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert any("Duplicate PMID across pages" in p for p in result["problems"])


def test_budget_resume_rehashes_and_keeps_prior_attempt(tmp_path):
    fake = FakeNCBI()
    first = collect(tmp_path, fake, max_requests=3)
    assert not first["search_complete"] and first["new_requests_this_attempt"] == 3
    prior = (Path(first["attempt_path"]) / "search_log.json").read_bytes()
    second = collect(tmp_path, FakeNCBI(), resume=True)
    assert second["search_complete"]
    assert (Path(first["attempt_path"]) / "search_log.json").read_bytes() == prior
    assert second["attempt_path"] != first["attempt_path"]
    assert any(e["reused"] for e in second["response_events"])


@pytest.mark.parametrize("tamper", ["raw", "summary", "params", "code", "orphan"])
def test_corrupted_archive_rejected_before_resume_requests(tmp_path, tamper):
    collect(tmp_path, max_requests=3)
    out = tmp_path / "run"
    event_path = next((out / "events").glob("*.json"))
    event = json.loads(event_path.read_text())
    if tamper == "raw": (out / event["response_path"]).write_bytes(b"changed response")
    elif tamper == "summary":
        event["parsed_summary"]["ids"] = ["999"]
        event_path.write_text(json.dumps(event))
    elif tamper == "params":
        event["params"]["term"] = "different query"
        event_path.write_text(json.dumps(event))
    elif tamper == "code":
        binding = json.loads((out / "binding.json").read_text(encoding="utf-8")); binding["collector_sha256"] = "old-version"
        (out / "binding.json").write_text(json.dumps(binding))
    elif tamper == "orphan": (out / "responses" / "orphan.json").write_text("{}")
    fake = FakeNCBI()
    with pytest.raises(ValueError): collect(tmp_path, fake, resume=True)
    assert fake.calls == []


def test_query_change_rejected_on_resume(tmp_path):
    collect(tmp_path, max_requests=3)
    changed = t.make_plan("different target", [], verified_names=["different"], identity_sources=["https://example.org/other"])
    with pytest.raises(ValueError, match="binding differs"):
        PubMedCorpusCollector(changed, tmp_path / "run", resume=True, client=FakeNCBI(), page_size=2, cap=3,
                              fetch_size=2, creation_start="2000-01-01", creation_end="2002-12-31")


def test_esearch_errorlist_retains_raw_and_resume_can_retry(tmp_path):
    fake = FakeNCBI(); fake.errorlist = True
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert list(Path(result["attempt_path"]).glob("invalid_response_*_metadata.json"))
    assert collect(tmp_path, resume=True)["search_complete"]


def test_access_failure_is_partial_not_zero_or_sensitive_log(tmp_path):
    fake = FakeNCBI(); fake.fail_at = 1
    result = collect(tmp_path, fake)
    assert result["state"] == "partial" and not result["search_complete"]
    assert result["coverage"]["base"]["total_hits"] is None
    assert "SECRET" not in json.dumps(result) and "api_key" not in json.dumps(result)
    assert list(Path(result["attempt_path"]).glob("failed_request_*.json"))


def test_interrupted_efetch_stream_resumes_verified_batches_without_overwrite(tmp_path):
    fake = FakeNCBI(); original = fake.get; fetches = 0
    def interrupted(endpoint, params):
        nonlocal fetches
        if endpoint == "efetch.fcgi":
            fetches += 1
            if fetches == 2: raise IncompleteRead(b"SYNTHETIC partial bytes", 123)
        return original(endpoint, params)
    fake.get = interrupted
    first = collect(tmp_path, fake)
    assert first["retrieved"] == 2 and not first["search_complete"]
    prior = (Path(first["attempt_path"]) / "search_log.json").read_bytes()
    assert any("IncompleteRead" in x for x in first["problems"])
    second = collect(tmp_path, resume=True)
    assert second["search_complete"] and second["retrieved"] == 7
    assert (Path(first["attempt_path"]) / "search_log.json").read_bytes() == prior
    assert any(e["reused"] for e in second["response_events"])


def test_no_silent_unconfirmed_terms_or_second_topic_plan(tmp_path):
    with pytest.raises(ValueError, match="caller-confirmed"):
        PubMedCorpusCollector(t.make_plan("unconfirmed drug", []), tmp_path / "unconfirmed")
    changed = plan(); changed["pubmed_queries"]["DDI"] = "narrow replacement"
    with pytest.raises(ValueError, match="differs from original"):
        PubMedCorpusCollector(changed, tmp_path / "different")
    with pytest.raises(ValueError, match="MeSH"):
        t.make_plan("unconfirmed drug", [], mesh_terms=["Unconfirmed"])


def test_parser_errors_and_unrecognized_root_not_empty_success():
    for xml in (b"<eFetchResult><ERROR>Unavailable</ERROR></eFetchResult>", b"<PubmedArticleSet><OtherRecord/></PubmedArticleSet>"):
        with pytest.raises(ValueError): t.parse_pubmed(xml)


@pytest.mark.parametrize("changed", [{"querytranslation": None}, {"warninglist": {"phrasesignored": ["SYNTHETIC invalid phrase"]}}])
def test_missing_translation_or_ignored_query_terms_cannot_complete(tmp_path, changed):
    fake = FakeNCBI(); original = fake.get
    def invalid(endpoint, params):
        raw = original(endpoint, params)
        if endpoint == "esearch.fcgi":
            data = json.loads(raw); data["esearchresult"].update(changed); return json.dumps(data).encode()
        return raw
    fake.get = invalid
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert result["state"] == "partial"


def test_translated_other_abstract_retained_and_not_fulltext():
    xml = FakeNCBI.xml("3").replace('</MedlineCitation>', '<OtherAbstract Type="Publisher" Language="jpn"><AbstractText Label="RESULTS">Japanese original &lt; 1 mg; not positive.</AbstractText><CopyrightInformation>Original notice retained</CopyrightInformation></OtherAbstract></MedlineCitation>')
    record = t.parse_pubmed(("<PubmedArticleSet>" + xml + "</PubmedArticleSet>").encode())[0]
    assert record["abstract"] == ""
    assert record["other_abstracts"][0]["language"] == "jpn"
    assert record["other_abstracts"][0]["text"] == "RESULTS: Japanese original < 1 mg; not positive."
    assert record["other_abstracts"][0]["copyright"] == "Original notice retained"
    assert record["access_level"] == "abstract" and not record["fulltext_retrieved"]


def test_host_shared_rate_limit_and_public_transport_do_not_use_credentials(tmp_path):
    # Same lock namespace across independent transport instances; real 0.5-second spacing.
    with patch.object(t.tempfile, "gettempdir", return_value=str(tmp_path)):
        t.rate_limit_ncbi(); first = float((tmp_path / "matrix-ncbi-rate-limit-v1.lock").read_text())
        t.rate_limit_ncbi(); second = float((tmp_path / "matrix-ncbi-rate-limit-v1.lock").read_text())
        assert second - first >= 0.49
    fake_response = type("Response", (), {"__enter__": lambda self: self, "__exit__": lambda *args: None,
                                          "read": lambda self: b"{}"})()
    with patch.dict(t.os.environ, {"NCBI_API_KEY": "SECRETKEY", "NCBI_EMAIL": "PRIVATEEMAIL"}), patch.object(t, "urlopen", return_value=fake_response) as opener, patch.object(t, "rate_limit_ncbi"):
        t.EUtils(include_credentials=False).get("esearch.fcgi", {"db": "pubmed"})
        url = opener.call_args[0][0].full_url
        assert "SECRETKEY" not in url and "PRIVATEEMAIL" not in url


def test_creation_complement_over_cap_fails_closed(tmp_path):
    fake = FakeNCBI(); fake.data = {str(i): None for i in range(1, 8)}
    result = collect(tmp_path, fake)
    assert not result["search_complete"]
    assert any("complement exceeds cap" in x for x in result["problems"])
