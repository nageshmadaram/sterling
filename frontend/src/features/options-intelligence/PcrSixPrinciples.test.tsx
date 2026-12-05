import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrReplay} from './PcrReplay';
import {validEvidence,type EvidenceReply} from './PcrSixPrinciples';

const {get,post}=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get,post}}));
const scope={account:'a',underlying:'NIFTY',venue:'NFO'} as const;
const ids=['a','b','c'].map(x=>x.repeat(64));
const expiry='2026-11-26',t=1794889800000;
const pair={call:100,put:200};
const concentration={strikes:[100],share:1};
const leg={symbol:'CE',oi:100,delta_oi:-10,relative_oi_change:-.1,premium_change_pct:5,quadrant:'premium_up_oi_down'};
const reply=():EvidenceReply=>({
  account_id:'a',underlying:'NIFTY',exchange:'NFO',expiry,snapshot_ids:ids,calendar_policy:'fixture',
  result:{version:'pcr-six-principles-v1',qualified:false,scope:{provider:'kite',underlying:'NIFTY',exchange:'NFO',expiry},
    source_evidence_ms:t+120000,interval_minutes:1,strike_count:1,
    price_oi:{rows:[{strike:100,call:leg,put:{...leg,symbol:'PE',oi:200,delta_oi:10,quadrant:'premium_down_oi_up'}}],futures_quadrants:null},
    fresh_oi:{additions:{call:0,put:10},reductions:{call:10,put:0},addition_imbalance:1,reduction_imbalance:1,addition_pcr:null,reduction_pcr:0,
      addition_sign_persistent:true,reduction_sign_persistent:true,convention:'put-minus-call additions; call-minus-put reductions'},
    oi_dynamics:{totals:pair,prior_totals:{call:110,put:190},absolute_change:{call:-10,put:10},relative_change:{call:-10/110,put:10/190},
      pcr_velocity_per_minute:.2,pcr_acceleration_per_minute2:.1,concentration:{call:{prior:concentration,current:concentration},put:{prior:concentration,current:concentration}}},
    pcr_iv:{oi_pcr:2,prior_oi_pcr:190/110,cumulative_volume_pcr:null,interval_volume_pcr:null,atm_strike:100,atm_oi_pcr:2,
      reported_atm_call_iv_pct:15,reported_atm_put_iv_pct:null,reported_atm_skew_pp:null,reported_atm_call_change_pp:1,reported_atm_put_change_pp:null,
      iv_term_structure:null,premium_attribution:null},
    max_pain:{minimizing_listed_strikes:[100],listed_min:100,listed_max:100,objective:0,unit:'raw_provider_oi_times_strike_distance',coverage:'returned_strikes_only',settlement_prediction:false},
    price_action:{spot:102,spot_returns_bps:[100,99],futures:null,breadth:null,opening_range:null,regime:null},
    limitations:['Source time is not receipt-time causal proof']},
});
beforeEach(()=>{
  get.mockReset();post.mockReset();
  get.mockResolvedValue({account_id:'a',underlying:'NIFTY',exchange:'NFO',truncated:false,rows:ids.map((id,i)=>({id,asof_ms:t+i*60000}))});
});
afterEach(()=>{cleanup();});

it('evaluates exactly three ordered archive frames without simulated trade parameters',async()=>{
  post.mockResolvedValue(reply());
  render(<PcrReplay scope={scope}/>);
  fireEvent.click(screen.getByRole('button',{name:'Load saved observation index'}));
  fireEvent.change(await screen.findByLabelText('First decision observation'),{target:{value:ids[0]}});
  fireEvent.change(screen.getByLabelText('Last observation'),{target:{value:ids[2]}});
  fireEvent.change(screen.getByLabelText('Research method'),{target:{value:'evidence'}});
  fireEvent.change(screen.getByLabelText('Exact expiry'),{target:{value:expiry}});
  expect(screen.queryByLabelText('Net target (₹)')).toBeNull();
  const run=screen.getByRole('button',{name:'Evaluate six-principle evidence'});
  expect(run).toBeEnabled();
  fireEvent.click(run);
  await screen.findByRole('region',{name:'Six-principle PCR evidence'});
  expect(post).toHaveBeenCalledExactlyOnceWith('/api/v1/kite/research-workspace/pcr/six-principles',
    {account_id:'a',underlying:'NIFTY',exchange:'NFO',snapshot_ids:ids,expiry});
  expect(screen.getByText('Reduction imbalance (CE − PE)')).toBeTruthy();
  expect(screen.getByText(/Aligned futures, breadth, opening range and regime unavailable/)).toBeTruthy();
  expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
});

it('refuses mismatched archive scope and malformed evidence',()=>{
  const r=reply();
  expect(validEvidence(r,scope,ids,expiry)).toBe(true);
  expect(validEvidence({...r,account_id:'other'},scope,ids,expiry)).toBe(false);
  expect(validEvidence({...r,snapshot_ids:[...ids].reverse()},scope,ids,expiry)).toBe(false);
  expect(validEvidence({...r,result:{...r.result,strike_count:2}},scope,ids,expiry)).toBe(false);
});
