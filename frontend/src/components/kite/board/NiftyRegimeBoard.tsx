import { useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import './NiftyRegimeBoard.css';

type DeskTab = 'signal' | 'playbooks' | 'pricing' | 'guide';

type Greeks = {
  forward_delta: number;
  forward_gamma: number;
  vega_per_vol_point: number;
  theta_per_day: number;
  rho_per_rate_point: number;
  vanna_per_vol_point: number;
  volga_per_vol_point_sq: number;
  charm_per_day: number;
};

type LegView = {
  label: string;
  action: 'BUY' | 'SELL';
  side: 'CE' | 'PE';
  strike: number;
  ratio: number;
  dte: number;
  sigma: number;
  sigma_pct: number;
  price: number;
  moneyness: string;
  greeks: Greeks;
  notional_premium_inr: number;
};

type CurvePoint = { underlying: number; pnl_pts: number; pnl_inr: number };

type PayoffView = {
  basis: string;
  lot_size: number;
  lots: number;
  quantity: number;
  net_debit_pts: number;
  net_debit_inr: number;
  is_credit: boolean;
  max_profit_pts: number | null;
  max_profit_inr: number | null;
  max_loss_pts: number | null;
  max_loss_inr: number | null;
  reward_to_risk: number | null;
  breakevens: number[];
  curve: CurvePoint[];
};

type PlaybookView = {
  id: string;
  code: string;
  name: string;
  regime_label: string;
  posture: string;
  structure_name: string;
  target_iv_profile: string;
  entry_criteria: string[];
  target_greeks: string;
  kill_criteria: string[];
  adjustment_rules: string;
  concept_ids: number[];
  legs: LegView[];
  portfolio_greeks: Greeks;
  portfolio_greeks_position: Greeks;
  payoff: PayoffView;
};

type SignalPayload = {
  schema: string;
  signal_type: string;
  strategy_id: string;
  read_only: boolean;
  live_execution: boolean;
  order_eligible: boolean;
  baseline_date: string;
  scenario_mode: string;
  audit_hash: string;
  market: {
    symbol: string;
    spot: number;
    forward: number;
    basis_pts: number;
    weekly_expiry: string;
    monthly_expiry: string;
    dte: number;
    risk_free_rate: number;
    vix: number;
    atm_iv: number;
    atm_iv_pct: number;
    rv20: number;
    rv20_pct: number;
    rv30?: number;
    rv30_pct?: number;
    vrp_pts: number;
    vix_minus_rv20_pts?: number;
    iv_rank: number;
    iv_percentile: number;
    pcr_oi: number;
    pcr_volume?: number;
    pcr_all_expiry_oi?: number;
    skew_25d_pts: number;
    term_spread_pts: number;
    term_structure_state: string;
    gex_regime: string;
    gex_cr_est?: number;
    gamma_flip?: number;
    call_wall: number;
    call_wall_gex_cr?: number;
    call_wall_raw_oi?: number;
    put_wall: number;
    put_wall_gex_cr?: number;
    put_wall_raw_oi?: number;
    max_pain: number;
    max_pain_payout_cr?: number;
    oi_cluster_strike?: number;
    oi_cluster_lakhs?: number;
    lot_size: number;
    lots: number;
    bias: string;
  };
  regime: {
    code: string;
    recommended_playbook_id: string;
    confidence: number;
    score_margin: number;
    scores: Record<string, number>;
    rationale: string[];
    warnings: string[];
    no_trade_reasons: string[];
    stand_aside_advised: boolean;
  };
  active_playbook_id: string;
  playbook_override_applied?: boolean;
  active_playbook: PlaybookView;
  playbooks: PlaybookView[];
  term_structure?: Array<{ expiry: string; label: string; dte: number; atm_iv_pct: number; note: string }>;
  pricing_summary: {
    model: string;
    atm_strike: number;
    atm_straddle_pts: number;
    atm_straddle_ref_pts?: number;
    gamma_scalp_be?: {
      formula: string;
      breakeven_move_pts: number;
      breakeven_move_pct: number;
      gamma: number;
      theta_per_day: number;
      theta_per_lot_inr: number;
      lot_size: number;
    };
    parity_check: {
      residual_pts: number;
      implied_forward: number;
      holds: boolean;
    };
    chain_parity_passed: number;
    chain_parity_checked: number;
  };
  expected_move: {
    one_sigma_pts: number;
    one_sigma_pct: number;
    upper_1sigma: number;
    lower_1sigma: number;
    one_day_sigma_pts: number;
    straddle_08_pts: number | null;
  };
  legs: LegView[];
  portfolio_greeks: Greeks;
  portfolio_greeks_position: Greeks;
  payoff: PayoffView;
  risk_guardrails: {
    max_capital_risk_pct: number;
    warnings: string[];
    no_trade_reasons: string[];
    stand_aside_advised: boolean;
    kill_criteria: string[];
    read_only_notice: string;
  };
};

type ChainRow = {
  strike: number;
  is_atm: boolean;
  iv_pct: number;
  ce: { price: number; bid: number; ask: number; oi: number; delta: number; gamma: number; vega: number; theta: number };
  pe: { price: number; bid: number; ask: number; oi: number; delta: number; gamma: number; vega: number; theta: number };
  parity_residual_pts: number;
  parity_holds: boolean;
};

type BaselinePayload = {
  baseline_date: string;
  baseline_label: string;
  data_provenance: { source: string; note: string; lot_size_source: string; attribution?: string };
  market: SignalPayload['market'];
  term_structure?: Array<{ expiry: string; label: string; dte: number; atm_iv_pct: number; note: string }>;
  chain: {
    expiry: string;
    dte: number;
    atm_strike: number;
    atm_straddle_pts: number;
    parity_checked: number;
    parity_passed: number;
    rows: ChainRow[];
  };
};

type FieldGuideConcept = {
  id: number;
  slug: string;
  title: string;
  category: string;
  formula: string;
  summary: string;
  nifty_application: string;
  worked_example?: string;
  key_takeaway?: string;
  pitfall: string;
  related_playbooks: string[];
  signal_field: string;
};

type FieldGuidePayload = {
  title: string;
  attribution?: string;
  total_concepts: number;
  returned_concepts: number;
  categories: string[];
  concepts: FieldGuideConcept[];
};

type PriceResult = {
  model: string;
  forward: number;
  strike: number;
  side: 'CE' | 'PE';
  price: number;
  sigma_pct: number;
  implied_vol_pct: number | null;
  intrinsic_pv: number;
  time_value: number;
  moneyness: string;
  prob_itm_rn: number;
  greeks: Greeks;
  parity_check: {
    residual_pts: number;
    implied_forward: number;
    holds: boolean;
  } | null;
};

type ScenarioState = {
  forward: string;
  vix: string;
  atm_iv_pct: string;
  rv20_pct: string;
  iv_rank: string;
  pcr_oi: string;
  skew_25d_pts: string;
  term_spread_pts: string;
  dte: string;
  gex_regime: string;
  bias: string;
  lots: string;
};

const EMPTY_SCENARIO: ScenarioState = {
  forward: '',
  vix: '',
  atm_iv_pct: '',
  rv20_pct: '',
  iv_rank: '',
  pcr_oi: '',
  skew_25d_pts: '',
  term_spread_pts: '',
  dte: '',
  gex_regime: '',
  bias: '',
  lots: '',
};

const fmt = (n: number | null | undefined, digits = 2) => (n == null || !Number.isFinite(n) ? '—' : n.toFixed(digits));
const fmtInr = (n: number | null | undefined) => {
  if (n == null || !Number.isFinite(n)) return 'Unbounded';
  const sign = n < 0 ? '−' : '';
  return `${sign}₹${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
};

function compactLegLabel(leg: LegView): string {
  return `${leg.action} ${Math.round(leg.strike)}${leg.side}`;
}

function buildSignalQuery(s: ScenarioState, playbookId: string): string {
  const qs = new URLSearchParams();
  if (playbookId) qs.set('playbook_id', playbookId);
  if (s.forward.trim()) qs.set('forward', s.forward.trim());
  if (s.vix.trim()) qs.set('vix', s.vix.trim());
  if (s.atm_iv_pct.trim()) {
    const num = Number(s.atm_iv_pct);
    if (Number.isFinite(num) && num > 0) qs.set('atm_iv', String(num / 100));
  }
  if (s.rv20_pct.trim()) {
    const num = Number(s.rv20_pct);
    if (Number.isFinite(num) && num > 0) qs.set('rv20', String(num / 100));
  }
  if (s.iv_rank.trim()) qs.set('iv_rank', s.iv_rank.trim());
  if (s.pcr_oi.trim()) qs.set('pcr_oi', s.pcr_oi.trim());
  if (s.skew_25d_pts.trim()) qs.set('skew_25d_pts', s.skew_25d_pts.trim());
  if (s.term_spread_pts.trim()) qs.set('term_spread_pts', s.term_spread_pts.trim());
  if (s.dte.trim()) qs.set('dte', s.dte.trim());
  if (s.gex_regime) qs.set('gex_regime', s.gex_regime);
  if (s.bias) qs.set('bias', s.bias);
  if (s.lots.trim()) qs.set('lots', s.lots.trim());
  return qs.toString();
}

function PayoffSparkline({ curve, forward }: { curve: CurvePoint[]; forward: number }) {
  if (!curve.length) return null;
  const width = 320;
  const height = 88;
  const pad = 8;
  const xs = curve.map((c) => c.underlying);
  const ys = curve.map((c) => c.pnl_pts);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys, 0);
  const maxY = Math.max(...ys, 0);
  const spanX = Math.max(maxX - minX, 1);
  const spanY = Math.max(maxY - minY, 1);
  const sx = (x: number) => pad + ((x - minX) / spanX) * (width - pad * 2);
  const sy = (y: number) => height - pad - ((y - minY) / spanY) * (height - pad * 2);
  const zeroY = sy(0);
  const fwdX = sx(Math.min(maxX, Math.max(minX, forward)));
  const points = curve.map((c) => `${sx(c.underlying).toFixed(1)},${sy(c.pnl_pts).toFixed(1)}`).join(' ');
  return (
    <svg className="nr-payoff-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Payoff profile">
      <line x1={pad} y1={zeroY} x2={width - pad} y2={zeroY} stroke="currentColor" strokeOpacity="0.3" strokeDasharray="3 3" />
      <line x1={fwdX} y1={pad} x2={fwdX} y2={height - pad} stroke="var(--k-brand, #0369a1)" strokeOpacity="0.65" strokeDasharray="2 2" />
      <polyline fill="none" stroke="var(--k-green, #15803d)" strokeWidth="2.2" points={points} />
    </svg>
  );
}

/** Read-only Nifty 50 Options Regime Strategy desk. Never submits or arms orders. */
export function NiftyRegimeBoard() {
  const [tab, setTab] = useState<DeskTab>('signal');
  const [scenario, setScenario] = useState<ScenarioState>(EMPTY_SCENARIO);
  const [appliedQs, setAppliedQs] = useState('');
  const [selectedPlaybook, setSelectedPlaybook] = useState('');
  const [rawOpen, setRawOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  // Field guide filters
  const [guideCategory, setGuideCategory] = useState('All');
  const [guideSearch, setGuideSearch] = useState('');

  // Black-76 calculator inputs
  const [calcSide, setCalcSide] = useState<'CE' | 'PE'>('CE');
  const [calcForward, setCalcForward] = useState('25145');
  const [calcStrike, setCalcStrike] = useState('25100');
  const [calcDte, setCalcDte] = useState('6');
  const [calcSigmaPct, setCalcSigmaPct] = useState('11.8');
  const [calcMarketPrice, setCalcMarketPrice] = useState('');
  const [calcCounterpart, setCalcCounterpart] = useState('');
  const [calcRatePct, setCalcRatePct] = useState('6.11');

  const signalQuery = useQuery<SignalPayload>({
    queryKey: ['nifty-regime-signal', appliedQs],
    retry: false,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) =>
      api.get<SignalPayload>(`/api/v1/nifty-regime/signal${appliedQs ? `?${appliedQs}` : ''}`, { signal }),
  });

  const baselineQuery = useQuery<BaselinePayload>({
    queryKey: ['nifty-regime-baseline'],
    enabled: tab === 'pricing',
    retry: false,
    staleTime: 300_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => api.get<BaselinePayload>('/api/v1/nifty-regime/baseline', { signal }),
  });

  const guideQuery = useQuery<FieldGuidePayload>({
    queryKey: ['nifty-regime-guide', guideCategory, guideSearch],
    enabled: tab === 'guide',
    retry: false,
    staleTime: 300_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => {
      const qs = new URLSearchParams();
      if (guideCategory !== 'All') qs.set('category', guideCategory);
      if (guideSearch.trim()) qs.set('q', guideSearch.trim());
      return api.get<FieldGuidePayload>(`/api/v1/nifty-regime/field-guide${qs.toString() ? `?${qs}` : ''}`, { signal });
    },
  });

  const priceMutation = useMutation<PriceResult, Error>({
    mutationFn: () => {
      const payload: Record<string, unknown> = {
        forward: Number(calcForward),
        strike: Number(calcStrike),
        dte: Number(calcDte),
        side: calcSide,
        risk_free_rate: Number(calcRatePct) / 100,
      };
      if (calcMarketPrice.trim()) {
        payload.market_price = Number(calcMarketPrice);
      } else {
        payload.sigma = Number(calcSigmaPct) / 100;
      }
      if (calcCounterpart.trim()) {
        payload.counterpart_price = Number(calcCounterpart);
      }
      return api.post<PriceResult>('/api/v1/nifty-regime/price', payload);
    },
  });

  const sig = signalQuery.data;
  const rawJson = useMemo(() => (sig ? JSON.stringify(sig, null, 2) : ''), [sig]);

  const applyScenario = (nextScenario = scenario, nextPlaybook = selectedPlaybook) => {
    setAppliedQs(buildSignalQuery(nextScenario, nextPlaybook));
  };

  const resetScenario = () => {
    setScenario(EMPTY_SCENARIO);
    setSelectedPlaybook('');
    setAppliedQs('');
  };

  const copySignalJson = async () => {
    if (!rawJson) return;
    try {
      await navigator.clipboard.writeText(rawJson);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const regimeBadgeClass =
    sig?.regime.code === 'STRESS_DEFENSIVE'
      ? 'nr-badge nr-badge--stress'
      : sig?.regime.warnings.length
        ? 'nr-badge nr-badge--warn'
        : 'nr-badge nr-badge--active';

  return (
    <section className="nifty-regime-board" aria-label="Nifty 50 Options Regime Strategy desk">
      <header className="nr-header">
        <div className="nr-header-top">
          <span className="nr-title">Nifty 50 Options Regime</span>
          <button
            type="button"
            className="nr-btn"
            disabled={signalQuery.isFetching}
            onClick={() => void signalQuery.refetch()}
          >
            Refresh
          </button>
        </div>
        <div className="nr-title-row">
          <span className="nr-badge nr-badge--readonly">Read-Only</span>
          <span className="nr-badge">
            {sig?.scenario_mode === 'SCENARIO_OVERRIDE' ? 'Scenario' : '30 Dec 2026 Baseline'}
          </span>
        </div>
        <div className="nr-muted">
          Black-76 pricing · 4 playbooks · 20-concept guide · STERLING_SIGNAL/v1
        </div>
      </header>

      <div className="nr-subtabs" role="tablist" aria-label="Nifty Regime views">
        <button type="button" role="tab" className="nr-subtab" aria-selected={tab === 'signal'} onClick={() => setTab('signal')}>
          Signal
        </button>
        <button type="button" role="tab" className="nr-subtab" aria-selected={tab === 'playbooks'} onClick={() => setTab('playbooks')}>
          Playbooks
        </button>
        <button type="button" role="tab" className="nr-subtab" aria-selected={tab === 'pricing'} onClick={() => setTab('pricing')}>
          Black-76
        </button>
        <button type="button" role="tab" className="nr-subtab" aria-selected={tab === 'guide'} onClick={() => setTab('guide')}>
          Guide
        </button>
      </div>

      {tab === 'signal' && (
        <>
          {signalQuery.isLoading && <div className="nr-muted" role="status">Loading STERLING_SIGNAL payload…</div>}
          {signalQuery.isError && (
            <div className="nr-alert" role="alert">
              Unable to load Nifty Regime signal: {signalQuery.error instanceof Error ? signalQuery.error.message : 'Request failed'}
            </div>
          )}

          {sig && (() => {
            const isOverride = sig.active_playbook_id !== sig.regime.recommended_playbook_id || sig.playbook_override_applied === true;
            const recPb = sig.playbooks.find((p) => p.id === sig.regime.recommended_playbook_id);
            const recCode = recPb?.code ?? sig.regime.recommended_playbook_id.slice(0, 3);
            return (
            <>
              <div className="nr-card">
                <div className="nr-hero">
                  <div>
                    <div className="nr-muted">
                      Market Regime · {recCode} Recommended
                    </div>
                    <div className="nr-regime-code">{sig.regime.code.replaceAll('_', ' ')}</div>
                    <div className="nr-muted">
                      {isOverride
                        ? `Recommended: ${recPb?.name ?? recCode}`
                        : `${sig.active_playbook.name} — ${sig.active_playbook.structure_name}`}
                    </div>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4 }}>
                    <span className={regimeBadgeClass}>
                      {sig.regime.stand_aside_advised ? 'Stand Aside Advised' : `${Math.round(sig.regime.confidence * 100)}% conf`}
                    </span>
                    <span className="nr-muted">Lot {sig.market.lot_size} × {sig.market.lots}</span>
                  </div>
                </div>

                {isOverride && (
                  <div className="nr-override-banner" role="status">
                    <span>
                      <strong>Previewing {sig.active_playbook.code}</strong> ({sig.active_playbook.name}) — market regime favors <strong>{recCode}</strong>.
                    </span>
                    <button
                      type="button"
                      className="nr-btn nr-btn--primary"
                      onClick={() => {
                        setSelectedPlaybook('');
                        applyScenario(scenario, '');
                      }}
                    >
                      Use {recCode}
                    </button>
                  </div>
                )}

                <div className="nr-kpi-grid">
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Spot / Forward</span>
                    <span className="nr-kpi-value">{fmt(sig.market.spot, 0)} / {fmt(sig.market.forward, 0)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">VIX / ATM IV</span>
                    <span className="nr-kpi-value">{fmt(sig.market.vix)} / {fmt(sig.market.atm_iv_pct)}%</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">VRP (IV−RV20)</span>
                    <span className="nr-kpi-value">{sig.market.vrp_pts >= 0 ? '+' : ''}{fmt(sig.market.vrp_pts)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">IVR / Skew 25Δ</span>
                    <span className="nr-kpi-value">{fmt(sig.market.iv_rank, 0)}% / +{fmt(sig.market.skew_25d_pts)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">PCR / GEX</span>
                    <span className="nr-kpi-value">{fmt(sig.market.pcr_oi)} · {sig.market.gex_regime}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">1σ Expected Move</span>
                    <span className="nr-kpi-value">±{fmt(sig.expected_move.one_sigma_pts, 0)} ({fmt(sig.expected_move.one_sigma_pct)}%)</span>
                  </div>
                  {sig.market.gamma_flip != null && (
                    <div className="nr-kpi">
                      <span className="nr-kpi-label">Gamma Flip</span>
                      <span className="nr-kpi-value">~{fmt(sig.market.gamma_flip, 0)}</span>
                    </div>
                  )}
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Max Pain</span>
                    <span className="nr-kpi-value">
                      {fmt(sig.market.max_pain, 0)}{sig.market.max_pain_payout_cr != null ? ` (₹${fmt(sig.market.max_pain_payout_cr, 0)}Cr)` : ''}
                    </span>
                  </div>
                  {sig.pricing_summary.gamma_scalp_be && (
                    <div className="nr-kpi">
                      <span className="nr-kpi-label">Scalp BE (√2|Θ|/Γ)</span>
                      <span className="nr-kpi-value">
                        ±{fmt(sig.pricing_summary.gamma_scalp_be.breakeven_move_pts, 0)} ({fmt(sig.pricing_summary.gamma_scalp_be.breakeven_move_pct)}%)
                      </span>
                    </div>
                  )}
                </div>

                {(sig.market.rv30_pct != null || sig.market.oi_cluster_strike != null) && (
                  <div className="nr-muted">
                    {sig.market.rv30_pct != null ? `20D/30D RV: ${fmt(sig.market.rv20_pct)}% / ${fmt(sig.market.rv30_pct)}% · ` : ''}
                    {sig.market.pcr_all_expiry_oi != null ? `PCR Vol ${fmt(sig.market.pcr_volume)} · All-Exp ${fmt(sig.market.pcr_all_expiry_oi)} · ` : ''}
                    GEX Walls {fmt(sig.market.call_wall, 0)}CE / {fmt(sig.market.put_wall, 0)}PE
                    {sig.market.oi_cluster_strike != null ? ` · OI Cluster ${fmt(sig.market.oi_cluster_strike, 0)} (${fmt(sig.market.oi_cluster_lakhs, 1)}L)` : ''}
                  </div>
                )}

                <ul className="nr-list">
                  {sig.regime.rationale.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>

                {(sig.regime.warnings.length > 0 || sig.regime.no_trade_reasons.length > 0) && (
                  <div className="nr-pill-row">
                    {[...sig.regime.no_trade_reasons, ...sig.regime.warnings].map((w) => (
                      <span key={w} className="nr-badge nr-badge--warn">{w}</span>
                    ))}
                  </div>
                )}
              </div>

              <div className="nr-card">
                <div className="nr-hero">
                  <div>
                    <strong>{sig.active_playbook.structure_name}</strong>
                    {isOverride && <div className="nr-muted">Previewing {sig.active_playbook.code} · {sig.active_playbook.name}</div>}
                  </div>
                  <span className="nr-muted">
                    {sig.payoff.is_credit ? 'Net Credit' : 'Net Debit'} {fmt(Math.abs(sig.payoff.net_debit_pts))} pts ({fmtInr(Math.abs(sig.payoff.net_debit_inr))})
                  </span>
                </div>

                <div className="nr-table-wrap">
                  <table className="nr-table">
                    <thead>
                      <tr>
                        <th>Leg</th>
                        <th>DTE</th>
                        <th>IV%</th>
                        <th>Price</th>
                        <th>Δ</th>
                        <th>Θ</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sig.legs.map((leg) => (
                        <tr key={leg.label}>
                          <td className={leg.action === 'BUY' ? 'nr-buy' : 'nr-sell'} title={leg.label}>
                            {compactLegLabel(leg)}
                          </td>
                          <td>{fmt(leg.dte, 0)}</td>
                          <td>{fmt(leg.sigma_pct, 1)}</td>
                          <td>{fmt(leg.price)}</td>
                          <td>{fmt(leg.greeks.forward_delta, 2)}</td>
                          <td>{fmt(leg.greeks.theta_per_day, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <PayoffSparkline curve={sig.payoff.curve} forward={sig.market.forward} />

                <div className="nr-kpi-grid">
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Max Profit</span>
                    <span className="nr-kpi-value">{fmtInr(sig.payoff.max_profit_inr)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Max Loss</span>
                    <span className="nr-kpi-value">{fmtInr(sig.payoff.max_loss_inr)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Breakevens</span>
                    <span className="nr-kpi-value">
                      {sig.payoff.breakevens.length ? sig.payoff.breakevens.map((b) => fmt(b, 0)).join(' / ') : '—'}
                    </span>
                  </div>
                </div>

                <div className="nr-greeks-grid">
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Pos Δ (fwd)</span>
                    <span className="nr-kpi-value">{fmt(sig.portfolio_greeks_position.forward_delta, 2)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Pos ν (1pt)</span>
                    <span className="nr-kpi-value">{fmtInr(sig.portfolio_greeks_position.vega_per_vol_point)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Pos Θ / day</span>
                    <span className="nr-kpi-value">{fmtInr(sig.portfolio_greeks_position.theta_per_day)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Unit Γ</span>
                    <span className="nr-kpi-value">{fmt(sig.portfolio_greeks.forward_gamma, 5)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Vanna / pt</span>
                    <span className="nr-kpi-value">{fmt(sig.portfolio_greeks.vanna_per_vol_point, 4)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Charm / day</span>
                    <span className="nr-kpi-value">{fmt(sig.portfolio_greeks.charm_per_day, 4)}</span>
                  </div>
                </div>
              </div>

              <details className="nr-card nr-list-item">
                <summary><strong>Scenario Overrides</strong> <span className="nr-muted">(what-if, read-only)</span></summary>
                <div className="nr-form-grid" style={{ marginTop: 6 }}>
                  <label className="nr-field">Forward<input type="number" placeholder={String(sig.market.forward)} value={scenario.forward} onChange={(e) => setScenario((p) => ({ ...p, forward: e.target.value }))} /></label>
                  <label className="nr-field">VIX<input type="number" step="0.1" placeholder={String(sig.market.vix)} value={scenario.vix} onChange={(e) => setScenario((p) => ({ ...p, vix: e.target.value }))} /></label>
                  <label className="nr-field">ATM IV (%)<input type="number" step="0.1" placeholder={String(sig.market.atm_iv_pct)} value={scenario.atm_iv_pct} onChange={(e) => setScenario((p) => ({ ...p, atm_iv_pct: e.target.value }))} /></label>
                  <label className="nr-field">RV20 (%)<input type="number" step="0.1" placeholder={String(sig.market.rv20_pct)} value={scenario.rv20_pct} onChange={(e) => setScenario((p) => ({ ...p, rv20_pct: e.target.value }))} /></label>
                  <label className="nr-field">IV Rank<input type="number" min="0" max="100" placeholder={String(sig.market.iv_rank)} value={scenario.iv_rank} onChange={(e) => setScenario((p) => ({ ...p, iv_rank: e.target.value }))} /></label>
                  <label className="nr-field">PCR OI<input type="number" step="0.01" placeholder={String(sig.market.pcr_oi)} value={scenario.pcr_oi} onChange={(e) => setScenario((p) => ({ ...p, pcr_oi: e.target.value }))} /></label>
                  <label className="nr-field">25Δ Skew<input type="number" step="0.1" placeholder={String(sig.market.skew_25d_pts)} value={scenario.skew_25d_pts} onChange={(e) => setScenario((p) => ({ ...p, skew_25d_pts: e.target.value }))} /></label>
                  <label className="nr-field">Term Spread<input type="number" step="0.1" placeholder={String(sig.market.term_spread_pts)} value={scenario.term_spread_pts} onChange={(e) => setScenario((p) => ({ ...p, term_spread_pts: e.target.value }))} /></label>
                  <label className="nr-field">GEX
                    <select value={scenario.gex_regime} onChange={(e) => setScenario((p) => ({ ...p, gex_regime: e.target.value }))}>
                      <option value="">Baseline ({sig.market.gex_regime})</option>
                      <option value="POSITIVE">POSITIVE</option>
                      <option value="NEUTRAL">NEUTRAL</option>
                      <option value="NEGATIVE">NEGATIVE</option>
                    </select>
                  </label>
                  <label className="nr-field">Bias
                    <select value={scenario.bias} onChange={(e) => setScenario((p) => ({ ...p, bias: e.target.value }))}>
                      <option value="">Baseline ({sig.market.bias})</option>
                      <option value="BULLISH">BULLISH</option>
                      <option value="NEUTRAL">NEUTRAL</option>
                      <option value="BEARISH">BEARISH</option>
                    </select>
                  </label>
                  <label className="nr-field">DTE<input type="number" step="0.5" min="0.5" max="365" placeholder={String(sig.market.dte)} value={scenario.dte} onChange={(e) => setScenario((p) => ({ ...p, dte: e.target.value }))} /></label>
                  <label className="nr-field">Lots<input type="number" min="1" max="100" placeholder={String(sig.market.lots)} value={scenario.lots} onChange={(e) => setScenario((p) => ({ ...p, lots: e.target.value }))} /></label>
                </div>
                <div className="nr-actions" style={{ marginTop: 8 }}>
                  <button type="button" className="nr-btn nr-btn--primary" onClick={() => applyScenario()}>Apply Scenario</button>
                  <button type="button" className="nr-btn" onClick={resetScenario}>Reset Baseline</button>
                </div>
              </details>

              <div className="nr-card">
                <div className="nr-hero">
                  <div>
                    <strong>{sig.schema}</strong>
                    <div className="nr-muted">Audit: {sig.audit_hash.slice(0, 16)}… · Parity {sig.pricing_summary.chain_parity_passed}/{sig.pricing_summary.chain_parity_checked}</div>
                  </div>
                  <div className="nr-actions">
                    <button type="button" className="nr-btn" onClick={() => setRawOpen((v) => !v)}>
                      {rawOpen ? 'Hide JSON' : 'Show JSON'}
                    </button>
                    <button type="button" className="nr-btn nr-btn--primary" onClick={() => void copySignalJson()}>
                      {copied ? 'Copied' : 'Copy JSON'}
                    </button>
                  </div>
                </div>
                {rawOpen && <pre className="nr-json" aria-label="STERLING_SIGNAL raw JSON">{rawJson}</pre>}
                <div className="nr-muted">{sig.risk_guardrails.read_only_notice}</div>
              </div>
            </>
            );
          })()}
        </>
      )}

      {tab === 'playbooks' && sig && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {sig.playbooks.map((pb) => {
            const isRecommended = pb.id === sig.regime.recommended_playbook_id;
            const isSelected = pb.id === sig.active_playbook_id;
            const score = sig.regime.scores[pb.id] ?? 0;
            return (
              <div key={pb.id} className="nr-card">
                <div className="nr-hero">
                  <div>
                    <div className="nr-title-row">
                      <strong>{pb.code} · {pb.name}</strong>
                      {isRecommended && <span className="nr-badge nr-badge--active">Recommended</span>}
                      {isSelected && !isRecommended && <span className="nr-badge nr-badge--readonly">Previewing</span>}
                    </div>
                    <div className="nr-muted">{pb.structure_name} · Score {fmt(score)} · {pb.posture}</div>
                  </div>
                  <button
                    type="button"
                    className="nr-btn"
                    onClick={() => {
                      setSelectedPlaybook(pb.id);
                      applyScenario(scenario, pb.id);
                      setTab('signal');
                    }}
                  >
                    Preview
                  </button>
                </div>
                <div className="nr-muted">{pb.target_iv_profile}</div>
                <div className="nr-kpi-grid">
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">{pb.payoff.is_credit ? 'Credit' : 'Debit'}</span>
                    <span className="nr-kpi-value">{fmtInr(Math.abs(pb.payoff.net_debit_inr))}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Max Profit</span>
                    <span className="nr-kpi-value">{fmtInr(pb.payoff.max_profit_inr)}</span>
                  </div>
                  <div className="nr-kpi">
                    <span className="nr-kpi-label">Max Loss</span>
                    <span className="nr-kpi-value">{fmtInr(pb.payoff.max_loss_inr)}</span>
                  </div>
                </div>
                <div>
                  <strong style={{ fontSize: 10.5 }}>Entry criteria</strong>
                  <ul className="nr-list">
                    {pb.entry_criteria.map((c) => <li key={c}>{c}</li>)}
                  </ul>
                </div>
                <div>
                  <strong style={{ fontSize: 10.5 }}>Kill criteria</strong>
                  <ul className="nr-list">
                    {pb.kill_criteria.map((c) => <li key={c}>{c}</li>)}
                  </ul>
                </div>
                <div className="nr-muted"><strong>Adjustments:</strong> {pb.adjustment_rules}</div>
              </div>
            );
          })}
        </div>
      )}

      {tab === 'pricing' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="nr-card">
            <strong>Black-76 Pricer &amp; IV Solver</strong>
            <div className="nr-muted">Leave Market Price blank to price from IV, or enter Market Price to solve implied volatility.</div>
            <div className="nr-form-grid">
              <label className="nr-field">Side
                <select aria-label="Option side" value={calcSide} onChange={(e) => setCalcSide(e.target.value as 'CE' | 'PE')}>
                  <option value="CE">CE (Call)</option>
                  <option value="PE">PE (Put)</option>
                </select>
              </label>
              <label className="nr-field">Forward (F)<input type="number" value={calcForward} onChange={(e) => setCalcForward(e.target.value)} /></label>
              <label className="nr-field">Strike (K)<input type="number" value={calcStrike} onChange={(e) => setCalcStrike(e.target.value)} /></label>
              <label className="nr-field">DTE (days)<input type="number" step="0.5" value={calcDte} onChange={(e) => setCalcDte(e.target.value)} /></label>
              <label className="nr-field">IV (%)<input type="number" step="0.1" value={calcSigmaPct} onChange={(e) => setCalcSigmaPct(e.target.value)} /></label>
              <label className="nr-field">Rate (%)<input type="number" step="0.1" value={calcRatePct} onChange={(e) => setCalcRatePct(e.target.value)} /></label>
              <label className="nr-field">Market Price (opt)<input type="number" step="0.05" placeholder="Solve IV…" value={calcMarketPrice} onChange={(e) => setCalcMarketPrice(e.target.value)} /></label>
              <label className="nr-field">Opposite Price (opt)<input type="number" step="0.05" placeholder="Parity check" value={calcCounterpart} onChange={(e) => setCalcCounterpart(e.target.value)} /></label>
            </div>
            <div className="nr-actions">
              <button type="button" className="nr-btn nr-btn--primary" disabled={priceMutation.isPending} onClick={() => priceMutation.mutate()}>
                {priceMutation.isPending ? 'Calculating…' : 'Calculate Black-76'}
              </button>
            </div>
            {priceMutation.isError && <div className="nr-alert" role="alert">{priceMutation.error.message}</div>}
            {priceMutation.data && (
              <div className="nr-kpi-grid">
                <div className="nr-kpi"><span className="nr-kpi-label">Price ({priceMutation.data.moneyness})</span><span className="nr-kpi-value">{fmt(priceMutation.data.price)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">IV Used / Solved</span><span className="nr-kpi-value">{fmt(priceMutation.data.implied_vol_pct ?? priceMutation.data.sigma_pct)}%</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">P(ITM) RN</span><span className="nr-kpi-value">{fmt(priceMutation.data.prob_itm_rn * 100, 1)}%</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Delta (fwd)</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.forward_delta, 4)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Gamma (fwd)</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.forward_gamma, 6)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Vega / Θ day</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.vega_per_vol_point, 2)} / {fmt(priceMutation.data.greeks.theta_per_day, 2)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Vanna / pt</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.vanna_per_vol_point, 5)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Volga / pt²</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.volga_per_vol_point_sq, 4)}</span></div>
                <div className="nr-kpi"><span className="nr-kpi-label">Charm / day</span><span className="nr-kpi-value">{fmt(priceMutation.data.greeks.charm_per_day, 5)}</span></div>
                {priceMutation.data.parity_check && (
                  <div className="nr-kpi" style={{ gridColumn: '1 / -1' }}>
                    <span className="nr-kpi-label">Put-Call Parity</span>
                    <span className="nr-kpi-value">
                      {priceMutation.data.parity_check.holds ? 'HOLDS' : 'RESIDUAL WIDE'} · Residual {fmt(priceMutation.data.parity_check.residual_pts)} pts · F_imp {fmt(priceMutation.data.parity_check.implied_forward)}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="nr-card">
            <div className="nr-hero">
              <strong>30 Dec 2026 Baseline Chain</strong>
              {baselineQuery.data && (
                <span className="nr-muted">
                  Exp {baselineQuery.data.chain.expiry} · Parity {baselineQuery.data.chain.parity_passed}/{baselineQuery.data.chain.parity_checked}
                </span>
              )}
            </div>
            {baselineQuery.isLoading && <div className="nr-muted">Loading baseline chain…</div>}
            {baselineQuery.data && (
              <div className="nr-table-wrap">
                <table className="nr-table">
                  <thead>
                    <tr>
                      <th>CE Px</th>
                      <th>CE Δ</th>
                      <th>IV%</th>
                      <th>Strike</th>
                      <th>PE Δ</th>
                      <th>PE Px</th>
                    </tr>
                  </thead>
                  <tbody>
                    {baselineQuery.data.chain.rows.map((row) => (
                      <tr key={row.strike} className={row.is_atm ? 'nr-atm-row' : undefined}>
                        <td>{fmt(row.ce.price)}</td>
                        <td>{fmt(row.ce.delta, 2)}</td>
                        <td>{fmt(row.iv_pct, 1)}</td>
                        <td>{row.strike}</td>
                        <td>{fmt(row.pe.delta, 2)}</td>
                        <td>{fmt(row.pe.price)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {baselineQuery.data?.term_structure && baselineQuery.data.term_structure.length > 0 && (
            <div className="nr-card">
              <div className="nr-hero">
                <strong>Term Structure (25,100 ATM IV)</strong>
                <span className="nr-muted">Budget 2027 kink</span>
              </div>
              <div className="nr-table-wrap">
                <table className="nr-table">
                  <thead>
                    <tr>
                      <th>Expiry</th>
                      <th>DTE</th>
                      <th>ATM IV%</th>
                      <th>Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {baselineQuery.data.term_structure.map((pt) => (
                      <tr key={pt.expiry} className={pt.expiry === '2027-02-02' ? 'nr-atm-row' : undefined}>
                        <td>{pt.label}</td>
                        <td>{pt.dte}D</td>
                        <td>{fmt(pt.atm_iv_pct)}%</td>
                        <td style={{ textAlign: 'left', whiteSpace: 'normal' }}>{pt.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'guide' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div className="nr-card">
            <label className="nr-field">Search 20-concept field guide
              <input
                type="search"
                aria-label="Search field guide"
                placeholder="Search e.g. vanna, gamma flip, budget, max pain…"
                value={guideSearch}
                onChange={(e) => setGuideSearch(e.target.value)}
              />
            </label>
            <div className="nr-pill-row">
              {['All', ...(guideQuery.data?.categories ?? ['Volatility & Events', 'Dealer Gamma & Squeezes', 'Higher-Order Greeks & Decay', 'Positioning & Hedging'])].map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className="nr-pill"
                  aria-pressed={guideCategory === cat}
                  onClick={() => setGuideCategory(cat)}
                >
                  {cat}
                </button>
              ))}
            </div>
            {guideQuery.data && (
              <div className="nr-muted">Showing {guideQuery.data.returned_concepts} of {guideQuery.data.total_concepts} concepts</div>
            )}
            {guideQuery.data?.attribution && (
              <div className="nr-muted">{guideQuery.data.attribution}</div>
            )}
          </div>

          {guideQuery.isLoading && <div className="nr-muted">Loading field guide…</div>}
          {guideQuery.data?.concepts.map((c) => (
            <details key={c.id} className="nr-card nr-list-item">
              <summary>
                <strong>{c.id}. {c.title}</strong> <span className="nr-muted">· {c.category}</span>
              </summary>
              <div className="nr-formula">{c.formula}</div>
              <div>{c.summary}</div>
              <div><strong>30 Dec 2026:</strong> {c.nifty_application}</div>
              {c.worked_example && <div className="nr-muted"><strong>Worked example:</strong> {c.worked_example}</div>}
              {c.key_takeaway && <div><strong>Takeaway:</strong> {c.key_takeaway}</div>}
              <div className="nr-muted"><strong>Pitfall:</strong> {c.pitfall}</div>
              <div className="nr-muted">
                <strong>Signal field:</strong> <code>{c.signal_field}</code> · <strong>Playbooks:</strong> {c.related_playbooks.join(', ')}
              </div>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

export function NiftyRegimeSettingsPanel() {
  return (
    <PanelCard>
      <PanelSectionHeading
        title="Nifty 50 Options Regime Strategy"
        description="Read-only research desk: 30 Dec 2026 baseline, Black-76 pricing and Greeks, 4 playbooks, 20-concept field guide, and STERLING_SIGNAL/v1 JSON."
      />
      <NiftyRegimeBoard />
      <ConfigNote>
        Strictly read-only research surface. Never submits orders, modifies broker state, or changes live trading configuration.
      </ConfigNote>
    </PanelCard>
  );
}
