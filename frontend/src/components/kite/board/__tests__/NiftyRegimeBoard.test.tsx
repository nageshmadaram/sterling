import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const mockGet = vi.fn();
const mockPost = vi.fn();

vi.mock('../../../../utils/api', () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
  },
}));

import { NiftyRegimeBoard } from '../NiftyRegimeBoard';

const MOCK_GREEKS = {
  forward_delta: 0.02,
  forward_gamma: -0.0005,
  vega_per_vol_point: -4.2,
  theta_per_day: 6.5,
  rho_per_rate_point: 0.1,
  vanna_per_vol_point: 0.0012,
  volga_per_vol_point_sq: 0.004,
  charm_per_day: -0.0021,
};

const MOCK_SIGNAL = {
  schema: 'STERLING_SIGNAL/v1',
  signal_type: 'NIFTY_OPTIONS_REGIME',
  strategy_id: 'nifty_options_regime',
  read_only: true,
  live_execution: false,
  order_eligible: false,
  baseline_date: '2026-12-30',
  scenario_mode: 'BASELINE',
  audit_hash: 'abcdef0123456789abcdef0123456789',
  market: {
    symbol: 'NIFTY 50',
    spot: 24850,
    forward: 24910,
    basis_pts: 60,
    weekly_expiry: '2027-01-05',
    monthly_expiry: '2027-01-25',
    dte: 6,
    risk_free_rate: 0.065,
    vix: 14.8,
    atm_iv: 0.146,
    atm_iv_pct: 14.6,
    rv20: 0.118,
    rv20_pct: 11.8,
    vrp_pts: 2.8,
    iv_rank: 48,
    iv_percentile: 54,
    pcr_oi: 1.08,
    skew_25d_pts: 2.9,
    term_spread_pts: 1.35,
    term_structure_state: 'CONTANGO',
    gex_regime: 'POSITIVE',
    call_wall: 25200,
    put_wall: 24600,
    max_pain: 24900,
    lot_size: 65,
    lots: 1,
    bias: 'NEUTRAL',
  },
  regime: {
    code: 'HIGH_VOL_RANGE',
    recommended_playbook_id: 'PB2_HIGH_VOL_RANGE',
    confidence: 0.86,
    score_margin: 4.5,
    scores: {
      PB1_LOW_VOL_TREND: 1.0,
      PB2_HIGH_VOL_RANGE: 9.5,
      PB3_EVENT_VOL_EXPANSION: 0.5,
      PB4_STRESS_DEFENSIVE: 0.0,
    },
    rationale: ['Positive VRP at +2.80 pts favors defined-risk selling'],
    warnings: [],
    no_trade_reasons: [],
    stand_aside_advised: false,
  },
  active_playbook_id: 'PB2_HIGH_VOL_RANGE',
  active_playbook: {
    id: 'PB2_HIGH_VOL_RANGE',
    code: 'PB2',
    name: 'High-Vol Mean Reversion',
    regime_label: 'HIGH_VOL_RANGE',
    posture: 'DEFINED_RISK_CREDIT',
    structure_name: 'Defined-Risk Iron Condor',
    target_iv_profile: 'Moderate-to-high IV Rank',
    entry_criteria: ['VRP >= +2.0 pts'],
    target_greeks: 'Near-neutral delta, positive theta',
    kill_criteria: ['Exit at 2x credit'],
    adjustment_rules: 'Roll untested wing inward.',
    concept_ids: [2, 4, 5],
    legs: [
      {
        label: 'SELL 24500PE (Short)',
        action: 'SELL',
        side: 'PE',
        strike: 24500,
        ratio: 1,
        dte: 6,
        sigma: 0.164,
        sigma_pct: 16.4,
        price: 55.2,
        moneyness: 'OTM',
        greeks: MOCK_GREEKS,
        notional_premium_inr: -3588,
      },
    ],
    portfolio_greeks: MOCK_GREEKS,
    portfolio_greeks_position: { ...MOCK_GREEKS, forward_delta: 1.3, vega_per_vol_point: -273, theta_per_day: 422.5 },
    payoff: {
      basis: 'expiry_intrinsic',
      lot_size: 65,
      lots: 1,
      quantity: 65,
      net_debit_pts: -48.5,
      net_debit_inr: -3152.5,
      is_credit: true,
      max_profit_pts: 48.5,
      max_profit_inr: 3152.5,
      max_loss_pts: -151.5,
      max_loss_inr: -9847.5,
      reward_to_risk: 0.32,
      breakevens: [24451.5, 25348.5],
      curve: [
        { underlying: 24200, pnl_pts: -151.5, pnl_inr: -9847.5 },
        { underlying: 24910, pnl_pts: 48.5, pnl_inr: 3152.5 },
        { underlying: 25600, pnl_pts: -151.5, pnl_inr: -9847.5 },
      ],
    },
  },
  playbooks: [] as unknown[],
  pricing_summary: {
    model: 'Black-76',
    atm_strike: 24900,
    atm_straddle_pts: 371.4,
    parity_check: { residual_pts: 0.0, implied_forward: 24910, holds: true },
    chain_parity_passed: 11,
    chain_parity_checked: 11,
  },
  expected_move: {
    one_sigma_pts: 465.2,
    one_sigma_pct: 1.87,
    upper_1sigma: 25375.2,
    lower_1sigma: 24444.8,
    one_day_sigma_pts: 229.1,
    straddle_08_pts: 297.1,
  },
  legs: [] as unknown[],
  portfolio_greeks: MOCK_GREEKS,
  portfolio_greeks_position: { ...MOCK_GREEKS, forward_delta: 1.3, vega_per_vol_point: -273, theta_per_day: 422.5 },
  payoff: {
    basis: 'expiry_intrinsic',
    lot_size: 65,
    lots: 1,
    quantity: 65,
    net_debit_pts: -48.5,
    net_debit_inr: -3152.5,
    is_credit: true,
    max_profit_pts: 48.5,
    max_profit_inr: 3152.5,
    max_loss_pts: -151.5,
    max_loss_inr: -9847.5,
    reward_to_risk: 0.32,
    breakevens: [24451.5, 25348.5],
    curve: [
      { underlying: 24200, pnl_pts: -151.5, pnl_inr: -9847.5 },
      { underlying: 24910, pnl_pts: 48.5, pnl_inr: 3152.5 },
      { underlying: 25600, pnl_pts: -151.5, pnl_inr: -9847.5 },
    ],
  },
  risk_guardrails: {
    max_capital_risk_pct: 1.5,
    warnings: [],
    no_trade_reasons: [],
    stand_aside_advised: false,
    kill_criteria: ['Exit at 2x credit'],
    read_only_notice: 'Research signal only.',
  },
};
MOCK_SIGNAL.legs = MOCK_SIGNAL.active_playbook.legs;
MOCK_SIGNAL.playbooks = [MOCK_SIGNAL.active_playbook];

function renderBoard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <NiftyRegimeBoard />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mockGet.mockReset();
  mockPost.mockReset();
  mockGet.mockImplementation((url: string) => {
    if (url.startsWith('/api/v1/nifty-regime/signal')) return Promise.resolve(MOCK_SIGNAL);
    if (url.startsWith('/api/v1/nifty-regime/baseline')) {
      return Promise.resolve({
        baseline_date: '2026-12-30',
        baseline_label: '30 Dec 2026',
        data_provenance: { source: 'illustrative', note: '', lot_size_source: 'table' },
        market: MOCK_SIGNAL.market,
        chain: {
          expiry: '2027-01-05',
          dte: 6,
          atm_strike: 24900,
          atm_straddle_pts: 371.4,
          parity_checked: 1,
          parity_passed: 1,
          rows: [
            {
              strike: 24900,
              is_atm: true,
              iv_pct: 14.6,
              ce: { price: 190.7, bid: 190.35, ask: 191.05, oi: 5000000, delta: 0.52, gamma: 0.0008, vega: 12.7, theta: -15.4 },
              pe: { price: 180.7, bid: 180.35, ask: 181.05, oi: 5200000, delta: -0.48, gamma: 0.0008, vega: 12.7, theta: -15.4 },
              parity_residual_pts: 0.0,
              parity_holds: true,
            },
          ],
        },
      });
    }
    if (url.startsWith('/api/v1/nifty-regime/field-guide')) {
      return Promise.resolve({
        title: 'Field Guide',
        total_concepts: 20,
        returned_concepts: 1,
        categories: ['Volatility & Pricing', 'Greeks & Convexity', 'Positioning & Microstructure', 'Regime & Risk Discipline'],
        concepts: [
          {
            id: 13,
            slug: 'vanna-charm-flows',
            title: 'Vanna & Charm Dealer Flows',
            category: 'Positioning & Microstructure',
            formula: 'Vanna = ∂Δ/∂σ',
            summary: 'Dealer hedging flows from IV and time decay.',
            nifty_application: 'Post-event vol crush drift.',
            pitfall: 'Ignoring IV shift.',
            related_playbooks: ['PB2_HIGH_VOL_RANGE'],
            signal_field: 'portfolio_greeks.vanna_per_vol_point',
          },
        ],
      });
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  mockPost.mockResolvedValue({
    model: 'Black-76',
    forward: 24910,
    strike: 24900,
    side: 'CE',
    price: 190.7,
    sigma_pct: 14.6,
    implied_vol_pct: null,
    intrinsic_pv: 9.99,
    time_value: 180.71,
    moneyness: 'ATM',
    prob_itm_rn: 0.5,
    greeks: MOCK_GREEKS,
    parity_check: null,
  });
});

afterEach(cleanup);

describe('NiftyRegimeBoard', () => {
  it('renders read-only Signal desk, fixes minus-INR format, and toggles raw STERLING_SIGNAL JSON', async () => {
    renderBoard();
    expect(await screen.findByText('HIGH VOL RANGE')).toBeTruthy();
    expect(screen.getByText('Read-Only')).toBeTruthy();
    expect(screen.getByText('30 Dec 2026 Baseline')).toBeTruthy();
    expect(screen.getByText('−₹9,848')).toBeTruthy();
    expect(screen.queryByText('₹-9,848')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Show JSON' }));
    expect(screen.getByLabelText('STERLING_SIGNAL raw JSON').textContent).toContain('STERLING_SIGNAL/v1');
  });

  it('switches to Black-76 tab, loads baseline chain, and calculates price', async () => {
    renderBoard();
    await screen.findByText('HIGH VOL RANGE');

    fireEvent.click(screen.getByRole('tab', { name: 'Black-76' }));
    expect(await screen.findByText('30 Dec 2026 Baseline Chain')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Calculate Black-76' }));

    await waitFor(() => expect(mockPost).toHaveBeenCalledWith('/api/v1/nifty-regime/price', expect.any(Object)));
    expect(await screen.findByText('Price (ATM)')).toBeTruthy();
  });

  it('switches to Guide tab and filters concepts', async () => {
    renderBoard();
    await screen.findByText('HIGH VOL RANGE');

    fireEvent.click(screen.getByRole('tab', { name: 'Guide' }));
    expect(await screen.findByText(/13\. Vanna & Charm Dealer Flows/)).toBeTruthy();

    fireEvent.change(screen.getByLabelText('Search field guide'), { target: { value: 'vanna' } });
    await waitFor(() => expect(mockGet).toHaveBeenCalledWith('/api/v1/nifty-regime/field-guide?q=vanna', expect.any(Object)));
  });

  it('shows clear banner when previewing a different playbook than the market regime', async () => {
    mockGet.mockImplementationOnce(() => Promise.resolve({
      ...MOCK_SIGNAL,
      active_playbook_id: 'PB1_LOW_VOL_TREND',
      playbook_override_applied: true,
      active_playbook: {
        ...MOCK_SIGNAL.active_playbook,
        id: 'PB1_LOW_VOL_TREND',
        code: 'PB1',
        name: 'Low-Vol Directional Trend',
        structure_name: 'Bull Call Debit Spread',
      },
      playbooks: [MOCK_SIGNAL.active_playbook],
    }));
    renderBoard();
    expect(await screen.findByRole('button', { name: 'Use PB2' })).toBeTruthy();
    expect(screen.getByRole('status').textContent).toContain('Previewing PB1');
  });
});
