import pytest

from utils.pk_extractor import extract_pk_from_text, PK_FIELDS


class TestPKFieldsConstant:
    def test_pk_fields_has_8_entries(self):
        assert len(PK_FIELDS) == 8

    def test_pk_fields_contains_expected_names(self):
        expected = ("Cmax", "AUC", "tmax", "t1/2", "bioavailability",
                    "protein_binding", "clearance", "Vd")
        assert PK_FIELDS == expected

    def test_pk_fields_is_tuple(self):
        assert isinstance(PK_FIELDS, tuple)


class TestEmptyInput:
    def test_none_returns_empty_dict(self):
        assert extract_pk_from_text(None) == {}

    def test_empty_string_returns_empty_dict(self):
        assert extract_pk_from_text("") == {}

    def test_whitespace_only_returns_dict_with_empty_fields(self):
        result = extract_pk_from_text("   ")
        assert isinstance(result, dict)
        for field in PK_FIELDS:
            assert result[field] == ""


class TestCmaxExtraction:
    def test_cmax_pattern1(self):
        text = "Cmax: 42.5 ng/mL after oral administration"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "42.5 ng/mL"

    def test_cmax_pattern1_with_of(self):
        text = "Cmax of 100 ng/mL was observed"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "100 ng/mL"

    def test_cmax_pattern2(self):
        text = "The maximum plasma concentration is 78.3 ng/mL"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "78.3 ng/mL"

    def test_cmax_pattern3(self):
        text = "Peak plasma concentration is 55.0 ng/mL"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "55.0 ng/mL"

    def test_cmax_ug_ml(self):
        text = "Cmax: 12.5 μg/mL"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "12.5 μg/mL"


class TestTmaxExtraction:
    def test_tmax_pattern1(self):
        text = "Tmax: 2.5 hours after dosing"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "2.5 hours"

    def test_tmax_pattern1_with_within(self):
        text = "Tmax approximately within 3 h"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "约 3 h"

    def test_tmax_pattern2(self):
        text = "was attained within 1.5 hours"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "1.5 hours"

    def test_tmax_pattern3(self):
        text = "Time to maximum concentration is 4 hours"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "4 hours"

    def test_tmax_h_abbreviation(self):
        text = "Tmax: 6 h"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "6 h"


class TestT12Extraction:
    def test_t12_pattern1(self):
        text = "t1/2 is 12.5 hours"
        result = extract_pk_from_text(text)
        assert result["t1/2"] == "12.5 hours"

    def test_t12_pattern2(self):
        text = "The elimination half-life is 8.3 hours"
        result = extract_pk_from_text(text)
        assert result["t1/2"] == "8.3 hours"

    def test_t12_pattern3(self):
        text = "half-life of the drug is 6.0 hours"
        result = extract_pk_from_text(text)
        assert result["t1/2"] == "6.0 hours"

    def test_t12_days(self):
        text = "t1/2 is 2.5 days"
        result = extract_pk_from_text(text)
        assert result["t1/2"] == "2.5 days"

    def test_t12_with_special_char(self):
        text = "t½ is approximately 15.0 hours"
        result = extract_pk_from_text(text)
        assert result["t1/2"] == "约 15.0 hours"


class TestAUCExtraction:
    def test_auc_pattern1(self):
        text = "AUC is 1,234.5 ng·h/mL"
        result = extract_pk_from_text(text)
        assert result["AUC"] == "1234.5 ng·h/mL"

    def test_auc_pattern1_with_range(self):
        text = "AUC0-t is 567.8 ng·h/mL"
        result = extract_pk_from_text(text)
        assert result["AUC"] == "567.8 ng·h/mL"

    def test_auc_pattern2(self):
        text = "The area under the plasma concentration is 999.9 ng·h/mL"
        result = extract_pk_from_text(text)
        assert result["AUC"] == "999.9 ng·h/mL"

    def test_auc_asterisk_unit(self):
        text = "AUC is 500.0 ng*h/mL"
        result = extract_pk_from_text(text)
        assert result["AUC"] == "500.0 ng*h/mL"


class TestBioavailabilityExtraction:
    def test_bioavailability_pattern1(self):
        text = "Oral bioavailability is 85.0%"
        result = extract_pk_from_text(text)
        assert result["bioavailability"] == "85.0 %"

    def test_bioavailability_pattern1_absolute(self):
        text = "Absolute oral bioavailability is 42.5%"
        result = extract_pk_from_text(text)
        assert result["bioavailability"] == "42.5 %"

    def test_bioavailability_pattern2(self):
        text = "bioavailability of the drug 65.0%"
        result = extract_pk_from_text(text)
        assert result["bioavailability"] == "65.0 %"


class TestProteinBindingExtraction:
    def test_protein_binding_pattern1(self):
        text = "99.5% protein bound"
        result = extract_pk_from_text(text)
        assert result["protein_binding"] == "99.5 %"

    def test_protein_binding_pattern2(self):
        text = "Protein binding is 88.0%"
        result = extract_pk_from_text(text)
        assert result["protein_binding"] == "88.0 %"

    def test_protein_binding_pattern3(self):
        text = "is 75.0% protein bound"
        result = extract_pk_from_text(text)
        assert result["protein_binding"] == "75.0 %"

    def test_protein_binding_bound_to_plasma_proteins(self):
        text = "bound to plasma proteins is 92.0%"
        result = extract_pk_from_text(text)
        assert result["protein_binding"] == "92.0 %"


class TestClearanceExtraction:
    def test_clearance_pattern1(self):
        text = "Total clearance is 3.5 L/h"
        result = extract_pk_from_text(text)
        assert result["clearance"] == "3.5 L/h"

    def test_clearance_pattern1_ml_min(self):
        text = "Clearance is 120.0 mL/min"
        result = extract_pk_from_text(text)
        assert result["clearance"] == "120.0 mL/min"

    def test_clearance_pattern2(self):
        text = "CL is 5.2 L/h"
        result = extract_pk_from_text(text)
        assert result["clearance"] == "5.2 L/h"

    def test_clearance_l_h_kg(self):
        text = "clearance is 0.8 L/h/kg"
        result = extract_pk_from_text(text)
        assert result["clearance"] == "0.8 L/h/kg"


class TestVdExtraction:
    def test_vd_pattern1(self):
        text = "Volume of distribution is 50.0 L"
        result = extract_pk_from_text(text)
        assert result["Vd"] == "50.0 L"

    def test_vd_pattern1_apparent(self):
        text = "Apparent volume of distribution is 1.2 L/kg"
        result = extract_pk_from_text(text)
        assert result["Vd"] == "1.2 L/kg"

    def test_vd_pattern2(self):
        text = "Vd is 70.0 L"
        result = extract_pk_from_text(text)
        assert result["Vd"] == "70.0 L"

    def test_vdss(self):
        text = "Vdss is 35.5 L/kg"
        result = extract_pk_from_text(text)
        assert result["Vd"] == "35.5 L/kg"


class TestApproximatelyModifier:
    def test_cmax_approximately(self):
        text = "Cmax: approximately 200.0 ng/mL"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "约 200.0 ng/mL"

    def test_tmax_approximately(self):
        text = "Tmax: approximately 3.0 hours"
        result = extract_pk_from_text(text)
        assert result["tmax"] == "约 3.0 hours"

    def test_clearance_approximately(self):
        text = "Total clearance is approximately 4.5 L/h"
        result = extract_pk_from_text(text)
        assert result["clearance"] == "约 4.5 L/h"


class TestNoMatch:
    def test_no_pk_data_returns_empty_strings(self):
        text = "This drug is used for hypertension. Take with food."
        result = extract_pk_from_text(text)
        for field in PK_FIELDS:
            assert result[field] == ""

    def test_partial_match_only_found_fields(self):
        text = "Cmax: 50.0 ng/mL. No other PK data available."
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "50.0 ng/mL"
        assert result["AUC"] == ""
        assert result["tmax"] == ""


class TestMultiplePKFields:
    def test_all_fields_in_one_text(self):
        text = (
            "Cmax: 42.5 ng/mL. "
            "Tmax: 2.0 hours. "
            "t1/2 is 12.0 hours. "
            "AUC is 1,500.0 ng·h/mL. "
            "Oral bioavailability is 85.0%. "
            "Protein binding is 95.0%. "
            "Total clearance is 3.5 L/h. "
            "Volume of distribution is 50.0 L."
        )
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "42.5 ng/mL"
        assert result["tmax"] == "2.0 hours"
        assert result["t1/2"] == "12.0 hours"
        assert result["AUC"] == "1500.0 ng·h/mL"
        assert result["bioavailability"] == "85.0 %"
        assert result["protein_binding"] == "95.0 %"
        assert result["clearance"] == "3.5 L/h"
        assert result["Vd"] == "50.0 L"


class TestMaxChars:
    def test_max_chars_truncation(self):
        padding = "x" * 500
        text = padding + "Cmax: 99.9 ng/mL"
        result = extract_pk_from_text(text, max_chars=100)
        assert result["Cmax"] == ""

    def test_max_chars_large_enough(self):
        padding = "x" * 50
        text = padding + "Cmax: 99.9 ng/mL"
        result = extract_pk_from_text(text, max_chars=500)
        assert result["Cmax"] == "99.9 ng/mL"

    def test_default_max_chars(self):
        text = "Cmax: 10.0 ng/mL"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "10.0 ng/mL"


class TestRawSnippet:
    def test_raw_snippet_included(self):
        text = "Cmax: 42.5 ng/mL after dosing"
        result = extract_pk_from_text(text)
        assert "raw_snippet" in result
        assert result["raw_snippet"] == text

    def test_raw_snippet_truncated_at_2000(self):
        text = "A" * 3000 + "Cmax: 42.5 ng/mL"
        result = extract_pk_from_text(text)
        assert len(result["raw_snippet"]) == 2000

    def test_raw_snippet_empty_text(self):
        result = extract_pk_from_text("")
        assert result == {}


class TestDictKeys:
    def test_result_has_all_expected_keys(self):
        text = "Some text without PK data"
        result = extract_pk_from_text(text)
        expected_keys = set(PK_FIELDS) | {"raw_snippet"}
        assert set(result.keys()) == expected_keys
