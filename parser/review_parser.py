"""
FDA/EMA/PMDA 审评报告解析器
"""

def parse_fda_review(raw_data: dict) -> dict:
    """解析FDA Clinical Pharmacology Review"""
    return {
        "review_url": raw_data.get("review_url", ""),
        "brand_name": raw_data.get("brand_name", ""),
        "note": "FDA Review包含最完整的临床PK数据，建议下载PDF查看",
        "action": "在LLM报告环节提供URL，可自动分析PDF内容",
    }


def parse_ema_review(raw_data: dict) -> dict:
    """解析EMA审评报告"""
    products = raw_data.get("products", [])
    return {
        "status": "EMA PAR可用",
        "products": [p.get("title", "") for p in products],
        "note": "请在EMA官网下载Public Assessment Report",
    }
