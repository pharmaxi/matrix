"""
Performance tests for PharmaIntel

Test coverage:
- Query response time
- Concurrent query handling
- Memory usage
- Report generation performance
- API throughput
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch, AsyncMock
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestQueryPerformance:
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_fda_query_time(self):
        """Test FDA query response time"""
        from sources.fda_drugs import query
        
        start = time.time()
        result = await query("metformin")
        elapsed = time.time() - start
        
        assert elapsed < 30, f"FDA query took {elapsed}s, expected < 30s"
        
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_ema_query_time(self):
        """Test EMA query response time (with cache)"""
        from sources.ema import query
        
        start = time.time()
        result = await query("dapagliflozin")
        elapsed = time.time() - start
        
        assert elapsed < 60, f"EMA query took {elapsed}s, expected < 60s"


class TestConcurrencyPerformance:
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_concurrent_queries(self):
        """Test concurrent query handling"""
        from sources.fda_drugs import query
        
        drugs = ["metformin", "atorvastatin", "omeprazole"]
        
        start = time.time()
        results = await asyncio.gather(
            *[query(drug) for drug in drugs],
            return_exceptions=True
        )
        elapsed = time.time() - start
        
        assert elapsed < 90, f"Concurrent queries took {elapsed}s, expected < 90s"
        assert len(results) == 3
        
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_parallel_sources(self):
        """Test parallel source queries"""
        from main import run_query_pipeline
        
        start = time.time()
        results = await run_query_pipeline("metformin", save_db=False)
        elapsed = time.time() - start
        
        successful_sources = sum(
            1 for r in results.values()
            if not isinstance(r, Exception) and r.get("status") == "success"
        )
        
        assert successful_sources >= 3, f"Only {successful_sources} sources succeeded"


class TestMemoryPerformance:
    @pytest.mark.performance
    @pytest.mark.slow
    def test_memory_usage(self):
        """Test memory usage during query"""
        try:
            import tracemalloc
            tracemalloc.start()
            
            from sources.fda_drugs import query
            
            snapshot1 = tracemalloc.take_snapshot()
            
            asyncio.run(query("metformin"))
            
            snapshot2 = tracemalloc.take_snapshot()
            
            top_stats = snapshot2.compare_to(snapshot1, 'lineno')
            
            total_diff = sum(stat.size_diff for stat in top_stats[:10])
            
            assert total_diff < 50 * 1024 * 1024, f"Memory increased by {total_diff / 1024 / 1024:.2f}MB"
            
            tracemalloc.stop()
        except ImportError:
            pytest.skip("tracemalloc not available")


class TestReportGenerationPerformance:
    @pytest.mark.performance
    @pytest.mark.asyncio
    async def test_report_generation_time(self, tmp_path):
        """Test report generation time"""
        from report_generator import save_report
        
        markdown = "# Test Report\n\n" + "Content line.\n" * 100
        raw_data = {
            "fda_drugs": {"status": "success"},
            "ema": {"status": "not_found"}
        }
        parsed_data = {}
        
        with patch("config.OUTPUT_DIR", tmp_path):
            start = time.time()
            docx_path, zip_path = save_report("test", markdown, raw_data, parsed_data)
            elapsed = time.time() - start
        
            assert elapsed < 5, f"Report generation took {elapsed}s, expected < 5s"


class TestAPIPerformance:
    @pytest.mark.performance
    @pytest.mark.asyncio
    async def test_api_response_time(self):
        """Test API endpoint response time"""
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test") as client:
            start = time.time()
            response = await client.get("/health")
            elapsed = time.time() - start
        
            assert elapsed < 1, f"API response took {elapsed}s, expected < 1s"
            assert response.status_code == 200
        
    @pytest.mark.performance
    @pytest.mark.asyncio
    async def test_api_throughput(self):
        """Test API throughput"""
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test") as client:
            start = time.time()
            
            tasks = [
                client.get("/api/dosage-forms")
                for _ in range(10)
            ]
            responses = await asyncio.gather(*tasks)
            
            elapsed = time.time() - start
        
            assert elapsed < 5, f"10 requests took {elapsed}s"
            assert all(r.status_code == 200 for r in responses)


class TestCachePerformance:
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_ema_cache_effectiveness(self):
        """Test EMA cache effectiveness"""
        from sources.ema import query, _get_ema_db
        
        first_start = time.time()
        await query("metformin")
        first_elapsed = time.time() - first_start
        
        second_start = time.time()
        await query("metformin")
        second_elapsed = time.time() - second_start
        
        assert second_elapsed < first_elapsed * 0.5, "Cache should improve response time"


class TestStressTest:
    @pytest.mark.performance
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_stress_multiple_queries(self):
        """Stress test with multiple concurrent queries"""
        from sources.fda_drugs import query
        
        drugs = ["metformin", "atorvastatin", "omeprazole", "lisinopril", "losartan"]
        
        start = time.time()
        results = await asyncio.gather(
            *[query(drug) for drug in drugs],
            return_exceptions=True
        )
        elapsed = time.time() - start
        
        success_count = sum(
            1 for r in results
            if not isinstance(r, Exception) and r.get("status") in ("success", "not_found")
        )
        
        assert success_count >= 3, f"Only {success_count}/5 queries succeeded"
        assert elapsed < 120, f"Stress test took {elapsed}s, expected < 120s"
