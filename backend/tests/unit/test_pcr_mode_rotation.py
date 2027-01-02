import asyncio
from datetime import datetime
import json
import time
import pytest
from app.services import pcr_mode_rotation as modes, scan_scheduler, db
from app.services import pcr_opportunity_ledger as ledger, pcr_transient_scalp as scalp
from app.api.v1.endpoints.research_workspace import PcrForegroundScan

def clock(h,m):
    return int(datetime(2026,12,31,h,m,tzinfo=modes.store.IST).timestamp()*1000)

@pytest.fixture
def enrolled(monkeypatch,tmp_path):
    g=dict(auto_board=True,valid_until_ms=clock(16,0),evidence_id='test',
        board_history=dict(retention_allowed=True,publish_allowed=True,storage_root=str(tmp_path),
            min_free_bytes=1024**3,max_db_bytes=4*1024**3),
        assumptions=dict(lots=1,cost_rupees=100.,target_rupees=500.,loss_budget=25000.,
          max_spread_points=2.,annual_rate=.06,scenario_seconds=60,max_skew_ms=2000,
          up_bps=50.,down_bps=-50.,iv_shift_pp=0.,min_spot_bps=1.,min_imbalance=.1,forward_method='parity'))
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'research.db'))
    monkeypatch.setattr(db,'_available',True)
    monkeypatch.setattr(modes.board,'permission',lambda *_:g)
    monkeypatch.setattr(modes.automatic,'now_ms',lambda:clock(13,0))
    monkeypatch.setattr(modes.automatic,'_jobs',{})
    monkeypatch.setattr(modes.automatic,'INTERVAL_SECONDS',0)
    monkeypatch.setenv(modes.ENV,json.dumps([dict(owner='u',account='a',modes=modes.EXTRA,
        profile='zerodha-research-v1',valid_until_ms=g['valid_until_ms'],evidence_id='fixture')]))
    return g

def test_verified_series_and_evidence(monkeypatch,enrolled):
    rows=[dict(exchange='NFO',segment='NFO-OPT',name='NIFTY',expiry='2026-12-31',strike=k,
        instrument_type=kind) for k in (100,110) for kind in ('CE','PE')]
    day=datetime(2026,12,31).date()
    assert not modes.discover({'NFO':rows[:-1]},day,['NFO'])
    r=modes.Rotation(series=modes.discover({'NFO':rows},day,['NFO']))
    assert not modes.enrollment('u','wrong')
    assert not r.choose('u','a',['NFO'],clock(12,0),PcrForegroundScan.model_validate)
    r.series=[('NFO','NIFTY','2027-01-12')]
    monkeypatch.delenv(modes.btst.ENV,raising=False)
    monkeypatch.setattr(modes.btst,'next_session',lambda *_:'2027-01-01')
    assert not r.choose('u','a',['NFO'],clock(15,5),PcrForegroundScan.model_validate)
    assert r.states['BTST']=='evidence'
    enrolled['auto_board']=False
    assert not modes.enrollment('u','a')

@pytest.mark.asyncio
@pytest.mark.parametrize("mode",["Expiry","Dual","BTST"])
async def test_lane_uses_three_scoped_samples_and_history(monkeypatch,enrolled,mode):
    scheduler=scan_scheduler.ScanScheduler()
    monkeypatch.setattr(scan_scheduler,'scheduler',scheduler)
    monkeypatch.setattr(modes.btst,'next_session',lambda *_:'2027-01-01')
    monkeypatch.setattr(modes.btst,'grant',lambda *_:{})
    r=modes.Rotation(series=[('NFO','NIFTY','2027-01-12' if mode=='BTST' else '2026-12-31')])
    if mode=='Dual':
        r.last[('Expiry','NFO','NIFTY')]=1
    choice=r.choose('u','a',['NFO'],clock(15,5) if mode=='BTST' else clock(13,0),PcrForegroundScan.model_validate)
    assert choice[1]==mode
    lane=scan_scheduler.Lane((),None,time.monotonic()+300,task=asyncio.current_task())
    scheduler.lanes[('kite','u','a','extended-pcr')]=lane
    calls=[]
    async def check(): pass
    check.write_guard=lambda conn:None
    async def read(p,identity):
        calls.append(identity)
        return dict(account_id='a',underlying=p.underlying,exchange=p.exchange,expiry=p.expiry,mode=p.mode,
            monitor_id='a'*32,qualified=False,live_entry_authorized=False,retention='transient_memory_only',
            remaining=6-len(calls),observations=len(calls),evaluated_ms=clock(13,0),
            result=dict(status='wait',card=None,reason='No eligible candidate'))
    await r.run(choice,owner='u',account='a',lane=lane,check=check,read=read,capture=None,deadline=clock(15,30))
    assert calls==[None,'a'*32,'a'*32]
    assert r.states[mode]=='wait'
    row,=ledger.index('u','a')['rows']
    assert row['strategy']==mode and row['instrument_class']=='index' and not row['live']

def test_scalp_uses_only_connected_tokens_and_saves_no_depth(monkeypatch,enrolled):
    r=modes.Rotation(contracts=[('XYZ','2027-01-12','XYZCE',1,2,100)])
    info=dict(connected=True,account_id='a',subscribed=[2])
    monkeypatch.setattr(scalp.ticker,'status',lambda _:info)
    assert not r.choose('u','a',['NFO'],clock(13,0),None)
    info['subscribed'].append(1)
    assert not r.choose('u','a',['NFO'],clock(13,0),None)
    monkeypatch.setattr(scalp.ticker,'pcr_full_tokens',lambda *_:{1,2})
    assert r.choose('u','a',['NFO'],clock(13,0),None)[1]=='Scalp'
    monkeypatch.setattr(scalp,'permission',lambda *_:enrolled)
    result=dict(contract=dict(account='a',underlying='XYZ',symbol='XYZCE',token=2,expiry='2027-01-12',side='call'),
        strike=100,status='candidate',live_entry_authorized=False,
        signal=dict(callback_ms=clock(13,0),entry_cap=10.,quantity=100,bid=9.,depth=['raw']))
    modes.save_scalp('u','a',r.contracts[0],result,lambda _:None,enrolled)
    row,=ledger.index('u','a')['rows']
    assert row['strategy']=='Scalp' and 'depth' not in str(row) and 'bid' not in str(row)


def test_btst_review_must_stay_identical_across_scheduled_reads(enrolled,monkeypatch,tmp_path):
    from types import SimpleNamespace
    t=clock(15,5)
    monkeypatch.setattr(modes.automatic,'now_ms',lambda:t)
    monkeypatch.setattr(modes.btst,'next_session',lambda *_:'2027-01-01')
    path=tmp_path/"review.json"
    monkeypatch.setenv(modes.btst.REVIEW_FILE_ENV,str(path))
    grant=dict(owner='u',account='a',underlying='NIFTY',exchange='NFO',extended_allowed=True,
        transient_allowed=True,reviewed_ms=t-1000,valid_until_ms=t+600000,event_status='clear',
        event_coverage_through_ms=t+86400000,event_evidence_id='event-fixture',
        membership_evidence_id='membership-fixture',market_members={'NSE:A':11,'NSE:B':12},
        sector_members=['NSE:A','NSE:B'])
    path.write_text(json.dumps([grant]))
    path.chmod(0o600)
    r=modes.Rotation(series=[('NFO','NIFTY','2027-01-12')])
    _,mode,p=r.choose('u','a',['NFO'],t,PcrForegroundScan.model_validate)
    assert mode=='BTST'
    def current(o,a):
        return modes.scoped(o,a,p)
    scope=current('u','a')
    path.write_text(json.dumps([{**grant,'membership_evidence_id':'different'}]))
    assert current('u','a')!=scope
    path.unlink()
    with pytest.raises(modes.store.ResearchError):current('u','a')
    modes.automatic._jobs['u']=SimpleNamespace(account='a',owner='u',grant=scope,ended_ms=t,permission_check=current)
    assert modes.automatic.get('u','a') is None


@pytest.mark.parametrize('mode',['Intraday','Expiry','Dual','BTST'])
@pytest.mark.parametrize('hit,price',[('sl',8),('target',14)])
async def test_hit_survives_reload_and_close(enrolled,monkeypatch,mode,hit,price):
    from app.services import pcr_hits as hits
    from app.services.pcr_provider import Scope,KiteResearchProvider
    t = clock(15,3)
    observed = clock(9,25)+86400000 if mode=='BTST' else clock(15,4)
    monkeypatch.setattr(modes,'enrollment',lambda *_:modes.EXTRA)
    monkeypatch.setattr(modes.automatic,'now_ms',lambda:observed)
    monkeypatch.setattr(time,'time_ns',lambda:t*1000000)
    symbol = 'C + P' if mode=='Dual' else 'C'
    card = dict(signal_ms=t,symbol=symbol,exchange="NFO",entry_reference=10,
                dynamic_levels=dict(stop_reference=8,target_reference=14))
    payload=dict(strategy=mode,subtype='automatic_observation',status='candidate',
                 reply=dict(request={},result=dict(card=card),later_snapshot_ids=[]))
    with modes.store.connection() as conn:
        for account in ('a','b'):
            ledger._persist(conn,'u',account,payload)
    assert bool(hits.pending('u','a',t+1)) == (mode!='BTST')
    async def check(scope): assert scope.account=='a'
    class Client:
        async def get_quote(self,keys):
            stamp=datetime.fromtimestamp(observed/1000,modes.store.IST).isoformat()
            return {k:dict(timestamp=stamp,last_price=price/len(keys)) for k in keys}
    reader=KiteResearchProvider(Scope('kite','u','a'),Client(),check)
    await hits.observe(reader,'u','a',['NFO'],lambda _:None)
    assert hits.pending('u','a',observed)==[]
    hits.commit([('target' if hit=='sl' else 'sl',observed+1000,'u','a',ledger.index('u','a')['rows'][0]['id'])],lambda _:None)
    monkeypatch.setattr(time,'time_ns',lambda:(observed+86400000)*1000000)
    for read in (ledger.index,ledger.history,ledger.history):
        saved,=read('u','a')['rows']
        assert (saved['hit'],saved['hit_ms'])==(hit,observed)
        assert 'hit' not in read('u','b')['rows'][0]


def test_dual_requires_synchronized_post_entry_prices():
    from app.services.pcr_hits import detect
    t=clock(14,30)
    r=dict(mode='Dual',venue='NFO',symbol='C + P',start_ms=t-10000,end_ms=t+10000,
           stop=8,target=14,owner='x',account='a',id='1')
    def leg(offset):
        return dict(timestamp=datetime.fromtimestamp(t/1000+offset,modes.store.IST).isoformat(),last_price=8)
    for delta in (-2,1,-11):
        assert detect(r,{'NFO:C':leg(0),'NFO:P':leg(delta)},t) is None
    assert detect(r,{'NFO:C':leg(0)},t) is None


@pytest.mark.parametrize('price,hit',[(8,'sl'),(14,'target')])
def test_scalp_exit_from_later_ticks(enrolled,monkeypatch,price,hit):
    from app.services.pcr_hits import scalp_exit
    monkeypatch.setattr(scalp,'permission',lambda *_:enrolled)
    t=clock(13,0)
    signal=dict(callback_ms=t,entry_cap=11,quantity=100,bid=9,ask=10,
                evidence=dict(entry_reference=10,prior_bid=7))
    def tick(ms,p):
        return dict(callback_unix_ms=t+ms,tick=dict(last_price=p,mode='full',tradable=True,
                    instrument_token=42,exchange_timestamp=(t+ms)//1000))
    observed=scalp_exit([tick(0,6),tick(1000,price),tick(2000,6)],42,signal,5000,lambda *_:True)
    assert observed==dict(hit=hit,hit_ms=t+1000)
    assert not scalp_exit([tick(6000,price)],42,signal,5000,lambda *_:True)
    contract=('ABC','2027-01-25','ABCCE',1,42,100)
    result=dict(contract=dict(account='a',underlying='ABC',symbol='ABCCE',token=42,expiry=contract[1],side='call'),
        strike=100,status='candidate',live_entry_authorized=False,signal=signal,observed_exit=observed)
    monkeypatch.setattr(time,'time_ns',lambda:(t+6000)*1000000)
    modes.save_scalp('u','a',contract,result,lambda _:None,enrolled)
    monkeypatch.setattr(time,'time_ns',lambda:(t+86400000)*1000000)
    for read in (ledger.index,ledger.history):
        saved,=read('u','a')['rows']
        assert saved['result']['hit']==hit and 'bid' not in str(saved)
