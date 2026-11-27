import {BRAND_WORDMARK} from '../../config/brand';
import {useCallback, useEffect, useLayoutEffect, useRef, useState} from 'react';
import '../../styles/applicationNavigation.css';
import {Glyph} from '../../art/glyphs/Glyph';
import {SterlingLogo} from '../SterlingLogo';
import type {Workspace} from '../WorkspaceChooser';
import {WORKSPACE_NAMES, WORKSPACE_GLYPHS} from '../WorkspaceChooser';
import {APPLICATION_SIDEBAR_ACTION,APPLICATION_SIDEBAR_SLOT} from '../../hooks/useApplicationSidebarHost';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';

type Destination = Workspace | 'home' | 'hub' | 'administration';
type Props = {
  current: string;
  granted: readonly Workspace[];
  administrator: boolean;
  onNavigate: (destination: Destination) => void;
};
const NARROW = '(max-width: 960px)';

/**
 * Stellar-only primary application navigation. The router supplies already
 * authorized and visible workspaces; this component never reads cached grants
 * or invents destinations. It is not mounted in the legacy themes.
 *
 * Mobile uses an inert, closed drawer so hidden routes cannot receive focus.
 * KITE portals its workflow navigation into this same sidebar. Opaque-origin
 * media players retain their internal library and transport controls.
 */
export function StellarRail({current,granted,administrator,onNavigate}:Props) {
  const [isMobile,setIsMobile] = useState(
    () => typeof window !== 'undefined' && Boolean(window.matchMedia?.(NARROW).matches)
  );
  const [open,setOpen] = useState(false);
  const triggerRef=useRef<HTMLButtonElement>(null);
  const closeRef=useRef<HTMLButtonElement>(null);
  const railRef=useRef<HTMLElement>(null);
  const openedRef=useRef(false);
  useMobileBackLayer(isMobile&&open,()=>setOpen(false),'stellar-navigation');

  useLayoutEffect(()=>{
    if(!isMobile||!open)return;
    const root=railRef.current?.parentElement;
    const siblings=[...(root?.children??[])].filter((node):node is HTMLElement=>node instanceof HTMLElement && !node.matches('.stellar-rail,.stellar-rail-trigger,.stellar-rail-scrim') && !node.hasAttribute('inert'));
    siblings.forEach(node=>node.setAttribute('inert',''));
    const previous=document.body.style.overflow;
    document.body.style.overflow='hidden';
    return()=>{siblings.forEach(node=>node.removeAttribute('inert'));document.body.style.overflow=previous;};
  },[isMobile,open]);

  useEffect(()=>{
    const media=window.matchMedia?.(NARROW);
    if(!media)return;
    const update=()=>{
      setIsMobile(media.matches);
      if(!media.matches){
        // A desktop rail is always visible. Do not carry its former modal
        // state into the next phone layout or focus a hidden drawer trigger.
        setOpen(false);
        openedRef.current=false;
        if(document.activeElement===closeRef.current){
          railRef.current?.querySelector<HTMLButtonElement>('.stellar-rail-nav button[aria-current="page"],.stellar-rail-nav button')?.focus();
        }
      }
    };
    update();
    media.addEventListener?.('change',update);
    return()=>media.removeEventListener?.('change',update);
  },[]);
  useEffect(()=>setOpen(false),[current]);
  useEffect(()=>{
    if(!isMobile)return;
    if(open){
      openedRef.current=true;
      closeRef.current?.focus();
    }else if(openedRef.current){
      openedRef.current=false;
      triggerRef.current?.focus();
    }
  },[open,isMobile]);
  useEffect(()=>{
    if(!open || !isMobile)return;
    const keyboard=(event:KeyboardEvent)=>{
      if(event.key==='Escape'){event.preventDefault();setOpen(false);return;}
      if(event.key!=='Tab')return;
      const buttons=Array.from(railRef.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')??[]);
      if(!buttons.length)return;
      const first=buttons[0],last=buttons[buttons.length-1];
      if(!first||!last)return;
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
    };
    document.addEventListener('keydown',keyboard);
    return()=>document.removeEventListener('keydown',keyboard);
  },[open,isMobile]);

  const performAction=useCallback((action?:()=>void)=>{
    if(action&&isMobile&&open){
      openedRef.current=false;
      setOpen(false);
      requestAnimationFrame(()=>{triggerRef.current?.focus();action();});
    }else{setOpen(false);action?.();}
  },[isMobile,open]);
  useEffect(()=>{
    const rail=railRef.current;
    const close=(event:Event)=>performAction((event as CustomEvent<{action?:()=>void}>).detail?.action);
    rail?.addEventListener(APPLICATION_SIDEBAR_ACTION,close);
    return()=>rail?.removeEventListener(APPLICATION_SIDEBAR_ACTION,close);
  },[performAction]);
  const navigate=(dest:Destination)=>{setOpen(false);onNavigate(dest);};
  return <>
    <button ref={triggerRef} type="button" className={`stellar-rail-trigger${open ? ' is-open' : ''}`}
      aria-label="Open navigation" aria-controls="stellar-primary-nav"
      aria-expanded={open} onClick={()=>setOpen(value=>!value)}>
      <Glyph name="menu" size={20}/>
    </button>
    {isMobile && open && <button type="button" className="stellar-rail-scrim"
      aria-label="Dismiss navigation" onClick={()=>setOpen(false)}/>}
    <aside ref={railRef} className={`stellar-rail${open?' is-open':''}`}
      data-testid="stellar-navigation-rail" aria-label="SterlingHQ navigation"
      role={isMobile?'dialog':undefined} aria-modal={isMobile&&open?true:undefined}
      aria-hidden={isMobile && !open} inert={isMobile && !open}>
      <div className="stellar-rail-brand">
        <span className="stellar-rail-logo"><SterlingLogo size={29}/></span>
        <div><strong>{BRAND_WORDMARK}</strong><small>YOUR WORKSPACE</small></div>
        <button ref={closeRef} type="button" className="stellar-rail-close"
          aria-label="Close navigation" onClick={()=>setOpen(false)}>
          <Glyph name="close" size={18}/>
        </button>
      </div>
      <div className="stellar-rail-group-label">WORKSPACES</div>
      <nav id="stellar-primary-nav" className="stellar-rail-nav"
        aria-label="Accessible workspaces">
        <button type="button" aria-current={current==='home'?'page':undefined}
          onClick={()=>navigate(administrator?'hub':'home')}>
          <Glyph name="home" size={19}/><span>Home</span>
        </button>
        {granted.map(feature=><button key={feature} type="button"
          aria-current={current===feature?'page':undefined}
          onClick={()=>navigate(feature)}>
          <Glyph name={WORKSPACE_GLYPHS[feature]} size={19}/>
          <span>{WORKSPACE_NAMES[feature]}</span>
        </button>)}
        {administrator && <button type="button" aria-current={current==='administration'?'page':undefined}
          onClick={()=>navigate('administration')}>
          <Glyph name="settings" size={19}/><span>Manage</span>
        </button>}
      </nav>
      {current==='kite'&&granted.includes('kite')&&<section id={APPLICATION_SIDEBAR_SLOT}
        className="stellar-kite-sidebar" aria-label={`${WORKSPACE_NAMES.kite} workspace navigation`}/>}
      <div className="stellar-rail-bottom">
        <button type="button" className="stellar-rail-switch" onClick={()=>performAction(()=>window.dispatchEvent(new Event('sterling-open-profile')))}>
          <Glyph name="user" size={18}/><span>Account &amp; appearance</span>
        </button>
      </div>
    </aside>
  </>;
}
