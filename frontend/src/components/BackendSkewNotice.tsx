/** Non-blocking, actionable notice when the backend predates the served UI. */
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
 const mismatchId=built+':'+(data?.backend_sha||'unknown');
 if(!enabled||data?.status!=='backend_older'||dismissed===mismatchId)return null;
 const backend=(data.backend_sha||'unknown').slice(0,8);
 const checkAgain=async()=>{
  if(checking)return;
  setChecking(true);
  try{
   const {data:latest}=await refetch();
   // Do not bombard a backend that has explicitly confirmed it is older.
   // Once compatible, retry queued writes; the preference store controls
   // the actual saved/pending/error state and never assumes success.
   if(latest?.status!=='ok')return;
   await retryPreferenceRestore();
   await flushPreferences();
  }finally{setChecking(false);}
 };
 return <aside data-testid="sterling-backend-skew" role="status" aria-live="polite" className="sterling-release-update sterling-backend-skew"
  title={`Backend ${data.backend_sha||'unknown'} does not include UI build ${built}. The backend checkout needs updating and the service restarting.`}>
  <span>Backend ({backend}) is older than this UI · settings rejected by it stay queued on this device until the backend is updated</span>
  <button type="button" aria-label="Check backend compatibility and retry settings" disabled={checking} onClick={()=>void checkAgain()}>
   {checking?'Checking…':'Check again'}
  </button>
  <button type="button" aria-label="Dismiss backend version notice" onClick={()=>setDismissed(mismatchId)}>×</button>
 </aside>;
}
