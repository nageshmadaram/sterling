import {useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {SterlingLogo} from '../SterlingLogo';
import {WORKSPACE_GLYPHS} from '../workspaces/workspaceCatalog';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useNavigationSwipe} from '../../hooks/useNavigationSwipe';

export type LegacyDestination='hub'|'kite'|'radio'|'tv'|'github'|'administration';
type Props={
  current:string;
  granted:{kite:boolean;radio:boolean;tv:boolean};
  administrator:boolean;
  githubAllowed:boolean;
  onNavigate:(destination:LegacyDestination)=>boolean|void;
  onInformation:(page:'help'|'about')=>boolean|void;
  onChoose:()=>void;
};

/** Access-filtered left drawer for Classic header pages outside Arc.
 * Arc retains its existing native desktop docks and separate nav ownership.
 */
export function LegacyWorkspaceNavigation({
  current,granted,administrator,githubAllowed,onNavigate,onInformation,onChoose,
}:Props){
  const [open,setOpen]=useState(false);
  const [mobile,setMobile]=useState(()=>window.matchMedia?.('(max-width:960px)').matches??false);
  const drawerRef=useRef<HTMLElement>(null);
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
  const navigate=(next:LegacyDestination)=>{if(onNavigate(next)!==false)close();};
  const information=(page:'help'|'about')=>{if(onInformation(page)!==false)close();};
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
    {open&&createPortal(<div className="sterling-classic-nav-backdrop"
      onClick={event=>{if(event.target===event.currentTarget)close();}}>
      <aside ref={drawerRef} id="sterling-legacy-navigation" tabIndex={-1}
        role="dialog" aria-modal="true" aria-label="SterlingHQ navigation"
        className="sterling-classic-nav-drawer sterling-legacy-nav-drawer">
        <header className="sterling-classic-nav-header">
          <span className="sterling-classic-nav-brand"><SterlingLogo size={25}/><strong>Navigation</strong></span>
          <button type="button" aria-label="Close navigation" onClick={close}><Glyph name="close" size={20}/></button>
        </header>
        <nav aria-label="SterlingHQ destinations">
          <section className="sterling-legacy-nav-group" aria-label="Workspaces">
            <h2>Workspaces</h2>
            <button type="button" aria-current={current==='home'||current==='hub'?'page':undefined}
              onClick={()=>navigate('hub')}><Glyph name="home" size={18}/><span>Overview</span></button>
            {workspaces.filter(item=>item.available).map(item=><button key={item.id}
              type="button" aria-current={current===item.id?'page':undefined}
              onClick={()=>navigate(item.id)}><Glyph name={item.icon} size={18}/><span>{item.label}</span></button>)}
            {administrator&&<button type="button" aria-current={current==='administration'?'page':undefined}
              onClick={()=>navigate('administration')}><Glyph name="shield" size={18}/><span>Administration</span></button>}
            {githubAllowed&&<button type="button" aria-current={current==='github'?'page':undefined}
              onClick={()=>navigate('github')}><Glyph name="connect" size={18}/><span>Releases</span></button>}
          </section>
          <section className="sterling-legacy-nav-group" aria-label="Information">
            <h2>Information</h2>
            <button type="button" onClick={()=>information('help')}><Glyph name="help" size={18}/><span>Help &amp; access</span></button>
            <button type="button" onClick={()=>information('about')}><Glyph name="info" size={18}/><span>About SterlingHQ</span></button>
            <button type="button" onClick={()=>{close();onChoose();}}><Glyph name="layers" size={18}/><span>Choose workspace</span></button>
          </section>
        </nav>
      </aside>
    </div>,document.body)}
  </>;
}
