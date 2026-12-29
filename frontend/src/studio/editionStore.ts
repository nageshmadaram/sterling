import {create} from 'zustand';
import type {ApplyResult,Identity,Pref} from './contracts';

export const defaultPref = (dark=false):Pref => ({schema:1,edition:'current',tone:dark?'dark':'light',density:'comfortable',inspectorWidth:384,pinned:false,revision:0});
export function validatePref(raw:unknown):Pref|null {
  if(!raw||typeof raw!=='object'||Array.isArray(raw))return null;
  const r=raw as Record<string,unknown>;
  if(r.schema!==1||(typeof r.edition!=='string'||!['current','studio'].includes(r.edition))||(typeof r.tone!=='string'||!['light','dark','system'].includes(r.tone))||(typeof r.density!=='string'||!['comfortable','compact'].includes(r.density))||typeof r.pinned!=='boolean'||!Number.isSafeInteger(r.revision)||Number(r.revision)<0||!Number.isInteger(r.inspectorWidth)||Number(r.inspectorWidth)<320||Number(r.inspectorWidth)>480)return null;
  return {schema:1,edition:r.edition as Pref['edition'],tone:r.tone as Pref['tone'],density:r.density as Pref['density'],inspectorWidth:Number(r.inspectorWidth),pinned:r.pinned,revision:Number(r.revision)};
}
export const identityKey=(id:Identity|null)=>id?JSON.stringify([id.tenant,id.user]):'';
export const storageKey=(id:Identity|null)=>id?.tenant&&id.user?`sterling.ui.edition.v1:${encodeURIComponent(id.tenant)}:${encodeURIComponent(id.user)}`:null;
const readStored=(key:string):Pref|null=>{
  try{return validatePref(JSON.parse(localStorage.getItem(key)||'null'));}catch{/* Invalid/denied storage is never rewritten on read. */return null;}
};
const samePref=(a:Pref,b:Pref)=>a.schema===b.schema&&a.edition===b.edition&&a.tone===b.tone&&a.density===b.density&&a.inspectorWidth===b.inspectorWidth&&a.pinned===b.pinned&&a.revision===b.revision;
const read=(id:Identity|null,dark:boolean):Pref=>{
  const key=storageKey(id);
  return (key&&readStored(key))||defaultPref(dark);
};
export const refreshEdition=():void=>{
  const {identity,pref:current}=useEditionStore.getState();
  const key=storageKey(identity);
  if(!key)return;
  const next=readStored(key);
  if(!next||samePref(next,current))return;
  useEditionStore.setState({pref:next,lastGood:next,remote:null,undo:null,undoPaused:false,notice:'',error:'',transition:false});
};
if(typeof window!=='undefined')window.addEventListener('sterling-preferences-hydrated',()=>refreshEdition());
type Store={identity:Identity|null;owner:string;pref:Pref;lastGood:Pref;remote:Pref|null;undo:Pref|null;undoPaused:boolean;notice:string;error:string;transition:boolean;
  bind:(id:Identity|null,dark?:boolean)=>void;apply:(next:Pref,guard:()=>boolean)=>ApplyResult;offer:(raw:unknown)=>void;rollback:()=>void;clear:()=>void};
export const useEditionStore=create<Store>((set,get)=>({
  identity:null,owner:'',pref:defaultPref(),lastGood:defaultPref(),remote:null,undo:null,undoPaused:false,notice:'',error:'',transition:false,
  bind:(id,dark=false)=>{
    if(get().owner===identityKey(id))return;
    const pref=read(id,dark);
    set({identity:id,owner:identityKey(id),pref,lastGood:pref,remote:null,undo:null,undoPaused:false,notice:'',error:'',transition:false});
  },
  apply:(candidate,guard)=>{
    const before=get();
    if(before.transition)return 'blocked';
    const valid=validatePref(candidate);
    if(!valid)return 'failed';
    set({transition:true});
    try{
      if(!guard()){set({notice:'Finish the current action first'});return 'blocked';}
      // A guard can synchronously revoke the identity. Never commit to its successor.
      if(get().owner!==before.owner)return 'cancelled';
      if(before.pref.revision===Number.MAX_SAFE_INTEGER)return 'failed';
      const pref={...valid,revision:Math.max(before.pref.revision,valid.revision)+1};
      if(!Number.isSafeInteger(pref.revision))return 'failed';
      let saved=false;
      const key=storageKey(before.identity);
      if(key)try{localStorage.setItem(key,JSON.stringify(pref));saved=true;}catch{/* Keep the explicit session choice. */}
      set({pref,lastGood:before.pref,remote:null,undo:before.pref,undoPaused:false,error:'',notice:saved?(pref.edition==='studio'?'Studio applied':'Current restored'):'Saved for this session only'});
      return saved?'applied':'session-only';
    }catch{set({error:'Couldn’t apply UI version. Your previous version is still selected.'});return 'failed';}
    finally{set({transition:false});}
  },
  offer:raw=>{
    const pref=validatePref(raw);
    if(pref&&pref.revision>get().pref.revision)set({remote:pref});
  },
  rollback:()=>set(state=>({pref:{...state.pref,edition:'current'},remote:null,undo:null,undoPaused:false,error:'Studio could not render. Current restored. You can retry from Appearance.',notice:''})),
  clear:()=>set({identity:null,owner:'',pref:defaultPref(),lastGood:defaultPref(),remote:null,undo:null,undoPaused:false,notice:'',error:'',transition:false}),
}));
