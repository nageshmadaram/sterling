/** A verified release reconciliation surface, not a second deployment engine. */
import { useCallback, useEffect, useState } from 'react';
import { api } from '../../utils/api';
import './ReleaseControlPanel.css';

type ReleaseState = 'consistent' | 'behind' | 'blocked' | 'unverified';
type Status = {
  observed_at_ms: number;
  status_age_ms: number | null;
  github_main_sha: string | null;
  github_checked_at_ms: number | null;
  fetched_main_sha: string | null;
  published_frontend_sha: string | null;
  public_frontend_sha: string | null;
  running_backend_sha: string | null;
  manager_running: boolean;
  manager_fresh: boolean;
  manager_tracks_main: boolean;
  backend_ready: boolean | null;
  gateway_running: boolean | null;
  public_verified: boolean | null;
  public_url: string | null;
  backend_ui_skew: string;
  failure_code: string | null;
  release_state: ReleaseState;
  guidance: string;
  refresh_allowed: boolean;
  refresh_request_at_ms: number | null;
  refresh_consumed_at_ms: number | null;
  refresh_checked_at_ms: number | null;
  refresh_phase: 'not_requested'|'queued'|'processing'|'checked'|'blocked'|'unverified';
  refresh_effect: 'request_only';
  backend_restart_available: false;
  broker_live_execution_changed: false;
};

type RefreshReceipt = {accepted:boolean;requested_at_ms:number;outcome:'queued_not_deployed';message:string};
const short=(sha:string|null)=>sha?sha.slice(0,12):'Unknown';
const gitLink=(sha:string)=>`https://github.com/nageshmadaram/sterling/commit/${encodeURIComponent(sha)}`;
const timestamp=(value:number|null)=>value?new Date(value).toLocaleString():'Not verified';
function StatusLine({label,sha}:{label:string;sha:string|null}){
  return <div className="release-control__row"><dt>{label}</dt><dd>{sha?<a href={gitLink(sha)} target="_blank" rel="noopener noreferrer"><code>{short(sha)}</code></a>:<span>Not verified</span>}</dd></div>;
}

export function ReleaseControlPanel({inAdministration=false}:{inAdministration?:boolean}){
  const [data,setData]=useState<Status|null>(null);
  const [permitted,setPermitted]=useState(inAdministration);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const reload=useCallback(async()=>{
    try{
      const current=await api.get<Status>('/api/v1/deployment/control/status');
      if(!['consistent','behind','blocked','unverified'].includes(current.release_state))throw Error('Invalid release evidence');
      setData(current);setPermitted(true);setError('');
    }catch(e){
      const message=e instanceof Error?e.message:'Release status unavailable.';
      if(/\b403\b|forbidden|not enabled|not permitted|denied/i.test(message)&&!inAdministration){setPermitted(false);setData(null);}
      else{setPermitted(true);setError('Could not verify the deployment state. Retry or ask your administrator.');}
    }finally{setLoading(false);}
  },[inAdministration]);
  useEffect(()=>{void reload();const timer=setInterval(()=>void reload(),20000);return ()=>clearInterval(timer);},[reload]);
  async function requestRefresh(){
    if(!data?.refresh_allowed||busy)return;
    setBusy(true);setNotice('');setError('');
    try{
      const receipt=await api.post<RefreshReceipt>('/api/v1/deployment/control/refresh',{});
      if(!receipt.accepted||receipt.outcome!=='queued_not_deployed')throw Error('Refresh not accepted');
      setNotice('Fetch requested. Publication is not confirmed. Check the SHAs again after the manager processes it.');
      await reload();
    }catch(e){
      setError(e instanceof Error?`Refresh not confirmed: ${e.message}`:'Refresh request failed. No deployment is confirmed.');
    }finally{setBusy(false);}
  }
  if(!permitted&&!inAdministration)return null;
  const sourceBehind=!!(data?.github_main_sha&&data.fetched_main_sha&&data.github_main_sha!==data.fetched_main_sha);
  const publicationBehind=!!(data?.fetched_main_sha&&data.published_frontend_sha&&data.fetched_main_sha!==data.published_frontend_sha);
  const publicMismatch=!!(data?.public_frontend_sha&&data.published_frontend_sha&&data.public_frontend_sha!==data.published_frontend_sha);
  return <section className="release-control" aria-label="Release Control">
    <header className="release-control__head"><div>
      <h3>Release Control</h3>
      <p>GitHub source, local fetch, published frontend and running backend are independently verified.</p>
    </div><button type="button" className="bac-btn" onClick={()=>void reload()} disabled={busy}>{loading?'Checking…':'Check status'}</button></header>
    {loading&&!data&&<p role="status">Checking release identities…</p>}
    {data&&<>
      <div className="release-control__verdict" data-state={data.release_state} role="status">
        <strong>{data.release_state==='consistent'?'Public frontend matches GitHub main':data.release_state==='behind'?'An update is pending':data.release_state==='blocked'?'Release publication is blocked':'Release not fully verified'}</strong>
        <p>{data.guidance}</p>
      </div>
      <dl className="release-control__grid">
        <StatusLine label="GitHub main" sha={data.github_main_sha}/>
        <StatusLine label="Fetched origin/main" sha={data.fetched_main_sha}/>
        <StatusLine label="Published frontend" sha={data.published_frontend_sha}/>
        <StatusLine label="Public Cloudflare frontend" sha={data.public_frontend_sha}/>
        <StatusLine label="Running backend" sha={data.running_backend_sha}/>
      </dl>
      <div className="release-control__checks">
        <span>Manager: <b>{data.manager_fresh?'Verified':'Unverified'}</b></span>
        <span>Backend: <b>{data.backend_ready===true?'Ready':data.backend_ready===false?'Not ready':'Unknown'}</b></span>
        <span>Cloudflare: <b>{data.public_verified===true?'Verified':data.public_verified===false?'Not verified':'Unknown'}</b></span>
        <span>Frontend/backend: <b>{data.backend_ui_skew.replaceAll('_',' ')}</b></span>
      </div>
      {(sourceBehind||publicationBehind||publicMismatch)&&<div className="release-control__issues" role="status">
        {sourceBehind&&<p>GitHub has a commit not yet reflected in this manager's fetched main.</p>}
        {publicationBehind&&<p>The fetched commit has not been published; compatibility or build checks may be blocking it.</p>}
        {publicMismatch&&<p>The public frontend does not match the published release.</p>}
      </div>}
      {data.failure_code&&<p role="status">Last release failure code: <code>{data.failure_code}</code></p>}
      <p className="release-control__observation">GitHub checked {timestamp(data.github_checked_at_ms)} · Observed {timestamp(data.observed_at_ms)} · Manager status age {data.status_age_ms===null?'unknown':Math.round(data.status_age_ms/1000)+'s'} · Requested {timestamp(data.refresh_request_at_ms)} · Fetch phase {(typeof data.refresh_phase==='string'?data.refresh_phase:'unverified').replaceAll('_',' ')}</p>
      <div className="release-control__actions">
        {data.refresh_allowed&&<button type="button" className="bac-btn bac-btn-primary" onClick={()=>void requestRefresh()} disabled={busy}>{busy?'Requesting…':'Fetch latest safely'}</button>}
        {!data.refresh_allowed&&<p>Safe fetch is unavailable for this account or the verified manager is not tracking main.</p>}
        <a href="https://github.com/nageshmadaram/sterling/pulls" target="_blank" rel="noopener noreferrer">Review merged and pending PRs</a>
      </div>
      <p className="release-control__boundary">A fetch request does not restart the backend, bypass CI, override frontend/backend compatibility, authorize trading or prove deployment. Backend upgrades require an independently controlled host-side release.</p>
      {inAdministration&&<p>Administrator: assign Release Control viewing and safe-fetch rights under <strong>Users → Access → Release Control</strong>. Permission changes are durable and revocable.</p>}
    </>}
    {notice&&<p className="release-control__success" role="status">{notice}</p>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
