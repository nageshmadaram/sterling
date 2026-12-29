import {KiteEngineStatus} from '../kite/KiteEngineStatus';
import {WorkspaceInformationWindow,openWorkspaceInformation} from '../kite/WorkspaceInformationWindow';
import {TodaySignalPriorityProvider} from '../kite/board/TodaySignalPriority';
import {InstrumentSearchDialog} from '../kite/InstrumentSearchDialog';
import {createPortal} from 'react-dom';
import {useStudioStatusHost} from '../../studio/arc/StudioStatus';
import {KiteFooterStatus} from '../kite/KiteFooterStatus';
import {toggleKiteStatusCard} from '../../store/useKiteStatusCardStore';
import {useArcPageTitles} from '../../studio/arc/pageTitles';
import {useInlineInspector} from '../../studio/arc/useInlineInspector';
import {StudioOverflow} from '../../studio/StudioOverflow';
import {useWorkbench,readWorkbench} from '../../studio/workbench';
import {useEditionStore} from '../../studio/editionStore';
import {useStudioTone} from '../../studio/StudioBoundary';
import '../../studio/frame.css';
import {WORKSPACE_NAMES} from '../workspaces/workspaceCatalog';
import {PageHeader} from '../../control/PageTemplate';
import {isControlPreset} from '../../styles/controlTheme';
import {useAppearance} from '../../appearance/store';
import {useEffect,useRef,useState} from 'react';
import {useQueryClient} from '@tanstack/react-query';
import {Glyph} from '../../art/glyphs/Glyph';
import {useView, useViewStore} from '../../store/useViewStore';
import {useSimStatus} from '../../hooks/useSim';
import {useReplayStore} from '../../hooks/useReplayStore';
import {hasUnsavedDraft} from '../kite/config/unsavedDraftGuard';
import type {KiteLayoutProps} from '../kite/KiteLayout';
import {NotificationBell} from '../kite/NotificationCentre';
import {SimBanner} from '../sim/SimBanner';
import {ReplayDock} from '../kite/replay/ReplayDock';
import {RefreshScope} from '../../refresh/RefreshScope';
import {PaneFreshness} from '../../refresh/PaneFreshness';
import {StellarKitePulse} from './StellarKitePulse';
import {moduleLabel, stellarModule} from './stellarNavigation';
import {useStellarPreferences, WORKBENCH_VIEWS, type WorkbenchView} from './stellarPreferences';
import {StellarBadge, StellarSegmented} from './StellarUI';
import {MOBILE_BAR_ITEMS,canOpenKiteNavigation,useExperienceOptions} from '../../store/useExperienceOptions';
import {useKiteSettings} from '../../store/useKiteSettings';
import {FOOTER_TARGET_EVENT,PENDING_FOOTER_TARGET} from './MobileWorkspaceNavigation';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import type {NavItem} from '../kite/KiteLayout';


const views = [
  {id:'overview',label:'Overview'},
  {id:'watchlist',label:'Watchlist'},
  {id:'signals',label:'Signals'},
  {id:'terminal',label:'Terminal'},
  {id:'replay',label:'Replay'},
] as const;
function WorkRegion({id, title, index, children}: {id: string; title: string; index: string; children: React.ReactNode}) {
  return <RefreshScope id={`stellar-${id}`}><section className={`st-work-region st-region-${id}`} aria-label={title}>
    <header className="st-region-heading"><span className="st-index">{index}</span><h2>{title}</h2><PaneFreshness title={title}/></header><div className="st-region-content">{children}</div>
  </section></RefreshScope>;
}
/** Receives domain-owned elements and callbacks. No legacy terminal/dock shell mounts. */
export function StellarKiteLayout({activeNav, mainViewTitle, onNavClick, sidebar, rightSidebar, bottomBar, centerTopBar, content, onBasketClick, basketCount = 0,onCloseDetail}: KiteLayoutProps) {
  const control=useAppearance(s=>isControlPreset(s.settings.preset));
  const preferredHome=useKiteSettings(state=>state.defaultSection);
  const homeModule:NavItem=preferredHome&&canOpenKiteNavigation(preferredHome,useExperienceOptions.getState().options)
    && !['pr-report','release-tracker'].includes(preferredHome)?preferredHome:'dashboard';
  const preferences = useWorkbench();
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const statusHost=useStudioStatusHost(studio);
  const [instrumentSearchOpen,setInstrumentSearchOpen]=useState(false);
  useEffect(()=>{
    const open=()=>setInstrumentSearchOpen(true),close=()=>setInstrumentSearchOpen(false);
    window.addEventListener('kite-open-watchlist-search',open);
    const events=['kite-focus-main-pane','sterling-order-window-open','sterling-home'];events.forEach(event=>window.addEventListener(event,close));
    return()=>{window.removeEventListener('kite-open-watchlist-search',open);events.forEach(event=>window.removeEventListener(event,close));};
  },[]);

  const studioTone=useStudioTone();
  const queryClient = useQueryClient();
  const book = useView();
  const simulation = useSimStatus();
  const replayOpen = useReplayStore(state => state.open);
  const view = mainViewTitle&&!studio ? 'overview' : preferences.view;
  const showInspector=studio&&!!mainViewTitle&&(view==='signals'||view==='watchlist');
  const inspectorRef=useRef<HTMLDivElement>(null);
  const mobileInspector=useInlineInspector(studio&&!!mainViewTitle&&showInspector,inspectorRef,()=>onCloseDetail?.());
  // A workbench tab is a nested view, not a workspace exit. Android/browser
  // Back from Signals/Watchlist/Terminal/Replay returns to KITE Home first.
  useMobileBackLayer(!mainViewTitle&&view!=='overview',()=>{
    if(view==='replay')useReplayStore.getState().setOpen(false);
    readWorkbench().update({view:'overview'});
  },`stellar-workbench-${view}`);
  const pageTitles=useArcPageTitles(s=>s.entries);
  const selectedTitle=pageTitles[view==='signals'?'signals':activeNav]?.title;
  const displayDetailTitle=studio&&mainViewTitle?pageTitles.instrument?.title||mainViewTitle:mainViewTitle;
  const title = studio&&(view==='signals'||view==='overview'&&!mainViewTitle)?selectedTitle||moduleLabel(activeNav):displayDetailTitle||moduleLabel(activeNav);
  const module = stellarModule(activeNav);
  const pendingFooterView=useRef<WorkbenchView|null>(null);
  useEffect(() => {
    // A KITE module change normally selects Overview; a footer shortcut from
    // a utility page explicitly asks for a different, named KITE workbench view.
    const requested=pendingFooterView.current;
    pendingFooterView.current=null;
    preferences.update({view:requested&&activeNav==='dashboard'?requested:'overview'});
    if(requested==='replay'&&activeNav==='dashboard')useReplayStore.getState().setOpen(true);
  }, [activeNav]);
  useEffect(() => {
    const change = (event: Event) => {
      const next = (event as CustomEvent).detail;
      if (WORKBENCH_VIEWS.includes(next)) {readWorkbench().update({view:next}); if (next === 'replay') useReplayStore.getState().setOpen(true);}
    };
    const refresh = () => {void queryClient.refetchQueries({type:'active'}, {cancelRefetch:false});};
    const focus = () => {const current=readWorkbench();if(useEditionStore.getState().pref.edition==='studio'&&['signals','watchlist'].includes(current.view))return;current.update({view:'overview'});};
    const replay = () => {const next = readWorkbench().view === 'replay' ? 'overview' : 'replay'; readWorkbench().update({view:next}); if (next === 'replay') useReplayStore.getState().setOpen(true);};
    window.addEventListener('stellar-workbench-view', change);
    window.addEventListener('stellar-refresh-workspace', refresh);
    window.addEventListener('kite-focus-main-pane', focus);
    window.addEventListener('kite-toggle-replay-dock', replay);
    return () => {window.removeEventListener('stellar-workbench-view', change);window.removeEventListener('stellar-refresh-workspace', refresh);window.removeEventListener('kite-focus-main-pane', focus);window.removeEventListener('kite-toggle-replay-dock', replay);};
  }, [queryClient]);
  useEffect(() => {if (!replayOpen && readWorkbench().view === 'replay') preferences.update({view:'overview'});}, [replayOpen]);
  // The shared footer is outside KITE's scroll surface. Route its intents
  // into the already-mounted KITE owner; no full-page navigation or reload.
  useEffect(()=>{
    const supported=new Set<string>(MOBILE_BAR_ITEMS.map(([id])=>id));
    const go=(event:Event)=>{
      const target=(event as CustomEvent<string>).detail;
      if(!supported.has(target))return;
      if(target==='dashboard'){
        onNavClick(homeModule);
        readWorkbench().update({view:'overview'});
      }else if(WORKBENCH_VIEWS.includes(target as WorkbenchView)){
        const next=target as WorkbenchView;
        if(activeNav!=='dashboard'){
          pendingFooterView.current=next;
          if(onNavClick('dashboard')===false)pendingFooterView.current=null;
        }else{
          readWorkbench().update({view:next});
          if(next==='replay')useReplayStore.getState().setOpen(true);
        }
      }else if(canOpenKiteNavigation(target,useExperienceOptions.getState().options)){
        onNavClick(target as NavItem);
        readWorkbench().update({view:'overview'});
      }
    };
    window.addEventListener(FOOTER_TARGET_EVENT,go);
    // A user arriving from Releases selected a footer destination before
    // the KITE module was mounted. Consume once, after registration.
    try{
      const pending=sessionStorage.getItem(PENDING_FOOTER_TARGET);
      sessionStorage.removeItem(PENDING_FOOTER_TARGET);
      if(pending)go(new CustomEvent(FOOTER_TARGET_EVENT,{detail:pending}));
    }catch{}
    return()=>window.removeEventListener(FOOTER_TARGET_EVENT,go);
  },[onNavClick,activeNav]);
  const selectView = (next: WorkbenchView) => {preferences.update({view:next}); if (next === 'replay') useReplayStore.getState().setOpen(true);};
  const selectBook = (next: 'live' | 'simulation') => {
    if (next === book || (next === 'simulation' && !simulation.isSuccess)) return;
    if (hasUnsavedDraft() && !window.confirm('Discard unsaved settings changes and switch book?')) return;
    window.dispatchEvent(new Event('sterling-home'));
    useViewStore.getState().setView(next);
  };
  const accountBookSelect = <select className="st-inline-select" aria-label="Account book" value={book} onChange={event => selectBook(event.currentTarget.value === 'simulation' ? 'simulation' : 'live')}>
    <option value="live">Broker</option><option value="simulation" disabled={book !== 'simulation' && !simulation.isSuccess}>Simulation</option>
  </select>;
  const selectWorkspaceView = (value: string) => {
    const next = WORKBENCH_VIEWS.find(option => option === value);
    if (next) selectView(next);
  };
  const studioOverview=studio&&view==='overview'&&activeNav==='dashboard'&&!mainViewTitle;
  const showResearch = view === 'overview' && activeNav === 'dashboard' && !mainViewTitle && preferences.research;
  const workspaceTools=(<details className="su-workspace-tools" open={studio?undefined:true}><summary hidden={!studio}>View</summary><div className="st-workspace-controls"><label className="st-view-select"><span className="st-sr-only">Workspace view</span><select className="st-inline-select" aria-label="Workspace view" value={view} onChange={event => selectWorkspaceView(event.currentTarget.value)}>{views.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}</select></label><details className="st-view-options"><summary><Glyph name="settings" size={15}/>View options</summary><div><label>Data density<select className="st-inline-select" value={preferences.density} onChange={event => preferences.update({density:event.currentTarget.value === 'compact' ? 'compact' : 'comfortable'})}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label><label><input type="checkbox" checked={preferences.research} onChange={event => preferences.update({research:event.target.checked})}/>Research panel</label><label><input type="checkbox" checked={preferences.terminal} onChange={event => preferences.update({terminal:event.target.checked})}/>Activity panel</label><button type="button" className="st-button" onClick={() => preferences.update({research:false,terminal:false,density:'comfortable',view:'overview'})}>Reset view</button><button type="button" className="st-button" onClick={() => window.dispatchEvent(new Event('stellar-refresh-workspace'))}>Refresh</button></div></details></div>
    </details>);
  return <TodaySignalPriorityProvider><main data-edition={studio?'studio':undefined} data-tone={studio?studioTone:undefined} id="sterling-main" className="st-kite" aria-label={`${WORKSPACE_NAMES.kite} workspace`} tabIndex={-1} data-view={view}>
    <StellarKitePulse/>
    <WorkspaceInformationWindow/>
    <InstrumentSearchDialog open={instrumentSearchOpen} onClose={()=>setInstrumentSearchOpen(false)}>{sidebar}</InstrumentSearchDialog>
    {studio&&view==='overview'&&!['backtest','astro','more','data'].includes(activeNav)&&centerTopBar&&<div className="su-workspace-ticker">{centerTopBar}</div>}
    {statusHost&&createPortal(<div className="su-status-actions">{onBasketClick&&<button type="button" aria-label="Open basket" onClick={onBasketClick}><Glyph name="layers" size={16}/></button>}<button type="button" aria-label="Data and strategy information" onClick={()=>openWorkspaceInformation({section:'today'})}><Glyph name="info" size={16}/></button><KiteFooterStatus onOpenSession={()=>toggleKiteStatusCard()}/><button type="button" aria-label="Open replay dock" onClick={()=>window.dispatchEvent(new Event('kite-toggle-replay-dock'))}><Glyph name="replay" size={16}/>Replay</button><NotificationBell/><KiteEngineStatus/></div>,statusHost)}
    <SimBanner/>
    {control || studio ? <PageHeader title={view==='overview'||studio&&view==='signals'?title:views.find(option=>option.id===view)?.label||title}
      description={studio?undefined:mainViewTitle?'Instrument research and signal context':view==='overview'?module?.description||'Account and workspace context':view==='terminal'?'Engine events and diagnostics.':'Your saved instruments, signals and replay controls.'}
      context={studio?undefined:<>{module?.group||'Trading'} / {book==='simulation'?'SIMULATION BOOK':'BROKER BOOK'}</>}
      actions={studio?<StudioOverflow label="Page options" compact><NotificationBell/><button type="button" className="st-button" aria-label={studio?`Open basket ${basketCount}`:'Open basket'} onClick={onBasketClick}><Glyph name="layers" size={15}/>Basket{studio?' ':null}{studio?<span aria-hidden="true"><StellarBadge>{basketCount}</StellarBadge></span>:<StellarBadge>{basketCount}</StellarBadge>}</button>{accountBookSelect}{workspaceTools}</StudioOverflow>:<><NotificationBell/><button type="button" className="st-button" aria-label={studio?`Open basket ${basketCount}`:'Open basket'} onClick={onBasketClick}><Glyph name="layers" size={15}/>Basket{studio?' ':null}{studio?<span aria-hidden="true"><StellarBadge>{basketCount}</StellarBadge></span>:<StellarBadge>{basketCount}</StellarBadge>}</button>{accountBookSelect}</>}/> : (<header className="st-page-heading"><div><h1>{view === 'overview' ? title : views.find(option => option.id === view)?.label}</h1></div><div className="st-page-actions"><NotificationBell/><button type="button" className="st-button" aria-label={studio?`Open basket ${basketCount}`:'Open basket'} onClick={onBasketClick}><Glyph name="layers" size={15}/>Basket{studio?' ':null}{studio?<span aria-hidden="true"><StellarBadge>{basketCount}</StellarBadge></span>:<StellarBadge>{basketCount}</StellarBadge>}</button>{accountBookSelect}</div></header>)}

    {!studio&&workspaceTools}
    <div className="st-workbench" data-studio-overview={studioOverview||undefined} data-studio-inspector={showInspector||undefined} data-research={showResearch}>
      {mobileInspector&&<div className="su-inspector-mask" onClick={()=>onCloseDetail?.()} aria-hidden="true"/>}
      <div ref={inspectorRef} className="st-primary-region" data-studio-mobile-inspector={mobileInspector||undefined} role={mobileInspector?'dialog':undefined} aria-modal={mobileInspector?true:undefined} aria-label={mobileInspector?title:undefined} tabIndex={mobileInspector?-1:undefined} hidden={view !== 'overview'&&!showInspector}>{mobileInspector&&<header className="su-inspector-heading"><h2>{displayDetailTitle}</h2><button type="button" data-inspector-close aria-label="Close instrument inspector" onClick={()=>onCloseDetail?.()}><Glyph name="close" size={20}/></button></header>}<RefreshScope id={`stellar-module-${activeNav}`}><section className="st-module-canvas" data-module={mainViewTitle ? 'instrument' : activeNav} aria-label={title}><div className="st-module-body">{content}</div></section></RefreshScope></div>
      {/* Elements stay mounted when changing focus, retaining searches, drafts and scroll. */}
      <div className="st-research-region" hidden={!studioOverview && !showResearch && view !== 'watchlist' && view !== 'signals'} data-focused={view !== 'overview'}>
        {showResearch && <div className="st-research-tabs"><StellarSegmented label="Research panel" value={preferences.researchTab} onChange={researchTab => preferences.update({researchTab})} options={[{id:'signals',label:'Signals'},{id:'watchlist',label:'Watchlist'}]}/><button type="button" className="st-icon-button" aria-label="Hide research panel" onClick={() => preferences.update({research:false})}><Glyph name="close" size={15}/></button></div>}
        <div className="st-research-body" hidden={!studioOverview && view !== 'watchlist' && !(showResearch && preferences.researchTab === 'watchlist')}><WorkRegion id="watchlist" title="Watchlist" index="02">{sidebar}</WorkRegion></div>
        <div className="st-research-body" hidden={!studioOverview && view !== 'signals' && !(showResearch && preferences.researchTab === 'signals')}><WorkRegion id="signals" title="Strategy signals" index="03">{rightSidebar}</WorkRegion></div>
      </div>
      <div className="st-terminal-region" hidden={view !== 'terminal' && !(preferences.terminal && view === 'overview')} data-focused={view === 'terminal'}><WorkRegion id="terminal" title="Engine activity" index="04">{bottomBar}</WorkRegion></div>
      <div className="st-replay-region" hidden={view !== 'replay'}><ReplayDock embedded/></div>
    </div>
  </main></TodaySignalPriorityProvider>;
}
