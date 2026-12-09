import React, { useMemo, useState } from 'react';
import type { StepUpNextResponse, StepUpRow } from '../../../hooks/useStepUp';

const fmt = (value: number | null) => typeof value === 'number' && Number.isFinite(value)
  ? value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1') : '—';

export function StepUpNextPane({ data, sessionDate, blocked, loading, marketOpen, referenceRows = [] }: {
  data?: StepUpNextResponse | null;
  sessionDate?: string;
  blocked?: string | null;
  loading: boolean;
  marketOpen: boolean;
  referenceRows?: StepUpRow[];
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
  const historical = usable ? (data?.historical_watches ?? []).filter(
    row => row.symbol.includes(search.trim().toUpperCase())) : [];
  const references = !blocked ? referenceRows.filter(row =>
    row.active && row.direction != null &&
    row.symbol.includes(search.trim().toUpperCase())) : [];
  return (
    <div className="stepup-scroll stepup-next">
      <header className="stepup-next-intro">
        <h3>StepUp Next</h3>
        <p>Observed ticks, persistent transitions, directional momentum and remaining reward/risk.</p>
        <span className="stepup-abstain">Research only · no order execution</span>
      </header>
      <div className="stepup-next-metrics">
        <div><span>Observed from opening</span><strong>{usable ? data?.observed_symbols ?? 0 : 0}/42</strong></div>
        <div><span>Current / historical watches</span><strong>{watchCount} / {usable ? data?.historical_watches?.length ?? 0 : 0}</strong></div>
        <div><span>Option execution economics</span><strong>Unverified</strong></div>
        <div><span>Net profitability</span><strong>Unverified</strong></div>
      </div>
      <div className="stepup-next-message" role="status">
        {blocked || (loading ? 'Loading real Kite observations…' : !data ? 'Challenger observations unavailable.'
          : !marketOpen ? 'Regular market closed. Historical observations and ladder references remain visible; no current trade is implied.'
          : 'CE / PE watch refers to underlying direction only. No option strike, premium or executable trade is implied.')}
      </div>
      <div className="stepup-controls">
        <input type="search" className="stepup-input" aria-label="Filter StepUp Next symbols" placeholder="Filter symbol..."
          value={search} onChange={e => setSearch(e.target.value)} />
        {(['ALL', 'WATCH', 'WAIT'] as const).map(value =>
          <button type="button" className="stepup-btn" key={value} aria-pressed={filter === value}
            onClick={() => setFilter(value)}>{value === 'ALL' ? 'All' : value === 'WATCH' ? 'Watch' : 'Wait'}</button>)}
        <span className="stepup-meta">Session: {sessionDate ?? '—'} · {data?.policy ?? 'stepup-next-v1'}</span>
      </div>
      {historical.length > 0 && <div className="stepup-panel">
        <div className="stepup-panel-head">
          <span className="stepup-panel-title">LAST QUALIFIED OBSERVATIONS · HISTORICAL</span>
          <span className="stepup-panel-count">{historical.length} symbols</span>
        </div>
        <div className="stepup-table-wrap">
          <table className="stepup-table" aria-label="Historical StepUp Next observations">
            <thead><tr><th>Symbol</th><th>Direction</th><th>Observed price</th><th>Entry / target / stop</th><th>Qualified at</th><th>Evidence</th></tr></thead>
            <tbody>{historical.map(row => <tr key={row.symbol}>
              <td><strong>{row.symbol}</strong></td>
              <td className={row.watch_side === 'CE' ? 'stepup-cell-buy' : 'stepup-cell-sell'}>{row.watch_side} watch · closed history</td>
              <td>{fmt(row.ltp)}</td>
              <td>{fmt(row.entry)} / {fmt(row.target)} / {fmt(row.stop)}</td>
              <td>{row.qualified_at.slice(11, 19)} IST</td>
              <td>{row.replayed ? 'Recorded ticker replay' : 'Observed ticker'} · not a current signal</td>
            </tr>)}</tbody>
          </table>
        </div>
      </div>}
      {watchCount === 0 && references.length > 0 && <div className="stepup-panel">
        <div className="stepup-panel-head">
          <span className="stepup-panel-title">ORIGINAL STEPUP · REFERENCE ONLY</span>
          <span className="stepup-panel-count">{references.length} symbols</span>
        </div>
        <p className="stepup-next-foot">Original ladder levels from available Kite history. These are not qualified StepUp Next watches or option entries.</p>
        <div className="stepup-table-wrap">
          <table className="stepup-table" aria-label="Original StepUp reference levels">
            <thead><tr><th>Symbol</th><th>Underlying direction</th><th>LTP</th><th>Entry / target / stop</th><th>Reference time</th><th>Source</th></tr></thead>
            <tbody>{references.map(row => <tr key={row.symbol}>
              <td><strong>{row.symbol}</strong></td>
              <td className={row.direction === 'BUY' ? 'stepup-cell-buy' : 'stepup-cell-sell'}>{row.direction}</td>
              <td>{fmt(row.ltp)}</td>
              <td>{fmt(row.entry)} / {fmt(row.exit)} / {fmt(row.stoploss)}</td>
              <td title={row.signal_time_note ?? undefined}>{row.signal_time ?? '—'}</td>
              <td>{row.data_source ?? 'Original ladder'}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </div>}
      <div className="stepup-panel">
        <div className="stepup-panel-head">
          <span className="stepup-panel-title">CURRENT TICK QUALIFICATION</span>
          <span className="stepup-panel-count">{rows.length} symbols</span>
        </div>
        <div className="stepup-table-wrap">
          <table className="stepup-table" aria-label="StepUp Next research signals">
            <thead><tr>
              <th scope="col">Symbol</th><th scope="col">Watch</th><th scope="col">LTP</th>
              <th scope="col">Ladder / target / stop</th><th scope="col">Reward / risk</th>
              <th scope="col">Momentum / efficiency</th><th scope="col">Observed trigger</th>
              <th scope="col">Qualification</th>
            </tr></thead>
            <tbody>{rows.length === 0 ? <tr><td colSpan={8} className="stepup-empty">No qualified observations to display.</td></tr> :
              rows.map(row => <tr key={row.symbol}>
                <td><strong>{row.symbol}</strong><span className="stepup-sub">{row.direction ?? '—'}</span></td>
                <td className={row.status === 'WATCH' ? row.watch_side === 'CE' ? 'stepup-cell-buy' : 'stepup-cell-sell' : ''}>
                  <strong>{row.status === 'WATCH' ? `WATCH ${row.watch_side}` : 'WAIT'}</strong>
                </td>
                <td className="stepup-num">{fmt(row.ltp)}</td>
                <td className="stepup-num">{fmt(row.entry)}<span className="stepup-sub">T: {fmt(row.target)}</span><span className="stepup-sub">SL: {fmt(row.stop)}</span></td>
                <td className="stepup-num">{row.reward_risk == null ? '—' : `${fmt(row.reward_risk)}R`}</td>
                <td className="stepup-num">{row.momentum_r == null ? '—' : `${fmt(row.momentum_r)}R`}
                  <span className="stepup-sub">{row.efficiency == null ? '—' : `${fmt(row.efficiency * 100)}%`}</span></td>
                <td className="stepup-num" title={row.received_at ?? undefined}>{fmt(row.trigger_price)}<span className="stepup-sub">{row.trigger_time ?? '—'}</span></td>
                <td>{row.reason}</td>
              </tr>)}</tbody>
          </table>
        </div>
      </div>
      <p className="stepup-next-foot">The challenger requires a genuine opening observation. Historical ticker watches and original ladder references are not actionable current watches. Thresholds are experimental until independent net-cost validation.</p>
    </div>
  );
}
