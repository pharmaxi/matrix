"""Actual metadata entrypoints; no invented source records or live requests."""
from unittest.mock import AsyncMock
import pytest
from sources import fda_drugs, ema, pmda


@pytest.mark.asyncio
async def test_fda_suggestions_preserve_salts_and_have_real_source_url(monkeypatch):
    fetch = AsyncMock(return_value={"results": [{"openfda": {
        "generic_name": ["metformin hydrochloride", "metformin hydrochloride"],
        "application_number": ["NDA-SYN"],
    }}], "_matrix_native_query_context": {"final_url": "https://api.fda.gov/drug/label.json"}})
    monkeypatch.setattr(fda_drugs, "fetch_fda_label_async", fetch)
    rows = await fda_drugs.search_drug_by_name("metformin hydrochloride", limit=4)
    fetch.assert_awaited_once_with("metformin hydrochloride", limit=4)
    assert len(rows) == 1 and rows[0]["name"] == "metformin hydrochloride"
    assert rows[0]["name_cn"] == "" and rows[0]["identity_match_status"] == "candidate"
    assert rows[0]["source_url"].startswith("https://api.fda.gov/")


@pytest.mark.asyncio
async def test_ema_suggestions_do_not_promote_different_ingredient(monkeypatch):
    monkeypatch.setattr(ema, "_get_ema_db", AsyncMock(return_value={"data": [
        {"active_substance": "dexibuprofen", "name_of_medicine": "Dex product", "ema_product_number": "OTHER"},
        {"active_substance": "ibuprofen", "name_of_medicine": "Synthetic", "ema_product_number": "MATCH"},
    ]}))
    rows = await ema.search_medicine("ibuprofen")
    assert [row["name"] for row in rows] == ["ibuprofen"]
    assert rows[0]["identity_match_status"] == "candidate"


@pytest.mark.asyncio
async def test_ema_full_combination_name_retained(monkeypatch):
    monkeypatch.setattr(ema, "_get_ema_db", AsyncMock(return_value={"data": [
        {"active_substance": "metformin hydrochloride / sitagliptin phosphate", "name_of_medicine": "Synthetic"},
    ]}))
    rows = await ema.search_medicine("metformin hydrochloride / sitagliptin phosphate")
    assert rows[0]["name"] == "metformin hydrochloride / sitagliptin phosphate"


@pytest.mark.asyncio
async def test_pmda_lookup_errors_do_not_look_like_zero_results(monkeypatch):
    monkeypatch.setattr(pmda, "_try_pmda_search_urls", AsyncMock(return_value=([], "https://www.pmda.go.jp/", "HTTPError")))
    with pytest.raises(RuntimeError, match="failed"):
        await pmda.search_drug("non-dictionary-name", limit=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", [fda_drugs.search_drug_by_name, ema.search_medicine, pmda.search_drug])
async def test_blank_and_zero_limit_never_fetch(provider):
    assert await provider(" ") == []
    assert await provider("drug", limit=0) == []
