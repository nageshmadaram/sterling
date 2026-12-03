"""Synthetic provider -> geometry -> source gates -> option reference -> journal."""
from datetime import datetime,timedelta,date
from zoneinfo import ZoneInfo
from app.engines.vector import Fact,Play,Regime
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,GeometryPolicy
from app.engines.vector.kite_data import Underlying
from app.engines.vector.provider_history import HistoryBuffer
from app.engines.vector.pipeline import Context,consider_stock_structure
from app.engines.vector.scanner import Scanner,ScanPolicy,Spot
from app.engines.vector.option_reference import ContractQuote,Policy
from app.engines.vector.journal import Journal

T=datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
GRID=tuple(T+i*M for i in range(8))
GEOMETRY=GeometryPolicy("fixture",1,3,1,0.5,0.8,6,0.5,2)

def test_provider_structural_pipeline_is_causal_and_deduplicated(tmp_path):
    prices=(98,100,90,100.1,96,100.2,99.5)
    pre=tuple(Closed(Bar(t,p,p+0.2,p-0.2,p,100-i),T+7*M)
              for i,(t,p) in enumerate(zip(GRID,prices)))
    b=HistoryBuffer(Underlying("FIXTURE",1,"FIXTURE","STOCK"),M,GRID)
    assert b.ingest(Series(pre,M,T+7*M,GRID[:7])).accepted
    at=T+8*M
    trigger=Closed(Bar(GRID[-1],99.5,102.5,99.4,102,200),at)
    assert b.ingest(Series(pre+(trigger,),M,at,GRID)).accepted
    j=Journal(tmp_path/"vector.sqlite3")
    scanner=Scanner(j,"owner","account",ScanPolicy("fixture",5,2,5,3))
    keys=("causal_data","regime_confirmed","active_universe","location_valid",
          "context_valid","nature_valid","trigger_confirmed","structural_stop",
          "room_for_trade","not_chasing","leader","fresh_base","fresh_expansion",
          "linear_nature","weekly_location_valid")
    facts={k:Fact(True,at,"synthetic reviewed context") for k in keys}
    c=Context("FIXTURE",at,Regime.BULL,facts,{},"fixture")
    spot=Spot("FIXTURE",1,102,at,at)
    quotes=(ContractQuote(2,"FIXTURE","FIXTURE-CE","CE",100,date(2026,12,31),
                          25,10,10.1,100,100,at,at),)
    option=Policy("fixture",5,5,1000,5,date(2026,12,4),1)
    def run(context):
        return consider_stock_structure(b,scanner,context,Play.BURST,GEOMETRY,7,
                                        spot,quotes,option,at)
    from dataclasses import replace
    missing=replace(c,facts={k:v for k,v in facts.items() if k!="linear_nature"})
    assert "UNCONFIRMED:linear_nature" in run(missing).reasons
    first=run(c)
    assert first.new and first.signal_id
    assert not run(c).new
    rows=j.recent("owner","account")
    assert len(rows)==1 and rows[0]["entry"]["side"]=="CE"
