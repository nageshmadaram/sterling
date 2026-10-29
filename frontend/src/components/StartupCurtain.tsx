import {useLayoutEffect,useRef} from 'react';
// One persistent, pre-paint curtain owns every startup stage. Components mount
// and lay out underneath it; transitions between stages never reveal half a UI.
const pending=new Set<symbol>();
let mounted=false,frame=0;
function reconcile(){
 cancelAnimationFrame(frame);
 if(!mounted||pending.size){document.documentElement.dataset.startup='loading';document.getElementById('root')?.setAttribute('inert','');return;}
 frame=requestAnimationFrame(()=>{frame=requestAnimationFrame(()=>{
  if(pending.size)return;
  document.documentElement.dataset.startup='ready';
  document.getElementById('root')?.removeAttribute('inert');
  if(document.activeElement===document.body)document.getElementById('sterling-username')?.focus({preventScroll:true});
  performance.mark('sterling-ui-ready');
  window.dispatchEvent(new Event('sterling-startup-ready'));
 });});
}
export function useStartupPending(active:boolean){
 const id=useRef(Symbol('startup'));
 useLayoutEffect(()=>{
  if(active)pending.add(id.current);else pending.delete(id.current);
  reconcile();const token=id.current;
  return()=>{pending.delete(token);reconcile();};
 },[active]);
}
export function StartupPending(){useStartupPending(true);return null;}
export function StartupCurtain(){
 useLayoutEffect(()=>{mounted=true;reconcile();return()=>{mounted=false;cancelAnimationFrame(frame);};},[]);
 return null;
}
