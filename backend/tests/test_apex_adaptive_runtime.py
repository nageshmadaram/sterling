from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.adaptive_trail import parse_trail
from app.engines.apex.entry import Rules
from app.engines.apex.runtime import ActivePath, Settings, Runtime
from app.engines.apex.paper import Execution
from app.engines.apex.risk import Risk
from app.engines.apex import PricePlan


def settings(**kwargs):
    return Settings(date(2026,11,27),Rules(D("1"),D(".001"),1,D(".5"),
                    D("1"),D("500"),D(".5")),100,1000,500,D(".5"),
                    100,100,2000,D(".5"),D(".05"),D("100"),**kwargs)


def test_runtime_compiles_adaptive_policy_and_preserves_default():
    raw = {"window":8,"move_multiplier":"2","spread_multiplier":"2","max_distance":"3"}
    trail = parse_trail(raw)
    p = settings(volatility_trail=trail,protect_net_point=True).policy(1000,D("10"))
    assert p.volatility_trail == trail and p.protect_net_point
    assert settings().policy(1000,D("10")).volatility_trail is None
    with pytest.raises(ValueError):
        settings(immediate_target=True,volatility_trail=trail)
    with pytest.raises(ValueError):
        parse_trail(dict(raw,window=True))
    with pytest.raises(ValueError):
        parse_trail(dict(raw,move_multiplier="NaN"))


def test_nonadmitted_frame_interrupts_before_paper_fill():
    rt = Runtime({12:NS(token=12,underlying="ABC")},{"ABC":10},
                 settings(),Risk(D("50000"),D("50000"),5))
    plan = PricePlan(D("10"),D(".05"),D("9"))
    assert rt.risk.admit(12,"ABC",D("10100"))
    rt.active[12] = ActivePath(Execution(plan,token=12,epoch=1,signal_ms=100,
                                        policy=rt.s.policy(1000,plan.entry)),1)
    rt.epoch,rt.last_seq = 1,1
    frame = NS(sequence=2,snapshot=NS(epoch=1,tick={"instrument_token":10}))
    events = rt.consume(frame,admit_entries=False)
    assert events[0]["status"] == "UNRESOLVED"
    assert events[0]["reason"] == "capture_not_admitted"
    assert rt.risk.halted and 12 in rt.risk.reservations
    assert rt.status()["diagnostics"]["CAPTURE_NOT_ADMITTED"] == 1
    assert rt.status()["exit_reasons"]["capture_not_admitted"] == 1
