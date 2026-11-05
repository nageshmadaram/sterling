import { expect, test, type Page } from '@playwright/test';
import {readFileSync} from 'node:fs';

/**
 * Real Space/Echo documents with a local, muted, generated media fixture.
 * External broadcasts, network recovery and audible output need separate QA.
 */
async function openPlayer(page: Page, kind: 'tv'|'radio') {
  await page.setViewportSize({width: 393, height: 844});
  await page.route('**/*', route => {
    const host = new URL(route.request().url()).hostname;
    return host === '127.0.0.1' || host === 'localhost' ? route.continue() : route.abort();
  });
  await page.route('**/__stellar_material_test_host__', route =>
    route.fulfill({
      contentType: 'text/html',
      body: `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
        <style>body{margin:0}iframe{border:0;width:100vw;height:100dvh}</style>
        <iframe id="player" src="/${kind}/index.html"
          sandbox="allow-scripts allow-forms" allow="autoplay; fullscreen" allowfullscreen></iframe>
        <script>
          const frame=document.getElementById('player');
          addEventListener('message',event=>{
            if(event.source!==frame.contentWindow||event.origin!=='null')return;
            if(event.data?.type==='sterling.${kind}.ready'){
              frame.contentWindow.postMessage({
                type:'sterling.${kind}.hydrate',hostHeader:false,
                values:${JSON.stringify(kind==='radio'
                  ? {omnicast_v11_config:JSON.stringify({bootBehavior:'quiet',activeCategory:'all',catalogSources:[]})}
                  : {streamos_theme_v14:'library'})}
              },'*');
              frame.contentWindow.postMessage({type:'sterling.${kind}.ack'},'*');
            }
          });
        </script>`,
    })
  );
  await page.goto('/__stellar_material_test_host__');
  const frame = page.frameLocator('#player');
  await expect(frame.locator(kind === 'radio'
    ? 'html[data-radio-ready="true"] #sp-mchip-all'
    : '#tv-mobile-shell')).toBeVisible();
  return frame;
}

for (const kind of ['radio','tv'] as const) {
  test(`${kind}: Stellar material variants affect shell only and restore on exit`, async ({page}) => {
    const clip=readFileSync(new URL('./fixtures/continuity.webm',import.meta.url));
    const frame = await openPlayer(page, kind);
    await page.route('**/__stellar_continuity.webm',route=>route.fulfill({
      contentType:'video/webm',headers:{'access-control-allow-origin':'*'},body:clip,
    }));
    // The TV Now Playing overlay starts hidden; requiring it to be visible
    // would reject a healthy startup. Check the persistent player workspace
    // and presence (not forced visibility) of optional overlay controls.
    const player = frame.locator(kind === 'radio' ? '#library-app' : '#app-workspace');
    await expect(player).toBeVisible();
    if (kind === 'radio') {
      await expect(frame.locator('#mobile-player-sheet')).toHaveCount(1);
      await expect(frame.locator('#audio-engine')).toHaveCount(1);
    } else {
      await expect(frame.locator('#tv-now-playing')).toHaveCount(1);
      await expect(frame.locator('#video-player')).toHaveCount(1);
    }
    const media=frame.locator(kind==='radio'?'#audio-engine':'#video-player');
    await media.evaluate(async (element:HTMLMediaElement)=>{
      element.muted=true;
      element.src='/__stellar_continuity.webm';
      await element.play();
    });
    await expect.poll(()=>media.evaluate((element:HTMLMediaElement)=>element.currentTime)).toBeGreaterThan(.1);
    const initial=await media.evaluate((element:HTMLMediaElement)=>{
      const events:string[]=[];
      (element as any).__stellarContinuity=events;
      for(const name of ['loadstart','emptied','abort','pause','waiting','stalled'])
        element.addEventListener(name,()=>events.push(name));
      return {src:element.currentSrc,time:element.currentTime};
    });
    for (const material of [
      {
        preset:'stellar', scheme:'light', canvas:'#f7f5f1', surface:'#fffefa',
        text:'#201a16', border:'#d6ccc0', muted:'#655d55',
        bodyColor:'rgb(247, 245, 241)',
      },
      {
        preset:'stellar-dark', scheme:'dark', canvas:'#0c0c0d', surface:'#1c1b1d',
        text:'#f4f2ef', border:'#484144', muted:'#aaa098',
        bodyColor:'rgb(12, 12, 13)',
      },
    ] as const) {
      await page.evaluate(({kind, material}) => {
        const iframe = document.querySelector<HTMLIFrameElement>('#player');
        if (!iframe?.contentWindow) throw new Error('Media sandbox not mounted');
        iframe.contentWindow.postMessage({
          type:`sterling.${kind}.command`,action:'appearance',value:material.scheme,
        }, '*');
        iframe.contentWindow.postMessage({
          type:'sterling.media.material',preset:material.preset,
          tokens:{
            'sm-bg':material.canvas,
            'sm-surface':material.surface,
            'sm-text':material.text,
            'sm-border':material.border,
            'text-muted':material.muted,
          },
          font:'system-ui, sans-serif',radius:10,
        }, '*');
      }, {kind, material});
      await expect(frame.locator('html')).toHaveAttribute('data-color-scheme',material.scheme);
      await expect(frame.locator('html')).toHaveAttribute('data-material',material.preset);
      await expect(frame.locator('body')).toHaveCSS('background-color',material.bodyColor);
      await expect.poll(() => frame.locator('html').evaluate(root =>
        root.style.getPropertyValue('--sm-bg').trim()
      )).toBe(material.canvas);
      // Assert a real current player subtree receives the material, not
      // merely a data-material attribute on the parent iframe.
      if (kind === 'radio') {
        await expect(frame.locator('#library-app')).toHaveCSS('background-color',material.bodyColor);
        await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('background-color',material.bodyColor);
        await expect(frame.locator('#library-app main.sp-canvas-bg')).toHaveCSS('background-image','none');
        // The direct Library desktop header is intentionally "hidden lg:flex"
        // at this 393px test viewport. Verify it remains mounted, but never
        // require a desktop-only header to be visible on a phone.
        await expect(frame.locator('#library-app > header.hidden')).toHaveCount(1);
      } else {
        await expect(frame.locator('#app-workspace #main-scroll')).toHaveCSS('background-color',material.bodyColor);
        // The video element and watch stage retain their ownership and original
        // playback/fullscreen interfaces while the surrounding canvas changes.
        await expect(frame.locator('#video-player')).toHaveCount(1);
      }
      // Material changes are presentation messages, not navigation or playback.
      await expect(player).toBeVisible();
      await expect.poll(()=>media.evaluate((element:HTMLMediaElement)=>element.currentTime)).toBeGreaterThan(initial.time);
      expect(await media.evaluate((element:HTMLMediaElement)=>({
        src:element.currentSrc,paused:element.paused,
        // A remounted media node also fails: the sentinel would be absent.
        events:(element as any).__stellarContinuity,
      }))).toEqual({src:initial.src,paused:false,events:[]});
    }
    // A malformed CSS value must not inject a background URL or partially
    // replace a previously valid player material.
    await page.evaluate(() => {
      document.querySelector<HTMLIFrameElement>('#player')?.contentWindow?.postMessage({
        type:'sterling.media.material',preset:'stellar-dark',
        tokens:{
          'sm-bg':'url(https://invalid.example/stolen.png)',
          'sm-surface':'#1c1b1d',
          'sm-text':'#f4f2ef',
          'sm-border':'#484144',
          'text-muted':'#aaa098',
        },
      }, '*');
    });
    await expect(frame.locator('html')).toHaveAttribute('data-material','stellar-dark');
    await expect.poll(() => frame.locator('html').evaluate(root =>
      root.style.getPropertyValue('--sm-bg').trim()
    )).toBe('#0c0c0d');
    await page.evaluate(() => {
      document.querySelector<HTMLIFrameElement>('#player')?.contentWindow?.postMessage({
        type:'sterling.media.material',preset:'default',tokens:{},
      }, '*');
    });
    await expect.poll(() => frame.locator('html').evaluate(root =>
      root.getAttribute('data-material')
    )).toBeNull();
    await expect.poll(() => frame.locator('html').evaluate(root =>
      root.style.getPropertyValue('--sm-bg').trim()
    )).toBe('');
    await expect(player).toBeVisible();
    expect(await media.evaluate((element:HTMLMediaElement)=>({paused:element.paused,events:(element as any).__stellarContinuity})))
      .toEqual({paused:false,events:[]});
  });
}
