"""Guideline acquisition must not turn keyword matches into product decisions."""
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from sources import ich_m13a as source


@pytest.mark.parametrize("text, drug", [
    ("", "metoprolol"),
    ("This guideline does not mention the requested product.", "unknown"),
    ("metoprolol is mentioned", "metoprolol"),
    ("ranitidine is mentioned", "ranitidine"),
    ("testdrug is low risk and eligible for biowaiver", "testdrug"),
    ("warfarin has a narrow therapeutic index", "warfarin"),
    ("testdrug " + "x" * 1000 + " metoprolol biowaiver", "testdrug"),
    ("metoprolol " * 10000, "metoprolol"),
], ids=["empty", "absent", "class-i-name", "class-iii-name", "positive-words",
        "negative-words", "unrelated-drug", "long-document"])
def test_mentions_keywords_and_absence_cannot_decide_eligibility(text, drug):
    result = source._is_low_risk_by_content(text, drug)
    assert result["is_low_risk"] is None
    assert result["is_bcs_1_or_3"] is None
    assert result["bcs_class"] == "unknown"
    assert result["confidence"] == "none"
    assert result["assessment_status"] == "requires_product_evidence"


def test_mention_context_is_traceable_but_not_a_decision():
    result = source._is_low_risk_by_content("before METOPROLOL after", "metoprolol")
    assert result["drug_mentioned"] is True
    assert result["context"] == "before METOPROLOL after"
    missing = source._is_low_risk_by_content("other drug", "metoprolol")
    assert missing["drug_mentioned"] is False
    assert missing["context"] == ""
    assert source._is_low_risk_by_content("anything", "")["drug_mentioned"] is False


def test_draft_is_not_an_automatic_fallback():
    assert source.get_source_name() == "ICH M13A"
    assert source.ICH_M13A_URLS
    assert not any("draft" in url.lower() for url in source.ICH_M13A_URLS)


@pytest.fixture
def acquisition(monkeypatch, tmp_path):
    cache = tmp_path / "ich_m13a.pdf"
    monkeypatch.setattr(source, "CACHE_FILE", cache)
    monkeypatch.setattr("config.CACHE_DIR", tmp_path / "operator-cache")
    monkeypatch.setattr(source, "HTTP_POOL_AVAILABLE", True)
    response = Mock(status_code=200, content=b"%PDF-1.7\n" + b"SYNTHETIC test fixture" * 100)
    client = Mock(get=AsyncMock(return_value=response))
    monkeypatch.setattr(source, "get_http_client", AsyncMock(return_value=client))

    async def request_once(call, **kwargs):
        return await call()

    monkeypatch.setattr(source, "retry_http_request", request_once)
    parse = Mock(return_value="metoprolol low risk biowaiver. " * 10)
    monkeypatch.setattr(source.pdf_parser, "parse_pdf_bytes", parse)
    monkeypatch.setattr("sources.force_persist.force_persist", Mock())
    return cache, client, parse


@pytest.mark.asyncio
async def test_download_preserves_unknown_assessment(acquisition):
    cache, client, _ = acquisition
    result = await source.check_low_risk("metoprolol")
    # A legacy string supplies text, but no page/figure/table coverage proof.
    assert result["status"] == "partial"
    assert result["pdf_text"] == "metoprolol low risk biowaiver. " * 10
    assert result["is_low_risk"] is None
    assert result["assessment_status"] == "requires_product_evidence"
    assert result["source_url"] == source.ICH_M13A_URLS[0]
    assert cache.exists()
    client.get.assert_awaited_once()


@pytest.mark.asyncio
async def test_cache_preserves_unknown_assessment(acquisition):
    cache, client, _ = acquisition
    cache.write_bytes(b"%PDF-1.7\n" + b"SYNTHETIC cached fixture" * 100)
    result = await source.check_low_risk("metoprolol")
    assert result["status"] == "partial"
    assert result["pdf_text"] == "metoprolol low risk biowaiver. " * 10
    assert result["is_low_risk"] is None
    assert result["assessment_status"] == "requires_product_evidence"
    client.get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [httpx.ConnectError("offline"), httpx.TimeoutException("slow")])
async def test_transport_failure_is_error_not_negative_evidence(acquisition, error):
    _, client, _ = acquisition
    client.get.side_effect = error
    result = await source.check_low_risk("testdrug")
    assert result["status"] == "error"
    assert result["is_low_risk"] is None
    assert client.get.await_count == len(source.ICH_M13A_URLS)


@pytest.mark.asyncio
async def test_short_extraction_is_error(acquisition):
    _, _, parse = acquisition
    parse.return_value = "short"
    result = await source.check_low_risk("testdrug")
    assert result["status"] == "error"
    assert result["is_low_risk"] is None
    assert result["extracted_length"] == 5


@pytest.mark.asyncio
async def test_empty_name_does_not_download(acquisition):
    _, client, _ = acquisition
    result = await source.check_low_risk("  ")
    assert result["status"] == "error"
    client.get.assert_not_awaited()
