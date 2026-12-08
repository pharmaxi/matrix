"""
sources/fda_review.py
数据源：FDA Clinical Pharmacology Review
官网：https://api.fda.gov

✅ 接口规范（base.py）：
  ✅ async def query(drug_name: str) -> DataSourceResult
  ✅ def get_source_name() -> str  # 返回 "FDA Review"
  ✅ 顶层字段：status / drug_name / source

依赖：✅ 零外部依赖（纯 httpx + re）
"""

import httpx
import re
import logging
import config

from .base import BaseDataSource, DataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG

try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

FDA_REVIEW_API = "https://api.fda.gov/drug/label.json"

logger = logging.getLogger(__name__)


class FDAReviewSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FDA(Review)"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA Review",
                "error_detail": "药品名称不能为空",
                "note": "药品名称不能为空",
            }
        try:
            params = {
                "search": f'openfda.generic_name:"{drug_name.upper()}"',
                "limit": 3,
            }

            async def _fetch_fda_review_data():
                if HTTP_POOL_AVAILABLE:
                    client = await get_http_client()
                else:
                    client = httpx.AsyncClient(timeout=STANDARD_RETRY_CONFIG.timeout)

                try:
                    resp = await client.get(FDA_REVIEW_API, params=params)
                    resp.raise_for_status()
                    return resp.json()
                finally:
                    if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                        await client.aclose()

            data = await retry_http_request(
                _fetch_fda_review_data,
                max_retries=STANDARD_RETRY_CONFIG.max_retries,
                retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
            )

            results = data.get("results", [])
            if not results:
                not_found = {
                    "status": "not_found",
                    "drug_name": drug_name,
                    "source": "FDA Review",
                    "note": f"FDA Clinical Pharmacology API 未找到 '{drug_name}'",
                }
                from .force_persist import force_persist as _fp_fr_nf
                _fp_fr_nf("fda_review", drug_name, not_found)
                return not_found

            extracted = _extract_pharm_fields(results[0])
            success_result = {
                "status": "success",
                "drug_name": drug_name,
                "source": "FDA Review",
                "products": extracted,
                "note": f"FDA 临床药理审查数据（{len(results)} 条结果）",
            }
            from .force_persist import force_persist as _fp_fr_ok
            _fp_fr_ok("fda_review", drug_name, success_result)
            return success_result

        except httpx.HTTPStatusError as e:
            http_error = {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA Review",
                "error_detail": f"HTTP {e.response.status_code}",
                "note": "FDA Clinical Pharmacology API 请求失败",
            }
            from .force_persist import force_persist as _fp_fr_he
            _fp_fr_he("fda_review", drug_name, http_error)
            return http_error
        except Exception as e:
            exc_error = {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA Review",
                "error_detail": f"{type(e).__name__}: {e}",
                "note": "FDA Clinical Pharmacology 查询异常",
            }
            from .force_persist import force_persist as _fp_fr_ex
            _fp_fr_ex("fda_review", drug_name, exc_error)
            return exc_error


_source = FDAReviewSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str) -> dict:
    return await _source.query(drug_name)


def _extract_pharm_fields(raw: dict) -> dict:
    """从 FDA Label 结果中提取关键字段（含临床药理学/PK）"""
    openfda = raw.get("openfda", {})

    cp_text = ""
    pk_text = ""

    raw_cp = raw.get("clinical_pharmacology", "")
    if isinstance(raw_cp, list):
        texts = [str(p) for p in raw_cp if p]
        cp_text = " | ".join(texts)
    elif isinstance(raw_cp, str):
        cp_text = raw_cp

    if not cp_text:
        cp_text = str(raw.get("pharmacokinetics", ""))

    return {
        "brand_name": (openfda.get("brand_name") or [""])[0],
        "generic_name": (openfda.get("generic_name") or [""])[0],
        "application_number": (openfda.get("application_number") or [""])[0],
        "clinical_pharmacology": cp_text[:2000],
        "pharmacokinetics": cp_text[:2000],
        "source_url": (
            f"https://www.accessdata.fda.gov/drugsatfda_docs/nda/"
            f"{(openfda.get('application_number') or ['?'])[0]}"
        ),
    }


def _extract_pk_summary(raw: dict) -> str:
    """从 raw 结果提取 PK 信息摘要"""
    # 尝试从 clinical_pharmacology 字段提取
    cp = raw.get("clinical_pharmacology", "")
    if isinstance(cp, list):
        texts = [str(p) for p in cp if p]
        cp = " | ".join(texts)
    if not cp:
        cp = str(raw.get("pharmacokinetics", ""))
    return cp[:5000] if cp else ""
