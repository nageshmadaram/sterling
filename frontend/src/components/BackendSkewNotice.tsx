/** Non-blocking notice when the backend predates the published UI it serves. */
import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../utils/api';
const RELEASE_RE=/^[a-f0-9]{40}$/i;
export type ReleaseCompat={backend_sha:string|null;frontend_sha:string|null;status:'ok'|'backend_older'|'unknown'};
// The UI follows origin/main while the backend runs from a local checkout. When
// the backend lacks this build's commit, its writes can fail validation (422).
export function BackendSkewNotice({built=String(import.meta.env.VITE_BUILD_SHA||'')}:{built?:string}={}){
 const [dismissed,setDismissed]=useState('');
 const enabled=RELEASE_RE.test(built);
 const {data}=useQuery({
  queryKey:['release-compat',built],
  queryFn:()=>api.get<ReleaseCompat>('/api/v1/auth/preferences/release-compat?frontend_sha='+encodeURIComponent(built)),
  enabled,retry:false,staleTime:60_000,refetchInterval:120_000,
 });
 if(!enabled||data?.status!=='backend_older'||dismissed===data.backend_sha)return null;
 const backend=(data.backend_sha||'unknown').slice(0,8);
 return <aside data-testid="sterling-backend-skew" role="status" aria-live="polite" className="sterling-release-update sterling-backend-skew"
  title={`Backend ${data.backend_sha||'unknown'} does not include UI build ${built}. Update the backend checkout and restart sterling-backend.service.`}>
  <span>Backend ({backend}) is older than this UI · some settings may not save until it is updated</span>
  <button type="button" aria-label="Dismiss backend version notice" onClick={()=>setDismissed(data.backend_sha||'')}>×</button>
 </aside>;
}
