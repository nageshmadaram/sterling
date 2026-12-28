import {useArcPageTitles} from '../../studio/arc/pageTitles';
import {useInlineInspector} from '../../studio/arc/useInlineInspector';
import {StudioOverflow} from '../../studio/StudioOverflow';
import {moduleLabel} from '../stellar/stellarNavigation';
import {useApplicationSidebarHost} from '../../hooks/useApplicationSidebarHost';
import {useStudioSurface} from '../../studio/useStudioSurface';
import {useWorkbench,readWorkbench} from '../../studio/workbench';
import {StellarKitePulse} from '../stellar/StellarKitePulse';
import {useEditionStore} from '../../studio/editionStore';
import {KiteSidebarNavigation} from './KiteSidebarNavigation';
import {useAppearance,useInterfaceGuidelines} from '../../appearance/store';
import {useWorkspaceOverlayBounds} from '../../hooks/useWorkspaceOverlayBounds';
import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import { useSavedSelection } from '../../hooks/useSavedSelection';
import {MobilePullToRefresh} from './MobilePullToRefresh';
import {InterfaceModeButton} from '../InterfaceModeButton';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useQueryClient } from '@tanstack/react-query';
import { k, Icons } from '../../styles/kiteUI';
import { useEngineActivity } from '../../hooks/useSterlingKiteEngine';
import { useLiveSignalCount } from '../../store/useLiveSignalCount';
import { KiteFooterPnl } from './KiteFooterPnl';
import { NotificationBell } from './NotificationCentre';
import { KiteFooterStatus } from './KiteFooterStatus';
import { TodaySignalPriorityProvider } from './board/TodaySignalPriority';
import { WorkspaceInformationWindow, openWorkspaceInformation } from './WorkspaceInformationWindow';
import { ReplayDock } from './replay/ReplayDock';
import { ReplayFooterChip } from './replay/ReplayFooterChip';
import { useReplayHostHidden, useReplayOpen, useReplayStore } from '../../hooks/useReplayStore';
import { FOOTER_HEIGHT } from './layoutConstants';
import { useScanStatus } from '../../hooks/useScanStatus';
import { openSettingsSection } from './config/registry';
import { toggleKiteStatusCard } from '../../store/useKiteStatusCardStore';
import {
  WORKSPACE_LAYOUT_KEY,
  WORKSPACE_PANES,
  WORKSPACE_SLOTS,
  applyWorkspacePreset,
  clampWorkspaceSizes,
  cloneDefaultWorkspaceLayout,
  loadWorkspaceLayout,
  minimizePane,
  movePaneToSlot,
  paneSlot,
  restoreAllPanes,
  restorePane,
  type WorkspaceFocus,
  type WorkspaceFocusMode,
  type WorkspacePaneId,
  type WorkspacePresetId,
  type WorkspaceSlotId,
} from './workspaceLayout';
import { KiteActivityRail } from './KiteActivityRail';
import { KiteCommandPalette } from './KiteCommandPalette';
import { CustomizeLayoutModal } from './CustomizeLayoutModal';
import { paneActionsSlotId } from './PaneHeaderActions';
import { useMobileExperience } from '../../store/useMobileExperience';
import { SimFullscreenTag } from '../sim/SimFullscreenTag';
import { Glyph } from '../../art/glyphs/Glyph';
import { icons8GlyphName } from '../icons8/Icons8Icon';
import { NavigationIcon } from './NavigationIcon';
import { MobileFooterToggle } from './MobileFooterToggle';
import { MobileBottomBarSettingsButton } from './MobileBottomBarSettings';
import { RefreshScope } from '../../refresh/RefreshScope';
import { PaneFreshness, PullToRefresh, usePaneRefreshKey } from '../../refresh/PaneFreshness';
import { useExperienceOptions, canOpenKiteNavigation, type MobileBarId } from '../../store/useExperienceOptions';
import {useKiteSettings} from '../../store/useKiteSettings';

export type NavItem = 'dashboard' | 'astro' | 'pcr' | 'orders' | 'holdings' | 'positions' | 'more' | 'data' | 'backtest' | 'options-intelligence' | 'connect' | 'help' | 'changelog' | 'todo' | 'pr-report' | 'release-tracker';
export type MoreTab = 'bids' | 'funds' | 'mf' | 'alerts' | 'backtest' | 'data' | 'operations' | 'price-rules';

export interface KiteLayoutProps {
  onCloseDetail?: () => void;
  activeNav: NavItem;
  mainViewTitle?: string;
  onNavClick: (nav: NavItem) => boolean | void;
  onOpenChart?: (symbol: string) => void;
  sidebar?: React.ReactNode;
  rightSidebar?: React.ReactNode;
  bottomBar?: React.ReactNode;
  centerTopBar?: React.ReactNode;
  content: React.ReactNode;
  onBasketClick?: () => void;
  basketCount?: number;
}

interface PaneDefinition {
  id: WorkspacePaneId;
  title: string;
  shortTitle: string;
  accent: string;
  content: React.ReactNode;
}

type ResizeAxis = 'left' | 'right' | 'bottom';

interface ResizeSession {
  axis: ResizeAxis;
  pointerId: number;
  startX: number;
  startY: number;
  startLeft: number;
  startRight: number;
  startBottom: number;
}

const SLOT_LABEL: Record<WorkspaceSlotId, string> = {
  left: 'Left dock',
  center: 'Main dock',
  right: 'Right dock',
  bottom: 'Bottom dock',
};

const PRESET_META: Array<{ id: WorkspacePresetId; label: string; detail: string }> = [
  { id: 'classic', label: 'Classic', detail: 'Wide signals with docked terminal' },
  { id: 'chart', label: 'Chart focus', detail: 'Chart + watchlist left, signals right' },
  { id: 'execution', label: 'Execution', detail: 'Signals and terminal forward' },
];

const WORKSPACE_CSS = `
@keyframes kl-scan-pulse { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: .3; transform: scale(.65); } }
@keyframes kl-scan-shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
@keyframes kw-pane-in { from { opacity: .65; transform: scale(.995); } to { opacity: 1; transform: scale(1); } }
.kl-scan-dot { animation: kl-scan-pulse 1.1s ease-in-out infinite; }
.kl-scan-text { background-image: linear-gradient(90deg,var(--k-brand-deep) 0%,var(--k-brand-deep) 38%,var(--k-orange) 50%,var(--k-brand-deep) 62%,var(--k-brand-deep) 100%); background-size:200% 100%; -webkit-background-clip:text; background-clip:text; -webkit-text-fill-color:transparent; color:transparent; animation:kl-scan-shimmer 1.6s linear infinite; }
.kw-pane { animation: kw-pane-in .16s cubic-bezier(.2,.8,.2,1); }
.sterling-workspace-shell .kw-pane { container: sterling-dock / inline-size; }
@container sterling-dock (max-width: 460px) {
  .kw-pane-slot-label { display:none; }
}
@container sterling-dock (max-width: 330px) {
  .kw-pane-drag-dots,
  .kw-pane-control[aria-label^="Half screen"],
  .kw-pane-control[aria-label^="Full screen"] { display:none; }
}
@container sterling-dock (max-width: 240px) {
  .kw-pane-glyph { display:none !important; }
}
.kw-pane-control { width:26px; height:24px; padding:0; display:inline-flex; align-items:center; justify-content:center; border:0; border-radius:5px; color:var(--k-ink-5); background:transparent; cursor:pointer; transition:color .15s,background .15s,transform .15s; }
.kw-pane-control:hover { color: var(--k-brand); background:color-mix(in srgb,var(--k-brand) 9%,transparent); }
.kw-pane-control:active { transform:scale(.92); }
.kw-pane-control[aria-pressed="true"] { color: var(--k-brand); background:color-mix(in srgb,var(--k-brand) 11%,transparent); }
.kw-resizer { position:absolute; z-index:40; touch-action:none; background:transparent; box-shadow:none; }
.kw-resizer:hover,.kw-resizer[data-active="true"] { background:transparent; box-shadow:none; }
.kw-resizer::after { content:""; position:absolute; top:50%; left:50%; width:2px; height:34px; border-radius:2px; transform:translate(-50%,-50%); background:var(--k-blue); opacity:0; pointer-events:none; transition:opacity .15s; }
.kw-resizer[aria-orientation="horizontal"]::after { width:34px; height:2px; }
.kw-resizer:is(:hover,:focus-visible,[data-active="true"])::after { opacity:.9; }
.kw-drop-zone { border:1px dashed color-mix(in srgb,var(--k-brand) 48%,transparent); background:color-mix(in srgb,var(--k-bg) 72%,transparent); color:var(--k-brand-deep); font:600 11px/1 system-ui,sans-serif; letter-spacing:.02em; backdrop-filter:blur(5px); transition:background .14s,border-color .14s,transform .14s; }
.kw-drop-zone:hover,.kw-drop-zone[data-active="true"] { border-color: var(--k-brand); background:color-mix(in srgb,var(--k-brand) 12%,transparent); color:var(--k-brand-deep); transform:scale(.985); }
.kw-dock-chip { height:26px; display:inline-flex; align-items:center; gap:7px; padding:0 10px; border:1px solid var(--k-border-strong-3); border-radius:7px; background:var(--k-bg); color:var(--k-ink-3); cursor:pointer; font:600 11px/1 system-ui,sans-serif; box-shadow:var(--shadow-xs,0 1px 2px rgba(0,0,0,.04)); transition:border-color .15s,color .15s,transform .15s; }
.kw-dock-chip:hover { color: var(--k-brand); border-color:color-mix(in srgb,var(--k-brand) 55%,transparent); transform:translateY(-1px); }
.kw-menu-button { width:100%; min-height:38px; padding:7px 9px; display:flex; align-items:center; gap:10px; text-align:left; border:1px solid transparent; border-radius:7px; background:transparent; color:var(--k-text); cursor:pointer; }
.kw-menu-button:hover { border-color:var(--k-border-2); background:var(--k-surface-2); }
.kw-pane[data-workspace-pane="terminal"] .kite-terminal-window-header { display:none !important; }
body.kw-resizing { cursor:inherit; user-select:none; }
@media (prefers-reduced-motion: reduce) { .kl-scan-dot,.kl-scan-text,.kw-pane { animation:none; } .kl-scan-text { -webkit-text-fill-color:var(--k-brand-deep); color:var(--k-brand-deep); } }
`;

function fmtAgo(ms: number): string {
  if (!ms) return 'never';
  const seconds = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (seconds < 60) return `${seconds} Sec ago`;
  return `${Math.floor(seconds / 60)} Min ago`;
}

function fmtNext(ms: number): string {
  if (!ms) return '—';
  const seconds = Math.max(0, Math.round((ms - Date.now()) / 1000));
  if (seconds <= 0) return 'now';
  return seconds >= 60 ? `${Math.floor(seconds / 60)}m` : `${seconds}s`;
}

function titleCase(value: string): string {
  if (value === 'backtest') return 'Backtest';
  if (value === 'astro') return 'Astrology';
  if (value === 'pcr') return 'PCR';
  if (value === 'changelog') return 'Release notes';
  if (value === 'todo') return 'To-do';
  if (value === 'pr-report') return 'Releases';
  if (value === 'release-tracker') return 'Release Tracker';
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function sameSizes(a: { left: number; right: number; bottom: number }, b: { left: number; right: number; bottom: number }) {
  return a.left === b.left && a.right === b.right && a.bottom === b.bottom;
}

function PaneGlyph({ pane, size = 14 }: { pane: WorkspacePaneId; size?: number }) {
  return <Glyph name={pane === 'dashboard' ? 'home' : icons8GlyphName(pane)} size={size} weight={1.8} />;
}

function DragDots() {
  return (
    <span aria-hidden="true" className="kw-pane-drag-dots" style={{ width: 10, display: 'grid', gridTemplateColumns: 'repeat(2,3px)', gap: 2, color: 'var(--k-ink-5)', flexShrink: 0 }}>
      {Array.from({ length: 6 }).map((_, index) => <span key={index} style={{ width: 2.5, height: 2.5, borderRadius: '50%', background: 'currentColor' }} />)}
    </span>
  );
}

function ControlIcon({ kind }: { kind: 'minimize' | 'half' | 'maximize' | 'fullscreen' | 'restore' }) {
  return <Glyph name={kind} size={13} weight={1.8} />;
}

interface PaneWindowProps {
  inspector?: boolean;
  onCloseDetail?: () => void;
  pane: PaneDefinition;
  slot: WorkspaceSlotId;
  locked: boolean;
  focus: WorkspaceFocus | null;
  compact?: boolean;
  onMinimize: (pane: WorkspacePaneId) => void;
  onFocus: (pane: WorkspacePaneId, mode: WorkspaceFocusMode) => void;
  onRestoreFocus: () => void;
  onDragStart: (pane: WorkspacePaneId, event: React.DragEvent<HTMLDivElement>) => void;
  onDragEnd: () => void;
}

/** Every pane is a refresh scope: its own data can be refreshed without a page reload. */
function PaneWindow(props: PaneWindowProps) {
  return <RefreshScope id={props.pane.id}><PaneFrame {...props} /></RefreshScope>;
}

function PaneFrame({ inspector=false,onCloseDetail,pane, slot, locked, focus, compact = false, onMinimize, onFocus, onRestoreFocus, onDragStart, onDragEnd }: PaneWindowProps) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const sectionRef = useRef<HTMLElement>(null);
  const mobileInspector=useInlineInspector(studio&&inspector,sectionRef,()=>onCloseDetail?.());
  const bodyRef = useRef<HTMLDivElement>(null);
  usePaneRefreshKey(sectionRef);
  const focusedHere = focus?.pane === pane.id;
  const canDrag = !studio && !locked && focus === null;
  const control = (kind: 'minimize' | 'half' | 'maximize' | 'fullscreen', label: string, mode?: WorkspaceFocusMode) => (
    <button
      type="button"
      draggable={false}
      className="kw-pane-control"
      aria-label={`${label} ${pane.title}`}
      aria-pressed={mode ? focusedHere && focus?.mode === mode : undefined}
      title={`${label} ${pane.title}`}
      onMouseDown={(event) => event.stopPropagation()}
      onClick={(event) => {
        event.stopPropagation();
        if (kind === 'minimize') onMinimize(pane.id);
        else onFocus(pane.id, mode!);
      }}
    >
      <ControlIcon kind={kind} />
    </button>
  );

  return (
    <>
    {mobileInspector&&<div className="su-inspector-mask" onClick={()=>onCloseDetail?.()} aria-hidden="true"/>}
    <section
      data-studio-mobile-inspector={mobileInspector||undefined}
      role={mobileInspector?'dialog':undefined} aria-modal={mobileInspector?true:undefined} tabIndex={mobileInspector?-1:undefined}
      ref={sectionRef}
      className="kw-pane"
      data-workspace-pane={pane.id}
      aria-label={`${pane.title} pane`}
      style={{ height: '100%', minWidth: 0, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden', background: 'var(--k-bg)', border: 'none', boxShadow: 'none' }}
    >
      {mobileInspector&&<header className="su-inspector-heading"><h2>{pane.title}</h2><button type="button" data-inspector-close aria-label="Close instrument inspector" onClick={()=>onCloseDetail?.()}><Glyph name="close" size={20}/></button></header>}
      <div
        className="kw-pane-header"
        draggable={canDrag}
        onDragStart={(event) => onDragStart(pane.id, event)}
        onDragEnd={onDragEnd}
        onDoubleClick={() => {if(!studio)focusedHere ? onRestoreFocus() : onFocus(pane.id, 'maximized');}}
        title={locked ? 'Layout locked' : focusedHere ? 'Double-click to restore workspace' : focus ? 'Double-click to focus this pane' : 'Drag to reposition · double-click to maximize'}
        style={{ height: compact ? 28 : 31, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 7, padding: '0 5px 0 9px', borderBottom: '1px solid var(--k-border-3)', background: 'var(--k-surface)', cursor: canDrag ? 'grab' : 'default', userSelect: 'none' }}
      >
        {canDrag && <DragDots />}
        <span className="kw-pane-glyph" style={{ color: pane.accent, display: 'inline-flex' }}><PaneGlyph pane={pane.id} size={13} /></span>
        <span className="kw-pane-title" style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 11, fontWeight: 650, color: 'var(--k-text)', letterSpacing: '.01em' }}>{pane.title}</span>
        {!compact && <span className="kw-pane-slot-label" style={{ fontSize: 11, color: 'var(--k-ink-5)', whiteSpace: 'nowrap' }}>{SLOT_LABEL[slot]}</span>}
        <div draggable={false} style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 1 }}>
          <PaneFreshness title={pane.title} />
          {focusedHere && (
            <button type="button" className="kw-pane-control" aria-label={`Restore ${pane.title}`} title="Restore workspace" onClick={(event) => { event.stopPropagation(); onRestoreFocus(); }}>
              <ControlIcon kind="restore" />
            </button>
          )}
          {/* Actions belonging to whatever is inside this pane, filled by that
              component through PaneHeaderActions. Before minimize on purpose:
              these are the controls reached for during a session, and the window
              controls are the ones reached for around it. */}
          <span id={paneActionsSlotId(pane.id)} style={{ display: 'inline-flex', alignItems: 'center', gap: 1 }} />
          {control('minimize', 'Minimize')}
          {!compact && control('half', 'Half screen', 'half')}
          {control('maximize', 'Maximize', 'maximized')}
          {!compact && control('fullscreen', 'Full screen', 'fullscreen')}
        </div>
      </div>
      <div ref={bodyRef} className="kw-pane-body" style={{ flex: 1, minWidth: 0, minHeight: 0, overflow: pane.id === 'dashboard' ? 'hidden' : 'auto', position: 'relative' }}>
        <PullToRefresh target={bodyRef} />
        {pane.content}
      </div>
    </section>
    </>
  );
}

function PresetDiagram({ preset }: { preset: WorkspacePresetId }) {
  if (preset === 'chart') {
    return (
      <span style={{ width: 42, height: 27, display: 'grid', gridTemplateColumns: '1fr 1fr', gridTemplateRows: '1fr 24%', gap: 1, padding: 2, border: '1px solid var(--k-border-strong-3)', borderRadius: 4, background: 'var(--k-bg)', flexShrink: 0 }}>
        <i style={{ gridColumn: 1, gridRow: 1, background: 'var(--k-brand)', opacity: .72, borderRadius: 1 }} />
        <i style={{ gridColumn: 1, gridRow: 2, background: 'var(--k-border-strong)', borderRadius: 1 }} />
        <i style={{ gridColumn: 2, gridRow: '1 / 3', background: 'var(--k-faint-3)', borderRadius: 1 }} />
      </span>
    );
  }
  const right = preset === 'execution' ? '38%' : '29%';
  const left = '23%';
  const bottom = preset === 'execution' ? '35%' : '27%';
  return (
    <span style={{ width: 42, height: 27, display: 'grid', gridTemplateColumns: `${left} 1fr ${right}`, gridTemplateRows: `1fr ${bottom}`, gap: 1, padding: 2, border: '1px solid var(--k-border-strong-3)', borderRadius: 4, background: 'var(--k-bg)', flexShrink: 0 }}>
      <i style={{ gridColumn: 1, gridRow: '1 / 3', background: 'var(--k-border-strong)', borderRadius: 1 }} />
      <i style={{ gridColumn: 2, gridRow: 1, background: 'var(--k-brand)', opacity: .72, borderRadius: 1 }} />
      <i style={{ gridColumn: 3, gridRow: '1 / 3', background: 'var(--k-faint-3)', borderRadius: 1 }} />
      <i style={{ gridColumn: 2, gridRow: 2, background: 'var(--k-ink-5)', borderRadius: 1 }} />
    </span>
  );
}

export function KiteLayout({ activeNav, mainViewTitle = '', onNavClick, onOpenChart, sidebar, rightSidebar, bottomBar, centerTopBar, content, onBasketClick, basketCount = 0,onCloseDetail }: KiteLayoutProps) {
  const surface=useStudioSurface();const studio=surface['data-edition']==='studio';
  const studioPreferences=useWorkbench();
  const studioView=studioPreferences.view;
  const selectedStudioTitle=useArcPageTitles(s=>s.entries[studioView==='signals'?'signals':activeNav]?.title);
  const instrumentTitle=useArcPageTitles(state=>state.entries.instrument?.title);
  const displayDetailTitle=studio&&mainViewTitle?instrumentTitle||mainViewTitle:mainViewTitle;
  const studioHistory=studio&&!mainViewTitle&&activeNav==='dashboard'&&studioView==='signals';
  const studioInspector=studioHistory||studio&&!!mainViewTitle&&(studioView==='signals'||studioView==='watchlist');
  useEffect(()=>{
    const change=(event:Event)=>{const next=(event as CustomEvent).detail;if(studio&&['overview','watchlist','signals','terminal','replay'].includes(next))readWorkbench().update({view:next});};
    window.addEventListener('stellar-workbench-view',change);return()=>window.removeEventListener('stellar-workbench-view',change);
  },[studio]);
  const deliveryPage = activeNav === 'pr-report' || activeNav === 'release-tracker';
  const enhanced=useInterfaceGuidelines();
  const stellarNavigation=useAppearance(state=>state.settings.interfaceMode==='new');
  const applicationSidebar=useApplicationSidebarHost(stellarNavigation);
  const [phone, setPhone] = useState(() => window.innerWidth <= 900);
  const mobileStyle = useMobileExperience(s => s.style);
  const mobile = phone;
  const [footerExpanded,setFooterExpanded]=useState(false);
  const mobileNavOptions=useExperienceOptions(state=>state.options);
  const preferredHome=useKiteSettings(state=>state.defaultSection);
  const homeModule:NavItem=preferredHome&&canOpenKiteNavigation(preferredHome,mobileNavOptions)
    && !['pr-report','release-tracker'].includes(preferredHome)?preferredHome:'dashboard';
  const visibleMobileBar=mobileNavOptions.mobileBarOrder.filter(id=>!mobileNavOptions.mobileBarHidden.includes(id));
  const terminalIndex=visibleMobileBar.indexOf('terminal');
  const statusIndex=terminalIndex>=0?terminalIndex+1:visibleMobileBar.length;
  const mobileBarWithFooter: Array<MobileBarId|'footer'>=[
    ...visibleMobileBar.slice(0,statusIndex),'footer',...visibleMobileBar.slice(statusIndex),
  ];
  const [mobilePane, setMobilePane] = useSavedSelection<WorkspacePaneId>('workspace.mobilePane', 'dashboard');
  // Push signals target the signal workspace even if Home was saved last.
  // This only chooses a view; broker admission and order controls are unchanged.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get('view') === 'live' && params.get('notification') === 'signals') {
      setMobilePane('signals');
    }
  }, [setMobilePane]);
  const previousMobileNav = useRef(activeNav);
  const pendingMobilePane=useRef<WorkspacePaneId|null>(null);
  const detailPreviousPane = useRef<WorkspacePaneId | null>(null);
  const orderPreviousPane = useRef<WorkspacePaneId | null>(null);
  const mobilePaneRef = useRef(mobilePane);
  mobilePaneRef.current = mobilePane;
  useEffect(() => {
    if (mainViewTitle && detailPreviousPane.current === null) {
      detailPreviousPane.current = mobilePaneRef.current;
      setMobilePane('dashboard');
    } else if (!mainViewTitle && detailPreviousPane.current !== null) {
      setMobilePane(detailPreviousPane.current);
      detailPreviousPane.current = null;
    }
  }, [mainViewTitle, setMobilePane]);
  const useReplayOpenValue = useReplayOpen();
  useEffect(()=>{window.dispatchEvent(new CustomEvent('kite-mobile-pane-title',{detail:mobilePane==='dashboard' ? displayDetailTitle : mobilePane==='signals'?'Signals':mobilePane==='watchlist'?'Watchlist':'Terminal'}));},[mobilePane,mainViewTitle,displayDetailTitle]);
  useEffect(() => {
    const resize = () => setPhone(window.innerWidth <= 900);
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, []);
  useEffect(() => { if(previousMobileNav.current !== activeNav) { previousMobileNav.current=activeNav; setMobilePane('dashboard'); } }, [activeNav,setMobilePane]);
  useEffect(() => {
    const closeForHome = () => {
      setInstrumentSearchOpen(false);
      setCommandPaletteOpen(false);
      setCustomizeLayoutOpen(false);
      setMenuOpen(false);
      setFocus(null);
      setMobilePane('dashboard');
    };
    window.addEventListener('sterling-home', closeForHome);
    return () => window.removeEventListener('sterling-home', closeForHome);
  }, [setMobilePane]);
  useEffect(() => {
    const showPage = () => setMobilePane('dashboard');
    window.addEventListener('kite-nav-click', showPage);

    return () => { window.removeEventListener('kite-nav-click', showPage); };
  }, []);
  const { data: activity } = useEngineActivity();
  const queryClient = useQueryClient();
  // The footer's activity poll (10s) and the signals dock's own poll run on
  // independent timers — a scan can start right after the dock's last idle
  // (15s) tick, so the dock would sit on stale "no signals" data for up to
  // 15s after the footer already says "Scanning…". Force the signals query
  // to refetch the instant activity's scanning flag flips either way, so the
  // dock catches up as soon as the footer notices, not on its own schedule.
  const prevActivityScanning = useRef<boolean | null>(null);
  useEffect(() => {
    const nowScanning = !!activity?.scanning;
    if (prevActivityScanning.current !== null && prevActivityScanning.current !== nowScanning) {
      queryClient.invalidateQueries({ queryKey: ['kite-engine-signals'] });
    }
    prevActivityScanning.current = nowScanning;
  }, [activity?.scanning, queryClient]);
  const liveCount = useLiveSignalCount((state) => state.count);
  const [layout, setLayout] = useState(() => loadWorkspaceLayout(localStorage));
  const [focus, setFocus] = useState<WorkspaceFocus | null>(null);
  const [draggingPane, setDraggingPane] = useState<WorkspacePaneId | null>(null);
  const [dropSlot, setDropSlot] = useState<WorkspaceSlotId | null>(null);
  const [resizing, setResizing] = useState<ResizeAxis | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [activityRailVisible, setActivityRailVisible] = useState(() => {
    try {
      return localStorage.getItem('sterling_activity_rail') !== 'false';
    } catch {
      return true;
    }
  });
  const [commandBarVisible, setCommandBarVisible] = useState(true);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [instrumentSearchOpen, setInstrumentSearchOpen] = useState(false);
  const searchBounds = useWorkspaceOverlayBounds();
  useMobileBackLayer(instrumentSearchOpen,()=>setInstrumentSearchOpen(false),'instrument-search');
  useEffect(() => { if(instrumentSearchOpen) requestAnimationFrame(()=>document.querySelector<HTMLInputElement>('[aria-label="Search instruments"] input')?.focus()); }, [instrumentSearchOpen]);
  const [customizeLayoutOpen, setCustomizeLayoutOpen] = useState(false);
  useMobileBackLayer(commandPaletteOpen,()=>setCommandPaletteOpen(false),'command-palette');
  useMobileBackLayer(customizeLayoutOpen,()=>setCustomizeLayoutOpen(false),'layout-options');

  const workspaceRef = useRef<HTMLDivElement>(null);
  const resizeRef = useRef<ResizeSession | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onCmd = () => setCommandPaletteOpen(true);
    const onSearch = () => setInstrumentSearchOpen(true);
    const onOrderOpen = () => {
      if (orderPreviousPane.current === null) orderPreviousPane.current = mobilePaneRef.current;
      setInstrumentSearchOpen(false);
    };
    const onOrderClose = () => {
      if (orderPreviousPane.current !== null) setMobilePane(orderPreviousPane.current);
      orderPreviousPane.current = null;
    };
    const onChartOpen = () => {
      if(useEditionStore.getState().pref.edition==='studio'){
        const current=readWorkbench();if(!['signals','watchlist'].includes(current.view))current.update({view:'overview'});
        setInstrumentSearchOpen(false);return;
      }
      setLayout(current => current.minimized.includes('dashboard') ? restorePane(current, 'dashboard') : current);
      setFocus(current => current?.pane !== 'dashboard' ? null : current);
      if (detailPreviousPane.current === null) detailPreviousPane.current = mobilePaneRef.current;
      setMobilePane('dashboard');
      setInstrumentSearchOpen(false);
    };
    const onCust = () => setCustomizeLayoutOpen(true);
    window.addEventListener('kite-open-command-palette', onCmd);
    window.addEventListener('kite-open-watchlist-search', onSearch);
    window.addEventListener('sterling-order-window-open', onOrderOpen);
    window.addEventListener('sterling-order-window-close', onOrderClose);
    window.addEventListener('kite-focus-main-pane', onChartOpen);
    window.addEventListener('kite-open-customize-layout', onCust);
    return () => {
      window.removeEventListener('kite-open-command-palette', onCmd);
      window.removeEventListener('kite-open-watchlist-search', onSearch);
      window.removeEventListener('sterling-order-window-open', onOrderOpen);
      window.removeEventListener('sterling-order-window-close', onOrderClose);
      window.removeEventListener('kite-focus-main-pane', onChartOpen);
      window.removeEventListener('kite-open-customize-layout', onCust);
    };
  }, []);

  // One boolean, published by the dock. The layout does not know its modes.
  const isSimFullHeight = useReplayHostHidden();
  const replayOpen = useReplayOpen();
  const replayPreviousMobilePane = useRef<WorkspacePaneId | null>(null);
  useEffect(() => {
    if (replayOpen && replayPreviousMobilePane.current === null) {
      replayPreviousMobilePane.current = mobilePane;
      setMobilePane('dashboard');
    } else if (!replayOpen && replayPreviousMobilePane.current !== null) {
      setMobilePane(replayPreviousMobilePane.current);
      replayPreviousMobilePane.current = null;
    }
  }, [replayOpen, mobilePane, setMobilePane]);
  const registerHostFocus = useReplayStore((s) => s.registerHostFocus);
  const syncHostFocus = useReplayStore((s) => s.syncHostFocus);

  // Wire dock window controls (half / max / fullscreen / restore) into the workspace focus
  useEffect(() => {
    registerHostFocus({
      set: (mode) => setFocus({ pane: 'dashboard', mode }),
      clear: () => setFocus((current) => (current?.pane === 'dashboard' ? null : current)),
    });
    return () => registerHostFocus(null);
  }, [registerHostFocus]);

  useEffect(() => {
    syncHostFocus(focus?.pane === 'dashboard' ? focus.mode : null);
  }, [focus, syncHostFocus]);

  // When the replay dock is opened, ensure the host dashboard pane is visible:
  // 1. If dashboard was minimized, restore it immediately so the dock mounts.
  // 2. If another pane was focused/maximized, clear focus so dashboard is on screen.
  useEffect(() => {
    if (replayOpen) {
      setLayout((current) => {
        if (current.minimized.includes('dashboard')) {
          return restorePane(current, 'dashboard');
        }
        return current;
      });
      setFocus((current) => {
        if (current && current.pane !== 'dashboard') {
          return null;
        }
        return current;
      });
    }
  }, [replayOpen]);

  /**
   * "Expand to fill the pane" now maximises the dashboard pane through the
   * workspace's OWN focus mechanism — the same one every other dock uses.
   *
   * Hiding the dashboard's content alone left the pane header, the terminal
   * dock and both sidebars on screen, so the dock filled a column rather than
   * the workspace and the surface underneath was still visible.
   *
   * A focus the user set by hand is left alone, and only a focus this effect
   * created is released again.
   */
  const replayOwnsFocus = useRef(false);
  useEffect(() => {
    if (isSimFullHeight) {
      setFocus((current) => {
        if (current) return current;
        replayOwnsFocus.current = true;
        return { pane: 'dashboard', mode: 'maximized' };
      });
    } else if (replayOwnsFocus.current) {
      replayOwnsFocus.current = false;
      setFocus((current) => (current?.pane === 'dashboard' ? null : current));
    }
  }, [isSimFullHeight]);

  const panes = useMemo<Record<WorkspacePaneId, PaneDefinition>>(() => ({
    watchlist: { id: 'watchlist', title: 'Watchlist', shortTitle: 'Watchlist', accent: 'var(--k-blue)', content: sidebar },
    dashboard: {
      id: 'dashboard', title: displayDetailTitle || titleCase(activeNav), shortTitle: 'Main dock', accent: 'var(--k-brand)',
      content: (
        <div style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', position: 'relative', overflow: 'hidden' }}>
          {centerTopBar && !isSimFullHeight && <div style={{ flexShrink: 0 }}>{centerTopBar}</div>}
          <div style={{
            flex: 1,
            minHeight: 0,
            overflow: 'auto',
            scrollbarGutter: 'stable',
            display: isSimFullHeight ? 'none' : 'flex',
            flexDirection: 'column',
          }}>
            {content}
          </div>
          <ReplayDock />
        </div>
      ),
    },
    signals: { id: 'signals', title: 'Signals', shortTitle: 'Signals', accent: 'var(--k-green)', content: rightSidebar },
    terminal: { id: 'terminal', title: 'Terminal', shortTitle: 'Terminal', accent: 'var(--k-violet)', content: bottomBar },
  }), [activeNav, mainViewTitle, displayDetailTitle, sidebar, rightSidebar, bottomBar, centerTopBar, content, isSimFullHeight]);

  const available = useMemo(() => WORKSPACE_PANES.filter((id) => panes[id].content != null), [panes]);
  useEffect(()=>{const pending=pendingMobilePane.current;if(pending&&available.includes(pending)){pendingMobilePane.current=null;setMobilePane(pending);}else if(!available.includes(mobilePane))setMobilePane('dashboard');},[available,mobilePane,setMobilePane]);
  const isVisible = useCallback((id: WorkspacePaneId) => available.includes(id) && !layout.minimized.includes(id), [available, layout.minimized]);
  const slotIsVisible = useCallback((slot: WorkspaceSlotId) => isVisible(layout.slots[slot]), [isVisible, layout.slots]);

  useEffect(() => {
    try { localStorage.setItem(WORKSPACE_LAYOUT_KEY, JSON.stringify(layout)); } catch { void 0; }
  }, [layout]);

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) setMenuOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setFocus((current) => {
        if (current?.pane === 'terminal') {
          try { localStorage.setItem('kite_terminal_mode', 'normal'); } catch { void 0; }
        }
        return null;
      });
      setDraggingPane(null);
      setMenuOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    const reclamp = () => {
      if (window.innerWidth <= 900) return;
      const rect = workspaceRef.current?.getBoundingClientRect();
      if (!rect) return;
      setLayout((current) => {
        const next = clampWorkspaceSizes(current.sizes, rect, {
          left: available.includes(current.slots.left) && !current.minimized.includes(current.slots.left),
          right: available.includes(current.slots.right) && !current.minimized.includes(current.slots.right),
          bottom: available.includes(current.slots.bottom) && !current.minimized.includes(current.slots.bottom),
        });
        return sameSizes(current.sizes, next) ? current : { ...current, sizes: next };
      });
    };
    reclamp();
    window.addEventListener('resize', reclamp);
    return () => window.removeEventListener('resize', reclamp);
  }, [available]);


  useEffect(() => {
    const frame = requestAnimationFrame(() => window.dispatchEvent(new CustomEvent('kite-pane-toggle')));
    return () => cancelAnimationFrame(frame);
  }, [layout.sizes, layout.minimized, layout.slots, focus]);

  useEffect(() => {
    const onTerminalMode = (event: Event) => {
      const mode = (event as CustomEvent<string>).detail;
      if (mode === 'minimized') {
        setLayout((current) => minimizePane(current, 'terminal'));
        setFocus((current) => current?.pane === 'terminal' ? null : current);
      } else if (mode === 'normal') {
        setLayout((current) => restorePane(current, 'terminal'));
        setFocus((current) => current?.pane === 'terminal' ? null : current);
      } else if (mode === 'partial' || mode === 'full') {
        setLayout((current) => restorePane(current, 'terminal'));
        setFocus({ pane: 'terminal', mode: mode === 'full' ? 'fullscreen' : 'maximized' });
      }
    };
    window.addEventListener('kite-terminal-mode', onTerminalMode);
    return () => window.removeEventListener('kite-terminal-mode', onTerminalMode);
  }, []);

  /**
   * Restore whichever pane occupies a slot, so something opened INTO that slot is
   * actually visible.
   *
   * Opening a chart from a board sets `instrumentView`, which renders in the centre
   * slot. If the operator has that pane minimized — and it stays minimized across
   * reloads, so this is a sticky state, not a transient one — the chart mounts into
   * a collapsed dock and the click looks like it did nothing. Measured on the live
   * app: `minimized: ["watchlist","terminal","dashboard"]` while the Chart button
   * fired correctly with the right symbol every time.
   *
   * By SLOT rather than by pane id, because the panes can be rearranged and the
   * caller only knows where its content goes, not which pane is parked there.
   */
  useEffect(() => {
    const onRestoreSlot = (event: Event) => {
      const slot = (event as CustomEvent<WorkspaceSlotId>).detail;
      setLayout((current) => {
        const pane = current.slots[slot];
        return pane ? restorePane(current, pane) : current;
      });
    };
    window.addEventListener('kite-restore-slot', onRestoreSlot);
    return () => window.removeEventListener('kite-restore-slot', onRestoreSlot);
  }, []);

  const syncTerminalStorage = useCallback((pane: WorkspacePaneId, mode: 'minimized' | 'normal' | 'partial' | 'full') => {
    if (pane !== 'terminal') return;
    try { localStorage.setItem('kite_terminal_mode', mode); } catch { void 0; }
  }, []);

  const minimize = useCallback((pane: WorkspacePaneId) => {
    setLayout((current) => minimizePane(current, pane));
    setFocus((current) => current?.pane === pane ? null : current);
    syncTerminalStorage(pane, 'minimized');
  }, [syncTerminalStorage]);

  const restore = useCallback((pane: WorkspacePaneId) => {
    setLayout((current) => restorePane(current, pane));
    syncTerminalStorage(pane, 'normal');
  }, [syncTerminalStorage]);

  const restoreFocus = useCallback(() => {
    setFocus((current) => {
      if (current) syncTerminalStorage(current.pane, 'normal');
      return null;
    });
  }, [syncTerminalStorage]);

  const toggleFocus = useCallback((pane: WorkspacePaneId, mode: WorkspaceFocusMode) => {
    setLayout((current) => restorePane(current, pane));
    setFocus((current) => {
      if (current?.pane === pane && current.mode === mode) {
        syncTerminalStorage(pane, 'normal');
        return null;
      }
      const side = mode === 'half' ? (paneSlot(layout, pane) === 'right' ? 'right' : 'left') : undefined;
      syncTerminalStorage(pane, mode === 'fullscreen' ? 'full' : mode === 'maximized' ? 'partial' : 'normal');
      return { pane, mode, side };
    });
  }, [layout, syncTerminalStorage]);

  const onDragStart = useCallback((pane: WorkspacePaneId, event: React.DragEvent<HTMLDivElement>) => {
    if (layout.locked || focus) { event.preventDefault(); return; }
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', pane);
    setDraggingPane(pane);
  }, [layout.locked, focus]);

  const onDrop = useCallback((slot: WorkspaceSlotId, event: React.DragEvent) => {
    event.preventDefault();
    const raw = draggingPane ?? event.dataTransfer.getData('text/plain');
    if (WORKSPACE_PANES.includes(raw as WorkspacePaneId)) {
      setLayout((current) => movePaneToSlot(current, raw as WorkspacePaneId, slot));
    }
    setDraggingPane(null);
    setDropSlot(null);
  }, [draggingPane]);

  const endDrag = useCallback(() => {
    setDraggingPane(null);
    setDropSlot(null);
  }, []);

  const startResize = useCallback((axis: ResizeAxis, event: React.PointerEvent<HTMLDivElement>) => {
    if (layout.locked) return;
    resizeRef.current = {
      axis, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY,
      startLeft: layout.sizes.left, startRight: layout.sizes.right, startBottom: layout.sizes.bottom,
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    document.body.classList.add('kw-resizing');
    document.body.style.cursor = axis === 'bottom' ? 'row-resize' : 'col-resize';
    setResizing(axis);
  }, [layout.locked, layout.sizes]);

  const moveResize = useCallback((event: React.PointerEvent<HTMLDivElement>) => {
    const session = resizeRef.current;
    const rect = workspaceRef.current?.getBoundingClientRect();
    if (!session || session.pointerId !== event.pointerId || !rect) return;
    const sizes = {
      left: session.axis === 'left' ? session.startLeft + event.clientX - session.startX : session.startLeft,
      right: session.axis === 'right' ? session.startRight - event.clientX + session.startX : session.startRight,
      bottom: session.axis === 'bottom' ? session.startBottom - event.clientY + session.startY : session.startBottom,
    };
    const next = clampWorkspaceSizes(sizes, rect, {
      left: slotIsVisible('left'), right: slotIsVisible('right'), bottom: slotIsVisible('bottom'),
    });
    setLayout((current) => ({ ...current, sizes: next }));
  }, [slotIsVisible]);

  const endResize = useCallback((event: React.PointerEvent<HTMLDivElement>) => {
    const session = resizeRef.current;
    if (!session || session.pointerId !== event.pointerId) return;
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    resizeRef.current = null;
    document.body.classList.remove('kw-resizing');
    document.body.style.cursor = '';
    setResizing(null);
  }, []);

  const resizeWithKeyboard = useCallback((axis: ResizeAxis, event: React.KeyboardEvent<HTMLDivElement>) => {
    const horizontal = axis !== 'bottom';
    if ((horizontal && event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') || (!horizontal && event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return;
    event.preventDefault();
    const rect = workspaceRef.current?.getBoundingClientRect();
    if (!rect) return;
    const step = event.shiftKey ? 48 : 16;
    setLayout((current) => {
      const direction = axis === 'left'
        ? (event.key === 'ArrowRight' ? 1 : -1)
        : axis === 'right'
          ? (event.key === 'ArrowLeft' ? 1 : -1)
          : (event.key === 'ArrowUp' ? 1 : -1);
      const sizes = { ...current.sizes, [axis]: current.sizes[axis] + direction * step };
      return { ...current, sizes: clampWorkspaceSizes(sizes, rect, { left: slotIsVisible('left'), right: slotIsVisible('right'), bottom: slotIsVisible('bottom') }) };
    });
  }, [slotIsVisible]);

  useEffect(() => () => {
    document.body.classList.remove('kw-resizing');
    document.body.style.cursor = '';
  }, []);

  const applyPreset = useCallback((preset: WorkspacePresetId) => {
    setLayout((current) => {
      const rect = workspaceRef.current?.getBoundingClientRect();
      const viewport = rect && rect.width > 0 && rect.height > 0
        ? { width: rect.width, height: rect.height }
        : undefined;
      const next = applyWorkspacePreset(current, preset, viewport);
      if (!rect || rect.width <= 0 || rect.height <= 0) return next;
      const visible = (slot: WorkspaceSlotId) => (
        available.includes(next.slots[slot]) && !next.minimized.includes(next.slots[slot])
      );
      return {
        ...next,
        sizes: clampWorkspaceSizes(next.sizes, rect, {
          left: visible('left'), right: visible('right'), bottom: visible('bottom'),
        }),
      };
    });
    const terminalMode = preset === 'chart' ? 'minimized' : 'normal';
    syncTerminalStorage('terminal', terminalMode);
    window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: terminalMode }));
    setFocus(null);
    setMenuOpen(false);
  }, [available, syncTerminalStorage]);

  const restoreAll = useCallback(() => {
    setLayout((current) => restoreAllPanes(current));
    syncTerminalStorage('terminal', 'normal');
    window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: 'normal' }));
    setFocus(null);
    setMenuOpen(false);
  }, [syncTerminalStorage]);

  const resetArrangement = useCallback(() => {
    setLayout((current) => ({ ...current, slots: { ...cloneDefaultWorkspaceLayout().slots } }));
    setFocus(null);
    setMenuOpen(false);
  }, []);

  const renderPane = (paneId: WorkspacePaneId, compact = false) => (
    <PaneWindow
      key={paneId}
      pane={panes[paneId]}
      inspector={paneId==='dashboard'&&!!mainViewTitle&&studioInspector}
      onCloseDetail={onCloseDetail}
      slot={paneSlot(layout, paneId)}
      locked={layout.locked}
      focus={focus}
      compact={compact}
      onMinimize={minimize}
      onFocus={toggleFocus}
      onRestoreFocus={restoreFocus}
      onDragStart={onDragStart}
      onDragEnd={endDrag}
    />
  );

  const leftVisible = slotIsVisible('left');
  const centerVisible = slotIsVisible('center');
  const rightVisible = slotIsVisible('right');
  const bottomVisible = slotIsVisible('bottom');
  const centerColumnOccupied = centerVisible || bottomVisible;
  const onlyEdgePanes = !centerColumnOccupied;

  const slotStyle = (slot: WorkspaceSlotId): React.CSSProperties => {
    if (slot === 'center') return { gridColumn: '2 / 3', gridRow: '1 / 2' };
    if (slot === 'bottom') return centerVisible ? { gridColumn: '2 / 3', gridRow: '2 / 3' } : { gridColumn: '2 / 3', gridRow: '1 / 3' };
    if (slot === 'left') {
      if (onlyEdgePanes && !rightVisible) return { gridColumn: '1 / 4', gridRow: '1 / 3' };
      if (onlyEdgePanes) return { gridColumn: '1 / 3', gridRow: '1 / 3' };
      return { gridColumn: '1 / 2', gridRow: '1 / 3' };
    }
    if (onlyEdgePanes && !leftVisible) return { gridColumn: '1 / 4', gridRow: '1 / 3' };
    return { gridColumn: '3 / 4', gridRow: '1 / 3' };
  };

  const standardWorkspace = (
    <div
      className="kw-grid-owner"
      style={{
        position: 'absolute', inset: 0, display: 'grid', minWidth: 0, minHeight: 0,
        gridTemplateColumns: `${leftVisible ? layout.sizes.left : 0}px minmax(0,1fr) ${rightVisible ? layout.sizes.right : 0}px`,
        gridTemplateRows: `minmax(0,1fr) ${bottomVisible && centerVisible ? layout.sizes.bottom : 0}px`,
        gap: 0, background: 'var(--k-border-3)',
      }}
    >
      {WORKSPACE_SLOTS.map((slot) => {
        const paneId = layout.slots[slot];
        if (!isVisible(paneId)&&!studio) return null;
        return <div key={slot} data-workspace-slot={slot} style={{
          ...slotStyle(slot), minWidth: 0, minHeight: 0, padding: 0, overflow: 'hidden',
          borderRight: (slot === 'left' && (centerColumnOccupied || rightVisible)) || ((slot === 'center' || slot === 'bottom') && rightVisible) ? '1px solid var(--k-border-3)' : undefined,
          borderTop: slot === 'bottom' && centerVisible ? '1px solid var(--k-border-3)' : undefined,
        }}>{renderPane(paneId)}</div>;
      })}
    </div>
  );

  const focusedWorkspace = focus && isVisible(focus.pane) ? (() => {
    if (focus.mode === 'maximized') {
      return (
        <div style={{ position: 'absolute', inset: 0, zIndex: 60, padding: 0, background: 'var(--k-border-3)' }}>
          {renderPane(focus.pane)}
        </div>
      );
    }
    if (focus.mode === 'fullscreen') return null;
    const companions = available.filter((id) => id !== focus.pane && isVisible(id));
    return (
      <div style={{ position: 'absolute', inset: 0, zIndex: 60, display: 'grid', gridTemplateColumns: 'minmax(0,1fr) minmax(0,1fr)', gap: 1, padding: 0, background: 'var(--k-border-3)' }}>
        <div style={{ minWidth: 0, minHeight: 0, order: focus.side === 'right' ? 2 : 1 }}>{renderPane(focus.pane)}</div>
        <div style={{ minWidth: 0, minHeight: 0, order: focus.side === 'right' ? 1 : 2, display: 'grid', gridTemplateColumns: companions.length > 1 ? 'repeat(2,minmax(0,1fr))' : '1fr', gridAutoRows: 'minmax(0,1fr)', gap: 3 }}>
          {companions.map((id, index) => <div key={id} style={{ minWidth: 0, minHeight: 0, gridColumn: companions.length === 3 && index === 0 ? '1 / -1' : undefined }}>{renderPane(id, true)}</div>)}
        </div>
      </div>
    );
  })() : null;

  const fullscreenWorkspace = !deliveryPage && !mobile && focus?.mode === 'fullscreen' && isVisible(focus.pane)
    ? createPortal(
        <div style={{ position: 'fixed', inset: 0, zIndex: 12000, padding: 8, background: 'var(--k-surface-sunken)', fontFamily: k.fontFamily }}>
          <style>{WORKSPACE_CSS}</style>
          <SimFullscreenTag />
          {renderPane(focus.pane)}
        </div>,
        document.body,
      )
    : null;

  const minimizedAvailable = layout.minimized.filter((id) => available.includes(id));
  // Names the strategy before the contract, and names whichever strategy is
  // actually running — not always SuperTrend, whose endpoint this label came from.
  const scanStatus = useScanStatus();
  const scanning = scanStatus.scanning;
  const autoScan = !!activity?.auto_scan;
  const marketClosed = autoScan && activity?.market_open === false;

  return (
    <TodaySignalPriorityProvider>
    <div {...surface} className="sterling-workspace-shell" data-studio-inspector={studioInspector||undefined} data-studio-history={studioHistory||undefined} data-studio-view={studio?studioView:undefined} data-studio-home={studio&&activeNav==='dashboard'&&!mainViewTitle||undefined} data-mobile={mobile} data-mobile-pane={mobilePane} style={{ display: 'flex', flexDirection: 'row', height: '100%', minWidth: 0, minHeight: 0, overflow: 'hidden', background: 'var(--k-bg)', fontFamily: k.fontFamily }}>
      {studio&&<StellarKitePulse/>}
      <header className="su-classic-page-heading" hidden={!studio}><h1>{studioView==='overview'?displayDetailTitle||selectedStudioTitle||moduleLabel(activeNav):studioView==='signals'?selectedStudioTitle||'Signals':studioView==='watchlist'?'Watchlist':studioView==='terminal'?'Terminal':'Replay'}</h1>{studio&&<StudioOverflow label="Page options"><NotificationBell/><button type="button" className="st-button" onClick={onBasketClick}>Basket {basketCount}</button></StudioOverflow>}</header>
      <style>{WORKSPACE_CSS}</style>

      {applicationSidebar&&createPortal(<KiteSidebarNavigation activeNav={activeNav}
        onNavigate={onNavClick} onOpenSearch={()=>setCommandPaletteOpen(true)}
        onOpenLayout={()=>setCustomizeLayoutOpen(true)}/>,applicationSidebar)}
      {/* Standalone and classic workspaces retain their compact navigation. */}
      {!applicationSidebar && activityRailVisible && !mobile && (
        <KiteActivityRail
          activeNav={activeNav}
          onNavClick={onNavClick}
          onOpenCommandPalette={() => setCommandPaletteOpen(true)}
          onOpenCustomizeLayout={() => setCustomizeLayoutOpen(true)}
        />
      )}

      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0, minHeight: 0, overflow: 'hidden' }}>
        <WorkspaceInformationWindow />
        <div ref={workspaceRef} data-testid="kite-workspace" style={{ position: 'relative', display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0, minHeight: 0, overflow: 'hidden' }}>
          {deliveryPage ? <div className="delivery-page-host" style={{height:'100%',width:'100%',minWidth:0,minHeight:0,overflow:'hidden'}}>{content}</div> : mobile ? <>
            <div className="mobile-pane-tabs" data-scrollable={visibleMobileBar.length>5}
              data-pnl-enabled={mobileNavOptions.mobilePnlVisible}>
              <div className="mobile-pane-shortcuts" data-scrollable={visibleMobileBar.length>5}>
              <div role="tablist" aria-label="Workspace panes"
                style={{display:'contents'}} onKeyDown={event=>{
                  if(!enhanced||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
                  const tabs=[...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
                  const index=tabs.indexOf(document.activeElement as HTMLButtonElement);
                  if(index<0)return;
                  event.preventDefault();
                  const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
                  tabs[next]?.focus();tabs[next]?.click();
                }}>
                {visibleMobileBar.filter(id=>id!=='replay').map(id=>{
                  const isPane=id==='dashboard'||id==='signals'||id==='watchlist'||id==='terminal';
                  const active=id==='dashboard'
                    ? mobilePane==='dashboard'&&activeNav===homeModule
                    : isPane?mobilePane===id:activeNav===id&&mobilePane==='dashboard';
                  const label=id==='dashboard'?'Home':id.charAt(0).toUpperCase()+id.slice(1);
                  const displayLabel=id==='pcr'?'PCR':label;
                  return <button key={id} id={`mobile-pane-tab-${id}`} type="button"
                    role="tab"
                    tabIndex={enhanced?(active?0:-1):undefined}
                    aria-selected={active}
                    aria-controls={isPane?`mobile-pane-${id}`:'mobile-pane-dashboard'}
                    onClick={()=>{
                      if(isPane){
                        const pane=id as WorkspacePaneId;
                        if(!available.includes(pane)){
                          pendingMobilePane.current=pane;
                          onNavClick('dashboard');
                          return;
                        }
                        if(pane==='dashboard'){
                          if(onNavClick(homeModule)===false)return;
                          setMobilePane('dashboard');
                          window.dispatchEvent(new Event('sterling-open-kite'));
                        }else{
                          if(pane==='terminal')window.dispatchEvent(new CustomEvent('kite-terminal-mode',{detail:'normal'}));
                          setMobilePane(pane);
                        }
                      }else{
                        setMobilePane('dashboard');
                        onNavClick(id as NavItem);
                      }
                    }} style={{textDecoration:'none',borderBottom:'none',order:mobileBarWithFooter.indexOf(id)}}>
                    {isPane?<PaneGlyph pane={id as WorkspacePaneId} size={20}/>:<NavigationIcon id={id} size={20}/>}
                    <span>{displayLabel}</span>
                  </button>;
                })}
              </div>
              {visibleMobileBar.includes('replay')&&<button id="mobile-pane-tab-replay" type="button" aria-label="Open replay"
                aria-pressed={useReplayOpenValue} onClick={()=>useReplayStore.getState().setOpen(!useReplayStore.getState().open)}
                style={{textDecoration:'none',borderBottom:'none',order:mobileBarWithFooter.indexOf('replay')}}>
                <NavigationIcon id="replay" size={20}/><span>Replay</span>
              </button>}
              <MobileFooterToggle expanded={footerExpanded} order={mobileBarWithFooter.indexOf('footer')}
                onToggle={()=>setFooterExpanded(open=>!open)}/>
              </div>
              {mobileNavOptions.mobilePnlVisible && <div className="mobile-pnl-dock"
                role="group" aria-label="Mobile Live P&L" data-testid="mobile-pnl-dock">
                <KiteFooterPnl compact onOpenPositions={()=>{
                  setMobilePane('dashboard');
                  onNavClick('positions');
                }}/>
              </div>}
            </div>
            <div className="mobile-pane-host"><MobilePullToRefresh/>
              {available.map(id => <div id={`mobile-pane-${id}`} key={id} role="tabpanel"
                aria-labelledby={enhanced ? `mobile-pane-tab-${id}` : undefined} aria-label={enhanced ? undefined : panes[id].title} hidden={mobilePane !== id} style={{height:'100%', minWidth:0, minHeight:0}}>
                {renderPane(id, true)}
              </div>)}
            </div>
          </> : <>{!focus && standardWorkspace}{focusedWorkspace}</>}

          {!deliveryPage && !mobile && !layout.locked && !focus && leftVisible && centerColumnOccupied && (
            <div className="kw-resizer" data-active={resizing === 'left'} aria-label="Resize left dock" role="separator" tabIndex={0} aria-orientation="vertical" aria-valuenow={layout.sizes.left} onKeyDown={(event) => resizeWithKeyboard('left', event)} onPointerDown={(event) => startResize('left', event)} onPointerMove={moveResize} onPointerUp={endResize} onPointerCancel={endResize} style={{ top: 0, bottom: 0, left: layout.sizes.left - 4, width: 8, cursor: 'col-resize' }} />
          )}
          {!deliveryPage && !mobile && !layout.locked && !focus && rightVisible && (centerColumnOccupied || leftVisible) && (
            <div className="kw-resizer" data-active={resizing === 'right'} aria-label="Resize right dock" role="separator" tabIndex={0} aria-orientation="vertical" aria-valuenow={layout.sizes.right} onKeyDown={(event) => resizeWithKeyboard('right', event)} onPointerDown={(event) => startResize('right', event)} onPointerMove={moveResize} onPointerUp={endResize} onPointerCancel={endResize} style={{ top: 0, bottom: 0, right: layout.sizes.right - 4, width: 8, cursor: 'col-resize' }} />
          )}
          {!deliveryPage && !mobile && !layout.locked && !focus && centerVisible && bottomVisible && (
            <div className="kw-resizer" data-active={resizing === 'bottom'} aria-label="Resize bottom dock" role="separator" tabIndex={0} aria-orientation="horizontal" aria-valuenow={layout.sizes.bottom} onKeyDown={(event) => resizeWithKeyboard('bottom', event)} onPointerDown={(event) => startResize('bottom', event)} onPointerMove={moveResize} onPointerUp={endResize} onPointerCancel={endResize} style={{ left: leftVisible ? layout.sizes.left : 0, right: rightVisible ? layout.sizes.right : 0, bottom: layout.sizes.bottom - 4, height: 8, cursor: 'row-resize' }} />
          )}

          {!mobile && draggingPane && (
            <div aria-label="Pane drop targets" style={{ position: 'absolute', inset: 8, zIndex: 200, display: 'grid', gridTemplateColumns: '24% 1fr 24%', gridTemplateRows: '1fr 24%', gap: 8, pointerEvents: 'none' }}>
              {WORKSPACE_SLOTS.map((slot) => {
                const area: React.CSSProperties = slot === 'left' ? { gridColumn: 1, gridRow: '1 / 3' } : slot === 'right' ? { gridColumn: 3, gridRow: '1 / 3' } : slot === 'center' ? { gridColumn: 2, gridRow: 1 } : { gridColumn: 2, gridRow: 2 };
                return (
                  <button key={slot} type="button" className="kw-drop-zone" data-active={dropSlot === slot} style={{ ...area, pointerEvents: 'auto', borderRadius: 9 }} onDragEnter={(event) => { event.preventDefault(); setDropSlot(slot); }} onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; }} onDrop={(event) => onDrop(slot, event)}>
                    {SLOT_LABEL[slot]}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <footer id="sterling-mobile-footer" className="sterling-workspace-footer" style={{
          position:'relative',height:mobile?'auto':FOOTER_HEIGHT,
          display:mobile&&!footerExpanded?'none':'flex',flexWrap:'nowrap',
          flexShrink:0,alignItems:'center',padding:'0 10px',gap:8,
          borderTop:'1px solid var(--k-border-strong-4)',background:'var(--k-bg)',zIndex:150,minWidth:0,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexShrink:0 }}>
            {onBasketClick && (
              <button type="button" className="kw-pane-control" onClick={onBasketClick} title="Basket" aria-label="Open basket">
                <Icons.Basket />
                {basketCount > 0 && <span className="kite-footer-badge">{basketCount}</span>}
              </button>
            )}
            <NotificationBell />
            <button type="button" className="kw-pane-control" title="Data and strategy information"
              aria-label="Data and strategy information" aria-haspopup="dialog" onClick={()=>openWorkspaceInformation({section:'today'})}>
              <Glyph name="info" size={16} weight={1.8} />
            </button>
          </div>

          <div aria-label="Minimized panes and Kite status" style={{ flex: '1 1 0', minWidth: 0, display: 'flex', alignItems: 'center', gap: 8, overflowX: 'auto', overflowY: 'hidden', scrollbarWidth: 'thin', whiteSpace: 'nowrap' }}>
            {/* Put restore controls first, including on a narrow viewport: users must
                not have to scroll past status text to recover a minimized window. */}
            {minimizedAvailable.length > 0 ? (
              <>
                {minimizedAvailable.length > 1 && (
                  <button type="button" className="kw-dock-chip" onClick={restoreAll} title="Restore all panes" aria-label="Restore all panes" style={{ color: 'var(--k-ink-3)', fontWeight: 700 }}>
                    <ControlIcon kind="restore" />
                    Restore all
                  </button>
                )}
                {minimizedAvailable.map((id) => (
                  <button key={id} type="button" className="kw-dock-chip" onClick={() => restore(id)} title={`Restore ${panes[id].title}`}>
                    <span style={{ color: panes[id].accent, display: 'inline-flex' }}><PaneGlyph pane={id} size={13} /></span>
                    {panes[id].shortTitle}
                  </button>
                ))}
              </>
            ) : null}
            <KiteFooterStatus onOpenSession={() => toggleKiteStatusCard()} />
            {mobile && <MobileBottomBarSettingsButton />}
            {mobile && <InterfaceModeButton className="kw-dock-chip mobile-footer-interface-switch" />}
            <span style={{ width: 1, height: 14, background: 'var(--k-border)', flexShrink: 0 }} />
            <ReplayFooterChip />
          </div>

          <div aria-label="Workspace and engine status" style={{ flex: '0 1 auto', maxWidth: mobile ? '42%' : '50%', minWidth: 0, overflow: 'visible', marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, color: 'var(--k-ink-5)', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
            {(
              <div ref={menuRef} style={{ position: 'relative', display: 'flex', alignItems: 'center', marginRight: 2 }}>
                <button type="button" className="kw-dock-chip" aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)} title="Open workspace layouts">
                  <PaneGlyph pane="dashboard" size={13} />
                  Layout
                  <Glyph name="chevron-down" size={9} weight={2.4} />
                </button>

                {menuOpen && (
                  <div role="dialog" aria-label="Workspace layout menu" style={{ position: 'absolute', right: 0, bottom: 36, width: 330, maxWidth: 'calc(100vw - 20px)', maxHeight: 'min(72vh, 530px)', overflowY: 'auto', padding: 12, border: '1px solid var(--k-border-strong-3)', borderRadius: 10, background: 'var(--k-bg)', boxShadow: 'var(--kite-europe-shadow-xl, 0 14px 44px rgba(0,0,0,.16))', zIndex: 300 }}>
                    <div style={{ padding: '3px 5px 7px', fontSize: 10, fontWeight: 750, color: 'var(--k-dim-2)', letterSpacing: '.08em', textTransform: 'uppercase' }}>Workspace presets</div>
                    {PRESET_META.map((preset) => (
                      <button key={preset.id} type="button" className="kw-menu-button" onClick={() => applyPreset(preset.id)}>
                        <PresetDiagram preset={preset.id} />
                        <span><strong style={{ display: 'block', fontSize: 11.5 }}>{preset.label}</strong><small style={{ color: 'var(--k-dim-2)', fontSize: 10 }}>{preset.detail}</small></span>
                      </button>
                    ))}
                    <div style={{ height: 1, background: 'var(--k-border-3)', margin: '10px 3px' }} />
                    <div style={{ padding: '3px 5px 7px', fontSize: 10, fontWeight: 750, color: 'var(--k-dim-2)', letterSpacing: '.08em', textTransform: 'uppercase' }}>Desktop dock visibility</div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 5, marginBottom: 11 }}>
                      {WORKSPACE_PANES.map((id) => {
                        const hidden = layout.minimized.includes(id);
                        const label = id === 'dashboard' ? 'Main dock' : panes[id].title;
                        return (
                          <button key={id} type="button" className="kw-menu-button"
                            aria-label={`${hidden ? 'Restore' : 'Minimize'} ${label} dock`}
                            aria-pressed={!hidden}
                            onClick={() => hidden ? restore(id) : minimize(id)}
                            style={{ padding: '9px 8px', minHeight: 46, borderColor: hidden ? 'var(--k-border-3)' : 'var(--k-border-strong-3)' }}>
                            <PaneGlyph pane={id} size={15} />
                            <span style={{ minWidth: 0, display: 'flex', flexDirection: 'column' }}>
                              <strong style={{ fontSize: 11 }}>{label}</strong>
                              <small style={{ fontSize: 9, color: hidden ? 'var(--k-faint)' : 'var(--k-green)' }}>{hidden ? 'Minimized' : 'Visible'}</small>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                    <div style={{ padding: '3px 5px 7px', fontSize: 10, fontWeight: 750, color: 'var(--k-dim-2)', letterSpacing: '.08em', textTransform: 'uppercase' }}>Dock controls</div>
                    <button type="button" className="kw-menu-button" onClick={() => { setMenuOpen(false); setCustomizeLayoutOpen(true); }}>
                      <PaneGlyph pane="dashboard" size={14} />
                      <span style={{ fontSize: 11.5 }}>Customize dock arrangement</span>
                    </button>
                    <button type="button" className="kw-menu-button" onClick={resetArrangement}><ControlIcon kind="restore" /><span style={{ fontSize: 11.5 }}>Reset dock positions</span></button>
                    <button type="button" className="kw-menu-button" onClick={restoreAll}><PaneGlyph pane="dashboard" /><span style={{ fontSize: 11.5 }}>Restore all minimized docks</span></button>
                    <button type="button" className="kw-menu-button" aria-pressed={layout.locked} onClick={() => setLayout((current) => ({ ...current, locked: !current.locked }))}>
                      <Glyph name={layout.locked ? 'lock' : 'unlock'} size={14} weight={1.8} />
                      <span style={{ fontSize: 11.5 }}>{layout.locked ? 'Unlock pane movement' : 'Lock pane movement'}</span>
                      <span style={{ marginLeft: 'auto', width: 28, height: 16, padding: 2, borderRadius: 10, background: layout.locked ? 'var(--k-brand)' : 'var(--k-border-strong-3)', display: 'flex', justifyContent: layout.locked ? 'flex-end' : 'flex-start' }}><i style={{ width: 12, height: 12, borderRadius: '50%', background: 'var(--k-bg)' }} /></span>
                    </button>
                    <div style={{ padding: '8px 6px 3px', fontSize: 9.5, lineHeight: 1.45, color: 'var(--k-faint)' }}>Drag any pane title to dock it elsewhere. Double-click a title to maximize. Press Esc to leave focus mode.</div>
                  </div>
                )}
              </div>
            )}
            <div style={{ minWidth: 0, flex: '0 1 auto', display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden' }}>
            {liveCount > 0 && <><span title={`${liveCount} active setup${liveCount === 1 ? '' : 's'}; confirmed holdings appear in Positions`} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 650, color: k.green }}><span style={{ width: 6, height: 6, borderRadius: '50%', background: k.green }} />{liveCount} setups</span><span style={{ width: 1, height: 14, background: 'var(--k-border)' }} /></>}
            <span className={scanning ? 'kl-scan-dot' : undefined} style={{ width: 6, height: 6, borderRadius: '50%', background: scanning ? k.orange : marketClosed ? 'var(--k-faint-2)' : autoScan ? k.orange : 'var(--k-faint-2)' }} aria-hidden="true" />
            <span className={scanning ? 'kl-scan-text' : undefined}
              title={!scanning ? [
                activity?.last_scan_ms ? `Last scan ${fmtAgo(activity.last_scan_ms)}` : '',
                marketClosed ? 'Market closed' : autoScan && activity?.next_scan_ms ? `Next due ${fmtNext(activity.next_scan_ms)}` : '',
              ].filter(Boolean).join(' · ') : undefined}
              style={{ color: scanning ? undefined : 'var(--k-ink-5)', fontWeight: scanning ? 650 : 400 }}>{scanning ? (scanStatus.engineLabel ?? 'Scanning') : autoScan ? 'AUTO SCAN' : 'MANUAL SCAN'}</span>
            {/* The item second, and only where the engine publishes one. `capitalize`
                had to come off the span above: it was title-casing a contract, so
                "TCS OCT 2300 PE" arrived as "Tcs Oct 2300 Pe". */}
            {scanning && scanStatus.detail && (
              <span style={{ opacity: .8 }} title={scanStatus.detail}>· {scanStatus.detail}</span>
            )}
            {!scanning && marketClosed && <span style={{ opacity: .7 }}>· Market closed</span>}

            {!mobile && <KiteFooterPnl onOpenPositions={() => onNavClick('positions')} />}
            </div>
          </div>
        </footer>
      </div>

      {fullscreenWorkspace}

      {instrumentSearchOpen && <div className="instrument-search-backdrop" style={{'--search-mobile-top': `${searchBounds.top}px`, '--search-mobile-bottom': `${searchBounds.bottom}px`} as React.CSSProperties} onClick={e=>{if(e.target===e.currentTarget)setInstrumentSearchOpen(false);}}>
        <section role="dialog" aria-modal="true" aria-label="Search instruments" className="instrument-search-dialog" onKeyDown={e=>{if(e.key==='Escape')setInstrumentSearchOpen(false);}}>
          <header><strong>Search instruments</strong><button aria-label="Close search" onClick={()=>setInstrumentSearchOpen(false)}>✕</button></header>
          {sidebar}
        </section>
      </div>}
      {/* Command Palette Overlay */}
      <KiteCommandPalette
        open={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        onNavClick={onNavClick}
        onOpenChart={onOpenChart}
        onToggleDock={(dock) => {
          setLayout((current) => (current.minimized.includes(dock) ? restorePane(current, dock) : minimizePane(current, dock)));
        }}
      />

      {/* Customize Layout Modal */}
      <CustomizeLayoutModal
        open={customizeLayoutOpen}
        onClose={() => setCustomizeLayoutOpen(false)}
        layout={layout}
        onUpdateLayout={setLayout}
        activityRailVisible={activityRailVisible}
        activityRailAvailable={!applicationSidebar}
        onToggleActivityRail={() => {
          setActivityRailVisible((v) => {
            const next = !v;
            try {
              localStorage.setItem('sterling_activity_rail', String(next));
            } catch {}
            return next;
          });
        }}
        commandBarVisible={commandBarVisible}
        onToggleCommandBar={() => setCommandBarVisible((v) => !v)}
      />
    </div>
    </TodaySignalPriorityProvider>
  );
}
