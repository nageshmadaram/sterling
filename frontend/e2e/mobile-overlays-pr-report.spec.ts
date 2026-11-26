import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

test.beforeEach(async({page})=>{
  await serveStellarBuild(page);
  await page.setViewportSize({width:390,height:740});
  await page.emulateMedia({reducedMotion:'reduce'});
});

test('Classic desktop Arc exposes navigation before its aligned SterlingHQ wordmark',async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  await mockGuidelinesApp(page,'light',true,false,true);
  await page.goto('/kite');
  const header=page.locator('.sterling-header-row');
  const toggle=header.getByRole('button',{name:'Open navigation'});
  const brand=header.locator('.sterling-home-button .sterling-brand-text');
  const label=header.locator('[data-testid="kite-current-workspace"]');
  await expect(toggle).toBeVisible();
  await expect(brand).toHaveText('SterlingHQ');
  await expect(label).toHaveText('Arc');
  const a=await toggle.boundingBox(),b=await brand.boundingBox(),c=await label.boundingBox();
  expect(a&&b&&c).toBeTruthy();
  expect(a!.x+a!.width).toBeLessThanOrEqual(b!.x+8);
  expect(b!.x+b!.width).toBeLessThanOrEqual(c!.x+8);
  await toggle.click();
  const drawer=page.getByRole('dialog',{name:'Arc navigation'});
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText('Pinned')).toBeVisible();
  await drawer.getByRole('button',{name:'Close navigation'}).click();
  await expect(drawer).toHaveCount(0);
  await expect(header.getByRole('navigation',{name:'Desktop horizontal bookmarks'})).toBeVisible();
});

test('Classic mobile keeps one visible left-navigation opener beside SterlingHQ',async({page})=>{
  await mockGuidelinesApp(page,'light',true,false,true);
  await page.goto('/kite');
  const header=page.locator('.sterling-header-row');
  await expect(header.getByRole('button',{name:'Open navigation'})).toBeVisible();
  await expect(header.locator('.sterling-home-button .sterling-brand-text')).toHaveText('SterlingHQ');
  await header.getByRole('button',{name:'Open navigation'}).click();
  await expect(page.getByRole('dialog',{name:'Arc navigation'})).toBeVisible();
});

test('930px tablet drawer consumes browser Back without leaving Arc',async({page})=>{
  await page.setViewportSize({width:930,height:740});
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.goto('/kite');
  await expect(page.locator('.st-stage .st-kite-runtime')).toBeVisible();
  await page.getByRole('button',{name:'Open navigation'}).click();
  const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
  await expect(drawer).toBeVisible();
  await page.goBack();
  await expect(drawer).toHaveCount(0);
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await expect(page.locator('.st-stage .st-kite-runtime')).toBeVisible();
});

test('iPhone Safari host shell and left drawer remain inside the live visible viewport',async({page})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'userAgent',{configurable:true,
      value:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'});
  });
  await page.setViewportSize({width:390,height:844});
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.goto('/kite');
  await expect(page.locator('html[data-sterling-ios]')).toHaveCount(1);
  const shell=page.locator('.stellar-app');
  await expect(shell).toBeVisible();
  for(const size of [{width:390,height:844},{width:375,height:667},{width:844,height:390}]){
    await page.setViewportSize(size);
    await expect.poll(()=>shell.evaluate(el=>Math.round(el.getBoundingClientRect().height)))
      .toBeLessThanOrEqual(size.height+2);
    const width=await page.evaluate(()=>document.documentElement.scrollWidth);
    expect(width).toBeLessThanOrEqual(size.width+2);
    await page.getByRole('button',{name:'Open navigation'}).click();
    const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
    await expect(drawer).toBeVisible();
    const box=await drawer.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.x).toBeGreaterThanOrEqual(-1);
    expect(box!.x+box!.width).toBeLessThanOrEqual(size.width+2);
    expect(box!.height).toBeLessThanOrEqual(size.height+2);
    await drawer.getByRole('button',{name:'Close navigation'}).click();
    await expect(drawer).toHaveCount(0);
  }
});

test('non-iOS browser keeps the original shell without WebKit geometry overrides',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.goto('/kite');
  await expect(page.locator('html[data-sterling-ios]')).toHaveCount(0);
  await expect(page.locator('.stellar-app')).toBeVisible();
  expect(await page.locator('html').evaluate(el=>
    el.style.getPropertyValue('--sterling-ios-visible-height'))).toBe('');
});

test('mobile chooser and isolated account pages stay within the header-safe viewport',async({page})=>{
  await mockGuidelinesApp(page,'light',false,false,true,{
    sterling_appearance_v1:JSON.stringify({base:'light',preset:'',interfaceGuidelines:true,startScreen:'chooser',motion:'off'}),
  });
  await page.goto('/');
  const chooser=page.getByRole('dialog',{name:'Choose your workspace'});
  await expect(chooser).toBeVisible();
  await expect(chooser.getByText('Current workspace')).toHaveCount(0);
  const chooserBox=await chooser.boundingBox();
  expect(chooserBox).not.toBeNull();
  expect(chooserBox!.x).toBeGreaterThanOrEqual(0);
  expect(chooserBox!.x+chooserBox!.width).toBeLessThanOrEqual(391);
  await page.keyboard.press('Escape');
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});
  await expect(profile.getByRole('region',{name:'SterlingHQ account overview'})).toBeVisible();
  const closeIcon=profile.getByRole('button',{name:'Close profile'});
  await expect(closeIcon).toHaveCSS('border-top-width','0px');
  await expect(closeIcon).toHaveCSS('box-shadow','none');
  const panel=profile.locator('.profile-panel-redesign');
  await expect(panel).toBeVisible();
  const bounds=await panel.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.x).toBeGreaterThanOrEqual(0);
  expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(391);
  expect(bounds!.y).toBeGreaterThanOrEqual(48);
  expect(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  const routes=[
    {button:'My profile',region:'My profile'},
    {button:'Appearance Studio',region:'Appearance'},
    {button:'Navigation & shortcuts',region:'Navigation & shortcuts'},
    {button:'Account security',region:'Account security'},
    {button:'Active sessions',region:'Active sessions'},
  ];
  for(const route of routes){
    await profile.getByRole('button',{name:route.button,exact:true}).click();
    await expect(profile.getByRole('region',{name:route.region,exact:true})).toBeVisible();
    await expect(profile.getByRole('tablist',{name:'Account settings sections'})).toHaveCount(0);
    for(const other of routes.filter(row=>row.region!==route.region)){
      await expect(profile.getByRole('region',{name:other.region,exact:true})).toHaveCount(0);
    }
    const width=await panel.evaluate(el=>el.scrollWidth-el.clientWidth);
    expect(width,route.button+' horizontal overflow').toBeLessThanOrEqual(1);
    await profile.getByRole('button',{name:'Back to account settings'}).click();
    await expect(profile.getByRole('region',{name:'SterlingHQ account overview'})).toBeVisible();
  }
});

test('mobile GitHub PR dropdown drives the delivery visualization and supports vertical scroll',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:true,configured:true,can_configure:true,access_allowed:true}}));
  const main='a'.repeat(40),head='b'.repeat(40),checked=new Date().toISOString();
  await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:{
    repository:'nageshmadaram/sterling',main_sha:main,fetched_at:checked,stale:false,
    open_count:1,draft_count:1,ci_complete:false,failed_workflows:null,in_progress_workflows:null,
    pull_requests:[{number:789,title:'Mobile scrolling repair',draft:true,head_sha:head,updated_at:checked,
      mergeable:null,mergeable_state:'unknown',state:'open',url:'https://github.com/nageshmadaram/sterling/pull/789',
      ci:{status:'unavailable',failed:null,in_progress:null,total:null}}],
  }}));
  await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:{
    repository:'nageshmadaram/sterling',connection:{connected:true,configured:true,needs_reconnect:false,error:null},
    github_error:'GitHub App unavailable',github:{inventory:{main_sha:main,pull_requests:[{
      number:789,title:'Mobile scrolling repair',head_sha:head,url:'https://github.com/nageshmadaram/sterling/pull/789',
    }]},recent:[],checks:{},fetched_at:checked,stale:false,required_checks:null,policy_scope:'unknown'},
    runtime:{observed_at:checked,supervisor_fresh:false,target_sha:null,build_ready:null,
      update_pending:null,blocker:null,backend_sha:null,dev_mode:null,
      sites:[{id:'local',url:null,sha:null,verified:false},{id:'dev',url:null,sha:null,verified:false},
        {id:'cloudflare',url:null,sha:null,verified:false}]},
  }}));
  await page.goto('/github');
  const select=page.getByRole('combobox',{name:'Select PR to visualize'});
  await expect(select).toBeVisible();
  await select.selectOption('789');
  const inspected=page.waitForRequest(request=>request.url().includes('/api/v1/ops/release-control?pr_number=789'));
  await page.getByText('Detailed PR checks and evidence').click();
  await inspected;
  await expect(page).toHaveURL(/(?:[?&])pr=789(?:&|$)/);
  await expect(page.getByText(/Tracing PR #789/)).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Follow PR delivery'})).toHaveCount(0);
  await expect(page.getByRole('combobox',{name:'Release control target'})).toHaveCount(0);
  await expect(page.getByRole('list',{name:'Delivery stages'}).getByRole('button')).toHaveCount(7);
  await expect(page.locator('.delivery-flow-viewport.vertical')).toBeVisible();
  const stage=page.locator('.stellar-app .st-stage');
  await expect(stage).toBeVisible();
  // GitHub is intentionally the only vertical scroll owner, with the stage
  // clipped to avoid nested mobile touch scrolling.
  const shell=stage.locator(':scope > .github-workspace');
  await expect(shell).toBeVisible();
  await expect.poll(()=>shell.evaluate(el=>el.scrollHeight>el.clientHeight)).toBe(true);
  await shell.evaluate(el=>{el.scrollTop=el.scrollHeight;});
  await expect.poll(()=>shell.evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
  expect(await shell.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await page.reload();
  await expect(page.getByRole('combobox',{name:'Select PR to visualize'})).toHaveValue('789');
  await expect(page.getByText(/Tracing PR #789/)).toBeVisible();
});

test('active Echo workspace has a Home-style selected state in mobile chooser',async({page})=>{
  await mockGuidelinesApp(page,'light',false,false,true);
  await page.goto('/radio');
  await page.getByRole('button',{name:'Choose workspace',exact:true}).click();
  const chooser=page.getByRole('dialog',{name:'Choose your workspace'});
  await expect(chooser).toBeVisible();
  const active=chooser.getByRole('link',{name:'Open Echo',exact:true});
  await expect(active).toHaveAttribute('aria-current','page');
  await expect(active).toHaveClass(/is-current/);
  await expect(active.getByText('Current workspace')).toBeVisible();
  await expect(active).toHaveCSS('background-color','rgb(255, 244, 238)');
  await expect(chooser.getByRole('link',{name:'Open Space',exact:true})).not.toHaveClass(/is-current/);
});

test('classic mobile disconnected Releases setup has no horizontal clipping',async({page})=>{
  await mockGuidelinesApp(page,'light',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:false,configured:false,can_configure:true,access_allowed:true}}));
  await page.goto('/github');
  await expect(page.getByRole('heading',{name:'Connect GitHub once'})).toBeVisible();
  await expect(page.getByLabel('GitHub App client ID')).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Select PR to visualize'})).toHaveCount(0);
  await page.evaluate(()=>window.scrollTo(0,document.scrollingElement!.scrollHeight));
  expect(await page.evaluate(()=>document.scrollingElement!.scrollTop>=0)).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});

test('mobile release evidence tracker uses one vertical scroller across cards',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:true,configured:true,can_configure:true,access_allowed:true,
  }}));
  await page.goto('/github?view=tracker');
  await expect(page.getByRole('heading',{name:'Release Evidence Tracker'})).toBeVisible();

  const host=page.locator('.stellar-app .st-stage > .github-workspace');
  const tracker=page.getByRole('main',{name:'Release evidence tracker'});
  await expect(tracker).toBeVisible();
  await expect.poll(()=>host.evaluate(el=>el.scrollHeight>el.clientHeight)).toBe(true);

  // The old standalone tracker height:100%/overflow:auto and nested lists
  // intercepted swipes after consolidation into Releases.
  for(const selector of ['.release-tracker','.rt-targets','.rt-list','.rt-timeline']){
    await expect.poll(()=>page.locator(selector).evaluate(el=>getComputedStyle(el).overflowY)).toBe('visible');
  }
  await page.locator('.rt-targets').hover();
  const before=await host.evaluate(el=>el.scrollTop);
  await page.mouse.wheel(0,550);
  await expect.poll(()=>host.evaluate(el=>el.scrollTop)).toBeGreaterThan(before);
  expect(await host.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
});

test('mobile Releases has clickable Home/Releases breadcrumbs and a permission-aware bottom bar',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:false,can_configure:true,access_allowed:true,
  }}));
  await page.goto('/github?view=tracker');
  const nav=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(nav).toBeVisible();
  await expect(nav.getByRole('button',{name:'Releases, current page'})).toHaveAttribute('aria-current','page');
  await expect(nav.getByRole('button',{name:'Go to workspace overview'})).toBeVisible();
  await expect(page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'})).toBeVisible();
  const box=await nav.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y+box!.height).toBeLessThanOrEqual(741);
  const selectedBox=await nav.getByRole('button',{name:'Releases, current page'}).boundingBox();
  expect(selectedBox).not.toBeNull();
  expect(selectedBox!.x).toBeGreaterThanOrEqual(0);
  expect(selectedBox!.x+selectedBox!.width).toBeLessThanOrEqual(391);
  await page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'}).click();
  // Direct links return to KITE rather than the chooser or sign-in.
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await expect(nav.getByRole('button',{name:'Open Arc Home'})).toBeVisible();

  // Enter from KITE, then Back must preserve the signed-in workspace.
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'kite'})));
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'github'})));
  await expect(page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'})).toBeVisible();
  const errors:string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'}).click();
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  expect(errors.filter(message=>/Maximum call stack|too much recursion|RangeError/.test(message))).toEqual([]);
  await expect(nav).toBeVisible();
  await expect(nav.getByRole('button',{name:'Open Signals'})).toBeVisible();
});

test('Releases bottom bar can exit to Echo without a full reload',async({page})=>{
  await mockGuidelinesApp(page,'lightv2',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:false,can_configure:true,access_allowed:true,
  }}));
  await page.goto('/github');
  const nav=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(nav.getByRole('button',{name:'Go to Echo'})).toBeVisible();
  await nav.getByRole('button',{name:'Go to Echo'}).click();
  await expect(page).toHaveURL(/\/radio(?:[?#]|$)/);
  await expect(nav).toHaveCount(0);
});


test('Stellar utility pages retain a shared footer and clickable Home breadcrumb',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.goto('/kite');
  await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
  const footer=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(footer).toHaveCount(1);
  for(const [id,name] of [
    ['help','Help'],['changelog','Release notes'],['todo','To-do'],['connect','Settings'],
  ] as const){
    await page.evaluate(id=>window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:id})),id);
    const trail=page.getByRole('navigation',{name:'Breadcrumb'});
    await expect(trail.getByRole('button',{name:'Home'})).toBeVisible();
    await expect(trail.getByText(name,{exact:true})).toBeVisible();
    await expect(footer).toBeVisible();
    await expect(footer.getByRole('button',{name:'Open Signals'})).toBeVisible();
    const bounds=await footer.boundingBox();
    expect(bounds).not.toBeNull();
    expect(bounds!.y+bounds!.height).toBeLessThanOrEqual(741);
    await trail.getByRole('button',{name:'Home'}).click();
    await expect(page.getByRole('button',{name:`Close ${name} and return to Arc Home`})).toHaveCount(0);
  }
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'help'})));
  await expect(page.getByRole('navigation',{name:'Breadcrumb'}).getByText('Help',{exact:true})).toBeVisible();
  await footer.getByRole('button',{name:'Open Signals'}).click();
  await expect(page.getByRole('main',{name:'Arc workspace'})).toHaveAttribute('data-view','signals');
  await page.goBack();
  await expect(page.getByRole('main',{name:'Arc workspace'})).toHaveAttribute('data-view','overview');
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
});

test('legacy Releases menu uses in-app routing and Home never reopens chooser',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:true,can_connect:true,access_allowed:true,
  }}));
  await page.goto('/kite');
  await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
  await page.evaluate(()=>{
    (window as unknown as {sterlingNavigationMarker?:string}).sterlingNavigationMarker='retained';
    window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'release-tracker'}));
  });
  await expect(page).toHaveURL(/\/github\?view=tracker/);
  expect(await page.evaluate(()=>(window as unknown as {sterlingNavigationMarker?:string}).sterlingNavigationMarker)).toBe('retained');
  const footer=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(footer).toBeVisible();
  await page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'}).click();
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
});

test('LightV2 KITE utility content retains its native mobile dock without duplication',async({page})=>{
  await mockGuidelinesApp(page,'lightv2',true,false,true);
  await page.goto('/kite');
  await expect(page.getByTestId('kite-workspace')).toBeVisible();
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'todo'})));
  await expect(page.getByRole('navigation',{name:'Breadcrumb'}).getByText('To-do',{exact:true})).toBeVisible();
  await expect(page.getByRole('navigation',{name:'Mobile workspace navigation'})).toHaveCount(0);
  await expect(page.getByRole('tablist',{name:'Workspace panes'})).toBeVisible();
  await page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'}).click();
  await expect(page.getByTestId('kite-workspace')).toBeVisible();
});

test('direct Releases hardware Back stays inside authenticated Sterling',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:true,can_connect:true,access_allowed:true,
  }}));
  await page.goto('/github');
  await expect(page.getByRole('heading',{name:'Releases',exact:true})).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
});


test('account menu Help and About keep the authenticated shell and Back restores KITE',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.goto('/kite');
  await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
  for(const [item,query,title] of [
    ['Help & access','help','Find your way back in.'],
    ['About SterlingHQ','about','A space that adapts to you.'],
  ] as const){
    await page.getByRole('button',{name:'Menu',exact:true}).click();
    const account=page.getByRole('dialog',{name:'SterlingHQ profile'});
    await expect(account.getByRole('region',{name:'SterlingHQ account overview'})).toBeVisible();
    await account.getByRole('button',{name:item,exact:true}).click();
    await expect(page).toHaveURL(new RegExp('/hub[?]info='+query));
    await expect(page.getByRole('heading',{name:title})).toBeVisible();
    await expect(page.getByRole('navigation',{name:'Mobile workspace navigation'})).toBeVisible();
    await expect(page.getByRole('link',{name:/Return to sign in/i})).toHaveCount(0);
    await page.getByRole('navigation',{name:'Breadcrumb'}).getByRole('button',{name:'Home'}).click();
    await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
    await expect(page.getByRole('main',{name:'Arc workspace'})).toBeVisible();
  }
});

test('Releases notes link stays within Sterling and restores the notes page',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:true,can_connect:true,access_allowed:true,
  }}));
  await page.goto('/github');
  await expect(page.getByRole('heading',{name:'Releases',exact:true})).toBeVisible();
  await page.evaluate(()=>(window as unknown as {sterlingNavigationMarker?:string}).sterlingNavigationMarker='retained');
  await page.getByRole('button',{name:'Release notes',exact:true}).click();
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  expect(await page.evaluate(()=>(window as unknown as {sterlingNavigationMarker?:string}).sterlingNavigationMarker)).toBe('retained');
  await expect(page.getByRole('navigation',{name:'Breadcrumb'}).getByText('Release notes',{exact:true})).toBeVisible();
});

test('Releases-only member never receives unauthorized trading footer destinations',async({page})=>{
  await mockGuidelinesApp(page,'stellar',false,false,true,{},{kite:false,radio:true,tv:true});
  // The general fixture grants no configuration sections to ordinary users.
  // Verify a Releases-only grant explicitly: no integrations, no KITE access.
  await page.route('**/api/v1/settings/capabilities',route=>route.fulfill({json:{
    user_id:'guidelines',revision:1,administrator:false,active:true,
    sections:{
      brokers:{visible:false,grants:[]},
      telegram:{visible:false,grants:[]},
      integrations:{visible:false,grants:[]},
      releases:{visible:true,grants:[]},
    },
  }}));
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:true,can_connect:true,access_allowed:true,
  }}));
  await page.goto('/github');
  await expect(page.getByRole('heading',{name:'Releases',exact:true})).toBeVisible();
  const nav=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(nav.getByRole('button',{name:'Go to Echo'})).toBeVisible();
  await expect(nav.getByRole('button',{name:'Open Arc Home'})).toHaveCount(0);
  await expect(nav.getByRole('button',{name:'Open Signals'})).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Release notes',exact:true})).toHaveCount(0);
});

test('configured PCR is Home: breadcrumbs and mobile Home both return to PCR',async({page})=>{
  // Account preference restoration is authoritative. Seed PCR in the mocked
  // preference API as well as local storage to exercise real hydration.
  await mockGuidelinesApp(page,'stellar',true,false,true,{
    'kite-settings':JSON.stringify({state:{defaultSection:'pcr'},version:15}),
  });
  await page.goto('/kite');
  const trail=page.getByRole('navigation',{name:'Breadcrumb'});
  await expect(trail.getByText('PCR',{exact:true})).toBeVisible();
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'todo'})));
  await expect(page).toHaveURL(/[?&]page=todo(?:&|$)/);
  await expect(trail.getByText('To-do',{exact:true})).toBeVisible();
  await trail.getByRole('button',{name:'Home'}).click();
  await expect(page).toHaveURL(/[?&]page=pcr(?:&|$)/);
  await expect(trail.getByText('PCR',{exact:true})).toBeVisible();
  const footer=page.getByRole('navigation',{name:'Mobile workspace navigation'});
  await expect(footer.getByRole('button',{name:'Open Arc Home'})).toHaveAttribute('aria-current','page');
  await expect(page.getByRole('button',{name:/Back to Home/i})).toHaveCount(0);
});

test('breadcrumb ancestors navigate independently and browser Back revisits Releases sections',async({page})=>{
  await mockGuidelinesApp(page,'stellar',true,false,true);
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
    connected:false,configured:true,can_connect:true,access_allowed:true,
  }}));
  await page.goto('/github');
  await page.getByRole('button',{name:'Tracker',exact:true}).click();
  await expect(page).toHaveURL(/[?&]view=tracker(?:&|$)/);
  const trail=page.getByRole('navigation',{name:'Breadcrumb'});
  await expect(trail.getByRole('button',{name:'Home'})).toBeVisible();
  await expect(trail.getByRole('button',{name:'Releases'})).toBeVisible();
  await expect(trail.getByText('Tracker',{exact:true})).toBeVisible();
  await trail.getByRole('button',{name:'Releases'}).click();
  await expect(page).toHaveURL(/\/github$/);
  await page.goBack();
  await expect(page).toHaveURL(/[?&]view=tracker(?:&|$)/);
  await trail.getByRole('button',{name:'Home'}).click();
  await expect(page).toHaveURL(/\/kite(?:[?#]|$)/);
  await expect(page.getByRole('button',{name:'Back from Releases'})).toHaveCount(0);
});
