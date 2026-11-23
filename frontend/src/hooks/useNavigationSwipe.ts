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

function unsafeGestureTarget(target:EventTarget|null,boundary?:Element|null):boolean {
  const element=target instanceof Element?target:null;
  if(!element)return true;
  if(element.closest(EXCLUDED_TARGETS))return true;
  for(let ancestor:Element|null=element;ancestor&&ancestor!==boundary;ancestor=ancestor.parentElement){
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
    const start=(event:TouchEvent)=>{
      gesture=null;
      // Use touch events on phones. Browser-native scroll often produces a
      // pointercancel before pointerup; touchend still reports the horizontal
      // gesture without suppressing the page's ordinary scrolling.
      if(event.touches.length!==1)return;
      const touch=event.changedTouches[0];
      if(!touch)return;
      if(open){
        if(drawerRef.current?.contains(event.target as Node)&&
           !unsafeGestureTarget(event.target,drawerRef.current))
          gesture={id:touch.identifier,x:touch.clientX,y:touch.clientY,startedAt:event.timeStamp,mode:'close'};
        return;
      }
      if(touch.clientX<OPEN_START_MIN||touch.clientX>OPEN_START_MAX)return;
      if(unsafeGestureTarget(event.target))return;
      if(document.querySelector('dialog[open],[aria-modal="true"],.sterling-profile-modal'))return;
      gesture={id:touch.identifier,x:touch.clientX,y:touch.clientY,startedAt:event.timeStamp,mode:'open'};
    };
    // Once a gesture becomes a vertical scroll, never reinterpret its return
    // toward the starting Y as a drawer-close swipe.
    const move=(event:TouchEvent)=>{
      const candidate=gesture;
      if(!candidate)return;
      const touch=Array.from(event.changedTouches).find(value=>value.identifier===candidate.id);
      if(!touch)return;
      const dx=touch.clientX-candidate.x,dy=touch.clientY-candidate.y;
      if(Math.abs(dy)>MAX_VERTICAL_DRIFT&&Math.abs(dy)>Math.abs(dx))gesture=null;
    };
    const end=(event:TouchEvent)=>{
      const candidate=gesture;gesture=null;
      if(!candidate)return;
      const touch=Array.from(event.changedTouches).find(value=>value.identifier===candidate.id);
      if(!touch)return;
      const dx=touch.clientX-candidate.x,dy=touch.clientY-candidate.y;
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
    document.addEventListener('touchstart',start,{passive:true});
    document.addEventListener('touchmove',move,{passive:true});
    document.addEventListener('touchend',end,{passive:true});
    document.addEventListener('touchcancel',cancel,{passive:true});
    return()=>{
      document.removeEventListener('touchstart',start);
      document.removeEventListener('touchmove',move);
      document.removeEventListener('touchend',end);
      document.removeEventListener('touchcancel',cancel);
    };
  },[enabled,open,drawerRef]);
}
