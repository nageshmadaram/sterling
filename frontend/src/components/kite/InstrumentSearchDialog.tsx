import {useEffect,useRef,type CSSProperties,type ReactNode} from 'react';
import {createStudioPortal} from '../../studio/StudioPortal';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useWorkspaceOverlayBounds} from '../../hooks/useWorkspaceOverlayBounds';
import {Glyph} from '../../art/glyphs/Glyph';
/** Presentation only: search, pinning and order callbacks remain in the watchlist. */
export function InstrumentSearchDialog({open,onClose,children}:{open:boolean;onClose:()=>void;children:ReactNode}){
 const panel=useRef<HTMLElement>(null),bounds=useWorkspaceOverlayBounds();
 useModalLayer(open,panel,onClose);useMobileBackLayer(open,onClose,'instrument-search');
 useEffect(()=>{if(!open)return;const frame=requestAnimationFrame(()=>panel.current?.querySelector<HTMLInputElement>('input')?.focus({preventScroll:true}));return()=>cancelAnimationFrame(frame);},[open]);
 if(!open)return null;
 return createStudioPortal(<div className="instrument-search-backdrop" style={{'--search-mobile-top':`${bounds.top}px`,'--search-mobile-bottom':`${bounds.bottom}px`} as CSSProperties} onClick={event=>{if(event.target===event.currentTarget)onClose();}}><section ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Search instruments" className="instrument-search-dialog"><header><strong>Search instruments</strong><button type="button" aria-label="Close search" onClick={onClose}><Glyph name="close" size={18}/></button></header>{children}</section></div>,document.body);
}
