import {useState,type ReactNode} from 'react';
import {useEditionStore} from './editionStore';
/** Optional native content. Native children stay mounted in both editions. */
export function StudioDisclosure({label,children,currentContents=false}:{label:string;children:ReactNode;currentContents?:boolean}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');const [expanded,setExpanded]=useState(false);
 return <details style={!studio&&currentContents?{display:'contents'}:undefined} className="su-context-disclosure" open={!studio||expanded} onToggle={event=>{if(studio)setExpanded(event.currentTarget.open);}}>
  <summary hidden={!studio}>{label}</summary><div style={!studio&&currentContents?{display:'contents'}:undefined}>{children}</div>
 </details>;
}
