"""
tests/data_quality/report_generator.py
==================== 【测试报告生成器模块】====================
提供多格式测试报告生成功能，包括：
  - JSON 格式报告
  - HTML 格式报告（含图表可视化）
  - Markdown 格式报告

【设计原则】
  ✅ 支持多种输出格式
  ✅ 包含执行摘要和详细分析
  ✅ 支持打印友好输出
  ✅ 可扩展的报告模板
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from tests.data_quality.quality_metrics import DataQualityAssessor


def format_score(score: float) -> str:
    """
    格式化得分显示。

    Args:
        score: 得分值（0.0 - 1.0 或百分比）

    Returns:
        格式化后的得分字符串
    """
    if score <= 1.0:
        percentage = score * 100
    else:
        percentage = score
    return f"{percentage:.1f}%"


def get_status_emoji(passed: bool) -> str:
    """
    获取状态图标。

    Args:
        passed: 是否通过

    Returns:
        状态图标字符串
    """
    return "✅" if passed else "❌"


def calculate_overall_score(dimensions: Dict) -> float:
    """
    计算综合得分。

    Args:
        dimensions: 各维度评估结果字典

    Returns:
        综合得分（0.0 - 100.0）
    """
    if not dimensions:
        return 0.0

    weights = {
        "completeness": 0.20,
        "accuracy": 0.20,
        "consistency": 0.15,
        "validity": 0.20,
        "uniqueness": 0.15,
        "timeliness": 0.10
    }

    total_weight = 0.0
    weighted_sum = 0.0

    for dim_name, dim_data in dimensions.items():
        score = dim_data.get("score", 0)
        if score <= 1.0:
            score = score * 100
        weight = weights.get(dim_name, 0.1)
        weighted_sum += score * weight
        total_weight += weight

    return weighted_sum / total_weight if total_weight > 0 else 0.0


class QualityReportGenerator:
    """
    质量报告生成器。

    支持生成 JSON、HTML、Markdown 格式的数据质量测试报告。
    """

    def __init__(self, output_dir: Path = None):
        """
        初始化报告生成器。

        Args:
            output_dir: 报告输出目录，默认为当前目录下的 reports 文件夹
        """
        self.output_dir = output_dir or Path.cwd() / "reports"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.report_version = "1.0"

    def generate_json_report(self, results: Dict) -> Path:
        """
        生成 JSON 格式报告。

        Args:
            results: 评估结果字典

        Returns:
            生成的报告文件路径
        """
        report_data = self._build_report_structure(results)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.output_dir / f"quality_report_{timestamp}.json"

        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)

        return report_path

    def generate_html_report(self, results: Dict) -> Path:
        """
        生成 HTML 格式报告。

        Args:
            results: 评估结果字典

        Returns:
            生成的报告文件路径
        """
        report_data = self._build_report_structure(results)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.output_dir / f"quality_report_{timestamp}.html"

        html_content = self._render_html_report(report_data)

        with open(report_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return report_path

    def generate_markdown_report(self, results: Dict) -> Path:
        """
        生成 Markdown 格式报告。

        Args:
            results: 评估结果字典

        Returns:
            生成的报告文件路径
        """
        report_data = self._build_report_structure(results)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.output_dir / f"quality_report_{timestamp}.md"

        markdown_content = self._render_markdown_report(report_data)

        with open(report_path, "w", encoding="utf-8") as f:
            f.write(markdown_content)

        return report_path

    def generate_all_reports(self, results: Dict) -> Dict[str, Path]:
        """
        生成所有格式报告。

        Args:
            results: 评估结果字典

        Returns:
            包含各格式报告路径的字典
        """
        return {
            "json": self.generate_json_report(results),
            "html": self.generate_html_report(results),
            "markdown": self.generate_markdown_report(results)
        }

    def _build_report_structure(self, results: Dict) -> Dict:
        """
        构建报告数据结构。

        Args:
            results: 原始评估结果

        Returns:
            标准化的报告数据结构
        """
        dimensions = results.get("dimensions", {})
        overall_score = results.get("overall_score", calculate_overall_score(dimensions))

        if overall_score <= 1.0:
            overall_score = overall_score * 100

        summary = results.get("summary", {})
        total_tests = summary.get("total_dimensions", len(dimensions))
        passed_tests = summary.get("passed_dimensions", sum(1 for d in dimensions.values() if d.get("passed", False)))

        quality_dimensions = {}
        for dim_name, dim_data in dimensions.items():
            score = dim_data.get("score", 0)
            if score <= 1.0:
                score = score * 100
            quality_dimensions[dim_name] = {
                "score": round(score, 1),
                "passed": dim_data.get("passed", False),
                "threshold": dim_data.get("threshold", 0),
                "name": dim_data.get("name", dim_name)
            }

        datasource_status = self._extract_datasource_status(results)
        issues = self._extract_issues(results)
        recommendations = self._generate_recommendations(quality_dimensions, issues)

        return {
            "report_info": {
                "generated_at": datetime.now().isoformat(),
                "report_version": self.report_version
            },
            "executive_summary": {
                "overall_score": round(overall_score, 1),
                "total_tests": total_tests,
                "passed_tests": passed_tests,
                "failed_tests": total_tests - passed_tests,
                "pass_rate": round((passed_tests / total_tests * 100) if total_tests > 0 else 0, 1)
            },
            "quality_dimensions": quality_dimensions,
            "datasource_status": datasource_status,
            "issues": issues,
            "recommendations": recommendations
        }

    def _extract_datasource_status(self, results: Dict) -> List[Dict]:
        """
        提取数据源状态信息。

        Args:
            results: 评估结果

        Returns:
            数据源状态列表
        """
        datasource_status = []
        dimensions = results.get("dimensions", {})

        known_sources = ["ema", "fda_drugs", "pubmed", "dailymed", "pmda", "cde", "ich_m13a", "fda_guidance"]

        for source in known_sources:
            status = {
                "name": source.upper(),
                "status": "available",
                "last_check": datetime.now().isoformat()
            }

            for dim_name, dim_data in dimensions.items():
                details = dim_data.get("details", {})
                if source in str(details).lower():
                    status["status"] = "checked"

            datasource_status.append(status)

        return datasource_status

    def _extract_issues(self, results: Dict) -> List[Dict]:
        """
        提取问题列表。

        Args:
            results: 评估结果

        Returns:
            问题列表
        """
        issues = []
        dimensions = results.get("dimensions", {})

        for dim_name, dim_data in dimensions.items():
            if not dim_data.get("passed", True):
                details = dim_data.get("details", {})

                if "missing_details" in details:
                    for field, count in details["missing_details"].items():
                        issues.append({
                            "dimension": dim_name,
                            "type": "missing_data",
                            "field": field,
                            "count": count,
                            "severity": "medium" if count > 10 else "low",
                            "description": f"字段 '{field}' 有 {count} 条缺失记录"
                        })

                if "invalid_details" in details:
                    for field, invalid_list in details["invalid_details"].items():
                        issues.append({
                            "dimension": dim_name,
                            "type": "invalid_format",
                            "field": field,
                            "count": len(invalid_list),
                            "severity": "high" if len(invalid_list) > 5 else "medium",
                            "description": f"字段 '{field}' 有 {len(invalid_list)} 条格式错误"
                        })

                if "mismatch_details" in details:
                    for mismatch in details["mismatch_details"]:
                        issues.append({
                            "dimension": dim_name,
                            "type": "data_mismatch",
                            "field": mismatch.get("field", "unknown"),
                            "severity": "medium",
                            "description": f"字段 '{mismatch.get('field', 'unknown')}' 跨数据源不一致"
                        })

                if "violations" in details:
                    for violation in details["violations"][:5]:
                        issues.append({
                            "dimension": dim_name,
                            "type": "rule_violation",
                            "field": violation.get("field", "unknown"),
                            "severity": "medium",
                            "description": f"记录 {violation.get('record_index', '?')} 违反规则 '{violation.get('rule_type', 'unknown')}'"
                        })

                if "duplicate_keys" in details:
                    for dup in details["duplicate_keys"][:3]:
                        issues.append({
                            "dimension": dim_name,
                            "type": "duplicate_data",
                            "severity": "low",
                            "description": f"发现重复数据，键值 '{dup.get('key', '?')}' 出现 {dup.get('count', 0)} 次"
                        })

        return issues

    def _generate_recommendations(self, dimensions: Dict, issues: List[Dict]) -> List[Dict]:
        """
        生成改进建议。

        Args:
            dimensions: 质量维度数据
            issues: 问题列表

        Returns:
            建议列表
        """
        recommendations = []

        for dim_name, dim_data in dimensions.items():
            if not dim_data.get("passed", False):
                score = dim_data.get("score", 0)

                if dim_name == "completeness":
                    recommendations.append({
                        "priority": "high" if score < 80 else "medium",
                        "dimension": dim_name,
                        "recommendation": "检查必填字段的填充率，确保关键数据完整",
                        "action": "补充缺失数据或调整字段为可选"
                    })

                elif dim_name == "accuracy":
                    recommendations.append({
                        "priority": "high",
                        "dimension": dim_name,
                        "recommendation": "验证数据格式正确性，修正格式错误",
                        "action": "实施格式验证规则，清洗历史数据"
                    })

                elif dim_name == "consistency":
                    recommendations.append({
                        "priority": "medium",
                        "dimension": dim_name,
                        "recommendation": "对比跨数据源数据，解决不一致问题",
                        "action": "建立数据同步机制，统一数据标准"
                    })

                elif dim_name == "validity":
                    recommendations.append({
                        "priority": "high" if score < 85 else "medium",
                        "dimension": dim_name,
                        "recommendation": "验证数据是否符合业务规则",
                        "action": "更新业务规则或修正无效数据"
                    })

                elif dim_name == "uniqueness":
                    recommendations.append({
                        "priority": "medium",
                        "dimension": dim_name,
                        "recommendation": "清理重复数据，建立去重机制",
                        "action": "实施数据去重流程，设置唯一约束"
                    })

                elif dim_name == "timeliness":
                    recommendations.append({
                        "priority": "high",
                        "dimension": dim_name,
                        "recommendation": "更新过期数据，提高数据时效性",
                        "action": "建立定期更新机制，设置更新提醒"
                    })

        if not recommendations:
            recommendations.append({
                "priority": "low",
                "dimension": "general",
                "recommendation": "数据质量良好，建议持续监控",
                "action": "定期执行质量评估，保持数据质量水平"
            })

        return recommendations

    def _render_html_report(self, report_data: Dict) -> str:
        """
        渲染 HTML 报告。

        Args:
            report_data: 报告数据

        Returns:
            HTML 内容字符串
        """
        summary = report_data["executive_summary"]
        dimensions = report_data["quality_dimensions"]
        issues = report_data["issues"]
        recommendations = report_data["recommendations"]

        dimension_names = {
            "completeness": "完整性",
            "accuracy": "准确性",
            "consistency": "一致性",
            "validity": "有效性",
            "uniqueness": "唯一性",
            "timeliness": "及时性"
        }

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据质量测试报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            background-color: #f5f5f5;
            padding: 20px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }}
        .header h1 {{
            font-size: 28px;
            margin-bottom: 10px;
        }}
        .header .timestamp {{
            opacity: 0.9;
            font-size: 14px;
        }}
        .content {{
            padding: 30px;
        }}
        .section {{
            margin-bottom: 30px;
        }}
        .section-title {{
            font-size: 20px;
            color: #333;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .card {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
            text-align: center;
        }}
        .card.score {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }}
        .card .value {{
            font-size: 36px;
            font-weight: bold;
            margin-bottom: 5px;
        }}
        .card .label {{
            font-size: 14px;
            opacity: 0.8;
        }}
        .dimensions-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
        }}
        .dimension-card {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
            border-left: 4px solid #667eea;
        }}
        .dimension-card.failed {{
            border-left-color: #dc3545;
        }}
        .dimension-card.passed {{
            border-left-color: #28a745;
        }}
        .dimension-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }}
        .dimension-name {{
            font-weight: bold;
            font-size: 16px;
        }}
        .dimension-status {{
            font-size: 20px;
        }}
        .progress-bar {{
            background: #e9ecef;
            border-radius: 10px;
            height: 20px;
            overflow: hidden;
            margin-top: 10px;
        }}
        .progress-fill {{
            height: 100%;
            border-radius: 10px;
            transition: width 0.3s ease;
        }}
        .progress-fill.excellent {{
            background: linear-gradient(90deg, #28a745, #20c997);
        }}
        .progress-fill.good {{
            background: linear-gradient(90deg, #17a2b8, #20c997);
        }}
        .progress-fill.warning {{
            background: linear-gradient(90deg, #ffc107, #fd7e14);
        }}
        .progress-fill.danger {{
            background: linear-gradient(90deg, #dc3545, #c82333);
        }}
        .score-text {{
            text-align: right;
            font-size: 14px;
            margin-top: 5px;
            color: #666;
        }}
        .issues-table, .recommendations-table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
        }}
        .issues-table th, .issues-table td,
        .recommendations-table th, .recommendations-table td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #dee2e6;
        }}
        .issues-table th, .recommendations-table th {{
            background: #f8f9fa;
            font-weight: 600;
        }}
        .severity-high {{
            color: #dc3545;
            font-weight: bold;
        }}
        .severity-medium {{
            color: #ffc107;
        }}
        .severity-low {{
            color: #28a745;
        }}
        .priority-high {{
            color: #dc3545;
            font-weight: bold;
        }}
        .priority-medium {{
            color: #ffc107;
        }}
        .priority-low {{
            color: #28a745;
        }}
        .footer {{
            background: #f8f9fa;
            padding: 20px;
            text-align: center;
            color: #666;
            font-size: 14px;
        }}
        @media print {{
            body {{
                background: white;
                padding: 0;
            }}
            .container {{
                box-shadow: none;
            }}
            .section {{
                page-break-inside: avoid;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 数据质量测试报告</h1>
            <div class="timestamp">生成时间: {report_data['report_info']['generated_at']}</div>
        </div>

        <div class="content">
            <div class="section">
                <h2 class="section-title">执行摘要</h2>
                <div class="summary-cards">
                    <div class="card score">
                        <div class="value">{summary['overall_score']:.1f}%</div>
                        <div class="label">综合得分</div>
                    </div>
                    <div class="card">
                        <div class="value">{summary['total_tests']}</div>
                        <div class="label">总测试数</div>
                    </div>
                    <div class="card">
                        <div class="value" style="color: #28a745;">{summary['passed_tests']}</div>
                        <div class="label">通过测试</div>
                    </div>
                    <div class="card">
                        <div class="value" style="color: #dc3545;">{summary['failed_tests']}</div>
                        <div class="label">失败测试</div>
                    </div>
                    <div class="card">
                        <div class="value">{summary['pass_rate']:.1f}%</div>
                        <div class="label">通过率</div>
                    </div>
                </div>
            </div>

            <div class="section">
                <h2 class="section-title">质量维度分析</h2>
                <div class="dimensions-grid">
"""

        for dim_name, dim_data in dimensions.items():
            score = dim_data["score"]
            passed = dim_data["passed"]
            status_class = "passed" if passed else "failed"
            status_emoji = get_status_emoji(passed)

            if score >= 95:
                progress_class = "excellent"
            elif score >= 85:
                progress_class = "good"
            elif score >= 70:
                progress_class = "warning"
            else:
                progress_class = "danger"

            dim_display_name = dimension_names.get(dim_name, dim_data.get("name", dim_name))

            html += f"""
                    <div class="dimension-card {status_class}">
                        <div class="dimension-header">
                            <span class="dimension-name">{dim_display_name}</span>
                            <span class="dimension-status">{status_emoji}</span>
                        </div>
                        <div class="progress-bar">
                            <div class="progress-fill {progress_class}" style="width: {score}%;"></div>
                        </div>
                        <div class="score-text">得分: {score:.1f}%</div>
                    </div>
"""

        html += """
                </div>
            </div>
"""

        if issues:
            html += """
            <div class="section">
                <h2 class="section-title">发现的问题</h2>
                <table class="issues-table">
                    <thead>
                        <tr>
                            <th>维度</th>
                            <th>类型</th>
                            <th>字段</th>
                            <th>严重程度</th>
                            <th>描述</th>
                        </tr>
                    </thead>
                    <tbody>
"""
            for issue in issues[:20]:
                severity_class = f"severity-{issue.get('severity', 'low')}"
                html += f"""
                        <tr>
                            <td>{issue.get('dimension', '-')}</td>
                            <td>{issue.get('type', '-')}</td>
                            <td>{issue.get('field', '-')}</td>
                            <td class="{severity_class}">{issue.get('severity', '-').upper()}</td>
                            <td>{issue.get('description', '-')}</td>
                        </tr>
"""
            html += """
                    </tbody>
                </table>
            </div>
"""

        html += """
            <div class="section">
                <h2 class="section-title">改进建议</h2>
                <table class="recommendations-table">
                    <thead>
                        <tr>
                            <th>优先级</th>
                            <th>维度</th>
                            <th>建议</th>
                            <th>行动项</th>
                        </tr>
                    </thead>
                    <tbody>
"""
        for rec in recommendations:
            priority_class = f"priority-{rec.get('priority', 'low')}"
            html += f"""
                        <tr>
                            <td class="{priority_class}">{rec.get('priority', '-').upper()}</td>
                            <td>{rec.get('dimension', '-')}</td>
                            <td>{rec.get('recommendation', '-')}</td>
                            <td>{rec.get('action', '-')}</td>
                        </tr>
"""
        html += """
                    </tbody>
                </table>
            </div>
        </div>

        <div class="footer">
            <p>报告版本: """ + report_data['report_info']['report_version'] + """ | 由 PharmaIntel 数据质量测试系统自动生成</p>
        </div>
    </div>
</body>
</html>
"""
        return html

    def _render_markdown_report(self, report_data: Dict) -> str:
        """
        渲染 Markdown 报告。

        Args:
            report_data: 报告数据

        Returns:
            Markdown 内容字符串
        """
        summary = report_data["executive_summary"]
        dimensions = report_data["quality_dimensions"]
        issues = report_data["issues"]
        recommendations = report_data["recommendations"]

        dimension_names = {
            "completeness": "完整性",
            "accuracy": "准确性",
            "consistency": "一致性",
            "validity": "有效性",
            "uniqueness": "唯一性",
            "timeliness": "及时性"
        }

        def get_progress_bar(score: float, width: int = 20) -> str:
            filled = int(score / 100 * width)
            empty = width - filled
            return "█" * filled + "░" * empty

        md = f"""# 📊 数据质量测试报告

**生成时间:** {report_data['report_info']['generated_at']}
**报告版本:** {report_data['report_info']['report_version']}

---

## 📋 执行摘要

| 指标 | 数值 |
|------|------|
| 综合得分 | **{summary['overall_score']:.1f}%** |
| 总测试数 | {summary['total_tests']} |
| 通过测试 | ✅ {summary['passed_tests']} |
| 失败测试 | ❌ {summary['failed_tests']} |
| 通过率 | {summary['pass_rate']:.1f}% |

---

## 📈 质量维度分析

| 维度 | 得分 | 状态 | 进度 |
|------|------|------|------|
"""

        for dim_name, dim_data in dimensions.items():
            score = dim_data["score"]
            passed = dim_data["passed"]
            status = get_status_emoji(passed)
            progress = get_progress_bar(score)
            dim_display_name = dimension_names.get(dim_name, dim_data.get("name", dim_name))
            md += f"| {dim_display_name} | {score:.1f}% | {status} | `{progress}` |\n"

        md += """
---

## 🔍 质量维度详情

"""

        for dim_name, dim_data in dimensions.items():
            score = dim_data["score"]
            passed = dim_data["passed"]
            status = get_status_emoji(passed)
            dim_display_name = dimension_names.get(dim_name, dim_data.get("name", dim_name))

            md += f"""### {status} {dim_display_name}

- **得分:** {score:.1f}%
- **阈值:** {dim_data.get('threshold', 'N/A')}
- **状态:** {"通过 ✅" if passed else "未通过 ❌"}

"""
            if score >= 95:
                md += "> 🌟 **优秀** - 该维度表现卓越\n\n"
            elif score >= 85:
                md += "> 👍 **良好** - 该维度表现良好\n\n"
            elif score >= 70:
                md += "> ⚠️ **警告** - 该维度需要关注\n\n"
            else:
                md += "> 🚨 **危险** - 该维度需要立即改进\n\n"

        if issues:
            md += """---

## ⚠️ 发现的问题

| 维度 | 类型 | 字段 | 严重程度 | 描述 |
|------|------|------|----------|------|
"""
            for issue in issues[:20]:
                severity = issue.get('severity', 'low').upper()
                severity_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(severity, "⚪")
                md += f"| {issue.get('dimension', '-')} | {issue.get('type', '-')} | {issue.get('field', '-')} | {severity_icon} {severity} | {issue.get('description', '-')} |\n"

        md += f"""
---

## 💡 改进建议

| 优先级 | 维度 | 建议 | 行动项 |
|--------|------|------|--------|
"""

        for rec in recommendations:
            priority = rec.get('priority', 'low').upper()
            priority_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(priority, "⚪")
            md += f"| {priority_icon} {priority} | {rec.get('dimension', '-')} | {rec.get('recommendation', '-')} | {rec.get('action', '-')} |\n"

        md += f"""
---

## 📌 总结

本次数据质量测试共评估了 **{summary['total_tests']}** 个维度，其中 **{summary['passed_tests']}** 个通过，**{summary['failed_tests']}** 个未通过。

综合得分为 **{summary['overall_score']:.1f}%**，整体数据质量{"表现良好 ✅" if summary['overall_score'] >= 85 else "需要改进 ⚠️" if summary['overall_score'] >= 70 else "存在严重问题 🚨"}。

---

*报告由 PharmaIntel 数据质量测试系统自动生成*
"""

        return md
