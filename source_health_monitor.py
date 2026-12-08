"""
source_health_monitor.py — PharmaIntel 数据源健康历史追踪与聚合评分

功能：
- 追踪每个数据源的查询结果状态（success/error/not_found/timeout）
- 计算滚动健康评分（基于最近 N 次查询）
- 提供健康趋势数据（用于 Dashboard 展示）
- 支持按时间范围查询健康历史
- 线程安全，支持并发写入

使用方法：
    from source_health_monitor import get_source_health_monitor

    monitor = get_source_health_monitor()
    monitor.record_query("fda_drugs", "success", duration_ms=1200)
    dashboard = monitor.get_dashboard_data()
"""

from __future__ import annotations

import threading
import time
import logging
from collections import deque
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class QueryStatus(str, Enum):
    SUCCESS = "success"
    ERROR = "error"
    NOT_FOUND = "not_found"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


@dataclass
class HealthRecord:
    source_id: str
    status: str
    duration_ms: float
    timestamp: float = field(default_factory=time.time)
    error_message: str = ""
    quality_score: float = -1.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SourceHealthSummary:
    source_id: str
    display_name: str
    total_queries: int = 0
    success_count: int = 0
    error_count: int = 0
    not_found_count: int = 0
    timeout_count: int = 0
    success_rate: float = 0.0
    avg_duration_ms: float = 0.0
    p95_duration_ms: float = 0.0
    health_score: float = 0.0
    trend: str = "stable"
    last_query_time: float = 0.0
    last_status: str = "unknown"
    recent_scores: List[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["last_query_ago"] = round(time.time() - self.last_query_time, 1) if self.last_query_time > 0 else None
        return d


SOURCE_DISPLAY_NAMES = {
    "cde_reflisted": "CDE 参比制剂目录",
    "fda_drugs": "FDA openFDA",
    "fda_guidance": "FDA PSG",
    "cde_trials": "CDE 临床试验",
    "ema": "EMA",
    "pmda": "PMDA",
    "nmpa": "NMPA",
    "fda_review": "FDA Review",
    "pubmed": "PubMed",
    "dailymed": "DailyMed",
    "ich_m13a": "ICH M13A",
    "cde_consistency": "CDE 一致性评价",
}

MAX_HISTORY_PER_SOURCE = 500
HEALTH_SCORE_WINDOW = 20
TREND_WINDOW = 10


class SourceHealthMonitor:
    def __init__(self, max_history: int = MAX_HISTORY_PER_SOURCE):
        self._max_history = max_history
        self._records: Dict[str, deque] = {}
        self._lock = threading.Lock()
        self._start_time = time.time()

    def record_query(
        self,
        source_id: str,
        status: str,
        duration_ms: float = 0.0,
        error_message: str = "",
        quality_score: float = -1.0,
    ) -> None:
        record = HealthRecord(
            source_id=source_id,
            status=status,
            duration_ms=duration_ms,
            error_message=error_message,
            quality_score=quality_score,
        )
        with self._lock:
            if source_id not in self._records:
                self._records[source_id] = deque(maxlen=self._max_history)
            self._records[source_id].append(record)
        logger.debug(
            "[HealthMonitor] %s: status=%s, duration=%.0fms, quality=%.1f",
            source_id, status, duration_ms, quality_score,
        )

    def _get_recent_records(self, source_id: str, limit: int = HEALTH_SCORE_WINDOW) -> List[HealthRecord]:
        with self._lock:
            records = self._records.get(source_id, deque())
            return list(records)[-limit:]

    def _calculate_health_score(self, records: List[HealthRecord]) -> float:
        if not records:
            return 50.0
        success_weight = 1.0
        not_found_weight = 0.3
        timeout_weight = 0.0
        error_weight = -0.5
        weighted_sum = 0.0
        for rec in records:
            if rec.status == QueryStatus.SUCCESS:
                weighted_sum += success_weight
            elif rec.status == QueryStatus.NOT_FOUND:
                weighted_sum += not_found_weight
            elif rec.status == QueryStatus.TIMEOUT:
                weighted_sum += timeout_weight
            elif rec.status == QueryStatus.ERROR:
                weighted_sum += error_weight
            else:
                weighted_sum += 0.1
        raw = weighted_sum / len(records)
        score = max(0.0, min(100.0, raw * 100.0))
        if records:
            quality_scores = [r.quality_score for r in records if r.quality_score >= 0]
            if quality_scores:
                avg_quality = sum(quality_scores) / len(quality_scores)
                score = score * 0.6 + avg_quality * 0.4
        return round(score, 1)

    def _calculate_trend(self, records: List[HealthRecord]) -> str:
        if len(records) < 4:
            return "stable"
        half = len(records) // 2
        first_half = records[:half]
        second_half = records[half:]
        first_success_rate = sum(1 for r in first_half if r.status == QueryStatus.SUCCESS) / len(first_half)
        second_success_rate = sum(1 for r in second_half if r.status == QueryStatus.SUCCESS) / len(second_half)
        diff = second_success_rate - first_success_rate
        if diff > 0.15:
            return "improving"
        elif diff < -0.15:
            return "declining"
        return "stable"

    def _calculate_p95(self, durations: List[float]) -> float:
        if not durations:
            return 0.0
        sorted_d = sorted(durations)
        idx = int(len(sorted_d) * 0.95)
        idx = min(idx, len(sorted_d) - 1)
        return round(sorted_d[idx], 1)

    def get_source_summary(self, source_id: str) -> SourceHealthSummary:
        records = self._get_recent_records(source_id, limit=self._max_history)
        recent = self._get_recent_records(source_id, limit=HEALTH_SCORE_WINDOW)
        display_name = SOURCE_DISPLAY_NAMES.get(source_id, source_id)
        summary = SourceHealthSummary(
            source_id=source_id,
            display_name=display_name,
        )
        if not records:
            return summary
        summary.total_queries = len(records)
        summary.success_count = sum(1 for r in records if r.status == QueryStatus.SUCCESS)
        summary.error_count = sum(1 for r in records if r.status == QueryStatus.ERROR)
        summary.not_found_count = sum(1 for r in records if r.status == QueryStatus.NOT_FOUND)
        summary.timeout_count = sum(1 for r in records if r.status == QueryStatus.TIMEOUT)
        if summary.total_queries > 0:
            summary.success_rate = round(summary.success_count / summary.total_queries * 100, 1)
        durations = [r.duration_ms for r in records if r.duration_ms > 0]
        if durations:
            summary.avg_duration_ms = round(sum(durations) / len(durations), 1)
            summary.p95_duration_ms = self._calculate_p95(durations)
        summary.health_score = self._calculate_health_score(recent)
        summary.trend = self._calculate_trend(recent)
        summary.last_query_time = records[-1].timestamp
        summary.last_status = records[-1].status
        summary.recent_scores = [r.quality_score for r in recent[-TREND_WINDOW:] if r.quality_score >= 0]
        return summary

    def get_all_summaries(self) -> Dict[str, SourceHealthSummary]:
        with self._lock:
            source_ids = list(self._records.keys())
        summaries = {}
        for sid in source_ids:
            summaries[sid] = self.get_source_summary(sid)
        for sid, name in SOURCE_DISPLAY_NAMES.items():
            if sid not in summaries:
                summaries[sid] = SourceHealthSummary(source_id=sid, display_name=name)
        return summaries

    def get_dashboard_data(self) -> dict:
        summaries = self.get_all_summaries()
        active_sources = {k: v for k, v in summaries.items() if v.total_queries > 0}
        overall_health = 0.0
        if active_sources:
            overall_health = round(
                sum(s.health_score for s in active_sources.values()) / len(active_sources), 1
            )
        healthy = sum(1 for s in active_sources.values() if s.health_score >= 70)
        degraded = sum(1 for s in active_sources.values() if 40 <= s.health_score < 70)
        unhealthy = sum(1 for s in active_sources.values() if s.health_score < 40)
        return {
            "overall_health_score": overall_health,
            "active_sources": len(active_sources),
            "total_sources": len(SOURCE_DISPLAY_NAMES),
            "healthy_count": healthy,
            "degraded_count": degraded,
            "unhealthy_count": unhealthy,
            "uptime_seconds": round(time.time() - self._start_time, 1),
            "sources": {k: v.to_dict() for k, v in summaries.items()},
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_source_history(
        self,
        source_id: str,
        limit: int = 50,
        since: Optional[float] = None,
    ) -> dict:
        with self._lock:
            records = list(self._records.get(source_id, deque()))
        if since:
            records = [r for r in records if r.timestamp >= since]
        records = records[-limit:]
        return {
            "source_id": source_id,
            "display_name": SOURCE_DISPLAY_NAMES.get(source_id, source_id),
            "record_count": len(records),
            "records": [r.to_dict() for r in records],
        }

    def get_trend_data(self, source_id: str, buckets: int = 12) -> dict:
        records = self._get_recent_records(source_id, limit=self._max_history)
        if not records:
            return {
                "source_id": source_id,
                "buckets": [],
            }
        time_span = records[-1].timestamp - records[0].timestamp
        if time_span <= 0:
            bucket_size = 1.0
        else:
            bucket_size = time_span / buckets
        bucket_data: List[dict] = []
        for i in range(buckets):
            start_ts = records[0].timestamp + i * bucket_size
            end_ts = start_ts + bucket_size
            bucket_records = [r for r in records if start_ts <= r.timestamp < end_ts]
            if not bucket_records:
                continue
            success_rate = sum(1 for r in bucket_records if r.status == QueryStatus.SUCCESS) / len(bucket_records)
            durations = [r.duration_ms for r in bucket_records if r.duration_ms > 0]
            avg_dur = sum(durations) / len(durations) if durations else 0
            quality_scores = [r.quality_score for r in bucket_records if r.quality_score >= 0]
            avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else -1
            bucket_data.append({
                "time_start": datetime.fromtimestamp(start_ts, tz=timezone.utc).isoformat(),
                "time_end": datetime.fromtimestamp(end_ts, tz=timezone.utc).isoformat(),
                "query_count": len(bucket_records),
                "success_rate": round(success_rate * 100, 1),
                "avg_duration_ms": round(avg_dur, 1),
                "avg_quality_score": round(avg_quality, 1) if avg_quality >= 0 else None,
            })
        return {
            "source_id": source_id,
            "display_name": SOURCE_DISPLAY_NAMES.get(source_id, source_id),
            "buckets": bucket_data,
        }

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
        logger.info("[HealthMonitor] 历史数据已重置")


_monitor: Optional[SourceHealthMonitor] = None
_monitor_lock = threading.Lock()


def get_source_health_monitor() -> SourceHealthMonitor:
    global _monitor
    if _monitor is None:
        with _monitor_lock:
            if _monitor is None:
                _monitor = SourceHealthMonitor()
    return _monitor
