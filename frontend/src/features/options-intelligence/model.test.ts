import {describe,expect,it} from 'vitest';
import {futuresUniverseForEnabledExchanges,analyzeVisibleChain,expectedResearchOptionExchange,freshResearchSourceTime,futuresUniverse,researchFutureUnderlying,isBfoOnlyResearchUnderlying,verifiedOptionChainVenue} from './model';

const master=(exchange:'NFO'|'BFO',instruments:Array<Record<string,unknown>>,extra:Record<string,unknown>={})=>({
  exchange,source:'authenticated_broker_instrument_master',
  listing_scope:'all_rows_in_returned_broker_master',
  count:instruments.length,master_rows:instruments.length+1,
  instruments:instruments.map(row=>({segment:exchange+'-FUT',...row})),
  ...extra,
});

it('excludes disabled NFO/BFO cached masters from universe admission',()=>{
  const NFO=master('NFO',[{exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTYNOV',expiry:'2026-11-26'}]);
  const BFO=master('BFO',[{exchange:'BFO',instrument_type:'FUT',name:'SENSEX',tradingsymbol:'SENSEXNOV',expiry:'2026-11-27'}]);
  for(const enabled of [{NFO:true,BFO:false},{NFO:false,BFO:true},{NFO:false,BFO:false}]){
    const result=futuresUniverseForEnabledExchanges({NFO,BFO},enabled,'2026-11-08');
    expect(result.items.every(row=>enabled[row.exchange])).toBe(true);
    expect(result.items).toHaveLength(Number(enabled.NFO)+Number(enabled.BFO));
    expect(result.complete).toBe(false);
  }
});

describe('Sterling independent options research math',()=>{
  it('resolves empty Kite futures names only with a matching contract expiry',()=>{
    expect(researchFutureUnderlying('','NIFTY26NOVFUT','2026-11-26')).toBe('NIFTY');
    expect(researchFutureUnderlying(null,'SENSEX26NOVFUT','2026-11-27')).toBe('SENSEX');
    expect(researchFutureUnderlying('','M&M26NOVFUT','2026-11-26')).toBe('M&M');
    expect(researchFutureUnderlying('','NIFTY26DECFUT','2026-11-26')).toBeNull();
    expect(researchFutureUnderlying('','NIFTY25NOVFUT','2026-11-26')).toBeNull();
    expect(researchFutureUnderlying('','FAKEFUT','2026-11-26')).toBeNull();
    expect(researchFutureUnderlying('','NIFTY26NOVFUT','2026-13-40')).toBeNull();
    expect(researchFutureUnderlying('NIFTY','NIFTY26NOVFUT','2026-11-26')).toBe('NIFTY');
  });
  it('keeps zero-name futures from broker masters without claiming unverified contracts',()=>{
    const payload=master('NFO',[
      {exchange:'NFO',instrument_type:'FUT',name:'',tradingsymbol:'NIFTY26NOVFUT',expiry:'2026-11-26'},
    ]);
    const bfo=master('BFO',[
      {exchange:'BFO',instrument_type:'FUT',name:'',tradingsymbol:'SENSEX26NOVFUT',expiry:'2026-11-27'},
    ]);
    const got=futuresUniverse({NFO:payload,BFO:bfo},'2026-11-08');
    expect(got.complete).toBe(true);
    expect(got.items.map(row=>row.underlying)).toEqual(['NIFTY','SENSEX']);
    const mismatch=master('NFO',[
      {exchange:'NFO',instrument_type:'FUT',name:'',tradingsymbol:'NIFTY26DECFUT',expiry:'2026-11-26'},
    ]);
    expect(futuresUniverse({NFO:mismatch,BFO:bfo},'2026-11-08').complete).toBe(false);
  });
  it('discovers both exchanges from valid active futures and picks the nearest expiry',()=>{
    const got=futuresUniverse({
      NFO:master('NFO',[
        {exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTYDEC',expiry:'2026-12-31'},
        {exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTYNOV',expiry:'2026-11-26'},
        {exchange:'NFO',instrument_type:'FUT',name:'OLD',tradingsymbol:'OLD',expiry:'2026-10-01'},
      ]),
      BFO:master('BFO',[{exchange:'BFO',instrument_type:'FUT',name:'SENSEX',tradingsymbol:'SENSEXNOV',expiry:'2026-11-27'}]),
    },'2026-11-08');
    expect(got.complete).toBe(true);
    expect(got.items.map(x=>x.key)).toEqual(['NFO:NIFTY','BFO:SENSEX']);
    expect(got.items[0].contract).toBe('NIFTYNOV');
  });
  it('rejects malformed expiry dates and false-complete empty exchange results',()=>{
    const bfo=master('BFO',[{exchange:'BFO',instrument_type:'FUT',name:'SENSEX',tradingsymbol:'SENSEX26NOV',expiry:'2026-11-26'}]);
    const badNfo=master('NFO',[{exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTY26NOV',expiry:'2026-13-40'}]);
    const found=futuresUniverse({NFO:badNfo,BFO:bfo},'2026-11-08');
    expect(found.complete).toBe(false);
    expect(found.items.map(row=>row.underlying)).toEqual(['SENSEX']);
    expect(futuresUniverse({NFO:master('NFO',[]),BFO:bfo},'2026-11-08').complete).toBe(false);
  });
  it('does not present BFO-only futures as supported by the NFO-only chain backend',()=>{
    const bfo={key:'BFO:SENSEX',underlying:'SENSEX',exchange:'BFO' as const,expiry:'2026-11-26',contract:'SENSEXNOV'};
    const nfo={key:'NFO:NIFTY',underlying:'NIFTY',exchange:'NFO' as const,expiry:'2026-11-26',contract:'NIFTYNOV'};
    expect(isBfoOnlyResearchUnderlying('SENSEX',[bfo,nfo])).toBe(true);
    expect(isBfoOnlyResearchUnderlying('NIFTY',[bfo,nfo])).toBe(false);
    expect(isBfoOnlyResearchUnderlying('SENSEX',[bfo,{...nfo,key:'NFO:SENSEX',underlying:'SENSEX'}])).toBe(false);
    expect(isBfoOnlyResearchUnderlying('SENSEX',[])).toBe(false);
  });
  it('resolves the canonical SENSEX BFO research venue before loading the master',()=>{
    const bfo={key:'BFO:BANKEX',underlying:'BANKEX',exchange:'BFO' as const,expiry:'2026-11-26',contract:'BANKEXNOV'};
    const nfo={key:'NFO:NIFTY',underlying:'NIFTY',exchange:'NFO' as const,expiry:'2026-11-26',contract:'NIFTYNOV'};
    expect(expectedResearchOptionExchange('SENSEX',[])).toBe('BFO');
    expect(expectedResearchOptionExchange('BSE:SENSEX',[])).toBe('BFO');
    expect(expectedResearchOptionExchange('NIFTY 50',[])).toBe('NFO');
    expect(expectedResearchOptionExchange('BANKEX',[bfo,nfo])).toBe('BFO');
    expect(expectedResearchOptionExchange('BANKEX',[nfo])).toBe('NFO');
  });
  it('requires BFO exchange provenance while retaining original unlabelled NFO read compatibility',()=>{
    expect(verifiedOptionChainVenue('BFO','BFO')).toBe(true);
    expect(verifiedOptionChainVenue('BFO','NFO')).toBe(false);
    expect(verifiedOptionChainVenue('BFO',undefined)).toBe(false);
    expect(verifiedOptionChainVenue('BFO','unknown')).toBe(false);
    expect(verifiedOptionChainVenue('NFO','NFO')).toBe(true);
    expect(verifiedOptionChainVenue('NFO',undefined)).toBe(true);
    expect(verifiedOptionChainVenue('NFO','BFO')).toBe(false);
  });
  it('requires a trustworthy exchange response count',()=>{
    const nfo={instruments:[{exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTYNOV',expiry:'2026-11-26'}]};
    const bfo={count:1,instruments:[{exchange:'BFO',instrument_type:'FUT',name:'SENSEX',tradingsymbol:'SENSEXNOV',expiry:'2026-11-26'}]};
    expect(futuresUniverse({NFO:nfo,BFO:bfo},'2026-11-08').complete).toBe(false);
  });
  it('never claims complete All coverage when an exchange is missing',()=>{
    expect(futuresUniverse({NFO:{count:0,instruments:[]}},'2026-11-08').complete).toBe(false);
  });
  it('rejects missing provenance, inconsistent master counts and cross-exchange/segment records',()=>{
    const nfoRow={exchange:'NFO',instrument_type:'FUT',name:'NIFTY',tradingsymbol:'NIFTYNOV',expiry:'2026-11-26'};
    const bfoRow={exchange:'BFO',instrument_type:'FUT',name:'SENSEX',tradingsymbol:'SENSEXNOV',expiry:'2026-11-27'};
    const goodNfo=master('NFO',[nfoRow]);
    const goodBfo=master('BFO',[bfoRow]);
    expect(futuresUniverse({NFO:goodNfo,BFO:goodBfo},'2026-11-08').complete).toBe(true);
    for (const bad of [
      master('NFO',[nfoRow],{source:'unverified'}),
      master('NFO',[nfoRow],{listing_scope:'search_results'}),
      master('NFO',[nfoRow],{exchange:'BFO'}),
      master('NFO',[nfoRow],{count:2}),
      master('NFO',[nfoRow],{master_rows:0}),
      master('NFO',[{...nfoRow,segment:'NFO-OPT'}]),
      master('NFO',[{...nfoRow,exchange:'BFO'}]),
      master('NFO',[{...nfoRow,instrument_type:'CE'}]),
    ]) {
      const found=futuresUniverse({NFO:bad,BFO:goodBfo},'2026-11-08');
      expect(found.complete).toBe(false);
    }
  });
  it('expires research chain observations by broker source time, not API response time',()=>{
    const now=Date.parse('2026-11-08T09:45:00+05:30');
    expect(freshResearchSourceTime(now-30_000,now)).toBe(true);
    expect(freshResearchSourceTime(now-300_000,now)).toBe(true);
    expect(freshResearchSourceTime(now-300_001,now)).toBe(false);
    expect(freshResearchSourceTime(now+30_001,now)).toBe(false);
    expect(freshResearchSourceTime(undefined,now)).toBe(false);
    expect(freshResearchSourceTime(0,now)).toBe(false);
    expect(freshResearchSourceTime(Number.NaN,now)).toBe(false);
    expect(freshResearchSourceTime('2026-11-08',now)).toBe(false);
  });
  it('rejects any negative, noninteger, missing-finite or duplicate-strike OI',()=>{
    expect(analyzeVisibleChain([{strike:100,call:{oi:-1},put:{oi:1}}])).toBeNull();
    expect(analyzeVisibleChain([{strike:100,call:{oi:NaN},put:{oi:1}}])).toBeNull();
    expect(analyzeVisibleChain([{strike:100,call:{oi:1.1},put:{oi:1}}])).toBeNull();
    expect(analyzeVisibleChain([{strike:100,call:{oi:2}},{strike:100,put:{oi:3}}])).toBeNull();
    expect(analyzeVisibleChain([{strike:Infinity,call:{oi:1}}])).toBeNull();
  });
  it('computes PCR, OI walls and visible-strike max pain, with deterministic tie breaking',()=>{
    const got=analyzeVisibleChain([
      {strike:120,call:{oi:8},put:{oi:4}},
      {strike:100,call:{oi:3},put:{oi:9}},
      {strike:110,call:{oi:6},put:{oi:8}},
    ]);
    expect(got).not.toBeNull();
    expect(got?.callOi).toBe(17);
    expect(got?.putOi).toBe(21);
    expect(got?.pcr).toBeCloseTo(21/17);
    expect(got?.callWall).toBe(120);
    expect(got?.putWall).toBe(100);
    expect(got?.maxPainVisible).toBe(110);
  });
  it('reports unavailable rather than infinite PCR when reported call interest is explicitly zero',()=>{
    const got=analyzeVisibleChain([{strike:100,call:{oi:0},put:{oi:10}},{strike:110,call:{oi:0},put:{oi:5}}]);
    expect(got?.pcr).toBeNull();
    expect(got?.callWall).toBeNull();
  });
  it('rejects missing call and put legs rather than publishing fabricated zeros',()=>{
    expect(analyzeVisibleChain([{strike:100,call:null,put:{oi:10}}])).toBeNull();
    expect(analyzeVisibleChain([{strike:100,call:{oi:10},put:undefined}])).toBeNull();
    expect(analyzeVisibleChain([{strike:100,call:{oi:10},put:{oi:10}},{strike:110,call:{oi:2}}])).toBeNull();
  });
  it('reports max pain unavailable for zero total interest',()=>{
    const got=analyzeVisibleChain([{strike:100,call:{oi:0},put:{oi:0}}]);
    expect(got?.maxPainVisible).toBeNull();
  });
  it('rejects number overflow rather than publish fabricated large positions',()=>{
    const got=analyzeVisibleChain([{strike:100,call:{oi:Number.MAX_SAFE_INTEGER},put:{oi:3}}]);
    expect(got).toBeNull();
  });
});
