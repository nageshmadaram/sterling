import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp,type GuidelineTheme} from './fixtures/guidelinesApp';
import {mockProductAccess} from './fixtures/productAccess';
import {auditVisibleThemeContrast} from './fixtures/themeContrastAudit';
const themes:GuidelineTheme[]=['light','dark','europe','magic','magic-dark','stellar','stellar-dark','meridian','meridian-dark'];
test.beforeEach(async({page})=>serveStellarBuild(page));
for(const theme of themes)for(const width of [320,390,960,1440])test(`@flow:workspace-guide ${theme} ${width}`,async({page},info)=>{
 await page.setViewportSize({width,height:960});await page.emulateMedia({reducedMotion:'reduce'});
 await mockGuidelinesApp(page,theme);await page.goto('/hub');await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
 await expect(page.locator('.st-workspace-model')).toHaveCount(3);
 const guide=page.locator('.st-workspace-journey').first();await guide.locator('summary').click();await guide.getByRole('button',{name:'Authorize',exact:true}).click();await expect(guide.getByRole('status')).toContainText('Server-side permissions');
 await guide.getByRole('button',{name:'Track',exact:true}).click();await expect(guide.getByRole('status')).toContainText('reconciliation');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 const contrast=await page.evaluate(auditVisibleThemeContrast);expect(contrast.violations).toEqual([]);
 const a11y=await new AxeBuilder({page}).include(theme.startsWith('stellar')?'.st-hub':'.workspace-launcher').analyze();expect(a11y.violations.filter(x=>x.impact==='critical'||x.impact==='serious')).toEqual([]);
 await page.screenshot({path:info.outputPath(`${theme}-${width}-hub.png`)});
});
for(const theme of themes)for(const width of [390,1440]){
 test(`@flow:github-access ${theme} ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});const state=await mockProductAccess(page,theme,{admin:true,github:false});await page.goto('/administration');
  await page.locator('.directory-person>button').click();
  const summary=page.locator('.directory-access-summary');await expect(summary.locator('.directory-github-access')).toContainText('Disabled');
  await summary.scrollIntoViewIfNeeded();await expect(summary).toBeInViewport();
  const geometry=await summary.evaluate(el=>({columns:getComputedStyle(el).gridTemplateColumns.split(' ').length,offsets:[...el.querySelectorAll(':scope>span strong')].map(node=>node.getBoundingClientRect().top-node.parentElement!.getBoundingClientRect().top)}));
  expect(geometry.columns).toBe(width<700?2:4);expect(geometry.offsets).toHaveLength(4);expect(Math.max(...geometry.offsets)-Math.min(...geometry.offsets)).toBeLessThanOrEqual(1);
  await page.getByRole('button',{name:'Edit GitHub access',exact:true}).click();
  await expect(page.getByRole('checkbox',{name:'Allow GitHub viewing',exact:true})).toBeFocused();await expect(page.getByRole('checkbox',{name:'Allow GitHub viewing',exact:true})).toBeInViewport();expect(await page.getByRole('checkbox',{name:'Allow GitHub viewing',exact:true}).evaluate(el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)===el;})).toBe(true);await page.getByRole('checkbox',{name:'Allow GitHub viewing',exact:true}).check();await page.getByRole('button',{name:'Save GitHub access',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'GitHub viewing access saved.'})).toBeVisible();
  expect(state.writes).toEqual([{path:'/api/v1/auth/users/viewer/configuration-access',body:{section:'integrations',visible:true,grants:[],expected_revision:4}}]);
  await page.getByRole('navigation',{name:'User management'}).getByRole('button',{name:'Overview',exact:true}).click();await expect(summary.locator('.directory-github-access')).toContainText('Enabled');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);await page.screenshot({path:info.outputPath(`${theme}-${width}-access.png`)});
 });
 test(`@flow:github-view ${theme} ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});const state=await mockProductAccess(page,theme,{github:true,kite:false});await page.goto('/hub');await page.getByRole('button',{name:/^Open GitHub(?:$|\s)/}).or(page.getByRole('link',{name:/^Open GitHub(?:$|\s)/})).click();
  await expect(page.getByRole('heading',{name:'GitHub',exact:true})).toBeVisible();await expect(page.getByRole('region',{name:'Live delivery view'})).toBeVisible();
  expect(state.reportReads).toBeGreaterThan(0);await expect(page.locator('.term-root')).toHaveCount(0);await expect(page.getByLabel('GitHub App private-key file (.pem)')).toHaveCount(0);
  const metadata=await page.locator('.release-hero-footer>span').evaluateAll(nodes=>nodes.map(node=>{const label=node.querySelector('strong')!;const range=document.createRange();range.setStartAfter(label);range.setEnd(node,node.childNodes.length);const a=label.getBoundingClientRect(),b=range.getBoundingClientRect();return {separated:b.top>=a.bottom-1||b.left-a.right>=6};}));expect(metadata).toHaveLength(3);expect(metadata.every(item=>item.separated)).toBe(true);
  const contrast=await page.evaluate(auditVisibleThemeContrast);expect(contrast.violations).toEqual([]);
  const audit=await new AxeBuilder({page}).include('.github-workspace').analyze();expect(audit.violations.filter(v=>v.impact==='serious'||v.impact==='critical')).toEqual([]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);await page.screenshot({path:info.outputPath(`${theme}-${width}-github.png`)});
 });
}
test('@flow:github-denial revoked viewing never mounts reports',async({page})=>{
 const state=await mockProductAccess(page,'stellar-dark',{github:false});await page.goto('/github');await expect(page.getByRole('heading',{name:'GitHub viewing access required'})).toBeVisible();expect(state.reportReads).toBe(0);expect(state.writes).toEqual([]);
});
test('@flow:github-denial policy outage is distinct from permission denial',async({page})=>{
 const state=await mockProductAccess(page,'light',{capabilityError:true});await page.goto('/github');await expect(page.getByRole('heading',{name:'GitHub access unavailable'})).toBeVisible();await expect(page.getByRole('button',{name:'Retry GitHub access'})).toBeVisible();expect(state.reportReads).toBe(0);
});
for(const valid of [true,false])test(`@flow:identity ${valid?'sign in and local sign out':'invalid credentials stay at sign in'}`,async({page})=>{
 await mockGuidelinesApp(page,'light',false,true);await page.addInitScript(()=>{sessionStorage.removeItem('sterling.auth.access');sessionStorage.removeItem('sterling.auth.refresh');});
 let signedIn=false;
 await page.route('**/api/v1/auth/me',route=>route.fulfill(signedIn&&route.request().headers().authorization?{json:{user_id:'guidelines',username:'Viewer',role:'user',administrator:false,features:{kite:false,radio:true,tv:true},policy_revision:1}}:{status:401,json:{detail:'Sign in'}}));
 await page.route('**/api/v1/auth/login',route=>{expect(new URLSearchParams(route.request().postData()||'').get('username')).toBe('viewer');signedIn=valid;return route.fulfill(valid?{json:{access_token:'synthetic-access',refresh_token:'synthetic-refresh',token_type:'bearer'}}:{status:401,json:{detail:'Invalid username or password'}});});
 await page.goto('/');await expect(page.locator('html')).toHaveAttribute('data-startup','ready');await page.getByLabel('Username',{exact:true}).fill('viewer');await page.getByLabel('Password',{exact:true}).fill('Synthetic-password-123');await expect(page.getByLabel('Username',{exact:true})).toHaveValue('viewer');await expect(page.getByLabel('Password',{exact:true})).toHaveValue('Synthetic-password-123');const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/auth/login');await page.getByRole('button',{name:'Sign in',exact:true}).click();await response;
 if(!valid){await expect(page.getByRole('alert')).toContainText('Invalid username or password');await expect(page.getByRole('form',{name:'Sterling login'})).toBeVisible();return;}
 await expect(page.getByRole('heading',{name:'Choose your workspace'})).toBeVisible();await page.getByRole('button',{name:'Menu',exact:true}).click();await page.getByRole('button',{name:'Sign out',exact:true}).click();await expect(page.getByRole('form',{name:'Sterling login'})).toBeVisible();
 expect(await page.evaluate(()=>sessionStorage.getItem('sterling.auth.access'))).toBeNull();
});
test('@flow:access-request navigation never submits until an explicit request',async({page})=>{
 await mockProductAccess(page,'magic',{github:false,kite:false});let count=0;await page.route('**/api/v1/settings/access-requests',route=>{expect(route.request().postDataJSON()).toEqual({feature:'kite'});count++;return route.fulfill({json:{status:'pending'}});});
 await page.goto('/hub');await page.getByRole('button',{name:'Request access to Kite',exact:true}).click();await expect(page.getByRole('heading',{name:'Kite is not enabled for your account'})).toBeVisible();expect(count).toBe(0);
 await page.getByRole('button',{name:'Request access to Kite',exact:true}).click();await expect(page.getByRole('status')).toContainText('Your request has been sent');expect(count).toBe(1);await expect(page.getByRole('button',{name:'Request access to Kite',exact:true})).toHaveCount(0);
});
for(const theme of themes)test(`@flow:hub-return ${theme} phone returns from media to the overview`,async({page})=>{
 await page.setViewportSize({width:390,height:844});await page.emulateMedia({reducedMotion:'reduce'});await mockProductAccess(page,theme,{github:false,kite:false});await page.goto('/radio');await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
 const choose=page.getByRole('button',{name:'Choose workspace',exact:true});if(!await choose.isVisible())await page.getByRole('button',{name:'Open navigation',exact:true}).click();await choose.click();
 const modalAudit=await new AxeBuilder({page}).include('.workspace-dialog').analyze();expect(modalAudit.violations.filter(v=>v.impact==='serious'||v.impact==='critical')).toEqual([]);
 await page.getByRole('dialog',{name:'Choose your workspace'}).getByRole('link',{name:/^Open workspace overview/}).click();
 await expect(page).toHaveURL(/\/hub$/);await expect(page.locator('.st-workspace-model')).toHaveCount(2);await expect(page.getByRole('link',{name:'Open Echo',exact:true}).or(page.getByRole('button',{name:'Open Echo',exact:true}))).toBeVisible();
});
