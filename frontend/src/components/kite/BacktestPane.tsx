import React, { useId, useState } from 'react';
import {StudioDisclosure} from '../../studio/StudioDisclosure';
import { useEngineBacktest } from '../../hooks/useSterlingKiteEngine';
import type {
  BacktestDataMode, BacktestHorizon, BacktestRequest, BacktestRun, BacktestStats, ExitMode,
} from '../../types/kiteEngine';

/**
 * Kite options backtest tab (workstream H).
 *
 * Three honest data modes the user picks between:
 *   • synthetic — signal replayed on real underlying history, premium modeled (BS)
 *   • real      — actual fetched premium for a live contract (short lookback)
 *   • both      — synthetic history + a real-contract calibration drift check
 *
 * Every result carries an explicit caveat badge so a MODELED curve is never read
 * as a real-fill track record.
 */

const S: Record<string, React.CSSProperties> = {
  wrap: { width: '100%', height: '100%', overflow: 'auto', padding: '24px 32px', boxSizing: 'border-box' },
  h1: { fontSize: 18, fontWeight: 700, color: 'var(--k-ink-1)', marginBottom: 4 },
  sub: { fontSize: 12, color: 'var(--k-dim)', marginBottom: 20 },
  card: { background: 'var(--k-bg)', border: '1px solid var(--k-border)', borderRadius: 6, padding: 18, marginBottom: 16 },
  label: { display: 'block', fontSize: 11, color: 'var(--k-dim)', fontWeight: 700, letterSpacing: 0.6, marginBottom: 6, textTransform: 'uppercase' },
  input: { width: '100%', background: 'var(--k-bg)', color: 'var(--k-ink-1)', border: '1px solid var(--k-border)', borderRadius: 4, padding: '8px 10px', fontSize: 13, boxSizing: 'border-box', minWidth: 0 },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 14 },
  runBtn: { background: 'var(--k-action-bg)', color: 'var(--k-action-ink)', border: '1px solid var(--k-action-border)', borderRadius: 4, padding: '10px 22px', fontSize: 14, fontWeight: 700, cursor: 'pointer' },
  statGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(120px, 1fr))', gap: 12, marginTop: 14 },
  statBox: { border: '1px solid var(--k-hairline-3)', borderRadius: 4, padding: '10px 12px' },
  statVal: { fontSize: 16, fontWeight: 700, color: 'var(--k-ink-1)' },
  statLbl: { fontSize: 10, color: 'var(--k-dim)', textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 2 },
  caveat: { fontSize: 12, color: '#8a6d00', background: 'rgba(255,193,7,0.12)', border: '1px solid rgba(255,193,7,0.5)', borderRadius: 4, padding: '8px 12px', marginTop: 10 },
};

const modeBtn = (active: boolean): React.CSSProperties => ({
  flex: 1, padding: '8px 10px', fontSize: 12, fontWeight: 700, cursor: 'pointer',
  border: `1px solid ${active ? 'var(--k-action-border)' : 'var(--k-border)'}`,
  color: active ? 'var(--k-action-ink)' : 'var(--k-ink-4)', background: active ? 'var(--k-action-bg)' : 'var(--k-bg)',
  borderRadius: 4, textAlign: 'center',
});

const MODES: { key: BacktestDataMode; label: string; hint: string }[] = [
  { key: 'both', label: 'Both', hint: 'Independent modeled and fetched-premium runs; not a calibration comparison' },
  { key: 'synthetic', label: 'Synthetic', hint: 'Full history, premium modeled (Black-Scholes)' },
  { key: 'real', label: 'Real premium', hint: 'True prices, live contract only (short lookback)' },
];

const HORIZONS: Record<BacktestHorizon, { label: string; intervals: number[]; defaultMinutes: number }> = {
  ultra_scalping: { label: 'Ultra-scalping', intervals: [1], defaultMinutes: 1 },
  scalping: { label: 'Scalping', intervals: [1, 3, 5], defaultMinutes: 5 },
  intraday: { label: 'Intraday', intervals: [5, 15, 30], defaultMinutes: 15 },
  overnight: { label: 'Overnight', intervals: [30, 60], defaultMinutes: 60 },
  swing: { label: 'Swing', intervals: [60], defaultMinutes: 60 },
};

function Num({ label, value, onChange, step = 1, min }: {
  label: string; value: number; onChange: (v: number) => void; step?: number; min?: number;
}) {
  const id=useId();
  return (
    <div>
      <label htmlFor={id} style={S.label}>{label}</label>
      <input id={id} type="number" style={S.input} value={value} step={step} min={min}
        onChange={(e) => onChange(Number(e.target.value))} />
    </div>
  );
}

function fmt(n: number | null, dp = 0): string {
  if (n == null) return '—';
  if (!isFinite(n)) return '∞';
  return n.toLocaleString('en-IN', { maximumFractionDigits: dp, minimumFractionDigits: dp });
}

function Sparkline({ curve }: { curve: number[] }) {
  if (curve.length < 2) return null;
  const w = 320, h = 60;
  const min = Math.min(...curve), max = Math.max(...curve);
  const span = max - min || 1;
  const pts = curve.map((v, i) => {
    const x = (i / (curve.length - 1)) * w;
    const y = h - ((v - min) / span) * h;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  const up = curve[curve.length - 1] >= curve[0];
  return (
    <svg width={w} height={h} style={{ marginTop: 10 }}>
      <polyline points={pts} fill="none" stroke={up ? 'var(--k-green)' : 'var(--k-red-strong)'} strokeWidth={1.5} />
    </svg>
  );
}

function StatBox({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div style={S.statBox}>
      <div style={{ ...S.statVal, color: color ?? 'var(--k-ink-1)' }}>{value}</div>
      <div style={S.statLbl}>{label}</div>
    </div>
  );
}

function RunCard({ run }: { run: BacktestRun }) {
  const s: BacktestStats = run.stats;
  const pnlColor = s.net_pnl >= 0 ? 'var(--k-green-deep)' : 'var(--k-red-crimson)';
  return (
    <div style={S.card}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <span style={{ fontSize: 14, fontWeight: 700, color: 'var(--k-ink-1)', textTransform: 'capitalize' }}>
          {run.mode} mode
        </span>
        <span style={{ fontSize: 11, color: 'var(--k-dim)' }}>{s.trades} completed modeled trades</span>
      </div>
      {run.caveat && <div style={S.caveat}>⚠ {run.caveat}</div>}
      {!!Object.keys(run.policy_rejections ?? {}).length && <div role="status" style={S.caveat}>Policy-rejected entry signals: {Object.entries(run.policy_rejections ?? {}).map(([reason, count]) => `${reason.replaceAll('_', ' ')}: ${count}`).join(' · ')}</div>}
      <div style={S.caveat}>Native signal research only; no verified broker fills or authoritative profitability.</div>
      {!!run.unresolved_positions?.length && <div role="status" style={S.caveat}>
        {run.unresolved_positions.map((position, i) => <div key={i}>
          Unresolved exposure: {position.qty} units · {position.reason} · estimated liquidation P&amp;L ₹{fmt(position.modeled_liquidation_pnl)}. Excluded from completed-trade statistics.
        </div>)}
      </div>}
      <Sparkline curve={run.equity_curve} />
      <div style={S.statGrid}>
        <StatBox label="Modeled realized P&L" value={`₹${fmt(s.net_pnl)}`} color={pnlColor} />
        <StatBox label="Return" value={`${fmt(s.return_pct, 1)}%`} color={pnlColor} />
        <StatBox label="Win rate" value={`${fmt(s.win_rate * 100, 1)}%`} />
        <StatBox label="Profit factor" value={fmt(s.profit_factor, 2)} />
        <StatBox label="Trade return ratio" value={fmt(s.sharpe, 2)} />
        <StatBox label="Closed-trade DD" value={`${fmt(s.max_drawdown, 1)}%`} />
        <StatBox label="Expectancy" value={`₹${fmt(s.expectancy)}`} />
        <StatBox label="Total costs" value={`₹${fmt(s.total_costs)}`} color="var(--k-red-crimson)" />
        <StatBox label="Wins / Losses" value={`${s.wins} / ${s.losses}`} />
        <StatBox label="Closed-trade equity" value={`₹${fmt(s.final_capital)}`} />
      </div>
    </div>
  );
}

export function BacktestPane() {
  const [symbol, setSymbol] = useState('NIFTY 50');
  const [mode, setMode] = useState<BacktestDataMode>('synthetic');
  const [optionSymbol, setOptionSymbol] = useState('');
  const [horizon, setHorizon] = useState<BacktestHorizon>('swing');
  const [minutes, setMinutes] = useState(60);
  const [trail, setTrail] = useState<'fast' | 'mid' | 'slow'>('fast');
  const [exitMode, setExitMode] = useState<ExitMode>('one_red');
  const [lookback, setLookback] = useState(2000);
  const [capital, setCapital] = useState(100000);
  const [qty, setQty] = useState(50);
  const [iv, setIv] = useState(18);
  const [dte, setDte] = useState(7);
  const [offset, setOffset] = useState(0);
  const [slippage, setSlippage] = useState(1);

  const bt = useEngineBacktest();

  const run = () => {
    const req: BacktestRequest = {
      symbol: symbol.trim(),
      data_mode: mode,
      option_symbol: mode === 'both' ? optionSymbol.trim() : undefined,
      horizon_mode: horizon,
      signal_timeframe_minutes: minutes,
      trail_target: trail,
      exit_mode: exitMode,
      lookback_bars: lookback,
      starting_capital: capital,
      qty,
      iv: iv / 100,
      dte_days: dte,
      moneyness_offset_pct: offset,
      slippage_pct: slippage / 100,
    };
    bt.mutate(req);
  };

  const res = bt.data;

  return (
    <div className="backtest-page" style={S.wrap}>
      <div className="su-research-run-title" style={S.h1}>Options Backtest</div>
      <StudioDisclosure label="Research scope"><div style={S.sub}>
        Replays the SuperTrend signal with F&amp;O costs (STT, brokerage, GST, slippage). Pick how
        option prices are sourced. Policy-constrained signal research, not a complete live-lane replay. Holding limits and per-instrument entry caps use the signal candle grid; execution-timeframe fills and portfolio risk are not enforced.
      </div>

      </StudioDisclosure>
      <div className="su-research-run-card" style={S.card}>
        {/* Data mode selector */}
        <label style={S.label}>Data source</label>
        <div style={{ display: 'flex', gap: 8, marginBottom: 6 }}>
          {MODES.map((m) => (
            <button type="button" aria-pressed={mode === m.key} key={m.key} style={{ ...modeBtn(mode === m.key), fontFamily: 'inherit' }} title={m.hint} onClick={() => setMode(m.key)}>
              {m.label}
            </button>
          ))}
        </div>
        <div style={{ fontSize: 11, color: 'var(--k-dim)', marginBottom: 16 }}>
          {MODES.find((m) => m.key === mode)?.hint}
          {mode !== 'real'
            ? "  ·  Enter the underlying name (e.g. 'NIFTY 50')."
            : "  ·  Enter the exact currently-listed option tradingsymbol."}
        </div>

        <div className="su-research-fields" style={S.grid}>
          <div style={{ gridColumn: '1 / -1', maxWidth: 360 }}>
            <label style={S.label}>{mode === 'real' ? 'Option symbol' : 'Underlying'}</label>
            <input style={S.input} value={symbol} onChange={(e) => setSymbol(e.target.value)} />
          </div>
          {mode === 'both' && <div style={{ gridColumn: '1 / -1', maxWidth: 360 }}>
            <label style={S.label}>Separate exact option symbol
              <input style={S.input} value={optionSymbol} onChange={e => setOptionSymbol(e.target.value)} />
            </label>
          </div>}
          <div><label style={S.label}>Trading horizon
            <select style={S.input} value={horizon} onChange={e => {
              const next = e.target.value as BacktestHorizon;
              setHorizon(next); setMinutes(HORIZONS[next].defaultMinutes);
            }}>
              {Object.entries(HORIZONS).map(([key, value]) => <option key={key} value={key}>{value.label}</option>)}
            </select></label></div>
          <div><label style={S.label}>Signal timeframe
            <select style={S.input} value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
              {HORIZONS[horizon].intervals.map(m => <option key={m} value={m}>{m} min</option>)}
            </select></label></div>
          <div>
            <label style={S.label}>Trail target</label>
            <select style={S.input} value={trail} onChange={(e) => setTrail(e.target.value as 'fast' | 'mid' | 'slow')}>
              <option value="fast">Fast (tight)</option>
              <option value="mid">Mid (balanced)</option>
              <option value="slow">Slow (loose)</option>
            </select>
          </div>
          <div>
            <label style={S.label}>Exit mode</label>
            <select style={S.input} value={exitMode} onChange={(e) => setExitMode(e.target.value as ExitMode)}>
              <option value="one_red">1 red (default · measured best)</option>
              <option value="two_red">2 red</option>
              <option value="three_red">3 red (loose)</option>
              <option value="three_red_signal">3 red + arrow</option>
            </select>
          </div>
          <Num label={`Lookback bars (${minutes}m)`} value={lookback} onChange={setLookback} step={100} min={100} />
          <Num label="Capital (₹)" value={capital} onChange={setCapital} step={10000} min={0} />
          <Num label="Quantity (units)" value={qty} onChange={setQty} step={25} min={1} />
          {mode !== 'real' && <Num label="IV %" value={iv} onChange={setIv} step={1} min={1} />}
          {mode !== 'real' && <Num label="DTE (days)" value={dte} onChange={setDte} step={1} min={1} />}
          {mode !== 'real' && <Num label="Moneyness offset %" value={offset} onChange={setOffset} step={0.5} />}
          <Num label="Slippage % / side" value={slippage} onChange={setSlippage} step={0.25} min={0} />
        </div>

        <div style={{ marginTop: 18 }}>
          <button style={S.runBtn} onClick={run} disabled={bt.isPending || !symbol.trim() || (mode === 'both' && !optionSymbol.trim())}>
            {bt.isPending ? 'Running…' : 'Run backtest'}
          </button>
        </div>
      </div>

      {bt.isError && (
        <div style={{ ...S.card, borderColor: 'var(--k-red-strong)', color: 'var(--k-red-crimson)', fontSize: 13 }}>
          {bt.error?.message ?? 'Backtest failed.'}
        </div>
      )}

      {res && (
        <>
          <div style={S.card} role="status">
            Result: {res.horizon_mode ? HORIZONS[res.horizon_mode]?.label : 'Legacy / unspecified horizon'} · {res.signal_timeframe_minutes ?? '—'}m · {res.replay_scope === 'policy_constrained_signal_research' ? 'policy-constrained signal research' : 'signal research only'}
          </div>
          {res.notes?.length > 0 && (
            <div style={{ ...S.card, background: 'var(--k-surface-2)' }}>
              {res.notes.map((n, i) => (
                <div key={i} style={{ fontSize: 12, color: 'var(--k-ink-4)', marginBottom: 4 }}>• {n}</div>
              ))}

            </div>
          )}
          {res.runs.length === 0 && (
            <div style={{ ...S.card, fontSize: 13, color: 'var(--k-dim)' }}>
              No runs produced — see the notes above (usually an unresolved symbol or too little data).
            </div>
          )}
          {res.runs.map((r) => <RunCard key={r.mode} run={r} />)}
        </>
      )}
    </div>
  );
}

export default BacktestPane;
