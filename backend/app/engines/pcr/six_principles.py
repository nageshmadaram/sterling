"""Six-principle descriptive PCR evidence, never a trading decision.

Only three chronological, aligned, same-contract archive frames are used.
The existing continuation experiment remains unchanged. Quote timestamps are
not OI event times or proof of real-time availability.
"""
from fractions import Fraction
from math import isfinite
from app.engines.pcr.continuation import context, change, imbalance
from app.engines.pcr.archive_evidence import positive
from app.engines.pcr.sampled_replay import ReplayError

VERSION = "pcr-six-principles-v1"
SIDES = ("call", "put")


def ratio(n, d):
    return n / d if d > 0 else None


def percent_change(new, old, scale):
    value = (new / old - 1) * scale
    return value if isfinite(value) else None


def sign(x):
    return (x > 0) - (x < 0)


def quadrant(old, new):
    dp, doi = new["price"] - old["price"], new["oi"] - old["oi"]
    if not dp or not doi:
        return "no_joint_change"
    return ("premium_up" if dp > 0 else "premium_down") + (
        "_oi_up" if doi > 0 else "_oi_down")


def totals(frame):
    return {s: sum(row[s]["oi"] for row in frame["rows"].values()) for s in SIDES}


def pcr(frame):
    t = totals(frame)
    return ratio(t["put"], t["call"])


def concentration(frame, side):
    weights = {k: row[side]["oi"] for k, row in frame["rows"].items()}
    largest = max(weights.values())
    return {"strikes": sorted(k for k,v in weights.items() if v == largest) if largest else [],
            "share": ratio(largest, sum(weights.values()))}


def raw_rows(frame, expiry):
    return {r["strike"]: r for e in frame["expiries"] if e["expiry"] == expiry for r in e["rows"]}


def volume(raw, prior=None):
    sums = dict(call=0, put=0)
    for k, r in raw.items():
        for s in SIDES:
            v = r.get(s+"_volume")
            if type(v) not in (int,float) or not isfinite(v) or not 0 <= v <= 2**53-1 or int(v) != v:
                return None
            if prior is not None:
                p = prior[k].get(s+"_volume")
                if type(p) not in (int,float) or not isfinite(p) or not 0 <= p <= v or int(p) != p:
                    return None
                v -= p
            sums[s] += int(v)
    return ratio(sums["put"],sums["call"])


def iv(row, side):
    v = row.get(side+"_iv")
    return v if positive(v) and v <= 500 else None


def pain_reference(frame):
    # Raw provider OI weights, not verified monetary payout. For a convex
    # piecewise-linear objective a minimum occurs at a listed strike.
    # Evaluate using prefix/suffix totals in O(n log n), exact decimal strikes.
    strikes = sorted(frame["rows"])
    call_n = Fraction(0)
    call_k = Fraction(0)
    put_n = sum(Fraction(frame["rows"][k]["put"]["oi"]) for k in strikes)
    put_k = sum(Fraction(str(k))*frame["rows"][k]["put"]["oi"] for k in strikes)
    if not any(row[s]["oi"] for row in frame["rows"].values() for s in SIDES):
        return None
    best, tied = None, []
    for k in strikes:
        x = Fraction(str(k))
        r = frame["rows"][k]
        put_n -= r["put"]["oi"]
        put_k -= x*r["put"]["oi"]
        value = x*call_n-call_k + put_k-x*put_n
        if best is None or value < best:
            best, tied = value, [k]
        elif value == best:
            tied.append(k)
        call_n += r["call"]["oi"]
        call_k += x*r["call"]["oi"]
    return {"minimizing_listed_strikes": tied,
            "listed_min": tied[0], "listed_max": tied[-1],
            "objective": float(best),
            "unit": "raw_provider_oi_times_strike_distance",
            "coverage": "returned_strikes_only",
            "settlement_prediction": False}


def evaluate(frames, *, expiry, session_allowed):
    if len(frames) != 3 or not callable(session_allowed):
        raise ReplayError("Exactly three chronological evidence frames required")
    a,b,c = [context(f,expiry,session_allowed) for f in frames]
    adds0,reds0 = change(a,b)
    adds,reds = change(b,c)
    dt0,dt = (b["time"]-a["time"])/60000,(c["time"]-b["time"])/60000
    pa,pb,pc = (pcr(f) for f in (a,b,c))
    v0 = (pb-pa)/dt0 if pa is not None and pb is not None else None
    v1 = (pc-pb)/dt if pb is not None and pc is not None else None
    tb,tc = totals(b),totals(c)
    ai,ri = imbalance(adds["put"],adds["call"]),imbalance(reds["call"],reds["put"])
    previous_ai = imbalance(adds0["put"],adds0["call"])
    previous_ri = imbalance(reds0["call"],reds0["put"])
    def persistence(x,y):
        return None if x is None or y is None else sign(x) == sign(y) and sign(y) != 0
    raw_b,raw_c = (raw_rows(f,expiry) for f in frames[1:])
    atm = min(c["rows"],key=lambda k:(abs(k-c["spot"]),k))
    atm_b,atm_c = raw_b[atm],raw_c[atm]
    iv_c,iv_p = iv(atm_c,"call"),iv(atm_c,"put")
    iv_old_c,iv_old_p = iv(atm_b,"call"),iv(atm_b,"put")
    rows = []
    for k,r in sorted(c["rows"].items()):
        item = {"strike":k}
        for s in SIDES:
            old,new = b["rows"][k][s],r[s]
            delta = new["oi"]-old["oi"]
            item[s] = {"symbol":new["identity"][0], "oi":new["oi"],"delta_oi":delta,
                       "relative_oi_change":ratio(delta,old["oi"]),
                       "additions":max(delta,0),"reductions":max(-delta,0),
                       "premium_change_pct":percent_change(new["price"],old["price"],100),
                       "quadrant":quadrant(old,new)}
        rows.append(item)
    return {
        "version":VERSION,"qualified":False,"scope":{"provider":c["scope"][0],
        "underlying":c["scope"][1],"exchange":c["scope"][2],"expiry":expiry},
        "source_evidence_ms":c["time"],"interval_minutes":dt,"strike_count":len(rows),
        "price_oi":{"rows":rows,"futures_quadrants":None},
        "fresh_oi":{"additions":adds,"reductions":reds,"addition_imbalance":ai,"reduction_imbalance":ri,
                    "addition_pcr":ratio(adds["put"],adds["call"]),
                    "reduction_pcr":ratio(reds["put"],reds["call"]),
                    "addition_sign_persistent":persistence(previous_ai,ai),
                    "reduction_sign_persistent":persistence(previous_ri,ri),
                    "convention":"put-minus-call additions; call-minus-put reductions"},
        "oi_dynamics":{"totals":tc,"prior_totals":tb,
                       "absolute_change":{s:tc[s]-tb[s] for s in SIDES},
                       "relative_change":{s:ratio(tc[s]-tb[s],tb[s]) for s in SIDES},
                       "pcr_velocity_per_minute":v1,
                       "pcr_acceleration_per_minute2":(v1-v0)/((dt0+dt)/2) if v0 is not None and v1 is not None else None,
                       "concentration":{s:{"prior":concentration(b,s),"current":concentration(c,s)} for s in SIDES}},
        "pcr_iv":{"oi_pcr":pc,"prior_oi_pcr":pb,"cumulative_volume_pcr":volume(raw_c),
                  "interval_volume_pcr":volume(raw_c,raw_b),"atm_strike":atm,
                  "atm_oi_pcr":ratio(c["rows"][atm]["put"]["oi"],c["rows"][atm]["call"]["oi"]),
                  "reported_atm_call_iv_pct":iv_c,"reported_atm_put_iv_pct":iv_p,
                  "reported_atm_skew_pp":iv_p-iv_c if iv_p is not None and iv_c is not None else None,
                  "reported_atm_call_change_pp":iv_c-iv_old_c if iv_c is not None and iv_old_c is not None else None,
                  "reported_atm_put_change_pp":iv_p-iv_old_p if iv_p is not None and iv_old_p is not None else None,
                  "iv_term_structure":None,"premium_attribution":None},
        "max_pain":pain_reference(c),
        "price_action":{"spot_returns_bps":[percent_change(b["spot"],a["spot"],10000),percent_change(c["spot"],b["spot"],10000)],
                        "spot":c["spot"],"futures":None,"breadth":None,"opening_range":None,"regime":None},
        "limitations":["Reported option-chain observations only; futures, breadth, opening range and regime unavailable",
                       "Raw OI units unspecified; no inference of writers, covering, position transfers or settlement",
                       "Reported IV is not a verified live model; term structure and premium attribution unavailable",
                       "Source time is not receipt-time causal proof; no execution or profitability qualification"],
    }
