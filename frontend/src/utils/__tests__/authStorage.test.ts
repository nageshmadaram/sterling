import {afterEach,expect,it,vi} from 'vitest';
import {getAccessToken,getRefreshToken,setAuthTokens} from '../auth';

afterEach(()=>{vi.restoreAllMocks();sessionStorage.clear();localStorage.clear();});

it('keeps a verified same-tab session if remembered storage runs out of space',()=>{
 localStorage.setItem('sterling.auth.remember','1');
 const original=Storage.prototype.setItem;
 vi.spyOn(Storage.prototype,'setItem').mockImplementation(function(this:Storage,key:string,value:string){
  if(this===localStorage)throw new Error('QuotaExceededError');
  return original.call(this,key,value);
 });
 expect(()=>setAuthTokens({access_token:'synthetic-access',refresh_token:'synthetic-refresh'})).not.toThrow();
 expect(getAccessToken()).toBe('synthetic-access');
 expect(getRefreshToken()).toBe('synthetic-refresh');
 expect(sessionStorage.getItem('sterling.auth.access')).toBe('synthetic-access');
 expect(localStorage.getItem('sterling.auth.access')).toBeNull();
});

it('does not persist tokens when Remember this device is not selected',()=>{
 localStorage.setItem('sterling.auth.remember','0');
 setAuthTokens({access_token:'short-lived',refresh_token:'short-lived-refresh'});
 expect(localStorage.getItem('sterling.auth.access')).toBeNull();
 expect(localStorage.getItem('sterling.auth.refresh')).toBeNull();
 expect(sessionStorage.getItem('sterling.auth.access')).toBe('short-lived');
});
