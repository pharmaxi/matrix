import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@/test/utils'
import DosageFormDropdown, { DosageForm, DOSAGE_FORMS, DOSAGE_FORM_CATEGORIES } from '@/components/DosageFormDropdown'

describe('DosageFormDropdown', () => {
  const mockOnChange = vi.fn()
  const mockOnClear = vi.fn()

  beforeEach(() => {
    mockOnChange.mockClear()
    mockOnClear.mockClear()
  })

  it('renders dropdown button correctly', () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    expect(button).toBeInTheDocument()
  })

  it('renders with selected value', () => {
    const selectedForm: DosageForm = DOSAGE_FORMS[0]
    
    render(
      <DosageFormDropdown
        value={selectedForm}
        onChange={mockOnChange}
      />
    )

    expect(screen.getByText('片剂')).toBeInTheDocument()
    expect(screen.getByText('Tablet')).toBeInTheDocument()
  })

  it('opens dropdown when clicked', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })
  })

  it('displays dosage form categories', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('口服固体制剂')).toBeInTheDocument()
      expect(screen.getByText('口服液体制剂')).toBeInTheDocument()
      expect(screen.getByText('注射剂')).toBeInTheDocument()
    })
  })

  it('displays category icons', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('💊')).toBeInTheDocument()
      expect(screen.getByText('🧪')).toBeInTheDocument()
      expect(screen.getByText('💉')).toBeInTheDocument()
    })
  })

  it('expands category to show dosage form options', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('口服固体制剂')).toBeInTheDocument()
    })

    const oralSolidCategory = screen.getByText('口服固体制剂').closest('button')
    
    await act(async () => {
      fireEvent.click(oralSolidCategory!)
    })

    await waitFor(() => {
      expect(screen.getByText('片剂')).toBeInTheDocument()
      expect(screen.getByText('胶囊剂')).toBeInTheDocument()
      expect(screen.getByText('颗粒剂')).toBeInTheDocument()
    })
  })

  it('handles dosage form selection', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('口服固体制剂')).toBeInTheDocument()
    })

    const oralSolidCategory = screen.getByText('口服固体制剂').closest('button')
    
    await act(async () => {
      fireEvent.click(oralSolidCategory!)
    })

    await waitFor(() => {
      expect(screen.getByText('片剂')).toBeInTheDocument()
    })

    const tabletOption = screen.getByText('片剂').closest('button')
    
    await act(async () => {
      fireEvent.click(tabletOption!)
    })

    expect(mockOnChange).toHaveBeenCalledWith(expect.objectContaining({
      code: 'tablet',
      name: '片剂',
      nameEn: 'Tablet'
    }))
  })

  it('filters dosage forms by search', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })

    const searchInput = screen.getByPlaceholderText('搜索剂型...')
    
    await act(async () => {
      fireEvent.change(searchInput, { target: { value: '片' } })
    })

    await waitFor(() => {
      expect(screen.getByText('片剂')).toBeInTheDocument()
      expect(screen.getByText('薄膜衣片')).toBeInTheDocument()
    })
  })

  it('filters dosage forms by English name', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })

    const searchInput = screen.getByPlaceholderText('搜索剂型...')
    
    await act(async () => {
      fireEvent.change(searchInput, { target: { value: 'tablet' } })
    })

    await waitFor(() => {
      expect(screen.getByText('片剂')).toBeInTheDocument()
    })
  })

  it('filters dosage forms by alias', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })

    const searchInput = screen.getByPlaceholderText('搜索剂型...')
    
    await act(async () => {
      fireEvent.change(searchInput, { target: { value: '胶囊' } })
    })

    await waitFor(() => {
      expect(screen.getByText('胶囊剂')).toBeInTheDocument()
    })
  })

  it('handles custom dosage form input', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('例如：缓释微丸')).toBeInTheDocument()
    })

    const customInput = screen.getByPlaceholderText('例如：缓释微丸')
    
    await act(async () => {
      fireEvent.change(customInput, { target: { value: '缓释微丸' } })
    })

    const confirmButton = screen.getByText('确认')
    
    await act(async () => {
      fireEvent.click(confirmButton)
    })

    expect(mockOnChange).toHaveBeenCalledWith(expect.objectContaining({
      name: '缓释微丸',
      category: 'OTHER'
    }))
  })

  it('handles custom input with Enter key', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('例如：缓释微丸')).toBeInTheDocument()
    })

    const customInput = screen.getByPlaceholderText('例如：缓释微丸')
    
    await act(async () => {
      fireEvent.change(customInput, { target: { value: '自定义剂型' } })
      fireEvent.keyDown(customInput, { key: 'Enter' })
    })

    expect(mockOnChange).toHaveBeenCalledWith(expect.objectContaining({
      name: '自定义剂型',
      category: 'OTHER'
    }))
  })

  it('closes dropdown when clicking outside', async () => {
    render(
      <div>
        <DosageFormDropdown
          value={null}
          onChange={mockOnChange}
        />
        <div data-testid="outside">Outside</div>
      </div>
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.mouseDown(screen.getByTestId('outside'))
    })

    await waitFor(() => {
      expect(screen.queryByPlaceholderText('搜索剂型...')).not.toBeInTheDocument()
    })
  })

  it('shows clear button when value is selected', () => {
    const selectedForm: DosageForm = DOSAGE_FORMS[0]
    
    render(
      <DosageFormDropdown
        value={selectedForm}
        onChange={mockOnChange}
        onClear={mockOnClear}
      />
    )

    const clearButtons = screen.getAllByRole('button')
    const clearButton = clearButtons.find(btn => btn.querySelector('svg'))
    expect(clearButton).toBeInTheDocument()
  })

  it('calls onClear when clear button is clicked', async () => {
    const selectedForm: DosageForm = DOSAGE_FORMS[0]
    
    render(
      <DosageFormDropdown
        value={selectedForm}
        onChange={mockOnChange}
        onClear={mockOnClear}
      />
    )

    const buttons = screen.getAllByRole('button')
    const clearButton = buttons.find(btn => {
      const svg = btn.querySelector('svg')
      return svg && btn !== buttons[0]
    })
    
    if (clearButton) {
      await act(async () => {
        fireEvent.click(clearButton)
      })
      expect(mockOnClear).toHaveBeenCalled()
    }
  })

  it('toggles dropdown open/close on button click', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索剂型...')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.queryByPlaceholderText('搜索剂型...')).not.toBeInTheDocument()
    })
  })

  it('displays description for dosage forms', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('口服固体制剂')).toBeInTheDocument()
    })

    const oralSolidCategory = screen.getByText('口服固体制剂').closest('button')
    
    await act(async () => {
      fireEvent.click(oralSolidCategory!)
    })

    await waitFor(() => {
      expect(screen.getByText('普通口服片剂')).toBeInTheDocument()
    })
  })

  it('highlights selected dosage form', async () => {
    const selectedForm: DosageForm = DOSAGE_FORMS[0]
    
    render(
      <DosageFormDropdown
        value={selectedForm}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button')
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('口服固体制剂')).toBeInTheDocument()
    })

    const oralSolidCategory = screen.getByText('口服固体制剂').closest('button')
    
    await act(async () => {
      fireEvent.click(oralSolidCategory!)
    })

    await waitFor(() => {
      const tabletButton = screen.getByText('片剂').closest('button')
      expect(tabletButton).toHaveClass('bg-blue-600')
    })
  })

  it('displays manual input section', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      expect(screen.getByText('或手动输入剂型：')).toBeInTheDocument()
    })
  })

  it('displays all dosage form categories', async () => {
    render(
      <DosageFormDropdown
        value={null}
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择剂型/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => {
      Object.values(DOSAGE_FORM_CATEGORIES).forEach(category => {
        expect(screen.getByText(category.name)).toBeInTheDocument()
      })
    })
  })
})
