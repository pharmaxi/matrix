"""
Unit tests for quality_scorer.py v2

Test coverage:
- Score always in 0-100 range
- More data sources = higher score (coverage bonus)
- Authoritative sources (FDA/EMA) contribute more than secondary sources
- Empty data gets low score
- Full data from multiple sources gets high score
- Data freshness scoring
- Cross-source consistency scoring
- Authority-weighted vs simple average
- Quality bands (H/M/L)
- Source authority tiers
"""

import pytest
import time
from unittest.mock import patch, MagicMock

from quality_scorer import (
    QualityScorer,
    ScoreResult,
    BatchScoreResult,
    _grade_from_score,
    _band_from_score,
    _generate_recommendations,
    _calculate_data_freshness,
    _calculate_cross_source_consistency,
    _calculate_coverage_bonus,
    get_quality_scorer,
    SOURCE_AUTHORITY_TIERS,
    DEFAULT_AUTHORITY_WEIGHT,
)
from data_quality_validator import (
    ValidationResult,
    ValidationIssue,
    DATASOURCE_SCHEMAS,
)


FDA_DRUGS_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "FDA",
    "products": [
        {
            "brand_name": "Farxiga",
            "generic_name": "DAPAGLIFLOZIN",
            "manufacturer": "AstraZeneca",
            "route": "ORAL",
            "pk_parameters": "Bioavailability 78%, Tmax 2h...",
        }
    ],
    "brand_name": "Farxiga",
    "generic_name": "DAPAGLIFLOZIN PROpanediol",
    "manufacturer": "AstraZeneca Pharmaceuticals LP",
    "application_number": "NDA202293",
    "pk_parameters": "12.3 Pharmacokinetics detailed section content here",
    "clinical_pharmacology": "12 CLINICAL PHARMACOLOGY detailed content here",
    "indications": "Type 2 diabetes mellitus indication details",
    "pk_parsed": {"Cmax": "25.4 ng/mL", "AUC": "180 ng*h/mL", "tmax": "2 hours", "t1/2": "12.9 hours", "bioavailability": "78%"},
    "start_time": time.time() - 30,
    "end_time": time.time(),
}

FDA_DRUGS_ERROR_DATA = {
    "status": "error",
    "drug_name": "test_drug",
    "source": "FDA",
    "error": "HTTP 500 Internal Server Error",
    "error_detail": "Connection timeout",
}

FDA_DRUGS_NOT_FOUND_DATA = {
    "status": "not_found",
    "drug_name": "obscure_drug",
    "source": "FDA",
}

EMA_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "EMA",
    "products": [
        {
            "product_name": "Forxiga",
            "active_substance": "dapagliflozin",
            "authorisation_status": "authorised",
        }
    ],
    "total_count": 5,
    "note": "Found 5 products matching the search criteria",
}

PUBMED_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "PubMed",
    "articles": [
        {
            "pmid": "12345678",
            "title": "Dapagliflozin bioequivalence study review and analysis",
            "authors": "Smith J, Doe A",
            "journal": "Clin Pharmacol",
            "abstract": "This study evaluates the bioequivalence of dapagliflozin formulations in healthy volunteers",
            "publication_date": "2025-06-15",
        }
    ],
    "count": 1,
    "search_term": "dapagliflozin bioequivalence",
}

CDE_REFLISTED_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "metformin",
    "source": "CDE参比制剂",
    "reference_drugs": [
        {"drug_name": "盐酸二甲双胍片", "specification": "0.25g", "holder": "某制药"}
    ],
    "total_count": 23,
    "exact_count": 23,
    "approximate_count": 0,
    "note": "三源查询完成：共找到23条记录",
}

PMDA_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "PMDA",
    "products": [
        {
            "product_name": "Forxiga",
            "active_substance": "dapagliflozin",
        }
    ],
    "note": "Found product information",
}

DAILYMED_SUCCESS_DATA = {
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "DailyMed",
    "products": [{"brand_name": "Farxiga"}],
    "label_content": "A" * 100,
    "note": "Label found",
}

_MINIMAL_PIPELINE = {"status": "success"}


class TestScoreAlwaysInRange:
    def test_success_score_in_range(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert 0 <= result.score <= 100

    def test_error_score_is_zero(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.score == 0.0

    def test_not_found_score_is_negative(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        assert result.score == -1.0

    def test_batch_score_in_range(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "ema": EMA_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001")
        assert 0 <= result.overall_score <= 100

    def test_empty_pipeline_score_is_zero(self):
        scorer = QualityScorer()
        result = scorer.score_all({}, task_id="T002")
        assert result.overall_score == 0.0

    def test_all_sub_scores_in_range(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        for attr in ["completeness", "accuracy", "consistency", "timeliness",
                      "pk_completeness", "be_design", "citation_traceability",
                      "data_freshness"]:
            val = getattr(result, attr)
            assert 0 <= val <= 100, f"{attr}={val} not in [0, 100]"


class TestMoreSourcesHigherScore:
    def test_single_source_vs_multiple_sources(self):
        scorer = QualityScorer()
        single = scorer.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA},
            task_id="T_SINGLE",
        )
        scorer2 = QualityScorer()
        multiple = scorer2.score_all(
            {
                "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
                "ema": EMA_SUCCESS_DATA,
                "pubmed": PUBMED_SUCCESS_DATA,
            },
            task_id="T_MULTI",
        )
        assert multiple.overall_score >= single.overall_score

    def test_coverage_bonus_increases_with_sources(self):
        assert _calculate_coverage_bonus(1, 12) < _calculate_coverage_bonus(5, 12)
        assert _calculate_coverage_bonus(5, 12) < _calculate_coverage_bonus(10, 12)

    def test_coverage_bonus_max_at_high_count(self):
        bonus_10 = _calculate_coverage_bonus(10, 12)
        bonus_12 = _calculate_coverage_bonus(12, 12)
        assert bonus_10 > 0
        assert bonus_12 >= bonus_10

    def test_coverage_bonus_zero_at_zero(self):
        assert _calculate_coverage_bonus(0, 12) == 0.0


class TestAuthoritativeSourcesContributeMore:
    def test_fda_has_higher_authority_than_pubmed(self):
        assert SOURCE_AUTHORITY_TIERS["fda_drugs"] > SOURCE_AUTHORITY_TIERS["pubmed"]

    def test_ema_has_higher_authority_than_dailymed(self):
        assert SOURCE_AUTHORITY_TIERS["ema"] > SOURCE_AUTHORITY_TIERS["dailymed"]

    def test_authority_weighted_differs_from_simple_avg(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "pubmed": PUBMED_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T_AUTH")
        fda_result = result.sources["fda_drugs"]
        pubmed_result = result.sources["pubmed"]
        if fda_result.score != pubmed_result.score:
            simple_avg = (fda_result.score + pubmed_result.score) / 2
            assert result.authority_weighted_score != simple_avg

    def test_fda_only_score_higher_weight_than_pubmed_only(self):
        scorer1 = QualityScorer()
        fda_only = scorer1.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA},
            task_id="T_FDA",
        )
        scorer2 = QualityScorer()
        pubmed_only = scorer2.score_all(
            {"pubmed": PUBMED_SUCCESS_DATA},
            task_id="T_PUBMED",
        )
        fda_src = fda_only.sources.get("fda_drugs")
        pubmed_src = pubmed_only.sources.get("pubmed")
        if fda_src and pubmed_src and fda_src.score > 0 and pubmed_src.score > 0:
            assert fda_src.source_authority > pubmed_src.source_authority

    def test_source_authority_recorded_in_result(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.source_authority == 1.5

    def test_pubmed_authority_is_default(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("pubmed", PUBMED_SUCCESS_DATA)
        assert result.source_authority == 1.0

    def test_unknown_source_gets_default_authority(self):
        scorer = QualityScorer()
        data = {"status": "error", "drug_name": "test", "source": "X"}
        result = scorer.score_datasource("unknown_source", data)
        assert result.source_authority == DEFAULT_AUTHORITY_WEIGHT


class TestEmptyDataGetsLowScore:
    def test_error_data_score_zero(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.score == 0.0
        assert result.data_status == "error"

    def test_not_found_data_score_negative(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        assert result.score == -1.0
        assert result.data_status == "not_found"

    def test_empty_pipeline_overall_zero(self):
        scorer = QualityScorer()
        result = scorer.score_all({}, task_id="T_EMPTY")
        assert result.overall_score == 0.0
        assert result.effective_sources == 0

    def test_all_error_pipeline_overall_zero(self):
        scorer = QualityScorer()
        result = scorer.score_all(
            {"fda_drugs": FDA_DRUGS_ERROR_DATA, "ema": FDA_DRUGS_ERROR_DATA},
            task_id="T_ALL_ERR",
        )
        assert result.overall_score == 0.0

    def test_minimal_success_data_low_score(self):
        scorer = QualityScorer()
        minimal = {
            "status": "success",
            "drug_name": "test",
            "source": "FDA",
        }
        result = scorer.score_datasource("fda_drugs", minimal)
        assert result.score < 60


class TestFullDataMultipleSourcesHighScore:
    def test_full_data_high_score(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.score >= 60

    def test_multiple_sources_higher_than_single(self):
        scorer1 = QualityScorer()
        single = scorer1.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA},
            task_id="T1",
        )
        scorer2 = QualityScorer()
        multi = scorer2.score_all(
            {
                "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
                "ema": EMA_SUCCESS_DATA,
                "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
                "pubmed": PUBMED_SUCCESS_DATA,
                "pmda": PMDA_SUCCESS_DATA,
            },
            task_id="T2",
        )
        assert multi.overall_score >= single.overall_score

    def test_rich_pipeline_gets_high_band(self):
        scorer = QualityScorer()
        result = scorer.score_all(
            {
                "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
                "ema": EMA_SUCCESS_DATA,
                "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
                "pubmed": PUBMED_SUCCESS_DATA,
                "pmda": PMDA_SUCCESS_DATA,
            },
            task_id="T_RICH",
        )
        assert result.quality_band in ("H", "M")


class TestDataFreshness:
    def test_recent_data_high_freshness(self):
        data = {"status": "success", "start_time": time.time() - 60}
        freshness = _calculate_data_freshness(data)
        assert freshness >= 90

    def test_old_data_low_freshness(self):
        data = {"status": "success", "start_time": time.time() - 86400 * 365 * 5}
        freshness = _calculate_data_freshness(data)
        assert freshness < 50

    def test_no_timestamp_zero_freshness(self):
        data = {"status": "success"}
        freshness = _calculate_data_freshness(data)
        assert freshness == 0.0

    def test_non_dict_zero_freshness(self):
        freshness = _calculate_data_freshness("not a dict")
        assert freshness == 0.0

    def test_iso_date_string_freshness(self):
        data = {"status": "success", "publication_date": "2026-05-20"}
        freshness = _calculate_data_freshness(data)
        assert freshness > 0

    def test_freshness_recorded_in_score_result(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert isinstance(result.data_freshness, float)
        assert result.data_freshness >= 0


class TestCrossSourceConsistency:
    def test_consistent_data_high_score(self):
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "ema": EMA_SUCCESS_DATA,
        }
        results = {
            "fda_drugs": ScoreResult(source_id="fda_drugs", score=80, data_status="success"),
            "ema": ScoreResult(source_id="ema", score=75, data_status="success"),
        }
        consistency = _calculate_cross_source_consistency(pipeline_data, results)
        assert consistency > 0

    def test_single_source_zero_consistency(self):
        pipeline_data = {"fda_drugs": FDA_DRUGS_SUCCESS_DATA}
        results = {
            "fda_drugs": ScoreResult(source_id="fda_drugs", score=80, data_status="success"),
        }
        consistency = _calculate_cross_source_consistency(pipeline_data, results)
        assert consistency == 0.0

    def test_inconsistent_drug_names_lower_consistency(self):
        pipeline_data = {
            "fda_drugs": {"status": "success", "drug_name": "dapagliflozin", "source": "FDA"},
            "ema": {"status": "success", "drug_name": "completely_different_drug", "source": "EMA"},
        }
        results = {
            "fda_drugs": ScoreResult(source_id="fda_drugs", score=80, data_status="success"),
            "ema": ScoreResult(source_id="ema", score=75, data_status="success"),
        }
        consistency = _calculate_cross_source_consistency(pipeline_data, results)
        assert consistency < 100

    def test_consistency_recorded_in_batch(self):
        scorer = QualityScorer()
        result = scorer.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA, "ema": EMA_SUCCESS_DATA},
            task_id="T_CROSS",
        )
        assert isinstance(result.cross_source_consistency, float)
        assert 0 <= result.cross_source_consistency <= 100


class TestQualityBands:
    @pytest.mark.parametrize(
        "score,expected_band",
        [
            (95.0, "H"),
            (70.0, "H"),
            (69.9, "M"),
            (50.0, "M"),
            (40.0, "M"),
            (39.9, "L"),
            (20.0, "L"),
            (0.0, "L"),
        ],
    )
    def test_band_from_score(self, score, expected_band):
        assert _band_from_score(score) == expected_band

    def test_batch_has_quality_band(self):
        scorer = QualityScorer()
        result = scorer.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA},
            task_id="T_BAND",
        )
        assert result.quality_band in ("H", "M", "L")

    def test_high_score_gets_h_band(self):
        with patch.object(QualityScorer, "score_datasource") as mock:
            mock.return_value = ScoreResult(
                source_id="fda_drugs", score=90.0, data_status="success",
                source_authority=1.5,
            )
            scorer = QualityScorer()
            result = scorer.score_all({"fda_drugs": _MINIMAL_PIPELINE}, task_id="T_H")
            assert result.quality_band == "H"

    def test_low_score_gets_l_band(self):
        with patch.object(QualityScorer, "score_datasource") as mock:
            mock.return_value = ScoreResult(
                source_id="fda_drugs", score=20.0, data_status="success",
                source_authority=1.5,
            )
            scorer = QualityScorer()
            result = scorer.score_all({"fda_drugs": _MINIMAL_PIPELINE}, task_id="T_L")
            assert result.quality_band == "L"


class TestGradeFromScore:
    @pytest.mark.parametrize(
        "score,grade",
        [
            (100.0, "A"),
            (85.0, "A"),
            (84.9, "B"),
            (70.0, "B"),
            (69.9, "C"),
            (55.0, "C"),
            (54.9, "D"),
            (40.0, "D"),
            (39.9, "E"),
            (20.0, "E"),
            (19.9, "F"),
            (0.0, "F"),
        ],
    )
    def test_grade_boundaries(self, score, grade):
        assert _grade_from_score(score) == grade


class TestAuthorityWeightedScore:
    def test_authority_weighted_recorded(self):
        scorer = QualityScorer()
        result = scorer.score_all(
            {"fda_drugs": FDA_DRUGS_SUCCESS_DATA, "ema": EMA_SUCCESS_DATA},
            task_id="T_AW",
        )
        assert isinstance(result.authority_weighted_score, float)
        assert 0 <= result.authority_weighted_score <= 100

    def test_authority_weighted_favors_authoritative(self):
        with patch.object(QualityScorer, "score_datasource") as mock:
            mock.side_effect = [
                ScoreResult(source_id="fda_drugs", score=80.0, data_status="success",
                            source_authority=1.5),
                ScoreResult(source_id="pubmed", score=80.0, data_status="success",
                            source_authority=1.0),
            ]
            scorer = QualityScorer()
            result = scorer.score_all(
                {"fda_drugs": _MINIMAL_PIPELINE, "pubmed": _MINIMAL_PIPELINE},
                task_id="T_AW_FAVOR",
            )
            assert result.authority_weighted_score == 80.0


class TestCoverageBonus:
    def test_coverage_bonus_increases_with_count(self):
        assert _calculate_coverage_bonus(1, 12) < _calculate_coverage_bonus(5, 12)
        assert _calculate_coverage_bonus(5, 12) < _calculate_coverage_bonus(10, 12)

    def test_coverage_bonus_zero_at_zero(self):
        assert _calculate_coverage_bonus(0, 12) == 0.0

    def test_zero_total_returns_zero(self):
        assert _calculate_coverage_bonus(5, 0) == 0.0

    def test_coverage_bonus_positive_for_any_source(self):
        assert _calculate_coverage_bonus(1, 12) > 0

    def test_coverage_bonus_capped(self):
        assert _calculate_coverage_bonus(20, 12) <= 20.0


class TestBatchScoreResultNewFields:
    def test_has_authority_weighted_score(self):
        result = BatchScoreResult()
        assert hasattr(result, "authority_weighted_score")

    def test_has_cross_source_consistency(self):
        result = BatchScoreResult()
        assert hasattr(result, "cross_source_consistency")

    def test_has_data_freshness(self):
        result = BatchScoreResult()
        assert hasattr(result, "data_freshness")

    def test_has_coverage_bonus(self):
        result = BatchScoreResult()
        assert hasattr(result, "coverage_bonus")

    def test_has_quality_band(self):
        result = BatchScoreResult()
        assert hasattr(result, "quality_band")


class TestScoreResultNewFields:
    def test_has_source_authority(self):
        result = ScoreResult(source_id="test")
        assert hasattr(result, "source_authority")
        assert result.source_authority == 1.0

    def test_has_data_freshness(self):
        result = ScoreResult(source_id="test")
        assert hasattr(result, "data_freshness")
        assert result.data_freshness == 0.0


class TestGenerateRecommendations:
    def test_authority_missing_recommendation(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs", score=0.0, data_status="error",
                source_authority=1.5,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("权威" in r for r in recs)

    def test_no_issues_returns_good_message(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs", score=85.0, completeness=85.0,
                data_status="success",
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("良好" in r for r in recs)


class TestSourceAuthorityTiers:
    def test_tier1_authority(self):
        tier1 = ["fda_drugs", "fda_guidance", "fda_review", "ema"]
        for sid in tier1:
            assert SOURCE_AUTHORITY_TIERS[sid] == 1.5, f"{sid} should be tier 1"

    def test_tier2_authority(self):
        tier2 = ["pmda", "nmpa", "cde_reflisted", "cde_consistency", "ich_m13a"]
        for sid in tier2:
            assert SOURCE_AUTHORITY_TIERS[sid] == 1.2, f"{sid} should be tier 2"

    def test_tier3_authority(self):
        tier3 = ["pubmed", "dailymed", "cde_trials"]
        for sid in tier3:
            assert SOURCE_AUTHORITY_TIERS[sid] == 1.0, f"{sid} should be tier 3"

    def test_tier1_greater_than_tier2(self):
        assert SOURCE_AUTHORITY_TIERS["fda_drugs"] > SOURCE_AUTHORITY_TIERS["pmda"]

    def test_tier2_greater_than_tier3(self):
        assert SOURCE_AUTHORITY_TIERS["pmda"] > SOURCE_AUTHORITY_TIERS["pubmed"]


class TestGetScoreSummaryNewFields:
    def test_summary_includes_authority(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert "source_authority" in summary["fda_drugs"]
        assert summary["fda_drugs"]["source_authority"] == 1.5

    def test_summary_includes_freshness(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert "data_freshness" in summary["fda_drugs"]
