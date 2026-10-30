import {test,expect} from '@playwright/test';

for(const width of [390,1440])for(const mode of ['light','dark'])test(`GPT KITE ${mode} appearance and workspace isolation at ${width}px`,async({page},info)=>{
 await page.setViewportSize({width,height:900});
 await page.addInitScript(()=>sessionStorage.setItem('sterling.auth.access','gpt-browser-fixture'));
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 let preferences:Record<string,string>={};
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  const json=path==='/api/v1/auth/me'?{user_id:'gpt-fixture',username:'Design review',role:'user',administrator:false,features:{kite:true,radio:true,tv:true},policy_revision:1}
   :path==='/api/v1/auth/preferences'?{initialized:true,values:preferences}
   :path==='/api/v1/auth/profile'?{username:'Design review',display_name:'Design review'}
   :path==='/api/v1/kite/accounts'?{accounts:[],active_account_id:null}
   :path==='/api/v1/kite/telegram/targets'?{targets:[]}:null;
  if(path==='/api/v1/auth/preferences'&&route.request().method()==='PATCH')preferences={...preferences,...route.request().postDataJSON().values};
  if(/\/media\/(tv|radio)\/access$/.test(path))return route.fulfill({json:{document_url:path.replace('access','document')}});
  if(/\/media\/(tv|radio)\/document$/.test(path))return route.fulfill({contentType:'text/html',body:'<!doctype html><body>Media fixture</body>'});
  return json ? route.fulfill({json}) : route.fulfill({status:503,json:{detail:'Fixture: no connected trading data'}});
 });
 await page.routeWebSocket('**/api/v1/stream/ws**',socket=>socket.onMessage(()=>{}));
 await page.goto('/kite');
 await expect(page.getByRole('button',{name:'Menu',exact:true})).toBeVisible({timeout:30000});
 await page.getByRole('button',{name:'Menu',exact:true}).click();
 await page.getByRole('button',{name:mode==='light'?'☀ Light':'☾ Dark',exact:true}).click();
 await page.getByRole('button',{name:'GPT',exact:true}).click();
 await expect(page.locator('html')).toHaveAttribute('data-appearance','gpt');
 await page.getByRole('button',{name:'Close menu',exact:true}).click();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
 // Shared system is loaded for every routed view, regardless of base mode.
 const visual=await page.evaluate(()=>{
  const root=getComputedStyle(document.documentElement);
  const shell=document.querySelector('.workspace-shell');
  const shellStyle=shell?getComputedStyle(shell):null;
  return {
   radius:root.getPropertyValue('--st-ui-radius-sm').trim(),
   border:root.getPropertyValue('--st-ui-line').trim(),
   shellVisible:!!shell,
   fontSize:shellStyle?.fontSize||'',
  };
 });
 expect(visual.radius).toBe('8px');
 expect(visual.border).not.toBe('');
 expect(visual.shellVisible).toBe(true);
 // The command palette is portaled to document.body: check its actual panel,
 // keyboard entry point and empty-state accessibility across desktop/mobile.
 await page.evaluate(()=>window.dispatchEvent(new Event('kite-open-command-palette')));
 const command=page.getByRole('dialog',{name:'Global Command Palette'});
 await expect(command).toBeVisible();
 await expect(command.locator('.sterling-command-panel')).toHaveCSS('border-top-width','1px');
 await expect(command.locator('.sterling-command-search-icon svg')).toBeVisible();
 const commandInput=command.getByRole('textbox',{name:'Search commands and symbols'});
 await commandInput.fill('___no_such_sterling_command___');
 await expect(command.getByRole('status')).toContainText('No matching commands or symbols');
 await command.getByRole('button',{name:'Close command palette'}).click();
 await expect(command).toBeHidden();
 // The selected workspace tab has a semantic state and a visible treatment.
 await expect(page.locator('.kite-topnav > button[aria-current="page"]')).toHaveCount(1);
 if(width===1440){
  const pane=page.locator('.kw-pane').first();
  if(await pane.count()){
   const radius=await pane.evaluate(el=>parseFloat(getComputedStyle(el).borderTopLeftRadius));
   expect(radius).toBeGreaterThanOrEqual(8);
   const border=await pane.evaluate(el=>getComputedStyle(el).borderTopWidth);
   expect(border).toBe('1px');
  }
  const rail=page.locator('aside[aria-label="VS Code Activity Rail"]');
  if(await rail.count())await expect(rail.locator('[data-testid^="rail-"][aria-current="page"]')).toHaveCount(1);
 }
 await page.screenshot({path:info.outputPath(`gpt-kite-${width}.png`),fullPage:true});
 // Enumerate and inspect every top-level KITE page with the actual runtime.
 await page.getByRole('button',{name:'Menu',exact:true}).click();
 const labels=await page.getByRole('navigation',{name:'Workspace pages'}).getByRole('button').allTextContents();
 await page.getByRole('button',{name:'Close menu',exact:true}).click();
 for(const label of labels){
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  await page.getByRole('navigation',{name:'Workspace pages'}).getByRole('button',{name:label,exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-appearance','gpt');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
  await expect(page.locator('#root')).not.toHaveAttribute('inert');
  await expect(page.getByRole('button',{name:'Menu',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label).toBe(true);
  await page.screenshot({path:info.outputPath(`gpt-${mode}-${label.replace(/\W/g,'-')}-${width}.png`)});
 }
 await page.reload();
 await expect(page.locator('html')).toHaveAttribute('data-appearance','gpt');
 await page.evaluate(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'radio'})));
 await expect(page.locator('html')).toHaveAttribute('data-workspace','radio');
 await expect(page.locator('html')).toHaveAttribute('data-appearance','default');
 await page.evaluate(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'kite'})));
 await expect(page.locator('html')).toHaveAttribute('data-appearance','gpt');
 expect(errors).toEqual([]);
});
