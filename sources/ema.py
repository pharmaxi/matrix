"""
sources/ema.py
数据源：EMA 欧洲药品管理局 European Medicines Agency

v2.5 重大重构：
  EMA JSON 静态报告文件（anti-bot 不拦截）
  - 药品数据库：https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json
  - 收录范围：EMA 中央审批药品（约 2674 个，含复方制剂）
  - 更新频率：每天 06:00 / 18:00 CET

  不再使用：
  - ❌ www.ema.europa.eu/en/search/search（anti-bot 拦截）
  - ❌ EPAR slug 硬编码映射（过期/不完整）
  - ❌ playwright（无需绕 anti-bot）

✅ 接口规范（base.py）：
  ✅ async def query(drug_name: str) -> DataSourceResult
  ✅ def get_source_name() -> str  # 返回 "EMA"
"""

import re
import time
import json
import asyncio
import logging
import unicodedata
import httpx
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from datetime import datetime

import pdfplumber

from .base import BaseDataSource, DataSourceResult
from utils.pk_extractor import extract_pk_from_text
import config

from exceptions import (
    PharmaError,
    DataSourceError,
    NetworkError,
    TimeoutError as PharmaTimeoutError,
    LLMError,
    handle_exception,
)

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client, get_http_pool
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

logger = logging.getLogger(__name__)

# ── EMA JSON API ──────────────────────────────────────────────────
# 数据来源：EMA 官方静态 JSON 报告（非 HTML，非 anti-bot）
# 格式：{ "meta": {...}, "data": [...] }  每天两次更新
EMA_MEDICINES_JSON_URL = (
    "https://www.ema.europa.eu/en/documents/report/"
    "medicines-output-medicines_json-report_en.json"
)

# 本地缓存（避免每次请求 6.6MB）
_CACHE_FILE = Path(__file__).parent.parent / "data" / "ema_medicines_cache.json"
_CACHE_FILE.parent.mkdir(exist_ok=True)
_CACHE_TTL_SECONDS = 12 * 3600  # 两次更新周期（12小时）

# ── 性能优化配置 ────────────────────────────────────────────
_EMA_CONCURRENCY_LIMIT = 3          # 并发下载数（避免过多连接被 EMA 限速）
_LLM_MAX_CALLS_PER_QUERY = 2         # 单次查询最多 LLM 回退次数（快速失败）
_LLM_TIMEOUT_SECONDS = 20            # LLM API 调用超时（原 60s → 20s）
_LLM_RESULT_CACHE: dict[str, dict] = {}  # 进程级 LLM 结果缓存（drug_name → pk_parsed）


class EMASource(BaseDataSource):
    def get_source_name(self) -> str:
        return "EMA"

    async def _do_query(self, drug_name: str, use_mcp: bool = True) -> DataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "error": "药品名称不能为空",
                "error_detail": {"suggestion": "请输入有效的药品名称"},
            }

        if use_mcp:
            try:
                from .ema_mcp import query_ema_with_mcp
                mcp_result = await query_ema_with_mcp(drug_name)

                # Only the API fallback carries our per-product identity assessment.
                # Native MCP payloads have no equivalent contract; recheck via JSON.
                if (
                    mcp_result.get("status") == "success"
                    and mcp_result.get("identity_status") == "identity_confirmed"
                    and mcp_result.get("epar_data", {}).get("source") == "api_fallback"
                    and mcp_result.get("smpc_data", {}).get("source") == "api_fallback"
                ):
                    logger.info(f"[EMA] ✅ MCP增强查询成功: {drug_name}")
                    return mcp_result
                else:
                    logger.info("[EMA] MCP未提供已确认的产品身份，使用标准API核验")
            except Exception as mcp_err:
                logger.warning(f"[EMA] ⚠️ MCP增强失败，使用标准API: {type(mcp_err).__name__}: {mcp_err}")

        try:
            db = await _get_ema_db()
        except httpx.TimeoutException as e:
            logger.error(f"[EMA] JSON API请求超时: {e}")
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": "ema_api_timeout",
                "error": f"EMA JSON API 请求超时（180s），网络可能较慢或 EMA 服务器响应慢",
                "error_detail": {
                    "url": EMA_MEDICINES_JSON_URL,
                    "timeout_seconds": 180,
                    "exception_type": type(e).__name__,
                    "suggestion": "请检查网络连接，或稍后重试。如持续失败，可尝试使用 VPN。",
                },
            }
        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code
            logger.error(f"[EMA] JSON API HTTP错误: {status_code}")
            response_preview = e.response.text[:300] if hasattr(e.response, 'text') else None
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": f"ema_api_http_{status_code}",
                "error": f"EMA JSON API 返回 HTTP {status_code}，服务器可能正在维护或接口已变更",
                "error_detail": {
                    "url": EMA_MEDICINES_JSON_URL,
                    "http_status": status_code,
                    "response_preview": response_preview,
                    "suggestion": (
                        f"HTTP {status_code}: "
                        + ("请稍后重试" if status_code >= 500 else "请检查 URL 是否有效")
                        + "。也可访问 https://www.ema.europa.eu 确认服务状态。"
                    ),
                },
            }
        except json.JSONDecodeError as json_err:
            logger.error(f"[EMA] JSON解析失败: {json_err}")
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": "ema_json_parse_error",
                "error": f"EMA API 响应不是有效的 JSON 格式，可能接口已变更或被中间件干扰",
                "error_detail": {
                    "url": EMA_MEDICINES_JSON_URL,
                    "exception_type": "JSONDecodeError",
                    "parse_error": str(json_err),
                    "suggestion": "请联系开发人员检查 EMA 接口是否变更，或清除缓存后重试。",
                },
            }
        except Exception as e:
            error_type = type(e).__name__
            error_msg = str(e)
            logger.error(f"[EMA] 数据源异常: {error_type}: {error_msg}")
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": "ema_source_exception",
                "error": f"EMA 数据源异常（{error_type}: {error_msg}）",
                "error_detail": {
                    "url": EMA_MEDICINES_JSON_URL,
                    "exception_type": error_type,
                    "exception_message": error_msg[:500],
                    "suggestion": (
                        "这是一个未预期的错误。建议：\n"
                        "  1. 检查网络连接\n"
                        "  2. 清除缓存文件 data/ema_medicines_cache.json 后重试\n"
                        "  3. 如问题持续，请联系技术支持并提供此错误信息"
                    ),
                },
            }

        records = db.get("data", [])
        if not records:
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": "ema_db_empty",
                "error": (
                    f"EMA 药品数据库返回空（0 条记录），"
                    f"可能是数据格式变更或 EMA 接口不可用。"
                ),
            }

        inn = _normalize_inn(drug_name)
        matched = _match_records(records, drug_name)

        if not matched:
            return {
                "status": "not_found",
                "drug_name": drug_name,
                "source": "EMA",
                "failure_reason": "no_ema_central_record",
                "note": (
                    f"「{drug_name}」（INN: {inn}）未在 EMA 中央药品数据库"
                    f"（{len(records)} 个已授权药品）中找到匹配记录。\n"
                    f"\n"
                    f"可能原因：\n"
                    f"  1. 该药品仅获得了某个 EU 成员国的国家授权，"
                    f"未走 EMA 中央审批流程（无 EMA EPAR）\n"
                    f"  2. 该药品从未在欧盟获批上市\n"
                    f"  3. EMA 数据库收录的复方制剂中不含此单一成分\n"
                    f"\n"
                    f"该结果为正确响应，不代表药品不安全。"
                    f"如需该药品的 EU 参比制剂信息，建议：\n"
                    f"  1. 查询各成员国药监局（德国 BfArM、法国 ANSM 等）\n"
                    f"  2. 以 FDA 批准药品作为参比制剂\n"
                    f"  3. 参考 ICH M13A 通用生物等效性指导原则\n"
                ),
                "products": [],
                "total_count": 0,
                "candidate_products": [],
                "candidate_count": 0,
                "identity_status": "not_found",
                "db_total_records": len(records),
            }

        products, candidates = _partition_products(matched)

        t_total = time.monotonic()
        print(f"[EMA] 找到 {len(products)} 个产品，开始并发下载 SmPC PDF（并发数: {_EMA_CONCURRENCY_LIMIT}）...")

        _llm_call_count = 0
        _sem = asyncio.Semaphore(_EMA_CONCURRENCY_LIMIT)

        async def _process_one(product: dict, idx: int) -> None:
            nonlocal _llm_call_count
            product_name = product.get("product_name", "")
            smpc_pdf_url = product.get("smpc_pdf_url", "")
            if not smpc_pdf_url:
                print(f"[EMA] 产品 {idx+1}/{len(products)} '{product_name}': 无 SmPC PDF URL，跳过")
                return
            t0 = time.monotonic()
            print(f"[EMA] 产品 {idx+1}/{len(products)} '{product_name}': 尝试下载 SmPC PDF...")
            try:
                async with _sem:
                    pdf_path, download_ok = await _download_smpc_pdf(
                        product_name=product_name,
                        smpc_url=smpc_pdf_url,
                        drug_name=drug_name,
                    )
                if download_ok and pdf_path.exists():
                    product["smpc_pdf_path"] = str(pdf_path)
                    print(f"[EMA]   ✅ PDF 下载成功 ({time.monotonic()-t0:.1f}s): {pdf_path}")

                    use_llm = _llm_call_count < _LLM_MAX_CALLS_PER_QUERY
                    parse_result = await _parse_smpc_pdf(pdf_path, drug_name=drug_name, allow_llm=use_llm)
                    if parse_result.get("used_llm"):
                        _llm_call_count += 1

                    if parse_result.get("status") == "success":
                        product["smpc_pdf_parsed"] = True
                        product["pk_parsed"] = parse_result.get("pk_parsed", {})
                        extraction_method = parse_result.get("extraction_method", "regex")
                        pk_keys = ["Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd"]
                        pk_count = sum(1 for k in pk_keys if product["pk_parsed"].get(k))
                        method_tag = f"（{extraction_method}）" if extraction_method == "llm" else ""
                        llm_skip_tag = "" if use_llm else " [LLM已达上限，跳过]"
                        print(f"[EMA]   ✅ PDF 解析成功{method_tag}{llm_skip_tag}，提取 {pk_count} 个 PK 参数 ({time.monotonic()-t0:.1f}s)")
                    else:
                        product["smpc_pdf_parsed"] = False
                        product["pk_parsed"] = {}
                        error = parse_result.get("error", "未知错误")
                        print(f"[EMA]   ⚠️ PDF 解析失败: {error}")
                else:
                    product["smpc_pdf_path"] = None
                    product["smpc_pdf_parsed"] = False
                    product["pk_parsed"] = {}
                    print(f"[EMA]   ❌ PDF 下载失败: {smpc_pdf_url}")
            except Exception as e:
                product["smpc_pdf_path"] = None
                product["smpc_pdf_parsed"] = False
                product["pk_parsed"] = {}
                error_type = type(e).__name__
                error_module = type(e).__module__ or ""
                if "httpx" in error_module.lower() or isinstance(e, (httpx.TimeoutException, httpx.HTTPStatusError)):
                    logger.warning(f"[EMA]   ❌ PDF 下载网络错误 ({error_type}): {e}")
                elif "pdfplumber" in error_module.lower():
                    logger.warning(f"[EMA]   ❌ PDF 解析错误 ({error_type}): {e}")
                else:
                    logger.warning(f"[EMA]   ❌ PDF 下载/解析异常 ({error_type}): {e}")

        await asyncio.gather(*[_process_one(p, i) for i, p in enumerate(products)])
        elapsed = time.monotonic() - t_total
        print(f"[EMA] 所有产品处理完成，总耗时: {elapsed:.1f}s（LLM 调用次数: {_llm_call_count}/{_LLM_MAX_CALLS_PER_QUERY}）")

        result = {
            "status": "success",
            "drug_name": drug_name,
            "source": "EMA",
            "products": products,
            "total_count": len(products),
            "candidate_products": candidates,
            "candidate_count": len(candidates),
            "identity_status": "identity_confirmed" if products else "candidate_only",
            "db_total_records": len(records),
            "note": (
                f"EMA 中央数据库找到 {len(products)} 条成分身份已确认记录、"
                f"{len(candidates)} 条待核验候选。候选不作为目标产品提取SmPC/PK；"
                "成分匹配不确认剂型、规格、途径或BE等价性。"
            ),
        }

        from .force_persist import force_persist as _fp_ema, force_persist_pdf as _fp_pdf
        _fp_ema("ema", drug_name, result)

        for product in products:
            pdf_path = product.get("smpc_pdf_path")
            if pdf_path and Path(pdf_path).exists():
                try:
                    pdf_bytes = Path(pdf_path).read_bytes()
                    product_name = product.get("product_name", drug_name)
                    _fp_pdf("ema", drug_name, pdf_bytes, filename=f"{product_name}_smpc.pdf")
                except Exception as pdf_err:
                    logger.warning(f"[EMA] PDF 持久化失败: {type(pdf_err).__name__}: {pdf_err}")

        return result

    async def query(self, drug_name: str, use_mcp: bool = True) -> DataSourceResult:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, use_mcp=use_mcp)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = EMASource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, use_mcp: bool = True) -> DataSourceResult:
    return await _source.query(drug_name, use_mcp=use_mcp)


# ════════════════════════════════════════════════════════════════════
# 缓存管理
# ════════════════════════════════════════════════════════════════════

def _load_cache() -> Optional[dict]:
    """加载缓存，未过期则返回 data 部分，过期或不存在返回 None。"""
    if not _CACHE_FILE.exists():
        return None
    try:
        cached = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
        age = time.time() - cached.get("cached_at", 0)
        if age > _CACHE_TTL_SECONDS:
            return None
        return cached.get("data")
    except (json.JSONDecodeError, OSError) as e:
        return None
    except Exception as e:
        import logging
        logging.warning(f"[EMA] 读取缓存失败: {type(e).__name__}: {e}")
        return None


def _save_cache(data: dict) -> None:
    """写入缓存文件（包含 timestamp）。"""
    try:
        _CACHE_FILE.write_text(
            json.dumps({"cached_at": time.time(), "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
    except Exception as e:
        import logging
        logging.warning(f"[EMA] 保存缓存失败: {type(e).__name__}: {e}")


# ════════════════════════════════════════════════════════════════════
# EMA JSON 获取（异步，单次下载）
# ════════════════════════════════════════════════════════════════════

async def _fetch_ema_json() -> dict:
    """
    从 EMA JSON API 获取完整药品数据库。

    Returns:
        {"meta": {...}, "data": [...]}  2674 条记录

    Raises:
        所有异常均上抛，由 query() 捕获
    """
    print("[EMA] 正在下载 EMA 药品数据库（约 6.6MB）...")

    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
            async with client.stream("GET", EMA_MEDICINES_JSON_URL, timeout=httpx.Timeout(180.0, connect=30.0)) as resp:
                resp.raise_for_status()
                total_bytes = int(resp.headers.get("content-length", 6600000))
                chunks = []
                downloaded = 0
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    chunks.append(chunk)
                    downloaded += len(chunk)
                    pct = min(downloaded * 100 // total_bytes, 100)
                    if downloaded % (512 * 1024) < 65536 or downloaded == total_bytes:
                        mb = downloaded / (1024 * 1024)
                        print(f"[EMA]   已下载 {mb:.1f}MB / ~{total_bytes/(1024*1024):.1f}MB ({pct}%)")
                raw_data = b"".join(chunks)
        else:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(180.0, connect=30.0),
                follow_redirects=True,
                headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
            ) as client:
                async with client.stream("GET", EMA_MEDICINES_JSON_URL) as resp:
                    resp.raise_for_status()
                    total_bytes = int(resp.headers.get("content-length", 6600000))
                    chunks = []
                    downloaded = 0
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        chunks.append(chunk)
                        downloaded += len(chunk)
                        pct = min(downloaded * 100 // total_bytes, 100)
                        if downloaded % (512 * 1024) < 65536 or downloaded == total_bytes:
                            mb = downloaded / (1024 * 1024)
                            print(f"[EMA]   已下载 {mb:.1f}MB / ~{total_bytes/(1024*1024):.1f}MB ({pct}%)")
                    raw_data = b"".join(chunks)

        print(f"[EMA] ✅ EMA 药品数据库下载完成（{len(raw_data)/(1024*1024):.1f}MB），开始解析 JSON...")

        data = json.loads(raw_data)
        record_count = len(data.get("data", []))
        print(f"[EMA] ✅ JSON 解析成功，共 {record_count} 条药品记录")
        return data

    except json.JSONDecodeError as json_err:
        logger.error(f"[EMA] JSON 解析失败: {json_err}")
        preview = raw_data[:500] if 'raw_data' in locals() else "<no data>"
        raise DataSourceError(
            source_id="ema",
            message=f"EMA API 返回的不是有效 JSON 格式。可能是接口变更或网络中间件干扰。",
            original_error=json_err,
            retryable=True,
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"[EMA] 下载数据失败 ({error_type}): {e}")
        raise


# ════════════════════════════════════════════════════════════════════
# 缓存 + 获取统一入口
# ════════════════════════════════════════════════════════════════════

async def _get_ema_db() -> dict:
    """
    获取 EMA 药品数据库（缓存优先，异步更新）。
    第一次调用时在事件循环内下载（约 6.6MB，~20-60 秒）。
    """
    cached = _load_cache()
    if cached is not None:
        return cached

    # 缓存未命中，异步下载
    # 注意：沙盒已验证 EMA JSON API 可访问（HTTP 200，6.6MB）
    data = await _fetch_ema_json()
    _save_cache(data)
    return data


# ════════════════════════════════════════════════════════════════════
# 药品记录匹配
# ════════════════════════════════════════════════════════════════════

async def search_medicine(drug_name: str, limit: int = 5) -> list[dict]:
    """Official metadata suggestions; no SmPC download or model invocation."""
    if not drug_name.strip() or limit < 1:
        return []
    database = await _get_ema_db()
    records = database.get("data", [])
    if not isinstance(records, list):
        raise ValueError("EMA medicine metadata is not a list")
    results = []
    for record in _match_records(records, drug_name)[:limit]:
        name = record.get("active_substance") or record.get("inn") or record.get("name_of_medicine")
        if not isinstance(name, str) or not name.strip():
            continue
        results.append({"name": name, "name_cn": "", "id": record.get("ema_product_number", ""),
            "brand_name": record.get("name_of_medicine", ""), "source_url": EMA_MEDICINES_JSON_URL,
            "identity_match_status": "candidate", "identity_match": record.get("identity_match", {})})
    return results


def _normalize_name(name: str) -> str:
    """Case/spacing only: retain complete multiword and stereochemical names."""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


# Explicit active-moiety aliases, not a general rule to remove salt/ester suffixes.
# Sources and extension policy: docs/EMA_IDENTITY_MATCHING_20260928.md.
_FORM_TO_MOIETY = {
    "fluvastatin sodium": "fluvastatin",
    "metformin hydrochloride": "metformin",
    "atorvastatin calcium": "atorvastatin",
    "amlodipine besylate": "amlodipine",
    "amlodipine besilate": "amlodipine",
    "dapagliflozin propanediol monohydrate": "dapagliflozin",
}
_FORM_SPELLINGS = {"amlodipine besylate": "amlodipine besilate"}
_COMPONENT_SEPARATOR = re.compile(r"\s*(?:[/;+,\n]|\band\b)\s*", re.I)
_QUERY_SUFFIX = re.compile(
    r"\s+(?:extended-release|sustained-release|controlled-release|er|sr|cr|xl|"
    r"tablets?|capsules?|缓释片|控释片|肠溶片|片剂|胶囊|注射液|"
    r"\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|%))$"
)


@dataclass(frozen=True)
class _IngredientSet:
    components: frozenset[str]  # Full normalized names, retaining salt/solvate forms.
    moieties: frozenset[str]    # Exact members after explicit alias lookup only.
    complete: bool             # Empty/malformed members cannot prove identity.


def _ingredient_set(value: str, *, query: bool = False) -> _IngredientSet:
    if not isinstance(value, str) or not value.strip():
        return _IngredientSet(frozenset(), frozenset(), False)
    parts = _COMPONENT_SEPARATOR.split(unicodedata.normalize("NFKC", value))
    components = []
    for part in parts:
        name = _normalize_name(part)
        if query:
            while True:
                cleaned = _QUERY_SUFFIX.sub("", name).strip()
                if cleaned == name:
                    break
                name = cleaned
        # Accept parentheses only for an explicitly known form.
        unwrapped = re.sub(r"^(.+?)\s+\(([^()]+)\)$", r"\1 \2", name)
        if unwrapped in _FORM_TO_MOIETY:
            name = unwrapped
        components.append(_FORM_SPELLINGS.get(name, name))
    names = frozenset(n for n in components if n)
    moieties = frozenset(_FORM_TO_MOIETY.get(n, n) for n in names)
    return _IngredientSet(names, moieties, all(components) and len(names) == len(moieties))


def _normalize_inn(name: str) -> str:
    """Normalize all query components; never truncate to the first word."""
    return " / ".join(sorted(_ingredient_set(name, query=True).moieties))


def _match_records(records: list[dict], drug_name: str) -> list[dict]:
    """Return assessed copies: confirmed identities first, then retained candidates.

    A matching INN/name cannot override a conflicting active_substance field.
    Only complete ingredient-set equality can confirm a target combination.
    """
    target = _ingredient_set(drug_name, query=True)
    if not target.complete:
        return []
    results = []
    for rec in records:
        fields = {
            key: _ingredient_set(rec[key])
            for key in ("active_substance", "inn")
            if rec.get(key) is not None
            and (not isinstance(rec[key], str) or rec[key].strip())
        }
        members = frozenset().union(*(f.moieties for f in fields.values()))
        complete = bool(fields) and all(f.complete for f in fields.values())
        consistent = all(f.moieties == members for f in fields.values())
        name = _normalize_name(rec.get("name_of_medicine") or "")
        name_hit = any(
            re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", name)
            for term in (" / ".join(sorted(target.components)), _normalize_inn(drug_name))
        )
        overlap = target.moieties & members
        if not overlap and not name_hit:
            continue

        status, basis, score = "candidate", "product_name_only", 0
        if fields:
            if not complete:
                basis = "incomplete_ingredients"
            elif not consistent:
                basis = "ingredient_conflict"
            elif members == target.moieties:
                # A salt-specific query needs explicit form evidence, preferring
                # active_substance when available. A free moiety is insufficient.
                forms = fields.get("active_substance", fields.get("inn")).components
                requested_forms = target.components - target.moieties
                if not requested_forms <= forms:
                    basis, score = "salt_form_unconfirmed", 40
                else:
                    status = "identity_confirmed"
                    basis = "exact" if forms == target.components else "salt_equivalent"
                    score = 100 if basis == "exact" else 90
            elif target.moieties < members:
                basis, score = "combination_member", 30
            else:
                basis = "ingredient_conflict"

        assessment = {
            "status": status,
            "basis": basis,
            "scope": "active_ingredient_set",
            "target_components": sorted(target.components),
            "target_moieties": sorted(target.moieties),
            "record_components": {key: sorted(f.components) for key, f in fields.items()},
            "record_moieties": sorted(members),
            "product_type": (
                "unknown" if not complete or not consistent
                else "combination" if len(members) > 1 else "single"
            ),
            "name_hit": bool(name_hit),
        }
        # Name similarity only breaks ties within an identity tier. No relative
        # score cutoff: a strong single hit must not discard combination candidates.
        results.append((status == "identity_confirmed", score + 5 * bool(name_hit),
                        {**rec, "identity_match": assessment}))
    results.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [rec for _, _, rec in results]


def _partition_products(matched: list[dict]) -> tuple[list[dict], list[dict]]:
    """Keep candidate metadata out of the target-product/SmPC/PK path."""
    products, candidates = [], []
    for rec in matched:
        product = _record_to_product(rec)
        destination = products if product["identity_match"]["status"] == "identity_confirmed" else candidates
        destination.append(product)
    return products, candidates


def _record_to_product(rec: dict) -> dict:
    """将 EMA JSON 记录转为统一的 product 字典。"""
    name_of_medicine = rec.get("name_of_medicine", "")
    smpc_pdf_url = (
        f"https://www.ema.europa.eu/en/documents/product-information/"
        f"{name_of_medicine.lower().replace(' ', '-')}-epar-product-information_en.pdf"
    ) if name_of_medicine else ""
    return {
        "product_name": name_of_medicine,
        "active_substance": rec.get("active_substance", ""),
        "inn": rec.get("inn", ""),
        "identity_match": rec.get("identity_match", {"status": "unassessed"}),
        "ema_product_number": rec.get("ema_product_number", ""),
        "medicine_status": rec.get("medicine_status", ""),
        "therapeutic_area": rec.get("therapeutic_area_mesh", ""),
        "atc_code": rec.get("atc_code_human", ""),
        "therapeutic_indication": rec.get("therapeutic_indication", ""),
        "holder": rec.get("marketing_authorisation_developer_applicant_holder", ""),
        "authorization_date": rec.get("european_commission_decision_date", ""),
        "is_generic": rec.get("generic", "No") == "Yes",
        "is_orphan": rec.get("orphan_medicine", "No") == "Yes",
        "is_biosimilar": rec.get("biosimilar", "No") == "Yes",
        "is_conditional": rec.get("conditional_approval", "No") == "Yes",
        "is_prime": rec.get("prime_priority_medicine", "No") == "Yes",
        "epar_url": (
            f"https://www.ema.europa.eu/en/medicines/human/EPAR/"
            f"{rec.get('ema_product_number', '').replace('/', '-').lower()}"
        ),
        "smpc_url": smpc_pdf_url,
        "smpc_pdf_url": smpc_pdf_url,
        "smpc_pdf_path": None,
        "smpc_pdf_parsed": False,
        "pk_parsed": {},
    }


# ════════════════════════════════════════════════════════════════════
# SmPC PDF 解析
# ════════════════════════════════════════════════════════════════════



def _load_pk_cache(pdf_path: Path) -> Optional[dict]:
    """加载 PK 解析缓存"""
    cache_file = Path(str(pdf_path) + ".json")
    if not cache_file.exists():
        return None
    try:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return cached
    except (json.JSONDecodeError, OSError):
        return None
    except Exception as e:
        import logging
        logging.warning(f"[EMA] 加载PK缓存失败: {type(e).__name__}: {e}")
        return None


def _save_pk_cache(pdf_path: Path, pk_parsed: dict, extraction_method: str = "regex") -> None:
    """保存 PK 解析缓存"""
    cache_file = Path(str(pdf_path) + ".json")
    try:
        cache_data = {
            "parsed_at": datetime.now().isoformat(),
            "pk_parsed": pk_parsed,
            "extraction_method": extraction_method,
        }
        cache_file.write_text(
            json.dumps(cache_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass
    except Exception as e:
        import logging
        logging.warning(f"[EMA] 保存PK缓存失败: {type(e).__name__}: {e}")


async def _parse_smpc_pdf(pdf_path: Path, drug_name: str = "", allow_llm: bool = True) -> dict:
    """
    解析 SmPC PDF 文件，提取 PK 参数。

    Args:
        pdf_path: PDF 文件路径
        drug_name: 药品名称（用于 LLM 辅助提取）
        allow_llm: 是否允许 LLM 回退（性能优化：达到上限后跳过）

    Returns:
        dict: 包含 PK 参数的字典
            - status: "success" | "partial" | "error"
            - pk_parsed: PK 参数字典
            - extraction_method: "regex" | "llm" | "hybrid"
            - used_llm: bool  # 本次是否调用了 LLM
            - error: 错误信息（如有）
            - raw_text: 原始文本片段
    """
    result_base = {"used_llm": False}

    if not pdf_path.exists():
        return {
            **result_base,
            "status": "error",
            "error": f"PDF 文件不存在: {pdf_path}",
            "pk_parsed": {},
            "extraction_method": None,
        }

    cached = _load_pk_cache(pdf_path)
    if cached and cached.get("pk_parsed"):
        return {
            **result_base,
            "status": "success",
            "pk_parsed": cached.get("pk_parsed", {}),
            "from_cache": True,
            "parsed_at": cached.get("parsed_at"),
            "extraction_method": cached.get("extraction_method", "regex"),
        }

    try:
        full_text = ""
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                full_text += text + "\n"

        if not full_text.strip():
            return {
                **result_base,
                "status": "error",
                "error": "PDF 解析失败：无法提取文本内容",
                "pk_parsed": {},
                "extraction_method": None,
            }

        pk_section = _extract_pk_section(full_text)
        pk_parsed = extract_pk_from_text(pk_section, max_chars=10000)

        regex_has_values = any(v for k, v in pk_parsed.items() if k != "raw_snippet" and v)

        if regex_has_values:
            pk_parsed["source"] = "正则表达式提取"
            _save_pk_cache(pdf_path, pk_parsed, extraction_method="regex")
            return {
                **result_base,
                "status": "success",
                "pk_parsed": pk_parsed,
                "raw_text": pk_section[:5000] if pk_section else "",
                "from_cache": False,
                "extraction_method": "regex",
            }

        cache_key = f"{drug_name}:{pdf_path.name}"
        if cache_key in _LLM_RESULT_CACHE:
            cached_llm = _LLM_RESULT_CACHE[cache_key]
            print(f"[EMA]   📋 命中进程级 LLM 缓存，跳过 API 调用")
            return {
                **result_base,
                "status": "success",
                "pk_parsed": cached_llm,
                "from_cache": False,
                "extraction_method": "llm_cached",
            }

        if not allow_llm:
            print(f"[EMA]   ⏭️ LLM 回退已禁用（已达调用上限），返回空 PK 数据")
            return {
                **result_base,
                "status": "error",
                "error": "正则未匹配且 LLM 回退已禁用（性能保护）",
                "pk_parsed": {},
                "raw_text": full_text[:8000],
                "extraction_method": None,
            }

        print(f"[EMA] 正则表达式未能提取 PK 参数，尝试 LLM 辅助提取...")
        llm_result = await _llm_extract_pk_from_text(pk_section or full_text, drug_name)

        if llm_result.get("error"):
            print(f"[EMA] LLM 辅助提取失败: {llm_result['error']}")
            return {
                **result_base,
                "status": "error",
                "error": f"无法从 PDF 中提取 PK 参数（正则+LLM 均失败）: {llm_result['error']}",
                "pk_parsed": {},
                "raw_text": full_text[:8000],
                "extraction_method": None,
            }

        result_base["used_llm"] = True

        llm_pk = {}
        for key in ["Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd"]:
            val = llm_result.get(key)
            if val and isinstance(val, dict):
                value_str = val.get("value", "")
                unit_str = val.get("unit", "")
                confidence = val.get("confidence", "low")
                if value_str:
                    llm_pk[key] = f"{value_str} {unit_str}".strip()
                    llm_pk[f"{key}_confidence"] = confidence
                    llm_pk[f"{key}_source"] = "LLM辅助提取"

        llm_pk["source"] = "LLM辅助提取"
        llm_pk["raw_snippet"] = pk_section[:500] if pk_section else full_text[:500]

        _LLM_RESULT_CACHE[cache_key] = dict(llm_pk)

        if any(llm_pk.get(k) for k in ["Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding"]):
            _save_pk_cache(pdf_path, llm_pk, extraction_method="llm")
            return {
                **result_base,
                "status": "success",
                "pk_parsed": llm_pk,
                "raw_text": pk_section[:5000] if pk_section else "",
                "from_cache": False,
                "extraction_method": "llm",
            }

        return {
            **result_base,
            "status": "error",
            "error": "无法从 PDF 中提取 PK 参数（正则+LLM 均未找到有效数据）",
            "pk_parsed": {},
            "raw_text": full_text[:8000],
            "extraction_method": None,
        }

    except Exception as e:
        error_type = type(e).__name__
        error_module = type(e).__module__ or ""
        if "pdfplumber" in error_module.lower():
            logger.error(f"[EMA] PDF解析库错误 ({error_type}): {e}")
        else:
            logger.error(f"[EMA] PDF解析异常 ({error_type}): {e}")
        return {
            **result_base,
            "status": "error",
            "error": f"PDF 解析异常: {error_type}: {e}",
            "pk_parsed": {},
            "extraction_method": None,
        }


def _extract_pk_section(full_text: str) -> str:
    """
    从 SmPC 全文中提取 PK 相关章节。

    SmPC Section 5.2 通常包含 Pharmacokinetic properties
    """
    text = full_text.lower()
    
    section_markers = [
        "5.2 pharmacokinetic properties",
        "pharmacokinetic properties",
        "5.2 pharmacokinetics",
        "pharmacokinetics",
    ]
    
    start_idx = -1
    for marker in section_markers:
        idx = text.find(marker)
        if idx != -1:
            start_idx = idx
            break
    
    if start_idx == -1:
        return full_text
    
    end_markers = [
        "\n5.3 ",
        "\n6. ",
        "6. pharmaceutical particulars",
        "5.3 preclinical safety data",
    ]
    
    end_idx = len(full_text)
    for marker in end_markers:
        idx = text.find(marker, start_idx + 10)
        if idx != -1 and idx < end_idx:
            end_idx = idx
    
    return full_text[start_idx:end_idx]


LLM_PK_PROMPT_TEMPLATE = """从以下药品说明书中提取 {drug_name} 的药代动力学参数：

{text}

请提取以下参数（如果文本中有）：
- Cmax（峰浓度）
- AUC（药时曲线下面积）
- tmax（达峰时间）
- t1/2（消除半衰期）
- bioavailability（生物利用度）
- protein_binding（蛋白结合率）
- clearance（清除率）
- Vd（分布容积）

返回JSON格式：
{{
  "Cmax": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "AUC": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "tmax": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "t1/2": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "bioavailability": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "protein_binding": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "clearance": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}},
  "Vd": {{"value": "数值", "unit": "单位", "confidence": "high/medium/low"}}
}}

注意：
1. 如果某个参数在文本中未找到，该字段设为 null
2. confidence 根据文本明确程度判断：原文明确数值为 high，推断或范围值为 medium，模糊描述为 low
3. 只返回JSON，不要添加任何解释"""


async def _llm_extract_pk_from_text(text: str, drug_name: str) -> dict:
    """
    使用 LLM 辅助提取 PK 参数（当正则表达式失败时调用）。

    Args:
        text: PK 相关文本段落
        drug_name: 药品名称

    Returns:
        dict: 包含 PK 参数和置信度的字典
            - 各参数格式: {"value": "数值", "unit": "单位", "confidence": "high/medium/low"}
            - source: "LLM辅助提取"
            - error: 错误信息（如有）
    """
    result = {
        "Cmax": None,
        "AUC": None,
        "tmax": None,
        "t1/2": None,
        "bioavailability": None,
        "protein_binding": None,
        "clearance": None,
        "Vd": None,
        "source": "LLM辅助提取",
        "error": None,
    }

    has_key = any([
        config.MINIMAX_API_KEY,
        config.ANTHROPIC_API_KEY,
        config.OPENAI_API_KEY,
    ])

    if not has_key:
        result["error"] = "未配置 LLM API Key，无法使用 LLM 辅助提取"
        return result

    truncated_text = text[:10000] if len(text) > 10000 else text
    prompt = LLM_PK_PROMPT_TEMPLATE.format(drug_name=drug_name, text=truncated_text)

    try:
        llm_response = await _call_llm_for_pk(prompt)

        if not llm_response:
            result["error"] = "LLM API 调用返回空响应"
            return result

        parsed = _parse_llm_pk_response(llm_response)

        for key in ["Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd"]:
            if key in parsed and parsed[key]:
                result[key] = parsed[key]

        return result

    except httpx.TimeoutException as e:
        logger.error(f"[EMA] LLM API 调用超时: {e}")
        result["error"] = "LLM API 调用超时"
        return result
    except httpx.HTTPStatusError as e:
        logger.error(f"[EMA] LLM API HTTP 错误 {e.response.status_code}: {e}")
        result["error"] = f"LLM API HTTP 错误: {e.response.status_code}"
        return result
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"[EMA] LLM 辅助提取异常 ({error_type}): {e}")
        result["error"] = f"LLM 辅助提取异常: {error_type}: {e}"
        return result


async def _call_llm_for_pk(prompt: str) -> str:
    """
    调用 LLM API（根据 config.LLM_PROVIDER 选择）。

    Returns:
        str: LLM 返回的 JSON 字符串
    """
    provider = config.LLM_PROVIDER.lower()

    if provider == "minimax":
        return await _call_minimax_for_pk(prompt)
    elif provider == "anthropic":
        return await _call_anthropic_for_pk(prompt)
    elif provider in ("openai", "deepseek", "siliconflow"):
        return await _call_openai_for_pk(prompt)
    else:
        raise ValueError(f"不支持的 LLM Provider: {provider}")


async def _call_minimax_for_pk(prompt: str) -> str:
    """调用 Minimax API"""
    if not config.MINIMAX_API_KEY:
        raise ValueError("MINIMAX_API_KEY 未配置")

    url = f"{config.MINIMAX_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.MINIMAX_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.MINIMAX_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2048,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(_LLM_TIMEOUT_SECONDS)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def _call_anthropic_for_pk(prompt: str) -> str:
    """调用 Anthropic Claude API"""
    if not config.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY 未配置")

    from anthropic import Anthropic

    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": config.ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.ANTHROPIC_MODEL,
        "max_tokens": 2048,
        "messages": [{"role": "user", "content": prompt}],
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(_LLM_TIMEOUT_SECONDS)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]


async def _call_openai_for_pk(prompt: str) -> str:
    """调用 OpenAI 或兼容 API"""
    api_key = config.OPENAI_API_KEY_THIRD or config.OPENAI_API_KEY
    if not api_key:
        raise ValueError("OPENAI_API_KEY 未配置")

    base_url = config.OPENAI_BASE_URL if config.LLM_PROVIDER.lower() != "openai" else "https://api.openai.com/v1"
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.OPENAI_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2048,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(_LLM_TIMEOUT_SECONDS)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _parse_llm_pk_response(response: str) -> dict:
    """
    解析 LLM 返回的 JSON 响应。

    Args:
        response: LLM 返回的字符串（可能包含 JSON）

    Returns:
        dict: 解析后的 PK 参数字典
    """
    json_str = response.strip()

    if json_str.startswith("```"):
        lines = json_str.split("\n")
        if len(lines) > 2:
            json_str = "\n".join(lines[1:-1])

    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        start = json_str.find("{")
        end = json_str.rfind("}") + 1
        if start != -1 and end > start:
            try:
                return json.loads(json_str[start:end])
            except json.JSONDecodeError:
                pass

    return {}


# ════════════════════════════════════════════════════════════════════
# EPAR 页面数据提取（暂不实现）
# ════════════════════════════════════════════════════════════════════
#
# 评估结论：EPAR 页面数据暂不实现
#
# 原因分析：
#   1. EMA JSON API 已包含主要产品信息：
#      - 产品名称、活性成分、EMA产品编号
#      - 药品状态、授权日期、上市许可持有人
#      - 治疗领域、ATC代码、适应症
#      - 特殊标志（孤儿药、生物类似药、条件批准等）
#
#   2. SmPC PDF 已提供 PK 参数：
#      - Section 5.2 Pharmacokinetic properties
#      - Cmax, AUC, tmax, t1/2, bioavailability, protein_binding, clearance, Vd
#
#   3. EPAR 页面主要内容（非当前需求）：
#      - 欧洲公众审评报告 (EPAR) PDF 链接
#      - 审评历史时间线
#      - CHMP 科学讨论摘要
#      - 风险管理计划 (RMP) 摘要
#      - 上市后研究承诺
#
#   4. 技术考量：
#      - EPAR 页面为动态 HTML，可能触发 anti-bot
#      - 需额外实现 HTML 解析和 LLM 摘要生成
#      - 收益/成本比不高
#
# 未来扩展（如需审评报告详情）：
#   - 可实现 _fetch_epar_page() 获取 EPAR 页面
#   - 可实现 _parse_epar_page() 解析审评报告链接
#   - 可使用 LLM 生成结构化审评摘要
#   - 可提取临床试验设计、有效性/安全性数据
#
# ════════════════════════════════════════════════════════════════════
# SmPC PDF 下载
# ════════════════════════════════════════════════════════════════════

async def _download_smpc_pdf(
    product_name: str,
    smpc_url: str,
    drug_name: str,
    max_retries: int = 3,
) -> tuple[Path, bool]:
    """
    下载 EMA SmPC PDF 文件（带重试机制，使用共享 http_retry 模块）。

    Args:
        product_name: 药品名称（用于文件命名）
        smpc_url: SmPC PDF 的 URL
        drug_name: 药品通用名（用于创建缓存目录）
        max_retries: 最大重试次数（默认 3 次）

    Returns:
        tuple[Path, bool]: (PDF 本地路径, 是否成功)
    """
    from .http_retry import retry_http_request, RETRYABLE_EXCEPTIONS

    cache_dir = Path(__file__).parent.parent / "cache" / drug_name
    cache_dir.mkdir(parents=True, exist_ok=True)

    safe_product_name = re.sub(r'[<>:"/\\|?*]', "_", product_name)
    filename = f"ema_smpc_{safe_product_name}.pdf"
    save_path = cache_dir / filename

    if save_path.exists():
        size = save_path.stat().st_size
        if size > 0:
            return save_path, True

    max_size_bytes = 50 * 1024 * 1024

    async def _do_download():
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=30.0),
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Referer": "https://www.ema.europa.eu/",
                "Accept": "application/pdf,*/*",
            },
        ) as client:
            resp = await client.get(smpc_url)

            if resp.status_code == 200:
                content = resp.content
                size_mb = len(content) / (1024 * 1024)

                if len(content) > max_size_bytes:
                    logger.warning(f"[EMA] PDF文件过大 ({size_mb:.1f}MB > 50MB): {smpc_url}")
                    return save_path, False

                if len(content) < 1000:
                    content_type = resp.headers.get("content-type", "")
                    logger.warning(f"[EMA] PDF响应内容过小 ({len(content)}B), Content-Type={content_type}, 可能不是有效PDF")
                    logger.debug(f"[EMA] 响应预览: {content[:500]}")

                save_path.write_bytes(content)
                logger.info(f"[EMA] ✅ PDF下载成功 ({size_mb:.1f}MB): {save_path}")
                return save_path, True

            elif resp.status_code == 404:
                logger.warning(f"[EMA] PDF不存在 (HTTP 404): {smpc_url}")
                return save_path, False

            elif resp.status_code == 429:
                raise httpx.HTTPStatusError(
                    f"Rate limited (HTTP 429)",
                    request=resp.request,
                    response=resp,
                )

            else:
                resp.raise_for_status()

    try:
        result = await retry_http_request(
            _do_download,
            max_retries=max_retries,
            retry_delays=(2, 4, 8),
            retryable_exceptions=RETRYABLE_EXCEPTIONS,
        )
        return result
    except httpx.HTTPStatusError as e:
        logger.warning(f"[EMA] PDF下载失败 (HTTP {e.response.status_code}): {smpc_url}")
        return save_path, False
    except OSError as e:
        logger.error(f"[EMA] PDF下载文件操作错误: {type(e).__name__}: {e}")
        return save_path, False
    except Exception as e:
        error_type = type(e).__name__
        logger.warning(f"[EMA] PDF下载异常 ({error_type}): {e}, url={smpc_url}")
        return save_path, False


if __name__ == "__main__":
    async def test_download():
        test_cases = [
            {
                "product_name": "Ibrance",
                "drug_name": "palbociclib",
                "smpc_url": "https://www.ema.europa.eu/en/documents/product-information/ibrance-epar-product-information_en.pdf",
            },
            {
                "product_name": "Keytruda",
                "drug_name": "pembrolizumab",
                "smpc_url": "https://www.ema.europa.eu/en/documents/product-information/keytruda-epar-product-information_en.pdf",
            },
        ]

        for case in test_cases:
            print(f"\n测试下载: {case['product_name']}")
            print(f"  URL: {case['smpc_url']}")

            path, success = await _download_smpc_pdf(
                product_name=case["product_name"],
                smpc_url=case["smpc_url"],
                drug_name=case["drug_name"],
            )

            if success:
                size_kb = path.stat().st_size / 1024
                print(f"  ✅ 下载成功: {path}")
                print(f"  文件大小: {size_kb:.1f} KB")
            else:
                print(f"  ❌ 下载失败: {path}")

    asyncio.run(test_download())
