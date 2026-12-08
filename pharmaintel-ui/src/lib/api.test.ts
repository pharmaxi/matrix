import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

describe('API backend origin', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.resetModules()
  })

  it('uses the same origin by default, including in a production environment', async () => {
    vi.stubEnv('VITE_API_URL', '')
    vi.stubEnv('PROD', true)
    vi.resetModules()
    expect((await import('./api')).API_BASE).toBe('')
  })

  it('honors a configured origin in production and removes trailing slashes', async () => {
    vi.stubEnv('VITE_API_URL', ' https://backend.example.invalid/// ')
    vi.stubEnv('PROD', true)
    vi.resetModules()
    expect((await import('./api')).API_BASE).toBe('https://backend.example.invalid')
  })
})

describe('query request condition preservation', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    vi.stubEnv('VITE_API_URL', '')
    vi.resetModules()
    fetchMock.mockReset().mockImplementation(async (url) => ({ ok: true, json: async () => url === '/api/csrf-token' ? { csrf_token: 'synthetic-token' } : { task_id: 'synthetic-task' } }))
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
    vi.resetModules()
  })

  it.each([
    { dosage_form: '片剂', specification: '500mg' },
    { dosage_form: '缓释微丸', specification: '37.5 mg/0.5 mL' },
  ])('retains original dosage and strength strings in the POST body: %s', async (conditions) => {
    const { submitQuery } = await import('./api')
    await submitQuery('Metformin', ['fda'], '二甲双胍', conditions)
    const [url, options] = fetchMock.mock.calls[1]
    expect(url).toBe('/query')
    expect(JSON.parse(options.body)).toEqual({ drug_name: 'Metformin', drug_name_cn: '二甲双胍', sources: {}, selected_datasources: ['fda'], ...conditions })
    expect(options.method).toBe('POST')
  })

  it('retains the legacy call signature and leaves unspecified conditions absent', async () => {
    const { submitQuery } = await import('./api')
    await submitQuery('Metformin', ['fda'], '二甲双胍')
    const body = JSON.parse(fetchMock.mock.calls[1][1].body)
    expect(body).not.toHaveProperty('dosage_form')
    expect(body).not.toHaveProperty('specification')
    expect(body.selected_datasources).toEqual(['fda'])
  })
})
