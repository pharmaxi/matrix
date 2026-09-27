import logging
from pathlib import Path
from typing import Optional

from report_structure import SourceCitation

logger = logging.getLogger(__name__)

_CSS_STYLES = """
@page {
    size: A4;
    margin: 2cm;
}
body {
    font-family: "Microsoft YaHei", "SimSun", "Noto Sans CJK SC", sans-serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #333;
}
h1 { font-size: 20pt; color: #1a5276; border-bottom: 2px solid #1a5276; padding-bottom: 6px; }
h2 { font-size: 16pt; color: #2c3e50; margin-top: 24px; }
h3 { font-size: 13pt; color: #34495e; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 10pt; }
th, td { border: 1px solid #bdc3c7; padding: 6px 10px; text-align: left; }
th { background-color: #2c3e50; color: white; font-weight: bold; }
tr:nth-child(even) { background-color: #f2f3f4; }
.citation { font-size: 8pt; color: #7f8c8d; font-style: italic; margin: 4px 0 12px 0; }
.chart-container { text-align: center; margin: 16px 0; }
.chart-container img { max-width: 100%; height: auto; }
.chart-caption { font-size: 9pt; color: #555; margin-top: 4px; }
.meta-info { font-size: 9pt; color: #888; text-align: center; margin-bottom: 20px; }
.quality-score { font-size: 12pt; font-weight: bold; }
"""


class HTMLReportRenderer:
    def render(
        self,
        report_data: dict,
        citations: Optional[list[SourceCitation]] = None,
    ) -> str:
        title = report_data.get("report_title", "仿制药生物等效性情报报告")
        drug_name = report_data.get("drug_name", "")
        generated_at = report_data.get("generated_at", "")
        version = report_data.get("version", "")
        chapters = report_data.get("chapters", [])

        html_parts = [
            "<!DOCTYPE html>",
            "<html lang='zh-CN'>",
            "<head>",
            "<meta charset='UTF-8'>",
            f"<title>{title} — {drug_name}</title>",
            f"<style>{_CSS_STYLES}</style>",
            "</head>",
            "<body>",
            f"<h1>{title}</h1>",
            f"<div class='meta-info'>药品：{drug_name} | 生成时间：{generated_at} | PharmaIntel v{version}</div>",
        ]

        for chapter in chapters:
            num = chapter.get("number", "")
            ch_title = chapter.get("title", "")
            content = chapter.get("content", "")
            charts = chapter.get("charts", [])

            html_parts.append(f"<h2>{num}. {ch_title}</h2>")
            html_parts.append(content)

            for chart in charts:
                img_data = chart.get("image_base64", "")
                caption = chart.get("caption", "")
                if img_data:
                    html_parts.append("<div class='chart-container'>")
                    html_parts.append(f"<img src='data:image/png;base64,{img_data}' alt='{caption}'>")
                    html_parts.append(f"<div class='chart-caption'>{caption}</div>")
                    html_parts.append("</div>")

        if citations:
            html_parts.append("<h2>来源标注</h2>")
            for cit in citations:
                html_parts.append(f"<div class='citation'>{cit.to_markdown()}</div>")

        html_parts.extend(["</body>", "</html>"])
        return "\n".join(html_parts)

    def to_pdf(self, html_content: str, output_path: Path) -> Path:
        try:
            from weasyprint import HTML

            HTML(string=html_content).write_pdf(str(output_path))
            logger.info(f"PDF报告已生成: {output_path}")
            return output_path
        except ImportError:
            logger.error("WeasyPrint未安装，无法生成PDF。请运行: pip install weasyprint")
            raise
        except Exception as e:
            logger.error(f"PDF生成失败: {e}")
            raise
