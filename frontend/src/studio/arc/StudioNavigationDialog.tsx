import {useRef} from 'react';
import {createStudioPortal} from '../StudioPortal';
import {Glyph} from '../../art/glyphs/Glyph';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import type {Navigation} from '../previewParity/PreviewLayout';
export function StudioCommandHeader({title,onClose,closeLabel='Close command palette'}:{title:string;onClose:()=>void;closeLabel?:string}){
 return <header className="su-command-head"><h2>{title}</h2><button type="button" aria-label={closeLabel} onClick={onClose}><Glyph name="close" size={20}/></button></header>;
}
/** Presentation for existing eligible ARC destinations and their source callbacks. */
export function StudioNavigationDialog({open,onClose,items}:{open:boolean;onClose:()=>void;items:Navigation[]}){
 const panel=useRef<HTMLDivElement>(null);useModalLayer(open,panel,onClose);useMobileBackLayer(open,onClose,'studio-arc-navigation');if(!open)return null;
 return createStudioPortal(<div data-studio-navigation="arc" className="su-navigation-backdrop" onClick={event=>{if(event.target===event.currentTarget)onClose();}}><div ref={panel} className="su-navigation-dialog" role="dialog" aria-modal="true" aria-label="ARC navigation" tabIndex={-1}><StudioCommandHeader title="ARC navigation" closeLabel="Close ARC navigation" onClose={onClose}/><nav aria-label="ARC destinations">{items.map(item=><button key={item.id} type="button" aria-current={item.active?'page':undefined} onClick={()=>{onClose();item.onOpen();}}>{item.icon}<span>{item.label}</span></button>)}</nav></div></div>,document.body);
}
