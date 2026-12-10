from scripts.stepup_next_pullback import Pullback, observation


def test_ordered_distinct_advance_retrace_recovery():
    p=Pullback(("INFY",1),1000,1000,.3,.3)
    assert not p.observe(2000,.5)
    assert not p.observe(3000,.35)
    assert p.phase=="RETRACE"
    assert not p.observe(3000,.45)
    assert p.observe(4000,.42)
    assert p.phase=="RECOVERED"
    assert not p.observe(5000,.30)


def test_fresh_geometry_is_direction_symmetric():
    row={"symbol":"INFY","data_eligible":True,"direction":"SELL","transitions":1,
         "entry":100,"ltp":95,"stop":105,"target":80,"received_at":"2026-12-10T10:00:00+05:30"}
    from scripts.evaluate_stepup_standalone import clock,ms
    stamp=ms(clock(row["received_at"]))
    assert observation(row,stamp)[2]==.25
    assert observation(row,stamp+10001) is None
    assert observation({**row,"ltp":80},stamp) is None
