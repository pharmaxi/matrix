import type { DataSourceProgress, DataSourceStatusType, TaskStatus } from './api';

function record(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
}

/** Same retrieval criteria as the report; no medical or human approval inference. */
export function retrievalStatus(value: unknown): DataSourceStatusType {
  const data = record(value);
  if (!data) return 'error';
  const state = data.status;
  const coverage = record(data.coverage);
  if (state === 'success' && coverage) {
    if (coverage.truncated || coverage.search_complete === false || coverage.state === 'partial') return 'partial';
    const retrieved = coverage.retrieved;
    const total = coverage.total_hits;
    if (typeof retrieved === 'number' && typeof total === 'number' && retrieved < total) return 'partial';
  }
  return state === 'success' || state === 'partial' || state === 'not_found' || state === 'pending' || state === 'running' ? state : 'error';
}

export function isFinishedSource(status: string): boolean {
  return ['success', 'partial', 'error', 'not_found'].includes(status);
}

export function sourceStats(sources: Array<{ status: string }>) {
  const total = sources.length;
  const count = (status: string) => sources.filter(source => source.status === status).length;
  const success = count('success'), partial = count('partial'), error = count('error'), notFound = count('not_found');
  const running = count('running'), pending = count('pending');
  const completed = success + partial + error + notFound;
  return { total, success, partial, error, notFound, running, pending, completed, percentage: total ? Math.round(completed / total * 100) : 0 };
}

const RESULT_KEYS: Record<string, string[]> = {
  fda: ['fda', 'fda_drugs'], fda_drugs: ['fda_drugs', 'fda'],
  fda_guid: ['fda_guid', 'fda_guidance'], fda_guidance: ['fda_guidance', 'fda_guid'],
  cde_trials: ['cde_trials', 'cde'], cde_consistency: ['cde_yzxpj', 'cde_consistency'],
  cde_yzxpj: ['cde_yzxpj', 'cde_consistency'],
};
const CANONICAL_RESULT_IDS: Record<string, string> = {
  fda_drugs: 'fda', fda_guidance: 'fda_guid', cde: 'cde_trials', cde_consistency: 'cde_yzxpj',
};

export function taskSourceProgress(task: TaskStatus): DataSourceProgress[] {
  const data = task.result?.data as Record<string, unknown> | undefined;
  const fallbackIds = [...new Set(Object.keys(data || {}).filter(id => id !== 'reference_library' && !id.startsWith('_')).map(id => CANONICAL_RESULT_IDS[id] || id))];
  const progress = task.sources_progress?.length ? task.sources_progress : fallbackIds.map(id => ({ id, name: id, status: 'pending' as const, message: '' }));
  return progress.map(source => {
    const keys = RESULT_KEYS[source.id] || [source.id];
    const key = keys.find(candidate => data && Object.prototype.hasOwnProperty.call(data, candidate));
    const status = key ? retrievalStatus(data![key]) : source.status;
    return { ...source, status, message: status === 'partial' ? '查询已结束，部分获取；检索覆盖仍有缺口' : source.message };
  });
}

export function historyStatus(taskStatus: TaskStatus['status'], sources: Array<{ status: string }>): 'DONE' | 'PARTIAL' | 'ERROR' {
  if (taskStatus === 'ERROR') return 'ERROR';
  return !sources.length || sources.some(source => source.status !== 'success') ? 'PARTIAL' : 'DONE';
}
