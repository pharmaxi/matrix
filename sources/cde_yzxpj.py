"""
sources/cde_yzxpj.py
数据源：CDE 仿制药质量与疗效一致性评价
官网：https://www.cde.org.cn/yzxpj/

两个页面：
  1. 通过一致性评价信息（PASSED_URL）
  2. 一致性评价任务公示（TASK_URL）

接口规范（base.py）：
  ✅ async def query(drug_name: str) -> DataSourceResult
  ✅ def get_source_name() -> str  # 返回 "CDE一致性评价"
  ✅ 顶层字段：status / drug_name / source

依赖策略（双重保障）：
  1. extract_content_from_websites（MCP 浏览器工具，主选）
  2. httpx POST（降级，适用于沙箱 subprocess）
"""

import re
import httpx
import logging

from .base import DataSourceResult

logger = logging.getLogger(__name__)

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


PASSED_URL = "https://www.cde.org.cn/yzxpj/listpage/baccb6ea4350170164a8141548c32f2e"
TASK_URL = "https://www.cde.org.cn/yzxpj/listpage/be09166458fb29657b51c39ef3c2fc96"
BASE_URL = "https://www.cde.org.cn/yzxpj"

# ── 尝试加载 MCP 浏览器工具 ──────────────────────────────
# 在 OpenClaw Agent 运行时：MCP 工具通过消息传递，不通过 import
# 在 subprocess 沙箱测试时：尝试 import，失败则用 httpx 降级
try:
    from openclaw import extract_content_from_websites as _browser_tool
    _HAS_BROWSER = True
except Exception:
    _browser_tool = None
    _HAS_BROWSER = False


def get_source_name() -> str:
    return "CDE一致性评价"


async def query(drug_name: str) -> DataSourceResult:
    """
    查询 CDE 仿制药质量与疗效一致性评价公示信息。

    返回：
      {
        "status": "success" | "not_found" | "error",
        "drug_name": drug_name,
        "source": "CDE一致性评价",
        "passed_records": [...],
        "task_records": [...],
        "total_passed": int,
        "total_tasks": int,
        "total_count": int,
        "source_url": str,
      }
    """
    if not drug_name or not drug_name.strip():
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE一致性评价",
            "note": "药品名称不能为空",
            "passed_records": [],
            "task_records": [],
            "total_passed": 0,
            "total_tasks": 0,
            "total_count": 0,
        }
    # ── 方法1：MCP 浏览器工具（OpenClaw Agent 运行时）──
    if _HAS_BROWSER and _browser_tool:
        try:
            resp = await _browser_tool(
                tasks=[
                    {
                        "url": PASSED_URL,
                        "prompt": (
                            f"搜索药品名称「{drug_name}」的通过一致性评价信息，"
                            "返回所有记录：受理号、药品名称、进入中心时间、"
                            "药理毒理/临床/药学审评状态。用表格格式。"
                        ),
                        "task_name": "yzxpj_passed"
                    },
                    {
                        "url": TASK_URL,
                        "prompt": (
                            f"搜索药品名称「{drug_name}」的一致性评价任务公示，"
                            "返回所有记录：受理号、药品名称、进入中心时间、"
                            "各专业审评状态。用表格格式。"
                        ),
                        "task_name": "yzxpj_task"
                    },
                ]
            )

            passed: list[dict] = []
            tasks_list: list[dict] = []

            if resp:
                if not resp[0].get("isError"):
                    passed = _parse_yzxpj_table(resp[0].get("content", ""), drug_name)
                if len(resp) > 1 and not resp[1].get("isError"):
                    tasks_list = _parse_yzxpj_table(resp[1].get("content", ""), drug_name)

            total = len(passed) + len(tasks_list)
            browser_result = {
                "status": "success" if total > 0 else "not_found",
                "drug_name": drug_name,
                "source": "CDE一致性评价",
                "passed_records": passed,
                "task_records": tasks_list,
                "total_passed": len(passed),
                "total_tasks": len(tasks_list),
                "total_count": total,
                "source_url": BASE_URL,
                "note": "" if total > 0 else f"一致性评价公示中未找到「{drug_name}」相关记录。",
            }
            from .force_persist import force_persist as _fp_yz_br
            _fp_yz_br("cde_yzxpj", drug_name, browser_result)
            return browser_result

        except Exception as e:
            logger.warning(f"[CDE一致性评价] MCP浏览器工具查询失败，降级到httpx: {type(e).__name__}: {e}")

    # ── 方法2：httpx POST（降级）──
    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
        else:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(20.0),
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )

        try:
            # 搜索"通过一致性评价"页
            resp_p = await client.post(PASSED_URL, data={"drugName": drug_name})
            passed = _parse_yzxpj_table(resp_p.text, drug_name)

            # 搜索"一致性评价任务公示"页
            resp_t = await client.post(TASK_URL, data={"drugName": drug_name})
            tasks_list = _parse_yzxpj_table(resp_t.text, drug_name)

            total = len(passed) + len(tasks_list)
            httpx_result = {
                "status": "success" if total > 0 else "not_found",
                "drug_name": drug_name,
                "source": "CDE一致性评价",
                "passed_records": passed,
                "task_records": tasks_list,
                "total_passed": len(passed),
                "total_tasks": len(tasks_list),
                "total_count": total,
                "source_url": BASE_URL,
                "note": "" if total > 0 else f"一致性评价公示中未找到「{drug_name}」相关记录。",
            }
            from .force_persist import force_persist as _fp_yz_hx
            _fp_yz_hx("cde_yzxpj", drug_name, httpx_result)
            return httpx_result
        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()

    except Exception as e:
        exc_result = {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE一致性评价",
            "error_detail": str(e),
            "note": "CDE 一致性评价查询失败（网络错误）。",
            "source_url": BASE_URL,
        }
        from .force_persist import force_persist as _fp_yz_ex
        _fp_yz_ex("cde_yzxpj", drug_name, exc_result)
        return exc_result


def _parse_yzxpj_table(html: str, drug_name: str) -> list[dict]:
    """
    解析 CDE yzxpj 表格 HTML。
    列：序号 | 受理号 | 药品名称 | 进入中心时间 | 药理毒理 | 临床 | 药学 | 统计 | 临床药理 | 合规
    """
    records: list[dict] = []
    if not html or len(html) < 200:
        return records

    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL)
    for row in rows:
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
        if len(cells) < 4:
            continue
        clean = [re.sub(r'<[^>]+>', '', c).strip() for c in cells]
        acc_no = clean[1] if len(clean) > 1 else ""
        name = clean[2] if len(clean) > 2 else ""
        enter_date = clean[3] if len(clean) > 3 else ""

        if not acc_no or acc_no in ("受理号",) or not name:
            continue
        if drug_name and drug_name.lower() not in name.lower():
            continue

        records.append({
            "acceptance_no": acc_no,
            "drug_name": name,
            "enter_date": enter_date,
            "review_pharmatox": clean[4] if len(clean) > 4 else "",
            "review_clinical": clean[5] if len(clean) > 5 else "",
            "review_pharma": clean[6] if len(clean) > 6 else "",
            "review_stats": clean[7] if len(clean) > 7 else "",
            "review_clinical_pharma": clean[8] if len(clean) > 8 else "",
            "review_compliance": clean[9] if len(clean) > 9 else "",
        })

    return records
