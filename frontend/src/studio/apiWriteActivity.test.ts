import {afterEach,expect,it,vi} from 'vitest';
import {api,hasPendingApiWrites,subscribeApiWriteActivity} from '../utils/api';

afterEach(()=>vi.unstubAllGlobals());
it('observes overlapping writes until both settle without changing their results',async()=>{
 const pending:Array<(response:Response)=>void>=[];
 vi.stubGlobal('fetch',vi.fn(()=>new Promise<Response>(resolve=>pending.push(resolve))));
 const observed:boolean[]=[];const unsubscribe=subscribeApiWriteActivity(()=>observed.push(hasPendingApiWrites()));
 const first=api.post('/api/v1/ui-validation/first',{}),second=api.post('/api/v1/ui-validation/second',{});
 expect(hasPendingApiWrites()).toBe(true);expect(observed).toEqual([true]);
 pending[0](new Response(JSON.stringify({ok:1}),{status:200,headers:{'Content-Type':'application/json'}}));expect(await first).toEqual({ok:1});expect(hasPendingApiWrites()).toBe(true);
 pending[1](new Response(JSON.stringify({ok:2}),{status:200,headers:{'Content-Type':'application/json'}}));expect(await second).toEqual({ok:2});expect(observed).toEqual([true,false]);expect(hasPendingApiWrites()).toBe(false);unsubscribe();
});
it('does not allow a presentation observer to break a write or leave the counter pending',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({ok:true}),{status:200,headers:{'Content-Type':'application/json'}})));
 const unsubscribe=subscribeApiWriteActivity(()=>{throw Error('UI observer failed');});
 expect(await api.post('/api/v1/ui-validation/observer',{})).toEqual({ok:true});expect(hasPendingApiWrites()).toBe(false);unsubscribe();
});
