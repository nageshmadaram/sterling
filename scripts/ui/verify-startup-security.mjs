/** Verify the startup curtain does not replace authentication/feature checks. */
import fs from 'node:fs';import path from 'node:path';import {createRequire}from'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url)),{chromium,expect}=require('@playwright/test');
const base=process.env.STARTUP_BASE||'http://127.0.0.1:5195',sessions=JSON.parse(fs.readFileSync('/tmp/sterling-health-browser-session.json'));
const marker=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers:{Authorization:'Bearer '+sessions.sterling.token,'x-fixture-nonce':sessions.fixture_nonce}}).then(r=>r.json());if(!marker.disposable||marker.fixture_nonce!==sessions.fixture_nonce)throw Error('Disposable fixture required');
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome'});const results=[];
try{
 for(const mode of ['pending-radio','pending-kite','revoked']){
  const feature=mode==='pending-kite'?'kite':'radio';
  const context=await browser.newContext({viewport:{width:393,height:844}});
  await context.addInitScript(token=>{if(window===top)sessionStorage.setItem('sterling.auth.access',token);},mode==='revoked'?'invalid-test-token':sessions.sterling.token);
  let release;const gate=new Promise(r=>release=r),calls=[];let verified=false;
  await context.route('**/*',async route=>{const u=new URL(route.request().url());if(u.origin!==base)return route.abort();if(u.pathname.startsWith('/api/'))calls.push({path:u.pathname,beforeVerified:!verified});if(u.pathname==='/api/v1/auth/me'){await gate;const response=await route.fetch();verified=response.ok();return route.fulfill({response});}return route.continue();});
  const page=await context.newPage();await page.goto(base+'/'+feature,{waitUntil:'domcontentloaded'});
  await expect(page.locator('#sterling-startup')).toBeVisible();
  await expect(page.getByTestId('sterling-radio-workspace')).toHaveCount(0);
  expect(calls.filter(x=>x.beforeVerified&&x.path!=='/api/v1/auth/me')).toEqual([]);
  release();
  if(mode==='revoked'){await expect(page.getByRole('form',{name:'Sterling login'})).toBeVisible();await expect(page.getByTestId('sterling-radio-workspace')).toHaveCount(0);}
  else{await expect(page.locator('html')).toHaveAttribute('data-startup','ready');if(feature==='radio')await expect(page.getByTestId('sterling-radio-workspace')).toHaveAttribute('aria-busy','false');else await expect(page.getByTestId('kite-workspace')).toBeVisible();}
  await expect(page.locator('#sterling-startup')).toBeHidden();
  results.push({mode,protected_requests_before_verified:calls.filter(x=>x.beforeVerified&&x.path!=='/api/v1/auth/me').length,passed:true});await context.close();
 }
}finally{await browser.close();const output=path.resolve(process.env.STARTUP_SECURITY_OUTPUT||'.runtime/startup-refinement/security-browser.json');fs.writeFileSync(output,JSON.stringify({scope:'Real disposable API; delayed session validation and invalid-token rejection. No production writes.',results},null,2)+'\n');}
console.log(JSON.stringify(results));
