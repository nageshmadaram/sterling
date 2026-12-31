import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
  },
}));

import { NiftyRegimeBoard } from '../NiftyRegimeBoard';
import { useOrderWindowStore } from '../../../../store/useOrderWindowStore';

function makeRow(overrides: Record<string, unknown>) {
  return {
    id: 'r-1',
    session_date: '2027-01-01',
    signal_time: '10:00 IST',
    symbol: 'NIFTY2710525100CE',
    display_contract: 'NIFTY 25100 CE',
    underlying: 'NIFTY 50',
    strike: 25100,
    side: 'CE',
    action: 'BUY',
    expiry: '2027-01-05',
    lot_size: 65,
    entry_price: 150.0,
    current_price: 180.0,
    points_diff: 30.0,
    points_pct: 20.0,
    pnl_per_lot_inr: 1950.0,
    stop_loss: 120.0,
    target: 210.0,
    exit_price: 180.0,
    exit_time: '11:30 IST',
    status: 'EOD_EXIT',
    spot_at_entry: 25080.0,
    spot_current: 25140.0,
    feasibility_score: 78,
    setup_name: 'OR Breakout Long',
    pdf_concepts: ['01/20', '10/20'],
    reason: 'Closed > OR high with EMA9>EMA21',
    data_source: 'archive_raw_json',
    historical: true,
    order_eligible: false,
    ...overrides,
  };
}

const MULTI_DAY_FEED = {
  source: 'historical_archive',
  market_open: false,
  as_of: '2027-01-01T16:00:00+05:30',
  total_signals: 6,
  active_count: 0,
  closed_count: 5,
  wins: 3,
  losses: 2,
  net_points: 52.0,
  sessions: [],
  signals: [
    // Defensive check: static BASELINE_REF / WATCH must never appear.
    makeRow({ id: 'watch-1', session_date: '2027-01-01', display_contract: 'NIFTY 25900 CE', status: 'BASELINE_REF', points_diff: 0 }),
    makeRow({ id: 'd1', session_date: '2027-01-01', display_contract: 'NIFTY 25100 CE', signal_time: '10:00 IST', entry_price: 150, current_price: 185, points_diff: 35, status: 'TARGET_HIT' }),
    makeRow({ id: 'd2', session_date: '2026-12-31', display_contract: 'NIFTY 25050 PE', side: 'PE', signal_time: '11:00 IST', entry_price: 120, current_price: 96, points_diff: -24, status: 'STOP_HIT' }),
    makeRow({ id: 'd3', session_date: '2026-12-30', display_contract: 'NIFTY 25000 CE', signal_time: '10:30 IST', entry_price: 140, current_price: 162, points_diff: 22, status: 'EOD_EXIT' }),
    makeRow({ id: 'd4', session_date: '2026-12-29', display_contract: 'NIFTY 24950 PE', side: 'PE', signal_time: '13:00 IST', entry_price: 100, current_price: 130, points_diff: 30, status: 'TARGET_HIT' }),
    makeRow({ id: 'd5', session_date: '2026-12-28', display_contract: 'NIFTY 24900 CE', signal_time: '09:45 IST', entry_price: 110, current_price: 99, points_diff: -11, status: 'STOP_HIT' }),
  ],
  rules_summary: {
    style: 'Long-option defined-risk (BUY CE / BUY PE) — 2:1 R:R',
    stop_loss_pct: 20,
    target_pct: 40,
    entry_window: '09:45–14:30 IST',
    eod_exit: '15:15 IST',
    pdf_filters: 'OR breakout + EMA9/EMA21 + 20% SL / 40% Target',
  },
  read_only: true,
  auto_execution: false,
  disclaimer: 'Manual order ticket only.',
};

function renderBoard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <NiftyRegimeBoard />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mockGet.mockReset();
  useOrderWindowStore.getState().closeOrderWindow();
  mockGet.mockImplementation((url: string) => {
    if (url === '/api/v1/kite/status') {
      return Promise.resolve({ connected: false, account_id: null, message: 'Not connected' });
    }
    if (url.startsWith('/api/v1/nifty-regime/signals')) {
      return Promise.resolve(MULTI_DAY_FEED);
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
});

afterEach(cleanup);

describe('NiftyRegimeBoard (minimal feed redesign)', () => {
  it('shows Today & Yesterday expanded, 3rd day collapsed, loads older days progressively, and excludes WATCH rows', async () => {
    renderBoard();

    // Top 2 days auto-expanded
    expect(await screen.findByText('25100 CE')).toBeTruthy();
    expect(screen.getByText('25050 PE')).toBeTruthy();
    expect(screen.getByText('Today')).toBeTruthy();
    expect(screen.getByText('Yesterday')).toBeTruthy();

    // WATCH row never rendered
    expect(screen.queryByText('25900 CE')).toBeNull();
    expect(screen.queryByText('WATCH')).toBeNull();

    // Pure calendar icon (no verbose "Pick date")
    const calBtn = screen.getByRole('button', { name: 'Open calendar' });
    expect(calBtn.textContent?.trim()).toBe('');

    // 3rd day shown collapsed; 4th & 5th loaded on scroll/click
    expect(screen.getByText('30 Dec 2026')).toBeTruthy();
    expect(screen.queryByText('25000 CE')).toBeNull();
    expect(screen.queryByText('29 Dec 2026')).toBeNull();

    // Expand 3rd day accordion
    fireEvent.click(screen.getByRole('button', { name: /30 Dec 2026/i }));
    expect(screen.getByText('25000 CE')).toBeTruthy();

    // Load older days (progressive batching)
    fireEvent.click(screen.getByRole('button', { name: 'Load older days (2)' }));
    expect(screen.getByText('29 Dec 2026')).toBeTruthy();
    expect(screen.getByText('28 Dec 2026')).toBeTruthy();

    // Explicit BUY CE / BUY PE labels (never bare BUY or red BUY)
    const buyCeBadge = screen.getAllByText('BUY CE')[0];
    const buyPeBadge = screen.getByText('BUY PE');
    expect(buyCeBadge.className).toContain('nr-side-pill--ce');
    expect(buyPeBadge.className).toContain('nr-side-pill--pe');
    expect(buyPeBadge.className).not.toContain('nr-neg');

    // Bracketed signed deltas
    expect(screen.getByText('₹185.00 (+35.00)')).toBeTruthy();
    expect(screen.getByText('₹96.00 (−24.00)')).toBeTruthy();

    // Tap row to reveal clean 2-column details drawer
    expect(screen.queryByText('Closed > OR high with EMA9>EMA21')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'NIFTY 25100 CE details' }));
    expect(screen.getByText('Closed > OR high with EMA9>EMA21')).toBeTruthy();
    expect(screen.getByText('SL / Target')).toBeTruthy();
  });

  it('supports single-day, date-range, and Last 3D/5D calendar presets with zero extra API calls', async () => {
    renderBoard();
    await screen.findByText('25100 CE');

    const signalCalls = () =>
      mockGet.mock.calls.filter(([url]) => String(url).startsWith('/api/v1/nifty-regime/signals')).length;
    expect(signalCalls()).toBe(1);

    const calBtn = screen.getByRole('button', { name: 'Open calendar' });
    fireEvent.click(calBtn);
    const dialog = screen.getByRole('dialog', { name: 'Filter by date or range' });

    // Last 5D preset shows all 5 days expanded
    fireEvent.click(within(dialog).getByRole('button', { name: 'Last 5D' }));
    expect(calBtn.textContent).toContain('Last 5D');
    expect(screen.getByText('24950 PE')).toBeTruthy();
    expect(screen.getByText('24900 CE')).toBeTruthy();

    // Open calendar again (opens on Jan 2027 since range ends 1 Jan), go back to Dec 2026, select 28 -> 30 Dec range
    fireEvent.click(calBtn);
    const decDialog = screen.getByRole('dialog', { name: 'Filter by date or range' });
    fireEvent.click(within(decDialog).getByRole('button', { name: 'Previous month' }));
    fireEvent.click(within(decDialog).getByRole('button', { name: /28 Dec, 1 signal/i }));
    fireEvent.click(within(decDialog).getByRole('button', { name: /30 Dec, 1 signal/i }));
    fireEvent.click(within(decDialog).getByRole('button', { name: 'Done' }));

    expect(calBtn.textContent).toContain('28–30 Dec');
    expect(screen.getByText('24900 CE')).toBeTruthy();
    expect(screen.getByText('24950 PE')).toBeTruthy();
    expect(screen.getByText('25000 CE')).toBeTruthy();
    expect(screen.queryByText('25100 CE')).toBeNull();

    // All resets cleanly
    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    expect(calBtn.textContent?.trim()).toBe('');
    expect(screen.getByText('25100 CE')).toBeTruthy();
    expect(signalCalls()).toBe(1);
  });

  it('shows green Buy button on live eligible ACTIVE row and opens Sterling manual order ticket', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/nifty-regime/signals')) {
        return Promise.resolve({
          ...MULTI_DAY_FEED,
          source: 'live_kite',
          market_open: true,
          signals: [
            makeRow({
              id: 'live-1',
              session_date: '2027-01-01',
              display_contract: 'NIFTY 25100 CE',
              symbol: 'NIFTY2710525100CE',
              entry_price: 150.0,
              current_price: 172.5,
              points_diff: 22.5,
              stop_loss: 120.0,
              target: 210.0,
              exit_price: null,
              exit_time: null,
              status: 'ACTIVE',
              historical: false,
              order_eligible: true,
            }),
          ],
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderBoard();
    expect(await screen.findByText('₹172.50 (+22.50)')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Buy NIFTY 25100 CE' }));

    const state = useOrderWindowStore.getState();
    expect(state.isOpen).toBe(true);
    expect(state.options).toMatchObject({
      symbol: 'NIFTY2710525100CE',
      exchange: 'NFO',
      initialSide: 'BUY',
      initialQty: 65,
      lotSize: 65,
      lastPrice: 172.5,
      tag: 'NIFTY_REGIME',
      fromSignal: true,
      planStop: 120.0,
      initialSlPct: -20.0,
      initialTgtPct: 40.0,
    });
  });
});
