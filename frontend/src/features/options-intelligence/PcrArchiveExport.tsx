import {useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';
const kinds=['snapshots','receipts','streams','recordings','studies','opportunities'] as const;
type Kind=typeof kinds[number];
type Inventory={version:string;account_id:string;counts:Record<Kind,number>;retention:string;deletion_supported:false;backup_verified:false;acquisition_authorized:false};
type Page={version:string;account_id:string;kind:Kind;records:{record:object;sha256:string}[];next_cursor:string|null;page_sha256:string;backup_verified:false;page_snapshot_only:true};
const hash=(s:unknown)=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const base='/api/v1/kite/research-workspace/pcr';
export function PcrArchiveExport({account}:{account:string}){
 const [inventory,setInventory]=useState<Inventory|null>(null),[kind,setKind]=useState<Kind>('snapshots'),[cursor,setCursor]=useState<string|null>('');
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const active=useRef(true),lock=useRef(false),scope=useRef(account);scope.current=account;
 useEffect(()=>{active.current=true;setInventory(null);setCursor('');return()=>{active.current=false;};},[account]);
 async function read(download:boolean){
  if(lock.current||download&&cursor===null)return;
  const requested=account;lock.current=true;setBusy(true);setError('');setMessage('');
  try{
   if(!download){
    const x=await api.get<Inventory>(base+'/archive-inventory?'+new URLSearchParams({account_id:account}));
    if(x.version!=='pcr-archive-export-v1'||x.account_id!==account||x.deletion_supported!==false||x.backup_verified!==false||x.acquisition_authorized!==false||
     !kinds.every(k=>Number.isSafeInteger(x.counts?.[k])&&x.counts[k]>=0))throw Error('Archive scope or counts not verified');
    if(active.current&&scope.current===requested)setInventory(x);
   }else{
    const raw=await api.getPcrArchiveExport(new URLSearchParams({account_id:account,kind,cursor:cursor??'',limit:'8'}));
    if(typeof raw!=='string'||new Blob([raw]).size>4*1024*1024)throw Error('Archive response exceeds its transfer budget');
    const x=JSON.parse(raw) as Page;
    if(x.version!=='pcr-archive-export-v1'||x.account_id!==account||x.kind!==kind||x.backup_verified!==false||x.page_snapshot_only!==true||!hash(x.page_sha256)||
     !Array.isArray(x.records)||x.records.length>16||!x.records.every(r=>r&&r.record&&typeof r.record==='object'&&hash(r.sha256))||
     !(x.next_cursor===null||typeof x.next_cursor==='string'&&x.next_cursor.length<=1024))throw Error('Archive export scope or page not verified');
    if(!active.current||scope.current!==requested)return;
    const url=URL.createObjectURL(new Blob([raw],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='pcr-'+kind+'-'+x.page_sha256.slice(0,12)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    setCursor(x.next_cursor);setMessage(x.records.length+' records downloaded. '+(x.next_cursor?'More pages remain.':'End of this archive type.'));
   }
  }catch(e){if(active.current&&scope.current===requested)setError(e instanceof Error?e.message:'Archive unavailable');}
  finally{lock.current=false;if(active.current&&scope.current===requested)setBusy(false);}
 }
 return <section className="pcr-coverage" aria-label="PCR archive downloads"><h4>Research archive downloads</h4>
  <p>Download existing account evidence with checksums, one bounded page at a time. No records are deleted, new data collected, or retention rights granted. Separate pages are not a verified backup.</p>
  <button disabled={busy} onClick={()=>void read(false)}>Check saved archive</button>
  {inventory&&<dl>{kinds.map(k=><div key={k}><dt>{k}</dt><dd>{inventory.counts[k]}</dd></div>)}</dl>}
  <label>Evidence type<select disabled={busy} value={kind} onChange={e=>{setKind(e.target.value as Kind);setCursor('');setMessage('');}}>{kinds.map(k=><option key={k} value={k}>{k}</option>)}</select></label>
  <button disabled={busy||cursor===null} onClick={()=>void read(true)}>{cursor?'Download next page':'Download first page'}</button>
  {cursor===null&&<button disabled={busy} onClick={()=>{setCursor('');setMessage('');}}>Start a new export</button>}
  {message&&<p role="status">{message}</p>}{error&&<p role="alert">{error}</p>}
 </section>;
}
