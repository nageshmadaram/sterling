import {NavigationIcon} from './NavigationIcon';
import {
  DEFAULT_PINNED_NAVIGATION,
  NAV_OPTIONS,
  canOpenKiteNavigation,
  useExperienceOptions,
} from '../../store/useExperienceOptions';

/** Manage left-drawer shortcuts independently of desktop header and mobile footer. */
export function PinnedNavigationSettings() {
  const options=useExperienceOptions(state=>state.options);
  const update=useExperienceOptions(state=>state.update);
  const eligible=NAV_OPTIONS.filter(([id])=>id!=='release-tracker' && canOpenKiteNavigation(id,options));
  const labels=new Map<string,string>(eligible.map(([id,label]):[string,string]=>[id,label]));
  const selected=options.pinnedNavigation.filter(id=>labels.has(id));
  const available=eligible.filter(([id])=>!selected.includes(id));
  const move=(id:string,delta:-1|1)=>{
    const next=[...options.pinnedNavigation];
    const current=next.indexOf(id),target=current+delta;
    if(current<0||target<0||target>=next.length)return;
    [next[current],next[target]]=[next[target],next[current]];
    update({pinnedNavigation:next});
  };
  return <section className="appearance-settings sterling-nav-settings" aria-label="Pinned drawer shortcuts">
    <h3>Pinned drawer shortcuts</h3>
    <p>Pinned opens expanded in the left navigation. Changes here do not alter desktop bookmarks or mobile bottom navigation.</p>
    <div className="sterling-nav-settings-list" role="list" aria-label="Pinned destinations">
      {selected.map((id,index)=><div className="sterling-nav-settings-row" role="listitem" key={id}>
        <span className="sterling-nav-settings-label"><NavigationIcon id={id} size={17}/><span>{labels.get(id)}</span></span>
        <div className="sterling-nav-settings-actions">
          <button type="button" aria-label={`Move pinned ${id} up`} disabled={index===0}
            onClick={()=>move(id,-1)}><NavigationIcon id="move-up" size={16}/></button>
          <button type="button" aria-label={`Move pinned ${id} down`} disabled={index===selected.length-1}
            onClick={()=>move(id,1)}><NavigationIcon id="move-down" size={16}/></button>
          <button type="button" aria-label={`Remove pinned ${id}`}
            onClick={()=>update({pinnedNavigation:options.pinnedNavigation.filter(value=>value!==id)})}>Remove</button>
        </div>
      </div>)}
    </div>
    <label htmlFor="sterling-pinned-add">Add a pinned destination</label>
    <select id="sterling-pinned-add" aria-label="Add pinned destination" value=""
      onChange={event=>{
        const id=event.currentTarget.value;
        if(labels.has(id) && !options.pinnedNavigation.includes(id))
          update({pinnedNavigation:[...options.pinnedNavigation,id]});
      }}>
      <option value="">Choose a destination</option>
      {available.map(([id,label])=><option key={id} value={id}>{label}</option>)}
    </select>
    <button type="button" className="bac-btn sterling-nav-settings-restore"
      onClick={()=>update({pinnedNavigation:[...DEFAULT_PINNED_NAVIGATION]})}>Restore pinned shortcuts</button>
  </section>;
}
