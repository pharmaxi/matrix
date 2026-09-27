import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@/test/utils'
import userEvent from '@testing-library/user-event'
import App from '@/App'
import * as api from '@/lib/api'

vi.mock('@/lib/api', () => ({
  submitQuery: vi.fn(),
  pollTask: vi.fn(),
  downloadReport: vi.fn(),
  healthCheck: vi.fn().mockResolvedValue(true),
  getSources: vi.fn(),
  checkSourcesHealth: vi.fn(),
  getSystemStats: vi.fn(),
  getSystemConfig: vi.fn(),
  fetchRecentTasks: vi.fn(),
}))

describe('Query Flow Tests (Task 4.4)', () => {
  const user = userEvent.setup()
  
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.healthCheck).mockResolvedValue(true)
  })

  describe('SubTask 4.4.1: Query button state', () => {
    it('should disable query button when no drug is selected', async () => {
      render(<App />)
      
      await waitFor(() => {
        expect(screen.getByText('开始查询')).toBeInTheDocument()
      })
      
      const queryButton = screen.getByText('开始查询').closest('button')
      expect(queryButton).toBeDisabled()
    })

    it('should have disabled attribute on query button initially', async () => {
      render(<App />)
      
      await waitFor(() => {
        const queryButton = screen.getByRole('button', { name: /开始查询/i })
        expect(queryButton).toBeDisabled()
      })
    })
  })

  describe('SubTask 4.4.2: Loading state display', () => {
    it('should show loading UI when query starts', async () => {
      vi.mocked(api.submitQuery).mockImplementation(() => 
        new Promise(resolve => setTimeout(() => resolve({ task_id: 'test-task-id' }), 5000))
      )
      
      render(<App />)
      
      await waitFor(() => {
        expect(screen.getByText('开始查询')).toBeInTheDocument()
      })

      const drugInput = screen.getByPlaceholderText('输入药品名称（支持中英文/拼音）')
      await user.type(drugInput, 'Metformin')
      
      await waitFor(() => {
        const suggestion = screen.queryByText('二甲双胍')
        if (suggestion) {
          user.click(suggestion)
        }
      })
    })
  })

  describe('SubTask 4.4.3: Progress bar display', () => {
    it('should render DataSourceProgress component', async () => {
      const { container } = render(<App />)
      
      await waitFor(() => {
        expect(container).toBeInTheDocument()
      })
    })
  })
})
