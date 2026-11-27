import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ExecutionAttributionDashboard } from '../ExecutionAttributionDashboard';

const state = vi.hoisted(()=>({view:'live' as 'live'|'simulation', replay:false, historical:false, get:vi.fn()}));
vi.mock('../../../store/useViewStore',()=>({useView:()=>state.view}));
vi.mock('../../../hooks/useReplayStore',()=>({useReplayActive:()=>state.replay,useReplayIsHistorical:()=>state.historical}));
vi.mock('../../../utils/api',()=>({api:{get:state.get}}));

function mount() {
  const qc=new QueryClient({defaultOptions:{queries:{retry:false}}});
  const tree=()=> <QueryClientProvider client={qc}><ExecutionAttributionDashboard/></QueryClientProvider>;
  const result=render(tree());
  return {...result,refresh:()=>result.rerender(tree())};
}
beforeEach(()=>{
  state.view='live';state.replay=false;state.historical=false;
  state.get.mockReset();
});
afterEach(cleanup);
describe('ExecutionAttributionDashboard',()=>{
  it('requires explicit load and distinguishes no evidence from zero risk',async()=>{
    state.get.mockImplementation(async (url:string)=>{
      if(url.endsWith('/accounts'))return {accounts:['a'],tenant_kind:'LIVE_TENANT'};
      if(url.includes('/inventory-reconciliation'))return {account_id:'a',tenant_kind:'LIVE_TENANT',holdings:[],holding_status_counts:{},report_observed_ms:1,owner_scoped_reservations:{intent_count:0,recorded_held_capital_inr:'0',by_order_origin:{},reservation_evidence_status_counts:{}},separate_or_unscoped_pnl_event_count:0,limitations:[]};
      const params=new URL('https://fixture.invalid'+url).searchParams;
      return {account_id:'a',tenant_kind:'LIVE_TENANT',start_day:params.get('start_day'),end_day:params.get('end_day'),observed_data:false,intent_count:0,fill_increment_count:0,strategies:{},fill_link_status_counts:{},fill_trace:[],ledger_recorded_realized_delta_inr:'0',fee_evidence:{increment_counts_by_class:{},recorded_fees_inr_by_class:{},contract_note_reconciliation:'NOT_ESTABLISHED'},submission_attempts:{count:0,coverage:'UNKNOWN',reason_counts:{},outcome_counts:{},trace:[]},separate_recorded_pnl_events:{count:0,recorded_pnl_inr:'0'},unscoped_legacy_pnl_event_count:0,limitations:[]};
    });
    mount();
    await waitFor(()=>expect(screen.getByRole('button',{name:'Load evidence'})).toBeEnabled());
    expect(state.get).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button',{name:'Load evidence'}));
    expect(await screen.findByText(/does not establish zero losses/)).toBeInTheDocument();
    expect(await screen.findByText(/Broker-reconciled free capital/)).toBeInTheDocument();
    expect(screen.getByText(/Contract-note reconciliation: not established/)).toBeInTheDocument();
  });
  it('never reads account evidence while historical replay is active',()=>{
    state.replay=true;mount();
    expect(screen.getByText(/Exit the historical replay view/)).toBeInTheDocument();
    expect(state.get).not.toHaveBeenCalled();
  });
  it('refuses account choices returned for a different tenant',async()=>{
    state.view='simulation';
    state.get.mockResolvedValue({accounts:['live-only'],tenant_kind:'LIVE_TENANT'});
    mount();
    expect(await screen.findByText(/No retained account evidence/)).toBeInTheDocument();
    expect(screen.queryByRole('option',{name:'live-only'})).toBeNull();
    expect(screen.getByRole('button',{name:'Load evidence'})).toBeDisabled();
  });
  it('hides previous tenant results and requires explicit reload on view switch',async()=>{
    state.get.mockImplementation(async()=>({accounts:state.view==='live'?['a']:['SIM-A'],tenant_kind:state.view==='live'?'LIVE_TENANT':'SIMULATION'}));
    const page=mount();
    await screen.findByRole('option',{name:'a'});
    state.view='simulation';page.refresh();
    await screen.findByRole('option',{name:'SIM-A'});
    expect(screen.queryByRole('option',{name:'a'})).toBeNull();
    expect(state.get.mock.calls.every(([url])=>url.endsWith('/accounts'))).toBe(true);
  });
});
