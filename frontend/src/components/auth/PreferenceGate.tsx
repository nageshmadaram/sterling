import { SessionRestoreCard } from './SessionRestoreCard';
import { useEffect, useState, type ReactNode } from 'react';
import {prepareStartupPreferences} from '../../utils/startupPreparation';
import { flushPreferences, usePreferenceSync } from '../../appearance/preferences';
export function PreferenceGate({children,userId}:{children:ReactNode;userId:string}) {
 const [ready,setReady]=useState(false),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 const status=usePreferenceSync();
 useEffect(()=>{let alive=true;let retry:ReturnType<typeof setTimeout>|undefined;prepareStartupPreferences(userId).then(()=>{if(alive)setReady(true);}).catch(()=>{if(alive){setError('Could not restore your saved settings. Retrying the connection…');retry=setTimeout(()=>setAttempt(a=>a+1),3000);}});return()=>{alive=false;clearTimeout(retry);};},[attempt,userId]);
 if(!ready)return <SessionRestoreCard stage="settings" message={error||'Restoring your saved settings…'}>{error&&<button type="button" className="sterling-retry-button" onClick={()=>{setError('');setAttempt(a=>a+1);}}>Retry</button>}</SessionRestoreCard>;
 return <>{children}{status.state==='error'&&<div role="alert" style={{position:'fixed',bottom:42,right:16,zIndex:5000,maxWidth:360,padding:12,background:'var(--k-bg)',color:'var(--k-warn)',border:'1px solid var(--k-border)'}}>{status.error}<button type="button" className="sterling-retry-button" onClick={()=>void flushPreferences()}>Retry save</button></div>}</>;
}
