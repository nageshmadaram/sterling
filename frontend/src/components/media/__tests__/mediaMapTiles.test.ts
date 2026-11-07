import {afterEach,expect,it,vi} from 'vitest';
import {attachMapTileBridge} from '../mediaMapTiles';
let stop=()=>{};
afterEach(()=>{stop();document.body.replaceChildren();vi.restoreAllMocks();});
function bridge(){const frame=document.createElement('iframe');document.body.append(frame);const post=vi.spyOn(frame.contentWindow!,'postMessage');stop=attachMapTileBridge(()=>frame);const send=(data:unknown,source:MessageEventSource=frame.contentWindow!,origin='null')=>window.dispatchEvent(new MessageEvent('message',{source,origin,data}));return {frame,post,send};}
it('accepts raster coordinates only, omits credentials and sends an origin referrer',async()=>{
 const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(new Uint8Array([137,80,78,71]),{headers:{'content-type':'image/png'}}));const {send,post}=bridge();send({type:'sterling.map.osm-tile',id:'tile-1',z:2,x:2,y:1,url:'https://evil.invalid',token:'private'});
 await vi.waitFor(()=>expect(post).toHaveBeenCalled());expect(fetcher).toHaveBeenCalledWith('https://tile.openstreetmap.org/2/2/1.png',expect.objectContaining({credentials:'omit',referrerPolicy:'origin'}));expect(post.mock.calls[0][0]).toMatchObject({type:'sterling.map.osm-result',id:'tile-1',ok:true});expect(post.mock.calls[0][0]).not.toHaveProperty('token');
});
it('refuses forged origins, other frames, invalid coordinates and arbitrary URLs',()=>{
 const fetcher=vi.spyOn(globalThis,'fetch');const {send}=bridge(),base={type:'sterling.map.osm-tile',id:'tile-2',z:1,x:1,y:1};send(base,window);send(base,undefined,'https://evil.invalid');for(const bad of [{z:19},{x:-1},{x:2},{y:2},{z:1.5},{id:'x'.repeat(65)}])send({...base,...bad});expect(fetcher).not.toHaveBeenCalled();
});
it('bounds response size and reports missing tiles without leaking server details',async()=>{
 const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(new Uint8Array(1048577),{headers:{'content-type':'image/png'}}));const {send,post}=bridge();send({type:'sterling.map.osm-tile',id:'tile-3',z:0,x:0,y:0});await vi.waitFor(()=>expect(post).toHaveBeenCalledWith({type:'sterling.map.osm-result',id:'tile-3',ok:false},'*',[]));expect(fetcher).toHaveBeenCalledOnce();
});
