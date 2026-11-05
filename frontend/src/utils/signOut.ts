import {clearAuthTokens} from './auth';

/** Local sign-out is distinct from the server's revoke-all endpoint.
 * Device push cleanup is attempted before removing the credentials it needs;
 * an unreachable service must never keep this browser signed in. */
export async function signOutThisBrowser(disconnectDevice: () => Promise<void>): Promise<void> {
  try { await disconnectDevice(); }
  catch { /* unsubscribe is best effort; local identity must still be removed */ }
  finally { clearAuthTokens(); }
}
