"""
sources/ich_m13a.py
数据源：ICH M13A 通用指南（不进行品种豁免判定）

v2.3 变化：PDF 解析改为调用 parser/pdf_parser.py（统一三级解析）

PDF 解析策略（优先级顺序）：
  1. MinerU（推荐，已安装时）
  2. pdfplumber（备选）
  3. 正则二进制提取（兜底，始终可用）
"""

import os
import hashlib
import json
import tempfile
import httpx
import logging
from pathlib import Path
import config as app_config

from .base import BaseDataSource, ICHM13ADataSourceResult
from parser import pdf_parser
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG

logger = logging.getLogger(__name__)

try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


ICH_M13A_URLS = [
    "https://www.fda.gov/media/175305/download",  # FDA hosted（美国）
    "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf",  # ICH Step4 Final（2024-07-23）
]

# ICH M13A PDF 是品种无关的通用文档，全量缓存，不按药名分目录
CACHE_FILE = Path(__file__).parent.parent / "cache" / "ich_m13a.pdf"


def _controlled_pdf_copy(pdf_path: Path, expected_sha256=None):
    """Copy only this adapter's acquired bytes to the operator-owned cache."""
    from runtime_source_documents import _cache_root, _no_links, _read_pdf, MAX_DOCUMENT_BYTES
    source = Path(os.path.abspath(pdf_path))
    body = _read_pdf(source.parent, source.name, MAX_DOCUMENT_BYTES)
    digest = hashlib.sha256(body).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError("acquired_pdf_changed_before_binding")
    root = Path(os.path.abspath(app_config.CACHE_DIR))
    for parent in [*reversed(root.parents), root]:
        if parent.exists():
            _no_links(parent)
    root.mkdir(parents=True, exist_ok=True)
    root = _cache_root(root)
    directory = root / "pdf-source-contracts"
    if directory.exists():
        _no_links(directory)
    directory.mkdir(exist_ok=True)
    _no_links(directory)
    target = directory / (digest + ".pdf")
    temporary = None
    try:
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".copy-", suffix=".pdf", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(body)
            _no_links(directory)
            if not target.exists():
                os.replace(temporary, target)
                temporary = None
        relative = target.relative_to(root).as_posix()
        if hashlib.sha256(_read_pdf(root, relative, MAX_DOCUMENT_BYTES)).hexdigest() != digest:
            raise ValueError("controlled_pdf_copy_drift")
        if hashlib.sha256(_read_pdf(source.parent, source.name, MAX_DOCUMENT_BYTES)).hexdigest() != digest:
            raise ValueError("acquired_pdf_changed_during_binding")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target, digest


def _pdf_extraction_contract(parsed, pdf_path: Path, expected_sha256=None) -> dict:
    """Consume the structured parser contract; retain its full result locally.

    Only the adapter's already downloaded cache copy is used here. The report
    receives one text view and technical metadata, not repeated page/attempt
    prose. The content-addressed sidecar is an acquisition artifact, not a
    reviewed library record or an independently executed worker result.
    """
    if not isinstance(parsed, dict):
        parsed = {"schema_version": "matrix-pdf-extraction/v1", "text": parsed if isinstance(parsed, str) else "",
                  "tables": [], "metadata": {"method": "legacy_string"}, "coverage": {}, "partial": True,
                  "success": False, "errors": [{"type": "LegacyUnverifiedExtraction",
                      "message": "Legacy parser result has no page/table/image coverage"}]}
    text = parsed.get("text") if isinstance(parsed.get("text"), str) else ""
    coverage = parsed.get("coverage") if isinstance(parsed.get("coverage"), dict) else {}
    errors = parsed.get("errors") if isinstance(parsed.get("errors"), list) else [{"type": "InvalidErrorMetadata"}]
    partial = bool(parsed.get("partial") is not False or parsed.get("success") is not True or errors or
                   coverage.get("native_content_complete") is not True)
    observed = coverage.get("pages_observed")
    status = "partial" if text or type(observed) is int and observed > 0 else "parse_failed"
    if text and not partial:
        status = "parsed"
    result = {"pdf_path": "", "pdf_text": text, "pdf_parsed": bool(text), "pdf_parse_status": status,
              "pdf_download_status": "acquired", "partial": partial or status == "parse_failed",
              "pdf_parse_metadata": parsed.get("metadata", {}), "pdf_parse_coverage": coverage,
              "pdf_parse_errors": errors, "professional_review_state": "pending", "medical_approval": False}
    try:
        source, source_sha = _controlled_pdf_copy(pdf_path, expected_sha256)
        result["pdf_path"] = str(source)
        result["pdf_original_download_path"] = str(pdf_path)
        body = json.dumps({"schema_version": "matrix-pdf-extraction-file/v1", "source_pdf_sha256": source_sha,
                           "result": parsed}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        digest = hashlib.sha256(body).hexdigest()
        artifact = source.parent / ("pdf-extraction-" + digest + ".json")
        if artifact.is_symlink():
            raise ValueError("unsafe_extraction_artifact")
        if not artifact.exists():
            with artifact.open("xb") as stream:
                stream.write(body)
        with artifact.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("extraction_artifact_drift")
        result["extraction_artifact"] = {"schema_version": "matrix-pdf-extraction-artifact/v1",
            "path": str(artifact), "bytes": len(body), "sha256": digest, "source_pdf_sha256": source_sha,
            "media_type": "application/json"}
    except (OSError, ValueError, TypeError) as error:
        result.update(partial=True, pdf_parse_status="partial" if text else "parse_failed",
                      extraction_artifact_error={"status": "trace_unavailable", "error_type": type(error).__name__})
    return result


def _guideline_pdf_result(drug_name, parsed, source_url, pdf_path, expected_sha256=None):
    contract = _pdf_extraction_contract(parsed, pdf_path, expected_sha256)
    text = contract["pdf_text"]
    result = {"status": ("partial" if contract["partial"] else "success") if text else "error",
              "drug_name": drug_name, "source": "ICH M13A", "source_url": source_url,
              "pdf_path": str(pdf_path) if pdf_path else "", "extracted_length": len(text),
              **_is_low_risk_by_content(text, drug_name), **contract}
    if len(text) < 100:
        result["status"] = "error"
        result["error_message"] = ("ICH M13A PDF取得的原生正文较少（" + str(len(text)) +
                                   "字符）；须核对覆盖记录，不据此认定扫描版或无适用资料")
    return result


# ============================================================
# Legacy keyword exports, retained for API compatibility only. Never evidence
# of a queried product's BCS class or eligibility for a biowaiver.
# ============================================================

BCS_CLASS_I_KEYWORDS = [
    "metoprolol", "propranolol", "verapamil", "diltiazem",
    "chloroquine", "quinidine", "prednisone", "dipyridamole",
]

BCS_CLASS_III_KEYWORDS = [
    " cimetidine", "ranitidine", "amiloride", "acarbose",
    "levofloxacin", "atenolol",
]

LOW_RISK_POSITIVE_KEYWORDS = [
    "low risk", "biowaiver", "bcS class i", "bcS class iii",
    "highly soluble", "highly permeable",
    "rapidly dissolving", "reference list",
]

LOW_RISK_NEGATIVE_KEYWORDS = [
    "narrow therapeutic index", "nti",
    "BCS class II", "bcS class ii",
    "food effect", "food interaction",
    "not eligible", "not suitable", "not recommended",
]


def _is_low_risk_by_content(text: str, drug_name: str) -> dict:
    """Record guideline mentions without inferring product-specific eligibility."""
    text_lower = text.lower()
    drug_lower = drug_name.lower().strip()
    idx = text_lower.find(drug_lower) if drug_lower else -1
    return {
        "is_low_risk": None,
        "is_bcs_1_or_3": None,
        "bcs_class": "unknown",
        "confidence": "none",
        "assessment_status": "requires_product_evidence",
        "drug_mentioned": idx >= 0,
        "note": (
            "ICH M13A 通用指南的药名或关键词检索不能判定本品的 BCS 分类、"
            "低风险状态或 BE 豁免资格；药名未出现也不构成不适用证据。"
            "需结合品种、剂型、给药途径、溶解性/渗透性/溶出等适用证据，"
            "以及申报地区现行采用版本进行专业审阅。"
        ),
        "context": text[max(0, idx - 150):idx + 300] if idx >= 0 else "",
    }


async def check_low_risk(drug_name: str) -> dict:
    """
    获取 ICH M13A 指南；品种适用性保留为待证据审阅。
    v2.3：PDF 解析委托给 pdf_parser.parse_pdf_bytes()（三级解析）
    """
    if not drug_name or not drug_name.strip():
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "ICH M13A",
            "error_message": "药品名称不能为空",
            "is_low_risk": None,
            "confidence": "none",
        }

    if CACHE_FILE.exists():
        try:
            pdf_bytes = CACHE_FILE.read_bytes()
            if len(pdf_bytes) > 1000:
                parsed = pdf_parser.parse_pdf_bytes(pdf_bytes)
                cache_result = _guideline_pdf_result(drug_name, parsed, str(CACHE_FILE), CACHE_FILE,
                                                     hashlib.sha256(pdf_bytes).hexdigest())
                from .force_persist import force_persist as _fp_ich_cache
                _fp_ich_cache("ich_m13a", drug_name, cache_result)
                return cache_result
        except Exception as e:
            logger.warning(f"[ICH M13A] 缓存PDF解析失败: {type(e).__name__}: {e}")

    # Step 1：下载 PDF
    pdf_bytes = None
    used_url = ""
    last_error = ""

    for url in ICH_M13A_URLS:
        try:
            async def _fetch_pdf(_url=url):
                if HTTP_POOL_AVAILABLE:
                    client = await get_http_client()
                else:
                    client = httpx.AsyncClient(
                        timeout=STANDARD_RETRY_CONFIG.timeout,
                        follow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0"},
                    )

                try:
                    resp = await client.get(_url)
                    if resp.status_code == 200 and len(resp.content) > 1000:
                        return resp.content
                    raise httpx.HTTPStatusError(
                        f"Invalid response (status={resp.status_code}, size={len(resp.content)})",
                        request=httpx.Request("GET", _url),
                        response=resp,
                    )
                finally:
                    if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                        await client.aclose()

            pdf_bytes = await retry_http_request(
                _fetch_pdf,
                max_retries=STANDARD_RETRY_CONFIG.max_retries,
                retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
            )
            used_url = url
            break
        except Exception as e:
            last_error = str(e)
            continue

    if not pdf_bytes:
        dl_fail = {
            "status": "error",
            "drug_name": drug_name,
            "source": "ICH M13A",
            "error_message": f"ICH M13A PDF 下载失败: {last_error}",
            "is_low_risk": None,
            "confidence": "none",
            "source_url": "",
            "pdf_path": "",
            "pdf_download_status": "not_acquired",
            "pdf_parse_status": "not_attempted",
            "partial": True,
            "professional_review_state": "pending",
            "note": (
                f"ICH M13A PDF 无法下载（{last_error}），"
                "请人工查阅：\n"
                "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf"
            ),
        }
        from .force_persist import force_persist as _fp_ich_dl
        _fp_ich_dl("ich_m13a", drug_name, dl_fail)
        return dl_fail

    # Step 2：保存到缓存
    saved_cache = None
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_bytes(pdf_bytes)
        if hashlib.sha256(CACHE_FILE.read_bytes()).digest() != hashlib.sha256(pdf_bytes).digest():
            raise ValueError("cache_bytes_drift")
        saved_cache = CACHE_FILE
    except Exception as e:
        logger.warning(f"[ICH M13A] PDF缓存保存失败: {type(e).__name__}: {e}")

    # Step 3：三级解析（委托 pdf_parser）
    parsed = pdf_parser.parse_pdf_bytes(pdf_bytes)
    # Preserve the actual structured extraction and measured text length. A
    # successful native read still does not assess product eligibility.
    success_result = _guideline_pdf_result(drug_name, parsed, used_url, saved_cache,
                                          hashlib.sha256(pdf_bytes).hexdigest())
    if saved_cache is None:
        success_result.update(pdf_path="", pdf_download_status="acquired_in_memory", pdf_cache_status="unavailable",
                              partial=True, status="partial" if success_result["pdf_text"] else "error")
    from .force_persist import force_persist as _fp_ich_ok
    _fp_ich_ok("ich_m13a", drug_name, success_result)
    return success_result


class ICHM13ASource(BaseDataSource):
    def get_source_name(self) -> str:
        return "ICH M13A"

    async def _do_query(self, drug_name: str) -> ICHM13ADataSourceResult:
        return await check_low_risk(drug_name)


_source = ICHM13ASource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str):
    return await _source.query(drug_name)
