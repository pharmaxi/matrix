"""
数据质量测试 Pytest 配置和 Fixtures

提供数据质量测试所需的配置、测试数据和工具函数。
"""
import os
import sys
from pathlib import Path
from typing import Dict, List, Any

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@pytest.fixture(scope="session")
def test_config() -> Dict[str, Any]:
    """
    测试配置 fixture。

    Returns:
        包含测试配置的字典
    """
    return {
        "timeout": 30,
        "retry_count": 3,
        "retry_delay": 1,
        "cache_enabled": True,
        "cache_ttl": 3600,
        "log_level": "INFO",
        "report_output_dir": "output/data_quality_reports",
        "max_concurrent_requests": 5,
    }


@pytest.fixture(scope="session")
def test_data_dir() -> Path:
    """
    测试数据目录 fixture。

    Returns:
        测试数据目录路径
    """
    data_dir = Path(__file__).parent / "test_data"
    data_dir.mkdir(exist_ok=True)
    return data_dir


@pytest.fixture(scope="session")
def test_drugs() -> List[Dict[str, Any]]:
    """
    测试药品列表 fixture。

    包含多种类型的测试药品，覆盖不同场景：
    - 常见药品（有丰富数据）
    - 罕见药品（数据稀少）
    - 组方药品（多成分）
    - 生物制剂

    Returns:
        测试药品信息列表
    """
    return [
        {
            "name": "dapagliflozin",
            "name_cn": "达格列净",
            "dosage_form": "片剂",
            "type": "small_molecule",
            "expected_sources": ["ema", "fda_drugs", "pubmed", "ich_m13a"],
        },
        {
            "name": "atorvastatin",
            "name_cn": "阿托伐他汀",
            "dosage_form": "片剂",
            "type": "small_molecule",
            "expected_sources": ["ema", "fda_drugs", "pubmed", "dailymed"],
        },
        {
            "name": "pembrolizumab",
            "name_cn": "帕博利珠单抗",
            "dosage_form": "注射液",
            "type": "biologic",
            "expected_sources": ["ema", "fda_drugs", "pubmed"],
        },
        {
            "name": "oseltamivir",
            "name_cn": "奥司他韦",
            "dosage_form": "胶囊",
            "type": "small_molecule",
            "expected_sources": ["ema", "fda_drugs", "pubmed", "ich_m13a"],
        },
        {
            "name": "metformin",
            "name_cn": "二甲双胍",
            "dosage_form": "片剂",
            "type": "small_molecule",
            "expected_sources": ["ema", "fda_drugs", "pubmed", "dailymed"],
        },
    ]


@pytest.fixture(scope="session")
def datasource_configs() -> Dict[str, Dict[str, Any]]:
    """
    数据源配置 fixture。

    包含所有支持的数据源配置信息：
    - API 端点
    - 超时设置
    - 认证信息
    - 数据格式

    Returns:
        数据源配置字典
    """
    return {
        "ema": {
            "name": "EMA (欧洲药品管理局)",
            "type": "api",
            "endpoint": "https://www.ema.europa.eu/en/medicines/human/EPAR",
            "json_url": "https://www.ema.europa.eu/en/medicines/human/EPAR/json",
            "timeout": 30,
            "requires_auth": False,
            "data_format": "json",
            "supports_pdf": True,
            "priority": 1,
        },
        "fda_drugs": {
            "name": "FDA Drugs (美国食品药品监督管理局药品数据库)",
            "type": "api",
            "endpoint": "https://api.fda.gov/drug/",
            "timeout": 30,
            "requires_auth": False,
            "data_format": "json",
            "supports_pdf": False,
            "priority": 2,
        },
        "fda_guidance": {
            "name": "FDA PSG (FDA 产品特定指南)",
            "type": "web_scraper",
            "endpoint": "https://www.fda.gov/drugs/guidance-compliance-regulatory-information",
            "timeout": 60,
            "requires_auth": False,
            "data_format": "html",
            "supports_pdf": True,
            "priority": 3,
        },
        "pubmed": {
            "name": "PubMed (医学文献数据库)",
            "type": "api",
            "endpoint": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/",
            "timeout": 30,
            "requires_auth": False,
            "data_format": "json",
            "supports_pdf": False,
            "priority": 4,
        },
        "ich_m13a": {
            "name": "ICH M13A (国际协调理事会指南)",
            "type": "pdf",
            "endpoint": "https://database.ich.org/sites/default/files/",
            "timeout": 60,
            "requires_auth": False,
            "data_format": "pdf",
            "supports_pdf": True,
            "priority": 5,
        },
        "dailymed": {
            "name": "DailyMed (美国药品标签数据库)",
            "type": "api",
            "endpoint": "https://dailymed.nlm.nih.gov/dailymed/",
            "timeout": 30,
            "requires_auth": False,
            "data_format": "xml",
            "supports_pdf": False,
            "priority": 6,
        },
        "pmda": {
            "name": "PMDA (日本药品医疗器械管理局)",
            "type": "web_scraper",
            "endpoint": "https://www.pmda.go.jp/",
            "timeout": 60,
            "requires_auth": False,
            "data_format": "html",
            "supports_pdf": True,
            "priority": 7,
        },
        "cde": {
            "name": "CDE (中国药品审评中心)",
            "type": "web_scraper",
            "endpoint": "https://www.cde.org.cn/",
            "timeout": 60,
            "requires_auth": False,
            "data_format": "html",
            "supports_pdf": True,
            "priority": 8,
        },
        "cde_reflisted": {
            "name": "CDE 参比制剂目录",
            "type": "api",
            "endpoint": "https://www.cde.org.cn/",
            "timeout": 60,
            "requires_auth": False,
            "data_format": "json",
            "supports_pdf": False,
            "priority": 9,
        },
    }


@pytest.fixture(scope="session")
def quality_thresholds() -> Dict[str, Dict[str, Any]]:
    """
    质量阈值配置 fixture。

    定义数据质量评估的各项阈值标准：
    - 完整性 (Completeness): 必填字段填充率
    - 准确性 (Accuracy): 数据格式正确率
    - 一致性 (Consistency): 跨数据源一致性
    - 有效性 (Validity): 数据值域有效性
    - 唯一性 (Uniqueness): 记录去重率
    - 及时性 (Timeliness): 数据更新频率

    Returns:
        质量阈值配置字典
    """
    return {
        "completeness": {
            "description": "完整性：必填字段的填充率",
            "threshold": 0.95,
            "critical_fields": [
                "drug_name",
                "active_substance",
                "source",
                "status",
            ],
            "optional_fields": [
                "dosage_form",
                "strength",
                "manufacturer",
                "approval_date",
            ],
        },
        "accuracy": {
            "description": "准确性：数据格式正确率",
            "threshold": 0.98,
            "validations": {
                "drug_name": r"^[a-zA-Z0-9\s\-]+$",
                "approval_date": r"^\d{4}-\d{2}-\d{2}$|^\d{2}/\d{2}/\d{4}$",
                "atc_code": r"^[A-Z]\d{2}[A-Z]{2}\d{2}$",
            },
        },
        "consistency": {
            "description": "一致性：跨数据源数据一致性",
            "threshold": 0.90,
            "cross_source_fields": [
                "active_substance",
                "dosage_form",
                "strength",
            ],
        },
        "validity": {
            "description": "有效性：数据值域有效性",
            "threshold": 0.95,
            "valid_values": {
                "status": ["success", "not_found", "error"],
                "medicine_status": ["Authorised", "Withdrawn", "Suspended", "Refused"],
                "type": ["small_molecule", "biologic", "vaccine", "other"],
            },
        },
        "uniqueness": {
            "description": "唯一性：记录去重率",
            "threshold": 0.99,
            "dedup_fields": [
                "drug_name",
                "source",
                "product_name",
            ],
        },
        "timeliness": {
            "description": "及时性：数据更新频率",
            "threshold_days": {
                "ema": 7,
                "fda_drugs": 1,
                "pubmed": 1,
                "cde": 30,
            },
            "max_age_days": 365,
        },
    }


@pytest.fixture
def sample_quality_report() -> Dict[str, Any]:
    """
    示例质量报告 fixture。

    Returns:
        示例质量报告数据
    """
    return {
        "report_id": "test_report_001",
        "generated_at": "2026-03-31T00:00:00",
        "datasource": "ema",
        "drug_name": "dapagliflozin",
        "metrics": {
            "completeness": 0.98,
            "accuracy": 0.99,
            "consistency": 0.95,
            "validity": 0.97,
            "uniqueness": 1.0,
            "timeliness": 0.92,
        },
        "overall_score": 0.97,
        "issues": [
            {
                "field": "approval_date",
                "type": "format_inconsistency",
                "severity": "low",
                "description": "日期格式不一致，存在多种格式",
            },
        ],
        "passed": True,
    }


@pytest.fixture
def mock_datasource_response():
    """
    模拟数据源响应 fixture。

    Returns:
        创建模拟响应的工厂函数
    """
    def _create_response(
        source: str,
        status: str = "success",
        data: Dict[str, Any] = None,
        error: str = None,
    ) -> Dict[str, Any]:
        response = {
            "source": source,
            "status": status,
            "timestamp": "2026-03-31T00:00:00",
        }
        if data:
            response["data"] = data
        if error:
            response["error"] = error
        return response
    return _create_response


@pytest.fixture
def temp_quality_report_dir(tmp_path) -> Path:
    """
    临时质量报告目录 fixture。

    Args:
        tmp_path: pytest 内置临时路径 fixture

    Returns:
        临时报告目录路径
    """
    report_dir = tmp_path / "quality_reports"
    report_dir.mkdir(exist_ok=True)
    return report_dir
