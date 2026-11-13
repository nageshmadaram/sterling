import { useStore } from '../store/useStore';
import { stopRetryLoop } from './preferences';

/** Attempt a single server-side session revocation, then clear local state. */
export async function signOutAndRevoke(): Promise<boolean> {
  const {apiHost, authToken} = useStore.getState();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  let revoked = false;
  try {
    if (authToken) {
      const response = await fetch(`${apiHost}/api/v1/auth/logout`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${authToken}` },
        signal: controller.signal,
      });
      revoked = response.ok;
    }
  } catch {
    // The user can sign out locally during an outage, but must be told that
    // server-side revocation could not be confirmed.
  } finally {
    clearTimeout(timeout);
    if (useStore.getState().authToken === authToken) {
      stopRetryLoop();
      useStore.getState().setSession('', '');
    }
  }
  return revoked;
}
