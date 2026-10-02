import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@/test/utils'
import userEvent from '@testing-library/user-event'
import DownloadPanel from '@/components/DownloadPanel'

describe('DownloadPanel', () => {
  const blob = new Blob(['synthetic test report'])
  const fetchMock = vi.fn()
  const onComplete = vi.fn()
  const onError = vi.fn()

  beforeEach(() => {
    vi.clearAllMocks()
    fetchMock.mockResolvedValue({ ok: true, headers: new Headers({ 'content-type': 'application/octet-stream' }), blob: async () => blob })
    vi.stubGlobal('fetch', fetchMock)
    URL.createObjectURL = vi.fn(() => 'blob:test-url')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  async function openPanel(hasLlmReport = true) {
    const user = userEvent.setup()
    render(<DownloadPanel taskId="test-task" drugName="Metformin" hasLlmReport={hasLlmReport} onDownloadComplete={onComplete} onError={onError} />)
    await user.click(screen.getByRole('button', { name: /下载报告/ }))
    return user
  }

  it('displays available formats while PDF remains unavailable', async () => {
    await openPanel()
    expect(screen.getByRole('button', { name: /Word 文档/ })).toBeEnabled()
    expect(screen.getByText('PDF 文档').closest('button')).toBeNull()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    ['Word 文档', '/tasks/test-task/report', 'docx'],
    ['AI 整合报告', '/tasks/test-task/report/llm', 'llm'],
    ['标准报告', '/tasks/test-task/report/standard', 'standard'],
    ['完整数据包', '/tasks/test-task/download/sources', 'sources'],
  ])('downloads %s from its actual endpoint and releases the blob URL', async (label, path, type) => {
    const user = await openPanel()
    await user.click(screen.getByRole('button', { name: new RegExp(label) }))
    await waitFor(() => expect(onComplete).toHaveBeenCalledWith(type))
    expect(fetchMock).toHaveBeenCalledWith(path)
    expect(URL.createObjectURL).toHaveBeenCalledWith(blob)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test-url')
    expect(onError).not.toHaveBeenCalled()
  })

  it('does not offer an AI report when the task has no AI report', async () => {
    await openPanel(false)
    expect(screen.queryByRole('button', { name: /AI 整合报告/ })).not.toBeInTheDocument()
  })

  it('reports HTTP download failure without creating a false success', async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 404, json: async () => ({ detail: { message: '报告文件不存在' } }) })
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const user = await openPanel()
    await user.click(screen.getByRole('button', { name: /Word 文档/ }))
    await waitFor(() => expect(onError).toHaveBeenCalledWith(expect.objectContaining({ message: '报告文件不存在' })))
    expect(onComplete).not.toHaveBeenCalled()
    expect(URL.createObjectURL).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Word 文档.*重试/ })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: /Word 文档.*重试/ }))
    await waitFor(() => expect(onComplete).toHaveBeenCalledWith('docx'))
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})
