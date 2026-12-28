import React,{useEffect,useRef,useState} from 'react';
import {measureSheetHeaderClearance} from '../navigation/MobileSheetPanel';
import { Glyph } from '../../art/glyphs/Glyph';
import {useStudioSurface} from '../../studio/useStudioSurface';

/** Keep footer and broker sheet ceilings synchronized with the actual app header.
 * The value is inherited from the backdrop for generic Kite sheets; broker
 * status sets it directly on its existing panel.
 */
export function useKiteSheetClearance<T extends HTMLElement>(
  ref:React.RefObject<T|null>,enabled=true,
) {
  useEffect(()=>{
    if(!enabled)return;
    const update=()=>ref.current?.style.setProperty(
      '--kite-sheet-top-clearance',`${measureSheetHeaderClearance()}px`);
    update();
    window.addEventListener('resize',update,{passive:true});
    window.visualViewport?.addEventListener('resize',update,{passive:true});
    window.visualViewport?.addEventListener('scroll',update,{passive:true});
    const observer=typeof ResizeObserver==='undefined'?null:new ResizeObserver(update);
    document.querySelectorAll<HTMLElement>(
      '.st-app-header .st-command-header,.sterling-header-row,.workspace-header,.stellar-app[data-studio-preview="v1"]>header'
    ).forEach(node=>observer?.observe(node));
    return ()=>{
      observer?.disconnect();
      window.removeEventListener('resize',update);
      window.visualViewport?.removeEventListener('resize',update);
      window.visualViewport?.removeEventListener('scroll',update);
      ref.current?.style.removeProperty('--kite-sheet-top-clearance');
    };
  },[enabled,ref]);
}

/** Header-safe footer sheet, with a keyboard/touch-adjustable grip (40–100%). */
export function useKiteSheetHeight(initial=100){
  const [height,setHeight]=useState(initial);
  const reset=()=>setHeight(initial);
  return {height,setHeight,reset};
}

export function KiteSheetGrip({height,onHeightChange,label,onDismiss}:{height:number;onHeightChange:(height:number)=>void;label:string;onDismiss?:()=>void}){
  const drag=useRef<{id:number;y:number;height:number;time:number}|null>(null);
  const clamp=(value:number)=>Math.max(40,Math.min(100,Math.round(value)));
  return <button type="button" className="kite-sheet-grip"
    role="slider" aria-label={label} aria-valuemin={40} aria-valuemax={100}
    aria-valuenow={height} aria-valuetext={`${height}% of screen height`}
    title="Drag to resize, double-click to expand, or use arrow keys"
    onPointerDown={event=>{
      if(event.pointerType==='mouse'&&event.button!==0)return;
      drag.current={id:event.pointerId,y:event.clientY,height,time:event.timeStamp};
      event.currentTarget.setPointerCapture?.(event.pointerId);
    }}
    onPointerMove={event=>{
      if(drag.current?.id!==event.pointerId)return;
      onHeightChange(clamp(drag.current.height+
        (drag.current.y-event.clientY)/Math.max(1,window.innerHeight)*100));
    }}
    onPointerUp={event=>{
      const active=drag.current;
      if(active?.id!==event.pointerId)return;
      drag.current=null;
      const distance=event.clientY-active.y;
      const velocity=distance/Math.max(1,event.timeStamp-active.time);
      if(onDismiss&&distance>145&&(velocity>.65||distance>window.innerHeight*.25))onDismiss();
    }}
    onPointerCancel={()=>{drag.current=null;}}
    onLostPointerCapture={()=>{drag.current=null;}}
    onDoubleClick={()=>onHeightChange(height<90?100:72)}
    onKeyDown={event=>{
      if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
      event.preventDefault();
      onHeightChange(clamp(event.key==='Home'?40:event.key==='End'?100:
        height+(event.key==='ArrowUp'?10:-10)));
    }}
  ><span aria-hidden="true"/></button>;
}

/**
 * Drawer surface for footer lists (notifications, workspace information, bottom bar).
 * Built on the SDL overlay styles: a right-side drawer on desktop, a bottom sheet on
 * phones where the grip is the working drag handle. Legacy kite-sheet-* class names
 * stay as hooks for tests and per-screen CSS. Callers own focus trap and scroll lock.
 */
export const KiteSheetFrame=React.forwardRef<HTMLElement,{
  title:string; label:string; height:number; onHeightChange:(height:number)=>void;
  onClose:()=>void; closeLabel:string; actions?:React.ReactNode; children:React.ReactNode;
}>(function KiteSheetFrame({title,label,height,onHeightChange,onClose,closeLabel,actions,children},ref){
  const surface=useStudioSurface();
  const backdropRef=useRef<HTMLDivElement>(null);
  useKiteSheetClearance(backdropRef);
  return <div {...surface} ref={backdropRef} className="sdl-scrim sdl-scrim--drawer kite-sheet-backdrop" onMouseDown={event=>{
    if(event.target===event.currentTarget)onClose();
  }}>
    <section ref={ref} className="sdl-surface sdl-surface--drawer kite-sheet-panel" role="dialog" aria-modal="true"
      aria-label={label} tabIndex={-1}
      style={{'--kite-sheet-height':`${height}dvh`} as React.CSSProperties}>
      <KiteSheetGrip height={height} onHeightChange={onHeightChange}
        label={`${title} window height`} onDismiss={onClose}/>
      <header className="sdl-surface__head kite-sheet-header">
        <h2 className="sdl-surface__title">{title}</h2>
        <div className="sdl-surface__actions kite-sheet-header-actions">
          {actions}
          <button type="button" className="sdl-btn sdl-btn--regular sdl-iconbtn kite-sheet-close" aria-label={closeLabel}
            title={closeLabel} onClick={onClose}>
            <Glyph name="close" />
          </button>
        </div>
      </header>
      <div className="sdl-surface__body kite-sheet-body">{children}</div>
    </section>
  </div>;
});
