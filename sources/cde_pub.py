"""
CDE临床试验公示平台数据源

技术栈：
  - 主路径：Playwright 浏览器自动化（优先）
  - 降级路径：httpx + 正则表达式解析（备选）
  - Agent运行时：MCP浏览器工具（OpenClaw）

安装依赖：
  pip install playwright
  playwright install chromium

接口规范（base.py）：
  ✅ async def query(drug_name: str) -> DataSourceResult
  ✅ def get_source_name() -> str  # 返回 "CDE临床试验"
  ✅ 顶层字段：status / drug_name / source

v3.0 升级（Playwright 主路径）：
  - 新增 Playwright 浏览器自动化查询（优先使用）
  - 保留 httpx POST + HTML 解析降级路径
  - 反爬虫策略：随机UA、请求间隔≥2秒、人类行为模拟
  - 截图保存与原始HTML持久化
  - 集成 IndexManager 强制持久化存储
  - Excel 格式输出集成
"""

import re
import json
import random
import asyncio
import logging
from browser_runtime import browser_launch_options
from pathlib import Path
from datetime import datetime
from typing import Any

import httpx

from .base import BaseDataSource, DataSourceResult
from .workflow_engine import BaseWorkflowEngine, WorkflowStep, track_workflow_step

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml"
FRONTEND_URL = "https://www.chinadrugtrials.org.cn"
CDE_BASE_URL = "https://www.chinadrugtrials.org.cn"

# ── 反爬虫：User-Agent 池 ──────────────────────────────
_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/120.0.0.0 Safari/537.36",
]

_MIN_REQUEST_INTERVAL = 2.0

# MCP 浏览器工具（仅 Agent 运行时可用）
try:
    from openclaw import extract_content_from_websites as _browser_tool
    _HAS_BROWSER = True
except Exception:
    _browser_tool = None
    _HAS_BROWSER = False


class CDEPubSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "CDE临床试验"

    async def _do_query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:

        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "CDE临床试验",
                "note": "药品名称不能为空",
                "trials": [],
                "total_count": 0,
            }
        ds = _get_data_source()

        if _HAS_BROWSER and _browser_tool:
            try:
                search_display = drug_name_cn if drug_name_cn else drug_name
                resp = await asyncio.wait_for(
                    _browser_tool(
                        tasks=[{
                            "url": SEARCH_URL,
                            "prompt": (
                                f"搜索药物名称包含「{search_display}」的临床试验，"
                                "返回所有试验条目，每条提取：登记号（CTR开头）、药物名称、"
                                "适应症、试验通俗题目、申办方、试验状态。表格返回。"
                            ),
                            "task_name": "cde_clinical",
                        }]
                    ),
                    timeout=30.0,
                )
                if resp and not resp[0].get("isError"):
                    content = resp[0].get("content", "")
                    trials = _parse_browser_content(content, drug_name)
                    if trials:
                        return {
                            "status": "success",
                            "drug_name": drug_name,
                            "source": "CDE临床试验",
                            "trials": trials,
                            "total_count": len(trials),
                            "source_url": FRONTEND_URL,
                            "method": "mcp_browser",
                        }
            except Exception as e:
                logger.warning(f"[CDE临床试验] MCP浏览器工具查询失败: {type(e).__name__}: {e}")

        return await ds.query(drug_name, drug_name_cn)

    async def query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, drug_name_cn=drug_name_cn)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = CDEPubSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
    return await _source.query(drug_name, drug_name_cn=drug_name_cn)

def _get_random_user_agent() -> str:
    """返回随机 User-Agent，用于反爬虫策略"""
    return random.choice(_USER_AGENTS)


async def _human_delay(min_seconds: float = _MIN_REQUEST_INTERVAL):
    """模拟人类操作间隔，避免被反爬检测"""
    delay = min_seconds + random.uniform(0.5, 2.0)
    await asyncio.sleep(delay)


class CDEDataSource:
    """
    CDE 临床试验公示平台数据源（v3.0 Playwright 升级版）

    双路径架构：
      1. Playwright 浏览器自动化（主路径）→ 完整渲染页面，提取全量数据
      2. httpx + 正则解析（降级路径） → 轻量 HTTP 请求，提取 CTR 编号
      3. MCP 浏览器工具（Agent 运行时）→ OpenClaw 渲染引擎

    特性：
      - 反爬虫策略（随机 UA、请求间隔、人类行为模拟）
      - 截图审计与原始 HTML 持久化
      - IndexManager 强制持久化存储
      - Excel 格式输出集成
    """

    def __init__(self, task_id: str | None = None):
        self.source_id = "04_CDE"
        self._current_task_id = task_id or f"task_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    async def query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
        """
        查询 CDE 临床试验数据（双路径自动切换）

        策略优先级：
          1. Playwright 浏览器自动化（主路径，数据最完整）
          2. httpx + 正则解析（降级路径，保底方案）

        Args:
            drug_name: 药品名称（中英文均可）

        Returns:
            DataSourceResult 字典，包含 status / drug_name / source / trials 等
        """
        logger.info(f"[CDE] 开始查询: {drug_name}")

        result = await self._query_with_playwright_fallback(drug_name, drug_name_cn)

        if result.get("status") == "success" and result.get("trials"):
            try:
                await self._persist_cde_data(drug_name, result["trials"], self._current_task_id)
                excel_path = await self._export_to_excel(drug_name, result["trials"])
                if excel_path:
                    result["excel_path"] = excel_path
            except Exception as e:
                logger.warning(f"[CDE] 数据持久化失败（不影响查询结果）: {e}")

        return result

    async def _query_with_playwright_fallback(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
        """Playwright 主路径 + httpx 自动降级"""
        playwright_result = await self._try_playwright_query(drug_name, drug_name_cn)
        if playwright_result is not None:
            return playwright_result

        logger.warning(f"[CDE] Playwright 不可用，降级到 httpx 路径")
        return await self._query_by_httpx(drug_name, drug_name_cn)

    async def _try_playwright_query(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult | None:
        """
        尝试使用 Playwright 进行浏览器自动化查询

        Returns:
            查询成功时返回结果字典，Playwright 不可用时返回 None（触发降级）
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.info("[CDE] playwright 未安装，跳过主路径")
            return None

        try:
            return await self._query_by_playwright(drug_name, drug_name_cn)
        except Exception as e:
            logger.error(f"[CDE] Playwright 查询异常: {e}")
            return None

    async def _query_by_playwright(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
        """
        使用 Playwright 进行浏览器自动化查询（主路径）

        流程：
          1. 启动 Chromium 浏览器（headless 模式）
          2. 设置随机 User-Agent 和反爬虫头
          3. 访问 CDE 临床试验公示平台首页
          4. 等待页面完全加载（networkidle）
          5. 输入搜索关键词到搜索框
          6. 点击搜索按钮提交请求
          7. 等待搜索结果列表加载完成
          8. 从 DOM 中提取结构化的试验数据
          9. 截图保存（用于审计追踪）
         10. 保存原始 HTML（用于后续解析）
         11. 关闭浏览器并返回结果
        """
        search_name = drug_name_cn if drug_name_cn else drug_name
        if not drug_name_cn:
            try:
                from inn_extended import EXTENDED_INN_TO_CN
                cn = EXTENDED_INN_TO_CN.get(drug_name.lower(), "")
                if cn:
                    search_name = cn
            except ImportError:
                pass
            if search_name == drug_name:
                try:
                    from inn_rules import INN_TO_CN
                    cn = INN_TO_CN.get(drug_name.lower(), "")
                    if cn:
                        search_name = cn
                except ImportError:
                    pass

        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(**browser_launch_options(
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
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
            )

            page = await context.new_page()

            await page.set_extra_http_headers({
                "User-Agent": _get_random_user_agent(),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            })

            await page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
                window.chrome = { runtime: {} };
            """)

            logger.info("[CDE-Playwright] 预热 CDE Session...")
            try:
                await page.goto("https://www.chinadrugtrials.org.cn/", wait_until="domcontentloaded", timeout=15000)
                await asyncio.sleep(2)
            except Exception as e:
                logger.warning(f"[CDE-Playwright] ⚠️ 预热失败: {e}，继续执行搜索")

            from urllib.parse import quote as url_quote
            search_url = f"{SEARCH_URL}?keywords={url_quote(search_name)}"
            logger.info(f"[CDE-Playwright] URL参数搜索: {search_url} (搜索词: {search_name})")
            await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)

            logger.info(f"[CDE-Playwright] 等待搜索结果渲染...")
            import datetime
            deadline = datetime.datetime.now() + datetime.timedelta(milliseconds=20000)
            while datetime.datetime.now() < deadline:
                try:
                    title = await page.title()
                    if "试验公示" in (title or "") or "临床试验" in (title or ""):
                        break
                except Exception:
                    pass
                await asyncio.sleep(0.5)
            
            try:
                n = await page.evaluate(
                    "() => document.querySelectorAll('a[onclick*=\"getDetail\"]').length"
                )
                if n and n > 0:
                    logger.info(f"[CDE-Playwright] 检测到 {n} 个登记号链接")
            except Exception as e:
                logger.debug(f"[CDE-Playwright] 登记号链接计数失败: {type(e).__name__}: {e}")
            
            await asyncio.sleep(3)

            results = await self._extract_search_results_from_page(page)

            screenshot_path = None
            html_path = None
            task_dir = Path("sources/cde") / self._current_task_id

            try:
                ss_dir = task_dir / "screenshots"
                ss_dir.mkdir(parents=True, exist_ok=True)
                screenshot_path = ss_dir / "search_result.png"
                await page.screenshot(path=str(screenshot_path), full_page=True)
                logger.info(f"[CDE-Playwright] 截图已保存: {screenshot_path}")

                raw_dir = task_dir / "raw_data"
                raw_dir.mkdir(parents=True, exist_ok=True)
                html_content = await page.content()
                html_path = raw_dir / "raw_response.html"
                with open(html_path, "w", encoding="utf-8") as f:
                    f.write(html_content)
                logger.info(f"[CDE-Playwright] 原始HTML已保存: {html_path}")
            except Exception as e:
                logger.warning(f"[CDE-Playwright] 截图/HTML保存失败: {e}")

            await browser.close()

            if not results:
                logger.warning(f"[CDE-Playwright] ⚠️ Playwright主路径未找到「{drug_name}」相关试验")
                logger.info(f"[CDE-Playwright] 🔄 尝试委托给已验证的 cde.py 实现...")
                
                try:
                    from sources.cde import query as cde_query
                    logger.info(f"[CDE-Playwright] 📞 调用 cde.query('{drug_name}') ...")
                    cde_result = await cde_query(drug_name, generate_report=False)
                    
                    if cde_result.get("status") == "success":
                        cde_trials = cde_result.get("registrations", [])
                        logger.info(f"[CDE-Playwright] ✅ **cde.py 委托成功！获取到 {len(cde_trials)} 条试验记录**")
                        
                        return {
                            "status": "success",
                            "drug_name": drug_name,
                            "source": "CDE临床试验",
                            "trials": [self._normalize_trial_record({
                                'trial_id': r.get('reg_no', ''),
                                'drug_name': r.get('drug_name', ''),
                                'indication': r.get('indication', ''),
                                'sponsor': r.get('sponsor', ''),
                                'phase': r.get('phase', ''),
                                'status': r.get('status', ''),
                                'registration_date': r.get('registration_date', ''),
                            }) for r in cde_trials],
                            "total_count": len(cde_trials),
                            "source_url": SEARCH_URL,
                            "method": "cde_py_delegated",
                            "screenshot_path": str(screenshot_path) if screenshot_path else None,
                            "html_path": str(html_path) if html_path else None,
                            "note": f"通过 cde.py 委托成功（Playwright反爬虫绕过）",
                        }
                    elif cde_result.get("status") == "not_found":
                        logger.warning(f"[CDE-Playwright] ⚠️ cde.py 也未找到数据")
                    else:
                        logger.error(f"[CDE-Playwright] ❌ cde.py 查询失败: {cde_result.get('note', '未知错误')}")
                        
                except Exception as delegate_error:
                    logger.error(f"[CDE-Playwright] ❌ 委托 cde.py 失败: {delegate_error}")
                
                return {
                    "status": "not_found",
                    "drug_name": drug_name,
                    "source": "CDE临床试验",
                    "trials": [],
                    "total_count": 0,
                    "source_url": FRONTEND_URL,
                    "method": "playwright",
                    "note": f"CDE 平台中未找到「{drug_name}」相关试验登记。（已尝试 Playwright + cde.py 委托）",
                }

            trials = [self._normalize_trial_record(r) for r in results]
            logger.info(f"[CDE-Playwright] 提取到 {len(trials)} 条试验记录")

            return {
                "status": "success",
                "drug_name": drug_name,
                "source": "CDE临床试验",
                "trials": trials,
                "total_count": len(trials),
                "source_url": SEARCH_URL,
                "method": "playwright",
                "screenshot_path": str(screenshot_path) if screenshot_path else None,
                "html_path": str(html_path) if html_path else None,
            }

    async def _extract_search_results_from_page(self, page) -> list[dict]:
        """
        从 Playwright 页面中提取完整的临床试验数据

        优化后的提取策略（基于 cde.py 已验证的实现）：
          策略0 (新增): a[onclick*='getDetail'] - CDE标准登记号链接（最可靠）
          策略1: .search-result-item 标准结果项
          策略2: table tbody tr 表格行形式
          策略3: 全文 CTR 编号扫描兜底

        Returns:
            试验记录列表，每条包含 trial_id/drug_name/indication/sponsor/phase/status/registration_date
        """
        results = await page.evaluate('''() => {
            const items = [];

            // 策略0 (最高优先级): CDE标准登记号链接 - 基于cde.py验证过的实现
            document.querySelectorAll('a[onclick*="getDetail"]').forEach(link => {
                const regNo = link.textContent?.trim() || '';
                if (regNo && regNo.startsWith('CTR')) {
                    items.push({
                        trial_id: regNo,
                        drug_name: '',
                        indication: '',
                        sponsor: '',
                        phase: '',
                        status: '',
                        registration_date: ''
                    });
                }
            });

            // 如果策略0成功，直接返回
            if (items.length > 0) {
                return items;
            }

            // 策略1: 标准搜索结果项
            document.querySelectorAll('.search-result-item, .reg-item, .result-item').forEach(item => {
                const trialId = (item.querySelector('.trial-id, .reg-no, [class*="ctr"], [class*="registration"]') || {}).textContent?.trim() || '';
                const drugName = (item.querySelector('.drug-name, .medicine-name, [class*="drug"]') || {}).textContent?.trim() || '';
                const indication = (item.querySelector('.indication, .indications, [class*="indicat"]') || {}).textContent?.trim() || '';
                const sponsor = (item.querySelector('.sponsor, .applicant, [class*="sponsor"], [class*="applicant"]') || {}).textContent?.trim() || '';
                const phase = (item.querySelector('.phase, .trial-phase, [class*="phase"]') || {}).textContent?.trim() || '';
                const status = (item.querySelector('.status, .trial-status, [class*="status"]') || {}).textContent?.trim() || '';
                const regDate = (item.querySelector('.reg-date, .date, .publish-date, [class*="date"]') || {}).textContent?.trim() || '';

                if (trialId) {
                    items.push({ trial_id: trialId, drug_name: drugName, indication: indication,
                                 sponsor: sponsor, phase: phase, status: status, registration_date: regDate });
                }
            });

            // 策略2: 表格行形式
            if (items.length === 0) {
                document.querySelectorAll('table tbody tr, .data-table tr').forEach(row => {
                    const cells = row.querySelectorAll('td');
                    if (cells.length >= 3) {
                        const texts = Array.from(cells).map(c => c.textContent.trim());
                        const trialIdMatch = texts.find(t => /^CTR\\d+/i.test(t));
                        if (trialIdMatch) {
                            items.push({
                                trial_id: trialIdMatch,
                                drug_name: texts[1] || '',
                                indication: texts[2] || '',
                                sponsor: texts[3] || '',
                                phase: texts[4] || '',
                                status: texts[5] || '',
                                registration_date: texts[6] || ''
                            });
                        }
                    }
                });
            }

            // 策略3: 全文 CTR 编号扫描兜底
            if (items.length === 0) {
                const bodyText = document.body.innerText;
                const ctrMatches = bodyText.match(/CTR\\d{6,}/g) || [];
                const uniqueCtrs = [...new Set(ctrMatches)];
                uniqueCtrs.slice(0, 50).forEach(ctr => {
                    items.push({ trial_id: ctr, drug_name: '', indication: '', sponsor: '', phase: '', status: '', registration_date: '' });
                });
            }

            return items;
        }''')

        return [r for r in results if r.get("trial_id")]

    def _normalize_trial_record(self, raw: dict) -> dict:
        """将原始提取记录标准化为统一格式"""
        return {
            "registration_no": raw.get("trial_id", ""),
            "drug_name": raw.get("drug_name", ""),
            "indication": raw.get("indication", ""),
            "sponsor": raw.get("sponsor", ""),
            "phase": raw.get("phase", ""),
            "status": raw.get("status", ""),
            "registration_date": raw.get("registration_date", ""),
            "trial_title": "",
        }

    async def _query_by_httpx(self, drug_name: str, drug_name_cn: str = "") -> DataSourceResult:
        """httpx POST + HTML 解析（沙箱 subprocess 降级路径）"""
        search_name = drug_name_cn if drug_name_cn else drug_name
        if not drug_name_cn:
            try:
                from inn_extended import EXTENDED_INN_TO_CN
                cn = EXTENDED_INN_TO_CN.get(drug_name.lower(), "")
                if cn:
                    search_name = cn
            except ImportError:
                pass
            if not search_name or search_name == drug_name:
                try:
                    from inn_rules import INN_TO_CN
                    cn = INN_TO_CN.get(drug_name.lower(), "")
                    if cn:
                        search_name = cn
                except ImportError:
                    pass

        try:
            if HTTP_POOL_AVAILABLE:
                client = await get_http_client()
            else:
                client = httpx.AsyncClient(
                    timeout=httpx.Timeout(60.0, connect=30.0),
                    follow_redirects=True,
                    headers={
                        "User-Agent": _get_random_user_agent(),
                        "Content-Type": "application/x-www-form-urlencoded",
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                    },
                )

            try:
                await client.get(SEARCH_URL)
                resp = await client.post(SEARCH_URL, data={"keywords": search_name})
                html = resp.text

                ctrs = re.findall(r"CTR\d+", html)
                if not ctrs:
                    return {
                        "status": "not_found",
                        "drug_name": drug_name,
                        "source": "CDE临床试验",
                        "trials": [],
                        "total_count": 0,
                        "note": f"CDE 临床试验平台中未找到「{drug_name}」{f'（{search_name}）' if search_name != drug_name else ''}相关试验登记。",
                        "source_url": FRONTEND_URL,
                        "method": "httpx",
                    }

                trials = []
                for ctr in sorted(set(ctrs))[:50]:
                    trials.append({
                        "registration_no": ctr,
                        "drug_name": drug_name,
                        "indication": "",
                        "trial_title": "",
                        "status": "",
                        "sponsor": "",
                    })

                return {
                    "status": "success",
                    "drug_name": drug_name,
                    "source": "CDE临床试验",
                    "trials": trials,
                    "total_count": len(trials),
                    "source_url": FRONTEND_URL,
                    "method": "httpx",
                    "note": "降级模式：完整药品信息需通过浏览器渲染获取",
                }
            finally:
                if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                    await client.aclose()

        except Exception as e:
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "CDE临床试验",
                "error_detail": str(e),
                "note": "CDE 临床试验查询失败。",
                "source_url": FRONTEND_URL,
                "method": "httpx",
            }

    async def _persist_cde_data(self, drug_name: str, data: list, task_id: str):
        """
        使用 IndexManager 持久化 CDE 数据到磁盘

        目录结构：
          sources/cde/{task_id}/
            ├── raw_data/
            │   └── raw_data.json       # 结构化试验数据
            ├── screenshots/             # 截图文件（由 Playwright 生成）
            └── metadata.json            # 任务元数据
        """
        try:
            from sources_data.storage_manager import IndexManager
        except ImportError:
            logger.warning("[CDE] IndexManager 不可用，跳过持久化")
            return

        manager = IndexManager(Path("sources"))

        try:
            task_dir = manager.create_task_directory("cde", task_id)

            json_path = task_dir / "raw_data" / "raw_data.json"
            payload = {
                "drug_name": drug_name,
                "source": "cde",
                "queried_at": datetime.now().isoformat(timespec="seconds"),
                "total_count": len(data),
                "trials": data,
            }
            content = json.dumps(payload, ensure_ascii=False, indent=2)

            json_path.parent.mkdir(parents=True, exist_ok=True)
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()

            manager.verify_disk_write(str(json_path), content)

            file_list = ["raw_data/raw_data.json"]
            screenshots_dir = task_dir / "screenshots"
            if screenshots_dir.exists():
                for sf in screenshots_dir.glob("*.png"):
                    file_list.append(f"screenshots/{sf.name}")

            manager.generate_metadata(
                "cde",
                task_id,
                metadata_info={
                    "url": SEARCH_URL,
                    "file_list": file_list,
                    "workflow_status": "completed",
                    "response_size": len(content),
                },
            )

            logger.info(f"[CDE] 数据已持久化: {task_dir}")

        except Exception as e:
            logger.error(f"[CDE] 持久化失败: {e}")
            raise

    async def _export_to_excel(self, drug_name: str, trials: list) -> str | None:
        """
        将试验数据导出为 Excel 文件（集成 cde_excel_exporter）

        Returns:
            Excel 文件路径，导出失败时返回 None
        """
        if not trials:
            return None

        try:
            from sources.cde_excel_exporter import export_cde_to_excel

            trials_data = {"registrations": trials}
            output_dir = Path("sources/cde") / self._current_task_id
            excel_path = export_cde_to_excel(
                trials_data=trials_data,
                drug_name=drug_name,
                output_dir=output_dir,
            )

            if excel_path:
                logger.info(f"[CDE] Excel 报告已生成: {excel_path}")
            return excel_path or None

        except ImportError:
            logger.warning("[CDE] cde_excel_exporter 不可用，跳过Excel导出")
            return None
        except Exception as e:
            logger.error(f"[CDE] Excel导出失败: {e}")
            return None


class CDEWorkflowEngine(BaseWorkflowEngine):
    """
    CDE 数据源工作流引擎适配器

    将 CDEDataSource 包装为 BaseWorkflowEngine 接口，
    实现 7 步标准工作流：KEYWORD → QUERY → FETCH → STORE → PARSE → MAPPING_REPORT → LLM_REPORT
    """

    def __init__(self, task_id: str | None = None):
        super().__init__("04_CDE")
        self._ds = CDEDataSource(task_id=task_id)
        self._task_id = self._ds._current_task_id

    @track_workflow_step(WorkflowStep.KEYWORD)
    async def step_keyword(self, drug_name: str) -> str:
        """Step1: 关键词准备 - 标准化药品名称"""
        logger.info("[CDE-WF] [KEYWORD] 处理药品名: %s", drug_name)
        return drug_name.strip()

    @track_workflow_step(WorkflowStep.QUERY)
    async def step_query(self, drug_name: str) -> DataSourceResult:
        """Step2: 查询数据源 - 调用 CDEDataSource.query()"""
        logger.info("[CDE-WF] [QUERY] 查询CDE临床试验: %s", drug_name)
        return await self._ds.query(drug_name)

    @track_workflow_step(WorkflowStep.FETCH)
    async def step_fetch(self, query_result: DataSourceResult) -> dict:
        """Step3: 获取原始数据 - 从查询结果中提取完整数据"""
        drug_name = query_result.get("drug_name", "unknown")
        logger.info("[CDE-WF] [FETCH] 获取原始数据: %s (%d条试验)",
                    drug_name, query_result.get("total_count", 0))
        return {
            **query_result,
            "fetched_at": datetime.now().isoformat(),
        }

    @track_workflow_step(WorkflowStep.STORE)
    async def step_store(self, raw_data: dict) -> dict:
        """Step4: 持久化存储 - 保存到 sources/04_CDE/{task_id}/"""
        drug_name = raw_data.get("drug_name", "unknown")
        trials = raw_data.get("trials", [])
        logger.info("[CDE-WF] [STORE] 持久化存储: %s (%d条)", drug_name, len(trials))
        try:
            await self._ds._persist_cde_data(drug_name, trials, self._task_id)
        except Exception as e:
            logger.warning("[CDE-WF] [STORE] 持久化失败（不影响流程）: %s", e)
        return {**raw_data, "_task_id": self._task_id}

    @track_workflow_step(WorkflowStep.PARSE)
    async def step_parse(self, stored_data: dict) -> dict:
        """Step5: 解析数据 - 结构化试验数据"""
        trials = stored_data.get("trials", [])
        parsed_trials = []
        for t in trials:
            parsed_trials.append({
                "registration_no": t.get("registration_no", ""),
                "drug_name": t.get("drug_name", ""),
                "indication": t.get("indication", ""),
                "sponsor": t.get("sponsor", ""),
                "phase": t.get("phase", ""),
                "status": t.get("status", ""),
                "trial_title": t.get("trial_title", ""),
                "registration_date": t.get("registration_date", ""),
            })
        parsed = {
            "drug_name": stored_data.get("drug_name", ""),
            "source": stored_data.get("source", "CDE临床试验"),
            "total_count": len(parsed_trials),
            "trials": parsed_trials,
            "method": stored_data.get("method", ""),
            "task_id": stored_data.get("_task_id", self._task_id),
        }
        non_empty_fields = sum(1 for t in parsed_trials if t.get("registration_no"))
        logger.info("[CDE-WF] [PARSE] 解析完成: %s → %d条有效记录",
                    parsed["drug_name"], non_empty_fields)
        return parsed

    @track_workflow_step(WorkflowStep.MAPPING_REPORT)
    async def step_mapping_report(self, parsed_data: dict) -> dict:
        """Step6: 生成映射报告(Excel) - CDE使用Excel格式"""
        import config
        task_id = parsed_data.get("task_id", self._task_id)
        output_dir = config.BASE_DIR / "outputs" / "04_CDE" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        trials = parsed_data.get("trials", [])
        excel_path = None
        try:
            from sources.cde_excel_exporter import export_cde_to_excel
            excel_path = await self._ds._export_to_excel(
                parsed_data.get("drug_name", ""), trials
            )
            if not excel_path:
                trials_data = {"registrations": trials}
                excel_path = export_cde_to_excel(
                    trials_data=trials_data,
                    drug_name=parsed_data.get("drug_name", ""),
                    output_dir=output_dir,
                )
        except Exception as e:
            logger.warning("[CDE-WF] [MAPPING_REPORT] Excel生成失败: %s", e)

        coverage = self._compute_coverage(parsed_data)
        report_info = {
            "report_type": "excel_mapping",
            "source_id": "04_CDE",
            "drug_name": parsed_data.get("drug_name", ""),
            "excel_path": str(excel_path) if excel_path else None,
            "coverage_summary": coverage,
            "generated_at": datetime.now().isoformat(),
        }

        report_json_path = output_dir / "mapping_report_meta.json"
        with open(report_json_path, 'w', encoding='utf-8') as f:
            json.dump(report_info, f, ensure_ascii=False, indent=2)

        logger.info("[CDE-WF] [MAPPING_REPORT] 映射报告已生成: %s (覆盖率%.1f%%)",
                    excel_path or "(无)", coverage.get("coverage_rate", 0))
        return {**parsed_data, "_mapping_report_path": str(excel_path) if excel_path else None,
                "_output_dir": str(output_dir)}

    @track_workflow_step(WorkflowStep.LLM_REPORT)
    async def step_llm_report(self, mapping_result: dict) -> dict:
        """Step7: 生成LLM分析报告(Markdown) - 独立于映射报告"""
        import config
        task_id = mapping_result.get("task_id", self._task_id)
        output_dir = config.BASE_DIR / "outputs" / "04_CDE" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            from llm_integration import generate_llm_report as gen_llm
            sources_dir = Path("sources") / "cde" / task_id
            llm_result = await gen_llm(
                sources_dir=sources_dir,
                output_path=output_dir / "llm_report.md",
                source_type="cde"
            )
            logger.info("[CDE-WF] [LLM_REPORT] LLM报告已生成: %s (完整度=%.0f%%)",
                       llm_result.get("report_path", "?"),
                       llm_result.get("completeness_score", 0) * 100)
            return {**mapping_result, "_llm_report_path": llm_result.get("report_path", "")}
        except Exception as e:
            logger.warning("[CDE-WF] [LLM_REPORT] LLM报告生成失败，使用降级模板: %s", e)
            fallback_md = self._build_fallback_llm_report(mapping_result)
            llm_path = output_dir / "llm_report.md"
            with open(llm_path, 'w', encoding='utf-8') as f:
                f.write(fallback_md)
            return {**mapping_result, "_llm_report_path": str(llm_path)}

    def _build_fallback_llm_report(self, data: dict) -> str:
        """LLM不可用时生成的降级Markdown报告"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        trials = data.get("trials", [])
        lines = [
            f"# CDE 临床试验数据分析报告 - {data.get('drug_name', 'Unknown')}",
            "",
            f"> **生成时间**: {now}  |  **数据源**: 中国临床试验登记与信息公示平台(CDE)  |  **模式**: 降级（无LLM）",
            "",
            "---",
            "",
            "## 1. 执行摘要",
            "",
            f"本报告基于 CDE 临床试验公示平台中关于 **{data.get('drug_name', '')}** 的登记数据进行整理。",
            f"- **检索到的试验总数**: {len(trials)}",
            f"- **数据获取方式**: {data.get('method', '未知')}",
            f"- **数据来源**: {data.get('source', 'N/A')}",
            "",
            "## 2. 试验列表概览",
            "",
            "| 序号 | 登记号(CTR) | 药品名 | 适应症 | 申办方 | 试验阶段 | 状态 |",
            "|------|-------------|--------|--------|--------|----------|------|",
        ]
        for i, t in enumerate(trials[:20], 1):
            lines.append(
                f"| {i} | {t.get('registration_no', '-')} | {t.get('drug_name', '-')} "
                f"| {t.get('indication', '-')[:30]} | {t.get('sponsor', '-')[:20]} "
                f"| {t.get('phase', '-')} | {t.get('status', '-')} |"
            )
        if len(trials) > 20:
            lines.append(f"\n*... 共 {len(trials)} 条记录，仅显示前 20 条*")

        lines.extend([
            "",
            "## 3. 统计分析",
            "",
            f"- **总试验数**: {len(trials)}",
            f"- **有登记号记录**: {sum(1 for t in trials if t.get('registration_no'))}",
            f"- **有适应症信息**: {sum(1 for t in trials if t.get('indication'))}",
            f"- **有申办方信息**: {sum(1 for t in trials if t.get('sponsor'))}",
            "",
            "## 4. 数据质量说明",
            "",
            "- 本报告由系统自动生成（降级模式，未调用LLM分析）",
            "- 建议结合原始数据进行人工审核",
            "- 数据来源：中国药物临床试验登记与信息公示平台",
            "",
            "---",
            f"*报告生成时间: {now}*",
        ])
        return "\n".join(lines)

    def _compute_coverage(self, parsed_data: dict) -> dict:
        """计算字段覆盖率"""
        trials = parsed_data.get("trials", [])
        if not trials:
            return {"total_fields": 0, "mapped_fields": 0, "coverage_rate": 0.0}
        total = len(trials) * 6
        mapped = sum(
            sum(1 for t in trials if t.get(f))
            for f in ("registration_no", "drug_name", "indication", "sponsor", "phase", "status")
        )
        rate = round(mapped / total * 100, 1) if total > 0 else 0.0
        return {"total_fields": total, "mapped_fields": mapped, "coverage_rate": rate}


# ── 模块级便捷函数（向后兼容）─────────────────────────

_data_source_instance: CDEDataSource | None = None


def _get_data_source() -> CDEDataSource:
    global _data_source_instance
    if _data_source_instance is None:
        _data_source_instance = CDEDataSource()
    return _data_source_instance





def _parse_browser_content(content: str, drug_name: str) -> list[dict]:
    """
    解析浏览器渲染后的清晰 HTML。
    列：序号 | 登记号 | 试验状态 | 药物名称 | 适应症 | 试验通俗题目
    """
    trials: list[dict] = []
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", content, re.DOTALL)
    for row in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL)
        if len(cells) < 6:
            continue
        clean = [re.sub(r"<[^>]+>", "", c).strip() for c in cells]
        reg_no = clean[1] if len(clean) > 1 else ""
        drug = clean[3] if len(clean) > 3 else ""
        indication = clean[4] if len(clean) > 4 else ""
        trial_title = clean[5] if len(clean) > 5 else ""
        status = clean[2] if len(clean) > 2 else ""
        if not reg_no or reg_no in ("登记号",):
            continue
        if drug_name and drug_name.lower() not in drug.lower():
            continue
        trials.append({
            "registration_no": reg_no,
            "drug_name": drug,
            "indication": indication,
            "trial_title": trial_title,
            "status": status,
            "sponsor": "",
        })
    return trials
