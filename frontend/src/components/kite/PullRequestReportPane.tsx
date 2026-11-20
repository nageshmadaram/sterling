/** Live, read-only PR inventory for SterlingHQ only.
 * Never infer test results from a workflow conclusion or treat a draft as
 * approved for merging/deployment. All data is server-fetched and timestamped.
 */
import {useEffect,useMemo,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import './ChangelogPane.css';
import './PullRequestReportPane.css';
import {DeliveryFlowView} from './DeliveryFlowView';
import {ReleaseControlSection} from './ReleaseControlSection';
import {DeploymentConsole} from './DeploymentConsole';

export type ReportCi={
 status:'completed'|'failed'|'in_progress'|'no_runs'|'unavailable'|'incomplete'|'not_checked';
 failed:number|null;in_progress:number|null;total:number|null;
};
export type ReportPR={
 number:number;title:string;draft:boolean;head_sha:string;updated_at:string|null;
 url:string;mergeable:boolean|null;mergeable_state:string;ci:ReportCi;
 /** GitHub PR description in Markdown; rendered verbatim as escaped text. */
 body?:string|null;body_truncated?:boolean;
 /** Explicit source state; merged PRs remain available for changelog history. */
 state?:'open'|'merged';merged_at?:string|null;
};
export type PullRequestReport={
 repository:string;main_sha:string;fetched_at:string;stale:boolean;
 open_count:number;draft_count:number;ci_complete:boolean;
 recent_merged_count?:number|null;merged_history_available?:boolean;
 failed_workflows:number|null;in_progress_workflows:number|null;
 pull_requests:ReportPR[];
};
export const PR_REPO='nageshmadaram/sterling';
export const WORKFLOWS_NOTE='Failed workflow conclusions do not establish that test cases executed or failed.';

export function reportIsValid(value:unknown):value is PullRequestReport {
 if(!value||typeof value!=='object')return false;
 const v=value as Partial<PullRequestReport>;
 return v.repository===PR_REPO&&/^[a-f0-9]{40}$/i.test(String(v.main_sha||''))&&
 typeof v.fetched_at==='string'&&Number.isFinite(Date.parse(v.fetched_at))&&
 typeof v.stale==='boolean'&&Number.isSafeInteger(v.open_count)&&Number(v.open_count)>=0&&
 Number.isSafeInteger(v.draft_count)&&Number(v.draft_count)>=0&&Number(v.draft_count)<=Number(v.open_count)&&
 (v.recent_merged_count===undefined||v.recent_merged_count===null||(Number.isSafeInteger(v.recent_merged_count)&&v.recent_merged_count>=0))&&
 (v.merged_history_available===undefined||typeof v.merged_history_available==='boolean')&&
 typeof v.ci_complete==='boolean'&&
 (v.failed_workflows===null||Number.isSafeInteger(v.failed_workflows))&&
 (v.in_progress_workflows===null||Number.isSafeInteger(v.in_progress_workflows))&&
 Array.isArray(v.pull_requests)&&
 v.pull_requests.filter(p=>p.state!=='merged').length===v.open_count&&
 (v.recent_merged_count===undefined||v.recent_merged_count===null||
  v.pull_requests.filter(p=>p.state==='merged').length===v.recent_merged_count)&&
 v.pull_requests.every(p=>p&&Number.isInteger(p.number)&&p.number>0&&
 (p.state===undefined||p.state==='open'||p.state==='merged')&&
 (p.merged_at===undefined||p.merged_at===null||(typeof p.merged_at==='string'&&Number.isFinite(Date.parse(p.merged_at))))&&
 (p.state!=='merged'||(p.draft===false&&typeof p.merged_at==='string'))&&
 typeof p.title==='string'&&typeof p.draft==='boolean'&&
 (p.body===undefined||p.body===null||(typeof p.body==='string'&&p.body.length<=65_536))&&
 (p.body_truncated===undefined||typeof p.body_truncated==='boolean')&&
 /^https:\/\/github\.com\/nageshmadaram\/sterling\/pull\/[1-9][0-9]*$/.test(p.url)&&
 typeof p.ci?.status==='string'&&
 (p.ci.failed===null||Number.isSafeInteger(p.ci.failed))&&
 (p.ci.in_progress===null||Number.isSafeInteger(p.ci.in_progress)));
}
const count=(number:number|null)=>number===null?'Unavailable':number.toLocaleString();
/** Deep links never make a PR verified. They only select an ID from the
 * server-validated inventory; the stage view independently establishes evidence. */
export function safeReportTarget(value:string|null):string{
 return value && /^[1-9][0-9]{0,8}$/.test(value) ? value : 'main';
}
const readReportTarget=()=>safeReportTarget(new URLSearchParams(window.location.search).get('pr'));
function ciLabel(ci:ReportCi){
 if(ci.status==='unavailable'||ci.status==='incomplete'||ci.status==='not_checked')return 'CI unavailable';
 const parts:string[]=[];
 if(ci.failed)parts.push(ci.failed+' failed');
 if(ci.in_progress)parts.push(ci.in_progress+' running/queued');
 if(parts.length)return parts.join(' · ');
 if(ci.status==='no_runs')return 'No workflows found';
 return ci.total===null?'CI unknown':ci.total+' workflows · no recorded failures';
}
function mergeStatus(p:ReportPR){
 if(p.mergeable===false&&p.mergeable_state==='dirty')return 'Conflicts';
 if(p.mergeable===false)return 'Merge blocked';
 if(p.mergeable===true&&p.mergeable_state==='clean')return 'Mergeable';
 if(p.mergeable===true&&p.mergeable_state==='behind')return 'Behind main';
 return 'Mergeability unknown';
}
export function PullRequestReportPane({compact=false}:{compact?:boolean}={}){
 const [filter,setFilter]=useState<'all'|'open'|'merged'|'draft'|'failed'|'active'>('all');
 const [search,setSearch]=useState('');
 const [checksOpen,setChecksOpen]=useState(false);
 const [operatorOpen,setOperatorOpen]=useState(false);
 const [selectedTarget,setSelectedTarget]=useState(readReportTarget);
 const chooseTarget=(value:string)=>{
  const next=value==='main'?'main':safeReportTarget(value);
  setSelectedTarget(next);
  const url=new URL(window.location.href);
  if(next==='main')url.searchParams.delete('pr');else url.searchParams.set('pr',next);
  window.history.replaceState(window.history.state,'',url);
 };
 useEffect(()=>{
  const sync=()=>setSelectedTarget(readReportTarget());
  window.addEventListener('popstate',sync);
  return()=>window.removeEventListener('popstate',sync);
 },[]);
 const query=useQuery({
  queryKey:['sterling-pr-report'],
  queryFn:async()=>{
   const response=await api.get<unknown>('/api/v1/ops/pull-request-report');
   if(!reportIsValid(response))throw new Error('Invalid PR report response');
   return response;
  },
  retry:false,
  staleTime:90_000,
  refetchInterval:60_000,
  refetchIntervalInBackground:false,
  refetchOnWindowFocus:true,
 });
 const denied=[401,403].includes((query.error as Error&{status?:number}|null)?.status||0);
 const data=denied?undefined:query.data;
 const prs=useMemo(()=>data?.pull_requests.filter(p=>{
  if(filter==='open'&&p.state==='merged')return false;
  if(filter==='merged'&&p.state!=='merged')return false;
  if(filter==='draft'&&(!p.draft||p.state==='merged'))return false;
  if(filter==='failed'&&!(p.ci.failed!==null&&p.ci.failed>0))return false;
  if(filter==='active'&&!(p.ci.in_progress!==null&&p.ci.in_progress>0))return false;
  return (p.title+' #'+p.number+' '+(p.body||'')).toLocaleLowerCase().includes(search.trim().toLocaleLowerCase());
 })??[],[data,filter,search]);
 const selectedPr=data?.pull_requests.find(pr=>String(pr.number)===selectedTarget);
 const fetchedAt=data?.fetched_at&&Number.isFinite(Date.parse(data.fetched_at))
  ?new Date(data.fetched_at).toLocaleString():null;
 return <section className="sterling-release-center sterling-pr-report kite-settings-hub" aria-label="SterlingHQ Pull Request Report">
  <div className="release-container">
   <header className="release-hero">
    <div className="release-eyebrow" style={{textTransform:"none"}}><span className="release-live-dot" /> SterlingHQ Release Center</div>
    <div className="release-hero-title">
     <div>
      <h2>{compact?'Pull requests':'Pull Request Report'}</h2>
      <p>Select a PR to review its status. Release actions are available below when you need them.</p>
     </div>
     <div className="release-version"><small>REPOSITORY</small><strong>sterling</strong>
      <span><a href="https://github.com/nageshmadaram/sterling/pulls" target="_blank" rel="noopener noreferrer">View GitHub pull requests</a></span>
     </div>
    </div>
    <div className="release-hero-footer">
     <span><strong>Repository</strong> {PR_REPO}</span>
     {data&&<span><strong>main</strong> <code title={data.main_sha}>{data.main_sha.slice(0,12)}</code></span>}
     <span><strong>Checked</strong> {fetchedAt||'Not yet available'}{data?.stale?' · stale snapshot':''}</span>
    </div>
   </header>
   <div className="pr-report-target" aria-label="Choose a PR to visualize">
    <label htmlFor="sterling-pr-visualization">Visualize a pull request
     <select id="sterling-pr-visualization" aria-label="Select PR to visualize" value={selectedTarget} onChange={event=>chooseTarget(event.target.value)}>
      <option value="main">main · Latest branch</option>
      {(data?.pull_requests||[]).map(pr=><option key={pr.number} value={String(pr.number)}>#{pr.number} · {pr.state==='merged'?'Merged':pr.draft?'Draft':'Open'} · {pr.title}</option>)}
      {selectedTarget!=='main'&&!selectedPr&&<option value={selectedTarget}>#{selectedTarget} · Not in current report</option>}
     </select>
    </label>
    <p role="status">{selectedTarget==='main'?'Tracing the latest main commit; this is not production deployment evidence.':selectedPr?`Tracing PR #${selectedPr.number} · ${selectedPr.draft?'Draft':selectedPr.state==='merged'?'Merged':'Open'} · ${selectedPr.head_sha.slice(0,12)}`:'The selected PR is absent from the latest report; its stages remain unverified.'} {!data&&'PR inventory is unavailable until the server returns a valid report.'}</p>
   </div>
   {compact?<><details className="releases-home__details" onToggle={event=>setChecksOpen(event.currentTarget.open)}><summary>Detailed PR checks and evidence</summary>
    {checksOpen&&<><DeliveryFlowView selectedTarget={selectedTarget} onSelectTarget={chooseTarget} showConnection={false}/>
    <ReleaseControlSection report={data||null} reportStale={!!data?.stale||query.isError} selectedTarget={selectedTarget} onSelectTarget={chooseTarget}/></>}
   </details><details className="releases-home__details" onToggle={event=>setOperatorOpen(event.currentTarget.open)}><summary>Prepare a deployment command</summary>
    {operatorOpen&&<DeploymentConsole report={data||null} selectedTarget={selectedTarget} selectedPr={selectedPr}/>}
   </details></> : <>
    <DeliveryFlowView selectedTarget={selectedTarget} onSelectTarget={chooseTarget}/>
    <DeploymentConsole report={data||null} selectedTarget={selectedTarget} selectedPr={selectedPr}/>
    <ReleaseControlSection report={data||null} reportStale={!!data?.stale||query.isError} selectedTarget={selectedTarget} onSelectTarget={chooseTarget}/>
   </>}
   {query.isLoading&&!data&&<div role="status" className="release-message">Loading GitHub pull requests…</div>}
   {query.isError&&!data&&<div role="alert" className="release-message">
    Live PR report unavailable. No zero counts are inferred.
    <button type="button" onClick={()=>void query.refetch()}>Retry</button>
   </div>}
   {data&&<>
    {data.stale&&<div role="alert" className="release-history-notice">GitHub is unavailable. Showing the last verified snapshot from {fetchedAt||'an earlier fetch'}; statuses may have changed.</div>}
    {query.isError&&<div role="alert" className="release-history-notice">Refresh failed. Last successfully retrieved report remains visible.</div>}
    <div className="pr-report-stats" aria-label="Pull request totals">
     <div className="pr-report-stat"><strong>{count(data.open_count)}</strong><span>Open PRs</span></div>
     <div className="pr-report-stat"><strong>{data.recent_merged_count===undefined||data.recent_merged_count===null?'Unavailable':count(data.recent_merged_count)}</strong><span>Recent merged PRs</span></div>
     <div className="pr-report-stat"><strong>{count(data.draft_count)}</strong><span>Draft / Pending</span></div>
     <div className="pr-report-stat"><strong>{data.ci_complete?count(data.failed_workflows):'Unavailable'}</strong><span>Failed workflows</span></div>
     <div className="pr-report-stat"><strong>{data.ci_complete?count(data.in_progress_workflows):'Unavailable'}</strong><span>Running / Queued</span></div>
    </div>
    <p className="pr-report-explain">{WORKFLOWS_NOTE} {data.ci_complete?'All listed PRs have workflow summaries.':'One or more OPEN PR workflow summaries could not be checked; aggregate CI counts are withheld.'} Mergeability reflects GitHub's verified PR detail; unknown values are not guessed.</p>
    <div className="pr-report-tools">
     <label>Filter
      <select aria-label="Filter pull requests" value={filter} onChange={e=>setFilter(e.target.value as typeof filter)}>
       <option value="all">Open + recent merged</option><option value="open">Open</option><option value="merged">Recently merged</option><option value="draft">Draft</option><option value="failed">Failed workflows</option><option value="active">In progress / queued</option>
      </select>
     </label>
     <label className="pr-report-search">Search
      <input type="search" aria-label="Search pull requests" value={search} onChange={e=>setSearch(e.target.value)} placeholder="PR number or description" />
     </label>
     <button type="button" disabled={query.isFetching} onClick={()=>void query.refetch()}>{query.isFetching?'Checking…':'Refresh report'}</button>
    </div>
    {prs.length?
     <div className="pr-report-table-wrap"><table className="pr-report-table">
      <thead><tr><th scope="col">PR</th><th scope="col">Description</th><th scope="col">GitHub status</th><th scope="col">CI</th></tr></thead>
      <tbody>{prs.map(p=><tr key={p.number}>
       <td data-label="PR"><a href={p.url} target="_blank" rel="noopener noreferrer" aria-label={'Open PR #'+p.number+' on GitHub'}>#{p.number}</a></td>
       <td data-label="Description"><div className="pr-report-description">{p.title}</div>
        {p.body&&<details className="pr-report-changelog">
          <summary>Full PR changelog</summary>
          <div className="pr-report-changelog__intro">GitHub PR description · {p.state==='merged'?'merged into source; production deployment must be verified separately':'proposed changes, not proof of deployment'}</div>
          {p.body_truncated&&<p role="status" className="pr-report-changelog__warning">The GitHub description exceeded the display limit. Open the linked PR to read the remaining text.</p>}
          <pre className="pr-report-changelog__body">{p.body}</pre>
        </details>}
        {!p.body&&<span className="pr-report-secondary">No PR description available in this snapshot</span>}
       </td>
       <td data-label="GitHub status"><span className="pr-report-tag">{p.state==='merged'?'Merged':p.draft?'Draft':'Open'}</span><span className="pr-report-secondary">{p.state==='merged'?'Merged into GitHub source · deployment unverified':'Unmerged · '+mergeStatus(p)}</span></td>
       <td data-label="CI"><span className={p.ci.failed?'pr-report-failed':''}>{p.state==='merged'?'Not checked here':ciLabel(p.ci)}</span></td>
      </tr>)}</tbody>
     </table></div>
     :<div className="release-message" role="status">{data.open_count===0&&!data.recent_merged_count?'No PRs are available in the selected report window.':'No pull requests match the selected filters.'}</div>}
    <p className="release-disclaimer">Read-only report for {PR_REPO}. Connected GitHub snapshots are cached up to 60 seconds; the GitHub public-API fallback can be up to 30 minutes old. Workflow conclusions are not a substitute for executed test evidence or authorization to trade or deploy.</p>
   </>}
  </div>
 </section>;
}
