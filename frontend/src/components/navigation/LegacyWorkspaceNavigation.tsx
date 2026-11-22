import {useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {WORKSPACE_GLYPHS} from '../workspaces/workspaceCatalog';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useNavigationSwipe} from '../../hooks/useNavigationSwipe';
import '../kite/ClassicMobileNavigation.css';

export type LegacyDestination='hub'|'kite'|'radio'|'tv'|'github'|'administration';
type Props={
  current:string;
  granted:{kite:boolean;radio:boolean;tv:boolean};
  administrator:boolean;
  githubAllowed:boolean;
  onNavigate:(destination:LegacyDestination)=>boolean|void;
};

/** Access-filtered left drawer for Classic header pages outside Arc.
 * Arc retains its existing native desktop docks and separate nav ownership.
 */
export function LegacyWorkspaceNavigation({
  current,granted,administrator,githubAllowed,onNavigate,
}:Props){
  const [open,setOpen]=useState(false);
  const [mobile,setMobile]=useState(()=>window.matchMedia?.('(max-width:960px)').matches??false);
  const drawerRef=useRef<HTMLElement>(null);
  const backdropRef=useRef<HTMLDivElement>(null);
  const navigationRef=useRef<HTMLElement>(null);
  const readViewport=()=>({
    top:Math.max(0,Math.round(window.visualViewport?.offsetTop??0)),
    height:Math.max(0,Math.floor(window.visualViewport?.height??window.innerHeight)),
  });
  const [viewport,setViewport]=useState(readViewport);
  const close=()=>setOpen(false);
  useModalLayer(open,drawerRef,close);
  useMobileBackLayer(open,close,'legacy-workspace-navigation');
  useNavigationSwipe(mobile,open,drawerRef,()=>setOpen(true),close);
  useEffect(()=>{
    const media=window.matchMedia?.('(max-width:960px)');
    const update=()=>setMobile(media?.matches??false);
    media?.addEventListener?.('change',update);
    return()=>media?.removeEventListener?.('change',update);
  },[]);
  useEffect(()=>{close();},[current]);
  useEffect(()=>{
    if(!open)return;
    let frame=0;
    const measure=()=>{
      cancelAnimationFrame(frame);
      frame=requestAnimationFrame(()=>{
        const next=readViewport();
        setViewport(previous=>previous.top===next.top&&previous.height===next.height?previous:next);
      });
    };
    measure();
    window.addEventListener('resize',measure);
    window.addEventListener('orientationchange',measure);
    window.visualViewport?.addEventListener('resize',measure);
    window.visualViewport?.addEventListener('scroll',measure);
    return()=>{
      cancelAnimationFrame(frame);
      window.removeEventListener('resize',measure);
      window.removeEventListener('orientationchange',measure);
      window.visualViewport?.removeEventListener('resize',measure);
      window.visualViewport?.removeEventListener('scroll',measure);
    };
  },[open]);
  // The media iframe can scroll independently of document.body. Intercept
  // overscroll on the actual portalled overlay instead of relying on
  // body{overflow:hidden}, which is insufficient for nested media scrollers.
  useEffect(()=>{
    if(!open)return;
    const overlay=backdropRef.current,scroller=navigationRef.current;
    if(!overlay||!scroller)return;
    let lastY:number|null=null,startX:number|null=null,startY:number|null=null;
    const canScroll=(target:EventTarget|null,dy:number)=>{
      if(!(target instanceof Node)||!scroller.contains(target))return false;
      if(scroller.scrollHeight<=scroller.clientHeight+1)return false;
      return dy<0?scroller.scrollTop>0
        :dy>0?scroller.scrollTop+scroller.clientHeight<scroller.scrollHeight-1:true;
    };
    const start=(event:TouchEvent)=>{
      const finger=event.touches.length===1?event.touches[0]:null;
      lastY=startY=finger?.clientY??null;
      startX=finger?.clientX??null;
    };
    const move=(event:TouchEvent)=>{
      if(event.touches.length!==1){event.preventDefault();return;}
      const {clientX:x,clientY:y}=event.touches[0];
      const dx=startX===null?0:Math.abs(x-startX);
      const distance=startY===null?0:Math.abs(y-startY);
      const dy=lastY===null?0:lastY-y;
      lastY=y;
      // Horizontal gestures remain owned by useNavigationSwipe; tiny moves
      // must not suppress ordinary taps on workspace destinations.
      if((dx<7&&distance<7)||(dx>18&&dx>distance*1.4))return;
      if(!canScroll(event.target,dy))event.preventDefault();
    };
    const wheel=(event:WheelEvent)=>{
      if(!canScroll(event.target,event.deltaY))event.preventDefault();
    };
    overlay.addEventListener('touchstart',start,{passive:true});
    overlay.addEventListener('touchmove',move,{passive:false});
    overlay.addEventListener('wheel',wheel,{passive:false});
    return()=>{
      overlay.removeEventListener('touchstart',start);
      overlay.removeEventListener('touchmove',move);
      overlay.removeEventListener('wheel',wheel);
    };
  },[open]);
  const navigate=(next:LegacyDestination)=>{if(onNavigate(next)!==false)close();};
  const workspaces=[
    {id:'kite' as const,label:'Arc',available:granted.kite,icon:WORKSPACE_GLYPHS.kite},
    {id:'radio' as const,label:'Echo',available:granted.radio,icon:WORKSPACE_GLYPHS.radio},
    {id:'tv' as const,label:'Space',available:granted.tv,icon:WORKSPACE_GLYPHS.tv},
  ];
  return <>
    <button type="button" className="sterling-legacy-nav-trigger"
      aria-label={open?'Hide navigation':'Open navigation'}
      aria-haspopup="dialog" aria-expanded={open}
      aria-controls="sterling-legacy-navigation"
      title="Toggle left navigation" onClick={()=>setOpen(value=>!value)}>
      <Glyph name="nav-hierarchy" size={21}/>
    </button>
    {open&&createPortal(<div ref={backdropRef} className="sterling-classic-nav-backdrop sterling-legacy-nav-backdrop"
      style={{top:viewport.top,height:viewport.height}}
      onClick={event=>{if(event.target===event.currentTarget)close();}}> 
      <aside ref={drawerRef} id="sterling-legacy-navigation" tabIndex={-1}
        role="dialog" aria-modal="true" aria-label="SterlingHQ navigation"
        className="sterling-classic-nav-drawer sterling-legacy-nav-drawer">
        <header className="sterling-classic-nav-header">
          <span className="sterling-classic-nav-brand"><span className="sterling-classic-nav-mark" aria-hidden="true">&gt;_</span><strong>SterlingHQ</strong></span>
          <button type="button" className="sterling-classic-nav-close" aria-label="Close navigation" onClick={close}><Glyph name="close" size={18}/></button>
        </header>
        <nav ref={navigationRef} className="sterling-legacy-nav-main" aria-label="SterlingHQ destinations">
          <section className="sterling-legacy-nav-group" aria-label="Workspaces">
            <h2>Workspaces</h2>
            <button type="button" aria-current={current==='home'||current==='hub'?'page':undefined}
              onClick={()=>navigate('hub')}><Glyph name="home" size={18}/><span>Overview</span></button>
            {workspaces.filter(item=>item.available).map(item=><button key={item.id}
              type="button" aria-current={current===item.id?'page':undefined}
              onClick={()=>navigate(item.id)}><Glyph name={item.icon} size={18}/><span>{item.label}</span></button>)}
          </section>
          {(administrator||githubAllowed)&&<section className="sterling-legacy-nav-group" aria-label="System">
            <h2>System</h2>
            {githubAllowed&&<button type="button" aria-current={current==='github'?'page':undefined}
              onClick={()=>navigate('github')}><Glyph name="connect" size={18}/><span>Releases</span></button>}
            {administrator&&<button type="button" aria-current={current==='administration'?'page':undefined}
              onClick={()=>navigate('administration')}><Glyph name="shield" size={18}/><span>Administration</span></button>}
          </section>}
        </nav>
      </aside>
    </div>,document.body)}
  </>;
}
