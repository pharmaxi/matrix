"""
parser/label_parser.py
解析器：各国原研药说明书
支持：
- FDA (fda_drugs模块) → DailyMed HTML格式，结构化PK字段
- EMA SmPC（欧洲）
- PMDA IF（日本）
"""

from bs4 import BeautifulSoup


def parse_fda_label(raw_data: dict) -> dict:
    """
    解析FDA数据（底层为DailyMed HTML）

    优先使用结构化字段（pk_cmax, pk_auc等），
    其次使用原始文本段落（pk_parameters, adverse_reactions）
    """
    if not isinstance(raw_data, dict):
        return {"status": "无有效数据"}

    # 结构化字段
    data = {
        "brand_name": (raw_data.get("brand_name") or "").strip(),
        "generic_name": (raw_data.get("generic_name") or "").strip(),
        "company": (raw_data.get("company") or "").strip(),
        "approval_date": (raw_data.get("approval_date") or "").strip(),
        "dosage_form": (raw_data.get("dosage_form") or "").strip(),
        "route": (raw_data.get("route") or "").strip(),
        "applno": (raw_data.get("applno") or "").strip(),
        "pk_cmax": (raw_data.get("pk_cmax") or "").strip(),
        "pk_auc": (raw_data.get("pk_auc") or "").strip(),
        "pk_tmax": (raw_data.get("pk_tmax") or "").strip(),
        "pk_t12": (raw_data.get("pk_t12") or "").strip(),
        "pk_protein_binding": (raw_data.get("pk_protein_binding") or "").strip(),
        "pk_parameters": (raw_data.get("pk_parameters") or "").strip(),
        "adverse_reactions": (raw_data.get("adverse_reactions") or "").strip(),
        "source": raw_data.get("dailymed_url") or raw_data.get("source_url") or "",
    }

    # 构建PK对比表
    data["pk_table"] = _build_pk_table(data)
    data["status"] = "解析完成"
    return data


def _build_pk_table(data: dict) -> str:
    """构建PK参数对比表（Markdown格式）"""
    rows = []
    for key, label in [
        ("pk_cmax", "Cmax（峰浓度）"),
        ("pk_auc", "AUC（药时曲线下面积）"),
        ("pk_tmax", "tmax（达峰时间）"),
        ("pk_t12", "t½（末端消除半衰期）"),
        ("pk_protein_binding", "血浆蛋白结合率"),
    ]:
        val = data.get(key, "").strip()
        if val:
            rows.append(f"| {label} | {val} |")
    if not rows:
        return "| 参数 | 数值 |\n|------|------|\n| — | 暂无数据 |"
    header = "| PK参数 | 数值（FDA Label/DailyMed） |\n|------|------|\n"
    return header + "\n".join(rows)


def parse_ema_smpc(raw_data: dict) -> dict:
    """解析EMA SmPC"""
    if not isinstance(raw_data, dict):
        return {"status": "无有效数据"}
    products = raw_data.get("products", [])
    if not products:
        return {"status": "EMA未找到该药品"}
    first = products[0]
    return {
        "products": [p.get("title", "") for p in products[:3]],
        "source": first.get("url", ""),
        "note": "请访问EMA官网下载完整SmPC PDF查看PK数据",
        "status": "EMA数据可用",
    }


def parse_pmda_if(raw_data: dict) -> dict:
    """解析PMDA IF"""
    if not isinstance(raw_data, dict):
        return {"status": "无有效数据"}
    products = raw_data.get("products", [])
    if not products:
        return {"status": "PMDA未找到该药品"}
    first = products[0]
    return {
        "products": [p.get("title", "") for p in products[:3]],
        "source": first.get("url", ""),
        "note": "请访问PMDA官网下载完整IF文件（Interview Form）",
        "status": "PMDA数据可用",
    }
