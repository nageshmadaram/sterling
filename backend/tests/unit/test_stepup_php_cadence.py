from datetime import datetime

from scripts.analyze_stepup_php_cadence import CadenceReplay


DAY = "2026-12-10"


def ms(clock):
    return int(datetime.fromisoformat(DAY + "T" + clock + "+05:30").timestamp() * 1000)


def tick(clock, price, delay=100, kind="ticker"):
    stamp = ms(clock)
    return (stamp + delay, "INFY", stamp // 1000, clock, price, 1000, kind)


def test_grid_never_admits_unfinished_bucket():
    replay = CadenceReplay(DAY, 0, 5)
    replay.observe(tick("09:15:01", 1001))
    replay.observe(tick("09:15:04", 1002))
    replay.flush_through(ms("09:15:04") + 500)
    assert replay.engine.get_state("INFY") is None
    replay.flush_through(ms("09:15:05"))
    assert replay.last_prices["INFY"] == 1002
    assert replay.last_receipts["INFY"] == ms("09:15:04") + 100


def test_boundary_tick_is_not_retroactive():
    replay = CadenceReplay(DAY, 0, 5)
    replay.observe(tick("09:15:04", 1002))
    replay.observe(tick("09:15:05", 1008, delay=0))
    assert replay.last_prices["INFY"] == 1002
    replay.flush_through(ms("09:15:10"))
    assert replay.last_prices["INFY"] == 1008


def test_grid_skips_stale_samples_and_does_not_repeat_missing_buckets():
    replay = CadenceReplay(DAY, 0, 30)
    replay.observe(tick("09:15:01", 1002))
    replay.flush_through(ms("09:15:30"))
    assert replay.engine.get_state("INFY") is None
    assert replay.stats["stale_grid_samples"] == 1
    replay.observe(tick("09:15:28", 1003, delay=2500, kind="quote"))
    replay.observe(tick("09:15:59", 1003))
    replay.flush_through(ms("09:16:00"))
    assert replay.stats["grid_samples"] == 1
    replay.flush_through(ms("09:17:00"))
    assert replay.stats["grid_samples"] == 1
