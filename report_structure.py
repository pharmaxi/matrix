"""
report_structure.py — 八章节报告结构定义

功能：
  1. 定义标准八章节报告结构
  2. 定义每个章节的数据来源映射
  3. 定义必填字段和可选字段
  4. 提供报告模板生成函数

章节结构：
  1. 参比制剂及各国上市情况 (FDA/EMA/NMPA/PMDA)
  2. 原研说明书信息 (FDA Label)
  3. 中国BE试验信息汇总 (CDE公式平台)
  4. 指导原则 (FDA PSG)
  5. 原研审评资料（★必须有PK图表）
     5.1 FDA Review
     5.2 EMA SmPC EPAR
     5.3 PMDA IF文件
  6. 文献数据（BCS分类及个体内变异）(PubMed)
  7. 安全性信息
  8. 参考文献 (resource)
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, Any
from enum import Enum


@dataclass
class SourceCitation:
    source_name: str
    url: str
    pdf_file: Optional[str] = None
    page: Optional[int] = None
    table_id: Optional[str] = None
    figure_id: Optional[str] = None
    paragraph: Optional[str] = None
    confidence: str = "medium"

    def to_markdown(self) -> str:
        parts = [f"来源：{self.source_name}"]
        if self.pdf_file:
            parts.append(f"📄 {self.pdf_file}")
        if self.page is not None:
            parts.append(f"第{self.page}页")
        if self.table_id:
            parts.append(self.table_id)
        if self.figure_id:
            parts.append(self.figure_id)
        if self.paragraph:
            parts.append(self.paragraph)
        if self.url:
            parts.append(f"🔗 {self.url}")
        return "，".join(parts)

    def to_dict(self) -> dict:
        return asdict(self)


class ChapterType(Enum):
    REFERENCE_DRUG = "参比制剂及各国上市情况"
    LABEL_INFO = "原研说明书信息"
    BE_TRIALS = "中国BE试验信息汇总"
    GUIDELINES = "指导原则"
    REVIEW_DATA = "原研审评资料"
    LITERATURE = "文献数据"
    SAFETY = "安全性信息"
    REFERENCES = "参考文献"


@dataclass
class Chapter:
    number: int
    title: str
    data_sources: list[str]
    required: bool
    sub_chapters: Optional[list["Chapter"]] = None
    required_fields: Optional[list[str]] = None


REPORT_STRUCTURE: list[Chapter] = [
    Chapter(
        number=1,
        title="参比制剂及各国上市情况",
        data_sources=["FDA", "EMA", "NMPA", "PMDA"],
        required=True,
        required_fields=[
            "参比制剂信息",
            "FDA上市状态",
            "EMA上市状态",
            "原研厂商",
        ]
    ),
    Chapter(
        number=2,
        title="原研说明书信息",
        data_sources=["FDA Label"],
        required=True,
        required_fields=[
            "适应症",
            "用法用量",
            "药代动力学参数",
        ]
    ),
    Chapter(
        number=3,
        title="中国BE试验信息汇总",
        data_sources=["CDE公式平台"],
        required=True,
        required_fields=[
            "试验登记号",
            "试验状态",
        ]
    ),
    Chapter(
        number=4,
        title="指导原则",
        data_sources=["FDA PSG"],
        required=True,
        required_fields=[
            "PSG指南编号",
            "BE研究设计建议",
        ]
    ),
    Chapter(
        number=5,
        title="原研审评资料",
        data_sources=["FDA Review", "EMA SmPC EPAR", "PMDA IF文件"],
        required=True,
        sub_chapters=[
            Chapter(
                number=51,
                title="FDA Review",
                data_sources=["FDA Review"],
                required=True,
                required_fields=["PK参数表格", "PK曲线图"]
            ),
            Chapter(
                number=52,
                title="EMA SmPC EPAR",
                data_sources=["EMA SmPC EPAR"],
                required=False,
                required_fields=["PK参数"]
            ),
            Chapter(
                number=53,
                title="PMDA IF文件",
                data_sources=["PMDA IF文件"],
                required=False,
                required_fields=["PK参数"]
            ),
        ],
        required_fields=["PK参数表格"]
    ),
    Chapter(
        number=6,
        title="文献数据（BCS分类及个体内变异）",
        data_sources=["PubMed"],
        required=False,
        required_fields=[
            "BCS分类",
            "个体内变异系数",
        ]
    ),
    Chapter(
        number=7,
        title="安全性信息",
        data_sources=["FDA Label", "EMA SmPC"],
        required=True,
        required_fields=[
            "黑框警告",
            "禁忌症",
        ]
    ),
    Chapter(
        number=8,
        title="参考文献",
        data_sources=["resource"],
        required=True,
        required_fields=[
            "引用来源列表",
        ]
    ),
]


def get_chapter_by_number(number: int) -> Optional[Chapter]:
    """根据章节号获取章节定义"""
    for chapter in REPORT_STRUCTURE:
        if chapter.number == number:
            return chapter
        if chapter.sub_chapters:
            for sub in chapter.sub_chapters:
                if sub.number == number:
                    return sub
    return None


def get_required_chapters() -> list[Chapter]:
    """获取所有必填章节"""
    return [c for c in REPORT_STRUCTURE if c.required]


def validate_report_data(data: dict) -> tuple[bool, list[str]]:
    """
    验证报告数据是否满足必填字段要求
    
    Returns:
        (is_valid, missing_fields)
    """
    missing = []
    
    for chapter in REPORT_STRUCTURE:
        if not chapter.required:
            continue
        
        chapter_key = f"chapter_{chapter.number}"
        chapter_data = data.get(chapter_key, {})
        
        if chapter.required_fields:
            for field in chapter.required_fields:
                if not chapter_data.get(field):
                    missing.append(f"第{chapter.number}章: {field}")
    
    return len(missing) == 0, missing


def generate_report_template() -> str:
    """生成报告模板Markdown"""
    lines = ["# 仿制药情报报告\n"]
    
    for chapter in REPORT_STRUCTURE:
        required_mark = "*" if chapter.required else ""
        lines.append(f"\n## {chapter.number}. {chapter.title}{required_mark}\n")
        
        if chapter.data_sources:
            sources = ", ".join(chapter.data_sources)
            lines.append(f"**数据来源**: {sources}\n")
        
        if chapter.required_fields:
            lines.append("**必填内容**:\n")
            for field in chapter.required_fields:
                lines.append(f"- {field}\n")
        
        if chapter.sub_chapters:
            for sub in chapter.sub_chapters:
                sub_required = "*" if sub.required else ""
                lines.append(f"\n### {chapter.number}.{sub.number % 10}. {sub.title}{sub_required}\n")
                if sub.data_sources:
                    lines.append(f"**数据来源**: {', '.join(sub.data_sources)}\n")
    
    return "".join(lines)


def generate_pk_table_template() -> str:
    """生成PK参数表格模板"""
    return """
| 参数 | 数值 | 单位 | 来源 | 置信度 |
|------|------|------|------|--------|
| Cmax | [数据暂缺] | ng/mL | FDA Label | — |
| tmax | [数据暂缺] | hours | FDA Label | — |
| t1/2 | [数据暂缺] | hours | FDA Label | — |
| AUC | [数据暂缺] | ng·h/mL | FDA Label | — |
| 生物利用度 | [数据暂缺] | % | FDA Label | — |
| 蛋白结合率 | [数据暂缺] | % | FDA Label | — |
"""


if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    
    print("=" * 60)
    print("八章节报告结构定义")
    print("=" * 60)
    
    print("\n章节列表:")
    for chapter in REPORT_STRUCTURE:
        required = " (必填)" if chapter.required else ""
        print(f"  {chapter.number}. {chapter.title}{required}")
        if chapter.sub_chapters:
            for sub in chapter.sub_chapters:
                sub_req = " (必填)" if sub.required else ""
                print(f"      {chapter.number}.{sub.number % 10}. {sub.title}{sub_req}")
    
    print("\n" + "=" * 60)
    print("报告模板预览")
    print("=" * 60)
    print(generate_report_template()[:1000])
    
    print("\n" + "=" * 60)
    print("PK参数表格模板")
    print("=" * 60)
    print(generate_pk_table_template())


class ChapterTypeV5(Enum):
    EXECUTIVE_SUMMARY = "执行摘要"
    REFERENCE_DRUG = "NMPA参比制剂解析"
    BE_DESIGN_VALIDATION = "CDE BE设计 × FDA PSG交叉验证"
    GLOBAL_APPROVAL = "全球获批情况"
    LABEL_DEEP_ANALYSIS = "原研说明书深度解析"
    CLINICAL_PHARM_REVIEW = "临床药理审评报告解析"
    LITERATURE_EVIDENCE = "PubMed文献证据矩阵"
    BE_TRIAL_REGISTRY = "中国BE试验登记汇总"
    CROSS_SOURCE_APPENDIX = "多源对比与数据来源附录"


@dataclass
class ChapterV5:
    number: int
    title: str
    chapter_type: ChapterTypeV5
    data_sources: list[str]
    required: bool
    sub_chapters: Optional[list["ChapterV5"]] = None
    required_fields: Optional[list[str]] = None
    citation_required: bool = True


REPORT_STRUCTURE_V5: list[ChapterV5] = [
    ChapterV5(
        number=1,
        title="执行摘要",
        chapter_type=ChapterTypeV5.EXECUTIVE_SUMMARY,
        data_sources=["综合"],
        required=True,
        required_fields=["核心发现", "BE关键考量"],
        citation_required=False,
    ),
    ChapterV5(
        number=2,
        title="NMPA参比制剂解析",
        chapter_type=ChapterTypeV5.REFERENCE_DRUG,
        data_sources=["cde_reflisted", "nmpa"],
        required=True,
        required_fields=["参比制剂信息", "剂型", "规格"],
    ),
    ChapterV5(
        number=3,
        title="CDE BE设计 × FDA PSG交叉验证",
        chapter_type=ChapterTypeV5.BE_DESIGN_VALIDATION,
        data_sources=["cde", "fda_guidance"],
        required=True,
        required_fields=["BE研究设计建议", "空腹餐后要求"],
    ),
    ChapterV5(
        number=4,
        title="全球获批情况",
        chapter_type=ChapterTypeV5.GLOBAL_APPROVAL,
        data_sources=["fda_drugs", "ema", "pmda", "nmpa"],
        required=True,
        required_fields=["FDA上市状态", "EMA上市状态"],
    ),
    ChapterV5(
        number=5,
        title="原研说明书深度解析",
        chapter_type=ChapterTypeV5.LABEL_DEEP_ANALYSIS,
        data_sources=["dailymed", "ema", "pmda"],
        required=True,
        required_fields=["适应症", "用法用量", "药代动力学参数"],
    ),
    ChapterV5(
        number=6,
        title="临床药理审评报告解析",
        chapter_type=ChapterTypeV5.CLINICAL_PHARM_REVIEW,
        data_sources=["fda_review", "ema", "pmda"],
        required=True,
        sub_chapters=[
            ChapterV5(
                number=61,
                title="FDA Review",
                chapter_type=ChapterTypeV5.CLINICAL_PHARM_REVIEW,
                data_sources=["fda_review"],
                required=True,
                required_fields=["PK参数表格"],
            ),
            ChapterV5(
                number=62,
                title="EMA EPAR",
                chapter_type=ChapterTypeV5.CLINICAL_PHARM_REVIEW,
                data_sources=["ema"],
                required=False,
                required_fields=["PK参数"],
            ),
            ChapterV5(
                number=63,
                title="PMDA IF文件",
                chapter_type=ChapterTypeV5.CLINICAL_PHARM_REVIEW,
                data_sources=["pmda"],
                required=False,
                required_fields=["PK参数"],
            ),
        ],
        required_fields=["PK参数表格"],
    ),
    ChapterV5(
        number=7,
        title="PubMed文献证据矩阵",
        chapter_type=ChapterTypeV5.LITERATURE_EVIDENCE,
        data_sources=["pubmed"],
        required=False,
        required_fields=["BCS分类", "个体内变异系数"],
    ),
    ChapterV5(
        number=8,
        title="中国BE试验登记汇总",
        chapter_type=ChapterTypeV5.BE_TRIAL_REGISTRY,
        data_sources=["cde"],
        required=False,
        required_fields=["试验登记号", "试验状态"],
    ),
    ChapterV5(
        number=9,
        title="多源对比与数据来源附录",
        chapter_type=ChapterTypeV5.CROSS_SOURCE_APPENDIX,
        data_sources=["综合"],
        required=True,
        required_fields=["引用来源列表"],
    ),
]


def get_chapter_by_number_v5(number: int) -> Optional[ChapterV5]:
    for chapter in REPORT_STRUCTURE_V5:
        if chapter.number == number:
            return chapter
        if chapter.sub_chapters:
            for sub in chapter.sub_chapters:
                if sub.number == number:
                    return sub
    return None


def get_required_chapters_v5() -> list[ChapterV5]:
    return [c for c in REPORT_STRUCTURE_V5 if c.required]


def validate_report_data_v5(data: dict) -> tuple[bool, list[str]]:
    missing = []
    for chapter in REPORT_STRUCTURE_V5:
        if not chapter.required:
            continue
        chapter_key = f"chapter_{chapter.number}"
        chapter_data = data.get(chapter_key, {})
        if chapter.required_fields:
            for field_name in chapter.required_fields:
                if not chapter_data.get(field_name):
                    missing.append(f"第{chapter.number}章: {field_name}")
    return len(missing) == 0, missing
