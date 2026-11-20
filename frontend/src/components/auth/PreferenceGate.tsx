import { SessionRestoreCard } from './SessionRestoreCard';
import { useEffect, useState, type ReactNode } from 'react';
import {prepareStartupPreferences} from '../../utils/startupPreparation';
import { createPortal } from 'react-dom';
import { flushPreferences, retryPreferenceRestore, usePreferenceSync } from '../../appearance/preferences';
import { Button, Toast, ToastStack } from '../../sdl/components';

/** Sterling restarting or briefly unreachable is not worth interrupting anyone for. */
export const QUIET_TRANSIENT_MS = 30_000;
export function PreferenceGate({children,userId}:{children:ReactNode;userId:string}) {
 const [restoredUser,setRestoredUser]=useState(''),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 const status=usePreferenceSync();
 useEffect(()=>{let alive=true;let retry:ReturnType<typeof setTimeout>|undefined;prepareStartupPreferences(userId).then(()=>{if(alive){setRestoredUser(userId);setError('');}}).catch(()=>{if(alive){setError('Account settings cannot be restored. Retrying authentication or server connection…');retry=setTimeout(()=>setAttempt(a=>a+1),3000);}});return()=>{alive=false;clearTimeout(retry);};},[attempt,userId]);
 if(restoredUser!==userId)return <SessionRestoreCard stage="settings" message={error||'Restoring your saved settings…'}>{error&&<button type="button" className="sterling-retry-button" onClick={()=>{setError('');setAttempt(a=>a+1);}}>Retry</button>}</SessionRestoreCard>;
 // An older Git commit is not a preference write failure. Only the
 // authenticated owner-scoped save/restore outcome can raise this notice.
 // The underlying outbox remains durable until the backend confirms it.
 return <>{children}<PreferenceSyncNotice/></>;
}

function PreferenceSyncNotice() {
 const status=usePreferenceSync();
 const [now,setNow]=useState(()=>Date.now());
 const quiet=status.state==='error'&&!!status.transient&&now-(status.since||now)<QUIET_TRANSIENT_MS;
 useEffect(()=>{
  if(!(status.state==='error'&&status.transient))return undefined;
  setNow(Date.now());
  const tick=setInterval(()=>setNow(Date.now()),1000);
  return ()=>clearInterval(tick);
 },[status.state,status.transient,status.since]);
 if(status.state!=='error'||quiet)return null;
 const retry=()=>void (async()=>{try{await retryPreferenceRestore();await flushPreferences();}catch{/* Preserve the existing error and queued preferences. */}})();
 return createPortal(<ToastStack label="Settings sync">
  <Toast data-testid="sterling-preference-save-error" tone={status.transient?'warning':'critical'}
   role={status.transient?'status':'alert'}
   title={status.transient?'Settings will sync when SterlingHQ is back':'Settings not saved to your account'}
   actions={<Button variant="tertiary" size="compact" onClick={retry}>Retry saving UI settings</Button>}>
   {status.error}
  </Toast>
 </ToastStack>,document.body);
}
