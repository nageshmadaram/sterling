import type {ReactNode} from 'react';
import {useEditionStore} from '../editionStore';
import {StudioChartDialog} from './StudioChartDialog';
/** Keeps native menu callbacks; Studio gives the controls a focused surface. */
export function StudioChartPopover({title,onClose,className,children,role}:{title:string;onClose:()=>void;className:string;children:ReactNode;role?:'menu'}){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 if(!studio)return <div className={className} role={role} aria-label={role?title:undefined}>{children}</div>;
 return <StudioChartDialog title={title} onClose={onClose} style={{width:420}} backdropStyle={{position:'fixed',inset:0,display:'flex',alignItems:'center',justifyContent:'center'}} className="su-chart-quick-menu">
  <header><h2>{title}</h2><button type="button" aria-label="Close chart menu" onClick={onClose}>×</button></header><div role={role} aria-label={role?title:undefined} className={`su-chart-menu-options ${className}`}>{children}</div>
 </StudioChartDialog>;
}
