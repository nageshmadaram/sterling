import React,{useRef,useState} from 'react';

/** Wind Down parity: a keyboard- and touch-adjustable sheet grip (40–95dvh). */
export function useKiteSheetHeight(initial=72){
  const [height,setHeight]=useState(initial);
  const reset=()=>setHeight(initial);
  return {height,setHeight,reset};
}

export function KiteSheetGrip({height,onHeightChange,label}:{height:number;onHeightChange:(height:number)=>void;label:string}){
  const drag=useRef<{id:number;y:number;height:number}|null>(null);
  const clamp=(value:number)=>Math.max(40,Math.min(95,Math.round(value)));
  return <button type="button" className="kite-sheet-grip"
    role="slider" aria-label={label} aria-valuemin={40} aria-valuemax={95}
    aria-valuenow={height} aria-valuetext={`${height}% of screen height`}
    title="Drag to resize, double-click to expand, or use arrow keys"
    onPointerDown={event=>{
      if(event.pointerType==='mouse'&&event.button!==0)return;
      drag.current={id:event.pointerId,y:event.clientY,height};
      event.currentTarget.setPointerCapture?.(event.pointerId);
    }}
    onPointerMove={event=>{
      if(drag.current?.id!==event.pointerId)return;
      onHeightChange(clamp(drag.current.height+
        (drag.current.y-event.clientY)/Math.max(1,window.innerHeight)*100));
    }}
    onPointerUp={event=>{
      if(drag.current?.id===event.pointerId)drag.current=null;
    }}
    onPointerCancel={()=>{drag.current=null;}}
    onLostPointerCapture={()=>{drag.current=null;}}
    onDoubleClick={()=>onHeightChange(height<90?95:72)}
    onKeyDown={event=>{
      if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
      event.preventDefault();
      onHeightChange(clamp(event.key==='Home'?40:event.key==='End'?95:
        height+(event.key==='ArrowUp'?10:-10)));
    }}
  ><span aria-hidden="true"/></button>;
}

export const KiteSheetFrame=React.forwardRef<HTMLElement,{
  title:string; label:string; height:number; onHeightChange:(height:number)=>void;
  onClose:()=>void; closeLabel:string; actions?:React.ReactNode; children:React.ReactNode;
}>(function KiteSheetFrame({title,label,height,onHeightChange,onClose,closeLabel,actions,children},ref){
  return <div className="kite-sheet-backdrop" onMouseDown={event=>{
    if(event.target===event.currentTarget)onClose();
  }}>
    <section ref={ref} className="kite-sheet-panel" role="dialog" aria-modal="true"
      aria-label={label} tabIndex={-1}
      style={{'--kite-sheet-height':`${height}dvh`} as React.CSSProperties}>
      <KiteSheetGrip height={height} onHeightChange={onHeightChange}
        label={`${title} window height`}/>
      <header className="kite-sheet-header">
        <strong>{title}</strong>
        <span className="kite-sheet-header-actions">{actions}</span>
        <button type="button" className="kite-sheet-close" aria-label={closeLabel}
          onClick={onClose}>×</button>
      </header>
      <div className="kite-sheet-body">{children}</div>
    </section>
  </div>;
});
