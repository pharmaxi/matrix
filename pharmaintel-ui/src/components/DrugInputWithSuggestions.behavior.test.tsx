import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@/test/utils';
import DrugInputWithSuggestions from './DrugInputWithSuggestions';

const { search, cancel } = vi.hoisted(() => ({ search: vi.fn(), cancel: vi.fn() }));
vi.mock('@/services/drugSearchService', () => ({ DrugSearchService: vi.fn().mockImplementation(() => ({ search, cancel })) }));

const candidate = (name: string) => ({ id: name, nameEn: name, nameZh: '', source: 'external', confidence: 0.5 });
function Controlled({ onEnter = vi.fn(), onChange = vi.fn() }) {
  const [value, setValue] = useState('');
  return <div onKeyDown={onEnter}><DrugInputWithSuggestions value={value} onChange={(next, drug) => { setValue(next); onChange(next, drug); }} /></div>;
}
async function tick() { await act(async () => { await vi.advanceTimersByTimeAsync(200); }); }

describe('Drug input asynchronous and keyboard behavior', () => {
  beforeEach(() => { vi.useFakeTimers(); vi.clearAllMocks(); search.mockReset(); });
  afterEach(() => { vi.useRealTimers(); });

  it('drops a late old result immediately after a newer edit before its debounce fires', async () => {
    let finishOld!: (value: unknown) => void;
    search.mockReturnValueOnce(new Promise(resolve => { finishOld = resolve; })).mockResolvedValueOnce({ results: [candidate('New medicine')], sources: ['external'] });
    render(<Controlled />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'Old medicine' } });
    await tick();
    fireEvent.change(input, { target: { value: 'New medicine' } });
    await act(async () => finishOld({ results: [candidate('Old medicine')], sources: ['external'] }));
    expect(screen.queryByText('Old medicine')).not.toBeInTheDocument();
    await tick();
    expect(screen.getByText('New medicine')).toBeInTheDocument();
  });

  it('ignores an old failure and leaves a newer result visible', async () => {
    let failOld!: (error: Error) => void;
    search.mockReturnValueOnce(new Promise((_resolve, reject) => { failOld = reject; })).mockResolvedValueOnce({ results: [candidate('New medicine')], sources: ['external'] });
    render(<Controlled />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'Old medicine' } });
    await tick();
    fireEvent.change(input, { target: { value: 'New medicine' } });
    await tick();
    await act(async () => failOld(new Error('old failure')));
    expect(screen.getByText('New medicine')).toBeInTheDocument();
  });

  it('does not restore pending suggestions after Escape', async () => {
    let finish!: (value: unknown) => void;
    search.mockReturnValue(new Promise(resolve => { finish = resolve; }));
    render(<Controlled />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'Pending medicine' } });
    await tick();
    fireEvent.keyDown(input, { key: 'Escape' });
    await act(async () => finish({ results: [candidate('Pending medicine')], sources: ['external'] }));
    expect(screen.queryByText('Pending medicine')).not.toBeInTheDocument();
  });

  it('does not consume Enter when a suggestion has not been highlighted', async () => {
    search.mockResolvedValue({ results: [candidate('Other medicine')], sources: ['external'] });
    const onEnter = vi.fn();
    const onChange = vi.fn();
    render(<Controlled onEnter={onEnter} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'My medicine' } });
    await tick();
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onEnter.mock.calls[0][0].defaultPrevented).toBe(false);
    expect(onChange).toHaveBeenLastCalledWith('My medicine', null);
  });

  it('keeps Chinese composition Enter inside the input and searches only the completed text', async () => {
    search.mockResolvedValue({ results: [], sources: [] });
    const onEnter = vi.fn();
    render(<Controlled onEnter={onEnter} />);
    const input = screen.getByRole('textbox');
    fireEvent.compositionStart(input);
    fireEvent.change(input, { target: { value: '中药名称' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await tick();
    expect(onEnter).not.toHaveBeenCalled();
    expect(search).not.toHaveBeenCalled();
    fireEvent.compositionEnd(input);
    await tick();
    expect(search).toHaveBeenCalledWith('中药名称');
  });
});
