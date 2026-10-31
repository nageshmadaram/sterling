import { useKiteAccounts } from '../../hooks/useKite';
import { KITE_WEB_URL } from './orderTicket';

/** Fail closed: only an active account that says it is paper may modify orders or GTTs here. */
export function useIsLiveKiteAccount(): boolean {
  const { data } = useKiteAccounts();
  const active = data?.accounts?.find((a) => a.id === data.active_id);
  return active?.is_paper !== true;
}

export const LIVE_ONLY_IN_KITE = 'On a live account Sterling sends only new orders and full exits. Modify orders and GTTs in Kite.';
export { KITE_WEB_URL };
