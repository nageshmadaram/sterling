import {useEffect,useMemo,useRef,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {type DeliverySnapshot,validDelivery} from './DeliveryFlowView';
import {type Gate,type ReleaseEvidence,type ReleaseState,releaseEvidenceValid,releaseGates,nextSafeActions,releaseSnapshotStale,shortSha} from './releaseControlModel';
import {ciFailures,FAILURE_LABELS,EVIDENCE_REQUIREMENTS,sourceStamp,stampChange,type SourceStamp} from './releaseTrackerModel';
import './ReleaseTrackerPane.css';

type Repo='sterling'|'sterling-v2';
type Target={repository:string;target:string;head_sha:string;title:string;draft:boolean;state:string;updated_at:string|null;url:string};
type RepoIndex={repository:string;accessible:boolean;complete:boolean;items:Target[]};
type Index={observed_at:string;repositories:RepoIndex[]};
type HostStatus={observed_at_ms:number;github_main_sha:string|null;fetched_main_sha:string|null;
 published_frontend_sha:string|null;public_frontend_sha:string|null;running_backend_sha:string|null;
 backend_ui_skew:string;public_verified:boolean|null;manager_fresh:boolean;
 release_state:'consistent'|'behind'|'blocked'|'unverified';failure_code:string|null};
const safeSha=(value:unknown)=>value===null||(typeof value==='string'&&/^[0-9a-f]{40}$/.test(value));
function readHost(value:unknown):HostStatus{
 if(!value||typeof value!=='object')throw Error('Release control status unavailable');
 const v=value as HostStatus;
 if(!Number.isSafeInteger(v.observed_at_ms)||v.observed_at_ms<=0||
  ![v.github_main_sha,v.fetched_main_sha,v.published_frontend_sha,v.public_frontend_sha,v.running_backend_sha].every(safeSha)||
  typeof v.backend_ui_skew!=='string'||typeof v.manager_fresh!=='boolean'||
  !['consistent','behind','blocked','unverified'].includes(v.release_state)||
  (v.public_verified!==null&&typeof v.public_verified!=='boolean')||
  (v.failure_code!==null&&typeof v.failure_code!=='string'))throw Error('Invalid release-control record');
 return v;
}

const REPOS:Repo[]=['sterling','sterling-v2'];
const BASE='nageshmadaram/';
const INDEX_LIMIT_MS=120_000;
const VALID_SHA=/^[0-9a-f]{40}$/;
const date=(s:string|null|undefined)=>s&&Number.isFinite(Date.parse(s))?new Date(s).toLocaleString():'Not observed';
const key=(r:Repo,t:string)=>r+':'+t;
const targetUrl=(r:Repo,t:string)=>t==='main'?'https://github.com/'+BASE+r+'/commits/main':
 'https://github.com/'+BASE+r+'/pull/'+t.replace('pr:','');
function external(url:string|null|undefined):boolean{
 if(!url)return false;
 try{const u=new URL(url);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&!u.search&&!u.hash&&
  ['github.com','app.travis-ci.com'].includes(u.hostname);}
 catch{return false;}
}
function readIndex(input:unknown):Index{
 if(!input||typeof input!=='object')throw Error('Release index unavailable');
 const value=input as Index;
 if(!Number.isFinite(Date.parse(value.observed_at))||!Array.isArray(value.repositories))throw Error('Invalid index timestamp');
 if(value.repositories.length!==2||value.repositories.some(repo=>!REPOS.some(r=>repo.repository===BASE+r)||
  typeof repo.accessible!=='boolean'||typeof repo.complete!=='boolean'||!Array.isArray(repo.items)||
  repo.items.length>350||repo.items.some(item=>item.repository!==repo.repository||
   !/^(main|pr:[1-9]\d{0,9})$/.test(item.target)||!VALID_SHA.test(item.head_sha)||
   typeof item.draft!=='boolean'||typeof item.title!=='string'||typeof item.state!=='string')))
  throw Error('Incomplete or malformed release index');
 return value;
}
function State({value}:{value:ReleaseState}){return <span className="rt-state" data-state={value}>{value}</span>;}
const PINNED:{repo:Repo;target:string;label:string}[]=[
 {repo:'sterling',target:'main',label:'SterlingHQ main'},
 {repo:'sterling',target:'pr:465',label:'SterlingHQ PR 465'},
 {repo:'sterling',target:'pr:567',label:'Phase 1 PR 567'},
 {repo:'sterling',target:'pr:568',label:'Phase 2 PR 568'},
 {repo:'sterling-v2',target:'main',label:'Sterling V2 main'},
 {repo:'sterling-v2',target:'pr:15',label:'V2 PR 15'},
 {repo:'sterling-v2',target:'pr:46',label:'V2 PR 46'},
];
type Tracked={repo:Repo;target:string;label:string;item?:Target};
type EventRow={at:string;description:string;key:string};
export function ReleaseTrackerPane(){
 const client=useQueryClient();
 const [selected,setSelected]=useState(key('sterling','main'));
 const [extra,setExtra]=useState<{repo:Repo;target:string;label:string}[]>([]);
 const [repoInput,setRepoInput]=useState<Repo>('sterling');
 const [prInput,setPrInput]=useState('');
 const [history,setHistory]=useState<EventRow[]>([]);
 const [confirmed,setConfirmed]=useState<Record<string,boolean>>({});
 const snapshots=useRef<Record<string,SourceStamp>>({});
 const index=useQuery({queryKey:['sterling-release-tracker-index'],
  queryFn:async()=>readIndex(await api.get<unknown>('/api/v1/ops/release-tracker/index')),
  staleTime:30_000,refetchInterval:60_000,refetchIntervalInBackground:false,refetchOnWindowFocus:true,retry:false});
 const delivery=useQuery({queryKey:['sterling-delivery-view'],
  queryFn:async()=>{const value=await api.get<unknown>('/api/v1/ops/delivery-view');if(!validDelivery(value))throw Error('Runtime evidence invalid');return value;},
  staleTime:10_000,refetchInterval:30_000,refetchIntervalInBackground:false,retry:false});
 const host=useQuery({queryKey:['sterling-tracker-host-status'],
  queryFn:async()=>readHost(await api.get<unknown>('/api/v1/deployment/control/status')),
  staleTime:12_000,refetchInterval:30_000,refetchIntervalInBackground:false,retry:false});
 const tracked=useMemo(()=>{
  const all=new Map<string,Tracked>();
  for(const item of [...PINNED,...extra])all.set(key(item.repo,item.target),{repo:item.repo,target:item.target,label:item.label});
  for(const repo of index.data?.repositories||[]){
   const name=repo.repository.slice(BASE.length) as Repo;
   for(const item of repo.items){
    const id=key(name,item.target);
    const prior=all.get(id);
    all.set(id,{repo:name,target:item.target,label:prior?.label||('#'+item.target.replace('pr:','')+' · '+item.title),item});
   }
  }
  return [...all.values()];
 },[index.data,extra]);
 const target=tracked.find(t=>key(t.repo,t.target)===selected)||tracked[0];
 const release=useQuery({queryKey:['sterling-tracker-head',target.repo,target.target],
  queryFn:async()=>{
   const params=new URLSearchParams({repository:target.repo});
   if(target.target!=='main')params.set('pr_number',target.target.slice(3));
   const result=await api.get<unknown>('/api/v1/ops/release-control?'+params.toString());
   if(!releaseEvidenceValid(result)||result.repository!==BASE+target.repo||result.target!==target.target)throw Error('Exact-head evidence missing');
   return result;
  },
  enabled:!!target,staleTime:25_000,refetchInterval:60_000,refetchIntervalInBackground:false,
  refetchOnWindowFocus:true,retry:false});
 const observed=index.data?.repositories.find(r=>r.repository===BASE+target.repo);
 const indexed=observed?.items.find(i=>i.target===target.target);
 const indexAge=index.data?Date.now()-Date.parse(index.data.observed_at):Infinity;
 const indexStale=!index.data||indexAge>INDEX_LIMIT_MS||indexAge< -15_000;
 const evidence=release.data||null;
 const stale=!!evidence&&releaseSnapshotStale(evidence,Date.now(),indexed?.head_sha,
  indexStale||release.isError||observed?.accessible===false);
 const runtime=target.repo==='sterling'&&!delivery.isError?delivery.data||null:null;
 const hostOld=!host.data||host.isError||Date.now()-host.data.observed_at_ms>45_000||
   host.data.observed_at_ms>Date.now()+15_000;
 const hostStatus:ReleaseState=hostOld?'stale':host.data?.release_state==='blocked'?'blocked':
   host.data?.public_verified===true&&host.data?.published_frontend_sha===host.data?.public_frontend_sha&&
   !!host.data.public_frontend_sha?'verified':'unverified';
 const gates=releaseGates(evidence,runtime,indexed?.head_sha,indexStale||release.isError||observed?.accessible===false);
 const gateMap=new Map(gates.map(g=>[g.id,g]));
 const failures=evidence?ciFailures(evidence):[];
 const source=!!evidence&&!stale?'verified':stale?'stale':'unverified';
 const blocked=gates.filter(g=>g.state!=='verified');
 const missing=EVIDENCE_REQUIREMENTS.filter(r=>r.priority==='P0');
 const headlines=tracked.filter(t=>t.item?.head_sha).length;
 const pending=tracked.filter(t=>t.item?.draft).length;
 const fromKey=key(target.repo,target.target);
 useEffect(()=>{
  if(!evidence||release.isError)return;
  const now=sourceStamp(evidence),before=snapshots.current[fromKey]||null;
  const changed=stampChange(before,now);
  if(!before||changed) snapshots.current[fromKey]=now;
  if(changed){
   setHistory(old=>[{at:new Date().toISOString(),description:changed,key:fromKey},...old].slice(0,40));
  }
 },[evidence,release.isError,fromKey]);
 useEffect(()=>{setConfirmed({});},[selected,evidence?.head_sha]);
 const transitions=history.filter(h=>h.key===fromKey);
 const timeline=useMemo(()=>{
  const rows:EventRow[]=[];
  if(evidence){
   if(evidence.pr?.updated_at)rows.push({at:evidence.pr.updated_at,key:fromKey,description:'GitHub PR updated (not an approval)'});
   if(evidence.pr?.merged_at)rows.push({at:evidence.pr.merged_at,key:fromKey,description:'GitHub source merged (not deployed)'});
   for(const flow of evidence.workflows.slice(0,8)){
    if(flow.updated_at)rows.push({at:flow.updated_at,key:fromKey,description:flow.name+' · '+(flow.conclusion||flow.status)});
   }
   rows.push({at:evidence.fetched_at,key:fromKey,description:'Exact-head CI evidence observed'});
  }
  if(index.data?.observed_at)rows.push({at:index.data.observed_at,key:fromKey,description:'Repository heads sampled'});
  if(runtime?.runtime.observed_at)rows.push({at:runtime.runtime.observed_at,key:fromKey,description:'Local / publication runtime observed'});
  return [...rows,...transitions].filter(e=>Number.isFinite(Date.parse(e.at))).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)).slice(0,16);
 },[evidence,index.data?.observed_at,runtime?.runtime.observed_at,transitions.map(e=>e.at).join('|'),fromKey]);
 const next=nextSafeActions(gates,evidence);
 const refresh=()=>{void Promise.all([
  client.invalidateQueries({queryKey:['sterling-release-tracker-index']}),
  client.invalidateQueries({queryKey:['sterling-tracker-head']}),
  client.invalidateQueries({queryKey:['sterling-delivery-view']}),
  client.invalidateQueries({queryKey:['sterling-tracker-host-status']}),
 ]);};
 const add=()=>{
  if(!/^[1-9]\d{0,8}$/.test(prInput))return;
  const target='pr:'+String(Number(prInput)),label=repoInput+' #'+Number(prInput);
  setExtra(old=>old.some(t=>t.repo===repoInput&&t.target===target)?old:[...old,{repo:repoInput,target,label}]);
  setSelected(key(repoInput,target));setPrInput('');
 };
 return <main className="release-tracker" aria-label="Release evidence tracker">
  <header className="rt-hero">
   <div><span className="rt-overline">TOOLS / RELEASE OPERATIONS / READ-ONLY</span><h1>Release Evidence Tracker</h1>
    <p>Current GitHub heads, CI diagnostics, release compatibility, recovery and independent acceptance. Auto-refreshes every 60 seconds while the page is active.</p></div>
   <button type="button" onClick={refresh} disabled={index.isFetching||release.isFetching}>{index.isFetching||release.isFetching?'Refreshing…':'Refresh evidence'}</button>
  </header>
  <p className="rt-safety" role="status"><strong>PRODUCTION NO-GO · LIVE BROKER ROUTING UNAUTHORIZED</strong> · No trade execution, order modification, merge, deployment or policy override is available here. Draft PRs stay unmerged; SHADOW / SAFE_MODE and fail-closed protections remain mandatory. Dashboard observations never certify production approval.</p>
  <div className="rt-summary" aria-label="Tracker coverage">
   <div><small>Indexed heads</small><strong>{headlines} / {tracked.length}</strong><span>{indexStale?'Index stale / unavailable':'Current index sample'}</span></div>
   <div><small>Draft PRs indexed</small><strong>{pending}</strong><span>Do not merge without independent approval</span></div>
   <div><small>Selected release gates</small><strong>{blocked.length}</strong><span>Blocked, stale or unverified</span></div>
   <div><small>Provider failures</small><strong>{failures.length}</strong><span>Selected exact SHA only</span></div>
  </div>
  {(index.isError||indexStale||index.data?.repositories.some(r=>!r.complete))&&
   <p className="rt-warning" role="alert">Repository index is {index.isError?'unavailable':indexStale?'stale':'incomplete'}.
    {index.data?.repositories.filter(r=>!r.accessible).map(r=>' '+r.repository+' inaccessible.').join('')}
    Missing heads, checks and permissions must remain unverified. A connected GitHub App needs read access to both repositories.</p>}
  <section className="rt-panel" aria-label="Tracked source heads">
   <header><h2>Tracked branches and pull requests</h2><span>{date(index.data?.observed_at)} · source listing only</span></header>
   <div className="rt-targets">{tracked.map(t=>{
    const selectedTarget=key(t.repo,t.target)===selected;
    const missingRepo=index.data?.repositories.find(r=>r.repository===BASE+t.repo);
    const known=!!t.item&&!indexStale&&missingRepo?.accessible===true;
    return <button type="button" key={key(t.repo,t.target)} className="rt-target" data-selected={selectedTarget}
     onClick={()=>setSelected(key(t.repo,t.target))} aria-pressed={selectedTarget}>
     <span><b>{t.label}</b><small>{t.repo} / {t.target}{t.item?.draft?' · DRAFT':''}</small></span>
     <code>{t.item?.head_sha?shortSha(t.item.head_sha):'HEAD unknown'}</code>
     <State value={known?'verified':indexStale&&t.item?'stale':'unverified'}/></button>;
   })}</div>
   <form className="rt-add" onSubmit={event=>{event.preventDefault();add();}}>
    <label>Repository <select value={repoInput} onChange={e=>setRepoInput(e.target.value as Repo)}><option value="sterling">SterlingHQ</option><option value="sterling-v2">Sterling V2</option></select></label>
    <label>Track another PR <input inputMode="numeric" aria-label="Additional PR number" placeholder="PR number" value={prInput} onChange={e=>setPrInput(e.target.value)} maxLength={9}/></label>
    <button type="submit" disabled={!/^[1-9]\d{0,8}$/.test(prInput)}>Inspect PR</button>
   </form>
  </section>
  <section className="rt-panel" aria-label="Exact source evidence">
   <header><div><h2>{target.label} · exact-head inspection</h2><span>GitHub Actions + Travis commit statuses; full provider logs remain at their original URLs</span></div><State value={source}/></header>
   <div className="rt-identity">
    <div><small>Head SHA (full)</small><code>{evidence?.head_sha||'Not resolved'}</code></div>
    <div><small>Repository main SHA</small><code>{evidence?.main_sha||'Not resolved'}</code></div>
    <div><small>Evidence sampled</small><strong>{date(evidence?.fetched_at)}</strong></div>
    <div><small>PR policy</small><strong>{evidence?.pr?(evidence.pr.draft?'DRAFT · MERGE BLOCKED':evidence.pr.merged?'Source merged; not deployed':evidence.pr.state):'Main branch / unverified'}</strong></div>
   </div>
   {evidence?.complete===false&&<p className="rt-warning">GitHub returned incomplete workflows, jobs, checks or rules. No positive CI conclusion is inferred.</p>}
   {release.isError&&<p className="rt-warning" role="alert">Current exact-head inspection failed. Verify GitHub App access and backend endpoint. Evidence remains unverified.</p>}
   <div className="rt-actions"><a href={targetUrl(target.repo,target.target)} target="_blank" rel="noopener noreferrer">Open source on GitHub</a>
    {evidence?.pr&&<span>Mergeability: {evidence.pr.mergeable===null?'unknown':evidence.pr.mergeable?'reported mergeable (not approved)':'blocked'} · Rule coverage {evidence.rulesets_checked?'inspected':'unknown'}</span>}
   </div>
  </section>
  <section className="rt-panel" aria-label="Deployment and Cloudflare publication evidence">
   <header><h2>Deployment, frontend/backend and Cloudflare</h2><State value={hostStatus}/></header>
   <div className="rt-host">
    {([
     ['GitHub main',host.data?.github_main_sha],
     ['Host fetched main',host.data?.fetched_main_sha],
     ['Published frontend',host.data?.published_frontend_sha],
     ['Public Cloudflare frontend',host.data?.public_frontend_sha],
     ['Running backend',host.data?.running_backend_sha],
    ] as const).map(([name,sha])=><div key={name}><small>{name}</small><code>{sha||'Not observed'}</code></div>)}
   </div>
   <p className="rt-note">Manager {hostOld?'stale / unknown':host.data?.manager_fresh?'fresh':'unverified'} ·
    Cloudflare {hostOld?'stale':host.data?.public_verified===true?'observed':host.data?.public_verified===false?'not verified':'unknown'} ·
    Frontend/backend skew {hostOld?'unknown':host.data?.backend_ui_skew.replaceAll('_',' ')||'unknown'} ·
    Last probe {host.data?new Date(host.data.observed_at_ms).toLocaleString():'unavailable'}.
    {host.data?.failure_code?' Provider failure code: '+host.data.failure_code:''}</p>
   {runtime&&<div className="rt-host">
    {runtime.runtime.sites.map(site=><div key={site.id}><small>{site.id} served identity</small>
      <code>{site.sha||'Not observed'}</code><State value={Date.now()-Date.parse(runtime.runtime.observed_at)>45_000?'stale':site.verified?'verified':'unverified'}/></div>)}
   </div>}
   <p className="rt-note">A matched served SHA is not a deployment receipt, successful backend upgrade, rollback proof or production authorization. V2 release work is never assumed deployed to SterlingHQ.</p>
  </section>
  <div className="rt-two">
   <section className="rt-panel" aria-label="Blocker board"><header><h2>Blocker board</h2><span>{blocked.length} unresolved</span></header>
    <div className="rt-list">{blocked.map(g=><article key={g.id}><div><strong>{g.title}</strong><State value={g.state}/></div><p>{g.reason}</p><small>Evidence: {g.source}</small></article>)}</div></section>
   <section className="rt-panel" aria-label="Smallest safe next actions"><header><h2>Smallest-safe next actions</h2><span>Read-only and offline work first</span></header>
    <ol className="rt-next">{[...new Set([
      ...(target.repo==='sterling-v2'?[
       'P0: Audit raw SQLite writes, reset-fence and cross-store crash-recovery gaps offline.',
       'P0: Prove canonical partial-remainder SELL and UNKNOWN/restart behavior with simulated orders only.',
       'P0: Validate tenant role/workspace boundaries, fresh broker inventory and protective GTT snapshots read-only.',
      ]:[]),...next])].slice(0,10).map(text=><li key={text}>{text}</li>)}</ol></section>
  </div>
  <section className="rt-panel" aria-label="CI diagnostics"><header><h2>CI diagnostics by failure mechanism</h2><span>Provider conclusions are not proof of executed test assertions</span></header>
   <div className="rt-classification">{(Object.keys(FAILURE_LABELS) as Array<keyof typeof FAILURE_LABELS>).map(c=>
    <div key={c}><strong>{failures.filter(f=>f.classification===c).length}</strong><span>{FAILURE_LABELS[c]}</span></div>)}</div>
   {!evidence?<p>Jobs and checks unavailable: no failure or success is inferred.</p>:<>
    {failures.length?<div className="rt-failures">{failures.map((f,i)=><article key={i}>
     <div><strong>{f.name}</strong><span>{f.provider} · {f.outcome}</span></div>
     <small>{FAILURE_LABELS[f.classification]}</small><p>{f.detail}</p>
     {external(f.url)?<a href={f.url!} target="_blank" rel="noopener noreferrer">Original job / provider log</a>:<span>Provider log link unavailable</span>}
    </article>)}</div>:<p>No failed results in the returned evidence. This does not establish complete CI coverage or production readiness.</p>}
    <details><summary>All GitHub Actions workflows and exact jobs ({evidence.workflows.length})</summary>
     {evidence.workflows.map(w=><article key={w.id} className="rt-flow"><strong>{w.name}</strong> · {w.conclusion||w.status} · {w.jobs_complete?'Jobs enumerated':'Jobs incomplete'}
      {external(w.url)&&<a href={w.url!} target="_blank" rel="noopener noreferrer">Workflow</a>}
      {w.jobs.map((j,i)=><div key={i} className="rt-job"><b>{j.name}</b> · {j.conclusion||j.status} · {FAILURE_LABELS[j.classification]} · Runner: {j.runner_name||'Unknown'}
       {j.steps.filter(s=>s.conclusion==='failure'||s.conclusion==='timed_out').map((s,k)=><p key={k}>Failed: {s.name} · {s.conclusion}</p>)}
       {external(j.url)&&<a href={j.url!} target="_blank" rel="noopener noreferrer">Job log</a>}
      </div>)}</article>)}
    </details>
    <details><summary>Required checks and Travis / provider statuses ({evidence.check_runs.length+evidence.commit_statuses.length})</summary>
     <p>Required contexts: {evidence.required_checks===null?'Unknown; GitHub protection access unavailable':evidence.required_checks.length?evidence.required_checks.join(', '):'No branch protection contexts reported; inspect rulesets independently'}</p>
     {[...evidence.check_runs.map(c=>({name:c.name,state:c.conclusion||c.status,url:c.url,classification:c.classification})),...evidence.commit_statuses.map(c=>({name:c.name,state:c.status,url:c.url,classification:c.classification}))].map((c,i)=>
      <p key={i}><b>{c.name}</b> · {c.state} · {FAILURE_LABELS[c.classification||'unclassified']} {external(c.url)&&<a href={c.url!} target="_blank" rel="noopener noreferrer">Provider record</a>}</p>)}
    </details>
   </>}
   <p className="rt-note">Billing, payment and spending-limit classifications require explicit provider diagnostic text. A named failing test step alone is not proof of an application defect; absent runner and missing logs are not labeled application-test failures.</p>
  </section>
  <section className="rt-panel" aria-label="Evidence matrix"><header><h2>Evidence matrix</h2><span>Freshness, exact SHAs, independent verification</span></header>
   <div className="rt-table-wrap"><table><thead><tr><th>Control / acceptance item</th><th>Evidence</th><th>Status</th></tr></thead><tbody>
    {gates.map(g=><tr key={g.id}><td>{g.title}</td><td>{g.reason}</td><td><State value={g.state}/></td></tr>)}
    {EVIDENCE_REQUIREMENTS.map(r=><tr key={r.id}><td><b>{r.priority}</b> · {r.area} · {r.title}</td><td>{r.proof}</td><td><State value="unverified"/></td></tr>)}
   </tbody></table></div>
   <p className="rt-note">Recovery, MFA, broker and security rows stay unverified until dated, immutable and independently checked artifacts are integrated. Historical test counts, checkmarks and narrative claims are not accepted as approval.</p>
  </section>
  <div className="rt-two">
   <section className="rt-panel" aria-label="Release timeline"><header><h2>Release timeline</h2><span>Events versus observations</span></header>
    <ol className="rt-timeline">{timeline.map((event,i)=><li key={i}><time>{date(event.at)}</time><span>{event.description}</span></li>)}</ol></section>
   <section className="rt-panel" aria-label="Changes over time"><header><h2>Change comparison</h2><span>In-memory since page opened</span></header>
    {transitions.length?transitions.map((event,i)=><p key={i}>{date(event.at)} · {event.description}</p>):
     <p>No observed HEAD or CI transitions for this target in this page session. Earlier history is not inferred.</p>}
    <p className="rt-note">History resets on reload and is not an audit log. A new HEAD invalidates old exact-commit test evidence. Changes in build-serving state require separately observed backend and Cloudflare SHAs.</p></section>
  </div>
  <section className="rt-panel" aria-label="Guided validation checklist"><header><h2>Guided validation checklist</h2><span>Operator progress only, never approval</span></header>
   <div className="rt-checklist">{[
    ['head','Re-resolve current main / PR head and confirm evidence SHA equality'],
    ['ci','Inspect each required check, latest job attempt, annotations and provider logs'],
    ['infra','Separate billing, spending-limit, payment, no-runner and environment from test defects'],
    ['compat','Obtain matching frontend/backend publisher proof and release receipt'],
    ['mobile','Validate mobile, SuperTrend, Echo/Space playback, EPG and Safari fullscreen'],
    ['restore','Verify backup manifest, isolated restore, recovery and rollback'],
    ['security','Validate login-only routes, MFA, token scopes, role/workspace isolation'],
    ['sell','Run offline canonical SELL, GTT protection, UNKNOWN and restart-negative tests'],
    ['review','Obtain independent review of exact candidate SHA without overriding branch protection'],
    ['publish','After independent authorization, independently probe served local and Cloudflare SHAs'],
   ].map(([id,label])=><label key={id}><input type="checkbox" checked={!!confirmed[id]}
     onChange={e=>setConfirmed(old=>({...old,[id]:e.target.checked}))}/><span>{label}</span></label>)}</div>
   <p className="rt-note">Checkbox selections are session-only. Neither checked tasks nor dashboard state authorizes merging drafts, publishing a release, changing broker state or live execution.</p>
  </section>
  <footer className="rt-footer">GitHub App server-side read permissions required · Auto-refresh is active only while this page is mounted · No credentials, raw CI logs or broker state are stored by this page · Unavailable evidence fails closed.</footer>
 </main>;
}
