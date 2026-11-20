import {lazy,Suspense,useEffect,useRef,useState,type ReactNode} from 'react';
import {api} from '../../utils/api';
import {useView} from '../../store/useViewStore';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import {useKiteStatusCardStore} from '../../store/useKiteStatusCardStore';
import {AUTH_EXPIRED_EVENT} from '../../utils/liveSync';
import {brokerName,validInventory,type BrokerConnection} from './types';
import './brokers.css';

const Connections=lazy(()=>import('./BrokerConnections').then(m=>({default:m.BrokerConnections})));
const Workspace=lazy(()=>import('./NativeResearchWorkspace').then(m=>({default:m.NativeResearchWorkspace})));
export function ResearchSourceShell({children}:{children:ReactNode}){
  const view=useView(),extended=useExperienceOptions(s=>s.options.extendedVersionEnabled);
  const [mode,setMode]=useState<'kite'|'connections'|'native'>('kite'),[owner,setOwner]=useState(''),[selected,setSelected]=useState<BrokerConnection|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const generation=useRef(0);
  useEffect(()=>{const clear=()=>{generation.current++;setOwner('');setSelected(null);setMode('kite');setBusy(false);};window.addEventListener(AUTH_EXPIRED_EVENT,clear);return()=>{generation.current++;window.removeEventListener(AUTH_EXPIRED_EVENT,clear);};},[]);
  useEffect(()=>{generation.current++;setSelected(null);setOwner('');setMode('kite');setBusy(false);setError('');},[view,extended]);
  useEffect(()=>{
    const url=new URL(window.location.href),hint=url.searchParams.get('broker_connection');
    if(view!=='live'||!extended||!hint||!/^BRK-[a-f0-9]{24}$/.test(hint))return;
    // A callback URL is only a navigation hint. Ownership and session status
    // are read afresh before admitting the selected native research account.
    url.searchParams.delete('broker_connection');url.searchParams.delete('broker_result');window.history.replaceState(window.history.state,'',url.href);
    const epoch=++generation.current;setBusy(true);setError('');
    void(async()=>{try{const me=await api.get<{user_id:string}>('/api/v1/auth/me');if(epoch!==generation.current)return;const inventory=await api.get<unknown>('/api/v1/brokers');if(epoch!==generation.current)return;if(!validInventory(inventory)||inventory.owner_id!==me.user_id)throw new Error('The returned broker account owner could not be verified.');const account=inventory.connections.find(c=>c.id===hint);if(!account)throw new Error('This broker connection is not owned by the signed-in SterlingHQ user.');setOwner(me.user_id);setSelected(account);setMode('native');}catch(cause){if(epoch===generation.current)setError(cause instanceof Error?cause.message:'Broker return could not be verified.');}finally{if(epoch===generation.current)setBusy(false);}})();
    return()=>{if(generation.current===epoch)generation.current++;};
  },[view,extended]);
  if(view!=='live'||!extended)return <>{children}</>;
  const open=async()=>{if(busy)return;const epoch=++generation.current;setBusy(true);setError('');try{const me=await api.get<{user_id:string}>('/api/v1/auth/me');if(epoch!==generation.current)return;if(!me.user_id)throw new Error('Sign in to SterlingHQ to manage your broker accounts.');setOwner(me.user_id);setMode('connections');}catch(cause){if(epoch===generation.current)setError(cause instanceof Error?cause.message:'SterlingHQ identity could not be verified.');}finally{if(epoch===generation.current)setBusy(false);}};
  return <div className="research-source-shell"><div className="research-source-bar"><div><span className="research-source-bar__label">RESEARCH SOURCE</span><strong>{mode==='native'&&selected?brokerName(selected.broker)+' / '+selected.label:'Zerodha Kite'}</strong><small>Research selection · trading account stays in place</small></div><div><button type="button" className="broker-button broker-button--quiet" onClick={()=>{generation.current++;setMode('kite');setSelected(null);setError('');setBusy(false);}}>Use Kite research</button><button type="button" className="broker-button" disabled={busy} onClick={()=>void open()}>{busy?'Verifying SterlingHQ account…':'Brokers & sources'}</button></div></div>
    {error&&<p role="alert" className="broker-center__notice">{error}</p>}
    <Suspense fallback={<p role="status">Opening your research workspace…</p>}>{mode==='connections'&&owner?<Connections ownerId={owner} onKite={()=>{setSelected(null);setMode('kite');useKiteStatusCardStore.getState().requestLogin();}} onSelect={c=>{setSelected(c);setMode('native');}} onClose={()=>setMode(selected?'native':'kite')}/>:mode==='native'&&selected?<Workspace key={owner+':'+selected.id} ownerId={owner} connection={selected} onManage={()=>void open()}/>:children}</Suspense>
  </div>;
}
