import {afterEach,expect,it,vi} from 'vitest';
import {clearPendingMfa,PENDING_MFA_KEY,readPendingMfa,savePendingMfa} from '../pendingMfa';
const challenge={challenge_token:'synthetic-ticket',requires_totp:true as const,setup_required:false};
afterEach(()=>{sessionStorage.clear();vi.restoreAllMocks();});
it('stores only a bounded same-tab continuation and never extends its expiry',()=>{
 const now=Date.now();vi.spyOn(Date,'now').mockReturnValue(now);savePendingMfa(challenge);const first=readPendingMfa()!;
 expect(first.challenge_token).toBe(challenge.challenge_token);expect(first.expires_at).toBeLessThanOrEqual(now+600_001);
 vi.spyOn(Date,'now').mockReturnValue(now+60_000);savePendingMfa(challenge);
 expect(readPendingMfa()!.expires_at).toBe(first.expires_at);
 expect(Object.keys(JSON.parse(sessionStorage.getItem(PENDING_MFA_KEY)!)).sort()).toEqual(['challenge_token','expires_at','requires_totp','setup_required']);
 expect(localStorage.getItem(PENDING_MFA_KEY)).toBeNull();
});
it('uses the earlier server expiry as a UI limit without authenticating the decoded ticket',()=>{
 const expires=Math.floor(Date.now()/1000)+90;
 savePendingMfa({...challenge,challenge_token:'synthetic.'+btoa(JSON.stringify({exp:expires}))+'.signature'});
 expect(readPendingMfa()!.expires_at).toBe(expires*1000);
});
it.each(['{bad json',JSON.stringify({...challenge,expires_at:1}),JSON.stringify({...challenge,expires_at:Date.now()+99999999}),JSON.stringify({...challenge,requires_totp:false,expires_at:Date.now()+1000})])('clears malformed, expired or invalid continuation: %s',raw=>{
 sessionStorage.setItem(PENDING_MFA_KEY,raw);expect(readPendingMfa()).toBeNull();expect(sessionStorage.getItem(PENDING_MFA_KEY)).toBeNull();
});
it('clears explicitly and tolerates unavailable storage',()=>{
 savePendingMfa(challenge);clearPendingMfa();expect(readPendingMfa()).toBeNull();
 vi.spyOn(Storage.prototype,'getItem').mockImplementation(()=>{throw Error('Storage unavailable');});
 expect(()=>savePendingMfa(challenge)).not.toThrow();expect(readPendingMfa()).toBeNull();
});
