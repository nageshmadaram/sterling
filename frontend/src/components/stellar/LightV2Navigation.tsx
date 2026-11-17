import {useEffect, useId, useMemo, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useExperienceOptions, canOpenKiteNavigation} from '../../store/useExperienceOptions';
import {useKiteSettings} from '../../store/useKiteSettings';
import {toggleKiteStatusCard} from '../../store/useKiteStatusCardStore';
import {readControlPage} from '../../control/navigation';
import type {NavItem} from '../kite/KiteLayout';
import {WORKSPACE_GLYPHS, WORKSPACE_NAMES, type Workspace} from '../WorkspaceChooser';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import {stellarModules, STELLAR_NAV_GROUPS} from './stellarNavigation';
import {useStellarPreferences} from './stellarPreferences';
import '../../styles/lightV2.css';

type Destination = Workspace | 'home' | 'hub' | 'administration' | 'github';
type Props = {
  current: string;
  session: SessionPolicy;
  githubAllowed: boolean;
  allowed: boolean;
  onNavigate: (next:Destination) => boolean | void;
  onChoose: () => void;
};
const workspaces:Workspace[]=['kite','radio','tv'];
function initialModule(): NavItem {
  const page=readControlPage();
  if(page&&canOpenKiteNavigation(page,useExperienceOptions.getState().options))return page;
  try {const saved=JSON.parse(sessionStorage.getItem('sterling.page.workspace.nav')||'null');
    if(canOpenKiteNavigation(saved,useExperienceOptions.getState().options))return saved;} catch {}
  const fallback=useKiteSettings.getState().defaultSection||'dashboard';
  return canOpenKiteNavigation(fallback,useExperienceOptions.getState().options)?fallback:'dashboard';
}
const currentLabel=(current:string)=>current==='home'?'Workspace overview':
  current==='administration'?'Administration':current==='github'?'GitHub':
  WORKSPACE_NAMES[current as Workspace]||'Sterling';

export function LightV2Navigation({current,session,githubAllowed,allowed,onNavigate,onChoose}:Props){
  const [open,setOpen]=useState(false);
  const [query,setQuery]=useState('');
  const [toolsOpen,setToolsOpen]=useState(false);
  const [activeModule,setActiveModule]=useState<NavItem>(initialModule);
  const panel=useRef<HTMLElement>(null);
  const id=useId();
  const preferences=useStellarPreferences();
  const options=useExperienceOptions(s=>s.options);
  const canKite=!!session.features.kite && session.visibility?.kite!==false;
  const modules=useMemo(()=>stellarModules(options.navHidden,options.navOrder,options.extendedVersionEnabled),[options.navHidden,options.navOrder,options.extendedVersionEnabled]);
  const close=()=>{setOpen(false);setQuery('');};
  useModalLayer(open,panel,close);
  useMobileBackLayer(open,close,'light-v2-navigation');
  useEffect(()=>{close();},[current]);
  useEffect(()=>{
    const handler=(event:Event)=>{
      const next=(event as CustomEvent).detail;
      if(canOpenKiteNavigation(next,useExperienceOptions.getState().options))setActiveModule(next);
    };
    window.addEventListener('kite-page-changed',handler);
    window.addEventListener('sterling-home',close);
    return()=>{window.removeEventListener('kite-page-changed',handler);window.removeEventListener('sterling-home',close);};
  },[]);
  const navigate=(destination:Destination)=>{
    if(destination===current || (destination==='hub'&&current==='home')){close();return;}
    if(onNavigate(destination)!==false)close();
  };
  const choose=()=>{close();requestAnimationFrame(onChoose);};
  const moduleSelect=(module:NavItem)=>{
    if(!canKite||!canOpenKiteNavigation(module,useExperienceOptions.getState().options))return;
    if(current!=='kite'){
      if(onNavigate('kite')===false)return;
      try{sessionStorage.setItem('sterling.page.workspace.nav',JSON.stringify(module));}catch{}
    }
    setActiveModule(module);
    close();
    window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'overview'}));
    window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:module}));
  };
  const openProfile=()=>{close();requestAnimationFrame(()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'profile'}})));};
  const kiteAction=(name:string)=>{close();requestAnimationFrame(()=>window.dispatchEvent(new Event(name)));};
  const brokerStatus=()=>{close();toggleKiteStatusCard();};
  const normalized=query.trim().toLocaleLowerCase();
  const matches=(label:string)=>!normalized||label.toLocaleLowerCase().includes(normalized);
  const available=workspaces.filter(workspace=>session.features[workspace]&&session.visibility?.[workspace]!==false);
  const destinations=[
    {id:'hub' as Destination,label:'Home',glyph:'home'},
    ...available.map(w=>({id:w as Destination,label:WORKSPACE_NAMES[w],glyph:WORKSPACE_GLYPHS[w]})),
    ...(githubAllowed?[{id:'github' as Destination,label:'GitHub',glyph:'connect'}]:[]),
    ...(session.administrator?[{id:'administration' as Destination,label:'Administration',glyph:'shield'}]:[]),
  ].filter(item=>matches(item.label));
  const shownModules=current==='kite'&&allowed&&canKite?modules.filter(module=>matches(module.label)):[];
  const noResults=!destinations.length&&!shownModules.length;
  return <>
    <button type="button" className="lightv2-nav-trigger" aria-label="Open navigation" title="Open Sterling navigation" aria-haspopup="dialog" aria-expanded={open} aria-controls={open?id:undefined} onClick={()=>setOpen(true)}>
      <Glyph name="terminal" size={22}/>
    </button>
    {open&&createPortal(<div className="lightv2-nav-backdrop" onPointerDown={event=>{if(event.target===event.currentTarget)close();}}>
      <aside ref={panel} id={id} role="dialog" aria-modal="true" aria-label="Sterling navigation" className="lightv2-nav-drawer" tabIndex={-1}>
        <header className="lightv2-nav-heading">
          <span className="lightv2-nav-emblem"><Glyph name="terminal" size={21}/></span>
          <span className="lightv2-nav-brand"><strong>Sterling</strong><small>LIGHTV2 · CONNECTED WORKSPACE</small></span>
          <button type="button" aria-label="Close navigation" className="lightv2-nav-close" onClick={close}><Glyph name="close" size={20}/></button>
        </header>
        <div className="lightv2-nav-context">
          <span className="lightv2-nav-caption">CURRENT WORKSPACE</span>
          <button type="button" className="lightv2-nav-workspace" onClick={choose} aria-label="Choose workspace">
            <Glyph name="layers" size={18}/><strong>{currentLabel(current)}</strong><Glyph name="chevron-down" size={16}/>
          </button>
          <label className="lightv2-nav-search"><Glyph name="search" size={18}/><input type="search" aria-label="Filter navigation" placeholder="Find a page or module" value={query} onChange={event=>setQuery(event.target.value)}/></label>
        </div>
        <div className="lightv2-nav-scroll">
          {!!destinations.length&&<nav aria-label="Workspaces"><div className="lightv2-nav-caption lightv2-nav-section">WORKSPACES</div>{destinations.map(item=><button type="button" key={item.id} className="lightv2-nav-link" aria-current={item.id===current||(item.id==='hub'&&current==='home')?'page':undefined} onClick={()=>navigate(item.id)}>
            <Glyph name={item.glyph} size={19}/><span>{item.label}</span>{(item.id===current||(item.id==='hub'&&current==='home'))&&<span className="lightv2-nav-active-dot" aria-hidden="true"/>}
          </button>)}</nav>}
          {STELLAR_NAV_GROUPS.map(group=>{
            const items=shownModules.filter(module=>module.group===group);
            if(!items.length)return null;
            const expanded=normalized?true:preferences.expandedGroups[group];
            return <section className="lightv2-nav-group" key={group}>
              <button className="lightv2-nav-group-trigger" type="button" aria-expanded={expanded} aria-controls={id+'-'+group} onClick={()=>preferences.update({expandedGroups:{...preferences.expandedGroups,[group]:!preferences.expandedGroups[group]}})}>
                <Glyph name={group==='Trading'?'activity':group==='Research'?'search':'settings'} size={17}/><span>{group}</span><Glyph name="chevron-down" size={16}/>
              </button>
              <div id={id+'-'+group} hidden={!expanded} className="lightv2-nav-group-items">{items.map(item=><button className="lightv2-nav-link" type="button" key={item.id} aria-current={activeModule===item.id?'page':undefined} onClick={()=>moduleSelect(item.id)}>
                <Glyph name={item.icon} size={18}/><span>{item.label}</span>{activeModule===item.id&&<span className="lightv2-nav-active-dot" aria-hidden="true"/>}
              </button>)}</div>
            </section>;
          })}
          {current==='kite'&&allowed&&!normalized&&<section className="lightv2-nav-group">
            <button className="lightv2-nav-group-trigger" type="button" aria-expanded={toolsOpen} aria-controls={id+'-tools'} onClick={()=>setToolsOpen(value=>!value)}><Glyph name="settings" size={17}/><span>Tools</span><Glyph name="chevron-down" size={16}/></button>
            <div className="lightv2-nav-group-items" hidden={!toolsOpen} id={id+'-tools'}>
              <button type="button" className="lightv2-nav-link" onClick={()=>kiteAction('kite-open-command-palette')}><Glyph name="search" size={18}/><span>Search &amp; commands</span></button>
              <button type="button" className="lightv2-nav-link" onClick={()=>kiteAction('kite-open-customize-layout')}><Glyph name="layers" size={18}/><span>Customize layout</span></button>
              <button type="button" className="lightv2-nav-link" onClick={brokerStatus}><Glyph name="shield" size={18}/><span>Broker status</span></button>
            </div>
          </section>}
          {noResults&&<p className="lightv2-nav-empty">No matching pages. Try another search.</p>}
          {current!=='kite'&&canKite&&!normalized&&<p className="lightv2-nav-hint">Choose KITE to browse its trading, research and system modules.</p>}
        </div>
        <footer className="lightv2-nav-footer">
          <span className="lightv2-nav-session"><span className="lightv2-nav-status-dot"/> Authenticated session</span>
          <button type="button" onClick={openProfile}><Glyph name="user" size={18}/> Profile &amp; appearance <Glyph name="chevron-right" size={16}/></button>
        </footer>
      </aside>
    </div>,document.body)}
  </>;
}
