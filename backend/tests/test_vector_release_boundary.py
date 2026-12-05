from dataclasses import replace
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
import asyncio
import pytest
from app.engines.vector.universe import discover_universe
from app.engines.vector.journal import Journal,Entry,Progress,scope_key
from app.engines.vector.history_view import project

T=datetime(2026,12,4,10,0,tzinfo=ZoneInfo('Asia/Kolkata'))
EXP=date(2026,12,31)

class Client:
    def __init__(self):
        self.nse=[dict(exchange='NSE',segment='NSE',instrument_type='EQ',tradingsymbol='STK',instrument_token=1),
                  dict(exchange='NSE',segment='INDICES',instrument_type='',tradingsymbol='IDX',instrument_token=2)]
        self.nfo=[]
        for i,family in enumerate(('STK','INDEXFAMILY')):
            for j,side in enumerate(('CE','PE')):
                for k,strike in enumerate((100,110)):
                    self.nfo.append(dict(exchange='NFO',segment='NFO-OPT',name=family,
                        instrument_type=side,instrument_token=10+i*10+j*2+k,
                        tradingsymbol=f'{family}-{strike}-{side}',strike=strike,lot_size=25,expiry=EXP))
        self.quotes={'NSE:STK':dict(instrument_token=1,timestamp=T,last_price=101),
                     'NSE:IDX':dict(instrument_token=2,timestamp=T,last_price=101)}
    async def get_apex_instrument_master(self,exchange):
        return self.nse if exchange=='NSE' else self.nfo
    async def get_quote(self,keys):
        return {k:self.quotes[k] for k in keys if k in self.quotes}

def run(client,**kw):
    args=dict(stocks=('STK',),indices={'IDX':'INDEXFAMILY'},
        last_holding_dates={'STK':T.date(),'IDX':T.date()},strikes_per_side=1,
        max_tokens=12,max_age_seconds=5,active_entries=(),clock=lambda:T)
    args.update(kw)
    return asyncio.run(discover_universe(client,**args))

def entry(**kwargs):
    ms=int(T.timestamp()*1000)
    a=Entry('episode','STK','STOCK','MID_VCP','INTRADAY','CE',11,'STK-110-CE',110,
        EXP.isoformat(),ms,ms+5000,10,9.9,101,99,25,'fixture',25,1,T.date().isoformat())
    return replace(a,**kwargs)

def test_stock_and_index_both_sides_exact_identity():
    u=run(Client())
    assert {b.symbol for b in u.bindings}=={'STK','IDX'}
    assert {(q.underlying,q.side,q.strike) for q in u.contracts}=={
        (s,side,100) for s in ('STK','IDX') for side in ('CE','PE')}

def test_active_contract_outside_nearest_strike_is_retained():
    u=run(Client(),active_entries=(('s',entry()),))
    assert {q.token for q in u.contracts}=={10,11,12,20,22}

def test_missing_quote_is_reported_not_fabricated():
    c=Client(); c.quotes['NSE:STK']['timestamp']=T-timedelta(seconds=6)
    u=run(c)
    assert u.missing==('STK:SPOT',) and {b.symbol for b in u.bindings}=={'IDX'}

def test_duplicate_family_or_cross_family_token_refused():
    with pytest.raises(ValueError): run(Client(),indices={'IDX':'STK'})
    c=Client(); c.nfo[4]['instrument_token']=10
    with pytest.raises(ValueError): run(c)

def test_subscription_budget_refuses_overflow():
    with pytest.raises(ValueError): run(Client(),max_tokens=5)

def test_active_contract_missing_identity_refused():
    with pytest.raises(ValueError): run(Client(),active_entries=(('s',entry(contract='OTHER')),))

def test_research_history_is_scoped_and_never_live(tmp_path):
    j=Journal(tmp_path/'vector.sqlite3'); e=entry(); sid,new=j.admit('owner','a',e)
    assert new and j.admit('owner','a',e)==(sid,False)
    assert j.recent('owner','b')==[]
    r=j.recent('owner','a'); out=project('owner','a',r,e.timestamp_ms)
    assert out[0]['researchOnly'] and out[0]['status']=='UNCONFIRMED'
    assert out[0]['accountScope']==scope_key('owner','a') and 'quote' not in out[0]
    with pytest.raises(ValueError,match='scope'): project('owner','b',r,e.timestamp_ms)
    with pytest.raises(ValueError,match='clock'): project('owner','a',r,e.timestamp_ms-1)

def test_exit_without_quote_stays_unknown_and_terminal(tmp_path):
    j=Journal(tmp_path/'vector.sqlite3'); e=entry(); sid,_=j.admit('owner','a',e)
    p=Progress(1,e.timestamp_ms+1000,'EXIT','HOLDING_DEADLINE_MISSED')
    assert j.append('owner','a',sid,p)
    assert not j.open_entries('owner','a')
    row=project('owner','a',j.recent('owner','a'),p.timestamp_ms)[0]
    assert row['status']=='EXIT' and row['exitBid'] is None and row['researchOnly']
    with pytest.raises(ValueError): j.append('owner','a',sid,Progress(2,p.timestamp_ms+1,'TRACKING','late',10,101))
