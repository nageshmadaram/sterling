import {expect,test} from '@playwright/test';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';
import {serveStellarBuild} from './fixtures/serveStellarBuild';

test.beforeEach(async({page})=>serveStellarBuild(page));

test('footer i opens a resizable scrolling information sheet without a Historical button',async({page},info)=>{
  test.skip(info.project.name!=='mobile-chromium','Mobile bottom-sheet parity check');
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  await page.getByTestId('mobile-footer-toggle').click();
  const footer=page.locator('#sterling-mobile-footer');
  await expect(footer.getByRole('button',{name:'Data and strategy information'})).toBeVisible();
  await footer.getByRole('button',{name:'Data and strategy information'}).click();
  const dialog=page.getByRole('dialog',{name:'KITE data and strategy information'});
  await expect(dialog).toBeVisible();
  const grip=dialog.getByRole('slider',{name:'Data and strategy information window height'});
  await expect(grip).toHaveAttribute('aria-valuenow','100');
  await grip.focus();
  await grip.press('ArrowDown');
  const collapsed=await dialog.boundingBox();
  await grip.press('End');
  await expect(grip).toHaveAttribute('aria-valuenow','100');
  const expanded=await dialog.boundingBox();
  expect(expanded!.height).toBeGreaterThanOrEqual(collapsed!.height);
  const viewport=page.viewportSize()!;
  const top=await dialog.evaluate(element=>element.getBoundingClientRect().top);
  expect(top).toBeGreaterThanOrEqual(48);
  expect(expanded!.height).toBeLessThanOrEqual(viewport.height-48);
  await dialog.getByRole('tab',{name:'Strategies'}).click();
  const selector=dialog.getByRole('group',{name:'Strategies'});
  const buttons=selector.getByRole('button');
  await expect(buttons).toHaveCount(8);
  const rects=await buttons.evaluateAll(nodes=>nodes.map(node=>{
    const b=node.getBoundingClientRect();return {left:b.left,right:b.right,top:b.top,bottom:b.bottom};
  }));
  for(let i=0;i<rects.length;i++)for(let j=i+1;j<rects.length;j++){
    const a=rects[i],b=rects[j];
    const width=Math.min(a.right,b.right)-Math.max(a.left,b.left);
    const height=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);
    expect(width>1&&height>1).toBe(false);
  }
  await selector.getByRole('button',{name:'SuperTrend'}).click();
  await expect(dialog.getByRole('table')).toBeVisible();
  const sheetBody=dialog.locator('.kite-sheet-body');
  await expect(sheetBody).toHaveCSS('overflow-y','auto');
  await dialog.getByRole('tab',{name:'PCR freshness'}).click();
  await expect(dialog.getByTestId('pcr-information-details')).toBeVisible();
  await dialog.getByRole('button',{name:'Close information window'}).click();
  await expect(dialog).toHaveCount(0);
});

test('footer notifications and KITE session use the same expandable sheet pattern',async({page},info)=>{
  test.skip(info.project.name!=='mobile-chromium','Mobile bottom-sheet parity check');
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  await page.getByTestId('mobile-footer-toggle').click();
  const footer=page.locator('#sterling-mobile-footer');
  await footer.getByRole('button',{name:/^Notifications/}).click();
  const notifications=page.getByRole('dialog',{name:'Notification centre'});
  await expect(notifications).toBeVisible();
  await expect(notifications.getByRole('slider',{name:'Notifications window height'})).toBeVisible();
  await expect(notifications.locator('.kite-sheet-body')).toHaveCSS('overflow-y','auto');
  await notifications.getByRole('button',{name:'Close notifications'}).click();
  await expect(notifications).toHaveCount(0);
  const kite=footer.getByRole('button',{name:/^KITE(?: |$)/}).first();
  await expect(kite).toBeVisible();
  await kite.click();
  const status=page.getByRole('dialog',{name:'Zerodha Kite Status'});
  await expect(status).toBeVisible();
  const grip=status.getByRole('slider',{name:'Kite status window height'});
  await grip.focus();
  await grip.press('End');
  await expect(grip).toHaveAttribute('aria-valuenow','100');
  await expect(status.locator('.kite-session-body')).toHaveCSS('overflow-y','auto');
  await status.getByRole('button',{name:'Close broker status'}).click();
  await expect(status).toHaveCount(0);
});
