"""
tests/data_quality/test_loading.py
=================================
数据加载测试模块

测试覆盖：
- JSON 文件加载测试
- Excel 文件加载测试
- PDF 文件存储测试
- 数据存储集成测试

每个测试类验证：
- 文件正确创建
- 文件编码正确
- 数据结构符合预期
- 数据完整性
"""

import json
import pytest
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime
from unittest.mock import MagicMock, patch

from openpyxl import Workbook, load_workbook

from sources_data import DataSourceStorage, get_storage
from tests.data_quality.quality_metrics import CompletenessMetric, AccuracyMetric


# ════════════════════════════════════════════════════════════════════
# JSON 文件加载测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
class TestJSONLoading:
    """JSON 文件加载测试类"""

    @pytest.fixture
    def sample_json_data(self) -> Dict[str, Any]:
        """模拟 JSON 数据"""
        return {
            "status": "success",
            "drug_name": "dapagliflozin",
            "source": "FDA openFDA",
            "timestamp": "2026-03-31T10:00:00",
            "data": {
                "brand_name": "Farxiga",
                "generic_name": "dapagliflozin",
                "manufacturer": "AstraZeneca",
                "approval_date": "2014-01-08",
                "dosage_form": "tablet",
                "strength": ["5mg", "10mg"],
                "indications": [
                    "Type 2 Diabetes Mellitus",
                    "Heart Failure"
                ]
            }
        }

    @pytest.fixture
    def temp_storage(self, tmp_path: Path) -> DataSourceStorage:
        """创建临时存储实例"""
        storage = DataSourceStorage("test_json", "Test JSON Storage")
        storage.storage_dir = tmp_path / "test_json"
        storage.storage_dir.mkdir(parents=True, exist_ok=True)
        storage.index_manager.source_dir = storage.storage_dir
        return storage

    def test_json_file_creation(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试 JSON 文件正确创建"""
        file_path = temp_storage.save_json("dapagliflozin", sample_json_data)

        assert file_path.exists()
        assert file_path.suffix == ".json"
        assert "dapagliflozin" in file_path.name.lower()

    def test_json_encoding(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试 JSON 文件编码正确（UTF-8）"""
        chinese_data = {
            "status": "success",
            "drug_name": "达格列净",
            "source": "CDE参比制剂",
            "data": {
                "中文名称": "达格列净片",
                "生产企业": "阿斯利康"
            }
        }

        file_path = temp_storage.save_json("达格列净", chinese_data)

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        assert "达格列净" in content
        assert "阿斯利康" in content

        loaded_data = json.loads(content)
        assert loaded_data["drug_name"] == "达格列净"

    def test_json_structure(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试 JSON 结构符合预期"""
        file_path = temp_storage.save_json("dapagliflozin", sample_json_data)

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        required_keys = ["status", "drug_name", "source", "data"]
        for key in required_keys:
            assert key in loaded_data

        assert loaded_data["status"] == "success"
        assert isinstance(loaded_data["data"], dict)
        assert isinstance(loaded_data["data"]["strength"], list)

    def test_json_data_integrity(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试 JSON 数据完整性"""
        file_path = temp_storage.save_json("dapagliflozin", sample_json_data)

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert loaded_data["drug_name"] == sample_json_data["drug_name"]
        assert loaded_data["source"] == sample_json_data["source"]
        assert loaded_data["data"]["brand_name"] == sample_json_data["data"]["brand_name"]
        assert loaded_data["data"]["strength"] == sample_json_data["data"]["strength"]

        completeness_metric = CompletenessMetric(threshold=0.95)
        evaluation_data = {
            "records": [loaded_data],
            "required_fields": ["status", "drug_name", "source", "data"]
        }
        result = completeness_metric.evaluate(evaluation_data)
        assert result["status"] == "success"

    def test_json_loading_from_disk(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试从磁盘加载 JSON 文件"""
        file_path = temp_storage.save_json("dapagliflozin", sample_json_data)

        assert file_path.exists()

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert loaded_data is not None
        assert isinstance(loaded_data, dict)
        assert loaded_data["drug_name"] == "dapagliflozin"

        accuracy_metric = AccuracyMetric(threshold=0.90)
        format_rules = {
            "timestamp": "datetime",
            "approval_date": "date"
        }
        evaluation_data = {
            "records": [loaded_data["data"]],
            "format_rules": format_rules
        }
        result = accuracy_metric.evaluate(evaluation_data)
        assert result["status"] == "success"


# ════════════════════════════════════════════════════════════════════
# Excel 文件加载测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
class TestExcelLoading:
    """Excel 文件加载测试类"""

    @pytest.fixture
    def sample_excel_content(self) -> bytes:
        """创建示例 Excel 文件内容"""
        wb = Workbook()
        ws = wb.active
        ws.title = "CDE参比制剂"

        headers = ["药品名称", "规格", "剂型", "持证商", "来源类型", "发布日期"]
        ws.append(headers)

        data_rows = [
            ["阿托伐他汀钙片", "10mg", "片剂", "Pfizer", "原研进口", "2024-01-15"],
            ["阿托伐他汀钙片", "20mg", "片剂", "Pfizer", "原研进口", "2024-01-15"],
            ["阿托伐他汀钙片", "40mg", "片剂", "Pfizer", "原研进口", "2024-01-15"],
        ]
        for row in data_rows:
            ws.append(row)

        import io
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()

    @pytest.fixture
    def temp_storage(self, tmp_path: Path) -> DataSourceStorage:
        """创建临时存储实例"""
        storage = DataSourceStorage("test_excel", "Test Excel Storage")
        storage.storage_dir = tmp_path / "test_excel"
        storage.storage_dir.mkdir(parents=True, exist_ok=True)
        storage.index_manager.source_dir = storage.storage_dir
        return storage

    def test_excel_file_creation(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试 Excel 文件正确创建"""
        file_path = temp_storage.save_excel("atorvastatin", sample_excel_content)

        assert file_path.exists()
        assert file_path.suffix == ".xlsx"
        assert "atorvastatin" in file_path.name.lower()

    def test_excel_headers(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试 Excel 表头正确"""
        file_path = temp_storage.save_excel("atorvastatin", sample_excel_content)

        wb = load_workbook(file_path)
        ws = wb.active

        headers = [cell.value for cell in ws[1]]

        assert "药品名称" in headers
        assert "规格" in headers
        assert "剂型" in headers
        assert "持证商" in headers

    def test_excel_data_rows(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试 Excel 数据行完整"""
        file_path = temp_storage.save_excel("atorvastatin", sample_excel_content)

        wb = load_workbook(file_path)
        ws = wb.active

        data_rows = list(ws.iter_rows(min_row=2, values_only=True))

        assert len(data_rows) == 3

        first_row = data_rows[0]
        assert first_row[0] == "阿托伐他汀钙片"
        assert first_row[1] == "10mg"
        assert first_row[2] == "片剂"

    def test_excel_format(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试 Excel 格式正确"""
        file_path = temp_storage.save_excel("atorvastatin", sample_excel_content)

        wb = load_workbook(file_path)

        assert len(wb.sheetnames) >= 1

        ws = wb.active
        assert ws.max_row == 4
        assert ws.max_column == 6

        for cell in ws[1]:
            assert cell.value is not None

    def test_excel_loading_from_disk(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试从磁盘加载 Excel 文件"""
        file_path = temp_storage.save_excel("atorvastatin", sample_excel_content)

        assert file_path.exists()

        wb = load_workbook(file_path)
        ws = wb.active

        all_rows = list(ws.iter_rows(values_only=True))

        assert len(all_rows) > 0

        records = []
        headers = all_rows[0]
        for row in all_rows[1:]:
            record = dict(zip(headers, row))
            records.append(record)

        completeness_metric = CompletenessMetric(threshold=0.90)
        evaluation_data = {
            "records": records,
            "required_fields": ["药品名称", "规格", "剂型"]
        }
        result = completeness_metric.evaluate(evaluation_data)
        assert result["status"] == "success"


# ════════════════════════════════════════════════════════════════════
# PDF 文件存储测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
class TestPDFStorage:
    """PDF 文件存储测试类"""

    @pytest.fixture
    def sample_pdf_content(self) -> bytes:
        """创建示例 PDF 文件内容（最小有效 PDF）"""
        minimal_pdf = b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
/Kids [3 0 R]
/Count 1
>>
endobj
3 0 obj
<<
/Type /Page
/Parent 2 0 R
/MediaBox [0 0 612 792]
>>
endobj
xref
0 4
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
trailer
<<
/Size 4
/Root 1 0 R
>>
startxref
190
%%EOF
"""
        return minimal_pdf

    @pytest.fixture
    def temp_storage(self, tmp_path: Path) -> DataSourceStorage:
        """创建临时存储实例"""
        storage = DataSourceStorage("test_pdf", "Test PDF Storage")
        storage.storage_dir = tmp_path / "test_pdf"
        storage.storage_dir.mkdir(parents=True, exist_ok=True)
        storage.index_manager.source_dir = storage.storage_dir
        return storage

    def test_pdf_file_creation(
        self,
        temp_storage: DataSourceStorage,
        sample_pdf_content: bytes
    ) -> None:
        """测试 PDF 文件正确创建"""
        file_path = temp_storage.save_pdf(
            "dapagliflozin",
            "Forxiga",
            sample_pdf_content
        )

        assert file_path.exists()
        assert file_path.suffix == ".pdf"
        assert "dapagliflozin" in file_path.name.lower()
        assert "forxiga" in file_path.name.lower()

    def test_pdf_file_integrity(
        self,
        temp_storage: DataSourceStorage,
        sample_pdf_content: bytes
    ) -> None:
        """测试 PDF 文件完整性"""
        file_path = temp_storage.save_pdf(
            "dapagliflozin",
            "Forxiga",
            sample_pdf_content
        )

        with open(file_path, "rb") as f:
            content = f.read()

        assert content.startswith(b"%PDF-")
        assert b"%%EOF" in content

        assert len(content) == len(sample_pdf_content)

    def test_pdf_file_readability(
        self,
        temp_storage: DataSourceStorage,
        sample_pdf_content: bytes
    ) -> None:
        """测试 PDF 文件可读性"""
        file_path = temp_storage.save_pdf(
            "dapagliflozin",
            "Forxiga",
            sample_pdf_content
        )

        with open(file_path, "rb") as f:
            header = f.read(8)

        assert header.startswith(b"%PDF-")

        with open(file_path, "rb") as f:
            content = f.read()
            assert b"/Type /Catalog" in content or b"/Type/Catalog" in content

    def test_pdf_file_size(
        self,
        temp_storage: DataSourceStorage,
        sample_pdf_content: bytes
    ) -> None:
        """测试 PDF 文件大小合理"""
        file_path = temp_storage.save_pdf(
            "dapagliflozin",
            "Forxiga",
            sample_pdf_content
        )

        file_size = file_path.stat().st_size

        assert file_size > 0
        assert file_size == len(sample_pdf_content)

        assert file_size < 100 * 1024 * 1024


# ════════════════════════════════════════════════════════════════════
# 数据存储集成测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
@pytest.mark.integration
class TestDataStorageIntegration:
    """数据存储集成测试类"""

    @pytest.fixture
    def temp_storage(self, tmp_path: Path) -> DataSourceStorage:
        """创建临时存储实例"""
        storage = DataSourceStorage("test_integration", "Test Integration Storage")
        storage.storage_dir = tmp_path / "test_integration"
        storage.storage_dir.mkdir(parents=True, exist_ok=True)
        storage.index_manager.source_dir = storage.storage_dir
        return storage

    @pytest.fixture
    def sample_json_data(self) -> Dict[str, Any]:
        """模拟 JSON 数据"""
        return {
            "status": "success",
            "drug_name": "metformin",
            "source": "EMA",
            "timestamp": "2026-03-31T12:00:00",
            "data": {
                "brand_name": "Glucophage",
                "generic_name": "metformin hydrochloride",
                "dosage_forms": ["tablet", "solution"]
            }
        }

    @pytest.fixture
    def sample_excel_content(self) -> bytes:
        """创建示例 Excel 文件内容"""
        wb = Workbook()
        ws = wb.active
        ws.title = "数据"

        headers = ["字段", "值"]
        ws.append(headers)
        ws.append(["药品名称", "二甲双胍"])
        ws.append(["剂型", "片剂"])

        import io
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()

    @pytest.fixture
    def sample_pdf_content(self) -> bytes:
        """创建示例 PDF 文件内容"""
        return b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\ntrailer\n<<\n/Root 1 0 R\n>>\n%%EOF"

    def test_save_and_load_json(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any]
    ) -> None:
        """测试 JSON 保存和加载流程"""
        file_path = temp_storage.save_json("metformin", sample_json_data)

        assert file_path.exists()

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert loaded_data["drug_name"] == sample_json_data["drug_name"]
        assert loaded_data["source"] == sample_json_data["source"]

        index = temp_storage.get_index()
        assert "files" in index
        assert len(index["files"]) >= 1

        saved_file = index["files"][0]
        assert saved_file["type"] == "json"
        assert saved_file["drug_name"] == "metformin"

    def test_save_and_load_excel(
        self,
        temp_storage: DataSourceStorage,
        sample_excel_content: bytes
    ) -> None:
        """测试 Excel 保存和加载流程"""
        file_path = temp_storage.save_excel("metformin", sample_excel_content)

        assert file_path.exists()
        assert file_path.suffix == ".xlsx"

        wb = load_workbook(file_path)
        ws = wb.active

        assert ws.max_row >= 1

        index = temp_storage.get_index()
        excel_files = [f for f in index["files"] if f["type"] == "excel"]
        assert len(excel_files) >= 1

    def test_save_and_load_pdf(
        self,
        temp_storage: DataSourceStorage,
        sample_pdf_content: bytes
    ) -> None:
        """测试 PDF 保存和加载流程"""
        file_path = temp_storage.save_pdf(
            "metformin",
            "Glucophage",
            sample_pdf_content
        )

        assert file_path.exists()
        assert file_path.suffix == ".pdf"

        with open(file_path, "rb") as f:
            content = f.read()

        assert content.startswith(b"%PDF-")

        index = temp_storage.get_index()
        pdf_files = [f for f in index["files"] if f["type"] == "pdf"]
        assert len(pdf_files) >= 1

        saved_pdf = pdf_files[0]
        assert saved_pdf["drug_name"] == "metformin"
        assert "product_name" in saved_pdf

    def test_index_update(
        self,
        temp_storage: DataSourceStorage,
        sample_json_data: Dict[str, Any],
        sample_excel_content: bytes,
        sample_pdf_content: bytes
    ) -> None:
        """测试索引文件更新"""
        temp_storage.save_json("metformin", sample_json_data)
        temp_storage.save_excel("metformin", sample_excel_content)
        temp_storage.save_pdf("metformin", "Glucophage", sample_pdf_content)

        index = temp_storage.get_index()

        assert "files" in index
        assert len(index["files"]) == 3

        assert "drug_index" in index
        assert "metformin" in index["drug_index"]
        assert len(index["drug_index"]["metformin"]) == 3

        file_types = [f["type"] for f in index["files"]]
        assert "json" in file_types
        assert "excel" in file_types
        assert "pdf" in file_types

        assert index.get("source_key") == "test_integration"
        assert index.get("source_name") == "Test Integration Storage"
        assert "updated_at" in index
        assert "total_files" in index
        assert index["total_files"] == 3


# ════════════════════════════════════════════════════════════════════
# 数据加载错误处理测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
class TestLoadingErrorHandling:
    """数据加载错误处理测试类"""

    @pytest.fixture
    def temp_storage(self, tmp_path: Path) -> DataSourceStorage:
        """创建临时存储实例"""
        storage = DataSourceStorage("test_error", "Test Error Storage")
        storage.storage_dir = tmp_path / "test_error"
        storage.storage_dir.mkdir(parents=True, exist_ok=True)
        storage.index_manager.source_dir = storage.storage_dir
        return storage

    def test_json_with_special_characters(
        self,
        temp_storage: DataSourceStorage
    ) -> None:
        """测试包含特殊字符的 JSON 数据"""
        special_data = {
            "drug_name": "test\u0000drug",
            "description": "包含特殊字符: \n\t\r",
            "unicode": "\u4e2d\u6587\u6570\u636e"
        }

        file_path = temp_storage.save_json("special", special_data)

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert loaded_data["unicode"] == "中文数据"

    def test_empty_json_data(
        self,
        temp_storage: DataSourceStorage
    ) -> None:
        """测试空 JSON 数据"""
        empty_data = {}

        file_path = temp_storage.save_json("empty", empty_data)

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert loaded_data == {}

    def test_large_json_data(
        self,
        temp_storage: DataSourceStorage
    ) -> None:
        """测试大型 JSON 数据"""
        large_data = {
            "drug_name": "large_test",
            "items": [{"id": i, "value": f"item_{i}"} for i in range(1000)]
        }

        file_path = temp_storage.save_json("large", large_data)

        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        assert len(loaded_data["items"]) == 1000

    def test_concurrent_file_operations(
        self,
        temp_storage: DataSourceStorage
    ) -> None:
        """测试并发文件操作"""
        import threading

        results = []
        errors = []

        def save_file(index: int) -> None:
            try:
                data = {"index": index, "drug_name": f"drug_{index}"}
                file_path = temp_storage.save_json(f"drug_{index}", data)
                results.append(file_path)
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=save_file, args=(i,))
            for i in range(5)
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 5


# ════════════════════════════════════════════════════════════════════
# 数据源存储实例测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.loading
class TestStorageInstances:
    """数据源存储实例测试类"""

    def test_get_storage_by_key(self) -> None:
        """测试通过键名获取存储实例"""
        storage = get_storage("fda_drugs")

        assert storage is not None
        assert storage.source_key == "02_fda_drugs"
        assert storage.source_name == "FDA openFDA"

    def test_get_storage_by_full_key(self) -> None:
        """测试通过完整键名获取存储实例"""
        storage = get_storage("05_ema")

        assert storage is not None
        assert storage.source_key == "05_ema"

    def test_get_storage_invalid_key(self) -> None:
        """测试无效键名获取存储实例"""
        with pytest.raises(ValueError):
            get_storage("invalid_source")

    def test_storage_instance_caching(self) -> None:
        """测试存储实例缓存"""
        storage1 = get_storage("ema")
        storage2 = get_storage("ema")

        assert storage1 is storage2

    def test_storage_directory_creation(self) -> None:
        """测试存储目录创建"""
        storage = get_storage("pubmed")

        assert storage.storage_dir.exists()
        assert storage.storage_dir.name == "10_pubmed"
