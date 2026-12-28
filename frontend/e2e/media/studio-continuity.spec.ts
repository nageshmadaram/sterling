import {test,expect} from '@playwright/test';
import {startPlaybackContinuity} from './fixtures/playbackContinuity';
for(const kind of ['tv','radio'])test(`${kind}: Studio retains protected engine node`,async({page},info)=>{
 await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 await page.route('**/__studio_host__',r=>r.fulfill({contentType:'text/html',body:`<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}iframe{width:100vw;height:100dvh;border:0}</style><iframe id="player" sandbox="allow-scripts allow-forms" src="/${kind}/index.html"></iframe><script>addEventListener('message',e=>{const f=document.querySelector('iframe');if(e.source===f.contentWindow&&e.origin==='null'&&e.data?.type==='sterling.${kind}.ready'){f.contentWindow.postMessage({type:'sterling.${kind}.hydrate',hostHeader:false,values:{},studio:{edition:'studio',tone:'dark',reducedMotion:true,revision:1}},'*');f.contentWindow.postMessage({type:'sterling.${kind}.ack'},'*');}})</script>`}));
 await page.goto('/__studio_host__');const frame=page.frameLocator('#player');await expect(frame.locator('body')).toHaveAttribute('data-edition','studio');
 await page.locator('#player').evaluate((el,kind)=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:`sterling.${kind}.edition`,studio:{edition:'studio',tone:'light',reducedMotion:true,revision:999,layoutWidth:0}},'*'),kind);
 await expect(frame.locator('body')).toHaveAttribute('data-tone','dark');
 const engine=frame.locator(kind==='tv'?'#video-player':'#audio-engine');await engine.evaluate(el=>{el.setAttribute('data-continuity','original');(el as HTMLMediaElement).volume=.37;});
 const verifyPlayback=await startPlaybackContinuity(page,frame,kind as 'tv'|'radio');
 for(let i=2;i<=21;i++)await page.locator('#player').evaluate((el,p)=>(el as HTMLIFrameElement).contentWindow!.postMessage({type:`sterling.${p.kind}.edition`,studio:{edition:p.i%2?'studio':'current',tone:'dark',reducedMotion:true,revision:p.i}},'*'),{kind,i});
 await expect(frame.locator('body')).toHaveAttribute('data-edition','studio');await expect(engine).toHaveAttribute('data-continuity','original');await verifyPlayback();await page.screenshot({path:info.outputPath(`${kind}-studio.png`)});
});
