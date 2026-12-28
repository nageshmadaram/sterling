import React,{useEffect,useId,useRef,useState} from 'react';
import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import { Glyph } from '../../art/glyphs/Glyph';

/**
 * The same 22px bordered chip / portalled listbox language as SuperTrend EXIT.
 * Read-only client-side filters: no server configuration or broker writes.
 */
export function TerminalFilterMenu({label,value,choices,onChange}:{
  label:string;value:string;
  choices:readonly {value:string;label:string}[];
  onChange:(value:string)=>void;
}){
  const [open,setOpen]=useState(false);
  const trigger=useRef<HTMLButtonElement>(null);
  const menu=useRef<HTMLDivElement>(null);
  const menuId=useId(),valueId=useId();
  const [position,setPosition]=useState({left:8,top:8,width:180});
  useMobileBackLayer(open,()=>setOpen(false),'terminal-filter');

  useEffect(()=>{
    if(!open)return;
    const place=()=>{
      const rect=trigger.current?.getBoundingClientRect();
      if(!rect)return;
      const width=Math.max(155,Math.min(218,window.innerWidth-16));
      const left=Math.max(8,Math.min(rect.left,window.innerWidth-width-8));
      const height=Math.min(window.innerHeight*.65,290,choices.length*44+8);
      const desired=window.innerHeight-rect.bottom-8>=height ? rect.bottom+4 : rect.top-height-4;
      const top=Math.max(8,Math.min(desired,window.innerHeight-height-8));
      setPosition({left,top,width});
    };
    const dismiss=(event:MouseEvent)=>{
      const target=event.target as Node;
      if(!trigger.current?.contains(target)&&!menu.current?.contains(target))setOpen(false);
    };
    place();
    (menu.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')??
      menu.current?.querySelector<HTMLButtonElement>('[role="option"]'))?.focus();
    window.addEventListener('resize',place);
    window.addEventListener('scroll',place,true);
    document.addEventListener('mousedown',dismiss);
    return()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);document.removeEventListener('mousedown',dismiss);};
  },[open,choices.length]);
  const selected=choices.find(option=>option.value===value);
  return <>
    <button ref={trigger} type="button" className="kt-console-filter-chip"
      aria-label={label} aria-haspopup="listbox" aria-expanded={open}
      aria-controls={open?menuId:undefined} aria-describedby={valueId}
      title={`${label}: ${selected?.label??value}`} onClick={()=>setOpen(v=>!v)}
      onKeyDown={event=>{if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();setOpen(true);}}}>
      <span id={valueId} className="kt-console-filter-value">{selected?.label??value}</span>
      <Glyph name="chevron-down" size={9} weight={2.8}
        style={{transform:open?'rotate(180deg)':undefined}}/>
    </button>
    {open&&createPortal(<div ref={menu} id={menuId} role="listbox" aria-label={label}
      onKeyDown={event=>{
        if(event.key==='Escape'||event.key==='Tab'){
          if(event.key==='Escape'){event.preventDefault();event.stopPropagation();}
          setOpen(false);trigger.current?.focus();return;
        }
        if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
        event.preventDefault();event.stopPropagation();
        const options=[...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="option"]')];
        const current=options.indexOf(document.activeElement as HTMLButtonElement);
        const next=event.key==='Home'?0:event.key==='End'?options.length-1:(current+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;
        options[next]?.focus();
      }}
      className="kt-console-filter-options" style={{position:'fixed',left:position.left,top:position.top,
        width:position.width,maxHeight:'min(65dvh,290px)',overflowY:'auto',
        zIndex:100020,background:'var(--k-bg)',border:'1px solid var(--k-border)',
        borderRadius:8,padding:4,boxShadow:'0 8px 24px rgba(0,0,0,.22)'}}>
      {choices.map(choice=><button key={choice.value} type="button" role="option" tabIndex={-1}
        aria-selected={choice.value===value}
        onClick={()=>{onChange(choice.value);setOpen(false);trigger.current?.focus();}}
        style={{width:'100%',display:'flex',alignItems:'center',gap:8,textAlign:'left',
          minHeight:44,padding:'7px 8px',background:choice.value===value?'var(--k-surface-2)':'transparent',
          color:'var(--k-text)',border:0,borderRadius:5,fontSize:11.5,cursor:'pointer'}}>
        <span aria-hidden="true" style={{width:15,color:'var(--k-brand)'}}>{choice.value===value?'✓':''}</span>
        {choice.label}
      </button>)}
    </div>,document.body)}
  </>;
}
