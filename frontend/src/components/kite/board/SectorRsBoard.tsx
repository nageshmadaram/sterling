import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteLtp, useKiteStatus } from '../../../hooks/useKite';
import { useIsSimulation } from '../../../store/useViewStore';
import { useOrderWindowStore } from '../../../store/useOrderWindowStore';
import { openSettingsSection } from '../config/registry';
import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import { PRICE_ROLE_META, hasDistinctLiveLtp, type PriceRole } from './signalPriceDisplay';
import { istDay } from './TodaySignalPriority';
import { SectorRsAnalysisDesk } from './SectorRsAnalysisDesk';
import type {
  SectorRsCandidate,
  SectorRsConfig,
  SectorRsDayAnchor,
  SectorRsDaySector,
  SectorRsDaySummary,
  SectorRsFeedSignal,
  SectorRsLevels,
  SectorRsSignalsFeedPayload,
  SectorRsSignalStatus,
  SectorRsSnapshot,
  SectorRsSnapshotAnchor,
  SectorRsSnapshotSector,
} from './sectorRsTypes';
import './SectorRsBoard.css';

export type {
  SectorRsCandidate,
  SectorRsConfig,
  SectorRsDayAnchor,
  SectorRsDaySector,
  SectorRsDaySummary,
  SectorRsFeedSignal,
  SectorRsLevels,
  SectorRsSignalsFeedPayload,
  SectorRsSignalStatus,
  SectorRsSnapshot,
  SectorRsSnapshotAnchor,
  SectorRsSnapshotSector,
};

interface SectorRsConfigResponse {
  config: SectorRsConfig;
  available_indices: Array<{ key: string; symbol: string; name: string; selected: boolean }>;
  universe_fingerprint: string;
}

interface CatalogSearchResponse {
  items: Array<{ key: string; symbol: string; name: string; kind: string; fno: boolean; selected: boolean }>;
  total_matches: number;
}

export interface SectorRsBoardProps {
  onOpenChart?: (symbol: string) => void;
}

type FilterMode =
  | { kind: 'all' }
  | { kind: 'range'; start: string; end: string; preset?: 'today' | 'last3' | 'last5' };

const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const FULL_MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
const INITIAL_DAYS_SHOWN = 3;
const LOAD_MORE_DAYS = 3;
const DEFAULT_EXPANDED_DAYS = 2;

function resolveTodayIso(asOf?: string): string {
  if (asOf && /^\d{4}-\d{2}-\d{2}/.test(asOf)) return asOf.slice(0, 10);
  try {
    return istDay(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function addDaysIso(iso: string, delta: number): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d + delta)).toISOString().slice(0, 10);
}

function formatDayShort(iso: string): string {
  const [, m, d] = iso.split('-').map(Number);
  if (!Number.isFinite(m) || !Number.isFinite(d)) return iso;
  return `${d} ${SHORT_MONTHS[m - 1]}`;
}

function formatDayTitle(iso: string, todayIso: string): string {
  if (iso === todayIso) return 'Today';
  if (iso === addDaysIso(todayIso, -1)) return 'Yesterday';
  const [y, m, d] = iso.split('-').map(Number);
  if (!Number.isFinite(y) || !Number.isFinite(m) || !Number.isFinite(d)) return iso;
  const currentYear = Number(todayIso.slice(0, 4));
  return y === currentYear ? `${d} ${SHORT_MONTHS[m - 1]}` : `${d} ${SHORT_MONTHS[m - 1]} ${y}`;
}

function formatRangeBadge(filter: FilterMode, todayIso: string): string {
  if (filter.kind === 'all') return '';
  if (filter.preset === 'today') return 'Today';
  if (filter.preset === 'last3') return 'Last 3D';
  if (filter.preset === 'last5') return 'Last 5D';
  if (filter.start === filter.end) return formatDayTitle(filter.start, todayIso);
  const [, sm] = filter.start.split('-').map(Number);
  const [, em, ed] = filter.end.split('-').map(Number);
  if (sm === em) return `${Number(filter.start.slice(8, 10))}–${ed} ${SHORT_MONTHS[em - 1]}`;
  return `${formatDayShort(filter.start)} – ${formatDayShort(filter.end)}`;
}

function parseYearMonth(iso: string): { year: number; month: number } {
  const [y, m] = iso.split('-').map(Number);
  if (Number.isFinite(y) && Number.isFinite(m) && m >= 1 && m <= 12) return { year: y, month: m - 1 };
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

function fmtPct(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return '—';
  return `${n >= 0 ? '+' : '−'}${Math.abs(n).toFixed(2)}%`;
}

function statusMeta(status: SectorRsSignalStatus): { label: string; className: string } {
  switch (status) {
    case 'ACTIVE':
    case 'OPTIMAL_ENTRY':
      return { label: 'LIVE', className: 'srs-tag srs-tag--active' };
    case 'TARGET_HIT':
      return { label: 'TARGET', className: 'srs-tag srs-tag--win' };
    case 'STOP_HIT':
      return { label: 'STOPPED', className: 'srs-tag srs-tag--loss' };
    case 'ARMED_WATCH':
      return { label: 'ARMED', className: 'srs-tag srs-tag--warn' };
    case 'TOO_EARLY':
      return { label: 'EARLY', className: 'srs-tag srs-tag--muted' };
    case 'TOO_LATE':
      return { label: 'LATE', className: 'srs-tag srs-tag--loss' };
    case 'LOW_RR':
      return { label: 'LOW R:R', className: 'srs-tag srs-tag--muted' };
    case 'INVALIDATED':
      return { label: 'INVALID', className: 'srs-tag srs-tag--loss' };
    case 'EOD_EXIT':
      return { label: 'EOD', className: 'srs-tag srs-tag--muted' };
    case 'SKIPPED':
    default:
      return { label: 'WATCH', className: 'srs-tag srs-tag--muted' };
  }
}

function regimeBadgeMeta(regime: string | undefined): { label: string; className: string } {
  if (regime === 'BULLISH') return { label: 'BULLISH', className: 'srs-day-regime srs-day-regime--bull' };
  if (regime === 'BEARISH') return { label: 'BEARISH', className: 'srs-day-regime srs-day-regime--bear' };
  if (regime === 'PRE_30M_CLOSE') return { label: 'PRE 09:45', className: 'srs-day-regime srs-day-regime--chop' };
  return { label: 'CHOP', className: 'srs-day-regime srs-day-regime--chop' };
}

type DayGroup = {
  date: string;
  rows: SectorRsFeedSignal[];
  summary?: SectorRsDaySummary;
  netPoints: number;
};

function groupByDate(
  rows: SectorRsFeedSignal[],
  daysMeta: SectorRsDaySummary[],
  scope: 'all' | 'picked' | 'live',
  todayIso: string,
): DayGroup[] {
  const dayByDate = new Map<string, SectorRsDaySummary>();
  for (const d of daysMeta) {
    if (d?.session_date) dayByDate.set(d.session_date, d);
  }

  const map = new Map<string, SectorRsFeedSignal[]>();
  for (const row of rows) {
    const bucket = map.get(row.session_date);
    if (bucket) bucket.push(row);
    else map.set(row.session_date, [row]);
  }

  // When viewing All without triggering today's signals yet (pre-09:45 or Neutral/Chop),
  // keep today's day context card visible so traders see why no trades fired.
  if (scope === 'all' && daysMeta.length > 0) {
    const latest = daysMeta[0];
    if (latest?.session_date === todayIso && !map.has(latest.session_date)) {
      map.set(latest.session_date, []);
    }
  }

  return Array.from(map.entries())
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([date, groupRows]) => ({
      date,
      rows: groupRows,
      summary: dayByDate.get(date),
      netPoints: Number(groupRows.reduce((s, r) => s + (r.points_diff || 0), 0).toFixed(2)),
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

function SettingsIcon() {
  return (
    <svg viewBox="0 0 18 18" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="9" cy="9" r="2.4" />
      <path d="M14.4 11.1a1.2 1.2 0 0 0 .24 1.32l.04.04a1.45 1.45 0 1 1-2.05 2.05l-.04-.04a1.2 1.2 0 0 0-1.32-.24 1.2 1.2 0 0 0-.73 1.1V15.5a1.45 1.45 0 0 1-2.9 0v-.06a1.2 1.2 0 0 0-.78-1.1 1.2 1.2 0 0 0-1.32.24l-.04.04a1.45 1.45 0 1 1-2.05-2.05l.04-.04a1.2 1.2 0 0 0 .24-1.32 1.2 1.2 0 0 0-1.1-.73H2.5a1.45 1.45 0 0 1 0-2.9h.06a1.2 1.2 0 0 0 1.1-.78 1.2 1.2 0 0 0-.24-1.32l-.04-.04a1.45 1.45 0 1 1 2.05-2.05l.04.04a1.2 1.2 0 0 0 1.32.24h.06a1.2 1.2 0 0 0 .73-1.1V2.5a1.45 1.45 0 0 1 2.9 0v.06a1.2 1.2 0 0 0 .73 1.1 1.2 1.2 0 0 0 1.32-.24l.04-.04a1.45 1.45 0 1 1 2.05 2.05l-.04.04a1.2 1.2 0 0 0-.24 1.32v.06a1.2 1.2 0 0 0 1.1.73h.12a1.45 1.45 0 0 1 0 2.9h-.06a1.2 1.2 0 0 0-1.1.73Z" />
    </svg>
  );
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      className={`srs-chev ${open ? 'srs-chev--open' : ''}`}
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
 * Date-grouped historical + live Sector RS signal feed matching Nifty Regime UX.
 * - Multi-day chronological feed grouped by NSE trading session (`Today`, `Yesterday`, `01 Jan`).
 * - Latest 2 days auto-expanded; older days collapsed into accordions with infinite scroll.
 * - Live Kite LTP overlay on active positions; preserved realised exit on SL/Target hits.
 * - Strictly read-only / manual ticket handoff (`order_eligible && !historical && status === 'ACTIVE'`).
 */
export function SectorRsBoard({ onOpenChart }: SectorRsBoardProps) {
  const [viewMode, setViewMode] = useState<'signals' | 'analysis'>('signals');
  const [analysisDate, setAnalysisDate] = useState<string>('');
  const [scope, setScope] = useState<'all' | 'picked' | 'live'>('all');
  const [filter, setFilter] = useState<FilterMode>({ kind: 'all' });
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [calMonth, setCalMonth] = useState<{ year: number; month: number }>(() => parseYearMonth(resolveTodayIso()));
  const [visibleDayLimit, setVisibleDayLimit] = useState<number>(INITIAL_DAYS_SHOWN);
  const [dayToggle, setDayToggle] = useState<Record<string, boolean>>({});
  const [expandedSignalId, setExpandedSignalId] = useState<string | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  const isSimulation = useIsSimulation();
  const kiteStatus = useKiteStatus();
  const openOrderWindow = useOrderWindowStore((s) => s.openOrderWindow);

  const liveAccountId =
    !isSimulation && kiteStatus.data?.connected === true && kiteStatus.data?.account_id
      ? kiteStatus.data.account_id
      : '';

  const feedQuery = useQuery<SectorRsSignalsFeedPayload>({
    queryKey: ['sector-rs-signals', liveAccountId],
    retry: false,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    refetchInterval: (q) => {
      const st = q.state.data?.scan_state;
      if (st === 'scanning' || st === 'idle') return 2500;
      return q.state.data?.market_open ? 60_000 : false;
    },
    refetchIntervalInBackground: false,
    queryFn: ({ signal }) => {
      const qs = liveAccountId ? `?account_id=${encodeURIComponent(liveAccountId)}` : '';
      return api.get<SectorRsSignalsFeedPayload>(`/api/v1/sector-rs/signals${qs}`, { signal });
    },
  });

  const snapshotQuery = useQuery<SectorRsSnapshot>({
    queryKey: ['sector-rs-snapshot', liveAccountId, analysisDate],
    enabled: viewMode === 'analysis' && Boolean(liveAccountId),
    retry: false,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => {
      const qs = new URLSearchParams({ account_id: liveAccountId });
      if (analysisDate) qs.set('session_date', analysisDate);
      return api.get<SectorRsSnapshot>(`/api/v1/sector-rs/snapshot?${qs.toString()}`, { signal });
    },
  });

  const handleForceRefresh = async () => {
    if (viewMode === 'analysis') {
      if (liveAccountId) {
        void snapshotQuery.refetch();
      }
      void feedQuery.refetch();
      return;
    }
    const params = new URLSearchParams();
    if (liveAccountId) params.set('account_id', liveAccountId);
    params.set('force', 'true');
    try {
      await api.get<SectorRsSignalsFeedPayload>(`/api/v1/sector-rs/signals?${params.toString()}`);
    } catch {
      // refetch below surfaces persistent error
    }
    void feedQuery.refetch();
  };

  const feed = feedQuery.data;
  const isLiveSource = feed?.source === 'live_kite' || (!isSimulation && Boolean(liveAccountId));
  const isScanning = feed?.scan_state === 'scanning';
  const todayIso = resolveTodayIso(feed?.as_of);

  const rawRows = useMemo(() => feed?.signals ?? [], [feed?.signals]);

  const quoteKeyOf = (r: SectorRsFeedSignal): string => {
    if (r.symbol_key && r.symbol_key.includes(':')) return r.symbol_key;
    return `${r.exchange || 'NSE'}:${r.symbol}`;
  };
  const isLiveQuotable = (r: SectorRsFeedSignal): boolean =>
    !r.historical && (r.status === 'ACTIVE' || r.status === 'ARMED_WATCH');
  const isClosedLeaf = (r: SectorRsFeedSignal): boolean =>
    r.status === 'STOP_HIT' || r.status === 'TARGET_HIT';

  const liveQuoteSymbols = useMemo(() => {
    if (!isLiveSource || !liveAccountId || !feed?.market_open) return [];
    const seen = new Set<string>();
    const syms: string[] = [];
    for (const r of rawRows) {
      if (!isLiveQuotable(r) && !isClosedLeaf(r)) continue;
      const key = quoteKeyOf(r);
      if (key && !seen.has(key)) {
        seen.add(key);
        syms.push(key);
      }
    }
    return syms;
  }, [rawRows, isLiveSource, liveAccountId, feed?.market_open]);

  const { data: liveLtp } = useKiteLtp(
    liveQuoteSymbols,
    liveQuoteSymbols.length > 0 && isLiveSource && Boolean(liveAccountId) && Boolean(feed?.market_open),
  );

  const baseRows = useMemo(() => {
    if (!liveLtp) return rawRows;
    return rawRows.map((r) => {
      const quotable = isLiveQuotable(r);
      const closedLeaf = !quotable && isClosedLeaf(r);
      if (!quotable && !closedLeaf) return r;
      const key = quoteKeyOf(r);
      const px = liveLtp[key]?.last_price;
      if (typeof px !== 'number' || !Number.isFinite(px) || px <= 0) return r;
      const roundedPx = Math.round(px * 100) / 100;
      if (closedLeaf) {
        return { ...r, live_ltp: roundedPx };
      }
      const sign = r.direction === 'SHORT' ? -1 : 1;
      const diff = Math.round(sign * (px - r.entry_price) * 100) / 100;
      const pct = r.entry_price > 0 ? Math.round((diff / r.entry_price) * 10000) / 100 : 0;
      return {
        ...r,
        current_price: roundedPx,
        live_ltp: roundedPx,
        points_diff: diff,
        points_pct: pct,
      };
    });
  }, [rawRows, liveLtp]);

  const filteredByScope = useMemo(() => {
    if (scope === 'picked') return baseRows.filter((r) => r.selected_pick);
    if (scope === 'live') return baseRows.filter((r) => r.status === 'ACTIVE');
    return baseRows;
  }, [baseRows, scope]);

  const allGroups = useMemo(
    () => groupByDate(filteredByScope, feed?.days ?? [], scope, todayIso),
    [filteredByScope, feed?.days, scope, todayIso],
  );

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

  const stats = useMemo(() => {
    const rows = filteredGroups.flatMap((g) => g.rows);
    const closed = rows.filter((r) => r.status === 'TARGET_HIT' || r.status === 'STOP_HIT' || r.status === 'EOD_EXIT');
    const pnlRows = rows.filter((r) => r.status === 'ACTIVE' || r.status === 'TARGET_HIT' || r.status === 'STOP_HIT' || r.status === 'EOD_EXIT');
    const wins = closed.filter((r) => r.points_diff > 0).length;
    const losses = closed.filter((r) => r.points_diff < 0).length;
    const netPoints = Number(pnlRows.reduce((s, r) => s + r.points_diff, 0).toFixed(2));
    const active = rows.filter((r) => r.status === 'ACTIVE').length;
    return { total: rows.length, wins, losses, netPoints, active };
  }, [filteredGroups]);

  const toggleCalendar = () => {
    if (!calendarOpen) {
      const anchor = filter.kind === 'range' ? filter.end : sessionDates[0] ?? todayIso;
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
      setCalendarOpen(false);
      return;
    }
    if (preset === 'today') {
      setFilter({ kind: 'range', start: todayIso, end: todayIso, preset: 'today' });
      setCalendarOpen(false);
      return;
    }
    const count = preset === 'last3' ? 3 : 5;
    const slice = sessionDates.slice(0, count);
    if (slice.length > 0) {
      setFilter({
        kind: 'range',
        start: slice[slice.length - 1],
        end: slice[0],
        preset,
      });
    }
    setCalendarOpen(false);
  };

  const isDayExpanded = (date: string, index: number): boolean => {
    if (date in dayToggle) return dayToggle[date];
    if (filter.kind === 'range') return true;
    return index < DEFAULT_EXPANDED_DAYS;
  };

  const toggleDay = (date: string, index: number) => {
    setDayToggle((prev) => ({ ...prev, [date]: !isDayExpanded(date, index) }));
  };

  const openManualTicket = (params: {
    symbol: string;
    exchange: string;
    direction: 'LONG' | 'SHORT';
    entry: number;
    stopLoss: number;
    target: number;
    lastPrice: number;
  }) => {
    const slPct =
      params.entry > 0
        ? Number((Math.abs((params.entry - params.stopLoss) / params.entry) * 100).toFixed(2))
        : undefined;
    const tgtPct =
      params.entry > 0
        ? Number((Math.abs((params.target - params.entry) / params.entry) * 100).toFixed(2))
        : undefined;
    openOrderWindow({
      symbol: params.symbol,
      exchange: params.exchange || 'NSE',
      initialSide: params.direction === 'LONG' ? 'BUY' : 'SELL',
      initialQty: 1,
      lotSize: 1,
      lastPrice: params.lastPrice,
      tag: 'SECTOR_RS',
      fromSignal: true,
      planStop: params.stopLoss,
      initialSlPct: slPct,
      initialTgtPct: tgtPct,
    });
  };

  const handleTicket = (row: SectorRsFeedSignal) =>
    openManualTicket({
      symbol: row.symbol,
      exchange: row.exchange,
      direction: row.direction,
      entry: row.entry_price,
      stopLoss: row.stop_loss,
      target: row.target,
      lastPrice: row.current_price,
    });

  const handleCandidateTicket = (c: SectorRsCandidate) =>
    openManualTicket({
      symbol: c.tradingsymbol,
      exchange: c.exchange,
      direction: c.direction,
      entry: c.entry,
      stopLoss: c.stop_loss,
      target: c.target_1,
      lastPrice: c.ltp,
    });

  const calendarCells = useMemo(() => {
    const { year, month } = calMonth;
    const firstWeekday = new Date(Date.UTC(year, month, 1)).getUTCDay();
    const daysInMonth = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
    const cells: Array<{ key: string; day: number | null; iso: string; count: number }> = [];
    for (let i = 0; i < firstWeekday; i++) {
      cells.push({ key: `pad-${i}`, day: null, iso: '', count: 0 });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      const iso = toIsoDate(year, month, d);
      cells.push({ key: iso, day: d, iso, count: sessionCounts.get(iso) ?? 0 });
    }
    return cells;
  }, [calMonth, sessionCounts]);

  const analysisSessions = useMemo(
    () => (feed?.days ?? []).map((d) => d.session_date).filter(Boolean),
    [feed?.days],
  );
  const activeAnalysisIso = analysisDate || snapshotQuery.data?.session_date || analysisSessions[0] || todayIso;
  const selectedDayMeta = useMemo(
    () => (feed?.days ?? []).find((d) => d.session_date === activeAnalysisIso) ?? feed?.days?.[0],
    [feed?.days, activeAnalysisIso],
  );
  const selectedDaySignals = useMemo(
    () => baseRows.filter((r) => r.session_date === activeAnalysisIso),
    [baseRows, activeAnalysisIso],
  );

  const rangeLabel = formatRangeBadge(filter, todayIso);
  const netCls = stats.netPoints > 0 ? 'srs-pos' : stats.netPoints < 0 ? 'srs-neg' : 'srs-flat';
  const monthPrefix = `${String(calMonth.year).padStart(4, '0')}-${String(calMonth.month + 1).padStart(2, '0')}`;
  const monthHasSignals = sessionDates.some((d) => d.startsWith(monthPrefix));
  const refreshing = feedQuery.isFetching || isScanning || (viewMode === 'analysis' && snapshotQuery.isFetching);

  return (
    <section className="sector-rs-board" aria-label="Sector RS signals">
      <div className="srs-bar-wrap" ref={popoverRef}>
        <header className="srs-toolbar">
          <div className="srs-toolbar-left">
            <div className="srs-mode-switch" role="group" aria-label="Sector RS view mode">
              <button
                type="button"
                className="srs-mode-btn"
                aria-pressed={viewMode === 'signals'}
                onClick={() => {
                  setViewMode('signals');
                  setCalendarOpen(false);
                }}
              >
                Signals
              </button>
              <button
                type="button"
                className="srs-mode-btn"
                aria-pressed={viewMode === 'analysis'}
                onClick={() => {
                  setViewMode('analysis');
                  setCalendarOpen(false);
                }}
              >
                Analysis
              </button>
            </div>
            {stats.active > 0 && (
              <span className="srs-live-dot" title={`${stats.active} active now`} />
            )}
          </div>

          <div className="srs-toolbar-right">
            {viewMode === 'signals' && (
              <button
                type="button"
                className={`srs-icon-btn ${filter.kind === 'range' ? 'srs-icon-btn--active' : ''}`}
                aria-haspopup="dialog"
                aria-expanded={calendarOpen}
                aria-label="Open calendar"
                title="Filter by date or range"
                onClick={toggleCalendar}
              >
                <CalendarIcon />
                {rangeLabel && <span className="srs-icon-label">{rangeLabel}</span>}
              </button>
            )}
            <button
              type="button"
              className={`srs-icon-btn ${refreshing ? 'srs-spin' : ''}`}
              aria-label="Refresh signals"
              title="Refresh"
              disabled={viewMode === 'signals' ? feedQuery.isFetching : snapshotQuery.isFetching}
              onClick={() => void handleForceRefresh()}
            >
              <RefreshIcon />
            </button>
            <button
              type="button"
              className="srs-icon-btn"
              aria-label="Sector RS settings"
              title="Sector RS settings"
              onClick={() => openSettingsSection('sectorRs')}
            >
              <SettingsIcon />
            </button>
          </div>
        </header>

        {viewMode === 'signals' ? (
          <div className="srs-subbar">
            <div className="srs-subbar-left">
              <button
                type="button"
                className="srs-pill"
                aria-pressed={scope === 'all'}
                onClick={() => setScope('all')}
              >
                All
              </button>
              <button
                type="button"
                className="srs-pill"
                aria-pressed={scope === 'picked'}
                onClick={() => setScope('picked')}
              >
                Pick #1
              </button>
              <button
                type="button"
                className="srs-pill"
                aria-pressed={scope === 'live'}
                onClick={() => setScope('live')}
              >
                Live
              </button>
            </div>
            {stats.total > 0 && (
              <span className="srs-stats-inline" aria-label="Summary">
                <span>{stats.wins}W/{stats.losses}L</span>
                <span className="srs-dot">·</span>
                <span className={netCls}>{fmtSignedPts(stats.netPoints)}</span>
              </span>
            )}
          </div>
        ) : (
          <div className="srs-subbar">
            <div className="srs-subbar-left">
              <select
                className="srs-session-select"
                aria-label="Analysis session date"
                value={analysisDate || activeAnalysisIso}
                onChange={(e) => setAnalysisDate(e.target.value)}
              >
                {(analysisSessions.length > 0 ? analysisSessions : [activeAnalysisIso]).map((d) => (
                  <option key={d} value={d}>
                    {formatDayTitle(d, todayIso)} · {formatDayShort(d)}
                  </option>
                ))}
              </select>
            </div>
            <div className="srs-subbar-right">
              <span className="srs-an-chip">
                {snapshotQuery.data?.market_open || feed?.market_open ? 'Live NSE' : 'Session snapshot'}
              </span>
            </div>
          </div>
        )}

        {calendarOpen && (
          <div className="srs-calendar" role="dialog" aria-label="Filter by date or range">
            <div className="srs-cal-presets">
              <button
                type="button"
                className="srs-preset"
                aria-pressed={filter.kind === 'all'}
                onClick={() => applyPreset('all')}
              >
                All
              </button>
              {hasToday && (
                <button
                  type="button"
                  className="srs-preset"
                  aria-pressed={filter.kind === 'range' && filter.preset === 'today'}
                  onClick={() => applyPreset('today')}
                >
                  Today
                </button>
              )}
              <button
                type="button"
                className="srs-preset"
                aria-pressed={filter.kind === 'range' && filter.preset === 'last3'}
                onClick={() => applyPreset('last3')}
              >
                Last 3D
              </button>
              <button
                type="button"
                className="srs-preset"
                aria-pressed={filter.kind === 'range' && filter.preset === 'last5'}
                onClick={() => applyPreset('last5')}
              >
                Last 5D
              </button>
            </div>

            <div className="srs-cal-head">
              <button type="button" className="srs-cal-nav" aria-label="Previous month" onClick={() => shiftMonth(-1)}>
                ‹
              </button>
              <span className="srs-cal-month">
                {FULL_MONTHS[calMonth.month]} {calMonth.year}
              </span>
              <button type="button" className="srs-cal-nav" aria-label="Next month" onClick={() => shiftMonth(1)}>
                ›
              </button>
            </div>

            <div className="srs-cal-weekdays" aria-hidden="true">
              {WEEKDAYS.map((wd, idx) => (
                <span key={`${wd}-${idx}`}>{wd}</span>
              ))}
            </div>

            <div className="srs-cal-grid">
              {calendarCells.map((cell) => {
                if (cell.day == null) return <span key={cell.key} className="srs-cal-pad" aria-hidden="true" />;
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
                      'srs-cal-day',
                      hasData ? 'srs-cal-day--data' : '',
                      inRange ? 'srs-cal-day--in-range' : '',
                      isEdge ? 'srs-cal-day--selected' : '',
                      isToday ? 'srs-cal-day--today' : '',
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
                    {hasData && <span className="srs-cal-dot" aria-hidden="true" />}
                  </button>
                );
              })}
            </div>

            {!monthHasSignals && sessionDates.length > 0 && (
              <div className="srs-cal-hint-row">
                <span>No signals in {SHORT_MONTHS[calMonth.month]}.</span>
                <button
                  type="button"
                  className="srs-cal-link"
                  onClick={() => setCalMonth(parseYearMonth(sessionDates[0]))}
                >
                  Latest
                </button>
              </div>
            )}

            <div className="srs-cal-hint">
              {filter.kind === 'range' && filter.start === filter.end && !filter.preset
                ? 'Tap another day for a range'
                : 'Dots indicate sessions with signals'}
            </div>

            <div className="srs-cal-foot">
              <button
                type="button"
                className="srs-foot-btn"
                onClick={() => {
                  setFilter({ kind: 'all' });
                  setCalendarOpen(false);
                }}
              >
                Clear
              </button>
              <button
                type="button"
                className="srs-foot-btn srs-foot-btn--done"
                onClick={() => setCalendarOpen(false)}
              >
                Done
              </button>
            </div>
          </div>
        )}
      </div>

      {viewMode === 'analysis' ? (
        isSimulation ? (
          <div className="srs-state-card" role="status">
            <div className="srs-state-badge">Simulation</div>
            <div className="srs-state-title">Live Kite account required</div>
            <div className="srs-state-note">
              Switch from Simulation to a connected Zerodha Kite account for live 30m/15m Sector RS analysis.
            </div>
          </div>
        ) : !liveAccountId && !selectedDayMeta ? (
          <div className="srs-state-card" role="status">
            <div className="srs-state-badge srs-state-badge--warn">Disconnected</div>
            <div className="srs-state-title">Kite not connected</div>
            <div className="srs-state-note">
              Connect Zerodha Kite to inspect Nifty 30m anchor, 6-sector RS tornado rankings, and 15m S/R proximity levels.
            </div>
          </div>
        ) : (
          <SectorRsAnalysisDesk
            snapshot={snapshotQuery.data}
            snapshotLoading={snapshotQuery.isFetching}
            snapshotError={snapshotQuery.isError}
            dayFallback={selectedDayMeta}
            daySignals={selectedDaySignals}
            onRetrySnapshot={() => void snapshotQuery.refetch()}
            onOpenChart={onOpenChart}
            onOrderCandidate={handleCandidateTicket}
          />
        )
      ) : (
        <>
          {feed && (feed.unmapped_sectors?.length ?? 0) > 0 && (
            <div className="srs-an-inline-action" role="status">
              <span>
                Unmapped: <strong>{feed.unmapped_sectors.join(', ')}</strong>
              </span>
              <button
                type="button"
                className="srs-an-link-btn"
                onClick={() => openSettingsSection('sectorRs')}
              >
                Map Stocks →
              </button>
            </div>
          )}

          {feedQuery.isLoading && !feed && (
        <div className="srs-empty">Loading Sector RS feed…</div>
      )}

      {feedQuery.isError && (
        <div className="srs-state-card srs-state-card--err" role="alert">
          <div className="srs-state-badge srs-state-badge--err">Error</div>
          <div className="srs-state-title">Could not reach Sterling API</div>
          <div className="srs-state-note">Check that the backend is running and tap Retry.</div>
          <button type="button" className="srs-retry-btn" onClick={() => void handleForceRefresh()}>
            Retry
          </button>
        </div>
      )}

      {feed && displayedGroups.length === 0 && (() => {
        if (rawRows.length > 0) {
          return (
            <div className="srs-state-card">
              <div className="srs-state-title">No matching signals</div>
              <div className="srs-state-note">
                No {scope === 'picked' ? 'Pick #1' : scope === 'live' ? 'active' : 'Sector RS'} signals in this view.
              </div>
              <button
                type="button"
                className="srs-retry-btn"
                onClick={() => {
                  setFilter({ kind: 'all' });
                  setScope('all');
                }}
              >
                Show all signals
              </button>
            </div>
          );
        }

        if (isSimulation) {
          return (
            <div className="srs-state-card" role="status">
              <div className="srs-state-badge">Simulation</div>
              <div className="srs-state-title">Live Kite account required</div>
              <div className="srs-state-note">
                Switch from Simulation to a connected Zerodha Kite account to load multi-day and live Sector RS signals.
              </div>
            </div>
          );
        }

        const st = feed.scan_state ?? (isLiveSource ? 'ready' : 'disconnected');
        if (st === 'scanning') {
          const done = feed.scanned_count ?? 0;
          const total = feed.universe_count ?? 0;
          const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 8;
          return (
            <div className="srs-state-card" role="status">
              <div className="srs-state-badge srs-state-badge--scanning">Scanning</div>
              <div className="srs-state-title">
                {total > 0 ? `Scanning Sector RS (${done}/${total})` : 'Scanning Sector RS sessions…'}
              </div>
              <div className="srs-state-note">
                {feed.source_note || 'Evaluating Nifty 30m anchor, Top-3 sector RS & 15m S/R levels — signals appear automatically.'}
              </div>
              <div className="srs-progress" aria-hidden="true">
                <div className="srs-progress-fill" style={{ width: `${Math.max(8, pct)}%` }} />
              </div>
            </div>
          );
        }

        if (st === 'disconnected') {
          return (
            <div className="srs-state-card" role="status">
              <div className="srs-state-badge srs-state-badge--warn">Disconnected</div>
              <div className="srs-state-title">Kite not connected</div>
              <div className="srs-state-note">
                {feed.source_note || 'Connect or sign in to Zerodha Kite to load multi-day and live Sector RS signals.'}
              </div>
              <button type="button" className="srs-retry-btn" onClick={() => void handleForceRefresh()}>
                Retry
              </button>
            </div>
          );
        }

        if (st === 'account_mismatch') {
          return (
            <div className="srs-state-card" role="status">
              <div className="srs-state-badge srs-state-badge--warn">Account changed</div>
              <div className="srs-state-title">Kite account switched</div>
              <div className="srs-state-note">
                {feed.source_note || 'Tap Refresh to load Sector RS signals for the active account.'}
              </div>
              <button type="button" className="srs-retry-btn" onClick={() => void feedQuery.refetch()}>
                Refresh
              </button>
            </div>
          );
        }

        if (st === 'error') {
          return (
            <div className="srs-state-card srs-state-card--err" role="alert">
              <div className="srs-state-badge srs-state-badge--err">Error</div>
              <div className="srs-state-title">Could not scan Kite</div>
              <div className="srs-state-note">
                {feed.source_note || 'Sector RS scan failed temporarily — tap Retry.'}
              </div>
              <button type="button" className="srs-retry-btn" onClick={() => void handleForceRefresh()}>
                Retry scan
              </button>
            </div>
          );
        }

        return (
          <div className="srs-state-card" role="status">
            <div className="srs-state-badge">Up to date</div>
            <div className="srs-state-title">No Sector RS signals yet</div>
            <div className="srs-state-note">
              {feed.source_note ||
                (feed.market_open
                  ? 'No qualifying Trend-Aligned + Optimal Chase setups across recent sessions.'
                  : 'No qualifying setups found in recent NSE sessions. Next confirmation after 09:45 IST.')}
            </div>
            <button type="button" className="srs-retry-btn" onClick={() => void handleForceRefresh()}>
              Scan again
            </button>
          </div>
        );
      })()}

      {feed && displayedGroups.length > 0 && (
        <div className="srs-feed" aria-label="Sector RS signals feed">
          {displayedGroups.map((group, idx) => {
            const expanded = isDayExpanded(group.date, idx);
            const dayTone =
              group.netPoints > 0 ? 'srs-pos' : group.netPoints < 0 ? 'srs-neg' : 'srs-flat';
            const dayTitle = formatDayTitle(group.date, todayIso);
            const anchor = group.summary?.anchor;
            const reg = regimeBadgeMeta(anchor?.regime);
            const topSectors = (group.summary?.sectors ?? []).filter((s) => s.picked).slice(0, 3);

            return (
              <section key={group.date} className="srs-day" aria-label={`${dayTitle} Sector RS signals`}>
                <button
                  type="button"
                  className="srs-day-head"
                  data-pull-surface="true"
                  aria-expanded={expanded}
                  onClick={() => toggleDay(group.date, idx)}
                >
                  <span className="srs-day-title-wrap">
                    <ChevronIcon open={expanded} />
                    <span className="srs-day-title">{dayTitle}</span>
                    {!expanded && (
                      <span className="srs-day-count">{group.rows.length}</span>
                    )}
                  </span>
                  <span className="srs-day-right">
                    {anchor && <span className={reg.className}>{reg.label}</span>}
                    <span className={`srs-day-pnl ${dayTone}`}>
                      {fmtSignedPts(group.netPoints)}
                    </span>
                  </span>
                </button>

                {expanded && (
                  <div className="srs-day-card">
                    {anchor && (
                      <div className="srs-day-context">
                        <span>
                          Nifty {fmtPct(anchor.chg_pct)} · CLV {anchor.clv.toFixed(2)}
                        </span>
                        {topSectors.map((s) => (
                          <span key={s.index_key} className="srs-sector-chip srs-sector-chip--picked">
                            #{s.rank} {s.label} {s.rs_score != null ? `${s.rs_score >= 0 ? '+' : ''}${s.rs_score.toFixed(2)}` : ''}
                          </span>
                        ))}
                      </div>
                    )}

                    {group.rows.length === 0 ? (
                      <div className="srs-day-empty-note">{anchor?.reason || 'No triggered Sector RS signals for this session.'}</div>
                    ) : (
                      group.rows.map((row) => {
                        const st = statusMeta(row.status);
                        const canTicket = row.order_eligible === true && !row.historical && row.status === 'ACTIVE';
                        const isRowOpen = expandedSignalId === row.id;
                        const isClosed = row.status === 'STOP_HIT' || row.status === 'TARGET_HIT';
                        const hasLiveQuote =
                          !row.historical &&
                          typeof row.live_ltp === 'number' &&
                          Number.isFinite(row.live_ltp) &&
                          row.live_ltp > 0;
                        const headlinePrice = isClosed && hasLiveQuote ? row.live_ltp! : row.current_price;
                        const sign = row.direction === 'SHORT' ? -1 : 1;
                        const headlineDiff =
                          isClosed && hasLiveQuote
                            ? Math.round(sign * (row.live_ltp! - row.entry_price) * 100) / 100
                            : row.points_diff;
                        const headlineDeltaClass =
                          headlineDiff > 0 ? 'srs-pos' : headlineDiff < 0 ? 'srs-neg' : 'srs-flat';
                        const priceRole: PriceRole =
                          row.status === 'EOD_EXIT'
                            ? 'EOD'
                            : isClosed && !hasLiveQuote
                              ? 'EXIT'
                              : 'LTP';
                        const roleMeta = PRICE_ROLE_META[priceRole];
                        const roleClassName =
                          priceRole === 'EXIT'
                            ? row.status === 'TARGET_HIT'
                              ? 'srs-price-role srs-price-role--exit-win'
                              : 'srs-price-role srs-price-role--exit-loss'
                            : priceRole === 'EOD'
                              ? 'srs-price-role srs-price-role--muted'
                              : 'srs-price-role srs-price-role--live';
                        const showClosedLtp =
                          isClosed &&
                          hasLiveQuote &&
                          hasDistinctLiveLtp(row.current_price, row.live_ltp);
                        const closedExitPrice = row.exit_price ?? row.current_price;
                        const deltaClass =
                          row.points_diff > 0 ? 'srs-pos' : row.points_diff < 0 ? 'srs-neg' : 'srs-flat';

                        return (
                          <div
                            key={row.id}
                            id={`srs-sig-${row.id}`}
                            className={[
                              'srs-row',
                              canTicket ? 'srs-row--live' : '',
                              row.selected_pick ? 'srs-row--pick1' : '',
                            ]
                              .filter(Boolean)
                              .join(' ')}
                          >
                            <div className="srs-row-main">
                              <button
                                type="button"
                                className="srs-row-head"
                                data-pull-surface="true"
                                aria-expanded={isRowOpen}
                                aria-label={`${row.symbol} ${row.sector_label} details`}
                                onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                              >
                                <span className="srs-contract">
                                  #{row.consolidated_rank} {row.symbol} · {row.sector_label}
                                </span>
                                <span className="srs-price-wrap">
                                  <span className={roleClassName} title={roleMeta.hint}>
                                    {roleMeta.label}
                                  </span>
                                  <span className={`srs-price-delta ${headlineDeltaClass}`}>
                                    {fmtPrice(headlinePrice)} ({fmtSignedPts(headlineDiff)})
                                  </span>
                                </span>
                              </button>

                              <div className="srs-row-meta">
                                <button
                                  type="button"
                                  className="srs-meta-tap"
                                  data-pull-surface="true"
                                  tabIndex={-1}
                                  onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                                >
                                  <span className={`srs-side-pill ${row.side === 'BUY' ? 'srs-side-pill--buy' : 'srs-side-pill--sell'}`}>
                                    {row.side}
                                  </span>
                                  <span className="srs-time">{compactTime(row.signal_time)}</span>
                                  <span className="srs-dot">·</span>
                                  <span className="srs-entry">In {fmtPrice(row.entry_price)}</span>
                                </button>

                                <div className="srs-meta-right">
                                  {canTicket ? (
                                    <button
                                      type="button"
                                      className={`srs-buy-btn ${row.side === 'SELL' ? 'srs-buy-btn--sell' : ''}`}
                                      aria-label={`${row.side} ${row.symbol}`}
                                      onClick={() => handleTicket(row)}
                                    >
                                      {row.side === 'BUY' ? 'Buy' : 'Sell'}
                                    </button>
                                  ) : (
                                    <span className={st.className}>
                                      {isClosed ? `${st.label} ${fmtPrice(closedExitPrice)}` : st.label}
                                    </span>
                                  )}
                                </div>
                              </div>

                              <div className="srs-row-foot">
                                <button
                                  type="button"
                                  className="srs-row-levels"
                                  data-pull-surface="true"
                                  tabIndex={-1}
                                  onClick={() => setExpandedSignalId(isRowOpen ? null : row.id)}
                                >
                                  {row.status !== 'STOP_HIT' && <span>SL {fmtPrice(row.stop_loss)}</span>}
                                  {row.status !== 'STOP_HIT' && row.status !== 'TARGET_HIT' && (
                                    <span className="srs-dot">·</span>
                                  )}
                                  {row.status !== 'TARGET_HIT' && <span>TGT {fmtPrice(row.target)}</span>}
                                  <span className="srs-dot">·</span>
                                  <span>{row.effective_rr.toFixed(1)}R</span>
                                </button>
                                <div className="srs-foot-tags">
                                  {row.selected_pick ? (
                                    <span className="srs-tag srs-tag--win">PICK #1</span>
                                  ) : row.overlap_blocked ? (
                                    <span className="srs-tag srs-tag--warn">OVERLAP</span>
                                  ) : (
                                    <span className="srs-tag srs-tag--muted">RS {fmtPct(row.rs_vs_nifty)}</span>
                                  )}
                                </div>
                              </div>
                            </div>

                            {isRowOpen && (
                              <div className="srs-row-drawer">
                                <dl className="srs-kv-grid">
                                  <div className="srs-kv">
                                    <dt>Instrument</dt>
                                    <dd>{row.symbol_key}</dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>Sector / Setup</dt>
                                    <dd>{row.sector_label} · {row.setup_type.replaceAll('_', ' ')}</dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>Entry / Exit Window</dt>
                                    <dd>
                                      {compactTime(row.signal_time)}
                                      {row.exit_time ? ` → ${compactTime(row.exit_time)}` : ''}
                                    </dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>RS vs Nifty / Sector</dt>
                                    <dd>{fmtPct(row.rs_vs_nifty)} / {fmtPct(row.rs_vs_sector)}</dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>Entry / SL</dt>
                                    <dd>{fmtPrice(row.entry_price)} / {fmtPrice(row.stop_loss)}</dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>T1 / T2 · Eff R:R</dt>
                                    <dd>
                                      {fmtPrice(row.target)} / {fmtPrice(row.target_2)} · {row.effective_rr.toFixed(2)}R
                                    </dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>30m OR / 15m Swing</dt>
                                    <dd>
                                      {row.levels.orl_30.toFixed(1)}–{row.levels.orh_30.toFixed(1)} · {row.levels.swing_low_15.toFixed(1)}–{row.levels.swing_high_15.toFixed(1)}
                                    </dd>
                                  </div>
                                  <div className="srs-kv">
                                    <dt>EMA20 / ATR(15)</dt>
                                    <dd>{row.levels.ema20_15.toFixed(2)} / {row.levels.atr_15.toFixed(2)}</dd>
                                  </div>
                                  {isClosed && (
                                    <div className="srs-kv">
                                      <dt>Realised Outcome</dt>
                                      <dd className={deltaClass}>
                                        {fmtPrice(closedExitPrice)} ({fmtSignedPts(row.points_diff)})
                                      </dd>
                                    </div>
                                  )}
                                  {showClosedLtp && (
                                    <div className="srs-kv">
                                      <dt>Live LTP</dt>
                                      <dd>{fmtPrice(row.live_ltp!)}</dd>
                                    </div>
                                  )}
                                </dl>

                                {row.reason && (
                                  <div className="srs-drawer-reason">{row.reason}</div>
                                )}

                                <div className="srs-drawer-actions">
                                  {onOpenChart && (
                                    <button
                                      type="button"
                                      className="srs-chart-btn"
                                      onClick={() => onOpenChart(row.symbol_key)}
                                    >
                                      Chart
                                    </button>
                                  )}
                                  <span className="srs-drawer-note">
                                    {canTicket
                                      ? 'Manual order ticket confirmation only — never auto-executes.'
                                      : row.historical
                                        ? 'Historical session — review only.'
                                        : `Proximity state: ${row.proximity_state.replaceAll('_', ' ')}.`}
                                  </span>
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                )}
              </section>
            );
          })}

          {hasMoreDays && (
            <div ref={sentinelRef} className="srs-more-wrap">
              <button
                type="button"
                className="srs-more-btn"
                onClick={() => setVisibleDayLimit((n) => n + LOAD_MORE_DAYS)}
              >
                Load older days ({remainingDays})
              </button>
            </div>
          )}
        </div>
      )}

      {feed && (
        <footer className="srs-foot">
          <details className="srs-rules">
            <summary>Rules &amp; Safety (Read-only)</summary>
            <div className="srs-rules-body">
              <span>{feed.rules_summary?.style || 'Top-Down Nifty 30m RS · Top 3 Sectors · 30m/15m S/R · LTP Proximity Gate'}</span>
              <span>Entry {feed.rules_summary?.entry_window || '09:45–14:30 IST'} · Exit {feed.rules_summary?.eod_exit || '15:15 IST'}</span>
              <span>{feed.disclaimer}</span>
            </div>
          </details>
          <span>{feed.read_only ? 'Manual ticket only' : 'Paper'}</span>
        </footer>
      )}
        </>
      )}
    </section>
  );
}

export function SectorRsSettingsPanel() {
  const qc = useQueryClient();
  const kite = useKiteStatus();
  const accountId = kite.data?.connected && kite.data?.account_id ? kite.data.account_id : '';
  const [draft, setDraft] = useState<SectorRsConfig | null>(null);
  const [activeSector, setActiveSector] = useState<string>('NSE:NIFTY AUTO');
  const [search, setSearch] = useState<string>('');

  const cfgQuery = useQuery<SectorRsConfigResponse>({
    queryKey: ['sector-rs-config', accountId],
    enabled: Boolean(accountId),
    queryFn: () => api.get<SectorRsConfigResponse>(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`),
  });

  const searchQuery = useQuery<CatalogSearchResponse>({
    queryKey: ['sector-rs-catalog-search', accountId, search],
    enabled: Boolean(accountId && search.trim().length >= 2),
    queryFn: () =>
      api.get<CatalogSearchResponse>(
        `/api/v1/sector-rs/catalog-search?account_id=${encodeURIComponent(accountId)}&kind=stock&q=${encodeURIComponent(search.trim())}&limit=12`,
      ),
  });

  const current = draft ?? cfgQuery.data?.config;

  const saveMut = useMutation({
    mutationFn: (cfg: SectorRsConfig) =>
      api.put(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`, cfg),
    onSuccess: () => {
      setDraft(null);
      void qc.invalidateQueries({ queryKey: ['sector-rs-config', accountId] });
      void qc.invalidateQueries({ queryKey: ['sector-rs-signals', accountId] });
      void qc.invalidateQueries({ queryKey: ['sector-rs-snapshot', accountId] });
    },
  });

  const updateField = <K extends keyof SectorRsConfig>(key: K, val: SectorRsConfig[K]) => {
    if (!current) return;
    setDraft({ ...current, [key]: val });
  };

  const toggleStockInSector = (symKey: string) => {
    if (!current) return;
    const prev = current.sector_members[activeSector] ?? [];
    const next = prev.includes(symKey) ? prev.filter((k) => k !== symKey) : [...prev, symKey];
    updateField('sector_members', { ...current.sector_members, [activeSector]: next });
  };

  return (
    <PanelCard>
      <PanelSectionHeading
        title="Sector RS — Nifty 30m Relative Strength & LTP Proximity"
        description="Configure 30-minute Nifty anchor thresholds, Top-3 sector sorting, Effective R:R floor, and dynamic broker-catalog stock assignments per sector index."
      />
      {!accountId ? (
        <ConfigNote>Connect a live Zerodha Kite account to configure dynamic broker catalog sector memberships.</ConfigNote>
      ) : !current ? (
        <ConfigNote>Loading Sector RS settings…</ConfigNote>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 8 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Bull CLV min</span>
              <input type="number" step="0.05" min="0.5" max="0.95" value={current.clv_bull}
                onChange={(e) => updateField('clv_bull', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Bear CLV max</span>
              <input type="number" step="0.05" min="0.05" max="0.5" value={current.clv_bear}
                onChange={(e) => updateField('clv_bear', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Top Sectors</span>
              <input type="number" min="1" max="6" value={current.top_sectors}
                onChange={(e) => updateField('top_sectors', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Stocks / Sector</span>
              <input type="number" min="1" max="8" value={current.per_sector_stocks}
                onChange={(e) => updateField('per_sector_stocks', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Min Eff. R:R</span>
              <input type="number" step="0.1" min="1" max="5" value={current.min_effective_rr}
                onChange={(e) => updateField('min_effective_rr', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Max Stop %</span>
              <input type="number" step="0.1" min="0.3" max="5" value={current.max_stop_pct}
                onChange={(e) => updateField('max_stop_pct', Number(e.target.value))} />
            </label>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
              <span style={{ fontSize: 11, fontWeight: 700 }}>Sector Basket Assignment:</span>
              <select value={activeSector} onChange={(e) => setActiveSector(e.target.value)} aria-label="Target sector index">
                {current.sector_keys.map((sk) => (
                  <option key={sk} value={sk}>{sk}</option>
                ))}
              </select>
              <input
                type="search"
                placeholder="Search NSE catalog stock (e.g. M&M, INFY)…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ flex: 1, minWidth: 180 }}
              />
            </div>

            {searchQuery.data?.items && searchQuery.data.items.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {searchQuery.data.items.map((item) => {
                  const active = (current.sector_members[activeSector] ?? []).includes(item.key);
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => toggleStockInSector(item.key)}
                      style={{ fontSize: 11, padding: '3px 8px' }}
                    >
                      {active ? `✓ ${item.symbol}` : `+ ${item.symbol}`}
                    </button>
                  );
                })}
              </div>
            )}

            <div style={{ fontSize: 11, opacity: 0.85 }}>
              Assigned to {activeSector}: {(current.sector_members[activeSector] ?? []).join(', ') || 'None (uses imported classification if available)'}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button type="button" onClick={() => saveMut.mutate(current)} disabled={saveMut.isPending}>
              {saveMut.isPending ? 'Saving…' : 'Save Sector RS Settings'}
            </button>
            {saveMut.isError && <span style={{ color: 'var(--k-red)', fontSize: 11 }}>{String(saveMut.error)}</span>}
          </div>
        </div>
      )}
      <ConfigNote>
        Read-only evaluation and manual order ticket confirmation only. Never auto-executes or falls back silently to static stock lists.
      </ConfigNote>
    </PanelCard>
  );
}
