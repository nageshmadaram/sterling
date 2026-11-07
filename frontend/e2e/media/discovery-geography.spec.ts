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

for(const width of [390,1440])for(const preset of ['light','dark','stellar','stellar-dark'] as const){
 const scheme=['light','stellar'].includes(preset)?'light':'dark';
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
  await expect(explore.locator('.sd-places [data-iso]')).toHaveCount(3);
  await explore.locator('.sd-places [data-iso=in]').click();
  await expect(explore.locator('.sd-card')).toHaveCount(4);
  await expect(explore.locator('.sd-language-chips button').first()).toHaveAttribute('data-lang','telugu');
  await expect(explore.locator('.sd-category')).toHaveCount(2);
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
  await page.screenshot({path:`test-results/media/discovery-${preset}-${width}.png`,fullPage:true});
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
