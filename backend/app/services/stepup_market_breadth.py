"""Point-in-time market breadth, independent of order listings and entry watches.

Equity breadth is one vote per economic equity identity. Other asset classes
cannot vote on equity direction. Parameters are frozen research hypotheses.
"""
from collections import defaultdict
from math import isfinite
from statistics import median

from app.services.strategy_universe import normalized, scanner_exclusion

FRESH_FRACTION = .80
DIRECTIONAL_FRACTION = .50
MAJORITY_PERCENT = 60
PERSISTENCE_MS = 60_000
MAX_GAP_MS = 30_000
TOP_N = 5


def valid_isin(value):
    # ISIN structure + checksum; an absent/invalid identifier is not evidence.
    if not isinstance(value,str) or len(value)!=12 or not value[:2].isalpha() or not value[-1].isdigit():
        return None
    if not value.isascii() or not value.isalnum() or value != value.upper():
        return None
    digits = "".join(str(ord(c)-55) if c.isalpha() else c for c in value)
    total = 0
    for i,ch in enumerate(reversed(digits)):
        n=int(ch)*(2 if i%2 else 1)
        total += n//10+n%10
    return value if total%10==0 else None


def equity_identities(catalog):
    """Group listings; never assert an ISIN from symbol or name alone.

    Matching symbol AND exact normalized name on different venues is a
    conservative provisional link. Conflicting identifiers or ambiguous
    symbol/name links are quarantined, not counted twice. Same-venue distinct
    listings with different ISINs remain distinct unless evidence conflicts.
    """
    stocks={k:v for k,v in catalog.items() if v["kind"]=="stock" and v["exchange"] in ("NSE","BSE")}
    parent={k:k for k in stocks}
    def root(k):
        while parent[k]!=k:
            parent[k]=parent[parent[k]]
            k=parent[k]
        return k
    def union(a,b):
        a,b=root(a),root(b)
        if a!=b:
            parent[max(a,b)]=min(a,b)
    isins=defaultdict(list)
    symbols=defaultdict(list)
    names=defaultdict(list)
    for k,v in stocks.items():
        isin=valid_isin(v.get("isin"))
        if isin:
            isins[isin].append(k)
        symbols[str(v["symbol"]).strip().upper()].append(k)
        name=normalized(v["name"])
        if name and name!=normalized(v["symbol"]):
            names[name].append(k)
    for keys in isins.values():
        for k in keys[1:]:
            union(keys[0],k)
    suspicious=set()
    for keys in symbols.values():
        if len({stocks[k]["exchange"] for k in keys})<2:
            continue
        ids={valid_isin(stocks[k].get("isin")) for k in keys} - {None}
        ns={normalized(stocks[k]["name"]) for k in keys}
        # Matching ISIN overrides spelling differences. Otherwise require
        # matching nonempty name and exact symbol on the two venues.
        verified=len(ids)==1 and all(valid_isin(stocks[k].get("isin")) in ids for k in keys)
        comparable=len(ns)==1 and bool(next(iter(ns))) and all(
            normalized(stocks[k]["name"])!=normalized(stocks[k]["symbol"]) for k in keys)
        if len(ids)>1 or not (verified or comparable):
            suspicious.update(keys)
        else:
            for k in keys[1:]:
                union(keys[0],k)
    # Same company name with different symbols and no conclusive identity:
    # quarantine instead of guessing that different share classes are equal.
    for keys in names.values():
        if len({stocks[k]["exchange"] for k in keys})<2:
            continue
        if len({root(k) for k in keys})>1 and not all(valid_isin(stocks[k].get("isin")) for k in keys):
            suspicious.update(keys)
    groups=defaultdict(list)
    for k in stocks:
        groups[root(k)].append(k)
    mapping, reference, quarantined, identity_quality = {}, {}, [], {}
    for _,members in sorted(groups.items()):
        members=sorted(members)
        ids={valid_isin(stocks[k].get("isin")) for k in members}-{None}
        if len(ids)>1 or suspicious.intersection(members):
            quarantined.extend(k for k in members if stocks[k]["fno"])
            continue
        identity="ISIN:"+next(iter(ids)) if len(ids)==1 else "LISTING:"+members[0]
        quality="VERIFIED_ISIN" if len(ids)==1 and all(valid_isin(stocks[k].get("isin")) in ids for k in members) else "PROVISIONAL_LINK" if len(members)>1 else "SINGLE_LISTING_UNVERIFIED"
        identity_quality[identity]=quality
        for k in members:
            mapping[k]=identity
        if any(stocks[k]["fno"] for k in members):
            # Fixed reference venue for the snapshot universe, not a
            # tick-by-tick switch to whichever price moves in our favor.
            reference[identity]=min(members,key=lambda k:(
                not stocks[k]["fno"], not stocks[k]["option_eligible"],
                stocks[k]["exchange"]!="NSE", k))
    return mapping,reference,sorted(quarantined),identity_quality


def market_group(item):
    if item["kind"]=="stock" and item["exchange"] in ("NSE","BSE"):
        return "equity_stock"
    if item["kind"]=="index" and item["exchange"] in ("NSE","BSE"):
        return "equity_index"
    if item["exchange"] in ("MCX","NCO"):
        return "commodity"
    if item["exchange"] in ("CDS","BCD"):
        return "currency"
    if item["exchange"]=="MF":
        return "mutual_fund"
    return "unresolved"


def scanner_plan(catalog, selected):
    mapping,reference,quarantine,quality=equity_identities(catalog)
    candidate_groups=defaultdict(list)
    for key in sorted(selected):
        item=catalog[key]
        if scanner_exclusion(item) is not None:
            continue
        group=market_group(item)
        if group=="equity_stock":
            identity=mapping.get(key)
            if identity is not None:
                candidate_groups[identity].append(key)
        elif group=="equity_index":
            # Different benchmarks are distinct; same-named indices are
            # conservatively treated as one opportunity, never breadth votes.
            candidate_groups["INDEX:"+normalized(item["symbol"])].append(key)
    candidates={identity:min(keys,key=lambda k:(catalog[k]["exchange"]!="NSE",k))
                for identity,keys in sorted(candidate_groups.items())}
    # Full broker F&O equity reference universe is intentionally independent
    # of the account's editable candidate watchlist. Index rows are context.
    indices=sorted(k for k,v in catalog.items() if market_group(v)=="equity_index" and v["quote_supported"])
    scan_keys=sorted(set(reference.values())|set(candidates.values())|set(indices))
    return {"references":reference,"candidates":candidates,"indices":indices,
            "scan_keys":scan_keys,"quarantine":quarantine,"identity_quality":quality}


def summarize_breadth(rows, references):
    expected=len(references)
    fresh=buy=sell=neutral=0
    moves=[]
    for key in references.values():
        r=rows.get(key,{})
        if not r.get("data_eligible") or not r.get("trend_ready"):
            continue
        fresh+=1
        sign=r.get("trend_direction")
        buy+=sign=="BUY"
        sell+=sign=="SELL"
        neutral+=sign not in ("BUY","SELL")
        change=r.get("trend_return")
        if type(change) in (int,float) and isfinite(change):
            moves.append(change)
    directional=buy+sell
    candidate=None
    reason="BREADTH_COVERAGE_LOW"
    if expected>=2 and fresh>=FRESH_FRACTION*expected:
        reason="BREADTH_PARTICIPATION_LOW"
        if directional>=DIRECTIONAL_FRACTION*fresh and directional:
            reason="BREADTH_NO_MAJORITY"
            if buy!=sell and max(buy,sell)*100>=MAJORITY_PERCENT*directional:
                sign="BUY" if buy>sell else "SELL"
                mid=median(moves) if moves else 0
                if (sign=="BUY" and mid>0) or (sign=="SELL" and mid<0):
                    candidate,reason=sign,"BREADTH_DIRECTION_QUALIFIED"
                else:
                    reason="BREADTH_MEDIAN_DISAGREES"
    return {"expected":expected,"fresh":fresh,"buy":buy,"sell":sell,"neutral":neutral,
            "missing":expected-fresh,"directional":directional,
            "coverage":fresh/expected if expected else None,
            "participation":directional/fresh if fresh else None,
            "majority":max(buy,sell)/directional if directional else None,
            "median_return":median(moves) if moves else None,
            "candidate":candidate,"reason":reason}


class Regime:
    def __init__(self):
        self.last_at=None
        self.since=None
        self.side=None
        self.result=None

    def update(self, breadth, at):
        candidate=breadth["candidate"]
        if self.last_at is not None and at<self.last_at:
            raise ValueError("noncausal breadth clock")
        if not candidate or candidate!=self.side or self.last_at is None or at-self.last_at>MAX_GAP_MS:
            self.since=at
        self.last_at=at
        self.side=candidate
        age=at-self.since if candidate else 0
        result={**breadth,"persistence_seconds":age/1000,
                "admitted_side":candidate if candidate and age>=PERSISTENCE_MS else None}
        if candidate and not result["admitted_side"]:
            result["reason"]="BREADTH_PERSISTENCE_PENDING"
        self.result=result
        return result


def gate_watches(rows, candidates, regime):
    side=regime.get("admitted_side")
    if side not in ("BUY","SELL"):
        return []
    ranked=[]
    for identity,key in candidates.items():
        r=rows.get(key,{})
        if (r.get("data_eligible") and r.get("status")=="WATCH"
                and r.get("direction")==side and r.get("trend_direction")==side):
            ranked.append((identity,r))
    ranked.sort(key=lambda v:(-(v[1].get("trend_strength") or 0),
                              -(v[1].get("reward_risk") or 0),v[0]))
    return [{**r,"economic_id":identity,"rank":i+1}
            for i,(identity,r) in enumerate(ranked[:TOP_N])]
