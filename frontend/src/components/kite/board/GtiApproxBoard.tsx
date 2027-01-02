import { istDay } from './TodaySignalPriority';
import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteStatus } from '../../../hooks/useKite';
import { useIsSimulation } from '../../../store/useViewStore';

type Signal = {
  signal: string;
  side: 'CE' | 'PE';
  zone: string;
  entry: number;
  stop: number;
  target: number;
  index_risk: number;
  signal_at: string;
  status: string;
  exit_reason?: string;
  exit_price?: number;
  index_r?: number;
};
type Snapshot = {
  volume_source: string;
  volume_basis: string;
  as_of: string;
  session: {
    date: string;
    atr: number | null;
    compression_count: number;
    fake_breakout_risk: boolean;
    bias: number;
    no_trade: boolean;
    zones: Record<string, [number, number] | null>;
    signals: Signal[];
    reference: [number, number, number] | null;
    skipped: number;
  };
};
type Catalog = { captured_at: string; count: number; catalog_sha256: string };
type OptionRow = {
  signal_at: string;
  zone: string;
  status: string;
  reason?: string;
  contract?: { symbol: string; strike: number; side: string; expiry: string; lot_size: number };
  result?: {
    entry_premium: number;
    premium_stop: number;
    exit_premium: number;
    exit_reason: string;
    gross_pnl: number;
    net_pnl: number;
    quantity: number;
  } | null;
};
type OptionSnapshot = Snapshot & {
  option_research: {
    rows: OptionRow[];
    modeled_count: number;
    unavailable_count: number;
    complete_net_pnl: number | null;
    modeled_subset_net_pnl: number | null;
  };
};

const today = () => istDay(new Date());
const fmt = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : n.toFixed(2));
const shortTime = (raw: string) => {
  const m = raw.match(/(\d{2}:\d{2})/);
  return m ? m[1] : raw;
};

/** Unified, edge-to-edge GTI-Approx research signals feed matching Sterling's compact card system. */
export function GtiApproxBoard() {
  const [date, setDate] = useState(today);
  const [interval, setInterval] = useState(5);
  const [fees, setFees] = useState('');
  const [slippage, setSlippage] = useState('');
  const broker = useKiteStatus();
  const simulation = useIsSimulation();
  const account = (broker.data as { account_id?: string } | undefined)?.account_id;
  const enabled = !!account && broker.data?.connected === true && !simulation && !!date;
  const query = useQuery<Snapshot>({
    queryKey: ['gti-approx', account, date, interval],
    enabled,
    retry: false,
    gcTime: 0,
    staleTime: 60000,
    refetchOnWindowFocus: false,
    refetchInterval: date === today() ? 300000 : false,
    refetchIntervalInBackground: false,
    queryFn: ({ signal }) => {
      if (!enabled || !account) throw new Error('Active Kite account required');
      const qs = new URLSearchParams({ account_id: account, session_date: date, interval: String(interval) });
      return api.get<Snapshot>('/api/v1/gti-approx/signals?' + qs, { signal });
    },
  });
  const capture = useMutation<Catalog, Error, string>({
    mutationFn: (id) => api.post<Catalog>('/api/v1/gti-approx/catalog?' + new URLSearchParams({ account_id: id })),
  });
  const costsValid =
    fees.trim() !== '' &&
    slippage.trim() !== '' &&
    Number.isFinite(Number(fees)) &&
    Number.isFinite(Number(slippage)) &&
    Number(fees) >= 0 &&
    Number(fees) <= 10000 &&
    Number(slippage) >= 0 &&
    Number(slippage) <= 100;
  const options = useQuery<OptionSnapshot>({
    queryKey: ['gti-approx-options', account, date, interval, fees, slippage],
    enabled: false,
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) => {
      if (!enabled || !account || !costsValid) throw new Error('Kite account and explicit costs required');
      const qs = new URLSearchParams({
        account_id: account,
        session_date: date,
        interval: String(interval),
        fees,
        slippage,
      });
      return api.get<OptionSnapshot>('/api/v1/gti-approx/option-research?' + qs, { signal });
    },
  });
  const research = enabled && costsValid && !options.isError && !options.isFetching ? options.data?.option_research : undefined;
  const data = enabled && !query.isError ? query.data : undefined;
  const s = data?.session;

  return (
    <section
      className="gti-approx-board"
      aria-label="GTI-Approx research signals"
      style={{
        height: '100%',
        overflow: 'auto',
        padding: '6px 4px 16px',
        display: 'flex',
        flexDirection: 'column',
        gap: 10,
        boxSizing: 'border-box',
      }}
    >
      {/* Compact single toolbar */}
      <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
          <strong style={{ fontSize: 13 }}>GTI-Approx</strong>
          <small style={{ fontSize: 10.5, opacity: 0.65 }}>Research only</small>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <input aria-label="Date" type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} style={{ height: 30, fontSize: 11.5 }} />
          <select aria-label="Timeframe" value={interval} onChange={(e) => setInterval(Number(e.target.value))} style={{ height: 30, fontSize: 11.5 }}>
            <option value={3}>3m</option>
            <option value={5}>5m</option>
          </select>
          <button type="button" disabled={!enabled || query.isFetching} onClick={() => void query.refetch()}>
            Refresh
          </button>
        </div>
      </header>

      {!enabled && (
        <div style={{ padding: '20px 14px', textAlign: 'center', border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12 }}>
          <strong style={{ display: 'block', fontSize: 13, marginBottom: 4 }}>Kite not connected</strong>
          <small style={{ opacity: 0.72 }}>Connect a real Kite account to load confirmed candles.</small>
        </div>
      )}
      {enabled && query.isFetching && <p role="status" style={{ margin: 0, fontSize: 11.5, opacity: 0.7 }}>Loading confirmed market data…</p>}
      {enabled && query.isError && (
        <p role="alert" style={{ margin: 0, fontSize: 11.5 }}>
          Research data unavailable: {query.error instanceof Error ? query.error.message : 'Broker history incomplete'}
        </p>
      )}

      {s && data && (
        <>
          {/* Compact session summary pill strip */}
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px 8px', fontSize: 11, color: 'var(--k-dim, #64748b)', padding: '6px 10px', border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 10 }}>
            <strong style={{ color: 'var(--k-text, #111827)' }}>
              {s.no_trade ? 'NO TRADE' : `COMPRESSION D${s.compression_count}`}
            </strong>
            <span>·</span>
            <span>{s.bias === 1 ? 'BUY bias' : s.bias === -1 ? 'SELL bias' : 'Neutral'}</span>
            {s.fake_breakout_risk && (
              <>
                <span>·</span>
                <span style={{ color: '#b45309', fontWeight: 600 }}>Fake-breakout risk</span>
              </>
            )}
            <span>·</span>
            <span>ATR {fmt(s.atr)}</span>
          </div>

          {/* Unified signal feed list */}
          {s.signals.length === 0 ? (
            <p style={{ margin: '8px 0', fontSize: 12, opacity: 0.72, textAlign: 'center' }}>
              No qualifying index signals on this session.
            </p>
          ) : (
            <div className="gti-signal-list" style={{ borderTop: '1px solid var(--k-border, rgba(15,23,42,.1))', borderBottom: '1px solid var(--k-border, rgba(15,23,42,.1))', background: 'var(--k-bg, #fff)' }}>
              {s.signals.map((x, idx) => {
                const isCe = x.side === 'CE';
                return (
                  <details
                    key={x.signal_at + '-' + x.zone}
                    style={{
                      borderTop: idx === 0 ? 0 : '1px solid var(--k-border, rgba(15,23,42,.08))',
                      padding: '10px 12px',
                    }}
                  >
                    <summary data-pull-surface="true" style={{ listStyle: 'none', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: 4 }}>
                      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 10 }}>
                        <strong style={{ fontSize: 13.5, letterSpacing: '-0.015em' }}>NIFTY · {x.side}</strong>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, whiteSpace: 'nowrap' }}>
                          <span
                            style={{
                              fontSize: 8.5,
                              fontWeight: 700,
                              letterSpacing: '0.045em',
                              textTransform: 'uppercase',
                              padding: '2px 4px',
                              borderRadius: 3,
                              lineHeight: 1,
                              color: x.exit_price != null ? ((x.index_r ?? 0) > 0 ? '#15803d' : '#b91c1c') : 'var(--k-dim, #64748b)',
                              background: x.exit_price != null ? ((x.index_r ?? 0) > 0 ? 'rgba(21,128,61,0.1)' : 'rgba(185,28,28,0.1)') : 'rgba(100,116,139,0.12)',
                            }}
                            title={x.exit_price != null ? 'Realised index exit price' : 'Signal index entry price'}
                          >
                            {x.exit_price != null ? 'EXIT' : 'ENTRY'}
                          </span>
                          <strong style={{ fontSize: 12.5, fontVariantNumeric: 'tabular-nums' }}>
                            {fmt(x.exit_price != null ? x.exit_price : x.entry)}
                          </strong>
                        </span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, fontSize: 11, color: 'var(--k-dim, #64748b)' }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, minWidth: 0, overflow: 'hidden', whiteSpace: 'nowrap' }}>
                          <span style={{ padding: '2px 5px', borderRadius: 4, fontSize: 9, fontWeight: 700, color: isCe ? '#15803d' : '#3730a3', background: isCe ? 'rgba(21,128,61,0.12)' : 'rgba(67,56,202,0.1)' }}>
                            {x.side}
                          </span>
                          <span>{shortTime(x.signal_at)}</span>
                          <span>·</span>
                          <span>In {fmt(x.entry)}</span>
                        </span>
                        <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>{x.status}</span>
                      </div>
                      <div style={{ fontSize: 10.5, color: 'var(--k-dim, #94a3b8)', fontVariantNumeric: 'tabular-nums' }}>
                        SL {fmt(x.stop)} · TGT {fmt(x.target)} · {x.zone}
                      </div>
                    </summary>
                    {/* Strategy-specific expanded drawer */}
                    <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px dashed var(--k-border, rgba(15,23,42,.12))', display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 8, fontSize: 11.5, fontVariantNumeric: 'tabular-nums' }}>
                      <div><small style={{ display: 'block', fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Index entry</small><strong>{fmt(x.entry)}</strong></div>
                      <div><small style={{ display: 'block', fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Index SL</small><strong>{fmt(x.stop)}</strong></div>
                      <div><small style={{ display: 'block', fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Index target</small><strong>{fmt(x.target)}</strong></div>
                      {x.exit_reason && (
                        <div style={{ gridColumn: '1 / -1', fontSize: 11, opacity: 0.85 }}>
                          {x.exit_reason} · {fmt(x.exit_price)} · {fmt(x.index_r)}R (index only)
                        </div>
                      )}
                    </div>
                  </details>
                );
              })}
            </div>
          )}

          {/* Strategy-specific session zones & research controls kept tucked cleanly below */}
          <details style={{ border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12, padding: '8px 12px', fontSize: 11.5 }}>
            <summary style={{ cursor: 'pointer', fontWeight: 600 }}>Session zones &amp; volume</summary>
            <div style={{ marginTop: 8, display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
              {Object.entries(s.zones).map(([name, z]) => (
                <div key={name}>
                  <small style={{ display: 'block', opacity: 0.65 }}>{name.replaceAll('_', ' ')}</small>
                  <strong>{z ? `${fmt(z[0])} – ${fmt(z[1])}` : 'Unavailable'}</strong>
                </div>
              ))}
            </div>
            <div style={{ marginTop: 8, opacity: 0.72 }}>
              Reference: {s.reference ? `${fmt(s.reference[2])} – ${fmt(s.reference[1])}` : 'Waiting'} · Skipped {s.skipped}
            </div>
            <small style={{ display: 'block', marginTop: 4, opacity: 0.62 }}>
              Volume: {data.volume_source} (single futures contract proxy; not continuous) · As of {data.as_of}
            </small>
          </details>
        </>
      )}

      {/* Modeled option research & catalog capture tucked cleanly */}
      <details style={{ border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12, padding: '8px 12px', fontSize: 11.5 }}>
        <summary style={{ cursor: 'pointer', fontWeight: 600 }}>Option research &amp; catalog</summary>
        <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <button type="button" disabled={!enabled || date !== today() || capture.isPending} onClick={() => account && capture.mutate(account)}>
              Capture today's contract catalog
            </button>
            {enabled && date === today() && capture.variables === account && capture.data && (
              <small>Captured {capture.data.captured_at} · {capture.data.count} contracts</small>
            )}
            {enabled && date === today() && capture.variables === account && capture.isError && (
              <small role="alert">{capture.error.message}</small>
            )}
          </div>
          <small style={{ opacity: 0.65 }}>Capture before signals (before 11:20 IST). Missing or expired contract evidence blocks option P&amp;L.</small>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <label>Fees / round trip (₹) <input type="number" min="0" max="10000" step="0.01" value={fees} onChange={(e) => setFees(e.target.value)} style={{ width: 84 }} /></label>
            <label>Slippage / side (pts) <input type="number" min="0" max="100" step="0.05" value={slippage} onChange={(e) => setSlippage(e.target.value)} style={{ width: 80 }} /></label>
            <button type="button" disabled={!enabled || !costsValid || options.isFetching} onClick={() => void options.refetch()}>
              Evaluate options
            </button>
          </div>
          {enabled && options.isFetching && <p role="status">Evaluating actual option candles…</p>}
          {enabled && costsValid && options.isError && <p role="alert">{options.error.message}</p>}
        </div>
      </details>

      {research && (
        <section aria-label="Modeled option research" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontSize: 12 }}>
            <strong>Modeled option P&amp;L · not fills</strong>
            <small>{research.modeled_count} modeled · {research.unavailable_count} unavailable</small>
          </div>
          <div style={{ fontSize: 11.5 }}>
            Complete session net: <strong>{research.complete_net_pnl === null ? 'Unavailable' : '₹' + fmt(research.complete_net_pnl)}</strong>
          </div>
          {research.complete_net_pnl === null && research.modeled_subset_net_pnl !== null && (
            <small>Modeled subset only: ₹{fmt(research.modeled_subset_net_pnl)}</small>
          )}
          <div style={{ border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12, overflow: 'hidden' }}>
            {research.rows.map((row, idx) => (
              <details
                key={row.signal_at + '-' + row.zone}
                style={{ borderTop: idx === 0 ? 0 : '1px solid var(--k-border, rgba(15,23,42,.08))', padding: '10px 12px' }}
              >
                <summary style={{ cursor: 'pointer', listStyle: 'none', display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <strong>{row.contract?.symbol ?? 'Contract unavailable'}</strong>
                  <span style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase' }}>{row.status}</span>
                </summary>
                <small style={{ display: 'block', marginTop: 4 }}>{row.signal_at} · {row.contract?.expiry ?? row.zone}</small>
                {row.result ? (
                  <div style={{ marginTop: 6, fontSize: 11.5, fontVariantNumeric: 'tabular-nums' }}>
                    Entry {fmt(row.result.entry_premium)} · SL {fmt(row.result.premium_stop)} · Exit {fmt(row.result.exit_premium)} · {row.result.exit_reason} · Net ₹{fmt(row.result.net_pnl)} ({row.result.quantity} qty)
                  </div>
                ) : (
                  <p style={{ margin: '6px 0 0', fontSize: 11.5 }}>{row.reason ?? 'No verified premium data'}</p>
                )}
              </details>
            ))}
          </div>
        </section>
      )}
    </section>
  );
}
