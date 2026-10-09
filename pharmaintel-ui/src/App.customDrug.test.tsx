import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@/test/utils';
import userEvent from '@testing-library/user-event';
import App from '@/App';
import * as api from '@/lib/api';

const { search, cancel } = vi.hoisted(() => ({ search: vi.fn(), cancel: vi.fn() }));
vi.mock('@/services/drugSearchService', () => ({
  DrugSearchService: vi.fn().mockImplementation(() => ({ search, cancel })),
}));
vi.mock('@/lib/api', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/api')>(),
  submitQuery: vi.fn(), pollTask: vi.fn(), healthCheck: vi.fn(), fetchDatasources: vi.fn(),
}));

const source = { id: 'fda', name: 'FDA 药品信息', name_en: 'FDA', icon: '🇺🇸', enabled: true, timeout: 30, order: 1, estimated_duration: 30 };
const metformin = { id: 'drug_050', nameZh: '二甲双胍', nameEn: 'Metformin', source: 'local', confidence: 1, category: '降糖药' };

async function ready() {
  const user = userEvent.setup();
  render(<App />);
  await waitFor(() => expect(screen.getByRole('checkbox')).toBeChecked());
  await user.click(screen.getByRole('button', { name: /选择剂型/ }));
  await user.click(screen.getByRole('button', { name: '片剂 Tablet 普通口服片剂' }));
  return { user, input: screen.getByPlaceholderText(/请输入药品名称/) };
}

describe('App custom drug submission', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    search.mockResolvedValue({ results: [], sources: [] });
    vi.mocked(api.healthCheck).mockResolvedValue(true);
    vi.mocked(api.fetchDatasources).mockResolvedValue({ datasources: [source], total: 1, enabled_count: 1 });
    vi.mocked(api.submitQuery).mockResolvedValue({ task_id: 'custom-task' });
    vi.mocked(api.pollTask).mockResolvedValue({ task_id: 'custom-task', status: 'RUNNING', message: '查询中', drug_name: 'Custom', done: false });
  });
  afterEach(() => { vi.useRealTimers(); });

  it.each([
    ['  Ezetimibe  ', 'Ezetimibe', undefined],
    ['非奈利酮片', '非奈利酮片', '非奈利酮片'],
    ['达利雷生', '达利雷生', '达利雷生'],
    ['伏美替尼', '伏美替尼', '伏美替尼'],
    ['  艾司奥美拉唑镁肠溶胶囊  ', '艾司奥美拉唑镁肠溶胶囊', '艾司奥美拉唑镁肠溶胶囊'],
    ['warfarin potassium extended release', 'warfarin potassium extended release', undefined],
  ])('submits the free input %s without choosing a suggestion', async (inputText, raw, cn) => {
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: inputText } });
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    expect(api.submitQuery).toHaveBeenCalledWith(raw, ['fda'], cn, { dosage_form: '片剂', specification: undefined });
    expect(screen.getByRole('heading', { name: '查询进度' })).toBeInTheDocument();
  });

  it('allows a free query after the suggestion service rejects', async () => {
    search.mockRejectedValue(new Error('suggestion API unavailable'));
    const warn = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    try {
      const { user, input } = await ready();
      fireEvent.change(input, { target: { value: 'Trametinib dimethyl sulfoxide' } });
      await waitFor(() => expect(search).toHaveBeenCalled());
      await user.click(screen.getByRole('button', { name: /开始查询/ }));
      expect(api.submitQuery).toHaveBeenCalledWith('Trametinib dimethyl sulfoxide', ['fda'], undefined, { dosage_form: '片剂', specification: undefined });
    } finally { warn.mockRestore(); }
  });

  it('submits the typed name with Enter when suggestions are visible but unselected', async () => {
    search.mockResolvedValue({ results: [metformin], sources: ['local'] });
    const { input } = await ready();
    fireEvent.change(input, { target: { value: 'Metforminx' } });
    await screen.findByText('二甲双胍');
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(api.submitQuery).toHaveBeenCalledWith('Metforminx', ['fda'], undefined, { dosage_form: '片剂', specification: undefined }));
  });

  it('invalidates an old selected name and recommended strength after editing', async () => {
    search.mockResolvedValueOnce({ results: [metformin], sources: ['local'] });
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: 'Metformin' } });
    await user.click(await screen.findByText('二甲双胍'));
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }));
    await user.click(screen.getByText('500mg'));
    fireEvent.change(input, { target: { value: 'Ezetimibe' } });
    expect(screen.queryByText('已选择')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /500mg/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    expect(api.submitQuery).toHaveBeenCalledWith('Ezetimibe', ['fda'], undefined, { dosage_form: '片剂', specification: undefined });
  });

  it('supports explicitly choosing a Chinese-only candidate without inventing English', async () => {
    search.mockResolvedValue({ results: [{ id: 'cn-only', nameZh: '氨甲环酸', nameEn: '', source: 'external', confidence: 0.6 }], sources: ['external'] });
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: '氨甲' } });
    await user.click(await screen.findByText('环酸'));
    expect(input).toHaveValue('氨甲环酸');
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    expect(api.submitQuery).toHaveBeenCalledWith('氨甲环酸', ['fda'], '氨甲环酸', { dosage_form: '片剂', specification: undefined });
  });

  it('keeps a custom strength and independent dosage for a free input', async () => {
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: 'Free drug sodium' } });
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }));
    await user.type(screen.getByPlaceholderText('例如：50mg 片剂'), '37.5 mg/0.5 mL{Enter}');
    expect(api.submitQuery).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    expect(api.submitQuery).toHaveBeenCalledWith('Free drug sodium', ['fda'], undefined, { dosage_form: '片剂', specification: '37.5 mg/0.5 mL' });
  });

  it('waits for the Chinese IME to finish before suggesting or submitting', async () => {
    const { input } = await ready();
    fireEvent.compositionStart(input);
    fireEvent.change(input, { target: { value: '氨甲环酸' } });
    fireEvent.keyDown(input, { key: 'Enter', isComposing: true });
    expect(api.submitQuery).not.toHaveBeenCalled();
    await new Promise(resolve => setTimeout(resolve, 250));
    expect(search).not.toHaveBeenCalled();
    fireEvent.compositionEnd(input);
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 229 });
    expect(api.submitQuery).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(api.submitQuery).toHaveBeenCalledWith('氨甲环酸', ['fda'], '氨甲环酸', { dosage_form: '片剂', specification: undefined }));
  });

  it('moves a free query to the completed result and stores its real name in history', async () => {
    vi.mocked(api.pollTask).mockResolvedValue({
      task_id: 'custom-task', status: 'DONE', message: '查询已结束', drug_name: 'Ezetimibe', done: true,
      result: { task_id: 'custom-task', drug_name: 'Ezetimibe', status: 'DONE', message: '查询已结束', llm_status: '未配置', report_path: '', llm_report_path: '', report_text: '# 合成测试', completed_at: Date.now(), data: {} },
    });
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: 'Ezetimibe' } });
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    await waitFor(() => expect(JSON.parse(localStorage.getItem('pharmaintel_query_history') || '[]')[0]).toMatchObject({ drug_name: 'Ezetimibe', task_id: 'custom-task' }), { timeout: 2500 });
    expect(await screen.findByText('查询完成')).toBeInTheDocument();
    expect(screen.queryByText('78%')).not.toBeInTheDocument();
    expect(screen.queryByText('质量评分')).not.toBeInTheDocument();
    expect(screen.getByText('尚未形成带原文定位和研究条件的PK摘要；请查阅来源资料。')).toBeInTheDocument();
  });

  it.each(['非奈利酮片', 'Ezetimibe', 'Metformin'])('requeries the original history name %s rather than the previous form name', async (name) => {
    localStorage.setItem('pharmaintel_query_history', JSON.stringify([{
      id: 'history-custom', drug_name: name, dosage_form: '缓释微丸', task_id: 'older-task', status: 'DONE', created_at: new Date().toISOString(),
    }]));
    const { user, input } = await ready();
    fireEvent.change(input, { target: { value: 'Old medicine sodium' } });
    await user.click(screen.getByRole('button', { name: /选择或输入规格/ }));
    await user.type(screen.getByPlaceholderText('例如：50mg 片剂'), '37.5 mg{Enter}');
    await user.click(screen.getByRole('button', { name: /历史/ }));
    await user.click(screen.getByTitle('重新查询'));
    await waitFor(() => expect(api.submitQuery).toHaveBeenCalledWith(name, ['fda'], name === '非奈利酮片' ? name : name === 'Metformin' ? '二甲双胍' : undefined, { dosage_form: '缓释微丸', specification: undefined }));
  });

  it('does not substitute the previous dosage when the history record has none', async () => {
    localStorage.setItem('pharmaintel_query_history', JSON.stringify([{
      id: 'history-incomplete', drug_name: 'Ezetimibe', dosage_form: '', task_id: 'older-task', status: 'DONE', created_at: new Date().toISOString(),
    }]));
    const { user } = await ready();
    await user.click(screen.getByRole('button', { name: /历史/ }));
    await user.click(screen.getByTitle('重新查询'));
    await screen.findByText('请选择药品剂型');
    expect(api.submitQuery).not.toHaveBeenCalled();
  });

  it('retains the data source requirement when requerying a free history name', async () => {
    localStorage.setItem('pharmaintel_query_history', JSON.stringify([{
      id: 'history-no-source', drug_name: 'Ezetimibe', dosage_form: '片剂', task_id: 'older-task', status: 'DONE', created_at: new Date().toISOString(),
    }]));
    const { user } = await ready();
    await user.click(screen.getByRole('button', { name: '清空' }));
    await user.click(screen.getByRole('button', { name: /历史/ }));
    await user.click(screen.getByTitle('重新查询'));
    await screen.findByText('请至少选择一个数据源');
    expect(api.submitQuery).not.toHaveBeenCalled();
  });

  async function choosePubMedOnly() {
    const sources = api.FALLBACK_DATASOURCES;
    vi.mocked(api.fetchDatasources).mockResolvedValue({ datasources: sources, total: sources.length, enabled_count: sources.length });
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(screen.getAllByRole('checkbox')).toHaveLength(sources.length));
    const fdaCheckbox = screen.getByRole('checkbox', { name: /FDA 药品信息/ });
    await user.click(screen.getByRole('button', { name: /选择剂型/ }));
    await user.click(screen.getByRole('button', { name: '片剂 Tablet 普通口服片剂' }));
    fireEvent.change(screen.getByPlaceholderText(/请输入药品名称/), { target: { value: '非奈利酮片' } });
    expect(screen.getByPlaceholderText(/请输入药品名称/)).toHaveValue('非奈利酮片');
    await user.click(screen.getByRole('button', { name: '清空' }));
    const pubmedCheckbox = screen.getByRole('checkbox', { name: /PubMed/ });
    expect(pubmedCheckbox).not.toBeChecked();
    fireEvent.click(pubmedCheckbox);
    expect(pubmedCheckbox).toBeChecked();
    await user.click(screen.getByRole('button', { name: /开始查询/ }));
    return { user, fdaCheckbox };
  }

  it('shows only the submitted PubMed source before and after polling despite later form edits', async () => {
    vi.mocked(api.pollTask).mockResolvedValue({
      task_id: 'custom-task', status: 'RUNNING', message: '查询中', drug_name: '非奈利酮片', done: false,
      sources_progress: [{ id: 'pubmed', name: 'PubMed', status: 'running', message: '本任务检索中' }],
    });
    const { fdaCheckbox } = await choosePubMedOnly();
    expect(api.submitQuery).toHaveBeenCalledWith('非奈利酮片', ['pubmed'], '非奈利酮片', { dosage_form: '片剂', specification: undefined });
    expect(screen.getByText('0/1')).toBeInTheDocument();
    const grid = screen.getByRole('list', { name: '数据源查询状态列表' });
    expect(within(grid).getAllByRole('region')).toHaveLength(1);
    expect(within(grid).queryByRole('region', { name: /FDA|EMA|NMPA|CDE/ })).not.toBeInTheDocument();
    fireEvent.click(fdaCheckbox);
    await screen.findByRole('region', { name: 'PubMed - 查询中' }, { timeout: 2500 });
    expect(within(grid).getAllByRole('region')).toHaveLength(1);
    expect(screen.getByText('0/1')).toBeInTheDocument();
    expect(screen.queryByText('0/12')).not.toBeInTheDocument();
  });

  it('does not count unselected backend failures or pending sources in completed coverage or history', async () => {
    vi.mocked(api.pollTask).mockResolvedValue({
      task_id: 'custom-task', status: 'DONE', message: '查询已结束', drug_name: '非奈利酮片', done: true,
      sources_progress: [
        { id: 'pubmed', name: 'PubMed', status: 'success', message: '已取得部分资料' },
        { id: 'fda_drugs', name: 'FDA', status: 'error', message: '未选来源的旧错误' },
        { id: 'ema', name: 'EMA', status: 'pending', message: '未选来源的旧状态' },
      ],
      result: { task_id: 'custom-task', drug_name: '非奈利酮片', status: 'DONE', message: '查询已结束', llm_status: '未配置', report_path: '', llm_report_path: '', report_text: '# 合成测试', completed_at: Date.now(), data: {
        pubmed: { status: 'success', coverage: { search_complete: false } }, fda: { status: 'error' },
      } },
    });
    await choosePubMedOnly();
    await waitFor(() => expect(JSON.parse(localStorage.getItem('pharmaintel_query_history') || '[]')[0]).toMatchObject({ status: 'PARTIAL', source_statuses: [{ id: 'pubmed', status: 'partial' }] }), { timeout: 2500 });
    expect(await screen.findByText('查询已结束，部分获取')).toBeInTheDocument();
    const grid = screen.getByRole('list', { name: '数据源查询状态列表', hidden: true });
    expect(within(grid).getAllByRole('region', { hidden: true })).toHaveLength(1);
    expect(within(grid).queryByText('未选来源的旧错误')).not.toBeInTheDocument();
    expect(within(grid).queryByText('未选来源的旧状态')).not.toBeInTheDocument();
    expect(screen.getAllByText('1/1').length).toBeGreaterThan(0);
  });
});
