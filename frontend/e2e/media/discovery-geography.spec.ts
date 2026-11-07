import {test,expect,type Page} from '@playwright/test';
import {STELLAR_LIGHT_TOKENS,STELLAR_DARK_TOKENS} from '../../src/styles/stellarTheme';
import {auditVisibleThemeContrast} from '../fixtures/themeContrastAudit';
async function openPlayer(page:Page,kind:'radio'|'tv',radioConfig:Record<string,unknown>={},keepStartupExpanded=false){
  // Exercise the real opaque-origin player without authentication or broker fixtures.
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    return url.hostname==='127.0.0.1'||url.hostname==='localhost'?route.continue():route.abort();
  });
  await page.route('**/__media_test_host__',route=>route.fulfill({contentType:'text/html',body:`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}iframe{border:0;width:100vw;height:100dvh}</style><iframe id="player" src="/${kind}/index.html" sandbox="allow-scripts allow-forms" allow="autoplay; fullscreen" allowfullscreen></iframe><script>
    const frame=document.getElementById('player');
    addEventListener('message',event=>{if(event.source!==frame.contentWindow||event.origin!=='null')return;if(event.data?.type==='sterling.${kind}.ready'){frame.contentWindow.postMessage({type:'sterling.${kind}.hydrate',hostHeader:false,values:${JSON.stringify(kind==='radio'?{omnicast_v11_config:JSON.stringify({bootBehavior:'quiet',activeCategory:'all',catalogSources:[],...radioConfig})}:{streamos_theme_v14:'library'})}},'*');frame.contentWindow.postMessage({type:'sterling.${kind}.ack'},'*');}});
  </script>`}));
  await page.goto('/__media_test_host__');
  const frame=page.frameLocator('#player');
  await expect(frame.locator(kind==='radio'?'html[data-radio-ready="true"]':'#tv-mobile-shell')).toBeAttached();
  const mobile=await frame.locator('body').evaluate((_,mediaKind)=>
    matchMedia(mediaKind==='radio'?'(max-width: 1023px)':'(max-width:767px), (max-width:1024px) and (max-height:600px)').matches,kind);
  if(mobile) {
    // Existing discovery tests start after explicitly closing the new default player.
    if(kind==='tv') {
      await expect(frame.locator('#tv-now-playing')).toBeVisible();
      if(!keepStartupExpanded)await frame.locator('#tv-now-playing [data-tm-action="collapse"]').click();
    } else {
      const sheet=frame.locator('#mobile-player-sheet.drawer-visible');
      const tuner=frame.locator('#sw-player-window:not(.hidden)');
      await expect.poll(async()=>await sheet.isVisible()||await tuner.isVisible()).toBe(true);
      if(!keepStartupExpanded){
        if(await tuner.isVisible())await tuner.getByRole('button',{name:'Close shortwave player'}).click();
        else await sheet.getByRole('button',{name:'Close Now Playing'}).click();
      }
    }
  }
  return frame;
}

async function chooseCountry(explore:any,name:string,iso:string){await explore.getByRole('combobox',{name:/Search countries/}).fill(name);await explore.locator('[data-search-options] [data-iso='+iso+']').click();}
for(const width of [390,1440])for(const preset of ['light','dark','grey','stellar','stellar-dark'] as const){
 const scheme=preset==='grey'?'grey':['light','stellar'].includes(preset)?'light':'dark';
 test(`Radio Explore Earth: ${preset} ${width}`,async({page})=>{
  await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio');
  await page.locator('#player').evaluate((element,scheme)=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.radio.command',action:'appearance',value:scheme},'*'),scheme);
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',scheme);
  if(preset.startsWith('stellar')){
   const tokens=preset==='stellar'?STELLAR_LIGHT_TOKENS:STELLAR_DARK_TOKENS;
   await page.locator('#player').evaluate((element,{preset,tokens})=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.media.material',preset,tokens:{'sm-bg':tokens['bg-base'],'sm-surface':tokens['bg-card'],'sm-text':tokens['text-primary'],'sm-border':tokens['border-default'],'text-muted':tokens['text-muted']}},'*'),{preset,tokens});
  }
  const chip=frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover');await expect(chip).toHaveText('Explore');await chip.click();
  const explore=frame.locator('#radio-explore');await expect(explore).toBeVisible();
  await explore.evaluate(()=>{
   const w=window as any;
   w.__geoRows=[
    {id:'audit-hy',title:'Hyderabad Telugu',country:'India',region:'Telangana',city:'Hyderabad',languages:['english','telugu'],tags:['news'],pop:1},
    {id:'audit-wa',title:'Warangal Telugu',country:'India',region:'Telangana',city:'Warangal',languages:['telugu'],tags:['film'],pop:2},
    {id:'audit-ap',title:'Vijayawada Telugu',country:'India',region:'Andhra Pradesh',city:'Vijayawada',languages:['telugu'],tags:['film'],pop:3},
    {id:'audit-in',title:'India English',country:'India',region:'',city:'',languages:['english'],tags:['news'],pop:999},
    {id:'audit-jp',title:'Tokyo Jazz',country:'Japan',region:'',city:'',languages:['japanese'],tags:['jazz'],pop:30},
    {id:'audit-cn',title:'China News',country:'China',region:'',city:'',languages:['chinese'],tags:['news'],pop:20},
    {id:'audit-fr',title:'Paris Jazz',country:'France',region:'',city:'',languages:['french'],tags:['jazz'],pop:100},
   ].map(s=>({...s,category:'directory',streamUrl:'https://fixture.invalid/'+s.id,artwork:''}));
   // Replace only the in-memory catalogue in this isolated test player.
   w.eval('radioCatalog.pause();radioCatalog={...radioCatalog,load:async()=>{},resume:async()=>{},reload:async()=>{},pause:()=>{}};clearTimeout(radioRefreshTimer);radioDirectorySnapshot={...radioCatalog.snapshot(),stations:window.__geoRows};radioCatalog.snapshot=()=>radioDirectorySnapshot;MASTER_POOL.splice(0,MASTER_POOL.length,...window.__geoRows)');w.radioDiscovery.catalogueChanged();
  });

  await expect(explore.locator('.sd-head p')).toContainText('7 stations');
  await expect(explore.locator('[data-earth-canvas]')).toBeVisible();await expect(explore.locator('[data-result-panel]')).toBeHidden();
  await expect(explore.locator('.sd-places,.sd-breadcrumb,.sd-lenses,.sd-category,.sd-language-chips')).toHaveCount(0);
  await page.screenshot({path:`test-results/media/earth-${preset}-${width}.png`,animations:'disabled'});
  await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-card')).toHaveCount(4);await expect(explore.locator('.sd-filter-panel')).toBeHidden();
  await explore.getByRole('button',{name:'Filters',exact:true}).click();expect(await explore.getByRole('combobox',{name:'Language'}).locator('option').nth(1).getAttribute('value')).toBe('telugu');
  await explore.getByRole('combobox',{name:'State / region'}).selectOption('telangana');await expect(explore.locator('.sd-card')).toHaveCount(2);
  await explore.getByRole('combobox',{name:'City',exact:true}).selectOption('hyderabad');await expect(explore.locator('.sd-card')).toHaveCount(1);
  await explore.getByRole('button',{name:'Clear filters'}).click();await explore.getByRole('button',{name:'Filters',exact:true}).click();
  await explore.getByRole('combobox',{name:'Explore view'}).selectOption('voices');await expect(explore.locator('.sd-voice').first()).toHaveAttribute('data-lang','telugu');
  await explore.locator('.sd-voice[data-lang=telugu]').click();await expect(explore.locator('.sd-card')).toHaveCount(3);
  const voices=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(voices.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
  await explore.getByRole('combobox',{name:'Explore view'}).selectOption('orbit');await expect(explore.locator('.sd-orbit-caption strong')).not.toHaveText('Paris Jazz');
  await explore.getByRole('button',{name:'Close place'}).click();await expect(explore.locator('[data-result-panel]')).toBeHidden();
  await chooseCountry(explore,'Japan','jp');await expect(explore.locator('.sd-card strong')).toHaveText(['Tokyo Jazz']);
  const report=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(report.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
  const bounds=await explore.evaluate(el=>{const a=el.getBoundingClientRect(),b=el.querySelector('[data-result-panel]')!.getBoundingClientRect();return {right:a.right,panelInside:b.right<=a.right+1&&b.bottom<=a.bottom+1,bottomSheet:b.width/a.width>.95};});
  expect(bounds.right).toBeLessThanOrEqual(width+1);expect(bounds.panelInside).toBe(true);expect(bounds.bottomSheet).toBe(width<700);
  await page.screenshot({path:`test-results/media/earth-selected-${preset}-${width}.png`,animations:'disabled'});
  await frame.locator(width<1024?'#sp-mchip-te':'#sp-chip-te').click();await expect(explore).toBeHidden();
 });
}
for(const width of [390,1440])for(const scheme of ['light','dark'] as const)test(`TV Explore: ${scheme} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'tv');
 await page.locator('#player').evaluate((element,scheme)=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.tv.command',action:'appearance',value:scheme},'*'),scheme);
 const button=frame.locator(width<1024?'.tm-tabs [data-discovery-open]':'.sd-discovery-nav [data-discovery-open]');await expect(button).toHaveText('Explore');await button.click();const explore=frame.locator('#tv-explore');await expect(explore).toBeVisible();
 await expect(explore.locator('[data-result-panel]')).toBeHidden();await chooseCountry(explore,'India','in');
 await explore.getByRole('combobox',{name:'Explore view'}).selectOption('voices');await expect(explore.locator('.sd-voice').first()).toHaveAttribute('data-lang','telugu');
 const contrast=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(contrast.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
 await page.screenshot({path:`test-results/media/tv-explore-${scheme}-${width}.png`,animations:'disabled'});
 await frame.locator(width<1024?'.tm-tabs [data-tm-action=telugu]':'.sd-discovery-nav [data-discovery-route=telugu]').click();await expect(explore).toBeHidden();
});
for(const width of [390,1440])test(`Explore responsive search with 50,000 stations: ${width}`,async({page})=>{
 test.setTimeout(90_000);await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio');await frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover').click();const explore=frame.locator('#radio-explore');
 await explore.evaluate(()=>{
  const w=window as any;
  w.__largeRows=Array.from({length:50_000},(_,i)=>({id:'scale-'+i,title:'Station '+i,country:['India','Japan','China','France','United States'][i%5],region:i%5===0?'Telangana':'',city:i%5===0?'Hyderabad':'',languages:i%3===0?['telugu','english']:['english'],tags:i%2?['news']:['jazz'],pop:50_000-i,category:'directory',streamUrl:'https://fixture.invalid/'+i,artwork:''}));
  w.eval('radioCatalog.pause();radioCatalog={...radioCatalog,load:async()=>{},resume:async()=>{},reload:async()=>{},pause:()=>{}};clearTimeout(radioRefreshTimer);radioDirectorySnapshot={...radioCatalog.snapshot(),stations:window.__largeRows};radioCatalog.snapshot=()=>radioDirectorySnapshot;MASTER_POOL.splice(0,MASTER_POOL.length,...window.__largeRows)');
  w.radioDiscovery.catalogueChanged();
 });

 await expect(explore.locator('[data-discovery-stats]')).toContainText('50,000 stations');
 const cdp=await page.context().newCDPSession(page);if(width<1024)await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
 await explore.evaluate(el=>{const w=window as any;w.__stableSearch=el.querySelector('input');w.__stableGlobe=el.querySelector('canvas');w.__costs=[];let start=0;el.addEventListener('input',()=>{start=performance.now();w.__lastInput=start;},true);el.addEventListener('input',()=>w.__costs.push(performance.now()-start));});
 const search=explore.getByRole('combobox',{name:/Search countries/});await search.pressSequentially('Hyderabad Telugu');await expect(explore.locator('[data-search-options] [role=option]')).toHaveCount(5);await expect(search).toBeFocused();
 const timing=await explore.evaluate(el=>{const w=window as any;return {sameInput:el.querySelector('input')===w.__stableSearch,sameGlobe:el.querySelector('canvas')===w.__stableGlobe,maxInputMs:Math.max(...w.__costs),latencyMs:performance.now()-w.__lastInput};});
 await test.info().attach('Search timing',{body:JSON.stringify(timing),contentType:'application/json'});expect(timing.sameInput&&timing.sameGlobe).toBe(true);expect(timing.maxInputMs).toBeLessThan(50);expect(timing.latencyMs).toBeLessThan(1200);
 await chooseCountry(explore,'Japan','jp');await expect(explore.locator('.sd-card')).toHaveCount(24);await expect(search).toHaveValue('');await cdp.detach();
});
for(const width of [390,1440])test(`Country search loads stations before the bulk directory: ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio',{catalogSourcesVersion:5});
 await frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover').click();
 let releaseSlow=()=>{},primary=0,secondary=0;
 await page.route('https://slow.fixture/playlist',async route=>{await new Promise<void>(resolve=>{releaseSlow=resolve;});await route.fulfill({contentType:'audio/x-mpegurl',headers:{'access-control-allow-origin':'*'},body:'#EXTM3U'});});
 await page.route('**/json/stations?**',route=>route.fulfill({contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:'[]'}));
 await page.route('**/json/stations/bycountrycodeexact/JP?**',route=>{
  if(new URL(route.request().url()).hostname==='de1.api.radio-browser.info'){primary++;return route.fulfill({status:503,headers:{'access-control-allow-origin':'*'},body:'Unavailable'});}
  secondary++;return route.fulfill({contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:JSON.stringify([{stationuuid:'priority-jp',name:'Priority Tokyo News',url_resolved:'https://fixture.invalid/tokyo',country:'Japan',countrycode:'JP',state:'Tokyo',city:'Tokyo',language:'Japanese',tags:'news'}])});
 });
 const before=await frame.locator('body').evaluate(()=>{const w=window as any;w.__prioritySources=[{id:'slow',name:'Slow source',url:'https://slow.fixture/playlist',kind:'m3u',enabled:true},{id:'radio-browser',name:'World directory',url:'https://de1.api.radio-browser.info/json/stations',kind:'directory',enabled:true}];w.eval('appConfig.catalogSources=window.__prioritySources;void radioCatalog.reload(appConfig.catalogSources)');return w.eval('activeStream?.id');});
 const explore=frame.locator('#radio-explore');await explore.getByRole('combobox',{name:/Search countries/}).fill('Japan');
 await expect(explore.locator('[data-iso=jp]')).toBeVisible();await explore.locator('[data-iso=jp]').click();await expect(explore.locator('.sd-card strong')).toHaveText(['Priority Tokyo News']);
 expect(primary).toBe(1);expect(secondary).toBe(1);
 const state=await frame.locator('body').evaluate(()=>{const w=window as any;return w.eval('({loading:radioCatalog.snapshot().loading,slow:radioCatalog.snapshot().sources.find(s=>s.id==="slow").status,worldDone:radioCatalog.snapshot().sources.find(s=>s.id==="radio-browser").done,playing:activeStream?.id})');});
 expect(state).toEqual({loading:true,slow:'loading',worldDone:false,playing:before});
 await explore.getByRole('button',{name:'Filters',exact:true}).click();await expect(explore.getByRole('combobox',{name:'State / region'})).toHaveValue('');
 await expect(explore.locator('.sd-card strong')).toHaveText(['Priority Tokyo News']);expect(primary).toBe(1);expect(secondary).toBe(1);
 releaseSlow();
});

test('Country loading offers retry without changing sources or playback',async({page})=>{
 const frame=await openPlayer(page,'radio',{catalogSourcesVersion:5});await frame.locator('#sp-mchip-discover').click();
 let offline=true;await page.route('**/json/stations/bycountrycodeexact/JP?**',route=>route.fulfill({status:offline?503:200,contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:offline?'Unavailable':JSON.stringify([{stationuuid:'retry-jp',name:'Retry Tokyo',url_resolved:'https://fixture.invalid/retry',country:'Japan',countrycode:'JP',language:'Japanese'}])}));
 let releaseBulk=()=>{};await page.route('**/json/stations?**',async route=>{await new Promise<void>(resolve=>{releaseBulk=resolve;});await route.fulfill({contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:'[]'});});
 await frame.locator('body').evaluate(()=>{const w=window as any;w.eval('appConfig.catalogSources=[{id:"radio-browser",name:"World directory",url:"https://de1.api.radio-browser.info/json/stations",kind:"directory",enabled:true}];void radioCatalog.reload(appConfig.catalogSources)');});
 const explore=frame.locator('#radio-explore');await explore.getByRole('combobox',{name:/Search countries/}).fill('Japan');await explore.locator('[data-iso=jp]').click();await expect(explore.getByRole('button',{name:'Retry country'})).toBeVisible();
 offline=false;await explore.getByRole('button',{name:'Retry country'}).click();await expect(explore.locator('.sd-card strong')).toHaveText(['Retry Tokyo']);await expect(explore.getByRole('button',{name:'Retry country'})).toHaveCount(0);releaseBulk();
});

for(const fallback of [false,true])test(`Globe gestures, keyboard and graphics fallback: ${fallback}`,async({page})=>{
 await page.setViewportSize({width:1440,height:900});
 if(fallback)await page.addInitScript(()=>{const get=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(this:HTMLCanvasElement,type:any,...args:any[]){return type==='webgl'?null:(get as any).call(this,type,...args);} as any;});
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-chip-discover').click();const explore=frame.locator('#radio-explore'),globe=explore.locator('[data-earth-canvas]');
 await expect(globe).toHaveAttribute('data-renderer',fallback?'software':'webgl');await expect(globe).toHaveAttribute('data-longitude','65.00');
 const box=(await globe.boundingBox())!;await page.mouse.move(box.x+box.width*.5,box.y+box.height*.5);await page.mouse.down();await page.mouse.move(box.x+box.width*.5+100,box.y+box.height*.5+10,{steps:5});await page.mouse.up();
 await expect(globe).not.toHaveAttribute('data-longitude','65.00');await expect(explore.locator('[data-result-panel]')).toBeHidden();
 await globe.press('Home');await expect(globe).toHaveAttribute('data-zoom','1.00');await globe.press('+');await expect(globe).toHaveAttribute('data-zoom','1.20');await globe.press('ArrowRight');await expect(globe).not.toHaveAttribute('data-longitude','65.00');
 await globe.press('Home');await expect(globe).toHaveAttribute('data-longitude','65.00');await expect(globe).toHaveAttribute('data-latitude','18.00');await expect(globe).toHaveAttribute('data-zoom','1.00');const point=await globe.evaluate(el=>{const r=el.getBoundingClientRect(),p=(window as any).SterlingEarth.project(22,79,{lon:65,lat:18});const radius=Math.min(r.width,r.height)*.405;return {x:r.x+r.width/2+p.x*radius,y:r.y+r.height/2+12-p.y*radius};});await page.mouse.click(point.x,point.y);await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');
 await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-earth-marker')).toBeVisible();await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');await expect(explore.locator('.sd-detail-head h3')).toBeFocused();
 if(!fallback){await globe.evaluate(el=>{const ext=(el as HTMLCanvasElement).getContext('webgl')?.getExtension('WEBGL_lose_context');ext?.loseContext();});await expect(explore.locator('[data-earth-canvas]')).toHaveAttribute('data-renderer','software');await chooseCountry(explore,'Japan','jp');await expect(explore.locator('.sd-detail-head h3')).toHaveText('Japan');}
});
test('Phone pinch zoom does not select a country',async({page})=>{
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore'),globe=explore.locator('[data-earth-canvas]');
 const r=(await globe.boundingBox())!,cx=r.x+r.width/2,cy=r.y+r.height/2;const cdp=await page.context().newCDPSession(page);const points=(d:number)=>[{id:1,x:cx-d,y:cy},{id:2,x:cx+d,y:cy}];await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:points(30)});await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:points(80)});await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await cdp.detach();
 await expect(globe).not.toHaveAttribute('data-zoom','1.00');await expect(explore.locator('[data-result-panel]')).toBeHidden();
});

test('Explore search remains usable without canvas graphics and respects reduced motion',async({page})=>{
 await page.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=(()=>null) as any;});await page.emulateMedia({reducedMotion:'reduce'});
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore');await expect(explore.locator('[data-earth-canvas]')).toHaveAttribute('data-renderer','unavailable');await expect(explore.locator('.sd-earth-unavailable')).toBeVisible();
 await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');await expect(explore.locator('[data-earth-canvas]')).toHaveAttribute('data-longitude','79.00');
});
