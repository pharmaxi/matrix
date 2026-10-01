"""
sources_data/storage_instances.py
数据源存储实例管理模块

为每个数据源创建预配置的存储管理器实例，提供：
  - 存储实例缓存与工厂函数
  - 各数据源的专用存储获取函数
  - 便捷的文件保存函数
"""

from pathlib import Path
from typing import Optional

from .storage_manager import DataSourceStorage
from .config import SOURCE_DIR_MAPPING


SOURCE_KEY_MAP = {
    "cde_reflisted": "01_cde_reflisted",
    "fda": "02_fda_drugs",
    "fda_drugs": "02_fda_drugs",
    "fda_guid": "03_fda_guidance",
    "fda_guidance": "03_fda_guidance",
    "cde_trials": "04_cde_trials",
    "cde": "04_cde_trials",
    "ema": "05_ema",
    "pmda": "06_pmda",
    "nmpa": "07_nmpa",
    "fda_review": "08_fda_review",
    "cde_yzxpj": "09_cde_yzxpj",
    "pubmed": "10_pubmed",
    "dailymed": "11_dailymed",
    "ich_m13a": "12_ich_m13a",
    "health_canada": "13_health_canada",
    "Health Canada": "13_health_canada",
}

_storage_instances: dict[str, DataSourceStorage] = {}


def get_storage(source_key: str) -> DataSourceStorage:
    """
    获取或创建数据源存储实例

    如果实例已存在，返回缓存实例；否则创建新实例并缓存。

    Args:
        source_key: 数据源键名（如 "01_cde_reflisted" 或简写 "cde_reflisted"）

    Returns:
        数据源存储管理器实例

    Raises:
        ValueError: 如果数据源键名无效
    """
    full_key = SOURCE_KEY_MAP.get(source_key, source_key)

    if full_key not in SOURCE_DIR_MAPPING:
        raise ValueError(f"未知的数据源键名: {source_key}")

    if full_key not in _storage_instances:
        source_name = SOURCE_DIR_MAPPING[full_key]
        _storage_instances[full_key] = DataSourceStorage(full_key, source_name)

    return _storage_instances[full_key]


def get_cde_reflisted_storage() -> DataSourceStorage:
    """
    获取 CDE 参比制剂目录存储

    Returns:
        CDE 参比制剂目录存储管理器实例
    """
    return get_storage("cde_reflisted")


def get_fda_drugs_storage() -> DataSourceStorage:
    """
    获取 FDA openFDA 存储

    Returns:
        FDA openFDA 存储管理器实例
    """
    return get_storage("fda_drugs")


def get_fda_guidance_storage() -> DataSourceStorage:
    """
    获取 FDA PSG 存储

    Returns:
        FDA PSG 存储管理器实例
    """
    return get_storage("fda_guidance")


def get_cde_trials_storage() -> DataSourceStorage:
    """
    获取 CDE 临床试验存储

    Returns:
        CDE 临床试验存储管理器实例
    """
    return get_storage("cde")


def get_ema_storage() -> DataSourceStorage:
    """
    获取 EMA 存储

    Returns:
        EMA 存储管理器实例
    """
    return get_storage("ema")


def get_pmda_storage() -> DataSourceStorage:
    """
    获取 PMDA 存储

    Returns:
        PMDA 存储管理器实例
    """
    return get_storage("pmda")


def get_nmpa_storage() -> DataSourceStorage:
    """
    获取 NMPA 存储

    Returns:
        NMPA 存储管理器实例
    """
    return get_storage("nmpa")


def get_fda_review_storage() -> DataSourceStorage:
    """
    获取 FDA Review 存储

    Returns:
        FDA Review 存储管理器实例
    """
    return get_storage("fda_review")


def get_cde_yzxpj_storage() -> DataSourceStorage:
    """
    获取 CDE 一致性评价存储

    Returns:
        CDE 一致性评价存储管理器实例
    """
    return get_storage("cde_yzxpj")


def get_pubmed_storage() -> DataSourceStorage:
    """
    获取 PubMed 存储

    Returns:
        PubMed 存储管理器实例
    """
    return get_storage("pubmed")


def get_dailymed_storage() -> DataSourceStorage:
    """
    获取 DailyMed 存储

    Returns:
        DailyMed 存储管理器实例
    """
    return get_storage("dailymed")


def get_ich_m13a_storage() -> DataSourceStorage:
    """
    获取 ICH M13A 存储

    Returns:
        ICH M13A 存储管理器实例
    """
    return get_storage("ich_m13a")


def save_query_result(source_key: str, drug_name: str, result: dict) -> Path:
    """
    保存查询结果到对应数据源目录

    Args:
        source_key: 数据源键名（如 "fda_drugs" 或 "02_fda_drugs"）
        drug_name: 药品名称
        result: 查询结果数据字典

    Returns:
        保存的文件路径
    """
    storage = get_storage(source_key)
    return storage.save_json(drug_name, result)


def save_pdf_file(
    source_key: str,
    drug_name: str,
    product_name: str,
    pdf_content: bytes,
    source: Optional[str] = None,
) -> Path:
    """
    保存 PDF 文件

    Args:
        source_key: 数据源键名（如 "fda_drugs" 或 "02_fda_drugs"）
        drug_name: 药品名称
        product_name: 产品名称
        pdf_content: PDF 文件内容（字节）
        source: PDF 来源标识（可选）

    Returns:
        保存的文件路径
    """
    storage = get_storage(source_key)
    return storage.save_pdf(drug_name, product_name, pdf_content, source)


def save_excel_file(source_key: str, drug_name: str, excel_content: bytes) -> Path:
    """
    保存 Excel 文件

    Args:
        source_key: 数据源键名（如 "fda_drugs" 或 "02_fda_drugs"）
        drug_name: 药品名称
        excel_content: Excel 文件内容（字节）

    Returns:
        保存的文件路径
    """
    storage = get_storage(source_key)
    return storage.save_excel(drug_name, excel_content)
