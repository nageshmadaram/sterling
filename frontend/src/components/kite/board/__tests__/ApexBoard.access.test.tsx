import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ApexBoard} from '../ApexBoard';
import {useKiteStatusCardStore} from '../../../../store/useKiteStatusCardStore';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../../utils/api',()=>({api:mocks}));
const fixture={phase:'READY',mode:'SIGNALS',account_scope:'fixture',session_date:'2026-11-30',market_phase:'continuous',capture:null,data:null,reason:null,live_execution:false};
function board(){
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ApexBoard/></QueryClientProvider>);
  return client;
}
beforeEach(()=>{mocks.get.mockReset();mocks.post.mockReset();useKiteStatusCardStore.getState().closeCard();});
afterEach(()=>cleanup());
describe('Apex real-time signals',()=>{
  it('leaves automatic startup to the server and permits an explicit start',async()=>{
    mocks.get.mockResolvedValue(fixture);
    mocks.post.mockResolvedValue({...fixture,phase:'STARTING'});
    const client=board();
    await screen.findByText(/Scanner: READY/);
    expect(mocks.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button',{name:'Start scanner'}));
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/start',{}));
    expect(mocks.post).toHaveBeenCalledTimes(1);
    expect(screen.getByText('LIVE SIGNALS')).toBeTruthy();
    expect(screen.queryByText(/paper/i)).toBeNull();
    expect(mocks.get.mock.calls.every(([path])=>path==='/api/v1/apex/signals/status'||path.startsWith('/api/v1/apex/signals/history?'))).toBe(true);
    client.clear();
  });
  it('does not start with no connected broker',async()=>{
    mocks.get.mockResolvedValue({...fixture,phase:'BLOCKED',reason:'CONNECT_MARKET_DATA_ACCOUNT'});
    const client=board();
    await screen.findByText(/Connect your active Zerodha/);
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('opens the existing authenticated broker reconnect flow',async()=>{
    mocks.get.mockResolvedValue({...fixture,phase:'BLOCKED',reason:'BROKER_LOGIN_REQUIRED'});
    const client=board();
    fireEvent.click(await screen.findByRole('button',{name:'Connect Zerodha'}));
    expect(useKiteStatusCardStore.getState().loginRequested).toBe(true);
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not start when market is closed',async()=>{
    mocks.get.mockResolvedValue({...fixture,phase:'MARKET_CLOSED',market_phase:'closed',reason:'closed'});
    const client=board();
    await screen.findByText('Market closed.');
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('renders actual quote-derived levels and distinct session counters',async()=>{
    const signal={symbol:'TEST CE',token:10,side:'CE',lot_size:1000,entry:'10.50',target:'11.50',stop:'9.50',velocity:'0.8',spread:'0.25',sequence:5,timestamp_ms:1796028000000};
    mocks.get.mockResolvedValue({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[signal],recent_signals:[],generated:1,frames:10,rejected:2,stocks:1,contracts:2}});
    const client=board();
    await screen.findByText('TEST CE');
    expect(screen.getByText('11.50')).toBeTruthy();
    expect(screen.getByText('Observed frames').parentElement).toHaveTextContent('10');
    expect(screen.getByText('Active signals').parentElement).toHaveTextContent('1');
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not display stale current signals when feed disconnects',async()=>{
    const signal={symbol:'STALE CE',token:10,side:'CE',lot_size:1000,entry:'10',target:'11',stop:'9',velocity:'1',spread:'0.2',sequence:5,timestamp_ms:1796028000000};
    mocks.get.mockResolvedValue({...fixture,phase:'RUNNING',capture:{connected:false},data:{signals:[signal],recent_signals:[],generated:1,frames:10,rejected:0,stocks:1,contracts:2}});
    const client=board();
    await screen.findByText(/Feed: Disconnected/);
    expect(screen.queryByText('STALE CE')).toBeNull();
    client.clear();
  });
  it('allows explicit scanner stop without submitting orders',async()=>{
    mocks.get.mockResolvedValue({...fixture,phase:'RUNNING',capture:{connected:true}});
    mocks.post.mockResolvedValue({...fixture,phase:'STOPPED'});
    const client=board();
    await screen.findByText(/Scanner: RUNNING/);
    fireEvent.click(screen.getByRole('button',{name:'Stop scanner'}));
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/stop',{}));
    client.clear();
  });
  it('shows recorded signals after close and retrieves earlier dates without starting a scanner',async()=>{
    const row={signal_id:'record-1',symbol:'HISTORY CE',token:10,underlying:'TEST',side:'CE',lot_size:1000,entry:'10',target:'11',stop:'9',velocity:'1',spread:'0.2',sequence:5,timestamp_ms:1796028000000};
    mocks.get.mockImplementation(async(path:string)=>path.includes('/history?')?{
      account_scope:'fixture',session_date:path.includes('2026-11-29')?'2026-11-29':'2026-11-30',
      state:'RECORDED',signals:path.includes('2026-11-29')?[row]:[],total:path.includes('2026-11-29')?1:0
    }:{...fixture,phase:'MARKET_CLOSED',market_phase:'closed',reason:'closed'});
    const client=board();
    await screen.findByText(/No recorded signals for this date/);
    fireEvent.change(screen.getByLabelText('Signal history date'),{target:{value:'2026-11-29'}});
    await screen.findByText('HISTORY CE');
    expect(screen.getByText('1 recorded signal · 2026-11-29')).toBeTruthy();
    expect(screen.getByText('Generated this session').parentElement).toHaveTextContent('0');
    expect(mocks.post).not.toHaveBeenCalled();
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    client.clear();
  });
  it('requires a valid session rather than an administrator role',async()=>{
    mocks.get.mockRejectedValue(Object.assign(new Error('Sign in required'),{status:401}));
    const client=board();
    await screen.findByText(/Sign in again to access your live signals/);
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
});
