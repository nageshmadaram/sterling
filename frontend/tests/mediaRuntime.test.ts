describe('Radio and TV search tolerance and settings routing',()=>{
  it('finds radio channels across omitted spaces and one-letter typos',()=>{
    const {w,errors}=boot('radio');
    const pool=[{id:'rainbow-audit',title:'FM Rainbow Hyderabad',subtitle:'India · Telugu Urdu',category:'telugu'}];
    (w as any).__searchAuditPool=pool;
    expect(w.eval('getRadioSearchMatches(window.__searchAuditPool,"fmrainbow",8).length')).toBe(1);
    expect(w.eval('getRadioSearchMatches(window.__searchAuditPool,"fmrainbo",8).length')).toBe(1);
    expect(w.eval('getRadioSearchMatches(window.__searchAuditPool,"rainbo",8).length')).toBe(1);
    expect(w.eval('getRadioSearchMatches(window.__searchAuditPool,"fmrainbo").length')).toBe(1);
    expect(errors).toEqual([]);
  });
  it('finds TV channels without whitespace and with a bounded typo',()=>{
    const {w,errors}=boot('tv');
    expect(w.eval('getRankedSearchMatches("redbull",8).length')).toBeGreaterThan(0);
    expect(w.eval('getRankedSearchMatches("red bulll",8).length')).toBeGreaterThan(0);
    expect(w.eval('getRankedSearchMatches("redbullu",8).length')).toBeGreaterThan(0);
    expect(errors).toEqual([]);
  });
  it('uses CSP-safe delegated Radio options for both header and expanded player',()=>{
    const {w,errors}=boot('radio');
    // Real radio control delegation is installed by the media template.
    // Stubbing only the Extras open adapter isolates the click routing.
    w.eval("radioExtras={open(){window.__radioOptionsOpened=(window.__radioOptionsOpened||0)+1}}");
    const expanded=w.document.querySelector('#mobile-player-sheet [aria-label="Radio options"]') as HTMLButtonElement;
    const header=w.document.getElementById('radio-extras-btn') as HTMLButtonElement;
    expect(expanded).not.toBeNull();
    expect(expanded.getAttribute('data-radio-click')).toBe('82');
    expect(expanded.hasAttribute('onclick')).toBe(false);
    expect(header.getAttribute('data-radio-click')).toBe('82');
    expanded.click();header.click();
    expect((w as any).__radioOptionsOpened).toBe(2);
    expect(errors).toEqual([]);
  });
  it('keeps radio startup and equalizer settings mutually exclusive',()=>{
    const {w,errors}=boot('radio');
    (w as any).openStartupModal();
    expect((w.document.getElementById('startup-modal') as HTMLDialogElement).open).toBe(true);
    (w as any).openDspModal();
    expect((w.document.getElementById('startup-modal') as HTMLDialogElement).open).toBe(false);
    expect((w.document.getElementById('audio-dsp-modal') as HTMLDialogElement).open).toBe(true);
    (w as any).openStartupModal();
    expect((w.document.getElementById('audio-dsp-modal') as HTMLDialogElement).open).toBe(false);
    expect(errors).toEqual([]);
  });
});

import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {Script} from 'node:vm';
import {JSDOM,VirtualConsole} from 'jsdom';
import {afterEach,describe,expect,it} from 'vitest';

const opened:JSDOM[]=[];
afterEach(()=>{opened.splice(0).forEach(dom=>dom.window.close());});
function boot(kind:'tv'|'radio') {
  const html=readFileSync(resolve(process.cwd(),`../backend/app/media_templates/${kind}.html`),'utf8');
  const errors:string[]=[];
  const virtualConsole=new VirtualConsole();virtualConsole.on('jsdomError',error=>errors.push(error.message));
  const dom=new JSDOM(html,{url:`https://sterling.example/${kind}/index.html`,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole});opened.push(dom);
  const w=dom.window;const pending:FrameRequestCallback[]=[];
  Object.defineProperty(w,'parent',{value:{postMessage(){}}});
  Object.defineProperty(w,'innerWidth',{value:390});Object.defineProperty(w,'innerHeight',{value:844});
  w.matchMedia=(()=>({matches:true,addEventListener(){},removeEventListener(){}})) as any;
  w.requestAnimationFrame=callback=>{pending.push(callback);return pending.length;};
  w.HTMLElement.prototype.scrollTo=()=>{};w.HTMLElement.prototype.scrollIntoView=()=>{};
  w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
  w.HTMLMediaElement.prototype.load=()=>{};w.HTMLMediaElement.prototype.pause=()=>{};w.HTMLMediaElement.prototype.play=()=>Promise.resolve();
  w.HTMLCanvasElement.prototype.getContext=(()=>new Proxy({createLinearGradient:()=>({addColorStop(){}}),measureText:()=>({width:30})},{get:(target,key)=>key in target?(target as any)[key]:()=>{}})) as any;
  w.HTMLCanvasElement.prototype.toDataURL=()=> 'data:image/png;base64,iVBORw0KGgo=';
  w.fetch=(async()=>({ok:true,text:async()=> '#EXTM3U',json:async()=>[]})) as any;
  w.addEventListener('error',event=>errors.push(event.message));
  for(const file of kind==='radio'?['extras.js','radio-sources.js','radio-bands.js','radio-catalog.js','radio-directory.js','sheet-swipe.js','stream-health.js','keyboard.js']:['extras.js','sheet-swipe.js','stream-health.js','keyboard.js'])new Script(readFileSync(resolve(process.cwd(),'media',file),'utf8')).runInContext(dom.getInternalVMContext());
  for(const script of [...w.document.querySelectorAll('script:not([src])')]) {
    // Direct-navigation redirect is deliberately excluded from an embedded-frame boot.
    if(script.textContent?.includes('window.top === window.self'))continue;
    try{new Script(script.textContent||'').runInContext(dom.getInternalVMContext());}catch(error){errors.push(String(error));}
  }
  for(const element of [...w.document.querySelectorAll('*')]){for(const attribute of [...element.attributes]){if(/^on[a-z]+$/.test(attribute.name))(element as any)[attribute.name]=new w.Function('event',attribute.value);}}
  Object.defineProperty(w.document,'readyState',{value:'complete',configurable:true});
  w.dispatchEvent(new w.Event('DOMContentLoaded'));
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:`sterling.${kind}.hydrate`,hostHeader:true,values:kind==='radio'?{omnicast_v11_config:JSON.stringify({catalogSources:[],bootBehavior:'quiet'})}:{}}}));
  const flush=()=>{pending.splice(0).forEach(callback=>callback(0));};flush();
  return {w,errors,flush};
}

describe('Actual sandboxed media documents on mobile',()=>{
  it('boots TV with a matching engine and makes theme, channel, and search controls actionable',()=>{
    const {w,errors,flush}=boot('tv');
    expect(errors).toEqual([]);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'theme',value:'spotify'}}));flush();
    expect(w.document.body.classList.contains('theme-spotify')).toBe(true);
    const card=w.document.querySelector('.tm-quick [data-tm-channel]') as HTMLButtonElement;expect(card).not.toBeNull();
    const touch=(type:string,y:number)=>{const event=new w.Event(type,{bubbles:true,cancelable:true});Object.defineProperty(event,'touches',{value:[{clientX:30,clientY:y}]});Object.defineProperty(event,'changedTouches',{value:[{clientX:30,clientY:y}]});card.dispatchEvent(event);return event;};
    touch('touchstart',100);expect(touch('touchmove',106).defaultPrevented).toBe(false);touch('touchend',106);
    card.click();flush();
    expect(w.document.body.classList.contains('tm-now-open')).toBe(true);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'search',value:'Red Bull'}}));flush();
    expect(w.document.body.classList.contains('tm-catalog-view')).toBe(true);
    expect(w.document.querySelector('#yt-studio-grid')?.textContent).toContain('Red Bull');
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'theme',value:'youtube'}}));flush();
    (w.document.querySelector('#yt-studio-grid .channel-grid-card h4') as HTMLElement).click();flush();
    expect(w.document.getElementById('active-title')?.textContent).toBe('Red Bull TV Global Sports');
    expect((w.document.getElementById('search-input') as HTMLInputElement)?.value).toBe('');
    expect((w.document.getElementById('tm-search-input') as HTMLInputElement)?.value).toBe('');
    expect(w.document.body.classList.contains('tm-watch-view')).toBe(true);
    expect(errors).toEqual([]);
  });
  it('separates Radio home discovery, categories and the dedicated SW player',()=>{
    const {w,errors}=boot('radio');
    expect(w.document.documentElement.dataset.radioCategory).toBe('all');
    expect(w.document.getElementById('sp-collections')?.textContent).toContain('Shortwave & AM');
    (w.document.getElementById('sp-mchip-te') as HTMLElement).click();
    expect(w.document.documentElement.dataset.radioCategory).toBe('telugu');
    expect(w.document.getElementById('sp-grid-heading')?.textContent).toContain('Telugu');
    expect(w.eval('catalogItems.every(ch=>ch.category=== "telugu")')).toBe(true);
    (w.document.getElementById('sp-mchip-all') as HTMLElement).click();
    expect(w.document.documentElement.dataset.radioCategory).toBe('all');
    (w as any).openMobileTuner();
    const panel=w.document.getElementById('sw-player-window')!;
    expect(panel.getAttribute('role')).toBe('dialog');
    expect(panel.querySelectorAll('.sw-player-presets button').length).toBeGreaterThan(0);
    (panel.querySelector('.sw-player-presets button') as HTMLButtonElement).click();
    expect(panel.querySelector('.sw-player-title')?.textContent).not.toBe('');
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.command',action:'minimize'}}));
    expect(panel.classList.contains('hidden')).toBe(true);
    expect(errors).toEqual([]);
  });
  it.each(['radio','tv'] as const)('publishes and selects real %s search suggestions',kind=>{
    const {w,errors,flush}=boot(kind);
    const received:any[]=[];w.parent.postMessage=(message:any)=>received.push(message);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:`sterling.${kind}.command`,action:'suggest',requestId:'audit-request-1',value:kind==='tv'?'Red Bull':'BBC'}}));
    const payload=received.find(message=>message.type===`sterling.${kind}.suggestions`);
    expect(payload.requestId).toBe('audit-request-1');
    expect(payload.items.length).toBeGreaterThan(0);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:`sterling.${kind}.command`,action:'select-suggestion',value:payload.items[0].id}}));flush();
    expect(w.document.getElementById(kind==='tv'?'active-title':'sheet-title')?.textContent).toContain(kind==='tv'?'Red Bull':'BBC');
    expect(errors).toEqual([]);
  });
  it('never mutes on its own when the browser blocks autoplay; it asks for a tap',async()=>{
    const {w}=boot('tv');
    await new Promise(resolve=>setTimeout(resolve,0));
    const video=w.document.getElementById('video-player') as HTMLVideoElement;
    w.eval('preferredTvMuted=false');
    w.HTMLMediaElement.prototype.play=()=>Promise.reject(new w.DOMException('Gesture required','NotAllowedError'));
    w.eval('safeAutoplayVideo(document.getElementById("video-player"))');
    await new Promise(resolve=>setTimeout(resolve,0));
    expect(video.muted).toBe(false);
    expect(w.eval('preferredTvMuted')).toBe(false);
    // A visible action explains the gesture requirement while retaining sound.
    expect(w.document.getElementById('tv-mobile-play')?.classList.contains('hidden')).toBe(false);
    expect(w.document.getElementById('tv-mobile-play')?.textContent).toBe('Tap to play live TV');
    w.HTMLMediaElement.prototype.play=()=>Promise.resolve();
    w.eval('resumeTvPlayback()');await Promise.resolve();
    expect(video.muted).toBe(false);
    w.eval('toggleMuteAudio()');
    expect(w.eval('preferredTvMuted')).toBe(true);
  });
  it('finds TV channels with punctuation-insensitive multiword queries',()=>{
    const {w}=boot('tv');
    expect(w.eval('getRankedSearchMatches("red-bull").length')).toBeGreaterThan(0);
  });
  it('boots Radio and responds to category and player-sheet taps',async()=>{
    const {w,errors}=boot('radio');
    (w.document.querySelector('#sp-mchip-te') as HTMLButtonElement).click();
    expect(w.document.querySelector('#sp-grid-heading')?.textContent).toContain('Telugu');
    // Station cards are inserted after boot; they must work without compiling
    // inline attributes (as on a proxy with script-src-attr 'none').
    const station=w.document.querySelector('#sp-grid [data-radio-click]') || w.document.querySelector('[data-radio-arg]');
    expect(station).not.toBeNull();
    (station as HTMLElement).click();
    expect(w.document.getElementById('sheet-title')?.textContent).not.toBe('Select a Station');
    const mini=w.document.querySelector('#spotify-app .solid-sp-miniplayer') as HTMLElement;mini.click();
    const sheet=w.document.getElementById('mobile-player-sheet')!;
    expect(sheet.classList.contains('drawer-visible')).toBe(true);
    const touch=(target:Element,type:string,y:number)=>{const event=new w.Event(type,{bubbles:true});Object.defineProperty(event,'touches',{value:[{clientX:20,clientY:y}]});Object.defineProperty(event,'changedTouches',{value:[{clientX:20,clientY:y}]});target.dispatchEvent(event);};
    const volume=w.document.getElementById('sheet-range')!;touch(volume,'touchstart',0);touch(volume,'touchend',180);
    expect(sheet.classList.contains('drawer-visible')).toBe(true);
    // Full-screen Radio never minimizes on swipe-down (media/sheet-swipe.js);
    // only its explicit close/minimize controls dismiss it.
    const handle=sheet.querySelector('.radio-playing-context')!;touch(handle,'touchstart',0);
    for(const y of [20,60,120,180])touch(handle,'touchmove',y);touch(handle,'touchend',180);
    await new Promise(resolve=>setTimeout(resolve,250));
    expect(sheet.classList.contains('drawer-visible')).toBe(true);
    expect(sheet.classList.contains('drawer-hidden')).toBe(false);
    expect(errors).toEqual([]);
  });
  it('renders local Radio search immediately and ignores stale network results',async()=>{
    const {w,errors}=boot('radio');
    let release:(value:unknown)=>void=()=>{};
    w.fetch=((url:string)=>url.includes('/byname/bbc')?new Promise(resolve=>{release=resolve;}):Promise.resolve({ok:true,json:async()=>[]})) as any;
    const old=(w as any).runOmniSearch('BBC');
    expect(w.document.querySelector('#sp-cards-grid')?.textContent).toContain('BBC');
    await (w as any).runOmniSearch('Telugu');
    release({ok:true,json:async()=>[{name:'Stale BBC result',url_resolved:'https://old.example/live.mp3',stationuuid:'old'}]});
    await old;
    expect(w.document.querySelector('#sp-grid-heading')?.textContent).toContain('Telugu');
    expect(w.document.querySelector('#sp-cards-grid')?.textContent).not.toContain('Stale BBC result');
    (w as any).onSearchInput('');
    expect(w.document.documentElement.classList.contains('radio-searching')).toBe(false);
    expect(w.document.querySelector('#sp-grid-heading')?.textContent).toContain('Explore all');
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.command',action:'theme',value:'youtube'}}));
    expect(w.document.body.classList.contains('mode-ytmusic')).toBe(true);
    expect(errors).toEqual([]);
  });

  it('closes TV full-player on host Back without ending playback',()=>{
    const {w,errors,flush}=boot('tv');
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'theme',value:'spotify'}}));flush();
    const channel=w.document.querySelector('.tm-quick [data-tm-channel]') as HTMLButtonElement;
    channel.click();flush();
    expect(w.document.body.classList.contains('tm-now-open')).toBe(true);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'collapse'}}));flush();
    expect(w.document.body.classList.contains('tm-now-open')).toBe(false);
    expect(w.document.getElementById('video-player')).toBeTruthy();
    expect(w.document.body.classList.contains('tm-catalog-view')).toBe(false);
    expect(errors).toEqual([]);
  });

  it('keeps Radio mobile settings interactive and minimizes on host Back',()=>{
    const {w,errors}=boot('radio');
    (w.document.querySelector('#spotify-app .solid-sp-miniplayer') as HTMLElement).click();
    const sheet=w.document.getElementById('mobile-player-sheet')!;
    expect(sheet.classList.contains('drawer-visible')).toBe(true);
    (sheet.querySelector('[data-radio-click="82"]') as HTMLElement).click();
    ([...w.document.querySelectorAll('.mx-settings button')].find(button=>button.textContent?.startsWith('Equalizer')) as HTMLElement).click();
    expect((w.document.getElementById('audio-dsp-modal') as HTMLDialogElement).open).toBe(true);
    expect(w.document.documentElement.classList.contains('radio-modal-open')).toBe(true);
    (w.document.querySelector('#dsp-flat') as HTMLElement).click();
    (w.document.querySelector('#audio-dsp-modal [data-radio-click="9"]') as HTMLElement).click();
    expect(w.document.documentElement.classList.contains('radio-modal-open')).toBe(false);
    w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.command',action:'minimize'}}));
    expect(sheet.classList.contains('drawer-hidden')).toBe(true);
    // Tuning belongs in Home, not the full-screen now-playing sheet.
    // A tap on the Home tuner must open the drawer without reopening playback.
    expect(sheet.querySelector('[data-radio-click="74"]')).toBeNull();
    const homeTuner=w.document.querySelector('#sw-tuner-deck [data-radio-click="74"]') as HTMLElement | null;
    expect(homeTuner).not.toBeNull();
    homeTuner!.click();
    expect(w.document.getElementById('sw-player-window')?.classList.contains('hidden')).toBe(false);
    expect(w.document.getElementById('sw-player-window')?.getAttribute('aria-label')).toBe('Shortwave and AM player');
    expect(sheet.classList.contains('drawer-hidden')).toBe(true);
    expect(errors).toEqual([]);
  });

});

describe('Media audit regressions',()=>{
 it('Radio artwork retains station identity through song updates and station switches',()=>{
  const {w,errors}=boot('radio');
  const label=(id:string)=>w.document.getElementById(id)!.textContent;
  w.eval(`startPlayback({id:'fm-caption',title:'FM Rainbow Hyderabad',subtitle:'101.9 FM · Telugu Hits',kind:'radio',streamUrl:'https://fixture.test/radio.mp3',backupUrls:[]})`);
  expect(label('sheet-art-name')).toBe('FM Rainbow Hyderabad');
  expect(label('sheet-art-frequency')).toBe('101.9 FM');
  w.document.getElementById('sheet-sub')!.textContent='Artist · Current song';
  w.eval('syncPlayerUI()');
  expect(label('sheet-art-frequency')).toBe('101.9 FM');
  w.eval(`startPlayback({id:'web-caption',title:'Internet station',subtitle:'Telugu · India',kind:'radio',streamUrl:'https://fixture.test/web.mp3',backupUrls:[]})`);
  expect(label('sheet-art-name')).toBe('Internet station');
  expect(label('sheet-art-frequency')).toBe('Internet radio');
  expect(errors).toEqual([]);
 });

 it('Radio next and previous follow the active direct selection instead of an old index',()=>{
  const {w,errors}=boot('radio');
  w.eval(`catalogItems=[0,1,2].map(i=>({id:'audit'+i,title:'Audit '+i,subtitle:'Radio',kind:'radio',streamUrl:'https://fixture.test/'+i+'.mp3',backupUrls:[]}));activeIndex=0;startPlayback(catalogItems[1]);playNextChannel();`);
  expect(w.eval('activeStream.id')).toBe('audit2');w.eval('playPrevChannel()');expect(w.eval('activeStream.id')).toBe('audit1');
  expect(errors).toEqual([]);
 });
 it('Radio does not restart from a late manifest after the sleep timer pauses it',()=>{
  const {w}=boot('radio');let attempts=0;
  w.HTMLMediaElement.prototype.play=()=>{attempts++;return Promise.resolve();};
  w.eval(`window.Hls=class {static Events={MANIFEST_PARSED:'manifest',ERROR:'error'};static isSupported(){return true;}constructor(){window.auditHls=this;this.handlers={};}on(name,callback){this.handlers[name]=callback;}loadSource(){}attachMedia(){}destroy(){}};startPlayback({id:'audit',title:'Audit',kind:'radio',streamUrl:'https://fixture.test/live.m3u8',backupUrls:[]});`);
  w.dispatchEvent(new w.Event('sterling-media-sleep'));w.eval(`auditHls.handlers.manifest()`);
  expect(attempts).toBe(0);expect(w.eval('userPaused')).toBe(true);
 });
 it('TV does not retry muted autoplay after a paused pending play promise fails',async()=>{
  const {w}=boot('tv');let attempts=0,rejectPlay:(reason:Error)=>void=()=>{};
  w.HTMLMediaElement.prototype.play=()=>{attempts++;return new Promise<void>((_resolve,reject)=>{rejectPlay=reject;});};
  w.eval(`safeAutoplayVideo(document.getElementById('video-player'))`);
  w.dispatchEvent(new w.Event('sterling-media-sleep'));rejectPlay(new Error('aborted'));
  await Promise.resolve();await Promise.resolve();
  expect(attempts).toBe(1);expect(w.eval('tvUserPaused')).toBe(true);
 });
 it('Radio tolerates malformed station lists and counters from saved preferences',()=>{
  const {w,errors}=boot('radio');
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.hydrate',values:{omnicast_v11_recents:'[null,5,{}]',omnicast_v11_liked:'[null,"bad"]',omnicast_v11_counts:'{"bad":null}',omnicast_v11_config:'{"volume":"bad","muted":[],"activeCategory":null}'}}}));
  expect(w.eval('recentsList.length+likedStations.length')).toBe(0);expect(w.eval('appConfig.volume')).toBe(0.85);expect(errors).toEqual([]);
 });
});

it('Radio discards stale podcast responses and exposes a retry on feed failure',async()=>{
 const {w,errors}=boot('radio');const pending:Array<(data:any)=>void>=[];
 w.fetch=(()=>new Promise(resolve=>pending.push(data=>resolve({ok:true,json:async()=>data})))) as any;
 const first=(w as any).openPodcastShow({id:'a',title:'First',feedUrl:'https://fixture.test/a.xml'});
 const second=(w as any).openPodcastShow({id:'b',title:'Second',feedUrl:'https://fixture.test/b.xml'});
 pending[1]({status:'ok',items:[{title:'Second episode',enclosure:{link:'https://fixture.test/b.mp3'}}]});await second;
 pending[0]({status:'ok',items:[{title:'Stale episode',enclosure:{link:'https://fixture.test/a.mp3'}}]});await first;
 expect(w.eval('episodeList[0].title')).toBe('Second episode');
 w.eval(`episodeList.push({id:'next',title:'Next episode',kind:'podcast_episode',streamUrl:'https://fixture.test/next.mp3'});playNextChannel();`);
 expect(w.eval('activeStream.id')).toBe('next');
 w.fetch=(async()=>{throw Error('offline');}) as any;
 await (w as any).openPodcastShow({id:'c',title:'Failed',feedUrl:'https://fixture.test/c.xml'});
 expect(w.document.getElementById('sp-pod-episodes')?.textContent).toContain('Retry episodes');expect(errors).toEqual([]);
});
it('TV reports clipboard failure instead of claiming a successful share',async()=>{
 const {w}=boot('tv');Object.defineProperty(w.navigator,'clipboard',{value:{writeText:()=>Promise.reject(Error('denied'))},configurable:true});
 await (w as any).copyStreamShareLink();expect(w.document.getElementById('toast')?.textContent).toContain('Clipboard unavailable');
});

it('TV sleep also stops an embedded fallback and explicit resume restores it',()=>{
 const {w,flush}=boot('tv');
 w.eval(`activeChannel={name:'Embedded audit',url:'https://fixture.test/live.m3u8',ytEmbed:'https://www.youtube.com/embed/audit'};document.getElementById('video-player').classList.add('hidden');const frame=document.getElementById('embed-fallback');frame.classList.remove('hidden');frame.src=activeChannel.ytEmbed;`);
 w.dispatchEvent(new w.Event('sterling-media-sleep'));flush();
 expect(w.document.getElementById('embed-fallback')?.getAttribute('src')).toBeNull();
 expect(w.document.querySelector('#tv-now-playing [data-tm-action=play]')?.getAttribute('aria-label')).toBe('Play live TV');
 w.eval('resumeTvPlayback()');flush();expect(w.document.getElementById('embed-fallback')?.getAttribute('src')).toContain('/embed/audit');
 expect(w.document.querySelector('#tv-now-playing [data-tm-action=play]')?.getAttribute('aria-label')).toBe('Pause live TV');
});

it('Radio keeps stable prefix ranking, accent matching and eight unique suggestions',()=>{
 const {w}=boot('radio');
 const rows:Array<{id:string;title:string;subtitle:string;category:string;freqKhz?:number}>=[{id:'late',title:'Other station',subtitle:'news café',category:'global'},
  ...Array.from({length:1200},(_,i)=>({id:`station-${i}`,title:i%3?`Network ${i}`:`Café News ${i}`,subtitle:'news café',category:'global',freqKhz:738})),
  {id:'late',title:'Café News duplicate',subtitle:'news café',category:'global'}];
 w.eval(`MASTER_POOL.splice(0,MASTER_POOL.length,...${JSON.stringify(rows)});catalogItems=[];`);
 const norm=(value:unknown)=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 for(const query of ['cafe','news cafe','738','Network','missing']){
  const terms=norm(query).trim().split(/\s+/);
  const reference=rows.filter((item,i,all)=>all.findIndex(other=>other.id===item.id)===i&&terms.every(term=>norm([item.title,item.subtitle,item.category,item.freqKhz].join(' ')).includes(term)))
   .sort((a,b)=>Number(norm(b.title).startsWith(norm(query)))-Number(norm(a.title).startsWith(norm(query)))).slice(0,8);
  expect(Array.from(w.eval(`radioSuggestionItems(${JSON.stringify(query)})`),(item:any)=>item.id)).toEqual(reference.map(item=>item.id));
 }
});

it('Radio reuses normalized catalog text and refreshes mutated station metadata',()=>{
 const {w}=boot('radio');
 const rows=Array.from({length:2000},(_,i)=>({id:`station-${i}`,title:`Station ${i}`,subtitle:'News',category:'global',freqKhz:738}));
 w.eval(`MASTER_POOL.splice(0,MASTER_POOL.length,...${JSON.stringify(rows)});catalogItems=[];window.auditNormalizations=0;window.auditNormalize=String.prototype.normalize;String.prototype.normalize=function(...args){window.auditNormalizations++;return window.auditNormalize.apply(this,args);};`);
 expect(w.eval('getRadioSearchMatches(MASTER_POOL,"news").length')).toBe(2000);
 const cold=w.eval('auditNormalizations');expect(cold).toBeGreaterThan(2000);
 w.eval('auditNormalizations=0');expect(w.eval('getRadioSearchMatches(MASTER_POOL,"news").length')).toBe(2000);
 expect(w.eval('auditNormalizations')).toBe(1);
 w.eval('MASTER_POOL[0].title="Updated Telugu";MASTER_POOL[0].subtitle="Sports";MASTER_POOL[0].category="telugu";MASTER_POOL[0].freqKhz=820;');
 expect(w.eval('getRadioSearchMatches(MASTER_POOL,"updated sports telugu 820")[0].id')).toBe('station-0');
 expect(w.eval('getRadioSearchMatches(MASTER_POOL,"news").length')).toBe(1999);
});

it('TV bounded suggestions match full stable ranking, including duplicate aliases and metadata changes',()=>{
 const {w}=boot('tv');
 const rows=Array.from({length:3000},(_,i)=>({name:i%5?`Network ${i}`:`News ${i}`,url:`https://fixture.test/${i%1500}.m3u8`,group:i%2?'News':'Sports',lang:i%3?'Telugu':'English',verified:i%7===0}));
 rows.push({name:'News',url:'https://fixture.test/0.m3u8',group:'News',lang:'Telugu',verified:true});
 w.eval(`allChannels=${JSON.stringify(rows)};`);
 for(const query of ['news','sports','telugu','news telugu','network','English','missing']){
  const full=Array.from(w.eval(`getRankedSearchMatches(${JSON.stringify(query)})`)) as any[];
  const seen=new Set();const expected=full.filter(row=>{if(seen.has(row.url))return false;seen.add(row.url);return true;}).slice(0,8);
  expect(Array.from(w.eval(`getRankedSearchMatches(${JSON.stringify(query)},8)`),(row:any)=>({name:row.name,url:row.url}))).toEqual(expected.map(row=>({name:row.name,url:row.url})));
 }
 expect(w.eval('getRankedSearchMatches("news").length')).toBeGreaterThan(1000);
 w.eval('allChannels=[allChannels[0]];getRankedSearchMatches("news");allChannels[0].name="Updated channel";allChannels[0].group="Documentary";allChannels[0].lang="Tamil";');
 expect(w.eval('getRankedSearchMatches("updated documentary tamil",8).length')).toBe(1);
 expect(w.eval('getRankedSearchMatches("news",8).length')).toBe(0);
});

it('Radio refreshes remote suggestions using the latest request ID for the same query',async()=>{
 const {w}=boot('radio');const received:any[]=[];w.parent.postMessage=(message:any)=>received.push(message);
 let resolveRemote!:(value:unknown)=>void;
 w.fetch=(()=>new Promise(resolve=>{resolveRemote=resolve;})) as any;
 const search=w.eval('runOmniSearch("Unique remote fixture")');
 const request=(requestId:string)=>w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.command',action:'suggest',value:'Unique remote fixture',requestId}}));
 request('remote-old');request('remote-current');
 resolveRemote({ok:true,json:async()=>[{stationuuid:'remote-fixture',name:'Unique remote fixture',url_resolved:'https://fixture.test/remote.mp3',country:'Test',bitrate:128}]});
 await search;
 const updates=received.filter(message=>message.type==='sterling.radio.suggestions');
 expect(updates.at(-1).requestId).toBe('remote-current');
 expect(updates.at(-1).items[0]).toMatchObject({id:'remote-fixture',label:'Unique remote fixture'});
});


it.each(['radio','tv'] as const)('opens the %s URL source manager through its host command',kind=>{
 const {w,errors}=boot(kind);
 w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:`sterling.${kind}.command`,action:'sources'}}));
 if(kind==='radio')expect((w.document.querySelector('.radio-source-dialog') as HTMLDialogElement).open).toBe(true);
 else expect((w.document.getElementById('source-manager-modal') as HTMLDialogElement).open).toBe(true);
 expect(errors).toEqual([]);
});

it('Music Mixes chips open categorized stations and safe external video links across all headers',async()=>{
 const {w,errors,flush}=boot('radio');
 (w as any).IntersectionObserver=class {observe(){} unobserve(){} disconnect(){}};
 new Script(readFileSync('media/radio-home.js','utf8')).runInContext(opened.at(-1)!.getInternalVMContext());
 w.eval("if(!radioCatalog)initRadioDirectory()");
 await w.eval("radioCatalog.reload(window.SterlingRadioPresets.sources().filter(s=>s.kind==='builtin'&&MUSIC_MIX_GROUPS.includes(s.group)))");
 for(const prefix of ['sp-chip-','sp-mchip-','ytm-chip-']){
  (w.document.getElementById(prefix+'mix') as HTMLElement).click();flush();
  expect(w.document.documentElement.dataset.radioCategory).toBe('music-mixes');
  const home=w.document.getElementById('radio-home-shelves')!;
  expect(home.textContent).toContain('Telangana · Akashvani');
  expect(home.textContent).toContain('Andhra Pradesh · Akashvani');
  expect(home.textContent).toContain('Telugu Web & NRI Radio');
  expect(home.textContent).toContain('Telugu Devotional & Classical');
  const links=home.querySelectorAll('a[target="_blank"]');expect(links).toHaveLength(10);
  for(const link of links){expect(link.getAttribute('rel')).toBe('noopener noreferrer');expect(link.getAttribute('href')).toMatch(/^https:\/\/www\.youtube\.com\//);}
 }
 const all=w.document.getElementById('sp-mchip-all') as HTMLElement;all.click();
 expect(w.document.documentElement.dataset.radioCategory).toBe('all');
 expect(errors).toEqual([]);
});


describe('one Delist icon location preference in both TV and Radio',()=>{
  for(const kind of ['tv','radio'] as const){
    it(`${kind}: switches Off / About / Queue / Both without altering Queue`,async()=>{
      const {w,errors}=boot(kind);
      // Hydration updates the selected title; its MutationObserver publishes
      // Delist availability before we snapshot the selected station.
      await Promise.resolve();
      const about=w.document.querySelector(kind==='tv'
        ?'#tv-now-playing .media-about [data-about-delist]'
        :'#mobile-player-sheet .media-about [data-about-delist]') as HTMLButtonElement|null;
      const queue=w.document.querySelector(kind==='tv'
        ?'#tv-now-playing .tm-now-footer [data-queue-delist]'
        :'#mobile-player-sheet .radio-np-actions [data-queue-delist]') as HTMLButtonElement|null;
      const queueOriginal=w.document.querySelector(kind==='tv'
        ?'#tv-now-playing [data-tm-action="queue"]'
        :'#mobile-player-sheet #sheet-queue');
      const input=w.document.querySelector('.mx-dialog [data-mx-delist-placement]') as HTMLSelectElement|null;
      const extras=(w as any).SterlingMediaExtras.forKind(kind);
      expect(about).not.toBeNull();
      expect(queue).not.toBeNull();
      expect(queueOriginal).not.toBeNull();
      expect(queue?.nextElementSibling).toBe(queueOriginal);
      expect(input).not.toBeNull();
      expect(input?.tagName).toBe('SELECT');
      expect(input?.options).toHaveLength(4);
      expect(input?.closest('[data-mx-part="delist"]')?.nextElementSibling).toBeNull();
      expect(extras.getDelistPlacement()).toBe('about');
      expect(queue?.hidden).toBe(true);
      const available=about?.dataset.delistAvailable==='true';

      for(const [placement,showAbout,showQueue] of [
        ['both',true,true],['queue',false,true],['off',false,false],['about',true,false],
      ] as const){
        input!.value=placement;
        input!.dispatchEvent(new w.Event('change',{bubbles:true}));
        expect(extras.getDelistPlacement()).toBe(placement);
        expect(about?.hidden).toBe(!available||!showAbout);
        expect(queue?.hidden).toBe(!available||!showQueue);
        expect(queueOriginal?.isConnected).toBe(true);
      }
      expect(errors).toEqual([]);
    });
  }
});

describe('native mobile player scrolling stays outside synchronous template rendering',()=>{
  it.each(['tv','radio'] as const)('%s handles swipe scroll with one animation frame and no target-phase repaint',kind=>{
    const {w,errors,flush}=boot(kind);
    const scroller=w.document.getElementById(kind==='tv'?'tv-now-playing':'mobile-player-sheet') as HTMLElement;
    expect(scroller).not.toBeNull();
    expect(scroller.dataset.scrollPriorityBound).toBe('true');
    if(kind==='tv'){
      w.document.body.classList.add('tm-now-open');
      scroller.hidden=false;
    }else scroller.classList.add('drawer-visible');
    let legacyScrollCalls=0;
    const initialBodyScrollVariable=w.document.body.style.getPropertyValue('--tm-now-scroll');
    scroller.addEventListener('scroll',()=>{legacyScrollCalls++;});
    scroller.scrollTop=200;
    // The capture-phase priority handler must keep touch scrolling native
    // while suppressing old handlers that synchronously rewrite the whole
    // page's CSS variable or append multiple rows mid-swipe.
    scroller.dispatchEvent(new w.Event('scroll',{bubbles:false}));
    scroller.dispatchEvent(new w.Event('scroll',{bubbles:false}));
    expect(legacyScrollCalls).toBe(0);
    flush();
    if(kind==='tv'){
      const stage=w.document.getElementById('player-stage') as HTMLElement;
      expect(stage.style.getPropertyValue('transform')).toContain('translate3d(0,-200px,0)');
      expect(stage.style.getPropertyPriority('transform')).toBe('important');
      expect(w.document.body.style.getPropertyValue('--tm-now-scroll')).toBe(initialBodyScrollVariable);
    }
    expect(errors).toEqual([]);
  });
});

describe('primary mobile Delist settings are available without a backend restart',()=>{
  it('TV legacy options menu receives the one placement setting at the end',async()=>{
    const {w,errors}=boot('tv');
    const sheet=w.document.getElementById('tv-mobile-sheet') as HTMLElement;
    sheet.classList.add('tm-sheet-open');
    sheet.innerHTML='<div class="tm-sheet-content"><div class="tm-sheet-title"><h2>Your TV, your way</h2></div><button type="button" data-tm-action="queue">Queue</button></div>';
    await new Promise<void>(resolve=>w.setTimeout(resolve,0));
    const input=sheet.querySelector('[data-media-delist-placement]') as HTMLSelectElement|null;
    expect(input).not.toBeNull();
    expect(input?.tagName).toBe('SELECT');
    expect(input?.closest('.media-delist-setting')).toBe(sheet.querySelector('.tm-sheet-content')?.lastElementChild);
    const extras=(w as any).SterlingMediaExtras.forKind('tv');
    expect(extras.getDelistPlacement()).toBe('about');
    input!.value='off';
    input!.dispatchEvent(new w.Event('change',{bubbles:true}));
    expect(extras.getDelistPlacement()).toBe('off');
    input!.value='both';
    input!.dispatchEvent(new w.Event('change',{bubbles:true}));
    expect(extras.getDelistPlacement()).toBe('both');
    expect(sheet.querySelector('[data-tm-action="queue"]')).not.toBeNull();
    expect(w.document.querySelector('#tv-now-playing [data-about-delist]')).not.toBeNull();
    expect(errors).toEqual([]);
  });

  it('Radio About and beside-Queue Delist follow the exact active station',()=>{
    const {w,errors}=boot('radio');
    const chosen=(w as any).eval("MASTER_POOL.find(station=>station.kind==='radio')");
    expect(chosen).toBeTruthy();
    (w as any).SterlingStreamHealth.radioStationChanged(chosen);
    const about=w.document.querySelector('#mobile-player-sheet [data-about-delist]') as HTMLButtonElement;
    const shortcut=w.document.querySelector('#mobile-player-sheet [data-queue-delist]') as HTMLButtonElement;
    expect(about.hidden).toBe(false);
    expect(shortcut.hidden).toBe(true);
    const preference=w.document.querySelector('.mx-dialog [data-mx-delist-placement]') as HTMLSelectElement;
    preference.value='both';
    preference.dispatchEvent(new w.Event('change',{bubbles:true}));
    expect(shortcut.hidden).toBe(false);
    expect(shortcut.nextElementSibling?.id).toBe('sheet-queue');
    expect(shortcut.getAttribute('aria-label')).toBe(about.getAttribute('aria-label'));
    expect(w.document.querySelector('#mobile-player-sheet [data-about-delist]')).not.toBeNull();
    expect(errors).toEqual([]);
  });
});

describe('swipe-down never minimizes a mobile TV or Radio player',()=>{
  function touch(w:any,node:Element,type:string,y:number){
    const e=new w.Event(type,{bubbles:true,cancelable:true});
    const point={clientX:30,clientY:y};
    Object.defineProperty(e,'touches',{value:type==='touchend'?[]:[point]});
    Object.defineProperty(e,'changedTouches',{value:[point]});
    node.dispatchEvent(e);
    return e;
  }
  it('TV blocks short, long and scrolled-down legacy swipe dismissals while preserving taps',()=>{
    const {w,errors}=boot('tv');
    const panel=w.document.getElementById('tv-now-playing')!;
    const target=panel.querySelector('.tm-now-head > div')!;
    expect(panel.dataset.swipeDismissDisabled).toBe('true');
    let legacyDismiss=0;
    panel.addEventListener('touchend',()=>legacyDismiss++);
    for(const distance of [95,230,400]){
      panel.scrollTop=0;
      touch(w,target,'touchstart',100);
      const end=touch(w,target,'touchend',100+distance);
      expect(end.defaultPrevented).toBe(false);
    }
    panel.scrollTop=100;
    touch(w,target,'touchstart',100);touch(w,target,'touchend',350);
    expect(legacyDismiss).toBe(0);
    // A simple tap on the player is not a dismissal and may reach its handler.
    touch(w,target,'touchstart',100);touch(w,target,'touchend',100);
    expect(legacyDismiss).toBe(1);
    expect(errors).toEqual([]);
  });
  it('Radio does not minimize from artwork or header, even after a long swipe',()=>{
    const {w,errors}=boot('radio');
    const panel=w.document.getElementById('mobile-player-sheet')!;
    panel.classList.add('drawer-visible');panel.classList.remove('drawer-hidden');
    let minimized=0;
    (w as any).SterlingSheetSwipe.register('#mobile-player-sheet.drawer-visible',()=>{minimized++;});
    const header=panel.querySelector('.radio-playing-context')!;
    const artwork=panel.querySelector('.radio-mobile-art')!;
    for(const target of [artwork,header]){
      for(const distance of [100,250,500]){
        touch(w,target,'touchstart',100);
        const move=touch(w,target,'touchmove',100+distance);
        touch(w,target,'touchend',100+distance);
        expect(move.defaultPrevented).toBe(false);
        expect(minimized).toBe(0);
      }
    }
    // Explicit close controls still own the dismissal, not a gesture.
    const close=panel.querySelector('[data-radio-click="70"]') as HTMLElement;
    expect(close).not.toBeNull();
    close.click();
    expect(panel.classList.contains('drawer-visible')).toBe(false);
    expect(errors).toEqual([]);
  });
});


describe('Universal Surprise selection contract',()=>{
  it('uses the full available universe instead of the current section, deduplicates, and handles no alternative',()=>{
    const {w,errors}=boot('tv');
    let active='air-1';
    let selected:string[]=[];
    let notice='';
    let universe=[
      {id:'air-1',title:'Akashvani One'},
      {id:'air-2',title:'Akashvani Two'},
      {id:'global-3',title:'Worldwide Station'},
      {id:'global-3',title:'Duplicate worldwide station'}
    ];
    const extras=(w as any).SterlingMediaExtras.mount({
      kind:'surprise-audit',noun:'station',storageKey:'audit-surprise',
      storage:{get:()=>null,set:()=>{}},
      pool:()=>[{id:'air-1',title:'Only the active category'}],
      surprisePool:()=>universe,
      current:()=>({id:active}),
      play:(id:string)=>{selected.push(id);active=id;},
      toast:(message:string)=>{notice=message;}
    });
    w.Math.random=()=>0.999999;
    extras.surprise();
    expect(selected).toEqual(['global-3']);
    expect(notice).toBe('Surprise: Worldwide Station');
    universe=[{id:'global-3',title:'Worldwide Station'}];
    extras.surprise();
    expect(selected).toEqual(['global-3']);
    expect(notice).toBe('No other available stations');
    expect(errors).toEqual([]);
  });
});

describe('Universal Surprise uses the real mounted TV and Radio adapters',()=>{
 it('TV leaves its News filter intact while selecting a Movies channel',()=>{
  const {w,errors}=boot('tv');
  const result=w.eval(`(() => {
   allChannels=[
    {name:'News One',url:'https://fixture.test/news.m3u8',group:'News',lang:'English'},
    {name:'Movies Two',url:'https://fixture.test/movies.m3u8',group:'Movies',lang:'English'}
   ];
   catalogScope='all';catalogCategory='News';catalogLanguage='All';
   playStream(allChannels[0]);
   Math.random=()=>0.99;
   window.tvExtras.surprise();
   return {selected:activeChannel?.url,category:catalogCategory};
  })()`);
  expect(result).toEqual({selected:'https://fixture.test/movies.m3u8',category:'News'});
  expect(errors).toEqual([]);
 });
 it('Radio legacy Shuffle escapes an Akashvani-only playlist',()=>{
  const {w,errors}=boot('radio');
  const result=w.eval(`(() => {
   MASTER_POOL.splice(0,MASTER_POOL.length,
    {id:'air-test',title:'Akashvani Fixture',kind:'radio',category:'akashvani',streamUrl:'https://fixture.test/air.mp3',backupUrls:[]},
    {id:'world-test',title:'World Fixture',kind:'radio',category:'featured',streamUrl:'https://fixture.test/world.mp3',backupUrls:[]}
   );
   appConfig.activeCategory='akashvani';catalogItems=[MASTER_POOL[0]];
   startPlayback(MASTER_POOL[0]);
   Math.random=()=>0.99;
   playRandomChannel();
   return {selected:activeStream?.id,category:appConfig.activeCategory};
  })()`);
  expect(result).toEqual({selected:'world-test',category:'akashvani'});
  expect(errors).toEqual([]);
 });
});

describe('Expanded media player on initial mobile entry',()=>{
 it('Echo starts in Now Playing even in quiet mode; minimize remains closed',()=>{
  const {w,errors}=boot('radio');
  const sheet=w.document.getElementById('mobile-player-sheet')!;
  expect(sheet.classList.contains('drawer-visible')).toBe(true);
  expect(sheet.getAttribute('aria-label')).toBe('Now Playing');
  expect(w.eval('appConfig.bootBehavior')).toBe('quiet');
  expect(w.eval('isPlaying')).toBe(false);
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.radio.command',action:'minimize'}}));
  expect(sheet.classList.contains('drawer-hidden')).toBe(true);
  w.eval('syncPlayerUI(getStationIdentityThumbnail(activeStream))');
  expect(sheet.classList.contains('drawer-visible')).toBe(false);
  expect(errors).toEqual([]);
 });
 it('Space hydration activates its startup channel if the earlier activate event was missed',()=>{
  const {w,errors,flush}=boot('tv');
  expect(w.eval('tvHostActive')).toBe(true);
  expect(w.eval('Boolean(activeChannel?.url)')).toBe(true);
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.hydrate',active:false,hostHeader:true}}));
  expect(w.eval('tvHostActive')).toBe(false);
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.hydrate',active:true,hostHeader:true}}));
  flush();
  expect(w.eval('tvHostActive')).toBe(true);
  expect(w.eval('Boolean(activeChannel?.url)')).toBe(true);
  expect(errors).toEqual([]);
 });
 it('Space displays the startup channel immediately and does not reopen after minimize',()=>{
  const {w,errors,flush}=boot('tv');
  expect(w.eval('Boolean(activeChannel?.url)')).toBe(true);
  const theme=w.eval('currentTheme');
  if(theme==='spotify')expect(w.document.body.classList.contains('tm-now-open')).toBe(true);
  else expect(w.document.body.classList.contains('tm-watch-view')).toBe(true);
  w.dispatchEvent(new w.MessageEvent('message',{source:w.parent,data:{type:'sterling.tv.command',action:'collapse'}}));
  flush();
  expect(w.document.body.classList.contains('tm-now-open')).toBe(false);
  expect(w.document.body.classList.contains('tm-watch-view')).toBe(false);
  w.dispatchEvent(new w.Event('sterling-media-activated'));
  flush();
  expect(w.document.body.classList.contains('tm-now-open')).toBe(false);
  expect(w.document.body.classList.contains('tm-watch-view')).toBe(false);
  expect(errors).toEqual([]);
 });
});

