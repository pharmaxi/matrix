"""
Locust Performance Test Script for PharmaIntel

Usage:
    locust -f tests/performance/locustfile.py --host=http://localhost:18765

Features:
    - Load testing scenarios
    - Stress testing configuration
    - Performance metrics collection
    - API endpoint testing
"""

import json
import random
import time
from locust import HttpUser, task, between, events
from locust.runners import MasterRunner, WorkerRunner


class PharmaIntelUser(HttpUser):
    """
    Simulated user for PharmaIntel API performance testing
    """
    
    wait_time = between(1, 3)
    
    drugs = [
        "metformin",
        "atorvastatin",
        "omeprazole",
        "lisinopril",
        "amlodipine",
        "simvastatin",
        "losartan",
        "gabapentin",
        "metoprolol",
        "prednisone",
    ]
    
    dosage_forms = ["tablet", "capsule", "injection", "solution", "suspension"]
    specifications = ["10mg", "20mg", "50mg", "100mg", "500mg"]
    
    def on_start(self):
        """Initialize user session"""
        self.csrf_token = None
        self.get_csrf_token()
    
    def get_csrf_token(self):
        """Get CSRF token for authenticated requests"""
        response = self.client.get("/api/csrf-token", name="csrf_token")
        if response.status_code == 200:
            data = response.json()
            self.csrf_token = data.get("csrf_token")
    
    @task(10)
    def health_check(self):
        """Test health endpoint - high frequency"""
        self.client.get("/health", name="health")
    
    @task(5)
    def detailed_health_check(self):
        """Test detailed health endpoint"""
        self.client.get("/health/detailed", name="health_detailed")
    
    @task(3)
    def get_dosage_forms(self):
        """Test dosage forms endpoint"""
        self.client.get("/api/dosage-forms", name="dosage_forms")
    
    @task(3)
    def get_specifications(self):
        """Test specifications endpoint"""
        dosage_form = random.choice(self.dosage_forms)
        self.client.get(
            f"/api/specifications?dosage_form={dosage_form}",
            name="specifications"
        )
    
    @task(2)
    def validate_drug(self):
        """Test validation endpoint"""
        drug_name = random.choice(self.drugs)
        dosage_form = random.choice(self.dosage_forms)
        specification = random.choice(self.specifications)
        
        self.client.post(
            "/api/validate",
            json={
                "drug_name": drug_name,
                "dosage_form": dosage_form,
                "specification": specification
            },
            name="validate"
        )
    
    @task(2)
    def get_sources(self):
        """Test sources endpoint"""
        self.client.get("/api/sources", name="sources")
    
    @task(2)
    def get_config(self):
        """Test config endpoint"""
        self.client.get("/api/config", name="config")
    
    @task(1)
    def get_stats(self):
        """Test stats endpoint"""
        self.client.get("/api/stats", name="stats")
    
    @task(1)
    def get_cache_stats(self):
        """Test cache stats endpoint"""
        self.client.get("/api/cache/stats", name="cache_stats")
    
    @task(1)
    def get_circuit_breakers(self):
        """Test circuit breakers endpoint"""
        self.client.get("/api/performance/circuit-breakers", name="circuit_breakers")
    
    @task(1)
    def submit_query(self):
        """Test query submission"""
        drug_name = random.choice(self.drugs)
        
        headers = {}
        if self.csrf_token:
            headers["X-CSRF-Token"] = self.csrf_token
        
        self.client.post(
            "/query",
            json={"drug_name": drug_name},
            headers=headers,
            name="submit_query"
        )


class QueryHeavyUser(HttpUser):
    """
    User that focuses on query operations
    """
    
    wait_time = between(2, 5)
    
    drugs = [
        "metformin",
        "atorvastatin",
        "omeprazole",
        "lisinopril",
        "amlodipine",
    ]
    
    @task(5)
    def submit_drug_query(self):
        """Submit drug query"""
        drug_name = random.choice(self.drugs)
        
        self.client.post(
            "/query",
            json={"drug_name": drug_name},
            name="drug_query"
        )
    
    @task(3)
    def check_task_status(self):
        """Check task status (simulated)"""
        task_id = f"test{random.randint(10000000, 99999999)}"
        self.client.get(f"/tasks/{task_id}", name="task_status")
    
    @task(1)
    def list_tasks(self):
        """List all tasks"""
        self.client.get("/tasks", name="list_tasks")


class HealthCheckUser(HttpUser):
    """
    User that only performs health checks
    """
    
    wait_time = between(0.5, 1)
    
    @task
    def health(self):
        """Simple health check"""
        self.client.get("/health", name="health_simple")
    
    @task(2)
    def ready(self):
        """Readiness check"""
        self.client.get("/health/ready", name="health_ready")
    
    @task(2)
    def live(self):
        """Liveness check"""
        self.client.get("/health/live", name="health_live")


class ValidationUser(HttpUser):
    """
    User that focuses on validation operations
    """
    
    wait_time = between(0.5, 2)
    
    drugs = [
        "metformin",
        "atorvastatin",
        "omeprazole",
        "硝苯地平",
        "阿司匹林",
    ]
    
    @task(3)
    def validate_drug_name(self):
        """Validate drug name"""
        drug_name = random.choice(self.drugs)
        self.client.post(
            "/api/validate-input",
            json={"input": drug_name, "type": "drug_name"},
            name="validate_drug_name"
        )
    
    @task(2)
    def validate_dosage_form(self):
        """Validate dosage form"""
        self.client.post(
            "/api/validate/dosage-form",
            params={"dosage_form": "tablet"},
            name="validate_dosage_form"
        )
    
    @task(2)
    def validate_specification(self):
        """Validate specification"""
        spec = random.choice(["10mg", "20mg", "50mg", "100mg"])
        self.client.post(
            "/api/validate/specification",
            params={"specification": spec},
            name="validate_specification"
        )


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when test starts"""
    print("\n" + "=" * 60)
    print("PharmaIntel Performance Test Starting")
    print("=" * 60)
    if isinstance(environment.runner, MasterRunner):
        print("Running in distributed mode (master)")
    elif isinstance(environment.runner, WorkerRunner):
        print("Running in distributed mode (worker)")
    else:
        print("Running in standalone mode")
    print("=" * 60 + "\n")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when test stops"""
    print("\n" + "=" * 60)
    print("PharmaIntel Performance Test Completed")
    print("=" * 60 + "\n")


@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    """Called after each request"""
    if exception:
        print(f"Request failed: {name} - {exception}")
    elif response_time > 1000:
        print(f"Slow request: {name} - {response_time:.0f}ms")


class StressTestUser(HttpUser):
    """
    User for stress testing with minimal wait time
    """
    
    wait_time = between(0.1, 0.5)
    
    @task
    def rapid_health_checks(self):
        """Rapid health check requests"""
        self.client.get("/health", name="stress_health")
    
    @task
    def rapid_validation(self):
        """Rapid validation requests"""
        drug = f"drug_{random.randint(1, 1000)}"
        self.client.post(
            "/api/validate",
            json={"drug_name": drug},
            name="stress_validate"
        )


class CacheTestUser(HttpUser):
    """
    User for testing cache performance
    """
    
    wait_time = between(0.5, 1)
    
    cached_drugs = ["metformin", "atorvastatin", "omeprazole"]
    
    @task(3)
    def get_cached_dosage_forms(self):
        """Request cached dosage forms"""
        self.client.get("/api/dosage-forms", name="cached_dosage_forms")
    
    @task(2)
    def get_cached_specifications(self):
        """Request cached specifications"""
        self.client.get(
            "/api/specifications?dosage_form=tablet",
            name="cached_specifications"
        )
    
    @task(1)
    def clear_cache(self):
        """Clear cache (admin operation)"""
        self.client.post("/api/cache/clear", name="clear_cache")
    
    @task(1)
    def get_cache_stats(self):
        """Get cache statistics"""
        self.client.get("/api/cache/stats", name="cache_stats_detail")
