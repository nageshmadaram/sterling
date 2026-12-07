from datetime import date, datetime

import pytest
from decimal import Decimal as D
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

from app.engines.apex.capture import Frame
from app.engines.apex.live_signals import SignalEngine
from app.engines.apex.scanner import Contract, Snapshot
from app.services import apex_signals as scanner


def engine():
    c=Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
               date(2026,12,29),D("100"),D(".05"),1000)
    return SignalEngine(NS(contracts=[c],stock_tokens={"TEST":456}),date(2026,11,30))


def feed(e, epoch=2):
    for i in range(3):
        t=1000000+i*1000
        spot={"instrument_token":456,"mode":"full","tradable":True,
              "exchange_timestamp":t//1000,"last_price":100+i*.05}
        opt={"instrument_token":123,"mode":"full","tradable":True,
             "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
             "depth":{"buy":[{"price":str(D("10")+D(".60")*i),"quantity":1000}],
                      "sell":[{"price":str(D("10.05")+D(".60")*i),"quantity":1000}]}}
        e.consume(Frame(2*i+1,t,Snapshot(spot,t,epoch)),now_ms=t,connected=True,epoch=epoch)
        e.consume(Frame(2*i+2,t+1,Snapshot(opt,t+1,epoch)),now_ms=t+1,connected=True,epoch=epoch)
    return t+1


def test_real_quote_frames_generate_signal_without_capital_or_journal():
    e=engine()
    now=feed(e)
    d=e.snapshot(now,True)
    assert d["generated"]==1 and d["frames"]==6
    row=d["signals"][0]
    assert row["symbol"]=="TEST26DEC100CE"
    assert D(row["entry"])==D("11.25")
    assert D(row["target"])-D(row["entry"])==1
    assert D(row["stop"])==D("10.25")
    assert d["signals"]==d["recent_signals"]


def test_obsolete_epoch_frame_is_discarded_and_real_disconnect_clears_signals():
    e=engine()
    now=feed(e)
    # A packet from another epoch is discarded, not a stream transition.
    original=e.snapshot(now,True)["signals"]
    assert len(original)==1
    e.consume(Frame(7,now+10,Snapshot({"instrument_token":456},now+10,3)),
              now_ms=now+10,connected=True,epoch=2)
    assert e.diagnostics["obsolete_epoch_frame"]==1
    assert e.snapshot(now+10,True)["signals"]==original
    assert not e.snapshot(now+10,False)["signals"]
    assert not e.snapshot(now+5001,True)["signals"]
    # Actual disconnect/epoch change must clear current and tracked state.
    e.sync_stream(False,2)
    e.sync_stream(True,3)
    assert not e.snapshot(now+5002,True)["signals"]
    assert not e.snapshot(now+5002,True)["tracked_signals"]
    assert e.snapshot(now+5002,True)["generated"]==1

def test_real_epoch_change_rejects_late_old_epoch_packet():
    e=engine()
    now=feed(e)
    e.consume(Frame(7,now+1,Snapshot({"instrument_token":456},now+1,2)),
              now_ms=now+1,connected=True,epoch=3)
    assert e.epoch==3
    assert not e.snapshot(now+1,True)["signals"]
    assert not e.snapshot(now+1,True)["tracked_signals"]
    assert e.diagnostics["epoch_reset"]==1
    assert e.diagnostics["obsolete_epoch_frame"]==1


def test_status_no_config_and_scoped_account(monkeypatch):
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_now",lambda:datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata")))
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_account",lambda owner:NS(id="a",connected=True,is_paper=False) if owner=="u" else None)
    assert scanner.status("u")["phase"]=="READY"
    assert scanner.status("other")["reason"]=="NO_ACTIVE_ACCOUNT"
    monkeypatch.setattr(scanner,"_states",{"u":{"account":"old","task":NS(done=lambda:False)}})
    assert scanner.status("u")["reason"]=="ACCOUNT_TRANSITION"
    assert scanner.status("u")["data"] is None


def test_standard_authenticated_user_routes_are_not_admin_or_paper_gated(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext,get_current_user
    from app.api.v1.endpoints.apex import apex_router,router
    app=FastAPI()
    app.include_router(apex_router)
    app.include_router(router)
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="u",role="user")
    monkeypatch.setattr(scanner,"status",lambda uid:{"owner":uid,"mode":"SIGNALS"})
    async def action(uid):
        return {"owner":uid,"mode":"SIGNALS"}
    monkeypatch.setattr(scanner,"start",action)
    monkeypatch.setattr(scanner,"stop",action)
    with TestClient(app) as client:
        for prefix in ("/apex","/pointguard"):
            for method,name in (("GET","status"),("POST","start"),("POST","stop")):
                response=client.request(method,prefix+"/signals/"+name)
                assert response.status_code==200
                assert response.json()=={"owner":"u","mode":"SIGNALS"}
                assert response.headers["cache-control"]=="no-store, private"


@pytest.mark.parametrize("atomic_batch", ["0", "1"])
def test_scanner_starts_once_and_stops_without_paper_configuration(monkeypatch,tmp_path,atomic_batch):
    monkeypatch.setenv("STERLING_APEX_ATOMIC_BATCH",atomic_batch)
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_controls",{})
    monkeypatch.setattr(scanner,"_pauses",{})
    import asyncio
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    account=NS(id="a",connected=True,is_paper=False)
    universe=NS(contracts=list(engine().contracts.values()),stock_tokens={"TEST":456},eligible_stocks=1,eligible_contracts=1)
    calls=[]
    running=[False]
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_now",lambda:fixed)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_account",lambda uid:account)
    async def client(a):
        assert a is account
        return object()
    # Even a previously enabled, restrictive preference must not filter discovery.
    from app.services import apex_signal_history as store
    store.write_preferences(scanner.scope_key("u","a"),True,100000)
    async def prepare(*args,**kwargs):
        assert kwargs["min_lot"] == 1
        assert kwargs["allow_partial"]
        return {"nse_rows":[],"nfo_rows":[],"spots":{},"master_date":"2026-11-30",
                "reference_stocks":1,"requested_reference_stocks":1}
    async def start_capture(uid,aid,tokens,*,forward_partial_ticks=False):
        assert forward_partial_ticks is True
        calls.append(("start",uid,aid,tokens))
        running[0]=True
    async def stop_capture(uid,aid):
        calls.append(("stop",uid,aid))
        running[0]=False
    monkeypatch.setattr(scanner.accounts,"acquire_client",client)
    monkeypatch.setattr(scanner,"prepare",prepare)
    monkeypatch.setattr(scanner,"discover",lambda *a,**k:universe)
    monkeypatch.setattr(scanner.ticker,"start_apex_capture",start_capture)
    monkeypatch.setattr(scanner.ticker,"stop_apex_capture",stop_capture)
    monkeypatch.setattr(scanner.ticker,"apex_capture_status",lambda *a:{"started":running[0],"connected":running[0],"epoch":2})
    monkeypatch.setattr(scanner.ticker,"drain_apex_capture",lambda *a:())
    async def exercise():
        assert (await scanner.start("u"))["phase"]=="STARTING"
        assert (await scanner.start("u"))["phase"]=="STARTING"
        for _ in range(100):
            if scanner.status("u")["phase"]=="RUNNING":
                break
            await asyncio.sleep(.01)
        assert scanner.status("u")["phase"]=="RUNNING", scanner.status("u")["reason"]
        assert scanner.status("u")["data"]["contracts"]==1
        assert (await scanner.stop("u"))["phase"]=="STOPPED"
        assert calls==[("start","u","a",[123,456]),("stop","u","a")]
    asyncio.run(exercise())


def test_emitted_signal_history_survives_reset_and_is_scoped(monkeypatch, tmp_path):
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    day = date(2026,11,30)
    scope = scope_key("u","a")
    e = engine()
    e.on_signal = lambda row: store.record(scope, day, row)
    now = feed(e)
    row = e.snapshot(now,True)["signals"][0]
    assert store.record(scope, day, row) == row["signal_id"]
    import pytest
    # A mismatched identity must not silently add a second emission.
    with pytest.raises(ValueError, match="immutable emission"):
        store.record(scope, day, {**row, "entry":"999"})
    with pytest.raises(ValueError, match="immutable emission"):
        store.record(scope, day, {**row, "signal_id":"incorrect"})
    e.reset()
    del e
    records,total = store.read(scope, day)
    assert total == 1
    assert records[0]["symbol"] == row["symbol"]
    assert records[0]["entry"] == row["entry"]
    assert records[0]["timestamp_ms"] == row["timestamp_ms"]
    assert store.read(scope_key("other","a"),day) == ([],0)
    assert store.read(scope_key("u","b"),day) == ([],0)
    assert store.read(scope,date(2026,11,29)) == ([],0)
    assert store.read(scope,day,limit=1,offset=1) == ([],1)


def test_storage_failure_does_not_publish_unrecorded_signal():
    import pytest
    e = engine()
    def fail(row):
        raise OSError("storage unavailable")
    e.on_signal = fail
    with pytest.raises(OSError):
        feed(e)
    assert e.signals == 0
    assert not e.active and not e.recent


def test_history_available_after_close_and_disconnected_broker(monkeypatch,tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext,get_current_user
    from app.api.v1.endpoints.apex import apex_router
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    day=date(2026,11,30)
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_now",lambda:datetime(2026,12,1,18,tzinfo=ZoneInfo("Asia/Kolkata")))
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"closed")
    monkeypatch.setattr(scanner,"_account",lambda uid:NS(id="a",connected=False,is_paper=False))
    e=engine()
    e.on_signal=lambda row:store.record(scope_key("u","a"),day,row)
    feed(e)
    app=FastAPI()
    app.include_router(apex_router)
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="u",role="user")
    with TestClient(app) as client:
        res=client.get("/apex/signals/history?session_date=2026-11-30")
        assert res.status_code==200
        assert res.headers["cache-control"]=="no-store, private"
        assert res.json()["total"]==1
        assert res.json()["signals"][0]["symbol"]=="TEST26DEC100CE"
        assert client.get("/apex/signals/history").json()["total"]==0
        assert client.get("/apex/signals/history?limit=101").status_code==422
        app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="other",role="user")
        assert client.get("/apex/signals/history?session_date=2026-11-30").json()["total"]==0


def test_signal_history_is_included_in_canonical_online_backup(monkeypatch,tmp_path):
    from app.core.backup_manifest import declared_databases, snapshot_database
    from app.core.backup_coverage import resolve_artifacts, coverage_report, Coverage
    from app.core.recovery_store import _capture_databases
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    import sqlite3
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    runtime=tmp_path/"data/sterling_paper.db"
    evidence=tmp_path/"data/snapback_observations.db"
    runtime.parent.mkdir(parents=True)
    for name,p in (("STERLING_DB_PATH",runtime),("STERLING_EVIDENCE_DB",evidence)):
        monkeypatch.setenv(name,str(p))
        with sqlite3.connect(p) as db:
            db.execute("CREATE TABLE fixture (id INTEGER)")
    monkeypatch.setenv("STERLING_BACKUP_DATABASES",str(runtime)+":"+str(evidence))
    day=date(2026,11,30)
    scope=scope_key("u","a")
    e=engine()
    e.on_signal=lambda row:store.record(scope,day,row)
    feed(e)
    path=tmp_path/"data/apex-signals.sqlite3"
    assert path in declared_databases(tmp_path)
    assert path in _capture_databases(tmp_path)
    assert {a.name:p for a,p in resolve_artifacts(tmp_path)}["apex_signal_history"]==path
    assert next(s for s in coverage_report(tmp_path) if s.artifact.name=="apex_signal_history").coverage==Coverage.GAP
    restored=tmp_path/"restore"
    snapshot_database(path,restored/"data/apex-signals.sqlite3")
    monkeypatch.setenv("STERLING_STATE_ROOT",str(restored))
    assert store.read(scope,day)[1]==1


def test_server_supervisor_starts_once_without_browser_and_respects_durable_pause(monkeypatch,tmp_path):
    import asyncio
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    active=NS(id="a",user_id="u",is_active=True,connected=True,is_paper=False,token_is_live=True,last_login_at_ms=1)
    revoked=NS(id="b",user_id="v",is_active=True,connected=True,is_paper=False,token_is_live=True,last_login_at_ms=1)
    expired=NS(id="c",user_id="w",is_active=True,connected=True,is_paper=False,token_is_live=False,last_login_at_ms=1)
    users={a.user_id:a for a in (active,revoked,expired)}
    calls=[]
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_controls",{})
    monkeypatch.setattr(scanner,"_pauses",{})
    monkeypatch.setattr(scanner,"_now",lambda:fixed)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_owner_active",lambda uid:uid!="v")
    monkeypatch.setattr(scanner.accounts,"live_accounts",lambda:list(users.values()))
    monkeypatch.setattr(scanner,"_account",lambda uid:users.get(uid))
    async def scan(owner,state):
        calls.append(owner)
        state.update(phase="RUNNING")
        await state["stop"].wait()
        state.update(phase="STOPPED")
    monkeypatch.setattr(scanner,"_scan",scan)
    async def exercise():
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert calls==["u"]
        await scanner.supervise_once()
        assert calls==["u"]
        await scanner.stop("u")
        assert store.is_paused(scope_key("u","a"),fixed.date())
        # Simulate loss of all runtime state on backend restart.
        scanner._states.clear()
        scanner._pauses.clear()
        scanner._controls.clear()
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert calls==["u"]
        assert scanner.status("u")["phase"]=="STOPPED"
        await scanner.start("u")
        await asyncio.sleep(0)
        assert calls==["u","u"]
        assert not store.is_paused(scope_key("u","a"),fixed.date())
        await scanner.stop("u")
    asyncio.run(exercise())
    assert store.is_paused(scope_key("u","a"),fixed.date())
    assert not store.is_paused(scope_key("v","a"),fixed.date())
    assert not store.is_paused(scope_key("u","b"),fixed.date())
    assert not store.is_paused(scope_key("u","a"),date(2026,12,1))


def test_supervisor_stays_idle_when_market_closed(monkeypatch):
    import asyncio
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"closed")
    def unexpected():
        raise AssertionError("closed market must not discover accounts")
    monkeypatch.setattr(scanner.accounts,"live_accounts",unexpected)
    asyncio.run(scanner.supervise_once())


def test_auto_retry_is_bounded_and_not_applied_to_storage_faults(monkeypatch,tmp_path):
    import asyncio
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    acct=NS(id="a",user_id="u",is_active=True,connected=True,is_paper=False,
            token_is_live=True,last_login_at_ms=1)
    clock=[100.]
    calls=[]
    failure=["MARKET_DATA_OR_DISCOVERY_UNAVAILABLE"]
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_controls",{})
    monkeypatch.setattr(scanner,"_pauses",{})
    monkeypatch.setattr(scanner,"_now",lambda:fixed)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_owner_active",lambda uid:True)
    monkeypatch.setattr(scanner.accounts,"live_accounts",lambda:[acct])
    monkeypatch.setattr(scanner,"_account",lambda uid:acct)
    monkeypatch.setattr(scanner,"monotonic",lambda:clock[0])
    async def scan(owner,state):
        calls.append(owner)
        state.update(phase="UNAVAILABLE",reason=failure[0],finished_at=clock[0])
    monkeypatch.setattr(scanner,"_scan",scan)
    async def exercise():
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert len(calls)==1
        await scanner.supervise_once()
        assert len(calls)==1
        clock[0]+=scanner.AUTO_RETRY_SECONDS
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert len(calls)==2
        clock[0]+=scanner.AUTO_RETRY_SECONDS
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert len(calls)==3
        clock[0]+=scanner.AUTO_RETRY_SECONDS*10
        await scanner.supervise_once()
        assert len(calls)==3
        # A renewed broker login permits a new attempt. A storage fault does not.
        acct.last_login_at_ms=2
        failure[0]="SIGNAL_STORAGE_OR_IO_UNAVAILABLE"
        await scanner.supervise_once()
        await asyncio.sleep(0)
        assert len(calls)==4
        clock[0]+=scanner.AUTO_RETRY_SECONDS*10
        await scanner.supervise_once()
        assert len(calls)==4
    asyncio.run(exercise())


def test_connection_reason_distinguishes_missing_expired_and_simulated_sessions():
    assert scanner._connection_reason(None)=="NO_ACTIVE_ACCOUNT"
    assert scanner._connection_reason(NS(id="a",connected=False,is_paper=False))=="BROKER_LOGIN_REQUIRED"
    assert scanner._connection_reason(NS(id="a",connected=True,is_paper=False,token_is_live=False))=="BROKER_SESSION_EXPIRED_OR_UNKNOWN"
    assert scanner._connection_reason(NS(id="a",connected=True,is_paper=True))=="REAL_MARKET_DATA_REQUIRED"
    assert scanner._connection_reason(NS(id="a",connected=True,is_paper=False,has_credentials=False))=="BROKER_CREDENTIALS_REQUIRED"


def test_coverage_survives_restarts_and_does_not_double_count_checkpoints(monkeypatch,tmp_path):
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    scope=scope_key("u","a")
    day=date(2026,12,1)
    assert store.coverage(scope,day) is None
    blocked={"phase":"BLOCKED","reason":"BROKER_LOGIN_REQUIRED","frames":0,
             "rejected":0,"stocks":0,"contracts":0,"attempt":False}
    store.save_coverage(scope,day,"admission",1,blocked)
    assert store.coverage(scope,day)["state"]=="NO_OBSERVED_FRAMES"
    run={"phase":"RUNNING","reason":None,"frames":10,"rejected":1,
         "stocks":2,"contracts":4,"attempt":True}
    store.save_coverage(scope,day,"r1",2,run)
    store.save_coverage(scope,day,"r1",3,{**run,"frames":20})
    store.save_coverage(scope,day,"r2",4,{**run,"frames":5,"phase":"MARKET_CLOSED"})
    # Older checkpoints cannot replace newer counts.
    store.save_coverage(scope,day,"r1",2,run)
    result=store.coverage(scope,day)
    assert result["frames"]==25 and result["attempts"]==2
    assert result["last_phase"]=="MARKET_CLOSED" and not result["complete_session"]
    assert store.coverage(scope_key("other","a"),day) is None
    assert store.coverage(scope_key("u","b"),day) is None
    assert store.coverage(scope,date(2026,12,2)) is None
    assert store.read(scope,day)==([],0)


def test_signal_metadata_and_gate_counters():
    e=engine()
    row=e.snapshot(feed(e),True)["signals"][0]
    assert row["strike"]=="100" and row["expiry"]=="2026-12-29"
    assert row["spot_at_signal"]=="100.1"
    assert row["option_ltp"] is None  # Missing last price is not guessed from depth.
    d=e.diagnostics
    assert d["received"]==6 and d["fresh"]==6 and d["stock_frame"]==3
    assert d["option_frame"]==d["depth_pass"]==d["pair_pass"]==3
    assert d["history_warmup"]==2 and d["history_pass"]==d["emitted"]==1


def test_same_millisecond_option_observations_do_not_reset_history():
    e=engine()
    seq=0
    for i in range(3):
        t=1000000+i*1000
        spot={"instrument_token":456,"mode":"full","tradable":True,
              "exchange_timestamp":t//1000,"last_price":100+i*.05}
        opt={"instrument_token":123,"mode":"full","tradable":True,
             "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
             "depth":{"buy":[{"price":str(D("10")+D(".60")*i),"quantity":1000}],
                      "sell":[{"price":str(D("10.05")+D(".60")*i),"quantity":1000}]}}
        seq+=1
        e.consume(Frame(seq,t,Snapshot(spot,t,2)),now_ms=t,connected=True,epoch=2)
        for _ in range(2):
            seq+=1
            e.consume(Frame(seq,t+1,Snapshot(opt,t+1,2)),now_ms=t+1,connected=True,epoch=2)
    assert e.signals==1
    assert e.diagnostics["same_millisecond_coalesced"]==3
    assert e.diagnostics["history_reset"]==0


def test_account_scoped_optional_lot_filter_persistence(monkeypatch,tmp_path):
    import pytest
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    a,b=scope_key("u","a"),scope_key("u","b")
    assert store.read_preferences(a)=={"enabled":False,"minimum":1000}
    assert store.write_preferences(a,True,250)=={"enabled":True,"minimum":250}
    assert store.read_preferences(a)=={"enabled":True,"minimum":250}
    assert store.read_preferences(b)=={"enabled":False,"minimum":1000}
    assert store.read_preferences(scope_key("other","a"))=={"enabled":False,"minimum":1000}
    store.write_preferences(a,False,250)
    assert store.read_preferences(a)=={"enabled":False,"minimum":250}
    for bad in (0,-1,True,1.5,2147483648):
        with pytest.raises(ValueError):
            store.write_preferences(a,True,bad)


def test_quote_engine_uses_configured_lot_filter():
    c=Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
               date(2026,12,29),D("100"),D(".05"),250)
    u=NS(contracts=[c],stock_tokens={"TEST":456})
    for minimum,expected in ((1,1),(250,1),(251,0)):
        e=SignalEngine(u,date(2026,11,30),min_lot=minimum)
        feed(e)
        assert e.signals==expected


def test_scanner_settings_do_not_unpause_or_cross_account(monkeypatch,tmp_path):
    import asyncio
    import pytest
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_states",{})
    monkeypatch.setattr(scanner,"_controls",{})
    monkeypatch.setattr(scanner,"_account",lambda uid:NS(id="a",connected=True,is_paper=False))
    day=date(2026,11,30)
    scope=scope_key("u","a")
    store.set_paused(scope,day,True)
    with pytest.raises(ValueError):
        asyncio.run(scanner.update_settings("u",scope_key("u","b"),True,250))
    result=asyncio.run(scanner.update_settings("u",scope,True,250))
    assert result["preferences"]=={"enabled":True,"minimum":250}
    assert result["effective"]=={"enabled":False,"minimum":1}
    assert store.is_paused(scope,day)
    assert not scanner._states


def test_five_previous_nfo_sessions_are_scoped_and_readable_without_broker_connection(monkeypatch,tmp_path):
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext,get_current_user
    from app.api.v1.endpoints.apex import apex_router,router
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_now",lambda:datetime(2026,12,3,3,30,tzinfo=ZoneInfo("Asia/Kolkata")))
    monkeypatch.setattr(scanner,"_account",lambda owner:NS(id="a",connected=False,is_paper=False) if owner=="u" else NS(id="b",connected=False,is_paper=False))
    days=[date(2026,12,2),date(2026,12,1),date(2026,11,30),date(2026,11,27),date(2026,11,26)]
    assert scanner._previous_history_days(date(2026,12,3))==days
    scope=scope_key("u","a")
    for index,day in enumerate(days):
        if index==2:
            continue
        store.record(scope,day,{"symbol":"TEST"+str(index),"timestamp_ms":1000+index,"entry":"10"})
    store.record(scope,date(2026,11,29),{"symbol":"WEEKEND","timestamp_ms":9000})
    store.record(scope,date(2026,11,25),{"symbol":"OLDER","timestamp_ms":8000})
    store.record(scope,date(2026,12,3),{"symbol":"TODAY","timestamp_ms":7000})
    store.record(scope_key("other","b"),days[0],{"symbol":"FOREIGN","timestamp_ms":9999})
    run={"phase":"MARKET_CLOSED","reason":None,"frames":5,"rejected":0,
         "stocks":1,"contracts":2,"attempt":True}
    store.save_coverage(scope,days[2],"r1",1,run)
    store.save_coverage(scope,days[1],"r2",1,{**run,"frames":0,
        "phase":"BLOCKED","reason":"BROKER_LOGIN_REQUIRED","attempt":False})
    app=FastAPI()
    app.include_router(apex_router)
    app.include_router(router)
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="u",role="user")
    with TestClient(app) as client:
        for prefix in ("/apex","/pointguard"):
            catalog=client.get(prefix+"/signals/history/sessions")
            assert catalog.status_code==200
            assert catalog.headers["cache-control"]=="no-store, private"
            body=catalog.json()
            assert body["calendar_state"]=="VERIFIED"
            assert [r["session_date"] for r in body["sessions"]]==["2026-12-03",*[day.isoformat() for day in days]]
            assert [r["total"] for r in body["sessions"]]==[1,1,1,0,1,1]
            assert body["sessions"][3]["coverage_state"]=="OBSERVED_FRAMES"
            assert body["sessions"][2]["coverage_state"]=="NO_OBSERVED_FRAMES"
            response=client.get(prefix+"/signals/history/recent?limit=2&offset=0")
            assert response.status_code==200
            assert response.headers["cache-control"]=="no-store, private"
            result=response.json()
            assert result["total"]==4
            assert result["range"]=="PREVIOUS_FIVE"
            assert [r["session_date"] for r in result["signals"]]==[d.isoformat() for d in days[:2]]
            second=client.get(prefix+"/signals/history/recent?limit=2&offset=2").json()
            assert [r["symbol"] for r in second["signals"]]==["TEST3","TEST4"]
            assert client.get(prefix+"/signals/history/recent?limit=101").status_code==422
        app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="other",role="user")
        result=client.get("/apex/signals/history/recent").json()
        assert result["total"]==1
        assert [r["symbol"] for r in result["signals"]]==["FOREIGN"]


def test_previous_trading_dates_skip_holiday_and_do_not_invent_unknown_calendar(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    # Thanksgiving is a regular Indian trading day; Nov 24 is the verified holiday.
    assert scanner._previous_history_days(date(2026,11,26))==[
        date(2026,11,25),date(2026,11,23),date(2026,11,20),date(2026,11,19),date(2026,11,18)]
    monkeypatch.setattr(scanner,"_now",lambda:datetime(2027,1,5,3,30,tzinfo=ZoneInfo("Asia/Kolkata")))
    monkeypatch.setattr(scanner,"_account",lambda owner:NS(id="a",connected=False,is_paper=False))
    catalog=scanner.history_sessions("u")
    assert catalog["calendar_state"]=="INCOMPLETE"
    assert catalog["sessions"]==[{"session_date":"2027-01-05","total":0,"coverage_state":"UNKNOWN"}]
    assert scanner.recent_history("u")["signals"]==[]
    assert not (tmp_path/"data/apex-signals.sqlite3").exists()


def test_history_never_falls_back_to_another_account_when_selection_changes(monkeypatch,tmp_path):
    from app.services import apex_signal_history as store
    from app.engines.apex.research_view import scope_key
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    monkeypatch.setattr(scanner,"_now",lambda:datetime(2026,12,3,3,30,tzinfo=ZoneInfo("Asia/Kolkata")))
    day=date(2026,12,2)
    store.record(scope_key("u","original"),day,{"symbol":"OWNED","timestamp_ms":1})
    selected=[NS(id="original",connected=False,is_paper=False)]
    monkeypatch.setattr(scanner,"_account",lambda owner:selected[0])
    assert scanner.recent_history("u")["total"]==1
    selected[0]=NS(id="different",connected=False,is_paper=False)
    assert scanner.recent_history("u")["total"]==0
    selected[0]=None
    assert scanner.history_sessions("u")["state"]=="ACCOUNT_REQUIRED"
    assert scanner.recent_history("u")["signals"]==[]
    selected[0]=NS(id="original",connected=True,is_paper=True)
    assert scanner.recent_history("u")["state"]=="ACCOUNT_REQUIRED"


def test_reference_discovery_timeout_is_retryable_but_storage_fault_is_not(monkeypatch):
    import asyncio
    import sqlite3
    account=NS(id="a",connected=True,is_paper=False)
    monkeypatch.setattr(scanner,"_account",lambda owner:account)
    monkeypatch.setattr(scanner,"_usable",lambda acct:True)
    async def persist(owner,state):
        pass
    async def client(acct):
        return object()
    monkeypatch.setattr(scanner,"_persist_run",persist)
    monkeypatch.setattr(scanner.accounts,"acquire_client",client)
    async def run(error):
        async def prepare(*args,**kwargs):
            raise error
        monkeypatch.setattr(scanner,"prepare",prepare)
        state={"account":"a","date":date(2026,11,30),"phase":"STARTING"}
        await scanner._scan("u",state)
        return state["reason"]
    assert asyncio.run(run(asyncio.TimeoutError())) == "DISCOVERY_TIMEOUT"
    assert "DISCOVERY_TIMEOUT" in scanner._RETRYABLE
    assert asyncio.run(run(sqlite3.OperationalError("disk I/O error"))) == "SIGNAL_STORAGE_OR_IO_UNAVAILABLE"
    assert "SIGNAL_STORAGE_OR_IO_UNAVAILABLE" not in scanner._RETRYABLE
    from app.services.exchanges.kite.errors import KiteError, KiteNetworkError, KiteInputError
    assert asyncio.run(run(KiteNetworkError("network"))) == "MARKET_DATA_OR_DISCOVERY_UNAVAILABLE"
    assert asyncio.run(run(KiteError("rate limit",status_code=429))) == "MARKET_DATA_OR_DISCOVERY_UNAVAILABLE"
    assert asyncio.run(run(KiteInputError("bad request",status_code=400))) == "BROKER_MARKET_DATA_REQUEST_REJECTED"
    assert asyncio.run(run(ValueError("no eligible listed stock options"))) == "NO_ELIGIBLE_STOCK_OPTIONS"
    assert asyncio.run(run(RuntimeError("unexpected"))) == "SCANNER_INTERNAL_ERROR"
    assert "SCANNER_INTERNAL_ERROR" not in scanner._RETRYABLE


def test_stock_only_feed_cannot_mask_option_feed_stall():
    assert scanner._feed_stall_reason(89,89,0) is None
    assert scanner._feed_stall_reason(90,89,0) == "NO_FRESH_OPTION_FRAMES"
    assert scanner._feed_stall_reason(90,0,0) == "NO_FRESH_MARKET_FRAMES"
    assert scanner._feed_stall_reason(90,89,89) is None
    assert scanner._feed_stall_reason(90,89,89,0) == "NO_VALID_OPTION_BOOKS"
    assert scanner._feed_stall_reason(90,89,89,89) is None
    assert "NO_VALID_OPTION_BOOKS" in scanner._RETRYABLE
    assert scanner._feed_stall_reason(90,89,89,89,0) == "NO_VALID_STOCK_QUOTES"
    assert scanner._feed_stall_reason(90,89,89,89,89) is None
    assert "NO_VALID_STOCK_QUOTES" in scanner._RETRYABLE
    assert "NO_FRESH_OPTION_FRAMES" in scanner._RETRYABLE
    assert "SIGNAL_STORAGE_OR_IO_UNAVAILABLE" not in scanner._RETRYABLE


def test_outcome_storage_invariant_failure_is_not_market_rejection():
    import pytest
    e = engine()
    e.on_signal = lambda row: "stored-id"
    now = feed(e)
    def broken(signal_id, progress):
        raise ValueError("Unknown scoped signal")
    e.on_progress = broken
    tick={"instrument_token":123,"mode":"full","tradable":True,
          "exchange_timestamp":(now+1000)//1000,"volume_traded":1400,
          "depth":{"buy":[{"price":"10.00","quantity":1000}],
                   "sell":[{"price":"10.05","quantity":1000}]}}
    with pytest.raises(OSError, match="outcome persistence"):
        e.consume(Frame(7,now+1000,Snapshot(tick,now+1000,2)),now_ms=now+1000,connected=True,epoch=2)
    assert not e.active
    assert e.tracking[123]["outcome_state"] == "STOP_OBSERVED"
    persisted=[]
    e.on_progress=lambda signal_id, progress: persisted.append(progress)
    e.reset(reason="SCANNER_STOPPED")
    assert not e.tracking
    assert persisted[0]["outcome_state"] == "STOP_OBSERVED"
    assert D(persisted[0]["exit_reference"]) == D("10")


def test_superseded_login_stamp_cannot_expose_previous_signal_snapshot(monkeypatch):
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    account=NS(id="a",connected=True,is_paper=False,last_login_at_ms=2,token_is_live=True)
    monkeypatch.setattr(scanner,"_now",lambda:fixed)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_account",lambda owner:account)
    monkeypatch.setattr(scanner,"_states",{"u":{"account":"a","login_stamp":1,"date":fixed.date(),"task":NS(done=lambda:False)}})
    assert scanner.status("u")["reason"] == "ACCOUNT_TRANSITION"
    assert scanner.status("u")["data"] is None
    account.token_is_live=False
    assert not scanner._usable(account)
    assert scanner.status("u")["reason"] == "BROKER_SESSION_EXPIRED_OR_UNKNOWN"


def test_progress_ledger_rejects_regression_and_terminal_overwrite(monkeypatch,tmp_path):
    import pytest
    from app.services import apex_signal_history as store
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    day=date(2026,11,30)
    scope="owner-account"
    original={"timestamp_ms":1000,"last_quote_ms":1000,"target_reached":0,"outcome_state":"OBSERVING"}
    signal_id=store.record(scope,day,original)
    first={"last_quote_ms":2000,"target_reached":1,"outcome_state":"OBSERVING"}
    store.record_progress(scope,day,signal_id,first)
    for invalid in ({**first,"last_quote_ms":1999},{**first,"target_reached":0},{**first,"entry":"999"}):
        with pytest.raises(ValueError):
            store.record_progress(scope,day,signal_id,invalid)
    terminal={**first,"last_quote_ms":3000,"outcome_state":"STOP_OBSERVED","exit_reference":"11"}
    store.record_progress(scope,day,signal_id,terminal)
    store.record_progress(scope,day,signal_id,terminal)
    with pytest.raises(ValueError,match="terminal"):
        store.record_progress(scope,day,signal_id,{**first,"last_quote_ms":4000})
    with pytest.raises(ValueError,match="Unknown scoped"):
        store.record_progress("other",day,signal_id,terminal)
    with pytest.raises(ValueError,match="Unknown scoped"):
        store.record_progress(scope,date(2026,12,1),signal_id,terminal)
    rows,total=store.read(scope,day)
    assert total==1 and rows[0]["outcome_state"]=="STOP_OBSERVED"
    assert rows[0]["last_quote_ms"]==3000 and rows[0]["target_reached"]==1


def test_quiet_quote_progress_is_checkpointed_without_target_change():
    e=engine()
    e.on_signal=lambda row:"stored-id"
    writes=[]
    e.on_progress=lambda signal_id,progress:writes.append(progress)
    now=feed(e)
    candidate=NS(depth=NS(worst_sell=D("11.20"),worst_buy=D("11.25")),contract=e.contracts[123])
    for delay in (1000,2000,3000):
        ts=now+delay
        tick={"last_price":"11.20"}
        e._observe_outcome(123,candidate,Frame(7+delay//1000,ts,Snapshot(tick,ts,2)),ts)
    assert [row["last_quote_ms"] for row in writes]==[now+1000,now+3000]
    assert all(row["outcome_state"]=="OBSERVING" for row in writes)
    assert all(row["target_reached"]==0 for row in writes)
    e.reset()
    assert not e.last_persisted_quote


def test_prepare_empty_eligible_universe_does_not_request_quotes():
    import asyncio
    import pytest
    from app.engines.apex.market_data import prepare
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    class Client:
        async def get_apex_instrument_master(self, exchange):
            return []
        async def get_quote(self, keys):
            raise AssertionError("An empty universe must not request quotes")
    with pytest.raises(ValueError,match="no eligible listed stock options"):
        asyncio.run(prepare(Client(),session_date=fixed.date(),min_lot=1000,clock=lambda:fixed))


def test_duplicate_sequence_censors_tracking_without_rewinding_high_water():
    e=engine()
    e.on_signal=lambda row:"stored-id"
    writes=[]
    e.on_progress=lambda signal_id,progress:writes.append(progress)
    now=feed(e)
    replay=Frame(5,now+100,Snapshot({"instrument_token":456,"mode":"full"},now+100,2))
    e.consume(replay,now_ms=now+100,connected=True,epoch=2)
    assert e.sequence==6
    assert not e.active and not e.tracking
    assert e.diagnostics["sequence_replay_or_regression"]==1
    assert writes[-1]["outcome_state"]=="COVERAGE_INTERRUPTED"
    assert writes[-1]["coverage_end_reason"]=="STREAM_SEQUENCE_REGRESSION"


def test_backward_wall_clock_censors_existing_observation():
    e=engine()
    e.on_signal=lambda row:"stored-id"
    writes=[]
    e.on_progress=lambda signal_id,progress:writes.append(progress)
    now=feed(e)
    e.advance_clock(now)
    e.advance_clock(now-1)
    assert not e.active and not e.tracking
    assert e.diagnostics["wall_clock_regression"]==1
    assert writes[-1]["coverage_end_reason"]=="WALL_CLOCK_REGRESSION"
    assert writes[-1]["outcome_state"]=="COVERAGE_INTERRUPTED"


def test_unsynchronized_socket_is_not_a_verified_signal_feed(monkeypatch):
    fixed=datetime(2026,11,30,10,tzinfo=ZoneInfo("Asia/Kolkata"))
    account=NS(id="a",connected=True,is_paper=False)
    e=engine()
    feed(e)
    monkeypatch.setattr(scanner,"_now",lambda:fixed)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_account",lambda owner:account)
    monkeypatch.setattr(scanner,"_states",{"u":{"account":"a","date":fixed.date(),"task":NS(done=lambda:False),
        "engine":e,"captured":True,"phase":"RUNNING","reason":None}})
    monkeypatch.setattr(scanner.ticker,"apex_capture_status",lambda *a:{"connected":True,"epoch":3})
    data=scanner.status("u")
    assert data["capture"]["transport_connected"] is True
    assert data["capture"]["connected"] is False
    assert not data["data"]["signals"]
    assert not data["data"]["tracked_signals"]


def test_invalid_full_stock_packet_invalidates_entry_but_not_option_outcome():
    e=engine()
    now=feed(e)
    tick={"instrument_token":456,"mode":"full","tradable":False,
          "exchange_timestamp":(now+100)//1000,"last_price":100}
    e.consume(Frame(7,now+100,Snapshot(tick,now+100,2)),now_ms=now+100,connected=True,epoch=2)
    assert not e.snapshot(now+100,True)["signals"]
    assert 456 not in e.spots and 123 not in e.hist
    assert e.tracking[123]["outcome_state"]=="OBSERVING"
    assert e.diagnostics["invalid_stock_quote"]==1


def test_terminal_time_cannot_precede_last_verified_quote():
    e=engine()
    now=feed(e)
    e.on_signal=lambda row:"stored-id"
    e.tracking[123]["signal_id"]="stored-id"
    writes=[]
    e.on_progress=lambda sid,progress:writes.append(progress)
    e._finish(123,"COVERAGE_INTERRUPTED",now-1,reason="QUOTE_GAP_OR_CLOCK_REGRESSION")
    assert writes[-1]["outcome_at_ms"]==now
    assert writes[-1]["last_quote_ms"]==now


def test_stock_receipt_regression_invalidates_only_dependent_entry():
    e=engine()
    now=feed(e)
    tick={"instrument_token":456,"mode":"full","tradable":True,
          "exchange_timestamp":now//1000,"last_price":100}
    e.consume(Frame(7,now+100,Snapshot(tick,now-100,2)),now_ms=now+100,connected=True,epoch=2)
    assert not e.active and 123 in e.tracking
    assert e.diagnostics["stock_receipt_regression"]==1


def test_cooperative_capture_processing_rechecks_epoch_and_records_lag(monkeypatch):
    import asyncio
    from collections import Counter

    now = datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
    ms = int(now.timestamp()*1000)
    seen, synced = [], []
    e = NS(diagnostics=Counter(),
           consume=lambda frame,**kw:seen.append((frame.sequence,kw["epoch"])),
           sync_stream=lambda connected,epoch:synced.append((connected,epoch)))
    current = NS(id="a",last_login_at_ms=1,connected=True,is_paper=False)
    monkeypatch.setattr(scanner,"_now",lambda:now)
    monkeypatch.setattr(scanner,"_account",lambda owner:current)
    monkeypatch.setattr(scanner,"_usable",lambda acct:True)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**kw:"continuous")
    monkeypatch.setattr(scanner,"SCAN_PROCESS_QUANTUM",2)
    monkeypatch.setattr(scanner,"perf_counter_ns",lambda:0)
    monkeypatch.setattr(scanner.ticker,"apex_capture_status",
                        lambda *a:{"started":True,"connected":True,"epoch":3,"dropped":4096})
    state = {"engine":e,"account":"a","date":now.date(),"login_stamp":1,"stop":asyncio.Event()}
    frames = tuple(NS(sequence=i,received_unix_ms=ms-6000) for i in range(5))
    assert asyncio.run(scanner._consume_scan_batch("u",state,frames,{"connected":True,"epoch":2}))
    assert seen == [(0,2),(1,2),(2,3),(3,3),(4,3)]
    assert synced == [(True,3),(True,3)]
    assert e.diagnostics["cooperative_processing_yields"] == 2
    assert e.diagnostics["processing_receipt_age_over_5s"] == 5
    assert e.diagnostics["capture_dropped"] == 4096


def test_cooperative_capture_processing_stops_on_account_transition(monkeypatch):
    import asyncio
    from collections import Counter

    now = datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
    ms = int(now.timestamp()*1000)
    seen = []
    e = NS(diagnostics=Counter(),consume=lambda frame,**kw:seen.append(frame.sequence))
    monkeypatch.setattr(scanner,"_now",lambda:now)
    monkeypatch.setattr(scanner,"_account",lambda owner:NS(id="other",last_login_at_ms=1))
    monkeypatch.setattr(scanner,"_usable",lambda acct:True)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**kw:"continuous")
    monkeypatch.setattr(scanner,"SCAN_PROCESS_QUANTUM",2)
    monkeypatch.setattr(scanner,"perf_counter_ns",lambda:0)
    state = {"engine":e,"account":"a","date":now.date(),"login_stamp":1,"stop":asyncio.Event()}
    frames = tuple(NS(sequence=i,received_unix_ms=ms) for i in range(5))
    assert not asyncio.run(scanner._consume_scan_batch("u",state,frames,{"connected":True,"epoch":2}))
    assert seen == [0,1]
    assert state["reason"] == "ACCOUNT_CHANGED"
    assert e.diagnostics["abandoned_drained_frames"] == 3


def test_time_budget_yields_before_frame_limit_and_revalidates_account(monkeypatch):
    import asyncio
    from collections import Counter

    now = datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
    ms = int(now.timestamp()*1000)
    elapsed = [0]
    seen = []

    def consume(frame, **kwargs):
        seen.append(frame.sequence)
        elapsed[0] += 11_000_000

    e = NS(diagnostics=Counter(), consume=consume)
    monkeypatch.setattr(scanner, "_now", lambda:now)
    monkeypatch.setattr(scanner, "_account", lambda owner:NS(id="other",last_login_at_ms=1))
    monkeypatch.setattr(scanner, "_usable", lambda acct:True)
    monkeypatch.setattr(scanner, "session_phase", lambda *a,**kw:"continuous")
    monkeypatch.setattr(scanner, "SCAN_PROCESS_QUANTUM", 64)
    monkeypatch.setattr(scanner, "SCAN_PROCESS_BUDGET_NS", 10_000_000)
    monkeypatch.setattr(scanner, "perf_counter_ns", lambda:elapsed[0])
    state = {"engine":e,"account":"a","date":now.date(),"login_stamp":1,"stop":asyncio.Event()}
    frames = tuple(NS(sequence=i,received_unix_ms=ms) for i in range(5))

    assert not asyncio.run(scanner._consume_scan_batch("u",state,frames,{"connected":True,"epoch":2}))
    assert seen == [0]
    assert state["reason"] == "ACCOUNT_CHANGED"
    assert e.diagnostics["processing_time_budget_yields"] == 1
    assert e.diagnostics["cooperative_processing_yields"] == 1
    assert e.diagnostics["abandoned_drained_frames"] == 4
    assert e.diagnostics["processing_quantum_count"] == 1
    assert e.diagnostics["processing_quantum_total_us"] == 11000
    assert e.diagnostics["processing_quantum_bucket_50000"] == 1


def test_timed_persistence_preserves_ack_and_failure(monkeypatch):
    import sqlite3
    from collections import Counter

    clock = iter([0, 2_000_000, 3_000_000, 8_000_000])
    monkeypatch.setattr(scanner, "perf_counter_ns", lambda:next(clock))
    d = Counter()
    state = {"engine":NS(diagnostics=d)}
    assert scanner._timed_persistence(state, "emission", lambda row: row["id"], {"id":"saved"}) == "saved"

    def fail():
        raise sqlite3.OperationalError("disk I/O error")

    import pytest
    with pytest.raises(sqlite3.OperationalError, match="disk I/O error"):
        scanner._timed_persistence(state, "progress", fail)

    assert d["persistence_emission_count"] == 1
    assert d["persistence_emission_total_us"] == 2000
    assert d["persistence_emission_bucket_5000"] == 1
    assert d["persistence_progress_count"] == 1
    assert d["persistence_progress_total_us"] == 5000
    assert d["persistence_progress_bucket_5000"] == 1
    assert d["persistence_progress_errors"] == 1


def test_display_quotes_survive_completed_signal_but_not_stale_stream():
    e=engine()
    now=feed(e)
    e._finish(123,"STOP_OBSERVED",now,exit_reference=D("10.25"))
    d=e.snapshot(now,True)
    assert not d["signals"] and not d["tracked_signals"]
    assert d["display_options"]["123"]["bid"]=="11.20"
    assert d["display_options"]["123"]["ltp"] is None
    assert D(d["display_stocks"]["TEST"]["ltp"])==D("100.1")
    assert not e.snapshot(now,False)["display_options"]
    assert not e.snapshot(now+5001,True)["display_options"]
    assert not e.snapshot(now+5001,True)["display_stocks"]
    e.sync_stream(True,3)
    assert not e.snapshot(now,True)["display_options"]
    assert not e.snapshot(now,True)["display_stocks"]


def test_invalid_option_book_removes_display_without_removing_valid_stock():
    e=engine()
    now=feed(e)
    t=now+100
    tick={"instrument_token":123,"mode":"full","tradable":True,
          "exchange_timestamp":t//1000,"volume_traded":1500,
          "depth":{"buy":[],"sell":[]}}
    e.consume(Frame(7,t,Snapshot(tick,t,2)),now_ms=t,connected=True,epoch=2)
    d=e.snapshot(t,True)
    assert not d["display_options"]
    assert "TEST" in d["display_stocks"]
    assert not d["signals"]


def test_display_quotes_require_fresh_exchange_timestamp_at_snapshot():
    e=engine()
    now=feed(e)
    # Receipt remains <= five seconds old; exchange timestamp is older.
    d=e.snapshot(now+5000,True)
    assert not d["display_options"]
