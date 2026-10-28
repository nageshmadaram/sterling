/** Follow the build actually served by this origin, with a bounded idle refresh. */
import {useEffect,useRef,useState} from 'react';
import {hasUnsavedDraft} from './kite/config/unsavedDraftGuard';
import {hasPendingApiWrites} from '../utils/api';
const RELEASE_RE=/^[a-f0-9]{40}$/i;
const PERIOD_MS=10_000,IDLE_MS=15_000;
export function isNewPublishedRelease(current:string,offered:unknown):offered is string{
 return RELEASE_RE.test(current)&&typeof offered==='string'&&RELEASE_RE.test(offered)&&current.toLowerCase()!==offered.toLowerCase();
}
export function canAutoRefreshPublishedRelease(path:string,unsaved:boolean,blocked:boolean,mediaActive=true):boolean{
 return !unsaved&&!blocked&&(!['/tv','/radio'].includes(path)||!mediaActive);
}
function interactionBlocksReload(){
 const focused=document.activeElement;
 return Boolean(focused?.closest('input,textarea,select,[contenteditable=true]'))||document.querySelector('dialog[open],[role=dialog][aria-modal=true],form[aria-busy=true],[data-operation-pending=true]')!==null;
}
export function PublishedReleaseWatcher({reload=()=>window.location.reload()}:{reload?:()=>void}={}){
 const built=String(import.meta.env.VITE_BUILD_SHA||'');
 const [available,setAvailable]=useState('');
 const availableRef=useRef(''),dismissedRef=useRef('');
 const reloadRef=useRef(reload);reloadRef.current=reload;
 useEffect(()=>{
  if(import.meta.env.DEV||!RELEASE_RE.test(built))return;
  let cancelled=false,checking=false,reloaded=false,active:AbortController|undefined,lastInteraction=Date.now();
  let media:{kind:string;playing:boolean;blocked:boolean;at:number}|null=null;
  const interacted=()=>{lastInteraction=Date.now();};
  const onMedia=(event:Event)=>{const data=(event as CustomEvent).detail;if(!data||!['tv','radio'].includes(data.kind)||typeof data.playing!=='boolean'||typeof data.blocked!=='boolean')return;media={...data,at:Date.now()};if(data.interacted)interacted();};
  const refresh=()=>{
   const path=window.location.pathname,feature=path.slice(1),mediaPath=['tv','radio'].includes(feature);
   const mediaActive=mediaPath&&(!media||media.kind!==feature||Date.now()-media.at>10_000||media.playing||media.blocked);
   if(cancelled||reloaded||document.hidden||!availableRef.current||Date.now()-lastInteraction<IDLE_MS||!canAutoRefreshPublishedRelease(path,hasUnsavedDraft(),interactionBlocksReload()||hasPendingApiWrites(),mediaActive))return;
   // A stale CDN/client cache must not cause a repeating refresh loop.
   try{const key='sterling.release.reload.v1',prior=JSON.parse(sessionStorage.getItem(key)||'null');if(prior?.sha===availableRef.current&&Date.now()-prior.at<300_000)return;sessionStorage.setItem(key,JSON.stringify({sha:availableRef.current,at:Date.now()}));}catch{/* Storage is optional. */}
   reloaded=true;reloadRef.current();
  };
  async function check(){
   if(cancelled||checking||document.hidden)return;checking=true;
   const controller=new AbortController();active=controller;const timeout=setTimeout(()=>controller.abort(),5000);
   try{
    const response=await fetch('/__sterling_web_health',{cache:'no-store',credentials:'same-origin',signal:controller.signal});if(!response.ok)return;
    const value=await response.json();
    if(cancelled||value?.service!=='sterling-web'||value.ready!==true||!isNewPublishedRelease(built,value.release_commit))return;
    availableRef.current=value.release_commit;if(dismissedRef.current!==value.release_commit)setAvailable(value.release_commit);refresh();
   }catch{/* An outage is not a new release; the next interval reconnects. */}
   finally{clearTimeout(timeout);checking=false;}
  }
  const visible=()=>{if(!document.hidden)void check();};
  const interval=window.setInterval(()=>{refresh();void check();},PERIOD_MS);
  for(const type of ['pointerdown','keydown','input'])document.addEventListener(type,interacted,{passive:true});
  document.addEventListener('visibilitychange',visible);window.addEventListener('focus',visible);window.addEventListener('pageshow',visible);window.addEventListener('online',visible);window.addEventListener('sterling-media-activity',onMedia);
  void check();
  return()=>{cancelled=true;active?.abort();window.clearInterval(interval);for(const type of ['pointerdown','keydown','input'])document.removeEventListener(type,interacted);document.removeEventListener('visibilitychange',visible);window.removeEventListener('focus',visible);window.removeEventListener('pageshow',visible);window.removeEventListener('online',visible);window.removeEventListener('sterling-media-activity',onMedia);};
 },[built]);
 if(!available)return null;
 return <aside data-testid="sterling-release-update" role="status" aria-live="polite" className="sterling-release-update"><span>Update ready · refreshes when idle</span><button type="button" onClick={()=>{if(hasPendingApiWrites())return;if(hasUnsavedDraft()&&!window.confirm('You have unsaved settings changes. Reload Sterling and discard them?'))return;reloadRef.current();}}>Update</button><button type="button" aria-label="Dismiss update notice" onClick={()=>{dismissedRef.current=available;setAvailable('');}}>×</button></aside>;
}
