"""
CDE临床试验数据解析器
"""

def parse_cde_trials(raw_data: dict) -> dict:
    """解析CDE临床试验数据"""
    status = raw_data.get("status", "")
    if "进一步开发" in status or "已跳过" in status:
        return {
            "status": status,
            "trial_count": 0,
            "note": "P1阶段接入",
        }
    return {
        "status": "已解析",
        "raw_text": str(raw_data)[:500],
        "trial_count": "需P1阶段精细开发",
        "fields": ["申办方", "申请号", "药品名称/规格", "临床中心", "清洗期", "试验设计", "采血时间", "例数", "状态"],
    }
