import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
const state = vi.hoisted(() => ({ simulation: false, query: {} as any, post: vi.fn(), put: vi.fn(), chain: vi.fn() }));
vi.mock('../../../store/useViewStore', () => ({ useIsSimulation: () => state.simulation }));
vi.mock('../../../hooks/useKiteOptionChain', () => ({ useKiteOptionChain: (symbol: string) => { state.chain(symbol); return { data: { chain: {}, expiries: [] } }; } }));
vi.mock('../../../utils/api', () => ({ api: { post: state.post, put: state.put } }));
vi.mock('@tanstack/react-query', () => ({
  useQuery: () => state.query,
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
  useMutation: ({ mutationFn }: any) => ({ isPending: false, mutate: mutationFn, mutateAsync: mutationFn }),
}));
import { PriceRulesPanel } from '../PriceRulesPanel';
const rule = { id: 'rule-1', revision: 9, state: 'DRAFT', account_id: 'A', exchange: 'NFO', symbol: 'NIFTYCE', quantity: 50, lot_size: 50, stop_points: 20, target_points: 40, valid_minutes: 90, max_slippage_pct: 2, entry_timeout_s: 10, filled: 0, exits: {}, comparison: 'MANUAL', error: '' };
beforeEach(() => { state.simulation = false; state.post.mockReset(); state.post.mockResolvedValue({}); state.put.mockReset(); state.put.mockResolvedValue({}); state.chain.mockClear(); state.query = { data: { entry_allowed: true, rules: [rule] } }; });
describe('Price Rules operator controls', () => {
  it('sends the displayed revision when arming', () => {
    render(<PriceRulesPanel />); fireEvent.click(screen.getByRole('button', { name: 'Arm revision 9' }));
    // Arming is a real-money instruction: the first click only asks for confirmation.
    expect(state.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm arm' }));
    expect(state.post).toHaveBeenCalledWith('/api/v1/price-rules/plans/rule-1/command', { revision: 9, action: 'arm' });
  });
  it('backs out of an arm without sending anything', () => {
    render(<PriceRulesPanel />); fireEvent.click(screen.getByRole('button', { name: 'Arm revision 9' }));
    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(state.post).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Arm revision 9' })).toBeInTheDocument();
  });
  it('blocks entries but preserves owned exits under an entry halt', () => {
    state.query.data = { entry_allowed: false, entry_blocker: 'SAFE_MODE', rules: [{ ...rule, state: 'OPEN', filled: 50 }] };
    render(<PriceRulesPanel />); expect(screen.getByRole('button', { name: 'Publish entry plan' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Exit owned 100%' }));
    expect(state.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm exit' }));
    expect(state.post).toHaveBeenCalledWith('/api/v1/price-rules/positions/rule-1/exit', { percent: 100 });
  });
  it('refuses commands from an unreadable snapshot', () => {
    state.query.isError = true; state.query.error = new Error('offline');
    render(<PriceRulesPanel />); expect(screen.getByRole('button', { name: 'Arm revision 9' })).toBeDisabled();
  });
  it('does not offer live controls or request a live chain in simulation', () => {
    state.simulation = true; render(<PriceRulesPanel />);
    expect(screen.queryByRole('button')).toBeNull(); expect(state.chain).toHaveBeenCalledWith('');
  });
  it('ignores Escape while typing', () => {
    state.query.data.rules = [{ ...rule, state: 'OPEN', filled: 50 }]; render(<PriceRulesPanel />);
    fireEvent.keyDown(screen.getByPlaceholderText('Select a call or put below'), { key: 'Escape' }); expect(state.post).not.toHaveBeenCalled();
  });
});
it('exports confirmed fills as gross history with exact identity', () => {
  const create = vi.fn(() => 'blob:report'); const revoke = vi.fn();
  vi.stubGlobal('URL', { createObjectURL: create, revokeObjectURL: revoke });
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  render(<PriceRulesPanel />); fireEvent.click(screen.getByRole('button', { name: /Export confirmed history/ }));
  expect(create).toHaveBeenCalledWith(expect.any(Blob)); expect(click).toHaveBeenCalled(); expect(revoke).toHaveBeenCalledWith('blob:report');
  click.mockRestore(); vi.unstubAllGlobals();
});


describe('Price Rules revision-bound draft editing', () => {
  it('prefills existing values and saves the original revision without arming', () => {
    render(<PriceRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'Edit revision 9' }));
    expect(screen.getByLabelText('Exact option')).toHaveValue('NIFTYCE');
    expect(screen.getByLabelText('Validity after arming (min)')).toHaveValue(90);
    fireEvent.change(screen.getByLabelText('Lots'), { target: { value: '2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save draft changes' }));
    expect(state.put).toHaveBeenCalledWith('/api/v1/price-rules/plans/rule-1', {
      exchange: 'NFO', symbol: 'NIFTYCE', lots: 2, stop_points: 20, target_points: 40,
      comparison: 'MANUAL', watch: '', level: 0, max_slippage_pct: 2,
      entry_timeout_s: 10, valid_minutes: 90, revision: 9,
    });
    expect(state.post).not.toHaveBeenCalled();
  });
  it('blocks a stale edit after a polling refresh', () => {
    const { rerender } = render(<PriceRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'Edit revision 9' }));
    state.query.data = { ...state.query.data, rules: [{ ...rule, revision: 10 }] };
    rerender(<PriceRulesPanel />);
    expect(screen.getByRole('button', { name: 'Save draft changes' })).toBeDisabled();
    expect(screen.getByText(/This plan changed/)).toBeInTheDocument();
    expect(state.put).not.toHaveBeenCalled();
  });
  it('discards local edits without any request', () => {
    render(<PriceRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'Edit revision 9' }));
    fireEvent.click(screen.getByRole('button', { name: 'Discard edit' }));
    expect(screen.getByRole('button', { name: 'Publish entry plan' })).toBeInTheDocument();
    expect(state.put).not.toHaveBeenCalled();
    expect(state.post).not.toHaveBeenCalled();
  });
  it('never offers edit on armed or exposed plans', () => {
    state.query.data.rules = [{ ...rule, state: 'ARMED' }, { ...rule, id: 'r2', state: 'OPEN', filled: 50 }];
    render(<PriceRulesPanel />);
    expect(screen.queryByRole('button', { name: /Edit revision/ })).not.toBeInTheDocument();
  });
});


it('requires renewed arm confirmation after the revision changes', () => {
  const { rerender } = render(<PriceRulesPanel />);
  fireEvent.click(screen.getByRole('button', { name: 'Arm revision 9' }));
  state.query.data = { ...state.query.data, rules: [{ ...rule, revision: 10 }] };
  rerender(<PriceRulesPanel />);
  expect(screen.getByRole('button', { name: 'Confirm arm' })).toBeDisabled();
  expect(screen.getByText(/Plan changed/)).toBeInTheDocument();
  expect(state.post).not.toHaveBeenCalled();
});
it('preserves the reviewed exit percentage even if the selector changes', () => {
  state.query.data.rules = [{ ...rule, state: 'OPEN', filled: 50 }];
  render(<PriceRulesPanel />);
  fireEvent.click(screen.getByRole('button', { name: 'Exit owned 100%' }));
  fireEvent.change(screen.getByLabelText('Exit size'), { target: { value: '25' } });
  fireEvent.click(screen.getByRole('button', { name: 'Confirm exit' }));
  expect(state.post).toHaveBeenCalledWith('/api/v1/price-rules/positions/rule-1/exit', { percent: 100 });
});
