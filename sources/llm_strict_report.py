"""
sources/llm_strict_report.py
==========================
LLM 报告严格化流程模块

核心改造：从本地 sources/ 目录读取数据（非内存变量），确保可复现性和透明度。

严格流程：
  1. 读取各数据源的 JSON 数据（从 sources/ 本地文件）
  2. 读取已解析的 PDF/HTML 文本
  3. 构建结构化的 LLM Prompt（标注数据来源和文件路径）
  4. 调用 LLM API
  5. 保存原始响应到 sources/reports/{task_id}_llm_raw.json
  6. 格式化为 Markdown 报告保存到 sources/reports/{task_id}_llm_report.md

使用方式：
  from sources.llm_strict_report import generate_llm_report_strict, build_llm_prompt_strict
  
  result = generate_llm_report_strict("ibuprofen", "task_abc123")
"""

import json
import time
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


MAX_TEXT_LENGTH = 15000


def read_json_safe(filepath: Path) -> Any:
    """
    安全读取 JSON 文件，失败返回 None 并记录日志
    
    Args:
        filepath: 文件路径
    
    Returns:
        解析后的数据，或 None
    """
    try:
        filepath = Path(filepath)
        if not filepath.exists():
            return None
        
        content = filepath.read_text(encoding='utf-8')
        data = json.loads(content)
        
        logger.debug(f"[LLM-Strict] ✓ 读取JSON | {filepath.name} | 大小={len(content)}字符")
        return data
        
    except json.JSONDecodeError as e:
        logger.warning(f"[LLM-Strict] ⚠️ JSON解析失败 | {filepath.name}: {e}")
        return None
    except Exception as e:
        logger.warning(f"[LLM-Strict] ⚠️ 文件读取失败 | {filepath}: {e}")
        return None


def read_text_safe(filepath: Path, max_length: int = MAX_TEXT_LENGTH) -> str:
    """
    安全读取文本文件，截断过长内容
    
    Args:
        filepath: 文件路径
        max_length: 最大长度限制
    
    Returns:
        文件内容，或空字符串
    """
    try:
        filepath = Path(filepath)
        if not filepath.exists():
            return ""
        
        content = filepath.read_text(encoding='utf-8', errors='ignore')
        
        if len(content) > max_length:
            content = content[:max_length] + f"\n... (已截断，原文共{len(content)}字符)"
        
        logger.debug(f"[LLM-Strict] ✓ 读取文本 | {filepath.name} | 长度={min(len(content), max_length)}")
        return content
        
    except Exception as e:
        logger.warning(f"[LLM-Strict] ⚠️ 文本读取失败 | {filepath}: {e}")
        return ""


def format_fda_summary(data: Any) -> str:
    """格式化 FDA 数据摘要"""
    if not data or not isinstance(data, dict):
        return "无 FDA 数据"
    
    status = data.get("status", "未知")
    
    if status == "not_found" or status == "error":
        return f"FDA 数据状态: {status}"
    
    lines = []
    generic = data.get("generic_name") or data.get("drug_name") or "未知"
    brand = data.get("brand_name") or "未知"
    company = data.get("company") or data.get("manufacturer") or "未知"
    appno = data.get("application_number") or data.get("applno") or "未知"
    route = data.get("route", "口服")
    indications = str(data.get("indications", ""))[:2000]
    
    lines.append(f"- **通用名**: {generic}")
    lines.append(f"- **品牌名**: {brand}")
    lines.append(f"- **生产企业**: {company}")
    lines.append(f"- **NDA/ANDA号**: {appno}")
    lines.append(f"- **给药途径**: {route}")
    
    if indications and indications != "无":
        lines.append(f"- **适应症**: {indications}...")
    
    pk = data.get("pk_parsed", {})
    if pk:
        pk_lines = []
        for param in ["Cmax", "AUC", "tmax", "t1/2"]:
            val = pk.get(param, "")
            if val:
                pk_lines.append(f"  - {param}: {val}")
        if pk_lines:
            lines.append("- **PK参数**:")
            lines.extend(pk_lines)
    
    return "\n".join(lines)


def format_ema_summary(data: Any, parsed_text: str = "") -> str:
    """格式化 EMA 数据摘要"""
    if not data or not isinstance(data, dict):
        return "无 EMA 数据"
    
    status = data.get("status", "未知")
    
    if status == "not_found":
        tried = data.get("tried_urls", [])
        tried_str = "\n  ".join(tried[:3]) if tried else "（无）"
        return f"EMA 数据状态: 未找到\n已尝试URL:\n  {tried_str}"
    
    if status == "error":
        return f"EMA 数据状态: 查询错误 - {data.get('note', '')}"
    
    products = data.get("products", [])
    lines = [f"找到 **{len(products)}** 条 EMA 记录"]
    
    for i, p in enumerate(products[:3], 1):
        title = p.get("product_name") or p.get("title", "未知")
        holder = p.get("holder", "")
        pdf_parsed = p.get("smpc_pdf_parsed") or p.get("pdf_parsed", False)
        pk = p.get("pk_parsed", {})
        
        lines.append(f"\n  **{i}. {title}**")
        if holder:
            lines.append(f"  - 持证商: {holder[:200]}")
        if pdf_parsed:
            lines.append(f"  - SmPC PDF: ✅ 已解析")
            if pk:
                for param in ["Cmax", "AUC", "tmax", "t1/2"]:
                    val = pk.get(param, "")
                    if val:
                        lines.append(f"  - PK {param}: **{val}**")
        else:
            lines.append(f"  - SmPC PDF: ⚠️ 未解析")
    
    if parsed_text:
        lines.append(f"\n---\n**SmPC 解析文本摘要（前8000字符）:**\n{parsed_text[:8000]}")
    
    return "\n".join(lines)


def format_trials_summary(data: Any) -> str:
    """格式化 CDE 临床试验数据摘要"""
    if not data or not isinstance(data, dict):
        return "无 CDE 临床试验数据"
    
    status = data.get("status", "未知")
    
    if status in ("not_found", "error"):
        return f"CDE 临床试验状态: {status}"
    
    trials = data.get("trials", []) or data.get("registrations", [])
    
    if not trials:
        return "未找到相关临床试验登记记录"
    
    lines = [f"共找到 **{len(trials)}** 条临床试验登记记录:\n"]
    
    for t in trials[:8]:
        reg_no = t.get("registration_no", t.get("reg_no", ""))
        title = t.get("title", "")[:200]
        status_t = t.get("status", "")
        sponsor = t.get("sponsor", "")[:30]
        phase = t.get("phase", "")
        
        line_parts = [f"- **{reg_no}**"]
        if title:
            line_parts.append(f"{title}...")
        if phase:
            line_parts.append(f"| {phase}")
        if status_t:
            line_parts.append(f"| 状态:{status_t}")
        if sponsor:
            line_parts.append(f"| 申办方:{sponsor}")
        
        lines.append(" ".join(line_parts))
    
    return "\n".join(lines)


def format_reflisted_summary(data: Any) -> str:
    """格式化 CDE 参比制剂目录摘要"""
    if not data or not isinstance(data, dict):
        return "无 CDE 参比制剂目录数据"
    
    status = data.get("status", "未知")
    
    if status in ("not_found", "error"):
        return f"CDE 参比制剂目录状态: {status}"
    
    ref_drugs = data.get("reference_drugs", [])
    
    if not ref_drugs:
        return "参比制剂目录中未找到该药品记录"
    
    lines = [f"共找到 **{len(ref_drugs)}** 条参比制剂记录:\n"]
    
    for r in ref_drugs[:5]:
        name = r.get("drug_name", "")
        brand = r.get("brand_name", "")
        spec = r.get("specification", "")
        holder = r.get("holder", "")
        ref_type = r.get("ref_type", "")
        
        parts = [f"- **{name}**"]
        if brand:
            parts.append(f"（{brand}）")
        if spec:
            parts.append(f"{spec}")
        if holder:
            parts.append(f"| 持证商:{holder}")
        if ref_type:
            parts.append(f"| 类型:{ref_type}")
        
        lines.append(" ".join(parts))
    
    return "\n".join(lines)


def format_pmda_summary(data: Any) -> str:
    """格式化 PMDA 日本审批信息摘要"""
    if not data or not isinstance(data, dict):
        return "无 PMDA 数据"
    
    status = data.get("status", "未知")
    
    if status in ("not_found", "error"):
        return f"PMDA 数据状态: {status}"
    
    products = data.get("products", [])
    
    if not products:
        return "PMDA 未找到该药品的日本审批信息"
    
    lines = [f"PMDA 找到 **{len(products)}** 条记录:\n"]
    
    for p in products[:3]:
        name = p.get("name", p.get("product_name", "未知"))
        approval_date = p.get("approval_date", "")
        holder = p.get("holder", "")
        lines.append(f"- **{name}** | 批准日期:{approval_date} | 持证商:{holder}")
    
    return "\n".join(lines)


def format_pubmed_summary(data: Any) -> str:
    """格式化 PubMed 文献摘要"""
    if not data or not isinstance(data, dict):
        return "无 PubMed 数据"
    
    articles = data.get("articles", [])
    
    if not articles:
        return "未找到相关 PubMed 文献"
    
    lines = [f"共检索到 **{len(articles)}** 篇相关文献:\n"]
    
    for a in articles[:10]:
        title = a.get("title", "未知")
        year = a.get("year", "?")
        pmid = a.get("pmid", "")
        journal = a.get("journal", "")
        abstract = str(a.get("abstract", ""))[:1000]
        
        line = f"- **{title}** ({year})"
        if pmid:
            line += f" PMID:{pmid}"
        if journal:
            line += f" [{journal}]"
        lines.append(line)
        if abstract and abstract != "无":
            lines.append(f"  摘要: {abstract}...")
    
    return "\n".join(lines)


def format_dailymed_summary(data: Any) -> str:
    """格式化 DailyMed 标签信息摘要"""
    if not data or not isinstance(data, dict):
        return "无 DailyMed 数据"
    
    status = data.get("status", "未知")
    
    if status in ("not_found", "error"):
        return f"DailyMed 数据状态: {status}"
    
    lines = []
    
    brand = data.get("brand_name", "")
    generic = data.get("generic_name", "")
    manufacturer = data.get("manufacturer", "")
    dosage_form = data.get("dosage_form", "")
    
    if brand:
        lines.append(f"- **品牌名**: {brand}")
    if generic:
        lines.append(f"- **通用名**: {generic}")
    if manufacturer:
        lines.append(f"- **制造商**: {manufacturer}")
    if dosage_form:
        lines.append(f"- **剂型**: {dosage_form}")
    
    indications = str(data.get("indications", ""))[:2000]
    if indications and indications != "无":
        lines.append(f"- **适应症**: {indications}...")
    
    return "\n".join(lines) if lines else "DailyMed 数据结构异常"


def format_fda_guidance_summary(data: Any) -> str:
    """格式化 FDA PSG 指导原则摘要"""
    if not data or not isinstance(data, dict):
        return "无 FDA PSG 数据"
    
    status = data.get("status", "未知")
    
    if status == "not_found":
        return (
            "- **状态**: 无专用 PSG\n"
            "- **建议**: 使用 ICH M13A 通用 BE 指南\n"
            f"- **手动查询**: https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm"
        )
    
    lines = [f"- **状态**: {status}"]
    
    be = data.get("be_study_type", "")
    if be and "请查阅" not in be:
        lines.append(f"- **推荐BE研究类型**: {be}")
    
    rld = data.get("rld_name", "")
    if rld:
        lines.append(f"- **参比制剂（RLD）**: {rld}")
    
    design = data.get("study_design", "")
    if design:
        lines.append(f"- **试验设计**: {design}")
    
    note = data.get("note", "")
    if note and "请查阅" not in note:
        lines.append(f"- **备注**: {note[:5000]}")
    
    return "\n".join(lines)


def format_ich_m13a_summary(data: Any) -> str:
    """格式化 ICH M13A 指南摘要"""
    if not data or not isinstance(data, dict):
        return "无 ICH M13A 数据"
    
    is_low_risk = data.get("is_low_risk", None)
    note = data.get("note", "")
    source_url = data.get("source_url", "")
    
    if is_low_risk is True:
        risk_disp = "✅ 低风险（可能适用BCS I类豁免）"
    elif is_low_risk is False:
        risk_disp = "🔴 非低风险（需完整BE研究）"
    else:
        risk_disp = "⚠️ 状态未知"
    
    lines = [f"- **低风险评估**: {risk_disp}"]
    if note:
        lines.append(f"- **说明**: {note[:300]}")
    if source_url:
        lines.append(f"- **来源**: {source_url}")
    
    return "\n".join(lines)


def format_nmpa_summary(data: Any) -> str:
    """格式化 NMPA 中国数据摘要"""
    if not data or not isinstance(data, dict):
        return "无 NMPA 数据"
    
    status = data.get("status", "未知")
    
    if status in ("not_found", "error"):
        return f"NMPA 数据状态: {status}"
    
    approvals = data.get("approvals", [])
    if approvals:
        lines = [f"NMPA 找到 **{len(approvals)}** 条批准记录:"]
        for a in approvals[:3]:
            name = a.get("name", "")
            license_no = a.get("license_no", "")
            holder = a.get("holder", "")
            lines.append(f"- **{name}** | 许可证号:{license_no} | 持证商:{holder}")
        return "\n".join(lines)
    
    return f"NMPA 数据: {json.dumps(data, ensure_ascii=False)[:5000]}"


def get_document_list(drug_name: str) -> list:
    """
    获取指定药品需要解析的文档列表
    
    Returns:
        [{"path": "...", "type": "pdf|html"}, ...]
    """
    return [
        {"path": f"ema/{drug_name}_ema.pdf", "type": "pdf"},
        {"path": f"dailymed/{drug_name}_dailymed.html", "type": "html"},
    ]


def build_llm_prompt_strict(drug_name: str, task_id: str, base_dir: Path) -> str:
    """
    从本地 sources/ 构建结构化的 LLM Prompt
    
    严格遵守：数据采集 → 本地持久化 → 解析 → LLM分析 → 报告生成
    
    所有数据均从本地文件读取，Prompt 中明确标注数据来源和文件路径。
    
    Args:
        drug_name: 药品名称
        task_id: 任务 ID
        base_dir: 基础目录（通常是 sources/ 或 sources_data/）
    
    Returns:
        构建好的 Prompt 字符串
    """
    safe_name = drug_name.replace("/", "_").replace("\\", "_").replace(":", "_")
    
    logger.info(
        f"[LLM-Strict] 📋 开始构建 Prompt | 药品={drug_name} | "
        f"基础目录={base_dir} | TaskID={task_id}"
    )
    
    fda_data = read_json_safe(base_dir / "fda_drugs" / f"{safe_name}_fda.json")
    ema_data = read_json_safe(base_dir / "ema" / f"{safe_name}_ema.json")
    cde_trials_data = read_json_safe(base_dir / "cde_trials" / f"{safe_name}_trials.json")
    cde_reflisted_data = read_json_safe(base_dir / "cde_reflisted" / f"{safe_name}_reflisted.json")
    pmda_data = read_json_safe(base_dir / "pmda" / f"{safe_name}_pmda.json")
    pubmed_data = read_json_safe(base_dir / "pubmed" / f"{safe_name}_pubmed.json")
    dailymed_data = read_json_safe(base_dir / "dailymed" / f"{safe_name}_dailymed.json")
    fda_guidance_data = read_json_safe(base_dir / "fda_guidance" / f"{safe_name}_guidance.json")
    ich_m13a_data = read_json_safe(base_dir / "ich_m13a" / f"{safe_name}_ich.json")
    nmpa_data = read_json_safe(base_dir / "nmpa" / f"{safe_name}_nmpa.json")
    fda_review_data = read_json_safe(base_dir / "fda_review" / f"{safe_name}_review.json")
    
    ema_parsed = read_text_safe(base_dir / "ema" / f"{safe_name}_ema_parsed.txt")
    dailymed_parsed = read_text_safe(base_dir / "dailymed" / f"{safe_name}_dailymed_parsed.txt")
    
    data_sources_count = sum(1 for d in [
        fda_data, ema_data, cde_trials_data, cde_reflisted_data,
        pmda_data, pubmed_data, dailymed_data, fda_guidance_data,
        ich_m13a_data, nmpa_data, fda_review_data
    ] if d is not None)
    
    logger.info(
        f"[LLM-Strict] 📊 数据源统计 | 已加载={data_sources_count}/11 个数据源"
    )
    
    prompt = f"""你是一位专业的临床药理学专家，负责撰写仿制药生物等效性（BE）情报报告。

# 任务
根据以下各国监管机构**实际查询数据**，为药品 **{drug_name}** 撰写一份专业的全球监管情报分析报告。

> ⚠️ **重要提示**：本报告基于以下实际查询数据生成，所有数据点必须引用来源。
> 禁止编造任何不在源数据中的数值或信息。

---

## 📊 数据来源总览

| 数据源 | 状态 | 文件路径 |
|--------|------|---------|
| FDA(openFDA) | {'✅' if fda_data else '⚠️ 无'} | fda_drugs/{safe_name}_fda.json |
| FDA(PSG指导原则) | {'✅' if fda_guidance_data else '⚠️ 无'} | fda_guidance/{safe_name}_guidance.json |
| FDA(Review审评) | {'✅' if fda_review_data else '⚠️ 无'} | fda_review/{safe_name}_review.json |
| EMA(欧洲) | {'✅' if ema_data else '⚠️ 无'} | ema/{safe_name}_ema.json |
| PMDA(日本) | {'✅' if pmda_data else '⚠️ 无'} | pmda/{safe_name}_pmda.json |
| CDE临床试验 | {'✅' if cde_trials_data else '⚠️ 无'} | cde_trials/{safe_name}_trials.json |
| CDE参比制剂 | {'✅' if cde_reflisted_data else '⚠️ 无'} | cde_reflisted/{safe_name}_reflisted.json |
| NMPA(中国) | {'✅' if nmpa_data else '⚠️ 无'} | nmpa/{safe_name}_nmpa.json |
| PubMed文献 | {'✅' if pubmed_data else '⚠️ 无'} | pubmed/{safe_name}_pubmed.json |
| DailyMed标签 | {'✅' if dailymed_data else '⚠️ 无'} | dailymed/{safe_name}_dailymed.json |
| ICH M13A指南 | {'✅' if ich_m13a_data else '⚠️ 无'} | ich_m13a/{safe_name}_ich.json |

---

## 1. FDA 数据 (openFDA)

{format_fda_summary(fda_data)}

## 2. EMA 数据 (SMPC/EPAR)

{format_ema_summary(ema_data, ema_parsed)}

## 3. FDA BE指导原则 (PSG)

{format_fda_guidance_summary(fda_guidance_data)}

## 4. FDA Review 审评报告

{'**状态**: ✅ 已获取\\n\\n**审评摘要**:\\n' + str(fda_review_data.get('summary', '暂无'))[:5000] + '...' if isinstance(fda_review_data, dict) and fda_review_data.get('status') == 'success' else '**状态**: ⚠️ 未获取FDA Review数据'}

## 5. CDE 临床试验数据

{format_trials_summary(cde_trials_data)}

## 6. CDE 参比制剂目录

{format_reflisted_summary(cde_reflisted_data)}

## 7. PMDA 日本审批信息

{format_pmda_summary(pmda_data)}

## 8. NMPA 中国注册信息

{format_nmpa_summary(nmpa_data)}

## 9. PubMed 文献摘要

{format_pubmed_summary(pubmed_data)}

## 10. DailyMed 标签信息

{format_dailymed_summary(dailymed_data)}

## 11. ICH M13A BE指南

{format_ich_m13a_summary(ich_m13a_data)}

---

# 报告要求

请基于以上**实际查询数据**生成一份全面的监管情报报告，包含以下章节：

## 一、药品基本信息
通用名、商品名、剂型、规格、生产企业（标注数据来源）

## 二、全球上市与监管状态对比
各地区批准状态对比表（FDA/EMA/PMDA/NMPA）

## 三、药代动力学（PK）参数汇总
以表格形式列出各来源的PK参数（Cmax/AUC/tmax/t1/2），**数值必须引用原文**

## 四、关键安全警示
黑框警告、禁忌症、主要不良反应（标注来源）

## 五、临床试验进展
CDE登记的BE试验情况汇总

## 六、参比制剂一致性评价情况
CDE参比制剂目录中的相关信息

## 七、BE方案设计建议
基于PSG/ICH M13A的实际可操作建议

## 八、监管趋势分析与数据质量评估
各数据源覆盖度、置信度评级

---

# ⚠️ 反幻觉强制约束（最高优先级）

1. **禁止编造任何数据点**：如果某参数在提供的源数据中不存在，必须明确标注"该参数数据缺失"
2. **每个关键数据点必须标注原始来源**：格式为"数值（来源：FDA Label/EMA SmPC等）"
3. **不确定性声明**：使用"根据现有数据无法确定"、"需查阅原始文献"等表述
4. **数值精确性**：保持原文精度，注明单位
5. **逻辑一致性**：同一参数在不同章节的值必须一致
6. **可追溯性**：每个事实性陈述都能追溯到提供的数据源

> 违反上述约束将导致报告质量严重降级。

---
*Prompt 由 PharmaIntel Strict Pipeline 自动构建 | Task ID: {task_id}*"""

    logger.info(
        f"[LLM-Strict] 📋 Prompt构建完成 | 长度={len(prompt)}字符 | "
        f"数据源数={data_sources_count}/11"
    )
    
    return prompt


async def call_llm_api(prompt: str) -> str:
    """
    调用 LLM API（复用现有 llm_integration 的配置）
    
    Args:
        prompt: 完整的 Prompt 字符串
    
    Returns:
        LLM 响应文本
    """
    import config
    import asyncio
    
    provider = getattr(config, 'LLM_PROVIDER', '').lower()
    
    logger.info(f"[LLM-Strict] 🤖 调用 LLM API | Provider={provider}")
    
    try:
        if provider == "anthropic":
            return await _call_claude_strict(prompt)
        elif provider == "minimax":
            return await _call_minimax_strict(prompt)
        elif provider in ("openai", "deepseek", "siliconflow"):
            return await _call_openai_compatible_strict(prompt)
        else:
            raise ValueError(f"不支持的 LLM Provider: {provider}")
            
    except Exception as e:
        logger.error(f"[LLM-Strict] 🤖 LLM调用失败: {e}", exc_info=True)
        raise


async def _call_claude_strict(prompt: str) -> str:
    """调用 Anthropic Claude API"""
    import config
    from anthropic import Anthropic
    
    client = Anthropic(api_key=config.ANTHROPIC_API_KEY)
    kwargs = {
        "model": config.ANTHROPIC_MODEL,
        "max_tokens": config.LLM_MAX_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }
    if config.LLM_TEMPERATURE is not None:
        kwargs["temperature"] = config.LLM_TEMPERATURE
    response = client.messages.create(**kwargs)
    return response.content[0].text


async def _call_openai_compatible_strict(prompt: str) -> str:
    """调用 OpenAI GPT 或兼容API"""
    import config
    from openai import OpenAI
    
    base_url = config.OPENAI_BASE_URL if config.LLM_PROVIDER != "openai" else None
    api_key = config.OPENAI_API_KEY_THIRD or config.OPENAI_API_KEY
    
    extra_kwargs = {}
    if base_url:
        extra_kwargs["base_url"] = base_url
    
    client = OpenAI(api_key=api_key, **extra_kwargs)
    
    create_kwargs = {
        "model": config.OPENAI_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": config.LLM_MAX_TOKENS,
    }
    if config.LLM_TEMPERATURE is not None:
        create_kwargs["temperature"] = config.LLM_TEMPERATURE
    
    response = client.chat.completions.create(**create_kwargs)
    return response.choices[0].message.content


async def _call_minimax_strict(prompt: str) -> str:
    """调用 Minimax API"""
    import config
    import httpx
    
    url = f"{config.MINIMAX_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.MINIMAX_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.MINIMAX_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": config.LLM_MAX_TOKENS,
    }
    if config.LLM_TEMPERATURE is not None:
        payload["temperature"] = config.LLM_TEMPERATURE
    
    if HTTP_POOL_AVAILABLE:
        async with get_http_client() as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    else:
        timeout_val = max(config.LLM_TIMEOUT_SECONDS, 30)
        async with httpx.AsyncClient(timeout=httpx.Timeout(float(timeout_val))) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]


def format_markdown_report(raw_response: str, drug_name: str, task_id: str) -> str:
    """
    将 LLM 原始响应格式化为标准 Markdown 报告
    
    添加报告头、元数据和页脚信息。
    
    Args:
        raw_response: LLM 原始响应
        drug_name: 药品名称
        task_id: 任务 ID
    
    Returns:
        格式化后的 Markdown 报告
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    header = f"""# 全球监管情报分析报告

**药品**：{drug_name}
**生成时间**：{now}
**Task ID**：{task_id}
**生成引擎**：PharmaIntel Strict Pipeline v3.0

---

> **📋 数据来源说明**：
> 本报告严格遵循「数据采集 → 本地持久化 → 解析 → LLM分析」流程，
> 所有数据均来自 `sources/` 目录本地文件，确保可复现性和可审计性。
>
> **⚠️ 免责声明**：本报告由 AI 辅助生成，供专业参考。
> 如需作为监管申报材料，请务必人工核实所有数据点。

---

"""
    
    footer = f"""

---

*报告结束*

**元数据**：
- 生成引擎：PharmaIntel Strict Pipeline v3.0
- 流程模式：严格模式（从 sources/ 目录读取数据）
- Task ID：{task_id}
- 生成时间：{now}

> ⚠️ **重要提示**：本报告由 AI 辅助自动生成，数据来自各国监管机构公开数据库。
> 报告内容仅供专业参考，不构成医疗建议。如需用于监管申报，请人工核实全部数据点。
"""
    
    return header + raw_response + footer


def _strict_pdf_policy(drug_name: str, base_dir: Path, discovered: list) -> dict:
    """Assess exactly the legacy prompt's known files, before parsing/model use.

    A discovered PDF has no trustworthy page/image coverage in the old string
    parser. Its filename is a locator, never an instruction to read a path from
    source JSON. Existing source JSON may independently retain failed PDF
    metadata, including when a PDF file was not acquired.
    """
    from pdf_report_policy import assess_pdf_report_policy
    safe_name = drug_name.replace("/", "_").replace("\\", "_").replace(":", "_")
    sources = {}
    for source, suffix in (("fda_drugs", "fda"), ("ema", "ema"), ("cde_trials", "trials"),
                           ("cde_reflisted", "reflisted"), ("pmda", "pmda"), ("pubmed", "pubmed"),
                           ("dailymed", "dailymed"), ("fda_guidance", "guidance"), ("ich_m13a", "ich"),
                           ("nmpa", "nmpa"), ("fda_review", "review")):
        sources[source] = read_json_safe(base_dir / source / (safe_name + "_" + suffix + ".json"))
    sources["discovered_documents"] = [
        {"type": "pdf", "path": str(record.get("path", "")),
         "name": str(record.get("path", "")), "pdf_parse_status": "not_attempted",
         "professional_review_state": "pending"}
        for record in discovered if isinstance(record, dict) and
        (str(record.get("type", "")).lower() == "pdf" or
         Path(str(record.get("path", ""))).suffix.lower() == ".pdf")]
    return assess_pdf_report_policy(sources)


def _save_strict_pdf_inventory(drug_name, task_id, base_dir, policy, started):
    """Keep the public return shape, with an explicit candidate-only result."""
    from pdf_report_policy import render_pdf_restricted_report
    report = render_pdf_restricted_report(drug_name, policy)
    reports = base_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    report_path = reports / (task_id + "_llm_report.md")
    raw_path = reports / (task_id + "_llm_raw.json")
    report_path.write_text(report, encoding="utf-8")
    raw_path.write_text(json.dumps({"metadata": {"task_id": task_id, "drug_name": drug_name,
        "mode": "pdf_candidate_inventory", "models_called": 0, "review_status": "pending",
        "medical_approval": False}, "pdf_report_policy": policy, "response": report},
        ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return {"status": "success", "report_path": str(report_path), "raw_response_path": str(raw_path),
            "prompt_path": "", "prompt_length": 0, "report_length": len(report),
            "duration_seconds": round(time.time() - started, 2), "llm_duration_seconds": 0,
            "parsed_documents": 0, "report_mode": policy["mode"], "llm_status": "pdf_restricted",
            "pdf_report_policy": policy, "review_status": "pending", "medical_approval": False}


async def generate_llm_report_strict(drug_name: str, task_id: str, base_dir: Optional[Path] = None) -> dict:
    """
    严格执行 LLM 报告生成流程（严格模式）
    
    严格遵守：数据采集 → 本地持久化 → 解析 → LLM分析 → 报告生成
    
    Args:
        drug_name: 药品名称
        task_id: 任务 ID
        base_dir: 基础目录（默认为 sources/）
    
    Returns:
        {
            "report_path": "sources/reports/{task_id}_llm_report.md",
            "raw_response_path": "sources/reports/{task_id}_llm_raw.json",
            "prompt_length": len(prompt),
            "report_length": len(report),
            "duration_seconds": elapsed,
            "status": "success"|"error",
        }
    """
    from sources.data_persistence import BASE_SOURCES_DIR
    from sources.pdf_parser import batch_parse_documents, discover_documents
    
    start_time = time.time()
    
    if base_dir is None:
        base_dir = BASE_SOURCES_DIR
    
    base_dir = Path(base_dir)
    
    logger.info(
        f"[LLM-Strict] ▶️ 开始严格模式 LLM 报告生成 | "
        f"药品={drug_name} | TaskID={task_id} | 基础目录={base_dir}"
    )
    
    required_dirs = ["fda_drugs", "ema", "cde_trials", "cde_reflisted", "pmda", "pubmed"]
    missing_dirs = [d for d in required_dirs if not (base_dir / d).exists()]
    
    if missing_dirs:
        error_msg = f"sources/ 目录缺少必要子目录: {missing_dirs}，请先执行查询"
        logger.error(f"[LLM-Strict] ❌ {error_msg}")
        return {
            "status": "error",
            "error": error_msg,
            "report_path": "",
            "raw_response_path": "",
            "prompt_length": 0,
            "report_length": 0,
            "duration_seconds": round(time.time() - start_time, 2),
        }
    
    logger.info(f"[LLM-Strict] 📄 开始解析文档...")
    
    doc_list = discover_documents(drug_name, base_dir)
    pdf_policy = _strict_pdf_policy(drug_name, base_dir, doc_list)
    if pdf_policy["restricted"]:
        # The legacy text-only parser cannot establish page/table/image
        # coverage. Do not invoke it, build a medical prompt, or call a model.
        return _save_strict_pdf_inventory(drug_name, task_id, base_dir, pdf_policy, start_time)
    
    if doc_list:
        parsed_docs = batch_parse_documents(doc_list, base_dir)
        logger.info(
            f"[LLM-Strict] 📄 文档解析完成 | 已解析={len(parsed_docs)}个文件"
        )
    else:
        logger.info(f"[LLM-Strict] 📄 未发现需要解析的PDF/HTML文档")
        parsed_docs = {}
    
    logger.info(f"[LLM-Strict] 📋 从本地 sources/ 构建 Prompt...")
    
    prompt = build_llm_prompt_strict(drug_name, task_id, base_dir)
    
    logger.info(
        f"[LLM-Strict] 📋 Prompt构建完成 | 长度={len(prompt)}字符"
    )
    
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    
    prompt_path = reports_dir / f"{task_id}_llm_prompt.txt"
    try:
        prompt_path.write_text(prompt, encoding='utf-8')
        logger.debug(f"[LLM-Strict] 💾 Prompt已保存: {prompt_path.name}")
    except Exception as e:
        logger.warning(f"[LLM-Strict] ⚠️ Prompt保存失败: {e}")
    
    logger.info(f"[LLM-Strict] 🤖 调用 LLM API...")
    
    try:
        llm_start = time.time()
        raw_response = await call_llm_api(prompt)
        llm_elapsed = time.time() - llm_start
        
        logger.info(
            f"[LLM-Strict] 🤖 LLM完成 | 耗时={llm_elapsed:.1f}s | "
            f"响应长度={len(raw_response)}字符"
        )
        
    except Exception as e:
        error_msg = f"LLM API 调用失败: {str(e)}"
        logger.error(f"[LLM-Strict] ❌ {error_msg}", exc_info=True)
        
        raw_response = f"# LLM 报告生成失败\n\n**错误信息**: {error_msg}\n\n**建议**:\n1. 检查 LLM API Key 配置\n2. 检查网络连接\n3. 尝试重新执行\n\n---\n*Prompt 已保存至: {prompt_path.name}*"
        llm_elapsed = time.time() - llm_start if 'llm_start' in dir() else 0
    
    raw_path = reports_dir / f"{task_id}_llm_raw.json"
    try:
        raw_metadata = {
            "task_id": task_id,
            "drug_name": drug_name,
            "generated_at": datetime.now().isoformat(),
            "provider": __import__('config').LLM_PROVIDER,
            "prompt_length": len(prompt),
            "response_length": len(raw_response),
            "llm_duration_seconds": round(llm_elapsed, 2) if 'llm_elapsed' in dir() else 0,
            "mode": "strict",
            "data_source": "local_sources_directory",
        }
        raw_output = {
            "metadata": raw_metadata,
            "response": raw_response,
        }
        raw_path.write_text(
            json.dumps(raw_output, indent=2, ensure_ascii=False, default=str),
            encoding='utf-8'
        )
        logger.info(f"[LLM-Strict] 💾 原始响应已保存: {raw_path.name}")
    except Exception as e:
        logger.warning(f"[LLM-Strict] ⚠️ 原始响应保存失败: {e}")
    
    report = format_markdown_report(raw_response, drug_name, task_id)
    
    report_path = reports_dir / f"{task_id}_llm_report.md"
    try:
        report_path.write_text(report, encoding='utf-8')
        logger.info(f"[LLM-Strict] 📝 报告已保存: {report_path}")
    except Exception as e:
        logger.error(f"[LLM-Strict] ❌ 报告保存失败: {e}")
    
    total_elapsed = time.time() - start_time
    
    logger.info(
        f"[LLM-Strict] ✅ 严格模式 LLM 报告生成完成 | "
        f"总耗时={total_elapsed:.1f}s | 报告长度={len(report)}字符 | "
        f"路径={report_path}"
    )
    
    return {
        "status": "success",
        "report_path": str(report_path),
        "raw_response_path": str(raw_path),
        "prompt_path": str(prompt_path),
        "prompt_length": len(prompt),
        "report_length": len(report),
        "duration_seconds": round(total_elapsed, 2),
        "llm_duration_seconds": round(llm_elapsed, 2) if 'llm_elapsed' in dir() else 0,
        "parsed_documents": len(parsed_docs),
    }
