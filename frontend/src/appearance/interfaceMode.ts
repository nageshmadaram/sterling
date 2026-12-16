import {hasUnsavedDraft} from '../components/kite/config/unsavedDraftGuard';
import {useAppearance, type InterfaceMode} from './store';

export function requestInterfaceModeChange(mode: InterfaceMode): boolean {
  const current = useAppearance.getState().settings.interfaceMode;
  if (current === mode) return true;
  if (hasUnsavedDraft() && !window.confirm('You have unsaved settings changes. Switch interface and discard them?')) return false;
  useAppearance.getState().update({interfaceMode: mode});
  return true;
}
