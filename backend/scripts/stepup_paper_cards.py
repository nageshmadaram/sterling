"""Read-only presentation contract for completed paper replay.

No current signal, orders, broker fill or option target is implied.
This is an offline artifact, not a production API or trusted upload path.
"""
import json
from datetime import datetime
from scripts.evaluate_stepup_standalone import IST

PRIMARY="exhaustion_initial_quote_v1"


def project(events,day,policy=PRIMARY):
    cards={}
    last=-1
    for event in events:
        if event.get("policy")!=policy:
            continue
        if event.get("day")!=day or event.get("live_execution") is not False:
            raise ValueError("unexpected paper event")
        stamp=event["receipt_ms"]
        if type(stamp) is not int or stamp<last:
            raise ValueError("invalid paper event chronology")
        last=stamp
        kind=event["kind"]
        if kind not in ("PAPER_OPEN","EXIT_INTENT","PAPER_CLOSED","PAPER_UNRESOLVED"):
            continue
        c=event["contract"]
        ident=(tuple(event["signal_id"]),c["key"],event.get("slot",0))
        at=datetime.fromtimestamp(stamp/1000,IST).isoformat(timespec="milliseconds")
        if kind=="PAPER_OPEN":
            if ident in cards:
                raise ValueError("duplicate paper card")
            cards[ident]={"symbol":c["symbol"],"contract":c["key"],
                          "side":c["side"],"strike":c["strike"],"expiry":c["expiry"],
                          "quantity":c["lot_size"],"entry_at":at,
                          "entry_premium_proxy":event["premium"],
                          "entry_fee":event["buy_fee"],
                          "underlying_entry":event["underlying"],
                          "underlying_stop":event["underlying_stop"],
                          "underlying_target":event["underlying_target"],
                          "modeled_premium_risk_inr":event["premium_risk_inr"],
                          "status":"PAPER_OPEN","option_target":None,"option_stop_price":None,
                          "actual_fill":False,"actionable":False}
        elif ident not in cards:
            raise ValueError("paper lifecycle without opening")
        elif kind=="EXIT_INTENT":
            cards[ident].update(status="PAPER_EXIT_PENDING",exit_reason=event["reason"])
        elif kind=="PAPER_CLOSED":
            t=event["trade"]
            cards[ident].update(status="PAPER_CLOSED",exit_at=at,
                exit_premium_proxy=t["sell_price_proxy"],net_pnl=t["net"],
                exit_reason=t["exit_reason"],transaction_charges=t["fees"])
        else:
            cards[ident].update(status="PAPER_UNRESOLVED",exit_reason=event["reason"])
    if any(c["status"] not in ("PAPER_CLOSED","PAPER_UNRESOLVED") for c in cards.values()):
        raise ValueError("unfinished paper lifecycle")
    return {"schema":1,"session_date":day,"policy":policy,"research_only":True,
            "live_execution":False,"actionable":False,"cards":list(cards.values()),
            "qualification":"Historical paper quote proxies. Underlying stop/target are not option-premium stop/target prices."}


def export_cards(path,day):
    with path.open() as fh:
        return project((json.loads(line) for line in fh),day)
