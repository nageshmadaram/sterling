import {useEffect,useId,useRef,useState,type ReactNode} from 'react';
import {Glyph} from '../art/glyphs/Glyph';
import {useMobileBackLayer} from '../hooks/useMobileBackLayer';

/** Secondary controls stay mounted and become one disclosure on narrow screens. */
export function StudioOverflow({label,children,compact=false}:{label:string;children:ReactNode;compact?:boolean}){
 const id=useId();
 const [mobile,setMobile]=useState(()=>window.matchMedia?.('(max-width:700px)').matches??false);
 const collapsed=compact||mobile;
 const [open,setOpen]=useState(false);const root=useRef<HTMLDetailsElement>(null);
 const close=()=>{setOpen(false);root.current?.querySelector('summary')?.focus();};
 useMobileBackLayer(collapsed&&open,close,'studio-options');
 useEffect(()=>{const query=window.matchMedia?.('(max-width:700px)');if(!query)return;const change=()=>{setMobile(query.matches);setOpen(false);};query.addEventListener('change',change);return()=>query.removeEventListener('change',change);},[]);
 useEffect(()=>{if(!collapsed||!open)return;const outside=(event:PointerEvent)=>{if(!root.current?.contains(event.target as Node))setOpen(false);};document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside);},[collapsed,open]);
 return <details ref={root} className="su-overflow" data-compact={compact||undefined} open={!collapsed||open} onToggle={event=>{if(collapsed)setOpen(event.currentTarget.open);}} onKeyDown={event=>{if(collapsed&&event.key==='Escape'){event.stopPropagation();close();}}}>
  <summary role="button" aria-expanded={!collapsed||open} aria-controls={id} aria-label={label} title={label}><Glyph name="kebab" size={20}/></summary>
  <div id={id} className="su-overflow-body">{children}</div>
 </details>;
}
