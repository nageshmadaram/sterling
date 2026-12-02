import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ApexBoard} from '../ApexBoard';
import {useKiteStatusCardStore} from '../../../../store/useKiteStatusCardStore';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../../utils/api',()=>({api:mocks}));
const fixture={phase:'READY',mode:'SIGNALS',account_scope:'fixture',session_date:'2026-11-30',market_phase:'continuous',capture:null,data:null,reason:null,live_execution:false};
const signal={signal_id:'record-1',symbol:'TEST CE',underlying:'TEST',token:10,side:'CE',strike:'100',expiry:'2026-12-29',lot_size:250,entry:'10.50',target:'11.50',stop:'9.50',velocity:'0.8',spread:'0.25',sequence:5,timestamp_ms:1796028000000,spot_at_signal:'100.1',option_ltp:'10.45'};
function mockData(status:Record<string,unknown>={...fixture},rows:typeof signal[]=[], historical:typeof signal[]=[]){
  mocks.get.mockImplementation(async(path:string)=>{
    if(path.endsWith('/settings'))return {account_scope:'fixture',preferences:{enabled:false,minimum:1000},effective:null};
    if(path.includes('/history?')){
      const past=path.includes('2026-11-29');
      const data=past?historical:rows;
      return {account_scope:'fixture',session_date:past?'2026-11-29':'2026-11-30',state:'RECORDED',signals:data,total:data.length,coverage:{state:'OBSERVED_FRAMES',frames:10,rejected:2,stocks:1,contracts:2}};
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
  const label=await screen.findByText('Diagnostics');
  const detail=label.closest('details')!;
  expect(detail.open).toBe(false);
  fireEvent.click(label);
  await waitFor(()=>expect(detail.open).toBe(true));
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
    expect(screen.getByText(/Scanner: READY/)).not.toBeVisible();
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
    expect(screen.getByText('11.50')).toBeVisible();
    expect(screen.getByText('100.2')).toBeVisible();
    expect(screen.getByText(/2026-12-29 · Lot 250/)).toBeVisible();
    expect(screen.getByText(/Frames: 10/)).not.toBeVisible();
    expect(screen.queryByText('T2')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('never labels a disconnected quote as fresh',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:false},data:{signals:[{...signal,spot_ltp:'999'}],recent_signals:[],generated:1,frames:10,rejected:0,stocks:1,contracts:2}},[signal]);
    const client=board();
    await screen.findByRole('article',{name:'TEST CE'});
    expect(screen.getByText(/IST · Outcome unknown/)).toBeVisible();
    expect(screen.queryByText('999')).toBeNull();
    expect(screen.queryByText(/IST · Fresh/)).toBeNull();
    client.clear();
  });
  it('allows explicit scanner stop without submitting orders',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:true}});
    mocks.post.mockResolvedValue({...fixture,phase:'STOPPED'});
    const client=board();
    await diagnostics();
    fireEvent.click(screen.getByRole('button',{name:'Stop scanner'}));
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
  it('saves an enabled custom lot filter using the scoped settings API',async()=>{
    mockData();
    mocks.post.mockResolvedValue({account_scope:'fixture',preferences:{enabled:true,minimum:250},effective:null});
    const client=board();
    fireEvent.click(await screen.findByText('Strategy settings'));
    const checkbox=await screen.findByRole('checkbox',{name:'Enable minimum lot quantity'});
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    fireEvent.change(screen.getByRole('spinbutton'),{target:{value:'250'}});
    fireEvent.click(screen.getByRole('button',{name:'Save settings'}));
    await waitFor(()=>expect(mocks.post).toHaveBeenCalledWith('/api/v1/apex/signals/settings',{account_scope:'fixture',enabled:true,minimum:250}));
    client.clear();
  });
  it('distinguishes observed target hits from unobserved levels without implying a fill',async()=>{
    const row={...signal,targets:['11.50','12.50','13.50','14.50'],target_reached:1,outcome_state:'WINDOW_ENDED'};
    mockData({...fixture},[row]);
    const client=board();
    const hit=await screen.findByText('T1 ✓');
    expect(hit.closest('[data-hit]')).toHaveAttribute('data-hit','true');
    expect(hit.closest('[data-observation]')).toHaveAttribute('data-observation','hit');
    expect(screen.getByText('T2').closest('[data-hit]')).toHaveAttribute('data-hit','false');
    expect(screen.getByText('T2').closest('[data-observation]')).toHaveAttribute('data-observation','not-observed');
    expect(screen.getByText('T1 ✓')).toBeVisible();
    expect(screen.getByText(/Signals only · No live execution/)).toBeVisible();
    const ladder=screen.getByRole('img',{name:/Option price ladder/});
    expect(ladder.querySelectorAll('.apx-ladder-target')).toHaveLength(0);
    expect(ladder.querySelectorAll('.apx-ladder-entry')).toHaveLength(1);
    expect(ladder.querySelector('.apx-ladder-entry-label')).toHaveTextContent('ENTRY');
    const entryTick=Number(ladder.querySelector('.apx-ladder-entry line')?.getAttribute('x1'));
    const firstTargetTick=Number(ladder.querySelector('[data-target-index="1"]')?.getAttribute('x1'));
    expect(firstTargetTick).toBeGreaterThan(entryTick);
    expect(ladder.querySelectorAll('[data-target-index]')).toHaveLength(4);
    expect(screen.getByRole('group',{name:'Stop and observed target levels'}).querySelectorAll('[data-observation="hit"]')).toHaveLength(1);
    expect(ladder.querySelector('[data-current-marker]')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('withholds unpaired underlying quotes while keeping the entry window visible',async()=>{
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[{...signal,spot_ltp:'999',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028000000}],recent_signals:[],generated:1,frames:10,rejected:0,contracts:2,stocks:1}},[signal]);
    const client=board();
    await screen.findByText(/IST · Entry window/);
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
    fireEvent.click(screen.getByRole('button',{name:'CE',exact:true}));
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
    expect(screen.getByText('11.50')).toBeVisible();
    const evidence=screen.getByText('Details');
    fireEvent.click(evidence);
    await waitFor(()=>expect(evidence.closest('details')?.open).toBe(true));
    expect(screen.getByText('Velocity at signal (points/s)')).toBeVisible();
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
    const live={...signal,spot_ltp:'101.1',option_ltp:'11.45',last_observed_option_ltp:'11.45',last_quote_ms:1796028001000,spot_paired_quote_ms:1796028001000,option_bid:'11.40'};
    mockData({...fixture,phase:'RUNNING',capture:{connected:true},data:{signals:[live],recent_signals:[],generated:1,frames:10,rejected:0,contracts:1,stocks:1}},[signal]);
    const client=board();
    await screen.findByText('Current stock price (LTP)');
    expect(screen.getByText('Stock price at signal').nextElementSibling?.textContent).toBe('100.1');
    expect(screen.getByText('Current stock price (LTP)').nextElementSibling?.textContent).toBe('101.1');
    const symbolLine=screen.getByText('Current stock price (LTP)').closest('.apx-symbol-line');
    expect(symbolLine).toHaveTextContent('TEST');
    expect(symbolLine).toHaveTextContent('101.1');
    expect(screen.getAllByText('Current stock price (LTP)')).toHaveLength(1);
    expect(screen.getByText('Stock price at signal').closest('.apx-contract')).toBe(symbolLine?.parentElement);
    expect(screen.getByText('Option price at signal').nextElementSibling?.textContent).toBe('10.45');
    expect(screen.getByText('Current option price (LTP)').nextElementSibling).toHaveTextContent('11.45');
    expect(screen.getByLabelText('Option points from entry').parentElement).toBe(screen.getByText('Current option price (LTP)').nextElementSibling);
    const anchor=screen.getByText('Entry').closest('[data-kind="entry"]');
    const current=screen.getByText('Current option price (LTP)').closest('.apx-hero-primary');
    expect(anchor?.parentElement).toBe(current?.parentElement);
    expect(anchor?.nextElementSibling).toBe(current);
    expect(anchor).toHaveTextContent('10.50');
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('+0.95 pts from entry');
    const ladder=screen.getByRole('img',{name:/Option price ladder/});
    const entryX=Number(ladder.querySelector('.apx-ladder-entry line')?.getAttribute('x1'));
    const currentX=Number(ladder.querySelector('[data-current-marker] circle')?.getAttribute('cx'));
    const targetX=Number(ladder.querySelector('.apx-ladder-axis')?.getAttribute('x2'));
    expect(ladder.querySelectorAll('[data-current-marker]')).toHaveLength(1);
    expect(currentX).toBeGreaterThan(entryX);
    expect(currentX).toBeLessThan(targetX);
    expect(screen.getByText('Current option bid').nextElementSibling?.textContent).toBe('11.40');
    expect(screen.getByText('Current option bid')).not.toBeVisible();
    expect(screen.getByText('Option price at signal')).not.toBeVisible();
    expect(screen.getByText(/Quote observed .* IST/).closest('[data-quote-state]')).toHaveAttribute('data-quote-state','observed');
    const signalMove=screen.getByText('+1.00 (+9.57%) vs signal LTP');
    expect(signalMove).not.toBeVisible();
    fireEvent.click(screen.getByText('Details'));
    await waitFor(()=>expect(signalMove).toBeVisible());
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('keeps recorded prices separate and does not present disconnected quotes as current',async()=>{
    const row={...signal,spot_ltp:'999',last_observed_option_ltp:'12.34',last_quote_ms:1796028001000};
    mockData({...fixture,phase:'STOPPED'},[row]);
    const client=board();
    await screen.findByText('Current stock price (LTP)');
    expect(screen.getByText('Current stock price (LTP)').nextElementSibling?.textContent).toBe('—');
    expect(screen.getByText('Current option price (LTP)').nextElementSibling).toHaveTextContent(/^—/);
    expect(screen.getByLabelText('Option points from entry')).toHaveTextContent('— pts from entry');
    expect(screen.getByRole('img',{name:/Option price ladder/}).querySelector('[data-current-marker]')).toBeNull();
    expect(screen.getByText(/Last recorded option LTP: 12.34/)).toBeVisible();
    expect(screen.getByText(/Live quote unavailable/).closest('[data-quote-state]')).toHaveAttribute('data-quote-state','unavailable');
    expect(screen.getByText('T1 ?').closest('[data-observation]')).toHaveAttribute('data-observation','unknown');
    expect(screen.queryByText('999')).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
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
