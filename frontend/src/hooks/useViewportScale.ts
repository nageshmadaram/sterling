import {useEditionStore} from '../studio/editionStore';
/**
 * Holds the document's scale in sync with the monitor and the user's setting.
 *
 * Mounted once, at the app root. The effect re-runs whenever any of the three
 * inputs change, which covers the settings side; the watcher it installs
 * covers the window side.
 */
import { useEffect } from 'react';
import {useAppearance} from '../appearance/store';
import { useStore } from '../store/useStore';
import { watchViewportScale } from '../styles/applyViewportScale';

export function useViewportScale(): void {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const density = useStore((s) => s.density);
  const userScale = useStore((s) => s.zoomLevel);
  const autoFitPreference = useStore((s) => s.autoFitDensity);
  const interfaceMode = useAppearance(state => state.settings.interfaceMode);
  // The new interface responds to its real viewport instead of fitting the legacy dock canvas.
  const autoFit = interfaceMode === 'new' ? false : autoFitPreference;

  useEffect(
    () => watchViewportScale(() => ({ density, userScale:studio?1:userScale, autoFit:studio?false:autoFit })),
    [density, userScale, autoFit,studio],
  );
}
