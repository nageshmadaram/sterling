import {readFileSync} from 'node:fs';
import {Script} from 'node:vm';
import {JSDOM} from 'jsdom';
import {afterEach,expect,it,vi} from 'vitest';

const opened:JSDOM[]=[];
afterEach(()=>{opened.splice(0).forEach(dom=>{dom.window.dispatchEvent(new dom.window.PageTransitionEvent('pagehide'));dom.window.close();});vi.useRealTimers();});
function mount(kind:'tv'|'radio'='tv'){
 const player=kind==='tv'
  ? '<div id="tv-now-playing"><div class="tm-now-controls"><button data-tm-action="previous"><i class="sg sg-skip-previous" aria-hidden="true"></i></button></div><div class="tm-now-footer"><div></div></div></div>'
  : '<div id="mobile-player-sheet"><div class="radio-np-controls"><button data-radio-click="55"><i class="sg sg-skip-previous" aria-hidden="true"></i></button></div><div class="radio-np-actions"><div></div></div></div>';
 const dom=new JSDOM(player+'<audio></audio>',{runScripts:'outside-only',pretendToBeVisual:true});opened.push(dom);
 const w=dom.window;
 w.matchMedia=(()=>({matches:true})) as any;
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
 w.HTMLDialogElement.prototype.close=function(){this.open=false;};
 w.HTMLMediaElement.prototype.pause=vi.fn();
 w.setTimeout=vi.fn(setTimeout) as any;w.clearTimeout=clearTimeout as any;w.Date=Date;
 new Script(readFileSync('media/comfort.js','utf8')).runInContext(dom.getInternalVMContext());
 w.document.dispatchEvent(new w.Event('DOMContentLoaded'));
 return {w,doc:w.document};
}
it('uses the same fixed-size Wind down icon for TV and Radio, including active countdowns',()=>{
 const css=readFileSync('media/experience.css','utf8');
 expect(css).toMatch(/\.media-timer-trigger \.media-timer-icon \{[^}]*width:20px;height:20px;/);
 for(const kind of ['tv','radio'] as const){
  const {doc}=mount(kind);
  const button=doc.querySelector('.media-timer-trigger') as HTMLButtonElement;
  const icon=button.querySelector('.media-timer-icon') as HTMLElement;
  const count=button.querySelector('.media-timer-count') as HTMLElement;
  // One original Sterling Glyph (CSS mask), never a font or third-party path.
  expect(icon.tagName).toBe('I');
  expect([...icon.classList]).toEqual(['sg','sg-sleep-timer','media-timer-icon']);
  expect(icon.getAttribute('aria-hidden')).toBe('true');
  expect(icon.innerHTML).toBe('');
  expect(count.hidden).toBe(true);
  button.click();
  (doc.querySelector('[data-minutes="15"]') as HTMLButtonElement).click();
  expect(button.querySelector('.media-timer-icon')).toBe(icon);
  expect(count.textContent).toBe('15m');
  expect(count.hidden).toBe(false);
  expect(button.getAttribute('aria-label')).toBe('Sleep timer: 15 minutes remaining');
 }
});
it.each(['tv','radio'] as const)('%s Wind down follows previous icon center without countdown drift',async kind=>{
 const {w,doc}=mount(kind);
 const timer=doc.querySelector('.media-timer-trigger') as HTMLButtonElement;
 const previous=doc.querySelector(kind==='tv'?'[data-tm-action="previous"] .sg':'[data-radio-click="55"] .sg') as HTMLElement;
 const group=timer.parentElement!;
 // Mock viewport geometry: previous icon center is 100px; the footer group
 // begins at 10px, so the timer anchor must be exactly 90px.
 const previousBounds=vi.spyOn(previous,'getBoundingClientRect').mockReturnValue({left:90,width:20} as DOMRect);
 vi.spyOn(group,'getBoundingClientRect').mockReturnValue({left:10,width:44} as DOMRect);
 w.dispatchEvent(new w.Event('resize'));
 await new Promise<void>(resolve=>w.requestAnimationFrame(()=>resolve()));
 expect(timer.dataset.mediaAlign).toBe('previous');
 expect(timer.style.getPropertyValue('--media-timer-anchor-x')).toBe('90px');
 timer.click();
 (doc.querySelector('[data-minutes="15"]') as HTMLButtonElement).click();
 expect(timer.style.getPropertyValue('--media-timer-anchor-x')).toBe('90px');
 expect(timer.querySelector('.media-timer-count')?.textContent).toBe('15m');
 // A resize recalculates the anchor instead of relying on fixed pixel offsets.
 previousBounds.mockReturnValue({left:110,width:20} as DOMRect);
 w.dispatchEvent(new w.Event('resize'));
 await new Promise<void>(resolve=>w.requestAnimationFrame(()=>resolve()));
 expect(timer.style.getPropertyValue('--media-timer-anchor-x')).toBe('110px');
});
it('updates the countdown at minute boundaries and pauses once at the deadline',()=>{
 vi.useFakeTimers();const {w,doc}=mount();const sleep=vi.fn();w.addEventListener('sterling-media-sleep',sleep);
 (doc.querySelector('.media-timer-trigger') as HTMLElement).click();
 (doc.querySelector('[data-minutes="15"]') as HTMLElement).click();
 const trigger=doc.querySelector('.media-timer-trigger')!;
 expect(trigger.textContent).toContain('15m');
 // Countdown runs once a minute rather than scheduling a per-second loop.
 expect((w.setTimeout as any).mock.calls.some((call:any[])=>call[1]===60000)).toBe(true);
 expect((w.setTimeout as any).mock.calls.some((call:any[])=>call[1]===1000)).toBe(false);
 vi.advanceTimersByTime(59999);expect(trigger.textContent).toContain('15m');
 vi.advanceTimersByTime(1);expect(trigger.textContent).toContain('14m');
 vi.advanceTimersByTime(14*60000);expect(sleep).toHaveBeenCalledTimes(1);
 expect(w.HTMLMediaElement.prototype.pause).toHaveBeenCalledTimes(1);
 w.document.dispatchEvent(new w.Event('visibilitychange'));expect(sleep).toHaveBeenCalledTimes(1);
});
it('rechecks an elapsed deadline after a suspended page resumes',()=>{
 vi.useFakeTimers();const {w,doc}=mount();const sleep=vi.fn();w.addEventListener('sterling-media-sleep',sleep);
 (doc.querySelector('.media-timer-trigger') as HTMLElement).click();
 (doc.querySelector('[data-minutes="15"]') as HTMLElement).click();
 vi.setSystemTime(Date.now()+16*60000);
 w.dispatchEvent(new w.Event('pageshow'));expect(sleep).toHaveBeenCalledTimes(1);
});
it('dismisses an offline notice and reveals it only for the next connection loss',()=>{
 const {w,doc}=mount();Object.defineProperty(w.navigator,'onLine',{value:false,configurable:true});
 w.dispatchEvent(new w.Event('offline'));const notice=doc.querySelector('.media-connection') as HTMLElement;
 expect(notice.hidden).toBe(false);(notice.querySelector('button') as HTMLElement).click();expect(notice.hidden).toBe(true);
 Object.defineProperty(w.navigator,'onLine',{value:true});w.dispatchEvent(new w.Event('online'));expect(notice.hidden).toBe(true);
 Object.defineProperty(w.navigator,'onLine',{value:false});w.dispatchEvent(new w.Event('offline'));expect(notice.hidden).toBe(false);
});

it('hides the playback cursor only after ten seconds, then restores it on movement or pause',()=>{
 vi.useFakeTimers();const {w,doc}=mount();const media=doc.querySelector('audio')!;
 let paused=false;Object.defineProperty(media,'paused',{get:()=>paused});
 media.dispatchEvent(new w.Event('play'));
 vi.advanceTimersByTime(9999);expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(false);
 vi.advanceTimersByTime(1);expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(true);
 const move=new w.Event('pointermove',{bubbles:true});Object.defineProperty(move,'pointerType',{value:'mouse'});doc.dispatchEvent(move);
 expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(false);
 vi.advanceTimersByTime(10000);expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(true);
 paused=true;media.dispatchEvent(new w.Event('pause'));expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(false);
 vi.advanceTimersByTime(10000);expect(doc.documentElement.classList.contains('media-cursor-idle')).toBe(false);
});
