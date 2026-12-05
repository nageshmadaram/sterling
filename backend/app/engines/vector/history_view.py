"""Read-only research history projection; never a trade-instruction feed."""
from .journal import Entry,Progress,scope_key,_id


def project(owner,account,rows,now_ms):
    scope=scope_key(owner,account)
    output=[]
    for row in rows:
        e=Entry(**row["entry"])
        e.validate()
        if row.get("research_only") is not True or row["signal_id"]!=_id(scope,e.episode):
            raise ValueError("journal research scope mismatch")
        p=Progress(**row["latest"]) if row["latest"] else None
        if p:
            p.validate()
        if e.timestamp_ms>now_ms or (p and not e.timestamp_ms<=p.timestamp_ms<=now_ms):
            raise ValueError("journal observation clock invalid")
        item={"signalId":row["signal_id"],"accountScope":scope,
              "underlying":e.underlying,"asset":e.asset,"contract":e.contract,
              "strike":e.strike,"expiry":e.expiry,"side":e.side,
              "horizon":e.horizon,"setup":e.setup,"timestampMs":e.timestamp_ms,
              "entryDeadlineMs":e.entry_deadline_ms,"entryAsk":e.entry_ask,
              "underlyingAtSignal":e.underlying_at_signal,
              "underlyingStop":e.underlying_stop,"researchOnly":True,
              "status":"EXIT" if p and p.kind=="EXIT" else
                       "TRACKING" if p and p.kind=="TRACKING" else "UNCONFIRMED",
              "lastHoldingDate":e.last_holding_date}
        # A journal timestamp is a decision time, not necessarily the quote
        # exchange time. Never relabel a historical bid as a fresh live price.
        if p:
            item["lastObservedBid"]=p.option_bid
            item["lastObservedUnderlying"]=p.underlying
            item["lastObservationMs"]=p.timestamp_ms
            item["lastDirective"]=p.kind
            item["exitReason"]=p.reason if p.kind=="EXIT" else None
            if p.kind=="EXIT":
                item["exitBid"]=p.option_bid
            if p.management:
                m=p.management
                state=m.get("state",{})
                remaining=state.get("remaining_lots")
                if type(remaining) is int and 0<=remaining<=state.get("original_lots",-1):
                    item["remainingLots"]=remaining
        output.append(item)
    return output
