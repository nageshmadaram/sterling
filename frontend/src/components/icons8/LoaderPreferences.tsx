import { useState } from 'react';
import { useIcons8Experience, type LoaderMode } from '../../store/useIcons8Experience';
import { Icons8Loader } from './Icons8Loader';
import { loaderAnimationsFor, type LoaderWorkspace } from './loaderLibrary';
import { ClayView } from '../../art/clay/ClayView';
import { clayScene } from '../../art/clay/scenes';
import './icons8Loader.css';

const MODES: { id: LoaderMode; label: string; art: boolean; words: boolean }[] = [
  { id: 'both', label: 'Illustration + words', art: true, words: true },
  { id: 'illustration', label: 'Illustration', art: true, words: false },
  { id: 'words', label: 'Words', art: false, words: true },
  { id: 'simple', label: 'Simple', art: false, words: false },
];
const WORKSPACES: { id: LoaderWorkspace; label: string }[] = [
  { id: 'kite', label: 'KITE' },
  { id: 'radio', label: 'Echo' },
  { id: 'tv', label: 'Space' },
];

/** Loading-screen preferences: what shows, and whether the art varies. */
export function LoaderPreferences() {
  const { options, update } = useIcons8Experience();
  const [tab, setTab] = useState<LoaderWorkspace>('kite');
  const sample = clayScene(loaderAnimationsFor('radio')[0]?.id ?? '');
  const library = loaderAnimationsFor(tab);
  const favourite = options.loaderFavourites[tab] || library[0]?.id;
  const usesArt = options.loaderMode === 'both' || options.loaderMode === 'illustration';
  const previewKey = [options.loaderMode, options.loaderVariety, favourite, tab].join('|');

  return (
    <section className="i8lp" aria-labelledby="i8lp-title">
      <div>
        <h4 id="i8lp-title">Loading screens</h4>
        <small>Animated 3D scenes and friendly words that match the workspace you open.</small>
      </div>
      <div className="i8lp-modes" role="radiogroup" aria-label="Loading screen style">
        {MODES.map(mode => (
          <button key={mode.id} type="button" role="radio" aria-checked={options.loaderMode === mode.id}
            className="i8lp-mode" onClick={() => update({ loaderMode: mode.id })}>
            <span className="i8lp-glyph" aria-hidden="true">
              {mode.art && sample && <ClayView scene={sample} size={28} still />}
              {mode.words && <i />}
              {!mode.art && !mode.words && <span className="i8l-spinner" style={{ width: 16, height: 16, borderWidth: 2 }} />}
            </span>
            {mode.label}
          </button>
        ))}
      </div>
      {usesArt && (
        <>
          <div className="i8lp-variety" role="radiogroup" aria-label="Animation variety">
            <button type="button" role="radio" aria-checked={options.loaderVariety === 'shuffle'} onClick={() => update({ loaderVariety: 'shuffle' })}>
              Shuffle library
            </button>
            <button type="button" role="radio" aria-checked={options.loaderVariety === 'single'} onClick={() => update({ loaderVariety: 'single' })}>
              One favourite
            </button>
          </div>
          <small>
            {options.loaderVariety === 'shuffle'
              ? 'Every animation plays once before any repeats, so each load looks different.'
              : 'The same animation every time. Pick one for each workspace.'}
          </small>
          {options.loaderVariety === 'single' && (
            <>
              <div className="i8lp-tabs" role="tablist" aria-label="Workspace">
                {WORKSPACES.map(ws => (
                  <button key={ws.id} type="button" role="tab" aria-selected={tab === ws.id} onClick={() => setTab(ws.id)}>{ws.label}</button>
                ))}
              </div>
              <div className="i8lp-grid" role="radiogroup" aria-label={`Favourite ${WORKSPACES.find(w => w.id === tab)?.label} animation`}>
                {library.map(item => (
                  <button key={item.id} type="button" role="radio" aria-checked={favourite === item.id} title={item.title} aria-label={item.title}
                    className="i8lp-pick" onClick={() => update({ loaderFavourites: { ...options.loaderFavourites, [tab]: item.id } })}>
                    {clayScene(item.id) && <ClayView scene={clayScene(item.id)!} still />}
                  </button>
                ))}
              </div>
            </>
          )}
        </>
      )}
      <div className="i8lp-preview" aria-label="Preview">
        <Icons8Loader key={previewKey} workspace={tab} size="small" text="Preview" />
      </div>
    </section>
  );
}
