import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

const SHA='a'.repeat(40),HEAD='b'.repeat(40);
function fixture(){
 const inventory={repository:'nageshmadaram/sterling',main_sha:SHA,fetched_at:new Date().toISOString(),stale:false,
  open_count:1,draft_count:0,ci_complete:true,failed_workflows:0,in_progress_workflows:1,
  pull_requests:[{number:541,title:'Live delivery infographic',draft:false,head_sha:HEAD,updated_at:new Date().toISOString(),url:'https://github.com/nageshmadaram/sterling/pull/541',mergeable:true,mergeable_state:'clean',ci:{status:'in_progress',failed:0,in_progress:1,total:1}}]};
 return {inventory,delivery:{repository:inventory.repository,connection:{connected:true,configured:true,needs_reconnect:false,error:null},github_error:null,
  github:{inventory,recent:[{number:540,title:'Compatible frontend publication',head_sha:HEAD,merge_sha:SHA,merged_at:new Date().toISOString(),state:'merged',url:'https://github.com/nageshmadaram/sterling/pull/540'}],
   checks:{[SHA]:[{name:'Backend regression',provider:'github-actions',status:'in_progress',conclusion:null,execution:'unknown',url:'https://github.com/nageshmadaram/sterling/actions/runs/1'}]},fetched_at:new Date().toISOString(),stale:false,required_checks:[],policy_scope:'branch protection'},
  runtime:{observed_at:new Date().toISOString(),supervisor_fresh:true,target_sha:SHA,build_ready:true,update_pending:false,blocker:null,backend_sha:'c'.repeat(40),dev_mode:'published_alias',
   sites:[{id:'local',url:'http://127.0.0.1:5180',sha:SHA,verified:true},{id:'dev',url:'http://127.0.0.1:5174',sha:SHA,verified:true},{id:'cloudflare',url:'https://sample-tunnel.trycloudflare.com',sha:SHA,verified:true}]}}};
}

for(const preset of ['stellar','stellar-dark'] as const)for(const mode of ['horizontal','vertical'] as const)for(const width of [390,1440]){
 test(`${preset} ${mode} at ${width}: actual Pull Requests page with mocked evidence`,async({page},info)=>{
  await page.setViewportSize({width,height:1100});
  await mockGuidelinesApp(page,preset,false,false,true);
  const data=fixture();
  await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:data.delivery}));
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:true,configured:true,can_configure:true,error:null}}));
  await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:data.inventory}));
  await page.goto('/kite');
  const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
  if(await trigger.isVisible())await trigger.click();
  const rail=page.getByTestId('stellar-navigation-rail');
  await rail.locator('summary').filter({hasText:'Workspace'}).click();
  await rail.getByRole('button',{name:'Pull Requests',exact:true}).click();
  const flow=page.getByRole('region',{name:'Live delivery view'});
  await expect(flow.getByText('All 3 verified')).toBeVisible();
  await expect(page.getByLabel('Watchlist pane',{exact:true})).toHaveCount(0);
  if(width===1440)expect((await flow.boundingBox())!.width).toBeGreaterThan(1000);
  await flow.getByRole('button',{name:mode==='horizontal'?'↔ Horizontal':'↕ Vertical'}).click();
  await expect(flow.getByRole('list',{name:'Delivery stages'}).getByRole('listitem')).toHaveCount(7);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  const audit=await new AxeBuilder({page}).include('.delivery-view').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
  await flow.scrollIntoViewIfNeeded();
  await page.screenshot({path:info.outputPath('delivery-'+mode+'-'+width+'.png'),fullPage:false});
  expect(await flow.locator('.delivery-step.active .delivery-stage-icon').evaluate(el=>getComputedStyle(el).animationName)).toBe('delivery-pulse');
  await page.emulateMedia({reducedMotion:'reduce'});
  const animation=await flow.locator('.delivery-step.active .delivery-stage-icon').evaluate(el=>getComputedStyle(el).animationName);
  expect(animation).toBe('none');
  await flow.getByRole('combobox',{name:'Follow'}).selectOption('541');
  await expect(flow.getByText('Awaiting merge')).toBeVisible();
  await expect(flow.getByText('All 3 verified')).toHaveCount(0);
 });
}
