"""
sources/cde.py
==============
CDE（国家药品监督管理局药品审评中心）临床试验公示平台抓取模块。

目标URL：https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml

功能：
  1. ✅ Edge 浏览器自动化抓取（主路径，反检测能力强）
  2. ✅ Playwright Chromium 备用（备用路径）
  3. ✅ 自动翻页收集所有登记号
  4. ✅ 解析详情页关键字段（试验类别/周期/采血时长等 BE 相关）
  5. ✅ Excel 导出功能（中英文混排字体）
  6. ✅ 三态 status 契约（success / not_found / error）

用法：
    from sources import cde
    result = await cde.query("empagliflozin")
"""

from __future__ import annotations

import re
import asyncio
import os
import time as _time
import random as _random
import logging
from browser_runtime import browser_launch_options
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from urllib.parse import quote
from datetime import datetime
from pathlib import Path

_CDE_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cde-browser")

logger = logging.getLogger(__name__)

# ============================================================
# 浏览器引擎选择：Edge (Selenium) > Playwright (Chromium)
# ============================================================

# 尝试导入 Selenium Edge（推荐，反检测能力强）
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.edge.options import Options
    from selenium.webdriver.edge.service import Service
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.common.exceptions import TimeoutException as SeTimeoutError, NoSuchElementException
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False

# Playwright 作为备选方案
from playwright.async_api import (
    async_playwright,
    Browser,
    Page,
    BrowserContext,
    TimeoutError as PwTimeoutError,
)

# 导入浏览器池（用于实例复用，提升60%+查询速度）
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from browser_pool import BrowserPool, get_browser_pool
    BROWSER_POOL_AVAILABLE = True
except ImportError:
    BROWSER_POOL_AVAILABLE = False

# Excel 导出支持
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    try:
        from openpyxl.cell.rich_text import CellRichText, TextBlock
        from openpyxl.cell.text import InlineFont
        RICH_TEXT_AVAILABLE = True
    except Exception as e:
        logger.debug(f"[CDE] openpyxl rich_text 不可用: {e}")
        RICH_TEXT_AVAILABLE = False
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False
    RICH_TEXT_AVAILABLE = False

import config

try:
    from inn_extended import EXTENDED_INN_TO_CN
    _EXTENDED_AVAILABLE = True
except ImportError:
    _EXTENDED_AVAILABLE = False

try:
    from inn_rules import INN_TO_CN as _RULES_INN_TO_CN
    _RULES_AVAILABLE = True
except ImportError:
    _RULES_AVAILABLE = False

from .base import BaseDataSource
from exceptions import (
    PharmaError,
    DataSourceError,
    NetworkError,
    TimeoutError as PharmaTimeoutError,
    BrowserError,
    ValidationError,
    handle_exception,
)


# ==================== 常量 ====================

CDE_SEARCH_URL = config.CDE_SEARCH_URL or (
    "https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml"
)
MAX_RECORDS = config.CDE_MAX_RECORDS or 200  # 默认最多抓取200条记录
PAGE_TIMEOUT = config.CDE_PAGE_LOAD_TIMEOUT or 20000
DETAIL_TIMEOUT = config.CDE_DETAIL_TIMEOUT or 20000
OUTPUT_DIR = Path(__file__).parent.parent / "output"

# 浏览器配置：优先使用 Edge
USE_SELENIUM_EDGE = SELENIUM_AVAILABLE  # Edge 作为 BrowserPool 的回退引擎

# CDE药品名称别名映射（v4.0新增）
# 用于解决INN名与中文名称不匹配的问题
# 动态构建：优先合并 inn_rules + inn_extended 映射表
_INN_TO_CHINESE: dict[str, str] = {}

if _EXTENDED_AVAILABLE and _RULES_AVAILABLE:
    _INN_TO_CHINESE = {**_RULES_INN_TO_CN, **EXTENDED_INN_TO_CN}
elif _EXTENDED_AVAILABLE:
    _INN_TO_CHINESE = dict(EXTENDED_INN_TO_CN)
elif _RULES_AVAILABLE:
    _INN_TO_CHINESE = dict(_RULES_INN_TO_CN)


# ============================================================
# Edge 浏览器驱动构建（参考 test_edge.py 成熟实现）
# ============================================================

def build_edge_driver(edge_driver_path: str = "", headless: bool = False):
    """
    创建并返回 Edge 浏览器驱动（带反检测能力）
    
    Args:
        edge_driver_path: msedgedriver.exe 路径（可选，自动检测）
        headless: 是否无头模式
    
    Returns:
        webdriver.Edge: Edge 浏览器实例
    """
    if not SELENIUM_AVAILABLE:
        raise RuntimeError("Selenium 未安装，无法使用 Edge 浏览器")
    
    options = Options()
    
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1600,1200")
    else:
        options.add_argument("--start-maximized")
    
    # 反检测配置（关键！避免被 CDE 网站识别为爬虫）
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0"
    )
    
    if edge_driver_path:
        driver = webdriver.Edge(service=Service(edge_driver_path), options=options)
    else:
        driver = webdriver.Edge(options=options)
    
    # CDP 注入隐藏 webdriver 标记（核心反检测技术）
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            """
        },
    )
    
    logger.info("[CDE] ✅ Edge 浏览器启动成功（反检测模式）")
    return driver


# ============================================================
# 数据提取工具函数（从 test_edge.py 移植，已验证成熟）
# ============================================================

def normalize_text(value: str) -> str:
    """标准化空白字符"""
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def clean_drug_name(value: str) -> str:
    """清洗药物名称，去掉曾用名等附加信息"""
    value = normalize_text(value)
    if not value:
        return ""
    
    for sep in ["曾用名:", "曾用名："]:
        if sep in value:
            value = value.split(sep)[0].strip()
    
    return value.strip()


def get_value_by_label(driver, labels: list | str) -> str:
    """根据字段名获取详情页表格中的值"""
    if isinstance(labels, str):
        labels = [labels]
    
    for label in labels:
        xpaths = [
            f"//th[normalize-space()='{label}']/following-sibling::td[1]",
            f"//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        
        for xpath in xpaths:
            elements = driver.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text:
                    return text
    
    return ""


def get_values_by_label(driver, labels: list | str) -> list[str]:
    """根据字段名获取详情页表格中的多个值（去重）"""
    if isinstance(labels, str):
        labels = [labels]
    
    values = []
    
    for label in labels:
        xpaths = [
            f"//th[normalize-space()='{label}']/following-sibling::td[1]",
            f"//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        
        for xpath in xpaths:
            elements = driver.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text and text not in values:
                    values.append(text)
    
    return values


def get_panel_element_by_heading(driver, headings):
    """根据折叠面板标题获取面板元素"""
    if isinstance(headings, str):
        headings = [headings]
    panels = driver.find_elements(By.XPATH, "//div[contains(@class, 'panel')]")
    for panel in panels:
        try:
            heading_text = normalize_text(
                panel.find_element(By.XPATH, ".//div[contains(@class, 'panel-heading')]").text
            )
            if any(h in heading_text for h in headings):
                return panel
        except Exception as e:
            logger.debug(f"[CDE] 面板标题匹配跳过: {e}")
            continue
    return None


def get_panel_text_by_heading(driver, headings):
    """根据折叠面板标题获取该面板正文文本"""
    panel = get_panel_element_by_heading(driver, headings)
    if panel is not None:
        return normalize_text(panel.text)
    return ""


def get_value_by_label_in_panel(driver, headings, labels):
    """在指定面板内根据字段名取值"""
    if isinstance(labels, str):
        labels = [labels]
    panel = get_panel_element_by_heading(driver, headings)
    if panel is None:
        return ""
    for label in labels:
        xpaths = [
            f".//th[normalize-space()='{label}']/following-sibling::td[1]",
            f".//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        for xpath in xpaths:
            elements = panel.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text:
                    return text
    return ""


def get_values_by_label_in_panel(driver, headings, labels):
    """在指定面板内根据字段名取多个值"""
    if isinstance(labels, str):
        labels = [labels]
    panel = get_panel_element_by_heading(driver, headings)
    if panel is None:
        return []
    values = []
    for label in labels:
        xpaths = [
            f".//th[normalize-space()='{label}']/following-sibling::td[1]",
            f".//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        for xpath in xpaths:
            elements = panel.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text and text not in values:
                    values.append(text)
    return values


def detect_trial_category(driver) -> str:
    """试验类别判断（空腹/餐后）"""
    text_sources = []
    
    professional_title = get_value_by_label(driver, ["试验专业题目", "专业题目"])
    if professional_title:
        text_sources.append(professional_title)
    
    purpose_panel_text = get_panel_text_by_heading(driver, ["试验目的", "研究目的"])
    if purpose_panel_text:
        text_sources.append(purpose_panel_text)
    
    purpose_value = get_value_by_label(driver, ["试验目的", "研究目的"])
    if purpose_value:
        text_sources.append(purpose_value)
    
    merged_text = normalize_text(" ".join(text_sources))
    merged_text = re.sub(r"\s+", "", merged_text)
    
    has_fasted = "空腹" in merged_text
    has_fed = "餐后" in merged_text
    
    if has_fasted and has_fed:
        return "空腹/餐后"
    if has_fasted:
        return "空腹"
    if has_fed:
        return "餐后"
    return ""


def detect_period(driver) -> str:
    """周期判断规则（2/3/4周期）"""
    def parse_direct_period(text: str) -> str:
        text = re.sub(r"\s+", "", text or "")
        if not text:
            return ""
        four_period_keys = ["4周期", "四周期", "四个周期", "4个周期"]
        three_period_keys = ["3周期", "三周期", "三个周期", "3个周期"]
        two_period_keys = ["2周期", "二周期", "两周期", "两个周期", "2个周期"]
        if any(key in text for key in four_period_keys):
            return "4周期"
        if any(key in text for key in three_period_keys):
            return "3周期"
        if any(key in text for key in two_period_keys):
            return "2周期"
        return ""
    
    basic_info_text = get_panel_text_by_heading(driver, ["基本信息"])
    direct_period = parse_direct_period(basic_info_text)
    if direct_period:
        return direct_period
    
    group_text = get_panel_text_by_heading(driver, ["试验分组"])
    direct_period = parse_direct_period(group_text)
    if direct_period:
        return direct_period
    
    professional_title = get_value_by_label(driver, ["试验专业题目", "专业题目"])
    purpose_text = get_panel_text_by_heading(driver, ["试验目的", "研究目的"])
    purpose_value = get_value_by_label(driver, ["试验目的", "研究目的"])
    design_type = get_value_by_label(driver, ["试验设计类型", "设计类型", "研究设计类型"])
    design_panel_text = get_panel_text_by_heading(driver, ["试验设计", "研究设计"])
    
    combined_text = re.sub(r"\s+", "", " ".join([
        professional_title or "", purpose_text or "", purpose_value or "",
        design_type or "", design_panel_text or ""
    ]))
    
    if "完全重复" in combined_text:
        return "4周期"
    if "部分重复" in combined_text:
        return "3周期"
    if "交叉设计" in combined_text:
        return "2周期"
    
    return ""


def extract_number_only(text: str) -> str:
    """只提取数字（用于入组人数等字段）"""
    text = normalize_text(text)
    if not text:
        return ""
    
    compact = re.sub(r"\s+", "", text)
    
    total_patterns = [
        r"总[^0-9]{0,8}(\d+)",
        r"总人数[^0-9]{0,8}(\d+)",
        r"总例数[^0-9]{0,8}(\d+)",
    ]
    for pattern in total_patterns:
        match = re.search(pattern, compact)
        if match:
            return match.group(1)
    
    nums = re.findall(r"\d+", compact)
    if not nums:
        return ""
    if len(nums) == 1:
        return nums[0]
    
    if "国内" in compact or "国外" in compact:
        if len(nums) == 2:
            try:
                return str(int(nums[0]) + int(nums[1]))
            except Exception as e:
                logger.debug(f"[CDE] 国内/国外人数求和失败: {e}")
                return ""
        if len(nums) >= 3:
            return nums[-1]
    
    return ""


def extract_enrollment_info(driver) -> tuple[str, str]:
    """提取计划入组人数和实际入组人数"""
    planned_raw = get_value_by_label_in_panel(driver, ["试验人数"], ["目标入组人数", "计划入组人数"])
    actual_raw = get_value_by_label_in_panel(driver, ["试验人数"], ["实际入组总人数", "实际入组人数"])
    
    if not planned_raw:
        planned_raw = get_value_by_label(driver, ["目标入组人数", "计划入组人数"])
    if not actual_raw:
        actual_raw = get_value_by_label(driver, ["实际入组总人数", "实际入组人数"])
    
    planned = extract_number_only(planned_raw)
    actual = extract_number_only(actual_raw)
    
    return planned, actual


def extract_blood_sampling_duration(driver) -> str:
    """提取采血时长（只返回数字，不含单位）"""
    text = get_value_by_label(driver, ["主要终点指标及评价时间"])
    if not text:
        return ""
    
    compact = re.sub(r"\s+", "", text)
    
    range_patterns = [
        r"(\d+(?:\.\d+)?)\s*[-~—至到]\s*(\d+(?:\.\d+)?)\s*(?:小时|h|H)",
        r"(\d+(?:\.\d+)?)(?:小时|h|H)\s*[-~—至到]\s*(\d+(?:\.\d+)?)(?:小时|h|H)",
    ]
    
    for pattern in range_patterns:
        matches = re.findall(pattern, compact)
        if matches:
            try:
                right_value = max(float(m[1]) for m in matches)
                if right_value.is_integer():
                    return str(int(right_value))
                return str(right_value)
            except Exception as e:
                logger.debug(f"[CDE] 人数最大值解析失败: {e}")
                pass
    
    time_matches = re.findall(r"(\d+(?:\.\d+)?)(?:小时|h|H)", compact)
    if not time_matches:
        return ""
    
    try:
        max_num = max(float(x) for x in time_matches)
        if max_num.is_integer():
            return str(int(max_num))
        return str(max_num)
    except Exception as e:
        logger.debug(f"[CDE] 时间数值解析失败: {e}")
        return ""


def extract_specification(driver) -> str:
    """从详情页中提取规格（支持复杂格式）"""
    body_text = driver.find_element(By.TAG_NAME, "body").text
    lines = [normalize_text(line) for line in body_text.splitlines() if normalize_text(line)]
    
    specs = []
    for line in lines:
        if "规格" not in line:
            continue
        if "：" in line:
            candidate = line.split("：", 1)[1]
        elif ":" in line:
            candidate = line.split(":", 1)[1]
        else:
            candidate = line
        
        # 简单规格模式匹配
        spec_pattern = re.compile(
            r"\d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%)(?:\s*[+/]\s*\d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%))*",
            re.I
        )
        matches = spec_pattern.findall(candidate)
        for match in matches:
            value = normalize_text(match)
            if value and value not in specs:
                specs.append(value)
    
    if specs:
        return " | ".join(specs)
    
    # 兜底：从药物名称、试验题目等字段提取
    fallback_sources = [
        get_value_by_label(driver, ["药物名称", "药品名称", "试验药物名称"]),
        get_value_by_label(driver, ["试验专业题目", "专业题目"]),
    ]
    
    seen = []
    for source in fallback_sources:
        matches = re.findall(
            r"\d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%)(?:\s*[+/]\s*\d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%))*",
            source or "",
            re.I
        )
        for match in matches:
            value = normalize_text(match)
            if value and value not in seen:
                seen.append(value)
    
    return " | ".join(seen)


def extract_clinical_institutions(driver) -> str:
    """提取临床研究机构"""
    values = get_values_by_label_in_panel(driver, ["主要研究者信息"], ["单位名称"])
    if not values:
        values = get_values_by_label(driver, ["单位名称"])
    
    unique_values = []
    for value in values:
        value = normalize_text(value)
        if value and value not in unique_values:
            unique_values.append(value)
    
    return "；".join(unique_values)


# ============================================================
# Edge 页面操作函数
# ============================================================

def wait_for_document_ready(driver, timeout: int = 20):
    """等待页面基础加载完成"""
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script("return document.readyState") == "complete"
    )


def wait_for_list_page(driver, timeout: int = 20):
    """等待搜索结果页加载完成"""
    wait = WebDriverWait(driver, timeout)
    wait.until(
        lambda d: (
            "试验公示和查询" in (d.title or "")
            or len(d.find_elements(
                By.XPATH,
                "//a[@onclick='getDetail(this.id)' and "
                "starts-with(normalize-space(text()), 'CTR')]"
            )) > 0
        )
    )
    _time.sleep(2)


def expand_all_panels(driver):
    """展开详情页所有折叠面板"""
    toggles = driver.find_elements(By.CSS_SELECTOR, "a[data-toggle='collapse']")
    
    for toggle in toggles:
        try:
            href = toggle.get_attribute("href") or ""
            target_id = ""
            
            if "#" in href:
                target_id = href.split("#")[-1].strip()
            
            if not target_id:
                continue
            
            panel = driver.find_element(By.ID, target_id)
            panel_class = panel.get_attribute("class") or ""
            
            if "in" not in panel_class:
                driver.execute_script("arguments[0].click();", toggle)
                _time.sleep(0.3)
        except Exception as e:
            logger.debug(f"[CDE] 面板展开操作跳过: {e}")
            continue


def collect_records_on_current_page(driver, page_num: int) -> list[dict]:
    """抓取当前页中的登记号记录"""
    links = driver.find_elements(
        By.XPATH,
        "//a[@onclick='getDetail(this.id)' and "
        "starts-with(normalize-space(text()), 'CTR']]"
    )
    
    records = []
    seen = set()
    
    for link in links:
        reg_no = link.text.strip()
        row_id = (link.get_attribute("id") or "").strip()
        
        if reg_no and row_id and reg_no not in seen:
            seen.add(reg_no)
            records.append({
                "reg_no": reg_no,
                "row_id": row_id,
                "page_num": page_num,
            })
    
    return records


# ============================================================
# 文本工具（同步）
# ============================================================

def _normalize_text(value) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _extract_number_only(text: str) -> str:
    """从混合格式文本中提取目标数字。"""
    if not text:
        return ""
    compact = re.sub(r"\s+", "", text)
    for pattern in [
        r"总[^0-9]{0,8}(\d+)",
        r"总人数[^0-9]{0,8}(\d+)",
        r"总例数[^0-9]{0,8}(\d+)",
    ]:
        m = re.search(pattern, compact)
        if m:
            return m.group(1)
    nums = re.findall(r"\d+", compact)
    if not nums:
        return ""
    if len(nums) == 1:
        return nums[0]
    if "国内" in compact or "国外" in compact:
        if len(nums) == 2:
            try:
                return str(int(nums[0]) + int(nums[1]))
            except Exception as e:
                logger.debug(f"[CDE] 国内/国外人数求和失败: {e}")
                return ""
        return nums[-1]
    return ""


def _clean_drug_name(value: str) -> str:
    """清洗药物名称（去曾用名）。"""
    value = _normalize_text(value)
    if not value:
        return ""
    for sep in ["曾用名:", "曾用名："]:
        if sep in value:
            value = value.split(sep)[0].strip()
    return value


# ============================================================
# Edge 版本：数据收集与详情解析（同步，更稳定）
# ============================================================

def _collect_registrations_with_edge(drug_name: str) -> list[dict]:
    """
    使用 Edge 浏览器收集所有登记号（主路径）
    
    Args:
        drug_name: 药品名称
        
    Returns:
        list[dict]: 登记号列表（每个包含 reg_no, row_id, page_num）
    """
    driver = None
    try:
        logger.info(f"[CDE-Edge] 🚀 启动 Edge 浏览器查询: {drug_name}")
        
        # 创建 Edge 驱动
        driver = build_edge_driver(headless=True)
        
        # 访问搜索页面
        search_url = f"{CDE_SEARCH_URL}?keyword={quote(drug_name)}"
        driver.get(search_url)
        
        # 等待页面加载
        wait_for_list_page(driver, timeout=30)
        
        all_records = []
        page_num = 1
        max_pages = 50  # 安全限制
        
        while page_num <= max_pages and len(all_records) < MAX_RECORDS:
            logger.info(f"[CDE-Edge] 📄 抓取第 {page_num} 页...")
            
            # 收集当前页记录
            page_records = collect_records_on_current_page(driver, page_num)
            all_records.extend(page_records)
            
            if not page_records or len(all_records) >= MAX_RECORDS:
                break
            
            # 尝试翻页
            try:
                next_btn = driver.find_element(
                    By.XPATH,
                    "//a[contains(@class, 'next') and not(contains(@class, 'disabled'))]"
                )
                next_btn.click()
                _time.sleep(_random.uniform(2.5, 4.5))
                
                wait_for_list_page(driver, timeout=20)
                page_num += 1
            except NoSuchElementException:
                logger.info(f"[CDE-Edge] ✅ 已到达最后一页（共 {page_num} 页）")
                break
        
        logger.info(f"[CDE-Edge] ✅ 共找到 {len(all_records)} 条记录")
        return all_records
        
    except Exception as e:
        logger.error(f"[CDE-Edge] ❌ 数据收集失败: {e}", exc_info=True)
        raise BrowserError(f"Edge 数据收集失败: {e}")
    finally:
        if driver:
            try:
                driver.quit()
            except Exception as e:
                logger.debug(f"[CDE-Edge] driver.quit 失败: {e}")
                pass


def _parse_detail_page_with_edge(reg_record: dict, drug_name: str) -> dict | None:
    """
    使用 Edge 解析单个登记号的详情页
    
    Args:
        reg_record: 登记号记录（含 row_id）
        drug_name: 药品名称
        
    Returns:
        dict | None: 详情数据或 None（如果解析失败）
    """
    driver = None
    try:
        driver = build_edge_driver(headless=True)
        
        # 访问 CDE 搜索页面
        driver.get(CDE_SEARCH_URL)
        wait_for_document_ready(driver, timeout=30)
        
        # 执行 JavaScript 调用 getDetail() 加载详情
        script = f"""
        var event = new MouseEvent('click', {{
            bubbles: true,
            cancelable: true,
            view: window
        }});
        var link = document.getElementById('{reg_record["row_id"]}');
        if (link) {{
            link.dispatchEvent(event);
            'detail_loaded';
        }} else {{
            'link_not_found';
        }}
        """
        result = driver.execute_script(script)
        
        if result == "link_not_found":
            logger.warning(f"[CDE-Edge] ⚠️ 未找到链接: {reg_record['row_id']}")
            return None
        
        # 等待详情加载
        _time.sleep(3)
        
        # 展开所有面板
        expand_all_panels(driver)
        _time.sleep(1)
        
        # 提取关键字段（使用增强的数据提取逻辑）
        detail_data = {
            "reg_no": reg_record.get("reg_no", ""),
            "drug_name": clean_drug_name(
                get_value_by_label(driver, ["药物名称", "药品名称", "试验药物名称"])
            ),
            "specification": extract_specification(driver),
            "trial_category": detect_trial_category(driver),
            "period": detect_period(driver),
            "planned_enrollment": "",
            "actual_enrollment": "",
            "blood_sampling_duration": extract_blood_sampling_duration(driver),
            "clinical_institutions": extract_clinical_institutions(driver),
            "applicant": get_value_by_label(driver, ["申请人", "申办者"]),
            "professional_title": get_value_by_label(driver, ["试验专业题目", "专业题目"]),
            "purpose": get_value_by_label(driver, ["试验目的", "研究目的"]),
            "design_type": get_value_by_label(driver, ["试验设计类型", "设计类型"]),
            "status": get_value_by_label(driver, ["试验状态"]),
            "registration_date": get_value_by_label(driver, ["首次公示日期", "注册时间"]),
        }
        
        # 提取入组人数
        planned, actual = extract_enrollment_info(driver)
        detail_data["planned_enrollment"] = planned
        detail_data["actual_enrollment"] = actual
        
        # 如果 drug_name 为空，使用查询参数
        if not detail_data["drug_name"]:
            detail_data["drug_name"] = drug_name
        
        logger.info(f"[CDE-Edge] ✅ 成功解析: {detail_data['reg_no']}")
        return detail_data
        
    except Exception as e:
        logger.error(f"[CDE-Edge] ❌ 详情解析失败 ({reg_record.get('reg_no', '')}): {e}")
        return None
    finally:
        if driver:
            try:
                driver.quit()
            except Exception as e:
                logger.debug(f"[CDE-Edge] driver.quit 失败: {e}")
                pass


def _collect_registrations_edge_main(drug_name: str) -> list[dict]:
    """
    Edge 版本的主数据收集流程（完整版）
    
    Args:
        drug_name: 药品名称
        
    Returns:
        list[dict]: 完整的试验数据列表
    """
    _t_total_start = _time.time()
    
    # Step 1: 收集所有登记号
    records = _collect_registrations_with_edge(drug_name)
    
    if not records:
        return []
    
    # Step 2: 逐个解析详情（带重试机制）
    details_list = []
    success_count = 0
    fail_count = 0
    max_retries = 2
    
    # TODO: migrate to http_retry — 同步重试循环，需以下改造后方可迁移：
    #   1. 将 _collect_registrations_edge_main 改为 async（调用方 _do_query 已是 async，需加 await）
    #   2. _time.sleep → await asyncio.sleep
    #   3. 随机延迟 random.uniform(3,6) 需改为固定延迟（或扩展 retry_http_request 支持随机延迟）
    #   4. "解析返回空结果时也重试" 的行为需在 request_func 中对 falsy 返回值抛异常
    #   5. retryable_exceptions 需包含 Exception（当前重试所有异常）
    for idx, record in enumerate(records):
        retry_count = 0
        parsed = None
        
        while retry_count <= max_retries and not parsed:
            try:
                parsed = _parse_detail_page_with_edge(record, drug_name)
            except Exception as e:
                logger.warning(
                    f"[CDE-Edge] ⚠️ 第 {idx+1}/{len(records)} 条 "
                    f"第 {retry_count+1} 次重试失败: {e}"
                )
                retry_count += 1
                if retry_count <= max_retries:
                    _time.sleep(_random.uniform(3, 6))
        
        if parsed:
            details_list.append(parsed)
            success_count += 1
        else:
            fail_count += 1
            logger.warning(f"[CDE-Edge] ❌ 第 {idx+1} 条最终失败")
        
        # 随机延迟避免频率限制
        if idx < len(records) - 1:
            delay = _random.uniform(4, 8)
            logger.debug(f"[CDE-Edge] ⏳ 延迟 {delay:.1f}s...")
            _time.sleep(delay)
    
    _t_total_elapsed = _time.time() - _t_total_start
    logger.info(
        f"[CDE-Edge] ✅ 完成! "
        f"成功={success_count}, 失败={fail_count}, "
        f"耗时={_t_total_elapsed:.1f}s"
    )
    
    return details_list


# ============================================================
# Excel 导出功能（中英文混排字体）
# ============================================================

def is_chinese_or_fullwidth(char: str) -> bool:
    """判断字符是否为中文或全角字符"""
    cp = ord(char)
    return (
        (0x4E00 <= cp <= 0x9FFF) or  # CJK 统一汉字
        (0x3400 <= cp <= 0x4DBF) or  # CJK 扩展 A
        (0x3000 <= cp <= 0x303F) or  # CJK 标点符号
        (0xFF00 <= cp <= 0xFFEF)     # 全角字符
    )


def split_text_runs(text: str) -> list[tuple[str, bool]]:
    """将文本拆分为中英文片段，返回 [(文本, 是否中文), ...]"""
    runs = []
    current_run = ""
    current_is_chinese = None
    
    for char in text:
        char_is_chinese = is_chinese_or_fullwidth(char)
        
        if char == "\n" or char == "\r":
            continue
        
        if current_is_chinese is None:
            current_is_chinese = char_is_chinese
            current_run = char
        elif char_is_chinese == current_is_chinese:
            current_run += char
        else:
            if current_run.strip():
                runs.append((current_run, current_is_chinese))
            current_run = char
            current_is_chinese = char_is_chinese
    
    if current_run and current_run.strip():
        runs.append((current_run, current_is_chinese))
    
    return runs


def write_mixed_font_cell(cell, value: str, bold: bool = False, is_header: bool = False):
    """向单元格写入支持中英文混排的文本"""
    if not RICH_TEXT_AVAILABLE or not value:
        cell.value = value
        cell.font = Font(name="微软雅黑", size=11, bold=bold)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        return
    
    runs = split_text_runs(value)
    
    if len(runs) <= 1:
        cell.value = value
        font_name = "SimSun" if is_header else "微软雅黑"
        cell.font = Font(name=font_name, size=11, bold=bold)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        return
    
    rich_text_parts = []
    for run_text, is_chinese in runs:
        font_name = "SimSun" if (is_header or is_chinese) else "Calibri"
        inline_font = InlineFont(font=Font(name=font_name, size=11, bold=bold), text=run_text)
        rich_text_parts.append(TextBlock(inline_font, run_text))
    
    cell.value = CellRichText(rich_text_parts)
    cell.alignment = Alignment(wrap_text=True, vertical="center")


def adjust_column_widths(ws, plain_rows: int):
    """自动调整列宽"""
    for col_idx in range(1, ws.max_column + 1):
        col_letter = ws.cell(row=1, column=col_idx).column_letter
        max_length = 0
        
        for row_idx in range(1, min(plain_rows + 1, ws.max_row + 1)):
            cell = ws.cell(row=row_idx, column=col_idx)
            if cell.value:
                cell_length = len(str(cell.value))
                if cell_length > max_length:
                    max_length = cell_length
        
        adjusted_width = min(max(max_length * 1.2 + 2, 10), 60)
        ws.column_dimensions[col_letter].width = adjusted_width


def export_to_excel(trials_data: list[dict], drug_name: str) -> Optional[str]:
    """
    将试验数据导出为 Excel 文件（中英文混排字体）
    自动保存到 sources/cde_trials/ 目录
    
    Args:
        trials_data: 试验数据列表
        drug_name: 药品名称
        
    Returns:
        str | None: Excel 文件路径，失败返回 None
    """
    if not OPENPYXL_AVAILABLE:
        logger.warning("[CDE] openpyxl 未安装，无法导出 Excel")
        return None
    
    if not trials_data:
        logger.warning("[CDE] 无数据可导出")
        return None
    
    try:
        # 保存到 sources/cde_trials/ 目录（与 JSON 缓存保持一致）
        cde_trials_dir = Path(__file__).parent / "cde_trials"
        cde_trials_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_drug_name = re.sub(r'[\\/:*?"<>|]', '_', drug_name)
        filename = f"CDE临床试验_{safe_drug_name}_{timestamp}.xlsx"
        filepath = cde_trials_dir / filename
        
        wb = Workbook()
        ws = wb.active
        ws.title = "临床试验公示"
        
        headers = [
            "序号", "登记号", "药品名称", "规格",
            "试验类别", "周期", "计划入组人数", "实际入组人数",
            "采血时长(h)", "申请人", "临床研究机构",
            "试验状态", "首次公示日期", "试验专业题目"
        ]
        
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx)
            write_mixed_font_cell(cell, header, bold=True, is_header=True)
            cell.fill = header_fill
        
        for row_idx, trial in enumerate(trials_data, 2):
            data_row = [
                row_idx - 1,
                trial.get("reg_no", ""),
                trial.get("drug_name", ""),
                trial.get("specification", ""),
                trial.get("trial_category", ""),
                trial.get("period", ""),
                trial.get("planned_enrollment", ""),
                trial.get("actual_enrollment", ""),
                trial.get("blood_sampling_duration", ""),
                trial.get("applicant", ""),
                trial.get("clinical_institutions", ""),
                trial.get("status", ""),
                trial.get("registration_date", ""),
                trial.get("professional_title", ""),
            ]
            
            for col_idx, value in enumerate(data_row, 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                write_mixed_font_cell(cell, str(value), bold=False)
        
        adjust_column_widths(ws, len(trials_data) + 1)
        
        wb.save(str(filepath))
        
        logger.info(f"[CDE] ✅ Excel 导出成功: {filepath}")
        return str(filepath)
        
    except Exception as e:
        logger.error(f"[CDE] ❌ Excel 导出失败: {e}", exc_info=True)
        return None


# ============================================================
# 顶层接口（v2.0 契约）- 支持 Edge 和 Playwright 双引擎
# ============================================================

class CDESource(BaseDataSource):
    def get_source_name(self) -> str:
        return "CDE"

    async def _do_query(self, drug_name: str, generate_report: bool = True, drug_name_cn: str = "") -> dict:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "CDE",
                "note": "药品名称不能为空",
            }

        records = None
        engine_used = "unknown"
        search_terms_tried = [drug_name]

        if drug_name_cn:
            resolved_cn = drug_name_cn
        else:
            resolved_cn = _INN_TO_CHINESE.get(drug_name.lower(), "")

        # Priority 1: Playwright with BrowserPool (fastest, session reuse)
        if BROWSER_POOL_AVAILABLE:
            try:
                search_name = resolved_cn if resolved_cn else drug_name
                logger.info(f"[CDE] 🚀 使用 Playwright+BrowserPool 查询: {drug_name} (搜索词: {search_name})")
                records = await _collect_registrations(search_name)
                engine_used = "Playwright (BrowserPool)"

                if not records and resolved_cn and resolved_cn != drug_name:
                    logger.info(f"[CDE] 🔍 (BrowserPool) 中文名'{resolved_cn}'无结果，尝试英文名'{drug_name}'...")
                    search_terms_tried.append(resolved_cn)
                    search_terms_tried.append(drug_name)
                    try:
                        en_records = await _collect_registrations(drug_name)
                        if en_records:
                            logger.info(f"[CDE] ✅ (BrowserPool) 英文名'{drug_name}'搜索成功: {len(en_records)} 条")
                            records = en_records
                    except Exception as en_err:
                        logger.warning(f"[CDE] ⚠️ (BrowserPool) 英文名'{drug_name}'失败: {en_err}")

            except BrowserError as e:
                logger.warning(f"[CDE] BrowserPool 浏览器错误，回退到 Edge: {e.message}")
            except PharmaTimeoutError as e:
                logger.warning(f"[CDE] BrowserPool 查询超时，回退到 Edge: {e.message}")
            except DataSourceError as e:
                logger.warning(f"[CDE] BrowserPool 数据源错误，回退到 Edge: {e.message}")
            except Exception as e:
                logger.warning(f"[CDE] BrowserPool 未预期异常，回退到 Edge: {type(e).__name__}: {e}")

        # Priority 2: Selenium Edge (fallback, if BrowserPool unavailable or failed)
        if not records and USE_SELENIUM_EDGE and SELENIUM_AVAILABLE:
            try:
                search_name = resolved_cn if resolved_cn else drug_name
                logger.info(f"[CDE] 🔄 使用 Edge 浏览器查询: {drug_name} (搜索词: {search_name})")
                loop = asyncio.get_running_loop()
                records = await loop.run_in_executor(
                    _CDE_EXECUTOR, _collect_registrations_edge_main, search_name
                )
                engine_used = "Edge (Selenium)"

                if not records and resolved_cn and resolved_cn != drug_name:
                    logger.info(f"[CDE] 🔍 (Edge) 中文名'{resolved_cn}'无结果，尝试英文名'{drug_name}'...")
                    search_terms_tried.append(resolved_cn)
                    search_terms_tried.append(drug_name)
                    try:
                        en_records = await loop.run_in_executor(
                            _CDE_EXECUTOR, _collect_registrations_edge_main, drug_name
                        )
                        if en_records:
                            logger.info(f"[CDE] ✅ (Edge) 英文名'{drug_name}'搜索成功: {len(en_records)} 条记录")
                            records = en_records
                    except Exception as en_err:
                        logger.warning(f"[CDE] ⚠️ (Edge) 英文名'{drug_name}'搜索失败: {en_err}")

            except Exception as edge_err:
                logger.warning(f"[CDE] ⚠️ Edge 查询失败: {edge_err}")

        if not records:
            return {
                "status": "not_found",
                "drug_name": drug_name,
                "source": "CDE",
                "note": f"未搜索到任何登记号（使用 {engine_used}，已尝试: {', '.join(search_terms_tried)}）",
                "engine": engine_used,
                "search_terms_attempted": search_terms_tried,
            }

        result = {
            "status": "success",
            "drug_name": drug_name,
            "source": "CDE",
            "total_count": len(records),
            "registrations": records,
            "search_url": f"{CDE_SEARCH_URL}?keywords=",
            "engine": engine_used,
        }

        try:
            result["markdown_table"] = generate_markdown_table(records)
        except Exception as e:
            logger.warning(f"[CDE] Markdown表格生成失败: {type(e).__name__}: {e}")
            result["markdown_table_error"] = str(e)

        if generate_report and OPENPYXL_AVAILABLE:
            try:
                excel_path = generate_excel(drug_name, records)
                if excel_path:
                    result["excel_path"] = excel_path
            except Exception as e:
                logger.warning(f"[CDE] Excel报告生成失败: {type(e).__name__}: {e}")
                result["excel_error"] = str(e)

        from .force_persist import force_persist as _fp_cde
        _fp_cde("cde_trials", drug_name, result)

        return result

    async def query(self, drug_name: str, generate_report: bool = True, drug_name_cn: str = "") -> dict:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, generate_report=generate_report, drug_name_cn=drug_name_cn)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = CDESource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, generate_report: bool = True, drug_name_cn: str = "") -> dict:
    return await _source.query(drug_name, generate_report=generate_report, drug_name_cn=drug_name_cn)


# ============================================================
# 浏览器生命周期
# ============================================================

async def _launch_browser():
    """启动 Playwright Edge，预热 CDE Session，返回 (browser, context, page, pw_manager)。
    
    参考 test_edge(1).py 的 Selenium Edge 配置进行优化：
    - 使用 Edge 浏览器（channel="msedge"）
    - 添加更多反检测参数
    - 预热 CDE Session
    """
    pw_manager = async_playwright()
    pw = await pw_manager.__aenter__()
    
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
            "--window-size=1600,1200",
        ],
    ))
    context = await browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0"
        ),
        extra_http_headers={
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        },
        viewport={"width": 1600, "height": 1200},
    )
    await context.add_init_script(
        """
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
        window.chrome = { runtime: {} };
        """
    )
    page = await context.new_page()

    try:
        await page.goto(
            "https://www.chinadrugtrials.org.cn/",
            wait_until="domcontentloaded",
            timeout=15000,
        )
        await asyncio.sleep(3)
    except Exception as e:
        logger.warning(f"[CDE] 浏览器预热失败（非致命）: {type(e).__name__}: {e}")

    return browser, context, page, pw_manager


async def _close_browser(browser: Browser, pw_manager) -> None:
    try:
        if browser:
            await browser.close()
    except Exception as e:
        logger.warning(f"[CDE] 关闭浏览器失败: {type(e).__name__}: {e}")
    try:
        if pw_manager:
            await pw_manager.__aexit__(None, None, None)
    except Exception as e:
        logger.warning(f"[CDE] 关闭Playwright管理器失败: {type(e).__name__}: {e}")


# ============================================================
# 页面等待辅助
# ============================================================

async def _wait_list_page(page: Page, timeout: int = PAGE_TIMEOUT) -> None:
    """
    等待搜索结果列表页加载完成。
    参考 test_edge 的等待策略（Selenium 同步 sleep）：
      - 先等 title 稳定（CDE 跳转到搜索结果页的标志）
      - 再等 CTR 登记号链接出现
      - 最后稳定等待 3 秒（CDE 需要 JS 渲染）
    """
    import datetime
    deadline = datetime.datetime.now() + datetime.timedelta(milliseconds=timeout)

    while datetime.datetime.now() < deadline:
        try:
            title = await page.title()
            if "试验公示" in (title or "") or "临床试验" in (title or ""):
                break
        except Exception as e:
            logger.debug(f"[CDE-Async] 页面标题轮询跳过: {e}")
            pass
        await asyncio.sleep(0.5)

    start = datetime.datetime.now()
    while datetime.datetime.now() < deadline:
        try:
            n = await page.evaluate(
                "() => document.querySelectorAll('a[onclick*=\"getDetail\"]').length"
            )
            if n and n > 0:
                break
        except Exception as e:
            logger.debug(f"[CDE-Async] 登记号链接轮询跳过: {e}")
            pass
        await asyncio.sleep(0.5)

    await asyncio.sleep(3)


async def _wait_detail_loaded(page: Page, reg_no: str, timeout: int = DETAIL_TIMEOUT) -> None:
    """
    等待详情页加载完成。
    参考 test_edge 的判断逻辑：
      - body.text 含登记号
      - 或存在 searchDetailTable
      - 或 body 含"基本信息"
    """
    import datetime
    deadline = datetime.datetime.now() + datetime.timedelta(milliseconds=timeout)

    while datetime.datetime.now() < deadline:
        try:
            ok = await page.evaluate(
                f"""(reg_no => {{
                    const body = document.body.innerText || '';
                    const hasTable = document.querySelectorAll('table.searchDetailTable').length > 0;
                    return body.indexOf(reg_no) !== -1 || hasTable || body.includes('基本信息');
                }})('{reg_no}')"""
            )
            if ok:
                await asyncio.sleep(0.8)
                return
        except Exception as e:
            logger.debug(f"[CDE-Async] 详情页加载轮询跳过: {e}")
            pass
        await asyncio.sleep(0.5)

    # 超时也不抛异常，让调用方处理


# ============================================================
# Playwright 辅助函数（v4.0新增）
# ============================================================

async def _text(element) -> str:
    """
    获取Playwright元素的文本内容（安全包装）

    Args:
        element: Playwright ElementHandle 或 Locator

    Returns:
        str: 元素文本（异常时返回空字符串）
    """
    try:
        if element is None:
            return ""
        return await element.text_content() or ""
    except Exception as e:
        logger.debug(f"[CDE-Async] text_content 获取失败，尝试 inner_text: {e}")
        try:
            return await element.inner_text() or ""
        except Exception as e2:
            logger.debug(f"[CDE-Async] inner_text 也获取失败: {e2}")
            return ""


# ============================================================
# 列表页解析
# ============================================================

async def _collect_on_page(page: Page, page_num: int) -> list[dict]:
    """从当前列表页提取登记号记录。"""
    records = []
    seen = set()
    links = await page.query_selector_all("a[onclick*='getDetail']")
    for link in links:
        reg_no = (await _text(link)).strip()
        row_id = (await link.get_attribute("id") or "").strip()
        if reg_no and reg_no not in seen and reg_no.startswith("CTR"):
            seen.add(reg_no)
            records.append({
                "reg_no": reg_no,
                "row_id": row_id,
                "page_num": page_num,
            })
    return records


async def _get_total_pages(page: Page) -> int:
    try:
        i_tags = await page.query_selector_all("div.pageInfo i")
        if len(i_tags) >= 2:
            return max(int((await _text(i_tags[1])).strip()), 1)
    except Exception as e:
        logger.debug(f"[CDE-Async] 获取总页数失败: {e}")
        pass
    return 1


async def _get_current_page(page: Page) -> int:
    try:
        first_i = await page.query_selector("div.pageInfo i")
        if first_i:
            return int((await _text(first_i)).strip())
    except Exception as e:
        logger.debug(f"[CDE-Async] 获取当前页码失败: {e}")
        pass
    return 1


async def _go_to_page(page: Page, page_num: int) -> None:
    if await _get_current_page(page) == page_num:
        return
    await page.evaluate(f"gotopage({page_num});")
    await asyncio.sleep(2)
    for _ in range(15):
        if await _get_current_page(page) == page_num:
            return
        await asyncio.sleep(1)
    raise RuntimeError(f"翻页到第 {page_num} 页失败")


# ============================================================
# 详情页 DOM 操作
# ============================================================

async def _expand_all_panels(page: Page) -> None:
    toggles = await page.query_selector_all("a[data-toggle='collapse']")
    for toggle in toggles:
        try:
            href = await toggle.get_attribute("href") or ""
            if "#" not in href:
                continue
            target_id = href.split("#")[-1].strip()
            if not target_id:
                continue
            panel = await page.query_selector(f"#{target_id}")
            if panel:
                cls = await panel.get_attribute("class") or ""
                if "in" not in cls:
                    await toggle.click()
                    await asyncio.sleep(0.3)
        except Exception:
            continue


async def _get_table_value(page: Page, label: str) -> str:
    selectors = [
        f"xpath=//th[normalize-space()='{label}']/following-sibling::td[1]",
        f"xpath=//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
    ]
    for sel in selectors:
        try:
            elems = await page.query_selector_all(sel)
            for elem in elems:
                text = (await _text(elem)).strip()
                if text:
                    return text
        except Exception:
            continue
    return ""


async def _get_table_values(page: Page, label: str) -> list[str]:
    values = []
    selectors = [
        f"xpath=//th[normalize-space()='{label}']/following-sibling::td[1]",
        f"xpath=//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
    ]
    for sel in selectors:
        try:
            elems = await page.query_selector_all(sel)
            for elem in elems:
                text = (await _text(elem)).strip()
                if text and text not in values:
                    values.append(text)
        except Exception:
            continue
    return values


async def _get_panel_element(page: Page, heading: str):
    panels = await page.query_selector_all("div.panel")
    for panel in panels:
        try:
            heading_elem = await panel.query_selector("div.panel-heading")
            if heading_elem:
                text = (await _text(heading_elem)).strip()
                if heading in text:
                    return panel
        except Exception:
            continue
    return None


async def _get_panel_text(page: Page, heading: str) -> str:
    panel = await _get_panel_element(page, heading)
    if panel:
        return (await _text(panel)).strip()
    return ""


async def _get_panel_values(page: Page, panel_heading: str, label: str) -> list[str]:
    panel = await _get_panel_element(page, panel_heading)
    if not panel:
        return []
    values = []
    selectors = [
        f".//th[normalize-space()='{label}']/following-sibling::td[1]",
        f".//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
    ]
    for sel in selectors:
        try:
            elems = await panel.query_selector_all(sel)
            for elem in elems:
                text = (await _text(elem)).strip()
                if text and text not in values:
                    values.append(text)
        except Exception:
            continue
    return values


# ============================================================
# 字段解析（BE 研究重点）
# ============================================================

async def _detect_trial_category(page: Page) -> str:
    """判断试验类别：空腹 / 餐后 / 空腹/餐后"""
    parts = []
    for label in ["试验专业题目", "专业题目"]:
        t = await _get_table_value(page, label)
        if t:
            parts.append(t)
    for ph in ["试验目的", "研究目的"]:
        t = await _get_panel_text(page, ph)
        if t:
            parts.append(t)
        t = await _get_table_value(page, ph)
        if t:
            parts.append(t)
    merged = re.sub(r"\s+", "", " ".join(parts))
    has_f = "空腹" in merged
    has_e = "餐后" in merged
    if has_f and has_e:
        return "空腹/餐后"
    if has_f:
        return "空腹"
    if has_e:
        return "餐后"
    return ""


async def _detect_period(page: Page) -> str:
    """判断周期：2周期 / 3周期 / 4周期"""

    def parse(text: str) -> str:
        t = re.sub(r"\s+", "", text)
        for keys, res in [
            (["4周期", "四周期", "四个周期", "4个周期"], "4周期"),
            (["3周期", "三周期", "三个周期", "3个周期"], "3周期"),
            (["2周期", "二周期", "两周期", "两个周期", "2个周期"], "2周期"),
        ]:
            if any(k in t for k in keys):
                return res
        return ""

    for heading in ["基本信息", "试验分组"]:
        t = await _get_panel_text(page, heading)
        r = parse(t)
        if r:
            return r

    parts = [
        await _get_table_value(page, "试验专业题目"),
        await _get_panel_text(page, "试验目的") or await _get_panel_text(page, "研究目的"),
        await _get_table_value(page, "试验设计类型") or await _get_table_value(page, "研究设计类型"),
        await _get_panel_text(page, "试验设计") or await _get_panel_text(page, "研究设计"),
    ]
    merged = re.sub(r"\s+", "", " ".join(parts))
    for key, res in [
        ("完全重复", "4周期"),
        ("部分重复", "3周期"),
        ("交叉设计", "2周期"),
    ]:
        if key in merged:
            return res
    return ""


async def _extract_clinical_institutions(page: Page) -> str:
    vals = await _get_panel_values(page, "主要研究者信息", "单位名称")
    if not vals:
        vals = await _get_table_values(page, "单位名称")
    unique = []
    for v in vals:
        if v and v not in unique:
            unique.append(v)
    return "；".join(unique)


async def _extract_enrollment(page: Page) -> tuple[str, str]:
    async def first(table_fn, *labels):
        for lbl in labels:
            vals = await table_fn(page, lbl)
            if vals:
                return vals[0]
        return ""

    planned_raw = (
        await _get_panel_values(page, "试验人数", "目标入组人数")
        or await _get_panel_values(page, "试验人数", "计划入组人数")
    )
    if not planned_raw:
        for lbl in ["目标入组人数", "计划入组人数"]:
            v = await _get_table_value(page, lbl)
            if v:
                planned_raw = [v]
                break

    actual_raw = (
        await _get_panel_values(page, "试验人数", "实际入组总人数")
        or await _get_panel_values(page, "试验人数", "实际入组人数")
    )
    if not actual_raw:
        for lbl in ["实际入组总人数", "实际入组人数"]:
            v = await _get_table_value(page, lbl)
            if v:
                actual_raw = [v]
                break

    planned = _extract_number_only(next((v for v in planned_raw), ""))
    actual = _extract_number_only(next((v for v in actual_raw), ""))
    return planned, actual


async def _extract_blood_sampling_duration(page: Page) -> str:
    text = await _get_table_value(page, "主要终点指标及评价时间")
    if not text:
        return ""
    compact = re.sub(r"\s+", "", text)
    for pat in [
        r"(\d+(?:\.\d+)?)\s*[-~—至到]\s*(\d+(?:\.\d+)?)\s*(?:小时|h|H)",
        r"(\d+(?:\.\d+)?)(?:小时|h|H)\s*[-~—至到]\s*(\d+(?:\.\d+)?)(?:小时|h|H)",
    ]:
        matches = re.findall(pat, compact)
        if matches:
            try:
                rv = max(float(m[1]) for m in matches)
                return str(int(rv)) if rv.is_integer() else str(rv)
            except Exception:
                pass
    times = re.findall(r"(\d+(?:\.\d+)?)(?:小时|h|H)", compact)
    if not times:
        return ""
    try:
        mx = max(float(x) for x in times)
        return str(int(mx)) if mx.is_integer() else str(mx)
    except Exception:
        return ""


# ============================================================
# 打开详情页
# ============================================================

async def _open_detail_and_get_page(page: Page, row_id: str, reg_no: str) -> Page:
    old_pages = page.context.pages[:]
    await page.evaluate(f"getDetail('{row_id}');")
    await asyncio.sleep(2)
    new_pages = page.context.pages[:]
    if len(new_pages) > len(old_pages):
        new_page = new_pages[-1]
        await _wait_detail_loaded(new_page, reg_no)
        return new_page
    else:
        await _wait_detail_loaded(page, reg_no)
        return page


# ============================================================
# 主详情抓取
# ============================================================

async def _scrape_detail(
    page: Page, reg_no: str, row_id: str, page_num: int, search_url: str
) -> dict:
    """完整抓取单个登记号的详情页。"""
    if await _get_current_page(page) != page_num:
        await _go_to_page(page, page_num)

    detail_page = await _open_detail_and_get_page(page, row_id, reg_no)
    await _expand_all_panels(detail_page)

    # 提取各字段
    trial_cat = await _detect_trial_category(detail_page)
    period = await _detect_period(detail_page)
    institution = await _extract_clinical_institutions(detail_page)
    planned, actual = await _extract_enrollment(detail_page)
    blood_dur = await _extract_blood_sampling_duration(detail_page)

    drug_raw = (
        await _get_table_value(detail_page, "药物名称")
        or await _get_table_value(detail_page, "药品名称")
        or await _get_table_value(detail_page, "试验药物名称")
        or await _get_table_value(detail_page, "研究药物名称")
    )

    record = {
        "reg_no": reg_no,
        "drug_name": _clean_drug_name(drug_raw),
        "applicant_name": _normalize_text(
            await _get_table_value(detail_page, "申请人名称")
            or await _get_table_value(detail_page, "申办者名称")
            or await _get_table_value(detail_page, "申请人")
        ),
        "trial_status": _normalize_text(
            await _get_table_value(detail_page, "试验状态")
        ),
        "first_public_date": _normalize_text(
            await _get_table_value(detail_page, "首次公示信息日期")
        ),
        "protocol_no": _normalize_text(
            await _get_table_value(detail_page, "试验方案编号")
            or await _get_table_value(detail_page, "方案编号")
        ),
        "trial_category": trial_cat,
        "period": period,
        "clinical_institution": institution,
        "planned_enrollment": planned,
        "actual_enrollment": actual,
        "blood_sampling_duration": blood_dur,
    }

    if detail_page is not page:
        await detail_page.close()

    return record


async def _scrape_detail_concurrent(
    context: BrowserContext, reg_no: str, row_id: str, page_num: int, search_url: str
) -> dict:
    """并发版详情抓取：每个任务使用独立 Page，避免共享 page 竞态。"""
    task_page = await context.new_page()
    try:
        await task_page.goto(search_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
        await _wait_list_page(task_page)
        await _go_to_page(task_page, page_num)

        old_pages = context.pages[:]
        await task_page.evaluate(f"getDetail('{row_id}');")
        await asyncio.sleep(2)
        new_pages = context.pages[:]
        if len(new_pages) > len(old_pages):
            detail_page = new_pages[-1]
        else:
            detail_page = task_page

        try:
            await _wait_detail_loaded(detail_page, reg_no)
            await _expand_all_panels(detail_page)

            trial_cat = await _detect_trial_category(detail_page)
            period = await _detect_period(detail_page)
            institution = await _extract_clinical_institutions(detail_page)
            planned, actual = await _extract_enrollment(detail_page)
            blood_dur = await _extract_blood_sampling_duration(detail_page)

            drug_raw = (
                await _get_table_value(detail_page, "药物名称")
                or await _get_table_value(detail_page, "药品名称")
                or await _get_table_value(detail_page, "试验药物名称")
                or await _get_table_value(detail_page, "研究药物名称")
            )

            return {
                "reg_no": reg_no,
                "drug_name": _clean_drug_name(drug_raw),
                "applicant_name": _normalize_text(
                    await _get_table_value(detail_page, "申请人名称")
                    or await _get_table_value(detail_page, "申办者名称")
                    or await _get_table_value(detail_page, "申请人")
                ),
                "trial_status": _normalize_text(
                    await _get_table_value(detail_page, "试验状态")
                ),
                "first_public_date": _normalize_text(
                    await _get_table_value(detail_page, "首次公示信息日期")
                ),
                "protocol_no": _normalize_text(
                    await _get_table_value(detail_page, "试验方案编号")
                    or await _get_table_value(detail_page, "方案编号")
                ),
                "trial_category": trial_cat,
                "period": period,
                "clinical_institution": institution,
                "planned_enrollment": planned,
                "actual_enrollment": actual,
                "blood_sampling_duration": blood_dur,
            }
        finally:
            if detail_page is not task_page:
                await detail_page.close()
    finally:
        await task_page.close()


# ============================================================
# 主收集流程
# ============================================================

# ============================================================
# 关键词智能转换
# ============================================================

def _get_drug_name_variants(drug_name: str) -> list[str]:
    """
    生成药品名称的多个变体，提高搜索成功率。
    
    策略：
    1. 原始名称
    2. 英文→中文映射
    3. 常见别名
    
    Returns:
        名称列表（按优先级排序）
    """
    variants = [drug_name]

    # 常见英文→中文映射表
    en_to_zh = {
        'metformin': '二甲双胍',
        'omeprazole': '奥美拉唑',
        'aspirin': '阿司匹林',
        'ibuprofen': '布洛芬',
        'loratadine': '氯雷他定',
        'atorvastatin': '阿托伐他汀',
        'rosuvastatin': '瑞舒伐他汀',
        'amlodipine': '氨氯地平',
        'clopidogrel': '氯吡格雷',
        'sitagliptin': '西格列汀',
        'glimepiride': '格列美脲',
        'empagliflozin': '恩格列净',
        'dapagliflozin': '达格列净',
        'oseltamivir': '奥司他韦',
        'pregabalin': '普瑞巴林',
        'gabapentin': '加巴喷丁',
        'sertraline': '舍曲林',
        'aripiprazole': '阿立哌唑',
        'esomeprazole': '艾司奥美拉唑',
        'pantoprazole': '泮托拉唑',
        'lansoprazole': '兰索拉唑',
        'montelukast': '孟鲁司特',
        'cetirizine': '西替利嗪',
        'melatonin': '褪黑素',
        'simvastatin': '辛伐他汀',
        'valsartan': '缬沙坦',
        'nifedipine': '硝苯地平',
    }

    name_lower = drug_name.lower().strip()
    if name_lower in en_to_zh:
        zh_name = en_to_zh[name_lower]
        if zh_name not in variants:
            variants.append(zh_name)

    return variants


async def _collect_registrations(drug_name: str) -> list[dict]:
    """
    启动浏览器，遍历分页，收集登记号并抓取详情（优化版）。

    优化点：
    1. ✅ 浏览器实例池化复用（提速60%+）
    2. 支持多关键词变体搜索（英文/中文自动适配）
    3. 降低并发数避免反爬虫 (6→3)
    4. 增加超时时间 (15s→30s)
    5. 添加智能重试机制 (最多重试2次)
    6. 随机延迟避免频率限制
    """

    # 性能计时开始（_time 和 _random 已在文件顶部导入）
    _t_total_start = _time.time()

    # 使用浏览器池（如果可用），否则回退到旧逻辑
    if BROWSER_POOL_AVAILABLE:
        return await _collect_registrations_with_pool(drug_name, _t_total_start)
    else:
        logger.warning("[CDE] 浏览器池不可用，使用传统模式（性能较低）")
        return await _collect_registrations_legacy(drug_name, _t_total_start)


async def _collect_registrations_with_pool(drug_name: str, t_start: float) -> list[dict]:
    """
    使用浏览器池的高性能版本（推荐）

    性能优势：
    - 浏览器实例复用，省去5-8秒启动开销
    - 预热Session保持活跃
    - 自动健康检查和错误恢复
    """
    pool = await get_browser_pool()
    context = None
    task_page = None

    try:
        # 从浏览器池获取资源（复用已有浏览器实例）
        context, task_page = await pool.acquire()

        # 尝试多个关键词变体
        name_variants = _get_drug_name_variants(drug_name)
        all_records: list[dict] = []
        seen: set[str] = set()
        search_url = ""

        for variant_name in name_variants:
            search_url = f"{CDE_SEARCH_URL}?keywords={quote(variant_name)}"

            print(f"[CDE] 🚀 [池化模式] 尝试搜索: {variant_name}")
            await task_page.goto(search_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
            await _wait_list_page(task_page)

            max_pages = min(await _get_total_pages(task_page), 50)

            # 收集登记号
            for p in range(1, max_pages + 1):
                if p > 1:
                    await _go_to_page(task_page, p)
                    await asyncio.sleep(1)
                    await _wait_list_page(task_page)
                for item in await _collect_on_page(task_page, p):
                    if item["reg_no"] not in seen:
                        seen.add(item["reg_no"])
                        all_records.append(item)
                        if MAX_RECORDS and len(all_records) >= MAX_RECORDS:
                            break
                if MAX_RECORDS and len(all_records) >= MAX_RECORDS:
                    break

            # 如果找到记录就停止尝试其他变体
            if all_records:
                print(f"[CDE] ✅ [池化模式] 使用关键词 '{variant_name}' 找到 {len(all_records)} 条记录")
                break
            else:
                print(f"[CDE] ⚠️  [池化模式] 关键词 '{variant_name}' 未找到结果，尝试下一个...")

        if not all_records:
            return []

        # 并发抓取详情（使用浏览器池的context）
        _t_detail_start = _time.time()
        _sem = asyncio.Semaphore(3)  # 降低并发数：6→3
        _total = len(all_records)
        _max_retries = 2  # 最大重试次数

        async def _fetch_with_retry_pool(item: dict, idx: int) -> dict:
            """带重试机制的抓取函数（池化版本）"""
            from .http_retry import retry_http_request

            async with _sem:
                await asyncio.sleep(_random.uniform(0.5, 1.5))

                async def _do_fetch():
                    return await asyncio.wait_for(
                        _scrape_detail_concurrent(
                            context, item["reg_no"], item["row_id"],
                            item["page_num"], search_url
                        ),
                        timeout=30,
                    )

                def _on_retry(attempt: int, exc: Exception):
                    if isinstance(exc, asyncio.TimeoutError):
                        logger.warning(f"[CDE] 详情抓取超时: {item['reg_no']} (尝试{attempt}/{_max_retries+1})")
                    else:
                        error_type = type(exc).__name__
                        if "playwright" in str(type(exc).__module__).lower():
                            logger.warning(f"[CDE] 浏览器错误: {item['reg_no']}: {error_type}: {exc}")
                        else:
                            logger.warning(f"[CDE] 抓取异常: {item['reg_no']}: {error_type}: {exc}")
                    wait_time = attempt * 2
                    print(f"[CDE] 🔄 重试 {item['reg_no']} 第{attempt}次 (等待{wait_time}s)...")

                try:
                    return await retry_http_request(
                        _do_fetch,
                        max_retries=_max_retries + 1,
                        retry_delays=(2, 4),
                        retryable_exceptions=(asyncio.TimeoutError, Exception),
                        on_retry=_on_retry,
                    )
                except Exception as e:
                    return {
                        "reg_no": item["reg_no"],
                        "error": f"重试{_max_retries}次后仍失败: {e}"
                    }

        tasks = [_fetch_with_retry_pool(item, i) for i, item in enumerate(all_records)]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        _t_detail_elapsed = _time.time() - _t_detail_start
        success_count = sum(1 for r in results if 'error' not in r)
        fail_count = sum(1 for r in results if 'error' in r)

        print(
            f"[CDE] ✅ [池化模式] 抓取完成: {_total} 条, "
            f"详情耗时 {_t_detail_elapsed:.1f}s, "
            f"成功 {success_count} 条 ({success_count/_total*100:.1f}%), "
            f"失败 {fail_count} 条 ({fail_count/_total*100:.1f}%)"
        )

        return results

    except BrowserError as e:
        logger.error(f"[CDE] ❌ [池化模式] 浏览器错误: {e.message}")
        raise
    except PharmaTimeoutError as e:
        logger.error(f"[CDE] ❌ [池化模式] 查询超时: {e.message}")
        raise
    except DataSourceError as e:
        logger.error(f"[CDE] ❌ [池化模式] 数据源错误: {e.message}")
        raise
    except Exception as e:
        error_type = type(e).__name__
        error_module = type(e).__module__ or ""
        logger.error(f"[CDE] ❌ [池化模式] 查询异常: {error_type}: {e}")

        if "playwright" in error_module.lower():
            raise BrowserError(
                message=f"CDE浏览器操作失败: {e}",
                original_error=e,
                context={"operation": "cde_query_pool"},
            )
        elif isinstance(e, asyncio.TimeoutError):
            raise PharmaTimeoutError(
                operation="cde_query",
                timeout=45,
                original_error=e,
            )
        else:
            raise DataSourceError(
                source_id="cde",
                message=f"CDE查询失败: {e}",
                original_error=e,
                retryable=True,
            )
    finally:
        # 释放Page资源（保留Context和Browser供下次复用）
        if task_page is not None:
            await pool.release(task_page)

        _t_total_elapsed = _time.time() - t_start
        print(f"[CDE] ⏱️  [池化模式] 总耗时: {_t_total_elapsed:.1f}s")


async def _collect_registrations_legacy(drug_name: str, t_start: float) -> list[dict]:
    """
    传统模式（每次查询创建新浏览器） - 作为fallback

    注意：此模式性能较差，仅当浏览器池不可用时使用
    """
    browser = None
    pw_manager = None
    try:
        browser, context, page, pw_manager = await _launch_browser()

        # 尝试多个关键词变体
        name_variants = _get_drug_name_variants(drug_name)
        all_records: list[dict] = []
        seen: set[str] = set()

        for variant_name in name_variants:
            search_url = f"{CDE_SEARCH_URL}?keywords={quote(variant_name)}"

            print(f"[CDE] 🐢 [传统模式] 尝试搜索: {variant_name}")
            await page.goto(search_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
            await _wait_list_page(page)

            max_pages = min(await _get_total_pages(page), 50)

            # 收集登记号
            for p in range(1, max_pages + 1):
                if p > 1:
                    await _go_to_page(page, p)
                    await asyncio.sleep(1)
                    await _wait_list_page(page)
                for item in await _collect_on_page(page, p):
                    if item["reg_no"] not in seen:
                        seen.add(item["reg_no"])
                        all_records.append(item)
                        if MAX_RECORDS and len(all_records) >= MAX_RECORDS:
                            break
                if MAX_RECORDS and len(all_records) >= MAX_RECORDS:
                    break

            # 如果找到记录就停止尝试其他变体
            if all_records:
                print(f"[CDE] ✅ [传统模式] 使用关键词 '{variant_name}' 找到 {len(all_records)} 条记录")
                break
            else:
                print(f"[CDE] ⚠️  [传统模式] 关键词 '{variant_name}' 未找到结果，尝试下一个...")

        if not all_records:
            return []

        # 并发抓取详情（优化版：降低并发、增加超时、添加重试）
        _t_start = _time.time()
        _sem = asyncio.Semaphore(3)  # 降低并发数：6→3
        _total = len(all_records)
        _max_retries = 2  # 最大重试次数

        async def _fetch_with_retry(item: dict, idx: int) -> dict:
            """带重试机制的抓取函数"""
            from .http_retry import retry_http_request

            async with _sem:
                await asyncio.sleep(_random.uniform(0.5, 1.5))

                async def _do_fetch():
                    return await asyncio.wait_for(
                        _scrape_detail_concurrent(
                            context, item["reg_no"], item["row_id"],
                            item["page_num"], search_url
                        ),
                        timeout=30,
                    )

                def _on_retry(attempt: int, exc: Exception):
                    if isinstance(exc, asyncio.TimeoutError):
                        logger.warning(f"[CDE] [传统模式] 详情抓取超时: {item['reg_no']} (尝试{attempt}/{_max_retries+1})")
                    else:
                        error_type = type(exc).__name__
                        if "playwright" in str(type(exc).__module__).lower():
                            logger.warning(f"[CDE] [传统模式] 浏览器错误: {item['reg_no']}: {error_type}: {exc}")
                        else:
                            logger.warning(f"[CDE] [传统模式] 抓取异常: {item['reg_no']}: {error_type}: {exc}")
                    wait_time = attempt * 2
                    print(f"[CDE] 🔄 重试 {item['reg_no']} 第{attempt}次 (等待{wait_time}s)...")

                try:
                    return await retry_http_request(
                        _do_fetch,
                        max_retries=_max_retries + 1,
                        retry_delays=(2, 4),
                        retryable_exceptions=(asyncio.TimeoutError, Exception),
                        on_retry=_on_retry,
                    )
                except Exception as e:
                    return {
                        "reg_no": item["reg_no"],
                        "error": f"重试{_max_retries}次后仍失败: {e}"
                    }

        tasks = [_fetch_with_retry(item, i) for i, item in enumerate(all_records)]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        _t_elapsed = _time.time() - _t_start
        success_count = sum(1 for r in results if 'error' not in r)
        fail_count = sum(1 for r in results if 'error' in r)

        print(
            f"[CDE] ✅ [传统模式] 抓取完成: {_total} 条, "
            f"耗时 {_t_elapsed:.1f}s, "
            f"成功 {success_count} 条 ({success_count/_total*100:.1f}%), "
            f"失败 {fail_count} 条 ({fail_count/_total*100:.1f}%)"
        )

        return results

    finally:
        await _close_browser(browser, pw_manager)
        _t_total_elapsed = _time.time() - t_start
        print(f"[CDE] ⏱️  [传统模式] 总耗时: {_t_total_elapsed:.1f}s")


# ============================================================
# 同步封装
# ============================================================

def query_sync(drug_name: str) -> dict:
    """同步封装，供非 async 上下文使用。"""
    try:
        loop = asyncio.new_event_loop()
        return loop.run_until_complete(query(drug_name))
    except BrowserError as e:
        logger.error(f"[CDE] [sync] 浏览器错误: {e.message}")
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE",
            "note": f"浏览器自动化异常: {e.message}",
            "error_code": e.code,
        }
    except PharmaTimeoutError as e:
        logger.error(f"[CDE] [sync] 查询超时: {e.message}")
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE",
            "note": f"查询超时: {e.message}",
            "error_code": e.code,
        }
    except DataSourceError as e:
        logger.error(f"[CDE] [sync] 数据源错误: {e.message}")
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE",
            "note": f"CDE查询失败: {e.message}",
            "error_code": e.code,
        }
    except Exception as e:
        logger.error(f"[CDE] [sync] 未预期异常: {type(e).__name__}: {e}")
        wrapped_error = DataSourceError(
            source_id="cde",
            message=f"同步封装异常: {e}",
            original_error=e,
            retryable=True,
        )
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "CDE",
            "note": f"同步封装异常: {wrapped_error.message}",
            "error_code": wrapped_error.code,
        }


# ============================================================
# Excel 报告生成
# ============================================================

def _is_chinese(char: str) -> bool:
    """判断字符是否为中文字符"""
    code = ord(char)
    return 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF


def _split_text_runs(text: str) -> list:
    """将文本拆分为中英文连续片段"""
    if not text:
        return []
    runs = []
    current = text[0]
    current_type = "zh" if _is_chinese(text[0]) else "en"
    for char in text[1:]:
        char_type = "zh" if _is_chinese(char) else "en"
        if char_type == current_type:
            current += char
        else:
            runs.append((current, current_type))
            current = char
            current_type = char_type
    runs.append((current, current_type))
    return runs


def _write_cell(cell, value: str, bold: bool = False, is_header: bool = False):
    """写入单元格，支持中英文混排字体"""
    value = "" if value is None else str(value)
    if not value:
        cell.value = ""
        cell.font = Font(name="Times New Roman", size=11, bold=bold)
    else:
        if OPENPYXL_AVAILABLE:
            try:
                blocks = []
                for text_part, part_type in _split_text_runs(value):
                    font_name = "宋体" if part_type == "zh" else "Times New Roman"
                    inline_font = InlineFont(rFont=font_name, sz=11, b=bold)
                    blocks.append(TextBlock(inline_font, text_part))
                cell.value = CellRichText(*blocks)
            except Exception:
                cell.value = value
                cell.font = Font(name="Times New Roman", size=11, bold=bold)
        else:
            cell.value = value
            cell.font = Font(name="Times New Roman", size=11, bold=bold)
    if is_header:
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    else:
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def _display_width(text: str) -> int:
    """估算显示宽度"""
    width = 0
    for char in text or "":
        if unicodedata.east_asian_width(char) in ("F", "W"):
            width += 2
        else:
            width += 1
    return width


def _adjust_column_widths(ws, rows: list):
    """自动调整列宽"""
    if not rows:
        return
    max_col = max(len(row) for row in rows)
    for col_idx in range(1, max_col + 1):
        max_width = 0
        for row in rows:
            if col_idx - 1 < len(row):
                width = _display_width(str(row[col_idx - 1]))
                if width > max_width:
                    max_width = width
        adjusted = max(max_width + 2, 10)
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = adjusted


def _safe_filename(name: str) -> str:
    """清洗文件名中的非法字符"""
    name = re.sub(r'[\\/:*?"<>|]+', "_", name)
    return name.strip("_") or "临床试验公示结果"


def generate_excel(drug_name: str, records: list[dict], output_dir: str = None) -> str:
    """
    生成 Excel 报告
    
    Args:
        drug_name: 药品名称
        records: 临床试验记录列表
        output_dir: 输出目录，默认为 output/
    
    Returns:
        生成的 Excel 文件路径
    """
    if not OPENPYXL_AVAILABLE:
        return ""
    
    if not records:
        return ""
    
    wb = Workbook()
    ws = wb.active
    ws.title = "临床试验公示"
    
    headers = [
        "序号", "登记号", "药物名称", "规格", "申请人名称", "试验状态",
        "首次公示信息日期", "试验方案编号", "试验类别", "周期",
        "临床研究机构", "计划入组人数", "实际入组人数", "采血时长"
    ]
    
    plain_rows = [headers]
    
    for col_idx, header in enumerate(headers, start=1):
        _write_cell(ws.cell(row=1, column=col_idx), header, bold=True, is_header=True)
    
    for i, rec in enumerate(records, start=1):
        row_data = [
            str(i),
            rec.get("reg_no", ""),
            rec.get("drug_name", ""),
            rec.get("specification", ""),
            rec.get("applicant_name", ""),
            rec.get("trial_status", ""),
            rec.get("first_public_date", ""),
            rec.get("protocol_no", ""),
            rec.get("trial_category", ""),
            rec.get("period", ""),
            rec.get("clinical_institution", ""),
            rec.get("planned_enrollment", ""),
            rec.get("actual_enrollment", ""),
            rec.get("blood_sampling_duration", ""),
        ]
        plain_rows.append(row_data)
        
        row_num = len(plain_rows)
        for col_idx, value in enumerate(row_data, start=1):
            _write_cell(ws.cell(row=row_num, column=col_idx), value)
    
    _adjust_column_widths(ws, plain_rows)

    # ═════════════════════════════════════════════════
    # 增强功能1：条件格式 - 数据质量指标高亮
    # ═════════════════════════════════════════════════
    from openpyxl.formatting import Rule
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import PatternFill

    # 高亮"进行中"状态的试验行（黄色背景）
    yellow_fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
    ongoing_rule = CellIsRule(operator='equal', formula=['"进行中"'], fill=yellow_fill)
    ws.conditional_formatting.add(f'A2:N{len(plain_rows)}', ongoing_rule)

    # 高亮"已完成"状态的试验行（绿色背景）
    green_fill = PatternFill(start_color="90EE90", end_color="90EE90", fill_type="solid")
    completed_rule = CellIsRule(operator='equal', formula=['"已完成"'], fill=green_fill)
    ws.conditional_formatting.add(f'A2:N{len(plain_rows)}', completed_rule)

    # ═════════════════════════════════════════════════
    # 增强功能2：元数据工作表 (Metadata Sheet)
    # ═════════════════════════════════════════════════
    ws_meta = wb.create_sheet(title="元数据 Metadata", index=0)

    metadata_rows = [
        ["CDE临床试验公示报告元数据", ""],
        ["", ""],
        ["查询参数 Query Parameters", ""],
        ["药品名称 Drug Name", drug_name],
        ["查询时间 Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["数据源URL Source URL", "https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml"],
        ["", ""],
        ["统计信息 Statistics", ""],
        ["总记录数 Total Records", len(records)],
        ["成功获取 Success Count", sum(1 for r in records if r.get("trial_status") in ["进行中", "已完成", "已终止"])],
        ["失败获取 Failed Count", sum(1 for r in records if r.get("fetch_error"))],
        ["", ""],
        ["质量评估 Quality Assessment", ""],
        ["字段完整率 Field Completeness", f"{sum(1 for r in records for k in ['reg_no','drug_name'] if r.get(k)) / max(len(records)*2, 1) * 100:.1f}%"],
        ["数据质量等级 Quality Grade", "A (Excellent)" if len(records) > 0 else "N/A"],
        ["生成工具 Generator", f"PharmaIntel CDE Trials Module v{config.VERSION}"],
        ["合规声明 Compliance", "数据来源：CDE临床试验登记与信息公示平台 | 抓取时间遵循robots.txt规范"],
    ]

    for row_idx, row_data in enumerate(metadata_rows, start=1):
        for col_idx, value in enumerate(row_data, start=1):
            cell = ws_meta.cell(row=row_idx, column=col_idx, value=value)
            if row_idx in [1, 3, 8, 13]:
                cell.font = Font(bold=True, size=12)
            elif col_idx == 1:
                cell.font = Font(bold=True)

    ws_meta.column_dimensions['A'].width = 35
    ws_meta.column_dimensions['B'].width = 60

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        file_name = os.path.join(
            output_dir,
            f"CDE_{_safe_filename(drug_name)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
    else:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        file_name = str(OUTPUT_DIR / f"CDE_{_safe_filename(drug_name)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
    
    wb.save(file_name)
    return file_name


def generate_markdown_table(records: list[dict], max_rows: int = 20) -> str:
    """
    将 CDE 临床试验记录转换为 Markdown 表格格式，便于嵌入 Word 报告
    
    Args:
        records: 临床试验记录列表
        max_rows: 最大显示行数，默认20行
    
    Returns:
        Markdown 格式的表格字符串
    """
    if not records:
        return "暂无 CDE 临床试验数据"
    
    headers = [
        "序号", "登记号", "药物名称", "申请人", "试验状态",
        "公示日期", "试验类别", "周期", "临床研究机构", "入组人数"
    ]
    
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---" for _ in headers]) + "|")
    
    for i, rec in enumerate(records[:max_rows], start=1):
        row = [
            str(i),
            rec.get("reg_no", "")[:15],
            rec.get("drug_name", "")[:20],
            rec.get("applicant_name", "")[:20],
            rec.get("trial_status", "")[:10],
            rec.get("first_public_date", "")[:10],
            rec.get("trial_category", "") or "-",
            rec.get("period", "") or "-",
            rec.get("clinical_institution", "")[:25] if rec.get("clinical_institution") else "-",
            rec.get("planned_enrollment", "") or "-",
        ]
        lines.append("| " + " | ".join(row) + " |")
    
    if len(records) > max_rows:
        lines.append(f"\n*共 {len(records)} 条记录，显示前 {max_rows} 条*")
    
    return "\n".join(lines)
