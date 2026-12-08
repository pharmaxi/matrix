"""
诊断报告生成器

功能：
1. 收集流水线各阶段的错误、指标和工作流步骤信息
2. 生成结构化的Markdown格式诊断报告
3. 自动计算质量评分和改进建议
4. 支持自定义输出目录和报告模板

报告结构：
1. 报告头（标题、时间、摘要）
2. 错误详情表
3. 质量进展指标
4. 工作流步骤执行记录
5. 改进建议
6. 附录统计
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from logging_config import get_logger

logger = get_logger(__name__)


class DiagnosticReporter:
    """
    诊断报告生成器

    将质量控制流水线的执行结果汇总为结构化诊断报告，
    用于问题追踪、质量审计和持续改进分析。

    使用示例：
        reporter = DiagnosticReporter(output_dir="./reports/diagnostics")

        report_path = reporter.generate_report(
            title="阿托伐他汀 - 数据质量诊断",
            errors=[{"step": "EMA", "error_type": "timeout", "message": "..."}],
            metrics={"completeness": 0.85, "accuracy": 0.92},
            workflow_steps=[
                {"step": "FDA", "status": "passed", "duration": 2.3},
                {"step": "EMA", "status": "failed", "duration": 30.0},
            ],
            recommendations=["建议增加EMA超时时间"],
        )
        print(f"报告已生成: {report_path}")
    """

    def __init__(self, output_dir: Path | str | None = None):
        """
        初始化诊断报告生成器

        Args:
            output_dir: 输出目录路径，默认为 .trae/specs/.../reviews 目录
        """
        if output_dir is None:
            self.output_dir = Path(
                ".trae/specs/datasource-workflow-implementation/reviews"
            )
        else:
            self.output_dir = Path(output_dir)

        self.output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(
            "诊断报告生成器初始化完成",
            extra={"output_dir": str(self.output_dir)}
        )

    def generate_report(
        self,
        title: str,
        errors: List[Dict[str, Any]],
        metrics: Dict[str, Any],
        workflow_steps: List[Dict[str, Any]],
        recommendations: List[str] | None = None,
    ) -> Path:
        """
        生成结构化诊断报告（Markdown格式）

        报告包含以下部分：
        - 标题和时间戳元数据
        - 执行摘要（错误数、整体评分）
        - 详细错误列表（表格形式）
        - 质量进展指标仪表盘
        - 工作流步骤执行时序
        - 自动生成的改进建议
        - 统计附录

        Args:
            title: 报告标题（如"阿托伐他汀_20260404_093000_诊断报告"）
            errors: 错误列表，每项包含：
                - step: 发生错误的阶段名称
                - error_type: 错误类型分类
                - message: 错误描述
                - timestamp: 错误发生时间（可选）
                - severity: 严重程度 critical/major/minor（可选）
            metrics: 进展指标字典，支持的标准键名：
                - completeness: 完整性评分 (0-1)
                - accuracy: 准确性评分 (0-1)
                - coverage: 覆盖率评分 (0-1)
                - timeliness: 及时性评分 (0-1)
                也支持任意自定义键值对
            workflow_steps: 工作流步骤详情列表，每项包含：
                - step: 步骤名称
                - status: 执行状态 passed/failed/warning/skipped
                - duration: 执行耗时（秒）
                - detail: 额外说明（可选）
            recommendations: 改进建议列表（可选，不提供则自动生成）

        Returns:
            生成的报告文件路径（Path对象）
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_filename = f"diagnostic_{timestamp}.md"
        report_path = self.output_dir / report_filename

        content = self._build_markdown_report(
            title=title,
            errors=errors,
            metrics=metrics,
            workflow_steps=workflow_steps,
            recommendations=recommendations,
        )

        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(content)

        logger.info(
            f"诊断报告已生成: {report_path}",
            extra={
                "report_path": str(report_path),
                "error_count": len(errors),
                "steps_count": len(workflow_steps),
                "file_size_bytes": len(content.encode('utf-8')),
            }
        )

        return report_path

    def _build_markdown_report(
        self,
        title: str,
        errors: List[Dict],
        metrics: Dict,
        workflow_steps: List[Dict],
        recommendations: List[str] | None,
    ) -> str:
        """构建完整的Markdown报告内容"""
        lines = []
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        auto_recommendations = (
            recommendations if recommendations
            else self._generate_auto_recommendations(errors, metrics, workflow_steps)
        )

        overall_score = self._calculate_overall_score(metrics)

        lines.append("# 📋 诊断报告")
        lines.append("")
        lines.append(f"**标题**: {title}")
        lines.append(f"**生成时间**: {now}")
        lines.append(f"**整体评分**: {self._score_display(overall_score)}")
        lines.append(f"**错误总数**: {len(errors)}")
        lines.append(f"**工作流步骤**: {len(workflow_steps)}")
        lines.append("")
        lines.append("---")
        lines.append("")

        lines.append("## 📊 执行摘要")
        lines.append("")

        if not errors:
            lines.append("> ✅ **未检测到错误**，所有检查项均通过。")
        else:
            critical_errors = [e for e in errors if e.get('severity') == 'critical']
            major_errors = [e for e in errors if e.get('severity') == 'major']
            minor_errors = [e for e in errors if e.get('severity') == 'minor']
            other_errors = [
                e for e in errors
                if e.get('severity') not in ('critical', 'major', 'minor')
            ]

            summary_parts = []
            if critical_errors:
                summary_parts.append(f"🔴 **严重错误**: {len(critical_errors)} 个")
            if major_errors:
                summary_parts.append(f"🟠 **重要错误**: {len(major_errors)} 个")
            if minor_errors:
                summary_parts.append(f"🟡 **轻微问题**: {len(minor_errors)} 个")
            if other_errors:
                summary_parts.append(f"⚪ **其他问题**: {len(other_errors)} 个")

            lines.append("本次执行中发现以下问题：")
            lines.append("")
            for part in summary_parts:
                lines.append(f"- {part}")
            lines.append("")

        passed_steps = sum(1 for s in workflow_steps if s.get('status') == 'passed')
        failed_steps = sum(1 for s in workflow_steps if s.get('status') == 'failed')

        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 通过步骤 | {passed_steps}/{len(workflow_steps)} |")
        lines.append(f"| 失败步骤 | {failed_steps} |")
        lines.append(f"| 整体评分 | {overall_score:.1%} |")
        lines.append("")

        lines.append("## ❌ 错误详情")
        lines.append("")

        if not errors:
            lines.append("*无错误记录*")
        else:
            lines.append("| # | 阶段 | 错误类型 | 严重程度 | 描述 | 时间 |")
            lines.append("|---|------|---------|---------|------|------|")

            for i, err in enumerate(errors, 1):
                severity_icon = {
                    "critical": "🔴",
                    "major": "🟠",
                    "minor": "🟡",
                    "info": "🔵",
                }.get(err.get('severity', ''), "⚪")

                lines.append(
                    f"| {i} "
                    f"| {err.get('step', 'N/A')} "
                    f"| {err.get('error_type', 'unknown')} "
                    f"| {severity_icon} {err.get('severity', 'N/A')} "
                    f"| {self._escape_table_cell(err.get('message', ''))[:80]} "
                    f"| {err.get('timestamp', '-')[:19]} |"
                )

        lines.append("")
        lines.append("## 📈 质量进展指标")
        lines.append("")

        standard_metrics = ['completeness', 'accuracy', 'coverage', 'timeliness']
        display_names = {
            'completeness': '完整性',
            'accuracy': '准确性',
            'coverage': '覆盖率',
            'timeliness': '及时性',
        }

        lines.append("| 指标 | 数值 | 状态 |")
        lines.append("|------|------|------|")

        for key in standard_metrics:
            value = metrics.get(key)
            if value is not None:
                try:
                    numeric_val = float(value)
                    status_icon = self._metric_status_icon(numeric_val)
                    display_name = display_names.get(key, key)
                    lines.append(
                        f"| {display_name} "
                        f"| {numeric_val:.1%} "
                        f"| {status_icon} |"
                    )
                except (ValueError, TypeError):
                    lines.append(f"| {key} | {value} | ⚪ |")

        for key, value in metrics.items():
            if key not in standard_metrics:
                lines.append(f"| {key} | {value} | — |")

        lines.append("")

        lines.append("## 🔧 工作流步骤执行记录")
        lines.append("")

        total_duration = sum(
            float(s.get('duration', 0) or 0) for s in workflow_steps
        )

        lines.append(f"| 步骤 | 状态 | 耗时(秒) | 占比 | 说明 |")
        lines.append(f"|------|------|---------|------|------|")

        for step in workflow_steps:
            status_icon = {
                "passed": "✅",
                "failed": "❌",
                "warning": "⚠️",
                "skipped": "⏭️",
            }.get(step.get('status', ''), "❓")

            duration = float(step.get('duration', 0) or 0)
            pct = (duration / total_duration * 100) if total_duration > 0 else 0

            lines.append(
                f"| {step.get('step', 'N/A')} "
                f"| {status_icon} {step.get('status', '?')} "
                f"| {duration:.2f} "
                f"| {pct:.1f}% "
                f"| {self._escape_table_cell(step.get('detail', ''))[:50]} |"
            )

        lines.append(f"| **总计** | — | **{total_duration:.2f}** | **100%** | |")
        lines.append("")

        lines.append("## 💡 改进建议")
        lines.append("")

        if not auto_recommendations:
            lines.append("*当前无需改进建议*")
        else:
            for i, rec in enumerate(auto_recommendations, 1):
                lines.append(f"{i}. {rec}")
        lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("## 📎 附录：统计信息")
        lines.append("")

        error_types = {}
        for err in errors:
            etype = err.get('error_type', 'unknown')
            error_types[etype] = error_types.get(etype, 0) + 1

        steps_by_status = {}
        for s in workflow_steps:
            st = s.get('status', 'unknown')
            steps_by_status[st] = steps_by_status.get(st, 0) + 1

        lines.append("**错误类型分布:**")
        for etype, count in sorted(error_types.items(), key=lambda x: -x[1]):
            lines.append(f"- `{etype}`: {count} 次")
        if not error_types:
            lines.append("- （无错误）")
        lines.append("")

        lines.append("**步骤状态分布:**")
        for status, count in sorted(steps_by_status.items()):
            icon = {"passed": "✅", "failed": "❌", "warning": "⚠️", "skipped": "⏭️"}.get(status, "❓")
            lines.append(f"- {icon} `{status}`: {count} 步骤")
        lines.append("")

        lines.append("> **免责声明**: 本报告由 PharmaIntel 诊断模块自动生成。")
        lines.append("> 内容仅供参考，最终判定需结合人工审核。")
        lines.append("")
        lines.append(f"*报告生成引擎: DiagnosticReporter v1.0*")
        lines.append(f"*生成时间: {now}*")

        return "\n".join(lines)

    def _calculate_overall_score(self, metrics: Dict) -> float:
        """计算综合评分"""
        standard_keys = ['completeness', 'accuracy', 'coverage', 'timeliness']
        values = []

        for key in standard_keys:
            val = metrics.get(key)
            if val is not None:
                try:
                    values.append(float(val))
                except (ValueError, TypeError):
                    pass

        if not values:
            error_penalty = 0.1
            return max(0.0, 1.0 - error_penalty)

        return sum(values) / len(values)

    def _generate_auto_recommendations(
        self,
        errors: List[Dict],
        metrics: Dict,
        workflow_steps: List[Dict],
    ) -> List[str]:
        """自动生成改进建议"""
        recommendations = []

        if not errors and all(
            s.get('status') == 'passed' for s in workflow_steps
        ):
            recommendations.append("✅ 所有检查项通过，数据质量良好，暂无需改进")
            return recommendations

        error_type_map = {
            "timeout": "建议增加网络请求超时时间或启用重试机制",
            "connection_refused": "请检查目标服务是否可用，确认防火墙和网络配置",
            "schema_error": "数据结构不符合预期，建议更新Schema定义或检查数据源格式变更",
            "validation_failed": "数据验证失败，建议检查数据清洗规则和数据转换逻辑",
            "rate_limit": "触发速率限制，建议增加请求间隔或使用缓存策略",
            "auth_error": "认证失败，请检查API密钥或访问令牌的有效性",
            "not_found": "目标数据不存在，可能药品未在该数据库注册或ID有误",
            "parse_error": "解析失败，建议检查响应格式是否符合预期模板",
        }

        seen_error_types = set()
        for err in errors:
            etype = err.get('error_type', '')
            if etype and etype not in seen_error_types:
                suggestion = error_type_map.get(etype)
                if suggestion:
                    recommendations.append(suggestion)
                elif etype not in ('unknown', ''):
                    recommendations.append(
                        f"发现 [{etype}] 类型错误，建议排查对应阶段的处理逻辑"
                    )
                seen_error_types.add(etype)

        failed_steps = [s for s in workflow_steps if s.get('status') == 'failed']
        if len(failed_steps) >= 2:
            step_names = [s.get('step', '?') for s in failed_steps]
            recommendations.append(
                f"多个阶段失败 ({', '.join(step_names)})，"
                f"建议检查是否存在上游依赖或共性问题"
            )

        for key in ['completeness', 'accuracy']:
            val = metrics.get(key)
            if val is not None:
                try:
                    numeric_val = float(val)
                    if numeric_val < 0.7:
                        name = {'completeness': '完整性', 'accuracy': '准确性'}.get(key, key)
                        recommendations.append(
                            f"{name}评分偏低 ({numeric_val:.1%})，"
                            f"建议重点补充该维度数据并重新验证"
                        )
                except (ValueError, TypeError):
                    pass

        long_running = [
            s for s in workflow_steps
            if float(s.get('duration', 0) or 0) > 30
        ]
        if long_running:
            names = [s.get('step', '?') for s in long_running]
            recommendations.append(
                f"以下步骤耗时较长 ({', '.join(names)})，"
                f"建议优化查询逻辑或引入并行处理"
            )

        if not recommendations:
            recommendations.append("建议对失败步骤进行详细日志分析以定位根因")

        return recommendations

    @staticmethod
    def _score_display(score: float) -> str:
        """格式化评分显示"""
        if score >= 0.9:
            return f"**{score:.1%}** ✅ 优秀"
        elif score >= 0.7:
            return f"**{score:.1%}** ⚠️ 良好"
        elif score >= 0.5:
            return f"**{score:.1%}** 🟡 及格"
        else:
            return f"**{score:.1%}** ❌ 需改进"

    @staticmethod
    def _metric_status_icon(value: float) -> str:
        """根据指标值返回状态图标"""
        if value >= 0.9:
            return "✅ 优秀"
        elif value >= 0.7:
            return "⚠️ 良好"
        elif value >= 0.5:
            return "🟡 及格"
        else:
            return "❌ 需改进"

    @staticmethod
    def _escape_table_cell(text: str) -> str:
        """转义Markdown表格单元格中的特殊字符"""
        if not text:
            return ""
        return text.replace('|', '\\|').replace('\n', ' ')
