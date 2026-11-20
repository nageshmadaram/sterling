/** One delivery workspace. Deep links select sections; they never authorize a deployment. */
import {lazy,Suspense,useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {configurationAllowed,useConfigurationCapabilities} from '../../hooks/useConfigurationCapabilities';
import {GitHubConnection} from './DeliveryFlowView';
import {RouteBreadcrumbs, type RouteCrumb} from '../navigation/RouteBreadcrumbs';
const PullRequestReportPane=lazy(()=>import('./PullRequestReportPane').then(m=>({default:m.PullRequestReportPane})));
const ReleaseTrackerPane=lazy(()=>import('./ReleaseTrackerPane').then(m=>({default:m.ReleaseTrackerPane})));
const ReleaseControlPanel=lazy(()=>import('./ReleaseControlPanel').then(m=>({default:m.ReleaseControlPanel})));
import './ReleasesWorkspace.css';

export type ReleasesView='prs'|'tracker'|'control'|'setup';
export function safeReleasesView(value:string|null):ReleasesView {
 return value==='tracker'||value==='control'||value==='setup'?value:'prs';
}
function readView(){return safeReleasesView(new URLSearchParams(window.location.search).get('view'));}
type Connection={connected:boolean;configured:boolean;can_configure?:boolean;access_allowed?:boolean;needs_reconnect?:boolean;error?:string|null};

export function ReleasesWorkspace({onBack,onHome,showBreadcrumb=false,kiteAllowed=false}:{onBack?:()=>void;onHome?:()=>void;showBreadcrumb?:boolean;kiteAllowed?:boolean}={}){
 const [view,setView]=useState<ReleasesView>(readView);
 const permissions=useConfigurationCapabilities();
 const releaseControlAllowed=configurationAllowed(permissions.data,'releases');
 const connection=useQuery({
  queryKey:['sterling-github-connection'],
  queryFn:()=>api.get<Connection>('/api/v1/ops/github-connection'),
  retry:false,staleTime:30_000,refetchInterval:30_000,refetchIntervalInBackground:false,
 });
 useEffect(()=>{const sync=()=>setView(readView());window.addEventListener('popstate',sync);return()=>window.removeEventListener('popstate',sync);},[]);
 const choose=(next:ReleasesView)=>{
  if(next===view)return;
  setView(next);
  const url=new URL(window.location.href);
  if(next==='prs')url.searchParams.delete('view');else url.searchParams.set('view',next);
  url.searchParams.delete('pr');
  // Browser Back and Android Back must revisit the prior Releases section.
  window.history.pushState(window.history.state,'',url);
  window.dispatchEvent(new Event('sterling-releases-view-changed'));
 };
 useEffect(()=>{
  const go=(event:Event)=>{
    const next=(event as CustomEvent<string>).detail;
    if(next==='prs'||next==='tracker'||next==='control'||next==='setup')choose(next);
  };
  window.addEventListener('sterling-releases-view',go);
  return()=>window.removeEventListener('sterling-releases-view',go);
 },[view]);
 const crumbs:RouteCrumb[]=[{label:'Home',onSelect:onHome||onBack||(()=>window.dispatchEvent(new Event('sterling-configured-home')))},
   {label:'Releases',onSelect:view!=='prs'?()=>choose('prs'):undefined}];
 if(view!=='prs')crumbs.push({label:({tracker:'Tracker',control:'Release control',setup:'Connection'} as const)[view]});
 const connected=connection.data?.connected===true;
 const refused=connection.data?.access_allowed===false;
 const disconnected=connection.isSuccess&&!connected;
 const showSetup=view==='setup'||(disconnected&&view==='prs');
 const activeTab=showSetup&&!refused?'setup':view;
 return <section className="releases-home" aria-label="Releases workspace">
  <header className="releases-home__header">
   <div className="releases-home__heading">
    <div>{showBreadcrumb&&<RouteBreadcrumbs items={crumbs}/>}<span className="releases-home__eyebrow">WORK & DELIVERY</span>
    <h1>Releases</h1>
    <p>One place for pull requests, release checks and publishing status.</p></div></div>
   {kiteAllowed&&<button type="button" className="releases-home__notes" onClick={()=>{
      try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify('changelog'));}catch{}
      window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'kite'}));
    }}>Release notes</button>}
  </header>
  <nav className="releases-home__tabs" aria-label="Release sections">
   {([['prs','Pull requests'],['tracker','Tracker'],['control','Release control']] as const).map(([id,label])=>
    <button type="button" key={id} aria-current={activeTab===id?'page':undefined} onClick={()=>choose(id)}>{label}</button>)}
   <button type="button" aria-current={activeTab==='setup'?'page':undefined} onClick={()=>choose('setup')}>Connection</button>
  </nav>
  {connection.isLoading&&view!=='control'&&<p role="status" className="releases-home__notice">Checking GitHub connection…</p>}
  {connection.isError&&view!=='control'&&<div className="releases-home__notice" role="alert">
   <strong>Connection status unavailable</strong>
   <p>Unable to verify GitHub access. No PR or deployment results are assumed.</p>
   <button type="button" onClick={()=>void connection.refetch()}>Retry connection</button>
  </div>}
  {!connection.isLoading&&!connection.isError&&refused&&view!=='control'&&<div className="releases-home__notice" role="status">
   <strong>GitHub viewing access is disabled</strong>
   <p>Ask the SterlingHQ administrator to enable GitHub & integrations viewing for your account.</p>
  </div>}
  {!connection.isLoading&&!connection.isError&&!refused&&showSetup&&<div className="releases-home__setup">
   <div className="releases-home__setup-heading">
    <span className="releases-home__step">1 of 3</span>
    <h2>{connected?'GitHub connected':'Connect GitHub once'}</h2>
    <p>{connected?'Your shared GitHub App is ready. All permitted users can view PRs.':
     connection.data?.can_configure?'Connect the private SterlingHQ repository here. Your users never need their own GitHub login.':
     'The administrator needs to connect the private SterlingHQ repository. You already have the viewing page; no separate GitHub account is needed.'}</p>
   </div>
   <GitHubConnection/>
   {connected&&<button type="button" className="releases-home__primary" onClick={()=>choose('prs')}>View pull requests</button>}
  </div>}
  <Suspense fallback={<p role="status" className="releases-home__notice">Opening release details…</p>}>
  {!connection.isLoading&&!connection.isError&&!refused&&connected&&view==='prs'&&<div className="releases-home__panel">
   <PullRequestReportPane compact/>
  </div>}
  {!connection.isLoading&&!connection.isError&&!refused&&view==='tracker'&&<div className="releases-home__panel">
   <header className="releases-home__section"><h2>Release tracker</h2><p>Check current source, build failures and exact evidence for SterlingHQ and Sterling V2.</p></header>
   <ReleaseTrackerPane/>
  </div>}
  {view==='control'&&releaseControlAllowed&&<div className="releases-home__panel">
   <header className="releases-home__section"><h2>Release control</h2><p>See the live version, blockers and safe-fetch permissions. A fetch is not a deployment.</p></header>
   <ReleaseControlPanel/>
  </div>}
  {view==='control'&&!permissions.isLoading&&!releaseControlAllowed&&<div className="releases-home__notice" role="status">Release Control is not enabled for your account. Ask your administrator for viewing permission.</div>}
  {view==='tracker'&&!connection.isLoading&&!connection.isError&&!refused&&!connected&&<div className="releases-home__notice" role="status">Private GitHub tracking is unavailable until the shared App is connected. Locally observed release facts may still be visible but must not be treated as complete.</div>}
  {view==='control'&&releaseControlAllowed&&!connected&&<div className="releases-home__notice" role="status">GitHub PR history will remain unavailable until the shared connection is configured. Release Control stays independent.</div>}
  </Suspense>
 </section>;
}
