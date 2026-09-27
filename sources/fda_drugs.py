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

品牌名补搜逻辑（v2.0.1）：
  1. INN 搜索无 NDA → 用 drug_map 品牌名逐一补搜
  2. 合并所有 products，去重
  3. 重选 NDA 优先 / PK 最长的记录
"""

import re
import json
import logging
import time
import httpx
import asyncio
from typing import Optional

from .base import BaseDataSource, FDADataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG
from utils.pk_extractor import extract_pk_from_text

try:
    from http_client_pool import get_http_client, get_http_pool
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

MAX_BRAND_NAMES_TO_SEARCH = 3
BRAND_SEARCH_TIMEOUT = 10.0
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


_INN_SUFFIXES = [
    " sodium", " potassium", " hydrochloride", " dihydrochloride",
    " calcium", " magnesium", " besylate", " maleate",
    " extended-release", " sustained-release", " controlled-release",
    " er ", " sr ", " cr ", " xl ", " cr ",
]

def _normalize_inn(drug_name: str) -> str:
    n = drug_name.lower().strip()
    for suffix in _INN_SUFFIXES:
        n = n.replace(suffix, "")
    n = n.strip()
    n = n.replace(" extended release", "").replace(" sustained release", "").replace(" controlled release", "")
    return n.strip()


async def fetch_fda_label_async(drug_name: str, limit: int = 3) -> dict:
    inn = _normalize_inn(drug_name)
    url = "https://api.fda.gov/drug/label.json"
    params = {
        "search": f'openfda.generic_name:"{inn}"',
        "limit": limit,
    }
    timeout = httpx.Timeout(60.0, connect=30.0)
    resp = await _fetch_with_retry_async(url, params, timeout)
    return resp.json()


async def fetch_fda_label_by_brand_async(brand_name: str, limit: int = 3) -> dict:
    url = "https://api.fda.gov/drug/label.json"
    params = {
        "search": f'openfda.brand_name:"{brand_name}"',
        "limit": limit,
    }
    timeout = httpx.Timeout(60.0, connect=30.0)
    resp = await _fetch_with_retry_async(url, params, timeout)
    return resp.json()


def _parse_single_label(label: dict, drug_name: str = "") -> dict:
    openfda = label.get("openfda") or {}

    pk_text = _get_first_item(label, "pharmacokinetics") or \
              _get_first_item(label, "clinical_pharmacology") or ""
    adr_text = _get_first_item(label, "adverse_reactions") or \
               _get_first_item(label, "adverse_reactions_table") or ""

    return {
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

    products = [_parse_single_label(r, drug_name) for r in results]
    best = _pick_best_result(results)

    best_openfda = best.get("openfda") or {}
    best_pk_text = _get_first_item(best, "pharmacokinetics") or \
                   _get_first_item(best, "clinical_pharmacology") or ""

    return {
        "status": "解析成功",
        "drug_name": drug_name,
        "total_results": api_data.get("meta", {}).get("results", {}).get("total", 0),
        "products": products,
        "brand_name":         _title_case(_get_first_item(best_openfda, "brand_name") or drug_name),
        "generic_name":       _get_first_item(best_openfda, "generic_name") or drug_name,
        "manufacturer":      _get_first_item(best_openfda, "manufacturer_name") or "",
        "application_number": _get_first_item(best_openfda, "application_number") or "",
        "ndc":               _get_first_item(best_openfda, "product_ndc") or "",
        "route":             _get_first_item(best_openfda, "route") or "Oral",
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
        cache_key = drug_name.lower().strip()
        if cache_key in _FDA_CACHE:
            cached_result, cached_at = _FDA_CACHE[cache_key]
            if time.time() - cached_at < _FDA_CACHE_TTL:
                logger.info(f"[FDA] 缓存命中: {drug_name}（剩余 {(_FDA_CACHE_TTL - (time.time()-cached_at))/3600:.1f}h）")
                return cached_result
            else:
                del _FDA_CACHE[cache_key]

        async def _fetch_and_parse(name: str, limit: int = 3, by_brand: bool = False) -> dict:
            try:
                if by_brand:
                    raw = await fetch_fda_label_by_brand_async(name, limit=limit)
                else:
                    raw = await fetch_fda_label_async(name, limit=limit)
            except NetworkError as e:
                logger.error(
                    "_fetch_and_parse 网络错误: name=%s by_brand=%s msg=%s",
                    name, by_brand, e.message
                )
                return {"status": "error", "note": e.message, "error_info": {"error_type": "network", "error_message": e.message}}
            except (httpx.TimeoutException,) as e:
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 超时错误: name=%s by_brand=%s msg=%s",
                    name, by_brand,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except (httpx.HTTPStatusError,) as e:
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse HTTP错误: name=%s by_brand=%s status=%s msg=%s",
                    name, by_brand,
                    e.response.status_code,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except (json.JSONDecodeError, ValueError) as e:
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 解析错误: name=%s by_brand=%s msg=%s",
                    name, by_brand,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            except Exception as e:
                error_info = classify_fda_error(e)
                logger.error(
                    "_fetch_and_parse 未预期异常: name=%s by_brand=%s type=%s msg=%s",
                    name, by_brand,
                    type(e).__name__,
                    error_info["error_message"]
                )
                return {"status": "error", "note": error_info["error_message"], "error_info": error_info}
            return parse_fda_api_response(raw, drug_name=name)

        def _has_nda_record(parsed: dict) -> bool:
            for p in parsed.get("products", []):
                app = p.get("application_number", "")
                if app and not app.upper().startswith("ANDA"):
                    return True
            app = parsed.get("application_number", "")
            return bool(app and not app.upper().startswith("ANDA"))

        def _merge_products(all_results: list[dict]) -> list[dict]:
            seen = set()
            merged = []
            for r in all_results:
                for p in r.get("products", []):
                    key = (
                        p.get("brand_name", "").lower(),
                        p.get("manufacturer", "").lower(),
                        p.get("application_number", "").lower(),
                    )
                    if key not in seen:
                        seen.add(key)
                        merged.append(p)
            return merged

        input_is_brand = bool(drug_map.get_inn_for_brand(drug_name))
        if input_is_brand:
            parsed = await _fetch_and_parse(drug_name, by_brand=True)
        else:
            parsed = await _fetch_and_parse(drug_name, by_brand=False)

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
            }

        if _has_nda_record(parsed):
            result = _wrap_result(parsed, drug_name)
            _FDA_CACHE[cache_key] = (result, time.time())
            return result

        brands = drug_map.get_brands_for_inn(drug_name)
        if not brands:
            inn = drug_map.get_inn_for_brand(drug_name)
            if inn:
                brands = drug_map.get_brands_for_inn(inn)

        extra_results = []
        brands_to_search = brands[:MAX_BRAND_NAMES_TO_SEARCH]
        if brands_to_search:
            logger.info(f"No NDA records, searching {len(brands_to_search)} brand names in parallel (of {len(brands)} total)...")

            async def search_single_brand(brand: str) -> Optional[dict]:
                try:
                    return await asyncio.wait_for(
                        _fetch_and_parse(brand, limit=3, by_brand=True),
                        timeout=BRAND_SEARCH_TIMEOUT,
                    )
                except asyncio.TimeoutError as e:
                    logger.warning(f"Brand name search timed out for '{brand}'")
                    return None
                except (NetworkError, DataSourceError, PharmaError) as e:
                    logger.warning(f"Brand name search failed for '{brand}': {e.message} ({e.code})")
                    return None
                except Exception as e:
                    logger.warning(f"Brand name search unexpected error for '{brand}': {type(e).__name__}: {e}")
                    return None

            tasks = [search_single_brand(brand) for brand in brands_to_search]
            results_list = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results_list:
                if isinstance(result, dict) and result.get("status") != "error":
                    extra_results.append(result)
                    for p in result.get("products", []):
                        drug_map.learn_from_result(
                            p.get("generic_name") or "",
                            p.get("brand_name") or ""
                        )

        if not extra_results:
            result = _wrap_result(parsed, drug_name)
            _FDA_CACHE[cache_key] = (result, time.time())
            return result

        all_products = _merge_products([parsed] + extra_results)

        fake_results = [
            {
                "openfda": {
                    "brand_name":        [p.get("brand_name")],
                    "manufacturer_name": [p.get("manufacturer")],
                    "application_number":[p.get("application_number")],
                    "product_ndc":       p.get("ndc_codes", []),
                },
                "pharmacokinetics":        [p.get("pk_parameters") or ""],
            }
            for p in all_products
        ]
        best = _pick_best_result(fake_results)
        best_openfda = best.get("openfda") or {}
        best_pk_text = (best.get("pharmacokinetics") or [""])[0] or ""

        parsed["products"]           = all_products
        parsed["brand_name"]        = (best_openfda.get("brand_name") or [""])[0] if best_openfda.get("brand_name") else drug_name
        parsed["generic_name"]      = (best_openfda.get("generic_name") or [""])[0] if best_openfda.get("generic_name") else drug_name
        parsed["manufacturer"]       = (best_openfda.get("manufacturer_name") or [""])[0] if best_openfda.get("manufacturer_name") else ""
        parsed["application_number"]= (best_openfda.get("application_number") or [""])[0] if best_openfda.get("application_number") else ""
        parsed["pk_parameters"]    = best_pk_text[:3000]
        parsed["pk_parsed"]         = extract_pk_from_text(best_pk_text)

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
            "note": "FDA 未找到该药品的 Label 记录",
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
        "status": "success",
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
    }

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
