"""
强制本地持久化存储工具模块

提供统一的强制性数据持久化接口，替代各数据源的best-effort模式。
确保所有数据都写入磁盘并进行完整性校验。
"""

import json
import logging
import hashlib
import time
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


def force_persist(
    source_key: str,
    drug_name: str,
    data: Dict[str, Any],
    persist_module_path: str = ".data_persistence"
) -> Dict[str, Any]:
    """
    强制性本地持久化存储（统一接口）

    Args:
        source_key: 数据源标识符（如 "pmda", "pubmed", "dailymed"）
        drug_name: 药品名称
        data: 需要持久化的数据字典（会被原地修改，添加 _persistence_info）
        persist_module_path: 持久化模块的导入路径

    Returns:
        包含持久化信息的字典（已添加到原data中）

    使用示例：
        result = {"status": "success", ...}
        force_persist("pubmed", "metformin", result)
        # result 现在包含 _persistence_info 或 _persistence_error
    """
    start_time = time.time()
    logger.info(f"[{source_key}] 开始强制性数据持久化: drug_name={drug_name}")

    try:
        # 动态导入持久化模块
        import importlib
        module = importlib.import_module(persist_module_path, package="sources")
        save_fn = getattr(module, 'save_json_data')

        # 执行保存
        saved_path = save_fn(source_key, drug_name, data)

        if not saved_path:
            raise Exception("save_json_data返回空路径")

        # 完整性校验
        saved_file = Path(saved_path)
        integrity_ok = saved_file.exists() and saved_file.stat().st_size > 0
        checksum = ""

        if integrity_ok:
            try:
                with open(saved_file, 'r', encoding='utf-8') as f:
                    json.load(f)  # 验证JSON格式
                checksum = hashlib.md5(saved_file.read_bytes()).hexdigest()
                logger.info(
                    f"[{source_key}] ✓ 数据已保存: {saved_path} "
                    f"({saved_file.stat().st_size/1024:.1f}KB, md5={checksum[:16]}...)"
                )
            except Exception as verify_err:
                logger.warning(f"[{source_key}] 完整性校验警告: {verify_err}")
                integrity_ok = False

        # 写入持久化信息到原始数据
        data["_persistence_info"] = {
            "saved_path": str(saved_path),
            "saved_size_kb": round(saved_file.stat().st_size / 1024, 2) if saved_file.exists() else 0,
            "checksum_md5": checksum,
            "integrity_verified": integrity_ok,
            "persist_duration_seconds": round(time.time() - start_time, 3),
            "persisted_at": datetime.now().isoformat(),
            "source_key": source_key
        }

        return data

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        logger.error(f"[{source_key}] ✗ 持久化失败: {error_msg}")
        data["_persistence_error"] = error_msg
        return data


def force_persist_pdf(
    source_key: str,
    drug_name: str,
    pdf_content: bytes,
    filename: str,
    persist_module_path: str = ".data_persistence"
) -> Optional[str]:
    """
    强制性PDF文档持久化存储

    Args:
        source_key: 数据源标识符
        drug_name: 药品名称
        pdf_content: PDF文件的二进制内容
        filename: 文件名（如 "smpc_metformin.pdf"）
        persist_module_path: 持久化模块路径

    Returns:
        保存的文件路径，失败返回None
    """
    logger.info(f"[{source_key}] 开始PDF持久化: drug_name={drug_name}, file={filename}")

    try:
        import importlib
        module = importlib.import_module(persist_module_path, package="sources")
        save_pdf_fn = getattr(module, 'save_pdf_file')

        saved_path = save_pdf_fn(source_key, drug_name, pdf_content, filename)

        if saved_path and Path(saved_path).exists():
            file_size = Path(saved_path).stat().st_size
            checksum = hashlib.md5(pdf_content).hexdigest()
            logger.info(
                f"[{source_key}] ✓ PDF已保存: {saved_path} "
                f"({file_size/1024:.1f}KB, md5={checksum[:16]}...)"
            )
            return saved_path
        else:
            logger.warning(f"[{source_key}] PDF保存返回空路径")
            return None

    except Exception as e:
        logger.error(f"[{source_key}] ✗ PDF持久化失败: {type(e).__name__}: {e}")
        return None


def batch_force_persist_all_remaining():
    """
    辅助函数：列出所有仍需增强的数据源
    返回需要修改的文件列表和位置
    """
    sources_to_update = {
        "pmda.py": ["sources/pmda.py"],
        "dailymed.py": ["sources/dailymed.py"],
        "pubmed.py": ["sources/pubmed.py"],
        "ema.py": ["sources/ema.py"],
        "cde.py (trials)": ["sources/cde.py"],
        "fda_review.py": ["sources/fda_review.py"],
        "cde_yzxpj.py": ["sources/cde_yzxpj.py"],
        "nmpa.py": ["sources/nmpa.py"],
        "ich_m13a.py": ["sources/ich_m13a.py"],
    }
    return sources_to_update
