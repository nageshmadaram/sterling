import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

/** Cross-width design acceptance. All data is synthetic. No broker execution. */
test.beforeEach(async({page})=>{
  await serveStellarBuild(page);
  await page.emulateMedia({reducedMotion:'reduce'});
});

for(const width of [375,390,430,1280,1600,1920]){
  test(`navigation header, theme tokens, section isolation ${width}px`,async({page},info)=>{
    await page.setViewportSize({width,height:width<=430?844:1080});
    await mockGuidelinesApp(page,'stellar',false,false,true);
    await page.goto('/kite');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
    const shell=page.getByTestId('stellar-app-shell');
    await expect(shell).toBeVisible();
    const header=shell.locator('.st-command-header');
    await expect(header.locator('.st-header-brand-text')).toHaveText('SterlingHQ');
    const trigger=header.locator('.st-header-nav-trigger');
    await expect(trigger).toBeVisible();
    expect(await trigger.evaluate(node=>Boolean(node.compareDocumentPosition(
      document.querySelector('.st-header-brand-text')!)&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
    await expect(header.locator('.st-brand-mark')).toHaveCount(0);

    if(width<=430){
      await trigger.click();
      const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
      await expect(drawer).toBeVisible();
      await expect(drawer.locator('.st-brand-mark')).toBeVisible();
      for(const label of ['Appearance Studio','Profile & account','Navigation & shortcuts','Account & appearance']){
        await expect(drawer.getByRole('button',{name:label,exact:true})).toHaveCount(0);
      }
      const pinned=drawer.getByRole('button',{name:'Pinned'});
      await expect(pinned).toHaveAttribute('aria-expanded','true');
      await drawer.getByRole('button',{name:'Close navigation'}).click();
    }else{
      const sidebar=shell.getByRole('complementary',{name:'SterlingHQ navigation'});
      await expect(sidebar.locator('.st-brand-mark')).toBeVisible();
      await expect(trigger).toHaveAttribute('aria-expanded','true');
      await trigger.click();
      await expect(trigger).toHaveAttribute('aria-expanded','false');
      await trigger.click();
    }

    await header.getByRole('button',{name:'Menu',exact:true}).click();
    const account=page.getByRole('dialog',{name:'SterlingHQ profile'});
    await expect(account.getByRole('region',{name:'SterlingHQ account overview'})).toBeVisible();
    for(const [label,section] of [
      ['My profile','My profile'],
      ['Appearance Studio','Appearance'],
      ['Navigation & shortcuts','Navigation & shortcuts'],
      ['Account security','Account security'],
      ['Active sessions','Active sessions'],
    ] as const){
      await account.getByRole('button',{name:label,exact:true}).click();
      await expect(account.getByRole('region',{name:section,exact:true})).toBeVisible();
      await expect(account.getByRole('tablist',{name:'Account settings sections'})).toHaveCount(0);
      await account.getByRole('button',{name:'Back to account settings'}).click();
    }
    await info.attach(`navigation-parity-${width}`,{body:await page.screenshot(),contentType:'image/png'});
    await account.getByRole('button',{name:'Close profile'}).click();
    await expect(account).toHaveCount(0);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);
  });
}

for(const width of [375,430]){
  test(`mobile gesture and bottom-sheet header clearance ${width}px`,async({page})=>{
    await page.setViewportSize({width,height:844});
    await mockGuidelinesApp(page,'stellar',false,false,true);
    await page.goto('/kite');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
    const header=page.locator('.st-command-header');
    const headerBottom=(await header.boundingBox())!.y+(await header.boundingBox())!.height;
    await page.getByRole('button',{name:'Menu',exact:true}).click();
    const dialog=page.getByRole('dialog',{name:'SterlingHQ profile'});
    const panel=dialog.locator('.sterling-mobile-sheet-panel');
    await expect(panel).toBeVisible();
    await expect(panel.getByRole('slider',{name:'Resize account sheet'})).toHaveAttribute('aria-valuenow','100');
    expect((await panel.boundingBox())!.y).toBeGreaterThanOrEqual(headerBottom-2);
    await panel.getByRole('slider',{name:'Resize account sheet'}).focus();
    await page.keyboard.press('Home');
    await expect(panel.getByRole('slider',{name:'Resize account sheet'})).toHaveAttribute('aria-valuenow','33');
    await page.keyboard.press('End');
    await expect(panel.getByRole('slider',{name:'Resize account sheet'})).toHaveAttribute('aria-valuenow','100');
    await dialog.getByRole('button',{name:'Close profile'}).click();
    // Synthetic primary touch sequence targets a non-scrolling stage surface.
    // This exercises the actual document gesture owner, not its click trigger.
    await page.evaluate(()=>{
      const stage=document.querySelector<HTMLElement>('.st-stage')!;
      const opts={pointerId:19,pointerType:'touch',isPrimary:true,bubbles:true,cancelable:true};
      stage.dispatchEvent(new PointerEvent('pointerdown',{...opts,clientX:48,clientY:180}));
      stage.dispatchEvent(new PointerEvent('pointerup',{...opts,clientX:181,clientY:184}));
    });
    const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
    await expect(drawer).toBeVisible();
    await page.evaluate(()=>{
      const aside=document.querySelector<HTMLElement>('.st-drawer')!;
      const opts={pointerId:20,pointerType:'touch',isPrimary:true,bubbles:true,cancelable:true};
      aside.dispatchEvent(new PointerEvent('pointerdown',{...opts,clientX:210,clientY:180}));
      aside.dispatchEvent(new PointerEvent('pointerup',{...opts,clientX:58,clientY:184}));
    });
    await expect(drawer).toHaveCount(0);
  });
}

for(const width of [390,1440]){
  test(`Classic PCR navigation is inside PCR Desk, not above it ${width}px`,async({page})=>{
    await page.setViewportSize({width,height:width===390?844:960});
    await mockGuidelinesApp(page,'light',false,false,true);
    await page.goto('/kite?page=pcr');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
    const header=page.locator('.sterling-header-row');
    const trigger=header.getByRole('button',{name:'Open navigation'});
    await expect(trigger).toBeVisible();
    await expect(header.getByRole('button',{name:'SterlingHQ choose workspace'})).toBeVisible();
    expect(await trigger.evaluate(node=>Boolean(node.compareDocumentPosition(
      document.querySelector('.sterling-header-row .workspace-wordmark')!)&
      Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
    const desk=page.locator('.kite-pcr .kp-head');
    await expect(desk).toBeVisible();
    await expect(desk.locator('.kp-desk-route .sx-route-breadcrumb')).toContainText('Home');
    await expect(desk.locator('.kp-desk-route .sx-route-breadcrumb')).toContainText('PCR Desk');
    await expect(page.locator('.kite-page-route')).toHaveCount(0);
    await desk.getByRole('button',{name:'Home'}).click();
    await expect(page.locator('.kite-pcr')).toHaveCount(0);
  });
}
