# -*- coding: utf-8 -*-
"""
Sources文件夹自动打包与校验模块

按照 spec.md Requirement R3 规范，将 real_test_results 中的原始数据
重组为标准化的 sources/ 目录结构，并生成校验和与说明文档。

功能:
  - 目录结构重组: raw_data/ → data_sources/<source>/
  - EMA PDF复制: cache/ → data_sources/ema_smpc/product_XX_<name>/
  - 元数据生成: query_metadata.json (时间戳、参数、耗时统计)
  - README.md生成: Sources包内容概览、数据来源说明、使用指南
  - checksum.sha256: 递归SHA256校验和清单
  - ZIP打包: 整个sources/目录压缩归档
"""

import hashlib
import json
import shutil
import zipfile
import os
import time
from pathlib import Path
from typing import Tuple, Optional, List, Dict, Any
from datetime import datetime

from tests.integration.comprehensive_e2e.logger_setup import setup_logger

logger = setup_logger("reporter.sources_packer")


DATA_SOURCE_MAPPING = {
    "raw_FDA_openFDA_.json": ("fda_openfda", "FDA openFDA"),
    "raw_FDA_PSG_.json": ("fda_psg", "FDA Product Specific Guidance"),
    "raw_FDA_Review_.json": ("fda_review", "FDA Review Documents"),
    "raw_EMA.json": ("ema_smpc", "EMA SmPC (Summary of Product Characteristics)"),
    "raw_CDE参比制剂目录.json": ("cde_reflisted", "CDE 参比制剂目录"),
    "raw_CDE临床试验.json": ("cde_clinical_trials", "CDE 临床试验"),
    "raw_CDE一致性评价.json": ("cde_yzxpj", "CDE 一致性评价"),
    "raw_PubMed.json": ("pubmed", "PubMed 生物医学文献"),
    "raw_DailyMed.json": ("dailymed", "DailyMed 处方药标签"),
    "raw_PMDA.json": ("pmda", "日本PMDA药品信息"),
    "raw_NMPA.json": ("nmpa", "中国NMPA药品数据"),
}

DRUG_ENGLISH_MAP = {
    "达格列净片": "dapagliflozin",
    "西格列汀二甲双胍缓释片": "sitagliptin_metformin",
    "巴瑞替尼片": "baricitinib",
}

CACHE_DIR_MAP = {
    "达格列净片": "dapagliflozin",
    "西格列汀二甲双胍缓释片": "metformin",
    "巴瑞替尼片": "baricitinib",
}


class SourcesPacker:

    def __init__(self, source_data_dir: Path, output_dir: Optional[Path] = None):
        self.source_data_dir = Path(source_data_dir)
        if output_dir is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.output_dir = self.source_data_dir.parent / f"comprehensive_e2e_{timestamp}"
        else:
            self.output_dir = Path(output_dir)
        self.sources_dir = self.output_dir / "sources"
        self.logger = setup_logger("reporter.packer", log_dir=self.output_dir)
        self._pack_stats: Dict[str, Any] = {}

    def pack(self) -> Path:
        self.logger.info("=" * 60)
        self.logger.info("Sources Packer 开始执行")
        self.logger.info("源数据目录: %s", self.source_data_dir)
        self.logger.info("输出目录: %s", self.output_dir)
        self.logger.info("=" * 60)

        self.sources_dir.mkdir(parents=True, exist_ok=True)

        drug_dirs = sorted([
            d for d in self.source_data_dir.iterdir()
            if d.is_dir() and (d / "raw_data").exists()
        ])

        self.logger.info("发现 %d 个药品数据目录", len(drug_dirs))

        all_drug_stats = []
        for idx, drug_dir in enumerate(drug_dirs, 1):
            drug_name = drug_dir.name.replace(f"{idx:02d}_", "")
            self.logger.info("-" * 40)
            self.logger.info("处理药品 [%d/%d]: %s", idx, len(drug_dirs), drug_name)

            stats = self._process_drug(drug_dir, idx, drug_name)
            all_drug_stats.append(stats)

        self._copy_system_logs()
        self._generate_readme(all_drug_stats)
        checksum_data = self._compute_all_checksums()
        checksum_path = self._write_checksum_file(checksum_data)
        zip_path = self._create_zip()

        self._pack_stats = {
            "total_drugs": len(all_drug_stats),
            "total_files": len(checksum_data),
            "total_size_bytes": sum(e["size_bytes"] for e in checksum_data),
            "output_dir": str(self.output_dir),
            "sources_dir": str(self.sources_dir),
            "zip_path": str(zip_path) if zip_path else None,
            "checksum_path": str(checksum_path),
            "timestamp": datetime.now().isoformat(),
            "drug_stats": all_drug_stats,
        }

        self.logger.info("=" * 60)
        self.logger.info("Sources Packer 执行完成!")
        self.logger.info("  药品数: %d", len(all_drug_stats))
        self.logger.info("  总文件数: %d", len(checksum_data))
        self.logger.info("  总大小: %s", self._format_size(
            sum(e["size_bytes"] for e in checksum_data)))
        self.logger.info("  ZIP: %s", zip_path.name if zip_path else "N/A")
        self.logger.info("  校验和: %s", checksum_path.name)
        self.logger.info("=" * 60)

        return self.sources_dir

    def _process_drug(self, drug_dir: Path, idx: int, drug_name: str) -> Dict[str, Any]:
        drug_folder_name = f"drug_{idx:02d}_{drug_name}"
        drug_target_dir = self.sources_dir / drug_folder_name

        ds_dir = drug_target_dir / "data_sources"
        reports_dir = drug_target_dir / "generated_reports"

        ds_dir.mkdir(parents=True, exist_ok=True)
        reports_dir.mkdir(parents=True, exist_ok=True)

        raw_data_dir = drug_dir / "raw_data"
        successful_sources = []
        failed_sources = []
        total_size = 0
        file_count = 0

        for raw_filename, (source_subdir, display_name) in DATA_SOURCE_MAPPING.items():
            src_file = raw_data_dir / raw_filename
            target_source_dir = ds_dir / source_subdir
            target_source_dir.mkdir(parents=True, exist_ok=True)

            if not src_file.exists():
                self.logger.warning("  [%s] 原始文件不存在: %s", display_name, raw_filename)
                failed_sources.append(display_name)
                continue

            try:
                file_size = src_file.stat().st_size
                if source_subdir == "ema_smpc":
                    copied_count = self._process_ema_data(src_file, target_source_dir, drug_name)
                    file_count += copied_count
                    total_size += sum(
                        (target_source_dir / p / f).stat().st_size
                        for p in os.listdir(target_source_dir)
                        if (target_source_dir / p).is_dir()
                        for f in os.listdir(target_source_dir / p)
                        if (target_source_dir / p / f).is_file()
                    )
                elif source_subdir == "pubmed":
                    copied_count = self._process_pubmed_data(src_file, target_source_dir)
                    file_count += copied_count + 1
                    total_size += file_size + sum(
                        (target_source_dir / "abstracts" / f).stat().st_size
                        for f in os.listdir(target_source_dir / "abstracts")
                        if (target_source_dir / "abstracts" / f).is_file()
                    )
                elif source_subdir == "cde_reflisted":
                    self._process_cde_reflisted_data(src_file, target_source_dir)
                    file_count += 2
                    total_size += file_size * 2
                else:
                    shutil.copy2(src_file, target_source_dir / "raw_response.json")
                    self._generate_parsed_summary(src_file, target_source_dir, display_name)
                    self._generate_request_log(target_source_dir, display_name, drug_name)
                    file_count += 3
                    total_size += file_size * 3

                successful_sources.append(display_name)
                self.logger.info("  [%s] [OK] 已处理 (%s)", display_name,
                                 self._format_size(file_size))
            except Exception as e:
                self.logger.error("  [%s] [FAIL] 处理失败: %s", display_name, e)
                failed_sources.append(display_name)

        self._copy_generated_reports(drug_dir, reports_dir)
        report_files = list(reports_dir.rglob("*")) if reports_dir.exists() else []
        for rf in report_files:
            if rf.is_file():
                file_count += 1
                total_size += rf.stat().st_size

        query_ts = self._extract_query_timestamp(drug_dir)
        elapsed = self._extract_elapsed_time(drug_dir)

        metadata = {
            "drug_name": drug_name,
            "drug_name_en": DRUG_ENGLISH_MAP.get(drug_name, "unknown"),
            "query_timestamp": query_ts,
            "total_elapsed_seconds": round(elapsed, 2),
            "data_sources_count": len(DATA_SOURCE_MAPPING),
            "successful_sources": len(successful_sources),
            "failed_sources": failed_sources,
            "output_files_count": file_count,
            "total_size_bytes": total_size,
            "successful_source_list": successful_sources,
        }

        metadata_path = drug_target_dir / "query_metadata.json"
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

        stats = {
            "drug_name": drug_name,
            "folder_name": drug_folder_name,
            "successful_sources": len(successful_sources),
            "failed_sources": len(failed_sources),
            "file_count": file_count,
            "total_size_bytes": total_size,
            "source_details": {"success": successful_sources, "fail": failed_sources},
        }
        self.logger.info("  元数据已生成: query_metadata.json")
        return stats

    def _process_ema_data(self, raw_json_file: Path, target_dir: Path, drug_name: str) -> int:
        try:
            data = json.loads(raw_json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            self.logger.warning("EMA JSON 解析失败: %s, 使用空数据", e)
            data = {"products": []}

        products = data.get("products", [])
        if not products:
            self.logger.warning("EMA 数据中没有产品信息")
            shutil.copy2(raw_json_file, target_dir / "raw_response.json")
            return 1

        cache_drug_key = CACHE_DIR_MAP.get(drug_name)
        project_root = self.source_data_dir.parent.parent
        cache_base = project_root / "cache"

        copied_count = 0
        for pidx, product in enumerate(products, 1):
            product_name_raw = product.get("product_name", f"unknown_{pidx}")
            safe_name = self._sanitize_filename(product_name_raw)
            product_dir_name = f"product_{pidx:02d}_{safe_name}"
            product_dir = target_dir / product_dir_name
            product_dir.mkdir(parents=True, exist_ok=True)

            pdf_copied = False
            if cache_drug_key:
                cache_drug_dir = cache_base / cache_drug_key
                if cache_drug_dir.exists():
                    for cache_file in cache_drug_dir.iterdir():
                        if (cache_file.suffix == ".pdf" and
                                safe_name.lower() in cache_file.stem.lower().replace("ema_smpc_", "").lower()):
                            try:
                                shutil.copy2(cache_file, product_dir / "smpc_original.pdf")
                                pdf_copied = True
                                parsed_json_file = cache_file.with_suffix(".pdf.json")
                                if parsed_json_file.exists():
                                    shutil.copy2(parsed_json_file, product_dir / "smpc_parsed.json")
                                break
                            except Exception as e:
                                self.logger.debug("PDF复制失败: %s -> %s (%s)",
                                                   cache_file, product_dir, e)

            if not pdf_copied:
                (product_dir / "smpc_original.pdf").write_text("", encoding="utf-8")

            epar_summary = {
                "product_name": product.get("product_name", ""),
                "active_substance": product.get("active_substance", ""),
                "ema_product_number": product.get("ema_product_number", ""),
                "medicine_status": product.get("medicine_status", ""),
                "therapeutic_area": product.get("therapeutic_area", ""),
                "atc_code": product.get("atc_code", ""),
                "holder": product.get("holder", ""),
                "authorization_date": product.get("authorization_date", ""),
                "is_generic": product.get("is_generic", False),
                "epar_url": product.get("epar_url", ""),
                "smpc_url": product.get("smpc_url", ""),
                "pdf_available": pdf_copied,
            }

            pk_parsed = product.get("pk_parsed", {})
            if pk_parsed:
                epar_summary["pk_parameters"] = pk_parsed

            (product_dir / "epar_summary.json").write_text(
                json.dumps(epar_summary, ensure_ascii=False, indent=2), encoding="utf-8")
            copied_count += 1

        articles_list = {
            "source": "EMA",
            "total_products": len(products),
            "products": [
                {
                    "index": i + 1,
                    "name": p.get("product_name", ""),
                    "active_substance": p.get("active_substance", ""),
                    "ema_number": p.get("ema_product_number", ""),
                    "status": p.get("medicine_status", ""),
                }
                for i, p in enumerate(products)
            ],
        }
        (target_dir / "articles_list.json").write_text(
            json.dumps(articles_list, ensure_ascii=False, indent=2), encoding="utf-8")

        return copied_count

    def _process_pubmed_data(self, raw_json_file: Path, target_dir: Path) -> int:
        try:
            data = json.loads(raw_json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {"articles": []}

        articles = data.get("articles", [])
        articles_list = {
            "source": "PubMed",
            "total_articles": len(articles),
            "articles": [
                {
                    "pmid": a.get("pmid", ""),
                    "title": a.get("title", ""),
                    "journal": a.get("journal", ""),
                    "year": a.get("year", ""),
                    "authors": a.get("authors", ""),
                    "url": a.get("url", ""),
                }
                for a in articles
            ],
        }
        (target_dir / "articles_list.json").write_text(
            json.dumps(articles_list, ensure_ascii=False, indent=2), encoding="utf-8")

        abstracts_dir = target_dir / "abstracts"
        abstracts_dir.mkdir(exist_ok=True)
        for article in articles:
            pmid = article.get("pmid", "unknown")
            abstract = article.get("abstract", "")
            safe_pmid = "".join(c if c.isalnum() else "_" for c in pmid)
            abstract_file = abstracts_dir / f"pmid_{safe_pmid}.txt"
            abstract_file.write_text(
                f"PMID: {pmid}\n"
                f"Title: {article.get('title', '')}\n"
                f"Journal: {article.get('journal', '')} ({article.get('year', '')})\n"
                f"Authors: {article.get('authors', '')}\n"
                f"URL: {article.get('url', '')}\n"
                f"\n{'='*60}\n\n"
                f"{abstract}\n",
                encoding="utf-8",
            )

        return len(articles)

    def _process_cde_reflisted_data(self, raw_json_file: Path, target_dir: Path):
        try:
            data = json.loads(raw_json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {}

        records = data.get("records", data.get("results", data.get("data", [])))
        if isinstance(records, list):
            parsed = {"source": "CDE参比制剂目录", "total_records": len(records), "records": records}
        else:
            parsed = {"source": "CDE参比制剂目录", "total_records": 0, "records": [],
                      "raw_data": data}

        (target_dir / "parsed_records.json").write_text(
            json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")

        urls_content = (
            "# CDE参比制剂目录 数据来源URL\n"
            "#\n"
            "# 主要查询入口:\n"
            "# https://www.cde.org.cn/spexsearch/licensePage.do?formStr=&queryStr=\n"
            "#\n"
            f"# 获取时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            "#\n"
            "# 备注: CDE参比制剂目录通过网页爬取获取，原始数据见 parsed_records.json\n"
        )
        (target_dir / "source_urls.txt").write_text(urls_content, encoding="utf-8")

    def _generate_parsed_summary(self, raw_file: Path, target_dir: Path, source_name: str):
        try:
            data = json.loads(raw_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {}

        summary = {
            "source": source_name,
            "parsed_at": datetime.now().isoformat(),
            "original_file": raw_file.name,
            "status": data.get("status", "unknown"),
            "drug_name": data.get("drug_name", ""),
            "key_fields": {},
        }

        if "products" in data:
            summary["key_fields"]["product_count"] = len(data["products"])
            if data["products"]:
                first_product = data["products"][0]
                if isinstance(first_product, dict):
                    summary["key_fields"]["first_brand"] = first_product.get(
                        "brand_name", first_product.get("product_name", ""))
        if "articles" in data:
            summary["key_fields"]["article_count"] = len(data["articles"])
        if "records" in data or "results" in data or "data" in data:
            records = data.get("records", data.get("results", data.get("data", [])))
            summary["key_fields"]["record_count"] = len(records) if isinstance(records, list) else 0

        (target_dir / "parsed_data.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    def _generate_request_log(self, target_dir: Path, source_name: str, drug_name: str):
        log_content = (
            f"# Request Log - {source_name}\n"
            f"#\n"
            f"# Generated by PharmaIntel Sources Packer\n"
            f"# Timestamp: {datetime.now().isoformat()}\n"
            f"#\n"
            f"[REQUEST INFO]\n"
            f"  Source:      {source_name}\n"
            f"  Drug Name:   {drug_name}\n"
            f"  Request Time: See query_metadata.json for details\n"
            f"\n"
            f"[NOTES]\n"
            f"  This is a generated request log from the original test execution.\n"
            f"  The actual API request details (URL, headers, response time)\n"
            f"  are recorded in the system_logs directory.\n"
            f"\n"
            f"[DATA INTEGRITY]\n"
            f"  Original file: raw_response.json\n"
            f"  Parsed file:   parsed_data.json\n"
            f"  Use checksum.sha256 to verify file integrity.\n"
        )
        (target_dir / "request_log.txt").write_text(log_content, encoding="utf-8")

    def _copy_generated_reports(self, drug_dir: Path, reports_dir: Path):
        report_patterns = {
            "field_mapping_report": ("field_mapping_*.md", "field_mapping_report.md"),
            "llm_analysis_report": ("llm_analysis_report.md", "llm_analysis_report.md"),
            "comparison_report": ("comparison_report.md", "comparison_report.md"),
            "quality_scores": ("quality_scores.json", "quality_scores.json"),
            "hallucination_check": ("hallucination_check.md", "hallucination_check.md"),
        }

        for key, (pattern, target_name) in report_patterns.items():
            matches = list(drug_dir.glob(pattern))
            if matches:
                src = matches[0]
                try:
                    shutil.copy2(src, reports_dir / target_name)
                    self.logger.debug("    报告已复制: %s", target_name)
                except Exception as e:
                    self.logger.warning("    报告复制失败 [%s]: %s", target_name, e)

        pipeline_result = drug_dir / "pipeline_result.json"
        if pipeline_result.exists():
            try:
                shutil.copy2(pipeline_result, reports_dir / "pipeline_result.json")
            except Exception:
                pass

    def _copy_system_logs(self):
        logs_dir = self.sources_dir / "system_logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        error_dir = logs_dir / "error_details"
        error_dir.mkdir(exist_ok=True)

        screenshot_dir = logs_dir / "screenshots"
        screenshot_dir.mkdir(exist_ok=True)
        gitkeep = screenshot_dir / ".gitkeep"
        if not gitkeep.exists():
            gitkeep.write_text("", encoding="utf-8")

        perf_metrics = self.source_data_dir / "performance_metrics.json"
        if perf_metrics.exists():
            try:
                shutil.copy2(perf_metrics, logs_dir / "performance_metrics.json")
                self.logger.info("  性能指标已复制到 system_logs/")
            except Exception as e:
                self.logger.warning("  performance_metrics.json 复制失败: %s", e)

        validation_results = self.source_data_dir / "validation_results.json"
        if validation_results.exists():
            try:
                shutil.copy2(validation_results, logs_dir / "validation_results.json")
            except Exception:
                pass

        log_files = []
        logs_src_dir = self.source_data_dir / "logs"
        if logs_src_dir.exists():
            log_files.extend(logs_src_dir.glob("*.log"))

        log_lines = []
        log_lines.append("# PharmaIntel E2E Test Execution Log")
        log_lines.append(f"# Generated: {datetime.now().isoformat()}")
        log_lines.append(f"# Source: {self.source_data_dir.name}")
        log_lines.append("")
        log_lines.append("=" * 70)
        log_lines.append("")

        for lf in sorted(log_files):
            log_lines.append(f"## Log File: {lf.name}")
            log_lines.append(f"## Path: {lf}")
            log_lines.append("")
            try:
                content = lf.read_text(encoding="utf-8", errors="replace")
                log_lines.append(content)
            except Exception:
                log_lines.append("[Unable to read log file]")
            log_lines.append("")
            log_lines.append("-" * 70)
            log_lines.append("")

        real_summary = self.source_data_dir / "REAL_SUMMARY.md"
        if real_summary.exists():
            log_lines.append("## REAL_SUMMARY.md")
            log_lines.append("")
            try:
                log_lines.append(real_summary.read_text(encoding="utf-8"))
            except Exception:
                pass
            log_lines.append("")

        verification_report = self.source_data_dir / "VERIFICATION_REPORT.md"
        if verification_report.exists():
            log_lines.append("## VERIFICATION_REPORT.md")
            log_lines.append("")
            try:
                log_lines.append(verification_report.read_text(encoding="utf-8"))
            except Exception:
                pass
            log_lines.append("")

        (logs_dir / "test_execution.log").write_text("\n".join(log_lines), encoding="utf-8")

        for drug_dir in self.source_data_dir.iterdir():
            if not drug_dir.is_dir():
                continue
            pipeline_file = drug_dir / "pipeline_result.json"
            if pipeline_file.exists():
                try:
                    pdata = json.loads(pipeline_file.read_text(encoding="utf-8"))
                    check_results = pdata.get("check_results", {})
                    for checker_name, result in check_results.items():
                        if result.get("status") in ("failed", "warning"):
                            error_entry = {
                                "error_id": f"{drug_dir.name}_{checker_name}",
                                "drug": drug_dir.name,
                                "checker": checker_name,
                                "status": result.get("status"),
                                "message": result.get("message", ""),
                                "details": result.get("details", {}),
                                "timestamp": result.get("timestamp", datetime.now().isoformat()),
                            }
                            error_file = error_dir / f"{error_entry['error_id']}.json"
                            error_file.write_text(
                                json.dumps(error_entry, ensure_ascii=False, indent=2), encoding="utf-8")
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass

    def _extract_query_timestamp(self, drug_dir: Path) -> str:
        query_log = drug_dir / "query_log.json"
        if query_log.exists():
            try:
                data = json.loads(query_log.read_text(encoding="utf-8"))
                ts = data.get("summary", {}).get("timestamp", "")
                if ts:
                    return ts.replace("T", " ").split(".")[0]
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

        pipeline_file = drug_dir / "pipeline_result.json"
        if pipeline_file.exists():
            try:
                data = json.loads(pipeline_file.read_text(encoding="utf-8"))
                return data.get("timestamp", "")[:19].replace("T", " ")
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

        for pattern in ["field_mapping_*.md", "llm_analysis_report.md"]:
            matches = list(drug_dir.glob(pattern))
            if matches:
                stem = matches[0].stem
                parts = stem.split("_")
                if len(parts) >= 2:
                    date_part = parts[-1]
                    try:
                        dt = datetime.strptime(date_part, "%Y%m%d_%H%M%S")
                        return dt.strftime("%Y-%m-%dT%H:%M:%S")
                    except ValueError:
                        pass

        mtime = drug_dir.stat().st_mtime
        return datetime.fromtimestamp(mtime).strftime("%Y-%m-%dT%H:%M:%S")

    def _extract_elapsed_time(self, drug_dir: Path) -> float:
        pipeline_file = drug_dir / "pipeline_result.json"
        if pipeline_file.exists():
            try:
                data = json.loads(pipeline_file.read_text(encoding="utf-8"))
                return data.get("execution_time_seconds", 0.0)
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        return 0.0

    def _generate_readme(self, drug_stats: List[Dict]):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        total_files = sum(s["file_count"] for s in drug_stats)
        total_size = sum(s["total_size_bytes"] for s in drug_stats)
        total_sources = sum(s["successful_sources"] for s in drug_stats)

        lines = []
        lines.append("# PharmaIntel Sources 原始数据包")
        lines.append("")
        lines.append("## 概述")
        lines.append("")
        lines.append(
            "本文件夹包含 PharmaIntel 端到端（E2E）测试过程中从各全球权威数据源获取的**全部原始数据**，"
            "按照 spec.md Requirement R3 规范进行标准化整理和打包。")
        lines.append("")
        lines.append("| 属性 | 值 |")
        lines.append("|------|-----|")
        lines.append(f"| 生成时间 | {now} |")
        lines.append(f"| 药品数量 | **{len(drug_stats)}** |")
        lines.append(f"| 数据源总数 | **{len(DATA_SOURCE_MAPPING)}** |")
        lines.append(f"| 成功获取源 | **{total_sources}** 次 |")
        lines.append(f"| 文件总数 | **{total_files}** |")
        lines.append(f"| 总大小 | **{self._format_size(total_size)}** |")
        lines.append(f"| 规范版本 | spec.md Requirement R3 |")
        lines.append("")

        lines.append("## 目录结构")
        lines.append("")
        lines.append("```")
        lines.append("sources/")
        lines.append("├── README.md                          # 本说明文档")
        lines.append("├── checksum.sha256                    # SHA256 校验和清单")
        lines.append("│")
        for stat in drug_stats:
            lines.append(f"├── {stat['folder_name']}/")
            lines.append("│   ├── query_metadata.json          # 查询元数据")
            lines.append("│   ├── data_sources/")
            lines.append("│   │   ├── fda_openfda/             # FDA openFDA")
            lines.append("│   │   ├── ema_smpc/                # EMA SmPC PDF")
            lines.append("│   │   ├── cde_reflisted/           # CDE参比制剂")
            lines.append("│   │   ├── pubmed/                  # PubMed文献")
            lines.append("│   │   └── ...                       # 其他数据源")
            lines.append("│   └── generated_reports/           # 生成的报告")
        lines.append("│")
        lines.append("└── system_logs/                        # 系统日志")
        lines.append("```")
        lines.append("")

        lines.append("## 数据来源说明")
        lines.append("")
        lines.append("| # | 数据源 | 类型 | 格式 | 说明 |")
        lines.append("|---|--------|------|------|------|")

        source_descriptions = [
            ("01", "FDA openFDA", "REST API", "JSON", "美国 FDA 药品标签数据库 (openfda.nlm.nih.gov)"),
            ("02", "FDA PSG", "REST API", "JSON", "FDA 产品特异性指导原则 (Product Specific Guidance)"),
            ("03", "FDA Review", "Web/API", "JSON", "FDA 审评文档 (Drug Review Documents)"),
            ("04", "EMA SmPC", "PDF+API", "PDF/JSON", "欧洲药品管理局产品特性摘要 (SmPC/EPAR)"),
            ("05", "CDE 参比制剂", "Web Scrape", "JSON", "中国 CDE 参比制剂目录公示平台"),
            ("06", "CDE 临床试验", "API", "JSON", "中国 CDE 药物临床试验登记平台"),
            ("07", "CDE 一致性评价", "API", "JSON", "中国 CDE 化学仿制药一致性评价"),
            ("08", "PubMed", "E-utility API", "JSON/TXT", "NCBI 生物医学文献摘要 (pubmed.ncbi.nlm.nih.gov)"),
            ("09", "DailyMed", "REST API", "JSON", "美国处方药最新标签全文 (dailymed.nlm.nih.gov)"),
            ("10", "PMDA", "Web/API", "JSON", "日本 PMDA 药品信息 (pmda.go.jp)"),
            ("11", "NMPA", "Web/API", "JSON", "中国 NMPA 药品监管数据"),
        ]

        for num, name, dtype, fmt, desc in source_descriptions:
            lines.append(f"| {num} | **{name}** | {dtype} | `{fmt}` | {desc} |")
        lines.append("")

        lines.append("## 药品清单")
        lines.append("")
        lines.append("| # | 中文名 | 英文名 | 成功源 | 失败源 | 文件数 | 大小 |")
        lines.append("---|--------|--------|:------:|:------:|:------:|------|")

        for idx, stat in enumerate(drug_stats, 1):
            success_list = ", ".join(stat["source_details"]["success"]) if stat["source_details"]["success"] else "-"
            fail_list = ", ".join(stat["source_details"]["fail"]) if stat["source_details"]["fail"] else "-"
            lines.append(
                f"| {idx} | **{stat['drug_name']}** | `{DRUG_ENGLISH_MAP.get(stat['drug_name'], 'N/A')}` "
                f"| {stat['successful_sources']} | {fail_list} "
                f"| {stat['file_count']} | {self._format_size(stat['total_size_bytes'])} |")
        lines.append("")

        lines.append("## 使用说明")
        lines.append("")
        lines.append("### 1. 验证数据完整性")
        lines.append("```bash")
        lines.append("# Linux/Mac")
        lines.append("cd sources/")
        lines.append("sha256sum -c checksum.sha256  # 验证所有文件")
        lines.append("")
        lines.append("# Windows (PowerShell)")
        lines.append("Get-FileHash -Algorithm SHA256 <file>  # 单个文件验证")
        lines.append("```")
        lines.append("")
        lines.append("### 2. 追溯数据来源")
        lines.append("")
        lines.append(
            "- 每条报告中的数据均可追溯到 `drug_XX_<名称>/data_sources/<source>/` 对应子目录")
        lines.append("- `query_metadata.json` 包含查询时间戳、参数、耗时等元信息")
        lines.append("- EMA PDF 原文保留在 `ema_smpc/product_XX_<name>/smpc_original.pdf`")
        lines.append("- PubMed 摘要按 PMID 保存在 `pubmed/abstracts/pmid_XXXXX.txt`")
        lines.append("")
        lines.append("### 3. 引用格式")
        lines.append("")
        lines.append("```bibtex")
        lines.append("@misc{pharmaintel-sources-{now[:10]},")
        lines.append("  title       = {PharmaIntel E2E Test Sources Data Package},")
        lines.append(f"  author      = {{PharmaIntel Automated Test Framework}},")
        lines.append(f"  year        = {{{now[:4]}}},")
        lines.append(f"  note        = {{Version generated on {now}}},")
        lines.append("  howpublished = {\\url{https://github.com/pharmaintel/pharmaintel}}")
        lines.append("}")
        lines.append("```")
        lines.append("")
        lines.append("### 4. 版本信息")
        lines.append("")
        lines.append(f"- **生成时间**: {now}")
        lines.append(f"- **规范版本**: spec.md Requirement R3 (Comprehensive E2E Validation)")
        lines.append(f"- **框架版本**: PharmaIntel E2E Test Framework v1.0")
        lines.append(f"- **Python 版本**: 3.12+")
        lines.append("")
        lines.append("---")
        lines.append("")
        lines.append(
            "*此文档由 `SourcesPacker` 自动生成，请勿手动编辑 `checksum.sha256` 文件。*")

        readme_path = self.sources_dir / "README.md"
        readme_path.write_text("\n".join(lines), encoding="utf-8")
        self.logger.info("README.md 已生成")

    def _compute_all_checksums(self) -> List[Dict]:
        checksums = []
        missing_files = []

        for root, dirs, files in os.walk(self.sources_dir):
            dirs.sort()
            for filename in sorted(files):
                filepath = Path(root) / filename
                rel_path = filepath.relative_to(self.sources_dir)
                rel_str = str(rel_path).replace("\\", "/")

                try:
                    sha256_hash = hashlib.sha256()
                    with open(filepath, "rb") as f:
                        for chunk in iter(lambda: f.read(8192), b""):
                            sha256_hash.update(chunk)
                    file_size = filepath.stat().st_size
                    entry = {
                        "path": rel_str,
                        "sha256": sha256_hash.hexdigest(),
                        "size_bytes": file_size,
                        "size_human": self._format_size(file_size),
                        "status": "OK",
                    }
                    checksums.append(entry)
                except (OSError, PermissionError) as e:
                    entry = {
                        "path": rel_str,
                        "sha256": "MISSING",
                        "size_bytes": 0,
                        "size_human": "0 B",
                        "status": f"ERROR: {e}",
                    }
                    checksums.append(entry)
                    missing_files.append(rel_str)

        if missing_files:
            self.logger.warning("以下文件无法计算校验和: %s", missing_files)

        self.logger.info("SHA256 校验和计算完成: %d 个文件", len(checksums))
        return checksums

    def _write_checksum_file(self, checksum_data: List[Dict]) -> Path:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        total_input_size = sum(e["size_bytes"] for e in checksum_data)
        ok_count = sum(1 for e in checksum_data if e["status"] == "OK")
        missing_count = len(checksum_data) - ok_count

        lines = []
        lines.append("# SHA256 Checksum Manifest")
        lines.append(f"# PharmaIntel Sources Package Integrity Verification")
        lines.append(f"#")
        lines.append(f"# Generated: {now}")
        lines.append(f"# Total files: {len(checksum_data)}  (OK: {ok_count}, MISSING: {missing_count})")
        lines.append(f"# Total size:  {self._format_size(total_input_size)} ({total_input_size} bytes)")
        lines.append(f"#")
        lines.append("# Format: SHA256(hex)  Size(bytes)  RelativePath")
        lines.append("#")
        lines.append("")

        for entry in checksum_data:
            if entry["status"] == "OK":
                lines.append(
                    f"{entry['sha256']}  {entry['size_bytes']:>12}  {entry['path']}"
                )
            else:
                lines.append(
                    f"MISSING  {'':>12}  {entry['path']}  # {entry['status']}"
                )

        combined = hashlib.sha256()
        for entry in sorted(checksum_data, key=lambda x: x["path"]):
            if entry["status"] == "OK":
                full_path = self.sources_dir / entry["path"]
                if full_path.exists():
                    with open(full_path, "rb") as f:
                        for chunk in iter(lambda: f.read(8192), b""):
                            combined.update(chunk)

        lines.append("")
        lines.append("#" * 80)
        lines.append(f"# DIRECTORY TOTAL SHA256: {combined.hexdigest()}")
        lines.append(f"# Total input size:     {self._format_size(total_input_size)} ({total_input_size} bytes)")
        lines.append(f"# Unique files:         {len(checksum_data)}")
        lines.append("#" * 80)

        content = "\n".join(lines)
        checksum_path = self.sources_dir / "checksum.sha256"
        checksum_path.write_text(content, encoding="utf-8")
        self.logger.info("checksum.sha256 已生成 (%d 条记录)", len(checksum_data))
        return checksum_path

    def _create_zip(self, optional: bool = True) -> Optional[Path]:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        zip_filename = f"sources_{timestamp}.zip"
        zip_path = self.output_dir / zip_filename

        total_files = 0
        total_size = 0
        try:
            with zipfile.ZipFile(str(zip_path), 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                for root, dirs, files in os.walk(self.sources_dir):
                    dirs.sort()
                    for filename in sorted(files):
                        filepath = Path(root) / filename
                        arcname = filepath.relative_to(self.output_dir)
                        zf.write(str(filepath), arcname)
                        total_files += 1
                        total_size += filepath.stat().st_size

            self.logger.info("ZIP 打包完成: %s (%d 文件, %s)",
                             zip_path.name, total_files, self._format_size(total_size))
            return zip_path
        except Exception as e:
            self.logger.error("ZIP 打包失败: %s", e)
            if optional:
                self.logger.warning("ZIP 为可选项，继续执行...")
                return None
            raise

    @staticmethod
    def _sanitize_filename(name: str) -> int:
        result = name.strip()
        for char in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']:
            result = result.replace(char, '_')
        result = ''.join(c if c.isprintable and ord(c) < 128 else '_' for c in result)
        result = result.replace(' ', '_')
        return result[:50] if len(result) > 50 else result

    @staticmethod
    def _format_size(size_bytes) -> str:
        for unit in ['B', 'KB', 'MB', 'GB']:
            if abs(size_bytes) < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"

    def get_pack_stats(self) -> Dict[str, Any]:
        return self._pack_stats


def main():
    import argparse

    parser = argparse.ArgumentParser(description="PharmaIntel Sources Packer - R3 规范打包工具")
    parser.add_argument(
        "--source-dir",
        type=str,
        default="output/real_test_results_20260402_165809",
        help="源数据目录 (default: output/real_test_results_20260402_165809)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="输出目录 (default: 自动生成 comprehensive_e2e_YYYYMMDD_HHMMSS)",
    )
    parser.add_argument("--no-zip", action="store_true", help="跳过 ZIP 打包")
    args = parser.parse_args()

    source_dir = Path(args.source_dir)
    if not source_dir.exists():
        print(f"错误: 源数据目录不存在: {source_dir}")
        return 1

    output_dir = Path(args.output_dir) if args.output_dir else None

    print("=" * 60)
    print("PharmaIntel Sources Packer")
    print("spec.md Requirement R3 compliant")
    print("=" * 60)
    print(f"源数据: {source_dir}")
    print(f"输出到: {output_dir or '自动生成'}")
    print()

    packer = SourcesPacker(source_dir, output_dir)
    sources_dir = packer.pack()

    stats = packer.get_pack_stats()

    print()
    print("=" * 60)
    print("[OK] 打包完成!")
    print("=" * 60)
    print(f"  [DIR] Sources目录: {sources_dir}")
    if stats.get("zip_path"):
        print(f"  [ZIP] ZIP文件:    {stats['zip_path']}")
    print(f"  [CHK] 校验和:     {stats.get('checksum_path', 'N/A')}")
    print(f"  [STAT] 统计:")
    print(f"     - 药品数:   {stats['total_drugs']}")
    print(f"     - 文件总数: {stats['total_files']}")
    print(f"     - 总大小:   {SourcesPacker._format_size(stats['total_size_bytes'])}")

    print()
    print("目录结构预览:")
    for drug_stat in stats.get("drug_stats", []):
        print(f"  [DIR] {drug_stat['folder_name']}/")
        print(f"     [OK] {drug_stat['successful_sources']} 个数据源成功")
        if drug_stat['source_details']['fail']:
            print(f"     [FAIL] {', '.join(drug_stat['source_details']['fail'])}")

    return 0


if __name__ == "__main__":
    exit(main())
