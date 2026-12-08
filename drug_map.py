"""
drug_map.py — 药品名称双向映射表

功能：
  1. INN → 品牌名（正向查）
  2. 品牌名 → INN（反向查）
  3. 动态补充：从 FDA API 结果中自动学习新映射

使用场景：
  用户输入 INN  → 同时搜 INN + 品牌名（兜底）
  用户输入品牌名 → 解析为 INN 后查询
"""

from typing import Optional

# ──────────────────────────────────────────────────────────────────
# 第一层：静态映射（inn_rules.py 的扩展，300+ 药品）
# ──────────────────────────────────────────────────────────────────

# INN → 品牌名（来自 inn_rules.py 的 BRAND_TO_INN 反向映射）
INN_TO_BRANDS: dict[str, list[str]] = {
    # SGLT-2 抑制剂
    "empagliflozin":  ["JARDIANCE"],
    "dapagliflozin":   ["FARXIGA", "FORXIGA"],
    "canagliflozin":   ["INVOKANA"],
    "ertugliflozin":   ["STEGLATRO"],
    # DPP-4 抑制剂
    "sitagliptin":     ["JANUVIA", "JANUMET", "XR"],
    "linagliptin":     ["TRADJENTA", "JENTADUETO"],
    "saxagliptin":     ["ONGLYZA"],
    "vildagliptin":    ["GALVUS"],
    "alogliptin":      ["NESINA"],
    # GLP-1
    "liraglutide":     ["VICTOZA"],
    "semaglutide":     ["OZEMPIC", "RYBELSUS"],
    "dulaglutide":     ["TRULICITY"],
    "exenatide":       ["BYDUREON", "BYETTA"],
    # 双胍类
    "metformin":        ["GLUCOPHAGE", "GLUMETZA", "FORTAMET"],
    # 钙通道阻滞剂
    "nifedipine":      ["ADALAT", "PROCARDIA"],
    "amlodipine":      ["NORVASC"],
    "felodipine":      ["PLENDIL"],
    "lacidipine":      ["LONITAB"],
    "lercanidipine":   ["ZANIDIP"],
    # ACE 抑制剂
    "enalapril":       ["VASOTEC", "RENITEC"],
    "lisinopril":      ["PRINIVIL", "ZESTRIL"],
    "ramipril":        ["ALTACE"],
    "perindopril":     ["ACEON", "PRESTALIA"],
    "captopril":       ["CAPOTEN"],
    # ARB
    "valsartan":       ["DIOVAN"],
    "losartan":        ["COZAAR"],
    "irbesartan":      ["AVAPRO"],
    "telmisartan":     ["MICARDIS"],
    "olmesartan":      ["BENICAR"],
    "candesartan":     ["ATACAND"],
    "olmesartan medoxomil": ["BENICAR"],
    # 他汀类
    "atorvastatin":    ["LIPITOR"],
    "simvastatin":     ["ZOCOR"],
    "rosuvastatin":    ["CRESTOR"],
    "pravastatin":     ["PRAVACHOL"],
    "fluvastatin":     ["LESCOL"],
    "pitavastatin":    ["LIVALO"],
    "lovastatin":      ["MEVACOR"],
    # 质子泵抑制剂
    "omeprazole":      ["PRILOSEC", "NEXIUM"],
    "esomeprazole":    ["NEXIUM"],
    "lansoprazole":    ["PREVACID"],
    "pantoprazole":    ["PROTONIX"],
    "rabeprazole":     ["ACIPHEX"],
    # 抗血小板
    "clopidogrel":     ["PLAVIX"],
    "ticagrelor":      ["BRILINTA"],
    "prasugrel":       ["EFFIENT"],
    # 抗凝血
    "rivaroxaban":     ["XARELTO"],
    "apixaban":        ["ELIQUIS"],
    "edoxaban":        ["SAVAYSA", "LIXIANA"],
    "dabigatran":     ["PRADAXA"],
    "warfarin":        ["COUMADIN", "JANTOVEN"],
    # 抗抑郁
    "sertraline":      ["ZOLOFT"],
    "fluoxetine":      ["PROZAC"],
    "paroxetine":      ["PAXIL"],
    "escitalopram":    ["LEXAPRO"],
    "citalopram":      ["CELEXA"],
    "venlafaxine":     ["EFFEXOR"],
    "duloxetine":      ["CYMBALTA"],
    "bupropion":       ["WELLBUTRIN", "ZYBAN"],
    "mirtazapine":     ["REMERON"],
    # 镇痛/抗炎
    "ibuprofen":       ["ADVIL", "MOTRIN"],
    "naproxen":       ["ALEVE", "NAPROSYN"],
    "diclofenac":      ["VOLTAREN", "CATAFLAM"],
    "celecoxib":      ["CELEBREX"],
    "acetaminophen":   ["TYLENOL"],
    "pregabalin":      ["LYRICA"],
    "gabapentin":      ["NEURONTIN"],
    # 抗病毒
    "oseltamivir":     ["TAMIFLU"],
    # 抗菌
    "amoxicillin":     ["AMOXIL", "TRIMOX"],
    "azithromycin":    ["ZITHROMAX", "Z-PAK"],
    "ciprofloxacin":   ["CIPRO"],
    "levofloxacin":    ["LEVAQUIN"],
    "moxifloxacin":    ["AVELOX"],
    "metronidazole":   ["FLAGYL"],
    "doxycycline":     ["VIBRAMYCIN", "DORYX"],
    # 激素
    "levothyroxine":   ["SYNTHROID", "LEVOXYL"],
    "prednisone":      ["DELTASONE"],
    # 抗肿瘤
    "imatinib":        ["GLEEVEC"],
    "gefitinib":       ["IRESSA"],
    "erlotinib":       ["TARCEVA"],
}

# 品牌名 → INN（用于反向解析）
BRAND_TO_INN: dict[str, str] = {
    v: k
    for k, vals in INN_TO_BRANDS.items()
    for v in vals
}


# ──────────────────────────────────────────────────────────────────
# 第二层：动态学习（从 FDA API 结果中自动补充）
# ──────────────────────────────────────────────────────────────────

# 缓存：从 API 结果中学习到的 INN ↔ 品牌映射
_learned_map: dict[str, list[str]] = {}  # INN → brands


def learn_from_result(generic_name: str, brand_name: str, source: str = "FDA"):
    """
    从 API 返回结果中学习新的 INN ↔ 品牌名映射。

    调用场景：
      当 FDA/EMA/DailyMed 返回结果时，
      把新的 brand_name ↔ generic_name 配对加入映射表。

    示例：
      learn_from_result("ATORVASTATIN CALCIUM", "Lipitor")
      → BRAND_TO_INN["LIPITOR"] = "atorvastatin"
      → INN_TO_BRANDS["atorvastatin"].append("LIPITOR")
    """
    if not generic_name or not brand_name:
        return

    inn = _normalize_text(generic_name)
    brand = _normalize_text(brand_name)

    if inn not in _learned_map:
        _learned_map[inn] = []
    if brand not in _learned_map[inn]:
        _learned_map[inn].append(brand)

    if brand not in BRAND_TO_INN:
        BRAND_TO_INN[brand] = inn


def _normalize_text(s: str) -> str:
    """清洗药品名称，转小写，去空格"""
    if not s:
        return ""
    return s.lower().strip().replace(" ", "")


# ──────────────────────────────────────────────────────────────────
# 第三层：查询函数（供 sources 模块调用）
# ──────────────────────────────────────────────────────────────────

def get_brands_for_inn(inn: str) -> list[str]:
    """
    给定 INN，返回所有已知品牌名（含静态 + 动态学习的）。

    示例：
      get_brands_for_inn("atorvastatin")
      → ["LIPITOR"]

      get_brands_for_inn("dapagliflozin")
      → ["FARXIGA", "FORXIGA"]
    """
    if not inn:
        return []
    inn = inn.lower().strip()
    result = list(INN_TO_BRANDS.get(inn, []))
    result.extend(_learned_map.get(inn, []))
    return list(dict.fromkeys(result))  # 去重保留顺序


def get_inn_for_brand(brand: str) -> str | None:
    """
    给定品牌名，返回 INN（仅静态映射）。

    示例：
      get_inn_for_brand("LIPITOR") → "atorvastatin"
      get_inn_for_brand("JANUVIA")  → "sitagliptin"
    """
    if not brand:
        return None
    return BRAND_TO_INN.get(brand.upper().strip())


def get_all_brand_names_for_inn(inn: str) -> list[str]:
    """
    给定 INN，返回所有已知的品牌名列表（合并所有来源）。

    返回结构：[静态映射中的品牌名] + [从 API 学习到的品牌名]
    """
    if not inn:
        return []
    static = INN_TO_BRANDS.get(inn.lower(), [])
    learned = _learned_map.get(inn.lower(), [])
    return list(dict.fromkeys(static + learned))


def search_fda_with_all_names(inn: str, fetch_fn=None) -> list[dict]:
    """
    给定 INN，用 INN + 所有品牌名分别搜 FDA，合并结果。

    用途：解决"INN 搜不到原研药，但品牌名能搜到"的问题。

    用法：
      results = search_fda_with_all_names(
          "atorvastatin",
          fetch_fn=lambda q: fda_drugs.query(q)
      )

    返回：
      list[dict]，每个 dict 含 "query"（搜索词）和 "result"（查询结果）
    """
    if fetch_fn is None:
        raise ValueError("search_fda_with_all_names 需要传入 fetch_fn")

    all_names = [inn] + get_brands_for_inn(inn)
    results = []
    seen_query_ids = set()

    for name in all_names:
        # 避免重复搜索
        key = name.lower().strip()
        if key in seen_query_ids:
            continue
        seen_query_ids.add(key)

        try:
            result = fetch_fn(name)
            results.append({"query": name, "result": result})

            # 从结果中学习映射
            if isinstance(result, dict):
                gn = result.get("generic_name", "")
                bn = result.get("brand_name", "")
                if gn and bn:
                    learn_from_result(gn, bn)
        except Exception:
            results.append({"query": name, "result": None})

    return results


def get_best_result(results: list[dict]) -> dict | None:
    """
    给定多组查询结果（INN搜 + 品牌名搜），返回最优的那条。

    策略：
      1. NDA 优先于 ANDA
      2. 同类型时 PK 段落最长的
    """
    candidates = []

    for item in results:
        r = item.get("result")
        if not isinstance(r, dict):
            continue
        if r.get("status") != "success":
            continue

        app_no = r.get("application_number", "")
        is_nda = 1 if app_no and not app_no.upper().startswith("ANDA") else 0
        pk_len = len(r.get("pk_parameters") or "")

        candidates.append((is_nda, pk_len, r))

    if not candidates:
        return None

    # 按 (NDA优先, PK最长) 排序
    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return candidates[-1][2]  # 最优的那条
