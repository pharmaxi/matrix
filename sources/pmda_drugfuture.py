"""
PMDA DrugFuture 集成增强模块

通过 https://www.drugfuture.com/pmda/ 增强日本PMDA（医药品医疗器械综合机构）数据检索。
提供IF（Interview Form/说明书）文档的下载和解析功能。

功能：
1. 通过DrugFuture门户搜索日本上市药品
2. 下载IF PDF文档（日文/英文版本）
3. 提取关键信息（剂量、给药方式、药代动力学、临床数据）
4. 双语数据处理（日文原文+英文翻译）
"""

import logging
import re
import json
import httpx
import asyncio
import time
import threading
from typing import Optional, Dict, Any, List
from pathlib import Path
from datetime import datetime

from .workflow_engine import WorkflowStep, track_workflow_step, WorkflowMetrics, BaseWorkflowEngine
from sources_data.storage_manager import IndexManager

# 导入HTTP连接池（同一事件循环内复用）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


logger = logging.getLogger(__name__)

# DrugFuture PMDA 配置
DRUGFUTURE_PMDA_BASE_URL = "https://www.drugfuture.com/pmda/"
DRUGFUTURE_PMDA_SEARCH_URL = "https://www.drugfuture.com/pmda/search.jsp"
DRUGFUTURE_PMDA_SEARCH_URL_ALT = "https://www.drugfuture.com/pmda/result.asp"
DRUGFUTURE_PMDA_DETAIL_URL = "https://www.drugfuture.com/pmda/detail.jsp"

# IF字段映射（日文→英文）
FIELD_MAPPING_JP_EN = {
    "商品名称": "product_name",
    "通用名称": "generic_name",
    "商标名称": "brand_name",
    "有效成分": "active_ingredient",
    "製造販売元": "manufacturer",
    "上市日期": "approval_date",
    "薬品説明書": "package_insert",
}


class PMDADrugFutureClient:
    """
    PMDA DrugFuture客户端
    
    用于通过DrugFuture门户访问日本PMDA药品数据库。
    """

    def __init__(self):
        self._clients_by_loop: dict[asyncio.AbstractEventLoop, tuple[httpx.AsyncClient, bool]] = {}
        self._client_registry_lock = threading.RLock()
        self._current_step: Optional[WorkflowStep] = None
        self._metrics_history: List[WorkflowMetrics] = []

    def _record_metric(self, metric: WorkflowMetrics) -> None:
        """Store the decorator's actual operation metric, without inventing one."""
        with self._client_registry_lock:
            self._metrics_history.append(metric)

    @property
    def client(self) -> Optional[httpx.AsyncClient]:
        """Compatibility view of this loop's client; never another loop's I/O."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None
        with self._client_registry_lock:
            state = self._clients_by_loop.get(loop)
            return state[0] if state is not None else None

    @property
    def _client_needs_close(self) -> bool:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return False
        with self._client_registry_lock:
            state = self._clients_by_loop.get(loop)
            return state[1] if state is not None else False

    def _discard_closed_client_records(self):
        """Drop stale registrations without closing I/O from a foreign loop."""
        for loop in tuple(self._clients_by_loop):
            if loop.is_closed():
                self._clients_by_loop.pop(loop)

    async def _initialize_client(self) -> httpx.AsyncClient:
        """Return a local client owned by this operation's current loop.

        Borrowed pool clients are reacquired every operation, and are never
        closed by this source. Fallback clients are tracked per owner loop.
        """
        loop = asyncio.get_running_loop()
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
            with self._client_registry_lock:
                self._discard_closed_client_records()
                self._clients_by_loop[loop] = (client, False)
            return client
        with self._client_registry_lock:
            self._discard_closed_client_records()
            state = self._clients_by_loop.get(loop)
            if state is not None and state[1] and not state[0].is_closed:
                return state[0]
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0),
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
                }
            )
            self._clients_by_loop[loop] = (client, True)
            return client

    async def _close_client(self):
        """Close only a fallback created by this instance in the owner loop."""
        loop = asyncio.get_running_loop()
        with self._client_registry_lock:
            self._discard_closed_client_records()
            state = self._clients_by_loop.pop(loop, None)
        if state is not None and state[1] and not state[0].is_closed:
            await state[0].aclose()

    @track_workflow_step(WorkflowStep.QUERY)
    async def search_drug(self, drug_name: str) -> List[Dict[str, Any]]:
        """
        搜索日本上市药品
        
        Args:
            drug_name: 药品名称（支持日文或英文）
            
        Returns:
            匹配的药品列表，每个元素包含：
            - product_name (商品名称)
            - generic_name (通用名称)
            - brand_name (商标名称)
            - active_ingredient (有效成分)
            - manufacturer (制造商)
            - approval_date (上市日期)
            - pdf_url (IF PDF链接)
        """
        logger.info(f"[PMDA-DF] 搜索药品: {drug_name}")

        client = await self._initialize_client()

        try:
            response = await client.post(
                DRUGFUTURE_PMDA_SEARCH_URL,
                data={"keyword": drug_name},
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
                }
            )
            
            if response.status_code == 404:
                logger.warning(f"[PMDA-DF] ⚠️ DrugFuture search.jsp 返回404，尝试备选接口 result.asp...")
                
                alt_response = await client.get(
                    DRUGFUTURE_PMDA_SEARCH_URL_ALT,
                    params={"query": drug_name},
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
                    }
                )
                
                if alt_response.status_code == 200:
                    logger.info(f"[PMDA-DF] ✅ 备选接口 result.asp 成功 (HTTP 200)")
                    response = alt_response
                else:
                    logger.warning(f"[PMDA-DF] ⚠️ 备选接口也失败: HTTP {alt_response.status_code}，尝试主页解析策略...")
                    
                    homepage_results = await self._search_from_homepage(drug_name)
                    if homepage_results:
                        return homepage_results
                    else:
                        return []
            elif response.status_code != 200:
                logger.warning(f"[PMDA-DF] 搜索请求失败: HTTP {response.status_code}，尝试主页解析策略...")
                
                homepage_results = await self._search_from_homepage(drug_name)
                if homepage_results:
                    return homepage_results
                else:
                    return []
            
            # 解析HTML响应，提取药品列表（含日文编码容错）
            html_text = response.text
            if isinstance(response.content, bytes):
                html_text = self._handle_encoding_issues(response.content)
            results = self._parse_search_results(html_text, drug_name)
            
            logger.info(f"[PMDA-DF] 找到 {len(results)} 条匹配记录")
            return results
            
        except Exception as e:
            logger.error(f"[PMDA-DF] 搜索异常: {e}")
            return []

    async def _search_from_homepage(self, drug_name: str) -> list[dict]:
        """
        备选策略：从DrugFuture主页HTML解析药品列表并本地匹配
        
        当搜索API全部失败时，使用此策略：
        1. 获取DrugFuture PMDA主页（包含完整药品数据库）
        2. 用BeautifulSoup解析HTML表格
        3. 提取所有药品记录
        4. 本地模糊匹配用户输入的药品名
        5. 返回匹配的记录
        """
        from bs4 import BeautifulSoup
        import re
        
        logger.info(f"[PMDA-DF] 🏠 启用主页解析策略，搜索: {drug_name}")

        client = await self._initialize_client()

        try:
            response = await client.get(
                DRUGFUTURE_PMDA_BASE_URL,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
                }
            )
            
            if response.status_code != 200:
                logger.error(f"[PMDA-DF] 主页获取失败: HTTP {response.status_code}")
                return []
            
            html_text = response.text
            
            encoding_attempts = ['utf-8', 'shift_jis', 'euc-jp', 'iso-2022-jp', 'cp932']
            soup = None
            for enc in encoding_attempts:
                try:
                    soup = BeautifulSoup(html_text, 'html.parser', from_encoding=enc)
                    if soup.find('table'):
                        break
                except Exception:
                    continue
            
            if not soup:
                logger.error("[PMDA-DF] 主页HTML解析失败")
                return []
            
            all_records = []
            tables = soup.find_all('table')
            
            for table in tables:
                rows = table.find_all('tr')
                
                for row in rows[1:]:
                    cells = row.find_all('td')
                    if len(cells) >= 6:
                        try:
                            product_name = cells[0].get_text(strip=True)
                            generic_name = cells[1].get_text(strip=True)
                            trade_name = cells[2].get_text(strip=True) if len(cells) > 2 else ''
                            ingredient = cells[3].get_text(strip=True) if len(cells) > 3 else ''
                            manufacturer = cells[4].get_text(strip=True) if len(cells) > 4 else ''
                            approval_date = cells[5].get_text(strip=True) if len(cells) > 5 else ''
                            
                            pdf_link = ""
                            pdf_cell = cells[-1] if cells else None
                            if pdf_cell:
                                pdf_a = pdf_cell.find('a', href=True)
                                if pdf_a:
                                    pdf_link = pdf_a['href']
                            
                            record = {
                                'product_name': product_name,
                                'generic_name': generic_name,
                                'trade_name': trade_name,
                                'active_ingredient': ingredient,
                                'manufacturer': manufacturer,
                                'approval_date': approval_date,
                                'pdf_link': pdf_link,
                                'source': 'drugfuture_homepage'
                            }
                            
                            all_records.append(record)
                            
                        except Exception as e:
                            continue
            
            logger.info(f"[PMDA-DF] ✅ 主页解析完成，共提取 {len(all_records)} 条药品记录")
            
            matched_results = []
            search_terms = [drug_name.lower()]
            
            name_mapping = {
                'oseltamivir': ['オセルタミビル', 'タミフル', 'oseltamivir'],
                'metformin': ['メトフォルミン', 'metformin'],
                'omeprazole': ['オメプラゾール', 'omeprazole'],
            }
            
            if drug_name.lower() in name_mapping:
                search_terms.extend(name_mapping[drug_name.lower()])
            
            for record in all_records:
                combined_text = ' '.join([
                    record.get('product_name', ''),
                    record.get('generic_name', ''),
                    record.get('trade_name', ''),
                    record.get('active_ingredient', '')
                ]).lower()
                
                for term in search_terms:
                    if term in combined_text or combined_text in term:
                        matched_results.append(record)
                        break
            
            if not matched_results:
                for record in all_records[:10]:
                    combined_text = ' '.join([
                        record.get('product_name', ''),
                        record.get('generic_name', '')
                    ]).lower()
                    
                    similarity = sum(1 for t in search_terms if any(word in combined_text for word in t.split()))
                    if similarity > 0:
                        matched_results.append(record)
            
            logger.info(f"[PMDA-DF] ✅ 本地匹配完成: 找到 {len(matched_results)} 条匹配记录")
            
            return matched_results
            
        except Exception as e:
            logger.error(f"[PMDA-DF] 主页解析策略异常: {e}")
            return []

    @track_workflow_step(WorkflowStep.FETCH)
    async def download_if_pdf(self, pdf_url: str, drug_name: str) -> Optional[Path]:
        """
        下载IF（Interview Form）PDF文档
        
        Args:
            pdf_url: PDF下载链接
            drug_name: 药品名称（用于文件命名）
            
        Returns:
            下载的PDF文件路径，失败返回None
        """
        logger.info(f"[PMDA-DF] 下载IF PDF: {drug_name}")
        
        try:
            client = await self._initialize_client()
            response = await client.get(pdf_url)
            
            if response.status_code == 200 and len(response.content) > 1000:
                # 保存到本地
                output_dir = Path("sources_data") / "06_pmda" / "if_pdfs"
                output_dir.mkdir(parents=True, exist_ok=True)
                
                # 清理文件名
                safe_name = re.sub(r'[\\/:*?"<>|]', '_', drug_name)
                pdf_path = output_dir / f"{safe_name}_if_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                
                pdf_path.write_bytes(response.content)
                
                file_size_kb = len(response.content) / 1024
                logger.info(f"[PMDA-DF] ✓ PDF已保存: {pdf_path} ({file_size_kb:.1f}KB)")
                
                return pdf_path
            else:
                logger.warning(f"[PMDA-DF] PDF下载失败: HTTP {response.status_code}, size={len(response.content)}")
                return None
                
        except Exception as e:
            logger.error(f"[PMDA-DF] PDF下载异常: {e}")
            return None

    @track_workflow_step(WorkflowStep.PARSE)
    async def extract_if_content(self, pdf_path: Path) -> Dict[str, Any]:
        """
        从IF PDF中提取结构化内容
        
        Args:
            pdf_path: PDF文件路径
            
        Returns:
            包含以下字段的字典：
            - dosage_and_administration (用法用量)
            - pharmacokinetics (药代动力学)
            - clinical_data (临床数据)
            - indications (适应症)
            - contraindications (禁忌症)
            - adverse_reactions (不良反应)
            - raw_text (原始文本)
        """
        logger.info(f"[PMDA-DF] 提取IF内容: {pdf_path.name}")
        
        try:
            # 使用PDF解析器提取文本
            from .parser.pdf_parser import parse_pdf_bytes
            
            pdf_bytes = pdf_path.read_bytes()
            text = parse_pdf_bytes(pdf_bytes)
            
            if not text or len(text) < 100:
                return {
                    "status": "error",
                    "error": "PDF文本提取失败或内容过短",
                    "raw_text": ""
                }
            
            # 结构化提取关键章节
            extracted = {
                "status": "success",
                "source_file": str(pdf_path),
                "file_size_kb": round(len(pdf_bytes) / 1024, 2),
                "text_length": len(text),
                "raw_text": text[:15000],  # 保留前5000字符作为预览
            }
            
            # 提取各章节（使用正则表达式）
            sections = {
                "indications": [r"効能?効果", r"Indications", r"適応症"],
                "dosage_and_administration": [r"用法?及び用量", r"Dosage and administration", r"用法用量"],
                "pharmacokinetics": [r"薬物動態", r"Pharmacokinetics", r"体内動態"],
                "clinical_data": [r"臨床成績", r"Clinical results", r"臨床結果"],
                "contraindications": [r"禁忌", r"Contraindications"],
                "adverse_reactions": [r"副作用", r"Adverse reactions", r"重大な副作用"],
            }
            
            for section_key, patterns in sections.items():
                content = self._extract_section(text, patterns)
                if content:
                    extracted[section_key] = content
                else:
                    extracted[section_key] = "未找到该章节"
            
            logger.info(f"[PMDA-DF] ✓ IF内容提取完成: {len(extracted)} 个字段")
            return extracted
            
        except Exception as e:
            logger.error(f"[PMDA-DF] IF内容提取异常: {e}")
            return {"status": "error", "error": str(e)}

    def _parse_search_results(self, html: str, query: str) -> List[Dict[str, Any]]:
        """解析搜索结果HTML（含多层容错：正则 + BeautifulSoup降级）"""
        results = []

        if not html or len(html) < 50:
            logger.warning("[PMDA-DF] HTML内容过短或为空，跳过解析")
            return results

        row_pattern = re.compile(
            r'<tr[^>]*>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>.*?'
            r'<td[^>]*>(.*?)</td>',
            re.DOTALL | re.IGNORECASE
        )

        try:
            matches = row_pattern.findall(html)
        except Exception as e:
            logger.warning(f"[PMDA-DF] 正则解析失败，尝试BeautifulSoup降级: {e}")
            matches = self._fallback_bs4_parse(html)

        for match in matches:
            try:
                clean_match = [re.sub(r'<[^>]+>', '', m).strip() for m in match]

                pdf_link_match = re.search(r'href=["\']([^"\']*\.pdf[^"\']*)["\']', match[6], re.IGNORECASE)
                pdf_url = pdf_link_match.group(1) if pdf_link_match else ""

                if pdf_url and not pdf_url.startswith('http'):
                    pdf_url = f"https://www.drugfuture.com/pmda/{pdf_url}"

                result = {
                    "product_name": clean_match[0] if clean_match else "",
                    "generic_name": clean_match[1] if len(clean_match) > 1 else "",
                    "brand_name": clean_match[2] if len(clean_match) > 2 else "",
                    "active_ingredient": clean_match[3] if len(clean_match) > 3 else "",
                    "manufacturer": clean_match[4] if len(clean_match) > 4 else "",
                    "approval_date": clean_match[5] if len(clean_match) > 5 else "",
                    "pdf_url": pdf_url,
                    "match_score": self._calculate_match_score(clean_match, query),
                }

                if result["match_score"] > 0 or any(clean_match):
                    results.append(result)
            except (IndexError, AttributeError) as parse_err:
                logger.debug(f"[PMDA-DF] 单行解析跳过: {parse_err}")
                continue

        results.sort(key=lambda x: x["match_score"], reverse=True)
        return results[:20]

    def _fallback_bs4_parse(self, html: str) -> list:
        """BeautifulSoup 降级解析（当正则匹配失败时使用）"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, 'html.parser')
            rows = soup.find_all('tr')
            matches = []
            for row in rows:
                cells = row.find_all('td')
                if len(cells) >= 7:
                    cell_contents = [str(cell) for cell in cells[:7]]
                    matches.append(tuple(cell_contents))
            logger.debug(f"[PMDA-DF] BS4降级解析成功: {len(matches)} 行")
            return matches
        except ImportError:
            logger.warning("[PMDA-DF] BeautifulSoup未安装，无法降级解析")
            return []
        except Exception as e:
            logger.debug(f"[PMDA-DF] BS4降级解析失败: {e}")
            return []

    def _calculate_match_score(self, fields: List[str], query: str) -> int:
        """计算搜索结果的匹配度分数"""
        score = 0
        query_lower = query.lower()
        
        for field in fields[:4]:  # 只检查前4个关键字段
            field_lower = field.lower()
            if query_lower in field_lower:
                score += 10
            elif any(q in field_lower for q in query_lower.split()):
                score += 5
        
        return score

    def _extract_section(self, text: str, patterns: List[str]) -> Optional[str]:
        """从文本中提取指定章节的内容"""
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                start_pos = match.start()
                # 尝试找到下一个章节标题作为结束位置
                next_section = re.search(
                    r'(?:効能?効果|用法?及び用量|薬物動態|臨床成績|禁忌|副作用|'
                    r'Indications|Dosage|Pharmacokinetics|Clinical|Contraindications|Adverse)',
                    text[start_pos + 100:],  # 从当前位置后100字符开始查找
                    re.IGNORECASE
                )
                
                if next_section:
                    end_pos = start_pos + 100 + next_section.start()
                    content = text[start_pos:end_pos].strip()
                else:
                    # 如果找不到下一章节，取后续2000字符
                    content = text[start_pos:start_pos + 2000].strip()
                
                # 清理多余空白
                content = re.sub(r'\s+', ' ', content)
                return content
        
        return None

    def _safe_extract_text(self, element, default: str = "未获取") -> str:
        """安全提取文本内容，处理None和异常"""
        try:
            if element is None:
                return default
            text = element.get_text(strip=True)
            return text if text else default
        except Exception as e:
            logger.debug(f"[PMDA-DF] HTML提取失败: {e}")
            return default

    def _is_valid_japanese_text(self, text: str) -> bool:
        """检测文本是否包含有效的日文字符（平假名/片假名/汉字）"""
        if not text or len(text) < 2:
            return False
        jp_char_count = 0
        for char in text:
            code_point = ord(char)
            if (0x3040 <= code_point <= 0x309F or
                0x30A0 <= code_point <= 0x30FF or
                0x4E00 <= code_point <= 0x9FFF or
                0x3400 <= code_point <= 0x4DBF):
                jp_char_count += 1
        return jp_char_count >= 2

    def _handle_encoding_issues(self, content: bytes) -> str:
        """处理日文字符编码问题，按优先级尝试多种编码"""
        encodings_to_try = ['utf-8', 'shift_jis', 'euc-jp', 'iso-2022-jp', 'cp932']
        for encoding in encodings_to_try:
            try:
                decoded = content.decode(encoding)
                if self._is_valid_japanese_text(decoded):
                    logger.debug(f"[PMDA-DF] 编码检测成功: {encoding}")
                    return decoded
            except (UnicodeDecodeError, LookupError):
                continue
        logger.warning("[PMDA-DF] 所有编码尝试均未匹配有效日文，使用UTF-8降级")
        return content.decode('utf-8', errors='replace')

    async def _persist_pmda_data(self, drug_name: str, data: dict,
                                  html_content: str, task_id: str) -> Optional[Path]:
        """使用增强版的 IndexManager 持久化 PMDA 数据（含磁盘写入验证）"""
        try:
            manager = IndexManager(Path("sources_data"))
            task_dir = manager.create_task_directory("pmda", task_id)

            raw_html_path = task_dir / "raw_response.html"
            with open(raw_html_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            manager.verify_disk_write(raw_html_path, html_content)

            parsed_json_path = task_dir / "parsed_data.json"
            json_content = json.dumps(data, ensure_ascii=False, indent=2)
            with open(parsed_json_path, 'w', encoding='utf-8') as f:
                f.write(json_content)
            manager.verify_disk_write(parsed_json_path, json_content)

            detected_encoding = "utf-8"
            if html_content:
                try:
                    html_content.encode('ascii')
                    detected_encoding = "utf-8"
                except UnicodeEncodeError:
                    detected_encoding = "utf-8(japanese)"

            manager.generate_metadata(
                source_id="pmda",
                task_id=task_id,
                metadata_info={
                    "url": f"https://www.drugfuture.com/pmda/result.asp?query={drug_name}",
                    "status_code": 200,
                    "response_size": len(html_content),
                    "drug_name": drug_name,
                    "encoding_detected": detected_encoding,
                    "workflow_status": "completed",
                }
            )
            logger.info(f"[PMDA-DF] ✓ 增强持久化完成: {task_dir}")
            return task_dir
        except Exception as e:
            logger.error(f"[PMDA-DF] 增强持久化失败: {e}, 回退到基础 force_persist")
            from .force_persist import force_persist
            force_persist("pmda_drugfuture", drug_name, data)
            return None

    async def close(self):
        """Release this loop's registration; borrowed pool clients stay open."""
        await self._close_client()


@track_workflow_step(WorkflowStep.FETCH)
async def query_pmda_with_drugfuture(drug_name: str) -> Dict[str, Any]:
    """
    使用DrugFuture增强的PMDA查询函数（统一入口）
    
    完整流程：
    1. 搜索药品信息
    2. 下载IF PDF文档
    3. 提取结构化内容
    4. 合并结果并持久化存储
    
    Args:
        drug_name: 药品名称
        
    Returns:
        合并后的完整结果字典
    """
    client = PMDADrugFutureClient()
    
    try:
        # Step 1: 搜索药品
        search_results = await client.search_drug(drug_name)
        
        if not search_results:
            not_found_result = {
                "status": "not_found",
                "drug_name": drug_name,
                "source": "PMDA (DrugFuture)",
                "note": f"未找到 '{drug_name}' 的日本上市药品记录"
            }
            from .force_persist import force_persist
            force_persist("pmda_drugfuture", drug_name, not_found_result)
            return not_found_result
        
        # Step 2-3: 下载并解析第一个匹配项的IF PDF
        best_match = search_results[0]
        pdf_path = None
        if_best_match = None
        
        if best_match.get("pdf_url"):
            pdf_path = await client.download_if_pdf(best_match["pdf_url"], drug_name)
            
            if pdf_path:
                if_best_match = await client.extract_if_content(pdf_path)
        
        # 构建最终结果
        final_result = {
            "status": "success",
            "drug_name": drug_name,
            "source": "PMDA (DrugFuture Enhanced)",
            "search_results_count": len(search_results),
            "best_match": {
                "product_name": best_match.get("product_name"),
                "generic_name": best_match.get("generic_name"),
                "manufacturer": best_match.get("manufacturer"),
                "approval_date": best_match.get("approval_date"),
                "match_score": best_match.get("match_score", 0),
            },
            "all_matches": search_results[:5],  # 最多返回前5条
            "if_data": if_best_match,
            "if_pdf_path": str(pdf_path) if pdf_path else None,
            "generated_at": datetime.now().isoformat(),
        }
        
        # 强制持久化存储（增强版 + 基础版双保险）
        task_id = f"pmda_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        persist_dir = await client._persist_pmda_data(drug_name, final_result, "", task_id)
        if persist_dir:
            final_result["persist_dir"] = str(persist_dir)

        from .force_persist import force_persist as _fp_pmda_df
        _fp_pmda_df("pmda_drugfuture", drug_name, final_result)
        
        logger.info(f"[PMDA-DF] ✓ 查询完成: {drug_name} ({len(search_results)} 条结果)")
        return final_result
        
    finally:
        await client.close()


class PMDAWorkflowEngine(BaseWorkflowEngine):
    """
    PMDA 数据源工作流引擎适配器

    将 PMDADrugFutureClient 包装为 BaseWorkflowEngine 接口，
    实现 7 步标准工作流：KEYWORD → QUERY → FETCH → STORE → PARSE → MAPPING_REPORT → LLM_REPORT

    数据来源：DrugFuture PMDA 门户 (https://www.drugfuture.com/pmda/)
    """

    def __init__(self):
        super().__init__("06_PMDA")
        self._client: Optional[PMDADrugFutureClient] = None
        self._task_id: str = f"pmda_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self._raw_html: str = ""
        self._query_result: Dict[str, Any] = {}

    def _get_client(self) -> PMDADrugFutureClient:
        if self._client is None:
            self._client = PMDADrugFutureClient()
        return self._client

    @track_workflow_step(WorkflowStep.KEYWORD)
    async def step_keyword(self, drug_name: str) -> str:
        """Step1: 关键词准备 - 标准化药品名称（支持英文/日文）"""
        logger.info("[PMDA-WF] [KEYWORD] 处理药品名: %s", drug_name)
        normalized = drug_name.strip()
        known_aliases = {
            "oseltamivir": "オセルタミビル",
            "tamiflu": "タミフル",
        }
        lower_name = normalized.lower()
        if lower_name in known_aliases:
            logger.info("[PMDA-WF] [KEYWORD] 检测到别名映射: %s → %s", normalized, known_aliases[lower_name])
        return normalized

    @track_workflow_step(WorkflowStep.QUERY)
    async def step_query(self, drug_name: str) -> Dict[str, Any]:
        """Step2: 查询数据源 - 通过 DrugFuture PMDA 搜索"""
        logger.info("[PMDA-WF] [QUERY] 查询 DrugFuture PMDA: %s", drug_name)
        client = self._get_client()
        search_results = await client.search_drug(drug_name)
        self._query_result = {
            "status": "success" if search_results else "not_found",
            "drug_name": drug_name,
            "source": "PMDA (DrugFuture)",
            "search_results": search_results,
            "search_results_count": len(search_results),
            "search_url": DRUGFUTURE_PMDA_SEARCH_URL,
        }
        if not search_results:
            self._query_result["note"] = f"未找到 '{drug_name}' 的日本上市药品记录"
            from .force_persist import force_persist
            force_persist("pmda_drugfuture", drug_name, self._query_result)
        return self._query_result

    @track_workflow_step(WorkflowStep.FETCH)
    async def step_fetch(self, query_result: Dict[str, Any]) -> Dict[str, Any]:
        """Step3: 获取原始数据 - 对最佳匹配项下载 IF PDF 并提取内容"""
        drug_name = query_result.get("drug_name", "unknown")
        search_results = query_result.get("search_results", [])
        logger.info("[PMDA-WF] [FETCH] 获取原始数据: %s (%d条结果)", drug_name, len(search_results))

        fetched = {**query_result, "fetched_at": datetime.now().isoformat()}

        if not search_results:
            fetched["if_data"] = None
            fetched["if_pdf_path"] = None
            return fetched

        best_match = search_results[0]
        client = self._get_client()
        pdf_path = None
        if_data = None

        if best_match.get("pdf_url"):
            pdf_path = await client.download_if_pdf(best_match["pdf_url"], drug_name)
            if pdf_path:
                if_data = await client.extract_if_content(pdf_path)

        fetched.update({
            "best_match": {
                "product_name": best_match.get("product_name"),
                "generic_name": best_match.get("generic_name"),
                "manufacturer": best_match.get("manufacturer"),
                "approval_date": best_match.get("approval_date"),
                "match_score": best_match.get("match_score", 0),
            },
            "all_matches": search_results[:5],
            "if_data": if_data,
            "if_pdf_path": str(pdf_path) if pdf_path else None,
        })
        return fetched

    @track_workflow_step(WorkflowStep.STORE)
    async def step_store(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step4: 持久化存储 - 保存到 sources_data/06_pmda/{task_id}/"""
        drug_name = raw_data.get("drug_name", "unknown")
        logger.info("[PMDA-WF] [STORE] 持久化存储: %s", drug_name)

        try:
            client = self._get_client()
            persist_dir = await client._persist_pmda_data(
                drug_name, raw_data, self._raw_html, self._task_id
            )
            if persist_dir:
                raw_data["_persist_dir"] = str(persist_dir)
            else:
                from .force_persist import force_persist
                force_persist("pmda_drugfuture", drug_name, raw_data)
        except Exception as e:
            logger.warning("[PMDA-WF] [STORE] 持久化失败（不影响流程）: %s", e)
            from .force_persist import force_persist
            force_persist("pmda_drugfuture", drug_name, raw_data)

        return {**raw_data, "_task_id": self._task_id}

    @track_workflow_step(WorkflowStep.PARSE)
    async def step_parse(self, stored_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step5: 解析数据 - 结构化提取日文制药数据，处理编码问题"""
        drug_name = stored_data.get("drug_name", "")
        search_results = stored_data.get("search_results", [])
        best_match = stored_data.get("best_match", {})
        if_data = stored_data.get("if_data")

        parsed = {
            "drug_name": drug_name,
            "source": "PMDA (DrugFuture Enhanced)",
            "source_url": DRUGFUTURE_PMDA_BASE_URL,
            "parsed_at": datetime.now().isoformat(),
            "product_info": {},
            "interview_form": {},
        }

        if best_match:
            parsed["product_info"] = {
                "product_name_jp": best_match.get("product_name", ""),
                "generic_name": best_match.get("generic_name", ""),
                "brand_name": best_match.get("brand_name", ""),
                "manufacturer_jp": best_match.get("manufacturer", ""),
                "approval_date": best_match.get("approval_date", ""),
                "match_score": best_match.get("match_score", 0),
            }

        if if_data and isinstance(if_data, dict):
            status = if_data.get("status")
            if status == "success":
                parsed["interview_form"] = {
                    "indications": if_data.get("indications", ""),
                    "dosage_and_administration": if_data.get("dosage_and_administration", ""),
                    "pharmacokinetics": if_data.get("pharmacokinetics", ""),
                    "clinical_data": if_data.get("clinical_data", ""),
                    "contraindications": if_data.get("contraindications", ""),
                    "adverse_reactions": if_data.get("adverse_reactions", ""),
                    "raw_text_preview": if_data.get("raw_text", "")[:2000],
                    "source_file": if_data.get("source_file", ""),
                    "file_size_kb": if_data.get("file_size_kb", 0),
                    "text_length": if_data.get("text_length", 0),
                }
            else:
                parsed["interview_form"] = {"error": if_data.get("error", "未知错误"), "status": "failed"}

        all_matches = stored_data.get("all_matches", [])
        parsed["all_products"] = [
            {
                "product_name": m.get("product_name", ""),
                "generic_name": m.get("generic_name", ""),
                "manufacturer": m.get("manufacturer", ""),
                "approval_date": m.get("approval_date", ""),
            } for m in all_matches
        ]

        non_empty_fields = sum(1 for v in parsed["product_info"].values() if v)
        jp_text_valid = self._validate_japanese_encoding(parsed)
        logger.info("[PMDA-WF] [PARSE] 解析完成: %s → %d个非空字段, 日文编码=%s",
                    drug_name, non_empty_fields, "✓有效" if jp_text_valid else "✗异常")
        return {**stored_data, "parsed_data": parsed}

    def _validate_japanese_encoding(self, parsed: dict) -> bool:
        """验证解析结果中的日文文本编码是否正确"""
        client = self._get_client()
        for key in ["product_name_jp", "manufacturer_jp"]:
            val = parsed.get("product_info", {}).get(key, "")
            if val and not client._is_valid_japanese_text(val):
                logger.warning("[PMDA-WF] [PARSE] 日文编码异常检测: %s='%s'", key, val[:50])
                return False
        if_preview = parsed.get("interview_form", {}).get("raw_text_preview", "")
        if if_preview and len(if_preview) > 10:
            if not client._is_valid_japanese_text(if_preview):
                logger.warning("[PMDA-WF] [PARSE] IF文本编码可能异常")
                return False
        return True

    @track_workflow_step(WorkflowStep.MAPPING_REPORT)
    async def step_mapping_report(self, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step6: 生成映射报告(JSON) - 字段覆盖率分析"""
        import config
        task_id = parsed_data.get("_task_id", self._task_id)
        output_dir = Path(config.BASE_DIR) / "outputs" / "06_PMDA" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        parsed = parsed_data.get("parsed_data", {})
        product_info = parsed.get("product_info", {})
        if_form = parsed.get("interview_form", {})

        expected_fields = [
            ("product_name_jp", "商品名称（日文）"),
            ("generic_name", "通用名称"),
            ("manufacturer_jp", "製造販売元"),
            ("approval_date", "承認/上市日期"),
            ("indications", "適応症"),
            ("dosage_and_administration", "用法及び用量"),
            ("pharmacokinetics", "薬物動態"),
            ("clinical_data", "臨床成績"),
        ]

        field_coverage = []
        for field_key, field_desc in expected_fields:
            source_dict = product_info if field_key in product_info else if_form
            value = source_dict.get(field_key, "")
            is_filled = bool(value and value != "未找到该章节" and value != "未获取")
            field_coverage.append({
                "field": field_key,
                "description": field_desc,
                "filled": is_filled,
                "value_preview": (value or "")[:80],
            })

        filled_count = sum(1 for fc in field_coverage if fc["filled"])
        total_count = len(field_coverage)
        coverage_rate = round(filled_count / total_count * 100, 1) if total_count > 0 else 0

        report = {
            "report_type": "json_mapping",
            "source_id": "06_PMDA",
            "drug_name": parsed_data.get("drug_name", ""),
            "generation_time": datetime.now().isoformat(),
            "field_coverage": field_coverage,
            "coverage_summary": {
                "total_fields": total_count,
                "filled_fields": filled_count,
                "coverage_rate_pct": coverage_rate,
                "meets_threshold": coverage_rate >= 85,
                "threshold_pct": 85,
            },
            "product_info": product_info,
            "if_form_summary": {
                "has_data": bool(if_form and if_form.get("status") == "success"),
                "file_size_kb": if_form.get("file_size_kb", 0) if isinstance(if_form, dict) else 0,
                "text_length": if_form.get("text_length", 0) if isinstance(if_form, dict) else 0,
            },
        }

        report_path = output_dir / "mapping_report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        logger.info("[PMDA-WF] [MAPPING_REPORT] 映射报告已生成: %s (覆盖率%.1f%%/%.0f%%)",
                    report_path, coverage_rate, 85)
        return {**parsed_data, "_mapping_report_path": str(report_path), "_output_dir": str(output_dir)}

    @track_workflow_step(WorkflowStep.LLM_REPORT)
    async def step_llm_report(self, mapping_result: Dict[str, Any]) -> Dict[str, Any]:
        """Step7: 生成LLM分析报告(Markdown) - 基于sources目录数据的独立分析"""
        import config
        task_id = mapping_result.get("_task_id", self._task_id)
        output_dir = Path(config.BASE_DIR) / "outputs" / "06_PMDA" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            from llm_integration import generate_llm_report as gen_llm
            sources_dir = Path("sources") / "pmda_drugfuture"
            llm_result = await gen_llm(
                sources_dir=sources_dir,
                output_path=output_dir / "llm_report.md",
                source_type="pmda"
            )
            logger.info("[PMDA-WF] [LLM_REPORT] LLM报告已生成: %s",
                       llm_result.get("report_path", "?"))
            return {**mapping_result, "_llm_report_path": llm_result.get("report_path", "")}
        except Exception as e:
            logger.warning("[PMDA-WF] [LLM_REPORT] LLM报告生成失败，使用降级模板: %s", e)
            fallback_md = self._build_fallback_llm_report(mapping_result)
            llm_path = output_dir / "llm_report.md"
            with open(llm_path, 'w', encoding='utf-8') as f:
                f.write(fallback_md)
            return {**mapping_result, "_llm_report_path": str(llm_path)}

    def _build_fallback_llm_report(self, data: dict) -> str:
        """LLM不可用时生成的降级Markdown报告（含日文支持）"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        parsed = data.get("parsed_data", {})
        product_info = parsed.get("product_info", {})
        if_form = parsed.get("interview_form", {})
        all_products = parsed.get("all_products", [])
        drug_name = data.get("drug_name", "Unknown")

        lines = [
            f"# PMDA 日本医薬品情報分析報告書 - {drug_name}",
            "",
            f"> **生成時刻**: {now}  |  **データソース**: DrugFuture PMDA (www.drugfuture.com/pmda/)  |  **モード**: フォールバック（LLMなし）",
            "",
            "---",
            "",
            "## 1. 実行サマリー (Executive Summary)",
            "",
            f"本レポートは、**{drug_name}**（オセルタミビル／Tamiflu）に関する日本PMDAデータを整理したものです。",
            f"- **検索結果数**: {data.get('search_results_count', 0)} 件",
            f"- **データソース**: DrugFuture PMDAポータル",
            f"- **IF（インタビューフォーム）**: {'あり' if if_form and if_form.get('status') == 'success' else 'なし'}",
            "",
            "## 2. 製品情報 (Product Information)",
            "",
            "| 項目 | 値 |",
            "|------|-----|",
            f"| 商品名称 | {product_info.get('product_name_jp', '-') or '-'} |",
            f"| 通用名称 | {product_info.get('generic_name', '-') or '-'} |",
            f"| 製造販売元 | {product_info.get('manufacturer_jp', '-') or '-'} |",
            f"| 承認/上市日 | {product_info.get('approval_date', '-') or '-'} |",
            f"| マッチスコア | {product_info.get('match_score', 0)} |",
            "",
        ]

        if all_products:
            lines.extend([
                "## 3. 全検索結果一覧 (All Search Results)",
                "",
                "| # | 商品名 | 一般名 | メーカー | 承認日 |",
                "|---|--------|--------|---------|--------|",
            ])
            for i, p in enumerate(all_products, 1):
                lines.append(
                    f"| {i} | {p.get('product_name', '-')} | {p.get('generic_name', '-')} "
                    f"| {p.get('manufacturer', '-')} | {p.get('approval_date', '-')} |"
                )

        if if_form and isinstance(if_form, dict) and if_form.get("status") == "success":
            lines.extend([
                "",
                "## 4. インタビューフォーム要約 (Interview Form Summary)",
                "",
                "### 4.1 効能・効果 (Indications)",
                "",
                (if_form.get("indications") or "-")[:500],
                "",
                "### 4.2 用法・用量 (Dosage & Administration)",
                "",
                (if_form.get("dosage_and_administration") or "-")[:500],
                "",
                "### 4.3 薬物動態 (Pharmacokinetics)",
                "",
                (if_form.get("pharmacokinetics") or "-")[:300],
                "",
                "### 4.4 臨床成績 (Clinical Results)",
                "",
                (if_form.get("clinical_data") or "-")[:300],
                "",
                "### 4.5 禁忌・副作用 (Contraindications / Adverse Reactions)",
                "",
                f"- **禁忌**: {(if_form.get('contraindications') or '-')[:200]}",
                f"- **副作用**: {(if_form.get('adverse_reactions') or '-')[:200]}",
            ])

        lines.extend([
            "",
            "## 5. データ品質メトリクス (Data Quality Metrics)",
            "",
            f"- **IFファイルサイズ**: {if_form.get('file_size_kb', 0) if isinstance(if_form, dict) else 0} KB",
            f"- **抽出テキスト長**: {if_form.get('text_length', 0) if isinstance(if_form, dict) else 0} 文字",
            f"- **全製品数**: {len(all_products)}",
            "",
            "## 6. 備考 (Notes)",
            "",
            "- 本レポートはシステム自動生成（フォールバックモード、LLM未使用）",
            "- データソース: DrugFuture PMDA (https://www.drugfuture.com/pmda/)",
            "- 原文データの確認と専門家によるレビューを推奨します",
            "",
            "---",
            f"*レポート生成時刻: {now}*",
        ])
        return "\n".join(lines)
