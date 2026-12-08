"""
Unit tests for db.py

Test coverage:
- Database initialization
- Query saving
- Batch saving
- Data retrieval
"""

import pytest
from pathlib import Path
import tempfile
import json
from datetime import datetime

from db import Database


class TestDatabaseInit:
    def test_init_creates_file(self, tmp_path):
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        
        assert db_path.exists()
        
    def test_init_creates_tables(self, tmp_path):
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        
        import sqlite3
        with sqlite3.connect(str(db_path)) as conn:
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            tables = [row[0] for row in cursor.fetchall()]
            
            assert "queries" in tables
            assert "products" in tables


class TestSaveQuery:
    def test_save_success(self, temp_db):
        result = {
            "status": "success",
            "brand_name": "Lipitor",
            "generic_name": "atorvastatin",
            "manufacturer": "Pfizer",
            "application_number": "NDA 020702",
            "products": []
        }
        
        query_id = temp_db.save_query(
            "atorvastatin", "FDA", result
        )
        
        assert query_id is not None
        assert "atorvastatin" in query_id
        
    def test_save_with_products(self, temp_db):
        result = {
            "status": "success",
            "brand_name": "Lipitor",
            "products": [
                {
                    "brand_name": "Lipitor",
                    "manufacturer": "Pfizer",
                    "application_number": "NDA 020702",
                    "ndc_codes": ["0071-0155"],
                    "route": "Oral"
                }
            ]
        }
        
        query_id = temp_db.save_query(
            "atorvastatin", "FDA", result
        )
        
        products = temp_db.get_products(query_id)
        assert len(products) == 1
        assert products[0]["brand_name"] == "Lipitor"
        
    def test_save_anda_vs_nda(self, temp_db):
        nda_result = {
            "status": "success",
            "application_number": "NDA 020702"
        }
        
        anda_result = {
            "status": "success",
            "application_number": "ANDA 123456"
        }
        
        temp_db.save_query("drug1", "FDA", nda_result)
        temp_db.save_query("drug2", "FDA", anda_result)
        
        nda_record = temp_db.get_nda_only("drug1")
        assert nda_record is not None
        assert nda_record["is_nda"] == 1
        
        anda_record = temp_db.get_nda_only("drug2")
        assert anda_record is None


class TestSaveBatch:
    def test_save_batch(self, temp_db):
        all_results = {
            "FDA": {
                "status": "success",
                "brand_name": "Lipitor"
            },
            "EMA": {
                "status": "success",
                "products": []
            },
            "PubMed": {
                "status": "success",
                "articles": []
            }
        }
        
        batch_id = temp_db.save_batch("atorvastatin", all_results)
        
        assert batch_id is not None
        assert "atorvastatin" in batch_id
        
        queries = temp_db.get_query_by_drug("atorvastatin")
        assert len(queries) >= 3
        
    def test_save_batch_with_exception(self, temp_db):
        all_results = {
            "FDA": {
                "status": "success",
                "brand_name": "Test"
            },
            "EMA": Exception("Network error")
        }
        
        batch_id = temp_db.save_batch("test", all_results)
        
        queries = temp_db.get_query_by_drug("test")
        assert len(queries) == 1


class TestGetQueries:
    def test_get_all_queries(self, temp_db):
        for i in range(5):
            temp_db.save_query(
                f"drug{i}", "FDA", {"status": "success"}
            )
        
        queries = temp_db.get_all_queries(limit=10)
        
        assert len(queries) == 5
        
    def test_get_query_by_drug(self, temp_db):
        temp_db.save_query("metformin", "FDA", {"status": "success"})
        temp_db.save_query("metformin", "EMA", {"status": "success"})
        temp_db.save_query("atorvastatin", "FDA", {"status": "success"})
        
        queries = temp_db.get_query_by_drug("metformin")
        
        assert len(queries) == 2
        assert all(q["drug_name"] == "metformin" for q in queries)
        
    def test_get_raw(self, temp_db):
        result = {
            "status": "success",
            "brand_name": "Lipitor",
            "pk_parsed": {"Cmax": "27 ng/mL"}
        }
        
        query_id = temp_db.save_query("atorvastatin", "FDA", result)
        
        raw = temp_db.get_raw(query_id)
        
        assert raw is not None
        assert raw["brand_name"] == "Lipitor"
        assert raw["pk_parsed"]["Cmax"] == "27 ng/mL"


class TestListDrugs:
    def test_list_drugs(self, temp_db):
        temp_db.save_query("metformin", "FDA", {"status": "success"})
        temp_db.save_query("atorvastatin", "FDA", {"status": "success"})
        temp_db.save_query("metformin", "EMA", {"status": "success"})
        
        drugs = temp_db.list_drugs()
        
        assert "metformin" in drugs
        assert "atorvastatin" in drugs
        assert len(set(drugs)) == len(drugs)


class TestGetNdaOnly:
    def test_get_nda(self, temp_db):
        temp_db.save_query(
            "drug1", "FDA",
            {"status": "success", "application_number": "NDA 020702"}
        )
        temp_db.save_query(
            "drug1", "FDA",
            {"status": "success", "application_number": "ANDA 123456"}
        )
        
        nda = temp_db.get_nda_only("drug1")
        
        assert nda is not None
        assert nda["is_nda"] == 1
        
    def test_no_nda(self, temp_db):
        temp_db.save_query(
            "drug2", "FDA",
            {"status": "success", "application_number": "ANDA 123456"}
        )
        
        nda = temp_db.get_nda_only("drug2")
        
        assert nda is None


class TestConcurrency:
    @pytest.mark.slow
    def test_concurrent_writes(self, temp_db):
        import threading
        
        def write_query(i):
            temp_db.save_query(
                f"drug{i}", "FDA", {"status": "success"}
            )
        
        threads = [
            threading.Thread(target=write_query, args=(i,))
            for i in range(10)
        ]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        queries = temp_db.get_all_queries(limit=100)
        assert len(queries) == 10


class TestIntegration:
    @pytest.mark.integration
    def test_full_workflow(self, temp_db):
        result = {
            "status": "success",
            "brand_name": "Lipitor",
            "generic_name": "atorvastatin",
            "manufacturer": "Pfizer",
            "application_number": "NDA 020702",
            "products": [
                {
                    "brand_name": "Lipitor",
                    "manufacturer": "Pfizer",
                    "application_number": "NDA 020702",
                    "ndc_codes": ["0071-0155"],
                    "route": "Oral",
                    "product_type": "HUMAN PRESCRIPTION DRUG"
                }
            ]
        }
        
        query_id = temp_db.save_query("atorvastatin", "FDA", result)
        
        queries = temp_db.get_query_by_drug("atorvastatin")
        assert len(queries) == 1
        
        products = temp_db.get_products(query_id)
        assert len(products) == 1
        
        raw = temp_db.get_raw(query_id)
        assert raw["brand_name"] == "Lipitor"
        
        nda = temp_db.get_nda_only("atorvastatin")
        assert nda is not None
