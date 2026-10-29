/** Measure actual chooser clicks, frame retention and silent standby players. */
import fs from 'node:fs';import path from 'node:path';import{createRequire}from'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url)),{chromium,expect}=require('@playwright/test');
const publicMode=process.env.SWITCH_PUBLIC==='1';
const base=process.env.SWITCH_BASE||(publicMode?JSON.parse(fs.readFileSync('.runtime/stack/status.json')).app_url:'http://127.0.0.1:5195');
const sessions=JSON.parse(fs.readFileSync(publicMode?'/tmp/sterling-verification-session.json':'/tmp/sterling-health-browser-session.json'));
const before=process.env.SWITCH_BEFORE==='1',results=[];
const wav=Buffer.alloc(44+16000);wav.write('RIFF');wav.writeUInt32LE(wav.length-8,4);wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(8000,24);wav.writeUInt32LE(16000,28);wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(16000,40);for(let i=0;i<8000;i++)wav.writeInt16LE(Math.round(Math.sin(i*2*Math.PI*220/8000)*1000),44+i*2);
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome',args:['--autoplay-policy=no-user-gesture-required']});
try{for(const width of [393,1440]){
 const context=await browser.newContext({viewport:{width,height:width<900?844:900}});
 await context.addInitScript(t=>{if(window===top)sessionStorage.setItem('sterling.auth.access',t);},sessions.sterling.token);
 await context.route('**/*',route=>{const r=route.request(),url=new URL(r.url());if(url.pathname==='/__switch_sound.wav')return route.fulfill({contentType:'audio/wav',headers:{'access-control-allow-origin':'*'},body:wav});if(url.origin!==base)return route.abort();if(url.pathname.startsWith('/api/')&&!['GET','HEAD','OPTIONS'].includes(r.method())&&!/^\/api\/v1\/media\/(radio|tv)\/access$/.test(url.pathname)){if(url.pathname==='/api/v1/auth/preferences')return route.fulfill({json:{initialized:true,values:r.postDataJSON()?.values||{}}});return route.abort();}return route.continue();});
 const page=await context.newPage(),errors=[],documents=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/\/media\/(radio|tv)\/document/.test(r.url()))documents.push(new URL(r.url()).pathname);});
 await page.goto(base+'/radio',{waitUntil:'domcontentloaded'});await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:45000});
 const initialRadio=await page.getByTestId('sterling-radio-frame').elementHandle();
 if(!before){await expect(page.getByTestId('sterling-tv-workspace')).toHaveAttribute('aria-busy','false',{timeout:30000});
  const silent=await page.frameLocator('[data-testid=sterling-tv-frame]').locator('#video-player').evaluate(v=>({paused:v.paused,src:v.getAttribute('src')}));expect(silent.paused).toBe(true);expect(silent.src).toBeFalsy();
  await page.frameLocator('[data-testid=sterling-radio-frame]').locator('audio').first().evaluate(async(v,url)=>{v.src=url;v.loop=true;await v.play();},base+'/__switch_sound.wav');
  await expect.poll(()=>page.frameLocator('[data-testid=sterling-radio-frame]').locator('audio').first().evaluate(v=>!v.paused)).toBe(true);}
 const switches=[];
 for(const kind of ['tv','radio','tv','radio']){
  let choice;
  if(process.env.SWITCH_CYCLE==='1'){
   if(kind==='radio'){await page.getByRole('button',{name:'Switch workspace from Space',exact:true}).click();await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:45000});choice=page.getByRole('button',{name:'Switch workspace from Kite',exact:true});}
   else choice=page.getByRole('button',{name:'Switch workspace from Echo',exact:true});
  }else{await page.getByRole('button',{name:'Choose workspace',exact:true}).click();choice=page.getByRole('button',{name:kind==='tv'?'Open Space':'Open Echo',exact:true});}
  await page.evaluate(()=>{window.__fullMasks=0;window.__maskObserver?.disconnect();window.__maskObserver=new MutationObserver(()=>{if(document.documentElement.dataset.startup==='loading')window.__fullMasks++;});window.__maskObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-startup']});});
  const at=Date.now();await choice.click();
  await expect(page).toHaveURL(new RegExp('/'+kind));await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  await expect(page.getByTestId('sterling-'+kind+'-workspace')).toHaveAttribute('aria-busy','false');
  const readyMs=Date.now()-at;
  if(!before){expect(await page.getByTestId('sterling-'+(kind==='tv'?'radio':'tv')+'-workspace').evaluate(el=>el.closest('[inert]')!==null)).toBe(true);
   const other=page.frameLocator('[data-testid=sterling-'+(kind==='tv'?'radio':'tv')+'-frame]');
   const media=other.locator(kind==='tv'?'audio':'#video-player').first();await expect.poll(()=>media.evaluate(v=>v.paused)).toBe(true);
  }
  const fullMasks=await page.evaluate(()=>window.__fullMasks);if(!before)expect(fullMasks).toBe(0);switches.push({kind,ready_ms:readyMs,within_two_seconds:readyMs<=2000,full_page_masks:fullMasks});
  if(!before&&process.env.SWITCH_SCREENSHOTS==='1'&&switches.length<=2)await page.screenshot({path:'.runtime/startup-refinement/switch-'+kind+'-'+width+'.png'});
 }
 if(!before&&width<900){await page.evaluate(()=>history.back());await expect(page).toHaveURL(/\/radio/);await expect(page.getByTestId('sterling-radio-workspace')).toHaveAttribute('aria-busy','false');}
 let retained=null;if(!before){retained=await initialRadio.evaluate(el=>el.isConnected);expect(retained).toBe(true);expect(documents.length).toBe(2);}
 expect(errors).toEqual([]);results.push({width,switches,documents,retained,errors,overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)});
 await context.close();
}}finally{await browser.close();const output=path.resolve(process.env.SWITCH_OUTPUT||'.runtime/startup-refinement/workspace-switching.json');fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify({at:new Date().toISOString(),origin:base,trigger:process.env.SWITCH_CYCLE==='1'?'header cycle including Kite':'workspace chooser',scope:'Actual workspace control clicks after initial workspace ready. Public writes blocked except authenticated media admission; external streams blocked. Measures UI switch, not first audio/video frame or a physical phone.',before,results},null,2)+'\n');}console.log(JSON.stringify(results));
