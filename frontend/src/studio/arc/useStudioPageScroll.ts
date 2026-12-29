import {useEffect,type RefObject} from 'react';
/** Forward page-navigation keys only when the browser has left focus on BODY. */
export function useStudioPageScroll(enabled:boolean,stage:RefObject<HTMLElement|null>){
 useEffect(()=>{
  if(!enabled)return;
  const key=(event:KeyboardEvent)=>{
   if(event.defaultPrevented||event.isComposing||event.altKey||event.ctrlKey||event.metaKey||!['PageDown','PageUp','Home','End'].includes(event.key))return;
   if(document.activeElement!==document.body&&document.activeElement!==document.documentElement)return;
   const owner=stage.current?.closest<HTMLElement>('.stellar-app');
   if(!owner||owner.closest('[inert]')||document.querySelector('dialog[open]'))return;
   const maximum=owner.scrollHeight-owner.clientHeight;if(maximum<=0)return;
   event.preventDefault();const distance=owner.clientHeight*.85;
   owner.scrollTo({top:event.key==='Home'?0:event.key==='End'?maximum:owner.scrollTop+(event.key==='PageDown'?distance:-distance),behavior:'instant'});
  };
  let frame=0;
  const navigate=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>stage.current?.closest<HTMLElement>('.stellar-app')?.scrollTo({top:0,behavior:'instant'}));};
  const routes=['kite-nav-click','stellar-workbench-view'];routes.forEach(name=>window.addEventListener(name,navigate));
  document.addEventListener('keydown',key);return()=>{cancelAnimationFrame(frame);document.removeEventListener('keydown',key);routes.forEach(name=>window.removeEventListener(name,navigate));};
 },[enabled,stage]);
}
