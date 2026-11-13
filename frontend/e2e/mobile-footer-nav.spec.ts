import {expect,test} from '@playwright/test';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

test('mobile footer status toggle controls shortcut visibility, order and overflow',async({page})=>{
  await page.setViewportSize({width:393,height:844});
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  const bar=page.locator('.mobile-pane-tabs');
  await expect(bar).toBeVisible();
  await expect(bar.getByRole('tab',{name:'Home'})).toBeVisible();
  await expect(bar.getByRole('tab',{name:'Signals'})).toBeVisible();
  await expect(bar.getByRole('tab',{name:'Watchlist'})).toBeVisible();
  await expect(bar.getByRole('tab',{name:'Terminal'})).toHaveCount(0);
  await expect(bar.getByRole('button',{name:'Open replay'})).toHaveCount(0);
  await expect(page.locator('#sterling-mobile-footer')).toBeHidden();

  const status=page.getByTestId('mobile-footer-toggle');
  await expect(status).toHaveAttribute('aria-expanded','false');
  await expect(status).toHaveAttribute('data-health',/^(success|warning|error)$/);
  await status.click();
  await expect(status).toHaveAttribute('aria-expanded','true');
  const footer=page.locator('#sterling-mobile-footer');
  await expect(footer).toBeVisible();
  await expect(footer.getByTestId('sterling-frontend-build')).toHaveCount(0);
  await expect(footer.getByRole('group',{name:'Choose and order bottom bar icons'})).toHaveCount(0);
  await expect(page.getByRole('dialog',{name:'Mobile bottom bar settings'})).toHaveCount(0);
  // Status reveals only the small footer row, never a full-height preferences form.
  const footerBounds=await footer.boundingBox();
  expect(footerBounds).not.toBeNull();
  expect(footerBounds!.height).toBeLessThan(88);
  const gear=footer.getByRole('button',{name:'Bottom bar settings'});
  await expect(gear).toBeVisible();
  await expect(gear).toHaveAttribute('aria-haspopup','dialog');
  await expect(gear).toHaveAttribute('aria-expanded','false');
  const nextToKite=await gear.evaluate(el=>el.previousElementSibling?.textContent?.includes('KITE') ?? false);
  expect(nextToKite).toBe(true);
  await gear.click();
  const dialog=page.getByRole('dialog',{name:'Mobile bottom bar settings'});
  await expect(dialog).toBeVisible();
  await expect(dialog.locator('.kite-sheet-body')).toHaveCSS('overflow-y','auto');
  await expect(gear).toHaveAttribute('aria-expanded','true');
  const settings=dialog.getByRole('group',{name:'Choose and order bottom bar icons'});
  const livePnl=settings.getByRole('checkbox',{name:'Show Live P&L in bottom bar'});
  await expect(livePnl).not.toBeChecked();
  await livePnl.check();
  const dock=bar.getByTestId('mobile-pnl-dock');
  await expect(dock).toBeVisible();
  await expect(dock.getByTestId('mobile-live-pnl')).toBeVisible();
  await expect(bar).toHaveAttribute('data-pnl-enabled','true');
  const pnlWidth=await dock.evaluate(el=>el.getBoundingClientRect().width);
  expect(Math.abs(pnlWidth-152)).toBeLessThan(2);
  // Pinned to the right edge of the bar's CONTENT box. The bar has symmetric 4 px padding (its
  // shortcuts start 4 px in from the left), so comparing against the outer edge would demand
  // a dock that ignores that padding and sits closer to the screen edge than its neighbours.
  const barContentRight=await bar.evaluate(el=>el.getBoundingClientRect().right-parseFloat(getComputedStyle(el).paddingRight));
  const pnlRight=await dock.evaluate(el=>el.getBoundingClientRect().right);
  expect(Math.abs(barContentRight-pnlRight)).toBeLessThan(2);
  await settings.getByRole('checkbox',{name:'Show Terminal in bottom bar'}).check();
  await expect(bar.getByRole('tab',{name:'Terminal'})).toBeVisible();
  await expect(bar.getByRole('tab',{name:'Terminal'})).toHaveAttribute('aria-selected','false');

  await settings.getByRole('button',{name:'Move Terminal up'}).click();
  const labels=await bar.getByRole('tab').allTextContents();
  expect(labels.slice(0,4)).toEqual(['Home','Signals','Terminal','Watchlist']);

  for(const name of ['Orders','Positions','Holdings']){
    await settings.getByRole('checkbox',{name:`Show ${name} in bottom bar`}).check();
  }
  await expect(bar).toHaveAttribute('data-scrollable','true');
  const strip=bar.locator('.mobile-pane-shortcuts');
  expect(await strip.evaluate(el=>el.scrollWidth>el.clientWidth)).toBe(true);
  const before=await dock.evaluate(el=>el.getBoundingClientRect().left);
  await strip.evaluate(el=>{el.scrollLeft=el.scrollWidth;});
  const after=await dock.evaluate(el=>el.getBoundingClientRect().left);
  expect(Math.abs(after-before)).toBeLessThan(1);
  await dialog.getByRole('button',{name:'Reset mobile bottom bar'}).click();
  await expect(dock).toHaveCount(0);
  await expect(bar).toHaveAttribute('data-pnl-enabled','false');
  await expect(bar).toHaveAttribute('data-scrollable','false');
  await expect(bar.getByRole('tab',{name:'Terminal'})).toHaveCount(0);
  await dialog.getByRole('button',{name:'Close bottom bar settings'}).click();
  await expect(dialog).toHaveCount(0);
  await expect(footer).toBeVisible();
  await expect(status).toHaveAttribute('aria-expanded','true');
  await status.click();
  await expect(footer).toBeHidden();
});


test('Signals uses the same mobile bottom-bar and expanded footer geometry as Home',async({page})=>{
  await page.setViewportSize({width:393,height:844});
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.addInitScript(()=>localStorage.setItem('sterling_mobile_style','app'));
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  const shell=page.locator('.sterling-workspace-shell');
  const bar=page.locator('.mobile-pane-tabs');
  const footer=page.locator('#sterling-mobile-footer');
  const toggle=page.getByTestId('mobile-footer-toggle');
  const home=bar.getByRole('tab',{name:'Home'});
  const signals=bar.getByRole('tab',{name:'Signals'});
  await expect(shell).toHaveAttribute('data-mobile-pane','dashboard');
  await expect(bar).toBeVisible();

  const measure=()=>page.evaluate(()=>{
    const nav=document.querySelector<HTMLElement>('.mobile-pane-tabs')!;
    const status=document.querySelector<HTMLElement>('[data-testid="mobile-footer-toggle"]')!;
    const footer=document.querySelector<HTMLElement>('#sterling-mobile-footer')!;
    const signal=document.querySelector<HTMLElement>('#mobile-pane-tab-signals')!;
    const svg=signal.querySelector('svg')!;
    const navCss=getComputedStyle(nav),statusCss=getComputedStyle(status);
    const footerCss=getComputedStyle(footer),tabCss=getComputedStyle(signal);
    return {
      navHeight:nav.getBoundingClientRect().height,
      navPaddingTop:navCss.paddingTop,
      navPaddingBottom:navCss.paddingBottom,
      statusHeight:status.getBoundingClientRect().height,
      statusMinHeight:statusCss.minHeight,
      tabHeight:signal.getBoundingClientRect().height,
      tabFontSize:tabCss.fontSize,
      svgWidth:svg.getBoundingClientRect().width,
      footerHeight:footer.getBoundingClientRect().height,
      footerMinHeight:footerCss.minHeight,
      footerOverflowX:footerCss.overflowX,
      footerOverflowY:footerCss.overflowY,
    };
  });
  const expectSame=(a:Awaited<ReturnType<typeof measure>>,b:Awaited<ReturnType<typeof measure>>)=>{
    for(const key of ['navHeight','statusHeight','tabHeight','svgWidth','footerHeight'] as const)
      expect(Math.abs(a[key]-b[key]),key).toBeLessThan(1.5);
    for(const key of ['navPaddingTop','navPaddingBottom','statusMinHeight',
      'tabFontSize','footerMinHeight','footerOverflowX','footerOverflowY'] as const)
      expect(b[key],key).toBe(a[key]);
  };

  const collapsedHome=await measure();
  await signals.click();
  await expect(shell).toHaveAttribute('data-mobile-pane','signals');
  await expect(signals).toHaveAttribute('aria-selected','true');
  expectSame(collapsedHome,await measure());

  await toggle.click();
  await expect(footer).toBeVisible();
  await expect(toggle).toHaveAttribute('aria-expanded','true');
  const expandedSignals=await measure();
  // The compact footer is the same height on Signals and Home; settings are not inline.
  expect(expandedSignals.footerHeight).toBeGreaterThanOrEqual(32);
  expect(expandedSignals.footerHeight).toBeLessThan(88);
  expect(expandedSignals.footerOverflowY).not.toBe('hidden');
  await expect(footer.getByRole('button',{name:'Bottom bar settings'})).toBeVisible();
  await expect(page.getByRole('dialog',{name:'Mobile bottom bar settings'})).toHaveCount(0);

  await home.click();
  await expect(shell).toHaveAttribute('data-mobile-pane','dashboard');
  await expect(toggle).toHaveAttribute('aria-expanded','true');
  expectSame(expandedSignals,await measure());
  await signals.click();
  await expect(shell).toHaveAttribute('data-mobile-pane','signals');
  expectSame(expandedSignals,await measure());

  await toggle.click();
  await expect(footer).toBeHidden();
  await expect(toggle).toHaveAttribute('aria-expanded','false');
  expectSame(collapsedHome,await measure());
});
