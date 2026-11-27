from decimal import Decimal as D

import pytest

from app.engines.apex.capital import opening_capital, session_budget


@pytest.mark.parametrize("net,expected",[("0","10000"),("-3000","7000"),
    ("2000","10000"),("-10000","0"),("-12000","0")])
def test_opening_capital(net,expected):
    assert opening_capital(D("10000"),D(net)) == D(expected)


def test_daily_limit_capped_by_available_capital():
    assert session_budget(D("10000"),D("8000"),D("-3000")) == (D("7000"),D("7000"))
    assert session_budget(D("10000"),D("8000"),D("500")) == (D("10000"),D("8000"))


@pytest.mark.parametrize("initial,limit,net",[
    ("10000","8000","-10000"),("10000","11000","0"),("10000","NaN","0"),
    ("NaN","8000","0"),("10000","8000","Infinity"),("0","1","0")])
def test_invalid_or_exhausted_capital(initial,limit,net):
    with pytest.raises(ValueError):
        session_budget(D(initial),D(limit),D(net))
