import { ExecutionAttributionDashboard } from './ExecutionAttributionDashboard';
import { BacktestPane } from '../kite/BacktestPane';
import { EmaTrendBacktestPanel } from './EmaTrendBacktestPanel';
import React, { useState, useMemo, useRef } from 'react';
import { Icons8Icon } from '../icons8/Icons8Icon';
import { Icons8Loader } from '../icons8/Icons8Loader';
import { Icons8Illustration } from '../icons8/Icons8Illustration';
import {
  useUnifiedStrategies,
  useUnifiedPresets,
  useRunUnifiedBacktest,
} from '../../hooks/useUnifiedBacktest';
import type {
  BacktestTrade,
  BacktestOpenPosition,
  UnifiedBacktestRequest,
  UnifiedBacktestResult,
} from '../../types/backtest';
import { k } from '../../styles/kiteUI';

function fmt(n: number | null | undefined, dp = 2): string {
  if (n == null || !Number.isFinite(n)) return 'N/A';
  return n.toLocaleString('en-IN', { maximumFractionDigits: dp, minimumFractionDigits: dp });
}

function fmtCurr(n: number): string {
  if (!isFinite(n)) return '₹0.00';
  const prefix = n >= 0 ? '+₹' : '-₹';
  return `${prefix}${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 2 })}`;
}

const AVAILABLE_INDICES = [
  { id: 'NIFTY 50', label: 'NIFTY 50' },
  { id: 'NIFTY BANK', label: 'BANKNIFTY' },
  { id: 'NIFTY FIN SERVICE', label: 'FINNIFTY' },
  { id: 'MIDCPNIFTY', label: 'MIDCPNIFTY' },
  { id: 'SENSEX', label: 'SENSEX' },
  { id: 'BANKEX', label: 'BANKEX' },
];

const CURATED_FNO_STOCKS = [
  { group: 'Very High Liquidity', stocks: ['HDFCBANK', 'ICICIBANK', 'SBIN', 'RELIANCE'] },
  { group: 'High Liquidity & Volatility', stocks: ['INFY', 'TCS', 'BAJFINANCE', 'BHARTIARTL', 'TATAMOTORS', 'AXISBANK', 'KOTAKBANK', 'ADANIENT'] },
  { group: 'Metals & Energy', stocks: ['JSWSTEEL', 'TATASTEEL', 'HINDALCO', 'ONGC', 'COALINDIA'] },
  { group: 'Auto & Consumer', stocks: ['MARUTI', 'TITAN', 'ITC', 'ASIANPAINT', 'NESTLEIND'] },
];

const BACKTESTABLE_STRATEGIES = new Set(['supertrend', 'ema_trend']);

/** How the numbers were produced: modelled option premium, exit model, fill rule, lot size. */
export function BacktestModelNotes({ result }: { result: UnifiedBacktestResult }) {
  const notes = result.model_notes ?? [];
  const modelled = result.pricing_model === 'modelled_premium';
  if (!notes.length && !modelled && result.lot_size == null) return null;
  return (
    <div role="note" aria-label="Backtest model notes" style={{
      marginBottom: 14, padding: '10px 12px', borderRadius: 6, fontSize: 12, lineHeight: 1.45,
      border: `1px solid ${modelled ? 'var(--k-amber)' : k.border}`,
      background: modelled ? 'color-mix(in srgb, var(--k-amber) 10%, transparent)' : 'var(--k-surface-2)',
    }}>
      {modelled && <div style={{ fontWeight: 700, marginBottom: 4 }}>Modelled premium: option P&amp;L is an estimate, not real option prices.</div>}
      {result.lot_size != null && (
        <div style={{ color: 'var(--k-ink-6)' }}>
          Lot size {result.lot_size}{result.lot_size_source ? ` (${result.lot_size_source.replace(/_/g, ' ')})` : ''}
        </div>
      )}
      {notes.length > 0 && (
        <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
          {notes.map((n) => <li key={n}>{n}</li>)}
        </ul>
      )}
    </div>
  );
}

export function BacktestOpenPositions({positions}: {positions:BacktestOpenPosition[]}) {
  if (!positions.length) return null;
  return <section aria-label="Open positions at replay end" className="sdl-type-footnote">
    <strong>Unresolved positions at the end of the data</strong>
    <p>These marks contribute to modelled equity. They are excluded from completed trades, win rates and Monte Carlo samples.</p>
    {positions.map(position=><p key={position.trade_id}>
      {position.symbol} · {position.direction} · {position.qty} units still open · {position.partial_exit_qty} units exited earlier · modelled contribution {fmtCurr(position.modelled_equity_pnl_inr)}
    </p>)}
  </section>;
}

/** Native strategy research is the default. The older generic surrogate remains
 * explicitly available for comparative experiments, never silently substituted. */
export function UnifiedBacktestPane({showEvidence=true}:{showEvidence?:boolean} = {}) {
  const [lane, setLane] = useState<'native' | 'proxy' | 'ema' | 'evidence'>('native');
  return <section aria-label="Strategy research" style={{display:'flex', flexDirection:'column', height:'100%', minHeight:0}}>
    <div role="group" aria-label="Research engine" style={{display:'flex', gap:8, flexWrap:'wrap', padding:8, flexShrink:0}}>
      <button type="button" className="sb-tool" aria-pressed={lane==='native'} onClick={()=>setLane('native')}>Native SuperTrend</button>
      <button type="button" className="sb-tool" aria-pressed={lane==='ema'} onClick={()=>setLane('ema')}>EMA Trend replay</button>
      <button type="button" className="sb-tool" aria-pressed={lane==='proxy'} onClick={()=>setLane('proxy')}>Generic SuperTrend proxy</button>
      {showEvidence&&<button type="button" className="sb-tool" aria-pressed={lane==='evidence'} onClick={()=>setLane('evidence')}>Execution evidence</button>}
    </div>
    <div style={{flex:1, minHeight:0, overflow:'auto'}}>
      {lane==='native' ? <BacktestPane/> : lane==='ema' ? <EmaTrendBacktestPanel onBack={()=>setLane('native')}/> : lane==='evidence'&&showEvidence ? <ExecutionAttributionDashboard/> : <GenericBacktestPane/>}
    </div>
  </section>;
}

function GenericBacktestPane() {
  const { data: allStrategies = [] } = useUnifiedStrategies();
  // Explicit generic proxy lane; native research has a separate dispatcher.
  const strategies = allStrategies.filter((s) => BACKTESTABLE_STRATEGIES.has(s.id));
  const { data: allPresets = [] } = useUnifiedPresets();
  const presets = allPresets.filter((p) => BACKTESTABLE_STRATEGIES.has(p.strategy));
  const runMutation = useRunUnifiedBacktest();

  // Strategy & Mode
  const [strategy, setStrategy] = useState('supertrend');
  const [dataSource, setDataSource] = useState<'kite' | 'truedata'>('kite');
  const [dynamicMode, setDynamicMode] = useState(true);

  // Instruments & Universe Scope
  const [instrumentScope, setInstrumentScope] = useState<'single' | 'indices' | 'fno_all' | 'fno_selected'>('single');
  const [singleSymbol, setSingleSymbol] = useState('NIFTY 50');
  const [scanIndices, setScanIndices] = useState<string[]>(['NIFTY 50', 'NIFTY BANK']);
  const [scanStocks, setScanStocks] = useState<string[]>(['RELIANCE', 'HDFCBANK', 'INFY', 'ICICIBANK', 'SBIN', 'TCS']);

  // Contracts & Derivatives
  const [contractType, setContractType] = useState<'futures' | 'options_atm' | 'options_itm' | 'options_otm' | 'spot'>('futures');
  const [expiryCycle, setExpiryCycle] = useState<'weekly' | 'monthly'>('weekly');

  // Execution & Timeframe
  const [timeframe, setTimeframe] = useState('5m');
  const [lookbackDays, setLookbackDays] = useState(30);
  const [startingCapital, setStartingCapital] = useState(100000);
  const [numLots, setNumLots] = useState(2);
  const [stopPoints, setStopPoints] = useState<number | undefined>(40);
  const [targetPoints, setTargetPoints] = useState<number | undefined>(80);
  const [trailPoints, setTrailPoints] = useState<number | undefined>(25);
  const [slippagePoints, setSlippagePoints] = useState(0.5);
  const [brokerage, setBrokerage] = useState(20.0);

  // View state
  const [activeTab, setActiveTab] = useState<'equity' | 'drawdown' | 'trades' | 'monte_carlo'>('equity');
  const [tradeFilter, setTradeFilter] = useState<'ALL' | 'WIN' | 'LOSS'>('ALL');
  const [result, setResult] = useState<UnifiedBacktestResult | null>(null);

  const toggleIndex = (idx: string) => {
    setScanIndices((prev) =>
      prev.includes(idx) ? (prev.length > 1 ? prev.filter((x) => x !== idx) : prev) : [...prev, idx]
    );
  };

  const toggleStock = (stk: string) => {
    setScanStocks((prev) =>
      prev.includes(stk) ? (prev.length > 1 ? prev.filter((x) => x !== stk) : prev) : [...prev, stk]
    );
  };

  const handleApplyPreset = (p: typeof presets[0]) => {
    setStrategy(p.strategy);
    setSingleSymbol(p.symbol);
    setInstrumentScope('single');
    setTimeframe(p.timeframe);
    setLookbackDays(p.lookback_days);
    setStartingCapital(p.starting_capital);
    setNumLots(p.num_lots);
    setStopPoints(p.stop_points);
    setTargetPoints(p.target_points);
    setTrailPoints(p.trail_points);
    setSlippagePoints(p.slippage_points);
  };

  const configurationError =
    !['1m', '3m', '5m', '15m', '30m', '1h'].includes(timeframe)
      ? 'Choose a supported intraday timeframe; positional replay is unavailable here.'
      :
    !Number.isInteger(numLots) || numLots < 1 || numLots > 100
      ? 'Use a whole number from 1 to 100 lots.'
      : !Number.isInteger(lookbackDays) || lookbackDays < 3 || lookbackDays > 365
        ? 'Use a whole-number lookback from 3 to 365 days.'
        : !Number.isFinite(startingCapital) || startingCapital < 1000
          ? 'Starting capital must be at least ₹1,000.'
          : !Number.isFinite(slippagePoints) || slippagePoints < 0 || slippagePoints > 20 ||
            !Number.isFinite(brokerage) || brokerage < 0
            ? 'Use valid nonnegative costs and slippage from 0 to 20 points.'
            : !dynamicMode && [stopPoints, targetPoints, trailPoints].some(
                (value) => value !== undefined && (!Number.isFinite(value) || value <= 0))
              ? 'Use positive stop, target and trail distances, or leave blank for defaults.'
              : '';

  // Mutation observers update asynchronously; claim the request before another
  // click can run through the same render. Settlement permits an explicit retry.
  const runInFlight=useRef(false);
  const handleRunBacktest = () => {
    if (runInFlight.current || runMutation.isPending || instrumentScope !== 'single' || configurationError) return;
    setResult(null);
    const activeSymbol = singleSymbol;

    const payload: UnifiedBacktestRequest = {
      strategy,
      symbol: activeSymbol,
      instrument_scope: instrumentScope,
      scan_indices: scanIndices,
      scan_stocks: scanStocks,
      scan_all_stocks: false,
      contract_type: contractType,
      expiry_cycle: expiryCycle,
      data_source: dataSource,
      dynamic_mode: dynamicMode,
      timeframe,
      lookback_days: lookbackDays,
      starting_capital: startingCapital,
      num_lots: numLots,
      stop_points: dynamicMode ? undefined : stopPoints,
      target_points: dynamicMode ? undefined : targetPoints,
      trail_points: dynamicMode ? undefined : trailPoints,
      slippage_points: slippagePoints,
      brokerage_per_order: brokerage,
      session_cutoff_hour: 15,
      session_cutoff_min: 15,
    };

    runInFlight.current=true;
    runMutation.mutate(payload, {
      onSettled: () => { runInFlight.current=false; },
      onSuccess: (res) => {
        if (!('format' in res)) setResult(res);
      },
    });
  };

  const filteredTrades = useMemo(() => {
    if (!result?.trades) return [];
    if (tradeFilter === 'WIN') return result.trades.filter((t) => t.net_pnl > 0);
    if (tradeFilter === 'LOSS') return result.trades.filter((t) => t.net_pnl <= 0);
    return result.trades;
  }, [result, tradeFilter]);

  const handleExportCSV = () => {
    if (!result?.trades || result.trades.length === 0) return;
    const headers = [
      'Trade ID',
      'Entry Time',
      'Exit Time',
      'Exit Time Basis',
      'Earliest Exit Time',
      'Latest Exit Time',
      'Symbol',
      'Direction',
      'Contract',
      'Entry Price',
      'Exit Price',
      'Qty',
      'Dynamic SL (pts)',
      'Dynamic TP (pts)',
      'R:R Achieved',
      'Gross PnL (INR)',
      'Friction (INR)',
      'Net PnL (INR)',
      'Return (%)',
      'MAE (pts)',
      'MFE (pts)',
      'Exit Reason',
    ];
    const rows = result.trades.map((t) => [
      t.trade_id,
      t.entry_time,
      t.exit_time,
      t.exit_time_kind ?? 'UNSPECIFIED',
      t.exit_time_lower_bound ?? '',
      t.exit_time_upper_bound ?? '',
      t.symbol || result.symbol,
      t.direction,
      contractType.toUpperCase(),
      t.entry_price,
      t.exit_price,
      t.qty,
      t.sl_points ?? '',
      t.tp_points ?? '',
      t.reward_to_risk ?? '',
      t.gross_pnl,
      t.friction_cost,
      t.net_pnl,
      t.return_pct,
      t.mae_points,
      t.mfe_points,
      t.exit_reason,
    ]);
    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map((e) => e.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `backtest_${result.strategy}_${contractType}_${result.timeframe}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  if (strategy === 'ema_trend') return <EmaTrendBacktestPanel onBack={() => setStrategy('supertrend')} />;

  return (
    <div className="st-backtest-page" style={{ display: 'flex', flexDirection: 'column', height: '100%', width: '100%', background: 'var(--k-surface-4)', overflow: 'hidden' }}>
      {/* ── Top Bar: Presets & Real Data Status ── */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 20px', background: 'var(--k-bg)', borderBottom: `1px solid ${k.border}`, flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--k-ink-4)', textTransform: 'uppercase', letterSpacing: 0.5, marginRight: 4 }}>
            Presets:
          </span>
          {presets.map((p) => (
            <button
              key={p.name}
              onClick={() => handleApplyPreset(p)}
              style={{
                fontSize: 11.5, fontWeight: 500, padding: '4px 10px', borderRadius: 'var(--sdl-radius-lg)',
                border: '1px solid var(--k-border-strong-3)', background: 'var(--k-surface-2)', color: 'var(--k-text)', cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
              onMouseEnter={(e) => { e.currentTarget.style.borderColor = 'var(--k-brand)'; e.currentTarget.style.color = 'var(--k-brand)'; }}
              onMouseLeave={(e) => { e.currentTarget.style.borderColor = 'var(--k-border-strong-3)'; e.currentTarget.style.color = 'var(--k-text)'; }}
            >
              {p.name}
            </button>
          ))}
        </div>
        <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11.5, fontWeight: 600, color: 'var(--k-text)', background: 'var(--k-surface-2)', padding: '4px 10px', borderRadius: 'var(--sdl-radius-sm)' }}>
          {runMutation.isPending ? 'FETCHING HISTORICAL DATA'
            : runMutation.isError ? 'HISTORICAL BACKTEST FAILED'
            : result?.data_source === 'UNVERIFIED_INPUT'
            ? 'UNVERIFIED INPUT — NOT MARKET PERFORMANCE'
            : result?.data_source?.includes('REPLAY_SIM')
            ? `SYNTHETIC DATA — NOT MARKET PERFORMANCE: ${result.data_source}`
            : result ? `REPORTED HISTORICAL SOURCE: ${result.data_source}`
            : 'DATA NOT YET VERIFIED'}
        </div>
      </div>

      {/* ── Main Content Area ── */}
      <div className="st-backtest-split" style={{ display: 'flex', flex: 1, minHeight: 0 }}>
        {/* ── Left Sidebar: Strategy & Parameters Config ── */}
        <div className="st-backtest-config" style={{ width: 360, background: 'var(--k-bg)', borderRight: `1px solid ${k.border}`, padding: '18px 20px', overflowY: 'auto', flexShrink: 0 }}>
          <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--k-ink-1)', marginBottom: 14, display: 'flex', alignItems: 'center', gap: 6 }}>
            ⚙️ Strategy & Universe Config
          </div>

          <p role="note" aria-label="Research scope">{strategies.find((item) => item.id === strategy)?.description
            || 'Research proxy only; this does not establish live-strategy parity or arm trading.'}</p>

          {/* Execution Mode: Dynamic vs Manual */}
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 6 }}>
              Execution & Risk Mode
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: 6 }}>
              <button
                type="button"
                aria-pressed={dynamicMode}
                onClick={() => setDynamicMode(true)}
                style={{
                  padding: '7px 8px',
                  borderRadius: 'var(--sdl-radius-sm)',
                  fontSize: 11.5,
                  fontWeight: 700,
                  border: dynamicMode ? '2px solid var(--k-brand)' : '1px solid var(--k-border-strong-3)',
                  background: dynamicMode ? 'rgba(240,100,40,0.08)' : 'var(--k-surface-2)',
                  color: dynamicMode ? 'var(--k-brand)' : 'var(--k-ink-4)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 4,
                }}
              >
                <span>⚡</span> Dynamic (Research)
              </button>
              <button
                type="button"
                aria-pressed={!dynamicMode}
                onClick={() => setDynamicMode(false)}
                style={{
                  padding: '7px 8px',
                  borderRadius: 'var(--sdl-radius-sm)',
                  fontSize: 11.5,
                  fontWeight: 700,
                  border: !dynamicMode ? '2px solid var(--k-ink-1)' : '1px solid var(--k-border-strong-3)',
                  background: !dynamicMode ? 'var(--k-hairline-3)' : 'var(--k-surface-2)',
                  color: !dynamicMode ? '#111' : 'var(--k-ink-4)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 4,
                }}
              >
                <span>⚙️</span> Manual Override
              </button>
            </div>
          </div>

          {/* Data Source Picker */}
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 6 }}>
              Historical Data Provider
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
              <button
                type="button"
                onClick={() => setDataSource('kite')}
                style={{
                  padding: '7px 8px',
                  borderRadius: 'var(--sdl-radius-sm)',
                  fontSize: 12,
                  fontWeight: 700,
                  border: dataSource === 'kite' ? '2px solid var(--k-brand)' : '1px solid var(--k-border-strong-3)',
                  background: dataSource === 'kite' ? 'rgba(240,100,40,0.08)' : 'var(--k-surface-2)',
                  color: dataSource === 'kite' ? 'var(--k-brand)' : 'var(--k-ink-4)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 5,
                }}
              >
                <span>🪁</span> Zerodha Kite
              </button>
              <button
                type="button"
                onClick={() => setDataSource('truedata')}
                style={{
                  padding: '7px 8px',
                  borderRadius: 'var(--sdl-radius-sm)',
                  fontSize: 12,
                  fontWeight: 700,
                  border: dataSource === 'truedata' ? '2px solid #1976d2' : '1px solid var(--k-border-strong-3)',
                  background: dataSource === 'truedata' ? 'rgba(25,118,210,0.08)' : 'var(--k-surface-2)',
                  color: dataSource === 'truedata' ? '#1976d2' : 'var(--k-ink-4)',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 5,
                }}
              >
                <span>📊</span> TrueData
              </button>
            </div>
          </div>

          {/* Strategy Picker */}
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 4 }}>
              Strategy
            </label>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              style={{ width: '100%', padding: '7px 9px', fontSize: 13, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)' }}
            >
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>{s.id === 'supertrend' ? 'SuperTrend (two-indicator proxy)' : s.name} ({s.category})</option>
              ))}
            </select>
          </div>

          {/* ── Instruments & Universe Scope Section ── */}
          <div style={{ borderTop: `1px solid ${k.border}`, paddingTop: 12, marginBottom: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--k-text)', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 5 }}>
              🏛️ Instruments & Universe Scope
            </div>

            {/* Scope Tabs */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 4, marginBottom: 10 }}>
              {[
                { id: 'single' as const, label: 'Single' },
                { id: 'indices' as const, label: 'Indices' },
                { id: 'fno_selected' as const, label: 'Selected F&O' },
                { id: 'fno_all' as const, label: 'All F&O' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  disabled={tab.id !== 'single'}
                  title={tab.id !== 'single' ? 'Portfolio replay is not supported by this endpoint' : 'Single instrument'}
                  onClick={() => setInstrumentScope(tab.id)}
                  style={{
                    padding: '5px 2px',
                    fontSize: 10.5,
                    fontWeight: 700,
                    borderRadius: 3,
                    border: instrumentScope === tab.id ? '1.5px solid var(--k-brand)' : '1px solid var(--k-border-strong-3)',
                    background: instrumentScope === tab.id ? 'rgba(240,100,40,0.1)' : 'var(--k-surface-2)',
                    color: instrumentScope === tab.id ? 'var(--k-brand)' : 'var(--k-ink-4)',
                    cursor: 'pointer',
                  }}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div style={{ fontSize: 11, marginBottom: 8 }}>Portfolio replay is unavailable; select one instrument with exact historical coverage.</div>
            {/* Single Symbol View */}
            {instrumentScope === 'single' && (
              <div style={{ marginBottom: 8 }}>
                <label style={{ display: 'block', fontSize: 10.5, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 3 }}>
                  Target Instrument
                </label>
                <select
                  value={singleSymbol}
                  onChange={(e) => setSingleSymbol(e.target.value)}
                  style={{ width: '100%', padding: '6px 8px', fontSize: 12.5, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)' }}
                >
                  {/* Lot sizes come from the instrument master (or the dated exchange table)
                      at run time; the result reports the one used. No literals here. */}
                  <option value="NIFTY 50">NIFTY 50</option>
                  <option value="NIFTY BANK">BANKNIFTY</option>
                  <option value="NIFTY FIN SERVICE">FINNIFTY</option>
                  <option value="SENSEX">SENSEX</option>
                  <option value="RELIANCE">RELIANCE</option>
                  <option value="HDFCBANK">HDFCBANK</option>
                  <option value="ICICIBANK">ICICIBANK</option>
                  <option value="SBIN">SBIN</option>
                  <option value="INFY">INFY</option>
                  <option value="TCS">TCS</option>
                  <option value="TATAMOTORS">TATAMOTORS</option>
                  <option value="BAJFINANCE">BAJFINANCE</option>
                </select>
              </div>
            )}

            {/* Indices Multi-Select */}
            {instrumentScope === 'indices' && (
              <div style={{ marginBottom: 8 }}>
                <label style={{ display: 'block', fontSize: 10.5, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 4 }}>
                  Scan Indices ({scanIndices.length} active)
                </label>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  {AVAILABLE_INDICES.map((idx) => {
                    const checked = scanIndices.includes(idx.id);
                    return (
                      <label
                        key={idx.id}
                        style={{
                          display: 'flex', alignItems: 'center', gap: 6, padding: '5px 7px', borderRadius: 'var(--sdl-radius-sm)',
                          border: `1px solid ${checked ? 'var(--k-brand)' : 'var(--k-border)'}`,
                          background: checked ? 'rgba(240,100,40,0.06)' : 'var(--k-surface-2)',
                          fontSize: 11, fontWeight: checked ? 700 : 500, color: checked ? 'var(--k-brand)' : 'var(--k-ink-3)',
                          cursor: 'pointer',
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleIndex(idx.id)}
                          style={{ accentColor: 'var(--k-brand)', margin: 0 }}
                        />
                        {idx.label}
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Selected F&O Stocks */}
            {instrumentScope === 'fno_selected' && (
              <div style={{ marginBottom: 8 }}>
                <label style={{ display: 'block', fontSize: 10.5, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 4 }}>
                  Selected F&O Stocks ({scanStocks.length} selected)
                </label>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 160, overflowY: 'auto', paddingRight: 4 }}>
                  {CURATED_FNO_STOCKS.map((group) => (
                    <div key={group.group}>
                      <div style={{ fontSize: 9.5, fontWeight: 700, color: 'var(--k-dim-2)', textTransform: 'uppercase', marginBottom: 3 }}>
                        {group.group}
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4 }}>
                        {group.stocks.map((stk) => {
                          const checked = scanStocks.includes(stk);
                          return (
                            <label
                              key={stk}
                              style={{
                                display: 'flex', alignItems: 'center', gap: 5, padding: '4px 6px', borderRadius: 3,
                                border: `1px solid ${checked ? 'var(--k-brand)' : '#e5e5e5'}`,
                                background: checked ? 'rgba(240,100,40,0.06)' : 'var(--k-bg)',
                                fontSize: 10.5, fontWeight: checked ? 700 : 500, color: checked ? 'var(--k-brand)' : 'var(--k-ink-3)',
                                cursor: 'pointer',
                              }}
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleStock(stk)}
                                style={{ accentColor: 'var(--k-brand)', margin: 0 }}
                              />
                              {stk}
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* All F&O Universe */}
            {instrumentScope === 'fno_all' && (
              <div style={{ background: 'rgba(25,118,210,0.06)', border: '1px solid rgba(25,118,210,0.2)', borderRadius: 'var(--sdl-radius-sm)', padding: '8px 10px', fontSize: 11, color: 'var(--k-ink-1)', lineHeight: 1.4 }}>
                <div style={{ fontWeight: 700, color: '#1976d2', marginBottom: 2 }}>🌐 Full NSE F&O Universe (~180+ Stocks)</div>
                Scans every eligible liquid F&O stock, with lot sizes and margin scaling.
              </div>
            )}
          </div>

          {/* ── Contracts & Product Specification Section ── */}
          <div style={{ borderTop: `1px solid ${k.border}`, paddingTop: 12, marginBottom: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--k-text)', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 5 }}>
              📜 Contracts & Expiry Specs
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 8 }}>
              <div>
                <label style={{ display: 'block', fontSize: 10.5, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 3 }}>
                  Contract Type
                </label>
                <select
                  value={contractType}
                  onChange={(e) => setContractType(e.target.value as any)}
                  style={{ width: '100%', padding: '6px 8px', fontSize: 11.5, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)' }}
                >
                  <option value="futures">📈 Futures (Delta 1.0)</option>
                  <option value="options_atm">⚡ Options ATM (Δ 0.50)</option>
                  <option value="options_itm">🎯 Options ITM (Δ 0.70)</option>
                  <option value="options_otm">🏹 Options OTM (Δ 0.30)</option>
                  <option value="spot">📊 Spot Index</option>
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: 10.5, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 3 }}>
                  Expiry Cycle
                </label>
                <select
                  value={expiryCycle}
                  onChange={(e) => setExpiryCycle(e.target.value as any)}
                  style={{ width: '100%', padding: '6px 8px', fontSize: 11.5, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)' }}
                >
                  <option value="weekly">Weekly Cycle</option>
                  <option value="monthly">Monthly Cycle</option>
                </select>
              </div>
            </div>

            <div style={{ fontSize: 10.5, color: 'var(--k-ink-6)', lineHeight: 1.35 }}>
              {contractType.startsWith('options')
                ? 'Option premium follows delta and theta for each bar held.'
                : 'Futures P&L follows full point movement with exchange lot sizes.'}
            </div>
          </div>

          {/* Timeframe & Lookback */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 14 }}>
            <div>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 4 }}>
                Timeframe
              </label>
              <select
                value={timeframe}
                onChange={(e) => setTimeframe(e.target.value)}
                style={{ width: '100%', padding: '7px 9px', fontSize: 12.5, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)' }}
              >
                <option value="5m">5 Minute (Scalp)</option>
                <option value="15m">15 Minute (Intraday)</option>
                <option value="3m">3 Minute</option>
                <option value="1m">1 Minute</option>
                <option value="30m">30 Minute</option>
                <option value="1h">1 Hour (Trend)</option>
                <option value="day" disabled>1 Day (Positional replay unavailable)</option>
              </select>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 4 }}>
                Lookback (Days)
              </label>
              <input
                type="number"
                min={3}
                max={365}
                value={lookbackDays}
                onChange={(e) => setLookbackDays(Number(e.target.value))}
                style={{ width: '100%', padding: '7px 9px', fontSize: 13, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)', boxSizing: 'border-box' }}
              />
            </div>
          </div>

          {/* Capital & Lots */}
          <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: 10, marginBottom: 14 }}>
            <div>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 4 }}>
                Starting Capital (₹)
              </label>
              <input
                type="number"
                step={10000}
                value={startingCapital}
                onChange={(e) => setStartingCapital(Number(e.target.value))}
                style={{ width: '100%', padding: '7px 9px', fontSize: 13, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)', boxSizing: 'border-box' }}
              />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: 11, fontWeight: 700, color: 'var(--k-ink-5)', textTransform: 'uppercase', marginBottom: 4 }}>
                Lots
              </label>
              <input
                type="number"
                aria-label="Lots"
                min={1}
                max={100}
                value={numLots}
                onChange={(e) => setNumLots(Number(e.target.value))}
                style={{ width: '100%', padding: '7px 9px', fontSize: 13, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, background: 'var(--k-bg)', boxSizing: 'border-box' }}
              />
            </div>
          </div>

          {/* Stop, Target & Trailing */}
          <div style={{ borderTop: `1px solid ${k.border}`, paddingTop: 12, marginBottom: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--k-text)', marginBottom: 8 }}>
              🛡️ Risk & Exit Boundaries
            </div>

            {dynamicMode ? (
              <div style={{ background: 'rgba(240,100,40,0.06)', border: '1px solid rgba(240,100,40,0.2)', borderRadius: 'var(--sdl-radius-sm)', padding: '8px 10px', fontSize: 11, color: 'var(--k-text)', lineHeight: 1.45 }}>
                <div style={{ fontWeight: 700, color: 'var(--k-brand)', marginBottom: 3 }}>⚡ Modelled Risk Settings</div>
                <div>• <strong>Stop Loss (SL)</strong>: Sized from completed signal bars using ATR and swing pivots.</div>
                <div>• <strong>Profit Target (TP)</strong>: Auto-expanded to 1:2.2+ R:R.</div>
                <div>• <strong>Trailing SL (TSL)</strong>: Moves on later bars using the replay rules; no live trading is armed.</div>
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
                <div>
                  <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 2 }}>Stop (SL)</label>
                  <input
                    type="number"
                    aria-label="Stop distance"
                    value={stopPoints ?? ''}
                    placeholder="Points"
                    onChange={(e) => setStopPoints(e.target.value ? Number(e.target.value) : undefined)}
                    style={{ width: '100%', padding: '6px 6px', fontSize: 12, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 2 }}>Target (TP)</label>
                  <input
                    type="number"
                    value={targetPoints ?? ''}
                    placeholder="Points"
                    onChange={(e) => setTargetPoints(e.target.value ? Number(e.target.value) : undefined)}
                    style={{ width: '100%', padding: '6px 6px', fontSize: 12, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 2 }}>Trail (TSL)</label>
                  <input
                    type="number"
                    value={trailPoints ?? ''}
                    placeholder="Points"
                    onChange={(e) => setTrailPoints(e.target.value ? Number(e.target.value) : undefined)}
                    style={{ width: '100%', padding: '6px 6px', fontSize: 12, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, boxSizing: 'border-box' }}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Friction & Costs */}
          <div style={{ borderTop: `1px solid ${k.border}`, paddingTop: 12, marginBottom: 18 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--k-text)', marginBottom: 10 }}>
              💸 Indian F&O Friction Engine
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 8 }}>
              <div>
                <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 2 }}>Slippage (pts)</label>
                <input
                  type="number"
                  step={0.1}
                  value={slippagePoints}
                  onChange={(e) => setSlippagePoints(Number(e.target.value))}
                  style={{ width: '100%', padding: '6px 8px', fontSize: 12, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, boxSizing: 'border-box' }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: 'var(--k-ink-6)', marginBottom: 2 }}>Brokerage (₹/ord)</label>
                <input
                  type="number"
                  value={brokerage}
                  onChange={(e) => setBrokerage(Number(e.target.value))}
                  style={{ width: '100%', padding: '6px 8px', fontSize: 12, borderRadius: 'var(--sdl-radius-sm)', border: `1px solid ${k.border}`, boxSizing: 'border-box' }}
                />
              </div>
            </div>
            <div style={{ fontSize: 11, color: 'var(--k-ink-6)', lineHeight: 1.4 }}>
              Charges use the shared statutory schedule by trade date: STT 0.15% of option premium / 0.05% of futures notional (from Apr 2026), NSE/BSE exchange charges, stamp, SEBI fee and 18% GST.
            </div>
          </div>

          {/* Run Button */}
          {configurationError && <div role="alert" style={{ marginBottom: 8, fontSize: 12 }}>{configurationError}</div>}
          <button
            onClick={handleRunBacktest}
            disabled={runMutation.isPending || !!configurationError || instrumentScope !== 'single'}
            style={{
              width: '100%', padding: '12px', background: runMutation.isPending ? 'var(--k-faint-5)' : 'var(--k-brand)',
              color: 'var(--k-bg)', border: 'none', borderRadius: 'var(--sdl-radius-sm)', fontSize: 14, fontWeight: 700,
              cursor: runMutation.isPending ? 'not-allowed' : 'pointer', transition: 'background 0.15s ease',
            }}
          >
            {runMutation.isPending ? 'Fetching and validating history…' : '⚡ Run Backtest'}
          </button>

        </div>

        {/* ── Right Main Surface: Metrics, Charts, Trades, Monte Carlo ── */}
        <div className="st-backtest-results" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflowY: 'auto', padding: 20 }}>
          {runMutation.isError && !runMutation.isPending && (
            <div role="alert" style={{ padding: 16, color: 'var(--k-text)' }}>
              Backtest failed. No performance result was produced. {runMutation.error instanceof Error ? runMutation.error.message : 'Check provider availability and instrument coverage.'}
            </div>
          )}
          {!result && !runMutation.isPending && !runMutation.isError && (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--k-ink-6)' }}>
              <Icons8Illustration motif="market-analysis" width={140} height={140} animated />
              <div style={{ fontSize: 16, fontWeight: 700, color: 'var(--k-text)', marginTop: 12, marginBottom: 4 }}>
                Ready to Request Historical Data
              </div>
              <div style={{ fontSize: 13, maxWidth: 460, textAlign: 'center', lineHeight: 1.5 }}>
                Select your <strong>Instruments</strong> (Indices / F&O Stocks), <strong>Contracts</strong> (Futures / Options ATM), and Strategy on the left, then click <strong>Run Backtest</strong>. Results include ATR-based risk and trading costs.
              </div>
            </div>
          )}

          {runMutation.isPending && (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--k-ink-6)' }}>
              <Icons8Loader workspace="kite" random={true} size="large" text="Fetching historical candles and running the backtest…" />
              <div style={{ fontSize: 12, marginTop: 8, color: 'var(--k-dim)' }}>Calculating dynamic ATR risk boundaries, options delta scaling, fee ledgers, and MAE/MFE diagnostics</div>
            </div>
          )}

          {result && !runMutation.isPending && (
            <>
              <BacktestModelNotes result={result} />
              <BacktestOpenPositions positions={result.open_positions ?? []} />
              {/* ── KPI Metric Scorecard ── */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 12, marginBottom: 18 }}>
                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Net P&L</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: result.metrics.net_pnl_inr >= 0 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)', marginTop: 2 }}>
                    {fmtCurr(result.metrics.net_pnl_inr)}
                  </div>
                  <div style={{ fontSize: 11, color: result.metrics.total_return_pct >= 0 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)', fontWeight: 600 }}>
                    {result.metrics.total_return_pct >= 0 ? '+' : ''}{result.metrics.total_return_pct}%
                  </div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Sharpe Ratio</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: (result.metrics.sharpe_ratio ?? -Infinity) >= 1.5 ? 'var(--k-green-deep)' : 'var(--k-ink-1)', marginTop: 2 }}>
                    {fmt(result.metrics.sharpe_ratio)}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>Sortino: {fmt(result.metrics.sortino_ratio)}</div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Win Rate</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: result.metrics.win_rate_pct >= 50 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)', marginTop: 2 }}>
                    {result.metrics.win_rate_pct}%
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>{result.metrics.winning_trades}W / {result.metrics.losing_trades}L / {result.metrics.breakeven_trades ?? 0} BE</div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Profit Factor</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: (result.metrics.profit_factor ?? -Infinity) >= 1.5 ? 'var(--k-green-deep)' : 'var(--k-ink-1)', marginTop: 2 }}>
                    {fmt(result.metrics.profit_factor)}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>Payoff: {result.metrics.payoff_ratio == null ? 'N/A' : `${fmt(result.metrics.payoff_ratio)}x`}</div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Max Drawdown</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: result.metrics.max_drawdown_pct <= 5 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)', marginTop: 2 }}>
                    -{result.metrics.max_drawdown_pct}%
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>{fmtCurr(-result.metrics.max_drawdown_inr)}</div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Total Trades</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: 'var(--k-ink-1)', marginTop: 2 }}>
                    {result.metrics.total_trades}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>Exp: {fmtCurr(result.metrics.expectancy_inr)}</div>
                </div>

                <div style={{ background: 'var(--k-bg)', padding: '12px 14px', borderRadius: 6, border: `1px solid ${k.border}` }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--k-ink-6)', textTransform: 'uppercase' }}>Friction / STT</div>
                  <div style={{ fontSize: 18, fontWeight: 800, color: 'var(--k-ink-6)', marginTop: 2 }}>
                    ₹{fmt(result.metrics.total_friction_inr, 0)}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--k-ink-6)' }}>Drag: {result.metrics.friction_drag_pct}%</div>
                </div>
              </div>

              {/* ── Visualization Navigation Tabs ── */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderBottom: `1px solid ${k.border}`, background: 'var(--k-bg)', borderRadius: '6px 6px 0 0', padding: '0 12px' }}>
                <div style={{ display: 'flex', gap: 6 }}>
                  {[
                    { id: 'equity' as const, label: 'Equity Curve', icon: 'line-chart' },
                    { id: 'drawdown' as const, label: 'Underwater Drawdown', icon: 'shield' },
                    { id: 'trades' as const, label: `Trade Ledger (${result.trades.length})`, icon: 'changelog' },
                    { id: 'monte_carlo' as const, label: 'Monte Carlo stress', icon: 'shuffle' },
                  ].map((t) => {
                    const active = activeTab === t.id;
                    return (
                      <button
                        key={t.id}
                        onClick={() => setActiveTab(t.id)}
                        style={{
                          padding: '12px 16px', border: 'none', background: 'transparent', cursor: 'pointer',
                          fontSize: 13, fontWeight: active ? 700 : 500,
                          color: active ? 'var(--k-brand)' : 'var(--k-ink-4)',
                          borderBottom: active ? '2px solid var(--k-brand)' : '2px solid transparent',
                          marginBottom: -1,
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 6,
                        }}
                      >
                        <Icons8Icon name={t.icon} size={14} />
                        <span>{t.label}</span>
                      </button>
                    );
                  })}
                </div>

                {activeTab === 'trades' && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ display: 'flex', gap: 4, background: 'var(--k-hairline-3)', padding: 2, borderRadius: 'var(--sdl-radius-sm)' }}>
                      {(['ALL', 'WIN', 'LOSS'] as const).map((mode) => (
                        <button
                          key={mode}
                          onClick={() => setTradeFilter(mode)}
                          style={{
                            border: 'none', padding: '3px 8px', fontSize: 11, fontWeight: 700, borderRadius: 3,
                            background: tradeFilter === mode ? 'var(--k-bg)' : 'transparent',
                            color: tradeFilter === mode ? 'var(--k-ink-1)' : 'var(--k-ink-5)', cursor: 'pointer',
                          }}
                        >
                          {mode}
                        </button>
                      ))}
                    </div>
                    <button
                      onClick={handleExportCSV}
                      style={{
                        padding: '5px 12px', background: 'var(--k-surface-4)', border: `1px solid ${k.border}`,
                        borderRadius: 'var(--sdl-radius-sm)', fontSize: 12, fontWeight: 600, color: 'var(--k-ink-1)', cursor: 'pointer',
                      }}
                    >
                      📥 Export CSV
                    </button>
                  </div>
                )}
              </div>

              {/* ── Tab Views ── */}
              <div style={{ background: 'var(--k-bg)', border: `1px solid ${k.border}`, borderTop: 'none', borderRadius: '0 0 6px 6px', padding: 20, flex: 1, minHeight: 380, overflowY: 'auto' }}>
                {activeTab === 'equity' && (
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                      <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--k-text)' }}>
                        Portfolio Capital Growth vs. High-Water Mark (INR) • {contractType.toUpperCase()}
                      </span>
                      <span style={{ fontSize: 12, color: 'var(--k-ink-6)' }}>
                        Evaluated {result.candles_evaluated} real candles ({result.start_date.substring(0, 10)} → {result.end_date.substring(0, 10)})
                      </span>
                    </div>

                    {/* SVG Equity Chart */}
                    <div style={{ width: '100%', height: 320, background: 'var(--k-surface-2)', borderRadius: 'var(--sdl-radius-sm)', border: '1px solid var(--k-hairline-3)', padding: 10, position: 'relative' }}>
                      <svg width="100%" height="100%" viewBox="0 0 800 280" preserveAspectRatio="none">
                        {(() => {
                          const pts = result.equity_curve;
                          if (pts.length < 2) return null;
                          const values = pts.map((p) => p.equity);
                          const min = Math.min(...values) * 0.98;
                          const max = Math.max(...values, result.starting_capital) * 1.02;
                          const span = max - min || 1;

                          const coords = pts.map((p, i) => {
                            const x = (i / (pts.length - 1)) * 780 + 10;
                            const y = 260 - ((p.equity - min) / span) * 240;
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          });

                          const hwmCoords = pts.map((p, i) => {
                            const x = (i / (pts.length - 1)) * 780 + 10;
                            const y = 260 - ((p.high_water_mark - min) / span) * 240;
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          });

                          const polyline = coords.join(' ');
                          const area = `10,260 ${polyline} 790,260`;
                          const isUp = values[values.length - 1] >= values[0];

                          return (
                            <>
                              {/* Baseline Capital Line */}
                              <line
                                x1="10"
                                y1={260 - ((result.starting_capital - min) / span) * 240}
                                x2="790"
                                y2={260 - ((result.starting_capital - min) / span) * 240}
                                stroke="var(--k-faint-5)"
                                strokeDasharray="4 4"
                                strokeWidth="1"
                              />
                              {/* Area fill */}
                              <polygon points={area} fill={isUp ? 'rgba(46,125,50,0.08)' : 'rgba(198,40,40,0.08)'} />
                              {/* HWM Line */}
                              <polyline points={hwmCoords.join(' ')} fill="none" stroke="#90caf9" strokeDasharray="3 3" strokeWidth="1.5" />
                              {/* Equity Line */}
                              <polyline points={polyline} fill="none" stroke={isUp ? 'var(--k-green-deep)' : 'var(--k-red-crimson)'} strokeWidth="2.5" />
                            </>
                          );
                        })()}
                      </svg>
                    </div>
                  </div>
                )}

                {activeTab === 'drawdown' && (
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                      <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--k-text)' }}>
                        Underwater Drawdown Profile (%)
                      </span>
                      <span style={{ fontSize: 12, color: 'var(--k-red-crimson)', fontWeight: 600 }}>
                        Maximum Drawdown: -{result.metrics.max_drawdown_pct}%
                      </span>
                    </div>

                    <div style={{ width: '100%', height: 320, background: 'var(--k-surface-2)', borderRadius: 'var(--sdl-radius-sm)', border: '1px solid var(--k-hairline-3)', padding: 10 }}>
                      <svg width="100%" height="100%" viewBox="0 0 800 280" preserveAspectRatio="none">
                        {(() => {
                          const pts = result.equity_curve;
                          if (pts.length < 2) return null;
                          const maxDd = Math.max(...pts.map((p) => p.drawdown_pct), 5);

                          const coords = pts.map((p, i) => {
                            const x = (i / (pts.length - 1)) * 780 + 10;
                            const y = 20 + (p.drawdown_pct / maxDd) * 240;
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          });

                          const area = `10,20 ${coords.join(' ')} 790,20`;
                          return (
                            <>
                              <line x1="10" y1="20" x2="790" y2="20" stroke="var(--k-faint)" strokeWidth="1.5" />
                              <polygon points={area} fill="rgba(229,57,53,0.2)" />
                              <polyline points={coords.join(' ')} fill="none" stroke="var(--k-red-strong)" strokeWidth="2" />
                            </>
                          );
                        })()}
                      </svg>
                    </div>
                  </div>
                )}

                {activeTab === 'trades' && (
                  <div style={{ overflowX: 'auto' }}>
                    <table className="st-ledger-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, textAlign: 'left' }}>
                      <thead>
                        <tr style={{ background: '#f8f9fa', borderBottom: `2px solid ${k.border}`, color: 'var(--k-ink-4)' }}>
                          <th style={{ padding: '8px 10px' }}>#</th>
                          <th style={{ padding: '8px 10px' }}>Entry Time</th>
                          <th style={{ padding: '8px 10px' }}>Exit Time</th>
                          <th style={{ padding: '8px 10px' }}>Symbol</th>
                          <th style={{ padding: '8px 10px' }}>Side</th>
                          <th style={{ padding: '8px 10px' }}>Entry</th>
                          <th style={{ padding: '8px 10px' }}>Exit</th>
                          <th style={{ padding: '8px 10px' }}>Dynamic SL / TP</th>
                          <th style={{ padding: '8px 10px' }}>R:R</th>
                          <th style={{ padding: '8px 10px' }}>Net P&L</th>
                          <th style={{ padding: '8px 10px' }}>MAE / MFE</th>
                          <th style={{ padding: '8px 10px' }}>Exit Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredTrades.map((t) => {
                          const isWin = t.net_pnl > 0;
                          return (
                            <tr key={t.trade_id} style={{ borderBottom: '1px solid var(--k-hairline-3)' }}>
                              <td style={{ padding: '8px 10px', color: 'var(--k-ink-6)' }}>{t.trade_id}</td>
                              <td style={{ padding: '8px 10px' }}>{t.entry_time.replace('T', ' ').substring(5, 16)}</td>
                              <td style={{ padding: '8px 10px' }} title={t.exit_time_kind === 'INTRABAR_ASSUMED'
                                ? `Estimated exit between ${t.exit_time_lower_bound} and ${t.exit_time_upper_bound}; exact time is unknown.`
                                : undefined}>{t.exit_time_kind === 'INTRABAR_ASSUMED' ? '~ ' : ''}{t.exit_time.replace('T', ' ').substring(5, 16)}</td>
                              <td style={{ padding: '8px 10px', fontWeight: 600, color: 'var(--k-text)' }}>{t.symbol || result.symbol}</td>
                              <td style={{ padding: '8px 10px', fontWeight: 700, color: t.direction === 'LONG' ? 'var(--k-green-deep)' : 'var(--k-red-crimson)' }}>
                                {t.direction}
                              </td>
                              <td style={{ padding: '8px 10px' }}>₹{t.entry_price}</td>
                              <td style={{ padding: '8px 10px' }}>₹{t.exit_price}</td>
                              <td style={{ padding: '8px 10px', fontSize: 11.5, color: 'var(--k-ink-3)' }}>
                                {t.sl_points ? `${t.sl_points} / ${t.tp_points ?? '-'}` : '-'}
                              </td>
                              <td style={{ padding: '8px 10px', fontWeight: 700, color: (t.reward_to_risk ?? 0) >= 1.5 ? 'var(--k-green-deep)' : ((t.reward_to_risk ?? 0) <= 0 ? 'var(--k-red-crimson)' : 'var(--k-ink-1)') }}>
                                {t.reward_to_risk !== undefined ? `1:${t.reward_to_risk}R` : '-'}
                              </td>
                              <td style={{ padding: '8px 10px', fontWeight: 700, color: isWin ? 'var(--k-green-deep)' : 'var(--k-red-crimson)' }}>
                                {fmtCurr(t.net_pnl)} ({t.return_pct}%)
                              </td>
                              <td style={{ padding: '8px 10px', color: 'var(--k-ink-4)', fontSize: 11 }}>
                                -{t.mae_points} / +{t.mfe_points} pts
                              </td>
                              <td style={{ padding: '8px 10px' }}>
                                <span style={{
                                  fontSize: 10.5, fontWeight: 700, padding: '2px 6px', borderRadius: 3,
                                  background: t.exit_reason === 'TARGET' ? 'rgba(46,125,50,0.12)' : (t.exit_reason === 'TRAILING_STOP' ? 'rgba(25,118,210,0.12)' : (t.exit_reason === 'STOP_LOSS' ? 'rgba(198,40,40,0.12)' : 'var(--k-hairline-3)')),
                                  color: t.exit_reason === 'TARGET' ? 'var(--k-green-deep)' : (t.exit_reason === 'TRAILING_STOP' ? '#1976d2' : (t.exit_reason === 'STOP_LOSS' ? 'var(--k-red-crimson)' : 'var(--k-ink-3)')),
                                }}>
                                  {t.exit_reason}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

                {activeTab === 'monte_carlo' && (
                  <div>
                    <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--k-ink-1)', marginBottom: 6 }}>
                      🎲 Monte Carlo resampling{result.monte_carlo ? ` (${result.monte_carlo.simulations} paths)` : ''}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--k-ink-5)', marginBottom: 16 }}>
                      {result.monte_carlo?.method === 'moving_block_funding_aware_v1'
                        ? 'Resamples contiguous blocks of completed trade P&L and modelled entry funding. Unaffordable trades are skipped; nonpositive equity stops further trading. These are conditional stress scenarios, not forecasts or confidence bounds. Intratrade risk and actual margin are not modelled.'
                        : 'Resampling method and funding constraints are unverified for this result. Do not interpret these statistics as a forecast.'}
                    </div>

                    {result.monte_carlo ? (
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14 }}>
                        {result.monte_carlo.block_length != null && (
                          <div style={{ gridColumn: '1 / -1', fontSize: 12, color: 'var(--k-ink-6)' }}>
                            {result.monte_carlo.sample_trades} sample trades · Block length {result.monte_carlo.block_length} · Seed {result.monte_carlo.seed}
                          </div>
                        )}
                        {result.monte_carlo.funding_rejection_path_pct != null && (
                          <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6 }}>
                            <div style={{ fontSize: 11, fontWeight: 700 }}>Paths with funding rejection</div>
                            <div style={{ fontSize: 20, fontWeight: 800 }}>{fmt(result.monte_carlo.funding_rejection_path_pct)}%</div>
                          </div>
                        )}
                        {result.monte_carlo.capital_exhaustion_path_pct != null && (
                          <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6 }}>
                            <div style={{ fontSize: 11, fontWeight: 700 }}>Paths with capital exhaustion</div>
                            <div style={{ fontSize: 20, fontWeight: 800 }}>{fmt(result.monte_carlo.capital_exhaustion_path_pct)}%</div>
                          </div>
                        )}
                        <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6, border: '1px solid var(--k-hairline-3)' }}>
                          <div style={{ fontSize: 11, color: 'var(--k-ink-6)', textTransform: 'uppercase', fontWeight: 700 }}>Mean Resampled Return</div>
                          <div style={{ fontSize: 20, fontWeight: 800, color: result.monte_carlo.mean_return_pct >= 0 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)', marginTop: 4 }}>
                            {result.monte_carlo.mean_return_pct}%
                          </div>
                        </div>

                        <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6, border: '1px solid var(--k-hairline-3)' }}>
                          <div style={{ fontSize: 11, color: 'var(--k-ink-6)', textTransform: 'uppercase', fontWeight: 700 }}>5th Percentile (Worst 5%)</div>
                          <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--k-red-crimson)', marginTop: 4 }}>
                            {result.monte_carlo.p5_return_pct}%
                          </div>
                        </div>

                        <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6, border: '1px solid var(--k-hairline-3)' }}>
                          <div style={{ fontSize: 11, color: 'var(--k-ink-6)', textTransform: 'uppercase', fontWeight: 700 }}>95th Percentile (Best 5%)</div>
                          <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--k-green-deep)', marginTop: 4 }}>
                            {result.monte_carlo.p95_return_pct}%
                          </div>
                        </div>

                        <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6, border: '1px solid var(--k-hairline-3)' }}>
                          <div style={{ fontSize: 11, color: 'var(--k-ink-6)', textTransform: 'uppercase', fontWeight: 700 }}>95% Max Drawdown Risk</div>
                          <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--k-red-crimson)', marginTop: 4 }}>
                            -{result.monte_carlo.p95_max_drawdown_pct}%
                          </div>
                        </div>

                        <div style={{ background: 'var(--k-surface-2)', padding: 14, borderRadius: 6, border: '1px solid var(--k-hairline-3)' }}>
                          <div style={{ fontSize: 11, color: 'var(--k-ink-6)', textTransform: 'uppercase', fontWeight: 700 }}>Profitable Resampled Paths</div>
                          <div style={{ fontSize: 20, fontWeight: 800, color: result.monte_carlo.prob_profit_pct >= 70 ? 'var(--k-green-deep)' : 'var(--k-brand)', marginTop: 4 }}>
                            {result.monte_carlo.prob_profit_pct}%
                          </div>
                        </div>
                      </div>
                    ) : (
                      <div style={{ color: 'var(--k-ink-6)', fontSize: 13 }}>
                        Requires at least 5 completed trades to run Monte Carlo resampling.
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default UnifiedBacktestPane;
