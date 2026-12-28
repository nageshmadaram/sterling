import React from 'react';
import {useEditionStore} from '../../../../studio/editionStore';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act,cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StepUpBoard } from '../StepUpBoard';
import { StepUpObservedHistory } from '../StepUpObservedHistory';
import { StepUpResearchPane, StepUpSettingsPanel } from '../StepUpNextPane';

const mockResync = vi.fn();
const mockGet=vi.hoisted(()=>vi.fn());
vi.mock('../../../../utils/api',()=>({api:{get:mockGet}}));
const today=()=>new Date(Date.now()+330*60000).toISOString().slice(0,10);
const renderResearch=(props:React.ComponentProps<typeof StepUpResearchPane>,view='legacy-history')=>{
  const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={qc}><StepUpResearchPane {...props}/></QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('StepUp tools'),{target:{value:view}});
};

const sampleResponse = {
  mode: 'SIGNALS' as const,
  live_execution: false as const,
  account_id: 'acc-1',
  session_date: '2026-12-09',
  session_phase: 'closed',
  market_open: false,
  updated_time: '17:07:49',
  hydrated_count: 42,
  total_count: 42,
  hydrating: false,
  reason: null,
  hydrate_error: null,
  provenance: {
    source: 'zerodha_kite',
    synthetic: false,
    ticker_subscribed: true,
    live_open_symbols: 42,
    live_tick_symbols: 42,
    recorded_ticks_replayed: 1200,
    live_ticks_applied: 50,
    backfill_1m_bars: 42,
  },
  next_strategy: {
    policy: 'stepup-next-v1',
    research_only: true as const,
    live_execution: false as const,
    option_economics_verified: false as const,
    profitability_verified: false as const,
    observed_symbols: 1,
    watch_count: 1,
    rows: [{ symbol: 'NIFTY', status: 'WATCH' as const, direction: 'BUY' as const,
      watch_side: 'CE' as const, ltp: 25963.35, entry: 25937.9, target: 25998,
      stop: 25912.9, reward_risk: 1.7, momentum_r: 0.5, efficiency: 0.7,
      trigger_price: 25963.35, trigger_time: '15:25:20', received_at: '2026-12-09T15:25:20+05:30',
      transitions: 1, reason: 'Underlying watch only' }],
  },
  buy_count: 1,
  sell_count: 1,
  abstained_count: 0,
  buy_rows: [
    {
      rank: 1,
      side_table: 'BUY' as const,
      symbol: 'NIFTY',
      exchange: 'NSE',
      tradingsymbol: 'NIFTY 50',
      instrument_type: 'index' as const,
      ltp: 25963.35,
      chg: 28,
      pct_chg: 0.11,
      open: 25937.9,
      high: 26041.85,
      low: 25840.2,
      direction: 'BUY' as const,
      signal_time: '15:30:00',
      signal_time_note: 'Completed candle close proxy',
      entry: 25937.9,
      entry_level: 'open',
      exit: 25998,
      exit_level: 'high1',
      stoploss: 25912.9,
      last_signal: 'sell/stoploss at25963.35',
      active: true,
      unavailable_reason: null,
    },
  ],
  sell_rows: [
    {
      rank: 1,
      side_table: 'SELL' as const,
      symbol: 'ADANIENSOL',
      exchange: 'NSE',
      tradingsymbol: 'ADANIENSOL',
      instrument_type: 'stock' as const,
      ltp: 1290,
      chg: -54.2,
      pct_chg: -4.2,
      open: 1343.4,
      high: 1343.4,
      low: 1286.3,
      direction: 'SELL' as const,
      signal_time: '15:25:20',
      entry: 1294,
      entry_level: 'low4',
      exit: 1280,
      exit_level: 'low5',
      stoploss: 1300,
      last_signal: 'buy/stoploss at1288',
      active: true,
      unavailable_reason: null,
    },
  ],
  pending_rows: [{ symbol: 'PAYTM', unavailable_reason: 'Missing completed symbol candles', data_source: 'incomplete_history' }],
};

let currentSim = false;
vi.mock('../../../../store/useViewStore', () => ({
  useIsSimulation: () => currentSim,
}));
vi.mock('../../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ isSuccess: true, data: { connected: true, account_id: 'acc-1' } }),
}));
vi.mock('../../../../hooks/useStepUp', () => ({
  useStepUpPaperHistory: () => ({isFetching:false,isError:false,data:undefined,refetch:vi.fn()}),
  useStepUpHistory: () => ({ isFetching: false, isError: false, data: undefined, refetch: vi.fn() }),
  useStepUpSignals: () => ({ isSuccess: true, isLoading: false, isError: false, data: sampleResponse }),
  resyncStepUpSignals: (...args: unknown[]) => mockResync(...args),
}));

function renderBoard(onOpenChart = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <StepUpBoard onOpenChart={onOpenChart} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));
  localStorage.clear();
  currentSim = false;
  mockResync.mockReset().mockResolvedValue(sampleResponse);
  mockGet.mockReset().mockImplementation(async(path:string)=>{
    if(path.includes('dynamic-scan?'))return {signal_source:'original',mode:new URLSearchParams(path.split('?')[1]).get('mode'),market_open:false,live_execution:false,watches:[],original_ticker:null,reason:null};
    if(path.includes('next-observed-history?'))return {session_date:new URLSearchParams(path.split('?')[1]).get('session_date'),rows:[],reason:null,live_execution:false,research_only:true,active_state_restorable:false,capacity_reached:false};
    if(path.includes('/universe?'))return {config:{mode:'auto',segments:['NSE'],include:[],exclude:[]},revision:'fixture',items:[],coverage:{},unavailable_saved_keys:[],match_count:0};
    throw Error('Unexpected request '+path);
  });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('StepUpBoard', () => {
  it('renders dual BUY and SELL PHP-compatible 8-column tables and controls', () => {
    const onOpenChart = vi.fn();
    const { container } = renderBoard(onOpenChart);

    expect(screen.getByRole('table', { name: 'NIFTY & WEIGHTAGE STOCKS' })).toBeTruthy();
    expect(screen.getByRole('table', { name: 'BANKNIFTY & WEIGHTAGE STOCKS' })).toBeTruthy();
    for (const hdr of ['Indices', 'Ltp', 'signal', 'Entry', 'Exit', 'stoploss', 'OHL', 'Last signal']) {
      expect(screen.getAllByRole('columnheader', { name: hdr })).toHaveLength(2);
    }
    expect(screen.getByText('O-H same')).toBeTruthy();
    expect(screen.getByText('1m close proxy + observed quotes')).toBeTruthy();
    expect(screen.getByText('PAYTM')).toBeTruthy();
    expect(screen.getByText('Missing completed symbol candles')).toBeTruthy();
    expect(screen.getByText('15:30:00').closest('td')?.getAttribute('title')).toContain('Completed candle');

    fireEvent.click(screen.getByRole('button', { name: '1.NIFTY' }));
    expect(onOpenChart).toHaveBeenCalledWith('NSE:NIFTY 50');

    const htmlLink = screen.getByRole('link', { name: 'HTML View' });
    expect(htmlLink.getAttribute('href')).toBe('/stepup-signals.html');
    expect(htmlLink.getAttribute('target')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /Sterling Theme/i }));
    expect(container.querySelector('.stepup-board')?.getAttribute('data-php-theme')).toBe('true');

    fireEvent.change(screen.getByRole('searchbox', { name: 'Filter StepUp symbols' }), {
      target: { value: 'ADANI' },
    });
    expect(screen.queryByRole('button', { name: '1.NIFTY' })).toBeNull();
    expect(screen.getByRole('button', { name: '1.ADANIENSOL' })).toBeTruthy();
  });

  it('keeps PHP intact and shows only Unified/Sectoral signals and dated history', async () => {
    // PHP fidelity clock fixture: Wednesday, 10:00 IST, independent of real wall clock.
    vi.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-12-09T10:00:00+05:30'));
    renderBoard();
    expect(screen.getByRole('tab',{name:'StepUp PHP'}).getAttribute('aria-selected')).toBe('true');
    fireEvent.click(screen.getByRole('tab',{name:/StepUp Next New/}));
    expect(screen.getByRole('tab',{name:'Unified'}).getAttribute('aria-selected')).toBe('true');
    expect(screen.queryByLabelText('StepUp tools')).toBeNull();
    expect(screen.queryByText('Runtime verification')).toBeNull();
    expect(screen.queryByText('Import security and sector classification')).toBeNull();
    await screen.findByText(/Market closed/);
    fireEvent.click(screen.getByRole('tab',{name:'Sectoral'}));
    await waitFor(()=>expect(mockGet).toHaveBeenCalledWith(expect.stringContaining('mode=sector'),expect.anything()));
    fireEvent.click(screen.getByRole('button',{name:'Single date'}));
    fireEvent.change(screen.getByLabelText('Recorded session date'),{target:{value:today()}});
    await screen.findByText(/historical evidence unavailable for this session/i);
    expect(screen.queryByText('WATCH CE')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Today · Live'}));
    await screen.findByText(/Market closed/);
    fireEvent.click(screen.getByRole('tab',{name:'StepUp PHP'}));
    expect(screen.getByRole('table',{name:'NIFTY & WEIGHTAGE STOCKS'})).toBeTruthy();
  });

  it('opens recorded history after close without requesting live scanner', async () => {
    vi.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-12-09T16:50:00+05:30'));
    renderBoard();
    fireEvent.click(screen.getByRole('tab',{name:/StepUp Next New/}));
    expect(screen.getByRole('button',{name:'Today · Recorded'})).toBeTruthy();
    await screen.findByText(/historical evidence unavailable for this session/i);
    expect(mockGet.mock.calls.some(([path])=>String(path).includes('dynamic-scan?'))).toBe(false);
    expect(screen.queryByText('WATCH CE')).toBeNull();
    fireEvent.click(screen.getByRole('tab',{name:'Sectoral'}));
    await screen.findByText(/historical evidence unavailable for this session/i);
    fireEvent.click(screen.getByRole('tab',{name:'StepUp PHP'}));
    expect(screen.getByRole('table',{name:'NIFTY & WEIGHTAGE STOCKS'})).toBeTruthy();
  });

  it('shows retained observations after close without treating them as actionable watches', () => {
    const data = {...sampleResponse.next_strategy,
      watch_count: 0,
      historical_watches: [{...sampleResponse.next_strategy.rows[0],
        status: 'HISTORICAL' as const, qualified_at: '2026-12-09T15:25:20+05:30', replayed: true}],
    };
    renderResearch({data,sessionDate:'2026-12-09',loading:false,marketOpen:false});
    expect(screen.getByRole('table', {name: 'RECORDED AND TICK-REPLAY SIGNALS'})).toBeTruthy();
    expect(screen.getByText(/Recorded ticker replay/)).toBeTruthy();
    expect(screen.queryByText('WATCH CE')).toBeNull();
  });

  it('displays failed resync and removes cached actionable rows', async () => {
    mockResync.mockRejectedValueOnce(new Error('network unavailable'));
    renderBoard();
    fireEvent.click(screen.getByRole('button', { name: 'Resync 09:15' }));
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('network unavailable'));
    expect(screen.queryByRole('button', { name: '1.NIFTY' })).toBeNull();
    expect(screen.getByText('PAYTM')).toBeTruthy();
  });

  it('refuses live broker quotes inside simulation workspace', () => {
    currentSim = true;
    renderBoard();
    expect(screen.getByRole('status').textContent).toContain('Switch to Broker book');
  });
});


describe('StepUp Next date navigation', () => {
  it('navigates prior dates and returns to the current session', () => {
    renderResearch({data:sampleResponse.next_strategy,sessionDate:'2026-12-09',loading:false,marketOpen:false});
    const dateInput=screen.getByLabelText('History session date') as HTMLInputElement;
    fireEvent.click(screen.getByRole('button',{name:'Previous date'}));
    expect(dateInput.value).toBe('2026-12-08');
    fireEvent.click(screen.getByRole('button',{name:'Next date'}));
    expect(dateInput.value).toBe('2026-12-09');
    fireEvent.change(dateInput,{target:{value:'2026-11-20'}});
    fireEvent.click(screen.getByRole('button',{name:'Load history'}));
    expect(dateInput.value).toBe('2026-11-20');
    fireEvent.click(screen.getByRole('button',{name:'Current session'}));
    expect(dateInput.value).toBe('2026-12-09');
  });
});


it('keeps historical dates selectable without a live quote session date', () => {
  renderResearch({loading:false,marketOpen:false,blocked:'Reconnect Kite'});
  const input = screen.getByLabelText('History session date') as HTMLInputElement;
  expect(input.value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  const current = input.value;
  fireEvent.click(screen.getByRole('button', {name: 'Previous date'}));
  expect(input.value < current).toBe(true);
  fireEvent.click(screen.getByRole('button', {name: 'Current session'}));
  expect(input.value).toBe(current);
});

it('keeps paper evidence separate from actionable watches and ordinary history', () => {
  renderResearch({data:sampleResponse.next_strategy,sessionDate:'2026-12-09',loading:false,marketOpen:false});
  fireEvent.change(screen.getByLabelText('StepUp tools'),{target:{value:'paper'}});
  expect(screen.getByRole('button', {name: 'Load paper history'})).toBeTruthy();
  expect(screen.queryByRole('table', {name: 'StepUp Next research signals'})).toBeNull();
  expect(screen.queryByText('WATCH CE')).toBeNull();
});

it('keeps classification, research and runtime verification in independent StepUp settings', async()=>{
  const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={qc}><StepUpSettingsPanel/></QueryClientProvider>);
  expect(screen.getByLabelText('StepUp tools')).toBeTruthy();
  expect(screen.getByText('Import security and sector classification')).toBeTruthy();
  expect(screen.getByText('Original fixed-universe live research')).toBeTruthy();
  expect(screen.queryByRole('tab',{name:'Unified'})).toBeNull();
  expect(screen.queryByRole('tab',{name:'Sectoral'})).toBeNull();
  expect(screen.getAllByText('Runtime verification').length).toBeGreaterThan(0);
  expect(mockGet.mock.calls.some(([path])=>String(path).includes('next-runtime-status'))).toBe(false);
  expect(mockGet.mock.calls.some(([path])=>String(path).includes('dynamic-scan'))).toBe(false);
});

describe('compact StepUp history',()=>{
  it('never fetches or displays legacy replay when a past Unified session has no evidence',async()=>{
    const day=new Date(Date.now()+330*60000-86400000).toISOString().slice(0,10);
    mockGet.mockImplementation(async(path:string)=>{
      if(path.includes('next-observed-history?'))return {session_date:day,rows:[],reason:'NO_RECORDED_EVIDENCE',live_execution:false,research_only:true,active_state_restorable:false,capacity_reached:false,reconstructed_history:null};
      throw Error('Unexpected request '+path);
    });
    const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
    render(<QueryClientProvider client={qc}><StepUpObservedHistory day={day} mode="unified"/></QueryClientProvider>);
    await screen.findByText('Signals —');
    expect(screen.getByText(/Unified historical evidence unavailable/)).toBeTruthy();
    expect(screen.queryByText(/Original StepUp replay/)).toBeNull();
    expect(screen.queryByText(/42\/42/)).toBeNull();
    expect(mockGet.mock.calls.some(([p])=>String(p).includes('/stepup/signals?')||String(p).includes('next-legacy-records'))).toBe(false);
  });
  it('renders full-universe reconstructed qualifications, deduplicates IDs, paginates and switches layouts without refetching',async()=>{
    const day=new Date(Date.now()+330*60000-86400000).toISOString().slice(0,10);
    const records=Array.from({length:12},(_,i)=>({
      symbol:'STOCK'+String(i).padStart(2,'0'),key:'NSE:STOCK'+String(i).padStart(2,'0'),observation_id:day+':'+i,
      mode:'unified',actionable:false,outcome:'NOT_TRACKED',watch_side:i%2?'PE':'CE',
      qualified_at:day+'T10:'+String(i).padStart(2,'0')+':00+05:30',
      received_at:day+'T10:'+String(i).padStart(2,'0')+':00+05:30',
      ltp:100,entry:100,stop:i%2?102:98,target:i%2?96:104,reward_risk:2,rank:i+1
    }));
    mockGet.mockImplementation(async(path:string)=>{
      if(path.includes('next-observed-history?'))return {session_date:day,rows:[],reason:'NO_RECORDED_EVIDENCE',live_execution:false,research_only:true,active_state_restorable:false,capacity_reached:false,reconstructed_history:{source:'original_unified_capture_replay',rows:[...records,records[0]],candidate_count:220,ticker_supported:220,ticker_seeded:211,frames:1200,capacity_reached:false,capture_issues:[],source_commit:'a'.repeat(40),live_execution:false,actionable:false}};
      throw Error('Unexpected request '+path);
    });
    const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
    const {container}=render(<QueryClientProvider client={qc}><StepUpObservedHistory day={day} mode="unified"/></QueryClientProvider>);
    await screen.findByText('12 signals');
    expect(screen.getAllByRole('region',{name:'Historical signals'})).toHaveLength(1);
    expect(screen.getByRole('table',{name:'Historical signal list'}).querySelectorAll('tbody tr')).toHaveLength(10);
    expect(screen.getByText('1–10 of 12')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Next'}));
    expect(screen.getByText('11–12 of 12')).toBeTruthy();
    expect(screen.getByRole('table',{name:'Historical signal list'}).querySelectorAll('tbody tr')).toHaveLength(2);
    fireEvent.click(screen.getByRole('button',{name:'Switch to card view'}));
    expect(screen.queryByRole('table',{name:'Historical signal list'})).toBeNull();
    expect(container.querySelectorAll('article.stepup-qualified-card')).toHaveLength(2);
    expect(screen.getByText('11–12 of 12')).toBeTruthy();
    fireEvent.change(screen.getByRole('searchbox',{name:'Search historical signals'}),{target:{value:'STOCK00'}});
    expect(container.querySelectorAll('article.stepup-qualified-card')).toHaveLength(1);
    expect(screen.getByText('1–1 of 1')).toBeTruthy();
    expect(mockGet.mock.calls.filter(([p])=>String(p).includes('/stepup/signals?'))).toHaveLength(0);
    expect(screen.getByText(/220 eligible candidates/)).toBeTruthy();
  });
});

it('preserves distinct exchange-qualified underlying identities in both layouts',async()=>{
  const day=today();
  const rows=['NSE','BSE'].map((exchange,i)=>({observation_id:exchange+'-1',mode:'unified',key:exchange+':TEST',symbol:'TEST',sector:null,watch_side:'CE',ltp:100+i,entry:100+i,stop:98,target:104,reward_risk:2,rank:i+1,qualified_at:day+'T10:00:00+05:30',received_at:day+'T10:00:00+05:30',actionable:false,outcome:'NOT_TRACKED'}));
  mockGet.mockImplementation(async(path:string)=>{
    if(path.includes('next-observed-history?'))return {session_date:day,rows,reason:null,live_execution:false,research_only:true,active_state_restorable:false,capacity_reached:false};
    throw Error('Unexpected request '+path);
  });
  const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
  const {container}=render(<QueryClientProvider client={qc}><StepUpObservedHistory day={day} mode="unified"/></QueryClientProvider>);
  await screen.findByText('2 signals');
  expect(screen.getByText('NSE:TEST')).toBeTruthy();
  expect(screen.getByText('BSE:TEST')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Switch to card view'}));
  expect(container.querySelectorAll('article.stepup-qualified-card')).toHaveLength(2);
  expect(screen.getByText(/NSE:TEST/)).toBeTruthy();
  expect(screen.getByText(/BSE:TEST/)).toBeTruthy();
});

it('shares Studio version and period selectors with Current controls without losing date selection',()=>{
 vi.spyOn(Date,'now').mockReturnValue(Date.parse('2026-12-09T16:50:00+05:30'));
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));renderBoard();
 fireEvent.change(screen.getByRole('combobox',{name:'StepUp version'}),{target:{value:'next'}});
 fireEvent.change(screen.getByRole('combobox',{name:'StepUp period'}),{target:{value:'recent'}});
 expect(screen.getByLabelText('From date')).toHaveValue('2026-12-02');expect(screen.getByLabelText('To date')).toHaveValue('2026-12-08');
 fireEvent.change(screen.getByLabelText('From date'),{target:{value:'2026-12-05'}});
 expect(screen.getByRole('combobox',{name:'StepUp period'})).toHaveValue('range');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(screen.queryByRole('combobox',{name:'StepUp version'})).not.toBeInTheDocument();
 expect(screen.getByRole('tab',{name:/StepUp Next New/})).toHaveAttribute('aria-selected','true');
 expect(screen.getByRole('button',{name:'Date range'})).toHaveAttribute('aria-pressed','true');
 expect(screen.getByLabelText('From date')).toHaveValue('2026-12-05');
 fireEvent.click(screen.getByRole('button',{name:'Recent sessions'}));
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 expect(screen.getByRole('combobox',{name:'StepUp version'})).toHaveValue('next');expect(screen.getByRole('combobox',{name:'StepUp period'})).toHaveValue('recent');
 expect(screen.getByLabelText('From date')).toHaveValue('2026-12-02');expect(screen.getByLabelText('To date')).toHaveValue('2026-12-08');expect(mockResync).not.toHaveBeenCalled();
});

it('keeps the Studio side selector and Current side buttons on the same source filter',()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));renderBoard();
 fireEvent.change(screen.getByRole('combobox',{name:'StepUp side'}),{target:{value:'BUY'}});
 expect(screen.getByRole('button',{name:/^BUY \(/})).toHaveAttribute('aria-pressed','true');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(screen.queryByRole('combobox',{name:'StepUp side'})).not.toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:/^SELL \(/}));
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 expect(screen.getByRole('combobox',{name:'StepUp side'})).toHaveValue('SELL');expect(mockResync).not.toHaveBeenCalled();
});
