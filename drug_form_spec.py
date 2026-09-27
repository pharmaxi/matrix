"""
drug_form_spec.py — 药品剂型与规格数据模型

功能：
  1. 常用药品剂型列表（标准化）
  2. 各剂型对应的常用规格参数
  3. 前后端数据验证逻辑
  4. GenUI 表单配置生成器

使用场景：
  - 查询入口表单：剂型选择 + 规格参数双重确认
  - 数据验证：确保输入格式有效
  - 动态加载：根据剂型加载对应规格选项
"""

import re
from dataclasses import dataclass
from typing import Optional
from enum import Enum


class DosageFormCategory(Enum):
    ORAL_SOLID = "口服固体制剂"
    ORAL_LIQUID = "口服液体制剂"
    INJECTION = "注射剂"
    TOPICAL = "外用制剂"
    INHALATION = "吸入制剂"
    OTHER = "其他"


@dataclass
class DosageForm:
    code: str
    name: str
    category: DosageFormCategory
    aliases: list[str]
    common_units: list[str]
    description: str


@dataclass
class Specification:
    value: str
    unit: str
    display_name: str
    dosage_form_codes: list[str]


DOSAGE_FORMS: list[DosageForm] = [
    DosageForm(
        code="tablet",
        name="片剂",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["片", "素片", "普通片"],
        common_units=["mg", "g"],
        description="普通口服片剂"
    ),
    DosageForm(
        code="coated_tablet",
        name="薄膜衣片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["包衣片", "糖衣片"],
        common_units=["mg", "g"],
        description="表面包有薄膜衣层的片剂"
    ),
    DosageForm(
        code="sustained_release_tablet",
        name="缓释片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["缓释片剂", "SR片", "控释片"],
        common_units=["mg", "g"],
        description="缓慢释放药物的片剂"
    ),
    DosageForm(
        code="controlled_release_tablet",
        name="控释片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["控释片剂", "CR片", "渗透泵片"],
        common_units=["mg", "g"],
        description="恒速释放药物的片剂"
    ),
    DosageForm(
        code="enteric_coated_tablet",
        name="肠溶片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["肠溶衣片", "EC片"],
        common_units=["mg", "g"],
        description="在肠道溶解的片剂"
    ),
    DosageForm(
        code="dispersible_tablet",
        name="分散片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["水分散片"],
        common_units=["mg", "g"],
        description="在水中迅速崩解的片剂"
    ),
    DosageForm(
        code="orally_disintegrating_tablet",
        name="口崩片",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["口腔崩解片", "ODT"],
        common_units=["mg", "g"],
        description="在口腔内迅速崩解的片剂"
    ),
    DosageForm(
        code="capsule",
        name="胶囊剂",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["胶囊", "硬胶囊", "软胶囊"],
        common_units=["mg", "g"],
        description="药物装于胶囊壳中"
    ),
    DosageForm(
        code="sustained_release_capsule",
        name="缓释胶囊",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["缓释胶囊剂", "SR胶囊"],
        common_units=["mg", "g"],
        description="缓慢释放药物的胶囊"
    ),
    DosageForm(
        code="granule",
        name="颗粒剂",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["颗粒", "冲剂"],
        common_units=["mg", "g"],
        description="颗粒状口服制剂"
    ),
    DosageForm(
        code="powder",
        name="散剂",
        category=DosageFormCategory.ORAL_SOLID,
        aliases=["粉剂", "口服粉"],
        common_units=["mg", "g"],
        description="粉末状口服制剂"
    ),
    DosageForm(
        code="syrup",
        name="糖浆剂",
        category=DosageFormCategory.ORAL_LIQUID,
        aliases=["糖浆", "口服液"],
        common_units=["mg/ml", "ml"],
        description="含糖的口服液体制剂"
    ),
    DosageForm(
        code="oral_solution",
        name="口服溶液",
        category=DosageFormCategory.ORAL_LIQUID,
        aliases=["口服液", "溶液剂"],
        common_units=["mg/ml", "ml", "%"],
        description="澄清的口服液体制剂"
    ),
    DosageForm(
        code="oral_suspension",
        name="口服混悬液",
        category=DosageFormCategory.ORAL_LIQUID,
        aliases=["混悬液", "干混悬剂"],
        common_units=["mg/ml", "ml"],
        description="药物微粒分散在液体中"
    ),
    DosageForm(
        code="injection",
        name="注射剂",
        category=DosageFormCategory.INJECTION,
        aliases=["注射液", "针剂", "注射用"],
        common_units=["mg", "mg/ml", "ml", "g"],
        description="供注射用的无菌制剂"
    ),
    DosageForm(
        code="powder_for_injection",
        name="注射用冻干粉",
        category=DosageFormCategory.INJECTION,
        aliases=["冻干粉针", "粉针剂", "注射用粉针"],
        common_units=["mg", "g"],
        description="临用前溶解的无菌粉末"
    ),
    DosageForm(
        code="solution_for_injection",
        name="注射液",
        category=DosageFormCategory.INJECTION,
        aliases=["注射用溶液", "水针"],
        common_units=["mg/ml", "ml", "mg"],
        description="供注射用的溶液制剂"
    ),
    DosageForm(
        code="ointment",
        name="软膏剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["软膏", "药膏"],
        common_units=["%", "g", "mg/g"],
        description="外用半固体制剂"
    ),
    DosageForm(
        code="cream",
        name="乳膏剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["乳膏", "霜剂"],
        common_units=["%", "g", "mg/g"],
        description="外用乳状半固体制剂"
    ),
    DosageForm(
        code="gel",
        name="凝胶剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["凝胶", "胶冻剂"],
        common_units=["%", "g", "mg/g"],
        description="外用凝胶制剂"
    ),
    DosageForm(
        code="patch",
        name="贴剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["贴片", "透皮贴", "贴膏"],
        common_units=["mg", "mg/贴", "cm²"],
        description="贴于皮肤的控释制剂"
    ),
    DosageForm(
        code="eye_drops",
        name="滴眼剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["眼药水", "滴眼液"],
        common_units=["%", "mg/ml", "ml"],
        description="滴入眼部的液体制剂"
    ),
    DosageForm(
        code="eye_ointment",
        name="眼膏剂",
        category=DosageFormCategory.TOPICAL,
        aliases=["眼膏"],
        common_units=["%", "g", "mg/g"],
        description="用于眼部的软膏"
    ),
    DosageForm(
        code="nasal_spray",
        name="鼻喷剂",
        category=DosageFormCategory.INHALATION,
        aliases=["鼻腔喷雾", "喷鼻剂"],
        common_units=["mg", "mg/喷", "µg"],
        description="鼻腔给药的喷雾制剂"
    ),
    DosageForm(
        code="inhaler",
        name="吸入剂",
        category=DosageFormCategory.INHALATION,
        aliases=["气雾剂", "吸入粉雾剂", "DPI"],
        common_units=["µg", "mg", "µg/吸"],
        description="吸入给药的制剂"
    ),
    DosageForm(
        code="nebulizer_solution",
        name="雾化吸入溶液",
        category=DosageFormCategory.INHALATION,
        aliases=["雾化液", "吸入溶液"],
        common_units=["mg/ml", "ml"],
        description="雾化后吸入的溶液"
    ),
    DosageForm(
        code="suppository",
        name="栓剂",
        category=DosageFormCategory.OTHER,
        aliases=["肛门栓", "阴道栓"],
        common_units=["mg", "g"],
        description="供腔道给药的固体制剂"
    ),
]

DOSAGE_FORM_MAP: dict[str, DosageForm] = {df.code: df for df in DOSAGE_FORMS}
DOSAGE_FORM_NAME_MAP: dict[str, DosageForm] = {df.name: df for df in DOSAGE_FORMS}

for df in DOSAGE_FORMS:
    for alias in df.aliases:
        if alias not in DOSAGE_FORM_NAME_MAP:
            DOSAGE_FORM_NAME_MAP[alias] = df


COMMON_SPECIFICATIONS: list[Specification] = [
    Specification("5", "mg", "5mg", ["tablet", "coated_tablet", "capsule", "orally_disintegrating_tablet"]),
    Specification("10", "mg", "10mg", ["tablet", "coated_tablet", "capsule", "dispersible_tablet", "orally_disintegrating_tablet"]),
    Specification("20", "mg", "20mg", ["tablet", "coated_tablet", "capsule", "sustained_release_tablet"]),
    Specification("25", "mg", "25mg", ["tablet", "coated_tablet", "capsule"]),
    Specification("30", "mg", "30mg", ["tablet", "sustained_release_tablet", "controlled_release_tablet"]),
    Specification("40", "mg", "40mg", ["tablet", "capsule"]),
    Specification("50", "mg", "50mg", ["tablet", "coated_tablet", "capsule", "sustained_release_tablet"]),
    Specification("75", "mg", "75mg", ["tablet", "capsule", "sustained_release_tablet"]),
    Specification("80", "mg", "80mg", ["tablet", "sustained_release_tablet"]),
    Specification("100", "mg", "100mg", ["tablet", "coated_tablet", "capsule", "sustained_release_tablet"]),
    Specification("150", "mg", "150mg", ["tablet", "capsule", "sustained_release_tablet"]),
    Specification("200", "mg", "200mg", ["tablet", "capsule", "sustained_release_tablet"]),
    Specification("250", "mg", "250mg", ["tablet", "capsule"]),
    Specification("300", "mg", "300mg", ["tablet", "sustained_release_tablet", "controlled_release_tablet"]),
    Specification("400", "mg", "400mg", ["tablet", "capsule", "sustained_release_tablet"]),
    Specification("500", "mg", "500mg", ["tablet", "coated_tablet", "capsule", "sustained_release_tablet"]),
    Specification("600", "mg", "600mg", ["tablet", "sustained_release_tablet"]),
    Specification("750", "mg", "750mg", ["tablet", "sustained_release_tablet"]),
    Specification("800", "mg", "800mg", ["tablet", "sustained_release_tablet"]),
    Specification("850", "mg", "850mg", ["tablet", "sustained_release_tablet"]),
    Specification("1000", "mg", "1000mg", ["tablet", "sustained_release_tablet"]),
    Specification("1", "g", "1g", ["tablet", "capsule", "granule"]),
    Specification("2", "g", "2g", ["granule", "powder"]),
    Specification("2.5", "mg", "2.5mg", ["tablet", "capsule"]),
    Specification("0.5", "mg", "0.5mg", ["tablet", "capsule"]),
    Specification("0.25", "mg", "0.25mg", ["tablet", "capsule"]),
    Specification("5", "ml", "5ml", ["syrup", "oral_solution", "oral_suspension"]),
    Specification("10", "ml", "10ml", ["syrup", "oral_solution", "oral_suspension"]),
    Specification("15", "ml", "15ml", ["syrup", "oral_solution"]),
    Specification("20", "ml", "20ml", ["oral_solution", "injection"]),
    Specification("50", "ml", "50ml", ["oral_solution", "injection"]),
    Specification("100", "ml", "100ml", ["oral_solution", "injection"]),
    Specification("1", "ml", "1ml", ["injection", "solution_for_injection"]),
    Specification("2", "ml", "2ml", ["injection", "solution_for_injection"]),
    Specification("3", "ml", "3ml", ["injection"]),
    Specification("4", "ml", "4ml", ["injection"]),
    Specification("5", "mg/ml", "5mg/ml", ["injection", "solution_for_injection", "oral_solution"]),
    Specification("10", "mg/ml", "10mg/ml", ["injection", "solution_for_injection", "oral_solution"]),
    Specification("25", "mg/ml", "25mg/ml", ["injection", "solution_for_injection"]),
    Specification("50", "mg/ml", "50mg/ml", ["injection", "solution_for_injection"]),
    Specification("100", "mg/ml", "100mg/ml", ["injection"]),
    Specification("50", "µg", "50µg", ["inhaler", "nasal_spray"]),
    Specification("100", "µg", "100µg", ["inhaler", "nasal_spray"]),
    Specification("200", "µg", "200µg", ["inhaler", "nasal_spray"]),
    Specification("250", "µg", "250µg", ["inhaler"]),
    Specification("500", "µg", "500µg", ["inhaler", "nasal_spray"]),
    Specification("1", "%", "1%", ["eye_drops", "ointment", "cream", "gel"]),
    Specification("2", "%", "2%", ["eye_drops", "ointment", "cream", "gel"]),
    Specification("3", "%", "3%", ["eye_drops", "ointment", "cream"]),
    Specification("0.5", "%", "0.5%", ["eye_drops", "ointment", "cream"]),
    Specification("0.1", "%", "0.1%", ["eye_drops", "ointment", "cream", "gel"]),
]

SPEC_PATTERN = re.compile(
    r'^(\d+(?:\.\d+)?)\s*([a-zA-Zµμ%\/]+)$',
    re.IGNORECASE
)

UNIT_ALIASES = {
    "ug": "µg",
    "mcg": "µg",
    "ug/ml": "µg/ml",
    "ug/g": "µg/g",
    "u": "U",
    "iu": "IU",
    "mg/ml": "mg/ml",
    "mg/g": "mg/g",
}


def normalize_unit(unit: str) -> str:
    """标准化单位名称"""
    unit = unit.strip().lower()
    unit = unit.replace("μ", "µ").replace("u", "µ") if unit.startswith("u") and len(unit) <= 3 else unit
    return UNIT_ALIASES.get(unit, unit)


def validate_dosage_form(dosage_form: str) -> tuple[bool, str, Optional[DosageForm]]:
    """
    验证剂型输入
    
    Returns:
        (is_valid, error_message, matched_dosage_form)
    """
    if not dosage_form or not dosage_form.strip():
        return False, "剂型不能为空", None
    
    form = dosage_form.strip()
    
    if len(form) > 50:
        return False, "剂型长度不能超过50个字符", None
    
    if form in DOSAGE_FORM_NAME_MAP:
        return True, "", DOSAGE_FORM_NAME_MAP[form]
    
    if form in DOSAGE_FORM_MAP:
        return True, "", DOSAGE_FORM_MAP[form]
    
    form_lower = form.lower()
    for df in DOSAGE_FORMS:
        if form_lower == df.code.lower():
            return True, "", df
        if form_lower == df.name.lower():
            return True, "", df
        for alias in df.aliases:
            if form_lower == alias.lower():
                return True, "", df
    
    return True, f"自定义剂型：{form}", None


def validate_specification(spec: str, dosage_form_code: str = "", required: bool = False) -> tuple[bool, str, Optional[Specification]]:
    """
    验证规格输入

    Args:
        spec: 规格字符串（如 "30mg", "10ml", "5mg/ml"）
        dosage_form_code: 剂型代码（可选，用于验证单位匹配）
        required: 是否为必填项（默认 False）

    Returns:
        (is_valid, error_message, matched_specification)
    """
    if not spec or not spec.strip():
        if required:
            return False, "规格不能为空", None
        else:
            return True, "", None
    
    spec_str = spec.strip()
    
    if len(spec_str) > 30:
        return False, "规格长度不能超过30个字符", None
    
    match = SPEC_PATTERN.match(spec_str)
    if not match:
        if re.match(r'^\d+(?:\.\d+)?$', spec_str):
            return False, "规格缺少单位（如 mg、ml、% 等）", None
        return False, "规格格式无效，应为数值+单位（如 30mg、10ml）", None
    
    value, unit = match.groups()
    unit = normalize_unit(unit)
    
    valid_units = {"mg", "g", "ml", "µg", "%", "mg/ml", "mg/g", "µg/ml", "µg/g", "IU", "U", "cm²", "mg/贴", "µg/吸", "mg/喷"}
    
    if unit not in valid_units:
        return False, f"未知单位：{unit}，请使用常用单位（mg、ml、g、%、µg 等）", None
    
    if dosage_form_code and dosage_form_code in DOSAGE_FORM_MAP:
        df = DOSAGE_FORM_MAP[dosage_form_code]
        if df.common_units:
            normalized_common = [normalize_unit(u) for u in df.common_units]
            if unit not in normalized_common:
                pass
    
    for cs in COMMON_SPECIFICATIONS:
        if cs.value == value and normalize_unit(cs.unit) == unit:
            if dosage_form_code and dosage_form_code not in cs.dosage_form_codes:
                continue
            return True, "", cs
    
    return True, f"自定义规格：{value}{unit}", Specification(value, unit, f"{value}{unit}", [dosage_form_code] if dosage_form_code else [])


def get_dosage_form_options() -> list[dict]:
    """获取剂型选项列表（供前端下拉框使用）"""
    options = []
    
    categories = {}
    for df in DOSAGE_FORMS:
        cat_name = df.category.value
        if cat_name not in categories:
            categories[cat_name] = []
        categories[cat_name].append(df)
    
    for cat_name, forms in categories.items():
        options.append({
            "type": "group",
            "label": cat_name,
            "options": [
                {
                    "value": df.code,
                    "label": df.name,
                    "description": df.description,
                    "aliases": df.aliases,
                    "common_units": df.common_units,
                }
                for df in forms
            ]
        })
    
    return options


def get_specification_options(dosage_form_code: str) -> list[dict]:
    """
    根据剂型获取规格选项列表
    
    Args:
        dosage_form_code: 剂型代码
    
    Returns:
        规格选项列表
    """
    if not dosage_form_code:
        return []
    
    specs = []
    seen = set()
    
    for cs in COMMON_SPECIFICATIONS:
        if dosage_form_code in cs.dosage_form_codes:
            key = f"{cs.value}{cs.unit}"
            if key not in seen:
                seen.add(key)
                specs.append({
                    "value": key,
                    "label": cs.display_name,
                })
    
    return specs


def normalize_dosage_form(form: str) -> str:
    """
    标准化剂型名称（兼容旧代码）
    
    规则：
      - 含"缓释片" → "缓释片"
      - 含"控释片" → "控释片"
      - 含"肠溶片" → "肠溶片"
      - 含"口崩片" → "口崩片"
      - 含"片剂"/"薄膜衣片"/"糖衣片" → "片剂"
      - 含"胶囊" → "胶囊剂"
      - 含"注射" → "注射剂"
      - 含"颗粒" → "颗粒剂"
      - 其他 → 原值
    """
    f = form.strip()
    for kw, normalized in [
        ("缓释片", "缓释片"),
        ("控释片", "控释片"),
        ("肠溶片", "肠溶片"),
        ("口崩片", "口崩片"),
        ("薄膜衣片", "片剂"),
        ("糖衣片", "片剂"),
        ("片剂", "片剂"),
        ("胶囊剂", "胶囊剂"),
        ("胶囊", "胶囊剂"),
        ("注射液", "注射剂"),
        ("注射用", "注射剂"),
        ("颗粒剂", "颗粒剂"),
        ("颗粒", "颗粒剂"),
    ]:
        if kw in f:
            return normalized
    return f


def generate_genui_form_config() -> dict:
    """
    生成 GenUI 表单配置
    
    返回符合 GenUI 表单向导规范的配置字典
    """
    dosage_options = get_dosage_form_options()
    
    return {
        "title": "仿制药情报查询",
        "action_id": "drug_query",
        "pages": [
            {
                "title": "步骤1：药品信息",
                "fields": [
                    {
                        "type": "input",
                        "name": "drugName",
                        "placeholder": "请输入药品名称（如：硝苯地平控释片）",
                        "required": True,
                        "help_text": "输入药品的中文通用名或商品名",
                        "validation": {
                            "min_length": 1,
                            "max_length": 100,
                            "message": "药品名称长度应在1-100个字符之间"
                        }
                    }
                ]
            },
            {
                "title": "步骤2：剂型选择 *",
                "required": True,
                "fields": [
                    {
                        "type": "select",
                        "name": "dosageForm",
                        "placeholder": "请选择或输入药品剂型（如：片剂、胶囊剂）",
                        "required": True,
                        "help_text": "选择药品的剂型类型，或输入自定义剂型",
                        "options": dosage_options,
                        "allow_custom": True,
                        "validation": {
                            "min_length": 1,
                            "max_length": 50,
                            "message": "剂型长度应在1-50个字符之间"
                        }
                    }
                ]
            },
            {
                "title": "步骤3：规格参数 *",
                "required": True,
                "fields": [
                    {
                        "type": "select",
                        "name": "specification",
                        "placeholder": "请选择或输入规格参数（如：30mg）",
                        "required": True,
                        "help_text": "根据所选剂型选择或输入规格，格式为数值+单位",
                        "depends_on": "dosageForm",
                        "options": [],
                        "allow_custom": True,
                        "validation": {
                            "pattern": r"^\d+(?:\.\d+)?\s*[a-zA-Zµμ%\/]+$",
                            "message": "规格格式无效，应为数值+单位（如 30mg、10ml）"
                        }
                    }
                ]
            },
            {
                "title": "步骤4：信息范围（多选）",
                "fields": [
                    {
                        "type": "checkbox_group",
                        "name": "infoScope",
                        "options": [
                            {"value": "all", "label": "全选"},
                            {"value": "nmpa", "label": "NMPA参比制剂"},
                            {"value": "fda", "label": "FDA审批资料"},
                            {"value": "ema", "label": "EMA审评报告"},
                            {"value": "be", "label": "中国BE试验"},
                            {"value": "pubmed", "label": "PubMed文献"},
                        ]
                    }
                ]
            },
            {
                "title": "步骤5：输出格式",
                "fields": [
                    {
                        "type": "radio_group",
                        "name": "outputFormat",
                        "options": [
                            {"value": "all", "label": "全选（MD+HTML+PDF）"},
                            {"value": "markdown", "label": "仅Markdown"},
                            {"value": "pdf", "label": "仅PDF"},
                        ],
                        "default": "all"
                    }
                ]
            }
        ]
    }


def generate_genui_form_xml() -> str:
    """
    生成 GenUI 表单 XML 配置
    
    返回可直接使用的 XML 字符串
    """
    dosage_options_xml = []
    for group in get_dosage_form_options():
        dosage_options_xml.append(f'      <genui-option-group label="{group["label"]}">')
        for opt in group["options"]:
            dosage_options_xml.append(
                f'        <genui-option value="{opt["value"]}">{opt["label"]}</genui-option>'
            )
        dosage_options_xml.append('      </genui-option-group>')
    
    return f'''<genui-form-wizard title="仿制药情报查询" action-id="drug_query">
  <genui-form-page title="步骤1：药品信息">
    <genui-input name="drugName" placeholder="请输入药品名称（如：硝苯地平控释片）" required="true"></genui-input>
    <genui-help>输入药品的中文通用名或商品名</genui-help>
  </genui-form-page>
  
  <genui-form-page title="步骤2：剂型选择 *" required="true">
    <genui-select name="dosageForm" placeholder="请选择或输入药品剂型（如：片剂、胶囊剂）" required="true" allow-custom="true">
{chr(10).join(dosage_options_xml)}
    </genui-select>
    <genui-help>选择药品的剂型类型，或输入自定义剂型</genui-help>
  </genui-form-page>
  
  <genui-form-page title="步骤3：规格参数 *" required="true">
    <genui-select name="specification" placeholder="请选择或输入规格参数（如：30mg）" required="true" allow-custom="true" depends-on="dosageForm">
    </genui-select>
    <genui-help>根据所选剂型选择或输入规格，格式为数值+单位</genui-help>
  </genui-form-page>
  
  <genui-form-page title="步骤4：信息范围（多选）">
    <genui-checkbox-group name="infoScope">
      <genui-checkbox value="all">全选</genui-checkbox>
      <genui-checkbox value="nmpa">NMPA参比制剂</genui-checkbox>
      <genui-checkbox value="fda">FDA审批资料</genui-checkbox>
      <genui-checkbox value="ema">EMA审评报告</genui-checkbox>
      <genui-checkbox value="be">中国BE试验</genui-checkbox>
      <genui-checkbox value="pubmed">PubMed文献</genui-checkbox>
    </genui-checkbox-group>
  </genui-form-page>
  
  <genui-form-page title="步骤5：输出格式">
    <genui-radio-group name="outputFormat">
      <genui-radio value="all">全选（MD+HTML+PDF）</genui-radio>
      <genui-radio value="markdown">仅Markdown</genui-radio>
      <genui-radio value="pdf">仅PDF</genui-radio>
    </genui-radio-group>
  </genui-form-page>
</genui-form-wizard>'''


class DrugQueryValidator:
    """药品查询参数验证器"""

    @staticmethod
    def validate(drug_name: str, dosage_form: str, specification: str, spec_required: bool = False) -> tuple[bool, list[str], dict]:
        """
        验证药品查询参数

        Args:
            drug_name: 药品名称
            dosage_form: 剂型
            specification: 规格（可选）
            spec_required: 规格是否为必填项（默认 False）

        Returns:
            (is_valid, error_messages, normalized_data)
        """
        errors = []
        normalized = {}

        if not drug_name or not drug_name.strip():
            errors.append("药品名称不能为空")
        elif len(drug_name.strip()) > 100:
            errors.append("药品名称长度不能超过100个字符")
        else:
            normalized["drug_name"] = drug_name.strip()

        form_valid, form_error, matched_form = validate_dosage_form(dosage_form)
        if not form_valid:
            errors.append(form_error)
        else:
            normalized["dosage_form"] = matched_form.name if matched_form else dosage_form.strip()
            normalized["dosage_form_code"] = matched_form.code if matched_form else "custom"

        spec_valid, spec_error, matched_spec = validate_specification(
            specification,
            normalized.get("dosage_form_code", ""),
            required=spec_required
        )
        if not spec_valid:
            errors.append(spec_error)
        else:
            normalized["specification"] = f"{matched_spec.value}{matched_spec.unit}" if matched_spec else (specification.strip() if specification else "")

        return len(errors) == 0, errors, normalized


if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    
    print("=" * 60)
    print("药品剂型与规格数据模型测试")
    print("=" * 60)
    
    print("\n[剂型选项]")
    for opt in get_dosage_form_options()[:2]:
        print(f"  [{opt['label']}]")
        for item in opt['options'][:3]:
            print(f"    - {item['label']} ({item['value']})")
    
    print("\n[片剂常用规格]")
    for spec in get_specification_options("tablet")[:5]:
        print(f"  - {spec['label']}")
    
    print("\n[验证测试]")
    validator = DrugQueryValidator()
    
    valid, errors, data = validator.validate("硝苯地平", "缓释片", "30mg")
    print(f"  硝苯地平 + 缓释片 + 30mg: {'通过' if valid else '失败'}")
    if valid:
        print(f"    标准化数据: {data}")
    
    valid, errors, data = validator.validate("", "片剂", "10mg")
    print(f"  空药名: {'通过' if valid else '失败'} - {errors}")
    
    valid, errors, data = validator.validate("阿司匹林", "", "100mg")
    print(f"  空剂型: {'通过' if valid else '失败'} - {errors}")
    
    valid, errors, data = validator.validate("阿司匹林", "片剂", "")
    print(f"  空规格: {'通过' if valid else '失败'} - {errors}")
    
    valid, errors, data = validator.validate("阿司匹林", "片剂", "100")
    print(f"  无单位规格: {'通过' if valid else '失败'} - {errors}")
    
    print("\n[GenUI 表单 XML 预览]")
    print(generate_genui_form_xml()[:500] + "...")
