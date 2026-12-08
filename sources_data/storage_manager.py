"""
sources_data/storage_manager.py
数据源存储管理器基类

提供统一的数据存储接口，包括：
  - JSON 数据存储
  - PDF 文件存储
  - Excel 文件存储
  - 报告文件存储
  - 索引管理
  - 文件查询
"""

import json
import logging
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Optional

from . import config as sources_config
import config

logger = logging.getLogger(__name__)


class IndexManager:
    """
    索引管理器

    负责管理数据源的索引文件，包括加载、保存、添加、删除和重建索引。
    """

    INDEX_FILE = "index.json"

    def __init__(self, source_dir: Path):
        """
        初始化索引管理器

        Args:
            source_dir: 数据源存储目录
        """
        self.source_dir = source_dir
        self.index_path = source_dir / self.INDEX_FILE
        self._index: Optional[dict] = None

    def load(self) -> dict:
        """
        加载索引文件

        Returns:
            索引字典，如果文件不存在则返回空索引结构
        """
        if self._index is not None:
            return self._index

        if self.index_path.exists():
            try:
                with open(self.index_path, "r", encoding="utf-8") as f:
                    self._index = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._index = self._create_empty_index()
        else:
            self._index = self._create_empty_index()

        return self._index

    def save(self, index: dict, verify: bool = True) -> None:
        """
        保存索引文件

        Args:
            index: 要保存的索引字典
            verify: 是否在保存后进行磁盘写入验证，默认为 True
                  设置为 False 可跳过验证以提升性能（向后兼容）
        """
        self.source_dir.mkdir(parents=True, exist_ok=True)
        index["updated_at"] = datetime.now().isoformat(timespec="seconds")
        index["total_files"] = len(index.get("files", []))

        content = json.dumps(index, ensure_ascii=False, indent=2)

        try:
            with open(self.index_path, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
        except OSError as e:
            logger.error(
                f"索引文件写入失败: path={self.index_path}, error={e}"
            )
            raise

        if verify:
            verified = self.verify_disk_write(str(self.index_path), content)
            if not verified:
                raise IOError(
                    f"索引文件磁盘写入验证失败: {self.index_path}，"
                    "数据可能未正确持久化到磁盘"
                )

        self._index = index

    def add_entry(self, entry: dict) -> None:
        """
        添加索引条目

        Args:
            entry: 文件信息字典，包含 path, drug_name, type, size, created_at, status 等字段
        """
        index = self.load()

        files = index.get("files", [])
        drug_index = index.get("drug_index", {})

        existing_idx = None
        for i, f in enumerate(files):
            if f.get("path") == entry.get("path"):
                existing_idx = i
                break

        if existing_idx is not None:
            files[existing_idx] = entry
        else:
            files.append(entry)

        drug_name = entry.get("drug_name", "")
        file_path = entry.get("path", "")
        if drug_name and file_path:
            if drug_name not in drug_index:
                drug_index[drug_name] = []
            if file_path not in drug_index[drug_name]:
                drug_index[drug_name].append(file_path)

        index["files"] = files
        index["drug_index"] = drug_index
        self.save(index)

    def remove_entry(self, file_path: str) -> None:
        """
        移除索引条目

        Args:
            file_path: 要移除的文件路径
        """
        index = self.load()

        files = index.get("files", [])
        drug_index = index.get("drug_index", {})

        entry_to_remove = None
        for f in files:
            if f.get("path") == file_path:
                entry_to_remove = f
                break

        if entry_to_remove:
            files = [f for f in files if f.get("path") != file_path]

            drug_name = entry_to_remove.get("drug_name", "")
            if drug_name in drug_index:
                drug_index[drug_name] = [
                    p for p in drug_index[drug_name] if p != file_path
                ]
                if not drug_index[drug_name]:
                    del drug_index[drug_name]

        index["files"] = files
        index["drug_index"] = drug_index
        self.save(index)

    def rebuild(self) -> dict:
        """
        重建索引

        扫描目录下所有文件，重新生成索引。

        Returns:
            重建后的索引字典
        """
        index = self._create_empty_index()

        if not self.source_dir.exists():
            self.save(index)
            return index

        for file_path in self.source_dir.iterdir():
            if file_path.name == self.INDEX_FILE:
                continue

            if file_path.is_file():
                entry = self._create_entry_from_file(file_path)
                if entry:
                    files = index.get("files", [])
                    drug_index = index.get("drug_index", {})

                    files.append(entry)

                    drug_name = entry.get("drug_name", "")
                    if drug_name:
                        if drug_name not in drug_index:
                            drug_index[drug_name] = []
                        drug_index[drug_name].append(entry.get("path", ""))

                    index["files"] = files
                    index["drug_index"] = drug_index

        self.save(index)
        return index

    def verify_disk_write(self, file_path: str, content: str | bytes) -> bool:
        """
        磁盘写入验证：写入文件后立即重新读取校验内容一致性

        通过重新读取已写入的文件并与原始内容比对，确保数据真正持久化到磁盘，
        防止因操作系统缓存、磁盘空间不足或权限问题导致的数据丢失。

        Args:
            file_path: 已写入文件的绝对路径或相对路径
            content: 期望写入的原始内容（字符串或字节）

        Returns:
            True 表示验证通过（磁盘内容与预期一致）
            False 表示验证失败

        Raises:
            IOError: 当验证失败时抛出异常，附带详细错误信息
            FileNotFoundError: 文件不存在时抛出异常

        使用示例:
            >>> manager = IndexManager(Path("sources/01_cde_reflisted"))
            >>> manager.verify_disk_write("data.json', '{"key": "value"}')
            True
        """
        path = Path(file_path)

        if not path.exists():
            error_msg = (
                f"磁盘写入验证失败: 文件不存在 {path}。"
                f"可能原因: 磁盘空间不足、权限被拒绝、路径无效"
            )
            logger.error(error_msg)
            raise FileNotFoundError(error_msg)

        try:
            stat = path.stat()
            if stat.st_size == 0 and len(content) > 0:
                error_msg = (
                    f"磁盘写入验证失败: 文件大小为0但期望内容非空 {path}。"
                    f"可能原因: 磁盘空间不足、写入被中断"
                )
                logger.error(error_msg)
                raise IOError(error_msg)

            is_bytes = isinstance(content, bytes)
            read_mode = "rb" if is_bytes else "r"
            encoding = None if is_bytes else "utf-8"

            with open(path, mode=read_mode, encoding=encoding) as f:
                actual_content = f.read()

            if is_bytes:
                match = actual_content == content
            else:
                match = actual_content.strip() == content.strip()

            if not match:
                actual_hash = hashlib.md5(
                    actual_content.encode("utf-8") if isinstance(actual_content, str)
                    else actual_content
                ).hexdigest()[:16]
                expected_hash = hashlib.md5(
                    content.encode("utf-8") if isinstance(content, str)
                    else content
                ).hexdigest()[:16]
                error_msg = (
                    f"磁盘写入验证失败: 内容不一致 {path}。\n"
                    f"  实际内容哈希(md5前16位): {actual_hash}\n"
                    f"  期望内容哈希(md5前16位): {expected_hash}\n"
                    f"  实际大小: {len(actual_content)} 字符\n"
                    f"  期望大小: {len(content)} 字符\n"
                    f"可能原因: 并发写入冲突、文件系统错误、磁盘损坏"
                )
                logger.error(error_msg)
                raise IOError(error_msg)

            logger.debug(f"✓ 磁盘写入验证通过: {path} (size={stat.st_size})")
            return True

        except (IOError, OSError) as e:
            if isinstance(e, IOError) and "验证失败" in str(e):
                raise
            error_msg = (
                f"磁盘写入验证过程中发生I/O错误: {path}, error={e}。"
                f"可能原因: 磁盘硬件故障、文件系统只读、权限不足"
            )
            logger.error(error_msg)
            raise IOError(error_msg) from e

    def create_task_directory(self, source_id: str, task_id: str) -> Path:
        """
        创建任务级目录结构：sources/{source_id}/{task_id}/

        自动创建所有必需的子目录（screenshots/, pdf_documents/, raw_data/），
        为每个采集任务提供独立的隔离存储空间。

        目录结构示例:
            sources/
              01_cde_reflisted/
                task_20260404_143000/
                  screenshots/       # 截图文件
                  pdf_documents/     # PDF文档
                  raw_data/          # 原始数据
                  metadata.json      # 任务元数据

        Args:
            source_id: 数据源标识（如 "01_cde_reflisted", "02_fda_drugs"）
            task_id: 任务唯一标识（如 "task_20260404_143000", "batch_001"）

        Returns:
            创建的任务根目录 Path 对象

        Raises:
            OSError: 目录创建失败时抛出（权限、磁盘空间等）

        使用示例:
            >>> manager = IndexManager(Path("sources"))
            >>> task_dir = manager.create_task_directory("01_cde_reflisted", "task_001")
            >>> print(task_dir)
            sources/01_cde_reflisted/task_001
        """
        safe_source = sources_config.sanitize_filename(source_id)
        safe_task = sources_config.sanitize_filename(task_id)

        base_dir = self.source_dir / safe_source / safe_task

        sub_dirs = [
            base_dir / "screenshots",
            base_dir / "pdf_documents",
            base_dir / "raw_data",
        ]

        try:
            base_dir.mkdir(parents=True, exist_ok=True)

            for sub_dir in sub_dirs:
                sub_dir.mkdir(exist_ok=True)

            logger.info(
                f"✓ 任务目录创建成功: {base_dir}, "
                f"子目录数={len(sub_dirs)}"
            )
            return base_dir

        except PermissionError as e:
            error_msg = (
                f"任务目录创建失败(权限不足): {base_dir}, error={e}。"
                f"请检查目录写权限和用户访问控制列表(ACL)"
            )
            logger.error(error_msg)
            raise OSError(error_msg) from e

        except OSError as e:
            error_msg = (
                f"任务目录创建失败: {base_dir}, error={e}。"
                f"可能原因: 磁盘空间不足、路径过长、文件系统限制"
            )
            logger.error(error_msg)
            raise OSError(error_msg) from e

    def generate_metadata(self, source_id: str, task_id: str, metadata_info: dict) -> dict:
        """
        自动生成并保存任务的元数据信息到 metadata.json

        元数据文件记录每次采集任务的完整上下文信息，包括来源、时间戳、
        响应状态、文件清单和工作流状态等，便于后续审计和数据追踪。

        生成的元数据结构:
            {
                "task_id": "task_20260404_143000",
                "source": "01_cde_reflisted",
                "created_at": "2026-04-04T14:30:00+08:00",
                "url": "https://...",
                "status_code": 200,
                "response_size": 15360,
                "file_list": ["data.json", "screenshot_01.png"],
                "workflow_status": "in_progress"
            }

        Args:
            source_id: 数据源标识（如 "01_cde_reflisted"）
            task_id: 任务唯一标识（如 "task_20260404_143000"）
            metadata_info: 补充元数据字典，支持以下字段:
                - url: 数据来源URL
                - status_code: HTTP响应状态码
                - response_size: 响应体大小（字节）
                - file_list: 已保存文件名列表
                - workflow_status: 工作流状态 ("in_progress"|"completed"|"error")

        Returns:
            完整的元数据字典（包含自动生成的字段和传入的字段）

        Raises:
            IOError: 元数据文件写入或验证失败时抛出

        使用示例:
            >>> meta = manager.generate_metadata(
            ...     "01_cde_reflisted", "task_001",
            ...     {"url": "https://example.com", "status_code": 200}
            ... )
            >>> print(meta["workflow_status"])
            in_progress
        """
        task_dir = self.create_task_directory(source_id, task_id)
        metadata_path = task_dir / "metadata.json"

        now_iso = datetime.now().isoformat(timespec="seconds")

        workflow_status = metadata_info.get("workflow_status", "in_progress")
        valid_statuses = {"in_progress", "completed", "error"}
        if workflow_status not in valid_statuses:
            logger.warning(
                f"无效的工作流状态 '{workflow_status}'，默认使用 'in_progress'。"
                f"有效值: {valid_statuses}"
            )
            workflow_status = "in_progress"

        metadata = {
            "task_id": task_id,
            "source": source_id,
            "created_at": now_iso,
            "url": metadata_info.get("url"),
            "status_code": metadata_info.get("status_code"),
            "response_size": metadata_info.get("response_size"),
            "file_list": metadata_info.get("file_list", []),
            "workflow_status": workflow_status,
        }

        content = json.dumps(metadata, ensure_ascii=False, indent=2)

        try:
            with open(metadata_path, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
        except OSError as e:
            error_msg = (
                f"元数据文件写入失败: {metadata_path}, error={e}。"
                f"可能原因: 磁盘空间不足、权限被拒绝"
            )
            logger.error(error_msg)
            raise IOError(error_msg) from e

        verified = self.verify_disk_write(str(metadata_path), content)
        if not verified:
            raise IOError(
                f"元数据文件磁盘写入验证失败: {metadata_path}"
            )

        logger.info(
            f"✓ 元数据生成成功: {metadata_path}, "
            f"status={workflow_status}, files={len(metadata['file_list'])}"
        )

        return metadata

    def _create_empty_index(self) -> dict:
        """
        创建空索引结构

        Returns:
            空索引字典
        """
        now = datetime.now().isoformat(timespec="seconds")
        return {
            "source_key": "",
            "source_name": "",
            "created_at": now,
            "updated_at": now,
            "total_files": 0,
            "files": [],
            "drug_index": {},
        }

    def _create_entry_from_file(self, file_path: Path) -> Optional[dict]:
        """
        从文件创建索引条目

        Args:
            file_path: 文件路径

        Returns:
            索引条目字典，如果无法解析则返回 None
        """
        stat = file_path.stat()
        ext = file_path.suffix.lower().lstrip(".")

        file_type_map = {
            "json": "json",
            "pdf": "pdf",
            "xlsx": "excel",
            "xls": "excel",
            "docx": "report",
            "doc": "report",
            "md": "report",
            "txt": "report",
        }
        file_type = file_type_map.get(ext, "unknown")

        drug_name = self._extract_drug_name(file_path.stem)

        return {
            "path": file_path.name,
            "drug_name": drug_name,
            "type": file_type,
            "size": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(
                timespec="seconds"
            ),
            "status": "success",
        }

    def _extract_drug_name(self, filename: str) -> str:
        """
        从文件名提取药品名称

        Args:
            filename: 文件名（不含扩展名）

        Returns:
            药品名称
        """
        parts = filename.split("_")
        if parts:
            return parts[0].lower()
        return ""


class DataSourceStorage:
    """
    数据源存储管理器基类

    提供统一的数据存储接口，支持 JSON、PDF、Excel 和报告文件的存储与查询。
    """

    STORAGE_BASE_DIR = config.BASE_DIR / "sources_data"

    def __init__(self, source_key: str, source_name: str = ""):
        """
        初始化存储管理器

        Args:
            source_key: 数据源标识，如 "02_fda_drugs"
            source_name: 数据源名称，如 "FDA openFDA"
        """
        self.source_key = source_key
        self.source_name = source_name
        self.storage_dir = self.STORAGE_BASE_DIR / source_key
        self.index_manager = IndexManager(self.storage_dir)

        self._ensure_storage_dir()

    def _ensure_storage_dir(self) -> None:
        """确保存储目录存在"""
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def get_storage_dir(self) -> Path:
        """
        获取当前数据源的存储目录

        Returns:
            存储目录路径
        """
        return self.storage_dir

    def _generate_timestamp(self) -> str:
        """
        生成时间戳字符串

        Returns:
            格式化的时间戳，如 "20260331_100000"
        """
        return sources_config.get_timestamp()

    def _generate_filename(
        self, drug_name: str, ext: str, timestamp: Optional[str] = None
    ) -> str:
        """
        生成文件名

        Args:
            drug_name: 药品名称
            ext: 文件扩展名
            timestamp: 时间戳，如果为 None 则自动生成

        Returns:
            文件名
        """
        safe_drug_name = sources_config.sanitize_filename(drug_name).lower()
        ts = timestamp or self._generate_timestamp()
        return f"{safe_drug_name}_{ts}.{ext}"

    def save_json(
        self, drug_name: str, data: dict, timestamp: Optional[str] = None
    ) -> Path:
        """
        保存 JSON 数据

        Args:
            drug_name: 药品名称
            data: 要保存的数据字典
            timestamp: 时间戳，如果为 None 则自动生成

        Returns:
            保存的文件路径
        """
        self._ensure_storage_dir()

        filename = self._generate_filename(drug_name, "json", timestamp)
        file_path = self.storage_dir / filename

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        self._update_index_for_file(file_path, drug_name, "json")

        return file_path

    def save_pdf(
        self,
        drug_name: str,
        product_name: str,
        pdf_content: bytes,
        source: Optional[str] = None,
    ) -> Path:
        """
        保存 PDF 文件

        Args:
            drug_name: 药品名称
            product_name: 产品名称
            pdf_content: PDF 文件内容（字节）
            source: PDF 来源标识

        Returns:
            保存的文件路径
        """
        self._ensure_storage_dir()

        ts = self._generate_timestamp()
        safe_drug_name = sources_config.sanitize_filename(drug_name).lower()
        safe_product = sources_config.sanitize_filename(product_name)

        source_suffix = f"_{source}" if source else ""
        filename = f"{safe_drug_name}_{safe_product}{source_suffix}_{ts}.pdf"
        file_path = self.storage_dir / filename

        with open(file_path, "wb") as f:
            f.write(pdf_content)

        self._update_index_for_file(file_path, drug_name, "pdf", product_name)

        return file_path

    def save_excel(
        self, drug_name: str, excel_content: bytes, timestamp: Optional[str] = None
    ) -> Path:
        """
        保存 Excel 文件

        Args:
            drug_name: 药品名称
            excel_content: Excel 文件内容（字节）
            timestamp: 时间戳，如果为 None 则自动生成

        Returns:
            保存的文件路径
        """
        self._ensure_storage_dir()

        filename = self._generate_filename(drug_name, "xlsx", timestamp)
        file_path = self.storage_dir / filename

        with open(file_path, "wb") as f:
            f.write(excel_content)

        self._update_index_for_file(file_path, drug_name, "excel")

        return file_path

    def save_report(
        self,
        drug_name: str,
        content: str | bytes,
        ext: str,
        timestamp: Optional[str] = None,
    ) -> Path:
        """
        保存报告文件

        Args:
            drug_name: 药品名称
            content: 报告内容（字符串或字节）
            ext: 文件扩展名（如 "docx", "md", "txt"）
            timestamp: 时间戳，如果为 None 则自动生成

        Returns:
            保存的文件路径
        """
        self._ensure_storage_dir()

        filename = self._generate_filename(drug_name, ext, timestamp)
        file_path = self.storage_dir / filename

        mode = "wb" if isinstance(content, bytes) else "w"
        encoding = None if isinstance(content, bytes) else "utf-8"

        with open(file_path, mode, encoding=encoding) as f:
            f.write(content)

        self._update_index_for_file(file_path, drug_name, "report")

        return file_path

    def _update_index_for_file(
        self,
        file_path: Path,
        drug_name: str,
        file_type: str,
        product_name: Optional[str] = None,
    ) -> None:
        """
        为文件更新索引

        Args:
            file_path: 文件路径
            drug_name: 药品名称
            file_type: 文件类型
            product_name: 产品名称（可选）
        """
        stat = file_path.stat()

        entry = {
            "path": file_path.name,
            "drug_name": drug_name.lower(),
            "type": file_type,
            "size": stat.st_size,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "success",
        }

        if product_name:
            entry["product_name"] = product_name

        self.update_index(entry)

    def update_index(self, file_info: dict) -> None:
        """
        更新索引文件

        Args:
            file_info: 文件信息字典
        """
        index = self.index_manager.load()

        if not index.get("source_key"):
            index["source_key"] = self.source_key
        if not index.get("source_name"):
            index["source_name"] = self.source_name

        self.index_manager.add_entry(file_info)

    def get_index(self) -> dict:
        """
        获取当前索引

        Returns:
            索引字典
        """
        index = self.index_manager.load()

        if not index.get("source_key"):
            index["source_key"] = self.source_key
        if not index.get("source_name"):
            index["source_name"] = self.source_name

        return index

    def list_files(self, drug_name: Optional[str] = None) -> list[dict]:
        """
        列出文件列表

        Args:
            drug_name: 药品名称，如果提供则只返回该药品的文件

        Returns:
            文件信息列表
        """
        index = self.get_index()
        files = index.get("files", [])

        if drug_name:
            drug_name_lower = drug_name.lower()
            files = [f for f in files if f.get("drug_name", "").lower() == drug_name_lower]

        return files

    def find_by_drug(self, drug_name: str) -> list[dict]:
        """
        按药品名查找文件

        Args:
            drug_name: 药品名称

        Returns:
            文件信息列表
        """
        return self.list_files(drug_name)

    def find_by_time_range(self, start_time: str, end_time: str) -> list[dict]:
        """
        按时间范围查找文件

        Args:
            start_time: 开始时间（ISO 格式，如 "2026-03-01T00:00:00"）
            end_time: 结束时间（ISO 格式，如 "2026-03-31T23:59:59"）

        Returns:
            文件信息列表
        """
        index = self.get_index()
        files = index.get("files", [])

        result = []
        for f in files:
            created_at = f.get("created_at", "")
            if start_time <= created_at <= end_time:
                result.append(f)

        return result

    def get_file_path(self, filename: str) -> Optional[Path]:
        """
        获取文件的完整路径

        Args:
            filename: 文件名

        Returns:
            文件完整路径，如果文件不存在则返回 None
        """
        file_path = self.storage_dir / filename
        if file_path.exists():
            return file_path
        return None

    def delete_file(self, filename: str) -> bool:
        """
        删除文件

        Args:
            filename: 文件名

        Returns:
            是否删除成功
        """
        file_path = self.storage_dir / filename
        if file_path.exists():
            file_path.unlink()
            self.index_manager.remove_entry(filename)
            return True
        return False

    def get_storage_stats(self) -> dict:
        """
        获取存储统计信息

        Returns:
            统计信息字典
        """
        index = self.get_index()
        files = index.get("files", [])

        total_size = sum(f.get("size", 0) for f in files)

        type_counts = {}
        for f in files:
            file_type = f.get("type", "unknown")
            type_counts[file_type] = type_counts.get(file_type, 0) + 1

        return {
            "source_key": self.source_key,
            "source_name": self.source_name,
            "total_files": len(files),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "file_types": type_counts,
            "drug_count": len(index.get("drug_index", {})),
        }
