import type {ReactNode} from 'react';
import {useEditionStore} from '../editionStore';
export const ARC_PREFERENCE_VIEWS=[
 {id:'appearance',title:'Appearance'},{id:'typography',title:'Typography'},
 {id:'navigation',title:'Navigation'},{id:'start-screen',title:'Start screen'},
 {id:'strategy-order',title:'Strategy order'},{id:'density',title:'Density & scale'},
 {id:'motion',title:'Motion'},{id:'ticker',title:'Market ticker'},{id:'icons',title:'Icons'},
] as const;
export type ArcPreferenceView=typeof ARC_PREFERENCE_VIEWS[number]['id'];
/** Select a presentation view while keeping its native preference owners mounted. */
export function StudioSettingsSection({active,children}:{active:boolean;children:ReactNode}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 return <div className="su-settings-view" hidden={studio&&!active}>{children}</div>;
}
