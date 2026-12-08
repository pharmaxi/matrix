"""
结构化报告生成模块

实现五步报告流程的第5步：基于LLM分析结果生成标准化Word/PDF报告

功能：
1. 读取LLM深度分析结果
2. 按标准模板生成结构化报告
3. 支持多种输出格式（Markdown、Word、PDF）
4. 包含完整章节：执行摘要、数据来源、质量评估、关键发现、建议措施
"""

import json
import logging
import config
from typing import Optional, Dict, Any
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class ReportGenerator:
    """
    结构化报告生成器
    
    将LLM分析结果转换为标准格式的专业报告。
    """

    def __init__(self):
        self.output_base = Path("output/reports")
        self.output_base.mkdir(parents=True, exist_ok=True)

    def generate_report(self, drug_name: str, llm_analysis: Dict[str, Any], 
                        format_type: str = "markdown") -> Dict[str, Any]:
        """
        生成结构化报告
        
        Args:
            drug_name: 药品名称
            llm_analysis: LLM管道的分析结果（来自llm_pipeline.py）
            format_type: 输出格式 ("markdown", "word", "pdf")
            
        Returns:
            {
                "status": "success",
                "report_path": str,
                "format": str,
                "generated_at": str,
                "sections_count": int
            }
        """
        logger.info(f"[Report-Gen] 开始生成{format_type}报告: {drug_name}")
        
        # 构建报告内容（标准章节结构）
        report_content = self._build_standard_report(drug_name, llm_analysis)
        
        # 根据格式类型保存文件
        if format_type == "markdown":
            output_path = self._save_markdown_report(drug_name, report_content)
        elif format_type == "word":
            output_path = self._save_word_report(drug_name, report_content)
        elif format_type == "pdf":
            output_path = self._save_pdf_report(drug_name, report_content)
        else:
            raise ValueError(f"不支持的报告格式: {format_type}")
        
        result = {
            "status": "success",
            "drug_name": drug_name,
            "report_path": str(output_path),
            "format": format_type,
            "generated_at": datetime.now().isoformat(),
            "sections_count": len(report_content.get("sections", [])),
            "template_version": "1.0",
        }
        
        logger.info(f"[Report-Gen] ✓ 报告生成完成: {output_path}")
        return result

    def _build_standard_report(self, drug_name: str, analysis: Dict) -> Dict[str, Any]:
        """构建标准报告结构"""
        
        sections = [
            {
                "id": "executive_summary",
                "title": "执行摘要 (Executive Summary)",
                "content": self._generate_executive_summary(drug_name, analysis),
                "order": 1,
            },
            {
                "id": "data_sources_overview",
                "title": "数据来源概览 (Data Sources Overview)",
                "content": self._generate_data_sources_section(analysis),
                "order": 2,
            },
            {
                "id": "quality_assessment",
                "title": "质量评估总览 (Quality Assessment Overview)",
                "content": self._generate_quality_section(analysis),
                "order": 3,
            },
            {
                "id": "key_findings",
                "title": "关键发现 (Key Findings)",
                "content": self._generate_findings_section(analysis),
                "order": 4,
            },
            {
                "id": "cross_source_analysis",
                "title": "跨数据源对比分析 (Cross-Source Analysis)",
                "content": self._generate_cross_source_section(analysis),
                "order": 5,
            },
            {
                "id": "recommendations",
                "title": "建议措施 (Recommendations)",
                "content": self._generate_recommendations_section(analysis),
                "order": 6,
            },
            {
                "id": "appendix",
                "title": "附录 (Appendix)",
                "content": self._generate_appendix(analysis),
                "order": 7,
            },
        ]
        
        return {
            "report_title": f"医药情报分析报告 - {drug_name}",
            "drug_name": drug_name,
            "generated_at": datetime.now().strftime("%Y年%m月日 %H:%M"),
            "generated_by": f"PharmaIntel Intelligence System v{config.VERSION}",
            "sections": sections,
            "metadata": {
                "total_sections": len(sections),
                "analysis_timestamp": analysis.get("analysis_timestamp", ""),
                "pipeline_version": analysis.get("pipeline_version", ""),
                "quality_mode": analysis.get("_meta", {}).get("quality_priority_mode", True),
            }
        }

    def _generate_executive_summary(self, drug_name: str, analysis: Dict) -> str:
        """生成执行摘要"""
        quality = analysis.get("quality_assessment", {})
        cross_analysis = analysis.get("cross_source_analysis", {})
        findings = analysis.get("key_findings", [])
        
        summary_lines = [
            f"## 执行摘要\n",
            f"**药品名称**: {drug_name}\n",
            f"**综合质量评分**: {quality.get('overall_score', 'N/A')}/100 ({quality.get('grade', 'N/A')})\n",
            f"**数据源覆盖**: {cross_analysis.get('sources_with_product_data', 0)}/{cross_analysis.get('total_sources_analyzed', 0)} 个数据源\n",
            f"\n### 核心发现\n",
        ]
        
        for i, finding in enumerate(findings[:5], 1):
            priority_icon = {"high": "🔴", "medium": "🟡", "critical": "⛔"}.get(
                finding.get("priority", ""), "📋"
            )
            summary_lines.append(f"{i}. {priority_icon} **{finding.get('category', '')}**: {finding.get('finding', '')}\n")
            if finding.get("significance"):
                summary_lines.append(f"   > {finding['significance']}\n")
        
        summary_lines.extend([
            f"\n### 总体评价\n",
            f"本报告对药品 **{drug_name}** 进行了全面的多源数据分析，",
            f"整合了来自 {cross_analysis.get('total_sources_analyzed', 0)} 个权威数据源的信息。\n",
            f"数据质量评级为 **{quality.get('grade', 'N/A')}**，",
            f"表明{'数据质量优秀，适合用于决策参考' if quality.get('overall_score', 0) >= 80 else '数据质量良好，但建议补充部分数据'}。\n"
        ])
        
        return "".join(summary_lines)

    def _generate_data_sources_section(self, analysis: Dict) -> str:
        """生成数据来源章节"""
        sources_summary = analysis.get("data_sources_summary", {})
        cross_analysis = analysis.get("cross_source_analysis", {})
        
        lines = [
            f"## 数据来源概览\n",
            f"\n### 统计信息\n",
            f"- **总数据源数**: {sources_summary.get('total_sources_found', 0)}\n",
            f"- **有数据的源**: {len(sources_summary.get('sources_with_data', []))}\n",
            f"- **总数据量**: {sources_summary.get('total_data_size_kb', 0):.1f} KB\n",
            f"- **产品记录总数**: {cross_analysis.get('total_product_records', 0)}\n",
            f"\n### 数据源列表\n",
            f"| 序号 | 数据源 | 状态 | 数据大小 |\n",
            f"|------|--------|------|----------|\n",
        ]
        
        sources_with_data = sources_summary.get("sources_with_data", [])
        for i, source_key in enumerate(sorted(sources_with_data), 1):
            display_names = {
                "01_cde_reflisted": "CDE参比制剂目录",
                "02_fda_drugs": "FDA药品数据库",
                "03_fda_guidance": "FDA指南文档",
                "04_cde_trials": "CDE临床试验公示",
                "05_ema": "EMA欧洲药品",
                "06_pmda": "PMDA日本药品",
                "07_nmpa": "NMPA中国药品",
                "08_fda_review": "FDA审评报告",
                "09_cde_yzxpj": "CDE一致性评价",
                "10_pubmed": "PubMed文献数据",
                "11_dailymed": "DailyMed说明书",
                "12_ich_m13a": "ICH M13A指南",
            }
            
            name = display_names.get(source_key, source_key)
            size_kb = "✅ 有数据"  # 简化显示
            
            lines.append(f"| {i} | {name} | ✅ 成功 | {size_kb} |\n")
        
        return "".join(lines)

    def _generate_quality_section(self, analysis: Dict) -> str:
        """生成质量评估章节"""
        quality = analysis.get("quality_assessment", {})
        consistency = analysis.get("consistency_validation", {})
        dimensions = quality.get("dimension_scores", {})
        
        lines = [
            f"## 质量评估总览\n",
            f"\n### 综合评分\n",
            f"- **总分**: **{quality.get('overall_score', 'N/A')}/100**\n",
            f"- **等级**: **{quality.get('grade', 'N/A')}**\n",
            f"- **置信度**: {quality.get('confidence_level', 'N/A')}\n",
            f"\n### 各维度得分\n",
            f"| 维度 | 得分 | 权重 | 加权分 |\n",
            f"|------|------|------|--------|\n",
        ]
        
        weights = quality.get("weights_used", {})
        for dim, score in dimensions.items():
            weight = weights.get(dim, 0)
            weighted = round(score * weight / 100, 1)
            dim_display = {
                "completeness": "完整性",
                "accuracy": "准确性",
                "consistency": "一致性",
                "timeliness": "时效性",
                "coverage": "覆盖度",
            }.get(dim, dim)
            
            lines.append(f"| {dim_display} | {score:.1f}% | {weight*100:.0f}% | {weighted:.1f} |\n")
        
        lines.extend([
            f"\n### 一致性验证\n",
            f"- **总体状态**: {'✅ 通过' if consistency.get('overall_status') == 'passed' else '⚠️ 需要审查'}\n",
            f"- **通过检查数**: {consistency.get('passed_checks', 0)}/{consistency.get('total_checks', 0)}\n",
        ])
        
        checks = consistency.get("validation_checks", [])
        for check in checks:
            status_icon = "✅" if check["status"] == "pass" else "⚠️"
            lines.append(f"- {status_icon} **{check['check_type']}**: {check.get('score', 'N/A')}\n")
        
        return "".join(lines)

    def _generate_findings_section(self, analysis: Dict) -> str:
        """生成关键发现章节"""
        findings = analysis.get("key_findings", [])
        
        lines = [
            f"## 关键发现\n",
            f"\n共发现 **{len(findings)}** 条关键信息：\n\n"
        ]
        
        for i, finding in enumerate(findings, 1):
            priority_badge = {
                "critical": "🔴 **严重**",
                "high": "🟠 **重要**",
                "medium": "🟡 **一般**",
                "low": "🟢 **提示**",
            }.get(finding.get("priority", ""), "📋")
            
            lines.extend([
                f"### 发现 #{i}: {priority_badge}\n",
                f"**类别**: {finding.get('category', 'N/A')}\n\n",
                f"{finding.get('finding', 'N/A')}\n\n",
                f"> **意义**: {finding.get('significance', 'N/A')}\n\n",
                f"> **相关数据源**: {', '.join(finding.get('sources', []))}\n\n",
                "---\n\n"
            ])
        
        return "".join(lines)

    def _generate_cross_source_section(self, analysis: Dict) -> str:
        """生成跨数据源对比分析章节"""
        cross_analysis = analysis.get("cross_source_analysis", {})
        overlap = cross_analysis.get("source_overlap_analysis", {})
        
        lines = [
            f"## 跨数据源对比分析\n",
            f"\n### 分析统计\n",
            f"- **分析的数据源数量**: {cross_analysis.get('total_sources_analyzed', 0)}\n",
            f"- **包含产品数据的数据源**: {cross_analysis.get('sources_with_product_data', 0)}\n",
            f"- **总产品记录数**: {cross_analysis.get('total_product_records', 0)}\n",
            f"- **覆盖率**: {cross_analysis.get('coverage_percentage', 0):.1f}%\n",
            f"\n### 主要对比维度\n",
        ]
        
        # FDA vs EMA 对比
        fda_ema = overlap.get("fda_vs_ema", {})
        lines.append(f"#### FDA vs EMA\n")
        lines.append(f"- FDA数据可用: {'✅ 是' if fda_ema.get('02_fda_drugs_available') else '❌ 否'}\n")
        lines.append(f"- EMA数据可用: {'✅ 是' if fda_ema.get('05_ema_available') else '❌ 否'}\n")
        lines.append(f"- 可进行对比: {'✅ 是' if fda_ema.get('both_available') else '❌ 否'}\n\n")
        
        # CDE vs NMPA 对比
        cde_nmpa = overlap.get("cde_vs_nmpa", {})
        lines.append(f"#### CDE vs NMPA\n")
        lines.append(f"- CDE参比数据可用: {'✅ 是' if cde_nmpa.get('01_cde_reflisted_available') else '❌ 否'}\n")
        lines.append(f"- NMPA数据可用: {'✅ 是' if cde_nmpa.get('07_nmpa_available') else '❌ 否'}\n")
        lines.append(f"- 可进行对比: {'✅ 是' if cde_nmpa.get('both_available') else '❌ 否'}\n\n")
        
        lines.append(f"### 分析结论\n")
        lines.append(f"{cross_analysis.get('notes', '暂无详细分析结论')}\n")
        
        return "".join(lines)

    def _generate_recommendations_section(self, analysis: Dict) -> str:
        """生成建议措施章节"""
        recommendations = analysis.get("recommendations", [])
        
        lines = [
            f"## 建议措施\n",
            f"\n基于以上分析，提出以下建议：\n\n"
        ]
        
        # 按优先级分组
        high_priority = [r for r in recommendations if r.get("priority") == "high"]
        medium_priority = [r for r in recommendations if r.get("priority") == "medium"]
        low_priority = [r for r in recommendations if r.get("priority") == "low"]
        
        if high_priority:
            lines.append("### 🔴 高优先级建议\n")
            for rec in high_priority:
                lines.append(f"1. **[{rec.get('category', '')}]** {rec.get('recommendation', '')}\n")
                lines.append(f"   - 工作量: {rec.get('effort', 'N/A')}\n   - 可执行性: {'是' if rec.get('actionable') else '否'}\n\n")
        
        if medium_priority:
            lines.append("### 🟡 中优先级建议\n")
            for rec in medium_priority:
                lines.append(f"1. **[{rec.get('category', '')}]** {rec.get('recommendation', '')}\n\n")
        
        if low_priority:
            lines.append("### 🟢 低优先级建议\n")
            for rec in low_priority:
                lines.append(f"1. {rec.get('recommendation', '')}\n\n")
        
        if not recommendations:
            lines.append("> 当前数据质量良好，无需特别建议。建议定期更新以保持数据时效性。\n")
        
        return "".join(lines)

    def _generate_appendix(self, analysis: Dict) -> str:
        """生成附录"""
        meta = analysis.get("metadata", {})
        
        lines = [
            f"## 附录\n",
            f"\n### 技术细节\n",
            f"- **分析方法**: {meta.get('methodology', 'N/A')}\n",
            f"- **质量模式**: {'高精度模式' if meta.get('quality_mode') else '标准模式'}\n",
            f"- **管道版本**: {meta.get('pipeline_version', 'N/A')}\n",
            f"- **分析时间戳**: {meta.get('analysis_timestamp', 'N/A')}\n",
            f"\n### 免责声明\n",
            f"本报告由 PharmaIntel 智能系统自动生成，数据来源于各监管机构官方网站。",
            f"报告内容仅供研究参考，不构成医疗或法律建议。",
            f"使用本报告前请核实最新数据并咨询专业人士。\n",
            f"\n---\n",
            f"*报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n",
            f"*Powered by PharmaIntel Intelligence System v{config.VERSION}*\n"
        ]
        
        return "".join(lines)

    def _save_markdown_report(self, drug_name: str, content: Dict) -> Path:
        """保存为Markdown格式"""
        safe_name = drug_name.replace(" ", "_").replace("/", "_")
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{safe_name}_report_{timestamp}.md"
        output_path = self.output_base / filename
        
        # 构建完整的Markdown文档
        md_content = f"# {content['report_title']}\n\n"
        md_content += f"**生成时间**: {content['generated_at']}\n"
        md_content += f"**生成系统**: {content['generated_by']}\n\n"
        md_content += "---\n\n"
        
        for section in content.get("sections", []):
            md_content += section.get("content", "")
            md_content += "\n\n"
        
        output_path.write_text(md_content, encoding='utf-8')
        return output_path

    def _save_word_report(self, drug_name: str, content: Dict) -> Path:
        """保存为Word格式（需要python-docx库）"""
        try:
            from docx import Document
            from docx.shared import Inches, Pt
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            
            safe_name = drug_name.replace(" ", "_").replace("/", "_")
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{safe_name}_report_{timestamp}.docx"
            output_path = self.output_base / filename
            
            doc = Document()
            
            # 标题
            title = doc.add_heading(content['report_title'], 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # 元信息
            doc.add_paragraph(f"生成时间: {content['generated_at']}")
            doc.add_paragraph(f"生成系统: {content['generated_by']}")
            doc.add_paragraph("---")
            
            # 各章节
            for section in content.get("sections", []):
                doc.add_heading(section.get("title", ""), level=1)
                
                # 将Markdown内容转换为简单文本段落
                section_text = section.get("content", "")
                paragraphs = section_text.split("\n\n")
                
                for para_text in paragraphs:
                    if para_text.strip():
                        # 简单处理Markdown格式
                        clean_text = para_text.replace("**", "").replace("*", "")
                        clean_text = clean_text.replace("#", "").replace("`", "")
                        
                        if clean_text.startswith("- "):
                            # 列表项
                            p = doc.add_paragraph(clean_text[2:], style='List Bullet')
                        elif clean_text.startswith("|"):
                            # 表格行（简化处理，跳过表头）
                            continue
                        elif clean_text.startswith("---"):
                            # 分隔线
                            doc.add_paragraph("─" * 50)
                        else:
                            doc.add_paragraph(clean_text)
            
            doc.save(str(output_path))
            return output_path
            
        except ImportError:
            logger.warning("[Report-Gen] python-docx未安装，降级为Markdown格式")
            return self._save_markdown_report(drug_name, content)

    def _save_pdf_report(self, drug_name: str, content: Dict) -> Path:
        """保存为PDF格式（需要额外库支持）"""
        try:
            # 先尝试生成Word，然后转换为PDF
            word_path = self._save_word_report(drug_name, content)
            
            # 使用LibreOffice转换（如果可用）或其他方法
            import subprocess
            pdf_output = word_path.with_suffix('.pdf')
            
            try:
                subprocess.run([
                    'soffice', '--headless', '--convert-to', 'pdf',
                    '--outdir', str(word_path.parent),
                    str(word_path)
                ], check=True, capture_output=True)
                
                if pdf_output.exists():
                    return pdf_output
            except Exception as e:
                logger.warning(f"[Report-Gen] PDF转换失败: {e}")
            
            # 如果转换失败，返回Word版本路径
            return word_path
            
        except Exception as e:
            logger.error(f"[Report-Gen] PDF生成失败: {e}")
            # 最终降级到Markdown
            return self._save_markdown_report(drug_name, content)


# 便捷函数
def generate_full_report(drug_name: str, format_type: str = "markdown") -> Dict[str, Any]:
    """
    一键生成完整报告的便捷函数
    
    自动执行LLM分析和报告生成的完整流程。
    
    Args:
        drug_name: 药品名称
        format_type: 输出格式 ("markdown", "word", "pdf")
        
    Returns:
        报告生成结果字典
    """
    from .llm_pipeline import get_llm_pipeline
    
    pipeline = get_llm_pipeline()
    generator = ReportGenerator()
    
    # Step 1: LLM分析
    analysis_result = pipeline.analyze_drug(drug_name)
    
    # Step 2: 生成报告
    report_result = generator.generate_report(drug_name, analysis_result, format_type)
    
    return {
        "analysis": analysis_result,
        "report": report_result,
        "status": "completed"
    }
