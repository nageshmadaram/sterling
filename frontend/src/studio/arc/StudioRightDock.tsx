import { useContext, useEffect, useMemo, useRef, useState } from 'react';
import { QueryClient, QueryClientContext, useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';

export type RightDockTabId = 'inspector' | 'orders' | 'positions' | 'watchlist' | 'overview';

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
  defaultTab: RightDockTabId;
  autoInspect: boolean;
}

export const INSPECT_SIGNAL_EVENT = 'sterling-inspect-signal';
export const CLEAR_INSPECT_EVENT = 'sterling-clear-inspect-signal';

const FALLBACK_CLIENT = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

const TAB_META: Record<RightDockTabId, { label: string; description: string }> = {
  inspector: { label: 'Inspector', description: 'Signal levels, telemetry & quick actions' },
  orders: { label: 'Orders', description: 'Live broker order book snapshot' },
  positions: { label: 'Positions', description: 'Open & intraday positions snapshot' },
  watchlist: { label: 'Watchlist', description: 'Tracked instruments & quick jump' },
  overview: { label: 'Overview', description: 'Dock shortcuts & quick navigation' },
};

const ALL_TABS: RightDockTabId[] = ['inspector', 'orders', 'positions', 'watchlist', 'overview'];

export function dispatchInspectSignal(payload: InspectedSignalPayload): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent<InspectedSignalPayload>(INSPECT_SIGNAL_EVENT, { detail: payload }));
}

export function isStudioRightDockActive(): boolean {
  if (typeof document === 'undefined') return false;
  return Boolean(document.querySelector('[data-studio-right-dock]'));
}

interface StudioRightDockProps {
  open: boolean;
  width: number;
  tabs: RightDockTabId[];
  activeTab: RightDockTabId;
  prefs: StudioRightDockPrefs;
  onSelectTab: (tab: RightDockTabId) => void;
  onAddTab: (tab: RightDockTabId) => void;
  onCloseTab: (tab: RightDockTabId) => void;
  onMinimize: () => void;
  onResetWidth: () => void;
  onUpdatePrefs: (patch: Partial<StudioRightDockPrefs>) => void;
  onNavigateModule: (moduleId: string) => void;
  onToggleLeftDock?: () => void;
  leftDockOpen?: boolean;
}

function fmtNum(v: unknown, digits = 2): string {
  const n = typeof v === 'number' ? v : Number(v);
  if (!Number.isFinite(n)) return '—';
  return n.toFixed(digits);
}

function OrdersMiniTab({ onNavigate }: { onNavigate: () => void }) {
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
      {rows.slice(0, 20).map((ord, idx) => {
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

function PositionsMiniTab({ onNavigate }: { onNavigate: () => void }) {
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

  return (
    <div className="srd-panel">
      <div className="srd-panel-head">
        <span>Positions ({rows.length})</span>
        <button type="button" className="srd-link-btn" onClick={onNavigate}>Open full →</button>
      </div>
      {query.isLoading && <p className="srd-muted">Loading positions…</p>}
      {!query.isLoading && rows.length === 0 && (
        <p className="srd-muted">Flat — no open positions right now.</p>
      )}
      {rows.slice(0, 20).map((pos, idx) => {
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

function WatchlistMiniTab({ onNavigate }: { onNavigate: () => void }) {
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

export function StudioRightDock({
  open,
  width,
  tabs,
  activeTab,
  prefs,
  onSelectTab,
  onAddTab,
  onCloseTab,
  onMinimize,
  onResetWidth,
  onUpdatePrefs,
  onNavigateModule,
  onToggleLeftDock,
  leftDockOpen,
}: StudioRightDockProps) {
  const [inspected, setInspected] = useState<InspectedSignalPayload | null>(null);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const addRef = useRef<HTMLDivElement>(null);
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
    window.addEventListener(INSPECT_SIGNAL_EVENT, onInspect as EventListener);
    window.addEventListener(CLEAR_INSPECT_EVENT, onClear);
    return () => {
      window.removeEventListener(INSPECT_SIGNAL_EVENT, onInspect as EventListener);
      window.removeEventListener(CLEAR_INSPECT_EVENT, onClear);
    };
  }, [onAddTab, onSelectTab, prefs.autoInspect]);

  useEffect(() => {
    if (!addMenuOpen && !settingsOpen) return;
    const onDocClick = (ev: MouseEvent) => {
      const t = ev.target as Node;
      if (addMenuOpen && addRef.current && !addRef.current.contains(t)) setAddMenuOpen(false);
      if (settingsOpen && settingsRef.current && !settingsRef.current.contains(t)) setSettingsOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [addMenuOpen, settingsOpen]);

  return (
    <aside
      data-studio-right-dock={open ? 'open' : 'minimized'}
      className="srd-dock"
      aria-label="Auxiliary dock"
      style={open ? { width: `${width}px` } : { display: 'none' }}
    >
      <div className="srd-header">
        <div className="srd-tabs" role="tablist" aria-label="Right dock tabs">
          {tabs.map((tabId) => {
            const isActive = tabId === activeTab;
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

          <div className="srd-popover-wrap" ref={addRef}>
            <button
              type="button"
              className="srd-icon-btn"
              aria-label="Add right dock tab"
              aria-expanded={addMenuOpen}
              onClick={() => {
                setSettingsOpen(false);
                setAddMenuOpen((v) => !v);
              }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>
            {addMenuOpen && (
              <div className="srd-popover srd-popover--add" role="menu" aria-label="Add tab">
                {ALL_TABS.map((tabId) => (
                  <button
                    key={tabId}
                    type="button"
                    role="menuitem"
                    className="srd-menu-item"
                    onClick={() => {
                      onAddTab(tabId);
                      onSelectTab(tabId);
                      setAddMenuOpen(false);
                    }}
                  >
                    <strong>{TAB_META[tabId].label}</strong>
                    <span>{TAB_META[tabId].description}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="srd-actions">
          <div className="srd-popover-wrap" ref={settingsRef}>
            <button
              type="button"
              className="srd-icon-btn"
              aria-label="Right dock settings"
              aria-expanded={settingsOpen}
              title="Dock settings"
              onClick={() => {
                setAddMenuOpen(false);
                setSettingsOpen((v) => !v);
              }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="3" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c0 .66.39 1.26 1 1.51H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
            </button>
            {settingsOpen && (
              <div className="srd-popover srd-popover--settings" role="dialog" aria-label="Right dock configuration">
                <div className="srd-setting-title">Right Dock Settings</div>
                <label className="srd-setting-row">
                  <span>Default tab</span>
                  <select
                    value={prefs.defaultTab}
                    onChange={(e) => onUpdatePrefs({ defaultTab: e.target.value as RightDockTabId })}
                  >
                    {ALL_TABS.map((id) => (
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
                      setSettingsOpen(false);
                    }}
                  >
                    Reset width
                  </button>
                  <button
                    type="button"
                    className="srd-setting-btn"
                    onClick={() => {
                      setSettingsOpen(false);
                      onMinimize();
                    }}
                  >
                    Minimize dock
                  </button>
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            className="srd-icon-btn"
            aria-label="Minimize right dock"
            title="Minimize auxiliary dock"
            onClick={onMinimize}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="16" rx="2" />
              <line x1="15" y1="4" x2="15" y2="20" />
              <path d="M9 12h3m-1.5-1.5L12 12l-1.5 1.5" />
            </svg>
          </button>
        </div>
      </div>

      <div className="srd-body">
        {activeTab === 'inspector' && (
          inspected ? (
            <div className="srd-panel">
              <div className="srd-insp-head">
                <div>
                  <h3 className="srd-insp-title">{inspected.title}</h3>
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
          ) : (
            <div className="srd-empty">
              <div className="srd-empty-title">Signal Inspector</div>
              <p>Select any row in Sector RS or Nifty Regime to inspect entry, stop loss, target, and telemetry here without expanding the list.</p>
              <div className="srd-empty-links">
                <button type="button" className="srd-btn" onClick={() => { onAddTab('orders'); onSelectTab('orders'); }}>
                  View Orders
                </button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('positions'); onSelectTab('positions'); }}>
                  View Positions
                </button>
                <button type="button" className="srd-btn" onClick={() => { onAddTab('watchlist'); onSelectTab('watchlist'); }}>
                  View Watchlist
                </button>
              </div>
            </div>
          )
        )}

        {activeTab === 'orders' && <OrdersMiniTab onNavigate={() => onNavigateModule('orders')} />}
        {activeTab === 'positions' && <PositionsMiniTab onNavigate={() => onNavigateModule('positions')} />}
        {activeTab === 'watchlist' && <WatchlistMiniTab onNavigate={() => onNavigateModule('watchlist')} />}

        {activeTab === 'overview' && (
          <div className="srd-panel">
            <div className="srd-panel-head">
              <span>Workspace Docks</span>
            </div>
            <p className="srd-muted">
              Drag the divider between the middle workspace and this right dock to resize. Use the header toggle to hide or show the left navigation bar.
            </p>
            <div className="srd-empty-links">
              {onToggleLeftDock && (
                <button type="button" className="srd-btn" onClick={onToggleLeftDock}>
                  {leftDockOpen ? 'Hide Left Dock' : 'Show Left Dock'}
                </button>
              )}
              <button type="button" className="srd-btn" onClick={() => onNavigateModule('signals')}>
                Go to Signals
              </button>
              <button type="button" className="srd-btn" onClick={() => onNavigateModule('orders')}>
                Go to Orders
              </button>
              <button type="button" className="srd-btn" onClick={() => onNavigateModule('positions')}>
                Go to Positions
              </button>
              <button type="button" className="srd-btn" onClick={() => onNavigateModule('holdings')}>
                Go to Holdings
              </button>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
