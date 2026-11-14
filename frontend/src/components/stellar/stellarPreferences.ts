import {create} from 'zustand';
import {useAppearance} from '../../appearance/store';
import {normalizeWorkbenchPreferences,readLegacyWorkbench,type WorkbenchPreferences} from './workbenchPreferences';
export const WORKBENCH_VIEWS=['overview','watchlist','signals','terminal','replay'] as const;
export type WorkbenchView=typeof WORKBENCH_VIEWS[number];
type Preferences=WorkbenchPreferences & {view:WorkbenchView};
export const useStellarPreferences=create<Preferences & {update:(patch:Partial<Preferences>)=>void}>((set,get)=>({
 ...(useAppearance.getState().settings.workbench||readLegacyWorkbench()),view:'overview',
 update:patch=>{
  const next={...get(),...patch};set(next);
  if(Object.keys(patch).some(key=>key!=='view'))useAppearance.getState().update({workbench:normalizeWorkbenchPreferences(next)});
 },
}));
// The existing owner-scoped appearance restore/save also transports workbench
// layout. Missing data resets the previous owner's layout instead of leaking it.
useAppearance.subscribe((next,previous)=>{
 if(next.settings.workbench!==previous.settings.workbench)
  useStellarPreferences.setState(normalizeWorkbenchPreferences(next.settings.workbench));
});
