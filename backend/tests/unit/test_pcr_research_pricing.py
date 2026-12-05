import pytest
from app.engines.pcr.research_pricing import PricingInputs,premium,implied_vol,quote_iv_band,sensitivities

@pytest.mark.parametrize("side",["CE","PE"])
def test_iv_roundtrip(side):
    p=PricingInputs(25000,25000,1/365,0.9998,side)
    price=premium(p,.2)
    assert implied_vol(p,price)==pytest.approx(.2,abs=1e-9)
    band=quote_iv_band(p,price-.5,price+.5)
    assert band["iv_bid"]<band["iv_mid"]<band["iv_ask"]
    g=sensitivities(p,.2)
    assert g["forward_gamma"]>0 and g["vega_per_vol_point"]>0
    assert (g["forward_delta"]>0)==(side=="CE")

def test_invalid_prices_and_expiry():
    p=PricingInputs(100,90,.1,.99,"CE")
    assert implied_vol(p,1) is None
    assert implied_vol(p,100) is None
    assert quote_iv_band(p,20,19) is None
    assert implied_vol(PricingInputs(100,100,0,1,"CE"),1) is None
    assert implied_vol(PricingInputs(100,100,.1,float("nan"),"CE"),1) is None

def test_put_call_parity_and_finite_difference():
    p=PricingInputs(100,95,.2,.99,"CE")
    q=PricingInputs(100,95,.2,.99,"PE")
    assert premium(p,.3)-premium(q,.3)==pytest.approx(.99*5)
    e=.001
    up=PricingInputs(100+e,95,.2,.99,"CE")
    down=PricingInputs(100-e,95,.2,.99,"CE")
    g=sensitivities(p,.3)
    assert g["forward_delta"]==pytest.approx((premium(up,.3)-premium(down,.3))/(2*e),rel=1e-6)
    assert g["forward_gamma"]==pytest.approx((premium(up,.3)-2*premium(p,.3)+premium(down,.3))/e**2,rel=1e-4)
