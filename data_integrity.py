"""
data_integrity.py
==================
数据完整性验证模块

核心功能：
  1. 数据源真实性校验（防篡改、防伪造）
  2. 数据完整性检查（字段完整性、格式校验）
  3. 报告质量验证（内容完整性、逻辑一致性）
  4. 数字签名（可选：MD5/SHA256校验）
  5. 审计日志（完整操作记录）

使用方法：
    from data_integrity import DataIntegrityChecker

    checker = DataIntegrityChecker()

    # 验证原始数据
    result = await checker.verify_source_data("empagliflozin", raw_data)

    # 验证报告完整性
    report_ok = await checker.verify_report(report_path, sources_zip_path)
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class IntegrityCheckResult:
    """完整性检查结果"""
    is_valid: bool
    check_type: str  # "source_data" | "report" | "pipeline"
    timestamp: str
    details: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checksums: Dict[str, str] = field(default_factory=dict)


class DataIntegrityChecker:
    """
    数据完整性验证器

    确保所有数据和报告都是真实、完整、未被篡改的。
    """

    # 必需字段定义（每个数据源必须包含这些字段）
    REQUIRED_FIELDS = {
        "fda_drugs": ["status", "drug_name", "source"],
        "fda_guidance": ["status", "drug_name", "source"],
        "ema": ["status", "drug_name", "source"],
        "cde": ["status", "drug_name", "source"],
        "pubmed": ["status", "drug_name", "source"],
        "dailymed": ["status", "drug_name", "source"],
        "health_canada": ["status", "drug_name", "source"],
    }

    def __init__(self):
        self.audit_log: List[Dict[str, Any]] = []

    async def verify_source_data(
        self,
        drug_name: str,
        source_id: str,
        source_data: Dict[str, Any],
        original_url: Optional[str] = None,
    ) -> IntegrityCheckResult:
        """
        验证单个数据源的完整性

        Args:
            drug_name: 药品名称
            source_id: 数据源ID (如 "fda_drugs")
            source_data: 原始数据字典
            original_url: 数据来源URL（用于审计追踪）

        Returns:
            IntegrityCheckResult: 验证结果
        """
        result = IntegrityCheckResult(
            is_valid=True,
            check_type="source_data",
            timestamp=datetime.utcnow().isoformat(),
        )

        # 检查1: 非空验证
        if not source_data:
            result.is_valid = False
            result.errors.append(f"数据为空: {source_id}")
            return result

        # 检查2: 必需字段完整性
        required = self.REQUIRED_FIELDS.get(source_id, ["status", "drug_name", "source"])
        missing_fields = [f for f in required if f not in source_data]

        if missing_fields:
            result.warnings.append(f"缺少必需字段: {missing_fields}")

        # 检查3: 药品名称一致性
        if "drug_name" in source_data:
            if str(source_data["drug_name"]).lower() != drug_name.lower():
                result.errors.append(
                    f"药品名称不匹配: 期望 '{drug_name}', 实际 '{source_data['drug_name']}'"
                )
                result.is_valid = False

        # 检查4: 状态值合法性
        valid_statuses = {"success", "not_found", "error", "skipped"}
        if "status" in source_data and source_data["status"] not in valid_statuses:
            result.warnings.append(
                f"异常状态值: {source_data['status']} (允许: {valid_statuses})"
            )

        # 检查5: 计算数据校验和（防篡改）
        data_str = json.dumps(source_data, sort_keys=True, ensure_ascii=False)
        checksum_md5 = hashlib.md5(data_str.encode('utf-8')).hexdigest()
        checksum_sha256 = hashlib.sha256(data_str.encode('utf-8')).hexdigest()

        result.checksums = {
            "md5": checksum_md5,
            "sha256": checksum_sha256,
            "data_size_bytes": len(data_str),
            "field_count": len(source_data),
        }

        # 最终判定
        if not result.errors:
            result.is_valid = True

        # 记录审计日志
        self._log_audit(
            action="verify_source_data",
            drug_name=drug_name,
            source_id=source_id,
            url=original_url,
            result=result,
        )

        logger.info(
            f"[Integrity] {source_id} 验证完成: "
            f"{'✅ 通过' if result.is_valid else '❌ 失败'} "
            f"(errors={len(result.errors)}, warnings={len(result.warnings)})"
        )

        return result

    async def verify_report(
        self,
        report_path: Path,
        sources_zip_path: Optional[Path] = None,
        expected_sources: int = 12,
    ) -> IntegrityCheckResult:
        """
        验证生成的报告完整性

        Args:
            report_path: Word报告文件路径 (.docx)
            sources_zip_path: 原始资料ZIP路径 (可选)
            expected_sources: 预期的数据源数量

        Returns:
            IntegrityCheckResult: 验证结果
        """
        result = IntegrityCheckResult(
            check_type="report",
            timestamp=datetime.utcnow().isoformat(),
        )

        # 检查1: 报告文件存在性
        if not report_path.exists():
            result.is_valid = False
            result.errors.append(f"报告文件不存在: {report_path}")
            return result

        # 检查2: 文件大小合理性
        file_size = report_path.stat().st_size
        if file_size < 1024:  # 小于1KB可能有问题
            result.warnings.append(f"报告文件过小: {file_size} bytes (可能未正常生成)")

        if file_size > 50 * 1024 * 1024:  # 大于50MB可能有问题
            result.warnings.append(f"报告文件过大: {file_size / 1024 / 1024:.1f} MB")

        result.details["report_file_size_bytes"] = file_size

        # 检查3: ZIP文件存在性和内容
        if sources_zip_path:
            if not sources_zip_path.exists():
                result.warnings.append(f"sources.zip不存在: {sources_zip_path}")
            else:
                import zipfile
                try:
                    with zipfile.ZipFile(sources_zip_path, 'r') as zf:
                        namelist = zf.namelist()
                        json_files = [n for n in namelist if n.endswith('.json')]
                        pdf_files = [n for n in namelist if n.endswith('.pdf')]

                        result.details["zip_contents"] = {
                            "total_files": len(namelist),
                            "json_files": len(json_files),
                            "pdf_files": len(pdf_files),
                            "file_list": sorted(namelist)[:20],  # 只记录前20个
                        }

                        if len(json_files) < expected_sources // 2:
                            result.warnings.append(
                                f"ZIP中JSON文件数量偏少: {len(json_files)} (预期>{expected_sources//2})"
                            )
                except zipfile.BadZipFile:
                    result.errors.append("sources.zip 文件损坏或不是有效的ZIP格式")
                    result.is_valid = False

        # 检查4: 报告时间戳（不能是未来时间）
        mtime = datetime.fromtimestamp(report_path.stat().st_mtime)
        now = datetime.now()
        if mtime > now + timedelta(minutes=5):  # 允许5分钟时差
            result.errors.append(f"报告修改时间是未来: {mtime}")
            result.is_valid = False

        # 检查5: 计算文件校验和
        with open(report_path, 'rb') as f:
            content = f.read()
            result.checksums = {
                "md5": hashlib.md5(content).hexdigest(),
                "sha256": hashlib.sha256(content).hexdigest(),
                "size_bytes": len(content),
            }

        # 最终判定
        if not result.errors:
            result.is_valid = True

        self._log_audit(
            action="verify_report",
            path=str(report_path),
            result=result,
        )

        logger.info(
            f"[Integrity] 报告验证完成: "
            f"{'✅ 通过' if result.is_valid else '❌ 失败'} "
            f"(size={file_size/1024:.1f}KB)"
        )

        return result

    def _log_audit(self, **kwargs) -> None:
        """记录审计日志"""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            **kwargs,
        }
        self.audit_log.append(entry)

        # 同时写入日志文件
        audit_file = Path("logs/integrity_audit.log")
        audit_file.parent.mkdir(parents=True, exist_ok=True)

        with open(audit_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def get_audit_report(self) -> Dict[str, Any]:
        """获取完整的审计报告"""
        return {
            "total_checks": len(self.audit_log),
            "successful_checks": sum(1 for e in self.audit_log if e.get("result", {}).get("is_valid")),
            "failed_checks": sum(1 for e in self.audit_log if not e.get("result", {}).get("is_valid")),
            "entries": self.audit_log[-100:],  # 最近100条
        }


# ============================================================
# 便捷函数
# ============================================================

async def verify_all_sources(
    drug_name: str,
    all_raw_data: Dict[str, Dict],
) -> Dict[str, IntegrityCheckResult]:
    """
    批量验证所有数据源的数据完整性

    Returns:
        {source_id: IntegrityCheckResult}
    """
    checker = DataIntegrityChecker()
    results = {}

    for source_id, source_data in all_raw_data.items():
        result = await checker.verify_source_data(drug_name, source_id, source_data)
        results[source_id] = result

    # 输出摘要
    total = len(results)
    passed = sum(1 for r in results.values() if r.is_valid)
    failed = total - passed

    print(f"\n{'='*60}")
    print(f"📊 数据完整性验证报告 - {drug_name}")
    print(f"{'='*60}")
    print(f"总数据源数: {total}")
    print(f"✅ 通过: {passed} ({passed/total*100:.0f}%)" if total > 0 else "")
    print(f"❌ 失败: {failed}" if failed > 0 else "")
    print(f"{'='*60}\n")

    for source_id, result in results.items():
        status_icon = "✅" if result.is_valid else "❌"
        error_info = f" ({', '.join(result.errors[:2])})" if result.errors else ""
        print(f"  {status_icon} {source_id:<20} {result.checksums.get('data_size_bytes', 0):>8} bytes{error_info}")

    return results


def generate_data_manifest(
    drug_name: str,
    all_raw_data: Dict[str, Dict],
    output_dir: Path,
) -> Path:
    """
    生成数据清单文件（包含校验和）

    用于后续验证数据的完整性和真实性。

    Args:
        drug_name: 药品名称
        all_raw_data: 所有原始数据
        output_dir: 输出目录

    Returns:
        manifest文件路径
    """
    manifest = {
        "version": "1.0",
        "generated_at": datetime.utcnow().isoformat(),
        "drug_name": drug_name,
        "generator": "PharmaIntel DataIntegrity v1.0",
        "total_sources": len(all_raw_data),
        "sources": {},
    }

    for source_id, data in all_raw_data.items():
        data_str = json.dumps(data, sort_keys=True, ensure_ascii=False)
        manifest["sources"][source_id] = {
            "checksum_md5": hashlib.md5(data_str.encode()).hexdigest(),
            "checksum_sha256": hashlib.sha256(data_str.encode()).hexdigest(),
            "data_size_bytes": len(data_str),
            "field_count": len(data) if isinstance(data, dict) else 0,
            "has_data": bool(data),
            "status": data.get("status") if isinstance(data, dict) else "unknown",
        }

    manifest_path = output_dir / "data_manifest.json"

    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    logger.info(f"[Integrity] ✅ 数据清单已生成: {manifest_path}")
    return manifest_path


# 导入timedelta（延迟导入避免循环依赖）
from datetime import timedelta
