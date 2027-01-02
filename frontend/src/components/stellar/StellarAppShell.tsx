import {useStudioPageScroll} from '../../studio/arc/useStudioPageScroll';
import {StudioStatus,StudioStatusBadge} from '../../studio/arc/StudioStatus';
import {PreviewHeader,PreviewNavigation,PreviewDock,type Navigation} from '../../studio/previewParity/PreviewLayout';
import '../../studio/previewParity/integration.css';
import {useWorkbench,readWorkbench} from '../../studio/workbench';
import {useEditionStore} from '../../studio/editionStore';
import {useStudioTone} from '../../studio/StudioBoundary';
import '../../studio/frame.css';
import '../../studio/arc/designAtlas.css';
import '../../studio/arc/workspaces.css';
import '../../studio/arc/research.css';
import '../../studio/arc/data.css';
import '../../studio/arc/accountTools.css';
import '../../studio/arc/brokerRecords.css';
import '../../studio/arc/marketDepth.css';
import '../../studio/arc/evidence.css';
import '../../studio/arc/tablet.css';
import '../../studio/arc/navigation.css';
import '../../studio/arc/activeControls.css';
import '../../studio/arc/fields.css';
import '../../studio/arc/rightDock.css';
import {
  StudioRightDock,
  INSPECT_SIGNAL_EVENT,
  OrdersMiniTab,
  PositionsMiniTab,
  HoldingsMiniTab,
  WatchlistMiniTab,
  type InspectedSignalPayload,
  type RightDockTabId,
  type StudioRightDockPrefs,
} from '../../studio/arc/StudioRightDock';
import {StudioNavigationDialog} from '../../studio/arc/StudioNavigationDialog';
import {isControlPreset} from '../../styles/controlTheme';
import {ControlNavigation} from '../../control/ControlNavigation';
import {controlDestinations,type ControlDestination,readControlPage} from '../../control/navigation';
import {useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode} from 'react';
import {QueryClientContext} from '@tanstack/react-query';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useNavigationSwipe} from '../../hooks/useNavigationSwipe';
import {useAppearance} from '../../appearance/store';
import {useSetTheme} from '../../store/useStore';
import {DEFAULT_EXPERIENCE_OPTIONS,EXPERIENCE_KEY,useExperienceOptions,canOpenKiteNavigation,type MobileBarId} from '../../store/useExperienceOptions';
import {KiteFooterPnl} from '../kite/KiteFooterPnl';
import {useKiteSettings} from '../../store/useKiteSettings';
import {openKiteStatusCard} from '../../store/useKiteStatusCardStore';
import {AccountMenu} from '../AccountMenu';
import {SterlingLogo} from '../SterlingLogo';
import {SterlingFooter} from '../SterlingFooter';
import {MobileWorkspaceNavigation} from './MobileWorkspaceNavigation';
import {RouteBreadcrumbs, type RouteCrumb} from '../navigation/RouteBreadcrumbs';
import {WORKSPACE_GLYPHS, WORKSPACE_NAMES, type Workspace} from '../WorkspaceChooser';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import type {NavItem} from '../kite/KiteLayout';
import {moduleLabel, stellarModules, STELLAR_NAV_GROUPS} from './stellarNavigation';
import {useStellarPreferences} from './stellarPreferences';
import {StellarCommandPalette, type StellarCommand} from './StellarCommandPalette';
import {useArchivedTools} from '../../hooks/useArchivedTools';

export type StellarDestination = Workspace | 'home' | 'hub' | 'administration' | 'github';
type Props = {enabled?: boolean; legacyHeader?: ReactNode; current: string; session?: SessionPolicy; allowed: boolean; githubAllowed?:boolean; utilityInfo?:boolean; utilityInfoPage?:'about'|'help'|null; verifiedAt: number; onNavigate: (next: StellarDestination) => boolean | void; onChoose: () => void; children: ReactNode};
const workspaceOrder: Workspace[] = ['kite','radio','tv'];
function initialModule(): NavItem {
  const routePage=readControlPage(); if(routePage&&canOpenKiteNavigation(routePage,useExperienceOptions.getState().options))return routePage;
  try {const saved = JSON.parse(sessionStorage.getItem('sterling.page.workspace.nav') || 'null'); if (stellarModules([]).some(module => module.id === saved)) return saved;} catch {}
  const saved=useKiteSettings.getState().defaultSection || 'dashboard';
  return canOpenKiteNavigation(saved,useExperienceOptions.getState().options)?saved:'dashboard';
}
const DEFAULT_LEFT_DOCK_WIDTH = 212;
const MIN_LEFT_DOCK_WIDTH = 160;
const DEFAULT_RIGHT_DOCK_WIDTH = 520;
const MIN_RIGHT_DOCK_WIDTH = 260;
const MIN_MIDDLE_PANE_WIDTH = 260;
const clampLeftWidth = (v: number, rightReserve = 0) => {
  const max = typeof window !== 'undefined' ? Math.max(MIN_LEFT_DOCK_WIDTH, window.innerWidth - rightReserve - MIN_MIDDLE_PANE_WIDTH) : Math.max(MIN_LEFT_DOCK_WIDTH, v);
  return Math.max(MIN_LEFT_DOCK_WIDTH, Math.min(max, Math.round(v)));
};
const clampDockWidth = (v: number, leftReserve = 0) => {
  const max = typeof window !== 'undefined' ? Math.max(MIN_RIGHT_DOCK_WIDTH, window.innerWidth - leftReserve - MIN_MIDDLE_PANE_WIDTH) : Math.max(MIN_RIGHT_DOCK_WIDTH, v);
  return Math.max(MIN_RIGHT_DOCK_WIDTH, Math.min(max, Math.round(v)));
};
function readLeftDockWidth(): number {
  try { const n = Number(localStorage.getItem('sterling.arc.leftDockWidth')); return Number.isFinite(n) && n > 0 ? clampLeftWidth(n) : DEFAULT_LEFT_DOCK_WIDTH; } catch { return DEFAULT_LEFT_DOCK_WIDTH; }
}
const VALID_RIGHT_TABS: RightDockTabId[] = ['new-tab', 'inspector', 'orders', 'positions', 'holdings', 'watchlist', 'overview'];
const VALID_DEFAULT_TABS: Exclude<RightDockTabId, 'new-tab'>[] = ['inspector', 'orders', 'positions', 'holdings', 'watchlist', 'overview'];
type SplitViewId = 'orders' | 'positions' | 'holdings' | 'watchlist';
function readDockBool(key: string, fallback: boolean): boolean {
  try { const raw = localStorage.getItem(key); return raw === null ? fallback : raw === '1'; } catch { return fallback; }
}
function readDockWidth(): number {
  try { const n = Number(localStorage.getItem('sterling.arc.rightDockWidth')); return Number.isFinite(n) && n > 0 ? clampDockWidth(n) : DEFAULT_RIGHT_DOCK_WIDTH; } catch { return DEFAULT_RIGHT_DOCK_WIDTH; }
}
function readDockPrefs(): StudioRightDockPrefs {
  try {
    const raw = JSON.parse(localStorage.getItem('sterling.arc.rightDockPrefs') || 'null');
    const defaultTab: Exclude<RightDockTabId, 'new-tab'> = VALID_DEFAULT_TABS.includes(raw?.defaultTab) ? raw.defaultTab : 'inspector';
    return { defaultTab, autoInspect: typeof raw?.autoInspect === 'boolean' ? raw.autoInspect : true };
  } catch { return { defaultTab: 'inspector', autoInspect: true }; }
}
function readDockTabs(defaultTab: Exclude<RightDockTabId, 'new-tab'>): RightDockTabId[] {
  try {
    const raw = JSON.parse(localStorage.getItem('sterling.arc.rightDockTabs') || 'null');
    if (Array.isArray(raw)) {
      const cleaned = raw.filter((t): t is RightDockTabId => VALID_RIGHT_TABS.includes(t));
      if (cleaned.length > 0) return Array.from(new Set(cleaned));
    }
  } catch {}
  return [defaultTab];
}

export function StellarAppShell({enabled = true, legacyHeader, current, session, allowed, githubAllowed=false, utilityInfo=false, utilityInfoPage=null, verifiedAt, onNavigate, onChoose, children}: Props) {
  const preferences = useWorkbench();
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const studioTone=useStudioTone();
  const navId = useId();
  const order = useExperienceOptions(state => state.options.navOrder);
  const pinnedIds=useExperienceOptions(state=>state.options.pinnedNavigation);
  const {isToolVisible}=useArchivedTools();
  // The left navigation is the discovery surface even for user-hidden shortcuts.
  // Archived tools (Astrology, Backtest, Data) stay hidden by default until enabled in Settings -> Archived.
  const modules = stellarModules([], order).filter(module=>isToolVisible(module.id));
  const pinnedModules=pinnedIds.map(id=>modules.find(module=>module.id===id))
    .filter((module):module is (typeof modules)[number]=>module!==undefined);
  const [activeModule, setActiveModule] = useState<NavItem>(initialModule);
  const homeSection=useKiteSettings(state=>state.defaultSection);
  const [detailTitle,setDetailTitle]=useState('');
  const [releasesView,setReleasesView]=useState(()=>new URLSearchParams(window.location.search).get('view')||'prs');
  const [mobile, setMobile] = useState(() => window.matchMedia?.('(max-width: 960px)').matches ?? false);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const [studioNavigation,setStudioNavigation]=useState(false);
  const [studioStatusOpen,setStudioStatusOpen]=useState(false);
  const [leftDockOpen,setLeftDockOpen]=useState<boolean>(()=>readDockBool('sterling.arc.leftDockOpen',true));
  const [leftDockWidth,setLeftDockWidth]=useState<number>(readLeftDockWidth);
  const [draggingLeftDock,setDraggingLeftDock]=useState(false);
  const [layoutLocked,setLayoutLocked]=useState<boolean>(()=>readDockBool('sterling.arc.layoutLocked',false));
  const toggleLayoutLock=useCallback(()=>setLayoutLocked(prev=>{const next=!prev;try{localStorage.setItem('sterling.arc.layoutLocked',next?'1':'0');}catch{}return next;}),[]);
  const [rightDockOpen,setRightDockOpen]=useState<boolean>(()=>readDockBool('sterling.arc.rightDockOpen',true));
  const [rightDockMaximized,setRightDockMaximized]=useState<boolean>(false);
  const [splitOpen,setSplitOpen]=useState<boolean>(()=>readDockBool('sterling.arc.splitOpen',false));
  const [splitView,setSplitView]=useState<SplitViewId>('orders');
  const [midMenuOpen,setMidMenuOpen]=useState(false);
  const [overviewMenuOpen,setOverviewMenuOpen]=useState(false);
  const [linkCopied,setLinkCopied]=useState(false);
  const [leftNavQuery,setLeftNavQuery]=useState('');
  const [pinnedModulesMap,setPinnedModulesMap]=useState<Record<string,boolean>>(()=>{
    try{return JSON.parse(localStorage.getItem('sterling.arc.pinnedViews')||'{}')||{};}catch{return {};}
  });
  const [recentSignals,setRecentSignals]=useState<InspectedSignalPayload[]>([]);
  const midActionsRef=useRef<HTMLDivElement>(null);
  const [rightDockWidth,setRightDockWidth]=useState<number>(readDockWidth);
  const [rightDockPrefs,setRightDockPrefs]=useState<StudioRightDockPrefs>(readDockPrefs);
  const [rightDockTabs,setRightDockTabs]=useState<RightDockTabId[]>(()=>readDockTabs(readDockPrefs().defaultTab));
  const [rightDockActiveTab,setRightDockActiveTab]=useState<RightDockTabId>(()=>{
    try{const raw=localStorage.getItem('sterling.arc.rightDockActiveTab') as RightDockTabId|null;if(raw&&VALID_RIGHT_TABS.includes(raw))return raw;}catch{}
    return readDockPrefs().defaultTab;
  });
  const [draggingDock,setDraggingDock]=useState(false);
  const toggleLeftDock=useCallback(()=>setLeftDockOpen(prev=>{const next=!prev;try{localStorage.setItem('sterling.arc.leftDockOpen',next?'1':'0');}catch{}return next;}),[]);
  const setRightDockOpenPersist=useCallback((next:boolean)=>{setRightDockOpen(next);if(!next)setRightDockMaximized(false);try{localStorage.setItem('sterling.arc.rightDockOpen',next?'1':'0');}catch{}},[]);
  const toggleRightDock=useCallback(()=>setRightDockOpen(prev=>{const next=!prev;if(!next)setRightDockMaximized(false);try{localStorage.setItem('sterling.arc.rightDockOpen',next?'1':'0');}catch{}return next;}),[]);
  const toggleRightMaximize=useCallback(()=>{setRightDockOpen(true);setRightDockMaximized(prev=>!prev);try{localStorage.setItem('sterling.arc.rightDockOpen','1');}catch{}},[]);
  const toggleSplit=useCallback(()=>setSplitOpen(prev=>{const next=!prev;try{localStorage.setItem('sterling.arc.splitOpen',next?'1':'0');}catch{}return next;}),[]);
  const togglePinActiveModule=useCallback(()=>{
    setPinnedModulesMap(prev=>{
      const next={...prev,[activeModule]:!prev[activeModule]};
      try{localStorage.setItem('sterling.arc.pinnedViews',JSON.stringify(next));}catch{}
      return next;
    });
  },[activeModule]);
  useEffect(()=>{
    const onInspect=(ev:Event)=>{
      const detail=(ev as CustomEvent<InspectedSignalPayload>).detail;
      if(!detail)return;
      setRecentSignals(prev=>[detail,...prev.filter(x=>!(x.source===detail.source&&x.id===detail.id))].slice(0,20));
    };
    window.addEventListener(INSPECT_SIGNAL_EVENT,onInspect as EventListener);
    return ()=>window.removeEventListener(INSPECT_SIGNAL_EVENT,onInspect as EventListener);
  },[]);
  useEffect(()=>{
    if(!midMenuOpen&&!overviewMenuOpen)return;
    const onDown=(ev:MouseEvent)=>{
      if(midActionsRef.current&&!midActionsRef.current.contains(ev.target as Node)){
        setMidMenuOpen(false);setOverviewMenuOpen(false);
      }
    };
    document.addEventListener('mousedown',onDown);
    return ()=>document.removeEventListener('mousedown',onDown);
  },[midMenuOpen,overviewMenuOpen]);
  useEffect(()=>{
    if(!(studio&&current==='kite'&&allowed))return;
    const onKey=(ev:KeyboardEvent)=>{
      if(ev.key==='Escape'){
        if(midMenuOpen||overviewMenuOpen){setMidMenuOpen(false);setOverviewMenuOpen(false);return;}
        if(rightDockMaximized){setRightDockMaximized(false);return;}
      }
      const target=ev.target as HTMLElement|null;
      const inField=target&&(target.tagName==='INPUT'||target.tagName==='TEXTAREA'||target.tagName==='SELECT'||target.isContentEditable);
      if(inField)return;
      const mod=ev.ctrlKey||ev.metaKey;
      if(!mod)return;
      if(ev.key.toLowerCase()==='b'&&!ev.shiftKey){ev.preventDefault();toggleLeftDock();}
      else if(ev.key.toLowerCase()==='b'&&ev.shiftKey){ev.preventDefault();toggleRightDock();}
      else if(ev.key==='\\'){ev.preventDefault();toggleSplit();}
    };
    window.addEventListener('keydown',onKey);
    return ()=>window.removeEventListener('keydown',onKey);
  },[studio,current,allowed,midMenuOpen,overviewMenuOpen,rightDockMaximized,toggleLeftDock,toggleRightDock,toggleSplit]);
  const handleAddRightTab=useCallback((tab:RightDockTabId)=>{
    setRightDockTabs(prev=>{
      const next=prev.includes(tab)?prev:[...prev,tab];
      try{localStorage.setItem('sterling.arc.rightDockTabs',JSON.stringify(next));}catch{}
      return next;
    });
    setRightDockActiveTab(tab);
    try{localStorage.setItem('sterling.arc.rightDockActiveTab',tab);}catch{}
    setRightDockOpenPersist(true);
  },[setRightDockOpenPersist]);
  const handleSelectRightTab=useCallback((tab:RightDockTabId)=>{
    setRightDockActiveTab(tab);
    try{localStorage.setItem('sterling.arc.rightDockActiveTab',tab);}catch{}
  },[]);
  const handleCloseRightTab=useCallback((tab:RightDockTabId)=>{
    setRightDockTabs(prev=>{
      if(prev.length<=1)return prev;
      const next=prev.filter(t=>t!==tab);
      try{localStorage.setItem('sterling.arc.rightDockTabs',JSON.stringify(next));}catch{}
      setRightDockActiveTab(curr=>{
        const resolved=curr===tab?next[next.length-1]:curr;
        try{localStorage.setItem('sterling.arc.rightDockActiveTab',resolved);}catch{}
        return resolved;
      });
      return next;
    });
  },[]);
  const handleUpdateRightPrefs=useCallback((patch:Partial<StudioRightDockPrefs>)=>{
    setRightDockPrefs(prev=>{
      const next={...prev,...patch};
      try{localStorage.setItem('sterling.arc.rightDockPrefs',JSON.stringify(next));}catch{}
      return next;
    });
  },[]);
  const handleResetLeftWidth=useCallback(()=>{
    setLeftDockWidth(DEFAULT_LEFT_DOCK_WIDTH);
    try{localStorage.setItem('sterling.arc.leftDockWidth',String(DEFAULT_LEFT_DOCK_WIDTH));}catch{}
  },[]);
  const handleResetRightWidth=useCallback(()=>{
    setRightDockWidth(DEFAULT_RIGHT_DOCK_WIDTH);
    try{localStorage.setItem('sterling.arc.rightDockWidth',String(DEFAULT_RIGHT_DOCK_WIDTH));}catch{}
  },[]);
  const onLeftSplitterPointerDown=useCallback((ev:React.PointerEvent<HTMLDivElement>)=>{
    if(layoutLocked)return;
    ev.preventDefault();
    try{ev.currentTarget.setPointerCapture?.(ev.pointerId);}catch{}
    const startX=ev.clientX;
    const startWidth=leftDockWidth;
    const rightReserve=rightDockOpen?rightDockWidth:0;
    setDraggingLeftDock(true);
    document.body.classList.add('arc-is-resizing');
    const onMove=(moveEv:PointerEvent)=>{
      setLeftDockWidth(clampLeftWidth(startWidth+(moveEv.clientX-startX),rightReserve));
    };
    const onUp=(upEv:PointerEvent)=>{
      const next=clampLeftWidth(startWidth+(upEv.clientX-startX),rightReserve);
      setLeftDockWidth(next);
      try{localStorage.setItem('sterling.arc.leftDockWidth',String(next));}catch{}
      setDraggingLeftDock(false);
      document.body.classList.remove('arc-is-resizing');
      window.removeEventListener('pointermove',onMove);
      window.removeEventListener('pointerup',onUp);
    };
    window.addEventListener('pointermove',onMove);
    window.addEventListener('pointerup',onUp);
  },[layoutLocked,leftDockWidth,rightDockOpen,rightDockWidth]);
  const onSplitterPointerDown=useCallback((ev:React.PointerEvent<HTMLDivElement>)=>{
    if(layoutLocked)return;
    ev.preventDefault();
    try{ev.currentTarget.setPointerCapture?.(ev.pointerId);}catch{}
    const startX=ev.clientX;
    const startWidth=rightDockWidth;
    const leftReserve=leftDockOpen?leftDockWidth:0;
    setDraggingDock(true);
    document.body.classList.add('arc-is-resizing');
    const onMove=(moveEv:PointerEvent)=>{
      const next=clampDockWidth(startWidth+(startX-moveEv.clientX),leftReserve);
      setRightDockWidth(next);
    };
    const onUp=(upEv:PointerEvent)=>{
      const next=clampDockWidth(startWidth+(startX-upEv.clientX),leftReserve);
      setRightDockWidth(next);
      try{localStorage.setItem('sterling.arc.rightDockWidth',String(next));}catch{}
      setDraggingDock(false);
      document.body.classList.remove('arc-is-resizing');
      window.removeEventListener('pointermove',onMove);
      window.removeEventListener('pointerup',onUp);
    };
    window.addEventListener('pointermove',onMove);
    window.addEventListener('pointerup',onUp);
  },[layoutLocked,leftDockOpen,leftDockWidth,rightDockWidth]);
  const queryClient=useContext(QueryClientContext);
  const expOptions=useExperienceOptions(state=>state.options);
  const openStudioCommands=()=>{if(studio&&!enabled&&current==='kite')window.dispatchEvent(new CustomEvent('kite-open-command-palette'));else setPalette(true);};
  const [mediaView,setMediaView]=useState('home');
  useEffect(()=>setMediaView('home'),[current]);
  const [workspaceNavOpen, setWorkspaceNavOpen] = useState(false);
  const [pinnedOpen,setPinnedOpen]=useState(true);
  const [now, setNow] = useState(Date.now);
  const drawerRef = useRef<HTMLElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  useStudioPageScroll(studio&&current==='kite',stageRef);
  const appearance = useAppearance();
  // LightV2 is a Light-colour opt-in: only its chrome shares Stellar's navigation model.
  const lightV2 = enabled && appearance.settings.preset === 'lightv2' && appearance.settings.base === 'light';
  const overlayNavigation = mobile || lightV2;
  useModalLayer(enabled && overlayNavigation && drawer, drawerRef, () => setDrawer(false));
  useMobileBackLayer(enabled && overlayNavigation && drawer, () => setDrawer(false), 'stellar-navigation');
  useNavigationSwipe(enabled && mobile,drawer,drawerRef,()=>setDrawer(true),()=>setDrawer(false));
  useMobileBackLayer(enabled && palette, () => setPalette(false), 'stellar-commands');
  const setTheme = useSetTheme();
  const control = isControlPreset(appearance.settings.preset);
  const dark = appearance.settings.base !== 'light';
  const customOrder=order.length!==DEFAULT_EXPERIENCE_OPTIONS.navOrder.length||order.some((id,index)=>id!==DEFAULT_EXPERIENCE_OPTIONS.navOrder[index]);
  const destinations = controlDestinations(session,githubAllowed,[],order);
  const granted = workspaceOrder.filter(workspace => session?.features[workspace] && session.visibility?.[workspace] !== false);
  const canKite = granted.includes('kite');
  useEffect(()=>{if(!studio||!allowed||!canKite||current!=='kite'){setStudioNavigation(false);setStudioStatusOpen(false);}},[studio,allowed,canKite,current]);
  const title = control && current === 'home' ? 'Home' : current === 'kite' ? (canKite ? moduleLabel(activeModule) : 'Workspace unavailable') : current === 'home' ? 'Workspace overview' : current === 'administration' ? 'Administration' : current==='github'?'Releases': WORKSPACE_NAMES[current as Workspace] || 'SterlingHQ';
  const workspaceIdentity = current==='kite'?(canKite&&allowed?WORKSPACE_NAMES.kite:'Access restricted'):current==='home'?'Workspaces':current==='github'?'Releases':title;
  const routeKey = `${enabled}:${current}:${activeModule}:${preferences.view}:${detailTitle}:${releasesView}:${utilityInfoPage||''}`;
  const previousRouteKey = useRef(routeKey);
  useEffect(()=>{
    if(previousRouteKey.current===routeKey)return;
    previousRouteKey.current=routeKey;
    const stage=stageRef.current;
    if(!stage)return;
    stage.classList.remove('st-transitioning');
    const frame=window.requestAnimationFrame(()=>stage.classList.add('st-transitioning'));
    const timer=window.setTimeout(()=>stage.classList.remove('st-transitioning'),500);
    return()=>{window.cancelAnimationFrame(frame);window.clearTimeout(timer);};
  },[routeKey]);
  useEffect(() => {
    const query = window.matchMedia?.('(max-width: 960px)');
    const update = () => {setMobile(query?.matches ?? false); setDrawer(false);};
    query?.addEventListener('change', update);
    return () => query?.removeEventListener('change', update);
  }, []);
  useLayoutEffect(() => {
    const update = (event: Event) => {const id = (event as CustomEvent).detail; if (canOpenKiteNavigation(id,useExperienceOptions.getState().options)) setActiveModule(id);};
    window.addEventListener('kite-page-changed', update);
    return () => window.removeEventListener('kite-page-changed', update);
  }, []);
  useEffect(() => {setDrawer(false); setPalette(false);}, [current, enabled]);
  useEffect(()=>{
    const detail=(event:Event)=>setDetailTitle((event as CustomEvent<string>).detail||'');
    const release=()=>setReleasesView(new URLSearchParams(window.location.search).get('view')||'prs');
    window.addEventListener('kite-main-view-title',detail);
    window.addEventListener('popstate',release);
    window.addEventListener('sterling-releases-view-changed',release);
    return()=>{
      window.removeEventListener('kite-main-view-title',detail);
      window.removeEventListener('popstate',release);
      window.removeEventListener('sterling-releases-view-changed',release);
    };
  },[]);
  useEffect(()=>{if(current!=='kite')setDetailTitle('');},[current]);
  useEffect(()=>{if(current==='github')setReleasesView(new URLSearchParams(window.location.search).get('view')||'prs');},[current]);
  useEffect(() => {
    if (!enabled) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [enabled]);
  useEffect(() => {
    if (!enabled) return;
    const open = () => {if (!document.querySelector('dialog[open],.sterling-profile-modal,[aria-modal="true"]:not(.st-drawer):not(.st-command)')) {setDrawer(false);setPalette(true);}};
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !event.altKey) {event.preventDefault(); open();}
    };
    window.addEventListener('keydown', key);
    window.addEventListener('kite-open-command-palette', open);
    const mediaKey = (event: MessageEvent) => {
      if (!allowed || !['radio','tv'].includes(current) || event.data?.type !== 'sterling.media.command-palette') return;
      const frame = document.querySelector<HTMLIFrameElement>(`[data-testid="sterling-${current}-frame"]`);
      if (frame?.contentWindow && event.source === frame.contentWindow) open();
    };
    window.addEventListener('message',mediaKey);
    return () => {window.removeEventListener('keydown', key); window.removeEventListener('kite-open-command-palette', open); window.removeEventListener('message',mediaKey);};
  }, [enabled,current,allowed]);
  const navigate = (destination: StellarDestination) => {
    // A pending workspace draft can veto navigation; do not dismiss the drawer
    // and make the user reopen it after cancelling the confirmation.
    if (onNavigate(destination) === false) return false;
    setDrawer(false);
    return true;
  };
  const goModule = useCallback((id: NavItem) => {
    if (!canKite || !canOpenKiteNavigation(id,useExperienceOptions.getState().options)) return;
    if (current !== 'kite') {
      if (onNavigate('kite') === false) return;
      try {sessionStorage.setItem('sterling.page.workspace.nav', JSON.stringify(id));} catch {}
    }
    // The domain page owns the draft decision; do not reset its panels before that decision.
    setDrawer(false);
    window.dispatchEvent(new CustomEvent('stellar-workbench-view', {detail:'overview'}));
    window.dispatchEvent(new CustomEvent('kite-nav-click', {detail:id}));
  }, [canKite, current, onNavigate]);
  const navigateControl = (item:ControlDestination) => {
    if(item.module) {
      if(!canKite||!canOpenKiteNavigation(item.module,useExperienceOptions.getState().options))return;
      if (current !== 'kite') {
        if (onNavigate('kite') === false) return;
        try {sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify(item.module));} catch {}
      }
      setDrawer(false);
      window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:item.module}));
    } else navigate(item.workspace === 'home' ? 'hub' : item.workspace);
  };
  const account = (section: string) => {setDrawer(false); requestAnimationFrame(() => window.dispatchEvent(new CustomEvent('sterling-open-profile', {detail:{section}})));};
  const commands: StellarCommand[] = session ? [
    {id:'home', title:'Workspace overview', description:'Your accessible SterlingHQ workspaces', group:'Workspaces', icon:'home', run:() => navigate('hub')},
    ...granted.map(workspace => ({id:workspace,title:WORKSPACE_NAMES[workspace],description:workspace === 'kite' ? 'Trading and market research' : workspace === 'radio' ? 'Stations, library and listening' : 'Channels, guide and viewing',group:'Workspaces',icon:WORKSPACE_GLYPHS[workspace],run:() => navigate(workspace)})),
    ...(githubAllowed ? [{id:'github',title:'Releases',description:'Pull requests, tracker and release control',group:'Workspaces',icon:'connect',run:()=>navigate('github')}] : []),
    ...(session.administrator ? [{id:'administration',title:'Administration',description:'People, access and service connections',group:'Workspaces',icon:'shield',run:() => navigate('administration')}] : []),
    ...(canKite ? modules.map(module => ({id:`module-${module.id}`,title:module.label,description:module.description,group:`${WORKSPACE_NAMES.kite} modules`,icon:module.icon,run:() => goModule(module.id)})) : []),
    ...(canKite && current === 'kite' && allowed && !lightV2 ? [
      {id:'watchlist-search',title:'Search instruments',description:'Find symbols and contracts in your watchlist',group:'Quick actions',icon:'search',run:() => {window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'watchlist'})); requestAnimationFrame(() => window.dispatchEvent(new Event('kite-open-watchlist-search')));}},
      {id:'refresh',title:'Refresh workspace',description:'Request current data from the active book',group:'Quick actions',icon:'refresh',run:() => window.dispatchEvent(new Event('stellar-refresh-workspace'))},
      {id:'signals',title:'Open signals',description:'Inspect the strategy signal board',group:'Quick actions',icon:'activity',run:() => window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'signals'}))},
      {id:'terminal',title:'Open terminal',description:'Read engine activity and server logs',group:'Quick actions',icon:'terminal',run:() => window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'terminal'}))},
      {id:'replay',title:'Session replay',description:'Inspect historical simulation sessions',group:'Quick actions',icon:'replay',run:() => window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'replay'}))},
    ] : []),
    {id:'profile',title:'Your profile',description:'Identity and profile picture',group:'Account',icon:'user',run:() => account('profile')},
    {id:'appearance',title:'Appearance',description:'Theme, typography and motion',group:'Account',icon:'sun',run:() => account('appearance')},
    {id:'security',title:'Security and sessions',description:'SterlingHQ account controls',group:'Account',icon:'shield',run:() => account('security')},
  ] : [];
  const activeCommands = control ? [
    ...destinations.map(item=>({id:item.id,title:item.label,description:item.description,group:item.group,icon:item.icon,run:()=>navigateControl(item)})),
    ...commands.filter(command=>command.group==='Account'||command.group==='Quick actions'),
  ] : commands;
  const sidebar = <>
    <div className="st-brand"><span className="st-brand-mark" aria-label="SterlingHQ terminal emblem"><SterlingLogo size={27}/></span><div><strong>{'SterlingHQ'}</strong><small>{control ? 'CONTROL' : 'CONNECTED WORKSPACE'}</small></div><button className="st-icon-button st-collapse" type="button" aria-label={overlayNavigation ? 'Close navigation' : preferences.collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => overlayNavigation ? setDrawer(false) : preferences.update({collapsed:!preferences.collapsed})}><Glyph name={overlayNavigation ? 'close' : 'half'} size={17}/></button></div>
    {!control && <button type="button" className="st-workspace-switch" aria-label="Choose workspace" onClick={() => {setDrawer(false); onChoose();}} title="Switch workspace"><Glyph name="layers" size={17}/><span>{current === 'kite' && canKite && allowed ? `${WORKSPACE_NAMES.kite} workspace` : current === 'radio' ? 'Echo workspace' : current === 'tv' ? 'Space workspace' : 'All workspaces'}</span><Glyph name="chevron-down" size={14}/></button>}
    {!control && <button type="button" className="st-sidebar-search" aria-label="Search SterlingHQ commands" onClick={() => {setDrawer(false); requestAnimationFrame(() => setPalette(true));}}><Glyph name="search" size={17}/><span>Quick search</span><kbd>Ctrl / ⌘ K</kbd></button>}
    {!control&&!lightV2&&githubAllowed&&<button type="button" className="st-sidebar-search" onClick={()=>navigate('github')}><Glyph name="connect" size={17}/><span>GitHub</span></button>}
    <div className="st-nav-scroll">
      {canKite && allowed && pinnedModules.length>0 && <nav className="st-nav st-pinned-nav" aria-label="Pinned navigation">
        <div className="st-nav-group">
          <button type="button" className="st-nav-group-toggle" aria-label="Pinned" aria-expanded={pinnedOpen}
            aria-controls={`${navId}-pinned`} onClick={()=>setPinnedOpen(previous=>!previous)}>
            <Glyph name="bookmark" size={15}/><span className="st-nav-label">Pinned</span>
            <span className="st-nav-group-chevron" aria-hidden="true"><Glyph name="chevron-down" size={13}/></span>
          </button>
          <div id={`${navId}-pinned`} className="st-nav-group-items" role="group" aria-label="Pinned destinations" hidden={!pinnedOpen}>
            {pinnedModules.map(module=><button key={module.id} type="button" title={module.label}
              aria-current={current==='kite'&&activeModule===module.id?'page':undefined}
              onClick={()=>goModule(module.id)}><Glyph name={module.icon} size={17}/><span>{module.label}</span></button>)}
          </div>
        </div>
      </nav>}
      {lightV2 && <nav className="st-nav st-lightv2-workspaces" aria-label="SterlingHQ workspaces">
        <button type="button" className="st-nav-group-toggle" aria-expanded={workspaceNavOpen} aria-controls={`${navId}-workspaces`} onClick={() => setWorkspaceNavOpen(!workspaceNavOpen)}>
          <Glyph name="layers" size={16}/><span className="st-nav-label">Workspaces</span><span className="st-nav-group-chevron" aria-hidden="true"><Glyph name="chevron-down" size={14}/></span>
        </button>
        <div id={`${navId}-workspaces`} className="st-nav-group-items" hidden={!workspaceNavOpen}>
          <button type="button" aria-current={current === 'home' ? 'page' : undefined} onClick={() => navigate('hub')}><Glyph name="home" size={18}/><span>Overview</span></button>
          {granted.map(workspace => <button key={workspace} type="button" aria-current={current === workspace ? 'page' : undefined} onClick={() => navigate(workspace)}>
            <Glyph name={WORKSPACE_GLYPHS[workspace]} size={18}/><span>{WORKSPACE_NAMES[workspace]}</span>
          </button>)}
          {githubAllowed && <button type="button" aria-current={current === 'github' ? 'page' : undefined} onClick={() => navigate('github')}><Glyph name="connect" size={18}/><span>GitHub</span></button>}
          {session?.administrator && <button type="button" aria-current={current === 'administration' ? 'page' : undefined} onClick={() => navigate('administration')}><Glyph name="shield" size={18}/><span>Administration</span></button>}
        </div>
      </nav>}
      {control ? <ControlNavigation items={destinations} preserveCustomOrder={customOrder} current={current} module={activeModule} onNavigate={navigateControl}/> : canKite && allowed && <nav className="st-nav st-module-nav" aria-label={`${WORKSPACE_NAMES.kite} modules`}>{STELLAR_NAV_GROUPS.map(group => {
      const items = modules.filter(module => module.group === group);
      if (!items.length && !(lightV2 && group === 'System' && current === 'kite' && allowed)) return null;
      const expanded = preferences.expandedGroups[group];
      const panelId = `${navId}-${group.toLowerCase()}`;
      return <div className="st-nav-group" key={group}>
        <button type="button" className="st-nav-group-toggle" title={group} aria-label={group} aria-expanded={expanded} aria-controls={panelId} onClick={() => preferences.update({expandedGroups:{...preferences.expandedGroups,[group]:!expanded}})}>
          <Glyph name={group === 'Trading' ? 'activity' : group === 'Research' ? 'search' : 'settings'} size={15}/><span className="st-nav-label">{group}</span><span className="st-nav-group-chevron" aria-hidden="true"><Glyph name="chevron-down" size={13}/></span>
        </button>
        <div id={panelId} className="st-nav-group-items" role="group" aria-label={`${group} modules`} hidden={!expanded}>{items.map(module => <button key={module.id} title={module.label} type="button" aria-current={current === 'kite' && activeModule === module.id ? 'page' : undefined} onClick={() => goModule(module.id)}><Glyph name={module.icon} size={17}/><span>{module.label}</span>{current === 'kite' && activeModule === module.id && <i/>}</button>)}
          {lightV2 && group === 'System' && current === 'kite' && allowed && <button type="button" onClick={() => {setDrawer(false); window.dispatchEvent(new Event('sterling-kite-customize-layout'));}}><Glyph name="settings" size={17}/><span>Customize layout</span></button>}
          {lightV2 && group === 'System' && current === 'kite' && allowed && <button type="button" onClick={() => {setDrawer(false); openKiteStatusCard();}}><Glyph name="shield" size={17}/><span>Broker account &amp; session</span></button>}
        </div>
      </div>;
    })}</nav>}</div>
    <div className="st-sidebar-footer"><div className="st-sidebar-note"><span className="st-status-dot" data-tone={session ? 'positive' : 'warning'}/><span>{session ? 'Authenticated session' : 'Verifying access'}</span></div><div className="st-sidebar-edition"><span>{control ? 'CONTROL' : lightV2 ? 'LIGHT V2' : 'STELLAR'}</span><span>SterlingHQ workspace</span></div></div>
  </>;
  const homeModule:NavItem=homeSection&&canOpenKiteNavigation(homeSection,useExperienceOptions.getState().options)
    && !['pr-report','release-tracker'].includes(homeSection)?homeSection:'dashboard';
  const navigateToHome=()=>{if(canKite)goModule(homeModule);else navigate('hub');};
  const breadcrumb:RouteCrumb[]=[{label:'Home',onSelect:navigateToHome}];
  if(utilityInfoPage){
    breadcrumb.push({label:utilityInfoPage==='about'?'About':'Help'});
  }else if(current==='kite'&&canKite){
    const label=activeModule==='pcr'?'PCR':moduleLabel(activeModule);
    if(activeModule!==homeModule||homeModule!=='dashboard'||detailTitle)
      breadcrumb.push({label,onSelect:detailTitle?()=>goModule(activeModule):undefined});
    if(detailTitle)breadcrumb.push({label:detailTitle});
  }else if(current==='github'&&githubAllowed){
    breadcrumb.push({label:'Releases',onSelect:releasesView!=='prs'?()=>{
      window.dispatchEvent(new CustomEvent('sterling-releases-view',{detail:'prs'}));
    }:undefined});
    if(releasesView!=='prs'){
      const tabName:Record<string,string>={tracker:'Tracker',control:'Release control',setup:'Connection'};
      breadcrumb.push({label:tabName[releasesView]||'Releases'});
    }
  }else if(current==='administration')breadcrumb.push({label:'Administration'});
  else if(current==='radio')breadcrumb.push({label:'Echo'});
  else if(current==='tv')breadcrumb.push({label:'Space'});
  if(breadcrumb.length===1)breadcrumb[0]={label:'Home'};
  const previewWorkspace=current==='tv'?'Space':current==='radio'?'Echo':'ARC';
  let previewItems:Navigation[]=canKite&&allowed?modules.filter(item=>!['pr-report','release-tracker'].includes(item.id)&&canOpenKiteNavigation(item.id,useExperienceOptions.getState().options)).map(item=>({id:item.id,label:item.label,icon:<Glyph name={item.icon} size={20}/>,active:current==='kite'&&activeModule===item.id&&preferences.view==='overview',onOpen:()=>goModule(item.id)})):[];
  const focusView=(view:'overview'|'signals'|'watchlist')=>{if(current!=='kite')navigate('kite');window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:view}));};
  if(canKite&&allowed)previewItems.splice(1,0,...(['signals','watchlist'] as const).map(view=>({id:view,label:view==='signals'?'Signals':'Watchlist',icon:<Glyph name={view} size={20}/>,active:preferences.view===view,onOpen:()=>focusView(view)})));
  // Studio follows the approved task order; Current's saved navigation order stays intact.
  const previewOrder=['dashboard','signals','watchlist','orders','positions','holdings','backtest','pcr','astro','more','data','connect'];
  previewItems.sort((a,b)=>{const rank=(id:string)=>{const index=previewOrder.indexOf(id);return index<0?previewOrder.length:index;};return rank(a.id)-rank(b.id);});
  const previewWorkspaces=[...granted].sort((a,b)=>['kite','tv','radio'].indexOf(a)-['kite','tv','radio'].indexOf(b));
  const mediaRoute=(value:string)=>{setMediaView(value);window.dispatchEvent(new CustomEvent(`sterling-${current}-command`,{detail:{action:'navigate',value}}));};
  if(allowed&&(current==='tv'||current==='radio'))previewItems=(current==='tv'?[['home','Discover','home'],['live','Live TV','tv'],['epg','Guide','list'],['library','Favorites','heart'],['history','Recently watched','clock']]:[['home','Listen now','home'],['search','Search','search'],['library','Library','layers'],['playing','Now playing','play'],['podcasts','Podcasts','radio'],['shortwave','Shortwave','radio']]).map(([id,label,icon])=>({id,label,icon:<Glyph name={icon} size={20}/>,active:mediaView===id,onOpen:()=>mediaRoute(id)}));
  const mobileCatalog:Partial<Record<MobileBarId,Navigation>>={
    dashboard:{id:'home',label:'Overview',icon:<Glyph name="home" size={20}/>,active:preferences.view==='overview'&&activeModule==='dashboard',onOpen:()=>goModule('dashboard')},
    signals:{id:'signals',label:'Signals',icon:<Glyph name="signals" size={20}/>,active:preferences.view==='signals',onOpen:()=>focusView('signals')},
    watchlist:{id:'watchlist',label:'Watchlist',icon:<Glyph name="watchlist" size={20}/>,active:preferences.view==='watchlist',onOpen:()=>focusView('watchlist')},
    terminal:{id:'terminal',label:'Terminal',icon:<Glyph name="terminal" size={20}/>,active:preferences.view==='terminal',onOpen:()=>focusView('terminal' as 'overview')},
    replay:{id:'replay',label:'Replay',icon:<Glyph name="replay" size={20}/>,active:preferences.view==='replay',onOpen:()=>focusView('replay' as 'overview')},
    orders:{id:'orders',label:'Orders',icon:<Glyph name="orders" size={20}/>,active:activeModule==='orders',onOpen:()=>goModule('orders')},
    positions:{id:'positions',label:'Positions',icon:<Glyph name="positions" size={20}/>,active:activeModule==='positions',onOpen:()=>goModule('positions')},
    holdings:{id:'holdings',label:'Holdings',icon:<Glyph name="holdings" size={20}/>,active:activeModule==='holdings',onOpen:()=>goModule('holdings')},
    pcr:{id:'pcr',label:'PCR',icon:<Glyph name="pcr" size={20}/>,active:activeModule==='pcr',onOpen:()=>goModule('pcr')},
    backtest:{id:'backtest',label:'Backtest',icon:<Glyph name="backtest" size={20}/>,active:activeModule==='backtest',onOpen:()=>goModule('backtest')},
    data:{id:'data',label:'Data',icon:<Glyph name="data" size={20}/>,active:activeModule==='data',onOpen:()=>goModule('data')},
    astro:{id:'astro',label:'Astro',icon:<Glyph name="astro" size={20}/>,active:activeModule==='astro',onOpen:()=>goModule('astro')},
    connect:{id:'connect',label:'Settings',icon:<Glyph name="settings" size={20}/>,active:activeModule==='connect',onOpen:()=>goModule('connect')},
    help:{id:'help',label:'Help',icon:<Glyph name="help" size={20}/>,active:activeModule==='help',onOpen:()=>goModule('help')},
  };
  let hasSavedMobileBar=false;
  try{
    const raw=JSON.parse(localStorage.getItem(EXPERIENCE_KEY)||'null');
    hasSavedMobileBar=Boolean(raw&&Array.isArray(raw.mobileBarHidden));
  }catch{}
  const dockIds:MobileBarId[]=hasSavedMobileBar
    ? expOptions.mobileBarOrder.filter(id=>id!=='more'&&!expOptions.mobileBarHidden.includes(id))
    : ['dashboard','signals','watchlist','orders'];
  const dockItems:Navigation[]=dockIds
    .filter(id=>id==='signals'||id==='watchlist'?canKite:(canOpenKiteNavigation(id,expOptions)&&isToolVisible(id)))
    .map(id=>mobileCatalog[id])
    .filter((item):item is Navigation=>Boolean(item));
  const statusDockItem:Navigation={
    id:'status',
    label:'Status',
    icon:<Glyph name="info" size={20}/>,
    active:studioStatusOpen,
    ariaExpanded:studioStatusOpen,
    badge:<StudioStatusBadge/>,
    onOpen:()=>setStudioStatusOpen(open=>!open),
  };
  const moreDockItem:Navigation={id:'more',label:'More',icon:<Glyph name="menu" size={20}/>,active:false,onOpen:()=>setStudioNavigation(true)};
  const previewMobile:Navigation[]=[...dockItems,statusDockItem,moreDockItem];
  const isArcDockShell=studio&&current==='kite'&&allowed;
  const settingsNavItem=previewItems.find(item=>item.id==='connect');
  const navFilterTerm=leftNavQuery.trim().toLowerCase();
  const filterNav=(items:readonly Navigation[])=>navFilterTerm?items.filter(item=>item.label.toLowerCase().includes(navFilterTerm)):items;
  const leftPrimaryItems=allowed?filterNav(previewItems.slice(0,6)):[];
  const leftSecondaryItems=!allowed?[]:current==='tv'||current==='radio'
    ?[{id:'sources',label:'Sources',icon:<Glyph name="layers" size={20}/>,active:false,onOpen:()=>window.dispatchEvent(new CustomEvent(`sterling-${current}-command`,{detail:{action:'sources'}}))},{id:'appearance',label:'Appearance',icon:<Glyph name="settings" size={20}/>,active:false,onOpen:()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}}))}]
    :filterNav(previewItems.slice(6).filter(item=>!isArcDockShell||item.id!=='connect'));
  const activeModuleTitle=moduleLabel(activeModule);
  const isPinned=Boolean(pinnedModulesMap[activeModule]);
  const arcLeftToggle=isArcDockShell&&(
    <span className="arc-left-toggle-wrap">
      <button type="button" className={`arc-dock-toggle-btn${leftDockOpen?' is-active':''}`} aria-label={leftDockOpen?'Hide left sidebar (Ctrl+B)':'Show left sidebar (Ctrl+B)'} aria-pressed={leftDockOpen} title={leftDockOpen?'Toggle Sidebar (Ctrl+B)':'Show Sidebar (Ctrl+B)'} onClick={toggleLeftDock}>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="9" y1="4" x2="9" y2="20"/></svg>
      </button>
    </span>
  );
  const arcRightHeaderTools=isArcDockShell&&(
    <div className="arc-header-dock-controls" role="group" aria-label="Auxiliary pane toggle">
      {rightDockOpen?(
        <button type="button" className="arc-dock-toggle-btn is-active" aria-label="Toggle Auxiliary Pane (Ctrl+Shift+B)" aria-pressed={true} title="Toggle Auxiliary Pane (Ctrl+Shift+B)" onClick={()=>setRightDockOpenPersist(false)}>
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="15" y1="4" x2="15" y2="20"/></svg>
        </button>
      ):(
        <button type="button" className="arc-dock-restore-chip" aria-label="Show Auxiliary Pane (Ctrl+Shift+B)" title="Toggle Auxiliary Pane (Ctrl+Shift+B)" onClick={()=>setRightDockOpenPersist(true)}>
          {recentSignals.length>0&&<span className="srd-tab-dot" data-tone={recentSignals[0].sideTone} aria-hidden="true"/>}
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="15" y1="4" x2="15" y2="20"/></svg>
          <span>Dock</span>
        </button>
      )}
    </div>
  );
  const handleResetAllLayout=useCallback(()=>{
    setLeftDockOpen(true);
    setLeftDockWidth(DEFAULT_LEFT_DOCK_WIDTH);
    setRightDockOpen(true);
    setRightDockWidth(DEFAULT_RIGHT_DOCK_WIDTH);
    setRightDockMaximized(false);
    setSplitOpen(false);
    try{
      localStorage.setItem('sterling.arc.leftDockOpen','1');
      localStorage.setItem('sterling.arc.leftDockWidth',String(DEFAULT_LEFT_DOCK_WIDTH));
      localStorage.setItem('sterling.arc.rightDockOpen','1');
      localStorage.setItem('sterling.arc.rightDockWidth',String(DEFAULT_RIGHT_DOCK_WIDTH));
      localStorage.setItem('sterling.arc.splitOpen','0');
    }catch{}
    window.dispatchEvent(new CustomEvent('sterling-reset-dock-layout'));
  },[]);
  const openOverviewTab=(tab:RightDockTabId)=>{
    handleAddRightTab(tab);
    setRightDockOpenPersist(true);
    setOverviewMenuOpen(false);
  };
  return <div data-studio-preview={studio?'v1':undefined} data-edition={studio?'studio':undefined} data-tone={studio?studioTone:undefined} data-left-dock={isArcDockShell?(leftDockOpen?'open':'hidden'):undefined} data-right-maximized={isArcDockShell&&rightDockOpen&&rightDockMaximized?'true':undefined} data-studio-font={studio&&appearance.settings.font!=='preset'?'custom':undefined} className={enabled||studio ? "stellar-app" : `workspace-shell ${current === 'kite' ? 'is-kite' : ''}`} data-testid={enabled ? "stellar-app-shell" : undefined} data-collapsed={preferences.collapsed && !overlayNavigation} data-light-v2={lightV2 || undefined} data-density={preferences.density} data-workspace={current} data-control={control||undefined}>
    {enabled && <a href={lightV2 ? '#sterling-lightv2-stage' : '#sterling-main'} className="st-skip-link">Skip to workspace</a>}

    {enabled && overlayNavigation && drawer && createPortal(<div className="st-modal-backdrop st-drawer-backdrop" onClick={event => {if (event.target === event.currentTarget) setDrawer(false);}}><aside ref={drawerRef} id={lightV2 ? 'sterling-lightv2-navigation' : 'sterling-mobile-navigation'} className="st-sidebar st-drawer" role="dialog" aria-modal="true" aria-label="SterlingHQ navigation" tabIndex={-1}>{sidebar}</aside></div>, document.body)}
    {studio && <PreviewHeader brand={<button type="button" className="brand" onClick={onChoose} aria-label="Choose workspace"><svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="10" fill="#171e1a"/><path d="M7 19L14 7H25L21 13H15L12 19ZM25 13L18 25H7L11 19H17L20 13Z" fill="#d7f877"/></svg><span>Sterling</span></button>} workspaces={previewWorkspaces.map(id=><button key={id} type="button" className={current===id?'sel':undefined} aria-current={current===id?'page':undefined} onClick={()=>navigate(id)}><Glyph name={WORKSPACE_GLYPHS[id]} size={17}/>{id==='kite'?'ARC':id==='tv'?'Space':'Echo'}</button>)} tools={<>{!isArcDockShell&&<button type="button" className="icon su-screen-catalog" aria-label="All screens" onClick={openStudioCommands}><Glyph name="layers" size={20}/><span className="wide">All screens</span></button>}{current==='tv'||current==='radio'?<div id="workspace-toolbar" className="su-media-toolbar"/>:(!isArcDockShell&&<button type="button" className="icon" aria-label="Search" onClick={openStudioCommands}><Glyph name="search" size={20}/></button>)}{session&&<AccountMenu mediaKind={current==='tv'||current==='radio'?current:undefined}/>}</>}/>}
    {!studio && (enabled ? <header className="st-app-header"><div className="st-command-header"><button className={lightV2 ? 'st-icon-button st-lightv2-trigger st-header-nav-trigger' : 'st-icon-button st-header-nav-trigger'} type="button" aria-label={overlayNavigation?(drawer?'Close navigation':'Open navigation'):(preferences.collapsed?'Expand navigation':'Collapse navigation')} aria-controls={overlayNavigation?(lightV2 ? 'sterling-lightv2-navigation' : 'sterling-mobile-navigation'):undefined} aria-expanded={overlayNavigation?drawer:!preferences.collapsed} onClick={() => overlayNavigation ? setDrawer(previous=>!previous) : preferences.update({collapsed:!preferences.collapsed})}><Glyph name="nav-breadcrumb" size={22}/></button><div className="st-workspace-identity"><button type="button" className="st-header-brand-text" aria-label="SterlingHQ choose workspace" onClick={()=>{setDrawer(false);onChoose();}}>SterlingHQ</button><span className="workspace-identity-separator" aria-hidden="true"/><button type="button" className="st-workspace-name" aria-label={`Current workspace: ${workspaceIdentity}. Choose workspace`} onClick={()=>{setDrawer(false);onChoose();}}><strong data-testid="workspace-active-name">{workspaceIdentity}</strong></button></div><div className="st-breadcrumb">
        {!(current==='kite'&&activeModule==='pcr')&&<RouteBreadcrumbs items={breadcrumb}/>}
</div><div className="st-header-actions"><time className="st-header-time" dateTime={new Date(now).toISOString()}>{new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(now)} <small>IST</small></time><button type="button" className="st-header-search" aria-label="Open command palette" onClick={() => setPalette(true)}><Glyph name="search" size={16}/><span>Search anything</span><kbd>Ctrl / ⌘ K</kbd></button>{!lightV2 && <button className="st-icon-button st-mode-toggle" type="button" aria-label={`Switch to ${control ? 'SterlingHQ Control' : 'Stellar'} ${dark ? 'Light' : 'Dark'}`} onClick={() => {appearance.update({preset:control ? (dark ? 'sterling-control' : 'sterling-control-dark') : (dark ? 'stellar' : 'stellar-dark'),base:dark ? 'light' : 'dark'}); setTheme(dark ? 'light' : 'dark');}}><Glyph name={dark ? 'sun' : 'moon'} size={18}/></button>}{session && <AccountMenu showEurope={current === 'kite' && canKite && allowed} mediaKind={current === 'radio' || current === 'tv' ? current : undefined}/>}</div></div>
      <div className="st-system-pulse" id="stellar-pulse-slot" role="region" tabIndex={0} aria-label="System and data status">{(current !== 'kite' || !allowed) && <><span><i className="st-status-dot" data-tone={session ? 'positive' : 'warning'}/>{session ? 'Session verified' : 'Access unverified'}</span><span>{granted.length} workspaces available</span><span className="st-pulse-tail">{verifiedAt ? `Policy checked ${Math.max(0, Math.floor((now - verifiedAt) / 1000))}s ago` : 'Awaiting policy response'}</span></>}</div>
      <div id="workspace-toolbar" className="st-media-toolbar"/>
    </header> : legacyHeader)}
    <div className={`studio-layout-owner${studio?' layout':''}`}>
    {studio ? <PreviewNavigation workspace={previewWorkspace} primary={leftPrimaryItems} secondary={leftSecondaryItems} width={isArcDockShell&&leftDockOpen?leftDockWidth:undefined} header={isArcDockShell?<><div className="arc-left-search-field arc-left-search-field--inline"><Glyph name="search" size={14}/><input type="search" value={leftNavQuery} placeholder="Search" aria-label="Search navigation and commands" onChange={e=>setLeftNavQuery(e.target.value)} onKeyDown={e=>{if(e.key==='Escape'){setLeftNavQuery('');}else if(e.key==='Enter'){openStudioCommands();}}}/></div>{arcLeftToggle}</>:undefined} footer={isArcDockShell&&settingsNavItem?<div className="arc-left-footer-row"><button type="button" className={settingsNavItem.active?'black':undefined} title={settingsNavItem.label} aria-current={settingsNavItem.active?'page':undefined} onClick={settingsNavItem.onOpen}>{settingsNavItem.icon}<span>{settingsNavItem.label}</span></button><div className="arc-left-footer-tools"><button type="button" className={`arc-footer-icon-btn${layoutLocked?' is-active':''}`} aria-label={layoutLocked?'Unlock panel widths':'Lock panel widths'} aria-pressed={layoutLocked} title={layoutLocked?'Layout locked — click to unlock widths':'Lock current panel widths'} onClick={toggleLayoutLock}>{layoutLocked?<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>:<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.75-1.4"/></svg>}</button><button type="button" className="arc-footer-icon-btn" aria-label="Reset panel widths" title="Reset panel widths to default" onClick={handleResetAllLayout}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg></button></div></div>:undefined}/> : enabled && !overlayNavigation && <aside className="st-sidebar" aria-label="SterlingHQ navigation">{sidebar}</aside>}
    {isArcDockShell && leftDockOpen && (
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize left navigation dock"
        aria-valuemin={MIN_LEFT_DOCK_WIDTH}
        aria-valuenow={leftDockWidth}
        title={layoutLocked ? 'Layout locked — unlock next to Settings' : 'Drag to resize · Double-click to reset'}
        className={`arc-dock-splitter${draggingLeftDock ? ' is-dragging' : ''}${layoutLocked ? ' is-locked' : ''}`}
        onPointerDown={onLeftSplitterPointerDown}
        onDoubleClick={()=>{if(!layoutLocked)handleResetLeftWidth();}}
      />
    )}
    <div data-studio-preserve ref={stageRef} key="workspace-content" id={lightV2 ? 'sterling-lightv2-stage' : undefined} tabIndex={lightV2 ? -1 : undefined} className={enabled||studio ? "st-stage" : "workspace-content-owner"}>
      {isArcDockShell && (
        <div className="arc-mid-topbar" role="toolbar" aria-label="Workspace pane toolbar">
          <div className="arc-mid-breadcrumb">
            {!leftDockOpen && (
              <button
                type="button"
                className="arc-mid-icon-btn"
                aria-label="Show left sidebar (Ctrl+B)"
                title="Show Sidebar (Ctrl+B)"
                onClick={toggleLeftDock}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="9" y1="4" x2="9" y2="20"/></svg>
              </button>
            )}
            <span>ARC</span>
            <span aria-hidden="true">/</span>
            <strong className="arc-mid-crumb-title">
              {isPinned && (
                <svg className="arc-pin-glyph" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-label="Pinned">
                  <path d="M12 17v5" />
                  <path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z" />
                </svg>
              )}
              {activeModuleTitle}
            </strong>
          </div>
          <div className="arc-mid-actions" ref={midActionsRef}>
            <button
              type="button"
              className="arc-mid-icon-btn"
              aria-label="Reset layout to default widths"
              title="Reset layout"
              onClick={handleResetAllLayout}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
                <path d="M3 3v5h5" />
              </svg>
            </button>
            <button
              type="button"
              className={`arc-mid-icon-btn${splitOpen ? ' is-active' : ''}`}
              aria-label={splitOpen ? 'Close split view (Ctrl+\\)' : 'Split view right (Ctrl+\\)'}
              aria-pressed={splitOpen}
              title={splitOpen ? 'Close Split (Ctrl+\\)' : 'Split Right (Ctrl+\\)'}
              onClick={toggleSplit}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="12" y1="4" x2="12" y2="20"/></svg>
            </button>
            <div className="arc-popover-wrap">
              <button
                type="button"
                className={`arc-mid-icon-btn${midMenuOpen ? ' is-active' : ''}`}
                aria-label="Pane options"
                aria-expanded={midMenuOpen}
                title="Pin, Split & actions"
                onClick={() => { setOverviewMenuOpen(false); setMidMenuOpen(v => !v); }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="5" r="1.5" fill="currentColor"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><circle cx="12" cy="19" r="1.5" fill="currentColor"/></svg>
              </button>
              {midMenuOpen && (
                <div className="arc-popover" role="menu" aria-label="Pane options">
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => { togglePinActiveModule(); setMidMenuOpen(false); }}>
                    <span>{isPinned ? 'Unpin view' : 'Pin view'}</span>
                  </button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => { toggleSplit(); setMidMenuOpen(false); }}>
                    <span>{splitOpen ? 'Close Split' : 'Split Right'}</span>
                    <kbd>Ctrl+\</kbd>
                  </button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => {
                    try { navigator.clipboard?.writeText(window.location.href); } catch {}
                    setLinkCopied(true);
                    window.setTimeout(() => { setLinkCopied(false); setMidMenuOpen(false); }, 650);
                  }}>
                    <span>{linkCopied ? 'Copied ✓' : 'Copy link'}</span>
                  </button>
                  <div className="arc-popover-sep" />
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => { goModule('connect'); setMidMenuOpen(false); }}>
                    <span>Settings</span>
                  </button>
                </div>
              )}
            </div>
            <div className="arc-popover-wrap">
              <button
                type="button"
                className={`arc-mid-icon-btn${overviewMenuOpen ? ' is-active' : ''}`}
                aria-label="Toggle Overview Panel"
                aria-expanded={overviewMenuOpen}
                title="Toggle Overview Panel"
                onClick={() => { setMidMenuOpen(false); setOverviewMenuOpen(v => !v); }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="7" y1="9" x2="17" y2="9"/><line x1="7" y1="13" x2="17" y2="13"/><line x1="7" y1="17" x2="13" y2="17"/></svg>
              </button>
              {overviewMenuOpen && (
                <div className="arc-popover" role="menu" aria-label="Overview panel">
                  <div className="arc-popover-heading">Overview</div>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('inspector')}><span>Signal Inspector</span></button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('orders')}><span>Orders Book</span></button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('positions')}><span>Positions</span></button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('holdings')}><span>Holdings</span></button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('watchlist')}><span>Watchlist</span></button>
                  <button type="button" role="menuitem" className="arc-popover-item" onClick={() => openOverviewTab('overview')}><span>Workspace Overview</span></button>
                  <div className="arc-popover-sep" />
                  <div className="arc-popover-heading">
                    <span>Recent Signals</span>
                    <span className="srd-count-badge">{recentSignals.length}</span>
                  </div>
                  {recentSignals.slice(0, 5).map(sig => (
                    <button key={`${sig.source}-${sig.id}`} type="button" role="menuitem" className="arc-popover-item" onClick={() => {
                      window.dispatchEvent(new CustomEvent(INSPECT_SIGNAL_EVENT, { detail: sig }));
                      openOverviewTab('inspector');
                    }}>
                      <span>{sig.title}</span>
                      <kbd>{sig.sideLabel}</kbd>
                    </button>
                  ))}
                  {recentSignals.length === 0 && (
                    <div className="srd-inner-empty">Click a signal row to list here</div>
                  )}
                </div>
              )}
            </div>
            {!rightDockOpen && (
              <button
                type="button"
                className="arc-mid-icon-btn"
                aria-label="Show Auxiliary Pane (Ctrl+Shift+B)"
                title="Show Auxiliary Pane (Ctrl+Shift+B)"
                onClick={() => setRightDockOpenPersist(true)}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="15" y1="4" x2="15" y2="20"/></svg>
              </button>
            )}
          </div>
        </div>
      )}
      {isArcDockShell && splitOpen ? (
        <div className="arc-mid-body">
          <div className="arc-mid-primary">{children}</div>
          <section className="arc-mid-split-pane" aria-label="Split workspace panel">
            <div className="arc-mid-split-head">
              <div className="arc-mid-split-tabs" role="tablist">
                {(['orders', 'positions', 'holdings', 'watchlist'] as SplitViewId[]).map(sv => (
                  <button key={sv} type="button" role="tab" aria-selected={splitView === sv} className={`arc-split-tab${splitView === sv ? ' is-active' : ''}`} onClick={() => setSplitView(sv)}>
                    {sv[0].toUpperCase() + sv.slice(1)}
                  </button>
                ))}
              </div>
              <button type="button" className="arc-mid-icon-btn" aria-label="Close split view" title="Close Split" onClick={toggleSplit}>×</button>
            </div>
            <div className="arc-mid-split-body">
              {splitView === 'orders' && <OrdersMiniTab onNavigate={() => goModule('orders')} />}
              {splitView === 'positions' && <PositionsMiniTab onNavigate={() => goModule('positions')} />}
              {splitView === 'holdings' && <HoldingsMiniTab onNavigate={() => goModule('holdings')} />}
              {splitView === 'watchlist' && <WatchlistMiniTab onNavigate={() => focusView('watchlist')} />}
            </div>
          </section>
        </div>
      ) : (
        <>{children}{session && !utilityInfo && (current==='home' || current==='hub') && <SterlingFooter granted={granted} administrator={session.administrator} githubAllowed={githubAllowed} onNavigate={onNavigate} onChoose={onChoose}/>}</>
      )}
    </div>
    {isArcDockShell && rightDockOpen && !rightDockMaximized && (
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize right dock"
        aria-valuemin={MIN_RIGHT_DOCK_WIDTH}
        aria-valuenow={rightDockWidth}
        title={layoutLocked ? 'Layout locked — unlock next to Settings' : 'Drag to resize · Double-click to reset'}
        className={`arc-dock-splitter${draggingDock ? ' is-dragging' : ''}${layoutLocked ? ' is-locked' : ''}`}
        onPointerDown={onSplitterPointerDown}
        onDoubleClick={()=>{if(!layoutLocked)handleResetRightWidth();}}
      />
    )}
    {isArcDockShell && (
      <StudioRightDock
        open={rightDockOpen}
        maximized={rightDockMaximized}
        width={rightDockWidth}
        tabs={rightDockTabs}
        activeTab={rightDockActiveTab}
        prefs={rightDockPrefs}
        recentSignals={recentSignals}
        onSelectRecentSignal={() => {}}
        onRemoveRecentSignal={(sig) => setRecentSignals(prev => prev.filter(x => !(x.source === sig.source && x.id === sig.id)))}
        onSelectTab={handleSelectRightTab}
        onAddTab={handleAddRightTab}
        onCloseTab={handleCloseRightTab}
        onMinimize={()=>setRightDockOpenPersist(false)}
        onToggleMaximize={toggleRightMaximize}
        onResetWidth={handleResetRightWidth}
        onUpdatePrefs={handleUpdateRightPrefs}
        onNavigateModule={(mod)=>mod==='signals'||mod==='watchlist'?focusView(mod):goModule(mod as NavItem)}
        onToggleLeftDock={toggleLeftDock}
        onToggleSplit={toggleSplit}
        leftDockOpen={leftDockOpen}
        splitOpen={splitOpen}
      />
    )}
    </div>
    {studio&&allowed&&(current==='kite'||current==='tv'||current==='radio')&&<PreviewDock items={current==='kite'?previewMobile:[...previewItems.slice(0,4),{id:'more',label:'More',icon:<Glyph name="menu" size={20}/>,active:false,onOpen:()=>setPalette(true)}]} statusOpen={current==='kite'&&studioStatusOpen} statusTray={current==='kite'?<StudioStatus open={studioStatusOpen} onOpenChange={setStudioStatusOpen}/>:undefined} pnlSlot={current==='kite'&&expOptions.mobilePnlVisible&&queryClient?<KiteFooterPnl compact onOpenPositions={()=>goModule('positions')}/>:undefined}/>}
    {/* One persistent footer for standalone protected pages and Stellar KITE.
        Classic/LightV2 KITE keeps its native dock; denied pages get no nav. */}
    {!studio&&session&&allowed&&((current==='github'&&githubAllowed)||
      current==='administration'||(current==='home'&&utilityInfo)||(current==='kite'&&enabled&&!lightV2))&&
      <MobileWorkspaceNavigation current={current} canKite={canKite}
        granted={granted} githubAllowed={githubAllowed}
        activeModule={activeModule} onNavigate={navigate}/>}
    {studio&&current==='kite'&&<StudioNavigationDialog open={studioNavigation&&allowed} onClose={()=>setStudioNavigation(false)} items={previewItems}/>}
    {enabled && <StellarCommandPalette open={palette} onClose={() => setPalette(false)} commands={activeCommands} workspace={current==='kite'?'ARC':current==='tv'?'Space':current==='radio'?'Echo':'SterlingHQ'}/>}
  </div>;
}
