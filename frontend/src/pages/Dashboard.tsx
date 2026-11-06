import { SimpleTerminal } from './SimpleTerminal';
import { Terminal } from './Terminal';
import {useAppearance} from '../appearance/store';
import {useTheme} from '../store/useStore';
import {isActiveStellarAppearance} from '../styles/stellarTheme';
import { useAppMode } from '../store/useStore';

/**
 * Sterling is an Indian-markets application. The basic workspace hosts the
 * Zerodha/Kite terminal; the pro workspace is the future advanced Indian
 * markets terminal.
 */
export function Dashboard() {
  const appMode = useAppMode();
  const preset = useAppearance(state => state.settings.preset);
  const theme = useTheme();
  if (isActiveStellarAppearance(preset, theme)) return <SimpleTerminal kiteOnly/>;
  return appMode === 'pro' ? <Terminal /> : <SimpleTerminal kiteOnly />;
}
