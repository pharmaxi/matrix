"""
quality_scorer.py — PharmaIntel 自动化数据质量评分引擎 (v2)

v2 改进：
- 数据源权威性分层（Tier 1 权威监管源 / Tier 2 监管辅助源 / Tier 3 补充文献源）
- 跨源一致性评分（多源交叉验证提升置信度）
- 数据新鲜度评分（基于时间戳衰减模型）
- 数据覆盖度加分（有效源越多，覆盖度越高）
- 评分等级：0-40 低(L), 40-70 中(M), 70-100 高(H)

使用方法：
    from quality_scorer import get_quality_scorer

    scorer = get_quality_scorer()
    score_result = scorer.score_datasource("fda_drugs", data)
    report = scorer.score_all(pipeline_data, task_id="T001", drug_name="empagliflozin")
"""

from __future__ import annotations

import re
import time
import logging
import threading
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from data_quality_validator import (
    validate_datasource_data,
    validate_all_datasources,
    generate_quality_report,
    QualityReport,
    ValidationResult,
    DATASOURCE_SCHEMAS,
)
from source_health_monitor import get_source_health_monitor

logger = logging.getLogger(__name__)


SOURCE_AUTHORITY_TIERS: Dict[str, float] = {
    "fda_drugs": 1.5,
    "fda_guidance": 1.5,
    "fda_review": 1.5,
    "ema": 1.5,
    "pmda": 1.2,
    "nmpa": 1.2,
    "cde_reflisted": 1.2,
    "cde_consistency": 1.2,
    "ich_m13a": 1.2,
    "pubmed": 1.0,
    "dailymed": 1.0,
    "cde_trials": 1.0,
}

DEFAULT_AUTHORITY_WEIGHT = 1.0


@dataclass
class ScoreResult:
    source_id: str
    score: float = 0.0
    completeness: float = 0.0
    accuracy: float = 0.0
    consistency: float = 0.0
    timeliness: float = 0.0
    pk_completeness: float = 0.0
    be_design: float = 0.0
    citation_traceability: float = 0.0
    source_authority: float = 1.0
    data_freshness: float = 0.0
    is_valid: bool = False
    data_status: str = "unknown"
    issues_count: int = 0
    missing_fields: List[str] = field(default_factory=list)
    top_issues: List[str] = field(default_factory=list)
    scored_at: float = field(default_factory=time.time)
    scoring_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BatchScoreResult:
    task_id: str = ""
    drug_name: str = ""
    overall_score: float = 0.0
    authority_weighted_score: float = 0.0
    cross_source_consistency: float = 0.0
    data_freshness: float = 0.0
    coverage_bonus: float = 0.0
    effective_sources: int = 0
    total_sources: int = 0
    valid_sources: int = 0
    sources: Dict[str, ScoreResult] = field(default_factory=dict)
    quality_grade: str = "N/A"
    quality_band: str = "N/A"
    recommendations: List[str] = field(default_factory=list)
    scored_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def _grade_from_score(score: float) -> str:
    if score >= 85:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 55:
        return "C"
    elif score >= 40:
        return "D"
    elif score >= 20:
        return "E"
    return "F"


def _band_from_score(score: float) -> str:
    if score >= 70:
        return "H"
    elif score >= 40:
        return "M"
    return "L"


def _generate_recommendations(sources: Dict[str, ScoreResult]) -> List[str]:
    recs: List[str] = []
    low_score_sources = [(k, v) for k, v in sources.items() if v.data_status == "success" and v.score < 60]
    if low_score_sources:
        names = [DATASOURCE_SCHEMAS.get(k, {}).get("name", k) for k, _ in low_score_sources]
        recs.append(f"以下数据源质量偏低，建议检查: {', '.join(names)}")

    error_sources = [(k, v) for k, v in sources.items() if v.data_status == "error"]
    if error_sources:
        names = [DATASOURCE_SCHEMAS.get(k, {}).get("name", k) for k, _ in error_sources]
        recs.append(f"以下数据源查询失败: {', '.join(names)}")

    missing_pk = []
    for sid, result in sources.items():
        if result.data_status == "success" and "pk" in " ".join(result.missing_fields).lower():
            missing_pk.append(DATASOURCE_SCHEMAS.get(sid, {}).get("name", sid))
    if missing_pk:
        recs.append(f"PK 参数缺失的数据源: {', '.join(missing_pk)}")

    completeness_low = [(k, v) for k, v in sources.items() if v.data_status == "success" and v.completeness < 50]
    if completeness_low:
        names = [DATASOURCE_SCHEMAS.get(k, {}).get("name", k) for k, _ in completeness_low[:3]]
        recs.append(f"数据完整性不足（<50%）: {', '.join(names)}")

    missing_authority = [
        (k, v) for k, v in sources.items()
        if v.data_status != "success" and SOURCE_AUTHORITY_TIERS.get(k, 1.0) >= 1.5
    ]
    if missing_authority:
        names = [DATASOURCE_SCHEMAS.get(k, {}).get("name", k) for k, _ in missing_authority]
        recs.append(f"权威数据源缺失或失败，影响评分可信度: {', '.join(names)}")

    if not recs:
        recs.append("所有数据源质量良好，无需特别关注")
    return recs


SCORE_WEIGHTS = {
    "completeness": 0.25,
    "accuracy": 0.20,
    "consistency": 0.15,
    "timeliness": 0.05,
    "pk_completeness": 0.15,
    "be_design": 0.10,
    "citation_traceability": 0.10,
}


def _calculate_data_freshness(data: Any) -> float:
    if not isinstance(data, dict):
        return 0.0
    now = time.time()
    best_score = 0.0
    time_fields = ["start_time", "end_time", "completed_at", "updated_at",
                    "publication_date", "last_updated"]
    for tf in time_fields:
        value = data.get(tf)
        if not value:
            continue
        try:
            if isinstance(value, (int, float)):
                ts = value
            elif isinstance(value, str):
                if "T" in value:
                    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    ts = dt.timestamp()
                elif re.match(r"^\d{4}-\d{1,2}-\d{1,2}", value):
                    dt = datetime.strptime(value[:10], "%Y-%m-%d")
                    ts = dt.timestamp()
                else:
                    continue
            else:
                continue
            age_days = (now - ts) / 86400
            if age_days < 0:
                age_days = 0
            if age_days <= 7:
                score = 100.0
            elif age_days <= 30:
                score = 90.0 - (age_days - 7) * (10.0 / 23.0)
            elif age_days <= 180:
                score = 80.0 - (age_days - 30) * (30.0 / 150.0)
            elif age_days <= 365:
                score = 50.0 - (age_days - 180) * (20.0 / 185.0)
            elif age_days <= 1825:
                score = 30.0 - (age_days - 365) * (20.0 / 1460.0)
            else:
                score = max(5.0, 10.0 - (age_days - 1825) / 3650.0 * 5.0)
            best_score = max(best_score, score)
        except (ValueError, TypeError, OSError):
            pass
    return round(best_score, 1)


def _calculate_cross_source_consistency(
    pipeline_data: Dict[str, Any],
    results: Dict[str, ScoreResult],
) -> float:
    success_sources = {
        k: v for k, v in results.items()
        if v.data_status == "success"
    }
    if len(success_sources) < 2:
        return 0.0

    checks_passed = 0
    checks_total = 0

    drug_names: Dict[str, str] = {}
    for sid, result in success_sources.items():
        ds_data = pipeline_data.get(sid) or pipeline_data.get("data", {}).get(sid)
        if isinstance(ds_data, dict):
            dn = ds_data.get("drug_name", "")
            if dn:
                drug_names[sid] = dn.lower().strip()

    if len(drug_names) >= 2:
        checks_total += 1
        name_values = list(drug_names.values())
        base_name = name_values[0]
        if all(base_name in n or n in base_name for n in name_values):
            checks_passed += 1

    pk_sources: Dict[str, Dict[str, str]] = {}
    for sid in success_sources:
        ds_data = pipeline_data.get(sid) or pipeline_data.get("data", {}).get(sid)
        if isinstance(ds_data, dict):
            pk_parsed = ds_data.get("pk_parsed")
            if isinstance(pk_parsed, dict) and pk_parsed:
                pk_sources[sid] = pk_parsed

    if len(pk_sources) >= 2:
        checks_total += 1
        pk_keys = ["Cmax", "AUC", "tmax", "t1/2"]
        consistent_pk = True
        for key in pk_keys:
            values = []
            for sid, pk in pk_sources.items():
                val = pk.get(key)
                if val and str(val).strip():
                    numeric_match = re.search(r"[\d.]+", str(val))
                    if numeric_match:
                        try:
                            values.append(float(numeric_match.group()))
                        except ValueError:
                            pass
            if len(values) >= 2:
                avg_val = sum(values) / len(values)
                for v in values:
                    if avg_val > 0 and abs(v - avg_val) / avg_val > 0.5:
                        consistent_pk = False
                        break
            if not consistent_pk:
                break
        if consistent_pk:
            checks_passed += 1

    manufacturer_sources: Dict[str, str] = {}
    for sid in success_sources:
        ds_data = pipeline_data.get(sid) or pipeline_data.get("data", {}).get(sid)
        if isinstance(ds_data, dict):
            mfr = ds_data.get("manufacturer", "")
            if mfr and str(mfr).strip():
                manufacturer_sources[sid] = str(mfr).lower().strip()
            products = ds_data.get("products", [])
            if isinstance(products, list) and products and not mfr:
                first = products[0]
                if isinstance(first, dict):
                    pm = first.get("manufacturer", "")
                    if pm and str(pm).strip():
                        manufacturer_sources[sid] = str(pm).lower().strip()

    if len(manufacturer_sources) >= 2:
        checks_total += 1
        mfr_values = list(manufacturer_sources.values())
        base_mfr = mfr_values[0]
        if any(base_mfr in m or m in base_mfr for m in mfr_values[1:]):
            checks_passed += 1

    if checks_total == 0:
        return 50.0

    return round((checks_passed / checks_total) * 100.0, 1)


def _calculate_coverage_bonus(effective_count: int, total_count: int) -> float:
    if total_count == 0 or effective_count == 0:
        return 0.0
    per_source = min(effective_count * 2.0, 15.0)
    ratio = effective_count / total_count
    if ratio >= 0.8:
        ratio_bonus = 5.0
    elif ratio >= 0.6:
        ratio_bonus = 3.0
    elif ratio >= 0.4:
        ratio_bonus = 1.0
    else:
        ratio_bonus = 0.0
    return per_source + ratio_bonus


class QualityScorer:
    def __init__(self):
        self._history: Dict[str, List[ScoreResult]] = {}
        self._lock = threading.Lock()
        self._monitor = get_source_health_monitor()

    def score_datasource(self, source_id: str, data: Any, citations: list = None) -> ScoreResult:
        t0 = time.perf_counter()
        validation: ValidationResult = validate_datasource_data(source_id, data)

        pk_score = self._score_pk_completeness(source_id, data)
        be_score = self._score_be_design(source_id, data)
        citation_score = self._score_citation_traceability(data, None, citations)
        freshness_score = _calculate_data_freshness(data)
        authority = SOURCE_AUTHORITY_TIERS.get(source_id, DEFAULT_AUTHORITY_WEIGHT)

        weighted_score = (
            validation.completeness_score * SCORE_WEIGHTS["completeness"]
            + validation.accuracy_score * SCORE_WEIGHTS["accuracy"]
            + validation.consistency_score * SCORE_WEIGHTS["consistency"]
            + validation.timeliness_score * SCORE_WEIGHTS["timeliness"]
            + pk_score * SCORE_WEIGHTS["pk_completeness"]
            + be_score * SCORE_WEIGHTS["be_design"]
            + citation_score * SCORE_WEIGHTS["citation_traceability"]
        )
        weighted_score = round(min(100.0, max(0.0, weighted_score)), 1)

        if validation.data_status == "error":
            weighted_score = 0.0
        elif validation.data_status == "not_found":
            weighted_score = -1.0

        result = ScoreResult(
            source_id=source_id,
            score=weighted_score,
            completeness=validation.completeness_score,
            accuracy=validation.accuracy_score,
            consistency=validation.consistency_score,
            timeliness=validation.timeliness_score,
            pk_completeness=pk_score,
            be_design=be_score,
            citation_traceability=citation_score,
            source_authority=authority,
            data_freshness=freshness_score,
            is_valid=validation.is_valid and weighted_score >= 60.0,
            data_status=validation.data_status,
            issues_count=len(validation.issues),
            missing_fields=validation.missing_fields,
            top_issues=[i.message for i in validation.issues[:5]],
            scored_at=time.time(),
            scoring_time_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

        with self._lock:
            if source_id not in self._history:
                self._history[source_id] = []
            self._history[source_id].append(result)
            if len(self._history[source_id]) > 100:
                self._history[source_id] = self._history[source_id][-100:]

        status = data.get("status", "unknown") if isinstance(data, dict) else "unknown"
        duration_ms = 0.0
        if isinstance(data, dict):
            start = data.get("start_time")
            end = data.get("end_time")
            if start and end:
                try:
                    if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                        duration_ms = (end - start) * 1000
                except (TypeError, ValueError):
                    pass

        self._monitor.record_query(
            source_id=source_id,
            status=status,
            duration_ms=duration_ms,
            quality_score=validation.score if validation.data_status == "success" else -1.0,
        )

        logger.debug(
            "[QualityScorer] %s: score=%.1f, authority=%.1f, freshness=%.1f, status=%s, time=%.1fms",
            source_id, result.score, result.source_authority, result.data_freshness,
            result.data_status, result.scoring_time_ms,
        )
        return result

    def _score_pk_completeness(self, source_id: str, data: Any) -> float:
        if not isinstance(data, dict) or data.get("status") != "success":
            return 0.0
        pk_parsed = data.get("pk_parsed")
        if not isinstance(pk_parsed, dict):
            return 0.0
        pk_params_found = sum(
            1 for p in ["Cmax", "AUC", "tmax", "t1/2"]
            if pk_parsed.get(p) and str(pk_parsed.get(p)).strip()
        )
        return (pk_params_found / 4) * 100

    def _score_be_design(self, source_id: str, data: Any) -> float:
        if not isinstance(data, dict) or data.get("status") != "success":
            return 0.0
        score = 0.0
        has_psg = data.get("has_psg")
        if has_psg is True:
            score += 50.0
        be_study_type = data.get("be_study_type")
        study_design = data.get("study_design")
        if be_study_type or study_design:
            score += 50.0
        return min(100.0, score)

    def _score_citation_traceability(self, raw_data: Any, parsed_data: Any = None, citations: list = None) -> float:
        if not citations:
            return 0.0
        total_data_points = 0
        if isinstance(raw_data, dict):
            total_data_points = sum(
                1 for v in raw_data.values()
                if isinstance(v, dict) and v.get("status") == "success"
            )
        try:
            from report_generator import calculate_citation_score
            return calculate_citation_score(citations, total_data_points)
        except ImportError:
            pass
        total_cited = len(citations)
        if total_cited == 0:
            return 0.0
        precise_count = 0
        for cit in citations:
            detail_fields = 0
            if isinstance(cit, dict):
                if cit.get("page"):
                    detail_fields += 1
                if cit.get("table_id") or cit.get("figure_id"):
                    detail_fields += 1
                if cit.get("pdf_file"):
                    detail_fields += 1
                if cit.get("paragraph"):
                    detail_fields += 1
            else:
                for attr in ("page", "table_id", "figure_id", "pdf_file", "paragraph"):
                    if getattr(cit, attr, None):
                        detail_fields += 1
            if detail_fields >= 2:
                precise_count += 1
        coverage = min(total_cited / max(total_data_points if total_data_points else total_cited, 1), 1.0) * 50
        precision = (precise_count / total_cited) * 50
        return round(coverage + precision, 1)

    def score_all(
        self,
        pipeline_data: Dict[str, Any],
        task_id: str = "",
        drug_name: str = "",
        citations: list = None,
    ) -> BatchScoreResult:
        t0 = time.perf_counter()
        results: Dict[str, ScoreResult] = {}

        for source_id in DATASOURCE_SCHEMAS:
            ds_data = pipeline_data.get(source_id) or pipeline_data.get("data", {}).get(source_id)
            if ds_data is not None:
                results[source_id] = self.score_datasource(source_id, ds_data, citations=citations)

        success_results = {k: v for k, v in results.items() if v.data_status == "success"}

        simple_avg = 0.0
        if success_results:
            simple_avg = sum(v.score for v in success_results.values()) / len(success_results)

        authority_weighted = 0.0
        if success_results:
            total_weight = sum(v.source_authority for v in success_results.values())
            if total_weight > 0:
                authority_weighted = sum(
                    v.score * v.source_authority for v in success_results.values()
                ) / total_weight

        best_score = 0.0
        if success_results:
            best_score = max(v.score for v in success_results.values())

        base = best_score * 0.5 + authority_weighted * 0.5

        cross_consistency = _calculate_cross_source_consistency(pipeline_data, results)

        freshness_scores = [v.data_freshness for v in success_results.values() if v.data_freshness > 0]
        avg_freshness = round(sum(freshness_scores) / len(freshness_scores), 1) if freshness_scores else 0.0

        coverage_bonus = _calculate_coverage_bonus(len(success_results), len(DATASOURCE_SCHEMAS))

        consistency_bonus = 0.0
        if cross_consistency >= 80 and len(success_results) >= 3:
            consistency_bonus = 5.0
        elif cross_consistency >= 60 and len(success_results) >= 2:
            consistency_bonus = 2.0

        overall = base + coverage_bonus + consistency_bonus
        overall = round(min(100.0, max(0.0, overall)), 1)

        if not success_results:
            overall = 0.0

        batch = BatchScoreResult(
            task_id=task_id,
            drug_name=drug_name or pipeline_data.get("drug_name", ""),
            overall_score=overall,
            authority_weighted_score=round(authority_weighted, 1),
            cross_source_consistency=cross_consistency,
            data_freshness=avg_freshness,
            coverage_bonus=coverage_bonus,
            effective_sources=len(success_results),
            total_sources=len(DATASOURCE_SCHEMAS),
            valid_sources=sum(1 for v in results.values() if v.is_valid),
            sources=results,
            quality_grade=_grade_from_score(overall),
            quality_band=_band_from_score(overall),
            recommendations=_generate_recommendations(results),
            scored_at=time.time(),
        )

        elapsed = (time.perf_counter() - t0) * 1000
        logger.info(
            "[QualityScorer] Batch: task=%s, drug=%s, score=%.1f(%s/%s), "
            "auth_weighted=%.1f, cross_consistency=%.1f, freshness=%.1f, "
            "coverage_bonus=%.1f, sources=%d/%d, time=%.1fms",
            task_id, drug_name, overall, batch.quality_grade, batch.quality_band,
            authority_weighted, cross_consistency, avg_freshness,
            coverage_bonus, len(success_results), len(DATASOURCE_SCHEMAS), elapsed,
        )
        return batch

    def get_score_history(self, source_id: str, limit: int = 20) -> List[dict]:
        with self._lock:
            history = self._history.get(source_id, [])
            return [r.to_dict() for r in history[-limit:]]

    def get_score_summary(self) -> dict:
        with self._lock:
            source_ids = list(self._history.keys())
        summary = {}
        for sid in source_ids:
            with self._lock:
                records = self._history.get(sid, [])
            if not records:
                continue
            latest = records[-1]
            success_records = [r for r in records if r.data_status == "success"]
            avg_score = 0.0
            if success_records:
                avg_score = round(sum(r.score for r in success_records) / len(success_records), 1)
            summary[sid] = {
                "source_id": sid,
                "display_name": DATASOURCE_SCHEMAS.get(sid, {}).get("name", sid),
                "latest_score": latest.score,
                "latest_status": latest.data_status,
                "source_authority": latest.source_authority,
                "data_freshness": latest.data_freshness,
                "avg_score": avg_score,
                "total_scores": len(records),
                "latest_scored_at": latest.scored_at,
            }
        return summary


_scorer: Optional[QualityScorer] = None
_scorer_lock = threading.Lock()


def get_quality_scorer() -> QualityScorer:
    global _scorer
    if _scorer is None:
        with _scorer_lock:
            if _scorer is None:
                _scorer = QualityScorer()
    return _scorer
