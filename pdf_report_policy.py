"""Fail-closed, metadata-only report mode for consumed PDF evidence.

This is a mechanical extraction gate, not a new scientific quality gate.  It
does not read files, trust a model's assertion, promote review status, or change
the controlled-evidence compiler.  Library catalog entries are not PDF input.
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit


POLICY_VERSION = "matrix-pdf-report-policy/v1"
_COVERAGE_KEYS = ("pdf_parse_coverage", "pdf_coverage", "extraction_coverage", "coverage")
_PATH_KEYS = ("pdf_path", "if_pdf_path", "smpc_pdf_path", "psg_pdf_path", "psg_pdf_paths", "smpc_pdf_paths")


def _is_pdf_record(record):
    if any(isinstance(record.get(key), str) and record[key].lower().strip().split(";", 1)[0] in
           {"pdf", "application/pdf"} for key in ("type", "file_type", "mime_type")):
        return True
    if record.get("schema_version") in {"matrix-pdf-extraction-artifact/v1", "matrix-pdf-diagnostics/v1", "matrix-pdf-environment/v1"}:
        return False
    if str(record.get("schema_version", "")).startswith("matrix-pdf-"):
        return True
    if any(record.get(key) for key in _PATH_KEYS):
        return True
    if record.get("pdf_parse_status") or record.get("pdf_download_status"):
        return True
    if any(record.get(key) is True for key in ("pdf_parsed", "smpc_pdf_parsed")):
        return True
    if record.get("if_text") or record.get("if_pdf_tables"):
        return True
    # Also cover legacy extracted-text objects whose PDF identity is only the
    # adjacent file/URL field.  A catalog URL alone still is not consumed text.
    if any(record.get(key) for key in ("text", "full_text", "raw_text", "pdf_text", "native_text", "content", "extracted_text", "markdown")):
        for key in ("path", "file_path", "url", "source_url", "pdf_url"):
            value = record.get(key)
            if isinstance(value, str) and value.lower().split("?", 1)[0].split("#", 1)[0].endswith(".pdf"):
                return True
    for key in _COVERAGE_KEYS:
        coverage = record.get(key)
        if isinstance(coverage, dict) and str(coverage.get("schema_version", "")).startswith("matrix-pdf-"):
            return True
    metadata = record.get("metadata")
    if not isinstance(metadata, dict) or not isinstance(metadata.get("method"), str):
        return False
    method = metadata["method"].lower().strip()
    known_pdf = method in {"pdfplumber", "pymupdf", "fitz", "mineru", "pypdf", "regex_binary"}
    failed_pdf = method == "none" and record.get("doc_type") in {"if", "smpc", "psg", "ich_m13a"}
    return (known_pdf or failed_pdf) and any(key in record for key in ("text", "tables", "pages", "partial", "errors"))


def _coverage(record):
    # Keep contradictory declarations: a good coverage object cannot erase a
    # bad one supplied alongside it, nor can parsed data erase raw failures.
    found = [record[key] for key in _COVERAGE_KEYS if isinstance(record.get(key), dict)
             and (key != "coverage" or any(field in record[key] for field in
                  ("native_content_complete", "text_complete", "tables_complete", "images_reviewed", "pages_observed")))]
    if str(record.get("schema_version", "")).startswith("matrix-pdf-extraction-coverage/"):
        found.append(record)
    return found


def _reasons(record):
    reasons = []
    status = record.get("pdf_parse_status")
    if status and (not isinstance(status, str) or status not in {"parsed", "complete", "success"}):
        reasons.append("PDF解析未完成或失败")
    download = record.get("pdf_download_status")
    if download and (not isinstance(download, str) or download not in {"acquired", "downloaded", "success"}):
        reasons.append("PDF原件获取未完成")
    if any(record.get(key) is False for key in ("pdf_parsed", "smpc_pdf_parsed")):
        reasons.append("PDF未取得可靠解析结果")
    if record.get("partial") is True:
        reasons.append("PDF标记为部分解析")
    if record.get("pdf_parse_errors") or record.get("errors") or record.get("error"):
        reasons.append("PDF解析保留错误记录")
    coverages = _coverage(record)
    if not coverages:
        reasons.append("缺少逐页文本、表格及图像覆盖记录")
    for coverage in coverages:
        total, observed = coverage.get("pages_total"), coverage.get("pages_observed")
        if (type(total) is not int or type(observed) is not int or total <= 0 or total != observed):
            reasons.append("PDF总页数与已覆盖页数未核齐")
        if coverage.get("text_complete") is not True and coverage.get("text_status") != "complete":
            reasons.append("PDF文本覆盖不完整或未确认")
        if coverage.get("tables_complete") is not True and coverage.get("table_status") != "complete":
            reasons.append("PDF表格覆盖不完整或未确认")
        if coverage.get("images_reviewed") is not True and coverage.get("image_review_status") != "reviewed":
            reasons.append("PDF图像内容尚未识别或未确认")
        if coverage.get("native_content_complete") is not True:
            reasons.append("PDF原生内容覆盖未完成")
        for key in ("empty_text_pages", "failed_text_pages", "image_unreviewed_pages", "table_failure_pages", "failed_strategies"):
            if coverage.get(key):
                reasons.append("PDF覆盖仍有空提取、失败策略或未核对图像")
    # If individual pages are available, they remain an independent veto over
    # an aggregate flag.  A missing page is not manufactured from its summary.
    pages = record.get("pdf_parse_pages", record.get("pages"))
    if pages is None and coverages:
        pages = coverages[0].get("pages")
    if isinstance(pages, list):
        total = coverages[0].get("pages_total") if coverages else None
        page_numbers = [page.get("page") for page in pages if isinstance(page, dict)]
        if type(total) is int and (len(pages) != total or not all(type(number) is int for number in page_numbers)
                                   or set(page_numbers) != set(range(1, total + 1))):
            reasons.append("逐页记录存在缺页、重复或未记录页号")
        for page in pages:
            page_coverage = page.get("coverage", page) if isinstance(page, dict) else {}
            if not isinstance(page_coverage, dict):
                page_coverage = {}
            if (not isinstance(page, dict) or page.get("partial") or page.get("errors") or
                    page_coverage.get("text_status") != "extracted" or
                    page_coverage.get("table_status") != "extracted" or
                    page_coverage.get("image_status") != "none_detected"):
                reasons.append("逐页记录仍有文本、表格或图像缺口")
                break
    # A scalar "complete/reviewed" declaration from a source/parsed copy is
    # not an authenticated, source-bound professional review.  Complete native
    # extraction remains a candidate.  Only the existing controlled-evidence
    # bridge may render independently bound evidence through its original gate.
    reasons.append("普通PDF提取尚未进入受控来源绑定的专业复核路径")
    return list(dict.fromkeys(reasons))


def _coverage_metadata(coverage):
    """Project technical metadata only; never copy page text into the policy.

    Full source/attempt/page contents remain in the original raw/audit payload.
    A caller's extra coverage keys are not an authenticated review record.
    """
    scalar_keys = {"schema_version", "pages_total", "pages_observed", "text_pages", "empty_text_pages",
                   "failed_text_pages", "image_unreviewed_pages", "table_failure_pages", "text_complete",
                   "tables_complete", "images_reviewed", "native_content_complete", "document_content_complete", "detected_table_fragments",
                   "text_status", "table_status", "image_review_status", "ocr_status", "ocr_performed"}
    projected = {key: value for key, value in coverage.items() if key in scalar_keys and
                 (value is None or type(value) in (bool, int, float) or isinstance(value, str) and len(value) <= 200)}
    page_keys = {"page", "partial", "text_status", "table_status", "image_status", "image_count"}
    pages = coverage.get("pages")
    if isinstance(pages, list):
        projected["pages"] = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            state = page.get("coverage", page)
            if not isinstance(state, dict):
                state = {}
            row = {key: value for key, value in {**state, "page": page.get("page"),
                    "partial": page.get("partial", state.get("partial"))}.items()
                   if key in page_keys and (value is None or type(value) in (bool, int, float) or
                                           isinstance(value, str) and len(value) <= 100)}
            projected["pages"].append(row)
    if isinstance(coverage.get("failed_strategies"), list):
        projected["failed_strategies"] = [
            {key: value for key, value in entry.items() if key in {"method", "page", "strategy", "type"} and
             (type(value) is int or isinstance(value, str) and len(value) <= 100)}
            for entry in coverage["failed_strategies"] if isinstance(entry, dict)]
    if isinstance(coverage.get("attempted_methods"), list):
        projected["attempted_methods"] = [value for value in coverage["attempted_methods"]
                                          if isinstance(value, str) and len(value) <= 100]
    return projected


def _metadata(record, path):
    identity = next((record[key] for key in ("product_name", "brand_name", "generic_name", "name", "title")
                     if isinstance(record.get(key), (str, int, float))), "未提供产品/文档名称")
    value = {"input_location": path, "identity_candidate": identity,
             "pdf_download_status": record.get("pdf_download_status", "未记录"),
             "pdf_parse_status": record.get("pdf_parse_status", "未记录"),
             "coverage": [_coverage_metadata(value) for value in _coverage(record)], "limitations": _reasons(record),
             "review_status": "pending", "medical_approval": False}
    # These are source locators only.  Never dereference an arbitrary local
    # filename, HTTP URL, JSON marker, or text supplied by an input record.
    for key in (*_PATH_KEYS, "pdf_url", "if_pdf_url", "source_url", "url", "path"):
        if record.get(key):
            value[key] = record[key]
    return value


def assess_pdf_report_policy(raw_data, parsed_data=None):
    """Return a stable metadata policy; source and parsed inputs remain intact."""
    documents = []

    def visit(value, path):
        if isinstance(value, dict):
            is_document = _is_pdf_record(value)
            if is_document:
                documents.append(_metadata(value, path))
            for key, child in value.items():
                if key == "reference_library":
                    continue
                if is_document and key in {*_COVERAGE_KEYS, "pages", "pdf_parse_pages", "attempts",
                                            "pdf_parse_attempts", "process_isolation", "pdf_process_isolation",
                                            "extraction_artifact", "pdf_extraction_artifact"}:
                    # These are the current document's technical views. Keep
                    # independent products/documents elsewhere in the tree.
                    continue
                if isinstance(child, (dict, list)):
                    visit(child, path + "." + str(key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, path + "[" + str(index) + "]")

    visit(raw_data, "raw_data")
    visit(parsed_data, "parsed_data")
    restricted = any(document["limitations"] for document in documents)
    return {"policy_version": POLICY_VERSION, "restricted": restricted,
            "mode": "pdf_candidate_inventory" if restricted else "ordinary_candidate_report",
            "documents": documents, "review_status": "pending", "medical_approval": False,
            "llm_report_allowed": not restricted,
            "reason": ("PDF覆盖未完成；仅提供原件/候选清单与人工核对路径" if restricted else
                       "未发现消费PDF的提取缺口；不代表医学、翻译、现行性或人工批准")}


def _cell(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str) if isinstance(value, (dict, list)) else str(value)
    return text.replace("\\", "／").replace("|", "／").replace("\n", " ").replace("\r", " ").replace("<", "&lt;").replace(">", "&gt;").replace("`", "＇")


def render_pdf_restricted_report(drug_name, policy):
    """A deterministic inventory, never free-form medical report prose."""
    lines = ["# PDF资料原件与候选清单（受限模式）", "", "检索输入：`" + _cell(drug_name) + "`。", "",
             "PDF提取存在失败、部分覆盖或覆盖未确认。本次停止普通模型/临床报告生成；不输出由模板推定的PK、BE、疗效、安全性或用药建议。", "",
             "候选身份及专业审阅状态均为 pending；技术获取记录不构成医学支持或人工批准。原文、已取得表格、错误及原件仍按原始范围保留在同次资料包；这里仅列定位，不宣称已阅读全文。", "",
             "## 已消费PDF候选与缺口", "", "| 输入位置 | 名称候选 | 原件获取 / 解析状态 | 待核对范围 |", "|---|---|---|---|"]
    for document in policy["documents"]:
        lines.append("| " + " | ".join(_cell(value) for value in
                     (document["input_location"], document["identity_candidate"],
                      str(document["pdf_download_status"]) + " / " + str(document["pdf_parse_status"]),
                      "；".join(document["limitations"]) or "已记录原生提取覆盖；仍待专业核对")) + " |")
    lines += ["", "## 已记录的机械提取覆盖", ""]
    for document in policy["documents"]:
        coverages = document.get("coverage", [])
        if not coverages:
            lines.append("- `" + _cell(document["input_location"]) + "`：未取得逐页覆盖记录，页数、文本和图像范围均待核对。")
        for coverage in coverages:
            def number(key):
                value = coverage.get(key)
                return str(value) if type(value) is int and value >= 0 else "未记录"
            lines.append("- `" + _cell(document["input_location"]) + "`：总页数 " + number("pages_total")
                         + "；已观察 " + number("pages_observed") + "；有原生文本 " + number("text_pages")
                         + "；空文本 " + number("empty_text_pages") + "；文本失败 " + number("failed_text_pages")
                         + "；含未核对图像 " + number("image_unreviewed_pages") + " 页；检测表格片段 "
                         + number("detected_table_fragments") + "；表格失败或降级 " + number("table_failure_pages") + " 页。")
    lines += ["", "以上仅记录本次技术观察，不表示物理页面、全部表图内容、OCR、翻译或医学语义已经完整核对。", ""]
    lines += ["", "## 原件定位与人工核对路径", "",
              "1. 从本次资料包的 source_documents/、source_extractions/ 及 runtime_source_documents.json 核对实际取得的PDF、完整提取JSON附件、文件哈希与来源；旧入口未附包时按其源文件清单人工定位，不能把路径存在当成已经读取。", 
              "2. 按原件页码逐页核对文本、全部表格及脚注、图片/扫描页和公式；失败页、空白提取页、未识别图像及未取得附件分别登记，不以其他产品或解析副本补成已完成。", 
              "3. 将所选原句、完整中译、产品/盐型/研究条件、页码和不利观察绑定到证据台账；医学语义、适用性与独立专业复核仍待执行。", 
              "4. 完成逐页核对及所选证据的专业复核后，通过已有受控证据质量门编制报告草稿；普通PDF提取或更改覆盖状态不能代替该路径，也不能解锁未经支持的模型完整性断言。", ""]
    for document in policy["documents"]:
        lines.append("- `" + _cell(document["input_location"]) + "`：")
        for key in (*_PATH_KEYS, "pdf_url", "if_pdf_url", "source_url", "url", "path"):
            if key not in document:
                continue
            value = document[key]
            if isinstance(value, str):
                try:
                    parsed = urlsplit(value)
                    if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and not any(ord(c) < 32 for c in value):
                        safe = value.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
                        lines.append("  - " + key + "：[来源定位](" + safe + ")")
                        continue
                except ValueError:
                    pass
            lines.append("  - " + key + "：`" + _cell(value) + "`")
    return "\n".join(lines)
