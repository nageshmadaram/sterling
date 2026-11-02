import { describe, expect, it } from 'vitest';
import {
  isNewPublishedRelease,
  canAutoRefreshPublishedRelease,
} from '../PublishedReleaseWatcher';

const old = '8fa98e3f879491f9914c5da04af45ecefcb13ddb';
const next = 'a164fcd8014a533df4b47a2edb2abae6c19dffa1';

describe('published build identity', () => {
  it('recognizes a newly deployed hash, not a newer GitHub branch pointer', () => {
    expect(isNewPublishedRelease(old, next)).toBe(true);
    expect(isNewPublishedRelease(next, old)).toBe(true);
    // The publisher decides which SHA is served. This tests only mismatch,
    // never assumes a SHA's ordering implies promotion.
    expect(isNewPublishedRelease(old, old)).toBe(false);
    expect(isNewPublishedRelease('UNKNOWN', next)).toBe(false);
    expect(isNewPublishedRelease(old, null)).toBe(false);
    expect(isNewPublishedRelease(old, 'deadbeef')).toBe(false);
    expect(isNewPublishedRelease(old, 'https://evil.invalid/')).toBe(false);
    expect(isNewPublishedRelease(old, '../secrets')).toBe(false);
  });

  it('never silently reloads a trading draft, modal, TV or Radio', () => {
    expect(canAutoRefreshPublishedRelease('/kite', false, false)).toBe(true);
    expect(canAutoRefreshPublishedRelease('/kite', true, false)).toBe(false);
    expect(canAutoRefreshPublishedRelease('/kite', false, true)).toBe(false);
    expect(canAutoRefreshPublishedRelease('/radio', false, false)).toBe(false);
    expect(canAutoRefreshPublishedRelease('/tv', false, false)).toBe(false);
    expect(canAutoRefreshPublishedRelease('/', false, false)).toBe(true);
  });
});

import {act,cleanup,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,vi} from 'vitest';
import {PublishedReleaseWatcher} from '../PublishedReleaseWatcher';
import {setDraftDirty,resetDraftGuard} from '../kite/config/unsavedDraftGuard';
const pending=vi.hoisted(()=>({writes:false}));
vi.mock('../../utils/api',()=>({hasPendingApiWrites:()=>pending.writes}));
beforeEach(()=>{
 vi.useFakeTimers();vi.stubEnv('DEV',false);vi.stubEnv('VITE_BUILD_SHA',old);pending.writes=false;sessionStorage.clear();resetDraftGuard();window.history.replaceState({},'','/kite');
 Object.defineProperty(document,'hidden',{configurable:true,value:false});
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({service:'sterling-web',ready:true,release_commit:next})}));
});
afterEach(()=>{cleanup();resetDraftGuard();vi.useRealTimers();vi.unstubAllGlobals();vi.unstubAllEnvs();});
it('automatically loads a promoted build once the visible application is idle',async()=>{
 const reload=vi.fn();render(<PublishedReleaseWatcher reload={reload}/>);
 await act(async()=>{await vi.advanceTimersByTimeAsync(20000);});expect(reload).toHaveBeenCalledTimes(1);
 await act(async()=>{await vi.advanceTimersByTimeAsync(30000);});expect(reload).toHaveBeenCalledTimes(1);
});
it('holds a new release while settings are dirty or an API write is in flight',async()=>{
 const reload=vi.fn();setDraftDirty('test',true);render(<PublishedReleaseWatcher reload={reload}/>);
 await act(async()=>{await vi.advanceTimersByTimeAsync(20000);});expect(reload).not.toHaveBeenCalled();
 setDraftDirty('test',false);pending.writes=true;await act(async()=>{await vi.advanceTimersByTimeAsync(10000);});expect(reload).not.toHaveBeenCalled();
 pending.writes=false;await act(async()=>{await vi.advanceTimersByTimeAsync(10000);});expect(reload).toHaveBeenCalledTimes(1);
});
it('waits for verified media idleness instead of interrupting active audio',async()=>{
 window.history.replaceState({},'','/radio');const reload=vi.fn();render(<PublishedReleaseWatcher reload={reload}/>);
 await act(async()=>{await vi.advanceTimersByTimeAsync(20000);});expect(reload).not.toHaveBeenCalled();
 act(()=>window.dispatchEvent(new CustomEvent('sterling-media-activity',{detail:{kind:'radio',playing:true,blocked:false,interacted:false}})));
 await act(async()=>{await vi.advanceTimersByTimeAsync(10000);});expect(reload).not.toHaveBeenCalled();
 act(()=>window.dispatchEvent(new CustomEvent('sterling-media-activity',{detail:{kind:'radio',playing:false,blocked:false,interacted:false}})));
 await act(async()=>{await vi.advanceTimersByTimeAsync(10000);});expect(reload).not.toHaveBeenCalled();
 expect(screen.getByRole('button',{name:/^Update$/})).toBeVisible();
});
it('retries a suspended release probe instead of waiting forever',async()=>{
 let first:AbortSignal|undefined;
 vi.mocked(fetch).mockImplementationOnce((_url,options)=>new Promise((_resolve,reject)=>{first=options!.signal!;first.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')));}));
 const reload=vi.fn();render(<PublishedReleaseWatcher reload={reload}/>);
 await act(async()=>{await vi.advanceTimersByTimeAsync(20000);});expect(first?.aborted).toBe(true);expect(reload).toHaveBeenCalledTimes(1);
});
it('does not repeatedly reload the same target if the device keeps stale assets',async()=>{
 sessionStorage.setItem('sterling.release.reload.v1',JSON.stringify({sha:next,at:Date.now()}));const reload=vi.fn();render(<PublishedReleaseWatcher reload={reload}/>);
 await act(async()=>{await vi.advanceTimersByTimeAsync(40000);});expect(reload).not.toHaveBeenCalled();expect(screen.getByRole('button',{name:/^Update$/})).toBeVisible();
});
it('never automatically reloads paused or playing media, including after a release',()=>{
 expect(canAutoRefreshPublishedRelease('/radio',false,false,false)).toBe(false);
 expect(canAutoRefreshPublishedRelease('/tv',false,false,false)).toBe(false);
 expect(canAutoRefreshPublishedRelease('/tv',false,true,false)).toBe(false);
});
