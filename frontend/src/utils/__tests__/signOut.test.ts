import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {signOutThisBrowser} from '../signOut';
import {clearAuthTokens,clearBrowserNavigationSession} from '../auth';
vi.mock('../auth',()=>({clearAuthTokens:vi.fn(),clearBrowserNavigationSession:vi.fn(async()=>{})}));
beforeEach(()=>vi.clearAllMocks());
afterEach(()=>vi.useRealTimers());
it('cleans up the device before clearing credentials and does not revoke other sessions',async()=>{
 const order:string[]=[];
 vi.mocked(clearAuthTokens).mockImplementation(()=>{order.push('credentials');});
 await signOutThisBrowser(async()=>{order.push('device');});
 expect(order).toEqual(['device','credentials']);
 expect(clearBrowserNavigationSession).toHaveBeenCalledOnce();
});
it('still signs out locally when device cleanup fails',async()=>{
 await signOutThisBrowser(async()=>{throw new Error('Network unavailable');});
 expect(clearAuthTokens).toHaveBeenCalledOnce();
});
it('clears credentials after two seconds even if device cleanup never settles',async()=>{
 vi.useFakeTimers();
 const done=signOutThisBrowser(()=>new Promise<void>(()=>{}));
 await vi.advanceTimersByTimeAsync(1999);
 expect(clearAuthTokens).not.toHaveBeenCalled();
 await vi.advanceTimersByTimeAsync(1);
 await done;
 expect(clearAuthTokens).toHaveBeenCalledOnce();
 expect(vi.getTimerCount()).toBe(0);
});
it('handles device cleanup rejecting after the sign-out deadline',async()=>{
 vi.useFakeTimers();
 let rejectCleanup!: (error: Error)=>void;
 const done=signOutThisBrowser(()=>new Promise<void>((_resolve,reject)=>{rejectCleanup=reject;}));
 await vi.advanceTimersByTimeAsync(2000);
 await done;
 rejectCleanup(new Error('late network failure'));
 await Promise.resolve();
 expect(clearAuthTokens).toHaveBeenCalledOnce();
});

it('removes the previous account\'s sessions page before the next person signs in',async()=>{
 window.history.replaceState({sterlingInfoReturn:'kite'},'', '/kite?account=sessions');
 await signOutThisBrowser(async()=>{});
 expect(window.location.pathname).toBe('/login');
 expect(window.location.search).toBe('?sterling_login=1');
 expect(window.history.state).toEqual({});
});
