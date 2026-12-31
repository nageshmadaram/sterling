import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteStatus } from '../../../hooks/useKite';
import { useIsSimulation } from '../../../store/useViewStore';
import { useOrderWindowStore } from '../../../store/useOrderWindowStore';
import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import './NiftyRegimeBoard.css';

export type SignalStatus = 'ACTIVE' | 'TARGET_HIT' | 'STOP_HIT' | 'EOD_EXIT' | 'BASELINE_REF';

export type SignalRow = {
  id: string;
  session_date: string;
  signal_time: string;
  symbol: string;
  display_contract: string;
  underlying: string;
  strike: number;
  side: 'CE' | 'PE';
  action: 'BUY';
  expiry: string;
  lot_size: number;
  entry_price: number;
  current_price: number;
  points_diff: number;
  points_pct: number;
  pnl_per_lot_inr: number;
  stop_loss: number;
  target: number;
  exit_price: number | null;
  exit_time: string | null;
  status: SignalStatus;
  spot_at_entry: number;
  spot_current: number;
  feasibility_score: number;
  setup_name: string;
  pdf_concepts: string[];
  reason: string;
  data_source: string;
  historical: boolean;
  order_eligible: boolean;
};

export type SessionSummary = {
  date: string;
  count: number;
  label: string;
};

export type SignalsFeedPayload = {
  source: string;
  market_open: boolean;
  as_of: string;
  total_signals: number;
  active_count: number;
  closed_count: number;
  wins: number;
  losses: number;
  net_points: number;
  sessions: SessionSummary[];
  signals: SignalRow[];
  rules_summary: {
    style: string;
    stop_loss_pct: number;
    target_pct: number;
    entry_window: string;
    eod_exit: string;
    pdf_filters: string;
  };
  read_only: boolean;
  auto_execution: boolean;
  disclaimer: string;
};

const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function formatShortDate(iso: string): string {
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const monthIdx = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  if (!Number.isFinite(monthIdx) || monthIdx < 0 || monthIdx > 11 || !Number.isFinite(day)) return iso;
  return `${day} ${SHORT_MONTHS[monthIdx]}`;
}

function fmtPrice(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return '—';
  return `₹${n.toFixed(2)}`;
}

function fmtSignedPts(n: number): string {
  if (!Number.isFinite(n)) return '0.00';
  if (n > 0) return `+${n.toFixed(2)}`;
  if (n < 0) return `−${Math.abs(n).toFixed(2)}`;
  return '0.00';
}

function fmtInrSigned(n: number): string {
  if (!Number.isFinite(n)) return '₹0';
  const sign = n > 0 ? '+' : n < 0 ? '−' : '';
  return `${sign}₹${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

function levelPct(from: number, level: number): number | undefined {
  if (!Number.isFinite(from) || from <= 0 || !Number.isFinite(level) || level <= 0) return undefined;
  return Number((((level - from) / from) * 100).toFixed(1));
}

function statusMeta(status: SignalStatus): { label: string; className: string } {
  switch (status) {
    case 'ACTIVE':
      return { label: 'ACTIVE', className: 'nr-status nr-status--active' };
    case 'TARGET_HIT':
      return { label: 'TARGET', className: 'nr-status nr-status--target' };
    case 'STOP_HIT':
      return { label: 'STOPPED', className: 'nr-status nr-status--stop' };
    case 'EOD_EXIT':
      return { label: 'EOD', className: 'nr-status nr-status--eod' };
    case 'BASELINE_REF':
    default:
      return { label: 'WATCH', className: 'nr-status nr-status--watch' };
  }
}

function buyDisabledReason(row: SignalRow): string {
  if (row.order_eligible && !row.historical && row.status === 'ACTIVE') return '';
  if (row.status === 'BASELINE_REF') {
    return '30 Dec 2026 PDF baseline watch setup — connect live Kite during market hours to trade active contracts.';
  }
  if (row.historical) {
    return 'Historical replay signal — view only.';
  }
  if (row.status !== 'ACTIVE') {
    return 'Signal is already closed.';
  }
  return 'Order ticket disabled for non-eligible contract.';
}

/**
 * Single-table Nifty 50 option-buying signal desk grounded in the 20-concept PDF guide.
 * Shows live Kite signals when connected during market hours, or real multi-day archive
 * history + 30 Dec 2026 PDF baseline watch setups when closed/offline.
 * Strictly manual order ticket handoff — never places automatic orders.
 */
export function NiftyRegimeBoard() {
  const [selectedSession, setSelectedSession] = useState<string>('all');
  const isSimulation = useIsSimulation();
  const kiteStatus = useKiteStatus();
  const openOrderWindow = useOrderWindowStore((s) => s.openOrderWindow);

  const liveAccountId =
    !isSimulation && kiteStatus.data?.connected === true && kiteStatus.data?.account_id
      ? kiteStatus.data.account_id
      : '';

  const feedQuery = useQuery<SignalsFeedPayload>({
    queryKey: ['nifty-regime-signals', selectedSession, liveAccountId],
    retry: false,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => {
      const qs = new URLSearchParams();
      if (selectedSession && selectedSession !== 'all') qs.set('session_date', selectedSession);
      if (liveAccountId) qs.set('account_id', liveAccountId);
      return api.get<SignalsFeedPayload>(`/api/v1/nifty-regime/signals${qs.toString() ? `?${qs}` : ''}`, { signal });
    },
  });

  const feed = feedQuery.data;
  const isLiveSource = feed?.source === 'live_kite';
  const rows = feed?.signals ?? [];

  const handleBuy = (row: SignalRow) => {
    if (!row.order_eligible || row.historical || row.status !== 'ACTIVE') return;
    openOrderWindow({
      symbol: row.symbol,
      exchange: 'NFO',
      initialSide: 'BUY',
      initialQty: row.lot_size,
      lotSize: row.lot_size,
      lastPrice: row.current_price,
      tag: 'NIFTY_REGIME',
      fromSignal: true,
      planStop: row.stop_loss,
      initialSlPct: levelPct(row.entry_price, row.stop_loss),
      initialTgtPct: levelPct(row.entry_price, row.target),
    });
  };

  const netTone =
    (feed?.net_points ?? 0) > 0 ? 'nr-pos' : (feed?.net_points ?? 0) < 0 ? 'nr-neg' : 'nr-flat';

  return (
    <section className="nifty-regime-board" aria-label="Nifty Signals desk">
      <header className="nr-header">
        <div className="nr-header-top">
          <div className="nr-title-row">
            <span className="nr-title">Nifty Signals</span>
            {feed && (
              <span className={`nr-badge ${isLiveSource ? 'nr-badge--live' : 'nr-badge--archive'}`}>
                {isLiveSource ? 'LIVE KITE' : 'ARCHIVE REPLAY'}
              </span>
            )}
            {feed && !feed.market_open && (
              <span className="nr-badge">Market Closed</span>
            )}
          </div>
          <button
            type="button"
            className="nr-btn"
            disabled={feedQuery.isFetching}
            onClick={() => void feedQuery.refetch()}
          >
            {feedQuery.isFetching ? 'Loading…' : 'Refresh'}
          </button>
        </div>
        <div className="nr-muted">
          Feasible BUY CE / BUY PE setups · 2:1 R:R (−20% SL / +40% Target) · Previous sessions included
        </div>
      </header>

      {feed && feed.sessions.length > 0 && (
        <div className="nr-session-bar" role="group" aria-label="Filter by session date">
          <button
            type="button"
            className="nr-chip"
            aria-pressed={selectedSession === 'all'}
            onClick={() => setSelectedSession('all')}
          >
            All
          </button>
          {feed.sessions.map((s) => (
            <button
              key={s.date}
              type="button"
              className="nr-chip"
              aria-pressed={selectedSession === s.date}
              title={`${s.date} (${s.count} signals)`}
              onClick={() => setSelectedSession(s.date)}
            >
              {formatShortDate(s.date)}
            </button>
          ))}
        </div>
      )}

      {feed && (
        <div className="nr-stats" aria-label="Signal summary">
          <div className="nr-stat">
            <span className="nr-stat-label">Signals</span>
            <span className="nr-stat-value">{feed.total_signals}</span>
          </div>
          <div className="nr-stat">
            <span className="nr-stat-label">W / L</span>
            <span className="nr-stat-value">{feed.wins}W / {feed.losses}L</span>
          </div>
          <div className="nr-stat">
            <span className="nr-stat-label">Net Pts</span>
            <span className={`nr-stat-value ${netTone}`}>{fmtSignedPts(feed.net_points)}</span>
          </div>
          <div className="nr-stat">
            <span className="nr-stat-label">Active</span>
            <span className="nr-stat-value">{feed.active_count}</span>
          </div>
        </div>
      )}

      {feedQuery.isLoading && (
        <div className="nr-muted nr-state" role="status">Loading Nifty signals…</div>
      )}

      {feedQuery.isError && (
        <div className="nr-alert nr-state" role="alert">
          Unable to load Nifty signals: {feedQuery.error instanceof Error ? feedQuery.error.message : 'Request failed'}
        </div>
      )}

      {feed && !feedQuery.isLoading && rows.length === 0 && (
        <div className="nr-muted nr-state" role="status">
          No signals matched this session filter.
        </div>
      )}

      {feed && rows.length > 0 && (
        <div className="nr-table-card">
          <div className="nr-table-wrap">
            <table className="nr-table" aria-label="Nifty option buying signals">
              <thead>
                <tr>
                  <th>Contract</th>
                  <th>Entry</th>
                  <th>Current (Δ)</th>
                  <th>SL / Target</th>
                  <th>Status</th>
                  <th>Buy</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const st = statusMeta(row.status);
                  const canBuy = row.order_eligible === true && !row.historical && row.status === 'ACTIVE';
                  const deltaClass =
                    row.points_diff > 0 ? 'nr-pos' : row.points_diff < 0 ? 'nr-neg' : 'nr-flat';
                  const disabledHint = buyDisabledReason(row);

                  return (
                    <tr key={row.id} className={canBuy ? 'nr-row--active' : undefined}>
                      <td className="nr-col-contract">
                        <div className="nr-contract-top">
                          <div className="nr-contract-id">
                            <span className="nr-contract-name">{row.display_contract}</span>
                            <span className={`nr-side ${row.side === 'CE' ? 'nr-side--ce' : 'nr-side--pe'}`}>
                              BUY {row.side}
                            </span>
                          </div>
                          <span className={`${st.className} nr-status--mobile`}>{st.label}</span>
                        </div>
                        <div className="nr-contract-meta">
                          {formatShortDate(row.session_date)} · {row.signal_time}
                          {row.exit_time ? ` → ${row.exit_time}` : ''}
                        </div>
                        <div className="nr-contract-reason">{row.reason}</div>
                        {row.pdf_concepts.length > 0 && (
                          <div className="nr-concepts">
                            {row.pdf_concepts.slice(0, 4).map((c) => (
                              <span key={c} className="nr-concept-chip">{c}</span>
                            ))}
                          </div>
                        )}
                      </td>

                      <td className="nr-num nr-col-entry" data-label="Entry">
                        <div className="nr-price-main">{fmtPrice(row.entry_price)}</div>
                        <div className="nr-sub">Spot {row.spot_at_entry.toFixed(0)}</div>
                      </td>

                      <td className="nr-num nr-col-current" data-label="Current (Δ)">
                        <div className={`nr-price-main nr-delta-pair ${deltaClass}`}>
                          <span>{fmtPrice(row.current_price)}</span>{' '}
                          <span className="nr-delta-bracket">({fmtSignedPts(row.points_diff)})</span>
                        </div>
                        <div className={`nr-sub ${deltaClass}`}>
                          {row.status === 'BASELINE_REF'
                            ? 'Watch ref'
                            : `${fmtInrSigned(row.pnl_per_lot_inr)} / lot`}
                        </div>
                      </td>

                      <td className="nr-num nr-col-sl" data-label="SL / Target">
                        <div className="nr-sl-line">
                          <span className="nr-neg">{fmtPrice(row.stop_loss)}</span>
                          <span className="nr-flat"> / </span>
                          <span className="nr-pos">{fmtPrice(row.target)}</span>
                        </div>
                        <div className="nr-sub">Lot {row.lot_size}</div>
                      </td>

                      <td className="nr-col-status">
                        <span className={st.className}>{st.label}</span>
                      </td>

                      <td className="nr-col-action">
                        <button
                          type="button"
                          className={`nr-buy-btn ${canBuy ? 'nr-buy-btn--ready' : ''}`}
                          disabled={!canBuy}
                          title={canBuy ? `Open manual BUY ticket for ${row.symbol}` : disabledHint}
                          aria-label={canBuy ? `Buy ${row.display_contract}` : `Buy disabled for ${row.display_contract}`}
                          onClick={() => handleBuy(row)}
                        >
                          Buy
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {feed && (
        <footer className="nr-footer">
          <details className="nr-rules">
            <summary>Signal rules (PDF logic)</summary>
            <div className="nr-rules-body">
              <div><strong>Style:</strong> {feed.rules_summary.style}</div>
              <div>
                <strong>Risk / Reward:</strong> −{feed.rules_summary.stop_loss_pct}% SL · +{feed.rules_summary.target_pct}% Target
              </div>
              <div>
                <strong>Timing:</strong> Entry {feed.rules_summary.entry_window} · Exit {feed.rules_summary.eod_exit}
              </div>
              <div><strong>Filters:</strong> {feed.rules_summary.pdf_filters}</div>
            </div>
          </details>
          <div className="nr-disclaimer">{feed.disclaimer}</div>
        </footer>
      )}
    </section>
  );
}

export function NiftyRegimeSettingsPanel() {
  return (
    <PanelCard>
      <PanelSectionHeading
        title="Nifty Signals"
        description="Single-table option-buying signals (BUY CE / BUY PE, 2:1 R:R) with multi-day history and manual Sterling order ticket handoff."
      />
      <NiftyRegimeBoard />
      <ConfigNote>
        Manual confirmation only — clicking Buy opens Sterling&apos;s order ticket when a live Kite contract is active during market hours. Never auto-executes.
      </ConfigNote>
    </PanelCard>
  );
}
