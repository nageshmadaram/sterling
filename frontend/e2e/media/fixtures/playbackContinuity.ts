import {readFileSync} from 'node:fs';
import {expect, type FrameLocator, type Page} from '@playwright/test';

type TrackedMedia = HTMLMediaElement & {__continuityEvents?: string[]};

/** Exercise the real player element with local, muted media and no broadcast. */
export async function startPlaybackContinuity(page:Page, frame:FrameLocator, kind:'radio'|'tv') {
  const clip=readFileSync(new URL('./continuity.webm',import.meta.url));
  // Register after the host fixture's blanket external-request rule.
  await page.route('**/__stellar_continuity.webm',route=>route.fulfill({
    contentType:'video/webm',headers:{'access-control-allow-origin':'*'},body:clip,
  }));
  const media=frame.locator(kind==='radio'?'#audio-engine':'#video-player');
  await media.evaluate(async node=>{
    const element=node as HTMLMediaElement;
    element.muted=true;
    element.src='/__stellar_continuity.webm';
    await element.play();
  });
  await expect.poll(()=>media.evaluate(node=>(node as HTMLMediaElement).currentTime)).toBeGreaterThan(.1);
  const initial=await media.evaluate(node=>{
    const element=node as TrackedMedia;
    const events:string[]=[];
    element.__continuityEvents=events;
    for(const name of ['loadstart','emptied','abort','pause','waiting','stalled'])
      element.addEventListener(name,()=>events.push(name));
    return {src:element.currentSrc,time:element.currentTime,volume:element.volume,muted:element.muted};
  });
  return async()=>{
    await expect.poll(()=>media.evaluate(node=>(node as HTMLMediaElement).currentTime)).toBeGreaterThan(initial.time);
    // A replaced node fails too: its continuity sentinel would be absent.
    expect(await media.evaluate(node=>{
      const element=node as TrackedMedia;
      return {src:element.currentSrc,paused:element.paused,volume:element.volume,
        muted:element.muted,events:element.__continuityEvents};
    })).toEqual({src:initial.src,paused:false,volume:initial.volume,muted:initial.muted,events:[]});
  };
}
