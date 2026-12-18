import {useStore} from '../../store/useStore';
import {useEffect,type RefObject} from 'react';
import {useEditionStore} from '../editionStore';
import {useStudioTone} from '../StudioBoundary';
import {useAppearance} from '../../appearance/store';
import type {MediaEdition} from '../contracts';

/** The extension contains appearance only, never a grant, stream URL or identity. */
export function readMediaEdition():MediaEdition {
 const {pref}=useEditionStore.getState();
 const reduced=typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
 return {edition:pref.edition,tone:pref.tone==='system'?(typeof matchMedia==='function'&&matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):pref.tone,reducedMotion:reduced||useAppearance.getState().settings.motion==='off',revision:pref.revision,layoutWidth:Math.max(1,Math.min(16384,Math.round(document.querySelector('[data-studio-preview="v1"].stellar-app')?.getBoundingClientRect().width||window.innerWidth)))};
}
export function useMediaEdition(kind:'tv'|'radio',frame:RefObject<HTMLIFrameElement|null>){
 const theme=useStore(s=>s.theme);
 const pref=useEditionStore(s=>s.pref);const tone=useStudioTone();const motion=useAppearance(s=>s.settings.motion);
 useEffect(()=>{
  const send=()=>{const target=frame.current?.contentWindow;const studio=readMediaEdition();target?.postMessage({type:`sterling.${kind}.edition`,studio},'*');target?.postMessage({type:`sterling.${kind}.command`,action:'appearance',value:studio.edition==='studio'?studio.tone:theme},'*');};
  send();const query=window.matchMedia?.('(prefers-reduced-motion: reduce)');query?.addEventListener('change',send);
  window.addEventListener('resize',send,{passive:true});
  return()=>{query?.removeEventListener('change',send);window.removeEventListener('resize',send);};
 },[kind,frame,pref,tone,motion,theme]);
}
