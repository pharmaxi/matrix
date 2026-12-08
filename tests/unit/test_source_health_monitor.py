import threading
import time
from collections import deque
from unittest.mock import patch

import pytest

from source_health_monitor import (
    HEALTH_SCORE_WINDOW,
    MAX_HISTORY_PER_SOURCE,
    SOURCE_DISPLAY_NAMES,
    TREND_WINDOW,
    HealthRecord,
    QueryStatus,
    SourceHealthMonitor,
    SourceHealthSummary,
    get_source_health_monitor,
)


@pytest.fixture
def monitor():
    return SourceHealthMonitor()


@pytest.fixture
def monitor_small():
    return SourceHealthMonitor(max_history=50)


class TestSourceHealthMonitorInit:
    def test_default_max_history(self, monitor):
        assert monitor._max_history == MAX_HISTORY_PER_SOURCE

    def test_custom_max_history(self, monitor_small):
        assert monitor_small._max_history == 50

    def test_empty_records_on_init(self, monitor):
        assert len(monitor._records) == 0

    def test_start_time_set(self, monitor):
        assert monitor._start_time > 0
        assert monitor._start_time <= time.time()

    def test_lock_exists(self, monitor):
        assert isinstance(monitor._lock, type(threading.Lock()))


class TestRecordQuery:
    def test_record_success(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        assert len(monitor._records["fda_drugs"]) == 1
        rec = monitor._records["fda_drugs"][0]
        assert rec.source_id == "fda_drugs"
        assert rec.status == "success"
        assert rec.duration_ms == 100.0

    def test_record_error(self, monitor):
        monitor.record_query("ema", "error", duration_ms=500.0, error_message="timeout")
        rec = monitor._records["ema"][0]
        assert rec.status == "error"
        assert rec.error_message == "timeout"

    def test_record_not_found(self, monitor):
        monitor.record_query("pmda", "not_found", duration_ms=200.0)
        rec = monitor._records["pmda"][0]
        assert rec.status == "not_found"

    def test_record_timeout(self, monitor):
        monitor.record_query("nmpa", "timeout", duration_ms=30000.0)
        rec = monitor._records["nmpa"][0]
        assert rec.status == "timeout"
        assert rec.duration_ms == 30000.0

    def test_record_with_quality_score(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=85.0)
        rec = monitor._records["fda_drugs"][0]
        assert rec.quality_score == 85.0

    def test_record_default_quality_score(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        rec = monitor._records["fda_drugs"][0]
        assert rec.quality_score == -1.0

    def test_record_default_duration(self, monitor):
        monitor.record_query("fda_drugs", "success")
        rec = monitor._records["fda_drugs"][0]
        assert rec.duration_ms == 0.0

    def test_record_timestamp_auto_set(self, monitor):
        before = time.time()
        monitor.record_query("fda_drugs", "success")
        after = time.time()
        rec = monitor._records["fda_drugs"][0]
        assert before <= rec.timestamp <= after

    def test_multiple_records_same_source(self, monitor):
        for i in range(5):
            monitor.record_query("fda_drugs", "success", duration_ms=float(i * 100))
        assert len(monitor._records["fda_drugs"]) == 5

    def test_multiple_sources(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.record_query("ema", "error")
        monitor.record_query("pmda", "not_found")
        assert len(monitor._records) == 3

    def test_max_history_respected(self, monitor_small):
        for i in range(100):
            monitor_small.record_query("fda_drugs", "success", duration_ms=float(i))
        assert len(monitor_small._records["fda_drugs"]) == 50

    def test_skipped_status(self, monitor):
        monitor.record_query("fda_drugs", "skipped")
        rec = monitor._records["fda_drugs"][0]
        assert rec.status == "skipped"


class TestGetSourceSummary:
    def test_empty_source(self, monitor):
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.source_id == "fda_drugs"
        assert summary.total_queries == 0
        assert summary.success_rate == 0.0
        assert summary.avg_duration_ms == 0.0
        assert summary.p95_duration_ms == 0.0
        assert summary.health_score == 0.0
        assert summary.trend == "stable"

    def test_display_name_from_mapping(self, monitor):
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.display_name == "FDA openFDA"

    def test_display_name_fallback(self, monitor):
        summary = monitor.get_source_summary("unknown_source")
        assert summary.display_name == "unknown_source"

    def test_success_rate_calculation(self, monitor):
        for _ in range(8):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        for _ in range(2):
            monitor.record_query("fda_drugs", "error", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.total_queries == 10
        assert summary.success_count == 8
        assert summary.error_count == 2
        assert summary.success_rate == 80.0

    def test_avg_duration(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        monitor.record_query("fda_drugs", "success", duration_ms=200.0)
        monitor.record_query("fda_drugs", "success", duration_ms=300.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.avg_duration_ms == 200.0

    def test_avg_duration_ignores_zero(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=0.0)
        monitor.record_query("fda_drugs", "success", duration_ms=200.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.avg_duration_ms == 200.0

    def test_last_status(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.record_query("fda_drugs", "error")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.last_status == "error"

    def test_last_query_time(self, monitor):
        monitor.record_query("fda_drugs", "success")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.last_query_time > 0

    def test_counts_by_status(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.record_query("fda_drugs", "success")
        monitor.record_query("fda_drugs", "error")
        monitor.record_query("fda_drugs", "not_found")
        monitor.record_query("fda_drugs", "timeout")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.success_count == 2
        assert summary.error_count == 1
        assert summary.not_found_count == 1
        assert summary.timeout_count == 1

    def test_recent_scores_populated(self, monitor):
        for qs in [80.0, 90.0, 70.0]:
            monitor.record_query("fda_drugs", "success", quality_score=qs)
        summary = monitor.get_source_summary("fda_drugs")
        assert len(summary.recent_scores) == 3
        assert summary.recent_scores == [80.0, 90.0, 70.0]

    def test_recent_scores_excludes_negative(self, monitor):
        monitor.record_query("fda_drugs", "success", quality_score=80.0)
        monitor.record_query("fda_drugs", "success", quality_score=-1.0)
        monitor.record_query("fda_drugs", "success", quality_score=90.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.recent_scores == [80.0, 90.0]


class TestGetAllSummaries:
    def test_includes_all_display_name_sources(self, monitor):
        summaries = monitor.get_all_summaries()
        for sid in SOURCE_DISPLAY_NAMES:
            assert sid in summaries

    def test_includes_active_sources(self, monitor):
        monitor.record_query("fda_drugs", "success")
        summaries = monitor.get_all_summaries()
        assert "fda_drugs" in summaries
        assert summaries["fda_drugs"].total_queries == 1

    def test_inactive_sources_have_zero_queries(self, monitor):
        monitor.record_query("fda_drugs", "success")
        summaries = monitor.get_all_summaries()
        assert summaries["ema"].total_queries == 0

    def test_inactive_source_display_name(self, monitor):
        summaries = monitor.get_all_summaries()
        assert summaries["ema"].display_name == "EMA"

    def test_unknown_active_source_included(self, monitor):
        monitor.record_query("custom_source", "success")
        summaries = monitor.get_all_summaries()
        assert "custom_source" in summaries

    def test_returns_dict(self, monitor):
        summaries = monitor.get_all_summaries()
        assert isinstance(summaries, dict)


class TestGetDashboardData:
    def test_empty_dashboard(self, monitor):
        data = monitor.get_dashboard_data()
        assert data["overall_health_score"] == 0.0
        assert data["active_sources"] == 0
        assert data["total_sources"] == len(SOURCE_DISPLAY_NAMES)
        assert data["healthy_count"] == 0
        assert data["degraded_count"] == 0
        assert data["unhealthy_count"] == 0

    def test_overall_health_score(self, monitor):
        for _ in range(20):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        data = monitor.get_dashboard_data()
        assert data["overall_health_score"] > 0
        assert data["active_sources"] == 1

    def test_healthy_count(self, monitor):
        for _ in range(20):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        data = monitor.get_dashboard_data()
        assert data["healthy_count"] >= 1

    def test_degraded_count(self, monitor):
        for _ in range(7):
            monitor.record_query("fda_drugs", "not_found", duration_ms=100.0)
        for _ in range(3):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        data = monitor.get_dashboard_data()
        assert data["degraded_count"] >= 1

    def test_unhealthy_count(self, monitor):
        for _ in range(20):
            monitor.record_query("fda_drugs", "error", duration_ms=100.0)
        data = monitor.get_dashboard_data()
        assert data["unhealthy_count"] >= 1

    def test_uptime_seconds(self, monitor):
        data = monitor.get_dashboard_data()
        assert data["uptime_seconds"] >= 0

    def test_generated_at_present(self, monitor):
        data = monitor.get_dashboard_data()
        assert "generated_at" in data
        assert data["generated_at"] != ""

    def test_sources_in_dashboard(self, monitor):
        for _ in range(5):
            monitor.record_query("fda_drugs", "success")
        data = monitor.get_dashboard_data()
        assert "fda_drugs" in data["sources"]
        assert "ema" in data["sources"]

    def test_total_sources_matches_display_names(self, monitor):
        data = monitor.get_dashboard_data()
        assert data["total_sources"] == len(SOURCE_DISPLAY_NAMES)


class TestGetSourceHistory:
    def test_empty_history(self, monitor):
        result = monitor.get_source_history("fda_drugs")
        assert result["source_id"] == "fda_drugs"
        assert result["record_count"] == 0
        assert result["records"] == []

    def test_history_with_records(self, monitor):
        for i in range(5):
            monitor.record_query("fda_drugs", "success", duration_ms=float(i * 100))
        result = monitor.get_source_history("fda_drugs")
        assert result["record_count"] == 5
        assert len(result["records"]) == 5

    def test_history_limit(self, monitor):
        for i in range(100):
            monitor.record_query("fda_drugs", "success", duration_ms=float(i))
        result = monitor.get_source_history("fda_drugs", limit=10)
        assert result["record_count"] == 10

    def test_history_since_filter(self, monitor):
        monitor.record_query("fda_drugs", "success")
        time.sleep(0.05)
        cutoff = time.time()
        time.sleep(0.05)
        monitor.record_query("fda_drugs", "error")
        result = monitor.get_source_history("fda_drugs", since=cutoff)
        assert result["record_count"] == 1
        assert result["records"][0]["status"] == "error"

    def test_history_default_limit(self, monitor):
        for i in range(60):
            monitor.record_query("fda_drugs", "success")
        result = monitor.get_source_history("fda_drugs")
        assert result["record_count"] == 50

    def test_history_display_name(self, monitor):
        result = monitor.get_source_history("fda_drugs")
        assert result["display_name"] == "FDA openFDA"

    def test_history_records_are_dicts(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        result = monitor.get_source_history("fda_drugs")
        rec = result["records"][0]
        assert isinstance(rec, dict)
        assert "source_id" in rec
        assert "status" in rec
        assert "duration_ms" in rec


class TestGetTrendData:
    def test_empty_trend(self, monitor):
        result = monitor.get_trend_data("fda_drugs")
        assert result["source_id"] == "fda_drugs"
        assert result["buckets"] == []

    def test_trend_with_records(self, monitor):
        base_time = time.time() - 120
        for i in range(12):
            rec = HealthRecord(
                source_id="fda_drugs",
                status="success",
                duration_ms=100.0 + i * 10,
                timestamp=base_time + i * 10,
            )
            with monitor._lock:
                if "fda_drugs" not in monitor._records:
                    monitor._records["fda_drugs"] = deque(maxlen=monitor._max_history)
                monitor._records["fda_drugs"].append(rec)
        result = monitor.get_trend_data("fda_drugs", buckets=6)
        assert len(result["buckets"]) > 0

    def test_trend_bucket_fields(self, monitor):
        base_time = time.time() - 60
        for i in range(6):
            rec = HealthRecord(
                source_id="fda_drugs",
                status="success",
                duration_ms=100.0,
                timestamp=base_time + i * 10,
            )
            with monitor._lock:
                if "fda_drugs" not in monitor._records:
                    monitor._records["fda_drugs"] = deque(maxlen=monitor._max_history)
                monitor._records["fda_drugs"].append(rec)
        result = monitor.get_trend_data("fda_drugs", buckets=3)
        for bucket in result["buckets"]:
            assert "time_start" in bucket
            assert "time_end" in bucket
            assert "query_count" in bucket
            assert "success_rate" in bucket
            assert "avg_duration_ms" in bucket
            assert "avg_quality_score" in bucket

    def test_trend_success_rate_calculation(self, monitor):
        base_time = time.time() - 120
        for i in range(6):
            status = "success" if i < 3 else "error"
            rec = HealthRecord(
                source_id="fda_drugs",
                status=status,
                duration_ms=100.0,
                timestamp=base_time + i * 10,
            )
            with monitor._lock:
                if "fda_drugs" not in monitor._records:
                    monitor._records["fda_drugs"] = deque(maxlen=monitor._max_history)
                monitor._records["fda_drugs"].append(rec)
        pad = HealthRecord(
            source_id="fda_drugs", status="success", duration_ms=100.0,
            timestamp=base_time + 61,
        )
        with monitor._lock:
            monitor._records["fda_drugs"].append(pad)
        result = monitor.get_trend_data("fda_drugs", buckets=1)
        assert len(result["buckets"]) == 1
        assert 0.0 <= result["buckets"][0]["success_rate"] <= 100.0

    def test_trend_display_name(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        result = monitor.get_trend_data("fda_drugs")
        assert result["display_name"] == "FDA openFDA"

    def test_trend_single_record_zero_span(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        result = monitor.get_trend_data("fda_drugs", buckets=3)
        assert len(result["buckets"]) > 0


class TestThreadSafety:
    def test_concurrent_record_query(self):
        m = SourceHealthMonitor(max_history=2000)
        num_threads = 20
        records_per_thread = 50
        barrier = threading.Barrier(num_threads)

        def worker():
            barrier.wait()
            for i in range(records_per_thread):
                m.record_query("fda_drugs", "success", duration_ms=float(i))

        threads = [threading.Thread(target=worker) for _ in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(m._records["fda_drugs"]) == num_threads * records_per_thread

    def test_concurrent_read_write(self, monitor):
        errors = []
        barrier = threading.Barrier(2)

        def writer():
            barrier.wait()
            for i in range(100):
                monitor.record_query("fda_drugs", "success", duration_ms=float(i))

        def reader():
            barrier.wait()
            for _ in range(50):
                try:
                    monitor.get_source_summary("fda_drugs")
                except Exception as e:
                    errors.append(e)

        t1 = threading.Thread(target=writer)
        t2 = threading.Thread(target=reader)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        assert len(errors) == 0

    def test_concurrent_multi_source(self, monitor):
        sources = ["fda_drugs", "ema", "pmda", "nmpa", "pubmed"]
        barrier = threading.Barrier(len(sources))

        def worker(sid):
            barrier.wait()
            for i in range(50):
                monitor.record_query(sid, "success", duration_ms=float(i))

        threads = [threading.Thread(target=worker, args=(sid,)) for sid in sources]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        for sid in sources:
            assert len(monitor._records[sid]) == 50


class TestHealthScoreCalculation:
    def test_all_success(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 100.0

    def test_all_error(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "error", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 0.0

    def test_all_timeout(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "timeout", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 0.0

    def test_all_not_found(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "not_found", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 30.0

    def test_mixed_statuses(self, monitor):
        for _ in range(5):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        for _ in range(5):
            monitor.record_query("fda_drugs", "error", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        expected_raw = (5 * 1.0 + 5 * -0.5) / 10
        expected_score = round(max(0.0, min(100.0, expected_raw * 100.0)), 1)
        assert summary.health_score == expected_score

    def test_quality_score_influence(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=50.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 80.0

    def test_empty_records_default_score(self, monitor):
        records = []
        score = monitor._calculate_health_score(records)
        assert score == 50.0

    def test_skipped_status_weight(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "skipped", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == 10.0

    def test_score_clamped_at_zero(self, monitor):
        for _ in range(20):
            monitor.record_query("fda_drugs", "error", duration_ms=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score >= 0.0

    def test_score_clamped_at_hundred(self, monitor):
        for _ in range(20):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=100.0)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score <= 100.0

    def test_quality_score_blend_formula(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=75.0)
        base_score = 100.0
        expected = round(base_score * 0.6 + 75.0 * 0.4, 1)
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.health_score == expected

    def test_negative_quality_scores_excluded(self, monitor):
        for _ in range(5):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=-1.0)
        for _ in range(5):
            monitor.record_query("fda_drugs", "success", duration_ms=100.0, quality_score=80.0)
        summary = monitor.get_source_summary("fda_drugs")
        base = 100.0
        expected = round(base * 0.6 + 80.0 * 0.4, 1)
        assert summary.health_score == expected


class TestTrendDetection:
    def test_stable_with_few_records(self, monitor):
        for _ in range(3):
            monitor.record_query("fda_drugs", "success")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.trend == "stable"

    def test_improving_trend(self, monitor):
        for _ in range(5):
            monitor.record_query("fda_drugs", "error")
        for _ in range(5):
            monitor.record_query("fda_drugs", "success")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.trend == "improving"

    def test_declining_trend(self, monitor):
        for _ in range(5):
            monitor.record_query("fda_drugs", "success")
        for _ in range(5):
            monitor.record_query("fda_drugs", "error")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.trend == "declining"

    def test_stable_trend(self, monitor):
        for _ in range(10):
            monitor.record_query("fda_drugs", "success")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.trend == "stable"

    def test_trend_threshold_15_percent(self, monitor):
        for _ in range(8):
            monitor.record_query("fda_drugs", "success")
        for _ in range(2):
            monitor.record_query("fda_drugs", "error")
        for _ in range(9):
            monitor.record_query("fda_drugs", "success")
        for _ in range(1):
            monitor.record_query("fda_drugs", "error")
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.trend == "stable"

    def test_direct_calculate_trend_fewer_than_four(self, monitor):
        records = [
            HealthRecord(source_id="x", status="success", duration_ms=1.0),
            HealthRecord(source_id="x", status="success", duration_ms=1.0),
            HealthRecord(source_id="x", status="success", duration_ms=1.0),
        ]
        assert monitor._calculate_trend(records) == "stable"


class TestP95Duration:
    def test_empty_durations(self, monitor):
        assert monitor._calculate_p95([]) == 0.0

    def test_single_duration(self, monitor):
        assert monitor._calculate_p95([100.0]) == 100.0

    def test_p95_calculation(self, monitor):
        durations = [float(i) for i in range(1, 101)]
        result = monitor._calculate_p95(durations)
        idx = int(100 * 0.95)
        expected = round(float(sorted(durations)[min(idx, 99)]), 1)
        assert result == expected

    def test_p95_small_set(self, monitor):
        durations = [10.0, 20.0, 30.0, 40.0, 50.0]
        result = monitor._calculate_p95(durations)
        idx = int(5 * 0.95)
        idx = min(idx, 4)
        assert result == round(sorted(durations)[idx], 1)

    def test_p95_in_summary(self, monitor):
        for i in range(20):
            monitor.record_query("fda_drugs", "success", duration_ms=float(i * 100))
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.p95_duration_ms > 0


class TestSingleton:
    def test_returns_same_instance(self):
        import source_health_monitor as shm
        shm._monitor = None
        m1 = get_source_health_monitor()
        m2 = get_source_health_monitor()
        assert m1 is m2
        shm._monitor = None

    def test_is_source_health_monitor(self):
        import source_health_monitor as shm
        shm._monitor = None
        m = get_source_health_monitor()
        assert isinstance(m, SourceHealthMonitor)
        shm._monitor = None

    def test_thread_safe_singleton(self):
        import source_health_monitor as shm
        shm._monitor = None
        instances = []
        barrier = threading.Barrier(10)

        def get_instance():
            barrier.wait()
            instances.append(get_source_health_monitor())

        threads = [threading.Thread(target=get_instance) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert all(inst is instances[0] for inst in instances)
        shm._monitor = None


class TestReset:
    def test_reset_clears_records(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.record_query("ema", "error")
        assert len(monitor._records) > 0
        monitor.reset()
        assert len(monitor._records) == 0

    def test_reset_summary_after_reset(self, monitor):
        monitor.record_query("fda_drugs", "success", duration_ms=100.0)
        monitor.reset()
        summary = monitor.get_source_summary("fda_drugs")
        assert summary.total_queries == 0

    def test_reset_dashboard_after_reset(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.reset()
        data = monitor.get_dashboard_data()
        assert data["active_sources"] == 0

    def test_reset_allows_new_records(self, monitor):
        monitor.record_query("fda_drugs", "success")
        monitor.reset()
        monitor.record_query("ema", "error")
        assert len(monitor._records) == 1
        assert "ema" in monitor._records


class TestHealthRecordToDict:
    def test_to_dict(self):
        rec = HealthRecord(source_id="test", status="success", duration_ms=100.0)
        d = rec.to_dict()
        assert d["source_id"] == "test"
        assert d["status"] == "success"
        assert d["duration_ms"] == 100.0
        assert "timestamp" in d
        assert d["error_message"] == ""
        assert d["quality_score"] == -1.0


class TestSourceHealthSummaryToDict:
    def test_to_dict_with_last_query_ago(self):
        summary = SourceHealthSummary(
            source_id="test",
            display_name="Test",
            last_query_time=time.time() - 10,
        )
        d = summary.to_dict()
        assert d["last_query_ago"] is not None
        assert d["last_query_ago"] >= 9.0

    def test_to_dict_no_last_query(self):
        summary = SourceHealthSummary(source_id="test", display_name="Test")
        d = summary.to_dict()
        assert d["last_query_ago"] is None


class TestQueryStatus:
    def test_status_values(self):
        assert QueryStatus.SUCCESS == "success"
        assert QueryStatus.ERROR == "error"
        assert QueryStatus.NOT_FOUND == "not_found"
        assert QueryStatus.TIMEOUT == "timeout"
        assert QueryStatus.SKIPPED == "skipped"
