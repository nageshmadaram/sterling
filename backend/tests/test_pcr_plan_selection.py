from types import SimpleNamespace
import pytest
from app.services.pcr_plan_selection import select_plans


def plan(mode, venue="NFO"):
    return SimpleNamespace(underlying="NIFTY",exchange=venue,expiry="2026-12-29",mode=mode)


def test_preserves_approved_objects_and_order():
    plans=[plan("continuation"),plan("dual"),plan("btst")]
    assert select_plans(plans)==plans
    assert select_plans(plans,["btst","dual"])==plans[1:]
    assert select_plans(plans,["dual"])[0] is plans[1]


@pytest.mark.parametrize("requested",[[],["hero_zero"],["dual","dual"]])
def test_rejects_unapproved_or_ambiguous_subset(requested):
    with pytest.raises(ValueError):
        select_plans([plan("dual")],requested)


def test_rejects_duplicate_or_empty_grant():
    with pytest.raises(ValueError):
        select_plans([])
    with pytest.raises(ValueError):
        select_plans([plan("dual"),plan("dual")],["dual"])


def test_distinct_venues_are_preserved_for_approved_mode():
    plans=[plan("dual","NFO"),plan("dual","BFO")]
    assert select_plans(plans,["dual"])==plans
