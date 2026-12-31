import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {pcrPrice} from './PcrCompactSignalCard';

type Asset='index'|'stock';
type Signal={id:number;underlying:string;symbol:string;side:'call'|'put';strike:number;expiry:string;
 exchange:'NFO'|'BFO';signal_ms:number;entry_reference:number;max_entry:number};
type Group={rows:Signal[];total:number;page:number};
type History=Record<Asset,Group>&{account_id:string;day:string;previous_day?:string;provider:'kite';page_size:number;
 qualified:false;live_entry_authorized:false};
const dateIST=(ms:number)=>new Date(ms+19800000).toISOString().slice(0,10);
const groups=['index','stock'] as const;
const positive=(n:number)=>Number.isFinite(n)&&n>0;
function verified(x:History,account:string,day:string,pages:Record<Asset,number>){
 if(!x||x.account_id!==account||x.day!==day||x.provider!=='kite'||x.qualified!==false||
    x.live_entry_authorized!==false||x.page_size!==40)return false;
 return groups.every(asset=>{
  const g=x[asset];
  return g&&g.page===pages[asset]&&Number.isSafeInteger(g.total)&&g.total>=0&&Array.isArray(g.rows)&&
   g.rows.length===Math.min(x.page_size,Math.max(0,g.total-g.page*x.page_size))&&
   g.rows.every(r=>r&&Number.isSafeInteger(r.id)&&r.id>0&&typeof r.underlying==='string'&&r.underlying&&
    typeof r.symbol==='string'&&r.symbol&&['NFO','BFO'].includes(r.exchange)&&['call','put'].includes(r.side)&&
    /^\d{4}-\d\d-\d\d$/.test(r.expiry)&&Number.isSafeInteger(r.signal_ms)&&dateIST(r.signal_ms)===day&&
    positive(r.strike)&&positive(r.entry_reference)&&positive(r.max_entry)&&r.entry_reference<=r.max_entry);
 });
}

export function PcrBoardHistory({account,now,open}:{account:string;now:number;open:boolean}){
 const today=dateIST(now);
 const [selected,setSelected]=useState('');
 const [search,setSearch]=useState('');
 return <HistoryDay key={JSON.stringify([account,selected||today])} {...{account,today,open,search,setSearch,selected,setSelected}} depth={0}/>;
}

type DayProps={account:string;today:string;open:boolean;search:string;setSearch:(s:string)=>void;
 selected:string;setSelected:(s:string)=>void;depth:number};
function HistoryDay(props:DayProps){
 const {account,today,open,search,setSearch,selected,setSelected,depth}=props;
 const [more,setMore]=useState(false);
 const [pages,setPages]=useState({index:0,stock:0});
 const day=selected||today;
 const symbol=search.trim().toUpperCase();
 const result=useQuery({
  queryKey:['pcr-board-history',account,day,symbol,pages.index,pages.stock,open],
  queryFn:async()=>{
   const query=new URLSearchParams({account_id:account,day,symbol,index_page:String(pages.index),stock_page:String(pages.stock)});
   const x=await api.get<History>('/api/v1/kite/research-workspace/pcr/board-history?'+query);
   if(!verified(x,account,day,pages))throw Error('Unverified saved signals');
   return x;
  },
  retry:false,gcTime:0,refetchInterval:open&&day===today&&!pages.index&&!pages.stock?30000:false,
 });
 const data=result.isError?undefined:result.data;
 const prior=data?.previous_day;
 const older=prior&&/^\d{4}-\d{2}-\d{2}$/.test(prior)&&prior<day?prior:null;
 function reset(){setPages({index:0,stock:0});}
 return <><section className="pcr-market pcr-day" aria-label={depth?day:"Extended PCR signal history"}>
  <header><strong>{day===today?'Today':day} · Research</strong>
   <button type="button" disabled={result.isFetching} onClick={()=>void result.refetch()}>Refresh</button>
  </header>
  {!depth&&<div className="pcr-day-filters">
   <input aria-label="Signal date in India" type="date" max={today} value={day}
    onChange={e=>{setSelected(e.target.value===today?'':e.target.value);reset();}}/>
   <input aria-label="Search saved signals" type="search" maxLength={64} placeholder="Search symbol" value={search}
    onChange={e=>{setSearch(e.target.value);reset();}}/>
  </div>}
  {result.isError?<p role="alert">Unable to load saved signals. Try Refresh.</p>:null}
  {!data?result.isError?null:<p>Loading saved signals…</p>:
  <div className="pcr-market-columns">{groups.map(asset=>{
    const group=data[asset],title=asset==='index'?'Indices':'Stocks';
    const offset=group.page*data.page_size;
    return <section key={asset} aria-label={'Saved '+title.toLowerCase()}>
     <h3>{title}<small>{group.total} saved</small></h3>
     {!group.total&&<p>{symbol?'No matching signals.':'No signals saved for this date.'}</p>}
     {group.rows.map(r=><details key={r.id}>
      <summary><span><b>{r.underlying} · {r.strike} {r.side==='call'?'CE':'PE'}</b>
       <time dateTime={new Date(r.signal_ms).toISOString()}>{new Date(r.signal_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'})}</time></span>
       <small>{r.exchange} · Expiry {r.expiry} · Entry ₹{pcrPrice(r.entry_reference)}</small></summary>
      <p>{r.symbol} · Maximum entry ₹{pcrPrice(r.max_entry)} · Research only</p>
     </details>)}
     {group.total>data.page_size&&<header>
      <button type="button" disabled={!group.page} onClick={()=>setPages({...pages,[asset]:group.page-1})}>Newer</button>
      <small>{offset+1}–{offset+group.rows.length} of {group.total}</small>
      <button type="button" disabled={offset+group.rows.length>=group.total} onClick={()=>setPages({...pages,[asset]:group.page+1})}>Older</button>
     </header>}
    </section>;
  })}</div>}
 </section>
 {older&&(depth<2||more?<HistoryDay {...props} key={older} selected={older} depth={depth+1}/>:
   <button type="button" onClick={()=>setMore(true)}>Show older signals</button>)}
 </>;
}
