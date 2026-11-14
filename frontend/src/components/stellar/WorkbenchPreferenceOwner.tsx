import {useLayoutEffect} from 'react';
import {useAppearance} from '../../appearance/store';
import {useStellarPreferences} from './stellarPreferences';
import {normalizeWorkbenchPreferences,readLegacyWorkbench,WORKBENCH_LEGACY_OWNER_KEY} from './workbenchPreferences';
// Capture the pre-hydration owner so a first restore cannot claim somebody
// else's old device-local workbench. PreferenceGate mounts us after restoration.
let initialOwner:string|null=null;
try{initialOwner=localStorage.getItem('sterling.preferences.owner.v1');}catch{/* unavailable storage */}
export function WorkbenchPreferenceOwner({userId}:{userId:string}) {
 useLayoutEffect(()=>{
  const appearance=useAppearance.getState();
  let saved=appearance.settings.workbench;
  if(!saved){
   let legacyOwner=initialOwner;
   try{legacyOwner=localStorage.getItem(WORKBENCH_LEGACY_OWNER_KEY)||legacyOwner;}catch{/* session defaults still work */}
   saved=!legacyOwner||legacyOwner===userId?readLegacyWorkbench():normalizeWorkbenchPreferences(null);
   if(!legacyOwner||legacyOwner===userId)try{localStorage.setItem(WORKBENCH_LEGACY_OWNER_KEY,userId);}catch{/* keep in-memory claim below */}
   if(!initialOwner)initialOwner=userId;
   appearance.update({workbench:saved});
  }
  useStellarPreferences.setState({...normalizeWorkbenchPreferences(saved),view:'overview'});
 },[userId]);
 return null;
}
