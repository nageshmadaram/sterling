import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useEffect,useLayoutEffect,useState} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';
import './status.css';
export function useStudioStatusHost(enabled:boolean){
 const [host,setHost]=useState<HTMLElement|null>(null);
 useLayoutEffect(()=>{setHost(enabled?document.getElementById('studio-status-actions'):null);},[enabled]);
 return enabled&&host?.isConnected?host:null;
}
/** Native controls keep their owners; the disclosure owns only visibility. */
export function StudioStatus(){
 const [mobile,setMobile]=useState(()=>window.innerWidth<=900),[open,setOpen]=useState(false);
 useMobileBackLayer(mobile&&open,()=>setOpen(false),'studio-status');
 useEffect(()=>{const close=()=>setOpen(false);window.addEventListener('kite-page-changed',close);return()=>window.removeEventListener('kite-page-changed',close);},[]);
 useEffect(()=>{const q=window.matchMedia('(max-width:900px)');const sync=()=>{setMobile(q.matches);setOpen(false);};q.addEventListener('change',sync);return()=>q.removeEventListener('change',sync);},[]);
 return <details className="su-system-status" open={!mobile||open} onToggle={event=>{if(mobile)setOpen(event.currentTarget.open);}}><summary><Glyph name="info" size={16}/><span>Status</span><Glyph name="chevron-down" size={14}/></summary><div className="su-status-body"><div id="studio-pulse-slot" className="st-system-pulse su-system-pulse" role="region" aria-label="System and data status"/><div id="studio-status-actions"/></div></details>;
}
