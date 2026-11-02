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

it('reserves an explicit Delist request when background status reads occupy four frame slots',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 vi.mocked(api.get).mockImplementation(()=>new Promise(()=>{}));
 vi.mocked(api.post).mockResolvedValue({key:'one',name:'One',status:'review',shared_pool_version:1});
 for(let i=1;i<=4;i++)
   handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-'+i,op:'list'},frame);
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-5',op:'list'},frame);
 expect(frame.postMessage).toHaveBeenCalledWith(expect.objectContaining({requestId:'health-5',error:expect.stringMatching(/busy/)}),'*');
 const body={action:'review',key:'one',compact:true,station:{key:'one',name:'One',sources:['https://example.com/one']}};
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-6',op:'action',body},frame);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith(expect.objectContaining({requestId:'health-6',result:expect.objectContaining({status:'review'})}),'*'));
 expect(api.post).toHaveBeenCalledWith('/api/v1/media/tv/health',body);
});


const schemaMismatch=Object.assign(new Error(JSON.stringify([
  {type:'extra_forbidden',loc:['body','station'],msg:'Extra inputs are not permitted'},
  {type:'extra_forbidden',loc:['body','compact'],msg:'Extra inputs are not permitted'},
])),{status:422});
const manualBody={action:'review',key:'channel-one',compact:true,
  station:{key:'channel-one',name:'Channel One',sources:['https://example.com/playlist.m3u8']}};

it('falls back to legacy server without repeated write when channel is already imported',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 vi.mocked(api.post).mockRejectedValueOnce(schemaMismatch).mockResolvedValueOnce({
   total:1,review:[{key:'channel-one',name:'Channel One',reason:'Shared delist reported by a Sterling user'}],shared_pool_version:1,
 });
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-111',op:'action',body:manualBody},frame);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({
   type:'sterling.media.health.result',requestId:'health-111',
   result:expect.objectContaining({key:'channel-one',status:'review',shared_pool_version:1}),
 },'*'));
 expect(api.post).toHaveBeenCalledTimes(2);
 expect(vi.mocked(api.post).mock.calls[0]).toEqual(['/api/v1/media/tv/health',manualBody]);
 expect(vi.mocked(api.post).mock.calls[1]).toEqual(['/api/v1/media/tv/health',{action:'review',key:'channel-one'}]);
});

it('imports only the selected station when older server has not received the catalogue yet',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 const missing=Object.assign(new Error('Station is no longer in the catalogue.'),{status:422});
 vi.mocked(api.post).mockRejectedValueOnce(schemaMismatch).mockRejectedValueOnce(missing)
   .mockResolvedValueOnce({saved:1}).mockResolvedValueOnce({
     total:1,review:[{key:'channel-one',name:'Channel One'}],shared_pool_version:1,
   });
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-112',op:'action',body:manualBody},frame);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith(
   expect.objectContaining({requestId:'health-112',result:expect.objectContaining({status:'review'})}),'*'));
 expect(api.post).toHaveBeenCalledTimes(4);
 expect(vi.mocked(api.post).mock.calls[2]).toEqual(['/api/v1/media/tv/health/catalogue',
   {stations:[manualBody.station]}]);
 expect(vi.mocked(api.post).mock.calls[3]).toEqual(['/api/v1/media/tv/health',
   {action:'review',key:'channel-one'}]);
});

it('acknowledges a legacy shared restore only after the delisted list no longer contains the channel',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 vi.mocked(api.post).mockRejectedValueOnce(schemaMismatch).mockResolvedValueOnce({
   review:[],shared_pool_version:1,total:1,
 });
 handleMediaHealth('radio',{type:'sterling.media.health',kind:'radio',requestId:'health-113',
   op:'action',body:{...manualBody,action:'restore'}},frame);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({
   type:'sterling.media.health.result',requestId:'health-113',
   result:expect.objectContaining({key:'channel-one',status:'available',shared_pool_version:1})
 },'*'));
});

it('does not retry unrelated validation errors or leak station URLs to the mobile toast',async()=>{
 const frame={postMessage:vi.fn()} as unknown as Window;
 const unexpected=Object.assign(new Error(JSON.stringify([{
   type:'value_error',loc:['body','station','sources'],input:'https://secret.example.com/private',
 }])),{status:422});
 vi.mocked(api.post).mockRejectedValueOnce(unexpected);
 handleMediaHealth('tv',{type:'sterling.media.health',kind:'tv',requestId:'health-114',
   op:'action',body:manualBody},frame);
 await vi.waitFor(()=>expect(frame.postMessage).toHaveBeenCalledWith({
   type:'sterling.media.health.result',requestId:'health-114',
   error:'Delist request was rejected by the server. Retry or update the Sterling backend.'
 },'*'));
 expect(api.post).toHaveBeenCalledTimes(1);
});


// The iframe never receives credentials. After an ambiguous write timeout,
// it must ask the authenticated parent for an authoritative database listing
// before acknowledging success or allowing the operator to retry manually.
it('reconciles uncertain delisted saves for the panel, TV and Radio controls',async()=>{
 const {default: source}=await import('../../../../media/stream-health.js?raw');
 expect(source).toContain('async function reconcileManual(k,expectedReview,error)');
 expect(source).toContain("const listing=await request('list')");
 expect(source).toContain("listing.review.some(row=>row.key===k)!==expectedReview");
 expect(source).toContain("if(manual&&key&&await reconcileManual(key,operation==='review',error))");
 expect(source).toContain("if(await reconcileManual(k,!wasDelisted,error))");
 expect(source.match(/if\(await reconcileManual\(k,!wasDelisted,error\)\)/g)).toHaveLength(2);
});

it('serves programme guides in their own lane, not bounced by busy health calls', async () => {
  const frame = { postMessage: vi.fn() } as unknown as Window;
  vi.mocked(api.get).mockImplementation(() => new Promise(() => {}));   // health calls stay busy
  vi.mocked(api.post).mockImplementation(() => new Promise(() => {}));
  for (let i = 0; i < 4; i++) handleMediaHealth('tv', { type: 'sterling.media.health', kind: 'tv', requestId: 'health-' + (100 + i), op: 'list' }, frame);
  handleMediaHealth('tv', { type: 'sterling.media.health', kind: 'tv', requestId: 'health-200', op: 'epg', body: { channel_id: 'A.in', name: 'A' } }, frame);
  expect(api.get).toHaveBeenLastCalledWith('/api/v1/media/tv/epg?channel_id=A.in&name=A');
  expect(vi.mocked(frame.postMessage).mock.calls.some(([m]) => (m as { error?: string }).error?.includes('busy'))).toBe(false);
});
