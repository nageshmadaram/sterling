"""Read-only, account-scoped dynamic Next scanner.

Only equity-session cash references with paired options are currently admitted
to this experimental strategy. The full cross-segment catalog remains editable.
No execution, no option fill or profitability claim.
"""
import asyncio
from datetime import datetime
import time
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.services import strategy_universe_config as universe, stepup_signals
from app.services.strategy_universe import selected_keys, fingerprint
from app.services.stepup_dynamic_book import DynamicSnapshotBook
from app.services.kite_engine.market_hours import session_phase

IST = ZoneInfo("Asia/Kolkata")
_states = {}
_lock = asyncio.Lock()
INTERVAL = 15


async def scan(user, account_id):
    # Serialize quote refreshes; a second browser cannot multiply polling.
    async with _lock:
        key, catalog, coverage, client, stamp = await universe.context(user, account_id)
        config = universe.load_config(key)
        selected = selected_keys(catalog, config)
        universe_id = fingerprint(catalog, selected)
        eligible = sorted(k for k in selected if catalog[k]["option_eligible"]
                          and catalog[k]["quote_supported"] and catalog[k]["exchange"] in ("NSE","BSE"))
        now = datetime.now(IST)
        day = now.date().isoformat()
        identity = (day, stamp, universe_id)
        for old_key in list(_states):
            if _states[old_key]["identity"][0] != day:
                _states.pop(old_key)
        state = _states.get(key)
        if state is None or state["identity"] != identity:
            state = {"identity":identity, "book":DynamicSnapshotBook(day,eligible),
                     "at":-1e9, "error":None}
            _states[key] = state
        phase = session_phase(now)
        open_now = phase == "continuous"
        book = state["book"]
        if open_now and eligible and time.monotonic()-state["at"] >= INTERVAL:
            state["at"] = time.monotonic()
            quotes = {}
            try:
                for i in range(0,len(eligible),500):
                    if i:
                        await asyncio.sleep(1.1)
                    chunk = eligible[i:i+500]
                    response = await client.get_quote([catalog[k]["quote_key"] for k in chunk])
                    if not isinstance(response,dict):
                        raise ValueError("quote mapping invalid")
                    quotes.update({k:response.get(catalog[k]["quote_key"]) for k in chunk})
                if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                    raise HTTPException(409,"ACCOUNT_CHANGED")
                receipt = datetime.now(IST)
                if receipt.date().isoformat()!=day or session_phase(receipt)!="continuous":
                    book.missing_frame()
                else:
                    book.observe(quotes,receipt)
                state["error"] = None
            except HTTPException:
                book.missing_frame()
                raise
            except Exception:
                book.missing_frame()
                state["error"] = "BROKER_QUOTE_UNAVAILABLE"
        now = datetime.now(IST)
        rows = list(book.rows(now).values()) if open_now and session_phase(now)=="continuous" else []
        for row in rows:
            row["key"] = row["symbol"]
            row["symbol"] = catalog[row["key"]]["symbol"]
            row["watch_side"] = ("CE" if row["direction"]=="BUY" else "PE") if row["status"]=="WATCH" else None
        fresh = sum(r["data_eligible"] for r in rows)
        buys = sum(r["breadth_direction"]=="BUY" for r in rows)
        sells = sum(r["breadth_direction"]=="SELL" for r in rows)
        watches = [r for r in rows if r["status"]=="WATCH"]
        return {"session_date":day,"market_open":open_now,"universe_fingerprint":universe_id,
                "selected_count":len(selected),"scanner_count":len(eligible),
                "excluded_from_scanner_count":len(selected)-len(eligible),
                "fresh_count":fresh,"buy_count":buys,"sell_count":sells,
                "watch_count":len(watches),"watches":watches,"reason":state["error"],
                "research_only":True,"live_execution":False,"profitability_verified":False,
                "qualification":"Unvalidated rolling snapshot watches; not executable option signals. Non-equity sessions are catalog-only pending session-specific strategy validation."}
