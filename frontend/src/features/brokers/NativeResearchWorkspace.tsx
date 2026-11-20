import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {ResearchWorkspace} from '../research-workspace/ResearchWorkspace';
import {brokerName,type BrokerConnection} from './types';
import {capabilityAllowed} from '../../store/licensePolicy';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import {Glyph} from '../../art/glyphs/Glyph';
import './researchDesk.css';

type Capabilities={owner_id:string;account_id:string;broker:string;status:BrokerConnection['status'];can_acquire:boolean;capture_chain:boolean;capture_curve:boolean;contract_history:boolean;reported_iv:boolean;participants:boolean;note:string};
export function NativeResearchWorkspace({ownerId,connection,onManage}:{ownerId:string;connection:BrokerConnection;onManage:()=>void}){
  const commercial=useExperienceOptions(s=>s.options.commercialUseEnabled);
  const extended=useExperienceOptions(s=>s.options.extendedVersionEnabled);
  const query=useQuery({queryKey:['native-research-capabilities',ownerId,connection.id,connection.broker],queryFn:async()=>{
    const r=await api.get<Capabilities>('/api/v1/brokers/research/capabilities?account_id='+encodeURIComponent(connection.id));
    if(r.owner_id!==ownerId||r.account_id!==connection.id||r.broker!==connection.broker||['can_acquire','capture_chain','capture_curve','contract_history','reported_iv','participants'].some(k=>typeof r[k as keyof Capabilities]!=='boolean'))throw new Error('The research source identity or capabilities could not be verified.');return r;
  },retry:false,refetchOnWindowFocus:true,staleTime:0});
  const capabilities=!query.isError&&query.data?.owner_id===ownerId&&query.data.account_id===connection.id&&query.data.broker===connection.broker?query.data:undefined;
  if(!extended||!capabilityAllowed('sterling-chain-studies',commercial)||!capabilityAllowed('sterling-positioning',commercial))return <p role="alert">This research implementation is unavailable in the selected experience or licence mode.</p>;
  return <section className="native-research" aria-label={brokerName(connection.broker)+' research workspace'}>
    <header className="native-research__hero"><div><p className="broker-center__eyebrow" style={{textTransform:"none"}}>SterlingHQ Research / {brokerName(connection.broker).toUpperCase()}</p><h2>Read the market.<br/><span>Understand the positioning.</span></h2><p>Chain, open interest and modeled exposure — connected to your account, grounded in the recorded source.</p></div><div className="native-research__account"><span className={'broker-monogram broker-monogram--'+connection.broker}>{brokerName(connection.broker)[0]}</span><div><strong>{connection.label}</strong><span>{connection.broker_user||connection.expected_client}</span><small>{capabilities?.can_acquire?'Session available for source checks':'Saved research · acquisition unavailable'}</small></div><button type="button" className="broker-button broker-button--quiet" onClick={onManage}>Manage account <Glyph name="arrow-right" size={16}/></button></div></header>
    <div className="native-research__legend" aria-label="Research interpretation"><span><i/>Recorded observations</span><span><i/>Explicit model assumptions</span><span>Research only · no order actions</span></div>
    {query.isFetching&&<p role="status" className="broker-center__notice">Checking source capabilities…</p>}
    {query.isError&&<div role="alert" className="broker-center__notice"><strong>Source verification unavailable.</strong><p>{query.error.message}</p><button type="button" className="broker-button" onClick={()=>void query.refetch()}>Retry source check</button></div>}
    {capabilities&&<><aside className="native-research__source"><div><strong>{brokerName(connection.broker)} data coverage</strong><p>{capabilities.note}</p></div><button type="button" className="broker-button broker-button--quiet" onClick={()=>void query.refetch()}>Refresh source status</button></aside>
      <ResearchWorkspace ownerId={ownerId} accountId={connection.id} apiBase="/api/v1/brokers/research" providerId={connection.broker} canAcquire={capabilities.can_acquire} capabilities={{chain:capabilities.capture_chain,curve:capabilities.capture_curve,history:capabilities.contract_history}}/>
    </>}
  </section>;
}
