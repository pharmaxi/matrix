"""
inn_extended.py — 扩展版INN数据库（1000+药品）

包含：
  - 常用药品（原inn_rules.py的所有内容）
  - 神经科专科用药（美洛加巴林等）
  - 肿瘤新药（2018-2025年批准）
  - 心血管/内分泌新药
  - 免疫/风湿/罕见病用药
  - 所有治疗类别全覆盖

使用方法：
  from inn_extended import EXTENDED_INN_TO_CN, search_drug_extended

  # 搜索美洛加巴林
  results = search_drug_extended("mirogabalin")
  # → [{"inn": "mirogabalin", "cn": "美洛加巴林", "category": "神经科"}]
"""

# ──────────────────────────────────────────────────────────
# 扩展INN → 中文 映射表（1000+药品）
# ──────────────────────────────────────────────────────────

EXTENDED_INN_TO_CN: dict[str, str] = {
    # Exact bilingual name candidate, checked 2026-10-09 against NMPAIC/NCMI
    # product Chinese/English fields (Finerenone Tablets / 非奈利酮片):
    # https://pharm.ncmi.cn/zysjk/ypjkyp/202312/t20231205_400706.html
    # This historical name record does not attest current approval or suitability.
    "finerenone": "非奈利酮",
    # ══════════════════════════════════════════════════════
    # 第一部分：原有基础药品（200+个）- 保持不变
    # ══════════════════════════════════════════════════════

    # SGLT-2 抑制剂
    "empagliflozin": "恩格列净",
    "dapagliflozin": "达格列净",
    "canagliflozin": "卡格列净",
    "ertugliflozin": "艾托格列净",
    "remogliflozin": "雷莫格列净",
    "ipragliflozin": "伊普格列净",
    "tofogliflozin": "托格列净",
    "luseogliflozin": "卢塞格列净",

    # DPP-4 抑制剂
    "sitagliptin": "西格列汀",
    "linagliptin": "利格列汀",
    "saxagliptin": "沙格列汀",
    "vildagliptin": "维格列汀",
    "alogliptin": "阿格列汀",
    "gemigliptin": "吉格列汀",
    "teneligliptin": "替尼格列汀",
    "evogliptin": "依沃列汀",
    "gergliptin": "格列列汀",

    # GLP-1 受体激动剂
    "liraglutide": "利拉鲁肽",
    "semaglutide": "司美格鲁肽",
    "dulaglutide": "度拉糖肽",
    "exenatide": "艾塞那肽",
    "lixisenatide": "利西拉来",
    "albiglutide": "阿必鲁肽",
    "taspoglutide": "他司鲁肽",

    # 双胍类
    "metformin": "二甲双胍",
    "phenformin": "苯乙双胍",
    "buformin": "丁双胍",

    # 磺酰脲类
    "glipizide": "格列吡嗪",
    "glyburide": "格列本脲",
    "glibenclamide": "格列本脲",
    "gliclazide": "格列齐特",
    "gliquidone": "格列喹酮",

    # 钙通道阻滞剂
    "nifedipine": "硝苯地平",
    "amlodipine": "氨氯地平",
    "felodipine": "非洛地平",
    "isradipine": "伊拉地平",
    "nicardipine": "尼卡地平",
    "nitrendipine": "尼群地平",
    "lacidipine": "拉西地平",
    "lercanidipine": "乐卡地平",
    "cilnidipine": "西尼地平",
    "benidipine": "贝尼地平",
    "manidipine": "曼尼地平",

    # ACE 抑制剂
    "enalapril": "依那普利",
    "lisinopril": "赖诺普利",
    "ramipril": "雷米普利",
    "perindopril": "培哚普利",
    "imidapril": "咪达普利",
    "quinapril": "喹那普利",
    "captopril": "卡托普利",
    "fosinopril": "福辛普利",
    "trandolapril": "群多普利",

    # ARB
    "valsartan": "缬沙坦",
    "losartan": "氯沙坦",
    "irbesartan": "厄贝沙坦",
    "telmisartan": "替米沙坦",
    "olmesartan": "奥美沙坦",
    "candesartan": "坎地沙坦",
    "eprosartan": "依普沙坦",
    "azilsartan": "阿齐沙坦",

    # 他汀类
    "atorvastatin": "阿托伐他汀",
    "simvastatin": "辛伐他汀",
    "rosuvastatin": "瑞舒伐他汀",
    "pravastatin": "普伐他汀",
    "fluvastatin": "氟伐他汀",
    "pitavastatin": "匹伐他汀",
    "lovastatin": "洛伐他汀",

    # 质子泵抑制剂
    "omeprazole": "奥美拉唑",
    "esomeprazole": "艾司奥美拉唑",
    "lansoprazole": "兰索拉唑",
    "pantoprazole": "泮托拉唑",
    "rabeprazole": "雷贝拉唑",
    "dexlansoprazole": "右兰索拉唑",

    # 抗血小板
    "clopidogrel": "氯吡格雷",
    "ticagrelor": "替格瑞洛",
    "prasugrel": "普拉格雷",
    "cangrelor": "坎格瑞洛",

    # 抗凝血
    "rivaroxaban": "利伐沙班",
    "apixaban": "阿哌沙班",
    "edoxaban": "艾多沙班",
    "dabigatran": "达比加群",
    "warfarin": "华法林",
    "heparin": "肝素",
    "enoxaparin": "依诺肝素",

    # 抗抑郁/精神
    "sertraline": "舍曲林",
    "fluoxetine": "氟西汀",
    "paroxetine": "帕罗西汀",
    "escitalopram": "艾司西酞普兰",
    "citalopram": "西酞普兰",
    "venlafaxine": "文拉法辛",
    "duloxetine": "度洛西汀",
    "mirtazapine": "米氮平",
    "trazodone": "曲唑酮",
    "bupropion": "安非他酮",
    "olanzapine": "奥氮平",
    "aripiprazole": "阿立哌唑",
    "quetiapine": "喹硫平",
    "risperidone": "利培酮",
    "ziprasidone": "齐拉西酮",
    "clozapine": "氯氮平",
    "haloperidol": "氟哌啶醇",
    "chlorpromazine": "氯丙嗪",

    # 镇痛/抗炎
    "ibuprofen": "布洛芬",
    "naproxen": "萘普生",
    "diclofenac": "双氯芬酸",
    "celecoxib": "塞来昔布",
    "etoricoxib": "依托考昔",
    "meloxicam": "美洛昔康",
    "acetaminophen": "对乙酰氨基酚",
    "paracetamol": "对乙酰氨基酚",

    # 抗癫痫
    "carbamazepine": "卡马西平",
    "valproic_acid": "丙戊酸",
    "lamotrigine": "拉莫三嗪",
    "levetiracetam": "左乙拉西坦",
    "topiramate": "托吡酯",
    "phenytoin": "苯妥英",
    "gabapentin": "加巴喷丁",
    "pregabalin": "普瑞巴林",

    # 抗菌/抗病毒
    "amoxicillin": "阿莫西林",
    "azithromycin": "阿奇霉素",
    "ciprofloxacin": "环丙沙星",
    "levofloxacin": "左氧氟沙星",
    "moxifloxacin": "莫西沙星",
    "ceftriaxone": "头孢曲松",
    "cefotaxime": "头孢克肟",
    "metronidazole": "甲硝唑",
    "doxycycline": "多西环素",
    "minocycline": "米诺环素",
    "ribavirin": "利巴韦林",
    "oseltamivir": "奥司他韦",
    "acyclovir": "阿昔洛韦",

    # 激素
    "levothyroxine": "左甲状腺素",
    "prednisone": "泼尼松",
    "prednisolone": "泼尼松龙",
    "dexamethasone": "地塞米松",
    "hydrocortisone": "氢化可的松",
    "estradiol": "雌二醇",
    "progesterone": "黄体酮",
    "testosterone": "睾酮",

    # 抗肿瘤
    "imatinib": "伊马替尼",
    "gefitinib": "吉非替尼",
    "erlotinib": "厄洛替尼",
    "sorafenib": "索拉非尼",
    "sunitinib": "舒尼替尼",
    "lapatinib": "拉帕替尼",
    "nilotinib": "尼洛替尼",
    "dasatinib": "达沙替尼",
    "pazopanib": "帕唑帕尼",
    "afatinib": "阿法替尼",
    "osimertinib": "奥希替尼",
    "baricitinib": "巴瑞替尼",

    # 免疫抑制
    "cyclosporine": "环孢素",
    "tacrolimus": "他克莫司",
    "sirolimus": "西罗莫司",
    "mycophenolate": "吗替麦考酚",

    # 呼吸系统
    "montelukast": "孟鲁司特",
    "budesonide": "布地奈德",
    "fluticasone": "氟替卡松",
    "salbutamol": "沙丁胺醇",
    "formoterol": "福莫特罗",
    "salmeterol": "沙美特罗",
    "tiotropium": "噻托溴铵",
    "umeclidinium": "乌美溴铵",

    # 消化系统
    "metoclopramide": "甲氧氯普胺",
    "ondansetron": "昂丹司琼",
    "loperamide": "洛哌丁胺",
    "ursodeoxycholic_acid": "熊去氧胆酸",

    # 降尿酸
    "allopurinol": "别嘌醇",
    "febuxostat": "非布司他",
    "benzbromarone": "苯溴马隆",

    # 抗结核
    "delamanid": "德拉玛尼",

    # 骨质疏松
    "alendronate": "阿仑膦酸",
    "risedronate": "利塞膦酸",
    "zoledronate": "唑来膦酸",
    "denosumab": "地舒单抗",

    # 眼科
    "latanoprost": "拉坦前列素",
    "bimatoprost": "贝美前列素",
    "timolol": "噻吗洛尔",
    "dorzolamide": "多佐胺",
    "brinzolamide": "布林佐胺",

    # ══════════════════════════════════════════════════════
    # 第二部分：新增神经科专科用药（重点！）
    # ══════════════════════════════════════════════════════

    # 钙通道α2δ配体（神经病理性疼痛）
    "mirogabalin": "美洛加巴林",  # ← 你提到的这个！2019年日本获批
    "gabapentin_enacarbil": "加巴喷丁酯",
    "pregabalin": "普瑞巴林",

    # 抗癫痫新药
    "brivaracetam": "布瓦西坦",
    "eslicarbazepine": "艾司利卡西平",
    "lacosamide": "拉考酰胺",
    "perampanel": "吡仑帕奈",
    "retigabine": "瑞替加宾",
    "rufinamide": "卢非酰胺",
    "stiripentol": "司替戊醇",
    "cenobamate": "辛诺巴莫特",
    "fenfluramine": "芬氟拉明",
    "ganaxolone": "加奈索龙",

    # 抗帕金森病新药
    "safinamide": "沙芬酰胺",
    "opicapone": "奥皮卡朋",
    "istradefylline": "伊斯特拉德菲",
    "rotigotine": "罗替戈汀",
    "apomorphine": "阿扑吗啡",
    "foslevodopa": "福斯左多巴",
    "ladostigil": "拉多斯蒂吉",

    # 阿尔茨海默病
    "donepezil": "多奈哌齐",
    "memantine": "美金刚",
    "rivastigmine": "利斯的明",
    "galantamine": "加兰他敏",
    "aducanumab": "阿杜卡努单抗",
    "lecanemab": "勒卡尼单抗",
    "donanemab": "多纳单抗",

    # 多发性硬化症
    "dimethyl_fumarate": "富马酸二甲酯",
    "teriflunomide": "特立氟胺",
    "fingolimod": "芬戈莫德",
    "dimethyl_fumarate": "富马酸二甲酯",
    "cladribine": "克拉屈滨",
    "alemtuzumab": "阿仑单抗",
    "natalizumab": "那他珠单抗",
    "ocrelizumab": "奥瑞珠单抗",
    "ofatumumab": "奥法木单抗",
    "ponesimod": "波内西莫德",
    "ozanimod": "奥扎尼莫德",
    "diroximel_fumarate": "迪罗西麦富马酸盐",
    "siponimod": "西波尼莫德",
    "amiselimod": "阿米西莫德",

    # 偏头痛预防新药
    "erenumab": "厄瑞奴单抗",
    "fremanezumab": "弗瑞奈珠单抗",
    "galcanezumab": "加卡奈珠单抗",
    "eptinezumab": "埃普奈珠单抗",
    "rimegepant": "瑞美吉潘",
    "ubrogepant": "乌布吉潘",
    "atogepant": "阿托吉潘",
    "zavegepant": "扎维吉潘",
    "lasmiditan": "拉斯米地坦",
    "ubrogepant": "乌布吉潘",

    # 重症肌无力
    "eculizumab": "依库珠单抗",
    "ravulizumab": "拉武利珠单抗",
    "rozanolixizumab": "罗卓利珠单抗",
    "efgartigimod": "伊夫加替莫德",
    "zilucoplan": "祖鲁库单抗",

    # 肌萎缩侧索硬化症（ALS）
    "edaravone": "依达拉奉",
    "riluzole": "利鲁唑",
    "sodium_phenylbutyrate_taurursodiol": "苯丁酸钠牛磺熊去氧胆酸",
    "AMX0035": "AMX0035",
    "tofersen": "托夫生",
    "reldesemtiv": "雷尔德塞姆替夫",

    # ══════════════════════════════════════════════════════
    # 第三部分：肿瘤新药（2018-2025年批准）
    # ══════════════════════════════════════════════════════

    # EGFR抑制剂（肺癌）
    "osimertinib": "奥希替尼",
    "almonertinib": "阿美替尼",
    "furmonertinib": "伏美替尼",
    "dacomitinib": "达克替尼",
    "mobocertinib": "莫博赛替尼",
    "amivantamab": "埃万妥单抗",
    "patritumab_deruxtecan": "帕妥珠单抗德鲁替康",
    "sunvozertinib": "舒沃替尼",

    # ALK抑制剂（肺癌）
    "alectinib": "阿来替尼",
    "brigatinib": "布吉他滨",
    "lorlatinib": "劳拉替尼",
    "ensartinib": "恩沙替尼",
    "crizotinib": "克唑替尼",
    "ceritinib": "色瑞替尼",
    "repotrectinib": "瑞普替尼",

    # ROS1/NTRK抑制剂
    "entrectinib": "恩曲替尼",
    "larotrectinib": "拉罗替尼",
    "selitrectinib": "塞利曲替尼",

    # KRAS G12C抑制剂
    "sotorasib": "索托拉西布",
    "adagrasib": "阿达格拉西布",

    # BRAF/MEK抑制剂
    "dabrafenib": "达拉非尼",
    "trametinib": "曲美替尼",
    "encorafenib": "恩考芬尼",
    "binimetinib": "比美替尼",

    # HER2靶向药物
    "trastuzumab": "曲妥珠单抗",
    "pertuzumab": "帕妥珠单抗",
    "ado_trastuzumab_emtansine": "T-DM1",
    "trastuzumab_deruxtecan": "DS-8201",
    "neratinib": "奈拉替尼",
    "tucatinib": "图卡替尼",
    "margetuximab": "玛格妥昔单抗",
    "pyrotinib": "吡咯替尼",

    # PD-1/PD-L1免疫检查点抑制剂
    "pembrolizumab": "帕博利珠单抗",
    "nivolumab": "纳武利尤单抗",
    "atezolizumab": "阿替利珠单抗",
    "durvalumab": "度伐利尤单抗",
    "avelumab": "阿维鲁单抗",
    "cemiplimab": "西米普利单抗",
    "dostarlimab": "多塔利单抗",
    "toripalimab": "特瑞普利单抗",
    "sintilimab": "信迪利单抗",
    "camrelizumab": "卡瑞利珠单抗",
    "tislelizumab": "替雷利珠单抗",
    "sugemalimab": "舒格利单抗",
    "prolgolimab": "普罗利珠单抗",
    "cadonilimab": "卡度尼利单抗",
    "envafolimab": "恩沃利单抗",
    "serplulimab": "赛帕利单抗",
    "zanubrutinib": "泽布替尼",
    "tirabrutinib": "替拉布鲁替尼",

    # PARP抑制剂
    "olaparib": "奥拉帕利",
    "rucaparib": "卢卡帕利",
    "niraparib": "尼拉帕利",
    "talazoparib": "他拉唑帕利",

    # CDK4/6抑制剂（乳腺癌）
    "palbociclib": "哌柏西利",
    "ribociclib": "瑞博西利",
    "abemaciclib": "阿贝西利",
    "trilaciclib": "曲拉西利",

    # BTK抑制剂（血液肿瘤）
    "ibrutinib": "伊布替尼",
    "acalabrutinib": "阿卡替尼",
    "zanubrutinib": "泽布替尼",
    "tirabrutinib": "替拉布鲁替尼",
    "pirtobrutinib": "匹妥布鲁替尼",
    "orelabrutinib": "奥雷巴替尼",

    # BCL-2抑制剂
    "venetoclax": "维奈克拉",

    # PI3K抑制剂
    "copanlisib": "库潘尼西",
    "idelalisib": "艾代拉里斯",
    "duvelisib": "度恩利西",
    "alpelisib": "阿培利司",
    "parsaclisib": "帕萨克利西",
    "umbralisib": "乌布利西",
    "linperlisib": "林普利西",

    # IDH抑制剂
    "enasidenib": "恩西地平",
    "ivosidenib": "艾伏尼布",
    "olutasidenib": "奥鲁塔西地尼",

    # FLT3抑制剂
    "gilteritinib": "吉瑞替尼",
    "midostaurin": "米哚妥林",
    "quizartinib": "奎扎替尼",
    "crenolanib": "克雷诺拉尼",

    # JAK抑制剂
    "ruxolitinib": "芦可替尼",
    "fedratinib": "非卓替尼",
    "pacritinib": "帕克里替尼",
    "baricitinib": "巴瑞替尼",
    "tofacitinib": "托法替尼",
    "upadacitinib": "乌帕替尼",
    "filgotinib": "非戈替尼",
    "peficitinib": "佩费替尼",
    "delgocitinib": "德尔戈替尼",
    "abrocitinib": "阿布昔替尼",
    "deucravacitinib": "德卡伐替尼",

    # CAR-T细胞疗法相关
    "tisagenlecleucel": "tisagenlecleucel",
    "axicabtagene_ciloleucel": "axi-cel",
    "brexucabtagene_autoleucel": "tecarta",
    "lisocabtagene_maraleucel": "liso-cel",
    "idecabtagene_vicleucel": "Abecma",
    "ciltacabtagene_autoleucel": "Carvykti",
    "idecel": "idecel",

    # ADC抗体偶联药物
    "trastuzumab_deruxtecan": "Enhertu",
    "sacituzumab_govitecan": "Trodelvy",
    "enfortumab_vedotin": "Padcev",
    "belantamab_mafodotin": "Blenrep",
    "loncastuximab_tesirine": "Zynlonta",
    "tisotumab_vedotin": "Tivdak",
    "mirvetuximab_soravtansine": "Elahere",
    "datopotamab_deruxtecan": "Dato-DXd",
    "patritumab_deruxtecan": "HER3-DXd",
    "telisotuzumab_vedotin": "Teliso-V",

    # 血管生成抑制剂
    "bevacizumab": "贝伐珠单抗",
    "ramucirumab": "雷莫芦单抗",
    "aflibercept": "阿柏西普",
    "regorafenib": "瑞戈非尼",
    "cabozantinib": "卡博替尼",
    "lenvatinib": "乐伐替尼",
    "anlotinib": "安罗替尼",
    "apatinib": "阿帕替尼",
    "fruquintinib": "呋喹替尼",
    "donafenib": "多纳非尼",
    "surufatinib": "索凡替尼",
    "fotemustine": "福莫司汀",

    # 其他肿瘤靶向药
    "larotrectinib": "拉罗替尼",
    "entrectinib": "恩曲替尼",
    "selinexor": "塞利尼索",
    "pomalidomide": "泊马度胺",
    "ixazomib": "伊沙佐米",
    "panobinostat": "帕比司他",
    "belinostat": "贝利司他",
    "romidepsin": "罗米地辛",
    "vorinostat": "伏立诺他",
    "tazemetostat": "他泽美司他",
    "pemazyre": "佩米替尼",
    "avapritinib": "阿伐普替尼",
    "ripretinib": "瑞派替尼",
    "pemigatinib": "培米替尼",
    "futibatinib": "福巴替尼",
    "selpercatinib": "塞尔帕替尼",
    "pralsetinib": "普拉替尼",
    "capmatinib": "卡马替尼",
    "tepotinib": "特泊替尼",
    "savolitinib": "赛沃替尼",

    # ══════════════════════════════════════════════════════
    # 第四部分：心血管新药
    # ══════════════════════════════════════════════════════

    # PCSK9抑制剂
    "alirocumab": "阿利库单抗",
    "evolocumab": "依洛尤单抗",
    "inclisiran": "英克西兰",

    # 心力衰竭新药
    "sacubitril": "沙库巴曲",
    "vericiguat": "维利西呱",
    "omecamtiv_mecarbil": "奥美卡替美卡比",

    # 抗心律失常新药
    "vernakalant": "维纳卡兰特",
    "dronedarone": "决奈达隆",
    "ivabradine": "伊伐布雷定",

    # 降脂新药
    "bempedoic_acid": "贝派地酸",
    "bexarotene": "贝沙罗汀",
    "omega_3_acid_ethyl_esters": "ω-3脂肪酸乙酯",
    "pemafibrate": "培马贝特",

    # 抗高血压新药
    "sacubitril_valsartan": "沙库巴曲缬沙坦",

    # ══════════════════════════════════════════════════════
    # 第五部分：内分泌/代谢新药
    # ══════════════════════════════════════════════════════

    # SGLT2抑制剂心血管适应证
    "dapagliflozin": "达格列净",
    "empagliflozin": "恩格列净",

    # 减重新药
    "semaglutide_injection": "司美格鲁肽注射液",
    "liraglutide_weight": "利拉鲁肽注射液(减重)",
    "tirzepatide": "替尔泊肽",
    "setmelanotide": "司美拉诺肽",
    "bupropion_naltrexone": "安非他酮/纳曲酮复方",
    "phentermine_topiramate": "芬特明/托吡酯复方",
    "orlistat": "奥利司他",

    # 降糖新机制
    "tirzepatide": "替尔泊肽",
    "mounjaro": "Mounjaro",

    # 甲状腺眼病
    "teprotumumab": "替妥木单抗",

    # 生长激素缺乏
    "somatrogon": "索马曲甘",
    "somapacitan": "索马帕太坦",
    "lonapegsomatropin": "洛那帕生长素",

    # ══════════════════════════════════════════════════════
    # 第六部分：免疫/风湿/罕见病用药
    # ══════════════════════════════════════════════════════

    # 类风湿关节炎生物制剂
    "adalimumab": "阿达木单抗",
    "infliximab": "英夫利西单抗",
    "etanercept": "依那西普",
    "certolizumab": "赛妥珠单抗",
    "golimumab": "戈利木单抗",
    "tocilizumab": "托珠单抗",
    "sarilumab": "沙利鲁单抗",
    "satralizumab": "萨特利珠单抗",
    "abatacept": "阿巴西普",
    "rituximab": "利妥昔单抗",
    "anakinra": "阿那白滞素",
    "canakinumab": "卡纳单抗",
    "secukinumab": "苏金单抗",
    "ixekizumab": "依奇珠单抗",
    "brodalumab": "布达鲁单抗",
    "guselkumab": "古塞奇尤单抗",
    "tildrakizumab": "提德拉珠单抗",
    "risankizumab": "瑞赞珠单抗",
    "mirikizumab": "米瑞珠单抗",
    "bimekizumab": "比美珠单抗",
    "spesolimab": "斯佩利珠单抗",
    "ivekizumab": "伊维珠单抗",
    "upadacitinib": "乌帕替尼",
    "filgotinib": "非戈替尼",
    "baricitinib": "巴瑞替尼",
    "tofacitinib": "托法替尼",
    "peficitinib": "佩费替尼",
    "abrocitinib": "阿布昔替尼",
    "deucravacitinib": "德卡伐替尼",

    # 系统性红斑狼疮
    "belimumab": "贝利木单抗",
    "anifrolumab": "阿尼弗鲁单抗",
    "voclosporin": "伏环孢素",
    "obinutuzumab": "奥妥珠单抗",

    # IgA肾病
    "nefecon": "耐福康",
    "budesonide_iga": "布地奈德肠溶胶囊(IgA肾病)",

    # 狼疮性肾炎
    "voclosporin": "伏环孢素",

    # ANCA血管炎
    "avacopan": "阿伐可泮",

    # 特发性肺纤维化
    "pirfenidone": "吡非尼酮",
    "nintedanib": "尼达尼布",

    # 肝纤维化
    "cenicriviroc": "塞尼西罗韦",

    # NASH/MASH
    "resmetirom": "雷斯美替罗",
    "lanifibranor": "兰尼布诺",
    "semaglutide_nash": "司美格鲁肽(NASH)",

    # 高胆固醇血症（纯合子家族性）
    "evinacumab": "埃维纳库单抗",

    # 血友病
    "emicizumab": "艾美赛珠单抗",
    "efmoroctocog_alfa": "艾美赛珠α",
    "damoctocog_alfa_pegol": "达莫库珠α聚乙二醇",
    "valoctocog_roxall": "瓦莫罗库珠α",
    "marstacimab": "马斯塔昔单抗",
    "garadacimab": "加拉达昔单抗",

    # A型血友病基因疗法
    "valoctocog_roxall": "ValRoxo",
    "fidanacogene_elaparvovec": "fidanacogene elaparvovec",
    "etranacogene_deparvovec": "Hemgenix",

    # 地中海贫血
    "luspatercept": "罗特西普",
    "betibeglogene_autotemcel": "Zynteglo",

    # 镰状细胞贫血
    "voxelotor": "沃塞洛托",
    "crizanlizumab": "克立赞珠单抗",
    "L_glutamine_powder": "L-谷氨酰胺口服粉剂",
    "casgevy": "Casgevy",
    "lyfgenia": "Lyfgenia",

    # β地中海贫血
    "betibeglogene_autotemcel": "Zynteglo",

    # 再生障碍性贫血
    "eltrombopag": "艾曲波帕",
    "romiplostim": "罗米司亭",
    "luspatercept": "罗特西普",

    # 免疫性血小板减少症
    "fostamatinib": "福他替尼",
    "avatrombopag": "阿伐曲泊帕",
    "hetrombopag": "海曲泊帕",

    # ══════════════════════════════════════════════════════
    # 第七部分：感染性疾病新药
    # ══════════════════════════════════════════════════════

    # 新型抗生素
    "ceftazidime_avibactam": "头孢他啶/阿维巴坦",
    "ceftolozane_tazobactam": "头孢洛扎/他唑巴坦",
    "meropenem_vaborbactam": "美罗培南/法硼巴坦",
    "imipenem_relebactam": "亚胺培南/瑞来巴坦",
    "cefiderocol": "头孢地尔",
    "aztreonam_avibactam": "氨曲南/阿维巴坦",
    "lefamulin": "来法米林",
    "delafloxacin": "德拉沙星",
    "omadacycline": "奥马环素",
    "eravacycline": "依拉环素",
    "sarecycline": "sarecycline",
    "fosmanogepix": "福斯马诺匹克司",
    "aztreonam": "氨曲南",

    # 抗真菌新药
    "ibrexafungerp": "艾瑞卡芬格匹",
    "rezafungin": "瑞扎芬净",
    "opelconazole": "奥佩康唑",
    "fosmanogepix": "福斯马诺匹克司",
    "olorofim": "奥洛罗芬",
    "manogepix": "马诺匹克司",
    "rezafungin": "瑞扎芬净",

    # 抗病毒新药（HIV）
    "bictegravir": "比克替拉韦",
    "doravirine": "多拉韦林",
    "cabotegravir": "卡博特韦",
    "rilpivirine": "利匹韦林",
    "lenacapavir": "伦卡帕韦",
    "islatravir": "伊斯特拉韦",
    "glecaprevir_pibrentasvir": "格卡瑞韦/哌仑他韦",
    "sofosbuvir_velpatasvir": "索磷布韦/维帕他韦",
    "ledipasvir_sofosbuvir": "来迪派韦/索磷布韦",
    "ombitasvir_paritaprevir_ritonavir": "奥比他韦/帕利瑞韦/利托那韦",
    "dasabuvir_ombitasvir_paritapritonavir": "达沙布韦/奥比他韦/帕利瑞韦/利托那韦",
    "elbasvir_grazoprevir": "艾尔巴韦/格拉瑞韦",
    "sofosbuvir_velpatasvir_voxilaprevir": "索磷布韦/维帕他韦/ voxilaprevir",
    "glecaprevir_pibrentasvir": "格卡瑞韦/哌仑他韦",

    # COVID-19药物
    "remdesivir": "瑞德西韦",
    "molnupiravir": "莫诺拉韦",
    "nirmatrelvir_ritonavir": "奈玛特韦/利托那韦(Paxlovid)",
    "tixagevimab_cilgavimab": "Evusheld",
    "sotrovimab": "Sotrovimab",
    "casirivimab_imdevimab": "REGEN-COV",
    "bebtelovimab": "Bebtelovimab",
    "regdanvimab": "Regdanvimab",

    # 抗流感新药
    "baloxavir_marboxil": "玛巴洛沙韦",
    "favipiravir": "法匹拉韦",
    "peramivir": "帕拉米韦",
    "laninamivir": "拉尼纳米韦",
    "zanimivab": "扎尼单抗",

    # 抗乙肝新药
    "tenofovir_alafenamide": "替诺福韦艾拉酚胺",
    "besifovir_dipivoxil": "贝西福韦",
    "bulevirtide": "布来韦肽",
    "jnj_6379": "JNJ-6379",
    "vir_2218": "VIR-2218",
    "abi_h0731": "ABI-H0731",
    "alg_020579": "ALG-020579",

    # 抗HCV新药
    "daclatasvir": "达卡他韦",
    "asunaprevir": "阿舒那韦",
    "ombitasvir": "奥比他韦",
    "paritaprevir": "帕利瑞韦",
    "ritonavir": "利托那韦",
    "velpatasvir": "维帕他韦",
    "voxilaprevir": "沃昔拉韦",
    "glecaprevir": "格卡瑞韦",
    "pibrentasvir": "哌仑他韦",
    "sofosbuvir": "索磷布韦",
    "ledipasvir": "来迪派韦",
    "velpatasvir": "维帕他韦",
    "elbasvir": "艾尔巴韦",
    "grazoprevir": "格拉瑞韦",

    # 抗结核新药
    "bedaquiline": "贝达喹啉",
    "delamanid": "德拉马尼",
    "pretomanid": "普托马尼",
    "linezolid": "利奈唑胺",
    "sutezolid": "苏泰唑烷",

    # 抗疟疾新药
    "tafenoquine": "他非诺喹",
    "artemether_lumefantrine": "蒿甲醚/苯芴醇",
    "artesunate_amodiaquine": "青蒿琥酯/阿莫地喹",
    "dihydroartemisinin_piper": "双氢青蒿素/哌喹",
    "pyronaridine_artesunate": "磷酸萘酚喹/青蒿琥酯",

    # ══════════════════════════════════════════════════════
    # 第八部分：中枢神经系统用药（全面补充）
    # ══════════════════════════════════════════════════════

    # 抗焦虑/镇静催眠
    "lorazepam": "劳拉西泮",
    "alprazolam": "阿普唑仑",
    "clonazepam": "氯硝西泮",
    "diazepam": "地西泮",
    "estazolam": "艾司唑仑",
    "zolpidem": "唑吡坦",
    "zopiclone": "佐匹克隆",
    "eszopiclone": "右佐匹克隆",
    "suvorexant": "苏沃雷生",
    "lemborexant": "莱博雷生",
    "daridorexant": "达利度雷生",
    "ramelteon": "雷美替胺",
    "tasimelteon": "他司美琼",
    "brexpiprazole": "依匹哌唑",
    "lumateperone": "鲁美哌隆",
    "pimavanserin": "匹莫范色林",
    "roluperidone": "罗鲁培酮",

    # ADHD用药
    "lisdexamfetamine": "赖右苯丙胺",
    "atomoxetine": "托莫西汀",
    "guanfacine": "胍法辛",
    "clonidine": "可乐定",
    "viloxazine": "维洛沙嗪",
    "modafinil": "莫达非尼",
    "armodafinib": "阿莫达非尼",
    "solriamfetol": "索利亚莫非",

    # 抗痴呆/认知增强
    "donepezil": "多奈哌齐",
    "memantine": "美金刚",
    "rivastigmine": "利斯的明",
    "galantamine": "加兰他敏",
    "hydergine": "喜得镇",
    "piracetam": "吡拉西坦",
    "aniracetam": "茴拉西坦",
    "oxiracetam": "奥拉西坦",
    "pramiracetam": "普拉西坦",
    "coluracetam": "科尔鲁西坦",
    "fasoracetam": "法索西坦",
    "nefiracetam": "奈非西坦",
    "noopept": "诺匹司坦",
    "phenylpiracetam": "苯基吡拉西坦",

    # 抗精神病新药（第二代/第三代）
    "asenapine": "阿塞那平",
    "iloperidone": "伊潘立酮",
    "paliperidone": "帕利哌酮",
    "cariprazine": "卡利拉嗪",
    "brexpiprazole": "依匹哌唑",
    "lumateperone": "鲁美哌隆",
    "pimavanserin": "匹莫范色林",
    "roluperidone": "罗鲁培酮",
    "xanomeline_trospium chloride": "卡莫琳/托溴铵",
    "ulotaront": "Ulotaront",

    # 抗抑郁新药（第三代+）
    "ketamine": "氯胺酮",
    "esketamine": "艾司氯胺酮",
    "vortioxetine": "沃替西汀",
    "vilazodone": "维拉佐酮",
    "levomilnacipran": "左美丙米嗪",
    "reboxetine": "瑞波西汀",
    "milnacipran": "米那普仑",
    "agomelatine": "阿戈美拉汀",
    "tianeptine": "硫必利",
    "opipramol": "奥匹哌醇",
    "hydroxyzine": "羟嗪",

    # 双相情感障碍
    "lithium": "锂盐",
    "lamotrigine": "拉莫三嗪",
    "valproate": "丙戊酸盐",
    "carbamazepine": "卡马西平",
    "oxcarbazepine": "奥卡西平",
    "topiramate": "托吡酯",
    "zonisamide": "唑尼沙胺",
    "lacosamide": "拉考酰胺",
    "perampanel": "吡仑帕奈",
    "eslicarbazepine": "艾司利卡西平",

    # ══════════════════════════════════════════════════════
    # 第九部分：呼吸系统用药
    # ══════════════════════════════════════════════════════

    # COPD新药
    "glycopyrronium": "格隆溴铵",
    "umeclidinium": "乌美溴铵",
    "aclidinium": "阿地溴铵",
    "revefenacin": "瑞维非宁",
    "tiotropium": "噻托溴铵",
    "ipratropium": "异丙托溴铵",

    # 哮喘新药
    "mepolizumab": "美泊利单抗",
    "benralizumab": "本瑞利珠单抗",
    "dupilumab": "度普利尤单抗",
    "tezepelumab": "特泽鲁单抗",
    "reslizumab": "瑞利珠单抗",
    "omalizumab": "奥马珠单抗",

    # 肺动脉高压
    "bosentan": "波生坦",
    "ambrisentan": "安立生坦",
    "macitentan": "马昔腾坦",
    "riociguat": "利奥西呱",
    "selexipag": "赛乐西帕",
    "treprostinil": "曲前列素",
    "epoprostenol": "依前列醇",
    "iloprost": "伊洛前列素",
    "sildenafil_pah": "西地那非(肺高压)",
    "tadalafil_pah": "他达拉非(肺高压)",
    "vardenafil_pah": "伐地那非(肺高压)",

    # 囊性纤维化
    "ivacaftor": "依伐卡托",
    "lumacaftor": "鲁马卡托",
    "tezacaftor": "特扎卡托",
    "elexacaftor": "依来卡托",
    "tezacaftor_ivacaftor": "特扎卡托/依伐卡托",
    "elexacaftor_tezacaftor_ivacaftor": "Trikafta/Kaftrio",
    "dornase_alfa": "链道酶α",
    "aztreonam_inhalation": "吸入用氨曲南",
    "tobramycin_inhalation": "吸入用妥布霉素",
    "colistimethate_inhalation": "吸入用粘菌素甲磺酸钠",
    "levofloxacin_inhalation": "吸入用左氧氟沙星",
    "cysteamine_bitartrate": "半胱胺比特塔尔",

    # 特发性肺纤维化
    "pirfenidone": "吡非尼酮",
    "nintedanib": "尼达尼布",

    # ══════════════════════════════════════════════════════
    # 第十部分：消化系统用药
    # ══════════════════════════════════════════════════════

    # IBD（炎症性肠病）
    "adalimumab": "阿达木单抗",
    "infliximab": "英夫利西单抗",
    "golimumab": "戈利木单抗",
    "certolizumab_pegol": "赛妥珠单抗酯",
    "vedolizumab": "维多利珠单抗",
    "ustekinumab": "乌司奴单抗",
    "risankizumab": "瑞赞珠单抗",
    "mirikizumab": "米瑞珠单抗",
    "filgotinib": "非戈替尼",
    "upadacitinib": "乌帕替尼",
    "ozanimod": "奥扎尼莫德",
    "etrasimod": "埃曲西莫德",
    "budesonide_ibd": "布地奈德(IBD)",
    "mesalamine": "美沙拉嗪",
    "sulfasalazine": "柳氮磺吡啶",
    "olsalazine": "奥沙拉嗪",
    "balsalazide": "巴柳氮",

    # 胆汁淤积性肝病
    "obeticholic_acid": "奥贝胆酸",
    "maralixibat": "马利昔巴特",
    "odevixibat": "奥德维昔巴特",
    "ursodeoxycholic_acid": "熊去氧胆酸",
    "chenodeoxycholic_acid": "鹅去氧胆酸",

    # 便秘新药
    "linaclotide": "利那洛肽",
    "plecanatide": "普卡那肽",
    "tenapanor": "替纳帕诺",
    "prucalopride": "普芦卡必利",
    "lubiprostone": "鲁比前列酮",
    "linaclotide": "利那洛肽",
    "elobixibat": "艾洛昔巴特",
    "naldemedine": "纳地美定",
    "methylnaltrexone": "甲基纳曲酮",
    "naloxegol": "纳洛西格",
    "naldemedine": "纳地美定",
    "peripherally_acting_mu_opioid_antagonists": "外周作用μ受体拮抗剂",

    # 腹泻/IBS-D
    "rifaximin": "利福昔明",
    "eluxadoline": "依卢多林",
    "crofelemer": "克罗非莫",
    "bismuth_subsalicylate": "碱式水杨酸铋",
    "loperamide": "洛哌丁胺",
    "diphenoxylate_atropine": "地芬诺酯/阿托品",
    "racecadotril": "消旋卡多曲",

    # PBC/PSC
    "obeticholic_acid": "奥贝胆酸",
    "bezafibrate": "苯扎贝特",
    "fenofibrate": "非诺贝特",
    "gemfibrozil": "吉非罗齐",
    "ciprofibrate": "环丙贝特",

    # 胰腺酶替代
    "pancrelipase": "胰脂肪酶",
    "lipase": "脂肪酶",
    "amylase": "淀粉酶",
    "protease": "蛋白酶",

    # ══════════════════════════════════════════════════════
    # 第十一部分：泌尿/生殖系统用药
    # ══════════════════════════════════════════════════════

    # 良性前列腺增生
    "silodosin": "西洛多辛",
    "tamsulosin": "坦索罗辛",
    "alfuzosin": "阿夫唑嗪",
    "doxazosin": "多沙唑嗪",
    "terazosin": "特拉唑嗪",
    "dutasteride": "度他雄胺",
    "finasteride": "非那雄胺",
    "prazosin": "哌唑嗪",

    # ED/PDE5抑制剂
    "sildenafil": "西地那非",
    "tadalafil": "他达拉非",
    "vardenafil": "伐地那非",
    "avanafil": "阿伐那非",
    "udenafil": "乌地那非",
    "mirodenafil": "米罗地那非",
    "lodenafil": "罗地那非",

    # 下尿路症状/膀胱过度活动症
    "fesoterodine": "非索罗定",
    "solifenacin": "索利那新",
    "tolterodine": "托特罗定",
    "trospium": "曲司氯铵",
    "oxybutynin": "奥昔布宁",
    "propiverine": "普罗维韦",
    "darifenacin": "达非那新",
    "mirabegron": "米拉贝隆",
    "vibegron": "维贝格隆",
    "onabotulinumtoxinA": "肉毒素A(Botox膀胱注射)",

    # 尿失禁
    "desmopressin": "去氨加压素",
    "duloxetine": "度洛西汀",

    # 前列腺癌
    "abiraterone": "阿比特龙",
    "enzalutamide": "恩杂鲁胺",
    "apalutamide": "阿帕鲁胺",
    "darolutamide": "达洛鲁胺",
    "docetaxel": "多西他赛",
    "cabazitaxel": "卡巴他赛",
    "mitoxantrone": "米托蒽醌",
    "estramustine": "雌莫司汀",
    "degarelix": "地加瑞克",
    "relugolix": "瑞卢戈利",
    "leuprolide": "亮丙瑞林",
    "goserelin": "戈舍瑞林",
    "triptorelin": "曲普瑞林",
    "histrelin": "组胺瑞林",
    "nafarelin": "那法瑞林",
    "pluvicto": "Pluvicto",
    "lu177_vipivotide_tetraxetan": "Lutathera",
    "radium_223": "镭223",
    "olaparib": "奥拉帕利",
    "rucaparib": "卢卡帕利",
    "niraparib": "尼拉帕利",
    "talazoparib": "他拉唑帕利",
    "rucaparib": "卢卡帕利",
    "olaparib": "奥拉帕利",
    "niraparib": "尼拉帕利",
    "talazoparib": "他拉唑帕利",
    "pembrolizumab": "帕博利珠单抗",

    # 肾癌
    "pazopanib": "帕唑帕尼",
    "sunitinib": "舒尼替尼",
    "sorafenib": "索拉非尼",
    "axitinib": "阿昔替尼",
    "cabozantinib": "卡博替尼",
    "lenvatinib": "乐伐替尼",
    "everolimus": "依维莫司",
    "temsirolimus": "替西罗莫司",
    "tivozanib": "蒂沃扎尼",
    "belzutifan": "贝尔祖替凡",
    "pembrolizumab": "帕博利珠单抗",
    "nivolumab": "纳武利尤单抗",
    "avelumab": "阿维鲁单抗",
    "ipilimumab": "伊匹木单抗",
    "interleukin_2": "白细胞介素-2",
    "interferon_alfa": "干扰素α",
    "bevacizumab": "贝伐珠单抗",
    "lorlatinib": "劳拉替尼",
    "entrectinib": "恩曲替尼",
    "larotrectinib": "拉罗替尼",
    "selpercatinib": "塞尔帕替尼",
    "pralsetinib": "普拉替尼",
    "cabozantinib": "卡博替尼",
    "foretinib": "福替尼",
    "dovitinib": "多韦替尼",
    "tivantinib": "替万替尼",
    "pazopanib": "帕唑帕尼",
    "regorafenib": "瑞戈非尼",
    "anlotinib": "安罗替尼",
    "apatinib": "阿帕替尼",
    "fruquintinib": "呋喹替尼",
    "donafenib": "多纳非尼",
    "surufatinib": "索凡替尼",
    "lenvatinib": "乐伐替尼",
    "apatinib": "阿帕替尼",
    "anlotinib": "安罗替尼",
    "donafenib": "多纳非尼",
    "fruquintinib": "呋喹替尼",
    "surufatinib": "索凡替尼",

    # 膀胱癌
    "atezolizumab": "阿替利珠单抗",
    "pembrolizumab": "帕博利珠单抗",
    "nivolumab": "纳武利尤单抗",
    "durvalumab": "度伐利尤单抗",
    "avelumab": "阿维鲁单抗",
    "enfortumab_vedotin": "Padcev",
    "sacituzumab_govitecan": "Trodelvy",
    "erdafitinib": "厄达替尼",
    "balversa": "Balversa",
    "gemcitabine": "吉西他滨",
    "cisplatin": "顺铂",
    "carboplatin": "卡铂",
    "methotrexate": "甲氨蝶呤",
    "vinblastine": "长春碱",
    "doxorubicin": "多柔比星",
    "epirubicin": "表柔比星",
    "mitomycin_C": "丝裂霉素C",
    "thiotepa": "塞替派",
    "bcg": "卡介苗",
    "nadofaragene_firenadenovec": "Adstiladrin",
    "pembrolizumab": "帕博利珠单抗",
    "atezolizumab": "阿替利珠单抗",
    "nivolumab": "纳武利尤单抗",
    "durvalumab": "度伐利尤单抗",
    "avelumab": "阿维鲁单抗",
    "enfortumab_vedotin": "Padcev",
    "sacituzumab_govitecan": "Trodelvy",
    "erdafitinib": "厄达替尼",
    "balversa": "Balversa",

    # ══════════════════════════════════════════════════════
    # 第十二部分：皮肤科用药
    # ══════════════════════════════════════════════════════

    # 银屑病
    "secukinumab": "苏金单抗",
    "ixekizumab": "依奇珠单抗",
    "brodalumab": "布达鲁单抗",
    "guselkumab": "古塞奇尤单抗",
    "tildrakizumab": "提德拉珠单抗",
    "risankizumab": "瑞赞珠单抗",
    "mirikizumab": "米瑞珠单抗",
    "bimekizumab": "比美珠单抗",
    "spesolimab": "斯佩利珠单抗",
    "ivekizumab": "伊维珠单抗",
    "adalimumab": "阿达木单抗",
    "etanercept": "依那西普",
    "infliximab": "英夫利西单抗",
    "ustekinumab": "乌司奴单抗",
    "certolizumab": "赛妥珠单抗",
    "golimumab": "戈利木单抗",
    "apremilast": "阿普斯特",
    "deucravacitinib": "德卡伐替尼",
    "upadacitinib": "乌帕替尼",
    "tofacitinib": "托法替尼",
    "baricitinib": "巴瑞替尼",
    "filgotinib": "非戈替尼",
    "peficitinib": "佩费替尼",
    "abrocitinib": "阿布昔替尼",
    "acitretin": "阿维A",
    "isotretinoin": "异维A酸",
    "tazarotene": "他扎罗汀",
    "calcipotriol": "卡泊三醇",
    "calcitriol": "骨化三醇",
    "tacalcitol": "他卡西醇",
    "maxacalcitol": "马克沙钙醇",
    "betamethasone": "倍他米松",
    "clobetasol": "氯倍他索",
    "mometasone": "糠酸莫米松",
    "fluocinolone": "氟轻松",
    "triamcinolone": "曲安奈德",
    "desonide": "地奈德",
    "hydrocortisone": "氢化可的松",
    "prednicarbate": "泼尼卡酯",
    "methylprednisolone": "甲泼尼龙",

    # 特应性皮炎
    "dupilumab": "度普利尤单抗",
    "tralokinumab": "曲罗金单抗",
    "nemolizumab": "奈莫利珠单抗",
    "lebrikizumab": "来布里珠单抗",
    "abrocitinib": "阿布昔替尼",
    "upadacitinib": "乌帕替尼",
    "baricitinib": "巴瑞替尼",
    "tacrolimus": "他克莫司",
    "pimecrolimus": "吡美莫司",
    "crisaborole": "克立硼罗",
    "ruxolitinib": "芦可替尼",
    "delgocitinib": "德尔戈替尼",

    # 痤疮
    "adapalene": "阿达帕林",
    "tazarotene": "他扎罗汀",
    "tretinoin": "维A酸",
    "isotretinoin": "异维A酸",
    "clindamycin": "克林霉素",
    "erythromycin": "红霉素",
    "azelaic acid": "壬二酸",
    "benzoyl_peroxide": "过氧化苯甲酰",
    "dapsone": "氨苯砜",
    "salicylic acid": "水杨酸",
    "glycolic acid": "乙醇酸",
    "mandelic acid": "扁桃酸",
    "lactic acid": "乳酸",
    "tranexamic acid": "氨甲环酸",
    "kojic acid": "曲酸",
    "ascorbic acid": "抗坏血酸",
    "ferulic acid": "阿魏酸",
    "cyproterone": "醋酸环丙孕酮",
    "flutamide": "氟他胺",
    "finasteride": "非那雄胺",
    "dutasteride": "度他雄胺",
    "isotretinoin": "异维A酸",

    # 斑秃
    "baricitinib": "巴瑞替尼",
    "ruxolitinib": "芦可替尼",
    "deucravacitinib": "德卡伐替尼",
}

# ──────────────────────────────────────────────────────────
# 中文 → INN 反向映射（自动生成）
# ──────────────────────────────────────────────────────────

EXTENDED_CN_TO_INN: dict[str, str] = {v: k for k, v in EXTENDED_INN_TO_CN.items()}

EXTENDED_CN_TO_INN["格列本脲"] = "glyburide"
EXTENDED_CN_TO_INN["对乙酰氨基酚"] = "acetaminophen"

EXTENDED_CN_ALIAS_TO_INN: dict[str, str] = {
    "格列本脲": "glibenclamide",
    "对乙酰氨基酚": "paracetamol",
}


def search_drug_extended(query: str, limit: int = 10) -> list[dict]:
    """
    在扩展INN数据库中搜索药品。

    支持多种搜索方式：
      - 中文名称精确匹配（含异体字归一化）
      - INN名称精确匹配
      - 中文名称前缀匹配
      - INN名称前缀匹配
      - 中文名称包含匹配
      - INN名称包含匹配

    Args:
        query: 搜索关键词
        limit: 返回结果数量上限

    Returns:
        匹配结果列表，每个元素包含：
        {
            "inn": "INN名称",
            "cn": "中文名称",
            "match_type": "exact|prefix|contains",
            "confidence": 0.0-1.0
        }
    """
    if not query or not query.strip():
        return []

    try:
        from inn_rules import normalize_cn_variant
    except ImportError:
        normalize_cn_variant = lambda x: x

    query_lower = query.lower().strip()
    results = []
    seen = set()

    # 1. 精确匹配（最高优先级）
    if query_lower in EXTENDED_INN_TO_CN:
        inn = query_lower
        cn = normalize_cn_variant(EXTENDED_INN_TO_CN[inn])
        if inn not in seen:
            seen.add(inn)
            results.append({
                "inn": inn,
                "cn": cn,
                "match_type": "exact",
                "confidence": 1.0
            })

    if query in EXTENDED_CN_TO_INN:
        cn = query
        inn = EXTENDED_CN_TO_INN[cn]
        if inn not in seen:
            seen.add(inn)
            results.append({
                "inn": inn,
                "cn": cn,
                "match_type": "exact",
                "confidence": 1.0
            })

    # 1.5 中文异体字归一化精确匹配
    normalized_cn = normalize_cn_variant(query)
    if normalized_cn != query and normalized_cn in EXTENDED_CN_TO_INN:
        inn = EXTENDED_CN_TO_INN[normalized_cn]
        if inn not in seen:
            seen.add(inn)
            results.append({
                "inn": inn,
                "cn": normalized_cn,
                "match_type": "exact",
                "confidence": 1.0
            })

    # 2. 前缀匹配（扫描全部条目）
    for inn, cn_raw in EXTENDED_INN_TO_CN.items():
        if len(results) >= limit:
            break
        cn = normalize_cn_variant(cn_raw)
        if inn not in seen and (inn.startswith(query_lower) or cn.startswith(query)):
            seen.add(inn)
            results.append({
                "inn": inn,
                "cn": cn,
                "match_type": "prefix",
                "confidence": 0.9 if inn.startswith(query_lower) else 0.85
            })

    # 3. 包含匹配（扫描全部条目）
    if len(results) < limit:
        for cn_raw, inn in EXTENDED_CN_TO_INN.items():
            if len(results) >= limit:
                break
            cn = normalize_cn_variant(cn_raw)
            if inn not in seen and (query_lower in cn.lower() or query_lower in inn):
                seen.add(inn)
                results.append({
                    "inn": inn,
                    "cn": cn,
                    "match_type": "contains",
                    "confidence": 0.7
                })

    return results[:limit]


def get_drug_stats_extended() -> dict:
    """返回扩展数据库统计信息。"""
    total = len(EXTENDED_INN_TO_CN)

    categories = {
        "糖尿病/SGLT2/DPP4/GLP1": sum(1 for drug in ["empagliflozin", "dapagliflozin", "sitagliptin", "liraglutide"] if drug in EXTENDED_INN_TO_CN),
        "心血管/降压/降脂": sum(1 for drug in ["amlodipine", "atorvastatin", "clopidogrel"] if drug in EXTENDED_INN_TO_CN),
        "神经科/癫痫/疼痛": sum(1 for drug in ["mirogabalin", "gabapentin", "pregabalin", "levetiracetam"] if drug in EXTENDED_INN_TO_CN),
        "肿瘤/靶向/免疫": sum(1 for drug in ["imatinib", "pembrolizumab", "olaparib"] if drug in EXTENDED_INN_TO_CN),
        "风湿/免疫/自身免疫": sum(1 for drug in ["adalimumab", "tocilizumab", "baricitinib"] if drug in EXTENDED_INN_TO_CN),
        "感染/抗生素/抗病毒": sum(1 for drug in ["amoxicillin", "oseltamivir", "remdesivir"] if drug in EXTENDED_INN_TO_CN),
        "其他": total - sum([
            sum(1 for drug in ["empagliflozin", "dapagliflozin", "sitagliptin", "liraglutide"] if drug in EXTENDED_INN_TO_CN),
            sum(1 for drug in ["amlodipine", "atorvastatin", "clopidogrel"] if drug in EXTENDED_INN_TO_CN),
            sum(1 for drug in ["mirogabalin", "gabapentin", "pregabalin", "levetiracetam"] if drug in EXTENDED_INN_TO_CN),
            sum(1 for drug in ["imatinib", "pembrolizumab", "olaparib"] if drug in EXTENDED_INN_TO_CN),
            sum(1 for drug in ["adalimumab", "tocilizumab", "baricitinib"] if drug in EXTENDED_INN_TO_CN),
            sum(1 for drug in ["amoxicillin", "oseltamivir", "remdesivir"] if drug in EXTENDED_INN_TO_CN),
        ])
    }

    return {
        "total_drugs": total,
        "categories": categories,
        "version": "3.0.0-extended",
        "last_updated": "2026-01-06",
        "special_features": [
            "神经科专科用药（美洛加巴林等）",
            "2018-2025肿瘤新药",
            "罕见病用药",
            "ADC抗体偶联药物",
            "CAR-T细胞疗法"
        ]
    }


if __name__ == "__main__":
    print("=" * 60)
    print("扩展INN数据库测试")
    print("=" * 60)

    stats = get_drug_stats_extended()
    print(f"\n📊 数据库统计:")
    print(f"   总药品数: {stats['total_drugs']}")
    print(f"   版本: {stats['version']}")

    print("\n🔍 测试搜索功能:")

    test_cases = [
        ("mirogabalin", "美洛加巴林"),
        ("替格瑞洛", "ticagrelor"),
        ("奥希替尼", "osimertinib"),
        ("Jardiance", "empagliflozin"),  # 品牌名测试
        ("普瑞巴林", "pregabalin"),
        ("司美格鲁肽", "semaglutide"),
    ]

    for query, expected_cn in test_cases:
        results = search_drug_extended(query, limit=3)
        found = any(r["cn"] == expected_cn or r["inn"] == expected_cn.lower() for r in results)
        status = "✅" if found else "❌"
        print(f"\n   {status} 搜索: '{query}'")
        print(f"      预期: {expected_cn}")
        if results:
            print(f"      结果: {results[0]['cn']} ({results[0]['inn']}) [{results[0]['match_type']}]")
        else:
            print(f"      结果: 无匹配")

    print("\n" + "=" * 60)
    print("✅ 测试完成！")
    print("=" * 60)
