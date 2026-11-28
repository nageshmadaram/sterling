from datetime import date
from decimal import Decimal as D
import pytest

from app.engines.apex.journal import Journal
from app.engines.apex.validation import Trial, summarize, holdout


def config(day="2026-11-27"):
    return {"settings":{"session_date":day}}


def test_daily_budget_survives_restart(tmp_path):
    p = tmp_path/"apex.sqlite"
    j = Journal(p)
    run = j.create_run("u","a",config())
    j.close(run,"u","a")
    j = Journal(p)
    with pytest.raises(ValueError):
        j.create_run("u","a",config())
    assert j.create_run("u","a",config("2026-11-30"))


def test_recovery_is_scoped_and_not_a_success(tmp_path):
    j = Journal(tmp_path/"apex.sqlite")
    a = j.create_run("u","a",config())
    b = j.create_run("v","b",config())
    assert j.recover_interrupted("u","a") == [a]
    assert j.report(a,"u","a")["state"] == "INTERRUPTED"
    assert j.report(b,"v","b")["state"] == "OPEN"
    with pytest.raises(ValueError):
        j.report(a,"v","b")


def test_unresolved_and_nonfill_stay_in_denominator():
    day = date(2026,11,27)
    rows = [Trial(day,"a","CLOSED",D("1.1"),D("900")),
            Trial(day,"b","NO_FILL"),Trial(day,"c","UNRESOLVED")]
    r = summarize(rows)
    assert r["signals"] == 3
    assert D(r["point_capture_lower"]) == D(1)/3
    assert D(r["point_capture_upper"]) == D(2)/3
    assert r["observed_net_per_signal_inr"] is None
    assert not r["live_eligible"]


def test_holdout_is_separated_by_session():
    a = Trial(date(2026,11,26),"x","CLOSED",D("2"),D("1900"))
    b = Trial(date(2026,11,27),"x","CLOSED",D("-1"),D("-1100"))
    r = holdout([a,b],first_test_day=b.session)
    assert r["development"]["net_observed_inr"] == "1900"
    assert r["holdout"]["net_observed_inr"] == "-1100"
    with pytest.raises(ValueError):
        summarize([a,a])


def test_full_journal_evidence_counts_unmatched_signals(tmp_path):
    j = Journal(tmp_path/"apex.sqlite")
    run = j.create_run("u","a",config())
    for seq in (1,2):
        j.event(run,"u","a",str(seq),{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":seq})
    j.event(run,"u","a","3",{"kind":"PAPER_RESULT","token":100,"signal_sequence":1,
                                "status":"CLOSED","gross_points":"1.2","net_inr":"1100"})
    e = j.report(run,"u","a",limit=1)["evidence"]
    assert e["signals"] == 2
    assert e["unresolved"] == 1
    assert e["one_point_closed"] == 1
    assert e["observed_net_per_signal_inr"] is None


def test_legacy_unknown_nonfills_do_not_inflate_economic_evidence(tmp_path):
    j = Journal(tmp_path/"legacy.sqlite")
    run = j.create_run("u","a",config())
    for seq, reason in ((1,"stream_discontinuity"),(2,"entry_rejected"),(3,None)):
        j.event(run,"u","a",f"s{seq}",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":seq})
        j.event(run,"u","a",f"r{seq}",{"kind":"PAPER_RESULT","token":100,
            "signal_sequence":seq,"status":"NO_FILL","reason":reason})
    result = j.economic_evidence(run,"u","a")
    assert result["unresolved"] == 2
    assert result["no_fill"] == 1
    assert result["observed_net_per_signal_inr"] is None


@pytest.mark.parametrize("result", [None, {"status":"UNRESOLVED","reason":"worker_stopped"},
    {"status":"NO_FILL","reason":"stream_discontinuity"}])
def test_closed_unresolved_exposure_blocks_next_session(tmp_path,result):
    j = Journal(tmp_path/"exposure.sqlite")
    run = j.create_run("u","a",config())
    j.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    if result is not None:
        j.event(run,"u","a","r",{"kind":"PAPER_RESULT","token":100,
                                "signal_sequence":1,**result})
    j.close(run,"u","a")
    with pytest.raises(ValueError,match="Unresolved Apex exposure"):
        j.create_run("u","a",config("2026-11-30"))
    assert j.create_run("u","b",config("2026-11-30"))


@pytest.mark.parametrize("state",["OPEN","FAILED","INTERRUPTED"])
def test_nonclosed_prior_run_blocks_next_session(tmp_path,state):
    j = Journal(tmp_path/"prior.sqlite")
    run = j.create_run("u","a",config())
    if state != "OPEN":
        j.close(run,"u","a",state)
    with pytest.raises(ValueError,match="operator reconciliation"):
        j.create_run("u","a",config("2026-11-30"))


def test_confirmed_nonfill_allows_next_session(tmp_path):
    j = Journal(tmp_path/"resolved.sqlite")
    run = j.create_run("u","a",config())
    j.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    j.event(run,"u","a","r",{"kind":"PAPER_RESULT","token":100,
                            "signal_sequence":1,"status":"NO_FILL","reason":"entry_rejected"})
    j.close(run,"u","a")
    assert j.create_run("u","a",config("2026-11-30"))


def test_paper_abandonment_keeps_unknown_outcomes_and_fences_experiment(tmp_path):
    j = Journal(tmp_path/"abandon.sqlite")
    cfg = dict(config(),research_experiment_id="old")
    run = j.create_run("u","a",cfg)
    j.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    j.close(run,"u","a")
    review = j.inspect_abandonment(run,"u","a")
    assert review["evidence"]["unresolved"] == 1
    kwargs = dict(expected_digest=review["digest"],next_experiment="new",
                  reason="Discard incomplete paper experiment")
    with pytest.raises(ValueError):
        j.abandon_paper_run(run,"wrong","a",**kwargs)
    with pytest.raises(ValueError,match="digest mismatch"):
        j.abandon_paper_run(run,"u","a",**dict(kwargs,expected_digest="wrong"))
    j.abandon_paper_run(run,"u","a",**kwargs)
    j.abandon_paper_run(run,"u","a",**kwargs)
    assert j.report(run,"u","a")["evidence"] == review["evidence"]
    assert j.report(run,"u","a")["paper_abandonment"]["next_experiment"] == "new"
    with pytest.raises(ValueError,match="immutable"):
        j.abandon_paper_run(run,"u","a",**dict(kwargs,reason="Another discard reason"))
    with pytest.raises(ValueError):
        j.create_run("u","a",dict(config("2026-11-30"),research_experiment_id="old"))
    with pytest.raises(ValueError,match="successor"):
        j.create_run("u","a",dict(config("2026-11-30"),research_experiment_id="other"))
    next_run = j.create_run("u","a",dict(config("2026-11-30"),research_experiment_id="new"))
    j.close(next_run,"u","a")
    assert j.create_run("u","a",dict(config("2026-12-01"),research_experiment_id="new"))


def test_open_and_resolved_runs_cannot_be_abandoned(tmp_path):
    j = Journal(tmp_path/"open.sqlite")
    run = j.create_run("u","a",config())
    with pytest.raises(ValueError,match="open run"):
        j.inspect_abandonment(run,"u","a")
    j.close(run,"u","a")
    review = j.inspect_abandonment(run,"u","a")
    with pytest.raises(ValueError,match="Resolved run"):
        j.abandon_paper_run(run,"u","a",expected_digest=review["digest"],
                           next_experiment="new",reason="Discard incomplete paper experiment")


def test_abandonment_digest_remains_binding_even_if_old_run_appears_resolved(tmp_path):
    j = Journal(tmp_path/"tamper.sqlite")
    run = j.create_run("u","a",dict(config(),research_experiment_id="old"))
    j.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    j.close(run,"u","a")
    review = j.inspect_abandonment(run,"u","a")
    j.abandon_paper_run(run,"u","a",expected_digest=review["digest"],
                       next_experiment="new",reason="Discard incomplete paper experiment")
    # Simulate an out-of-band database modification, not a supported operation.
    with j.connect() as db:
        db.execute("DELETE FROM events WHERE run=? AND event_id='s'",(run,))
    assert j.economic_evidence(run,"u","a")["unresolved"] == 0
    with pytest.raises(ValueError,match="Invalid paper abandonment evidence"):
        j.create_run("u","a",dict(config("2026-11-30"),research_experiment_id="new"))


def capital_config(day,experiment="capital"):
    return dict(config(day),research_experiment_id=experiment,capital_carry_protocol=1,
                capital_inr="10000",daily_loss_limit_inr="8000")


def finish_with_net(j,run,net):
    j.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    j.event(run,"u","a","r",{"kind":"PAPER_RESULT","token":100,"signal_sequence":1,
                            "status":"CLOSED","gross_points":str(D(net)/1000),"net_inr":net})
    j.close(run,"u","a")


def test_capital_carry_is_persisted_and_gains_do_not_compound(tmp_path):
    path = tmp_path/"carry.sqlite"
    j = Journal(path)
    a = j.create_run("u","a",capital_config("2026-11-23"))
    finish_with_net(j,a,"-3000")
    j = Journal(path)
    b = j.create_run("u","a",capital_config("2026-11-24"))
    assert j.session_capital(b,"u","a") == {
        "initial_inr":"10000","prior_net_inr":"-3000","opening_inr":"7000",
        "daily_loss_limit_inr":"7000","prior_sessions":1}
    finish_with_net(j,b,"5000")
    c = j.create_run("u","a",capital_config("2026-11-25"))
    assert j.report(c,"u","a")["session_capital"]["opening_inr"] == "10000"
    assert j.session_capital(c,"u","a")["prior_net_inr"] == "2000"
    with pytest.raises(ValueError):
        j.session_capital(c,"other","a")


def test_exhaustion_and_reverse_session_block_new_run(tmp_path):
    j = Journal(tmp_path/"exhaustion.sqlite")
    a = j.create_run("u","a",capital_config("2026-11-24"))
    finish_with_net(j,a,"-10000")
    with pytest.raises(ValueError,match="chronologically"):
        j.create_run("u","a",capital_config("2026-11-23"))
    with pytest.raises(ValueError,match="capital exhausted"):
        j.create_run("u","a",capital_config("2026-11-25"))
    b = j.create_run("u","a",capital_config("2026-11-25","separate"))
    assert j.session_capital(b,"u","a")["opening_inr"] == "10000"


def test_operator_cannot_supply_opening_capital(tmp_path):
    j = Journal(tmp_path/"injection.sqlite")
    cfg = capital_config("2026-11-24")
    with pytest.raises(ValueError,match="journal-derived"):
        j.create_run("u","a",dict(cfg,session_capital_evidence={}))
    cfg.pop("research_experiment_id")
    with pytest.raises(ValueError,match="declared experiment"):
        j.create_run("u","a",cfg)


def test_report_last_signal_uses_persisted_frame_and_not_latest_decision(tmp_path):
    journal = Journal(tmp_path/"signal-time.sqlite")
    run = journal.create_run("u","a",config())
    with journal.connect() as db:
        db.executemany("INSERT INTO frames(run,seq,epoch,receipt,unix,tick) VALUES(?,?,?,?,?,?)",
                       [(run,1,1,100,1795756500000,"{}"),(run,2,1,200,1795756501000,"{}")])
    journal.event(run,"u","a","s",{"kind":"PAPER_SIGNAL","token":100,"signal_sequence":1})
    journal.event(run,"u","a","r",{"kind":"PAPER_RESULT","token":100,"signal_sequence":1,
                                  "status":"NO_FILL","reason":"entry_rejected"})
    report = journal.report(run,"u","a",limit=1)
    assert report["session_date"] == "2026-11-27"
    assert report["last_signal_frame_ms"] == 1795756500000
    assert report["evidence"]["signals"] == 1


def test_read_only_journal_never_initializes_missing_database(tmp_path):
    import sqlite3
    from contextlib import closing
    from app.engines.apex.journal import ReadOnlyJournal
    missing = tmp_path/"missing.sqlite"
    with pytest.raises(FileNotFoundError):
        ReadOnlyJournal(missing)
    assert not missing.exists()
    path = tmp_path/"evidence.sqlite"
    journal = Journal(path)
    run = journal.create_run("u","a",config())
    reader = ReadOnlyJournal(path)
    assert reader.report(run,"u","a")["evidence"]["signals"] == 0
    with closing(reader.connect()) as db, pytest.raises(sqlite3.OperationalError):
        db.execute("DELETE FROM runs")
    assert journal.report(run,"u","a")["state"] == "OPEN"
