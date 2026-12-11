import pytest
from scripts.stepup_next_utilization import stagnation_reason,cash_rank


def test_stagnation_requires_age_weak_progress_and_nonpositive_net():
    assert stagnation_reason(1799,.1,.1,-10) is None
    assert stagnation_reason(1800,.1,.1,-10)=="stagnant_no_progress"
    assert stagnation_reason(1800,.5,.1,-10) is None
    assert stagnation_reason(1800,.1,.5,-10) is None
    assert stagnation_reason(1800,.1,.1,1) is None


def test_rotation_requires_observed_alternative():
    assert stagnation_reason(3599,.1,.1,-10,rotation=True,alternative_rr=3) is None
    assert stagnation_reason(3600,.1,.1,-10,rotation=True) is None
    assert stagnation_reason(3600,.1,.1,-10,rotation=True,alternative_rr=1.9) is None
    assert stagnation_reason(3600,.1,.1,-10,rotation=True,alternative_rr=2)=="stagnant_with_alternative"


def test_affordability_and_bounded_rank():
    assert cash_rank(2,20001,20000) is None
    assert cash_rank(2,10000,20000)>cash_rank(2,20000,20000)
    assert cash_rank(2,20000,20000)==1
    with pytest.raises(ValueError):
        cash_rank(2,0,20000)
