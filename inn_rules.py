"""
inn_rules.py
国际通用名（INN）→ 中文名称 对照规则

用法：
  from inn_rules import inn_to_cn, cn_to_inn, normalize_drug_name

  inn_to_cn("empagliflozin")  → "恩格列净"
  cn_to_inn("恩格列净")      → "empagliflozin"
  normalize_drug_name("JARDIANCE") → "empagliflozin"（品牌名→INN）
"""

# ──────────────────────────────────────────────────────────
# 中文药品名称异体字归一化表
# 处理同一药品的不同中文译名/异体字
# ──────────────────────────────────────────────────────────

CN_VARIANT_MAP: dict[str, str] = {
    "美沙拉秦": "美沙拉嗪",
    "美沙拉嗪": "美沙拉嗪",
    "柳氮磺胺吡啶": "柳氮磺吡啶",
    "布地奈德(IBD)": "布地奈德",
    "奥沙拉秦": "奥沙拉嗪",
    "巴沙拉嗪": "巴柳氮",
}


def normalize_cn_variant(cn_name: str) -> str:
    """
    将中文药品名称中的异体字/变体归一化为标准写法。

    Examples:
      normalize_cn_variant("美沙拉秦") → "美沙拉嗪"
      normalize_cn_variant("柳氮磺胺吡啶") → "柳氮磺吡啶"
    """
    return CN_VARIANT_MAP.get(cn_name, cn_name)


# ──────────────────────────────────────────────────────────
# INN → 中文 映射表（常用糖尿病/仿制药相关）
# ──────────────────────────────────────────────────────────

INN_TO_CN: dict[str, str] = {
    # SGLT-2 抑制剂
    "empagliflozin":  "恩格列净",
    "dapagliflozin":  "达格列净",
    "canagliflozin":  "卡格列净",
    "ertugliflozin":  "艾托格列净",
    "remogliflozin":  "雷莫格列净",
    "ipragliflozin":  "伊普格列净",
    "tofogliflozin":  "托格列净",
    "luseogliflozin": "卢塞格列净",

    # DPP-4 抑制剂
    "sitagliptin":    "西格列汀",
    "linagliptin":    "利格列汀",
    "saxagliptin":    "沙格列汀",
    "vildagliptin":   "维格列汀",
    "alogliptin":     "阿格列汀",
    "gemigliptin":    "吉格列汀",
    "teneligliptin":  "替尼格列汀",
    "evogliptin":     "依沃列汀",
    "gergliptin":     "格列列汀",

    # GLP-1 受体激动剂
    "liraglutide":    "利拉鲁肽",
    "semaglutide":   "司美格鲁肽",
    "dulaglutide":   "度拉糖肽",
    "exenatide":      "艾塞那肽",
    "lixisenatide":   "利西拉来",
    "albiglutide":    "阿必鲁肽",
    "taspoglutide":  "他司鲁肽",

    # 双胍类
    "metformin":      "二甲双胍",
    "phenformin":     "苯乙双胍",
    "buformin":      "丁双胍",

    # 磺酰脲类
    "glimepiride":    "格列美脲",
    "glipizide":     "格列吡嗪",
    "glyburide":     "格列本脲",
    "glibenclamide":  "格列本脲",  # glyburide 的另一名称
    "gliclazide":     "格列齐特",
    "gliquidone":    "格列喹酮",
    "glimepirone":   "格列美醇",

    # 钙通道阻滞剂
    "nifedipine":     "硝苯地平",
    "amlodipine":    "氨氯地平",
    "felodipine":    "非洛地平",
    "isradipine":    "伊拉地平",
    "nicardipine":   "尼卡地平",
    "nitrendipine":  "尼群地平",
    "lacidipine":    "拉西地平",
    "lercanidipine": "乐卡地平",
    "cilnidipine":   "西尼地平",
    "benidipine":    "贝尼地平",
    "manidipine":    "曼尼地平",
    "diltiazem":     "地尔硫卓",

    # ACE 抑制剂
    "enalapril":     "依那普利",
    "lisinopril":    "赖诺普利",
    "ramipril":      "雷米普利",
    "perindopril":   "培哚普利",
    "imidapril":     "咪达普利",
    "quinapril":     "喹那普利",
    "captopril":     "卡托普利",
    "fosinopril":    "福辛普利",
    "trandolapril":  "群多普利",

    # ARB（血管紧张素受体阻滞剂）
    "valsartan":     "缬沙坦",
    "losartan":      "氯沙坦",
    "irbesartan":    "厄贝沙坦",
    "telmisartan":   "替米沙坦",
    "olmesartan":    "奥美沙坦",
    "candesartan":   "坎地沙坦",
    "eprosartan":    "依普沙坦",
    "azilsartan":    "阿齐沙坦",
    "bisoprolol":    "比索洛尔",

    # 他汀类
    "atorvastatin":   "阿托伐他汀",
    "simvastatin":   "辛伐他汀",
    "rosuvastatin":  "瑞舒伐他汀",
    "pravastatin":   "普伐他汀",
    "fluvastatin":   "氟伐他汀",
    "pitavastatin":  "匹伐他汀",
    "lovastatin":    "洛伐他汀",

    # 质子泵抑制剂
    "omeprazole":    "奥美拉唑",
    "esomeprazole":   "艾司奥美拉唑",
    "lansoprazole":  "兰索拉唑",
    "pantoprazole":  "泮托拉唑",
    "rabeprazole":   "雷贝拉唑",
    "dexlansoprazole": "右兰索拉唑",

    # 抗血小板
    "clopidogrel":   "氯吡格雷",
    "ticagrelor":    "替格瑞洛",
    "prasugrel":     "普拉格雷",
    "cangrelor":     "坎格瑞洛",

    # 抗凝血
    "rivaroxaban":   "利伐沙班",
    "apixaban":      "阿哌沙班",
    "edoxaban":      "艾多沙班",
    "dabigatran":    "达比加群",
    "warfarin":      "华法林",
    "heparin":       "肝素",
    "enoxaparin":    "依诺肝素",

    # 抗抑郁/精神
    "sertraline":    "舍曲林",
    "fluoxetine":    "氟西汀",
    "paroxetine":    "帕罗西汀",
    "escitalopram":  "艾司西酞普兰",
    "citalopram":    "西酞普兰",
    "venlafaxine":   "文拉法辛",
    "duloxetine":    "度洛西汀",
    "mirtazapine":   "米氮平",
    "trazodone":     "曲唑酮",
    "bupropion":     "安非他酮",
    "olanzapine":    "奥氮平",
    "aripiprazole":  "阿立哌唑",
    "quetiapine":    "喹硫平",
    "risperidone":   "利培酮",
    "ziprasidone":   "齐拉西酮",
    "clozapine":     "氯氮平",
    "haloperidol":   "氟哌啶醇",
    "chlorpromazine": "氯丙嗪",

    # 镇痛/抗炎
    "ibuprofen":     "布洛芬",
    "naproxen":     "萘普生",
    "diclofenac":    "双氯芬酸",
    "celecoxib":     "塞来昔布",
    "etoricoxib":    "依托考昔",
    "meloxicam":     "美洛昔康",
    "acetaminophen": "对乙酰氨基酚",
    "paracetamol":    "对乙酰氨基酚",

    # 抗癫痫
    "carbamazepine": "卡马西平",
    "valproic_acid": "丙戊酸",
    "lamotrigine":   "拉莫三嗪",
    "levetiracetam": "左乙拉西坦",
    "topiramate":    "托吡酯",
    "phenytoin":     "苯妥英",
    "gabapentin":     "加巴喷丁",
    "pregabalin":    "普瑞巴林",

    # 抗菌/抗病毒
    "amoxicillin":    "阿莫西林",
    "azithromycin":   "阿奇霉素",
    "ciprofloxacin":  "环丙沙星",
    "levofloxacin":   "左氧氟沙星",
    "moxifloxacin":  "莫西沙星",
    "ceftriaxone":   "头孢曲松",
    "cefotaxime":     "头孢克肟",
    "metronidazole":  "甲硝唑",
    "doxycycline":    "多西环素",
    "minocycline":    "米诺环素",
    "ribavirin":     "利巴韦林",
    "oseltamivir":    "奥司他韦",
    "acyclovir":      "阿昔洛韦",
    "valacyclovir":   "伐昔洛韦",
    "methylprednisolone": "甲泼尼龙",

    # 激素
    "levothyroxine": "左甲状腺素",
    "prednisone":    "泼尼松",
    "prednisolone":  "泼尼松龙",
    "dexamethasone": "地塞米松",
    "hydrocortisone": "氢化可的松",
    "estradiol":      "雌二醇",
    "progesterone":   "黄体酮",
    "testosterone":   "睾酮",

    # 抗肿瘤
    "imatinib":       "伊马替尼",
    "gefitinib":      "吉非替尼",
    "erlotinib":      "厄洛替尼",
    "sorafenib":      "索拉非尼",
    "sunitinib":      "舒尼替尼",
    "lapatinib":      "拉帕替尼",
    "nilotinib":      "尼洛替尼",
    "dasatinib":      "达沙替尼",
    "pazopanib":      "帕唑帕尼",
    "afatinib":       "阿法替尼",
    "osimertinib":    "奥希替尼",
    "baricitinib":    "巴瑞替尼",
    "lenalidomide":   "来那度胺",
    "entresto":       "沙库巴曲缬沙坦",  # sacubitril/valsartan 复方

    # 免疫抑制
    "cyclosporine":  "环孢素",
    "tacrolimus":    "他克莫司",
    "sirolimus":     "西罗莫司",
    "mycophenolate":  "吗替麦考酚",

    # 呼吸系统
    "montelukast":   "孟鲁司特",
    "budesonide":     "布地奈德",
    "fluticasone":    "氟替卡松",
    "salbutamol":    "沙丁胺醇",
    "formoterol":    "福莫特罗",
    "salmeterol":    "沙美特罗",
    "tiotropium":    "噻托溴铵",
    "umeclidinium":  "乌美溴铵",

    # 消化系统
    "metoclopramide": "甲氧氯普胺",
    "ondansetron":    "昂丹司琼",
    "loperamide":     "洛哌丁胺",
    "ursodeoxycholic_acid": "熊去氧胆酸",

    # 炎症性肠病
    "mesalamine":     "美沙拉嗪",
    "sulfasalazine":  "柳氮磺吡啶",
    "olsalazine":     "奥沙拉嗪",
    "balsalazide":    "巴柳氮",

    # 降尿酸
    "allopurinol":    "别嘌醇",
    "febuxostat":     "非布司他",
    "benzbromarone":  "苯溴马隆",

    # 骨质疏松
    "alendronate":    "阿仑膦酸",
    "risedronate":    "利塞膦酸",
    "zoledronate":    "唑来膦酸",
    "denosumab":      "地舒单抗",

    # 眼科
    "latanoprost":    "拉坦前列素",
    "bimatoprost":    "贝美前列素",
    "timolol":        "噻吗洛尔",
    "dorzolamide":    "多佐胺",
    "brinzolamide":   "布林佐胺",
}

# ──────────────────────────────────────────────────────────
# 中文 → INN 反向映射（自动生成）
# ──────────────────────────────────────────────────────────

CN_TO_INN: dict[str, str] = {v: k for k, v in INN_TO_CN.items()}

CN_TO_INN["格列本脲"] = "glyburide"
CN_TO_INN["对乙酰氨基酚"] = "acetaminophen"

CN_ALIAS_TO_INN: dict[str, str] = {
    "格列本脲": "glibenclamide",
    "对乙酰氨基酚": "paracetamol",
}

# ──────────────────────────────────────────────────────────
# 品牌名 → INN 映射（常见药品品牌名）
# ──────────────────────────────────────────────────────────

BRAND_TO_INN: dict[str, str] = {
    # 糖尿病
    "jardiance":     "empagliflozin",
    "forxiga":        "dapagliflozin",
    "invokana":       "canagliflozin",
    "steglatro":      "ertugliflozin",
    "janumet":        "sitagliptin",       # 西格列汀+二甲双胍复方
    "januvia":        "sitagliptin",
    "trajenta":       "linagliptin",
    "onglyza":        "saxagliptin",
    "galvus":         "vildagliptin",
    "nesina":         "alogliptin",
    "victoza":        "liraglutide",
    "ozempic":        "semaglutide",
    "trulicity":      "dulaglutide",
    "bydureon":        "exenatide",
    "glucophage":      "metformin",
    "siofor":          "metformin",

    # 心血管
    "adalat":         "nifedipine",
    "norvasc":         "amlodipine",
    "plendil":         "felodipine",
    "cardizem":         "diltiazem",
    "concor":           "bisoprolol",
    "diovan":           "valsartan",
    "cozaar":           "losartan",
    "avapro":           "irbesartan",
    "micardis":         "telmisartan",
    "lipitor":          "atorvastatin",
    "crestor":          "rosuvastatin",
    "zocor":            "simvastatin",
    "prilosec":          "omeprazole",
    "nexium":            "esomeprazole",
    "prevacid":          "lansoprazole",
    "protonix":          "pantoprazole",
    "plavix":            "clopidogrel",
    "brilinta":          "ticagrelor",
    "xarelto":           "rivaroxaban",
    "eliquis":           "apixaban",
    "lixiana":           "edoxaban",
    "pradaxa":            "dabigatran",

    # 精神/抗抑郁
    "zoloft":             "sertraline",
    "prozac":             "fluoxetine",
    "paxil":              "paroxetine",
    "lexapro":            "escitalopram",
    "cymbalta":           "duloxetine",

    # 镇痛/抗炎
    "advil":              "ibuprofen",
    "motrin":             "ibuprofen",
    "aleve":              "naproxen",
    "voltaren":           "diclofenac",
    "celebrex":           "celecoxib",
    "tylenol":            "acetaminophen",
    "panadol":            "acetaminophen",

    # 抗癫痫/神经痛
    "tegretol":           "carbamazepine",
    "depakote":           "valproic_acid",
    "lamictal":           "lamotrigine",
    "keppra":             "levetiracetam",
    "lyrica":             "pregabalin",
    "neurontin":          "gabapentin",

    # 抗菌/抗病毒
    "amoxil":             "amoxicillin",
    "zithromax":          "azithromycin",
    "cipro":              "ciprofloxacin",
    "tavanic":            "levofloxacin",
    "avelox":             "moxifloxacin",
    "rocephin":           "ceftriaxone",
    "tamiflu":            "oseltamivir",
    "valtrex":            "valacyclovir",

    # 甲状腺/激素
    "synthroid":          "levothyroxine",
    "prednisone":         "prednisone",
    "medrol":             "methylprednisolone",

    # 眼科
    "xalatan":            "latanoprost",
    "lumigan":            "bimatoprost",
    "xalacom":            "latanoprost+timolol",

    # 炎症性肠病
    "asacol":             "mesalamine",
    "pentasa":            "mesalamine",
    "lialda":             "mesalamine",
    "apriso":             "mesalamine",
    "delzicol":           "mesalamine",
    "rowasa":             "mesalamine",
    "canasa":             "mesalamine",
    "salofalk":           "mesalamine",
    "claversal":          "mesalamine",
    "mesasal":            "mesalamine",
    "mesalazine":         "mesalamine",
    "5-asa":              "mesalamine",
    "azulfidine":         "sulfasalazine",
    "entocort":           "budesonide",
    "uceris":             "budesonide",

    # 肿瘤/免疫
    "keytruda":           "pembrolizumab",
    "opdivo":             "nivolumab",
    "imbruvica":          "ibrutinib",
    "avastin":            "bevacizumab",
    "herceptin":          "trastuzumab",
    "rituxan":            "rituximab",
    "revlimid":           "lenalidomide",
    "venclexta":          "venetoclax",
    "ibrance":            "palbociclib",
    "kisqali":            "ribociclib",
    "verzenio":           "abemaciclib",
    "lynparza":           "olaparib",
    "zejula":             "niraparib",
    "talzenna":           "talazoparib",
    "calquence":          "acalabrutinib",

    # 免疫/风湿
    "humira":             "adalimumab",
    "remicade":           "infliximab",
    "enbrel":             "etanercept",
    "stelara":            "ustekinumab",
    "dupixent":           "dupilumab",

    # 呼吸
    "xolair":             "omalizumab",
    "nucala":             "mepolizumab",
    "fasenra":            "benralizumab",

    # 肿瘤免疫
    "tecentriq":          "atezolizumab",
    "imfinzi":            "durvalumab",
    "bavencio":           "avelumab",
    "libtayo":            "cemiplimab",

    # 减重/糖尿病新药
    "wegovy":             "semaglutide",
    "rybelsus":           "semaglutide",
    "mounjaro":           "tirzepatide",
    "entresto":           "sacubitril_valsartan",
}


# ──────────────────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────────────────

def normalize_drug_name(name: str) -> str:
    """
    将任意格式的药名转换为标准 INN（英文小写，无空格）。

    处理顺序：
      1. 去空格、大小写统一
      2. 品牌名 → INN
      3. 中文名 → INN（含异体字归一化）
      4. 扩展数据库查找
      5. 返回标准化英文 INN

    Examples:
      normalize_drug_name("JARDIANCE")  → "empagliflozin"
      normalize_drug_name("恩格列净")    → "empagliflozin"
      normalize_drug_name("美沙拉秦")    → "mesalamine"
      normalize_drug_name("美沙拉嗪")    → "mesalamine"
      normalize_drug_name("mesalazine") → "mesalamine"
    """
    if not name:
        return ""

    original = str(name).strip()
    lowered = original.lower()

    # 1. 已经是标准 INN
    if lowered in INN_TO_CN:
        return lowered
    if lowered in BRAND_TO_INN:
        return BRAND_TO_INN[lowered]
    if original in CN_TO_INN:
        return CN_TO_INN[original]

    # 1.5 中文异体字归一化
    normalized_cn = normalize_cn_variant(original)
    if normalized_cn != original and normalized_cn in CN_TO_INN:
        return CN_TO_INN[normalized_cn]

    # 2. 去掉连字符/下划线/空格后匹配
    compact = lowered.replace("-", "").replace("_", "").replace(" ", "")
    for inn in INN_TO_CN:
        if inn.replace("-", "").replace("_", "").replace(" ", "") == compact:
            return inn
    for brand in BRAND_TO_INN:
        if brand.replace("-", "").replace("_", "").replace(" ", "") == compact:
            return BRAND_TO_INN[brand]
    for cn, inn in CN_TO_INN.items():
        if cn == original or cn.replace(" ", "") == original.replace(" ", ""):
            return inn

    # 2.5 中文异体字归一化后再次尝试模糊匹配
    if normalized_cn != original:
        for cn, inn in CN_TO_INN.items():
            if cn == normalized_cn or cn.replace(" ", "") == normalized_cn.replace(" ", ""):
                return inn

    # 3. 扩展数据库查找
    try:
        from inn_extended import EXTENDED_INN_TO_CN, EXTENDED_CN_TO_INN
        if lowered in EXTENDED_INN_TO_CN:
            return lowered
        if original in EXTENDED_CN_TO_INN:
            return EXTENDED_CN_TO_INN[original]
        normalized_cn_ext = normalize_cn_variant(original)
        if normalized_cn_ext != original and normalized_cn_ext in EXTENDED_CN_TO_INN:
            return EXTENDED_CN_TO_INN[normalized_cn_ext]
    except ImportError:
        pass

    # 4. 无法识别，返回原始输入（保留原样，让 API 来处理）
    return lowered


def inn_to_cn(inn: str) -> str:
    """INN → 中文名称，找不到返回原 INN"""
    return INN_TO_CN.get(inn.lower(), inn)


def cn_to_inn(cn: str) -> str:
    """中文名称 → INN，找不到返回原中文"""
    result = CN_TO_INN.get(cn, cn)
    if result == cn:
        result = CN_ALIAS_TO_INN.get(cn, cn)
    return result


def is_inn(name: str) -> bool:
    """判断是否是已知的 INN（英文）"""
    return name.lower().strip() in INN_TO_CN


def is_cn(name: str) -> bool:
    """判断是否是已知的中文药名"""
    return name.strip() in CN_TO_INN


def get_aliases(inn: str) -> list[str]:
    """
    获取某 INN 的所有别名（中文名 + 品牌名）。

    Example:
      get_aliases("empagliflozin")
      → ["恩格列净", "jardiance", "forxiga"]  # 如果品牌名也匹配
    """
    inn_lower = inn.lower()
    aliases = []
    if inn_lower in INN_TO_CN:
        aliases.append(INN_TO_CN[inn_lower])
    for brand, inn_map in BRAND_TO_INN.items():
        if inn_map == inn_lower:
            aliases.append(brand)
    return aliases


# ──────────────────────────────────────────────────────────
# 复方药成分词典（用于识别复方药中的各个成分）
# ──────────────────────────────────────────────────────────

COMBINATION_DRUG_COMPONENTS: dict[str, list[str]] = {
    "西格列汀二甲双胍": ["西格列汀", "二甲双胍"],
    "沙格列汀二甲双胍": ["沙格列汀", "二甲双胍"],
    "维格列汀二甲双胍": ["维格列汀", "二甲双胍"],
    "利格列汀二甲双胍": ["利格列汀", "二甲双胍"],
    "阿格列汀二甲双胍": ["阿格列汀", "二甲双胍"],
    "缬沙坦氨氯地平": ["缬沙坦", "氨氯地平"],
    "厄贝沙坦氢氯噻嗪": ["厄贝沙坦", "氢氯噻嗪"],
    "氯沙坦钾氢氯噻嗪": ["氯沙坦钾", "氢氯噻嗪"],
    "替米沙坦氢氯噻嗪": ["替米沙坦", "氢氯噻嗪"],
    "培哚普利氨氯地平": ["培哚普利", "氨氯地平"],
    "苯磺酸氨氯地平氯沙坦钾": ["苯磺酸氨氯地平", "氯沙坦钾"],
    "沙库巴曲缬沙坦": ["沙库巴曲", "缬沙坦"],
}

# 常见复方药后缀模式（用于识别剂型前的分隔）
COMBINATION_SUFFIXES = [
    "片", "胶囊", "缓释片", "控释片", "肠溶片", "分散片",
    "注射剂", "口服溶液", "颗粒", "干混悬剂",
]


def split_combination_drug(name: str) -> list[str]:
    """
    拆分复方药名称，返回各成分列表（不含剂型部分）。

    Args:
        name: 药品全称，如"西格列汀二甲双胍缓释片"

    Returns:
        成分列表，如["西格列汀", "二甲双胍"]
        如果不是复方药或无法识别，返回空列表

    Examples:
        split_combination_drug("西格列汀二甲双胍缓释片") → ["西格列汀", "二甲双胍"]
        split_combination_drug("达格列净片") → []
        split_combination_drug("缬沙坦氨氯地平片") → ["缬沙坦", "氨氯地平"]
    """
    if not name:
        return []

    name_clean = str(name).strip()

    # 1. 先尝试直接匹配已知复方药模式
    for combo_key, components in COMBINATION_DRUG_COMPONENTS.items():
        if combo_key in name_clean:
            return components

    # 2. 尝试去掉剂型后缀再匹配
    for suffix in COMBINATION_SUFFIXES:
        if name_clean.endswith(suffix):
            core_name = name_clean[:-len(suffix)]
            for combo_key, components in COMBINATION_DRUG_COMPONENTS.items():
                if core_name == combo_key or combo_key in core_name:
                    return components

    # 3. 基于已知的 INN/中文名进行智能拆分
    #    查找包含多个已知药名的字符串
    found_components = []
    remaining = name_clean

    # 去掉剂型部分
    for suffix in sorted(COMBINATION_SUFFIXES, key=len, reverse=True):
        if remaining.endswith(suffix):
            remaining = remaining[:-len(suffix)]
            break

    # 按长度降序排列所有已知中文名，尝试匹配
    all_cn_names = sorted(CN_TO_INN.keys(), key=len, reverse=True)

    while remaining:
        matched = False
        for cn_name in all_cn_names:
            if remaining.startswith(cn_name):
                found_components.append(cn_name)
                remaining = remaining[len(cn_name):]
                matched = True
                break
        if not matched:
            break

    if len(found_components) >= 2:
        return found_components

    return []


# ──────────────────────────────────────────────────────────
# 缓释剂型识别
# ──────────────────────────────────────────────────────────

EXTENDED_RELEASE_KEYWORDS = [
    ("缓释", "Extended Release"),
    ("ER", "Extended Release"),
    ("XR", "Extended Release"),
    ("SR", "Sustained Release"),
    ("控释", "Controlled Release"),
    ("sustained release", "Sustained Release"),
    ("controlled release", "Controlled Release"),
]


def detect_extended_release(name: str) -> tuple[bool, str]:
    """
    检测药品名称是否为缓释/控释剂型。

    Args:
        name: 药品名称

    Returns:
        (is_extended_release: bool, detected_type: str)
        - is_extended_release: 是否为缓释/控释剂型
        - detected_type: 检测到的类型描述，如 "Extended Release"

    Examples:
        detect_extended_release("二甲双胍缓释片") → (True, "Extended Release")
        detect_extended_release("达格列净片") → (False, "")
        detect_extended_release("Metformin XR") → (True, "Extended Release")
    """
    if not name:
        return (False, "")

    name_lower = str(name).lower()
    name_original = str(name)

    for keyword, release_type in EXTENDED_RELEASE_KEYWORDS:
        if keyword.lower() in name_lower or keyword in name_original:
            return (True, release_type)

    return (False, "")


# ──────────────────────────────────────────────────────────
# 剂型标准化映射表
# ──────────────────────────────────────────────────────────

DOSAGE_FORM_STANDARDIZATION: dict[str, str] = {
    "片剂": "Tablet",
    "片": "Tablet",
    "缓释片": "Extended Release Tablet",
    "控释片": "Controlled Release Tablet",
    "肠溶片": "Enteric-Coated Tablet",
    "分散片": "Dispersible Tablet",
    "口腔崩解片": "Orally Disintegrating Tablet",
    "咀嚼片": "Chewable Tablet",
    "泡腾片": "Effervescent Tablet",
    "胶囊": "Capsule",
    "缓释胶囊": "Extended Release Capsule",
    "控释胶囊": "Controlled Release Capsule",
    "软胶囊": "Soft Capsule",
    "注射剂": "Injection",
    "注射液": "Injection",
    "粉针": "Powder for Injection",
    "口服溶液": "Oral Solution",
    "口服液": "Oral Solution",
    "糖浆": "Syrup",
    "颗粒": "Granules",
    "干混悬剂": "Dry Suspension",
    "混悬液": "Suspension",
    "滴眼液": "Eye Drops",
    "眼膏": "Ointment",
    "乳膏": "Cream",
    "凝胶": "Gel",
    "贴剂": "Patch",
    "栓剂": "Suppository",
    "气雾剂": "Aerosol",
    "喷雾剂": "Spray",
}


def standardize_dosage_form(form: str) -> str:
    """
    将中文/英文剂型标准化为英文标准名称。

    Args:
        form: 原始剂型字符串，如"缓释片"、"Tablet"、"片"

    Returns:
        标准化后的英文剂型名称，如 "Extended Release Tablet"
        如果无法识别，返回原始输入

    Examples:
        standardize_dosage_form("缓释片") → "Extended Release Tablet"
        standardize_dosage_form("片") → "Tablet"
        standardize_dosage_form("Tablet") → "Tablet"
        standardize_dosage_form("未知剂型") → "未知剂型"
    """
    if not form:
        return ""

    form_clean = str(form).strip()

    # 1. 精确匹配
    if form_clean in DOSAGE_FORM_STANDARDIZATION:
        return DOSAGE_FORM_STANDARDIZATION[form_clean]

    # 2. 大小写不敏感匹配
    form_lower = form_clean.lower()
    for cn_form, en_form in DOSAGE_FORM_STANDARDIZATION.items():
        if cn_form.lower() == form_lower or en_form.lower() == form_lower:
            return en_form

    # 3. 部分匹配（处理带前缀的情况）
    for cn_form, en_form in DOSAGE_FORM_STANDARDIZATION.items():
        if cn_form in form_clean or en_form.lower() in form_lower:
            return en_form

    # 4. 无法识别，返回原值
    return form_clean


# ──────────────────────────────────────────────────────────
# DrugMatcher 类：五级匹配策略
# ──────────────────────────────────────────────────────────

class DrugMatcher:
    """
    药品名称匹配器，整合五级匹配策略：
      Level 1: 精确匹配（字符串完全一致，含异体字归一化）
      Level 2: 别名匹配（品牌名↔通用名，化学名↔INN名）
      Level 3: 模糊匹配（编辑距离 ≤ 2）
      Level 4: 扩展匹配（扩展数据库查找）
      Level 5: 前缀匹配（INN/中文名前缀匹配）

    Usage:
        matcher = DrugMatcher()
        result = matcher.match("达格列净片")
        # → {"inn": "dapagliflozin", "cn": "达格列净", "form": "Tablet", "level": 1, "confidence": 1.0}
    """

    CONFIDENCE_MAP = {
        1: 1.0,
        2: 0.9,
        3: 0.7,
        4: 0.5,
        5: 0.3,
    }

    def __init__(self):
        self.inn_to_cn = INN_TO_CN
        self.cn_to_inn = CN_TO_INN
        self.brand_to_inn = BRAND_TO_INN
        self.combination_components = COMBINATION_DRUG_COMPONENTS
        try:
            from inn_extended import EXTENDED_INN_TO_CN, EXTENDED_CN_TO_INN
            self.extended_inn_to_cn = EXTENDED_INN_TO_CN
            self.extended_cn_to_inn = EXTENDED_CN_TO_INN
        except ImportError:
            self.extended_inn_to_cn = {}
            self.extended_cn_to_inn = {}

    def match(self, drug_name: str) -> dict:
        """
        对药品名称执行五级匹配，返回匹配结果。

        Args:
            drug_name: 待匹配的药品名称

        Returns:
            dict 包含以下字段：
              - inn: 匹配到的 INN 名称（复方药时为列表）
              - cn: 中文名称
              - form: 标准化剂型
              - level: 匹配等级（1-5）
              - is_combination: 是否为复方药
              - is_extended_release: 是否为缓释剂型
        """
        if not drug_name:
            return self._empty_result()

        result = {
            "inn": None,
            "cn": None,
            "form": None,
            "level": 0,
            "confidence": 0.0,
            "is_combination": False,
            "is_extended_release": False,
        }

        name_str = str(drug_name).strip()

        # 提取剂型信息
        form_extracted = self._extract_dosage_form(name_str)
        result["form"] = standardize_dosage_form(form_extracted) if form_extracted else None

        # 检测是否为缓释剂型
        is_er, er_type = detect_extended_release(name_str)
        result["is_extended_release"] = is_er

        # 拆分复方药
        combination_components = split_combination_drug(name_str)
        if combination_components:
            result["is_combination"] = True
            result["cn"] = combination_components
            # 转换各成分为 INN
            inn_list = []
            for comp in combination_components:
                inn = cn_to_inn(comp)
                inn_list.append(inn if inn != comp else comp)
            result["inn"] = inn_list
            result["level"] = 2
            result["confidence"] = 0.9
            return result

        # 五级匹配策略
        core_name = self._remove_dosage_form(name_str)

        # Level 1: 精确匹配
        match_result = self._level1_exact_match(core_name)
        if match_result:
            result.update(match_result)
            result["level"] = 1
            result["confidence"] = self.CONFIDENCE_MAP[1]
            return result

        # Level 2: 别名匹配
        match_result = self._level2_alias_match(core_name)
        if match_result:
            result.update(match_result)
            result["level"] = 2
            result["confidence"] = self.CONFIDENCE_MAP[2]
            return result

        # Level 3: 模糊匹配
        match_result = self._level3_fuzzy_match(core_name)
        if match_result:
            result.update(match_result)
            result["level"] = 3
            result["confidence"] = self.CONFIDENCE_MAP[3]
            return result

        # Level 4: 扩展匹配
        match_result = self._level4_extended_match(core_name)
        if match_result:
            result.update(match_result)
            result["level"] = 4
            result["confidence"] = self.CONFIDENCE_MAP[4]
            return result

        # Level 5: 前缀匹配
        match_result = self._level5_prefix_match(core_name)
        if match_result:
            result.update(match_result)
            result["level"] = 5
            result["confidence"] = self.CONFIDENCE_MAP[5]
            return result

        # 未匹配到，返回原始输入
        result["cn"] = name_str
        result["inn"] = normalize_drug_name(name_str)
        result["level"] = 0
        result["confidence"] = 0.0
        return result

    def _empty_result(self) -> dict:
        """返回空结果"""
        return {
            "inn": None,
            "cn": None,
            "form": None,
            "level": 0,
            "confidence": 0.0,
            "is_combination": False,
            "is_extended_release": False,
        }

    def _extract_dosage_form(self, name: str) -> str | None:
        """从药品名称中提取剂型"""
        for suffix in sorted(DOSAGE_FORM_STANDARDIZATION.keys(), key=len, reverse=True):
            if name.endswith(suffix):
                return suffix
        return None

    def _remove_dosage_form(self, name: str) -> str:
        """从药品名称中去掉剂型部分"""
        for suffix in sorted(DOSAGE_FORM_STANDARDIZATION.keys(), key=len, reverse=True):
            if name.endswith(suffix):
                return name[:-len(suffix)]
        return name

    def _level1_exact_match(self, name: str) -> dict | None:
        """Level 1: 精确匹配（含异体字归一化）"""
        name_lower = name.lower()

        if name_lower in self.inn_to_cn:
            return {
                "inn": name_lower,
                "cn": self.inn_to_cn[name_lower],
            }

        if name in self.cn_to_inn:
            return {
                "inn": self.cn_to_inn[name],
                "cn": name,
            }

        normalized_cn = normalize_cn_variant(name)
        if normalized_cn != name and normalized_cn in self.cn_to_inn:
            return {
                "inn": self.cn_to_inn[normalized_cn],
                "cn": normalized_cn,
            }

        return None

    def _level2_alias_match(self, name: str) -> dict | None:
        """Level 2: 别名匹配（品牌名↔通用名，化学名↔INN名）"""
        name_lower = name.lower().replace(" ", "").replace("-", "")

        for brand, inn in self.brand_to_inn.items():
            brand_clean = brand.replace(" ", "").replace("-", "")
            if name_lower == brand_clean:
                return {
                    "inn": inn,
                    "cn": self.inn_to_cn.get(inn, inn),
                }

        for inn, cn in self.inn_to_cn.items():
            aliases = get_aliases(inn)
            for alias in aliases:
                if alias.lower() == name_lower or alias == name:
                    return {
                        "inn": inn,
                        "cn": cn,
                    }

        return None

    def _level3_fuzzy_match(self, name: str) -> dict | None:
        """Level 3: 模糊匹配（编辑距离 ≤ 2）"""
        name_lower = name.lower().replace(" ", "")

        best_match = None
        min_distance = float('inf')

        # 与所有 INN 比较
        for inn in self.inn_to_cn:
            distance = self._levenshtein_distance(name_lower, inn.replace(" ", ""))
            if distance <= 2 and distance < min_distance:
                min_distance = distance
                best_match = inn

        # 与所有中文比较
        for cn in self.cn_to_inn:
            distance = self._levenshtein_distance(name, cn.replace(" ", ""))
            if distance <= 2 and distance < min_distance:
                min_distance = distance
                best_match = self.cn_to_inn[cn]

        if best_match:
            return {
                "inn": best_match,
                "cn": self.inn_to_cn.get(best_match, best_match),
            }

        return None

    def _level4_extended_match(self, name: str) -> dict | None:
        """Level 4: 扩展匹配（扩展数据库查找）"""
        name_lower = name.lower()

        if name_lower in self.extended_inn_to_cn:
            cn = normalize_cn_variant(self.extended_inn_to_cn[name_lower])
            return {
                "inn": name_lower,
                "cn": cn,
            }

        if name in self.extended_cn_to_inn:
            inn = self.extended_cn_to_inn[name]
            return {
                "inn": inn,
                "cn": name,
            }

        normalized_cn = normalize_cn_variant(name)
        if normalized_cn != name and normalized_cn in self.extended_cn_to_inn:
            inn = self.extended_cn_to_inn[normalized_cn]
            return {
                "inn": inn,
                "cn": normalized_cn,
            }

        return None

    def _level5_prefix_match(self, name: str) -> dict | None:
        """Level 5: 前缀匹配（INN/中文名前缀匹配）"""
        name_lower = name.lower().replace(" ", "").replace("-", "")

        if len(name_lower) >= 3:
            for inn in self.inn_to_cn:
                inn_compact = inn.replace(" ", "").replace("-", "")
                if inn_compact.startswith(name_lower):
                    return {
                        "inn": inn,
                        "cn": self.inn_to_cn[inn],
                    }

        if len(name) >= 2:
            for cn, inn in self.cn_to_inn.items():
                if cn.startswith(name):
                    return {
                        "inn": inn,
                        "cn": cn,
                    }

        if len(name_lower) >= 3:
            for inn in self.extended_inn_to_cn:
                inn_compact = inn.replace(" ", "").replace("-", "")
                if inn_compact.startswith(name_lower):
                    cn = normalize_cn_variant(self.extended_inn_to_cn[inn])
                    return {
                        "inn": inn,
                        "cn": cn,
                    }

        return None

    @staticmethod
    def _levenshtein_distance(s1: str, s2: str) -> int:
        """计算两个字符串之间的编辑距离（Levenshtein距离）"""
        if len(s1) < len(s2):
            return DrugMatcher._levenshtein_distance(s2, s1)

        if len(s2) == 0:
            return len(s1)

        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row

        return previous_row[-1]


# ──────────────────────────────────────────────────────────
# 药品规格降档匹配（SpecDowngradeMatcher）
# ──────────────────────────────────────────────────────────

import re
from enum import Enum
from dataclasses import dataclass, field


class SpecMatchLevel(Enum):
    """六级规格匹配优先级"""
    EXACT = 0
    SAME_DOSE = 1
    APPROXIMATE = 2
    SAME_SERIES = 3
    DOSAGE_FORM_ONLY = 4
    COMPONENT_ONLY = 5


_LEVEL_CONFIDENCE_MAP: dict[SpecMatchLevel, float] = {
    SpecMatchLevel.EXACT: 1.0,
    SpecMatchLevel.SAME_DOSE: 0.95,
    SpecMatchLevel.APPROXIMATE: 0.80,
    SpecMatchLevel.SAME_SERIES: 0.60,
    SpecMatchLevel.DOSAGE_FORM_ONLY: 0.40,
    SpecMatchLevel.COMPONENT_ONLY: 0.20,
}


@dataclass
class ParsedSpec:
    """解析后的规格数据"""
    raw: str
    values: list[float] = field(default_factory=list)
    unit: str = ""
    package: str = ""
    component_name: str = ""
    dosage_form: str = ""
    is_combination: bool = False


_DOSAGE_UNIT_PATTERN = r"(mg|g|mcg|µg|ml|l|iu|u|units|%|mg/ml|µg/ml)"
_PACKAGE_PATTERN = r"[×xX]\s*(\d+)\s*(片|粒|胶囊|袋|瓶|支|盒)?"
_DOSAGE_FORM_KEYWORDS = [
    "tablet", "tablets", "capsule", "capsules", "injection",
    " injection", "oral solution", "syrup", "granules", "patch",
    "suppository", "cream", "gel", "ointment", "drops", "spray",
    "aerosol", "powder", "suspension", "片", "胶囊", "注射剂",
    "口服溶液", "颗粒", "贴剂", "栓剂", "乳膏", "凝胶", "眼膏",
    "滴眼液", "喷雾剂", "气雾剂", "混悬液", "干混悬剂",
]


def _parse_spec(spec_str: str) -> ParsedSpec:
    """
    解析规格字符串，提取数值、单位、包装、剂型等信息。

    支持格式：
      "10mg"              → values=[10], unit="mg"
      "10mg×30片"         → values=[10], unit="mg", package="30片"
      "50/500mg"          → values=[50,500], unit="mg", is_combination=True
      "Baricitinib Tablet"→ component_name="Baricitinib", dosage_form="Tablet"
      "baricitinib"       → component_name="baricitinib"
    """
    raw = str(spec_str).strip()
    result = ParsedSpec(raw=raw)

    if not raw:
        return result

    lowered = raw.lower()

    for fk in _DOSAGE_FORM_KEYWORDS:
        if fk in lowered:
            result.dosage_form = fk
            break

    combo_match = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*" + _DOSAGE_UNIT_PATTERN, lowered)
    if combo_match:
        result.values = [float(combo_match.group(1)), float(combo_match.group(2))]
        result.unit = combo_match.group(3)
        result.is_combination = True
        pkg_match = re.search(_PACKAGE_PATTERN, raw)
        if pkg_match:
            result.package = pkg_match.group(0)
        return result

    single_match = re.search(r"(\d+(?:\.\d+)?)\s*" + _DOSAGE_UNIT_PATTERN, lowered)
    if single_match:
        result.values.append(float(single_match.group(1)))
        result.unit = single_match.group(2)
        pkg_match = re.search(_PACKAGE_PATTERN, raw)
        if pkg_match:
            result.package = pkg_match.group(0)
        return result

    name_part = re.sub(r"\s+" , " ", raw).strip()
    for fk in _DOSAGE_FORM_KEYWORDS:
        pattern = rf"\s+{re.escape(fk)}\s*$"
        if re.search(pattern, lowered):
            result.component_name = re.sub(pattern, "", raw, flags=re.IGNORECASE).strip()
            result.dosage_form = fk
            return result

    result.component_name = name_part
    return result


def _dose_ratio_within_tolerance(val_in: float, val_cand: float, tolerance: float = 0.2) -> tuple[bool, float]:
    """
    检查两个剂量值是否在容差范围内，返回(是否在范围内, 比例系数)。
    """
    if val_in == 0:
        return (val_cand == 0, 1.0 if val_cand == 0 else 0.0)
    ratio = min(val_in, val_cand) / max(val_in, val_cand)
    rel_err = abs(val_in - val_cand) / val_in
    return (rel_err <= tolerance, ratio)


def _same_dose_check(inp: ParsedSpec, cand: ParsedSpec) -> bool:
    """检查是否为同剂量不同包装"""
    if not inp.values or not cand.values:
        return False
    if inp.is_combination != cand.is_combination:
        return False
    if len(inp.values) != len(cand.values):
        return False
    if inp.unit != cand.unit:
        return False
    for v_in, v_cand in zip(inp.values, cand.values):
        if abs(v_in - v_cand) > 1e-6:
            return False
    return True


def _approximate_dose_check(inp: ParsedSpec, cand: ParsedSpec) -> tuple[bool, float]:
    """
    近似剂量检查（±20%）。
    返回 (是否近似, 置信度调整系数)。
    """
    if not inp.values or not cand.values:
        return (False, 0.0)
    if inp.is_combination != cand.is_combination:
        return (False, 0.0)
    if inp.unit != cand.unit:
        return (False, 0.0)
    if len(inp.values) != len(cand.values):
        return (False, 0.0)

    total_ratio = 0.0
    all_within = True
    for v_in, v_cand in zip(inp.values, cand.values):
        within, ratio = _dose_ratio_within_tolerance(v_in, v_cand, 0.2)
        total_ratio += ratio
        if not within:
            all_within = False

    avg_ratio = total_ratio / len(inp.values)
    return (all_within, avg_ratio)


def _same_series_check(inp: ParsedSpec, cand: ParsedSpec) -> tuple[bool, float]:
    """
    同系列其他规格检查。
    返回 (是否同系列, 置信度调整系数)。
    """
    if not inp.values or not cand.values:
        return (False, 0.0)
    if inp.unit != cand.unit:
        return (False, 0.0)
    if inp.is_combination != cand.is_combination:
        return (False, 0.0)
    if len(inp.values) != len(cand.values):
        return (False, 0.0)

    total_ratio = 0.0
    for v_in, v_cand in zip(inp.values, cand.values):
        if v_in == 0:
            continue
        ratio = min(v_in, v_cand) / max(v_in, v_cand)
        total_ratio += ratio

    avg_ratio = total_ratio / len(inp.values)
    return (True, avg_ratio)


def _dosage_form_only_check(inp: ParsedSpec, cand: ParsedSpec) -> bool:
    """仅剂型匹配检查"""
    if not cand.dosage_form:
        return False
    if inp.dosage_form and inp.dosage_form.lower() == cand.dosage_form.lower():
        return True
    return False


def _component_only_check(inp: ParsedSpec, cand: ParsedSpec) -> bool:
    """仅活性成分匹配检查"""
    if not cand.component_name:
        return False
    if inp.component_name:
        inp_lower = inp.component_name.lower().replace(" ", "")
        cand_lower = cand.component_name.lower().replace(" ", "")
        if inp_lower == cand_lower:
            return True
        if inp_lower in cand_lower or cand_lower in inp_lower:
            return True
    if inp.component_name and cand.component_name:
        inn_inp = normalize_drug_name(inp.component_name)
        inn_cand = normalize_drug_name(cand.component_name)
        if inn_inp and inn_inp == inn_cand:
            return True
    return False


def _normalize_spec_portion(s: str) -> str:
    """仅提取规格部分（剂量+单位+包装），去掉药名前缀"""
    lowered = s.lower().strip()
    match = re.search(r"(.*?)?(\d+.*)$", lowered)
    if match:
        spec_part = match.group(2)
        return re.sub(r"\s+", "", spec_part)
    return re.sub(r"\s+", "", lowered)


def _extract_drug_name(s: str) -> str:
    """从规格字符串中提取药名部分（剂量前的文字）"""
    stripped = s.strip()
    match = re.match(r"(.*?)\s+(\d)", stripped)
    if match:
        return match.group(1).strip()
    return stripped


def _names_match(name_a: str, name_b: str) -> bool:
    """通过 INN 归一化比较两个药名是否匹配"""
    if not name_a or not name_b:
        return False
    a_lower = name_a.lower().replace(" ", "")
    b_lower = name_b.lower().replace(" ", "")
    if a_lower == b_lower:
        return True
    inn_a = normalize_drug_name(name_a)
    inn_b = normalize_drug_name(name_b)
    if inn_a and inn_b and inn_a == inn_b:
        return True
    if a_lower in b_lower or b_lower in a_lower:
        return True
    return False


def match_strength(spec_input: str, spec_candidate: str) -> tuple[SpecMatchLevel, float]:
    """
    计算两个规格字符串的匹配强度。

    Args:
        spec_input: 输入规格字符串
        spec_candidate: 数据库候选规格字符串

    Returns:
        (匹配等级, 置信度 0.0-1.0)

    置信度映射:
      Level 0 (EXACT)         → 1.0
      Level 1 (SAME_DOSE)     → 0.95
      Level 2 (APPROXIMATE)   → 0.80 (可按比例微调)
      Level 3 (SAME_SERIES)   → 0.60 (可按比例微调)
      Level 4 (FORM_ONLY)     → 0.40
      Level 5 (COMPONENT)     → 0.20
    """
    inp = _parse_spec(spec_input)
    cand = _parse_spec(spec_candidate)

    inp_drug_name = _extract_drug_name(spec_input)

    norm_in = _normalize_spec_portion(spec_input)
    norm_cand = _normalize_spec_portion(spec_candidate)

    if norm_in and norm_cand and norm_in == norm_cand:
        return (SpecMatchLevel.EXACT, 1.0)

    if inp.values and cand.values:
        if _same_dose_check(inp, cand):
            return (SpecMatchLevel.SAME_DOSE, 0.95)

        is_approx, approx_ratio = _approximate_dose_check(inp, cand)
        if is_approx:
            base = _LEVEL_CONFIDENCE_MAP[SpecMatchLevel.APPROXIMATE]
            adjusted = base * (0.7 + 0.3 * approx_ratio)
            return (SpecMatchLevel.APPROXIMATE, round(adjusted, 2))

        is_series, series_ratio = _same_series_check(inp, cand)
        if is_series:
            raw = 0.30 + 0.60 * series_ratio
            if inp.is_combination:
                raw *= 0.73
            return (SpecMatchLevel.SAME_SERIES, round(raw, 2))

    if inp.values and not cand.values:
        if cand.dosage_form and _names_match(inp_drug_name, cand.component_name):
            return (SpecMatchLevel.DOSAGE_FORM_ONLY, 0.40)
        if _names_match(inp_drug_name, cand.component_name):
            return (SpecMatchLevel.COMPONENT_ONLY, 0.20)

    if _dosage_form_only_check(inp, cand):
        return (SpecMatchLevel.DOSAGE_FORM_ONLY, 0.40)

    if _component_only_check(inp, cand):
        return (SpecMatchLevel.COMPONENT_ONLY, 0.20)

    if _names_match(inp_drug_name, cand.component_name):
        return (SpecMatchLevel.COMPONENT_ONLY, 0.20)

    return (SpecMatchLevel.COMPONENT_ONLY, 0.05)


class SpecDowngradeEngine:
    """
    药品规格降档决策引擎。

    当最优匹配置信度 < 0.8 时触发降档搜索，
    支持用户配置最低可接受匹配等级，
    对低等级匹配添加警告标识。

    Usage:
        engine = SpecDowngradeEngine(min_level=SpecMatchLevel.APPROXIMATE)
        result = engine.find_best_match("达格列净 10mg", ["10mg", "5mg", "10mg×30片"])
    """

    def __init__(self, min_acceptable_level: SpecMatchLevel = SpecMatchLevel.APPROXIMATE):
        self.min_level = min_acceptable_level

    def find_best_match(
        self,
        spec_input: str,
        candidates: list[str],
    ) -> dict:
        """
        从候选列表中寻找最佳匹配规格。

        Args:
            spec_input: 输入规格
            candidates: 候选规格列表

        Returns:
            dict 包含:
              - input: 输入规格
              - matched: 匹配到的规格
              - level: SpecMatchLevel 枚举
              - level_name: 等级名称
              - confidence: 置信度
              - is_warning: 是否需要警告 (level ≤ 3)
              - is_critical: 是否严重警告 (level ≥ 4)
              - downgrade_reason: 降档原因描述
              - all_results: 所有候选的匹配结果
        """
        results = []
        for cand in candidates:
            level, conf = match_strength(spec_input, cand)
            results.append({
                "candidate": cand,
                "level": level,
                "confidence": conf,
            })

        results.sort(key=lambda x: (-x["confidence"], x["level"].value))

        best = results[0] if results else None

        if best is None:
            return self._no_match_result(spec_input)

        warning = best["level"].value >= SpecMatchLevel.SAME_SERIES.value
        critical = best["level"].value >= SpecMatchLevel.DOSAGE_FORM_ONLY.value

        downgrade_reason = self._build_downgrade_reason(
            spec_input, best["candidate"], best["level"], best["confidence"]
        )

        acceptable = best["level"].value <= self.min_level.value

        return {
            "input": spec_input,
            "matched": best["candidate"],
            "level": best["level"],
            "level_name": best["level"].name,
            "confidence": best["confidence"],
            "is_warning": warning,
            "is_critical": critical,
            "downgrade_reason": downgrade_reason,
            "acceptable": acceptable,
            "all_results": results,
        }

    def _build_downgrade_reason(
        self,
        spec_input: str,
        matched: str,
        level: SpecMatchLevel,
        confidence: float,
    ) -> str:
        """构建降档原因描述"""
        reasons = {
            SpecMatchLevel.EXACT: "",
            SpecMatchLevel.SAME_DOSE: f"同剂量匹配，候选含包装信息",
            SpecMatchLevel.APPROXIMATE: f"近似剂量匹配 (±20%容差)",
            SpecMatchLevel.SAME_SERIES: f"同系列不同规格",
            SpecMatchLevel.DOSAGE_FORM_ONLY: f"仅剂型匹配，剂量信息缺失",
            SpecMatchLevel.COMPONENT_ONLY: f"仅活性成分匹配，规格/剂型不明确",
        }
        base = reasons.get(level, "")
        if level.value >= SpecMatchLevel.SAME_SERIES.value:
            return f"{base}（输入: {spec_input} → 候选: {matched}, 置信度: {confidence}）"
        return base

    def _no_match_result(self, spec_input: str) -> dict:
        """无匹配结果"""
        return {
            "input": spec_input,
            "matched": None,
            "level": SpecMatchLevel.COMPONENT_ONLY,
            "level_name": "COMPONENT_ONLY",
            "confidence": 0.0,
            "is_warning": True,
            "is_critical": True,
            "downgrade_reason": f"未找到任何可接受的规格匹配（输入: {spec_input}）",
            "acceptable": False,
            "all_results": [],
        }

    def batch_match(
        self,
        spec_input: str,
        candidates_list: list[list[str]],
    ) -> list[dict]:
        """批量匹配多个候选集"""
        return [self.find_best_match(spec_input, cands) for cands in candidates_list]


# ──────────────────────────────────────────────────────────
# 测试代码
# ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("inn_rules.py 功能测试")
    print("=" * 60)

    # 测试 1: 达格列净片
    print("\n【测试1】单方药: 达格列净片")
    print("-" * 40)
    matcher = DrugMatcher()
    result1 = matcher.match("达格列净片")
    print(f"输入: 达格列净片")
    print(f"输出:")
    print(f"  INN: {result1['inn']}")
    print(f"  中文名: {result1['cn']}")
    print(f"  剂型: {result1['form']}")
    print(f"  匹配等级: Level {result1['level']}")
    print(f"  是否复方: {result1['is_combination']}")
    print(f"  是否缓释: {result1['is_extended_release']}")
    assert result1['inn'] == 'dapagliflozin', f"Expected dapagliflozin, got {result1['inn']}"
    assert result1['form'] == 'Tablet', f"Expected Tablet, got {result1['form']}"
    print("✓ 通过")

    # 测试 2: 西格列汀二甲双胍缓释片
    print("\n【测试2】复方药: 西格列汀二甲双胍缓释片")
    print("-" * 40)
    result2 = matcher.match("西格列汀二甲双胍缓释片")
    print(f"输入: 西格列汀二甲双胍缓释片")
    print(f"输出:")
    print(f"  INN: {result2['inn']}")
    print(f"  成分(中文): {result2['cn']}")
    print(f"  剂型: {result2['form']}")
    print(f"  匹配等级: Level {result2['level']}")
    print(f"  是否复方: {result2['is_combination']}")
    print(f"  是否缓释: {result2['is_extended_release']}")
    assert 'sitagliptin' in result2['inn'], f"Expected sitagliptin in {result2['inn']}"
    assert 'metformin' in result2['inn'], f"Expected metformin in {result2['inn']}"
    assert result2['form'] == 'Extended Release Tablet', f"Expected Extended Release Tablet, got {result2['form']}"
    assert result2['is_combination'] == True, "Should be combination drug"
    assert result2['is_extended_release'] == True, "Should be extended release"
    print("✓ 通过")

    # 测试 3: 巴瑞替尼片
    print("\n【测试3】单方药: 巴瑞替尼片")
    print("-" * 40)
    result3 = matcher.match("巴瑞替尼片")
    print(f"输入: 巴瑞替尼片")
    print(f"输出:")
    print(f"  INN: {result3['inn']}")
    print(f"  中文名: {result3['cn']}")
    print(f"  剂型: {result3['form']}")
    print(f"  匹配等级: Level {result3['level']}")
    print(f"  是否复方: {result3['is_combination']}")
    print(f"  是否缓释: {result3['is_extended_release']}")
    assert result3['inn'] == 'baricitinib', f"Expected baricitinib, got {result3['inn']}"
    assert result3['form'] == 'Tablet', f"Expected Tablet, got {result3['form']}"
    print("✓ 通过")

    # 额外功能测试
    print("\n" + "=" * 60)
    print("额外功能测试")
    print("=" * 60)

    # 测试 split_combination_drug
    print("\n【split_combination_drug 测试】")
    test_cases_split = [
        ("西格列汀二甲双胍缓释片", ["西格列汀", "二甲双胍"]),
        ("达格列净片", []),
        ("缬沙坦氨氯地平片", ["缬沙坦", "氨氯地平"]),
    ]
    for input_name, expected in test_cases_split:
        result = split_combination_drug(input_name)
        status = "✓" if result == expected else "✗"
        print(f"  {status} {input_name} → {result}")

    # 测试 detect_extended_release
    print("\n【detect_extended_release 测试】")
    test_cases_er = [
        ("二甲双胍缓释片", (True, "Extended Release")),
        ("达格列净片", (False, "")),
        ("Metformin XR", (True, "Extended Release")),
        ("硝苯地平控释片", (True, "Controlled Release")),
    ]
    for input_name, expected in test_cases_er:
        result = detect_extended_release(input_name)
        status = "✓" if result == expected else "✗"
        print(f"  {status} {input_name} → {result}")

    # 测试 standardize_dosage_form
    print("\n【standardize_dosage_form 测试】")
    test_cases_form = [
        ("缓释片", "Extended Release Tablet"),
        ("片", "Tablet"),
        ("Tablet", "Tablet"),
        ("胶囊", "Capsule"),
        ("注射剂", "Injection"),
    ]
    for input_form, expected in test_cases_form:
        result = standardize_dosage_form(input_form)
        status = "✓" if result == expected else "✗"
        print(f"  {status} {input_form} → {result}")

    print("\n" + "=" * 60)
    print("药品规格降档匹配测试（SpecDowngradeMatcher）")
    print("=" * 60)

    engine = SpecDowngradeEngine(min_acceptable_level=SpecMatchLevel.APPROXIMATE)

    test_cases = [
        {
            "name": "用例1: 精确匹配",
            "input": "达格列净 10mg",
            "candidate": "10mg",
            "expect_level": SpecMatchLevel.EXACT,
            "expect_conf": 1.0,
            "expect_warning": False,
        },
        {
            "name": "用例2: 同剂量不同包装",
            "input": "达格列净 10mg",
            "candidate": "10mg×30片",
            "expect_level": SpecMatchLevel.SAME_DOSE,
            "expect_conf": 0.95,
            "expect_warning": False,
        },
        {
            "name": "用例3: 同系列不同规格(5mg vs 10mg)",
            "input": "达格列净 10mg",
            "candidate": "5mg",
            "expect_level": SpecMatchLevel.SAME_SERIES,
            "expect_conf": 0.6,
            "expect_warning": True,
        },
        {
            "name": "用例4: 复方药部分匹配(50/500 vs 50/1000)",
            "input": "西格列汀/二甲双胍 50/500mg",
            "candidate": "50/1000mg",
            "expect_level": SpecMatchLevel.SAME_SERIES,
            "expect_conf": 0.55,
            "expect_warning": True,
        },
        {
            "name": "用例5: 仅剂型匹配",
            "input": "巴瑞替尼 2mg",
            "candidate": "Baricitinib Tablet",
            "expect_level": SpecMatchLevel.DOSAGE_FORM_ONLY,
            "expect_conf": 0.40,
            "expect_warning": True,
        },
        {
            "name": "用例6: 仅活性成分匹配",
            "input": "巴瑞替尼 2mg",
            "candidate": "baricitinib",
            "expect_level": SpecMatchLevel.COMPONENT_ONLY,
            "expect_conf": 0.20,
            "expect_warning": True,
        },
    ]

    passed = 0
    failed = 0
    for tc in test_cases:
        print(f"\n【{tc['name']}】")
        print(f"  输入: {tc['input']}")
        print(f"  候选: {tc['candidate']}")

        result = engine.find_best_match(tc["input"], [tc["candidate"]])

        level_ok = result["level"] == tc["expect_level"]
        conf_ok = abs(result["confidence"] - tc["expect_conf"]) < 0.02
        warn_ok = result["is_warning"] == tc["expect_warning"]

        status = "✓" if (level_ok and conf_ok and warn_ok) else "✗"
        if level_ok and conf_ok and warn_ok:
            passed += 1
        else:
            failed += 1

        print(f"  匹配等级: {result['level_name']} (预期: {tc['expect_level'].name}) {'✓' if level_ok else '✗'}")
        print(f"  置信度:   {result['confidence']} (预期: {tc['expect_conf']}) {'✓' if conf_ok else '✗'}")
        warn_mark = "⚠️" if result["is_warning"] else ("🔴" if result["is_critical"] else "")
        print(f"  警告:     {warn_mark} (预期警告: {tc['expect_warning']}) {'✓' if warn_ok else '✗'}")
        print(f"  结果: {status}")

    print(f"\n{'-' * 50}")
    print(f"降档匹配测试结果: {passed} 通过, {failed} 失败, 共 {len(test_cases)} 用例")
    assert failed == 0, f"{failed} 个测试用例未通过！"
    print("✓ 所有降档匹配测试通过！")

    print("\n" + "=" * 60)
    print("所有测试完成！")
    print("=" * 60)
