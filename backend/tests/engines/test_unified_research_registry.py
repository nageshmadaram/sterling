"""Persistent exposure tracking, including interrupted and overlapping trials."""
from uuid import uuid4

import pytest

from app.services import db
from app.engines.backtest import research_registry as registry


@pytest.fixture
def owner():
    assert db.init()
    return uuid4().hex


def start(owner, symbol="NIFTY 50", start="2026-05-01", end="2026-05-20",
          dates=None, plan_hash="a"*64):
    return registry.start(owner, symbol, start=start, end=end,
                          holdout_dates=dates or ["2026-05-15"],
                          plan_hash=plan_hash, data_hash="b"*64)


def test_overlap_detected_across_aliases_and_changed_parameters(owner):
    first = start(owner)
    second = start(owner, "NIFTY", plan_hash="c"*64)
    assert registry.status(owner, second)["prior_overlap_count"] == 1
    assert registry.status(owner, first)["holdout_reuse_detected"]
    assert registry.status(owner, second)["holdout_reuse_detected"]
    assert not registry.status(owner, first)["promotion_authorized"]


def test_failed_experiment_remains_exposure(owner):
    first = start(owner)
    registry.fail(owner, first)
    second = start(owner)
    assert registry.status(owner, first)["state"] == "FAILED"
    assert registry.status(owner, second)["prior_overlap_count"] == 1


def test_disjoint_exposure_not_flagged(owner):
    first = start(owner)
    second = start(owner, start="2026-06-01", end="2026-06-20", dates=["2026-06-15"])
    assert not registry.status(owner, first)["holdout_reuse_detected"]
    assert not registry.status(owner, second)["holdout_reuse_detected"]


def test_owner_isolation(owner):
    first = start(owner)
    other = uuid4().hex
    second = start(other)
    assert registry.status(other, second)["prior_overlap_count"] == 0
    with pytest.raises(KeyError):
        registry.status(other, first)


def test_completion_is_bound_to_frozen_hashes(owner):
    first = start(owner)
    report = dict(plan_sha256="c"*64, dataset_sha256="b"*64, candidate_count=1,
                  selection_counts={"0": 1}, selection_eligible_folds=1,
                  dominant_selection_fraction=1., folds=[])
    with pytest.raises(RuntimeError):
        registry.complete(owner, first, report)
    report["plan_sha256"] = "a"*64
    registry.complete(owner, first, report)
    result = registry.status(owner, first)
    assert result["state"] == "COMPLETED"
    assert len(result["summary"]["report_sha256"]) == 64
    with pytest.raises(RuntimeError):
        registry.complete(owner, first, report)


def test_store_unavailable_fails_closed(owner, monkeypatch):
    monkeypatch.setattr(db, "is_available", lambda: False)
    with pytest.raises(RuntimeError):
        start(owner)
