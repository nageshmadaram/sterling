import {expect,test,type Page} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

/** Cross-width design acceptance. All data is synthetic. No broker execution. */
test.beforeEach(async({page})=>{
  await serveStellarBuild(page);
  await page.emulateMedia({reducedMotion:'reduce'});
});

/** CDP sends native Chromium touch input, not JavaScript-dispatched PointerEvents.
 * This exercises hit-testing, touch-action, and browser pointer cancellation.
 * A physical Android/PWA device check is still required for final acceptance.
 */
async function swipeWithBrowserTouch(page:Page,from:{x:number;y:number},to:{x:number;y:number}){
  const client=await page.context().newCDPSession(page);
  const point=(x:number,y:number)=>[{x,y,id:1,radiusX:1,radiusY:1,force:0.5}];
  try{
    await client.send('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:1});
    await client.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:point(from.x,from.y)});
    for(let i=1;i<=6;i++){
      const part=i/6;
      await client.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:point(
        from.x+(to.x-from.x)*part,from.y+(to.y-from.y)*part)});
      await page.waitForTimeout(16);
    }
    await client.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  }finally{
    await client.detach();
  }
}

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
      // Opening the left drawer locks the document behind it. Only the
      // navigation scroll container may consume touch/wheel scrolling.
      await expect(page.locator('body')).toHaveCSS('overflow','hidden');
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
    if(width>430){
      // Desktop keeps its established AccountMenu; Profile is a second step.
      const popover=page.getByRole('dialog',{name:'Account and navigation'});
      await expect(popover).toBeVisible();
      await popover.getByRole('button',{name:'Profile',exact:true}).click();
      const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});
      await expect(profile.getByRole('region',{name:'My profile',exact:true})).toBeVisible();
      await profile.getByRole('button',{name:'Back to account settings'}).click();
    }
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
    // Browser-native touch input, including real hit-testing and pointer cancellation.
    await swipeWithBrowserTouch(page,{x:48,y:180},{x:181,y:184});
    const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
    await expect(drawer).toBeVisible();
    await swipeWithBrowserTouch(page,{x:210,y:180},{x:58,y:184});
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


/** Regression: the Classic drawer is mounted on desktop as well as mobile.
 * Visibility alone is insufficient: a native unstyled button is still visible. */
for(const [width,theme] of [[390,'light'],[900,'light'],[901,'light'],[1440,'light'],[1440,'dark']] as const){
  test(`Classic drawer computed layout and responsive parity ${width}px ${theme}`,async({page},info)=>{
    await page.setViewportSize({width,height:960});
    await mockGuidelinesApp(page,theme,false,false,true);
    await page.goto('/kite?page=pcr');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
    await page.locator('.sterling-header-row').getByRole('button',{name:'Open navigation'}).click();
    const drawer=page.getByRole('dialog',{name:'Arc navigation'});
    const main=drawer.locator('.sterling-classic-nav-main');
    const footer=drawer.locator('.sterling-classic-nav-footer');
    const pinned=drawer.locator('[data-group="pinned"]');
    const trading=drawer.locator('[data-group="trading"]');
    const active=pinned.locator('.sterling-classic-nav-item[data-current="true"]');
    const verifyLayout=async()=>{
      await expect(drawer).toHaveCSS('display','flex');
      await expect(drawer).toHaveCSS('flex-direction','column');
      await expect(drawer).toHaveCSS('overflow-y','hidden');
      await expect(drawer.locator('.sterling-classic-nav-mark')).toHaveCSS('display','grid');
      await expect(main).toHaveCSS('overflow-y','auto');
      await expect(footer).toHaveCSS('display','flex');
      await expect(footer.locator('.sterling-classic-nav-footer-primary')).toHaveCSS('display','grid');
      await expect(active).toHaveCount(1);
      await expect(active.locator('button.sterling-classic-nav-link')).toHaveCSS('display','flex');
      await expect(active.locator('button.sterling-classic-nav-link')).toHaveCSS('border-top-width','0px');
      await expect(active.locator('.sterling-classic-nav-indicator')).toBeVisible();
      await expect(trading.locator('.sterling-classic-nav-collapse')).toHaveCSS('display','none');
      expect(await drawer.evaluate(el=>getComputedStyle(el).getPropertyValue('--drawer-bg').trim())).toBe(theme==='dark'?'#0f172a':'#fff');
      await expect.poll(async()=>{
        const d=await drawer.boundingBox(), f=await footer.boundingBox();
        return d&&f?Math.abs(d.y+d.height-f.y-f.height):Infinity;
      }).toBeLessThanOrEqual(2);
      await expect.poll(async()=>Math.abs((await drawer.boundingBox())!.height-
        await page.evaluate(()=>Math.floor(window.visualViewport?.height??innerHeight)))).toBeLessThanOrEqual(2);
    };
    await verifyLayout();
    const toggle=trading.getByRole('button',{name:'Trading',exact:true});
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded','true');
    await expect(trading.locator('.sterling-classic-nav-link').first()).toHaveCSS('display','flex');
    await toggle.click();
    await verifyLayout();
    await info.attach(`classic-drawer-${width}-${theme}`,{body:await page.screenshot(),contentType:'image/png'});
    if(width===1440&&theme==='light'){
      for(const next of [900,901,1600]){
        await page.setViewportSize({width:next,height:720});
        await verifyLayout();
      }
    }
    await drawer.getByRole('button',{name:'Close navigation'}).click();
    await expect(drawer).toHaveCount(0);
  });
}
