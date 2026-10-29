/** First chooser click without waiting for background player preparation. */
import fs from'node:fs';import{createRequire}from'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url)),{chromium,expect}=require('@playwright/test');
const base=JSON.parse(fs.readFileSync('.runtime/stack/status.json')).app_url,sessions=JSON.parse(fs.readFileSync('/tmp/sterling-verification-session.json')),results=[];
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome'});
try{for(const width of[393,1440])for(const kind of['radio','tv']){
 const context=await browser.newContext({viewport:{width,height:width<900?844:900}});await context.addInitScript(t=>{if(window===top)sessionStorage.setItem('sterling.auth.access',t);},sessions.sterling.token);
 await context.route('**/*',route=>{const r=route.request(),u=new URL(r.url());if(u.origin!==base)return route.abort();if(['GET','HEAD','OPTIONS'].includes(r.method())||/^\/api\/v1\/media\/(radio|tv)\/access$/.test(u.pathname))return route.continue();if(u.pathname==='/api/v1/auth/preferences')return route.fulfill({json:{initialized:true,values:r.postDataJSON()?.values||{}}});return route.abort();});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/',{waitUntil:'domcontentloaded'});await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:45000});
 const at=Date.now();await page.getByRole('button',{name:kind==='tv'?'Open Space':'Open Echo',exact:true}).click();await expect(page.getByTestId('sterling-'+kind+'-workspace')).toHaveAttribute('aria-busy','false',{timeout:30000});await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
 const ms=Date.now()-at;results.push({width,kind,click_to_ready_ms:ms,within_two_seconds:ms<=2000,errors});expect(errors).toEqual([]);await context.close();
}}finally{await browser.close();fs.writeFileSync('.runtime/startup-refinement/first-open-public.json',JSON.stringify({at:new Date().toISOString(),origin:base,scope:'Fresh browser home/chooser; immediately click first Radio/TV choice after chooser ready, without waiting for standby. External streams blocked; actual public API/HTML downloads; not a physical phone.',results},null,2)+'\n');}console.log(JSON.stringify(results));
