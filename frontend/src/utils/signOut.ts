import {clearAuthTokens,clearBrowserNavigationSession} from './auth';
import {resetSignedOutBrowserRoute} from './authNavigation';

/** Local sign-out is distinct from the server's revoke-all endpoint.
 * Device push cleanup is attempted before removing the credentials it needs;
 * an unreachable service must never keep this browser signed in. */
export async function signOutThisBrowser(disconnectDevice: () => Promise<void>): Promise<void> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    await Promise.race([
      disconnectDevice(),
      new Promise<void>(resolve => { timer = setTimeout(resolve, 2000); }),
    ]);
  }
  catch { /* unsubscribe is best effort; local identity must still be removed */ }
  finally {
    clearTimeout(timer);
    clearAuthTokens();
    await clearBrowserNavigationSession();
    // Drop the previous account's page and account-sheet URL before reload.
    resetSignedOutBrowserRoute();
  }
}
