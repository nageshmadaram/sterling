import {api} from '../../utils/api';
import type {MediaKind} from './mediaBridge';
const inflight=new WeakMap<Window,number>();

/** Old backend workers reject compact/station with HTTP 422 extra_forbidden.
 * Only this precise schema mismatch permits a compatibility retry. Never
 * retry on a timeout, auth failure, ambiguous network error or a generic 422. */
function unsupportedManualActionFields(error:unknown):boolean {
  const failure=error as {status?:number;message?:string}|null;
  if(failure?.status!==422)return false;
  try{
    const detail=JSON.parse(failure.message||'');
    return Array.isArray(detail)&&detail.some((row:unknown)=>{
      const item=row as {type?:string;loc?:unknown}|null;
      return item?.type==='extra_forbidden'&&Array.isArray(item.loc)&&
        item.loc[0]==='body'&&['station','compact'].includes(String(item.loc[1]));
    });
  }catch{return false;}
}

function stationNotImported(error:unknown):boolean {
  const failure=error as {status?:number;message?:string}|null;
  return failure?.status===422&&/station is no longer in the catalogue/i.test(failure.message||'');
}

/** Preserve old server's tenant-scoped persistence instead of waiting for a
 * backend restart. A legacy acknowledgement is a full health listing, so
 * convert it to the compact row expected by current TV/Radio players. */
async function legacyManualAction(path:string,body:Record<string,unknown>):Promise<unknown>{
  const action=body.action;
  const key=body.key;
  if(!['review','restore'].includes(String(action))||typeof key!=='string'||!key)
    throw new Error('Invalid stream selection.');
  const raw=body.station;
  const station=raw&&typeof raw==='object'&&!Array.isArray(raw)?raw as Record<string,unknown>:null;
  if(station&&station.key!==key)throw new Error('Stream identity does not match the requested action.');
  const payload={action,key};
  let response:unknown;
  try{
    response=await api.post(path,payload);
  }catch(error){
    if(!stationNotImported(error)||!station)throw error;
    // Import only the selected stream, never an entire catalogue. The
    // authenticated endpoint validates sources, quotas and ownership.
    await api.post(path+'/catalogue',{stations:[station]});
    response=await api.post(path,payload);
  }
  if(!response||typeof response!=='object'||!Array.isArray((response as {review?:unknown}).review))
    throw new Error('Stream change could not be confirmed. Try again.');
  const listing=response as {review:Array<{key?:string;name?:string;reason?:string}>;shared_pool_version?:number};
  const entry=listing.review.find(row=>row.key===key);
  return {key,name:entry?.name||station?.name||'Channel',status:entry?'review':'available',
    reason:entry?.reason||(entry?'Moved manually':'Restored by Sterling user'),
    shared_pool_version:listing.shared_pool_version};
}

/** UI never needs internal validation JSON (which can contain stream URLs). */
function safeHealthError(error:unknown):string{
  const failure=error as {status?:number;message?:string}|null;
  if(failure?.status===422)return 'Delist request was rejected by the server. Retry or update the Sterling backend.';
  const message=failure?.message||'Stream checks could not be reached.';
  return message.length>240||message.includes('https://')||message.includes('http://')?
    'Stream request failed. Please retry.':message;
}
const guideInflight=new WeakMap<Window,number>();
/** Only TV may request EPG. Never proxy a frame-supplied URL or unauthenticated payload. */
function handleGuide(kind:MediaKind,data:Record<string,unknown>,frame:Window):boolean {
  const reply=(payload:Record<string,unknown>)=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,...payload},'*');
  const body=data.body;
  if(kind!=='tv'||!body||typeof body!=='object'||Array.isArray(body))return true;
  const params=body as Record<string,unknown>;
  const channelId=typeof params.channel_id==='string'?params.channel_id:'';
  const name=typeof params.name==='string'?params.name:'';
  if(channelId.length>160||name.length>160||!(channelId.trim()||name.trim()))return true;
  if((guideInflight.get(frame)||0)>=6){reply({error:'Programme guide is busy. Retry shortly.'});return true;}
  guideInflight.set(frame,(guideInflight.get(frame)||0)+1);
  void api.get('/api/v1/media/tv/epg?channel_id='+encodeURIComponent(channelId)+'&name='+encodeURIComponent(name))
    .then(result=>reply({result}))
    .catch(error=>reply({error:(error?.status===404?'Programme guide API is not installed on this Sterling host. Backend update required.':error?.message||'Programme guide unavailable.')}))
    .finally(()=>guideInflight.set(frame,Math.max(0,(guideInflight.get(frame)||1)-1)));
  return true;
}
/** Caller must first verify event.source is its frame and origin is opaque. */
export function handleMediaHealth(kind:MediaKind,message:unknown,frame:Window):boolean {
  if(!message||typeof message!=='object')return false;
  const data=message as Record<string,unknown>;
  if(data.type!=='sterling.media.health')return false;
  if(data.kind!==kind||typeof data.requestId!=='string'||!/^health-[0-9]+$/.test(data.requestId)||!['list','sync','action','epg'].includes(String(data.op)))return true;
  // Programme guides have their own lane (the player sends at most 3 at once), so
  // health polling and catalogue sync can no longer bounce them as "busy".
  if(data.op==='epg')return handleGuide(kind,data,frame);
  // Background status/catalogue calls must not silently starve a Delist tap.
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
  const job=data.op==='list'?api.get(path):api.post(path+(data.op==='sync'?'/catalogue':''),data.body);
  const compatibleJob=data.op==='action'&&data.body&&typeof data.body==='object'&&!Array.isArray(data.body)
    ?job.catch(async error=>{
        if(!unsupportedManualActionFields(error))throw error;
        return legacyManualAction(path,data.body as Record<string,unknown>);
      })
    :job;
  void compatibleJob.then(result=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,result},'*'))
    .catch(error=>frame.postMessage({type:'sterling.media.health.result',requestId:data.requestId,error:safeHealthError(error)},'*'))
    .finally(()=>inflight.set(frame,Math.max(0,(inflight.get(frame)||1)-1)));
  return true;
}
