/** Public presentation preference only; never store credentials or authorization state here. */
export type LoginPresentation = 'classic' | 'experience';
export const LOGIN_PRESENTATION_KEY = 'sterling.login.presentation.v1';

export function readLoginPresentation(): LoginPresentation {
  for (const store of [() => window.localStorage, () => window.sessionStorage]) {
    try {
      const value = store().getItem(LOGIN_PRESENTATION_KEY);
      if (value === 'classic' || value === 'experience') return value;
    } catch { /* Restricted storage never prevents authentication. */ }
  }
  return 'classic';
}

export function saveLoginPresentation(choice: LoginPresentation): void {
  for (const store of [() => window.localStorage, () => window.sessionStorage]) {
    try { store().setItem(LOGIN_PRESENTATION_KEY, choice); }
    catch { /* Choice remains active in memory for this page. */ }
  }
}
