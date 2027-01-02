import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteLtp, useKiteStatus } from '../../../hooks/useKite';
import { useIsSimulation } from '../../../store/useViewStore';
import { useOrderWindowStore } from '../../../store/useOrderWindowStore';
import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import { PRICE_ROLE_META, hasDistinctLiveLtp, type PriceRole } from './signalPriceDisplay';
import { computeOptionCostBreakeven } from './signalPrimer';
import { dispatchInspectSignal, isStudioRightDockActive } from '../../../studio/arc/StudioRightDock';
import './NiftyRegimeBoard.css';

export type SignalStatus = 'ACTIVE' | 'TARGET_HIT' | 'STOP_HIT' | 'EOD_EXIT' | 'CARRIED' | 'BASELINE_REF';

export type SignalRow = {
  id: string;
  session_date: string;
  signal_time: string;
  symbol: string;
  exchange?: 'NFO' | 'BFO';
  display_contract: string;
  underlying: string;
  asset_class?: 'index' | 'stock';
  strike: number;
  side: 'CE' | 'PE';
  action: 'BUY';
  expiry: string;
  lot_size: number;
  entry_price: number;
  current_price: number;
  live_ltp?: number;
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
  carried_forward?: boolean;
  days_held?: number;
  origin_id?: string | null;
  origin_date?: string | null;
  origin_time?: string | null;
  origin_entry_price?: number | null;
  origin_price_eod?: number | null;
  origin_status?: SignalStatus | null;
  origin_spot?: number | null;
  origin_reason?: string | null;
  carried_to_date?: string | null;
  carried_to_id?: string | null;
  carry_eligible?: boolean;
  carry_size_factor?: number;
  carry_structure?: string;
  carry_dte?: number | null;
  carry_eod_pct?: number;
  carry_close_strength?: number | null;
  carry_event_checked?: boolean;
  carry_event_note?: string;
  carry_reason?: string;
  initial_stop_loss?: number | null;
  trailing_stop?: number | null;
  stop_stage?: 'INITIAL' | 'BREAKEVEN_LOCK' | 'TRAILING' | string;
  peak_price?: number | null;
  exit_reason?: string | null;
  r_multiple?: number | null;
  premium_tier?: 'low' | 'standard' | 'high' | string;
  sl_pct?: number | null;
  tgt_pct?: number | null;
  reward_risk?: number | null;
  risk_per_lot_inr?: number | null;
  suggested_lots?: number | null;
  oversized_lot?: boolean;
  size_factor?: number | null;
  entry_dte?: number | null;
  dte_tier?: string | null;
  rvol?: number | null;
  rvol_status?: string | null;
  spread_pct?: number | null;
  spread_status?: string | null;
  spread_checked?: boolean;
  vix?: number | null;
  vix_checked?: boolean;
  regime_label?: string | null;
  iv_checked?: boolean;
  event_checked?: boolean;
};

export type SessionSummary = {
  date: string;
  count: number;
  label: string;
};

export type FeedAnalytics = {
  win_rate_pct?: number | null;
  profit_factor?: number | null;
  expectancy_pts?: number;
  avg_r?: number | null;
  max_drawdown_pts?: number;
  breakeven_stops?: number;
  trailing_stops?: number;
};

export type RegimeContext = {
  status?: string;
  regime_label?: string;
  vix?: number | null;
  vix_checked?: boolean;
  iv_checked?: boolean;
  event_checked?: boolean;
  event_note?: string;
  reason?: string;
};

export type GateStats = {
  total_candidates?: number;
  blocked_time?: number;
  blocked_dte?: number;
  blocked_rvol?: number;
  blocked_spread?: number;
  blocked_regime?: number;
  blocked_iv?: number;
  passed?: number;
};

export type SignalsFeedPayload = {
  source: string;
  source_note?: string | null;
  scan_state?: 'idle' | 'scanning' | 'ready' | 'error' | 'fallback' | 'disconnected' | 'simulation' | 'account_mismatch' | 'empty';
  scanned_count?: number;
  universe_count?: number;
  total_fno_underlyings?: number;
  index_count?: number;
  stock_count?: number;
  market_open: boolean;
  as_of: string;
  total_signals: number;
  active_count: number;
  carried_count?: number;
  closed_count: number;
  wins: number;
  losses: number;
  net_points: number;
  analytics?: FeedAnalytics;
  regime_context?: RegimeContext;
  gate_stats?: GateStats;
  sessions: SessionSummary[];
  signals: SignalRow[];
  rules_summary: {
    style: string;
    stop_loss_pct: number;
    target_pct: number;
    dynamic_tiers?: string;
    trailing_policy?: string;
    entry_gates?: string;
    entry_window: string;
    eod_exit: string;
    overnight_policy?: string;
    pdf_filters: string;
  };
  read_only: boolean;
  auto_execution: boolean;
  disclaimer: string;
};

type FilterMode =
  | { kind: 'all' }
  | { kind: 'range'; start: string; end: string; preset?: 'last3' | 'last5' | 'today' };

const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const FULL_MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
const INITIAL_DAYS_SHOWN = 3;
const LOAD_MORE_DAYS = 3;
const DEFAULT_EXPANDED_DAYS = 1;

function resolveTodayIso(asOf?: string): string {
  if (asOf && /^\d{4}-\d{2}-\d{2}/.test(asOf)) return asOf.slice(0, 10);
  try {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function addDaysIso(iso: string, delta: number): string {
  const [y, m, d] = iso.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + delta));
  return dt.toISOString().slice(0, 10);
}

function formatDayShort(iso: string): string {
  const [, m, d] = iso.split('-').map(Number);
  if (!Number.isFinite(m) || !Number.isFinite(d)) return iso;
  return `${d} ${SHORT_MONTHS[m - 1]}`;
}

function formatDayFull(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  if (!Number.isFinite(y) || !Number.isFinite(m) || !Number.isFinite(d)) return iso;
  return `${d} ${SHORT_MONTHS[m - 1]} ${y}`;
}

function formatDayTitle(iso: string, todayIso: string): string {
  if (iso === todayIso) return 'Today';
  if (iso === addDaysIso(todayIso, -1)) return 'Yesterday';
  const [y, m, d] = iso.split('-').map(Number);
  if (!Number.isFinite(y) || !Number.isFinite(m) || !Number.isFinite(d)) return iso;
  const currentYear = Number(todayIso.slice(0, 4));
  return y === currentYear
    ? `${d} ${SHORT_MONTHS[m - 1]}`
    : `${d} ${SHORT_MONTHS[m - 1]} ${y}`;
}

function formatRangeBadge(filter: FilterMode, todayIso: string): string {
  if (filter.kind === 'all') return '';
  if (filter.preset === 'today') return 'Today';
  if (filter.preset === 'last3') return 'Last 3D';
  if (filter.preset === 'last5') return 'Last 5D';
  if (filter.start === filter.end) return formatDayTitle(filter.start, todayIso);
  const [, sm] = filter.start.split('-').map(Number);
  const [, em, ed] = filter.end.split('-').map(Number);
  if (sm === em) {
    return `${Number(filter.start.slice(8, 10))}–${ed} ${SHORT_MONTHS[em - 1]}`;
  }
  return `${formatDayShort(filter.start)} – ${formatDayShort(filter.end)}`;
}

function parseYearMonth(iso: string): { year: number; month: number } {
  const [y, m] = iso.split('-').map(Number);
  if (Number.isFinite(y) && Number.isFinite(m) && m >= 1 && m <= 12) {
    return { year: y, month: m - 1 };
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
  return n.toFixed(2);
}

function fmtSignedPts(n: number): string {
  if (!Number.isFinite(n)) return '0.00';
  if (n > 0) return `+${n.toFixed(2)}`;
  if (n < 0) return `−${Math.abs(n).toFixed(2)}`;
  return '0.00';
}

function fmtInrSigned(n: number): string {
  if (!Number.isFinite(n)) return '0';
  const sign = n > 0 ? '+' : n < 0 ? '−' : '';
  return `${sign}${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

function levelPct(from: number, level: number): number | undefined {
  if (!Number.isFinite(from) || from <= 0 || !Number.isFinite(level) || level <= 0) return undefined;
  return Number((((level - from) / from) * 100).toFixed(1));
}

function statusMeta(status: SignalStatus): { label: string; className: string } {
  switch (status) {
    case 'ACTIVE':
      return { label: 'LIVE', className: 'nr-tag nr-tag--active' };
    case 'TARGET_HIT':
      return { label: 'TARGET', className: 'nr-tag nr-tag--win' };
    case 'STOP_HIT':
      return { label: 'STOPPED', className: 'nr-tag nr-tag--loss' };
    case 'CARRIED':
      return { label: 'C/F', className: 'nr-tag nr-tag--cf' };
    case 'EOD_EXIT':
    default:
      return { label: 'EOD', className: 'nr-tag nr-tag--muted' };
  }
}

type DayGroup = {
  date: string;
  rows: SignalRow[];
  netPoints: number;
};

function groupByDate(rows: SignalRow[]): DayGroup[] {
  const map = new Map<string, SignalRow[]>();
  for (const row of rows) {
    const bucket = map.get(row.session_date);
    if (bucket) bucket.push(row);
    else map.set(row.session_date, [row]);
  }
  return Array.from(map.entries())
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([date, groupRows]) => ({
      date,
      rows: groupRows,
      netPoints: Number(
        groupRows
          .filter((r) => !r.carried_to_date)
          .reduce((s, r) => s + r.points_diff, 0)
          .toFixed(2),
      ),
    }));
}

function CalendarIcon() {
  return (
    <svg viewBox="0 0 18 18" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="2.25" y="3.5" width="13.5" height="12.25" rx="2.5" />
      <line x1="2.25" y1="7.25" x2="15.75" y2="7.25" />
      <line x1="6" y1="1.8" x2="6" y2="4.4" />
      <line x1="12" y1="1.8" x2="12" y2="4.4" />
    </svg>
  );
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 18 18" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14.75 9a5.75 5.75 0 1 1-1.6-4" />
      <polyline points="14.75 2.75 14.75 5.6 11.9 5.6" />
    </svg>
  );
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      className={`nr-chev ${open ? 'nr-chev--open' : ''}`}
      viewBox="0 0 16 16"
      width="13"
      height="13"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="6 4 10 8 6 12" />
    </svg>
  );
}

/**
 * Clean, feed-style Nifty 50 option-buying signals board.
 * - Shows only real triggered trades (never static WATCH/BASELINE_REF rows).
 * - Minimal top bar: "All" pill + clean Calendar icon (single-day OR date-range + presets).
 * - Latest 2 days auto-expanded; older days collapsed into crisp accordions.
 * - Infinite scroll progressively reveals older sessions in 3-day batches.
 * - Minimal 2-line rows with tap-to-expand details; manual order ticket on live ACTIVE rows only.
 */
export function NiftyRegimeBoard() {
  const [scope, setScope] = useState<'all' | 'indices' | 'stocks'>('all');
  const [filter, setFilter] = useState<FilterMode>({ kind: 'all' });
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [calMonth, setCalMonth] = useState<{ year: number; month: number }>(() => parseYearMonth(resolveTodayIso()));
  const [visibleDayLimit, setVisibleDayLimit] = useState<number>(INITIAL_DAYS_SHOWN);
  const [dayToggle, setDayToggle] = useState<Record<string, boolean>>({});
  const [expandedSignalId, setExpandedSignalId] = useState<string | null>(null);
  const [isDesktopSplit, setIsDesktopSplit] = useState<boolean>(() =>
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(min-width: 1120px)').matches
      : false,
  );
  const [originPreview, setOriginPreview] = useState<SignalRow | null>(null);

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(min-width: 1120px)');
    const sync = () => setIsDesktopSplit(mq.matches);
    sync();
    mq.addEventListener?.('change', sync);
    return () => mq.removeEventListener?.('change', sync);
  }, []);
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const highlightTimerRef = useRef<number | null>(null);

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
    refetchInterval: (q) => {
      const st = q.state.data?.scan_state;
      return st === 'scanning' || st === 'idle' ? 2500 : false;
    },
    refetchIntervalInBackground: false,
    queryFn: ({ signal }) => {
      const qs = liveAccountId ? `?account_id=${encodeURIComponent(liveAccountId)}` : '';
      return api.get<SignalsFeedPayload>(`/api/v1/nifty-regime/signals${qs}`, { signal });
    },
  });

  const handleForceRefresh = async () => {
    const params = new URLSearchParams();
    if (liveAccountId) params.set('account_id', liveAccountId);
    params.set('force', 'true');
    try {
      await api.get<SignalsFeedPayload>(`/api/v1/nifty-regime/signals?${params.toString()}`);
    } catch {
      // refetch below will surface any persistent error
    }
    void feedQuery.refetch();
  };

  const feed = feedQuery.data;
  const isLiveSource = feed?.source === 'live_kite';
  const isScanning = feed?.scan_state === 'scanning';
  const todayIso = resolveTodayIso(feed?.as_of);

  // Only real triggered trade signals — never static WATCH/BASELINE_REF rows.
  const rawBaseRows = useMemo(
    () => (feed?.signals ?? []).filter((r) => r.status !== 'BASELINE_REF'),
    [feed?.signals],
  );

  // Reuse Sterling's shared live Kite LTP hook/ticker cache so every open,
  // carried, or unhit EOD row matches Zerodha Kite to the exact paisa.
  const quoteKeyOf = (r: SignalRow): string => {
    if (!r.symbol) return '';
    if (r.symbol.includes(':')) return r.symbol;
    const exch = r.exchange ?? (r.underlying === 'SENSEX' || r.underlying === 'BANKEX' ? 'BFO' : 'NFO');
    return `${exch}:${r.symbol}`;
  };
  const isLiveQuotable = (r: SignalRow): boolean =>
    !r.carried_to_id && (r.status === 'ACTIVE' || r.status === 'EOD_EXIT' || r.status === 'CARRIED');
  const isClosedLeaf = (r: SignalRow): boolean =>
    !r.carried_to_id && (r.status === 'STOP_HIT' || r.status === 'TARGET_HIT');

  const liveQuoteSymbols = useMemo(() => {
    if (!isLiveSource || !liveAccountId) return [];
    const seen = new Set<string>();
    const syms: string[] = [];
    for (const r of rawBaseRows) {
      if (!isLiveQuotable(r) && !isClosedLeaf(r)) continue;
      const key = quoteKeyOf(r);
      if (key && !seen.has(key)) {
        seen.add(key);
        syms.push(key);
      }
    }
    return syms;
  }, [rawBaseRows, isLiveSource, liveAccountId]);

  const { data: liveLtp } = useKiteLtp(
    liveQuoteSymbols,
    liveQuoteSymbols.length > 0 && isLiveSource && Boolean(liveAccountId),
  );

  const baseRows = useMemo(() => {
    if (!liveLtp) return rawBaseRows;
    return rawBaseRows.map((r) => {
      const quotable = isLiveQuotable(r);
      const closedLeaf = !quotable && isClosedLeaf(r);
      if (!quotable && !closedLeaf) return r;
      const key = quoteKeyOf(r);
      const px = liveLtp[key]?.last_price;
      if (typeof px !== 'number' || !Number.isFinite(px) || px <= 0) return r;
      const roundedPx = Math.round(px * 100) / 100;
      if (closedLeaf) {
        // Keep realised stop/target exit price and P&L intact; expose live LTP separately.
        return { ...r, live_ltp: roundedPx };
      }
      const diff = Math.round((px - r.entry_price) * 100) / 100;
      const pct = r.entry_price > 0 ? Math.round((diff / r.entry_price) * 10000) / 100 : 0;
      return {
        ...r,
        current_price: roundedPx,
        live_ltp: roundedPx,
        points_diff: diff,
        points_pct: pct,
        pnl_per_lot_inr: Math.round(diff * r.lot_size * 100) / 100,
      };
    });
  }, [rawBaseRows, liveLtp]);

  const hasStocks = useMemo(
    () => baseRows.some((r) => r.asset_class === 'stock') || (feed?.stock_count ?? 0) > 0,
    [baseRows, feed?.stock_count],
  );
  const showScopePills = isLiveSource || isScanning || hasStocks;

  const allRows = useMemo(() => {
    if (scope === 'indices') return baseRows.filter((r) => (r.asset_class ?? 'index') === 'index');
    if (scope === 'stocks') return baseRows.filter((r) => r.asset_class === 'stock');
    return baseRows;
  }, [baseRows, scope]);

  const allGroups = useMemo(() => groupByDate(allRows), [allRows]);

  const { sessionDates, sessionCounts } = useMemo(() => {
    const counts = new Map<string, number>();
    for (const g of allGroups) counts.set(g.date, g.rows.length);
    return { sessionDates: allGroups.map((g) => g.date), sessionCounts: counts };
  }, [allGroups]);

  const hasToday = sessionCounts.has(todayIso);

  const filteredGroups = useMemo(() => {
    if (filter.kind === 'all') return allGroups;
    return allGroups.filter((g) => g.date >= filter.start && g.date <= filter.end);
  }, [allGroups, filter]);

  const displayedGroups = useMemo(
    () => (filter.kind === 'all' ? filteredGroups.slice(0, visibleDayLimit) : filteredGroups),
    [filteredGroups, filter.kind, visibleDayLimit],
  );

  const hasMoreDays = filter.kind === 'all' && visibleDayLimit < filteredGroups.length;
  const remainingDays = Math.max(0, filteredGroups.length - visibleDayLimit);

  // Auto-load older days when scrolling near the bottom (like a social feed).
  useEffect(() => {
    if (!hasMoreDays || typeof IntersectionObserver === 'undefined') return;
    const node = sentinelRef.current;
    if (!node) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisibleDayLimit((n) => n + LOAD_MORE_DAYS);
        }
      },
      { rootMargin: '140px 0px' },
    );
    obs.observe(node);
    return () => obs.disconnect();
  }, [hasMoreDays, displayedGroups.length]);

  // Dismiss calendar on outside click or Escape.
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

  // Dismiss original signal modal on Escape.
  useEffect(() => {
    if (!originPreview) return;
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setOriginPreview(null);
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [originPreview]);

  useEffect(() => {
    return () => {
      if (highlightTimerRef.current != null) window.clearTimeout(highlightTimerRef.current);
    };
  }, []);

  const stats = useMemo(() => {
    const rows = filteredGroups.flatMap((g) => g.rows);
    // Count each trade once using its latest row (skip superseded carry-forward legs).
    const terminalRows = rows.filter((r) => !r.carried_to_date);
    const wins = terminalRows.filter((r) => r.points_diff > 0).length;
    const losses = terminalRows.filter((r) => r.points_diff < 0).length;
    const netPoints = Number(terminalRows.reduce((s, r) => s + r.points_diff, 0).toFixed(2));
    const active = rows.filter((r) => r.status === 'ACTIVE').length;
    const carried = rows.filter((r) => Boolean(r.carried_forward)).length;
    return { total: rows.length, wins, losses, netPoints, active, carried };
  }, [filteredGroups]);

  const jumpToSignal = (targetId: string, targetDate: string) => {
    setOriginPreview(null);
    if (filter.kind === 'range' && (targetDate < filter.start || targetDate > filter.end)) {
      setFilter({ kind: 'all' });
    }
    const targetIdx = allGroups.findIndex((g) => g.date === targetDate);
    if (targetIdx >= 0 && targetIdx + 1 > visibleDayLimit) {
      setVisibleDayLimit(targetIdx + 1);
    }
    setDayToggle((prev) => ({ ...prev, [targetDate]: true }));
    setExpandedSignalId(targetId);
    setHighlightedId(targetId);
    if (highlightTimerRef.current != null) window.clearTimeout(highlightTimerRef.current);
    highlightTimerRef.current = window.setTimeout(() => setHighlightedId(null), 2200);
    window.setTimeout(() => {
      const el = document.getElementById(`nr-sig-${targetId}`);
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 60);
  };

  const toggleCalendar = () => {
    if (!calendarOpen) {
      const anchor =
        filter.kind === 'range' ? filter.end : sessionDates[0] ?? todayIso;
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

  const handleDayClick = (iso: string) => {
    if (filter.kind === 'range' && !filter.preset && filter.start === filter.end && filter.start !== iso) {
      const [start, end] = filter.start < iso ? [filter.start, iso] : [iso, filter.start];
      setFilter({ kind: 'range', start, end });
    } else {
      setFilter({ kind: 'range', start: iso, end: iso });
    }
  };

  const applyPreset = (preset: 'all' | 'today' | 'last3' | 'last5') => {
    if (preset === 'all') {
      setFilter({ kind: 'all' });
      setVisibleDayLimit(INITIAL_DAYS_SHOWN);
    } else if (preset === 'today' && hasToday) {
      setFilter({ kind: 'range', start: todayIso, end: todayIso, preset: 'today' });
      setCalMonth(parseYearMonth(todayIso));
    } else if (preset === 'last3' && sessionDates.length) {
      const start = sessionDates[Math.min(2, sessionDates.length - 1)];
      setFilter({ kind: 'range', start, end: sessionDates[0], preset: 'last3' });
      setCalMonth(parseYearMonth(sessionDates[0]));
    } else if (preset === 'last5' && sessionDates.length) {
      const start = sessionDates[Math.min(4, sessionDates.length - 1)];
      setFilter({ kind: 'range', start, end: sessionDates[0], preset: 'last5' });
      setCalMonth(parseYearMonth(sessionDates[0]));
    }
    setCalendarOpen(false);
  };

  const isDayExpanded = (date: string, index: number): boolean => {
    if (filter.kind === 'range') return true;
    if (date in dayToggle) return dayToggle[date];
    return index < DEFAULT_EXPANDED_DAYS;
  };

  const toggleDay = (date: string, index: number) => {
    const currentlyOpen = isDayExpanded(date, index);
    setDayToggle((prev) => ({ ...prev, [date]: !currentlyOpen }));
  };

  const handleBuy = (row: SignalRow) => {
    if (!row.order_eligible || row.historical || row.status !== 'ACTIVE') return;
    openOrderWindow({
      symbol: row.symbol,
      exchange: row.exchange ?? (row.underlying === 'SENSEX' || row.underlying === 'BANKEX' ? 'BFO' : 'NFO'),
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
  const rangeLabel = formatRangeBadge(filter, todayIso);

  const selectedRow = useMemo(() => {
    if (!expandedSignalId) return null;
    for (const g of filteredGroups) {
      const hit = g.rows.find((r) => r.id === expandedSignalId);
      if (hit) return hit;
    }
    return null;
  }, [expandedSignalId, filteredGroups]);

  const hasGlobalRightDock = isStudioRightDockActive();
  useEffect(() => {
    if (!hasGlobalRightDock || !selectedRow) return;
    const st = statusMeta(selectedRow.status);
    const canBuy = selectedRow.order_eligible === true && !selectedRow.historical && selectedRow.status === 'ACTIVE';
    const isClosed = selectedRow.status === 'STOP_HIT' || selectedRow.status === 'TARGET_HIT';
    dispatchInspectSignal({
      id: selectedRow.id,
      source: 'nifty-regime',
      title: selectedRow.display_contract,
      subtitle: selectedRow.symbol,
      sideLabel: `BUY ${selectedRow.side}`,
      sideTone: selectedRow.side === 'CE' ? 'buy' : 'sell',
      statusLabel: isClosed ? `${st.label} ${fmtPrice(selectedRow.current_price)}` : st.label,
      statusTone: selectedRow.status === 'TARGET_HIT' ? 'target' : selectedRow.status === 'STOP_HIT' ? 'stop' : selectedRow.status === 'ACTIVE' ? 'active' : 'neutral',
      priceLabel: isClosed ? 'Exit Price' : 'LTP / Signal',
      priceValue: fmtPrice(selectedRow.current_price),
      deltaText: `${selectedRow.points_diff >= 0 ? '+' : ''}${selectedRow.points_diff.toFixed(2)} (${selectedRow.points_pct >= 0 ? '+' : ''}${selectedRow.points_pct.toFixed(2)}%)`,
      deltaTone: selectedRow.points_diff > 0 ? 'pos' : selectedRow.points_diff < 0 ? 'neg' : 'neutral',
      metrics: [
        { label: 'Entry', value: fmtPrice(selectedRow.entry_price) },
        { label: 'Stop Loss', value: fmtPrice(selectedRow.stop_loss) },
        { label: 'Target', value: fmtPrice(selectedRow.target) },
        { label: 'R:R', value: selectedRow.reward_risk != null ? selectedRow.reward_risk.toFixed(2) : '—' },
        { label: 'Lot Size', value: String(selectedRow.lot_size) },
        { label: 'Time', value: selectedRow.signal_time },
        { label: 'Session', value: selectedRow.session_date },
        { label: 'Regime', value: selectedRow.regime_label || selectedRow.setup_name || '—' },
      ],
      reason: selectedRow.reason || undefined,
      canOrder: canBuy,
      orderSymbol: selectedRow.symbol,
      orderLabel: `Manual Buy ${selectedRow.side}`,
      chartSymbol: selectedRow.symbol,
      onOrder: canBuy ? () => handleBuy(selectedRow) : undefined,
    });
  }, [hasGlobalRightDock, selectedRow]);

  const showLocalInspector = isDesktopSplit && !hasGlobalRightDock;

  return (
    <section className={`nifty-regime-board ${showLocalInspector ? 'nifty-regime-board--split' : ''}`} aria-label="Nifty Signals desk">
      <div className="nr-desk-main">
      {/* Ultra-clean single toolbar */}
      <div className="nr-bar-wrap" ref={popoverRef}>
        <header className="nr-toolbar">
          <div className="nr-toolbar-left">
            <button
              type="button"
              className="nr-pill"
              aria-pressed={scope === 'all' && filter.kind === 'all'}
              onClick={() => {
                setScope('all');
                applyPreset('all');
              }}
            >
              All
            </button>
            {showScopePills && (
              <>
                <button
                  type="button"
                  className="nr-pill"
                  aria-pressed={scope === 'indices'}
                  onClick={() => setScope('indices')}
                >
                  Indices
                </button>
                <button
                  type="button"
                  className="nr-pill"
                  aria-pressed={scope === 'stocks'}
                  onClick={() => setScope('stocks')}
                >
                  Stocks
                </button>
              </>
            )}
            {isLiveSource && baseRows.length > 0 && <span className="nr-live-dot" title="Live Kite feed" aria-label="Live feed" />}
            {feed && !showScopePills && baseRows.length > 0 && (
              <span className="nr-stats-inline" aria-label="Signal summary">
                <span>{stats.wins}W {stats.losses}L</span>
                <span className="nr-dot">·</span>
                <span className={netTone}>{fmtSignedPts(stats.netPoints)}</span>
              </span>
            )}
          </div>

          <div className="nr-toolbar-right">
            <button
              type="button"
              className={`nr-icon-btn ${filter.kind === 'range' ? 'nr-icon-btn--active' : ''}`}
              aria-haspopup="dialog"
              aria-expanded={calendarOpen}
              aria-label="Open calendar"
              title="Filter by date or range"
              onClick={toggleCalendar}
            >
              <CalendarIcon />
              {rangeLabel && <span className="nr-icon-label">{rangeLabel}</span>}
            </button>
            <button
              type="button"
              className={`nr-icon-btn ${feedQuery.isFetching || isScanning ? 'nr-spin' : ''}`}
              aria-label="Refresh signals"
              title="Refresh"
              disabled={feedQuery.isFetching}
              onClick={() => void handleForceRefresh()}
            >
              <RefreshIcon />
            </button>
          </div>
        </header>

        {calendarOpen && (
          <div className="nr-calendar" role="dialog" aria-label="Filter by date or range">
            <div className="nr-cal-presets">
              <button
                type="button"
                className="nr-preset"
                aria-pressed={filter.kind === 'all'}
                onClick={() => applyPreset('all')}
              >
                All
              </button>
              {hasToday && (
                <button
                  type="button"
                  className="nr-preset"
                  aria-pressed={filter.kind === 'range' && filter.preset === 'today'}
                  onClick={() => applyPreset('today')}
                >
                  Today
                </button>
              )}
              <button
                type="button"
                className="nr-preset"
                aria-pressed={filter.kind === 'range' && filter.preset === 'last3'}
                onClick={() => applyPreset('last3')}
              >
                Last 3D
              </button>
              <button
                type="button"
                className="nr-preset"
                aria-pressed={filter.kind === 'range' && filter.preset === 'last5'}
                onClick={() => applyPreset('last5')}
              >
                Last 5D
              </button>
            </div>

            <div className="nr-cal-head">
              <button type="button" className="nr-cal-nav" aria-label="Previous month" onClick={() => shiftMonth(-1)}>
                ‹
              </button>
              <span className="nr-cal-month">
                {FULL_MONTHS[calMonth.month]} {calMonth.year}
              </span>
              <button type="button" className="nr-cal-nav" aria-label="Next month" onClick={() => shiftMonth(1)}>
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
                const isToday = cell.iso === todayIso;
                const isEdge =
                  filter.kind === 'range' && (cell.iso === filter.start || cell.iso === filter.end);
                const inRange =
                  filter.kind === 'range' && cell.iso > filter.start && cell.iso < filter.end;
                return (
                  <button
                    key={cell.key}
                    type="button"
                    className={[
                      'nr-cal-day',
                      hasData ? 'nr-cal-day--data' : '',
                      inRange ? 'nr-cal-day--in-range' : '',
                      isEdge ? 'nr-cal-day--selected' : '',
                      isToday ? 'nr-cal-day--today' : '',
                    ]
                      .filter(Boolean)
                      .join(' ')}
                    disabled={!hasData}
                    aria-label={
                      hasData
                        ? `${formatDayShort(cell.iso)}, ${cell.count} signal${cell.count === 1 ? '' : 's'}`
                        : `${cell.iso}, no signals`
                    }
                    aria-pressed={isEdge}
                    onClick={() => handleDayClick(cell.iso)}
                  >
                    <span>{cell.day}</span>
                    {hasData && <span className="nr-cal-dot" aria-hidden="true" />}
                  </button>
                );
              })}
            </div>

            {!monthHasSignals && sessionDates.length > 0 && (
              <div className="nr-cal-hint-row">
                <span>No signals in {SHORT_MONTHS[calMonth.month]}.</span>
                <button
                  type="button"
                  className="nr-cal-link"
                  onClick={() => setCalMonth(parseYearMonth(sessionDates[0]))}
                >
                  Latest
                </button>
              </div>
            )}

            <div className="nr-cal-hint">
              {filter.kind === 'range' && filter.start === filter.end && !filter.preset
                ? 'Tap another day for a range'
                : 'Tap a day, or two for a range'}
            </div>

            <div className="nr-cal-foot">
              <button type="button" className="nr-foot-btn" onClick={() => applyPreset('all')}>
                Clear
              </button>
              <button type="button" className="nr-foot-btn nr-foot-btn--done" onClick={() => setCalendarOpen(false)}>
                Done
              </button>
            </div>
          </div>
        )}
      </div>

      {feedQuery.isLoading && <div className="nr-empty" role="status">Loading signals…</div>}

      {feedQuery.isError && (
        <div className="nr-empty nr-empty--err" role="alert">
          <div className="nr-neg">
            Could not load signals
            {feedQuery.error instanceof Error && feedQuery.error.message ? `: ${feedQuery.error.message}` : '.'}
          </div>
          <button type="button" className="nr-retry-btn" onClick={() => void feedQuery.refetch()}>
            Retry
          </button>
        </div>
      )}

      {feed && !feedQuery.isLoading && displayedGroups.length === 0 && (() => {
        if (allGroups.length > 0 && filter.kind === 'range') {
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge">Filtered</div>
              <div className="nr-state-title">No signals in this date range</div>
              <div className="nr-state-note">Pick another date from the calendar or return to all recent signals.</div>
              <button type="button" className="nr-retry-btn" onClick={() => applyPreset('all')}>
                Show all dates
              </button>
            </div>
          );
        }

        const st = feed.scan_state ?? (isLiveSource ? 'ready' : 'disconnected');
        if (st === 'scanning') {
          const done = feed.scanned_count ?? 0;
          const total = feed.universe_count ?? 0;
          const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 8;
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge nr-state-badge--scanning">Scanning</div>
              <div className="nr-state-title">
                {total > 0 ? `Scanning F&O market (${done}/${total})` : 'Scanning F&O market…'}
              </div>
              <div className="nr-state-note">
                {feed.source_note || 'Checking indices and liquid F&O stocks — results appear automatically.'}
              </div>
              <div className="nr-progress" aria-hidden="true">
                <div className="nr-progress-fill" style={{ width: `${Math.max(8, pct)}%` }} />
              </div>
            </div>
          );
        }

        if (st === 'disconnected') {
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge nr-state-badge--warn">Disconnected</div>
              <div className="nr-state-title">Kite not connected</div>
              <div className="nr-state-note">
                {feed.source_note || 'Connect or sign in to Kite to load live option signals.'}
              </div>
              <button type="button" className="nr-retry-btn" onClick={() => void handleForceRefresh()}>
                Retry
              </button>
            </div>
          );
        }

        if (st === 'simulation') {
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge">Simulation</div>
              <div className="nr-state-title">Live Kite account required</div>
              <div className="nr-state-note">
                {feed.source_note || 'Switch from Simulation to a connected Kite account to view live signals.'}
              </div>
            </div>
          );
        }

        if (st === 'account_mismatch') {
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge nr-state-badge--warn">Account changed</div>
              <div className="nr-state-title">Kite account switched</div>
              <div className="nr-state-note">
                {feed.source_note || 'Tap Refresh to load signals for the active account.'}
              </div>
              <button type="button" className="nr-retry-btn" onClick={() => void feedQuery.refetch()}>
                Refresh
              </button>
            </div>
          );
        }

        if (st === 'error') {
          return (
            <div className="nr-state-card nr-state-card--err" role="alert">
              <div className="nr-state-badge nr-state-badge--err">Error</div>
              <div className="nr-state-title">Could not scan Kite</div>
              <div className="nr-state-note">
                {feed.source_note || 'Kite scan failed temporarily — tap Retry.'}
              </div>
              <button type="button" className="nr-retry-btn" onClick={() => void handleForceRefresh()}>
                Retry scan
              </button>
            </div>
          );
        }

        if (st === 'idle') {
          return (
            <div className="nr-state-card" role="status">
              <div className="nr-state-badge nr-state-badge--scanning">Waiting</div>
              <div className="nr-state-title">Scanner is busy</div>
              <div className="nr-state-note">
                {feed.source_note || 'Another strategy scan is using Kite right now — retrying shortly.'}
              </div>
              <button type="button" className="nr-retry-btn" onClick={() => void handleForceRefresh()}>
                Retry
              </button>
            </div>
          );
        }

        return (
          <div className="nr-state-card" role="status">
            <div className="nr-state-badge">Up to date</div>
            <div className="nr-state-title">No live signals yet</div>
            <div className="nr-state-note">
              {feed.source_note ||
                (feed.market_open
                  ? 'No matching setups right now. Auto-checking every 3 min.'
                  : 'No matching setups in recent sessions. Market is closed — next scan at 09:45 IST.')}
            </div>
            <button type="button" className="nr-retry-btn" onClick={() => void handleForceRefresh()}>
              Scan again
            </button>
          </div>
        );
      })()}

      {feed && displayedGroups.length > 0 && (
        <div className="nr-feed" aria-label="Signals feed">
          {displayedGroups.map((group, idx) => {
            const expanded = isDayExpanded(group.date, idx);
            const dayTone =
              group.netPoints > 0 ? 'nr-pos' : group.netPoints < 0 ? 'nr-neg' : 'nr-flat';
            const dayTitle = formatDayTitle(group.date, todayIso);

            return (
              <section key={group.date} className="nr-day" aria-label={`${dayTitle} signals`}>
                <button
                  type="button"
                  className="nr-day-head"
                  data-pull-surface="true"
                  aria-expanded={expanded}
                  onClick={() => toggleDay(group.date, idx)}
                >
                  <span className="nr-day-title-wrap">
                    <ChevronIcon open={expanded} />
                    <span className="nr-day-title">{dayTitle}</span>
                    {!expanded && (
                      <span className="nr-day-count">{group.rows.length}</span>
                    )}
                  </span>
                  <span className={`nr-day-pnl ${dayTone}`}>
                    {fmtSignedPts(group.netPoints)}
                  </span>
                </button>

                {expanded && (
                  <div className="nr-day-card">
                    {group.rows.map((row) => {
                      const st = statusMeta(row.status);
                      const canBuy = row.order_eligible === true && !row.historical && row.status === 'ACTIVE';
                      const deltaClass =
                        row.points_diff > 0 ? 'nr-pos' : row.points_diff < 0 ? 'nr-neg' : 'nr-flat';
                      const isRowOpen = expandedSignalId === row.id;
                      const isHighlighted = highlightedId === row.id;
                      const isCarried = row.carried_forward === true && Boolean(row.origin_date);
                      const hasForward = Boolean(row.carried_to_date && row.carried_to_id);
                      const isClosed = row.status === 'STOP_HIT' || row.status === 'TARGET_HIT';
                      const hasLiveQuote =
                        isClosedLeaf(row) &&
                        typeof row.live_ltp === 'number' &&
                        Number.isFinite(row.live_ltp) &&
                        row.live_ltp > 0;
                      const headlinePrice = isClosed && hasLiveQuote ? row.live_ltp! : row.current_price;
                      const headlineDiff =
                        isClosed && hasLiveQuote
                          ? Math.round((row.live_ltp! - row.entry_price) * 100) / 100
                          : row.points_diff;
                      const headlineDeltaClass =
                        headlineDiff > 0 ? 'nr-pos' : headlineDiff < 0 ? 'nr-neg' : 'nr-flat';
                      const priceRole: PriceRole = hasForward
                        ? 'EOD'
                        : isClosed && !hasLiveQuote
                          ? 'EXIT'
                          : 'LTP';
                      const roleMeta = PRICE_ROLE_META[priceRole];
                      const roleClassName =
                        priceRole === 'EXIT'
                          ? row.status === 'TARGET_HIT'
                            ? 'nr-price-role nr-price-role--exit-win'
                            : 'nr-price-role nr-price-role--exit-loss'
                          : priceRole === 'EOD'
                            ? 'nr-price-role nr-price-role--muted'
                            : 'nr-price-role nr-price-role--live';
                      const showClosedLtp =
                        isClosed &&
                        hasLiveQuote &&
                        hasDistinctLiveLtp(row.current_price, row.live_ltp);
                      const closedExitPrice = row.current_price;
                      const shortContract = row.display_contract;

                      return (
                        <div
                          key={row.id}
                          id={`nr-sig-${row.id}`}
                          className={[
                            'nr-row',
                            canBuy ? 'nr-row--live' : '',
                            isCarried ? 'nr-row--cf' : '',
                            isHighlighted ? 'nr-row--highlight' : '',
                          ]
                            .filter(Boolean)
                            .join(' ')}
                        >
                          <div className="nr-row-main">
                            <button
                              type="button"
                              className="nr-row-head"
                              data-pull-surface="true"
                              aria-expanded={isRowOpen}
                              aria-label={`${row.display_contract} details`}
                              onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                            >
                              <span className="nr-contract">{shortContract}</span>
                              <span className="nr-price-wrap">
                                <span className={roleClassName} title={roleMeta.hint}>
                                  {roleMeta.label}
                                </span>
                                <span className={`nr-price-delta ${headlineDeltaClass}`}>
                                  {fmtPrice(headlinePrice)} ({fmtSignedPts(headlineDiff)})
                                </span>
                              </span>
                            </button>

                            <div className="nr-row-meta">
                              <button
                                type="button"
                                className="nr-meta-tap"
                                data-pull-surface="true"
                                tabIndex={-1}
                                onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                              >
                                <span className={`nr-side-pill ${row.side === 'CE' ? 'nr-side-pill--ce' : 'nr-side-pill--pe'}`}>
                                  BUY {row.side}
                                </span>
                                <span className="nr-time">{compactTime(row.signal_time)}</span>
                                <span className="nr-dot">·</span>
                                <span className="nr-entry">In {fmtPrice(row.entry_price)}</span>
                              </button>

                              <div className="nr-meta-right">
                                {canBuy ? (
                                  <button
                                    type="button"
                                    className="nr-buy-btn"
                                    aria-label={`Buy ${row.display_contract}`}
                                    onClick={() => handleBuy(row)}
                                  >
                                    Buy
                                  </button>
                                ) : (
                                  (!isCarried || row.status !== 'CARRIED') && (
                                    <span className={st.className}>
                                      {isClosed ? `${st.label} ${fmtPrice(closedExitPrice)}` : st.label}
                                    </span>
                                  )
                                )}
                              </div>
                            </div>

                            <div className="nr-row-foot">
                              <button
                                type="button"
                                className="nr-row-levels"
                                data-pull-surface="true"
                                tabIndex={-1}
                                onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                              >
                                {row.status !== 'STOP_HIT' && <span>SL {fmtPrice(row.stop_loss)}</span>}
                                {row.status !== 'STOP_HIT' && row.status !== 'TARGET_HIT' && (
                                  <span className="nr-dot">·</span>
                                )}
                                {row.status !== 'TARGET_HIT' && <span>TGT {fmtPrice(row.target)}</span>}
                              </button>
                              {(isCarried || hasForward) && (
                                <div className="nr-foot-tags">
                                  {isCarried && row.origin_date && (
                                    <button
                                      type="button"
                                      className="nr-cf-tag nr-cf-tag--in"
                                      title={`Carried from ${formatDayShort(row.origin_date)}${row.origin_time ? ` · ${compactTime(row.origin_time)}` : ''} — tap for original signal`}
                                      aria-label={`View original signal from ${formatDayShort(row.origin_date)}`}
                                      onClick={(ev) => {
                                        ev.stopPropagation();
                                        setOriginPreview(row);
                                      }}
                                    >
                                      FROM {formatDayShort(row.origin_date).toUpperCase()}
                                    </button>
                                  )}
                                  {hasForward && row.carried_to_date && row.carried_to_id && (
                                    <button
                                      type="button"
                                      className="nr-cf-tag nr-cf-tag--out"
                                      title={`Carried to ${formatDayShort(row.carried_to_date)}`}
                                      aria-label={`Jump to carried-forward signal on ${formatDayShort(row.carried_to_date)}`}
                                      onClick={(ev) => {
                                        ev.stopPropagation();
                                        jumpToSignal(row.carried_to_id!, row.carried_to_date!);
                                      }}
                                    >
                                      TO {formatDayShort(row.carried_to_date).toUpperCase()}
                                    </button>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>

                          {!isDesktopSplit && isRowOpen && (
                            <div className="nr-row-drawer">
                              <dl className="nr-kv-grid">
                                <div className="nr-kv">
                                  <dt>Contract</dt>
                                  <dd>{row.symbol}</dd>
                                </div>
                                <div className="nr-kv">
                                  <dt>P&amp;L / Lot ({row.lot_size})</dt>
                                  <dd className={deltaClass}>{fmtInrSigned(row.pnl_per_lot_inr)}</dd>
                                </div>
                                <div className="nr-kv">
                                  <dt>{isCarried ? 'Day / Held' : 'Time'}</dt>
                                  <dd>
                                    {isCarried && row.origin_date
                                      ? `Day ${row.days_held ?? 2} · since ${formatDayShort(row.origin_date)}`
                                      : `${compactTime(row.signal_time)}${row.exit_time ? ` → ${compactTime(row.exit_time)}` : ''}`}
                                  </dd>
                                </div>
                                <div className="nr-kv">
                                  <dt>Spot</dt>
                                  <dd>{row.spot_at_entry.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</dd>
                                </div>
                                <div className="nr-kv">
                                  <dt>{isCarried ? 'Origin Entry' : 'Entry'}</dt>
                                  <dd>{fmtPrice(row.entry_price)}</dd>
                                </div>
                                <div className="nr-kv">
                                  <dt>SL / Target</dt>
                                  <dd>{fmtPrice(row.stop_loss)} / {fmtPrice(row.target)}</dd>
                                </div>
                                {isClosed && (
                                  <div className="nr-kv">
                                    <dt>Exit Price</dt>
                                    <dd className={deltaClass}>
                                      {fmtPrice(row.current_price)} ({fmtSignedPts(row.points_diff)})
                                    </dd>
                                  </div>
                                )}
                                {showClosedLtp && (
                                  <div className="nr-kv">
                                    <dt>Live LTP</dt>
                                    <dd>{fmtPrice(row.live_ltp!)}</dd>
                                  </div>
                                )}
                                {(() => {
                                  const exitForCost = isClosed ? row.current_price : row.entry_price;
                                  const cost = computeOptionCostBreakeven({
                                    exchange: row.exchange ?? (row.underlying === 'SENSEX' || row.underlying === 'BANKEX' ? 'BFO' : 'NFO'),
                                    entryPrice: row.entry_price,
                                    exitPrice: exitForCost,
                                    quantity: row.lot_size,
                                  });
                                  if (!cost) return null;
                                  return (
                                    <div className="nr-kv">
                                      <dt>Est. Costs (2026)</dt>
                                      <dd title={`2026 statutory + 20/order brokerage. Breakeven ≈ +${cost.breakevenPremiumPts.toFixed(2)} prem pts or ${cost.breakevenSpotPts.toFixed(2)} spot pts at |Δ|=0.50.`}>
                                        {cost.roundTripCost.toFixed(2)} · BE {cost.breakevenSpotPts.toFixed(2)} pts
                                      </dd>
                                    </div>
                                  );
                                })()}
                                {(row.trailing_stop != null || row.stop_stage) && (
                                  <div className="nr-kv">
                                    <dt>Stop Mode</dt>
                                    <dd>
                                      {row.stop_stage === 'TRAILING'
                                        ? `Trail ${fmtPrice(row.trailing_stop ?? row.stop_loss)}${row.peak_price != null ? ` (pk ${fmtPrice(row.peak_price)})` : ''}`
                                        : row.stop_stage === 'BREAKEVEN_LOCK'
                                          ? `BE Lock ${fmtPrice(row.trailing_stop ?? row.stop_loss)}`
                                          : `Initial${row.sl_pct != null ? ` −${row.sl_pct}%` : ''}`}
                                      {row.r_multiple != null && isClosed
                                        ? ` · ${row.r_multiple >= 0 ? '+' : ''}${row.r_multiple.toFixed(1)}R`
                                        : ''}
                                    </dd>
                                  </div>
                                )}
                                {row.risk_per_lot_inr != null && (
                                  <div className="nr-kv">
                                    <dt>Risk / Size</dt>
                                    <dd>
                                      {Math.round(row.risk_per_lot_inr).toLocaleString('en-IN')}/lot
                                      {row.oversized_lot
                                        ? ' (> 5k cap)'
                                        : row.suggested_lots != null && row.suggested_lots > 0
                                          ? ` · ${row.suggested_lots} lot${row.suggested_lots === 1 ? '' : 's'}`
                                          : ''}
                                      {row.size_factor != null && row.size_factor > 0 && row.size_factor < 1
                                        ? ` · ${Math.round(row.size_factor * 100)}% size`
                                        : ''}
                                    </dd>
                                  </div>
                                )}
                                {(row.entry_dte != null || row.rvol != null || row.spread_status != null || row.vix_checked != null) && (
                                  <div className="nr-kv">
                                    <dt>Entry Gates</dt>
                                    <dd>
                                      {[
                                        row.entry_dte != null ? `${row.entry_dte} DTE` : null,
                                        row.rvol != null
                                          ? `RVOL ${row.rvol.toFixed(1)}×`
                                          : row.rvol_status === 'n/a_index'
                                            ? 'Vol n/a (idx)'
                                            : null,
                                        row.spread_checked && row.spread_pct != null
                                          ? `Spread ${row.spread_pct.toFixed(1)}%`
                                          : row.spread_status === 'n/a_historical'
                                            ? 'Spread n/a (hist)'
                                            : null,
                                        row.vix_checked && row.vix != null
                                          ? `VIX ${row.vix.toFixed(1)}`
                                          : null,
                                      ]
                                        .filter(Boolean)
                                        .join(' · ') || 'Event: verify'}
                                    </dd>
                                  </div>
                                )}
                                {(row.carry_eligible === true || row.carry_eligible === false || isCarried) && (
                                  <div className="nr-kv">
                                    <dt>Overnight Policy</dt>
                                    <dd>
                                      {row.carry_eligible === true || isCarried
                                        ? 'Exception · ½ size / spread'
                                        : 'Intraday exit @ 15:15'}
                                    </dd>
                                  </div>
                                )}
                              </dl>
                              <div className="nr-drawer-reason">{row.reason}</div>
                              {row.carry_reason && (
                                <div className="nr-drawer-note">{row.carry_reason}</div>
                              )}
                              {isCarried && row.origin_date && (
                                <div className="nr-drawer-actions">
                                  <button
                                    type="button"
                                    className="nr-cf-pill"
                                    onClick={() => setOriginPreview(row)}
                                  >
                                    View original ({formatDayShort(row.origin_date)})
                                  </button>
                                </div>
                              )}
                              {!canBuy && (
                                <div className="nr-drawer-note">
                                  {row.historical ? 'Past session — view only.' : 'Signal closed.'}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            );
          })}

          {hasMoreDays && (
            <div className="nr-more-wrap" ref={sentinelRef}>
              <button
                type="button"
                className="nr-more-btn"
                onClick={() => setVisibleDayLimit((n) => n + LOAD_MORE_DAYS)}
              >
                Load older days ({remainingDays})
              </button>
            </div>
          )}
        </div>
      )}

      {originPreview && originPreview.origin_date && (
        <div
          className="nr-modal-backdrop"
          role="presentation"
          onClick={() => setOriginPreview(null)}
        >
          <div
            className="nr-modal"
            role="dialog"
            aria-modal="true"
            aria-label={`Original signal from ${formatDayShort(originPreview.origin_date)}`}
            onClick={(ev) => ev.stopPropagation()}
          >
            <div className="nr-modal-head">
              <div>
                <div className="nr-modal-kicker">Carried Forward · Day {originPreview.days_held ?? 2}</div>
                <div className="nr-modal-title-row">
                  <span className="nr-contract">{originPreview.display_contract}</span>
                  <span className={`nr-side-pill ${originPreview.side === 'CE' ? 'nr-side-pill--ce' : 'nr-side-pill--pe'}`}>
                    BUY {originPreview.side}
                  </span>
                </div>
              </div>
              <button
                type="button"
                className="nr-modal-close"
                aria-label="Close original signal details"
                onClick={() => setOriginPreview(null)}
              >
                ×
              </button>
            </div>

            <dl className="nr-kv-grid nr-modal-grid">
              <div className="nr-kv">
                <dt>Original Date</dt>
                <dd>{formatDayFull(originPreview.origin_date)}</dd>
              </div>
              <div className="nr-kv">
                <dt>Trigger Time</dt>
                <dd>{originPreview.origin_time ? compactTime(originPreview.origin_time) : '—'} IST</dd>
              </div>
              <div className="nr-kv">
                <dt>Original Entry</dt>
                <dd>{fmtPrice(originPreview.origin_entry_price ?? originPreview.entry_price)}</dd>
              </div>
              <div className="nr-kv">
                <dt>Day 0 Close (EOD)</dt>
                <dd>
                  {(() => {
                    const entryPx = originPreview.origin_entry_price ?? originPreview.entry_price;
                    const eodPx = originPreview.origin_price_eod;
                    if (eodPx == null || !Number.isFinite(eodPx)) return '—';
                    const d = Number((eodPx - entryPx).toFixed(2));
                    const tone = d > 0 ? 'nr-pos' : d < 0 ? 'nr-neg' : 'nr-flat';
                    return (
                      <span className={tone}>
                        {fmtPrice(eodPx)} ({fmtSignedPts(d)})
                      </span>
                    );
                  })()}
                </dd>
              </div>
              <div className="nr-kv">
                <dt>SL / Target</dt>
                <dd>{fmtPrice(originPreview.stop_loss)} / {fmtPrice(originPreview.target)}</dd>
              </div>
              <div className="nr-kv">
                <dt>Spot at Entry</dt>
                <dd>
                  {(originPreview.origin_spot ?? originPreview.spot_at_entry).toLocaleString('en-IN', {
                    maximumFractionDigits: 0,
                  })}
                </dd>
              </div>
              <div className="nr-kv">
                <dt>
                  {originPreview.status === 'STOP_HIT' || originPreview.status === 'TARGET_HIT'
                    ? `Exit Price (${formatDayShort(originPreview.session_date)})`
                    : `Latest Price (${formatDayShort(originPreview.session_date)})`}
                </dt>
                <dd className={originPreview.points_diff > 0 ? 'nr-pos' : originPreview.points_diff < 0 ? 'nr-neg' : 'nr-flat'}>
                  {fmtPrice(originPreview.current_price)} ({fmtSignedPts(originPreview.points_diff)})
                </dd>
              </div>
              {(originPreview.status === 'STOP_HIT' || originPreview.status === 'TARGET_HIT') &&
                typeof originPreview.live_ltp === 'number' &&
                originPreview.live_ltp > 0 &&
                hasDistinctLiveLtp(originPreview.current_price, originPreview.live_ltp) && (
                  <div className="nr-kv">
                    <dt>Live LTP</dt>
                    <dd>{fmtPrice(originPreview.live_ltp)}</dd>
                  </div>
                )}
              <div className="nr-kv">
                <dt>Status</dt>
                <dd>
                  {statusMeta(originPreview.origin_status ?? 'EOD_EXIT').label} → {statusMeta(originPreview.status).label}
                </dd>
              </div>
            </dl>

            <div className="nr-drawer-reason">
              {originPreview.origin_reason || originPreview.reason}
            </div>

            <div className="nr-modal-foot">
              <button
                type="button"
                className="nr-foot-btn"
                onClick={() => setOriginPreview(null)}
              >
                Close
              </button>
              {originPreview.origin_id && (
                <button
                  type="button"
                  className="nr-foot-btn nr-foot-btn--done"
                  onClick={() => jumpToSignal(originPreview.origin_id!, originPreview.origin_date!)}
                >
                  Jump to {formatDayShort(originPreview.origin_date)}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {feed && (displayedGroups.length > 0 || feed.source === 'historical_archive') && (
        <footer className="nr-foot">
          <span>
            {isScanning
              ? `Scanning ${feed.scanned_count ?? 0}/${feed.universe_count ?? 0} underlyings…`
              : isLiveSource
                ? [
                    `Live Kite · ${feed.universe_count || 1}`,
                    `${stats.wins}W ${stats.losses}L${feed.analytics?.win_rate_pct != null ? ` (${Math.round(feed.analytics.win_rate_pct)}%)` : ''}`,
                    `${fmtSignedPts(stats.netPoints)} pts`,
                    feed.analytics?.profit_factor != null ? `PF ${feed.analytics.profit_factor.toFixed(2)}` : null,
                    feed.analytics?.avg_r != null ? `${feed.analytics.avg_r >= 0 ? '+' : ''}${feed.analytics.avg_r.toFixed(2)}R` : null,
                    feed.regime_context?.vix_checked && feed.regime_context.vix != null
                      ? `VIX ${feed.regime_context.vix.toFixed(1)}`
                      : null,
                    stats.carried > 0 ? `${stats.carried} C/F` : null,
                  ]
                    .filter(Boolean)
                    .join(' · ')
                : 'Sample archive (opt-in)'}
          </span>
          <details className="nr-rules">
            <summary>Rules</summary>
            <div className="nr-rules-body">
              <div>{feed.rules_summary.style}</div>
              <div>
                {feed.rules_summary.dynamic_tiers
                  ? `Dynamic SL/Tgt: ${feed.rules_summary.dynamic_tiers} · ${feed.rules_summary.entry_window}`
                  : `−${feed.rules_summary.stop_loss_pct}% SL · +${feed.rules_summary.target_pct}% Target · ${feed.rules_summary.entry_window}`}
              </div>
              {feed.rules_summary.trailing_policy && (
                <div>{feed.rules_summary.trailing_policy}</div>
              )}
              {feed.rules_summary.entry_gates && (
                <div>{feed.rules_summary.entry_gates}</div>
              )}
              <div>Exit: {feed.rules_summary.eod_exit}</div>
              {feed.rules_summary.overnight_policy && (
                <div>{feed.rules_summary.overnight_policy}</div>
              )}
              {feed.gate_stats && (feed.gate_stats.total_candidates ?? 0) > 0 && (
                <div>
                  Gates: {feed.gate_stats.passed ?? 0}/{feed.gate_stats.total_candidates} passed
                  {(feed.gate_stats.blocked_dte ?? 0) > 0 ? ` · ${feed.gate_stats.blocked_dte} DTE` : ''}
                  {(feed.gate_stats.blocked_rvol ?? 0) > 0 ? ` · ${feed.gate_stats.blocked_rvol} RVOL` : ''}
                  {(feed.gate_stats.blocked_spread ?? 0) > 0 ? ` · ${feed.gate_stats.blocked_spread} spread` : ''}
                  {(feed.gate_stats.blocked_regime ?? 0) > 0 ? ` · ${feed.gate_stats.blocked_regime} VIX` : ''}
                </div>
              )}
            </div>
          </details>
        </footer>
      )}
      </div>

      {showLocalInspector && (
        <aside className="nr-desk-inspector" aria-label="Signal inspector">
          {selectedRow ? (() => {
            const st = statusMeta(selectedRow.status);
            const canBuy = selectedRow.order_eligible === true && !selectedRow.historical && selectedRow.status === 'ACTIVE';
            const isClosed = selectedRow.status === 'STOP_HIT' || selectedRow.status === 'TARGET_HIT';
            const deltaClass = selectedRow.points_diff > 0 ? 'nr-pos' : selectedRow.points_diff < 0 ? 'nr-neg' : 'nr-flat';
            return (
              <div className="nr-insp-body">
                <div className="nr-insp-head">
                  <div>
                    <div className="nr-insp-symbol">{selectedRow.display_contract}</div>
                    <div className="nr-insp-sub">{selectedRow.symbol}</div>
                  </div>
                  <button
                    type="button"
                    className="nr-insp-close"
                    aria-label="Close inspector"
                    onClick={() => setExpandedSignalId(null)}
                  >
                    ×
                  </button>
                </div>

                <div className="nr-insp-badges">
                  <span className={`nr-side-pill ${selectedRow.side === 'CE' ? 'nr-side-pill--ce' : 'nr-side-pill--pe'}`}>
                    BUY {selectedRow.side}
                  </span>
                  <span className={st.className}>
                    {isClosed ? `${st.label} ${fmtPrice(selectedRow.current_price)}` : st.label}
                  </span>
                </div>

                <dl className="nr-kv-grid nr-insp-grid">
                  <div className="nr-kv">
                    <dt>Entry / Time</dt>
                    <dd>{fmtPrice(selectedRow.entry_price)} · {compactTime(selectedRow.signal_time)}</dd>
                  </div>
                  <div className="nr-kv">
                    <dt>SL / Target</dt>
                    <dd>{fmtPrice(selectedRow.stop_loss)} / {fmtPrice(selectedRow.target)}</dd>
                  </div>
                  <div className="nr-kv">
                    <dt>{isClosed ? 'Exit Price' : 'Current P&L'}</dt>
                    <dd className={deltaClass}>
                      {fmtPrice(selectedRow.current_price)} ({fmtSignedPts(selectedRow.points_diff)})
                    </dd>
                  </div>
                  {selectedRow.risk_per_lot_inr != null && (
                    <div className="nr-kv">
                      <dt>Risk / Size</dt>
                      <dd>{Math.round(selectedRow.risk_per_lot_inr).toLocaleString('en-IN')}/lot</dd>
                    </div>
                  )}
                  <div className="nr-kv">
                    <dt>Overnight Policy</dt>
                    <dd>{selectedRow.carry_eligible ? 'Exception · ½ size' : 'Intraday exit @ 15:15'}</dd>
                  </div>
                </dl>

                {selectedRow.reason && <div className="nr-drawer-reason">{selectedRow.reason}</div>}

                {canBuy && (
                  <div className="nr-drawer-actions">
                    <button
                      type="button"
                      className="nr-buy-btn"
                      onClick={() => handleBuy(selectedRow)}
                    >
                      Buy
                    </button>
                  </div>
                )}
              </div>
            );
          })() : (
            <div className="nr-insp-empty">
              <div className="nr-insp-kicker">Session Summary</div>
              <dl className="nr-insp-stats">
                <div><dt>Signals</dt><dd>{stats.total}</dd></div>
                <div><dt>Win / Loss</dt><dd>{stats.wins}W {stats.losses}L</dd></div>
                <div><dt>Net Pts</dt><dd className={netTone}>{fmtSignedPts(stats.netPoints)}</dd></div>
                <div><dt>Active</dt><dd>{stats.active}</dd></div>
              </dl>
              <p className="nr-insp-hint">
                Select any signal row on the left to inspect entry, stop loss, target, and risk details here.
              </p>
            </div>
          )}
        </aside>
      )}
    </section>
  );
}

export function NiftyRegimeSettingsPanel() {
  return (
    <PanelCard>
      <PanelSectionHeading
        title="Options Signals"
        description="Universal option-buying signals across all 4 NSE indices (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY) and liquid F&O stocks with date/range calendar, progressive scanning, and manual order ticket handoff."
      />
      <NiftyRegimeBoard />
      <ConfigNote>
        Manual confirmation only — clicking Buy opens Sterling&apos;s order ticket when a live Kite contract is active during market hours. Never auto-executes.
      </ConfigNote>
    </PanelCard>
  );
}
