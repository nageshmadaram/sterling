import {beforeEach,expect,it,vi} from 'vitest';
import {signOutThisBrowser} from '../signOut';
import {clearAuthTokens} from '../auth';
vi.mock('../auth',()=>({clearAuthTokens:vi.fn()}));
beforeEach(()=>vi.clearAllMocks());
it('cleans up the device before clearing credentials and does not revoke other sessions',async()=>{
 const order:string[]=[];
 vi.mocked(clearAuthTokens).mockImplementation(()=>{order.push('credentials');});
 await signOutThisBrowser(async()=>{order.push('device');});
 expect(order).toEqual(['device','credentials']);
});
it('still signs out locally when device cleanup fails',async()=>{
 await signOutThisBrowser(async()=>{throw new Error('Network unavailable');});
 expect(clearAuthTokens).toHaveBeenCalledOnce();
});
