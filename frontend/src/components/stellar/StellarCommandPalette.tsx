import {useEffect, useMemo, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {useModalLayer} from '../../hooks/useModalLayer';
import {StellarEmpty} from './StellarUI';
import {useStudioSurface} from '../../studio/useStudioSurface';
import {StudioCommandHeader} from '../../studio/arc/StudioNavigationDialog';

export type StellarCommand = {id: string; title: string; description: string; group: string; icon: string; run: () => void};
export function StellarCommandPalette({open, onClose, commands, workspace='ARC'}: {open: boolean; onClose: () => void; commands: StellarCommand[];workspace?:string}) {
  const surface=useStudioSurface();
  const studio=surface['data-edition']==='studio'&&workspace==='ARC';
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const panel = useRef<HTMLDivElement>(null);
  useModalLayer(open, panel, onClose);
  useEffect(()=>{if(open&&studio)panel.current?.querySelector<HTMLInputElement>('input')?.focus();},[open,studio]);
  useEffect(() => {if (open) {setQuery(''); setSelected(0);}}, [open]);
  const matches = useMemo(() => {
    if (!open) return [];
    const words = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return commands;
    return commands.filter(command => {
      const text = `${command.title} ${command.description} ${command.group}`.toLocaleLowerCase();
      return words.every(word => text.includes(word));
    });
  }, [commands, open, query]);
  const active = Math.min(selected, Math.max(0, matches.length - 1));
  useEffect(() => {
    if (open) panel.current?.querySelector(`[data-command-index="${active}"]`)?.scrollIntoView({block:'nearest'});
  }, [active, open, query]);
  if (!open) return null;
  const run = (command: StellarCommand) => {onClose(); requestAnimationFrame(command.run);};
  return createPortal(<div {...surface} data-studio-navigation={studio?'arc':undefined} className="st-modal-backdrop st-command-backdrop" onClick={event => {if (event.target === event.currentTarget) onClose();}}>
    <div ref={panel} role="dialog" aria-modal="true" aria-label="SterlingHQ command palette" className="st-command" tabIndex={-1}>
      {studio&&<StudioCommandHeader title="Search ARC" onClose={onClose}/>}
      <div className="st-command-search"><Glyph name="search" size={20}/><input role="combobox" aria-label="Search SterlingHQ" aria-autocomplete="list" aria-expanded="true" aria-controls="stellar-command-results" aria-activedescendant={matches[active] ? `st-command-${matches[active].id}` : undefined} value={query} onChange={event => {setQuery(event.target.value); setSelected(0);}} placeholder={studio?'Search ARC':'Search workspaces, tools and actions…'} onKeyDown={event => {
        if (event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return;
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {event.preventDefault(); setSelected(matches.length ? (active + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length : 0);}
        if (event.key === 'Enter' && matches[active]) {event.preventDefault(); run(matches[active]);}
      }}/>{!studio&&<button type="button" aria-label="Close command palette" onClick={onClose}><kbd>Esc</kbd></button>}</div>
      <div className="st-command-list" id="stellar-command-results" role="listbox" aria-label="Matching commands">
        {!matches.length && <StellarEmpty icon="search" title="No matching commands" detail="Try a workspace name, a module or an action."/>}
        {matches.map((command, index) => <div key={command.id}>
          {(index === 0 || matches[index - 1].group !== command.group) && <p className="st-command-group">{command.group}</p>}
          <div role="option" id={`st-command-${command.id}`} aria-selected={index === active} data-command-index={index} className="st-command-option" onMouseMove={() => setSelected(index)} onClick={() => run(command)}>
            <span className="st-command-icon"><Glyph name={command.icon} size={18}/></span><span><strong>{command.title}</strong><small>{command.description}</small></span><Glyph name="arrow-right" size={16}/>
          </div>
        </div>)}
      </div>
      <footer><span><kbd>↑</kbd><kbd>↓</kbd> Navigate <kbd>↵</kbd> Open</span><span>{matches.length} commands</span></footer>
    </div>
  </div>, document.body);
}
