import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import SummaryPreviewCard from './SummaryPreviewCard';

describe('Summary evidence boundaries', () => {
  it('does not count missing placeholders or derive a professional quality grade', () => {
    render(<SummaryPreviewCard drugName={{ cn: '合成药品', en: 'Synthetic', inn: '' }}
      dosageForm="片剂" pkParams={{ t12: '—', bioavailability: '', cmax: 'N/A' }}
      sourceCoverage={{ covered: 0, total: 1, partial: 1 }} qualityScore={99} />);
    expect(screen.getByText('0 项参数')).toBeInTheDocument();
    expect(screen.getByText('尚未形成带原文定位和研究条件的PK摘要；请查阅来源资料。')).toBeInTheDocument();
    expect(screen.queryByText('99/100')).not.toBeInTheDocument();
    expect(screen.queryByText('100%')).not.toBeInTheDocument();
    expect(screen.getByText('有结果 0 · 部分获取 1 · 未检出 0 · 错误 0')).toBeInTheDocument();
  });

  it('handles an empty selection without NaN percentages and keeps failures distinct', () => {
    const view = render(<SummaryPreviewCard drugName={{ cn: '合成药品', en: 'Synthetic', inn: '' }}
      dosageForm="" pkParams={{ t12: '', bioavailability: '' }} sourceCoverage={{ covered: 0, total: 0 }} />);
    expect(screen.getByText('0 个来源')).toBeInTheDocument();
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
    view.rerender(<SummaryPreviewCard drugName={{ cn: '合成药品', en: 'Synthetic', inn: '' }}
      dosageForm="" pkParams={{ t12: '', bioavailability: '' }} sourceCoverage={{ covered: 1, total: 4, partial: 1, notFound: 1, errors: 1 }} />);
    expect(screen.getByText('有结果 1 · 部分获取 1 · 未检出 1 · 错误 1')).toBeInTheDocument();
    expect(screen.getByText('查询状态不表示资料或全文完整，也不表示医学复核通过。')).toBeInTheDocument();
  });
});
