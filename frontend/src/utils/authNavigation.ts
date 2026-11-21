/** Browser UI routes are not user credentials. Never inherit the prior account's
 * route, Account/Sessions sheet, or pending workspace navigation at a fresh login.
 * These helpers touch no broker credentials or server-side access controls. */
export const FRESH_LOGIN_CHOOSER_KEY = 'sterlingFreshLoginChooser';

export function resetSignedOutBrowserRoute(): void {
  try {
    window.sessionStorage.removeItem('sterling.page.workspace.nav');
    window.sessionStorage.removeItem('sterling.page.workspace.nav.pending');
    window.localStorage.removeItem('sterling_current_workspace');
  } catch { /* Restricted storage cannot prevent signing out. */ }
  window.history.replaceState({}, '', '/login?sterling_login=1');
}

/** Called only after successful MFA and a verified /auth/me response. */
export function enterFreshLoginWorkspaceChooser(): void {
  window.history.replaceState({[FRESH_LOGIN_CHOOSER_KEY]:true}, '', '/hub');
}

export function isFreshLoginWorkspaceChooser(): boolean {
  return window.history.state?.[FRESH_LOGIN_CHOOSER_KEY] === true;
}

export function consumeFreshLoginWorkspaceChooser(): void {
  if (!isFreshLoginWorkspaceChooser()) return;
  const state={...window.history.state};
  delete state[FRESH_LOGIN_CHOOSER_KEY];
  window.history.replaceState(state, '', window.location.href);
}
