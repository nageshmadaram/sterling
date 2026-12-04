"""Compose measured index context without importing stock-only source gates.

The higher-timeframe room threshold is an explicit index research parameter,
not a requirement supplied by the PDFs. No actual traded index volume or
historical supply coverage is inferred from missing observations.
"""
from datetime import datetime
from . import Fact,Regime,_aware,_positive
from .environment import evaluate_environment
from .index_pipeline import IndexContext
from .kite_data import Underlying
from .structure import Series,nearest_room,valid_series


def compose(*,binding:Underlying,expected_binding:Underlying,now:datetime,
            breadth:Series,breaks:dict,index_identity:str,expected_index:str,
            confirmation_bars:int,breadth_max_age_seconds:float,
            calendar_verified:bool,volume_source_verified:bool,
            higher:Series,spot_price:float,pivot_radius:int,min_room_pct:float,
            higher_coverage_verified:bool,no_remaining_supply_verified:bool,
            reviewed_facts:dict[str,Fact],revision:str)->IndexContext|None:
    if (binding.asset!="INDEX" or binding!=expected_binding
            or type(binding.token) is not int or binding.token<=0
            or not _aware(now) or not _positive(spot_price)
            or not valid_series(higher) or higher.as_of>now
            or higher_coverage_verified is not True
            or type(pivot_radius) is not int or pivot_radius<1
            or not _positive(min_room_pct)
            or not isinstance(revision,str) or not revision.strip()):
        return None
    env=evaluate_environment(breadth,breaks,index_identity=index_identity,
        expected_index=expected_index,confirmation_bars=confirmation_bars,
        max_age_seconds=breadth_max_age_seconds,now=now,
        calendar_verified=calendar_verified,volume_source_verified=volume_source_verified)
    direction="UP" if env.regime is Regime.BULL else "DOWN" if env.regime is Regime.BEAR else None
    distance=nearest_room(higher,spot_price,pivot_radius,direction) if direction else None
    room=(direction is not None and (distance>=min_room_pct if distance is not None
          else no_remaining_supply_verified is True))
    derived={
        "index_identity_verified":Fact(True,now,"verified index binding:"+revision),
        "calendar_verified":Fact(calendar_verified is True,now,"calendar:"+revision),
        "regime_confirmed":Fact(direction is not None,breadth.as_of,
                                "25m environment:"+index_identity+":"+env.reason),
        "room_for_trade":Fact(room,now,"index higher-timeframe room research:"+revision),
    }
    facts=dict(reviewed_facts)
    for k,v in derived.items():
        if k in facts and (not isinstance(facts[k],Fact) or facts[k].value is not v.value):
            return None
        facts[k]=v
    # Deliberately do not assert higher-timeframe location, swing room,
    # price-action quality, or trigger confirmation from a pivot distance.
    return IndexContext(binding.symbol,now,env.regime,facts,revision)
