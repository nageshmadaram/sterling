from app.engines.pcr.matched_retention import FEATURES, comparisons
import pytest

def window(full, omitted, status="completed", net=3):
    return {"status":"eligible","arms":{"combined_continuation":full,**{"without_"+k:omitted for k in FEATURES}},
            "outcomes":{"base":{"status":status,"net_pnl":net}}}

def test_retention_denominator_and_censored_outcomes():
    rows=[window(True,True),window(False,True,net=-5),window(False,True,"missed",None),
          window(False,True,"censored",None),window(False,False),{"status":"rejected"}]
    for r in comparisons(rows,"base").values():
        assert r=={"full_candidates":1,"omitted_candidates":4,"additional_candidates":3,
                   "candidate_retention":.25,"additional_completed":1,"additional_missed":1,
                   "additional_censored":1,"additional_completed_net":-5}

def test_zero_denominator_is_unknown():
    assert all(r["candidate_retention"] is None for r in comparisons([],"base").values())

def test_impossible_subset_fails_closed():
    with pytest.raises(ValueError):
        comparisons([window(True,False)],"base")

def test_invalid_completed_net_rejected():
    with pytest.raises(ValueError):
        comparisons([window(False,True,net=float("inf"))],"base")
