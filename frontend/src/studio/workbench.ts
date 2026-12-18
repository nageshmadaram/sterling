import {create} from 'zustand';
import {useStellarPreferences,WORKBENCH_VIEWS,type WorkbenchView} from '../components/stellar/stellarPreferences';
import {normalizeWorkbenchPreferences,type WorkbenchPreferences} from '../components/stellar/workbenchPreferences';
import {useEditionStore,storageKey} from './editionStore';
type Layout=WorkbenchPreferences&{view:WorkbenchView};
const defaults=():Layout=>({...normalizeWorkbenchPreferences(null),expandedGroups:{Trading:true,Research:false,System:false},view:'overview'});
const key=()=>{const scoped=storageKey(useEditionStore.getState().identity);return scoped?scoped.replace('edition.v1','studio.layout.v1'):null;};
export const useStudioWorkbench=create<Layout&{update:(patch:Partial<Layout>)=>void}>((set,get)=>({...defaults(),update:patch=>{
 const next={...get(),...patch};set(next);const scoped=key();
 if(scoped)try{localStorage.setItem(scoped,JSON.stringify({schema:1,...normalizeWorkbenchPreferences(next)}));}catch{useEditionStore.setState({notice:'Saved for this session only'});}
}}));
useEditionStore.subscribe((state,previous)=>{
 if(state.owner===previous.owner)return;
 let saved:unknown=null;const scoped=key();
 if(scoped)try{const raw=JSON.parse(localStorage.getItem(scoped)||'null');if(raw?.schema===1)saved=raw;}catch{/* Owner defaults on invalid/denied storage. */}
 useStudioWorkbench.setState(saved?{...normalizeWorkbenchPreferences(saved),view:'overview'}:defaults());
});
export function readWorkbench(){return useEditionStore.getState().pref.edition==='studio'?useStudioWorkbench.getState():useStellarPreferences.getState();}
export function useWorkbench(){const studio=useEditionStore(s=>s.pref.edition==='studio');const current=useStellarPreferences();const next=useStudioWorkbench();return studio?next:current;}
export function isWorkbenchView(value:unknown):value is WorkbenchView{return typeof value==='string'&&WORKBENCH_VIEWS.includes(value as WorkbenchView);}
