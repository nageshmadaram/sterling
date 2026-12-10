import asyncio
from types import SimpleNamespace
from app.core.auth import UserContext
from app.services import stepup_paper_history as h,stepup_signals


def test_cross_account_report_is_never_read(monkeypatch):
    monkeypatch.setattr(stepup_signals,"_connection_reason",lambda _: (SimpleNamespace(id="a"),None))
    def forbidden(*args):
        raise AssertionError("cross-account file read")
    monkeypatch.setattr(h,"load_report",forbidden)
    r=asyncio.run(h.get_history(UserContext(user_id="alice"),"2020-01-02","b"))
    assert r["reason"]=="ACCOUNT_CHANGED" and r["report"] is None


def test_switch_during_load_discards_report(monkeypatch):
    calls=iter([(SimpleNamespace(id="a"),None),(SimpleNamespace(id="b"),None)])
    monkeypatch.setattr(stepup_signals,"_connection_reason",lambda _:next(calls))
    monkeypatch.setattr(h,"load_report",lambda *args:{"account_scope":"private"})
    r=asyncio.run(h.get_history(UserContext(user_id="alice"),"2020-01-02","a"))
    assert r["reason"]=="ACCOUNT_CHANGED" and r["report"] is None
