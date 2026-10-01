import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { submitControlledReport, pollControlledReport, downloadControlledReport } from './controlledReports'

describe('controlled report API contract', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => { vi.unstubAllGlobals() })

  it('passes existing evidence and translation review without using the legacy task/word contract', async () => {
    const request = { drug_name: 'Synthetic example', format: 'docx' as const, evidence_bundle: { sources: [], evidence: [], gaps: ['synthetic only'] }, evidence_translation_review: { status: 'unreviewed' } }
    fetchMock
      .mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token: 'fresh-token' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ task_id: 'controlled-task', status: 'processing' }) })
    expect(await submitControlledReport(request)).toEqual({ task_id: 'controlled-task', status: 'processing' })
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/csrf-token')
    const [url, options] = fetchMock.mock.calls[1]
    expect(url).toBe('/api/reports/generate')
    expect(JSON.parse(options.body)).toEqual({ ...request, include_llm_report: false })
    expect(options.method).toBe('POST')
    expect(options.headers).toEqual({ 'Content-Type': 'application/json', 'X-CSRF-Token': 'fresh-token' })
  })

  it('stops before posting evidence when the token endpoint rejects the request', async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 403 })
    await expect(submitControlledReport({ drug_name: 'Synthetic', format: 'docx', evidence_bundle: {} })).rejects.toThrow('令牌获取失败: 403')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith('/api/csrf-token')
  })

  it.each([undefined, '', '  ', 42])('stops before posting evidence when csrf_token is invalid: %s', async (csrf_token) => {
    fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token }) })
    await expect(submitControlledReport({ drug_name: 'Synthetic', format: 'docx', evidence_bundle: {} })).rejects.toThrow('令牌缺失或无效')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('requests a fresh token for every submission without caching or reusing it', async () => {
    const request = { drug_name: 'Synthetic', format: 'docx' as const, evidence_bundle: {} }
    fetchMock
      .mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token: 'first-token' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ task_id: 'first-task', status: 'processing' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token: 'second-token' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ task_id: 'second-task', status: 'processing' }) })
    await submitControlledReport(request)
    await submitControlledReport(request)
    expect(fetchMock).toHaveBeenCalledTimes(4)
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/csrf-token')
    expect(fetchMock).toHaveBeenNthCalledWith(3, '/api/csrf-token')
    expect(fetchMock.mock.calls[1][1].headers['X-CSRF-Token']).toBe('first-token')
    expect(fetchMock.mock.calls[3][1].headers['X-CSRF-Token']).toBe('second-token')
  })

  it('uses the status route and preserves explicit failure and bridge gaps', async () => {
    const status = { task_id: 'controlled-task', status: 'failed', progress: 5, phase: 'validation', message: 'missing evidence', error: 'unsupported source', report_bridge: { gaps: ['missing original'] } }
    fetchMock.mockResolvedValue({ ok: true, json: async () => status })
    expect(await pollControlledReport('controlled-task')).toEqual(status)
    expect(fetchMock).toHaveBeenCalledWith('/api/reports/status/controlled-task')
  })

  it('downloads the exact signed evidence package link without retrying or substituting an old report route', async () => {
    const path = '/api/reports/download/controlled-task?sig=test-signature&exp=123&package=evidence'
    const blob = new Blob(['synthetic package'])
    fetchMock.mockResolvedValue({ ok: true, blob: async () => blob })
    expect(await downloadControlledReport(path)).toBe(blob)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(path)
  })

  it('rejects an arbitrary external download URL before fetching it', async () => {
    await expect(downloadControlledReport('https://example.invalid/report')).rejects.toThrow('下载路径无效')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('keeps an expired or already used link as a failure', async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 410 })
    await expect(downloadControlledReport('/api/reports/download/controlled-task?sig=test&exp=123')).rejects.toThrow('410')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
