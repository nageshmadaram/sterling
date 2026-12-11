from datetime import date
from scripts.stepup_next_reference_comparator import PairedReferenceSession, NAME


def test_no_source_baseline_means_no_admissible_entries():
    s=PairedReferenceSession(date(2026,12,10),{},20000,25,lambda _:None)
    from scripts.evaluate_stepup_standalone import clock
    rows=s.rows(clock("2026-12-10T09:20:00+05:30"))
    assert rows and not any(r["data_eligible"] for r in rows.values())
    assert s.finish(0)["result"]["evaluation_status"]=="NO_CLOSED_TRADES"


def test_reference_policy_uses_initial_control_not_next_quality_gate():
    s=PairedReferenceSession(date(2026,12,10),{},20000,25,lambda _:None)
    row={"symbol":"INFY","data_eligible":True,"trigger_time":"09:20:00",
         "transitions":1,"status":"WATCH","direction":"BUY","entry":100,
         "ltp":115,"stop":95,"target":120,"reward_risk":.25}
    assert s.policy.eligible(row)
