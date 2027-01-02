from datetime import datetime, date
import pytest
from app.services import db, pcr_board_history as history, research_workspace as store

DAY = date(2026,12,31)
T = int(datetime.fromisoformat("2026-12-31T10:00:00+05:30").timestamp()*1000)


@pytest.fixture
def grant(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"history.db"))
    monkeypatch.setattr(db,"_available",True)
    g = {"board_history":dict(retention_allowed=True,publish_allowed=True,storage_root=str(tmp_path),
                              min_free_bytes=1024**3,max_db_bytes=4*1024**3)}
    monkeypatch.setattr(history.board,"permission",lambda *args:g)
    return g


def row(ms,asset="stock"):
    key = "AXISBANK" if asset=="stock" else "NIFTY"
    scope = dict(underlying=key,exchange="NFO",expiry="2027-01-28",mode="continuation")
    return dict(**scope,instrument_class=asset,state="candidate",evaluated_ms=ms,
                card=dict(**scope,symbol=key+"100CE",strike=100,signal_ms=ms,quote_ms=ms-100,
                          side="call",entry_reference=10,max_entry=11,spot=100,ltp=9,
                          raw={"secret":"omitted"},intelligence={"private":"omitted"}))


def save(grant,rows,guard=lambda conn:None):
    return history.save("owner","acct",grant,guard,rows)


def test_day_account_class_search_and_repeated_signal(grant):
    assert history.read("owner","acct",DAY)["stock"]["total"]==0
    rows=[row(T),row(T,"index"),row(T+1),dict(state="wait"),dict(state="incomplete")]
    assert save(grant,rows)==3
    assert save(grant,rows)==0
    assert save(grant,[row(T-86400000)])==1
    result=history.read("owner","acct",DAY)
    assert result["previous_day"]=="2026-12-30"
    assert "previous_day" not in history.read("owner","acct",DAY,symbol="nift")
    assert "previous_day" not in history.read("other","acct",DAY)
    assert result["stock"]["total"]==2 and result["index"]["total"]==1
    assert [r["signal_ms"] for r in result["stock"]["rows"]]==[T+1,T]
    assert history.read("owner","acct",DAY,symbol="nift")["stock"]["total"]==0
    for owner,account in [("other","acct"),("owner","other")]:
        assert history.read(owner,account,DAY)["index"]["total"]==0
    with db.connection() as conn:
        cols={r[1] for r in conn.execute("PRAGMA table_info(pcr_board_signals)")}
        assert cols.isdisjoint({"spot","ltp","depth","raw","intelligence","quote_ms","payload"})


def test_pages_and_ist_date_boundaries(grant):
    start=int(datetime.fromisoformat("2026-12-31T00:00:00+05:30").timestamp()*1000)
    save(grant,[row(start+i) for i in range(-1,43)])
    assert len(history.read("owner","acct",DAY)["stock"]["rows"])==40
    more=history.read("owner","acct",DAY,stock_page=1)["stock"]
    assert more["total"]==43 and [r["signal_ms"] for r in more["rows"]]==[start+2,start+1,start]


def test_revoke_rollback_and_quota(grant,monkeypatch):
    save(grant,[row(T)])
    checks=[]
    def revoked(conn):
        if checks:
            raise store.ResearchError("revoked")
        checks.append(1)
    with pytest.raises(store.ResearchError):
        save(grant,[row(T+1)],revoked)
    with pytest.raises(store.ResearchError):
        save({},[row(T+2)])
    monkeypatch.setattr(history,"ACCOUNT_LIMIT",1)
    with pytest.raises(store.ResearchError):
        save(grant,[row(T+3)])
    assert history.read("owner","acct",DAY)["stock"]["total"]==1


def test_wrong_storage_or_corrupt_candidate_never_produces_partial_archive(grant):
    bad=row(T)
    bad['card']['underlying']='OTHER'
    with pytest.raises(store.ResearchError):
        save(grant,[row(T+1),bad])
    grant['board_history']['max_db_bytes']=1000
    with pytest.raises(store.ResearchUnavailable):
        save(grant,[row(T)])
    assert history.read("owner","acct",DAY)["stock"]["total"]==0


def test_endpoint_denies_wrong_owner_or_simulation(monkeypatch):
    from app.api.v1.endpoints import research_workspace as api
    from types import SimpleNamespace
    monkeypatch.setattr(api.accounts,'get',lambda owner,account:None)
    for view in ('','simulation'):
        with pytest.raises(api.HTTPException) as err:
            api.pcr_board_history(DAY,'foreign','',0,0,SimpleNamespace(user_id='owner',view=view))
        assert err.value.status_code==403


def test_status_remains_readable_while_writer_is_busy(grant):
    import sqlite3
    store.recording_status("owner", "acct")
    conn = sqlite3.connect(db._DB_PATH)
    try:
        conn.execute("BEGIN IMMEDIATE")
        assert not store.recording_status("owner", "acct")["active"]
    finally:
        conn.rollback()
        conn.close()


def test_temporary_failure_rechecks_guard_and_commits_once(grant,monkeypatch):
    calls=[]
    def guard(conn):
        calls.append(1)
        if len(calls)==2:
            raise store.ResearchUnavailable("Temporary failure before commit")
    monkeypatch.setattr(history.time,"sleep",lambda _:None)
    assert save(grant,[row(T)],guard)==1
    assert len(calls)==4
    assert history.read("owner","acct",DAY)["stock"]["total"]==1


def test_retry_refuses_revoked_session(grant,monkeypatch):
    calls=[]
    def guard(conn):
        calls.append(1)
        if len(calls)==1:
            raise store.ResearchUnavailable("Temporary failure")
        raise store.ResearchError("Session changed")
    monkeypatch.setattr(history.time,"sleep",lambda _:None)
    with pytest.raises(store.ResearchError,match="Session changed"):
        save(grant,[row(T)],guard)
    assert len(calls)==2
    assert history.read("owner","acct",DAY)["stock"]["total"]==0


def test_dynamic_first_hit_persists_on_wait(grant):
    r = row(T)
    r["card"]["dynamic_levels"] = dict(stop_reference=8,target_reference=14)
    assert save(grant,[r]) == 1
    def observe(samples):
        return history.save("owner","acct",grant,lambda conn:None,[dict(state="wait")],
                            {("NFO","2027-01-28","AXISBANK100CE"): samples})
    assert observe([(T,7),(T+20,15),(T+10,8)]) == 0
    assert observe([(T+30,16)]) == 0
    saved = history.read("owner","acct",DAY)["stock"]["rows"][0]
    assert (saved["hit"], saved["hit_ms"],saved["target_reference"]) == ("sl",T+10,14)


@pytest.mark.parametrize("price,expected", [(8,"sl"),(14,"target")])
async def test_original_contract_outside_new_strikes(grant,monkeypatch,price,expected):
    from app.services import pcr_hits as hits, pcr_mode_rotation as modes
    from app.services.pcr_provider import Scope,KiteResearchProvider
    # Old board-only installations have no opportunity exits table.
    assert hits.pending("owner","acct",T)==[]
    r=row(T)
    r["card"]["dynamic_levels"]=dict(stop_reference=8,target_reference=14)
    save(grant,[r])
    monkeypatch.setattr(modes.automatic,"now_ms",lambda:T+3000)
    monkeypatch.setattr(modes,"enrollment",lambda *_:())
    calls=[]
    class Client:
        async def get_quote(self,keys):
            calls.append(keys)
            return {k:dict(timestamp="2026-12-31 10:00:02",last_price=price) for k in keys}
    async def check(scope):
        assert scope.account=="acct"
    reader=KiteResearchProvider(Scope("kite","owner","acct"),Client(),check)
    item=dict(row=dict(exchange="NFO"),spot="NSE:AXISBANK",
              selected=[(100,[("CE","AXISBANK100CE",1,100,.05)])])
    async def sample():
        return await hits.observe(reader,"owner","acct",["NFO"],lambda _:None,dict(items=[item]))
    await sample()
    assert not calls
    item["selected"]=[(110,[("CE","AXISBANK110CE",2,100,.05)])]
    assert await sample()==1
    await sample()
    assert calls==[["NFO:AXISBANK100CE"]]
    assert not hits.pending("owner","acct",T+86400000)
    for _ in range(2):
        saved,=history.read("owner","acct",DAY)["stock"]["rows"]
        assert (saved["hit"],saved["hit_ms"])==(expected,T+2000)
