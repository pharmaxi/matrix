"""
数据源结果存储模块

提供统一的数据源查询结果存储和管理功能，包括：
  - 按数据源模块分类存储文件
  - 标准化的文件命名规范
  - 索引管理和检索功能
  - 历史数据迁移支持

目录结构：
  sources_data/
  ├── 01_cde_reflisted/     # CDE参比制剂目录
  ├── 02_fda_drugs/         # FDA openFDA
  ├── 03_fda_guidance/      # FDA PSG
  ├── 04_cde_trials/        # CDE临床试验
  ├── 05_ema/               # EMA
  ├── 06_pmda/              # PMDA
  ├── 07_nmpa/              # NMPA
  ├── 08_fda_review/        # FDA Review
  ├── 09_cde_yzxpj/         # CDE一致性评价
  ├── 10_pubmed/            # PubMed
  ├── 11_dailymed/          # DailyMed
  └── 12_ich_m13a/          # ICH M13A

使用示例：
  from sources_data import DataSourceStorage, get_source_dir

  # 获取数据源目录
  ema_dir = get_source_dir("05_ema")

  # 创建存储管理器
  storage = DataSourceStorage("05_ema", "EMA")

  # 保存 JSON 数据
  storage.save_json("dapagliflozin", {"status": "success", ...})

  # 保存 PDF 文件
  storage.save_pdf("dapagliflozin", "Forxiga", pdf_bytes)
"""

from .config import (
    SOURCES_DATA_DIR,
    SOURCE_DIR_MAPPING,
    TIMESTAMP_FORMAT,
    JSON_FILENAME_PATTERN,
    PDF_FILENAME_PATTERN,
    EXCEL_FILENAME_PATTERN,
    REPORT_FILENAME_PATTERN,
    get_source_dir,
    get_timestamp,
    sanitize_filename,
    format_json_filename,
    format_pdf_filename,
    format_excel_filename,
    format_report_filename,
    init_source_directories,
)

from .storage_manager import (
    IndexManager,
    DataSourceStorage,
)

from .storage_instances import (
    SOURCE_KEY_MAP,
    get_storage,
    get_cde_reflisted_storage,
    get_fda_drugs_storage,
    get_fda_guidance_storage,
    get_cde_trials_storage,
    get_ema_storage,
    get_pmda_storage,
    get_nmpa_storage,
    get_fda_review_storage,
    get_cde_yzxpj_storage,
    get_pubmed_storage,
    get_dailymed_storage,
    get_ich_m13a_storage,
    save_query_result,
    save_pdf_file,
    save_excel_file,
)

from .global_index import (
    GlobalIndexManager,
    search_by_drug,
    search_by_time_range,
    get_drug_history,
)


__all__ = [
    "SOURCES_DATA_DIR",
    "SOURCE_DIR_MAPPING",
    "TIMESTAMP_FORMAT",
    "JSON_FILENAME_PATTERN",
    "PDF_FILENAME_PATTERN",
    "EXCEL_FILENAME_PATTERN",
    "REPORT_FILENAME_PATTERN",
    "get_source_dir",
    "get_timestamp",
    "sanitize_filename",
    "format_json_filename",
    "format_pdf_filename",
    "format_excel_filename",
    "format_report_filename",
    "init_source_directories",
    "IndexManager",
    "DataSourceStorage",
    "SOURCE_KEY_MAP",
    "get_storage",
    "get_cde_reflisted_storage",
    "get_fda_drugs_storage",
    "get_fda_guidance_storage",
    "get_cde_trials_storage",
    "get_ema_storage",
    "get_pmda_storage",
    "get_nmpa_storage",
    "get_fda_review_storage",
    "get_cde_yzxpj_storage",
    "get_pubmed_storage",
    "get_dailymed_storage",
    "get_ich_m13a_storage",
    "save_query_result",
    "save_pdf_file",
    "save_excel_file",
    "GlobalIndexManager",
    "search_by_drug",
    "search_by_time_range",
    "get_drug_history",
]
