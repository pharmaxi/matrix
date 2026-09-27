"""
sources/base.py
==================== 【模块化架构核心】====================
所有数据源模块的统一接口规范（Contract Interface）
所有模块必须实现以下两个方法：
  1. query(drug_name) / check_low_risk(drug_name) / search(drug_name) 等
  2. get_source_name() -> str

【接口原则】
  ✅ 一律返回 dict（禁止抛出异常，统一记录在 status）
  ✅ dict 顶层必须有 status 字段
  ✅ 每个模块的 query/check_low_risk 等方法为 async def
  ✅ 不在模块内部处理其他模块的数据

【status 规范】
  success     → 查询成功，有数据
  not_found  → 查询成功，无数据（明确结论，非失败）
  error       → 查询失败（网络、参数、超时等）

【统一返回字段】（所有模块必须包含）
  - status: str
  - drug_name: str
  - source: str（数据源名称，如 'FDA'）

【额外字段】（各模块自定义）
  - FDA：brand_name / generic_name / manufacturer / pk_parameters / adverse_reactions 等
  - PubMed：articles[] / count
  - ICH：is_low_risk / bcs_class / confidence 等
  - EMA：products[] / status

【调用示例】
  from sources.fda_drugs import query as fda_query
  result = await fda_query("empagliflozin")
  assert result["status"] in ("success", "not_found", "error")
"""

import logging

from abc import ABC, abstractmethod
from typing import TypedDict

_logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────
# 统一错误类型（供外部判断，不在模块内抛出）
# ──────────────────────────────────────────────────────────

class DataSourceError(Exception):
    """数据源查询失败的异常类型（仅在真正无法返回结果时抛出）"""
    def __init__(self, source: str, reason: str):
        self.source = source
        self.reason = reason
        super().__init__(f"[{source}] {reason}")


# ──────────────────────────────────────────────────────────
# TypedDict 规范（所有数据源模块的返回类型）
# ──────────────────────────────────────────────────────────

class DataSourceResult(TypedDict, total=False):
    """
    所有数据源模块的统一返回格式。

    所有模块必须包含顶层字段：status / drug_name / source
    其余字段由各模块自行定义。
    """

    # ── 顶层必含字段 ──────────────────────────────
    status: str           # "success" | "not_found" | "error"
    drug_name: str        # 查询的药名（英文通用名）
    source: str          # 数据源名称，如 "FDA"、"PubMed"

    # ── 通用可选字段 ──────────────────────────────
    note: str | None     # 状态说明（如错误原因、降级说明）
    error_detail: str | None  # 错误详情（error 时填入）
    cached: bool | None   # 是否来自缓存
    query_time: str | None  # ISO 时间戳（查询时间）


class FDADataSourceResult(DataSourceResult, total=False):
    """FDA openFDA 返回格式"""
    # ── 完整产品列表（按申请人/NDA 分组，含所有规格）───
    products: list[dict]     # 每条记录含 brand_name/ndc_codes/application_number 等
    # ── 主记录字段（PK 最丰富的那条）────────────────
    brand_name: str
    generic_name: str
    manufacturer: str
    application_number: str
    dosage_form: str
    route: str
    pk_parameters: str
    pk_parsed: dict
    bioavailability: str
    adverse_reactions: str
    indications: str
    drug_interactions: str
    pregnancy: str
    pediatric_use: str
    geriatric_use: str
    clinical_pharmacology: str
    openfda_url: str


class PubMedDataSourceResult(DataSourceResult, total=False):
    """PubMed 返回格式"""
    articles: list[dict]   # [{title, year, journal, pmid, doi, url}]
    count: int             # 总文献数


class ICHM13ADataSourceResult(DataSourceResult, total=False):
    """ICH M13A 返回格式"""
    is_low_risk: bool | None
    is_bcs_1_or_3: bool | None
    bcs_class: str           # "I" | "III" | "unknown"
    confidence: str           # "high" | "medium" | "low"
    context: str              # 药品名出现的上下文
    note: str
    source_url: str
    extracted_length: int


# ──────────────────────────────────────────────────────────
# 抽象基类（推荐但非强制继承）
# 用于 IDE 类型推断和文档约束
# ──────────────────────────────────────────────────────────

class BaseDataSource(ABC):
    """
    数据源模块的抽象基类（增强版，含模板方法和中间件钩子）。

    所有数据源模块应当：
      1. 实现 async def _do_query(drug_name: str) -> DataSourceResult
      2. 实现 def get_source_name() -> str

    query() 方法为模板方法，自动执行 before/after/error 钩子。
    钩子方法可按需覆盖。
    """

    @abstractmethod
    def get_source_name(self) -> str:
        """返回数据源名称。用于日志、追踪和报告来源标注。"""
        ...

    @abstractmethod
    async def _do_query(self, drug_name: str) -> DataSourceResult:
        """
        实际查询逻辑（由子类实现）。

        Args:
            drug_name: 药品英文通用名（INN），不区分大小写

        Returns:
            DataSourceResult 字典
        """
        ...

    async def query(self, drug_name: str) -> DataSourceResult:
        """
        模板方法：自动执行 before/after/error 钩子。

        Args:
            drug_name: 药品英文通用名（INN），不区分大小写

        Returns:
            DataSourceResult 字典，status 必含：
              - "success":   查询成功，有数据
              - "not_found": 查询成功，无数据（明确结论，非失败）
              - "error":     查询失败（网络/参数/超时等）

        Note:
            禁止抛出异常。所有异常必须捕获并写入 status="error"。
        """
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)

    def before_query(self, drug_name: str) -> None:
        """前置钩子：日志记录。子类可覆盖以添加指标收集等。"""
        _logger.info("[%s] 开始查询: %s", self.get_source_name(), drug_name)

    def after_query(self, result: DataSourceResult) -> None:
        """后置钩子：子类可覆盖以添加持久化、缓存写入等。"""
        pass

    def on_error(self, error: Exception) -> DataSourceResult:
        """错误钩子：统一错误格式。子类可覆盖以添加告警等。"""
        _logger.error(
            "[%s] 查询失败: %s: %s",
            self.get_source_name(),
            type(error).__name__,
            error,
        )
        return {
            "status": "error",
            "drug_name": "",
            "source": self.get_source_name(),
            "error_detail": str(error),
            "note": f"{type(error).__name__}: {error}",
        }
