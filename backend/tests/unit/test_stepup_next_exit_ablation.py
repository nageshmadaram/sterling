import pytest

from scripts.stepup_next_exit_ablation import protection, ObservedDistance


def make(mode):
    return protection(mode, "BUY", 100, 95, 120, 100, 100)


def test_initial_only_never_trails_and_keeps_original_stop():
    u, p = make("initial_only")
    assert u.observe(110) is None and u.stop == 95
    assert p.observe(2000) is None and p.stop_net_inr == -500
    assert p.observe(-501) == "option_net_initial_stop"


def test_delayed_trail_arms_at_two_r_and_no_retroactive_stop():
    u, p = make("delayed_both")
    assert u.observe(107) is None and u.stop == 95
    assert p.observe(750) is None and p.stop_net_inr == -500
    assert u.observe(110) is None and u.stop == 105
    assert p.observe(1000) is None and p.stop_net_inr == 500
    assert u.observe(104) == "underlying_trailing_stop"
    assert p.observe(499) == "option_net_trailing_stop"


def test_volatility_distance_never_tightens_more_than_fixed_distance():
    v = ObservedDistance()
    for n in (0, 10, 0, 10, 0, 10, 0):
        v.observe(n)
    assert v.distance(5, True) == 30
    assert v.distance(5, False) == 5


def test_stop_never_widens_and_put_symmetry():
    u, p = protection("volatility_both", "SELL", 100, 105, 70, 100, 100)
    assert u.observe(90) is None and u.stop <= 100
    old = u.stop
    assert u.observe(89) is None and u.stop <= old


def test_extension_requires_prior_premium_arm():
    u, p = make("volatility_extend")
    assert u.observe(120) == "underlying_target"
    u, p = make("volatility_extend")
    p.observe(1000)
    u.premium_armed = p.stage == "TRAILING"
    assert u.observe(120) is None and u.extended
    assert u.stop >= u.entry


def test_fixed_control_has_no_premium_stop():
    u, p = make("fixed")
    assert p is None and u.observe(119) is None
    assert u.observe(120) == "underlying_target"


def test_invalid_inputs():
    with pytest.raises(ValueError):
        make("unknown")
    u, p = make("delayed_both")
    with pytest.raises(ValueError):
        p.observe(float("nan"))
