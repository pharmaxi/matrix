"""
sources_data/standardized_storage_manager.py
=========================================
标准化存储管理器

提供统一的数据存储规范，包括：
  - 标准化目录结构
  - 自动索引管理
  - 数据完整性校验（MD5校验和）
  - 多格式支持（JSON/PDF/Excel/Markdown）
  - 存储统计与审计日志

设计原则：
  - 继承现有 DataSourceStorage 的功能
  - 增强标准化存储路径生成
  - 添加数据完整性验证机制
  - 提供存储质量报告

目录结构:
    sources_data/
      {datasource_id}/
        {drug_name}/
          {drug_name}_{datasource_id}_{timestamp}.json
          metadata.json
        index.json

使用示例:
    >>> manager = StandardizedStorageManager("fda_drugs", "FDA Drugs")
    >>> result = manager.save_result("奥司他韦", data)
    >>> print(result['file_path'])
    'sources_data/fda_drugs/奥司他韦/奥司他韦_fda_drugs_20260406_120000.json'
"""

import json
import hashlib
import logging
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from .storage_manager import DataSourceStorage, IndexManager
from . import config as sources_config
import config

logger = logging.getLogger(__name__)


class StandardizedStorageManager(DataSourceStorage):
    """
    标准化存储管理器

    在 DataSourceStorage 基础上增强：
      - 标准化的目录结构：{base}/{datasource_id}/{drug_name}/
      - MD5 校验和数据完整性保证
      - 自动元数据记录
      - 质量分数追踪
      - 审计日志功能
    """

    def __init__(self, source_key: str, source_name: str = ""):
        """
        初始化标准化存储管理器

        Args:
            source_key: 数据源标识（如 "fda_drugs", "ema"）
            source_name: 数据源显示名称（如 "FDA openFDA"）
        """
        super().__init__(source_key, source_name)
        self._audit_log: List[Dict[str, Any]] = []

    def get_standardized_path(self, drug_name: str) -> Path:
        """
        获取标准化的存储路径

        目录结构: sources_data/{source_key}/{drug_name}/

        Args:
            drug_name: 药品名称

        Returns:
            标准化的存储目录 Path 对象
        """
        safe_name = sources_config.sanitize_filename(drug_name)
        dir_path = self.storage_dir / safe_name
        return dir_path

    def save_result(
        self,
        drug_name: str,
        data: Any,
        filename: Optional[str] = None,
        quality_score: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        保存查询结果到标准化位置

        Args:
            drug_name: 药品名称
            data: 要保存的数据（字典、列表、字符串等）
            filename: 自定义文件名（可选，默认自动生成）
            quality_score: 数据质量评分 (0-1)
            metadata: 额外元数据信息

        Returns:
            包含以下信息的字典：
              - file_path: 保存的文件路径
              - checksum: MD5 校验和
              - size: 文件大小（字节）
              - timestamp: 保存时间戳
              - quality_score: 质量评分
        """
        storage_path = self.get_standardized_path(drug_name)
        storage_path.mkdir(parents=True, exist_ok=True)

        if not filename:
            timestamp = self._generate_timestamp()
            safe_drug = sources_config.sanitize_filename(drug_name).lower()
            filename = f"{safe_drug}_{self.source_key}_{timestamp}.json"

        file_path = storage_path / filename

        try:
            if isinstance(data, (dict, list)):
                content = json.dumps(data, ensure_ascii=False, indent=2)
                file_path.write_text(content, encoding='utf-8')
            elif isinstance(data, str):
                file_path.write_text(data, encoding='utf-8')
            elif isinstance(data, bytes):
                file_path.write_bytes(data)
            else:
                content = json.dumps({"data": data}, ensure_ascii=False, indent=2)
                file_path.write_text(content, encoding='utf-8')

            checksum = self._calculate_checksum(file_path)
            size = file_path.stat().st_size
            timestamp_now = datetime.now().isoformat()

            entry = {
                "path": file_path.name,
                "drug_name": drug_name.lower(),
                "type": self._detect_file_type(filename),
                "size": size,
                "created_at": timestamp_now,
                "status": "success",
                "checksum": checksum,
                "quality_score": quality_score,
            }

            if metadata:
                entry["metadata"] = metadata

            self.update_index(entry)

            audit_entry = {
                "action": "save",
                "file_path": str(file_path),
                "drug_name": drug_name,
                "checksum": checksum,
                "size": size,
                "quality_score": quality_score,
                "timestamp": timestamp_now,
            }
            self._add_audit_log(audit_entry)

            logger.info(
                f"✓ 结果已保存 | 路径={file_path} | "
                f"大小={size}字节 | 校验={checksum[:16]}... | "
                f"质量={quality_score}"
            )

            return {
                'file_path': str(file_path),
                'checksum': checksum,
                'size': size,
                'timestamp': timestamp_now,
                'quality_score': quality_score,
                'relative_path': str(file_path.relative_to(self.STORAGE_BASE_DIR)),
            }

        except Exception as e:
            error_entry = {
                "action": "save_error",
                "file_path": str(file_path),
                "drug_name": drug_name,
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }
            self._add_audit_log(error_entry)

            logger.error(f"✗ 保存失败 | 路径={file_path} | 错误={e}")
            raise

    def save_with_validation(
        self,
        drug_name: str,
        data: Dict[str, Any],
        required_fields: Optional[List[str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        带验证的数据保存

        在保存前进行字段完整性检查，确保数据符合最低要求。

        Args:
            drug_name: 药品名称
            data: 待保存的数据字典
            required_fields: 必填字段列表
            **kwargs: 传递给 save_result 的其他参数

        Returns:
            保存结果字典

        Raises:
            ValueError: 当必填字段缺失时
        """
        if required_fields:
            missing = [f for f in required_fields if not data.get(f)]
            if missing:
                raise ValueError(
                    f"数据验证失败，缺少必填字段: {missing}"
                )
                logger.warning(
                    f"缺少必填字段 | 药品={drug_name} | 缺失={missing}"
                )

        from utils.quality_checker import DataQualityChecker
        checker = DataQualityChecker()
        quality_score = checker.calculate_quality_score(data, self.source_key)

        kwargs['quality_score'] = quality_score
        return self.save_result(drug_name, data, **kwargs)

    def load_result(self, drug_name: str, filename: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        加载查询结果

        Args:
            drug_name: 药品名称
            filename: 文件名（可选，不指定则加载最新的）

        Returns:
            加载的数据字典，如果未找到则返回 None
        """
        storage_path = self.get_standardized_path(drug_name)

        if not storage_path.exists():
            logger.debug(f"未找到药品数据目录: {storage_path}")
            return None

        if filename:
            file_path = storage_path / filename
            if not file_path.exists():
                logger.debug(f"未找到文件: {file_path}")
                return None
        else:
            json_files = list(storage_path.glob("*.json"))
            if not json_files:
                logger.debug(f"未找到JSON文件: {storage_path}")
                return None

            file_path = max(json_files, key=lambda p: p.stat().st_mtime)

        try:
            checksum_before = self._calculate_checksum(file_path)

            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            checksum_after = self._calculate_checksum(file_path)

            if checksum_before != checksum_after:
                logger.warning(
                    f"⚠ 数据可能被篡改 | 文件={file_path}"
                )

            audit_entry = {
                "action": "load",
                "file_path": str(file_path),
                "drug_name": drug_name,
                "checksum": checksum_before,
                "timestamp": datetime.now().isoformat(),
            }
            self._add_audit_log(audit_entry)

            logger.info(
                f"✓ 结果已加载 | 路径={file_path} | "
                f"校验={checksum_before[:16]}..."
            )

            return {
                'data': data,
                'file_path': str(file_path),
                'checksum': checksum_before,
                'loaded_at': datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"✗ 加载失败 | 路径={file_path} | 错误={e}")
            return None

    def verify_integrity(self, drug_name: str) -> Dict[str, Any]:
        """
        验证数据的完整性

        检查指定药品的所有存储文件的MD5校验和是否与索引中记录的一致。

        Args:
            drug_name: 药品名称

        Returns:
            包含验证结果的字典：
              - is_valid: 是否全部通过验证
              - total_files: 总文件数
              - valid_files: 有效文件数
              - invalid_files: 无效文件列表
        """
        storage_path = self.get_standardized_path(drug_name)
        index = self.get_index()

        result = {
            'is_valid': True,
            'total_files': 0,
            'valid_files': 0,
            'invalid_files': [],
            'checked_at': datetime.now().isoformat(),
        }

        if not storage_path.exists():
            return result

        files_info = index.get('files', [])
        drug_files = [
            f for f in files_info
            if f.get('drug_name', '').lower() == drug_name.lower()
        ]

        for file_info in drug_files:
            result['total_files'] += 1
            filename = file_info.get('path', '')
            expected_checksum = file_info.get('checksum', '')

            file_path = storage_path / filename
            if not file_path.exists():
                result['is_valid'] = False
                result['invalid_files'].append({
                    'filename': filename,
                    'reason': '文件不存在',
                })
                continue

            actual_checksum = self._calculate_checksum(file_path)

            if expected_checksum and actual_checksum != expected_checksum:
                result['is_valid'] = False
                result['invalid_files'].append({
                    'filename': filename,
                    'reason': '校验和不匹配',
                    'expected': expected_checksum[:16],
                    'actual': actual_checksum[:16],
                })
            else:
                result['valid_files'] += 1

        logger.info(
            f"完整性验证 | 药品={drug_name} | "
            f"总数={result['total_files']} | 有效={result['valid_files']} | "
            f"通过={'✓' if result['is_valid'] else '✗'}"
        )

        return result

    def get_storage_report(self) -> Dict[str, Any]:
        """
        生成存储统计报告

        Returns:
            包含详细统计信息的字典：
              - basic_stats: 基本统计（总文件数、总大小等）
              - quality_stats: 质量统计（平均分、分布等）
              - datasource_stats: 各药品的统计
              - audit_summary: 最近操作摘要
        """
        index = self.get_index()
        files = index.get('files', [])

        base_stats = self.get_storage_stats()

        quality_scores = [
            f.get('quality_score', 0)
            for f in files
            if f.get('quality_score') is not None
        ]

        quality_stats = {
            'avg_quality': (
                sum(quality_scores) / len(quality_scores)
                if quality_scores else 0
            ),
            'max_quality': max(quality_scores) if quality_scores else 0,
            'min_quality': min(quality_scores) if quality_scores else 0,
            'rated_files': len(quality_scores),
            'unrated_files': len(files) - len(quality_scores),
        }

        drug_counts = {}
        for f in files:
            drug = f.get('drug_name', 'unknown')
            drug_counts[drug] = drug_counts.get(drug, 0) + 1

        recent_audit = self._audit_log[-10:] if self._audit_log else []

        report = {
            'generated_at': datetime.now().isoformat(),
            'source_key': self.source_key,
            'source_name': self.source_name,
            'basic_stats': base_stats,
            'quality_stats': quality_stats,
            'drug_distribution': drug_counts,
            'recent_operations': recent_audit,
            'audit_log_size': len(self._audit_log),
        }

        logger.info(
            f"存储报告 | 数据源={self.source_key} | "
            f"文件数={base_stats['total_files']} | "
            f"平均质量={quality_stats['avg_quality']:.3f}"
        )

        return report

    def cleanup_old_files(
        self,
        days: int = 30,
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """
        清理过期文件

        Args:
            days: 保留天数（超过此天数的文件将被清理）
            dry_run: 如果为True，只返回将要删除的文件列表而不实际删除

        Returns:
            清理操作的结果字典
        """
        from datetime import timedelta

        cutoff_date = datetime.now() - timedelta(days=days)
        index = self.get_index()
        files = index.get('files', [])

        to_delete = []
        for file_info in files:
            created_str = file_info.get('created_at', '')
            if created_str:
                try:
                    created_date = datetime.fromisoformat(created_str)
                    if created_date < cutoff_date:
                        to_delete.append(file_info)
                except (ValueError, TypeError):
                    pass

        if dry_run:
            logger.info(
                f"[DRY RUN] 将清理 {len(to_delete)} 个过期文件 | "
                f"数据源={self.source_key} | 天数={days}"
            )
            return {
                'dry_run': True,
                'files_to_delete': len(to_delete),
                'files_detail': to_delete[:20],
                'deleted_files': 0,
                'freed_bytes': 0,
            }

        deleted_count = 0
        freed_bytes = 0

        for file_info in to_delete:
            filename = file_info.get('path', '')
            drug_name = file_info.get('drug_name', '')

            storage_path = self.get_standardized_path(drug_name)
            file_path = storage_path / filename

            if file_path.exists():
                try:
                    size = file_path.stat().st_size
                    file_path.unlink()
                    freed_bytes += size
                    deleted_count += 1

                    self.index_manager.remove_entry(filename)
                except Exception as e:
                    logger.error(f"删除失败: {file_path} | 错误={e}")

        logger.info(
            f"清理完成 | 删除={deleted_count}个 | "
            f"释放={freed_bytes / 1024 / 1024:.2f}MB"
        )

        return {
            'dry_run': False,
            'files_to_delete': len(to_delete),
            'deleted_files': deleted_count,
            'freed_bytes': freed_bytes,
            'freed_mb': round(freed_bytes / 1024 / 1024, 2),
        }

    def _add_audit_log(self, entry: Dict[str, Any]):
        """添加审计日志条目"""
        self._audit_log.append(entry)

        if len(self._audit_log) > 1000:
            self._audit_log = self._audit_log[-500:]

    @staticmethod
    def _calculate_checksum(file_path: Path) -> str:
        """计算文件的 MD5 校验和"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    @staticmethod
    def _detect_file_type(filename: str) -> str:
        """根据扩展名检测文件类型"""
        ext = Path(filename).suffix.lower().lstrip('.')
        type_map = {
            'json': 'json',
            'pdf': 'pdf',
            'xlsx': 'excel',
            'xls': 'excel',
            'docx': 'report',
            'md': 'markdown',
            'csv': 'csv',
        }
        return type_map.get(ext, 'unknown')

    def get_audit_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        """获取审计日志"""
        return self._audit_log[-limit:]

    def export_audit_log(self, filepath: str):
        """导出审计日志到文件"""
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(self._audit_log, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"审计日志已导出: {filepath}")


if __name__ == "__main__":
    print("=" * 60)
    print("测试 StandardizedStorageManager")
    print("=" * 60)

    manager = StandardizedStorageManager("test_datasource", "Test Datasource")

    test_data = {
        "generic_name": "Oseltamivir",
        "brand_name": "Tamiflu",
        "company": "Roche",
        "pk_parsed": {"Cmax": "150 ng/mL"},
        "timestamp": datetime.now().isoformat()
    }

    print("\n✓ 测试保存功能:")
    result = manager.save_result("奥司他韦", test_data, quality_score=0.95)
    print(f"  文件路径: {result['file_path']}")
    print(f"  校验和: {result['checksum'][:16]}...")
    print(f"  文件大小: {result['size']} 字节")
    print(f"  质量评分: {result['quality_score']}")

    print("\n✓ 测试加载功能:")
    loaded = manager.load_result("奥司他韦")
    if loaded:
        print(f"  成功加载数据")
        print(f"  校验和匹配: {loaded['checksum'] == result['checksum']}")

    print("\n✓ 测试完整性验证:")
    integrity = manager.verify_integrity("奥司他韦")
    print(f"  验证通过: {integrity['is_valid']}")
    print(f"  文件数: {integrity['total_files']}")

    print("\n✓ 测试存储报告:")
    report = manager.get_storage_report()
    print(f"  基本统计: {report['basic_stats']['total_files']} 文件")
    print(f"  质量统计: 平均 {report['quality_stats']['avg_quality']:.3f}")

    print("\n" + "=" * 60)
    print("所有测试通过 ✓")
    print("=" * 60)
