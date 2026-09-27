"""
pk_terminology.py — 临床药理/临床药代动力学术语表映射

功能：
  1. PK参数术语标准化映射（英文→中文）
  2. 常见数值单位映射
  3. 修饰词处理规则
  4. PK参数提取正则表达式模板

使用场景：
  - FDA Label PK参数解析
  - EMA SmPC PK参数解析
  - PMDA IF文件PK参数解析
  - 报告生成时的术语标准化
"""

import re
from typing import Optional

# ════════════════════════════════════════════════════════════════════
# PK参数术语映射表
# ════════════════════════════════════════════════════════════════════

PK_PARAMETERS = {
    "Cmax": {
        "chinese": "峰浓度",
        "full_name": "Maximum Plasma Concentration",
        "chinese_full": "最大血浆浓度",
        "unit": "ng/mL or μg/mL",
        "description": "给药后达到的最高血浆药物浓度",
        "aliases": ["C_max", "Cmax", "maximum plasma concentration", "peak concentration", "peak plasma concentration"],
        "regex_patterns": [
            r"Cmax\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(ng/mL|μg/mL|μg/ml|ng/ml|μM|mM)",
            r"maximum plasma concentration[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(ng/mL|μg/mL|μg/ml|ng/ml)",
            r"peak\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(ng/mL|μg/mL)",
        ]
    },
    "tmax": {
        "chinese": "达峰时间",
        "full_name": "Time to Maximum Concentration",
        "chinese_full": "达峰时间",
        "unit": "hours",
        "description": "达到Cmax所需的时间",
        "aliases": ["T_max", "Tmax", "time to maximum concentration", "time to peak", "time to Cmax"],
        "regex_patterns": [
            r"Tmax\s*(?:is|:)?\s*(?:approximately|about|within)?\s*([\d\.]+)\s*(hours?|h|hr)",
            r"(?:attained|reached)\s*(?:within|in)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(hours?|h)",
            r"time\s+to\s+(?:maximum|peak)\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(hours?|h)",
        ]
    },
    "AUC": {
        "chinese": "药时曲线下面积",
        "full_name": "Area Under the Curve",
        "chinese_full": "药时曲线下面积",
        "unit": "ng·h/mL or μg·h/mL",
        "description": "药时曲线下面积，反映药物暴露量",
        "aliases": ["AUC", "AUC0-t", "AUC0-∞", "AUC0-inf", "area under the curve", "AUC(0-t)", "AUC(0-∞)"],
        "regex_patterns": [
            r"AUC(?:0[-–]t|0[-–]∞)?\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(ng·h/mL|μg·h/mL|ng\*h/mL|μg\*h/mL|h·ng/mL|h·μg/mL)",
            r"area\s+under\s+the\s+(?:plasma\s+)?concentration[-–]time\s+curve[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)",
        ]
    },
    "t1_2": {
        "chinese": "消除半衰期",
        "full_name": "Elimination Half-life",
        "chinese_full": "末端消除半衰期",
        "unit": "hours",
        "description": "血浆药物浓度下降一半所需的时间",
        "aliases": ["t1/2", "t½", "t_1/2", "half-life", "elimination half-life", "terminal half-life", "plasma half-life"],
        "regex_patterns": [
            r"t[½1/2]\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(hours?|h)",
            r"(?:elimination|terminal|plasma)?\s*half[-–]?life[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(hours?|h)",
            r"half[-–]?life\s*(?:of|for)?[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(hours?|h)",
        ]
    },
    "bioavailability": {
        "chinese": "生物利用度",
        "full_name": "Absolute Bioavailability",
        "chinese_full": "绝对生物利用度",
        "unit": "%",
        "description": "药物进入体循环的比例",
        "aliases": ["bioavailability", "absolute bioavailability", "oral bioavailability", "F%"],
        "regex_patterns": [
            r"(?:absolute\s+)?bioavailability\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*%?",
            r"oral\s+bioavailability[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*%?",
            r"F\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*%",
        ]
    },
    "protein_binding": {
        "chinese": "蛋白结合率",
        "full_name": "Plasma Protein Binding",
        "chinese_full": "血浆蛋白结合率",
        "unit": "%",
        "description": "药物与血浆蛋白结合的比例",
        "aliases": ["protein binding", "plasma protein binding", "bound to plasma proteins", "PPB"],
        "regex_patterns": [
            r"(?:plasma\s+)?protein\s+binding\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*%?",
            r"bound\s+to\s+(?:plasma\s+)?proteins[^.]*?(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*%?",
            r"(?:approximately|about)\s*([\d\.]+)%\s*(?:protein|plasma protein)\s+bound",
        ]
    },
    "Clearance": {
        "chinese": "清除率",
        "full_name": "Total Body Clearance",
        "chinese_full": "总体清除率",
        "unit": "L/h or mL/min",
        "description": "单位时间内药物从体内清除的体积",
        "aliases": ["CL", "clearance", "total clearance", "systemic clearance", "body clearance"],
        "regex_patterns": [
            r"(?:total\s+)?clearance\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(L/h|mL/min|L/h/kg)",
            r"CL\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(L/h|mL/min)",
        ]
    },
    "Vd": {
        "chinese": "表观分布容积",
        "full_name": "Volume of Distribution",
        "chinese_full": "表观分布容积",
        "unit": "L or L/kg",
        "description": "药物在体内分布的理论容积",
        "aliases": ["Vd", "Vdss", "volume of distribution", "apparent volume of distribution", "distribution volume"],
        "regex_patterns": [
            r"(?:apparent\s+)?volume\s+of\s+distribution\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(L|L/kg)",
            r"Vd(?:ss)?\s*(?:is|:)?\s*(?:approximately|about)?\s*([\d\.]+)\s*(L|L/kg)",
        ]
    },
}

# ════════════════════════════════════════════════════════════════════
# 单位映射表
# ════════════════════════════════════════════════════════════════════

UNIT_MAPPING = {
    "ng/mL": ["ng/mL", "ng/ml", "ng·mL⁻¹", "ng ml-1"],
    "μg/mL": ["μg/mL", "μg/ml", "ug/mL", "ug/ml", "mcg/mL", "μg·mL⁻¹"],
    "ng·h/mL": ["ng·h/mL", "ng*h/mL", "ng.h/mL", "h·ng/mL", "ng·h/ml"],
    "μg·h/mL": ["μg·h/mL", "ug*h/mL", "mcg·h/mL", "h·μg/mL"],
    "hours": ["hours", "hour", "h", "hr", "hrs", "h."],
    "%": ["%", "percent"],
    "L/h": ["L/h", "L·h⁻¹", "L hr-1"],
    "mL/min": ["mL/min", "ml/min", "mL·min⁻¹"],
    "L": ["L", "liter", "liters"],
    "L/kg": ["L/kg", "L·kg⁻¹"],
}

UNIT_NORMALIZATION = {}
for standard, variants in UNIT_MAPPING.items():
    for v in variants:
        UNIT_NORMALIZATION[v.lower()] = standard

# ════════════════════════════════════════════════════════════════════
# 修饰词处理
# ════════════════════════════════════════════════════════════════════

MODIFIERS = {
    "approximately": "约",
    "about": "约",
    "around": "约",
    "within": "在...内",
    "up to": "最高达",
    "at least": "至少",
    "less than": "小于",
    "greater than": "大于",
    "mean": "平均",
    "average": "平均",
    "median": "中位",
}

MODIFIER_PATTERN = re.compile(
    r'\b(approximately|about|around|within|up to|at least|less than|greater than|mean|average|median)\b',
    re.IGNORECASE
)

# ════════════════════════════════════════════════════════════════════
# PK参数提取函数
# ════════════════════════════════════════════════════════════════════

def extract_pk_parameter(text: str, param_name: str) -> Optional[dict]:
    """
    从文本中提取指定PK参数
    
    Args:
        text: 原始文本（如FDA Label的PK章节）
        param_name: 参数名称（如 "Cmax", "t1_2"）
    
    Returns:
        {
            "value": "数值",
            "unit": "单位",
            "modifier": "修饰词",
            "raw_text": "原始匹配文本",
            "chinese": "中文名称"
        }
        或 None（未找到）
    """
    if param_name not in PK_PARAMETERS:
        return None
    
    param_info = PK_PARAMETERS[param_name]
    
    for pattern in param_info["regex_patterns"]:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            groups = match.groups()
            value = groups[0] if len(groups) > 0 else ""
            unit = groups[1] if len(groups) > 1 else ""
            
            modifier_match = MODIFIER_PATTERN.search(match.group(0))
            modifier = modifier_match.group(1) if modifier_match else ""
            
            normalized_unit = UNIT_NORMALIZATION.get(unit.lower(), unit)
            
            return {
                "value": value,
                "unit": normalized_unit,
                "modifier": modifier,
                "raw_text": match.group(0),
                "chinese": param_info["chinese"],
                "chinese_full": param_info["chinese_full"],
                "standard_name": param_name,
            }
    
    return None


def extract_all_pk_parameters(text: str) -> dict:
    """
    从文本中提取所有PK参数
    
    Args:
        text: 原始文本（如FDA Label的PK章节）
    
    Returns:
        字典，键为参数名，值为提取结果
    """
    results = {}
    
    for param_name in PK_PARAMETERS:
        result = extract_pk_parameter(text, param_name)
        if result:
            results[param_name] = result
    
    return results


def format_pk_value(pk_result: dict) -> str:
    """
    格式化PK参数值用于报告显示
    
    Args:
        pk_result: extract_pk_parameter的返回值
    
    Returns:
        格式化后的字符串（如 "约 12.9 hours"）
    """
    if not pk_result:
        return "数据暂缺"
    
    modifier = pk_result.get("modifier", "")
    value = pk_result.get("value", "")
    unit = pk_result.get("unit", "")
    
    modifier_cn = MODIFIERS.get(modifier.lower(), "") if modifier else ""
    
    if modifier_cn:
        return f"{modifier_cn} {value} {unit}"
    return f"{value} {unit}"


def get_pk_table_row(param_name: str, pk_result: dict, source: str = "FDA Label") -> dict:
    """
    生成PK参数表格行
    
    Args:
        param_name: 参数名称
        pk_result: extract_pk_parameter的返回值
        source: 数据来源
    
    Returns:
        表格行字典
    """
    if param_name not in PK_PARAMETERS:
        return {
            "参数": param_name,
            "数值": "数据暂缺",
            "单位": "—",
            "来源": source,
            "置信度": "—"
        }
    
    param_info = PK_PARAMETERS[param_name]
    
    if not pk_result:
        return {
            "参数": param_info["chinese"],
            "数值": "数据暂缺",
            "单位": param_info["unit"],
            "来源": source,
            "置信度": "低"
        }
    
    return {
        "参数": param_info["chinese"],
        "数值": pk_result.get("value", ""),
        "单位": pk_result.get("unit", ""),
        "来源": source,
        "置信度": "高"
    }


# ════════════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    
    test_text = """
    12.3 Pharmacokinetics
    
    Absorption: Following oral administration of dapagliflozin, the maximum plasma concentration 
    (Cmax) is usually attained within 2 hours under fasting state. The absolute oral bioavailability 
    of dapagliflozin following the administration of a 10 mg dose is 78%.
    
    Distribution: Dapagliflozin is approximately 91% protein bound.
    
    Elimination: The mean plasma terminal half-life (t1/2) for dapagliflozin is approximately 
    12.9 hours following a single oral dose of dapagliflozin 10 mg.
    """
    
    print("=" * 60)
    print("PK参数提取测试")
    print("=" * 60)
    
    results = extract_all_pk_parameters(test_text)
    
    for param_name, result in results.items():
        print(f"\n{param_name}:")
        print(f"  中文: {result['chinese']}")
        print(f"  数值: {result['value']}")
        print(f"  单位: {result['unit']}")
        print(f"  修饰词: {result['modifier']}")
        print(f"  格式化: {format_pk_value(result)}")
        print(f"  原文: {result['raw_text'][:50]}...")
    
    print("\n" + "=" * 60)
    print("PK参数表格")
    print("=" * 60)
    
    print(f"\n| 参数 | 数值 | 单位 | 来源 | 置信度 |")
    print(f"|------|------|------|------|--------|")
    
    for param_name in ["Cmax", "tmax", "t1_2", "bioavailability", "protein_binding"]:
        result = results.get(param_name)
        row = get_pk_table_row(param_name, result)
        print(f"| {row['参数']} | {row['数值']} | {row['单位']} | {row['来源']} | {row['置信度']} |")
