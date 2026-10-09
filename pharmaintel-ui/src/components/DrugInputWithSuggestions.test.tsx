import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@/test/utils'
import DrugInputWithSuggestions from '@/components/DrugInputWithSuggestions'
import { DrugMapping } from '@/data/drugMappings'

const MOCK_DRUGS = [
  {
    id: 'drug_001',
    nameZh: '阿司匹林',
    nameEn: 'Aspirin',
    aliasesZh: ['乙酰水杨酸'],
    aliasesEn: ['ASA'],
    pinyin: ['asipilin'],
    pinyinAbbr: 'asp',
    category: '解热镇痛药',
    therapeuticClass: '非甾体抗炎药'
  },
  {
    id: 'drug_002',
    nameZh: '阿莫西林',
    nameEn: 'Amoxicillin',
    aliasesZh: ['阿莫仙'],
    aliasesEn: ['Amoxil'],
    pinyin: ['amoxilin'],
    pinyinAbbr: 'amx',
    category: '抗生素',
    therapeuticClass: '青霉素类'
  },
  {
    id: 'drug_003',
    nameZh: '布洛芬',
    nameEn: 'Ibuprofen',
    aliasesZh: ['芬必得'],
    aliasesEn: ['Advil'],
    pinyin: ['bulufufen'],
    pinyinAbbr: 'blf',
    category: '解热镇痛药',
    therapeuticClass: '非甾体抗炎药'
  }
]

vi.mock('@/data/drugMappings', async () => {
  const actual = await vi.importActual('@/data/drugMappings')
  return {
    ...actual,
    searchDrugs: vi.fn((query: string, limit: number) => {
      if (!query || query.trim() === '') return []
      const q = query.toLowerCase()
      return MOCK_DRUGS
        .filter(d =>
          d.nameZh.includes(query) ||
          d.nameEn.toLowerCase().includes(q) ||
          d.pinyinAbbr.includes(q) ||
          d.pinyin.some(p => p.includes(q))
        )
        .slice(0, limit)
    }),
    formatBilingualDisplay: vi.fn((drug: DrugMapping) => `${drug.nameZh} (${drug.nameEn})`)
  }
})

vi.mock('@/services/drugSearchService', () => {
  return {
    DrugSearchService: vi.fn().mockImplementation(() => ({
      searchAPI: vi.fn().mockResolvedValue([]),
      convertToLocalFormat: vi.fn((drug: DrugMapping) => ({
        id: drug.id,
        nameZh: drug.nameZh,
        nameEn: drug.nameEn,
        category: drug.category,
        therapeuticClass: drug.therapeuticClass,
        aliasesZh: drug.aliasesZh,
        aliasesEn: drug.aliasesEn,
        source: 'local' as const,
        confidence: 1.0
      })),
      mergeAndDeduplicateResults: vi.fn((localResults: DrugMapping[], _apiResults: any[]) => {
        return localResults.map(drug => ({
          id: drug.id,
          nameZh: drug.nameZh,
          nameEn: drug.nameEn,
          category: drug.category,
          therapeuticClass: drug.therapeuticClass,
          aliasesZh: drug.aliasesZh,
          aliasesEn: drug.aliasesEn,
          source: 'local' as const,
          confidence: 1.0
        }))
      }),
      search: vi.fn(async (query: string) => {
        const { searchDrugs } = await import('@/data/drugMappings')
        const localResults = searchDrugs(query, 8)
        return {
          results: localResults.map(drug => ({
            id: drug.id,
            nameZh: drug.nameZh,
            nameEn: drug.nameEn,
            category: drug.category,
            therapeuticClass: drug.therapeuticClass,
            aliasesZh: drug.aliasesZh,
            aliasesEn: drug.aliasesEn,
            source: 'local' as const,
            confidence: 1.0
          })),
          sources: ['local']
        }
      }),
      cancel: vi.fn()
    })),
    ExtendedDrugResult: undefined
  }
})

describe('DrugInputWithSuggestions', () => {
  const mockOnChange = vi.fn()
  const mockOnDrugSelect = vi.fn()

  beforeEach(() => {
    mockOnChange.mockClear()
    mockOnDrugSelect.mockClear()
  })

  it('renders input box correctly', () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByPlaceholderText('请输入药品名称（支持中英文，如：奥美拉唑/metformin）')
    expect(input).toBeInTheDocument()
    expect(input).toHaveValue('')
  })

  it('renders with custom placeholder', () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        placeholder="请输入药品"
      />
    )

    const input = screen.getByPlaceholderText('请输入药品')
    expect(input).toBeInTheDocument()
  })

  it('renders with initial value', () => {
    render(
      <DrugInputWithSuggestions
        value="阿司匹林"
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')
    expect(input).toHaveValue('阿司匹林')
  })

  it('renders disabled state correctly', () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        disabled={true}
      />
    )

    const input = screen.getByRole('textbox')
    expect(input).toBeDisabled()
  })

  it('calls onChange when input value changes', async () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')
    await act(async () => {
      fireEvent.change(input, { target: { value: '阿' } })
    })

    expect(mockOnChange).toHaveBeenCalledWith('阿', null)
  })

  it('displays drug name suggestions when typing Chinese', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿司' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('displays drug name suggestions when typing English', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: 'Asp' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('Aspirin')).toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('displays drug name suggestions when typing pinyin', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: 'asp' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('displays drug name suggestions when typing pinyin abbreviation', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: 'amx' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿莫西林')).toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('handles drug selection from suggestions', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        onDrugSelect={mockOnDrugSelect}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿司' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.click(screen.getByText('阿司匹林'))
    })

    expect(mockOnChange).toHaveBeenCalledWith('阿司匹林', expect.objectContaining({
      id: 'drug_001',
      nameZh: '阿司匹林'
    }))
    expect(mockOnDrugSelect).toHaveBeenCalledWith(expect.objectContaining({
      id: 'drug_001',
      nameZh: '阿司匹林'
    }))
  })

  it('hides suggestions when clicking outside', async () => {
    vi.useFakeTimers()

    render(
      <div>
        <DrugInputWithSuggestions
          value=""
          onChange={mockOnChange}
        />
        <div data-testid="outside">Outside</div>
      </div>
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿司' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.mouseDown(screen.getByTestId('outside'))
    })

    await waitFor(() => {
      expect(screen.queryByText('阿司匹林')).not.toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('handles keyboard navigation - ArrowDown', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        onDrugSelect={mockOnDrugSelect}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.keyDown(input, { key: 'ArrowDown' })
    })

    await waitFor(() => {
      const suggestionItems = document.querySelectorAll('.cursor-pointer')
      expect(suggestionItems.length).toBeGreaterThan(0)
      expect(suggestionItems[0]).toHaveClass('bg-blue-50')
    }, { timeout: 3000 })
  })

  it('handles keyboard navigation - ArrowUp', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        onDrugSelect={mockOnDrugSelect}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.keyDown(input, { key: 'ArrowDown' })
      fireEvent.keyDown(input, { key: 'ArrowDown' })
      fireEvent.keyDown(input, { key: 'ArrowUp' })
    })
  })

  it('handles keyboard selection - Enter', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        onDrugSelect={mockOnDrugSelect}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.keyDown(input, { key: 'ArrowDown' })
    })

    await waitFor(() => {
      const suggestionItems = document.querySelectorAll('.cursor-pointer')
      expect(suggestionItems.length).toBeGreaterThan(0)
      expect(suggestionItems[0]).toHaveClass('bg-blue-50')
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.keyDown(input, { key: 'Enter' })
    })

    expect(mockOnChange).toHaveBeenCalledWith(
      '阿司匹林',
      expect.objectContaining({ nameZh: '阿司匹林' })
    )
  })

  it('handles Escape key to close suggestions', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('阿司匹林')).toBeInTheDocument()
    }, { timeout: 3000 })

    await act(async () => {
      fireEvent.keyDown(input, { key: 'Escape' })
    })

    await waitFor(() => {
      expect(screen.queryByText('阿司匹林')).not.toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('shows search icon', () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const svg = document.querySelector('svg')
    expect(svg).toBeInTheDocument()
  })

  it('displays category and therapeutic class in suggestions', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿司' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText('解热镇痛药')).toBeInTheDocument()
      expect(screen.getByText('非甾体抗炎药')).toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('displays help text at bottom of suggestions', async () => {
    vi.useFakeTimers()

    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
      />
    )

    const input = screen.getByRole('textbox')

    await act(async () => {
      fireEvent.change(input, { target: { value: '阿司' } })
    })

    await act(async () => {
      vi.advanceTimersByTime(200)
    })

    vi.useRealTimers()

    await waitFor(() => {
      expect(screen.getByText(/建议仅供选择；可直接输入药名查询/)).toBeInTheDocument()
      expect(screen.queryByText(/所有药品均经过INN标准化/)).not.toBeInTheDocument()
    }, { timeout: 3000 })
  })

  it('applies custom className', () => {
    render(
      <DrugInputWithSuggestions
        value=""
        onChange={mockOnChange}
        className="custom-class"
      />
    )

    const container = screen.getByRole('textbox').closest('.custom-class')
    expect(container).toBeInTheDocument()
  })
})
