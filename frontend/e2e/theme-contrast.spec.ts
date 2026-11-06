import { expect, test } from '@playwright/test';
import { auditVisibleThemeContrast } from './fixtures/themeContrastAudit';

// Europe is KITE-only; Magic and Stellar each have app-wide light/dark variants.
const PRESET_BASE: Record<string, 'light' | 'dark'> = { europe: 'light', magic: 'light', 'magic-dark': 'dark', stellar: 'light', 'stellar-dark': 'dark' };

// TV/Radio iframe content here is a fixture; the real player is separately
// covered by e2e/media/library.spec.ts and requires actual-media review.
for (const route of ['/', '/kite', '/administration', '/tv', '/radio'] as const) {
  for (const mode of ['light', 'dark', 'europe', 'magic', 'magic-dark', 'stellar', 'stellar-dark'] as const) {
    for (const width of [390, 1440] as const) {
      test('theme '+mode+' '+width+'px route '+route, async ({page}, info) => {
        const admin = route === '/administration';
        await page.setViewportSize({width,height:900});
        const base = PRESET_BASE[mode] ?? mode;
        const appearance = PRESET_BASE[mode] ? JSON.stringify({
          base, preset: mode, font: 'preset', motion: 'system',
          background: 'plain', corners: 'preset', accent: '', favorites: []
        }) : null;
        await page.addInitScript(([theme, saved]) => {
          if (window.top !== window) return; // Opaque media frames cannot access localStorage.
          // Seed only once. Reseeding on page.reload() hides persistence
          // bugs and can overwrite a theme that the user just selected.
          if (localStorage.getItem('sterling_theme') === null) localStorage.setItem('sterling_theme', theme);
          if (saved && localStorage.getItem('sterling_appearance_v1') === null)
            localStorage.setItem('sterling_appearance_v1', saved);
          localStorage.setItem('sterling_theme_default_migrated_v1', 'true');
          sessionStorage.setItem('sterling.auth.access', 'theme-audit-fixture');
        }, [base, appearance] as const);
        let preferences: Record<string,string> = {
          sterling_theme: base,
          sterling_theme_default_migrated_v1: 'true',
          ...(appearance ? { sterling_appearance_v1: appearance } : {}),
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
        await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
        await expect(page.locator('#sterling-startup')).toBeHidden();
        const magic = mode === 'magic' || mode === 'magic-dark';
        const stellar = mode === 'stellar' || mode === 'stellar-dark';
        await expect(page.locator('html')).toHaveAttribute('data-theme',base,{timeout:30000});
        await expect(page.locator('html')).toHaveAttribute('data-appearance',magic || stellar ? mode : mode === 'europe' && route === '/kite' ? 'europe' : 'default',{timeout:30000});
        await expect(page.locator('.workspace-shell')).toBeVisible({timeout:30000});
        if (route === '/kite') await expect(page.locator('.kite-dashboard-parity .kd-shell')).toBeVisible();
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
        if (magic || stellar) {
          // Both semantic themes supply neutral KITE presentation hooks on every route.
          expect(euroPresentation.optionSelected).toBeTruthy();
          expect(euroPresentation.shadow).toBeTruthy();
          // Stellar deliberately leaves execution/status tint values unchanged.
          if (magic) expect(euroPresentation.ordersStatus).toBeTruthy();
          else expect(euroPresentation.ordersStatus).toBe('');
          const magicChrome = await page.evaluate(() => {
            const style = getComputedStyle(document.documentElement);
            return { glow: style.getPropertyValue('--accent-glow').trim(), brand: style.getPropertyValue('--k-brand').trim(), kiteOrange: style.getPropertyValue('--k-kite-orange').trim() };
          });
          expect(magicChrome.glow).toBeTruthy();
          // KITE keeps its orange identity; other workspaces adopt the theme action accent.
          if (route === '/kite') expect(magicChrome.brand).toBe(magicChrome.kiteOrange);
          else if (magic || route === '/' || route === '/administration') {
            // Stellar preserves Echo/Space identity; only shared Home/Admin chrome
            // receives the new bronze action color.
            expect(magicChrome.brand).not.toBe(magicChrome.kiteOrange);
          }
        } else if (mode === 'europe' && route === '/kite') {
          expect(euroPresentation.optionSelected).toBeTruthy();
          expect(euroPresentation.shadow).toBeTruthy();
          expect(euroPresentation.ordersStatus).toBeTruthy();
        } else {
          expect(euroPresentation, 'No Europe style leakage outside selected KITE appearance').toEqual({
            optionSelected: '', shadow: '', ordersStatus: '',
          });
        }
        if (stellar && (route === '/kite' || route === '/radio' || route === '/tv')) {
          // SDL identity is intentionally independent of the Stellar bronze.
          // Expected values come from the canonical generated SDL tokens.
          const expected = {
            '/kite': {light:'#e8590c',dark:'#f47a3a'},
            '/radio': {light:'#7c4ddb',dark:'#9b74ea'},
            '/tv': {light:'#0b8cc7',dark:'#38aee3'},
          }[route][mode === 'stellar' ? 'light' : 'dark'];
          const actual = await page.evaluate(() =>
            getComputedStyle(document.documentElement).getPropertyValue('--sdl-accent').trim().toLowerCase()
          );
          expect(actual, route+' must keep its own action identity under Stellar').toBe(expected);
        }
        await expect(page.getByRole('heading',{name:'Access could not be verified'})).toHaveCount(0);
        // Prevent screenshotting the initial loading curtain instead of the app.
        if (route === '/') await expect(page.locator('main.workspace-launcher')).toBeVisible({timeout:30000});
        else if (route === '/administration') await expect(page.locator('main.administration.admin-directory')).toBeVisible({timeout:30000});
        else if (route === '/kite') await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
        else await expect(page.locator('.workspace-media-layer[data-active="true"]')).toBeVisible({timeout:30000});
        if (stellar) {
          // A preset is not a complete redesign unless the actual route has
          // different structural elements and desktop/mobile geometry.
          if (route === '/') {
            await expect(page.locator('.stellar-home-hero')).toBeVisible();
            await expect(page.locator('.stellar-home-directory')).toBeVisible();
            await expect(page.locator('.stellar-home-sidebar')).toBeVisible();
            await expect(page.locator('.stellar-home-directory .chooser-option')).toHaveCount(3);
            const geometry = await page.evaluate(() => {
              const rect = (selector:string) => document.querySelector(selector)?.getBoundingClientRect();
              const directory=rect('.stellar-home-directory'), side=rect('.stellar-home-sidebar');
              const hero=rect('.stellar-home-hero');
              return {
                directory:{x:directory?.x,y:directory?.y,bottom:directory?.bottom},
                side:{x:side?.x,y:side?.y},
                heroWidth:hero?.width,
              };
            });
            expect(geometry.heroWidth).toBeGreaterThan(250);
            if (width === 1440) {
              expect(geometry.side.x).toBeGreaterThan(geometry.directory.x!);
              expect(Math.abs(geometry.side.y!-geometry.directory.y!)).toBeLessThan(24);
            } else {
              expect(geometry.side.y).toBeGreaterThan(geometry.directory.bottom!);
            }
          } else if (route === '/kite') {
            await expect(page.locator('.stellar-kite-context')).toBeVisible();
            // KITE contributes workflow links to the single application sidebar.
            await expect(page.locator('.term-root .kite-topnav')).toHaveCount(0);
            await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
            await expect(page.locator('.sterling-workspace-shell > aside')).toHaveCount(0);
            await expect(page.locator('.term-root')).toHaveCSS('background-color',
              mode === 'stellar' ? 'rgb(247, 245, 241)' : 'rgb(12, 12, 13)');
            // Theme neutrals may change. Terminal market-direction semantics may not.
            const terminalStatus = await page.locator('.term-root').evaluate(el => {
              const css=getComputedStyle(el);
              return {
                gain:css.getPropertyValue('--t-green').trim().toLowerCase(),
                loss:css.getPropertyValue('--t-red').trim().toLowerCase(),
                canonicalGain:css.getPropertyValue('--k-green').trim().toLowerCase(),
                canonicalLoss:css.getPropertyValue('--k-red').trim().toLowerCase(),
              };
            });
            expect(terminalStatus.gain).toBe(terminalStatus.canonicalGain);
            expect(terminalStatus.loss).toBe(terminalStatus.canonicalLoss);
          } else if (route === '/administration') {
            await expect(page.locator('.administration .admin-sections')).toBeVisible();
            await expect(page.locator('.administration .admin-summary')).toBeVisible();
          } else {
            await expect(page.locator('.stellar-media-studio')).toBeVisible();
            const deck = await page.locator('.workspace-media-deck').boundingBox();
            expect(deck).not.toBeNull();
            expect(deck!.height).toBeGreaterThan(200);
            expect(deck!.y+deck!.height).toBeLessThanOrEqual(902);
          }
          // The left rail is the primary shell navigation even inside KITE.
          // The phone layout must offer a usable drawer without stealing the
          // permanent width required by trading panes and media players.
          const rail=page.getByTestId('stellar-navigation-rail');
          const links=page.locator('#stellar-primary-nav');
          await expect(rail).toHaveCount(1);
          if (width === 1440) {
            await expect(links).toBeVisible();
            const bounds=await rail.boundingBox();
            expect(bounds).not.toBeNull();
            expect(bounds!.x).toBe(0);
            expect(bounds!.width).toBeGreaterThan(200);
            const content=page.locator(route==='/kite'?'.term-root':'.workspace-header').first();
            const contentBounds=await content.boundingBox();
            expect(contentBounds).not.toBeNull();
            expect(contentBounds!.x).toBeGreaterThanOrEqual(bounds!.width-2);
          } else {
            await expect(links).toBeHidden();
            const toggle=page.getByRole('button',{name:'Open navigation'});
            await expect(toggle).toBeVisible();
            expect(await toggle.evaluate(el=>el.getBoundingClientRect().width)).toBeGreaterThanOrEqual(44);
            await toggle.click();
            await expect(links).toBeVisible();
            const close=page.getByRole('button',{name:'Close navigation'});
            expect(await close.evaluate(el=>el.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
            await page.keyboard.press('Escape');
            await expect(links).toBeHidden();
            await expect(toggle).toBeFocused();
            // Rotating/resizing with a drawer open must not leave a hidden
            // modal armed, or reopen it when returning to a phone width.
            await toggle.click();
            await page.setViewportSize({width:1440,height:900});
            await expect(page.getByRole('dialog',{name:'Sterling navigation'})).toHaveCount(0);
            await page.setViewportSize({width,height:900});
            await expect(toggle).toHaveAttribute('aria-expanded','false');
            await expect(links).toBeHidden();
          }
        }
        if (stellar && route === '/' && width === 1440) {
          // The crop screen replaces the two-column profile settings content.
          // Previously CSS grid auto-placement trapped it in the 250px rail.
          await page.evaluate(() => window.dispatchEvent(new Event('sterling-open-profile')));
          const photoInput = page.getByLabel('Choose profile picture');
          await expect(photoInput).toBeEnabled();
          await photoInput.setInputFiles({
            name: 'fixture.png', mimeType: 'image/png',
            buffer: Buffer.from(
              'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jLCsAAAAASUVORK5CYII=',
              'base64',
            ),
          });
          await expect(page.locator('.sterling-photo-cropper')).toBeVisible();
          const crop = await page.evaluate(() => {
            const modal = document.querySelector<HTMLElement>('.profile-panel-redesign');
            const cropper = document.querySelector<HTMLElement>('.sterling-photo-cropper');
            const parent = modal?.getBoundingClientRect();
            const child = cropper?.getBoundingClientRect();
            return {parentWidth:parent?.width??0,cropWidth:child?.width??0,
              overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth+1};
          });
          expect(crop.cropWidth).toBeGreaterThan(crop.parentWidth*0.6);
          expect(crop.overflow).toBe(false);
          await page.getByRole('button',{name:'Cancel'}).click();
          await page.getByRole('button',{name:'Close profile'}).click();
        }
        if (stellar && width === 390) {
          const overflow = await page.evaluate(() =>
            document.documentElement.scrollWidth - document.documentElement.clientWidth);
          expect(overflow,'Stellar responsive layout must not create horizontal document scroll').toBeLessThanOrEqual(1);
        }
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
        // Wait for visible text after the entry transition; an opacity-zero
        // frame is not a meaningful contrast sample. No timing-based sleep.
        await expect.poll(async () => (await page.evaluate(auditVisibleThemeContrast)).checked).toBeGreaterThan(0);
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
        // Regression: Magic must be reachable from every workspace's account menu.
        if (route === '/' && mode === 'light') {
          await page.getByRole('button',{name:'Menu'}).click();
          await page.getByRole('button',{name:'Magic Dark',exact:true}).click();
          await expect(page.locator('html')).toHaveAttribute('data-appearance','magic-dark');
          await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
          expect(pageErrors,'Theme selection must not cause runtime errors').toEqual([]);
        }
        // Stellar is reachable from every workspace and survives a light-to-dark change.
        if (route === '/' && mode === 'stellar') {
          await page.getByRole('button',{name:'Menu'}).click();
          await page.getByRole('button',{name:/^Appearance/}).click();
          await page.getByRole('button',{name:'Apply Stellar Dark',exact:true}).click();
          await page.getByRole('button',{name:'Close profile'}).click();
          await expect(page.locator('html')).toHaveAttribute('data-appearance','stellar-dark');
          await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
          await expect.poll(() => page.evaluate(() =>
            JSON.parse(localStorage.getItem('sterling_appearance_v1') || '{}').preset
          )).toBe('stellar-dark');
          // Verify the mocked authoritative preference API has acknowledged the
          // change before reloading; avoid racing an in-flight sync request.
          await expect.poll(() => preferences.sterling_appearance_v1 ?? '', {timeout:15000})
            .toContain('"stellar-dark"');
          await page.reload();
          await expect(page.locator('html')).toHaveAttribute('data-appearance','stellar-dark',{timeout:30000});
          await expect(page.locator('html')).toHaveAttribute('data-theme','dark',{timeout:30000});
          expect(pageErrors,'Stellar transition and reload must not cause runtime errors').toEqual([]);
        }
      });
    }
  }
}
