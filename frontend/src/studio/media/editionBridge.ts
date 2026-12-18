import {useEffect,type RefObject} from 'react';
import {useEditionStore} from '../editionStore';
import {useStudioTone} from '../StudioBoundary';
import {useAppearance} from '../../appearance/store';
import type {MediaEdition} from '../contracts';

/** The extension contains appearance only, never a grant, stream URL or identity. */
export function readMediaEdition():MediaEdition {
 const {pref}=useEditionStore.getState();
 const reduced=typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
 return {edition:pref.edition,tone:pref.tone==='system'?(typeof matchMedia==='function'&&matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):pref.tone,reducedMotion:reduced||useAppearance.getState().settings.motion==='off',revision:pref.revision};
}
export function useMediaEdition(kind:'tv'|'radio',frame:RefObject<HTMLIFrameElement|null>){
 const pref=useEditionStore(s=>s.pref);const tone=useStudioTone();const motion=useAppearance(s=>s.settings.motion);
 useEffect(()=>{
  const send=()=>frame.current?.contentWindow?.postMessage({type:`sterling.${kind}.edition`,studio:readMediaEdition()},'*');
  send();const query=window.matchMedia?.('(prefers-reduced-motion: reduce)');query?.addEventListener('change',send);
  return()=>query?.removeEventListener('change',send);
 },[kind,frame,pref,tone,motion]);
}
