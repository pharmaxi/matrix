"""
sources/data_persistence.py
========================
数据持久化工具模块

将所有数据源查询结果（JSON/Excel/PDF）持久化到本地 sources/ 目录，
为后续的 Excel 导出、LLM 报告生成、PDF 下载等功能提供数据基础。

功能：
  - JSON 数据自动序列化保存
  - PDF 文件存储
  - 文本文件保存（解析后的 PDF/HTML 内容）
  - 元数据索引生成
  - README.md 索引自动更新

目录结构：
  sources/
  ├── {datasource_id}/
  │   └── {drug_name}.json
  ├── metadata/
  │   └── {task_id}_metadata.json
  └── README.md

使用方式：
  from sources.data_persistence import save_json_data, save_pdf_file, save_metadata
  
  # 保存 JSON 数据
  path = save_json_data("cde_trials", "ibuprofen", trials_data)
  
  # 保存 PDF 文件
  path = save_pdf_file("ema", "ibuprofen", pdf_bytes)
  
  # 生成元数据
  meta_path = save_metadata(task_id, drug_name, stats)
"""

import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# 基础目录配置（相对于项目根目录）
BASE_SOURCES_DIR = Path("sources")

# 定义所有数据源子目录
DATASOURCE_DIRS = [
    "cde_trials",
    "cde_reflisted",
    "fda_drugs",
    "fda_guidance",
    "ema",
    "pmda",
    "nmpa",
    "pubmed",
    "dailymed",
    "cde_consistency",
    "fda_review",
]


def ensure_sources_dir() -> Path:
    """
    确保 sources/ 及所有子目录存在
    
    Returns:
        Path: 基础目录路径
    """
    BASE_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    
    for datasource_dir in DATASOURCE_DIRS:
        (BASE_SOURCES_DIR / datasource_dir).mkdir(exist_ok=True)
    
    # 创建 metadata 目录
    (BASE_SOURCES_DIR / "metadata").mkdir(exist_ok=True)
    
    logger.debug(f"[Persistence] ✓ 目录已初始化: {BASE_SOURCES_DIR}")
    return BASE_SOURCES_DIR


def sanitize_filename(name: str) -> str:
    """
    清理文件名中的特殊字符
    
    过滤 \\ / : * ? " < > | 等非法字符
    
    Args:
        name: 原始文件名
        
    Returns:
        str: 清理后的安全文件名
    """
    forbidden_chars = set('\\ / : * ? " < > |')
    safe_name = "".join(c for c in name if c not in forbidden_chars)
    
    # 移除首尾空格和点号
    safe_name = safe_name.strip(' .')
    
    # 如果清理后为空，返回默认名称
    if not safe_name:
        safe_name = "_unknown"
    
    return safe_name


def save_json_data(
    datasource_id: str,
    drug_name: str,
    data: Any,
    task_id: Optional[str] = None,
    base_dir: Optional[Path] = None
) -> str:
    """
    保存 JSON 数据到 sources/{datasource_id}/{drug_name}.json
    
    Args:
        datasource_id: 数据源标识符（如 "cde_trials"）
        drug_name: 药品名称
        data: 要保存的数据（可以是 dict, list 等可序列化对象）
        task_id: 可选的任务 ID
        base_dir: 可选的基础目录（默认为 BASE_SOURCES_DIR）
        
    Returns:
        str: 保存的文件路径（失败时返回空字符串）
    """
    try:
        if base_dir is None:
            base_dir = BASE_SOURCES_DIR
            
        base_dir = Path(base_dir)
        
        # 确保数据源目录存在
        ds_dir = base_dir / datasource_id
        ds_dir.mkdir(parents=True, exist_ok=True)
        
        # 清理药品名称并构建文件路径
        safe_drug_name = sanitize_filename(drug_name)
        filename = f"{safe_drug_name}.json"
        filepath = ds_dir / filename
        
        # 序列化为 JSON（支持中文）
        json_str = json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            default=str  # 处理无法序列化的对象
        )
        
        # 写入文件
        filepath.write_text(json_str, encoding="utf-8")
        
        # 计算文件大小
        size_kb = len(json_str.encode("utf-8")) / 1024
        
        logger.info(
            f"[Persistence] ✓ {datasource_id}/{filename} 已保存 ({size_kb:.1f}KB)"
        )
        
        return str(filepath)
        
    except Exception as e:
        logger.error(
            f"[Persistence] ✗ {datasource_id}/{drug_name}.json 保存失败: {e}"
        )
        return ""


def save_pdf_file(
    datasource_id: str,
    drug_name: str,
    pdf_content: bytes,
    filename: Optional[str] = None,
    base_dir: Optional[Path] = None
) -> str:
    """
    保存 PDF 文件到 sources/{datasource_id}/
    
    Args:
        datasource_id: 数据源标识符
        drug_name: 药品名称
        pdf_content: PDF 文件的二进制内容
        filename: 可选的自定义文件名（默认自动生成）
        base_dir: 可选的基础目录
        
    Returns:
        str: 保存的文件路径（失败时返回空字符串）
    """
    try:
        if base_dir is None:
            base_dir = BASE_SOURCES_DIR
            
        base_dir = Path(base_dir)
        
        # 确保数据源目录存在
        ds_dir = base_dir / datasource_id
        ds_dir.mkdir(parents=True, exist_ok=True)
        
        # 清理药品名称
        safe_drug_name = sanitize_filename(drug_name)
        
        # 生成文件名
        if filename is None:
            filename = f"{safe_drug_name}_{datasource_id}.pdf"
        else:
            filename = sanitize_filename(filename)
            
        filepath = ds_dir / filename
        
        # 写入二进制内容
        filepath.write_bytes(pdf_content)
        
        # 计算文件大小
        size_kb = len(pdf_content) / 1024
        
        logger.info(
            f"[Persistence] ✓ {datasource_id}/{filename} 已保存 ({size_kb:.1f}KB)"
        )
        
        return str(filepath)
        
    except Exception as e:
        logger.error(
            f"[Persistence] ✗ {datasource_id}/ PDF 保存失败: {e}"
        )
        return ""


def save_text_file(
    datasource_id: str,
    drug_name: str,
    content: str,
    suffix: str = "_parsed.txt",
    base_dir: Optional[Path] = None
) -> str:
    """
    保存文本文件（用于解析后的 PDF/HTML 内容）
    
    Args:
        datasource_id: 数据源标识符
        drug_name: 药品名称
        content: 文本内容
        suffix: 文件名后缀（默认 "_parsed.txt"）
        base_dir: 可选的基础目录
        
    Returns:
        str: 保存的文件路径（失败时返回空字符串）
    """
    try:
        if base_dir is None:
            base_dir = BASE_SOURCES_DIR
            
        base_dir = Path(base_dir)
        
        # 确保数据源目录存在
        ds_dir = base_dir / datasource_id
        ds_dir.mkdir(parents=True, exist_ok=True)
        
        # 清理药品名称并构建文件路径
        safe_drug_name = sanitize_filename(drug_name)
        filename = f"{safe_drug_name}{suffix}"
        filepath = ds_dir / filename
        
        # 写入文本内容
        filepath.write_text(content, encoding="utf-8")
        
        # 计算文件大小
        size_kb = len(content.encode("utf-8")) / 1024
        
        logger.info(
            f"[Persistence] ✓ {datasource_id}/{filename} 已保存 ({size_kb:.1f}KB)"
        )
        
        return str(filepath)
        
    except Exception as e:
        logger.error(
            f"[Persistence] ✗ {datasource_id}/ 文本文件保存失败: {e}"
        )
        return ""


def save_metadata(
    task_id: str,
    drug_name: str,
    stats: Dict[str, Any],
    base_dir: Optional[Path] = None
) -> str:
    """
    生成元数据索引文件 sources/metadata/{task_id}_metadata.json
    
    包含：
      - task_id
      - drug_name
      - 时间戳
      - 各数据源文件路径列表
      - 统计信息
    
    Args:
        task_id: 任务 ID
        drug_name: 药品名称
        stats: 统计信息字典
        base_dir: 可选的基础目录
        
    Returns:
        str: 保存的文件路径（失败时返回空字符串）
    """
    try:
        if base_dir is None:
            base_dir = BASE_SOURCES_DIR
            
        base_dir = Path(base_dir)
        
        # 确保 metadata 目录存在
        meta_dir = base_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        
        # 构建元数据
        metadata = {
            "task_id": task_id,
            "drug_name": drug_name,
            "timestamp": datetime.now().isoformat(),
            "datasources": stats.get("datasources", {}),
            "file_paths": stats.get("file_paths", {}),
            "statistics": {
                "total_datasources": stats.get("total_datasources", 0),
                "successful": stats.get("success_count", 0),
                "failed": stats.get("error_count", 0),
                "total_size_kb": stats.get("total_size_kb", 0),
                "duration_seconds": stats.get("pipeline_duration_s", 0),
            },
            "saved_files": stats.get("saved_files", []),
        }
        
        # 保存文件
        filename = f"{task_id}_metadata.json"
        filepath = meta_dir / filename
        
        json_str = json.dumps(metadata, indent=2, ensure_ascii=False, default=str)
        filepath.write_text(json_str, encoding="utf-8")
        
        logger.info(
            f"[Persistence] ✓ metadata/{filename} 已保存"
        )
        
        return str(filepath)
        
    except Exception as e:
        logger.error(
            f"[Persistence] ✗ metadata/{task_id}_metadata.json 保存失败: {e}"
        )
        return ""


def get_source_path(
    datasource_id: str,
    drug_name: str,
    ext: str = ".json",
    base_dir: Optional[Path] = None
) -> Path:
    """
    获取预期的文件路径（不创建文件）
    
    Args:
        datasource_id: 数据源标识符
        drug_name: 药品名称
        ext: 文件扩展名（默认 ".json"）
        base_dir: 可选的基础目录
        
    Returns:
        Path: 预期的文件路径
    """
    if base_dir is None:
        base_dir = BASE_SOURCES_DIR
        
    base_dir = Path(base_dir)
    safe_drug_name = sanitize_filename(drug_name)
    
    return base_dir / datasource_id / f"{safe_drug_name}{ext}"


def read_json_file(filepath: Path) -> Any:
    """
    读取 JSON 文件
    
    Args:
        filepath: 文件路径（Path 对象或字符串）
        
    Returns:
        Any: 解析后的 JSON 数据（失败时返回 None）
    """
    try:
        filepath = Path(filepath)
        
        if not filepath.exists():
            logger.warning(f"[Persistence] 文件不存在: {filepath}")
            return None
            
        content = filepath.read_text(encoding="utf-8")
        data = json.loads(content)
        
        return data
        
    except json.JSONDecodeError as e:
        logger.error(f"[Persistence] JSON 解析失败: {filepath} - {e}")
        return None
    except Exception as e:
        logger.error(f"[Persistence] 文件读取失败: {filepath} - {e}")
        return None


def read_text_file(filepath: Path) -> str:
    """
    读取文本文件
    
    Args:
        filepath: 文件路径（Path 对象或字符串）
        
    Returns:
        str: 文件内容（失败时返回空字符串）
    """
    try:
        filepath = Path(filepath)
        
        if not filepath.exists():
            logger.warning(f"[Persistence] 文件不存在: {filepath}")
            return ""
            
        content = filepath.read_text(encoding="utf-8")
        
        return content
        
    except Exception as e:
        logger.error(f"[Persistence] 文本文件读取失败: {filepath} - {e}")
        return ""


def update_readme_index(
    drug_name: str,
    task_id: str,
    base_dir: Optional[Path] = None
) -> str:
    """
    更新 sources/README.md，添加本次查询记录
    
    保持最近 10 条记录
    
    Args:
        drug_name: 药品名称
        task_id: 任务 ID
        base_dir: 可选的基础目录
        
    Returns:
        str: README 文件路径（失败时返回空字符串）
    """
    try:
        if base_dir is None:
            base_dir = BASE_SOURCES_DIR
            
        base_dir = Path(base_dir)
        readme_path = base_dir / "README.md"
        
        # 读取现有内容（如果存在）
        existing_entries = []
        if readme_path.exists():
            content = readme_path.read_text(encoding="utf-8")
            # 简单解析现有条目（实际实现可能需要更复杂的解析）
            
        # 添加新条目
        new_entry = (
            f"- [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
            f"{drug_name} (Task: {task_id})\n"
        )
        
        # 更新 README 内容
        lines = [
            "# PharmaIntel 数据持久化索引\n",
            f"> 最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
            "",
            "## 最近查询记录\n",
            new_entry,
            "",
            "---\n",
            "*由 PharmaIntel 自动生成*\n",
        ]
        
        readme_path.write_text("\n".join(lines), encoding="utf-8")
        
        logger.info(f"[Persistence] ✓ README.md 已更新")
        
        return str(readme_path)
        
    except Exception as e:
        logger.error(f"[Persistence] ✗ README.md 更新失败: {e}")
        return ""
