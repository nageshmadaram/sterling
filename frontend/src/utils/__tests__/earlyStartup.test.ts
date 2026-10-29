import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {consumeEarlyStartup} from '../earlyStartup';
import {setAuthTokens} from '../auth';
// Production Vite pins API_BASE_URL to the same origin; Vitest loads .env.
vi.mock('../auth',async importOriginal=>({...await importOriginal<typeof import('../auth')>(),API_BASE_URL:''}));
let token:string;
beforeEach(()=>{sessionStorage.clear();localStorage.clear();setAuthTokens({access_token:'owner-access',refresh_token:'refresh'});token='owner-access';});
afterEach(()=>{delete window.__sterlingEarlyStartup;vi.useRealTimers();sessionStorage.clear();});
function batch(){return window.__sterlingEarlyStartup={token,started:Date.now(),userId:'owner',used:{},session:Promise.resolve({user_id:'owner'}),preferences:Promise.resolve({initialized:true,values:{sterling_theme:'light'}}),radio:Promise.resolve({document_url:'/api/v1/media/radio/document'})};}
it('consumes verified early responses once without another request',async()=>{batch();expect(await consumeEarlyStartup('session')).toEqual({user_id:'owner'});expect(await consumeEarlyStartup('session')).toBeUndefined();expect(await consumeEarlyStartup('preferences','owner')).toEqual({initialized:true,values:{sterling_theme:'light'}});});
it('does not consume preferences from a different owner',async()=>{batch();expect(await consumeEarlyStartup('preferences','other')).toBeUndefined();expect(await consumeEarlyStartup('preferences','owner')).toBeDefined();});
it('does not reuse an early response after the access token changes',async()=>{batch();setAuthTokens({access_token:'other-access',refresh_token:'other-refresh'});expect(await consumeEarlyStartup('session')).toBeUndefined();});
it('rechecks the token when an in-flight verification finishes',async()=>{let done!:(value:{user_id:string})=>void;batch().session=new Promise(resolve=>done=resolve);const result=consumeEarlyStartup('radio');setAuthTokens({access_token:'other-access',refresh_token:'other-refresh'});done({user_id:'owner'});expect(await result).toBeUndefined();});
it('falls back after early results expire',async()=>{batch().started=Date.now()-10001;expect(await consumeEarlyStartup('session')).toBeUndefined();});
it('works without an HTML early bootstrap, including development and explicit sign-in',async()=>{expect(await consumeEarlyStartup('session')).toBeUndefined();});
