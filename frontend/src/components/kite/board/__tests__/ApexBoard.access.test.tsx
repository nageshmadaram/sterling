import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ApexBoard,ApexSettingsPanel} from '../ApexBoard';
import {useKiteStatusCardStore} from '../../../../store/useKiteStatusCardStore';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../../utils/api',()=>({api:mocks}));
const fixture={phase:'READY',mode:'SIGNALS',account_scope:'fixture',session_date:'2026-11-30',market_phase:'continuous',capture:null,data:null,reason:null,live_execution:false};
const signal={signal_id:'record-1',symbol:'TEST CE',underlying:'TEST',token:10,side:'CE',strike:'100',expiry:'2026-12-29',lot_size:250,entry:'10.50',target:'11.50',stop:'9.50',velocity:'0.8',spread:'0.25',sequence:5,timestamp_ms:1796028000000,spot_at_signal:'100.1',option_ltp:'10.45'};
function mockData(status:Record<string,unknown>={...fixture},rows:typeof signal[]=[], historical:(typeof signal & {last_observed_option_ltp?:string})[]=[]){
  mocks.get.mockImplementation(async(path:string)=>{
    if(path.endsWith('/settings'))return {account_scope:'fixture',preferences:{enabled:false,minimum:1000},effective:null};
    if(path.endsWith('/history/sessions'))return {account_scope:'fixture',session_date:'2026-11-30',state:'RECORDED',calendar_state:'VERIFIED',sessions:['2026-11-30','2026-11-27','2026-11-26','2026-11-25','2026-11-23','2026-11-20'].map((session_date,i)=>({session_date,total:i===0?rows.length:i===1?historical.length:0,coverage_state:i===1?'OBSERVED_FRAMES':'UNKNOWN'}))};
    if(path.includes('/history/recent?'))return {account_scope:'fixture',session_date:'2026-11-30',state:'RECORDED',range:'PREVIOUS_FIVE',signals:historical.map(row=>({...row,session_date:'2026-11-27'})),total:historical.length};
    if(path.includes('/history?')){
      const day=new URLSearchParams(path.split('?')[1]).get('session_date');
      const past=day!=='2026-11-30';
      const data=past?historical:rows;
      return {account_scope:'fixture',session_date:day,state:'RECORDED',signals:data,total:data.length,coverage:{state:'OBSERVED_FRAMES',frames:10,rejected:2,stocks:1,contracts:2}};
    }
    return status;
  });
}
function board(){
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ApexBoard/></QueryClientProvider>);
  return client;
}
async function diagnostics(){
  expect(screen.queryByText('Diagnostics')).toBeNull();
  expect(screen.queryByRole('button',{name:'Start scanner'})).toBeNull();
  cleanup();
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ApexSettingsPanel/></QueryClientProvider>);
  await screen.findByText(/Scanner: (?!Unknown)/);
}
beforeEach(()=>{mocks.get.mockReset();mocks.post.mockReset();useKiteStatusCardStore.getState().closeCard();});
afterEach(()=>cleanup());
describe('Apex signals-first view',()=>{
  it('shows an honest empty state, hides routine scanner controls, and leaves startup to the server',async()=>{
    mockData();
    mocks.post.mockResolvedValue({...fixture,phase:'STARTING'});
    const client=board();
    expect(await screen.findByText('No signals generated')).toBeVisible();
    expect(screen.getByText('Apex signals')).toBeVisible();
    expect(screen.getByText(/Signals only · No live execution/)).toBeVisible();
    expect(screen.getByRole('region',{name:'Sterling Apex real-time signals'})).toHaveClass('apex-board');
    expect(screen.queryByText(/Scanner: READY/)).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    await diagnostics();
    fireEvent.click(screen.getByRole('button',{name:'Start scanner'}));
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/start',{}));
    expect(mocks.post).toHaveBeenCalledTimes(1);
    client.clear();
  });
  it('blocks startup and retains the existing reconnect action',async()=>{
    mockData({...fixture,phase:'BLOCKED',reason:'BROKER_LOGIN_REQUIRED'});
    const client=board();
    fireEvent.click(await screen.findByRole('button',{name:'Connect Zerodha'}));
    expect(useKiteStatusCardStore.getState().loginRequested).toBe(true);
    await diagnostics();
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not start when the market is closed',async()=>{
    mockData({...fixture,phase:'MARKET_CLOSED',market_phase:'closed',reason:'closed'});
    const client=board();
    await screen.findByText('Market closed.');
    await diagnostics();
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('renders a single durable signal with quote-derived levels and contract metadata',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[{...signal,spot_ltp:'100.2',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028001000}],recent_signals:[],generated:1,frames:10,rejected:2,stocks:1,contracts:2}},[signal]);
    const client=board();
    await screen.findByRole('article',{name:'TEST CE'});
    expect(screen.getAllByRole('article',{name:'TEST CE'})).toHaveLength(1);
    expect(screen.getByText('11.50')).not.toBeVisible();
    expect(screen.getByText('100.2')).toBeVisible();
    expect(screen.getByText('DEC').closest('.apx-contract-title')).toHaveTextContent('TEST DEC 100 CE');
    expect(screen.getByTitle('Expiry 2026-12-29')).toBeVisible();
    expect(screen.getByText('Lot quantity')).not.toBeVisible();
    expect(screen.queryByText(/Frames: 10/)).toBeNull();
    expect(screen.queryByText('T2')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('never labels a disconnected quote as fresh',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:false},data:{signals:[{...signal,spot_ltp:'999'}],recent_signals:[],generated:1,frames:10,rejected:0,stocks:1,contracts:2}},[signal]);
    const client=board();
    await screen.findByRole('article',{name:'TEST CE'});
    expect(screen.getByText('Outcome unknown')).toBeVisible();
    expect(screen.queryByText('999')).toBeNull();
    expect(screen.queryByText(/IST · Fresh/)).toBeNull();
    client.clear();
  });
  it('allows explicit scanner stop without submitting orders',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:true}});
    mocks.post.mockResolvedValue({...fixture,phase:'STOPPED'});
    const client=board();
    await diagnostics();
    fireEvent.click(screen.getByRole('button',{name:'Pause scanner for session'}));
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/stop',{}));
    client.clear();
  });
  it('loads historical signals without starting a scanner',async()=>{
    mockData({...fixture,phase:'MARKET_CLOSED',market_phase:'closed',reason:'closed'},[],[{...signal,symbol:'HISTORY CE'}]);
    const client=board();
    await screen.findByText('No signals generated');
    fireEvent.change(screen.getByLabelText('Signal history date'),{target:{value:'2026-11-29'}});
    await screen.findByRole('article',{name:'HISTORY CE'});
    expect(screen.getByText('1 generated signal')).toBeVisible();
    fireEvent.click(screen.getByRole('button',{name:'Today'}));
    await screen.findByText('No signals generated');
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('exposes all five preceding exchange dates and combined recorded history when the broker is disconnected',async()=>{
    mockData({...fixture,phase:'BLOCKED',reason:'BROKER_LOGIN_REQUIRED'},[],[{...signal,symbol:'PAST CE',last_observed_option_ltp:'12.25'}]);
    const client=board();
    const past=await screen.findByRole('button',{name:/Last 5 trading days/});
    const dates=await screen.findByRole('group',{name:'Previous trading dates'});
    expect(dates.querySelectorAll('button')).toHaveLength(5);
    expect(screen.getByRole('button',{name:/2026-11-27 · 1 recorded signals/})).toBeVisible();
    expect(screen.getByRole('button',{name:/2026-11-26 · 0 recorded signals · coverage unknown/})).toBeVisible();
    fireEvent.click(past);
    await screen.findByRole('article',{name:'PAST CE'});
    expect(screen.getByText('Last recorded LTP').nextElementSibling).toHaveTextContent('12.25');
    expect(screen.getByText('Stock at signal').nextElementSibling).toHaveTextContent('100.1');
    expect(screen.getByLabelText('Signal generated at')).toHaveTextContent('27 Nov');
    expect(screen.queryByText('Entry window')).toBeNull();
    expect(screen.queryByText('Option LTP')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:/2026-11-27 · 1 recorded signals/}));
    await screen.findByRole('article',{name:'PAST CE'});
    expect(mocks.get).toHaveBeenCalledWith(expect.stringContaining('session_date=2026-11-27'),expect.anything());
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('reads stored history even if live scanner status fails',async()=>{
    mockData({...fixture},[],[{...signal,symbol:'PAST CE'}]);
    const original=mocks.get.getMockImplementation()!;
    mocks.get.mockImplementation(async(path:string,...args:unknown[])=>{
      if(path.endsWith('/status'))throw Object.assign(new Error('Unavailable'),{status:503});
      return original(path,...args);
    });
    const client=board();
    fireEvent.click(await screen.findByRole('button',{name:/Last 5 trading days/}));
    await screen.findByRole('article',{name:'PAST CE'});
    expect(screen.getByText(/Live scanner status unavailable/)).toBeVisible();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not display history returned under a different account scope',async()=>{
    mockData({...fixture},[],[{...signal,symbol:'FOREIGN CE'}]);
    const original=mocks.get.getMockImplementation()!;
    mocks.get.mockImplementation(async(path:string,...args:unknown[])=>{
      const response=await original(path,...args);
      if(path.includes('/history/recent?'))return {...response,account_scope:'foreign'};
      return response;
    });
    const client=board();
    fireEvent.click(await screen.findByRole('button',{name:/Last 5 trading days/}));
    await screen.findByText('Signal history unavailable for this account.');
    expect(screen.queryByRole('article',{name:'FOREIGN CE'})).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not offer a lot-size opportunity filter',async()=>{
    mockData();
    const client=board();
    await screen.findByText('No signals generated');
    expect(screen.queryByText('Strategy settings')).toBeNull();
    expect(screen.queryByText('Adaptive signals · Experimental')).toBeNull();
    expect(screen.queryByRole('checkbox',{name:'Enable minimum lot quantity'})).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('distinguishes observed target hits from unobserved levels without implying a fill',async()=>{
    const row={...signal,targets:['11.50','12.50','13.50','14.50'],target_reached:1,outcome_state:'WINDOW_ENDED'};
    mockData({...fixture},[row]);
    const client=board();
    const hit=await screen.findByText('T1 ✓');
    const details=screen.getByText('Details');
    expect(details.closest('details')).not.toHaveAttribute('open');
    expect(hit).not.toBeVisible();
    expect(screen.getByText('SL')).not.toBeVisible();
    fireEvent.click(details.closest('summary')!);
    await waitFor(()=>expect(hit).toBeVisible());
    expect(screen.getByText('SL')).toBeVisible();
    expect(hit.closest('[data-hit]')).toHaveAttribute('data-hit','true');
    expect(hit.closest('[data-observation]')).toHaveAttribute('data-observation','hit');
    expect(screen.getByText('T2').closest('[data-hit]')).toHaveAttribute('data-hit','false');
    expect(screen.getByText('T2').closest('[data-observation]')).toHaveAttribute('data-observation','not-observed');
    expect(screen.getByText('T1 ✓')).toBeVisible();
    expect(screen.getByText(/Signals only · No live execution/)).toBeVisible();
    expect(screen.queryByRole('img',{name:/Option price ladder/})).toBeNull();
    expect(screen.getByRole('group',{name:'Stop and observed target levels'}).querySelectorAll('[data-observation="hit"]')).toHaveLength(1);
    fireEvent.click(details.closest('summary')!);
    await waitFor(()=>expect(hit).not.toBeVisible());
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('withholds unpaired underlying quotes while keeping the entry window visible',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[{...signal,spot_ltp:'999',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028000000}],recent_signals:[],generated:1,frames:10,rejected:0,contracts:2,stocks:1}},[signal]);
    const client=board();
    await screen.findByText('Entry window');
    expect(screen.getByText(/Stock quote not paired/).closest('[data-quote-state]')).toHaveAttribute('data-quote-state','partial');
    expect(screen.queryByText('999')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('filters loaded signals by symbol and side without changing durable totals or starting the scanner',async()=>{
    const other={...signal,signal_id:'record-2',token:11,underlying:'SECOND',symbol:'SECOND PE',side:'PE'};
    mockData({...fixture},[signal,other]);
    const client=board();
    await screen.findByRole('article',{name:'SECOND PE'});
    fireEvent.click(screen.getByRole('button',{name:/^CE$/}));
    expect(screen.queryByRole('article',{name:'SECOND PE'})).toBeNull();
    expect(screen.getByText('2 generated signals')).toBeVisible();
    fireEvent.change(screen.getByRole('searchbox',{name:'Search loaded signals'}),{target:{value:'SECOND'}});
    expect(screen.getByText('No matching signals on this page')).toBeVisible();
    fireEvent.click(screen.getByRole('button',{name:'Clear filters'}));
    expect(screen.getByRole('article',{name:'SECOND PE'})).toBeVisible();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('switches density without hiding evidence or issuing a mutation',async()=>{
    mockData({...fixture},[signal]);
    const client=board();
    await screen.findByRole('article',{name:'TEST CE'});
    const compact=screen.getByRole('button',{name:'Compact view'});
    fireEvent.click(compact);
    expect(compact).toHaveAttribute('aria-pressed','true');
    expect(screen.getByRole('region',{name:'Sterling Apex real-time signals'})).toHaveAttribute('data-density','compact');
    expect(screen.getByText('11.50')).not.toBeVisible();
    const evidence=screen.getByText('Details');
    fireEvent.click(evidence.closest('summary')!);
    await waitFor(()=>expect(evidence.closest('details')?.open).toBe(true));
    expect(screen.getByText('Velocity at signal (points/s)')).toBeVisible();
    expect(screen.getByText('11.50')).toBeVisible();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('shows entry windows only from the active current feed',async()=>{
    const old={...signal,signal_id:'record-2',token:11,symbol:'OLD CE',underlying:'OLD'};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[signal],recent_signals:[],generated:2,frames:10,rejected:0,contracts:2,stocks:2}},[signal,old]);
    const client=board();
    await screen.findByRole('article',{name:'OLD CE'});
    fireEvent.click(screen.getByRole('button',{name:'Entry windows only'}));
    expect(screen.queryByRole('article',{name:'OLD CE'})).toBeNull();
    expect(screen.getByRole('article',{name:'TEST CE'})).toBeVisible();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('preserves signal-time prices and displays current paired stock and option LTP separately',async()=>{
    const live={...signal,outcome_state:'OBSERVING',spot_ltp:'101.1',option_ltp:'11.45',last_observed_option_ltp:'11.45',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028001000,option_bid:'11.40'};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[live],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1}},[signal]);
    const client=board();
    await screen.findByText('Stock LTP');
    expect(screen.getByText('Stock price at signal').nextElementSibling?.textContent).toBe('100.1');
    expect(screen.getByText('Stock LTP').nextElementSibling?.textContent).toBe('101.1');
    const stock=screen.getByText('Stock LTP').closest('.apx-stock-ltp');
    expect(stock).toHaveTextContent('101.1');
    expect(screen.getAllByText('Stock LTP')).toHaveLength(1);
    expect(screen.getByText('DEC').closest('.apx-contract-title')).toHaveTextContent('TEST DEC 100 CE');
    expect(screen.getByText('Stock price at signal')).not.toBeVisible();
    expect(screen.getByText('Stock price at signal').closest('.apx-expanded-content')).not.toBeNull();
    expect(stock?.parentElement).toHaveClass('apx-option-hero');
    await waitFor(()=>expect(screen.getByText('Option price at signal').nextElementSibling?.textContent).toBe('10.45'));
    expect(screen.getByText('Option LTP').nextElementSibling).toHaveTextContent('11.45');
    expect(screen.getByLabelText('Option points from entry').parentElement).toBe(screen.getByText('Option LTP').nextElementSibling);
    const anchor=screen.getByText('Entry').closest('[data-kind="entry"]');
    const current=screen.getByText('Option LTP').closest('.apx-hero-primary');
    expect(anchor?.parentElement).toBe(current?.parentElement);
    expect(anchor?.nextElementSibling).toBe(current);
    expect(current?.nextElementSibling).toBe(stock);
    expect(anchor).toHaveTextContent('10.50');
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('+0.95 pts from entry');
    expect(screen.queryByRole('img',{name:/Option price ladder/})).toBeNull();
    const generated=screen.getByLabelText('Signal generated at');
    expect(generated).toHaveAttribute('datetime',new Date(signal.timestamp_ms).toISOString());
    expect(generated.closest('.apx-card-status')?.parentElement).toHaveClass('apx-card-top');
    expect(generated).toBeVisible();
    expect(screen.getByText('11.50')).not.toBeVisible();
    expect(screen.queryByText('Current option bid')).toBeNull();
    expect(screen.queryByText('Spread at signal (points)')).toBeNull();
    expect(screen.getByText('Option price at signal')).not.toBeVisible();
    expect(screen.queryByText(/Quote observed/)).toBeNull();
    expect(screen.queryByText('Last observed quote (IST)')).toBeNull();
    expect(screen.queryByText('Tracking')).toBeNull();
    expect(screen.getByRole('article',{name:'TEST CE'}).querySelectorAll('time')).toHaveLength(1);
    const signalMove=screen.getByText('+1.00 (+9.57%) vs signal LTP');
    expect(signalMove).not.toBeVisible();
    fireEvent.click(screen.getByText('Details').closest('summary')!);
    await waitFor(()=>expect(signalMove).toBeVisible());
    expect(screen.getByText('Stock price at signal')).toBeVisible();
    expect(screen.getByText('Stock price at signal').nextElementSibling).toHaveTextContent('100.1');
    expect(screen.getByText('Option price at signal')).toBeVisible();
    expect(screen.getByText('Lot quantity')).toBeVisible();
    expect(screen.getByText('Expiry').nextElementSibling).toHaveTextContent('2026-12-29');
    expect(screen.queryByText('Current option bid')).toBeNull();
    expect(screen.queryByText('Spread at signal (points)')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('keeps recorded prices separate and does not present disconnected quotes as current',async()=>{
    const row={...signal,spot_ltp:'999',last_observed_option_ltp:'12.34',last_quote_ms:1796028001000};
    mockData({...fixture,phase:'STOPPED'},[row]);
    const client=board();
    await screen.findByText('Last recorded LTP');
    expect(screen.getByText('Stock at signal').nextElementSibling?.textContent).toBe('100.1');
    expect(screen.getByText('Last recorded LTP').nextElementSibling).toHaveTextContent('12.34');
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('+1.84 pts from entry');
    expect(screen.queryByText('Stock LTP')).toBeNull();
    expect(screen.queryByText('Option LTP')).toBeNull();
    expect(screen.getByRole('article',{name:'TEST CE'})).toHaveAttribute('data-entry-window','false');
    expect(screen.queryByRole('img',{name:/Option price ladder/})).toBeNull();
    expect(screen.getByText(/Last recorded option LTP: 12.34/)).not.toBeVisible();
    fireEvent.click(screen.getByText('Details').closest('summary')!);
    await waitFor(()=>expect(screen.getByText(/Last recorded option LTP: 12.34/)).toBeVisible());
    expect(screen.getByText(/Live quote unavailable/).closest('[data-quote-state]')).toHaveAttribute('data-quote-state','unavailable');
    expect(screen.getByText('T1 ?').closest('[data-observation]')).toHaveAttribute('data-observation','unknown');
    expect(screen.queryByText('999')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('shows signal-time prices when a completed signal has no later recorded quote',async()=>{
    mockData({...fixture,phase:'STOPPED'},[signal]);
    const client=board();
    await screen.findByText('Signal LTP');
    expect(screen.getByText('Signal LTP').nextElementSibling).toHaveTextContent('10.45');
    expect(screen.getByText('Stock at signal').nextElementSibling).toHaveTextContent('100.1');
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('-0.05 pts from entry');
    expect(screen.getByRole('article',{name:'TEST CE'})).toHaveAttribute('data-entry-window','false');
    expect(screen.queryByText('Option LTP')).toBeNull();
    client.clear();
  });
  it('does not substitute an invalid recorded quote for a valid signal price',async()=>{
    mockData({...fixture,phase:'STOPPED'},[{...signal,last_observed_option_ltp:''} as typeof signal]);
    const client=board();
    await screen.findByText('Signal LTP');
    expect(screen.getByText('Signal LTP').nextElementSibling).toHaveTextContent('10.45');
    expect(screen.queryByText('Last recorded LTP')).toBeNull();
    client.clear();
  });
  it('updates completed signal cards from scoped fresh display quotes without reopening entries',async()=>{
    const saved={...signal,outcome_state:'STOP_OBSERVED',last_observed_option_ltp:'9.45',last_quote_ms:1796028001000};
    const clock=1796028010000;
    const data={signals:[],tracked_signals:[],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1,
      display_options:{'10':{ltp:'12.25',bid:'12.20',ask:'12.30',quote_ms:clock,exchange_ms:clock}},
      display_stocks:{TEST:{ltp:'102.1',quote_ms:clock,exchange_ms:clock}}};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data},[saved]);
    const client=board();
    await screen.findByText('Option LTP');
    expect(screen.getByText('Option LTP').nextElementSibling).toHaveTextContent('12.25');
    expect(screen.getByText('Stock LTP').nextElementSibling).toHaveTextContent('102.1');
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('+1.75 pts');
    expect(screen.getByRole('article',{name:'TEST CE'})).toHaveAttribute('data-entry-window','false');
    expect(screen.getByText('Stop observed')).toBeVisible();
    client.clear();
  });
  it('uses an explicitly labelled current bid if LTP is absent',async()=>{
    const data={signals:[],tracked_signals:[],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1,
      display_options:{'10':{ltp:null,bid:'12.20',ask:'12.30',quote_ms:1796028010000,exchange_ms:1796028010000}}};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data},[signal]);
    const client=board();
    await screen.findByText('Option bid');
    expect(screen.getByText('Option bid').nextElementSibling).toHaveTextContent('12.20');
    expect(screen.queryByText('Option LTP')).toBeNull();
    expect(screen.getByText('Stock at signal').nextElementSibling).toHaveTextContent('100.1');
    client.clear();
  });
  it('does not restore stale tracking values when upgraded quote cache is empty',async()=>{
    const live={...signal,spot_ltp:'999',last_observed_option_ltp:'99.99',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028001000};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[],tracked_signals:[live],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1,display_options:{},display_stocks:{}}},[signal]);
    const client=board();
    await screen.findByText('Signal LTP');
    expect(screen.getByText('Signal LTP').nextElementSibling).toHaveTextContent('10.45');
    expect(screen.getByText('Stock at signal').nextElementSibling).toHaveTextContent('100.1');
    expect(screen.queryByText('99.99')).toBeNull();
    expect(screen.queryByText('999')).toBeNull();
    client.clear();
  });
  it.each([['11.80','+1.30','up'],['9.80','-0.70','down'],['10.50','0.00','flat'],['10.499','0.00','flat']])('shows current LTP %s as signed entry-relative points',async(ltp,expected,tone)=>{
    const live={...signal,side:'PE',last_observed_option_ltp:ltp,last_quote_ms:1796028001000,spot_paired_quote_ms:1796028001000};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[live],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1}},[{...signal,side:'PE'}]);
    const client=board();
    const delta=await screen.findByLabelText('Option points from entry');
    expect(delta).toHaveTextContent(expected+' pts from entry');
    expect(delta).toHaveAttribute('data-tone',tone);
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('requires a valid session rather than an administrator role',async()=>{
    mocks.get.mockRejectedValue(Object.assign(new Error('Sign in required'),{status:401}));
    const client=board();
    await screen.findByText(/Sign in again to access signals/);
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
});

describe('APEX central settings',()=>{
  function panel(){
    const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
    render(<QueryClientProvider client={client}><ApexSettingsPanel/></QueryClientProvider>);
    return client;
  }
  it('shows unrestricted opportunity selection without changing account settings',async()=>{
    mockData();
    const client=panel();
    expect(await screen.findByText(/All eligible stock options are considered regardless/)).toBeVisible();
    expect(screen.queryByRole('checkbox',{name:'Enable minimum lot quantity'})).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not start outside the exchange session',async()=>{
    mockData({...fixture,phase:'MARKET_CLOSED',market_phase:'closed',reason:'closed'});
    const client=panel();
    await screen.findByText(/Scanner: MARKET CLOSED/);
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it.each(['READY','UNAVAILABLE','STOPPED'])('allows durable pause from %s before paper start',async(phase)=>{
    mockData({...fixture,phase});
    mocks.post.mockResolvedValue({...fixture,phase:'STOPPED',reason:'PAUSED_FOR_SESSION'});
    const client=panel();
    const pause=await screen.findByRole('button',{name:'Pause scanner for session'});
    await waitFor(()=>expect(pause).toBeEnabled());
    expect(mocks.post).not.toHaveBeenCalled();
    fireEvent.click(pause);
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/stop',{}));
    client.clear();
  });
  it('allows explicit scoped paper start only after scanner pause and matching paper status',async()=>{
    mockData({...fixture,phase:'STOPPED',reason:'PAUSED_FOR_SESSION'});
    const original=mocks.get.getMockImplementation()!;
    const paper={account_scope:'fixture',mode:'PAPER',live_execution:false,phase:'IDLE',configured:true,start_blockers:[],provisioning:{config:'PRESENT',db:'NOT_CREATED',validation:'NOT_CONFIGURED'}};
    mocks.get.mockImplementation(async(path:string)=>{
      if(path==='/api/v1/apex/status')return paper;
      if(path==='/api/v1/apex/report')return {account_scope:'fixture',history_state:'JOURNAL_UNAVAILABLE'};
      return original(path);
    });
    mocks.post.mockResolvedValue({...paper,phase:'RUNNING'});
    const client=panel();
    const summary=await screen.findByText('Paper trading & research');
    fireEvent.click(summary);
    const start=await screen.findByRole('button',{name:'Start paper experiment'});
    await waitFor(()=>expect(start).toBeEnabled());
    expect(await screen.findByText('JOURNAL UNAVAILABLE')).toBeVisible();
    expect(mocks.post).not.toHaveBeenCalled();
    fireEvent.click(start);
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/start?account_scope=fixture',{}));
    client.clear();
  });
  it('does not enable paper start for a different account scope',async()=>{
    mockData({...fixture,phase:'STOPPED',reason:'PAUSED_FOR_SESSION'});
    const original=mocks.get.getMockImplementation()!;
    mocks.get.mockImplementation(async(path:string)=>{
      if(path==='/api/v1/apex/status')return {account_scope:'other',mode:'PAPER',live_execution:false,phase:'IDLE',configured:true,start_blockers:[]};
      return original(path);
    });
    const client=panel();
    fireEvent.click(await screen.findByText('Paper trading & research'));
    await screen.findByText('Paper configuration or account scope unavailable.');
    expect(screen.getByRole('button',{name:'Start paper experiment'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not show lot preferences for a simulated account',async()=>{
    mockData({...fixture,phase:'BLOCKED',account_scope:null,reason:'REAL_MARKET_DATA_REQUIRED',connection_reason:'REAL_MARKET_DATA_REQUIRED'});
    const client=panel();
    await screen.findByRole('button',{name:'Connect Zerodha'});
    expect(screen.queryByRole('checkbox',{name:'Enable minimum lot quantity'})).toBeNull();
    expect(screen.getByRole('button',{name:'Start scanner'})).toBeDisabled();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
});

it('does not recount an older tracked signal outside the first durable history page',async()=>{
  const newest=Array.from({length:100},(_,i)=>({...signal,signal_id:'stored-'+i,symbol:'STORED '+i,timestamp_ms:signal.timestamp_ms+1000*(100-i)}));
  const older={...signal,signal_id:'older',symbol:'OLDER TRACKED'};
  mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[],tracked_signals:[older],recent_signals:[],generated:101,frames:100,rejected:0,contracts:2,stocks:1}},newest);
  const original=mocks.get.getMockImplementation()!;
  mocks.get.mockImplementation(async(path:string)=>{
    const data=await original(path);
    return path.includes('/history?')?{...data,total:101}:data;
  });
  const client=board();
  expect(await screen.findByText('101 generated signals')).toBeVisible();
  expect(screen.queryByRole('article',{name:'OLDER TRACKED'})).toBeNull();
  expect(screen.getAllByRole('article')).toHaveLength(100);
  client.clear();
});
