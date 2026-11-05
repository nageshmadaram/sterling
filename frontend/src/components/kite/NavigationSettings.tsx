import { NavigationIcon } from './NavigationIcon';
import { useExperienceOptions, NAV_OPTIONS } from '../../store/useExperienceOptions';

const ALWAYS_VISIBLE = new Set(['connect', 'help', 'changelog', 'todo', 'pr-report']);

export function NavigationSettings() {
  const { options, update } = useExperienceOptions();

  const move = (id: string, delta: number) => {
    const order = [...options.navOrder];
    const current = order.indexOf(id);
    const next = current + delta;
    if (current < 0 || next < 0 || next >= order.length) return;
    [order[current], order[next]] = [order[next], order[current]];
    update({ navOrder: order });
  };

  return (
    <section className="appearance-settings sterling-nav-settings" aria-label="Navigation options">
      <h3>Navigation &amp; shortcuts</h3>
      <p>Choose which destinations appear and their order. Settings, Help, Release notes, To-do and Pull Requests remain accessible. To-do and Pull Requests always follow Release notes.</p>
      <div className="sterling-nav-settings-list" role="list" aria-label="Navigation destinations">
        {options.navOrder.map((id, index) => (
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
                disabled={index === options.navOrder.length - 1 || (id === 'changelog' || id === 'todo' || id === 'pr-report')} onClick={() => move(id, 1)}>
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
  );
}
