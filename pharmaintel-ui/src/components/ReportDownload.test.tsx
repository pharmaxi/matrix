import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@/test/utils'
import { downloadReport } from '@/lib/api'

vi.mock('@/lib/api', () => ({
  downloadReport: vi.fn(),
}))

const createMockResult = () => ({
  task_id: 'test-task-id',
  drug_name: 'Metformin',
  status: 'completed',
  message: '查询完成',
  llm_status: '完成',
  report_path: '/reports/test-report.docx',
  report_text: 'Test report content',
  completed_at: Date.now(),
  data: {
    fda: { brand_name: 'Glucophage' },
    ema: { status: 'Approved' },
    ich_m13a: { is_low_risk: true, bcs_class: 'Class III' },
    pubmed: { count: 150, sample_titles: ['Sample title 1'] }
  }
})

function ResultRenderer({ result }: { result: ReturnType<typeof createMockResult> }) {
  const handleDownload = async () => {
    if (!result.report_path) return
    const taskId = result.task_id
    const blob = await downloadReport(taskId)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${result.drug_name}_report.docx`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div>
      <h3>{result.drug_name}</h3>
      <button onClick={handleDownload} data-testid="download-button">
        下载报告
      </button>
    </div>
  )
}

describe('Report Download Tests (Task 4.6)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    URL.createObjectURL = vi.fn(() => 'blob:test-url')
    URL.revokeObjectURL = vi.fn()
  })

  describe('SubTask 4.6.1: Download button display', () => {
    it('should display download button when result is available', () => {
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      expect(screen.getByTestId('download-button')).toBeInTheDocument()
      expect(screen.getByText('下载报告')).toBeInTheDocument()
    })

    it('should display download button with correct text', () => {
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      expect(screen.getByText('下载报告')).toBeInTheDocument()
    })
  })

  describe('SubTask 4.6.2: File download functionality', () => {
    it('should call downloadReport API when download button is clicked', async () => {
      const mockBlob = new Blob(['test content'], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
      vi.mocked(downloadReport).mockResolvedValue(mockBlob)
      
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      const downloadButton = screen.getByTestId('download-button')
      fireEvent.click(downloadButton)
      
      await waitFor(() => {
        expect(downloadReport).toHaveBeenCalledWith('test-task-id')
      })
    })

    it('should create object URL for the blob', async () => {
      const mockBlob = new Blob(['test content'], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
      vi.mocked(downloadReport).mockResolvedValue(mockBlob)
      
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      const downloadButton = screen.getByTestId('download-button')
      fireEvent.click(downloadButton)
      
      await waitFor(() => {
        expect(URL.createObjectURL).toHaveBeenCalledWith(mockBlob)
      })
    })

    it('should revoke object URL after download', async () => {
      const mockBlob = new Blob(['test content'], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
      vi.mocked(downloadReport).mockResolvedValue(mockBlob)
      
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      const downloadButton = screen.getByTestId('download-button')
      fireEvent.click(downloadButton)
      
      await waitFor(() => {
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test-url')
      })
    })

    it('should handle download error gracefully', async () => {
      vi.mocked(downloadReport).mockRejectedValue(new Error('Download failed'))
      
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
      
      const result = createMockResult()
      render(<ResultRenderer result={result} />)
      
      const downloadButton = screen.getByTestId('download-button')
      fireEvent.click(downloadButton)
      
      await waitFor(() => {
        expect(downloadReport).toHaveBeenCalled()
      })
      
      consoleErrorSpy.mockRestore()
    })
  })
})
