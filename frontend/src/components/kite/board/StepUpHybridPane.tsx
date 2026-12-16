import React from 'react';
import type { PhpMaddyHybrid, HybridObservation } from '../../../hooks/useStepUp';

const price = (n?: number | null) => typeof n === 'number' && Number.isFinite(n) ? n.toFixed(2).replace(/\.00$/, '') : '—';
const reason = (s?: string | null) => s?.toLowerCase().replaceAll('_', ' ') ?? 'Waiting for target or stop observation';

export function StepUpHybridPane({ data, blocker }: { data?: PhpMaddyHybrid | null; blocker?: string | null }) {
  const rows: HybridObservation[] = data?.rows ?? [];
  return <div className="stepup-hybrid-pane">
    <p><strong>PHP entries · Maddy-style exits</strong></p>
    <p>Uses PHP entry signals with an adjacent rung target and a fixed stop. This is an experimental reconstruction; Maddy parity and profitability are unverified. Observations are not trade fills.</p>
    {blocker ? <p role="status">{blocker}</p> : !data ? <p role="status">Waiting for this account’s recorded PHP observations.</p> : <>
      <p>{data.counts.php_signals ?? 0} PHP signals · {data.counts.opened ?? 0} modeled entries · {data.counts.closed ?? 0} observed exits · {(data.counts.unresolved ?? 0) + (data.counts.unresolved_at_session_end ?? 0)} unresolved</p>
      {data.feed_blocked && <p role="status">Feed unavailable. Open observations cannot be treated as managed positions.</p>}
      <div className="stepup-hybrid-table-scroll"><table className="stepup-table">
        <caption>Latest eligible modeled entry per instrument</caption>
        <thead><tr><th>Instrument</th><th>PHP entry</th><th>Target</th><th>Stop</th><th>Status</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.exchange + ':' + r.symbol}>
          <td>{r.exchange}:{r.symbol}<br />{r.direction} · {r.entry_time}</td>
          <td>{price(r.entry)}</td><td>{price(r.target)}<br />{r.target_level}</td><td>{price(r.stop)}</td>
          <td>{r.status === 'OPEN' ? 'Observing' : r.status === 'CLOSED' ? 'Exit observed' : 'Unresolved'}<br />{reason(r.reason)}<br />{r.exit_time ? `${r.exit_time} · ${price(r.exit_price)}` : ''}</td>
        </tr>)}</tbody>
      </table></div>
      {!rows.length && <p>No eligible entry has been observed yet.</p>}
      <details><summary>Recent closed, skipped and unresolved observations</summary>
        <ul>{data.recent.slice().reverse().map((r, i) => <li key={`${r.exchange}:${r.symbol}:${r.signal_id}:${i}`}>{r.exchange}:{r.symbol} · {r.entry_time} · {r.status.toLowerCase()} · {reason(r.reason)}</li>)}</ul>
      </details>
    </>}
  </div>;
}
