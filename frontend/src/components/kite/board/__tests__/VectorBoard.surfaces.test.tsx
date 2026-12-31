import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {VectorBoard,VectorSettingsPanel} from '../VectorBoard';

const get=vi.hoisted(()=>vi.fn());
vi.mock('../../../../utils/api',()=>({api:{get}}));
vi.mock('../../../../hooks/useKite',()=>({useKiteStatus:()=>({isSuccess:true,isError:false,data:{account_id:'account-1'}})}));
const reference={signalId:'r1',accountScope:'scope-1',underlying:'TEST',asset:'STOCK',contract:'TEST 100 CE',strike:100,expiry:'2026-12-31',side:'CE',horizon:'INTRADAY',setup:'fixture',timestampMs:1000,entryDeadlineMs:2000,entryAsk:10,underlyingAtSignal:100,underlyingStop:99,status:'ENTRY',researchOnly:true,lastObservedBid:11,lastObservedUnderlying:101};
const status={account_id:'account-1',account_scope:'scope-1',mode:'RESEARCH',live_execution:false,publication_ready:false,capture_connected:true,server_now_ms:3000,phase:'RUNNING',history_state:'RECORDED',research_references:[reference],signals:[]};
function mount(node:React.ReactNode){
 const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
 return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}
beforeEach(()=>get.mockReset());
afterEach(cleanup);
describe('VECTOR independent surfaces',()=>{
 it('does not present research references on the signals board',async()=>{
  get.mockResolvedValue(status);
  mount(<VectorBoard/>);
  await screen.findByText(/No actionable signals published/);
  expect(screen.queryByRole('article',{name:'TEST 100 CE'})).toBeNull();
 });
 it('preserves scoped research references in settings without an entry window',async()=>{
  get.mockResolvedValue(status);
  mount(<VectorSettingsPanel/>);
  const card=await screen.findByRole('article',{name:'TEST 100 CE'});
  expect(card.getAttribute('data-entry-window')).toBe('false');
  expect(screen.getByText('Research reference')).toBeTruthy();
 });
 it('does not present foreign-account research references',async()=>{
  get.mockResolvedValue({...status,account_id:'other'});
  mount(<VectorSettingsPanel/>);
  await screen.findByText('No recorded research references available.');
  expect(screen.queryByRole('article',{name:'TEST 100 CE'})).toBeNull();
 });
});

it('groups scoped research history by day without enabling entry',async()=>{
  const {fireEvent}=await import('@testing-library/react');
  const today=Date.parse('2026-12-31T10:00:00+05:30');
  get.mockResolvedValue({...status,server_now_ms:today+5000,research_references:[
    {...reference,timestampMs:today-86400000},
    {...reference,signalId:'r2',timestampMs:today},
    {...reference,accountScope:'other',signalId:'r3',timestampMs:today},
  ]});
  mount(<VectorBoard/>);
  fireEvent.click(await screen.findByRole('button',{name:'Research history'}));
  const cards=await screen.findAllByRole('article');
  expect(cards).toHaveLength(2);
  expect(cards.every(c=>c.getAttribute('data-entry-window')==='false')).toBe(true);
  expect(screen.getAllByRole('heading',{level:3})[0].textContent).toContain('Today');
});
