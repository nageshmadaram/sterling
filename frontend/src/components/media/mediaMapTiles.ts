/** Raster-only bridge for the opaque players. It cannot request arbitrary URLs,
 * attach credentials, access Sterling APIs or change player/trading state.
 * The host supplies an origin Referer required by OSM's tile usage policy;
 * sandboxed documents cannot supply one, even with img.referrerPolicy. */
export function attachMapTileBridge(getFrame:()=>HTMLIFrameElement|null,isActive:()=>boolean=()=>true){
  const pending=new Map<string,AbortController>();let minute=Date.now(),requests=0,disposed=false;
  const receive=async(event:MessageEvent)=>{
    const frame=getFrame(),v=event.data;
    if(!frame||event.source!==frame.contentWindow||event.origin!=='null'||!v||v.type!=='sterling.map.osm-tile')return;
    if(typeof v.id!=='string'||!/^[a-z0-9-]{1,64}$/.test(v.id))return;
    const id=v.id,target=frame.contentWindow;
    const reply=(data:Record<string,unknown>,transfer:Transferable[]=[])=>{if(!disposed&&getFrame()?.contentWindow===target)target?.postMessage({type:'sterling.map.osm-result',id,...data},'*',transfer);};
    const {z,x,y}=v;
    if(!isActive()||![z,x,y].every(Number.isInteger)||z<0||z>18||x<0||y<0||x>=2**z||y>=2**z||pending.has(id)){reply({ok:false});return;}
    if(Date.now()-minute>60000){minute=Date.now();requests=0;}
    if(pending.size>=6||requests>=120){reply({ok:false});return;}
    requests++;const controller=new AbortController();pending.set(id,controller);const timer=setTimeout(()=>controller.abort(),10000);
    try{
      const response=await fetch(`https://tile.openstreetmap.org/${z}/${x}/${y}.png`,{credentials:'omit',referrerPolicy:'origin',signal:controller.signal});
      if(!response.ok||!response.headers.get('content-type')?.startsWith('image/png'))throw Error('Tile unavailable');
      const reader=response.body?.getReader();if(!reader)throw Error('Tile unavailable');const chunks:Uint8Array[]=[];let size=0;
      for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>1048576){await reader.cancel();throw Error('Tile too large');}chunks.push(value);}
      const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}reply({ok:true,bytes:bytes.buffer},[bytes.buffer]);
    }catch{reply({ok:false});}finally{clearTimeout(timer);pending.delete(id);}
  };
  window.addEventListener('message',receive);
  return ()=>{disposed=true;window.removeEventListener('message',receive);for(const c of pending.values())c.abort();pending.clear();};
}
