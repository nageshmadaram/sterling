import { lazy, Suspense, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { QueryClient, QueryClientContext, useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';

const LazyInstrumentPane = lazy(() =>
  import('../../components/kite/InstrumentPane').then((m) => ({ default: m.InstrumentPane })),
);

export type RightDockTabId =
  | 'new-tab'
  | 'inspector'
  | 'orders'
  | 'positions'
  | 'holdings'
  | 'watchlist'
  | 'overview';

export interface InspectedSignalMetric {
  label: string;
  value: string;
  tone?: 'pos' | 'neg' | 'neutral';
}

export interface InspectedSignalPayload {
  id: string;
  source: 'sector-rs' | 'nifty-regime' | 'signal';
  title: string;
  subtitle?: string;
  sideLabel: string;
  sideTone: 'buy' | 'sell';
  statusLabel: string;
  statusTone?: 'active' | 'target' | 'stop' | 'neutral';
  priceLabel: string;
  priceValue: string;
  deltaText?: string;
  deltaTone?: 'pos' | 'neg' | 'neutral';
  entryValue?: string;
  metrics: InspectedSignalMetric[];
  reason?: string;
  badges?: string[];
  canOrder?: boolean;
  orderSymbol?: string;
  orderLabel?: string;
  chartSymbol?: string;
  onOrder?: () => void;
  onOpenChart?: () => void;
}

export interface StudioRightDockPrefs {
  defaultTab: Exclude<RightDockTabId, 'new-tab'>;
  autoInspect: boolean;
}

export const INSPECT_SIGNAL_EVENT = 'sterling-inspect-signal';
export const CLEAR_INSPECT_EVENT = 'sterling-clear-inspect-signal';
export const RECENT_SIGNALS_UPDATED_EVENT = 'sterling-recent-signals-updated';

const FALLBACK_CLIENT = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

const TAB_META: Record<RightDockTabId, { label: string; description: string }> = {
  'new-tab': { label: 'New Tab', description: 'Search tabs, signals, views & commands' },
  inspector: { label: 'Inspector', description: 'Signal levels, telemetry & quick actions' },
  orders: { label: 'Orders', description: 'Live broker order book snapshot' },
  positions: { label: 'Positions', description: 'Open & intraday positions snapshot' },
  holdings: { label: 'Holdings', description: 'Portfolio holdings snapshot' },
  watchlist: { label: 'Watchlist', description: 'Tracked instruments & quick jump' },
  overview: { label: 'Overview', description: 'Dock shortcuts & quick navigation' },
};

const LAUNCHABLE_TABS: Exclude<RightDockTabId, 'new-tab'>[] = [
  'inspector',
  'orders',
  'positions',
  'holdings',
  'watchlist',
  'overview',
];

const DEFAULT_INNER_SIDEBAR_WIDTH = 185;
const MIN_INNER_SIDEBAR_WIDTH = 135;
const MAX_INNER_SIDEBAR_WIDTH = 300;
const clampInnerWidth = (v: number) => Math.max(MIN_INNER_SIDEBAR_WIDTH, Math.min(MAX_INNER_SIDEBAR_WIDTH, Math.round(v)));

export function dispatchInspectSignal(payload: InspectedSignalPayload): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent<InspectedSignalPayload>(INSPECT_SIGNAL_EVENT, { detail: payload }));
}

export function isStudioRightDockActive(): boolean {
  if (typeof document === 'undefined') return false;
  return Boolean(document.querySelector('[data-studio-right-dock]'));
}

export interface StudioRightDockProps {
  open: boolean;
  maximized: boolean;
  width: number;
  tabs: RightDockTabId[];
  activeTab: RightDockTabId;
  prefs: StudioRightDockPrefs;
  recentSignals: InspectedSignalPayload[];
  onSelectRecentSignal: (sig: InspectedSignalPayload) => void;
  onRemoveRecentSignal?: (sig: InspectedSignalPayload) => void;
  onSelectTab: (tab: RightDockTabId) => void;
  onAddTab: (tab: RightDockTabId) => void;
  onCloseTab: (tab: RightDockTabId) => void;
  onMinimize: () => void;
  onToggleMaximize: () => void;
  onResetWidth: () => void;
  onUpdatePrefs: (patch: Partial<StudioRightDockPrefs>) => void;
  onNavigateModule: (moduleId: string) => void;
  onToggleLeftDock?: () => void;
  onToggleSplit?: () => void;
  leftDockOpen?: boolean;
  splitOpen?: boolean;
}

function fmtNum(v: unknown, digits = 2): string {
  const n = typeof v === 'number' ? v : Number(v);
  if (!Number.isFinite(n)) return '—';
  return n.toFixed(digits);
}

export function OrdersMiniTab({ onNavigate }: { onNavigate: () => void }) {
  const ctxClient = useContext(QueryClientContext);
  const query = useQuery<any>(
    {
      queryKey: ['studio-right-dock-orders'],
      queryFn: () => api.get('/api/v1/kite/orders'),
      enabled: Boolean(ctxClient),
      refetchInterval: 15_000,
      staleTime: 10_000,
    },
    ctxClient ?? FALLBACK_CLIENT,
  );
  const rows: any[] = useMemo(() => {
    const raw = query.data;
    if (Array.isArray(raw)) return raw;
    if (Array.isArray(raw?.orders)) return raw.orders;
    if (Array.isArray(raw?.data)) return raw.data;
    return [];
  }, [query.data]);

  return (
    <div className="srd-panel">
      <div className="srd-panel-head">
        <span>Orders ({rows.length})</span>
        <button type="button" className="srd-link-btn" onClick={onNavigate}>Open full →</button>
      </div>
      {query.isLoading && <p className="srd-muted">Loading orders…</p>}
      {!query.isLoading && rows.length === 0 && (
        <p className="srd-muted">No broker orders placed in the current session.</p>
      )}
      {rows.slice(0, 25).map((ord, idx) => {
        const side = String(ord.transaction_type || ord.side || '').toUpperCase();
        const status = String(ord.status || '').toUpperCase();
        const price = ord.average_price || ord.price || ord.trigger_price;
        return (
          <div key={ord.order_id || idx} className="srd-mini-row">
            <div className="srd-mini-left">
              <strong className="srd-mini-sym">{ord.tradingsymbol || ord.symbol || '—'}</strong>
              <span className="srd-mini-sub">
                {side || '—'} · Qty {ord.quantity ?? '—'} · {status || '—'}
              </span>
            </div>
            <div className="srd-mini-right">
              <span className="srd-mini-val">{price ? fmtNum(price) : 'MKT'}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function PositionsMiniTab({ onNavigate }: { onNavigate: () => void }) {
  const ctxClient = useContext(QueryClientContext);
  const query = useQuery<any>(
    {
      queryKey: ['studio-right-dock-positions'],
      queryFn: () => api.get('/api/v1/kite/positions'),
      enabled: Boolean(ctxClient),
      refetchInterval: 15_000,
      staleTime: 10_000,
    },
    ctxClient ?? FALLBACK_CLIENT,
  );
  const rows: any[] = useMemo(() => {
    const raw = query.data;
    if (Array.isArray(raw)) return raw;
    if (Array.isArray(raw?.net)) return raw.net;
    if (Array.isArray(raw?.positions?.net)) return raw.positions.net;
    if (Array.isArray(raw?.data)) return raw.data;
    return [];
  }, [query.data]);

  const totalPnl = useMemo(
    () => rows.reduce((sum, pos) => sum + Number(pos.pnl ?? pos.m2m ?? 0), 0),
    [rows],
  );
  const totalTone = totalPnl > 0 ? 'srd-pos' : totalPnl < 0 ? 'srd-neg' : '';

  return (
    <div className="srd-panel">
      <div className="srd-panel-head">
        <span>Positions ({rows.length})</span>
        <button type="button" className="srd-link-btn" onClick={onNavigate}>Open full →</button>
      </div>
      {rows.length > 0 && (
        <div className="srd-summary-bar">
          <span>Net P&amp;L</span>
          <strong className={totalTone}>{totalPnl > 0 ? '+' : ''}{fmtNum(totalPnl)}</strong>
        </div>
      )}
      {query.isLoading && <p className="srd-muted">Loading positions…</p>}
      {!query.isLoading && rows.length === 0 && (
        <p className="srd-muted">Flat — no open positions right now.</p>
      )}
      {rows.slice(0, 25).map((pos, idx) => {
        const pnl = Number(pos.pnl ?? pos.m2m ?? 0);
        const tone = pnl > 0 ? 'srd-pos' : pnl < 0 ? 'srd-neg' : '';
        return (
          <div key={`${pos.tradingsymbol || pos.symbol || idx}-${idx}`} className="srd-mini-row">
            <div className="srd-mini-left">
              <strong className="srd-mini-sym">{pos.tradingsymbol || pos.symbol || '—'}</strong>
              <span className="srd-mini-sub">
                Qty {pos.quantity ?? 0} · Avg {fmtNum(pos.average_price)}
              </span>
            </div>
            <div className="srd-mini-right">
              <span className={`srd-mini-val ${tone}`}>
                {pnl > 0 ? '+' : ''}{fmtNum(pnl)}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function HoldingsMiniTab({ onNavigate }: { onNavigate: () => void }) {
  const ctxClient = useContext(QueryClientContext);
  const query = useQuery<any>(
    {
      queryKey: ['studio-right-dock-holdings'],
      queryFn: () => api.get('/api/v1/kite/holdings'),
      enabled: Boolean(ctxClient),
      staleTime: 30_000,
    },
    ctxClient ?? FALLBACK_CLIENT,
  );
  const rows: any[] = useMemo(() => {
    const raw = query.data;
    if (Array.isArray(raw)) return raw;
    if (Array.isArray(raw?.holdings)) return raw.holdings;
    if (Array.isArray(raw?.data)) return raw.data;
    return [];
  }, [query.data]);

  const totalHoldingsPnl = useMemo(
    () => rows.reduce((sum, h) => sum + Number(h.pnl ?? 0), 0),
    [rows],
  );
  const holdingsTone = totalHoldingsPnl > 0 ? 'srd-pos' : totalHoldingsPnl < 0 ? 'srd-neg' : '';

  return (
    <div className="srd-panel">
      <div className="srd-panel-head">
        <span>Holdings ({rows.length})</span>
        <button type="button" className="srd-link-btn" onClick={onNavigate}>Open full →</button>
      </div>
      {rows.length > 0 && (
        <div className="srd-summary-bar">
          <span>Total P&amp;L</span>
          <strong className={holdingsTone}>{totalHoldingsPnl > 0 ? '+' : ''}{fmtNum(totalHoldingsPnl)}</strong>
        </div>
      )}
      {query.isLoading && <p className="srd-muted">Loading holdings…</p>}
      {!query.isLoading && rows.length === 0 && (
        <p className="srd-muted">No holdings returned for this account.</p>
      )}
      {rows.slice(0, 25).map((h, idx) => {
        const pnl = Number(h.pnl ?? 0);
        const tone = pnl > 0 ? 'srd-pos' : pnl < 0 ? 'srd-neg' : '';
        return (
          <div key={`${h.tradingsymbol || h.symbol || idx}-${idx}`} className="srd-mini-row">
            <div className="srd-mini-left">
              <strong className="srd-mini-sym">{h.tradingsymbol || h.symbol || '—'}</strong>
              <span className="srd-mini-sub">
                Qty {h.quantity ?? 0} · Avg {fmtNum(h.average_price)}
              </span>
            </div>
            <div className="srd-mini-right">
              <span className={`srd-mini-val ${tone}`}>
                {pnl > 0 ? '+' : ''}{fmtNum(pnl)}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function WatchlistMiniTab({ onNavigate }: { onNavigate: () => void }) {
  const ctxClient = useContext(QueryClientContext);
  const query = useQuery<any>(
    {
      queryKey: ['studio-right-dock-watchlist'],
      queryFn: () => api.get('/api/v1/kite/watchlist'),
      enabled: Boolean(ctxClient),
      staleTime: 20_000,
    },
    ctxClient ?? FALLBACK_CLIENT,
  );
  const rows: any[] = useMemo(() => {
    const raw = query.data;
    if (Array.isArray(raw)) return raw;
    if (Array.isArray(raw?.items)) return raw.items;
    if (Array.isArray(raw?.watchlist)) return raw.watchlist;
    if (Array.isArray(raw?.data)) return raw.data;
    return [];
  }, [query.data]);

  return (
    <div className="srd-panel">
      <div className="srd-panel-head">
        <span>Watchlist ({rows.length})</span>
        <button type="button" className="srd-link-btn" onClick={onNavigate}>Open full →</button>
      </div>
      {query.isLoading && <p className="srd-muted">Loading watchlist…</p>}
      {!query.isLoading && rows.length === 0 && (
        <p className="srd-muted">No symbols in watchlist yet.</p>
      )}
      {rows.slice(0, 25).map((item, idx) => {
        const sym = typeof item === 'string' ? item : item.tradingsymbol || item.symbol || item.instrument_key || '—';
        const ltp = typeof item === 'object' ? item.last_price ?? item.ltp : null;
        return (
          <div key={`${sym}-${idx}`} className="srd-mini-row">
            <div className="srd-mini-left">
              <strong className="srd-mini-sym">{sym}</strong>
              {typeof item === 'object' && item.exchange && (
                <span className="srd-mini-sub">{item.exchange}</span>
              )}
            </div>
            <div className="srd-mini-right">
              <span className="srd-mini-val">{ltp != null ? fmtNum(ltp) : '—'}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function parseMetricNum(val: string | undefined): number | null {
  if (!val) return null;
  const cleaned = val.replace(/[^0-9.\-]/g, '');
  if (!cleaned) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

function buildRangeGeometry(sig: InspectedSignalPayload): {
  sl: number;
  entry: number;
  target: number;
  ltp: number;
  slPct: number;
  entryPct: number;
  targetPct: number;
  ltpPct: number;
} | null {
  const sl = parseMetricNum(sig.metrics.find((m) => m.label.toLowerCase().includes('stop'))?.value);
  const entry = parseMetricNum(sig.metrics.find((m) => m.label.toLowerCase() === 'entry')?.value);
  const target = parseMetricNum(sig.metrics.find((m) => m.label.toLowerCase().startsWith('target'))?.value);
  const ltp = parseMetricNum(sig.priceValue);
  if (sl == null || entry == null || target == null || ltp == null) return null;
  const min = Math.min(sl, entry, target, ltp);
  const max = Math.max(sl, entry, target, ltp);
  const span = max - min;
  if (!(span > 0)) return null;
  const pct = (v: number) => Math.max(2, Math.min(98, ((v - min) / span) * 100));
  return { sl, entry, target, ltp, slPct: pct(sl), entryPct: pct(entry), targetPct: pct(target), ltpPct: pct(ltp) };
}

function readInnerOpen(): boolean {
  try {
    const raw = localStorage.getItem('sterling.arc.rightInnerSidebarOpen');
    return raw === null ? true : raw === '1';
  } catch {
    return true;
  }
}

function readInnerWidth(): number {
  try {
    const n = Number(localStorage.getItem('sterling.arc.rightInnerSidebarWidth'));
    return Number.isFinite(n) && n > 0 ? clampInnerWidth(n) : DEFAULT_INNER_SIDEBAR_WIDTH;
  } catch {
    return DEFAULT_INNER_SIDEBAR_WIDTH;
  }
}

export function StudioRightDock({
  open,
  maximized,
  width,
  tabs,
  activeTab,
  prefs,
  recentSignals,
  onSelectRecentSignal,
  onRemoveRecentSignal,
  onSelectTab,
  onAddTab,
  onCloseTab,
  onMinimize,
  onToggleMaximize,
  onResetWidth,
  onUpdatePrefs,
  onNavigateModule,
  onToggleLeftDock,
  onToggleSplit,
  leftDockOpen,
  splitOpen,
}: StudioRightDockProps) {
  const [inspected, setInspected] = useState<InspectedSignalPayload | null>(null);
  const [launcherQuery, setLauncherQuery] = useState('');
  const [launcherIdx, setLauncherIdx] = useState(0);
  const [symbolCopied, setSymbolCopied] = useState(false);
  const [chartOpen, setChartOpen] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [innerOpen, setInnerOpen] = useState<boolean>(readInnerOpen);
  const [innerWidth, setInnerWidth] = useState<number>(readInnerWidth);
  const [draggingInner, setDraggingInner] = useState(false);
  const settingsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onInspect = (ev: Event) => {
      const detail = (ev as CustomEvent<InspectedSignalPayload>).detail;
      if (!detail) return;
      setInspected(detail);
      if (prefs.autoInspect) {
        onAddTab('inspector');
        onSelectTab('inspector');
      }
    };
    const onClear = () => setInspected(null);
    const onResetLayout = () => {
      setInnerWidth(DEFAULT_INNER_SIDEBAR_WIDTH);
      setInnerOpen(true);
      try {
        localStorage.setItem('sterling.arc.rightInnerSidebarWidth', String(DEFAULT_INNER_SIDEBAR_WIDTH));
        localStorage.setItem('sterling.arc.rightInnerSidebarOpen', '1');
      } catch {}
    };
    window.addEventListener(INSPECT_SIGNAL_EVENT, onInspect as EventListener);
    window.addEventListener(CLEAR_INSPECT_EVENT, onClear);
    window.addEventListener('sterling-reset-dock-layout', onResetLayout);
    return () => {
      window.removeEventListener(INSPECT_SIGNAL_EVENT, onInspect as EventListener);
      window.removeEventListener(CLEAR_INSPECT_EVENT, onClear);
      window.removeEventListener('sterling-reset-dock-layout', onResetLayout);
    };
  }, [onAddTab, onSelectTab, prefs.autoInspect]);

  useEffect(() => {
    if (!settingsOpen) return;
    const onDocClick = (ev: MouseEvent) => {
      const t = ev.target as Node;
      if (settingsRef.current && !settingsRef.current.contains(t)) setSettingsOpen(false);
    };
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setSettingsOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [settingsOpen]);

  const toggleInnerSidebar = useCallback(() => {
    setInnerOpen((prev) => {
      const next = !prev;
      try { localStorage.setItem('sterling.arc.rightInnerSidebarOpen', next ? '1' : '0'); } catch {}
      return next;
    });
  }, []);

  const resetInnerWidth = useCallback(() => {
    setInnerWidth(DEFAULT_INNER_SIDEBAR_WIDTH);
    try { localStorage.setItem('sterling.arc.rightInnerSidebarWidth', String(DEFAULT_INNER_SIDEBAR_WIDTH)); } catch {}
  }, []);

  const handleCopySymbol = useCallback((text: string) => {
    try { navigator.clipboard?.writeText(text); } catch {}
    setSymbolCopied(true);
    window.setTimeout(() => setSymbolCopied(false), 1200);
  }, []);

  const onInnerSplitterDown = useCallback((ev: React.PointerEvent<HTMLDivElement>) => {
    ev.preventDefault();
    const startX = ev.clientX;
    const startW = innerWidth;
    setDraggingInner(true);
    document.body.classList.add('arc-is-resizing');
    const onMove = (moveEv: PointerEvent) => {
      setInnerWidth(clampInnerWidth(startW + (startX - moveEv.clientX)));
    };
    const onUp = (upEv: PointerEvent) => {
      const next = clampInnerWidth(startW + (startX - upEv.clientX));
      setInnerWidth(next);
      try { localStorage.setItem('sterling.arc.rightInnerSidebarWidth', String(next)); } catch {}
      setDraggingInner(false);
      document.body.classList.remove('arc-is-resizing');
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }, [innerWidth]);

  const q = launcherQuery.trim().toLowerCase();
  const filteredViews = LAUNCHABLE_TABS.filter((id) => {
    if (!q) return true;
    const m = TAB_META[id];
    return m.label.toLowerCase().includes(q) || m.description.toLowerCase().includes(q);
  });
  const filteredSignals = recentSignals.filter((s) => {
    if (!q) return true;
    return s.title.toLowerCase().includes(q) || (s.subtitle || '').toLowerCase().includes(q) || s.source.toLowerCase().includes(q);
  });

  const quickCommands = useMemo(() => {
    const items = [
      { id: 'cmd-signals', label: 'Open Signals', desc: 'Go to Sector RS & Nifty Regime board', run: () => onNavigateModule('signals') },
      { id: 'cmd-orders', label: 'Open Orders Page', desc: 'Navigate full Orders module', run: () => onNavigateModule('orders') },
      { id: 'cmd-positions', label: 'Open Positions Page', desc: 'Navigate full Positions module', run: () => onNavigateModule('positions') },
      { id: 'cmd-holdings', label: 'Open Holdings Page', desc: 'Navigate full Holdings module', run: () => onNavigateModule('holdings') },
      { id: 'cmd-settings', label: 'Open Settings', desc: 'Strategy rules & preferences', run: () => onNavigateModule('connect') },
      ...(onToggleLeftDock ? [{ id: 'cmd-left', label: leftDockOpen ? 'Hide Left Sidebar (Ctrl+B)' : 'Show Left Sidebar (Ctrl+B)', desc: 'Toggle navigation dock', run: onToggleLeftDock }] : []),
      ...(onToggleSplit ? [{ id: 'cmd-split', label: splitOpen ? 'Close Split View (Ctrl+\\)' : 'Split Middle View Right (Ctrl+\\)', desc: 'View two workspace panels side by side', run: onToggleSplit }] : []),
      { id: 'cmd-max', label: maximized ? 'Restore Auxiliary Pane Width' : 'Maximize Auxiliary Pane', desc: 'Expand right dock across middle workspace', run: onToggleMaximize },
    ];
    if (!q) return items;
    return items.filter((c) => c.label.toLowerCase().includes(q) || c.desc.toLowerCase().includes(q));
  }, [leftDockOpen, maximized, onNavigateModule, onToggleLeftDock, onToggleMaximize, onToggleSplit, q, splitOpen]);

  const allLauncherActions = useMemo(() => {
    const viewActions = filteredViews.map((tabId) => ({
      key: `view:${tabId}`,
      run: () => { onAddTab(tabId); onSelectTab(tabId); },
    }));
    const sigActions = filteredSignals.slice(0, 8).map((sig) => ({
      key: `sig:${sig.source}-${sig.id}`,
      run: () => { setInspected(sig); onSelectRecentSignal(sig); onAddTab('inspector'); onSelectTab('inspector'); },
    }));
    const cmdActions = quickCommands.map((cmd) => ({
      key: `cmd:${cmd.id}`,
      run: cmd.run,
    }));
    return [...viewActions, ...sigActions, ...cmdActions];
  }, [filteredSignals, filteredViews, onAddTab, onSelectRecentSignal, onSelectTab, quickCommands]);

  const activeHeading = activeTab === 'inspector' && inspected
    ? `${inspected.title}${inspected.subtitle ? ` · ${inspected.subtitle.split('·')[0].trim()}` : ''}`
    : TAB_META[activeTab].label;

  return (
    <aside
      data-studio-right-dock={open ? (maximized ? 'maximized' : 'open') : 'minimized'}
      className={`srd-dock${maximized ? ' is-maximized' : ''}`}
      aria-label="Auxiliary dock"
      style={open ? (maximized ? undefined : { width: `${width}px` }) : { display: 'none' }}
    >
      {/* Top tab bar (Antigravity-style) */}
      <div className="srd-header">
        <div className="srd-tabs" role="tablist" aria-label="Right dock tabs">
          {tabs.map((tabId) => {
            const isActive = tabId === activeTab;
            const showDot = tabId === 'inspector' && Boolean(inspected);
            return (
              <div
                key={tabId}
                className={`srd-tab ${isActive ? 'is-active' : ''}`}
                role="presentation"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  className="srd-tab-btn"
                  onClick={() => onSelectTab(tabId)}
                >
                  {showDot && <span className="srd-tab-dot" data-tone={inspected!.sideTone} aria-hidden="true" />}
                  {TAB_META[tabId].label}
                </button>
                {tabs.length > 1 && (
                  <button
                    type="button"
                    className="srd-tab-close"
                    aria-label={`Close ${TAB_META[tabId].label} tab`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onCloseTab(tabId);
                    }}
                  >
                    ×
                  </button>
                )}
              </div>
            );
          })}

          <button
            type="button"
            className="srd-icon-btn"
            aria-label="New right dock tab"
            title="New Tab"
            onClick={() => {
              onAddTab('new-tab');
              onSelectTab('new-tab');
            }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>
        </div>

        <div className="srd-actions">
          <button
            type="button"
            className={`srd-icon-btn${maximized ? ' is-active' : ''}`}
            aria-label={maximized ? 'Restore right dock size' : 'Maximize right dock'}
            title={maximized ? 'Restore Pane' : 'Maximize Pane'}
            onClick={onToggleMaximize}
          >
            {maximized ? (
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="4 14 10 14 10 20" />
                <polyline points="20 10 14 10 14 4" />
                <line x1="14" y1="10" x2="21" y2="3" />
                <line x1="3" y1="21" x2="10" y2="14" />
              </svg>
            ) : (
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="15 3 21 3 21 9" />
                <polyline points="9 21 3 21 3 15" />
                <line x1="21" y1="3" x2="14" y2="10" />
                <line x1="3" y1="21" x2="10" y2="14" />
              </svg>
            )}
          </button>

          <button
            type="button"
            className="srd-icon-btn"
            aria-label="Toggle Auxiliary Pane (Ctrl+Shift+B)"
            title="Toggle Auxiliary Pane (Ctrl+Shift+B)"
            onClick={onMinimize}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="16" rx="2" />
              <line x1="15" y1="4" x2="15" y2="20" />
            </svg>
          </button>
        </div>
      </div>

      {/* Sub-heading strip inside Right Dock (Antigravity-style heading + ⋮ + Toggle inner sidebar) */}
      {activeTab !== 'new-tab' && !(activeTab === 'inspector' && inspected) && (
      <div className="srd-subheader" onDoubleClick={onToggleMaximize} title="Double-click to maximize or restore">
        <span className="srd-subheader-title" title={activeHeading}>{activeHeading}</span>
        <div className="srd-subheader-actions">
          <div className="srd-popover-wrap" ref={settingsRef}>
            <button
              type="button"
              className="srd-icon-btn"
              aria-label="Right dock settings"
              aria-expanded={settingsOpen}
              title="Dock settings"
              onClick={() => setSettingsOpen((v) => !v)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <circle cx="12" cy="5" r="1.4" fill="currentColor" stroke="none" />
                <circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" />
                <circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none" />
              </svg>
            </button>
            {settingsOpen && (
              <div className="srd-popover srd-popover--settings" role="dialog" aria-label="Right dock configuration">
                <div className="srd-setting-title">Right Dock Settings</div>
                <label className="srd-setting-row">
                  <span>Default tab</span>
                  <select
                    value={prefs.defaultTab}
                    onChange={(e) => onUpdatePrefs({ defaultTab: e.target.value as Exclude<RightDockTabId, 'new-tab'> })}
                  >
                    {LAUNCHABLE_TABS.map((id) => (
                      <option key={id} value={id}>{TAB_META[id].label}</option>
                    ))}
                  </select>
                </label>
                <label className="srd-setting-check">
                  <input
                    type="checkbox"
                    checked={prefs.autoInspect}
                    onChange={(e) => onUpdatePrefs({ autoInspect: e.target.checked })}
                  />
                  <span>Auto-focus Inspector on signal click</span>
                </label>
                <div className="srd-setting-actions">
                  <button
                    type="button"
                    className="srd-setting-btn"
                    onClick={() => {
                      onResetWidth();
                      resetInnerWidth();
                      setInnerOpen(true);
                      try { localStorage.setItem('sterling.arc.rightInnerSidebarOpen', '1'); } catch {}
                      if (onToggleLeftDock && !leftDockOpen) onToggleLeftDock();
                      setSettingsOpen(false);
                    }}
                  >
                    Reset layout
                  </button>
                  <button
                    type="button"
                    className="srd-setting-btn"
                    onClick={() => {
                      setSettingsOpen(false);
                      onMinimize();
                    }}
                  >
                    Hide pane
                  </button>
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            className={`srd-icon-btn${innerOpen ? ' is-active' : ''}`}
            aria-label="Toggle sidebar inside right dock"
            aria-pressed={innerOpen}
            title="Toggle sidebar"
            onClick={toggleInnerSidebar}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="16" rx="2" />
              <line x1="15" y1="4" x2="15" y2="20" />
              <line x1="17.5" y1="8.5" x2="19" y2="8.5" />
              <line x1="17.5" y1="12" x2="19" y2="12" />
              <line x1="17.5" y1="15.5" x2="19" y2="15.5" />
            </svg>
          </button>
        </div>
      </div>
      )}

      {/* Main split container: Content | Resizable Inner Sidebar */}
      <div className="srd-split-body">
        <div className="srd-body">
          {activeTab === 'new-tab' && (
            <div className="srd-launcher">
              <input
                type="search"
                className="srd-launcher-search"
                placeholder="Search tabs, signals, views, commands… (↑↓ Enter)"
                aria-label="Search tabs, signals, views, and commands"
                value={launcherQuery}
                onChange={(e) => { setLauncherQuery(e.target.value); setLauncherIdx(0); }}
                onKeyDown={(e) => {
                  if (e.key === 'Escape' && launcherQuery) {
                    e.preventDefault();
                    e.stopPropagation();
                    setLauncherQuery('');
                    setLauncherIdx(0);
                    return;
                  }
                  if (allLauncherActions.length === 0) return;
                  if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    setLauncherIdx((i) => (i + 1) % allLauncherActions.length);
                  } else if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    setLauncherIdx((i) => (i - 1 + allLauncherActions.length) % allLauncherActions.length);
                  } else if (e.key === 'Enter') {
                    e.preventDefault();
                    const picked = allLauncherActions[Math.min(launcherIdx, allLauncherActions.length - 1)];
                    picked?.run();
                  }
                }}
                autoFocus
              />

              {q && allLauncherActions.length === 0 && (
                <div className="srd-launcher-empty">
                  <p>No matches for &ldquo;{launcherQuery.trim()}&rdquo;</p>
                  <button
                    type="button"
                    className="srd-btn"
                    onClick={() => { setLauncherQuery(''); setLauncherIdx(0); }}
                  >
                    Clear search
                  </button>
                </div>
              )}

              <div className="srd-launcher-group">
                {filteredViews.map((tabId, idx) => (
                  <button
                    key={tabId}
                    type="button"
                    className={`srd-launcher-item${launcherIdx === idx ? ' is-highlighted' : ''}`}
                    onMouseEnter={() => setLauncherIdx(idx)}
                    onClick={() => {
                      onAddTab(tabId);
                      onSelectTab(tabId);
                    }}
                  >
                    <strong>{TAB_META[tabId].label}</strong>
                    <span>{TAB_META[tabId].description}</span>
                  </button>
                ))}
              </div>

              <div className="srd-launcher-section">
                <div className="srd-launcher-heading">
                  <span>Recent Signals</span>
                  <span className="srd-count-badge">{filteredSignals.length}</span>
                </div>
                {filteredSignals.length === 0 ? (
                  <p className="srd-muted">No inspected signals yet — click any row in Sector RS or Nifty Regime.</p>
                ) : (
                  filteredSignals.slice(0, 8).map((sig, idx) => {
                    const flatIdx = filteredViews.length + idx;
                    return (
                      <button
                        key={`${sig.source}-${sig.id}`}
                        type="button"
                        className={`srd-launcher-item${launcherIdx === flatIdx ? ' is-highlighted' : ''}`}
                        onMouseEnter={() => setLauncherIdx(flatIdx)}
                        onClick={() => {
                          setInspected(sig);
                          onSelectRecentSignal(sig);
                          onAddTab('inspector');
                          onSelectTab('inspector');
                        }}
                      >
                        <strong>{sig.title}</strong>
                        <span>{sig.sideLabel} · {sig.statusLabel}</span>
                      </button>
                    );
                  })
                )}
              </div>

              <div className="srd-launcher-section">
                <div className="srd-launcher-heading">
                  <span>Quick Commands</span>
                  <span className="srd-count-badge">{quickCommands.length}</span>
                </div>
                {quickCommands.map((cmd, idx) => {
                  const flatIdx = filteredViews.length + Math.min(filteredSignals.length, 8) + idx;
                  return (
                    <button
                      key={cmd.id}
                      type="button"
                      className={`srd-launcher-item${launcherIdx === flatIdx ? ' is-highlighted' : ''}`}
                      onMouseEnter={() => setLauncherIdx(flatIdx)}
                      onClick={cmd.run}
                    >
                      <strong>{cmd.label}</strong>
                      <span>{cmd.desc}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {activeTab === 'inspector' && (
            inspected ? (() => {
              const range = buildRangeGeometry(inspected);
              return (
              <div key={inspected.id} className={`srd-panel srd-panel--insp srd-panel--${inspected.sideTone}`}>
                <div className="srd-insp-head">
                  <div className="srd-insp-title-block">
                    <div className="srd-insp-title-row">
                      <h3 className="srd-insp-title">{inspected.title}</h3>
                      <button
                        type="button"
                        className="srd-copy-sym-btn"
                        aria-label="Copy symbol"
                        title="Copy symbol"
                        onClick={() => handleCopySymbol(inspected.orderSymbol || inspected.title)}
                      >
                        {symbolCopied ? '✓' : (
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect x="9" y="9" width="13" height="13" rx="2" />
                            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
                          </svg>
                        )}
                      </button>
                    </div>
                    {inspected.subtitle && <div className="srd-insp-sub">{inspected.subtitle}</div>}
                  </div>
                  <button
                    type="button"
                    className="srd-icon-btn"
                    aria-label="Clear inspected signal"
                    onClick={() => setInspected(null)}
                  >
                    ×
                  </button>
                </div>

                <div className="srd-badges">
                  <span className={`srd-pill srd-pill--${inspected.sideTone}`}>{inspected.sideLabel}</span>
                  <span className={`srd-pill srd-pill--status-${inspected.statusTone ?? 'neutral'}`}>{inspected.statusLabel}</span>
                  {inspected.badges?.map((b) => (
                    <span key={b} className="srd-pill srd-pill--meta">{b}</span>
                  ))}
                </div>

                <div className="srd-hero">
                  <div>
                    <span className="srd-hero-label">{inspected.priceLabel}</span>
                    <div className="srd-hero-price">{inspected.priceValue}</div>
                  </div>
                  {inspected.deltaText && (
                    <span className={`srd-hero-delta ${inspected.deltaTone === 'pos' ? 'srd-pos' : inspected.deltaTone === 'neg' ? 'srd-neg' : ''}`}>
                      {inspected.deltaText}
                    </span>
                  )}
                </div>

                {range && (() => {
                  const slDistPct = range.ltp > 0 ? ((range.sl - range.ltp) / range.ltp) * 100 : null;
                  const tgtDistPct = range.ltp > 0 ? ((range.target - range.ltp) / range.ltp) * 100 : null;
                  const fmtDist = (p: number | null) => p == null ? '' : ` (${p >= 0 ? '+' : ''}${p.toFixed(1)}%)`;
                  return (
                  <div className="srd-range-card" aria-label="Stop loss, entry, live price, and target range">
                    <div className="srd-range-labels">
                      <span className="srd-neg">SL {range.sl.toFixed(2)}{fmtDist(slDistPct)}</span>
                      <span>Entry {range.entry.toFixed(2)}</span>
                      <span className="srd-pos">TGT {range.target.toFixed(2)}{fmtDist(tgtDistPct)}</span>
                    </div>
                    <div className="srd-range-track">
                      <div
                        className="srd-range-risk"
                        style={{
                          left: `${Math.min(range.slPct, range.entryPct)}%`,
                          width: `${Math.abs(range.entryPct - range.slPct)}%`,
                        }}
                      />
                      <div
                        className="srd-range-reward"
                        style={{
                          left: `${Math.min(range.entryPct, range.targetPct)}%`,
                          width: `${Math.abs(range.targetPct - range.entryPct)}%`,
                        }}
                      />
                      <span className="srd-range-entry-tick" style={{ left: `${range.entryPct}%` }} title={`Entry ${range.entry.toFixed(2)}`} />
                      <span
                        className={`srd-range-ltp-pin srd-range-ltp-pin--${inspected.sideTone}`}
                        style={{ left: `${range.ltpPct}%` }}
                        title={`LTP ${range.ltp.toFixed(2)}`}
                      />
                    </div>
                  </div>
                  );
                })()}

                {inspected.metrics.length > 0 && (
                  <dl className="srd-metrics">
                    {inspected.metrics.map((m) => (
                      <div key={m.label} className="srd-metric-cell">
                        <dt>{m.label}</dt>
                        <dd className={m.tone === 'pos' ? 'srd-pos' : m.tone === 'neg' ? 'srd-neg' : ''}>{m.value}</dd>
                      </div>
                    ))}
                  </dl>
                )}

                {inspected.reason && (
                  <div className="srd-note">
                    <div className="srd-note-label">Setup Note</div>
                    <p>{inspected.reason}</p>
                  </div>
                )}

                {(inspected.chartSymbol || inspected.orderSymbol) && (
                  <div className="srd-chart-embed" aria-label={`Live chart for ${inspected.chartSymbol || inspected.orderSymbol}`}>
                    <div className="srd-chart-embed-head">
                      <span>Chart</span>
                      <button
                        type="button"
                        className="srd-icon-btn"
                        aria-label={chartOpen ? 'Hide chart' : 'Show chart'}
                        title={chartOpen ? 'Close chart' : 'Open chart'}
                        onClick={() => setChartOpen((v) => !v)}
                      >
                        {chartOpen ? '×' : '+'}
                      </button>
                    </div>
                    {chartOpen && (
                      <Suspense fallback={<div className="srd-chart-loading">Loading chart…</div>}>
                        <LazyInstrumentPane
                          key={inspected.chartSymbol || inspected.orderSymbol}
                          symbol={(inspected.chartSymbol || inspected.orderSymbol)!}
                          initialTab="chart"
                        />
                      </Suspense>
                    )}
                  </div>
                )}

                {(inspected.onOpenChart || (inspected.canOrder && inspected.onOrder)) && (
                  <div className="srd-insp-actions">
                    {inspected.onOpenChart && (
                      <button type="button" className="srd-btn" onClick={inspected.onOpenChart}>
                        Chart
                      </button>
                    )}
                    {inspected.canOrder && inspected.onOrder && (
                      <button
                        type="button"
                        className={`srd-btn ${inspected.sideTone === 'buy' ? 'srd-btn--buy' : 'srd-btn--sell'}`}
                        onClick={inspected.onOrder}
                      >
                        {inspected.orderLabel || (inspected.sideTone === 'buy' ? 'Manual Buy' : 'Manual Sell')}
                      </button>
                    )}
                  </div>
                )}
              </div>
              );
            })() : (
              <div className="srd-empty">
                <div className="srd-empty-title">Signal Inspector</div>
                <p>Select any row in Sector RS or Nifty Regime to inspect entry, stop loss, target, and telemetry here.</p>
                <div className="srd-empty-links">
                  <button type="button" className="srd-btn" onClick={() => { onAddTab('new-tab'); onSelectTab('new-tab'); }}>
                    Open Tab Launcher
                  </button>
                  <button type="button" className="srd-btn" onClick={() => { onAddTab('orders'); onSelectTab('orders'); }}>
                    View Orders
                  </button>
                  <button type="button" className="srd-btn" onClick={() => { onAddTab('positions'); onSelectTab('positions'); }}>
                    View Positions
                  </button>
                </div>
              </div>
            )
          )}

          {activeTab === 'orders' && <OrdersMiniTab onNavigate={() => onNavigateModule('orders')} />}
          {activeTab === 'positions' && <PositionsMiniTab onNavigate={() => onNavigateModule('positions')} />}
          {activeTab === 'holdings' && <HoldingsMiniTab onNavigate={() => onNavigateModule('holdings')} />}
          {activeTab === 'watchlist' && <WatchlistMiniTab onNavigate={() => onNavigateModule('watchlist')} />}

          {activeTab === 'overview' && (
            <div className="srd-panel">
              <div className="srd-panel-head">
                <span>Workspace Overview</span>
              </div>
              <p className="srd-muted">
                Use Ctrl+B to toggle the left sidebar, Ctrl+Shift+B to toggle this auxiliary pane, and Ctrl+\ to split the middle workspace.
              </p>
              <div className="srd-empty-links">
                {onToggleLeftDock && (
                  <button type="button" className="srd-btn" onClick={onToggleLeftDock}>
                    {leftDockOpen ? 'Hide Left Sidebar (Ctrl+B)' : 'Show Left Sidebar (Ctrl+B)'}
                  </button>
                )}
                {onToggleSplit && (
                  <button type="button" className="srd-btn" onClick={onToggleSplit}>
                    {splitOpen ? 'Close Split View' : 'Split Middle View Right'}
                  </button>
                )}
                <button type="button" className="srd-btn" onClick={() => { onAddTab('inspector'); onSelectTab('inspector'); }}>Open Inspector</button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('orders'); onSelectTab('orders'); }}>Open Orders</button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('positions'); onSelectTab('positions'); }}>Open Positions</button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('holdings'); onSelectTab('holdings'); }}>Open Holdings</button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('watchlist'); onSelectTab('watchlist'); }}>Open Watchlist</button>
              </div>
            </div>
          )}
        </div>

        {/* Resizable inner sub-window (Antigravity's Artifacts-style sidebar inside right dock) */}
        {innerOpen && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize right dock sidebar"
            title="Drag to resize · Double-click to reset"
            className={`srd-inner-splitter${draggingInner ? ' is-dragging' : ''}`}
            onPointerDown={onInnerSplitterDown}
            onDoubleClick={resetInnerWidth}
          />
        )}
        <nav
          className={`srd-inner-sidebar${innerOpen ? '' : ' is-collapsed'}`}
          aria-label="Dock items"
          aria-hidden={!innerOpen}
          style={innerOpen ? { width: `${innerWidth}px` } : { width: '0px' }}
        >
              <div className="srd-inner-heading">Views</div>
              {LAUNCHABLE_TABS.map((id) => (
                <button
                  key={id}
                  type="button"
                  className={`srd-inner-item${activeTab === id ? ' is-active' : ''}`}
                  onClick={() => {
                    onAddTab(id);
                    onSelectTab(id);
                  }}
                >
                  {TAB_META[id].label}
                </button>
              ))}

              <div className="srd-inner-heading srd-inner-heading--spaced">
                Signals ({recentSignals.length})
              </div>
              {recentSignals.length === 0 ? (
                <div className="srd-inner-empty">Click a signal row</div>
              ) : (
                recentSignals.slice(0, 12).map((sig) => (
                  <div
                    key={`${sig.source}-${sig.id}`}
                    className={`srd-inner-sig-row${activeTab === 'inspector' && inspected?.id === sig.id ? ' is-active' : ''}`}
                  >
                    <button
                      type="button"
                      className={`srd-inner-item${activeTab === 'inspector' && inspected?.id === sig.id ? ' is-active' : ''}`}
                      title={sig.subtitle || sig.title}
                      onClick={() => {
                        setInspected(sig);
                        onSelectRecentSignal(sig);
                        onAddTab('inspector');
                        onSelectTab('inspector');
                      }}
                    >
                      <span className="srd-inner-dot" data-tone={sig.sideTone} />
                      <span className="srd-inner-label">{sig.title}</span>
                    </button>
                    {onRemoveRecentSignal && (
                      <button
                        type="button"
                        className="srd-inner-remove"
                        aria-label={`Remove ${sig.title}`}
                        title={`Remove ${sig.title}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onRemoveRecentSignal(sig);
                          if (inspected?.source === sig.source && inspected?.id === sig.id) {
                            setInspected(null);
                          }
                        }}
                      >
                        ×
                      </button>
                    )}
                  </div>
                ))
              )}
            </nav>
      </div>
    </aside>
  );
}
