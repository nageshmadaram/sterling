import type React from 'react';
import {useAppearance} from '../appearance/store';
import {useLayoutEffect,useRef} from 'react';
import type {QueryClient} from '@tanstack/react-query';
// One persistent, pre-paint curtain owns every startup stage. Components mount
// and lay out underneath it; transitions between stages never reveal half a UI.
const pending=new Set<symbol>();
let mounted=false,frame=0,completed=false;
// First load also waits for the first data to land, so the curtain never lifts onto
// "Loading…" panes: once nothing else is pending, it lifts when no query has been
// fetching for SETTLE_MS, or after MAX_DATA_WAIT_MS at most (streams, slow feeds).
const SETTLE_MS=300,MAX_DATA_WAIT_MS=6000;
let client:QueryClient|null=null,waiting=false,quiet=false,capReached=false,settleTimer=0,capTimer=0,unsubscribe:(()=>void)|null=null;
function scheduleQuietCheck(){
 quiet=false;window.clearTimeout(settleTimer);
 settleTimer=window.setTimeout(()=>{quiet=!!client&&client.isFetching()===0;reconcile();},SETTLE_MS);
}
function dataSettled(){
 if(!client||completed)return true;
 if(!waiting){
  waiting=true;
  capTimer=window.setTimeout(()=>{capReached=true;reconcile();},MAX_DATA_WAIT_MS);
  unsubscribe=client.getQueryCache().subscribe(scheduleQuietCheck);
  scheduleQuietCheck();
  return false;
 }
 return capReached||(quiet&&client.isFetching()===0);
}
function stopDataWait(){window.clearTimeout(settleTimer);window.clearTimeout(capTimer);unsubscribe?.();unsubscribe=null;waiting=false;quiet=false;capReached=false;}
export function hasStartupCompleted(){return completed;}
function reconcile(){
 cancelAnimationFrame(frame);
 if(!mounted||pending.size){document.documentElement.dataset.startup='loading';document.getElementById('root')?.setAttribute('inert','');return;}
 frame=requestAnimationFrame(()=>{frame=requestAnimationFrame(()=>{
  if(pending.size||!dataSettled())return;
  stopDataWait();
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
/** `queryClient` enables the first-data wait; without it the curtain lifts on UI readiness only. */
export function StartupCurtain({queryClient}:{queryClient?:QueryClient}={}){
 useLayoutEffect(()=>{client=queryClient??null;mounted=true;reconcile();return()=>{mounted=false;completed=false;client=null;stopDataWait();cancelAnimationFrame(frame);};},[queryClient]);
 return null;
}
