import {useEffect,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';
import './DeliveryFlowView.css';
import {GitHubMergePanel} from './GitHubMergePanel';

type Check={name:string;provider:string;status:string;conclusion:string|null;execution:string;url:string|null};
type PR={number:number;title:string;head_sha:string;merge_sha?:string;merged_at?:string;state?:string;url:string};
type Site={id:'local'|'dev'|'cloudflare';url:string|null;sha:string|null;verified:boolean};
export type DeliverySnapshot={
 repository:string;connection:{connected:boolean;configured:boolean;needs_reconnect:boolean;error:string|null};
 github:null|{inventory:{main_sha:string;pull_requests:PR[]};recent:PR[];checks:Record<string,Check[]|null>;
  manual_decisions?:Record<string,{manual_ci:boolean;head_sha:string;reason:string;status:string}|null>|null;
  fetched_at:string;stale:boolean;required_checks:string[]|null;policy_scope:string};
 github_error:string|null;runtime:{observed_at:string;supervisor_fresh:boolean;target_sha:string|null;
  build_ready:boolean|null;update_pending:boolean|null;blocker:string|null;backend_sha:string|null;
  compatibility_proof?:null|{status:string;method:string;frontend_sha:string;backend_sha:string;verified_at_ms:number};
  dev_mode:string|null;sites:Site[]};
};
type Pending={state:string;user_code?:string;verification_uri?:string;expires_at?:number;interval?:number};
type Connection={can_merge?:boolean;access_allowed?:boolean;client_id?:string;connected:boolean;configured:boolean;can_configure:boolean;error:string|null;needs_reconnect:boolean};
type Stage={id:string;title:string;where:string;status:'verified'|'active'|'pending'|'blocked'|'unknown';label:string;detail:string};
const short=(sha?:string|null)=>sha?.slice(0,8)||'Not observed';
const shaValid=(s:unknown)=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
const prValid=(p:PR)=>p&&Number.isSafeInteger(p.number)&&p.number>0&&typeof p.title==='string'&&shaValid(p.head_sha)&&
 (!p.merge_sha||shaValid(p.merge_sha));
const connectionKey=['sterling-github-connection'];
const flowKey=['sterling-delivery-view'];

export function validDelivery(value:unknown):value is DeliverySnapshot {
 if(!value||typeof value!=='object')return false;
 const v=value as DeliverySnapshot;
 return v.repository==='nageshmadaram/sterling'&&typeof v.connection?.connected==='boolean'&&
  typeof v.runtime?.observed_at==='string'&&Number.isFinite(Date.parse(v.runtime.observed_at))&&
  (v.runtime.compatibility_proof==null||(v.runtime.compatibility_proof.status==='verified'&&
   ['git_ancestry','immutable_source'].includes(v.runtime.compatibility_proof.method)&&
   shaValid(v.runtime.compatibility_proof.frontend_sha)&&shaValid(v.runtime.compatibility_proof.backend_sha)&&
   Number.isSafeInteger(v.runtime.compatibility_proof.verified_at_ms)&&v.runtime.compatibility_proof.verified_at_ms>0))&&
  Array.isArray(v.runtime.sites)&&v.runtime.sites.length===3&&
  ['local','dev','cloudflare'].every(id=>v.runtime.sites.filter(s=>s&&s.id===id).length===1)&&
  v.runtime.sites.every(s=>typeof s.verified==='boolean'&&(s.sha===null||shaValid(s.sha))&&safeSiteUrl(s))&&
  (v.github?.manual_decisions==null||typeof v.github.manual_decisions==='object'&&Object.entries(v.github.manual_decisions).every(([number,d])=>/^[1-9][0-9]*$/.test(number)&&(d===null||typeof d.manual_ci==='boolean'&&shaValid(d.head_sha)&&typeof d.reason==='string'&&typeof d.status==='string')))&&
  (v.github===null||!!(shaValid(v.github.inventory?.main_sha)&&Array.isArray(v.github.inventory.pull_requests)&&
   v.github.inventory.pull_requests.every(prValid)&&Array.isArray(v.github.recent)&&v.github.recent.every(prValid)&&
   v.github.checks&&typeof v.github.checks==='object'&&Object.entries(v.github.checks).every(([sha,checks])=>
    shaValid(sha)&&(checks===null||Array.isArray(checks)&&checks.every(c=>c&&typeof c.name==='string'&&typeof c.provider==='string'&&typeof c.status==='string'&&typeof c.execution==='string')))&&
   (v.github.required_checks===null||Array.isArray(v.github.required_checks)&&v.github.required_checks.every(c=>typeof c==='string'))&&typeof v.github.stale==='boolean'&&
   Number.isFinite(Date.parse(v.github.fetched_at))));
}
function safeSiteUrl(site:Site){
 if(site.url===null)return true;
 try{
  const url=new URL(site.url);
  return !url.username&&!url.password&&url.pathname==='/'&&!url.search&&!url.hash&&
   (site.id==='cloudflare'?url.protocol==='https:'&&/^[a-z0-9-]+\.trycloudflare\.com$/.test(url.hostname)&&!url.port:
    url.protocol==='http:'&&url.hostname==='127.0.0.1'&&url.port===(site.id==='local'?'5180':'5174'));
 }catch{return false;}
}
function checkLink(url:string|null){
 if(!url)return false;
 try{const u=new URL(url);return u.protocol==='https:'&&['github.com','app.travis-ci.com'].includes(u.hostname)&&!u.username&&!u.password;}catch{return false;}
}
function Glyph({kind}:{kind:string}){
 const paths:Record<string,string>={source:'m8 6-6 6 6 6m8-12 6 6-6 6m-3-16-2 20',pr:'M6 3v12m0 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6m0-12a2 2 0 1 0 0 4 2 2 0 0 0 0-4m6 2h3a3 3 0 0 1 3 3v8m-3 0a3 3 0 1 0 6 0 3 3 0 0 0-6 0',ci:'m5 12 4 4L19 6M3 21h18',main:'M6 3v18m12-18v5a4 4 0 0 1-4 4H6m9-9h6',build:'m3 7 9-5 9 5v10l-9 5-9-5V7m0 0 9 5 9-5m-9 5v10',gate:'m12 2 8 4v6c0 5-8 10-8 10S4 17 4 12V6l8-4m-4 10 3 3 5-6',publish:'M5 20h14M12 16V3m-5 5 5-5 5 5',host:'M3 4h18v13H3V4m5 17h8m-4-4v4',cloud:'M6 18h13a4 4 0 0 0 0-8 7 7 0 0 0-13-2 5 5 0 0 0 0 10'};
 return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[kind]||paths.host}/></svg>;
}

export function deliveryStages(data:DeliverySnapshot,selection:string):Stage[]{
 const repo=data.github;
 const chosen=selection==='main'?null:[...(repo?.inventory.pull_requests||[]),...(repo?.recent||[])].find(p=>String(p.number)===selection);
 const merged=!!chosen?.merged_at;
 const target=chosen?(merged?chosen.merge_sha:chosen.head_sha):repo?.inventory.main_sha;
 const main=repo?.inventory.main_sha;
 const isMain=!!target&&target===main;
 const checks=target?repo?.checks[target]:null;
 const failed=checks?.some(c=>['failure','timed_out','action_required'].includes(c.conclusion||''));
 const active=checks?.some(c=>c.status==='in_progress');
 const queued=checks?.some(c=>['queued','requested','waiting','pending'].includes(c.status));
 const clean=!!checks?.length&&checks.every(c=>c.status==='completed'&&['success','neutral','skipped'].includes(c.conclusion||''));
 const live=data.runtime;
 const allPublished=!!target&&live.sites.every(s=>s.verified&&s.sha===target);
 const anyPublished=!!target&&live.sites.some(s=>s.verified&&s.sha===target);
 const relevant=!!target&&live.target_sha===target;
 const stale=!!repo?.stale;
 const proof=live.compatibility_proof;
 const proven=!!proof&&proof.status==='verified'&&proof.frontend_sha===target&&proof.backend_sha===live.backend_sha;
 return [
  {id:'source',title:'Source',where:'GitHub commit',status:target&&!stale?'verified':'unknown',label:short(target),detail:'Committed source reported by GitHub. Uncommitted edits on a developer computer are not observed.'},
  {id:'pr',title:'Pull request',where:'GitHub',status:!repo||stale?'unknown':chosen&&!merged?'pending':'verified',label:chosen?'#'+chosen.number+(merged?' · merged':' · open'):'Main selected',detail:chosen?chosen.title:'Showing the latest main release. Select a PR to follow its own commit; another release is never attributed to it.'},
  {id:'ci',title:'CI checks',where:'GitHub / Travis',status:stale?'unknown':active?'active':failed?'blocked':queued?'pending':clean?'verified':'unknown',label:stale?'Stale snapshot':active?(failed?'Running · failures':'Running'):failed?'Failures recorded':queued?'Queued':clean?'Checks completed':'Not available',detail:'These are provider check results, not proof every test executed. Branch-protection requirements are shown separately below.'},
  {id:'main',title:'Merge to main',where:'GitHub',status:!repo||stale?'unknown':!chosen||merged?'verified':'pending',label:chosen&&!merged?'Awaiting merge':short(main),detail:'A merge publishes source to main. It does not establish that a website was built or deployed.'},
  {id:'build',title:'Build',where:'Sterling host',status:relevant&&live.build_ready?'verified':relevant&&live.update_pending?'pending':'unknown',label:relevant&&live.build_ready?'Build staged':relevant&&live.update_pending?'Update pending':isMain?'Not observed':'No matching build',detail:'Build evidence comes from the supervisor and staged build metadata. A merge or a timer cannot make this stage complete.'},
  {id:'gate',title:'Compatibility',where:'Sterling publisher',status:relevant&&live.blocker?'blocked':proven?'verified':'unknown',label:relevant&&live.blocker?'Publication blocked':proven?'Publisher verified':'Proof not exposed',detail:relevant&&live.blocker?live.blocker:proven?`The publisher recorded ${proof!.method==='immutable_source'?'unchanged runtime/API source':'verified Git ancestry'} at ${new Date(proof!.verified_at_ms).toLocaleString()} for this exact frontend and running backend. This is publication evidence, not a test-suite result.`:'The publisher enforces runtime/API compatibility and disk reserve. No matching proof is exposed yet; matching website versions do not replace it.'},
  {id:'publish',title:'Published',where:'Local · Dev · Tunnel',status:allPublished?'verified':anyPublished?'pending':'unknown',label:allPublished?'All 3 verified':anyPublished?'Partly published':'Not verified',detail:'Fresh requests read build IDs from each address. This view verifies exact commit matches only. A newer release may also include an older PR; that ancestry is not checked here. Backend identity is independent.'},
 ];
}

export function GitHubConnection(){
 const cache=useQueryClient();
 const status=useQuery({queryKey:connectionKey,queryFn:()=>api.get<Connection>('/api/v1/ops/github-connection'),staleTime:30_000,refetchInterval:30_000,refetchIntervalInBackground:false,retry:false});
 const [pending,setPending]=useState<Pending|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[clientId,setClientId]=useState('');
 const [setup,setSetup]=useState(false),[saved,setSaved]=useState(false);
 const refresh=()=>{void cache.invalidateQueries({queryKey:connectionKey});void cache.invalidateQueries({queryKey:flowKey});void cache.invalidateQueries({queryKey:['sterling-pr-report']});};
 useEffect(()=>{
  if(pending?.state!=='pending')return;
  let stopped=false;
  const timer=window.setTimeout(()=>{
   if(document.hidden){if(!stopped)setPending({...pending});return;}
   void api.post<Pending>('/api/v1/ops/github-connection/poll').then(next=>{
    if(stopped)return;
    if(next.state==='connected'){setPending(null);refresh();}
    else if(next.state==='pending')setPending(next);
    else{setPending(null);setError(next.state==='denied'?'GitHub approval was declined. You can try again.':'The sign-in code expired. Connect again for a new code.');}
   }).catch(()=>{if(!stopped){setPending(null);setError('Could not finish GitHub sign-in. Check the App installation and try again.');}});
  },Math.max(5,pending.interval||5)*1000);
  return()=>{stopped=true;window.clearTimeout(timer);};
 },[pending]); // Each response supplies GitHub's current minimum polling interval.
 const begin=async()=>{
  // Open synchronously on the click so browsers do not block the GitHub tab.
  const popup=window.open('https://github.com/login/device','_blank','noopener,noreferrer');
  setBusy(true);setError('');
  try{const p=await api.post<Pending>('/api/v1/ops/github-connection/start');setPending(p);}
  catch{popup?.close();setError('GitHub sign-in could not start. Check the one-time setup and secure server storage.');}
  finally{setBusy(false);}
 };
 const save=async()=>{
  setBusy(true);setError('');setSaved(false);
  try{await api.put('/api/v1/ops/github-connection/config',{client_id:clientId.trim()});setClientId('');setPending(null);setSaved(true);cache.removeQueries({queryKey:['sterling-pr-report']});refresh();setSetup(false);}
  catch{setError('Could not save the Client ID. Check the value and your Integration settings access, then retry.');}
  finally{setBusy(false);}
 };
 const disconnect=async()=>{
  setBusy(true);setError('');
  try{await api.delete('/api/v1/ops/github-connection');setPending(null);cache.removeQueries({queryKey:['sterling-pr-report']});refresh();}
  catch{setError('Disconnect could not be saved. Please retry.');}finally{setBusy(false);}
 };
 if(status.data?.access_allowed===false)return <div className="delivery-connection"><p>GitHub connection access is not enabled. Ask your administrator to enable Integration settings for your account.</p></div>;
 return <div className="delivery-connection">
  <div><strong>{status.data?.connected?'GitHub connected':status.data?.needs_reconnect?'Reconnect GitHub':'Connect your GitHub'}</strong>
   <p>{status.data?.connected?'Private Sterling repository · authorization stays on the server.':'Approve access on GitHub to see private PRs and real CI results. No token copying and no fixed tunnel URL needed.'}</p></div>
  <div className="delivery-connection-actions">
   {status.data?.connected?<button type="button" disabled={busy} onClick={()=>void disconnect()}>Disconnect</button>:
    <button type="button" className="delivery-primary" disabled={busy||pending?.state==='pending'||!status.data?.configured} onClick={()=>void begin()}>{busy?'Connecting…':'Connect GitHub ↗'}</button>}
   <button type="button" aria-expanded={setup} onClick={()=>setSetup(!setup)}>First-time setup</button>
  </div>
  {pending?.state==='pending'&&<div className="delivery-signin" role="status">
   <span>Enter this code on GitHub, then approve Sterling:</span><strong className="delivery-code">{pending.user_code}</strong>
   <a href="https://github.com/login/device" target="_blank" rel="noopener noreferrer">Open GitHub approval ↗</a>
   <span>Waiting for your approval. The code expires at {pending.expires_at?new Date(pending.expires_at*1000).toLocaleTimeString():'the time shown on GitHub'}.</span>
   <button type="button" disabled={busy} onClick={()=>void disconnect()}>Cancel sign-in</button>
  </div>}
  {error&&<p className="delivery-error" role="status">{error}</p>}
  {status.data?.error&&<p role="status">{status.data.error}</p>}
  {saved&&<p role="status">Client ID saved for your account. Click Connect GitHub, then approve the code on GitHub.</p>}
  {(setup||status.data?.configured===false)&&<div className="delivery-setup">
   <h4>Your GitHub connection</h4>
   {status.data?.can_configure?<form className="delivery-setup-form" onSubmit={e=>{e.preventDefault();void save();}}><label>GitHub App client ID<input value={clientId} onChange={e=>{setClientId(e.target.value);setSaved(false);}} autoComplete="off" spellCheck={false} placeholder="Paste your public Client ID"/></label><button type="submit" disabled={busy||!/^Iv(?:1\.|23)[A-Za-z0-9]{6,100}$/.test(clientId.trim())}>Save client ID</button></form>:<p>Your administrator can assign a Client ID, or allow Add/Edit connections under your Integration settings.</p>}
   <p>Already have a Client ID? Save it above, then click Connect GitHub. Your setting belongs to your Sterling account.</p>
   <details><summary>Need to create a GitHub App?</summary>
   <ol>
    <li><a href="https://github.com/settings/apps/new" target="_blank" rel="noopener noreferrer">Create a GitHub App ↗</a> named for Sterling. For Homepage URL, use your stable GitHub profile: https://github.com/nageshmadaram. Leave Callback URL and Setup URL empty. Turn off webhooks and “Request user authorization during installation”, then enable <strong>Device Flow</strong>; no authorization callback is used by this sign-in.</li>
    <li>Choose repository permissions <strong>Contents, Pull requests, Actions, Checks and Commit statuses: Read-only</strong>. Keep access limited to your account and install the App for <strong>nageshmadaram/sterling only</strong>. Administration read access is optional for viewing requirements. To merge inside Sterling, the App also needs Contents: Read and write and Administration: Read-only; approve updated App permissions and reconnect.</li>
    <li>Copy its public <strong>Client ID</strong> here, not its numeric App ID, client secret or private key. Save it for your account when your administrator allows configuration, or ask the administrator to assign it. Each user approves their own GitHub connection.</li>
   </ol>
   </details>
   <p>Sterling stores your GitHub sign-in securely on the server. If it reports a server-encryption problem, the server operator must fix it; do not paste encryption keys here. Expired GitHub authorization asks you to reconnect. Disconnect removes Sterling’s saved authorization; revoke the App on GitHub to revoke access there too.</p>
  </div>}
 </div>;
}

export function DeliveryFlowView(){
 const [layout,setLayout]=useState<'horizontal'|'vertical'>(()=>{
  try{return localStorage.getItem('sterling.delivery-layout')==='vertical'?'vertical':'horizontal';}catch{return 'horizontal';}
 });
 const [selection,setSelection]=useState('main'),[selectedStage,setSelectedStage]=useState('publish');
 const query=useQuery({queryKey:flowKey,queryFn:async()=>{
  const result=await api.get<unknown>('/api/v1/ops/delivery-view');
  if(!validDelivery(result))throw new Error('Delivery observation unavailable');
  return result;
 },refetchInterval:15_000,refetchIntervalInBackground:false,refetchOnWindowFocus:true,staleTime:10_000,retry:false});
 const data=query.data;
 const changeLayout=(value:typeof layout)=>{setLayout(value);try{localStorage.setItem('sterling.delivery-layout',value);}catch{/* View preference is optional. */}};
 const observationsOld=!!data&&(query.isError||Date.now()-Date.parse(data.runtime.observed_at)>45_000);
 const stages=data?deliveryStages(data,selection).map(stage=>observationsOld?
  {...stage,status:'unknown' as const,label:'Last snapshot'}:stage):[];
 const selected=stages.find(s=>s.id===selectedStage);
 const options=data?.github?[...data.github.inventory.pull_requests,...data.github.recent]:[];
 const chosen=selection==='main'?null:options.find(p=>String(p.number)===selection);
 const target=chosen?(chosen.merged_at?chosen.merge_sha:chosen.head_sha):data?.github?.inventory.main_sha;
 const checks=target?data?.github?.checks[target]:null;
 return <section className="delivery-view" aria-label="Live delivery view">
  <div className="delivery-titlebar"><div><span className="delivery-eyebrow">CODE → YOUR RUNNING APP</span><h3>Delivery, in motion</h3><p>See the version, the evidence and the computer behind each step.</p></div>
   <div className="delivery-layout" role="group" aria-label="Diagram orientation"><button type="button" aria-pressed={layout==='horizontal'} onClick={()=>changeLayout('horizontal')}>↔ Horizontal</button><button type="button" aria-pressed={layout==='vertical'} onClick={()=>changeLayout('vertical')}>↕ Vertical</button></div>
  </div>
  <GitHubConnection/>
  <div className="delivery-observation"><span className={'delivery-observation-dot'+(!data||observationsOld?' is-stale':'')}/>
   <span>{data?`Runtime checked ${new Date(data.runtime.observed_at).toLocaleTimeString()}${observationsOld?' · last snapshot, refresh unavailable':''}`:'Waiting for runtime observations'}</span>
   <span>Refresh every 15s · GitHub cached up to 60s</span><button type="button" disabled={query.isFetching} onClick={()=>void query.refetch()}>{query.isFetching?'Refreshing…':'Refresh view'}</button>
  </div>
  {!data&&<p className="delivery-empty" role="status">{query.isError?'Live delivery data is not available on this backend yet. Update the backend separately to enable this view; no progress is inferred.':'Reading delivery evidence…'}</p>}
  {data&&<>
   {data.github_error&&<p className="delivery-error" role="status">{data.github_error}</p>}
   {data.github?.stale&&<p className="delivery-error" role="status">GitHub could not refresh. Showing its last snapshot from {new Date(data.github.fetched_at).toLocaleString()}; repository stages are not live.</p>}
   <div className="delivery-follow"><label>Follow<select value={selection} onChange={e=>setSelection(e.target.value)}><option value="main">Latest main release</option>{options.map(p=><option key={p.number} value={String(p.number)}>#{p.number} · {p.merged_at?'Merged':'Open'} · {p.title}</option>)}</select></label><span>GitHub {data.github?`checked ${new Date(data.github.fetched_at).toLocaleTimeString()}`:'not connected · repository stages unknown'}</span></div>
   <div className={'delivery-flow-viewport '+layout} tabIndex={layout==='horizontal'?0:undefined} aria-label={layout==='horizontal'?'Horizontal delivery diagram; scroll to see all stages':'Vertical delivery diagram'}>
    <ol className="delivery-flow" aria-label="Delivery stages">{stages.map((stage,i)=><li key={stage.id} className={`delivery-step ${stage.status}${observationsOld?' snapshot-only':''}${stage.id==='ci'&&chosen?' has-step-controls':''}`}>
     <button type="button" className="delivery-stage" aria-pressed={selectedStage===stage.id} onClick={()=>setSelectedStage(stage.id)}>
      <span className="delivery-stage-index">{String(i+1).padStart(2,'0')}</span><span className="delivery-stage-icon"><Glyph kind={stage.id}/></span>
      <span className="delivery-stage-title">{stage.title}</span><span className="delivery-stage-where">{stage.where}</span>
      <span className="delivery-stage-state"><i aria-hidden="true"/>{stage.label}</span>
     </button>
     {stage.id==='ci'&&chosen&&<>
      {data.github?.manual_decisions?.[String(chosen.number)]?.manual_ci&&data.github.manual_decisions[String(chosen.number)]?.head_sha===chosen.head_sha&&<p className="delivery-step-note">Manual continuation: {data.github.manual_decisions[String(chosen.number)]?.reason} · {data.github.manual_decisions[String(chosen.number)]?.status}. CI conclusions unchanged.</p>}
      {!chosen.merged_at&&<details className="delivery-ci-action" key={chosen.number+chosen.head_sha}><summary onClick={()=>setSelectedStage('ci')}>{stage.status==='verified'?'Continue to merge':'Continue manually'}</summary><GitHubMergePanel number={chosen.number} headSha={chosen.head_sha}/></details>}
     </>}
     </li>)}</ol>
   </div>
   {selected&&<div className="delivery-inspector"><strong>{selected.title}</strong><p>{selected.detail}</p></div>}
   <div className="delivery-running-header"><h4>Where it is running</h4><span>Each address is checked independently</span></div>
   <div className="delivery-sites">{data.runtime.sites.map(site=><article key={site.id} className="delivery-site">
    <span className="delivery-site-icon"><Glyph kind={site.id==='cloudflare'?'cloud':'host'}/></span><div><h4>{site.id==='local'?'Local app':site.id==='dev'?'Dev address':'Cloudflare tunnel'}</h4>
     <p>{site.id==='cloudflare'?'Cloudflare → Sterling host':site.id==='dev'?(data.runtime.dev_mode==='published_alias'?'Alias → local app':data.runtime.dev_mode==='hot_reload'?'Vite hot reload · working files':'Dev mode not observed'):'Sterling host · port 5180'}</p>
     {site.url?<a href={site.url} target="_blank" rel="noopener noreferrer">{new URL(site.url).host} ↗</a>:<span>No current tunnel URL</span>}
     <div className="delivery-site-version"><code>{short(site.sha)}</code><span>{site.verified&&!observationsOld?'Build ID verified':'Not currently verified'}</span></div>
    </div></article>)}</div>
   <div className="delivery-backend"><Glyph kind="host"/><div><strong>Backend stays separate</strong><p>Sterling host · port 8000 · runtime <code>{short(data.runtime.backend_sha)}</code>. A different frontend commit is not automatically an incompatibility. This view cannot restart the backend or change trading settings.</p></div></div>
   <details className="delivery-evidence"><summary>Checks, policy and what is not observed</summary>
    <p>{data.github?.required_checks===null||!data.github?'Branch-protection check requirements are unavailable; no waiver is inferred.':data.github.required_checks.length?'Required branch-protection checks: '+data.github.required_checks.join(', '):'GitHub reports no required branch-protection checks. CI is advisory for this rule; additional repository rulesets may still apply.'}</p>
    <p>Working-file edits and local test execution remain unknown. Compatibility needs a matching publisher record for the exact frontend and running backend; older releases without that record remain unknown. A separately authorized Merge PR action can merge after fresh checks and your confirmation. It never deploys or marks a skipped check as a pass.</p>
    {checks?.length?<ul className="delivery-checks">{checks.map((check,i)=><li key={check.provider+check.name+i}><span>{check.name}<small>{check.provider}</small></span><strong>{check.execution==='not_started'?'Runner did not start':check.status!=='completed'?check.status:check.conclusion||'Unknown'}</strong>{checkLink(check.url)&&<a href={check.url!} target="_blank" rel="noopener noreferrer">Evidence ↗</a>}</li>)}</ul>:<p>No complete check-run evidence for the selected commit.</p>}
   </details>
   <p className="delivery-caption">A moving stage means a provider reports work in progress. Queued, blocked and unknown stages do not animate as completed work. Tunnel links can change; all versions come from observed build IDs.</p>
  </>}
 </section>;
}
