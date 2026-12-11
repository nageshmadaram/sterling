from scripts.stepup_next_followthrough import FollowThroughProtection


def test_no_extension_without_observed_premium_profit_protection():
    p = FollowThroughProtection.start("BUY", 1000, 995, 1010)
    assert p.observe_with_premium(1010, premium_trailing=False) == "underlying_target"
    assert not p.extended


def test_extension_is_monotonic_and_never_retroactively_fills():
    p = FollowThroughProtection.start("BUY", 1000, 995, 1010)
    assert p.observe_with_premium(1010, premium_trailing=True) is None
    assert p.extended and p.stop == 1007.5
    assert p.observe_with_premium(1015, premium_trailing=True) is None
    assert p.stop == 1012.5
    assert p.observe_with_premium(1012, premium_trailing=True) == "underlying_trailing_stop"


def test_put_underlying_extension_mirrors_call_direction():
    p = FollowThroughProtection.start("SELL", 1000, 1005, 990)
    assert p.observe_with_premium(990, premium_trailing=True) is None
    assert p.stop == 992.5
    assert p.observe_with_premium(985, premium_trailing=True) is None
    assert p.stop == 987.5
    assert p.observe_with_premium(988, premium_trailing=True) == "underlying_trailing_stop"


def test_cannot_extend_a_breached_stop():
    p = FollowThroughProtection.start("BUY", 1000, 995, 1010)
    assert p.observe_with_premium(994, premium_trailing=True) == "underlying_stop"
    assert not p.extended
