from scripts.stepup_option_quotes import choose_contracts
from scripts.stepup_next_strikes import risk_admitted


def test_adjacent_pairs_frozen_with_original_atm():
    rows=[]
    for i,strike in enumerate((90,100,110,120)):
        for j,side in enumerate(("CE","PE")):
            rows.append({"name":"INFY","instrument_type":side,"exchange":"NFO",
                         "segment":"NFO-OPT","expiry":"2026-12-31","strike":strike,
                         "lot_size":100,"instrument_token":i*2+j+1,
                         "tradingsymbol":f"INFY{strike}{side}"})
    master={"NFO":rows}
    spot={"INFY":{"last_price":101}}
    a=choose_contracts(master,spot,"2026-12-10")
    b=choose_contracts(master,spot,"2026-12-10",neighbors=1)
    assert len(a)==2 and len(b)==6
    assert set(a)=={k for k,c in b.items() if c["strike_offset"]==0}
    assert {c["strike"] for c in b.values()}=={90,100,110}


def test_risk_threshold_is_relative_to_available_cash():
    assert risk_admitted(80,100,20000)
    assert not risk_admitted(81,100,20000)
    assert not risk_admitted(80,100,19000)


def test_account_risk_lane_does_not_require_alternate_contracts():
    from scripts.stepup_next_paper_session import NextPaperSession
    from scripts.stepup_next_strikes import LANES
    contracts={("INFY","CE"):{"key":"NFO:INFYCE"}}
    s=NextPaperSession("2026-12-10",contracts,20000,25,lambda _:None,
                       account_risk_research=True)
    assert [p.lane for p in s.policies if getattr(p,"lane",None) in LANES]==[LANES[1]]


def test_strike_lane_requires_alternate_evidence():
    import pytest
    from scripts.stepup_next_paper_session import NextPaperSession
    with pytest.raises(ValueError,match="adjacent-strike evidence"):
        NextPaperSession("2026-12-10",{("INFY","CE"):{"key":"NFO:INFYCE"}},
                         20000,25,lambda _:None,strike_research=True)
