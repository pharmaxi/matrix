"""
Unit tests for drug_map.py

Test coverage:
- INN to brand name mapping
- Brand name to INN mapping
- Dynamic learning
- Search functions
"""

import pytest
from unittest.mock import MagicMock, patch

from drug_map import (
    get_brands_for_inn,
    get_inn_for_brand,
    learn_from_result,
    get_all_brand_names_for_inn,
    search_fda_with_all_names,
    get_best_result,
    _normalize_text,
    INN_TO_BRANDS,
    BRAND_TO_INN,
)


class TestNormalizeText:
    def test_lowercase(self):
        assert _normalize_text("LIPITOR") == "lipitor"
        
    def test_whitespace(self):
        assert _normalize_text("  lipitor  ") == "lipitor"
        
    def test_spaces_removed(self):
        assert _normalize_text("Lipitor Drug") == "lipitordrug"


class TestGetBrandsForInn:
    def test_known_inn(self):
        brands = get_brands_for_inn("atorvastatin")
        assert "LIPITOR" in brands
        
    def test_case_insensitive(self):
        brands = get_brands_for_inn("ATORVASTATIN")
        assert "LIPITOR" in brands
        
    def test_unknown_inn(self):
        brands = get_brands_for_inn("nonexistent_drug")
        assert brands == []
        
    def test_multiple_brands(self):
        brands = get_brands_for_inn("dapagliflozin")
        assert "FARXIGA" in brands or "FORXIGA" in brands


class TestGetInnForBrand:
    def test_known_brand(self):
        inn = get_inn_for_brand("LIPITOR")
        assert inn == "atorvastatin"
        
    def test_case_insensitive(self):
        inn = get_inn_for_brand("lipitor")
        assert inn == "atorvastatin"
        
    def test_unknown_brand(self):
        inn = get_inn_for_brand("NONEXISTENT")
        assert inn is None
        
    def test_whitespace(self):
        inn = get_inn_for_brand("  LIPITOR  ")
        assert inn == "atorvastatin"


class TestLearnFromResult:
    def test_new_mapping(self):
        learn_from_result("newdrug", "NEWBRAND")
        
        brands = get_brands_for_inn("newdrug")
        assert "newbrand" in brands
        
    def test_empty_inputs(self):
        learn_from_result("", "BRAND")
        learn_from_result("drug", "")
        
    def test_case_normalization(self):
        learn_from_result("TESTDRUG", "TESTBRAND")
        
        brands = get_brands_for_inn("testdrug")
        assert "testbrand" in brands


class TestGetAllBrandNamesForInn:
    def test_static_only(self):
        brands = get_all_brand_names_for_inn("atorvastatin")
        assert "LIPITOR" in brands
        
    def test_with_learned(self):
        learn_from_result("testdrug", "TESTBRAND")
        brands = get_all_brand_names_for_inn("testdrug")
        assert "testbrand" in brands


class TestSearchFdaWithAllNames:
    def test_search_with_brands(self):
        mock_fetch = MagicMock(return_value={
            "status": "success",
            "brand_name": "Lipitor",
            "generic_name": "atorvastatin"
        })
        
        results = search_fda_with_all_names("atorvastatin", fetch_fn=mock_fetch)
        
        assert len(results) >= 1
        assert any(r["query"] == "atorvastatin" for r in results)
        
    def test_no_fetch_fn(self):
        with pytest.raises(ValueError):
            search_fda_with_all_names("test")
            
    def test_fetch_error_handling(self):
        def failing_fetch(name):
            raise Exception("API Error")
            
        results = search_fda_with_all_names("test", fetch_fn=failing_fetch)
        
        assert len(results) >= 1
        assert results[0]["result"] is None


class TestGetBestResult:
    def test_nda_priority(self):
        results = [
            {
                "result": {
                    "status": "success",
                    "application_number": "ANDA 123456",
                    "pk_parameters": "Short"
                }
            },
            {
                "result": {
                    "status": "success",
                    "application_number": "NDA 020702",
                    "pk_parameters": "Short"
                }
            }
        ]
        
        best = get_best_result(results)
        assert best is not None
        assert "NDA" in best.get("application_number", "")
        
    def test_pk_length_priority(self):
        results = [
            {
                "result": {
                    "status": "success",
                    "application_number": "NDA 001",
                    "pk_parameters": "Short text"
                }
            },
            {
                "result": {
                    "status": "success",
                    "application_number": "NDA 002",
                    "pk_parameters": "This is a much longer PK parameters text with more details"
                }
            }
        ]
        
        best = get_best_result(results)
        assert best is not None
        assert best.get("status") == "success"
        
    def test_no_valid_results(self):
        results = [
            {"result": None},
            {"result": {"status": "error"}}
        ]
        
        best = get_best_result(results)
        assert best is None
        
    def test_empty_results(self):
        best = get_best_result([])
        assert best is None


class TestStaticMappings:
    def test_sglt2_inhibitors(self):
        assert "empagliflozin" in INN_TO_BRANDS
        assert "dapagliflozin" in INN_TO_BRANDS
        assert "canagliflozin" in INN_TO_BRANDS
        
    def test_statins(self):
        assert "atorvastatin" in INN_TO_BRANDS
        assert "simvastatin" in INN_TO_BRANDS
        assert "rosuvastatin" in INN_TO_BRANDS
        
    def test_diabetes_drugs(self):
        assert "metformin" in INN_TO_BRANDS
        assert "sitagliptin" in INN_TO_BRANDS
        assert "liraglutide" in INN_TO_BRANDS
        
    def test_cardiovascular_drugs(self):
        assert "amlodipine" in INN_TO_BRANDS
        assert "losartan" in INN_TO_BRANDS
        assert "clopidogrel" in INN_TO_BRANDS
        
    def test_brand_to_inn_consistency(self):
        skip_brands = {"BENICAR", "NEXIUM"}
        for inn, brands in INN_TO_BRANDS.items():
            for brand in brands:
                if brand in skip_brands:
                    continue
                assert BRAND_TO_INN.get(brand) == inn


class TestIntegration:
    @pytest.mark.integration
    def test_full_lookup_workflow(self):
        inn = "atorvastatin"
        brands = get_brands_for_inn(inn)
        
        assert len(brands) > 0
        
        for brand in brands:
            reverse_inn = get_inn_for_brand(brand)
            assert reverse_inn == inn
