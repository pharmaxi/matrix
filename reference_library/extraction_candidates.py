"""Explicit, source-bound candidate text views; no extraction or evidence approval.

Only registered original files are opened. Candidate paths, external OOXML
relationships and ZIP entries are never extracted or followed.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from .catalog import ReferenceLibrary

SCHEMA = "s4-extraction-candidates/v1"
METHODS = {"native_pdf_text", "native_word_com", "native_ooxml", "native_xlsx_xml",
           "zip_member_listing", "raw_ocr", "raw_ocr_visual_corrected", "ai_visual_transcription"}
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
      "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
      "v": "urn:schemas-microsoft-com:vml",
      "o": "urn:schemas-microsoft-com:office:office"}
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_BUNDLE_BYTES = 80_000_000
MAX_MEMBER_BYTES = 40_000_000
NOTE = ("显式候选提取视图，仅检索本包申请的范围，不是全库或全文查全；"
        "本入口校验原件/定位/字节绑定，不重新抽取或逐字认证调用方的候选文字与方法声明。"
        "原文片段及候选中译保留待审状态，哈希/定位校验不代表语义支持、适用性或人类批准。")


def sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode("utf-8") if isinstance(text, str) else text).hexdigest()


def source_root_sha256(library: ReferenceLibrary) -> str:
    return sha(str(library.root.resolve()))


def _object(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or not set(required) <= set(value):
        raise ValueError("Missing or unrecognized candidate fields")
    return value


def _text(value, name="text", *, empty=False, maximum=2_000_000):
    if not isinstance(value, str) or (not empty and not value.strip()) or len(value) > maximum:
        raise ValueError("Invalid candidate " + name)
    value.encode("utf-8")
    return value


def _hash(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("Invalid SHA256")
    return value


def _strings(value):
    if not isinstance(value, list) or any(not isinstance(s, str) or not s.strip() for s in value):
        raise ValueError("Expected limitation or issue strings")


def _positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Invalid source location bound")
    return value


def _safe_member(value):
    _text(value, "archive member", maximum=500)
    p = PurePosixPath(value)
    if ("\\" in value or ":" in value or p.is_absolute() or ".." in p.parts
            or any(ord(c) < 32 for c in value) or str(p) != value):
        raise ValueError("Unsafe archive member")
    return value


def _archive(payload):
    z = zipfile.ZipFile(io.BytesIO(payload))
    names = z.namelist()
    if len(names) != len(set(names)):
        z.close()
        raise ValueError("Duplicate archive member names")
    return z


def _member(z, name):
    name = _safe_member(name)
    info = z.getinfo(name)
    if info.is_dir() or info.flag_bits & 1 or info.file_size > MAX_MEMBER_BYTES:
        raise ValueError("Unsupported or oversized archive member")
    return z.read(info)


def _xml(z, part):
    cache = getattr(z, "_candidate_xml_cache", None)
    if cache is None:
        cache = z._candidate_xml_cache = {}
    if part in cache:
        return cache[part]
    data = _member(z, part)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("DTD is not allowed")
    cache[part] = ET.fromstring(data)
    return cache[part]


def _node(root, expression):
    # Exact child/index paths only: no parent, descendant, wildcard or predicate
    # expressions that could accidentally locate a different source component.
    steps = expression.strip("/").split("/") if isinstance(expression, str) else []
    if not steps or len(steps) > 40:
        raise ValueError("Invalid XML location")
    def parse(step):
        m = re.fullmatch(r"(?:([a-z][a-z0-9]*):)?([A-Za-z][A-Za-z0-9_-]*)(?:\[([1-9][0-9]*)\])?", step)
        if not m or (m[1] and m[1] not in NS):
            raise ValueError("Unsupported XML location syntax")
        return ("{" + NS[m[1]] + "}" + m[2] if m[1] else m[2]), int(m[3] or 1)
    def matches(actual, wanted):
        return actual == wanted if wanted.startswith("{") else actual.rsplit("}", 1)[-1] == wanted
    tag, index = parse(steps[0])
    if not matches(root.tag, tag) or index != 1:
        raise ValueError("XML root location mismatch")
    node = root
    for step in steps[1:]:
        tag, index = parse(step)
        children = [c for c in node if matches(c.tag, tag)]
        if index > len(children):
            raise ValueError("XML location outside source")
        node = children[index - 1]
    return node


def _sheets(z):
    if hasattr(z, "_candidate_sheet_cache"):
        return z._candidate_sheet_cache
    workbook = _xml(z, "xl/workbook.xml")
    rels = _xml(z, "xl/_rels/workbook.xml.rels")
    targets = {r.attrib["Id"]: r.attrib.get("Target", "") for r in rels
               if r.attrib.get("TargetMode") != "External"}
    result = {}
    for s in workbook.findall("s:sheets/s:sheet", NS):
        target = targets.get(s.attrib.get("{" + NS["r"] + "}id"), "")
        # OPC sheet relationships often use absolute package paths.
        if target.startswith("/"):
            part = target[1:]
        else:
            part = "xl/" + target
        _safe_member(part)
        if not part.startswith("xl/worksheets/"):
            raise ValueError("Unsupported sheet relationship")
        result[s.attrib["name"]] = part
    z._candidate_sheet_cache = result
    return result


def _excel_location(z, loc):
    kind = loc.get("kind")
    if kind == "excel_cell":
        _object(loc, ("kind", "sheet", "cell"), ("label",))
        cell = _text(loc["cell"], "cell", maximum=20)
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", cell):
            raise ValueError("Invalid Excel cell")
        letters, digits = re.fullmatch(r"([A-Z]+)([0-9]+)", cell).groups()
        column = 0
        for letter in letters:
            column = column * 26 + ord(letter) - 64
        if column > 16384 or int(digits) > 1048576:
            raise ValueError("Excel cell outside sheet bounds")
        part = _sheets(z).get(loc["sheet"])
        cache = getattr(z, "_candidate_cell_cache", None)
        if cache is None:
            cache = z._candidate_cell_cache = {}
        if part and part not in cache:
            coordinates = [c.attrib.get("r") for c in _xml(z, part).iter("{" + NS["s"] + "}c")]
            if len(coordinates) != len(set(coordinates)):
                raise ValueError("Duplicate source Excel cell coordinates")
            cache[part] = set(coordinates)
        if not part or cell not in cache[part]:
            raise ValueError("Excel cell absent from registered source")
    elif kind == "excel_structure":
        _object(loc, ("kind", "part", "xml_path", "sheet", "feature"), ("label",))
        part = _safe_member(loc["part"])
        if not part.startswith("xl/") or not part.endswith(".xml"):
            raise ValueError("Invalid Excel structure part")
        _text(loc["feature"], "feature", maximum=100)
        if loc["sheet"] and loc["sheet"] not in _sheets(z):
            raise ValueError("Unknown Excel sheet")
        if part.startswith("xl/worksheets/") and _sheets(z).get(loc["sheet"]) != part:
            raise ValueError("Cross-sheet XML location")
        _node(_xml(z, part), loc["xml_path"])
    else:
        raise ValueError("Unsupported nested Excel location")


class _Source:
    def __init__(self, library, row):
        self.library, self.row = library, row
        self.path = library.file_path(row["file_id"], verify=True)
        # Inspect the same immutable source bytes whose hash was checked, even
        # if an external writer changes the registered path during validation.
        payload = self.path.read_bytes()
        if len(payload) != row["bytes"] or sha(payload) != row["sha256"]:
            raise ValueError("Registered source changed during candidate validation")
        self.zip = None
        self.nested_zips = {}
        self.pdf_pages = None
        self.sidecar = None
        if row["format"] == "pdf":
            # Same optional parser and lock as the original fulltext index.
            import pypdfium2 as pdfium
            from .fulltext import _PDFIUM_LOCK
            with _PDFIUM_LOCK, pdfium.PdfDocument(payload) as pdf:
                self.pdf_pages = len(pdf)
        elif row["format"] in ("docx", "xlsx", "zip"):
            self.zip = _archive(payload)
        elif row["format"] == "doc":
            from .fulltext import read_word_sidecar
            self.sidecar = read_word_sidecar(library, row)
            if self.sidecar is None:
                raise ValueError("Legacy DOC candidate needs registered v1 locator sidecar")
        else:
            raise ValueError("Unsupported extraction candidate source format")

    def close(self):
        for z in self.nested_zips.values():
            z.close()
        if self.zip:
            self.zip.close()

    def location(self, loc):
        if not isinstance(loc, dict):
            raise ValueError("Structured source location required")
        if "label" in loc:
            _text(loc["label"], "location label", maximum=500)
        fmt, kind = self.row["format"], loc.get("kind")
        if fmt == "pdf" and kind == "physical_pdf_page":
            _object(loc, ("kind", "page"), ("label",))
            if _positive(loc["page"]) > self.pdf_pages:
                raise ValueError("PDF physical page outside registered source")
        elif fmt == "docx" and kind == "word_block":
            if "xml_path" in loc:
                _object(loc, ("kind", "part", "xml_path", "block_kind"), ("label", "paragraph", "table", "row", "cell"))
                part = _safe_member(loc["part"])
                if not part.startswith("word/") or not part.endswith(".xml"):
                    raise ValueError("Invalid Word part")
                node = _node(_xml(self.zip, part), loc["xml_path"])
                role = loc["block_kind"]
                tags = {"paragraph": "p", "table_cell": "tc", "empty_table_cell": "tc",
                        "field_instruction": "instrText", "header": "p", "footer": "p",
                        "footnote": "footnote", "endnote": "endnote", "comment": "comment",
                        "text": "t", "table": "tbl", "table_cell_paragraph": "p"}
                if role not in tags or node.tag.rsplit("}", 1)[-1] != tags[role]:
                    raise ValueError("Word node role mismatch")
                for key, tag in (("paragraph", "p"), ("table", "tbl"), ("row", "tr"), ("cell", "tc")):
                    if key in loc:
                        numbers = re.findall(r"(?:^|/)(?:w:)?" + tag + r"\[([1-9][0-9]*)\]", loc["xml_path"])
                        if not numbers or _positive(loc[key]) != int(numbers[-1]):
                            raise ValueError("Word numeric anchor disagrees with XML location")
            elif loc.get("block_kind") == "paragraph":
                _object(loc, ("kind", "block_kind", "paragraph"), ("label",))
                body = _xml(self.zip, "word/document.xml").find("w:body", NS)
                paragraphs = list(body.iter("{" + NS["w"] + "}p"))
                if _positive(loc["paragraph"]) > len(paragraphs):
                    raise ValueError("Word paragraph outside source")
            elif loc.get("block_kind") == "table_cell":
                _object(loc, ("kind", "block_kind", "table", "row", "cell"), ("label",))
                body = _xml(self.zip, "word/document.xml").find("w:body", NS)
                nodes = list(body.iter("{" + NS["w"] + "}tbl"))
                for key, tag in (("table", "tbl"), ("row", "tr"), ("cell", "tc")):
                    number = _positive(loc[key])
                    if number > len(nodes):
                        raise ValueError("Word table location outside source")
                    node = nodes[number - 1]
                    nodes = list(node.findall("w:" + ({"tbl": "tr", "tr": "tc", "tc": "p"}[tag]), NS))
            else:
                raise ValueError("Unsupported Word block location")
        elif fmt == "doc" and kind == "legacy_word_sidecar":
            _object(loc, ("kind", "location", "sidecar_sha256"),
                    ("label", "derived_pdf_page", "derived_pdf_sha256"))
            sidepath = self.library.root / "extracted" / (self.row["file_id"] + ".json")
            if sha(sidepath.read_bytes()) != _hash(loc["sidecar_sha256"]):
                raise ValueError("Legacy locator sidecar changed")
            if loc["location"] not in {u["location"] for u in self.sidecar["units"]}:
                raise ValueError("Legacy DOC location absent from registered sidecar")
            if ("derived_pdf_page" in loc) != ("derived_pdf_sha256" in loc):
                raise ValueError("Converted pagination needs declared PDF hash")
            if "derived_pdf_page" in loc:
                _positive(loc["derived_pdf_page"])
                _hash(loc["derived_pdf_sha256"])
        elif fmt == "xlsx":
            _excel_location(self.zip, loc)
        elif fmt == "zip" and kind == "zip_member":
            _object(loc, ("kind", "member"), ("inner_location", "label"))
            member = _safe_member(loc["member"])
            # Even a listing checks an actual member, but no extraction or
            # linked/remote content execution takes place.
            payload = None if member in self.nested_zips else _member(self.zip, member)
            if "inner_location" in loc:
                if not member.casefold().endswith(".xlsx"):
                    raise ValueError("Nested location needs actual XLSX member")
                if member not in self.nested_zips:
                    self.nested_zips[member] = _archive(payload)
                _excel_location(self.nested_zips[member], loc["inner_location"])
        else:
            raise ValueError("Location kind does not match registered source format")


def _process(method, process, fmt):
    if method not in METHODS:
        raise ValueError("Unknown extraction method")
    _object(process, ("tool", "tool_version", "ocr_performed", "ai_visual_transcription", "visual_review"),
            ("requested_language", "ocr_language", "language_model_match", "ocr_status", "no_office_save", "no_recalculation_performed"))
    _text(process["tool"], "tool", maximum=200)
    _text(process["tool_version"], "tool version", maximum=200)
    isocr = method in ("raw_ocr", "raw_ocr_visual_corrected")
    if (process["ocr_performed"] is not isocr
            or process["ai_visual_transcription"] is not (method == "ai_visual_transcription")
            or process["visual_review"] not in ("not_performed", "ai_visual_checked")):
        raise ValueError("Extraction method/process mismatch")
    if method == "raw_ocr_visual_corrected" and process["visual_review"] != "ai_visual_checked":
        raise ValueError("OCR visual corrections need explicit AI visual check")
    if "language_model_match" in process and type(process["language_model_match"]) is not bool:
        raise ValueError("Invalid OCR language declaration")
    for key in ("requested_language", "ocr_language", "ocr_status"):
        if key in process:
            _text(process[key], key, maximum=200)
    for key in ("no_office_save", "no_recalculation_performed"):
        if key in process and process[key] is not True:
            raise ValueError("Candidate does not authorize Office saves or calculation")
    native = {"native_pdf_text": {"pdf"}, "native_word_com": {"doc", "docx"},
              "native_ooxml": {"docx"}, "native_xlsx_xml": {"xlsx", "zip"}, "zip_member_listing": {"zip"}}
    if method in native and fmt not in native[method]:
        raise ValueError("Method does not match registered format")


def _location_key(loc):
    # Labels narrow/display a position; they never turn a different page/cell
    # into the declared source position or create a physical Word page.
    return json.dumps({k: v for k, v in loc.items() if k != "label"}, ensure_ascii=False, sort_keys=True)


def _metadata(value):
    """Retain descriptive parser metadata without interpreting it as authority."""
    if isinstance(value, dict):
        for k, v in value.items():
            if (not isinstance(k, str) or k in ("local_file", "asset_path")
                    or k.startswith(("human_", "professional_", "review_", "support_", "applicability_"))):
                raise ValueError("Reserved authority or file-access field in candidate metadata")
            if ("verified" in k or "approved" in k or "authenticated" in k) and v is not False:
                raise ValueError("Candidate metadata cannot claim verification")
            _metadata(v)
    elif isinstance(value, list):
        for v in value:
            _metadata(v)
    elif not isinstance(value, (str, int, float, bool, type(None))):
        raise ValueError("Invalid candidate metadata")


def _unique_json(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate JSON candidate key")
        data[key] = value
    return data


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _translation_text(unit):
    value = unit.get("translation", {})
    return value.get("text", "") if value.get("state") == "provided_candidate" else ""


def _manifest_index_digest(data):
    from .fulltext import fold
    documents = sorted((d["file_id"], _json({k: v for k, v in d.items() if k != "units"})) for d in data["documents"])
    units = sorted((u["unit_id"], d["file_id"], u["text"], fold(u["text"]), _translation_text(u), fold(_translation_text(u)), _json(u))
                   for d in data["documents"] for u in d["units"])
    digest = hashlib.sha256()
    for row in documents + units:
        digest.update(_json(row).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _database_index_digest(db):
    digest = hashlib.sha256()
    for fid, doc in db.execute("SELECT file_id,document_json FROM candidate_documents ORDER BY file_id"):
        digest.update(_json((fid, _json(json.loads(doc, object_pairs_hook=_unique_json)))).encode("utf-8"))
        digest.update(b"\n")
    for uid, fid, text, normalized, translated, translated_normalized, unit in db.execute("SELECT unit_id,file_id,text,normalized,candidate_translation,translation_normalized,unit_json FROM candidates ORDER BY unit_id"):
        digest.update(_json((uid, fid, text, normalized, translated, translated_normalized, _json(json.loads(unit, object_pairs_hook=_unique_json)))).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def candidate_coverage(data):
    docs = data["documents"]
    return {"documents": len(docs), "candidate_units": sum(len(d["units"]) for d in docs),
            "units_with_text": sum(bool(u["text"].strip()) for d in docs for u in d["units"]),
            **{k + "_locations": sum(d["coverage"][k] for d in docs) for k in ("requested", "extracted", "unextracted")}}


def validate_bundle(library: ReferenceLibrary, bundle_path: Path) -> dict:
    path = Path(bundle_path).resolve()
    if not path.is_file() or path.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError("Missing or oversized candidate bundle")
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json)
    _object(data, ("schema_version", "bundle_id", "created_at", "source_root_sha256", "catalog_sha256",
                   "catalog_text_sha256", "status", "documents"), ("issues",))
    if (data["schema_version"] != SCHEMA or data["status"] != "candidate"
            or data["source_root_sha256"] != source_root_sha256(library)
            or data["catalog_sha256"] != library.fingerprint
            or data["catalog_text_sha256"] != library.text_fingerprint):
        raise ValueError("Candidate schema or original library binding mismatch")
    _text(data["bundle_id"], "bundle ID", maximum=150)
    _text(data["created_at"], "creation time", maximum=100)
    _strings(data.get("issues", []))
    if not isinstance(data["documents"], list) or not data["documents"]:
        raise ValueError("Candidate documents required")
    ids, unitids = set(), set()
    files = []
    for doc in data["documents"]:
        _object(doc, ("file_id", "source_sha256", "format", "method", "process", "scope", "coverage", "units"), ("issues",))
        fid = doc["file_id"]
        if not isinstance(fid, str) or fid in ids or fid not in library.by_id:
            raise ValueError("Duplicate or unregistered candidate file ID")
        ids.add(fid)
        row = library.by_id[fid]
        if doc["format"] != row["format"] or _hash(doc["source_sha256"]) != row["sha256"]:
            raise ValueError("Candidate registered source mismatch")
        _strings(doc.get("issues", []))
        source = _Source(library, row)
        try:
            if doc["method"] != "mixed":
                _process(doc["method"], doc["process"], row["format"])
            elif doc["process"] != {}:
                raise ValueError("Mixed method has unit process records, no aggregate success flags")
            if not isinstance(doc["scope"], list) or not doc["scope"] or not isinstance(doc["units"], list):
                raise ValueError("Explicit candidate scope and units required")
            scopes = set()
            for loc in doc["scope"]:
                source.location(loc)
                key = _location_key(loc)
                if key in scopes:
                    raise ValueError("Duplicate candidate scope location")
                scopes.add(key)
            covered = set()
            for unit in doc["units"]:
                _object(unit, ("unit_id", "location", "text", "text_sha256", "translation_status", "review_status", "human_approved"),
                        ("translation", "issues", "image_sha256", "raw_text", "raw_text_sha256", "method", "process", "corrections", "unit_kind", "location_text", "structural_metadata"))
                uid = _text(unit["unit_id"], "unit ID", maximum=200)
                if uid in unitids:
                    raise ValueError("Duplicate candidate unit ID")
                unitids.add(uid)
                if (unit["translation_status"] != "pending" or unit["review_status"] != "candidate"
                        or unit["human_approved"] is not False):
                    raise ValueError("Candidate may not claim review or human approval")
                if _hash(unit["text_sha256"]) != sha(_text(unit["text"], empty=True)):
                    raise ValueError("Candidate text hash mismatch")
                source.location(unit["location"])
                key = _location_key(unit["location"])
                if key not in scopes:
                    # A ZIP member scope can explicitly contain its inner units.
                    parent = {k: v for k, v in unit["location"].items() if k not in ("inner_location", "label")}
                    if row["format"] != "zip" or _location_key(parent) not in scopes:
                        raise ValueError("Candidate unit outside requested scope")
                    key = _location_key(parent)
                covered.add(key)
                if ("method" in unit) != ("process" in unit):
                    raise ValueError("Unit method override needs its process record")
                method, process = unit.get("method", doc["method"]), unit.get("process", doc["process"])
                _process(method, process, row["format"])
                if method == "native_xlsx_xml" and row["format"] == "zip" and "inner_location" not in unit["location"]:
                    raise ValueError("Native XLSX extraction must locate an actual inner workbook node")
                if method == "zip_member_listing" and "inner_location" in unit["location"]:
                    raise ValueError("ZIP listing is not inner member text extraction")
                _strings(unit.get("issues", []))
                if "structural_metadata" in unit:
                    _metadata(unit["structural_metadata"])
                for key in ("unit_kind", "location_text"):
                    if key in unit:
                        _text(unit[key], key, maximum=1000)
                if "image_sha256" in unit:
                    _hash(unit["image_sha256"])
                if "translation" in unit:
                    tr = _object(unit["translation"], ("state", "text", "sha256", "review_status"))
                    if tr["review_status"] != "pending" or tr["state"] not in ("provided_candidate", "not_provided"):
                        raise ValueError("Candidate translation review may not be promoted")
                    if tr["state"] == "provided_candidate":
                        if _hash(tr["sha256"]) != sha(_text(tr["text"], empty=True)):
                            raise ValueError("Translation hash mismatch")
                    elif (tr["text"], tr["sha256"]) not in ((None, None), ("", sha(""))):
                        raise ValueError("Translation availability contradicts text")
                if method.startswith("raw_ocr"):
                    if _hash(unit.get("raw_text_sha256")) != sha(_text(unit.get("raw_text"), empty=True)):
                        raise ValueError("Raw OCR text/hash required")
                    if method == "raw_ocr" and unit["text"] != unit["raw_text"]:
                        raise ValueError("Uncorrected OCR cannot silently change raw text")
                    if method == "raw_ocr_visual_corrected":
                        corrections = unit.get("corrections")
                        if not isinstance(corrections, list) or len(corrections) != 1:
                            raise ValueError("Explicit raw-to-final correction record required")
                        change = _object(corrections[0], ("before_text_sha256", "after_text_sha256", "reason"))
                        if change["before_text_sha256"] != unit["raw_text_sha256"] or change["after_text_sha256"] != unit["text_sha256"]:
                            raise ValueError("OCR correction text binding mismatch")
                        _text(change["reason"], "correction reason")
                elif any(k in unit for k in ("raw_text", "raw_text_sha256", "corrections")):
                    raise ValueError("Non-OCR candidate cannot claim raw OCR or OCR correction")
            coverage = _object(doc["coverage"], ("requested", "extracted", "unextracted", "limitations"))
            expected = (len(scopes), len(covered), len(scopes - covered))
            if any(type(coverage[k]) is not int or coverage[k] != n for k, n in zip(("requested", "extracted", "unextracted"), expected)):
                raise ValueError("Candidate scope coverage count mismatch")
            _strings(coverage["limitations"])
            if not coverage["limitations"]:
                raise ValueError("Candidate extraction limitations must remain visible")
            files.append((fid, row["sha256"]))
        finally:
            source.close()
    # Manifest includes every exact text, translation, location, method and
    # declaration. Revalidation also checks actual original-source bytes.
    if (data["catalog_sha256"] != library.fingerprint or data["catalog_text_sha256"] != library.text_fingerprint):
        raise ValueError("Original catalog changed during candidate validation")
    result = {"data": data, "manifest_sha256": sha(raw), "files": sorted(files)}
    result["fingerprint"] = sha(json.dumps({"manifest": result["manifest_sha256"], "catalog": library.fingerprint,
                                           "root": source_root_sha256(library), "files": result["files"]}, sort_keys=True))
    return result


def build_candidate_index(library, destination, bundle_path):
    checked = validate_bundle(library, bundle_path)
    destination = Path(destination).resolve()
    # A candidate view never modifies the authority's catalog, files, sidecars
    # or any database kept inside it. Existing candidate outputs are not replaced.
    if destination.is_relative_to(library.root) or destination.exists():
        raise ValueError("Candidate index needs a new output outside original library")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=destination.name + ".", suffix=".building.sqlite", dir=destination.parent, delete=False) as f:
        temporary = Path(f.name)
    counts = candidate_coverage(checked["data"])
    try:
        with closing(sqlite3.connect(temporary)) as db, db:
            db.executescript("CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);"
                             "CREATE TABLE candidate_documents(file_id TEXT PRIMARY KEY,document_json TEXT);"
                             "CREATE TABLE candidates(unit_id TEXT PRIMARY KEY,file_id TEXT,text TEXT,normalized TEXT,candidate_translation TEXT,translation_normalized TEXT,unit_json TEXT);")
            from .fulltext import fold
            for doc in checked["data"]["documents"]:
                db.execute("INSERT INTO candidate_documents VALUES(?,?)", (doc["file_id"], json.dumps({k: v for k, v in doc.items() if k != "units"}, ensure_ascii=False)))
                for unit in doc["units"]:
                    translated = _translation_text(unit)
                    db.execute("INSERT INTO candidates VALUES(?,?,?,?,?,?,?)", (unit["unit_id"], doc["file_id"], unit["text"], fold(unit["text"]), translated, fold(translated), json.dumps(unit, ensure_ascii=False)))
            db.executemany("INSERT INTO meta VALUES(?,?)", [("index_kind", SCHEMA), ("candidate_fingerprint", checked["fingerprint"]),
                            ("manifest_sha256", checked["manifest_sha256"]), ("coverage", json.dumps(counts))])
        # Windows rename and POSIX hard-link publication both refuse an existing
        # destination; never check-then-replace another user's output.
        import os
        if os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return {"status": "candidate_index_created", "scope": "explicit_candidate_extracted_text", "coverage": counts,
            "manifest_sha256": checked["manifest_sha256"], "candidate_fingerprint": checked["fingerprint"], "note": NOTE}


def _search_candidate_pages_checked(library, database, query, bundle_path, *, limit=20, offset=0):
    from .fulltext import fold, _excerpt_start
    try:
        checked = validate_bundle(library, bundle_path)
    except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile, ET.ParseError):
        return {"status": "stale_index", "scope": "explicit_candidate_extracted_text", "items": [], "note": "候选包或原目录/原件已变化、损坏或不能校验；重核后生成新候选视图。"}
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        # All metadata, content verification and returned rows use one read
        # snapshot; a concurrent writer cannot swap text after its digest check.
        db.execute("BEGIN")
        meta = dict(db.execute("SELECT key,value FROM meta"))
        try:
            content_matches = _database_index_digest(db) == _manifest_index_digest(checked["data"])
        except (sqlite3.DatabaseError, ValueError, TypeError):
            content_matches = False
        if (meta.get("index_kind") != SCHEMA or meta.get("candidate_fingerprint") != checked["fingerprint"]
                or meta.get("manifest_sha256") != checked["manifest_sha256"]
                or json.loads(meta.get("coverage", "null"), object_pairs_hook=_unique_json) != candidate_coverage(checked["data"])
                or not content_matches):
            return {"status": "stale_index", "scope": "explicit_candidate_extracted_text", "items": [], "note": "索引与显式候选包绑定不一致。"}
        tokens = [fold(t) for t in query.split() if fold(t)]
        original_where = " AND ".join("instr(normalized,?)>0" for _ in tokens)
        translation_where = " AND ".join("instr(translation_normalized,?)>0" for _ in tokens)
        # One candidate row per unit. A match in both languages never doubles
        # evidence/navigation counts; query terms must all occur in one branch.
        where = "(" + original_where + ") OR (" + translation_where + ")"
        search_tokens = tokens + tokens
        total = db.execute("SELECT count(*) FROM candidates WHERE " + where, search_tokens).fetchone()[0]
        rows = db.execute("SELECT candidates.file_id,text,candidate_translation,unit_json,document_json FROM candidates JOIN candidate_documents d ON d.file_id=candidates.file_id WHERE " + where + " ORDER BY candidates.file_id,unit_id LIMIT ? OFFSET ?", [*search_tokens, limit, offset]).fetchall()
        items = []
        for fid, text, translated, unit_json, doc_json in rows:
            unit, doc = json.loads(unit_json), json.loads(doc_json)
            row = library.public_record(library.by_id[fid])
            start = _excerpt_start(text, query)
            translated_start = _excerpt_start(translated, query) if translated else 0
            original_match = all(t in fold(text) for t in tokens)
            translation_match = bool(translated) and all(t in fold(translated) for t in tokens)
            matched_kind = "original_and_candidate_translation" if original_match and translation_match else "original" if original_match else "candidate_translation"
            loc = unit["location"]
            page = loc["page"] if loc["kind"] == "physical_pdf_page" else None
            items.append({"file_id": fid, "unit_id": unit["unit_id"], "title": row["title"], "pdf_page": page,
                          "location": loc, "source_sha256": doc["source_sha256"], "text_sha256": unit["text_sha256"],
                          "extraction_method": unit.get("method", doc["method"]), "process": unit.get("process", doc["process"]),
                          "excerpt": text[start:start + 650], "excerpt_truncated": start > 0 or start + 650 < len(text),
                          "original_excerpt": text[start:start + 650], "original_excerpt_truncated": start > 0 or start + 650 < len(text),
                          "candidate_translation_excerpt": translated[translated_start:translated_start + 650] if translated else None,
                          "candidate_translation_excerpt_truncated": translated_start > 0 or translated_start + 650 < len(translated),
                          "matched_text_kind": matched_kind,
                          "candidate_text_status": "candidate", "document_state": "metadata_only" if unit.get("method", doc["method"]) == "zip_member_listing" else "extracted_text_snippet",
                          "text_source_relation": "caller_declared_not_literal_verified",
                          "translation_status": "pending", "translation": unit.get("translation", {"state": "not_provided", "text": None, "sha256": None, "review_status": "pending"}),
                          "project_applicability_verified": False, "human_approved": False,
                          "unit_provenance": {k: v for k, v in unit.items() if k not in ("text", "translation")},
                          "source_url": row["source_url"], "acquisition_state": row.get("acquisition_state", "未登记"),
                          "file_status": row["file_status"], "file_version": row["file_version"], "coverage": doc["coverage"],
                          "issues": doc.get("issues", []) + unit.get("issues", []),
                          "download_href": row["download_href"] + (f"#page={page}" if page else "")})
    return {"status": "success" if total else "not_found", "scope": "explicit_candidate_extracted_text", "query": query,
            "total_hits": total, "offset": offset, "limit": limit, "has_more": offset + limit < total,
            "coverage": candidate_coverage(checked["data"]), "manifest_sha256": checked["manifest_sha256"],
            "candidate_fingerprint": checked["fingerprint"], "items": items, "note": NOTE}


def search_candidate_pages(library, database, query, bundle_path, *, limit=20, offset=0):
    try:
        return _search_candidate_pages_checked(library, database, query, bundle_path, limit=limit, offset=offset)
    except (sqlite3.DatabaseError, ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile, ET.ParseError):
        return {"status": "stale_index", "scope": "explicit_candidate_extracted_text", "items": [],
                "note": "候选索引/包已损坏或与已核原件不一致；拒绝发布候选片段。"}
