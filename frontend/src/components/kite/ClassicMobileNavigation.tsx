import {useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {SterlingLogo} from '../SterlingLogo';
import {useNavigationSwipe} from '../../hooks/useNavigationSwipe';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useModalLayer} from '../../hooks/useModalLayer';
import {NAV_OPTIONS,canOpenKiteNavigation,useExperienceOptions} from '../../store/useExperienceOptions';
import {openKiteStatusCard} from '../../store/useKiteStatusCardStore';
import {NavigationIcon} from './NavigationIcon';
import type {NavItem} from './KiteLayout';

const GROUPS=[
  {label:'Trading',ids:['dashboard','positions','orders','holdings','more']},
  {label:'Research',ids:['pcr','options-intelligence','backtest','data','astro']},
  {label:'System',ids:['connect','help','changelog','todo','pr-report']},
] as const;

/** Accessible discovery drawer for Classic, Magic and Meridian mobile Arc.
 * Stellar/LightV2 already own their mobile drawer; this component is mounted
 * only by the Classic mobile header, without changing any desktop dock.
 */
export function ClassicMobileNavigation({activeNav,onNavClick}:{
  activeNav:NavItem;onNavClick:(nav:NavItem)=>boolean|void;
}){
  const [open,setOpen]=useState(false);
  const drawerRef=useRef<HTMLElement>(null);
  const options=useExperienceOptions(s=>s.options);
  const eligible=NAV_OPTIONS
    .filter(([id])=>id!=='release-tracker'&&canOpenKiteNavigation(id,options))
    .map(([id,label])=>({id,label}));
  // Hidden means "remove from the shortcut rail", not "revoke permission".
  const pinned=options.pinnedNavigation
    .map(id=>eligible.find(page=>page.id===id))
    .filter((page):page is (typeof eligible)[number]=>!!page);
  const close=()=>setOpen(false);
  const [mobile,setMobile]=useState(()=>window.matchMedia?.('(max-width:900px)').matches??false);
  useEffect(()=>{
    const query=window.matchMedia?.('(max-width:900px)');
    const sync=()=>setMobile(query?.matches??false);
    query?.addEventListener?.('change',sync);
    return()=>query?.removeEventListener?.('change',sync);
  },[]);
  useNavigationSwipe(mobile,open,drawerRef,()=>setOpen(true),close);
  useMobileBackLayer(open,close,'classic-mobile-navigation');
  useModalLayer(open,drawerRef,close);
  useEffect(()=>{
    window.addEventListener('sterling-home',close);
    return()=>window.removeEventListener('sterling-home',close);
  },[]);
  const navigate=(id:string)=>{
    const destination=eligible.find(item=>item.id===id);
    if(!destination)return;
    // A rejected navigation (for example, an unsaved trading draft) must
    // keep the current drawer available rather than silently dismissing it.
    if(onNavClick(destination.id)!==false)close();
  };
  const links=(items:typeof eligible)=>items.map(({id,label})=>
    <button key={id} type="button" aria-current={activeNav===id?'page':undefined}
      onClick={()=>navigate(id)}>
      <NavigationIcon id={id} size={18}/><span>{label}</span>
    </button>);
  return <>
    <button type="button" className="sterling-classic-nav-trigger"
      aria-label={open?'Close navigation':'Open navigation'}
      aria-controls="sterling-classic-mobile-navigation" aria-expanded={open}
      title="Navigation and pinned shortcuts" onClick={()=>setOpen(value=>!value)}>
      <Glyph name="nav-breadcrumb" size={21}/>
    </button>
    {open&&createPortal(
      <div className="sterling-classic-nav-backdrop"
        onClick={event=>{if(event.target===event.currentTarget)close();}}>
        <aside ref={drawerRef} id="sterling-classic-mobile-navigation"
          role="dialog" aria-modal="true" tabIndex={-1}
          aria-label="Arc navigation" className="sterling-classic-nav-drawer">
          <header className="sterling-classic-nav-header">
            <span className="sterling-classic-nav-brand"><SterlingLogo size={25}/><strong>Navigation</strong></span>
            <button type="button" aria-label="Close navigation" onClick={close}>
              <Glyph name="close" size={20}/>
            </button>
          </header>
          <nav aria-label="Arc destinations">
            {pinned.length>0&&<details open className="sterling-classic-nav-group"
              aria-label="Pinned shortcuts"><summary>
                <Glyph name="bookmark" size={16}/>Pinned
                <Glyph name="chevron-down" size={15}/>
              </summary><div>{links(pinned)}</div></details>}
            {GROUPS.map(group=>{
              // Pinned destinations appear once, in the expanded Pinned section.
              // Ordinary groups retain every other authorized destination, even if hidden from shortcut rails.
              const items=eligible.filter(item=>(group.ids as readonly string[]).includes(item.id)
                && !options.pinnedNavigation.includes(item.id));
              return items.length>0&&<details className="sterling-classic-nav-group" key={group.label}>
                <summary>{group.label}<Glyph name="chevron-down" size={15}/></summary>
                <div>{links(items)}</div>
              </details>;
            })}
          </nav>
        </aside>
      </div>,document.body)}
  </>;
}
