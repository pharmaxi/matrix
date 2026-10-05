"""Optional page-located text extraction. No OCR and no semantic verification."""
from __future__ import annotations

import json
import hashlib
import re
import sqlite3
import unicodedata
import gc
import tempfile
import threading
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from .catalog import ReferenceLibrary

_PDFIUM_LOCK = threading.Lock()


def _extract_pdfium_pages(path: Path) -> list[tuple[int, str]]:
    import pypdfium2 as pdfium
    # PDFium is not thread-safe even across different documents.
    with _PDFIUM_LOCK, pdfium.PdfDocument(str(path)) as document:
        result = []
        for i in range(len(document)):
            page = document[i]
            try:
                text = page.get_textpage()
                try:
                    result.append((i + 1, text.get_text_bounded()))
                finally:
                    text.close()
            finally:
                page.close()
        return result


def extract_pdf_pages(path: Path) -> list[tuple[int, str]]:
    """One parser process per file bounds hangs and releases native parser state."""
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "reference_library.pdf_worker", str(path)],
                            capture_output=True, timeout=45, check=True)
    pages = json.loads(result.stdout.decode("utf-8"))
    for _, text in pages:
        text.encode("utf-8")  # Reject undecodable surrogate output, not silent substitution.
    return pages


def fold(text: str) -> str:
    # Preserve decimal points, comparators and minus signs in scientific queries.
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


def _excerpt_start(text: str, query: str) -> int:
    """Locate the folded match, then map its first character to literal text."""
    normalized = fold(text)
    position = normalized.find(fold(query))
    if position < 0:
        position = next((p for term in sorted(query.split(), key=len, reverse=True)
                         if (p := normalized.find(fold(term))) >= 0), -1)
    if position < 0:
        return 0
    # Find the first raw prefix whose folded length exceeds the match offset.
    # This upper bound keeps the first source character for compatibility
    # expansions and composed Unicode characters, and skips removed whitespace.
    # Prefix folding is O(n log n), not a fold for every raw character.
    left, right = 0, len(text)
    while left < right:
        middle = (left + right) // 2
        if len(fold(text[:middle])) <= position:
            left = middle + 1
        else:
            right = middle
    return max(0, left - 1 - 120)


def extraction_fingerprint(library: ReferenceLibrary) -> str:
    digest = hashlib.sha256(("word-sidecars-v1:" + library.text_fingerprint).encode())
    for row in sorted(library.files, key=lambda r: r["file_id"]):
        path = library.root / "extracted" / (row["file_id"] + ".json")
        if path.is_file():
            digest.update(row["file_id"].encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def read_word_sidecar(library: ReferenceLibrary, row: dict) -> dict | None:
    path = library.root / "extracted" / (row["file_id"] + ".json")
    if not path.is_file():
        return None
    data = json.loads(path.read_text("utf-8"))
    if (data.get("schema_version") != 1 or data.get("file_id") != row["file_id"]
            or data.get("source_sha256") != row["sha256"] or data.get("ocr_used") is not False
            or data.get("project_applicability_verified") is not False
            or data.get("status") not in ("text_extracted_layout_unverified", "text_partial_image_formula_unextracted")):
        raise ValueError("Invalid or mismatched extraction sidecar")
    if (not isinstance(data.get("method"), str) or not data["method"].strip()
            or not isinstance(data.get("units"), list) or not data["units"]
            or any(not isinstance(u, dict) or not isinstance(u.get("text"), str)
                   or not isinstance(u.get("location"), str) or not u["location"].strip()
                   for u in data["units"])):
        raise ValueError("Missing extraction method, text or location")
    return data


def build_index(library: ReferenceLibrary, destination: Path, progress=None, *, extraction_bundle: Path | None = None) -> dict:
    if extraction_bundle is not None:
        from .extraction_candidates import build_candidate_index
        return build_candidate_index(library, destination, extraction_bundle)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=destination.name + ".", suffix=".building.sqlite",
                                     dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    counts = {"documents": 0, "pdfs": 0, "pdf_pages": 0, "pdf_pages_with_text": 0,
              "web_snapshots": 0, "text_units": 0, "units_with_text": 0,
              "unsupported_formats": 0, "errors": 0}
    with closing(sqlite3.connect(temporary)) as db, db:
        db.executescript("CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);"
                         "CREATE TABLE documents(file_id TEXT PRIMARY KEY,sha256 TEXT,status TEXT,pages INTEGER,text_pages INTEGER,error TEXT);"
                         "CREATE TABLE pages(file_id TEXT,page INTEGER,text TEXT,normalized TEXT,location TEXT,method TEXT,PRIMARY KEY(file_id,page));")
        for row in library.files:
            if progress:
                progress(row["file_id"])
            pages = []
            status, error = "unsupported_format", ""
            locations, method = {}, "native_text"
            try:
                path = library.file_path(row["file_id"], verify=True)
                if row["format"] == "pdf":
                    pages = extract_pdf_pages(path)
                    status = "pdf_text_present_all_pages" if all(t.strip() for _, t in pages) else "pdf_text_partial"
                    counts["pdfs"] += 1
                elif row["format"] == "html-text":
                    pages = [(0, path.read_text(encoding="utf-8"))]
                    status = "web_text_snapshot"
                elif row["format"] in ("doc", "docx"):
                    derived = read_word_sidecar(library, row)
                    if derived is None:
                        counts["unsupported_formats"] += 1
                    else:
                        pages = [(i, u["text"]) for i, u in enumerate(derived["units"], 1)]
                        locations = {i: u["location"] for i, u in enumerate(derived["units"], 1)}
                        method, status = derived["method"], derived["status"]
                else:
                    counts["unsupported_formats"] += 1
            except Exception as exc:
                # A failure after collecting some units must not publish those
                # units as ordinary searchable evidence.
                pages, locations = [], {}
                status, error = "parse_failed", type(exc).__name__
                counts["errors"] += 1
            count_text = sum(bool(text.strip()) for _, text in pages)
            db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (row["file_id"], row["sha256"], status, len(pages), count_text, error))
            db.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)", [(row["file_id"], n, t, fold(t), locations.get(n, f"PDF第{n}页" if row["format"] == "pdf" else "网页文本快照（无PDF页码）"), method) for n, t in pages])
            counts["documents"] += 1
            counts["text_units"] += len(pages)
            counts["units_with_text"] += count_text
            if row["format"] == "pdf":
                counts["pdf_pages"] += len(pages)
                counts["pdf_pages_with_text"] += count_text
            elif row["format"] == "html-text" and pages:
                counts["web_snapshots"] += 1
            db.commit()
            gc.collect()
        db.execute("INSERT INTO meta VALUES('corpus_sha256',?)", (library.text_fingerprint,))
        db.execute("INSERT INTO meta VALUES('extraction_sha256',?)", (extraction_fingerprint(library),))
        db.execute("INSERT INTO meta VALUES('coverage',?)", (json.dumps(counts),))
    temporary.replace(destination)
    return counts


def search_pages(library: ReferenceLibrary, database: Path, query: str, *, limit=20, offset=0, extraction_bundle: Path | None = None) -> dict:
    if not query.strip() or not fold(query) or len(query) > 200 or not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Full text search needs a query and valid bounds")
    path = Path(database).resolve()
    if not path.is_file():
        return {"status": "not_indexed", "scope": "extracted_text", "items": [],
                "note": "请先运行 python -m reference_library index。未建立索引不是未检出。"}
    if extraction_bundle is not None:
        from .extraction_candidates import search_candidate_pages
        return search_candidate_pages(library, path, query, extraction_bundle, limit=limit, offset=offset)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        kind = db.execute("SELECT value FROM meta WHERE key='index_kind'").fetchone()
        if kind:
            return {"status": "explicit_candidate_bundle_required", "scope": "explicit_candidate_extracted_text", "items": [],
                    "note": "候选提取索引仅在显式选择对应候选包时可查阅；未自动用于原正文检索。"}
        stored = db.execute("SELECT value FROM meta WHERE key='corpus_sha256'").fetchone()
        derived = db.execute("SELECT value FROM meta WHERE key='extraction_sha256'").fetchone()
        if not stored or stored[0] != library.text_fingerprint or not derived or derived[0] != extraction_fingerprint(library):
            return {"status": "stale_index", "scope": "extracted_text", "items": [], "note": "目录已变化，请重建正文索引。"}
        tokens = [fold(t) for t in query.split() if fold(t)]
        # Older indexes may contain partially collected units for failed
        # documents. Keep them out of both hit counts and returned snippets.
        where = " AND ".join("instr(normalized,?)>0" for _ in tokens)
        where += " AND EXISTS (SELECT 1 FROM documents d WHERE d.file_id=pages.file_id AND d.status NOT IN ('parse_failed','unsupported_format'))"
        total = db.execute("SELECT count(*) FROM pages WHERE " + where, tokens).fetchone()[0]
        # Navigation preference only: being a default/main file is not an applicability verdict.
        def priority(file_id):
            row = library.by_id[file_id]
            return 40 * (row.get("role") in ("指导原则正文", "默认主文")) + 25 * row["is_default"]
        db.create_function("reference_priority", 1, priority)
        rows = db.execute("SELECT file_id,page,text,location,method,(SELECT status FROM documents d WHERE d.file_id=pages.file_id) FROM pages WHERE " + where + " ORDER BY reference_priority(file_id) DESC,file_id,page LIMIT ? OFFSET ?", [*tokens, limit, offset]).fetchall()
        items = []
        for file_id, page, text, location, method, extraction_status in rows:
            record = library.public_record(library.by_id[file_id])
            # A bounded literal excerpt, never an invented abstract or page number.
            start = _excerpt_start(text, query)
            items.append({"file_id": file_id, "title": record["title"], "pdf_page": page if record["format"] == "pdf" else None,
                          "location": location, "extraction_method": method,
                          "source_sha256": record["sha256"], "extraction_status": extraction_status,
                          "excerpt": text[start:start + 650], "excerpt_truncated": start > 0 or start + 650 < len(text),
                          "file_status": record["file_status"], "source_url": record["source_url"],
                          "acquisition_state": record.get("acquisition_state", "未登记"),
                          "file_version": record["file_version"], "project_applicability_verified": False,
                          "document_state": "abstract_only" if record.get("acquisition_state") == "仅摘要" else "extracted_text_snippet",
                          "download_href": record["download_href"] + (f"#page={page}" if record["format"] == "pdf" and page else "")})
        coverage = json.loads(db.execute("SELECT value FROM meta WHERE key='coverage'").fetchone()[0])
    return {"status": "success" if total else "not_found", "scope": "extracted_text", "query": query,
            "total_hits": total, "offset": offset, "limit": limit, "has_more": offset + limit < total,
            "coverage": coverage, "items": items,
            "note": "按关键词同时出现匹配已提取文字；登记主文优先，同一文件按页码排列。未做OCR、表图校勘或全文翻译。PDF保留物理页码；Word按正文块/表格定位，无固定物理页码。"}

