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


def test_expired_disconnected_and_wrong_epoch_are_not_current_signals():
    e=engine()
    now=feed(e)
    assert not e.snapshot(now,False)["signals"]
    assert not e.snapshot(now+5001,True)["signals"]
    e.consume(Frame(7,now+10,Snapshot({"instrument_token":456},now+10,3)),
              now_ms=now+10,connected=True,epoch=2)
    # An obsolete queued packet is ignored, not treated as a new epoch.
    assert e.snapshot(now+10,True)["signals"]
    assert e.diagnostics["obsolete_epoch_frame"] == 1
    assert e.snapshot(now+10,True)["generated"]==1
    e.sync_stream(True, 3)
    assert not e.snapshot(now+10,True)["signals"]
    assert not e.tracking
    assert e.diagnostics["coverage_end_stream_epoch_changed"] == 1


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
        # The live scanner needs partial packets to invalidate only the affected
        # instrument rather than silently dropping the continuity boundary.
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
        current = scanner.status("u")
        assert current["phase"]=="RUNNING", current.get("reason")
        assert current["data"]["contracts"]==1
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
    store.record(scope, day, row)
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


def _two_stock_signals():
    from dataclasses import replace
    first = engine().contracts[123]
    second = replace(first, token=124, symbol="OTHER26DEC100CE", underlying="OTHER")
    progress = {}
    e = SignalEngine(NS(contracts=[first, second], stock_tokens={"TEST":456,"OTHER":457}),
                     date(2026,11,30), on_signal=lambda row: str(row["token"]),
                     on_progress=lambda sid, row: progress.update({sid:row}))
    seq = 0
    for i in range(3):
        t = 1000000 + i*1000
        for stock, option in ((456,123),(457,124)):
            spot = {"instrument_token":stock,"mode":"full","tradable":True,
                    "exchange_timestamp":t//1000,"last_price":100+i*.05}
            opt = {"instrument_token":option,"mode":"full","tradable":True,
                   "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
                   "depth":{"buy":[{"price":str(D("10")+D(".60")*i),"quantity":1000}],
                            "sell":[{"price":str(D("10.05")+D(".60")*i),"quantity":1000}]}}
            for tick, at in ((spot,t),(opt,t+1)):
                seq += 1
                e.consume(Frame(seq,at,Snapshot(tick,at,2)),now_ms=at,connected=True,epoch=2)
    assert set(e.active) == set(e.tracking) == {123,124}
    return e, progress, seq, t+1


def _next_quote(e, seq, now, tick):
    e.consume(Frame(seq,now,Snapshot(tick,now,2)),now_ms=now,connected=True,epoch=2)


def test_invalid_full_stock_quote_is_scoped_and_outcomes_remain_independent():
    for overrides in ({"last_price":0}, {"last_price":"NaN"},
                      {"tradable":False}, {"exchange_timestamp":None},
                      {"exchange_timestamp":1}, {"exchange_timestamp":99999}):
        e, progress, seq, now = _two_stock_signals()
        t = now+1000
        stock = {"instrument_token":456,"mode":"full","tradable":True,
                 "exchange_timestamp":t//1000,"last_price":101,**overrides}
        _next_quote(e,seq+1,t,stock)
        assert e.diagnostics["invalid_stock_quote"] == 1
        assert 456 not in e.spots and 123 not in e.hist and 123 not in e.active
        assert 457 in e.spots and 124 in e.hist and 124 in e.active
        assert set(e.tracking) == {123,124}
        assert not progress
        opt = {"instrument_token":123,"mode":"full","tradable":True,
               "exchange_timestamp":t//1000,"volume_traded":1500,
               "depth":{"buy":[{"price":"12.25","quantity":1000}],
                        "sell":[{"price":"12.30","quantity":1000}]}}
        _next_quote(e,seq+2,t+1,opt)
        assert e.tracking[123]["target_reached"] == 1
        assert progress["123"]["target_first_observed_ms"]["1"] == t+1
        assert progress["123"]["entry_latency_reference"]["state"] == "PRICE_NOT_SUPPORTED"
        assert "124" not in progress


def test_partial_option_interrupts_only_its_coverage():
    e, progress, seq, now = _two_stock_signals()
    _next_quote(e,seq+1,now+1,{"instrument_token":123,"mode":"ltp"})
    assert set(e.tracking) == set(e.active) == {124}
    assert progress["123"]["outcome_state"] == "COVERAGE_INTERRUPTED"
    assert progress["123"]["coverage_end_reason"] == "PARTIAL_OPTION_QUOTE"
    assert "exit_reference" not in progress["123"]
    assert "124" not in progress


def test_real_sequence_gap_interrupts_all_open_coverage():
    e, progress, seq, now = _two_stock_signals()
    _next_quote(e,seq+2,now+1,{"instrument_token":456,"mode":"ltp"})
    assert not e.tracking and not e.active and not e.hist
    assert set(progress) == {"123","124"}
    assert e.diagnostics["sequence_reset"] == 1
    for row in progress.values():
        assert row["outcome_state"] == "COVERAGE_INTERRUPTED"
        assert row["coverage_end_reason"] == "STREAM_SEQUENCE_GAP"
        assert "exit_reference" not in row


def test_quiet_outcome_checkpoints_are_bounded_and_durable(monkeypatch, tmp_path):
    from app.services import apex_signal_history as store
    from app.engines.apex.live_signals import OUTCOME_CHECKPOINT_MS
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    day = date(2026,11,30)
    e = engine()
    writes = []
    e.on_signal = lambda row: store.record("scope-a", day, row)

    def progress(sid, row):
        store.record_progress("scope-a", day, sid, row)
        writes.append(row)

    e.on_progress = progress
    now = feed(e)

    def option(seq, at, bid):
        tick = {"instrument_token":123,"mode":"full","tradable":True,
                "exchange_timestamp":at//1000,"volume_traded":1300,
                "depth":{"buy":[{"price":str(bid),"quantity":1000}],
                         "sell":[{"price":str(bid+D(".05")),"quantity":1000}]}}
        _next_quote(e, seq, at, tick)

    # Resolve latency immediately; subsequent declining bids do not change
    # the target or trailing reference, but do change the durable minimum.
    option(7, now+1000, D("11.10"))
    assert len(writes) == 1
    option(8, now+1000+OUTCOME_CHECKPOINT_MS-1, D("10.90"))
    assert len(writes) == 1
    option(9, now+1000+OUTCOME_CHECKPOINT_MS, D("10.80"))
    assert len(writes) == 2
    rows, total = store.read("scope-a", day)
    assert total == 1
    assert rows[0]["last_quote_ms"] == now+1000+OUTCOME_CHECKPOINT_MS
    assert D(rows[0]["min_observed_bid"]) == D("10.80")
    assert rows[0]["outcome_state"] == "OBSERVING"
    assert store.read("scope-b", day) == ([],0)

    # A terminal stop is persisted immediately, irrespective of the interval.
    option(10, now+1001+OUTCOME_CHECKPOINT_MS, D("10.20"))
    assert len(writes) == 3
    assert not e.tracking and not e.progress_checkpoint_ms
    rows, _ = store.read("scope-a", day)
    assert rows[0]["outcome_state"] == "STOP_OBSERVED"
    assert D(rows[0]["exit_reference"]) == D("10.20")


def test_progress_checkpoint_failure_is_not_silently_acknowledged():
    import pytest
    e = engine()
    e.on_signal = lambda row: "test-id"
    now = feed(e)
    def fail(sid, row):
        raise OSError("storage unavailable")
    e.on_progress = fail
    t = now+1000
    tick = {"instrument_token":123,"mode":"full","tradable":True,
            "exchange_timestamp":t//1000,"volume_traded":1300,
            "depth":{"buy":[{"price":"11.10","quantity":1000}],
                     "sell":[{"price":"11.15","quantity":1000}]}}
    with pytest.raises(OSError):
        _next_quote(e,7,t,tick)
    assert e.progress_checkpoint_ms[123] == now


def test_signal_record_replay_validates_identity_without_cross_scope_mutation(monkeypatch, tmp_path):
    import pytest
    from app.services import apex_signal_history as store
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    day = date(2026,11,30)
    e = engine()
    e.on_signal = lambda row: store.record("scope-a", day, row)
    now = feed(e)
    original = e.snapshot(now, True)["signals"][0]
    sid = original["signal_id"]
    assert store.record("scope-a", day, original) == sid
    assert store.read("scope-a", day)[1] == 1
    with pytest.raises(ValueError, match="Signal identity"):
        store.record("scope-a", day, {**original, "entry": "99"})
    with pytest.raises(ValueError, match="Signal identity"):
        store.record("scope-a", day, {**original, "signal_id": "wrong"})
    assert store.read("scope-a", day)[1] == 1
    assert store.read("scope-b", day) == ([], 0)
    assert store.record("scope-b", day, original) == sid
    assert store.read("scope-b", day)[1] == 1
    assert store.read("scope-a", day)[1] == 1
