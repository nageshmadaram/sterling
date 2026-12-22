// Frozen, read-only UI validation records. Production code never imports this module.
export function studioGammaFixture(){
 const day='2026-12-18',at=Date.UTC(2026,11,18,5,0);
 const signal={id:'isolated-gamma-record',state:'armed',tier:'ENTRY',at_ms:at,underlying:'RELIANCE',reason:'Isolated UI observation',warnings:[],list_name:'BREAKOUT-CE',tag:'HOI-1',strong:false,
 instrument:{instrument_id:'222',tradingsymbol:'RELIANCE26DEC3000CE',option_type:'CE',strike:3000,expiry:'2026-12-24',lot_size:10,tick_size:.05,exchange:'NFO'},
 watch:{underlying_token:111,ref_price:2980,zone_edge:3000,atr_pct:3,oi:10000,candidates_n:2,dte:6,build_oi:10000,chain_ltp:100,carried:false},
 metrics:{oi_drop_pct:12,vol_ratio:2.4,base_low:99,base_high:101,a:true,b:true,c:true,h:true,strong:false,b_count:3},
 gates:{zone_gap_pct:.67,zone_limit_pct:1.5,avg_vol_lots:8,zero_vol_bars:0,f1:true,f2:true,unwind:true,gate_reasons:['fixture_read_only'],gate_unknown:[],passes:['zone','liquidity','direction','unwind'],tier:'ENTRY',quadrant:'SC'},
 levels:{ltp:102,entry:102,stop:null,t1:122.4,t2:142.8},snapshot:{}};
 const config={enabled:true,stop_mode:'both',execution_lots:1,auto_execute:false};
 const strategy={id:'gamma_move',name:'Gamma Unwind V1',contract_version:'GU-0.8.2-S1.6.0',reference_package:'Isolated UI fixture',spec_version:'S1.6.0',edition:'client',tagline:'Recorded UI validation',how_it_works:'Read-only validation',provenance:'isolated fixture',signal_parity:true,client_top_n_oi:1,execution_note:'No execution in this fixture.',enabled:true};
 return {signal,config,strategy,snapshot:{day,today:day,historical:false,recorded:true,source:'live_recorded',replay:{},coverage:[],replay_available:false,is_trading_day:true,latest_trading_day:day,history_days:[{day,signals:1,watches:1,last_run_ms:at,updated_ms:at,issue:'',source:'live_recorded'}],strategy,config,scan:{},session:null,candidates:[signal],positions:[],record:{trades:0,wins:0,losses:0,win_rate:null,consecutive_losses:0,consecutive_wins:0,realised_inr:0,day_realised_inr:0,day,verdict:'No realised trades in fixture'},mode:{is_paper:true,auto_execute:false,live_execution_enabled:false,note:'Read-only validation'},warnings:[],blockers:[]}};
}
