"""
单一数据源分析模块
轻量级 LLM 处理：分析数据质量，提取关键信息，不编造数据
"""

import json
import config
from datetime import datetime
from typing import Dict, Any, Optional


# 分析提示词模板 - 严格约束：只分析，不编造
ANALYSIS_PROMPT_TEMPLATE = """你是一位药学数据分析师。请对以下单一数据源查询结果进行专业分析。

【重要约束】
- 只基于提供的实际数据进行分析
- 不要编造不存在的信息
- 明确指出数据缺失项
- 评估数据的完整性和可用性

【数据源信息】
数据源：{source_name}
药品名称：{drug_name}
查询时间：{query_time}

【查询结果】
状态：{status}
耗时：{duration_seconds}秒
返回字段数：{data_keys_count}

【原始数据】
```json
{raw_data_json}
```

请按以下结构输出分析报告（Markdown格式）：

## 数据质量评估
- 完整性评分（1-10分）：基于关键字段的完整程度
- 可用性评估：数据是否可用于后续分析
- 主要缺失项：列出缺失的关键信息

## 关键信息提取
- 药品基本信息（如有）：通用名、品牌名、制造商
- PK参数摘要（如有）：提取关键药代动力学参数
- 其他重要字段（如有）：适应症、剂型、规格等

## 数据亮点
- 该数据源提供了哪些有价值的信息

## 数据缺陷
- 该数据源缺失哪些关键信息
- 数据质量问题（如格式混乱、信息不完整等）

## 建议
- 是否需要补充查询其他数据源
- 该数据在BE研究中的参考价值

【再次提醒】只基于实际提供的数据进行分析，不要编造信息。"""


def _get_llm_client():
    """获取 LLM 客户端"""
    provider = config.LLM_PROVIDER.lower()
    
    if provider == "anthropic" and config.ANTHROPIC_API_KEY:
        from anthropic import Anthropic
        return Anthropic(api_key=config.ANTHROPIC_API_KEY), "anthropic"
    
    elif provider in ("openai", "deepseek", "siliconflow") and config.OPENAI_API_KEY:
        from openai import OpenAI
        return OpenAI(api_key=config.OPENAI_API_KEY), "openai"
    
    elif provider == "minimax" and config.MINIMAX_API_KEY:
        return None, "minimax"
    
    return None, None


async def analyze_single_source_data(
    source_name: str,
    drug_name: str,
    query_result: Dict[str, Any]
) -> Optional[str]:
    """
    使用 LLM 分析单一数据源查询结果
    
    Args:
        source_name: 数据源名称
        drug_name: 药品名称
        query_result: 查询结果字典
    
    Returns:
        LLM 分析报告的 Markdown 内容，如果无 LLM 配置则返回 None
    """
    client, provider = _get_llm_client()
    
    if not client and provider != "minimax":
        # 无 LLM 配置，返回 None（降级为无 LLM 模式）
        return None
    
    # 构建提示词
    raw_data = query_result.get("raw_data", {})
    
    # 限制 JSON 长度，避免超出 token 限制
    raw_data_json = json.dumps(raw_data, ensure_ascii=False, indent=2)
    if len(raw_data_json) > 8000:
        # 截断过长的 JSON
        raw_data_truncated = {k: v for k, v in list(raw_data.items())[:20]}
        raw_data_json = json.dumps(raw_data_truncated, ensure_ascii=False, indent=2)
        raw_data_json += "\n... (数据过长，已截断)"
    
    prompt = ANALYSIS_PROMPT_TEMPLATE.format(
        source_name=source_name,
        drug_name=drug_name,
        query_time=query_result.get("start_time", "未知"),
        status=query_result.get("status", "未知"),
        duration_seconds=query_result.get("duration_seconds", 0),
        data_keys_count=len(query_result.get("data_keys", [])),
        raw_data_json=raw_data_json
    )
    
    try:
        if provider == "anthropic":
            return await _call_claude(client, prompt)
        elif provider == "openai":
            return await _call_openai(client, prompt)
        elif provider == "minimax":
            return await _call_minimax(prompt)
        else:
            return None
    except Exception as e:
        print(f"⚠️ LLM 分析失败: {e}")
        return None


async def _call_claude(client, prompt: str) -> str:
    """调用 Claude API"""
    response = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=4000,
        temperature=0.3,  # 低温度，减少创造性，增加准确性
        system="你是一位严谨的药学数据分析师。只基于提供的数据进行分析，绝不编造信息。",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text


async def _call_openai(client, prompt: str) -> str:
    """调用 OpenAI API"""
    model = config.OPENAI_MODEL
    
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "你是一位严谨的药学数据分析师。只基于提供的数据进行分析，绝不编造信息。"},
            {"role": "user", "content": prompt}
        ],
        temperature=0.3,
        max_tokens=4000
    )
    return response.choices[0].message.content


async def _call_minimax(prompt: str) -> str:
    """调用 Minimax API"""
    import httpx
    
    url = f"{config.MINIMAX_BASE_URL}/text/chatcompletion_v2"
    
    headers = {
        "Authorization": f"Bearer {config.MINIMAX_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": config.MINIMAX_MODEL,
        "messages": [
            {
                "role": "system",
                "content": "你是一位严谨的药学数据分析师。只基于提供的数据进行分析，绝不编造信息。"
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.3,
        "max_tokens": 4000
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(url, headers=headers, json=payload, timeout=60.0)
        response.raise_for_status()
        data = response.json()
        
        # Minimax 响应格式处理
        if "choices" in data and len(data["choices"]) > 0:
            return data["choices"][0]["message"]["content"]
        elif "base_resp" in data and data["base_resp"].get("status_code") == 0:
            # 兼容旧版响应格式
            return data.get("reply", "")
        else:
            raise Exception(f"Minimax API 错误: {data}")


def generate_single_source_markdown_report(
    test_info: Dict[str, Any],
    query_result: Dict[str, Any],
    llm_analysis: Optional[str] = None
) -> str:
    """
    生成单一数据源的 Markdown 报告（不依赖 LLM）
    
    Args:
        test_info: 测试信息字典
        query_result: 查询结果字典
        llm_analysis: 可选的 LLM 分析内容
    
    Returns:
        Markdown 格式的报告内容
    """
    raw_data = query_result.get("raw_data", {})
    status = query_result.get("status", "unknown")
    
    # 构建报告
    lines = []
    lines.append(f"# 单一数据源测试报告：{test_info.get('source_key', '未知')}")
    lines.append("")
    lines.append(f"**药品**：{test_info.get('original_input', '未知')} → {test_info.get('mapped_inn', '未知')}")
    lines.append(f"**测试时间**：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"**数据源**：{test_info.get('source_key', '未知')}")
    lines.append("")
    
    # 状态图标
    status_emoji = {
        "success": "✅",
        "not_found": "⚠️",
        "error": "❌"
    }.get(status, "❓")
    
    lines.append(f"## 查询结果：{status_emoji} {status.upper()}")
    lines.append("")
    lines.append(f"- **耗时**：{query_result.get('duration_seconds', 0)} 秒")
    lines.append(f"- **返回字段数**：{len(query_result.get('data_keys', []))}")
    lines.append("")
    
    # 如果有 LLM 分析，插入分析内容
    if llm_analysis:
        lines.append("---")
        lines.append("")
        lines.append("## LLM 智能分析")
        lines.append("")
        lines.append(llm_analysis)
        lines.append("")
    
    # 数据详情
    lines.append("---")
    lines.append("")
    lines.append("## 数据详情")
    lines.append("")
    
    if status == "success" and raw_data:
        # 关键字段展示
        key_fields = [
            ("药品名称", raw_data.get("generic_name") or raw_data.get("drug_name")),
            ("品牌名", raw_data.get("brand_name")),
            ("制造商", raw_data.get("manufacturer")),
            ("申请号", raw_data.get("application_number")),
            ("数据来源", raw_data.get("source")),
        ]
        
        for field_name, field_value in key_fields:
            if field_value:
                lines.append(f"- **{field_name}**：{field_value}")
        
        # PK 参数
        if raw_data.get("pk_parameters"):
            lines.append("")
            lines.append("### PK 参数")
            lines.append("")
            pk_text = str(raw_data["pk_parameters"])[:500]
            if len(str(raw_data["pk_parameters"])) > 500:
                pk_text += "..."
            lines.append(f"> {pk_text}")
        
        # 返回字段列表
        lines.append("")
        lines.append("### 返回字段列表")
        lines.append("")
        lines.append(", ".join(query_result.get("data_keys", [])))
        
    elif status == "not_found":
        lines.append("⚠️ **未找到数据**")
        lines.append("")
        lines.append("在指定数据源中未查询到该药品的相关信息。")
        if raw_data.get("note"):
            lines.append(f"")
            lines.append(f"**说明**：{raw_data.get('note')}")
            
    elif status == "error":
        lines.append("❌ **查询出错**")
        lines.append("")
        error_msg = query_result.get("error") or raw_data.get("error_detail", "未知错误")
        lines.append(f"**错误信息**：{error_msg}")
    
    # 原始数据附录
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 附录：原始数据（JSON）")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(raw_data, ensure_ascii=False, indent=2))
    lines.append("```")
    
    return "\n".join(lines)
