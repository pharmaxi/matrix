import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@/test/utils'
import SpecificationRecommender from '@/components/SpecificationRecommender'
import { DrugMapping } from '@/data/drugMappings'
import { SpecificationOption } from '@/data/drugSpecRecommendations'

vi.mock('@/data/drugSpecRecommendations', async () => {
  const actual = await vi.importActual('@/data/drugSpecRecommendations')
  return {
    ...actual,
    getRecommendedSpecifications: vi.fn((drug: DrugMapping | null, dosageForm?: string, limit?: number) => {
      if (!drug) return []
      
      const mockSpecs: SpecificationOption[] = [
        {
          id: 'spec_001',
          specZh: '100mg',
          specEn: '100mg',
          dosageForm: 'tablet',
          frequency: '每日一次',
          commonUse: true,
          popularity: 95
        },
        {
          id: 'spec_002',
          specZh: '75mg',
          specEn: '75mg',
          dosageForm: 'tablet',
          frequency: '每日一次',
          commonUse: true,
          popularity: 90
        },
        {
          id: 'spec_003',
          specZh: '50mg',
          specEn: '50mg',
          dosageForm: 'tablet',
          frequency: '每日一次',
          commonUse: false,
          popularity: 80
        },
        {
          id: 'spec_004',
          specZh: '500mg',
          specEn: '500mg',
          dosageForm: 'capsule',
          frequency: '每日三次',
          commonUse: true,
          popularity: 85
        },
        {
          id: 'spec_005',
          specZh: '100mg/5ml',
          specEn: '100mg/5ml',
          dosageForm: 'syrup',
          frequency: '按需使用',
          commonUse: true,
          popularity: 75
        }
      ]
      
      let filtered = mockSpecs
      if (dosageForm) {
        filtered = mockSpecs.filter(s => s.dosageForm === dosageForm)
      }
      
      return filtered
        .sort((a, b) => {
          if (a.commonUse !== b.commonUse) {
            return a.commonUse ? -1 : 1
          }
          return b.popularity - a.popularity
        })
        .slice(0, limit || 5)
    }),
    formatSpecificationBilingual: vi.fn((spec: SpecificationOption) => 
      `${spec.specZh} ${spec.dosageForm} (${spec.specEn} ${spec.dosageForm})`
    ),
    dosageFormMap: {
      tablet: '片剂',
      capsule: '胶囊剂',
      syrup: '糖浆剂',
      injection: '注射剂'
    }
  }
})

const mockDrug: DrugMapping = {
  id: 'drug_001',
  nameZh: '阿司匹林',
  nameEn: 'Aspirin',
  aliasesZh: ['乙酰水杨酸'],
  aliasesEn: ['ASA'],
  pinyin: ['asipilin'],
  pinyinAbbr: 'asp',
  category: '解热镇痛药',
  therapeuticClass: '非甾体抗炎药'
}

describe('SpecificationRecommender', () => {
  const mockOnChange = vi.fn()
  const mockOnSpecSelect = vi.fn()

  beforeEach(() => {
    mockOnChange.mockClear()
    mockOnSpecSelect.mockClear()
  })

  it('renders placeholder message when no drug is selected', () => {
    render(
      <SpecificationRecommender
        drug={null}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    expect(screen.getByText('请先选择药品以获取规格推荐')).toBeInTheDocument()
  })

  it('renders dropdown button when drug is selected', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="tablet"
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    expect(button).toBeInTheDocument()
  })

  it('renders with selected value', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="tablet"
        value="100mg 片剂"
        onChange={mockOnChange}
      />
    )

    expect(screen.getByText('100mg 片剂')).toBeInTheDocument()
  })

  it('opens dropdown when clicked', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText('推荐规格 (5)'), { timeout: 3000 })
    
    expect(screen.getByText('推荐规格 (5)')).toBeInTheDocument()
  })

  it('displays specification recommendations', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText('100mg'), { timeout: 3000 })
    
    expect(screen.getByText('100mg')).toBeInTheDocument()
    expect(screen.getByText('75mg')).toBeInTheDocument()
  })

  it('displays common use badge for common specifications', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getAllByText('常用'), { timeout: 3000 })
    
    const commonBadges = screen.getAllByText('常用')
    expect(commonBadges.length).toBeGreaterThan(0)
  })

  it('displays frequency information', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => expect(screen.getAllByText('每日一次')).toHaveLength(3))
    expect(screen.getByText('每日三次')).toBeInTheDocument()
    expect(screen.getByText('按需使用')).toBeInTheDocument()
  })

  it('handles specification selection', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
        onSpecSelect={mockOnSpecSelect}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText('100mg'), { timeout: 3000 })
    
    const specOption = screen.getByText('100mg').closest('div')
    
    await act(async () => {
      fireEvent.click(specOption!)
    })

    expect(mockOnChange).toHaveBeenCalled()
    expect(mockOnSpecSelect).toHaveBeenCalled()
  })

  it('filters recommendations by dosage form', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="tablet"
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText('100mg'), { timeout: 3000 })
    
    expect(screen.getByText('100mg')).toBeInTheDocument()
    expect(screen.getByText('75mg')).toBeInTheDocument()
  })

  it('displays drug-based recommendation hint', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="tablet"
        value=""
        onChange={mockOnChange}
      />
    )

    expect(screen.getByText(/基于「阿司匹林」和所选剂型的智能推荐/)).toBeInTheDocument()
  })

  it('handles custom specification input', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByPlaceholderText('例如：50mg 片剂'), { timeout: 3000 })
    
    const customInput = screen.getByPlaceholderText('例如：50mg 片剂')
    
    await act(async () => {
      fireEvent.change(customInput, { target: { value: '200mg 片剂' } })
    })

    expect(mockOnChange).toHaveBeenCalledWith('200mg 片剂', null)
  })

  it('handles custom input submission with confirm button', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByPlaceholderText('例如：50mg 片剂'), { timeout: 3000 })
    
    const customInput = screen.getByPlaceholderText('例如：50mg 片剂')
    
    await act(async () => {
      fireEvent.change(customInput, { target: { value: '200mg 片剂' } })
    })

    mockOnChange.mockClear()
    
    const confirmButton = screen.getByText('确认')
    
    await act(async () => {
      fireEvent.click(confirmButton)
    })

    expect(mockOnChange).toHaveBeenCalledWith('200mg 片剂', null)
  })

  it('renders disabled state correctly', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
        disabled={true}
      />
    )

    const button = screen.getByRole('button')
    expect(button).toBeDisabled()
  })

  it('displays manual input section', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText('或手动输入规格：'), { timeout: 3000 })
    
    expect(screen.getByText('或手动输入规格：')).toBeInTheDocument()
  })

  it('displays recommendation count', async () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
      />
    )

    const button = screen.getByRole('button', { name: /选择或输入规格/i })
    
    await act(async () => {
      fireEvent.click(button)
    })

    await waitFor(() => screen.getByText(/推荐规格 \(\d+\)/), { timeout: 3000 })
    
    expect(screen.getByText(/推荐规格 \(\d+\)/)).toBeInTheDocument()
  })

  it('applies custom className', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm=""
        value=""
        onChange={mockOnChange}
        className="custom-class"
      />
    )

    const container = screen.getByRole('button').closest('.custom-class')
    expect(container).toBeInTheDocument()
  })

  it('shows info icon with recommendation hint', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="tablet"
        value=""
        onChange={mockOnChange}
      />
    )

    const infoSection = screen.getByText(/基于「阿司匹林」和所选剂型的智能推荐/)
    expect(infoSection).toBeInTheDocument()
  })

  it('does not show recommendation hint when no recommendations', () => {
    render(
      <SpecificationRecommender
        drug={mockDrug}
        dosageForm="unknown_form"
        value=""
        onChange={mockOnChange}
      />
    )

    expect(screen.queryByText(/基于「阿司匹林」和所选剂型的智能推荐/)).not.toBeInTheDocument()
  })
})
