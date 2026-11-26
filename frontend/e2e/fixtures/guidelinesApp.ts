import type { Page } from '@playwright/test';

export type GuidelineTheme = 'light' | 'lightv2' | 'dark' | 'europe' | 'magic' | 'magic-dark' | 'stellar' | 'stellar-dark' | 'sterling-control' | 'sterling-control-dark' | 'meridian' | 'meridian-dark';
export async function mockGuidelinesApp(page: Page, theme: GuidelineTheme, admin = false, login = false, enhanced = true, extraPreferences: Record<string,string> = {}, grants: {kite:boolean;radio:boolean;tv:boolean} = {kite:true,radio:true,tv:true}, releasesAccess: boolean = admin) {
  const base = theme === 'dark' || theme.endsWith('-dark') ? 'dark' : 'light';
  const preferences: Record<string, string> = {
    sterling_theme: base, sterling_theme_default_migrated_v1: 'true',
    sterling_appearance_v1: JSON.stringify({ startScreen: 'overview', interfaceGuidelines: enhanced, base, preset: theme === 'light' || theme === 'dark' ? '' : theme,
      font: 'preset', motion: 'system', background: 'plain', corners: 'preset', accent: '', favorites: [] }),
    ...extraPreferences,
  };
  await page.addInitScript(values => {
    if (window.top !== window) return;
    sessionStorage.setItem('sterling.auth.access', 'guidelines-fixture-token');
    for (const [key, value] of Object.entries(values)) if(localStorage.getItem(key)===null) localStorage.setItem(key, value);
  }, preferences);
  // Every API and WebSocket request is intercepted. No real accounts or orders.
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/v1/auth/preferences' && route.request().method() === 'PATCH')
      Object.assign(preferences, route.request().postDataJSON()?.values || {});
    const data = path === '/api/v1/auth/me'
      ? { user_id: 'guidelines', username: 'Guidelines', role: admin ? 'admin' : 'user', administrator: admin,
          features: grants, policy_revision:1 }
      : path === '/api/v1/auth/preferences' ? {initialized:true,values:preferences}
      : path === '/api/v1/auth/profile' ? {username:'Guidelines',display_name:'Guidelines'}
      : path === '/api/v1/settings/capabilities' ? {user_id:'guidelines',revision:1,administrator:admin,active:true,
          sections:{brokers:{visible:admin,grants:[]},telegram:{visible:admin,grants:[]},integrations:{visible:admin,grants:[]},
            // Releases visibility is now a distinct grant, not inherited from integrations.
            releases:{visible:admin||releasesAccess,grants:[]}}}
      : path === '/api/v1/admin/directory' ? {users:[],brokers:[],current_user_id:'guidelines'}
      : path === '/api/v1/admin/access-requests' ? {requests:[]}
      : path === '/api/v1/kite/accounts' ? {accounts:[],active_account_id:null}
      : path === '/api/v1/kite/telegram/targets' ? {targets:[]} : null;
    if (login && path === '/api/v1/auth/me') return route.fulfill({status:401,json:{detail:'Sign in'}});
    if (/\/media\/(tv|radio)\/access$/.test(path))
      return route.fulfill({json:{document_url:path.replace('access','document')}});
    if (/\/media\/(tv|radio)\/document$/.test(path))
      return route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="en"><head><title>Media fixture</title></head><body><main><h1>Fixture player</h1><p>Media playback is covered separately.</p></main></body></html>'});
    return data ? route.fulfill({json:data}) : route.fulfill({status:503,json:{detail:'No live service in guidelines fixture'}});
  });
  await page.routeWebSocket('**/api/v1/stream/ws**', socket => socket.onMessage(() => {}));
}
