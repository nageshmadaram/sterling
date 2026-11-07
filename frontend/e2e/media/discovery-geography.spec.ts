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

for(const width of [390,1440])for(const preset of ['light','dark','grey','stellar','stellar-dark'] as const){
 const scheme=preset==='grey'?'grey':['light','stellar'].includes(preset)?'light':'dark';
 test(`Radio Discover geography and contrast: ${preset} ${width}`,async({page})=>{
  await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio');
  await page.locator('#player').evaluate((element,scheme)=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.radio.command',action:'appearance',value:scheme},'*'),scheme);
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',scheme);
  if(preset.startsWith('stellar')){
   const tokens=preset==='stellar'?STELLAR_LIGHT_TOKENS:STELLAR_DARK_TOKENS;
   await page.locator('#player').evaluate((element,{preset,tokens})=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.media.material',preset,tokens:{'sm-bg':tokens['bg-base'],'sm-surface':tokens['bg-card'],'sm-text':tokens['text-primary'],'sm-border':tokens['border-default'],'text-muted':tokens['text-muted']}},'*'),{preset,tokens});
   await expect(frame.locator('html')).toHaveAttribute('data-material',preset);
  }

  await expect(frame.locator('#radio-explore')).toBeHidden();
  const chip=frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover');
  expect(await chip.evaluate(el=>el.previousElementSibling?.id)).toBe(width<1024?'sp-mchip-te':'sp-chip-te');
  await chip.click();await expect(chip).toHaveAttribute('aria-pressed','true');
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
  await explore.locator('.sd-places [data-zoom=AS]').click();
  await expect(explore.locator('.sd-places [data-iso]')).not.toHaveCount(0);
  await explore.locator('.sd-places [data-iso=in]').click();
  await expect(explore.locator('.sd-card')).toHaveCount(4);
  await expect(explore.locator('.sd-filter-panel')).toBeHidden();
  await expect(explore.locator('.sd-language-chips,.sd-sounds,.sd-category')).toHaveCount(0);
  await explore.getByRole('button',{name:'Filters',exact:true}).click();
  expect(await explore.getByRole('combobox',{name:'Language'}).locator('option').nth(1).getAttribute('value')).toBe('telugu');
  await explore.getByRole('button',{name:'Filters',exact:true}).click();
  await explore.locator('[data-region=telangana]').click();await expect(explore.locator('.sd-card')).toHaveCount(2);
  await explore.locator('[data-city=hyderabad]').click();await expect(explore.locator('.sd-card')).toHaveCount(1);
  await explore.locator('[data-place=country]').click();
  await explore.locator('[data-lens=voices]').click();await expect(explore.locator('.sd-voice').first()).toHaveAttribute('data-lang','telugu');
  await explore.locator('.sd-voice[data-lang=telugu]').click();await expect(explore.locator('.sd-card')).toHaveCount(3);
  const voicesContrast=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(voicesContrast.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
  await explore.locator('[data-lens=orbit]').click();await expect(explore.locator('.sd-orbit-caption strong')).not.toHaveText('Paris Jazz');
  await explore.locator('[data-place=world]').click();await explore.locator('[data-lens=atlas]').click();
  const search=explore.getByRole('searchbox');await search.pressSequentially('Japan');
  await expect(search).toBeFocused();await expect(explore.locator('.sd-card strong')).toHaveText(['Tokyo Jazz']);
  await explore.locator('.sd-places [data-iso=jp]').click();await expect(explore.locator('.sd-location-note')).toContainText('no state');
  await explore.scrollIntoViewIfNeeded();
  const report=await frame.locator('html').evaluate(auditVisibleThemeContrast);
  const relevant=report.violations.filter(v=>v.selector.includes('sd-')||v.selector.includes('radio-explore'));
  expect(relevant).toEqual([]);
  const overflow=await explore.evaluate(el=>el.getBoundingClientRect().right>innerWidth+1);expect(overflow).toBe(false);
  await expect(explore).toBeVisible();await explore.locator('.sd-shelf-head').scrollIntoViewIfNeeded();
  await explore.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  await page.screenshot({path:`test-results/media/discovery-${preset}-${width}.png`,animations:'disabled'});
  await frame.locator(width<1024?'#sp-mchip-te':'#sp-chip-te').click();await expect(explore).toBeHidden();
  await frame.locator(width<1024?'#sp-mchip-all':'#sp-chip-all').click();await expect(explore).toBeHidden();
 });
}

for(const width of [390,1440])for(const scheme of ['light','dark'] as const)test(`TV dedicated Discover: ${scheme} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'tv');
 await page.locator('#player').evaluate((element,scheme)=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.tv.command',action:'appearance',value:scheme},'*'),scheme);
 const explore=frame.locator('#tv-explore');await expect(explore).toBeHidden();
 await frame.locator(width<1024?'.tm-tabs [data-discovery-open]':'.sd-discovery-nav [data-discovery-open]').click();await expect(explore).toBeVisible();
 await explore.getByRole('searchbox').fill('India');await expect(explore.locator('.sd-places [data-iso=in]')).toBeVisible();await explore.locator('.sd-places [data-iso=in]').click();
 await explore.locator('[data-lens=voices]').click();await expect(explore.locator('.sd-voice').first()).toHaveAttribute('data-lang','telugu');
 const contrast=await frame.locator('html').evaluate(auditVisibleThemeContrast);expect(contrast.violations.filter(v=>v.selector.includes('sd-'))).toEqual([]);
 await frame.locator(width<1024?'.tm-tabs [data-tm-action=telugu]':'.sd-discovery-nav [data-discovery-route=telugu]').click();await expect(explore).toBeHidden();
});

for(const width of [390,1440])test(`Atlas search stays responsive with 50,000 stations and a downward flow: ${width}`,async({page})=>{
 test.setTimeout(90_000);await page.setViewportSize({width,height:900});const frame=await openPlayer(page,'radio');
 await frame.locator(width<1024?'#sp-mchip-discover':'#sp-chip-discover').click();const explore=frame.locator('#radio-explore');
 await explore.evaluate(()=>{
  const w=window as any;
  w.__largeRows=Array.from({length:50_000},(_,i)=>({id:'scale-'+i,title:'Station '+i,country:['India','Japan','China','France','United States'][i%5],region:i%5===0?'Telangana':'',city:i%5===0?'Hyderabad':'',languages:i%3===0?['telugu','english']:['english'],tags:i%2?['news']:['jazz'],pop:50_000-i,category:'directory',streamUrl:'https://fixture.invalid/'+i,artwork:''}));
  w.eval('radioCatalog.pause();radioCatalog={...radioCatalog,load:async()=>{},resume:async()=>{},reload:async()=>{},pause:()=>{}};clearTimeout(radioRefreshTimer);radioDirectorySnapshot={...radioCatalog.snapshot(),stations:window.__largeRows};radioCatalog.snapshot=()=>radioDirectorySnapshot;MASTER_POOL.splice(0,MASTER_POOL.length,...window.__largeRows)');
  w.radioDiscovery.catalogueChanged();
 });
 await expect(explore.locator('[data-discovery-stats]')).toContainText('50,000 stations');
 const cdp=await page.context().newCDPSession(page);if(width<1024)await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
 await explore.evaluate(el=>{
  const w=window as any;w.__stableSearch=el.querySelector('input');w.__inputCosts=[];w.__lastInput=0;let start=0;
  el.addEventListener('input',()=>{start=performance.now();w.__lastInput=start;},true);
  el.addEventListener('input',()=>w.__inputCosts.push(performance.now()-start));
  const content=el.querySelector('[data-discovery-content]')!;w.__renders=0;new MutationObserver(()=>w.__renders++).observe(content,{childList:true});
 });
 const search=explore.getByRole('searchbox');await search.pressSequentially('Hyderabad Telugu');
 await expect(explore.locator('.sd-card')).toHaveCount(24);
 await expect(explore.locator('.sd-search-status')).toHaveText('Matches for “Hyderabad Telugu”');
 await expect(search).toBeFocused();
 const measures=await explore.evaluate(el=>{const w=window as any;return {sameInput:el.querySelector('input')===w.__stableSearch,maxInputMs:Math.max(...w.__inputCosts),resultLatencyMs:performance.now()-w.__lastInput,renders:w.__renders,cards:el.querySelectorAll('.sd-card').length};});
 await test.info().attach('Full catalogue search timing',{body:JSON.stringify(measures,null,2),contentType:'application/json'});
 expect(measures.sameInput).toBe(true);expect(measures.maxInputMs).toBeLessThan(50);expect(measures.renders).toBeLessThan(6);expect(measures.cards).toBe(24);expect(measures.resultLatencyMs).toBeLessThan(1200);
 await expect(explore.locator('.sd-stage')).toBeHidden();
 await search.fill('Japan');await expect(explore.locator('.sd-geography [data-iso=jp]')).toBeVisible();await explore.locator('.sd-geography [data-iso=jp]').click();
 // Choosing a search match must not insert a map above the choice or move the input.
 await expect(explore.locator('.sd-stage')).toBeHidden();await expect(search).toHaveValue('');
 await explore.locator('[data-place=world]').click();await expect(explore.locator('.sd-stage')).toBeVisible();
 await expect(explore.locator('.sd-zoom')).toHaveCount(0);
 await explore.locator('.sd-geography [data-zoom=AS]').click();await explore.locator('.sd-geography [data-iso=in]').click();
 await explore.locator('[data-region=telangana]').click();await explore.locator('[data-city=hyderabad]').click();
 const order=await explore.evaluate(el=>{
  const stage=el.querySelector('.sd-stage')!.getBoundingClientRect(),geo=el.querySelector('.sd-geography')!.getBoundingClientRect(),results=el.querySelector('.sd-shelf')!.getBoundingClientRect();
  const steps=[...el.querySelectorAll('.sd-breadcrumb>button,.sd-breadcrumb>strong')].map(e=>e.getBoundingClientRect().top);
  return {stageBeforeChoices:stage.bottom<=geo.top+1,choicesBeforeResults:geo.bottom<=results.top+1,steps};
 });
 expect(order.stageBeforeChoices).toBe(true);expect(order.choicesBeforeResults).toBe(true);expect(order.steps).toEqual([...order.steps].sort((a,b)=>a-b));
 await expect(explore).toBeVisible();await explore.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 await page.screenshot({path:`test-results/media/discovery-flow-${width}.png`,animations:'disabled'});await cdp.detach();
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
 const explore=frame.locator('#radio-explore');await explore.getByRole('searchbox').fill('Japan');
 await expect(explore.locator('.sd-card strong')).toHaveText(['Priority Tokyo News']);
 expect(primary).toBe(1);expect(secondary).toBe(1);
 const state=await frame.locator('body').evaluate(()=>{const w=window as any;return w.eval('({loading:radioCatalog.snapshot().loading,slow:radioCatalog.snapshot().sources.find(s=>s.id==="slow").status,worldDone:radioCatalog.snapshot().sources.find(s=>s.id==="radio-browser").done,playing:activeStream?.id})');});
 expect(state).toEqual({loading:true,slow:'loading',worldDone:false,playing:before});
 await explore.locator('.sd-geography [data-iso=jp]').click();await expect(explore.locator('[data-region=tokyo]')).toBeVisible();
 await expect(explore.locator('.sd-card strong')).toHaveText(['Priority Tokyo News']);expect(primary).toBe(1);expect(secondary).toBe(1);
 releaseSlow();
});

test('Country loading offers retry without changing sources or playback',async({page})=>{
 const frame=await openPlayer(page,'radio',{catalogSourcesVersion:5});await frame.locator('#sp-mchip-discover').click();
 let offline=true;await page.route('**/json/stations/bycountrycodeexact/JP?**',route=>route.fulfill({status:offline?503:200,contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:offline?'Unavailable':JSON.stringify([{stationuuid:'retry-jp',name:'Retry Tokyo',url_resolved:'https://fixture.invalid/retry',country:'Japan',countrycode:'JP',language:'Japanese'}])}));
 let releaseBulk=()=>{};await page.route('**/json/stations?**',async route=>{await new Promise<void>(resolve=>{releaseBulk=resolve;});await route.fulfill({contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:'[]'});});
 await frame.locator('body').evaluate(()=>{const w=window as any;w.eval('appConfig.catalogSources=[{id:"radio-browser",name:"World directory",url:"https://de1.api.radio-browser.info/json/stations",kind:"directory",enabled:true}];void radioCatalog.reload(appConfig.catalogSources)');});
 const explore=frame.locator('#radio-explore');await explore.getByRole('searchbox').fill('Japan');await expect(explore.getByRole('button',{name:'Retry country'})).toBeVisible();
 offline=false;await explore.getByRole('button',{name:'Retry country'}).click();await expect(explore.locator('.sd-card strong')).toHaveText(['Retry Tokyo']);await expect(explore.getByRole('button',{name:'Retry country'})).toHaveCount(0);releaseBulk();
});
