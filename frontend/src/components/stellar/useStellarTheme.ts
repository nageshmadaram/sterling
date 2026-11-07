import {useAppearance} from '../../appearance/store';
import {useTheme} from '../../store/useStore';
import {isActiveStellarAppearance} from '../../styles/stellarTheme';

/** Use the same base-theme compatibility rule as the application shell. */
export function useStellarTheme() {
  const preset = useAppearance(state => state.settings.preset);
  const base = useTheme();
  return isActiveStellarAppearance(preset, base);
}
