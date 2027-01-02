import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    put: vi.fn(),
  },
}));

vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ data: { connected: true, account_id: 'acc-1' } }),
  useKiteLtp: () => ({ data: undefined }),
}));

vi.mock('../../../../store/useViewStore', () => ({
  useIsSimulation: () => false,
}));

import { SectorRsBoard } from '../SectorRsBoard';
import { useOrderWindowStore } from '../../../../store/useOrderWindowStore';

const SNAPSHOT = {
  strategy: 'sector_rs',
  strategy_name: 'Sector RS',
  session_date: '2027-01-02',
  evaluated_at: '2027-01-02T10:15:00+05:30',
  market_open: true,
  mapping_source: 'account_sector_map',
  classification_issue: null,
  universe_fingerprint: 'fp123',
  catalog_count: 1450,
  selected_count: 420,
  unmapped_sectors: [],
  unavailable_indices: [],
  anchor: {
    regime: 'BULLISH',
    symbol: 'NSE:NIFTY 50',
    open: 24540,
    high: 24645,
    low: 24530,
    close: 24628,
    prev_close: 24500,
    chg_pct: 0.52,
    clv: 0.85,
    body_ratio: 0.77,
    or_high: 24645,
    or_low: 24530,
    confirmed_at: '2027-01-02T09:15:00+05:30',
    reason: '09:45 30m close bullish (+0.52%, CLV 0.85, Body 0.77).',
  },
  sectors: [
    {
      index_key: 'NSE:NIFTY AUTO',
      label: 'Auto',
      tradingsymbol: 'NIFTY AUTO',
      open: 22100,
      close: 22340,
      prev_close: 22000,
      chg_prev_pct: 1.55,
      chg_open_pct: 1.09,
      rs_prev_pct: 1.03,
      rs_open_pct: 0.73,
      rs_score: 0.91,
      rank: 1,
      picked: true,
      overlap_warning: false,
      constituent_count: 12,
      available: true,
      unavailable_reason: null,
    },
  ],
  candidates: [
    {
      key: 'NSE:M&M',
      tradingsymbol: 'M&M',
      exchange: 'NSE',
      sector_key: 'NSE:NIFTY AUTO',
      sector_label: 'Auto',
      direction: 'LONG',
      chg_prev_pct: 2.1,
      chg_open_pct: 1.4,
      rs_vs_nifty: 1.58,
      rs_vs_sector: 0.55,
      setup_type: 'OR_BREAKOUT',
      levels: {
        pdh: 3095,
        pdl: 2955,
        pdc: 2970,
        orh_30: 3020,
        orl_30: 2992,
        r1_30: 3095,
        s1_30: 2955,
        swing_high_15: 3025,
        swing_low_15: 2996,
        ema20_15: 3012,
        atr_15: 10,
      },
      entry: 3022,
      stop_loss: 2994,
      target_1: 3092,
      target_2: 3130,
      ltp: 3024,
      signed_dist_pct: 0.07,
      chase_risk_ratio: 0.07,
      chase_band: 8.4,
      nominal_rr: 2.5,
      effective_rr: 2.27,
      state: 'OPTIMAL_ENTRY',
      consolidated_rank: 1,
      selected_pick: true,
      overlap_blocked: false,
      reason: 'Optimal trigger zone: +0.07% past entry.',
      signal_at: '2027-01-02T10:00:00+05:30',
    },
  ],
  winner: null,
  read_only: true,
  live_execution: false,
  auto_execution: false,
  order_eligible: true,
  disclaimer: 'Read-only Sector RS signals.',
};

describe('SectorRsBoard', () => {
  beforeEach(() => {
    mockGet.mockReset();
    useOrderWindowStore.setState({ isOpen: false, options: null });
  });
  afterEach(cleanup);

  it('renders Nifty 30m anchor, Top-3 sector RS bars, and consolidated Pick #1 with manual ticket handoff', async () => {
    mockGet.mockResolvedValue(SNAPSHOT);
    const openChart = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <SectorRsBoard onOpenChart={openChart} />
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/1\. Nifty 50 30-Min Anchor/i)).toBeTruthy();
    expect(screen.getByText('BULLISH')).toBeTruthy();
    expect(screen.getAllByText('Auto').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('#1 M&M')).toBeTruthy();
    expect(screen.getByText('PICK #1 · OPTIMAL')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Chart' }));
    expect(openChart).toHaveBeenCalledWith('NSE:M&M');

    fireEvent.click(screen.getByRole('button', { name: 'Buy Ticket' }));
    expect(useOrderWindowStore.getState().isOpen).toBe(true);
    expect(useOrderWindowStore.getState().options?.symbol).toBe('M&M');
    expect(useOrderWindowStore.getState().options?.tag).toBe('SECTOR_RS');
  });
});
