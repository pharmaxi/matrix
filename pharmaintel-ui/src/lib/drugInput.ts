import type { DrugMapping } from '../data/drugMappings';
import type { ExtendedDrugResult } from '../services/drugSearchService';

export type DrugSuggestion = DrugMapping | ExtendedDrugResult;

export const hasChineseName = (value: string): boolean => /\p{Script=Han}/u.test(value);

// Input is a search term, not a confirmed drug identity. Preserve the language,
// spelling, salt and formulation; only surrounding whitespace is removed.
export function drugQueryNames(input: string, selected: DrugSuggestion | null) {
  const drugName = input.trim();
  return {
    drugName,
    drugNameCn: hasChineseName(drugName) ? drugName : selected?.nameZh.trim() || undefined,
  };
}

export function suggestionInputName(input: string, drug: DrugSuggestion): string {
  return hasChineseName(input)
    ? drug.nameZh.trim() || drug.nameEn.trim()
    : drug.nameEn.trim() || drug.nameZh.trim();
}

export function suggestionAsMapping(drug: DrugSuggestion): DrugMapping {
  return {
    ...drug,
    aliasesZh: drug.aliasesZh ?? [],
    aliasesEn: drug.aliasesEn ?? [],
    pinyin: 'pinyin' in drug ? drug.pinyin : [],
    pinyinAbbr: 'pinyinAbbr' in drug ? drug.pinyinAbbr : '',
    category: drug.category ?? '',
    therapeuticClass: drug.therapeuticClass ?? '',
  };
}

// Allows a custom strength to be entered without selecting a suggestion. The
// private ID cannot match the local recommendation catalogue.
export function customInputMapping(input: string): DrugMapping | null {
  const name = input.trim();
  if (!name) return null;
  return {
    id: `typed-input:${name}`,
    nameZh: hasChineseName(name) ? name : '',
    nameEn: hasChineseName(name) ? '' : name,
    aliasesZh: [], aliasesEn: [], pinyin: [], pinyinAbbr: '',
    category: '', therapeuticClass: '',
  };
}
