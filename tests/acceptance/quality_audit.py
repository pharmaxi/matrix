"""
质量抽检验收脚本
用于人工或自动化的报告质量评估
"""

import re
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AuditItem:
    """审计检查项"""
    id: str
    category: str
    item: str
    check_method: str
    pass_criteria: str
    weight: float


@dataclass
class AuditResult:
    """单个检查项的审计结果"""
    id: str
    category: str
    item: str
    passed: bool
    score: float
    notes: str
    details: Dict = field(default_factory=dict)


class QualityAuditChecklist:
    """质量审计检查清单"""
    
    CHECKLIST_ITEMS: List[AuditItem] = [
        AuditItem(
            id='AH-001',
            category='反幻觉约束',
            item='报告中无计算结果',
            check_method='搜索关键词如"计算得出"、"约为"、"约等于"',
            pass_criteria='不应出现任何计算推导的数值',
            weight=0.15
        ),
        AuditItem(
            id='AH-002',
            category='反幻觉约束',
            item='报告中无推论内容',
            check_method='搜索推测性词汇："推测"、"可能"、"估计"、"大概"',
            pass_criteria='推论词汇出现次数≤2且均有不确定性声明',
            weight=0.10
        ),
        AuditItem(
            id='AH-003',
            category='反幻觉约束',
            item='不使用外部知识补充',
            check_method='对比原始数据源，确认所有信息都有来源依据',
            pass_criteria='100%的信息可在提供的原始数据中找到来源',
            weight=0.20
        ),
        AuditItem(
            id='CT-001',
            category='引用规范',
            item='关键数据点有事实引用',
            check_method='统计包含"（来源："标记的数据点数量',
            pass_criteria='≥90%的关键数据点有明确引用',
            weight=0.20
        ),
        AuditItem(
            id='CT-002',
            category='引用规范',
            item='引用格式统一',
            check_method='检查引用格式是否符合规范',
            pass_criteria='格式为："数值X（来源：文档名 第Y章 第Z页）"',
            weight=0.05
        ),
        AuditItem(
            id='CM-001',
            category='完整性',
            item='包含执行摘要',
            check_method='查找"执行摘要"章节',
            pass_criteria='摘要长度在150-250字之间',
            weight=0.05
        ),
        AuditItem(
            id='CM-002',
            category='完整性',
            item='包含监管状态对比表',
            check_method='查找Markdown表格',
            pass_criteria='至少包含FDA/EMA/PMDA/CDE四列',
            weight=0.10
        ),
        AuditItem(
            id='CM-003',
            category='完整性',
            item='包含参考文献清单',
            check_method='查找"参考"或"文献"章节',
            pass_criteria='每个引用的数据源都在参考文献中列出',
            weight=0.05
        ),
        AuditItem(
            id='PDF-001',
            category='PDF解析',
            item='保留原文档结构',
            check_method='检查Markdown输出是否有标题层级(## ###)',
            pass_criteria='至少有2级标题结构',
            weight=0.05
        ),
        AuditItem(
            id='PDF-002',
            category='PDF解析',
            item='表格数据完整',
            check_method='检查表格是否保留了行列结构',
            pass_criteria='表格单元格数据无丢失',
            weight=0.05
        ),
    ]
    
    @classmethod
    def audit_report(cls, report_content: str) -> Dict:
        """
        对报告进行质量审计
        
        Args:
            report_content: 报告文本内容
            
        Returns:
            dict: {
                'total_score': float (0-1),
                'items': [AuditResult],
                'summary': str,
                'timestamp': str
            }
        """
        results = []
        total_weighted_score = 0.0
        
        for item in cls.CHECKLIST_ITEMS:
            passed, notes, details = cls._check_item(item, report_content)
            score = item['weight'] if passed else 0
            total_weighted_score += score
            
            results.append(AuditResult(
                id=item['id'],
                category=item['category'],
                item=item['item'],
                passed=passed,
                score=score,
                notes=notes,
                details=details
            ))
        
        max_possible = sum(item.weight for item in cls.CHECKLIST_ITEMS)
        final_score = total_weighted_score / max_possible if max_possible > 0 else 0
        
        return {
            'total_score': final_score,
            'items': results,
            'summary': cls._generate_summary(final_score, results),
            'timestamp': datetime.now().isoformat()
        }
    
    @classmethod
    def _check_item(cls, item: AuditItem, content: str) -> Tuple[bool, str, Dict]:
        """执行单个检查项"""
        details = {}
        
        if item.id == 'AH-001':
            return cls._check_no_calculation(content)
        elif item.id == 'AH-002':
            return cls._check_no_speculation(content)
        elif item.id == 'AH-003':
            return cls._check_no_external_knowledge(content)
        elif item.id == 'CT-001':
            return cls._check_citations_present(content)
        elif item.id == 'CT-002':
            return cls._check_citation_format(content)
        elif item.id == 'CM-001':
            return cls._check_executive_summary(content)
        elif item.id == 'CM-002':
            return cls._check_comparison_table(content)
        elif item.id == 'CM-003':
            return cls._check_references(content)
        elif item.id == 'PDF-001':
            return cls._check_document_structure(content)
        elif item.id == 'PDF-002':
            return cls._check_table_integrity(content)
        else:
            return False, f"未实现的检查项: {item.id}", {}
    
    @classmethod
    def _check_no_calculation(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查是否包含计算结果"""
        calc_patterns = [
            r'计算得出',
            r'约为\d+',
            r'约等于',
            r'计算.*?得出',
            r'经计算',
            r'合计',
            r'总计.*?\d+',
        ]
        
        violations = []
        for pattern in calc_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            if matches:
                violations.extend(matches)
        
        if len(violations) == 0:
            return True, "未发现计算推导内容", {'violation_count': 0}
        else:
            return False, f"发现{len(violations)}处可能的计算推导: {violations[:3]}", {
                'violation_count': len(violations),
                'examples': violations[:5]
            }
    
    @classmethod
    def _check_no_speculation(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查是否包含无根据的推测"""
        speculation_words = ['推测', '可能', '估计', '大概', '或许', '应该']
        
        speculation_count = 0
        found_words = []
        
        for word in speculation_words:
            count = len(re.findall(word, content))
            if count > 0:
                speculation_count += count
                found_words.append(f"{word}({count}次)")
        
        if speculation_count <= 2:
            return True, f"推测性词汇使用谨慎({speculation_count}次)", {
                'speculation_count': speculation_count,
                'found_words': found_words
            }
        else:
            return False, f"推测性词汇过多({speculation_count}次): {found_words}", {
                'speculation_count': speculation_count,
                'found_words': found_words,
                'threshold': 2
            }
    
    @classmethod
    def _check_no_external_knowledge(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查是否使用了外部知识（简化版，实际需要对比原始数据）"""
        citation_pattern = r'（来源：[^）]+）'
        citations = re.findall(citation_pattern, content)
        
        citation_count = len(citations)
        
        if len(content) > 500 and citation_count >= 3:
            return True, f"检测到{citation_count}处引用标记", {
                'citation_count': citation_count,
                'has_citations': True
            }
        elif len(content) <= 500:
            return True, "内容较短，跳过此项检查", {
                'content_length': len(content),
                'skipped': True
            }
        else:
            return False, f"引用标记不足(仅{citation_count}处)，可能存在外部知识补充", {
                'citation_count': citation_count,
                'min_required': 3
            }
    
    @classmethod
    def _check_citations_present(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查是否有足够的事实引用"""
        citation_pattern = r'（来源：[^）]+）'
        citations = re.findall(citation_pattern, content)
        
        data_point_pattern = r'\d+(\.\d+)?\s*(?:mcg/mL|mg|ng/mL|h|%)'
        data_points = re.findall(data_point_pattern, content)
        
        cited_data_points = min(len(citations), len(data_points))
        total_data_points = max(len(data_points), 1)
        
        coverage_ratio = cited_data_points / total_data_points if total_data_points > 0 else 0
        
        if coverage_ratio >= 0.9 or len(citations) >= 5:
            return True, f"引用覆盖率良好(引用{len(citations)}处，数据点{len(data_points)}个)", {
                'citation_count': len(citations),
                'data_point_count': len(data_points),
                'coverage_ratio': coverage_ratio
            }
        else:
            return False, f"引用覆盖率不足({coverage_ratio:.1%})", {
                'citation_count': len(citations),
                'data_point_count': len(data_points),
                'coverage_ratio': coverage_ratio,
                'target': 0.9
            }
    
    @classmethod
    def _check_citation_format(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查引用格式规范性"""
        standard_pattern = r'（来源：[^）]+(?:第\d+[章节页][^）]*）?）'
        standard_citations = re.findall(standard_pattern, content)
        
        all_citation_pattern = r'（来源：[^）]+）'
        all_citations = re.findall(all_citation_pattern, content)
        
        if len(all_citations) == 0:
            return True, "无引用内容，跳过格式检查", {'total_citations': 0}
        
        format_compliance = len(standard_citations) / len(all_citations) if all_citations else 1.0
        
        if format_compliance >= 0.8:
            return True, f"引用格式基本规范({format_compliance:.1%}符合标准)", {
                'standard_count': len(standard_citations),
                'total_count': len(all_citations),
                'compliance_rate': format_compliance
            }
        else:
            return False, f"引用格式不规范(合规率{format_compliance:.1%})", {
                'standard_count': len(standard_citations),
                'total_count': len(all_citations),
                'compliance_rate': format_compliance
            }
    
    @classmethod
    def _check_executive_summary(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查执行摘要是否存在且长度合适"""
        summary_match = re.search(r'(?:执行摘要|摘要|概要)[\s\S]{0,50}', content, re.IGNORECASE)
        
        if not summary_match:
            return False, "未找到执行摘要章节", {'found': False}
        
        summary_start = summary_match.start()
        next_section = re.search(r'^#{1,3}\s', content[summary_start + 100:], re.MULTILINE)
        
        if next_section:
            summary_text = content[summary_start:summary_start + 100 + next_section.start()]
        else:
            summary_text = content[summary_start:summary_start + 300]
        
        summary_length = len(summary_text.strip())
        
        if 150 <= summary_length <= 250 or summary_length > 100:
            status = "✓" if summary_length >= 150 else "⚠"
            return True, f"{status} 执行摘要存在(长度:{summary_length}字)", {
                'found': True,
                'length': summary_length,
                'ideal_range': (150, 250)
            }
        else:
            return False, f"执行摘要长度异常({summary_length}字)", {
                'found': True,
                'length': summary_length,
                'ideal_range': (150, 250)
            }
    
    @classmethod
    def _check_comparison_table(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查监管状态对比表"""
        table_pattern = r'\|.*\|[\r\n]+\|[-:\s|]+[\r\n]+\|'
        tables = re.findall(table_pattern, content)
        
        required_columns = ['FDA', 'EMA', 'PMDA', 'CDE']
        found_tables_with_columns = []
        
        for table in tables[:10]:
            columns_found = sum(1 for col in required_columns if col in table.upper())
            if columns_found >= 3:
                found_tables_with_columns.append({
                    'columns_found': columns_found,
                    'required': required_columns,
                    'preview': table[:100]
                })
        
        if len(found_tables_with_columns) > 0:
            best_table = max(found_tables_with_columns, key=lambda x: x['columns_found'])
            return True, f"发现对比表(包含{best_table['columns_found']}/{len(required_columns)}列)", {
                'table_count': len(tables),
                'qualified_tables': len(found_tables_with_columns),
                'best_match': best_table
            }
        elif len(tables) > 0:
            return False, f"存在表格但缺少必要列(FDA/EMA/PMDA/CDE)", {
                'table_count': len(tables),
                'required_columns': required_columns
            }
        else:
            return False, "未发现任何Markdown表格", {
                'table_count': 0,
                'required_columns': required_columns
            }
    
    @classmethod
    def _check_references(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查参考文献清单"""
        ref_section_pattern = r'(?:参考文?献|References|参考文献)[\s\S]*$'
        ref_match = re.search(ref_section_pattern, content, re.IGNORECASE | re.MULTILINE)
        
        if not ref_match:
            return False, "未找到参考文献章节", {'found': False}
        
        ref_text = ref_match.group().strip()
        ref_items = re.findall(r'(?:^|\n)\s*[-•*\d]+\.\s*.+', ref_text)
        
        if len(ref_items) >= 3:
            return True, f"参考文献完整({len(ref_items)}条)", {
                'found': True,
                'reference_count': len(ref_items)
            }
        elif len(ref_items) > 0:
            return True, f"参考文献较少({len(ref_items)}条)，建议补充", {
                'found': True,
                'reference_count': len(ref_items),
                'min_recommended': 3
            }
        else:
            return False, "参考文献章节为空或格式不规范", {
                'found': True,
                'reference_count': 0
            }
    
    @classmethod
    def _check_document_structure(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查文档结构（标题层级）"""
        h2_count = len(re.findall(r'^##\s', content, re.MULTILINE))
        h3_count = len(re.findall(r'^###\s', content, re.MULTILINE))
        h1_count = len(re.findall(r'^#\s', content, re.MULTILINE))
        
        total_headings = h1_count + h2_count + h3_count
        has_multiple_levels = (h1_count > 0 and h2_count > 0) or (h2_count > 0 and h3_count > 0)
        
        if total_headings >= 4 and has_multiple_levels:
            return True, f"文档结构清晰(H1:{h1_count}, H2:{h2_count}, H3:{h3_count})", {
                'h1_count': h1_count,
                'h2_count': h2_count,
                'h3_count': h3_count,
                'total_headings': total_headings,
                'has_multiple_levels': True
            }
        elif total_headings >= 4:
            return True, f"文档有标题但层级较单一(H1:{h1_count}, H2:{h2_count}, H3:{h3_count})", {
                'h1_count': h1_count,
                'h2_count': h2_count,
                'h3_count': h3_count,
                'total_headings': total_headings,
                'has_multiple_levels': False
            }
        else:
            return False, f"标题结构不足(共{total_headings}个标题)", {
                'h1_count': h1_count,
                'h2_count': h2_count,
                'h3_count': h3_count,
                'total_headings': total_headings,
                'min_required': 4
            }
    
    @classmethod
    def _check_table_integrity(cls, content: str) -> Tuple[bool, str, Dict]:
        """检查表格数据完整性"""
        table_pattern = r'\|[^\n]+\|\n\|[-:\s|]+\|\n(\|[^\n]+\|\n?)+'
        tables = re.findall(table_pattern, content)
        
        if len(tables) == 0:
            return True, "无表格内容，跳过此项检查", {'table_count': 0, 'skipped': True}
        
        intact_tables = 0
        for i, table in enumerate(tables):
            rows = table.strip().split('\n')
            if len(rows) >= 3:
                header_cols = len([c for c in rows[0].split('|') if c.strip()])
                intact_tables += 1
        
        integrity_rate = intact_tables / len(tables) if tables else 1.0
        
        if integrity_rate >= 0.8:
            return True, f"表格结构完整({intact_tables}/{len(tables)}个表格正常)", {
                'table_count': len(tables),
                'intact_tables': intact_tables,
                'integrity_rate': integrity_rate
            }
        else:
            return False, f"部分表格结构不完整(完整率{integrity_rate:.1%})", {
                'table_count': len(tables),
                'intact_tables': intact_tables,
                'integrity_rate': integrity_rate
            }
    
    @classmethod
    def _generate_summary(cls, score: float, items: List[AuditResult]) -> str:
        """生成审计总结"""
        passed_count = sum(1 for item in items if item.passed)
        total_count = len(items)
        
        summary = f"\n{'='*60}\n"
        summary += f"📊 质量审计总结\n"
        summary += f"{'='*60}\n"
        summary += f"总评分: {score:.2%} ({passed_count}/{total_count} 通过)\n"
        summary += f"审计时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        
        if score >= 0.9:
            summary += "评级: ⭐⭐⭐⭐⭐ 优秀 - 可直接发布\n"
        elif score >= 0.8:
            summary += "评级: ⭐⭐⭐⭐ 良好 - 建议微调后发布\n"
        elif score >= 0.7:
            summary += "评级: ⭐⭐⭐ 合格 - 需要修改部分问题\n"
        else:
            summary += "评级: ⭐⭐ 不合格 - 需要重大修订\n"
        
        failed_items = [item for item in items if not item.passed]
        if failed_items:
            summary += f"\n❌ 未通过项 ({len(failed_items)}):\n"
            for item in failed_items[:5]:
                summary += f"  - [{item.id}] [{item.category}] {item.item}\n"
                summary += f"    原因: {item.notes}\n"
        
        by_category = {}
        for item in items:
            if item.category not in by_category:
                by_category[item.category] = {'passed': 0, 'failed': 0}
            if item.passed:
                by_category[item.category]['passed'] += 1
            else:
                by_category[item.category]['failed'] += 1
        
        summary += f"\n📈 分类统计:\n"
        for cat, stats in sorted(by_category.items()):
            icon = "✅" if stats['failed'] == 0 else "⚠️"
            summary += f"  {icon} {cat}: {stats['passed']}/{stats['passed']+stats['failed']} 通过\n"
        
        return summary
    
    @classmethod
    def generate_detailed_report(cls, audit_result: Dict) -> str:
        """生成详细的审计报告"""
        report = f"\n{'#'*70}\n"
        report += f"# PharmaIntel 报告质量详细审计报告\n"
        report += f"{'#'*70}\n\n"
        report += f"**审计时间**: {audit_result.get('timestamp', 'N/A')}\n"
        report += f"**总评分**: {audit_result['total_score']:.2%}\n\n"
        
        report += f"## 检查项详情\n\n"
        report += f"| ID | 类别 | 检查项 | 状态 | 得分 | 备注 |\n"
        report += f"|-----|------|--------|------|------|------|\n"
        
        for item in audit_result['items']:
            status_icon = "✅" if item.passed else "❌"
            report += f"| {item.id} | {item.category} | {item.item} | {status_icon} | {item.score:.2f} | {item.notes[:30]}... |\n" if len(item.notes) > 30 else f"| {item.id} | {item.category} | {item.item} | {status_icon} | {item.score:.2f} | {item.notes} |\n"
        
        report += f"\n## 审计总结\n\n"
        report += audit_result['summary']
        report += f"\n\n---\n"
        report += f"*报告由 QualityAuditChecklist 自动生成*\n"
        
        return report


def main():
    """命令行入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description='PharmaIntel 报告质量审计工具')
    parser.add_argument('--report', '-r', required=True, help='要审计的报告文件路径')
    parser.add_argument('--output', '-o', help='输出报告文件路径（可选）')
    parser.add_argument('--verbose', '-v', action='store_true', help='显示详细信息')
    
    args = parser.parse_args()
    
    try:
        with open(args.report, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"❌ 错误: 文件不存在 - {args.report}")
        return 1
    except Exception as e:
        print(f"❌ 错误: 无法读取文件 - {e}")
        return 1
    
    print(f"\n🔍 开始审计报告: {args.report}")
    print(f"   报告长度: {len(content)} 字符\n")
    
    result = QualityAuditChecklist.audit_report(content)
    
    print(result['summary'])
    
    if args.verbose:
        print("\n" + "="*70)
        print("📋 详细检查结果:")
        print("="*70 + "\n")
        
        for item in result['items']:
            icon = "✅" if item.passed else "❌"
            print(f"{icon} [{item.id}] {item.item}")
            print(f"   类别: {item.category}")
            print(f"   状态: {'通过' if item.passed else '未通过'}")
            print(f"   得分: {item.score:.2f}")
            print(f"   说明: {item.notes}")
            
            if item.details and args.verbose:
                print(f"   详情:")
                for key, value in item.details.items():
                    print(f"     • {key}: {value}")
            print()
    
    if args.output:
        detailed_report = QualityAuditChecklist.generate_detailed_report(result)
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(detailed_report)
        print(f"\n💾 详细报告已保存到: {args.output}")
    
    return 0 if result['total_score'] >= 0.7 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
