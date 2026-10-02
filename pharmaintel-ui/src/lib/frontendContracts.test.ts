import { afterEach, describe, expect, it, vi } from 'vitest';
import { cancelTask, generateReport, pollReportStatus, downloadReport, submitQuery } from './api';
import { resultPkParams } from './resultSummary';
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } });
afterEach(() => { vi.unstubAllGlobals(); });
describe('actual API contract boundaries', () => {
  it('gets a fresh token and submits the backend report DTO', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ csrf_token: 'fresh' })).mockResolvedValueOnce(response({ task_id: 'report-1', status: 'processing' }));
    vi.stubGlobal('fetch', fetch);
    const result = await generateReport({ drug_name: 'Synthetic', format: 'docx', include_llm_report: false });
    expect(result.task_id).toBe('report-1');
    expect(fetch.mock.calls[0][0]).toBe('/api/csrf-token');
    expect(fetch.mock.calls[1][0]).toBe('/api/reports/generate');
    expect(fetch.mock.calls[1][1].headers['X-CSRF-Token']).toBe('fresh');
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ drug_name: 'Synthetic', format: 'docx', include_llm_report: false });
  });
  it('polls the actual report status route and retains the signed download URL', async () => {
    const fetch = vi.fn().mockResolvedValue(response({ task_id: 'report-1', status: 'completed', progress: 100, download_url: '/api/reports/download/report-1?sig=test' }));
    vi.stubGlobal('fetch', fetch);
    expect((await pollReportStatus('report-1')).download_url).toContain('?sig=test');
    expect(fetch).toHaveBeenCalledWith('/api/reports/status/report-1');
  });
  it('cancels with a fresh token instead of silently abandoning the task', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ csrf_token: 'fresh' })).mockResolvedValueOnce(response({ task_id: 'q', status: 'CANCELLED' }));
    vi.stubGlobal('fetch', fetch);
    expect((await cancelTask('q')).status).toBe('CANCELLED');
    expect(fetch.mock.calls[1]).toEqual(['/tasks/q/cancel', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': 'fresh' } }]);
  });
  it('preserves an empty source choice for backend rejection rather than expanding it', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ csrf_token: 'fresh' })).mockResolvedValueOnce(response({ detail: { message: '请选择有效且已启用的数据源' } }, 400));
    vi.stubGlobal('fetch', fetch);
    await expect(submitQuery('Synthetic', [])).rejects.toThrow('请选择有效且已启用的数据源');
    expect(JSON.parse(fetch.mock.calls[1][1].body).selected_datasources).toEqual([]);
  });
  it('rejects an HTML fallback page as a downloaded report', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>fallback</html>', { headers: { 'content-type': 'text/html' } })));
    await expect(downloadReport('q')).rejects.toThrow('下载接口返回了页面');
  });
});
describe('source-backed PK display', () => {
  it('keeps narrative separate and never invents bioavailability', () => {
    const result = { data: { fda: { pk_parameters: 'Narrative without a half-life' } } };
    expect(resultPkParams(result)).toMatchObject({ t12: '—', bioavailability: '—', notes: 'Narrative without a half-life' });
  });
  it('preserves explicit structured values including zero', () => {
    const result = { data: { fda: { pk_parameters: { half_life: '6 h', bioavailability: '42%', cmax: 0 } } } };
    expect(resultPkParams(result)).toMatchObject({ t12: '6 h', bioavailability: '42%', cmax: '0' });
  });
});
