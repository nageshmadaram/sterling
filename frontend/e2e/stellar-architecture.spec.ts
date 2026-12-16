import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {mockStellarApp,type StellarScenario} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';

test.describe('Stellar architecture',()=>{
test.beforeEach(async({page})=>{await serveStellarBuild(page);});

async function ready(page: Page) {
  await expect(page.getByTestId('stellar-app-shell')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20_000});
}
const legacy = '.term-root,.sterling-workspace-shell,.kw-pane,.kite-activity-rail,.stellar-rail,.kite-topnav,.mobile-pane-tabs';
async function sidebar(page: Page) {
  const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
  if (await trigger.isVisible()) await trigger.click();
  return page.getByRole('complementary',{name:'Sterling navigation'}).or(page.getByRole('dialog',{name:'Sterling navigation'}));
}
for (const theme of ['stellar','stellar-dark'] as const) for (const width of [390,960,1440]) {
  test(`${theme} ${width}: independent responsive shell with verified metrics`,async({page},info) => {
    const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
    await page.setViewportSize({width,height:960});
    await mockStellarApp(page,theme);
    await page.goto('/kite');await ready(page);
    await expect(page.locator(legacy)).toHaveCount(0);
    await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
    await expect(page.getByRole('region',{name:'AVAILABLE MARGIN',exact:true})).toContainText('₹2,75,640');
    await expect(page.getByRole('region',{name:'HOLDINGS VALUE',exact:true})).toContainText('₹33,080');
    await expect(page.getByRole('region',{name:'OPEN POSITION P&L',exact:true})).toContainText('₹240');
    await expect(page.getByLabel('System and data status')).toContainText('Live routing off');
    await expect(page.getByRole('img',{name:/NIFTY 50, .*daily observations/})).toBeVisible();
    const geometry=await page.evaluate(()=>({page:document.documentElement.scrollWidth,viewport:innerWidth,canvas:document.querySelector('.st-stage')!.getBoundingClientRect().right}));
    expect(geometry.page).toBeLessThanOrEqual(width+1);expect(geometry.canvas).toBeLessThanOrEqual(width+1);
    await page.screenshot({path:info.outputPath(`${theme}-${width}.png`)});
    const rail=await sidebar(page);
    await expect(rail.getByRole('navigation',{name:'Accessible workspaces'})).toHaveCount(0);
    const system=rail.getByRole('button',{name:'System',exact:true});
    await expect(system).toHaveAttribute('aria-expanded','false');
    await expect(rail.getByRole('button',{name:'Settings',exact:true})).toHaveCount(0);
    await system.click();await expect(rail.getByRole('button',{name:'Settings',exact:true})).toBeVisible();
    await system.click();await expect(system).toHaveAttribute('aria-expanded','false');
    await expect(rail.getByRole('navigation',{name:'KITE modules'}).getByRole('button',{name:'Overview',exact:true})).toHaveAttribute('aria-current','page');
    await rail.getByRole('button',{name:'Positions',exact:true}).click();
    if(width<=960) await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
    await expect(page.getByRole('heading',{name:'Positions',exact:true}).first()).toBeVisible();
    await expect(page.locator(legacy)).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test('global commands support filtering, keyboard selection, Escape and focus restoration',async({page})=>{
  await mockStellarApp(page);await page.goto('/kite');await ready(page);
  const trigger=page.getByRole('button',{name:'Open command palette',exact:true});
  await trigger.focus();await page.keyboard.press('Control+k');
  const dialog=page.getByRole('dialog',{name:'Sterling command palette'});
  const input=dialog.getByRole('combobox',{name:'Search Sterling'});
  await expect(input).toBeFocused();
  await input.fill('nonesuch-unmatched-command');await expect(dialog.getByText('No matching commands')).toBeVisible();
  await input.fill('PCR');await page.keyboard.press('Enter');
  await expect(dialog).toHaveCount(0);await expect(page.locator('.st-kite h1')).toHaveText('PCR analytics');
  await trigger.focus();await page.keyboard.press('Meta+k');await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);await expect(trigger).toBeFocused();
});

test('sidebar and command destinations obey grants, visibility and saved module visibility',async({page})=>{
  await mockStellarApp(page);
  await page.route('**/api/v1/auth/me',route=>route.fulfill({json:{user_id:'limited',username:'Limited',role:'user',administrator:false,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:false},policy_revision:1}}));
  const protectedRequests:string[]=[];page.on('request',request=>{if(new URL(request.url()).pathname.startsWith('/api/v1/kite/'))protectedRequests.push(request.url());});
  await page.goto('/kite');await ready(page);
  await expect(page.getByRole('heading',{name:'Workspace unavailable'})).toBeVisible();
  const rail=await sidebar(page);await expect(rail.getByRole('button',{name:'Kite',exact:true})).toHaveCount(0);
  await expect(rail.getByRole('button',{name:'Space',exact:true})).toHaveCount(0);await expect(rail.getByRole('button',{name:'Administration',exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:'Open command palette'}).click();
  const commands=page.getByRole('listbox',{name:'Matching commands'});
  await expect(commands.getByRole('option').filter({hasText:'PCR analytics'})).toHaveCount(0);
  await expect(commands.getByRole('option').filter({hasText:'Administration'})).toHaveCount(0);
  expect(protectedRequests).toEqual([]);
});

test('compact density persists and changes actual table ergonomics',async({page})=>{
  await mockStellarApp(page);await page.goto('/kite');await ready(page);
  const cell=page.locator('.st-data-table tbody td').first();await expect(cell).toBeVisible();
  const comfortable=await cell.evaluate(node=>getComputedStyle(node).paddingTop);
  await page.getByRole('group',{name:'Data density'}).getByRole('button',{name:'Compact',exact:true}).click();
  const compact=await cell.evaluate(node=>getComputedStyle(node).paddingTop);
  expect(parseFloat(compact)).toBeLessThan(parseFloat(comfortable));
  await page.reload();await ready(page);await expect(page.getByTestId('stellar-app-shell')).toHaveAttribute('data-density','compact');
});

test('desktop collapse persists and phone drawer traps and restores focus',async({page})=>{
  await page.setViewportSize({width:1440,height:960});await mockStellarApp(page);await page.goto('/kite');await ready(page);
  await page.getByRole('button',{name:'Collapse sidebar',exact:true}).click();await expect(page.getByTestId('stellar-app-shell')).toHaveAttribute('data-collapsed','true');
  await page.reload();await ready(page);await expect(page.getByRole('button',{name:'Expand sidebar'})).toBeVisible();
  await page.setViewportSize({width:390,height:844});const trigger=page.getByRole('button',{name:'Open navigation',exact:true});await trigger.click();
  const drawer=page.getByRole('dialog',{name:'Sterling navigation'});await expect(drawer.getByRole('button',{name:'Close navigation',exact:true})).toBeFocused();
  await page.keyboard.press('Shift+Tab');await expect(drawer.getByRole('button',{name:'Account & appearance',exact:true})).toBeFocused();
  await page.keyboard.press('Tab');await expect(drawer.getByRole('button',{name:'Close navigation',exact:true})).toBeFocused();
  await page.keyboard.press('Escape');await expect(drawer).toHaveCount(0);await expect(trigger).toBeFocused();
  await expect(page.getByTestId('stellar-app-shell')).not.toHaveAttribute('inert','');
});

for (const scenario of ['offline','empty','partial','failed'] as StellarScenario[]) {
  test(`${scenario}: missing account data never becomes a fabricated zero`,async({page})=>{
    await mockStellarApp(page,'stellar',scenario);await page.goto('/kite');await ready(page);
    const metric=page.getByRole('region',{name:'HOLDINGS VALUE',exact:true});
    if(scenario==='empty') {await expect(metric).toContainText('₹0');await expect(page.getByText('No holdings returned',{exact:true})).toBeVisible();}
    else {await expect(metric.locator('strong')).toHaveText('—');await expect(metric).not.toContainText('₹0');}
    if(scenario==='failed')await expect(page.getByText('Holdings unavailable',{exact:true})).toBeVisible({timeout:15000});
    if(scenario==='offline')await expect(page.getByText('Connect to view holdings',{exact:true})).toBeVisible();
    if(scenario==='partial')await expect(page.locator('.st-portfolio-totals dd').first()).toHaveText('₹32,400');
  });
}

test('switching interface preserves account identity and keeps theme selection independent',async({page})=>{
  await mockStellarApp(page);await page.goto('/kite');await ready(page);
  await page.getByRole('button',{name:'Menu',exact:true}).click();await page.getByRole('dialog',{name:'Account and navigation'}).getByRole('button',{name:/^Appearance(?:\s|$)/}).click();
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});await expect(profile).toBeVisible();
  const handle=await profile.elementHandle();
  await profile.getByRole('button',{name:'light',exact:true}).click();
  await expect(page.getByTestId('stellar-app-shell')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-interface-mode','new');
  await expect(page.locator('html')).toHaveAttribute('data-appearance','default');
  await profile.getByRole('button',{name:'Classic interface',exact:true}).click();
  await expect(page.getByTestId('stellar-app-shell')).toHaveCount(0);await expect(page.locator('.term-root')).toHaveCount(1);
  await expect(page.locator('html')).toHaveAttribute('data-interface-mode','classic');
  expect(await handle!.evaluate(node=>node.isConnected)).toBe(true);
  await profile.getByRole('button',{name:'New interface',exact:true}).click();await expect(page.getByTestId('stellar-app-shell')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-interface-mode','new');
  expect(await handle!.evaluate(node=>node.isConnected)).toBe(true);
  await profile.getByRole('button',{name:'Close profile',exact:true}).click();await expect(page.locator(legacy)).toHaveCount(0);
});

test('focused tools use integrated regions and replay without mounting a dock',async({page})=>{
  const writes:string[]=[];
  page.on('request',request=>{const path=new URL(request.url()).pathname;if(request.method()!=='GET'&&/\/kite\/(orders|positions|gtt)|\/ops\/(kill|resume|safe)/.test(path))writes.push(path);});
  await mockStellarApp(page);await page.goto('/kite');await ready(page);
  const tabs=page.getByRole('group',{name:'Workspace view'});
  for(const label of ['Watchlist','Signals','Terminal']){await tabs.getByRole('button',{name:label,exact:true}).click();await expect(page.locator('.st-kite h1')).toHaveText(label);}
  await tabs.getByRole('button',{name:'Replay',exact:true}).click();await expect(page.getByTestId('stellar-replay')).toBeVisible();
  await expect(page.locator('.replay-dock,.kw-pane')).toHaveCount(0);await expect(page.getByRole('button',{name:'Resize replay dock'})).toHaveCount(0);
  expect(writes).toEqual([]);
});

test('new shell, overview and command palette meet accessibility checks',async({page})=>{
  await page.setViewportSize({width:1440,height:1100});await mockStellarApp(page);await page.goto('/kite');await ready(page);
  const overview=await new AxeBuilder({page}).include('.st-app-header').include('.st-sidebar').include('.st-dashboard').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(overview.violations.map(item=>({id:item.id,targets:item.nodes.map(node=>node.target)}))).toEqual([]);
  await page.getByRole('button',{name:'Open command palette',exact:true}).click();
  const commands=await new AxeBuilder({page}).include('.st-command').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(commands.violations.map(item=>({id:item.id,targets:item.nodes.map(node=>node.target)}))).toEqual([]);
});

for (const theme of ['stellar','stellar-dark'] as const) for (const width of [390,1440]) {
  test(`${theme} ${width}: product ledger filters, density and dialog focus`,async({page},info)=>{
    await page.setViewportSize({width,height:960});await mockStellarApp(page,theme);
    await page.route('**/api/v1/kite/orders',route=>route.fulfill({json:[
      {order_id:'working-1',tradingsymbol:'ALPHA',exchange:'NSE',product:'CNC',status:'OPEN',quantity:5,filled_quantity:0,transaction_type:'BUY',average_price:0},
      {order_id:'complete-1',tradingsymbol:'BETA',exchange:'NSE',product:'CNC',status:'COMPLETE',quantity:2,filled_quantity:2,transaction_type:'BUY',average_price:100},
    ]}));
    await page.goto('/kite');await ready(page);
    let rail=await sidebar(page);await rail.getByRole('button',{name:'Orders',exact:true}).click();
    await expect(page.getByLabel('Order summary')).toBeVisible();
    await page.getByRole('group',{name:'Order status'}).getByRole('button',{name:'Working',exact:true}).click();
    await expect(page.locator('.st-order-ledger table')).toContainText('ALPHA');await expect(page.locator('.st-order-ledger table')).not.toContainText('BETA');
    await page.getByRole('searchbox',{name:'Search orders'}).fill('BETA');await expect(page.getByText('No matching orders')).toBeVisible();
    await page.getByRole('button',{name:'Clear filters'}).click();await expect(page.locator('.st-order-ledger table')).toContainText('BETA');
    const cell=page.locator('.st-order-ledger tbody td').first();const comfortable=await cell.evaluate(node=>parseFloat(getComputedStyle(node).paddingTop));
    await page.getByRole('group',{name:'Data density'}).getByRole('button',{name:'Compact',exact:true}).click();
    expect(await cell.evaluate(node=>parseFloat(getComputedStyle(node).paddingTop))).toBeLessThan(comfortable);
    await page.getByRole('tab',{name:'Alerts',exact:true}).click();const opener=page.getByRole('button',{name:'New alert',exact:true});await opener.click();
    const dialog=page.getByRole('dialog',{name:'New alert',exact:true});await expect(dialog).toBeVisible();
    expect(await dialog.evaluate(node=>Boolean(node.closest('.stellar-app')))).toBe(false);
    await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);await expect(opener).toBeFocused();
    rail=await sidebar(page);await rail.getByRole('button',{name:'Positions',exact:true}).click();
    await expect(page.getByLabel('Position summary')).toBeVisible();await page.getByRole('textbox',{name:'Search positions'}).fill('no-match');
    await expect(page.getByText('No matching positions')).toBeVisible();await page.getByRole('button',{name:'Clear search'}).click();
    const geometry=await page.evaluate(()=>({width:document.documentElement.scrollWidth,viewport:innerWidth}));expect(geometry.width).toBeLessThanOrEqual(geometry.viewport+1);
    await page.screenshot({path:info.outputPath(`${theme}-${width}-positions.png`)});await expect(page.locator(legacy)).toHaveCount(0);
    const more=page.getByRole('button',{name:'More actions for ALPHA'});await more.focus();await page.keyboard.press('ArrowDown');
    const actions=page.getByRole('menu',{name:'Actions for ALPHA'});await expect(actions.getByRole('menuitem',{name:'Exit',exact:true})).toBeFocused();
    const bounds=await actions.boundingBox();expect(bounds).not.toBeNull();expect(bounds!.x).toBeGreaterThanOrEqual(0);expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(width);expect(bounds!.y+bounds!.height).toBeLessThanOrEqual(960);
    await actions.getByRole('menuitem',{name:'Info',exact:true}).click();
    const details=page.getByRole('dialog',{name:'ALPHA',exact:true});await expect(details).toBeVisible();await expect(details.locator('.st-depth-table')).toContainText('1,247.90');
    await page.keyboard.press('Escape');await expect(details).toHaveCount(0);await expect(more).toBeFocused();
    const analyze=page.getByRole('button',{name:'Analyze',exact:true});await analyze.click();await expect(page.getByRole('dialog',{name:'Positions analytics'})).toBeVisible();await page.keyboard.press('Escape');await expect(analyze).toBeFocused();
    await page.getByRole('button',{name:'Settings',exact:true}).click();const display=page.getByRole('dialog',{name:'Display settings'});await expect(display).toBeVisible();
    const checkbox=display.getByRole('checkbox',{name:'Show exchange badge'});await expect(checkbox).toBeVisible();expect(await checkbox.evaluate(node=>node.getBoundingClientRect().height)).toBeGreaterThan(0);expect(await checkbox.evaluate(node=>node.getBoundingClientRect().height)).toBeLessThan(34);
    await page.keyboard.press('Escape');

  });
}

for(const theme of ['stellar','stellar-dark'] as const)for(const width of [390,960,1440])test(`workspace models and workflow guides ${theme} ${width}`,async({page},info)=>{
 await page.setViewportSize({width,height:960});await page.emulateMedia({reducedMotion:'reduce'});await mockStellarApp(page,theme);await page.goto('/hub');await ready(page);
 await expect(page.getByRole('heading',{name:/Welcome/})).toBeVisible();await expect(page.locator('.st-workspace-model')).toHaveCount(3);await expect(page.getByText('AVAILABLE WORKSPACES',{exact:true})).toHaveCount(0);
 const guide=page.locator('.st-workspace-journey').first();await guide.locator('summary').click();await guide.getByRole('button',{name:'Authorize',exact:true}).click();await expect(guide.getByRole('status')).toContainText('Server-side permissions');await guide.getByRole('button',{name:'Track',exact:true}).click();await expect(guide.getByRole('status')).toContainText('reconciliation');await expect(page).toHaveURL(/\/hub$/);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 const report=await new AxeBuilder({page}).include('.st-hub').analyze();expect(report.violations.filter(v=>['serious','critical'].includes(v.impact||''))).toEqual([]);
 await page.screenshot({path:info.outputPath(`workspace-models-${theme}-${width}.png`)});
 await page.getByRole('button',{name:'Open Kite',exact:true}).click();await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
});

});
