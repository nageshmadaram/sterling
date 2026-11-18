import {expect,it} from 'vitest';
import {futuresUniverseForEnabledExchanges,isResearchFuturesMaster} from './model';
const valid={account_id:'broker-a',exchange:'NFO',source:'authenticated_broker_instrument_master',
  listing_scope:'all_rows_in_returned_broker_master',count:1,master_rows:2,
  instruments:[{exchange:'NFO',instrument_type:'FUT',segment:'NFO-FUT',name:'NIFTY',tradingsymbol:'NIFTY26NOVFUT',expiry:'2026-11-26'}]};
it('admits the existing dedicated endpoint envelope for its requested account and venue',()=>{
  expect(isResearchFuturesMaster(valid,'NFO','broker-a')).toBe(true);
  expect(isResearchFuturesMaster({...valid,exchange:'BFO'},'BFO','broker-a')).toBe(true);
  expect(isResearchFuturesMaster({...valid,instruments:[],count:0},'NFO','broker-a')).toBe(true);
});
it.each([
  null,[],{},'master',
  {...valid,account_id:'broker-b'},{...valid,account_id:undefined},
  {...valid,exchange:'BFO'},{...valid,exchange:undefined},
  {...valid,source:'fixture'},{...valid,source:undefined},
  {...valid,listing_scope:'search_results'},{...valid,listing_scope:undefined},
  {...valid,instruments:{}},{...valid,instruments:undefined},
  {...valid,count:0},{...valid,count:'1'},{...valid,count:1.5},{...valid,count:NaN},{...valid,count:Infinity},
  {...valid,master_rows:0},{...valid,master_rows:-1},{...valid,master_rows:0.5},{...valid,master_rows:'2'},
  {...valid,master_rows:NaN},{...valid,master_rows:Infinity},{...valid,master_rows:Number.MAX_SAFE_INTEGER+1},
])('refuses unbound or inconsistent master envelope %#',value=>{
  expect(isResearchFuturesMaster(value,'NFO','broker-a')).toBe(false);
});
it('requires a real account identity even when a malformed payload repeats it',()=>{
  for(const account of ['', ' ',0,null,undefined])expect(isResearchFuturesMaster({...valid,account_id:account},'NFO',account as string)).toBe(false);
});

it('distinguishes an explicitly disabled venue from a missing enabled source',()=>{
  const result=futuresUniverseForEnabledExchanges({}, {NFO:true,BFO:false},'2026-11-16');
  expect(result.items).toEqual([]);expect(result.complete).toBe(false);
  expect(result.notes).toContain('NFO instrument listing unavailable');
  expect(result.notes).toContain('BFO disabled in Exchange Filters; cached instruments are hidden.');
  expect(result.notes).not.toContain('BFO instrument listing unavailable');
});
