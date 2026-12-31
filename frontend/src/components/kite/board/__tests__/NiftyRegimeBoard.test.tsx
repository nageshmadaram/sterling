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

const MOCK_ARCHIVE_FEED = {
  source: 'historical_archive',
  market_open: false,
  as_of: '2026-12-31T22:55:00+05:30',
  total_signals: 4,
  active_count: 0,
  closed_count: 3,
  wins: 2,
  losses: 1,
  net_points: 63.88,
  sessions: [
    { date: '2026-12-30', count: 1, label: '2026-12-30' },
    { date: '2026-08-27', count: 1, label: '2026-08-27' },
    { date: '2026-08-25', count: 1, label: '2026-08-25' },
    { date: '2026-08-24', count: 1, label: '2026-08-24' },
  ],
  signals: [
    {
      // Intentionally included to prove client defensively strips BASELINE_REF / WATCH rows.
      id: 'pdf-2026-12-30-25100PE',
      session_date: '2026-12-30',
      signal_time: '15:30 IST (Watch)',
      symbol: 'NIFTY2710525100PE',
      display_contract: 'NIFTY 25100 PE',
      underlying: 'NIFTY 50',
      strike: 25100,
      side: 'PE',
      action: 'BUY',
      expiry: '2027-01-05',
      lot_size: 65,
      entry_price: 164.0,
      current_price: 164.0,
      points_diff: 0.0,
      points_pct: 0.0,
      pnl_per_lot_inr: 0.0,
      stop_loss: 131.2,
      target: 229.6,
      exit_price: null,
      exit_time: null,
      status: 'BASELINE_REF',
      spot_at_entry: 24905.0,
      spot_current: 25078.65,
      feasibility_score: 81,
      setup_name: 'Gamma Flip Break',
      pdf_concepts: ['01/20', '11/20'],
      reason: 'Trigger if spot breaks < 24905 flip',
      data_source: 'pdf_baseline_2026_12_30',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-27-1045-24150PE',
      session_date: '2026-08-27',
      signal_time: '10:45 IST',
      symbol: 'NIFTY26090124150PE',
      display_contract: 'NIFTY 24150 PE',
      underlying: 'NIFTY 50',
      strike: 24150,
      side: 'PE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 76.5,
      current_price: 61.2,
      points_diff: -15.3,
      points_pct: -20.0,
      pnl_per_lot_inr: -994.5,
      stop_loss: 61.2,
      target: 107.1,
      exit_price: 61.2,
      exit_time: '11:30 IST',
      status: 'STOP_HIT',
      spot_at_entry: 24140.0,
      spot_current: 24190.0,
      feasibility_score: 72,
      setup_name: 'OR Breakdown Long',
      pdf_concepts: ['01/20', '04/20'],
      reason: 'Closed < OR low (24160) with EMA9<EMA21',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-25-1430-24200CE',
      session_date: '2026-08-25',
      signal_time: '14:30 IST',
      symbol: 'NIFTY26090124200CE',
      display_contract: 'NIFTY 24200 CE',
      underlying: 'NIFTY 50',
      strike: 24200,
      side: 'CE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 190.3,
      current_price: 231.2,
      points_diff: 40.9,
      points_pct: 21.49,
      pnl_per_lot_inr: 2658.5,
      stop_loss: 152.24,
      target: 266.42,
      exit_price: 231.2,
      exit_time: '15:15 IST',
      status: 'EOD_EXIT',
      spot_at_entry: 24220.0,
      spot_current: 24260.0,
      feasibility_score: 78,
      setup_name: 'OR Breakout Long',
      pdf_concepts: ['01/20', '10/20'],
      reason: 'Closed > OR high (24210) with EMA9>EMA21',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
    {
      id: 'archive-2026-08-24-0945-24250PE',
      session_date: '2026-08-24',
      signal_time: '09:45 IST',
      symbol: 'NIFTY26090124250PE',
      display_contract: 'NIFTY 24250 PE',
      underlying: 'NIFTY 50',
      strike: 24250,
      side: 'PE',
      action: 'BUY',
      expiry: '2026-09-01',
      lot_size: 65,
      entry_price: 95.7,
      current_price: 133.98,
      points_diff: 38.28,
      points_pct: 40.0,
      pnl_per_lot_inr: 2488.2,
      stop_loss: 76.56,
      target: 133.98,
      exit_price: 133.98,
      exit_time: '11:00 IST',
      status: 'TARGET_HIT',
      spot_at_entry: 24240.0,
      spot_current: 24180.0,
      feasibility_score: 84,
      setup_name: 'OR Breakdown Long',
      pdf_concepts: ['01/20', '11/20'],
      reason: 'Closed < OR low (24255) with EMA9<EMA21',
      data_source: 'archive_raw_json',
      historical: true,
      order_eligible: false,
    },
  ],
  rules_summary: {
    style: 'Long-option defined-risk (BUY CE / BUY PE) — 2:1 Reward:Risk',
    stop_loss_pct: 20,
    target_pct: 40,
    entry_window: '09:45–14:30 IST',
    eod_exit: '15:15 IST',
    pdf_filters: 'Opening Range breakout + EMA9/EMA21 + range expansion + 20% SL / 40% Target',
  },
  read_only: true,
  auto_execution: false,
  disclaimer: 'Manual review only — clicking Buy opens Sterling\'s order ticket for confirmation. Never places automatic orders.',
};

const MOCK_LIVE_FEED = {
  ...MOCK_ARCHIVE_FEED,
  source: 'live_kite',
  market_open: true,
  as_of: '2027-01-01T10:15:00+05:30',
  total_signals: 1,
  active_count: 1,
  closed_count: 0,
  wins: 0,
  losses: 0,
  net_points: 0,
  sessions: [{ date: '2027-01-01', count: 1, label: '2027-01-01' }],
  signals: [
    {
      ...MOCK_ARCHIVE_FEED.signals[2],
      id: 'kite-2027-01-01-1000-NIFTY2710525100CE',
      session_date: '2027-01-01',
      signal_time: '10:00 IST',
      symbol: 'NIFTY2710525100CE',
      display_contract: 'NIFTY 25100 CE',
      strike: 25100,
      expiry: '2027-01-05',
      entry_price: 150.0,
      current_price: 172.5,
      points_diff: 22.5,
      points_pct: 15.0,
      pnl_per_lot_inr: 1462.5,
      stop_loss: 120.0,
      target: 210.0,
      exit_price: null,
      exit_time: null,
      status: 'ACTIVE',
      data_source: 'live_kite',
      historical: false,
      order_eligible: true,
    },
  ],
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
      return Promise.resolve(MOCK_ARCHIVE_FEED);
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
});

afterEach(cleanup);

describe('NiftyRegimeBoard (clean triggered Nifty Signals)', () => {
  it('excludes WATCH rows, keeps cards uncluttered with expandable Details, and shows bracketed deltas', async () => {
    renderBoard();

    expect(await screen.findByText('NIFTY 24200 CE')).toBeTruthy();
    expect(screen.getByText('Nifty Signals')).toBeTruthy();
    expect(screen.getByText('HISTORY')).toBeTruthy();

    // Never shows confusing WATCH / BASELINE_REF placeholder rows
    expect(screen.queryByText('NIFTY 25100 PE')).toBeNull();
    expect(screen.queryByText('WATCH')).toBeNull();
    expect(screen.queryByRole('button', { name: '30 Dec 2026' })).toBeNull();

    // Only the 3 real triggered trades appear, grouped by date
    expect(screen.getByText('3 signals')).toBeTruthy();
    expect(screen.getByRole('button', { name: '27 Aug 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '25 Aug 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '24 Aug 2026' })).toBeTruthy();

    // Bracketed signed deltas directly next to current price
    expect(screen.getByText('₹231.20 (+40.90)')).toBeTruthy();
    expect(screen.getByText('₹133.98 (+38.28)')).toBeTruthy();
    expect(screen.getByText('₹61.20 (−15.30)')).toBeTruthy();

    // Details stay hidden until user taps Details (keeps table calm & clean)
    expect(screen.queryByText('Closed > OR high (24210) with EMA9>EMA21')).toBeNull();
    const detailBtns = screen.getAllByRole('button', { name: 'Details' });
    fireEvent.click(detailBtns[1]); // 24200 CE row
    expect(screen.getByText('Closed > OR high (24210) with EMA9>EMA21')).toBeTruthy();

    const buyButtons = screen.getAllByRole('button', { name: /Buy/i }) as HTMLButtonElement[];
    expect(buyButtons).toHaveLength(3);
    for (const btn of buyButtons) expect(btn.disabled).toBe(true);
  });

  it('navigates real calendar popover and arrows with zero extra API calls', async () => {
    renderBoard();
    await screen.findByText('NIFTY 24200 CE');

    const signalCalls = () =>
      mockGet.mock.calls.filter(([url]) => String(url).startsWith('/api/v1/nifty-regime/signals')).length;
    expect(signalCalls()).toBe(1);

    const calBtn = screen.getByRole('button', { name: 'Open calendar' });
    fireEvent.click(calBtn);
    const dialog = screen.getByRole('dialog', { name: 'Select signal date' });
    expect(within(dialog).getByText('August 2026')).toBeTruthy();

    fireEvent.click(within(dialog).getByRole('button', { name: /27 Aug 2026, 1 signal/i }));
    expect(calBtn.textContent).toContain('27 Aug 2026');
    expect(screen.getByText('NIFTY 24150 PE')).toBeTruthy();
    expect(screen.queryByText('NIFTY 24200 CE')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Previous date' }));
    expect(calBtn.textContent).toContain('25 Aug 2026');
    expect(screen.getByText('NIFTY 24200 CE')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    expect(calBtn.textContent).toContain('Pick date');
    expect(screen.getByText('NIFTY 24250 PE')).toBeTruthy();
    expect(signalCalls()).toBe(1);
  });

  it('shows Today shortcut/label and opens Sterling manual order ticket for eligible live ACTIVE row', async () => {
    mockGet.mockImplementation((url: string) => {
      if (url === '/api/v1/kite/status') {
        return Promise.resolve({ connected: true, account_id: 'acct-live-1', message: 'Connected' });
      }
      if (url.startsWith('/api/v1/nifty-regime/signals')) {
        return Promise.resolve(MOCK_LIVE_FEED);
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    renderBoard();
    expect(await screen.findByText('LIVE')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Today' })).toBeTruthy();
    expect(screen.getByText('Today · 1 Jan 2027')).toBeTruthy();
    expect(screen.getByText('₹172.50 (+22.50)')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Today' }));
    expect(screen.getByRole('button', { name: 'Open calendar' }).textContent).toContain('Today');

    const buyBtn = screen.getByRole('button', { name: 'Buy NIFTY 25100 CE' }) as HTMLButtonElement;
    expect(buyBtn.disabled).toBe(false);
    fireEvent.click(buyBtn);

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
