"""
sources_data/global_index.py
全局索引管理器

提供跨数据源的全局索引功能，包括：
  - 全局索引文件管理
  - 跨数据源药品搜索
  - 时间范围搜索
  - 药品查询历史
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from . import config as sources_config
from .storage_manager import DataSourceStorage


class GlobalIndexManager:
    """
    全局索引管理器

    负责管理所有数据源的全局索引，支持跨数据源搜索和统计。
    """

    GLOBAL_INDEX_FILE = "global_index.json"

    def __init__(self):
        """
        初始化全局索引管理器
        """
        self.sources_data_dir = sources_config.SOURCES_DATA_DIR
        self._index: Optional[dict] = None

    def get_global_index_path(self) -> Path:
        """
        获取全局索引文件路径

        Returns:
            全局索引文件的完整路径
        """
        return self.sources_data_dir / self.GLOBAL_INDEX_FILE

    def load_global_index(self) -> dict:
        """
        加载全局索引

        Returns:
            全局索引字典，如果文件不存在则返回空索引结构
        """
        if self._index is not None:
            return self._index

        index_path = self.get_global_index_path()

        if index_path.exists():
            try:
                with open(index_path, "r", encoding="utf-8") as f:
                    self._index = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._index = self._create_empty_index()
        else:
            self._index = self._create_empty_index()

        return self._index

    def save_global_index(self, index: dict) -> None:
        """
        保存全局索引

        Args:
            index: 要保存的全局索引字典
        """
        index_path = self.get_global_index_path()
        index["updated_at"] = datetime.now().isoformat(timespec="seconds")

        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)

        self._index = index

    def rebuild_global_index(self) -> dict:
        """
        重建全局索引

        扫描所有数据源目录，重新生成全局索引。

        Returns:
            重建后的全局索引字典
        """
        index = self._create_empty_index()
        sources_index = {}
        drug_index = {}
        total_files = 0
        total_size = 0

        for source_key, source_name in sources_config.SOURCE_DIR_MAPPING.items():
            source_dir = sources_config.get_source_dir(source_key)

            if not source_dir.exists():
                continue

            source_info = self._scan_source_directory(source_dir, source_key)
            sources_index[source_key] = source_info

            total_files += source_info.get("total_files", 0)
            total_size += source_info.get("total_size_bytes", 0)

            for drug_name in source_info.get("drugs", []):
                if drug_name not in drug_index:
                    drug_index[drug_name] = {
                        "sources": [],
                        "total_files": 0
                    }
                if source_key not in drug_index[drug_name]["sources"]:
                    drug_index[drug_name]["sources"].append(source_key)
                drug_index[drug_name]["total_files"] += self._count_drug_files_in_source(
                    source_dir, drug_name
                )

        for drug_name in drug_index:
            drug_index[drug_name]["sources"].sort()

        index["sources"] = sources_index
        index["drug_index"] = drug_index
        index["total_sources"] = len(sources_index)
        index["total_files"] = total_files
        index["total_size_mb"] = round(total_size / (1024 * 1024), 2)

        self.save_global_index(index)
        return index

    def _create_empty_index(self) -> dict:
        """
        创建空的全局索引结构

        Returns:
            空的全局索引字典
        """
        now = datetime.now().isoformat(timespec="seconds")
        return {
            "created_at": now,
            "updated_at": now,
            "total_sources": 0,
            "total_files": 0,
            "total_size_mb": 0.0,
            "sources": {},
            "drug_index": {},
        }

    def _scan_source_directory(self, source_dir: Path, source_key: str) -> dict:
        """
        扫描数据源目录

        Args:
            source_dir: 数据源目录路径
            source_key: 数据源键名

        Returns:
            数据源信息字典
        """
        total_files = 0
        total_size = 0
        drugs = set()

        if not source_dir.exists():
            return {
                "total_files": 0,
                "total_size_mb": 0.0,
                "total_size_bytes": 0,
                "drugs": []
            }

        for file_path in source_dir.iterdir():
            if file_path.name == "index.json":
                continue

            if file_path.is_file():
                stat = file_path.stat()
                total_files += 1
                total_size += stat.st_size

                drug_name = self._extract_drug_name(file_path.stem)
                if drug_name:
                    drugs.add(drug_name)

        return {
            "total_files": total_files,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "total_size_bytes": total_size,
            "drugs": sorted(list(drugs))
        }

    def _extract_drug_name(self, filename: str) -> str:
        """
        从文件名提取药品名称

        Args:
            filename: 文件名（不含扩展名）

        Returns:
            药品名称（小写）
        """
        parts = filename.split("_")
        if parts:
            return parts[0].lower()
        return ""

    def _count_drug_files_in_source(self, source_dir: Path, drug_name: str) -> int:
        """
        统计数据源中某药品的文件数量

        Args:
            source_dir: 数据源目录路径
            drug_name: 药品名称

        Returns:
            文件数量
        """
        count = 0
        drug_name_lower = drug_name.lower()

        if not source_dir.exists():
            return 0

        for file_path in source_dir.iterdir():
            if file_path.name == "index.json":
                continue

            if file_path.is_file():
                file_drug_name = self._extract_drug_name(file_path.stem)
                if file_drug_name == drug_name_lower:
                    count += 1

        return count

    def get_stats(self) -> dict:
        """
        获取全局统计信息

        Returns:
            统计信息字典
        """
        index = self.load_global_index()

        return {
            "total_sources": index.get("total_sources", 0),
            "total_files": index.get("total_files", 0),
            "total_size_mb": index.get("total_size_mb", 0.0),
            "total_drugs": len(index.get("drug_index", {})),
            "last_updated": index.get("updated_at", ""),
        }


def search_by_drug(drug_name: str) -> list[dict]:
    """
    按药品名搜索所有数据源

    Args:
        drug_name: 药品名称

    Returns:
        搜索结果列表，每个元素包含 source_key, source_name, files 信息
    """
    manager = GlobalIndexManager()
    index = manager.load_global_index()

    drug_name_lower = drug_name.lower()
    results = []

    drug_index = index.get("drug_index", {})
    if drug_name_lower not in drug_index:
        return results

    drug_info = drug_index[drug_name_lower]
    sources = drug_info.get("sources", [])

    for source_key in sources:
        source_name = sources_config.SOURCE_DIR_MAPPING.get(source_key, source_key)
        source_dir = sources_config.get_source_dir(source_key)

        files = []
        if source_dir.exists():
            for file_path in source_dir.iterdir():
                if file_path.name == "index.json":
                    continue

                if file_path.is_file():
                    file_drug_name = manager._extract_drug_name(file_path.stem)
                    if file_drug_name == drug_name_lower:
                        stat = file_path.stat()
                        files.append({
                            "filename": file_path.name,
                            "type": file_path.suffix.lower().lstrip("."),
                            "size": stat.st_size,
                            "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(
                                timespec="seconds"
                            ),
                        })

        results.append({
            "source_key": source_key,
            "source_name": source_name,
            "files": files,
            "file_count": len(files),
        })

    return results


def search_by_time_range(start_time: str, end_time: str) -> list[dict]:
    """
    按时间范围搜索

    Args:
        start_time: 开始时间（ISO 格式，如 "2026-03-01T00:00:00"）
        end_time: 结束时间（ISO 格式，如 "2026-03-31T23:59:59"）

    Returns:
        搜索结果列表，每个元素包含 source_key, source_name, files 信息
    """
    manager = GlobalIndexManager()
    results = []

    for source_key in sources_config.SOURCE_DIR_MAPPING:
        source_name = sources_config.SOURCE_DIR_MAPPING.get(source_key, source_key)
        source_dir = sources_config.get_source_dir(source_key)

        if not source_dir.exists():
            continue

        files = []
        for file_path in source_dir.iterdir():
            if file_path.name == "index.json":
                continue

            if file_path.is_file():
                stat = file_path.stat()
                created_at = datetime.fromtimestamp(stat.st_ctime).isoformat(
                    timespec="seconds"
                )

                if start_time <= created_at <= end_time:
                    files.append({
                        "filename": file_path.name,
                        "drug_name": manager._extract_drug_name(file_path.stem),
                        "type": file_path.suffix.lower().lstrip("."),
                        "size": stat.st_size,
                        "created_at": created_at,
                    })

        if files:
            results.append({
                "source_key": source_key,
                "source_name": source_name,
                "files": files,
                "file_count": len(files),
            })

    return results


def get_drug_history(drug_name: str) -> dict:
    """
    获取药品的完整查询历史

    Args:
        drug_name: 药品名称

    Returns:
        药品历史信息字典，包含 sources, total_files, files_by_source 等信息
    """
    manager = GlobalIndexManager()
    index = manager.load_global_index()

    drug_name_lower = drug_name.lower()
    drug_index = index.get("drug_index", {})

    if drug_name_lower not in drug_index:
        return {
            "drug_name": drug_name,
            "found": False,
            "sources": [],
            "total_files": 0,
            "files_by_source": {},
        }

    drug_info = drug_index[drug_name_lower]
    sources = drug_info.get("sources", [])
    files_by_source = {}

    for source_key in sources:
        source_name = sources_config.SOURCE_DIR_MAPPING.get(source_key, source_key)
        source_dir = sources_config.get_source_dir(source_key)

        files = []
        if source_dir.exists():
            for file_path in source_dir.iterdir():
                if file_path.name == "index.json":
                    continue

                if file_path.is_file():
                    file_drug_name = manager._extract_drug_name(file_path.stem)
                    if file_drug_name == drug_name_lower:
                        stat = file_path.stat()
                        files.append({
                            "filename": file_path.name,
                            "type": file_path.suffix.lower().lstrip("."),
                            "size": stat.st_size,
                            "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(
                                timespec="seconds"
                            ),
                            "path": str(file_path),
                        })

        files_by_source[source_key] = {
            "source_name": source_name,
            "files": files,
            "file_count": len(files),
        }

    return {
        "drug_name": drug_name,
        "found": True,
        "sources": sources,
        "total_files": drug_info.get("total_files", 0),
        "files_by_source": files_by_source,
    }
