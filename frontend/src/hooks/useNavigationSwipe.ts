import {useEffect,useRef,type RefObject} from 'react';

type Gesture={id:number;x:number;y:number;startedAt:number;mode:'open'|'close'};
const OPEN_START_MIN=28; // Avoid Android's reserved system Back edge.
const OPEN_START_MAX=84;
const SWIPE_DISTANCE=88;
const FAST_DISTANCE=54;
const FAST_VELOCITY=0.52; // px/ms; explicit flick threshold
const MAX_VERTICAL_DRIFT=40;
const EXCLUDED_TARGETS=[
  'button','a','input','textarea','select','canvas','iframe','svg','video',
  '[role="slider"]','[role="grid"]','[role="separator"]',
  '[contenteditable="true"]','[data-gesture-ignore]',
  '.kw-resizer','.mobile-pane-tabs','.kite-topnav','.st-utility-mobile-nav-scroll',
].join(',');

function unsafeOpenTarget(target:EventTarget|null):boolean {
  const element=target instanceof Element?target:null;
  if(!element)return true;
  if(element.closest(EXCLUDED_TARGETS))return true;
  for(let ancestor:Element|null=element;ancestor;ancestor=ancestor.parentElement){
    const node=ancestor as HTMLElement;
    // Horizontal data tables and carousels own their native touch gestures.
    if(node.scrollWidth>node.clientWidth+8 && node.clientWidth>0 &&
       ['auto','scroll'].includes(getComputedStyle(node).overflowX))return true;
  }
  return false;
}

/** Passive, non-intercepting touch detection. No pointer capture or history
 * mutation. Existing modal/Back owners remain responsible for dismissal.
 */
export function useNavigationSwipe(
  enabled:boolean,
  open:boolean,
  drawerRef:RefObject<HTMLElement|null>,
  onOpen:()=>void,
  onClose:()=>void,
) {
  const actions=useRef({onOpen,onClose});
  actions.current={onOpen,onClose};
  useEffect(()=>{
    if(!enabled)return;
    let gesture:Gesture|null=null;
    const start=(event:PointerEvent)=>{
      gesture=null;
      if(event.pointerType!=='touch'||event.isPrimary===false)return;
      if(open){
        if(drawerRef.current?.contains(event.target as Node))
          gesture={id:event.pointerId,x:event.clientX,y:event.clientY,startedAt:event.timeStamp,mode:'close'};
        return;
      }
      if(event.clientX<OPEN_START_MIN||event.clientX>OPEN_START_MAX)return;
      if(unsafeOpenTarget(event.target))return;
      if(document.querySelector('dialog[open],[aria-modal="true"],.sterling-profile-modal'))return;
      gesture={id:event.pointerId,x:event.clientX,y:event.clientY,startedAt:event.timeStamp,mode:'open'};
    };
    const end=(event:PointerEvent)=>{
      const candidate=gesture;gesture=null;
      if(!candidate||event.pointerId!==candidate.id)return;
      const dx=event.clientX-candidate.x,dy=event.clientY-candidate.y;
      const elapsed=Math.max(1,event.timeStamp-candidate.startedAt);
      const velocity=Math.abs(dx)/elapsed;
      const enoughDistance=Math.abs(dx)>=SWIPE_DISTANCE||
        (Math.abs(dx)>=FAST_DISTANCE&&velocity>=FAST_VELOCITY);
      if(Math.abs(dy)>MAX_VERTICAL_DRIFT||!enoughDistance||
         Math.abs(dx)<Math.abs(dy)*1.6)return;
      if(candidate.mode==='open'&&dx>0)actions.current.onOpen();
      else if(candidate.mode==='close'&&dx<0)actions.current.onClose();
    };
    const cancel=()=>{gesture=null;};
    document.addEventListener('pointerdown',start,{passive:true});
    document.addEventListener('pointerup',end,{passive:true});
    document.addEventListener('pointercancel',cancel,{passive:true});
    return()=>{
      document.removeEventListener('pointerdown',start);
      document.removeEventListener('pointerup',end);
      document.removeEventListener('pointercancel',cancel);
    };
  },[enabled,open,drawerRef]);
}
