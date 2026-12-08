"""
数据源目录配置模块
定义数据源目录映射、文件命名规范及工具函数
"""

import re
from datetime import datetime
from pathlib import Path


SOURCES_DATA_DIR = Path(__file__).parent


SOURCE_DIR_MAPPING = {
    "01_cde_reflisted": "CDE参比制剂目录",
    "02_fda_drugs": "FDA openFDA",
    "03_fda_guidance": "FDA PSG",
    "04_cde_trials": "CDE临床试验",
    "05_ema": "EMA",
    "06_pmda": "PMDA",
    "07_nmpa": "NMPA",
    "08_fda_review": "FDA Review",
    "09_cde_yzxpj": "CDE一致性评价",
    "10_pubmed": "PubMed",
    "11_dailymed": "DailyMed",
    "12_ich_m13a": "ICH M13A",
    "13_health_canada": "Health Canada",
}


TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"
JSON_FILENAME_PATTERN = "{drug_name}_{timestamp}.json"
PDF_FILENAME_PATTERN = "{drug_name}_{source}_{product_name}.pdf"
EXCEL_FILENAME_PATTERN = "{drug_name}_{timestamp}.xlsx"
REPORT_FILENAME_PATTERN = "{drug_name}_report_{timestamp}.{ext}"


def get_source_dir(source_key: str) -> Path:
    """
    获取数据源目录路径
    
    Args:
        source_key: 数据源键名（如 "01_cde_reflisted"）
    
    Returns:
        数据源目录的完整路径
    """
    if source_key not in SOURCE_DIR_MAPPING:
        raise ValueError(f"未知的数据源键名: {source_key}")
    return SOURCES_DATA_DIR / source_key


def get_timestamp() -> str:
    """
    获取当前时间戳字符串
    
    Returns:
        格式化的时间戳字符串（如 "20260331_120000"）
    """
    return datetime.now().strftime(TIMESTAMP_FORMAT)


def sanitize_filename(name: str) -> str:
    """
    安全处理文件名，移除或替换特殊字符
    
    Args:
        name: 原始文件名
    
    Returns:
        处理后的安全文件名
    """
    sanitized = re.sub(r'[<>:"/\\|?*]', '_', name)
    sanitized = re.sub(r'\s+', '_', sanitized)
    sanitized = sanitized.strip('._')
    return sanitized


def format_json_filename(drug_name: str, timestamp: str = None) -> str:
    """
    格式化JSON文件名
    
    Args:
        drug_name: 药品名称
        timestamp: 时间戳，默认使用当前时间
    
    Returns:
        格式化的JSON文件名
    """
    if timestamp is None:
        timestamp = get_timestamp()
    safe_drug_name = sanitize_filename(drug_name)
    return JSON_FILENAME_PATTERN.format(drug_name=safe_drug_name, timestamp=timestamp)


def format_pdf_filename(drug_name: str, source: str, product_name: str) -> str:
    """
    格式化PDF文件名
    
    Args:
        drug_name: 药品名称
        source: 数据源名称
        product_name: 产品名称
    
    Returns:
        格式化的PDF文件名
    """
    safe_drug_name = sanitize_filename(drug_name)
    safe_source = sanitize_filename(source)
    safe_product_name = sanitize_filename(product_name)
    return PDF_FILENAME_PATTERN.format(
        drug_name=safe_drug_name,
        source=safe_source,
        product_name=safe_product_name
    )


def format_excel_filename(drug_name: str, timestamp: str = None) -> str:
    """
    格式化Excel文件名
    
    Args:
        drug_name: 药品名称
        timestamp: 时间戳，默认使用当前时间
    
    Returns:
        格式化的Excel文件名
    """
    if timestamp is None:
        timestamp = get_timestamp()
    safe_drug_name = sanitize_filename(drug_name)
    return EXCEL_FILENAME_PATTERN.format(drug_name=safe_drug_name, timestamp=timestamp)


def format_report_filename(drug_name: str, ext: str, timestamp: str = None) -> str:
    """
    格式化报告文件名
    
    Args:
        drug_name: 药品名称
        ext: 文件扩展名（如 "docx", "pdf"）
        timestamp: 时间戳，默认使用当前时间
    
    Returns:
        格式化的报告文件名
    """
    if timestamp is None:
        timestamp = get_timestamp()
    safe_drug_name = sanitize_filename(drug_name)
    return REPORT_FILENAME_PATTERN.format(
        drug_name=safe_drug_name,
        timestamp=timestamp,
        ext=ext
    )


def init_source_directories() -> None:
    """
    初始化所有数据源目录
    创建所有定义的数据源子目录
    """
    for source_key in SOURCE_DIR_MAPPING:
        source_dir = get_source_dir(source_key)
        source_dir.mkdir(parents=True, exist_ok=True)
