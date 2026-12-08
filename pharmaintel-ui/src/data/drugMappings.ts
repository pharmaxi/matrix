export interface DrugMapping {
  id: string;
  nameZh: string;
  nameEn: string;
  aliasesZh: string[];
  aliasesEn: string[];
  pinyin: string[];
  pinyinAbbr: string;
  category: string;
  therapeuticClass: string;
}

export const drugMappings: DrugMapping[] = [
  {
    id: "drug_001",
    nameZh: "阿司匹林",
    nameEn: "Aspirin",
    aliasesZh: ["乙酰水杨酸", "醋柳酸"],
    aliasesEn: ["Acetylsalicylic Acid", "ASA"],
    pinyin: ["asipilin", "asipilin"],
    pinyinAbbr: "asp",
    category: "解热镇痛药",
    therapeuticClass: "非甾体抗炎药"
  },
  {
    id: "drug_002",
    nameZh: "布洛芬",
    nameEn: "Ibuprofen",
    aliasesZh: ["异丁苯丙酸", "芬必得"],
    aliasesEn: ["Motrin", "Advil", "Brufen"],
    pinyin: ["bulufufen", "bulufufen"],
    pinyinAbbr: "blf",
    category: "解热镇痛药",
    therapeuticClass: "非甾体抗炎药"
  },
  {
    id: "drug_003",
    nameZh: "对乙酰氨基酚",
    nameEn: "Paracetamol",
    aliasesZh: ["扑热息痛", "醋氨酚", "泰诺"],
    aliasesEn: ["Acetaminophen", "Tylenol", "APAP"],
    pinyin: ["duiyixiananjifen", "durexitong"],
    pinyinAbbr: "dyx",
    category: "解热镇痛药",
    therapeuticClass: "解热镇痛药"
  },
  {
    id: "drug_004",
    nameZh: "阿莫西林",
    nameEn: "Amoxicillin",
    aliasesZh: ["羟氨苄青霉素", "阿莫仙"],
    aliasesEn: ["Amoxil", "Trimox"],
    pinyin: ["amoxilin", "amoxilin"],
    pinyinAbbr: "amx",
    category: "抗生素",
    therapeuticClass: "青霉素类"
  },
  {
    id: "drug_005",
    nameZh: "头孢克洛",
    nameEn: "Cefaclor",
    aliasesZh: ["头孢氯氨苄", "希刻劳"],
    aliasesEn: ["Ceclor", "Distaclor"],
    pinyin: ["toubaokeluo", "toubaokeluo"],
    pinyinAbbr: "tbk",
    category: "抗生素",
    therapeuticClass: "头孢菌素类"
  },
  {
    id: "drug_006",
    nameZh: "头孢曲松",
    nameEn: "Ceftriaxone",
    aliasesZh: ["头孢三嗪", "罗氏芬"],
    aliasesEn: ["Rocephin"],
    pinyin: ["toubaqusong", "toubaqusong"],
    pinyinAbbr: "tbq",
    category: "抗生素",
    therapeuticClass: "头孢菌素类"
  },
  {
    id: "drug_007",
    nameZh: "阿奇霉素",
    nameEn: "Azithromycin",
    aliasesZh: ["阿齐红霉素", "希舒美"],
    aliasesEn: ["Zithromax", "Z-Pak"],
    pinyin: ["aqimeisu", "aqimeisu"],
    pinyinAbbr: "aqm",
    category: "抗生素",
    therapeuticClass: "大环内酯类"
  },
  {
    id: "drug_008",
    nameZh: "克拉霉素",
    nameEn: "Clarithromycin",
    aliasesZh: ["甲红霉素", "克拉仙"],
    aliasesEn: ["Biaxin", "Klaricid"],
    pinyin: ["kelameisu", "kelameisu"],
    pinyinAbbr: "klm",
    category: "抗生素",
    therapeuticClass: "大环内酯类"
  },
  {
    id: "drug_009",
    nameZh: "左氧氟沙星",
    nameEn: "Levofloxacin",
    aliasesZh: ["左旋氧氟沙星", "利复星"],
    aliasesEn: ["Levaquin", "Tavanic"],
    pinyin: ["zuoyangfushaxing", "zuoyangfushaxing"],
    pinyinAbbr: "zyf",
    category: "抗生素",
    therapeuticClass: "喹诺酮类"
  },
  {
    id: "drug_010",
    nameZh: "莫西沙星",
    nameEn: "Moxifloxacin",
    aliasesZh: ["莫昔沙星", "拜复乐"],
    aliasesEn: ["Avelox", "Vigamox"],
    pinyin: ["moxishaxing", "moxishaxing"],
    pinyinAbbr: "mxs",
    category: "抗生素",
    therapeuticClass: "喹诺酮类"
  },
  {
    id: "drug_011",
    nameZh: "甲硝唑",
    nameEn: "Metronidazole",
    aliasesZh: ["灭滴灵", "甲硝基羟乙唑"],
    aliasesEn: ["Flagyl", "Metro"],
    pinyin: ["jiaxiaozi", "jiaxiaozi"],
    pinyinAbbr: "jxz",
    category: "抗生素",
    therapeuticClass: "硝基咪唑类"
  },
  {
    id: "drug_012",
    nameZh: "奥美拉唑",
    nameEn: "Omeprazole",
    aliasesZh: ["洛赛克", "奥克"],
    aliasesEn: ["Prilosec", "Losec"],
    pinyin: ["aomeilazuo", "aomeilazuo"],
    pinyinAbbr: "aml",
    category: "消化系统用药",
    therapeuticClass: "质子泵抑制剂"
  },
  {
    id: "drug_013",
    nameZh: "兰索拉唑",
    nameEn: "Lansoprazole",
    aliasesZh: ["达克普隆", "兰悉多"],
    aliasesEn: ["Prevacid", "Takepron"],
    pinyin: ["lansuolazuo", "lansuolazuo"],
    pinyinAbbr: "lsl",
    category: "消化系统用药",
    therapeuticClass: "质子泵抑制剂"
  },
  {
    id: "drug_014",
    nameZh: "雷贝拉唑",
    nameEn: "Rabeprazole",
    aliasesZh: ["波利特", "瑞波特"],
    aliasesEn: ["Aciphex", "Pariet"],
    pinyin: ["leibeilazuo", "leibeilazuo"],
    pinyinAbbr: "lbl",
    category: "消化系统用药",
    therapeuticClass: "质子泵抑制剂"
  },
  {
    id: "drug_015",
    nameZh: "泮托拉唑",
    nameEn: "Pantoprazole",
    aliasesZh: ["潘妥洛克", "泮立苏"],
    aliasesEn: ["Protonix", "Pantoloc"],
    pinyin: ["pantuolazuo", "pantuolazuo"],
    pinyinAbbr: "ptl",
    category: "消化系统用药",
    therapeuticClass: "质子泵抑制剂"
  },
  {
    id: "drug_016",
    nameZh: "艾司奥美拉唑",
    nameEn: "Esomeprazole",
    aliasesZh: ["埃索美拉唑", "耐信"],
    aliasesEn: ["Nexium", "Ezogabine"],
    pinyin: ["aisiaomeilazuo", "aisiaomeilazuo"],
    pinyinAbbr: "asml",
    category: "消化系统用药",
    therapeuticClass: "质子泵抑制剂"
  },
  {
    id: "drug_017",
    nameZh: "西咪替丁",
    nameEn: "Cimetidine",
    aliasesZh: ["甲氰咪胍", "泰胃美"],
    aliasesEn: ["Tagamet"],
    pinyin: ["ximitiding", "ximitiding"],
    pinyinAbbr: "xmt",
    category: "消化系统用药",
    therapeuticClass: "H2受体拮抗剂"
  },
  {
    id: "drug_018",
    nameZh: "雷尼替丁",
    nameEn: "Ranitidine",
    aliasesZh: ["呋喃硝胺", "善胃得"],
    aliasesEn: ["Zantac"],
    pinyin: ["leinitiding", "leinitiding"],
    pinyinAbbr: "lnt",
    category: "消化系统用药",
    therapeuticClass: "H2受体拮抗剂"
  },
  {
    id: "drug_019",
    nameZh: "法莫替丁",
    nameEn: "Famotidine",
    aliasesZh: ["胃舒达", "高舒达"],
    aliasesEn: ["Pepcid"],
    pinyin: ["famotiding", "famotiding"],
    pinyinAbbr: "fmt",
    category: "消化系统用药",
    therapeuticClass: "H2受体拮抗剂"
  },
  {
    id: "drug_020",
    nameZh: "氨氯地平",
    nameEn: "Amlodipine",
    aliasesZh: ["络活喜", "安内真"],
    aliasesEn: ["Norvasc", "Istin"],
    pinyin: ["anlvdiping", "anlvdiping"],
    pinyinAbbr: "ald",
    category: "心血管系统用药",
    therapeuticClass: "钙通道阻滞剂"
  },
  {
    id: "drug_021",
    nameZh: "硝苯地平",
    nameEn: "Nifedipine",
    aliasesZh: ["心痛定", "拜心同"],
    aliasesEn: ["Adalat", "Procardia"],
    pinyin: ["xiaobendiping", "xiaobendiping"],
    pinyinAbbr: "xbd",
    category: "心血管系统用药",
    therapeuticClass: "钙通道阻滞剂"
  },
  {
    id: "drug_022",
    nameZh: "非洛地平",
    nameEn: "Felodipine",
    aliasesZh: ["波依定", "费乐地平"],
    aliasesEn: ["Plendil"],
    pinyin: ["feiluodiping", "feiluodiping"],
    pinyinAbbr: "fld",
    category: "心血管系统用药",
    therapeuticClass: "钙通道阻滞剂"
  },
  {
    id: "drug_023",
    nameZh: "氨氯地平/阿托伐他汀",
    nameEn: "Amlodipine/Atorvastatin",
    aliasesZh: ["多达一", "氨氯地平阿托伐他汀钙片"],
    aliasesEn: ["Caduet", "Envacar"],
    pinyin: ["anlvdipingatuofatating", "anlvdipingatuofatating"],
    pinyinAbbr: "aldat",
    category: "心血管系统用药",
    therapeuticClass: "复方制剂"
  },
  {
    id: "drug_024",
    nameZh: "美托洛尔",
    nameEn: "Metoprolol",
    aliasesZh: ["倍他乐克", "美多心安"],
    aliasesEn: ["Lopressor", "Toprol"],
    pinyin: ["meituoluoer", "meituoluoer"],
    pinyinAbbr: "mtl",
    category: "心血管系统用药",
    therapeuticClass: "β受体阻滞剂"
  },
  {
    id: "drug_025",
    nameZh: "比索洛尔",
    nameEn: "Bisoprolol",
    aliasesZh: ["康忻", "博苏"],
    aliasesEn: ["Zebeta", "Concor"],
    pinyin: ["bisuoluoer", "bisuoluoer"],
    pinyinAbbr: "bsl",
    category: "心血管系统用药",
    therapeuticClass: "β受体阻滞剂"
  },
  {
    id: "drug_026",
    nameZh: "卡维地洛",
    nameEn: "Carvedilol",
    aliasesZh: ["达利全", "金络"],
    aliasesEn: ["Coreg", "Dilatrend"],
    pinyin: ["kaweidiluo", "kaweidiluo"],
    pinyinAbbr: "kwd",
    category: "心血管系统用药",
    therapeuticClass: "β受体阻滞剂"
  },
  {
    id: "drug_027",
    nameZh: "阿替洛尔",
    nameEn: "Atenolol",
    aliasesZh: ["氨酰心安", "天诺敏"],
    aliasesEn: ["Tenormin"],
    pinyin: ["atiluoer", "atiluoer"],
    pinyinAbbr: "atl",
    category: "心血管系统用药",
    therapeuticClass: "β受体阻滞剂"
  },
  {
    id: "drug_028",
    nameZh: "普萘洛尔",
    nameEn: "Propranolol",
    aliasesZh: ["心得安", "萘心安"],
    aliasesEn: ["Inderal"],
    pinyin: ["punailuoer", "punailuoer"],
    pinyinAbbr: "pnl",
    category: "心血管系统用药",
    therapeuticClass: "β受体阻滞剂"
  },
  {
    id: "drug_029",
    nameZh: "赖诺普利",
    nameEn: "Lisinopril",
    aliasesZh: ["捷赐瑞", "利压定"],
    aliasesEn: ["Prinivil", "Zestril"],
    pinyin: ["laisnuopuli", "laisnuopuli"],
    pinyinAbbr: "lsn",
    category: "心血管系统用药",
    therapeuticClass: "ACE抑制剂"
  },
  {
    id: "drug_030",
    nameZh: "依那普利",
    nameEn: "Enalapril",
    aliasesZh: ["悦宁定", "依苏"],
    aliasesEn: ["Vasotec", "Renitec"],
    pinyin: ["yinapuli", "yinapuli"],
    pinyinAbbr: "ynp",
    category: "心血管系统用药",
    therapeuticClass: "ACE抑制剂"
  },
  {
    id: "drug_031",
    nameZh: "培哚普利",
    nameEn: "Perindopril",
    aliasesZh: ["雅施达", "普利"],
    aliasesEn: ["Coversyl", "Aceon"],
    pinyin: ["peiduopuli", "peiduopuli"],
    pinyinAbbr: "pdp",
    category: "心血管系统用药",
    therapeuticClass: "ACE抑制剂"
  },
  {
    id: "drug_032",
    nameZh: "贝那普利",
    nameEn: "Benazepril",
    aliasesZh: ["洛汀新", "苯那普利"],
    aliasesEn: ["Lotensin"],
    pinyin: ["beinapuli", "beinapuli"],
    pinyinAbbr: "bnp",
    category: "心血管系统用药",
    therapeuticClass: "ACE抑制剂"
  },
  {
    id: "drug_033",
    nameZh: "福辛普利",
    nameEn: "Fosinopril",
    aliasesZh: ["蒙诺", "磷诺普利"],
    aliasesEn: ["Monopril"],
    pinyin: ["fuxinpuli", "fuxinpuli"],
    pinyinAbbr: "fxp",
    category: "心血管系统用药",
    therapeuticClass: "ACE抑制剂"
  },
  {
    id: "drug_034",
    nameZh: "氯沙坦",
    nameEn: "Losartan",
    aliasesZh: ["科素亚", "洛沙坦"],
    aliasesEn: ["Cozaar"],
    pinyin: ["lvshatan", "lvshatan"],
    pinyinAbbr: "lst",
    category: "心血管系统用药",
    therapeuticClass: "ARB类"
  },
  {
    id: "drug_035",
    nameZh: "缬沙坦",
    nameEn: "Valsartan",
    aliasesZh: ["代文", "缬克"],
    aliasesEn: ["Diovan"],
    pinyin: ["xieshatan", "xieshatan"],
    pinyinAbbr: "xst",
    category: "心血管系统用药",
    therapeuticClass: "ARB类"
  },
  {
    id: "drug_036",
    nameZh: "厄贝沙坦",
    nameEn: "Irbesartan",
    aliasesZh: ["安博维", "伊贝沙坦"],
    aliasesEn: ["Avapro", "Aprovel"],
    pinyin: ["ebeishatan", "ebeishatan"],
    pinyinAbbr: "ebst",
    category: "心血管系统用药",
    therapeuticClass: "ARB类"
  },
  {
    id: "drug_037",
    nameZh: "坎地沙坦",
    nameEn: "Candesartan",
    aliasesZh: ["必洛斯", "坎地沙坦酯"],
    aliasesEn: ["Atacand"],
    pinyin: ["kandishatan", "kandishatan"],
    pinyinAbbr: "kds",
    category: "心血管系统用药",
    therapeuticClass: "ARB类"
  },
  {
    id: "drug_038",
    nameZh: "替米沙坦",
    nameEn: "Telmisartan",
    aliasesZh: ["美卡素", "特米沙坦"],
    aliasesEn: ["Micardis"],
    pinyin: ["timishatan", "timishatan"],
    pinyinAbbr: "tms",
    category: "心血管系统用药",
    therapeuticClass: "ARB类"
  },
  {
    id: "drug_039",
    nameZh: "阿托伐他汀",
    nameEn: "Atorvastatin",
    aliasesZh: ["立普妥", "阿乐"],
    aliasesEn: ["Lipitor"],
    pinyin: ["atuofatating", "atuofatating"],
    pinyinAbbr: "atft",
    category: "心血管系统用药",
    therapeuticClass: "他汀类"
  },
  {
    id: "drug_040",
    nameZh: "瑞舒伐他汀",
    nameEn: "Rosuvastatin",
    aliasesZh: ["可定", "瑞旨"],
    aliasesEn: ["Crestor"],
    pinyin: ["ruishufatating", "ruishufatating"],
    pinyinAbbr: "rsft",
    category: "心血管系统用药",
    therapeuticClass: "他汀类"
  },
  {
    id: "drug_041",
    nameZh: "辛伐他汀",
    nameEn: "Simvastatin",
    aliasesZh: ["舒降之", "辛可"],
    aliasesEn: ["Zocor"],
    pinyin: ["xinfatating", "xinfatating"],
    pinyinAbbr: "xft",
    category: "心血管系统用药",
    therapeuticClass: "他汀类"
  },
  {
    id: "drug_042",
    nameZh: "普伐他汀",
    nameEn: "Pravastatin",
    aliasesZh: ["普拉固", "美百乐镇"],
    aliasesEn: ["Pravachol", "Mevalotin"],
    pinyin: ["pufatating", "pufatating"],
    pinyinAbbr: "pft",
    category: "心血管系统用药",
    therapeuticClass: "他汀类"
  },
  {
    id: "drug_043",
    nameZh: "洛伐他汀",
    nameEn: "Lovastatin",
    aliasesZh: ["美降之", "乐瓦停"],
    aliasesEn: ["Mevacor", "Altocor"],
    pinyin: ["luofatating", "luofatating"],
    pinyinAbbr: "lft",
    category: "心血管系统用药",
    therapeuticClass: "他汀类"
  },
  {
    id: "drug_044",
    nameZh: "氯吡格雷",
    nameEn: "Clopidogrel",
    aliasesZh: ["波立维", "泰嘉"],
    aliasesEn: ["Plavix"],
    pinyin: ["lvbigelei", "lvbigelei"],
    pinyinAbbr: "lvb",
    category: "心血管系统用药",
    therapeuticClass: "抗血小板药"
  },
  {
    id: "drug_045",
    nameZh: "阿司匹林/氯吡格雷",
    nameEn: "Aspirin/Clopidogrel",
    aliasesZh: ["双抗", "阿司匹林氯吡格雷片"],
    aliasesEn: ["Dual Antiplatelet"],
    pinyin: ["asipilinlvbigelei", "asipilinlvbigelei"],
    pinyinAbbr: "asplvb",
    category: "心血管系统用药",
    therapeuticClass: "复方制剂"
  },
  {
    id: "drug_046",
    nameZh: "华法林",
    nameEn: "Warfarin",
    aliasesZh: ["华法林钠", "苄丙酮香豆素"],
    aliasesEn: ["Coumadin", "Marevan"],
    pinyin: ["huafalin", "huafalin"],
    pinyinAbbr: "hfl",
    category: "心血管系统用药",
    therapeuticClass: "抗凝药"
  },
  {
    id: "drug_047",
    nameZh: "利伐沙班",
    nameEn: "Rivaroxaban",
    aliasesZh: ["拜瑞妥", "利伐沙班片"],
    aliasesEn: ["Xarelto"],
    pinyin: ["lifashaban", "lifashaban"],
    pinyinAbbr: "lfs",
    category: "心血管系统用药",
    therapeuticClass: "抗凝药"
  },
  {
    id: "drug_048",
    nameZh: "达比加群",
    nameEn: "Dabigatran",
    aliasesZh: ["泰毕全", "达比加群酯"],
    aliasesEn: ["Pradaxa"],
    pinyin: ["dabijiaqun", "dabijiaqun"],
    pinyinAbbr: "dbj",
    category: "心血管系统用药",
    therapeuticClass: "抗凝药"
  },
  {
    id: "drug_049",
    nameZh: "阿哌沙班",
    nameEn: "Apixaban",
    aliasesZh: ["艾乐妥", "阿哌沙班片"],
    aliasesEn: ["Eliquis"],
    pinyin: ["apaishaban", "apaishaban"],
    pinyinAbbr: "aps",
    category: "心血管系统用药",
    therapeuticClass: "抗凝药"
  },
  {
    id: "drug_050",
    nameZh: "二甲双胍",
    nameEn: "Metformin",
    aliasesZh: ["格华止", "美迪康"],
    aliasesEn: ["Glucophage", "Fortamet"],
    pinyin: ["erjiashuanggua", "erjiashuanggua"],
    pinyinAbbr: "ejsg",
    category: "内分泌系统用药",
    therapeuticClass: "双胍类降糖药"
  },
  {
    id: "drug_051",
    nameZh: "格列美脲",
    nameEn: "Glimepiride",
    aliasesZh: ["亚莫利", "万苏平"],
    aliasesEn: ["Amaryl"],
    pinyin: ["gemeiniao", "gemeiniao"],
    pinyinAbbr: "gmn",
    category: "内分泌系统用药",
    therapeuticClass: "磺脲类降糖药"
  },
  {
    id: "drug_052",
    nameZh: "格列齐特",
    nameEn: "Gliclazide",
    aliasesZh: ["达美康", "甲磺吡脲"],
    aliasesEn: ["Diamicron"],
    pinyin: ["gelieqite", "gelieqite"],
    pinyinAbbr: "glq",
    category: "内分泌系统用药",
    therapeuticClass: "磺脲类降糖药"
  },
  {
    id: "drug_053",
    nameZh: "格列本脲",
    nameEn: "Glibenclamide",
    aliasesZh: ["优降糖", "格列赫素"],
    aliasesEn: ["Daonil", "Glyburide"],
    pinyin: ["geliebenniao", "geliebenniao"],
    pinyinAbbr: "glb",
    category: "内分泌系统用药",
    therapeuticClass: "磺脲类降糖药"
  },
  {
    id: "drug_054",
    nameZh: "瑞格列奈",
    nameEn: "Repaglinide",
    aliasesZh: ["诺和龙", "孚来迪"],
    aliasesEn: ["Prandin", "NovoNorm"],
    pinyin: ["ruigelienai", "ruigelienai"],
    pinyinAbbr: "rgl",
    category: "内分泌系统用药",
    therapeuticClass: "格列奈类"
  },
  {
    id: "drug_055",
    nameZh: "那格列奈",
    nameEn: "Nateglinide",
    aliasesZh: ["唐力", "那格列奈片"],
    aliasesEn: ["Starlix"],
    pinyin: ["nagelienai", "nagelienai"],
    pinyinAbbr: "ngl",
    category: "内分泌系统用药",
    therapeuticClass: "格列奈类"
  },
  {
    id: "drug_056",
    nameZh: "吡格列酮",
    nameEn: "Pioglitazone",
    aliasesZh: ["艾可拓", "卡司平"],
    aliasesEn: ["Actos"],
    pinyin: ["bigelietong", "bigelietong"],
    pinyinAbbr: "bgl",
    category: "内分泌系统用药",
    therapeuticClass: "噻唑烷二酮类"
  },
  {
    id: "drug_057",
    nameZh: "西格列汀",
    nameEn: "Sitagliptin",
    aliasesZh: ["捷诺维", "西他列汀"],
    aliasesEn: ["Januvia"],
    pinyin: ["xigelieting", "xigelieting"],
    pinyinAbbr: "xgl",
    category: "内分泌系统用药",
    therapeuticClass: "DPP-4抑制剂"
  },
  {
    id: "drug_058",
    nameZh: "利格列汀",
    nameEn: "Linagliptin",
    aliasesZh: ["欧唐宁", "利拉利汀"],
    aliasesEn: ["Trajenta", "Tradjenta"],
    pinyin: ["ligelieting", "ligelieting"],
    pinyinAbbr: "lgl",
    category: "内分泌系统用药",
    therapeuticClass: "DPP-4抑制剂"
  },
  {
    id: "drug_059",
    nameZh: "沙格列汀",
    nameEn: "Saxagliptin",
    aliasesZh: ["安立泽", "沙他列汀"],
    aliasesEn: ["Onglyza"],
    pinyin: ["shagelieting", "shagelieting"],
    pinyinAbbr: "sgl",
    category: "内分泌系统用药",
    therapeuticClass: "DPP-4抑制剂"
  },
  {
    id: "drug_060",
    nameZh: "阿格列汀",
    nameEn: "Alogliptin",
    aliasesZh: ["尼欣那", "阿洛列汀"],
    aliasesEn: ["Nesina"],
    pinyin: ["agelieting", "agelieting"],
    pinyinAbbr: "agl",
    category: "内分泌系统用药",
    therapeuticClass: "DPP-4抑制剂"
  },
  {
    id: "drug_061",
    nameZh: "达格列净",
    nameEn: "Dapagliflozin",
    aliasesZh: ["安达唐", "达格列净片"],
    aliasesEn: ["Farxiga", "Forxiga"],
    pinyin: ["dageliejing", "dageliejing"],
    pinyinAbbr: "dgl",
    category: "内分泌系统用药",
    therapeuticClass: "SGLT2抑制剂"
  },
  {
    id: "drug_062",
    nameZh: "恩格列净",
    nameEn: "Empagliflozin",
    aliasesZh: ["欧唐静", "恩格列净片"],
    aliasesEn: ["Jardiance"],
    pinyin: ["engeliejing", "engeliejing"],
    pinyinAbbr: "egl",
    category: "内分泌系统用药",
    therapeuticClass: "SGLT2抑制剂"
  },
  {
    id: "drug_063",
    nameZh: "卡格列净",
    nameEn: "Canagliflozin",
    aliasesZh: ["怡可安", "卡格列净片"],
    aliasesEn: ["Invokana"],
    pinyin: ["kageliejing", "kageliejing"],
    pinyinAbbr: "kgl",
    category: "内分泌系统用药",
    therapeuticClass: "SGLT2抑制剂"
  },
  {
    id: "drug_064",
    nameZh: "利拉鲁肽",
    nameEn: "Liraglutide",
    aliasesZh: ["诺和力", "利拉鲁肽注射液"],
    aliasesEn: ["Victoza", "Saxenda"],
    pinyin: ["lilalutai", "lilalutai"],
    pinyinAbbr: "lll",
    category: "内分泌系统用药",
    therapeuticClass: "GLP-1受体激动剂"
  },
  {
    id: "drug_065",
    nameZh: "司美格鲁肽",
    nameEn: "Semaglutide",
    aliasesZh: ["诺和泰", "司美格鲁肽注射液"],
    aliasesEn: ["Ozempic", "Wegovy"],
    pinyin: ["simeigelutai", "simeigelutai"],
    pinyinAbbr: "smg",
    category: "内分泌系统用药",
    therapeuticClass: "GLP-1受体激动剂"
  },
  {
    id: "drug_066",
    nameZh: "艾塞那肽",
    nameEn: "Exenatide",
    aliasesZh: ["百泌达", "艾塞那肽注射液"],
    aliasesEn: ["Byetta", "Bydureon"],
    pinyin: ["aisainatai", "aisainatai"],
    pinyinAbbr: "asn",
    category: "内分泌系统用药",
    therapeuticClass: "GLP-1受体激动剂"
  },
  {
    id: "drug_067",
    nameZh: "度拉糖肽",
    nameEn: "Dulaglutide",
    aliasesZh: ["度易达", "度拉糖肽注射液"],
    aliasesEn: ["Trulicity"],
    pinyin: ["dulatangtai", "dulatangtai"],
    pinyinAbbr: "dlt",
    category: "内分泌系统用药",
    therapeuticClass: "GLP-1受体激动剂"
  },
  {
    id: "drug_068",
    nameZh: "甘精胰岛素",
    nameEn: "Insulin Glargine",
    aliasesZh: ["来得时", "长秀霖"],
    aliasesEn: ["Lantus", "Toujeo"],
    pinyin: ["ganjingyidaosu", "ganjingyidaosu"],
    pinyinAbbr: "gjy",
    category: "内分泌系统用药",
    therapeuticClass: "胰岛素"
  },
  {
    id: "drug_069",
    nameZh: "门冬胰岛素",
    nameEn: "Insulin Aspart",
    aliasesZh: ["诺和锐", "门冬胰岛素注射液"],
    aliasesEn: ["NovoLog", "NovoRapid"],
    pinyin: ["mendongyidaosu", "mendongyidaosu"],
    pinyinAbbr: "mdy",
    category: "内分泌系统用药",
    therapeuticClass: "胰岛素"
  },
  {
    id: "drug_070",
    nameZh: "赖脯胰岛素",
    nameEn: "Insulin Lispro",
    aliasesZh: ["优泌乐", "赖脯胰岛素注射液"],
    aliasesEn: ["Humalog"],
    pinyin: ["laifuyidaosu", "laifuyidaosu"],
    pinyinAbbr: "lfy",
    category: "内分泌系统用药",
    therapeuticClass: "胰岛素"
  },
  {
    id: "drug_071",
    nameZh: "地特胰岛素",
    nameEn: "Insulin Detemir",
    aliasesZh: ["诺和灵", "地特胰岛素注射液"],
    aliasesEn: ["Levemir"],
    pinyin: ["diteyidaosu", "diteyidaosu"],
    pinyinAbbr: "dty",
    category: "内分泌系统用药",
    therapeuticClass: "胰岛素"
  },
  {
    id: "drug_072",
    nameZh: "左甲状腺素",
    nameEn: "Levothyroxine",
    aliasesZh: ["优甲乐", "左甲状腺素钠"],
    aliasesEn: ["Synthroid", "Euthyrox"],
    pinyin: ["zuojiazhuangxiansu", "zuojiazhuangxiansu"],
    pinyinAbbr: "zjz",
    category: "内分泌系统用药",
    therapeuticClass: "甲状腺激素"
  },
  {
    id: "drug_073",
    nameZh: "甲巯咪唑",
    nameEn: "Methimazole",
    aliasesZh: ["他巴唑", "赛治"],
    aliasesEn: ["Tapazole"],
    pinyin: ["jiaqiumizuo", "jiaqiumizuo"],
    pinyinAbbr: "jqm",
    category: "内分泌系统用药",
    therapeuticClass: "抗甲状腺药"
  },
  {
    id: "drug_074",
    nameZh: "丙硫氧嘧啶",
    nameEn: "Propylthiouracil",
    aliasesZh: ["丙基硫氧嘧啶", "PTU"],
    aliasesEn: ["PTU", "Propycil"],
    pinyin: ["bingliuyangmiding", "bingliuyangmiding"],
    pinyinAbbr: "bly",
    category: "内分泌系统用药",
    therapeuticClass: "抗甲状腺药"
  },
  {
    id: "drug_075",
    nameZh: "奥氮平",
    nameEn: "Olanzapine",
    aliasesZh: ["再普乐", "奥氮平片"],
    aliasesEn: ["Zyprexa"],
    pinyin: ["aodanping", "aodanping"],
    pinyinAbbr: "adp",
    category: "神经系统用药",
    therapeuticClass: "非典型抗精神病药"
  },
  {
    id: "drug_076",
    nameZh: "利培酮",
    nameEn: "Risperidone",
    aliasesZh: ["维思通", "利培酮片"],
    aliasesEn: ["Risperdal"],
    pinyin: ["lipeitong", "lipeitong"],
    pinyinAbbr: "lpt",
    category: "神经系统用药",
    therapeuticClass: "非典型抗精神病药"
  },
  {
    id: "drug_077",
    nameZh: "喹硫平",
    nameEn: "Quetiapine",
    aliasesZh: ["思瑞康", "富马酸喹硫平"],
    aliasesEn: ["Seroquel"],
    pinyin: ["kuliuping", "kuliuping"],
    pinyinAbbr: "klp",
    category: "神经系统用药",
    therapeuticClass: "非典型抗精神病药"
  },
  {
    id: "drug_078",
    nameZh: "阿立哌唑",
    nameEn: "Aripiprazole",
    aliasesZh: ["安律凡", "阿立哌唑片"],
    aliasesEn: ["Abilify"],
    pinyin: ["alipaizuo", "alipaizuo"],
    pinyinAbbr: "alp",
    category: "神经系统用药",
    therapeuticClass: "非典型抗精神病药"
  },
  {
    id: "drug_079",
    nameZh: "氯氮平",
    nameEn: "Clozapine",
    aliasesZh: ["氯氮平片", "氯扎平"],
    aliasesEn: ["Clozaril", "FazaClo"],
    pinyin: ["lvdanping", "lvdanping"],
    pinyinAbbr: "ldp",
    category: "神经系统用药",
    therapeuticClass: "非典型抗精神病药"
  },
  {
    id: "drug_080",
    nameZh: "氟西汀",
    nameEn: "Fluoxetine",
    aliasesZh: ["百忧解", "氟西汀胶囊"],
    aliasesEn: ["Prozac", "Sarafem"],
    pinyin: ["fuxiting", "fuxiting"],
    pinyinAbbr: "fxt",
    category: "神经系统用药",
    therapeuticClass: "SSRI类抗抑郁药"
  },
  {
    id: "drug_081",
    nameZh: "帕罗西汀",
    nameEn: "Paroxetine",
    aliasesZh: ["赛乐特", "帕罗西汀片"],
    aliasesEn: ["Paxil", "Seroxat"],
    pinyin: ["paluoxiting", "paluoxiting"],
    pinyinAbbr: "plx",
    category: "神经系统用药",
    therapeuticClass: "SSRI类抗抑郁药"
  },
  {
    id: "drug_082",
    nameZh: "舍曲林",
    nameEn: "Sertraline",
    aliasesZh: ["左洛复", "舍曲林片"],
    aliasesEn: ["Zoloft"],
    pinyin: ["shequlin", "shequlin"],
    pinyinAbbr: "sql",
    category: "神经系统用药",
    therapeuticClass: "SSRI类抗抑郁药"
  },
  {
    id: "drug_083",
    nameZh: "西酞普兰",
    nameEn: "Citalopram",
    aliasesZh: ["喜普妙", "西酞普兰片"],
    aliasesEn: ["Celexa", "Cipramil"],
    pinyin: ["xitaipulan", "xitaipulan"],
    pinyinAbbr: "xtp",
    category: "神经系统用药",
    therapeuticClass: "SSRI类抗抑郁药"
  },
  {
    id: "drug_084",
    nameZh: "艾司西酞普兰",
    nameEn: "Escitalopram",
    aliasesZh: ["来士普", "艾司西酞普兰片"],
    aliasesEn: ["Lexapro", "Cipralex"],
    pinyin: ["aisixitaipulan", "aisixitaipulan"],
    pinyinAbbr: "asxt",
    category: "神经系统用药",
    therapeuticClass: "SSRI类抗抑郁药"
  },
  {
    id: "drug_085",
    nameZh: "文拉法辛",
    nameEn: "Venlafaxine",
    aliasesZh: ["怡诺思", "文拉法辛胶囊"],
    aliasesEn: ["Effexor"],
    pinyin: ["wenlafaxin", "wenlafaxin"],
    pinyinAbbr: "wlf",
    category: "神经系统用药",
    therapeuticClass: "SNRI类抗抑郁药"
  },
  {
    id: "drug_086",
    nameZh: "度洛西汀",
    nameEn: "Duloxetine",
    aliasesZh: ["欣百达", "度洛西汀胶囊"],
    aliasesEn: ["Cymbalta"],
    pinyin: ["duluoxiting", "duluoxiting"],
    pinyinAbbr: "dlx",
    category: "神经系统用药",
    therapeuticClass: "SNRI类抗抑郁药"
  },
  {
    id: "drug_087",
    nameZh: "米氮平",
    nameEn: "Mirtazapine",
    aliasesZh: ["瑞美隆", "米氮平片"],
    aliasesEn: ["Remeron"],
    pinyin: ["midanping", "midanping"],
    pinyinAbbr: "mdp",
    category: "神经系统用药",
    therapeuticClass: "NaSSA类抗抑郁药"
  },
  {
    id: "drug_088",
    nameZh: "安非他酮",
    nameEn: "Bupropion",
    aliasesZh: ["威博隽", "安非他酮缓释片"],
    aliasesEn: ["Wellbutrin", "Zyban"],
    pinyin: ["anfeitatong", "anfeitatong"],
    pinyinAbbr: "aft",
    category: "神经系统用药",
    therapeuticClass: "NDRI类抗抑郁药"
  },
  {
    id: "drug_089",
    nameZh: "阿普唑仑",
    nameEn: "Alprazolam",
    aliasesZh: ["佳静安定", "阿普唑仑片"],
    aliasesEn: ["Xanax"],
    pinyin: ["apuzuolun", "apuzuolun"],
    pinyinAbbr: "apz",
    category: "神经系统用药",
    therapeuticClass: "苯二氮卓类"
  },
  {
    id: "drug_090",
    nameZh: "劳拉西泮",
    nameEn: "Lorazepam",
    aliasesZh: ["罗拉", "劳拉西泮片"],
    aliasesEn: ["Ativan"],
    pinyin: ["laolaxipan", "laolaxipan"],
    pinyinAbbr: "llx",
    category: "神经系统用药",
    therapeuticClass: "苯二氮卓类"
  },
  {
    id: "drug_091",
    nameZh: "氯硝西泮",
    nameEn: "Clonazepam",
    aliasesZh: ["氯硝安定", "氯硝西泮片"],
    aliasesEn: ["Klonopin"],
    pinyin: ["lvxiaoxipan", "lvxiaoxipan"],
    pinyinAbbr: "lxx",
    category: "神经系统用药",
    therapeuticClass: "苯二氮卓类"
  },
  {
    id: "drug_092",
    nameZh: "地西泮",
    nameEn: "Diazepam",
    aliasesZh: ["安定", "地西泮片"],
    aliasesEn: ["Valium"],
    pinyin: ["dixipan", "dixipan"],
    pinyinAbbr: "dxp",
    category: "神经系统用药",
    therapeuticClass: "苯二氮卓类"
  },
  {
    id: "drug_093",
    nameZh: "艾司唑仑",
    nameEn: "Estazolam",
    aliasesZh: ["舒乐安定", "艾司唑仑片"],
    aliasesEn: ["Prosom"],
    pinyin: ["aisizuolun", "aisizuolun"],
    pinyinAbbr: "asz",
    category: "神经系统用药",
    therapeuticClass: "苯二氮卓类"
  },
  {
    id: "drug_094",
    nameZh: "唑吡坦",
    nameEn: "Zolpidem",
    aliasesZh: ["思诺思", "酒石酸唑吡坦"],
    aliasesEn: ["Ambien", "Stilnox"],
    pinyin: ["zuobitan", "zuobitan"],
    pinyinAbbr: "zbt",
    category: "神经系统用药",
    therapeuticClass: "非苯二氮卓类催眠药"
  },
  {
    id: "drug_095",
    nameZh: "佐匹克隆",
    nameEn: "Zopiclone",
    aliasesZh: ["忆梦返", "佐匹克隆片"],
    aliasesEn: ["Imovane", "Zimovane"],
    pinyin: ["zuopikelong", "zuopikelong"],
    pinyinAbbr: "zpk",
    category: "神经系统用药",
    therapeuticClass: "非苯二氮卓类催眠药"
  },
  {
    id: "drug_096",
    nameZh: "右佐匹克隆",
    nameEn: "Eszopiclone",
    aliasesZh: ["文飞", "右佐匹克隆片"],
    aliasesEn: ["Lunesta"],
    pinyin: ["youzuopikelong", "youzuopikelong"],
    pinyinAbbr: "yzp",
    category: "神经系统用药",
    therapeuticClass: "非苯二氮卓类催眠药"
  },
  {
    id: "drug_097",
    nameZh: "卡马西平",
    nameEn: "Carbamazepine",
    aliasesZh: ["得理多", "卡马西平片"],
    aliasesEn: ["Tegretol"],
    pinyin: ["kamaxiping", "kamaxiping"],
    pinyinAbbr: "kmx",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_098",
    nameZh: "丙戊酸钠",
    nameEn: "Sodium Valproate",
    aliasesZh: ["德巴金", "丙戊酸钠片"],
    aliasesEn: ["Depakote", "Epilim"],
    pinyin: ["bingwusuanna", "bingwusuanna"],
    pinyinAbbr: "bws",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_099",
    nameZh: "拉莫三嗪",
    nameEn: "Lamotrigine",
    aliasesZh: ["利必通", "拉莫三嗪片"],
    aliasesEn: ["Lamictal"],
    pinyin: ["lamosanqin", "lamosanqin"],
    pinyinAbbr: "lms",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_100",
    nameZh: "左乙拉西坦",
    nameEn: "Levetiracetam",
    aliasesZh: ["开浦兰", "左乙拉西坦片"],
    aliasesEn: ["Keppra"],
    pinyin: ["zuoyilaxitan", "zuoyilaxitan"],
    pinyinAbbr: "zyl",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_101",
    nameZh: "托吡酯",
    nameEn: "Topiramate",
    aliasesZh: ["妥泰", "托吡酯片"],
    aliasesEn: ["Topamax"],
    pinyin: ["tuobizhi", "tuobizhi"],
    pinyinAbbr: "tbz",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_102",
    nameZh: "加巴喷丁",
    nameEn: "Gabapentin",
    aliasesZh: ["迭力", "加巴喷丁胶囊"],
    aliasesEn: ["Neurontin"],
    pinyin: ["jiabapending", "jiabapending"],
    pinyinAbbr: "jbp",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_103",
    nameZh: "普瑞巴林",
    nameEn: "Pregabalin",
    aliasesZh: ["乐瑞卡", "普瑞巴林胶囊"],
    aliasesEn: ["Lyrica"],
    pinyin: ["puruilalin", "puruilalin"],
    pinyinAbbr: "prl",
    category: "神经系统用药",
    therapeuticClass: "抗癫痫药"
  },
  {
    id: "drug_104",
    nameZh: "多奈哌齐",
    nameEn: "Donepezil",
    aliasesZh: ["安理申", "多奈哌齐片"],
    aliasesEn: ["Aricept"],
    pinyin: ["duonaipaiqi", "duonaipaiqi"],
    pinyinAbbr: "dnp",
    category: "神经系统用药",
    therapeuticClass: "胆碱酯酶抑制剂"
  },
  {
    id: "drug_105",
    nameZh: "美金刚",
    nameEn: "Memantine",
    aliasesZh: ["易倍申", "美金刚片"],
    aliasesEn: ["Namenda", "Ebixa"],
    pinyin: ["meijingang", "meijingang"],
    pinyinAbbr: "mjg",
    category: "神经系统用药",
    therapeuticClass: "NMDA受体拮抗剂"
  },
  {
    id: "drug_106",
    nameZh: "左旋多巴",
    nameEn: "Levodopa",
    aliasesZh: ["左多巴", "左旋多巴片"],
    aliasesEn: ["L-Dopa", "Larodopa"],
    pinyin: ["zuoxuanduoba", "zuoxuanduoba"],
    pinyinAbbr: "zxd",
    category: "神经系统用药",
    therapeuticClass: "抗帕金森病药"
  },
  {
    id: "drug_107",
    nameZh: "卡比多巴/左旋多巴",
    nameEn: "Carbidopa/Levodopa",
    aliasesZh: ["息宁", "森福罗"],
    aliasesEn: ["Sinemet", "Parcopa"],
    pinyin: ["kabiduobazuoxuanduoba", "kabiduobazuoxuanduoba"],
    pinyinAbbr: "kbdzxd",
    category: "神经系统用药",
    therapeuticClass: "抗帕金森病药"
  },
  {
    id: "drug_108",
    nameZh: "普拉克索",
    nameEn: "Pramipexole",
    aliasesZh: ["森福罗", "普拉克索片"],
    aliasesEn: ["Mirapex", "Sifrol"],
    pinyin: ["pulakesuo", "pulakesuo"],
    pinyinAbbr: "plk",
    category: "神经系统用药",
    therapeuticClass: "抗帕金森病药"
  },
  {
    id: "drug_109",
    nameZh: "罗匹尼罗",
    nameEn: "Ropinirole",
    aliasesZh: ["力必平", "罗匹尼罗片"],
    aliasesEn: ["Requip"],
    pinyin: ["luopiniluo", "luopiniluo"],
    pinyinAbbr: "lpn",
    category: "神经系统用药",
    therapeuticClass: "抗帕金森病药"
  },
  {
    id: "drug_110",
    nameZh: "罗替戈汀",
    nameEn: "Rotigotine",
    aliasesZh: ["优普洛", "罗替戈汀贴片"],
    aliasesEn: ["Neupro"],
    pinyin: ["luotigeding", "luotigeding"],
    pinyinAbbr: "ltg",
    category: "神经系统用药",
    therapeuticClass: "抗帕金森病药"
  },
  {
    id: "drug_111",
    nameZh: "沙丁胺醇",
    nameEn: "Salbutamol",
    aliasesZh: ["万托林", "舒喘灵"],
    aliasesEn: ["Ventolin", "ProAir"],
    pinyin: ["shadinganchun", "shadinganchun"],
    pinyinAbbr: "sdn",
    category: "呼吸系统用药",
    therapeuticClass: "β2受体激动剂"
  },
  {
    id: "drug_112",
    nameZh: "特布他林",
    nameEn: "Terbutaline",
    aliasesZh: ["博利康尼", "特布他林片"],
    aliasesEn: ["Bricanyl", "Brethine"],
    pinyin: ["tebutalin", "tebutalin"],
    pinyinAbbr: "tbt",
    category: "呼吸系统用药",
    therapeuticClass: "β2受体激动剂"
  },
  {
    id: "drug_113",
    nameZh: "福莫特罗",
    nameEn: "Formoterol",
    aliasesZh: ["奥克斯", "福莫特罗吸入剂"],
    aliasesEn: ["Foradil", "Oxeze"],
    pinyin: ["fumoteluo", "fumoteluo"],
    pinyinAbbr: "fmt",
    category: "呼吸系统用药",
    therapeuticClass: "β2受体激动剂"
  },
  {
    id: "drug_114",
    nameZh: "沙美特罗",
    nameEn: "Salmeterol",
    aliasesZh: ["施立稳", "沙美特罗吸入剂"],
    aliasesEn: ["Serevent"],
    pinyin: ["shameiteluo", "shameiteluo"],
    pinyinAbbr: "smt",
    category: "呼吸系统用药",
    therapeuticClass: "β2受体激动剂"
  },
  {
    id: "drug_115",
    nameZh: "茚达特罗",
    nameEn: "Indacaterol",
    aliasesZh: ["昂润", "茚达特罗吸入剂"],
    aliasesEn: ["Arcapta", "Onbrez"],
    pinyin: ["yindateluo", "yindateluo"],
    pinyinAbbr: "ydt",
    category: "呼吸系统用药",
    therapeuticClass: "β2受体激动剂"
  },
  {
    id: "drug_116",
    nameZh: "异丙托溴铵",
    nameEn: "Ipratropium Bromide",
    aliasesZh: ["爱全乐", "异丙托溴铵气雾剂"],
    aliasesEn: ["Atrovent"],
    pinyin: ["yibingtuoxiuan", "yibingtuoxiuan"],
    pinyinAbbr: "ybtx",
    category: "呼吸系统用药",
    therapeuticClass: "抗胆碱药"
  },
  {
    id: "drug_117",
    nameZh: "噻托溴铵",
    nameEn: "Tiotropium Bromide",
    aliasesZh: ["思力华", "噻托溴铵吸入剂"],
    aliasesEn: ["Spiriva"],
    pinyin: ["saituoxiuuan", "saituoxiuuan"],
    pinyinAbbr: "stx",
    category: "呼吸系统用药",
    therapeuticClass: "抗胆碱药"
  },
  {
    id: "drug_118",
    nameZh: "布地奈德",
    nameEn: "Budesonide",
    aliasesZh: ["普米克", "雷诺考特"],
    aliasesEn: ["Pulmicort", "Rhinocort"],
    pinyin: ["budinaide", "budinaide"],
    pinyinAbbr: "bdn",
    category: "呼吸系统用药",
    therapeuticClass: "吸入性糖皮质激素"
  },
  {
    id: "drug_119",
    nameZh: "氟替卡松",
    nameEn: "Fluticasone",
    aliasesZh: ["辅舒酮", "氟替卡松吸入剂"],
    aliasesEn: ["Flovent", "Flixotide"],
    pinyin: ["futikasong", "futikasong"],
    pinyinAbbr: "ftk",
    category: "呼吸系统用药",
    therapeuticClass: "吸入性糖皮质激素"
  },
  {
    id: "drug_120",
    nameZh: "倍氯米松",
    nameEn: "Beclomethasone",
    aliasesZh: ["必可酮", "倍氯米松气雾剂"],
    aliasesEn: ["Qvar", "Beclovent"],
    pinyin: ["beilvmisong", "beilvmisong"],
    pinyinAbbr: "blm",
    category: "呼吸系统用药",
    therapeuticClass: "吸入性糖皮质激素"
  },
  {
    id: "drug_121",
    nameZh: "沙美特罗/氟替卡松",
    nameEn: "Salmeterol/Fluticasone",
    aliasesZh: ["舒利迭", "沙美特罗替卡松吸入剂"],
    aliasesEn: ["Advair", "Seretide"],
    pinyin: ["shameiteluofutikasong", "shameiteluofutikasong"],
    pinyinAbbr: "smtft",
    category: "呼吸系统用药",
    therapeuticClass: "复方制剂"
  },
  {
    id: "drug_122",
    nameZh: "布地奈德/福莫特罗",
    nameEn: "Budesonide/Formoterol",
    aliasesZh: ["信必可", "布地奈德福莫特罗吸入剂"],
    aliasesEn: ["Symbicort"],
    pinyin: ["budinaidefumoteluo", "budinaidefumoteluo"],
    pinyinAbbr: "bdnfmt",
    category: "呼吸系统用药",
    therapeuticClass: "复方制剂"
  },
  {
    id: "drug_123",
    nameZh: "孟鲁司特",
    nameEn: "Montelukast",
    aliasesZh: ["顺尔宁", "孟鲁司特钠片"],
    aliasesEn: ["Singulair"],
    pinyin: ["menglusite", "menglusite"],
    pinyinAbbr: "mls",
    category: "呼吸系统用药",
    therapeuticClass: "白三烯受体拮抗剂"
  },
  {
    id: "drug_124",
    nameZh: "茶碱",
    nameEn: "Theophylline",
    aliasesZh: ["氨茶碱", "茶碱缓释片"],
    aliasesEn: ["Theo-Dur", "Uniphyl"],
    pinyin: ["chajian", "chajian"],
    pinyinAbbr: "cj",
    category: "呼吸系统用药",
    therapeuticClass: "甲基黄嘌呤类"
  },
  {
    id: "drug_125",
    nameZh: "氯雷他定",
    nameEn: "Loratadine",
    aliasesZh: ["开瑞坦", "氯雷他定片"],
    aliasesEn: ["Claritin", "Clarityn"],
    pinyin: ["lvleitading", "lvleitading"],
    pinyinAbbr: "llt",
    category: "抗过敏药",
    therapeuticClass: "抗组胺药"
  },
  {
    id: "drug_126",
    nameZh: "西替利嗪",
    nameEn: "Cetirizine",
    aliasesZh: ["仙特明", "西替利嗪片"],
    aliasesEn: ["Zyrtec"],
    pinyin: ["xitilixin", "xitilixin"],
    pinyinAbbr: "xtl",
    category: "抗过敏药",
    therapeuticClass: "抗组胺药"
  },
  {
    id: "drug_127",
    nameZh: "非索非那定",
    nameEn: "Fexofenadine",
    aliasesZh: ["艾来", "非索非那定片"],
    aliasesEn: ["Allegra"],
    pinyin: ["feisuofeinading", "feisuofeinading"],
    pinyinAbbr: "fsf",
    category: "抗过敏药",
    therapeuticClass: "抗组胺药"
  },
  {
    id: "drug_128",
    nameZh: "依巴斯汀",
    nameEn: "Ebastine",
    aliasesZh: ["开思亭", "依巴斯汀片"],
    aliasesEn: ["Kestine"],
    pinyin: ["yibasiting", "yibasiting"],
    pinyinAbbr: "ybs",
    category: "抗过敏药",
    therapeuticClass: "抗组胺药"
  },
  {
    id: "drug_129",
    nameZh: "氯苯那敏",
    nameEn: "Chlorphenamine",
    aliasesZh: ["扑尔敏", "氯苯吡胺"],
    aliasesEn: ["Piriton", "Chlor-Trimeton"],
    pinyin: ["lvbennamin", "lvbennamin"],
    pinyinAbbr: "lbn",
    category: "抗过敏药",
    therapeuticClass: "抗组胺药"
  },
  {
    id: "drug_130",
    nameZh: "泼尼松",
    nameEn: "Prednisone",
    aliasesZh: ["强的松", "泼尼松片"],
    aliasesEn: ["Deltasone", "Prednisone Intensol"],
    pinyin: ["ponisong", "ponisong"],
    pinyinAbbr: "pns",
    category: "激素类药物",
    therapeuticClass: "糖皮质激素"
  },
  {
    id: "drug_131",
    nameZh: "泼尼松龙",
    nameEn: "Prednisolone",
    aliasesZh: ["强的松龙", "泼尼松龙片"],
    aliasesEn: ["Prelone", "Orapred"],
    pinyin: ["ponisonglong", "ponisonglong"],
    pinyinAbbr: "pnsl",
    category: "激素类药物",
    therapeuticClass: "糖皮质激素"
  },
  {
    id: "drug_132",
    nameZh: "甲泼尼龙",
    nameEn: "Methylprednisolone",
    aliasesZh: ["美卓乐", "甲泼尼龙片"],
    aliasesEn: ["Medrol", "Solu-Medrol"],
    pinyin: ["jiaponilong", "jiaponilong"],
    pinyinAbbr: "jpnl",
    category: "激素类药物",
    therapeuticClass: "糖皮质激素"
  },
  {
    id: "drug_133",
    nameZh: "地塞米松",
    nameEn: "Dexamethasone",
    aliasesZh: ["氟美松", "地塞米松片"],
    aliasesEn: ["Decadron", "DexPak"],
    pinyin: ["disaimisong", "disaimisong"],
    pinyinAbbr: "dsm",
    category: "激素类药物",
    therapeuticClass: "糖皮质激素"
  },
  {
    id: "drug_134",
    nameZh: "氢化可的松",
    nameEn: "Hydrocortisone",
    aliasesZh: ["皮质醇", "氢化可的松片"],
    aliasesEn: ["Cortef", "Solu-Cortef"],
    pinyin: ["qinghuakedesong", "qinghuakedesong"],
    pinyinAbbr: "qhkd",
    category: "激素类药物",
    therapeuticClass: "糖皮质激素"
  },
  {
    id: "drug_135",
    nameZh: "别嘌醇",
    nameEn: "Allopurinol",
    aliasesZh: ["别嘌呤醇", "痛风宁"],
    aliasesEn: ["Zyloprim", "Aloprim"],
    pinyin: ["biepiaochn", "biepiaochn"],
    pinyinAbbr: "bp",
    category: "代谢系统用药",
    therapeuticClass: "抗痛风药"
  },
  {
    id: "drug_136",
    nameZh: "非布司他",
    nameEn: "Febuxostat",
    aliasesZh: ["优立通", "非布司他片"],
    aliasesEn: ["Uloric", "Adenuric"],
    pinyin: ["feibusita", "feibusita"],
    pinyinAbbr: "fbs",
    category: "代谢系统用药",
    therapeuticClass: "抗痛风药"
  },
  {
    id: "drug_137",
    nameZh: "德拉玛尼",
    nameEn: "Delamanid",
    aliasesZh: ["德尔提", "Deltyba"],
    aliasesEn: ["Deltyba"],
    pinyin: ["delamani", "delamani"],
    pinyinAbbr: "dlm",
    category: "抗感染药物",
    therapeuticClass: "抗结核药"
  },
  {
    id: "drug_138",
    nameZh: "秋水仙碱",
    nameEn: "Colchicine",
    aliasesZh: ["秋水仙素", "秋水仙碱片"],
    aliasesEn: ["Colcrys", "Mitigare"],
    pinyin: ["qiushuixianjian", "qiushuixianjian"],
    pinyinAbbr: "qsx",
    category: "代谢系统用药",
    therapeuticClass: "抗痛风药"
  },
  {
    id: "drug_138",
    nameZh: "苯溴马隆",
    nameEn: "Benzbromarone",
    aliasesZh: ["立加利仙", "苯溴马隆片"],
    aliasesEn: ["Narcaricin", "Urinorm"],
    pinyin: ["benxiumalong", "benxiumalong"],
    pinyinAbbr: "bxm",
    category: "代谢系统用药",
    therapeuticClass: "抗痛风药"
  },
  {
    id: "drug_139",
    nameZh: "阿仑膦酸钠",
    nameEn: "Alendronate Sodium",
    aliasesZh: ["福善美", "阿仑膦酸钠片"],
    aliasesEn: ["Fosamax"],
    pinyin: ["alungusuanna", "alungusuanna"],
    pinyinAbbr: "algs",
    category: "骨骼系统用药",
    therapeuticClass: "双膦酸盐类"
  },
  {
    id: "drug_140",
    nameZh: "唑来膦酸",
    nameEn: "Zoledronic Acid",
    aliasesZh: ["密固达", "唑来膦酸注射液"],
    aliasesEn: ["Reclast", "Zometa"],
    pinyin: ["zuolailinsuan", "zuolailinsuan"],
    pinyinAbbr: "zll",
    category: "骨骼系统用药",
    therapeuticClass: "双膦酸盐类"
  },
  {
    id: "drug_141",
    nameZh: "利塞膦酸钠",
    nameEn: "Risedronate Sodium",
    aliasesZh: ["安妥良", "利塞膦酸钠片"],
    aliasesEn: ["Actonel"],
    pinyin: ["lisailinsuanna", "lisailinsuanna"],
    pinyinAbbr: "lsls",
    category: "骨骼系统用药",
    therapeuticClass: "双膦酸盐类"
  },
  {
    id: "drug_142",
    nameZh: "伊班膦酸钠",
    nameEn: "Ibandronate Sodium",
    aliasesZh: ["邦罗力", "伊班膦酸钠注射液"],
    aliasesEn: ["Boniva"],
    pinyin: ["yibanlinsuanna", "yibanlinsuanna"],
    pinyinAbbr: "ybl",
    category: "骨骼系统用药",
    therapeuticClass: "双膦酸盐类"
  },
  {
    id: "drug_143",
    nameZh: "碳酸钙/维生素D",
    nameEn: "Calcium Carbonate/Vitamin D",
    aliasesZh: ["钙尔奇", "碳酸钙D3片"],
    aliasesEn: ["Caltrate", "Os-Cal"],
    pinyin: ["tansuangaiweishengsuD", "tansuangaiweishengsuD"],
    pinyinAbbr: "tsgvd",
    category: "骨骼系统用药",
    therapeuticClass: "钙剂"
  },
  {
    id: "drug_144",
    nameZh: "骨化三醇",
    nameEn: "Calcitriol",
    aliasesZh: ["罗盖全", "骨化三醇胶囊"],
    aliasesEn: ["Rocaltrol"],
    pinyin: ["guhuasanchun", "guhuasanchun"],
    pinyinAbbr: "ghs",
    category: "骨骼系统用药",
    therapeuticClass: "维生素D类似物"
  },
  {
    id: "drug_145",
    nameZh: "阿法骨化醇",
    nameEn: "Alfacalcidol",
    aliasesZh: ["阿法迪三", "阿法骨化醇片"],
    aliasesEn: ["One-Alpha"],
    pinyin: ["afaguhuachun", "afaguhuachun"],
    pinyinAbbr: "afg",
    category: "骨骼系统用药",
    therapeuticClass: "维生素D类似物"
  },
  {
    id: "drug_146",
    nameZh: "氯喹",
    nameEn: "Chloroquine",
    aliasesZh: ["磷酸氯喹", "氯喹片"],
    aliasesEn: ["Aralen"],
    pinyin: ["lvkui", "lvkui"],
    pinyinAbbr: "lk",
    category: "抗寄生虫药",
    therapeuticClass: "抗疟药"
  },
  {
    id: "drug_147",
    nameZh: "羟氯喹",
    nameEn: "Hydroxychloroquine",
    aliasesZh: ["硫酸羟氯喹", "纷乐"],
    aliasesEn: ["Plaquenil"],
    pinyin: ["qianglvkui", "qianglvkui"],
    pinyinAbbr: "qlk",
    category: "抗寄生虫药",
    therapeuticClass: "抗疟药"
  },
  {
    id: "drug_148",
    nameZh: "甲氨蝶呤",
    nameEn: "Methotrexate",
    aliasesZh: ["氨甲蝶呤", "甲氨蝶呤片"],
    aliasesEn: ["Trexall", "Rheumatrex"],
    pinyin: ["jiaandieling", "jiaandieling"],
    pinyinAbbr: "jad",
    category: "抗肿瘤药",
    therapeuticClass: "抗代谢药"
  },
  {
    id: "drug_149",
    nameZh: "环磷酰胺",
    nameEn: "Cyclophosphamide",
    aliasesZh: ["癌得星", "环磷酰胺片"],
    aliasesEn: ["Cytoxan", "Neosar"],
    pinyin: ["huanlinxianan", "huanlinxianan"],
    pinyinAbbr: "hlx",
    category: "抗肿瘤药",
    therapeuticClass: "烷化剂"
  },
  {
    id: "drug_150",
    nameZh: "氟尿嘧啶",
    nameEn: "Fluorouracil",
    aliasesZh: ["5-氟尿嘧啶", "5-FU"],
    aliasesEn: ["Adrucil", "5-FU"],
    pinyin: ["funiaomiding", "funiaomiding"],
    pinyinAbbr: "fnm",
    category: "抗肿瘤药",
    therapeuticClass: "抗代谢药"
  }
];

export function searchDrugs(query: string, limit: number = 10): DrugMapping[] {
  if (!query || query.trim() === '') {
    return drugMappings.slice(0, limit);
  }
  
  const normalizedQuery = query.toLowerCase().trim();
  
  const results = drugMappings.filter(drug => {
    if (drug.nameZh.toLowerCase().includes(normalizedQuery)) return true;
    if (drug.nameEn.toLowerCase().includes(normalizedQuery)) return true;
    if (drug.aliasesZh.some(alias => alias.toLowerCase().includes(normalizedQuery))) return true;
    if (drug.aliasesEn.some(alias => alias.toLowerCase().includes(normalizedQuery))) return true;
    if (drug.pinyin.some(p => p.toLowerCase().includes(normalizedQuery))) return true;
    if (drug.pinyinAbbr.toLowerCase().includes(normalizedQuery)) return true;
    return false;
  });
  
  const sortedResults = results.sort((a, b) => {
    const aStartsWith = a.nameZh.toLowerCase().startsWith(normalizedQuery) || 
                        a.nameEn.toLowerCase().startsWith(normalizedQuery);
    const bStartsWith = b.nameZh.toLowerCase().startsWith(normalizedQuery) || 
                        b.nameEn.toLowerCase().startsWith(normalizedQuery);
    
    if (aStartsWith && !bStartsWith) return -1;
    if (!aStartsWith && bStartsWith) return 1;
    return 0;
  });
  
  return sortedResults.slice(0, limit);
}

export function getDrugById(id: string): DrugMapping | undefined {
  return drugMappings.find(drug => drug.id === id);
}

export function getDrugByName(name: string): DrugMapping | undefined {
  const normalizedName = name.toLowerCase().trim();
  
  return drugMappings.find(drug => 
    drug.nameZh.toLowerCase() === normalizedName ||
    drug.nameEn.toLowerCase() === normalizedName ||
    drug.aliasesZh.some(alias => alias.toLowerCase() === normalizedName) ||
    drug.aliasesEn.some(alias => alias.toLowerCase() === normalizedName)
  );
}

export function getBilingualName(drug: DrugMapping): { zh: string; en: string } {
  return {
    zh: drug.nameZh,
    en: drug.nameEn
  };
}

export function formatBilingualDisplay(drug: DrugMapping): string {
  return `${drug.nameZh} (${drug.nameEn})`;
}
