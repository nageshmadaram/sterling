import {useStellarPreferences} from '../components/stellar/stellarPreferences';
import {useEffect,useId,useRef,useState} from 'react';
import {Glyph} from '../art/glyphs/Glyph';
import {CONTROL_GROUPS,type ControlDestination} from './navigation';
export function ControlNavigation({items,current,module,onNavigate,preserveCustomOrder=false}:{preserveCustomOrder?:boolean;items:ControlDestination[];current:string;module:string;onNavigate:(item:ControlDestination)=>void}) {
  const prefix=useId();
  const [query,setQuery]=useState('');
  const preferences=useStellarPreferences();
  const expanded=preferences.controlGroups;
  const setExpanded=(update:(previous:Record<string,boolean>)=>Record<string,boolean>)=>preferences.update({controlGroups:update(useStellarPreferences.getState().controlGroups)});
  const matches=items.filter(d=>`${d.label} ${d.description} ${d.group}`.toLowerCase().includes(query.trim().toLowerCase()));
  const sections=preserveCustomOrder ? ['Home','Your shortcuts',...CONTROL_GROUPS.filter(g=>g!=='Home')] : [...CONTROL_GROUPS];
  const isActive=(d:ControlDestination)=>d.workspace===current && (!d.module || d.module===module);
  // Groups stay collapsed on first mount, including the current page group.
  // Subsequent navigation reveals the selected destination for orientation.
  const priorRoute=useRef({current,module});
  useEffect(()=>{
    const changed=priorRoute.current.current!==current||priorRoute.current.module!==module;
    priorRoute.current={current,module};
    if(!changed)return;
    const selected=items.find(isActive);
    if(selected)setExpanded(prev=>({...prev,[preserveCustomOrder&&selected.module?'Your shortcuts':selected.group]:true}));
  },[current,module]);
  return <div className="control-navigation">
    <label className="control-nav-filter"><Glyph name="search" size={16}/><span className="st-sr-only">Filter navigation</span><input name="navigation-filter" aria-label="Filter navigation" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Find a destination" type="search"/></label>
    <nav aria-label="Application navigation">
      {sections.map(group=>{
        const destinations=matches.filter(d=>group==='Your shortcuts'?!!d.module:d.group===group&&(!preserveCustomOrder||!d.module));
        if(!destinations.length)return null;
        // Ordinary groups begin collapsed even when they contain one item;
        // Pinned is the sole initially expanded section in the outer shell.
        const grouped=true;
        const open=!grouped || query.trim().length>0 || expanded[group]!==false;
        return <div className="control-nav-group" data-active={destinations.some(isActive)||undefined} key={group}>
          {grouped && <button type="button" className="control-nav-group-toggle" aria-expanded={open} aria-controls={`${prefix}-${group.replace(/\W/g,'')}`} title={group} onClick={()=>setExpanded(prev=>({...prev,[group]:!open}))}><span>{group}</span><Glyph name={open?'chevron-down':'chevron-right'} size={14}/></button>}
          <div id={`${prefix}-${group.replace(/\W/g,'')}`} hidden={!open}>
            {destinations.map(d=><a key={d.id} href={d.href} title={`${d.label} — ${d.description}`} aria-label={d.label} aria-current={isActive(d)?'page':undefined} onClick={event=>{if(event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;event.preventDefault();onNavigate(d);}}><Glyph name={d.icon} size={18}/><span>{d.label}</span></a>)}
          </div>
        </div>;
      })}
      {!matches.length&&<p className="control-nav-empty" role="status">No matching destinations.</p>}
    </nav>
  </div>;
}
