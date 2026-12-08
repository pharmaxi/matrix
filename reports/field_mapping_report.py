"""
reports/field_mapping_report.py
字段映射报告生成器（R3.1）

功能：
  - 动态发现所有已注册的数据源模块
  - 生成四章节结构的字段映射报告（Markdown格式）
  - 分析各数据源的字段映射规则、覆盖率和数据质量

四章节结构：
  第1章 概述：药品信息、数据源统计、总体映射覆盖率
  第2章 各数据源字段映射明细表：逐字段展示映射关系
  第3章 数据模板说明：标准模型定义、未覆盖字段分析
  第4章 映射质量问题：类型不匹配、复杂映射、缺失字段等

输出格式：Markdown（主要），预留 HTML/PDF 扩展接口
"""

from __future__ import annotations

import importlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import sys

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.formatting.rule import FormulaRule, CellIsRule
    _OPENPYXL_AVAILABLE = True
except ImportError:
    Workbook = None
    _OPENPYXL_AVAILABLE = False

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    from sources import base as sources_base
except ImportError:
    sources_base = None


# ════════════════════════════════════════════════════════════
# 数据类定义
# ════════════════════════════════════════════════════════════

@dataclass
class FieldMappingEntry:
    """单条字段映射记录"""
    target_field: str          # 目标字段名（标准模型中的字段）
    source_path: str           # 原始字段路径（如 products[0].brand_name）
    mapping_rule: str          # 映射规则描述（如"直接取首项"、"拼接"）
    sample_value: Any = None   # 数据样例值
    coverage_status: str = "✅"  # 覆盖状态: "✅" / "⚠️" / "❌"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SourceMappingResult:
    """单个数据源的映射结果"""
    source_name: str                    # 数据源名称（如 FDA、EMA）
    coverage_rate: float = 0.0          # 覆盖率 (0.0 ~ 1.0)
    fields: list[FieldMappingEntry] = field(default_factory=list)
    total_fields: int = 0               # 该数据源应提供的总字段数
    covered_fields: int = 0             # 实际覆盖的字段数
    quality_issues: list[dict] = field(default_factory=list)  # 质量问题列表

    @property
    def coverage_percent(self) -> str:
        return f"{self.coverage_rate * 100:.1f}%"

    def to_dict(self) -> dict:
        return {
            "source_name": self.source_name,
            "coverage_rate": self.coverage_rate,
            "coverage_percent": self.coverage_percent,
            "total_fields": self.total_fields,
            "covered_fields": self.covered_fields,
            "fields": [f.to_dict() for f in self.fields],
            "quality_issues": self.quality_issues,
        }


# ════════════════════════════════════════════════════════════
# 标准数据模型定义（目标字段）
# ════════════════════════════════════════════════════════════

STANDARD_MODEL_FIELDS: list[dict] = [
    {"field": "drug_name", "type": "str", "description": "药品通用名（INN）"},
    {"field": "brand_name", "type": "str", "description": "商品名/品牌名"},
    {"field": "generic_name", "type": "str", "description": "通用名"},
    {"field": "manufacturer", "type": "str", "description": "生产厂家"},
    {"field": "dosage_form", "type": "str", "description": "剂型"},
    {"field": "route", "type": "str", "description": "给药途径"},
    {"field": "indications", "type": "str", "description": "适应症"},
    {"field": "pk_parameters", "type": "str | dict", "description": "药代动力学参数"},
    {"field": "bioavailability", "type": "str", "description": "生物利用度"},
    {"field": "adverse_reactions", "type": "str", "description": "不良反应"},
    {"field": "drug_interactions", "type": "str", "description": "药物相互作用"},
    {"field": "pregnancy", "type": "str", "description": "妊娠用药"},
    {"field": "pediatric_use", "type": "str", "description": "儿科使用"},
    {"field": "geriatric_use", "type": "str", "description": "老年使用"},
    {"field": "clinical_pharmacology", "type": "str", "description": "临床药理学"},
    {"field": "mechanism_of_action", "type": "str", "description": "作用机制"},
    {"field": "contraindications", "type": "str", "description": "禁忌症"},
    {"field": "bcs_class", "type": "str", "description": "BCS分类"},
    {"field": "is_low_risk", "type": "bool", "description": "是否属于ICH M13A低风险豁免范围"},
    {"field": "application_number", "type": "str", "description": "申请号（NDA/ANDA）"},
    {"field": "ndc_codes", "type": "list[str]", "description": "NDC代码列表"},
    {"field": "products", "type": "list[dict]", "description": "产品列表（多规格）"},
    {"field": "articles", "type": "list[dict]", "description": "文献列表（PubMed）"},
    {"field": "status", "type": "str", "description": "查询状态"},
    {"field": "source_url", "type": "str", "description": "原始数据来源URL"},
]


# ════════════════════════════════════════════════════════════
# 各数据源的预定义映射规则（基于对 sources/ 的分析）
# ════════════════════════════════════════════════════════════

SOURCE_FIELD_MAPPINGS: dict[str, list[dict]] = {
    "FDA": [
        {"target": "brand_name", "source_path": "results[0].openfda.brand_name[0]",
         "rule": "直接取首项", "important": True},
        {"target": "generic_name", "source_path": "results[0].openfda.generic_name[0]",
         "rule": "直接取首项", "important": True},
        {"target": "manufacturer", "source_path": "results[0].openfda.manufacturer_name[0]",
         "rule": "直接取首项", "important": True},
        {"target": "application_number", "source_path": "results[0].openfda.application_number[0]",
         "rule": "直接取首项", "important": False},
        {"target": "dosage_form", "source_path": "results[0].dosage_form_and_administration",
         "rule": "从用法用量章节提取", "important": False},
        {"target": "route", "source_path": "results[0].openfda.route[0]",
         "rule": "直接取首项（默认Oral）", "important": True},
        {"target": "pk_parameters", "source_path": "results[0].clinical_pharmacology",
         "rule": "取临床药理学章节文本", "important": True},
        {"target": "adverse_reactions", "source_path": "results[0].adverse_reactions[0]",
         "rule": "取不良反应章节", "important": True},
        {"target": "indications", "source_path": "results[0].indications_and_usage[0]",
         "rule": "取适应症章节", "important": True},
        {"target": "contraindications", "source_path": "results[0].contraindications[0]",
         "rule": "取禁忌症章节", "important": False},
        {"target": "pregnancy", "source_path": "results[0].pregnancy[0]",
         "rule": "取妊娠章节", "important": False},
        {"target": "pediatric_use", "source_path": "results[0].pediatric_use[0]",
         "rule": "取儿科使用章节", "important": False},
        {"target": "geriatric_use", "source_path": "results[0].geriatric_use[0]",
         "rule": "取老年使用章节", "important": False},
        {"target": "clinical_pharmacology", "source_path": "results[0].clinical_pharmacology[0]",
         "rule": "取完整临床药理学文本", "important": True},
        {"target": "mechanism_of_action", "source_path": "results[0].mechanism_of_action[0]",
         "rule": "取作用机制章节", "important": False},
        {"target": "drug_interactions", "source_path": "results[0].drug_interactions[0]",
         "rule": "取药物相互作用章节", "important": False},
        {"target": "bioavailability", "source_path": "results[0].clinical_pharmacology",
         "rule": "从临床药理学中提取生物利用度段落", "important": False},
        {"target": "ndc_codes", "source_path": "results[0].openfda.product_ndc",
         "rule": "直接取NDC列表", "important": False},
        {"target": "products", "source_path": "results[]",
         "rule": "遍历所有结果记录", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "meta.last_updated 或 openfda_url",
         "rule": "API元数据或构造URL", "important": False},
    ],
    "EMA": [
        {"target": "brand_name", "source_path": "data[].medicinal_products[].name",
         "rule": "从药品数据库匹配的产品名", "important": True},
        {"target": "generic_name", "source_path": "data[].active_substances[].name",
         "rule": "取活性成分名称", "important": True},
        {"target": "manufacturer", "source_path": "data[].ma_holder.name",
         "rule": "取上市许可持有人", "important": True},
        {"target": "dosage_form", "source_path": "data[].pharmaceutical_forms[].name",
         "rule": "取剂型信息", "important": False},
        {"target": "route", "source_path": "data[].routes_of_administration[]",
         "rule": "取给药途径列表", "important": True},
        {"target": "pk_parameters", "source_path": "SmPC PDF解析结果",
         "rule": "从PDF提取PK参数表格", "important": True},
        {"target": "adverse_reactions", "source_path": "SmPC PDF不良反应章节",
         "rule": "从PDF提取不良反应", "important": True},
        {"target": "indications", "source_path": "SmPC PDF适应症章节",
         "rule": "从PDF提取治疗指征", "important": True},
        {"target": "products", "source_path": "data[].medicinal_products[]",
         "rule": "遍历所有EMA注册产品", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "epar_url 或 smpc_pdf_url",
         "rule": "EPAR页面或SmPC PDF链接", "important": False},
    ],
    "PMDA": [
        {"target": "brand_name", "source_path": "products[].name",
         "rule": "取产品名称", "important": True},
        {"target": "generic_name", "source_path": "搜索关键词或INN推断",
         "rule": "从产品名或成分推断", "important": True},
        {"target": "manufacturer", "source_path": "products[].applicant",
         "rule": "取申请人/厂商", "important": True},
        {"target": "pk_parameters", "source_path": "IF PDF解析结果",
         "rule": "从IF文件提取PK参数", "important": True},
        {"target": "products", "source_path": "products[]",
         "rule": "遍历所有PMDA产品", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "pdf_url",
         "rule": "IF文件PDF链接", "important": False},
    ],
    "PubMed": [
        {"target": "articles", "source_path": "articles[]",
         "rule": "文献列表（title/year/journal/pmid/doi/url）", "important": True},
        {"target": "bcs_class", "source_path": "文章内容关键词匹配",
         "rule": "从文献摘要推断BCS分类", "important": False},
        {"target": "count", "source_path": "count",
         "rule": "文献总数", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "articles[].url",
         "rule": "PubMed文献链接", "important": False},
    ],
    "ICH M13A": [
        {"target": "bcs_class", "source_path": "PDF全文关键词匹配",
         "rule": "BCS I/III 分类判断", "important": True},
        {"target": "is_low_risk", "source_path": "PDF全文逻辑判断",
         "rule": "低风险豁免资格判定", "important": True},
        {"target": "is_bcs_1_or_3", "source_path": "PDF全文关键词匹配",
         "rule": "是否为BCS I或III类", "important": True},
        {"target": "confidence", "source_path": "匹配置信度评估",
         "rule": "高/中/低置信度", "important": True},
        {"target": "context", "source_path": "PDF上下文片段",
         "rule": "相关段落摘录", "important": False},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "source_url",
         "rule": "ICH官方PDF链接", "important": False},
    ],
    "CDE": [
        {"target": "drug_name", "source_path": "试验登记信息",
         "rule": "从CDE临床试验登记获取", "important": True},
        {"target": "indications", "source_path": "试验适应症",
         "rule": "BE试验目标适应症", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "CDE平台URL",
         "rule": "CDE临床试验登记链接", "important": False},
    ],
    "DailyMed": [
        {"target": "brand_name", "source_path": "产品标签数据",
         "rule": "从DailyMed标签提取", "important": True},
        {"target": "generic_name", "source_path": "活性成分",
         "rule": "从标签提取通用名", "important": True},
        {"target": "indications", "source_path": "标签适应症章节",
         "rule": "从Structured Product Label提取", "important": True},
        {"target": "pk_parameters", "source_path": "标签临床药理学章节",
         "rule": "从SPL提取PK参数", "important": True},
        {"target": "adverse_reactions", "source_path": "标签不良反应章节",
         "rule": "从SPL提取不良反应", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "label_url 或 spl_url",
         "rule": "DailyMed标签集ID或setlink", "important": False},
    ],
    "NMPA": [
        {"target": "drug_name", "source_path": "药品注册信息",
         "rule": "从NMPA数据库获取", "important": True},
        {"target": "manufacturer", "source_path": "生产企业",
         "rule": "从NMPA获取生产厂商", "important": True},
        {"target": "status", "source_path": "顶层.status",
         "rule": "查询状态标识", "important": True},
        {"target": "source_url", "source_path": "NMPA公示URL",
         "rule": "国家药监局公示页链接", "important": False},
    ],
}


# ════════════════════════════════════════════════════════════
# 核心类：FieldMappingReportGenerator
# ════════════════════════════════════════════════════════════

class FieldMappingReportGenerator:
    """
    字段映射报告生成器

    功能：
      1. 动态发现已注册的数据源模块
      2. 分析每个数据源的字段映射规则
      3. 计算映射覆盖率和质量指标
      4. 生成结构化的 Markdown 报告

    使用示例：
        generator = FieldMappingReportGenerator()
        report_md = generator.generate("dapagliflozin", drug_result_dict)

        # 可选：保存到文件
        with open("field_mapping_report.md", "w", encoding="utf-8") as f:
            f.write(report_md)
    """

    def __init__(self):
        self.timestamp = datetime.now()
        self._discovered_sources: list[str] = []
        self._source_results: list[SourceMappingResult] = []

    def generate(self, drug_name: str, drug_result: dict, format: str = "md") -> str:
        """
        生成字段映射报告，支持多种输出格式

        Args:
            drug_name: 药品名称（中文或英文）
            drug_result: 完整的药品查询结果字典（含所有数据源返回数据）
            format: 输出格式 ('md' | 'json' | 'excel')
                    - 'md': Markdown格式（默认）
                    - 'json': JSON结构化数据
                    - 'excel': Excel .xlsx 格式
                    - 'auto': 根据数据源自动选择（CDE→Excel，其他→JSON）

        Returns:
            报告内容字符串（md/json）或文件路径字符串（excel）
        """
        self._discover_sources(drug_result)
        self._analyze_mappings(drug_name, drug_result)

        if format == "auto":
            format = self._auto_select_format(drug_result)

        if format == "excel" or format == "xlsx":
            output_dir = PROJECT_ROOT / "output"
            output_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_name = drug_name.replace(" ", "_").replace("/", "-")
            output_path = str(output_dir / f"field_mapping_{safe_name}_{timestamp}.xlsx")
            return self.export_excel(output_path)

        if format == "json":
            return self.export_json(drug_name, drug_result)

        sections = [
            self._generate_chapter1_overview(drug_name, drug_result),
            self._generate_chapter2_mapping_details(),
            self._generate_chapter3_data_template(),
            self._generate_chapter4_quality_issues(),
        ]

        report = "\n\n".join(sections)
        return report

    def _auto_select_format(self, drug_result: dict) -> str:
        """
        根据数据源自动选择输出格式

        规则：
          - CDE 数据源 → 默认使用 Excel (.xlsx)
          - 其他数据源 → 默认使用 JSON (.json)
        """
        for key in drug_result:
            if "cde" in key.lower() and isinstance(drug_result.get(key), dict):
                if drug_result[key].get("status"):
                    return "excel"
        return "json"

    def generate_html(self, drug_name: str, drug_result: dict) -> str:
        """预留HTML格式扩展接口"""
        md_content = self.generate(drug_name, drug_result)
        html = self._markdown_to_html(md_content)
        return html

    def generate_pdf(self, drug_name: str, drug_result: dict, output_path: str) -> None:
        """预留PDF格式扩展接口"""
        raise NotImplementedError("PDF导出功能待实现（需依赖weasyprint或reportlab）")

    # ──────────────────────────────────────────────────────
    # 内部方法：数据源发现与分析
    # ──────────────────────────────────────────────────────

    def _discover_sources(self, drug_result: dict) -> None:
        """动态发现所有已注册的数据源"""
        self._discovered_sources = []

        known_source_keys = {
            "fda_drugs": "FDA openFDA",
            "fda_guidance": "FDA PSG",
            "fda_review": "FDA Review",
            "ema": "EMA EPAR/SmPC",
            "pmda": "PMDA IF",
            "pubmed": "PubMed",
            "ich_m13a": "ICH M13A",
            "cde": "CDE 临床试验",
            "dailymed": "DailyMed",
            "nmpa": "NMPA",
            "cde_yzxpj": "CDE 药品评价",
            "cde_reflisted": "CDE 参比制剂",
        }

        for key, display_name in known_source_keys.items():
            data = drug_result.get(key)
            if data and isinstance(data, dict) and data.get("status"):
                self._discovered_sources.append({
                    "key": key,
                    "display_name": display_name,
                    "status": data.get("status", ""),
                })

    def _analyze_mappings(self, drug_name: str, drug_result: dict) -> None:
        """分析每个数据源的字段映射情况"""
        self._source_results = []

        for src_info in self._discovered_sources:
            src_key = src_info["key"]
            src_display = src_info["display_name"]
            src_data = drug_result.get(src_key, {})

            if not isinstance(src_data, dict):
                continue

            result = self._analyze_single_source(src_key, src_display, src_data, drug_result)
            if result:
                self._source_results.append(result)

    def _analyze_single_source(
        self,
        src_key: str,
        src_display: str,
        src_data: dict,
        full_result: dict,
    ) -> Optional[SourceMappingResult]:
        """分析单个数据源的映射情况"""
        mappings_def = SOURCE_FIELD_MAPPINGS.get(src_key, [])
        if not mappings_def:
            return None

        entries: list[FieldMappingEntry] = []
        quality_issues: list[dict] = []
        covered_count = 0

        for mdef in mappings_def:
            target_field = mdef["target"]
            source_path = mdef["source_path"]
            rule = mdef["rule"]

            sample_value = self._extract_sample_value(src_data, source_path)
            status, issue = self._evaluate_coverage(target_field, sample_value, src_data)

            entry = FieldMappingEntry(
                target_field=target_field,
                source_path=source_path,
                mapping_rule=rule,
                sample_value=sample_value,
                coverage_status=status,
            )
            entries.append(entry)

            if status == "✅":
                covered_count += 1
            if issue:
                quality_issues.append(issue)

        total = len(mappings_def)
        rate = covered_count / total if total > 0 else 0.0

        return SourceMappingResult(
            source_name=src_display,
            coverage_rate=rate,
            fields=entries,
            total_fields=total,
            covered_fields=covered_count,
            quality_issues=quality_issues,
        )

    def _extract_sample_value(self, data: dict, path: str) -> Any:
        """根据路径表达式从数据中提取样例值"""
        try:
            parts = path.split(".")
            current = data
            for part in parts:
                if part == "顶层":
                    continue
                if part.endswith("[]"):
                    key = part[:-2]
                    if isinstance(current, list) and current:
                        current = current[0]
                        continue
                    if isinstance(current, dict):
                        current = current.get(key, [{}])
                        if isinstance(current, list) and current:
                            current = current[0]
                            continue
                    return None
                elif "[" in part and "]" in part:
                    match = re.match(r"(\w+)\[(\d+)\]", part)
                    if match:
                        key, idx = match.group(1), int(match.group(2))
                        current = current.get(key, {})
                        if isinstance(current, list) and len(current) > idx:
                            current = current[idx]
                        else:
                            return None
                    else:
                        return None
                else:
                    if isinstance(current, dict):
                        current = current.get(part)
                    else:
                        return None
                if current is None:
                    return None

            if isinstance(current, (str, int, float, bool)):
                val_str = str(current)
                return val_str[:80] + ("..." if len(val_str) > 80 else "")
            elif isinstance(current, list):
                return f"[{len(current)} items]"
            elif isinstance(current, dict):
                keys = list(current.keys())[:5]
                return "{" + ", ".join(keys) + ("..." if len(current.keys()) > 5 else "") + "}"
            return current
        except Exception:
            return None

    def _evaluate_coverage(
        self,
        target_field: str,
        sample_value: Any,
        src_data: dict,
    ) -> tuple[str, Optional[dict]]:
        """评估单个字段的覆盖状态和潜在质量问题"""
        if sample_value is not None and sample_value != "" and str(sample_value) != "[0 items]":
            status = "✅"
            issue = None

            type_expected = self._get_expected_type(target_field)
            type_actual = type(sample_value).__name__
            if type_expected and type_actual not in type_expected:
                issue = {
                    "field": target_field,
                    "issue_type": "类型不匹配",
                    "expected": type_expected,
                    "actual": type_actual,
                    "severity": "medium",
                }
                status = "⚠️"
        elif sample_value == "[0 items]" or (isinstance(sample_value, str) and sample_value.startswith("{") and "[]" in sample_value):
            status = "❌"
            issue = {
                "field": target_field,
                "issue_type": "空集合/无数据",
                "severity": "high" if target_field in ("drug_name", "brand_name", "pk_parameters") else "low",
            }
        else:
            status = "❌"
            issue = {
                "field": target_field,
                "issue_type": "缺失但重要" if target_field in (
                    "drug_name", "brand_name", "pk_parameters",
                    "indications", "adverse_reactions",
                ) else "缺失可选字段",
                "severity": "high" if target_field in (
                    "drug_name", "brand_name", "pk_parameters",
                ) else "low",
            }

        return status, issue

    def _get_expected_type(self, field_name: str) -> Optional[str]:
        """获取目标字段的期望类型"""
        for fdef in STANDARD_MODEL_FIELDS:
            if fdef["field"] == field_name:
                return fdef["type"]
        return None

    # ──────────────────────────────────────────────────────
    # 报告章节生成方法
    # ──────────────────────────────────────────────────────

    def _generate_chapter1_overview(self, drug_name: str, drug_result: dict) -> str:
        """第1章：概述"""
        lines = [
            "# 字段映射报告",
            "",
            f"> **生成时间**: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "---",
            "",
            "## 第1章 概述",
            "",
            "### 1.1 药品基本信息",
            "",
            f"| 属性 | 值 |",
            f"|------|-----|",
            f"| **药品名称** | {drug_name} |",
            f"| **查询时间戳** | {self.timestamp.isoformat()} |",
            f"| **涉及数据源数量** | {len(self._discovered_sources)} 个 |",
            "",
            "### 1.2 数据源清单",
            "",
            "| 序号 | 数据源 | 状态 | 关键字段数 |",
            "|:----:|--------|:----:|:----------:|",
        ]

        for i, src in enumerate(self._discovered_sources, 1):
            src_key = src["key"]
            matching_result = next(
                (r for r in self._source_results if r.source_name == src["display_name"]),
                None,
            )
            field_count = matching_result.covered_fields if matching_result else "-"
            status_emoji = self._status_to_emoji(src["status"])
            lines.append(f"| {i} | {src['display_name']} | {status_emoji} {src['status']} | {field_count} |")

        lines.extend([
            "",
            "### 1.3 总体映射覆盖率",
            "",
        ])

        if self._source_results:
            total_covered = sum(r.covered_fields for r in self._source_results)
            total_possible = sum(r.total_fields for r in self._source_results)
            weighted_avg = total_covered / total_possible if total_possible > 0 else 0.0

            lines.extend([
                f"- **加权平均覆盖率**: `{weighted_avg * 100:.1f}%`",
                f"- **总覆盖字段数**: {total_covered} / {total_possible}",
                "",
                "| 数据源 | 覆盖率 | 已覆盖 | 总计 |",
                "|--------|:------:|:------:|:----:|",
            ])

            for r in self._source_results:
                lines.append(
                    f"| {r.source_name} | {r.coverage_percent} | "
                    f"{r.covered_fields} | {r.total_fields} |"
                )

        lines.append("")
        return "\n".join(lines)

    def _generate_chapter2_mapping_details(self) -> str:
        """第2章：各数据源字段映射明细表"""
        lines = [
            "## 第2章 各数据源字段映射明细表",
            "",
            "以下逐个列出每个数据源的目标字段、原始路径、映射规则和数据样例。",
            "",
        ]

        for result in self._source_results:
            lines.extend([
                f"### 2.{self._source_results.index(result) + 1} {result.source_name}",
                "",
                f"**覆盖率**: {result.coverage_percent} （{result.covered_fields}/{result.total_fields} 字段）",
                "",
                "| 目标字段 | 原始字段路径 | 映射规则 | 数据样例 | 覆盖状态 |",
                "|----------|-------------|---------|---------|:--------:|",
            ])

            for entry in result.fields:
                sample_display = self._format_sample_value(entry.sample_value)
                lines.append(
                    f"| {entry.target_field} | `{entry.source_path}` | "
                    f"{entry.mapping_rule} | {sample_display} | {entry.coverage_status} |"
                )

            lines.append("")

        return "\n".join(lines)

    def _generate_chapter3_data_template(self) -> str:
        """第3章：数据模板说明"""
        lines = [
            "## 第3章 数据模板说明",
            "",
            "### 3.1 标准数据模型定义",
            "",
            "以下为 PharmaIntel 标准数据模型的所有目标字段定义：",
            "",
            "| 字段名 | 类型 | 描述 | 必要性 |",
            "|--------|------|------|:------:|",
        ]

        important_fields = {
            "drug_name", "brand_name", "generic_name", "manufacturer",
            "route", "indications", "pk_parameters", "adverse_reactions",
            "products", "status",
        }

        for fdef in STANDARD_MODEL_FIELDS:
            necessity = "**必需**" if fdef["field"] in important_fields else "可选"
            lines.append(
                f"| `{fdef['field']}` | `{fdef['type']}` | {fdef['description']} | {necessity} |"
            )

        lines.extend([
            "",
            "### 3.2 各数据源到标准模型的映射关系",
            "",
            "| 目标字段 | FDA | EMA | PMDA | PubMed | ICH M13A | CDE | DailyMed | NMPA |",
            "|----------|:---:|:---:|:----:|:------:|:-------:|:--:|:-------:|:----:|",
        ])

        all_targets = set()
        for mappings in SOURCE_FIELD_MAPPINGS.values():
            for m in mappings:
                all_targets.add(m["target"])

        for target in sorted(all_targets):
            row_parts = [f"`{target}`"]
            for src_name in ["FDA", "EMA", "PMDA", "PubMed", "ICH M13A", "CDE", "DailyMed", "NMPA"]:
                mappings = SOURCE_FIELD_MAPPINGS.get(src_name, [])
                found = any(m["target"] == target for m in mappings)
                row_parts.append("✅" if found else "—")
            lines.append(" | ".join(row_parts))

        lines.extend([
            "",
            "### 3.3 未覆盖字段清单及建议补充的数据源",
            "",
        ])

        uncovered = self._find_uncovered_fields()
        if uncovered:
            lines.append("| 未覆盖字段 | 建议补充来源 | 理由 |")
            lines.append("|----------|------------|------|")
            for item in uncovered:
                lines.append(
                    f"| `{item['field']}` | {item['suggested_source']} | {item['reason']} |"
                )
        else:
            lines.append("> ✅ 所有关键字段均有至少一个数据源覆盖。")

        lines.append("")
        return "\n".join(lines)

    def _generate_chapter4_quality_issues(self) -> str:
        """第4章：映射质量问题"""
        lines = [
            "## 第4章 映射质量问题",
            "",
            "本章汇总在字段映射过程中发现的潜在质量问题。",
            "",
        ]

        type_mismatches = []
        complex_mappings = []
        ambiguous_items = []
        missing_important = []

        for result in self._source_results:
            for issue in result.quality_issues:
                issue_type = issue.get("issue_type", "")
                severity = issue.get("severity", "low")
                enriched = {**issue, "source": result.source_name}

                if issue_type == "类型不匹配":
                    type_mismatches.append(enriched)
                elif issue_type in ("空集合/无数据",):
                    missing_important.append(enriched)
                elif issue_type in ("缺失但重要",):
                    missing_important.append(enriched)
                elif issue_type in ("缺失可选字段",):
                    ambiguous_items.append(enriched)

        lines.extend([
            "### 4.1 类型不匹配项",
            "",
        ])

        if type_mismatches:
            lines.append("| 数据源 | 字段 | 期望类型 | 实际类型 | 严重程度 |")
            lines.append("|--------|------|----------|----------|:--------:|")
            for item in type_mismatches:
                lines.append(
                    f"| {item['source']} | `{item['field']}` | "
                    f"`{item['expected']}` | `{item['actual']}` | {item['severity']} |"
                )
        else:
            lines.append("> ✅ 未检测到类型不匹配问题。")

        lines.extend([
            "",
            "### 4.2 多对一/一对多映射复杂项",
            "",
        ])

        complex_found = self._detect_complex_mappings()
        if complex_found:
            lines.append("| 数据源 | 目标字段 | 复杂性描述 | 建议 |")
            lines.append("|--------|----------|-----------|------|")
            for item in complex_found:
                lines.append(
                    f"| {item['source']} | `{item['field']}` | "
                    f"{item['description']} | {item['suggestion']} |"
                )
        else:
            lines.append("> ✅ 未检测到复杂的映射关系。")

        lines.extend([
            "",
            "### 4.3 需要人工确认的模糊项",
            "",
        ])

        if ambiguous_items:
            lines.append("| 数据源 | 字段 | 问题类型 | 严重程度 |")
            lines.append("|--------|------|----------|:--------:|")
            for item in ambiguous_items:
                lines.append(
                    f"| {item['source']} | `{item['field']}` | "
                    f"{item['issue_type']} | {item['severity']} |"
                )
        else:
            lines.append("> ✅ 未检测到需要人工确认的模糊项。")

        lines.extend([
            "",
            "### 4.4 缺失但重要的字段",
            "",
        ])

        important_missing = [i for i in missing_important if i.get("severity") == "high"]
        if important_missing:
            lines.append("| 数据源 | 字段 | 问题类型 | 建议 |")
            lines.append("|--------|------|----------|------|")
            for item in important_missing:
                suggestion = self._suggest_fix_for_missing(item)
                lines.append(
                    f"| {item['source']} | `{item['field']}` | "
                    f"{item['issue_type']} | {suggestion} |"
                )
        else:
            lines.append("> ✅ 所有重要字段均已覆盖。")

        lines.extend([
            "",
            "---",
            "",
            f"*报告由 PharmaIntel FieldMappingReportGenerator 自动生成*",
            f"*生成时间: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}*",
        ])

        return "\n".join(lines)

    # ──────────────────────────────────────────────────────
    # 辅助方法
    # ──────────────────────────────────────────────────────

    def _status_to_emoji(self, status: str) -> str:
        s = status.lower()
        if "success" in s or "完成" in s or "✅" in s:
            return "✅"
        if "not_found" in s or "未找到" in s or "⚠️" in s:
            return "⚠️"
        if "error" in s or "失败" in s or "❌" in s:
            return "❌"
        return "ℹ️"

    def _format_sample_value(self, value: Any) -> str:
        """格式化样例值用于表格显示"""
        if value is None:
            return "`None`"
        s = str(value)
        if len(s) > 50:
            return f"`{s[:47]}...`"
        return f"`{s}`"

    def _find_uncovered_fields(self) -> list[dict]:
        """找出未被任何数据源覆盖的标准模型字段"""
        covered_by_any = set()
        for mappings in SOURCE_FIELD_MAPPINGS.values():
            for m in mappings:
                covered_by_any.add(m["target"])

        uncovered = []
        suggestions = {
            "bioavailability": {"source": "FDA Label / DailyMed", "reason": "生物利用度通常在说明书临床药理学章节"},
            "drug_interactions": {"source": "FDA Label / EMA SmPC", "reason": "药物相互作用是说明书标准章节"},
            "bcs_class": {"source": "PubMed 文献 / ICH M13A", "reason": "BCS分类需从文献或指导原则推断"},
            "geriatric_use": {"source": "FDA Label", "reason": "老年用药通常仅在FDA标签中有详细说明"},
        }

        for fdef in STANDARD_MODEL_FIELDS:
            fname = fdef["field"]
            if fname not in covered_by_any:
                sug = suggestions.get(fname, {"source": "待定", "reason": "需人工评估"})
                uncovered.append({
                    "field": fname,
                    "suggested_source": sug["source"],
                    "reason": sug["reason"],
                })

        return uncovered

    def _detect_complex_mappings(self) -> list[dict]:
        """检测复杂的多对一/一对多映射"""
        complex_items = []
        for result in self._source_results:
            for entry in result.fields:
                path = entry.source_path
                if "[]" in path or path.count(".") > 3:
                    complex_items.append({
                        "source": result.source_name,
                        "field": entry.target_field,
                        "description": f"路径嵌套较深或多层级数组: `{path}`",
                        "suggestion": "建议增加中间层验证逻辑",
                    })
        return complex_items

    def _suggest_fix_for_missing(self, issue: dict) -> str:
        """针对缺失字段给出修复建议"""
        field = issue.get("field", "")
        fixes = {
            "drug_name": "检查查询参数是否正确传递",
            "brand_name": "尝试用品牌名重新查询",
            "pk_parameters": "检查PDF解析是否成功执行",
            "indications": "确认数据源是否包含说明书全文",
        }
        return fixes.get(field, "考虑添加备选数据源或降级策略")

    def _markdown_to_html(self, md_text: str) -> str:
        """简单的Markdown转HTML（基础实现）"""
        try:
            import markdown
            return markdown.markdown(md_text, extensions=["tables", "fenced_code"])
        except ImportError:
            html = md_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            html = f"<pre>{html}</pre>"
            return html

    def export_json(self, drug_name: str, drug_result: dict) -> str:
        """导出完整的结构化JSON（用于程序化处理）"""
        self.generate(drug_name, drug_result)
        output = {
            "metadata": {
                "generated_at": self.timestamp.isoformat(),
                "drug_name": drug_name,
                "generator": "FieldMappingReportGenerator",
                "version": "R3.1",
            },
            "sources_analyzed": len(self._discovered_sources),
            "source_list": self._discovered_sources,
            "overall_coverage": {
                "weighted_average": sum(r.coverage_rate for r in self._source_results) / max(len(self._source_results), 1),
                "total_covered": sum(r.covered_fields for r in self._source_results),
                "total_possible": sum(r.total_fields for r in self._source_results),
            },
            "source_results": [r.to_dict() for r in self._source_results],
            "standard_model": STANDARD_MODEL_FIELDS,
        }
        return json.dumps(output, ensure_ascii=False, indent=2)

    def export_excel(self, output_path: str) -> str:
        """
        导出字段映射报告为 Excel (.xlsx) 格式

        Excel 文件包含 4 个工作表：
          工作表1: "字段映射明细" - 每个字段的映射详情
          工作表2: "覆盖率统计" - 各数据源覆盖率对比
          工作表3: "质量问题" - 检测到的数据质量问题
          工作表4: "元数据" - 报告基本信息和质量指标

        Args:
            output_path: 输出的 .xlsx 文件完整路径

        Returns:
            生成的文件路径

        Raises:
            RuntimeError: 当 openpyxl 未安装时抛出
        """
        if not _OPENPYXL_AVAILABLE or Workbook is None:
            raise RuntimeError(
                "openpyxl 库未安装，无法生成 Excel 报告。"
                "请执行: pip install openpyxl>=3.1.0"
            )

        wb = Workbook()

        # ── 工作表1：字段映射明细 ──
        ws_detail = wb.active
        ws_detail.title = "字段映射明细"
        self._build_sheet_mapping_details(ws_detail)

        # ── 工作表2：覆盖率统计 ──
        ws_coverage = wb.create_sheet("覆盖率统计")
        self._build_sheet_coverage_stats(ws_coverage)

        # ── 工作表3：质量问题 ──
        ws_issues = wb.create_sheet("质量问题")
        self._build_sheet_quality_issues(ws_issues)

        # ── 工作表4：元数据 ──
        ws_meta = wb.create_sheet("元数据")
        self._build_sheet_metadata(ws_meta)

        # 确保输出目录存在
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        wb.save(str(out_file))

        return str(out_file.absolute())

    # ──────────────────────────────────────────────────────
    # Excel 工作表构建方法（内部）
    # ──────────────────────────────────────────────────────

    def _build_sheet_mapping_details(self, ws) -> None:
        """构建工作表1：字段映射明细"""
        headers = ["标准字段", "原始字段", "原始值", "映射规则", "状态", "置信度", "数据源"]
        self._write_header_row(ws, headers)

        row_idx = 2
        for result in self._source_results:
            for entry in result.fields:
                raw_val = self._format_sample_value(entry.sample_value)
                confidence = self._calc_confidence(entry)
                ws.append([
                    entry.target_field,
                    entry.source_path,
                    raw_val,
                    entry.mapping_rule,
                    entry.coverage_status,
                    confidence,
                    result.source_name,
                ])
                row_idx += 1

        # 列宽自适应
        col_widths = [18, 40, 30, 22, 10, 10, 18]
        for i, width in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width

        # 冻结首行
        ws.freeze_panes = "A2"

        # 条件格式：状态列（第5列）根据值设置背景色
        green_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        red_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        yellow_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

        last_row = max(row_idx - 1, 2)
        status_col = "E"
        status_range = f"{status_col}2:{status_col}{last_row}"

        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="containsText", formula=['"✅"'], fill=green_fill),
        )
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="containsText", formula=['"❌"'], fill=red_fill),
        )
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="containsText", formula=['"⚠️"'], fill=yellow_fill),
        )

    def _build_sheet_coverage_stats(self, ws) -> None:
        """构建工作表2：覆盖率统计"""
        headers = ["数据源", "总标准字段数", "已映射字段数", "缺失字段数", "覆盖率(%)"]
        self._write_header_row(ws, headers)

        for result in self._source_results:
            missing = result.total_fields - result.covered_fields
            ws.append([
                result.source_name,
                result.total_fields,
                result.covered_fields,
                missing,
                f"{result.coverage_rate * 100:.1f}",
            ])

        # 汇总行
        if self._source_results:
            total_fields = sum(r.total_fields for r in self._source_results)
            total_covered = sum(r.covered_fields for r in self._source_results)
            total_missing = total_fields - total_covered
            overall_rate = total_covered / total_fields if total_fields > 0 else 0.0

            summary_row = len(self._source_results) + 2
            ws.append(["合计", total_fields, total_covered, total_missing, f"{overall_rate * 100:.1f}"])
            # 合计行加粗
            bold_font = Font(bold=True)
            for col in range(1, 6):
                ws.cell(row=summary_row, column=col).font = bold_font

        col_widths = [20, 16, 16, 14, 14]
        for i, width in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"

    def _build_sheet_quality_issues(self, ws) -> None:
        """构建工作表3：质量问题汇总"""
        headers = ["问题类型", "严重程度", "涉及字段", "数据源", "描述", "建议修复方案"]
        self._write_header_row(ws, headers)

        all_issues = []
        for result in self._source_results:
            for issue in result.quality_issues:
                issue_type = issue.get("issue_type", "未知")
                severity = issue.get("severity", "low")
                field_name = issue.get("field", "-")
                description = self._build_issue_description(issue)
                suggestion = self._suggest_fix_for_missing(issue)

                all_issues.append([
                    issue_type,
                    severity,
                    field_name,
                    result.source_name,
                    description,
                    suggestion,
                ])

        # 额外检测复杂映射问题
        complex_items = self._detect_complex_mappings()
        for item in complex_items:
            all_issues.append([
                "复杂映射路径",
                "medium",
                item["field"],
                item["source"],
                item["description"],
                item["suggestion"],
            ])

        for issue_row in all_issues:
            ws.append(issue_row)

        col_widths = [18, 12, 18, 18, 45, 35]
        for i, width in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"

    def _build_sheet_metadata(self, ws) -> None:
        """构建工作表4：报告元数据"""
        meta_pairs = [
            ("报告类型", "字段映射报告 (Field Mapping Report)"),
            ("生成器版本", "R3.1 (PharmaIntel)"),
            ("生成时间", self.timestamp.strftime("%Y-%m-%d %H:%M:%S")),
            ("ISO时间戳", self.timestamp.isoformat()),
            ("分析数据源数量", str(len(self._discovered_sources))),
            ("数据源列表", ", ".join(s["display_name"] for s in self._discovered_sources)),
        ]

        if self._source_results:
            total_covered = sum(r.covered_fields for r in self._source_results)
            total_possible = sum(r.total_fields for r in self._source_results)
            weighted_avg = sum(r.coverage_rate for r in self._source_results) / len(self._source_results)

            meta_pairs.extend([
                ("", ""),
                ("── 质量指标 ──", ""),
                ("加权平均覆盖率", f"{weighted_avg * 100:.1f}%"),
                ("总覆盖字段数", f"{total_covered} / {total_possible}"),
                ("最低覆盖率数据源", min((r for r in self._source_results), key=lambda x: x.coverage_rate).source_name if self._source_results else "N/A"),
                ("最高覆盖率数据源", max((r for r in self._source_results), key=lambda x: x.coverage_rate).source_name if self._source_results else "N/A"),
                ("检测到的质量问题总数", str(sum(len(r.quality_issues) for r in self._source_results))),
            ])

        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")

        ws.cell(row=1, column=1, value="属性").font = header_font
        ws.cell(row=1, column=1).fill = header_fill
        ws.cell(row=1, column=2, value="值").font = header_font
        ws.cell(row=1, column=2).fill = header_fill

        for idx, (key, val) in enumerate(meta_pairs, start=2):
            ws.cell(row=idx, column=1, value=key)
            ws.cell(row=idx, column=2, value=val)
            if key.startswith("──"):
                ws.cell(row=idx, column=1).font = Font(bold=True, color="4472C4")

        ws.column_dimensions["A"].width = 25
        ws.column_dimensions["B"].width = 60
        ws.freeze_panes = "A2"

    # ──────────────────────────────────────────────────────
    # Excel 辅助方法
    # ──────────────────────────────────────────────────────

    def _write_header_row(self, ws, headers: list[str]) -> None:
        """
        写入带格式的表头行

        统一样式：白色加粗字体 + 深蓝色背景 + 居中对齐 + 细边框
        """
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin'),
        )

        for col_idx, header_text in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header_text)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center_align
            cell.border = thin_border

    def _calc_confidence(self, entry: FieldMappingEntry) -> str:
        """
        根据字段映射状态计算置信度等级

        规则：
          ✅ 完整匹配 → 高 (high)
          ⚠️ 部分匹配/类型警告 → 中 (medium)
          ❌ 缺失 → 低 (low)
        """
        if entry.coverage_status == "✅":
            return "高"
        elif entry.coverage_status == "⚠️":
            return "中"
        else:
            return "低"

    def _build_issue_description(self, issue: dict) -> str:
        """构建质量问题的可读描述文本"""
        issue_type = issue.get("issue_type", "")
        field_name = issue.get("field", "")

        if issue_type == "类型不匹配":
            return (
                f"字段 '{field_name}' 类型不匹配："
                f"期望 {issue.get('expected', '?')}，实际 {issue.get('actual', '?')}"
            )
        elif issue_type == "空集合/无数据":
            return f"字段 '{field_name}' 返回空集合或无有效数据"
        elif issue_type == "缺失但重要":
            return f"关键字段 '{field_name}' 在当前数据源中缺失"
        elif issue_type == "缺失可选字段":
            return f"可选字段 '{field_name}' 未提供数据"
        else:
            return f"{issue_type}: {field_name}"

    # ──────────────────────────────────────────────────────
    # 工作流集成接口
    # ──────────────────────────────────────────────────────

    def generate_for_workflow(
        self,
        source_id: str,
        task_id: str,
        parsed_data: dict,
        format: Optional[str] = None,
    ) -> str:
        """
        工作流第6步调用接口：自动生成并保存字段映射报告

        此方法专为 Pipeline/Workflow 自动化场景设计，
        不涉及任何 LLM 调用，纯程序化转换。

        输出路径规范：
          outputs/{source_id}/{task_id}/mapping_report.{ext}

        Args:
            source_id: 数据源标识符（如 'cde', 'fda_drugs', 'ema' 等）
            task_id: 任务唯一标识（如 UUID 或时间戳字符串）
            parsed_data: 已解析的药品数据字典（完整查询结果）
            format: 输出格式覆盖选项
                     - None: 根据 source_id 自动选择（CDE→Excel，其他→JSON）
                     - 'excel' / 'xlsx': 强制使用 Excel 格式
                     - 'json': 强制使用 JSON 格式
                     - 'md': 使用 Markdown 格式

        Returns:
            生成的报告文件绝对路径

        示例用法（工作流中）：
            generator = FieldMappingReportGenerator()
            report_path = generator.generate_for_workflow(
                source_id="cde",
                task_id="task_20260404_001",
                parsed_data=drug_result_dict,
            )
        """
        if format is None:
            format = "excel" if source_id.lower() == "cde" else "json"

        drug_name = parsed_data.get("drug_name", "unknown_drug")

        # 构造标准化输出目录路径
        base_output_dir = PROJECT_ROOT / "outputs" / source_id / task_id
        base_output_dir.mkdir(parents=True, exist_ok=True)

        # 根据格式确定文件扩展名和内容生成方式
        if format in ("excel", "xlsx"):
            ext = "xlsx"
            filename = f"mapping_report.{ext}"
            filepath = base_output_dir / filename
            result_path = self.export_excel(str(filepath))
        elif format == "json":
            ext = "json"
            filename = f"mapping_report.{ext}"
            filepath = base_output_dir / filename
            content = self.export_json(drug_name, parsed_data)
            filepath.write_text(content, encoding="utf-8")
            result_path = str(filepath.absolute())
        else:
            ext = "md"
            filename = f"mapping_report.{ext}"
            filepath = base_output_dir / filename
            content = self.generate(drug_name, parsed_data)
            filepath.write_text(content, encoding="utf-8")
            result_path = str(filepath.absolute())

        print(f"[Workflow-Step6] 字段映射报告已生成: {result_path}")
        return result_path


# ════════════════════════════════════════════════════════════
# 便捷函数
# ════════════════════════════════════════════════════════════

def generate_field_mapping_report(drug_name: str, drug_result: dict) -> str:
    """
    快速生成字段映射报告的便捷函数

    Args:
        drug_name: 药品名称
        drug_result: 完整的药品查询结果

    Returns:
        Markdown格式的报告文本
    """
    generator = FieldMappingReportGenerator()
    return generator.generate(drug_name, drug_result)


def save_field_mapping_report(
    drug_name: str,
    drug_result: dict,
    output_dir: Path | str = None,
    format: str = "md",
) -> Path:
    """
    生成并保存字段映射报告到文件

    Args:
        drug_name: 药品名称
        drug_result: 完整的药品查询结果
        output_dir: 输出目录（默认为项目 output/ 目录）
        format: 输出格式 ('md' | 'json' | 'excel' | 'xlsx')

    Returns:
        生成的文件路径
    """
    generator = FieldMappingReportGenerator()

    if output_dir is None:
        output_dir = PROJECT_ROOT / "output"
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = drug_name.replace(" ", "_").replace("/", "-")

    if format == "md":
        content = generator.generate(drug_name, drug_result)
        filename = f"field_mapping_{safe_name}_{timestamp}.md"
        filepath = output_dir / filename
        filepath.write_text(content, encoding="utf-8")
    elif format == "json":
        content = generator.export_json(drug_name, drug_result)
        filename = f"field_mapping_{safe_name}_{timestamp}.json"
        filepath = output_dir / filename
        filepath.write_text(content, encoding="utf-8")
    elif format in ("excel", "xlsx"):
        filename = f"field_mapping_{safe_name}_{timestamp}.xlsx"
        filepath = output_dir / filename
        generator.export_excel(str(filepath))
    else:
        raise ValueError(f"不支持的格式: {format}，仅支持 'md'、'json' 或 'excel'")

    print(f"✅ 字段映射报告已保存: {filepath}")
    return filepath
