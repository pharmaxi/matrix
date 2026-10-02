import type { QueryResult } from './api';
function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
function scalar(...values: unknown[]): string {
  const value = values.find(value => typeof value === 'string' && value.trim() || typeof value === 'number' && Number.isFinite(value));
  return value === undefined ? '—' : String(value);
}
/** Only explicitly structured fields become PK parameters; prose remains prose. */
export function resultPkParams(result: Pick<QueryResult, 'data'>) {
  const fda = record(result.data?.fda);
  const pk = record(fda.pk_parameters);
  return {
    t12: scalar(pk.half_life, pk.t12, pk.t_half),
    bioavailability: scalar(pk.bioavailability, fda.bioavailability),
    cmax: scalar(pk.cmax), auc: scalar(pk.auc), tmax: scalar(pk.tmax),
    vd: scalar(pk.vd), cl: scalar(pk.cl), proteinBinding: scalar(pk.protein_binding),
    notes: typeof fda.pk_parameters === 'string' ? fda.pk_parameters : undefined,
  };
}
