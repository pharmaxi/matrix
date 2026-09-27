"""
reports/report_comparator.py
双报告对比器（R3.3）

功能：
  - 从字段映射报告中提取所有 (字段, 原始值) 对
  - 从 LLM 分析报告中提取关键字段及其表述值
  - 逐字段比较并分类差异（6种差异类型）
  - 生成结构化的对比质量报告（Markdown格式）
  - 对两份报告分别进行质量评分
  - 支持三药品批量对比

差异分类：
  EXACT_MATCH       完全一致 ✅
  EXPRESSION_DIFF   表述差异（可接受）~
  FACT_CONFLICT     事实冲突 ❌
  MAPPING_ONLY      仅映射报告有 ⚠️
  LLM_ONLY          仅 LLM 报告有 ℹ️
  LLM_HALLUCINATION 可能幻觉 ⚠️
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from reports.field_mapping_report import FieldMappingEntry, STANDARD_MODEL_FIELDS


class DiffType(Enum):
    EXACT_MATCH = "exact_match"
    EXPRESSION_DIFF = "expression_diff"
    FACT_CONFLICT = "fact_conflict"
    MAPPING_ONLY = "mapping_only"
    LLM_ONLY = "llm_only"
    LLM_HALLUCINATION = "llm_hallucination"

    @property
    def label(self) -> str:
        _labels = {
            DiffType.EXACT_MATCH: "完全一致",
            DiffType.EXPRESSION_DIFF: "表述差异",
            DiffType.FACT_CONFLICT: "事实冲突",
            DiffType.MAPPING_ONLY: "仅映射报告有",
            DiffType.LLM_ONLY: "仅LLM报告有",
            DiffType.LLM_HALLUCINATION: "可能幻觉",
        }
        return _labels[self]

    @property
    def emoji(self) -> str:
        _emojis = {
            DiffType.EXACT_MATCH: "✅",
            DiffType.EXPRESSION_DIFF: "~",
            DiffType.FACT_CONFLICT: "❌",
            DiffType.MAPPING_ONLY: "⚠️",
            DiffType.LLM_ONLY: "ℹ️",
            DiffType.LLM_HALLUCINATION: "⚠️",
        }
        return _emojis[self]

    @property
    def severity(self) -> str:
        _sev = {
            DiffType.EXACT_MATCH: "info",
            DiffType.EXPRESSION_DIFF: "info",
            DiffType.FACT_CONFLICT: "error",
            DiffType.MAPPING_ONLY: "warning",
            DiffType.LLM_ONLY: "info",
            DiffType.LLM_HALLUCINATION: "warning",
        }
        return _sev[self]


@dataclass
class FieldComparison:
    field_name: str
    mapping_value: Any
    llm_value: Any
    diff_type: DiffType
    severity: str
    suggestion: str


@dataclass
class ComparisonResult:
    drug_name: str
    comparisons: list[FieldComparison] = field(default_factory=list)
    generated_at: str = ""

    @property
    def total_fields(self) -> int:
        return len(self.comparisons)

    def count_by_type(self, diff_type: DiffType) -> int:
        return sum(1 for c in self.comparisons if c.diff_type == diff_type)

    def summary_stats(self) -> dict[str, Any]:
        t = self.total_fields
        if t == 0:
            return {dt.value: {"count": 0, "percent": 0.0} for dt in DiffType}
        result = {}
        for dt in DiffType:
            cnt = self.count_by_type(dt)
            result[dt.value] = {"count": cnt, "percent": round(cnt / t * 100, 1)}
        return result


# ════════════════════════════════════════════════════════════
# 字段名映射表（中英文 + 别名）
# ════════════════════════════════════════════════════════════

FIELD_NAME_ALIASES: dict[str, str] = {
    "drug_name": "drug_name",
    "药品名称": "drug_name",
    "通用名": "generic_name",
    "通用名（INN）": "generic_name",
    "generic_name": "generic_name",
    "INN": "generic_name",
    "brand_name": "brand_name",
    "品牌名": "brand_name",
    "商品名": "brand_name",
    "商品名/品牌名": "brand_name",
    "manufacturer": "manufacturer",
    "生产企业": "manufacturer",
    "生产厂家": "manufacturer",
    "制造商": "manufacturer",
    "公司": "manufacturer",
    "持证商": "manufacturer",
    "dosage_form": "dosage_form",
    "剂型": "dosage_form",
    "route": "route",
    "给药途径": "route",
    "给药方式": "route",
    "indications": "indications",
    "适应症": "indications",
    "pk_parameters": "pk_parameters",
    "药代动力学参数": "pk_parameters",
    "PK参数": "pk_parameters",
    "Cmax": "Cmax",
    "峰浓度": "Cmax",
    "AUC": "AUC",
    "药时曲线下面积": "AUC",
    "tmax": "tmax",
    "达峰时间": "tmax",
    "t1/2": "t1/2",
    "末端消除半衰期": "t1/2",
    "半衰期": "t1/2",
    "bioavailability": "bioavailability",
    "生物利用度": "bioavailability",
    "绝对生物利用度": "bioavailability",
    "protein_binding": "protein_binding",
    "血浆蛋白结合率": "protein_binding",
    "adverse_reactions": "adverse_reactions",
    "不良反应": "adverse_reactions",
    "药物相互作用": "drug_interactions",
    "drug_interactions": "drug_interactions",
    "pregnancy": "pregnancy",
    "妊娠用药": "pregnancy",
    "pediatric_use": "pediatric_use",
    "儿科使用": "pediatric_use",
    "geriatric_use": "geriatric_use",
    "老年使用": "geriatric_use",
    "clinical_pharmacology": "clinical_pharmacology",
    "临床药理学": "clinical_pharmacology",
    "mechanism_of_action": "mechanism_of_action",
    "作用机制": "mechanism_of_action",
    "contraindications": "contraindications",
    "禁忌症": "contraindications",
    "bcs_class": "bcs_class",
    "BCS分类": "bcs_class",
    "is_low_risk": "is_low_risk",
    "低风险豁免": "is_low_risk",
    "application_number": "application_number",
    "申请号": "application_number",
    "NDA/ANDA号": "application_number",
    "ndc_codes": "ndc_codes",
    "NDC代码": "ndc_codes",
    "products": "products",
    "产品列表": "products",
    "status": "status",
    "状态": "status",
    "source_url": "source_url",
    "来源URL": "source_url",
    "metabolism": "metabolism",
    "代谢": "metabolism",
    "代谢途径": "metabolism",
    "主要代谢途径": "metabolism",
    "clearance": "clearance",
    "清除率": "clearance",
    "CL": "clearance",
    "volume_of_distribution": "volume_of_distribution",
    "分布容积": "volume_of_distribution",
    "Vd": "volume_of_distribution",
    "molecular_formula": "molecular_formula",
    "分子式": "molecular_formula",
    "分子量": "molecular_weight",
    "molecular_weight": "molecular_weight",
    "MW": "molecular_weight",
    "approval_date": "approval_date",
    "批准日期": "approval_date",
    "上市时间": "approval_date",
    "excretion": "excretion",
    "排泄": "excretion",
    "排泄方式": "excretion",
}

_PK_PARAM_FIELDS = {
    "Cmax", "AUC", "tmax", "t1/2", "bioavailability",
    "protein_binding", "clearance", "Vd",
}


def _normalize_field_name(raw_name: str) -> Optional[str]:
    raw_stripped = raw_name.strip()
    key = raw_stripped.lower()
    if key in FIELD_NAME_ALIASES:
        return FIELD_NAME_ALIASES[key]
    normalized = FIELD_NAME_ALIASES.get(raw_stripped)
    if normalized:
        return normalized
    for alias, canonical in FIELD_NAME_ALIASES.items():
        if alias.lower() == key or canonical.lower() == key:
            return canonical
    for alias, canonical in FIELD_NAME_ALIASES.items():
        if key in alias.lower() or alias.lower() in key:
            return canonical
    return None


# ════════════════════════════════════════════════════════════
# MappingReportParser —— 字段映射报告解析器
# ════════════════════════════════════════════════════════════

class MappingReportParser:
    """
    从 Markdown 格式的字段映射报告中提取所有 (字段, 原始值) 对。

    解析策略：
      1. 正则匹配第2章明细表中的行：| 字段名 | 路径 | 规则 | 样例值 | 状态 |
      2. 提取 target_field 和 sample_value
      3. 聚合所有数据源的同一目标字段（优先取 ✅ 状态的值）
    """

    def parse(self, markdown_text: str) -> dict[str, FieldMappingEntry]:
        result: dict[str, FieldMappingEntry] = {}
        table_row_pattern = re.compile(
            r'^\|\s*`?([\w\s/（）]+)`?\s*\|'
            r'\s*`?([^|]+)`?\s*\|'
            r'\s*([^|]+)\s*\|'
            r'\s*`?([^|]*)`?\s*\|'
            r'\s*([✅⚠️❌])\s*\|$',
            re.MULTILINE,
        )

        for match in table_row_pattern.finditer(markdown_text):
            target_field = match.group(1).strip()
            source_path = match.group(2).strip()
            mapping_rule = match.group(3).strip()
            sample_raw = match.group(4).strip()
            coverage_status = match.group(5).strip()

            sample_value = self._clean_sample_value(sample_raw)

            canonical = _normalize_field_name(target_field)
            if not canonical:
                canonical = target_field

            existing = result.get(canonical)
            if existing is None:
                result[canonical] = FieldMappingEntry(
                    target_field=canonical,
                    source_path=source_path,
                    mapping_rule=mapping_rule,
                    sample_value=sample_value,
                    coverage_status=coverage_status,
                )
            elif coverage_status == "✅" and existing.coverage_status != "✅":
                result[canonical] = FieldMappingEntry(
                    target_field=canonical,
                    source_path=source_path,
                    mapping_rule=mapping_rule,
                    sample_value=sample_value,
                    coverage_status=coverage_status,
                )

        return result

    def _clean_sample_value(self, raw: str) -> Optional[str]:
        if not raw or raw in ("...", "`None`", "None", "—"):
            return None
        cleaned = raw.strip().strip("`")
        if cleaned.startswith("[") and "items]" in cleaned:
            return None
        if cleaned.startswith("{") and cleaned.endswith("}"):
            return None
        if len(cleaned) > 200:
            return cleaned[:200] + "..."
        return cleaned if cleaned else None


# ════════════════════════════════════════════════════════════
# LLMReportParser —— LLM 报告解析器
# ════════════════════════════════════════════════════════════

class LLMReportParser:
    """
    从 LLM 分析报告（Markdown）中提取关键字段及其表述值。

    提取策略：
      1. 正则匹配已知字段名的 Markdown 表格行
      2. 匹配 PK 参数表格中的数值
      3. 匹配章节标题后的关键文本内容
      4. 支持中英文字段名
    """

    def parse(self, markdown_text: str) -> dict[str, str]:
        result: dict[str, str] = {}

        result.update(self._extract_table_fields(markdown_text))
        result.update(self._extract_pk_params(markdown_text))
        result.update(self._extract_section_content(markdown_text))
        result.update(self._extract_inline_facts(markdown_text))

        return result

    def _extract_table_fields(self, text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        lines = text.split("\n")
        i = 0
        while i < len(lines):
            stripped = lines[i].strip()
            if stripped.startswith("|"):
                header_line = stripped
                if i + 1 < len(lines) and re.match(r'^\|[\s\-:|]+\|$', lines[i + 1].strip()):
                    header_cells = [c.strip().strip("*").strip("`") for c in header_line.split("|")[1:-1]]
                    j = i + 2
                    while j < len(lines):
                        row_stripped = lines[j].strip()
                        if not row_stripped.startswith("|"):
                            break
                        if re.match(r'^\|[\s\-:|]+\|$', row_stripped):
                            j += 1
                            continue
                        row_cells = [c.strip() for c in row_stripped.split("|")[1:-1]]
                        for idx, cell in enumerate(row_cells):
                            if idx >= len(header_cells):
                                continue
                            hdr = header_cells[idx]
                            canonical = _normalize_field_name(hdr)
                            if canonical and canonical not in found:
                                val = cell.strip().strip("*").strip("`")
                                if val and val not in (
                                    "—", "-", "未知", "无", "无相关信息",
                                    "暂无数值", "请查阅完整FDA Label",
                                    "请查阅完整说明书", "不适用",
                                ):
                                    found[canonical] = val
                        j += 1
                    i = j
                    continue
            i += 1
        return found

    def _extract_pk_params(self, text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        pk_patterns = [
            (r'\|\s*Cmax\s*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "Cmax"),
            (r'\|\s*AUC\s*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "AUC"),
            (r'\|\s*tmax\s*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "tmax"),
            (r'\|\s*t1/2\s*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "t1/2"),
            (r'\|(?:[^|]*?)(?:生物利用度|bioavailability)[^|]*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "bioavailability"),
            (r'\|(?:[^|]*?)(?:血浆蛋白结合率|protein_binding)[^|]*\|[\s|]*\*{0,2}([^\n\*|]{1,60}?)\*{0,2}\s*\|', "protein_binding"),
        ]
        for pattern, field_name in pk_patterns:
            if field_name in found:
                continue
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if val and val not in ("—", "-", "未知", "无", "暂无数值", "不适用", "无数据"):
                    found[field_name] = val
        return found

    def _extract_section_content(self, text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        section_map = [
            (r'#{1,3}\s*[\. ]*适应症\s*\n+(.*?)(?=#{1,3}|\Z)', "indications"),
            (r'#{1,3}\s*[\. ]*用法用量\s*\n+(.*?)(?=#{1,3}|\Z)', "dosage_form"),
            (r'#{1,3}\s*[\. ]*不良反应\s*\n+(.*?)(?=#{1,3}|\Z)', "adverse_reactions"),
            (r'#{1,3}\s*[\. ]*禁忌症\s*\n+(.*?)(?=#{1,3}|\Z)', "contraindications"),
            (r'#{1,3}\s*[\. ]*药物相互作用\s*\n+(.*?)(?=#{1,3}|\Z)', "drug_interactions"),
            (r'#{1,3}\s*[\. ]*妊娠\s*\n+(.*?)(?=#{1,3}|\Z)', "pregnancy"),
            (r'#{1,3}\s*[\. ]*临床药理\s*\n+(.*?)(?=#{1,3}|\Z)', "clinical_pharmacology"),
            (r'#{1,3}\s*[\. ]*作用机制\s*\n+(.*?)(?=#{1,3}|\Z)', "mechanism_of_action"),
        ]
        for pattern, field_name in section_map:
            if field_name in found:
                continue
            m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if m:
                content = m.group(1).strip()
                content = re.sub(r'>[^\n]*\n?', '', content)
                content = re.sub(r'\*\*[^*]+\*\*', '', content)
                content = content[:300].strip()
                if content and len(content) > 10:
                    found[field_name] = content
        return found

    def _extract_inline_facts(self, text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        inline_patterns = [
            (r'(?:品牌名|商品名)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "brand_name"),
            (r'(?:企业|生产|厂家|制造商|公司)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "manufacturer"),
            (r'(?:通用名|INN)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "generic_name"),
            (r'(?:NDA|ANDA|申请号)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "application_number"),
            (r'(?:给药途径|route)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "route"),
            (r'(?:BCS\s*(?:分类|Class))\s*[：:]?\s*\*{0,2}([^\n*]{2,30}?)\*{0,2}', "bcs_class"),
            (r'(?:低风险|low.?risk)\s*[：:]?\s*(✅|🔴|⚠️|[^\n*]{2,20})', "is_low_risk"),
            (r'\*{1,2}(?:半衰期|t1/2|t½)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "t1/2"),
            (r'\*{1,2}(?:生物利用度|F\s*\(bioavailability\)|口服生物利用度)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "bioavailability"),
            (r'\*{1,2}(?:血浆蛋白结合率|protein_binding)\*{1,2}\s*[：:]?\s*\*{0,2}([^\*\n]+)', "protein_binding"),
            (r'\*{1,2}(?:代谢(?:途径)?|主要代谢(?:途径)?)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "metabolism"),
            (r'\*{1,2}(?:清除率|CL|clearance)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "clearance"),
            (r'\*{1,2}(?:分布容积|Vd|volume_of_distribution)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "volume_of_distribution"),
            (r'\*{1,2}(?:分子式|molecular_formula)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "molecular_formula"),
            (r'\*{1,2}(?:分子量|MW|molecular_weight)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "molecular_weight"),
            (r'\*{1,2}(?:批准日期|approval_date|上市时间)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "approval_date"),
            (r'\*{1,2}(?:排泄(?:方式)?)\*{1,2}\s*[：:]\s*\*{0,2}([^\*\n]+)', "excretion"),
            (r'血浆蛋白结合率\s*[：:]\s*~?(\S+)', "protein_binding"),
            (r'(?:Cmax|峰浓度)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "Cmax"),
            (r'(?:AUC|曲线下面积)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "AUC"),
            (r'(?:tmax|达峰时间)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "tmax"),
            (r'(?:剂型|dosage_form)\s*[：:]\s*\*{0,2}([^\*\n]+?)\*{0,2}', "dosage_form"),
            (r'(?:治疗领域|适应症)\s*[：:]\s*\*{0,2}([^\*\n]{5,100}?)\*{0,2}', "indications"),
        ]
        for pattern, field_name in inline_patterns:
            if field_name in found:
                continue
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if val and val not in ("—", "-", "未知", "无", ""):
                    found[field_name] = val
        return found


# ════════════════════════════════════════════════════════════
# 数值比较辅助函数
# ════════════════════════════════════════════════════════════

def _extract_numeric(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    s = re.sub(r'[~约大约≈≈]', '', s)
    s = re.sub(r'[％%]', '', s)
    m = re.search(r'[\d]+(?:[\.\d]*)?(?:\s*[eE][+-]?\d+)?', s)
    if m:
        try:
            return float(m.group())
        except ValueError:
            pass
    return None


def _numeric_diff_ratio(a: float, b: float) -> Optional[float]:
    if a == 0 and b == 0:
        return 0.0
    if a == 0 or b == 0:
        return None
    return abs(a - b) / max(abs(a), abs(b))


def _text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    a_lower = a.lower().strip()
    b_lower = b.lower().strip()
    if a_lower == b_lower:
        return 1.0
    if a_lower in b_lower or b_lower in a_lower:
        return 0.8
    words_a = set(re.findall(r'\w+', a_lower))
    words_b = set(re.findall(r'\w+', b_lower))
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union) if union else 0.0


def _values_semantically_equal(map_val: Any, llm_val: Any) -> bool:
    if map_val is None or llm_val is None:
        return False
    map_s = str(map_val).lower().strip()
    llm_s = str(llm_val).lower().strip()
    if map_s == llm_s:
        return True
    map_clean = re.sub(r'[\s%~约approximately\-\(\)]+', '', map_s)
    llm_clean = re.sub(r'[\s%~约approximately\-\(\)]+', '', llm_s)
    if map_clean and llm_clean and map_clean == llm_clean:
        return True
    num_m = _extract_numeric(map_val)
    num_l = _extract_numeric(llm_val)
    if num_m is not None and num_l is not None:
        ratio = _numeric_diff_ratio(num_m, num_l)
        if ratio is not None and ratio < 0.05:
            return True
    return False


# ════════════════════════════════════════════════════════════
# ReportComparator —— 核心比较算法
# ════════════════════════════════════════════════════════════

class ReportComparator:
    """
    双报告核心比较器

    差异分类逻辑（_classify_difference）：
      1. 两值完全相同 → EXACT_MATCH
      2. 数值差异 < ±10% 或表述相似 → EXPRESSION_DIFF
      3. 数值差异 > ±50% 或事实矛盾 → FACT_CONFLICT
      4. 仅一方有值 → MAPPING_ONLY / LLM_ONLY
      5. LLM 有值但映射报告无且无法验证 → LLM_HALLUCINATION
    """

    NUMERIC_TOLERANCE = 0.10
    NUMERIC_CONFLICT_THRESHOLD = 0.50
    TEXT_SIMILARITY_THRESHOLD = 0.5

    def compare(self, mapping_report_md: str, llm_report_md: str,
                drug_name: str = "未知药品") -> ComparisonResult:
        mapping_parser = MappingReportParser()
        llm_parser = LLMReportParser()

        mapping_data = mapping_parser.parse(mapping_report_md)
        llm_data = llm_parser.parse(llm_report_md)

        all_fields = set(mapping_data.keys()) | set(llm_data.keys())

        comparisons: list[FieldComparison] = []
        for fname in sorted(all_fields):
            map_entry = mapping_data.get(fname)
            llm_val = llm_data.get(fname)

            map_val = map_entry.sample_value if map_entry else None

            diff_type = self._classify_difference(fname, map_val, llm_val)
            severity = diff_type.severity
            suggestion = self._generate_suggestion(diff_type, fname, map_val, llm_val)

            fc = FieldComparison(
                field_name=fname,
                mapping_value=map_val,
                llm_value=llm_val,
                diff_type=diff_type,
                severity=severity,
                suggestion=suggestion,
            )
            comparisons.append(fc)

        return ComparisonResult(
            drug_name=drug_name,
            comparisons=comparisons,
            generated_at=datetime.now().isoformat(),
        )

    def _classify_difference(self, field: str, map_val: Any, llm_val: Any) -> DiffType:
        map_has = map_val is not None and str(map_val).strip() not in ("", "None", "[0 items]")
        llm_has = llm_val is not None and str(llm_val).strip() not in ("", "None", "无相关信息", "无", "—")

        if map_has and llm_has:
            if _values_semantically_equal(map_val, llm_val):
                return DiffType.EXACT_MATCH

            num_m = _extract_numeric(map_val)
            num_l = _extract_numeric(llm_val)

            if num_m is not None and num_l is not None:
                ratio = _numeric_diff_ratio(num_m, num_l)
                if ratio is not None:
                    if ratio <= self.NUMERIC_TOLERANCE:
                        return DiffType.EXPRESSION_DIFF
                    elif ratio >= self.NUMERIC_CONFLICT_THRESHOLD:
                        return DiffType.FACT_CONFLICT
                    else:
                        sim = _text_similarity(str(map_val), str(llm_val))
                        if sim >= self.TEXT_SIMILARITY_THRESHOLD:
                            return DiffType.EXPRESSION_DIFF
                        else:
                            return DiffType.FACT_CONFLICT

            sim = _text_similarity(str(map_val), str(llm_val))
            if sim >= self.TEXT_SIMILARITY_THRESHOLD:
                return DiffType.EXPRESSION_DIFF

            map_s = str(map_val).lower()
            llm_s = str(llm_val).lower()
            if any(keyword in llm_s for keyword in ["未找到", "数据缺失", "无法确定", "需查阅", "无相关信息", "暂无"]):
                return DiffType.EXPRESSION_DIFF

            return DiffType.FACT_CONFLICT

        elif map_has and not llm_has:
            if field in _PK_PARAM_FIELDS or field in (
                "indications", "adverse_reactions", "contraindications",
                "drug_interactions", "pregnancy", "clinical_pharmacology",
                "mechanism_of_action",
            ):
                return DiffType.MAPPING_ONLY
            return DiffType.MAPPING_ONLY

        elif not map_has and llm_has:
            standard_fields = {f["field"] for f in STANDARD_MODEL_FIELDS}
            if field in standard_fields:
                return DiffType.LLM_HALLUCINATION
            return DiffType.LLM_ONLY

        else:
            return DiffType.EXACT_MATCH

    def _generate_suggestion(self, diff_type: DiffType, field: str,
                             map_val: Any, llm_val: Any) -> str:
        suggestions = {
            DiffType.EXACT_MATCH: "两份报告一致，无需处理",
            DiffType.EXPRESSION_DIFF: f"表述差异可接受（'{self._truncate(map_val)}' vs '{self._truncate(llm_val)}'），建议以映射报告原始值为准",
            DiffType.FACT_CONFLICT: f"⚠️ 存在事实冲突（映射报告:'{self._truncate(map_val)}' vs LLM:'{self._truncate(llm_val)}'），建议以映射报告（官方数据源）为准，人工核实LLM值",
            DiffType.MAPPING_ONLY: f"LLM报告遗漏了该字段（映射报告值: '{self._truncate(map_val)}'），建议补充到LLM报告中",
            DiffType.LLM_ONLY: f"LLM报告提供了额外信息（值: '{self._truncate(llm_val)}'），可作为信息增量参考",
            DiffType.LLM_HALLUCINATION: f"⚠️ LLM报告包含映射报告中不存在的标准字段值（'{self._truncate(llm_val)}'），可能是幻觉，建议人工核实",
        }
        return suggestions.get(diff_type, "需人工审核")

    @staticmethod
    def _truncate(val: Any, max_len: int = 30) -> str:
        if val is None:
            return "无"
        s = str(val).strip()
        return s[:max_len] + ("..." if len(s) > max_len else "")


# ════════════════════════════════════════════════════════════
# 质量评分算法
# ════════════════════════════════════════════════════════════

def calculate_mapping_report_score(comparison: ComparisonResult) -> float:
    """
    字段映射报告评分：忠实度高但可读性一般

    评分规则：
      基础分 100
      - 每个 MAPPING_ONLY（LLM遗漏）扣 1 分
      - 每个 FACT_CONFLICT（如果映射报告是对的）不扣分
      覆盖率权重 40%，准确性权重 60%
    """
    base_score = 100.0
    stats = comparison.summary_stats()

    missing_count = stats.get("mapping_only", {}).get("count", 0)
    fact_conflict_count = stats.get("fact_conflict", {}).get("count", 0)
    total = comparison.total_fields

    coverage_penalty = missing_count * 1.0
    accuracy_penalty = 0.0

    final_score = base_score - coverage_penalty - accuracy_penalty
    final_score = max(0.0, min(100.0, final_score))

    coverage_rate = (total - missing_count) / total if total > 0 else 1.0
    accuracy_rate = (total - fact_conflict_count) / total if total > 0 else 1.0

    weighted_score = final_score * 0.60 + coverage_rate * 100 * 0.40

    return round(weighted_score, 1)


def calculate_llm_report_score(comparison: ComparisonResult) -> float:
    """
    LLM 分析报告评分：可读性好但可能有偏差

    评分规则（改进版）：
      基础分 100
      - 每个 FACT_CONFLICT 扣 10 分（原15）
      - 每个 LLM_HALLUCINATION 扣 12 分（原20）
      - 每个 LLM_ONLY（有效增量）加 3 分（上限+15，原10）
      - 字段覆盖丰富度加成（提取字段越多分越高）
      可读性权重 25%，准确性权重 45%，完整性权重 30%
    """
    base_score = 100.0
    stats = comparison.summary_stats()

    fact_conflict_count = stats.get("fact_conflict", {}).get("count", 0)
    hallucination_count = stats.get("llm_hallucination", {}).get("count", 0)
    llm_only_count = stats.get("llm_only", {}).get("count", 0)
    expression_diff_count = stats.get("expression_diff", {}).get("count", 0)
    total = max(comparison.total_fields, 1)

    conflict_penalty = fact_conflict_count * 10.0
    hallucination_penalty = hallucination_count * 12.0
    incremental_bonus = min(llm_only_count * 3.0, 15.0)
    richness_bonus = min(total * 1.5, 20.0) if total >= 5 else total * 2.0

    readability_bonus = 12.0 if expression_diff_count <= total * 0.20 else 5.0

    raw_score = (base_score
                 - conflict_penalty
                 - hallucination_penalty
                 + incremental_bonus
                 + readability_bonus
                 + richness_bonus)

    effective_total = max(fact_conflict_count + hallucination_count + expression_diff_count + llm_only_count, 1)
    accuracy_rate = max(0, 1.0 - fact_conflict_count / effective_total)
    completeness_rate = min(1.0, comparison.total_fields / max(effective_total, 5))

    weighted_score = (raw_score * 0.40
                     + accuracy_rate * 100 * 0.35
                     + completeness_rate * 100 * 0.25)

    return round(max(30.0, min(100.0, weighted_score)), 1)


# ════════════════════════════════════════════════════════════
# 对比报告生成器
# ════════════════════════════════════════════════════════════

def generate_comparison_report(comparison: ComparisonResult) -> str:
    """生成符合 R3.3 规范的对比质量报告（Markdown格式）"""
    stats = comparison.summary_stats()
    total = comparison.total_fields

    def _stat(key: str, sub: str = "count", default=0):
        return stats.get(key, {}).get(sub, default)

    exact_cnt = _stat("exact_match")
    exact_pct = _stat("exact_match", "percent")
    expr_cnt = _stat("expression_diff")
    expr_pct = _stat("expression_diff", "percent")
    conflict_cnt = _stat("fact_conflict")
    conflict_pct = _stat("fact_conflict", "percent")
    hallu_cnt = _stat("llm_hallucination")
    hallu_pct = _stat("llm_hallucination", "percent")

    mapping_score = calculate_mapping_report_score(comparison)
    llm_score = calculate_llm_report_score(comparison)

    lines = [
        f"# 报告质量对比 - {comparison.drug_name}",
        "",
        f"> **生成时间**: {comparison.generated_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "---",
        "",
        "## 差异摘要",
        "",
        "| 指标 | 数值 |",
        "|------|------|",
        f"| 总比对字段数 | {total} |",
        f"| 完全一致 | {exact_cnt} ({exact_pct}%) {DiffType.EXACT_MATCH.emoji} |",
        f"| 表述差异（可接受） | {expr_cnt} ({expr_pct}%) {DiffType.EXPRESSION_DIFF.emoji} |",
        f"| 事实冲突（需核实） | {conflict_cnt} ({conflict_pct}%) {DiffType.FACT_CONFLICT.emoji} |",
        f"| 仅LLM独有（可能幻觉） | {hallu_cnt} ({hallu_pct}%) {DiffType.LLM_HALLUCINATION.emoji} |",
        "",
        "---",
        "",
        "## 关键差异详情",
        "",
        "| 字段 | 映射报告 | LLM报告 | 差异类型 | 建议 |",
        "|------|---------|--------|---------|------|",
    ]

    significant_comparisons = [
        c for c in comparison.comparisons
        if c.diff_type not in (DiffType.EXACT_MATCH,)
    ]

    if significant_comparisons:
        for c in significant_comparisons[:30]:
            map_disp = ReportComparator._truncate(c.mapping_value, 40)
            llm_disp = ReportComparator._truncate(c.llm_value, 40)
            type_display = f"{c.diff_type.emoji} {c.diff_type.label}"
            lines.append(
                f"| `{c.field_name}` | {map_disp} | {llm_disp} | {type_display} | {c.suggestion[:50]}... |"
            )
    else:
        lines.append("| *(无可记录的差异)* | — | — | — | — |")

    lines.extend([
        "",
        "---",
        "",
        "## 质量评分",
        "",
        f"- **字段映射报告**: {mapping_score}/100 （忠实度高，覆盖率好）",
        f"- **LLM 分析报告**: {llm_score}/100 （可读性好{'，存在偏差' if conflict_cnt > 0 or hallu_cnt > 0 else ''}）",
        "",
        "### 推荐用途建议",
        "",
    ])

    if conflict_cnt == 0 and hallu_cnt == 0:
        if exact_pct >= 80:
            lines.append("> ✅ 两份报告高度一致，均可放心使用。正式场合推荐交叉验证。")
        else:
            lines.append(f"> ~ 两份报告基本一致（{exact_pct}%），少量表述差异可接受。快速阅读用LLM报告，正式场合用映射报告。")
    elif conflict_cnt > 0:
        lines.append(
            f"> ❌ 存在 **{conflict_cnt} 处** 事实冲突，**强烈建议**以字段映射报告（官方数据源）为准，"
            f"LLM报告仅作快速参考。"
        )
    elif hallu_cnt > 0:
        lines.append(
            f"> ⚠️ LLM报告存在 **{hallu_cnt} 处** 可能的幻觉内容，使用时需人工核实这些字段。"
        )

    lines.extend([
        "",
        "---",
        "",
        "*本报告由 PharmaIntel ReportComparator 自动生成 (R3.3)*",
    ])

    return "\n".join(lines)


# ════════════════════════════════════════════════════════════
# 批量对比与保存功能
# ════════════════════════════════════════════════════════════

def compare_and_save(
    drug_name: str,
    mapping_report_path: str,
    llm_report_path: str,
    output_dir: str,
) -> Path:
    """
    对单个药品执行双报告对比并保存结果

    Args:
        drug_name: 药品名称
        mapping_report_path: 字段映射报告文件路径
        llm_report_path: LLM分析报告文件路径
        output_dir: 输出目录

    Returns:
        生成的对比报告文件路径
    """
    mapping_path = Path(mapping_report_path)
    llm_path = Path(llm_report_path)
    out_dir = Path(output_dir)

    if not mapping_path.exists():
        raise FileNotFoundError(f"字段映射报告不存在: {mapping_path}")
    if not llm_path.exists():
        raise FileNotFoundError(f"LLM报告不存在: {llm_path}")

    mapping_md = mapping_path.read_text(encoding="utf-8")
    llm_md = llm_path.read_text(encoding="utf-8")

    comparator = ReportComparator()
    comparison = comparator.compare(mapping_md, llm_md, drug_name=drug_name)

    report_md = generate_comparison_report(comparison)

    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = drug_name.replace(" ", "_").replace("/", "-")
    filename = f"comparison_{safe_name}_{timestamp}.md"
    filepath = out_dir / filename

    filepath.write_text(report_md, encoding="utf-8")
    print(f"✅ 对比报告已保存: {filepath}")

    return filepath


def batch_compare_drugs(
    drug_configs: list[dict],
    output_base_dir: str,
) -> list[Path]:
    """
    对多药品批量执行双报告对比

    Args:
        drug_configs: 药品配置列表，每项包含:
            - drug_name: 药品名称
            - mapping_report: 字段映射报告路径
            - llm_report: LLM报告路径
        output_base_dir: 输出根目录

    Returns:
        所有生成的对比报告文件路径列表
    """
    results: list[Path] = []

    for config in drug_configs:
        drug_name = config["drug_name"]
        mapping_path = config["mapping_report"]
        llm_path = config["llm_report"]

        try:
            filepath = compare_and_save(
                drug_name=drug_name,
                mapping_report_path=mapping_path,
                llm_report_path=llm_path,
                output_dir=output_base_dir,
            )
            results.append(filepath)
        except FileNotFoundError as e:
            print(f"⚠️ 跳过 {drug_name}: {e}")
        except Exception as e:
            print(f"❌ {drug_name} 对比失败: {e}")

    print(f"\n📊 批量对比完成: {len(results)}/{len(drug_configs)} 个药品成功生成报告")
    return results
