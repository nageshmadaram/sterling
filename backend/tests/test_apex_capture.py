from app.engines.apex.capture import Capture


def tick(token=11, mode="full"):
    return {"instrument_token": token, "mode": mode,
            "depth": {"buy": [{"price": 10, "quantity": 1000}],
                      "sell": [{"price": 11, "quantity": 1000}]}}


def test_capture_preserves_full_depth_and_does_not_alias_input():
    c = Capture([11])
    c.transition(True)
    t = tick()
    c.push([tick(12), t], received_ms=10, unix_ms=1000)
    t["depth"]["buy"][0]["quantity"] = 1
    f, = c.drain()
    assert f.snapshot.tick["depth"]["buy"][0]["quantity"] == 1000
    assert f.snapshot.received_ms == 10
    assert f.received_unix_ms == 1000
    assert f.sequence == 1


def test_reconnect_changes_epoch_and_disconnect_does_not_capture():
    c = Capture([11])
    c.transition(True)
    c.push([tick()], received_ms=10, unix_ms=1000)
    c.transition(False)
    c.push([tick()], received_ms=11, unix_ms=1001)
    c.transition(True)
    c.push([tick()], received_ms=12, unix_ms=1002)
    first, last = c.drain()
    assert last.snapshot.epoch > first.snapshot.epoch
    assert last.sequence == first.sequence + 1


def test_overflow_invalidates_old_epoch():
    c = Capture([11], capacity=2)
    c.transition(True)
    for t in range(3):
        c.push([tick()], received_ms=t, unix_ms=1000+t)
    f, = c.drain()
    assert f.sequence == 3
    assert c.dropped == 2
    assert f.snapshot.epoch == 2


def test_non_full_tick_breaks_continuity():
    c = Capture([11])
    c.transition(True)
    c.push([tick()], received_ms=1, unix_ms=1001)
    c.push([tick(mode="ltp")], received_ms=2, unix_ms=1002)
    c.push([tick()], received_ms=3, unix_ms=1003)
    first, last = c.drain()
    assert c.invalid == 1
    assert first.snapshot.epoch != last.snapshot.epoch


def test_live_capture_forwards_partial_tick_without_global_epoch_reset():
    c = Capture([11, 12], forward_partial_ticks=True)
    c.transition(True)
    c.push([tick(11), tick(12, mode="ltp"), tick(11)], received_ms=1, unix_ms=1001)
    frames = c.drain()
    assert [f.sequence for f in frames] == [1, 2, 3]
    assert len({f.snapshot.epoch for f in frames}) == 1
    assert frames[1].snapshot.tick["mode"] == "ltp"
    assert c.invalid == 1
