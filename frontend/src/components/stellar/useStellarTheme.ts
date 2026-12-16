import {useAppearance} from '../../appearance/store';

/** The interface edition is independent from the selected colour theme. */
export function useStellarTheme() {
  return useAppearance(state => state.settings.interfaceMode === 'new');
}
