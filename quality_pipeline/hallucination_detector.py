"""
LLM 幻觉检测模块
用于检测和标记 LLM 生成报告中的潜在幻觉内容

功能：
1. 声明提取 - 从 Markdown 报告中提取关键声明（三元组）
2. 事实核查 - 与原始数据源进行比对验证
3. 数值范围验证 - 基于领域知识库验证数值合理性
4. 置信度标注 - 为每段内容标注置信度分数
5. 幻觉检测报告生成 - 输出结构化的检测报告

幻觉类型分类：
- FACTUAL: 事实性幻觉（编造不存在的数据）
- NUMERICAL: 数值性幻觉（错误的数值或单位）
- ASSOCIATIVE: 关联性幻觉（错误的数据关联）
- STRUCTURAL: 结构性幻觉（违反预设格式）
"""

import re
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
from enum import Enum
from abc import ABC, abstractmethod

from logging_config import get_logger
from .pipeline import BaseChecker, CheckResult, DrugResult

logger = get_logger(__name__)


# ════════════════════════════════════════════════════════════
# 枚举和数据结构定义
# ════════════════════════════════════════════════════════════

class HallucinationType(Enum):
    """幻觉类型分类"""
    FACTUAL = "factual"           # 事实性幻觉（编造不存在的数据）
    NUMERICAL = "numerical"       # 数值性幻觉（错误的数值或单位）
    ASSOCIATIVE = "associative"   # 关联性幻觉（错误的数据关联）
    STRUCTURAL = "structural"     # 结构性幻觉（违反预设格式）


class ConfidenceLevel(Enum):
    """置信度等级"""
    HIGH = "high"       # 高置信度 (>0.8) - 有来源支持
    MEDIUM = "medium"   # 中置信度 (0.5-0.8) - 无法验证
    LOW = "low"         # 低置信度 (<0.5) - 与已知事实冲突


@dataclass
class Statement:
    """声明数据类（三元组）"""
    subject: str              # 主语
    predicate: str            # 谓语
    object_value: str         # 客体/值
    statement_type: str       # 声明类型 (numerical/textual)
    source_text: str          # 原始文本片段
    line_number: int = 0      # 行号
    context: str = ""         # 上下文（前后文）
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FactCheckResult:
    """事实核查结果"""
    statement: Statement
    is_supported: bool        # 是否有来源支持
    is_conflicting: bool      # 是否与已知事实冲突
    confidence_score: float   # 置信度分数 (0-1)
    matched_sources: List[str]  # 匹配的数据源
    conflicting_facts: List[Dict[str, str]]  # 冲突的事实详情
    check_method: str         # 核查方法 (exact_match/fuzzy_match/range_check/domain_knowledge)
    details: str              # 详细说明


@dataclass
class HallucinationDetection:
    """幻觉检测结果"""
    hallucination_type: HallucinationType
    severity: str             # severity level: critical/major/minor/info
    description: str          # 描述
    statement: Statement
    suggestion: str           # 修复建议
    confidence: float         # 检测置信度 (0-1)


@dataclass
class SectionConfidence:
    """章节置信度标注"""
    section_title: str
    section_content: str
    confidence_score: float
    confidence_level: ConfidenceLevel
    supported_statements: int
    unverifiable_statements: int
    conflicting_statements: int
    issues: List[HallucinationDetection]


@dataclass
class HallucinationReport:
    """完整的幻觉检测报告"""
    drug_name: str
    report_timestamp: str
    total_statements_extracted: int
    total_hallucinations_detected: int
    fact_check_results: List[FactCheckResult]
    section_confidences: List[SectionConfidence]
    hallucinations_by_type: Dict[HallucinationType, List[HallucinationDetection]]
    overall_confidence: float
    summary: str
    recommendations: List[str]


# ════════════════════════════════════════════════════════════
# 三药品已知事实基线
# ════════════════════════════════════════════════════════════

KNOWN_FACTS_BASELINE = {
    "达格列净": {
        "t1/2": "约12.9小时",
        "metabolism": "主要经UGT1A9糖苷酸化，少量CYP",
        "bioavailability": "78%",
        "protein_binding": "约91%",
        "indications": ["2型糖尿病", "心力衰竭", "慢性肾脏病"],
        "dosage_form": "片剂",
        "molecular_weight": "408.87 g/mol",
        "cmax_approx": "可变（取决于剂量）",
        "key_metabolite": "达格列净-3-O-葡萄糖醛酸苷",
    },
    "西格列汀二甲双胍": {
        "components": ["sitagliptin", "metformin"],
        "dosage_form": "缓释片/Extended Release",
        "sitagliptin_t1/2": "约12小时",
        "metformin_t1/2": "约5小时（肾功能正常）",
        "bioavailability_sitagliptin": "约87%",
        "protein_binding_sitagliptin": "约38%",
        "metabolism_sitagliptin": "少量CYP3A4/CYP2C8代谢",
        "indications": ["2型糖尿病"],
        "combination": True,
    },
    "巴瑞替尼": {
        "indications": ["类风湿关节炎(RA)", "COVID-19(EUA)", "斑秃(Alopecia Areata)"],
        "t1/2": "约12小时",
        "bioavailability": "尚未完全确定（口服吸收良好）",
        "protein_binding": "约60%",
        "metabolism": "主要经CYP3A4代谢",
        "dosage_form": "片剂",
        "molecular_weight": "471.53 g/mol",
        "jakinib_class": True,
    },
}


# ════════════════════════════════════════════════════════════
# 数值范围验证配置
# ════════════════════════════════════════════════════════════

VALUE_RANGES = {
    "t1/2": {
        "min": 0.5,
        "max": 1000,
        "unit": "小时",
        "description": "末端消除半衰期",
    },
    "bioavailability": {
        "min": 0,
        "max": 100,
        "unit": "%",
        "description": "生物利用度/F(生物利用度)",
    },
    "molecular_weight": {
        "min": 50,
        "max": 5000,
        "unit": "g/mol",
        "description": "分子量",
    },
    "protein_binding": {
        "min": 0,
        "max": 100,
        "unit": "%",
        "description": "蛋白结合率",
    },
    "cmax": {
        "min": 0.01,
        "max": 100000,
        "unit": "ng/mL或μg/mL",
        "description": "峰浓度",
    },
    "auc": {
        "min": 0.1,
        "max": 100000,
        "unit": "ng·h/mL或μg·h/mL",
        "description": "药时曲线下面积",
    },
    "tmax": {
        "min": 0.1,
        "max": 48,
        "unit": "小时",
        "description": "达峰时间",
    },
}

TOLERANCE_PERCENT = 50  # 超出 ±50% 合理范围的标记为异常


# ════════════════════════════════════════════════════════════
# 核心组件：StatementExtractor - 声明提取器
# ════════════════════════════════════════════════════════════

class StatementExtractor:
    """
    从 LLM 报告 Markdown 文本中提取关键声明
    
    功能：
    - 使用正则表达式和 NLP 规则提取数值型声明
    - 提取三元组格式的声明：(主语, 谓语, 客体)
    - 支持多种 PK 参数和临床数据的识别
    """

    def __init__(self):
        self.pk_param_patterns = self._build_pk_patterns()
        self.numerical_patterns = self._build_numerical_patterns()
        self.textual_patterns = self._build_textual_patterns()

    def _build_pk_patterns(self) -> Dict[str, re.Pattern]:
        """构建 PK 参数匹配模式"""
        patterns = {}
        
        # t1/2 模式 - 支持中文前缀（约、~、大约等）
        patterns["t1/2"] = re.compile(
            r'(?:t1/2|t½|半衰期|消除半衰期)[约~ approximately]*[\s:：]*(\d+\.?\d*)\s*(小时|h|hr|分钟|min)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # Cmax 模式
        patterns["cmax"] = re.compile(
            r'(?:Cmax|峰浓度|最大浓度)[^\d]*(\d+\.?\d*)\s*(ng/mL|μg/mL|mg/L)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # AUC 模式
        patterns["auc"] = re.compile(
            r'(?:AUC|药时曲线下面积|曲线下面积)[^\d]*(\d+\.?\d*)\s*(ng·?h/mL|μg·?h/mL)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # tmax 模式
        patterns["tmax"] = re.compile(
            r'(?:tmax|达峰时间|Tmax)[^\d]*(\d+\.?\d*)\s*(小时|h|hr)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # 生物利用度模式
        patterns["bioavailability"] = re.compile(
            r'(?:生物利用度|F\s*[（(]?bioavailability[）)]?|口服生物利用度)[^\d]*(\d+\.?\d*)\s*(%)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # 蛋白结合率模式
        patterns["protein_binding"] = re.compile(
            r'(?:蛋白结合率|血浆蛋白结合|蛋白质结合)[^\d]*(\d+\.?\d*)\s*(%)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        # 分子量模式
        patterns["molecular_weight"] = re.compile(
            r'(?:分子量|相对分子质量|MW|molecular\s*weight)[^\d]*(\d+\.?\d*)\s*(g/mol|Da)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        return patterns

    def _build_numerical_patterns(self) -> List[re.Pattern]:
        """构建通用数值声明模式"""
        return [
            # 剂量相关
            re.compile(r'(?:剂量|dosage)[^\d]*(\d+\.?\d*)\s*(mg|g|μg|mL)?', re.IGNORECASE),
            # 样本量相关
            re.compile(r'(?:样本量|受试者数|n\s*=)\s*(\d+)', re.IGNORECASE),
            # 百分比相关
            re.compile(r'(\d+\.?\d*)\s*%\s*(?:的患者|的受试者|有效率|缓解率)', re.IGNORECASE),
        ]

    def _build_textual_patterns(self) -> List[Tuple[re.Pattern, str]]:
        """构建文本声明模式（返回 pattern, type 元组）"""
        return [
            (re.compile(r'(适应症|Indications?)[:：]\s*(.+?)(?:\n|$)', re.IGNORECASE | re.DOTALL), "indication"),
            (re.compile(r'(禁忌症|Contraindications?)[:：]\s*(.+?)(?:\n|$)', re.IGNORECASE | re.DOTALL), "contraindication"),
            (re.compile(r'(代谢|Metabolism?)[:：]\s*(.+?)(?:\n|$)', re.IGNORECASE | re.DOTALL), "metabolism"),
            (re.compile(r'(给药途径|Route\s*of\s*Administration?)[:：]\s*(.+?)(?:\n|$)', re.IGNORECASE | re.DOTALL), "route"),
            (re.compile(r'(剂型|Dosage\s*Form?)[:：]\s*(.+?)(?:\n|$)', re.IGNORECASE | re.DOTALL), "dosage_form"),
        ]

    def extract(self, markdown_text: str, drug_name: str = "") -> List[Statement]:
        """
        从 Markdown 文本中提取所有声明
        
        Args:
            markdown_text: Markdown 格式的报告文本
            drug_name: 药品名称（可选，用于上下文）

        Returns:
            List[Statement]: 提取的声明列表
        """
        statements = []
        lines = markdown_text.split('\n')
        
        # 1. 提取数值型声明（PK参数等）
        for param_name, pattern in self.pk_param_patterns.items():
            for match in pattern.finditer(markdown_text):
                value = match.group(1) if match.groups() else ""
                unit = match.group(2) if match.groups() and len(match.groups()) > 1 and match.group(2) else ""

                # 计算行号
                start_pos = match.start()
                line_num = markdown_text[:start_pos].count('\n') + 1

                # 获取上下文
                context_start = max(0, start_pos - 100)
                context_end = min(len(markdown_text), match.end() + 100)
                context = markdown_text[context_start:context_end].strip()

                statement = Statement(
                    subject=drug_name or "该药品",
                    predicate=param_name,
                    object_value=f"{value}{unit}".strip(),
                    statement_type="numerical",
                    source_text=match.group(0).strip(),
                    line_number=line_num,
                    context=context,
                    metadata={
                        "param_name": param_name,
                        "numeric_value": value,
                        "unit": unit,
                    }
                )
                statements.append(statement)

        # 2. 提取通用数值声明
        for pattern in self.numerical_patterns:
            for match in pattern.finditer(markdown_text):
                value = match.group(1) if match.groups() else ""
                unit = match.group(2) if match.groups() and len(match.groups()) > 1 and match.group(2) else ""
                
                start_pos = match.start()
                line_num = markdown_text[:start_pos].count('\n') + 1
                
                statement = Statement(
                    subject=drug_name or "该药品",
                    predicate="general_numerical",
                    object_value=f"{value}{unit}".strip(),
                    statement_type="numerical",
                    source_text=match.group(0).strip(),
                    line_number=line_num,
                    metadata={
                        "numeric_value": value,
                        "unit": unit,
                    }
                )
                statements.append(statement)

        # 3. 提取文本声明
        for pattern, stmt_type in self.textual_patterns:
            for match in pattern.finditer(markdown_text):
                value = match.group(2).strip() if match.groups() and len(match.groups()) > 1 else ""
                
                start_pos = match.start()
                line_num = markdown_text[:start_pos].count('\n') + 1
                
                statement = Statement(
                    subject=drug_name or "该药品",
                    predicate=stmt_type,
                    object_value=value[:200],  # 截断过长文本
                    statement_type="textual",
                    source_text=match.group(0).strip()[:200],
                    line_number=line_num,
                    metadata={
                        "statement_category": stmt_type,
                    }
                )
                statements.append(statement)

        logger.info(
            f"声明提取完成",
            extra={
                "total_statements": len(statements),
                "numerical_count": sum(1 for s in statements if s.statement_type == "numerical"),
                "textual_count": sum(1 for s in statements if s.statement_type == "textual"),
            }
        )

        return statements


# ════════════════════════════════════════════════════════════
# 核心组件：FactChecker - 事实核查引擎
# ════════════════════════════════════════════════════════════

class FactChecker:
    """
    事实核查引擎
    
    功能：
    - 将提取的声明与 sources 文件中的原始数据逐条比对
    - 支持模糊匹配（容忍表述差异如 "12.9h" vs "~13 hours"）
    - 输出每条声明的验证结果
    """

    def __init__(self, known_facts: Optional[Dict] = None):
        """
        初始化事实核查引擎
        
        Args:
            known_facts: 已知事实基线字典（可选，默认使用 KNOWN_FACTS_BASELINE）
        """
        self.known_facts = known_facts or KNOWN_FACTS_BASELINE
        self.fuzzy_match_threshold = 0.8  # 模糊匹配阈值

    def check_statement(
        self,
        statement: Statement,
        raw_data: Dict[str, Any],
        drug_name: str
    ) -> FactCheckResult:
        """
        对单条声明进行事实核查
        
        Args:
            statement: 待核查的声明
            raw_data: 原始数据字典（来自各数据源）
            drug_name: 药品名称

        Returns:
            FactCheckResult: 核查结果
        """
        matched_sources = []
        conflicting_facts = []
        is_supported = False
        is_conflicting = False
        confidence_score = 0.5  # 默认中等置信度（无法验证）
        check_method = "domain_knowledge"
        details = ""

        # 1. 尝试从原始数据中查找匹配
        source_match_result = self._check_against_raw_data(statement, raw_data, drug_name)
        if source_match_result:
            matched_sources.extend(source_match_result.get("matched_sources", []))
            if source_match_result.get("is_exact_match"):
                is_supported = True
                confidence_score = 0.95
                check_method = "exact_match"
                details = f"在 {', '.join(matched_sources)} 中找到精确匹配"
            elif source_match_result.get("is_fuzzy_match"):
                is_supported = True
                confidence_score = 0.85
                check_method = "fuzzy_match"
                details = f"在 {', '.join(matched_sources)} 中找到模糊匹配"

        # 2. 尝试与已知事实基线比对
        baseline_match = self._check_against_baseline(statement, drug_name)
        if baseline_match:
            if baseline_match.get("matches"):
                is_supported = True
                confidence_score = max(confidence_score, 0.90)
                matched_sources.append("known_facts_baseline")
                if check_method != "exact_match":
                    check_method = "baseline_match"
                details = details or "与已知事实基线一致"
            elif baseline_match.get("conflicts"):
                is_conflicting = True
                confidence_score = 0.25
                conflicting_facts.append({
                    "type": "baseline_conflict",
                    "detail": baseline_match["conflict_detail"],
                })
                details = f"与已知事实基线冲突: {baseline_match['conflict_detail']}"

        # 3. 对于数值型声明，进行范围检查
        if statement.statement_type == "numerical" and not is_conflicting:
            range_check = self._check_value_range(statement)
            if range_check:
                if not range_check.get("within_range"):
                    is_conflicting = True
                    confidence_score = min(confidence_score, 0.35)
                    conflicting_facts.append({
                        "type": "range_violation",
                        "expected_range": range_check.get("range"),
                        "actual_value": statement.object_value,
                    })
                    details = (details + "; " if details else "") + f"数值超出合理范围: {range_check['range']}"

        return FactCheckResult(
            statement=statement,
            is_supported=is_supported,
            is_conflicting=is_conflicting,
            confidence_score=confidence_score,
            matched_sources=matched_sources,
            conflicting_facts=conflicting_facts,
            check_method=check_method,
            details=details,
        )

    def _check_against_raw_data(
        self,
        statement: Statement,
        raw_data: Dict[str, Any],
        drug_name: str
    ) -> Optional[Dict]:
        """与原始数据进行比对"""
        if statement.predicate == "general_numerical" or statement.predicate.startswith("general_"):
            return None

        param_key = statement.predicate
        statement_value = statement.object_value.lower().strip()
        numeric_part = self._extract_numeric(statement_value)

        # 检查 FDA 数据
        fda_data = raw_data.get("FDA(openFDA)", {}) or raw_data.get("fda_drugs", {})
        if isinstance(fda_data, dict):
            pk_parsed = fda_data.get("pk_parsed", {})
            if isinstance(pk_parsed, dict):
                fda_value = pk_parsed.get(param_key)
                if fda_value and self._values_match(statement_value, str(fda_value).lower(), numeric_part):
                    return {
                        "is_exact_match": True,
                        "is_fuzzy_match": False,
                        "matched_sources": ["FDA Label"],
                    }

        # 检查 EMA 数据
        ema_data = raw_data.get("ema", {})
        if isinstance(ema_data, dict):
            products = ema_data.get("products", [])
            if isinstance(products, list):
                for product in products[:3]:
                    pk = product.get("pk_parsed", {})
                    if isinstance(pk, dict):
                        ema_value = pk.get(param_key)
                        if ema_value and self._values_match(statement_value, str(ema_value).lower(), numeric_part):
                            return {
                                "is_exact_match": True,
                                "is_fuzzy_match": False,
                                "matched_sources": [f"EMA SmPC ({product.get('product_name', 'unknown')})"],
                            }

        # 检查 PMDA 数据
        pmda_data = raw_data.get("pmda", {})
        if isinstance(pmda_data, dict):
            pass  # TODO: 实现 PMDA 数据核查逻辑

        return None

    def _check_against_baseline(self, statement: Statement, drug_name: str) -> Optional[Dict]:
        """与已知事实基线比对"""
        # 尝试匹配药品名称（模糊匹配）
        matched_drug = None
        for known_drug in self.known_facts.keys():
            if self._drug_names_match(drug_name, known_drug):
                matched_drug = known_drug
                break

        if not matched_drug:
            return None

        drug_facts = self.known_facts[matched_drug]
        param_key = statement.predicate
        statement_value = statement.object_value.strip()

        # 查找对应的基线值
        baseline_value = None
        for key, value in drug_facts.items():
            normalized_key = key.lower().replace("_", "").replace("-", "")
            normalized_param = param_key.lower().replace("_", "").replace("-", "")
            
            if normalized_key == normalized_param or normalized_key in normalized_param or normalized_param in normalized_key:
                baseline_value = str(value)
                break

        if baseline_value:
            numeric_statement = self._extract_numeric(statement_value)
            numeric_baseline = self._extract_numeric(baseline_value)
            
            if numeric_statement is not None and numeric_baseline is not None:
                # 数值比较
                diff_pct = abs(numeric_statement - numeric_baseline) / max(numeric_baseline, 0.001) * 100
                if diff_pct < 20:  # 允许 20% 的误差
                    return {"matches": True, "conflicts": False}
                elif diff_pct > 50:
                    return {
                        "matches": False,
                        "conflicts": True,
                        "conflict_detail": f"基线值={baseline_value}, 报告值={statement_value}, 差异={diff_pct:.1f}%",
                    }
            else:
                # 文本比较（简单包含检查）
                if baseline_value.lower() in statement_value.lower() or statement_value.lower() in baseline_value.lower():
                    return {"matches": True, "conflicts": False}

        return None

    def _values_match(self, reported: str, source: str, numeric_val: Optional[float] = None) -> bool:
        """判断两个值是否匹配（支持精确和模糊匹配）"""
        if reported == source:
            return True

        # 提取数值进行比较
        source_numeric = self._extract_numeric(source)
        if numeric_val is not None and source_numeric is not None:
            diff_pct = abs(numeric_val - source_numeric) / max(source_numeric, 0.001) * 100
            return diff_pct < 30  # 允许 30% 的差异

        # 模糊文本匹配
        if source in reported or reported in source:
            return True

        # 处理常见表述差异
        normalized_reported = reported.replace("~", "").replace("约", "").replace("approximately", "").strip()
        normalized_source = source.replace("~", "").replace("约", "").replace("approximately", "").strip()
        if normalized_reported == normalized_source:
            return True

        return False

    def _extract_numeric(self, text: str) -> Optional[float]:
        """从文本中提取数值"""
        if not text:
            return None
        match = re.search(r'(\d+\.?\d*)', text.replace(",", ""))
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None

    def _drug_names_match(self, name1: str, name2: str) -> bool:
        """判断两个药品名称是否匹配（模糊匹配）"""
        n1 = name1.lower().replace(" ", "").replace("-", "")
        n2 = name2.lower().replace(" ", "").replace("-", "")
        
        if n1 == n2:
            return True
        
        # 简单的包含关系检查
        if n1 in n2 or n2 in n1:
            return True

        return False

    def _check_value_range(self, statement: Statement) -> Optional[Dict]:
        """检查数值是否在合理范围内"""
        param_key = statement.predicate
        range_info = VALUE_RANGES.get(param_key)
        
        if not range_info:
            return None

        numeric_val = self._extract_numeric(statement.object_value)
        if numeric_val is None:
            return None

        min_val = range_info["min"]
        max_val = range_info["max"]

        # 计算允许的范围（考虑容差）
        tolerance_min = min_val * (1 - TOLERANCE_PERCENT / 100)
        tolerance_max = max_val * (1 + TOLERANCE_PERCENT / 100)

        within_range = tolerance_min <= numeric_val <= tolerance_max

        return {
            "within_range": within_range,
            "range": f"{range_info['min']}-{range_info['max']} {range_info['unit']}",
            "actual_value": numeric_val,
            "parameter": param_key,
        }


# ════════════════════════════════════════════════════════════
# 核心组件：ValueRangeValidator - 数值范围验证器
# ════════════════════════════════════════════════════════════

class ValueRangeValidator:
    """
    数值范围验证器
    
    功能：
    - 基于领域知识库验证数值合理性
    - 预定义各 PK 参数的合理范围
    - 超出 ±50% 合理范围的标记为异常
    """

    def __init__(self, custom_ranges: Optional[Dict] = None):
        """
        初始化数值范围验证器
        
        Args:
            custom_ranges: 自定义范围配置（可选，默认使用 VALUE_RANGES）
        """
        self.ranges = custom_ranges or VALUE_RANGES
        self.tolerance_percent = TOLERANCE_PERCENT

    def validate(self, statement: Statement) -> Optional[HallucinationDetection]:
        """
        验证声明的数值是否在合理范围内
        
        Args:
            statement: 待验证的声明

        Returns:
            Optional[HallucinationDetection]: 如果检测到异常则返回检测结果
        """
        if statement.statement_type != "numerical":
            return None

        param_key = statement.predicate
        range_info = self.ranges.get(param_key)

        if not range_info:
            return None

        numeric_val = self._extract_numeric(statement.object_value)
        if numeric_val is None:
            return None

        min_val = range_info["min"]
        max_val = range_info["max"]
        unit = range_info["unit"]
        description = range_info["description"]

        # 计算容差范围
        tolerance_min = min_val * (1 - self.tolerance_percent / 100)
        tolerance_max = max_val * (1 + self.tolerance_percent / 100)

        if tolerance_min <= numeric_val <= tolerance_max:
            return None  # 在正常范围内

        # 检测到异常
        if numeric_val < min_val:
            severity = "major" if numeric_val < min_val * 0.5 else "minor"
            description_detail = f"值 {numeric_val}{unit} 低于正常下限 {min_val}{unit}"
        else:
            severity = "critical" if numeric_val > max_val * 1.5 else "major"
            description_detail = f"值 {numeric_val}{unit} 超过正常上限 {max_val}{unit}"

        return HallucinationDetection(
            hallucination_type=HallucinationType.NUMERICAL,
            severity=severity,
            description=f"[{description}] {description_detail}",
            statement=statement,
            suggestion=f"建议核实 {param_key} 的实际值，参考范围: {min_val}-{max_val} {unit}",
            confidence=0.85,
        )

    def _extract_numeric(self, text: str) -> Optional[float]:
        """从文本中提取数值"""
        if not text:
            return None
        match = re.search(r'(\d+\.?\d*)', text.replace(",", ""))
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None


# ════════════════════════════════════════════════════════════
# 核心组件：ConfidenceAnnotator - 置信度标注算法
# ════════════════════════════════════════════════════════════

class ConfidenceAnnotator:
    """
    置信度标注算法
    
    规则：
    - 有来源支持的 = 高置信度 (>0.8)
    - 无法验证的 = 中置信度 (0.5-0.8)
    - 与已知事实冲突的 = 低置信度 (<0.5)
    """

    @staticmethod
    def annotate_section(
        section_title: str,
        section_content: str,
        fact_check_results: List[FactCheckResult],
    ) -> SectionConfidence:
        """
        为章节标注置信度
        
        Args:
            section_title: 章节标题
            section_content: 章节内容
            fact_check_results: 该章节的事实核查结果列表

        Returns:
            SectionConfidence: 章节置信度标注
        """
        if not fact_check_results:
            # 如果没有核查结果，给予中等置信度
            return SectionConfidence(
                section_title=section_title,
                section_content=section_content[:500],
                confidence_score=0.6,
                confidence_level=ConfidenceLevel.MEDIUM,
                supported_statements=0,
                unverifiable_statements=1,
                conflicting_statements=0,
                issues=[],
            )

        # 统计各类声明数量
        supported = sum(1 for r in fact_check_results if r.is_supported and not r.is_conflicting)
        conflicting = sum(1 for r in fact_check_results if r.is_conflicting)
        unverifiable = len(fact_check_results) - supported - conflicting

        # 收集问题
        issues = []
        for result in fact_check_results:
            if result.is_conflicting:
                for conflict in result.conflicting_facts:
                    detection = HallucinationDetection(
                        hallucination_type=HallucinationType.FACTUAL if "baseline" in result.check_method else HallucinationType.NUMERICAL,
                        severity="major" if result.confidence_score < 0.3 else "minor",
                        description=f"声明与已知事实冲突: {result.statement.source_text}",
                        statement=result.statement,
                        suggestion=result.details,
                        confidence=1 - result.confidence_score,
                    )
                    issues.append(detection)

        # 计算平均置信度
        if fact_check_results:
            avg_confidence = sum(r.confidence_score for r in fact_check_results) / len(fact_check_results)
        else:
            avg_confidence = 0.6

        # 确定置信度等级
        if avg_confidence > 0.8:
            level = ConfidenceLevel.HIGH
        elif avg_confidence >= 0.5:
            level = ConfidenceLevel.MEDIUM
        else:
            level = ConfidenceLevel.LOW

        return SectionConfidence(
            section_title=section_title,
            section_content=section_content[:500],
            confidence_score=round(avg_confidence, 3),
            confidence_level=level,
            supported_statements=supported,
            unverifiable_statements=unverifiable,
            conflicting_statements=conflicting,
            issues=issues,
        )


# ════════════════════════════════════════════════════════════
# 主类：HallucinationDetector - 幻觉检测器
# ════════════════════════════════════════════════════════════

class HallucinationDetector(BaseChecker):
    """
    LLM 幻觉检测器（继承自 BaseChecker 以融入质量控制流水线）
    
    功能：
    1. 从报告中提取关键声明
    2. 进行事实核查
    3. 验证数值范围
    4. 标注置信度
    5. 生成幻觉检测报告
    """

    def __init__(self, config=None):
        super().__init__(config)
        self.statement_extractor = StatementExtractor()
        self.fact_checker = FactChecker()
        self.range_validator = ValueRangeValidator()
        self.confidence_annotator = ConfidenceAnnotator()

    def check(self, drug_result) -> 'CheckResult':
        """
        执行幻觉检测（实现 BaseChecker 接口）
        
        Args:
            drug_result: DrugResult 对象
            
        Returns:
            CheckResult: 检查结果
        """
        detection_report = self.detect(
            drug_name=drug_result.drug_name,
            markdown_content=drug_result.markdown_content,
            raw_data=drug_result.raw_data,
        )

        # 转换为 CheckResult 格式
        total_issues = sum(len(detections) for detections in detection_report.hallucinations_by_type.values())
        
        if detection_report.overall_confidence < 0.5:
            status = "failed"
            message = f"检测到严重的幻觉问题 (整体置信度: {detection_report.overall_confidence:.2f})"
        elif total_issues > 0:
            status = "warning"
            message = f"检测到 {total_issues} 个潜在的幻觉问题"
        else:
            status = "passed"
            message = f"未检测到明显幻觉 (置信度: {detection_report.overall_confidence:.2f})"

        return self._create_result(
            status=status,
            message=message,
            details={
                "hallucination_report": detection_report.to_dict() if hasattr(detection_report, 'to_dict') else {},
                "total_hallucinations": total_issues,
                "overall_confidence": detection_report.overall_confidence,
            }
        )

    def detect(
        self,
        drug_name: str,
        markdown_content: str,
        raw_data: Optional[Dict[str, Any]] = None,
    ) -> HallucinationReport:
        """
        执行完整的幻觉检测流程
        
        Args:
            drug_name: 药品名称
            markdown_content: LLM 生成的 Markdown 报告内容
            raw_data: 原始数据字典（可选）

        Returns:
            HallucinationReport: 完整的幻觉检测报告
        """
        logger.info(
            f"开始执行幻觉检测",
            extra={"drug_name": drug_name, "content_length": len(markdown_content)}
        )

        # 1. 提取声明
        statements = self.statement_extractor.extract(markdown_content, drug_name)
        logger.info(f"提取到 {len(statements)} 条声明")

        # 2. 事实核查
        fact_check_results = []
        for statement in statements:
            result = self.fact_checker.check_statement(
                statement=statement,
                raw_data=raw_data or {},
                drug_name=drug_name,
            )
            fact_check_results.append(result)

        # 3. 数值范围验证
        all_detections = {ht: [] for ht in HallucinationType}
        
        for statement in statements:
            range_detection = self.range_validator.validate(statement)
            if range_detection:
                all_detections[range_detection.hallucination_type].append(range_detection)

        # 4. 从事实核查结果中收集冲突
        for result in fact_check_results:
            if result.is_conflicting:
                h_type = HallucinationType.FACTUAL
                if result.check_method in ["range_check"]:
                    h_type = HallucinationType.NUMERICAL
                
                detection = HallucinationDetection(
                    hallucination_type=h_type,
                    severity="major" if result.confidence_score < 0.3 else "minor",
                    description=f"事实核查失败: {result.details}",
                    statement=result.statement,
                    suggestion=self._generate_suggestion(result),
                    confidence=1 - result.confidence_score,
                )
                all_detections[h_type].append(detection)

        # 5. 按章节分组并标注置信度
        sections = self._split_into_sections(markdown_content)
        section_confidences = []
        
        for section_title, section_content in sections.items():
            # 找出属于该章节的核查结果
            section_fact_checks = [
                r for r in fact_check_results
                if self._statement_in_section(r.statement, section_content)
            ]
            
            section_conf = self.confidence_annotator.annotate_section(
                section_title=section_title,
                section_content=section_content,
                fact_check_results=section_fact_checks,
            )
            section_confidences.append(section_conf)

        # 6. 计算整体置信度
        if section_confidences:
            overall_confidence = sum(sc.confidence_score for sc in section_confidences) / len(section_confidences)
        else:
            overall_confidence = 0.6

        # 7. 生成建议
        recommendations = self._generate_recommendations(all_detections, overall_confidence)

        # 8. 统计总幻觉数
        total_hallucinations = sum(len(detections) for detections in all_detections.values())

        # 9. 生成摘要
        summary = self._generate_summary(drug_name, total_hallucinations, overall_confidence, all_detections)

        # 创建完整报告
        report = HallucinationReport(
            drug_name=drug_name,
            report_timestamp=datetime.now().isoformat(),
            total_statements_extracted=len(statements),
            total_hallucinations_detected=total_hallucinations,
            fact_check_results=fact_check_results,
            section_confidences=section_confidences,
            hallucinations_by_type=all_detections,
            overall_confidence=round(overall_confidence, 3),
            summary=summary,
            recommendations=recommendations,
        )

        logger.info(
            f"幻觉检测完成",
            extra={
                "drug_name": drug_name,
                "total_statements": len(statements),
                "total_hallucinations": total_hallucinations,
                "overall_confidence": overall_confidence,
            }
        )

        return report

    def generate_markdown_report(self, report: HallucinationReport) -> str:
        """
        生成 Markdown 格式的幻觉检测报告
        
        Args:
            report: HallucinationReport 对象

        Returns:
            str: Markdown 格式的报告
        """
        lines = []
        lines.append("# LLM 幻觉检测报告")
        lines.append("")
        lines.append(f"**药品名称**: {report.drug_name}")
        lines.append(f"**检测时间**: {report.report_timestamp}")
        lines.append(f"**整体置信度**: {self._format_confidence(report.overall_confidence)}")
        lines.append(f"**提取声明总数**: {report.total_statements_extracted}")
        lines.append(f"**检测到的潜在幻觉数**: {report.total_hallucinations_detected}")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 摘要
        lines.append("## 📋 检测摘要")
        lines.append("")
        lines.append(report.summary)
        lines.append("")

        # 按类型统计幻觉
        lines.append("## 🔍 幻觉类型分布")
        lines.append("")
        lines.append("| 幻觉类型 | 数量 | 严重程度分布 |")
        lines.append("|---------|------|-------------|")
        
        for h_type in HallucinationType:
            detections = report.hallucinations_by_type.get(h_type, [])
            count = len(detections)
            if count > 0:
                severity_counts = {}
                for d in detections:
                    severity_counts[d.severity] = severity_counts.get(d.severity, 0) + 1
                severity_str = ", ".join(f"{k}:{v}" for k, v in severity_counts.items())
            else:
                severity_str = "—"
            type_name = {
                HallucinationType.FACTUAL: "📝 事实性幻觉",
                HallucinationType.NUMERICAL: "🔢 数值性幻觉",
                HallucinationType.ASSOCIATIVE: "🔗 关联性幻觉",
                HallucinationType.STRUCTURAL: "📐 结构性幻觉",
            }.get(h_type, h_type.value)
            lines.append(f"| {type_name} | {count} | {severity_str} |")
        lines.append("")

        # 章节置信度
        lines.append("## 📊 各章节置信度")
        lines.append("")
        lines.append("| 章节 | 置信度 | 等级 | 支持/无法核实/冲突 |")
        lines.append("|------|--------|------|---------------------|")
        
        for sc in report.section_confidences:
            conf_icon = self._get_confidence_icon(sc.confidence_level)
            lines.append(
                f"| {sc.section_title} | "
                f"{sc.confidence_score:.3f} ({conf_icon}) | "
                f"{sc.confidence_level.value.upper()} | "
                f"{sc.supported_statements}/{sc.unverifiable_statements}/{sc.conflicting_statements} |"
            )
        lines.append("")

        # 详细检测结果
        if report.total_hallucinations_detected > 0:
            lines.append("## ⚠️ 详细问题清单")
            lines.append("")
            
            issue_num = 1
            for h_type in HallucinationType:
                detections = report.hallucinations_by_type.get(h_type, [])
                for detection in detections:
                    severity_icon = {"critical": "🔴", "major": "🟠", "minor": "🟡", "info": "🔵"}.get(detection.severity, "⚪")
                    lines.append(f"### 问题 {issue_num}: [{severity_icon} {detection.severity.upper()}] {h_type.value}")
                    lines.append("")
                    lines.append(f"**描述**: {detection.description}")
                    lines.append("")
                    lines.append(f"**原文**: `{detection.statement.source_text}`")
                    lines.append(f"**位置**: 第 {detection.statement.line_number} 行")
                    lines.append("")
                    lines.append(f"**建议**: {detection.suggestion}")
                    lines.append(f"**检测置信度**: {detection.confidence:.2f}")
                    lines.append("")
                    lines.append("---")
                    lines.append("")
                    issue_num += 1

        # 改进建议
        lines.append("## 💡 改进建议")
        lines.append("")
        for i, rec in enumerate(report.recommendations, 1):
            lines.append(f"{i}. {rec}")
        lines.append("")

        # 免责声明
        lines.append("---")
        lines.append("")
        lines.append("> **免责声明**: 本报告由 PharmaIntel 幻觉检测模块自动生成。")
        lines.append("> 检测结果仅供参考，最终判定需结合人工审核。")
        lines.append("")
        lines.append(f"*生成时间: {report.report_timestamp}*")

        return "\n".join(lines)

    def _split_into_sections(self, markdown: str) -> Dict[str, str]:
        """将 Markdown 内容按章节分割"""
        sections = {}
        current_section = "概述"
        current_content = []
        
        for line in markdown.split('\n'):
            if line.startswith('## ') or line.startswith('# '):
                # 保存上一个章节
                if current_content:
                    sections[current_section] = '\n'.join(current_content)
                
                # 开始新章节
                current_section = line.lstrip('# ').strip()
                current_content = []
            else:
                current_content.append(line)
        
        # 保存最后一个章节
        if current_content:
            sections[current_section] = '\n'.join(current_content)
        
        return sections

    def _statement_in_section(self, statement: Statement, section_content: str) -> bool:
        """判断声明是否属于某个章节"""
        return statement.source_text in section_content or statement.context in section_content

    def _generate_suggestion(self, fact_result: FactCheckResult) -> str:
        """根据核查结果生成建议"""
        if fact_result.is_conflicting:
            if fact_result.conflicting_facts:
                conflict = fact_result.conflicting_facts[0]
                if conflict.get("type") == "range_violation":
                    return f"数值超出合理范围 {conflict.get('expected_range')}，请核对原始数据"
                elif conflict.get("type") == "baseline_conflict":
                    return f"与已知事实基线不一致，建议人工核实"
            return "声明无法通过事实核查，建议提供引用来源"
        elif not fact_result.is_supported:
            return "声明缺少来源支持，建议补充参考文献"
        return ""

    def _generate_recommendations(
        self,
        hallucinations_by_type: Dict[HallucinationType, List[HallucinationDetection]],
        overall_confidence: float,
    ) -> List[str]:
        """生成改进建议"""
        recommendations = []
        
        total_issues = sum(len(d) for d in hallucinations_by_type.values())
        
        if total_issues == 0:
            recommendations.append("✅ 未检测到明显的幻觉问题，报告质量良好")
            return recommendations
        
        # 根据问题类型给出具体建议
        factual_count = len(hallucinations_by_type.get(HallucinationType.FACTUAL, []))
        numerical_count = len(hallucinations_by_type.get(HallucinationType.NUMERICAL, []))
        associative_count = len(hallucinations_by_type.get(HallucinationType.ASSOCIATIVE, []))
        structural_count = len(hallucinations_by_type.get(HallucinationType.STRUCTURAL, []))
        
        if factual_count > 0:
            recommendations.append(f"发现 {factual_count} 个事实性幻觉风险，建议逐一核实关键数据点并提供权威来源引用")
        
        if numerical_count > 0:
            recommendations.append(f"发现 {numerical_count} 个数值异常，建议检查 PK 参数计算和单位换算")
        
        if associative_count > 0:
            recommendations.append(f"发现 {associative_count} 个关联性错误，建议确认药品-适应症、药品-剂量等关联关系的准确性")
        
        if structural_count > 0:
            recommendations.append(f"发现 {structural_count} 个结构性问题，建议按照标准模板调整报告格式")
        
        if overall_confidence < 0.7:
            recommendations.append("⚠️ 整体置信度偏低，强烈建议进行人工审核后再使用此报告")
        elif overall_confidence < 0.85:
            recommendations.append("整体置信度一般，建议对标记的问题进行重点复核")
        
        recommendations.append("建议在 LLM prompt 中强化'禁止编造数据'和'必须标注来源'的约束指令")
        
        return recommendations

    def _generate_summary(
        self,
        drug_name: str,
        total_hallucinations: int,
        overall_confidence: float,
        hallucinations_by_type: Dict[HallucinationType, List[HallucinationDetection]],
    ) -> str:
        """生成检测摘要"""
        if total_hallucinations == 0:
            return (
                f"对 **{drug_name}** 的 LLM 报告进行了全面的幻觉检测。"
                f"\n\n✅ **未检测到明显的幻觉问题**，报告整体可信度较高（置信度: {overall_confidence:.2f}）。"
                f"\n\n共提取并核验了多条关键声明，均通过了事实核查和数值合理性检验。"
            )
        
        critical_count = sum(
            1 for d_list in hallucinations_by_type.values()
            for d in d_list if d.severity == "critical"
        )
        major_count = sum(
            1 for d_list in hallucinations_by_type.values()
            for d in d_list if d.severity == "major"
        )
        
        summary_parts = [
            f"对 **{drug_name}** 的 LLM 报告进行了全面的幻觉检测。",
            f"\n\n⚠️ **共检测到 {total_hallucinations} 个潜在的幻觉问题**（严重: {critical_count}, 重要: {major_count}）。",
            f"\n\n**整体置信度: {overall_confidence:.2f}**",
        ]
        
        type_details = []
        for h_type, detections in hallucinations_by_type.items():
            if detections:
                type_name = {
                    HallucinationType.FACTUAL: "事实性",
                    HallucinationType.NUMERICAL: "数值性",
                    HallucinationType.ASSOCIATIVE: "关联性",
                    HallucinationType.STRUCTURAL: "结构性",
                }.get(h_type, h_type.value)
                type_details.append(f"- {type_name}幻觉: {len(detections)} 个")
        
        if type_details:
            summary_parts.append("\n\n**问题分布:**\n" + "\n".join(type_details))
        
        summary_parts.append("\n\n建议详细查看下方的问题清单并进行人工核实。")
        
        return "".join(summary_parts)

    def _format_confidence(self, score: float) -> str:
        """格式化置信度显示"""
        if score > 0.8:
            return f"**{score:.2f}** ✅ 高"
        elif score >= 0.5:
            return f"**{score:.2f}** ⚠️ 中"
        else:
            return f"**{score:.2f}** ❌ 低"

    def _get_confidence_icon(self, level: ConfidenceLevel) -> str:
        """获取置信度等级图标"""
        icons = {
            ConfidenceLevel.HIGH: "✅",
            ConfidenceLevel.MEDIUM: "⚠️",
            ConfidenceLevel.LOW: "❌",
        }
        return icons.get(level, "❓")


# 为 HallucinationReport 添加 to_dict 方法
def _hallucination_report_to_dict(self) -> Dict[str, Any]:
    """将幻觉检测报告转换为字典"""
    return {
        "drug_name": self.drug_name,
        "report_timestamp": self.report_timestamp,
        "total_statements_extracted": self.total_statements_extracted,
        "total_hallucinations_detected": self.total_hallucinations_detected,
        "fact_check_results": [
            {
                "statement": {
                    "subject": r.statement.subject,
                    "predicate": r.statement.predicate,
                    "object_value": r.statement.object_value,
                    "source_text": r.statement.source_text,
                },
                "is_supported": r.is_supported,
                "is_conflicting": r.is_conflicting,
                "confidence_score": r.confidence_score,
                "matched_sources": r.matched_sources,
                "check_method": r.check_method,
                "details": r.details,
            }
            for r in self.fact_check_results
        ],
        "section_confidences": [
            {
                "section_title": sc.section_title,
                "confidence_score": sc.confidence_score,
                "confidence_level": sc.confidence_level.value,
                "supported_statements": sc.supported_statements,
                "unverifiable_statements": sc.unverifiable_statements,
                "conflicting_statements": sc.conflicting_statements,
                "issues_count": len(sc.issues),
            }
            for sc in self.section_confidences
        ],
        "hallucinations_by_type": {
            h_type.value: [
                {
                    "type": d.hallucination_type.value,
                    "severity": d.severity,
                    "description": d.description,
                    "statement_source": d.statement.source_text,
                    "suggestion": d.suggestion,
                    "confidence": d.confidence,
                }
                for d in detections
            ]
            for h_type, detections in self.hallucinations_by_type.items()
        },
        "overall_confidence": self.overall_confidence,
        "summary": self.summary,
        "recommendations": self.recommendations,
    }

# 绑定方法到类
HallucinationReport.to_dict = _hallucination_report_to_dict


# ════════════════════════════════════════════════════════════
# 便捷函数
# ════════════════════════════════════════════════════════════

def run_hallucination_detection(
    drug_name: str,
    markdown_content: str,
    raw_data: Optional[Dict[str, Any]] = None,
) -> Tuple[HallucinationReport, str]:
    """
    便捷函数：运行幻觉检测并返回报告对象和 Markdown 报告
    
    Args:
        drug_name: 药品名称
        markdown_content: LLM 生成的 Markdown 报告
        raw_data: 原始数据（可选）

    Returns:
        Tuple[HallucinationReport, str]: (检测报告对象, Markdown 格式的检测报告)
    """
    detector = HallucinationDetector()
    report = detector.detect(drug_name, markdown_content, raw_data)
    md_report = detector.generate_markdown_report(report)
    return report, md_report


def check_report_for_hallucinations(
    drug_name: str,
    raw_data: Dict[str, Any],
    parsed_data: Dict[str, Any],
    markdown_content: str,
) -> CheckResult:
    """
    便捷函数：以 BaseChecker 接口形式运行幻觉检测（可用于流水线）
    
    Args:
        drug_name: 药品名称
        raw_data: 原始数据
        parsed_data: 解析后的数据
        markdown_content: Markdown 报告内容

    Returns:
        CheckResult: 检查结果
    """
    from .pipeline import DrugResult
    
    drug_result = DrugResult(
        drug_name=drug_name,
        raw_data=raw_data,
        parsed_data=parsed_data,
        markdown_content=markdown_content,
    )
    
    detector = HallucinationDetector()
    return detector.check(drug_result)
