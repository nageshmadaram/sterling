import {useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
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
  useNavigationSwipe(true,open,drawerRef,()=>setOpen(true),close);
  useMobileBackLayer(open,close,'classic-mobile-navigation');
  useModalLayer(open,drawerRef,close);
  useEffect(()=>{
    window.addEventListener('sterling-home',close);
    return()=>window.removeEventListener('sterling-home',close);
  },[]);
  const navigate=(id:string)=>{
    const destination=eligible.find(item=>item.id===id);
    if(!destination)return;
    close();onNavClick(destination.id);
  };
  const account=(section:'navigation'|'appearance'|'profile')=>{
    close();
    requestAnimationFrame(()=>window.dispatchEvent(
      new CustomEvent('sterling-open-profile',{detail:{section}})));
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
            <strong>Navigation</strong>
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
              const items=eligible.filter(item=>(group.ids as readonly string[]).includes(item.id));
              return items.length>0&&<details className="sterling-classic-nav-group" key={group.label}>
                <summary>{group.label}<Glyph name="chevron-down" size={15}/></summary>
                <div>{links(items)}</div>
              </details>;
            })}
          </nav>
          <section className="sterling-classic-nav-actions" aria-label="Navigation and account settings">
            <button type="button" onClick={()=>account('navigation')}>
              <Glyph name="settings" size={18}/><span>Customize navigation & shortcuts</span>
            </button>
            <button type="button" onClick={()=>account('appearance')}>
              <Glyph name="sparkles" size={18}/><span>Appearance Studio</span>
            </button>
            <button type="button" onClick={()=>account('profile')}>
              <Glyph name="user" size={18}/><span>Profile & account</span>
            </button>
            <button type="button" onClick={()=>{close();requestAnimationFrame(openKiteStatusCard);}}>
              <Glyph name="shield" size={18}/><span>Broker connection</span>
            </button>
          </section>
        </aside>
      </div>,document.body)}
  </>;
}
