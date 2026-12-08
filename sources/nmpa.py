"""
数据源：NMPA 国家药监局（中国）
查询中国上市药品信息

实现策略：
  1. Playwright 浏览器自动化（主路径）
  2. 拦截 NMPA JSON API 响应获取结构化数据
  3. HTML 解析作为备用方案
  4. 反检测：随机延迟 / 真实 UA / 禁用 webdriver 标记

三态 status 契约：success / not_found / error

用法：
    from sources.nmpa import query, get_source_name
    result = await query("metformin")
"""

from __future__ import annotations

import asyncio
import json
import logging
from browser_runtime import browser_launch_options
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import config

from .base import BaseDataSource, DataSourceResult

logger = logging.getLogger(__name__)

try:
    from playwright.async_api import (
        async_playwright,
        Browser,
        Page,
        BrowserContext,
        TimeoutError as PwTimeoutError,
    )
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    from browser_pool import BrowserPool, get_browser_pool
    BROWSER_POOL_AVAILABLE = True
except ImportError:
    BROWSER_POOL_AVAILABLE = False

try:
    from .force_persist import force_persist as _fp
    FORCE_PERSIST_AVAILABLE = True
except ImportError:
    FORCE_PERSIST_AVAILABLE = False

NMPA_SEARCH_URL = "https://www.nmpa.gov.cn/datasearch/home-index.html"
NMPA_SEARCH_RESULT_URL = "https://www.nmpa.gov.cn/datasearch/search-result.html"
NMPA_API_URL = "https://www.nmpa.gov.cn/datasearch/data/nmpadata/search"

NMPA_CATEGORY_IDS = {
    "yp_domestic": "ff80808183cad75001840881f848179f",
    "yp_import": "ff80808183cad750018408828f8f179f",
    "yp_chinese": "ff80808183cad750018408838f90179f",
}

PAGE_TIMEOUT = 30000
SEARCH_TIMEOUT = 20000
MAX_RESULTS = 20

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/136.0.0.0 Safari/537.36 Edg/136.0.0.0"
    ),
]

VIEWPORTS = [
    {"width": 1600, "height": 1200},
    {"width": 1440, "height": 1080},
    {"width": 1920, "height": 1080},
    {"width": 1536, "height": 960},
]


def _random_delay(min_s: float = 1.0, max_s: float = 3.0) -> float:
    return random.uniform(min_s, max_s)


def _pick_user_agent() -> str:
    return random.choice(USER_AGENTS)


def _pick_viewport() -> dict:
    return random.choice(VIEWPORTS)


def _normalize_text(value: str) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def _extract_approval_info(record: dict) -> dict:
    fields = {}

    field_mappings = {
        "药品名称": ["NAME", "name", "药品名称", "DRUG_NAME", "drugName"],
        "批准文号": ["APPROVAL_NUMBER", "approvalNumber", "批准文号", "LICENSE_NUMBER", "licenseNumber"],
        "生产企业": ["MANUFACTURER", "manufacturer", "生产企业", "COMPANY_NAME", "companyName", "PRODUCTION_ENTERPRISE"],
        "剂型": ["DOSAGE_FORM", "dosageForm", "剂型", "DOSAGE", "dosage"],
        "规格": ["SPECIFICATION", "specification", "规格", "SPEC", "spec"],
        "注册分类": ["REGISTRATION_CATEGORY", "registrationCategory", "注册分类", "REGISTER_CATEGORY", "registerCategory"],
        "上市许可持有人": ["MARKETING_AUTH_HOLDER", "marketingAuthHolder", "上市许可持有人", "HOLDER", "holder", "MAH"],
        "批准日期": ["APPROVAL_DATE", "approvalDate", "批准日期", "APPROVE_DATE", "approveDate"],
        "原批准文号": ["ORIGINAL_APPROVAL_NUMBER", "originalApprovalNumber", "原批准文号"],
        "药品本位码": ["DRUG_CODE", "drugCode", "药品本位码", "STANDARD_CODE", "standardCode"],
    }

    for cn_name, keys in field_mappings.items():
        for key in keys:
            val = record.get(key, "")
            if val and str(val).strip():
                fields[cn_name] = _normalize_text(str(val))
                break

    return fields


def _parse_api_response(api_data: dict) -> List[dict]:
    results = []

    try:
        data_list = api_data.get("data", {})
        if isinstance(data_list, dict):
            items = data_list.get("list", data_list.get("items", data_list.get("records", [])))
        elif isinstance(data_list, list):
            items = data_list
        else:
            items = []

        for item in items:
            if not isinstance(item, dict):
                continue
            info = _extract_approval_info(item)
            if info:
                info["_raw"] = item
                results.append(info)
    except Exception as e:
        logger.warning(f"[NMPA] 解析API响应异常: {e}")

    return results


def _parse_html_results(page: Page) -> List[dict]:
    results = []

    try:
        rows = page.query_selector_all("table tbody tr, .search-result-item, .list-item, .el-table__row")
        if not rows:
            rows = page.query_selector_all("[class*='result'], [class*='item'], [class*='row']")

        for row in rows[:MAX_RESULTS]:
            text = _normalize_text(row.inner_text())
            if not text or len(text) < 5:
                continue

            info = {}
            for line in text.split("\n"):
                for sep in ["：", ":"]:
                    if sep in line:
                        key, _, val = line.partition(sep)
                        key = _normalize_text(key)
                        val = _normalize_text(val)
                        if key and val:
                            info[key] = val
                        break

            if info:
                results.append(info)
    except Exception as e:
        logger.warning(f"[NMPA] HTML解析异常: {e}")

    return results


async def _create_browser_context(playwright_instance=None) -> tuple:
    viewport = _pick_viewport()
    ua = _pick_user_agent()

    if playwright_instance is None:
        pw_manager = async_playwright()
        pw = await pw_manager.__aenter__()
    else:
        pw_manager = None
        pw = playwright_instance

    browser = await pw.chromium.launch(**browser_launch_options(
        headless=True,
        channel="msedge",
        args=[
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
            "--exclude-switches=enable-automation",
            "--disable-automation",
            "--disable-infobars",
            "--disable-extensions",
            "--disable-gpu",
            f"--window-size={viewport['width']},{viewport['height']}",
        ],
    ))

    context = await browser.new_context(
        user_agent=ua,
        extra_http_headers={
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        },
        viewport=viewport,
    )

    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
        window.chrome = { runtime: {} };
    """)

    return browser, context, pw_manager


async def _search_via_playwright(drug_name: str) -> dict:
    browser = None
    context = None
    pw_manager = None
    api_responses: List[dict] = []

    try:
        browser, context, pw_manager = await _create_browser_context()
        page = await context.new_page()

        async def _handle_api_response(response):
            try:
                url = response.url
                if "nmpadata/search" in url and response.status == 200:
                    body = await response.json()
                    api_responses.append(body)
            except Exception:
                pass

        page.on("response", _handle_api_response)

        await page.goto(
            NMPA_SEARCH_URL,
            wait_until="domcontentloaded",
            timeout=PAGE_TIMEOUT,
        )
        await asyncio.sleep(_random_delay(2.0, 4.0))

        search_input = None
        selectors = [
            "input[placeholder*='搜索']",
            "input[placeholder*='查询']",
            "input[placeholder*='请输入']",
            "input.search-input",
            "input[type='text']",
            ".search-box input",
            "#searchInput",
            "#searchValue",
            "input.el-input__inner",
        ]

        for sel in selectors:
            try:
                search_input = await page.wait_for_selector(sel, timeout=5000)
                if search_input:
                    break
            except PwTimeoutError:
                continue

        if not search_input:
            logger.warning("[NMPA] 未找到搜索输入框，尝试直接访问搜索结果页")
            search_url = f"{NMPA_SEARCH_RESULT_URL}?searchValue={quote(drug_name)}"
            await page.goto(search_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
            await asyncio.sleep(_random_delay(2.0, 4.0))
        else:
            await search_input.click()
            await asyncio.sleep(0.3)
            await search_input.fill("")
            await asyncio.sleep(0.2)

            for char in drug_name:
                await search_input.type(char, delay=random.randint(50, 150))
            await asyncio.sleep(_random_delay(0.5, 1.5))

            search_btn = None
            btn_selectors = [
                "button.search-btn",
                "button[class*='search']",
                "button.el-button--primary",
                ".search-btn",
                "button:has-text('搜索')",
                "button:has-text('查询')",
                "button:has-text('搜 索')",
            ]

            for sel in btn_selectors:
                try:
                    search_btn = await page.wait_for_selector(sel, timeout=3000)
                    if search_btn:
                        break
                except PwTimeoutError:
                    continue

            if search_btn:
                await search_btn.click()
            else:
                await page.keyboard.press("Enter")

            await asyncio.sleep(_random_delay(2.0, 5.0))

            try:
                await page.wait_for_load_state("networkidle", timeout=SEARCH_TIMEOUT)
            except PwTimeoutError:
                pass

        all_results = []

        if api_responses:
            for resp_data in api_responses:
                parsed = _parse_api_response(resp_data)
                all_results.extend(parsed)
            logger.info(f"[NMPA] 从API拦截获取 {len(all_results)} 条结果")

        if not all_results:
            html_results = _parse_html_results(page)
            all_results.extend(html_results)
            logger.info(f"[NMPA] 从HTML解析获取 {len(html_results)} 条结果")

        if not all_results:
            page_text = _normalize_text(await page.inner_text("body"))
            no_result_indicators = ["暂无数据", "没有找到", "未查询到", "0 条结果", "0条记录", "无匹配"]
            if any(ind in page_text for ind in no_result_indicators):
                return {
                    "status": "not_found",
                    "drug_name": drug_name,
                    "source": "NMPA",
                    "total_count": 0,
                    "approvals": [],
                    "note": "NMPA数据库中未找到匹配的药品记录",
                }

        all_results = all_results[:MAX_RESULTS]

        return {
            "status": "success",
            "drug_name": drug_name,
            "source": "NMPA",
            "total_count": len(all_results),
            "approvals": all_results,
            "query_time": datetime.now().isoformat(),
            "search_url": page.url,
        }

    except PwTimeoutError as e:
        logger.error(f"[NMPA] 页面超时: {e}")
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "NMPA",
            "error_message": f"NMPA查询超时: {str(e)}",
            "error_type": "timeout",
        }
    except Exception as e:
        logger.error(f"[NMPA] Playwright查询异常: {type(e).__name__}: {e}")
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "NMPA",
            "error_message": f"NMPA查询失败: {str(e)}",
            "error_type": type(e).__name__,
        }
    finally:
        try:
            if context:
                await context.close()
            if browser:
                await browser.close()
            if pw_manager:
                await pw_manager.__aexit__(None, None, None)
        except Exception:
            pass


async def _search_via_browser_pool(drug_name: str) -> dict:
    try:
        pool = BrowserPool.get_instance()
        await pool.initialize()
        context, page = await pool.acquire()

        api_responses: List[dict] = []

        async def _handle_api_response(response):
            try:
                url = response.url
                if "nmpadata/search" in url and response.status == 200:
                    body = await response.json()
                    api_responses.append(body)
            except Exception:
                pass

        page.on("response", _handle_api_response)

        try:
            await page.goto(
                NMPA_SEARCH_URL,
                wait_until="domcontentloaded",
                timeout=PAGE_TIMEOUT,
            )
            await asyncio.sleep(_random_delay(2.0, 4.0))

            search_input = None
            for sel in [
                "input[placeholder*='搜索']",
                "input[placeholder*='查询']",
                "input[placeholder*='请输入']",
                "input[type='text']",
                "input.el-input__inner",
            ]:
                try:
                    search_input = await page.wait_for_selector(sel, timeout=5000)
                    if search_input:
                        break
                except PwTimeoutError:
                    continue

            if search_input:
                await search_input.click()
                await asyncio.sleep(0.3)
                await search_input.fill("")
                await asyncio.sleep(0.2)
                for char in drug_name:
                    await search_input.type(char, delay=random.randint(50, 150))
                await asyncio.sleep(_random_delay(0.5, 1.5))

                search_btn = None
                for sel in [
                    "button.search-btn",
                    "button[class*='search']",
                    "button.el-button--primary",
                    "button:has-text('搜索')",
                ]:
                    try:
                        search_btn = await page.wait_for_selector(sel, timeout=3000)
                        if search_btn:
                            break
                    except PwTimeoutError:
                        continue

                if search_btn:
                    await search_btn.click()
                else:
                    await page.keyboard.press("Enter")

                await asyncio.sleep(_random_delay(2.0, 5.0))
            else:
                search_url = f"{NMPA_SEARCH_RESULT_URL}?searchValue={quote(drug_name)}"
                await page.goto(search_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
                await asyncio.sleep(_random_delay(2.0, 4.0))

            all_results = []

            if api_responses:
                for resp_data in api_responses:
                    parsed = _parse_api_response(resp_data)
                    all_results.extend(parsed)

            if not all_results:
                html_results = _parse_html_results(page)
                all_results.extend(html_results)

            if not all_results:
                page_text = _normalize_text(await page.inner_text("body"))
                no_result_indicators = ["暂无数据", "没有找到", "未查询到", "0 条结果", "0条记录"]
                if any(ind in page_text for ind in no_result_indicators):
                    return {
                        "status": "not_found",
                        "drug_name": drug_name,
                        "source": "NMPA",
                        "total_count": 0,
                        "approvals": [],
                        "note": "NMPA数据库中未找到匹配的药品记录",
                    }

            all_results = all_results[:MAX_RESULTS]

            return {
                "status": "success",
                "drug_name": drug_name,
                "source": "NMPA",
                "total_count": len(all_results),
                "approvals": all_results,
                "query_time": datetime.now().isoformat(),
                "search_url": page.url,
            }

        finally:
            await pool.release(page)

    except Exception as e:
        logger.warning(f"[NMPA] 浏览器池查询失败，回退到独立实例: {e}")
        return await _search_via_playwright(drug_name)


class NMPASource(BaseDataSource):
    def get_source_name(self) -> str:
        return "NMPA"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        if not drug_name or not drug_name.strip():
            result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "NMPA",
                "error_message": "药品名称不能为空",
            }
            return result

        if not config.ENABLE_NMPA:
            result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "NMPA",
                "error_message": "NMPA数据源已禁用（配置文件关闭）",
            }
            if FORCE_PERSIST_AVAILABLE:
                _fp("nmpa", drug_name, result)
            return result

        if not PLAYWRIGHT_AVAILABLE:
            result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "NMPA",
                "error_message": "Playwright未安装，NMPA数据源不可用（pip install playwright && playwright install）",
            }
            if FORCE_PERSIST_AVAILABLE:
                _fp("nmpa", drug_name, result)
            return result

        if BROWSER_POOL_AVAILABLE:
            result = await _search_via_browser_pool(drug_name)
        else:
            result = await _search_via_playwright(drug_name)

        if FORCE_PERSIST_AVAILABLE:
            _fp("nmpa", drug_name, result)

        return result


_source = NMPASource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str) -> dict:
    return await _source.query(drug_name)
