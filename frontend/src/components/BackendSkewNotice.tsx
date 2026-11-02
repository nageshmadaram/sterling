/** Warn on backend release drift, but do not misclassify a proven UI-only
 * upgrade as incompatible with durable UI preference storage.
 *
 * This proof applies ONLY to the /auth/preferences outbox. It grants no
 * trading, strategy, risk, broker, or release-deployment permission.
 */
import {useEffect,useRef,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../utils/api';
import {flushPreferences,retryPreferenceRestore,usePreferenceSync} from '../appearance/preferences';
const RELEASE_RE=/^[a-f0-9]{40}$/i;
const FINGERPRINT_RE=/^[a-f0-9]{64}$/i;
const API_CONTRACT=String(import.meta.env.VITE_API_CONTRACT||'sterling-api-v1');
export type ReleaseCompat={backend_sha:string|null;frontend_sha:string|null;status:'ok'|'backend_older'|'unknown'};
export type RuntimeIdentity={
 checkout_sha_at_start?:string;
 source_sha256_at_start?:string;
 source_dirty_at_start?:boolean|null;
 api_contract?:string;
 declared_runtime_sha?:string|null;
 blockers?:readonly string[];
};
const ALLOWED_IDENTITY_DRIFT=new Set([
 'frontend_backend_release_mismatch','backend_checkout_changed_since_start',
]);
/** Prove the backend currently serving UI preferences loaded exactly the
 * Python source included in this immutable frontend build. Fail closed on
 * dirty/unknown/changed startup state or an unexpected diagnostic blocker.
 */
export function provesPreferenceApiCompatibility(
 release:ReleaseCompat|undefined,identity:RuntimeIdentity|undefined,
 frontendSha:string,expectedFingerprint:string,
):boolean{
 if(release?.status!=='backend_older'||!identity)return false;
 if(!RELEASE_RE.test(frontendSha)||release.frontend_sha!==frontendSha)return false;
 if(!RELEASE_RE.test(release.backend_sha||''))return false;
 if(!FINGERPRINT_RE.test(expectedFingerprint))return false;
 if(identity.checkout_sha_at_start!==release.backend_sha)return false;
 if(identity.source_sha256_at_start!==expectedFingerprint)return false;
 if(identity.source_dirty_at_start!==false||identity.api_contract!==API_CONTRACT)return false;
 if(identity.declared_runtime_sha&&identity.declared_runtime_sha!==release.backend_sha)return false;
 return Array.isArray(identity.blockers)&&
  identity.blockers.includes('frontend_backend_release_mismatch')&&
  identity.blockers.every(reason=>ALLOWED_IDENTITY_DRIFT.has(reason));
}

export function BackendSkewNotice({
 built=String(import.meta.env.VITE_BUILD_SHA||''),
 sourceFingerprint=String(import.meta.env.VITE_BACKEND_SOURCE_SHA256||''),
}:{built?:string;sourceFingerprint?:string}={}){
 const [dismissed,setDismissed]=useState('');
 const [checking,setChecking]=useState(false);
 const retried=useRef('');
 const syncStatus=usePreferenceSync(state=>state.state);
 const syncError=usePreferenceSync(state=>state.error);
 const enabled=RELEASE_RE.test(built);
 const {data,refetch}=useQuery({
  queryKey:['release-compat',built],
  queryFn:()=>api.get<ReleaseCompat>('/api/v1/auth/preferences/release-compat?frontend_sha='+encodeURIComponent(built)),
  enabled,retry:false,staleTime:60_000,refetchInterval:120_000,
 });
 const proof=useQuery({
  queryKey:['preference-source-compat',built,data?.backend_sha],
  queryFn:()=>api.get<RuntimeIdentity>('/api/v1/ops/runtime-identity?frontend_sha='+
   encodeURIComponent(built)+'&frontend_contract='+encodeURIComponent(API_CONTRACT)),
  enabled:enabled&&data?.status==='backend_older'&&FINGERPRINT_RE.test(sourceFingerprint),
  retry:false,staleTime:0,refetchInterval:120_000,
 });
 const preferenceCompatible=proof.isSuccess&&provesPreferenceApiCompatibility(
  data,proof.data,built,sourceFingerprint,
 );
 useEffect(()=>{
  if(!preferenceCompatible||syncStatus==='saved')return;
  const key=built+':'+data?.backend_sha;
  if(retried.current===key)return;
  retried.current=key;
  // Only preference outbox replay; the server remains authoritative and
  // rejected entries stay queued. Never replay a broker/strategy mutation.
  void (async()=>{
   try{await retryPreferenceRestore();await flushPreferences();}
   catch{/* UI preference sync retains rejected values and reports errors. */}
  })();
 },[preferenceCompatible,built,data?.backend_sha,syncStatus]);
 const mismatch=built+':'+(data?.backend_sha||'unknown');
 // A backend commit older than the UI is NOT evidence of a rejected UI
 // preference. The authenticated preferences API validates each write and
 // reports the accepted, owner-scoped snapshot. Only that acknowledgement can
 // call the settings saved; retain errors and pending writes independently
 // of unrelated backend changes or any broad source-fingerprint proof.
 if(!enabled||!data||data.status==='ok'||syncStatus==='saved'||dismissed===mismatch)return null;
 const unverified=data.status==='unknown';
 const backend=(data.backend_sha||'unknown').slice(0,8);
 const checkAgain=async()=>{
  if(checking)return;
  setChecking(true);
  try{
   const fresh=await refetch();
   if(fresh.status!=='success')return;
   // This retry is limited to authenticated UI preferences, not orders,
   // broker authority, strategy configuration, or deployment permissions.
   // The backend alone determines whether a key was durably accepted;
   // rejected values remain in the local outbox. No SHA bypass is needed.
   if(fresh.data?.status==='backend_older'&&FINGERPRINT_RE.test(sourceFingerprint))
    await proof.refetch();
   await retryPreferenceRestore();
   await flushPreferences();
  }catch{/* Failed retries stay queued; never claim the settings were saved. */}
  finally{setChecking(false);}
 };
 return <aside data-testid="sterling-backend-skew" role="status" aria-live="polite" className="sterling-release-update sterling-backend-skew"
  title={unverified
   ? `Compatibility between backend ${data.backend_sha||'unknown'} and UI build ${built} could not be verified. Keep unsaved settings queued until compatibility is confirmed.`
   : `Backend release ${data.backend_sha||'unknown'} is behind UI ${built}. UI preferences are verified by the authenticated save response, not Git ancestry. Trading and broker version gates remain unchanged.`}>
  <span>{unverified
   ? `Backend compatibility unverified (${backend}) · unsaved settings remain queued until compatibility is confirmed`
   : syncStatus==='error'
    ? `Settings not saved · ${syncError||'Backend rejected the preference write; changes remain queued on this device.'}`
    : `Backend (${backend}) is older than this UI · checking owner-scoped settings; pending changes remain queued until accepted`}</span>
  <button type="button" aria-label="Check backend compatibility and retry settings" disabled={checking} onClick={()=>void checkAgain()}>
   {checking?'Checking…':'Check again'}
  </button>
  <button type="button" aria-label="Dismiss backend version notice" onClick={()=>setDismissed(mismatch)}>×</button>
 </aside>;
}
