import {usePreferenceSync} from '../appearance/preferences';
import {useOrderWindowStore} from '../store/useOrderWindowStore';
import {hasUnsavedDraft} from '../components/kite/config/unsavedDraftGuard';
import {hasPendingApiWrites} from '../utils/api';
import {useEditionStore} from './editionStore';
import type {Pref,ApplyResult} from './contracts';

/** Presentation changes never submit, cancel or discard domain-owned work. */
export function applyEdition(next:Pref):ApplyResult {
  const focused=document.activeElement instanceof HTMLElement?document.activeElement:null;
  const scroll=[...document.querySelectorAll<HTMLElement>('[data-studio-scroll]')].map(node=>({node,top:node.scrollTop,left:node.scrollLeft}));
  const result=useEditionStore.getState().apply(next,()=>!['loading','pending'].includes(usePreferenceSync.getState().state)&&!useOrderWindowStore.getState().isOpen&&!hasPendingApiWrites()&&!hasUnsavedDraft()&&!document.querySelector('[data-edition-blocked="true"]'));
  if(result==='applied'||result==='session-only')requestAnimationFrame(()=>{
    for(const saved of scroll)if(saved.node.isConnected){saved.node.scrollTop=saved.top;saved.node.scrollLeft=saved.left;}
    if(focused?.isConnected)focused.focus({preventScroll:true});
  });
  return result;
}
