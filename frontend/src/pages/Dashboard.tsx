import { SimpleTerminal } from './SimpleTerminal';
import { lazy, Suspense } from 'react';
import {useAppearance} from '../appearance/store';
import {useTheme} from '../store/useStore';
import {isActiveWorkbenchAppearance} from '../styles/workbenchTheme';
import { useAppMode } from '../store/useStore';

const Terminal = lazy(async () => ({ default: (await import('./Terminal')).Terminal }));

/**
 * Sterling is an Indian-markets application. The basic workspace hosts the
 * Zerodha/Kite terminal; the pro workspace is the future advanced Indian
 * markets terminal.
 */
export function Dashboard() {
  const appMode = useAppMode();
  const preset = useAppearance(state => state.settings.preset);
  const theme = useTheme();
  if (isActiveWorkbenchAppearance(preset, theme)) return <SimpleTerminal kiteOnly/>;
  if (appMode === 'pro') {
    return <Suspense fallback={<main role="status">Opening terminal…</main>}><Terminal /></Suspense>;
  }
  return <SimpleTerminal kiteOnly />;
}
