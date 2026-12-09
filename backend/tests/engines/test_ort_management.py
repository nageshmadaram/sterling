"""Management state-machine tests using synthetic bars and injected model closes."""
from dataclasses import dataclass

from app.engines.ort_management import management


@dataclass(frozen=True)
class Bar:
    low: float
    high: float
    close: float


PARENT={"confirmation_minute":665,"side":"CE","stop":45,"target":100,
        "opposite_range_low":50,"index_range_high":120,"index_range_low":90}


def no_model(rows,purge,through,direction):
    return None


def fixture():
    primary={665:Bar(60,70,65),670:Bar(65,101,95),
             675:Bar(80,108,90),680:Bar(70,90,75),685:Bar(65,80,70)}
    opposite={m:Bar(60,80,70) for m in primary}
    index={m:Bar(100,115,110) for m in primary}
    return primary,opposite,index


def test_fixed_target_and_ride_are_separate():
    p,o,i=fixture()
    r=management(PARENT,p,o,i,675,no_model)
    assert r["fixed_range_outcome"]=="TARGET_TOUCHED"
    assert r["reverse_watch"]=="RANGE_COMPLETE_WATCH_REVERSE"
    assert r["range_completion_minutes"]=={"primary":670}
    assert not r["live_execution"] and not r["author_verified"]


def test_reverse_waits_for_last_pair():
    p,o,i=fixture()
    def closes(rows,purge,through,direction):
        if purge!=675:
            return None
        want=680 if rows is p and direction==-1 else 680 if rows is o and direction==1 else 685 if rows is i and direction==-1 else None
        return want if want is not None and want<=through else None
    assert management(PARENT,p,o,i,685,closes)["reverse_watch"]=="RANGE_COMPLETE_WATCH_REVERSE"
    result=management(PARENT,p,o,i,690,closes)
    assert result["reverse_watch"]=="REVERSE_MODEL_ONE_RESEARCH"
    assert result["events"][-1]["confirmation_minutes"]=={"primary":680,"opposite":680,"index":685}


def test_same_bar_touch_is_ambiguous():
    p,o,i=fixture()
    p[670]=Bar(40,105,70)
    result=management(PARENT,p,o,i,675,no_model)
    assert result["fixed_range_outcome"]=="AMBIGUOUS_SAME_BAR"
    assert result["reverse_watch"]=="AMBIGUOUS_SAME_BAR"


def test_missing_correlated_candle_does_not_erase_fixed_target():
    p,o,i=fixture()
    del o[670]
    p[675]=Bar(40,90,60)
    result=management(PARENT,p,o,i,680,no_model)
    assert result["fixed_range_outcome"]=="TARGET_TOUCHED"
    assert result["reverse_watch"]=="COVERAGE_GAP"


def test_other_pair_completion_not_automatic_exit():
    p,o,i=fixture()
    p[670]=Bar(60,80,70)
    o[670]=Bar(45,65,55)
    result=management(PARENT,p,o,i,675,no_model)
    assert result["fixed_range_outcome"]=="OPEN_OR_UNOBSERVED"
    assert result["reverse_watch"]=="RANGE_COMPLETE_WATCH_REVERSE"
    assert result["range_completion_minutes"]=={"opposite":670}


def test_missing_primary_candle_blocks_future_observations():
    p,o,i=fixture()
    del p[670]
    result=management(PARENT,p,o,i,690,no_model)
    assert result["fixed_range_outcome"]=="COVERAGE_GAP"
    assert result["events"]==[]


def test_pe_index_completion_uses_lower_boundary():
    p,o,i=fixture()
    p[670]=Bar(60,80,70)
    i[670]=Bar(89,109,95)
    result=management({**PARENT,"side":"PE"},p,o,i,675,no_model)
    assert result["range_completion_minutes"]=={"index":670}
