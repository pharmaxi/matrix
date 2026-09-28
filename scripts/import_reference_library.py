"""Import only manifest-listed public reference files, preserving hashes and IDs."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[1]


def checked_relative(root: Path, value: str) -> Path:
    relative = PurePosixPath(value.replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts or ":" in value:
        raise ValueError("Expected a relative library file path")
    path = root.joinpath(*relative.parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError("File is outside the selected library")
    return path


def jurisdiction(url: str, fallback: str) -> str:
    host = urlsplit(url).hostname or ""
    if host.endswith("fda.gov.tw"):
        return "台湾地区"
    if host.endswith(("fda.gov", "ecfr.gov", "cancer.gov")):
        return "美国"
    if host.endswith("usda.gov"):
        return "美国"
    if host.endswith("ema.europa.eu"):
        return "欧盟"
    if host.endswith(("pmda.go.jp", "mhlw.go.jp")):
        return "日本"
    if host.endswith((".gov.cn", "cde.org.cn", "cfdi.org.cn")):
        return "中国大陆"
    if host.endswith("cnpharm.com") or fallback == "中国":
        return "中国大陆"
    if any(name in fallback for name in ("ICH", "WHO", "CDISC", "MedDRA", "世界医学会")):
        return "国际组织"
    if fallback in ("论文", "共识"):
        return "未确定（学术资料）"
    return fallback


def import_library(root: Path, destination: Path, *, attempts: Path | None = None) -> dict:
    root, destination = root.resolve(), destination.resolve()
    original = root / "99_来源与质量核验/资料库主数据_QA版.json"
    data = json.loads(original.read_text(encoding="utf-8"))
    if (destination / "catalog.json").exists():
        current = json.loads((destination / "catalog.json").read_text(encoding="utf-8"))
        previous = {f["file_id"]: f["sha256"] for f in current["files"]}
        for f in data["files"]:
            if f["file_id"] in previous and previous[f["file_id"]] != f["sha256"]:
                raise ValueError("A stable file ID cannot be reused for changed bytes: " + f["file_id"])
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "files").mkdir(exist_ok=True)
    sources = [{k: s.get(k, "") for k in ("id", "title", "zh_title", "region", "type", "version",
               "status", "use", "url", "publisher", "topics", "keywords", "fulltext_status",
               "chinese_status", "china_adoption", "china_evidence", "checked")} for s in data["sources"]]
    source_map = {s["id"]: s for s in sources}
    topics = {t["key"]: t for t in data["topics"]}
    records = []
    for f in data["files"]:
        if not re.fullmatch(r"[A-Z0-9]+-F\d{3}", f["file_id"]):
            raise ValueError("Invalid file ID")
        path = checked_relative(root, f["path"])
        blob = path.read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        if digest != f["sha256"] or len(blob) != f["bytes"]:
            raise ValueError("Checksum/size mismatch: " + f["file_id"])
        extension = {"html-text": "txt"}.get(f["format"], f["format"])
        if extension not in {"pdf", "doc", "docx", "xlsx", "xls", "txt", "zip"}:
            raise ValueError("Unregistered file format")
        target = destination / "files" / (digest + "." + extension)
        if not target.exists():
            target.write_bytes(blob)
        elif hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("Existing content-addressed asset is corrupt")
        s = source_map[f["source_id"]]
        records.append({"file_id": f["file_id"], "source_id": s["id"], "title": f["document_title"],
            "source_title": s["zh_title"] or s["title"], "title_basis": f.get("title_basis", ""),
            "original_filename": path.name, "original_relative_path": f["path"].replace("\\", "/"),
            "asset_path": "files/" + target.name, "sha256": digest, "bytes": len(blob),
            "format": f["format"], "language": f["language"], "pdf_pages": f.get("pages"),
            "file_status": f["file_status"], "file_version": f["file_version"], "role": f.get("role", ""),
            "file_date": f.get("file_date", ""), "registered_source_version": f["registered_source_version"],
            "publishing_jurisdiction": jurisdiction(f["url"], s["region"]),
            "jurisdiction_basis": "优先按下载监管机构域名识别；无法识别时保留条目地区。不是项目适用性结论",
            "source_tier": f["source_tier"], "publisher": f["publisher"],
            "source_url": f["source_url"], "download_url": f["url"],
            "topic_ids": s["topics"], "topics": [topics[k]["name"] for k in s["topics"]],
            "keywords": s["keywords"], "kind": f["version_class"], "is_default": f["is_default"],
            "acquisition_state": f["acquisition_state"], "chinese_status": s["chinese_status"],
            "china_adoption": s["china_adoption"], "china_evidence": s["china_evidence"],
            "inventory_checked_on": f["inventory_checked"], "source_check_recorded_on": f["online_checked"],
            "source_check_scope": f["online_check_scope"],
            "version_identification_checked_on": f.get("version_identification_checked", ""),
            "project_applicability_verified": False,
            "same_content_records": f.get("same_content_records", ""),
            "date_discrepancy": f.get("date_discrepancy", ""),
            "source_label_discrepancy": f.get("source_label_discrepancy", "")})
    ids = [r["file_id"] for r in records]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate file ID")
    issues = []
    for g in data["gaps"]:
        # Known source adoption and future project application are separate work items.
        title = g["name"]
        if "项目" in g.get("work_type", "") or g["status"] == "已核对":
            title = "项目应用复核：" + title
        issues.append({"id": g.get("management_id", ""), "title": title, "state": g["status"],
                       "kind": g.get("work_type", "获取或版本核验"), "impact": g["impact"],
                       "next_action": g["action"], "source_ids": g["ids"], "closed": False})
    for m in data["chinese_matrix"]:
        if "待" in m["local_status"] or "未" in m["local_status"] or not m.get("local_path"):
            issues.append({"id": m["id"], "title": "中文核验：" + m["title"],
                           "state": m["local_status"], "kind": "中文获取/版本核验",
                           "source_ids": "、".join(m["parents"]), "closed": False,
                           "source_url": m["official_url"],
                           "next_action": "取得完整附件并核对题名、版次、译文状态及中国采用条件"})
    issues.append({"id": "DSUR-REG-2020", "title": "DSUR管理规范完整正文及区域附件",
                   "kind": "正文及附件获取", "state": "完整附件未取得；已有3页预览不得入库",
                   "closed": False, "source_ids": "ICH016、CN047",
                   "next_action": "取得2020年第7号完整附件，结合2026年问答核对"})
    attempt_records = []
    if attempts:
        for a in json.loads(attempts.read_text(encoding="utf-8")):
            obtained = a.get("status") == "OK" and a.get("format") in ("pdf", "doc", "docx")
            attempt_records.append({"id": a["id"], "url": a["url"], "attempted_on": "2026-09-28",
                                    "file_obtained": obtained,
                                    "outcome": "file_received_pending_review" if obtained else "download_failed",
                                    "error": a.get("error", "Response was not a document")})
    catalog = {"schema_version": 1, "catalog_version": "2026-09-28",
               "upstream_snapshot_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
               "source_inventory_verified_on": "2026-09-15", "import_verified_on": "2026-09-28",
               "scope": "BE、早期临床及跨项目共性参考资料；不是全部现行指南全集",
               "topics": data["topics"], "sources": sources, "files": records,
               "unclosed_items": issues, "chinese_audit": [
                   {k: v for k, v in m.items() if k not in ("local_path", "directory_cells")}
                   for m in data["chinese_matrix"]], "retrieval_attempts": attempt_records}
    (destination / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary = {"sources": len(sources), "file_records": len(records),
               "unique_assets": len({r["asset_path"] for r in records}),
               "bytes_before_deduplication": sum(r["bytes"] for r in records),
               "all_registered_hashes_verified": True, "core_cde_chinese_gaps_closed": 0}
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library_root", type=Path)
    parser.add_argument("--destination", type=Path, default=REPO / "reference_data")
    parser.add_argument("--attempts", type=Path)
    args = parser.parse_args()
    print(json.dumps(import_library(args.library_root, args.destination, attempts=args.attempts), ensure_ascii=False, indent=2))
