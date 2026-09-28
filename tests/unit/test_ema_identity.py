"""Deterministic EMA identity regressions; no live EMA, model, or PDF calls."""

from copy import deepcopy
from unittest.mock import AsyncMock, Mock

import pytest

from sources import ema, ema_mcp


def record(active="ibuprofen", inn="", name="Example", **extra):
    return {"active_substance": active, "inn": inn, "name_of_medicine": name,
            "ema_product_number": "EMEA/H/C/TEST", **extra}


def assessment(rec, target="ibuprofen"):
    return ema._match_records([rec], target)[0]["identity_match"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("EMA identity regression attempted an unmocked HTTP request")
    monkeypatch.setattr("httpx.AsyncClient.send", fail)
    monkeypatch.setattr("httpx.Client.send", fail)


@pytest.mark.parametrize("name", [
    "insulin human", "insulin degludec", "sodium valproate",
    "ibuprofen unknown salt", "interferon beta-1a",
])
def test_normalization_retains_complete_unmapped_names(name):
    assert ema._normalize_inn(name) == name


@pytest.mark.parametrize("field", ["active_substance", "inn"])
@pytest.mark.parametrize("target,other", [
    ("ibuprofen", "dexibuprofen"), ("dexibuprofen", "ibuprofen"),
    ("ibuprofen", "ibuprofenate"), ("ibuprofen", "dex-ibuprofen"),
    ("insulin human", "insulin aspart"), ("insulin", "insulin human"),
    ("interferon beta-1a", "interferon beta-1b"),
])
def test_similar_ingredients_never_match_as_members(field, target, other):
    rec = record(active="")
    rec[field] = other
    assert ema._match_records([rec], target) == []


def test_audited_ibuprofen_dexibuprofen_reproducer():
    assert ema._match_records([
        record("dexibuprofen", "dexibuprofen", "Dexibuprofen")
    ], "ibuprofen") == []


def test_exact_single_identity_with_case_and_spacing():
    result = assessment(record("  IBUPROFEN  ", "ibuprofen", "Ibuprofen Example"))
    assert result["status"] == "identity_confirmed"
    assert result["basis"] == "exact"
    assert result["product_type"] == "single"
    assert result["record_components"] == {
        "active_substance": ["ibuprofen"], "inn": ["ibuprofen"]}


@pytest.mark.parametrize("target,form", [
    ("metformin", "metformin hydrochloride"),
    ("metformin", "metformin (hydrochloride)"),
    ("fluvastatin", "fluvastatin sodium"),
    ("atorvastatin", "atorvastatin calcium"),
    ("amlodipine", "amlodipine besylate"),
    ("amlodipine", "amlodipine besilate"),
    ("dapagliflozin", "dapagliflozin propanediol monohydrate"),
])
def test_explicit_form_aliases_match_the_requested_moiety(target, form):
    result = assessment(record(form, target), target)
    assert result["status"] == "identity_confirmed"
    assert result["basis"] == "salt_equivalent"
    assert result["record_moieties"] == [target]
    assert result["scope"] == "active_ingredient_set"


def test_salt_spelling_variant_is_exact_form_match():
    result = assessment(record("amlodipine besilate", "amlodipine"), "amlodipine besylate")
    assert result["status"] == "identity_confirmed"
    assert result["basis"] == "exact"


@pytest.mark.parametrize("active", ["", "metformin"])
def test_explicit_salt_query_is_not_proven_by_parent_inn(active):
    result = assessment(record(active, "metformin"), "metformin hydrochloride")
    assert result["status"] == "candidate"
    assert result["basis"] == "salt_form_unconfirmed"


def test_unknown_salt_is_not_removed_to_resolve_a_conflict():
    result = assessment(record("metformin unknown salt", "metformin"), "metformin")
    assert result["status"] == "candidate"
    assert result["basis"] == "ingredient_conflict"
    assert result["product_type"] == "unknown"


@pytest.mark.parametrize("separator", [" / ", "/", ";", "+", ", ", " and ", "\n"])
def test_target_as_combination_member_stays_candidate(separator):
    result = assessment(record(separator.join(["ibuprofen", "paracetamol"])))
    assert result["status"] == "candidate"
    assert result["basis"] == "combination_member"
    assert result["product_type"] == "combination"
    assert result["record_moieties"] == ["ibuprofen", "paracetamol"]


def test_combination_query_requires_the_complete_unordered_set():
    target = "ibuprofen / paracetamol"
    matches = ema._match_records([
        record("ibuprofen", name="Single"),
        record("paracetamol;ibuprofen", name="Exact"),
        record("ibuprofen/paracetamol/caffeine", name="Extra"),
    ], target)
    assert matches[0]["name_of_medicine"] == "Exact"
    assert matches[0]["identity_match"]["status"] == "identity_confirmed"
    assert all(m["identity_match"]["status"] == "candidate" for m in matches[1:])


def test_form_aliases_do_not_collapse_a_real_combination_into_a_single():
    rec = record("metformin hydrochloride;dapagliflozin propanediol monohydrate",
                 "dapagliflozin / metformin", "Xigduo")
    single = assessment(rec, "dapagliflozin")
    assert single["status"] == "candidate"
    assert single["basis"] == "combination_member"
    combined = assessment(rec, "dapagliflozin / metformin")
    assert combined["status"] == "identity_confirmed"
    assert combined["basis"] == "salt_equivalent"
    assert combined["product_type"] == "combination"


def test_strength_cleanup_cannot_erase_a_later_component():
    target = "ibuprofen 200 mg / paracetamol 500 mg tablets"
    assert ema._normalize_inn(target) == "ibuprofen / paracetamol"
    assert assessment(record("ibuprofen"), target)["status"] == "candidate"
    assert assessment(record("paracetamol/ibuprofen"), target)["status"] == "identity_confirmed"


@pytest.mark.parametrize("active,inn", [
    ("dexibuprofen", "ibuprofen"),
    ("ibuprofen", "dexibuprofen"),
    ("ibuprofen/paracetamol", "ibuprofen"),
    ("ibuprofen", "ibuprofen/paracetamol"),
])
def test_conflicting_fields_cannot_confirm_each_other(active, inn):
    result = assessment(record(active, inn, "Ibuprofen"))
    assert result["status"] == "candidate"
    assert result["basis"] == "ingredient_conflict"


def test_product_name_cannot_override_wrong_active_ingredient():
    result = assessment(record("dexibuprofen", "dexibuprofen", "Ibuprofen Example"))
    assert result["name_hit"] is True
    assert result["status"] == "candidate"
    assert result["basis"] == "ingredient_conflict"


def test_product_name_only_is_an_unconfirmed_candidate():
    result = assessment(record("", "", "Ibuprofen Example"))
    assert result["status"] == "candidate"
    assert result["basis"] == "product_name_only"
    assert result["product_type"] == "unknown"


def test_inn_only_can_prove_exact_single_moiety():
    assert assessment(record("", "ibuprofen"))["status"] == "identity_confirmed"


@pytest.mark.parametrize("active", ["ibuprofen/", "ibuprofen;;paracetamol", ["ibuprofen"], [], 0, 123])
def test_incomplete_or_unsupported_fields_cannot_prove_identity(active):
    result = assessment(record(active, "ibuprofen"))
    assert result["status"] == "candidate"
    assert result["basis"] == "incomplete_ingredients"


def test_multiple_forms_do_not_collapse_into_one_confirmed_component():
    result = assessment(record("metformin;metformin hydrochloride"), "metformin")
    assert result["status"] == "candidate"
    assert result["basis"] == "incomplete_ingredients"


@pytest.mark.parametrize("target", ["", "  ", "ibuprofen/", ";"])
def test_empty_or_incomplete_query_never_matches_everything(target):
    assert ema._match_records([record(), record("dexibuprofen")], target) == []


def test_rank_does_not_promote_name_hit_or_discard_combination_candidates():
    records = [record("ibuprofen/paracetamol", name="Ibuprofen"),
               record("dexibuprofen", name="Ibuprofen"), record(name="No name bonus")]
    original = deepcopy(records)
    matches = ema._match_records(records, "ibuprofen")
    assert len(matches) == 3
    assert matches[0]["name_of_medicine"] == "No name bonus"
    products, candidates = ema._partition_products(matches)
    assert len(products) == 1
    assert len(candidates) == 2
    assert all(c["identity_match"]["status"] == "candidate" for c in candidates)
    assert records == original  # Do not contaminate the shared EMA cache.
    assert ema._record_to_product(record())["identity_match"]["status"] == "unassessed"


@pytest.fixture
def query_mocks(monkeypatch, tmp_path):
    db = AsyncMock(return_value={"data": []})
    download = AsyncMock(return_value=(tmp_path / "absent.pdf", False))
    parse = AsyncMock()
    persist = Mock()
    monkeypatch.setattr(ema, "_get_ema_db", db)
    monkeypatch.setattr(ema, "_download_smpc_pdf", download)
    monkeypatch.setattr(ema, "_parse_smpc_pdf", parse)
    monkeypatch.setattr("sources.force_persist.force_persist", persist)
    monkeypatch.setattr("sources.force_persist.force_persist_pdf", Mock())
    return db, download, parse, persist


@pytest.mark.asyncio
async def test_query_retains_candidates_without_downloading_or_extracting(query_mocks):
    db, download, parse, persist = query_mocks
    db.return_value = {"data": [record("ibuprofen/paracetamol")]}
    result = await ema.query("ibuprofen", use_mcp=False)
    assert result["status"] == "success"  # Retrieval status, not identity approval.
    assert result["identity_status"] == "candidate_only"
    assert result["products"] == [] and result["total_count"] == 0
    assert result["candidate_count"] == 1
    assert result["candidate_products"][0]["identity_match"]["basis"] == "combination_member"
    download.assert_not_awaited()
    parse.assert_not_awaited()
    assert persist.call_args.args[2]["identity_status"] == "candidate_only"


@pytest.mark.asyncio
async def test_query_extracts_only_confirmed_identity(query_mocks, tmp_path):
    db, download, parse, persist = query_mocks
    db.return_value = {"data": [record("ibuprofen/paracetamol", name="Combination"),
                                 record(name="Exact") ]}
    pdf = tmp_path / "mock.pdf"
    pdf.write_bytes(b"mock; never parsed as PDF")
    download.return_value = (pdf, True)
    parse.return_value = {"status": "success", "pk_parsed": {"Cmax": "test"}}
    result = await ema.query("ibuprofen", use_mcp=False)
    assert result["identity_status"] == "identity_confirmed"
    assert result["total_count"] == result["candidate_count"] == 1
    assert result["products"][0]["pk_parsed"] == {"Cmax": "test"}
    assert result["candidate_products"][0]["pk_parsed"] == {}
    download.assert_awaited_once()
    assert download.call_args.kwargs["product_name"] == "Exact"
    parse.assert_awaited_once()


@pytest.mark.asyncio
async def test_query_dexibuprofen_is_not_ibuprofen(query_mocks):
    db, download, parse, _ = query_mocks
    db.return_value = {"data": [record("dexibuprofen", "dexibuprofen", "Dexibuprofen")]}
    result = await ema.query("ibuprofen", use_mcp=False)
    assert result["status"] == "not_found"
    assert result["identity_status"] == "not_found"
    assert result["products"] == result["candidate_products"] == []
    download.assert_not_awaited()
    parse.assert_not_awaited()


@pytest.fixture
def mcp_client(monkeypatch, tmp_path):
    monkeypatch.setattr(ema_mcp.EMAMCPClient, "_initialize_mcp", lambda self: None)
    client = ema_mcp.EMAMCPClient()
    monkeypatch.setattr(client, "_persist_ema_data", AsyncMock(return_value=tmp_path))
    monkeypatch.setattr(ema_mcp, "get_ema_mcp_client", lambda: client)
    return client


@pytest.mark.asyncio
async def test_mcp_fallback_never_selects_first_combination_as_target(query_mocks, mcp_client):
    db, download, parse, _ = query_mocks
    db.return_value = {"data": [record("ibuprofen/paracetamol")]}
    result = await mcp_client._fallback_epar_query("ibuprofen")
    assert result["identity_status"] == "candidate_only"
    assert result["products"] == [] and result["candidate_count"] == 1
    assert "product_name" not in result and "epar_content" not in result
    combined = await ema_mcp.query_ema_with_mcp("ibuprofen")
    assert combined["identity_status"] == "candidate_only"
    assert combined["products"] == [] and combined["candidate_count"] == 1
    result = await ema.query("ibuprofen")  # Default MCP path must also be safe.
    assert result["identity_status"] == "candidate_only"
    assert result["products"] == [] and result["candidate_count"] == 1
    download.assert_not_awaited()
    parse.assert_not_awaited()


@pytest.mark.asyncio
async def test_mcp_confirmed_result_preserves_status_and_candidates(query_mocks, mcp_client):
    db, _, _, _ = query_mocks
    db.return_value = {"data": [record("ibuprofen/paracetamol"), record(name="Exact")]}
    result = await ema.query("ibuprofen")
    assert result["identity_status"] == "identity_confirmed"
    assert result["total_count"] == result["candidate_count"] == 1
    assert result["epar_data"]["product_name"] == "Exact"
    assert len(result["epar_data"]["epar_content"]["all_products"]) == 1
    assert result["candidate_products"][0]["identity_match"]["status"] == "candidate"


@pytest.mark.asyncio
async def test_mcp_smpc_fallback_excludes_candidate_paths(query_mocks, mcp_client, monkeypatch, tmp_path):
    db, _, _, _ = query_mocks
    db.return_value = {"data": [record("ibuprofen/paracetamol", name="Combination"), record(name="Exact")]}
    paths = {}
    for name in ("Combination", "Exact"):
        paths[name] = tmp_path / (name + ".pdf")
        paths[name].touch()
    convert = ema._record_to_product
    monkeypatch.setattr(ema, "_record_to_product", lambda rec: {
        **convert(rec), "smpc_pdf_path": str(paths[rec["name_of_medicine"]])})
    result = await mcp_client._fallback_smpc_query("ibuprofen")
    assert result["smpc_pdf_paths"] == [str(paths["Exact"])]


@pytest.mark.asyncio
async def test_unassessed_mcp_success_cannot_bypass_identity(query_mocks, monkeypatch):
    db, download, _, _ = query_mocks
    db.return_value = {"data": [record("dexibuprofen", name="Dexibuprofen")]}
    monkeypatch.setattr(ema_mcp, "query_ema_with_mcp", AsyncMock(return_value={
        "status": "success", "source": "EMA (MCP Enhanced)",
        "epar_data": {"source": "mcp", "active_substance": "dexibuprofen"},
        "smpc_data": {"source": "mcp", "status": "success"},
    }))
    result = await ema.query("ibuprofen")
    db.assert_awaited_once()
    assert result["status"] == "not_found"
    assert result["identity_status"] == "not_found"
    download.assert_not_awaited()
