from scripts import compare_stepup_unified_php_observations as comparison

DAY="2026-12-14"


def stamp(clock):
    return DAY+"T"+clock+"+05:30"


def ref(clock,side="BUY",label="09:15:05",entry=100):
    return {"response_received":stamp(clock),"complete":True,
            "rows":{"SBIN":{"direction":side,"entry":entry,
                            "stoploss":90 if side=="BUY" else 110,
                            "exit":120 if side=="BUY" else 80,"signal_time":label}}}


def q(clock,key="NSE:SBIN",side="CE"):
    return {"mode":"unified","key":key,"symbol":"SBIN","qualified_at":stamp(clock),
            "watch_side":side,"ltp":105}


def evaluate(monkeypatch,rows,refs):
    # Exercise the causal join independently of the archive schema validator.
    monkeypatch.setattr(comparison,"validate",lambda *a:None)
    doc={"session_date":DAY,"scope":"0"*24,"source_commit":"1"*40,
         "capture_issues":[],"rows":rows}
    result=comparison.compare(doc,refs,{"live_execution":False,"research_only":True,
        "snapshots":len(refs),"complete_snapshots":len(refs),"reason":"SCHEDULED_END"})
    assert result["profitability_comparison"] is None
    assert result["profitability_verified"] is False
    assert result["promotion_eligible"] is False
    return result["counts"]


def test_no_future_reference_or_stale_label(monkeypatch):
    before=ref("09:14:55",label="15:00:00",entry=99)
    after=ref("09:15:10")
    counts=evaluate(monkeypatch,[q("09:15:00"),q("09:15:11"),q("09:15:50")],[before,after])
    assert counts["no_valid_observed_php_transition"]==1
    assert counts["direction_agrees"]==1
    assert counts["no_causal_fresh_reference"]==1


def test_no_premarket_baseline_or_wrong_listing(monkeypatch):
    counts=evaluate(monkeypatch,[q("09:15:11"),q("09:15:11","BSE:SBIN")],[ref("09:15:10")])
    assert counts["reference_preopen_baseline_missing"]==1
    assert counts["outside_php_universe"]==1
