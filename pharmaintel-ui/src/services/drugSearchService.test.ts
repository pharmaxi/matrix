import { afterEach, describe, expect, it, vi } from 'vitest';
import { DrugSearchService, type ExtendedDrugResult } from './drugSearchService';

const result = (id: string, nameEn: string, nameZh = ''): ExtendedDrugResult => ({ id, nameEn, nameZh, inn: 'warfarin', source: 'external', confidence: 0.8 });

describe('DrugSearchService suggestion identity', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('keeps different complete salts, formulations and Chinese-only names even with a common INN', () => {
    const service = new DrugSearchService('');
    const candidates = [
      result('sodium', 'Warfarin sodium', '华法林钠'),
      result('potassium', 'Warfarin potassium', '华法林钾'),
      result('release', 'Warfarin sodium extended release', '华法林钠缓释片'),
      result('cn-a', '', '独立甲药'), result('cn-b', '', '独立乙药'),
    ];
    expect(service.mergeAndDeduplicateResults([], candidates).map(item => item.id)).toEqual(candidates.map(item => item.id));
  });

  it('removes only duplicate complete displayed names', () => {
    const service = new DrugSearchService('');
    expect(service.mergeAndDeduplicateResults([], [result('a', 'Warfarin sodium', '华法林钠'), result('b', 'warfarin   sodium', '华法林钠')])).toHaveLength(1);
  });

  it('preserves Chinese-only API candidates and zero confidence', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ results: [{ nameZh: '独立甲药', confidence: 0 }, { nameZh: '独立乙药' }] }) }));
    const found = await new DrugSearchService('').searchAPI('独立');
    expect(found.map(item => item.nameEn)).toEqual(['', '']);
    expect(found.map(item => item.nameZh)).toEqual(['独立甲药', '独立乙药']);
    expect(found[0].confidence).toBe(0);
    expect(found[0].id).not.toBe(found[1].id);
  });

  it('ignores an older response even if the network implementation ignores abort', async () => {
    let finishOld!: (value: unknown) => void;
    const old = new Promise(resolve => { finishOld = resolve; });
    const fetchMock = vi.fn().mockReturnValueOnce(old).mockResolvedValueOnce({ ok: true, json: async () => ({ results: [result('new', 'New drug sodium')] }) });
    vi.stubGlobal('fetch', fetchMock);
    const service = new DrugSearchService('');
    const first = service.search('Old drug');
    const second = service.search('New drug sodium');
    expect((await second).results[0].id).toBe('new');
    finishOld({ ok: true, json: async () => ({ results: [result('old', 'Old drug')] }) });
    expect(await first).toEqual({ results: [], sources: [] });
    expect(fetchMock.mock.calls[0][1].signal.aborted).toBe(true);
  });

  it('cancels a pending request without allowing its local suggestions to return', async () => {
    let finish!: (value: unknown) => void;
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => new Promise(resolve => { finish = resolve; })));
    const service = new DrugSearchService('');
    const pending = service.search('Aspirin');
    service.cancel();
    finish({ ok: true, json: async () => ({ results: [] }) });
    expect(await pending).toEqual({ results: [], sources: [] });
  });
});
