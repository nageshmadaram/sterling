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
  const settings=footer.getByRole('group',{name:'Choose and order bottom bar icons'});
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
  expect(await bar.evaluate(el=>el.scrollWidth>el.clientWidth)).toBe(true);

  await footer.getByRole('button',{name:'Reset mobile bottom bar'}).click();
  await expect(bar).toHaveAttribute('data-scrollable','false');
  await expect(bar.getByRole('tab',{name:'Terminal'})).toHaveCount(0);
  await status.click();
  await expect(footer).toBeHidden();
});
