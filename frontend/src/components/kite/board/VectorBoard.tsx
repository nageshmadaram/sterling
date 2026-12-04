import React,{useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {useKiteStatus} from '../../../hooks/useKite';
import {VectorSignalCard,type VectorSignalView} from './VectorSignalCard';
import './ApexBoard.css';

type Status={mode:'RESEARCH'|'SIGNALS';live_execution:false;publication_ready:boolean;
  account_scope:string|null;account_id:string|null;capture_connected:boolean;server_now_ms:number;
  phase?:string;history_state?:string;research_references?:VectorSignalView[];
  max_quote_age_ms?:number;reason?:string;signals:VectorSignalView[]};
const reasons:Record<string,string>={
  VALIDATION_REQUIRED:'Signal validation pending.',
  RESEARCH_PROVISIONING_REQUIRED:'Research scanner not provisioned.',
  ACCOUNT_CHANGED:'Account changed. Refreshing scanner status.',
  REAL_WORKSPACE_REQUIRED:'Open the real market-data workspace.',
  MARKET_DATA_ACCOUNT_REQUIRED:'Connect a market-data account.',
  MARKET_DATA_LOGIN_REQUIRED:'Reconnect your broker account.',
};
const denied=(e:unknown)=>[401,403].includes((e as {status?:number}|null)?.status??0);

/** Read-only signals board. Research rows are never actionable cards. */
export function VectorBoard(){
  const [asset,setAsset]=useState<'ALL'|'STOCK'|'INDEX'>('ALL');
  const [horizon,setHorizon]=useState<'ALL'|VectorSignalView['horizon']>('ALL');
  const broker=useKiteStatus();
  const accountId=broker.isSuccess&&!broker.isError?broker.data.account_id:null;
  const q=useQuery({queryKey:['vector-signal-status',accountId],enabled:!!accountId,queryFn:({signal})=>
    api.get<Status>('/api/v1/vector/signals/status?account_id='+encodeURIComponent(accountId??''),{signal}),retry:false,gcTime:0,
    refetchOnMount:'always',refetchInterval:query=>denied(query.state.error)?false:2000});
  const s=accountId&&q.isSuccess&&q.isFetchedAfterMount&&!q.isError&&q.data.account_id===accountId?q.data:undefined;
  const ready=s?.mode==='SIGNALS'&&s.publication_ready===true&&
    s.live_execution===false&&!!s.account_scope&&s.capture_connected===true&&
    Number.isFinite(s.server_now_ms)&&typeof s.max_quote_age_ms==='number'&&
    Number.isFinite(s.max_quote_age_ms)&&s.max_quote_age_ms>0;
  const sourceRows=ready?s?.signals:s?.mode==='RESEARCH'?s.research_references:[];
  const rows=Array.isArray(sourceRows)?sourceRows.filter(x=>
    x.accountScope===s?.account_scope&&(ready?x.researchOnly!==true:x.researchOnly===true)&&
    (asset==='ALL'||x.asset===asset)&&(horizon==='ALL'||x.horizon===horizon)):[];
  return <section className="apex-board" aria-label="Vector option signals">
    <header className="apx-header">
      <div className="apx-header-top"><div><div className="apx-eyebrow">Stock &amp; index options</div>
        <h2 className="apx-title">Vector signals</h2></div>
        <span className="apx-status" data-tone={ready?'good':'neutral'}>{ready?'Signals active':s?.phase==='RUNNING'?'Research running':'Not active'}</span>
      </div>
      <p className="apx-mode-note">Signals only · No automatic orders</p>
    </header>
    <div className="apx-section" style={{display:'flex',gap:8,flexWrap:'wrap'}}>
      <label>Market <select aria-label="Filter market" value={asset} onChange={e=>setAsset(e.target.value as typeof asset)}>
        <option value="ALL">All</option><option value="STOCK">Stocks</option><option value="INDEX">Indices</option>
      </select></label>
      <label>Mode <select aria-label="Filter holding mode" value={horizon} onChange={e=>setHorizon(e.target.value as typeof horizon)}>
        <option value="ALL">All</option><option value="INTRADAY">Intraday</option><option value="BURST">Burst</option><option value="SWING">Swing</option><option value="BTST">BTST</option>
      </select></label>
    </div>
    <div className="apx-section">
      {!ready&&<div className="apx-empty" role="status"><strong>{q.isError?'Signal service unavailable':!accountId?'Select a market-data account.':s?reasons[s.reason??'']??'Signal publication unavailable.':'Checking signal status…'}</strong><span>No actionable signals published.{s?.history_state==='UNAVAILABLE'?' Research history unavailable.':''}</span></div>}
      {ready&&!rows.length&&<div className="apx-empty" role="status"><strong>No qualifying signals</strong></div>}
      {!ready&&rows.length>0&&<p className="apx-mode-note">Recorded research references · not live instructions</p>}
      {rows.map(row=><VectorSignalCard key={row.signalId} signal={row} accountScope={s!.account_scope!}
          serverNowMs={s!.server_now_ms} maxQuoteAgeMs={s!.max_quote_age_ms??0}/>)}
    </div>
  </section>;
}
