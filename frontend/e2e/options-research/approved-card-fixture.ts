import type {Card} from '../../src/features/options-intelligence/PcrAutomaticScan';
import type {Intelligence} from '../../src/features/options-intelligence/PcrSignalIntelligence';
export const now=1794889800000;
const e:Intelligence={version:'pcr-card-intelligence-v1',qualified:false,scope:{underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',symbol:'AXISBANKTESTCE',strike:1400,side:'call'},source_ms:now-500,prior_ms:now-35500,strike_count:3,
 premium_change:.59,oi:10520,oi_change:520,spot_change:2.8,additions:{call:8000,put:14400},reductions:{call:4200,put:1800},
 totals:{call:123000,put:137760},prior_totals:{call:119200,put:125160},atm_strike:1400,
 call_iv:21.2,put_iv:22.4,call_iv_change:.4,put_iv_change:.8,call_walls:[1410],put_walls:[1390],max_pain:[1400]};
export const card:Card={underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',mode:'continuation',side:'call',
 strike:1400,symbol:'AXISBANKTESTCE',spot:1398.4,ltp:25.1,max_entry:26,entry_reference:24.5,quantity:100,
 quote_ms:now-1000,signal_ms:now-500,full_loss_reference:2500,intelligence:e,planning:{version:'pcr-planning-levels-v1',
 target_reference:26.5,stop_reference:22.5,stop_reason:null,round_trip_cost:50,target_rupees:150,stop_rupees:250,
 reference_only:true,actual_fill:false}};
