"""
sources/pdf_parser.py
=====================
LLM 报告流程专用 PDF/HTML 解析工具模块

严格流程：数据采集 → 本地持久化 → 解析 → LLM分析 → 报告生成

功能：
  - PDF 文件解析（优先 pypdf，备选 pdfplumber）
  - HTML 内容解析（BeautifulSoup 去标签）
  - 批量文档解析
  - 解析结果保存到 sources/{datasource_id}/{drug_name}_parsed.txt

使用方式：
  from sources.pdf_parser import parse_pdf_file, parse_html_content, batch_parse_documents
  
  text = parse_pdf_file(Path("sources/ema/ibuprofen_ema.pdf"))
  text = parse_html_content(html_content)
  results = batch_parse_documents(file_list, base_dir)
"""

import os
import logging
import signal
from pathlib import Path
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)


def _check_pypdf() -> bool:
    try:
        import pypdf
        return True
    except ImportError:
        return False


def _check_pdfplumber() -> bool:
    try:
        import pdfplumber
        return True
    except ImportError:
        return False


def _check_beautifulsoup() -> bool:
    try:
        from bs4 import BeautifulSoup
        return True
    except ImportError:
        return False


PYPDF_AVAILABLE = _check_pypdf()
PDFPLUMBER_AVAILABLE = _check_pdfplumber()
BS4_AVAILABLE = _check_beautifulsoup()


class TimeoutError(Exception):
    pass


def _timeout_handler(signum, frame):
    raise TimeoutError("PDF 解析超时")


def parse_pdf_file(pdf_path: Path, timeout: int = 10) -> str:
    """
    解析 PDF 文件提取文本
    
    Args:
        pdf_path: PDF 文件路径
        timeout: 超时时间（秒），单文件 <=10s
    
    Returns:
        提取的纯文本内容，失败时返回错误信息字符串
    """
    if not isinstance(pdf_path, Path):
        pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        error_msg = f"[PDF解析失败] {pdf_path.name}: 文件不存在"
        logger.warning(f"[PDFParser] {error_msg}")
        return error_msg
    
    if not pdf_path.suffix.lower() == '.pdf':
        error_msg = f"[PDF解析失败] {pdf_path.name}: 非 PDF 文件"
        logger.warning(f"[PDFParser] {error_msg}")
        return error_msg
    
    file_size_kb = pdf_path.stat().st_size / 1024
    logger.debug(f"[PDFParser] 开始解析 | 文件={pdf_path.name} | 大小={file_size_kb:.1f}KB | 超时={timeout}s")
    
    try:
        import signal
        
        old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
        signal.alarm(timeout)
        
        try:
            pdf_bytes = pdf_path.read_bytes()
            text = _extract_pdf_text(pdf_bytes, pdf_path)
            
            if not text or len(text.strip()) < 20:
                result = f"[PDF解析失败] {pdf_path.name}: 提取文本过短或为空（可能为扫描版PDF）"
                logger.warning(f"[PDFParser] {result}")
                return result
            
            logger.info(
                f"[PDFParser] ✓ 解析成功 | 文件={pdf_path.name} | "
                f"文本长度={len(text)}字符 | 大小={file_size_kb:.1f}KB"
            )
            return text
            
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)
            
    except TimeoutError as e:
        error_msg = f"[PDF解析失败] {pdf_path.name}: 解析超时（>{timeout}s）"
        logger.error(f"[PDFParser] {error_msg}")
        return error_msg
    except Exception as e:
        error_msg = f"[PDF解析失败] {pdf_path.name}: {str(e)}"
        logger.error(f"[PDFParser] {error_msg}", exc_info=True)
        return error_msg


def _extract_pdf_text(pdf_bytes: bytes, source_path: Path = None) -> str:
    """
    内部方法：按优先级提取 PDF 文本
    
    优先级：
      1. pypdf（原 PyPDF2）— 标准纯 Python 实现
      2. pdfplumber — 表格检测+文本提取，对药品 PDF 最优
      3. 正则二进制提取 — 兜底用
    """
    text = ""
    
    if PYPDF_AVAILABLE:
        try:
            import pypdf
            import tempfile
            
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(pdf_bytes)
                tmp_path = tmp.name
            
            try:
                reader = pypdf.PdfReader(tmp_path)
                pages_text = []
                for page in reader.pages:
                    t = page.extract_text()
                    if t:
                        pages_text.append(t)
                text = "\n".join(pages_text)
                
                if text and len(text) > 100:
                    logger.debug(f"[PDFParser] 使用 pypdf 提取成功 | 文本长度={len(text)}")
                    return text
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
                    
        except Exception as e:
            logger.debug(f"[PDFParser] pypdf 提取失败: {e}")
    
    if PDFPLUMBER_AVAILABLE:
        try:
            import pdfplumber
            import tempfile
            
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(pdf_bytes)
                tmp_path = tmp.name
            
            try:
                pages_text = []
                with pdfplumber.open(tmp_path) as pdf:
                    for page in pdf.pages:
                        tables = page.extract_tables()
                        for table in tables:
                            if table:
                                cells = [str(c).strip() if c else "" for c in table]
                                line = " | ".join(c for c in cells if c)
                                if line:
                                    pages_text.append(line)
                        t = page.extract_text()
                        if t:
                            pages_text.append(t)
                
                text = "\n".join(pages_text)
                
                if text and len(text) > 100:
                    logger.debug(f"[PDFParser] 使用 pdfplumber 提取成功 | 文本长度={len(text)}")
                    return text
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
                    
        except Exception as e:
            logger.debug(f"[PDFParser] pdfplumber 提取失败: {e}")
    
    if not text:
        try:
            import re
            import zlib
            
            text_parts = []
            
            try:
                for part in re.findall(rb"\(((?:[^\(\)\\]|\\.|\([^\)]*\))*)\)", pdf_bytes):
                    try:
                        decoded = part.decode("latin-1", errors="ignore")
                        if re.search(r"[A-Za-z]{3,}", decoded):
                            cleaned = re.sub(r"[\x00-\x1F\x7F]", " ", decoded)
                            text_parts.append(cleaned)
                    except Exception:
                        pass
            except Exception:
                pass
            
            try:
                for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", pdf_bytes, re.DOTALL):
                    try:
                        decompressed = zlib.decompress(match.group(1))
                        t = decompressed.decode("latin-1", errors="ignore")
                        if re.search(r"[A-Za-z]{4,}", t):
                            text_parts.append(t)
                    except Exception:
                        pass
            except Exception:
                pass
            
            text = "\n".join(text_parts)
            if text:
                logger.debug(f"[PDFParser] 使用正则二进制兜底提取 | 文本长度={len(text)}")
                
        except Exception as e:
            logger.debug(f"[PDFParser] 正则二进制提取也失败: {e}")
    
    return text


def parse_html_content(html_content: str) -> str:
    """
    解析 HTML 内容提取主要文本
    
    Args:
        html_content: HTML 原始内容
    
    Returns:
        提取的纯文本（去除标签和脚本）
    """
    if not html_content or not html_content.strip():
        return ""
    
    if not BS4_AVAILABLE:
        import re
        
        clean = re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
        clean = re.sub(r'<style[^>]*>.*?</style>', '', clean, flags=re.DOTALL | re.IGNORECASE)
        clean = re.sub(r'<[^>]+>', ' ', clean)
        clean = re.sub(r'\s+', ' ', clean).strip()
        
        logger.debug("[HTMLParser] 使用正则提取 HTML 文本")
        return clean
    
    try:
        from bs4 import BeautifulSoup
        
        soup = BeautifulSoup(html_content, 'html.parser')
        
        for script in soup(["script", "style", "nav", "footer", "header"]):
            script.decompose()
        
        text = soup.get_text(separator='\n', strip=True)
        
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        text = '\n'.join(lines)
        
        logger.debug(f"[HTMLParser] ✓ HTML 解析完成 | 文本长度={len(text)}字符")
        return text
        
    except Exception as e:
        logger.error(f"[HTMLParser] HTML 解析失败: {e}")
        import re
        clean = re.sub(r'<[^>]+>', ' ', html_content)
        clean = re.sub(r'\s+', ' ', clean).strip()
        return clean


def batch_parse_documents(file_list: List[Dict[str, str]], base_dir: Path) -> Dict[str, str]:
    """
    批量解析文档（PDF/HTML）
    
    Args:
        file_list: 文件路径列表 [{"path": "...", "type": "pdf|html"}]
        base_dir: 基础目录
    
    Returns:
        {filename: parsed_text} 字典
    """
    results = {}
    total = len(file_list)
    success_count = 0
    fail_count = 0
    
    logger.info(f"[PDFParser] 📄 开始批量解析 | 总文件数={total}")
    
    for i, file_info in enumerate(file_list, 1):
        file_path_str = file_info.get("path", "")
        file_type = file_info.get("type", "").lower()
        
        if not file_path_str:
            continue
        
        filepath = base_dir / file_path_str
        
        try:
            if file_type == "pdf":
                text = parse_pdf_file(filepath)
            elif file_type == "html":
                html_content = filepath.read_text(encoding='utf-8', errors='ignore')
                text = parse_html_content(html_content)
            else:
                logger.debug(f"[PDFParser] 跳过未知类型文件: {file_path_str} (type={file_type})")
                continue
            
            results[file_path_str] = text
            
            if text.startswith("[PDF解析失败]") or text.startswith("[HTML解析失败]"):
                fail_count += 1
            else:
                success_count += 1
                save_parsed_text(filepath, text)
            
            logger.info(
                f"[PDFParser] [{i}/{total}] {filepath.name} | "
                f"类型={file_type} | 状态={'✓' if not text.startswith('[') else '✗'}"
            )
            
        except Exception as e:
            fail_count += 1
            error_text = f"[解析异常] {filepath.name}: {str(e)}"
            results[file_path_str] = error_text
            logger.error(f"[PDFParser] [{i}/{total}] {filepath.name} 异常: {e}")
    
    logger.info(
        f"[PDFParser] 📄 批量解析完成 | 总计={total} | 成功={success_count} | 失败={fail_count}"
    )
    
    return results


def save_parsed_text(original_path: Path, content: str) -> str:
    """
    保存解析后的纯文本到 sources/{datasource_id}/{drug_name}_parsed.txt
    
    自动推断 datasource_id 和 drug_name 从原始路径。
    
    Args:
        original_path: 原始文件路径
        content: 解析后的文本内容
    
    Returns:
        保存的文件路径（失败时返回空字符串）
    """
    try:
        original_path = Path(original_path)
        
        parts = original_path.parts
        
        if len(parts) >= 2:
            datasource_id = parts[-2]
            filename = parts[-1]
            
            name_without_ext = Path(filename).stem
            safe_name = name_without_ext.rsplit('_', 1)[0] if '_' in name_without_ext else name_without_ext
            
            output_dir = original_path.parent
            output_filename = f"{safe_name}_parsed.txt"
            output_path = output_dir / output_filename
            
            output_path.write_text(content, encoding='utf-8')
            
            size_kb = len(content.encode('utf-8')) / 1024
            logger.info(
                f"[PDFParser] 💾 已保存解析文本 | {output_path.name} ({size_kb:.1f}KB)"
            )
            
            return str(output_path)
        else:
            logger.warning(f"[PDFParser] 无法推断保存路径: {original_path}")
            return ""
            
    except Exception as e:
        logger.error(f"[PDFParser] 保存解析文本失败: {original_path} - {e}")
        return ""


def discover_documents(drug_name: str, base_dir: Path) -> List[Dict[str, str]]:
    """
    自动发现指定药品的所有可解析文档（PDF/HTML）
    
    在 sources/ 各子目录中搜索与药品名相关的 .pdf 和 .html 文件。
    
    Args:
        drug_name: 药品名称
        base_dir: 基础目录（通常是 sources/ 或 sources_data/）
    
    Returns:
        [{"path": "ema/drugname_xxx.pdf", "type": "pdf"}, ...]
    """
    documents = []
    
    search_dirs = [
        "ema", "dailymed", "fda_review", "ich_m13a",
        "05_ema", "08_fda_review", "12_ich_m13a",
    ]
    
    for dir_name in search_dirs:
        dir_path = base_dir / dir_name
        if not dir_path.exists():
            continue
        
        try:
            for ext, doc_type in [(".pdf", "pdf"), (".html", "html"), (".htm", "html")]:
                pattern = f"*{drug_name}*{ext}" if drug_name else f"*{ext}"
                
                for filepath in sorted(dir_path.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True):
                    rel_path = filepath.relative_to(base_dir)
                    documents.append({
                        "path": str(rel_path),
                        "type": doc_type,
                        "full_path": str(filepath),
                        "size_kb": round(filepath.stat().st_size / 1024, 1),
                    })
                    
        except Exception as e:
            logger.debug(f"[PDFParser] 搜索目录失败 {dir_name}: {e}")
    
    logger.info(
        f"[PDFParser] 🔍 发现文档 | 药品={drug_name} | 数量={len(documents)}"
    )
    
    for doc in documents[:5]:
        logger.debug(f"  - [{doc['type']}] {doc['path']} ({doc['size_kb']}KB)")
    
    if len(documents) > 5:
        logger.debug(f"  ... 还有 {len(documents) - 5} 个文件")
    
    return documents
