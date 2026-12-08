"""No-network source registration and metadata-report integrity checks."""
import asyncio
import copy
import pytest

import config
import llm_integration as llm
from main import prepare_source_query
from models.query_request import DataSourceType
from sources_data.config import SOURCE_DIR_MAPPING
from sources_data.storage_instances import SOURCE_KEY_MAP


def test_health_canada_has_one_runtime_and_storage_registration():
    row = config.get_datasource_by_id("health_canada")
    assert row["source_module"] == "sources.health_canada"
    assert row["result_key"] == "health_canada"
    assert config.get_datasource_query_fn("health_canada").__module__ == "sources.health_canada"
    assert DataSourceType.HEALTH_CANADA.value == "health_canada"
    assert SOURCE_KEY_MAP["health_canada"] == "13_health_canada"
    assert SOURCE_DIR_MAPPING["13_health_canada"] == "Health Canada"


def test_filters_are_not_misrepresented_as_executed():
    async def narrow(drug_name):
        return {"status": "success", "drug_name": drug_name, "source": "Health Canada"}
    result = asyncio.run(prepare_source_query(narrow, "片剂", "3 mg")("SYNTHETIC"))
    assert result["query_context"]["unsupported_filters"] == ["dosage_form", "specification"]
    assert result["query_context"]["product_match_verified"] is False


def sample():
    return {"status": "success", "coverage": {"state": "partial", "total_candidates": 60,
             "leftover_product_count": 58, "search_complete": False}, "products": [{
        "din": "00000001", "drug_code": 999, "brand_name": "SYNTHETIC",
        "manufacturer": "Synthetic owner", "company_code": "123",
        "active_ingredients": [{"ingredient_name": "SYNTHETIC SODIUM", "strength": "3", "strength_unit": "MG"}],
        "dosage_forms": [{"form_name": "Tablet"}], "routes": [{"route_name": "Oral"}],
        "regulatory_status": [{"status": "Cancelled Post Market", "history_date": "2020-01-02"}],
        "product_last_update_date": "2026-02-16", "source_url": "https://health-products.canada.ca/dpd-bdpp/info?code=999",
        "product_monographs": [{"url": "https://pdf.hres.ca/dpd_pm/99999999.PDF", "date_on_product_page": "2026-01-22", "acquisition_level": "link_only"}],
        "identity": {"state": "candidate"}, "acquisition": {"professional_review": "not_performed"},
        "limitations": ["PDF not read"]}]}


@pytest.mark.parametrize("key", ["health_canada", "Health Canada", "HealthCanada"])
def test_metadata_keeps_arrays_dates_and_partial_without_approval(key):
    data = sample(); before = copy.deepcopy(data)
    text = llm._health_canada_metadata_markdown({key: data})
    assert data == before
    for value in ("3", "MG", "Tablet", "Oral", "Cancelled Post Market", "2020-01-02", "2026-02-16", "2026-01-22", "58", "candidate", "not_performed", "99999999.PDF"):
        assert value in text
    assert "部分获取" in text and "不证明全市场查全" in text
    assert "不是批准/状态/专论修订日期" in text
    assert llm._retrieval_state(data) == "partial"


def test_nonofficial_or_script_monograph_link_is_not_activated():
    data = sample()
    data["products"][0]["source_url"] = "javascript:alert(1)"
    data["products"][0]["product_monographs"][0]["url"] = "https://other.invalid/private"
    text = llm._health_canada_metadata_markdown({"health_canada": data})
    assert "javascript:" not in text and "other.invalid" not in text


@pytest.mark.parametrize("products", [None, 23, "wrong", [None, 23]])
def test_invalid_product_shape_keeps_report_alive_and_gap_visible(products):
    data = sample(); data["products"] = products
    text = llm._health_canada_metadata_markdown({"health_canada": data})
    assert "产品记录格式异常" in text and "未确认" in text
    assert "未将异常记录计为已联动" in text


@pytest.mark.parametrize("value", [23, {"url": "wrong"}, "https://pdf.hres.ca/a\ninvalid"])
def test_malformed_link_is_not_activated_or_a_report_crash(value):
    data = sample()
    data["products"][0]["source_url"] = value
    data["products"][0]["product_monographs"][0]["url"] = value
    text = llm._health_canada_metadata_markdown({"health_canada": data})
    assert text.count("未取得可用官方链接") == 2


def test_derived_observation_does_not_erase_initial_and_followup_scope():
    data = sample()
    data["derived_view"] = {"scope": "initial + bounded followup", "original_results_unchanged": ["initial.json", "followup.json"]}
    text = llm._health_canada_metadata_markdown({"health_canada": data})
    assert "不能视为一次新的原生线上成功" in text
    assert "initial.json" in text and "followup.json" in text
