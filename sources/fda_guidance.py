# coding: utf-8
"""
sources/fda_guidance.py
Data source: FDA Product-Specific Guidance (PSG)

v3.0 更新：
  - 优先使用 FDA 官方 PSG 网站查询
  - 实现严格药品名称和剂型匹配
  - 优化 Edge 浏览器使用
  - 增强错误处理和重试机制
✅ 接口规范（sources/base.py）：
  ✅ async def query(drug_name) -> dict
  ✅ def get_source_name() -> str
  ✅ 顶层字段：status / drug_name / source
"""

import re
import os
import hashlib
import json
import tempfile
import config as app_config
import time
import asyncio
import httpx
import logging
from browser_runtime import browser_launch_options
from pathlib import Path
from typing import Optional, Tuple, List
from concurrent.futures import ThreadPoolExecutor

from .base import BaseDataSource, DataSourceResult
from . import config as _config
from . import fda_drugs
from parser import pdf_parser

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

logger = logging.getLogger(__name__)

PSG_SEARCH_URL = "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm"
PSG_LETTER_URL = "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm?event=Home.Letter&searchLetter={letter}"

PSG_PDF_BASE_DIR = Path("sources/fda_guidance")

FDA_DOWNLOAD_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
    ),
    "Referer": "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm",
    "Accept": "application/pdf,*/*",
    "Accept-Language": "en-US,en;q=0.9",
}

# 专用浏览器线程池：专门用于 Playwright 操作，避免阻塞主线程池
_BROWSER_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="browser_")

# v2.4 注释掉旧 URL（已 404）
KNOWN_PSG_URLS: dict[str, str] = {}

# ════════════════════════════════════════════════════════════════════
# 未获FDA批准药品清单（v4.0新增 - 避免无意义的超时等待）
# 用于预检：这些药品未在美国获批，无需查询PSG（会直接返回not_approved）
# 数据来源：公开资料、DrugBank、Wikipedia等
# 格式：{INN名: (中文名, 原因说明, 批准国家/地区)}
_FDA_NOT_APPROVED_DRUGS: dict[str, tuple[str, str, str]] = {
    "mirogabalin": ("美洛加巴林", "仅在日本(2019)、韩国(2020)、中国(2024)获批", "亚洲"),
    # 可根据需要继续扩展此清单...
}


# ════════════════════════════════════════════════════════════════════
# 药品名称和剂型处理工具函数
# ════════════════════════════════════════════════════════════════════

def extract_drug_base_name(drug_name: str) -> Tuple[str, Optional[str]]:
    """
    从药品名称中提取基础名称和剂型
    
    Returns:
        (base_name, dosage_form)
    """
    # 常见剂型后缀列表（按长度降序，优先匹配长的）
    dosage_forms = [
        "控释片", "缓释片", "肠溶片", "分散片", "咀嚼片", "泡腾片",
        "缓释胶囊", "肠溶胶囊", "软胶囊", "硬胶囊",
        "片", "胶囊", "颗粒", "注射液", "滴眼液", "软膏", "乳膏", "凝胶",
        "口服溶液", "糖浆", "混悬液", "乳剂", "散剂", "丸剂",
        "贴剂", "贴膏", "栓剂", "喷雾剂", "吸入剂", "气雾剂"
    ]
    
    drug_name_clean = drug_name.strip()
    
    for form in sorted(dosage_forms, key=len, reverse=True):
        if drug_name_clean.endswith(form):
            base_name = drug_name_clean[:-len(form)].strip()
            return base_name, form
    
    return drug_name_clean, None


def normalize_drug_name_for_search(drug_name: str) -> str:
    """
    标准化药品名称用于搜索
    - 去除剂型后缀
    - 转换为英文（如果是已知中文）
    """
    base_name, _ = extract_drug_base_name(drug_name)
    
    # 尝试使用 inn_rules 进行映射
    try:
        from inn_rules import normalize_drug_name
        inn = normalize_drug_name(base_name)
        if inn and inn != base_name.lower():
            return inn
    except ImportError:
        pass
    
    return base_name.lower().strip()


def strict_drug_match(drug_name: str, psg_text: str, psg_url: str = "") -> Tuple[bool, float]:
    """
    严格匹配药品名称
    
    Returns:
        (is_match, confidence_score)
    """
    base_name, dosage_form = extract_drug_base_name(drug_name)
    base_name_lower = base_name.lower()
    
    # 准备搜索文本
    text_lower = psg_text.lower()
    url_lower = psg_url.lower()
    
    # 计算匹配分数
    score = 0.0
    
    # 1. URL 匹配（最高权重，从0.4提升到0.5）
    if base_name_lower.replace(" ", "") in url_lower.replace("_", "").replace("-", ""):
        score += 0.5
    
    # 1.5 PSG PDF文件名精确匹配（PSG_XXXXXX.pdf 中包含药品名的精确片段）
    url_filename = url_lower.split("/")[-1] if "/" in url_lower else url_lower
    if re.search(r'psg_\d+\.pdf', url_filename):
        if base_name_lower.replace(" ", "") in url_lower:
            score += 0.3
    
    # 2. 文本内容匹配
    # 完全匹配
    if base_name_lower in text_lower:
        score += 0.3
    
    # 去除空格的匹配
    if base_name_lower.replace(" ", "") in text_lower.replace(" ", ""):
        score += 0.2
    
    # 3. 剂型匹配（如果有剂型信息）
    if dosage_form:
        form_keywords = {
            "片": ["tablet"],
            "胶囊": ["capsule"],
            "颗粒": ["granule"],
            "注射液": ["injection", "injectable"],
            "滴眼液": ["ophthalmic", "eye drops"],
            "软膏": ["ointment"],
            "乳膏": ["cream"],
            "凝胶": ["gel"],
            "口服溶液": ["oral solution", "syrup"],
            "糖浆": ["syrup"],
            "混悬液": ["suspension"],
            "贴剂": ["patch", "transdermal"],
            "喷雾剂": ["spray"],
            "吸入剂": ["inhalation", "inhaler"],
        }
        
        english_forms = form_keywords.get(dosage_form, [])
        for eng_form in english_forms:
            if eng_form in text_lower:
                score += 0.1
                break
    
    # 判定是否匹配（阈值 0.5）
    is_match = score >= 0.5
    
    return is_match, score


# ════════════════════════════════════════════════════════════════════
# playwright 浏览器通路
# ════════════════════════════════════════════════════════════════════

def _fetch_page_via_browser(url: str, wait_secs: float = 3.0) -> str:
    """
    使用 playwright（Edge 浏览器）获取 JS 渲染后的页面 HTML。
    
    性能优化版（v3.1）：
      - 降低超时时间（原 45+30+8=83s → 20+15+3=38s）
      - 添加整体超时保护
      - 减少固定等待时间
    """
    t0 = time.monotonic()
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
        
        with sync_playwright() as p:
            # 优先使用系统已安装的 Edge 浏览器
            try:
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    channel="msedge",
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                        "--disable-web-security",
                        "--disable-features=IsolateOrigins,site-per-process"
                    ]
                ))
            except Exception as edge_error:
                print(f"  Edge 启动失败，尝试 Chromium: {edge_error}")
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled"
                    ]
                ))
            
            ctx = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
                ),
                viewport={"width": 1280, "height": 720},
                java_script_enabled=True,
            )
            
            page = ctx.new_page()
            
            try:
                page.goto(url, wait_until="networkidle", timeout=20000)
                page.wait_for_load_state("domcontentloaded", timeout=15000)
                page.wait_for_timeout(int(wait_secs * 1000))
                
                content = page.content()
                
            except PWTimeoutError:
                print(f"  页面加载超时（{time.monotonic()-t0:.1f}s），尝试获取已加载内容...")
                content = page.content()
            
            browser.close()
            
        elapsed = time.monotonic() - t0
        print(f"  [FDA PSG] 浏览器抓取完成，耗时: {elapsed:.1f}s，内容长度: {len(content)}")
        return content
            
    except Exception as e:
        elapsed = time.monotonic() - t0
        print(f"  浏览器获取页面失败 ({elapsed:.1f}s): {e}")
        return ""


def _fetch_page_interactive_search(drug_name: str, search_name: str) -> str:
    """
    Interactive PSG search (v4.0): type drug name in browser and trigger JS filter.

    Problem: FDA PSG ?event=BasicSearch&drug= parameter does NOT filter server-side.
    Search results are filtered client-side by JavaScript DataTable plugin.

    Strategy:
      1. Open PSG homepage
      2. Find search box -> type drug name -> trigger search
      3. Wait for DataTable filtering to complete
      4. Return filtered HTML (only matching rows)
    """
    t0 = time.monotonic()
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
        
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    channel="msedge",
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                    ],
                ))
            except Exception:
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                ))
            
            ctx = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
                ),
                viewport={"width": 1280, "height": 720},
            )
            page = ctx.new_page()
            
            try:
                page.goto(PSG_SEARCH_URL, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)

                search_input_selectors = [
                    'input[name="drug"]',
                    'input[id*="drug"]',
                    'input[id*="Drug"]',
                    '#DataTables_Table_0_filter input',
                    '.dataTables_filter input',
                    'input[placeholder*="drug" i]',
                    'input[placeholder*="product" i]',
                ]

                search_box = None
                for sel in search_input_selectors:
                    try:
                        el = page.locator(sel)
                        if el.count() > 0:
                            search_box = el.first
                            logger.info(f"[FDA-PSG] Found search box with selector: {sel}")
                            break
                    except Exception:
                        continue

                if search_box is None:
                    logger.warning("[FDA-PSG] PSG-specific search box not found, trying JS-based DataTable search")
                    try:
                        page.evaluate("""
                            () => {
                                const dtInput = document.querySelector('.dataTables_filter input, #DataTables_Table_0_filter input');
                                if (dtInput) {
                                    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                                    nativeInputValueSetter.call(dtInput, arguments[0]);
                                    dtInput.dispatchEvent(new Event('input', { bubbles: true }));
                                    dtInput.dispatchEvent(new Event('change', { bubbles: true }));
                                    dtInput.dispatchEvent(new Event('keyup', { bubbles: true }));
                                    return true;
                                }
                                return false;
                            }
                        """, search_name)
                        page.wait_for_timeout(3000)
                    except Exception as js_err:
                        logger.warning(f"[FDA-PSG] JS DataTable search failed: {js_err}")
                        search_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
                        page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
                        page.wait_for_timeout(5000)
                else:
                    try:
                        search_box.scroll_into_view_if_needed()
                        search_box.fill(search_name)
                        page.wait_for_timeout(500)

                        try:
                            search_box.press("Enter")
                        except Exception:
                            pass

                        page.wait_for_timeout(3000)
                    except Exception as fill_err:
                        logger.warning(f"[FDA-PSG] Search box fill failed ({fill_err}), trying JS fallback")
                        try:
                            page.evaluate("""
                                (val) => {
                                    const inputs = document.querySelectorAll('input[name="drug"], input[id*="drug"], .dataTables_filter input');
                                    inputs.forEach(inp => {
                                        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                                        nativeInputValueSetter.call(inp, val);
                                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                                        inp.dispatchEvent(new Event('change', { bubbles: true }));
                                    });
                                }
                            """, search_name)
                            page.wait_for_timeout(3000)
                        except Exception:
                            pass

                visible_rows = page.evaluate("""
                    () => {
                        const rows = document.querySelectorAll('table tbody tr, #psg-table tbody tr, .dataTable tbody tr');
                        let visibleCount = 0;
                        let htmlSnippets = [];
                        rows.forEach(row => {
                            const style = window.getComputedStyle(row);
                            if (style.display !== 'none' && style.visibility !== 'hidden') {
                                visibleCount++;
                                if (htmlSnippets.length < 20) {
                                    htmlSnippets.push(row.outerHTML);
                                }
                            }
                        });
                        return { count: visibleCount, snippets: htmlSnippets };
                    }
                """)

                row_count = visible_rows.get("count", 0)
                snippets = visible_rows.get("snippets", [])
                
                logger.info(f"[FDA-PSG] 交互搜索完成: 可见行数={row_count}, 耗时={time.monotonic()-t0:.1f}s")

                if row_count > 0 and snippets:
                    filtered_html = "\n".join(snippets)
                    
                    all_links = page.evaluate("""
                        () => {
                            return Array.from(document.querySelectorAll('a[href$=".pdf"]'))
                                       .map(a => ({ href: a.href, text: a.textContent.trim() }));
                        }
                    """)
                    
                    if all_links:
                        logger.info(f"[FDA-PSG] 页面中共 {len(all_links)} 个PDF链接")
                        for link_info in all_links[:5]:
                            logger.info(f"    - {link_info['href'][:80]} (文本: {link_info['text'][:40]})")

                    content = page.content()
                    browser.close()
                    
                    elapsed = time.monotonic() - t0
                    logger.info(f"[FDA-PSG] ✓ 交互式浏览器抓取完成 ({elapsed:.1f}s), 内容长度: {len(content)}")
                    return content
                
                content = page.content()
                browser.close()
                
                elapsed = time.monotonic() - t0
                logger.info(f"[FDA-PSG] 交互式抓取完成 (无过滤行, {elapsed:.1f}s), 内容长度: {len(content)}")
                return content

            except PWTimeoutError as e:
                logger.warning(f"[FDA-PSG] 页面加载/操作超时 ({time.monotonic()-t0:.1f}s): {e}")
                try:
                    content = page.content()
                except Exception:
                    content = ""
                try:
                    browser.close()
                except Exception:
                    pass
                return content
            except Exception as e:
                logger.error(f"[FDA-PSG] 交互式搜索异常 ({time.monotonic()-t0:.1f}s): {e}")
                try:
                    browser.close()
                except Exception:
                    pass
                return ""
            
    except Exception as e:
        logger.error(f"[FDA-PSG] 浏览器启动失败: {e}")
        return ""


async def _fetch_psg_page_via_browser(drug_name: str) -> dict:
    """
    Use playwright to extract PDF URLs from FDA PSG listing page.

    v4.0 enhanced strategy:
      1. Interactive search: type drug name in browser, wait for JS DataTable filter
      2. URL parameter fallback: use ?event=BasicSearch&drug= URL if interactive fails
      3. Full extraction: extract all PDF links from page + context-aware drug name matching
    """
    search_name = normalize_drug_name_for_search(drug_name)
    base_name, dosage_form = extract_drug_base_name(drug_name)
    
    print(f"  搜索药品: {drug_name} → {search_name}")
    if dosage_form:
        print(f"  识别剂型: {dosage_form}")
    
    loop = asyncio.get_running_loop()
    _BROWSER_TIMEOUT = 50
    
    try:
        html = await asyncio.wait_for(
            loop.run_in_executor(_BROWSER_EXECUTOR, _fetch_page_interactive_search, drug_name, search_name),
            timeout=_BROWSER_TIMEOUT,
        )
    except asyncio.TimeoutError:
        print(f"  [FDA PSG] ⏰ 浏览器操作超时（{_BROWSER_TIMEOUT}s），返回空结果")
        list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
        return {
            "status": "error",
            "error": f"Playwright 浏览器操作超时（{_BROWSER_TIMEOUT}s），FDA 页面可能响应缓慢",
            "url": list_url,
            "html_length": 0,
            "reason": "browser_timeout"
        }
    
    if not html or len(html) < 1000:
        list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
        return {
            "status": "error",
            "error": "playwright 获取页面内容为空或过少",
            "url": list_url,
            "html_length": len(html) if html else 0
        }
    
    if "excessive-requests" in html.lower() or "apology" in html.lower():
        list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
        return {
            "status": "error",
            "error": "FDA 网站请求过于频繁，请稍后再试",
            "url": list_url,
            "reason": "rate_limited"
        }
    
    print(f"  页面内容长度: {len(html)} 字符")
    
    pdf_patterns = [
        r'href=["\']([^"\']*drugsatfda_docs[^"\']*\.pdf)["\']',
        r'href=["\']([^"\']*psg[^"\']*\.pdf)["\']',
        r'href=["\']([^"\']*\.pdf)["\'][^>]*?(?:psg|guidance)',
    ]
    
    all_pdf_links = []
    for pattern in pdf_patterns:
        matches = re.findall(pattern, html, re.IGNORECASE)
        all_pdf_links.extend(matches)
    
    seen = set()
    unique_links = []
    for link in all_pdf_links:
        clean_link = link.strip().replace("\\", "/")
        if clean_link not in seen:
            seen.add(clean_link)
            unique_links.append(clean_link)
    
    print(f"  找到 {len(unique_links)} 个 PDF 链接")
    
    plain_text = re.sub(r"<[^>]+>", "", html).lower()
    search_name_clean = search_name.lower().replace(" ", "")
    base_name_lower = base_name.lower().replace(" ", "")
    
    search_hits_in_page = (
        search_name_clean in plain_text.replace(" ", "") or
        base_name_lower in plain_text.replace(" ", "") or
        base_name_lower.split()[0] in plain_text if base_name_lower.split() else False
    )
    
    best_match = None
    best_score = 0.0
    matched_candidates = []
    
    for raw_link in unique_links:
        if not raw_link.lower().endswith(".pdf"):
            continue
        
        if raw_link.startswith("/"):
            psg_url = "https://www.accessdata.fda.gov" + raw_link
        elif raw_link.startswith("http"):
            psg_url = raw_link
        else:
            psg_url = "https://www.accessdata.fda.gov/" + raw_link.lstrip("/")
        
        link_context_start = html.find(raw_link)
        context_text = ""
        if link_context_start >= 0:
            context_region = html[max(0, link_context_start - 300):link_context_start + 200]
            context_text = re.sub(r"<[^>]+>", " ", context_region).lower()
            context_text = re.sub(r"\s+", " ", context_text).strip()
        
        is_match, score = strict_drug_match(drug_name, context_text or html, psg_url)
        
        print(f"    候选: {raw_link[:60]}... 匹配分数: {score:.2f}")
        
        if score > 0:
            matched_candidates.append({
                "url": psg_url,
                "raw_link": raw_link,
                "score": score,
                "context": context_text[:150],
            })
        
        if is_match and score > best_score:
            best_score = score
            best_match = {
                "status": "found",
                "url": psg_url,
                "match_score": score,
                "drug_name": drug_name,
                "search_name": search_name
            }
    
    if best_match:
        print(f"  ✅ 最佳匹配: {best_match['url'][:80]}... (分数: {best_score:.2f})")
        return best_match
    
    if matched_candidates:
        matched_candidates.sort(key=lambda x: x["score"], reverse=True)
        top = matched_candidates[0]
        _MIN_CANDIDATE_SCORE = 0.20
        if top["score"] >= _MIN_CANDIDATE_SCORE:
            print(f"  ⚠️ 使用最高分候选(未达严格阈值但>= {_MIN_CANDIDATE_SCORE}): {top['url'][:60]}... (分数: {top['score']:.2f})")
            return {
                "status": "found",
                "url": top["url"],
                "match_score": top["score"],
                "drug_name": drug_name,
                "search_name": search_name
            }
        else:
            print(f"  ⚠️ 最高分候选分数过低({top['score']:.2f} < {_MIN_CANDIDATE_SCORE})，返回not_found")
            list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
            return {
                "status": "not_found",
                "url": list_url,
                "reason": f"所有候选PDF匹配分数均低于{_MIN_CANDIDATE_SCORE}(最高:{top['score']:.2f})，避免返回错误药品数据",
                "drug_name": drug_name,
                "search_name": search_name,
                "note": f"建议手动验证FDA PSG列表页: {list_url}",
                "all_pdf_count": len(unique_links),
                "candidate_count": len(matched_candidates),
            }
    
    if search_hits_in_page and unique_links:
        print(f"  ⚠️ 页面包含药品名但无法严格匹配任何PDF，返回not_found避免错误药品数据")
        list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
        return {
            "status": "not_found",
            "url": list_url,
            "reason": f"页面包含药品名'{drug_name}'但无严格匹配的PSG文档(共{len(unique_links)}个PDF)，已移除盲目返回首个PDF的逻辑以防止错误匹配",
            "drug_name": drug_name,
            "search_name": search_name,
            "note": f"建议手动验证FDA PSG列表页: {list_url}",
            "all_pdf_count": len(unique_links),
        }
    
    if unique_links and not best_match:
        print(f"  ⚠️ 存在PDF链接但无法匹配目标药品，返回not_found避免错误药品数据(共{len(unique_links)}个PDF)")
        list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
        return {
            "status": "not_found",
            "url": list_url,
            "reason": f"存在{len(unique_links)}个PSG PDF链接但均不匹配'{drug_name}'，已移除best-effort盲目返回逻辑",
            "drug_name": drug_name,
            "search_name": search_name,
            "note": f"建议手动验证FDA PSG列表页: {list_url}",
            "all_pdf_count": len(unique_links),
        }
    
    list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={search_name.replace(' ', '+')}"
    
    if not search_hits_in_page:
        return {
            "status": "not_found",
            "url": list_url,
            "reason": "页面中未找到药品名称",
            "search_name": search_name
        }
    
    return {
        "status": "not_found",
        "url": list_url,
        "reason": "找到 PDF 链接但无严格匹配",
        "pdf_count": len(unique_links),
        "search_name": search_name
    }


# ─────────────────────────────────────────────────────────
# PSG PDF 解析
# ─────────────────────────────────────────────────────────

def _parse_psg_text(text: str) -> dict:
    """Extract BE key fields from PSG PDF text."""
    t = text[:8000]  # 增加解析文本长度
    t_lower = t.lower()

    has_fasting = any(kw in t_lower for kw in ["fasting", "fasted", "under fasting"])
    has_fed = any(kw in t_lower for kw in ["fed", "food effect", "high-fat meal"])
    be_study_type = ""
    if has_fasting and has_fed:
        be_study_type = "空腹 + 餐后"
    elif has_fed:
        be_study_type = "餐后"
    elif has_fasting:
        be_study_type = "空腹"

    rld_name = ""
    for pat in [
        r"reference\s*listed\s*drug[^.]{0,200}",
        r"rld[:\s]+([A-Za-z0-9\-\s]+?)(?:\n|[\.\,])",
        r"listed\s*drug[:\s]+([A-Za-z0-9\-\s]+?)(?:\n|[\.\,])",
        r"rld\s+is\s+([A-Za-z0-9\-\s]+?)(?:\n|[\.\,])",
    ]:
        m = re.search(pat, t, re.IGNORECASE)
        if m:
            raw = re.sub(r"<[^>]+>", "", m.group(0)).strip()
            rld_name = re.sub(r"\s+", " ", raw)[:150]
            break

    sample_size = ""
    for pat in [
        r"(\d{2,4})\s*(?:subject|volunteer|participant)s?",
        r"(\d{2,4})\s*healthy\s*subject",
        r"n\s*=\s*(\d{2,4})",
    ]:
        m = re.search(pat, t, re.IGNORECASE)
        if m and len(m.group(1)) <= 4:
            sample_size = f"{m.group(1)}例"
            break

    analytical_method = ""
    for pat in [
        r"analytical\s*method[:\s]+([A-Za-z0-9\-\s/]+)",
        r"(LC-MS[/\\]?MS|LC-MS/MS|GC-MS|HPLC-MS|UPLC-MS)[^.]{0,100}",
        r"(validated\s+)?[\w\s]+assay",
    ]:
        m = re.search(pat, t, re.IGNORECASE)
        if m:
            analytical_method = re.sub(r"\s+", " ", m.group(0)).strip()[:100]
            break

    study_design = ""
    if "crossover" in t_lower or "cross-over" in t_lower:
        study_design = "交叉设计"
    elif "parallel" in t_lower:
        study_design = "平行组设计"
    elif "replicate" in t_lower:
        study_design = "重复设计"

    # 提取 PK 参数
    pk_params = []
    pk_keywords = ["cmax", "auc", "tmax", "t1/2", "aucinf", "auclast", "cl/f", "v/f"]
    for kw in pk_keywords:
        if kw in t_lower:
            pk_params.append(kw.upper())
    
    pk_parameters_str = ", ".join(pk_params) if pk_params else ""

    return {
        "be_study_type": be_study_type,
        "rld_name": rld_name,
        "sample_size": sample_size,
        "analytical_method": analytical_method,
        "study_design": study_design,
        "pk_parameters": pk_parameters_str,
        "pk_parameters_detail": t[:5000],
    }


async def _download_psg_pdf_direct(pdf_url: str, save_path: Path, timeout: int = 30) -> dict:
    """
    Strategy A: Download FDA PSG PDF via direct HTTP GET (no browser rendering).

    Uses FDA-specific Referer and User-Agent headers to avoid server rejection.

    Args:
        pdf_url: Full URL of the PDF file
        save_path: Path object for saving the file
        timeout: Timeout in seconds

    Returns:
        {"success": bool, "path": str, "size": int, "method": str, "error": str|None}
    """
    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
        else:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout, connect=30),
                follow_redirects=True,
                headers=FDA_DOWNLOAD_HEADERS,
            )

        try:
            resp = await client.get(pdf_url)

            if resp.status_code != 200:
                return {
                    "success": False, "path": "", "size": 0,
                    "method": "direct", "error": f"HTTP {resp.status_code}",
                }
            
            content = resp.content
            content_type = resp.headers.get("content-type", "").lower()
            
            is_pdf = (
                "pdf" in content_type or
                (len(content) >= 4 and content[:4] == b"%PDF")
            )
            
            if not is_pdf:
                return {
                    "success": False, "path": "", "size": 0,
                    "method": "direct",
                    "error": f"响应不是PDF格式 (Content-Type: {resp.headers.get('content-type', 'unknown')})",
                }
            
            if len(content) < 1024:
                return {
                    "success": False, "path": "", "size": len(content),
                    "method": "direct", "error": f"PDF文件过小 ({len(content)}B)，可能不完整",
                }
            
            save_path.parent.mkdir(parents=True, exist_ok=True)
            save_path.write_bytes(content)
            
            size_kb = len(content) / 1024
            logger.info(
                f"[FDA-PSG] ✓ PDF直接下载成功: {save_path.name} "
                f"({size_kb:.1f}KB) ← {pdf_url[:80]}"
            )
            return {
                "success": True, "path": str(save_path), "size": len(content),
                "method": "direct", "error": None,
            }
        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()
            
    except Exception as e:
        logger.warning(f"[FDA-PSG] 直接下载失败: {e}")
        return {
            "success": False, "path": "", "size": 0,
            "method": "direct", "error": str(e),
        }


def _download_psg_via_browser_sync(pdf_url: str, save_path: Path) -> dict:
    """
    Strategy B (sync): Use Playwright browser to trigger PDF download.

    Navigate to PDF URL via page.goto(), then use page.pdf() or
    page.expect_download() to capture downloaded content.

    Note: This function runs in ThreadPoolExecutor, must be synchronous.

    Args:
        pdf_url: Full URL of the PDF
        save_path: Local save path

    Returns:
        {"success": bool, "path": str, "size": int, "method": str, "error": str|None}
    """
    t0 = time.monotonic()
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
        
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    channel="msedge",
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                    ],
                ))
            except Exception:
                browser = p.chromium.launch(**browser_launch_options(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                ))
            
            ctx = browser.new_context(
                user_agent=FDA_DOWNLOAD_HEADERS["User-Agent"],
                accept_downloads=True,
            )
            page = ctx.new_page()
            
            try:
                page.goto(pdf_url, wait_until="load", timeout=20000)
                
                download_triggered = False
                
                with page.expect_download(timeout=15000) as download_info:
                    try:
                        if page.locator("a[href$='.pdf']").count() > 0:
                            page.locator("a[href$='.pdf']").first.click()
                            download_triggered = True
                    except Exception:
                        pass
                
                if download_triggered:
                    download = download_info.value
                    save_path.parent.mkdir(parents=True, exist_ok=True)
                    download.save_as(str(save_path))
                    size = save_path.stat().st_size
                    
                    elapsed = time.monotonic() - t0
                    logger.info(
                        f"[FDA-PSG] ✓ Playwright下载成功: {save_path.name} "
                        f"({size/1024:.1f}KB, {elapsed:.1f}s)"
                    )
                    return {
                        "success": True, "path": str(save_path), "size": size,
                        "method": "playwright_download", "error": None,
                    }
                
                pdf_bytes = page.pdf(format="pdf", print_background=True)
                if len(pdf_bytes) > 1024:
                    save_path.parent.mkdir(parents=True, exist_ok=True)
                    save_path.write_bytes(pdf_bytes)
                    
                    elapsed = time.monotonic() - t0
                    logger.info(
                        f"[FDA-PSG] ✓ Playwright页面PDF捕获: {save_path.name} "
                        f"({len(pdf_bytes)/1024:.1f}KB, {elapsed:.1f}s)"
                    )
                    return {
                        "success": True, "path": str(save_path), "size": len(pdf_bytes),
                        "method": "playwright_page_pdf", "error": None,
                    }
                
                return {
                    "success": False, "path": "", "size": 0,
                    "method": "playwright", "error": "页面PDF捕获内容为空或过小",
                }
                
            except PWTimeoutError:
                logger.warning(f"[FDA-PSG] Playwright下载超时 ({time.monotonic()-t0:.1f}s)")
                return {
                    "success": False, "path": "", "size": 0,
                    "method": "playwright", "error": "Playwright操作超时(20s+15s)",
                }
            finally:
                browser.close()
                
    except Exception as e:
        elapsed = time.monotonic() - t0
        logger.warning(f"[FDA-PSG] Playwright下载方案失败 ({elapsed:.1f}s): {e}")
        return {
            "success": False, "path": "", "size": 0,
            "method": "playwright", "error": str(e),
        }


async def _download_psg_with_fallback(drug_name: str, psg_url: str) -> dict:
    """
    Multi-strategy PSG PDF download with fallback mechanism.

    Strategy priority:
      1. direct   -- httpx direct connection (fastest, preferred)
      2. playwright -- browser simulated download / page capture
      3. legacy    -- old ensure_pdf compatibility (last resort)

    Args:
        drug_name: Drug name (used to build save directory)
        psg_url: Full URL of the PSG PDF

    Returns:
        Dict with the following fields:
          - psg_pdf_paths: List[str] of successfully saved PDF paths
          - psg_download_status: "success" | "partial" | "failed" | "manual_download_required"
          - psg_official_urls: List[str] of official URLs
          - download_method: Download method used
          - psg_pdfs_count: Number of successful downloads
          - manual_download_required: bool
    """
    safe_drug = re.sub(r'[\\/:*?"<>|]', "_", drug_name.strip())
    psg_pdf_dir = PSG_PDF_BASE_DIR / f"{safe_drug}_psg_pdfs"
    
    official_urls = [psg_url]
    downloaded_paths = []
    download_method = "none"
    
    save_path = psg_pdf_dir / "psg_001.pdf"
    
    result_direct = await _download_psg_pdf_direct(psg_url, save_path, timeout=30)
    if result_direct["success"]:
        downloaded_paths.append(result_direct["path"])
        download_method = "direct"
    else:
        logger.info(f"[FDA-PSG] 直接下载失败，尝试Playwright方案: {result_direct.get('error', '')}")
        
        loop = asyncio.get_running_loop()
        try:
            result_pw = await asyncio.wait_for(
                loop.run_in_executor(
                    _BROWSER_EXECUTOR,
                    _download_psg_via_browser_sync,
                    psg_url,
                    save_path,
                ),
                timeout=50,
            )
            if result_pw["success"]:
                downloaded_paths.append(result_pw["path"])
                download_method = result_pw["method"]
            else:
                logger.info(f"[FDA-PSG] Playwright方案也失败: {result_pw.get('error', '')}")
        except asyncio.TimeoutError:
            logger.warning("[FDA-PSG] Playwright下载超时(50s)，跳过")
        
        if not downloaded_paths:
            logger.info(f"[FDA-PSG] 尝试legacy ensure_pdf作为最后手段...")
            try:
                dl = await pdf_parser.ensure_pdf(
                    url=psg_url,
                    drug=drug_name,
                    source="fda_psg",
                    filename="psg.pdf",
                )
                if dl.get("path") and dl.get("size", 0) > 1024:
                    downloaded_paths.append(dl["path"])
                    download_method = "legacy_ensure_pdf"
                    logger.info(f"[FDA-PSG] Legacy ensure_pdf成功: {dl['path']}")
            except Exception as e:
                logger.warning(f"[FDA-PSG] Legacy ensure_pdf也失败: {e}")
    
    if downloaded_paths:
        status = "success"
        count = len(downloaded_paths)
    else:
        status = "manual_download_required"
        count = 0
    
    return {
        "psg_pdf_paths": downloaded_paths,
        "psg_download_status": status,
        "psg_official_urls": official_urls,
        "download_method": download_method,
        "psg_pdfs_count": count,
        "manual_download_required": (count == 0),
    }


def _controlled_pdf_copy(pdf_path: Path, expected_sha256=None):
    """Copy only this adapter's acquired bytes to the operator-owned cache."""
    from runtime_source_documents import _cache_root, _no_links, _read_pdf, MAX_DOCUMENT_BYTES
    source = Path(os.path.abspath(pdf_path))
    body = _read_pdf(source.parent, source.name, MAX_DOCUMENT_BYTES)
    digest = hashlib.sha256(body).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError("acquired_pdf_changed_before_binding")
    root = Path(os.path.abspath(app_config.CACHE_DIR))
    for parent in [*reversed(root.parents), root]:
        if parent.exists():
            _no_links(parent)
    root.mkdir(parents=True, exist_ok=True)
    root = _cache_root(root)
    directory = root / "pdf-source-contracts"
    if directory.exists():
        _no_links(directory)
    directory.mkdir(exist_ok=True)
    _no_links(directory)
    target = directory / (digest + ".pdf")
    temporary = None
    try:
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".copy-", suffix=".pdf", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(body)
            _no_links(directory)
            if not target.exists():
                os.replace(temporary, target)
                temporary = None
        relative = target.relative_to(root).as_posix()
        if hashlib.sha256(_read_pdf(root, relative, MAX_DOCUMENT_BYTES)).hexdigest() != digest:
            raise ValueError("controlled_pdf_copy_drift")
        if hashlib.sha256(_read_pdf(source.parent, source.name, MAX_DOCUMENT_BYTES)).hexdigest() != digest:
            raise ValueError("acquired_pdf_changed_during_binding")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target, digest


def _pdf_extraction_contract(parsed, pdf_path: Path, expected_sha256=None) -> dict:
    """Consume the structured parser contract; retain its full result locally.

    Only the adapter's already downloaded cache copy is used here. The report
    receives one text view and technical metadata, not repeated page/attempt
    prose. The content-addressed sidecar is an acquisition artifact, not a
    reviewed library record or an independently executed worker result.
    """
    if not isinstance(parsed, dict):
        parsed = {"schema_version": "matrix-pdf-extraction/v1", "text": parsed if isinstance(parsed, str) else "",
                  "tables": [], "metadata": {"method": "legacy_string"}, "coverage": {}, "partial": True,
                  "success": False, "errors": [{"type": "LegacyUnverifiedExtraction",
                      "message": "Legacy parser result has no page/table/image coverage"}]}
    text = parsed.get("text") if isinstance(parsed.get("text"), str) else ""
    coverage = parsed.get("coverage") if isinstance(parsed.get("coverage"), dict) else {}
    errors = parsed.get("errors") if isinstance(parsed.get("errors"), list) else [{"type": "InvalidErrorMetadata"}]
    partial = bool(parsed.get("partial") is not False or parsed.get("success") is not True or errors or
                   coverage.get("native_content_complete") is not True)
    observed = coverage.get("pages_observed")
    status = "partial" if text or type(observed) is int and observed > 0 else "parse_failed"
    if text and not partial:
        status = "parsed"
    result = {"pdf_path": "", "pdf_text": text, "pdf_parsed": bool(text), "pdf_parse_status": status,
              "pdf_download_status": "acquired", "partial": partial or status == "parse_failed",
              "pdf_parse_metadata": parsed.get("metadata", {}), "pdf_parse_coverage": coverage,
              "pdf_parse_errors": errors, "professional_review_state": "pending", "medical_approval": False}
    try:
        source, source_sha = _controlled_pdf_copy(pdf_path, expected_sha256)
        result["pdf_path"] = str(source)
        result["pdf_original_download_path"] = str(pdf_path)
        body = json.dumps({"schema_version": "matrix-pdf-extraction-file/v1", "source_pdf_sha256": source_sha,
                           "result": parsed}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        digest = hashlib.sha256(body).hexdigest()
        artifact = source.parent / ("pdf-extraction-" + digest + ".json")
        if artifact.is_symlink():
            raise ValueError("unsafe_extraction_artifact")
        if not artifact.exists():
            with artifact.open("xb") as stream:
                stream.write(body)
        with artifact.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("extraction_artifact_drift")
        result["extraction_artifact"] = {"schema_version": "matrix-pdf-extraction-artifact/v1",
            "path": str(artifact), "bytes": len(body), "sha256": digest, "source_pdf_sha256": source_sha,
            "media_type": "application/json"}
    except (OSError, ValueError, TypeError) as error:
        result.update(partial=True, pdf_parse_status="partial" if text else "parse_failed",
                      extraction_artifact_error={"status": "trace_unavailable", "error_type": type(error).__name__})
    return result



async def _fetch_and_parse_psg_pdf(drug_name: str, psg_url: str) -> dict:
    """Download PSG PDF, parse it, and extract BE fields. (Enhanced: multi-strategy download + fallback)"""
    dl_result = await _download_psg_with_fallback(drug_name, psg_url)
    
    pdf_paths = dl_result.get("psg_pdf_paths", [])
    
    if not pdf_paths:
        return {
            "psg_pdf_path": "",
            "psg_parsed": False,
            **dl_result,
            "pdf_download_status": "not_acquired",
            "pdf_parse_status": "not_attempted",
            "professional_review_state": "pending",
            "partial": True,
            "status": "error",
            "be_study_type": "（请查阅 PSG PDF）",
            "rld_name": "",
            "sample_size": "",
            "analytical_method": "",
            "study_design": "",
            "pk_parameters": "",
            "error": "所有PDF下载策略均失败，需要手动下载",
        }
    
    best_path = pdf_paths[0]
    
    try:
        controlled, source_sha = _controlled_pdf_copy(Path(best_path))
        extraction = pdf_parser.parse_pdf_file(controlled)
        contract = _pdf_extraction_contract(extraction, controlled, source_sha)
        contract["pdf_original_download_path"] = str(best_path)
        text = contract["pdf_text"]
        if not text.strip():
            return {
                "psg_pdf_path": best_path,
                "pdf_path": best_path,
                "psg_parsed": False,
                **dl_result,
                **contract,
                "status": "partial" if contract["pdf_parse_status"] == "partial" else "error",
                "extracted_length": len(text),
                "be_study_type": "（请查阅 PSG PDF）",
                "rld_name": "",
                "sample_size": "",
                "analytical_method": "",
                "study_design": "",
                "pk_parameters": "",
                "error": "PSG PDF未取得可用原生文本；核对逐页覆盖、错误与原件，不推定扫描版或无指导要求",
            }

        parsed = _parse_psg_text(text)
        return {
            "psg_pdf_path": best_path,
            "pdf_path": best_path,
            "psg_parsed": True,
            **dl_result,
            **contract,
            "status": "partial" if contract["partial"] else "success",
            "extracted_length": len(text),
            **parsed,
            "error": None,
        }
    except Exception as e:
        failed_extraction = {"schema_version": "matrix-pdf-extraction/v1", "doc_type": "psg", "text": "",
            "tables": [], "metadata": {"method": "none", "pages": 0}, "coverage": {},
            "errors": [{"type": type(e).__name__, "error": str(e)}], "partial": True, "success": False}
        contract = _pdf_extraction_contract(failed_extraction, Path(best_path))
        return {
            "psg_pdf_path": best_path,
            "psg_parsed": False,
            **dl_result,
            **contract,
            "pdf_download_status": "acquired",
            "pdf_parse_status": "parse_failed",
            "professional_review_state": "pending",
            "partial": True,
            "status": "error",
            "be_study_type": "（请查阅 PSG PDF）",
            "rld_name": "",
            "sample_size": "",
            "analytical_method": "",
            "study_design": "",
            "pk_parameters": "",
            "error": str(e),
        }


# ─────────────────────────────────────────────────────────
# 主查询入口
# ─────────────────────────────────────────────────────────

class FDAGuidanceSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FDA(PSG)"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        import hashlib as _hashlib
        from datetime import datetime as _dt

        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "FDA PSG",
                "has_psg": False,
                "psg_url": "",
                "note": "药品名称不能为空",
                "psg_pdf_path": "",
                "psg_parsed": False,
                "pk_parameters": "",
            }

        drug_lower = drug_name.lower().strip()
        if drug_lower in _FDA_NOT_APPROVED_DRUGS:
            cn_name, reason, regions = _FDA_NOT_APPROVED_DRUGS[drug_lower]
            logger.info(f"[FDA PSG] ⏭️ 跳过查询: {drug_name} ({cn_name}) - 未在美国获批")
            not_approved_result = {
                "status": "not_found",
                "drug_name": drug_name,
                "source": "FDA PSG",
                "has_psg": False,
                "psg_url": "",
                "fda_psg_page_url": f"https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm?event=BasicSearch&drug={drug_name}",
                "note": f"该药品（{cn_name}）未在美国FDA获批，无PSG文档。{reason}。",
                "approval_status": f"未获FDA批准（已在{regions}地区获批）",
                "reason_detail": reason,
                "psg_pdf_path": "",
                "psg_parsed": False,
                "pk_parameters": "",
                "html_length": 0,
                "psg_download_status": "skipped",
                "manual_download_required": False,
                "query_time_seconds": 0.0,
            }
            try:
                from .data_persistence import save_json_data
                _saved = save_json_data("fda_guidance", drug_name, not_approved_result)
                if _saved:
                    not_approved_result["_persistence_info"] = {"saved_path": str(_saved), "status": "not_approved_skipped"}
            except Exception:
                pass

            return not_approved_result

        known_url = KNOWN_PSG_URLS.get(drug_name.lower().strip())
        if known_url:
            result = _build_found_result(drug_name, known_url)
            psg_parsed = await _fetch_and_parse_psg_pdf(drug_name, known_url)
            final_result = {**result, **psg_parsed}

            try:
                from .data_persistence import save_json_data
                _saved = save_json_data("fda_guidance", drug_name, final_result)
                if _saved:
                    from pathlib import Path as _P
                    _sf = _P(_saved)
                    if _sf.exists() and _sf.stat().st_size > 0:
                        try:
                            with open(_saved, 'r', encoding='utf-8') as _f:
                                json.load(_f)
                            _cs = _hashlib.md5(_sf.read_bytes()).hexdigest()
                            logger.info(f"[FDA Guidance] ✓ 已缓存命中数据保存: {_saved} ({_sf.stat().st_size/1024:.1f}KB)")
                            final_result["_persistence_info"] = {"saved_path": str(_saved), "integrity_verified": True, "checksum_md5": _cs}
                        except Exception:
                            final_result["_persistence_info"] = {"saved_path": str(_saved), "integrity_verified": False}
                else:
                    final_result["_persistence_error"] = "save_json_data返回空路径"
            except Exception as _pe:
                final_result["_persistence_error"] = f"{type(_pe).__name__}: {_pe}"
                logger.error(f"[FDA Guidance] ✗ 持久化失败: {_pe}")

            return final_result

        browser_result = await _fetch_psg_page_via_browser(drug_name)
        status = browser_result.get("status", "error")

        if status == "found":
            psg_url = browser_result.get("url", "")
            result = _build_found_result(drug_name, psg_url)
            result["match_score"] = browser_result.get("match_score", 0)
            result["search_name"] = browser_result.get("search_name", drug_name)
            psg_parsed = await _fetch_and_parse_psg_pdf(drug_name, psg_url)
            final_result = {**result, **psg_parsed}

            try:
                from .data_persistence import save_json_data as _save_g
                _saved2 = _save_g("fda_guidance", drug_name, final_result)
                if _saved2:
                    from pathlib import Path as _P2
                    _sf2 = _P2(_saved2)
                    if _sf2.exists() and _sf2.stat().st_size > 0:
                        try:
                            with open(_saved2, 'r', encoding='utf-8') as _f2:
                                json.load(_f2)
                            _cs2 = _hashlib.md5(_sf2.read_bytes()).hexdigest()
                            logger.info(f"[FDA Guidance] ✓ 浏览器查询数据保存: {_saved2} ({_sf2.stat().st_size/1024:.1f}KB)")
                            final_result["_persistence_info"] = {"saved_path": str(_saved2), "integrity_verified": True, "checksum_md5": _cs2}
                        except Exception:
                            final_result["_persistence_info"] = {"saved_path": str(_saved2), "integrity_verified": False}
                else:
                    final_result["_persistence_error"] = "save_json_data返回空路径"
            except Exception as _pe2:
                final_result["_persistence_error"] = f"{type(_pe2).__name__}: {_pe2}"
                logger.error(f"[FDA Guidance] ✗ 持久化失败: {_pe2}")

            return final_result

        if status == "error":
            error_result = _build_error_result(drug_name, browser_result)

            try:
                from .data_persistence import save_json_data as _save_e
                _saved_e = _save_e("fda_guidance", drug_name, error_result)
                if _saved_e:
                    error_result["_persistence_info"] = {"saved_path": str(_saved_e), "status": "error_saved"}
                else:
                    error_result["_persistence_error"] = "save_json_data返回空路径"
            except Exception as _pe3:
                error_result["_persistence_error"] = f"{type(_pe3).__name__}: {_pe3}"
                logger.error(f"[FDA Guidance] ✗ 错误结果持久化失败: {_pe3}")

            return error_result

        not_found_result = _build_not_found_result(drug_name, browser_result)

        try:
            from .data_persistence import save_json_data as _save_nf
            _saved_nf = _save_nf("fda_guidance", drug_name, not_found_result)
            if _saved_nf:
                not_found_result["_persistence_info"] = {"saved_path": str(_saved_nf), "status": "not_found_saved"}
            else:
                not_found_result["_persistence_error"] = "save_json_data返回空路径"
        except Exception as _pe4:
            not_found_result["_persistence_error"] = f"{type(_pe4).__name__}: {_pe4}"
            logger.error(f"[FDA Guidance] ✗ 未找到结果持久化失败: {_pe4}")

        return not_found_result


_source = FDAGuidanceSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str) -> dict:
    return await _source.query(drug_name)


# ─────────────────────────────────────────────────────────
# 结果构建函数
# ─────────────────────────────────────────────────────────

def _build_found_result(drug_name: str, psg_url: str) -> dict:
    return {
        "status": "success",
        "drug_name": drug_name,
        "source": "FDA PSG",
        "has_psg": True,
        "psg_url": psg_url,
        "fda_psg_page_url": f"{PSG_SEARCH_URL}?event=BasicSearch&drug={drug_name.replace(' ', '+')}",
        "note": f"PSG PDF: {psg_url}",
        "psg_pdf_path": "",
        "psg_parsed": False,
        "psg_download_status": "",
        "psg_official_urls": [psg_url],
        "download_method": "",
        "psg_pdfs_count": 0,
        "manual_download_required": False,
    }


def _build_not_found_result(drug_name: str, browser_result: dict = None) -> dict:
    search_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={drug_name.replace(' ', '+')}"
    
    reason = "no_psg_record"
    if browser_result:
        reason = browser_result.get("reason", "no_psg_record")
    
    return {
        "status": "not_found",
        "drug_name": drug_name,
        "source": "FDA PSG",
        "has_psg": False,
        "psg_url": "",
        "fda_psg_page_url": search_url,
        "failure_reason": reason,
        "be_study_type": "无专用 PSG（建议使用 ICH M13A 通用 BE 指南）",
        "study_design": "无专用 PSG",
        "analytical_method": "",
        "rld_name": "",
        "rs_name": "",
        "note": (
            f"FDA PSG 列表页未找到「{drug_name}」的专用指导文件。\n\n"
            f"→ 使用 ICH M13A 通用 BE 指南评估生物等效性\n"
            f"→ 手动查询：{search_url}"
        ),
        "psg_pdf_path": "",
        "psg_parsed": False,
        "pk_parameters": "",
        "psg_download_status": "not_applicable",
        "psg_official_urls": [],
        "download_method": "none",
        "psg_pdfs_count": 0,
        "manual_download_required": False,
    }


def _build_error_result(drug_name: str, browser_result: dict) -> dict:
    err = browser_result.get("error", "")
    html_length = browser_result.get("html_length", 0)
    
    is_sandbox = any(kw in err.lower() for kw in ["mock", "no module", "none", "executable doesn't exist"])
    search_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={drug_name.replace(' ', '+')}"

    if is_sandbox:
        note = (
            f"FDA PSG 列表页（{search_url}）为 JavaScript 渲染页面，"
            "httpx 无法获取内容。当前环境 playwright 不可用（浏览器未安装），"
            "无法自动提取 PSG PDF URL。"
            "建议：运行 'playwright install' 安装浏览器，或手动访问上述链接下载 PSG PDF。"
        )
        failure_reason = "playwright_unavailable"
    else:
        note = (
            f"FDA PSG 查询失败：{err}。"
            f"请手动访问：{search_url}"
        )
        failure_reason = f"browser_error: {err}"

    return {
        "status": "error",
        "drug_name": drug_name,
        "source": "FDA PSG",
        "has_psg": False,
        "psg_url": "",
        "fda_psg_page_url": search_url,
        "be_study_type": "（请查阅 PSG PDF）",
        "study_design": "",
        "analytical_method": "",
        "rld_name": "",
        "rs_name": "",
        "failure_reason": failure_reason,
        "note": note,
        "psg_pdf_path": "",
        "psg_parsed": False,
        "pk_parameters": "",
        "html_length": html_length,
        "psg_download_status": "error",
        "psg_official_urls": [search_url],
        "download_method": "none",
        "psg_pdfs_count": 0,
        "manual_download_required": True,
    }


