import {Glyph} from '../art/glyphs/Glyph';
import {useAppearance} from '../appearance/store';
import {requestInterfaceModeChange} from '../appearance/interfaceMode';

export function InterfaceModeButton({className, compact = false}: {className: string; compact?: boolean}) {
  const current = useAppearance(state => state.settings.interfaceMode);
  const next = current === 'new' ? 'classic' : 'new';
  const label = next === 'new' ? 'New UI' : 'Classic';
  const action = next === 'new' ? 'Switch to the new interface' : 'Switch to the Classic interface';
  return <button type="button" className={className} aria-label={action} title={action}
    onClick={() => requestInterfaceModeChange(next)}>
    <Glyph name={next === 'new' ? 'sparkles' : 'layers'} size={16}/>
    {!compact && <span>{label}</span>}
  </button>;
}
