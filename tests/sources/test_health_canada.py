"""Synthetic DPD contract/negative tests; not regulatory or medical acceptance."""
import asyncio
import importlib.util
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("matrix_hc_contract", ROOT / "sources/health_canada.py")
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)

DIN = "00123456"
PRODUCT = {"drug_code": 100, "drug_identification_number": DIN, "brand_name": "SYNTHETIC-W",
           "company_name": "SYNTHETIC LTD", "last_update_date": "2026-02-16"}
PAGE = f'''<div class="row"><p><strong><abbr>DIN</abbr>:</strong></p><p>{DIN}</p></div>
<div class="row"><p>Product Monograph/Veterinary Labelling:</p><p>Date: <span>2026-01-22</span>
<a href="https://pdf.hres.ca/dpd_pm/123456.PDF">PDF</a></p></div>
<div class="row"><p>Company:</p><p><a id="company" href="/dpd-bdpp/search-fast-recherche-rapide?lang=eng&amp;code=300">SYNTHETIC LTD</a></p></div>'''


def execute(handler, **kwargs):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await hc.HealthCanadaSource(client, interval=0).query("synthetic sodium", **kwargs)
    return asyncio.run(run())


def response(request, *, override=None):
    path = request.url.path
    if path.endswith("drugproduct/"):
        value = [PRODUCT]
    elif path.endswith("activeingredient/"):
        value = [{"drug_code": 100, "ingredient_name": "SYNTHETIC SODIUM", "strength": "3", "strength_unit": "MG"}]
    elif path.endswith("form/"):
        value = [{"drug_code": 100, "pharmaceutical_form_name": "Tablet"}]
    elif path.endswith("route/"):
        value = [{"drug_code": 100, "route_of_administration_name": "Oral"}]
    elif path.endswith("status/"):
        value = {"drug_code": 100, "status": "Dormant", "history_date": "2000-10-16"}
    elif path.endswith("company/"):
        assert request.url.params["id"] == "300"  # Not drug_code 100.
        value = {"company_code": 300, "company_name": "SYNTHETIC LTD", "company_type": "DIN OWNER"}
    elif path.endswith("/info"):
        return httpx.Response(200, text=PAGE, request=request)
    else:
        raise AssertionError(path)
    return httpx.Response(200, json=override if override is not None else value, request=request)


def test_exact_din_preserves_three_dates_and_dormant():
    result = execute(response, din=DIN)
    assert result["status"] == "success"
    p = result["products"][0]
    assert p["regulatory_status"][0]["status"] == "Dormant"
    assert p["regulatory_status"][0]["history_date"] == "2000-10-16"
    assert p["product_last_update_date"] == "2026-02-16"
    assert p["product_monographs"][0]["date_on_product_page"] == "2026-01-22"
    assert p["product_monographs"][0]["download_state"] == "not_requested"
    assert result["coverage"]["market_wide_complete"] is False
    assert result["identity"]["target_ingredient_confirmed"] is False
    assert all(x["body_sha256"] for x in result["requestLog"])


def test_wrong_din_is_error_not_not_found():
    def handler(request):
        return response(request, override=[{**PRODUCT, "drug_identification_number": "99999999"}])
    result = execute(handler, din=DIN)
    assert result["status"] == "error"
    assert "unmatched DIN" in result["error_detail"]


def test_leading_zero_din_required_before_network():
    result = execute(lambda request: pytest.fail("network must not execute"), din="123456")
    assert result["status"] == "error"
    assert result["requestLog"] == []


@pytest.mark.parametrize("kwargs", [{"din": 12345678}, {"max_products": True}, {"request_limit": False}])
def test_identity_and_budget_types_validated_before_network(kwargs):
    result = execute(lambda request: pytest.fail("network must not execute"), **kwargs)
    assert result["status"] == "error"
    assert result["requestLog"] == []


def test_wrong_detail_join_remains_null_and_partial():
    def handler(request):
        return response(request, override=[{"drug_code": 999, "ingredient_name": "WRONG"}]) if request.url.path.endswith("activeingredient/") else response(request)
    result = execute(handler, din=DIN)
    assert result["products"][0]["active_ingredients"] is None
    assert result["coverage"]["state"] == "partial"


def test_malformed_detail_preserves_product_and_other_independent_fields():
    def handler(request):
        return httpx.Response(200, json=["invalid ingredient object"], request=request) if request.url.path.endswith("activeingredient/") else response(request)
    result = execute(handler, din=DIN)
    product = result["products"][0]
    assert result["status"] == "success"
    assert product["active_ingredients"] is None
    assert product["dosage_forms"] is not None
    assert product["regulatory_status"][0]["status"] == "Dormant"
    assert result["coverage"]["state"] == "partial"
    assert "active_ingredients_malformed_response" in product["limitations"]


def test_company_name_mismatch_never_merges():
    def handler(request):
        return response(request, override={"company_code": 300, "company_name": "OTHER LTD"}) if request.url.path.endswith("company/") else response(request)
    result = execute(handler, din=DIN)
    assert result["products"][0]["company"] is None
    assert "company_join_or_name_mismatch" in result["products"][0]["limitations"]


def test_page_wrong_din_does_not_supply_monograph():
    def handler(request):
        return httpx.Response(200, text=PAGE.replace(DIN, "99999999"), request=request) if request.url.path.endswith("/info") else response(request)
    result = execute(handler, din=DIN)
    assert result["products"][0]["product_monographs"] is None
    assert result["coverage"]["state"] == "partial"


def test_untrusted_pdf_and_company_links_are_rejected():
    page = PAGE.replace("pdf.hres.ca", "pdf.hres.ca.evil.example").replace("/dpd-bdpp/search-fast-recherche-rapide", "https://evil.example/dpd-bdpp/search-fast-recherche-rapide")
    parsed = hc._product_page(page, DIN, "https://health-products.canada.ca/dpd-bdpp/info?code=100")
    assert parsed["product_monographs"] == []
    assert parsed["company_code"] is None


def test_product_without_electronic_pm_keeps_din_and_unavailable_state():
    page = PAGE.replace(f"<p>{DIN}</p>", f"<p><span>{DIN}</span><span>Electronic product monograph is not available</span></p>")
    page = page.replace('<a href="https://pdf.hres.ca/dpd_pm/123456.PDF">PDF</a>', '')
    parsed = hc._product_page(page, DIN, "https://health-products.canada.ca/dpd-bdpp/info?code=100")
    assert parsed["observed_din"] == DIN
    assert parsed["product_monographs"] == []
    assert parsed["pm_link_state"] == "unavailable_on_product_page"


def test_name_discovery_both_routes_bounded_and_no_status_filter():
    def handler(request):
        assert "status" not in request.url.params
        if "ingredientname" in request.url.params:
            return httpx.Response(200, json=[{"drug_code": 100, "ingredient_name": "SYNTHETIC SODIUM"}, {"drug_code": 101, "ingredient_name": "SYNTHETIC POTASSIUM"}], request=request)
        return response(request)
    result = execute(handler, max_products=1)
    assert result["coverage"]["total_candidates"] == 2
    assert result["coverage"]["leftover_product_count"] == 1
    assert result["coverage"]["truncated"] is True
    assert result["identity"]["target_ingredient_confirmed"] is False
    assert result["products"][0]["identity"]["ingredient_match"] == "not_reviewed"


def test_empty_success_describes_query_only():
    result = execute(lambda request: httpx.Response(200, json=[], request=request), din=DIN)
    assert result["status"] == "not_found"
    assert result["coverage"]["search_complete"] is False
    assert "no inference of non-approval" in result["note"]


def test_http_error_not_not_found():
    result = execute(lambda request: httpx.Response(503, text="unavailable", request=request), din=DIN)
    assert result["status"] == "error"
    assert result["requestLog"][0]["status_code"] == 503


def test_request_budget_never_hides_partial():
    result = execute(response, din=DIN, request_limit=2)
    assert result["coverage"]["state"] == "partial"
    assert result["coverage"]["truncated"] is True
    assert result["acquisition"]["actual_http_requests"] == 2
    assert result["products"][0]["dosage_forms"] is None


def test_raw_output_is_new_and_hashes_original_bytes(tmp_path):
    import hashlib
    import json
    result = execute(response, din=DIN, raw_output_dir=tmp_path / "run")
    assert result["acquisition"]["raw_responses_saved"] is True
    assert [json.loads(line) for line in (tmp_path / "run/request-log.jsonl").read_text(encoding="utf-8").splitlines()] == result["requestLog"]
    for log in result["requestLog"]:
        assert hashlib.sha256(Path(log["raw_response_path"]).read_bytes()).hexdigest() == log["body_sha256"]
    repeated = execute(response, din=DIN, raw_output_dir=tmp_path / "run")
    assert repeated["status"] == "error"
