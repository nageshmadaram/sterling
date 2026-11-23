import type React from 'react';
import {useAppearance} from '../appearance/store';
import {useLayoutEffect,useRef} from 'react';
// One persistent, pre-paint curtain owns every startup stage. Components mount
// and lay out underneath it; transitions between stages never reveal half a UI.
const pending=new Set<symbol>();
let mounted=false,frame=0,completed=false;
export function hasStartupCompleted(){return completed;}
function reconcile(){
 cancelAnimationFrame(frame);
 if(!mounted||pending.size){document.documentElement.dataset.startup='loading';document.getElementById('root')?.setAttribute('inert','');return;}
 // An initial-only stage may mount or unmount after startup. Preserve the
 // existing ready state without waking listeners or scheduling more frames.
 if(completed && document.documentElement.dataset.startup==='ready')return;
 frame=requestAnimationFrame(()=>{frame=requestAnimationFrame(()=>{
  if(pending.size)return;
  completed=true;
  document.documentElement.dataset.startup='ready';
  document.getElementById('root')?.removeAttribute('inert');
  if(!useAppearance.getState().settings.interfaceGuidelines && document.activeElement===document.body)document.getElementById('sterling-username')?.focus({preventScroll:true});
  performance.mark('sterling-ui-ready');
  window.dispatchEvent(new Event('sterling-startup-ready'));
 });});
}
export function useStartupPending(active:boolean,initialOnly=false){
 const id=useRef(Symbol('startup'));
 useLayoutEffect(()=>{
  if(active&&(!initialOnly||!completed))pending.add(id.current);else pending.delete(id.current);
  reconcile();const token=id.current;
  return()=>{pending.delete(token);reconcile();};
 },[active,initialOnly]);
}
export function StartupPending({initialOnly=false}:{initialOnly?:boolean}={}){useStartupPending(true,initialOnly);return null;}
/**
 * One loader per load: during the first load the boot curtain (index.html) is the
 * only loading screen, so in-app fallbacks hold it instead of drawing their own.
 * After startup, the same fallbacks show their normal loader.
 */
export function StartupOrLoader({children}:{children:React.ReactNode}){
 return hasStartupCompleted()?<>{children}</>:<StartupPending/>;
}
export function StartupCurtain(){
 useLayoutEffect(()=>{
  mounted=true;
  reconcile();
  return()=>{mounted=false;completed=false;cancelAnimationFrame(frame);};
 },[]);
 return null;
}
