import {useEffect,useMemo,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {type DeliverySnapshot,validDelivery} from './DeliveryFlowView';
import {type PullRequestReport} from './PullRequestReportPane';
import {type ReleaseEvidence,type ReleaseState,releaseEvidenceValid,releaseGates,nextSafeActions,releaseSnapshotStale,shortSha} from './releaseControlModel';
import './ReleaseControlSection.css';

const date=(value:string|null|undefined)=>value&&Number.isFinite(Date.parse(value))?new Date(value).toLocaleString():'Not observed';
const validLink=(value:string|null|undefined)=>{
 if(!value)return false;
 try{const u=new URL(value);return u.protocol==='https:'&&['github.com','app.travis-ci.com'].includes(u.hostname)&&!u.username&&!u.password&&!u.search&&!u.hash&&!u.port;}catch{return false;}
};
const validOrigin=(value:string|null|undefined)=>{
 if(!value)return false;
 try{
  const u=new URL(value);
  return !u.username&&!u.password&&!u.search&&!u.hash&&u.pathname==='/'&&(
   u.protocol==='https:'&&(/^[a-z0-9-]+\.trycloudflare\.com$/.test(u.hostname)||u.hostname==='www.sterlinghq.me')&&!u.port||
   u.protocol==='http:'&&u.hostname==='127.0.0.1'&&['5174','5180'].includes(u.port));
 }catch{return false;}
};
function State({state}:{state:ReleaseState}){return <span className="release-control-state" data-state={state}>{state}</span>;}
function EvidenceLink({url,children}:{url:string|null|undefined;children:string}){
 return validLink(url)?<a target="_blank" rel="noopener noreferrer" href={url!}>{children}</a>:<span>Link unavailable</span>;
}
const checkItems=[
 ['source','I inspected the currently resolved exact head SHA.'],
 ['ci','I reviewed executed jobs and failure logs, not only workflow conclusions.'],
 ['policy','I checked branch protection and active repository rules.'],
 ['compat','I obtained exact frontend/backend publisher compatibility evidence.'],
 ['mobile','I checked phone layout, SuperTrend signal cards and keyboard/focus behavior.'],
 ['media','I verified Echo radio and Space TV playback, controls and cleanup.'],
 ['backup','I attached a dated backup and an isolated restore-test result.'],
 ['review','An independent reviewer inspected the exact source and safety evidence.'],
 ['publish','I independently checked each served build after authorized publication.'],
] as const;

export function ReleaseControlSection({report,reportStale,selectedTarget,onSelectTarget}:{report:PullRequestReport|null;reportStale:boolean;selectedTarget?:string;onSelectTarget?:(value:string)=>void}){
 const client=useQueryClient();
 const [internalSelection,setInternalSelection]=useState('main');
 const selection=selectedTarget===undefined?internalSelection:selectedTarget==='main'?'main':'pr:'+selectedTarget;
 const setSelection=(value:string)=>{if(onSelectTarget)onSelectTarget(value==='main'?'main':value.slice(3));else setInternalSelection(value);};
 const [manualPr,setManualPr]=useState('');
 const [recorded,setRecorded]=useState<Record<string,boolean>>({});
 const [showAllChecks,setShowAllChecks]=useState(false);
 const prMatch=/^pr:([1-9]\d{0,9})$/.exec(selection);
 const prNumber=prMatch?Number(prMatch[1]):null;
 const delivery=useQuery({queryKey:['sterling-delivery-view'],queryFn:async()=>{
  const value=await api.get<unknown>('/api/v1/ops/delivery-view');
  if(!validDelivery(value))throw new Error('Delivery observation unavailable');
  return value;
 },staleTime:10_000,refetchInterval:15_000,refetchIntervalInBackground:false,retry:false});
 const result=useQuery({queryKey:['sterling-release-control',selection],queryFn:async()=>{
  const value=await api.get<unknown>('/api/v1/ops/release-control'+(prNumber===null?'':'?pr_number='+prNumber));
  if(!releaseEvidenceValid(value)||value.target!==selection)throw new Error('Incomplete release-control evidence');
  return value;
 },enabled:selection==='main'||prNumber!==null,staleTime:45_000,refetchInterval:60_000,
  refetchIntervalInBackground:false,refetchOnWindowFocus:true,retry:false});
 const evidence=result.data||null,observations=delivery.data||null;
 const inventoryPr=report?.pull_requests.find(p=>p.number===prNumber);
 const recent=observations?.github?.recent||[];
 const expected=selection==='main'?report?.main_sha:
  inventoryPr?.head_sha||recent.find(p=>p.number===prNumber)?.head_sha;
 const stale=!!evidence&&releaseSnapshotStale(evidence,Date.now(),expected,
  reportStale||!!observations?.github?.stale||result.isError);
 const gates=releaseGates(evidence,delivery.isError?null:observations,expected,
  reportStale||!!observations?.github?.stale||result.isError);
 const actions=nextSafeActions(gates,evidence);
 const blockers=gates.filter(g=>g.state!=='verified');
 const titles=new Map<number,string>();
 for(const p of report?.pull_requests||[])titles.set(p.number,p.title);
 for(const p of recent)if(!titles.has(p.number))titles.set(p.number,p.title);
 const options=Array.from(titles.entries()).sort((a,b)=>b[0]-a[0]);
 const checkRows=useMemo(()=>{
  if(!evidence)return [];
  return [
    ...evidence.check_runs.map(c=>({name:c.name,status:c.status,conclusion:c.conclusion,url:c.url,source:'check run' as const,
      annotations:c.annotations,title:c.title,summary:c.summary,description:''})),
    ...evidence.commit_statuses.map(c=>({name:c.name,status:c.status,conclusion:c.status,url:c.url,source:'commit status' as const,
      annotations:[],title:'',summary:'',description:c.description})),
  ];
 },[evidence]);
 const timeline=useMemo(()=>{
  const lines:{when:string;label:string;detail:string}[]=[];
  if(evidence){
   if(evidence.pr?.updated_at)lines.push({when:evidence.pr.updated_at,label:'PR changed',detail:'GitHub updated_at; not approval'});
   if(evidence.pr?.merged_at)lines.push({when:evidence.pr.merged_at,label:'Source merged',detail:'GitHub merge event; no deployment inferred'});
   for(const flow of evidence.workflows.slice(0,8)){
    if(flow.created_at)lines.push({when:flow.created_at,label:'Workflow created',detail:flow.name});
    if(flow.updated_at)lines.push({when:flow.updated_at,label:'Workflow updated',detail:flow.name+' · '+(flow.conclusion||flow.status)});
   }
   lines.push({when:evidence.fetched_at,label:'GitHub evidence observed',detail:shortSha(evidence.head_sha)});
  }
  if(observations?.runtime.observed_at)lines.push({when:observations.runtime.observed_at,label:'Runtime probed',detail:'Observed build IDs; no deployment event inferred'});
  return lines.filter(i=>Number.isFinite(Date.parse(i.when))).sort((a,b)=>Date.parse(b.when)-Date.parse(a.when)).slice(0,12);
 },[evidence,observations]);
 useEffect(()=>{setRecorded({});},[selection,evidence?.head_sha]);
 const inspect=()=>{const value=Number(manualPr);if(Number.isSafeInteger(value)&&value>0&&value<=1_000_000_000){setSelection('pr:'+value);setManualPr('');}};
 const refresh=()=>{void client.invalidateQueries({queryKey:['sterling-pr-report']});void client.invalidateQueries({queryKey:['sterling-delivery-view']});void client.invalidateQueries({queryKey:['sterling-release-control',selection]});};
 const rowStatus=(value:string|null)=>value||'unknown';
 return <section className="release-control" aria-label="Release control and validation">
  <header className="release-control-heading">
   <div><span className="release-control-overline">RELEASE OPERATIONS · READ-ONLY EVIDENCE</span>
    <h3>CI checks and merge readiness</h3>
    <p>Reuse the PR report and delivery flow above. Validate each current source, job, safety gate and served origin before a separate release decision.</p></div>
   <div className="release-control-tools">
    {selectedTarget===undefined&&<label>Inspect target<select aria-label="Release control target" value={selection} onChange={e=>setSelection(e.target.value)}>
     <option value="main">main · current HEAD</option>
     {options.map(([number,title])=><option key={number} value={'pr:'+number}>#{number} · {title.slice(0,50)}</option>)}
     {prNumber!==null&&!titles.has(prNumber)&&<option value={selection}>#{prNumber} · selected</option>}
    </select></label>}
    <div className="release-control-manual"><label>PR number<input aria-label="PR number to inspect" inputMode="numeric" pattern="[0-9]*" value={manualPr} onChange={e=>setManualPr(e.target.value)} placeholder="e.g. 555"/></label>
     <button type="button" onClick={inspect} disabled={!/^[1-9]\d{0,9}$/.test(manualPr)||Number(manualPr)>1_000_000_000}>Inspect</button></div>
    <button type="button" onClick={refresh} disabled={result.isFetching||delivery.isFetching}>{result.isFetching?'Refreshing…':'Refresh evidence'}</button>
   </div>
  </header>
  <p className="release-control-safety" role="status"><strong>LIVE EXECUTION: NO-GO</strong> · Draft PRs remain unmerged · SHADOW and fail-closed broker gates unchanged · No dashboard state authorizes deployment or production trading.</p>
  {!evidence&&<div className="release-control-empty" role={result.isError?'alert':'status'}>
   {result.isError?'Release evidence endpoint unavailable on this backend or GitHub cannot be inspected. No CI, approval or deployment state is inferred.':'Resolving current head and workflow/job evidence…'}
  </div>}
  {evidence&&<>
   <div className="release-control-identity" aria-label="Source identity">
    <div><small>Selected</small><strong>{evidence.target}</strong><code title={evidence.head_sha}>{evidence.head_sha}</code></div>
    <div><small>main HEAD</small><code title={evidence.main_sha}>{evidence.main_sha}</code></div>
    <div><small>Evidence captured</small><strong>{date(evidence.fetched_at)}</strong><State state={stale?'stale':'verified'}/></div>
    <div><small>PR lifecycle</small><strong>{evidence.pr?(evidence.pr.draft?'DRAFT · DO NOT MERGE':evidence.pr.merged?'Merged source only':evidence.pr.state):'Main branch'}</strong></div>
   </div>
   {!evidence.complete&&<p className="release-control-warning" role="status">Partial provider coverage: some workflow jobs, check runs, or statuses could not be enumerated. Missing data is not passing evidence.</p>}
   {(stale||delivery.isError)&&<p className="release-control-warning" role="alert">{stale?'Source evidence is stale or mismatches the existing PR inventory. Refresh before decisions. ':' '} {delivery.isError?'Runtime observation unavailable; publication and compatibility cannot be verified.':''}</p>}
  </>}
  <div className="release-control-grid">
   <section className="release-control-panel" aria-label="Release blockers">
    <header><h4>Blocker board</h4><span>{blockers.length} outstanding / unknown</span></header>
    <div className="release-control-blockers">{blockers.map(g=><article key={g.id}><div><strong>{g.title}</strong><State state={g.state}/></div><p>{g.reason}</p></article>)}</div>
   </section>
   <section className="release-control-panel" aria-label="Next safe actions">
    <header><h4>Smallest-safe next actions</h4><span>Priority order</span></header>
    <ol className="release-control-actions">{actions.map((action,i)=><li key={action}><span>{i+1}</span>{action}</li>)}</ol>
   </section>
  </div>
  <section className="release-control-panel" aria-label="Workflow and job diagnostics">
   <header><h4>CI workflows, jobs and failure evidence</h4><span>Scoped to exact inspected head; Travis job logs require provider access</span></header>
   {!evidence||!evidence.workflows.length?<p className="release-control-empty">No complete GitHub Actions workflow records for this target. Do not infer successful tests.</p>:
    <div className="release-control-workflows">{evidence.workflows.map((flow,i)=><details key={flow.id||i}>
     <summary><strong>{flow.name||'Unnamed workflow'}</strong><span>{rowStatus(flow.conclusion||flow.status)}</span>
      <span>{flow.jobs.length} jobs {flow.jobs_complete?'':'· incomplete'}</span></summary>
     <p>Observed {date(flow.updated_at)} · Classification: {flow.classification}</p>
     <EvidenceLink url={flow.url}>Open original workflow / logs</EvidenceLink>
     {flow.jobs.length===0&&<p>Runner/job evidence absent. This alone does not prove an infrastructure cause.</p>}
     {flow.jobs.map((job,j)=><article className="release-control-job" key={j}>
      <div><strong>{job.name}</strong><span>{job.conclusion||job.status}</span><span>{job.classification}</span></div>
      <p>Runner: {job.runner_name||'Not reported'} · Started {date(job.started_at)} · Completed {date(job.completed_at)}</p>
      {job.steps.length===0&&<p className="release-control-failure">No executed steps reported for this job. Runner/startup status and application failure cause remain unverified.</p>}
      {job.steps.filter(s=>s.conclusion==='failure'||s.conclusion==='timed_out').map((step,k)=>
       <p key={k} className="release-control-failure">Failed step: <strong>{step.name}</strong> · {step.conclusion}</p>)}
      <details><summary>All reported steps ({job.steps.length})</summary><ul>{job.steps.map((step,k)=><li key={k}>{step.name} · {step.conclusion||step.status}</li>)}</ul></details>
      <EvidenceLink url={job.url}>Inspect exact job log</EvidenceLink>
     </article>)}
    </details>)}</div>}
   <details className="release-control-checkruns">
    <summary>Commit checks and provider statuses ({checkRows.length})</summary>
    {evidence&&<p>Known branch-protection / ruleset contexts: {evidence.required_checks===null?'unknown / policy not accessible':evidence.required_checks.length?evidence.required_checks.join(', '):'none reported by branch protection; rulesets remain unverified'}</p>}
    {checkRows.map((check,i)=><article key={i}><strong>{check.name}</strong> · {check.source} · {check.conclusion||check.status} · <EvidenceLink url={check.url}>Provider evidence</EvidenceLink>
     {check.annotations.map((a,j)=>
      <p key={j} className="release-control-failure">{a.path}{a.line?':'+a.line:''} · {a.message}</p>)}
     {!!check.summary&&<p>{check.title}: {check.summary}</p>}
     {!!check.description&&<p>{check.description}</p>}
    </article>)}
   </details>
   <p className="release-control-caption">Classification is conservative: startup/runner failures are distinct from executed failing test steps; everything else remains unclassified until original logs establish the cause.</p>
  </section>
  <section className="release-control-panel" aria-label="Release evidence matrix">
   <header><h4>Evidence matrix</h4><span>Verified ≠ approved</span></header>
   <div className="release-control-matrix-wrap"><table><thead><tr><th scope="col">Gate</th><th scope="col">Evidence state</th><th scope="col">Authoritative source</th><th scope="col">Reason / missing proof</th></tr></thead>
    <tbody>{gates.map(g=><tr key={g.id}><th scope="row">{g.title}</th><td><State state={g.state}/></td><td>{g.source}</td><td>{g.reason}</td></tr>)}</tbody>
   </table></div>
   {observations?.runtime&&<div className="release-control-sites"><strong>Independent origin probes</strong>
    {observations.runtime.sites.map(site=><div key={site.id}><span>{site.id}</span><code>{shortSha(site.sha)}</code><span>{site.verified&&!stale&&!delivery.isError?'Observed build identity':'Unverified / stale'}</span>
     {validOrigin(site.url)?<a href={site.url!} target="_blank" rel="noopener noreferrer">Open origin</a>:<span>{site.url?'Origin link not allowlisted':'URL unavailable'}</span>}</div>)}
    <p>Backend {shortSha(observations.runtime.backend_sha)} · compatibility {observations.runtime.compatibility_proof?'record supplied; exact match evaluated above':'not proven'} · no automatic rollout implied.</p>
   </div>}
  </section>
  <div className="release-control-grid">
   <section className="release-control-panel" aria-label="Guided validation checklist">
    <header><h4>Guided validation checklist</h4><span>Local notes, not approvals</span></header>
    <p>Use these to record personal review progress. Checking a box does not change verified states, publish a build, or authorize a merge.</p>
    <div className="release-control-checklist">{checkItems.map(([id,label])=><label key={id}><input type="checkbox" checked={!!recorded[id]} onChange={e=>setRecorded(v=>({...v,[id]:e.target.checked}))}/><span>{label}</span></label>)}</div>
    <p>{Object.values(recorded).filter(Boolean).length} / {checkItems.length} noted on this page only. Selecting another SHA clears these notes; refreshing the same SHA retains them.</p>
   </section>
   <section className="release-control-panel" aria-label="Release timeline">
    <header><h4>Release timeline</h4><button type="button" onClick={()=>setShowAllChecks(v=>!v)}>{showAllChecks?'Condense':'Show detail'}</button></header>
    <ol className="release-control-timeline">{timeline.slice(0,showAllChecks?12:6).map((item,i)=>
     <li key={item.label+item.when+i}><time dateTime={item.when}>{date(item.when)}</time><strong>{item.label}</strong><p>{item.detail}</p></li>)}</ol>
    {timeline.length===0&&<p>Event times unavailable; no delivery timeline is inferred.</p>}
    <p>Events are provider updates and observation times, not proof that a deployment command completed.</p>
   </section>
  </div>
  <footer className="release-control-footer">
   <strong>Release decision remains external to this dashboard.</strong>
   Source merges use the existing administrator-only SHA-pinned PR flow. Runtime publication requires fresh compatibility and served-build checks; production and live broker execution require independent authorization not available here.
  </footer>
 </section>;
}
