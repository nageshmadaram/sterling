from datetime import date, datetime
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


def test_scanner_starts_once_and_stops_without_paper_configuration(monkeypatch,tmp_path):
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
    async def prepare(*args,**kwargs):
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
