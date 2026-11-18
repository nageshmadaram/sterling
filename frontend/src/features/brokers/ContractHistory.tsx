import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';

type Contract={contract:string;expiry:string;right:'XX'|'CE'|'PE';strike:number|null;lot_size:number|null};
type Scope={ownerId:string;accountId:string;providerId:string;underlying:string;exchange:'NFO'|'BFO';apiBase:string;allowed:boolean;blocked:boolean;onSave:(fn:()=>Promise<unknown>,message:string)=>Promise<boolean|undefined>};
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
export function ContractHistory({ownerId,accountId,providerId,underlying,exchange,apiBase,allowed,blocked,onSave}:Scope){
  const [kind,setKind]=useState<'future'|'option'>('future'),[expiry,setExpiry]=useState(''),[rows,setRows]=useState<Contract[]>([]),[selected,setSelected]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[from,setFrom]=useState(''),[to,setTo]=useState(''),[interval,setInterval]=useState('day');
  const epoch=useRef(0);
  useEffect(()=>{epoch.current++;setRows([]);setSelected('');setBusy(false);setError('');return()=>{epoch.current++;};},[ownerId,accountId,providerId,underlying,exchange,allowed,kind,expiry]);
  const lookup=async()=>{
    if(!allowed||busy||blocked)return;const current=++epoch.current;setBusy(true);setRows([]);setSelected('');setError('');
    try{
      const result=await api.get<{owner_id:string;account_id:string;broker:string;underlying:string;exchange:string;kind:string;expiry:string|null;contracts:Contract[]}>(apiBase+'/contracts?'+new URLSearchParams({account_id:accountId,underlying,exchange,kind,...(expiry?{expiry}:{})}));
      if(current!==epoch.current)return;
      const validDate=(v:unknown)=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v);
      if(result.owner_id!==ownerId||result.account_id!==accountId||result.broker!==providerId||result.underlying!==underlying||result.exchange!==exchange||result.kind!==kind||result.expiry!==(expiry||null)||!Array.isArray(result.contracts)||!result.contracts.length||result.contracts.length>(kind==='future'?12:1000)||new Set(result.contracts.map(c=>c?.contract)).size!==result.contracts.length||!result.contracts.every(c=>c&&typeof c.contract==='string'&&/^[A-Z0-9&._-]{1,100}$/.test(c.contract)&&validDate(c.expiry)&&c.expiry>=today()&&(!expiry||c.expiry===expiry)&&(kind==='future'?c.right==='XX'&&c.strike===null:['CE','PE'].includes(c.right)&&typeof c.strike==='number'&&Number.isFinite(c.strike)&&c.strike>0)&&(c.lot_size===null||Number.isSafeInteger(c.lot_size)&&c.lot_size>0)))throw new Error('Contract lookup identity or metadata was not confirmed.');
      setRows(result.contracts);
    }catch(cause){if(current===epoch.current)setError(cause instanceof Error?cause.message:'Contract lookup failed.');}
    finally{if(current===epoch.current)setBusy(false);}
  };
  const contract=rows.find(c=>c.contract===selected);
  return <details className="native-contract-history"><summary>Find a contract and save historical OI</summary><p>Look up a currently listed contract directly from this broker. No live chain or futures-curve capture is needed. Up to31 calendar days per request; missing OI remains unavailable.</p>
    <form onSubmit={e=>{e.preventDefault();void lookup();}}>
      <label>Contract type<select aria-label="Contract type" value={kind} onChange={e=>setKind(e.target.value as 'future'|'option')}><option value="future">Futures</option><option value="option">Options</option></select></label>
      <label>Contract lookup expiry{kind==='option'?' (required)':' (optional)'}<input type="date" min={today()} required={kind==='option'} value={expiry} onChange={e=>setExpiry(e.target.value)}/></label>
      <button disabled={!allowed||busy||blocked}>Find verified contracts</button>
    </form>
    {busy&&<p role="status">Checking broker contracts…</p>}{error&&<p role="alert">{error}</p>}
    {rows.length>0&&<form onSubmit={e=>{e.preventDefault();if(!contract||!allowed||busy||blocked)return;const current=++epoch.current;setBusy(true);void onSave(()=>api.post(apiBase+'/contract-history',{account_id:accountId,underlying,exchange,kind,contract:contract.contract,expiry:contract.expiry,right:contract.right,strike:contract.strike,interval,from_date:from,to_date:to}),'Verified contract OI history saved.').finally(()=>{if(current===epoch.current)setBusy(false);});}}>
      <p role="status">{rows.length} currently listed contracts verified · {underlying} / {exchange}. Contract metadata is checked again before saving.</p>
      <label>Verified research contract<select aria-label="Verified research contract" required value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Choose a contract</option>{rows.map(c=><option key={c.contract} value={c.contract}>{c.expiry} · {c.right==='XX'?'Future':c.right+' '+c.strike} · {c.contract}</option>)}</select></label>
      <label>Contract OI from<input type="date" required max={today()} value={from} onChange={e=>setFrom(e.target.value)}/></label><label>Contract OI to<input type="date" required max={today()} value={to} onChange={e=>setTo(e.target.value)}/></label>
      <label>Contract OI interval<select aria-label="Contract OI interval" value={interval} onChange={e=>setInterval(e.target.value)}>{['day','5minute','15minute','60minute'].map(i=><option key={i}>{i}</option>)}</select></label><button disabled={!allowed||busy||blocked||!contract}>Fetch and save contract OI</button>
    </form>}
  </details>;
}
