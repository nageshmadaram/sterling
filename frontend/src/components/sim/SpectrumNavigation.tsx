import {WORKSPACE_NAMES} from '../workspaces/workspaceCatalog';
import { useView, type AppView } from '../../store/useViewStore';
import { useExperienceOptions, type SpectrumProduct } from '../../store/useExperienceOptions';
import { useSimStatus, isOwnerDenied } from '../../hooks/useSim';

export interface SpectrumNavigationProps {
  workspace: 'kite'|'tv'|'radio';
  onSelect: (workspace: 'kite'|'tv'|'radio', view?: AppView) => void;
}

/** Destination visibility never authorizes Simulation or broker orders. */
export function SpectrumNavigation({ workspace, onSelect }: SpectrumNavigationProps) {
  const options = useExperienceOptions(s => s.options);
  const view = useView();
  const status = useSimStatus();
  const simulationAllowed = view === 'simulation' || status.isSuccess ||
    (status.isError && !isOwnerDenied(status.error));
  const visible = options.spectrumVisible;
  const selected = options.spectrumOrder.filter(key => visible[key]);
  const navigable = selected.filter(key => key !== 'simulation' || simulationAllowed);
  const current: SpectrumProduct = workspace === 'radio' ? 'radio' : workspace === 'tv' ? 'tv' :
    view === 'simulation' ? 'simulation' : 'kite';
  const active = navigable.includes(current) ? current : navigable[0] || selected[0] || 'kite';
  const navigate = (key: SpectrumProduct) =>
    key === 'tv' ? onSelect('tv') : key === 'radio' ? onSelect('radio') : onSelect('kite', key === 'simulation' ? 'simulation' : 'live');
  const label = (key: SpectrumProduct) =>
    key === 'tv' ? (options.tvLabel === 'TV' ? 'Space' : options.tvLabel) :
    key === 'radio' ? (options.radioLabel === 'Radio' ? 'Echo' : options.radioLabel) :
    key === 'simulation' ? 'Simulation' : WORKSPACE_NAMES.kite;

  if (options.spectrumLayout === 'cycle') {
    const currentLabel = label(active);
    return <div className="spectrum-cycle-group">
      <span data-testid="spectrum-active-label" data-active-view={active === 'simulation' ? 'simulation' : 'live'}
        className="mobile-view-toggle unified-view-toggle spectrum-active-label" aria-current="page">
        {currentLabel}
      </span>
      <button type="button" data-testid="spectrum-cycle-switch"
        className="spectrum-cycle-action" aria-label={`Switch workspace from ${currentLabel}`}
        title={selected.includes('simulation') && !simulationAllowed
          ? 'Simulation unavailable: owner authorization required. Other selected workspaces remain available.'
          : navigable.length > 1 ? 'Switch to next selected workspace' : currentLabel}
        disabled={navigable.length < 2}
        onClick={() => navigate(navigable[(navigable.indexOf(active) + 1) % navigable.length])}>
        <span aria-hidden="true">⇄</span>
      </button>
    </div>;
  }
  return <>{selected.map(key => current === key
    ? <span key={key} className="mobile-view-toggle unified-view-toggle spectrum-active-label"
        data-testid={`spectrum-${key}-tab`} aria-current="page">{label(key)}</span>
    : <button key={key} type="button"
        className="mobile-view-toggle unified-view-toggle"
        data-testid={`spectrum-${key}-tab`}
        aria-label={label(key)} title={key === 'simulation' && !simulationAllowed ?
          'Simulation requires owner authorization' : label(key)}
        disabled={key === 'simulation' && !simulationAllowed}
        onClick={() => navigate(key)}>{label(key)}</button>)}</>;
}
