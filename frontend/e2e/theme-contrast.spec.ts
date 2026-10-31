import { expect, test } from '@playwright/test';
import { auditVisibleThemeContrast } from './fixtures/themeContrastAudit';

// TV/Radio iframe content here is a fixture; the real player is separately
// covered by e2e/media/spotify.spec.ts and requires actual-media review.
for (const route of ['/', '/kite', '/administration', '/tv', '/radio'] as const) {
  for (const mode of ['light', 'dark', 'europe'] as const) {
    for (const width of [390, 1440] as const) {
      test('theme '+mode+' '+width+'px route '+route, async ({page}, info) => {
        const admin = route === '/administration';
        await page.setViewportSize({width,height:900});
        await page.addInitScript((theme) => {
          localStorage.setItem('sterling_theme', theme === 'europe' ? 'light' : theme);
          if (theme === 'europe') localStorage.setItem('sterling_appearance_v1', JSON.stringify({
            base: 'light', preset: 'europe', font: 'preset', motion: 'system',
            background: 'plain', corners: 'preset', accent: '', favorites: []
          }));
          localStorage.setItem('sterling_theme_default_migrated_v1', 'true');
          sessionStorage.setItem('sterling.auth.access', 'theme-audit-fixture');
        }, mode);
        let preferences: Record<string,string> = {
          sterling_theme: mode === 'europe' ? 'light' : mode,
          sterling_theme_default_migrated_v1: 'true',
          ...(mode === 'europe' ? { sterling_appearance_v1: JSON.stringify({
            base: 'light', preset: 'europe', font: 'preset', motion: 'system',
            background: 'plain', corners: 'preset', accent: '', favorites: []
          }) } : {}),
        };
        await page.route('**/api/v1/**', async request => {
          const pathname = new URL(request.request().url()).pathname;
          if (pathname === '/api/v1/auth/preferences' && request.request().method() === 'PATCH') {
            preferences = {...preferences,...request.request().postDataJSON()?.values};
            return request.fulfill({json:{initialized:true,values:preferences}});
          }
          const data = pathname === '/api/v1/auth/me'
            ? {user_id:'theme-audit',username:'Theme audit',role:admin?'admin':'user',administrator:admin,features:{kite:true,radio:true,tv:true},policy_revision:1}
            : pathname === '/api/v1/auth/preferences' ? {initialized:true,values:preferences}
            : pathname === '/api/v1/auth/profile' ? {username:'Theme audit',display_name:'Theme audit'}
            : pathname === '/api/v1/settings/capabilities' ? {
                user_id:'theme-audit',revision:1,administrator:admin,active:true,
                sections:{brokers:{visible:admin,grants:[]},telegram:{visible:admin,grants:[]},integrations:{visible:admin,grants:[]}}
              }
            : pathname === '/api/v1/admin/directory' ? {users:[],brokers:[],current_user_id:'theme-audit'}
            : pathname === '/api/v1/admin/access-requests' ? {requests:[]}
            : pathname === '/api/v1/kite/accounts' ? {accounts:[],active_account_id:null}
            : pathname === '/api/v1/kite/telegram/targets' ? {targets:[]}
            : null;
          if (/\/media\/(tv|radio)\/access$/.test(pathname)) {
            return request.fulfill({json:{document_url:pathname.replace('access','document')}});
          }
          if (/\/media\/(tv|radio)\/document$/.test(pathname)) {
            return request.fulfill({contentType:'text/html',body:'<!doctype html><html><body>Fixture only: not a player visual audit</body></html>'});
          }
          return data ? request.fulfill({json:data}) : request.fulfill({status:503,json:{detail:'No live services in UI fixture'}});
        });
        await page.routeWebSocket('**/api/v1/stream/ws**', socket=>socket.onMessage(()=>{}));
        const pageErrors: string[] = [];
        page.on('pageerror',error=>pageErrors.push(error.message));
        await page.goto(route);
        await expect(page.locator('html')).toHaveAttribute('data-theme',mode === 'europe' ? 'light' : mode,{timeout:30000});
        await expect(page.locator('html')).toHaveAttribute('data-appearance',mode === 'europe' && route === '/kite' ? 'europe' : 'default',{timeout:30000});
        await expect(page.locator('.workspace-shell')).toBeVisible({timeout:30000});
        // Computed style, not merely a saved preference: Europe must be active
        // only on the actual KITE page and absent on media/admin/home routes.
        const euroPresentation = await page.evaluate(() => {
          const style = getComputedStyle(document.documentElement);
          return {
            optionSelected: style.getPropertyValue('--kite-europe-option-selected').trim(),
            shadow: style.getPropertyValue('--kite-europe-shadow-lg').trim(),
            ordersStatus: style.getPropertyValue('--kite-europe-danger-bg').trim(),
          };
        });
        if (mode === 'europe' && route === '/kite') {
          expect(euroPresentation.optionSelected).toBeTruthy();
          expect(euroPresentation.shadow).toBeTruthy();
          expect(euroPresentation.ordersStatus).toBeTruthy();
        } else {
          expect(euroPresentation, 'No Europe style leakage outside selected KITE appearance').toEqual({
            optionSelected: '', shadow: '', ordersStatus: '',
          });
        }
        await expect(page.getByRole('heading',{name:'Access could not be verified'})).toHaveCount(0);
        // Prevent screenshotting the initial loading curtain instead of the app.
        if (route === '/') await expect(page.locator('main.workspace-launcher')).toBeVisible({timeout:30000});
        else if (route === '/administration') await expect(page.locator('main.administration.admin-directory')).toBeVisible({timeout:30000});
        else if (route === '/kite') await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
        else await expect(page.locator('.workspace-media-layer[data-active="true"]')).toBeVisible({timeout:30000});
        const screenshot = info.outputPath('theme-'+(route==='/'?'home':route.slice(1))+'-'+mode+'-'+width+'.png');
        await page.screenshot({path:screenshot,fullPage:true});
        await info.attach('rendered-screenshot',{path:screenshot,contentType:'image/png'});
        // Synthetic fixture timing evidence only: not real-device performance certification.
        // Keeping each route/theme/viewport measurement beside its contrast screenshot
        // makes regressions easier to triage without inventing a performance budget.
        const timing = await page.evaluate(() => {
          const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined;
          const fcp = performance.getEntriesByType('paint').find(entry => entry.name === 'first-contentful-paint');
          return {
            domContentLoadedMs: navigation?.domContentLoadedEventEnd ?? null,
            loadEventMs: navigation?.loadEventEnd ?? null,
            firstContentfulPaintMs: fcp?.startTime ?? null,
          };
        });
        await info.attach('synthetic-fixture-navigation-timing',{
          body:Buffer.from(JSON.stringify({route,mode,width,scope:'mocked-auth-and-API-fixture',...timing},null,2)),
          contentType:'application/json',
        });
        const report = await page.evaluate(auditVisibleThemeContrast);
        await info.attach('computed-contrast',{body:Buffer.from(JSON.stringify({
          route,mode,width,scope:route==='/tv'||route==='/radio'?'shell-only/fixture-media':'rendered-shell',
          ...report
        },null,2)),contentType:'application/json'});
        expect.soft(pageErrors,'Uncaught browser exceptions').toEqual([]);
        expect.soft(report.checked,'At least one visible text element must have been measured').toBeGreaterThan(0);
        expect(report.violations.slice(0,60),JSON.stringify({route,mode,width,checked:report.checked,unknown:report.unknown,total:report.violations.length})).toEqual([]);
        // Regression: the Europe preset must actually be reachable from KITE,
        // not merely registered in an unused React component.
        if (route === '/kite' && mode === 'light') {
          if (width > 900) {
            await page.getByRole('button',{name:'Choose theme'}).click();
            await expect(page.getByRole('menuitemradio',{name:/Europe/})).toBeVisible();
            await page.getByRole('menuitemradio',{name:/Europe/}).click();
          } else {
            await page.getByRole('button',{name:'Menu'}).click();
            await expect(page.getByRole('button',{name:/Europe/})).toBeVisible();
            await page.getByRole('button',{name:/Europe/}).click();
          }
          await expect(page.locator('html')).toHaveAttribute('data-appearance','europe');
          await expect.poll(()=>page.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--kite-europe-option-selected').trim())).not.toBe('');
          expect(pageErrors,'Theme selection must not cause runtime errors').toEqual([]);
        }
      });
    }
  }
}
