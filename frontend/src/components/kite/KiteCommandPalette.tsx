import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useEditionStore} from '../../studio/editionStore';
import {StudioCommandHeader} from '../../studio/arc/StudioNavigationDialog';
import {NavigationIcon} from './NavigationIcon';
import {NAV_OPTIONS,canOpenKiteNavigation} from '../../store/useExperienceOptions';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import { useState, useEffect, useRef, useContext, useMemo } from 'react';
import { QueryClientContext } from '@tanstack/react-query';
import { useDebounced } from '../../hooks/useDebounced';
import { useKiteInstrumentSearch } from '../../hooks/useKite';
import { formatInstrument, parseInstrument } from '../../lib/instrument';
import type { KiteInstrument } from '../../types/kite';
import { k } from '../../styles/kiteUI';
import { NavItem } from './KiteLayout';
import { toggleKiteStatusCard } from '../../store/useKiteStatusCardStore';
import { useArchivedTools } from '../../hooks/useArchivedTools';

export interface CommandItem {
  id: string;
  category: 'Symbols' | 'Navigation' | 'Docks' | 'Actions';
  title: string;
  subtitle?: string;
  badge?: string;
  icon?: string;
  shortcut?: string;
  onSelect: () => void;
}

interface KiteCommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onNavClick: (nav: NavItem) => void;
  onOpenChart?: (symbol: string) => void;
  onToggleDock?: (dock: 'watchlist' | 'signals' | 'terminal') => void;
}

const DEFAULT_SYMBOLS = [
  { symbol: 'NSE:NIFTY 50', name: 'NIFTY 50 Index', exchange: 'NSE' },
  { symbol: 'NSE:NIFTY BANK', name: 'BANKNIFTY Index', exchange: 'NSE' },
  { symbol: 'NSE:FINNIFTY', name: 'FINNIFTY Index', exchange: 'NSE' },
  { symbol: 'NSE:MIDCPNIFTY', name: 'MIDCPNIFTY Index', exchange: 'NSE' },
  { symbol: 'NSE:RELIANCE', name: 'Reliance Industries Ltd', exchange: 'NSE' },
  { symbol: 'NSE:TCS', name: 'Tata Consultancy Services', exchange: 'NSE' },
  { symbol: 'NSE:INFY', name: 'Infosys Limited', exchange: 'NSE' },
  { symbol: 'NSE:HDFCBANK', name: 'HDFC Bank Ltd', exchange: 'NSE' },
  { symbol: 'NSE:ICICIBANK', name: 'ICICI Bank Ltd', exchange: 'NSE' },
  { symbol: 'NSE:SBIN', name: 'State Bank of India', exchange: 'NSE' },
];

function formatLiveInstrument(inst: KiteInstrument): { title: string; subtitle: string; badge: string } {
  const exch = (inst.exchange || 'NSE').toUpperCase();
  const ts = inst.tradingsymbol || '';
  const parsed = parseInstrument(ts);
  const pretty = formatInstrument(ts) || ts;
  const expiryBits: string[] = [];
  if (parsed?.isWeekly && parsed.day && parsed.month) {
    expiryBits.push(`${String(parsed.day).padStart(2, '0')} ${parsed.month} WEEKLY`);
  } else if (inst.expiry) {
    expiryBits.push(inst.expiry);
  }
  if (inst.name && inst.name.toUpperCase() !== ts.toUpperCase() && !pretty.startsWith(inst.name.toUpperCase())) {
    expiryBits.unshift(inst.name);
  }
  return {
    title: pretty,
    subtitle: expiryBits.join(' · ') || ts,
    badge: exch,
  };
}

/**
 * Isolated query subscriber so standalone unit tests without QueryClientProvider
 * never crash while the live app gets full Kite universal search (e.g. "Nifty 24000 ce").
 */
function LiveInstrumentResults({
  query,
  onResult,
}: {
  query: string;
  onResult: (rows: KiteInstrument[], loading: boolean) => void;
}) {
  const debounced = useDebounced(query.trim(), 220);
  const search = useKiteInstrumentSearch(debounced);
  useEffect(() => {
    const waiting = query.trim().length >= 2 && (debounced !== query.trim() || search.isFetching);
    onResult(search.data?.instruments ?? [], waiting);
  }, [query, debounced, search.data, search.isFetching, onResult]);
  return null;
}

export function KiteCommandPalette({
  open,
  onClose,
  onNavClick,
  onOpenChart,
  onToggleDock,
}: KiteCommandPaletteProps) {
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const queryClient=useContext(QueryClientContext);
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [liveRows, setLiveRows] = useState<KiteInstrument[]>([]);
  const [liveLoading, setLiveLoading] = useState(false);

  useEffect(() => {
    if (open) {
      setQuery('');
      setSelectedIndex(0);
      setLiveRows([]);
      setLiveLoading(false);
    }
  }, [open]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (open) onClose();
        else {
          window.dispatchEvent(new CustomEvent('kite-open-command-palette'));
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  const onLiveResult = useMemo(
    () => (rows: KiteInstrument[], loading: boolean) => {
      setLiveRows(rows);
      setLiveLoading(loading);
    },
    [],
  );

  const navigation=useExperienceOptions(state=>state.options);
  const {isToolVisible}=useArchivedTools();
  const resultsRef = useRef<HTMLDivElement>(null);
  const modalRef=useRef<HTMLDivElement>(null);
  useModalLayer(open,modalRef,onClose);
  useEffect(()=>{if(open&&studio)modalRef.current?.querySelector<HTMLInputElement>('input')?.focus();},[open,studio]);
  if (!open) return null;

  const commands: CommandItem[] = [
    // Navigation
    { id: 'nav-dashboard', category: 'Navigation', title: 'Main Dashboard', subtitle: 'View margins, holdings summary & market overview', icon: '📊', onSelect: () => onNavClick('dashboard') },
    { id: 'nav-positions', category: 'Navigation', title: 'Positions Dock', subtitle: 'Live open & closed trading positions', icon: '💼', onSelect: () => onNavClick('positions') },
    { id: 'nav-orders', category: 'Navigation', title: 'Orders & Executions', subtitle: 'Order log, basket & pending GTTs', icon: '📝', onSelect: () => onNavClick('orders') },
    { id: 'nav-holdings', category: 'Navigation', title: 'Portfolio Holdings', subtitle: 'Demat portfolio & long term holdings', icon: '🏛', onSelect: () => onNavClick('holdings') },
    { id: 'nav-astro', category: 'Navigation', title: 'Astrology Cycle Dock', subtitle: 'Astro time turns & planetary cycles', icon: '🔮', onSelect: () => onNavClick('astro') },
    { id: 'nav-pcr', category: 'Navigation', title: 'PCR Analytics', subtitle: 'Put-Call Ratio live sentiment & strike distribution', icon: '📈', onSelect: () => onNavClick('pcr') },
    { id: 'nav-backtest', category: 'Navigation', title: 'Unified Backtest Engine', subtitle: 'Historical strategy backtester', icon: '🔬', onSelect: () => onNavClick('backtest') },
    { id: 'nav-data', category: 'Navigation', title: 'Data Lake & TrueData', subtitle: 'Data feeds, historical ticks & market storage', icon: '💾', onSelect: () => onNavClick('data') },
    { id: 'nav-help', category: 'Navigation', title: 'Help', subtitle: 'Operator help and guidance', icon: '❔', onSelect: () => onNavClick('help') },
    { id: 'nav-changelog', category: 'Navigation', title: 'Release notes', subtitle: 'Current build, new features and release history', icon: '📰', onSelect: () => onNavClick('changelog') },
    { id: 'nav-todo', category: 'Navigation', title: 'To-do', subtitle: 'Planned, running and finished work, with history', icon: '✅', onSelect: () => onNavClick('todo') },
    { id: 'nav-pr-report', category: 'Navigation', title: 'Pull Requests', subtitle: 'Pending PRs, CI workflows and release blockers', icon: '📋', onSelect: () => onNavClick('pr-report') },
    { id: 'nav-release-tracker', category: 'Navigation', title: 'Release Tracker', subtitle: 'Current heads, failures and exact release evidence', icon: '🔎', onSelect: () => onNavClick('release-tracker') },

    // Docks Management
    { id: 'dock-watchlist', category: 'Docks', title: 'Toggle Watchlist Dock (Left)', subtitle: 'Show or hide the left watchlist dock', icon: '🗂', onSelect: () => onToggleDock?.('watchlist') },
    { id: 'dock-signals', category: 'Docks', title: 'Toggle Signals Dock (Right)', subtitle: 'Show or hide the right live signals dock', icon: '⚡', onSelect: () => onToggleDock?.('signals') },
    { id: 'dock-terminal', category: 'Docks', title: 'Toggle Terminal Dock (Bottom)', subtitle: 'Show or hide the bottom execution terminal dock', icon: '💻', onSelect: () => onToggleDock?.('terminal') },

    // Actions
    { id: 'act-customize-layout', category: 'Actions', title: 'Customize Layout', subtitle: 'Configure Watchlist, Dashboard, Signals & Terminal docks', icon: '🎨', onSelect: () => window.dispatchEvent(new CustomEvent('kite-open-customize-layout')) },
    { id: 'act-kite-session', category: 'Actions', title: 'Zerodha Kite Account & Session', subtitle: 'Check session status, login or switch account', icon: '🔑', onSelect: () => toggleKiteStatusCard() },
    { id: 'act-replay-dock', category: 'Actions', title: 'Open Session Replay', subtitle: 'Replay a past market session tick by tick', icon: '▶', onSelect: () => window.dispatchEvent(new CustomEvent('kite-toggle-replay-dock')) },
    { id: 'act-restore-all', category: 'Actions', title: 'Restore All Workspace Panes', subtitle: 'Expand all minimized workspace docks', icon: '↺', onSelect: () => window.dispatchEvent(new CustomEvent('kite-restore-all-panes')) },
  ];

  // Fallback symbols (used when query is empty or broker search returns nothing yet)
  const defaultSymbolCommands: CommandItem[] = (onOpenChart ? DEFAULT_SYMBOLS : []).map((s) => ({
    id: `sym-${s.symbol}`,
    category: 'Symbols',
    title: s.symbol,
    subtitle: `${s.name} (${s.exchange})`,
    badge: s.exchange,
    icon: '📊',
    onSelect: () => onOpenChart?.(s.symbol),
  }));

  // Live Zerodha Kite instrument search results (options, futures, equities, indices)
  const liveSymbolCommands: CommandItem[] = (onOpenChart ? liveRows : []).slice(0, 30).map((inst) => {
    const exch = (inst.exchange || 'NSE').toUpperCase();
    const key = `${exch}:${inst.tradingsymbol}`;
    const meta = formatLiveInstrument(inst);
    return {
      id: `live-${inst.instrument_token || key}`,
      category: 'Symbols',
      title: meta.title,
      subtitle: meta.subtitle,
      badge: meta.badge,
      icon: '📊',
      onSelect: () => onOpenChart?.(key),
    };
  });

  const baseCommands = commands
    .filter(command=>command.category !== 'Docks' || onToggleDock)
    .filter(command=>!command.id.startsWith('nav-')||(canOpenKiteNavigation(command.id.slice(4),navigation)&&isToolVisible(command.id.slice(4))))
    .map(command=>command.id.startsWith('nav-')?{...command,title:NAV_OPTIONS.find(([id])=>id===command.id.slice(4))?.[1]||command.title,subtitle:undefined}:command);

  const q = query.trim().toLowerCase();
  const tokens = q.split(/\s+/).filter(Boolean);
  const matchesTokens = (item: CommandItem) => {
    const hay = `${item.title} ${item.subtitle || ''} ${item.category} ${item.badge || ''}`.toLowerCase();
    return tokens.every(tok => hay.includes(tok));
  };

  const filtered = q === ''
    ? [...defaultSymbolCommands, ...baseCommands].slice(0, 12)
    : (() => {
        const seen = new Set<string>();
        const localMatches = [...baseCommands, ...defaultSymbolCommands].filter(matchesTokens);
        const combined: CommandItem[] = [];
        for (const item of [...liveSymbolCommands, ...localMatches]) {
          const dedupeKey = item.category === 'Symbols' ? item.id : `${item.category}:${item.title}`;
          if (seen.has(dedupeKey)) continue;
          seen.add(dedupeKey);
          combined.push(item);
        }
        return combined;
      })();

  const activeIndex = Math.min(selectedIndex, Math.max(0, filtered.length - 1));

  const handleSelect = (item: CommandItem) => {
    onClose();
    item.onSelect();
  };

  return createPortal(
    <div
      ref={modalRef} data-studio-navigation={studio?'arc':undefined} tabIndex={-1} aria-modal="true" className="product-modal-layer"
      role="dialog"
      aria-label="Global Command Palette"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 200000,
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'center',
        paddingTop: '10vh',
        background: 'rgba(15, 23, 42, 0.45)',
        backdropFilter: 'blur(6px)',
        WebkitBackdropFilter: 'blur(6px)',
        fontFamily: k.fontFamily,
      }}
      onClick={onClose}
    >
      <div
        className="sterling-command-panel"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: 'min(640px, calc(100vw - 32px))',
          background: 'var(--k-bg)',
          borderRadius: 12,
          border: '1px solid var(--k-border-strong-3)',
          boxShadow: '0 20px 60px rgba(0,0,0,0.3)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          maxHeight: '75vh',
        }}
      >
        {studio&&<StudioCommandHeader title="Search ARC" onClose={onClose}/>}
        {/* Search Header */}
        <div
          className="sterling-command-search"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '12px 16px',
            borderBottom: '1px solid var(--k-border-2)',
            background: 'var(--k-surface-3)',
          }}
        >
          <span aria-hidden="true" className="sterling-command-search-icon" style={{ color: 'var(--k-brand)' }}><NavigationIcon id="search" size={19} /></span>
          <input
            aria-label="Search commands and symbols"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing || e.nativeEvent.keyCode === 229) return;
              if (e.key === 'Escape') onClose();
              if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                if (!filtered.length) return;
                const direction = e.key === 'ArrowDown' ? 1 : -1;
                const next = Math.max(0, Math.min(filtered.length - 1, activeIndex + direction));
                setSelectedIndex(next);
                resultsRef.current?.children.item(next)?.scrollIntoView?.({block: 'nearest'});
              }
              if (e.key === 'Enter' && filtered[activeIndex]) {
                e.preventDefault();
                handleSelect(filtered[activeIndex]);
              }
            }}
            placeholder={studio?'Search ARC':'Type a symbol, dock name or command... (e.g. NIFTY, Positions, Customize Layout)'}
            style={{
              flex: 1,
              border: 0,
              outline: 'none',
              background: 'transparent',
              fontSize: 14,
              color: 'var(--k-text)',
              fontFamily: 'inherit',
            }}
          />
          {!studio&&<button type="button" aria-label="Close command palette" onClick={onClose}
            style={{minWidth:36,minHeight:36,cursor:'pointer',
              fontSize: 10,
              fontWeight: 700,
              padding: '3px 7px',
              borderRadius: 4,
              background: 'var(--k-surface-2)',
              border: '1px solid var(--k-border)',
              color: 'var(--k-dim)',
            }}
          >
            ESC
          </button>}
        </div>

        {queryClient && onOpenChart && <LiveInstrumentResults query={query} onResult={onLiveResult} />}
        {/* Results List */}
        <div
          ref={resultsRef}
          className="sterling-command-results"
          style={{
            flex: 1,
            overflowY: 'auto',
            padding: '8px 0',
          }}
        >
          {filtered.length === 0 ? (
            <div className="sterling-command-empty" role="status" style={{ padding: '24px 16px', textAlign: 'center', color: 'var(--k-dim)', fontSize: 12 }}>
              {liveLoading
                ? `Searching instruments for "${query}"…`
                : `No matching commands or symbols found for "${query}"`}
            </div>
          ) : (
            filtered.map((item, idx) => {
              const active = idx === activeIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  className="sterling-command-option"
                  data-active={active ? 'true' : undefined}
                  data-kind={item.category === 'Symbols' ? 'symbol' : 'command'}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={() => handleSelect(item)}
                  style={{
                    width: '100%',
                    padding: '9px 16px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                    textAlign: 'left',
                    border: 0,
                    background: active ? 'var(--st-ui-selected, var(--k-surface-2))' : 'transparent',
                    borderLeft: active ? '3px solid var(--k-brand)' : '3px solid transparent',
                    cursor: 'pointer',
                    transition: 'background 0.12s',
                  }}
                >
                  <span style={{ fontSize: 15, flexShrink: 0 }}><NavigationIcon id={item.id.startsWith('nav-')?item.id.slice(4):item.category==='Symbols'?'pcr':item.category==='Docks'?'dashboard':'connect'}/></span>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontSize: 12.5, fontWeight: 650, color: active ? 'var(--k-brand)' : 'var(--k-text)' }}>
                      {item.title}
                    </div>
                    {item.subtitle && (
                      <div style={{ fontSize: 10.5, color: 'var(--k-dim)', marginTop: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {item.subtitle}
                      </div>
                    )}
                  </div>
                  <span
                    className="sterling-command-badge"
                    style={{
                      fontSize: 9.5,
                      fontWeight: 700,
                      padding: '2px 6px',
                      borderRadius: 4,
                      background: 'var(--k-surface-2)',
                      color: 'var(--k-dim-2)',
                      letterSpacing: '.05em',
                      textTransform: 'uppercase',
                    }}
                  >
                    {item.badge || item.category}
                  </span>
                </button>
              );
            })
          )}
        </div>

        {/* Footer shortcuts helper */}
        <div
          className="sterling-command-footer"
          style={{
            padding: '7px 16px',
            borderTop: '1px solid var(--k-border-2)',
            background: 'var(--k-surface-2)',
            fontSize: 10,
            color: 'var(--k-dim)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <span>Use <kbd style={{ fontWeight: 700 }}>↑</kbd> <kbd style={{ fontWeight: 700 }}>↓</kbd> to navigate, <kbd style={{ fontWeight: 700 }}>↵</kbd> to select</span>

        </div>
      </div>
    </div>, document.body
  );
}
