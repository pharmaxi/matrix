"""Offline Matrix handoff tests; all file contents and page text are synthetic."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("matrix_context", ROOT / "scripts/matrix_context.py")
context = importlib.util.module_from_spec(spec)
spec.loader.exec_module(context)
from reference_library.catalog import get_library
from reference_library.fulltext import build_index


class MatrixContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "refs"
        (self.root / "files").mkdir(parents=True)
        self.index = Path(self.tmp.name) / "index.sqlite"
        payload = b"synthetic PDF fixture; parser mocked"
        digest = hashlib.sha256(payload).hexdigest()
        self.asset = self.root / "files" / (digest + ".pdf")
        self.asset.write_bytes(payload)
        self.record = {"file_id": "ICH046-F007", "source_id": "ICH046",
            "title": "SYNTHETIC M10", "source_title": "Synthetic reference",
            "file_version": "fixture-v1", "file_status": "地区采用待核",
            "keywords": ["SYNTHETIC"], "topics": ["生物分析"], "topic_ids": ["07"],
            "asset_path": "files/" + digest + ".pdf", "sha256": digest, "bytes": len(payload),
            "language": "英文", "publishing_jurisdiction": "欧盟", "kind": "正文",
            "format": "pdf", "is_default": True, "source_url": "https://example.test/fixture"}
        self.data = {"schema_version": 1, "catalog_version": "synthetic-v1",
            "files": [self.record], "sources": [{"id": "ICH046"}], "topics": [],
            "unclosed_items": [{"title": "Synthetic open issue", "closed": False}]}
        self.write_catalog()
        env = patch.dict(os.environ, {"MATRIX_REFERENCE_ROOT": str(self.root),
                                     "MATRIX_REFERENCE_INDEX": str(self.index)})
        env.start()
        self.addCleanup(env.stop)

    def write_catalog(self):
        (self.root / "catalog.json").write_text(json.dumps(self.data), encoding="utf-8")

    def build(self, pages=None):
        with patch("reference_library.fulltext.extract_pdf_pages",
                   return_value=pages or [(1, "Synthetic ISR text. 1.0 mg."), (2, "")]):
            build_index(get_library(), self.index)

    def test_metadata_only_preserves_plan_filters_and_open_issues(self):
        with patch.object(context, "search_pages", side_effect=AssertionError("no implicit fulltext")):
            result = context.build_context("SYNTHETIC", ["verified alias"],
                                           dosage_form="片剂", specification="test strength")
        local = result["reference_library"]
        self.assertEqual(local["document_state"], "metadata_only")
        self.assertFalse(local["product_identity_verified"])
        self.assertEqual(local["query_context"]["drug_name"], "SYNTHETIC")
        self.assertEqual(local["query_context"]["requested_filters"]["dosage_form"], "片剂")
        self.assertTrue(local["query_context"]["unsupported_filters"])
        self.assertEqual(local["unclosed_items"], self.data["unclosed_items"])
        self.assertEqual(local["catalog_sha256"], get_library().fingerprint)
        self.assertTrue(all(t["state"] == "not_searched" for t in result["online_plan"]["tasks"]))
        self.assertEqual(len(result["online_plan"]["pubmed_queries"]), 9)
        self.assertEqual(result["fulltext"]["status"], "not_requested")
        self.assertFalse(self.index.exists())
        self.assertNotIn("claims", result)

    def test_no_product_hit_does_not_promote_general_guidance(self):
        result = context.build_context("unmatched-drug")
        local = result["reference_library"]
        self.assertEqual(local["keyword_matches"], [])
        self.assertEqual(local["general_references"][0]["file_id"], "ICH046-F007")
        self.assertEqual(result["support_review"], "not_checked")
        self.assertEqual(result["applicability"], "unknown")
        self.assertEqual(result["human_review"], "not_performed")

    def test_missing_configured_library_is_error_without_fallback(self):
        with patch.dict(os.environ, {"MATRIX_REFERENCE_ROOT": str(self.root / "absent")}):
            result = context.build_context("SYNTHETIC")
        self.assertEqual(result["reference_library"]["status"], "error")
        self.assertTrue(context.incomplete(result))
        self.assertTrue(all(t["state"] == "not_searched" for t in result["online_plan"]["tasks"]))

    def test_explicit_text_preserves_physical_page_hash_and_unreviewed_state(self):
        self.build([(1, "Other text"), (2, "Synthetic ISR, printed page label 99")])
        before = self.asset.read_bytes(), self.index.read_bytes()
        result = context.build_context("SYNTHETIC", fulltext_query="ISR", dosage_form="片剂")
        text = result["fulltext"]
        item = text["items"][0]
        self.assertEqual(item["pdf_page"], 2)
        self.assertEqual(item["location"], "PDF第2页")
        self.assertEqual(item["sha256"], self.record["sha256"])
        self.assertEqual(item["source_id"], "local:ICH046-F007:" + self.record["sha256"])
        self.assertEqual(item["file_version"], "fixture-v1")
        self.assertEqual(item["source_url"], self.record["source_url"])
        self.assertEqual(item["document_state"], "extracted_text_snippet")
        self.assertEqual(item["support_review"], "not_checked")
        self.assertFalse(item["project_applicability_verified"])
        self.assertEqual(text["query_context"]["executed_filters"], [])
        self.assertEqual(before, (self.asset.read_bytes(), self.index.read_bytes()))

    def test_abstract_snapshot_stays_abstract_without_pdf_page(self):
        self.record.update(format="html-text", acquisition_state="仅摘要")
        self.asset.write_bytes(b"Synthetic abstract with ISR")
        self.record.update(bytes=self.asset.stat().st_size,
                           sha256=hashlib.sha256(self.asset.read_bytes()).hexdigest())
        self.write_catalog()
        self.build()
        item = context.build_context("SYNTHETIC", fulltext_query="ISR")["fulltext"]["items"][0]
        self.assertIsNone(item["pdf_page"])
        self.assertEqual(item["document_state"], "abstract_only")
        self.assertNotIn("#page", item["download_href"])

    def test_result_and_excerpt_truncation_remain_visible(self):
        self.build([(1, "ISR " + "x" * 900), (2, "ISR second synthetic page")])
        result = context.build_context("unmatched-drug", fulltext_query="ISR", limit=1)
        self.assertEqual(result["reference_library"]["keyword_matches"], [])
        full = result["fulltext"]
        self.assertEqual(full["total_hits"], 2)
        self.assertTrue(full["has_more"])
        self.assertTrue(full["items"][0]["excerpt_truncated"])
        next_page = context.build_context("SYNTHETIC", fulltext_query="ISR", limit=1, offset=1)
        self.assertFalse(next_page["fulltext"]["has_more"])
        self.assertEqual(next_page["fulltext"]["items"][0]["pdf_page"], 2)

    def test_missing_index_not_found_is_never_invented(self):
        result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "not_indexed")
        self.assertFalse(self.index.exists())
        self.assertTrue(context.incomplete(result))

    def test_stale_index_keeps_specific_status(self):
        self.build()
        self.record["sha256"] = "0" * 64
        self.write_catalog()
        result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "stale_index")
        self.assertEqual(result["fulltext"]["items"], [])

    def test_changed_asset_rejects_all_returned_snippets(self):
        self.build()
        self.asset.write_bytes(b"altered original")
        result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "error")
        self.assertEqual(result["fulltext"]["items"], [])
        self.assertEqual(result["fulltext"]["error_type"], "ValueError")
        self.assertEqual(result["fulltext"]["failure_stage"], "verify_returned_files")
        self.assertEqual(result["fulltext"]["catalog_sha256"], get_library().fingerprint)

    def test_catalog_change_between_preflight_and_text_is_error(self):
        self.build()
        original = context.preflight
        def change_after_lookup(*args):
            result = original(*args)
            self.data["catalog_version"] = "changed-after-preflight"
            self.write_catalog()
            return result
        with patch.object(context, "preflight", side_effect=change_after_lookup):
            result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "error")
        self.assertEqual(result["fulltext"]["failure_stage"], "check_catalog_snapshot")
        self.assertEqual(result["fulltext"]["items"], [])

    def test_unregistered_external_asset_cannot_supply_text(self):
        self.build()
        self.record["asset_path"] = "../outside.pdf"
        self.write_catalog()
        result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "error")
        self.assertEqual(result["fulltext"]["failure_stage"], "verify_returned_files")
        self.assertEqual(result["fulltext"]["items"], [])

    def test_corrupt_index_is_error_not_no_hits(self):
        self.index.write_bytes(b"not sqlite")
        result = context.build_context("SYNTHETIC", fulltext_query="ISR")
        self.assertEqual(result["fulltext"]["status"], "error")
        self.assertEqual(result["fulltext"]["items"], [])

    def test_invalid_explicit_query_is_recorded(self):
        result = context.build_context("SYNTHETIC", fulltext_query=" ")
        self.assertEqual(result["fulltext"]["status"], "error")
        self.assertEqual(result["fulltext"]["query_context"]["query"], " ")

    def test_valid_no_hits_keeps_complete_query_distinct(self):
        self.build()
        result = context.build_context("SYNTHETIC", fulltext_query="absent phrase")
        self.assertEqual(result["fulltext"]["status"], "not_found")
        self.assertFalse(context.incomplete(result))
        self.assertEqual(result["evidence_status"], "candidates_only")

    def test_cli_error_record_saved_and_existing_output_not_overwritten(self):
        out = Path(self.tmp.name) / "run.json"
        args = ["--drug", "SYNTHETIC", "--fulltext-query", "ISR", "--out", str(out)]
        self.assertEqual(context.main(args), 2)
        before = out.read_bytes()
        self.assertEqual(json.loads(before)["fulltext"]["status"], "not_indexed")
        self.assertEqual(context.main(args), 2)
        self.assertEqual(out.read_bytes(), before)

    def test_cli_works_outside_repository(self):
        out = Path(self.tmp.name) / "outside.json"
        run = subprocess.run([sys.executable, str(ROOT / "scripts/matrix_context.py"),
                              "--drug", "SYNTHETIC", "--out", str(out)],
                             cwd=self.tmp.name, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(out.read_text())["fulltext"]["status"], "not_requested")


if __name__ == "__main__":
    unittest.main()
