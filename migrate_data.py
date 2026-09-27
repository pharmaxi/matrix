"""
历史数据迁移脚本

将 output/ 和 cache/ 目录下的历史数据迁移到 sources_data/ 目录结构中。

功能：
  - 迁移 output/ 目录下的历史文件
  - 迁移 cache/ 目录下的历史文件
  - 迁移 single_source_tests 目录下的文件
  - 生成迁移报告

使用方法：
  python migrate_data.py              # 执行迁移
  python migrate_data.py --dry-run    # 仅预览，不执行实际迁移
"""

import json
import shutil
import re
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional
import sys

sys.path.insert(0, str(Path(__file__).parent))

from sources_data import (
    get_storage,
    SOURCE_DIR_MAPPING,
    SOURCE_KEY_MAP,
    GlobalIndexManager,
    sanitize_filename,
    init_source_directories,
)


SOURCE_FILE_MAPPING = {
    "ema.json": "ema",
    "fda_drugs.json": "fda_drugs",
    "fda_guidance.json": "fda_guidance",
    "cde_trials.json": "cde",
    "pmda.json": "pmda",
    "nmpa.json": "nmpa",
    "fda_review.json": "fda_review",
    "cde_yzxpj.json": "cde_yzxpj",
    "pubmed.json": "pubmed",
    "dailymed.json": "dailymed",
    "ich_m13a.json": "ich_m13a",
    "sources.json": None,
}

SOURCE_PREFIX_MAPPING = {
    "01_CDE参比制剂目录": "cde_reflisted",
    "02_FDA_openFDA": "fda_drugs",
    "03_FDA_PSG": "fda_guidance",
    "04_CDE临床试验": "cde",
    "05_EMA": "ema",
    "06_PMDA": "pmda",
    "07_NMPA": "nmpa",
    "08_FDA_Review": "fda_review",
    "09_CDE一致性评价": "cde_yzxpj",
    "10_PubMed": "pubmed",
    "11_DailyMed": "dailymed",
    "12_ICH_M13A": "ich_m13a",
}

SOURCE_NAME_TO_KEY = {
    "ema": "05_ema",
    "EMA": "05_ema",
    "fda_drugs": "02_fda_drugs",
    "fda_guidance": "03_fda_guidance",
    "cde": "04_cde_trials",
    "pmda": "06_pmda",
    "nmpa": "07_nmpa",
    "fda_review": "08_fda_review",
    "cde_yzxpj": "09_cde_yzxpj",
    "pubmed": "10_pubmed",
    "dailymed": "11_dailymed",
    "ich_m13a": "12_ich_m13a",
    "cde_reflisted": "01_cde_reflisted",
    "CDE参比制剂": "01_cde_reflisted",
    "FDA openFDA": "02_fda_drugs",
    "FDA PSG": "03_fda_guidance",
    "CDE临床试验": "04_cde_trials",
    "PMDA": "06_pmda",
    "NMPA": "07_nmpa",
    "FDA Review": "08_fda_review",
    "CDE一致性评价": "09_cde_yzxpj",
    "PubMed": "10_pubmed",
    "DailyMed": "11_dailymed",
    "ICH M13A": "12_ich_m13a",
    "fda": "02_fda_drugs",
    "FDA": "02_fda_drugs",
}


def extract_drug_name_from_dir(dir_name: str) -> Optional[str]:
    """
    从目录名提取药品名称

    Args:
        dir_name: 目录名（如 "dapagliflozin_20260328_103109"）

    Returns:
        药品名称，如果无法提取则返回 None
    """
    parts = dir_name.split("_")
    if len(parts) >= 1:
        return parts[0].lower()
    return None


def extract_drug_name_from_json(data: dict) -> Optional[str]:
    """
    从 JSON 数据中提取药品名称

    Args:
        data: JSON 数据字典

    Returns:
        药品名称
    """
    if "drug_name" in data:
        return data["drug_name"].lower()
    if "drug" in data:
        return data["drug"].lower()
    if "test_info" in data:
        test_info = data["test_info"]
        if "mapped_inn" in test_info:
            return test_info["mapped_inn"].lower()
        if "original_input" in test_info:
            return test_info["original_input"].lower()
    if "query_result" in data:
        query_result = data["query_result"]
        if "drug_name" in query_result:
            return query_result["drug_name"].lower()
    if "data_preview" in data:
        data_preview = data["data_preview"]
        if "drug_name" in data_preview:
            return data_preview["drug_name"].lower()
    return None


def extract_source_from_json(data: dict) -> Optional[str]:
    """
    从 JSON 数据中提取数据源

    Args:
        data: JSON 数据字典

    Returns:
        数据源键名（完整格式，如 "01_cde_reflisted"）
    """
    if "source" in data:
        source = data["source"]
        if source in SOURCE_NAME_TO_KEY:
            return SOURCE_NAME_TO_KEY[source]
        if source in SOURCE_KEY_MAP:
            return SOURCE_KEY_MAP[source]
        if source in SOURCE_PREFIX_MAPPING:
            short_key = SOURCE_PREFIX_MAPPING[source]
            return SOURCE_KEY_MAP.get(short_key, short_key)
        source_lower = source.lower()
        if source_lower in SOURCE_NAME_TO_KEY:
            return SOURCE_NAME_TO_KEY[source_lower]
        if source_lower in SOURCE_KEY_MAP:
            return SOURCE_KEY_MAP[source_lower]
        return None
    if "test_info" in data:
        test_info = data["test_info"]
        if "source_key" in test_info:
            source_key = test_info["source_key"]
            if source_key in SOURCE_NAME_TO_KEY:
                return SOURCE_NAME_TO_KEY[source_key]
            if source_key in SOURCE_PREFIX_MAPPING:
                short_key = SOURCE_PREFIX_MAPPING[source_key]
                return SOURCE_KEY_MAP.get(short_key, short_key)
            if source_key in SOURCE_KEY_MAP:
                return SOURCE_KEY_MAP[source_key]
            source_key_lower = source_key.lower()
            if source_key_lower in SOURCE_NAME_TO_KEY:
                return SOURCE_NAME_TO_KEY[source_key_lower]
    if "query_result" in data:
        query_result = data["query_result"]
        if "source" in query_result:
            source = query_result["source"]
            if source in SOURCE_NAME_TO_KEY:
                return SOURCE_NAME_TO_KEY[source]
            if source in SOURCE_KEY_MAP:
                return SOURCE_KEY_MAP[source]
            if source in SOURCE_PREFIX_MAPPING:
                short_key = SOURCE_PREFIX_MAPPING[source]
                return SOURCE_KEY_MAP.get(short_key, short_key)
            source_lower = source.lower()
            if source_lower in SOURCE_NAME_TO_KEY:
                return SOURCE_NAME_TO_KEY[source_lower]
    if "data_preview" in data:
        data_preview = data["data_preview"]
        if "source" in data_preview:
            source = data_preview["source"]
            if source in SOURCE_NAME_TO_KEY:
                return SOURCE_NAME_TO_KEY[source]
    return None


def parse_single_source_filename(filename: str) -> Optional[dict]:
    """
    解析 single_source_tests 文件名

    文件名格式: {source_prefix}_{drug_name}_{timestamp}.{ext}
    例如: 05_EMA_奥司他韦_20260330_090235.json

    Args:
        filename: 文件名

    Returns:
        解析结果字典，包含 source_key, drug_name, timestamp
    """
    stem = Path(filename).stem
    ext = Path(filename).suffix.lower()

    for prefix, source_key in SOURCE_PREFIX_MAPPING.items():
        if stem.startswith(prefix + "_"):
            remaining = stem[len(prefix) + 1:]
            parts = remaining.rsplit("_", 2)
            if len(parts) >= 3:
                drug_name = "_".join(parts[:-2])
                timestamp = "_".join(parts[-2:])
                return {
                    "source_key": source_key,
                    "drug_name": drug_name,
                    "timestamp": timestamp,
                    "ext": ext.lstrip("."),
                }
            elif len(parts) == 2:
                return {
                    "source_key": source_key,
                    "drug_name": parts[0],
                    "timestamp": parts[1],
                    "ext": ext.lstrip("."),
                }
            elif len(parts) == 1:
                return {
                    "source_key": source_key,
                    "drug_name": parts[0],
                    "timestamp": None,
                    "ext": ext.lstrip("."),
                }
    return None


def parse_cde_excel_filename(filename: str) -> Optional[dict]:
    """
    解析 CDE Excel 文件名

    文件名格式: CDE_{drug_name}_{timestamp}.xlsx
    例如: CDE_褪黑素颗粒_20260329_222449.xlsx

    Args:
        filename: 文件名

    Returns:
        解析结果字典
    """
    stem = Path(filename).stem
    if not stem.startswith("CDE_"):
        return None

    remaining = stem[4:]
    parts = remaining.rsplit("_", 2)
    if len(parts) >= 3:
        drug_name = "_".join(parts[:-2])
        timestamp = "_".join(parts[-2:])
    else:
        drug_name = remaining
        timestamp = None

    return {
        "source_key": "cde_reflisted",
        "drug_name": drug_name,
        "timestamp": timestamp,
    }


def migrate_json_file(
    source_path: Path,
    sources_data_dir: Path,
    dry_run: bool = False,
    default_drug_name: str = None,
    default_source_key: str = None
) -> dict:
    """
    迁移单个 JSON 文件

    Args:
        source_path: 源文件路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式
        default_drug_name: 默认药品名称（从目录名提取）
        default_source_key: 默认数据源键名（从文件名提取）

    Returns:
        迁移结果字典
    """
    result = {
        "source_path": str(source_path),
        "target_path": None,
        "status": "failed",
        "error": None,
    }

    try:
        with open(source_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not data:
            result["error"] = "JSON 文件为空"
            return result

        drug_name = extract_drug_name_from_json(data)
        if not drug_name and default_drug_name:
            drug_name = default_drug_name

        source_key = extract_source_from_json(data)
        if not source_key and default_source_key:
            source_key = default_source_key

        if not drug_name:
            result["error"] = "无法从 JSON 中提取药品名称"
            return result

        if not source_key:
            result["error"] = "无法从 JSON 中提取数据源"
            return result

        if source_key not in SOURCE_DIR_MAPPING:
            result["error"] = f"未知的数据源: {source_key}"
            return result

        storage = get_storage(source_key)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_filename = f"{sanitize_filename(drug_name).lower()}_{timestamp}.json"
        target_path = storage.get_storage_dir() / target_filename

        result["target_path"] = str(target_path)

        if dry_run:
            result["status"] = "dry_run"
            return result

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        storage.update_index({
            "path": target_filename,
            "drug_name": drug_name.lower(),
            "type": "json",
            "size": target_path.stat().st_size,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "success",
            "migrated_from": str(source_path),
        })

        result["status"] = "success"

    except json.JSONDecodeError as e:
        result["error"] = f"JSON 解析错误: {e}"
    except Exception as e:
        result["error"] = str(e)

    return result


def migrate_pdf_file(
    source_path: Path,
    sources_data_dir: Path,
    dry_run: bool = False
) -> dict:
    """
    迁移单个 PDF 文件

    Args:
        source_path: 源文件路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式

    Returns:
        迁移结果字典
    """
    result = {
        "source_path": str(source_path),
        "target_path": None,
        "status": "failed",
        "error": None,
    }

    try:
        filename = source_path.name

        if filename.startswith("ema_smpc_"):
            source_key = "ema"
            product_name = filename[9:-4] if filename.endswith(".pdf") else filename[9:]
            drug_name = source_path.parent.parent.name
        elif filename.startswith("ich_m13a"):
            source_key = "ich_m13a"
            product_name = "ich_m13a"
            drug_name = source_path.parent.parent.name
        else:
            result["error"] = f"未知的 PDF 文件格式: {filename}"
            return result

        storage = get_storage(source_key)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_drug_name = sanitize_filename(drug_name).lower()
        safe_product = sanitize_filename(product_name)
        target_filename = f"{safe_drug_name}_{safe_product}_{timestamp}.pdf"
        target_path = storage.get_storage_dir() / target_filename

        result["target_path"] = str(target_path)

        if dry_run:
            result["status"] = "dry_run"
            return result

        shutil.copy2(source_path, target_path)

        storage.update_index({
            "path": target_filename,
            "drug_name": drug_name.lower(),
            "type": "pdf",
            "size": target_path.stat().st_size,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "success",
            "product_name": product_name,
            "migrated_from": str(source_path),
        })

        result["status"] = "success"

    except Exception as e:
        result["error"] = str(e)

    return result


def migrate_excel_file(
    source_path: Path,
    sources_data_dir: Path,
    dry_run: bool = False
) -> dict:
    """
    迁移单个 Excel 文件

    Args:
        source_path: 源文件路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式

    Returns:
        迁移结果字典
    """
    result = {
        "source_path": str(source_path),
        "target_path": None,
        "status": "failed",
        "error": None,
    }

    try:
        parsed = parse_cde_excel_filename(source_path.name)
        if not parsed:
            result["error"] = f"无法解析 Excel 文件名: {source_path.name}"
            return result

        drug_name = parsed["drug_name"]
        source_key = parsed["source_key"]

        storage = get_storage(source_key)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_filename = f"{sanitize_filename(drug_name).lower()}_{timestamp}.xlsx"
        target_path = storage.get_storage_dir() / target_filename

        result["target_path"] = str(target_path)

        if dry_run:
            result["status"] = "dry_run"
            return result

        shutil.copy2(source_path, target_path)

        storage.update_index({
            "path": target_filename,
            "drug_name": drug_name.lower(),
            "type": "excel",
            "size": target_path.stat().st_size,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "success",
            "migrated_from": str(source_path),
        })

        result["status"] = "success"

    except Exception as e:
        result["error"] = str(e)

    return result


def migrate_output_directory(
    output_dir: Path,
    sources_data_dir: Path,
    dry_run: bool = False
) -> dict:
    """
    迁移 output/ 目录下的历史文件

    Args:
        output_dir: output 目录路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式

    Returns:
        迁移结果字典
    """
    results = {
        "total_files": 0,
        "success_count": 0,
        "failed_count": 0,
        "skipped_count": 0,
        "details": [],
    }

    if not output_dir.exists():
        return results

    for item in output_dir.iterdir():
        if not item.is_dir():
            if item.suffix.lower() == ".xlsx":
                results["total_files"] += 1
                result = migrate_excel_file(item, sources_data_dir, dry_run)
                results["details"].append(result)
                if result["status"] == "success":
                    results["success_count"] += 1
                elif result["status"] == "dry_run":
                    results["success_count"] += 1
                else:
                    results["failed_count"] += 1
            continue

        if item.name in ["single_source_tests", "onebyone_tests", "code_review_20260330"]:
            continue

        drug_name = extract_drug_name_from_dir(item.name)
        if not drug_name:
            continue

        for file_path in item.iterdir():
            if not file_path.is_file():
                continue

            ext = file_path.suffix.lower()

            if ext == ".json":
                if file_path.name in SOURCE_FILE_MAPPING:
                    source_key_from_file = SOURCE_FILE_MAPPING[file_path.name]
                    if source_key_from_file:
                        full_source_key = SOURCE_KEY_MAP.get(source_key_from_file, source_key_from_file)
                    else:
                        full_source_key = None
                    results["total_files"] += 1
                    result = migrate_json_file(
                        file_path, sources_data_dir, dry_run,
                        default_drug_name=drug_name,
                        default_source_key=full_source_key
                    )
                    results["details"].append(result)
                    if result["status"] == "success":
                        results["success_count"] += 1
                    elif result["status"] == "dry_run":
                        results["success_count"] += 1
                    else:
                        results["failed_count"] += 1
                else:
                    results["skipped_count"] += 1

            elif ext == ".pdf":
                results["total_files"] += 1
                result = migrate_pdf_file(file_path, sources_data_dir, dry_run)
                results["details"].append(result)
                if result["status"] == "success":
                    results["success_count"] += 1
                elif result["status"] == "dry_run":
                    results["success_count"] += 1
                else:
                    results["failed_count"] += 1

            elif ext in [".docx", ".zip", ".txt"]:
                results["skipped_count"] += 1

    return results


def migrate_cache_directory(
    cache_dir: Path,
    sources_data_dir: Path,
    dry_run: bool = False
) -> dict:
    """
    迁移 cache/ 目录下的历史文件

    Args:
        cache_dir: cache 目录路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式

    Returns:
        迁移结果字典
    """
    results = {
        "total_files": 0,
        "success_count": 0,
        "failed_count": 0,
        "skipped_count": 0,
        "details": [],
    }

    if not cache_dir.exists():
        return results

    for drug_dir in cache_dir.iterdir():
        if not drug_dir.is_dir():
            if drug_dir.suffix.lower() == ".pdf":
                results["total_files"] += 1
                result = migrate_pdf_file(drug_dir, sources_data_dir, dry_run)
                results["details"].append(result)
                if result["status"] == "success":
                    results["success_count"] += 1
                elif result["status"] == "dry_run":
                    results["success_count"] += 1
                else:
                    results["failed_count"] += 1
            continue

        drug_name = drug_dir.name

        for file_path in drug_dir.iterdir():
            if not file_path.is_file():
                continue

            ext = file_path.suffix.lower()

            if ext == ".pdf":
                results["total_files"] += 1
                result = migrate_pdf_file(file_path, sources_data_dir, dry_run)
                results["details"].append(result)
                if result["status"] == "success":
                    results["success_count"] += 1
                elif result["status"] == "dry_run":
                    results["success_count"] += 1
                else:
                    results["failed_count"] += 1

            elif ext == ".json":
                if file_path.name.endswith(".pdf.json"):
                    results["skipped_count"] += 1
                else:
                    results["total_files"] += 1
                    result = migrate_json_file(
                        file_path, sources_data_dir, dry_run,
                        default_drug_name=drug_name
                    )
                    results["details"].append(result)
                    if result["status"] == "success":
                        results["success_count"] += 1
                    elif result["status"] == "dry_run":
                        results["success_count"] += 1
                    else:
                        results["failed_count"] += 1

            else:
                results["skipped_count"] += 1

    return results


def migrate_single_source_tests(
    output_dir: Path,
    sources_data_dir: Path,
    dry_run: bool = False
) -> dict:
    """
    迁移 single_source_tests 目录下的文件

    Args:
        output_dir: output 目录路径
        sources_data_dir: sources_data 目录路径
        dry_run: 是否为预览模式

    Returns:
        迁移结果字典
    """
    results = {
        "total_files": 0,
        "success_count": 0,
        "failed_count": 0,
        "skipped_count": 0,
        "details": [],
    }

    single_source_dir = output_dir / "single_source_tests"
    if not single_source_dir.exists():
        return results

    for file_path in single_source_dir.iterdir():
        if not file_path.is_file():
            continue

        ext = file_path.suffix.lower()

        if ext == ".json":
            parsed = parse_single_source_filename(file_path.name)
            if parsed:
                source_key = parsed.get("source_key")
                drug_name = parsed.get("drug_name")
                full_source_key = SOURCE_KEY_MAP.get(source_key, source_key)
                results["total_files"] += 1
                result = migrate_json_file(
                    file_path, sources_data_dir, dry_run,
                    default_drug_name=drug_name,
                    default_source_key=full_source_key
                )
                results["details"].append(result)
                if result["status"] == "success":
                    results["success_count"] += 1
                elif result["status"] == "dry_run":
                    results["success_count"] += 1
                else:
                    results["failed_count"] += 1
            else:
                results["skipped_count"] += 1

        elif ext in [".docx", ".md"]:
            results["skipped_count"] += 1

    onebyone_dir = output_dir / "onebyone_tests"
    if onebyone_dir.exists():
        for file_path in onebyone_dir.iterdir():
            if not file_path.is_file():
                continue

            ext = file_path.suffix.lower()

            if ext == ".json":
                filename = file_path.name
                if filename.startswith("single_"):
                    for prefix, source_key in SOURCE_PREFIX_MAPPING.items():
                        if prefix in filename:
                            full_source_key = SOURCE_KEY_MAP.get(source_key, source_key)
                            results["total_files"] += 1
                            result = migrate_json_file(
                                file_path, sources_data_dir, dry_run,
                                default_source_key=full_source_key
                            )
                            results["details"].append(result)
                            if result["status"] == "success":
                                results["success_count"] += 1
                            elif result["status"] == "dry_run":
                                results["success_count"] += 1
                            else:
                                results["failed_count"] += 1
                            break
                    else:
                        results["skipped_count"] += 1
                else:
                    results["skipped_count"] += 1

    return results


def main():
    """
    主函数：执行数据迁移
    """
    parser = argparse.ArgumentParser(
        description="历史数据迁移脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python migrate_data.py              # 执行迁移
  python migrate_data.py --dry-run    # 仅预览，不执行实际迁移
        """
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅预览迁移操作，不执行实际迁移"
    )
    args = parser.parse_args()

    base_dir = Path(__file__).parent
    output_dir = base_dir / "output"
    cache_dir = base_dir / "cache"
    sources_data_dir = base_dir / "sources_data"

    print("=" * 60)
    print("历史数据迁移脚本")
    print("=" * 60)
    print(f"工作目录: {base_dir}")
    print(f"输出目录: {output_dir}")
    print(f"缓存目录: {cache_dir}")
    print(f"目标目录: {sources_data_dir}")
    print(f"模式: {'预览模式 (dry-run)' if args.dry_run else '执行迁移'}")
    print()

    if not args.dry_run:
        print("初始化数据源目录...")
        init_source_directories()

    print("\n开始迁移 output/ 目录...")
    output_results = migrate_output_directory(output_dir, sources_data_dir, args.dry_run)

    print("\n开始迁移 cache/ 目录...")
    cache_results = migrate_cache_directory(cache_dir, sources_data_dir, args.dry_run)

    print("\n开始迁移 single_source_tests/ 目录...")
    single_source_results = migrate_single_source_tests(output_dir, sources_data_dir, args.dry_run)

    total_files = (
        output_results["total_files"]
        + cache_results["total_files"]
        + single_source_results["total_files"]
    )
    success_count = (
        output_results["success_count"]
        + cache_results["success_count"]
        + single_source_results["success_count"]
    )
    failed_count = (
        output_results["failed_count"]
        + cache_results["failed_count"]
        + single_source_results["failed_count"]
    )
    skipped_count = (
        output_results["skipped_count"]
        + cache_results["skipped_count"]
        + single_source_results["skipped_count"]
    )

    all_details = (
        output_results["details"]
        + cache_results["details"]
        + single_source_results["details"]
    )

    migration_report = {
        "migration_time": datetime.now().isoformat(timespec="seconds"),
        "dry_run": args.dry_run,
        "summary": {
            "total_files": total_files,
            "success_count": success_count,
            "failed_count": failed_count,
            "skipped_count": skipped_count,
        },
        "output_directory": {
            "total_files": output_results["total_files"],
            "success_count": output_results["success_count"],
            "failed_count": output_results["failed_count"],
            "skipped_count": output_results["skipped_count"],
        },
        "cache_directory": {
            "total_files": cache_results["total_files"],
            "success_count": cache_results["success_count"],
            "failed_count": cache_results["failed_count"],
            "skipped_count": cache_results["skipped_count"],
        },
        "single_source_tests": {
            "total_files": single_source_results["total_files"],
            "success_count": single_source_results["success_count"],
            "failed_count": single_source_results["failed_count"],
            "skipped_count": single_source_results["skipped_count"],
        },
        "details": all_details,
    }

    if not args.dry_run:
        print("\n重建全局索引...")
        global_index_manager = GlobalIndexManager()
        global_index_manager.rebuild_global_index()

        report_path = sources_data_dir / "migration_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(migration_report, f, ensure_ascii=False, indent=2)
        print(f"迁移报告已保存到: {report_path}")

    print("\n" + "=" * 60)
    print("迁移摘要")
    print("=" * 60)
    print(f"总文件数: {total_files}")
    print(f"成功: {success_count}")
    print(f"失败: {failed_count}")
    print(f"跳过: {skipped_count}")

    if failed_count > 0:
        print("\n失败详情:")
        for detail in all_details:
            if detail["status"] == "failed":
                print(f"  - {detail['source_path']}")
                print(f"    错误: {detail['error']}")

    print("\n" + "=" * 60)
    if args.dry_run:
        print("预览完成。使用不带 --dry-run 参数运行以执行实际迁移。")
    else:
        print("迁移完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
