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
from html import unescape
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


def _explicit_zero_response(content: str, visible: str) -> bool:
    # Match a complete displayed zero-result message, not conditional help text
    # such as "若未查询到相关记录，请重试" or a hidden script template.
    pattern = (
        r'(?:查询|检索|搜索)?(?:结果[：:]?\s*)?'
        r'(?:no (?:results|records|matches)(?: found)?|(?:0|zero)\s+(?:results|records)|'
        r'(?:未(?:查(?:询)?到|检索到|找到|检出)|没有|无|暂无)(?:任何|相关|符合条件的)?(?:查询)?(?:数据|结果|记录)|共\s*0\s*条)'
        r'[。.!！]?'
    )
    displayed = [visible, *visible.splitlines()]
    for block in re.findall(r'<(?:p|td|div|span|li)\b[^>]*>(.*?)</(?:p|td|div|span|li)\s*>', content, re.I | re.S):
        displayed.append(unescape(re.sub(r'<[^>]+>', ' ', block)))
    return any(re.fullmatch(pattern, re.sub(r'\s+', ' ', text).strip(), re.I) for text in displayed)


def _assess_page(content, drug_name: str, url: str, method: str) -> dict:
    """Require recognizable evidence; an empty parse is not a negative search."""
    page = {"url": url, "method": method, "status": "error", "records": [],
            "response_content": content, "query": drug_name}
    if not isinstance(content, str) or not content.strip():
        page.update(error_type="invalid_response", error_detail="页面内容为空或不是文字")
        return page
    displayed_content = re.sub(r'<!--.*?-->|<(?:script|style)\b[^>]*>.*?</(?:script|style)>', '', content, flags=re.I | re.S)
    visible = unescape(re.sub(r'<[^>]+>', ' ', displayed_content))
    if re.search(r'access denied|forbidden|captcha|verify your browser|验证码|请先登录|访问被拒绝', visible, re.I):
        page.update(error_type="access_blocked", error_detail="页面包含访问限制或验证信息")
        return page
    rows = _table_rows(displayed_content)
    valid = _parse_yzxpj_table(displayed_content, "")
    matched = [r for r in valid if drug_name.casefold() in r["drug_name"].casefold()]
    header = "受理号" in visible and "药品名称" in visible
    malformed = sum(bool(row) and not any("受理号" in cell for cell in row)
                    and (len(row) < 4 or not row[1] or not row[2]) for row in rows)
    explicit_zero = _explicit_zero_response(displayed_content, visible)
    page.update(records=matched, parsed_record_count=len(valid), matching_record_count=len(matched),
                malformed_row_count=malformed, explicit_zero=explicit_zero)
    if matched:
        page["status"] = "success" if header and not malformed and not explicit_zero else "partial"
        page["note"] = "取得匹配记录；未验证全部分页或产品身份。"
    elif explicit_zero and not valid and not malformed:
        page["status"] = "not_found"
        page["note"] = "页面明确返回本检索零结果。"
    elif valid:
        page.update(status="partial", note="取得列表但没有匹配药名；未证实查询过滤或全部分页，不能判定未检出。")
    else:
        page.update(error_type="unrecognized_response", error_detail="未识别有效记录或明确零结果信息")
    return page


def _mcp_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list) and content and all(
        isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
        for block in content
    ):
        return "\n".join(block["text"] for block in content)
    return None


def _mcp_pages(response, drug_name: str) -> list[dict]:
    pages = []
    shape_valid = isinstance(response, (list, tuple)) and len(response) == 2
    for index, url in enumerate((PASSED_URL, TASK_URL)):
        item = response[index] if shape_valid else None
        invalid_flag = isinstance(item, dict) and "isError" in item and not isinstance(item["isError"], bool)
        if not isinstance(item, dict) or invalid_flag or item.get("isError"):
            pages.append({"url": url, "method": "mcp", "status": "error", "records": [],
                          "query": drug_name, "raw_response": item,
                          "error_type": "mcp_tool_error" if isinstance(item, dict) and item.get("isError") is True else "invalid_response",
                          "error_detail": "MCP工具失败或未返回对应页面的有效结构"})
        else:
            page = _assess_page(_mcp_text(item.get("content")), drug_name, url, "mcp")
            page["raw_response"] = item
            pages.append(page)
    return pages


def _result(drug_name: str, pages: list[dict], attempts: list[dict]) -> DataSourceResult:
    passed, tasks = (pages[index]["records"] for index in range(2))
    states = [page["status"] for page in pages]
    total = len(passed) + len(tasks)
    if all(state == "not_found" for state in states):
        status, note = "not_found", "两个公示页面均明确返回本检索零结果；不代表未批准或无参比。"
    elif total and all(state in ("success", "not_found") for state in states):
        status, note = "success", "取得匹配公示记录；未验证全部分页、批准状态或产品身份。"
    elif total or "partial" in states:
        status, note = "partial", "仅取得部分或未确认匹配范围；不能据此判定全部公示未检出。"
    else:
        status, note = "error", "公示获取或解析失败，不能判定药品未检出。"
    result = {"status": status, "drug_name": drug_name, "source": get_source_name(),
              "passed_records": passed, "task_records": tasks, "total_passed": len(passed),
              "total_tasks": len(tasks), "total_count": total, "source_url": BASE_URL,
              "note": note, "attempts": attempts,
              "query_context": {"query": drug_name, "page_urls": [PASSED_URL, TASK_URL]},
              "coverage": {"method": pages[0]["method"], "page_statuses": states,
                           "pagination_complete": False, "product_identity_verified": False}}
    errors = [page["error_detail"] for page in pages if page.get("error_detail")]
    if errors:
        result["error_detail"] = "; ".join(errors)
    from .force_persist import force_persist
    force_persist("cde_yzxpj", drug_name, result)
    return result


async def query(drug_name: str) -> DataSourceResult:
    """
    查询 CDE 仿制药质量与疗效一致性评价公示信息。

    返回：
      {
        "status": "success" | "partial" | "not_found" | "error",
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
    attempts = []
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

            pages = _mcp_pages(resp, drug_name)
            attempts.append({"method": "mcp", "raw_response": resp, "pages": pages})
            # Retain obtained records and incomplete scope. Only an unsuccessful
            # acquisition falls back; the fallback never erases its failed context.
            if any(page["records"] or page["status"] == "partial" for page in pages) or all(
                page["status"] == "not_found" for page in pages
            ):
                return _result(drug_name, pages, attempts)
        except Exception as e:
            attempts.append({"method": "mcp", "query": drug_name, "page_urls": [PASSED_URL, TASK_URL],
                             "error_type": type(e).__name__, "error_detail": str(e)})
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
            pages = []
            for url in (PASSED_URL, TASK_URL):
                page = {"url": url, "method": "httpx", "query": drug_name, "status": "error", "records": []}
                try:
                    response = await client.post(url, data={"drugName": drug_name})
                    page.update(http_status=response.status_code, response_content=response.text)
                    response.raise_for_status()
                    page.update(_assess_page(response.text, drug_name, url, "httpx"))
                except Exception as e:
                    page.update(error_type=type(e).__name__, error_detail=str(e))
                pages.append(page)
            attempts.append({"method": "httpx", "pages": pages})
            return _result(drug_name, pages, attempts)
        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()

    except Exception as e:
        pages = [{"url": url, "method": "httpx", "query": drug_name, "status": "error", "records": [],
                  "error_type": type(e).__name__, "error_detail": str(e)} for url in (PASSED_URL, TASK_URL)]
        attempts.append({"method": "httpx", "pages": pages})
        return _result(drug_name, pages, attempts)


def _table_rows(content: str) -> list[list[str]]:
    rows = []
    if re.search(r'<tr\b', content, re.I):
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr\s*>', content, re.I | re.S):
            cells = re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]\s*>', row, re.I | re.S)
            rows.append([unescape(re.sub(r'<[^>]+>', '', cell)).strip() for cell in cells])
    else:
        for line in content.splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and all(re.fullmatch(r':?-{3,}:?', cell) for cell in cells):
                continue
            rows.append(cells)
    return rows


def _parse_yzxpj_table(html: str, drug_name: str) -> list[dict]:
    """
    解析 CDE yzxpj 表格 HTML。
    列：序号 | 受理号 | 药品名称 | 进入中心时间 | 药理毒理 | 临床 | 药学 | 统计 | 临床药理 | 合规
    """
    records: list[dict] = []
    if not isinstance(html, str) or not html.strip():
        return records

    for clean in _table_rows(html):
        if len(clean) < 4:
            continue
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
