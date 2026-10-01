import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@/test/utils';
import ProgressGrid from './ProgressGrid';
import DatasourcePanel from './DatasourcePanel';
import DataSourceProgress from './DataSourceProgress';
import QueryHistoryList from './QueryHistoryList';

describe('partial acquisition display', () => {
  const source = { id: 'health_canada', name: 'Health Canada', status: 'partial' as const, icon: '🇨🇦', message: '查询已结束，部分获取；检索覆盖仍有缺口' };
  it('finishes the grid at100% with an orange partial card and no success check', () => {
    render(<ProgressGrid sources={[source]} expandedCardId={null} onCardToggle={vi.fn()} />);
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
    expect(screen.getByRole('region', { name: /已结束 · 部分获取/ })).toHaveClass('datasource-card-partial');
    expect(screen.getByText('⚠ 部分获取 1')).toBeInTheDocument();
    expect(screen.queryByText('✅')).not.toBeInTheDocument();
  });
  it('shows partial coverage when old raw success is supplied to the result panel', () => {
    render(<DatasourcePanel id="health_canada" name="Health Canada" icon="🇨🇦" status="success" data={{ status: 'success', coverage: { search_complete: false } }} isExpanded={false} onToggle={vi.fn()} />);
    expect(screen.getByText('⚠ 已结束 · 部分获取')).toHaveClass('badge-warning');
    expect(screen.queryByText('✓ 成功')).not.toBeInTheDocument();
  });
  it('counts partial as finished in the compact progress widget', () => {
    render(<DataSourceProgress sources={[source]} />);
    expect(screen.getByText('1 / 1 数据源已完成')).toBeInTheDocument();
    expect(screen.getByText('100%')).toBeInTheDocument();
    expect(screen.getByText('⚠ 已结束 · 部分获取')).toBeInTheDocument();
  });
  it('keeps completed partial history orange', () => {
    render(<QueryHistoryList history={[{ id: 'synthetic', task_id: 'synthetic', drug_name: 'Synthetic', dosage_form: 'tablet', status: 'PARTIAL', created_at: new Date().toISOString() }]} onReQuery={vi.fn()} onDelete={vi.fn()} onClear={vi.fn()} />);
    expect(screen.getByText('已结束 · 覆盖有缺口')).toHaveClass('badge-warning');
  });
});
