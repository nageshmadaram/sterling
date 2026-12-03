import {expect,test} from '@playwright/test';
const path='/e2e/fixtures/critical-alert.html';
test('45 critical alerts do not interrupt the workspace; one action acknowledges all',async({page})=>{
 await page.goto(path+'?many=1');
 const bell=page.getByRole('button',{name:'Notifications, 45 unread, 45 critical'});
 await expect(bell).toBeVisible();
 await expect(page.getByTestId('critical-alert-banner')).toHaveCount(0);
 await expect(page.getByRole('dialog')).toHaveCount(0);
 await bell.click();
 const panel=page.getByRole('dialog',{name:'Notification centre'});
 await expect(panel).toBeVisible();
 await expect(panel.getByRole('button',{name:'Acknowledge',exact:true})).toHaveCount(45);
 await panel.getByRole('button',{name:'Acknowledge all'}).click();
 await expect(page.getByRole('button',{name:'Notifications',exact:true})).toBeVisible();
 await panel.getByRole('button',{name:'Close notifications'}).click();
 await expect(panel).toBeHidden();
});
test('critical badge and opt-in notification panel remain available across appearance families',async({page})=>{
 for(const theme of ['default','dark','magic','magic-dark','europe','meridian','meridian-dark','stellar','stellar-dark','sterling-control','sterling-control-dark']){
  await page.goto(path+'?theme='+theme);
  await expect(page.getByTestId('critical-alert-banner')).toHaveCount(0);
  const bell=page.getByRole('button',{name:'Notifications, 2 unread, 2 critical'});
  await expect(bell).toBeVisible();
  await expect(page.getByTestId('notification-unread')).toHaveAttribute('data-critical','true');
  await bell.click();
  const panel=page.getByRole('dialog',{name:'Notification centre'});
  await expect(panel).toBeVisible();
  await expect(panel).toContainText('New trading is blocked');
  await expect(panel).toContainText('Not delivered');
  const box=await panel.boundingBox();expect(box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);expect(box!.height).toBeLessThanOrEqual(page.viewportSize()!.height);
  await panel.getByRole('button',{name:'Close notifications'}).click();
  await expect(panel).toBeHidden();await expect(bell).toBeVisible();
 }
});
test('failed acknowledgement keeps the count and is retryable only inside the centre',async({page})=>{
 await page.goto(path+'?long=1&ack-fails=1');
 const bell=page.getByRole('button',{name:'Notifications, 2 unread, 2 critical'});
 await bell.click();
 const panel=page.getByRole('dialog',{name:'Notification centre'});
 await panel.getByRole('button',{name:'Acknowledge all'}).click();
 await expect(panel.getByRole('button',{name:'Acknowledging…'})).toBeDisabled();
 await expect(panel.getByText('Could not acknowledge. Please try again.')).toBeVisible();
 await expect(panel.getByRole('button',{name:'Acknowledge all'})).toBeEnabled();
 await expect(page.getByTestId('notification-unread')).toHaveText('2');
 await panel.getByRole('button',{name:'Close notifications'}).click();
 await expect(panel).toBeHidden();await expect(bell).toBeVisible();
 await expect(page.getByTestId('critical-alert-banner')).toHaveCount(0);
});
