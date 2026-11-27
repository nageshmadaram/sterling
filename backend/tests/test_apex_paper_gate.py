from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.paper_gate import PaperGate
from app.engines.apex.runtime import Runtime
from app.engines.apex.risk import Risk
from tests.test_apex_adaptive_runtime import settings


def model():
    return PaperGate("apex-validation-v1:example","apex-experiment-v1:example",
                     date(2026,11,26),date(2026,12,3),D(".7"),10,
                     D(".8"),D(".6"),12,20,"a"*64)


def test_frozen_gate_distinguishes_side_support_and_expiry():
    g = model()
    day = date(2026,11,27)
    assert g.decision("CE",day) is None
    assert g.decision("PE",day) == "MODEL_BELOW_THRESHOLD"
    assert replace(g,ce_known=9).decision("CE",day) == "MODEL_INSUFFICIENT_SIDE_SUPPORT"
    assert g.decision("CE",g.last_evidence_day) == "MODEL_EXPIRED_OR_NOT_FORWARD"
    assert g.decision("CE",date(2026,12,4)) == "MODEL_EXPIRED_OR_NOT_FORWARD"
    assert g.decision("other",day) == "MODEL_UNKNOWN_SIDE"
    assert not g.report()["calibrated"] and not g.report()["live_eligible"]


def test_invalid_model_cannot_silently_fallback():
    with pytest.raises(ValueError):
        replace(model(),ce_probability=D("NaN"))
    with pytest.raises(ValueError):
        replace(model(),expires=date(2027,1,1))
    args = ({12:NS(token=12,underlying="ABC")},{"ABC":10},settings(),Risk(D("50000"),D("50000"),5))
    with pytest.raises(ValueError,match="expired"):
        Runtime(*args,probability_gate=replace(model(),expires=date(2026,11,26),
                                               last_evidence_day=date(2026,11,25)))
    assert Runtime(*args).status()["paper_probability"] is None
    assert Runtime(*args,probability_gate=model()).status()["paper_probability"]["expires"] == "2026-12-03"


def test_loader_rejects_injected_probabilities_and_defaults_off():
    from app.engines.apex.paper_model_loader import load_gate
    assert load_gate(None,"u","a",{},None,None) is None
    with pytest.raises(ValueError,match="cannot supply"):
        load_gate(None,"u","a",{"paper_probability_model":{"CE":"1"}},None,None)


def test_source_digest_is_required_and_reported():
    assert model().report()["source_evidence_digest"] == "a"*64
    with pytest.raises(ValueError,match="source evidence digest"):
        replace(model(),source_evidence_digest="bad")
