import {useEditionStore} from '../../../studio/editionStore';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {act,render,screen,fireEvent} from '@testing-library/react';
import React from 'react';
import { SignalDetailPane } from '../SignalDetailPane';

const NOW = Date.UTC(2026, 9, 5, 5, 30); // 11:00 IST
const h = vi.hoisted(() => ({ detail: null as any, open: vi.fn() }));

vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineDetail: () => ({ data: h.detail, isLoading: false, isError: false, dataUpdatedAt: 0 }),
  useEnginePlaceOrder: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../../../hooks/useKite', () => ({ useKiteQuote: () => ({ data: {} }) }));
vi.mock('../../../hooks/useReplayStore', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../hooks/useReplayStore')>(),
  useEffectiveNowMs: () => NOW,
}));
vi.mock('../../../store/useOrderWindowStore', () => ({
  useOrderWindowStore: (sel: (s: any) => unknown) => sel({ openOrderWindow: h.open }),
}));
vi.mock('../NavigatorEvidencePanel', () => ({ NavigatorEvidencePanel: () => null }));

const leg = (over: Record<string, unknown> = {}) => ({
  moneyness: 'ATM', option_type: 'CE', option_symbol: 'NIFTY26OCT25000CE', strike: 25000, expiry: '2026-10-27',
  lot_size: 75, dte: 22, last_price: 102, bid: 101, ask: 103, iv: 0.12, delta: 0.5, gamma: 0.001, theta: -5, vega: 10,
  greeks_solved: true, depth_buy: [], depth_sell: [],
  entry_premium: 100, initial_stop_premium: 80, trail_stop_premium: null, target_premium: null, is_active: true,
  ...over,
});

function detail(over: Record<string, unknown> = {}, legOver: Record<string, unknown> = {}) {
  return {
    token: 1, symbol: 'NIFTY', exchange: 'NFO', underlying: 'NIFTY', timestamp_ms: NOW - 3_600_000,
    spot_now: 25010, stop_loss: 24900, options: [leg(legOver)], source: 'spot', is_active: true, ...over,
  };
}

function renderPane() {
  render(<SignalDetailPane token={1} underlying="NIFTY" timestamp_ms={NOW - 3_600_000}
    onClose={() => {}} onShowSetup={() => {}} onShowOptionChain={() => {}} />);
  const row = screen.getAllByText(/NIFTY/).find((el) => el.closest('[style]'));
  if (row) fireEvent.mouseEnter(row.closest('div')!);
}

beforeEach(() => { h.open.mockClear(); localStorage.clear(); });

// Audit 2026-11-13 UI-ST-04-1 / UI-ST-04-2.
describe('SignalDetailPane option-leg actions', () => {
  it('never offers SELL (SuperTrend is long-only)', () => {
    h.detail = detail();
    renderPane();
    expect(screen.queryByText('SELL')).toBeNull();
    expect(screen.queryByTitle('Sell')).toBeNull();
  });

  it('a leg the board would refuse has Buy disabled with the reason', () => {
    h.detail = detail({}, { initial_stop_premium: null, trail_stop_premium: null });
    renderPane();
    const buys = screen.queryAllByText('BUY');
    expect(buys.length).toBeGreaterThan(0);
    const btn = buys[0].closest('button')!;
    expect(btn.getAttribute('title')).toMatch(/No stop is in force/);
    fireEvent.click(btn);
    expect(h.open).not.toHaveBeenCalled();
  });

  it('a buyable leg opens a BUY order window', () => {
    h.detail = detail();
    renderPane();
    const btn = screen.getAllByText('BUY')[0].closest('button')!;
    expect(btn.getAttribute('title')).not.toMatch(/stop/i);
    fireEvent.click(btn);
    expect(h.open).toHaveBeenCalledWith(expect.objectContaining({ initialSide: 'BUY', symbol: 'NIFTY26OCT25000CE' }));
  });
});

afterEach(()=>useEditionStore.getState().clear());
it.each(['navigator','spot'] as const)('keeps an archived Navigator response outside Studio for request source %s',source=>{
 h.detail=detail({source:'navigator',navigator:{status:'CONFIRMED',execution_eligible:true,reason_codes:[]}});
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));
 render(<SignalDetailPane token={1} underlying="NIFTY" timestamp_ms={NOW-3_600_000} source={source} onClose={()=>{}} onShowSetup={()=>{}} onShowOptionChain={()=>{}}/>);
 expect(screen.getByRole('region',{name:'Excluded Studio strategy detail'})).toBeVisible();expect(screen.queryByText('BUY')).toBeNull();expect(h.open).not.toHaveBeenCalled();
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(screen.queryByRole('region',{name:'Excluded Studio strategy detail'})).toBeNull();expect(screen.getByText('Value-Flow Navigator')).toBeVisible();expect(h.open).not.toHaveBeenCalled();
});
