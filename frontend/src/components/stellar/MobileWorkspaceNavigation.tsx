import {useEffect} from 'react';
import {useExperienceOptions, canOpenKiteNavigation, type MobileBarId} from '../../store/useExperienceOptions';
import {useKiteSettings} from '../../store/useKiteSettings';
import {NavigationIcon} from '../kite/NavigationIcon';
import {Glyph} from '../../art/glyphs/Glyph';
import {InterfaceModeButton} from '../InterfaceModeButton';
import {WORKSPACE_GLYPHS, WORKSPACE_NAMES, type Workspace} from '../WorkspaceChooser';
import {useStellarPreferences} from './stellarPreferences';
import type {StellarDestination} from './StellarAppShell';

const PANES = new Set(['dashboard', 'signals', 'watchlist', 'terminal', 'replay']);
const SCREENS: Record<string,string> = {
  dashboard:'Home', signals:'Signals', watchlist:'Watchlist', terminal:'Terminal',
  replay:'Replay', orders:'Orders', positions:'Positions', holdings:'Holdings',
  pcr:'PCR', 'options-intelligence':'Options', backtest:'Backtest', data:'Data',
  more:'Markets', astro:'Astrology', connect:'Settings', help:'Help',
};
export const PENDING_FOOTER_TARGET = 'sterling.mobile.footer.pending';
export const FOOTER_TARGET_EVENT = 'sterling-mobile-footer-target';

type Props = {
  current:string;
  canKite:boolean;
  granted:readonly Workspace[];
  githubAllowed:boolean;
  activeModule:string;
  onNavigate:(next:StellarDestination)=>boolean|void;
};

/** An account-aware mobile footer for standalone documents and Stellar KITE.
 * Classic/LightV2 KITE already mounts its native configurable dock, so the
 * router deliberately never renders this second footer there. */
export function MobileWorkspaceNavigation({
  current, canKite, granted, githubAllowed, activeModule, onNavigate,
}:Props) {
  const options = useExperienceOptions(s=>s.options);
  const preferredHome=useKiteSettings(s=>s.defaultSection);
  const homeModule=preferredHome&&canOpenKiteNavigation(preferredHome,options)
    && !['pr-report','release-tracker'].includes(preferredHome)?preferredHome:'dashboard';
  const workbenchView=useStellarPreferences(s=>s.view);
  const selected = options.mobileBarOrder.filter(id=>
    !options.mobileBarHidden.includes(id));
  const targets:MobileBarId[]=selected.length?selected:['dashboard'];
  useEffect(()=>{
    // Keep pending deep links scoped to the KITE workspace, not to another
    // signed-in account's first visit or to a failed/cancelled navigation.
    if(current==='kite')return;
    if(!canKite){try{sessionStorage.removeItem(PENDING_FOOTER_TARGET);}catch{}}
  },[current,canKite]);

  const openKite=(id:MobileBarId)=>{
    if(!canKite)return;
    if(current==='kite'){
      window.dispatchEvent(new CustomEvent(FOOTER_TARGET_EVENT,{detail:id}));
      return;
    }
    // The authenticated router owns the grant and navigation decision. The
    // target is applied by KITE only after that router mounts its own page.
    try{sessionStorage.setItem(PENDING_FOOTER_TARGET,id);}catch{}
    if(onNavigate('kite')===false){
      try{sessionStorage.removeItem(PENDING_FOOTER_TARGET);}catch{}
    }
  };
  const activeKite=(id:MobileBarId)=>current==='kite' && (
    PANES.has(id)
      ? (id==='dashboard'?activeModule===homeModule&&workbenchView==='overview':workbenchView===id)
      : activeModule===id && workbenchView==='overview'
  );
  return <nav className="st-releases-mobile-nav st-utility-mobile-nav"
    aria-label="Mobile workspace navigation">
    <div className="st-utility-mobile-nav-scroll">
    <button type="button" onClick={()=>onNavigate('hub')}
      aria-label="Go to workspace overview"
      aria-current={current==='home'?'page':undefined}>
      <Glyph name="home" size={19}/><span>Overview</span>
    </button>
    {canKite && targets.map(id=><button key={id} type="button"
      onClick={()=>openKite(id)}
      aria-label={id==='dashboard'?`Open ${WORKSPACE_NAMES.kite} Home`:`Open ${SCREENS[id]||id}`}
      aria-current={activeKite(id)?'page':undefined}>
      <NavigationIcon id={id} size={19}/><span>{SCREENS[id]||id}</span>
    </button>)}
    {canKite && <InterfaceModeButton className="st-utility-mobile-nav-mode"/>}
    {!canKite && granted.map(workspace=><button key={workspace} type="button"
      onClick={()=>onNavigate(workspace)}
      aria-label={`Go to ${WORKSPACE_NAMES[workspace]}`}>
      <Glyph name={WORKSPACE_GLYPHS[workspace]} size={19}/>
      <span>{WORKSPACE_NAMES[workspace]}</span>
    </button>)}
    {canKite && granted.filter(workspace=>workspace!=='kite').map(workspace=>
      <button key={workspace} type="button" onClick={()=>onNavigate(workspace)}
        aria-label={`Go to ${WORKSPACE_NAMES[workspace]}`}>
        <Glyph name={WORKSPACE_GLYPHS[workspace]} size={19}/>
        <span>{workspace==='radio'?'Echo':'Space'}</span>
      </button>)}
    </div>
    {githubAllowed && <button type="button" className="st-utility-mobile-nav-current" onClick={()=>{
      if(current!=='github')onNavigate('github');
    }} aria-current={current==='github'?'page':undefined}
      aria-label={current==='github'?'Releases, current page':'Go to Releases'}>
      <Glyph name="connect" size={19}/><span>Releases</span>
    </button>}
  </nav>;
}
