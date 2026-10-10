"""
sources/fda_drugs.py
数据源：FDA openFDA API（https://api.fda.gov）

🔑 数据获取方式（2026-03-25确认·更新）：
  1. 【Primary】Python httpx 直接调用 openFDA API（推荐，稳定可测试）
  2. 【Fallback】Agent extract_content_from_websites（仅在 httpx 不可用时）

接口契约（base.py）：
  ✅ async def query(drug_name) -> dict
  ✅ def get_source_name() -> str

NDA 优先逻辑（v2.0.1）：
  1. 分离 NDA / ANDA 两组
  2. 有 NDA 时只在 NDA 组选主记录
  3. 无 NDA 时才降级用 ANDA

名称查询边界：
  1. 完整保留盐型、释放特征及复方字符串
  2. 旧drug_map品牌名仅列未执行候选；无出处映射不自动补搜/学习
  3. 原生查询、API返回身份与医学/产品核实状态分别保存
"""

import re
import json
import logging
import time
import hashlib
import httpx
from copy import deepcopy

from .base import BaseDataSource, FDADataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG
from utils.pk_extractor import extract_pk_from_text

try:
    from http_client_pool import get_http_client, get_http_pool
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

import drug_map

from exceptions import (
    PharmaError,
    DataSourceError,
    NetworkError,
    TimeoutError as PharmaTimeoutError,
    handle_exception,
)

_FDA_CACHE: dict[str, tuple[dict, float]] = {}
_FDA_CACHE_TTL = 86400


def _title_case(s: str) -> str:
    if not s or not s.replace(" ", "").isalpha():
        return s
    return s.title()


logger = logging.getLogger(__name__)


def classify_fda_error(exception: Exception) -> dict:
    error_info = {
        "error_type": "unknown",
        "error_code": "",
        "error_message": str(exception),
        "retry_after": 30
    }

    if isinstance(exception, httpx.TimeoutException):
        error_info.update({
            "error_type": "timeout",
            "error_code": "TIMEOUT",
            "error_message": "FDA API 请求超时，请检查网络连接",
            "retry_after": 5
        })
    elif isinstance(exception, httpx.ConnectError):
        error_info.update({
            "error_type": "connection_error",
            "error_code": "CONNECT_ERROR",
            "error_message": "无法连接到 FDA API 服务器，请检查网络设置",
            "retry_after": 10
        })
    elif isinstance(exception, httpx.HTTPStatusError):
        status_code = exception.response.status_code
        error_info["error_code"] = status_code

        if status_code == 429:
            error_info.update({
                "error_type": "rate_limited",
                "error_message": "FDA API 请求频率超限，请稍后重试",
                "retry_after": int(exception.response.headers.get("Retry-After", 60))
            })
        elif 500 <= status_code < 600:
            error_info.update({
                "error_type": "server_error",
                "error_message": f"FDA 服务器返回 {status_code} 错误",
                "retry_after": 30
            })
        elif 400 <= status_code < 500:
            error_info.update({
                "error_type": "client_error",
                "error_message": f"FDA API 请求参数错误 ({status_code})",
                "retry_after": 0
            })
    elif isinstance(exception, (json.JSONDecodeError, ValueError)):
        error_info.update({
            "error_type": "parse_error",
            "error_code": "PARSE_ERROR",
            "error_message": "FDA API 返回数据格式错误",
            "retry_after": 10
        })

    return error_info


async def _fetch_with_retry_async(url: str, params: dict, timeout: httpx.Timeout) -> httpx.Response:
    async def _do_fetch():
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
            resp = await client.get(url, params=params, timeout=timeout)
        else:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(url, params=params)

        # openFDA documents a negative search as a JSON 404. A proxy/block
        # page or an unrelated 404 cannot establish a negative search.
        if not _is_explicit_no_matches(resp):
            resp.raise_for_status()
        return resp

    try:
        return await retry_http_request(
            _do_fetch,
            max_retries=STANDARD_RETRY_CONFIG.max_retries,
            retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
        )
    except httpx.TimeoutException as e:
        raise NetworkError(
            url=url,
            message=f"FDA API超时（重试{STANDARD_RETRY_CONFIG.max_retries}次后仍失败）",
            timeout=30,
            original_error=e,
        )
    except httpx.HTTPStatusError as e:
        raise NetworkError(
            url=url,
            message=f"FDA API HTTP {e.response.status_code}错误",
            original_error=e,
        )
    except (json.JSONDecodeError, ValueError) as e:
        raise DataSourceError(
            source_id="fda_drugs",
            message=f"JSON解析失败: {e}",
            original_error=e,
        )
    except Exception as e:
        raise PharmaError(
            code="FDA_UNKNOWN_ERROR",
            message=f"FDA未知错误: {e}",
            original_error=e,
        )


def _normalize_inn(drug_name: str) -> str:
    """Prepare a literal name, preserving salts, release terms and combinations."""
    return drug_name.strip()


def _fda_native_query_context(name: str, by_brand: bool = False) -> dict:
    field = "brand_name" if by_brand else "generic_name"
    # Names stay within one quoted API phrase; an input is not Lucene syntax.
    literal = _normalize_inn(name).replace("\\", "\\\\").replace('"', '\\"')
    return {
        "endpoint": "https://api.fda.gov/drug/label.json",
        "requested_name": name,
        "search": f'openfda.{field}:"{literal}"',
        "search_field": field,
        "query_scope": "literal_name_candidate",
        "state": "planned",
        "salt_stripped": False,
        "product_identity_verified": False,
        "note": "实际查询完整名称；API命中及名称相似不确认盐型、复方组分或同一产品。",
    }


def _fda_api_identity(label: dict) -> dict:
    """Keep API-returned identity fields, without requested-name defaults."""
    original = label.get("openfda") or {}
    return {field: deepcopy(original.get(field)) for field in (
        "generic_name", "brand_name", "substance_name", "application_number",
        "product_ndc", "route", "manufacturer_name",
    )}


def _is_explicit_no_matches(response: httpx.Response) -> bool:
    if response.status_code != 404:
        return False
    try:
        error = response.json().get("error", {})
    except (ValueError, AttributeError):
        return False
    return (isinstance(error, dict) and error.get("code") == "NOT_FOUND"
            and str(error.get("message", "")).strip().casefold() == "no matches found!")


class FDAResponseShapeError(ValueError):
    """An obtained body that cannot establish a result/zero-result state."""
    def __init__(self, reason: str, response: httpx.Response, raw: object):
        super().__init__(reason)
        self.raw_response = deepcopy(raw)
        self.original_response_text = response.text
        body = response.content if isinstance(response.content, bytes) else None
        self.response_context = {
            "state": "response_unverified", "http_status": response.status_code,
            "final_url": str(response.url),
            "response_sha256": hashlib.sha256(body).hexdigest() if body is not None else None,
            "response_bytes": len(body) if body is not None else None,
            "response_shape_error": reason,
        }


def _read_label_response(response: httpx.Response) -> dict:
    try:
        raw = response.json()
    except ValueError as exc:
        raise FDAResponseShapeError("openFDA label response body is not valid JSON", response, None) from exc
    if not isinstance(raw, dict):
        raise FDAResponseShapeError("openFDA label response is not a JSON object", response, raw)
    if _is_explicit_no_matches(response):
        raw = deepcopy(raw)
        raw["results"] = []
    elif (not isinstance(raw.get("results"), list)
          or any(not isinstance(row, dict) for row in raw["results"])):
        raise FDAResponseShapeError("openFDA label response has no valid result list", response, raw)
    results = raw["results"]
    meta = raw.get("meta", {})
    if not isinstance(meta, dict) or not isinstance(meta.get("results", {}), dict):
        raise FDAResponseShapeError("openFDA result metadata is malformed", response, raw)
    total = meta.get("results", {}).get("total")
    if not results and not _is_explicit_no_matches(response) and total != 0:
        raise FDAResponseShapeError("openFDA empty results have no consistent explicit zero Count", response, raw)
    if total is not None:
        if not isinstance(total, int) or isinstance(total, bool) or total < 0 or total < len(results):
            raise FDAResponseShapeError("openFDA Count is invalid or smaller than returned records", response, raw)
        if total > 0 and not results:
            raise FDAResponseShapeError("openFDA positive Count has an empty result list", response, raw)
    return raw


def _response_context(response: httpx.Response, params: dict, raw: dict) -> dict:
    body = response.content
    # Some legacy unit fixtures expose a mock Response rather than bytes.
    original_body = body if isinstance(body, bytes) else None
    total = raw.get("meta", {}).get("results", {}).get("total")
    if _is_explicit_no_matches(response):
        total = 0
    return {
        "state": "explicit_zero_results" if total == 0 else "response_received",
        "http_status": response.status_code, "final_url": str(response.url),
        "params": dict(params), "total_hits": total,
        "retrieved": len(raw.get("results", [])),
        "response_sha256": hashlib.sha256(original_body).hexdigest() if original_body is not None else None,
        "response_bytes": len(original_body) if original_body is not None else None,
        "api_returned_identity": [_fda_api_identity(row) for row in raw.get("results", [])],
    }


def _coverage_for_query(raw: dict, parsed: dict) -> dict:
    context = raw.get("_matrix_native_query_context", {})
    total = context.get("total_hits") if isinstance(context, dict) else None
    if total is None:
        total = raw.get("meta", {}).get("results", {}).get("total")
    retrieved = len(raw.get("results", []))
    # A missing Count remains unknown. An empty array alone is not a negative
    # search and must not be converted to a fabricated complete Count of zero.
    if not retrieved and context.get("state") == "explicit_zero_results":
        total = 0
    known_total = isinstance(total, int) and not isinstance(total, bool) and total >= 0
    complete = known_total and retrieved >= total
    return {
        "state": "complete_for_query" if complete else "partial",
        "total_hits": total, "retrieved": retrieved,
        "name_matched_records": parsed.get("name_matched_records", 0),
        "exact_name_field_records": parsed.get("exact_name_field_records", 0),
        "search_complete": complete, "truncated": known_total and retrieved < total,
        "scope": "specified_openfda_label_name_field_query",
        "fulltext_files_obtained": False, "all_us_products_verified": False,
        "note": "Count仅该名称字段检索的标签记录；未完成FDA全部产品、现行性、盐型/制剂或医学适用性核实。",
    }


async def fetch_fda_label_async(drug_name: str, limit: int = 3) -> dict:
    context = _fda_native_query_context(drug_name)
    url = context["endpoint"]
    params = {
        "search": context["search"],
        "limit": limit,
    }
    timeout = httpx.Timeout(60.0, connect=30.0)
    resp = await _fetch_with_retry_async(url, params, timeout)
    raw = _read_label_response(resp)
    context.update(_response_context(resp, params, raw))
    raw["_matrix_native_query_context"] = context
    return raw


async def fetch_fda_label_by_brand_async(brand_name: str, limit: int = 3) -> dict:
    context = _fda_native_query_context(brand_name, by_brand=True)
    url = context["endpoint"]
    params = {
        "search": context["search"],
        "limit": limit,
    }
    timeout = httpx.Timeout(60.0, connect=30.0)
    resp = await _fetch_with_retry_async(url, params, timeout)
    raw = _read_label_response(resp)
    context.update(_response_context(resp, params, raw))
    raw["_matrix_native_query_context"] = context
    return raw


async def search_drug_by_name(drug_name: str, limit: int = 5) -> list[dict]:
    """Bounded label identity metadata for suggestions, without PK or LLM work."""
    if not drug_name.strip() or limit < 1:
        return []
    raw = await fetch_fda_label_async(drug_name, limit=min(limit, 10))
    native_queries = [deepcopy(raw.get("_matrix_native_query_context", {}))]
    if not raw.get("results"):
        # Change only the queried name field. Keep the exact requested word;
        # no legacy alias, salt stripping or label-body fallback is used.
        raw = await fetch_fda_label_by_brand_async(drug_name, limit=min(limit, 10))
        native_queries.append(deepcopy(raw.get("_matrix_native_query_context", {})))
    context = raw.get("_matrix_native_query_context", {})
    results, seen = [], set()
    for label in raw.get("results", []):
        if _label_name_match(label, drug_name, context.get("search_field"))["state"] == "name_field_unmatched":
            continue
        fields = label.get("openfda") or {}
        for name in fields.get("generic_name") or fields.get("brand_name") or []:
            if not isinstance(name, str) or not name.strip() or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            results.append({"name": name, "name_cn": "",
                "application_number": (fields.get("application_number") or [""])[0],
                "source_url": context.get("final_url", context.get("endpoint", "")),
                "native_query_context": context, "native_queries": native_queries,
                "identity_match_status": "candidate"})
    if raw.get("results") and not results:
        raise RuntimeError("openFDA returned label rows but no requested name field was matched; target identity is unresolved")
    return results[:limit]


def _parse_single_label(label: dict, drug_name: str = "") -> dict:
    openfda = label.get("openfda") or {}

    pk_text = _get_first_item(label, "pharmacokinetics") or \
              _get_first_item(label, "clinical_pharmacology") or ""
    adr_text = _get_first_item(label, "adverse_reactions") or \
               _get_first_item(label, "adverse_reactions_table") or ""

    return {
        "api_identity": _fda_api_identity(label),
        "identity_status": "candidate_only",
        "brand_name":         _title_case(_get_first_item(openfda, "brand_name") or drug_name),
        "generic_name":       _get_first_item(openfda, "generic_name") or drug_name,
        "manufacturer":      _get_first_item(openfda, "manufacturer_name") or "",
        "application_number": _get_first_item(openfda, "application_number") or "",
        "ndc_codes":         openfda.get("product_ndc") or [],
        "route":             _get_first_item(openfda, "route") or "Oral",
        "product_type":      _get_first_item(openfda, "product_type") or "",
        "pk_parameters":       pk_text[:3000],
        "clinical_pharmacology": _get_first_item(label, "clinical_pharmacology") or "",
        "mechanism_of_action":  _get_first_item(label, "mechanism_of_action") or "",
        "adverse_reactions":     adr_text[:800],
        "adverse_reactions_table": _get_first_item(label, "adverse_reactions_table") or "",
        "dosage_and_administration": _get_first_item(label, "dosage_and_administration") or "",
        "indications":           _get_first_item(label, "indications_and_usage") or "",
        "contraindications":      _get_first_item(label, "contraindications") or "",
        "description":            _get_first_item(label, "description") or "",
        "pregnancy":            _get_first_item(label, "pregnancy") or "",
        "pediatric_use":        _get_first_item(label, "pediatric_use") or "",
        "geriatric_use":        _get_first_item(label, "geriatric_use") or "",
        "pk_parsed":           extract_pk_from_text(pk_text),
        "source":               "FDA Open API (open.fda.gov)",
    }


def _name_field_contains(name: str, value: str) -> bool:
    def normalized(text):
        return re.sub(r"\s+", " ", text.casefold()).strip()
    return bool(re.search(r"(?<!\w)" + re.escape(normalized(name)) + r"(?!\w)", normalized(value)))


def _label_name_match(label: dict, requested_name: str, field: str | None) -> dict:
    fields = label.get("openfda") or {}
    field_names = [field] if field else ["generic_name", "brand_name"]
    values = []
    for key in field_names:
        raw_values = fields.get(key) or []
        if isinstance(raw_values, str):
            raw_values = [raw_values]
        values.extend({"field": key, "value": value} for value in raw_values if isinstance(value, str))
    matches = [row for row in values if _name_field_contains(requested_name, row["value"])]
    exact_matches = [row for row in matches if row["value"].strip().casefold() == requested_name.strip().casefold()]
    return {
        "state": "name_field_candidate" if matches else "name_field_unmatched",
        "requested_name": requested_name, "examined_fields": field_names,
        "matching_values": matches, "product_identity_verified": False,
        "exact_name_values": exact_matches,
        "name_relation": "exact_name" if exact_matches else "containing_name" if matches else "unmatched",
        "note": "仅标签名称字段匹配；不是批准、同一盐型/复方或医学支持确认。",
    }


def parse_fda_api_response(raw_json: str | dict, drug_name: str = "") -> dict:
    if isinstance(raw_json, str):
        try:
            cleaned = re.sub(r"^```json\s*", "", raw_json.strip())
            cleaned = re.sub(r"\s*```$", "", cleaned).strip()
            api_data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            return {"status": f"JSON解析失败: {e}", "drug_name": drug_name}
    else:
        api_data = raw_json

    results = api_data.get("results") or []
    if not results:
        return {"status": "FDA API无返回结果", "drug_name": drug_name, "total": 0}

    context = api_data.get("_matrix_native_query_context", {})
    query_field = context.get("search_field") if isinstance(context, dict) else None
    products = []
    matched_results = []
    exact_results = []
    for row in results:
        match = _label_name_match(row, drug_name, query_field)
        product = _parse_single_label(row, drug_name)
        product["name_match"] = match
        if match["state"] == "name_field_candidate":
            matched_results.append(row)
            if match["name_relation"] == "exact_name":
                exact_results.append(row)
        else:
            # Keep returned metadata reviewable, but not somebody else's PK
            # as the requested drug's primary result.
            for key in list(product):
                if key not in ("api_identity", "identity_status", "name_match", "brand_name", "generic_name", "manufacturer", "application_number", "ndc_codes", "route", "product_type", "source"):
                    product[key] = {} if key == "pk_parsed" else ""
        products.append(product)
    best = _pick_best_result(exact_results or matched_results)

    best_openfda = best.get("openfda") or {}
    best_pk_text = _get_first_item(best, "pharmacokinetics") or \
                   _get_first_item(best, "clinical_pharmacology") or ""
    best_index = next((index for index, row in enumerate(results) if row is best), None)
    selected_identity = ({"api_identity": _fda_api_identity(best),
                          "name_match": _label_name_match(best, drug_name, query_field),
                          "requested_name": drug_name, "response_result_index": best_index,
                          "source_pointer": f"/results/{best_index}",
                          "selection_basis": "exact_name_first_then_existing_nda_pk_order",
                          "identity_status": "candidate_only", "professional_review_state": "pending",
                          "product_identity_verified": False}
                         if best_index is not None else None)

    return {
        "status": "解析成功" if matched_results else "identity_unresolved",
        "drug_name": drug_name,
        "total_results": api_data.get("meta", {}).get("results", {}).get("total", 0),
        "products": products,
        "name_matched_records": len(matched_results),
        "exact_name_field_records": len(exact_results),
        "selected_label_identity": selected_identity,
        # query_context is an original metadata container in the shared
        # translation contract, preserving the API-returned product names.
        "query_context": {"selected_label_identity": deepcopy(selected_identity)},
        "brand_name":         _title_case(_get_first_item(best_openfda, "brand_name")),
        "generic_name":       _get_first_item(best_openfda, "generic_name"),
        "manufacturer":      _get_first_item(best_openfda, "manufacturer_name") or "",
        "application_number": _get_first_item(best_openfda, "application_number") or "",
        "ndc":               _get_first_item(best_openfda, "product_ndc") or "",
        "route":             _get_first_item(best_openfda, "route"),
        "pk_parameters":     best_pk_text[:3000],
        "pk_parsed":        extract_pk_from_text(best_pk_text),
        "pharmacodynamics":   _get_first_item(best, "pharmacodynamics") or "",
        "clinical_pharmacology": _get_first_item(best, "clinical_pharmacology") or "",
        "mechanism_of_action":  _get_first_item(best, "mechanism_of_action") or "",
        "drug_interactions":    _get_first_item(best, "drug_interactions") or "",
        "adverse_reactions":     (_get_first_item(best, "adverse_reactions") or "")[:800],
        "adverse_reactions_table": _get_first_item(best, "adverse_reactions_table") or "",
        "dosage_and_administration": _get_first_item(best, "dosage_and_administration") or "",
        "indications":           _get_first_item(best, "indications_and_usage") or "",
        "contraindications":      _get_first_item(best, "contraindications") or "",
        "description":            _get_first_item(best, "description") or "",
        "pregnancy":            _get_first_item(best, "pregnancy") or "",
        "pediatric_use":        _get_first_item(best, "pediatric_use") or "",
        "geriatric_use":        _get_first_item(best, "geriatric_use") or "",
        "source":               "FDA Open API (open.fda.gov)",
    }


def _get_first_item(data: dict | list, key: str) -> str:
    val = data.get(key) if isinstance(data, dict) else None
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join(str(v) for v in val if v).strip()
    if isinstance(val, str):
        return val.strip()
    return str(val) if val else ""


def _pick_best_result(results: list) -> dict:
    if not results:
        return {}

    def _is_nda(record: dict) -> bool:
        app_no = ""
        openfda = record.get("openfda") or {}
        raw = openfda.get("application_number")
        if isinstance(raw, list) and raw:
            app_no = str(raw[0])
        elif isinstance(raw, str):
            app_no = raw
        return not app_no.upper().startswith("ANDA")

    nda_records = [r for r in results if _is_nda(r)]
    candidates = nda_records if nda_records else results
    is_nda_priority = bool(nda_records)

    PK_VALUE_KEYWORDS = [
        "Cmax", "AUC0", "AUC0-∞", "AUC(", "ng/mL", "ng.h/mL",
        "ng·h/mL", "mL/min/kg", "L/h/kg",
        "t½", "half-life", "elimination half-life",
        "bioavailability", "bioavailable",
        "clearance", "CL/F", "Vd",
    ]
    DESCRIPTIVE_ONLY = [
        "calcium ion influx inhibitor", "slow-channel blocker",
        "cardiac muscle and vascular smooth muscle",
    ]

    def pk_quality(r: dict) -> tuple:
        pk = (_get_first_item(r, "pharmacokinetics") or \
              _get_first_item(r, "clinical_pharmacology") or "")
        is_pure_desc = any(d in pk for d in DESCRIPTIVE_ONLY)
        has_real = any(kw in pk for kw in PK_VALUE_KEYWORDS)
        if is_pure_desc and not has_real:
            quality = 0
        elif has_real:
            quality = sum(1 for kw in PK_VALUE_KEYWORDS if kw in pk)
        else:
            quality = 1
        return (is_nda_priority, quality, len(pk))

    return sorted(candidates, key=pk_quality, reverse=True)[0]



class FDADrugsSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FDA"

    async def _do_query(self, drug_name: str) -> FDADataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA",
                "error_detail": "药品名称不能为空",
                "note": "药品名称不能为空",
            }
        cache_key = "literal-name-v3:" + drug_name
        if cache_key in _FDA_CACHE:
            cached_result, cached_at = _FDA_CACHE[cache_key]
            if time.time() - cached_at < _FDA_CACHE_TTL:
                logger.info(f"[FDA] 缓存命中: {drug_name}（剩余 {(_FDA_CACHE_TTL - (time.time()-cached_at))/3600:.1f}h）")
                return cached_result
            else:
                del _FDA_CACHE[cache_key]

        native_queries = []
        raw_api_responses = []

        async def _fetch_and_parse(name: str, limit: int = 3, by_brand: bool = False) -> dict:
            context = _fda_native_query_context(name, by_brand=by_brand)
            context.update(state="provider_invoked", params={"search": context["search"], "limit": limit})
            native_queries.append(context)
            try:
                if by_brand:
                    raw = await fetch_fda_label_by_brand_async(name, limit=limit)
                else:
                    raw = await fetch_fda_label_async(name, limit=limit)
            except NetworkError as e:
                context.update(state="invocation_failed", error=str(e))
                logger.error(
                    "_fetch_and_parse 网络错误: name=%s by_brand=%s msg=%s",
                    name, by_brand, e.message
                )
                return {"status": "error", "note": e.message, "error_info": {"error_type": "network", "error_message": e.message}}
            except (httpx.TimeoutException,) as e:
                context.update(state="invocation_failed", error=str(e))
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 超时错误: name=%s by_brand=%s msg=%s",
                    name, by_brand,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except (httpx.HTTPStatusError,) as e:
                context.update(state="invocation_failed", error=str(e))
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse HTTP错误: name=%s by_brand=%s status=%s msg=%s",
                    name, by_brand,
                    e.response.status_code,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except (json.JSONDecodeError, ValueError) as e:
                context.update(state="invocation_failed", error=str(e))
                if isinstance(e, FDAResponseShapeError):
                    context.update(deepcopy(e.response_context))
                    raw_api_responses.append({"requested_name": name, "search_field": context["search_field"],
                                              "response": deepcopy(e.raw_response),
                                              "original_response_text": e.original_response_text,
                                              "acquisition_state": "obtained_response_unverified"})
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 解析错误: name=%s by_brand=%s msg=%s",
                    name, by_brand,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except Exception as e:
                context.update(state="invocation_failed", error=str(e))
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 未预期异常: name=%s by_brand=%s type=%s msg=%s",
                    name, by_brand,
                    type(e).__name__,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            if isinstance(raw, dict) and isinstance(raw.get("_matrix_native_query_context"), dict):
                context.update(deepcopy(raw["_matrix_native_query_context"]))
            else:
                context.update(state="native_response_context_unavailable")
            parsed = parse_fda_api_response(raw, drug_name=name)
            raw_api_responses.append({"requested_name": name, "search_field": context["search_field"],
                                      "response": deepcopy({key: value for key, value in raw.items()
                                                           if key != "_matrix_native_query_context"})})
            if parsed.get("selected_label_identity") is not None:
                parsed["selected_label_identity"]["raw_api_response_index"] = len(raw_api_responses) - 1
                parsed["query_context"] = {"selected_label_identity": deepcopy(parsed["selected_label_identity"])}
            parsed["native_queries"] = native_queries
            parsed["raw_api_responses"] = raw_api_responses
            parsed["coverage"] = _coverage_for_query(raw, parsed)
            return parsed

        input_is_brand = bool(drug_map.get_inn_for_brand(drug_name))
        if input_is_brand:
            parsed = await _fetch_and_parse(drug_name, by_brand=True)
        else:
            parsed = await _fetch_and_parse(drug_name, by_brand=False)

        if parsed.get("status") == "FDA API无返回结果":
            # Brand names newly approved or absent from drug_map are valid
            # inputs. Query the same literal in the other name field once.
            parsed = await _fetch_and_parse(drug_name, by_brand=not input_is_brand)
            native_queries[-1]["supplement_reason"] = "same_literal_other_name_field_after_explicit_zero"

        if parsed.get("status") == "error":
            error_info = parsed.get("error_info", classify_fda_error(Exception(parsed.get("note", "unknown"))))
            logger.error("query() FDA API 请求失败: drug=%s error_type=%s", drug_name, error_info["error_type"])
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA",
                "error_detail": parsed.get("note", ""),
                "note": error_info["error_message"],
                "error_info": error_info,
                "native_queries": native_queries,
                "raw_api_responses": deepcopy(raw_api_responses),
                "identity_status": "unconfirmed",
            }

        brands = drug_map.get_brands_for_inn(drug_name)
        if not brands:
            inn = drug_map.get_inn_for_brand(drug_name)
            if inn:
                brands = drug_map.get_brands_for_inn(inn)

        # Legacy mappings have no source locator. Keep them reviewable without
        # querying a different salt/combination/brand or writing learned aliases.
        parsed["unexecuted_legacy_brand_candidates"] = list(brands)
        parsed["brand_supplement_status"] = "requires_source_backed_mapping" if brands else "no_legacy_candidate"

        result = _wrap_result(parsed, drug_name)
        _FDA_CACHE[cache_key] = (result, time.time())
        return result


_source = FDADrugsSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str) -> FDADataSourceResult:
    return await _source.query(drug_name)


def _wrap_result(parsed: dict, drug_name: str) -> FDADataSourceResult:
    import hashlib as _hashlib
    from datetime import datetime as _dt

    if parsed.get("status") == "FDA API无返回结果":
        result = {
            "status": "not_found",
            "drug_name": drug_name,
            "source": "FDA",
            "note": "本次openFDA指定通用名/商品名字段检索未检出Label；不表示FDA未批准或该药不存在。",
            "native_queries": deepcopy(parsed.get("native_queries", [])),
            "identity_status": "unconfirmed",
            "unexecuted_legacy_brand_candidates": parsed.get("unexecuted_legacy_brand_candidates", []),
            "brand_supplement_status": parsed.get("brand_supplement_status", "not_evaluated"),
            "coverage": deepcopy(parsed.get("coverage", {})),
            "raw_api_responses": deepcopy(parsed.get("raw_api_responses", [])),
        }

        # 强制性本地持久化存储（not_found结果也需保存）
        _persist_start = time.time()
        logger.info(f"[FDA Drugs] 开始强制性数据持久化: drug_name={drug_name} (not_found)")

        try:
            from .data_persistence import save_json_data
            _saved_path = save_json_data("fda_drugs", drug_name, result)

            if not _saved_path:
                raise Exception("save_json_data返回空路径")

            from pathlib import Path as _Path
            _saved_file = _Path(_saved_path)
            _integrity_ok = _saved_file.exists() and _saved_file.stat().st_size > 0

            if _integrity_ok:
                try:
                    with open(_saved_file, 'r', encoding='utf-8') as _f:
                        json.load(_f)
                    _checksum = _hashlib.md5(_saved_file.read_bytes()).hexdigest()
                    logger.info(f"[FDA Drugs] ✓ not_found数据已保存: {_saved_path} ({_saved_file.stat().st_size/1024:.1f}KB, md5={_checksum[:16]}...)")
                except Exception as _verify_err:
                    logger.warning(f"[FDA Drugs] 完整性校验警告: {type(_verify_err).__name__}: {_verify_err}")
                    _integrity_ok = False

            result["_persistence_info"] = {
                "saved_path": str(_saved_path),
                "saved_size_kb": round(_saved_file.stat().st_size / 1024, 2) if _saved_file.exists() else 0,
                "checksum_md5": _checksum if _integrity_ok else "",
                "integrity_verified": _integrity_ok,
                "persist_duration_seconds": round(time.time() - _persist_start, 3),
                "persisted_at": _dt.now().isoformat()
            }
        except Exception as _pe:
            logger.error(f"[FDA Drugs] ✗ 持久化失败: {type(_pe).__name__}: {_pe}")
            result["_persistence_error"] = f"{type(_pe).__name__}: {_pe}"

        return result

    # success 情况
    result = {
        "status": "error" if parsed.get("status") == "identity_unresolved" else "success",
        "drug_name": drug_name,
        "source": "FDA",
        "products": parsed.get("products", []),
        "brand_name": parsed.get("brand_name", drug_name),
        "generic_name": parsed.get("generic_name", drug_name),
        "manufacturer": parsed.get("manufacturer", ""),
        "application_number": parsed.get("application_number", ""),
        "pk_parameters": parsed.get("pk_parameters", ""),
        "pharmacodynamics": parsed.get("pharmacodynamics", ""),
        "clinical_pharmacology": parsed.get("clinical_pharmacology", ""),
        "mechanism_of_action": parsed.get("mechanism_of_action", ""),
        "drug_interactions": parsed.get("drug_interactions", ""),
        "adverse_reactions": parsed.get("adverse_reactions", ""),
        "indications": parsed.get("indications", ""),
        "contraindications": parsed.get("contraindications", ""),
        "pregnancy": parsed.get("pregnancy", ""),
        "pediatric_use": parsed.get("pediatric_use", ""),
        "geriatric_use": parsed.get("geriatric_use", ""),
        "description": parsed.get("description", ""),
        "dosage_and_administration": parsed.get("dosage_and_administration", ""),
        "pk_parsed": parsed.get("pk_parsed", {}),
        "native_queries": deepcopy(parsed.get("native_queries", [])),
        "identity_status": "candidate_only",
        "selected_label_identity": deepcopy(parsed.get("selected_label_identity")),
        "query_context": deepcopy(parsed.get("query_context", {})),
        "unexecuted_legacy_brand_candidates": parsed.get("unexecuted_legacy_brand_candidates", []),
        "brand_supplement_status": parsed.get("brand_supplement_status", "not_evaluated"),
        "coverage": deepcopy(parsed.get("coverage", {})),
        "raw_api_responses": deepcopy(parsed.get("raw_api_responses", [])),
    }
    if parsed.get("status") == "identity_unresolved":
        result["error_detail"] = "openFDA返回记录未匹配所查名称字段；保留候选元数据，不采用其医学内容。"
        result["note"] = result["error_detail"]
        result["identity_status"] = "unconfirmed"

    # 强制性本地持久化存储（success结果）
    _persist_start2 = time.time()
    logger.info(f"[FDA Drugs] 开始强制性数据持久化: drug_name={drug_name} (success, {len(result.get('products', []))} products)")

    try:
        from .data_persistence import save_json_data as _save_fda
        _saved_path2 = _save_fda("fda_drugs", drug_name, result)

        if not _saved_path2:
            raise Exception("save_json_data返回空路径")

        from pathlib import Path as _Path2
        _saved_file2 = _Path2(_saved_path2)
        _integrity_ok2 = _saved_file2.exists() and _saved_file2.stat().st_size > 0

        if _integrity_ok2:
            try:
                with open(_saved_file2, 'r', encoding='utf-8') as _f2:
                    json.load(_f2)
                _checksum2 = _hashlib.md5(_saved_file2.read_bytes()).hexdigest()
                logger.info(f"[FDA Drugs] ✓ success数据已保存: {_saved_path2} ({_saved_file2.stat().st_size/1024:.1f}KB, md5={_checksum2[:16]}...)")
            except Exception as _verify_err2:
                logger.warning(f"[FDA Drugs] 完整性校验警告: {type(_verify_err2).__name__}: {_verify_err2}")
                _integrity_ok2 = False

        result["_persistence_info"] = {
            "saved_path": str(_saved_path2),
            "saved_size_kb": round(_saved_file2.stat().st_size / 1024, 2) if _saved_file2.exists() else 0,
            "checksum_md5": _checksum2 if _integrity_ok2 else "",
            "integrity_verified": _integrity_ok2,
            "persist_duration_seconds": round(time.time() - _persist_start2, 3),
            "persisted_at": _dt.now().isoformat()
        }
    except Exception as _pe2:
        logger.error(f"[FDA Drugs] ✗ 持久化失败: {type(_pe2).__name__}: {_pe2}")
        result["_persistence_error"] = f"{type(_pe2).__name__}: {_pe2}"

    return result

    return result
