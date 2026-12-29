import {EditionOwner,EditionNotices} from '../studio/StudioBoundary';
import {BRAND_NAME,BRAND_WORDMARK} from '../config/brand';
import {WorkbenchPreferenceOwner} from '../components/stellar/WorkbenchPreferenceOwner';
import {ControlHome} from '../control/ControlHome';
import {isControlPreset} from '../styles/controlTheme';
import {useConfigurationCapabilities,configurationAllowed} from '../hooks/useConfigurationCapabilities';
import {useLayoutEffect,useRef} from 'react';
import { syncBrowserChrome } from '../utils/browserChrome';
import {useAppearance, applyAppearance} from '../appearance/store';
import {useTheme} from '../store/useStore';
import '../styles/copilotPolish.css';
import {MediaDeck} from './MediaDeck';
import {SterlingInformationPage,type InformationPage} from './SterlingInformationPage';
import {StartupPending,StartupOrLoader} from '../components/StartupCurtain';
import {Icons8Loader} from '../components/icons8/Icons8Loader';
import {useMediaBackBoundary} from '../hooks/useRadioBackBoundary';
import {useMobileBackLayer} from '../hooks/useMobileBackLayer';
import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../utils/api';
import { isMeridianPreset } from '../styles/meridianTheme';
import { PreferenceGate } from '../components/auth/PreferenceGate';
import { AccountMenu } from '../components/AccountMenu';
import { ProfileMenu } from '../components/kite/ProfileMenu';
import {accountSectionFromLocation} from '../components/stellar/StellarAccountHeading';
import {isFreshLoginWorkspaceChooser,consumeFreshLoginWorkspaceChooser} from '../utils/authNavigation';
import { hasUnsavedDraft } from '../components/kite/config/unsavedDraftGuard';
import { SterlingLogo } from '../components/SterlingLogo';
import {ClassicMobileNavigation,type WorkspaceDrawerDestination} from '../components/kite/ClassicMobileNavigation';
import { WorkspaceChooser, WorkspaceDialog, WORKSPACE_NAMES, WORKSPACE_GLYPHS, type Workspace } from '../components/WorkspaceChooser';
import {StellarAppShell} from '../components/stellar/StellarAppShell';
import {canOpenKiteNavigation,useExperienceOptions} from '../store/useExperienceOptions';
import {useKiteSettings} from '../store/useKiteSettings';
import {RouteBreadcrumbs} from '../components/navigation/RouteBreadcrumbs';
import {StellarHub} from '../components/stellar/StellarHub';
import { WorkspaceAccessRequest } from '../components/WorkspaceAccessRequest';
import '../styles/workspace.css';
import '../styles/copilotSystem.css';
// Mobile corrections must load AFTER workspace and theme overrides.
import '../styles/mobileSurfaceFixes.css';
const KiteRuntime = lazy(() => import('./KiteRuntime'));
const Administration = lazy(() => import('./Administration'));
const GitHubWorkspace = lazy(() => import('./GitHubWorkspace'));
export type Feature = Workspace;
type Destination = Feature | 'home' | 'hub' | 'administration' | 'github';
export type SessionPolicy = { tenant_id?: string; user_id: string; username: string; role: string; administrator: boolean; account_type?: string; features: Record<Feature, boolean>; visibility?: Record<Feature, boolean>; policy_revision: number };
const FEATURES: Feature[] = ['kite', 'radio', 'tv'];
function readDestination(): Destination { const path = window.location.pathname; return path === '/github' ? 'github' : path === '/administration' ? 'administration' : path === '/hub' ? 'hub' : path === '/kite' ? 'kite' : path === '/tv' ? 'tv' : path === '/radio' ? 'radio' : 'home'; }
function readInformation():InformationPage|null {const view=new URLSearchParams(window.location.search).get('info');return window.location.pathname==='/hub'&&(view==='help'||view==='about')?view:null;}
export function WorkspaceRouter() {
  const [destination, setDestination] = useState<Destination>(readDestination), [chooserOpen, setChooserOpen] = useState(false);
  const [information,setInformation]=useState<InformationPage|null>(readInformation);
  const currentUrl=useRef(window.location.href);
  const [radioNavDepth,setRadioNavDepth]=useState(0);
  const [tvNavDepth,setTvNavDepth]=useState(0);
  useEffect(()=>{
    const radio=(event:Event)=>{
      const depth=(event as CustomEvent<number>).detail;
      if(Number.isInteger(depth)&&depth>=0&&depth<=50)setRadioNavDepth(depth);
    };
    const tv=(event:Event)=>{
      const depth=(event as CustomEvent<number>).detail;
      if(Number.isInteger(depth)&&depth>=0&&depth<=50)setTvNavDepth(depth);
    };
    window.addEventListener('sterling-radio-nav',radio);
    window.addEventListener('sterling-tv-nav',tv);
    return()=>{
      window.removeEventListener('sterling-radio-nav',radio);
      window.removeEventListener('sterling-tv-nav',tv);
    };
  },[]);
  useEffect(()=>{
    if(destination!=='radio')setRadioNavDepth(0);
    if(destination!=='tv')setTvNavDepth(0);
  },[destination]);
  const mediaBack=()=>window.dispatchEvent(new CustomEvent(
    `sterling-${destination}-command`,{detail:{action:'back'}}));
  // Root media boundary is registered before both nested Back layers.
  useMediaBackBoundary(destination==='radio'||destination==='tv'?destination:null,mediaBack);
  useMobileBackLayer(destination==='radio'&&radioNavDepth>0,mediaBack,`echo-nav-${radioNavDepth}`);
  useMobileBackLayer(destination==='tv'&&tvNavDepth>0,mediaBack,`tv-nav-${tvNavDepth}`);
  // A rejected background refetch may retain the old successful data; the
  // authorization decision must use the latest authoritative error as well.
  // Keep network errors separate so an interrupted poll does not force logout.
  const policy = useQuery({
    queryKey: ['sterling-session-policy'],
    queryFn: ({signal}) => api.get<SessionPolicy>('/api/v1/auth/me',{signal}),
    staleTime: 30_000,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: false,
    retry: (count,error) => ![401,403].includes((error as Error & {status?:number}).status||0)&&count<2,
    retryDelay: count=>Math.min(500*2**count,2000),
  });
  const capabilities=useConfigurationCapabilities();
  const accessInterrupted=(policy.error as Error & {code?:string}|null)?.code==='READ_TIMEOUT'||policy.error?.name==='AbortError';
  const denied=[401,403].includes((policy.error as Error & {status?:number}|null)?.status||0);
  const session = policy.data && !denied && (!policy.isError || Date.now()-policy.dataUpdatedAt<60_000) ? policy.data : undefined;
  const githubAllowed=!!session&&!capabilities.isError&&capabilities.data?.user_id===session.user_id&&
    (configurationAllowed(capabilities.data,'integrations')||configurationAllowed(capabilities.data,'releases'));
  const appearance = useAppearance(s => s.settings);
  const theme = useTheme();
  // Administrators keep landing in management on '/'; the redesigned hub stays
  // reachable explicitly. Feature grants never determine management authority.
  const current = destination === 'hub' ? 'home' :
    destination === 'home' && session?.administrator ? 'administration' : destination;
  useLayoutEffect(() => {
    // A requested route is not a permission. Do not apply/persist a KITE
    // workspace skin until this session's grant and visibility are verified.
    const visible=FEATURES.includes(current as Feature)
      ? !!session?.features[current as Feature]&&session?.visibility?.[current as Feature]!==false
      : true;
    applyAppearance(appearance,theme,visible?current:'home');
    if (FEATURES.includes(current as Feature)&&visible) {
      try { localStorage.setItem('sterling_current_workspace',current); } catch {}
    }
    const kiteVisible=current==='kite'&&session?.features.kite&&session.visibility?.kite!==false;
    const title = kiteVisible ? WORKSPACE_NAMES.kite : current === 'kite' ? '' : current === 'tv' ? 'Space TV' : current === 'radio' ? 'Echo Radio' : current === 'administration' ? 'Administration' : current === 'github' ? 'Releases' : '';
    document.title = appearance.interfaceGuidelines && title ? `${title} | ${BRAND_NAME}` : BRAND_NAME;
    if (!appearance.interfaceGuidelines) return;
    const frame = window.requestAnimationFrame(syncBrowserChrome);
    return () => window.cancelAnimationFrame(frame);
  }, [appearance, theme, current, session?.features.kite, session?.features.radio, session?.features.tv,
    session?.visibility?.kite, session?.visibility?.radio, session?.visibility?.tv]);
  const navigate = useCallback((next: Destination, extras?:{view?:string;pr?:string}) => {
    if (!['home', 'hub', 'administration', 'github', ...FEATURES].includes(next)) return false;
    if (next !== destination && hasUnsavedDraft() && !window.confirm('You have unsaved settings changes. Switch workspace and discard them?')) return false;
    window.dispatchEvent(new Event('sterling-home'));
    const url = new URL(window.location.href);
    const prior = new URL(url.href);
    url.pathname = next === 'home' ? '/' : '/' + next;
    if(next !== 'kite'){
      url.searchParams.delete('page');url.searchParams.delete('tab');
    }
    if(next==='github'){
      url.searchParams.delete('view');url.searchParams.delete('pr');
      if(extras?.view==='tracker'||extras?.view==='control'||extras?.view==='setup')
        url.searchParams.set('view',extras.view);
      if(extras?.pr&&/^[1-9][0-9]{0,8}$/.test(extras.pr))
        url.searchParams.set('pr',extras.pr);
    }else{
      // A utility view is not a persistent route flag on other workspaces.
      url.searchParams.delete('view');
      url.searchParams.delete('pr');
    }
    url.searchParams.delete('info');
    const previousKite=destination==='kite' && prior.pathname==='/kite';
    if(previousKite && ['pr-report','release-tracker'].includes(prior.searchParams.get('page')||''))
      prior.searchParams.set('page','dashboard');
    const priorPath=previousKite ? prior.pathname+prior.search : null;
    const returnPath=next==='github'
      ? (priorPath || (typeof window.history.state?.sterlingReleasesReturnTo==='string'
          ? window.history.state.sterlingReleasesReturnTo : null))
      : null;
    consumeFreshLoginWorkspaceChooser();
    window.history.pushState(next==='github'
      ? {sterlingReleasesEntry:true,sterlingReleasesReturnTo:returnPath}
      : {}, '', url);
    currentUrl.current=url.href;
    setDestination(next);
    setInformation(null);
    setChooserOpen(false);
    window.scrollTo(0, 0);
    return true;
  }, [destination]);
  const openInformation=useCallback((page:InformationPage)=>{
    if(hasUnsavedDraft()&&!window.confirm('You have unsaved settings changes. Open information and discard them?'))return false;
    window.dispatchEvent(new Event('sterling-home'));
    const url=new URL(window.location.href);
    url.pathname='/hub';
    url.search='';
    url.searchParams.set('info',page);
    consumeFreshLoginWorkspaceChooser();
    window.history.pushState({sterlingInfoReturn:current==='home'?'hub':current},'',url);
    currentUrl.current=url.href;
    setDestination('hub');
    setInformation(page);
    setChooserOpen(false);
    window.scrollTo(0,0);
    return true;
  },[current]);
  useEffect(() => {
    const pop = () => {
      const next=readDestination();
      if(next!==destination&&hasUnsavedDraft()&&!window.confirm('You have unsaved settings changes. Switch workspace and discard them?')){
        window.history.pushState({},'',currentUrl.current);return;
      }
      currentUrl.current=window.location.href;setDestination(next);setInformation(readInformation());
    };
    const open = () => { window.dispatchEvent(new Event('sterling-home')); setChooserOpen(true); };
    const change = (event: Event) => {
      const detail=(event as CustomEvent).detail;
      const next=typeof detail==='string'?detail:detail?.destination;
      if(next==='home'){open();return;}
      if(typeof next!=='string')return;
      const extra=detail && typeof detail==='object'
        ? {view:detail.view,pr:detail.pr}:undefined;
      navigate(next as Destination,extra);
    };
    const info=(event:Event)=>{
      const page=(event as CustomEvent).detail;
      if(page==='help'||page==='about')openInformation(page);
    };
    window.addEventListener('popstate', pop); window.addEventListener('sterling-navigate', change); window.addEventListener('sterling-select-workspace', open); window.addEventListener('sterling-open-information',info);
    return () => { window.removeEventListener('popstate', pop); window.removeEventListener('sterling-navigate', change); window.removeEventListener('sterling-select-workspace', open); window.removeEventListener('sterling-open-information',info); };
  }, [navigate,openInformation]);

  // Back from Releases is an in-app return, never an unbounded browser
  // history traversal. An external entry or chooser predecessor must not
  // leave the authenticated application or strand the user on the chooser.
  const backFromReleases = useCallback(() => {
    const kiteGranted=!!session?.features.kite && session.visibility?.kite!==false;
    const saved=window.history.state?.sterlingReleasesReturnTo;
    if(kiteGranted && typeof saved==='string' && (saved==='/kite'||saved.startsWith('/kite?'))){
      const restore=new URL(saved,window.location.origin);
      const page=restore.searchParams.get('page');
      if(page && canOpenKiteNavigation(page,useExperienceOptions.getState().options) && !['pr-report','release-tracker'].includes(page)){
        try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify(page));}catch{}
      }
      navigate('kite');
    }else if(kiteGranted){
      try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify('dashboard'));}catch{}
      navigate('kite');
    }else{
      const other=FEATURES.find(feature=>
        session?.features[feature] && session.visibility?.[feature]!==false);
      navigate(other||'hub');
    }
  },[navigate,session]);

  const backFromInformation=useCallback(()=>{
    const prior=window.history.state?.sterlingInfoReturn;
    const granted=(feature:Feature)=>!!session?.features[feature]&&session.visibility?.[feature]!==false;
    if(prior==='kite'&&granted('kite'))navigate('kite');
    else if(prior==='radio'&&granted('radio'))navigate('radio');
    else if(prior==='tv'&&granted('tv'))navigate('tv');
    else if(prior==='github'&&githubAllowed)navigate('github');
    else if(prior==='administration'&&session?.administrator)navigate('administration');
    else navigate('hub');
  },[navigate,session,githubAllowed]);

  // Cycle only explicitly granted workspaces; never bypass a per-user grant.
  const cycleWorkspace = useCallback(() => {
    const enabled = FEATURES.filter(feature => session?.features[feature] && session?.visibility?.[feature] !== false);
    if (!enabled.length) { setChooserOpen(true); return; }
    const index = enabled.indexOf(current as Feature);
    navigate(enabled[(index + 1) % enabled.length]);
  }, [current, navigate, session]);

  useEffect(()=>{window.addEventListener('sterling-cycle-workspace',cycleWorkspace);return()=>window.removeEventListener('sterling-cycle-workspace',cycleWorkspace);},[cycleWorkspace]);

  const stellarLayout = appearance.interfaceMode === 'new';
  const navigationShell = stellarLayout;
  const goConfiguredHome=useCallback(()=>{
    const kiteGranted=!!session?.features.kite&&session.visibility?.kite!==false;
    if(!kiteGranted){navigate('hub');return;}
    const preferred=useKiteSettings.getState().defaultSection;
    const home=preferred&&canOpenKiteNavigation(preferred,useExperienceOptions.getState().options)
      && !['pr-report','release-tracker'].includes(preferred)?preferred:'dashboard';
    try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify(home));}catch{}
    if(current==='kite')window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:home}));
    else navigate('kite');
  },[navigate,session,current]);
  useEffect(()=>{
    window.addEventListener('sterling-configured-home',goConfiguredHome);
    return()=>window.removeEventListener('sterling-configured-home',goConfiguredHome);
  },[goConfiguredHome]);
  const onWorkspaceHome = session ? () => navigate('hub') : undefined;
  const chooser = session && <WorkspaceChooser showHeading={!stellarLayout} features={session.features} visibility={session.visibility} administrator={session.administrator} onSelect={navigate} onAdmin={() => navigate('administration')} onHome={current==='home'?undefined:onWorkspaceHome} githubAllowed={githubAllowed} onGitHub={()=>navigate('github')} currentDestination={current} currentWorkspace={FEATURES.includes(current as Feature)?current as Feature:undefined} />;
  // Both the sign-in landing and the workspace switcher share the compact design.
  const dialogChooser = session && <WorkspaceChooser
    features={session.features} visibility={session.visibility}
    administrator={session.administrator} onSelect={navigate}
    onAdmin={() => navigate('administration')} onHome={current==='home'?undefined:onWorkspaceHome} githubAllowed={githubAllowed} onGitHub={()=>navigate('github')} dialogMode currentDestination={current}
    currentWorkspace={FEATURES.includes(current as Feature) ? current as Feature : undefined}
  />;
  // Both grants and visibility gate mounting a workspace. Visibility is
  // not just a chooser/navigation filter: a hidden, otherwise-granted route
  // must fail closed even when entered directly or via browser history.
  const allowed = current === 'home' ||
    (current === 'github' ? githubAllowed : current === 'administration' ? !!session?.administrator :
      !!session?.features[current] && session?.visibility?.[current] !== false);
  const availableWorkspaces = FEATURES.filter(feature =>
    session?.features[feature] && session?.visibility?.[feature] !== false);
  // Root-page hardware Back needs the history sentinel installed by
  // useMobileBackLayer; otherwise a direct mobile Back can leave the app.
  // Root closures navigate only to another authorized in-app route.
  // Nested KITE sheets and utility pages register above these boundaries,
  // so Back dismisses details first and never falls through to a login page.
  useMobileBackLayer(!!session&&allowed&&!!information,backFromInformation,'information-root-page');
  useMobileBackLayer(!!session&&allowed&&current==='kite',()=>navigate('hub'),'kite-root-page');
  useMobileBackLayer(!!session&&allowed&&current==='github',backFromReleases,'releases-root-page');
  useMobileBackLayer(!!session&&allowed&&current==='administration',
    ()=>navigate(session?.features.kite&&session.visibility?.kite!==false?'kite':'hub'),
    'administration-root-page');
  const page = <>
    <EditionOwner identity={session?{user:session.user_id,tenant:typeof session.tenant_id==='string'&&session.tenant_id.trim()?session.tenant_id:null}:null} dark={theme!=='light'}/>
    <EditionNotices/>
    {policy.isLoading || (current==='github'&&capabilities.isLoading) ? <StartupPending/> : !session ? <main className="workspace-state"><h1>{accessInterrupted?'Reconnecting to SterlingHQ':'Access could not be verified'}</h1><p role="alert">{accessInterrupted?'SterlingHQ could not finish the access check. Retry to verify your connection.':policy.error?.message || 'Try the connection again.'}</p><button onClick={() => void policy.refetch()}>Retry</button></main> :
      <PreferenceGate key={`workspace-policy:${session.user_id}`} userId={session.user_id}>
        <WorkbenchPreferenceOwner userId={session.user_id}/>
        <WorkspaceEntryChooser studioArc={current==='kite'} key={`${session.user_id}:${destination}`} startup={destination === 'home' && !session.administrator} open={chooserOpen}
          onClose={() => setChooserOpen(false)}>{dialogChooser}</WorkspaceEntryChooser>
      {current==='github'&&capabilities.isError ? <main className="workspace-state"><h1>GitHub access unavailable</h1><p role="alert">Access could not be verified. Try again.</p><button type="button" onClick={()=>void capabilities.refetch()}>Retry GitHub access</button></main> :
      !allowed && FEATURES.includes(current as Feature) && session.visibility?.[current as Feature] === false ? <main className="workspace-access-state"><RouteBreadcrumbs items={[{label:'Home',onSelect:()=>navigate('hub')},{label:'Workspace unavailable'}]}/><p className="workspace-eyebrow">WORKSPACE ACCESS</p><h1>Workspace unavailable</h1><p>This workspace is not shown for your account. Contact your administrator if you need assistance.</p></main> :
      !allowed && current==='kite' && !session.features.kite ? <main className="workspace-access-state"><RouteBreadcrumbs items={[{label:'Home',onSelect:()=>navigate('hub')},{label:'Workspace unavailable'}]}/><p className="workspace-eyebrow">WORKSPACE ACCESS</p><h1>Workspace unavailable</h1><p>Your administrator manages access to additional services.</p></main> :
      !allowed && FEATURES.includes(current as Feature) ? <WorkspaceAccessRequest key={current} feature={current as Feature} onBack={() => navigate('home')} /> : !allowed ? <main className="workspace-state"><h1>{current==='github'?'Releases access required':'Administrator access required'}</h1>{current==='github'&&<p>Your administrator can enable GitHub viewing or Release Control access.</p>}<RouteBreadcrumbs items={[{label:'Home',onSelect:()=>navigate('hub')},{label:current==='github'?'Releases':'Administration'}]}/></main> :
      <>
        {information ? <SterlingInformationPage page={information} embedded onBack={backFromInformation} onHome={goConfiguredHome} showBreadcrumb={!navigationShell}/> : <>
        <MediaDeck current={current} session={session}/>
        {current === 'home' ? (stellarLayout
          ? (isControlPreset(appearance.preset) ? <ControlHome session={session} onNavigate={navigate} githubAllowed={githubAllowed}/> : <StellarHub session={session} onNavigate={navigate} githubAllowed={githubAllowed}/>)
          : <main className="workspace-launcher">{chooser}</main>) : current === 'administration' || current === 'kite' || current === 'github' ? <Suspense fallback={<StartupOrLoader><main className="workspace-state" role="status" aria-live="polite"><Icons8Loader workspace={current === 'kite' ? 'kite' : 'data'} random={true} text={`Loading ${current === 'kite' ? 'KITE workspace' : current==='github'?'Releases':'administration'}…`} size="large" /></main></StartupOrLoader>}>{current === 'github' ? <GitHubWorkspace onBack={backFromReleases} onHome={goConfiguredHome} showBreadcrumb={!navigationShell} kiteAllowed={!!session.features.kite&&session.visibility?.kite!==false}/> : current === 'administration' ? <Administration onHome={goConfiguredHome} showBreadcrumb={!navigationShell}/> : <KiteRuntime/>}</Suspense> : null}
        </>}
      </>}
      </PreferenceGate>}
    {/* Account editing has its own authenticated API. Preserve a crop/draft
        across a failed workspace-policy poll; protected workspaces above
        still fail closed until the current policy can be verified. */}
    {session && <ProfileMenu key={`profile-menu:${session.user_id}`} hiddenTrigger mediaKind={current==='tv'||current==='radio'?current:undefined} />}
  </>;
  const workspaceDestinations:WorkspaceDrawerDestination[]=[
    {id:'home',label:'Home',icon:'home',current:current==='home'&&!information,onSelect:()=>navigate('hub')},
    ...availableWorkspaces.map(id=>({id,label:WORKSPACE_NAMES[id],icon:WORKSPACE_GLYPHS[id],current:current===id,onSelect:()=>navigate(id)})),
    ...(githubAllowed?[{id:'github',label:'Releases',icon:'connect',current:current==='github',onSelect:()=>navigate('github')}]:[]),
    ...(session?.administrator?[{id:'administration',label:'Administration',icon:'shield',current:current==='administration',onSelect:()=>navigate('administration')}]:[]),
  ];
  // Hard authorization boundary: on an authoritative identity refusal,
  // unmount the ENTIRE workspace shell, including any retained desktop media
  // players, iframe state, drawers, and workspace-specific controls.
  // Keeping the shell mounted while merely swapping its children can leave
  // previously committed media subtrees observable during concurrent updates.
  if (denied) return <main className="workspace-state" data-testid="sterling-access-revoked">
    <h1>Access could not be verified</h1>
    <p role="alert">Your session no longer authorizes this workspace. Verify your account before continuing.</p>
    <button type="button" onClick={() => void policy.refetch()}>Retry</button>
  </main>;
  return <StellarAppShell enabled={navigationShell} current={current} session={session}
    allowed={allowed} githubAllowed={githubAllowed} utilityInfo={!!information} utilityInfoPage={information} verifiedAt={policy.dataUpdatedAt} onNavigate={navigate}
    onChoose={() => setChooserOpen(true)} legacyHeader={(current !== 'kite' || !allowed) && <header className="workspace-header">{session&&<ClassicMobileNavigation key={current} workspaceDestinations={workspaceDestinations}/>}<button type="button" className="workspace-wordmark" aria-label="Choose workspace" onClick={() => setChooserOpen(true)}>{!session&&<SterlingLogo size={26}/>}<span className="sterling-brand-text">{BRAND_WORDMARK}</span></button>
      <span className="workspace-identity-separator" aria-hidden="true"/><span className="workspace-current workspace-active-name" data-testid="workspace-active-name">{(current==='kite'&&(!session?.features.kite||session.visibility?.kite===false) ? 'Access restricted' : FEATURES.includes(current as Feature) ? WORKSPACE_NAMES[current as Feature] : current === 'administration' ? 'Administration' : current === 'github' ? 'GitHub' : current === 'home' ? 'Workspaces' : '')}</span>
      <div id="workspace-toolbar" className="workspace-personal"/><AccountMenu mediaKind={current === 'tv' || current === 'radio' ? current : undefined}/>
    </header>}>{page}</StellarAppShell>;
}

/** Mount only after this user's preferences are restored. Direct workspace and
 * /hub links stay direct; closing the entry chooser reveals the overview. */
function WorkspaceEntryChooser({startup, open, onClose, children,studioArc=false}: {
  startup: boolean; open: boolean; onClose: () => void; children: React.ReactNode;studioArc?:boolean;
}) {
  const startScreen = useAppearance(state => state.settings.startScreen);
  // Meridian's own home is already a workspace list/cards (meridianHome), so a
  // second chooser on top of it would be redundant.
  const meridian = useAppearance(state => isMeridianPreset(state.settings.preset));
  const [freshLoginEntry] = useState(isFreshLoginWorkspaceChooser);
  const [offerEntry] = useState(() => startup && !accountSectionFromLocation());
  const [dismissed, setDismissed] = useState(false);
  return <WorkspaceDialog studioArc={studioArc} open={open || (!dismissed && (freshLoginEntry ||
      (offerEntry && !meridian && startScreen === 'chooser')))}
    onClose={() => {
      consumeFreshLoginWorkspaceChooser();
      setDismissed(true);
      onClose();
    }}>{children}</WorkspaceDialog>;
}
