import {create} from 'zustand';
import {useStellarPreferences,WORKBENCH_VIEWS,type WorkbenchView} from '../components/stellar/stellarPreferences';
import {normalizeWorkbenchPreferences,type WorkbenchPreferences} from '../components/stellar/workbenchPreferences';
import {useEditionStore,storageKey} from './editionStore';
import {applyEdition} from './editionTransition';
type Layout=WorkbenchPreferences&{view:WorkbenchView};
const defaults=():Layout=>({...normalizeWorkbenchPreferences(null),expandedGroups:{Trading:true,Research:false,System:false},view:'overview'});
const key=()=>{const scoped=storageKey(useEditionStore.getState().identity);return scoped?scoped.replace('edition.v1','studio.layout.v1'):null;};
export const useStudioWorkbench=create<Layout&{update:(patch:Partial<Layout>)=>void}>((set,get)=>({...defaults(),update:patch=>{
 if(patch.density&&patch.density!==useEditionStore.getState().pref.density){
  const result=applyEdition({...useEditionStore.getState().pref,density:patch.density});
  if(result!=='applied'&&result!=='session-only')return;
 }
 const next={...get(),...patch,density:useEditionStore.getState().pref.density};set(next);const scoped=key();
 if(scoped)try{localStorage.setItem(scoped,JSON.stringify({schema:1,...normalizeWorkbenchPreferences(next)}));}catch{useEditionStore.setState({notice:'Saved for this session only'});}
}}));
const readSavedLayout=(scoped:string|null)=>{
  if(!scoped)return null;
  try{const raw=JSON.parse(localStorage.getItem(scoped)||'null');return raw?.schema===1?raw:null;}catch{/* Owner defaults on invalid/denied storage. */return null;}
};
useEditionStore.subscribe((state,previous)=>{
 if(state.owner===previous.owner){
  if(state.pref.density!==previous.pref.density)useStudioWorkbench.setState({density:state.pref.density});
  return;
 }
 const saved=readSavedLayout(key());
 useStudioWorkbench.setState({...(saved?{...normalizeWorkbenchPreferences(saved),view:'overview' as const}:defaults()),density:state.pref.density});
});
if(typeof window!=='undefined')window.addEventListener('sterling-preferences-hydrated',()=>{
  const saved=readSavedLayout(key());
  if(saved)useStudioWorkbench.setState({...normalizeWorkbenchPreferences(saved),density:useEditionStore.getState().pref.density});
});
export function readWorkbench(){return useEditionStore.getState().pref.edition==='studio'?useStudioWorkbench.getState():useStellarPreferences.getState();}
export function useWorkbench(){const studio=useEditionStore(s=>s.pref.edition==='studio');const current=useStellarPreferences();const next=useStudioWorkbench();return studio?next:current;}
export function isWorkbenchView(value:unknown):value is WorkbenchView{return typeof value==='string'&&WORKBENCH_VIEWS.includes(value as WorkbenchView);}
