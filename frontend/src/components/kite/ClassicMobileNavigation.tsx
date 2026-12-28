import {useEffect,useRef,useState} from 'react';
import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import {Glyph} from '../../art/glyphs/Glyph';
import {useNavigationSwipe} from '../../hooks/useNavigationSwipe';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useModalLayer} from '../../hooks/useModalLayer';
import {NAV_OPTIONS,canOpenKiteNavigation,useExperienceOptions} from '../../store/useExperienceOptions';
import {NavigationIcon} from './NavigationIcon';
import type {NavItem} from './KiteLayout';
import './ClassicMobileNavigation.css';

const GROUPS=[
  {id:'trading',label:'Trading',ids:['dashboard','positions','orders','holdings','more']},
  {id:'research',label:'Research',ids:['pcr','backtest','data','astro']},
  {id:'system',label:'System',ids:['changelog','todo','pr-report']},
] as const;
const FOOTER_IDS=new Set<string>(['connect','help']);
type SectionId='pinned'|'trading'|'research'|'system';
type AccordionState=Record<SectionId,boolean>;
const ACCORDION_STORAGE_KEY='sterling:classic-mobile-drawer:expanded:v3';
const DEFAULT_ACCORDIONS:AccordionState={
  pinned:true,trading:false,research:false,system:false,
};
// Persist only explicit booleans and tolerate disabled/private browser storage.
// This is per-browser UI preference; it never alters account permissions.
function readAccordions():AccordionState{
  if(typeof window==='undefined')return {...DEFAULT_ACCORDIONS};
  try{
    const data=JSON.parse(window.localStorage.getItem(ACCORDION_STORAGE_KEY)||'null');
    if(!data || typeof data!=='object' || Array.isArray(data))return {...DEFAULT_ACCORDIONS};
    const result={...DEFAULT_ACCORDIONS};
    (Object.keys(result) as SectionId[]).forEach(id=>{
      if(typeof data[id]==='boolean')result[id]=data[id];
    });
    return result;
  }catch{return {...DEFAULT_ACCORDIONS};}
}

/** The portalled drawer intentionally covers the application's bottom dock.
 * Restrict only to the visible browser viewport (keyboard / browser chrome),
 * never to .mobile-pane-tabs or an assumed application dock height. */
type DrawerViewport={top:number;height:number};
export function measureClassicDrawerViewport():DrawerViewport{
  if(typeof window==='undefined')return {top:0,height:0};
  const visual=window.visualViewport;
  return {
    top:Math.max(0,Math.round(visual?.offsetTop??0)),
    height:Math.max(0,Math.floor(visual?.height??window.innerHeight)),
  };
}

/** Classic/Magic/Meridian mobile-only discovery drawer. The route owner,
 * authorization gates, desktop docks and bottom navigation are unchanged. */
export type WorkspaceDrawerDestination={id:string;label:string;icon:string;current?:boolean;onSelect:()=>boolean|void};
type ClassicNavigationProps=
  | {activeNav:NavItem;onNavClick:(nav:NavItem)=>boolean|void;onSearch?:()=>void;workspaceDestinations?:never}
  | {workspaceDestinations:readonly WorkspaceDrawerDestination[];activeNav?:never;onNavClick?:never;onSearch?:never};
export function ClassicMobileNavigation({activeNav,onNavClick,onSearch,workspaceDestinations}:ClassicNavigationProps){
  const workspaceMode=workspaceDestinations!==undefined;
  const [open,setOpen]=useState(false);
  const [leaving,setLeaving]=useState(false);
  const [query,setQuery]=useState('');
  const [expanded,setExpanded]=useState<AccordionState>(readAccordions);
  const [searchFocused,setSearchFocused]=useState(false);
  const [drawerViewport,setDrawerViewport]=useState<DrawerViewport>(measureClassicDrawerViewport);
  useEffect(()=>{
    try{window.localStorage.setItem(ACCORDION_STORAGE_KEY,JSON.stringify(expanded));}
    catch{/* Storage may be unavailable; the drawer remains functional. */}
  },[expanded]);
  const [online,setOnline]=useState(()=>typeof navigator!=='undefined' && navigator.onLine);
  const drawerRef=useRef<HTMLElement>(null);
  const options=useExperienceOptions(s=>s.options);
  const updateOptions=useExperienceOptions(s=>s.update);
  const eligible=NAV_OPTIONS
    .filter(([id])=>!workspaceMode&&id!=='release-tracker'&&canOpenKiteNavigation(id,options))
    .map(([id,label])=>({id,label}));
  // A hidden shortcut remains discoverable. Never turn a preference into a grant.
  const pinned=options.pinnedNavigation
    .map(id=>eligible.find(page=>page.id===id))
    .filter((page):page is (typeof eligible)[number]=>!!page);
  const trimmed=query.trim().toLocaleLowerCase();
  const results=trimmed
    ?eligible.filter(page=>page.label.toLocaleLowerCase().includes(trimmed)||
      page.id.toLocaleLowerCase().includes(trimmed))
    :[];
  const close=()=>{if(open)setLeaving(true);setOpen(false);};
  const launch=()=>{
    setQuery('');
    setSearchFocused(false);
    setLeaving(false);
    setDrawerViewport(measureClassicDrawerViewport());
    // Never override persisted accordion choices when reopening the drawer.
    setOpen(true);
  };
  const showing=open||leaving;

  // The Classic navigation owner may mount outside phone viewports.
  // Never activate global touch-edge gestures on desktop.
  const [mobile,setMobile]=useState(()=>typeof window!=='undefined' &&
    (window.matchMedia?.('(max-width:900px)').matches??false));
  useEffect(()=>{
    const media=window.matchMedia?.('(max-width:900px)');
    const sync=()=>setMobile(media?.matches??false);
    media?.addEventListener?.('change',sync);
    return()=>media?.removeEventListener?.('change',sync);
  },[]);
  // Keep the full-screen overlay aligned on desktop and when mobile
  // browser chrome, orientation or the soft keyboard changes. The underlying
  // bottom bar is deliberately not measured and remains untouchable while open.
  useEffect(()=>{
    if(!showing)return;
    let frame=0;
    const measure=()=>{
      const next=measureClassicDrawerViewport();
      setDrawerViewport(previous=>previous.top===next.top&&previous.height===next.height
        ?previous:next);
    };
    const schedule=()=>{
      window.cancelAnimationFrame(frame);
      frame=window.requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('resize',schedule);
    window.addEventListener('orientationchange',schedule);
    window.visualViewport?.addEventListener('resize',schedule);
    window.visualViewport?.addEventListener('scroll',schedule);
    return()=>{
      window.cancelAnimationFrame(frame);
      window.removeEventListener('resize',schedule);
      window.removeEventListener('orientationchange',schedule);
      window.visualViewport?.removeEventListener('resize',schedule);
      window.visualViewport?.removeEventListener('scroll',schedule);
    };
  },[showing,mobile]);
  useNavigationSwipe(mobile,open,drawerRef,launch,close);
  useMobileBackLayer(open,close,'classic-mobile-navigation');
  useModalLayer(showing,drawerRef,close);
  useEffect(()=>{
    if(!leaving)return;
    const timer=window.setTimeout(()=>setLeaving(false),200);
    return()=>window.clearTimeout(timer);
  },[leaving]);
  useEffect(()=>{
    window.addEventListener('sterling-home',close);
    return()=>window.removeEventListener('sterling-home',close);
  },[open]);
  useEffect(()=>{
    const sync=()=>setOnline(navigator.onLine);
    window.addEventListener('online',sync);
    window.addEventListener('offline',sync);
    return()=>{window.removeEventListener('online',sync);window.removeEventListener('offline',sync);};
  },[]);

  const navigate=(id:string)=>{
    const destination=eligible.find(item=>item.id===id);
    if(!destination)return;
    // Unsaved trading drafts can veto a route change; retain the drawer.
    if(onNavClick?.(destination.id)!==false)close();
  };
  const togglePin=(id:string)=>{
    const saved=options.pinnedNavigation;
    if(!eligible.some(page=>page.id===id))return;
    updateOptions({pinnedNavigation:saved.includes(id)
      ?saved.filter(value=>value!==id):[...saved,id]});
  };
  const account=(section:'navigation'|'appearance'|'profile')=>{
    close();
    requestAnimationFrame(()=>window.dispatchEvent(
      new CustomEvent('sterling-open-profile',{detail:{section}})));
  };
  const searchSymbols=()=>{
    close();
    requestAnimationFrame(()=>{
      if(onSearch)onSearch();
      else window.dispatchEvent(new Event('kite-open-watchlist-search'));
    });
  };
  // Pinned items are primary shortcuts. Exactly one destination is marked active,
  // even when the same route is visible under an expanded category.
  const activePinnedVisible=expanded.pinned && pinned.some(page=>page.id===activeNav);
  const links=(items:typeof eligible,section='primary')=>items.map(({id,label})=>{
    const current=activeNav===id && (section==='primary'
      || (section==='pinned' ? activePinnedVisible : !activePinnedVisible));
    const isPinned=options.pinnedNavigation.includes(id);
    return <div className="sterling-classic-nav-item" data-current={current} key={id}>
      <button type="button" className="sterling-classic-nav-link"
        aria-current={current?'page':undefined} onClick={()=>navigate(id)}>
        {current&&<span className="sterling-classic-nav-indicator" aria-hidden="true"/>}
        <span className="sterling-classic-nav-icon"><NavigationIcon id={id} size={18}/></span>
        <span className="sterling-classic-nav-label">{label}</span>
      </button>
      <button type="button" className="sterling-classic-nav-pin"
        aria-label={(isPinned?'Unpin ':'Pin ')+label} aria-pressed={isPinned}
        title={(isPinned?'Unpin ':'Pin ')+label} onClick={()=>togglePin(id)}>
        <Glyph name="bookmark" size={14} weight={1.75}/>
      </button>
    </div>;
  });
  const group=(id:string,label:string,items:typeof eligible,divider=false)=>{
    if(items.length===0 && id!=='pinned')return null;
    const sectionId=id as SectionId;
    const isExpanded=expanded[sectionId];
    const headingId='sterling-nav-heading-'+id;
    return <section className="sterling-classic-nav-section" key={id}
      data-group={id} data-expanded={isExpanded} data-divider={divider||undefined}>
      <button type="button" id={headingId} className="sterling-classic-nav-section-toggle"
        aria-expanded={isExpanded} aria-controls={'sterling-nav-content-'+id}
        onClick={()=>setExpanded(previous=>({...previous,[sectionId]:!previous[sectionId]}))}>
        <span>{label}</span><Glyph name="chevron-down" size={14} weight={1.75}/>
      </button>
      <div className="sterling-classic-nav-collapse"
        id={'sterling-nav-content-'+id} role="region" aria-labelledby={headingId}
        aria-hidden={!isExpanded} inert={!isExpanded}>
        <div className="sterling-classic-nav-section-items">
          {items.length ? links(items,id) :
            <button type="button" className="sterling-classic-nav-empty"
              onClick={()=>account('navigation')}>Choose pages to pin</button>}
        </div>
      </div>
    </section>;
  };
  const footer=eligible.filter(page=>FOOTER_IDS.has(page.id));
  const workspaceResults=workspaceDestinations?.filter(item=>!trimmed||item.label.toLocaleLowerCase().includes(trimmed))||[];
  const selectWorkspace=(item:WorkspaceDrawerDestination)=>{if(item.onSelect()!==false)close();};
  return <>
    <button type="button" className="sterling-classic-nav-trigger"
      aria-label={open?'Close navigation':'Open navigation'}
      aria-controls="sterling-classic-mobile-navigation" aria-expanded={open}
      title="Navigation and pinned shortcuts"
      onClick={()=>open?close():launch()}>
      <Glyph name="nav-breadcrumb" size={21}/>
    </button>
    {showing&&createPortal(
      <div className="sterling-classic-nav-backdrop" data-state={open?'open':'closing'}
        style={{top:drawerViewport.top,height:drawerViewport.height}}
        data-covers-bottom-nav="true"
        onClick={event=>{if(event.target===event.currentTarget)close();}}>
        <aside ref={drawerRef} id="sterling-classic-mobile-navigation"
          role="dialog" aria-modal="true" tabIndex={-1}
          aria-label={workspaceMode?'Workspace navigation':'Arc navigation'} className="sterling-classic-nav-drawer"
          data-search-focused={searchFocused}
          data-compact-height={drawerViewport.height<550}>
          <header className="sterling-classic-nav-header">
            <span className="sterling-classic-nav-brand">
              <span className="sterling-classic-nav-mark" aria-hidden="true">&gt;_</span>
              <strong>SterlingHQ</strong>
            </span>
             <button type="button" className="sterling-classic-nav-close"
              aria-label="Close navigation" onClick={close}>
              <Glyph name="close" size={18} weight={1.75}/>
            </button>
          </header>
          <div className="sterling-classic-nav-context">
            <span>YOUR WORKSPACE</span>
            <span className="sterling-classic-nav-network"
              data-online={online} title="Browser network only; broker connection not verified">
              <span className="sterling-classic-nav-network-dot" aria-hidden="true"/>
              {online?'Online':'Offline'}
            </span>
          </div>
          <div className="sterling-classic-nav-search">
            <Glyph name="search" size={17} weight={1.75}/>
            <input type="search" value={query} aria-label="Search navigation pages"
              placeholder={workspaceMode?'Search workspaces...':'Search pages, symbols...'} autoComplete="off"
              autoCapitalize="off" spellCheck={false}
              onFocus={()=>setSearchFocused(true)}
              onBlur={()=>setSearchFocused(false)}
              onChange={event=>setQuery(event.currentTarget.value)}
              onKeyDown={event=>{
                if(event.key!=='Enter')return;
                if(workspaceMode){if(workspaceResults.length===1)selectWorkspace(workspaceResults[0]);return;}
                if(results.length===1)navigate(results[0].id);
                else if(trimmed&&results.length===0)searchSymbols();
              }}/>
            {query&&<button type="button" aria-label="Clear search" onClick={()=>setQuery('')}>
              <Glyph name="close" size={14}/>
            </button>}
          </div>
          <nav className="sterling-classic-nav-main" aria-label={workspaceMode?'Workspace destinations':'Arc destinations'}>
            {workspaceMode?<div className="sterling-classic-nav-results">
              <p className="sterling-classic-nav-caption">{trimmed?(workspaceResults.length?workspaceResults.length+' matching destinations':'No matching destinations'):'Workspaces'}</p>
              {workspaceResults.map(item=><div className="sterling-classic-nav-item" data-current={!!item.current} key={item.id}>
                <button type="button" className="sterling-classic-nav-link" aria-current={item.current?'page':undefined} onClick={()=>selectWorkspace(item)}>
                  {item.current&&<span className="sterling-classic-nav-indicator" aria-hidden="true"/>}
                  <span className="sterling-classic-nav-icon"><Glyph name={item.icon} size={18}/></span>
                  <span className="sterling-classic-nav-label">{item.label}</span>
                </button>
              </div>)}
            </div>:trimmed?<div className="sterling-classic-nav-results">
              <p className="sterling-classic-nav-caption" role="status">
                {results.length===0?'No matching pages':results.length===1?'1 matching page':
                  results.length+' matching pages'}
              </p>
              {links(results)}
              {results.length===0&&<button type="button"
                className="sterling-classic-nav-symbol-search" onClick={searchSymbols}>
                <Glyph name="search" size={18}/><span>Search symbols in watchlist</span>
              </button>}
            </div>:<>
              {group('pinned','Pinned',pinned,true)}
              {GROUPS.map((item,index)=>group(item.id,item.label,
                eligible.filter(page=>(item.ids as readonly string[]).includes(page.id) &&
                  !FOOTER_IDS.has(page.id)),index>0))}
            </>}
          </nav>
          <footer className="sterling-classic-nav-footer" aria-label="Navigation and account settings">
            {!workspaceMode&&<div className="sterling-classic-nav-footer-primary">
              {footer.map(({id,label})=><button type="button" key={id}
                aria-current={id===activeNav && !(trimmed && results.some(page=>page.id===id))?'page':undefined}
                onClick={()=>navigate(id)}>
                {id==='connect'?<Glyph name="settings" size={18} weight={1.75}/>:
                  <NavigationIcon id={id} size={18}/>}
                <span>{label}</span>
              </button>)}
            </div>}
            <div className="sterling-classic-nav-footer-utilities">
              <button type="button" aria-label="Customize navigation & shortcuts"
                title="Customize navigation & shortcuts" onClick={()=>account('navigation')}>
                <Glyph name="settings" size={18}/>
              </button>
            </div>
          </footer>
        </aside>
      </div>,document.body)}
  </>;
}
