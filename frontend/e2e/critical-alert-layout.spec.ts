import {expect,test} from '@playwright/test';
const path='/e2e/fixtures/critical-alert.html';
test('critical notice is above bottom chrome, responsive, unclipped by transformed workspace',async({page})=>{
 await page.goto(path);
 const card=page.getByTestId('critical-alert-banner');await expect(card).toBeVisible();
 expect(await card.evaluate(el=>el.parentElement===document.body)).toBe(true);
 const bounds=await card.boundingBox();expect(bounds).not.toBeNull();
 expect(bounds!.x).toBeGreaterThanOrEqual(0);
 expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
 const mobile=page.viewportSize()!.width<=900;
 const chrome=await page.locator(mobile?'.preview-mobile':'.preview-footer').boundingBox();
 expect(bounds!.y+bounds!.height).toBeLessThan(chrome!.y);
 expect(bounds!.y).toBeGreaterThan(page.viewportSize()!.height/3);
 await expect(card).toContainText('New trading is blocked');await expect(card).toContainText('Not delivered');await expect(card).toContainText('+1 more');
 await page.setViewportSize({width:390,height:844});
 await expect.poll(async()=>{const a=await card.boundingBox(),n=await page.locator('.preview-mobile').boundingBox();return !!a&&!!n&&a.x>=0&&a.x+a.width<=390&&a.y+a.height<n.y;}).toBe(true);
});
test('alert colours follow all existing appearance families with readable primary action',async({page})=>{
 for(const theme of ['default','dark','magic','magic-dark','europe','meridian','meridian-dark','stellar','stellar-dark','sterling-control','sterling-control-dark']){
  await page.goto(path+'?theme='+theme);const card=page.getByTestId('critical-alert-banner');await expect(card).toBeVisible();
  const colors=await card.evaluate(el=>{
   const style=getComputedStyle(el),root=getComputedStyle(document.documentElement);
   const action=getComputedStyle(el.querySelector('.kite-critical-banner__primary')!);
   const probe=document.createElement('span');probe.style.color=root.getPropertyValue('--k-bg');document.body.appendChild(probe);const expected=getComputedStyle(probe).color;probe.remove();
   return {background:style.backgroundColor,expected,ink:style.color,actionInk:action.color,actionBg:action.backgroundColor};
  });
  expect(colors.background,theme).toBe(colors.expected);
  function lum(rgb:string){const c=rgb.match(/[\d.]+/g)!.slice(0,3).map(Number).map(n=>{n/=255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;});return c[0]*.2126+c[1]*.7152+c[2]*.0722;}
  function contrast(a:string,b:string){const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
  expect(contrast(colors.ink,colors.background),theme).toBeGreaterThanOrEqual(4.5);
  expect(contrast(colors.actionInk,colors.actionBg),theme).toBeGreaterThanOrEqual(4.5);
 }
});
test('long instructions scroll without losing controls; failed acknowledgement stays visible',async({page})=>{
 await page.goto(path+'?long=1&ack-fails=1');const card=page.getByTestId('critical-alert-banner');await expect(card).toBeVisible();
 expect(await card.locator('.kite-critical-banner__body').evaluate(el=>el.scrollHeight>el.clientHeight)).toBe(true);
 await card.getByRole('button',{name:'Acknowledge',exact:true}).click();
 await expect(card.getByRole('button',{name:'Acknowledging…'})).toBeDisabled();
 await expect(card.getByText('Could not acknowledge. Please try again.')).toBeVisible();
 await expect(card.getByRole('button',{name:'Acknowledge',exact:true})).toBeEnabled();
 await expect(card).toBeVisible();
});
test('notification panel follows theme, fits screen and closes without acknowledging',async({page})=>{
 await page.goto(path+'?theme=magic-dark');await page.getByRole('button',{name:/Notifications, 2 unread/}).click();
 const panel=page.getByRole('dialog',{name:'Notification centre'});await expect(panel).toBeVisible();
 expect(await panel.locator('..').evaluate(el=>Number(getComputedStyle(el).zIndex))).toBeGreaterThan(await page.getByTestId('critical-alert-banner').evaluate(el=>Number(getComputedStyle(el).zIndex)));
 const box=await panel.boundingBox();expect(box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);expect(box!.height).toBeLessThanOrEqual(page.viewportSize()!.height);
 expect(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
 await page.getByRole('button',{name:'Close notifications'}).click();await expect(panel).toBeHidden();await expect(page.getByTestId('critical-alert-banner')).toBeVisible();
});
