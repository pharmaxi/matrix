"""Drug CL must not be populated from a kidney-function threshold."""

import pytest

from utils.pk_extractor import extract_pk_from_text


@pytest.mark.parametrize("text", [
    "Creatinine clearance is 15 mL/min.",
    "Creatinine\nclearance: 15 mL/min.",
    "Clearance of creatinine was 15 mL/min.",
    "CrCL is 15 mL/min.",
    "CLcr: 15 mL/min.",
    "eGFR >= 15 mL/min.",
    "GFR (CL) is 15 mL/min.",
    "Creatinine clearance (CL) is 15 mL/min.",
    "Estimated glomerular filtration rate (clearance) is 15 mL/min.",
    "CL (estimated GFR) is 15 mL/min.",
    "Clearance was reduced in patients with eGFR < 15 mL/min.",
    "CL is 15 mL/min/1.73 m2.",
])
def test_renal_function_is_not_drug_clearance(text):
    result = extract_pk_from_text(text)
    assert result["clearance"] == ""
    assert result["raw_snippet"] == text


@pytest.mark.parametrize(("text", "expected"), [
    ("Apparent oral clearance is 13.9 L/h.", "13.9 L/h"),
    ("Systemic clearance is 120 mL/min.", "120 mL/min"),
    ("Total clearance is approximately 0.8 L/h/kg.", "约 0.8 L/h/kg"),
    ("CL/F is 13.9 L/hours.", "13.9 L/hours"),
    ("Renal clearance of the drug is 20 mL/min.", "20 mL/min"),
    ("Oral clearance is 13.9 L/h in patients with eGFR >= 15 mL/min.",
     "13.9 L/h"),
    ("Creatinine clearance is 15 mL/min; drug clearance is 13.9 L/h.",
     "13.9 L/h"),
    ("Creatinine clearance is 15 mL/min and oral clearance is 13.9 L/h.",
     "13.9 L/h"),
])
def test_explicit_drug_clearance_survives_renal_context(text, expected):
    assert extract_pk_from_text(text)["clearance"] == expected


def test_suzetrigine_source_sentence_does_not_match_clinically_as_cl():
    # Exact excerpt from the already acquired FDA API clinical_pharmacology.
    text = (
        "No clinically significant differences in pharmacokinetics of "
        "suzetrigine and M6-SUZ were observed based on age (18-75 years), sex, "
        "body weight (44-126 kg), race, and renal impairment (eGFR ≥ 15 mL/min "
        "by CKD-EPI equation with adjustment for the body surface area)."
    )
    result = extract_pk_from_text(text)
    assert result["clearance"] == ""
    assert result["raw_snippet"] == text


def test_unit_before_table_values_does_not_guess_analyte_or_columns():
    text = (
        "Steady State Mean (CV%) Apparent Oral Clearance, L/hours "
        "13.9 (37.5%) NA. No clinically significant differences were observed "
        "in patients with eGFR ≥ 15 mL/min."
    )
    result = extract_pk_from_text(text)
    assert result["clearance"] == ""
    assert result["raw_snippet"] == text


def test_rejecting_renal_clearance_preserves_other_pk_and_raw_text():
    text = (
        "Cmax: 42.5 ng/mL. Tmax: 2.0 hours. t1/2 is 12.0 hours. "
        "AUC is 1,500.0 ng·h/mL. Protein binding is 95.0%. "
        "Creatinine clearance is 15 mL/min."
    )
    result = extract_pk_from_text(text)
    assert result["clearance"] == ""
    assert result["Cmax"] == "42.5 ng/mL"
    assert result["tmax"] == "2.0 hours"
    assert result["t1/2"] == "12.0 hours"
    assert result["AUC"] == "1500.0 ng·h/mL"
    assert result["protein_binding"] == "95.0 %"
    assert result["raw_snippet"] == text
