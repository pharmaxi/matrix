"""Metadata search and registered-file access; availability is not applicability."""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from .github_links import github_context, github_fields

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "reference_data"
SCOPE_NOTE = "仅检索资料登记信息；本地收录不代表现行有效、完成全文审阅或适用于具体产品。"


def normalize(value: Any) -> str:
    return re.sub(r"[\s_()（）\[\]–—-]+", "", unicodedata.normalize("NFKC", str(value)).replace("\\", "/").casefold())


def original_library_path(value: Any) -> str:
    """Display only an existing library-relative path, never a machine path."""
    text = str(value or "").replace("\\", "/")
    path = PurePosixPath(text)
    if (not text or ":" in text or path.is_absolute() or ".." in path.parts
            or any(ord(c) < 32 for c in text)):
        return ""
    return text


class ReferenceLibrary:
    def __init__(self, root: str | Path = DEFAULT_ROOT):
        self.root = Path(root).resolve()
        self.catalog_path = self.root / "catalog.json"
        self.data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        if self.data.get("schema_version") != 1:
            raise ValueError("Unsupported reference catalog schema")
        self.files = self.data["files"]
        self.by_id = {f["file_id"]: f for f in self.files}
        if len(self.by_id) != len(self.files):
            raise ValueError("Duplicate file IDs")
        self.sources = {s["id"]: s for s in self.data["sources"]}
        self._search_text = {f["file_id"]: normalize(" ".join([
            f["file_id"], f["title"], f["source_title"], f["file_version"],
            f["file_status"], " ".join(f["keywords"]), " ".join(f["topics"]),
        ])) for f in self.files}
        # Employee lookup includes original names. Drug preflight keeps its
        # original title/keyword scope and never gains path-only candidates.
        self._employee_search_text = {
            f["file_id"]: self._search_text[f["file_id"]] + normalize(" ".join([
                str(f.get("original_filename", "")),
                original_library_path(f.get("original_relative_path", "")),
            ])) for f in self.files}

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.catalog_path.read_bytes()).hexdigest()

    @property
    def text_fingerprint(self) -> str:
        records = sorted((r["file_id"], r["sha256"], r["format"]) for r in self.files)
        return hashlib.sha256(json.dumps(records, ensure_ascii=True).encode()).hexdigest()

    def file_path(self, file_id: str, *, verify: bool = False) -> Path:
        row = self.by_id[file_id]
        relative = Path(row["asset_path"])
        path = (self.root / relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(self.root / "files"):
            raise ValueError("Asset must be inside the registered files directory")
        if not path.is_file():
            raise FileNotFoundError(file_id)
        if verify and (path.stat().st_size != row["bytes"] or
                       hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]):
            raise ValueError("Registered file checksum mismatch")
        return path

    def public_record(self, row: dict) -> dict:
        value = {k: v for k, v in row.items() if k not in ("asset_path", "original_relative_path")}
        try:
            self.file_path(row["file_id"])
            value["local_file_available"] = True
        except (ValueError, OSError):
            value["local_file_available"] = False
        value["library_relative_path"] = original_library_path(row.get("original_relative_path", ""))
        value["download_href"] = "/api/library/files/" + row["file_id"]
        # Listing checks existence only. The original download endpoint verifies
        # byte length and SHA256; neither operation is a medical approval.
        value["local_file_integrity"] = "not_checked" if value["local_file_available"] else "unavailable"
        value.update(github_fields(row))
        return value

    def search(self, query: str = "", *, topic: str = "", language: str = "",
               jurisdiction: str = "", kind: str = "", limit: int = 20,
               offset: int = 0, include_original_names: bool = True) -> dict:
        if not 1 <= limit <= 100 or offset < 0 or len(query) > 200:
            raise ValueError("Invalid search bounds")
        tokens = [normalize(t) for t in query.split() if normalize(t)]
        search_text = self._employee_search_text if include_original_names else self._search_text
        candidates = []
        for row in self.files:
            if topic and topic not in row["topic_ids"]:
                continue
            if language and language != row["language"]:
                continue
            if jurisdiction and jurisdiction != row["publishing_jurisdiction"]:
                continue
            if kind and kind != row["kind"]:
                continue
            if not all(t in search_text[row["file_id"]] for t in tokens):
                continue
            exact_id = normalize(query) == normalize(row["file_id"])
            title_hit = bool(tokens) and all(t in normalize(row["title"]) for t in tokens)
            main_text = row.get("role") in ("指导原则正文", "默认主文")
            rank = 1000 * exact_id + 300 * title_hit + 40 * main_text + 25 * row["is_default"]
            candidates.append((rank, row))
        candidates.sort(key=lambda item: (-item[0], item[1]["file_id"]))
        total = len(candidates)
        return {"status": "success" if total else "not_found", "scope": "metadata",
                "scope_note": SCOPE_NOTE, "query": query,
                "original_names_searched": include_original_names,
                "executed_filters": {"topic": topic, "language": language,
                                     "publishing_jurisdiction": jurisdiction, "kind": kind},
                "total_hits": total, "retrieved": len(candidates[offset:offset + limit]),
                "offset": offset, "limit": limit, "has_more": offset + limit < total,
                "catalog_version": self.data["catalog_version"],
                "items": [self.public_record(r) for _, r in candidates[offset:offset + limit]]}

    def stats(self) -> dict:
        return {"sources": len(self.sources), "files": len(self.files),
                "unique_contents": len({r["sha256"] for r in self.files}),
                "catalog_version": self.data["catalog_version"],
                "topics": self.data["topics"],
                "languages": sorted({f["language"] for f in self.files}),
                "jurisdictions": sorted({f["publishing_jurisdiction"] for f in self.files}),
                "kinds": sorted({f["kind"] for f in self.files}),
                "unclosed_items": self.data["unclosed_items"],
                "github_originals": github_context(),
                "scope_note": SCOPE_NOTE}


def get_library() -> ReferenceLibrary:
    # Explicit configuration is authoritative: a missing configured catalog must fail,
    # not silently fall back to a different snapshot.
    return ReferenceLibrary(os.environ.get("MATRIX_REFERENCE_ROOT") or DEFAULT_ROOT)


def preflight(drug_name: str, dosage_form: str = "", specification: str = "") -> dict:
    """Run before online sources; general references are never product matches."""
    context = {"drug_name": drug_name, "requested_filters": {
        "dosage_form": dosage_form, "specification": specification},
        "executed_filters": ["资料题名/管理关键词包含输入药名"],
        "unsupported_filters": ["产品身份、剂型、规格及项目适用性未自动核准"]}
    if not drug_name.strip():
        return {"source": "本地临床参考资料库", "status": "not_queried",
                "query_context": context, "document_state": "metadata_only", "note": "缺少药名，未执行药名关键词检索。"}
    try:
        library = get_library()
        matched = library.search(drug_name, limit=8, include_original_names=False)
        general_ids = {"CN001", "CN028", "CN031", "ICH018", "ICH026", "ICH046"}
        general = [library.public_record(r) for r in library.files
                   if r["source_id"] in general_ids and r["is_default"]]
        selected_ids = {r["source_id"] for r in matched["items"] + general}
        relevant_issues = [g for g in library.data["unclosed_items"]
                           if not g.get("source_ids") or selected_ids.intersection(
                               re.findall(r"[A-Z]+\d+", g["source_ids"]))]
        return {"source": "本地临床参考资料库", "status": "success",
                "searched_at": datetime.now(timezone.utc).isoformat(),
                "catalog_version": library.data["catalog_version"],
                "catalog_sha256": library.fingerprint, "query_context": context,
                "coverage": {"total_hits": matched["total_hits"],
                             "retrieved": matched["retrieved"],
                             "truncated": matched["has_more"],
                             "search_complete": not matched["has_more"]},
                "document_state": "metadata_only", "product_identity_verified": False,
                "keyword_matches": matched["items"], "general_references": general,
                "unclosed_items": relevant_issues, "note": SCOPE_NOTE}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"source": "本地临床参考资料库", "status": "error",
                "query_context": context, "document_state": "metadata_only",
                "error_type": type(exc).__name__,
                "note": "资料库不可用或格式异常；未检索，不能记为未检出。"}


def format_report_references(context: dict) -> str:
    clean = lambda v: str(v).replace("|", "／").replace("\n", " ")
    lines = ["## 本地资料库前置检索", "",
             "以下为题名级候选资料，不属于目标药品证据；没有据此判定BE、BCS、豁免或地区适用性，也没有读取或翻译全文。",
             "", "目录版本：" + clean(context.get("catalog_version", "未取得"))]
    if context.get("status") != "success":
        return "\n".join(lines + ["", clean(context.get("note", "本地资料库未检索"))])
    lines += ["", f"药名关键词命中 {context['coverage']['total_hits']} 条，当前列出 {context['coverage']['retrieved']} 条。"]
    for title, field in [("药名关键词候选（产品身份待核）", "keyword_matches"),
                         ("跨项目通用参考（与药名命中分开）", "general_references")]:
        lines += ["", "### " + title, "", "| 文件ID | 题名 | 文件版次 | 已知限制 | 原始来源 |",
                  "|---|---|---|---|---|"]
        for row in context[field]:
            links = safe_reference_link("官方原文", row.get("source_url"))
            if row.get("github_original_href"):
                links += "；" + safe_reference_link("GitHub原件（固定版本）", row["github_original_href"])
            lines.append("| " + " | ".join([clean(row[k]) for k in
                         ("file_id", "title", "file_version", "file_status")] + [links]) + " |")
    lines += ["", "链接仅指向登记来源或固定提交；私有GitHub库须登录有读取权限的账号。打开链接不代表现行性、完整性或项目适用性已核实。"]
    lines += ["", "本次候选资料相关的后续核验事项（全库台账另见资料库）：" + "；".join(clean(g["title"]) for g in context["unclosed_items"] if not g.get("closed"))]
    return "\n".join(lines)


def safe_reference_link(label: str, value: Any) -> str:
    """Render only supplied HTTP(S) URLs, without credentials or secret queries."""
    from urllib.parse import parse_qsl, urlsplit
    if not isinstance(value, str) or not value.strip():
        return "链接未记录"
    url = value.strip()
    try:
        parts = urlsplit(url)
        unsafe = (parts.scheme not in {"http", "https"} or not parts.hostname
                  or parts.username is not None or parts.password is not None
                  or any(character.isspace() or ord(character) < 32 for character in url)
                  or any(re.search(r"(?:token|api[-_]?key|secret|password|credential|authorization|signature|^sig$|^key$)", key, re.I)
                         for key, _ in parse_qsl(parts.query, keep_blank_values=True)))
    except ValueError:
        unsafe = True
    if unsafe:
        return "链接不宜直接打开（核对登记）"
    # Markdown delimiters and table separators need URI escaping, not guessed URLs.
    encoded = url.replace("(", "%28").replace(")", "%29").replace("|", "%7C")
    return "[" + label.replace("[", "").replace("]", "") + "](" + encoded + ")"
