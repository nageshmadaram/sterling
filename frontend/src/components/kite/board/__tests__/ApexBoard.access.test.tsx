import React from 'react';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {ApexBoard} from '../ApexBoard';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../../utils/api',()=>({api:mocks}));
function renderBoard(){
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ApexBoard/></QueryClientProvider>);
  return client;
}
beforeEach(()=>{mocks.get.mockReset();mocks.post.mockReset();});
afterEach(()=>cleanup());
describe('Apex access and evidence states',()=>{
  it('distinguishes authorization denial from zero signals or a disconnected feed',async()=>{
    mocks.get.mockRejectedValue(Object.assign(new Error('Administrator privileges required'),{status:403}));
    const client=renderBoard();
    await screen.findByText(/Apex paper access is not authorized for this session/);
    expect(screen.getByRole('status')).toHaveTextContent('Engine: Access restricted · Feed: Unknown · Risk: Unknown');
    expect(screen.queryByRole('button',{name:'Start paper algo'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Stop & finalize paper run'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Evaluate frozen plan'})).toBeNull();
    expect(screen.queryByText('Recorded frames')).toBeNull();
    expect(screen.getByRole('button',{name:'Refresh access'})).toBeEnabled();
    expect(screen.queryByText('No recorded decisions yet.')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('renders an authorized idle engine with recorded run signals separately',async()=>{
    mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
      {phase:'IDLE',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture'}:
      {account_scope:'fixture',recorded_frames:10,recent_events:[],evidence:{signals:3,closed:0,no_fill:0,unresolved:3,one_point_closed:0,profitable_closed:0,net_observed_inr:'0',observed_net_per_signal_inr:null,point_capture_lower:null,point_capture_upper:null,calibrated:false,live_eligible:false}}));
    const client=renderBoard();
    await waitFor(()=>expect(screen.getByText('Latest recorded run signals').parentElement).toHaveTextContent('3'));
    expect(screen.getByRole('status')).toHaveTextContent('Engine: IDLE · Feed: Not active');
    expect(screen.getByText('Signals',{exact:true}).parentElement).toHaveTextContent('—');
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
});

it('does not display a report from another account scope',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'new',market_phase:'closed'}:
    {account_scope:'old',recorded_frames:99,recent_events:[{kind:'PAPER_SIGNAL',token:1,symbol:'PRIVATE OLD',signal_sequence:1}]}));
  const client=renderBoard();
  await screen.findByText(/Market closed. No fresh continuous-session/);
  expect(screen.queryByText('PRIVATE OLD')).toBeNull();
  expect(screen.getByText('Recorded frames').parentElement).toHaveTextContent('—');
  client.clear();
});

it('explains a closed market start blocker while retaining authorized historical evidence',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture',market_phase:'closed',start_blockers:['CONTINUOUS_MARKET_SESSION_REQUIRED']}:
    {account_scope:'fixture',session_date:'2026-11-27',last_signal_frame_ms:1795756500000,recorded_frames:10,recent_events:[]}));
  const client=renderBoard();
  await screen.findByText('Waiting for a continuous market session');
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  await screen.findByText(/Latest recorded session: 2026-11-27/);
  expect(screen.getByText('Recorded frames').parentElement).toHaveTextContent('10');
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});

it('does not request private reports when status authorization is denied',async()=>{
  mocks.get.mockRejectedValue(Object.assign(new Error('Sign in required'),{status:401}));
  const client=renderBoard();
  await screen.findByText(/Your Sterling session is not authorized/);
  expect(mocks.get.mock.calls.every(([path])=>path.endsWith('/status'))).toBe(true);
  expect(screen.queryByRole('button',{name:'Start paper algo'})).toBeNull();
  client.clear();
});
it('keeps start and validation disabled during an authorized worker transition',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture',transitioning:true,start_blockers:['PAPER_WORKER_TRANSITION_IN_PROGRESS']}:
    {account_scope:'fixture',recorded_frames:null,recent_events:[]}));
  const client=renderBoard();
  await screen.findByText('Worker startup or finalization is in progress');
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Evaluate frozen plan'})).toBeDisabled();
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});

it('distinguishes absent journal from zero observed signals',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:false,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture'}:
    {account_scope:'fixture',history_state:'JOURNAL_UNAVAILABLE',recorded_frames:null,recent_events:[]}));
  const client=renderBoard();
  await screen.findByText(/Research journal unavailable. No historical signal count established/);
  expect(screen.getByText('Latest recorded run signals').parentElement).toHaveTextContent('—');
  client.clear();
});

it('keeps stop available when a running worker has an unavailable journal report',async()=>{
  mocks.get.mockImplementation((path:string)=>path.endsWith('/status')?
    Promise.resolve({phase:'RUNNING',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture',run:'run'}):
    Promise.reject(Object.assign(new Error('Apex recorded evidence is temporarily unavailable'),{status:503})));
  const client=renderBoard();
  await screen.findByText(/Recorded evidence could not be retrieved/);
  expect(screen.getByRole('button',{name:'Stop & finalize paper run'})).toBeEnabled();
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});

it('recovers from access denial via explicit refresh without a paper mutation',async()=>{
  mocks.get.mockRejectedValue(Object.assign(new Error('Administrator privileges required'),{status:403}));
  const client=renderBoard();
  await screen.findByRole('button',{name:'Refresh access'});
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:true,mode:'PAPER',live_execution:false,runtime:null,capture:null,account_scope:'fixture',market_phase:'closed',start_blockers:['CONTINUOUS_MARKET_SESSION_REQUIRED']}:
    {account_scope:'fixture',recorded_frames:4,recent_events:[]}));
  fireEvent.click(screen.getByRole('button',{name:'Refresh access'}));
  await screen.findByText('Waiting for a continuous market session');
  await waitFor(()=>expect(screen.getByText('Recorded frames').parentElement).toHaveTextContent('4'));
  expect(screen.queryByText(/Apex paper access is not authorized for this session/)).toBeNull();
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});

it('shows real capture counters and keeps recorded net distinct from runtime net',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'RUNNING',configured:true,mode:'PAPER',live_execution:false,account_scope:'fixture',run:'r',
      capture:{started:true,connected:true,token_count:20,sequence:42,buffered:0,dropped:2,invalid:1,epoch:3},
      runtime:{signals:4,rejected:2,active_paths:1,reserved_positions:1,net_inr:'12',halted:false,admissions:1,last_sequence:42}}:
    {account_scope:'fixture',run:'r',recorded_frames:42,recent_events:[{kind:'PAPER_SIGNAL',symbol:'TEST CE',token:1,signal_sequence:2,entry_cap:'10',target:'11'}],
      evidence:{signals:3,closed:1,no_fill:0,unresolved:2,one_point_closed:1,profitable_closed:1,net_observed_inr:'8',observed_net_per_signal_inr:null,point_capture_lower:null,point_capture_upper:null,calibrated:false,live_eligible:false}}));
  const client=renderBoard();
  await screen.findByText('TEST CE');
  expect(screen.getByText('Subscribed tokens').parentElement).toHaveTextContent('20');
  expect(screen.getByText('Dropped frames').parentElement).toHaveTextContent('2');
  expect(screen.getByText('Buffered frames').parentElement).toHaveTextContent('0');
  expect(screen.getByText('Recorded observed net').parentElement).toHaveTextContent('8');
  expect(screen.getByRole('region',{name:'Decision and execution journal'})).toHaveTextContent('PAPER SIGNAL');
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});


it.each([
  ['user','Standard user — verify your account-scoped Apex configuration'],
  ['admin','Administrator — API permission mismatch; contact the operator'],
])('explains a denied %s identity without requesting private journal or paper mutations',async(role, message)=>{
  mocks.get.mockImplementation((path:string)=>path==='/api/v1/auth/me'?
    Promise.resolve({role}):Promise.reject(Object.assign(new Error('Administrator privileges required'),{status:403})));
  const client=renderBoard();
  await screen.findByText(message);
  expect(mocks.get.mock.calls.every(([path])=>path.endsWith('/status')||path==='/api/v1/auth/me')).toBe(true);
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});


it('shows missing provisioning separately and disables unavailable research evaluation',async()=>{
  mocks.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/status')?
    {phase:'IDLE',configured:false,mode:'PAPER',live_execution:false,account_scope:'fixture',
      runtime:null,capture:null,provisioning:{config:'NOT_CONFIGURED',db:'NOT_CONFIGURED',validation:'NOT_CONFIGURED'},
      start_blockers:['CONFIGURATION_NOT_READY']}:
    {account_scope:'fixture',history_state:'JOURNAL_UNAVAILABLE',recorded_frames:null,recent_events:[]}));
  const client=renderBoard();
  const panel=await screen.findByRole('region',{name:'Server provisioning'});
  expect(panel).toHaveTextContent('Paper configuration');
  expect(panel).toHaveTextContent('NOT CONFIGURED');
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Evaluate frozen plan'})).toBeDisabled();
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});


it('allows only paper shutdown when worker status is temporarily unavailable',async()=>{
  mocks.get.mockRejectedValue(Object.assign(new Error('Apex worker status is temporarily unavailable'),{status:503}));
  mocks.post.mockResolvedValue({phase:'CLOSED',mode:'PAPER',live_execution:false});
  const client=renderBoard();
  await screen.findByText(/Worker status is unavailable. You may still request paper shutdown/);
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Evaluate frozen plan'})).toBeDisabled();
  const stop=screen.getByRole('button',{name:'Stop & finalize paper run'});
  expect(stop).toBeEnabled();
  fireEvent.click(stop);
  await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/stop',{}));
  expect(mocks.post).toHaveBeenCalledTimes(1);
  client.clear();
});


it('shows an unprovisioned standard user the board without an administrator gate',async()=>{
  mocks.get.mockResolvedValue({phase:'IDLE',configured:false,mode:'PAPER',live_execution:false,
    runtime:null,capture:null,account_scope:null,start_blockers:['OWNER_PROVISIONING_REQUIRED']});
  const client=renderBoard();
  await screen.findByText(/Apex paper configuration must be provisioned for your Sterling account/);
  expect(screen.queryByText('Administrator access required')).toBeNull();
  expect(screen.getByRole('button',{name:'Start paper algo'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Evaluate frozen plan'})).toBeDisabled();
  expect(mocks.get.mock.calls.every(([path])=>path.endsWith('/status'))).toBe(true);
  expect(mocks.post).not.toHaveBeenCalled();
  client.clear();
});
