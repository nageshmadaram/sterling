import {lazy,Suspense,useEffect,useState} from 'react';
import {StartupPending} from '../components/StartupCurtain';
import type {SessionPolicy} from './WorkspaceRouter';
const MediaWorkspace=lazy(()=>import('./MediaWorkspace'));
const MEDIA=['radio','tv'] as const;

// A hidden, inert iframe may remain non-interactive after it is made visible in
// mobile Chromium/WebKit. A phone must have exactly one mounted media player,
// rather than retaining or preloading an inactive browsing context.
const TOUCH_MEDIA_QUERY='(max-width: 1023px), (pointer: coarse)';
const isTouchMedia=()=>typeof window!=='undefined' && Boolean(window.matchMedia?.(TOUCH_MEDIA_QUERY).matches);

/** Retain desktop players only; phones mount just the active, authorized player. */
export function MediaDeck({current,session}:{current:string;session:SessionPolicy}){
 const [touchMedia,setTouchMedia]=useState(isTouchMedia);
 useEffect(()=>{
  const media=window.matchMedia?.(TOUCH_MEDIA_QUERY);
  if(!media)return;
  const update=()=>setTouchMedia(media.matches);
  update();
  media.addEventListener?.('change',update);
  return()=>media.removeEventListener?.('change',update);
 },[]);
 const [warm,setWarm]=useState(false);
 // Desktop may warm a second granted player when idle. Touch clients must
 // never create a background iframe or one bearing a stale inert state.
 useEffect(()=>{
  if(touchMedia||!MEDIA.includes(current as typeof MEDIA[number])||warm)return;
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
 },[current,warm,touchMedia]);
 const [visited,setVisited]=useState<Set<string>>(()=>new Set([current]));
 useEffect(()=>setVisited(old=>old.has(current)?old:new Set([...old,current])),[current]);
 const selected=MEDIA.includes(current as typeof MEDIA[number]);
 return <div className="workspace-media-deck" data-active={selected?'true':'false'} aria-hidden={!selected}>
  {MEDIA.filter(kind=>session.features[kind]&&session.visibility?.[kind]!==false&&
   (touchMedia?kind===current:((warm&&selected)||visited.has(kind)||current===kind))).map(kind=>{
   const active=current===kind;
   return <div key={kind} className="workspace-media-layer" data-active={active?'true':'false'} aria-hidden={!active} inert={!active}>
    <Suspense fallback={active?<StartupPending initialOnly/>:null}><MediaWorkspace feature={kind} active={active}/></Suspense>
   </div>;
  })}
 </div>;
}
