import {afterEach,expect,it,vi} from 'vitest';
import {handleMediaHealth} from '../mediaHealthBridge';
import {api} from '../../../utils/api';
vi.mock('../../../utils/api',()=>({api:{get:vi.fn(),post:vi.fn()}}));
afterEach(()=>vi.clearAllMocks());
it('routes only to the authenticated workspace health endpoint and returns no credentials',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;vi.mocked(api.get).mockResolvedValue({total:3,review:[]});
 expect(handleMediaHealth('radio',{type:'sterling.media.health',kind:'radio',requestId:'health-1',op:'list'},frame)).toBe(true);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({type:'sterling.media.health.result',requestId:'health-1',result:{total:3,review:[]}},'*'));
 expect(api.get).toHaveBeenCalledWith('/api/v1/media/radio/health');
});
it.each([{kind:'tv',op:'list'},{kind:'radio',op:'delete'},{kind:'radio',op:'sync',requestId:'../../private'},{kind:'radio',op:'sync',body:'a'.repeat(512001)}])('rejects mismatched or malformed messages before calling APIs',extra=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 handleMediaHealth('radio',{type:'sterling.media.health',requestId:'health-2',...extra},frame);
 expect(api.get).not.toHaveBeenCalled();expect(api.post).not.toHaveBeenCalled();
});
it('sends catalogue batches to a fixed route, not an iframe-selected URL',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;vi.mocked(api.post).mockResolvedValue({saved:1});const body={stations:[{key:'x',name:'Station',sources:['https://example.com/x']}]};
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-3',op:'sync',url:'/api/v1/orders',body},frame);
 expect(api.post).toHaveBeenCalledWith('/api/v1/media/tv/health/catalogue',body);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalled());
});

it('EPG requests stay on the fixed read-only route and report a missing backend endpoint',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 const missing=Object.assign(new Error('Not Found'),{status:404});
 vi.mocked(api.get).mockRejectedValue(missing);
 expect(handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-9',
   op:'epg',body:{channel_id:'TV9Telugu.in',name:'TV9 Telugu',url:'https://untrusted.invalid/epg.xml'}},frame)).toBe(true);
 expect(api.get).toHaveBeenCalledWith('/api/v1/media/tv/epg?channel_id=TV9Telugu.in&name=TV9%20Telugu');
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({
   type:'sterling.media.health.result',requestId:'health-9',
   error:'Programme guide API is not installed on this Sterling host. Backend update required.'
 },'*'));
});


it('accepts an interactive delist despite four concurrent background reads, and rejects excess reads immediately',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 vi.mocked(api.get).mockImplementation(()=>new Promise(()=>{}));
 vi.mocked(api.post).mockResolvedValue({key:'channel-1',status:'review',name:'News',reason:'Moved manually'});
 for(let n=1;n<=4;n++)
   expect(handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-'+n,op:'list'},frame)).toBe(true);
 expect(handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-5',op:'list'},frame)).toBe(true);
 expect(frame.postMessage).toHaveBeenCalledWith(expect.objectContaining({requestId:'health-5',error:expect.stringMatching(/busy/)}),'*');
 const body={action:'review',key:'channel-1',compact:true,station:{key:'channel-1',name:'News',sources:['https://example.com/live.m3u8']}};
 expect(handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-6',op:'action',body},frame)).toBe(true);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({type:'sterling.media.health.result',requestId:'health-6',result:{key:'channel-1',status:'review',name:'News',reason:'Moved manually'}},'*'));
 expect(api.post).toHaveBeenCalledWith('/api/v1/media/tv/health',body);
});
