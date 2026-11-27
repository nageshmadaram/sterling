import {WORKSPACE_NAMES} from '../workspaces/workspaceCatalog';
import {PageHeader} from '../../control/PageTemplate';
import {isControlPreset} from '../../styles/controlTheme';
import {useAppearance} from '../../appearance/store';
import {useEffect,useRef} from 'react';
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
  {id:'overview',label:'Workspace',icon:'dashboard'},
  {id:'watchlist',label:'Watchlist',icon:'eye'},
  {id:'signals',label:'Signals',icon:'activity'},
  {id:'terminal',label:'Terminal',icon:'terminal'},
  {id:'replay',label:'Replay',icon:'replay'},
] as const;
function WorkRegion({id, title, index, children}: {id: string; title: string; index: string; children: React.ReactNode}) {
  return <RefreshScope id={`stellar-${id}`}><section className={`st-work-region st-region-${id}`} aria-label={title}>
    <header className="st-region-heading"><span className="st-index">{index}</span><h2>{title}</h2><PaneFreshness title={title}/></header><div className="st-region-content">{children}</div>
  </section></RefreshScope>;
}
/** Receives domain-owned elements and callbacks. No legacy terminal/dock shell mounts. */
export function StellarKiteLayout({activeNav, mainViewTitle, onNavClick, sidebar, rightSidebar, bottomBar, centerTopBar, content, onBasketClick, basketCount = 0}: KiteLayoutProps) {
  const control=useAppearance(s=>isControlPreset(s.settings.preset));
  const preferredHome=useKiteSettings(state=>state.defaultSection);
  const homeModule:NavItem=preferredHome&&canOpenKiteNavigation(preferredHome,useExperienceOptions.getState().options)
    && !['pr-report','release-tracker'].includes(preferredHome)?preferredHome:'dashboard';
  const preferences = useStellarPreferences();
  const queryClient = useQueryClient();
  const book = useView();
  const simulation = useSimStatus();
  const replayOpen = useReplayStore(state => state.open);
  const view = mainViewTitle ? 'overview' : preferences.view;
  // A workbench tab is a nested view, not a workspace exit. Android/browser
  // Back from Signals/Watchlist/Terminal/Replay returns to KITE Home first.
  useMobileBackLayer(!mainViewTitle&&view!=='overview',()=>{
    if(view==='replay')useReplayStore.getState().setOpen(false);
    useStellarPreferences.getState().update({view:'overview'});
  },`stellar-workbench-${view}`);
  const title = mainViewTitle || moduleLabel(activeNav);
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
      if (WORKBENCH_VIEWS.includes(next)) {useStellarPreferences.getState().update({view:next}); if (next === 'replay') useReplayStore.getState().setOpen(true);}
    };
    const refresh = () => {void queryClient.refetchQueries({type:'active'}, {cancelRefetch:false});};
    const focus = () => useStellarPreferences.getState().update({view:'overview'});
    const replay = () => {const next = useStellarPreferences.getState().view === 'replay' ? 'overview' : 'replay'; useStellarPreferences.getState().update({view:next}); if (next === 'replay') useReplayStore.getState().setOpen(true);};
    window.addEventListener('stellar-workbench-view', change);
    window.addEventListener('stellar-refresh-workspace', refresh);
    window.addEventListener('kite-focus-main-pane', focus);
    window.addEventListener('kite-toggle-replay-dock', replay);
    return () => {window.removeEventListener('stellar-workbench-view', change);window.removeEventListener('stellar-refresh-workspace', refresh);window.removeEventListener('kite-focus-main-pane', focus);window.removeEventListener('kite-toggle-replay-dock', replay);};
  }, [queryClient]);
  useEffect(() => {if (!replayOpen && useStellarPreferences.getState().view === 'replay') preferences.update({view:'overview'});}, [replayOpen]);
  // The shared footer is outside KITE's scroll surface. Route its intents
  // into the already-mounted KITE owner; no full-page navigation or reload.
  useEffect(()=>{
    const supported=new Set<string>(MOBILE_BAR_ITEMS.map(([id])=>id));
    const go=(event:Event)=>{
      const target=(event as CustomEvent<string>).detail;
      if(!supported.has(target))return;
      if(target==='dashboard'){
        onNavClick(homeModule);
        useStellarPreferences.getState().update({view:'overview'});
      }else if(WORKBENCH_VIEWS.includes(target as WorkbenchView)){
        const next=target as WorkbenchView;
        if(activeNav!=='dashboard'){
          pendingFooterView.current=next;
          if(onNavClick('dashboard')===false)pendingFooterView.current=null;
        }else{
          useStellarPreferences.getState().update({view:next});
          if(next==='replay')useReplayStore.getState().setOpen(true);
        }
      }else if(canOpenKiteNavigation(target,useExperienceOptions.getState().options)){
        onNavClick(target as NavItem);
        useStellarPreferences.getState().update({view:'overview'});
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
  const showResearch = view === 'overview' && activeNav === 'dashboard' && !mainViewTitle && preferences.research;
  return <main id="sterling-main" className="st-kite" aria-label={`${WORKSPACE_NAMES.kite} workspace`} tabIndex={-1} data-view={view}>
    <StellarKitePulse/>
    <SimBanner/>
    <div className="st-market-ribbon" aria-label="Market ticker">{centerTopBar}</div>
    {control ? <PageHeader title={view==='overview'?title:views.find(option=>option.id===view)?.label||title}
      description={mainViewTitle?'Instrument research and signal context':view==='overview'?module?.description||'Account and workspace context':view==='terminal'?'Engine events and diagnostics.':'Your saved instruments, signals and replay controls.'}
      context={<>{module?.group||'Trading'} / {book==='simulation'?'SIMULATION BOOK':'BROKER BOOK'}</>}
      actions={<><NotificationBell/><button type="button" className="st-button" aria-label="Open basket" onClick={onBasketClick}><Glyph name="layers" size={15}/>Basket<StellarBadge>{basketCount}</StellarBadge></button><StellarSegmented label="Account book" value={book} onChange={selectBook} options={[{id:'live',label:'Broker'},{id:'simulation',label:'Simulation',disabled:book !== 'simulation' && !simulation.isSuccess}]}/></>}/> : (<header className="st-page-heading"><div><p className="st-eyebrow">{view === 'overview' && module ? module.group.toUpperCase() : 'KITE'} <span>/</span> {book === 'simulation' ? 'SIMULATION BOOK' : 'BROKER BOOK'}</p><h1>{view === 'overview' ? title : views.find(option => option.id === view)?.label}</h1><p>{mainViewTitle ? 'Instrument research and signal context' : activeNav === 'dashboard' && view === 'overview' ? 'Your account, market context and strategy workspace.' : view === 'overview' ? module?.description || 'Tools and data for the connected account.' : view === 'terminal' ? 'Engine events and diagnostics from the existing activity stream.' : 'Signals, instruments and replay controls from your saved workspace.'}</p></div><div className="st-page-actions"><NotificationBell/><button type="button" className="st-button" aria-label="Open basket" onClick={onBasketClick}><Glyph name="layers" size={15}/>Basket<StellarBadge>{basketCount}</StellarBadge></button><StellarSegmented label="Account book" value={book} onChange={selectBook} options={[{id:'live',label:'Broker'},{id:'simulation',label:'Simulation',disabled:book !== 'simulation' && !simulation.isSuccess}]}/></div></header>)}

    <div className="st-workspace-controls"><StellarSegmented label="Workspace view" value={view} onChange={selectView} options={views}/><div className="st-view-controls"><StellarSegmented label="Data density" value={preferences.density} onChange={density => preferences.update({density})} options={[{id:'comfortable',label:'Comfortable'},{id:'compact',label:'Compact'}]}/><details className="st-view-options"><summary><Glyph name="settings" size={15}/>View</summary><div><label><input type="checkbox" checked={preferences.research} onChange={event => preferences.update({research:event.target.checked})}/>Research panel</label><label><input type="checkbox" checked={preferences.terminal} onChange={event => preferences.update({terminal:event.target.checked})}/>Activity panel</label><button type="button" className="st-button" onClick={() => preferences.update({research:true,terminal:false,density:'comfortable',view:'overview'})}>Reset workspace view</button></div></details><button type="button" className="st-icon-button" aria-label="Refresh workspace" onClick={() => window.dispatchEvent(new Event('stellar-refresh-workspace'))}><Glyph name="refresh" size={16}/></button></div></div>
    <div className="st-workbench" data-research={showResearch}>
      <div className="st-primary-region" hidden={view !== 'overview'}><RefreshScope id={`stellar-module-${activeNav}`}><section className="st-module-canvas" data-module={mainViewTitle ? 'instrument' : activeNav} aria-label={title}><div className="st-module-body">{content}</div></section></RefreshScope></div>
      {/* Elements stay mounted when changing focus, retaining searches, drafts and scroll. */}
      <div className="st-research-region" hidden={!showResearch && view !== 'watchlist' && view !== 'signals'} data-focused={view !== 'overview'}>
        {showResearch && <div className="st-research-tabs"><StellarSegmented label="Research panel" value={preferences.researchTab} onChange={researchTab => preferences.update({researchTab})} options={[{id:'signals',label:'Signals'},{id:'watchlist',label:'Watchlist'}]}/><button type="button" className="st-icon-button" aria-label="Hide research panel" onClick={() => preferences.update({research:false})}><Glyph name="close" size={15}/></button></div>}
        <div className="st-research-body" hidden={view !== 'watchlist' && !(showResearch && preferences.researchTab === 'watchlist')}><WorkRegion id="watchlist" title="Watchlist" index="02">{sidebar}</WorkRegion></div>
        <div className="st-research-body" hidden={view !== 'signals' && !(showResearch && preferences.researchTab === 'signals')}><WorkRegion id="signals" title="Strategy signals" index="03">{rightSidebar}</WorkRegion></div>
      </div>
      <div className="st-terminal-region" hidden={view !== 'terminal' && !(preferences.terminal && view === 'overview')} data-focused={view === 'terminal'}><WorkRegion id="terminal" title="Engine activity" index="04">{bottomBar}</WorkRegion></div>
      <div className="st-replay-region" hidden={view !== 'replay'}><ReplayDock embedded/></div>
    </div>
    <footer className="st-workspace-footnote"><span><i className="st-status-dot"/>{book === 'simulation' ? 'Simulation uses virtual funds' : 'Broker data follows the connected account'}</span><button type="button" onClick={() => onNavClick('help')}>Workspace help <Glyph name="arrow-right" size={12}/></button></footer>
  </main>;
}
