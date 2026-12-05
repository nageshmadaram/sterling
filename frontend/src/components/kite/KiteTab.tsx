import {WORKSPACE_NAMES} from '../workspaces/workspaceCatalog';
import {isControlPreset} from '../../styles/controlTheme';
import {readControlPage,canonicalResearchDestination} from '../../control/navigation';
import {ResearchResourcePage} from '../../control/ResearchResourcePage';
import {StellarSectionTabs} from '../stellar/StellarWorkspaceUI';
import {StellarSkeleton} from '../stellar/StellarUI';
import {useStellarTheme} from '../stellar/useStellarTheme';
import {useAppearance} from '../../appearance/store';
import {useTheme} from '../../store/useStore';
import {isActiveWorkbenchAppearance} from '../../styles/workbenchTheme';
import {StellarKiteLayout} from '../stellar/StellarKiteLayout';
import {StellarTicker} from '../stellar/StellarTicker';
import {StellarDashboard} from '../stellar/StellarDashboard';
import {NAV_OPTIONS,canOpenKiteNavigation,useExperienceOptions} from '../../store/useExperienceOptions';
import {capabilityAllowed} from '../../store/licensePolicy';
import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import {RouteBreadcrumbs, type RouteCrumb} from '../navigation/RouteBreadcrumbs';
import { useSavedSelection } from '../../hooks/useSavedSelection';
import { notificationDestination } from '../../lib/notificationDestination';
import React, { useState, useEffect, useRef, Suspense, lazy } from 'react';
import { KiteLayout, NavItem, MoreTab } from './KiteLayout';
import { KiteDashboard } from './KiteDashboard';
import { SterlingWatchListWithHoldingsSync } from './SterlingWatchListWithHoldingsSync';
import type { InstrumentTab } from './InstrumentPane';
import { KiteNotifications } from './KiteNotifications';
import { NotificationCentre } from './NotificationCentre';
import { PendingGttProtectionWatcher } from './PendingGttProtectionWatcher';
import { KiteSessionGuard } from './KiteSessionGuard';
import { KiteAuthOverlay } from './KiteLoader';

import type { BoardSignal } from './board/boardTypes';
import { EngineTerminal } from './EngineTerminal';
import { formatInstrument } from '../../lib/instrument';
import { KiteTicker } from './KiteTicker';
import { useKiteAutoSession, useKiteStatus } from '../../hooks/useKite';
const OrderWindow = lazy(() => import('./OrderWindow').then(m => ({ default: m.OrderWindow })));
import { useOrderWindowStore } from '../../store/useOrderWindowStore';
const BasketPane = lazy(() => import('./BasketPane').then(m => ({ default: m.BasketPane })));
import { useKiteBasketStore } from '../../store/useKiteBasketStore';
import { useKiteSettings } from '../../store/useKiteSettings';
import {
  EngineStartupBoundary,
  KiteStartupCoordinator,
  TickerStartupBoundary,
  WatchlistStartupBoundary,
} from './KiteStartupSurfaces';
import { KiteInteractionMotion } from './KiteInteractionMotion';
import { KitePaneErrorBoundary } from './KitePaneErrorBoundary';
import { Icons8Loader } from '../icons8/Icons8Loader';
import { StartupOrLoader } from '../StartupCurtain';
import { k } from '../../styles/kiteUI';
import { type SignalChartData } from '../../types/kiteEngine';
import { hasUnsavedDraft } from './config/unsavedDraftGuard';
import { openSettingsSection } from './config/registry';
import { AdaptiveEdgeRightSidebar } from './AdaptiveEdgeRightSidebar';

// Detail charts and setup inspectors are heavy, optional surfaces. Load their
// bundles only on interaction; the central content already owns a Suspense
// boundary and the broker execution paths are left eagerly available.
const InstrumentPane = lazy(() => import('./InstrumentPane').then(m => ({ default: m.InstrumentPane })));
const SetupChart = lazy(() => import('./SetupChart').then(m => ({ default: m.SetupChart })));
const SignalDetailPane = lazy(() => import('./SignalDetailPane').then(m => ({ default: m.SignalDetailPane })));
const BoardDetailPane = lazy(() => import('./board/BoardDetailPane').then(m => ({ default: m.BoardDetailPane })));

// Lazy-loaded secondary panes for instant initial workspace mount
const DataLakePane = lazy(() => import('./DataLakePane').then(m => ({ default: m.DataLakePane })));
const MarketDataPane = lazy(() => import('./MarketDataPane').then(m => ({ default: m.MarketDataPane })));
const ConnectPane = lazy(() => import('./ConnectPane').then(m => ({ default: m.ConnectPane })));
const HelpPane = lazy(() => import('./HelpPane').then(m => ({ default: m.HelpPane })));
const ChangelogPane = lazy(() => import('./ChangelogPane').then(m => ({ default: m.ChangelogPane })));
const TodoPane = lazy(() => import('./TodoPane').then(m => ({ default: m.TodoPane })));
const MutualFundsPane = lazy(() => import('./MutualFundsPane').then(m => ({ default: m.MutualFundsPane })));
const PortfolioPane = lazy(() => import('./PortfolioPane').then(m => ({ default: m.PortfolioPane })));
const PositionsPane = lazy(() => import('./PositionsPane').then(m => ({ default: m.PositionsPane })));
const OrdersPane = lazy(() => import('./OrdersPane').then(m => ({ default: m.OrdersPane })));
const FundsPane = lazy(() => import('./FundsPane').then(m => ({ default: m.FundsPane })));
const BidsPane = lazy(() => import('./BidsPane').then(m => ({ default: m.BidsPane })));
const AlertsPane = lazy(() => import('./AlertsPane').then(m => ({ default: m.AlertsPane })));
const BacktestPane = lazy(() => import('./BacktestPane').then(m => ({ default: m.BacktestPane })));
const UnifiedBacktestPane = lazy(() => import('../backtest/UnifiedBacktestPane').then(m => ({ default: m.UnifiedBacktestPane })));
const AstroPane = lazy(() => import('./AstroPane').then(m => ({ default: m.AstroPane })));
const OptionsIntelligencePane = lazy(() => import('../../features/options-intelligence/OptionsIntelligencePane').then(m => ({default:m.OptionsIntelligencePane})));
const PcrPane = lazy(() => import('./PcrPane').then(m => ({ default: m.PcrPane })));
const LiveOperationsPanel = lazy(() => import('./LiveOperationsPanel').then(m => ({ default: m.LiveOperationsPanel })));

const PriceRulesPanel = lazy(() => import('./PriceRulesPanel').then(m => ({ default: m.PriceRulesPanel })));

const MORE_TABS: { id: MoreTab; label: string }[] = [
  { id: 'bids', label: 'Bids' },
  { id: 'funds', label: 'Funds' },
  { id: 'mf', label: 'Mutual Funds' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'backtest', label: 'Backtest' },
  { id: 'data', label: 'Data' },
  // The one screen a non-technical operator is expected to read and act on.
  { id: 'operations', label: 'Operations' },
  { id: 'price-rules', label: 'Price Rules' },
];

function MorePane({ activeTab: savedTab, onTabChange }: { activeTab: MoreTab; onTabChange: (t: MoreTab) => void }) {
  const stellar = useStellarTheme();
  const activeTab = MORE_TABS.some(tab => tab.id === savedTab) ? savedTab : 'bids';
  return (
    <div className={stellar ? 'st-section-page st-markets-page' : undefined} style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {stellar ? <StellarSectionTabs label="Additional account sections" value={activeTab} options={MORE_TABS} onChange={onTabChange} panelId="stellar-markets-panel"/> : <div className="more-tabs" role="tablist" aria-label="Additional account sections" style={{ display: 'flex', borderBottom: `1px solid ${k.border}`, background: k.bg, flexShrink: 0 }}>
        {MORE_TABS.map((t) => {
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              data-testid={`more-tab-${t.id}`}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onTabChange(t.id)}
              style={{
                padding: '10px 16px', border: 'none', background: 'transparent', cursor: 'pointer',
                fontSize: 13, fontWeight: active ? 600 : 400,
                color: active ? 'var(--k-brand)' : 'var(--k-ink-4)',
                borderBottom: active ? '2px solid var(--k-brand)' : '2px solid transparent',
                marginBottom: -1, transition: 'color 0.15s',
              }}
            >
              {t.label}
            </button>
          );
        })}
      </div>}
      <div className="st-section-content" id={stellar ? 'stellar-markets-panel' : undefined} role={stellar ? 'tabpanel' : undefined} aria-label={stellar ? MORE_TABS.find(tab => tab.id === activeTab)?.label : undefined} style={{ flex: 1, overflow: 'auto' }}>
        <Suspense fallback={<StartupOrLoader>{stellar ? <StellarSkeleton lines={6}/> : <div role="status" className="kite-section-loading"><Icons8Loader scenario="workspace-data" size="small" /></div>}</StartupOrLoader>}>
          {activeTab === 'bids' && <BidsPane />}
          {activeTab === 'funds' && <FundsPane />}
          {activeTab === 'mf' && <MutualFundsPane />}
          {activeTab === 'alerts' && <AlertsPane />}
          {activeTab === 'backtest' && <BacktestPane />}
          {activeTab === 'data' && <MarketDataPane />}
          {activeTab === 'operations' && <LiveOperationsPanel />}
          {activeTab === 'price-rules' && <PriceRulesPanel />}
        </Suspense>
      </div>
    </div>
  );
}

/** Legacy KITE report links resolve inside the authenticated SPA.
 * A full location.replace() discarded the in-app return route and could
 * strand browser Back on login or the first workspace chooser. */
function LegacyReleaseRedirect({view}:{view:'prs'|'tracker'}){
 useEffect(()=>{
  try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify('dashboard'));}catch{}
  const pr=new URLSearchParams(window.location.search).get('pr');
  window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:{
    destination:'github',view,
    pr:view==='prs'&&pr&&/^[1-9][0-9]{0,8}$/.test(pr)?pr:undefined,
  }}));
 },[view]);
 return <p role="status">Opening Releases…</p>;
}

export function KiteTab() {
  const preset = useAppearance(state => state.settings.preset);
  const theme = useTheme();
  const stellar = isActiveWorkbenchAppearance(preset, theme);
  const control=isControlPreset(preset);
  // All themes accept URL-backed module pages; Control keeps its aliases.
  const requestedPage=new URLSearchParams(window.location.search).get('page');
  const routePage=control?readControlPage():
    requestedPage&&NAV_OPTIONS.some(([id])=>id===requestedPage)&&
    canOpenKiteNavigation(requestedPage,useExperienceOptions.getState().options)&&
    !['pr-report','release-tracker'].includes(requestedPage)
      ? requestedPage as NavItem:undefined;
  const Layout = stellar ? StellarKiteLayout : KiteLayout;
  const preferredSection = useKiteSettings((s) => s.defaultSection);
  const homeNav:NavItem=preferredSection&&
    canOpenKiteNavigation(preferredSection,useExperienceOptions.getState().options)&&
    !['pr-report','release-tracker'].includes(preferredSection) ? preferredSection : 'dashboard';
  const [pcrVersion,setPcrVersion]=useState<'default'|'extended'>('default');
  const commercialUseEnabled=useExperienceOptions(s=>s.options.commercialUseEnabled);
  const extendedVersionEnabled=useExperienceOptions(s=>s.options.extendedVersionEnabled);
  const params = new URLSearchParams(window.location.search);
  // An opaque native-broker callback hint selects only the research screen.
  // ResearchSourceShell independently verifies the signed-in owner and account.
  const brokerResearchHint = /^BRK-[a-f0-9]{24}$/.test(params.get('broker_connection')||'') ? 'options-intelligence' : null;
  const notificationNav = params.get('view') === 'live' ? notificationDestination(params.get('notification')) : null;
  const userNavigatedRef = useRef(Boolean(brokerResearchHint||notificationNav||routePage) || (()=>{try{return Boolean(sessionStorage.getItem('sterling.page.workspace.nav'));}catch{return false;}})());
  const [nav, setNav] = useSavedSelection<NavItem>('workspace.nav', useKiteSettings.getState().defaultSection || 'dashboard', brokerResearchHint||notificationNav||routePage);
  const [moreTab, setMoreTab] = useSavedSelection<MoreTab>('workspace.moreTab', 'bids');
  // Retired destinations may still exist in a user's persisted workspace selection.
  // Resolve them before subsequent navigation instead of rendering an empty main pane.
  useEffect(() => {
    if (!canOpenKiteNavigation(nav,useExperienceOptions.getState().options)) setNav('dashboard');
  }, [nav, setNav, extendedVersionEnabled]);
  const [instrumentView, setInstrumentView] = useState<{ symbol: string; tab: InstrumentTab; trailTarget?: 'fast' | 'mid' | 'slow'; signalData?: SignalChartData } | null>(null);
  const [setupView, setSetupView] = useState<{ token: number; underlying: string } | null>(null);
  const [detailView, setDetailView] = useState<{ token: number; underlying: string; timestamp_ms: number; source?: string } | null>(null);
  // Engines on the shared board carry their whole record in the signal, so
  // their detail page needs no second fetch and no per-engine component.
  const [boardDetail, setBoardDetail] = useState<BoardSignal | null>(null);
  const [savedTerminalMode, setSavedTerminalMode] = useState<'minimized' | 'normal' | 'partial' | 'full' | null>(null);
  const [basketOpen, setBasketOpen] = useState(false);
  useMobileBackLayer(basketOpen,()=>setBasketOpen(false),'basket');
  const basketCount = useKiteBasketStore((s) => s.entries.length);
  const { data: kiteStatus, isLoading: kiteStatusLoading } = useKiteStatus();
  useKiteAutoSession();

  useEffect(() => {
    if (!userNavigatedRef.current && preferredSection && canOpenKiteNavigation(preferredSection,useExperienceOptions.getState().options) && preferredSection !== nav) {
      setNav(preferredSection);
    }
  }, [preferredSection, nav, extendedVersionEnabled]);

  const { isOpen, options, closeOrderWindow } = useOrderWindowStore();

  useEffect(() => { window.dispatchEvent(new CustomEvent('kite-page-changed', {detail:nav})); }, [nav]);

  const handleNavClick = (n: NavItem) => {
    const options=useExperienceOptions.getState().options;
    if(!canOpenKiteNavigation(n,options))return false;
    userNavigatedRef.current = true;
    if (n !== nav && hasUnsavedDraft()) {
      window.dispatchEvent(new CustomEvent('kite-scroll-to-draft-bar'));
      if (!window.confirm('You have unsaved settings changes. Leave this page and discard them?')) {
        return false;
      }
    }
    // Releases is its own workspace. Never mount a legacy KITE report or
    // perform a full-page redirect just because a menu item was clicked.
    if(n==='pr-report'||n==='release-tracker'){
      closeChartView();
      setNav('dashboard');
      window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:{
        destination:'github',view:n==='release-tracker'?'tracker':'prs',
      }}));
      return true;
    }
    closeChartView();
    window.dispatchEvent(new CustomEvent('kite-focus-main-pane'));
    setNav(n);
    setSetupView(null);
    setDetailView(null);
    setBoardDetail(null);
    return true;
  };

  // Primary pages are siblings; normal browser history navigates between
  // them. Only modal/details layers intercept Android Back.
  const historyReady=useRef(false);
  const historyPop=useRef(false);
  const currentModuleUrl=useRef(window.location.href);
  useEffect(()=>{
    if(location.pathname!=='/kite')return;
    const url=new URL(location.href);
    if(url.searchParams.get('page')!==nav){
      url.searchParams.set('page',nav);
      if(control){
        const alias=canonicalResearchDestination(new URLSearchParams(location.search).get('page')||nav,new URLSearchParams(location.search).get('tab'));
        if(!historyReady.current&&alias.module===nav&&alias.tab)url.searchParams.set('tab',alias.tab);
        else url.searchParams.delete('tab');
      }else url.searchParams.delete('tab');
      if(!historyReady.current||historyPop.current)history.replaceState(history.state,'',url);
      else history.pushState(history.state,'',url);
    }
    historyReady.current=true;historyPop.current=false;currentModuleUrl.current=location.href;
  },[control,nav]);
  useEffect(()=>{
    const pop=()=>{
      if(location.pathname!=='/kite')return;
      const requested=new URLSearchParams(location.search).get('page');
      const next=control?(readControlPage()||homeNav):
        requested&&NAV_OPTIONS.some(([id])=>id===requested)&&
        !['pr-report','release-tracker'].includes(requested)?requested as NavItem:homeNav;
      if(next===nav)return;
      if(!canOpenKiteNavigation(next,useExperienceOptions.getState().options)){
        history.replaceState(history.state,'',currentModuleUrl.current);return;
      }
      historyPop.current=true;
      if(handleNavClick(next)===false){
        historyPop.current=false;
        history.replaceState(history.state,'',currentModuleUrl.current);
      }
    };
    addEventListener('popstate',pop);return()=>removeEventListener('popstate',pop);
  },[control,nav,homeNav,handleNavClick]);
  // Explicit migration of former More/Data and More/Backtest selections.
  useEffect(()=>{
    if(!control)return;
    const canonical=canonicalResearchDestination(nav,moreTab);
    if(canonical.module!==nav){
      const url=new URL(location.href);url.searchParams.set('page',canonical.module);url.searchParams.set('tab',canonical.tab!);
      if(handleNavClick(canonical.module)!==false)history.replaceState(history.state,'',url);
    }
  },[control,nav,moreTab]);
  useEffect(() => {
    const cb = (e: Event) => {
      userNavigatedRef.current = true;
      handleNavClick((e as CustomEvent<NavItem>).detail);
    };
    window.addEventListener('kite-nav-click', cb);
    return () => window.removeEventListener('kite-nav-click', cb);
  }, [handleNavClick]);

  useMobileBackLayer(Boolean(instrumentView||setupView||detailView||boardDetail),()=>{closeChartView();setSetupView(null);setDetailView(null);setBoardDetail(null);},'detail-page');
  const mainViewTitle = instrumentView ? `${formatInstrument(instrumentView.symbol)} · ${instrumentView.tab === 'chart' ? 'Chart' : 'Instrument'}` : setupView ? 'Setup chart' : detailView || boardDetail ? 'Signal details' : '';
  useEffect(() => {
    window.dispatchEvent(new CustomEvent('kite-main-view-title', { detail: mainViewTitle }));
    if (mainViewTitle) window.dispatchEvent(new Event('kite-focus-main-pane'));
  }, [mainViewTitle]);

  const handleOpenInstrument = (symbol: string, defaultTab: InstrumentTab | 'chart' | 'option-chain', trailTarget?: 'fast' | 'mid' | 'slow', signalData?: SignalChartData) => {
    if (!instrumentView) {
      const cur = localStorage.getItem('kite_terminal_mode');
      setSavedTerminalMode(cur === 'minimized' || cur === 'partial' || cur === 'full' ? cur : 'normal');
      window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: 'minimized' }));
    }
    // The instrument view renders in the CENTRE slot. If the operator has that pane
    // minimized, it mounts into a collapsed dock and the Chart button looks dead —
    // which is exactly how it was reported. Minimized state persists across reloads,
    // so this is not a transient condition that fixes itself.
    window.dispatchEvent(new CustomEvent('kite-restore-slot', { detail: 'center' }));
    // A detail or setup view outranks the instrument view where `content` is chosen,
    // so opening a chart while either is up would set state that nothing renders.
    // Every other caller clears its siblings; this one did not.
    setDetailView(null);
    setSetupView(null);
    setBoardDetail(null);
    setInstrumentView({ symbol, tab: defaultTab as InstrumentTab, trailTarget, signalData });
  };

  const closeChartView = () => {
    if (savedTerminalMode) {
      window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: savedTerminalMode }));
      setSavedTerminalMode(null);
    }
    setInstrumentView(null);
  };

  let content = null;
  if (setupView) {
    content = <SetupChart token={setupView.token} underlying={setupView.underlying} onClose={() => { closeChartView(); setSetupView(null); }} />;
  } else if (boardDetail) {
    content = <BoardDetailPane signal={boardDetail} onClose={() => { closeChartView(); setBoardDetail(null); }} />;
  } else if (detailView) {
    content = (
      <SignalDetailPane
        token={detailView.token}
        underlying={detailView.underlying}
        timestamp_ms={detailView.timestamp_ms}
        source={detailView.source}
        onClose={() => { closeChartView(); setDetailView(null); }}
        onShowSetup={() => setSetupView(detailView)}
        onOpenChart={(symbol) => handleOpenInstrument(symbol, 'chart')}
        onShowOptionChain={(u) => handleOpenInstrument(u, 'option-chain')}
      />
    );
  } else if (instrumentView) {
    content = (
      <InstrumentPane
        onClose={closeChartView}
        symbol={instrumentView.symbol}
        initialTab={instrumentView.tab}
        trailTarget={instrumentView.trailTarget}
        signalData={instrumentView.signalData}
        onSymbolChange={(newSymbol) => setInstrumentView({ symbol: newSymbol, tab: 'chart', trailTarget: instrumentView.trailTarget, signalData: instrumentView.signalData })}
      />
    );
  } else {
    if (nav === 'dashboard') content = stellar ? <StellarDashboard/> : <KiteDashboard/>;
    else if (nav === 'astro') content = <AstroPane />;
    else if (nav === 'pcr') {
      const allowed=capabilityAllowed(pcrVersion==='extended'?'sterling-pcr':'kite-pcr',commercialUseEnabled);
      content = <section aria-label="PCR workspace">
        <header style={{padding:'12px 16px'}}>
          <div style={{display:'flex',alignItems:'center',gap:12,flexWrap:'wrap'}}>
            <h2 style={{margin:0}}>PCR</h2>
            <select aria-label="PCR version" aria-describedby="pcr-version-note" value={pcrVersion} onChange={event=>setPcrVersion(event.target.value==='extended'?'extended':'default')}>
              <option value="default">Default PCR</option>
              <option value="extended">Extended PCR</option>
            </select>
          </div>
          <p id="pcr-version-note" style={{margin:'6px 0 0',fontSize:'0.85em'}}>Default PCR: original put-call ratio and open-interest view. Extended PCR: six-principle analysis, option-buying research signals and advanced positioning. Switching views does not change trading authorization.</p>
        </header>
        {!allowed ? <p role="alert">The selected PCR implementation is unavailable in this usage mode.</p> : pcrVersion==='extended' ? <OptionsIntelligencePane key="extended-pcr" initialScreen="chain" researchSurface="pcr" /> : <PcrPane key="default-pcr" />}
      </section>;
    }
    else if (nav === 'options-intelligence') content = extendedVersionEnabled ? <OptionsIntelligencePane /> : <KiteDashboard />;
    else if (nav === 'orders') content = <OrdersPane onOpenBasket={() => setBasketOpen(true)} />;
    else if (nav === 'holdings') content = <PortfolioPane view="holdings" />;
    else if (nav === 'positions') content = <PositionsPane onOpenInstrument={handleOpenInstrument} />;
    else if (nav === 'more') content = <MorePane activeTab={moreTab} onTabChange={tab=>{
      if(control&&(tab==='data'||tab==='backtest')){
        const canonical=canonicalResearchDestination('more',tab);
        const url=new URL(location.href);url.searchParams.set('page',canonical.module);url.searchParams.set('tab',canonical.tab!);
        if(handleNavClick(canonical.module)!==false)history.replaceState(history.state,'',url);
      }else setMoreTab(tab);
    }} />;
    else if (nav === 'data') content = control ? <ResearchResourcePage kind="data"/> : <DataLakePane />;
    else if (nav === 'backtest') content = control ? <ResearchResourcePage kind="backtest"/> : <UnifiedBacktestPane />;
    else if (nav === 'connect') content = <ConnectPane />;
    else if (nav === 'help') content = <HelpPane />;
    else if (nav === 'changelog') content = <ChangelogPane />;
    else if (nav === 'todo') content = <TodoPane />;
    else if (nav === 'pr-report') content = <LegacyReleaseRedirect view="prs" />;
    else if (nav === 'release-tracker') content = <LegacyReleaseRedirect view="tracker" />;
  }

  // Stellar and LightV2 render the breadcrumb in their persistent header.
  // Classic renders it here. Primary pages never render a Back/Home control.
  const shellBreadcrumb=stellar||(preset==='lightv2'&&theme==='light');
  if(content&&!shellBreadcrumb&&!['pr-report','release-tracker','pcr'].includes(nav)){
    const moduleTitle=NAV_OPTIONS.find(([id])=>id===nav)?.[1]||`${WORKSPACE_NAMES.kite} page`;
    const segments:RouteCrumb[]=[{label:'Home',onSelect:()=>{handleNavClick(homeNav);}}];
    if(nav!==homeNav||mainViewTitle||homeNav!=='dashboard')
      segments.push({label:moduleTitle,onSelect:mainViewTitle?()=>{handleNavClick(nav);}:undefined});
    if(mainViewTitle)segments.push({label:mainViewTitle});
    content=<>
      <div className="kite-page-route"><RouteBreadcrumbs items={segments}/></div>
      {content}
    </>;
  }

  return (
    <KiteInteractionMotion stellar={stellar}>
        <KiteStartupCoordinator statusLoading={kiteStatusLoading} hasStatus={!!kiteStatus} />
        <Layout
          activeNav={nav}
          mainViewTitle={mainViewTitle}
          onNavClick={handleNavClick}
          onOpenChart={(symbol: string) => handleOpenInstrument(symbol, 'chart')}
          sidebar={
            <WatchlistStartupBoundary>
              <SterlingWatchListWithHoldingsSync onOpenInstrument={handleOpenInstrument} />
            </WatchlistStartupBoundary>
          }
          rightSidebar={
            <EngineStartupBoundary>
              <AdaptiveEdgeRightSidebar
                onSelectSignal={(sel) => { setInstrumentView(null); setSetupView(null); setDetailView(sel); }}
                onOpenBoardDetail={(signal) => { setInstrumentView(null); setSetupView(null); setDetailView(null); setBoardDetail(signal); }}
                onOpenChart={handleOpenInstrument}
              />
            </EngineStartupBoundary>
          }
          bottomBar={<EngineTerminal embedded={stellar}/>}
          centerTopBar={stellar ? <StellarTicker onOpenChart={symbol => handleOpenInstrument(symbol,'chart')}/> :
            <div className="workspace-market-strip" data-page={nav}><TickerStartupBoundary>
              <KiteTicker onOpenChart={(symbol) => handleOpenInstrument(symbol, 'chart')} />
            </TickerStartupBoundary></div>
          }
          content={<KitePaneErrorBoundary resetKey={`${nav}|${moreTab}|${instrumentView?.symbol ?? ''}|${setupView?.token ?? ''}|${detailView?.token ?? ''}|${boardDetail?.id ?? ''}`}>
            <Suspense fallback={<StartupOrLoader>{stellar ? <StellarSkeleton lines={6}/> : <div role="status" className="kite-section-loading"><Icons8Loader scenario="workspace-data" size="small" /></div>}</StartupOrLoader>}>{content}</Suspense>
          </KitePaneErrorBoundary>}
          onBasketClick={() => setBasketOpen(true)}
          basketCount={basketCount}
        />
        <KiteNotifications />
        <NotificationCentre />
        <PendingGttProtectionWatcher />
        <KiteSessionGuard onOpenAccountSettings={() => openSettingsSection('account')} />
        <KiteAuthOverlay />
        <Suspense fallback={<StartupOrLoader>{stellar ? <StellarSkeleton lines={6}/> : <div role="status" className="kite-section-loading"><Icons8Loader scenario="workspace-data" size="small" /></div>}</StartupOrLoader>}>
        {isOpen && options && <OrderWindow options={options} onClose={closeOrderWindow} />}
        {basketOpen && <BasketPane onClose={() => setBasketOpen(false)} />}
        </Suspense>
    </KiteInteractionMotion>
  );
}

export default KiteTab;
