import {lazy,Suspense,useEffect,useState} from 'react';
import {StartupPending} from '../components/StartupCurtain';
import type {SessionPolicy} from './WorkspaceRouter';
const MediaWorkspace=lazy(()=>import('./MediaWorkspace'));
const MEDIA=['radio','tv'] as const;
/** Retain only this authenticated owner's granted media UI. No hidden playback. */
export function MediaDeck({current,session}:{current:string;session:SessionPolicy}){
 const [warm,setWarm]=useState(false);
 // Preparing another full player competes with input on the current page.
 // Warm only in media, after an idle interval; never boot unused players in Kite/admin.
 useEffect(()=>{
  if(!MEDIA.includes(current as typeof MEDIA[number])||warm)return;
  let timer:ReturnType<typeof setTimeout>|undefined,idle:number|undefined,closed=false;
  const cancel=()=>{clearTimeout(timer);if(idle!==undefined)window.cancelIdleCallback?.(idle);idle=undefined;};
  const prepare=()=>{
   cancel();timer=setTimeout(()=>{
    if(closed||document.hidden)return;
    const player=document.querySelector(`[data-testid="sterling-${current}-workspace"]`);
    if(document.documentElement.dataset.startup!=='ready'||player?.getAttribute('aria-busy')==='true'){prepare();return;}
    const finish=()=>{if(!closed)setWarm(true);};
    if(window.requestIdleCallback)idle=window.requestIdleCallback(finish);else finish();
   },2500);
  };
  const activity=(event:Event)=>{if((event as CustomEvent).detail?.interacted)prepare();};
  for(const name of ['pointerdown','keydown','input','scroll'])document.addEventListener(name,prepare,{capture:true,passive:true});
  window.addEventListener('sterling-media-activity',activity);
  window.addEventListener('sterling-startup-ready',prepare);prepare();
  return()=>{closed=true;cancel();for(const name of ['pointerdown','keydown','input','scroll'])document.removeEventListener(name,prepare,true);window.removeEventListener('sterling-media-activity',activity);window.removeEventListener('sterling-startup-ready',prepare);};
 },[current,warm]);
 const [visited,setVisited]=useState<Set<string>>(()=>new Set([current]));
 useEffect(()=>setVisited(old=>old.has(current)?old:new Set([...old,current])),[current]);
 const selected=MEDIA.includes(current as typeof MEDIA[number]);
 return <div className="workspace-media-deck" data-active={selected?'true':'false'} aria-hidden={!selected}>
  {MEDIA.filter(kind=>session.features[kind]&&session.visibility?.[kind]!==false&&((warm&&selected)||visited.has(kind)||current===kind)).map(kind=>{
   const active=current===kind;
   return <div key={kind} className="workspace-media-layer" data-active={active?'true':'false'} aria-hidden={!active} inert={!active}>
    <Suspense fallback={active?<StartupPending initialOnly/>:null}><MediaWorkspace feature={kind} active={active}/></Suspense>
   </div>;
  })}
 </div>;
}
