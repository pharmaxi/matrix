import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@/test/utils'
import userEvent from '@testing-library/user-event'
import ReviewedEvidenceUpload from './ReviewedEvidenceUpload'

const dossier = { schema_version: 1, kind: 'reviewed_evidence_dossier', title: '合成测试台账', drug: 'SYNTHETIC',
  sources: [{ id: 'S1', local_file: 'C:/NEVER-READ.pdf' }], segments: [{ id: 'SEG1', original_text: 'END-ORIGINAL' }],
  claims: [{ id: 'C1', status: 'candidate', report_statement: { text: '合成待审文字' } }] }

function evidenceFile(payload: unknown) {
  const file = new File([JSON.stringify(payload)], 'synthetic-evidence.json', { type: 'application/json' })
  Object.defineProperty(file, 'text', { value: async () => JSON.stringify(payload) })
  return file
}

describe('reviewed evidence file handoff', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock)
    URL.createObjectURL = vi.fn(() => 'blob:synthetic-dossier')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

  it('reads only the selected file and sends its unchanged content only after explicit submit', async () => {
    const user = userEvent.setup()
    render(<ReviewedEvidenceUpload />)
    await user.upload(screen.getByLabelText('选择本机证据 JSON'), evidenceFile(dossier))
    expect(await screen.findByText('合成测试台账')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.getByText(/此入口不调用模型/)).toBeInTheDocument()
    fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token: 'fresh-synthetic' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ task_id: 'synthetic-task', status: 'processing' }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ task_id: 'synthetic-task', status: 'completed', progress: 100,
        message: 'done', evidence_download_url: '/api/reports/download/synthetic-task?sig=test&exp=123&package=evidence',
        report_bridge: { medical_approval: false } }) })
    await user.click(screen.getByRole('button', { name: '提交所选证据并生成草稿' }))
    expect(await screen.findByText(/十四章草稿及完整证据附件已生成/)).toBeInTheDocument()
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ drug_name: 'SYNTHETIC', format: 'zip',
      reviewed_evidence_dossier: dossier, include_llm_report: false })
    expect(fetchMock.mock.calls[1][0]).toBe('/api/reports/generate')
    expect(fetchMock).toHaveBeenCalledTimes(3)
    const blob = new Blob(['synthetic zip'])
    fetchMock.mockResolvedValueOnce({ ok: true, blob: async () => blob })
    await user.click(screen.getByRole('button', { name: '下载 Word、原文中译与完整证据包' }))
    await waitFor(() => expect(screen.getByRole('button', { name: '完整证据包已下载' })).toBeDisabled())
    expect(fetchMock.mock.calls[3][0]).toBe('/api/reports/download/synthetic-task?sig=test&exp=123&package=evidence')
    expect(URL.createObjectURL).toHaveBeenCalledWith(blob)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic-dossier')
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('NEVER-READ'))).toBe(false)
  })

  it('rejects a renamed raw payload before submission and keeps the button unavailable', async () => {
    const user = userEvent.setup(); render(<ReviewedEvidenceUpload />)
    await user.upload(screen.getByLabelText('选择本机证据 JSON'), evidenceFile({ schema_version: 1, kind: 'raw_payload', drug: 'SYNTHETIC' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('受支持的整理证据台账')
    expect(screen.getByRole('button', { name: '提交所选证据并生成草稿' })).toBeDisabled()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows a failed contract as a failure without downloading or declaring completion', async () => {
    const user = userEvent.setup(); render(<ReviewedEvidenceUpload />)
    await user.upload(screen.getByLabelText('选择本机证据 JSON'), evidenceFile(dossier))
    fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({ csrf_token: 'test-token' }) })
      .mockResolvedValueOnce({ ok: false, status: 400 })
    await user.click(await screen.findByRole('button', { name: '提交所选证据并生成草稿' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('提交失败: 400')
    expect(screen.queryByText(/十四章草稿及完整证据附件已生成/)).not.toBeInTheDocument()
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })
})
