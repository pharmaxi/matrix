import { describe, expect, it } from 'vitest';
import { historyStatus, isFinishedSource, retrievalStatus, sourceStats, taskSourceProgress } from './sourceProgress';
import type { TaskStatus } from './api';

describe('retrieval progress and history', () => {
  it.each([
    [{ status: 'success', coverage: { state: 'partial' } }, 'partial'],
    [{ status: 'success', coverage: { search_complete: false } }, 'partial'],
    [{ status: 'success', coverage: { truncated: true } }, 'partial'],
    [{ status: 'success', coverage: { retrieved: 1, total_hits: 50 } }, 'partial'],
    [{ status: 'error', coverage: { state: 'partial' } }, 'error'],
    [{ status: 'not_found', coverage: { search_complete: false } }, 'not_found'],
    [{ status: 'success', coverage: { retrieved: true, total_hits: 50 } }, 'success'],
    [{ status: 'success' }, 'success'],
  ])('does not confuse source status and coverage: %j', (data, expected) => {
    expect(retrievalStatus(data)).toBe(expected);
  });

  it('counts partial as ended and separately from success', () => {
    const sources = [{ status: 'partial' }, { status: 'success' }];
    expect(isFinishedSource('partial')).toBe(true);
    expect(sourceStats(sources)).toMatchObject({ total: 2, completed: 2, partial: 1, success: 1, percentage: 100 });
    expect(historyStatus('DONE', sources)).toBe('PARTIAL');
    expect(historyStatus('ERROR', sources)).toBe('ERROR');
    expect(historyStatus('DONE', [])).toBe('PARTIAL');
  });

  it('repairs old progress success using saved result coverage without mutating the raw source', () => {
    const raw = { status: 'success', coverage: { search_complete: false } };
    const task = { status: 'DONE', sources_progress: [{ id: 'health_canada', name: 'Health Canada', status: 'success', message: 'old success' }], result: { data: { health_canada: raw } } } as unknown as TaskStatus;
    expect(taskSourceProgress(task)[0]).toMatchObject({ status: 'partial', message: expect.stringContaining('查询已结束') });
    expect(raw.status).toBe('success');
  });

  it('reconstructs statuses for older completed results without source progress', () => {
    const task = { status: 'DONE', result: { data: { ema: { status: 'success', coverage: { truncated: true } } } } } as unknown as TaskStatus;
    expect(taskSourceProgress(task)).toEqual([{ id: 'ema', name: 'ema', status: 'partial', message: expect.stringContaining('覆盖仍有缺口') }]);
  });
  it('does not count local library or private metadata as online source completion', () => {
    const task = { status: 'DONE', result: { data: { health_canada: { status: 'success', coverage: { search_complete: false } }, reference_library: { status: 'success' }, _audit: { status: 'success' } } } } as unknown as TaskStatus;
    const progress = taskSourceProgress(task);
    expect(progress.map(source => source.id)).toEqual(['health_canada']);
    expect(sourceStats(progress)).toMatchObject({ total: 1, success: 0, partial: 1, completed: 1 });
  });
  it('supports old canonical source aliases without duplicating an online source', () => {
    const task = { status: 'DONE', result: { data: { fda: { status: 'success' }, fda_drugs: { status: 'success' }, fda_guidance: { status: 'success', coverage: { truncated: true } } } } } as unknown as TaskStatus;
    expect(taskSourceProgress(task).map(source => [source.id, source.status])).toEqual([['fda', 'success'], ['fda_guid', 'partial']]);
  });
  it('resolves the runtime consistency ID against legacy result keys in fallback and explicit progress', () => {
    const result = { data: { cde_consistency: { status: 'success', coverage: { search_complete: false } } } };
    const fallback = { status: 'DONE', result } as unknown as TaskStatus;
    const explicit = { ...fallback, sources_progress: [{ id: 'cde_yzxpj', name: 'CDE', status: 'success', message: 'legacy success' }] } as TaskStatus;
    expect(taskSourceProgress(fallback)[0]).toMatchObject({ id: 'cde_yzxpj', status: 'partial' });
    expect(taskSourceProgress(explicit)[0]).toMatchObject({ id: 'cde_yzxpj', status: 'partial' });
  });
});
