import {useEffect,useMemo,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {type DeliverySnapshot,validDelivery} from './DeliveryFlowView';
import {type PullRequestReport,type ReportPR} from './PullRequestReportPane';
import {RELEASE_DEFAULTS,releaseCommand,safeReleaseBranch,type DeploymentSettings} from './deploymentPlanner';
import './DeploymentConsole.css';

function short(sha:string|null|undefined){return sha?.slice(0,12)||'Unverified';}
function StatusCard({label,value,detail,state}:{label:string;value:string;detail:string;state:'ok'|'warn'|'unknown'}){
 return <div className="deploy-v2-fact" data-state={state} role="listitem">
  <span>{label}</span><strong>{value}</strong><small>{detail}</small>
 </div>;
}
/** A release planner, never a browser-side executor. Source choice is
 * deliberately independent of the selected PR's inspection context. */
export function DeploymentConsole({report,selectedTarget,selectedPr}:{
 report:PullRequestReport|null;selectedTarget:string;selectedPr?:ReportPR;
}){
 const [settings,setSettings]=useState<DeploymentSettings>(RELEASE_DEFAULTS);
 const [copied,setCopied]=useState(false);
 const [advanced,setAdvanced]=useState(false);
 const [copyError,setCopyError]=useState('');
 const evidence=useQuery({queryKey:['sterling-delivery-view'],queryFn:async()=>{
  const value=await api.get<unknown>('/api/v1/ops/delivery-view');
  if(!validDelivery(value))throw new Error('Release observations unavailable');
  return value;
 },retry:false,staleTime:10_000,refetchInterval:15_000,refetchIntervalInBackground:false});
 const runtime:DeliverySnapshot['runtime']|undefined=evidence.data?.runtime;
 const liveCurrent=!!runtime&&Date.now()-Date.parse(runtime.observed_at)<45_000&&!evidence.isError;
 const sites=runtime?.sites||[];
 const common=liveCurrent&&sites.length===3&&sites.every(s=>s.verified&&s.sha&&s.sha===sites[0].sha);
 const published=common?sites[0].sha:null;
 const targetLabel=selectedTarget==='main'?'main HEAD':selectedPr?'PR #'+selectedPr.number:'Unknown PR';
 const prState=selectedTarget==='main'?'Main':!selectedPr?'Not in inventory':
  selectedPr.state==='merged'?'Merged':selectedPr.draft?'Draft':'Open';
 const prCi=selectedPr?.ci.status||'Unknown';
 const sourceSha=selectedTarget==='main'?report?.main_sha:selectedPr?.head_sha;
 const update=(part:Partial<DeploymentSettings>)=>{setSettings(old=>({...old,...part}));setCopied(false);setCopyError('');};
 const plan=useMemo(()=>{
  if(settings.action==='deploy'&&(!report||report.stale||(selectedTarget!=='main'&&!selectedPr)))
   return {command:'',reason:'Refresh the PR inventory before generating a production publication command.'};
  return releaseCommand(settings,selectedPr||null);
 },[settings,selectedPr,selectedTarget,report]);
 useEffect(()=>{setCopied(false);setCopyError('');},[selectedTarget]);
 const copy=async()=>{
  if(plan.reason||!plan.command)return;
  try{
   await navigator.clipboard.writeText(plan.command);
   setCopied(true);setCopyError('');
  }catch{
   setCopyError('Clipboard permission unavailable. Select and copy the command text manually.');
  }
 };
 return <section className="deploy-v2" aria-label="Simple deployment planner">
  <header className="deploy-v2-header">
   <div><span className="deploy-v2-eyebrow">DEPLOYMENT · 3 STEPS</span>
    <h3>Release without the guesswork</h3>
    <p>Choose a PR above, inspect the delivery path, then adjust the operator options below. The browser prepares a command; only the Ubuntu host can deploy it.</p></div>
   <span className="deploy-v2-mode">Frontend-only release</span>
  </header>
  <div className="deploy-v2-facts" role="list" aria-label="Selected PR and release status">
   <StatusCard label="1 · Source" value={targetLabel+' · '+prState} detail={'Source SHA '+short(sourceSha)} state={report&&!report.stale&&(selectedTarget==='main'||selectedPr?.state==='merged')?'ok':'unknown'}/>
   <StatusCard label="2 · CI" value={selectedPr?prCi.replace(/_/g,' '):'See checks above'}
    detail="Provider outcomes are evidence, not proof tests executed" state={selectedPr?.ci.status==='failed'?'warn':'unknown'}/>
   <StatusCard label="3 · Running site" value={published?short(published):'Unverified'}
    detail={published?'Three fresh site identities agree':'Publication must be checked independently'} state={published?'ok':'unknown'}/>
  </div>
  <div className="deploy-v2-grid">
   <section className="deploy-v2-card" aria-label="Release source and action">
    <h4>Release source</h4>
    <label>What should the operator publish?
     <select aria-label="Deployment source" value={settings.source} onChange={e=>update({source:e.target.value as DeploymentSettings['source'],updates:'pinned',expectedSha:''})}>
      <option value="main">Latest main (backend changes still blocked)</option>
      <option value="compatible">Compatible release branch</option>
     </select>
    </label>
    {settings.source==='compatible'&&<label>Approved branch name
     <input aria-label="Compatible release branch" spellCheck={false} value={settings.releaseBranch}
      onChange={e=>update({releaseBranch:e.target.value.trim()})} placeholder="release/my-frontend-only-release"/>
     <small>Enter a branch beginning with release/. Only exact Git commits are built.</small>
    </label>}
    <label>Expected commit SHA (optional)
     <input aria-label="Expected release SHA" spellCheck={false} value={settings.expectedSha}
      onChange={e=>update({expectedSha:e.target.value.toLowerCase().trim()})} placeholder="40-character SHA to freeze the release"/>
    </label>
    <label>Operator action
     <select aria-label="Deployment action" value={settings.action} onChange={e=>update({action:e.target.value as DeploymentSettings['action']})}>
      <option value="plan">Inspect plan (no service changes)</option>
      <option value="deploy">Publish on Ubuntu (requires explicit command execution)</option>
     </select>
    </label>
    {settings.action==='deploy'&&<p className="deploy-v2-notice">This creates a terminal command, not an in-app deployment. The host independently rejects changed backend source, unverified builds, or release rewinds.</p>}
   </section>
   <section className="deploy-v2-card" aria-label="Editable deployment policy">
    <h4>Deployment options</h4>
    <label>GitHub CI evidence
     <select aria-label="CI deployment policy" value={settings.ci} onChange={e=>update({ci:e.target.value as DeploymentSettings['ci']})}>
      <option value="advisory">Advisory (default; don't mislabel as passed)</option>
      <option value="required">Require completed passing GitHub checks</option>
     </select>
    </label>
    <label>Cloudflare identity check
     <select aria-label="Public verification policy" value={settings.publicCheck} onChange={e=>update({publicCheck:e.target.value as DeploymentSettings['publicCheck']})}>
      <option value="best-effort">Best effort; local success may be partial</option>
      <option value="required">Required; report incomplete if unavailable</option>
     </select>
    </label>
    <button type="button" className="deploy-v2-expand" aria-expanded={advanced} onClick={()=>setAdvanced(v=>!v)}>
     {advanced?'Hide advanced options':'Modify additional options'}
    </button>
    {advanced&&<>
     <label>Future updates
      <select aria-label="Automatic update policy" value={settings.updates}
       onChange={e=>update({updates:e.target.value as DeploymentSettings['updates']})}
       disabled={settings.source==='compatible'}>
       <option value="pinned">Pin selected release (default)</option>
       <option value="auto">Follow main automatically</option>
      </select>
     </label>
     <label>Notification policy
      <select aria-label="Deployment notification policy" value={settings.notify}
       onChange={e=>update({notify:e.target.value as DeploymentSettings['notify']})}>
       <option value="on">Use existing publisher notification policy</option>
       <option value="off">No notification requested by operator</option>
      </select>
     </label>
    </>}
    <div className="deploy-v2-invariants"><strong>Always enforced</strong>
     <p>Authenticated operator host · immutable SHA · unchanged broker backend source · compatible API/gateway · build integrity · local identity · backend PID preservation · no force-rewind.</p>
     <small>CI advisory mode does not override GitHub branch protection, administrator permissions, or live-trading approvals.</small>
    </div>
   </section>
  </div>
  {settings.source==='main'&&runtime?.backend_sha&&
   <p className="deploy-v2-hint">Running backend: <code>{short(runtime.backend_sha)}</code>. If main contains newer backend code, select a frontend-only release branch instead of restarting broker services.</p>}
  {settings.source==='compatible'&&!safeReleaseBranch(settings.releaseBranch)&&
   <p role="status" className="deploy-v2-notice">Choose a repository branch beginning with <code>release/</code>.</p>}
  {selectedPr&&selectedPr.state!=='merged'&&<p role="status" className="deploy-v2-notice">
   PR #{selectedPr.number} is not merged. Its visual status is informational; publishing its head is not permitted. Select main for a plan or inspect a separately authorized release branch.
  </p>}
  <div className="deploy-v2-command">
   <div><strong>{settings.action==='plan'?'Preview release plan':'Host publication command'}</strong>
    <span>Run only on the SterlingHQ Ubuntu host after reviewing its effect.</span></div>
   {plan.reason?<p role="alert">{plan.reason}</p>:
    <><pre aria-label="Generated deployment command"><code>{plan.command}</code></pre>
     <button type="button" onClick={()=>void copy()}>{copied?'Copied command':'Copy command'}</button>
     {copyError&&<p role="status">{copyError}</p>}
    </>}
  </div>
 </section>;
}
