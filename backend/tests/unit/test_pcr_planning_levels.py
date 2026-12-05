from pytest import approx
from app.engines.pcr.execution_economics import planning_levels, EconomicsError
import pytest


def test_net_references_include_cost_and_actual_quantity():
    x=planning_levels(debit=5000,size=100,round_trip_cost=50,target_rupees=250,stop_rupees=200)
    assert x["target_reference"]==53
    assert x["stop_reference"]==48.5
    assert x["reference_only"] and not x["actual_fill"]


@pytest.mark.parametrize("stop,reason", [(None,"not_configured"),(50,"not_a_positive_below_entry_level"),
                                         (5050,"not_a_positive_below_entry_level")])
def test_unavailable_stop_is_explicit(stop,reason):
    x=planning_levels(debit=5000,size=100,round_trip_cost=50,target_rupees=250,stop_rupees=stop)
    assert x["stop_reference"] is None and x["stop_reason"]==reason


def test_overnight_does_not_infer_stop_and_dual_uses_quantity_per_leg():
    x=planning_levels(debit=10000,size=100,round_trip_cost=100,target_rupees=500,stop_rupees=300,overnight=True)
    assert x["target_reference"]==106
    assert x["stop_reference"] is None and x["stop_rupees"] is None
    assert x["stop_reason"]=="overnight_gap_risk"


def test_invalid_quantity_and_inputs_refused():
    for qty in [True,0,-1,1.5]:
        with pytest.raises(EconomicsError):
            planning_levels(debit=5000,size=qty,round_trip_cost=50,target_rupees=250)
    with pytest.raises(EconomicsError):
        planning_levels(debit=5000,size=100,round_trip_cost=50,target_rupees=float("nan"))
