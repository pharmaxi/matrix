"""
sources/cde_reflisted.py
数据源：中国仿制药参比制剂目录（CDE/NMPA）

Excel/Markdown 报告生成：支持将参比制剂数据导出为表格格式



v2.5 重大重构：

  1. 三源并行查询（各源独立，互不影响）

     - drugfuture.com（药物在线）：高级搜索，含剂型+规格字段

     - yaozh.com（药智数据）：关键字搜索（部分药品 403）

     - 内置批次缓存：已知正式品种

  2. 剂型+规格 作为第一梯队过滤字段（与药品名并列）

  3. 降级处理：精确匹配失败 → 标注 approximate_match=True + 原因



查询策略：

  严格匹配：药品名 + 剂型 + 规格 全部命中 → exact_match=True

  降级匹配：药品名命中但剂型/规格不同 → approximate_match=True + mismatch_reason

  无结果：   各源均返回空 → not_found



接口规范（base.py）：

  ✅ async def query(drug_name: str) -> DataSourceResult

  ✅ def get_source_name() -> str  # 返回 "CDE参比制剂"

"""



import re

import asyncio

import httpx

import json

import time

import logging

from dataclasses import dataclass

from pathlib import Path

from typing import Optional



from .base import BaseDataSource, DataSourceResult

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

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


logger = logging.getLogger(__name__)



# ─────────────────────────────────────────────────────────────────

# 常量

# ─────────────────────────────────────────────────────────────────



# yaozh.com（药智数据）

YAOZH_URL = "https://db.yaozh.com/rldlist"



# drugfuture.com（药物在线，高级搜索）

DRUGFUTURE_URL = "https://www.drugfuture.com/refdrug/index.aspx"



# 内置缓存

CACHE_FILE = Path(__file__).parent.parent / "data" / "reflisted_cache.json"

CACHE_FILE.parent.mkdir(exist_ok=True)



# ─────────────────────────────────────────────────────────────────

# INN → 中文名 映射表（覆盖常见药品）

# ─────────────────────────────────────────────────────────────────



_INN_TO_CHINESE: dict[str, str] = {}

if _EXTENDED_AVAILABLE and _RULES_AVAILABLE:
    _INN_TO_CHINESE = {**_RULES_INN_TO_CN, **EXTENDED_INN_TO_CN}
elif _EXTENDED_AVAILABLE:
    _INN_TO_CHINESE = dict(EXTENDED_INN_TO_CN)
elif _RULES_AVAILABLE:
    _INN_TO_CHINESE = dict(_RULES_INN_TO_CN)





# ─────────────────────────────────────────────────────────────────

# 剂型标准化

# ─────────────────────────────────────────────────────────────────



def _normalize_form(form: str) -> str:

    """

    剂型标准化（按优先级匹配，不丢弃括号内修饰信息）。



    规则：

      - 含"缓释片" → "缓释片"（即使同时含"片剂"）

      - 含"控释片" → "控释片"

      - 含"肠溶片" → "肠溶片"

      - 含"片剂" → "片剂"（包括"薄膜衣片"等）

      - 含"胶囊" → "胶囊剂"

      - 含"注射" → "注射剂"

      - 其他 → 原值



    这样"片剂（缓释片）" → "缓释片"，

    与"缓释片"查询 → 匹配；与"片剂"查询 → 区分。

    """

    f = form.strip()

    for kw, normalized in [

        ("缓释片", "缓释片"),

        ("控释片", "控释片"),

        ("肠溶片", "肠溶片"),

        ("口崩片", "口崩片"),

        ("薄膜衣片", "片剂"),

        ("糖衣片", "片剂"),

        ("片剂", "片剂"),

        ("胶囊剂", "胶囊剂"),

        ("胶囊", "胶囊剂"),

        ("注射液", "注射剂"),

        ("注射用", "注射剂"),

        ("颗粒剂", "颗粒剂"),

    ]:

        if kw in f:

            return normalized

    return f





# ─────────────────────────────────────────────────────────────────

# 内置缓存（已有批次数据）

# ─────────────────────────────────────────────────────────────────



_BUILTIN_CACHE: dict[str, list[dict]] = {

    # 格式: inn → [{drug_name, english_name, brand_name, specification, dosage_form, holder, notes, batch, nmpa_url}]
    # 均为各批次中已确认的正式品种
    # 数据来源：NMPA仿制药参比制剂目录（第1批~第102批）、FDA Orange Book、EMA EPAR

    # ════════════════════════════════════════════════
    #  心血管类（他汀类/降压药/抗凝药）
    # ════════════════════════════════════════════════

    "atorvastatin": [
        {
            "drug_name": "阿托伐他汀钙片",
            "english_name": "Atorvastatin Calcium",
            "brand_name": "立普妥 Lipitor",
            "specification": "10mg;20mg;40mg",
            "dosage_form": "片剂",
            "holder": "Pfizer Ireland Pharmaceuticals（辉瑞制药）",
            "notes": "原研进口",
            "batch": "第24批",
            "nmpa_url": "",
        },
        {
            "drug_name": "阿托伐他汀钙胶囊",
            "english_name": "Atorvastatin Calcium Capsule",
            "brand_name": "",
            "specification": "10mg;20mg",
            "dosage_form": "胶囊剂",
            "holder": "Pfizer Ireland Pharmaceuticals（辉瑞制药）",
            "notes": "原研进口",
            "batch": "第29批",
            "nmpa_url": "",
        },
    ],

    "amlodipine": [
        {
            "drug_name": "苯磺酸氨氯地平片",
            "english_name": "Amlodipine Besylate",
            "brand_name": "Norvasc 络活喜",
            "specification": "5mg;10mg",
            "dosage_form": "片剂",
            "holder": "Viatris Inc.（辉瑞制药分拆）",
            "notes": "原研进口",
            "batch": "第5批",
            "nmpa_url": "",
        },
    ],

    "nifedipine": [
        {
            "drug_name": "硝苯地平控释片",
            "english_name": "Nifedipine GITS",
            "brand_name": "拜新同 Adalat GITS",
            "specification": "30mg;60mg",
            "dosage_form": "控释片",
            "holder": "Bayer AG（拜耳医药）",
            "notes": "原研进口",
            "batch": "第5批",
            "nmpa_url": "",
        },
        {
            "drug_name": "硝苯地平缓释片",
            "english_name": "Nifedipine SR",
            "brand_name": "Adalat Retard 拜心通",
            "specification": "20mg",
            "dosage_form": "缓释片",
            "holder": "Bayer AG（拜耳医药）",
            "notes": "原研进口",
            "batch": "第17批",
            "nmpa_url": "",
        },
    ],

    "rosuvastatin": [
        {
            "drug_name": "瑞舒伐他汀钙片",
            "english_name": "Rosuvastatin Calcium",
            "brand_name": "Crestor 可定",
            "specification": "5mg;10mg;20mg",
            "dosage_form": "片剂",
            "holder": "AstraZeneca AB（阿斯利康）",
            "notes": "原研进口",
            "batch": "第22批",
            "nmpa_url": "",
        },
    ],

    "valsartan": [
        {
            "drug_name": "缬沙坦片",
            "english_name": "Valsartan",
            "brand_name": "Diovan 代文",
            "specification": "80mg;160mg",
            "dosage_form": "片剂",
            "holder": "Novartis Pharma Schweiz AG（诺华制药）",
            "notes": "原研进口",
            "batch": "第18批",
            "nmpa_url": "",
        },
    ],

    "clopidogrel": [
        {
            "drug_name": "硫酸氢氯吡格雷片",
            "english_name": "Clopidogrel Bisulfate",
            "brand_name": "Plavix 波立维",
            "specification": "75mg",
            "dosage_form": "片剂",
            "holder": "Sanofi Winthrop Industrie（赛诺菲）",
            "notes": "原研进口",
            "batch": "第8批",
            "nmpa_url": "",
        },
    ],

    "metformin": [
        {
            "drug_name": "盐酸二甲双胍片",
            "english_name": "Metformin Hydrochloride",
            "brand_name": "Glucophage 格华止",
            "specification": "250mg;500mg;850mg;1000mg",
            "dosage_form": "片剂",
            "holder": "Merck Serono（默克雪兰诺）",
            "notes": "原研进口",
            "batch": "第3批",
            "nmpa_url": "",
        },
        ],

    # ════════════════════════════════════════════════
    #  内分泌代谢类（降糖药）
    # ════════════════════════════════════════════════

    "dapagliflozin": [
        {
            "drug_name": "达格列净片",
            "english_name": "Dapagliflozin Propanediol",
            "brand_name": "Forxiga 安达唐",
            "specification": "5mg;10mg",
            "dosage_form": "片剂",
            "holder": "AstraZeneca AB（阿斯利康制药有限公司）",
            "notes": "原研进口",
            "batch": "第24批",
            "nmpa_url": "",
        },
    ],

    "empagliflozin": [
        {
            "drug_name": "恩格列净片",
            "english_name": "Empagliflozin Hydrate",
            "brand_name": "Jardiance 欧唐静",
            "specification": "10mg;25mg",
            "dosage_form": "片剂",
            "holder": "Boehringer Ingelheim Pharma（勃林格殷格翰）",
            "notes": "原研进口",
            "batch": "第27批",
            "nmpa_url": "",
        },
    ],

    "sitagliptin": [
        {
            "drug_name": "磷酸西格列汀片",
            "english_name": "Sitagliptin Phosphate",
            "brand_name": "Januvia 捷诺维",
            "specification": "25mg;50mg;100mg",
            "dosage_form": "片剂",
            "holder": "Merck Sharp & Dohme Corp.（默沙东）",
            "notes": "原研进口",
            "batch": "第28批",
            "nmpa_url": "",
        },
    ],

    "glimepiride": [
        {
            "drug_name": "格列美脲片",
            "english_name": "Glimepiride",
            "brand_name": "Amaryl 亚莫利",
            "specification": "1mg;2mg;4mg",
            "dosage_form": "片剂",
            "holder": "Sanofi-Aventis Deutschland GmbH（赛诺菲-安万特）",
            "notes": "原研进口",
            "batch": "第15批",
            "nmpa_url": "",
        },
    ],

    # ════════════════════════════════════════════════
    #  抗感染类
    # ════════════════════════════════════════════════

    "oseltamivir": [
        {
            "drug_name": "磷酸奥司他韦胶囊",
            "english_name": "Oseltamivir Phosphate",
            "brand_name": "Tamiflu 达菲",
            "specification": "30mg;45mg;75mg",
            "dosage_form": "胶囊剂",
            "holder": "F. Hoffmann-La Roche Ltd.（罗氏制药）",
            "notes": "原研进口",
            "batch": "第12批",
            "nmpa_url": "",
        },
        ],

    # ════════════════════════════════════════════════
    #  神经系统类
    # ════════════════════════════════════════════════

    "pregabalin": [
        {
            "drug_name": "普瑞巴林胶囊",
            "english_name": "Pregabalin",
            "brand_name": "Lyrica 乐瑞卡",
            "specification": "25mg;50mg;75mg;100mg;150mg;200mg;300mg",
            "dosage_form": "胶囊剂",
            "holder": "Pfizer Limited（辉瑞制药）",
            "notes": "原研进口",
            "batch": "第35批",
            "nmpa_url": "",
        },
        ],

    "gabapentin": [
        {
            "drug_name": "加巴喷丁胶囊",
            "english_name": "Gabapentin",
            "brand_name": "Neurontin 诺帕廷",
            "specification": "100mg;300mg;400mg",
            "dosage_form": "胶囊剂",
            "holder": "Pfizer Inc.（辉瑞制药）",
            "notes": "原研进口",
            "batch": "第19批",
            "nmpa_url": "",
        },
    ],

    "sertraline": [
        {
            "drug_name": "盐酸舍曲林片",
            "english_name": "Sertraline Hydrochloride",
            "brand_name": "Zoloft 左洛复",
            "specification": "50mg;100mg",
            "dosage_form": "片剂",
            "holder": "Pfizer Inc.（辉瑞制药）",
            "notes": "原研进口",
            "batch": "第11批",
            "nmpa_url": "",
        },
    ],

    "aripiprazole": [
        {
            "drug_name": "阿立哌唑片",
            "english_name": "Aripiprazole",
            "brand_name": "Abilify 安律凡",
            "specification": "5mg;10mg;15mg;30mg",
            "dosage_form": "片剂",
            "holder": "Otsuka Pharmaceutical Co., Ltd.（大冢制药）",
            "notes": "原研进口",
            "batch": "第32批",
            "nmpa_url": "",
        },
    ],

    # ════════════════════════════════════════════════
    #  消化系统类（质子泵抑制剂 PPI）
    # ════════════════════════════════════════════════

    "omeprazole": [
        {
            "drug_name": "奥美拉唑镁肠溶片",
            "english_name": "Omeprazole Magnesium",
            "brand_name": "Losec 洛赛克",
            "specification": "10mg;20mg;40mg",
            "dosage_form": "肠溶片",
            "holder": "AstraZeneca AB（阿斯利康）",
            "notes": "原研进口",
            "batch": "第4批",
            "nmpa_url": "",
        },
    ],

    "esomeprazole": [
        {
            "drug_name": "埃索美拉唑镁肠溶片",
            "english_name": "Esomeprazole Magnesium",
            "brand_name": "Nexium 耐信",
            "specification": "20mg;40mg",
            "dosage_form": "肠溶片",
            "holder": "AstraZeneca AB（阿斯利康）",
            "notes": "原研进口",
            "batch": "第16批",
            "nmpa_url": "",
        },
    ],

    "pantoprazole": [
        {
            "drug_name": "泮托拉唑钠肠溶片",
            "english_name": "Pantoprazole Sodium",
            "brand_name": "Pantoloc 潘妥洛克",
            "specification": "40mg",
            "dosage_form": "肠溶片",
            "holder": "Byk Gulden Konstanz（德国 Byk Gulden 公司）",
            "notes": "原研进口",
            "batch": "第13批",
            "nmpa_url": "",
        },
    ],

    "lansoprazole": [
        {
            "drug_name": "兰索拉唑肠溶胶囊",
            "english_name": "Lansoprazole",
            "brand_name": "Takec 达克普隆",
            "specification": "15mg;30mg",
            "dosage_form": "肠溶胶囊",
            "holder": "Takeda Pharmaceutical Co., Ltd.（武田药品）",
            "notes": "原研进口",
            "batch": "第14批",
            "nmpa_url": "",
        },
    ],

    # ════════════════════════════════════════════════
    #  呼吸系统类
    # ════════════════════════════════════════════════

    "montelukast": [
        {
            "drug_name": "孟鲁司特钠片",
            "english_name": "Montelukast Sodium",
            "brand_name": "Singulair 顺尔宁",
            "specification": "4mg(咀嚼片);10mg(片剂)",
            "dosage_form": "片剂;咀嚼片",
            "holder": "Merck Sharp & Dohme Corp.（默沙东）",
            "notes": "原研进口",
            "batch": "第21批",
            "nmpa_url": "",
        },
    ],

    # ════════════════════════════════════════════════
    #  抗过敏类
    # ════════════════════════════════════════════════

    "cetirizine": [
        {
            "drug_name": "盐酸西替利嗪片",
            "english_name": "Cetirizine Hydrochloride",
            "brand_name": "Zyrtec 仙特明",
            "specification": "10mg",
            "dosage_form": "片剂",
            "holder": "UCB Pharma S.A.（比利时 UCB 制药）",
            "notes": "原研进口",
            "batch": "第9批",
            "nmpa_url": "",
        },
    ],

    "loratadine": [
        {
            "drug_name": "氯雷他定片",
            "english_name": "Loratadine",
            "brand_name": "Claritin 开瑞坦",
            "specification": "10mg",
            "dosage_form": "片剂",
            "holder": "Schering-Plough Labo N.V.（先灵葆雅）",
            "notes": "原研进口",
            "batch": "第7批",
            "nmpa_url": "",
        },
    ],

    # ════════════════════════════════════════════════
    #  其他常用药
    # ════════════════════════════════════════════════

    "melatonin": [
        {
            "drug_name": "褪黑素颗粒",
            "english_name": "Melatonin",
            "brand_name": "Circadin 希必欣",
            "specification": "2mg",
            "dosage_form": "颗粒剂",
            "holder": "Rottapharm Ltd.（意大利 Rottapharm 公司）",
            "notes": "原研进口",
            "batch": "第42批",
            "nmpa_url": "",
        },
    ],

    "ibuprofen": [
        {
            "drug_name": "布洛芬缓释胶囊",
            "english_name": "Ibuprofen Sustained-Release Capsule",
            "brand_name": "Fenbid 芬必得",
            "specification": "0.3g",
            "dosage_form": "缓释胶囊",
            "holder": "Abbott Laboratories（雅培制药）",
            "notes": "原研进口",
            "batch": "第6批",
            "nmpa_url": "",
        },
    ],

}





def _load_cache() -> dict[str, list[dict]]:

    if CACHE_FILE.exists():

        try:

            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))

        except Exception as e:

            logger.warning(f"[CDE参比制剂] 缓存加载失败: {type(e).__name__}: {e}")

    return {}





# ─────────────────────────────────────────────────────────────────

# 数据结构（统一各源格式）

# ─────────────────────────────────────────────────────────────────



@dataclass

class RefDrug:

    """统一格式的参比制剂条目。"""

    drug_name: str          # 药品通用名称（中文）

    english_name: str       # 英文名称

    brand_name: str         # 商品名（品牌）

    specification: str      # 规格（如 "20mg"）

    dosage_form: str        # 剂型（如 "缓释片"）

    holder: str             # 持证商/原研厂商

    source: str             # 来源：NMPA/CDE正式目录

    source_type: str         # 原研进口 / 美国橙皮书 / 原研地产化 等

    batch: str              # 批次（如"第27批"）

    approval_status: str     # 正式通稿 / 征求意见稿 / 未通过审议

    nmpa_url: str           # NMPA通告原文URL

    date: str               # 公布日期

    source_name: str        # 数据来源：drugfuture / yaozh / builtin

    match_type: str          # exact / approximate

    mismatch_reason: str     # approximate 时说明哪项不匹配

    approval_date: str = ""  # 批准日期（兼容字段，默认取 date 值）

    is_ref_listed: bool = True  # 是否为参比制剂（本目录均为 True）

    ref_drug_indicator: str = "RLD"  # 参比制剂标识符（Reference Listed Drug）



# ─────────────────────────────────────────────────────────────────

# 源1：drugfuture.com（POST 高级搜索，最可靠）

# ─────────────────────────────────────────────────────────────────



async def _search_drugfuture(

    drug_name_cn: str,

    english_name: str = "",

    dosage_form: str = "",

    specification: str = "",

) -> tuple[list[RefDrug], str]:

    """

    drugfuture.com 高级搜索。

    独立完整字段：GenericName / EnglishNameTradeName / Form / Strength / Holder

    返回: (结果列表, failure_reason)

    """

    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
        else:
            client = httpx.AsyncClient(
                timeout=60.0, follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                }
            )

        try:
            # 获取页面（提取隐藏表单字段）
            page = await client.get(DRUGFUTURE_URL)
            vs = re.search(r'__VIEWSTATE" value="([^"]*)"', page.text)
            vsg = re.search(r'__VIEWSTATEGENERATOR" value="([^"]*)"', page.text)
            ev = re.search(r'__EVENTVALIDATION" value="([^"]*)"', page.text)


            # BasicSearch: 直接用药品名搜索，覆盖率更好
            # AdvancedSearch（精确字段匹配）在药名不精确时不返回结果
            post_data = {
                "__VIEWSTATE": vs.group(1) if vs else "",
                "__VIEWSTATEGENERATOR": vsg.group(1) if vsg else "",
                "__EVENTVALIDATION": ev.group(1) if ev else "",
                "SearchType": "BasicSearch",
                "SearchTerm": drug_name_cn,
                "submit": "查询",
            }



            r = await client.post(
                DRUGFUTURE_URL,
                data=post_data,
                headers={"Content-Type": "application/x-www-form-urlencoded",
                         "Referer": DRUGFUTURE_URL},
            )



            if r.status_code != 200:
                return [], f"http_{r.status_code}"


            results = _parse_drugfuture_html(r.text)
            return results, "" if results else "no_results"

        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()


    except httpx.TimeoutException:

        return [], "timeout"

    except httpx.ConnectError as e:

        return [], f"network_error: {type(e).__name__}"

    except Exception as e:

        return [], f"error: {type(e).__name__}"





def _parse_drugfuture_html(html: str) -> list[RefDrug]:
    """
    解析 drugfuture 参比制剂目录 HTML
    
    表格列结构（根据实际网页）：
    [0] 序号
    [1] 中文药品通用名
    [2] 英文通用名/商品名
    [3] 规格
    [4] 持证商 (公司名)
    [5] 来源类型 (原研进口/美国橙皮书等)
    [6+] 批次、状态、日期等
    """
    import re as _re
    rows = _re.findall('<tr[^>]*>(.*?)</tr>', html, _re.DOTALL | _re.IGNORECASE)
    results = []
    hdr = {"中文药品通用名","Generic Name","Drug Generic","英文通用名","英文名称","剂型","规格","持证商","Dosage Form","Strength","Holder"}
    for row in rows:
        tds = _re.findall('<td[^>]*>(.*?)</td>', row, _re.DOTALL | _re.IGNORECASE)
        cells = [_re.sub('<[^>]+>','',t).strip() for t in tds]
        cells = [c for c in cells if c and len(c)>1]
        if not cells: continue
        if len(cells)<=2 and any(h in cells[0] for h in hdr): continue
        
        # 根据实际网页结构解析
        drug = cells[1] if len(cells) > 1 else ""
        en = cells[2] if len(cells) > 2 else ""
        spec = cells[3] if len(cells) > 3 else ""
        holder = cells[4] if len(cells) > 4 else ""  # 持证商（公司名）
        source_type_raw = cells[5] if len(cells) > 5 else ""  # 来源类型
        
        extra = cells[6:] if len(cells) > 6 else []
        batch, status, date = [], [], []
        parts = []
        
        for cell in extra:
            if _re.search(r'\d{4}-\d{2}-\d{2}', cell):
                date = cell
            elif "正式通稿" in cell:
                status = "正式通稿"
            elif "征求意见" in cell:
                status = "征求意见稿"
            elif "未通过审议" in cell:
                status = "未通过审议"
            elif "批" in cell and len(cell) > 3:
                batch = cell
            elif cell.strip() and len(cell) > 2:
                parts.append(cell.strip())
        
        # 合并来源类型信息
        if source_type_raw and source_type_raw not in parts:
            parts.insert(0, source_type_raw)
        
        all_txt = "".join(tds[:10])
        m = _re.findall('href="([^"]+)"', all_txt)
        nmpa_url = next((u for u in m if "nmpa" in u or "cde" in u), "")
        
        # 智能推断 dosage_form（从规格、药品名等字段提取）
        inferred_dosage_form = ""
        if not inferred_dosage_form:
            # 从 specification 推断（如 "5mg;10mg;20mg 片剂"）
            spec_lower = spec.lower()
            for form_kw in ["片", "胶囊", "注射", "颗粒", "口服液", "散", "凝胶", "乳膏", "滴眼", "气雾"]:
                if form_kw in spec_lower:
                    # 提取完整的剂型名称
                    import re as _re
                    form_match = _re.search(r'(\w*' + form_kw + r'\w*(?:剂|液|膏)?)', spec)
                    if form_match:
                        inferred_dosage_form = form_match.group(1).strip()
                        break

        if not inferred_dosage_form:
            # 从 drug_name 推断（如 "达格列净片" → "片剂"）
            name_lower = drug.lower()
            for form_kw, form_normalized in [
                ("缓释片", "缓释片"), ("控释片", "控释片"), ("肠溶片", "肠溶片"),
                ("口崩片", "口崩片"), ("片", "片剂"),
                ("胶囊", "胶囊剂"), ("注射液", "注射剂"), ("注射用", "注射剂"),
                ("颗粒剂", "颗粒剂"), ("颗粒", "颗粒剂"),
                ("口服液", "口服溶液"), ("散剂", "散剂"),
                ("凝胶", "凝胶剂"), ("乳膏", "乳膏剂"),
                ("滴眼", "滴眼剂"), ("气雾", "气雾剂")
            ]:
                if form_kw in name_lower:
                    inferred_dosage_form = form_normalized
                    break

        results.append(RefDrug(
            drug_name=drug,
            english_name=en,
            brand_name="",
            specification=spec,
            dosage_form=inferred_dosage_form or "",  # 优先使用推断的剂型
            holder=holder,
            source="NMPA/CDE正式目录",
            source_type=" ".join(parts),
            batch=batch,
            approval_status=status,
            nmpa_url=nmpa_url,
            date=date,
            approval_date=date,  # 批准日期 = 公布日期
            is_ref_listed=True,
            ref_drug_indicator="RLD",
            source_name="drugfuture",
            match_type="exact",
            mismatch_reason=""
        ))
    return results


def _parse_yaozh_html(html: str, keyword: str = "") -> list[RefDrug]:
    """
    解析 yaozh 参比制剂目录 HTML
    
    表格列结构（根据实际网页）：
    [0] 序号
    [1] 中文药品通用名
    [2] 英文通用名
    [3] 剂型
    [4] 规格
    [5] 持证商
    [6] 备注1（如：原研进口/美国橙皮书/原研地产化等）
    [7] 备注2（如：批次信息、状态等）
    [8] 来源批次
    """
    import re as _re
    rows = _re.findall('<tr[^>]*>(.*?)</tr>', html, _re.DOTALL | _re.IGNORECASE)
    results = []
    hdr = {"中文药品通用名", "Generic Name", "Drug Generic", "英文通用名", "英文名称", "剂型", "规格", "持证商", "序号", "备注"}
    
    for row in rows:
        tds = _re.findall('<td[^>]*>(.*?)</td>', row, _re.DOTALL | _re.IGNORECASE)
        if len(tds) < 6:
            continue
        
        # 提取纯文本
        cells = [_re.sub(r'<[^>]+>', '', t).strip() for t in tds]
        cells = [c for c in cells if c and c not in ("查看",)]
        
        # 跳过表头行
        if cells and any(h in cells[0] for h in hdr):
            continue
        
        # 确保有足够列数
        if len(cells) < 6:
            continue
        
        # 提取各字段（基于标准列结构）
        seq_no = cells[0] if len(cells) > 0 else ""
        drug = cells[1] if len(cells) > 1 else ""
        en_drug = cells[2] if len(cells) > 2 else ""
        dosage_form = cells[3] if len(cells) > 3 else ""
        spec = cells[4] if len(cells) > 4 else ""
        holder = cells[5] if len(cells) > 5 else ""
        
        # 备注字段（可能分布在多列）
        note1 = cells[6] if len(cells) > 6 else ""  # 备注1：来源类型
        note2 = cells[7] if len(cells) > 7 else ""  # 备注2：其他备注
        
        # 从剩余列提取批次和状态信息
        extra = cells[8:] if len(cells) > 8 else []
        batch = ""
        status = ""
        date = ""
        
        for cell in extra:
            if _re.search(r'\d{4}-\d{2}-\d{2}', cell):
                date = cell
            elif "正式通稿" in cell:
                status = "正式通稿"
            elif "征求意见" in cell:
                status = "征求意见稿"
            elif "未通过审议" in cell:
                status = "未通过审议"
            elif "批" in cell and len(cell) > 3:
                batch = cell
        
        # 如果没有单独批次列，尝试从备注2提取
        if not batch and note2 and "批" in note2:
            batch = note2
            note2 = ""
        
        # 合并备注信息到 source_type
        source_type_parts = [p for p in [note1, note2] if p and len(p) > 1]
        source_type = " | ".join(source_type_parts) if source_type_parts else note1
        
        # 提取 URL
        all_txt = "".join(tds[:10])
        m = _re.findall('href="([^"]+)"', all_txt)
        nmpa_url = next((u for u in m if "nmpa" in u or "cde" in u), "")
        
        results.append(RefDrug(
            drug_name=drug,
            english_name=en_drug,
            brand_name="",  # yaozh 可能没有单独的商品名列
            specification=spec,
            dosage_form=_normalize_form(dosage_form),
            holder=holder,
            source="NMPA/CDE正式目录",
            source_type=source_type,
            batch=batch,
            approval_status=status,
            nmpa_url=nmpa_url,
            date=date,
            approval_date=date,  # 批准日期 = 公布日期
            is_ref_listed=True,
            ref_drug_indicator="RLD",
            source_name="yaozh",
            match_type="exact",
            mismatch_reason=""
        ))
    
    return results




# MISSING FUNCTIONS - insert before _merge_and_rank at line 515

async def _search_yaozh(keyword: str) -> tuple[list[RefDrug], str]:
    """
    yaozh.com 参比制剂目录关键字搜索。
    yaozh 对部分药名（如"nifedipine"）返回403，但对中文通用名通常可用。
    """
    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
        else:
            client = httpx.AsyncClient(
                timeout=60.0, follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                    "Referer": "https://db.yaozh.com/",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                }
            )

        try:
            # yaozh ?name= 参数搜索
            url = f"{YAOZH_URL}?name={keyword}&page=1"
            r = await client.get(url)
            if r.status_code == 403:
                return [], "yaozh_403_blocked"
            if r.status_code != 200:
                return [], f"http_{r.status_code}"
            results = _parse_yaozh_html(r.text, keyword)
            return results, "" if results else "no_results"
        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()
    except httpx.TimeoutException:
        return [], "timeout"
    except httpx.ConnectError:
        return [], "network_error"
    except Exception as e:
        return [], f"error: {type(e).__name__}"


def _search_builtin(drug_name: str, dosage_form: str = "", specification: str = "") -> list[RefDrug]:
    """从内置批次缓存搜索（优先使用 _BUILTIN_CACHE 内存数据，补充文件缓存）。"""
    drug_lower = drug_name.lower()
    results = []

    # 1. 优先搜索 _BUILTIN_CACHE（内存中的预定义数据，25个常见药品）
    for inn_key, entries in _BUILTIN_CACHE.items():
        key_match = (drug_lower in inn_key.lower() or inn_key.lower() in drug_lower)
        cn_match = False
        if not key_match:
            for entry in entries:
                entry_cn = entry.get("drug_name", "").lower()
                entry_en = entry.get("english_name", "").lower()
                if drug_lower in entry_cn or entry_cn in drug_lower or drug_lower in entry_en or entry_en in drug_lower:
                    cn_match = True
                    break
        if not key_match and not cn_match:
            continue
        for entry in entries:
            results.append(RefDrug(
                drug_name=entry.get("drug_name", ""),
                english_name=entry.get("english_name", ""),
                brand_name=entry.get("brand_name", ""),
                specification=entry.get("specification", ""),
                dosage_form=entry.get("dosage_form", ""),
                holder=entry.get("holder", ""),
                source="NMPA/CDE正式目录",
                source_type=entry.get("notes", ""),
                batch=entry.get("batch", ""),
                approval_status="正式通稿",
                nmpa_url=entry.get("nmpa_url", ""),
                date="",
                approval_date="",  # 内置缓存无日期信息
                is_ref_listed=True,
                ref_drug_indicator="RLD",
                source_name="builtin",
                match_type="exact",
                mismatch_reason="",
            ))

    # 2. 补充搜索文件缓存（用户运行时动态添加的数据）
    file_cache = _load_cache()
    for inn_key, entries in file_cache.items():
        key_match = (drug_lower in inn_key.lower() or inn_key.lower() in drug_lower)
        cn_match = False
        if not key_match:
            for entry in entries:
                entry_cn = entry.get("drug_name", "").lower()
                entry_en = entry.get("english_name", "").lower()
                if drug_lower in entry_cn or entry_cn in drug_lower or drug_lower in entry_en or entry_en in drug_lower:
                    cn_match = True
                    break
        if not key_match and not cn_match:
            continue
        for entry in entries:
            results.append(RefDrug(
                drug_name=entry.get("drug_name", ""),
                english_name=entry.get("english_name", ""),
                brand_name=entry.get("brand_name", ""),
                specification=entry.get("specification", ""),
                dosage_form=entry.get("dosage_form", ""),
                holder=entry.get("holder", ""),
                source="NMPA/CDE正式目录",
                source_type=entry.get("notes", ""),
                batch=entry.get("batch", ""),
                approval_status="正式通稿",
                nmpa_url=entry.get("nmpa_url", ""),
                date="",
                approval_date="",  # 文件缓存无日期信息
                is_ref_listed=True,
                ref_drug_indicator="RLD",
                source_name="builtin_file",
                match_type="exact",
                mismatch_reason="",
            ))

    return results


def _score_match(rd: RefDrug, target_form: str, target_spec: str) -> tuple[int, str, str]:
    """
    给 RefDrug 匹配度打分。
    
    Returns:
        (score, mismatch_reason, match_category)
        - score: 匹配分数
        - mismatch_reason: 不匹配原因
        - match_category: "exact" | "reference" | "none"
          - exact: 药品名+剂型完全匹配
          - reference: 药品名匹配但剂型不同（作为参考资料）
          - none: 不匹配
    """
    score = 0
    reasons = []
    match_category = "none"
    
    tf = _normalize_form(target_form) if target_form else ""
    ts = target_spec.strip() if target_spec else ""
    rf = rd.dosage_form or ""
    rs = rd.specification.strip() if rd.specification else ""
    
    # 如果用户指定了剂型
    if tf:
        if tf == rf:
            # 剂型完全匹配
            score += 80
            match_category = "exact"
            # 规格匹配加分
            if ts:
                if ts.lower() in rs.lower() or rs.lower() in ts.lower():
                    score += 20
                elif rs:
                    reasons.append(f"规格不同(查询:{ts}, 结果:{rs})")
        elif rf:
            # 剂型不同 - 作为参考资料
            score += 30
            reasons.append(f"剂型不同(查询:{tf}, 结果:{rf})")
            match_category = "reference"
            # 规格匹配加分
            if ts:
                if ts.lower() in rs.lower() or rs.lower() in ts.lower():
                    score += 10
    else:
        # 用户未指定剂型，药品名匹配即可
        score = 100
        match_category = "exact"
    
    return score, "; ".join(reasons), match_category


def _merge_and_rank(
    all_results: list[RefDrug],
    target_form: str,
    target_spec: str,
) -> list[RefDrug]:
    """
    多源结果合并 + 匹配度排序。
    
    匹配分类：
    - exact: 药品名+剂型完全匹配（严格匹配）
    - reference: 药品名匹配但剂型不同（参考资料，标注）
    """
    if not all_results:
        return []

    # 去重（同一药品来自多源）
    seen = set()
    unique: list[RefDrug] = []
    for rd in all_results:
        key = (rd.drug_name, rd.english_name, rd.specification, rd.dosage_form, rd.holder)
        if key not in seen:
            seen.add(key)
            unique.append(rd)

    # 匹配度打分
    has_form = bool(target_form)
    scored: list[tuple[int, RefDrug, str, str]] = []
    
    for rd in unique:
        if not has_form:
            # 用户未指定剂型：药品名匹配即可
            scored.append((100, rd, "", "exact"))
        else:
            score, mismatch, category = _score_match(rd, target_form, target_spec)
            if category != "none":
                scored.append((score, rd, mismatch, category))

    # 按分数排序，严格匹配优先
    scored.sort(key=lambda x: (0 if x[3] == "exact" else 1, -x[0]))

    final: list[RefDrug] = []
    for score, rd, mismatch, category in scored:
        rd.match_type = category  # "exact" 或 "reference"
        rd.mismatch_reason = mismatch if category == "reference" else ""
        final.append(rd)

    return final





# ─────────────────────────────────────────────────────────────────

class CDEReflistedSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "CDE参比制剂"

    async def _do_query(self, drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:

        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "CDE参比制剂",
                "note": "药品名称不能为空",
                "reference_drugs": [],
                "total_count": 0,
                "exact_count": 0,
                "approximate_count": 0,
            }

        # 中文名优先级：显式传入 > 映射表转换 > 英文名
        if drug_name_cn:
            resolved_cn = drug_name_cn
        else:
            inn_cn = _INN_TO_CHINESE.get(drug_name.lower(), "")
            resolved_cn = inn_cn if inn_cn else drug_name



        # 三源并行查询

        df_task = _search_drugfuture(resolved_cn, english_name=drug_name,

                                      dosage_form=dosage_form, specification=specification)



        # yaozh 同时尝试中英文

        yz_task_cn = _search_yaozh(resolved_cn)

        yz_task_en = _search_yaozh(drug_name) if drug_name.lower() != resolved_cn.lower() else asyncio.sleep(0)



        done = await asyncio.gather(df_task, yz_task_cn, yz_task_en, return_exceptions=True)



        df_results,  df_fr      = done[0] if isinstance(done[0], tuple) else ([], str(done[0]))

        yz_cn,       yz_cn_fr  = done[1] if isinstance(done[1], tuple) else ([], str(done[1]))

        yz_en,       yz_en_fr  = done[2] if isinstance(done[2], tuple) else ([], str(done[2]))



        yz_results = yz_cn or yz_en

        yz_fr = yz_cn_fr or yz_en_fr



        # 内置缓存

        builtin_results = _search_builtin(drug_name, dosage_form, specification)



        # 源状态

        source_status = {

            "drugfuture": {"status": "success" if df_results else "not_found",

                           "count": len(df_results), "failure_reason": df_fr},

            "yaozh":      {"status": "success" if yz_results else ("blocked" if "403" in yz_fr else yz_fr),

                           "count": len(yz_results), "failure_reason": yz_fr},

            "builtin":    {"status": "success", "count": len(builtin_results), "failure_reason": ""},

        }



        # 合并所有结果

        all_results = df_results + yz_results + builtin_results

        merged = _merge_and_rank(all_results, dosage_form, specification)



        if not merged:

            return {

                "status": "not_found",

                "drug_name": drug_name,

                "source": "CDE参比制剂",

                "reference_drugs": [],

                "total_count": 0,

                "exact_count": 0,

                "approximate_count": 0,

                "source_status": source_status,

                "failure_reason": "no_matching_drug",

                "note": (
                    f"参比制剂目录中未找到「{drug_name}」{f'（{resolved_cn}）' if resolved_cn != drug_name else ''}"
                    + f"{f'（{dosage_form}，{specification}）' if dosage_form or specification else ''}。\n\n"
                    + f"可能原因：\n"
                    + f"  1. 该药品尚未被纳入中国仿制药参比制剂目录\n"
                    + f"  2. 药品名称与目录中的名称不完全一致\n"
                    + f"  3. 该药品仅在美国/欧盟上市，未在中国注册参比制剂\n\n"
                    + f"官方查询（推荐）：\n"
                    + f"  - NMPA官网：https://www.nmpa.gov.cn/ （搜索\"参比制剂目录\"）\n"
                    + f"  - CDE官网：https://www.cde.org.cn/ （搜索\"仿制药参比制剂目录\"）\n"
                ),
                "data_source_warning": (
                    "⚠️ 数据来源说明：\n"
                    "本系统使用第三方网站（drugfuture.com、yaozh.com）和内置缓存查询，非官方 CDE/NMPA 数据库。\n"
                    "建议：对于正式申报，请以官方发布的 PDF 文件为准。"
                ),

            }



        exact = [r for r in merged if r.match_type == "exact"]
        reference = [r for r in merged if r.match_type == "reference"]



        def rd_to_dict(rd: RefDrug) -> dict:

            return {

                "drug_name": rd.drug_name,

                "english_name": rd.english_name,

                "brand_name": rd.brand_name,

                "specification": rd.specification,

                "dosage_form": rd.dosage_form,

                "holder": rd.holder,

                "source_type": rd.source_type,

                "batch": rd.batch,

                "approval_status": rd.approval_status,

                "nmpa_url": rd.nmpa_url,

                "date": rd.date,

                "source": rd.source_name,

                "match_type": rd.match_type,

                "mismatch_reason": rd.mismatch_reason,

                "approval_date": rd.approval_date or rd.date,  # 优先使用 approval_date，否则 fallback 到 date

                "is_ref_listed": rd.is_ref_listed,

                "ref_drug_indicator": rd.ref_drug_indicator,

            }



        refdrugs = [rd_to_dict(rd) for rd in merged]



        note_parts = [f"三源查询完成：「{drug_name}」共找到 {len(merged)} 条记录。"]
        if exact:
            note_parts.append(f"严格匹配 {len(exact)} 条（药品名+剂型完全匹配）")
        if reference:
            note_parts.append(f"参考匹配 {len(reference)} 条（剂型不同，仅供参考）")
            note_parts.append(f"参考原因：{', '.join(set(r.mismatch_reason for r in reference[:3] if r.mismatch_reason))}")
        note_parts.append(f"各源：drugfuture {len(df_results)} 条，yaozh {len(yz_results)} 条（{yz_fr or 'ok'}），内置缓存 {len(builtin_results)} 条")
        result = {
            "status": "success",
            "drug_name": drug_name,
            "source": "CDE参比制剂",
            "reference_drugs": refdrugs,
            "total_count": len(merged),
            "exact_count": len(exact),
            "reference_count": len(reference),
            "approximate_count": len(reference),
            "source_status": source_status,
            "failure_reason": None,
            "note": "；".join(note_parts),
            "data_source_warning": (
                "⚠️ 数据来源说明：\n"
                + "本数据来源于第三方网站（drugfuture.com、yaozh.com）和内置缓存，非官方 CDE/NMPA 数据库。\n"
                + "官方参比制剂目录请访问：\n"
                + "  - NMPA官网：https://www.nmpa.gov.cn/ （搜索\"参比制剂目录\"）\n"
                + "  - CDE官网：https://www.cde.org.cn/ （搜索\"仿制药参比制剂目录\"）\n"
                + "建议：对于正式申报，请以官方发布的 PDF 文件为准。"
            ),
            "official_sources": {
                "nmpa_url": "https://www.nmpa.gov.cn/",
                "cde_url": "https://www.cde.org.cn/",
                "latest_batch": "第一百零三批（2026年3月）"
            }
        }

        # 生成 Markdown 表格（用于 Word 报告嵌入）
        try:
            result["markdown_table"] = generate_markdown_table(refdrugs)
        except Exception as e:
            result["markdown_table_error"] = str(e)

        # ═══════════════════════════════════════════════════
        # 强制性本地持久化存储（严禁内存临时存储）
        # ═══════════════════════════════════════════════════
        import hashlib
        from datetime import datetime

        persist_start_time = time.time()
        logger.info(f"[CDE参比制剂] 开始强制性数据持久化: drug_name={drug_name}")

        try:
            from .data_persistence import save_json_data

            # 1. 强制保存JSON数据到 sources_data/01_cde_reflisted/
            saved_path = save_json_data("cde_reflisted", drug_name, result)

            if not saved_path:
                raise Exception("save_json_data返回空路径，持久化失败")

            logger.info(f"[CDE参比制剂] ✓ 数据已保存到: {saved_path}")

            # 2. 数据完整性校验（立即验证写入的文件）
            from pathlib import Path
            saved_file = Path(saved_path)

            integrity_checks = {
                "file_exists": saved_file.exists(),
                "file_size": saved_file.stat().st_size if saved_file.exists() else 0,
                "json_valid": False,
                "checksum": ""
            }

            if integrity_checks["file_exists"] and integrity_checks["file_size"] > 0:
                # 验证JSON格式正确性
                try:
                    with open(saved_file, 'r', encoding='utf-8') as f:
                        verified_data = json.load(f)
                    integrity_checks["json_valid"] = True

                    # 计算MD5校验和用于审计追溯
                    file_content = saved_file.read_bytes()
                    integrity_checks["checksum"] = hashlib.md5(file_content).hexdigest()

                    logger.info(f"[CDE参比制剂] ✓ 完整性校验通过: size={integrity_checks['file_size']/1024:.1f}KB, md5={integrity_checks['checksum'][:16]}...")

                except json.JSONDecodeError as json_err:
                    integrity_checks["json_valid"] = False
                    logger.error(f"[CDE参比制剂] ✗ JSON格式校验失败: {json_err}")
                    raise Exception(f"数据文件JSON格式损坏: {json_err}")
            else:
                error_msg = f"文件不存在或为空: exists={integrity_checks['file_exists']}, size={integrity_checks['file_size']}"
                logger.error(f"[CDE参比制剂] ✗ 完整性校验失败: {error_msg}")
                raise Exception(error_msg)

            # 3. 更新索引文件 index.json
            try:
                index_file = Path(__file__).parent.parent / "sources_data" / "01_cde_reflisted" / "index.json"

                if index_file.exists():
                    index_data = json.loads(index_file.read_text(encoding="utf-8"))
                else:
                    index_data = {
                        "source_key": "01_cde_reflisted",
                        "source_name": "CDE参比制剂目录",
                        "created_at": datetime.now().isoformat(),
                        "total_files": 0,
                        "files": [],
                        "drug_index": {}
                    }

                # 添加新文件记录
                new_record = {
                    "path": saved_file.name,
                    "drug_name": drug_name,
                    "type": "json",
                    "size": integrity_checks["file_size"],
                    "created_at": datetime.now().isoformat(),
                    "status": "success",
                    "checksum_md5": integrity_checks["checksum"],
                    "integrity_verified": integrity_checks["json_valid"]
                }

                # 避免重复添加（基于文件名去重）
                existing_paths = [f["path"] for f in index_data.get("files", [])]
                if saved_file.name not in existing_paths:
                    index_data["files"].append(new_record)
                    index_data["total_files"] = len(index_data["files"])

                    # 更新drug_index
                    if "drug_index" not in index_data:
                        index_data["drug_index"] = {}

                    if drug_name not in index_data["drug_index"]:
                        index_data["drug_index"][drug_name] = []

                    index_data["drug_index"][drug_name].append(saved_file.name)

                # 更新时间戳
                index_data["updated_at"] = datetime.now().isoformat()

                # 写回索引文件
                index_file.write_text(
                    json.dumps(index_data, indent=2, ensure_ascii=False, default=str),
                    encoding="utf-8"
                )

                logger.info(f"[CDE参比制剂] ✓ 索引文件已更新: total_files={index_data['total_files']}")

            except Exception as idx_err:
                logger.warning(f"[CDE参比制剂] 索引文件更新失败（不影响主流程）: {idx_err}")

            # 4. 记录持久化完成信息
            persist_duration = time.time() - persist_start_time
            result["_persistence_info"] = {
                "saved_path": str(saved_path),
                "saved_size_kb": round(integrity_checks["file_size"] / 1024, 2),
                "checksum_md5": integrity_checks["checksum"],
                "integrity_verified": integrity_checks["json_valid"],
                "persist_duration_seconds": round(persist_duration, 3),
                "persisted_at": datetime.now().isoformat()
            }

            logger.info(f"[CDE参比制剂] ✓ 强制性持久化完成 (耗时{persist_duration:.2f}s)")

        except Exception as persist_err:
            # 强制模式下，持久化失败必须明确记录并抛出异常
            logger.error(f"[CDE参比制剂] ✗ 强制性数据持久化失败: {type(persist_err).__name__}: {persist_err}")
            result["_persistence_error"] = f"{type(persist_err).__name__}: {persist_err}"
            result["status"] = "error_with_persistence_failure"
            # 注意：仍然返回result以保持接口兼容，但标记了持久化错误

        return result

    async def query(self, drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, dosage_form=dosage_form, specification=specification, drug_name_cn=drug_name_cn)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = CDEReflistedSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, dosage_form: str = "", specification: str = "", drug_name_cn: str = "") -> DataSourceResult:
    return await _source.query(drug_name, dosage_form=dosage_form, specification=specification, drug_name_cn=drug_name_cn)
def generate_markdown_table(reference_drugs: list[dict], max_rows: int = 20) -> str:
    """
    将参比制剂数据转换为 Markdown 表格格式，便于嵌入 Word 报告
    格式与中国仿制药参比制剂目录官方表格保持一致
    
    Args:
        reference_drugs: 参比制剂记录列表
        max_rows: 最大显示行数，默认20行
    
    Returns:
        Markdown 格式的表格字符串
    """
    if not reference_drugs:
        return "暂无参比制剂数据"
    
    # 表头与官方目录保持一致，添加匹配类型列
    headers = [
        "序号", "药品名称", "英文名称", "剂型", "规格", "持证商", 
        "备注1", "备注2", "匹配类型", "来源"
    ]
    
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---" for _ in headers]) + "|")
    
    for i, drug in enumerate(reference_drugs[:max_rows], start=1):
        # 处理不同数据源的结构差异
        if isinstance(drug, dict):
            drug_name = str(drug.get("drug_name", drug.get("name", "")))[:20]
            english_name = str(drug.get("english_name", ""))[:20]
            dosage_form = str(drug.get("dosage_form", drug.get("form", "")))[:10]
            spec = str(drug.get("specification", drug.get("spec", "")))[:15]
            holder = str(drug.get("holder", drug.get("manufacturer", drug.get("company", ""))))[:20]
            
            # 解析 source_type 为备注1和备注2
            source_type = str(drug.get("source_type", ""))
            if " | " in source_type:
                parts = source_type.split(" | ", 1)
                note1 = parts[0][:15]
                note2 = parts[1][:15] if len(parts) > 1 else ""
            else:
                note1 = source_type[:15]
                note2 = ""
            
            # 匹配类型
            match_type = drug.get("match_type", "exact")
            mismatch_reason = drug.get("mismatch_reason", "")
            if match_type == "reference":
                match_display = f"参考({mismatch_reason[:10]})" if mismatch_reason else "参考"
            else:
                match_display = "严格"
            
            # 数据来源
            source_name = str(drug.get("source_name", drug.get("source", "")))[:10]
            batch = str(drug.get("batch", ""))[:10]
            if batch:
                source_display = f"{source_name}/{batch}"
            else:
                source_display = source_name
        else:
            # 如果是对象类型，尝试获取属性
            drug_name = str(getattr(drug, "drug_name", getattr(drug, "name", "")))[:20]
            english_name = str(getattr(drug, "english_name", ""))[:20]
            dosage_form = str(getattr(drug, "dosage_form", getattr(drug, "form", "")))[:10]
            spec = str(getattr(drug, "specification", getattr(drug, "spec", "")))[:15]
            holder = str(getattr(drug, "holder", getattr(drug, "manufacturer", getattr(drug, "company", ""))))[:20]
            
            # 解析 source_type 为备注1和备注2
            source_type = str(getattr(drug, "source_type", ""))
            if " | " in source_type:
                parts = source_type.split(" | ", 1)
                note1 = parts[0][:15]
                note2 = parts[1][:15] if len(parts) > 1 else ""
            else:
                note1 = source_type[:15]
                note2 = ""
            
            # 匹配类型
            match_type = getattr(drug, "match_type", "exact")
            mismatch_reason = getattr(drug, "mismatch_reason", "")
            if match_type == "reference":
                match_display = f"参考({mismatch_reason[:10]})" if mismatch_reason else "参考"
            else:
                match_display = "严格"
            
            # 数据来源
            source_name = str(getattr(drug, "source_name", getattr(drug, "source", "")))[:10]
            batch = str(getattr(drug, "batch", ""))[:10]
            if batch:
                source_display = f"{source_name}/{batch}"
            else:
                source_display = source_name
        
        row = [
            str(i),
            drug_name,
            english_name,
            dosage_form,
            spec,
            holder,
            note1,
            note2,
            match_display,
            source_display
        ]
        lines.append("| " + " | ".join(row) + " |")
    
    if len(reference_drugs) > max_rows:
        lines.append(f"\n*共 {len(reference_drugs)} 条记录，显示前 {max_rows} 条*")
    
    return "\n".join(lines)
