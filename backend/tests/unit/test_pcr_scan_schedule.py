import pytest
from app.services.pcr_scan_schedule import admit

NOW=1794889800000

def plan(**change):
    return admit(**({"now_ms":NOW,"plans":2,"sweeps":1,"delay_seconds":0,
                     "limit_seconds":7200}|change))

def test_serial_observations_and_cooldowns_define_minimum_time():
    result=plan(plans=3,sweeps=2,delay_seconds=35)
    assert result.evaluations==6
    assert result.minimum_duration_ms==(35+17*35)*1000
    assert result.deadline_ms==NOW+7200000

def test_earliest_session_and_grant_deadline_wins():
    result=plan(grant_deadline_ms=NOW+1000000,session_deadline_ms=NOW+800000)
    assert result.deadline_ms==NOW+800000
    assert plan(grant_deadline_ms=NOW+600000,session_deadline_ms=NOW+800000).deadline_ms==NOW+600000

def test_strict_cutoff_and_full_universe_bound():
    minimum=plan().minimum_duration_ms
    with pytest.raises(ValueError,match="cannot fit"):plan(session_deadline_ms=NOW+minimum)
    assert plan(session_deadline_ms=NOW+minimum+1).minimum_duration_ms==minimum
    with pytest.raises(ValueError,match="cannot fit"):plan(plans=250,limit_seconds=21600)
    with pytest.raises(ValueError,match="cannot fit"):plan(plans=32,sweeps=32,limit_seconds=21600)

@pytest.mark.parametrize("change",[{"plans":0},{"sweeps":33},{"plans":1024,"sweeps":2},
    {"delay_seconds":61},{"limit_seconds":21601},{"plans":True},{"session_deadline_ms":NOW},
    {"grant_deadline_ms":NOW-1}])
def test_invalid_schedule_inputs_fail_closed(change):
    with pytest.raises(ValueError):plan(**change)
