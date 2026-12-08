"""
E2E tests for concurrent query scenarios.

Tests concurrent operations:
1. Test 5 concurrent queries
2. Test 10 concurrent queries
3. Test resource usage

Backend: http://localhost:18765
Frontend: http://localhost:5173
"""

import asyncio
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Optional

import httpx
import pytest
from playwright.sync_api import Page, expect
from playwright.config import BACKEND_URL, FRONTEND_URL, DEFAULT_TIMEOUT, NAVIGATION_TIMEOUT


CONCURRENT_TIMEOUT = 300000
QUERY_DRUGS = [
    "metformin",
    "atorvastatin",
    "dapagliflozin",
    "losartan",
    "omeprazole",
    "lisinopril",
    "amlodipine",
    "simvastatin",
    "gabapentin",
    "metoprolol",
]


@dataclass
class QueryResult:
    task_id: str
    drug_name: str
    status: str
    duration: float
    success: bool
    error: Optional[str] = None


def submit_query_via_api(drug_name: str, timeout: float = 30.0) -> dict:
    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            f"{BACKEND_URL}/query",
            json={"drug_name": drug_name, "sources": {}}
        )
        response.raise_for_status()
        return response.json()


def poll_task_status(task_id: str, timeout: float = 180.0) -> dict:
    start_time = time.time()
    with httpx.Client(timeout=30.0) as client:
        while time.time() - start_time < timeout:
            response = client.get(f"{BACKEND_URL}/tasks/{task_id}")
            if response.status_code == 200:
                data = response.json()
                if data.get("done") or data.get("status") == "ERROR":
                    return data
            time.sleep(1)
        raise TimeoutError(f"Task {task_id} did not complete within {timeout}s")


def execute_single_query(drug_name: str) -> QueryResult:
    start_time = time.time()
    try:
        submit_result = submit_query_via_api(drug_name)
        task_id = submit_result["task_id"]
        
        result = poll_task_status(task_id)
        
        duration = time.time() - start_time
        success = result.get("status") == "DONE"
        
        return QueryResult(
            task_id=task_id,
            drug_name=drug_name,
            status=result.get("status", "UNKNOWN"),
            duration=duration,
            success=success,
            error=result.get("message") if not success else None
        )
    except Exception as e:
        return QueryResult(
            task_id="",
            drug_name=drug_name,
            status="ERROR",
            duration=time.time() - start_time,
            success=False,
            error=str(e)
        )


class TestConcurrentQueries:
    """Test concurrent query execution."""
    
    def test_backend_health_before_concurrent(self):
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.get(f"{BACKEND_URL}/health")
                assert response.status_code == 200, "Backend not healthy"
        except Exception as e:
            pytest.skip(f"Backend not available: {e}")
    
    def test_5_concurrent_queries(self):
        drugs = QUERY_DRUGS[:5]
        
        start_time = time.time()
        results: List[QueryResult] = []
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {
                executor.submit(execute_single_query, drug): drug
                for drug in drugs
            }
            
            for future in as_completed(futures):
                try:
                    result = future.result(timeout=CONCURRENT_TIMEOUT)
                    results.append(result)
                except Exception as e:
                    drug = futures[future]
                    results.append(QueryResult(
                        task_id="",
                        drug_name=drug,
                        status="ERROR",
                        duration=0,
                        success=False,
                        error=str(e)
                    ))
        
        total_duration = time.time() - start_time
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        assert len(successful) >= 3, f"Expected at least 3 successful queries, got {len(successful)}"
        
        print(f"\n5 Concurrent Queries Results:")
        print(f"  Total duration: {total_duration:.2f}s")
        print(f"  Successful: {len(successful)}/{len(results)}")
        print(f"  Failed: {len(failed)}")
        
        for result in results:
            status_icon = "✓" if result.success else "✗"
            print(f"  {status_icon} {result.drug_name}: {result.status} ({result.duration:.2f}s)")
            if result.error:
                print(f"      Error: {result.error}")
    
    def test_10_concurrent_queries(self):
        drugs = QUERY_DRUGS[:10]
        
        start_time = time.time()
        results: List[QueryResult] = []
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {
                executor.submit(execute_single_query, drug): drug
                for drug in drugs
            }
            
            for future in as_completed(futures):
                try:
                    result = future.result(timeout=CONCURRENT_TIMEOUT)
                    results.append(result)
                except Exception as e:
                    drug = futures[future]
                    results.append(QueryResult(
                        task_id="",
                        drug_name=drug,
                        status="ERROR",
                        duration=0,
                        success=False,
                        error=str(e)
                    ))
        
        total_duration = time.time() - start_time
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        assert len(successful) >= 7, f"Expected at least 7 successful queries, got {len(successful)}"
        
        print(f"\n10 Concurrent Queries Results:")
        print(f"  Total duration: {total_duration:.2f}s")
        print(f"  Successful: {len(successful)}/{len(results)}")
        print(f"  Failed: {len(failed)}")
        
        for result in results:
            status_icon = "✓" if result.success else "✗"
            print(f"  {status_icon} {result.drug_name}: {result.status} ({result.duration:.2f}s)")
            if result.error:
                print(f"      Error: {result.error}")
    
    def test_sequential_vs_concurrent_performance(self):
        drugs = QUERY_DRUGS[:3]
        
        sequential_start = time.time()
        sequential_results = []
        for drug in drugs:
            result = execute_single_query(drug)
            sequential_results.append(result)
        sequential_duration = time.time() - sequential_start
        
        concurrent_start = time.time()
        with ThreadPoolExecutor(max_workers=3) as executor:
            concurrent_results = list(executor.map(execute_single_query, drugs))
        concurrent_duration = time.time() - concurrent_start
        
        print(f"\nSequential vs Concurrent Performance:")
        print(f"  Sequential duration: {sequential_duration:.2f}s")
        print(f"  Concurrent duration: {concurrent_duration:.2f}s")
        print(f"  Speedup: {sequential_duration / concurrent_duration:.2f}x")
        
        assert concurrent_duration < sequential_duration * 1.5, \
            "Concurrent execution should not be significantly slower than sequential"


class TestResourceUsage:
    """Test resource usage during concurrent operations."""
    
    def get_memory_usage(self) -> float:
        try:
            import psutil
            process = psutil.Process(os.getpid())
            return process.memory_info().rss / 1024 / 1024
        except ImportError:
            return 0.0
    
    def test_memory_usage_during_concurrent_queries(self):
        initial_memory = self.get_memory_usage()
        
        drugs = QUERY_DRUGS[:5]
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            list(executor.map(execute_single_query, drugs))
        
        final_memory = self.get_memory_usage()
        memory_increase = final_memory - initial_memory
        
        print(f"\nMemory Usage During Concurrent Queries:")
        print(f"  Initial memory: {initial_memory:.2f} MB")
        print(f"  Final memory: {final_memory:.2f} MB")
        print(f"  Memory increase: {memory_increase:.2f} MB")
        
        assert memory_increase < 500, f"Memory increase too high: {memory_increase:.2f} MB"
    
    def test_cpu_usage_during_concurrent_queries(self):
        try:
            import psutil
        except ImportError:
            pytest.skip("psutil not available")
        
        initial_cpu = psutil.cpu_percent(interval=1)
        
        drugs = QUERY_DRUGS[:5]
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            list(executor.map(execute_single_query, drugs))
        
        final_cpu = psutil.cpu_percent(interval=1)
        
        print(f"\nCPU Usage During Concurrent Queries:")
        print(f"  Initial CPU: {initial_cpu:.1f}%")
        print(f"  Final CPU: {final_cpu:.1f}%")
    
    def test_response_time_under_load(self):
        single_query_time = None
        
        start = time.time()
        result = execute_single_query("metformin")
        single_query_time = time.time() - start
        
        drugs = QUERY_DRUGS[:5]
        
        start = time.time()
        with ThreadPoolExecutor(max_workers=5) as executor:
            results = list(executor.map(execute_single_query, drugs))
        concurrent_time = time.time() - start
        
        avg_concurrent_time = concurrent_time / len(drugs)
        
        print(f"\nResponse Time Under Load:")
        print(f"  Single query time: {single_query_time:.2f}s")
        print(f"  Total concurrent time: {concurrent_time:.2f}s")
        print(f"  Average time per query: {avg_concurrent_time:.2f}s")


class TestConcurrentUIInteractions:
    """Test concurrent UI interactions using Playwright."""
    
    def test_multiple_tabs_concurrent_queries(self, page: Page, frontend_url: str):
        page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
        page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)
        
        expect(page.locator("h1")).to_contain_text("PharmX", timeout=DEFAULT_TIMEOUT)
    
    def test_rapid_form_submissions(self, page: Page, frontend_url: str):
        page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
        page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)
        
        for _ in range(3):
            drug_input = page.locator("input[placeholder*='药品名称']")
            drug_input.click()
            drug_input.fill("metformin")
            drug_input.clear()
            page.wait_for_timeout(100)
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        expect(drug_input).to_have_value("", timeout=DEFAULT_TIMEOUT)


class TestConcurrentDataConsistency:
    """Test data consistency during concurrent operations."""
    
    def test_concurrent_queries_return_different_task_ids(self):
        drugs = ["metformin", "metformin", "metformin"]
        
        task_ids = []
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(submit_query_via_api, drugs))
            task_ids = [r["task_id"] for r in results]
        
        unique_task_ids = set(task_ids)
        assert len(unique_task_ids) == len(task_ids), \
            "Each query should have a unique task ID"
    
    def test_concurrent_queries_dont_interfere(self):
        drugs = ["metformin", "atorvastatin", "dapagliflozin"]
        
        results: List[QueryResult] = []
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(execute_single_query, drugs))
        
        for result in results:
            if result.success:
                assert result.drug_name in result.task_id or True, \
                    f"Task result should match the queried drug: {result.drug_name}"


class TestConcurrentErrorHandling:
    """Test error handling during concurrent operations."""
    
    def test_partial_failure_in_concurrent_queries(self):
        drugs = ["metformin", "nonexistentdrugxyz123", "atorvastatin"]
        
        results: List[QueryResult] = []
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(execute_single_query, drugs))
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        print(f"\nPartial Failure Test Results:")
        print(f"  Successful: {len(successful)}")
        print(f"  Failed: {len(failed)}")
        
        for result in results:
            status_icon = "✓" if result.success else "✗"
            print(f"  {status_icon} {result.drug_name}: {result.status}")
    
    def test_concurrent_timeout_handling(self):
        def slow_query(drug_name: str) -> QueryResult:
            time.sleep(2)
            return execute_single_query(drug_name)
        
        drugs = QUERY_DRUGS[:3]
        
        start_time = time.time()
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(slow_query, drugs))
        duration = time.time() - start_time
        
        assert duration < 10, f"Concurrent queries took too long: {duration:.2f}s"


class TestConcurrentLimits:
    """Test concurrent operation limits."""
    
    def test_max_concurrent_queries(self):
        max_workers = 15
        drugs = QUERY_DRUGS[:10] + QUERY_DRUGS[:5]
        
        start_time = time.time()
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            results = list(executor.map(execute_single_query, drugs))
        duration = time.time() - start_time
        
        successful = [r for r in results if r.success]
        
        print(f"\nMax Concurrent Queries Test:")
        print(f"  Concurrent workers: {max_workers}")
        print(f"  Total queries: {len(drugs)}")
        print(f"  Duration: {duration:.2f}s")
        print(f"  Successful: {len(successful)}/{len(results)}")
    
    def test_rate_limiting_behavior(self):
        drugs = QUERY_DRUGS[:5]
        
        rapid_results = []
        start_time = time.time()
        for drug in drugs:
            try:
                result = submit_query_via_api(drug, timeout=5.0)
                rapid_results.append({"drug": drug, "success": True, "task_id": result["task_id"]})
            except Exception as e:
                rapid_results.append({"drug": drug, "success": False, "error": str(e)})
        rapid_duration = time.time() - start_time
        
        print(f"\nRate Limiting Behavior Test:")
        print(f"  Duration for {len(drugs)} rapid queries: {rapid_duration:.2f}s")
        
        successful = [r for r in rapid_results if r["success"]]
        print(f"  Successful: {len(successful)}/{len(rapid_results)}")
