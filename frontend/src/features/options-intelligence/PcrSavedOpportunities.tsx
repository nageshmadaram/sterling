import {useRef,useState} from 'react';
import {api} from '../../utils/api';
import {PcrLifecycleCard,validLifecycle,type LifecycleResult} from './PcrLifecycle';
type Strategy='All'|'Scalp'|'Intraday'|'BTST'|'Expiry'|'Dual';
type Asset='All'|'index'|'stock'|'unknown';
type Row={id:string;created_ms:number;strategy:'Intraday';subtype:'continuation';instrument_class:'unknown';
 underlying:string;exchange:'NFO'|'BFO';expiry:string;status:'candidate'|'wait';qualified:false;live:false;
 request:Record<string,unknown>;later_snapshot_ids:string[];result:Omit<LifecycleResult,'decision'>};
type Index={account_id:string;rows:Row[];truncated:boolean;coverage:string;qualified_count:number;connected_strategies:string[];market_wide:false};
const base='/api/v1/kite/research-workspace/pcr/opportunities';
const id=(s:unknown)=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
function validRow(r:Row,account:string){
  if(!r||!id(r.id)||!Number.isSafeInteger(r.created_ms)||r.created_ms<=0||r.strategy!=='Intraday'||
      r.subtype!=='continuation'||r.instrument_class!=='unknown'||r.qualified!==false||r.live!==false||
      typeof r.underlying!=='string'||!r.underlying||!['NFO','BFO'].includes(r.exchange)||
      typeof r.expiry!=='string'||!['candidate','wait'].includes(r.status)||!r.request||
      r.request.account_id!==account||r.request.underlying!==r.underlying||r.request.exchange!==r.exchange||
      r.request.expiry!==r.expiry||r.request.mode!=='continuation'||
      !Array.isArray(r.later_snapshot_ids)||r.later_snapshot_ids.length>117||
      !r.later_snapshot_ids.every(id)||new Set(r.later_snapshot_ids).size!==r.later_snapshot_ids.length||
      !r.result||('decision' in r.result))return false;
  if(r.status==='candidate'?!r.result.card:r.result.card!==null)return false;
  return validLifecycle({account_id:account,underlying:r.underlying,exchange:r.exchange,
    request:r.request,later_snapshot_ids:r.later_snapshot_ids,result:{...r.result,decision:undefined}},
    r.request,undefined,r.later_snapshot_ids);
}
export function validOpportunityIndex(x:Index,account:string){
  try{return x.account_id===account&&x.market_wide===false&&x.qualified_count===0&&
    x.coverage==='saved_historical_results_only'&&typeof x.truncated==='boolean'&&
    Array.isArray(x.connected_strategies)&&x.connected_strategies.length===1&&x.connected_strategies[0]==='Intraday'&&
    Array.isArray(x.rows)&&x.rows.length<=50&&x.rows.every(r=>validRow(r,account))&&new Set(x.rows.map(r=>r.id)).size===x.rows.length;
  }catch{return false;}
}
export function filterOpportunities(rows:Row[],strategy:Strategy,asset:Asset,includeWait:boolean){
 return rows.filter(r=>(strategy==='All'||r.strategy===strategy)&&(asset==='All'||r.instrument_class===asset)&&(includeWait||r.status!=='wait'));
}

export function PcrSavedOpportunities({account,strategy}:{account:string;strategy:Strategy}){
  const [index,setIndex]=useState<Index|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [asset,setAsset]=useState<Asset>('All'),[wait,setWait]=useState(false),[comfy,setComfy]=useState(false);
  const lock=useRef(false);
  async function load(){
    if(lock.current)return;
    lock.current=true;setBusy(true);setIndex(null);setError('');
    try{
      const x=await api.get<Index>(base+'?'+new URLSearchParams({account_id:account}));
      if(!validOpportunityIndex(x,account))throw new Error('Saved opportunity scope or evidence not verified');
      setIndex(x);
    }catch(e){setError(e instanceof Error?e.message:'Saved opportunity archive unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  const rows=filterOpportunities(index?.rows??[],strategy,asset,wait);
  return <section className="pcr-coverage" aria-label="Saved historical opportunities">
    <h4>Saved historical opportunities</h4>
    <p>Account archive, not live signals. Only continuation is connected. Other horizons have no published evaluator yet. Instrument class is unknown until verified metadata is available.</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>{index?'Refresh saved opportunities':'Load saved opportunities'}</button>
    {error&&<p role="alert">{error}</p>}
    {index&&<>
      <nav aria-label="Saved opportunity instrument class">
        {([['All','All instruments'],['index','Indices'],['stock','Stocks'],['unknown','Unknown class']] as const).map(([v,label])=><button key={v} type="button" aria-pressed={asset===v} onClick={()=>setAsset(v)}>{label}</button>)}
      </nav>
      <label><input type="checkbox" checked={wait} onChange={e=>setWait(e.target.checked)}/> Include WAIT</label>
      <button type="button" aria-pressed={comfy} onClick={()=>setComfy(v=>!v)}>{comfy?'Compact':'Comfy'} view</button>
      <p role="status">{rows.length} matching / {index.rows.length} loaded · 0 qualified{index.truncated?' · Latest 50 saved results only':''}</p>
      {strategy!=='All'&&strategy!=='Intraday'&&<p>{strategy} publication adapter not connected.</p>}
      {!rows.length&&<p>No matching saved research outcomes.</p>}
      {rows.map(r=><div key={r.id}>
        <PcrLifecycleCard result={{...r.result,decision:undefined}} comfy={comfy}/>
        <details><summary>Saved research provenance · {r.id.slice(0,12)}</summary><p>{r.underlying} · {r.exchange} · {r.expiry} · Unknown instrument class</p>
        <pre>{JSON.stringify({identity:r.id,request:r.request,later_snapshot_ids:r.later_snapshot_ids},null,2)}</pre></details>
      </div>)}
    </>}
  </section>;
}
