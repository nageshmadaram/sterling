import {NavigationIcon} from './NavigationIcon';
import {
  DEFAULT_DESKTOP_BOOKMARKS,
  NAV_OPTIONS,
  canOpenKiteNavigation,
  useExperienceOptions,
} from '../../store/useExperienceOptions';

/** Configure only the existing desktop header shortcut row. No dock/layout state. */
export function DesktopBookmarksSettings() {
  const options=useExperienceOptions(state=>state.options);
  const update=useExperienceOptions(state=>state.update);
  const eligible=NAV_OPTIONS.filter(([id])=>id!=='release-tracker' && canOpenKiteNavigation(id,options));
  const registered=new Map<string,string>(eligible.map(([id,label]):[string,string]=>[id,label]));
  const selected=options.desktopBookmarks.filter(id=>registered.has(id));
  const available=eligible.filter(([id])=>!selected.includes(id));
  const move=(id:string,delta:-1|1)=>{
    const next=[...options.desktopBookmarks];
    const index=next.indexOf(id);
    if(index<0||index+delta<0||index+delta>=next.length)return;
    [next[index],next[index+delta]]=[next[index+delta],next[index]];
    update({desktopBookmarks:next});
  };
  return <section className="appearance-settings sterling-nav-settings" aria-label="Desktop bookmarks">
    <h3>Desktop horizontal bookmarks</h3>
    <p>Reorder or remove shortcuts from the existing desktop icon row. Removing a shortcut does not revoke page access or change your mobile bottom bar.</p>
    <div className="sterling-nav-settings-list" role="list" aria-label="Desktop bookmarked destinations">
      {selected.map((id,index)=><div className="sterling-nav-settings-row" role="listitem" key={id}>
        <span className="sterling-nav-settings-label"><NavigationIcon id={id} size={17}/><span>{registered.get(id)}</span></span>
        <div className="sterling-nav-settings-actions">
          <button type="button" title="Move bookmark up" aria-label={`Move desktop ${id} up`}
            disabled={index===0} onClick={()=>move(id,-1)}><NavigationIcon id="move-up" size={16}/></button>
          <button type="button" title="Move bookmark down" aria-label={`Move desktop ${id} down`}
            disabled={index===selected.length-1} onClick={()=>move(id,1)}><NavigationIcon id="move-down" size={16}/></button>
          <button type="button" aria-label={`Remove desktop ${id}`}
            onClick={()=>update({desktopBookmarks:options.desktopBookmarks.filter(value=>value!==id)})}>Remove</button>
        </div>
      </div>)}
    </div>
    <label htmlFor="sterling-desktop-bookmark-add">Add a desktop bookmark</label>
    <select id="sterling-desktop-bookmark-add" aria-label="Add desktop bookmark" value=""
      onChange={event=>{
        const id=event.currentTarget.value;
        if(registered.has(id) && !options.desktopBookmarks.includes(id))
          update({desktopBookmarks:[...options.desktopBookmarks,id]});
      }}>
      <option value="">Choose a destination</option>
      {available.map(([id,label])=><option key={id} value={id}>{label}</option>)}
    </select>
    <button type="button" className="bac-btn sterling-nav-settings-restore"
      onClick={()=>update({desktopBookmarks:[...DEFAULT_DESKTOP_BOOKMARKS]})}>Restore desktop bookmarks</button>
  </section>;
}
