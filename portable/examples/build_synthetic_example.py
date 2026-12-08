"""Reproduce the public, wholly fictitious portable example; no external I/O."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_example() -> dict:
    originals = [
        "SYNTHETIC demonstration only. A fictitious nominal dose of 10 mg is shown to test preservation of units. No efficacy or safety endpoint was measured. These values do not describe a medicine or a person.",
        "SYNTHETIC demonstration only. The fictitious field has no result (not measured). A missing result must not be reported as normal or zero. No study was conducted.",
    ]
    translations = [
        "仅供SYNTHETIC合成演示。展示虚构名义剂量10 mg，以检查单位是否保留。未测定任何疗效或安全性指标。这些数值不描述真实药品或人员。",
        "仅供SYNTHETIC合成演示。该虚构字段没有结果（未测定）。缺失结果不得报告为正常或零值。未开展任何研究。",
    ]
    statements = [
        "合成示例字段包含虚构名义剂量10 mg，仅演示数值与单位保留；未测定疗效或安全性指标，不能作为药品临床证据。",
        "合成示例中结果缺失且未测定，不得转写为正常或零值；该示例未开展研究，不能用于项目决策。",
    ]
    pending = {"state": "pending", "note": "公开合成演示；未开展人类专业审阅或批准。"}
    source = {
        "id": "DEMO-S1", "title": "SYNTHETIC公开虚构文字，仅演示程序流程",
        "url": "https://example.invalid/matrix-synthetic", "accessed_at": "2026-10-08",
        "access_level": "fulltext", "language": "en",
        "identity": {"drug": "SYNTHETIC", "salt_form": "synthetic-salt", "identity_status": "unconfirmed"},
        "notes": "专为软件演示编写的内嵌虚构文字，不是网络取得原件。日期为示例编写日期；链接是无效占位地址。",
    }
    segments = []
    claims = []
    for index, (original, translation, statement) in enumerate(zip(originals, translations, statements), 1):
        segment_id = f"DEMO-SEG{index}"
        segments.append({
            "id": segment_id, "source_id": "DEMO-S1", "locator": f"内嵌虚构文字 / 完整演示段{index}",
            "language": "en", "selected_scope": "selected_passage", "original_text": original,
            "original_sha256": digest(original), "original_review": dict(pending),
            "translation": {"status": "provided", "text": translation, "sha256": digest(translation),
                "scope": "complete_selected_segment", "review": dict(pending)},
        })
        claim = {
            "id": f"DEMO-C{index}", "section": 6 if index == 1 else 13, "segment_ids": [segment_id],
            "status": "candidate", "critical": False, "support_review": "not_checked", "applicability": "unknown",
            "conditions": {"population": "纯虚构，无参与者", "study_status": "未开展研究", "food": "不适用；纯程序演示"},
            "review_records": {"support": dict(pending), "applicability": dict(pending)},
            "report_statement": {"text": statement, "sha256": digest(statement), "review": dict(pending),
                "basis": [{"segment_id": segment_id, "text_kind": "translation", "text_sha256": digest(translation)}]},
            "notes": "公开合成示例；不构成真实证据或医学建议。",
        }
        if index == 1:
            claim["conditions"]["dose"] = "虚构名义剂量10 mg"
            claim["numeric_units"] = [{"original_value": "10", "original_unit": "mg", "translation_value": "10", "translation_unit": "mg"}]
        claims.append(claim)
    return {
        "schema_version": 1, "kind": "reviewed_evidence_dossier", "title": "SYNTHETIC公开合成操作示例（无临床证据）",
        "drug": "SYNTHETIC", "as_of": "2026-10-08",
        "identity": {"drug": "SYNTHETIC", "salt_form": "synthetic-salt", "identity_status": "unconfirmed"},
        "coverage": {key: {"state": "not_searched", "note": "仅离线虚构示例；未执行真实检索。"}
            for key in ("FDA", "EMA", "PMDA", "NMPA_CDE", "HealthCanada", "PubMed")},
        "sources": [source], "segments": segments, "claims": claims,
        "machine_checks": {"state": "synthetic_demo_only", "human_approval": False},
        "notes": "全部内容虚构、全部审阅pending、全部陈述candidate。创建日期不代表来源检索日期。无真实药品、人类研究、临床结论、私有路径、账号或密钥。",
    }


if __name__ == "__main__":
    target = Path(__file__).with_name("SYNTHETIC_candidate_dossier.json")
    dossier = build_example()
    target.write_text(json.dumps(dossier, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    request = {"drug_name": "SYNTHETIC", "format": "zip", "include_mapping_report": True,
               "include_llm_report": False, "reviewed_evidence_dossier": dossier,
               "raw_data": {}, "parsed_data": {}}
    target.with_name("SYNTHETIC_report_request.json").write_text(
        json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
