import {act,cleanup,renderHook} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useProtectedMediaDocument} from '../useProtectedMediaDocument';
import {api} from '../../utils/api';
vi.mock('../../utils/api',()=>({api:{post:vi.fn()}}));
beforeEach(()=>{vi.useFakeTimers();vi.mocked(api.post).mockReset();});
afterEach(()=>{cleanup();vi.useRealTimers();});
it('recovers media access after a transient backend error',async()=>{
 vi.mocked(api.post).mockRejectedValueOnce(Object.assign(new Error('Reconnecting'),{status:503})).mockResolvedValueOnce({document_url:'/api/v1/media/radio/document'});
 const {result}=renderHook(()=>useProtectedMediaDocument('radio',3));
 await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});
 expect(api.post).toHaveBeenCalledTimes(2);expect(result.current).toEqual({url:'/api/v1/media/radio/document?load=3',error:''});
});
it.each([401,403])('does not retry an authoritative denial %s',async status=>{
 vi.mocked(api.post).mockRejectedValue(Object.assign(new Error('Denied'),{status}));
 const {result}=renderHook(()=>useProtectedMediaDocument('tv',0));
 await act(async()=>{await vi.advanceTimersByTimeAsync(30000);});
 expect(api.post).toHaveBeenCalledTimes(1);expect(result.current).toEqual({url:'',error:'Denied'});
});
it('retries a suspended request with a fresh signal and aborts on unmount',async()=>{
 let first:AbortSignal|undefined;
 vi.mocked(api.post).mockImplementationOnce((_path,_body,options)=>new Promise((_resolve,reject)=>{
  first=options!.signal;first!.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')));
 })).mockResolvedValueOnce({document_url:'/api/v1/media/tv/document'});
 const {result,unmount}=renderHook(()=>useProtectedMediaDocument('tv',1));
 await act(async()=>{await vi.advanceTimersByTimeAsync(21000);});
 expect(first?.aborted).toBe(true);expect(result.current.url).toBe('/api/v1/media/tv/document?load=1');
 const second=vi.mocked(api.post).mock.calls[1][2]!.signal!;expect(second.aborted).toBe(false);unmount();expect(second.aborted).toBe(true);
});
it('reuses only this authenticated user’s early media access request',async()=>{
 const {prepareMediaAccess}=await import('../useProtectedMediaDocument');
 sessionStorage.setItem('sterling.auth.access','first-user');
 vi.mocked(api.post).mockResolvedValue({document_url:'/api/v1/media/radio/document'});
 await prepareMediaAccess('radio');
 const first=renderHook(()=>useProtectedMediaDocument('radio',0));await act(async()=>{});
 expect(api.post).toHaveBeenCalledTimes(1);expect(first.result.current.url).toContain('/radio/document');first.unmount();
 await prepareMediaAccess('radio');sessionStorage.setItem('sterling.auth.access','different-user');
 const second=renderHook(()=>useProtectedMediaDocument('radio',0));await act(async()=>{});
 expect(api.post).toHaveBeenCalledTimes(3);second.unmount();sessionStorage.removeItem('sterling.auth.access');
});
