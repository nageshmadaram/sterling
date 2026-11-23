import {stripTypeScriptTypes} from 'node:module';
import {readFileSync as readBridgeSource} from 'node:fs';
const tileBridgeJS=stripTypeScriptTypes(readBridgeSource('src/components/media/mediaMapTiles.ts','utf8'));
import {test,expect,type Page} from '@playwright/test';
import {STELLAR_LIGHT_TOKENS,STELLAR_DARK_TOKENS} from '../../src/styles/stellarTheme';
import {auditVisibleThemeContrast} from '../fixtures/themeContrastAudit';
async function openPlayer(page:Page,kind:'radio'|'tv',radioConfig:Record<string,unknown>={},keepStartupExpanded=false){
  // Exercise the real opaque-origin player without authentication or broker fixtures.
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    return url.hostname==='127.0.0.1'||url.hostname==='localhost'?route.continue():route.abort();
  });
  await page.route('**/__tile_bridge__.js',route=>route.fulfill({contentType:'text/javascript',body:tileBridgeJS}));
  await page.route('**/__media_test_host__',route=>route.fulfill({contentType:'text/html',body:`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}iframe{border:0;width:100vw;height:100dvh}</style><iframe id="player" src="/${kind}/index.html" sandbox="allow-scripts allow-forms" allow="autoplay; fullscreen" allowfullscreen></iframe><script>
    const frame=document.getElementById('player');
    addEventListener('message',event=>{if(event.source!==frame.contentWindow||event.origin!=='null')return;if(event.data?.type==='sterling.${kind}.ready'){frame.contentWindow.postMessage({type:'sterling.${kind}.hydrate',hostHeader:true,values:${JSON.stringify(kind==='radio'?{omnicast_v11_config:JSON.stringify({bootBehavior:'quiet',activeCategory:'all',catalogSources:[],...radioConfig})}:{streamos_theme_v14:'library'})}},'*');frame.contentWindow.postMessage({type:'sterling.${kind}.ack'},'*');}});
  </script><script type="module">import {attachMapTileBridge} from '/__tile_bridge__.js';attachMapTileBridge(()=>document.getElementById('player'));</script>`}));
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

async function chooseCountry(explore:any,name:string,iso:string){if(!await explore.getByRole('combobox',{name:/Search countries/}).isVisible())await explore.getByRole('button',{name:'Search map',exact:true}).click();await explore.getByRole('combobox',{name:/Search countries/}).fill(name);await explore.locator('[data-search-options] [data-iso='+iso+']').click();}
for(const width of [390,1440])for(const preset of ['light','dark','grey','stellar','stellar-dark'] as const)test(`Radio map workbench ${preset} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio'),scheme=preset==='grey'?'grey':['light','stellar'].includes(preset)?'light':'dark';
 await page.locator('#player').evaluate((el,scheme)=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.radio.command',action:'appearance',value:scheme},'*'),scheme);await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',scheme);
 if(preset.startsWith('stellar')){const tokens=preset==='stellar'?STELLAR_LIGHT_TOKENS:STELLAR_DARK_TOKENS;await page.locator('#player').evaluate((el,{preset,tokens})=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.media.material',preset,tokens:{'sm-bg':tokens['bg-base'],'sm-surface':tokens['bg-card'],'sm-text':tokens['text-primary'],'sm-border':tokens['border-default'],'text-muted':tokens['text-muted']}},'*'),{preset,tokens});}
 await frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover').click();const explore=frame.locator('#radio-explore');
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


 await expect(explore.locator('[data-explore-start]')).toHaveCount(0);await expect(explore.locator('[data-discovery-stats]')).toContainText('7 stations');await expect(explore.locator('[data-result-panel]')).toBeHidden();await expect(explore.locator('input')).toBeHidden();await expect(explore.locator('[data-explore-view]')).toHaveCount(0);
 await expect.poll(async()=>Number(await explore.locator('.sd-geography-overlay').getAttribute('data-labels'))).toBeGreaterThan(3);
 await page.screenshot({path:`test-results/media/workbench-${preset}-${width}.png`});
 await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-state-group summary')).toHaveCount(3);await expect(explore.locator('.sd-card')).toHaveCount(0);await explore.locator('[data-state-group=telangana] summary').click();await expect(explore.locator('.sd-card')).toHaveCount(2);
 await expect(explore.locator('.sd-geography-overlay')).toHaveAttribute('data-selected-country','in');
 await explore.getByRole('button',{name:'Filters',exact:true}).click();expect(await explore.getByRole('combobox',{name:'Language'}).locator('option').nth(1).getAttribute('value')).toBe('telugu');await explore.getByRole('combobox',{name:'State / region'}).selectOption('telangana');await explore.getByRole('combobox',{name:'City',exact:true}).selectOption('hyderabad');await expect(explore.locator('.sd-card')).toHaveCount(1);await explore.getByRole('button',{name:/Filters/}).first().click();
 const panel=explore.locator('[data-result-panel]'),before=(await panel.boundingBox())!;await explore.getByRole('button',{name:'Expand results',exact:true}).click();const after=(await panel.boundingBox())!;expect(width<700?after.height>before.height:after.width>before.width).toBe(true);await explore.getByRole('button',{name:'Restore map',exact:true}).click();
 const grip=explore.getByRole('separator',{name:'Resize results'});await grip.press('End');await expect(grip).toHaveAttribute('aria-valuenow','94');await grip.press('Home');await expect(grip).toHaveAttribute('aria-valuenow','30');
 const report=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(report.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
 const clearance=await explore.evaluate(el=>{const scene=el.querySelector('.sd-earth-scene')!.getBoundingClientRect();const barriers=[...document.querySelectorAll('.solid-sp-miniplayer,.solid-sp-mob-nav')].map(e=>e.getBoundingClientRect()).filter(r=>r.width&&r.height);return {bottom:scene.bottom,limit:Math.min(innerHeight,...barriers.map(r=>r.top))};});expect(clearance.bottom).toBeLessThanOrEqual(clearance.limit-6);
 await page.screenshot({path:`test-results/media/workbench-selected-${preset}-${width}.png`});
 await frame.locator(width<1024?'#sp-mchip-te':'#sp-chip-te').click();await expect(explore).toBeHidden();
});
for(const viewport of [{width:390,height:844},{width:900,height:900},{width:1440,height:900},{width:844,height:390}])for(const scheme of ['light','dark'] as const)test(`Embedded TV Explore access and player clearance ${scheme} ${viewport.width}`,async({page})=>{
 await page.setViewportSize(viewport);const frame=await openPlayer(page,'tv');await page.locator('#player').evaluate((el,scheme)=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.tv.command',action:'appearance',value:scheme},'*'),scheme);await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',scheme);
 await expect(frame.locator('.sd-discovery-nav [data-discovery-open]')).toBeVisible();await frame.locator('.sd-discovery-nav [data-discovery-open]').click();const explore=frame.locator('#tv-explore');await expect(explore).toBeVisible();await expect(explore.locator('[data-explore-start]')).toHaveCount(0);await expect(explore.locator('[data-discovery-stats]')).toContainText('channels');await expect(explore.locator('input')).toBeHidden();await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');
 const clearance=await explore.evaluate(el=>{const r=el.getBoundingClientRect();const mini=document.querySelector('#tv-mobile-mini')!.getBoundingClientRect();return {bottom:r.bottom,limit:mini.width&&mini.height?mini.top:innerHeight};});expect(clearance.bottom).toBeLessThanOrEqual(clearance.limit-5);
 await page.screenshot({path:`test-results/media/tv-workbench-${scheme}-${viewport.width}.png`});
 await frame.locator('.sd-discovery-nav [data-discovery-route=telugu]').click();await expect(explore).toBeHidden();
 // The outer application header command must reach the same view with the private toolbar hidden.
 await page.locator('#player').evaluate(el=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.tv.command',action:'explore'},'*'));await expect(explore).toBeVisible();
});
for(const width of [390,1440])test(`50k map search stays bounded ${width}`,async({page})=>{
 test.setTimeout(90000);await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio');await frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover').click();const explore=frame.locator('#radio-explore');
 await explore.evaluate(()=>{
  const w=window as any;
  w.__largeRows=Array.from({length:50_000},(_,i)=>({id:'scale-'+i,title:'Station '+i,country:['India','Japan','China','France','United States'][i%5],region:i%5===0?'Telangana':'',city:i%5===0?'Hyderabad':'',languages:i%3===0?['telugu','english']:['english'],tags:i%2?['news']:['jazz'],pop:50_000-i,category:'directory',streamUrl:'https://fixture.invalid/'+i,artwork:''}));
  w.eval('radioCatalog.pause();radioCatalog={...radioCatalog,load:async()=>{},resume:async()=>{},reload:async()=>{},pause:()=>{}};clearTimeout(radioRefreshTimer);radioDirectorySnapshot={...radioCatalog.snapshot(),stations:window.__largeRows};radioCatalog.snapshot=()=>radioDirectorySnapshot;MASTER_POOL.splice(0,MASTER_POOL.length,...window.__largeRows)');
  w.radioDiscovery.catalogueChanged();
 });


 await expect(explore.locator('[data-discovery-stats]')).toContainText('50,000 stations');await explore.getByRole('button',{name:'Search map',exact:true}).click();const cdp=await page.context().newCDPSession(page);if(width<700)await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
 await explore.evaluate(el=>{const w=window as any;w.__input=el.querySelector('input');w.__costs=[];let start=0;el.addEventListener('input',()=>{start=performance.now();w.__lastInput=start;},true);el.addEventListener('input',()=>w.__costs.push(performance.now()-start));});const search=explore.getByRole('combobox',{name:/Search countries/});await search.pressSequentially('Hyderabad Telugu');await expect(explore.locator('[role=option]')).toHaveCount(5);await expect(search).toBeFocused();const cost=await explore.evaluate(el=>{const w=window as any;return {same:el.querySelector('input')===w.__input,input:Math.max(...w.__costs),latency:performance.now()-w.__lastInput};});expect(cost.same).toBe(true);expect(cost.input).toBeLessThan(50);expect(cost.latency).toBeLessThan(1500);
 await chooseCountry(explore,'India','in');await explore.locator('summary').click();await expect(explore.locator('.sd-card')).toHaveCount(24);await explore.getByRole('button',{name:/Show more/}).click();await expect(explore.locator('.sd-card')).toHaveCount(72);await cdp.detach();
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
 const explore=frame.locator('#radio-explore');await explore.getByRole('button',{name:'Search map',exact:true}).click();await explore.getByRole('combobox',{name:/Search countries/}).fill('Japan');
 await expect(explore.locator('[data-iso=jp]')).toBeVisible();await explore.locator('[data-iso=jp]').click();await explore.locator('.sd-state-group summary').click();await expect(explore.locator('.sd-card strong')).toHaveText(['Priority Tokyo News']);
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
 const explore=frame.locator('#radio-explore');await explore.getByRole('button',{name:'Search map',exact:true}).click();await explore.getByRole('combobox',{name:/Search countries/}).fill('Japan');await explore.locator('[data-iso=jp]').click();await expect(explore.getByRole('button',{name:'Retry country'})).toBeVisible();
 offline=false;await explore.getByRole('button',{name:'Retry country'}).click();await explore.locator('.sd-state-group summary').click();await expect(explore.locator('.sd-card strong')).toHaveText(['Retry Tokyo']);await expect(explore.getByRole('button',{name:'Retry country'})).toHaveCount(0);releaseBulk();
});


for(const fallback of [false,true])test(`Borders, picking and graphics recovery ${fallback}`,async({page})=>{
 await page.setViewportSize({width:1440,height:900});if(fallback)await page.addInitScript(()=>{const get=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(this:HTMLCanvasElement,type:any,...args:any[]){return type==='webgl'?null:(get as any).call(this,type,...args);} as any;});
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-chip-discover').click();const explore=frame.locator('#radio-explore'),globe=explore.locator('[data-earth-canvas]');await expect(globe).toHaveAttribute('data-renderer',fallback?'software':'webgl');await expect.poll(async()=>Number(await explore.locator('.sd-geography-overlay').getAttribute('data-labels'))).toBeGreaterThan(3);
 const point=await globe.evaluate(el=>{const r=el.getBoundingClientRect(),p=(window as any).SterlingEarth.project(22,79,{lon:65,lat:18}),radius=Math.min(r.width,r.height)*.405;return {x:r.x+r.width/2+p.x*radius,y:r.y+r.height/2+8-p.y*radius};});await page.mouse.click(point.x,point.y);await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');await expect(explore.locator('.sd-geography-overlay')).toHaveAttribute('data-selected-country','in');
 if(!fallback){await globe.evaluate(el=>(el as HTMLCanvasElement).getContext('webgl')?.getExtension('WEBGL_lose_context')?.loseContext());await expect(explore.locator('[data-earth-canvas]')).toHaveAttribute('data-renderer','software');}
});
test('Layers use real viewport tiles, expose attribution and survive network failure',async({page})=>{
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore');let requests=0;
 await page.route('https://tile.openstreetmap.org/**',route=>{requests++;return route.abort();});await page.route('https://gibs.earthdata.nasa.gov/**',route=>{requests++;return route.abort();});
 for(const style of ['map','satellite','terrain','earth']){await explore.getByRole('button',{name:'Map layers',exact:true}).click();await explore.locator('button[data-map-style='+style+']').click();await expect(explore.locator('[data-earth-canvas]')).toHaveAttribute('data-map-style',style);if(style!=='earth')await expect(explore.locator('.sd-tile-notice')).toBeVisible();await expect(explore.locator('[data-map-credit]')).toBeVisible();expect(await explore.locator('.sd-earth-scene [data-map-credit]').count()).toBe(0);}
 expect(requests).toBeLessThan(65);await chooseCountry(explore,'Japan','jp');await expect(explore.locator('.sd-detail-head h3')).toHaveText('Japan');
});

test('Flat map pans, zooms and resizes without starting playback',async({page})=>{
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore'),surface=explore.locator('[data-earth-canvas]');await explore.getByRole('button',{name:'Map layers',exact:true}).click();await explore.locator('button[data-map-style=map]').click();await expect(surface).toHaveAttribute('data-map-style','map');
 const b=(await surface.boundingBox())!;await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();await page.mouse.move(b.x+b.width/2+70,b.y+b.height/2+10,{steps:5});await page.mouse.up();await expect(surface).not.toHaveAttribute('data-longitude','65.00');await expect(explore.locator('[data-result-panel]')).toBeHidden();await surface.press('+');await expect(surface).not.toHaveAttribute('data-zoom','2.50');
 await chooseCountry(explore,'India','in');const grip=explore.getByRole('separator',{name:'Resize results'}),r=(await grip.boundingBox())!;await page.mouse.move(r.x+r.width/2,r.y+r.height/2);await page.mouse.down();await page.mouse.move(r.x+r.width/2,r.y-60,{steps:5});await page.mouse.up();expect(Number(await grip.getAttribute('aria-valuenow'))).toBeGreaterThan(42);
});
test('Phone pinch zoom and graphics-free search remain functional',async({page})=>{
 const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore'),globe=explore.locator('[data-earth-canvas]');const r=(await globe.boundingBox())!,cx=r.x+r.width/2,cy=r.y+r.height/2,cdp=await page.context().newCDPSession(page),points=(d:number)=>[{id:1,x:cx-d,y:cy},{id:2,x:cx+d,y:cy}];await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:points(30)});await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:points(80)});await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await expect(globe).not.toHaveAttribute('data-zoom','1.00');await expect(explore.locator('[data-result-panel]')).toBeHidden();await cdp.detach();
});
test('Search remains available without graphics acceleration',async({page})=>{
 await page.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=(()=>null) as any;});await page.emulateMedia({reducedMotion:'reduce'});const frame=await openPlayer(page,'radio');await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore');await expect(explore.locator('.sd-earth-unavailable')).toBeVisible();await chooseCountry(explore,'India','in');await expect(explore.locator('.sd-detail-head h3')).toHaveText('India');
});

// The empty-state prompt and persistent toolbar both open search. Returning
// focus to the first matching node fails once the prompt is hidden by results.
test('Map search Escape returns to its visible toolbar after choosing a country',async({page})=>{
 await page.setViewportSize({width:390,height:844});const frame=await openPlayer(page,'radio');
 await frame.locator('#sp-mchip-discover').click();const explore=frame.locator('#radio-explore');
 await chooseCountry(explore,'India','in');await expect(explore.locator('[data-explore-start]')).toBeHidden();
 const trigger=explore.getByRole('button',{name:'Search map',exact:true});await trigger.click();
 const input=explore.getByRole('combobox',{name:/Search countries/});await expect(input).toBeFocused();
 await expect(trigger).toHaveAttribute('aria-expanded','true');await input.press('Escape');
 await expect(trigger).toBeFocused();await expect(trigger).toHaveAttribute('aria-expanded','false');
});


// Exercise the complete host -> opaque iframe -> existing player-controller
// contract, not merely the React button rendering or command allowlist.
test('Echo contextual sidebar reaches home, search, library and liked stations',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await openPlayer(page,'radio');
 await expect(frame.locator('html')).toHaveClass(/radio-hosted/);
 const command=async(action:string,value?:string)=>page.locator('#player').evaluate(
  (el,{action,value})=>(el as HTMLIFrameElement).contentWindow!.postMessage(
   {type:'sterling.radio.command',action,...(value?{value}:{})},'*'
  ),{action,value}
 );
 await command('section','library');
 await expect(frame.locator('.sps-root[data-page="library"]')).toBeVisible();
 await command('section','liked');
 await expect(frame.locator('.sps-drill-title')).toHaveText('Liked Stations');
 await command('section','search');
 await expect(frame.locator('.sps-root[data-page="search"]')).toBeVisible();
 await command('section','home');
 await expect(frame.locator('.sps-root')).toBeHidden();
 await command('explore');
 await expect(frame.locator('#radio-explore')).toBeVisible();
});

test('Space contextual sidebar opens actual channel catalogue, following and programme guide',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await openPlayer(page,'tv');
 await expect(frame.locator('html')).toHaveClass(/tv-hosted/);
 const command=async(action:string,value?:string)=>page.locator('#player').evaluate(
  (el,{action,value})=>(el as HTMLIFrameElement).contentWindow!.postMessage(
   {type:'sterling.tv.command',action,...(value?{value}:{})},'*'
  ),{action,value}
 );
 await command('section','channels');
 await expect(frame.locator('body')).toHaveAttribute('data-media-view','live');
 await command('section','search');
 await expect(frame.locator('.sps-root[data-page="search"]')).toBeVisible();
 await command('section','liked');
 await expect(frame.locator('.sps-drill-title')).toHaveText('Subscribed Channels');
 await command('section','guide');
 await expect(frame.locator('#tv-mobile-sheet.tm-sheet-open')).toBeVisible();
 // Reopening Guide must remain valid when EPG mode was already selected.
 await command('section','guide');
 await expect(frame.locator('#tv-mobile-sheet.tm-sheet-open')).toBeVisible();
 await command('section','channels');
 await expect(frame.locator('#tv-mobile-sheet')).not.toHaveClass(/tm-sheet-open/);
 await expect(frame.locator('body')).toHaveAttribute('data-media-view','live');
 await command('explore');
 await expect(frame.locator('#tv-explore')).toBeVisible();
});
