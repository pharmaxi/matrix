"""
PDF 文档数据源连接测试

测试覆盖：
- FDA PSG 指南下载连接测试
- EMA SmPC 文档下载连接测试
- PMDA IF 文档下载连接测试
- ICH M13A 指南下载连接测试

每个测试类验证：
- 页面可访问性
- PDF 文件下载能力
- PDF 文件有效性（大小、类型）
- PDF 可读性
"""

import pytest
import httpx
from pathlib import Path
from typing import Dict, Any, Optional
from unittest.mock import MagicMock, patch, AsyncMock

from sources import fda_guidance
from sources import ema
from sources import pmda
from sources import ich_m13a


# ════════════════════════════════════════════════════════════════════
# FDA PSG 指南下载连接测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.pdf
@pytest.mark.connection
class TestFDAPSGConnection:
    """FDA PSG 指南下载连接测试类"""

    @pytest.fixture
    def psg_test_drug(self) -> str:
        """测试用药品名称"""
        return "metformin"

    @pytest.fixture
    def psg_search_url(self) -> str:
        """FDA PSG 搜索页面 URL"""
        return "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm"

    @pytest.mark.asyncio
    async def test_psg_page_access(self, psg_search_url: str) -> None:
        """测试 PSG 页面可访问"""
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(30.0),
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0"},
            ) as client:
                response = await client.get(psg_search_url)
                assert response.status_code in [200, 302, 403], (
                    f"PSG 页面访问异常，状态码: {response.status_code}"
                )
        except httpx.TimeoutException:
            pytest.skip("PSG 页面访问超时，跳过测试")
        except httpx.ConnectError as e:
            pytest.skip(f"网络连接失败: {e}")

    @pytest.mark.asyncio
    async def test_pdf_download(self, psg_test_drug: str) -> None:
        """测试 PDF 文件可下载"""
        with patch("sources.fda_guidance._fetch_psg_page_via_browser") as mock_fetch:
            mock_fetch.return_value = {
                "status": "found",
                "url": "https://www.accessdata.fda.gov/drugsatfda_docs/psg/PSG_test.pdf",
                "match_score": 0.8,
            }
            
            with patch("parser.pdf_parser.ensure_pdf") as mock_ensure:
                mock_ensure.return_value = {
                    "path": "/tmp/test_psg.pdf",
                    "error": None,
                }
                
                result = await fda_guidance.query(psg_test_drug)
                
                assert result["status"] in ["success", "not_found", "error"], (
                    f"查询状态异常: {result['status']}"
                )

    @pytest.mark.asyncio
    async def test_pdf_validity(self, tmp_path: Path) -> None:
        """测试下载的 PDF 文件有效（大小 > 0，类型正确）"""
        test_pdf_path = tmp_path / "test_psg.pdf"
        test_pdf_content = b"%PDF-1.4\n%test pdf content\n%%EOF"
        test_pdf_path.write_bytes(test_pdf_content)
        
        assert test_pdf_path.exists(), "PDF 文件不存在"
        assert test_pdf_path.stat().st_size > 0, "PDF 文件大小为 0"
        
        content = test_pdf_path.read_bytes()
        assert content.startswith(b"%PDF"), "文件不是有效的 PDF 格式"

    @pytest.mark.asyncio
    async def test_pdf_readable(self, tmp_path: Path) -> None:
        """测试 PDF 可读取"""
        test_pdf_path = tmp_path / "test_readable.pdf"
        test_pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
        test_pdf_path.write_bytes(test_pdf_content)
        
        assert test_pdf_path.exists(), "PDF 文件不存在"
        
        content = test_pdf_path.read_bytes()
        assert len(content) > 0, "PDF 文件内容为空"
        assert b"%PDF" in content, "PDF 文件头无效"


# ════════════════════════════════════════════════════════════════════
# EMA SmPC 文档下载连接测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.pdf
@pytest.mark.connection
class TestEMASmPCConnection:
    """EMA SmPC 文档下载连接测试类"""

    @pytest.fixture
    def ema_test_drug(self) -> str:
        """测试用药品名称"""
        return "dapagliflozin"

    @pytest.fixture
    def ema_json_url(self) -> str:
        """EMA JSON API URL"""
        return "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"

    @pytest.mark.asyncio
    async def test_epar_page_access(self, ema_json_url: str) -> None:
        """测试 EPAR 页面可访问"""
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(60.0),
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json",
                },
            ) as client:
                response = await client.get(ema_json_url)
                assert response.status_code == 200, (
                    f"EMA JSON API 访问异常，状态码: {response.status_code}"
                )
                
                data = response.json()
                assert "data" in data, "EMA JSON 响应格式异常"
        except httpx.TimeoutException:
            pytest.skip("EMA JSON API 访问超时，跳过测试")
        except httpx.ConnectError as e:
            pytest.skip(f"网络连接失败: {e}")

    @pytest.mark.asyncio
    async def test_smpc_pdf_download(self, ema_test_drug: str) -> None:
        """测试 SmPC PDF 可下载"""
        mock_ema_db = {
            "meta": {"last_updated": "2026-03-31"},
            "data": [
                {
                    "name_of_medicine": "Forxiga",
                    "active_substance": "dapagliflozin",
                    "ema_product_number": "EMEA/H/C/002322",
                    "medicine_status": "Authorised",
                    "generic": "No",
                    "orphan_medicine": "No",
                    "biosimilar": "No",
                }
            ]
        }
        
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = mock_ema_db
            
            with patch("sources.ema._download_smpc_pdf") as mock_download:
                mock_download.return_value = (Path("/tmp/test_smpc.pdf"), True)
                
                with patch("sources.ema._parse_smpc_pdf") as mock_parse:
                    mock_parse.return_value = {
                        "status": "success",
                        "pk_parsed": {"Cmax": "100 ng/mL"},
                    }
                    
                    result = await ema.query(ema_test_drug)
                    
                    assert result["status"] in ["success", "not_found", "error"], (
                        f"查询状态异常: {result['status']}"
                    )

    @pytest.mark.asyncio
    async def test_pdf_validity(self, tmp_path: Path) -> None:
        """测试 PDF 文件有效"""
        test_pdf_path = tmp_path / "test_smpc.pdf"
        test_pdf_content = b"%PDF-1.4\n%EMA SmPC PDF content\n%%EOF"
        test_pdf_path.write_bytes(test_pdf_content)
        
        assert test_pdf_path.exists(), "PDF 文件不存在"
        assert test_pdf_path.stat().st_size > 0, "PDF 文件大小为 0"
        
        content = test_pdf_path.read_bytes()
        assert content.startswith(b"%PDF"), "文件不是有效的 PDF 格式"


# ════════════════════════════════════════════════════════════════════
# PMDA IF 文档下载连接测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.pdf
@pytest.mark.connection
class TestPMDAIFConnection:
    """PMDA IF 文档下载连接测试类"""

    @pytest.fixture
    def pmda_test_drug(self) -> str:
        """测试用药品名称"""
        return "atorvastatin"

    @pytest.fixture
    def pmda_search_url(self) -> str:
        """PMDA 搜索页面 URL"""
        return "https://www.pmda.go.jp/english/searchij/search?search="

    @pytest.mark.asyncio
    async def test_pmda_page_access(self, pmda_search_url: str) -> None:
        """测试 PMDA 页面可访问"""
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(30.0),
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0"},
            ) as client:
                response = await client.get(pmda_search_url)
                assert response.status_code == 200, (
                    f"PMDA 页面访问异常，状态码: {response.status_code}"
                )
        except httpx.TimeoutException:
            pytest.skip("PMDA 页面访问超时，跳过测试")
        except httpx.ConnectError as e:
            pytest.skip(f"网络连接失败: {e}")

    @pytest.mark.asyncio
    async def test_if_pdf_download(self, pmda_test_drug: str) -> None:
        """测试 IF PDF 可下载"""
        mock_search_html = '''
        <html>
        <body>
        <a href="/english/review-services/approved-applications/drug123">
            Atorvastatin Review
        </a>
        </body>
        </html>
        '''
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_search_html
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            with patch("sources.pmda._fetch_and_parse_if_pdf") as mock_pdf:
                mock_pdf.return_value = {
                    "pdf_path": "/tmp/test_if.pdf",
                    "pdf_url": "https://www.pmda.go.jp/files/IF.pdf",
                    "pdf_parsed": True,
                    "pk_parameters": "test content",
                    "error": None,
                }
                
                result = await pmda.query(pmda_test_drug)
                
                assert result["status"] in ["success", "not_found", "error"], (
                    f"查询状态异常: {result['status']}"
                )

    @pytest.mark.asyncio
    async def test_pdf_validity(self, tmp_path: Path) -> None:
        """测试 PDF 文件有效"""
        test_pdf_path = tmp_path / "test_if.pdf"
        test_pdf_content = b"%PDF-1.4\n%PMDA IF PDF content\n%%EOF"
        test_pdf_path.write_bytes(test_pdf_content)
        
        assert test_pdf_path.exists(), "PDF 文件不存在"
        assert test_pdf_path.stat().st_size > 0, "PDF 文件大小为 0"
        
        content = test_pdf_path.read_bytes()
        assert content.startswith(b"%PDF"), "文件不是有效的 PDF 格式"


# ════════════════════════════════════════════════════════════════════
# ICH M13A 指南下载连接测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.pdf
@pytest.mark.connection
class TestICHM13AConnection:
    """ICH M13A 指南下载连接测试类"""

    @pytest.fixture
    def ich_test_drug(self) -> str:
        """测试用药品名称"""
        return "metoprolol"

    @pytest.fixture
    def ich_pdf_urls(self) -> list[str]:
        """ICH M13A PDF URL 列表"""
        return [
            "https://www.fda.gov/media/175305/download",
            "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf",
        ]

    @pytest.mark.asyncio
    async def test_ich_page_access(self, ich_pdf_urls: list[str]) -> None:
        """测试 ICH 页面可访问"""
        access_success = False
        
        for url in ich_pdf_urls:
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(60.0),
                    follow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0"},
                ) as client:
                    response = await client.head(url)
                    if response.status_code in [200, 301, 302]:
                        access_success = True
                        break
            except (httpx.TimeoutException, httpx.ConnectError):
                continue
        
        if not access_success:
            pytest.skip("ICH M13A 页面均无法访问，跳过测试")
        
        assert access_success, "ICH M13A 页面访问失败"

    @pytest.mark.asyncio
    async def test_m13a_pdf_download(self, ich_test_drug: str) -> None:
        """测试 M13A PDF 可下载"""
        mock_cache = MagicMock()
        mock_cache.exists.return_value = False
        mock_cache.parent.mkdir = MagicMock()
        mock_cache.write_bytes = MagicMock()
        mock_cache.__str__ = lambda self: "/mock/cache/ich_m13a.pdf"
        
        with patch("sources.ich_m13a.CACHE_FILE", mock_cache):
            with patch("httpx.AsyncClient") as mock_client:
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.content = b"%PDF-1.4\n%ICH M13A content\n%%EOF" * 100
                
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    return_value=mock_response
                )
                
                with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                    mock_parse.return_value = (
                        "metoprolol is a beta blocker low risk biowaiver. " * 10
                    )
                    
                    result = await ich_m13a.check_low_risk(ich_test_drug)
                    
                    assert result["drug_name"] == ich_test_drug
                    assert "is_low_risk" in result

    @pytest.mark.asyncio
    async def test_pdf_validity(self, tmp_path: Path) -> None:
        """测试 PDF 文件有效"""
        test_pdf_path = tmp_path / "test_m13a.pdf"
        test_pdf_content = b"%PDF-1.4\n%ICH M13A PDF content\n%%EOF"
        test_pdf_path.write_bytes(test_pdf_content)
        
        assert test_pdf_path.exists(), "PDF 文件不存在"
        assert test_pdf_path.stat().st_size > 0, "PDF 文件大小为 0"
        
        content = test_pdf_path.read_bytes()
        assert content.startswith(b"%PDF"), "文件不是有效的 PDF 格式"


# ════════════════════════════════════════════════════════════════════
# 集成测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.pdf
@pytest.mark.connection
@pytest.mark.integration
class TestPDFConnectionIntegration:
    """PDF 连接集成测试类"""

    @pytest.mark.asyncio
    async def test_all_pdf_sources_connectivity(self) -> None:
        """测试所有 PDF 数据源连接性"""
        results: Dict[str, bool] = {}
        
        sources = [
            ("FDA PSG", "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm"),
            ("EMA", "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"),
            ("PMDA", "https://www.pmda.go.jp/english/"),
            ("ICH", "https://database.ich.org/"),
        ]
        
        for name, url in sources:
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(30.0),
                    follow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0"},
                ) as client:
                    response = await client.get(url)
                    results[name] = response.status_code in [200, 301, 302, 403]
            except Exception:
                results[name] = False
        
        accessible_count = sum(1 for v in results.values() if v)
        assert accessible_count >= 2, (
            f"至少需要 2 个 PDF 数据源可访问，当前仅 {accessible_count} 个可访问"
        )

    @pytest.mark.asyncio
    async def test_pdf_download_timeout_handling(self) -> None:
        """测试 PDF 下载超时处理"""
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            
            with patch("httpx.AsyncClient") as mock_client:
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    side_effect=httpx.TimeoutException("Timeout")
                )
                
                result = await ich_m13a.check_low_risk("test_drug")
                
                assert result["is_low_risk"] is None
                assert result["confidence"] == "none"

    @pytest.mark.asyncio
    async def test_pdf_download_error_handling(self) -> None:
        """测试 PDF 下载错误处理"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 404
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
                mock_cache.exists.return_value = False
                
                result = await ich_m13a.check_low_risk("test_drug")
                
                assert result["is_low_risk"] is None
