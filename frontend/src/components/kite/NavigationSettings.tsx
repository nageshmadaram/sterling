import { NavigationIcon } from './NavigationIcon';
import {DesktopBookmarksSettings} from './DesktopBookmarksSettings';
import {PinnedNavigationSettings} from './PinnedNavigationSettings';
import { useExperienceOptions, NAV_OPTIONS } from '../../store/useExperienceOptions';

const ALWAYS_VISIBLE = new Set(['connect', 'help', 'changelog', 'todo', 'pr-report', 'release-tracker']);

export function NavigationSettings() {
  const { options, update } = useExperienceOptions();
  const visibleOrder=options.navOrder.filter(id=>id!=='release-tracker'&&(options.extendedVersionEnabled||id!=='options-intelligence'));

  const move = (id: string, delta: number) => {
    const order=[...options.navOrder];
    const current=visibleOrder.indexOf(id);
    const next=current+delta;
    if(current<0||next<0||next>=visibleOrder.length)return;
    // Move only visible destinations; extended-only saved positions survive Classic.
    const positions=order.flatMap((value,index)=>visibleOrder.includes(value)?[index]:[]);
    const visible=[...visibleOrder];
    [visible[current],visible[next]]=[visible[next],visible[current]];
    positions.forEach((position,index)=>{order[position]=visible[index];});
    update({navOrder:order});
  };

  return (
    <section className="appearance-settings sterling-nav-settings" aria-label="Navigation options">
      <header className="sterling-nav-settings-header">
        <h3>Navigation &amp; shortcuts</h3>
        <p>Choose shortcut visibility and order. Unchecked pages disappear from left navigation, including Pinned and navigation search. This only changes visibility, not access permissions.</p>
      </header>
      <section className="sterling-nav-settings-card" aria-labelledby="navigation-left-links">
        <h4 id="navigation-left-links">Left navigation destinations</h4>
        <p>Organize workspaces and research links without affecting desktop docks.</p>
      <div className="sterling-nav-settings-list" role="list" aria-label="Navigation destinations">
        {visibleOrder.map((id, index) => (
          <div className="sterling-nav-settings-row" role="listitem" key={id}>
            <label className="sterling-nav-settings-label">
              <input
                type="checkbox"
                checked={!options.navHidden.includes(id)}
                disabled={ALWAYS_VISIBLE.has(id)}
                aria-describedby={ALWAYS_VISIBLE.has(id) ? `nav-always-${id}` : undefined}
                onChange={event => update({
                  navHidden: event.target.checked
                    ? options.navHidden.filter(value => value !== id)
                    : [...options.navHidden, id],
                })}
              />
              <NavigationIcon id={id} size={17} />
              <span>{NAV_OPTIONS.find(option => option[0] === id)?.[1] ?? id}</span>
              {/* Described, not named: the checkbox stays "Settings", not "Settings Always shown". */}
              {ALWAYS_VISIBLE.has(id) && <small id={`nav-always-${id}`} aria-hidden="true">Always shown</small>}
            </label>
            <div className="sterling-nav-settings-actions">
              <button type="button" title="Move up" aria-label={`Move ${id} up`}
                disabled={index === 0 || (id === 'changelog' || id === 'todo' || id === 'pr-report')} onClick={() => move(id, -1)}>
                <NavigationIcon id="move-up" size={16} />
              </button>
              <button type="button" title="Move down" aria-label={`Move ${id} down`}
                disabled={index === visibleOrder.length - 1 || (id === 'changelog' || id === 'todo' || id === 'pr-report')} onClick={() => move(id, 1)}>
                <NavigationIcon id="move-down" size={16} />
              </button>
            </div>
          </div>
        ))}
      </div>
      <button type="button" className="bac-btn sterling-nav-settings-restore"
        onClick={() => update({ navOrder: NAV_OPTIONS.map(option => option[0]), navHidden: [] })}>
        Restore navigation
      </button>
      </section>
      <section className="sterling-nav-settings-card" aria-label="Desktop bookmark preferences">
        <DesktopBookmarksSettings/>
      </section>
      <section className="sterling-nav-settings-card" aria-label="Pinned drawer preferences">
        <PinnedNavigationSettings/>
      </section>
    </section>
  );
}
