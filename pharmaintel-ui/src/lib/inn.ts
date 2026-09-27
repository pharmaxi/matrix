/**
 * inn.ts — INN 中英文对照工具
 * 前端仅负责显示中文药名，不发网络请求
 */

import { INN_TO_CN, CN_TO_INN, BRAND_TO_INN } from "./inn_data";

// INN → 中文（前端静态版本）
export function innToCn(inn: string): string {
  return INN_TO_CN[inn.toLowerCase()] ?? inn;
}

// 中文名 → INN（前端静态版本）
export function cnToInn(cn: string): string {
  return CN_TO_INN[cn] ?? cn;
}

// 标准化药名（英文 INN 统一小写）
export function normalizeName(name: string): string {
  if (!name) return "";
  const lower = name.toLowerCase().trim();
  if (INN_TO_CN[lower]) return lower;
  if (BRAND_TO_INN[lower]) return BRAND_TO_INN[lower];
  if (CN_TO_INN[name.trim()]) return CN_TO_INN[name.trim()];
  return lower;
}

// 判断是否已识别（INN 或中文）
export function isKnownDrug(name: string): boolean {
  if (!name) return false;
  const n = normalizeName(name);
  return Boolean(INN_TO_CN[n] || CN_TO_INN[name.trim()]);
}

// 获取中文名称（找不到返回原名）
export function getCnName(name: string): string {
  const n = normalizeName(name);
  return INN_TO_CN[n] ?? CN_TO_INN[name] ?? name;
}

// 获取 INN（找不到返回原名）
export function getInnName(name: string): string {
  const n = normalizeName(name);
  return n;
}

// 常见药品 INN 列表（用于示例按钮）
export const EXAMPLE_DRUGS: { inn: string; cn: string }[] = [
  { inn: "empagliflozin",  cn: "恩格列净" },
  { inn: "nifedipine",    cn: "硝苯地平" },
  { inn: "metformin",      cn: "二甲双胍" },
  { inn: "dapagliflozin",  cn: "达格列净" },
  { inn: "sitagliptin",    cn: "西格列汀" },
  { inn: "atorvastatin",    cn: "阿托伐他汀" },
  { inn: "rivaroxaban",    cn: "利伐沙班" },
  { inn: "apixaban",       cn: "阿哌沙班" },
  { inn: "empagliflozin",  cn: "恩格列净" },
  { inn: "dulaglutide",    cn: "度拉糖肽" },
  { inn: "semaglutide",    cn: "司美格鲁肽" },
  { inn: "liraglutide",    cn: "利拉鲁肽" },
];
