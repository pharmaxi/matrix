import { DrugMapping } from './drugMappings';

export interface SpecificationOption {
  id: string;
  specZh: string;
  specEn: string;
  dosageForm: string;
  frequency: string;
  commonUse: boolean;
  popularity: number;
}

export interface DrugSpecRecommendation {
  drugId: string;
  specifications: SpecificationOption[];
}

export const dosageFormMap: Record<string, string> = {
  tablet: "片剂",
  capsule: "胶囊剂",
  injection: "注射剂",
  syrup: "糖浆剂",
  suspension: "混悬剂",
  solution: "溶液剂",
  cream: "乳膏剂",
  ointment: "软膏剂",
  gel: "凝胶剂",
  patch: "贴剂",
  inhaler: "吸入剂",
  spray: "喷雾剂",
  drops: "滴眼剂",
  suppository: "栓剂",
  granule: "颗粒剂",
  powder: "粉剂",
  tablet_er: "缓释片",
  tablet_sr: "控释片",
  tablet_chewable: "咀嚼片",
  tablet_dispersible: "分散片",
  tablet_sublingual: "舌下片",
  capsule_er: "缓释胶囊",
  injection_iv: "静脉注射",
  injection_im: "肌肉注射",
  injection_sc: "皮下注射"
};

export const drugSpecRecommendations: DrugSpecRecommendation[] = [
  {
    drugId: "drug_001",
    specifications: [
      { id: "asp_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "asp_002", specZh: "75mg", specEn: "75mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "asp_003", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "asp_004", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "按需使用", commonUse: false, popularity: 70 },
      { id: "asp_005", specZh: "81mg", specEn: "81mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 88 }
    ]
  },
  {
    drugId: "drug_002",
    specifications: [
      { id: "ibu_001", specZh: "400mg", specEn: "400mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 95 },
      { id: "ibu_002", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "ibu_003", specZh: "600mg", specEn: "600mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 75 },
      { id: "ibu_004", specZh: "100mg/5ml", specEn: "100mg/5ml", dosageForm: "suspension", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "ibu_005", specZh: "300mg", specEn: "300mg", dosageForm: "capsule", frequency: "每日三次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_003",
    specifications: [
      { id: "par_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 98 },
      { id: "par_002", specZh: "325mg", specEn: "325mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "par_003", specZh: "650mg", specEn: "650mg", dosageForm: "tablet_er", frequency: "每8小时一次", commonUse: false, popularity: 65 },
      { id: "par_004", specZh: "120mg/5ml", specEn: "120mg/5ml", dosageForm: "syrup", frequency: "按需使用", commonUse: true, popularity: 80 },
      { id: "par_005", specZh: "250mg/5ml", specEn: "250mg/5ml", dosageForm: "suspension", frequency: "按需使用", commonUse: true, popularity: 75 }
    ]
  },
  {
    drugId: "drug_004",
    specifications: [
      { id: "amx_001", specZh: "500mg", specEn: "500mg", dosageForm: "capsule", frequency: "每日三次", commonUse: true, popularity: 95 },
      { id: "amx_002", specZh: "250mg", specEn: "250mg", dosageForm: "capsule", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "amx_003", specZh: "875mg", specEn: "875mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 },
      { id: "amx_004", specZh: "125mg/5ml", specEn: "125mg/5ml", dosageForm: "suspension", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "amx_005", specZh: "250mg/5ml", specEn: "250mg/5ml", dosageForm: "suspension", frequency: "每日三次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_005",
    specifications: [
      { id: "cfc_001", specZh: "250mg", specEn: "250mg", dosageForm: "capsule", frequency: "每日三次", commonUse: true, popularity: 95 },
      { id: "cfc_002", specZh: "500mg", specEn: "500mg", dosageForm: "capsule", frequency: "每日三次", commonUse: false, popularity: 75 },
      { id: "cfc_003", specZh: "125mg/5ml", specEn: "125mg/5ml", dosageForm: "suspension", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "cfc_004", specZh: "375mg", specEn: "375mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_006",
    specifications: [
      { id: "cft_001", specZh: "1g", specEn: "1g", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "cft_002", specZh: "2g", specEn: "2g", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "cft_003", specZh: "250mg", specEn: "250mg", dosageForm: "injection_im", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "cft_004", specZh: "500mg", specEn: "500mg", dosageForm: "injection_iv", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_007",
    specifications: [
      { id: "azm_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "azm_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "azm_003", specZh: "600mg", specEn: "600mg", dosageForm: "suspension", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "azm_004", specZh: "200mg/5ml", specEn: "200mg/5ml", dosageForm: "suspension", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "azm_005", specZh: "1g", specEn: "1g", dosageForm: "powder", frequency: "单次服用", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_008",
    specifications: [
      { id: "clr_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "clr_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "clr_003", specZh: "500mg", specEn: "500mg", dosageForm: "capsule_er", frequency: "每日一次", commonUse: false, popularity: 75 },
      { id: "clr_004", specZh: "125mg/5ml", specEn: "125mg/5ml", dosageForm: "suspension", frequency: "每日两次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_009",
    specifications: [
      { id: "lvf_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lvf_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lvf_003", specZh: "750mg", specEn: "750mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "lvf_004", specZh: "500mg/100ml", specEn: "500mg/100ml", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_010",
    specifications: [
      { id: "mxf_001", specZh: "400mg", specEn: "400mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "mxf_002", specZh: "400mg/250ml", specEn: "400mg/250ml", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_011",
    specifications: [
      { id: "mtz_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 95 },
      { id: "mtz_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "mtz_003", specZh: "400mg", specEn: "400mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 },
      { id: "mtz_004", specZh: "500mg/100ml", specEn: "500mg/100ml", dosageForm: "injection_iv", frequency: "每日三次", commonUse: true, popularity: 80 },
      { id: "mtz_005", specZh: "200mg/5ml", specEn: "200mg/5ml", dosageForm: "suspension", frequency: "每日三次", commonUse: true, popularity: 75 }
    ]
  },
  {
    drugId: "drug_012",
    specifications: [
      { id: "omp_001", specZh: "20mg", specEn: "20mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 98 },
      { id: "omp_002", specZh: "40mg", specEn: "40mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "omp_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "omp_004", specZh: "40mg", specEn: "40mg", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_013",
    specifications: [
      { id: "lns_001", specZh: "30mg", specEn: "30mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lns_002", specZh: "15mg", specEn: "15mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lns_003", specZh: "60mg", specEn: "60mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_014",
    specifications: [
      { id: "rbp_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "rbp_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "rbp_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_015",
    specifications: [
      { id: "ptp_001", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "ptp_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "ptp_003", specZh: "40mg", specEn: "40mg", dosageForm: "injection_iv", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_016",
    specifications: [
      { id: "emp_001", specZh: "40mg", specEn: "40mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "emp_002", specZh: "20mg", specEn: "20mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 90 }
    ]
  },
  {
    drugId: "drug_017",
    specifications: [
      { id: "cmt_001", specZh: "400mg", specEn: "400mg", dosageForm: "tablet", frequency: "每日四次", commonUse: true, popularity: 85 },
      { id: "cmt_002", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日四次", commonUse: true, popularity: 80 },
      { id: "cmt_003", specZh: "800mg", specEn: "800mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "cmt_004", specZh: "300mg/5ml", specEn: "300mg/5ml", dosageForm: "syrup", frequency: "每日四次", commonUse: true, popularity: 70 }
    ]
  },
  {
    drugId: "drug_018",
    specifications: [
      { id: "rnt_001", specZh: "150mg", specEn: "150mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "rnt_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "rnt_003", specZh: "75mg", specEn: "75mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_019",
    specifications: [
      { id: "fmt_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "fmt_002", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "fmt_003", specZh: "40mg/5ml", specEn: "40mg/5ml", dosageForm: "suspension", frequency: "每日两次", commonUse: true, popularity: 75 }
    ]
  },
  {
    drugId: "drug_020",
    specifications: [
      { id: "aml_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 98 },
      { id: "aml_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "aml_003", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_021",
    specifications: [
      { id: "nfp_001", specZh: "30mg", specEn: "30mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "nfp_002", specZh: "60mg", specEn: "60mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "nfp_003", specZh: "30mg", specEn: "30mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "nfp_004", specZh: "90mg", specEn: "90mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_022",
    specifications: [
      { id: "flp_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "flp_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "flp_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_024",
    specifications: [
      { id: "mtl_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "mtl_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "mtl_003", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "mtl_004", specZh: "47.5mg", specEn: "47.5mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "mtl_005", specZh: "95mg", specEn: "95mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_025",
    specifications: [
      { id: "bsl_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "bsl_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "bsl_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_026",
    specifications: [
      { id: "cvl_001", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "cvl_002", specZh: "12.5mg", specEn: "12.5mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "cvl_003", specZh: "6.25mg", specEn: "6.25mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 },
      { id: "cvl_004", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_027",
    specifications: [
      { id: "atl_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "atl_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "atl_003", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_028",
    specifications: [
      { id: "ppl_001", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "ppl_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 80 },
      { id: "ppl_003", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 },
      { id: "ppl_004", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_029",
    specifications: [
      { id: "lsn_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lsn_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "lsn_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "lsn_004", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_030",
    specifications: [
      { id: "enp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "enp_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "enp_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "enp_004", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_031",
    specifications: [
      { id: "pdp_001", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "pdp_002", specZh: "8mg", specEn: "8mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "pdp_003", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_032",
    specifications: [
      { id: "bnp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "bnp_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "bnp_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "bnp_004", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_033",
    specifications: [
      { id: "fxp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "fxp_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "fxp_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_034",
    specifications: [
      { id: "lst_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lst_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lst_003", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_035",
    specifications: [
      { id: "vst_001", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "vst_002", specZh: "160mg", specEn: "160mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "vst_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "vst_004", specZh: "320mg", specEn: "320mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_036",
    specifications: [
      { id: "ibs_001", specZh: "150mg", specEn: "150mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "ibs_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "ibs_003", specZh: "75mg", specEn: "75mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_037",
    specifications: [
      { id: "cds_001", specZh: "8mg", specEn: "8mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "cds_002", specZh: "16mg", specEn: "16mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "cds_003", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "cds_004", specZh: "32mg", specEn: "32mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_038",
    specifications: [
      { id: "tms_001", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "tms_002", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "tms_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_039",
    specifications: [
      { id: "atv_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "atv_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "atv_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "atv_004", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_040",
    specifications: [
      { id: "rsv_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "rsv_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "rsv_003", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "rsv_004", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_041",
    specifications: [
      { id: "smv_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "smv_002", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "smv_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "smv_004", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_042",
    specifications: [
      { id: "prv_001", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "prv_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "prv_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_043",
    specifications: [
      { id: "lov_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lov_002", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "lov_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_044",
    specifications: [
      { id: "clp_001", specZh: "75mg", specEn: "75mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 98 },
      { id: "clp_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "单次负荷剂量", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_046",
    specifications: [
      { id: "wrf_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "按INR调整", commonUse: true, popularity: 90 },
      { id: "wrf_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "按INR调整", commonUse: true, popularity: 85 },
      { id: "wrf_003", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "按INR调整", commonUse: false, popularity: 65 },
      { id: "wrf_004", specZh: "3mg", specEn: "3mg", dosageForm: "tablet", frequency: "按INR调整", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_047",
    specifications: [
      { id: "rvx_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "rvx_002", specZh: "15mg", specEn: "15mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "rvx_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_048",
    specifications: [
      { id: "dbg_001", specZh: "150mg", specEn: "150mg", dosageForm: "capsule", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "dbg_002", specZh: "110mg", specEn: "110mg", dosageForm: "capsule", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "dbg_003", specZh: "75mg", specEn: "75mg", dosageForm: "capsule", frequency: "每日两次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_049",
    specifications: [
      { id: "apx_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "apx_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "apx_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_050",
    specifications: [
      { id: "mtf_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 98 },
      { id: "mtf_002", specZh: "850mg", specEn: "850mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "mtf_003", specZh: "1000mg", specEn: "1000mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 80 },
      { id: "mtf_004", specZh: "500mg", specEn: "500mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "mtf_005", specZh: "750mg", specEn: "750mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_051",
    specifications: [
      { id: "glm_001", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "glm_002", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "glm_003", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "glm_004", specZh: "6mg", specEn: "6mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_052",
    specifications: [
      { id: "glc_001", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "glc_002", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "glc_003", specZh: "30mg", specEn: "30mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "glc_004", specZh: "60mg", specEn: "60mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_053",
    specifications: [
      { id: "glb_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "glb_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "glb_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_054",
    specifications: [
      { id: "rpg_001", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日三次餐前", commonUse: true, popularity: 90 },
      { id: "rpg_002", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日三次餐前", commonUse: true, popularity: 85 },
      { id: "rpg_003", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "每日三次餐前", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_055",
    specifications: [
      { id: "ntg_001", specZh: "120mg", specEn: "120mg", dosageForm: "tablet", frequency: "每日三次餐前", commonUse: true, popularity: 90 },
      { id: "ntg_002", specZh: "60mg", specEn: "60mg", dosageForm: "tablet", frequency: "每日三次餐前", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_056",
    specifications: [
      { id: "pio_001", specZh: "15mg", specEn: "15mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "pio_002", specZh: "30mg", specEn: "30mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "pio_003", specZh: "45mg", specEn: "45mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_057",
    specifications: [
      { id: "sit_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "sit_002", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "sit_003", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_058",
    specifications: [
      { id: "lin_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 }
    ]
  },
  {
    drugId: "drug_059",
    specifications: [
      { id: "sax_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "sax_002", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_060",
    specifications: [
      { id: "alo_001", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "alo_002", specZh: "12.5mg", specEn: "12.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "alo_003", specZh: "6.25mg", specEn: "6.25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_061",
    specifications: [
      { id: "dap_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "dap_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_062",
    specifications: [
      { id: "emp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "emp_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_063",
    specifications: [
      { id: "can_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "can_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_064",
    specifications: [
      { id: "lir_001", specZh: "0.6mg", specEn: "0.6mg", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lir_002", specZh: "1.2mg", specEn: "1.2mg", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "lir_003", specZh: "1.8mg", specEn: "1.8mg", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lir_004", specZh: "3.0mg", specEn: "3.0mg", dosageForm: "injection_sc", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_065",
    specifications: [
      { id: "sem_001", specZh: "0.25mg", specEn: "0.25mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: true, popularity: 85 },
      { id: "sem_002", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: true, popularity: 90 },
      { id: "sem_003", specZh: "1.0mg", specEn: "1.0mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: true, popularity: 95 },
      { id: "sem_004", specZh: "2.0mg", specEn: "2.0mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_066",
    specifications: [
      { id: "exe_001", specZh: "5mcg", specEn: "5mcg", dosageForm: "injection_sc", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "exe_002", specZh: "10mcg", specEn: "10mcg", dosageForm: "injection_sc", frequency: "每日两次", commonUse: true, popularity: 90 }
    ]
  },
  {
    drugId: "drug_067",
    specifications: [
      { id: "dul_001", specZh: "0.75mg", specEn: "0.75mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: true, popularity: 90 },
      { id: "dul_002", specZh: "1.5mg", specEn: "1.5mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: true, popularity: 95 }
    ]
  },
  {
    drugId: "drug_068",
    specifications: [
      { id: "glr_001", specZh: "100U/ml", specEn: "100U/ml", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "glr_002", specZh: "300U/ml", specEn: "300U/ml", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_069",
    specifications: [
      { id: "ias_001", specZh: "100U/ml", specEn: "100U/ml", dosageForm: "injection_sc", frequency: "餐前即刻", commonUse: true, popularity: 95 }
    ]
  },
  {
    drugId: "drug_070",
    specifications: [
      { id: "ils_001", specZh: "100U/ml", specEn: "100U/ml", dosageForm: "injection_sc", frequency: "餐前15分钟", commonUse: true, popularity: 95 }
    ]
  },
  {
    drugId: "drug_071",
    specifications: [
      { id: "idt_001", specZh: "100U/ml", specEn: "100U/ml", dosageForm: "injection_sc", frequency: "每日一次", commonUse: true, popularity: 90 }
    ]
  },
  {
    drugId: "drug_072",
    specifications: [
      { id: "lvt_001", specZh: "50mcg", specEn: "50mcg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "lvt_002", specZh: "100mcg", specEn: "100mcg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lvt_003", specZh: "25mcg", specEn: "25mcg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "lvt_004", specZh: "75mcg", specEn: "75mcg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "lvt_005", specZh: "125mcg", specEn: "125mcg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_073",
    specifications: [
      { id: "mtm_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "mtm_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_074",
    specifications: [
      { id: "ptu_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "ptu_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_075",
    specifications: [
      { id: "olz_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "olz_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "olz_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "olz_004", specZh: "10mg", specEn: "10mg", dosageForm: "tablet_dispersible", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_076",
    specifications: [
      { id: "rsp_001", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "rsp_002", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "rsp_003", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "rsp_004", specZh: "3mg", specEn: "3mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_077",
    specifications: [
      { id: "qtp_001", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "qtp_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "qtp_003", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "qtp_004", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 },
      { id: "qtp_005", specZh: "300mg", specEn: "300mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_078",
    specifications: [
      { id: "arp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "arp_002", specZh: "15mg", specEn: "15mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "arp_003", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "arp_004", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_079",
    specifications: [
      { id: "clz_001", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "clz_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_080",
    specifications: [
      { id: "flx_001", specZh: "20mg", specEn: "20mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "flx_002", specZh: "10mg", specEn: "10mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "flx_003", specZh: "40mg", specEn: "40mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "flx_004", specZh: "60mg", specEn: "60mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_081",
    specifications: [
      { id: "prx_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "prx_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "prx_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_082",
    specifications: [
      { id: "srt_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "srt_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "srt_003", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_083",
    specifications: [
      { id: "ctl_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "ctl_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "ctl_003", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_084",
    specifications: [
      { id: "esc_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "esc_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "esc_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_085",
    specifications: [
      { id: "vnf_001", specZh: "75mg", specEn: "75mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "vnf_002", specZh: "37.5mg", specEn: "37.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "vnf_003", specZh: "150mg", specEn: "150mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "vnf_004", specZh: "225mg", specEn: "225mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_086",
    specifications: [
      { id: "dlx_001", specZh: "30mg", specEn: "30mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "dlx_002", specZh: "60mg", specEn: "60mg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "dlx_003", specZh: "20mg", specEn: "20mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "dlx_004", specZh: "90mg", specEn: "90mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_087",
    specifications: [
      { id: "mrt_001", specZh: "15mg", specEn: "15mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "mrt_002", specZh: "30mg", specEn: "30mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "mrt_003", specZh: "7.5mg", specEn: "7.5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "mrt_004", specZh: "45mg", specEn: "45mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_088",
    specifications: [
      { id: "bup_001", specZh: "150mg", specEn: "150mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "bup_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "bup_003", specZh: "100mg", specEn: "100mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_089",
    specifications: [
      { id: "alp_001", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 90 },
      { id: "alp_002", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "alp_003", specZh: "0.25mg", specEn: "0.25mg", dosageForm: "tablet", frequency: "按需使用", commonUse: false, popularity: 70 },
      { id: "alp_004", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "按需使用", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_090",
    specifications: [
      { id: "lor_001", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 90 },
      { id: "lor_002", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "lor_003", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "按需使用", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_091",
    specifications: [
      { id: "cln_001", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "cln_002", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "cln_003", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_092",
    specifications: [
      { id: "diz_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 90 },
      { id: "diz_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "diz_003", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "按需使用", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_093",
    specifications: [
      { id: "esz_001", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 90 },
      { id: "esz_002", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_094",
    specifications: [
      { id: "zol_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 95 },
      { id: "zol_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_095",
    specifications: [
      { id: "zop_001", specZh: "7.5mg", specEn: "7.5mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 90 },
      { id: "zop_002", specZh: "3.75mg", specEn: "3.75mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_096",
    specifications: [
      { id: "esz_001", specZh: "3mg", specEn: "3mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 90 },
      { id: "esz_002", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: true, popularity: 85 },
      { id: "esz_003", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "睡前服用", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_097",
    specifications: [
      { id: "cbz_001", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "cbz_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "cbz_003", specZh: "400mg", specEn: "400mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_098",
    specifications: [
      { id: "svp_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "svp_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "svp_003", specZh: "1000mg", specEn: "1000mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_099",
    specifications: [
      { id: "lam_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "lam_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lam_003", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "lam_004", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_100",
    specifications: [
      { id: "lev_001", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "lev_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "lev_003", specZh: "750mg", specEn: "750mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 65 },
      { id: "lev_004", specZh: "1000mg", specEn: "1000mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_101",
    specifications: [
      { id: "top_001", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "top_002", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "top_003", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "top_004", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_102",
    specifications: [
      { id: "gbp_001", specZh: "300mg", specEn: "300mg", dosageForm: "capsule", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "gbp_002", specZh: "100mg", specEn: "100mg", dosageForm: "capsule", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "gbp_003", specZh: "400mg", specEn: "400mg", dosageForm: "capsule", frequency: "每日三次", commonUse: false, popularity: 70 },
      { id: "gbp_004", specZh: "600mg", specEn: "600mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_103",
    specifications: [
      { id: "prg_001", specZh: "75mg", specEn: "75mg", dosageForm: "capsule", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "prg_002", specZh: "150mg", specEn: "150mg", dosageForm: "capsule", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "prg_003", specZh: "50mg", specEn: "50mg", dosageForm: "capsule", frequency: "每日两次", commonUse: false, popularity: 70 },
      { id: "prg_004", specZh: "300mg", specEn: "300mg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_104",
    specifications: [
      { id: "dnp_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "dnp_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "dnp_003", specZh: "23mg", specEn: "23mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_105",
    specifications: [
      { id: "mem_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "mem_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "mem_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_106",
    specifications: [
      { id: "lvd_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "lvd_002", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 }
    ]
  },
  {
    drugId: "drug_107",
    specifications: [
      { id: "cbl_001", specZh: "25/100mg", specEn: "25/100mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 95 },
      { id: "cbl_002", specZh: "25/250mg", specEn: "25/250mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "cbl_003", specZh: "50/200mg", specEn: "50/200mg", dosageForm: "tablet_er", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_108",
    specifications: [
      { id: "pmx_001", specZh: "0.25mg", specEn: "0.25mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "pmx_002", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "pmx_003", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 65 },
      { id: "pmx_004", specZh: "0.125mg", specEn: "0.125mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_109",
    specifications: [
      { id: "rpn_001", specZh: "0.25mg", specEn: "0.25mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 90 },
      { id: "rpn_002", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "rpn_003", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 65 },
      { id: "rpn_004", specZh: "2mg", specEn: "2mg", dosageForm: "tablet_er", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_110",
    specifications: [
      { id: "rtg_001", specZh: "2mg/24h", specEn: "2mg/24h", dosageForm: "patch", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "rtg_002", specZh: "4mg/24h", specEn: "4mg/24h", dosageForm: "patch", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "rtg_003", specZh: "6mg/24h", specEn: "6mg/24h", dosageForm: "patch", frequency: "每日一次", commonUse: false, popularity: 65 },
      { id: "rtg_004", specZh: "8mg/24h", specEn: "8mg/24h", dosageForm: "patch", frequency: "每日一次", commonUse: false, popularity: 55 }
    ]
  },
  {
    drugId: "drug_111",
    specifications: [
      { id: "slb_001", specZh: "100mcg/喷", specEn: "100mcg/puff", dosageForm: "inhaler", frequency: "按需使用", commonUse: true, popularity: 95 },
      { id: "slb_002", specZh: "2.5mg/2.5ml", specEn: "2.5mg/2.5ml", dosageForm: "solution", frequency: "按需使用", commonUse: true, popularity: 85 },
      { id: "slb_003", specZh: "5mg/2.5ml", specEn: "5mg/2.5ml", dosageForm: "solution", frequency: "按需使用", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_112",
    specifications: [
      { id: "trb_001", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "trb_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 80 },
      { id: "trb_003", specZh: "500mcg/喷", specEn: "500mcg/puff", dosageForm: "inhaler", frequency: "按需使用", commonUse: true, popularity: 90 }
    ]
  },
  {
    drugId: "drug_113",
    specifications: [
      { id: "frm_001", specZh: "12mcg/喷", specEn: "12mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "frm_002", specZh: "4.5mcg/喷", specEn: "4.5mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "frm_003", specZh: "9mcg/喷", specEn: "9mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_114",
    specifications: [
      { id: "smt_001", specZh: "50mcg/喷", specEn: "50mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "smt_002", specZh: "25mcg/喷", specEn: "25mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_115",
    specifications: [
      { id: "ind_001", specZh: "75mcg", specEn: "75mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "ind_002", specZh: "150mcg", specEn: "150mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_116",
    specifications: [
      { id: "ipr_001", specZh: "20mcg/喷", specEn: "20mcg/puff", dosageForm: "inhaler", frequency: "每日四次", commonUse: true, popularity: 90 },
      { id: "ipr_002", specZh: "500mcg/2ml", specEn: "500mcg/2ml", dosageForm: "solution", frequency: "每日四次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_117",
    specifications: [
      { id: "tio_001", specZh: "18mcg", specEn: "18mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "tio_002", specZh: "2.5mcg", specEn: "2.5mcg", dosageForm: "solution", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "tio_003", specZh: "5mcg", specEn: "5mcg", dosageForm: "solution", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_118",
    specifications: [
      { id: "bud_001", specZh: "200mcg/喷", specEn: "200mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "bud_002", specZh: "100mcg/喷", specEn: "100mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "bud_003", specZh: "0.5mg/2ml", specEn: "0.5mg/2ml", dosageForm: "suspension", frequency: "每日一次", commonUse: true, popularity: 80 },
      { id: "bud_004", specZh: "1mg/2ml", specEn: "1mg/2ml", dosageForm: "suspension", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_119",
    specifications: [
      { id: "flt_001", specZh: "250mcg/喷", specEn: "250mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "flt_002", specZh: "125mcg/喷", specEn: "125mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "flt_003", specZh: "50mcg/喷", specEn: "50mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_120",
    specifications: [
      { id: "bcl_001", specZh: "100mcg/喷", specEn: "100mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "bcl_002", specZh: "200mcg/喷", specEn: "200mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 80 },
      { id: "bcl_003", specZh: "50mcg/喷", specEn: "50mcg/puff", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_121",
    specifications: [
      { id: "smf_001", specZh: "50/250mcg", specEn: "50/250mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 90 },
      { id: "smf_002", specZh: "50/100mcg", specEn: "50/100mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "smf_003", specZh: "50/500mcg", specEn: "50/500mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_122",
    specifications: [
      { id: "bff_001", specZh: "160/4.5mcg", specEn: "160/4.5mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 95 },
      { id: "bff_002", specZh: "80/4.5mcg", specEn: "80/4.5mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "bff_003", specZh: "320/9mcg", specEn: "320/9mcg", dosageForm: "inhaler", frequency: "每日两次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_123",
    specifications: [
      { id: "mnt_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "mnt_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet_chewable", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "mnt_003", specZh: "4mg", specEn: "4mg", dosageForm: "tablet_chewable", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_124",
    specifications: [
      { id: "thp_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet_sr", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "thp_002", specZh: "200mg", specEn: "200mg", dosageForm: "tablet_sr", frequency: "每日两次", commonUse: true, popularity: 80 },
      { id: "thp_003", specZh: "300mg", specEn: "300mg", dosageForm: "tablet_sr", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_125",
    specifications: [
      { id: "lor_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "lor_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "lor_003", specZh: "5mg/5ml", specEn: "5mg/5ml", dosageForm: "syrup", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_126",
    specifications: [
      { id: "cet_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "cet_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "cet_003", specZh: "5mg/5ml", specEn: "5mg/5ml", dosageForm: "syrup", frequency: "每日一次", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_127",
    specifications: [
      { id: "fex_001", specZh: "180mg", specEn: "180mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "fex_002", specZh: "60mg", specEn: "60mg", dosageForm: "tablet", frequency: "每日两次", commonUse: true, popularity: 85 },
      { id: "fex_003", specZh: "30mg", specEn: "30mg", dosageForm: "tablet", frequency: "每日两次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_128",
    specifications: [
      { id: "eba_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "eba_002", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_129",
    specifications: [
      { id: "clp_001", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "每日三次", commonUse: true, popularity: 85 },
      { id: "clp_002", specZh: "2mg", specEn: "2mg", dosageForm: "tablet", frequency: "每日三次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_130",
    specifications: [
      { id: "prd_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 90 },
      { id: "prd_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 85 },
      { id: "prd_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 70 },
      { id: "prd_004", specZh: "1mg", specEn: "1mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 65 },
      { id: "prd_005", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_131",
    specifications: [
      { id: "pdl_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 90 },
      { id: "pdl_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 85 },
      { id: "pdl_003", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_132",
    specifications: [
      { id: "mpl_001", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 90 },
      { id: "mpl_002", specZh: "16mg", specEn: "16mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 85 },
      { id: "mpl_003", specZh: "8mg", specEn: "8mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 70 },
      { id: "mpl_004", specZh: "40mg", specEn: "40mg", dosageForm: "injection_iv", frequency: "按需调整", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_133",
    specifications: [
      { id: "dxm_001", specZh: "0.75mg", specEn: "0.75mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 90 },
      { id: "dxm_002", specZh: "4mg", specEn: "4mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 85 },
      { id: "dxm_003", specZh: "1.5mg", specEn: "1.5mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 70 },
      { id: "dxm_004", specZh: "6mg", specEn: "6mg", dosageForm: "tablet", frequency: "按需调整", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_134",
    specifications: [
      { id: "hdc_001", specZh: "20mg", specEn: "20mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 85 },
      { id: "hdc_002", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "按需调整", commonUse: true, popularity: 80 },
      { id: "hdc_003", specZh: "100mg", specEn: "100mg", dosageForm: "injection_iv", frequency: "按需调整", commonUse: true, popularity: 75 }
    ]
  },
  {
    drugId: "drug_135",
    specifications: [
      { id: "all_001", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "all_002", specZh: "300mg", specEn: "300mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "all_003", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_136",
    specifications: [
      { id: "fbx_001", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "fbx_002", specZh: "80mg", specEn: "80mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "fbx_003", specZh: "120mg", specEn: "120mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_137",
    specifications: [
      { id: "clc_001", specZh: "0.5mg", specEn: "0.5mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 90 },
      { id: "clc_002", specZh: "0.6mg", specEn: "0.6mg", dosageForm: "tablet", frequency: "按需使用", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_138",
    specifications: [
      { id: "bnz_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "bnz_002", specZh: "100mg", specEn: "100mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_139",
    specifications: [
      { id: "aln_001", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "aln_002", specZh: "70mg", specEn: "70mg", dosageForm: "tablet", frequency: "每周一次", commonUse: true, popularity: 95 },
      { id: "aln_003", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: false, popularity: 70 },
      { id: "aln_004", specZh: "40mg", specEn: "40mg", dosageForm: "tablet", frequency: "每周一次", commonUse: false, popularity: 60 }
    ]
  },
  {
    drugId: "drug_140",
    specifications: [
      { id: "zol_001", specZh: "5mg/100ml", specEn: "5mg/100ml", dosageForm: "injection_iv", frequency: "每年一次", commonUse: true, popularity: 90 },
      { id: "zol_002", specZh: "4mg/100ml", specEn: "4mg/100ml", dosageForm: "injection_iv", frequency: "每年一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_141",
    specifications: [
      { id: "ris_001", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "ris_002", specZh: "35mg", specEn: "35mg", dosageForm: "tablet_er", frequency: "每周一次", commonUse: true, popularity: 90 },
      { id: "ris_003", specZh: "150mg", specEn: "150mg", dosageForm: "tablet_er", frequency: "每月一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_142",
    specifications: [
      { id: "ibn_001", specZh: "150mg", specEn: "150mg", dosageForm: "tablet", frequency: "每月一次", commonUse: true, popularity: 90 },
      { id: "ibn_002", specZh: "3mg/3ml", specEn: "3mg/3ml", dosageForm: "injection_iv", frequency: "每三月一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_143",
    specifications: [
      { id: "clc_001", specZh: "600mg/400IU", specEn: "600mg/400IU", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 95 },
      { id: "clc_002", specZh: "500mg/200IU", specEn: "500mg/200IU", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_144",
    specifications: [
      { id: "clc_001", specZh: "0.25mcg", specEn: "0.25mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "clc_002", specZh: "0.5mcg", specEn: "0.5mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_145",
    specifications: [
      { id: "afc_001", specZh: "0.25mcg", specEn: "0.25mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "afc_002", specZh: "0.5mcg", specEn: "0.5mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: true, popularity: 85 },
      { id: "afc_003", specZh: "1mcg", specEn: "1mcg", dosageForm: "capsule", frequency: "每日一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_146",
    specifications: [
      { id: "chl_001", specZh: "250mg", specEn: "250mg", dosageForm: "tablet", frequency: "每周一次", commonUse: true, popularity: 85 },
      { id: "chl_002", specZh: "500mg", specEn: "500mg", dosageForm: "tablet", frequency: "每周一次", commonUse: false, popularity: 70 }
    ]
  },
  {
    drugId: "drug_147",
    specifications: [
      { id: "hyd_001", specZh: "200mg", specEn: "200mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 90 },
      { id: "hyd_002", specZh: "400mg", specEn: "400mg", dosageForm: "tablet", frequency: "每日一次", commonUse: true, popularity: 85 }
    ]
  },
  {
    drugId: "drug_148",
    specifications: [
      { id: "mtx_001", specZh: "2.5mg", specEn: "2.5mg", dosageForm: "tablet", frequency: "每周一次", commonUse: true, popularity: 90 },
      { id: "mtx_002", specZh: "5mg", specEn: "5mg", dosageForm: "tablet", frequency: "每周一次", commonUse: true, popularity: 85 },
      { id: "mtx_003", specZh: "10mg", specEn: "10mg", dosageForm: "tablet", frequency: "每周一次", commonUse: false, popularity: 70 },
      { id: "mtx_004", specZh: "15mg", specEn: "15mg", dosageForm: "injection_sc", frequency: "每周一次", commonUse: false, popularity: 65 }
    ]
  },
  {
    drugId: "drug_149",
    specifications: [
      { id: "cyc_001", specZh: "50mg", specEn: "50mg", dosageForm: "tablet", frequency: "按方案调整", commonUse: true, popularity: 85 },
      { id: "cyc_002", specZh: "25mg", specEn: "25mg", dosageForm: "tablet", frequency: "按方案调整", commonUse: false, popularity: 70 },
      { id: "cyc_003", specZh: "500mg", specEn: "500mg", dosageForm: "injection_iv", frequency: "按方案调整", commonUse: true, popularity: 80 }
    ]
  },
  {
    drugId: "drug_150",
    specifications: [
      { id: "flu_001", specZh: "500mg", specEn: "500mg", dosageForm: "injection_iv", frequency: "按方案调整", commonUse: true, popularity: 90 },
      { id: "flu_002", specZh: "1000mg", specEn: "1000mg", dosageForm: "injection_iv", frequency: "按方案调整", commonUse: true, popularity: 85 },
      { id: "flu_003", specZh: "250mg", specEn: "250mg", dosageForm: "injection_iv", frequency: "按方案调整", commonUse: false, popularity: 65 }
    ]
  }
];

export function getSpecificationsForDrug(drugId: string): SpecificationOption[] {
  const recommendation = drugSpecRecommendations.find(r => r.drugId === drugId);
  return recommendation ? recommendation.specifications : [];
}

export function getSpecificationsByDosageForm(drugId: string, dosageForm: string): SpecificationOption[] {
  const specs = getSpecificationsForDrug(drugId);
  return specs.filter(spec => spec.dosageForm === dosageForm);
}

export function getRecommendedSpecifications(drug: DrugMapping, dosageForm?: string, limit: number = 5): SpecificationOption[] {
  let specs = getSpecificationsForDrug(drug.id);
  
  if (dosageForm) {
    specs = specs.filter(spec => spec.dosageForm === dosageForm);
  }
  
  return specs
    .sort((a, b) => {
      if (a.commonUse !== b.commonUse) {
        return a.commonUse ? -1 : 1;
      }
      return b.popularity - a.popularity;
    })
    .slice(0, limit);
}

export function formatSpecificationDisplay(spec: SpecificationOption): string {
  const dosageFormZh = dosageFormMap[spec.dosageForm] || spec.dosageForm;
  return `${spec.specZh} ${dosageFormZh}`;
}

export function formatSpecificationBilingual(spec: SpecificationOption): string {
  const dosageFormZh = dosageFormMap[spec.dosageForm] || spec.dosageForm;
  return `${spec.specZh} ${dosageFormZh} (${spec.specEn} ${spec.dosageForm})`;
}
