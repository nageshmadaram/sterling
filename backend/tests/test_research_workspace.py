"""Hermetic archive/numerical/authorization tests. All broker reads are doubles."""
from copy import deepcopy
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.services import db, research_workspace as store
from app.api.v1.endpoints import research_workspace as endpoint, kite

NOW = int(datetime.fromisoformat('2026-11-17T10:00:00+05:30').timestamp()*1000)


def chain(now=NOW, put=200, iv=20):
    return {'account_id':'a','research_adapter_version':1,'option_exchange':'NFO','spot':100,
            'oldest_quote_timestamp_ms':now,'chain':{'2026-11-26':[{'strike':100,'call':{'oi':100,'iv':iv},'put':{'oi':put,'iv':None}}]}}


def snapshot(now=NOW, put=200):
    return store.chain_snapshot(chain(now, put), 'NIFTY', 'a', now)


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path/'research_test.db'))
    monkeypatch.setattr(db, '_available', True)
    return store


@pytest.mark.parametrize('mutate',[
    lambda r:r.update(account_id='b'),lambda r:r.update(research_adapter_version=0),
    lambda r:r.update(oldest_quote_timestamp_ms=NOW-300001),lambda r:r.update(oldest_quote_timestamp_ms=NOW+30001),
    lambda r:r.update(oldest_quote_timestamp_ms=True),lambda r:r.update(spot=float('nan')),
    lambda r:r.update(chain={}),lambda r:r['chain']['2026-11-26'][0].update(put=None),
    lambda r:r['chain']['2026-11-26'][0]['call'].update(oi=-1),lambda r:r['chain']['2026-11-26'][0]['call'].update(oi=1.5),
    lambda r:r['chain']['2026-11-26'][0]['call'].update(iv=501),lambda r:r['chain']['2026-11-26'].append(deepcopy(r['chain']['2026-11-26'][0])),
])
def test_chain_fails_closed(mutate):
    raw=chain();mutate(raw)
    with pytest.raises(store.ResearchError):store.chain_snapshot(raw,'NIFTY','a',NOW)


def test_chain_null_iv_zero_oi_and_no_imputation():
    raw=chain(iv=0);raw['chain']['2026-11-26'][0]['call']['oi']=0
    result=store.chain_snapshot(raw,'NIFTY','a',NOW)
    exp=result['expiries'][0]
    assert exp['pcr'] is None and exp['rows'][0]['call_iv'] is None
    assert result['coverage']=='returned_strikes_only'


def master():
    return {'exchange':'NFO','source':'authenticated_broker_instrument_master','listing_scope':'all_rows_in_returned_broker_master','count':2,'master_rows':2,
            'instruments':[{'name':'NIFTY','exchange':'NFO','segment':'NFO-FUT','instrument_type':'FUT','tradingsymbol':'NIFTYNOV','expiry':'2026-11-26'},
                           {'name':'NIFTY','exchange':'NFO','segment':'NFO-FUT','instrument_type':'FUT','tradingsymbol':'NIFTYDEC','expiry':'2026-12-31'}]}


def quotes():
    return {key:{'last_price':price,'oi':100,'timestamp':'2026-11-17 10:00:00'} for key,price in [('NSE:NIFTY 50',100),('NFO:NIFTYNOV',102),('NFO:NIFTYDEC',105)]}


def test_curve_basis_calendar_spread_units_and_missing_spot():
    contracts=store.curve_contracts(master(),'NIFTY','NFO',NOW)
    result=store.curve_snapshot(contracts,quotes(),'NSE:NIFTY 50','NIFTY','NFO',NOW)
    assert result['contracts'][0]['basis']==2
    assert result['contracts'][0]['basis_pct']==2
    assert result['contracts'][0]['annualized_basis_pct']==pytest.approx(2*365/9)
    assert result['spreads'][0]['roll_spread']==3
    assert result['spreads'][0]['roll_pct']==pytest.approx((105/102-1)*100)
    q=quotes();q.pop('NSE:NIFTY 50')
    result=store.curve_snapshot(contracts,q,'NSE:NIFTY 50','NIFTY','NFO',NOW)
    assert result['contracts'][0]['basis'] is None and result['spreads'][0]['roll_spread']==3


def test_curve_refuses_temporal_join_or_missing_future():
    contracts=store.curve_contracts(master(),'NIFTY','NFO',NOW)
    q=quotes();q['NFO:NIFTYDEC']['timestamp']='2026-11-17 09:59:29'
    with pytest.raises(store.ResearchError):store.curve_snapshot(contracts,q,'NSE:NIFTY 50','NIFTY','NFO',NOW)
    q=quotes();q.pop('NFO:NIFTYDEC')
    with pytest.raises(store.ResearchError):store.curve_snapshot(contracts,q,'NSE:NIFTY 50','NIFTY','NFO',NOW)
    q=quotes();q['NSE:NIFTY 50']['timestamp']='2026-11-17 09:59:29'
    result=store.curve_snapshot(contracts,q,'NSE:NIFTY 50','NIFTY','NFO',NOW)
    assert result['contracts'][0]['basis'] is None


def test_expiry_day_annualization_is_unavailable():
    contracts=[{'contract':'NIFTYNOV','expiry':'2026-11-17'}]
    row=store.curve_snapshot(contracts,quotes(),'NSE:NIFTY 50','NIFTY','NFO',NOW)['contracts'][0]
    assert row['basis']==2 and row['annualized_basis_pct'] is None


def test_master_cannot_join_other_underlying_venue_or_bad_counts():
    for change in [{'source':'sample'},{'count':1},{'exchange':'BFO'}]:
        m=master();m.update(change)
        with pytest.raises(store.ResearchError):store.curve_contracts(m,'NIFTY','NFO',NOW)
    with pytest.raises(store.ResearchError):store.curve_contracts(master(),'OTHER','NFO',NOW)


def historical(rows):
    return store.historical_snapshot({'candles':rows},'NIFTYNOV','NIFTY','NFO','day',date(2026,11,16),date(2026,11,17),NOW)


def candles():return [['2026-11-16T09:15:00+0530',100,102,99,101,500,2000],['2026-11-17T09:15:00+0530',101,103,100,102,600,2100]]


def test_historical_oi_keeps_times_gaps_and_no_iv():
    r=historical(candles())
    assert r['candles'][1]['oi']==2100 and r['iv'] is None
    assert r['source']=='authenticated_broker_historical_oi'


@pytest.mark.parametrize('rows',[[],[candles()[0][:-1]],[candles()[0],candles()[0]],list(reversed(candles())),[['2026-11-16T09:15:00+0530',100,99,99,101,500,2000]],[['2026-11-18T09:15:00+0530',100,102,99,101,500,2000]]])
def test_historical_refuses_missing_oi_invalid_ranges_or_times(rows):
    with pytest.raises(store.ResearchError):historical(rows)


def test_durable_archive_dedup_owner_account_and_symbol_isolation(isolated):
    one=store.archive('owner','a',snapshot())
    assert store.archive('owner','a',snapshot())['id']==one['id']
    assert store.read('owner','a','NIFTY')['snapshot_count']==1
    for owner,account,symbol in [('other','a','NIFTY'),('owner','b','NIFTY'),('owner','a','SENSEX')]:
        assert store.read(owner,account,symbol)['snapshots']==[]
    with db.connection() as conn:
        assert conn.execute('SELECT COUNT(*) FROM research_snapshots').fetchone()[0]==1


def test_quota_and_unavailable_storage_do_not_claim_a_save(isolated,monkeypatch):
    monkeypatch.setattr(store,'MAX_SNAPSHOTS',1)
    store.archive('owner','a',snapshot())
    with pytest.raises(store.ResearchError):store.archive('owner','a',snapshot(NOW+1000))
    assert store.read('owner','a','NIFTY')['snapshot_count']==1
    monkeypatch.setattr(db,'_available',False)
    with pytest.raises(store.ResearchError):store.read('owner','a','NIFTY')


@pytest.fixture
def api_client(isolated,monkeypatch):
    user=SimpleNamespace(user_id='owner',view='')
    monkeypatch.setattr(endpoint.accounts,'get',lambda owner,account: object() if (owner,account)==('owner','a') else None)
    app=FastAPI();app.include_router(endpoint.router,prefix='/api/v1/kite')
    app.dependency_overrides[endpoint.get_current_user]=lambda:user
    with TestClient(app) as client:yield client,user


def test_endpoint_owner_scope_auth_dependency_and_untrusted_capture_rejected(api_client):
    client,user=api_client
    assert client.get('/api/v1/kite/research-workspace?account_id=b&underlying=NIFTY').status_code==403
    user.view='simulation'
    assert client.get('/api/v1/kite/research-workspace?account_id=a&underlying=NIFTY').status_code==403
    user.view=''
    assert client.post('/api/v1/kite/research-workspace/capture',json={'account_id':'a','underlying':'NIFTY','exchange':'NFO','kind':'chain','snapshot':snapshot()}).status_code==422
    for route in endpoint.router.routes:assert any(d.call==endpoint.get_current_user for d in route.dependant.dependencies)


def test_endpoint_capture_uses_account_bound_broker_not_browser_data(api_client,monkeypatch):
    client,_=api_client
    now=NOW
    monkeypatch.setattr(endpoint.time,'time',lambda:now/1000)
    async def payload(underlying,user,*,research,account_id):
        assert research and account_id=='a' and underlying=='NIFTY'
        return chain()
    monkeypatch.setattr(kite,'_option_chain_payload',payload)
    response=client.post('/api/v1/kite/research-workspace/capture',json={'account_id':'a','underlying':'NIFTY','exchange':'NFO','kind':'chain'})
    assert response.status_code==200,response.text
    assert response.json()['snapshot']['source']=='authenticated_broker_research_chain'
    result=client.get('/api/v1/kite/research-workspace?account_id=a&underlying=NIFTY').json()
    assert result['snapshot_count']==1


def test_endpoint_historical_verifies_token_and_disables_continuous_stitching(api_client,monkeypatch):
    client,_=api_client
    monkeypatch.setattr(endpoint.time,'time',lambda:NOW/1000)
    async def run(user,fn,*,expected_account_id):
        assert expected_account_id=='a'
        return await fn(broker)
    hist=AsyncMock(return_value={'candles':candles()})
    m=master()['instruments'][0]
    broker=SimpleNamespace(get_research_futures_universe=AsyncMock(return_value=master()),search_instruments=AsyncMock(return_value=[{**m,'instrument_token':123}]),get_historical=hist)
    monkeypatch.setattr(kite,'_run',run)
    body={'account_id':'a','underlying':'NIFTY','exchange':'NFO','contract':'NIFTYNOV','interval':'day','from_date':'2026-11-16','to_date':'2026-11-17'}
    response=client.post('/api/v1/kite/research-workspace/historical',json=body)
    assert response.status_code==200,response.text
    hist.assert_awaited_once_with(123,'day','2026-11-16 00:00:00','2026-11-17 23:59:59',continuous=False,oi=True)
    body['contract']='UNKNOWN'
    assert client.post('/api/v1/kite/research-workspace/historical',json=body).status_code==422
    assert hist.await_count==1


def test_new_chain_metadata_is_exact_and_absent_data_stays_unknown():
    raw=chain();leg=raw['chain']['2026-11-26'][0]['call'];leg.update(symbol='NIFTY26NOV100CE',ltp=5,volume=0,quote_timestamp_ms=NOW)
    raw['contract_metadata']={'NFO:NIFTY26NOV100CE':{'expiry':'2026-11-26','instrument_type':'CE','segment':'NFO-OPT','strike':100,'lot_size':50,'instrument_token':123}}
    row=store.chain_snapshot(raw,'NIFTY','a',NOW)['expiries'][0]['rows'][0]
    assert row['call_units']==50 and row['call_token']==123 and row['call_volume']==0
    assert row['put_units'] is None and row['put_volume'] is None and row['put_price'] is None
    raw['contract_metadata']['NFO:NIFTY26NOV100CE']['expiry']='2026-12-31'
    row=store.chain_snapshot(raw,'NIFTY','a',NOW)['expiries'][0]['rows'][0]
    assert row['call_token'] is None and row['call_symbol'] is None


def test_blank_master_name_requires_exact_month_year_suffix():
    m=master();m['instruments'][0].update(name='',tradingsymbol='NIFTY26NOVFUT')
    assert store.curve_contracts(m,'NIFTY','NFO',NOW)[0]['contract']=='NIFTY26NOVFUT'
    m['instruments'][0]['tradingsymbol']='NIFTY26DECFUT'
    assert len(store.curve_contracts(m,'NIFTY','NFO',NOW))==1


def test_pagination_orders_duplicate_source_times_without_cross_scope(isolated):
    for i in range(202):
        s=snapshot(NOW+i*1000);store.archive('owner','a',s)
    page=store.read('owner','a','NIFTY');assert len(page['snapshots'])==200 and page['next_cursor']
    older=store.read('owner','a','NIFTY',page['next_cursor']);assert len(older['snapshots'])==2
    assert {r['id'] for r in page['snapshots']}.isdisjoint(r['id'] for r in older['snapshots'])
    assert store.read('other','a','NIFTY',page['next_cursor'])['snapshots']==[]
    with pytest.raises(store.ResearchError):store.read('owner','a','NIFTY',"1' OR 1=1")


def test_saved_screener_is_owned_latest_per_symbol_venue(isolated):
    store.archive('owner','a',snapshot())
    newer=snapshot(NOW+1000,300);store.archive('owner','a',newer)
    store.archive('other','a',snapshot())
    rows=store.screen('owner','a')['rows'];assert len(rows)==1 and rows[0]['expiries'][0]['pcr']==3
    assert store.screen('owner','b')['rows']==[]


def test_official_participant_route_uses_fixed_origin_and_refuses_failed_download(api_client,monkeypatch):
    from tests.test_research_participants import report
    import httpx
    client,_=api_client
    calls=[]
    response_status=[200]
    class Response:
        @property
        def status_code(self):return response_status[0]
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def aiter_bytes(self):yield report().encode()
    class Transport:
        def __init__(self,**kwargs):assert kwargs['follow_redirects'] is False and kwargs['trust_env'] is False
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        def stream(self,method,url,**kwargs):calls.append((method,url,kwargs));return Response()
    monkeypatch.setattr(httpx,'AsyncClient',Transport)
    result=client.post('/api/v1/kite/research-workspace/participants',json={'account_id':'a','report_date':'2026-11-17'})
    assert result.status_code==200,result.text
    assert calls[0][0:2]==('GET','https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_17112026.csv')
    assert 'Authorization' not in calls[0][2]['headers']
    result=client.post('/api/v1/kite/research-workspace/participants',json={'account_id':'a','report_date':'2026-11-17','url':'http://127.0.0.1'})
    assert result.status_code==422 and len(calls)==1
    response_status[0]=404
    assert client.post('/api/v1/kite/research-workspace/participants',json={'account_id':'a','report_date':'2026-11-16'}).status_code==503
    assert store.read('owner','a','NSE-PARTICIPANTS')['snapshot_count']==1


@pytest.mark.asyncio
async def test_exact_metadata_reader_requires_session_and_rejects_ambiguous_contract(monkeypatch):
    from app.services.exchanges.kite.client import KiteClient
    client=KiteClient(api_key='fixture',access_token='fixture',is_paper=True)
    row={'tradingsymbol':'NIFTY26NOV100CE','expiry':'2026-11-26','strike':100,'lot_size':50,'instrument_token':123,'instrument_type':'CE','segment':'NFO-OPT','exchange':'NFO'}
    monkeypatch.setattr(client._instruments,'load',AsyncMock(return_value=[row]))
    result=await client.get_research_contract_metadata(['NFO:NIFTY26NOV100CE'])
    assert result['NFO:NIFTY26NOV100CE']['lot_size']==50
    monkeypatch.setattr(client._instruments,'load',AsyncMock(return_value=[row,row]))
    with pytest.raises(ValueError):await client.get_research_contract_metadata(['NFO:NIFTY26NOV100CE'])
    await client.close()


def test_archive_size_quota_refuses_new_writes_without_purging(isolated,monkeypatch):
    first=store.archive('owner','a',snapshot())
    monkeypatch.setattr(store,'MAX_ARCHIVE_BYTES',1)
    assert store.archive('owner','a',snapshot())['id']==first['id']
    with pytest.raises(store.ResearchError):store.archive('owner','a',snapshot(NOW+1000))
    assert store.read('owner','a','NIFTY')['snapshot_count']==1


def test_option_history_uses_owned_recorded_token_and_caps_at_expiry(api_client,monkeypatch):
    client,_=api_client
    raw=chain();raw['chain']['2026-11-26'][0]['call'].update(symbol='OPT100CE',ltp=5,quote_timestamp_ms=NOW)
    raw['contract_metadata']={'NFO:OPT100CE':{'expiry':'2026-11-26','strike':100,'lot_size':50,'instrument_token':321,'instrument_type':'CE','segment':'NFO-OPT'}}
    recorded=store.archive('owner','a',store.chain_snapshot(raw,'NIFTY','a',NOW))
    monkeypatch.setattr(endpoint.time,'time',lambda:NOW/1000)
    reader=AsyncMock(return_value={'candles':candles()})
    async def run(user,fn,*,expected_account_id):
        assert expected_account_id=='a'
        return await fn(SimpleNamespace(get_historical=reader,get_research_contract_metadata=AsyncMock(return_value={'NFO:OPT100CE':{**raw['contract_metadata']['NFO:OPT100CE'],'tradingsymbol':'OPT100CE'}})))
    monkeypatch.setattr(kite,'_run',run)
    body={'account_id':'a','snapshot_id':recorded['id'],'expiry':'2026-11-26','strike':100,'side':'call','interval':'day','from_date':'2026-11-16','to_date':'2026-11-17'}
    result=client.post('/api/v1/kite/research-workspace/option-history',json=body)
    assert result.status_code==200,result.text
    assert result.json()['snapshot']['metadata_source_snapshot']==recorded['id']
    reader.assert_awaited_once_with(321,'day','2026-11-16 00:00:00','2026-11-17 23:59:59',continuous=False,oi=True)
    assert client.post('/api/v1/kite/research-workspace/option-history',json={**body,'snapshot_id':'0'*64}).status_code==422
    assert client.post('/api/v1/kite/research-workspace/option-history',json={**body,'token':999}).status_code==422
    assert reader.await_count==1


def test_screen_capture_is_bounded_and_reports_partial_failures(api_client,monkeypatch):
    client,_=api_client
    monkeypatch.setattr(endpoint.time,'time',lambda:NOW/1000)
    async def run(user,fn,*,expected_account_id):
        assert expected_account_id=='a'
        return await fn(SimpleNamespace(get_research_futures_universe=AsyncMock(return_value=master())))
    async def read(underlying,user,*,research,account_id):return chain()
    monkeypatch.setattr(kite,'_run',run);monkeypatch.setattr(kite,'_option_chain_payload',read)
    response=client.post('/api/v1/kite/research-workspace/screen/capture',json={'account_id':'a','targets':[{'underlying':'NIFTY','exchange':'NFO'},{'underlying':'UNKNOWN','exchange':'NFO'}]})
    assert response.status_code==200,response.text
    assert [r['status'] for r in response.json()['results']]==['saved','unavailable']
    body={'account_id':'a','targets':[{'underlying':'NIFTY','exchange':'NFO'}]*4}
    assert client.post('/api/v1/kite/research-workspace/screen/capture',json=body).status_code==422
    body['targets']=body['targets'][:2]
    assert client.post('/api/v1/kite/research-workspace/screen/capture',json=body).status_code==422


def test_invalid_provider_calendar_time_and_unavailable_storage_are_explicit(api_client,monkeypatch):
    with pytest.raises(store.ResearchError):store.quote_ms('2026-02-31 10:00:00',NOW)
    client,_=api_client
    monkeypatch.setattr(db,'_available',False)
    assert client.get('/api/v1/kite/research-workspace?account_id=a&underlying=NIFTY').status_code==503


def test_single_observation_read_is_owner_and_account_scoped(api_client):
    client,_=api_client
    recorded=store.archive('owner','a',snapshot())
    assert client.get('/api/v1/kite/research-workspace/observation/'+recorded['id']+'?account_id=a').json()['snapshot']['id']==recorded['id']
    store.archive('other','a',snapshot(NOW+1000))
    other=store.archive('owner','b',snapshot(NOW+2000))
    assert client.get('/api/v1/kite/research-workspace/observation/'+other['id']+'?account_id=a').status_code==422
    assert client.get('/api/v1/kite/research-workspace/observation/'+recorded['id']+'?account_id=b').status_code==403

def test_pcr_capture_preserves_quote_evidence_without_imputation():
    raw=chain()
    raw.update(spot_quote_timestamp_ms=NOW,spot_price_origin="full_quote",spot_ohlc={"open":100,"high":105,"low":99,"close":98})
    leg=raw["chain"]["2026-11-26"][0]["call"]
    leg.update(symbol="OPT100CE",ltp=10,volume=0,quote_timestamp_ms=NOW,bid=9,ask=10,tick_size=.05,
               depth={"buy":[{"price":9,"quantity":50,"orders":1}],"sell":[{"price":10,"quantity":30,"orders":2}]})
    raw["contract_metadata"]={"NFO:OPT100CE":{"expiry":"2026-11-26","strike":100,"lot_size":50,"instrument_token":321,"instrument_type":"CE","segment":"NFO-OPT"}}
    got=store.chain_snapshot(raw,"NIFTY","a",NOW)
    row=got["expiries"][0]["rows"][0]
    assert got["spot_asof_ms"]==NOW and got["provider"]=="kite"
    assert row["call_bid"]==9 and row["call_depth"]["sell"][0]["quantity"]==30
    assert row["call_tick_size"]==.05 and row["put_depth"] is None
    leg["depth"]["sell"][0]["quantity"]=0
    assert store.chain_snapshot(raw,"NIFTY","a",NOW)["expiries"][0]["rows"][0]["call_depth"] is None
    raw["spot_price_origin"]="ltp_without_source_time"
    assert store.chain_snapshot(raw,"NIFTY","a",NOW)["spot_asof_ms"] is None


def test_replay_archive_sequence_is_ordered_and_owner_bound(isolated):
    ids=[store.archive("owner","a",snapshot(NOW+i*1000))["id"] for i in range(3)]
    got=store.find_many("owner","a",list(reversed(ids)))
    assert [s["asof_ms"] for s in got]==[NOW+2000,NOW+1000,NOW]
    for owner,account,keys in (("other","a",ids),("owner","b",ids),("owner","a",[ids[0]]*3),("owner","a",ids[:2]+["0"*64])):
        with pytest.raises(store.ResearchError):store.find_many(owner,account,keys)


def test_pcr_replay_index_does_not_return_other_accounts_or_payloads(isolated):
    own=store.archive("owner","a",snapshot())
    store.archive("other","a",snapshot(NOW+1000))
    result=store.replay_index("owner","a","NIFTY","NFO")
    assert result["rows"]==[{"id":own["id"],"asof_ms":NOW}]
    assert store.replay_index("owner","b","NIFTY","NFO")["rows"]==[]
    assert store.replay_index("owner","a","NIFTY","BFO")["rows"]==[]


def test_recorder_receipt_is_atomic_deduplicated_and_scoped(isolated,monkeypatch):
    from app.engines.pcr import recorder
    monkeypatch.setattr(store.time,"time",lambda:NOW/1000)
    s=snapshot()
    receipt=recorder.Receipt(NOW-20,NOW-10,NOW)
    token=store.begin_record("owner","a")
    result=store.archive("owner","a",s,receipt=receipt,lease=token)
    assert not result["deduplicated"]
    original=result["capture_receipt"]
    assert original["payload_available_ms"]==NOW-10
    assert original["wire_receipt_known"] is False
    assert original["oi_event_time_known"] is False
    assert store.recording_status("owner","a")["active"] is False
    with pytest.raises(recorder.RecorderBusy):
        store.begin_record("owner","a")
    monkeypatch.setattr(store.time,"time",lambda:(NOW+recorder.INTERVAL_MS)/1000)
    token=store.begin_record("owner","a")
    later=recorder.Receipt(NOW,NOW,NOW)
    same=store.archive("owner","a",s,receipt=later,lease=token)
    assert same["id"]==result["id"] and same["deduplicated"]
    assert same["capture_receipt"]==original
    assert store.recording_status("owner","a")["receipt_count"]==1
    assert store.recording_status("other","a")["receipt_count"]==0
    with pytest.raises(store.ResearchError):
        store.capture_receipt("other","a",result["id"])


def test_legacy_duplicate_never_backfills_receipt(isolated,monkeypatch):
    from app.engines.pcr import recorder
    monkeypatch.setattr(store.time,"time",lambda:NOW/1000)
    s=snapshot()
    old=store.archive("owner","a",s)
    token=store.begin_record("owner","a")
    new=store.archive("owner","a",s,lease=token,receipt=recorder.Receipt(NOW,NOW,NOW))
    assert new["id"]==old["id"] and new["deduplicated"]
    assert new["capture_receipt"] is None
    assert store.recording_status("owner","a")["receipt_count"]==0


def test_recorder_restart_expiry_fences_late_writer_and_release(isolated,monkeypatch):
    from app.engines.pcr import recorder
    monkeypatch.setattr(store.time,"time",lambda:NOW/1000)
    old=store.begin_record("owner","a")
    with pytest.raises(recorder.RecorderBusy):
        store.begin_record("owner","a")
    monkeypatch.setattr(store.time,"time",lambda:(NOW+recorder.LEASE_MS+1)/1000)
    new=store.begin_record("owner","a")
    assert old!=new
    store.cancel_record("owner","a",old)
    assert store.recording_status("owner","a")["active"]
    with pytest.raises(recorder.RecorderBusy):
        store.archive("owner","a",snapshot(),lease=old,receipt=recorder.Receipt(NOW,NOW,NOW))
    assert store.recording_status("owner","a")["snapshot_count"]==0
    store.archive("owner","a",snapshot(),lease=new,receipt=recorder.Receipt(NOW,NOW,NOW))
    assert store.recording_status("owner","a")["snapshot_count"]==1


def test_recorder_capacity_and_invalid_receipt_preserve_existing_data(isolated,monkeypatch):
    from app.engines.pcr import recorder
    monkeypatch.setattr(store.time,"time",lambda:NOW/1000)
    monkeypatch.setattr(recorder,"MAX_ACTIVE",1)
    token=store.begin_record("owner","a")
    with pytest.raises(recorder.RecorderBusy):
        store.begin_record("other","b")
    with pytest.raises(store.ResearchError,match="clock regressed"):
        store.archive("owner","a",snapshot(),lease=token,receipt=recorder.Receipt(NOW,NOW-1,NOW))
    assert store.recording_status("owner","a")["snapshot_count"]==0
    store.archive("owner","a",snapshot(),lease=token,receipt=recorder.Receipt(NOW,NOW,NOW))
    monkeypatch.setattr(store,"MAX_SNAPSHOTS",1)
    with pytest.raises(store.ResearchError,match="quota"):
        store.begin_record("owner","a")
    assert store.recording_status("owner","a")["snapshot_count"]==1


def test_recording_endpoint_opt_in_cooldown_and_receipt(api_client,monkeypatch):
    client,user=api_client
    monkeypatch.setattr(endpoint.time,"time",lambda:NOW/1000)
    read=AsyncMock(return_value=chain())
    monkeypatch.setattr(kite,"_option_chain_payload",read)
    base="/api/v1/kite/research-workspace"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","kind":"chain","recording":True}
    response=client.post(base+"/capture",json=body)
    assert response.status_code==200,response.text
    saved=response.json()["snapshot"]
    assert saved["capture_receipt"]["payload_available_ms"]==NOW
    assert client.post(base+"/capture",json=body).status_code==429
    assert read.await_count==1
    status=client.get(base+"/pcr/recorder-status",params={"account_id":"a"})
    assert status.status_code==200
    assert status.json()["automatic_recording"] is False
    assert status.json()["receipt_count"]==1
    obs=client.get(base+"/observation/"+saved["id"],params={"account_id":"a"})
    assert obs.json()["capture_receipt"]==saved["capture_receipt"]
    assert client.get(base+"/pcr/recorder-status",params={"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.post(base+"/capture",json=body).status_code==403
    assert read.await_count==1


def test_recording_failed_provider_does_not_save_or_retry(api_client,monkeypatch):
    from fastapi import HTTPException
    client,_=api_client
    monkeypatch.setattr(endpoint.time,"time",lambda:NOW/1000)
    read=AsyncMock(side_effect=HTTPException(503,"source unavailable"))
    monkeypatch.setattr(kite,"_option_chain_payload",read)
    base="/api/v1/kite/research-workspace"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","kind":"chain","recording":True}
    assert client.post(base+"/capture",json=body).status_code==503
    assert client.post(base+"/capture",json=body).status_code==429
    status=client.get(base+"/pcr/recorder-status",params={"account_id":"a"}).json()
    assert not status["active"] and status["receipt_count"]==0 and status["snapshot_count"]==0
    assert read.await_count==1


def test_batch_endpoint_reads_every_owned_capture_in_range(api_client,monkeypatch):
    client,_=api_client
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromtimestamp(NOW/1000,tz)
    monkeypatch.setattr(endpoint,"datetime",FixedDateTime)
    ids=[]
    for i in range(6):
        ids.append(store.archive("owner","a",snapshot(NOW+i*1000))["id"])
    store.archive("other","a",snapshot(NOW+9000))
    store.archive("owner","b",snapshot(NOW+10000))
    base="/api/v1/kite/research-workspace/pcr/continuation-batch"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO",
          "from_date":"2026-11-17","to_date":"2026-11-17","expiry":"2026-11-26",
          "window_size":5,"min_spot_bps":10.0,"min_imbalance":0.2,"lots":1,
          "cost_rupees":0.0,"target_rupees":100.0,"stop_rupees":100.0,
          "max_gap_ms":60000,"min_delay_ms":1000,"max_entry_delay_ms":30000}
    result=client.post(base,json=body)
    assert result.status_code==200,result.text
    reply=result.json()
    assert reply["snapshot_ids"]==ids
    assert reply["result"]["captures"]==6
    assert reply["result"]["unused_tail_captures"]==1
    assert reply["result"]["context_rejected"]==1
    assert reply["result"]["baseline"]["observed_net_pnl"] is None
    assert reply["result"]["qualified"] is False
    assert client.post(base,json={**body,"snapshot_ids":ids}).status_code==422
    assert client.post(base,json={**body,"account_id":"b"}).status_code==403


def test_six_principles_endpoint_owned_archive_only(api_client,monkeypatch):
    from app.services.kite_engine import market_hours
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    client,user=api_client
    ids=[]
    for i in range(3):
        t=NOW+i*60000
        frame=snapshot(t,200+i*10)
        frame.update(spot=100+i,spot_asof_ms=t)
        row=frame["expiries"][0]["rows"][0]
        for side,token,oi,price in (("call",1,100-i*10,10+i),("put",2,200+i*10,10-i)):
            row.update({side+"_symbol":side.upper(),side+"_token":token,
                        side+"_units":50,side+"_asof_ms":t,
                        side+"_oi":oi,side+"_price":price})
        ids.append(store.archive("owner","a",frame)["id"])
    url="/api/v1/kite/research-workspace/pcr/six-principles"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO",
          "snapshot_ids":ids,"expiry":"2026-11-26"}
    result=client.post(url,json=body)
    assert result.status_code==200,result.text
    reply=result.json()
    assert reply["snapshot_ids"]==ids
    assert reply["result"]["fresh_oi"]["reduction_imbalance"]==1
    assert reply["result"]["qualified"] is False
    assert client.post(url,json={**body,"exchange":"BFO"}).status_code==422
    assert client.post(url,json={**body,"snapshot_ids":ids[::-1]}).status_code==422
    assert client.post(url,json={**body,"prices":[100,101]}).status_code==422
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.post(url,json=body).status_code==403


def test_strike_comparison_reads_only_owned_chain_and_curve(api_client,monkeypatch):
    from app.services.kite_engine import market_hours
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    client,user=api_client
    frame=snapshot()
    frame.update(spot=100,spot_asof_ms=NOW)
    row=frame["expiries"][0]["rows"][0]
    for i,side in enumerate(("call","put")):
        row.update({side+"_symbol":side.upper(),side+"_token":i+1,side+"_units":50,
                    side+"_asof_ms":NOW,side+"_price":8.1,side+"_bid":8.0,side+"_ask":8.2,
                    side+"_tick_size":.05,side+"_depth":{
                        "buy":[{"price":8.0,"quantity":50,"orders":1}],
                        "sell":[{"price":8.2,"quantity":50,"orders":1}]}})
    curve=store.curve_snapshot(store.curve_contracts(master(),"NIFTY","NFO",NOW),
                               quotes(),"NSE:NIFTY 50","NIFTY","NFO",NOW)
    chain_id=store.archive("owner","a",frame)["id"]
    curve_id=store.archive("owner","a",curve)["id"]
    other_curve=deepcopy(curve)
    other_curve["contracts"][0]["price"]=103
    foreign_id=store.archive("other","a",other_curve)["id"]
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","chain_id":chain_id,
          "curve_id":curve_id,"expiry":"2026-11-26","mode":"dual","lots":1,
          "cost_rupees":10.0,"target_rupees":50.0,"loss_budget":2000.0,"max_spread_points":2.0,
          "annual_rate":0.0,"expiry_ms":int(datetime.fromisoformat("2026-11-26T15:30:00+05:30").timestamp()*1000),
          "scenario_ms":NOW+60000,"max_skew_ms":2000,"up_bps":4000.0,"down_bps":-4000.0,"iv_shift_pp":0.0}
    url="/api/v1/kite/research-workspace/pcr/strike-comparison"
    response=client.post(url,json=body)
    assert response.status_code==200,response.text
    reply=response.json()
    assert reply["chain_id"]==chain_id and reply["curve_id"]==curve_id
    assert reply["result"]["returned_strikes"]==1
    assert reply["result"]["candidate_count"]==1
    assert reply["result"]["qualified"] is False
    assert client.post(url,json={**body,"curve_id":foreign_id}).status_code==422
    assert client.post(url,json={**body,"forward":102}).status_code==422
    assert client.post(url,json={**body,"exchange":"BFO"}).status_code==422
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.post(url,json=body).status_code==403


def test_comparison_index_and_continuation_selection_scope(api_client,monkeypatch):
    from app.services.kite_engine import market_hours
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    client,user=api_client
    ids=[]
    for i in range(3):
        t=NOW-(2-i)*1000
        frame=snapshot(t,200+i*10)
        frame.update(spot=98+i,spot_asof_ms=t)
        row=frame["expiries"][0]["rows"][0]
        for j,side in enumerate(("call","put")):
            row.update({side+"_symbol":side.upper(),side+"_token":j+1,side+"_units":50,
                        side+"_asof_ms":t,side+"_price":8+i if side=="call" else 8-i,
                        side+"_oi":100-i*10 if side=="call" else 100+i*10,
                        side+"_bid":8.0,side+"_ask":8.2,side+"_tick_size":.05,
                        side+"_depth":{"buy":[{"price":8.0,"quantity":50,"orders":1}],
                                       "sell":[{"price":8.2,"quantity":50,"orders":1}]}})
        ids.append(store.archive("owner","a",frame)["id"])
    curve=store.curve_snapshot(store.curve_contracts(master(),"NIFTY","NFO",NOW),
                               quotes(),"NSE:NIFTY 50","NIFTY","NFO",NOW)
    cid=store.archive("owner","a",curve)["id"]
    other=deepcopy(curve)
    other["contracts"][0]["price"]=103
    foreign=store.archive("other","a",other)["id"]
    base="/api/v1/kite/research-workspace/pcr"
    scope={"account_id":"a","underlying":"NIFTY","exchange":"NFO"}
    idx=client.get(base+"/comparison-index",params=scope).json()
    assert [r["id"] for r in idx["chain"]]==ids
    assert [r["id"] for r in idx["curve"]]==[cid]
    assert idx["chain_truncated"] is False and idx["curve_truncated"] is False
    body={**scope,"chain_id":ids[2],"prior_chain_ids":ids[:2],"curve_id":cid,
          "expiry":"2026-11-26","mode":"continuation","lots":1,
          "cost_rupees":10.0,"target_rupees":50.0,"loss_budget":2000.0,"max_spread_points":2.0,
          "annual_rate":0.0,"expiry_ms":int(datetime.fromisoformat("2026-11-26T15:30:00+05:30").timestamp()*1000),
          "scenario_ms":NOW+60000,"max_skew_ms":2000,"up_bps":4000.0,"down_bps":-4000.0,
          "iv_shift_pp":0.0,"min_spot_bps":10.0,"min_imbalance":.1}
    url=base+"/continuation-selection"
    r=client.post(url,json=body)
    assert r.status_code==200,r.text
    assert r.json()["result"]["selected_strike"]==100
    assert r.json()["result"]["qualified"] is False
    # Use all owned later captures in the range, not client-selected exit IDs.
    later_ids=[]
    for i,bid in enumerate((8.0,10.0),1):
        later=deepcopy(frame)
        t=NOW+i*1000
        later.update(asof_ms=t,spot=101,spot_asof_ms=t)
        row=later["expiries"][0]["rows"][0]
        row.update(call_asof_ms=t,put_asof_ms=t,call_price=bid,call_bid=bid,call_ask=round(bid+.2,2),
                   call_depth={"buy":[{"price":bid,"quantity":50,"orders":1}],
                               "sell":[{"price":round(bid+.2,2),"quantity":50,"orders":1}]})
        later_ids.append(store.archive("owner","a",later)["id"])
        store.archive("other","a",later)
    lifecycle_body={**body,"end_ms":NOW+2000,"min_entry_delay_ms":1000,
                    "max_entry_delay_ms":5000,"max_gap_ms":10000,"max_hold_ms":10000,
                    "stop_rupees":100.0,"trail_activation_rupees":100.0,"trail_distance_rupees":50.0,
                    "exit_mode":"target","structure_exit":True}
    lifecycle_url=base+"/continuation-lifecycle"
    response=client.post(lifecycle_url,json=lifecycle_body)
    assert response.status_code==200,response.text
    life=response.json()
    assert life["later_snapshot_ids"]==later_ids
    assert life["result"]["sampled_net_pnl"]==80
    assert life["result"]["decision"]==r.json()["result"]
    assert life["result"]["actual_net_pnl"] is None
    publish=base+"/opportunities/evaluate"
    saved=client.post(publish,json=lifecycle_body)
    assert saved.status_code==200,saved.text
    evidence=saved.json()
    assert evidence["reply"]==life and evidence["qualified"] is False and evidence["live"] is False
    assert client.post(publish,json=lifecycle_body).json()==evidence
    idx=client.get(base+"/opportunities",params={"account_id":"a"}).json()
    assert idx["qualified_count"]==0 and idx["connected_strategies"]==["Intraday","Scalp","BTST","Expiry","Dual"]
    assert len(idx["rows"])==1 and idx["rows"][0]["id"]==evidence["id"]
    assert idx["rows"][0]["instrument_class"]=="unknown"
    assert "decision" not in idx["rows"][0]["result"]
    assert client.get(base+"/opportunities/"+evidence["id"],params={"account_id":"a"}).json()==evidence
    assert client.get(base+"/opportunities",params={"account_id":"b"}).status_code==403
    assert client.post(publish,json={**lifecycle_body,"result":life["result"]}).status_code==422
    from app.services import pcr_opportunity_ledger as ledger
    assert ledger.index("other","a")["rows"]==[]
    with pytest.raises(store.ResearchError):
        ledger.get("other","a",evidence["id"])
    monkeypatch.setattr(ledger,"MAX_ROWS",1)
    assert client.post(publish,json={**lifecycle_body,"max_hold_ms":9000}).status_code==422
    assert ledger.get("owner","a",evidence["id"])==evidence
    assert client.post(lifecycle_url,json={**lifecycle_body,"account_id":"b"}).status_code==403
    assert client.post(lifecycle_url,json={**lifecycle_body,"end_ms":NOW+86400000}).status_code==422
    assert client.post(lifecycle_url,json={**lifecycle_body,"later_snapshot_ids":[later_ids[-1]]}).status_code==422
    assert client.post(url,json={**body,"curve_id":foreign}).status_code==422
    assert client.post(url,json={**body,"prior_chain_ids":ids[:2][::-1]}).status_code==422
    assert client.post(url,json={**body,"mode":"call"}).status_code==422
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.get(base+"/comparison-index",params=scope).status_code==403


def frozen_study_body():
    return {"account_id":"a","underlying":"NIFTY","exchange":"NFO",
            "train_from":"2026-11-17","train_to":"2026-11-17",
            "validation_from":"2026-11-19","validation_to":"2026-11-19",
            "test_from":"2026-11-23","test_to":"2026-11-23","embargo_days":1,
            "expiry":"2026-11-26","window_size":5,"min_spot_bps":10.0,
            "min_imbalance":.2,"lots":1,"cost_rupees":10.0,
            "target_rupees":50.0,"stop_rupees":50.0,"max_gap_ms":60000,
            "min_delay_ms":1000,"max_entry_delay_ms":30000}


def test_frozen_study_register_run_and_immutable_result(api_client,monkeypatch):
    from app.services import pcr_frozen_study as studies
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromtimestamp(NOW/1000+7*86400,tz)
    monkeypatch.setattr(studies,"datetime",FixedDateTime)
    client,user=api_client
    base="/api/v1/kite/research-workspace/pcr/studies"
    body=frozen_study_body()
    r=client.post(base,json=body)
    assert r.status_code==200,r.text
    registered=r.json()
    identity=registered["id"]
    assert registered["state"]=="registered" and registered["result"] is None
    assert registered["manifest"]["plan"]["cost_rupees"]==10
    assert client.post(base,json=body).json()==registered
    ids=[]
    for offset in (0,1,2,6):
        ids.append(store.archive("owner","a",snapshot(NOW+offset*86400000))["id"])
    store.archive("other","a",snapshot(NOW+1000))
    out=client.post(base+"/run",json={"account_id":"a","study_id":identity})
    assert out.status_code==200,out.text
    completed=out.json()
    assert completed["state"]=="completed" and not completed["qualified"]
    result=completed["result"]
    assert result["capture_count"]==4
    assert result["embargo_snapshot_ids"]==[ids[1]]
    assert result["folds"]["train"]["snapshot_ids"]==[ids[0]]
    assert result["folds"]["validation"]["snapshot_ids"]==[ids[2]]
    assert result["folds"]["test"]["snapshot_ids"]==[ids[3]]
    assert result["folds"]["train"]["result"]["unused_tail_captures"]==1
    assert result["folds"]["test"]["result"]["baseline"]["observed_net_pnl"] is None
    assert all(x["receipt"] is None for x in result["observations"])
    assert not result["unseen_test_verified"] and not result["walk_forward_verified"]
    store.archive("owner","a",snapshot(NOW+2000))
    assert client.post(base+"/run",json={"account_id":"a","study_id":identity}).json()==completed
    assert client.get(base+"/"+identity,params={"account_id":"a"}).json()==completed
    assert client.get(base+"/"+identity,params={"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.get(base+"/"+identity,params={"account_id":"a"}).status_code==403


@pytest.mark.parametrize("changes",[
    {"validation_from":"2026-11-18"},{"embargo_days":2},
    {"test_to":"2026-11-27"},{"min_delay_ms":60001},
    {"snapshot_ids":[]},{"cost_rupees":-1},
])
def test_frozen_study_refuses_invalid_plans(api_client,changes):
    client,_=api_client
    assert client.post("/api/v1/kite/research-workspace/pcr/studies",
                       json={**frozen_study_body(),**changes}).status_code==422


def test_frozen_study_rejects_changed_implementation_and_foreign_owner(isolated,monkeypatch):
    from app.services import pcr_frozen_study as studies
    plan=frozen_study_body()
    plan.pop("account_id")
    registered=studies.register("owner","a",plan)
    identity=registered["id"]
    with pytest.raises(store.ResearchError,match="unavailable"):
        studies.run("other","a",identity)
    monkeypatch.setattr(studies,"implementation",lambda:{"version":"different"})
    with pytest.raises(store.ResearchError,match="implementation changed"):
        studies.run("owner","a",identity)
    assert studies.get("owner","a",identity)["state"]=="registered"


def test_frozen_study_quota_and_integrity(isolated,monkeypatch):
    from app.services import pcr_frozen_study as studies
    plan=frozen_study_body()
    plan.pop("account_id")
    registered=studies.register("owner","a",plan)
    monkeypatch.setattr(studies,"MAX_STUDIES",1)
    with pytest.raises(store.ResearchError,match="quota"):
        studies.register("owner","a",{**plan,"cost_rupees":11})
    assert studies.get("owner","a",registered["id"])==registered
    with store.connection() as conn:
        conn.execute("UPDATE pcr_frozen_studies SET manifest='{}' WHERE id=?",(registered["id"],))
    with pytest.raises(store.ResearchError,match="integrity"):
        studies.get("owner","a",registered["id"])


def test_frozen_study_cannot_run_before_test_range_ends(isolated,monkeypatch):
    from app.services import pcr_frozen_study as studies
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromtimestamp(NOW/1000+6*86400,tz)
    monkeypatch.setattr(studies,"datetime",FixedDateTime)
    plan=frozen_study_body()
    plan.pop("account_id")
    registered=studies.register("owner","a",plan)
    with pytest.raises(store.ResearchError,match="elapsed"):
        studies.run("owner","a",registered["id"])
    assert studies.get("owner","a",registered["id"])==registered


def test_frozen_study_dataset_bound_refuses_truncation(isolated):
    from app.services import pcr_frozen_study as studies
    plan=frozen_study_body()
    plan.pop("account_id")
    for i in range(121):
        store.archive("owner","a",snapshot(NOW+i*1000))
    with pytest.raises(store.ResearchError,match="120 saved captures"):
        studies._dataset("owner","a",plan,studies.ranges(plan))


@pytest.mark.parametrize("dual,track,btst_mode",[(False,False,False),(True,False,False),(False,True,False),(False,False,True)])
def test_foreground_monitor_collects_current_candidates_without_quote_archive(api_client,monkeypatch,dual,track,btst_mode):
    from app.services import pcr_foreground_monitor as monitor
    from app.services.kite_engine import market_hours
    from app.engines.pcr.recorder import Receipt
    client,user=api_client
    def stamp(x):
        return int(datetime.fromisoformat(x+"+05:30").timestamp()*1000)
    clock=[stamp("2026-11-17T15:20:00") if btst_mode else NOW]
    calls=[]
    reads=[]
    monkeypatch.setattr(monitor,"_sessions",{})
    monkeypatch.setattr(monitor.time,"monotonic_ns",lambda:clock[0]*1000000)
    monkeypatch.setattr(endpoint.time,"time",lambda:clock[0]/1000)
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    monkeypatch.setattr(endpoint.accounts,"get_active",lambda owner:SimpleNamespace(id="a",connected=True,is_paper=False))
    async def read(body,user):
        assert body.account_id=="a" and body.underlying in ("NIFTY","AXISBANK")
        t=clock[0]-100
        calls.append(body.kind)
        reads.append((body.underlying,body.kind))
        if body.kind=="curve":
            return {"kind":"curve","source":"authenticated_broker_master_and_quotes","underlying":body.underlying,
                    "exchange":"NFO","asof_ms":t,"spot":{"price":102,"asof_ms":t},
                    "contracts":[{"contract":"FUT","expiry":"2026-11-26","price":100,"asof_ms":t}]},None
        i=reads.count((body.underlying,"chain"))-1
        frame={"kind":"chain","provider":"kite","quote_evidence_version":1,"underlying":body.underlying,"exchange":"NFO",
               "asof_ms":t,"spot":98+i*2,"spot_asof_ms":t,"expiries":[{"expiry":"2026-11-26","rows":[{"strike":100}]}]}
        if btst_mode:frame["spot_ohlc"]={"open":97,"high":103,"low":95,"close":98}
        row=frame["expiries"][0]["rows"][0]
        for j,side in enumerate(("call","put")):
            bid=10.0 if track and i>=4 and side=="call" else 8.0
            ask=round(bid+.2,2)
            row.update({side+"_symbol":side.upper(),side+"_token":j+1,side+"_units":50,
                        side+"_asof_ms":t,side+"_price":8+i if side=="call" else 8-i,
                        side+"_oi":100-i*10 if side=="call" else 100+i*10,
                        side+"_bid":bid,side+"_ask":ask,side+"_tick_size":.05,
                        side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                       "sell":[{"price":ask,"quantity":50,"orders":1}]}})
        return frame,Receipt(clock[0]-200,clock[0]-100,clock[0])
    monkeypatch.setattr(endpoint,"_read_capture",read)
    base="/api/v1/kite/research-workspace/pcr"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","expiry":"2026-11-26","lots":1,
          "cost_rupees":10.0,"target_rupees":50.0,"loss_budget":2000.0,"max_spread_points":2.0,
          "annual_rate":0.0,"expiry_ms":int(datetime.fromisoformat("2026-11-26T15:30:00+05:30").timestamp()*1000),
          "scenario_seconds":60,"max_skew_ms":2000,"up_bps":4000.0,"down_bps":-4000.0,"iv_shift_pp":0.0,
          "min_spot_bps":10.0,"min_imbalance":.1}
    if btst_mode:
        import json
        from app.services import pcr_foreground_btst as btst
        plan={"entry_start_ms":stamp("2026-11-17T15:10:00"),"entry_cutoff_ms":stamp("2026-11-17T15:25:00"),
              "exit_start_ms":stamp("2026-11-18T09:15:00"),"exit_cutoff_ms":stamp("2026-11-18T09:20:00"),
              "min_close_location":.8,"min_breadth":.6,"max_calendar_nights":1,"allow_nonconsecutive_dates":False}
        g={"owner":"owner","account":"a","underlying":"NIFTY","exchange":"NFO","extended_allowed":True,
           "transient_allowed":True,"reviewed_ms":clock[0]-1000,"valid_until_ms":clock[0]+300000,
           "event_status":"clear","event_coverage_through_ms":plan["exit_cutoff_ms"],
           "event_evidence_id":"review-fixture","membership_evidence_id":"basket-fixture",
           "market_members":{"NSE:A":11,"NSE:B":12},"sector_members":["NSE:A","NSE:B"]}
        monkeypatch.setenv(btst.ENV,json.dumps([g]))
        monkeypatch.setattr(btst,"next_session",lambda d,e:"2026-11-18")
        async def acquire(client,underlying,exchange,p,grant):
            assert grant==g and underlying=="NIFTY" and exchange=="NFO"
            return {"asof_ms":clock[0]-100,"oldest_ms":clock[0]-100,"available_ms":clock[0],
                    "future":"NFO:FUT","future_price":104,"vwap":103,"market_breadth":.75,"sector_breadth":.7,
                    "market_count":2,"sector_count":2,"event_status":"clear",
                    "event_coverage_through_ms":p.exit_cutoff_ms,"event_evidence_id":"review-fixture",
                    "membership_evidence_id":"basket-fixture","source_id":"a"*64}
        async def run(user,fn,*,expected_account_id):
            assert expected_account_id=="a"
            return await fn(None)
        monkeypatch.setattr(btst,"acquire",acquire)
        monkeypatch.setattr(kite,"_run",run)
        body.update(mode="btst",btst=plan)
        del body["scenario_seconds"]
    if track:
        body["lifecycle"]={"min_entry_delay_ms":1000,"max_entry_delay_ms":50000,"max_gap_ms":90000,
                           "max_hold_ms":120000,"stop_rupees":100.0,"trail_activation_rupees":100.0,
                           "trail_distance_rupees":50.0,"exit_mode":"target","structure_exit":True}
    if dual:
        body["secondary"]={"underlying":"AXISBANK","exchange":"NFO","expiry":body["expiry"],"expiry_ms":body["expiry_ms"]}
        duplicate={**body,"secondary":{**body["secondary"],"underlying":"NIFTY"}}
        assert client.post(base+"/foreground-scan",json=duplicate).status_code==422
    first=client.post(base+"/foreground-scan",json=body)
    assert first.status_code==200,first.text
    first=first.json()
    assert first["observations"]==1 and first["result"]["status"]=="wait"
    identity=first["monitor_id"]
    req={**body,"monitor_id":identity}
    assert client.post(base+"/foreground-scan",json=req).status_code==422
    assert calls==["chain"]
    count=2 if dual else 1
    for i in range(1,3*count):
        clock[0]+=35000
        if i==1:
            assert client.post(base+"/foreground-scan",json={**req,"loss_budget":1000.0}).status_code==422
        response=client.post(base+"/foreground-scan",json=req)
        assert response.status_code==200,response.text
        x=response.json()
        expected="AXISBANK" if dual and i%2 else "NIFTY"
        assert x["underlying"]==expected
        assert x["observations"]==i//count+1
        assert x["enrolled_scopes"]==count and x["cycle"]==i+1
        if x["observations"]<3:
            assert x["result"]["status"]=="wait"
        else:
            assert x["result"]["status"]=="candidate",x
            assert x["result"]["card"]["strike"]==100 and x["result"]["card"]["side"]=="call"
            assert x["result"]["card"]["max_entry"]>=8.2
            assert x["qualified"] is False and x["live_entry_authorized"] is False
            assert x["retention"]=="transient_memory_only"
            if btst_mode:
                assert x["remaining"]==0 and x["lifecycle"] is None
                assert x["result"]["card"]["btst_evidence"]["next_session"]=="2026-11-18"
                assert x["result"]["card"]["btst_evidence"]["overnight_outcome"] is None
    if track:
        assert x["lifecycle"]["state"]=="watching" and x["lifecycle"]["entry_ms"] is None
        clock[0]+=35000
        holding=client.post(base+"/foreground-scan",json=req)
        assert holding.status_code==200,holding.text
        h=holding.json()
        assert h["result"]["card"] is None and h["lifecycle"]["state"]=="sampled_holding"
        assert h["lifecycle"]["entry_debit"]==410 and h["lifecycle"]["sampled_net_pnl"] is None
        clock[0]+=35000
        closed=client.post(base+"/foreground-scan",json=req)
        assert closed.status_code==200,closed.text
        z=closed.json()
        assert z["remaining"]==0 and z["lifecycle"]["state"]=="sampled_closed"
        assert z["lifecycle"]["sampled_net_pnl"]==80 and z["lifecycle"]["actual_net_pnl"] is None
        assert not z["live_entry_authorized"] and not z["lifecycle"]["atomic_fill_verified"]
        assert calls==["chain","chain","chain","curve","chain","chain"]
    else:
        assert calls==(["chain"]*5+["curve","chain","curve"] if dual else ["chain","chain","chain","curve"])
    assert store.read("owner","a","NIFTY")["snapshot_count"]==0
    assert store.read("owner","a","AXISBANK")["snapshot_count"]==0
    assert not store.recording_status("owner","a")["active"]
    assert client.post(base+"/foreground-stop",json={"account_id":"a","monitor_id":identity}).status_code==200
    clock[0]+=35000
    assert client.post(base+"/foreground-scan",json=req).status_code==422
    user.view="simulation"
    assert client.post(base+"/foreground-scan",json=body).status_code==403


def test_operational_readiness_reports_only_matching_local_stream(api_client,monkeypatch):
    from app.services.exchanges.kite import ticker_manager
    client,user=api_client
    monkeypatch.setattr(endpoint.time,"time",lambda:NOW/1000)
    monkeypatch.setattr(endpoint.accounts,"get_active",lambda owner:SimpleNamespace(id="a",connected=True,is_paper=False))
    status={"account_id":"a","active":True,"connected":True,"subscribed":[1,2,2],"last_tick_ms":NOW-500}
    monkeypatch.setattr(ticker_manager,"status",lambda owner:dict(status))
    url="/api/v1/kite/research-workspace/pcr/operational-readiness"
    response=client.get(url,params={"account_id":"a"})
    assert response.status_code==200,response.text
    x=response.json()
    assert x["connected_real_account"] and x["shared_ticker_connected"]
    assert x["shared_subscribed_tokens"]==2 and x["last_tick_age_ms"]==500
    assert not any(x[k] for k in ("provider_entitlement_verified","provider_capacity_verified","retention_authorized","automatic_recording","qualified","live_entry_authorized"))
    status["account_id"]="foreign"
    x=client.get(url,params={"account_id":"a"}).json()
    assert not x["shared_ticker_connected"] and x["shared_subscribed_tokens"] is None and x["last_tick_age_ms"] is None
    assert client.get(url,params={"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.get(url,params={"account_id":"a"}).status_code==403


def test_foreground_context_and_expiry_admission_fail_closed_before_broker_read(api_client,monkeypatch):
    from app.services import pcr_foreground_monitor as monitor
    from app.services.kite_engine import market_hours
    client,_=api_client
    monkeypatch.setattr(monitor,"_sessions",{})
    monkeypatch.setattr(endpoint.time,"time",lambda:NOW/1000)
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    async def unexpected(*a,**k):
        raise AssertionError("Invalid settings must never read the broker")
    monkeypatch.setattr(endpoint,"_read_capture",unexpected)
    url="/api/v1/kite/research-workspace/pcr/foreground-scan"
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","expiry":"2026-11-26","lots":1,
          "cost_rupees":10.0,"target_rupees":50.0,"loss_budget":2000.0,"max_spread_points":2.0,
          "annual_rate":0.0,"expiry_ms":int(datetime.fromisoformat("2026-11-26T15:30:00+05:30").timestamp()*1000),
          "scenario_seconds":60,"max_skew_ms":2000,"up_bps":4000.0,"down_bps":-4000.0,"iv_shift_pp":0.0,
          "min_spot_bps":10.0,"min_imbalance":.1}
    for mode in ("context_continuation","breakout","reversal","directional","dual","hero_zero"):
        r=client.post(url,json={**body,"mode":mode})
        assert r.status_code==422,r.text
    assert monitor._sessions=={}
    assert client.post(url,json={**body,"mode":"breakout","exchange":"BFO",
        "context_min_relative_volume":1.5,"context_min_directional_breadth":.6,
        "context_min_wall_reduction":.1,"context_breakout_buffer_bps":0.0}).status_code==422
    assert monitor._sessions=={}


def test_transient_scalp_requires_server_grant_and_owned_active_account(api_client,monkeypatch):
    from app.services import pcr_transient_scalp as scalp
    from app.services.kite_engine import market_hours
    client,user=api_client
    monkeypatch.setattr(scalp,"now_ms",lambda:NOW)
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    monkeypatch.setattr(endpoint.accounts,"get_active",lambda owner:SimpleNamespace(id="a",connected=True,is_paper=False))
    monkeypatch.delenv(scalp.GRANT_ENV,raising=False)
    async def unexpected(*a,**k):
        raise AssertionError("Unapproved request must not read broker metadata or start stream")
    monkeypatch.setattr(kite,"_run",unexpected)
    url="/api/v1/kite/research-workspace/pcr/transient-scalp"
    body={"account_id":"a","underlying":"AXISBANK","exchange":"NFO","expiry":"2026-11-26",
          "symbol":"TESTCE","duration_ms":5000,"lots":1,"round_trip_cost":120.0,
          "target_points":1.0,"loss_budget":20000.0,"scenario_exit_price":13.5,"max_spread_points":.5,
          "max_source_lag_ms":1000,"max_gap_ms":3000,"min_entry_delay_ms":1000,"max_entry_delay_ms":2000,
          "min_bid_velocity":.4,"min_bid_acceleration":.1,"stop_points":1.0,"max_hold_ms":3000,
          "exit_mode":"fixed_target","trail_activation_points":1.0,"trail_distance_points":1.0,"structure_exit":True}
    response=client.post(url,json=body)
    assert response.status_code==422 and "grant" in response.text,response.text
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    assert client.post(url,json={**body,"grant":{"extended_allowed":True}}).status_code==422
    assert client.post(url,json={**body,"exchange":"BFO"}).status_code==422
    user.view="simulation"
    assert client.post(url,json=body).status_code==403


def test_btst_foreground_rejects_unreviewed_events_before_broker_acquisition(api_client,monkeypatch):
    from app.services import pcr_foreground_btst as btst
    from app.services.kite_engine import market_hours
    client,user=api_client
    def stamp(x):
        return int(datetime.fromisoformat(x+"+05:30").timestamp()*1000)
    now=stamp("2026-11-17T15:20:00")
    monkeypatch.setattr(endpoint.time,"time",lambda:now/1000)
    monkeypatch.setattr(endpoint.accounts,"get_active",lambda owner:SimpleNamespace(id="a",connected=True,is_paper=False))
    monkeypatch.setattr(market_hours,"is_market_open",lambda *a,**k:True)
    monkeypatch.setattr(btst,"next_session",lambda d,e:"2026-11-18")
    monkeypatch.delenv(btst.ENV,raising=False)
    async def unexpected(*a,**k):
        raise AssertionError("Missing reviewed BTST evidence must prevent broker acquisition")
    monkeypatch.setattr(endpoint,"_read_capture",unexpected)
    body={"account_id":"a","underlying":"NIFTY","exchange":"NFO","expiry":"2026-11-26","mode":"btst","lots":1,
          "cost_rupees":10.0,"target_rupees":50.0,"loss_budget":2000.0,"max_spread_points":2.0,
          "annual_rate":0.0,"expiry_ms":stamp("2026-11-26T15:30:00"),
          "max_skew_ms":2000,"up_bps":1000.0,"down_bps":-1000.0,"iv_shift_pp":0.0,"min_spot_bps":10.0,"min_imbalance":.1,
          "btst":{"entry_start_ms":stamp("2026-11-17T15:10:00"),"entry_cutoff_ms":stamp("2026-11-17T15:25:00"),
                  "exit_start_ms":stamp("2026-11-18T09:15:00"),"exit_cutoff_ms":stamp("2026-11-18T09:20:00"),
                  "min_close_location":.8,"min_breadth":.6,"max_calendar_nights":1,"allow_nonconsecutive_dates":False}}
    url="/api/v1/kite/research-workspace/pcr/foreground-scan"
    response=client.post(url,json=body)
    assert response.status_code==422 and "reviewed btst" in response.text.lower(),response.text
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    assert client.post(url,json={**body,"btst":{**body["btst"],"event_status":"clear"}}).status_code==422
    assert client.post(url,json={**body,"underlying":"AXISBANK"}).status_code==422
    assert client.post(url,json={**body,"btst":None}).status_code==422
    user.view="simulation"
    assert client.post(url,json=body).status_code==403


def test_automatic_scan_requires_operator_plan_and_real_owned_account(api_client,monkeypatch):
    from app.services import pcr_automatic_scan as scan
    client,user=api_client
    monkeypatch.setattr(scan,"_jobs",{})
    monkeypatch.delenv(scan.ENV,raising=False)
    monkeypatch.setattr(endpoint.accounts,"get_active",lambda owner:SimpleNamespace(id="a",connected=True,is_paper=False))
    base="/api/v1/kite/research-workspace/pcr"
    response=client.post(base+"/automatic-scan",json={"account_id":"a"})
    assert response.status_code==422 and "authorized" in response.text,response.text
    assert client.post(base+"/automatic-scan",json={"account_id":"b"}).status_code==403
    assert client.post(base+"/automatic-scan",json={"account_id":"a","plans":[]}).status_code==422
    assert client.get(base+"/automatic-scan",params={"account_id":"a"}).json()=={"account_id":"a","job":None}
    assert client.post(base+"/automatic-stop",json={"account_id":"a","job_id":"a"*32}).status_code==422
    assert not scan._jobs
    user.view="simulation"
    assert client.post(base+"/automatic-scan",json={"account_id":"a"}).status_code==403


def test_durable_stream_cycle_rejects_browser_grant_and_unowned_account(api_client,monkeypatch):
    from app.services import pcr_stream_pipeline as pipeline
    client,user=api_client
    monkeypatch.delenv(pipeline.ENV,raising=False)
    async def unexpected(*a,**k):
        raise AssertionError("Unapproved durable stream must not contact broker")
    monkeypatch.setattr(kite,"_run",unexpected)
    url="/api/v1/kite/research-workspace/pcr/durable-stream-cycle"
    r=client.post(url,json={"account_id":"a"})
    assert r.status_code==422 and "retention" in r.text,r.text
    assert client.post(url,json={"account_id":"b"}).status_code==403
    assert client.post(url,json={"account_id":"a","publish_allowed":True}).status_code==422


def test_universe_scan_rejects_unreviewed_grant_before_broker_acquisition(api_client,monkeypatch):
    from app.services import pcr_universe_scan as universe
    client,user=api_client
    monkeypatch.delenv(universe.ENV,raising=False)
    async def unexpected(*a,**k):
        raise AssertionError("Unapproved discovery must not contact broker")
    monkeypatch.setattr(kite,"_run",unexpected)
    url="/api/v1/kite/research-workspace/pcr/universe-scan"
    r=client.post(url,json={"account_id":"a","page_index":0})
    assert r.status_code==422 and "grant" in r.text,r.text
    assert client.post(url,json={"account_id":"b"}).status_code==403
    assert client.post(url,json={"account_id":"a","classes":["stock"]}).status_code==422


def test_b0_study_policy_is_frozen_and_rejects_missing_definitions(api_client,monkeypatch):
    from app.services import pcr_frozen_study as studies
    from tests.unit.test_pcr_b0_experiment import policy
    client,user=api_client
    base='/api/v1/kite/research-workspace/pcr/studies'
    body={**frozen_study_body(),'cost_low_rupees':5.0,'cost_high_rupees':20.0,'b0_policy':policy()}
    registered=client.post(base,json=body)
    assert registered.status_code==200,registered.text
    record=registered.json()
    assert record['manifest']['plan']['b0_policy']==body['b0_policy']
    assert any(k.endswith('b0_experiment') for k in record['manifest']['implementation']['module_sha256'])
    assert client.post(base,json=body).json()['id']==record['id']
    body['b0_policy']['call']['price_oi'][0]['value']=2.0
    assert client.post(base,json=body).json()['id']!=record['id']
    del body['b0_policy']['put']
    assert client.post(base,json=body).status_code==422
    body['b0_policy']=policy();body.pop('cost_low_rupees')
    assert client.post(base,json=body).status_code==422


def test_seven_day_signal_history_pages_boundaries_scope_and_timestamps(api_client,monkeypatch):
    from app.services import pcr_opportunity_ledger as ledger
    client,user=api_client
    end=NOW+10*86400000;monkeypatch.setattr(ledger.time,'time_ns',lambda:end*1000000)
    def save(owner,account,signal,created,number):
        payload={'strategy':'Intraday','subtype':'continuation','instrument_class':'unknown',
            'underlying':'NIFTY','exchange':'NFO','expiry':'2026-11-26','status':'candidate','qualified':False,'live':False,
            'reply':{'result':{'card':{'signal_ms':signal,'number':number}},'request':{'account_id':account},'later_snapshot_ids':[]}}
        with store.connection() as c:
            ledger._schema(c);out=ledger._persist(c,owner,account,payload)
            c.execute('UPDATE pcr_opportunity_results SET created_ms=? WHERE owner=? AND account=? AND id=?',(created,owner,account,out['id']))
        return out['id']
    expected=[]
    # The end is exclusive, including at an explicitly requested midnight.
    for i in range(55):expected.append(save('owner','a',end-1-i*1000,end,i))
    save('owner','a',end,end,98)
    boundary=save('owner','a',end-7*86400000,end,99)
    save('owner','a',end-7*86400000-1,end,100)
    save('other','a',end,end,101);save('owner','b',end,end,102)
    base='/api/v1/kite/research-workspace/pcr/opportunities/history'
    first=client.get(base,params={'account_id':'a','until_ms':end}).json()
    assert first['matching_count']==56 and len(first['rows'])==50 and first['truncated']
    assert [r['id'] for r in first['rows']]==expected[:50]
    second=client.get(base,params={'account_id':'a','until_ms':end,'as_of_ms':first['as_of_ms'],'cursor':first['next_cursor']}).json()
    assert [r['id'] for r in second['rows']]==expected[50:]+[boundary]
    assert second['next_cursor'] is None and not second['truncated']
    assert all(r['history_time_basis']=='signal_observation' for r in second['rows'])
    # Adjacent periods must not repeat the included lower-bound record.
    earlier=client.get(base,params={'account_id':'a','days':7,'until_ms':first['from_ms'],'as_of_ms':first['as_of_ms']}).json()
    assert earlier['matching_count']==1 and boundary not in [r['id'] for r in earlier['rows']]
    latest=client.get(base,params={'account_id':'a','days':15}).json()
    assert latest['history_days']==15 and latest['until_ms']-latest['from_ms']==15*86400000
    assert latest['matching_count']==58 and latest['as_of_ms']==end
    assert latest['archive_count']==58 and latest['candidate_count']==58 and latest['wait_count']==0
    latest_next=client.get(base,params={'account_id':'a','days':15,'until_ms':latest['until_ms'],'as_of_ms':latest['as_of_ms'],'cursor':latest['next_cursor']})
    assert latest_next.status_code==200 and len(latest_next.json()['rows'])==8
    assert client.get(base,params={'account_id':'b'}).status_code==403
    assert client.get(base,params={'account_id':'a','cursor':'bad'}).status_code==422
    assert client.get(base,params={'account_id':'a','until_ms':end+60000}).status_code==422
    assert client.get(base,params={'account_id':'a','until_ms':end,'strategy':'Scalp'}).json()['rows']==[]
    user.view='simulation';assert client.get(base,params={'account_id':'a'}).status_code==403


def test_archive_export_is_readonly_scoped_paginated_and_integrity_checked(api_client):
    from app.services import pcr_archive_export as export
    client,_=api_client
    ids=[store.archive('owner','a',snapshot(NOW+i*1000))['id'] for i in range(3)]
    store.archive('other','a',snapshot(NOW+9999));store.archive('owner','b',snapshot(NOW+8888))
    base='/api/v1/kite/research-workspace/pcr/'
    inventory=client.get(base+'archive-inventory',params={'account_id':'a'}).json()
    assert inventory['counts']['snapshots']==3 and not inventory['deletion_supported']
    r=client.get(base+'archive-export',params={'account_id':'a','kind':'snapshots','limit':2})
    assert r.status_code==200 and r.headers['cache-control']=='no-store'
    page=r.json();assert len(page['records'])==2 and page['next_cursor']
    for item in page['records']:assert export.digest(export.canonical(item['record']))==item['sha256']
    assert export.digest(export.canonical({k:v for k,v in page.items() if k!='page_sha256'}))==page['page_sha256']
    nextpage=client.get(base+'archive-export',params={'account_id':'a','kind':'snapshots','limit':2,'cursor':page['next_cursor']}).json()
    assert len(nextpage['records'])==1 and nextpage['next_cursor'] is None
    assert {r['record']['id'] for r in page['records']+nextpage['records']}==set(ids)
    assert client.get(base+'archive-export',params={'account_id':'a','kind':'studies','cursor':page['next_cursor']}).status_code==422
    assert client.get(base+'archive-export',params={'account_id':'b','kind':'snapshots'}).status_code==403
    assert export.inventory('owner','a')['counts']==inventory['counts']
    with store.connection() as c:c.execute('UPDATE research_snapshots SET payload=? WHERE owner=? AND account=? AND id=?',('{}','owner','a',ids[0]))
    assert client.get(base+'archive-export',params={'account_id':'a','kind':'snapshots'}).status_code==422


def test_prospective_study_registration_boundary_and_empty_result(api_client,monkeypatch):
    from app.services import pcr_frozen_study as studies
    from app.engines.pcr import prospective_study
    client,_=api_client
    base='/api/v1/kite/research-workspace/pcr/studies'
    body={**frozen_study_body(),'require_prospective_test':True}
    start=prospective_study.test_start_ms(body,store.IST)
    monkeypatch.setattr(studies,'now_ms',lambda:start)
    assert client.post(base,json=body).status_code==422
    monkeypatch.setattr(studies,'now_ms',lambda:start-1)
    registered=client.post(base,json=body)
    assert registered.status_code==200,registered.text
    saved=registered.json()
    # Repeating registration after the boundary retrieves the original frozen plan.
    monkeypatch.setattr(studies,'now_ms',lambda:NOW+20*86400000)
    assert client.post(base,json=body).json()==saved
    completed=client.post(base+'/run',json={'account_id':'a','study_id':saved['id']})
    assert completed.status_code==200,completed.text
    result=completed.json()['result']
    assert result['prospective_registration']['test_start_ms']==start
    assert result['prospective_registration']['status']=='no_test_observations'
    assert result['performance_verified'] is result['unseen_test_verified'] is False
    assert client.get(base+'/'+saved['id'],params={'account_id':'b'}).status_code==403


def test_prospective_study_rejects_backfilled_archive_without_receipts(api_client,monkeypatch):
    from app.services import pcr_frozen_study as studies
    client,_=api_client
    base='/api/v1/kite/research-workspace/pcr/studies'
    monkeypatch.setattr(studies,'now_ms',lambda:NOW)
    saved=client.post(base,json={**frozen_study_body(),'require_prospective_test':True}).json()
    store.archive('owner','a',snapshot(NOW+6*86400000))
    monkeypatch.setattr(studies,'now_ms',lambda:NOW+20*86400000)
    out=client.post(base+'/run',json={'account_id':'a','study_id':saved['id']})
    assert out.status_code==422 and 'original server acquisition receipts' in out.text
    assert studies.get('owner','a',saved['id'])['state']=='registered'


def test_prospective_study_accepts_original_receipts_and_keeps_outcomes_unknown(api_client,monkeypatch):
    from app.services import pcr_frozen_study as studies
    from app.engines.pcr.recorder import Receipt
    client,_=api_client
    base='/api/v1/kite/research-workspace/pcr/studies'
    monkeypatch.setattr(studies,'now_ms',lambda:NOW)
    saved=client.post(base,json={**frozen_study_body(),'require_prospective_test':True}).json()
    source=NOW+6*86400000
    monkeypatch.setattr(store.time,'time',lambda:(source+30)/1000)
    store.archive('owner','a',snapshot(source),receipt=Receipt(source,source+10,source+20))
    monkeypatch.setattr(studies,'now_ms',lambda:NOW+20*86400000)
    out=client.post(base+'/run',json={'account_id':'a','study_id':saved['id']})
    assert out.status_code==200,out.text
    result=out.json()['result']
    assert result['prospective_registration']['status']=='registration_and_receipts_checked'
    assert result['prospective_registration']['receipt_checked_observations']==1
    assert result['folds']['test']['result']['baseline']['observed_net_pnl'] is None
    assert result['performance_verified'] is result['unseen_test_verified'] is False


def test_expanded_history_preserves_all_pages_and_scopes(api_client,monkeypatch):
    from app.services import pcr_opportunity_ledger as ledger
    client,_=api_client
    now=NOW+86400000
    monkeypatch.setattr(ledger.time,"time_ns",lambda:now*1000000)
    expected=[]
    with store.connection() as conn:
        for n in range(270):
            payload={"strategy":"Intraday","subtype":"continuation","instrument_class":"unknown",
                "underlying":"NIFTY","exchange":"NFO","expiry":"2026-11-26","status":"candidate","qualified":False,"live":False,
                "reply":{"result":{"card":{"signal_ms":now-n-1,"number":n}},"request":{"account_id":"a"},"later_snapshot_ids":[]}}
            expected.append(ledger._persist(conn,"owner","a",payload)["id"])
        ledger._persist(conn,"other","a",payload)
    url="/api/v1/kite/research-workspace/pcr/opportunities/history"
    params={"account_id":"a","days":15}
    actual=[]
    while True:
        response=client.get(url,params=params)
        assert response.status_code==200,response.text
        page=response.json()
        assert page["archive_record_limit"]==4096 and page["archive_count"]==270 and page["matching_count"]==270
        assert len(page["rows"])<=50
        actual.extend(r["id"] for r in page["rows"])
        assert page["stored_chain_receipt_count"]==0 and page["recovery_status"]=="no_chain_or_stream_inputs"
        if page["next_cursor"] is None:break
        params.update(as_of_ms=page["as_of_ms"],until_ms=page["until_ms"],cursor=page["next_cursor"])
        assert len(actual)<270
    assert actual==expected


def test_history_recovery_requires_owned_scope_and_current_explicit_grant(api_client,monkeypatch):
    from app.services import pcr_automatic_scan as scan
    client,user=api_client
    monkeypatch.delenv(scan.ENV,raising=False)
    url="/api/v1/kite/research-workspace/pcr/opportunities/recover"
    body={"account_id":"a","from_ms":NOW-86400000,"until_ms":NOW}
    assert client.post(url,json=body).status_code==422
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    assert client.post(url,json={**body,"candidate":True}).status_code==422
    user.view="simulation"
    assert client.post(url,json=body).status_code==403


def test_scalp_history_recovery_rejects_missing_grant_and_cross_account(api_client,monkeypatch):
    from app.services import pcr_stream_pipeline as pipeline
    client,user=api_client
    monkeypatch.delenv(pipeline.ENV,raising=False)
    url="/api/v1/kite/research-workspace/pcr/opportunities/recover-scalp"
    body={"account_id":"a","from_ms":NOW-86400000,"until_ms":NOW}
    assert client.post(url,json=body).status_code==422
    assert client.post(url,json={**body,"account_id":"b"}).status_code==403
    user.view="simulation"
    assert client.post(url,json=body).status_code==403
