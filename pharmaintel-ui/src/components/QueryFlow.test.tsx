import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@/test/utils'
import userEvent from '@testing-library/user-event'
import App from '@/App'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/api')>(),
  submitQuery: vi.fn(),
  pollTask: vi.fn(),
  healthCheck: vi.fn(),
  fetchDatasources: vi.fn(),
}))

const source = { id: 'fda', name: 'FDA 药品信息', name_en: 'FDA', icon: '🇺🇸', enabled: true, timeout: 30, order: 1, estimated_duration: 30 }

async function selectDrugAndDosage(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByPlaceholderText(/请输入药品名称/), 'Metformin')
  await user.click(await screen.findByText('二甲双胍'))
  await user.click(screen.getByRole('button', { name: /选择剂型/ }))
  await user.click(screen.getByRole('button', { name: '片剂 Tablet 普通口服片剂' }))
}

describe('App query flow', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    vi.mocked(api.healthCheck).mockResolvedValue(true)
    vi.mocked(api.fetchDatasources).mockResolvedValue({ datasources: [source], total: 1, enabled_count: 1 })
    vi.mocked(api.submitQuery).mockResolvedValue({ task_id: 'test-task' })
    vi.mocked(api.pollTask).mockResolvedValue({ task_id: 'test-task', status: 'RUNNING', message: '查询中', drug_name: 'Metformin', done: false })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ results: [] }) }))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('rejects incomplete form input before submitting a query', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(screen.getByText(/请输入或选择一个有效的药品名称/)).toBeInTheDocument()
    expect(screen.getByText('请选择药品剂型')).toBeInTheDocument()
    expect(api.submitQuery).not.toHaveBeenCalled()
  })

  it('rejects a valid drug and dosage when no data source is selected', async () => {
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: '清空' }))
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(screen.getByText('请至少选择一个数据源')).toBeInTheDocument()
    expect(api.submitQuery).not.toHaveBeenCalled()
  })

  it('submits the selected drug and source, shows progress and polls the returned task', async () => {
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(api.submitQuery).toHaveBeenCalledWith('Metformin', ['fda'], '二甲双胍', { dosage_form: '片剂', specification: undefined })
    await waitFor(() => expect(api.pollTask).toHaveBeenCalledWith('test-task'), { timeout: 2500 })
    expect(screen.getByRole('heading', { name: '查询进度' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '正在查询全球药品数据库' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /取消操作/ })).toBeEnabled()
  })

  it('finishes bounded coverage as partial and persists matching history despite legacy success progress', async () => {
    vi.mocked(api.pollTask).mockResolvedValue({
      task_id: 'test-task', status: 'DONE', message: '查询已结束', drug_name: 'Metformin', done: true,
      sources_progress: [{ id: 'fda', name: 'FDA 药品信息', status: 'success', message: 'legacy success' }],
      result: { task_id: 'test-task', drug_name: 'Metformin', status: 'DONE', message: '查询已结束', llm_status: '未配置', report_path: '', llm_report_path: '', report_text: '# 合成测试', completed_at: Date.now(), data: { fda: { status: 'success', coverage: { search_complete: false }, brand_name: 'Synthetic' } } },
    })
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    await waitFor(() => {
      const stored = JSON.parse(localStorage.getItem('pharmaintel_query_history') || '[]')
      expect(stored[0]).toMatchObject({ status: 'PARTIAL', source_statuses: [{ id: 'fda', status: 'partial' }] })
    }, { timeout: 2500 })
    expect(await screen.findByText('查询已结束，部分获取')).toBeInTheDocument()
    expect((await screen.findAllByText('⚠ 已结束 · 部分获取')).length).toBeGreaterThan(0)
  })

  it('shows a submission failure and allows another attempt', async () => {
    vi.mocked(api.submitQuery).mockRejectedValueOnce(new Error('HTTP 503'))
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(await screen.findByText('服务器暂时不可用')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /开始查询/ })).toBeEnabled()
    expect(api.pollTask).not.toHaveBeenCalled()
  })

  it('passes the original recommended strength with the selected dosage form', async () => {
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }))
    await user.click(screen.getByText('500mg'))
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(api.submitQuery).toHaveBeenCalledWith('Metformin', ['fda'], '二甲双胍', { dosage_form: '片剂', specification: '500mg' })
  })

  it('keeps custom strength input and confirms Enter without prematurely querying', async () => {
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }))
    await user.type(screen.getByPlaceholderText('例如：50mg 片剂'), '37.5 mg/0.5 mL{Enter}')
    expect(api.submitQuery).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: '37.5 mg/0.5 mL' })).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'Enter' })
    expect(api.submitQuery).toHaveBeenCalledWith('Metformin', ['fda'], '二甲双胍', { dosage_form: '片剂', specification: '37.5 mg/0.5 mL' })
  })

  it('passes a custom dosage name and clears the previous strength when dosage changes', async () => {
    const user = userEvent.setup()
    render(<App />)
    await selectDrugAndDosage(user)
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }))
    await user.click(screen.getByText('500mg'))
    await user.click(screen.getByRole('button', { name: /片剂.*Tablet/ }))
    await user.type(screen.getByPlaceholderText('例如：缓释微丸'), '缓释微丸{Enter}')
    expect(api.submitQuery).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /选择或输入规格/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /开始查询/ }))
    expect(api.submitQuery).toHaveBeenCalledWith('Metformin', ['fda'], '二甲双胍', { dosage_form: '缓释微丸', specification: undefined })
  })
})
