"""
数据源模块 —— 统一导出

✅ 接口规范（base.py）：
  所有模块必须实现：
    - async def query(drug_name) -> dict（顶层字段：status / drug_name / source）
    - def get_source_name() -> str

✅ status 规范：
  success     → 查询成功，有数据
  not_found  → 查询成功，无数据（明确结论，非失败）
  error       → 查询失败（网络、参数、超时等）

⚠️ 注意：
  cde 模块依赖 playwright（需本地安装 + chromium）。
  为避免阻塞其他模块，cde 使用懒加载（__getattr__），
  只有明确访问 sources.cde 时才导入。
  main.py 中直接 import sources.cde 不受影响。
"""

from . import base

# ── 非懒加载模块（无 heavy 依赖）───────────────────
from . import fda_drugs
from . import fda_guidance
from . import fda_review
from . import dailymed
from . import ema
from . import pmda
from . import nmpa
from . import cde_yzxpj
from . import cde_reflisted
from . import pubmed
from . import health_canada
from . import ich_m13a

# ── 统一类型（供其他模块导入使用）───────────────────
from .base import (
    DataSourceResult,
    FDADataSourceResult,
    PubMedDataSourceResult,
    ICHM13ADataSourceResult,
    DataSourceError,
    BaseDataSource,
)

# ── 懒加载模块（heavy 依赖，避免阻塞其他模块）───────
# cde: Playwright（需本地安装 chromium）
# cde_pub: 旧版 httpx 降级（保留备份）
_lazy_imports = {'cde', 'cde_pub'}

__all__ = [
    # TypedDict 类型
    "DataSourceResult",
    "FDADataSourceResult",
    "PubMedDataSourceResult",
    "ICHM13ADataSourceResult",
    # 异常与基类
    "DataSourceError",
    "BaseDataSource",
    # 模块（非懒加载）
    "fda_drugs",
    "fda_guidance",
    "fda_review",
    "dailymed",
    "ema",
    "pmda",
    "nmpa",
    "cde_yzxpj",
    "cde_reflisted",
    "pubmed",
    "health_canada",
    "ich_m13a",
    # 模块（懒加载，导入时实时加载）
    "cde",
    "cde_pub",
]

def __getattr__(name):
    if name in _lazy_imports:
        import importlib
        return importlib.import_module(f'.{name}', __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
