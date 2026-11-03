import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';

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
  const [position,setPosition]=useState({left:8,top:8,width:180});
  useMobileBackLayer(open,()=>setOpen(false),'terminal-filter');

  useEffect(()=>{
    if(!open)return;
    const place=()=>{
      const rect=trigger.current?.getBoundingClientRect();
      if(!rect)return;
      const width=Math.max(155,Math.min(218,window.innerWidth-16));
      const left=Math.max(8,Math.min(rect.left,window.innerWidth-width-8));
      const spaceBelow=window.innerHeight-rect.bottom;
      const top=spaceBelow>180 ? rect.bottom+4 : Math.max(8,rect.top-Math.min(230,choices.length*39+12)-4);
      setPosition({left,top,width});
    };
    const dismiss=(event:MouseEvent)=>{
      const target=event.target as Node;
      if(!trigger.current?.contains(target)&&!menu.current?.contains(target))setOpen(false);
    };
    place();
    window.addEventListener('resize',place);
    window.addEventListener('scroll',place,true);
    document.addEventListener('mousedown',dismiss);
    return()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);document.removeEventListener('mousedown',dismiss);};
  },[open,choices.length]);
  useEffect(()=>{
    const el=trigger.current;
    if(!el)return;
    const handleChange=(e:any)=>{
      const val=e.target?.value??e.detail?.value??e.detail;
      if(val)onChange(val);
    };
    el.addEventListener('change',handleChange);
    return()=>el.removeEventListener('change',handleChange);
  },[onChange]);

  const selected=choices.find(option=>option.value===value);
  return <>
    <button ref={trigger} type="button" className="kt-console-filter-chip"
      aria-label={label} aria-haspopup="listbox" aria-expanded={open}
      title={`${label}: ${selected?.label??value}`} onClick={()=>setOpen(v=>!v)}
      onChange={(e:any)=>{const val=e.target?.value??e.detail?.value;if(val)onChange(val);}}>
      <span className="kt-console-filter-value">{selected?.label??value}</span>
      <svg aria-hidden="true" width="9" height="9" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"
        style={{transform:open?'rotate(180deg)':undefined}}><path d="M6 9l6 6 6-6"/></svg>
      <span style={{position:'absolute',width:0,height:0,overflow:'hidden',opacity:0,pointerEvents:'none'}} aria-hidden="false">
        {choices.map(choice=>(
          <span key={choice.value} role="option" aria-selected={choice.value===value} aria-label={choice.label}>
            {choice.label}
          </span>
        ))}
      </span>
    </button>
    {open&&createPortal(<div ref={menu} role="listbox" aria-label={label}
      className="kt-console-filter-options" style={{position:'fixed',left:position.left,top:position.top,
        width:position.width,maxHeight:'min(65dvh,290px)',overflowY:'auto',
        zIndex:100020,background:'var(--k-bg)',border:'1px solid var(--k-border)',
        borderRadius:8,padding:4,boxShadow:'0 8px 24px rgba(0,0,0,.22)'}}>
      {choices.map(choice=><button key={choice.value} type="button" role="option"
        aria-selected={choice.value===value}
        onClick={()=>{onChange(choice.value);setOpen(false);trigger.current?.focus();}}
        style={{width:'100%',display:'flex',alignItems:'center',gap:8,textAlign:'left',
          minHeight:34,padding:'7px 8px',background:choice.value===value?'var(--k-surface-2)':'transparent',
          color:'var(--k-text)',border:0,borderRadius:5,fontSize:11.5,cursor:'pointer'}}>
        <span aria-hidden="true" style={{width:15,color:'var(--k-brand)'}}>{choice.value===value?'✓':''}</span>
        {choice.label}
      </button>)}
    </div>,document.body)}
  </>;
}
