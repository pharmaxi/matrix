"""
tests/data_quality/test_connection_web.py
网页爬取数据源连接测试

测试覆盖：
- CDE 参比制剂目录连接测试
- CDE 临床试验公示连接测试
- NMPA 药品数据库连接测试
- PMDA 日本药品连接测试

测试类型：
- 网站可访问性
- 页面结构验证
- 搜索功能验证
"""

import pytest
import httpx
from typing import Dict, Any


# ─────────────────────────────────────────────────────────────────
# CDE 参比制剂目录连接测试
# ─────────────────────────────────────────────────────────────────

@pytest.mark.web
@pytest.mark.connection
class TestCDERefListedConnection:
    """CDE 参比制剂目录连接测试类"""

    DRUGFUTURE_URL: str = "https://www.drugfuture.com/refdrug/index.aspx"
    YAOZH_URL: str = "https://db.yaozh.com/rldlist"

    @pytest.mark.asyncio
    async def test_website_connectivity(self) -> None:
        """测试网站可访问性"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "text/html,application/xhtml+xml",
            }
            
            drugfuture_resp = await client.get(self.DRUGFUTURE_URL, headers=headers)
            assert drugfuture_resp.status_code in (200, 302, 304), \
                f"drugfuture 网站不可访问，状态码: {drugfuture_resp.status_code}"

    @pytest.mark.asyncio
    async def test_page_structure(self) -> None:
        """测试页面结构符合预期"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.DRUGFUTURE_URL, headers=headers)
            assert resp.status_code == 200, f"页面请求失败，状态码: {resp.status_code}"
            
            html_content = resp.text.lower()
            assert "<form" in html_content, "页面缺少表单元素"
            assert "search" in html_content or "查询" in html_content or "搜索" in html_content, \
                "页面缺少搜索相关元素"

    @pytest.mark.asyncio
    async def test_table_elements(self) -> None:
        """测试表格元素可访问"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.DRUGFUTURE_URL, headers=headers)
            assert resp.status_code == 200
            
            html_content = resp.text.lower()
            has_table = "<table" in html_content or "<tbody" in html_content
            assert has_table, "页面缺少表格元素"

    @pytest.mark.asyncio
    async def test_search_functionality(self) -> None:
        """测试搜索功能"""
        import re
        
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
            
            page = await client.get(self.DRUGFUTURE_URL, headers=headers)
            
            vs = re.search(r'__VIEWSTATE" value="([^"]*)"', page.text)
            vsg = re.search(r'__VIEWSTATEGENERATOR" value="([^"]*)"', page.text)
            ev = re.search(r'__EVENTVALIDATION" value="([^"]*)"', page.text)
            
            post_data = {
                "__VIEWSTATE": vs.group(1) if vs else "",
                "__VIEWSTATEGENERATOR": vsg.group(1) if vsg else "",
                "__EVENTVALIDATION": ev.group(1) if ev else "",
                "SearchType": "BasicSearch",
                "SearchTerm": "阿托伐他汀",
                "submit": "查询",
            }
            
            search_resp = await client.post(
                self.DRUGFUTURE_URL,
                data=post_data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": self.DRUGFUTURE_URL,
                },
            )
            
            assert search_resp.status_code == 200, \
                f"搜索请求失败，状态码: {search_resp.status_code}"


# ─────────────────────────────────────────────────────────────────
# CDE 临床试验公示连接测试
# ─────────────────────────────────────────────────────────────────

@pytest.mark.web
@pytest.mark.connection
class TestCDETrialsConnection:
    """CDE 临床试验公示连接测试类"""

    CDE_SEARCH_URL: str = "https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml"
    CDE_HOME_URL: str = "https://www.chinadrugtrials.org.cn/"

    @pytest.mark.asyncio
    async def test_website_connectivity(self) -> None:
        """测试网站可访问性"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.CDE_HOME_URL, headers=headers)
            assert resp.status_code in (200, 302, 304), \
                f"CDE 网站不可访问，状态码: {resp.status_code}"

    @pytest.mark.asyncio
    async def test_page_structure(self) -> None:
        """测试页面结构"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.CDE_HOME_URL, headers=headers)
            assert resp.status_code == 200
            
            html_content = resp.text.lower()
            has_search = "search" in html_content or "搜索" in html_content or "查询" in html_content
            assert has_search, "页面缺少搜索相关元素"

    @pytest.mark.asyncio
    async def test_trial_search(self) -> None:
        """测试试验搜索功能"""
        from urllib.parse import quote
        
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            search_url = f"{self.CDE_SEARCH_URL}?keywords={quote('阿托伐他汀')}"
            resp = await client.get(search_url, headers=headers)
            
            assert resp.status_code in (200, 302, 304), \
                f"搜索请求失败，状态码: {resp.status_code}"


# ─────────────────────────────────────────────────────────────────
# NMPA 药品数据库连接测试
# ─────────────────────────────────────────────────────────────────

@pytest.mark.web
@pytest.mark.connection
class TestNMPAConnection:
    """NMPA 药品数据库连接测试类"""

    NMPA_HOME_URL: str = "https://www.nmpa.gov.cn/"
    NMPA_SEARCH_URL: str = "https://www.nmpa.gov.cn/zwfw/sdxx/sdxx/index.html"

    @pytest.mark.asyncio
    async def test_website_connectivity(self) -> None:
        """测试网站可访问性"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.NMPA_HOME_URL, headers=headers)
            assert resp.status_code in (200, 302, 304), \
                f"NMPA 网站不可访问，状态码: {resp.status_code}"

    @pytest.mark.asyncio
    async def test_search_functionality(self) -> None:
        """测试搜索功能"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            search_url = f"{self.NMPA_SEARCH_URL}?keyword=阿托伐他汀"
            resp = await client.get(search_url, headers=headers)
            
            assert resp.status_code in (200, 302, 304, 403), \
                f"NMPA 搜索请求异常，状态码: {resp.status_code}"
            
            if resp.status_code == 403:
                pytest.skip("NMPA 返回 403，反爬限制")


# ─────────────────────────────────────────────────────────────────
# PMDA 日本药品连接测试
# ─────────────────────────────────────────────────────────────────

@pytest.mark.web
@pytest.mark.connection
class TestPMDAConnection:
    """PMDA 日本药品连接测试类"""

    PMDA_HOME_URL: str = "https://www.pmda.go.jp/english/"
    PMDA_SEARCH_URL: str = "https://www.pmda.go.jp/english/searchij/search?search="

    @pytest.mark.asyncio
    async def test_website_connectivity(self) -> None:
        """测试网站可访问性"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.PMDA_HOME_URL, headers=headers)
            assert resp.status_code in (200, 302, 304), \
                f"PMDA 网站不可访问，状态码: {resp.status_code}"

    @pytest.mark.asyncio
    async def test_page_structure(self) -> None:
        """测试页面结构"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            resp = await client.get(self.PMDA_HOME_URL, headers=headers)
            assert resp.status_code == 200
            
            html_content = resp.text.lower()
            has_content = "pmda" in html_content or "pharmaceuticals" in html_content
            assert has_content, "页面内容不符合预期"

    @pytest.mark.asyncio
    async def test_search_functionality(self) -> None:
        """测试搜索功能"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            search_url = f"{self.PMDA_SEARCH_URL}atorvastatin"
            resp = await client.get(search_url, headers=headers)
            
            assert resp.status_code in (200, 302, 304), \
                f"PMDA 搜索请求失败，状态码: {resp.status_code}"


# ─────────────────────────────────────────────────────────────────
# 综合连接测试
# ─────────────────────────────────────────────────────────────────

@pytest.mark.web
@pytest.mark.connection
class TestAllWebSourcesConnectivity:
    """所有网页数据源综合连接测试"""

    @pytest.mark.asyncio
    async def test_all_sources_reachable(self) -> None:
        """测试所有数据源可访问"""
        sources: Dict[str, str] = {
            "drugfuture": "https://www.drugfuture.com/refdrug/index.aspx",
            "yaozh": "https://db.yaozh.com/",
            "cde_trials": "https://www.chinadrugtrials.org.cn/",
            "nmpa": "https://www.nmpa.gov.cn/",
            "pmda": "https://www.pmda.go.jp/english/",
        }
        
        results: Dict[str, Dict[str, Any]] = {}
        
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            
            for name, url in sources.items():
                try:
                    resp = await client.get(url, headers=headers)
                    results[name] = {
                        "status_code": resp.status_code,
                        "reachable": resp.status_code in (200, 302, 304),
                    }
                except Exception as e:
                    results[name] = {
                        "status_code": None,
                        "reachable": False,
                        "error": str(e),
                    }
        
        reachable_count = sum(1 for r in results.values() if r.get("reachable"))
        total_count = len(sources)
        
        assert reachable_count >= total_count * 0.8, \
            f"数据源可访问率过低: {reachable_count}/{total_count}"
