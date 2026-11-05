import {useEffect, useState} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';
import {SterlingLogo} from '../SterlingLogo';
import type {Workspace} from '../WorkspaceChooser';
import {WORKSPACE_NAMES, WORKSPACE_GLYPHS} from '../WorkspaceChooser';

type Destination = Workspace | 'home' | 'hub' | 'administration';
type Props = {
  current: string;
  granted: readonly Workspace[];
  administrator: boolean;
  onNavigate: (destination: Destination) => void;
  onOpenChooser: () => void;
};
const NARROW = '(max-width: 960px)';

/**
 * Stellar-only primary application navigation. The router supplies already
 * authorized and visible workspaces; this component never reads cached grants
 * or invents destinations. It is not mounted in the legacy themes.
 *
 * Mobile uses an inert, closed drawer so hidden routes cannot receive focus.
 * The trading dashboard and opaque-origin media players remain the owners of
 * their own internal navigation.
 */
export function StellarRail({current,granted,administrator,onNavigate,onOpenChooser}:Props) {
  const [isMobile,setIsMobile] = useState(
    () => typeof window !== 'undefined' && Boolean(window.matchMedia?.(NARROW).matches)
  );
  const [open,setOpen] = useState(false);

  useEffect(()=>{
    const media=window.matchMedia?.(NARROW);
    if(!media)return;
    const update=()=>setIsMobile(media.matches);
    update();
    media.addEventListener?.('change',update);
    return()=>media.removeEventListener?.('change',update);
  },[]);
  useEffect(()=>setOpen(false),[current]);
  useEffect(()=>{
    if(!open || !isMobile)return;
    const escape=(event:KeyboardEvent)=>{
      if(event.key==='Escape'){event.preventDefault();setOpen(false);}
    };
    document.addEventListener('keydown',escape);
    return()=>document.removeEventListener('keydown',escape);
  },[open,isMobile]);

  const navigate=(dest:Destination)=>{setOpen(false);onNavigate(dest);};
  return <>
    <button type="button" className={`stellar-rail-trigger${open ? ' is-open' : ''}`}
      aria-label="Open Stellar navigation" aria-controls="stellar-primary-nav"
      aria-expanded={open} onClick={()=>setOpen(value=>!value)}>
      <Glyph name="menu" size={20}/>
    </button>
    {isMobile && open && <button type="button" className="stellar-rail-scrim"
      aria-label="Dismiss Stellar navigation" onClick={()=>setOpen(false)}/>}
    <aside className={`stellar-rail${open?' is-open':''}`}
      data-testid="stellar-navigation-rail" aria-label="Stellar application sidebar"
      aria-hidden={isMobile && !open} inert={isMobile && !open}>
      <div className="stellar-rail-brand">
        <span className="stellar-rail-logo"><SterlingLogo size={29}/></span>
        <div><strong>STERLING</strong><small>STELLAR WORKSPACE</small></div>
        <button type="button" className="stellar-rail-close"
          aria-label="Close Stellar navigation" onClick={()=>setOpen(false)}>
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
      <div className="stellar-rail-bottom">
        <button type="button" className="stellar-rail-switch" onClick={()=>{
          setOpen(false);onOpenChooser();
        }}>
          <Glyph name="workspace-switch" size={18}/>
          <span>Switch workspace</span>
          <Glyph name="chevron-right" size={15}/>
        </button>
        <p>Only workspaces authorized for this account are listed.</p>
      </div>
    </aside>
  </>;
}
