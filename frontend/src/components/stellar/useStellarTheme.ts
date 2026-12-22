import {useAppearance} from '../../appearance/store';
import {useEditionStore} from '../../studio/editionStore';

/** The interface edition is independent from the selected colour theme. */
export function useStellarTheme() {
  const current=useAppearance(state => state.settings.interfaceMode === 'new');
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  return studio||current;
}
