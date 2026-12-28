import {
  useCallback, useEffect, useRef, useState,
  type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode, type RefObject,
} from 'react';

export type MobileSheetSnap='peek'|'medium'|'expanded';
const RATIO:Record<MobileSheetSnap,number>={peek:0.33,medium:0.62,expanded:1};
const ORDER:readonly MobileSheetSnap[]=['peek','medium','expanded'];
const MIN_PX=150;
const EDGE_GAP=8;

export function measureSheetHeaderClearance():number {
  if(typeof document==='undefined')return 56;
  const headers=Array.from(document.querySelectorAll<HTMLElement>(
    '.st-app-header .st-command-header,.sterling-header-row,.workspace-header,.stellar-app[data-studio-preview="v1"]>header'
  ));
  const visible=headers.map(node=>node.getBoundingClientRect())
    .filter(rect=>rect.height>0&&rect.top>=-8&&rect.bottom>0)
    .sort((a,b)=>a.top-b.top);
  const bottom=visible[0]?.bottom??56;
  const viewportTop=window.visualViewport?.offsetTop??0;
  // A wrapped or two-row header can exceed 108px. Never clip the measured clearance.
  return Math.max(0,Math.round(bottom-viewportTop+8));
}
function availableHeight():number {
  if(typeof window==='undefined')return 700;
  // Do not manufacture 150px of room under a smaller visible viewport.
  return Math.max(0,(window.visualViewport?.height||window.innerHeight||700)-measureSheetHeaderClearance());
}
/** Difference between the layout viewport and the visible keyboard-safe region.
 * Never infer keyboard size from focus; embedded browsers also resize for UI chrome.
 */
export function obscuredViewportBottom(layoutHeight:number,visibleHeight:number,offsetTop:number):number {
  return Math.max(0,Math.round(layoutHeight-visibleHeight-offsetTop));
}
export function snapHeight(snap:MobileSheetSnap,viewport:number):number {
  const usable=Math.max(0,viewport-EDGE_GAP);
  // Preserve the nominal minimum whenever space permits; otherwise shrink
  // below it rather than rendering the sheet through the application header.
  const minimum=Math.min(MIN_PX,usable);
  return Math.min(usable,Math.max(minimum,Math.round(usable*RATIO[snap])));
}
export function nearestSheetSnap(height:number,viewport:number):MobileSheetSnap {
  return ORDER.reduce((best,next)=>Math.abs(snapHeight(next,viewport)-height)<
    Math.abs(snapHeight(best,viewport)-height)?next:best,'medium');
}
/** Only a distinct, long downward drag from Peek can dismiss the sheet.
 * Compare against the starting snap, not the clamped visual height: on
 * short/keyboard-covered viewports Peek and the minimum may be identical.
 */
export function shouldDismissSheetFromPeek(originHeight:number,distance:number,viewport:number):boolean {
  return originHeight<=snapHeight('peek',viewport)+16&&distance>115;
}

type Gesture={id:number;originY:number;originHeight:number;lastY:number;lastTime:number;velocity:number};
type Props={
  panelRef:RefObject<HTMLDivElement|null>;
  mobile:boolean;
  children:ReactNode;
  className:string;
  style?:CSSProperties;
  label:string;
  onDismiss:()=>void|boolean;
  initialSnap?:MobileSheetSnap;
};

/** One reusable presentation primitive. The consumer still owns authentication,
 * form state, internal tabs, unsaved-change guards and the existing modal stack.
 *
 * Pointer events are captured only by the explicit handle, never by scrolled
 * content. Drag updates a CSS variable directly to avoid re-rendering forms.
 */
export function MobileSheetPanel({
  panelRef,mobile,children,className,style,label,onDismiss,initialSnap='expanded',
}:Props) {
  const [snap,setSnap]=useState<MobileSheetSnap>(initialSnap);
  const [viewport,setViewport]=useState(availableHeight);
  const viewportRef=useRef(viewport);
  viewportRef.current=viewport;
  const drag=useRef<Gesture|null>(null);
  const ignoreClick=useRef(false);
  const liveHeight=useRef(snapHeight(snap,viewport));
  // First opening fits content; explicit gestures or keys own later resizing.
  const manuallySized=useRef(initialSnap!=='expanded');
  // Ref drives gesture geometry; state ensures ARIA updates even when a key
  // explicitly selects the already-active snap (e.g. End at expanded).
  const [manualSnap,setManualSnap]=useState(initialSnap!=='expanded');
  const dismissRef=useRef(onDismiss);
  dismissRef.current=onDismiss;
  const updateKeyboardOffset=useCallback(()=>{
    if(!mobile||!panelRef.current)return;
    const vv=window.visualViewport;
    const offset=vv?obscuredViewportBottom(window.innerHeight,vv.height,vv.offsetTop):0;
    panelRef.current.parentElement?.style.setProperty('--sterling-sheet-keyboard-offset',`${offset}px`);
    panelRef.current.parentElement?.style.setProperty('--sterling-sheet-top-clearance',`${measureSheetHeaderClearance()}px`);
  },[mobile,panelRef]);
  const writeHeight=useCallback((height:number)=>{
    liveHeight.current=height;
    panelRef.current?.style.setProperty('--sterling-sheet-height',`${Math.round(height)}px`);
  },[panelRef]);
  const settle=useCallback((target:MobileSheetSnap)=>{
    manuallySized.current=true;
    setManualSnap(true);
    setSnap(target);
    writeHeight(snapHeight(target,viewportRef.current));
  },[writeHeight]);
  useEffect(()=>{
    if(!mobile)return;
    const recalculate=()=>{
      updateKeyboardOffset();
      const height=availableHeight();
      // A legacy profile rule may specify !important max-height. Enforce the
      // measured clearance on the actual panel to keep it beneath the header.
      panelRef.current?.style.setProperty('max-height',
        `${Math.max(0,height-EDGE_GAP)}px`,'important');
      viewportRef.current=height;
      setViewport(height);
      if(!drag.current){
        if(!manuallySized.current&&snap==='expanded')
          panelRef.current?.style.setProperty('--sterling-sheet-height','auto');
        else writeHeight(snapHeight(snap,height));
      }
    };
    recalculate();
    window.addEventListener('resize',recalculate,{passive:true});
    window.visualViewport?.addEventListener('resize',recalculate,{passive:true});
    return()=>{
      window.removeEventListener('resize',recalculate);
      window.visualViewport?.removeEventListener('resize',recalculate);
      panelRef.current?.style.removeProperty('max-height');
      panelRef.current?.parentElement?.style.removeProperty('--sterling-sheet-keyboard-offset');
      panelRef.current?.parentElement?.style.removeProperty('--sterling-sheet-top-clearance');
    };
  },[mobile,snap,writeHeight,updateKeyboardOffset,panelRef]);
  useEffect(()=>{
    if(mobile&&!drag.current){
      if(!manuallySized.current&&snap==='expanded')
        panelRef.current?.style.setProperty('--sterling-sheet-height','auto');
      else writeHeight(snapHeight(snap,viewport));
    }
  },[mobile,snap,viewport,writeHeight]);

  const begin=(event:PointerEvent<HTMLButtonElement>)=>{
    if(!mobile||(event.pointerType==='mouse'&&event.button!==0))return;
    ignoreClick.current=false;
    const h=panelRef.current?.getBoundingClientRect().height||liveHeight.current;
    liveHeight.current=h;
    drag.current={id:event.pointerId,originY:event.clientY,originHeight:h,
      lastY:event.clientY,lastTime:event.timeStamp,velocity:0};
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };
  const move=(event:PointerEvent<HTMLButtonElement>)=>{
    const tracking=drag.current;
    if(!tracking||tracking.id!==event.pointerId)return;
    const elapsed=Math.max(1,event.timeStamp-tracking.lastTime);
    tracking.velocity=(event.clientY-tracking.lastY)/elapsed;
    tracking.lastY=event.clientY;tracking.lastTime=event.timeStamp;
    const top=snapHeight('expanded',viewportRef.current);
    const next=Math.max(Math.min(MIN_PX,top),Math.min(top,tracking.originHeight+(tracking.originY-event.clientY)));
    writeHeight(next);
  };
  const finish=(event:PointerEvent<HTMLButtonElement>)=>{
    const tracking=drag.current;
    if(!tracking||tracking.id!==event.pointerId)return;
    drag.current=null;
    if(event.currentTarget.hasPointerCapture?.(event.pointerId))
      event.currentTarget.releasePointerCapture(event.pointerId);
    const distance=event.clientY-tracking.originY;
    ignoreClick.current=Math.abs(distance)>8;
    if(Math.abs(distance)<=8)return; // A tap is owned by the click toggler.
    // Dismiss requires a deliberate second downward pull from the minimum.
    // The owner's unsaved-form guard may decline; in that case remain at Peek.
    // A long downward drag from an expanded or medium sheet must collapse it,
    // never dismiss it. Only a second deliberate downward pull from Peek may
    // request dismissal (and the owner's unsaved-change guard still decides).
    if(shouldDismissSheetFromPeek(tracking.originHeight,distance,viewportRef.current)){
      if(dismissRef.current()===false)settle('peek');
      return;
    }
    const projected=liveHeight.current-tracking.velocity*110;
    settle(nearestSheetSnap(projected,viewportRef.current));
  };
  const cancel=(event:PointerEvent<HTMLButtonElement>)=>{
    if(drag.current?.id!==event.pointerId)return;
    drag.current=null;
    settle(snap);
  };
  const keys=(event:KeyboardEvent<HTMLButtonElement>)=>{
    const idx=ORDER.indexOf(snap);
    if(event.key==='ArrowUp'){event.preventDefault();settle(ORDER[Math.min(ORDER.length-1,idx+1)]);}
    else if(event.key==='ArrowDown'){event.preventDefault();settle(ORDER[Math.max(0,idx-1)]);}
    else if(event.key==='Home'){event.preventDefault();settle('peek');}
    else if(event.key==='End'){event.preventDefault();settle('expanded');}
  };
  return <div ref={panelRef} tabIndex={-1}
    className={`${className}${mobile?' sterling-mobile-sheet-panel':''}`}
    style={mobile?{...style,'--sterling-sheet-height':manualSnap?`${snapHeight(snap,viewport)}px`:'auto'} as CSSProperties:style}>
    {mobile&&<button type="button" className="sterling-mobile-sheet-handle"
      role="slider" aria-orientation="vertical" aria-label={`Resize ${label} sheet`}
      aria-valuemin={33} aria-valuemax={100} aria-valuenow={Math.round(RATIO[snap]*100)}
      aria-valuetext={!manualSnap&&snap==='expanded'?'Fits content':snap} title="Drag to resize; arrow keys to expand or collapse"
      data-snap={snap}
      onPointerDown={begin} onPointerMove={move} onPointerUp={finish}
      onPointerCancel={cancel} onKeyDown={keys}
      onClick={()=>{if(ignoreClick.current){ignoreClick.current=false;return;}
        if(!drag.current)settle(snap==='expanded'?'medium':'expanded');}}>
      <span aria-hidden="true" className="sterling-mobile-sheet-grip"/>
    </button>}
    {children}
  </div>;
}
