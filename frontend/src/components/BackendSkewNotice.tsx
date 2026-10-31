/** Non-blocking notice when the backend is older or compatibility is unverified. */
import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../utils/api';
import {flushPreferences,retryPreferenceRestore} from '../appearance/preferences';
const RELEASE_RE=/^[a-f0-9]{40}$/i;
export type ReleaseCompat={backend_sha:string|null;frontend_sha:string|null;status:'ok'|'backend_older'|'unknown'};
export function BackendSkewNotice({built=String(import.meta.env.VITE_BUILD_SHA||'')}:{built?:string}={}){
 const [dismissed,setDismissed]=useState('');
 const [checking,setChecking]=useState(false);
 const enabled=RELEASE_RE.test(built);
 const {data,refetch}=useQuery({
  queryKey:['release-compat',built],
  queryFn:()=>api.get<ReleaseCompat>('/api/v1/auth/preferences/release-compat?frontend_sha='+encodeURIComponent(built)),
  enabled,retry:false,staleTime:60_000,refetchInterval:120_000,
 });
 const mismatch=built+':'+(data?.backend_sha||'unknown');
 if(!enabled||!data||data.status==='ok'||dismissed===mismatch)return null;
 const unverified=data.status==='unknown';
 const backend=(data.backend_sha||'unknown').slice(0,8);
 const checkAgain=async()=>{
  if(checking)return;
  setChecking(true);
  try{
   const fresh=await refetch();
   // Never re-submit queued writes to an older, unresponsive or unverifiable
   // backend. A recent successful compatibility proof is required.
   if(fresh.status!=='success'||fresh.data?.status!=='ok')return;
   await retryPreferenceRestore();
   await flushPreferences();
  }finally{setChecking(false);}
 };
 return <aside data-testid="sterling-backend-skew" role="status" aria-live="polite" className="sterling-release-update sterling-backend-skew"
  title={unverified
   ? `Compatibility between backend ${data.backend_sha||'unknown'} and UI build ${built} could not be verified. Keep unsaved settings queued until compatibility is confirmed.`
   : `Backend ${data.backend_sha||'unknown'} does not include UI build ${built}. The backend checkout needs updating and the service restarting.`}>
  <span>{unverified
   ? `Backend compatibility unverified (${backend}) · unsaved settings remain queued until compatibility is confirmed`
   : `Backend (${backend}) is older than this UI · settings rejected by it stay queued on this device until the backend is updated`}</span>
  <button type="button" aria-label="Check backend compatibility and retry settings" disabled={checking} onClick={()=>void checkAgain()}>
   {checking?'Checking…':'Check again'}
  </button>
  <button type="button" aria-label="Dismiss backend version notice" onClick={()=>setDismissed(mismatch)}>×</button>
 </aside>;
}
