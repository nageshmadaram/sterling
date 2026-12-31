import { useEffect, useMemo, useRef, useState } from 'react';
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
const FULL_MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

function formatDateLabel(iso: string, todayIso: string): string {
  if (iso === todayIso) return 'Today';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const monthIdx = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  if (!Number.isFinite(monthIdx) || monthIdx < 0 || monthIdx > 11 || !Number.isFinite(day)) return iso;
  return `${day} ${SHORT_MONTHS[monthIdx]} ${parts[0]}`;
}

function formatGroupHeading(iso: string, todayIso: string): string {
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const monthIdx = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  const full =
    Number.isFinite(monthIdx) && monthIdx >= 0 && monthIdx <= 11 && Number.isFinite(day)
      ? `${day} ${SHORT_MONTHS[monthIdx]} ${parts[0]}`
      : iso;
  return iso === todayIso ? `Today · ${full}` : full;
}

function resolveTodayIso(asOf?: string): string {
  if (asOf && /^\d{4}-\d{2}-\d{2}/.test(asOf)) return asOf.slice(0, 10);
  try {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function parseYearMonth(iso: string): { year: number; month: number } {
  const parts = iso.split('-');
  const y = Number(parts[0]);
  const m = Number(parts[1]) - 1;
  if (Number.isFinite(y) && Number.isFinite(m) && m >= 0 && m <= 11) {
    return { year: y, month: m };
  }
  const now = new Date();
  return { year: now.getFullYear(), month: now.getMonth() };
}

function toIsoDate(year: number, month: number, day: number): string {
  return `${String(year).padStart(4, '0')}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function compactTime(raw: string): string {
  return raw.replace(/\s*IST\b/i, '').trim();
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
    default:
      return { label: 'EOD', className: 'nr-status nr-status--eod' };
  }
}

function buyDisabledReason(row: SignalRow): string {
  if (row.order_eligible && !row.historical && row.status === 'ACTIVE') return '';
  if (row.historical) return 'Past session — view only.';
  if (row.status !== 'ACTIVE') return 'Signal is closed.';
  return 'Unavailable for live order ticket.';
}

type DateGroup = {
  date: string;
  rows: SignalRow[];
  netPoints: number;
};

function groupRowsByDate(rows: SignalRow[]): DateGroup[] {
  const map = new Map<string, SignalRow[]>();
  for (const row of rows) {
    const list = map.get(row.session_date);
    if (list) list.push(row);
    else map.set(row.session_date, [row]);
  }
  return Array.from(map.entries())
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([date, groupRows]) => {
      const netPoints = Number(groupRows.reduce((sum, r) => sum + r.points_diff, 0).toFixed(2));
      return { date, rows: groupRows, netPoints };
    });
}

function CalendarIcon() {
  return (
    <svg
      className="nr-cal-icon"
      viewBox="0 0 16 16"
      width="13"
      height="13"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="2" y="3" width="12" height="11" rx="2" />
      <line x1="2" y1="6.5" x2="14" y2="6.5" />
      <line x1="5.2" y1="1.8" x2="5.2" y2="4.2" />
      <line x1="10.8" y1="1.8" x2="10.8" y2="4.2" />
    </svg>
  );
}

/**
 * Clean, uncluttered Nifty 50 option-buying signal list.
 * Shows only real, triggered trade signals (never static WATCH/BASELINE_REF placeholders)
 * with Entry, Current (+pts)/(−pts), Stop-Loss, Target, outcome, and instant client-side
 * calendar filtering. Strictly manual Sterling order ticket handoff.
 */
export function NiftyRegimeBoard() {
  const [selectedSession, setSelectedSession] = useState<string>('all');
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [calMonth, setCalMonth] = useState<{ year: number; month: number }>(() => parseYearMonth(resolveTodayIso()));
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const isSimulation = useIsSimulation();
  const kiteStatus = useKiteStatus();
  const openOrderWindow = useOrderWindowStore((s) => s.openOrderWindow);

  const liveAccountId =
    !isSimulation && kiteStatus.data?.connected === true && kiteStatus.data?.account_id
      ? kiteStatus.data.account_id
      : '';

  const feedQuery = useQuery<SignalsFeedPayload>({
    queryKey: ['nifty-regime-signals', liveAccountId],
    retry: false,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => {
      const qs = liveAccountId ? `?account_id=${encodeURIComponent(liveAccountId)}` : '';
      return api.get<SignalsFeedPayload>(`/api/v1/nifty-regime/signals${qs}`, { signal });
    },
  });

  const feed = feedQuery.data;
  const isLiveSource = feed?.source === 'live_kite';

  // Only show real triggered signals (never static WATCH / BASELINE_REF placeholders).
  const allRows = useMemo(
    () => (feed?.signals ?? []).filter((r) => r.status !== 'BASELINE_REF'),
    [feed?.signals],
  );
  const todayIso = resolveTodayIso(feed?.as_of);

  const { sessionDates, sessionCounts } = useMemo(() => {
    const counts = new Map<string, number>();
    for (const r of allRows) {
      counts.set(r.session_date, (counts.get(r.session_date) ?? 0) + 1);
    }
    const dates = Array.from(counts.keys()).sort((a, b) => b.localeCompare(a));
    return { sessionDates: dates, sessionCounts: counts };
  }, [allRows]);

  const hasToday = sessionCounts.has(todayIso);
  const activeSession =
    selectedSession !== 'all' && sessionCounts.has(selectedSession) ? selectedSession : 'all';

  const visibleRows = useMemo(
    () => (activeSession === 'all' ? allRows : allRows.filter((r) => r.session_date === activeSession)),
    [allRows, activeSession],
  );

  const stats = useMemo(() => {
    const wins = visibleRows.filter((r) => r.points_diff > 0).length;
    const losses = visibleRows.filter((r) => r.points_diff < 0).length;
    const netPoints = Number(visibleRows.reduce((sum, r) => sum + r.points_diff, 0).toFixed(2));
    const activeCount = visibleRows.filter((r) => r.status === 'ACTIVE').length;
    return { total: visibleRows.length, wins, losses, netPoints, activeCount };
  }, [visibleRows]);

  const dateGroups = useMemo(() => groupRowsByDate(visibleRows), [visibleRows]);

  useEffect(() => {
    if (!calendarOpen) return;
    const onPointerDown = (ev: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(ev.target as Node)) {
        setCalendarOpen(false);
      }
    };
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setCalendarOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [calendarOpen]);

  const openCalendar = () => {
    if (!calendarOpen) {
      const anchor = activeSession !== 'all' ? activeSession : sessionDates[0] ?? todayIso;
      setCalMonth(parseYearMonth(anchor));
    }
    setCalendarOpen((open) => !open);
  };

  const shiftMonth = (delta: number) => {
    setCalMonth(({ year, month }) => {
      const d = new Date(year, month + delta, 1);
      return { year: d.getFullYear(), month: d.getMonth() };
    });
  };

  const selectedIndex = activeSession === 'all' ? -1 : sessionDates.indexOf(activeSession);
  const canGoPrev =
    sessionDates.length > 0 && (selectedIndex === -1 || selectedIndex < sessionDates.length - 1);
  const canGoNext = selectedIndex > 0;

  const handlePrevDate = () => {
    if (!sessionDates.length) return;
    if (selectedIndex === -1) setSelectedSession(sessionDates[0]);
    else if (selectedIndex < sessionDates.length - 1) setSelectedSession(sessionDates[selectedIndex + 1]);
    setCalendarOpen(false);
  };

  const handleNextDate = () => {
    if (selectedIndex > 0) setSelectedSession(sessionDates[selectedIndex - 1]);
    setCalendarOpen(false);
  };

  const handleSelectDate = (iso: string) => {
    setSelectedSession(iso);
    setCalendarOpen(false);
  };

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

  const calendarCells = useMemo(() => {
    const firstDow = new Date(calMonth.year, calMonth.month, 1).getDay();
    const daysInMonth = new Date(calMonth.year, calMonth.month + 1, 0).getDate();
    const cells: Array<{ key: string; day: number | null; iso: string; count: number }> = [];
    for (let i = 0; i < firstDow; i++) cells.push({ key: `pad-${i}`, day: null, iso: '', count: 0 });
    for (let d = 1; d <= daysInMonth; d++) {
      const iso = toIsoDate(calMonth.year, calMonth.month, d);
      cells.push({ key: iso, day: d, iso, count: sessionCounts.get(iso) ?? 0 });
    }
    return cells;
  }, [calMonth, sessionCounts]);

  const monthHasSignals = calendarCells.some((c) => c.count > 0);
  const netTone = stats.netPoints > 0 ? 'nr-pos' : stats.netPoints < 0 ? 'nr-neg' : 'nr-flat';
  const dateBtnText = activeSession === 'all' ? 'Pick date' : formatDateLabel(activeSession, todayIso);

  return (
    <section className="nifty-regime-board" aria-label="Nifty Signals desk">
      <header className="nr-header">
        <div className="nr-title-row">
          <span className="nr-title">Nifty Signals</span>
          {feed && (
            <span className={`nr-badge ${isLiveSource ? 'nr-badge--live' : 'nr-badge--archive'}`}>
              {isLiveSource ? 'LIVE' : 'HISTORY'}
            </span>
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
      </header>

      {feed && sessionDates.length > 0 && (
        <div className="nr-date-wrap" ref={popoverRef}>
          <nav className="nr-date-nav" aria-label="Filter signals by date">
            <div className="nr-date-quick">
              <button
                type="button"
                className="nr-chip"
                aria-pressed={activeSession === 'all'}
                onClick={() => handleSelectDate('all')}
              >
                All
              </button>
              {hasToday && (
                <button
                  type="button"
                  className="nr-chip"
                  aria-pressed={activeSession === todayIso}
                  onClick={() => handleSelectDate(todayIso)}
                >
                  Today
                </button>
              )}
            </div>

            <div className="nr-cal-control" role="group" aria-label="Navigate dates">
              <button
                type="button"
                className="nr-step-btn"
                aria-label="Previous date"
                disabled={!canGoPrev}
                onClick={handlePrevDate}
              >
                ‹
              </button>
              <button
                type="button"
                className="nr-cal-trigger"
                aria-haspopup="dialog"
                aria-expanded={calendarOpen}
                aria-label="Open calendar"
                onClick={openCalendar}
              >
                <CalendarIcon />
                <span>{dateBtnText}</span>
              </button>
              <button
                type="button"
                className="nr-step-btn"
                aria-label="Next date"
                disabled={!canGoNext}
                onClick={handleNextDate}
              >
                ›
              </button>
            </div>
          </nav>

          {calendarOpen && (
            <div className="nr-calendar" role="dialog" aria-label="Select signal date">
              <div className="nr-cal-head">
                <button type="button" className="nr-cal-nav-btn" aria-label="Previous month" onClick={() => shiftMonth(-1)}>
                  ‹
                </button>
                <span className="nr-cal-month">
                  {FULL_MONTHS[calMonth.month]} {calMonth.year}
                </span>
                <button type="button" className="nr-cal-nav-btn" aria-label="Next month" onClick={() => shiftMonth(1)}>
                  ›
                </button>
              </div>

              <div className="nr-cal-weekdays" aria-hidden="true">
                {WEEKDAYS.map((wd, idx) => (
                  <span key={`${wd}-${idx}`}>{wd}</span>
                ))}
              </div>

              <div className="nr-cal-grid">
                {calendarCells.map((cell) => {
                  if (cell.day == null) return <span key={cell.key} className="nr-cal-pad" aria-hidden="true" />;
                  const hasData = cell.count > 0;
                  const isSelected = activeSession === cell.iso;
                  const isToday = cell.iso === todayIso;
                  return (
                    <button
                      key={cell.key}
                      type="button"
                      className={[
                        'nr-cal-day',
                        hasData ? 'nr-cal-day--has-data' : '',
                        isSelected ? 'nr-cal-day--selected' : '',
                        isToday ? 'nr-cal-day--today' : '',
                      ]
                        .filter(Boolean)
                        .join(' ')}
                      disabled={!hasData}
                      aria-label={
                        hasData
                          ? `${formatDateLabel(cell.iso, todayIso)}, ${cell.count} signal${cell.count === 1 ? '' : 's'}`
                          : `${cell.iso}, no signals`
                      }
                      aria-pressed={isSelected}
                      onClick={() => handleSelectDate(cell.iso)}
                    >
                      <span>{cell.day}</span>
                      {hasData && <span className="nr-cal-dot" aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>

              {!monthHasSignals && sessionDates.length > 0 && (
                <div className="nr-cal-empty">
                  <span>No signals this month.</span>
                  <button
                    type="button"
                    className="nr-cal-link"
                    onClick={() => setCalMonth(parseYearMonth(sessionDates[0]))}
                  >
                    Jump to {formatDateLabel(sessionDates[0], todayIso)}
                  </button>
                </div>
              )}

              <div className="nr-cal-foot">
                <button type="button" className="nr-cal-foot-btn" onClick={() => handleSelectDate('all')}>
                  Show all
                </button>
                {sessionDates.length > 0 && (
                  <button
                    type="button"
                    className="nr-cal-foot-btn nr-cal-foot-btn--accent"
                    onClick={() => {
                      const target = hasToday ? todayIso : sessionDates[0];
                      setCalMonth(parseYearMonth(target));
                      handleSelectDate(target);
                    }}
                  >
                    {hasToday ? 'Today' : `Latest (${formatDateLabel(sessionDates[0], todayIso)})`}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {feed && visibleRows.length > 0 && (
        <div className="nr-summary-line" aria-label="Signal summary">
          <span>{stats.total} signal{stats.total === 1 ? '' : 's'}</span>
          <span aria-hidden="true">·</span>
          <span>{stats.wins}W / {stats.losses}L</span>
          <span aria-hidden="true">·</span>
          <span className={netTone}>{fmtSignedPts(stats.netPoints)} pts</span>
          {stats.activeCount > 0 && (
            <>
              <span aria-hidden="true">·</span>
              <span className="nr-active-txt">{stats.activeCount} active</span>
            </>
          )}
        </div>
      )}

      {feedQuery.isLoading && <div className="nr-muted nr-state" role="status">Loading signals…</div>}

      {feedQuery.isError && (
        <div className="nr-alert nr-state" role="alert">
          Unable to load signals: {feedQuery.error instanceof Error ? feedQuery.error.message : 'Request failed'}
        </div>
      )}

      {feed && !feedQuery.isLoading && visibleRows.length === 0 && (
        <div className="nr-muted nr-state" role="status">No signals for this date.</div>
      )}

      {feed && dateGroups.length > 0 && (
        <div className="nr-groups" aria-label="Signals list">
          {dateGroups.map((group) => {
            const groupTone =
              group.netPoints > 0 ? 'nr-pos' : group.netPoints < 0 ? 'nr-neg' : 'nr-flat';

            return (
              <section
                key={group.date}
                className="nr-date-group"
                aria-label={`Signals for ${formatGroupHeading(group.date, todayIso)}`}
              >
                {activeSession === 'all' && (
                  <div className="nr-date-group-head">
                    <button
                      type="button"
                      className="nr-group-date-btn"
                      onClick={() => handleSelectDate(group.date)}
                      title={`Filter to ${formatGroupHeading(group.date, todayIso)}`}
                    >
                      {formatGroupHeading(group.date, todayIso)}
                    </button>
                    <span className={`nr-group-pts ${groupTone}`}>
                      {fmtSignedPts(group.netPoints)} pts
                    </span>
                  </div>
                )}

                <div className="nr-table-card">
                  <div className="nr-table-wrap">
                    <table className="nr-table" aria-label={`Nifty option buying signals for ${group.date}`}>
                      <thead>
                        <tr>
                          <th>Contract</th>
                          <th>Entry</th>
                          <th>Current (Δ)</th>
                          <th>SL / TGT</th>
                          <th>Status</th>
                          <th>Buy</th>
                        </tr>
                      </thead>
                      <tbody>
                        {group.rows.map((row) => {
                          const st = statusMeta(row.status);
                          const canBuy = row.order_eligible === true && !row.historical && row.status === 'ACTIVE';
                          const deltaClass =
                            row.points_diff > 0 ? 'nr-pos' : row.points_diff < 0 ? 'nr-neg' : 'nr-flat';
                          const isExpanded = expandedId === row.id;
                          const disabledHint = buyDisabledReason(row);

                          return (
                            <tr
                              key={row.id}
                              className={[
                                canBuy ? 'nr-row--active' : '',
                                isExpanded ? 'nr-row--expanded' : '',
                              ]
                                .filter(Boolean)
                                .join(' ')}
                            >
                              <td className="nr-col-contract">
                                <div className="nr-contract-top">
                                  <div className="nr-contract-id">
                                    <span className="nr-contract-name">{row.display_contract}</span>
                                    <span className={`nr-side ${row.side === 'CE' ? 'nr-side--ce' : 'nr-side--pe'}`}>
                                      BUY
                                    </span>
                                    <span className="nr-time">
                                      {compactTime(row.signal_time)}
                                      {row.exit_time ? ` → ${compactTime(row.exit_time)}` : ''}
                                    </span>
                                  </div>
                                  <span className={`${st.className} nr-status--mobile`}>{st.label}</span>
                                </div>
                              </td>

                              <td className="nr-num nr-col-entry" data-label="Entry">
                                <span className="nr-price-main">{fmtPrice(row.entry_price)}</span>
                              </td>

                              <td className="nr-num nr-col-current" data-label="Current">
                                <span className={`nr-price-main nr-delta-pair ${deltaClass}`}>
                                  {fmtPrice(row.current_price)} ({fmtSignedPts(row.points_diff)})
                                </span>
                              </td>

                              <td className="nr-num nr-col-sl">
                                <span className="nr-sl-line">
                                  <span className="nr-neg">SL {fmtPrice(row.stop_loss)}</span>
                                  <span className="nr-sep">·</span>
                                  <span className="nr-pos">TGT {fmtPrice(row.target)}</span>
                                </span>
                                <button
                                  type="button"
                                  className="nr-detail-toggle"
                                  aria-expanded={isExpanded}
                                  onClick={() => setExpandedId(isExpanded ? null : row.id)}
                                >
                                  {isExpanded ? 'Hide' : 'Details'}
                                </button>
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

                              {isExpanded && (
                                <td className="nr-col-details" colSpan={6}>
                                  <div className="nr-details-box">
                                    <span>{row.reason}</span>
                                    <span className="nr-details-meta">
                                      Spot {row.spot_at_entry.toFixed(0)} · Lot {row.lot_size} · {fmtInrSigned(row.pnl_per_lot_inr)} / lot
                                    </span>
                                  </div>
                                </td>
                              )}
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>
            );
          })}
        </div>
      )}

      {feed && (
        <footer className="nr-footer">
          <details className="nr-rules">
            <summary>Rules</summary>
            <div className="nr-rules-body">
              <div>{feed.rules_summary.style}</div>
              <div>−{feed.rules_summary.stop_loss_pct}% SL · +{feed.rules_summary.target_pct}% Target · Entry {feed.rules_summary.entry_window} · Exit {feed.rules_summary.eod_exit}</div>
              <div>{feed.rules_summary.pdf_filters}</div>
            </div>
          </details>
          <div className="nr-disclaimer">Manual order ticket only — never auto-executes.</div>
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
        description="Clean option-buying signals (BUY CE / BUY PE, 2:1 R:R) showing only real triggered trades with instant calendar filtering and manual order ticket handoff."
      />
      <NiftyRegimeBoard />
      <ConfigNote>
        Manual confirmation only — clicking Buy opens Sterling&apos;s order ticket when a live Kite contract is active during market hours. Never auto-executes.
      </ConfigNote>
    </PanelCard>
  );
}
