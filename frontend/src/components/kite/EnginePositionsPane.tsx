import React, { useState } from 'react';
import { k } from '../../styles/kiteUI';
import {useEditionStore} from '../../studio/editionStore';
import {ArcReadState} from '../../studio/arc/ArcReadState';
import {StudioDisclosure} from '../../studio/StudioDisclosure';
import { useEngineOpenPositions, useCloseEnginePosition, useEngineSignals } from '../../hooks/useSterlingKiteEngine';
import { useKiteLtp } from '../../hooks/useKite';
import type { EngineOpenPosition, EngineVehicle, ExitMode, AlignmentChip } from '../../types/kiteEngine';
import { positionMetrics } from './enginePositionMetrics';

import { LABELS, fmtMoney, fmtPct, fmtPnl, fmtPx, fmtQty, pnlColor } from '../../lib/format';

// ─── Vehicle badge ────────────────────────────────────────────────────────────

const VEHICLE_META: Record<EngineVehicle, { label: string; color: string; bg: string }> = {
  otm_options:     { label: 'OTM',       color: 'var(--k-blue-deep)', bg: 'var(--k-tint-blue)' },
  deep_itm_options:{ label: 'Deep-ITM',  color: 'var(--k-warn-deep)', bg: 'var(--k-tint-amber)' },
  futures:         { label: 'Futures',   color: 'var(--k-green-deep)', bg: 'var(--k-tint-green)' },
};

function VehicleBadge({ vehicle }: { vehicle: EngineVehicle }) {
  const m = VEHICLE_META[vehicle] ?? { label: vehicle, color: 'var(--k-ink-4)', bg: 'var(--k-surface-4)' };
  return (
    <span data-vehicle={vehicle} style={{
      display: 'inline-block', padding: '1px 7px', borderRadius: 10,
      fontSize: 10, fontWeight: 600, letterSpacing: 0.4,
      color: m.color, background: m.bg, border: `1px solid ${m.color}30`,
    }}>
      {m.label}
    </span>
  );
}

function DirectionBadge({ direction }: { direction: 'long' | 'short' }) {
  const isLong = direction === 'long';
  return (
    <span data-direction={direction} style={{
      display: 'inline-block', padding: '1px 7px', borderRadius: 10,
      fontSize: 10, fontWeight: 600, letterSpacing: 0.4,
      color: isLong ? k.green : k.red,
      background: isLong ? 'var(--k-tint-green)' : 'var(--k-tint-red)',
      border: `1px solid ${isLong ? k.green : k.red}30`,
    }}>
      {isLong ? '▲ Long' : '▼ Short'}
    </span>
  );
}

function ExitRuleBadge({ exitMode }: { exitMode?: string }) {
  if (!exitMode) return null;
  const map: Record<string, { label: string; color: string; bg: string }> = {
    one_red: { label: '1R', color: '#b91c1c', bg: '#fee2e2' },
    two_red: { label: '2R', color: '#c2410c', bg: '#ffedd5' },
    three_red: { label: '3 red', color: '#854d0e', bg: '#fef9c3' },
    three_red_signal: { label: '3 red + signal', color: '#166534', bg: '#dcfce7' },
  };
  const m = map[exitMode] || { label: exitMode, color: 'var(--k-ink-slate-2)', bg: 'var(--k-surface-slate)' };
  return (
    <span style={{
      display: 'inline-block', padding: '1px 5px', borderRadius: 8,
      fontSize: 9, fontWeight: 700, letterSpacing: 0.3,
      color: m.color, background: m.bg, border: `1px solid ${m.color}30`,
      marginLeft: 4,
    }} title={`Exit rule at entry: ${exitMode} (counter to 3-green entry)`}>
      {m.label}
    </span>
  );
}

function getAlignmentForUnderlying(underlying: string, signalsData?: { rows?: any[] }): AlignmentChip | null {
  if (!signalsData?.rows?.length || !underlying) return null;
  const norm = (s: string) => (s || '').toUpperCase().replace(/[\s_]/g, '');
  const target = norm(underlying);
  const row = signalsData.rows.find((r: any) => norm(r.underlying || '') === target);
  return row?.alignment || null;
}

function LiveAlignment({ underlying, signalsData, exitMode }: { underlying?: string; signalsData?: any; exitMode?: string }) {
  const al = getAlignmentForUnderlying(underlying || '', signalsData);
  if (!al) return null;
  const col = (v: number) => v > 0 ? 'var(--k-green-500)' : v < 0 ? 'var(--k-red-500)' : 'var(--k-ink-slate-3)';
  const reds = [al.fast, al.mid, al.slow].filter(v => v < 0).length;
  const threshold = exitMode === 'one_red' ? 1 : exitMode === 'two_red' ? 2 : 3;
  const nearExit = reds >= threshold;
  return (
    <span
      style={{ marginLeft: 6, display: 'inline-flex', alignItems: 'center', gap: 3, verticalAlign: 'middle' }}
      title={`Current ST lines (F/M/S): ${al.fast}/${al.mid}/${al.slow} — ${reds} red. Your exit rule at entry: ${exitMode || '1R'} (triggers at ${threshold} red). ${nearExit ? 'Near or past exit threshold!' : ''}`}
    >
      {[al.fast, al.mid, al.slow].map((v, i) => (
        <span key={i} style={{ width: 6, height: 10, background: col(v), borderRadius: 1, display: 'inline-block' }} />
      ))}
      <span style={{ fontSize: 9, color: nearExit ? k.red : k.dim, marginLeft: 2 }}>{reds}/{threshold}</span>
    </span>
  );
}

function StatusDot({ status }: { status: string }) {
  const color = status === 'open' ? k.green : status === 'pending' ? k.orange : 'var(--k-faint)';
  return (
    <span style={{
      display: 'inline-block', width: 8, height: 8, borderRadius: '50%',
      background: color, marginRight: 5, verticalAlign: 'middle',
    }} />
  );
}

// ─── Row ─────────────────────────────────────────────────────────────────────

function PositionRow({ p, ltp, onClose, signalsData }: {
  p: EngineOpenPosition; ltp: number | null; onClose: (sym: string) => void; signalsData?: any;
}) {
  const [confirm, setConfirm] = useState(false);

  const m = positionMetrics(p, ltp);
  const age = p.opened_ms ? Math.round((Date.now() - p.opened_ms) / 60_000) : null;
  const num = { padding: '8px 10px', textAlign: 'right', fontVariantNumeric: 'tabular-nums', fontSize: 12 } as const;

  return (
    <tr role="row" style={{ borderBottom: `1px solid ${k.border}` }}>
      <td role="cell" data-field="symbol" data-label="Instrument" style={{ padding: '8px 10px', whiteSpace: 'nowrap' }}>
        <StatusDot status={p.status} />
        <span style={{ fontWeight: 500, fontSize: 12 }}>{p.symbol}</span>
        {p.exit_pending && <span style={{ color: k.orange, marginLeft: 6 }}>Exit awaiting fill</span>}
        {p.pnl_reconciliation_required && <span style={{ color: k.orange, marginLeft: 6 }}>P&amp;L reconciliation required</span>}
        {p.underlying && (
          <span style={{ color: 'var(--k-ink-6)', fontSize: 11, marginLeft: 6 }}>{p.underlying}</span>
        )}
        <ExitRuleBadge exitMode={p.exit_mode} />
        <LiveAlignment underlying={p.underlying} signalsData={signalsData} exitMode={p.exit_mode} />
      </td>
      <td role="cell" data-field="vehicle" data-label="Vehicle" style={{ padding: '8px 10px' }}>
        <VehicleBadge vehicle={p.vehicle} />
      </td>
      <td role="cell" data-field="direction" data-label="Direction" style={{ padding: '8px 10px' }}>
        <DirectionBadge direction={p.direction} />
      </td>
      <td role="cell" data-field="qty" data-label="Qty" style={num} title="Units (lots x lot size)">
        {fmtQty(p.qty)}
        {p.lot_size > 0 && (
          <span style={{ color: 'var(--k-ink-6)', fontSize: 11 }}> ({p.qty / p.lot_size}L)</span>
        )}
      </td>
      <td role="cell" data-field="entry" data-label="Entry" style={num} title="Average fill premium per unit; the bracket is the fill against the intended entry (red = paid more than intended)">
        {fmtPx(m.entry)}
        {m.slippagePct != null && Math.abs(m.slippagePct) >= 0.05 && (
          <span style={{ color: m.slippagePct > 0 ? k.red : k.green, fontSize: 10, marginLeft: 4 }}>
            ({fmtPct(m.slippagePct, 1, true)})
          </span>
        )}
      </td>
      <td role="cell" data-field="ltp" data-label="LTP" style={num} title="Last traded premium per unit">{fmtPx(m.ltp)}</td>
      <td role="cell" data-field="stop" data-label="SL / TSL" style={num} title={m.stopKind === 'TSL' ? 'Trailing stop: the stop has moved since entry' : 'Stop set at entry (SL)'}>
        {fmtPx(m.stop)}
        {m.stopKind && <span style={{ color: k.dim, fontSize: 9, marginLeft: 4 }}>{m.stopKind}</span>}
      </td>
      <td role="cell" data-field="pnl" data-label="P&L" style={{ ...num, color: m.pnlInr == null ? undefined : pnlColor(m.pnlInr) }} title="Open profit against the average fill, rupees, before costs">
        {fmtPnl(m.pnlInr)}
        {m.pnlPct != null && (
          <span style={{ fontSize: 10, marginLeft: 4 }}>({fmtPct(m.pnlPct, 1, true)})</span>
        )}
      </td>
      <td role="cell" data-field="risk" data-label="Risk" style={num} title="Rupees lost if the entry stop is honoured">{fmtMoney(m.riskInr)}</td>
      <td role="cell" data-field="capital" data-label="Capital" style={num} title="Premium paid for the position">{fmtMoney(m.capitalInr)}</td>
      <td role="cell" data-field="health" data-label="Health (reds)" data-health={(p.current_red_count || 0) >= (p.exit_threshold || 1) ? 'exit' : 'watch'} style={{ padding: '8px 10px', fontSize: 10, color: (p.current_red_count || 0) >= (p.exit_threshold || 1) ? k.red : k.dim }}>
        {(p.current_red_count ?? 0)}/{p.exit_threshold ?? 1} red
        {(p.current_red_count != null && p.exit_threshold) && (
          <div style={{width: 40, height: 6, background: '#222', borderRadius: 3, display: 'inline-block', marginLeft: 4, verticalAlign: 'middle'}}>
            <div style={{width: `${Math.min(100, ((p.current_red_count||0) / (p.exit_threshold||1)) * 100)}%`, height: '100%', background: (p.current_red_count||0) >= (p.exit_threshold||1) ? '#f44' : '#4a4'}} />
          </div>
        )}
      </td>
      <td role="cell" data-field="age" data-label="Age" style={{ padding: '8px 10px', color: 'var(--k-ink-6)', fontSize: 11 }}>
        {age !== null ? (age < 60 ? `${age}m` : `${Math.floor(age / 60)}h${age % 60}m`) : '—'}
      </td>
      <td role="cell" data-field="actions" data-label="Actions" style={{ padding: '8px 10px' }}>
        {confirm ? (
          <span>
            <button className="su-engine-confirm"
              onClick={() => { onClose(p.symbol); setConfirm(false); }}
              style={{ fontSize: 11, padding: '2px 8px', marginRight: 4, background: k.red, color: 'var(--k-bg)', border: 'none', borderRadius: 4, cursor: 'pointer' }}
            >
              Confirm
            </button>
            <button
              onClick={() => setConfirm(false)}
              style={{ fontSize: 11, padding: '2px 8px', background: 'var(--k-hairline-3)', border: 'none', borderRadius: 4, cursor: 'pointer' }}
            >
              Cancel
            </button>
          </span>
        ) : (
          <button
            onClick={() => setConfirm(true)}
            style={{ fontSize: 11, padding: '2px 8px', background: 'transparent', border: `1px solid ${k.border}`, borderRadius: 4, cursor: 'pointer', color: 'var(--k-ink-4)' }}
          >
            Remove
          </button>
        )}
      </td>
    </tr>
  );
}

// ─── Pane ─────────────────────────────────────────────────────────────────────

export function EnginePositionsPane() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const { data, isLoading, isError, error, isFetching, refetch } = useEngineOpenPositions();
  // The today's endpoint retains ongoing positions from prior sessions.
  // No unrestricted signal journal is needed for the positions pane.
  const { data: signalsData } = useEngineSignals(true);
  const close = useCloseEnginePosition();

  const denied=studio&&isError&&[401,403].includes((error as {status?:number}|null)?.status??0);
  const unavailable=studio&&(isError||(!isLoading&&!Array.isArray(data?.positions)));
  const positions = denied||studio&&!Array.isArray(data?.positions)?[]:data?.positions??[];
  // One batched LTP read for every held contract (not one request per row).
  const quoteKeys = positions.filter((p) => p.symbol).map((p) => `${p.exchange}:${p.symbol}`);
  const { data: quotes } = useKiteLtp(quoteKeys, quoteKeys.length > 0);

  return (
    <div className="su-engine-protection" role="region" aria-label="Engine positions" style={{ padding: '16px 20px' }}>
      <div className="su-engine-protection-heading" style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14 }}>
        <span style={{ fontWeight: 600, fontSize: 14, color: k.text }}>Engine Positions</span>
        {positions.length > 0 && (
          <span style={{
            background: 'var(--k-blue-deep)', color: 'var(--k-on-accent)', borderRadius: 12,
            padding: '1px 8px', fontSize: 11, fontWeight: 600,
          }}>
            {positions.length}
          </span>
        )}
      </div>

      {unavailable&&<ArcReadState label="Engine positions" error={error} retry={refetch} busy={isFetching} detail={positions.length?'Showing saved records. Latest status unavailable.':undefined}/>}

      {isLoading && (
        <div style={{ color: 'var(--k-ink-6)', fontSize: 13, padding: '24px 0', textAlign: 'center' }}>
          Loading…
        </div>
      )}

      {!isLoading && positions.length === 0 && !unavailable && (
        <div style={{ color: 'var(--k-faint)', fontSize: 13, padding: '24px 0', textAlign: 'center' }}>
          No engine positions tracked
        </div>
      )}

      {positions.length > 0 && (
        <div className="su-engine-protection-table" role="region" aria-label="Engine protection table" tabIndex={0} style={{ overflowX: 'auto' }}>
          <table role="table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead role="rowgroup">
              <tr role="row" style={{ borderBottom: `2px solid ${k.border}`, color: 'var(--k-ink-6)', fontSize: 11 }}>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 500 }}>Symbol</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 500 }}>Vehicle</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 500 }}>Direction</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.qty}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.entry}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.ltp}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.sl} / {LABELS.tsl}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.pnl}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.risk}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 500 }}>{LABELS.capital}</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 500 }}>Health (reds)</th>
                <th role="columnheader" style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 500 }}>Age</th>
                <th role="columnheader" style={{ padding: '6px 10px', fontWeight: 500 }} />
              </tr>
            </thead>
            <tbody role="rowgroup">
              {positions.map((p) => (
                <PositionRow
                  key={p.symbol}
                  p={p}
                  ltp={Number(quotes?.[`${p.exchange}:${p.symbol}`]?.last_price) || null}
                  onClose={(sym) => close.mutate(sym)}
                  signalsData={signalsData}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {close.isError && (
        <div style={{ color: k.red, fontSize: 12, marginTop: 8 }}>
          Failed to remove position: {String(close.error)}
        </div>
      )}

      <StudioDisclosure label="Position rules" currentContents><div className="su-engine-rules" style={{ fontSize: 9, color: 'var(--k-ink-6)', padding: '6px 10px', borderTop: `1px solid ${k.border}`, marginTop: 4 }}>
        Entry = 3 green lines + fresh arrow. Exit = your chosen red counter (1/2/3 or 3+signal). Live bars + X/Y = current reds vs your entry-time threshold. Trail ratchets tighter on the innermost still-green ST.
      </div></StudioDisclosure>
    </div>
  );
}
