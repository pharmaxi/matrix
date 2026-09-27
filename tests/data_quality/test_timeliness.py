"""
数据更新频率监控测试

测试数据及时性相关功能：
- 数据时间戳检测
- 更新延迟告警
- 数据版本对比
- 更新频率验证
- 及时性评估

使用 pytest mark 标记：
- @pytest.mark.timeliness: 及时性测试
- @pytest.mark.quality: 数据质量测试
"""

import pytest
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from tests.data_quality.quality_metrics import TimelinessMetric


@pytest.mark.timeliness
@pytest.mark.quality
class TestTimestampDetection:
    """数据时间戳检测测试"""

    @pytest.fixture
    def valid_timestamps(self) -> List[Dict[str, str]]:
        """有效时间戳测试数据"""
        return [
            {"timestamp": "2026-03-31T10:00:00", "description": "ISO 格式"},
            {"timestamp": "2026-03-31T10:00:00Z", "description": "UTC 格式"},
            {"timestamp": "2026-03-31T10:00:00+08:00", "description": "带时区格式"},
            {"timestamp": "2026-03-15T08:30:45.123456", "description": "带微秒格式"},
        ]

    @pytest.fixture
    def invalid_timestamps(self) -> List[Dict[str, Any]]:
        """无效时间戳测试数据"""
        return [
            {"timestamp": "", "description": "空字符串"},
            {"timestamp": "invalid-date", "description": "无效格式"},
            {"timestamp": "2026/03/31", "description": "错误分隔符"},
            {"timestamp": "31-03-2026", "description": "错误顺序"},
        ]

    def test_timestamp_extraction(self, valid_timestamps: List[Dict[str, str]]) -> None:
        """测试时间戳正确提取"""
        metric = TimelinessMetric(threshold=48.0)

        for ts_data in valid_timestamps:
            result = metric.evaluate({"timestamp": ts_data["timestamp"]})

            assert result["status"] == "success", \
                f"时间戳提取失败 [{ts_data['description']}]: {result}"
            assert "timestamp" in result, \
                f"结果缺少 timestamp 字段 [{ts_data['description']}]"
            assert result["delay_hours"] is not None, \
                f"延迟时间计算失败 [{ts_data['description']}]"

    def test_timestamp_format_validation(self, invalid_timestamps: List[Dict[str, Any]]) -> None:
        """测试时间戳格式验证"""
        metric = TimelinessMetric(threshold=24.0)

        for ts_data in invalid_timestamps:
            if ts_data["timestamp"] == "":
                result = metric.evaluate({"timestamp": None})
                assert result["status"] == "error", \
                    f"空时间戳应返回错误 [{ts_data['description']}]: {result}"
            else:
                with pytest.raises(TypeError):
                    metric.evaluate({"timestamp": ts_data["timestamp"]})

    def test_timestamp_in_range(self) -> None:
        """测试时间戳在合理范围内"""
        metric = TimelinessMetric(threshold=24.0)

        now = datetime.now()
        recent_timestamp = (now - timedelta(hours=12)).isoformat()
        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"近期时间戳验证失败: {result}"
        assert result["delay_hours"] <= 24, \
            f"延迟时间应在阈值内: {result['delay_hours']}"
        assert result["passed"] is True, "近期时间戳应通过检查"

    def test_missing_timestamp_handling(self) -> None:
        """测试缺失时间戳处理"""
        metric = TimelinessMetric(threshold=24.0)

        result = metric.evaluate({})

        assert result["status"] == "error", "缺失时间戳应返回错误"
        assert result["message"] == "缺少时间戳", "错误消息不正确"
        assert result["delay_hours"] is None, "缺失时间戳时延迟应为 None"


@pytest.mark.timeliness
@pytest.mark.quality
class TestUpdateDelayAlert:
    """更新延迟告警测试"""

    @pytest.fixture
    def delay_thresholds(self) -> Dict[str, int]:
        """延迟阈值配置"""
        return {
            "minor": 24,
            "major": 72,
            "critical": 168,
        }

    def test_no_delay_alert(self) -> None:
        """测试无延迟时不告警"""
        metric = TimelinessMetric(threshold=24.0)

        now = datetime.now()
        recent_timestamp = (now - timedelta(hours=6)).isoformat()

        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"评估失败: {result}"
        assert result["passed"] is True, "无延迟应通过检查"
        assert result["delay_hours"] < 24, "延迟时间应小于阈值"

    def test_minor_delay_alert(self, delay_thresholds: Dict[str, int]) -> None:
        """测试轻微延迟告警"""
        metric = TimelinessMetric(threshold=float(delay_thresholds["minor"]))

        now = datetime.now()
        delayed_timestamp = (now - timedelta(hours=30)).isoformat()

        result = metric.evaluate({"timestamp": delayed_timestamp})

        assert result["status"] == "success", f"评估失败: {result}"
        assert result["passed"] is False, "轻微延迟应触发告警"
        assert result["delay_hours"] > delay_thresholds["minor"], \
            "延迟时间应超过阈值"

    def test_major_delay_alert(self, delay_thresholds: Dict[str, int]) -> None:
        """测试严重延迟告警"""
        metric = TimelinessMetric(threshold=float(delay_thresholds["major"]))

        now = datetime.now()
        major_delayed_timestamp = (now - timedelta(hours=96)).isoformat()

        result = metric.evaluate({"timestamp": major_delayed_timestamp})

        assert result["status"] == "success", f"评估失败: {result}"
        assert result["passed"] is False, "严重延迟应触发告警"
        assert result["delay_days"] > 3, "严重延迟应超过 3 天"

    def test_delay_threshold_by_source(self) -> None:
        """测试按数据源的延迟阈值"""
        source_thresholds = {
            "fda": 24,
            "ema": 168,
            "cde": 720,
            "pubmed": 24,
        }

        now = datetime.now()
        delayed_timestamp = (now - timedelta(hours=48)).isoformat()

        for source, threshold in source_thresholds.items():
            metric = TimelinessMetric(threshold=float(threshold))
            result = metric.evaluate({"timestamp": delayed_timestamp})

            if threshold >= 48:
                assert result["passed"] is True, \
                    f"{source} 数据源阈值 {threshold}h 应通过"
            else:
                assert result["passed"] is False, \
                    f"{source} 数据源阈值 {threshold}h 应告警"


@pytest.mark.timeliness
@pytest.mark.quality
class TestDataVersionComparison:
    """数据版本对比测试"""

    @pytest.fixture
    def old_version_data(self) -> Dict[str, Any]:
        """旧版本数据"""
        return {
            "version": "1.0.0",
            "records": [
                {"id": "1", "drug_name": "Aspirin", "dosage": "100mg"},
                {"id": "2", "drug_name": "Ibuprofen", "dosage": "200mg"},
                {"id": "3", "drug_name": "Paracetamol", "dosage": "500mg"},
            ],
            "record_count": 3,
            "checksum": "abc123",
        }

    @pytest.fixture
    def new_version_data(self) -> Dict[str, Any]:
        """新版本数据"""
        return {
            "version": "1.1.0",
            "records": [
                {"id": "1", "drug_name": "Aspirin", "dosage": "100mg"},
                {"id": "2", "drug_name": "Ibuprofen", "dosage": "400mg"},
                {"id": "3", "drug_name": "Paracetamol", "dosage": "500mg"},
                {"id": "4", "drug_name": "Naproxen", "dosage": "250mg"},
            ],
            "record_count": 4,
            "checksum": "def456",
        }

    def test_version_change_detection(
        self,
        old_version_data: Dict[str, Any],
        new_version_data: Dict[str, Any]
    ) -> None:
        """测试版本变化检测"""
        assert old_version_data["version"] != new_version_data["version"], \
            "版本号应发生变化"
        assert old_version_data["checksum"] != new_version_data["checksum"], \
            "校验和应发生变化"

    def test_data_diff_detection(
        self,
        old_version_data: Dict[str, Any],
        new_version_data: Dict[str, Any]
    ) -> None:
        """测试数据差异检测"""
        old_records = {r["id"]: r for r in old_version_data["records"]}
        new_records = {r["id"]: r for r in new_version_data["records"]}

        changed_records = []
        for record_id, old_record in old_records.items():
            if record_id in new_records:
                new_record = new_records[record_id]
                if old_record != new_record:
                    changed_records.append({
                        "id": record_id,
                        "old": old_record,
                        "new": new_record
                    })

        assert len(changed_records) > 0, "应检测到数据变化"
        assert any(r["id"] == "2" for r in changed_records), \
            "应检测到 Ibuprofen 剂量变化"

    def test_new_record_detection(
        self,
        old_version_data: Dict[str, Any],
        new_version_data: Dict[str, Any]
    ) -> None:
        """测试新增记录检测"""
        old_ids = {r["id"] for r in old_version_data["records"]}
        new_ids = {r["id"] for r in new_version_data["records"]}

        added_ids = new_ids - old_ids
        added_records = [
            r for r in new_version_data["records"]
            if r["id"] in added_ids
        ]

        assert len(added_records) > 0, "应检测到新增记录"
        assert any(r["id"] == "4" for r in added_records), \
            "应检测到 Naproxen 新增"

    def test_removed_record_detection(
        self,
        old_version_data: Dict[str, Any],
        new_version_data: Dict[str, Any]
    ) -> None:
        """测试删除记录检测"""
        old_ids = {r["id"] for r in old_version_data["records"]}
        new_ids = {r["id"] for r in new_version_data["records"]}

        removed_ids = old_ids - new_ids

        assert len(removed_ids) == 0, "此场景无删除记录"

        removed_test_old = {
            "version": "1.0.0",
            "records": [
                {"id": "1", "drug_name": "Aspirin", "dosage": "100mg"},
                {"id": "2", "drug_name": "Ibuprofen", "dosage": "200mg"},
                {"id": "3", "drug_name": "Paracetamol", "dosage": "500mg"},
                {"id": "5", "drug_name": "Diclofenac", "dosage": "50mg"},
            ]
        }
        removed_test_old_ids = {r["id"] for r in removed_test_old["records"]}
        removed_detected = removed_test_old_ids - new_ids

        assert "5" in removed_detected, "应检测到 Diclofenac 删除"


@pytest.mark.timeliness
@pytest.mark.quality
class TestUpdateFrequencyValidation:
    """更新频率验证测试"""

    @pytest.fixture
    def update_frequency_config(self) -> Dict[str, Dict[str, Any]]:
        """更新频率配置"""
        return {
            "fda": {
                "expected_frequency": "daily",
                "max_delay_hours": 24,
                "description": "FDA 数据应每日更新",
            },
            "ema": {
                "expected_frequency": "weekly",
                "max_delay_hours": 168,
                "description": "EMA 数据应每周更新",
            },
            "cde": {
                "expected_frequency": "monthly",
                "max_delay_hours": 720,
                "description": "CDE 数据应每月更新",
            },
            "pubmed": {
                "expected_frequency": "daily",
                "max_delay_hours": 24,
                "description": "PubMed 数据应每日更新",
            },
        }

    def test_fda_update_frequency(
        self,
        update_frequency_config: Dict[str, Dict[str, Any]]
    ) -> None:
        """测试 FDA 数据更新频率（每日）"""
        config = update_frequency_config["fda"]
        metric = TimelinessMetric(threshold=float(config["max_delay_hours"]))

        now = datetime.now()
        recent_timestamp = (now - timedelta(hours=12)).isoformat()

        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"FDA 更新频率验证失败: {result}"
        assert result["passed"] is True, "FDA 数据应在更新周期内"
        assert result["delay_hours"] < config["max_delay_hours"], \
            f"FDA 延迟应小于 {config['max_delay_hours']} 小时"

    def test_ema_update_frequency(
        self,
        update_frequency_config: Dict[str, Dict[str, Any]]
    ) -> None:
        """测试 EMA 数据更新频率（每周）"""
        config = update_frequency_config["ema"]
        metric = TimelinessMetric(threshold=float(config["max_delay_hours"]))

        now = datetime.now()
        recent_timestamp = (now - timedelta(days=5)).isoformat()

        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"EMA 更新频率验证失败: {result}"
        assert result["passed"] is True, "EMA 数据应在更新周期内"
        assert result["delay_days"] < 7, "EMA 延迟应小于 7 天"

    def test_cde_update_frequency(
        self,
        update_frequency_config: Dict[str, Dict[str, Any]]
    ) -> None:
        """测试 CDE 数据更新频率（每月）"""
        config = update_frequency_config["cde"]
        metric = TimelinessMetric(threshold=float(config["max_delay_hours"]))

        now = datetime.now()
        recent_timestamp = (now - timedelta(days=20)).isoformat()

        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"CDE 更新频率验证失败: {result}"
        assert result["passed"] is True, "CDE 数据应在更新周期内"
        assert result["delay_days"] < 30, "CDE 延迟应小于 30 天"

    def test_pubmed_update_frequency(
        self,
        update_frequency_config: Dict[str, Dict[str, Any]]
    ) -> None:
        """测试 PubMed 数据更新频率（每日）"""
        config = update_frequency_config["pubmed"]
        metric = TimelinessMetric(threshold=float(config["max_delay_hours"]))

        now = datetime.now()
        recent_timestamp = (now - timedelta(hours=18)).isoformat()

        result = metric.evaluate({"timestamp": recent_timestamp})

        assert result["status"] == "success", f"PubMed 更新频率验证失败: {result}"
        assert result["passed"] is True, "PubMed 数据应在更新周期内"
        assert result["delay_hours"] < config["max_delay_hours"], \
            f"PubMed 延迟应小于 {config['max_delay_hours']} 小时"


@pytest.mark.timeliness
@pytest.mark.quality
class TestTimelinessAssessment:
    """及时性评估测试"""

    @pytest.fixture
    def assessment_test_cases(self) -> List[Dict[str, Any]]:
        """及时性评估测试用例"""
        now = datetime.now()
        return [
            {
                "name": "最新数据",
                "timestamp": (now - timedelta(hours=1)).isoformat(),
                "expected_score_range": (0.9, 1.0),
                "expected_passed": True,
            },
            {
                "name": "近期数据",
                "timestamp": (now - timedelta(hours=12)).isoformat(),
                "expected_score_range": (0.4, 0.6),
                "expected_passed": True,
            },
            {
                "name": "超期数据",
                "timestamp": (now - timedelta(hours=48)).isoformat(),
                "expected_score_range": (0.0, 0.1),
                "expected_passed": False,
            },
        ]

    def test_timeliness_score_calculation(
        self,
        assessment_test_cases: List[Dict[str, Any]]
    ) -> None:
        """测试及时性得分计算"""
        metric = TimelinessMetric(threshold=24.0)

        for case in assessment_test_cases:
            result = metric.evaluate({"timestamp": case["timestamp"]})

            assert result["status"] == "success", \
                f"[{case['name']}] 评估失败: {result}"

            score = metric.get_score()
            min_score, max_score = case["expected_score_range"]

            assert min_score <= score <= max_score, \
                f"[{case['name']}] 得分 {score} 不在预期范围 [{min_score}, {max_score}]"

    def test_timeliness_threshold_check(
        self,
        assessment_test_cases: List[Dict[str, Any]]
    ) -> None:
        """测试及时性阈值检查"""
        metric = TimelinessMetric(threshold=24.0)

        for case in assessment_test_cases:
            result = metric.evaluate({"timestamp": case["timestamp"]})

            assert result["passed"] == case["expected_passed"], \
                f"[{case['name']}] 通过状态应为 {case['expected_passed']}"

    def test_timeliness_report_generation(self) -> None:
        """测试及时性报告生成"""
        metric = TimelinessMetric(threshold=24.0)

        now = datetime.now()
        timestamp = (now - timedelta(hours=6)).isoformat()

        result = metric.evaluate({"timestamp": timestamp})

        assert "status" in result, "报告缺少 status 字段"
        assert "timestamp" in result, "报告缺少 timestamp 字段"
        assert "delay_hours" in result, "报告缺少 delay_hours 字段"
        assert "delay_days" in result, "报告缺少 delay_days 字段"
        assert "max_delay_hours" in result, "报告缺少 max_delay_hours 字段"
        assert "passed" in result, "报告缺少 passed 字段"

        assert result["max_delay_hours"] == 24, \
            f"最大延迟阈值应为 24，实际为 {result['max_delay_hours']}"

        report = {
            "metric_name": metric.name,
            "threshold": metric.threshold,
            "score": metric.get_score(),
            "passed": metric.is_passed(),
            "details": result,
        }

        assert report["metric_name"] == "及时性", "评估器名称不正确"
        assert report["threshold"] == 24.0, "阈值不正确"
        assert 0.0 <= report["score"] <= 1.0, "得分应在 0-1 范围内"
