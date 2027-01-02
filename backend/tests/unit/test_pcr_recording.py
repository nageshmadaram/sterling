"""Recorder and bounded archived inspection contracts; all broker authority is a double."""
from dataclasses import replace
from types import SimpleNamespace
import time
import pytest

from app.services import db, pcr_recording as rec, pcr_stream_archive as archive
from app.services import pcr_opportunity_scan as scanner, research_workspace as store
from app.services.exchanges.kite import ticker_manager as manager
from app.engines.pcr import passive_stream as tap
from app.engines.pcr.scalp_research import Contract, Rules

T=1794889800000
C=Contract("kite","a","NFO","AXISBANK","TESTCE",123,"2026-11-26","call",1200,.05,"stock_option")
D=replace(C,token=124,symbol="TESTPE",side="put")
G=rec.Grant("u","a","fixture-permission",T+60000,True,True,True,(C,D),(("AXISBANK",456),))
R=Rules(1,120,1,20000,13.5,.5,1000,3000,1000,2000,.4,.1,1,3000,"fixed_target",1,1,True)


@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"recording.db"))
    monkeypatch.setattr(db,"_available",True)
    monkeypatch.setattr(tap,"_taps",{})
    ticker=SimpleNamespace(is_active=True,connected=True,status=lambda:{"subscribed":[123,124,456]})
    monkeypatch.setattr(manager,"_tickers",{"u":ticker})
    monkeypatch.setattr(manager,"_ticker_accounts",{"u":"a"})
    monkeypatch.setattr(manager,"_lifecycle_locks",{})
    account=SimpleNamespace(id="a",connected=True,is_paper=False)
    monkeypatch.setattr(manager._accounts,"get_active",lambda uid:account if uid=="u" else None)
    monkeypatch.setattr(manager._accounts,"get",lambda uid,aid:account if (uid,aid)==("u","a") else None)
    yield
    tap.clear()


def push(bids=(10,10.5,11.5)):
    for i,bid in enumerate(bids):
        t=T+i*1000
        def level(p):
            return {"price":p,"quantity":1200,"orders":1}
        tap.push("u","a",[
            {"instrument_token":456,"mode":"full","tradable":True,"exchange_timestamp":t//1000,"last_price":100+i},
            {"instrument_token":123,"mode":"full","tradable":True,"exchange_timestamp":t//1000,"last_price":bid,
             "depth":{"buy":[level(bid)],"sell":[level(round(bid+.1,2))]}}],
            received_ms=time.monotonic_ns()//1000000,unix_ms=t+100)


@pytest.mark.parametrize("grant",[
    None,replace(G,extended_allowed=False),replace(G,retention_allowed=False),
    replace(G,storage_allowed=False),replace(G,account="b"),
    replace(G,valid_until_ms=T-1),replace(G,contracts=(replace(C,account="b"),)),
    replace(G,stock_tokens=(("OTHER",456),)),
])
def test_authorization_is_fail_closed(grant):
    with pytest.raises(store.ResearchError):
        rec.validate_grant(grant,"u","a",T)
    assert not tap._taps


@pytest.mark.asyncio
async def test_bounded_recording_persists_and_scans_all_enrolled_contracts(monkeypatch):
    clock=[T]
    calls=[0]
    monkeypatch.setattr(rec,"now_ms",lambda:clock[0])
    monkeypatch.setattr(rec,"monotonic_ms",lambda:clock[0]-T)
    async def authorize(owner,account):
        assert (owner,account)==("u","a")
        calls[0]+=1
        if calls[0]==2:
            push()
            clock[0]=T+3000
        return G
    out=await rec.record("u","a",authorize=authorize,duration_ms=3000,flush_interval_ms=100)
    assert out["state"]=="stopped"
    cid=out["capture_id"]
    assert len(archive.read_capture("u","a",cid))==6
    assert not tap._taps
    async def allow(*args):
        return True
    result=await scanner.scan("u","a",cid,authorize_read=allow,rules_by_token={123:R,124:R},
                              session_allowed=lambda t,e:True)
    assert result["enrolled"]==2 and result["candidate_count"]==1,result
    assert result["wait_count"]==1 and result["market_wide"] is False
    assert all(r["qualified"] is False for r in result["rows"])
    assert result["rows"][1]["reason"]=="Insufficient aligned option observations"
    with pytest.raises(store.ResearchError):
        await scanner.scan("u","b",cid,authorize_read=allow,rules_by_token={},session_allowed=lambda t,e:True)
    async def deny(*args):
        return False
    with pytest.raises(store.ResearchError):
        await scanner.scan("u","a",cid,authorize_read=deny,rules_by_token={},session_allowed=lambda t,e:True)


@pytest.mark.asyncio
async def test_revocation_stops_without_flushing_new_unapproved_data(monkeypatch):
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    calls=[0]
    async def authorize(*args):
        calls[0]+=1
        if calls[0]==2:
            push()
            return replace(G,retention_allowed=False)
        return G
    with pytest.raises(store.ResearchError):
        await rec.record("u","a",authorize=authorize,duration_ms=3000,flush_interval_ms=100)
    binding=tap.binding("u","a")
    assert binding.invalidated and binding.capture.status()["buffered"]==6
    assert rec.session("u","a",binding.identity)["state"]=="interrupted"
    assert archive.read_capture("u","a",binding.identity)==[]


def test_recovery_requires_exclusive_writer_and_never_resumes(monkeypatch):
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    rec._open(G,"a"*32,T+1000)
    with pytest.raises(store.ResearchError):
        rec.recover_expired("u","a")
    assert rec.recover_expired("u","a",exclusive_writer_verified=True)==0
    monkeypatch.setattr(rec,"now_ms",lambda:T+62000)
    assert rec.recover_expired("u","a",exclusive_writer_verified=True)==1
    assert rec.session("u","a","a"*32)["state"]=="interrupted"
    assert not tap._taps


def test_complete_capture_read_refuses_truncation_and_gap():
    cid=tap.start("u","a",[123,456],[123,456],connected=True)["capture_id"]
    push()
    _,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    assert len(archive.read_capture("u","a",cid))==6
    with pytest.raises(store.ResearchError):
        archive.read_capture("u","a",cid,max_frames=5)
    archive.persist("u","a","b"*32,frames[2:])
    with pytest.raises(store.ResearchError):
        archive.read_capture("u","a","b"*32)


@pytest.mark.asyncio
async def test_scalp_publication_all_enrolled_replay_dedup_and_atomic_quota(monkeypatch):
    from app.services import pcr_opportunity_ledger as ledger
    cid=tap.start("u","a",[123,124,456],[123,124,456],connected=True)["capture_id"]
    rec._open(G,cid,T+60000)
    push((10,10.5,11.5,11.5,13.5))
    _,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    rec._finish("u","a",cid,"stopped","fixture")
    async def allow(*args):
        return True
    async def deny(*args):
        return False
    args=dict(authorize_read=allow,authorize_publish=allow,rules_by_token={123:R,124:R},
              session_allowed=lambda t,e:True)
    async def publish(**kwargs):
        return await scanner.evaluate_and_publish("u","a",cid,**{**args,**kwargs})
    with pytest.raises(store.ResearchError,match="permissions"):
        await publish(authorize_publish=deny)
    assert ledger.index("u","a")["rows"]==[]
    monkeypatch.setattr(ledger,"MAX_ROWS",1)
    with pytest.raises(store.ResearchError,match="quota"):
        await publish()
    assert ledger.index("u","a")["rows"]==[]
    monkeypatch.setattr(ledger,"MAX_ROWS",256)
    result=await publish()
    assert result["enrolled"]==2 and len(result["saved"])==2
    a,b=result["saved"]
    assert a["instrument_class"]=="stock" and a["strategy"]=="Scalp"
    assert a["reply"]["result"]["replay"]["net_points"]==1.8
    assert a["reply"]["result"]["replay"]["net_pnl"]==2160
    assert a["reply"]["result"]["actual_net_pnl"] is None
    assert b["status"]=="wait" and b["reply"]["result"]["replay"] is None
    assert b["reply"]["result"]["reason"]=="Insufficient aligned option observations"
    assert await publish()==result
    idx=ledger.index("u","a")
    assert len(idx["rows"])==2 and idx["connected_strategies"]==["Intraday","Scalp","BTST","Expiry","Dual"]
    assert not idx["market_wide"] and idx["qualified_count"]==0
    assert all(row["request"]["capture_digest"]==a["reply"]["request"]["capture_digest"] for row in idx["rows"])
    assert ledger.index("other","a")["rows"]==[]
    calls=[0]
    async def revoked(*args):
        calls[0]+=1
        return calls[0]==1
    with pytest.raises(store.ResearchError,match="changed"):
        await publish(authorize_publish=revoked)
    assert ledger.index("u","a")==idx


@pytest.mark.asyncio
async def test_transient_scalp_is_exact_stream_only_and_never_persists(monkeypatch):
    import json
    from app.services import pcr_transient_scalp as scalp
    g={"owner":"u","account":"a","evidence_id":"test","valid_until_ms":T+60000,
       "extended_allowed":True,"transient_allowed":True}
    monkeypatch.setenv(scalp.GRANT_ENV,json.dumps([g]))
    monkeypatch.setattr(scalp,"now_ms",lambda:T+5000)
    async def receive(delay):
        assert delay==5
        assert tap.binding("u","a").transient
        with pytest.raises(ValueError,match="cannot be persisted"):
            await manager.flush_pcr_capture("u","a")
        with pytest.raises(ValueError,match="identity-fenced"):
            await manager.stop_pcr_capture("u","a")
        push((10,10.5,11.5,11.5,13.5))
    monkeypatch.setattr(scalp.asyncio,"sleep",receive)
    result=await scalp.capture("u","a",C,456,100,rules=R,duration_ms=5000,
                               session_allowed=lambda *a:True,grant=g)
    assert result["status"]=="candidate",result
    assert result["replay"]["net_points"]==1.8
    assert result["replay"]["net_pnl"]==2160
    assert result["actual_net_pnl"] is None and not result["qualified"]
    assert result["new_subscriptions"]==0 and result["retention"]=="transient_memory_only"
    assert archive.read_capture("u","a",result["capture_id"])==[]
    assert not tap._taps


@pytest.mark.asyncio
async def test_transient_capture_revocation_disconnection_and_cancel_clean_only_own_tap(monkeypatch):
    import json
    from app.services import pcr_transient_scalp as scalp
    g={"owner":"u","account":"a","evidence_id":"test","valid_until_ms":T+60000,
       "extended_allowed":True,"transient_allowed":True}
    monkeypatch.setenv(scalp.GRANT_ENV,json.dumps([g]))
    monkeypatch.setattr(scalp,"now_ms",lambda:T)
    async def revoke(delay):
        push()
        monkeypatch.delenv(scalp.GRANT_ENV)
    args=dict(rules=R,duration_ms=3000,session_allowed=lambda *a:True,grant=g)
    monkeypatch.setattr(scalp.asyncio,"sleep",revoke)
    with pytest.raises(store.ResearchError,match="grant"):
        await scalp.capture("u","a",C,456,100,**args)
    assert not tap._taps
    monkeypatch.setenv(scalp.GRANT_ENV,json.dumps([g]))
    async def disconnected(delay):
        push()
        tap.transition("u","a",False)
        tap.transition("u","a",True)
    monkeypatch.setattr(scalp.asyncio,"sleep",disconnected)
    with pytest.raises(store.ResearchError,match="continuity"):
        await scalp.capture("u","a",C,456,100,**args)
    assert not tap._taps
    async def cancelled(delay):
        raise scalp.asyncio.CancelledError()
    monkeypatch.setattr(scalp.asyncio,"sleep",cancelled)
    with pytest.raises(scalp.asyncio.CancelledError):
        await scalp.capture("u","a",C,456,100,**args)
    assert not tap._taps
    existing=tap.start("u","a",[123,456],[123,456],connected=True)
    with pytest.raises(store.ResearchError):
        await scalp.capture("u","a",C,456,100,**args)
    assert tap.binding("u","a").identity==existing["capture_id"]


def test_transient_grant_scope_expiry_and_explicit_authority(monkeypatch):
    import json
    from app.services import pcr_transient_scalp as scalp
    g={"owner":"u","account":"a","evidence_id":"test","valid_until_ms":T+60000,
       "extended_allowed":True,"transient_allowed":True}
    monkeypatch.setenv(scalp.GRANT_ENV,json.dumps([g]))
    assert scalp.permission("u","a",T)==g
    for owner,account,until in [("other","a",T),("u","other",T),("u","a",T+60001)]:
        with pytest.raises(store.ResearchError):scalp.permission(owner,account,until)
    for entries in ([g,g],[{**g,"extended_allowed":False}],[{**g,"transient_allowed":False}],[]):
        monkeypatch.setenv(scalp.GRANT_ENV,json.dumps(entries))
        with pytest.raises(store.ResearchError):scalp.permission("u","a",T)


@pytest.mark.asyncio
async def test_transient_enrollment_uses_exact_broker_master_identity():
    from app.services import pcr_transient_scalp as scalp
    cash={"tradingsymbol":"AXISBANK","exchange":"NSE","segment":"NSE","instrument_type":"EQ","instrument_token":456}
    option={"tradingsymbol":"TESTCE","name":"AXISBANK","exchange":"NFO","segment":"NFO-OPT","instrument_type":"CE",
            "instrument_token":123,"expiry":C.expiry,"lot_size":1200,"tick_size":.05,"strike":100}
    async def master(venue):
        return [cash] if venue=="NSE" else [option]
    client=SimpleNamespace(get_apex_instrument_master=master)
    assert await scalp.enroll(client,"a","AXISBANK",C.expiry,C.symbol)==(C,456,100)
    with pytest.raises(scalp.EconomicsError):await scalp.enroll(client,"a","NIFTY",C.expiry,C.symbol)
    with pytest.raises(scalp.EconomicsError):await scalp.enroll(client,"a","AXISBANK","2026-12-31",C.symbol)


def stream_grant(tmp_path,monkeypatch,**overrides):
    import json
    from dataclasses import asdict
    from app.services import pcr_stream_pipeline as pipeline
    g={"owner":"u","account":"a","evidence_id":G.evidence_id,"valid_until_ms":G.valid_until_ms,
       "extended_allowed":True,"retention_allowed":True,"publish_allowed":True,
       "storage_root":str(tmp_path),"min_free_bytes":2**30,"max_db_bytes":2**30,
       "duration_ms":5000,"contracts":[{"underlying":c.underlying,"expiry":c.expiry,
                                        "symbol":c.symbol,"rules":asdict(R)} for c in (C,D)]}
    g.update(overrides)
    monkeypatch.setenv(pipeline.ENV,json.dumps([g]))
    return g


def test_durable_stream_requires_exact_publication_and_retention_grant(monkeypatch,tmp_path):
    from app.services import pcr_stream_pipeline as pipeline
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    monkeypatch.delenv(pipeline.ENV,raising=False)
    with pytest.raises(store.ResearchError):pipeline.permission("u","a")
    g=stream_grant(tmp_path,monkeypatch)
    assert pipeline.permission("u","a")==g
    with pytest.raises(store.ResearchError):pipeline.permission("other","a")
    for bad in ({"retention_allowed":False},{"publish_allowed":False},{"min_free_bytes":0},
                {"contracts":[g["contracts"][0]]*2},{"valid_until_ms":T}):
        stream_grant(tmp_path,monkeypatch,**bad)
        with pytest.raises(store.ResearchError):pipeline.permission("u","a")


@pytest.mark.asyncio
async def test_durable_stream_capture_evaluates_and_saves_every_enrolled_contract(monkeypatch,tmp_path):
    from app.services import pcr_stream_pipeline as pipeline, pcr_opportunity_ledger as ledger
    clock=[T]
    monkeypatch.setattr(rec,"now_ms",lambda:clock[0])
    monkeypatch.setattr(rec,"monotonic_ms",lambda:clock[0]-T)
    monkeypatch.setattr(pipeline.storage,"_storage",lambda *a:None)
    g=stream_grant(tmp_path,monkeypatch)
    cash={"tradingsymbol":"AXISBANK","exchange":"NSE","segment":"NSE","instrument_type":"EQ","instrument_token":456}
    options=[{"tradingsymbol":c.symbol,"name":c.underlying,"exchange":"NFO","segment":"NFO-OPT",
              "instrument_type":"CE" if c.side=="call" else "PE","instrument_token":c.token,
              "expiry":c.expiry,"lot_size":c.lot_size,"tick_size":c.tick_size,"strike":100} for c in (C,D)]
    calls=[]
    async def master(venue):
        calls.append(venue)
        return [cash] if venue=="NSE" else options
    grant,rules=await pipeline.enroll(SimpleNamespace(get_apex_instrument_master=master),g)
    assert grant==G and rules=={123:R,124:R} and calls==["NSE","NFO"]
    async def check():
        # Preflight also checks authority before ingress exists. Feed the
        # fixture only after the capture starts, independent of call count.
        if "u" in tap._taps and clock[0]==T:
            push((10,10.5,11.5,11.5,13.5))
            clock[0]=T+5000
    out=await pipeline.run("u","a",g,grant,rules,check=check,write_check=lambda conn:None,
                           session_allowed=lambda *a:True)
    assert out["state"]=="completed" and out["saved"]==out["enrolled"]==2
    assert {r["status"] for r in out["results"]}=={"candidate","wait"}
    assert not out["qualified"] and not out["live_entry_authorized"] and out["new_subscriptions"]==0
    assert not tap._taps
    assert len(archive.read_capture("u","a",out["capture_id"]))==10
    assert len(ledger.index("u","a")["rows"])==2
    assert ledger.index("u","b")["rows"]==[]


@pytest.mark.asyncio
async def test_subscription_loss_at_deadline_cannot_publish_normal_capture(monkeypatch):
    clock=[T]
    calls=[0]
    monkeypatch.setattr(rec,"now_ms",lambda:clock[0])
    monkeypatch.setattr(rec,"monotonic_ms",lambda:clock[0]-T)
    async def authorize(*a):
        calls[0]+=1
        if calls[0]==2:
            push()
            tap.subscription_removed("u",[123])
            clock[0]=T+3000
        return G
    with pytest.raises(store.ResearchError,match="continuity"):
        await rec.record("u","a",authorize=authorize,duration_ms=3000,flush_interval_ms=100)
    t=tap.binding("u","a")
    assert t.invalidation_reason=="external"
    assert rec.session("u","a",t.identity)["state"]=="interrupted"
    assert archive.read_capture("u","a",t.identity)==[]


def test_stream_persist_transaction_guard_refuses_write():
    cid=tap.start("u","a",[123,456],[123,456],connected=True)["capture_id"]
    push()
    _,frames=tap.stage("u","a")
    def deny(conn):
        raise store.ResearchError("revoked inside transaction")
    with pytest.raises(store.ResearchError,match="revoked"):
        archive.persist("u","a",cid,frames,guard=deny)
    assert archive.read_capture("u","a",cid)==[]
    assert tap.binding("u","a").pending is frames


def test_pcr_active_feed_filters_stale_or_non_full_ticks():
    def tick(token,mode,lag):
        return dict(instrument_token=token,mode=mode,tradable=True,exchange_timestamp=T//1000-lag)
    manager._tickers["u"].snapshot=lambda:[tick(123,"full",0),tick(456,"quote",0),tick(124,"full",5)]
    assert manager.pcr_full_tokens("u","a",T)=={123}
    assert not manager.pcr_full_tokens("u","b",T)


@pytest.mark.asyncio
async def test_scheduled_scalp_waits_for_cash_then_freezes_first_three_options(monkeypatch):
    import json
    from app.services import pcr_transient_scalp as scalp
    g=dict(owner="u",account="a",evidence_id="test",valid_until_ms=T+60000,
           extended_allowed=True,transient_allowed=True)
    monkeypatch.setenv(scalp.GRANT_ENV,json.dumps([g]))
    monkeypatch.setattr(scalp,"now_ms",lambda:T+5000)
    async def receive(delay):
        tap.push("u","a",[dict(instrument_token=123,mode="full",tradable=True,
            exchange_timestamp=T//1000,last_price=10)],received_ms=time.monotonic_ns()//1000000,unix_ms=T)
        push((10,10.5,11.5,11.5,13.5))
    monkeypatch.setattr(scalp.asyncio,"sleep",receive)
    result=await scalp.capture("u","a",C,456,100,rules=R,duration_ms=12000,
        session_allowed=lambda *a:True,grant=g,decision_only=True)
    assert result["status"]=="candidate" and result["option_observations"]==3
    assert result["signal"]["callback_ms"]==T+2100 and result["replay"] is None
    assert not tap._taps


@pytest.mark.parametrize("size", [75, 250, 975, 1250, 3000])
def test_scheduled_scalp_tick_boundary(size):
    from app.services.pcr_transient_scalp import scheduled_exit_price
    from app.engines.pcr.execution_economics import entry_cap
    target = max(1., 500 / size)
    for ask in (.05, .15, 1.1, 3.95, 5.25):
        terms = dict(exit_scenario=scheduled_exit_price(ask, target, 100, size),
                     target_points=target, round_trip_cost=100, size=size, tick_size=.05)
        assert float(entry_cap(**terms, loss_budget=25000)) == ask
        assert float(entry_cap(**terms, loss_budget=ask * size + 99)) < ask


def test_scalp_stale_startup_only():
    from app.services.pcr_transient_scalp import aligned_start
    def row(token, stamp, receipt):
        return dict(tick=dict(instrument_token=token, exchange_timestamp=stamp),
                    callback_unix_ms=receipt * 1000)
    rows = [row(456, 1, 10), row(123, 10, 10), row(456, 11, 11), row(123, 11, 11),
            row(456, 1, 12), row(123, 12, 12)]
    assert aligned_start(rows, 456, 123, 3000) == rows[2:]
    assert not aligned_start(rows[:2], 456, 123, 3000)


@pytest.mark.asyncio
async def test_exact_archived_scalp_target_and_owner_guard(monkeypatch):
    from app.services import pcr_exact_replay as exact
    monkeypatch.setattr(exact, "allowed", lambda *args: True)
    cid = tap.start("u","a",[123,456],[123,456],connected=True)["capture_id"]
    push((10,10.5,11.5,11.5,14))
    _, frames = tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    trial = exact.Trial("u","a","Scalp",(cid,),dict(contract=C,cash_token=456,rules=R))
    result = await exact.run("u","a",lambda:None,[trial])
    assert result["Scalp"][0]["observed"] == dict(hit="target",hit_ms=T+4000)
    with pytest.raises(PermissionError):
        await exact.run("other","a",lambda:None,[trial])
