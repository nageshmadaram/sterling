import {api} from '../../utils/api';
import type {MediaKind} from './mediaBridge';
const inflight=new WeakMap<Window,number>();
/** Caller must first verify event.source is its frame and origin is opaque. */
export function handleMediaHealth(kind:MediaKind,message:unknown,frame:Window):boolean {
  if(!message||typeof message!=='object')return false;
  const data=message as Record<string,unknown>;
  if(data.type!=='sterling.media.health')return false;
  if(data.kind!==kind||typeof data.requestId!=='string'||!/^health-[0-9]+$/.test(data.requestId)||!['list','sync','action','epg'].includes(String(data.op)))return true;
  // Reserve capacity for an explicit user action when background catalogue,
  // status polling and guide requests already occupy normal frame slots.
  const active=inflight.get(frame)||0;
  if(active>=(data.op==='action'?6:4)){
    frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,
      error:'Media service is busy. Retry the action.'},'*');
    return true;
  }
  let size:number;try{size=JSON.stringify(data).length;}catch{return true;}
  if(size>512000)return true;
  inflight.set(frame,(inflight.get(frame)||0)+1);
  const path=`/api/v1/media/${kind}/health`;
  // Only TV may request EPG. Never proxy a frame-supplied URL or unauthenticated payload.
  if(data.op==='epg'){
    const body=data.body;
    if(kind!=='tv'||!body||typeof body!=='object'||Array.isArray(body)){
      inflight.set(frame,Math.max(0,(inflight.get(frame)||1)-1));return true;
    }
    const params=body as Record<string,unknown>;
    const channelId=typeof params.channel_id==='string'?params.channel_id:'';
    const name=typeof params.name==='string'?params.name:'';
    if(channelId.length>160||name.length>160||!(channelId.trim()||name.trim())){
      inflight.set(frame,Math.max(0,(inflight.get(frame)||1)-1));return true;
    }
    void api.get('/api/v1/media/tv/epg?channel_id='+encodeURIComponent(channelId)+'&name='+encodeURIComponent(name))
      .then(result=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,result},'*'))
      .catch(error=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,
        error:(error?.status===404?'Programme guide API is not installed on this Sterling host. Backend update required.':error?.message||'Programme guide unavailable.')},'*'))
      .finally(()=>inflight.set(frame,Math.max(0,(inflight.get(frame)||1)-1)));
    return true;
  }
  const job=data.op==='list'?api.get(path):api.post(path+(data.op==='sync'?'/catalogue':''),data.body);
  void job.then(result=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,result},'*'))
    .catch(error=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,error:error.message||'Stream checks could not be reached.'},'*'))
    .finally(()=>inflight.set(frame,Math.max(0,(inflight.get(frame)||1)-1)));
  return true;
}
