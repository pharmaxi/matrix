"""Deterministic offline contract tests; no scientific truth is asserted by fixtures."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/assemble_report.py"
spec = importlib.util.spec_from_file_location("report_assembly", SCRIPT)
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


def fixture():
    return json.loads((ROOT / "tests/fixtures/evidence_bundle.json").read_text(encoding="utf-8"))


def local_context(status="success"):
    return {"schema_version": 1, "evidence_status": "candidates_only", "support_review": "not_checked",
            "applicability": "unknown", "human_review": "not_performed",
            "online_plan": {"tasks": [{"source": k, "state": "not_searched"} for k in a.toolkit.REQUIRED]},
            "reference_library": {"status": "success", "document_state": "metadata_only",
                "catalog_version": "synthetic", "catalog_sha256": "synthetic-only",
                "coverage": {"total_hits": 10, "retrieved": 8, "truncated": True, "search_complete": False},
                "unsupported_filters": ["地区"], "keyword_matches": [{"file_id": "fixture"}],
                "general_references": [], "unclosed_items": [{"title": "中文正文未取得", "closed": False}]},
            "fulltext": {"status": status, "scope": "extracted_text", "has_more": True,
                "coverage": {"files": 3, "indexed": 1, "failed": 1, "skipped": 1},
                "note": "未做OCR、表图校勘或全文翻译",
                "items": [{"file_id": "fixture", "source_id": "local:fixture:synthetic-only",
                           "document_state": "extracted_text_snippet", "excerpt_truncated": True,
                           "pdf_page": 2, "location": "PDF第2页", "excerpt": "SYNTHETIC RAW EXCERPT",
                           "support_review": "not_checked", "applicability": "unknown"}]}}


class AssemblyTests(unittest.TestCase):
    def test_complete_controlled_mapping_all_sections_and_no_mutation(self):
        bundle = fixture()
        base = bundle["evidence"][0]
        bundle["evidence"] = [dict(deepcopy(base), id=f"C{i}", section=i,
                                   conditions={"population": "synthetic", "unknown_field": None},
                                   original_text="preserved verbatim") for i in range(1, 15)]
        before = deepcopy(bundle)
        with patch.object(a.toolkit, "validate", wraps=a.toolkit.validate) as validator:
            report = a.assemble(bundle)
        validator.assert_called_once_with(report)
        self.assertEqual(bundle, before)
        for key in ("title", "drug", "as_of", "identity", "coverage", "sources"):
            self.assertEqual(report[key], bundle[key])
        self.assertEqual(report["kind"], "draft")
        self.assertEqual(len(report["sections"]), 14)
        for i, original in enumerate(bundle["evidence"], 1):
            expected = deepcopy(original)
            del expected["section"]
            self.assertEqual(report["claims"][i - 1], expected)
            self.assertIn(f"C{i}", report["sections"][i - 1]["claim_ids"])
        self.assertEqual(a.toolkit.validate(report)[0], [])
        report["sources"][0]["title"] = "changed result"
        self.assertEqual(bundle, before)

    def test_section_titles_match_authoritative_spec(self):
        titles = re.findall(r"^\d+\. \*\*(.+?)\*\*", (ROOT / "references/REPORT-SPEC.md").read_text(), re.M)
        self.assertEqual(tuple(titles), a.SECTION_TITLES)

    def test_same_input_is_deterministic_without_clock_or_network(self):
        bundle = fixture()
        bundle["local_context"] = local_context()
        self.assertEqual(json.dumps(a.assemble(bundle), ensure_ascii=False),
                         json.dumps(a.assemble(bundle), ensure_ascii=False))

    def test_unreviewed_candidate_remains_non_supporting(self):
        bundle = fixture()
        bundle["evidence"][1]["verified"] = True
        report = a.assemble(bundle)
        claim = report["claims"][1]
        self.assertEqual(claim["status"], "evidence_gap")
        self.assertEqual(claim["support_review"], "not_checked")
        self.assertEqual(claim["applicability"], "unknown")
        self.assertEqual(claim["text"], bundle["evidence"][1]["text"])
        self.assertTrue(claim["quote_match"])
        self.assertTrue(claim["verified"])
        self.assertEqual(report["assembly"]["input_status"]["C2"], "candidate")

    def test_review_flags_alone_do_not_promote_candidates(self):
        bundle = fixture()
        bundle["evidence"][1].update(support_review="content_checked", applicability="direct")
        self.assertEqual(a.assemble(bundle)["claims"][1]["status"], "evidence_gap")

    def test_supported_but_unreviewed_is_rejected_not_repaired(self):
        bundle = fixture()
        bundle["evidence"][0].update(support_review="not_checked", quote_match=True)
        with self.assertRaisesRegex(ValueError, "支持性未核对；quote_match不可替代:C1"):
            a.assemble(bundle)

    def test_no_applicability_decision_or_new_inference(self):
        bundle = fixture()
        bundle["evidence"][0]["applicability"] = "indirect"
        with self.assertRaisesRegex(ValueError, "间接/未知适用性不能作为目标的直接事实:C1"):
            a.assemble(bundle)
        bundle["evidence"][0]["status"] = "inference"
        report = a.assemble(bundle)
        self.assertEqual(report["claims"][0]["status"], "inference")
        self.assertEqual(report["claims"][0]["text"], bundle["evidence"][0]["text"])

    def test_missing_or_blank_locator_rejected_even_for_candidate(self):
        for locators in ({}, {"S1": "  "}, {"S1": None}):
            with self.subTest(locators=locators):
                bundle = fixture()
                bundle["evidence"][1]["locators"] = locators
                with self.assertRaisesRegex(ValueError, "缺原文定位:C2/S1"):
                    a.assemble(bundle)

    def test_critical_abstract_rejected_by_existing_validator(self):
        bundle = fixture()
        bundle["sources"][0]["access_level"] = "abstract"
        bundle["evidence"][0].update(critical=True, conditions={"population": "synthetic"})
        with self.assertRaisesRegex(ValueError, "关键直接主张不能仅有摘要/元数据:C1"):
            a.assemble(bundle)

    def test_abstract_document_state_cannot_hide_behind_webpage(self):
        for owner in ("sources", "evidence"):
            with self.subTest(owner=owner):
                bundle = fixture()
                bundle[owner][0]["document_state"] = "abstract_only"
                bundle["evidence"][0].update(critical=True, conditions={"population": "synthetic"})
                with self.assertRaisesRegex(ValueError, "关键直接主张不能仅有摘要/元数据:C1"):
                    a.assemble(bundle)

    def test_limited_access_never_becomes_fulltext(self):
        for state in sorted(a.LIMITED_DOCUMENT_STATES):
            for owner in ("sources", "evidence"):
                with self.subTest(state=state, owner=owner):
                    bundle = fixture()
                    bundle["sources"][0]["access_level"] = "fulltext"
                    bundle[owner][0]["document_state"] = state
                    with self.assertRaisesRegex(ValueError, "目录/摘要/片段不得声明为fulltext:"):
                        a.assemble(bundle)

    def test_metadata_cannot_supply_direct_facts_even_if_not_critical(self):
        bundle = fixture()
        bundle["sources"][0]["access_level"] = "metadata"
        with self.assertRaisesRegex(ValueError, "目录元数据不能成为直接支持主张:C1"):
            a.assemble(bundle)

    def test_local_partial_coverage_and_candidates_roundtrip_unchanged(self):
        bundle = fixture()
        local = local_context()
        bundle["local_context"] = local
        before = deepcopy(bundle)
        report = a.assemble(bundle)
        self.assertEqual(report["assembly"]["local_context"], local)
        self.assertEqual(report["coverage"], bundle["coverage"])
        self.assertEqual(report["sources"], bundle["sources"])
        self.assertFalse(any(c["id"].startswith("local:") for c in report["claims"]))
        self.assertEqual(report["assembly"]["local_context"]["fulltext"]["items"][0]["pdf_page"], 2)
        rendered_notes = " ".join(c["text"] for c in report["claims"] if c["id"].startswith(a.RESERVED))
        for token in ("是否截断：是", "是否还有结果：是", "失败数：1", "未关闭：1项"):
            self.assertIn(token, rendered_notes)
        self.assertNotIn("SYNTHETIC RAW EXCERPT", rendered_notes)
        report["assembly"]["local_context"]["fulltext"]["items"].clear()
        self.assertEqual(bundle, before)

    def test_local_errors_stale_and_not_indexed_not_converted_to_no_hits(self):
        for state in ("error", "stale_index", "not_indexed", "not_found", "not_requested"):
            with self.subTest(state=state):
                bundle = fixture()
                bundle["local_context"] = local_context(state)
                bundle["local_context"]["fulltext"]["items"] = []
                bundle["local_context"]["reference_library"]["status"] = "error"
                report = a.assemble(bundle)
                self.assertEqual(report["assembly"]["local_context"], bundle["local_context"])
                self.assertEqual(report["coverage"], bundle["coverage"])
                self.assertTrue(any("状态：" + a.metadata_value(state) in c["text"] for c in report["claims"]))

    def test_metadata_notes_keep_zero_missing_flags_errors_and_independent_subtasks(self):
        bundle = fixture()
        bundle["coverage"]["PubMed"].update(total_hits=0, truncated=False, search_complete=False)
        bundle["coverage"]["PubMed"].pop("retrieved")
        bundle["coverage"]["NMPA_CDE"].update(state="partial", query="synthetic", checked_at="2026-09-28",
            subtasks={"NMPA": {"state": "searched_no_hits"},
                      "CDE": {"state": "access_failed", "error_message": "合成访问失败，不能解释为未获批"}})
        bundle["local_context"] = local_context("stale_index")
        bundle["local_context"]["reference_library"].update(status="error", error_type="SyntheticError")
        report = a.assemble(bundle)
        notes = "\n".join(c["text"] for c in report["claims"] if c["id"].startswith(a.RESERVED))
        for token in ("总命中：0", "已取记录：未提供（不按0计）", "是否截断：否", "查询是否完成：否",
                      "NMPA=本次检索无命中（searched_no_hits）", "CDE=访问失败（access_failed）",
                      "合成访问失败，不能解释为未获批", "错误类型：SyntheticError", "索引已过期（stale_index）"):
            self.assertIn(token, notes)
        coverage_note = next(c["text"] for c in report["claims"] if c["id"] == "ASSEMBLY:coverage")
        self.assertEqual(coverage_note.count("未列示的计数或事项状态均未提供，不按0计"), 1)
        pubmed_line = next(line for line in coverage_note.splitlines() if line.startswith("PubMed；"))
        self.assertIn("总命中：0", pubmed_line)
        self.assertNotIn("已取记录：0", pubmed_line)
        self.assertEqual(report["coverage"], bundle["coverage"])
        self.assertEqual(report["assembly"]["local_context"], bundle["local_context"])

    def test_large_technical_and_issue_records_stay_complete_outside_body(self):
        bundle = fixture()
        local = local_context()
        issues = [{"id": "SYNTHETIC-ISSUE-" + str(i), "title": "合成未闭明细" * 40, "closed": False}
                  for i in range(300)] + [{"id": "CLOSED", "closed": True}, {"id": "UNKNOWN"}]
        local["reference_library"].update(unclosed_items=issues, local_path="C:/NEVER-READ/private-library",
            catalog_sha256="a" * 64, additional_technical_record={"tail": "END-TECHNICAL" * 300})
        bundle["local_context"] = local
        report = a.assemble(bundle)
        notes = "\n".join(c["text"] for c in report["claims"] if c["id"].startswith(a.RESERVED))
        for token in ("事项台账：302项", "未关闭：300项", "已关闭：1项", "关闭状态未明：1项",
                      "全部标题、原因和明细见完整附件", "local_context.json"):
            self.assertIn(token, notes)
        for token in ("SYNTHETIC-ISSUE-299", "C:/NEVER-READ", "a" * 64, "END-TECHNICAL"):
            self.assertNotIn(token, notes)
        self.assertLess(len(notes), 4500)
        self.assertEqual(report["assembly"]["local_context"], local)
        empty = a.metadata_summary({"status": "error", "unclosed_items": []}, "合成", "附件")
        missing = a.metadata_summary({"status": "error"}, "合成", "附件")
        self.assertIn("事项台账：0项", empty)
        self.assertIn("未关闭：0项", empty)
        self.assertIn("未关闭事项：未登记（不按0计）", missing)

    def test_duplicate_source_and_claim_ids_rejected_without_deduplication(self):
        for field, message in (("sources", "source_id缺失或重复:S1"), ("evidence", "claim_id缺失或重复:C1")):
            with self.subTest(field=field):
                bundle = fixture()
                bundle[field].append(deepcopy(bundle[field][0]))
                with self.assertRaisesRegex(ValueError, message):
                    a.assemble(bundle)

    def test_missing_fields_are_not_fabricated(self):
        for field in ("section", "text", "status", "support_review", "applicability", "critical", "source_ids", "locators"):
            with self.subTest(field=field):
                bundle = fixture()
                del bundle["evidence"][0][field]
                with self.assertRaises(ValueError):
                    a.assemble(bundle)
        for field in ("accessed_at", "access_level", "title", "url"):
            with self.subTest(field=field):
                bundle = fixture()
                del bundle["sources"][0][field]
                with self.assertRaises(ValueError):
                    a.assemble(bundle)
        report = a.assemble(fixture())
        for field in ("sha256", "publisher", "local_file", "conditions"):
            self.assertNotIn(field, report["sources"][0])
            self.assertNotIn(field, report["claims"][0])

    def test_missing_critical_conditions_not_fabricated(self):
        bundle = fixture()
        bundle["evidence"][0]["critical"] = True
        with self.assertRaisesRegex(ValueError, "关键主张缺研究/适用条件:C1"):
            a.assemble(bundle)

    def test_invalid_section_reserved_id_and_unrecognized_input_rejected(self):
        for section in (0, 15, True, "6"):
            with self.subTest(section=section):
                bundle = fixture()
                bundle["evidence"][0]["section"] = section
                with self.assertRaisesRegex(ValueError, "证据必须显式指定section"):
                    a.assemble(bundle)
        bundle = fixture()
        bundle["evidence"][0]["id"] = "ASSEMBLY:coverage"
        with self.assertRaisesRegex(ValueError, "claim_id使用组装层保留前缀"):
            a.assemble(bundle)
        bundle = fixture()
        bundle["translation_audit"] = {"status": "pending"}
        with self.assertRaisesRegex(ValueError, "证据包未知字段（不静默丢弃）:translation_audit"):
            a.assemble(bundle)

    def test_missing_online_coverage_not_inferred_from_local_hits(self):
        bundle = fixture()
        bundle["local_context"] = local_context()
        del bundle["coverage"]["EMA"]
        with self.assertRaisesRegex(ValueError, "来源状态缺失/无效:EMA"):
            a.assemble(bundle)

    def test_empty_sections_are_explicit_gaps_no_medical_conclusions(self):
        bundle = fixture()
        bundle.update(evidence=[], sources=[])
        report = a.assemble(bundle)
        self.assertEqual(len(report["sections"]), 14)
        self.assertEqual(len(report["claims"]), 15)
        self.assertTrue(all(c["status"] == "evidence_gap" for c in report["claims"]))
        self.assertTrue(all(c["source_ids"] == [] for c in report["claims"]))
        self.assertTrue(all(c["support_review"] == "not_checked" for c in report["claims"]))

    def test_existing_evidence_gap_and_search_subtasks_preserved(self):
        bundle = fixture()
        bundle["evidence"][1]["status"] = "evidence_gap"
        bundle["coverage"]["NMPA_CDE"].update(state="partial", query="synthetic", checked_at="2026-09-28",
            subtasks={"NMPA": {"state": "searched_hits"}, "CDE": {"state": "access_failed"}})
        report = a.assemble(bundle)
        expected = dict(bundle["evidence"][1])
        del expected["section"]
        self.assertEqual(report["claims"][1], expected)
        self.assertEqual(report["coverage"], bundle["coverage"])

    def test_cli_assembles_outside_repo_and_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path, output = Path(directory) / "evidence.json", Path(directory) / "report.json"
            input_path.write_text(json.dumps(fixture()), encoding="utf-8")
            args = [sys.executable, str(SCRIPT), str(input_path), "--out", str(output)]
            result = subprocess.run(args, cwd=directory, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            before = output.read_bytes()
            result = subprocess.run(args, cwd=directory, text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("输出已存在", result.stderr)
            self.assertEqual(output.read_bytes(), before)

    def test_cli_failure_leaves_no_report_or_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = fixture()
            del bundle["sources"][0]["accessed_at"]
            input_path, output = Path(directory) / "evidence.json", Path(directory) / "report.json"
            input_path.write_text(json.dumps(bundle), encoding="utf-8")
            self.assertEqual(a.main([str(input_path), "--out", str(output)]), 2)
            self.assertFalse(output.exists())

    def test_json_existing_dangling_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            target, output = Path(directory) / "absent", Path(directory) / "report.json"
            output.symlink_to(target)
            self.assertEqual(a.main(["unused-input", "--out", str(output)]), 2)
            self.assertTrue(output.is_symlink())
            self.assertFalse(target.exists())

    def test_assembled_draft_renders_via_toolkit_with_visible_limits(self):
        bundle = fixture()
        bundle["local_context"] = local_context("not_indexed")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.docx"
            result = a.toolkit.render(a.assemble(bundle), output)
            self.assertFalse(result["medical_approval"])
            markdown = output.with_suffix(".md").read_text(encoding="utf-8")
            self.assertIn("【证据缺口】合成候选原文，尚未核对。", markdown)
            for token in ("not_indexed", "未关闭：1项", "是否截断：是"):
                self.assertIn(token, markdown)
            with zipfile.ZipFile(output) as archive:
                xml = archive.read("word/document.xml").decode()
                self.assertIn('w:name="SEC_14"', xml)
                self.assertIn("not_indexed", xml)
                self.assertIn('w:anchor="REF_1"', xml)


if __name__ == "__main__":
    unittest.main()
