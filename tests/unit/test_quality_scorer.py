"""
Unit tests for quality_scorer.py

Test coverage:
- QualityScorer initialization
- score_datasource() - success result for fda_drugs
- score_datasource() - error result
- score_datasource() - not_found result
- score_datasource() - quality_score recording to health monitor
- score_all() - batch scoring with multiple data sources
- score_all() - quality grade calculation (A/B/C/D/E/F)
- get_score_history() - retrieving score history for a source
- get_score_summary() - summary of all scored sources
- _grade_from_score() helper function
- _generate_recommendations() - recommendations for low quality sources
- Singleton get_quality_scorer()
- Integration: score_datasource records to SourceHealthMonitor
"""

import pytest
import time
import threading
from unittest.mock import patch, MagicMock, PropertyMock

from quality_scorer import (
    QualityScorer,
    ScoreResult,
    BatchScoreResult,
    _grade_from_score,
    _generate_recommendations,
    get_quality_scorer,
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
    "pk_parsed": {"Cmax": "25.4 ng/mL", "AUC": "180 ng·h/mL", "tmax": "2 hours", "t1/2": "12.9 hours", "bioavailability": "78%"},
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


class TestQualityScorerInit:
    def test_init_creates_empty_history(self):
        scorer = QualityScorer()
        assert scorer._history == {}

    def test_init_creates_lock(self):
        scorer = QualityScorer()
        assert isinstance(scorer._lock, type(threading.Lock()))

    def test_init_gets_health_monitor(self):
        scorer = QualityScorer()
        assert scorer._monitor is not None


class TestScoreDatasourceSuccess:
    def test_fda_drugs_success_returns_score_result(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert isinstance(result, ScoreResult)
        assert result.source_id == "fda_drugs"
        assert result.data_status == "success"
        assert result.score > 0

    def test_fda_drugs_success_completeness(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.completeness > 0

    def test_fda_drugs_success_accuracy(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.accuracy > 0

    def test_fda_drugs_success_consistency(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.consistency >= 0

    def test_fda_drugs_success_timeliness(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.timeliness >= 0

    def test_fda_drugs_success_scoring_time_recorded(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.scoring_time_ms >= 0

    def test_fda_drugs_success_scored_at_recorded(self):
        before = time.time()
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        after = time.time()
        assert before <= result.scored_at <= after

    def test_fda_drugs_success_is_valid_for_high_score(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert result.is_valid is True

    def test_fda_drugs_success_top_issues_is_list(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert isinstance(result.top_issues, list)

    def test_fda_drugs_success_missing_fields_is_list(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        assert isinstance(result.missing_fields, list)

    def test_result_recorded_in_history(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs")
        assert len(history) == 1
        assert history[0]["source_id"] == "fda_drugs"


class TestScoreDatasourceError:
    def test_error_result_score_is_zero(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.score == 0.0

    def test_error_result_data_status(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.data_status == "error"

    def test_error_result_is_valid_false(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.is_valid is False

    def test_error_result_has_issues(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        assert result.issues_count > 0

    def test_error_result_recorded_in_history(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        history = scorer.get_score_history("fda_drugs")
        assert len(history) == 1
        assert history[0]["data_status"] == "error"


class TestScoreDatasourceNotFound:
    def test_not_found_result_score_is_negative(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        assert result.score == -1.0

    def test_not_found_result_data_status(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        assert result.data_status == "not_found"

    def test_not_found_result_is_valid_false(self):
        scorer = QualityScorer()
        result = scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        assert result.is_valid is False


class TestScoreDatasourceQualityScoreRecording:
    def test_success_records_quality_score_to_monitor(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        mock_monitor.record_query.assert_called_once()
        call_kwargs = mock_monitor.record_query.call_args
        assert call_kwargs.kwargs.get("source_id") == "fda_drugs" or call_kwargs[0][0] == "fda_drugs"
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["quality_score"] > 0
        else:
            assert call_kwargs[0][4] > 0

    def test_error_records_negative_quality_score(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        call_kwargs = mock_monitor.record_query.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["quality_score"] == -1.0
        else:
            assert call_kwargs[0][4] == -1.0

    def test_not_found_records_negative_quality_score(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_NOT_FOUND_DATA)
        call_kwargs = mock_monitor.record_query.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["quality_score"] == -1.0
        else:
            assert call_kwargs[0][4] == -1.0

    def test_records_status_from_data(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        call_kwargs = mock_monitor.record_query.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["status"] == "success"
        else:
            assert call_kwargs[0][1] == "success"

    def test_records_duration_from_start_end_time(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        start = 1000.0
        end = 1002.5
        data = dict(FDA_DRUGS_SUCCESS_DATA, start_time=start, end_time=end)
        scorer.score_datasource("fda_drugs", data)
        call_kwargs = mock_monitor.record_query.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["duration_ms"] == pytest.approx(2500.0, rel=0.01)
        else:
            assert call_kwargs[0][2] == pytest.approx(2500.0, rel=0.01)

    def test_records_zero_duration_without_timestamps(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        data = {k: v for k, v in FDA_DRUGS_SUCCESS_DATA.items() if k not in ("start_time", "end_time")}
        scorer.score_datasource("fda_drugs", data)
        call_kwargs = mock_monitor.record_query.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["duration_ms"] == 0.0
        else:
            assert call_kwargs[0][2] == 0.0


class TestScoreAll:
    def test_batch_scoring_multiple_sources(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
            "ema": EMA_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001", drug_name="dapagliflozin")
        assert isinstance(result, BatchScoreResult)
        assert "fda_drugs" in result.sources
        assert "cde_reflisted" in result.sources
        assert "ema" in result.sources

    def test_batch_scoring_overall_score(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001", drug_name="metformin")
        assert result.overall_score > 0

    def test_batch_scoring_effective_sources(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "fda_drugs_err": FDA_DRUGS_ERROR_DATA,
            "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001", drug_name="test")
        assert result.effective_sources >= 2

    def test_batch_scoring_total_sources(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001")
        assert result.total_sources == len(DATASOURCE_SCHEMAS)

    def test_batch_scoring_valid_sources(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T001")
        assert result.valid_sources >= 0

    def test_batch_scoring_task_id(self):
        scorer = QualityScorer()
        pipeline_data = {"fda_drugs": FDA_DRUGS_SUCCESS_DATA}
        result = scorer.score_all(pipeline_data, task_id="T999")
        assert result.task_id == "T999"

    def test_batch_scoring_drug_name(self):
        scorer = QualityScorer()
        pipeline_data = {"fda_drugs": FDA_DRUGS_SUCCESS_DATA}
        result = scorer.score_all(pipeline_data, drug_name="empagliflozin")
        assert result.drug_name == "empagliflozin"

    def test_batch_scoring_drug_name_from_pipeline_data(self):
        scorer = QualityScorer()
        pipeline_data = {
            "drug_name": "sitagliptin",
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data)
        assert result.drug_name == "sitagliptin"

    def test_batch_scoring_with_error_and_not_found(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "ema": FDA_DRUGS_ERROR_DATA,
            "pmda": FDA_DRUGS_NOT_FOUND_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T002")
        assert result.sources["ema"].data_status == "error"
        assert result.sources["pmda"].data_status == "not_found"
        assert result.effective_sources == 1

    def test_batch_scoring_no_data(self):
        scorer = QualityScorer()
        result = scorer.score_all({}, task_id="T003")
        assert result.overall_score == 0.0
        assert result.effective_sources == 0
        assert len(result.sources) == 0

    def test_batch_scoring_with_nested_data_key(self):
        scorer = QualityScorer()
        pipeline_data = {
            "data": {
                "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            }
        }
        result = scorer.score_all(pipeline_data, task_id="T004")
        assert "fda_drugs" in result.sources

    def test_batch_scoring_recommendations(self):
        scorer = QualityScorer()
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
        }
        result = scorer.score_all(pipeline_data, task_id="T005")
        assert isinstance(result.recommendations, list)
        assert len(result.recommendations) > 0


class TestScoreAllQualityGrade:
    @pytest.mark.parametrize(
        "score,expected_grade",
        [
            (95.0, "A"),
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
    def test_grade_from_score(self, score, expected_grade):
        assert _grade_from_score(score) == expected_grade

    def test_batch_grade_a(self):
        scorer = QualityScorer()
        with patch.object(scorer, "score_datasource") as mock_score:
            mock_score.return_value = ScoreResult(
                source_id="fda_drugs",
                score=95.0,
                completeness=95.0,
                accuracy=95.0,
                consistency=95.0,
                timeliness=95.0,
                is_valid=True,
                data_status="success",
            )
            result = scorer.score_all({"fda_drugs": {"status": "success"}}, task_id="T_GRADE_A")
            assert result.quality_grade == "A"

    def test_batch_grade_f(self):
        scorer = QualityScorer()
        with patch.object(scorer, "score_datasource") as mock_score:
            mock_score.return_value = ScoreResult(
                source_id="fda_drugs",
                score=10.0,
                completeness=10.0,
                accuracy=10.0,
                consistency=10.0,
                timeliness=10.0,
                is_valid=False,
                data_status="success",
            )
            result = scorer.score_all({"fda_drugs": {"status": "success"}}, task_id="T_GRADE_F")
            assert result.quality_grade == "F"

    def test_batch_grade_no_success_sources(self):
        scorer = QualityScorer()
        with patch.object(scorer, "score_datasource") as mock_score:
            mock_score.return_value = ScoreResult(
                source_id="fda_drugs",
                score=0.0,
                data_status="error",
                is_valid=False,
            )
            result = scorer.score_all({"fda_drugs": {"status": "error"}}, task_id="T_GRADE_NONE")
            assert result.overall_score == 0.0
            assert result.quality_grade == "F"


class TestGetScoreHistory:
    def test_empty_history(self):
        scorer = QualityScorer()
        history = scorer.get_score_history("fda_drugs")
        assert history == []

    def test_single_entry(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs")
        assert len(history) == 1
        assert history[0]["source_id"] == "fda_drugs"

    def test_multiple_entries(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs")
        assert len(history) == 3

    def test_limit_parameter(self):
        scorer = QualityScorer()
        for _ in range(5):
            scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs", limit=3)
        assert len(history) == 3

    def test_returns_dicts(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs")
        assert isinstance(history[0], dict)
        assert "score" in history[0]
        assert "source_id" in history[0]

    def test_different_sources_tracked_separately(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("cde_reflisted", CDE_REFLISTED_SUCCESS_DATA)
        fda_history = scorer.get_score_history("fda_drugs")
        cde_history = scorer.get_score_history("cde_reflisted")
        assert len(fda_history) == 1
        assert len(cde_history) == 1
        assert fda_history[0]["source_id"] == "fda_drugs"
        assert cde_history[0]["source_id"] == "cde_reflisted"

    def test_history_capped_at_100(self):
        scorer = QualityScorer()
        for _ in range(110):
            scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        history = scorer.get_score_history("fda_drugs", limit=200)
        assert len(history) == 100


class TestGetScoreSummary:
    def test_empty_summary(self):
        scorer = QualityScorer()
        summary = scorer.get_score_summary()
        assert summary == {}

    def test_single_source_summary(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert "fda_drugs" in summary
        assert summary["fda_drugs"]["source_id"] == "fda_drugs"
        assert summary["fda_drugs"]["latest_score"] > 0
        assert summary["fda_drugs"]["latest_status"] == "success"

    def test_multiple_sources_summary(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("cde_reflisted", CDE_REFLISTED_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert "fda_drugs" in summary
        assert "cde_reflisted" in summary

    def test_summary_display_name(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert summary["fda_drugs"]["display_name"] == "FDA openFDA"

    def test_summary_avg_score(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert summary["fda_drugs"]["avg_score"] > 0

    def test_summary_total_scores(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert summary["fda_drugs"]["total_scores"] == 2

    def test_summary_avg_score_excludes_error(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        summary = scorer.get_score_summary()
        assert summary["fda_drugs"]["avg_score"] > 0

    def test_summary_latest_scored_at(self):
        before = time.time()
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        summary = scorer.get_score_summary()
        assert summary["fda_drugs"]["latest_scored_at"] >= before


class TestGradeFromScore:
    @pytest.mark.parametrize(
        "score,grade",
        [
            (100.0, "A"),
            (85.0, "A"),
            (84.999, "B"),
            (70.0, "B"),
            (69.999, "C"),
            (55.0, "C"),
            (54.999, "D"),
            (40.0, "D"),
            (39.999, "E"),
            (20.0, "E"),
            (19.999, "F"),
            (0.0, "F"),
            (-1.0, "F"),
        ],
    )
    def test_grade_boundaries(self, score, grade):
        assert _grade_from_score(score) == grade


class TestGenerateRecommendations:
    def test_no_issues_returns_good_message(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=85.0,
                completeness=85.0,
                data_status="success",
                is_valid=True,
            ),
        }
        recs = _generate_recommendations(sources)
        assert len(recs) == 1
        assert "良好" in recs[0]

    def test_low_score_source(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=30.0,
                data_status="success",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("偏低" in r for r in recs)

    def test_error_source(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=0.0,
                data_status="error",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("失败" in r for r in recs)

    def test_missing_pk_fields(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=50.0,
                data_status="success",
                is_valid=False,
                missing_fields=["pk_parameters"],
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("PK" in r for r in recs)

    def test_low_completeness(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=40.0,
                completeness=30.0,
                data_status="success",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("完整性" in r for r in recs)

    def test_mixed_sources(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=85.0,
                data_status="success",
                is_valid=True,
            ),
            "ema": ScoreResult(
                source_id="ema",
                score=0.0,
                data_status="error",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("失败" in r for r in recs)

    def test_display_name_from_schema(self):
        sources = {
            "fda_drugs": ScoreResult(
                source_id="fda_drugs",
                score=30.0,
                data_status="success",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("FDA" in r for r in recs)

    def test_unknown_source_uses_id(self):
        sources = {
            "unknown_source": ScoreResult(
                source_id="unknown_source",
                score=30.0,
                data_status="success",
                is_valid=False,
            ),
        }
        recs = _generate_recommendations(sources)
        assert any("unknown_source" in r for r in recs)


class TestGetQualityScorerSingleton:
    def test_returns_quality_scorer_instance(self):
        import quality_scorer
        quality_scorer._scorer = None
        scorer = get_quality_scorer()
        assert isinstance(scorer, QualityScorer)

    def test_singleton_returns_same_instance(self):
        import quality_scorer
        quality_scorer._scorer = None
        scorer1 = get_quality_scorer()
        scorer2 = get_quality_scorer()
        assert scorer1 is scorer2

    def test_singleton_thread_safety(self):
        import quality_scorer
        quality_scorer._scorer = None
        results = []

        def get_scorer():
            results.append(get_quality_scorer())

        threads = [threading.Thread(target=get_scorer) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert all(r is results[0] for r in results)


class TestIntegrationScoreDatasourceRecordsToMonitor:
    def test_record_query_called_with_correct_source_id(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        call_args = mock_monitor.record_query.call_args
        if call_args.kwargs:
            assert call_args.kwargs["source_id"] == "fda_drugs"
        else:
            assert call_args[0][0] == "fda_drugs"

    def test_record_query_called_with_correct_status(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        call_args = mock_monitor.record_query.call_args
        if call_args.kwargs:
            assert call_args.kwargs["status"] == "success"
        else:
            assert call_args[0][1] == "success"

    def test_record_query_error_status(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_ERROR_DATA)
        call_args = mock_monitor.record_query.call_args
        if call_args.kwargs:
            assert call_args.kwargs["status"] == "error"
        else:
            assert call_args[0][1] == "error"

    def test_record_query_success_quality_score_positive(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        call_args = mock_monitor.record_query.call_args
        if call_args.kwargs:
            assert call_args.kwargs["quality_score"] > 0
        else:
            assert call_args[0][4] > 0

    def test_record_query_non_dict_data_uses_unknown_status(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        scorer.score_datasource("fda_drugs", "not a dict")
        call_args = mock_monitor.record_query.call_args
        if call_args.kwargs:
            assert call_args.kwargs["status"] == "unknown"
        else:
            assert call_args[0][1] == "unknown"

    def test_batch_scoring_records_each_source(self):
        scorer = QualityScorer()
        mock_monitor = MagicMock()
        scorer._monitor = mock_monitor
        pipeline_data = {
            "fda_drugs": FDA_DRUGS_SUCCESS_DATA,
            "cde_reflisted": CDE_REFLISTED_SUCCESS_DATA,
            "ema": EMA_SUCCESS_DATA,
        }
        scorer.score_all(pipeline_data, task_id="T_INT")
        assert mock_monitor.record_query.call_count == 3

    def test_real_monitor_receives_data(self):
        scorer = QualityScorer()
        scorer.score_datasource("fda_drugs", FDA_DRUGS_SUCCESS_DATA)
        monitor = scorer._monitor
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.total_queries >= 1
        assert summary.last_status == "success"


class TestScoreResultToDict:
    def test_to_dict_returns_dict(self):
        result = ScoreResult(source_id="test")
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["source_id"] == "test"
        assert "score" in d
        assert "completeness" in d

    def test_to_dict_preserves_lists(self):
        result = ScoreResult(
            source_id="test",
            missing_fields=["field_a", "field_b"],
            top_issues=["issue1"],
        )
        d = result.to_dict()
        assert d["missing_fields"] == ["field_a", "field_b"]
        assert d["top_issues"] == ["issue1"]


class TestBatchScoreResultToDict:
    def test_to_dict_returns_dict(self):
        result = BatchScoreResult(task_id="T001", drug_name="aspirin")
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["task_id"] == "T001"
        assert d["drug_name"] == "aspirin"

    def test_to_dict_with_sources(self):
        score_result = ScoreResult(source_id="fda_drugs", score=80.0, data_status="success")
        batch = BatchScoreResult(
            task_id="T001",
            sources={"fda_drugs": score_result},
        )
        d = batch.to_dict()
        assert "sources" in d
        assert "fda_drugs" in d["sources"]
