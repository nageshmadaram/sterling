import pytest

from app.engines.apex.episodes import Episodes


def test_onsets_are_consumed_even_when_external_admission_rejects():
    e = Episodes()
    assert e.observe(12,True)
    assert not e.observe(12,True)
    assert not e.observe(12,False)
    assert e.observe(12,True)
    assert e.observe(13,True)
    assert not e.observe(12,True)


def test_invalidation_and_discontinuity_reset_episode():
    e = Episodes()
    e.observe(12,True)
    e.discard(12)
    assert e.observe(12,True)
    e.observe(13,True)
    e.clear()
    assert e.observe(12,True) and e.observe(13,True)
    with pytest.raises(ValueError):
        e.observe(12,1)
