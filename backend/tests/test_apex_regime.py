from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.regime import RegimeRules, classify, parse_regime, permits


def rules():
    return RegimeRules(4,200,500,D(".001"),D(".7"),D(".02"))


def observe(prices,**kw):
    rows = [NS(instrument_id="12",epoch=1,received_ms=i*100,
               underlying_price=D(p)) for i,p in enumerate(prices)]
    return classify(rows,rules(),now_ms=kw.get("now_ms",300),
                    max_age_ms=50,max_gap_ms=100)


@pytest.mark.parametrize("prices,state,side",[
    (["100","100.2","100.4","100.6"],"UPTREND","CE"),
    (["100","99.8","99.6","99.4"],"DOWNTREND","PE"),
    (["100","100.4","99.9","100.2"],"RANGE",None),
    (["100","100","100","100"],"RANGE",None),
    (["100","101","99","100"],"VOLATILE",None)])
def test_regimes(prices,state,side):
    observed = observe(prices)
    assert observed.state == state
    assert permits(observed,"CE") == (side=="CE")
    assert permits(observed,"PE") == (side=="PE")


def test_unknown_warmup_and_staleness():
    assert observe(["100","100.1","100.2"]).state=="UNAVAILABLE"
    assert observe(["100","100.1","100.2","100.3"],now_ms=351).state=="UNAVAILABLE"
    assert observe(["100","100.1","100.2","100.3"],now_ms=299).state=="UNAVAILABLE"
    assert permits(None,"CE")


def test_rule_parser_rejects_invalid_values():
    raw = dict(window=4,min_span_ms=200,max_span_ms=500,min_return=".001",
               min_efficiency=".7",max_travel=".02")
    assert parse_regime(raw)==rules()
    assert parse_regime(None) is None
    for bad in (dict(raw,window=True),dict(raw,min_efficiency="1.1"),
                dict(raw,max_travel="NaN"),dict(raw,min_span_ms=501)):
        with pytest.raises(ValueError):
            parse_regime(bad)
