import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../api';
import {AUTH_EXPIRED_EVENT} from '../liveSync';

beforeEach(()=>vi.useFakeTimers());
afterEach(()=>{vi.useRealTimers();vi.restoreAllMocks();});
const pendingRead=(_input:unknown, options?:RequestInit)=>new Promise<Response>((_resolve,reject)=>{
  const fail=()=>reject(options?.signal?.reason || new DOMException('signal is aborted without reason','AbortError'));
  if(options?.signal?.aborted)fail();else options?.signal?.addEventListener('abort',fail,{once:true});
});
it('turns a bounded read deadline into a retryable connection error without expiring identity',async()=>{
  const expired=vi.fn();window.addEventListener(AUTH_EXPIRED_EVENT,expired);
  const fetch=vi.spyOn(globalThis,'fetch').mockImplementation(pendingRead);
  const result=api.get('/api/v1/auth/me').catch(error=>error);
  await vi.advanceTimersByTimeAsync(20_000);
  const failure=await result as Error & {status:number;code:string};
  expect(failure).toMatchObject({status:408,code:'READ_TIMEOUT',name:'RequestTimeoutError'});
  expect(failure.message).toMatch(/retry the connection/i);
  expect(failure.message).not.toMatch(/signal is aborted/);
  expect(fetch).toHaveBeenCalledTimes(1);expect(expired).not.toHaveBeenCalled();
  window.removeEventListener(AUTH_EXPIRED_EVENT,expired);
});
it('preserves caller cancellation rather than treating navigation as a timeout',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(pendingRead);
  const controller=new AbortController();const reason=new DOMException('Left this screen','AbortError');
  const result=api.get('/api/v1/auth/me',{signal:controller.signal}).catch(error=>error);
  controller.abort(reason);expect(await result).toBe(reason);
});
it('does not add deadline cancellation or replay to writes',async()=>{
  let resolve!:(value:Response)=>void;
  const fetch=vi.spyOn(globalThis,'fetch').mockImplementation(()=>new Promise(done=>{resolve=done;}));
  const result=api.put('/api/v1/settings/example',{value:'synthetic'});
  await vi.advanceTimersByTimeAsync(30_000);
  expect(fetch).toHaveBeenCalledTimes(1);expect(fetch.mock.calls[0][1]?.signal).toBeUndefined();
  resolve(new Response('{}',{status:200,headers:{'Content-Type':'application/json'}}));await result;
});
