import React, { useMemo, useState } from 'react';
import type { StepUpNextResponse } from '../../../hooks/useStepUp';

const fmt = (value: number | null) => typeof value === 'number' && Number.isFinite(value)
  ? value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1') : '—';

export function StepUpNextPane({ data, sessionDate, blocked, loading, marketOpen }: {
  data?: StepUpNextResponse | null;
  sessionDate?: string;
  blocked?: string | null;
  loading: boolean;
  marketOpen: boolean;
}) {
  const [filter, setFilter] = useState<'ALL' | 'WATCH' | 'WAIT'>('ALL');
  const [search, setSearch] = useState('');
  const usable = !blocked && data?.research_only === true && data.live_execution === false;
  const rows = useMemo(() => {
    if (!usable) return [];
    return (data?.rows ?? [])
      .map(row => marketOpen ? row : { ...row, status: 'WAIT' as const, watch_side: null })
      .filter(row => (filter === 'ALL' || row.status === filter) &&
        row.symbol.includes(search.trim().toUpperCase()))
      .sort((a, b) => Number(b.status === 'WATCH') - Number(a.status === 'WATCH') ||
        (b.reward_risk ?? 0) - (a.reward_risk ?? 0) || a.symbol.localeCompare(b.symbol));
  }, [data, usable, marketOpen, filter, search]);
  const watchCount = usable && marketOpen ? data?.watch_count ?? 0 : 0;
  return (
    <div className="stepup-scroll stepup-next">
      <header className="stepup-next-intro">
        <h3>StepUp Next</h3>
        <p>Observed ticks, persistent transitions, directional momentum and remaining reward/risk.</p>
        <span className="stepup-abstain">Research only · no order execution</span>
      </header>
      <div className="stepup-next-metrics">
        <div><span>Observed from opening</span><strong>{usable ? data?.observed_symbols ?? 0 : 0}/42</strong></div>
        <div><span>Underlying watches</span><strong>{watchCount}</strong></div>
        <div><span>Option execution economics</span><strong>Unverified</strong></div>
        <div><span>Net profitability</span><strong>Unverified</strong></div>
      </div>
      <div className="stepup-next-message" role="status">
        {blocked || (loading ? 'Loading real Kite observations…' : !data ? 'Challenger observations unavailable.'
          : !marketOpen ? 'Regular market closed. No actionable watches.'
          : 'BUY CE and BUY PE are both long-option watches. Adaptive stops below track underlying prices only; no option fill is implied.')}
      </div>
      <div className="stepup-controls">
        <input type="search" className="stepup-input" aria-label="Filter StepUp Next symbols" placeholder="Filter symbol..."
          value={search} onChange={e => setSearch(e.target.value)} />
        {(['ALL', 'WATCH', 'WAIT'] as const).map(value =>
          <button type="button" className="stepup-btn" key={value} aria-pressed={filter === value}
            onClick={() => setFilter(value)}>{value === 'ALL' ? 'All' : value === 'WATCH' ? 'Watch' : 'Wait'}</button>)}
        <span className="stepup-meta">Session: {sessionDate ?? '—'} · {data?.policy ?? 'stepup-next-v1'}</span>
      </div>
      <div className="stepup-panel">
        <div className="stepup-panel-head">
          <span className="stepup-panel-title">TICK-QUALIFIED UNDERLYING SIGNALS</span>
          <span className="stepup-panel-count">{rows.length} symbols</span>
        </div>
        <div className="stepup-table-wrap">
          <table className="stepup-table" aria-label="StepUp Next research signals">
            <thead><tr>
              <th scope="col">Symbol</th><th scope="col">Watch</th><th scope="col">LTP</th>
              <th scope="col">Ladder / target / stop</th><th scope="col">Reward / risk</th>
              <th scope="col">Momentum / efficiency</th><th scope="col">Observed trigger</th><th scope="col">Adaptive exit (underlying)</th>
              <th scope="col">Qualification</th>
            </tr></thead>
            <tbody>{rows.length === 0 ? <tr><td colSpan={9} className="stepup-empty">No qualified observations to display.</td></tr> :
              rows.map(row => <tr key={row.symbol}>
                <td><strong>{row.symbol}</strong><span className="stepup-sub">{row.direction === 'BUY' ? 'Bullish' : row.direction === 'SELL' ? 'Bearish' : '—'}</span></td>
                <td className={row.status === 'WATCH' ? 'stepup-cell-buy' : ''}>
                  <strong>{row.status === 'WATCH' ? `BUY ${row.watch_side} WATCH` : 'WAIT'}</strong>
                </td>
                <td className="stepup-num">{fmt(row.ltp)}</td>
                <td className="stepup-num">{fmt(row.entry)}<span className="stepup-sub">T: {fmt(row.target)}</span><span className="stepup-sub">SL: {fmt(row.stop)}</span></td>
                <td className="stepup-num">{row.reward_risk == null ? '—' : `${fmt(row.reward_risk)}R`}</td>
                <td className="stepup-num">{row.momentum_r == null ? '—' : `${fmt(row.momentum_r)}R`}
                  <span className="stepup-sub">{row.efficiency == null ? '—' : `${fmt(row.efficiency * 100)}%`}</span></td>
                <td className="stepup-num" title={row.received_at ?? undefined}>{fmt(row.trigger_price)}<span className="stepup-sub">{row.trigger_time ?? '—'}</span></td>
                <td>{row.adaptive_shadow ? <>
                  <strong>{row.adaptive_shadow.entry_action} · {row.adaptive_shadow.status === 'TRACKING'
                    ? row.adaptive_shadow.stage : row.adaptive_shadow.status === 'EXIT_OBSERVED'
                    ? 'Exit observed' : 'Unverified'}</strong>
                  <span className="stepup-sub">Entry {fmt(row.adaptive_shadow.entry)} · Target {fmt(row.adaptive_shadow.target)}</span>
                  <span className="stepup-sub">SL {fmt(row.adaptive_shadow.initial_stop)} → {fmt(row.adaptive_shadow.stop)}</span>
                  <span className="stepup-sub">Peak {fmt(row.adaptive_shadow.peak_r)}R</span>
                  {row.adaptive_shadow.exit_reason && <span className="stepup-sub">{row.adaptive_shadow.exit_reason.replace(/_/g, ' ')}</span>}
                </> : 'Awaiting qualified observation'}</td>
                <td>{row.reason}</td>
              </tr>)}</tbody>
          </table>
        </div>
      </div>
      <p className="stepup-next-foot">The challenger requires a genuine opening observation and does not invent a historical tick path. Adaptive underlying protection is experimental. Option premium protection is evaluated using separately recorded bid/ask data; no live option position is managed.</p>
    </div>
  );
}
