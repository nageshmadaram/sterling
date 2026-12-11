from types import SimpleNamespace

from scripts.research_stepup_dec9_entries import remaining, premium_strength


def test_exhaustion_rejects_chase_and_mirrors_direction():
    buy = SimpleNamespace(direction="BUY", entry_price=100, initial_stop=95, target_price=120)
    sell = SimpleNamespace(direction="SELL", entry_price=100, initial_stop=105, target_price=80)
    assert remaining(buy, 103)
    assert remaining(sell, 97)
    assert not remaining(buy, 113)
    assert not remaining(sell, 87)
    assert not remaining(buy, 99)


def test_close_strength_uses_only_available_closes():
    c = {"key":"NFO:INFYCE","lot_size":500}
    tape = [(20,20,20,20),(21,21,21,21),(23,23,23,23),(1,1,1,1)]
    assert premium_strength(tape,2,c,.0025)
    assert not premium_strength(tape,1,c,.0025)
    assert not premium_strength(tape,3,c,.0025)
    flat = [(20,20,20,20),(20.001,20.001,20.001,20.001),(20.002,20.002,20.002,20.002)]
    assert not premium_strength(flat,2,c,.0025)
