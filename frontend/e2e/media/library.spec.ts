import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {test,expect,type Page} from '@playwright/test';
import {STELLAR_LIGHT_TOKENS,STELLAR_DARK_TOKENS} from '../../src/styles/stellarTheme';
import {startPlaybackContinuity} from './fixtures/playbackContinuity';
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
  const mobile=await frame.locator('body').evaluate((_,mediaKind)=>
    matchMedia(mediaKind==='radio'?'(max-width: 1023px)':'(max-width:767px), (max-width:1024px) and (max-height:600px)').matches,kind);
  // The responsive shell is intentionally hidden on wide desktop displays.
  if(kind==='radio')await expect(frame.locator('html[data-radio-ready="true"] #sp-mchip-all')).toBeVisible();
  else if(mobile)await expect(frame.locator('#tv-mobile-shell')).toBeVisible();
  else await expect(frame.locator('#main-scroll')).toBeVisible();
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

for(const kind of ['radio','tv'] as const)test(`${kind} opens its expanded player by default on mobile entry`,async({page})=>{
  await page.setViewportSize({width:393,height:844});
  const frame=await openPlayer(page,kind,{},true);
  if(kind==='radio') {
    await expect(frame.locator('#mobile-player-sheet.drawer-visible')).toBeVisible();
    await frame.getByRole('button',{name:'Close Now Playing'}).click();
    await expect(frame.locator('#mobile-player-sheet')).toHaveClass(/drawer-hidden/);
  } else {
    await expect(frame.locator('#tv-now-playing')).toBeVisible();
    await frame.locator('#tv-now-playing [data-tm-action="collapse"]').click();
    await expect(frame.locator('#tv-now-playing')).toBeHidden();
    // Activation events after a user collapse must not force the player open.
    await frame.locator('body').evaluate(()=>dispatchEvent(new Event('sterling-media-activated')));
    await expect(frame.locator('#tv-now-playing')).toBeHidden();
  }
});

// Regression: WebKit uses a shrinking visual viewport and safe-area insets,
// while Android already has an accepted layout. Source/layout tests cannot
// certify third-party live stream decoding on a physical iPhone.
test('iPhone Space player and feature sheet fit visible portrait and landscape viewports',async({page})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'userAgent',{configurable:true,
      value:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'});
  });
  await page.setViewportSize({width:390,height:844});
  const frame=await openPlayer(page,'tv',{},true);
  await expect(frame.locator('html[data-media-ios]')).toHaveCount(1);
  for(const size of [{width:320,height:568},{width:375,height:667},{width:390,height:844},{width:430,height:932},{width:440,height:956},{width:568,height:320},{width:667,height:375},{width:844,height:390},{width:932,height:430}]){
    await page.setViewportSize(size);
    await expect.poll(()=>frame.locator('html').evaluate((el:HTMLElement)=>
      Math.round(parseFloat(el.style.getPropertyValue('--media-viewport-height'))))).toBeGreaterThan(200);
    const rect=await frame.locator('#video-surface-card').boundingBox();
    const now=await frame.locator('#tv-now-playing').boundingBox();
    expect(rect).not.toBeNull();expect(now).not.toBeNull();
    expect(now!.x).toBeGreaterThanOrEqual(-1);
    expect(now!.x+now!.width).toBeLessThanOrEqual(size.width+2);
    expect(now!.height).toBeLessThanOrEqual(size.height+2);
    expect(rect!.x).toBeGreaterThanOrEqual(-1);
    expect(rect!.x+rect!.width).toBeLessThanOrEqual(size.width+2);
    expect(rect!.y).toBeGreaterThanOrEqual(-2);
    expect(rect!.y+rect!.height).toBeLessThanOrEqual(size.height+3);
    expect(await frame.locator('#tv-now-playing').evaluate(el=>
      el.scrollWidth<=el.clientWidth+2)).toBe(true);
  }
  await page.setViewportSize({width:390,height:844});
  await frame.locator('#tv-now-playing [data-tm-action="more"]').click();
  const sheet=frame.locator('#tv-mobile-sheet.tm-sheet-open .tm-sheet-content');
  await expect(sheet).toBeVisible();
  // The opening CSS animation translates the panel down by 14px. Measure
  // settled layout, not an intermediate entrance-animation frame.
  await sheet.evaluate(async node=>{
    await Promise.all(node.getAnimations().map(a=>a.finished.catch(()=>null)));
  });
  const box=await sheet.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x).toBeGreaterThanOrEqual(-1);
  expect(box!.x+box!.width).toBeLessThanOrEqual(391);
  expect(box!.y).toBeGreaterThanOrEqual(-1);
  // Allow subpixel rounding only; persistent overflow remains a failure.
  expect(box!.y+box!.height).toBeLessThanOrEqual(845);
});

test('iPhone Echo artwork and transport stay inside the safe portrait and landscape viewport',async({page})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'userAgent',{configurable:true,
      value:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'});
  });
  await page.setViewportSize({width:390,height:844});
  const frame=await openPlayer(page,'radio',{},true);
  await expect(frame.locator('html[data-media-ios]')).toHaveCount(1);
  for(const size of [{width:320,height:568},{width:375,height:667},{width:390,height:844},{width:440,height:956},{width:568,height:320},{width:844,height:390},{width:932,height:430}]){
    await page.setViewportSize(size);
    const sheet=frame.locator('#mobile-player-sheet.drawer-visible');
    const art=sheet.locator('.radio-mobile-art');
    await expect(art).toBeVisible();
    const a=await art.boundingBox(),b=await sheet.boundingBox();
    expect(a).not.toBeNull();expect(b).not.toBeNull();
    expect(a!.width).toBeGreaterThan(80);
    expect(a!.x).toBeGreaterThanOrEqual(-1);
    expect(a!.x+a!.width).toBeLessThanOrEqual(size.width+2);
    expect(b!.height).toBeLessThanOrEqual(size.height+2);
    expect(await sheet.evaluate(el=>el.scrollWidth<=el.clientWidth+2)).toBe(true);
  }
});

test('Radio expanded player keeps artwork inside its stage on portrait phones',async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await openPlayer(page,'radio',{},true);
 const sheet=frame.locator('#mobile-player-sheet.drawer-visible');
 await expect(sheet).toBeVisible();
 for(const viewport of [{width:393,height:844},{width:375,height:667},{width:390,height:780}]){
   await page.setViewportSize(viewport);
   const stage=sheet.locator('.radio-now-stage');
   const artwork=sheet.locator('.radio-mobile-art');
   await expect(artwork).toBeVisible();
   const stageBox=await stage.boundingBox(),artBox=await artwork.boundingBox();
   expect(stageBox).not.toBeNull();
   expect(artBox).not.toBeNull();
   // The previous independent visualViewport clamps produced artwork taller
   // than its stage on ordinary 393x844 phones.
   expect(artBox!.y).toBeGreaterThanOrEqual(stageBox!.y-1);
   expect(artBox!.y+artBox!.height).toBeLessThanOrEqual(stageBox!.y+stageBox!.height+1);
   expect(stageBox!.height).toBeGreaterThanOrEqual(artBox!.height+20);
 }
});


test('iPhone Space video stage escapes the clipped scroller and overlays Now Playing',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  const frame=await openPlayer(page,'tv',{},true);
  const stage=frame.locator('#player-stage');
  const layer=await stage.evaluate(el=>{
    const rect=el.getBoundingClientRect();
    const x=rect.left+rect.width/2,y=rect.top+Math.min(40,rect.height/2);
    const order=document.elementsFromPoint(x,y);
    return {
      parent:el.parentElement?.tagName,
      width:rect.width,height:rect.height,
      stageIndex:order.indexOf(el),
      sheetIndex:order.indexOf(document.getElementById('tv-now-playing')!),
    };
  });
  expect(layer.parent).toBe('BODY');
  expect(layer.width).toBeGreaterThan(100);
  expect(layer.height).toBeGreaterThan(40);
  expect(layer.stageIndex).toBeGreaterThanOrEqual(0);
  expect(layer.sheetIndex).toBeGreaterThan(layer.stageIndex);

  // The video instance remains the same when the player is collapsed.
  const instance=await stage.locator('#video-player').evaluate(el=>{
    (window as any).__videoInstance=el;return el.id;
  });
  expect(instance).toBe('video-player');
  await frame.locator('#tv-now-playing [data-tm-action="collapse"]').click();
  await expect(frame.locator('#tv-now-playing')).toBeHidden();
  expect(await stage.evaluate(el=>el.parentElement===document.body &&
    el.querySelector('#video-player')===(window as any).__videoInstance)).toBe(true);
});

test('Space preserves the original in-scroll video stage on desktop',async({page})=>{
  await page.setViewportSize({width:1280,height:800});
  const frame=await openPlayer(page,'tv',{},true);
  expect(await frame.locator('#player-stage').evaluate(el=>el.parentElement?.id)).toBe('main-scroll');
});

for(const kind of ['tv','radio'] as const)test(kind+' menu puts a working volume slider first',async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await openPlayer(page,kind,{},true);
 if(kind==='tv')await frame.locator('#tv-now-playing [data-tm-action="more"]').click();
 else await frame.locator('body').evaluate(()=>(window as any).SterlingMediaExtras?.forKind('radio')?.open());
 const panel=kind==='tv'
   ?frame.locator('#tv-mobile-sheet.tm-sheet-open .tm-sheet-content')
   :frame.getByRole('dialog',{name:'Radio extras'});
 await expect(panel).toBeVisible();
 const control=panel.locator('.media-volume-control').first();
 await expect(control).toBeVisible();
 // It is the first item below the panel title, not a detached player overlay.
 if(kind==='tv')expect(await control.evaluate(node=>node.previousElementSibling?.classList.contains('tm-sheet-title'))).toBe(true);
 else expect(await control.evaluate(node=>node.closest('section')?.previousElementSibling?.tagName)).toBe('HEADER');
 const slider=control.getByRole('slider',{name:kind==='tv'?'TV volume':'Radio volume'});
 const media=frame.locator(kind==='tv'?'#video-player':'#audio-engine');
 await slider.evaluate((node:HTMLInputElement)=>{
   node.value='34';node.dispatchEvent(new Event('input',{bubbles:true}));
 });
 await expect.poll(()=>media.evaluate((node:HTMLMediaElement)=>node.volume)).toBeCloseTo(.34,2);
 await expect(control.locator('output')).toHaveText('34%');
 await media.evaluate((node:HTMLMediaElement)=>{node.muted=true;});
 await expect(control.locator('output')).toHaveText('0%');
 await slider.evaluate((node:HTMLInputElement)=>{
   node.value='65';node.dispatchEvent(new Event('input',{bubbles:true}));
 });
 await expect.poll(()=>media.evaluate((node:HTMLMediaElement)=>!node.muted&&Math.abs(node.volume-.65)<.01)).toBe(true);
 await expect(control.locator('output')).toHaveText('65%');
 if(kind==='radio'){
   const handle=panel.locator(':scope > .media-sheet-handle');
   await expect(handle).toBeVisible();
   expect(await handle.evaluate(el=>getComputedStyle(el).backgroundColor)).toBe('rgba(0, 0, 0, 0)');
   expect(await handle.evaluate(el=>getComputedStyle(el,'::after').height)).toBe('4px');
 }
});

test('Radio categories suppress home shelves and SW/AM is a separate shared player',async({page})=>{
  const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
  const frame=await openPlayer(page,'radio');
  await expect(frame.locator('#sp-recents-section')).toBeVisible();
  await frame.locator('#sp-mchip-te').click();
  for(const id of ['radio-home-quick','sp-recents-section','sp-suggested-section','sp-collections'])await expect(frame.locator('#'+id)).toBeHidden();
  await expect(frame.locator('#sp-grid-heading')).toHaveText('Telugu Radio Channels');
  await frame.locator('#sp-mchip-sw').click();await frame.getByRole('button',{name:'Open radio tuner',exact:true}).click();
  const receiver=frame.getByRole('dialog',{name:'Shortwave and AM player'});await expect(receiver).toBeVisible();
  await expect(receiver.getByRole('slider')).toBeVisible();
  const presets=receiver.locator('.sw-player-presets button');
  const firstFrequency=await presets.nth(0).locator('b').innerText();
  const nextFrequency=await presets.nth(1).locator('b').innerText();
  await presets.first().click();
  await expect(receiver.locator('.sw-player-frequency')).toHaveText(firstFrequency);
  await receiver.getByRole('button',{name:'Next shortwave station'}).click();
  await expect(receiver.locator('.sw-player-frequency')).toHaveText(nextFrequency);
  await receiver.press('Escape');await expect(receiver).toBeHidden();
  await frame.locator('#sp-mchip-all').click();await expect(frame.locator('#sp-recents-section')).toBeVisible();
  expect(errors).toEqual([]);
});

test('Radio standalone suggestions select a station and restore its collection',async({page})=>{
  const frame=await openPlayer(page,'radio');
  await frame.locator('#library-app nav [data-radio-click="63"]').click();
  await frame.locator('.sps-search-box').click();
  const input=frame.locator('.sps-search-field:visible').first();await input.fill('BBC');
  const suggestion=frame.locator('.sps-row').filter({hasText:'BBC World Service'}).first();await expect(suggestion).toBeVisible();
  await suggestion.focus();
  await page.waitForTimeout(450); // Cross the debounced results refresh without losing keyboard selection.
  await expect(suggestion).toBeFocused();
  await suggestion.press('Enter');
  await expect(frame.locator('#sheet-title')).toHaveText('BBC World Service');
  await expect(frame.locator('#sheet-art-name')).toHaveText('BBC World Service');
  await expect(frame.locator('#sheet-art-frequency')).toHaveText('9410 kHz SW');
  await expect(frame.locator('.radio-search-suggestions')).toHaveCount(0);
});

test('Library-skin TV categories and mobile widths keep the home experience separate',async({page})=>{
  const frame=await openPlayer(page,'tv');
  await expect(frame.locator('.tm-quick button')).toHaveCount(8);
  await frame.locator('#tv-mobile-home .media-browse-grid [data-tm-category="News"]').click();
  await expect(frame.locator('#tv-mobile-home')).toBeHidden();
  await expect(frame.locator('.tm-feed-heading')).toHaveText('News');
  await frame.locator('#tv-mobile-nav [data-tm-action="home"]').click();
  await expect(frame.locator('#tv-mobile-home')).toBeVisible();
  for(const width of [320,390,430,768]){
    await page.setViewportSize({width,height:844});
    expect(await frame.locator('html').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  }
});

test('Radio plays a controlled audio stream and preserves user pause',async({page})=>{
  const frame=await openPlayer(page,'radio');
  const samples=8000,wave=Buffer.alloc(44+samples*2);
  wave.write('RIFF');wave.writeUInt32LE(wave.length-8,4);wave.write('WAVEfmt ',8);wave.writeUInt32LE(16,16);wave.writeUInt16LE(1,20);wave.writeUInt16LE(1,22);wave.writeUInt32LE(8000,24);wave.writeUInt32LE(16000,28);wave.writeUInt16LE(2,32);wave.writeUInt16LE(16,34);wave.write('data',36);wave.writeUInt32LE(samples*2,40);
  await page.route('https://radio-fixture.test/tone.wav',route=>route.fulfill({contentType:'audio/wav',body:wave,headers:{'access-control-allow-origin':'*'}}));
  await frame.locator('body').evaluate(()=>{
    const button=document.createElement('button');button.textContent='Play controlled station';
    button.style.cssText='position:fixed;top:0;left:0;z-index:9999';
    button.onclick=()=>{const audio=document.getElementById('audio-engine') as HTMLAudioElement;audio.loop=true;(window as any).startPlayback({id:'controlled',title:'Controlled station',subtitle:'Test stream',kind:'radio',category:'telugu',streamUrl:'https://radio-fixture.test/tone.wav',backupUrls:[]});};
    document.body.append(button);
  });
  await frame.getByRole('button',{name:'Play controlled station'}).click();
  await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>!el.paused&&el.readyState>=2&&!el.muted)).toBe(true);
  await frame.locator('#library-app .solid-sp-miniplayer [data-radio-click="56"]').click();
  await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await page.waitForTimeout(3800); // Cross the background-resume guard interval.
  expect(await frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await frame.locator('#library-app .solid-sp-miniplayer [data-radio-click="56"]').click();
  await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>!el.paused)).toBe(true);
  // Real native audio state verifies capture-phase shortcuts and pause recovery guard.
  await frame.locator('body').evaluate(()=>{(document.activeElement as HTMLElement)?.blur();document.body.tabIndex=-1;document.body.focus();});
  await frame.locator('body').press('k');await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await page.waitForTimeout(3800);expect(await frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await frame.locator('body').press('Space');await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>!el.paused)).toBe(true);
  await frame.locator('#library-app .solid-sp-miniplayer').click();
  await frame.locator('html').evaluate(el=>el.setAttribute('data-color-scheme','light'));
  const sheetPlay=frame.locator('#sheet-play');
  await expect(sheetPlay).toHaveAttribute('data-state','pause');await expect(sheetPlay.locator('.sg')).toHaveClass(/\bsg-pause\b/);
  await expect(sheetPlay.locator('..')).toHaveAttribute('aria-label','Pause radio');
  const contrast=await sheetPlay.evaluate(el=>{const luminance=(color:string)=>{const values=color.match(/[\d.]+/g)!.slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});return .2126*values[0]+.7152*values[1]+.0722*values[2];};const a=luminance(getComputedStyle(el).color),b=luminance(getComputedStyle(el.closest('button')!).backgroundColor);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);});
  expect(contrast).toBeGreaterThanOrEqual(4.5);
  await sheetPlay.locator('..').click();
  await expect(sheetPlay).toHaveAttribute('data-state','play');await expect(sheetPlay.locator('.sg')).toHaveClass(/\bsg-play\b/);
  await expect(sheetPlay.locator('..')).toHaveAttribute('aria-label','Play radio');
  await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await sheetPlay.locator('..').click();
  await expect(sheetPlay).toHaveAttribute('data-state','pause');await expect(sheetPlay.locator('.sg')).toHaveClass(/\bsg-pause\b/);
  await page.clock.install();
  await frame.getByRole('button',{name:'Set sleep timer',exact:true}).first().click();
  await frame.getByRole('dialog',{name:'Wind down'}).getByRole('button',{name:'15 minutes',exact:true}).click();
  await page.clock.fastForward(15*60*1000+1000);
  await expect.poll(()=>frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
  await page.clock.fastForward(4000);
  expect(await frame.locator('#audio-engine').evaluate((el:HTMLAudioElement)=>el.paused)).toBe(true);
});

for(const kind of ['radio','tv'] as const){
 test(`${kind} sleep timer is accessible, cancellable and pauses on expiry`,async({page},testInfo)=>{
  const frame=await openPlayer(page,kind);
  if(kind==='radio')await frame.locator('#library-app .solid-sp-miniplayer').click();
  else {
   await frame.locator('.tm-quick button').first().click();
  }
  const trigger=frame.locator('.media-timer-trigger:visible').first();
  await trigger.click();
  const timer=frame.getByRole('dialog',{name:'Wind down'});
  await expect(timer).toBeVisible();
  await page.screenshot({path:testInfo.outputPath('sleep-timer.png')});
  await timer.getByRole('button',{name:'30 minutes',exact:true}).click();
  await expect(timer).toBeHidden();
  await expect(trigger).toHaveAccessibleName('Sleep timer: 30 minutes remaining');
  await trigger.click();await timer.getByRole('button',{name:'Cancel timer',exact:true}).click();
  await expect(trigger).toHaveAccessibleName('Set sleep timer');
  await trigger.click();await timer.press('Escape');await expect(timer).toBeHidden();
  // Install a virtual clock only after initial player hydration.
  await page.clock.install();
  await trigger.click();await timer.getByRole('button',{name:'15 minutes',exact:true}).click();
  await page.clock.fastForward(15*60*1000+1000);
  await expect(frame.locator('.media-announcement')).toHaveText('Sleep timer finished · Playback paused');
  await expect(trigger).toHaveAccessibleName('Set sleep timer');
  expect(await frame.locator(kind==='radio'?'#audio-engine':'#video-player').evaluate((el:HTMLMediaElement)=>el.paused)).toBe(true);
 });
}

async function seededTv(page:Page){
 const frame=await openPlayer(page,'tv');
 await frame.locator('body').evaluate(()=>{(window as any).eval(`
  rebuildCombinedChannelCatalog=()=>{};
  allChannels=Array.from({length:84},(_,i)=>({name:'Channel '+String(i+1).padStart(2,'0'),url:'https://fixture.test/'+i+'.m3u8',group:i%2?'Movies':'News',lang:i%3?'English':'Telugu',isIndian:i%3===0,verified:i<4}));
  catalogScope='all';catalogLanguage='All';catalogCategory='All';renderCatalogControls();renderViewport();
 `);});
 await frame.locator('.tm-tabs [data-tm-action="live"]').click();
 return frame;
}

// Design regression: verify styles on actual sandboxed media players, not
// screenshots of the parent React shell or an unattached CSS selector.
test('Copilot-style TV tab, inline guide and queue use bounded borders without altering navigation',async({page})=>{
  const frame=await seededTv(page);
  const selected=frame.locator('.tm-tabs [data-tm-action="live"]');
  await expect(selected).toHaveAttribute('aria-pressed','true');
  const tabStyle=await selected.evaluate(el=>{
    const css=getComputedStyle(el);
    return {radius:parseFloat(css.borderTopLeftRadius),selected:css.boxShadow};
  });
  expect(tabStyle.radius).toBeGreaterThanOrEqual(8);
  expect(tabStyle.selected).toContain('inset');
  await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
  const guide=frame.locator('#tv-now-playing .media-programme-section');
  await expect(guide).toBeVisible();
  await expect(guide).toContainText('Programme guide');
  expect(await guide.evaluate(el=>getComputedStyle(el).borderTopWidth)).toBe('1px');
  expect(await guide.locator('.tm-now-more-head').evaluate(el=>getComputedStyle(el).borderBottomWidth)).toBe('1px');
  await frame.getByRole('button',{name:'Open Queue',exact:true}).click();
  const next=frame.locator('#tm-queue-items button').first();
  await expect(next).toBeVisible();
  expect(await next.evaluate(el=>getComputedStyle(el).borderBottomWidth)).toBe('1px');
  await expect(frame.locator('#tm-now-title')).toHaveText('Channel 02');
});

for(const scheme of ['light','dark'] as const)test(`Radio ${scheme} shared category targets stay at least 44px`,async({page})=>{
  const frame=await openPlayer(page,'radio');
  await page.locator('#player').evaluate((element,scheme)=>(element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.radio.command',action:'appearance',value:scheme},'*'),scheme);
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',scheme);
  await expect(frame.locator('html')).not.toHaveAttribute('data-material');
  for(const width of [320,390]){
    await page.setViewportSize({width,height:844});
    const heights=await frame.locator('body').evaluate(()=>[...document.querySelectorAll('#library-app header button[id^="sp-mchip"],.radio-header-chips button')]
      .filter(button=>button.getClientRects().length).map(button=>button.getBoundingClientRect().height));
    expect(heights.length).toBeGreaterThan(5);
    expect(Math.min(...heights)).toBeGreaterThanOrEqual(44);
    await frame.locator('#sp-mchip-te').click();
    await expect(frame.locator('html')).toHaveAttribute('data-radio-category','telugu');
    await frame.locator('#sp-mchip-all').click();
    await expect(frame.locator('#sp-mchip-all')).toHaveAttribute('aria-pressed','true');
  }
});

for(const preset of ['stellar','stellar-dark'] as const)test(`Radio ${preset} categories preserve shared touch targets and legacy colors`,async({page})=>{
  const initialViewport=page.viewportSize()!;
  const frame=await openPlayer(page,'radio');
  const all=frame.locator('#sp-mchip-all');
  const legacyHeight=await all.evaluate(el=>el.getBoundingClientRect().height);
  expect(legacyHeight).toBeGreaterThanOrEqual(44);
  const legacyScheme=(await frame.locator('html').getAttribute('data-color-scheme'))||'dark';
  // Explore mounts lazily. Measure a visible control, not the retired heading.
  await frame.locator('#sp-mchip-discover').click();
  const discovery=frame.locator('#radio-explore').getByRole('button',{name:'Search map',exact:true});
  await expect(discovery).toBeVisible();
  const legacyDiscovery=await discovery.evaluate(el=>({background:getComputedStyle(el).backgroundColor,text:getComputedStyle(el).color}));
  await frame.locator('#sp-mchip-all').click();
  const tokens=preset==='stellar'?STELLAR_LIGHT_TOKENS:STELLAR_DARK_TOKENS;
  const resolvedColor=(value:string)=>frame.locator('html').evaluate((html,color)=>{const probe=document.createElement('span');probe.style.color=color;html.append(probe);const result=getComputedStyle(probe).color;probe.remove();return result;},value);
  const canvasColor=await resolvedColor(tokens['bg-base']),surfaceColor=await resolvedColor(tokens['bg-card']);
  await page.locator('#player').evaluate((element,{preset,tokens})=>{
    (element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.radio.command',action:'appearance',value:preset==='stellar'?'light':'dark'},'*');
    (element as HTMLIFrameElement).contentWindow!.postMessage({type:'sterling.media.material',preset,tokens:{
      'sm-bg':tokens['bg-base'],'sm-surface':tokens['bg-card'],'sm-text':tokens['text-primary'],
      'sm-border':tokens['border-default'],'text-muted':tokens['text-muted'],
    }},'*');
  },{preset,tokens});
  await expect(frame.locator('html')).toHaveAttribute('data-material',preset);
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',preset==='stellar'?'light':'dark');
  await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('background-color',canvasColor);
  await frame.locator('#sp-mchip-discover').click();
  await expect(discovery).toBeVisible();
  await expect(discovery).toHaveCSS('background-color',surfaceColor);
  expect(await discovery.evaluate(el=>el.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
  await frame.locator('#sp-mchip-all').click();
  const contrast=await frame.locator('html').evaluate(auditVisibleThemeContrast);
  await test.info().attach('Real-player contrast',{body:JSON.stringify(contrast,null,2),contentType:'application/json'});
  expect(contrast.checked).toBeGreaterThan(100);
  expect(contrast.violations).toEqual([]);
  await expect(all).toHaveAttribute('aria-pressed','true');
  for(const width of [320,390]){
    await page.setViewportSize({width,height:844});
    const style=await all.evaluate(el=>{
      const css=getComputedStyle(el);
      return {radius:parseFloat(css.borderTopLeftRadius),height:el.getBoundingClientRect().height};
    });
    expect(style.radius).toBeGreaterThanOrEqual(8);
    expect(style.height).toBeGreaterThanOrEqual(44);
    const heights=await frame.locator('body').evaluate(()=>[...document.querySelectorAll('#library-app header button[id^="sp-mchip"],.radio-header-chips button')]
      .filter(button=>button.getClientRects().length).map(button=>button.getBoundingClientRect().height));
    expect(heights.length).toBeGreaterThan(5);
    expect(Math.min(...heights)).toBeGreaterThanOrEqual(44);
    await frame.locator('#sp-mchip-te').click();
    await expect(frame.locator('html')).toHaveAttribute('data-radio-category','telugu');
    await expect(all).toHaveAttribute('aria-pressed','false');
    await frame.locator('#sp-mchip-all').click();
    await expect(all).toHaveAttribute('aria-pressed','true');
  }
  await page.setViewportSize(initialViewport);
  await expect(frame.locator('#sp-recents-section')).toBeVisible();
  const screenshot=test.info().outputPath(`radio-${preset}-touch-targets.png`);
  await page.screenshot({path:screenshot});
  await test.info().attach('Stellar Radio touch targets',{path:screenshot,contentType:'image/png'});
  await page.locator('#player').evaluate((element,scheme)=>{
    const receiver=(element as HTMLIFrameElement).contentWindow!;
    receiver.postMessage({type:'sterling.radio.command',action:'appearance',value:scheme},'*');
    receiver.postMessage({type:'sterling.media.material',preset:'default',tokens:{}},'*');
  },legacyScheme);
  await expect(frame.locator('html')).not.toHaveAttribute('data-material');
  expect(await all.evaluate(el=>el.getBoundingClientRect().height)).toBe(legacyHeight);
  await frame.locator('#sp-mchip-discover').click();
  expect(await discovery.evaluate(el=>({background:getComputedStyle(el).backgroundColor,text:getComputedStyle(el).color}))).toEqual(legacyDiscovery);
});

test('TV queue order matches next, previous and explicit queued selection',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 02');
 await frame.getByRole('button',{name:'Open Queue',exact:true}).click();
 await expect(frame.locator('.tm-queue-current strong')).toHaveText('Channel 02');
 await expect(frame.locator('#tm-queue-items button').first()).toContainText('Channel 03');
 await frame.getByRole('button',{name:'Close queue',exact:true}).click();
 await frame.locator('#tv-now-playing [data-tm-action="next"]').click();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 03');
 await frame.locator('#tv-now-playing [data-tm-action="previous"]').click();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 02');
 await frame.getByRole('button',{name:'Open Queue',exact:true}).click();
 await frame.locator('#tm-queue-items button').nth(1).click();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 04');
 await frame.locator('#tv-now-playing [data-tm-action="next"]').click();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 05');
});

test('TV Live and Indian badge counts agree with all loadable channels',async({page})=>{
 const frame=await seededTv(page);
 await expect(frame.locator('#catalog-genre-select option').first()).toHaveText('All Categories (84)');
 // Verify every page remains reachable, including channels after the first batch.
 await frame.locator('body').evaluate(()=>{(window as any).eval('for(let page=0;page<4&&renderedItems<filteredChannels.length;page++)renderNextBatch()');});
 await expect(frame.locator('#yt-studio-grid .channel-grid-card')).toHaveCount(84);
 await expect(frame.locator('#catalog-showing-count')).toHaveText('Showing 84 of 84 channels');
 await frame.locator('#tv-mobile-shell .tm-avatar').click();
 await frame.locator('#tv-mobile-sheet [data-tm-action=filters]').click();
 await frame.locator('#tv-mobile-sheet [data-tm-filter=category]').selectOption('News');
 await expect(frame.locator('#catalog-showing-count')).toContainText('of 42 channels');
 await frame.locator('#tv-mobile-shell .tm-avatar').click();
 await frame.locator('#tv-mobile-sheet [data-tm-action=indian]').click();
 await expect(frame.locator('#catalog-genre-select option').first()).toHaveText('All Categories (28)');
 await expect(frame.locator('#catalog-showing-count')).toContainText('of 28 channels');
});

test('TV More like this is a vertical list beneath Queue and grows as the player scrolls',async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 const recommendations=frame.locator('#tm-now-related');
 const guide=frame.locator('#tv-now-playing .media-programme-section [data-guide-items]');
 await expect(recommendations.locator('button')).toHaveCount(18);
 const geometry=await recommendations.evaluate(node=>{
   const css=getComputedStyle(node),queue=document.querySelector('#tm-now-next')!;
   return {direction:css.flexDirection,overflow:css.overflowX,
     queueTop:queue.getBoundingClientRect().top,relatedTop:node.getBoundingClientRect().top};
 });
 expect(geometry.direction).toBe('column');
 expect(geometry.overflow).not.toBe('auto');
 expect(geometry.relatedTop).toBeGreaterThan(geometry.queueTop);
 await recommendations.locator('button').first().evaluate(el=>el.setAttribute('data-continuity-marker','first-related'));
 // Offscreen sections use content-visibility with estimated heights. Keep
 // scrolling to the actual end as they unfold, as a continuing swipe does.
 await expect.poll(async()=>{
   await frame.locator('#tv-now-playing').evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:'instant'}));
   return recommendations.locator('button').count();
 }).toBeGreaterThan(18);
 await expect(recommendations.locator('button').first()).toHaveAttribute('data-continuity-marker','first-related');
 // The guide is a sideways timeline, not another vertically scrolling region.
 expect(await guide.evaluate(el=>({direction:getComputedStyle(el).flexDirection,
   overflowX:getComputedStyle(el).overflowX}))).toEqual({direction:'row',overflowX:'auto'});
});

test('Radio recommendations are vertical and broadcaster programme slots scroll sideways',async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await openPlayer(page,'radio',{},true);
 const list=frame.locator('#sheet-similar-list');
 const guide=frame.locator('#radio-programme-items');
 await expect(frame.getByRole('region',{name:'Programme guide'})).toBeAttached();
 expect(await list.evaluate(el=>getComputedStyle(el).flexDirection)).toBe('column');
 await expect(frame.locator('#radio-programme-status')).toContainText('not provided');
 const now=Date.now(),start=new Date(now-60000).toISOString();
 const stop=new Date(now+30*60000).toISOString();
 const later=new Date(now+90*60000).toISOString();
 await frame.locator('body').evaluate((_element,{start,stop,later})=>{
   const fixture={
     id:'programme-test',title:'Programme Test Radio',subtitle:'Fixture station',
     kind:'radio',category:'telugu',streamUrl:'https://fixture.invalid/station.mp3',
     backupUrls:[],programmes:[
       {title:'Morning programme',start,stop,description:'Scheduled by broadcaster'},
       {title:'Afternoon programme',start:stop,stop:later}
     ]
   };
   // Test guide rendering without initiating a network stream or changing audio.
   (window as any).eval('activeStream='+JSON.stringify(fixture)+';renderSheetMore();');
 },{start,stop,later});
 await expect(guide.locator('.radio-programme-item')).toHaveCount(2);
 await expect(guide.getByText('Morning programme')).toBeVisible();
 expect(await guide.evaluate(el=>({flow:getComputedStyle(el).flexDirection,
   x:getComputedStyle(el).overflowX}))).toEqual({flow:'row',x:'auto'});
 const scrollable=await guide.evaluate(el=>{
   const hasOverflow=el.scrollWidth>el.clientWidth;
   el.scrollLeft=el.scrollWidth;
   return {hasOverflow,left:el.scrollLeft};
 });
 expect(scrollable.hasOverflow).toBe(true);
 expect(scrollable.left).toBeGreaterThan(0);
 const underQueue=await frame.locator('#sheet-similar-block').evaluate(el=>{
   const queue=document.querySelector('#sheet-up-next')?.closest('section');
   return Boolean(queue && (queue.compareDocumentPosition(el)&Node.DOCUMENT_POSITION_FOLLOWING));
 });
 expect(underQueue).toBe(true);
 await expect(frame.locator('#radio-programme-status')).toContainText('2 broadcaster programmes');
});

test('TV authenticated programme guide scrolls sideways across multiple time slots',async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await seededTv(page);
 await page.evaluate(()=>{
   window.addEventListener('message',event=>{
     if(event.data?.type!=='sterling.media.health'||event.data.op!=='epg')return;
     const start=Date.now()-60000;
     const items=Array.from({length:5},(_,i)=>({
       title:'Verified fixture slot '+(i+1),
       start:new Date(start+i*3600000).toISOString(),
       stop:new Date(start+(i+1)*3600000).toISOString()
     }));
     (document.querySelector('#player') as HTMLIFrameElement).contentWindow?.postMessage({
       type:'sterling.media.health.result',requestId:event.data.requestId,
       result:{status:'ready',items,message:'',match_method:'tvg-id'}
     },'*');
   });
 });
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 const timeline=frame.locator('#tv-now-playing .media-programme-section [data-guide-items]');
 await expect(timeline.locator('.media-inline-programme')).toHaveCount(5);
 const metrics=await timeline.evaluate(el=>{
   const style=getComputedStyle(el);
   el.scrollLeft=el.scrollWidth;
   return {direction:style.flexDirection,overflow:style.overflowX,
     horizontal:el.scrollWidth>el.clientWidth,left:el.scrollLeft};
 });
 expect(metrics).toMatchObject({direction:'row',overflow:'auto',horizontal:true});
 expect(metrics.left).toBeGreaterThan(0);
 await expect(timeline).toHaveAttribute('tabindex','0');
 await expect(frame.locator('#tv-now-playing .media-about')).toBeVisible();
});

test('TV renders authenticated programme results inline above About without changing playback',async({page})=>{
 const frame=await seededTv(page);
 await page.evaluate(()=>{
   window.addEventListener('message',event=>{
     if(event.data?.type!=='sterling.media.health'||event.data.op!=='epg')return;
     const now=new Date(),later=new Date(now.getTime()+60*60000);
     (document.querySelector('#player') as HTMLIFrameElement).contentWindow?.postMessage({
       type:'sterling.media.health.result',
       requestId:event.data.requestId,
       result:{status:'ready',items:[{title:'Fixture News Programme',description:'Verified schedule item',
         start:now.toISOString(),stop:later.toISOString()}],message:'',match_method:'tvg-id'}
     },'*');
   });
 });
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 const section=frame.locator('#tv-now-playing .media-programme-section');
 await expect(section).toBeVisible();
 await expect(section.getByText('Fixture News Programme')).toBeVisible();
 await expect(section.getByText(/ON NOW/)).toBeVisible();
 await expect(frame.locator('#tv-now-playing .tm-now-more').first()).toHaveAttribute('aria-labelledby','tv-inline-guide-title');
 await expect(frame.locator('#tv-now-playing .media-about')).toBeVisible();
 await expect(frame.locator('#tv-now-playing .tm-now-footer [data-tm-action=epg]')).toHaveCount(0);
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 01');
});

test('TV programme guide exposes a retry after a failed request and recovers without changing playback',async({page})=>{
 const frame=await seededTv(page);
 await page.evaluate(()=>{
   (window as any).__epgRetryCount=0;
   window.addEventListener('message',event=>{
     if(event.data?.type!=='sterling.media.health'||event.data.op!=='epg')return;
     const attempts=++(window as any).__epgRetryCount;
     const now=new Date(),later=new Date(now.getTime()+60*60000);
     (document.querySelector('#player') as HTMLIFrameElement).contentWindow?.postMessage({
       type:'sterling.media.health.result',requestId:event.data.requestId,
       ...(attempts===1?{error:'EPG provider temporarily unavailable'}:{
         result:{status:'ready',items:[{title:'Recovered verified schedule',description:'Fixture only',
           start:now.toISOString(),stop:later.toISOString()}],message:''}
       })
     },'*');
   });
 });
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 const guide=frame.locator('#tv-now-playing .media-programme-section');
 await expect(guide.getByRole('status')).toContainText('EPG provider temporarily unavailable');
 const retry=guide.getByRole('button',{name:'Retry schedule'});
 await expect(retry).toBeVisible();
 await retry.click();
 await expect(guide.getByText('Recovered verified schedule')).toBeVisible();
 await expect(retry).toBeHidden();
 await expect(frame.locator('#tm-now-title')).toHaveText('Channel 01');
 expect(await page.evaluate(()=>(window as any).__epgRetryCount)).toBe(2);
});

test('TV menu resizes and player exposes honest programme info and instant PiP',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 await frame.locator('#tv-now-playing [data-tm-action="more"]').click();
 const menu=frame.locator('#tv-mobile-sheet');
 const height=menu.getByRole('slider',{name:'Menu height'});
 await expect(height).toHaveAttribute('aria-valuenow','100');
 await expect(height).toHaveAttribute('aria-valuemax','100');
 // 100% means the usable sheet region, not the full browser viewport:
 // the TV header must remain unobstructed (shared mobile-sheet contract).
 const expanded=await menu.locator('.tm-sheet-content').evaluate(node=>{
   const panel=node.getBoundingClientRect();
   const overlay=document.querySelector('#tv-mobile-sheet')!.getBoundingClientRect();
   const header=document.querySelector('#tv-mobile-shell .tm-top');
   const headerVisible=header&&getComputedStyle(header).display!=='none'&&header.getClientRects().length>0;
   const headerBottom=headerVisible?Math.max(0,header!.getBoundingClientRect().bottom):0;
   const availableBottom=Math.min(innerHeight,overlay.bottom);
   const safeTop=Math.max(overlay.top,headerBottom);
   const style=getComputedStyle(node);
   const sheetStyle=getComputedStyle(document.querySelector('#tv-mobile-sheet')!);
   return {
     panelTop:panel.top,panelBottom:panel.bottom,panelHeight:panel.height,
     overlayTop:overlay.top,overlayBottom:overlay.bottom,
     viewport:innerHeight,headerBottom,availableBottom,safeTop,
     requested:sheetStyle.getPropertyValue('--tm-sheet-height').trim(),
     maxHeight:style.maxHeight,
   };
 });
 await test.info().attach('TV menu expanded geometry',{
   body:JSON.stringify(expanded,null,2),contentType:'application/json',
 });
 expect(expanded.requested).toBe('100dvh');
 // Computed CSS heights resolve to px; compare geometry rather than tokens.
 expect(Number.parseFloat(expanded.maxHeight)).toBeGreaterThanOrEqual(expanded.availableBottom-expanded.safeTop-8);
 // Do not allow the panel to cover the header, protrude below the viewport,
 // or waste the available space when its grip says fully expanded.
 expect(expanded.panelTop).toBeGreaterThanOrEqual(expanded.safeTop-2);
 expect(expanded.panelBottom).toBeLessThanOrEqual(expanded.availableBottom+2);
 expect(expanded.panelBottom).toBeGreaterThanOrEqual(expanded.availableBottom-2);
 expect(expanded.panelHeight).toBeGreaterThanOrEqual(expanded.availableBottom-expanded.safeTop-8);
 await menu.getByRole('button',{name:'Reduce menu',exact:true}).click();
 await expect(height).toHaveAttribute('aria-valuenow','72');
 await expect.poll(()=>menu.locator('.tm-sheet-content').evaluate(node=>node.getBoundingClientRect().height))
   .toBeLessThan(expanded.panelHeight-20);
 await height.focus();await height.press('End');
 await expect(height).toHaveAttribute('aria-valuenow','100');
 await expect.poll(()=>menu.locator('.tm-sheet-content').evaluate(node=>node.getBoundingClientRect().height))
   .toBeGreaterThanOrEqual(expanded.panelHeight-8);
 await menu.getByRole('button',{name:'Close TV features',exact:true}).click();
 const guide=frame.locator('#tv-now-playing .media-programme-section');
 await expect(guide).toBeVisible();
 await expect(guide).toContainText('Programme guide');
 await expect(frame.locator('#tv-now-playing .tm-now-footer [data-tm-action=epg]')).toHaveCount(0);
 await expect(frame.locator('#tv-now-playing [data-tm-action="fullscreen"]')).toHaveCount(0);
 await expect(frame.locator('#tv-now-playing [data-tm-action="pip"]')).toBeVisible();
 await frame.locator('body').evaluate(()=>{
  const video=document.getElementById('video-player') as any;
  Object.defineProperty(video,'readyState',{configurable:true,get:()=>2});
  video.requestPictureInPicture=()=>{document.body.dataset.testPip='requested';return Promise.resolve();};
 });
 await frame.locator('#tv-now-playing [data-tm-action="pip"]').click();
 await expect(frame.locator('body')).toHaveAttribute('data-test-pip','requested');
 await page.clock.install();
 // Leave the full-screen sheet before interacting with the underlying video.
 await frame.locator('#tv-now-playing [data-tm-action=collapse]').click();
 await frame.locator('#video-surface-card').dispatchEvent('pointermove');
 await expect(frame.locator('#custom-video-hud')).not.toHaveClass(/mobile-hud-hidden/);
 await page.clock.fastForward(2700);
 await expect(frame.locator('#custom-video-hud')).toHaveClass(/mobile-hud-hidden/);
 await frame.locator('#video-surface-card').dispatchEvent('pointerdown');
 await expect(frame.locator('#custom-video-hud')).not.toHaveClass(/mobile-hud-hidden/);
});

for(const theme of ['library']){
 test(`${theme} bottom scrolling keeps filter rows stable and preserves loaded cards`,async({page})=>{
  const frame=await seededTv(page);
  await frame.locator('body').evaluate(()=>{(window as any).eval('applyLibrarySkin();renderViewport();');});
  const before=await frame.locator('body').evaluate(()=>{
   const row=document.getElementById('sticky-chip-bar')!;
   const first=document.querySelector('#yt-studio-grid .channel-grid-card')!;
   (window as any).__firstCard=first;
   (window as any).__imageWrites=0;
   new MutationObserver(records=>{(window as any).__imageWrites+=records.length;}).observe(first,{subtree:true,attributes:true,attributeFilter:['src']});
   (window as any).__scrollTransitions=0;
   let hidden=document.body.classList.contains('tm-chips-hidden');
   new MutationObserver(()=>{const next=document.body.classList.contains('tm-chips-hidden');if(next!==hidden){(window as any).__scrollTransitions++;hidden=next;}}).observe(document.body,{attributes:true,attributeFilter:['class']});
   return {height:row.getBoundingClientRect().height,count:document.querySelectorAll('#yt-studio-grid .channel-grid-card').length};
  });
  const main=frame.locator('#main-scroll');
  // Cross the old collapse threshold in both directions, then reach pagination.
  for(const top of [90,50,120,70]){
   await main.evaluate((el,top)=>el.scrollTo({top,behavior:'instant'}),top);
   await page.waitForTimeout(40);
  }
  await main.evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:'instant'}));
  await expect.poll(()=>frame.locator('#yt-studio-grid .channel-grid-card').count()).toBeGreaterThan(before.count);
  await page.waitForTimeout(200);
  const after=await frame.locator('body').evaluate(()=>({
   height:document.getElementById('sticky-chip-bar')!.getBoundingClientRect().height,
   sameCard:(window as any).__firstCard===document.querySelector('#yt-studio-grid .channel-grid-card'),
   imageWrites:(window as any).__imageWrites,transitions:(window as any).__scrollTransitions
  }));
  expect(after.height).toBe(before.height);expect(after.sameCard).toBe(true);
  expect(after.imageWrites).toBe(0);expect(after.transitions).toBe(0);
 });
}

test('TV keeps stream health in Your Library, not player tools',async({page})=>{
 const frame=await seededTv(page);await frame.locator('#tv-mobile-shell .tm-avatar').click();
 await frame.locator('#tv-mobile-sheet [data-tm-action=filters]').click();
 await expect(frame.locator('[data-tm-filter=availability]')).toHaveCount(0);
 await frame.locator('#tv-mobile-sheet [data-tm-action=close-sheet]').click();
 await frame.locator('#tv-mobile-nav [data-tm-action=library]').click();
 const pinned=frame.locator('.sps-lib-row');
 await expect(pinned.nth(0)).toContainText('Subscribed Channels');
 await expect(pinned.nth(1)).toContainText('Delisted Channels');
 await pinned.nth(1).click();
 const dialog=frame.getByRole('dialog',{name:'Delisted streams'});
 await expect(dialog).toBeVisible();
 await expect(dialog.getByRole('button',{name:/Check all/})).toBeVisible();
});

test('portrait TV has no video overlay controls while landscape keeps them',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 await expect(frame.locator('#custom-video-hud')).toBeHidden();
 await expect(frame.locator('#tv-now-playing .tm-now-controls [data-tm-action=play]')).toBeVisible();
 await page.setViewportSize({width:844,height:390});
 // Leave the full-screen sheet before interacting with the underlying video.
 await frame.locator('#tv-now-playing [data-tm-action=collapse]').click();
 await frame.locator('#video-surface-card').dispatchEvent('pointermove');
 await expect(frame.locator('#custom-video-hud')).toBeVisible();
});

test('desktop TV discovery begins after the first watch viewport',async({page})=>{
 const frame=await seededTv(page);await page.setViewportSize({width:1440,height:900});
 await expect(frame.locator('body')).toHaveClass(/theme-library/);const bounds=await frame.locator('#catalog-section').boundingBox();expect(bounds!.y).toBeGreaterThanOrEqual(900);
 await expect(frame.locator('#catalog-availability-select')).toHaveCount(0);await expect(frame.getByRole('button',{name:'Retry unavailable channels now'})).toHaveCount(0);
});

test('unchanged discovery views preserve existing cards and home shelves',async({page})=>{
 const frame=await seededTv(page);
 const result=await frame.locator('body').evaluate(()=>{return (window as any).eval(`
  renderNextBatch();const first=document.querySelector('#yt-studio-grid .channel-grid-card');
  const count=renderedItems;
  renderViewport();renderViewport();
  const stableGrid=first===document.querySelector('#yt-studio-grid .channel-grid-card')&&renderedItems===count;
  document.querySelector('#tv-mobile-shell .tm-tabs [data-tm-action=home]').click();
  const shelf=document.querySelector('#tv-mobile-home section');
  renderViewport();renderViewport();
  ({stableGrid,stableShelf:shelf===document.querySelector('#tv-mobile-home section')});
 `);});
 expect(result).toEqual({stableGrid:true,stableShelf:true});
});

test('feature menus restore focus to the player instead of their removed controls',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 const more=frame.locator('#tv-now-playing [data-tm-action=more]');await more.click();
 await frame.locator('#tv-mobile-sheet [data-tm-action=filters]').click();
 await frame.locator('#tv-mobile-sheet [data-tm-action=close-sheet]').click();
 await expect(more).toBeFocused();
});

test('comfort sheet padding is not treated as a backdrop dismissal',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 await frame.getByRole('button',{name:'Set sleep timer',exact:true}).click();
 const dialog=frame.getByRole('dialog',{name:'Wind down'});await expect(dialog).toBeVisible();
 await dialog.click({position:{x:4,y:6}});await expect(dialog).toBeVisible();
 await dialog.getByRole('button',{name:'Close sleep timer'}).click();await expect(dialog).toBeHidden();
});

test('standalone TV boots without a host, persists settings and tolerates damaged libraries',async({page})=>{
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 const html=readFileSync(resolve(process.cwd(),'../sterling-iptv/sterling-iptv.html'),'utf8');
 await page.route('**/__standalone_tv__',route=>route.fulfill({contentType:'text/html',body:html}));
 await page.addInitScript(()=>{
  // Legacy migration: a retired skin id saved by an older build must open as Library.
  if(sessionStorage.getItem('standalone-tv-seeded'))return;
  sessionStorage.setItem('standalone-tv-seeded','true');
  localStorage.setItem('sterling.tv.streamos_theme_v14','netflix');
  localStorage.setItem('sterling.tv.streamos_startup_channel_v14',JSON.stringify({name:'Audit standalone',url:'https://fixture.test/live.m3u8'}));
  localStorage.setItem('sterling.tv.streamos_favs_v14','[null,5,{}]');
  localStorage.setItem('sterling.tv.streamos_stats_v14','broken JSON');
 });
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 await page.goto('/__standalone_tv__');
 await expect(page.locator('#tm-now-title')).toHaveText('Audit standalone');
 await expect(page.locator('#catalog-availability-select')).toHaveCount(0);

 await page.reload();await expect(page.locator('body')).toHaveClass(/theme-library/);
 await expect.poll(()=>page.evaluate(()=>localStorage.getItem('sterling.tv.streamos_theme_v14'))).toBe('library');
 expect(errors).toEqual([]);
});

for(const kind of ['tv','radio'] as const)test(`${kind} offline notices support touch dismissal and reconnect`,async({page})=>{
 const frame=await openPlayer(page,kind);
 await frame.locator('body').evaluate(()=>{
  Object.defineProperty(navigator,'onLine',{value:false,configurable:true});window.dispatchEvent(new Event('offline'));
 });
 const notice=frame.locator('.media-connection');await expect(notice).toBeVisible();
 await notice.getByRole('button',{name:'Dismiss offline notice'}).click();await expect(notice).toBeHidden();
 await frame.locator('body').evaluate(()=>{
  Object.defineProperty(navigator,'onLine',{value:true,configurable:true});window.dispatchEvent(new Event('online'));
  Object.defineProperty(navigator,'onLine',{value:false,configurable:true});window.dispatchEvent(new Event('offline'));
 });
 await expect(notice).toBeVisible();
 // The banner background stays pass-through so it cannot cover player Close.
 // Swipe only the explicit 44px dismissal control, which owns this gesture.
 await expect(notice).toHaveCSS('pointer-events','none');
 const bounds=await notice.getByRole('button',{name:'Dismiss offline notice'}).boundingBox();if(!bounds)throw Error('Missing offline dismiss control');
 await page.mouse.move(bounds.x+bounds.width/2,bounds.y+bounds.height/2);await page.mouse.down();
 await page.mouse.move(bounds.x+bounds.width/2-88,bounds.y+bounds.height/2,{steps:4});await page.mouse.up();
 await expect(notice).toBeHidden();
});

for(const kind of ['tv','radio'] as const)test(`${kind} echoes bounded search request IDs through the real player`,async({page})=>{
 await openPlayer(page,kind);
 await page.evaluate(kind=>{
  const frame=document.getElementById('player') as HTMLIFrameElement;
  (window as any).__suggestionReplies=[];
  window.addEventListener('message',event=>{
   if(event.source===frame.contentWindow&&event.origin==='null'&&event.data?.type===`sterling.${kind}.suggestions`)(window as any).__suggestionReplies.push(event.data);
  });
  frame.contentWindow!.postMessage({type:`sterling.${kind}.hydrate`,hostHeader:true,values:kind==='radio'?{omnicast_v11_config:JSON.stringify({bootBehavior:'quiet'})}:{}},'*');
  for(const requestId of ['first-request','retry-request'])frame.contentWindow!.postMessage({type:`sterling.${kind}.command`,action:'suggest',value:kind==='tv'?'Red Bull':'BBC',requestId},'*');
 },kind);
 await expect.poll(()=>page.evaluate(()=>(window as any).__suggestionReplies.map((reply:any)=>reply.requestId))).toEqual(['first-request','retry-request']);
 expect(await page.evaluate(()=>(window as any).__suggestionReplies.every((reply:any)=>reply.items.length>0&&reply.items.length<=8))).toBe(true);
});

async function loadRadioDirectoryFixture(page:Page){
 const frame=await openPlayer(page,'radio');
 await expect.poll(()=>frame.locator('body').evaluate(()=>eval('!!radioCatalog && radioCatalog.snapshot().complete'))).toBe(true);
 // The catalog deduplicates curated seeds by stream URL.
 const baseline=await frame.locator('body').evaluate(()=>eval('new Set(CURATED_RADIO_POOL.map(station=>station.streamUrl)).size'));
 await page.route('https://radio-directory.fixture/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname==='/custom.m3u')return route.fulfill({contentType:'text/plain',headers:{'access-control-allow-origin':'*'},body:'#EXTM3U\n#EXTINF:-1 group-title="Jazz" tvg-language="Telugu",My jazz station\nhttps://station.fixture/my-jazz.mp3'});
  const offset=Number(url.searchParams.get('offset')||0),length=offset?50:1000;
  return route.fulfill({contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:JSON.stringify(Array.from({length},(_,i)=>({stationuuid:`fixture-${offset+i}`,name:`World fixture ${offset+i}`,url_resolved:`https://station.fixture/${offset+i}.mp3`,country:i%2?'India':'France',language:i%2?'telugu':'french',tags:i%2?'news,talk':'jazz',favicon:''})))});
 });
 await frame.locator('body').evaluate(()=>window.dispatchEvent(new MessageEvent('message',{source:window.parent,data:{type:'sterling.radio.hydrate',hostHeader:false,values:{omnicast_v11_config:JSON.stringify({bootBehavior:'quiet',activeCategory:'all',catalogSourcesVersion:5,catalogSources:[{id:'fixture',name:'World fixture directory',url:'https://radio-directory.fixture/stations',kind:'directory',enabled:true}]})}}})));
 await expect.poll(()=>frame.locator('body').evaluate(()=>eval('radioCatalog.snapshot().complete'))).toBe(true);
 return {frame,baseline};
}

test('Radio exposes all loaded stations, matching category counts and append-only pagination',async({page})=>{
 const {frame,baseline}=await loadRadioDirectoryFixture(page);
 await expect(frame.locator('#sp-grid-count')).toHaveText(`${(baseline+1050).toLocaleString()} stations`);
 await expect(frame.locator('#sp-mchip-all')).toHaveText(`All ${(baseline+1050).toLocaleString()}`);
 await page.screenshot({path:'/tmp/sterling-radio-library-home.png'});
 const expected=await frame.locator('body').evaluate(()=>eval('radioDirectoryBase("telugu").length'));
 await frame.locator('#sp-mchip-te').click();
 await expect(frame.locator('#sp-grid-count')).toHaveText(`${expected.toLocaleString()} stations`);
 await expect(frame.locator('#radio-directory-browse')).toBeHidden();await expect(frame.locator('#sp-recents-section')).toBeHidden();
 expect(await frame.locator('body').evaluate(()=>eval('catalogItems.every(station=>station.category==="telugu"||(station.languages||[]).includes("telugu"))'))).toBe(true);
 await frame.locator('#sp-mchip-feat').click();
 const categoryTotal=await frame.locator('#sp-mchip-feat').innerText();
 await frame.locator('#radio-home-shelves [data-row=everything]').getByRole('button',{name:'Show all',exact:true}).click();
 await frame.locator('#library-app').getByRole('button',{name:'Filter stations',exact:true}).click();
 await frame.getByRole('combobox',{name:'Radio country',exact:true}).selectOption('France');
 await expect(frame.locator('#sp-grid-count')).toHaveText('525 stations');
 expect(await frame.locator('#sp-cards-grid>[data-radio-click]').count()).toBeLessThanOrEqual(60);
 await frame.locator('#sp-cards-grid>[data-radio-click]').first().evaluate(element=>element.setAttribute('data-preserved','yes'));
 await frame.locator('#sp-cards-grid').locator('..').getByRole('button',{name:/Show more stations/}).click();
 expect(await frame.locator('#sp-cards-grid>[data-radio-click]').count()).toBeGreaterThan(60);
 await expect(frame.locator('#sp-cards-grid>[data-radio-click]').first()).toHaveAttribute('data-preserved','yes');

 await frame.getByRole('combobox',{name:'Radio genre',exact:true}).selectOption('jazz');
 await expect(frame.locator('#sp-grid-count')).toHaveText('525 stations');
 // Grid filters narrow results; category chips continue to show their full totals.
 await expect(frame.locator('#sp-mchip-feat')).toHaveText(categoryTotal);
 await expect(frame.locator('#sp-mchip-all')).toHaveText(`All ${(baseline+1050).toLocaleString()}`);
 await page.screenshot({path:'/tmp/sterling-radio-directory-filtered.png'});
});

test('Radio source manager adds, edits, disables and deletes URL feeds without changing playback',async({page})=>{
 const {frame,baseline}=await loadRadioDirectoryFixture(page);
 await frame.locator('nav.solid-sp-mob-nav [data-sps-create]').click();
 const dialog=frame.getByRole('dialog',{name:'Radio sources'});
 await dialog.getByLabel('Source name',{exact:true}).fill('My jazz');
 await dialog.getByLabel('Source URL',{exact:true}).fill('https://radio-directory.fixture/custom.m3u');
 await dialog.getByRole('button',{name:'Save source',exact:true}).click();
 await expect(dialog.getByRole('button',{name:'Edit My jazz',exact:true})).toBeVisible();
 await expect.poll(()=>frame.locator('body').evaluate(()=>eval('MASTER_POOL.some(station=>station.title==="My jazz station")'))).toBe(true);
 await dialog.getByRole('button',{name:'Edit My jazz',exact:true}).click();
 await dialog.getByLabel('Source name',{exact:true}).fill('My edited jazz');
 await dialog.getByRole('button',{name:'Save source',exact:true}).click();
 await expect(dialog.getByRole('button',{name:'Turn off My edited jazz',exact:true})).toBeVisible();
 await dialog.getByRole('button',{name:'Turn off My edited jazz',exact:true}).click();
 await expect.poll(()=>frame.locator('body').evaluate(()=>eval('MASTER_POOL.some(station=>station.title==="My jazz station")'))).toBe(false);
 await dialog.getByRole('button',{name:'Delete My edited jazz',exact:true}).click();
 expect(await frame.locator('body').evaluate(()=>eval('appConfig.catalogSources.length'))).toBe(1);
 expect(await frame.locator('body').evaluate(()=>eval('isPlaying'))).toBe(false);
 await dialog.getByRole('button',{name:'Close radio sources'}).click();
 await expect(dialog).toBeHidden();
 await expect.poll(()=>frame.locator('body').evaluate(()=>eval('MASTER_POOL.length'))).toBe(baseline+1050);
});

test('Library-skin TV browse tiles use channel artwork and exact category counts',async({page})=>{
 const frame=await seededTv(page);
 await frame.locator('#tv-mobile-nav [data-tm-action="home"]').click();
 const tile=frame.locator('#tv-mobile-home .media-browse-grid [data-tm-category="News"]');
 const expected=await frame.locator('body').evaluate(()=>eval('allChannels.filter(channel=>channel.group==="News"&&isChannelVisible(channel)).length'));
 await expect(tile.locator('small')).toHaveText(`${expected.toLocaleString()} channels`);
 await expect(tile.locator('img')).toHaveCount(expected?1:0);
 await page.screenshot({path:'/tmp/sterling-tv-library-browse.png'});
 await tile.click();await expect(frame.locator('#tv-mobile-home')).toBeHidden();
 await expect(frame.locator('.tm-feed-heading')).toHaveText('News');
 await frame.locator('#tv-mobile-nav [data-tm-action="home"]').click();
 const shelf=frame.locator('#tv-mobile-home section').filter({has:frame.getByRole('heading',{name:/Jump back in/})});
 await expect(shelf.locator('.media-shelf-count')).toHaveText('1 channel');
 await shelf.getByRole('button',{name:'Show all',exact:true}).click();
 await expect(frame.locator('.tm-feed-heading')).toContainText('Recently watched');
});

test('standalone Radio keeps edited source URLs across a reload',async({page})=>{
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 const html=readFileSync(resolve(process.cwd(),'../sterling-radio/sterling-radio.html'),'utf8');
 await page.route('**/__standalone_radio__',route=>route.fulfill({contentType:'text/html',body:html}));
 await page.addInitScript(()=>{if(!localStorage.getItem('omnicast_v11_config'))localStorage.setItem('omnicast_v11_config',JSON.stringify({bootBehavior:'quiet',appMode:'library',catalogSources:[]}));});
 await page.goto('/__standalone_radio__');
 await page.locator('html[data-radio-ready="true"]').waitFor();
 await page.getByRole('button',{name:'Close Now Playing',exact:true}).click();
 await page.locator('nav.solid-sp-mob-nav [data-sps-create]').click();
 const dialog=page.getByRole('dialog',{name:'Radio sources'});
 await dialog.getByLabel('Source name',{exact:true}).fill('My direct station');
 await dialog.getByLabel('Source URL',{exact:true}).fill('https://fixture.test/personal.mp3');
 await dialog.getByLabel('Format',{exact:true}).selectOption('stream');
 await dialog.getByRole('button',{name:'Save source',exact:true}).click();
 await expect(dialog.getByRole('button',{name:'Edit My direct station',exact:true})).toBeVisible();
 expect(await page.evaluate(()=>JSON.parse(localStorage.getItem('omnicast_v11_config')||'{}').catalogSources[0].kind)).toBe('stream');
 await page.reload();
 await page.locator('html[data-radio-ready="true"]').waitFor();
 await page.getByRole('button',{name:'Close Now Playing',exact:true}).click();
 await page.locator('nav.solid-sp-mob-nav [data-sps-create]').click();
 await expect(dialog.getByRole('button',{name:'Edit My direct station',exact:true})).toBeVisible();
});


test('Radio light discovery has transparent shelf headings and distinct selected pills',async({page})=>{
  const frame=await openPlayer(page,'radio');
  await expect.poll(()=>frame.locator('body').evaluate(()=>eval('radioCatalog.snapshot().complete'))).toBe(true);
  await page.route('https://light-radio.fixture/stations',route=>route.fulfill({
    contentType:'application/json',headers:{'access-control-allow-origin':'*'},
    body:JSON.stringify(['Telangana','Delhi'].map((state,i)=>({
      name:'Light fixture '+i,url:'https://fixture.test/'+i,language:'telugu',state,country:'India'
    })))
  }));
  await frame.locator('body').evaluate(()=>eval(`
    appConfig.catalogSources=[{id:'light-fixture',name:'Light fixtures',url:'https://light-radio.fixture/stations',kind:'json',category:'akashvani',group:'telugu-247',enabled:true}];
    radioCatalog.reload(appConfig.catalogSources);
  `));
  await expect(frame.locator('#sp-mchip-all')).toHaveText('All 46');
  await frame.locator('html').evaluate(el=>el.setAttribute('data-color-scheme','light'));
  await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('background-color','rgb(247, 249, 252)');
  await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('background-image','none');
  await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('transition-duration','0s');
  const all=frame.locator('#sp-mchip-all'),telugu=frame.locator('#sp-mchip-te');
  await expect(all).toHaveAttribute('aria-pressed','true');
  await expect(telugu).toHaveAttribute('aria-pressed','false');
  await expect(all).toHaveCSS('background-color','rgb(244, 122, 58)');
  await expect(telugu).toHaveCSS('background-color','rgb(237, 241, 246)');
  await expect(telugu).toHaveCSS('border-top-width','0px');
  for(const id of ['made','telugu','akashvani']){
    const head=frame.locator(`.rh-row[data-row="${id}"] > header`);
    await expect(head).toHaveCSS('background-color','rgba(0, 0, 0, 0)');
    await expect(head.locator('h2')).toHaveCSS('color','rgb(21, 27, 38)');
  }
  await telugu.click();
  await expect(telugu).toHaveAttribute('aria-pressed','true');
  await expect(all).toHaveAttribute('aria-pressed','false');
  await expect(telugu).toHaveCSS('background-color','rgb(244, 122, 58)');
  await frame.locator('#sp-mchip-air').click();
  const region=frame.locator('.radio-sub-chips button').filter({hasText:'South India'}).first();
  await region.click();
  await expect(region).toHaveAttribute('aria-pressed','true');
  await expect(region).toHaveCSS('background-color','rgb(21, 27, 38)');
  await expect(frame.locator('.radio-sub-chips button[aria-pressed="false"]').first()).toHaveCSS('background-color','rgb(255, 255, 255)');
  await telugu.click();
  await frame.locator('html').evaluate(el=>el.setAttribute('data-color-scheme','dark'));
  await expect(telugu).toHaveCSS('background-color','rgb(244, 122, 58)');
});

test('TV expanded video shares its clipped corners and Surprise changes channel',async({page},testInfo)=>{
  const frame=await seededTv(page);
  await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
  await expect(frame.locator('#tv-now-playing')).toBeVisible();
  const before=await frame.locator('#tm-now-title').innerText();
  await frame.getByRole('button',{name:'Surprise channel',exact:true}).click();
  await expect(frame.locator('#tm-now-title')).not.toHaveText(before);
  await expect(frame.getByText('Watching on this device',{exact:true})).toHaveCount(0);
  for(const width of [320,393,844]){
    await page.setViewportSize({width,height:width===844?393:844});
    for(const theme of ['light','dark']){
      await frame.locator('html').evaluate((el,scheme)=>el.setAttribute('data-color-scheme',scheme),theme);
      const geometry=await frame.locator('#video-surface-card').evaluate(el=>{
        const video=el.querySelector('video')!,card=el.getBoundingClientRect(),picture=video.getBoundingClientRect();
        return {gap:Math.max(Math.abs(card.x-picture.x),Math.abs(card.y-picture.y),Math.abs(card.width-picture.width),Math.abs(card.height-picture.height)),clip:getComputedStyle(el).overflow,border:getComputedStyle(el).borderTopWidth,radius:getComputedStyle(el).borderTopLeftRadius,videoRadius:getComputedStyle(video).borderTopLeftRadius};
      });
      expect(geometry.gap).toBeLessThanOrEqual(1);
      expect(geometry.clip).toBe('hidden');expect(geometry.border).toBe('0px');
      expect(geometry.videoRadius).toBe(geometry.radius);
      await page.screenshot({path:testInfo.outputPath(`tv-corners-${width}-${theme}.png`)});
    }
  }
});

test('Radio expanded player replaces device copy with Surprise station',async({page})=>{
  const frame=await openPlayer(page,'radio');
  await frame.locator('#library-app .solid-sp-miniplayer').click();
  await expect(frame.locator('#mobile-player-sheet')).toBeVisible();
  await expect(frame.getByText('Listening on this device',{exact:true})).toHaveCount(0);
  const before=await frame.locator('#sheet-title').innerText();
  await frame.getByRole('button',{name:'Surprise station',exact:true}).click();
  await expect(frame.locator('#sheet-title')).not.toHaveText(before);
});



test('TV Surprise reaches globally available channels outside the active News filter',async({page})=>{
  const frame=await seededTv(page);
  await frame.locator('#tv-mobile-nav [data-tm-action="home"]').click();
  await frame.locator('#tv-mobile-home [data-tm-category="News"]').first().click();
  await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
  await expect(frame.locator('#tm-now-title')).toHaveText('Channel 01');
  // Fixture contains 84 channels alternating News/Movies. The last is Movies.
  // Force the highest eligible random index to make cross-category selection deterministic.
  await frame.locator('body').evaluate(()=>{Math.random=()=>0.999999;});
  await frame.getByRole('button',{name:'Surprise channel',exact:true}).click();
  await expect(frame.locator('#tm-now-title')).toHaveText('Channel 84');
  expect(await frame.locator('body').evaluate(()=>(window as any).eval('catalogCategory'))).toBe('News');
});

test('Radio Surprise escapes Akashvani and respects a globally loaded directory',async({page})=>{
  const frame=await openPlayer(page,'radio');
  // Freeze the asynchronous catalog before computing a deterministic random index.
  // Otherwise the candidate set can change between the expectation and the click.
  await frame.locator('body').evaluate(()=>(window as any).eval('radioCatalog?.pause()'));
  await frame.locator('#sp-mchip-air').click();
  const expected=await frame.locator('body').evaluate(()=>(window as any).eval(`(() => {
    const current=MASTER_POOL.find(s=>s.kind==='radio'&&s.category==='akashvani'&&s.streamUrl);
    if(!current)throw Error('Akashvani fixture missing');
    startPlayback(current);
    const target=MASTER_POOL.find(s=>s.kind==='radio'&&s.category!=='akashvani'&&s.streamUrl&&window.SterlingStreamHealth?.isAvailable(s)!==false);
    if(!target)throw Error('Global radio fixture missing');
    Math.random=()=>{
      const candidates=MASTER_POOL.filter(s=>s.kind==='radio'&&s.id&&s.streamUrl&&s.id!==activeStream?.id&&window.SterlingStreamHealth?.isAvailable(s)!==false);
      return (candidates.findIndex(s=>s.id===target.id)+0.5)/candidates.length;
    };
    return target.title;
  })()`));
  await frame.locator('#library-app .solid-sp-miniplayer').click();
  await frame.getByRole('button',{name:'Surprise station',exact:true}).click();
  await expect(frame.locator('#sheet-title')).toHaveText(expected);
  await expect(frame.locator('html')).toHaveAttribute('data-radio-category','akashvani');
});


test('frontend media compatibility updates old TV control markup without backend restart',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 await frame.locator('#tv-now-playing .tm-now-controls').evaluate(root=>{
   const buttons=root.querySelectorAll('button');
   buttons[0].setAttribute('data-tm-action','mute');
   buttons[0].setAttribute('aria-label','Mute or unmute TV');
   buttons[4].setAttribute('data-tm-action','pip');
   buttons[4].setAttribute('aria-label','Picture in picture');
   (window as any).SterlingStreamHealth.attach({
      kind:'tv',key:(ch:any)=>ch.url,name:(ch:any)=>ch.name,
      context:(ch:any)=>ch.lang,catalogue:()=>[],
      sources:(ch:any)=>[ch.url],changed:()=>{}
   });
 });
 const buttons=frame.locator('#tv-now-playing .tm-now-controls button');
 await expect(buttons.first()).toHaveAttribute('data-tm-action','pip');
 await expect(buttons.last()).toHaveAttribute('data-tm-action','subscribed-list');
 await buttons.last().click();
 await expect(frame.locator('.sps-drill-title')).toHaveText('Subscribed Channels');
});

test('frontend media compatibility updates old Radio player buttons',async({page})=>{
 const frame=await openPlayer(page,'radio');
 await frame.locator('#library-app .solid-sp-miniplayer').click();
 await frame.locator('.radio-np-controls').evaluate(root=>{
   const buttons=root.querySelectorAll('button');
   buttons[0].id='sheet-mute';buttons[0].setAttribute('data-radio-click','60');
   buttons[4].setAttribute('data-radio-click','29');
   (window as any).SterlingStreamHealth.attach({
      kind:'radio',key:(ch:any)=>ch.id,name:(ch:any)=>ch.title,
      context:(ch:any)=>ch.country,catalogue:()=>[],sources:(ch:any)=>[ch.streamUrl],changed:()=>{}
   });
 });
 const buttons=frame.locator('.radio-np-controls button');
 await expect(buttons.first()).toHaveAttribute('id','sheet-mini');
 await expect(buttons.last()).toHaveAttribute('aria-label','Liked Stations');
 await buttons.last().click();
 await expect(frame.locator('.sps-drill-title')).toHaveText('Liked Stations');
});

test('TV Queue retains expandable sheet while Guide is an inline section ahead of About',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 await frame.locator('#tv-now-playing .tm-now-footer [data-tm-action=queue]').click();
 const sheet=frame.locator('#tv-mobile-sheet.tm-sheet-open');
 await expect(sheet.getByRole('heading',{name:'Queue',exact:true})).toBeVisible();
 await expect(sheet.locator('.tm-sheet-title [data-tm-action="resize-sheet"]')).toHaveCount(0);
 const grip=sheet.getByRole('slider',{name:'Menu height'});
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await grip.focus();await grip.press('End');
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await sheet.getByRole('button',{name:'Close queue'}).click();
 const guide=frame.locator('#tv-now-playing .media-programme-section');
 const about=frame.locator('#tv-now-playing .media-about');
 await expect(guide).toBeVisible();
 await expect(about).toBeVisible();
 // DOM order: Programme guide precedes About, neither is another modal.
 expect(await guide.evaluate(node=>Boolean(node.nextElementSibling?.matches('.media-about')))).toBe(true);
 await expect(frame.getByRole('dialog',{name:'Programme guide'})).toHaveCount(0);
});

for(const kind of ['tv','radio'] as const)test(`${kind} Wind down icon retains identical size and vertical centering before and after timer activation`,async({page})=>{
 await page.setViewportSize({width:393,height:844});
 const frame=await openPlayer(page,kind,{},true);
 const trigger=frame.locator('.media-timer-trigger:visible').first();
 await expect(trigger).toBeVisible();
 const previousSelector=kind==='tv'
   ? '#tv-now-playing .tm-now-controls [data-tm-action="previous"]'
   : '#mobile-player-sheet .radio-np-controls [data-radio-click="55"]';
 const centerOffset=()=>trigger.evaluate((button,selector)=>{
   const previous=document.querySelector(selector)?.querySelector('svg,i');
   const icon=button.querySelector('.media-timer-icon');
   if(!previous||!icon)return Infinity;
   const p=previous.getBoundingClientRect(),t=icon.getBoundingClientRect();
   return Math.abs(p.left+p.width/2-t.left-t.width/2);
 },previousSelector);
 await expect.poll(centerOffset).toBeLessThan(0.75);
 const inspect=()=>trigger.evaluate(button=>{
   const icon=button.querySelector('.media-timer-icon')!;
   const b=button.getBoundingClientRect(),i=icon.getBoundingClientRect();
   return {buttonWidth:b.width,buttonHeight:b.height,iconWidth:i.width,iconHeight:i.height,
     horizontalOffset:Math.abs((b.left+b.right-i.left-i.right)/2),
     verticalOffset:Math.abs((b.top+b.bottom-i.top-i.bottom)/2)};
 });
 const before=await inspect();
 expect(before.buttonWidth).toBeGreaterThanOrEqual(44);
 expect(before.buttonHeight).toBe(44);
 expect(before.iconWidth).toBe(20);
 expect(before.iconHeight).toBe(20);
 expect(before.verticalOffset).toBeLessThanOrEqual(1);
 expect(before.horizontalOffset).toBeLessThanOrEqual(1);
 await trigger.click();
 await frame.getByRole('dialog',{name:'Wind down'}).getByRole('button',{name:'15 minutes',exact:true}).click();
 await expect(trigger).toHaveAttribute('aria-label','Sleep timer: 15 minutes remaining');
 const after=await inspect();
 expect(after.buttonHeight).toBe(before.buttonHeight);
 expect(after.iconWidth).toBe(before.iconWidth);
 expect(after.iconHeight).toBe(before.iconHeight);
 expect(after.verticalOffset).toBeLessThanOrEqual(1);
 await expect.poll(centerOffset).toBeLessThan(0.75);
 for(const viewport of [{width:375,height:667},{width:844,height:393}]){
   await page.setViewportSize(viewport);
   await expect.poll(centerOffset).toBeLessThan(0.75);
 }
});

for(const kind of ['tv','radio'] as const)test(`${kind} options enable and disable isolated page zoom without restarting playback`,async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await openPlayer(page,kind,{},true);
 const assertPlaying=await startPlaybackContinuity(page,frame,kind);
 if(kind==='tv'){
   await frame.getByRole('button',{name:'Now Playing options',exact:true}).click();
   await frame.locator('#tv-mobile-sheet [data-tm-action="extras"]').click();
 }else{
   await frame.getByRole('button',{name:'Radio options',exact:true}).click();
   await frame.locator('#radio-features-sheet [data-menu-action="extras"]').click();
 }
 const dialog=frame.getByRole('dialog',{name:kind==='tv'?'TV extras':'Radio extras'});
 await expect(dialog).toBeVisible();
 const toggle=dialog.getByRole('checkbox',{name:'Allow zoom'});
 await expect(toggle).not.toBeChecked();
 const viewport=frame.locator('meta[name="viewport"]');
 await expect(viewport).toHaveAttribute('content',/user-scalable=no/);
 await toggle.check();
 await expect(toggle).toBeChecked();
 expect(await viewport.getAttribute('content')).not.toContain('user-scalable=no');
 expect(await frame.locator('html').getAttribute('data-media-zoom')).toBe('on');
 await assertPlaying();
 await toggle.uncheck();
 await expect(viewport).toHaveAttribute('content',/user-scalable=no/);
 await dialog.getByRole('button',{name:'Close extras'}).click();
 await assertPlaying();
});

test('Wind down uses the matching expandable mobile sheet and resets its size on reopen',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 await frame.getByRole('button',{name:'Set sleep timer'}).first().click();
 const wind=frame.getByRole('dialog',{name:'Wind down'});
 await expect(wind).toBeVisible();
 const grip=wind.getByRole('slider',{name:'Wind down window height'});
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await grip.focus();await grip.press('End');
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await wind.getByRole('button',{name:'Close sleep timer'}).click();
 await frame.getByRole('button',{name:'Set sleep timer'}).first().click();
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await wind.getByRole('button',{name:'Close sleep timer'}).click();
});

test('Delisted follows Queue/Guide sheet sizing and remains closable after expansion',async({page})=>{
 const frame=await seededTv(page);
 await frame.locator('#tv-mobile-nav [data-tm-action=library]').click();
 await frame.locator('.sps-lib-row').nth(1).click();
 const dialog=frame.getByRole('dialog',{name:'Delisted streams'});
 await expect(dialog).toBeVisible();
 const grip=dialog.getByRole('slider',{name:'Delisted window height'});
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await grip.focus();await grip.press('End');
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await dialog.getByRole('button',{name:'Close delisted streams'}).click();
 await expect(dialog).toBeHidden();
 await frame.locator('.sps-lib-row').nth(1).click();
 await expect(grip).toHaveAttribute('aria-valuenow','100');
 await dialog.getByRole('button',{name:'Close delisted streams'}).click();
});

test('TV now playing has PiP, saved-heart, and no Volume or Delisted shortcut',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 const controls=frame.locator('#tv-now-playing .tm-now-controls');
 await expect(controls.locator('button').first()).toHaveAttribute('data-tm-action','pip');
 await expect(controls.locator('button').last()).toHaveAttribute('data-tm-action','subscribed-list');
 await expect(controls.locator('[data-tm-action=mute]')).toHaveCount(0);
 await expect(frame.locator('#tv-now-playing [data-tm-action=delisted]')).toHaveCount(0);
 await controls.getByRole('button',{name:'Subscribed Channels'}).click();
 await expect(frame.locator('.sps-drill-title')).toContainText('Subscribed Channels');
});

test('Radio now playing uses mini-player and saved-heart, with Delisted in Library',async({page})=>{
 const frame=await openPlayer(page,'radio');
 await frame.locator('#library-app .solid-sp-miniplayer').click();
 const controls=frame.locator('.radio-np-controls');
 await expect(controls.locator('button').first()).toHaveAttribute('id','sheet-mini');
 await expect(controls.locator('button').last()).toHaveAttribute('data-radio-click','84');
 await expect(frame.locator('#sheet-mute')).toHaveCount(0);
 await expect(frame.locator('#sheet-delisted')).toHaveCount(0);
 await controls.getByRole('button',{name:'Liked Stations'}).click();
 await expect(frame.locator('.sps-drill-title')).toContainText('Liked Stations');
 await frame.locator('nav.solid-sp-mob-nav [data-radio-click="64"]').click();
 const pinned=frame.locator('.sps-lib-row');
 await expect(pinned.nth(0)).toContainText('Liked Stations');
 await expect(pinned.nth(1)).toContainText('Delisted Stations');
});

test('About channel shows the only Delist toggle, updates on channel switch and reports failures',async({page})=>{
 const frame=await seededTv(page);
 await frame.getByRole('button',{name:'Play Channel 01',exact:true}).first().click();
 const about=frame.locator('#tv-now-playing .media-about');
 const toggle=about.locator('[data-about-delist]');
 await expect(toggle).toBeVisible();
 await expect(toggle).toHaveAttribute('aria-pressed','false');
 await expect(frame.locator('#tv-now-playing .media-programme-section [data-guide-toggle]')).toHaveCount(0);
 await frame.locator('body').evaluate(()=>{(window as any).eval('playStream(allChannels[1],0)');});
 await expect(about.locator('#tv-about-title')).toHaveText('Channel 02');
 await expect(toggle).toHaveAttribute('aria-label',/Delist Channel 02/);
 await page.evaluate(()=>{
   const child=(document.querySelector('#player') as HTMLIFrameElement).contentWindow;
   let delisted=false;
   (window as any).__manualDelistActions=[];
   window.addEventListener('message',event=>{
     if(event.source!==child||event.data?.type!=='sterling.media.health')return;
     if(!['action','sync'].includes(event.data.op))return;
     const manual=event.data.op==='action'&&['review','restore'].includes(event.data.body?.action);
     if(manual){
       (window as any).__manualDelistActions.push(event.data.body);
       delisted=event.data.body.action==='review';
     }
     child?.postMessage({
       type:'sterling.media.health.result',requestId:event.data.requestId,
       result:manual?{key:event.data.body.key,name:'Channel 02',
         status:delisted?'review':'available',reason:'Moved manually',shared_pool_version:1
       }:event.data.op==='action'?{total:2,due:0,interval_days:30,shared_pool_version:1,
         review:delisted?[{key:event.data.body?.key,name:'Channel 02',reason:'Moved manually'}]:[]
       }:{saved:event.data.body?.stations?.length||0}
     },'*');
   });
 });
 await toggle.click();
 await expect(toggle).toHaveAttribute('aria-pressed','true');
 await expect(about.locator('[data-about-feedback]')).toContainText('shared in Sterling Delisted Channels');
 await expect(frame.locator('#sterling-media-feedback-toast')).toContainText('shared in Sterling Delisted Channels');
 await toggle.click();
 await expect(toggle).toHaveAttribute('aria-pressed','false');
 await expect(about.locator('[data-about-feedback]')).toContainText('restored across Sterling');
 await expect(frame.locator('#sterling-media-feedback-toast')).toContainText('restored across Sterling');
 const manualActions=await page.evaluate(()=>(window as any).__manualDelistActions);
 expect(manualActions).toHaveLength(2);
 expect(manualActions.map((a:{action:string})=>a.action)).toEqual(['review','restore']);
 expect(manualActions.every((a:{compact:boolean;key:string;station:{key:string;sources:string[]}})=>
   a.compact===true&&a.station?.key===a.key&&a.station.sources.length>0)).toBe(true);
});

test('TV has only the browser refresh indicator, without the duplicate Release to refresh pill',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await seededTv(page);
 const scroll=frame.locator('#main-scroll');
 await expect(scroll).toBeVisible();
 await expect(frame.locator('#tm-pull-refresh')).toHaveCount(0);
 // Pulling the scrollable mobile canvas down must not create a second
 // overlay, announce "Release to refresh", or block native touch refresh.
 await scroll.evaluate(node=>{
   const start=new Touch({identifier:1,target:node,clientX:150,clientY:120});
   const end=new Touch({identifier:1,target:node,clientX:150,clientY:240});
   node.dispatchEvent(new TouchEvent('touchstart',{touches:[start],targetTouches:[start],changedTouches:[start],bubbles:true,cancelable:true}));
   const move=new TouchEvent('touchmove',{touches:[end],targetTouches:[end],changedTouches:[end],bubbles:true,cancelable:true});
   node.dispatchEvent(move);
   if(move.defaultPrevented)throw new Error('TV touchmove blocked the browser refresh gesture');
   node.dispatchEvent(new TouchEvent('touchend',{touches:[],targetTouches:[],changedTouches:[end],bubbles:true,cancelable:true}));
 });
 await expect(frame.locator('#tm-pull-refresh')).toHaveCount(0);
 await expect(frame.getByText('Release to refresh')).toHaveCount(0);
 await expect(frame.getByText('Refreshing TV…')).toHaveCount(0);
});

test('TV never creates floating video when scrolling down and back on mobile',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await seededTv(page);
 await page.locator('#player').evaluate((el:HTMLIFrameElement)=>{
   el.contentWindow!.postMessage({type:'sterling.tv.hydrate',hostHeader:true,values:{}},'*');
   el.contentWindow!.postMessage({type:'sterling.tv.command',action:'theme',value:'library'},'*');
 });
 await expect(frame.locator('body')).toHaveClass(/theme-library/);
 const main=frame.locator('#main-scroll');
 for(const top of [300,650,1200,0]){
   await main.evaluate((el,value)=>{el.scrollTop=value;el.dispatchEvent(new Event('scroll'));},top);
   await expect(frame.locator('body')).not.toHaveClass(/tm-scroll-pip/);
 }
 await expect(frame.locator('#tv-scroll-strip')).toHaveAttribute('data-visible','false');
 await expect(frame.locator('#tv-scroll-strip')).toBeHidden();
 await expect(frame.locator('#mobile-sticky-player-wrap')).not.toHaveAttribute('style',/min-height/);
});

test('radio player removes information button and matches TV PiP icon shape',async({page})=>{
 const frame=await openPlayer(page,'radio');
 await frame.locator('#library-app .solid-sp-miniplayer').click();
 await expect(frame.locator('#mobile-player-sheet .radio-np-actions [data-radio-click="75"]')).toHaveCount(0);
 await expect(frame.locator('#sheet-mini .sg')).toHaveClass(/\bsg-pip\b/);
});

test('Radio first visible frame is Home even with a saved SW/AM section',async({page})=>{
  await page.addInitScript(()=>{
    if(window===window.top)return;
    const painted:string[]=[];(window as any).__paintedRadioSections=painted;
    const sample=()=>{if(document.body&&getComputedStyle(document.body).visibility==='visible')painted.push(document.documentElement.dataset.radioCategory||'unset');if(painted.length<60)requestAnimationFrame(sample);};
    requestAnimationFrame(sample);
  });
  const frame=await openPlayer(page,'radio',{activeCategory:'shortwave'});
  await expect(frame.locator('html')).toHaveAttribute('data-radio-category','all');
  await expect(frame.locator('#sw-tuner-deck')).toBeHidden();
  await page.waitForTimeout(200);
  const painted=await frame.locator('body').evaluate(()=>(window as any).__paintedRadioSections);
  expect(painted.length).toBeGreaterThan(0);expect([...new Set(painted)]).toEqual(['all']);
});

for(const kind of ['radio','tv'] as const)test(`${kind} expanded artwork follows portrait reference proportions`,async({page})=>{
  const frame=kind==='tv'?await seededTv(page):await openPlayer(page,'radio');
  if(kind==='tv')await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
  else await frame.locator('#library-app .solid-sp-miniplayer').click();
  for(const [width,height] of [[320,568],[320,844],[393,844],[600,844]]){
    await page.setViewportSize({width,height});
    if(kind==='radio')await expect(frame.locator('#mobile-player-sheet')).toHaveCSS('transform','matrix(1, 0, 0, 1, 0, 0)');
    else await frame.locator('.tm-now-copy').evaluate(el=>Promise.all(el.getAnimations().map(animation=>animation.finished)));
    const geometry=await frame.locator('body').evaluate((_,kind)=>{
      const box=(s:string)=>document.querySelector(s)!.getBoundingClientRect();
      const art=box(kind==='radio'?'.radio-mobile-art':'#video-surface-card');
      const title=box(kind==='radio'?'#sheet-title':'#tm-now-title');
      const controls=box(kind==='radio'?'.radio-np-controls':'.tm-now-controls');
      const stage=kind==='radio'?box('.radio-now-stage'):null;
      return {width:art.width,height:art.height,left:art.left,
        stageLeft:stage?.left,stageWidth:stage?.width,
        artTitleGap:title.top-art.bottom,titleControlsGap:controls.top-title.bottom};
    },kind);
    if(kind==='radio'){
      expect(geometry.width/width).toBeGreaterThan(.50);
      expect(geometry.width/width).toBeLessThanOrEqual(.79);
      expect(geometry.height).toBeCloseTo(geometry.width,0);
      expect(geometry.left).toBeCloseTo(geometry.stageLeft!+(geometry.stageWidth!-geometry.width)/2,0);
      // Original generated artwork already contains its station identity.
      // The separate title remains visible; duplicate overlay labels stay hidden.
      await expect(frame.locator('.radio-mobile-art')).toHaveAttribute('data-generated-art','');
      await expect(frame.locator('#sheet-art')).toBeVisible();
      await expect(frame.locator('#sheet-title')).toBeVisible();
      await expect(frame.locator('#sheet-title')).not.toBeEmpty();
    }else{
      expect(geometry.width/width).toBeGreaterThan(.90);
      expect(geometry.width/geometry.height).toBeCloseTo(16/9,1);
    }
    expect(geometry.artTitleGap).toBeGreaterThanOrEqual(0);
    expect(geometry.artTitleGap).toBeLessThan(kind==='radio'?40:85);
    expect(geometry.titleControlsGap).toBeLessThan(130);
    for(const scheme of ['light','dark']){
      await frame.locator('html').evaluate((el,scheme)=>el.setAttribute('data-color-scheme',scheme),scheme);
      await expect(frame.locator(kind==='radio'?'.radio-np-controls [data-radio-click="56"]':'.tm-big-play')).toHaveCSS('background-color',scheme==='light'?'rgb(27, 48, 53)':'rgb(255, 255, 255)');
      await page.screenshot({path:`../.runtime/artwork-refinement/${kind}-${width}x${height}-${scheme}.png`});
    }
  }
});


async function dragSheet(page:Page,handle:any,dy:number){
  const box=await handle.boundingBox();expect(box).not.toBeNull();
  const x=box!.x+box!.width/2,y=box!.y+box!.height/2;
  const cdp=await page.context().newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});
  for(let n=1;n<=6;n++)await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x,y:y+dy*n/6}]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await cdp.detach();
}
for(const kind of ['radio','tv'] as const)test(`${kind} Wind down follows Light theme and touch drag expands then dismisses`,async({page})=>{
  const frame=await openPlayer(page,kind);
  if(kind==='radio')await frame.locator('#library-app .solid-sp-miniplayer').click();
  else await frame.locator('.tm-quick button').first().click();
  await frame.locator('html').evaluate(el=>el.setAttribute('data-color-scheme','light'));
  await frame.getByRole('button',{name:'Set sleep timer',exact:true}).first().click();
  const sheet=frame.getByRole('dialog',{name:'Wind down'});await expect(sheet).toBeVisible();
  expect(await sheet.evaluate(el=>getComputedStyle(el).backgroundColor)).toBe('rgb(248, 250, 252)');
  const width=(await sheet.boundingBox())!.width;await page.waitForTimeout(300);expect((await sheet.boundingBox())!.width).toBeCloseTo(width,0);
  await dragSheet(page,sheet.locator('.media-comfort-handle'),-90);
  await expect.poll(async()=>Number(await sheet.locator('.media-comfort-handle').getAttribute('aria-valuenow'))).toBeGreaterThanOrEqual(100);
  await dragSheet(page,sheet.locator('.media-comfort-handle'),260);await expect(sheet).toBeHidden();
});

test('Radio equalizer is a stable native sheet and swipes closed',async({page,browserName})=>{
  const frame=await openPlayer(page,'radio');await frame.locator('#library-app .solid-sp-miniplayer').click();
  await frame.locator('html').evaluate(el=>el.setAttribute('data-color-scheme','light'));
  await frame.getByRole('button',{name:'Radio options',exact:true}).click();
  await frame.getByRole('dialog',{name:'Your Radio, your way'}).getByRole('button',{name:'Sound equalizer & audio quality'}).click();
  const sheet=frame.getByRole('dialog',{name:'Audio Quality & Equalizer',exact:true});await expect(sheet).toBeVisible();
  expect(await sheet.evaluate(el=>el.matches(':modal'))).toBe(true);
  const width=(await sheet.boundingBox())!.width;await page.waitForTimeout(350);expect((await sheet.boundingBox())!.width).toBeCloseTo(width,0);
  await sheet.locator('#eq-bass').fill('4');await expect(sheet.locator('#eq-bass')).toHaveValue('4');
  if(browserName==='chromium') {
    await dragSheet(page,sheet.locator('.media-sheet-handle'),125);
  } else {
    // CDP Input.dispatchTouchEvent is Chromium-only. WebKit verifies the
    // accessible close control; a native swipe still needs a real iPhone.
    await sheet.getByRole('button',{name:'Close audio settings'}).click();
  }
  await expect(sheet).toBeHidden();
  await expect(frame.locator('html')).not.toHaveClass(/radio-modal-open/);
});

for(const kind of ['radio','tv'] as const)test(`${kind} expanded recommendations require scrolling and glyph stays centered`,async({page})=>{
  const frame=kind==='tv'?await seededTv(page):await openPlayer(page,'radio');
  if(kind==='tv')await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
  else await frame.locator('#library-app .solid-sp-miniplayer').click();
  const positions=await frame.locator('body').evaluate((_,kind)=>{
    const first=document.querySelector(kind==='radio'?'.rnp-more':'.tm-now-more')!.getBoundingClientRect();
    const play=document.querySelector(kind==='radio'?'#sheet-play':'.tm-big-play .sg')!,button=play.closest('button')!;
    const a=play.getBoundingClientRect(),b=button.getBoundingClientRect();
    return {nextTop:first.top,height:innerHeight,dx:(a.left+a.width/2)-(b.left+b.width/2),dy:(a.top+a.height/2)-(b.top+b.height/2)};
  },kind);
  expect(positions.nextTop).toBeGreaterThanOrEqual(positions.height-1);
  expect(Math.abs(positions.dx)).toBeLessThanOrEqual(1);expect(Math.abs(positions.dy)).toBeLessThanOrEqual(1);
});

for(const kind of ['radio','tv'] as const)test(`${kind} mobile Now Playing scroll never opens compact mini controls`,async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=kind==='tv'?await seededTv(page):await openPlayer(page,'radio');
 if(kind==='tv')await frame.getByRole('button',{name:'Play Channel 02',exact:true}).first().click();
 else await frame.locator('#library-app .solid-sp-miniplayer').click();
 const surface=frame.locator(kind==='radio'?'#mobile-player-sheet':'#tv-now-playing');
 await expect(frame.getByRole('region',{name:kind==='radio'?'About this station':'About this channel'})).toBeAttached();
 const bar=frame.locator(kind==='radio'?'#radio-scroll-strip':'#tv-scroll-strip');
 for(const top of [900,0]){
   await surface.evaluate((el,value)=>{el.scrollTop=value;el.dispatchEvent(new Event('scroll'));},top);
   await expect(bar).toHaveAttribute('data-visible','false');
   await expect(bar).toBeHidden();
 }
 await expect(surface).toBeVisible();
});

test('TV playback shortcuts use native fullscreen and respect a focused search field',async({page})=>{
 const frame=await seededTv(page);await page.setViewportSize({width:1440,height:900});
 await frame.locator('body').evaluate(()=>{document.body.tabIndex=-1;document.body.focus();});
 await frame.locator('body').press('f');
 await expect.poll(()=>frame.locator('body').evaluate(()=>Boolean(document.fullscreenElement))).toBe(true);
 await frame.locator('body').press('f');
 await expect.poll(()=>frame.locator('body').evaluate(()=>Boolean(document.fullscreenElement))).toBe(false);
 await frame.locator('#video-player').evaluate((el:HTMLVideoElement)=>{el.volume=.5;el.muted=false;});
 await frame.locator('body').press('m');await expect.poll(()=>frame.locator('#video-player').evaluate((el:HTMLVideoElement)=>el.muted)).toBe(true);
 await frame.locator('body').press('ArrowUp');expect(await frame.locator('#video-player').evaluate((el:HTMLVideoElement)=>el.volume)).toBeCloseTo(.55);
 await frame.locator('body').evaluate(()=>{const input=document.createElement('input');input.id='shortcut-scope-test';input.type='search';input.style.cssText='position:fixed;inset:0 auto auto 0;z-index:10000';document.body.append(input);});
 const search=frame.locator('#shortcut-scope-test');await search.focus();await search.press('m');await expect(search).toHaveValue('m');
 expect(await frame.locator('#video-player').evaluate((el:HTMLVideoElement)=>el.muted)).toBe(true);
});

for(const kind of ['radio','tv'] as const)test(`${kind} pauses hidden catalogue requests and resumes without discarding loaded sources`,async({page})=>{
 const frame=await openPlayer(page,kind);
 const player=frame.locator('html');
 await player.evaluate((_html,kind)=>{
  const w=window as any;w.__catalogRequests=0;w.__catalogAborted=false;
  if(kind==='radio'){
   const seeds=MASTER_POOL.slice(0,2);
   radioCatalog?.pause();
   radioCatalog=w.SterlingRadioCatalog.create({seeds,sources:[{id:'slow',name:'Slow test source',url:'https://catalogue.fixture/list.json',kind:'json',enabled:true}],onUpdate:(value:any)=>{radioDirectorySnapshot=value;},fetcher:(_url:string,{signal}:{signal:AbortSignal})=>{
    if(++w.__catalogRequests>1)return Promise.resolve(new Response(JSON.stringify([{name:'Resumed test station',url_resolved:'https://stream.fixture/resumed.mp3'}])));
    return new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>{w.__catalogAborted=true;reject(new DOMException('paused','AbortError'));},{once:true}));
   }});void radioCatalog.load();
  }else{
   const original=window.fetch.bind(window);
   window.fetch=((url:any,options:any)=>{
    if(String(url)!=='https://catalogue.fixture/list.m3u')return original(url,options);
    if(++w.__catalogRequests>1)return Promise.resolve(new Response('#EXTM3U\n#EXTINF:-1 group-title="News",Resumed test channel\nhttps://stream.fixture/resumed.m3u8'));
    return new Promise((_resolve,reject)=>options.signal.addEventListener('abort',()=>{w.__catalogAborted=true;reject(new DOMException('paused','AbortError'));},{once:true}));
   }) as typeof fetch;
   sourceSyncController?.abort();isSyncingSources=false;Object.keys(sourceChannelCache).forEach(key=>delete sourceChannelCache[key]);
   iptvSources=[{id:'slow',name:'Slow test source',url:'https://catalogue.fixture/list.m3u',selected:true}];playlistFilterMode='selected';void syncAllActivePlaylists(false);
  }
 },kind);
 await expect.poll(()=>player.evaluate(()=>((window as any).__catalogRequests))).toBe(1);
 await page.locator('#player').evaluate((frame,kind)=>(frame as HTMLIFrameElement).contentWindow!.postMessage({type:`sterling.${kind}.activate`,active:false},'*'),kind);
 await expect.poll(()=>player.evaluate(()=>((window as any).__catalogAborted))).toBe(true);
 await expect.poll(()=>player.evaluate((_el,kind)=>kind==='radio'?radioCatalog.snapshot().loading:isSyncingSources,kind)).toBe(false);
 await page.locator('#player').evaluate((frame,kind)=>(frame as HTMLIFrameElement).contentWindow!.postMessage({type:`sterling.${kind}.activate`,active:true},'*'),kind);
 await expect.poll(()=>player.evaluate((_el,kind)=>kind==='radio'?radioCatalog.snapshot().stations.some((s:any)=>s.title==='Resumed test station'):allChannels.some((c:any)=>c.name==='Resumed test channel'),kind)).toBe(true);
 if(kind==='radio')expect(await player.evaluate(()=>radioCatalog.snapshot().stations.length)).toBe(3);
});

// Legacy migration: any saved appMode (retired skin ids included) opens the single Library skin.
for(const mode of ['library','ytmusic'])test(`Radio follows the TV watch layout from saved appMode ${mode} without losing queue playback`,async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  const frame=await openPlayer(page,'radio',{appMode:mode});
  await expect(frame.locator('#library-app')).toBeVisible();
  await expect(frame.locator('body')).toHaveClass(/mode-library/);
  await expect(frame.locator('.solid-sp-mob-nav button:visible')).toHaveCount(4);
  await page.setViewportSize({width:1440,height:900});
  await expect(frame.locator('#radio-watch-scene')).toBeVisible();
  const geometry=await frame.locator('#radio-watch-stage').evaluate(el=>{const r=el.getBoundingClientRect(),queue=document.querySelector('.radio-watch-queue')!.getBoundingClientRect(),nav=document.querySelector('.radio-desktop-chips')!.getBoundingClientRect(),browse=document.querySelector('#sp-recents-section')!.getBoundingClientRect();return {ratio:r.width/r.height,right:r.right,top:r.top,queueLeft:queue.left,navBottom:nav.bottom,browseTop:browse.top,height:innerHeight};});
  expect(geometry.ratio).toBeCloseTo(16/9,1);expect(geometry.queueLeft).toBeGreaterThan(geometry.right);expect(geometry.navBottom).toBeLessThanOrEqual(geometry.top);expect(geometry.browseTop).toBeGreaterThanOrEqual(geometry.height);
  const next=frame.locator('.radio-watch-queue .sd-queue .sd-row').first();await expect(next).toBeVisible();const title=await next.locator('strong').innerText();await next.click();await expect(frame.locator('#sp-np-title')).toHaveText(title);
  await frame.locator('[data-queue-kind="liked"]').click();await expect(frame.locator('.radio-queue-items')).toContainText('Save a station');
  await frame.locator('#sp-np-like').click();await expect(frame.locator('.radio-queue-items')).toContainText(title);
  for(const scheme of ['light','dark']){await frame.locator('html').evaluate((el,value)=>el.setAttribute('data-color-scheme',value),scheme);await expect(frame.locator('.radio-watch-transport')).not.toHaveCSS('background-color','rgb(237, 241, 246)');}
  expect(errors).toEqual([]);
});

test('Radio feature menu follows TV sizing, opens children in front and restores its height',async({page})=>{
  const frame=await openPlayer(page,'radio');await frame.locator('.solid-sp-miniplayer').click();
  await frame.getByRole('button',{name:'Radio options',exact:true}).click();
  const menu=frame.getByRole('dialog',{name:'Your Radio, your way'});await expect(menu).toBeVisible();
  expect(await menu.evaluate(el=>el.matches(':modal'))).toBe(true);
  const grip=menu.getByRole('slider',{name:'Menu height'});await grip.focus();await grip.press('End');await expect(grip).toHaveAttribute('aria-valuenow','100');
  await menu.getByRole('button',{name:'Default startup station'}).click();await expect(menu).toBeHidden();await expect(frame.locator('#startup-modal')).toBeVisible();expect(await frame.locator('#startup-modal').evaluate(el=>el.matches(':modal'))).toBe(true);
  await frame.locator('#startup-modal').press('Escape');await frame.getByRole('button',{name:'Radio options',exact:true}).click();await expect(grip).toHaveAttribute('aria-valuenow','100');
  await menu.getByRole('button',{name:'Close Radio features'}).click();await expect(menu).toBeHidden();
});

// These tests isolate the native HLS startup contract. A simulated iPhone
// can prove ordering, controls and recovery, not third-party codec support.
for(const blocked of [false,true])test(`iPhone native TV HLS ${blocked?'offers tap-to-retry when Safari blocks autoplay':'starts muted video before metadata and exposes sound'}`,async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'userAgent',{configurable:true,value:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'});
    Object.defineProperty(navigator,'userActivation',{configurable:true,value:{isActive:false}});
    const media=HTMLMediaElement.prototype,originalCanPlay=media.canPlayType,originalPlay=media.play;
    const originalLoad=media.load,originalPause=media.pause;
    const nativePaused=Object.getOwnPropertyDescriptor(media,'paused');
    const nativeSrc=Object.getOwnPropertyDescriptor(media,'src');
    if(!nativePaused?.get||!nativePaused.configurable||
       !nativeSrc?.get||!nativeSrc.set||!nativeSrc.configurable)
      throw new Error('Cannot simulate native media state');
    // An intentionally unresolved remote manifest must not be assigned to
    // the actual browser decoder: setting native video.src starts a separate
    // load/error lifecycle even when load() and play() are mocked. Preserve
    // the URL visible to the application without invoking that decoder.
    const sources=new WeakMap<HTMLMediaElement,string>();
    const lifecycle=(event:string)=>{
      ((window as any).__iphoneNativeLifecycle??=[]).push(event);
    };
    Object.defineProperty(media,'src',{
      configurable:true,
      get:function(this:HTMLMediaElement){
        return this.id==='video-player'?(sources.get(this)||''):nativeSrc.get!.call(this);
      },
      set:function(this:HTMLMediaElement,value:string){
        if(this.id==='video-player'){sources.set(this,String(value));lifecycle('src');return;}
        nativeSrc.set!.call(this,value);
      },
    });
    // Model the video-player's transitions; leave other media untouched.
    const playing=new WeakSet<HTMLMediaElement>();
    Object.defineProperty(media,'paused',{
      configurable:true,
      get:function(this:HTMLMediaElement){
        return this.id==='video-player'?!playing.has(this):nativePaused.get!.call(this);
      },
    });
    media.load=function(){
      if(this.id==='video-player'){lifecycle('load');playing.delete(this);return;}
      return originalLoad.call(this);
    };
    media.pause=function(){
      if(this.id==='video-player'){lifecycle('pause');playing.delete(this);return;}
      return originalPause.call(this);
    };
    media.canPlayType=function(type:string){return /mpegurl/i.test(type)?'maybe':originalCanPlay.call(this,type);};
    media.play=function(){
      if(this.id!=='video-player')return originalPlay.call(this);
      const record=window as any;
      lifecycle('play');
      (record.__iphoneNativeCalls??=[]).push({muted:this.muted,src:this.src,readyState:this.readyState,
        stageVisible:!document.getElementById('player-stage')?.inert&&document.body.classList.contains('tm-now-open')});
      if(record.__iphoneRejectPlayback){
        playing.delete(this);
        return Promise.reject(new DOMException('autoplay needs a tap','NotAllowedError'));
      }
      playing.add(this);
      // Successful HTMLMediaElement.play() also delivers the "playing" event.
      // Synthetic success is defined by the fulfilled play() promise and
      // WeakSet state. A transient detachment during the mobile stage move
      // must not arbitrarily suppress "playing" in this browser-free fixture:
      // the player code owns visibility checks and may reparent its video.
      const video=this;
      queueMicrotask(()=>{
        const active=playing.has(video);
        const rejected=Boolean((window as any).__iphoneRejectPlayback);
        lifecycle('play-microtask:'+String(active)+':'+String(rejected)+':'+String(video.isConnected));
        if(active&&!rejected){
          lifecycle('playing');
          video.dispatchEvent(new Event('playing'));
        }
      });
      return Promise.resolve();
    };
  });
  const frame=await openPlayer(page,'tv',{},true);
  // The host may expose the shell before it finishes the hydration handshake.
  // A later startup replay would overwrite the synthetic source and invalidate
  // its paused/unmute assertions. Wait for that handshake to finish.
  await expect.poll(()=>frame.locator('body').evaluate(()=>{
    const health=(window as any).SterlingStreamHealth;
    if(!health||typeof health.attach!=='function')return false;
    try{return Boolean((window as any).eval('didHydrate && tvActivated'));}
    catch{return false;}
  })).toBe(true);
  // Ensure the generated media utility stylesheet is present before testing
  // video controls. A hidden fallback iframe must never intercept a tap.
  await expect(frame.locator('#embed-fallback')).toBeHidden();
  // Force the exact previously failing case: a collapsed iPhone stage when a
  // new channel is selected. Its first play() must see the expanded stage.
  await frame.locator('#tv-now-playing [data-tm-action="collapse"]').click();
  await expect(frame.locator('#tv-now-playing')).toBeHidden();
  // Keep the synthetic manifest pending: only the native play request and
  // controls are under test, not a third-party decoder or network response.
  await page.route('https://stream-fixture.invalid/iphone-live.m3u8',()=>new Promise(()=>{}));
  // Locator.evaluate passes the element first and the supplied argument second.
  await frame.locator('body').evaluate((_,reject)=>{
    const w=window as any;
    w.__iphoneNativeCalls=[];
    w.__iphoneNativeLifecycle=[];
    w.__iphoneRejectPlayback=reject;
    w.eval(`playStream({url:'https://stream-fixture.invalid/iphone-live.m3u8',name:'iPhone HLS fixture',group:'News',lang:'English'},0)`);
  },blocked);
  expect(await frame.locator('body').evaluate(()=>(window as any).__iphoneRejectPlayback)).toBe(blocked);
  const calls=()=>frame.locator('body').evaluate(()=>(window as any).__iphoneNativeCalls as Array<{muted:boolean;src:string;readyState:number;stageVisible:boolean}>);
  await expect.poll(async()=> (await calls()).length).toBeGreaterThan(0);
  const first=(await calls())[0];
  expect(first.src).toContain('/iphone-live.m3u8');
  expect(first.muted).toBe(true);
  expect(first.readyState).toBe(0); // play requested without waiting for loadedmetadata
  expect(first.stageVisible).toBe(true); // source starts only after visible stage
  await expect(frame.locator('#tv-now-playing')).toBeVisible();
  if(blocked){
    const retry=frame.locator('#tv-mobile-play');
    await expect(retry).toBeVisible();
    // After two paint frames Safari should have had another muted play attempt
    // even when the first was blocked before the newly expanded stage painted.
    await expect.poll(async()=> (await calls()).length).toBeGreaterThan(1);
    await expect(frame.locator('#tv-ios-playback-state')).toContainText('iOS HLS diagnostic: ready=');
    const beforeTap=(await calls()).length;
    await frame.locator('body').evaluate(()=>{(window as any).__iphoneRejectPlayback=false;});
    await retry.click();
    await expect.poll(async()=> (await calls()).length).toBeGreaterThan(beforeTap);
    expect((await calls()).at(-1)?.muted).toBe(false);
    await expect(retry).toBeHidden();
  } else {
    const unmute=frame.locator('#mobile-unmute-pill');
    // The control must exist in the protected template and become visibly
    // actionable, not merely remain in a hidden/offscreen player stage.
    await expect(unmute).toHaveCount(1);
    try{
      await expect.poll(()=>unmute.evaluate(el=>el.classList.contains('hidden'))).toBe(false);
    }catch(error){
      // Diagnostic excludes URLs, account data and external stream content.
      const state=await frame.locator('#video-player').evaluate((node:HTMLVideoElement)=>{
        const pill=document.getElementById('mobile-unmute-pill');
        const play=document.getElementById('tv-mobile-play');
        const stage=document.getElementById('player-stage');
        return {
          muted:node.muted,paused:node.paused,readyState:node.readyState,
          sourcePresent:!!node.currentSrc||!!node.src,
          pillHidden:pill?.classList.contains('hidden'),
          pillDisplay:pill?getComputedStyle(pill).display:null,
          retryHidden:play?.classList.contains('hidden'),
          expanded:document.body.classList.contains('tm-now-open'),
          stageVisible:stage?stage.getBoundingClientRect().width>24:false,
        };
      });
      const attempts=(await calls()).map(({muted,readyState,stageVisible})=>({muted,readyState,stageVisible}));
      const lifecycle=await frame.locator('body').evaluate(()=>(window as any).__iphoneNativeLifecycle||[]);
      console.error('NATIVE_HLS_UI_EVIDENCE',JSON.stringify({state,attempts,lifecycle}));
      throw error;
    }
    await expect(unmute).toBeVisible();
    await unmute.click();
    await expect.poll(()=>frame.locator('#video-player').evaluate((video:HTMLVideoElement)=>video.muted)).toBe(false);
    await expect(unmute).toBeHidden();
  }
  // Both automatic success and tap recovery must complete synthetic playback;
  // counting play() calls alone also passes when the fixture rejects every call.
  await expect.poll(()=>frame.locator('#video-player').evaluate((video:HTMLVideoElement)=>video.paused)).toBe(false);
  const lifecycle=await frame.locator('body').evaluate(()=>(window as any).__iphoneNativeLifecycle as string[]);
  expect(lifecycle).toContain('playing');
  console.log('NATIVE_HLS_ACCEPTANCE',JSON.stringify({blocked,lifecycle,
    attempts:(await calls()).map(({muted,readyState,stageVisible})=>({muted,readyState,stageVisible}))}));
});

// iPhone uses native video presentation rather than Element.requestFullscreen().
// Simulated WebKit API events exercise the lifecycle; real-device activation
// and hardware decoder behavior require separate release acceptance.
test('TV native iPhone fullscreen restores inline controls after exit',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await openPlayer(page,'tv',{},true);
 const video=frame.locator('#video-player');
 const beforeControls=await video.evaluate(el=>(el as HTMLVideoElement).controls);
 await video.evaluate(el=>{
   const v=el as HTMLVideoElement & {
     webkitEnterFullscreen?:()=>void;webkitExitFullscreen?:()=>void;
     webkitDisplayingFullscreen?:boolean;webkitSupportsFullscreen?:boolean;
   };
   Object.defineProperty(document,'fullscreenEnabled',{configurable:true,value:false});
   Object.defineProperty(document,'webkitFullscreenEnabled',{configurable:true,value:false});
   Object.defineProperty(v,'readyState',{configurable:true,get:()=>4});
   Object.defineProperty(v,'webkitSupportsFullscreen',{configurable:true,value:true});
   Object.defineProperty(v,'webkitDisplayingFullscreen',{configurable:true,get:()=>v.dataset.nativeActive==='true'});
   v.webkitEnterFullscreen=()=>{
     v.dataset.nativeActive='true';
     v.dispatchEvent(new Event('webkitbeginfullscreen'));
   };
   v.webkitExitFullscreen=()=>{
     v.dataset.nativeActive='false';
     v.dispatchEvent(new Event('webkitendfullscreen'));
   };
 });
 await video.evaluate(()=>{(window as any).toggleFullscreenPlayer();});
 await expect(video).toHaveAttribute('data-native-active','true');
 expect(await video.evaluate(el=>(el as HTMLVideoElement).controls)).toBe(true);
 await video.evaluate(()=>{(window as any).toggleFullscreenPlayer();});
 await expect(video).toHaveAttribute('data-native-active','false');
 expect(await video.evaluate(el=>(el as HTMLVideoElement).controls)).toBe(beforeControls);
});

for(const kind of ['tv','radio'] as const){
 test(kind+' expanded player keeps close and transport reachable across iPhone sizes',async({page})=>{
   // Propagate an iPhone UA to the sandboxed media iframe so we exercise
   // data-media-ios rules on both Chromium and Linux WebKit simulators.
   await page.addInitScript(() => {
     Object.defineProperty(navigator,'userAgent',{configurable:true,get:()=>
       'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1'});
   });
   await page.setViewportSize({width:390,height:844});
   const frame=await openPlayer(page,kind,{},true);
   const selector=kind==='tv'?'#tv-now-playing':'#mobile-player-sheet.drawer-visible';
   const sheet=frame.locator(selector);
   await expect(frame.locator('html')).toHaveAttribute('data-media-ios','');
   const close=sheet.getByRole('button',{name:'Close Now Playing'});
   const play=kind==='tv'?sheet.locator('.tm-now-controls [data-tm-action=play]'):
     sheet.locator('.radio-np-controls [data-radio-click="56"]');
   for(const size of [
     {width:375,height:667},{width:390,height:844},
     {width:430,height:932},{width:844,height:390},{width:667,height:375}
   ]){
     await page.setViewportSize(size);
     await expect(sheet).toBeVisible();
     const geometry=await sheet.evaluate(el=>{
       const rect=el.getBoundingClientRect();
       return {width:rect.width,left:rect.left,client:document.documentElement.clientWidth,
         scrollWidth:el.scrollWidth,clientWidth:el.clientWidth};
     });
     expect(geometry.width).toBeLessThanOrEqual(geometry.client+2);
     expect(geometry.left).toBeGreaterThanOrEqual(-2);
     expect(geometry.scrollWidth).toBeLessThanOrEqual(geometry.clientWidth+3);
     await close.scrollIntoViewIfNeeded();
     await expect(close).toBeInViewport();
     await play.scrollIntoViewIfNeeded();
     await expect(play).toBeInViewport();
   }
 });
}


// The offline announcement previously captured touch over the top-left
// player close button (observed as a WebKit locator interception).
test('Radio offline banner does not block the expanded player close button',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const frame=await openPlayer(page,'radio',{},true);
 const sheet=frame.locator('#mobile-player-sheet.drawer-visible');
 await page.context().setOffline(true);
 await expect(frame.locator('.media-connection')).toBeVisible();
 await expect(frame.locator('.media-connection')).toHaveCSS('pointer-events','none');
 await expect(frame.locator('.media-connection button')).toHaveCSS('pointer-events','auto');
 await sheet.getByRole('button',{name:'Close Now Playing'}).click();
 await expect(frame.locator('#mobile-player-sheet')).toHaveClass(/drawer-hidden/);
 await frame.locator('.media-connection button').click();
 await expect(frame.locator('.media-connection')).toBeHidden();
});
