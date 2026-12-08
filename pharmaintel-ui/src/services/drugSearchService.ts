import { searchDrugs, DrugMapping } from '../data/drugMappings';

export type DrugSource = 'local' | 'inn' | 'inn_brand' | 'inn_prefix' | 'matcher' | 'fda' | 'ema' | 'external';

export interface ExtendedDrugResult {
  id: string;
  nameZh: string;
  nameEn: string;
  inn?: string;
  category?: string;
  therapeuticClass?: string;
  aliasesZh?: string[];
  aliasesEn?: string[];
  source: DrugSource;
  confidence: number;
}

export class DrugSearchService {
  private abortController: AbortController | null = null;
  private searchVersion = 0;
  private apiBase: string;

  constructor(apiBase: string) {
    this.apiBase = apiBase;
  }

  async searchAPI(query: string): Promise<ExtendedDrugResult[]> {
    const controller = new AbortController();
    try {
      if (this.abortController) {
        this.abortController.abort();
      }

      this.abortController = controller;

      const response = await fetch(
        `${this.apiBase}/api/drugs/search?q=${encodeURIComponent(query)}&limit=15`,
        {
          signal: controller.signal,
          headers: {
            'Accept': 'application/json',
          }
        }
      );

      if (!response.ok) {
        throw new Error(`API error: ${response.status}`);
      }

      const data = await response.json();
      if (controller.signal.aborted) return [];

      return (data.results || []).map((item: any, index: number) => ({
        id: item.id || `api_${item.nameEn || item.name_en || item.nameZh || item.name_zh || item.inn || query}_${index}`,
        nameZh: item.nameZh || item.name_zh || '',
        nameEn: item.nameEn || item.name_en || item.inn || '',
        inn: item.inn || item.nameEn || item.name_en,
        category: item.category || '',
        therapeuticClass: item.therapeuticClass || '',
        aliasesZh: item.aliasesZh || [],
        aliasesEn: item.aliasesEn || [],
        source: item.source || 'inn',
        confidence: item.confidence ?? 0.8
      }));
    } catch (error) {
      if ((error as Error).name === 'AbortError') {
        return [];
      }
      console.warn('[DrugSearch] API search failed:', error);
      return [];
    } finally {
      if (this.abortController === controller) this.abortController = null;
    }
  }

  convertToLocalFormat(drug: DrugMapping): ExtendedDrugResult {
    return {
      id: drug.id,
      nameZh: drug.nameZh,
      nameEn: drug.nameEn,
      category: drug.category,
      therapeuticClass: drug.therapeuticClass,
      aliasesZh: drug.aliasesZh,
      aliasesEn: drug.aliasesEn,
      source: 'local',
      confidence: 1.0
    };
  }

  mergeAndDeduplicateResults(
    localResults: DrugMapping[],
    apiResults: ExtendedDrugResult[]
  ): ExtendedDrugResult[] {
    const merged: ExtendedDrugResult[] = [];
    const seenIds = new Set<string>();
    // INN is an ingredient hint. It cannot identify salts, formulations, brands
    // or Chinese-only candidates; keep their complete displayed names distinct.
    const identityKey = (drug: ExtendedDrugResult) => {
      const normalize = (name: string) => name.trim().replace(/\s+/g, ' ').toLowerCase();
      const names = [normalize(drug.nameEn), normalize(drug.nameZh)];
      return names.some(Boolean) ? JSON.stringify(names) : `id:${drug.id}`;
    };

    localResults.forEach(drug => {
      const converted = this.convertToLocalFormat(drug);
      const key = identityKey(converted);
      if (!seenIds.has(key)) {
        seenIds.add(key);
        merged.push(converted);
      }
    });

    apiResults.forEach(result => {
      const key = identityKey(result);
      if (!seenIds.has(key)) {
        seenIds.add(key);
        merged.push(result);
      }
    });

    merged.sort((a, b) => {
      if (a.source === 'local' && b.source !== 'local') return -1;
      if (b.source === 'local' && a.source !== 'local') return 1;
      return b.confidence - a.confidence;
    });

    return merged;
  }

  async search(query: string): Promise<{
    results: ExtendedDrugResult[];
    sources: string[];
  }> {
    const version = ++this.searchVersion;
    const localResults = searchDrugs(query, 8);
    const apiResults = await this.searchAPI(query);
    if (version !== this.searchVersion) return { results: [], sources: [] };
    const sources = [...new Set(apiResults.map(r => r.source))];
    const merged = this.mergeAndDeduplicateResults(localResults, apiResults);

    return {
      results: merged.slice(0, 12),
      sources
    };
  }

  cancel() {
    this.searchVersion += 1;
    if (this.abortController) {
      this.abortController.abort();
      this.abortController = null;
    }
  }
}
