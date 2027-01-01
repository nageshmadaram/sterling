from datetime import date,datetime
from types import SimpleNamespace
import pytest
from app.services import pcr_market_board as board
from app.engines.pcr.sampled_replay import ReplayError

T=int(datetime.fromisoformat('2026-11-17T10:00:00+05:30').timestamp()*1000)
EXP='2026-11-26'


def family(side):
    pairs=[(k,[(kind,f'X{k}{kind}',2*i+j+1,50,.05) for j,kind in enumerate(('CE','PE'))])
           for i,k in enumerate((95,100,105))]
    item={'spot':'NSE:X','token':42,'row':dict(exchange='NFO',underlying='X',expiry=EXP,
        instrument_class='stock' if side=='call' else 'index'),'selected':pairs,'frames':[]}
    for i in range(3):
        t=T-35000*(2-i)
        stamp=datetime.fromtimestamp(t/1000,board.store.IST).isoformat()
        data={'NSE:X':dict(timestamp=stamp,instrument_token=42,last_price=97+i if side=='call' else 103-i)}
        for k,legs in pairs:
            for kind,name,token,_,_ in legs:
                up=(kind=='CE')==(side=='call')
                bid=8+max(0,100-k if kind=='CE' else k-100)
                data['NFO:'+name]=dict(timestamp=stamp,instrument_token=token,
                    last_price=8+i if up else 8-i,oi=100-i*10 if up else 100+i*10,
                    depth={'buy':[dict(price=bid,quantity=50,orders=1)],
                           'sell':[dict(price=bid+.2,quantity=50,orders=1)]})
        item['frames'].append(board.frame(item,data,t))
    return item


@pytest.mark.parametrize('side',['call','put'])
def test_decision_and_missing_family(side):
    p=SimpleNamespace(expiry=EXP,expiry_ms=T+9*86400000,scenario_seconds=60,annual_rate=0.,
        lots=1,cost_rupees=10.,target_rupees=50.,loss_budget=2000.,max_spread_points=2.,
        max_skew_ms=2000,up_bps=4000.,down_bps=-4000.,iv_shift_pp=0.,min_spot_bps=10.,
        min_imbalance=.1,planning_stop_rupees=None)
    item=family(side)
    missing=dict(row=dict(item['row'],underlying='Z'),failure='Missing quote')
    data=dict(items=[item,missing])
    plans={('NFO',k):p for k in ('X','Z')}
    assert board.results(data,plans,2,T)[0]['card'] is None
    row,other=board.results(data,plans,3,T)
    assert row['state']=='candidate',row
    assert row['card']['side']==side
    assert other['state']=='incomplete' and other['card'] is None
    assert board.results(data,plans,3,T+31000)[0]['state']=='incomplete'


def test_scope_and_calendar(monkeypatch):
    monkeypatch.delenv(board.universe.ENV,raising=False)
    with pytest.raises(board.store.ResearchError):
        board.permission('o','a')
    assert board.regular(date(2027,1,5),'NFO')
    assert not board.regular(date(2027,1,26),'NFO')
    assert not board.regular(date(2028,1,4),'BFO')
    with pytest.raises(ReplayError):
        board.quote({'s':{'instrument_token':7,'last_price':20}},'s',6,T)


@pytest.mark.asyncio
async def test_three_account_bound_calls_and_revocation(monkeypatch):
    from app.api.v1.endpoints import research_workspace as api,kite
    from app.services import pcr_foreground_monitor as monitor
    from fastapi import HTTPException
    from unittest.mock import AsyncMock
    import json
    cfg=dict(owner='o',account='a',classes=['index','stock'],include_all_listed_stocks=True,
        extended_allowed=True,transient_allowed=True,allow_full_sweep=True,valid_until_ms=4102444700000,
        evidence_id='fixture',page_size=4,assumptions=dict(lots=1,cost_rupees=10.,target_rupees=50.,
        loss_budget=2000.,max_spread_points=2.,annual_rate=0.,scenario_seconds=60,max_skew_ms=2000,
        up_bps=4000.,down_bps=-4000.,iv_shift_pp=0.,min_spot_bps=10.,min_imbalance=.1,forward_method='parity'))
    user=SimpleNamespace(user_id='o')
    req=SimpleNamespace(is_disconnected=AsyncMock(return_value=False))
    monkeypatch.setattr(api,'owned',lambda *a:None)
    monkeypatch.setattr(api,'_background_research_check',lambda *a:AsyncMock())
    monkeypatch.setattr(monitor,'_sessions',{})
    monkeypatch.setattr(monitor,'MIN_INTERVAL_MS',0)
    monkeypatch.setattr(api.store,'begin_record',lambda *a:'lease')
    monkeypatch.setattr(api.store,'cancel_record',lambda *a:None)
    monkeypatch.setattr(board,'allowed',lambda *a:True)
    monkeypatch.setenv(board.universe.ENV,json.dumps([cfg]))
    async def execute(user,fn,expected_account_id):
        assert expected_account_id=='a'
        return await fn(None)
    monkeypatch.setattr(kite,'_run',execute)
    x=family('call')
    x['row']['expiry_ms']=T+9*86400000
    basket=dict(items=[x],date=api.datetime.now(api.store.IST).date().isoformat(),excluded=[],universe_id='e'*64)
    monkeypatch.setattr(board,'acquire',AsyncMock(return_value=basket))
    monkeypatch.setattr(api,'time',SimpleNamespace(time=lambda:T/1000))
    body=api.PcrBoardRead(account_id='a',exchanges=['NFO'])
    for i in (1,2,3):
        out=await api.pcr_market_board(body,req,user)
        assert out['cycle']==i
        assert out['live_entry_authorized'] is False
        body.monitor_id=out['monitor_id']
    assert out['rows'][0]['state']=='candidate'
    assert not monitor._sessions
    monkeypatch.delenv(board.universe.ENV)
    with pytest.raises(HTTPException):
        await api.pcr_market_board(body,req,user)
    assert board.acquire.await_count==3


@pytest.mark.asyncio
async def test_bulk_quote_batches_keep_each_pair_with_its_spot(monkeypatch):
    from app.services.pcr_provider import Scope,Payload
    from unittest.mock import AsyncMock
    from copy import deepcopy
    calls=[]
    items=[]
    for n in range(220):
        item=deepcopy(family('call'))
        item.update(spot='NSE:X'+str(n),frames=[])
        for _,legs in item['selected']:
            legs[:]=[(kind,str(n)+name,token,lot,tick) for kind,name,token,lot,tick in legs]
        items.append(item)
    class Reader:
        scope=Scope('kite','operator','account')
        async def quote(self,keys):
            assert len(keys)<=250 and len(keys)==len(set(keys))
            calls.append(keys)
            return Payload(self.scope,'quote',dict.fromkeys(keys))
    monkeypatch.setattr(board.asyncio,'sleep',AsyncMock())
    def check(item,quotes,now):
        assert set(board.contracts(item))<=quotes.keys()
        return {}
    monkeypatch.setattr(board,'frame',check)
    await board.acquire(Reader(),['NFO'],dict(items=items))
    assert len(calls)==7
    assert all(len(x['frames'])==1 for x in items)


@pytest.mark.asyncio
async def test_scheduled_board_runs_three_verified_samples_and_publishes_both_classes(monkeypatch,tmp_path):
    import asyncio
    import json
    from unittest.mock import AsyncMock
    from app.api.v1.endpoints import research_workspace as api, kite
    from app.services import pcr_foreground_monitor as monitor, scan_scheduler, pcr_scan_schedule

    cfg=dict(owner='o',account='a',classes=['index','stock'],include_all_listed_stocks=True,
        extended_allowed=True,transient_allowed=True,allow_full_sweep=True,auto_board=True,
        valid_until_ms=4102444700000,evidence_id='fixture',page_size=4,
        assumptions=dict(lots=1,cost_rupees=10.,target_rupees=50.,loss_budget=2000.,
            max_spread_points=2.,annual_rate=0.,scenario_seconds=60,max_skew_ms=2000,
            up_bps=4000.,down_bps=-4000.,iv_shift_pp=0.,min_spot_bps=10.,
            min_imbalance=.1,forward_method='parity'))
    from app.services import db, pcr_board_history
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"history.db"))
    monkeypatch.setattr(db,"_available",True)
    cfg['board_history']=dict(retention_allowed=True,publish_allowed=True,storage_root=str(tmp_path),
                              min_free_bytes=1024**3,max_db_bytes=4*1024**3)
    scheduler=scan_scheduler.ScanScheduler()
    monkeypatch.setattr(scan_scheduler,'scheduler',scheduler)
    monkeypatch.setattr(api,'_board_pauses',{})
    monkeypatch.setattr(api,'time',SimpleNamespace(time=lambda:T/1000,monotonic=api.time.monotonic))
    monkeypatch.setattr(api,'owned',lambda *args:None)
    monkeypatch.setattr(api.accounts,'get_active',lambda owner:SimpleNamespace(id='a'))
    monkeypatch.setattr(api.accounts,'_client_identity',lambda active:'same')
    session=AsyncMock(session_version=1,session_expires_ms=T+300000)
    session.write_guard=lambda conn:None
    monkeypatch.setattr(api,'_background_research_check',lambda *args:session)
    monkeypatch.setattr(monitor,'_sessions',{})
    monkeypatch.setattr(monitor,'MIN_INTERVAL_MS',0)
    monkeypatch.setattr(pcr_scan_schedule,'INTERVAL_SECONDS',.001)
    monkeypatch.setattr(api.store,'begin_record',lambda *args:'lease')
    monkeypatch.setattr(api.store,'cancel_record',lambda *args:None)
    monkeypatch.setattr(board,'allowed',lambda *args:True)
    monkeypatch.setenv(board.universe.ENV,json.dumps([cfg]))
    async def execute(user,fn,expected_account_id):
        assert expected_account_id=='a'
        return await fn(None)
    monkeypatch.setattr(kite,'_run',execute)
    items=[family('call'),family('put')]
    for item in items:
        item['row']['expiry_ms']=T+9*86400000
    items[1]['row']['underlying']='Y'
    for frame in items[1]['frames']:
        frame['underlying']='Y'
    frames=[item.pop('frames') for item in items]
    basket=dict(items=items,date=api.datetime.now(api.store.IST).date().isoformat(),excluded=[],universe_id='e'*64)
    async def acquire(reader,venues,previous):
        assert venues==('BFO','NFO')
        for item,series in zip(items,frames):
            item.setdefault('frames',[]).append(series.pop(0))
        return basket
    monkeypatch.setattr(board,'acquire',acquire)
    user=SimpleNamespace(user_id='o',role='user')
    body=api.BoardSchedule(account_id='a',exchanges=['NFO','BFO'],action='heartbeat')
    initial=await api.pcr_market_schedule(body,None,user)
    assert initial['latest'] is None
    lane=next(iter(scheduler.lanes.values()))
    try:
        async with asyncio.timeout(3):
            while not lane.reason and not lane.completed:
                await asyncio.sleep(.01)
        assert not lane.reason
        body.action='watch'
        result=await api.pcr_market_schedule(body,None,user)
        assert result['progress']==3 and result['completed']==1
        assert result['latest']['history_saved']==2
        saved=pcr_board_history.read('o','a',datetime.fromtimestamp(T/1000,api.store.IST).date())
        assert saved['stock']['total']==saved['index']['total']==1
        assert result['live_entry_authorized'] is False
        assert [(r['instrument_class'],r['state']) for r in result['latest']['rows']]==[
            ('stock','candidate'),('index','candidate')]
        assert not monitor._sessions
    finally:
        lane.stop()
        await lane.task


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["recover", "stale", "identity", "failed"])
async def test_retry_never_splices_or_reuses_a_failed_frame(monkeypatch, mode):
    from app.services.pcr_provider import Scope, Payload
    from unittest.mock import AsyncMock
    item = family("call")
    item["frames"] = item["frames"][:2]
    if mode == "failed":
        item["failure"] = "previous round"
    calls = []
    class Reader:
        scope = Scope("kite", "operator", "account")
        async def quote(self, keys):
            calls.append(keys)
            assert keys == tuple(board.contracts(item))
            stamp = datetime.fromtimestamp(T/1000, board.store.IST).isoformat()
            data = {item["spot"]: dict(timestamp=stamp, instrument_token=42, last_price=100)}
            for _, legs in item["selected"]:
                for _, name, token, _, _ in legs:
                    data["NFO:"+name] = dict(timestamp=stamp, instrument_token=token,
                                             last_price=10+len(calls), oi=100)
            if mode == "identity":
                data[keys[-1]]["instrument_token"] = 999
            elif mode == "stale" or len(calls) == 1:
                data[keys[-1]]["timestamp"] = None
            return Payload(self.scope, "quote", data)
    monkeypatch.setattr(board.universe, "now_ms", lambda:T)
    monkeypatch.setattr(board.asyncio, "sleep", AsyncMock())
    await board.acquire(Reader(), ["NFO"], dict(items=[item]))
    assert len(calls) == {"recover":2, "stale":2, "identity":1, "failed":0}[mode]
    if mode == "recover":
        assert "failure" not in item and len(item["frames"]) == 3
        rows = item["frames"][-1]["expiries"][0]["rows"]
        assert all(r["call_price"] == r["put_price"] == 12 for r in rows)
    else:
        assert item["failure"] and len(item["frames"]) == 2


def test_234_families_fit_in_eleven_paced_reads_without_splitting():
    from urllib.parse import urlencode
    items = []
    for i in range(234):
        symbol = f"STOCK{i}"
        legs = [(k, [(side, f"{symbol}27JAN{k}{side}", 1, 1, .05)
                     for side in ("CE", "PE")]) for k in range(1000, 1005)]
        items.append(dict(spot="NSE:"+symbol, selected=legs, row=dict(exchange="NFO")))
    groups = list(board._groups(items))
    assert len(groups) == 11
    assert [item for _, members in groups for item in members] == items
    for keys, members in groups:
        assert len(keys) <= 250
        assert len(urlencode([("i", k) for k in keys])) <= 7400
        assert keys == [k for member in members for k in board.contracts(member)]


@pytest.mark.asyncio
async def test_expired_early_batch_is_replaced_once_without_inventing_a_fourth_frame(monkeypatch):
    from app.services.pcr_provider import Scope, Payload
    from unittest.mock import AsyncMock
    item = family("call")
    original = item["frames"][:2]
    item["frames"] = original.copy()
    times = iter([T, T+31000, T+32000])
    class Reader:
        scope = Scope("kite", "operator", "account")
        async def quote(self,keys):
            return Payload(self.scope, "quote", {})
    monkeypatch.setattr(board.universe, "now_ms", lambda:next(times))
    monkeypatch.setattr(board.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(board,"frame",lambda item, quotes, now:{"asof_ms":now})
    await board.acquire(Reader(), ["NFO"], dict(items=[item]))
    assert item["frames"] == original + [{"asof_ms":T+32000}]
    assert "failure" not in item


def test_only_initial_outer_gap_may_reduce_complete_paired_basket():
    item=family("call")
    item["frames"]=[]
    item["selected"].append((110,[("CE","X110CE",7,50,.05),("PE","X110PE",8,50,.05)]))
    stamp=datetime.fromtimestamp(T/1000,board.store.IST).isoformat()
    data={item["spot"]:dict(timestamp=stamp,instrument_token=42,last_price=100)}
    for _,legs in item["selected"]:
        for _,name,token,_,_ in legs:
            data["NFO:"+name]=dict(timestamp=stamp,instrument_token=token,last_price=10,oi=100)
    data["NFO:X110PE"]["timestamp"]=None
    from copy import deepcopy
    late=deepcopy(item)
    late["frames"]=[{}]
    with pytest.raises(board.MissingReading):board.initial_frame(late,data,T)
    assert len(late["selected"])==4
    inner=deepcopy(item)
    data["NFO:X100CE"]["timestamp"]=None
    with pytest.raises(board.MissingReading):board.initial_frame(inner,data,T)
    data["NFO:X100CE"]["timestamp"]=stamp
    reading=board.initial_frame(item,data,T)
    assert [r["strike"] for r in reading["expiries"][0]["rows"]]==[95,100,105]
    assert len(item["selected"])==3 and item["reduced"]


@pytest.mark.asyncio
async def test_evaluate_at_batch_receipt_without_redating_decision(monkeypatch):
    from app.services.pcr_provider import Scope,Payload
    item=family("call")
    final=item["frames"].pop()
    p=SimpleNamespace(expiry=EXP,expiry_ms=T+9*86400000,scenario_seconds=60,annual_rate=0.,
        lots=1,cost_rupees=10.,target_rupees=50.,loss_budget=2000.,max_spread_points=2.,
        max_skew_ms=2000,up_bps=4000.,down_bps=-4000.,iv_shift_pp=0.,min_spot_bps=10.,
        min_imbalance=.1,planning_stop_rupees=None)
    basket=dict(items=[item],_plans={("NFO","X"):p})
    class Reader:
        scope=Scope("kite","operator","account")
        async def quote(self,keys):
            return Payload(self.scope,"quote",{})
    monkeypatch.setattr(board.universe,"now_ms",lambda:T)
    monkeypatch.setattr(board,"frame",lambda *args:final)
    await board.acquire(Reader(),["NFO"],basket)
    decision,=board.results(basket,basket["_plans"],3,T+35000)
    assert decision["state"]=="candidate" and decision["evaluated_ms"]==T
    assert decision["card"]["quote_ms"]<=T
