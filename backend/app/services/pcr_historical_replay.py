"""Extended PCR historical screening. Never submit candle proxies for entry selection."""
from collections import Counter
import hashlib
import json
from datetime import date, datetime, time, timedelta

from app.services.exchanges.kite import accounts
from app.services.research_workspace import IST

from app.engines.pcr.continuation import discover
from app.services import pcr_candle_replay, historical_replay, pcr_mode_rotation as rotation
from app.services.pcr_market_board import allowed


def frame(name, venue, expiry, t, spot, strikes, chain, bars):
    stamp = int(t.timestamp()*1000)
    rows = []
    for k in strikes:
        row = {"strike": k}
        for side, contract in chain[k].items():
            token = contract["instrument_token"]
            v = bars[token].get(t)
            if not v or len(v) != 7 or type(v[6]) is not int or v[6] < 0:
                return None
            for key, value in dict(symbol=contract["tradingsymbol"], token=token,
                                   units=contract["lot_size"], asof_ms=stamp,
                                   oi=v[6], price=v[4]).items():
                row[side+"_"+key] = value
        rows.append(row)
    return dict(kind="chain", provider="kite", quote_evidence_version=1,
                underlying=name, exchange=venue, spot=spot, spot_asof_ms=stamp,
                asof_ms=stamp, expiries=[dict(expiry=expiry, rows=rows)])


async def screen(feed, item, master, calendar):
    venue, name, expiry = item
    cash = {"NFO":"NSE", "BFO":"BSE"}[venue]
    symbol = "NIFTY 50" if name == "NIFTY" else name
    ids = [x["instrument_token"] for x in master[cash] if x["tradingsymbol"] == symbol]
    chain = {}
    for r in master[venue]:
        if (r.get("name") == name and str(r.get("expiry")) == expiry
                and r["instrument_type"] in ("CE", "PE") and r["segment"] == venue+"-OPT"):
            pair = chain.setdefault(r["strike"], {})
            side = "call" if r["instrument_type"] == "CE" else "put"
            if side in pair:
                return dict(error="ambiguous contract")
            pair[side] = r
    if len(ids) != 1 or len(chain) < 5:
        return dict(error="spot or contract series unavailable")
    spot = await feed.get(ids[0])
    hits, coverage, bars = [], {}, {}
    estimates, overnight_hits = [], []
    index = (venue, name) in (("NFO","NIFTY"), ("BFO","SENSEX"))
    minute = timedelta(minutes=1)
    for t in sorted(spot):
        day = t.date().isoformat()
        if day > expiry or (day == expiry and not index) or not allowed(int(t.timestamp()*1000), venue):
            continue
        times = [t-2*minute, t-minute, t]
        if not all(z in spot for z in times):
            continue
        counts = coverage.setdefault(day, dict(windows=0, complete=0, momentum=0))
        counts["windows"] += 1
        ks = sorted(chain, key=lambda k:(abs(k-spot[times[0]][4]), k))[:5]
        if any(len(chain[k]) != 2 for k in ks):
            continue
        for k in ks:
            for leg in chain[k].values():
                token = leg["instrument_token"]
                bars[token] = await feed.get(token)
        frames = [frame(name, venue, expiry, z, spot[z][4], ks, chain, bars) for z in times]
        if None in frames:
            continue
        result = discover(frames, expiry=expiry, min_spot_bps=1, min_imbalance=.1,
                          session_allowed=allowed)
        counts["complete"] += 1
        counts["momentum"] += int(result["baseline_candidate"])
        estimates.extend(pcr_candle_replay.screen_window(times, spot, chain, bars, result, index, day == expiry))
        if day == expiry:
            continue
        if result["challenger_candidate"]:
            hits.append(dict(close=(t+minute).isoformat(), side=result["side"], atm=result["strike"]))
            close = t + minute
            for plan in calendar[day]:
                if plan["mode"] != "btst" or (plan["exchange"], plan["underlying"], plan["expiry"]) != item:
                    continue
                rules = plan["btst"]
                if rules["entry_start_ms"]+180000 <= close.timestamp()*1000 < rules["entry_cutoff_ms"]:
                    structure = overnight(plan, hits[-1], spot)
                    overnight_hits.append(dict(hits[-1], structure=structure))
                    if structure:
                        contract = chain[result["strike"]][result["side"]]
                        estimates.append(pcr_candle_replay.simulate("BTST", times, [contract], bars, rules))
    return dict(coverage=coverage, preliminary=hits, simulations=estimates, overnight=overnight_hits)


def overnight(plan, hit, spot):
    close = datetime.fromisoformat(hit["close"])
    bars = [spot[t] for t in sorted(spot) if t.date() == close.date() and t < close]
    if len(bars) != close.hour*60+close.minute-555:
        return None
    high, low = max(b[2] for b in bars), min(b[3] for b in bars)
    if high <= low:
        return None
    sign = 1 if hit["side"] == "call" else -1
    price = bars[-1][4]
    location = (price-low if sign == 1 else high-price)/(high-low)
    return sign*(price-bars[0][1]) > 0 and location >= plan["btst"]["min_close_location"]


async def run(owner, account, client, start, end, series, *, trials=(), include_indices=False):
    scope = sorted(set(series))
    if (not scope and not include_indices) or any(v not in ("NFO","BFO") or date.fromisoformat(e) < start
                        for v,n,e in scope):
        raise ValueError("Expected series expiring on or after start")

    def authorize():
        if (getattr(client, "_account_id", None) != account
                or not accounts.client_is_current(client, user_id=owner)):
            raise PermissionError("Kite session changed")
        if set(rotation.enrollment(owner, account)) != set(rotation.EXTRA):
            raise PermissionError("Extended PCR research enrollment required")

    async def evaluate(feed):
        master = {x:await client.get_pcr_instrument_master(x) for x in ("NSE","BSE","NFO","BFO")}
        selected = set(scope)
        results = {}
        modes = dict(Scalp="missing synchronized ticks and depth",
                     Intraday="directional filter only, no book",
                     BTST="PCR and daily structure only, no breadth, VWAP, events or book",
                     Expiry="requires same-day series and depth", Dual="requires both option books")
        calendar = {}
        for offset in range((end-start).days+1):
            d = start+timedelta(days=offset)
            stamp = int(datetime.combine(d,time(15),IST).timestamp()*1000)
            eligible = [s for s in rotation.discover(master,d,("NFO","BFO"))
                        if (include_indices or s[:2] in {i[:2] for i in selected}) and allowed(stamp,s[0])]
            calendar[d.isoformat()] = list(rotation.plans(eligible,stamp,{}))
            if include_indices:
                selected.update((plan["exchange"],plan["underlying"],plan["expiry"])
                                for plan in calendar[d.isoformat()])
        for item in sorted(selected):
            feed.authorize()
            key = "/".join(item)
            results[key] = await screen(feed,item,master,calendar)
        return dict(provider="kite", replay_kind="candle", live_entry_authorized=False,
                    assumptions="Minute closes, premium range without spread, 2R. Scalp uses last change. No fills.",
                    start=str(start), end=str(end), modes=modes,
                    sample="selected series resolved against current master", entries_verified=False,
                    fingerprint=hashlib.sha256(json.dumps(sorted(selected)).encode()).hexdigest(),
                    schedule={d:[[p[k] for k in ("mode","exchange","underlying","expiry")] for p in plans]
                              for d,plans in calendar.items()}, results=results)
    result = await historical_replay.replay((owner,account),client,start,end,authorize,evaluate)
    from app.services import pcr_exact_replay
    result["exact"] = await pcr_exact_replay.run(owner, account, authorize, trials, period=(start,end))
    result["checks"] = summarize(result)
    return result


def summarize(report):
    calendar, results = report["schedule"], report["results"]
    checks = {}
    for day, plans in calendar.items():
        active = [p[0] for p in plans]
        overnight_hits = [h for row in results.values() for h in row.get("overnight", [])
                          if h["close"][:10] == day]
        checks[day] = {
            "Scalp": {"resolution_ms": 60000, "maximum_gap_ms": 30000,
                      "eligible_tick_sequences": 0},
            "Intraday": {"complete": sum(row.get("coverage", {}).get(day, {}).get("complete", 0)
                                          for key,row in results.items() if key.split("/")[-1] > day),
                         "matches": sum(h["close"][:10] == day for row in results.values()
                                        for h in row.get("preliminary", []))},
            "BTST": {"plans": active.count("btst"), "matches": len(overnight_hits),
                     "passed_structure": sum(h["structure"] is True for h in overnight_hits)},
            "Expiry": {"same_day_plans_in_master": active.count("directional"), "books": False},
            "Dual": {"same_day_plans_in_master": active.count("dual"), "books": False},
        }
        for mode, check in checks[day].items():
            counts = Counter(x["status"] for row in results.values() for x in row.get("simulations", [])
                             if x["mode"] == mode and x["close"][:10] == day)
            check["candle_outcomes"] = dict(counts)
            if mode in ("Expiry","Dual") and not check["same_day_plans_in_master"]:
                check["coverage"] = "no_same_day_series_in_selected_master"
            elif mode == "BTST" and not check["plans"]:
                check["coverage"] = "no_eligible_plan"
            elif mode == "Scalp":
                check["coverage"] = "minute_momentum_only"
    return checks
