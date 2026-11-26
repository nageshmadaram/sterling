from datetime import date
from decimal import Decimal as D
import pytest

from app.engines.pointguard.journal import Journal
from app.engines.pointguard.validation import Trial, summarize, holdout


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
