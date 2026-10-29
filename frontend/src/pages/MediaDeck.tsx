import {lazy,Suspense,useEffect,useState} from 'react';
import {StartupPending} from '../components/StartupCurtain';
import type {SessionPolicy} from './WorkspaceRouter';
const MediaWorkspace=lazy(()=>import('./MediaWorkspace'));
const MEDIA=['radio','tv'] as const;
/** Retain only this authenticated owner's granted media UI. No hidden playback. */
export function MediaDeck({current,session}:{current:string;session:SessionPolicy}){
 const [warm,setWarm]=useState(false);
 useEffect(()=>{
  let timer:ReturnType<typeof setTimeout>|undefined;
  const prepare=()=>{if(timer===undefined)timer=setTimeout(()=>setWarm(true),0);};
  window.addEventListener('sterling-startup-ready',prepare);
  if(document.documentElement.dataset.startup==='ready')prepare();
  return()=>{clearTimeout(timer);window.removeEventListener('sterling-startup-ready',prepare);};
 },[]);
 const [visited,setVisited]=useState<Set<string>>(()=>new Set([current]));
 useEffect(()=>setVisited(old=>old.has(current)?old:new Set([...old,current])),[current]);
 const selected=MEDIA.includes(current as typeof MEDIA[number]);
 return <div className="workspace-media-deck" data-active={selected?'true':'false'} aria-hidden={!selected}>
  {MEDIA.filter(kind=>session.features[kind]&&session.visibility?.[kind]!==false&&(warm||visited.has(kind)||current===kind)).map(kind=>{
   const active=current===kind;
   return <div key={kind} className="workspace-media-layer" data-active={active?'true':'false'} aria-hidden={!active} inert={!active}>
    <Suspense fallback={active?<StartupPending initialOnly/>:null}><MediaWorkspace feature={kind} active={active}/></Suspense>
   </div>;
  })}
 </div>;
}
