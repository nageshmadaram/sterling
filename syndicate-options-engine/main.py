"""
main.py
Complete FastAPI Server serving syndicate_signal_terminal.html
and bridging Zerodha Kite Connect API + Syndicate State Machine.
"""

import os
import time
import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Optional
import pandas as pd
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from kiteconnect import KiteConnect

from db_store import PositionStateStore
from paper_audit import PaperAuditEngine
from kite_bootstrapper import MorningBootstrapper, DynamicOptionChainManager
from syndicate_kite_engine import (
    KiteRateLimiter,
    KiteOrderRouter,
    SyndicateStateMachine,
    TradeState,
)
from bar_builder_worker import BarAggregatorWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SyndicateMain")

KITE_API_KEY = os.getenv("KITE_API_KEY", "")
KITE_API_SECRET = os.getenv("KITE_API_SECRET", "")
KITE_ACCESS_TOKEN = os.getenv("KITE_ACCESS_TOKEN", "")
PAPER_TRADING_MODE = os.getenv("PAPER_MODE", "true").lower() == "true"
DB_PATH = os.getenv("DB_PATH", "syndicate_state.db")
AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "syndicate_paper_audit.jsonl")
TRADING_CAPITAL = float(os.getenv("TRADING_CAPITAL", "500000"))

engine_state = {
    "kite": None,
    "api_key": KITE_API_KEY,
    "api_secret": KITE_API_SECRET,
    "access_token": KITE_ACCESS_TOKEN,
    "user_id": None,
    "chain_mgr": None,
    "router": None,
    "fsm": None,
    "bar_worker": None,
    "worker_task": None,
    "full_instruments_df": None,
    "manual_signals": [],
}


async def start_trading_pipeline(api_key: str, access_token: str):
    """Initializes or restarts the KiteTicker + 5m Bar Worker once authenticated."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    engine_state["kite"] = kite
    engine_state["api_key"] = api_key
    engine_state["access_token"] = access_token

    # Stop previous worker/websocket if re-authenticating
    if engine_state.get("bar_worker"):
        engine_state["bar_worker"].running = False
    if engine_state.get("worker_task"):
        engine_state["worker_task"].cancel()
    if engine_state.get("chain_mgr") and engine_state["chain_mgr"].kws.is_connected():
        engine_state["chain_mgr"].kws.close()

    state_store = PositionStateStore(db_path=DB_PATH)
    auditor = PaperAuditEngine(log_file=AUDIT_LOG_PATH)

    bootstrapper = MorningBootstrapper(kite=kite, db_path=DB_PATH)
    spot_tokens, fut_tokens, options_df = await asyncio.to_thread(bootstrapper.run_0845_bootstrap)

    loop = asyncio.get_running_loop()
    chain_mgr = DynamicOptionChainManager(
        api_key=api_key,
        access_token=access_token,
        spot_tokens=spot_tokens,
        fut_tokens=fut_tokens,
        options_df=options_df,
        loop=loop,
    )
    chain_mgr.start_websocket_thread()

    limiter = KiteRateLimiter(rate_per_sec=7)
    router = KiteOrderRouter(
        kite=kite,
        limiter=limiter,
        tick_cache=chain_mgr.tick_cache,
        paper_mode=PAPER_TRADING_MODE,
    )
    fsm = SyndicateStateMachine(
        router=router,
        instrument_df=options_df,
        state_store=state_store,
        auditor=auditor,
        get_live_spot_fn=chain_mgr.get_live_spot,
    )

    bar_worker = BarAggregatorWorker(
        kite=kite,
        chain_mgr=chain_mgr,
        fsm=fsm,
        router=router,
        trading_capital=TRADING_CAPITAL,
    )
    await bar_worker.seed_historical_bars()
    worker_task = asyncio.create_task(bar_worker.run_forever())

    engine_state["chain_mgr"] = chain_mgr
    engine_state["router"] = router
    engine_state["fsm"] = fsm
    engine_state["bar_worker"] = bar_worker
    engine_state["worker_task"] = worker_task
    logger.info("Syndicate Live Trading Pipeline initialized and running.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start automatically if credentials are already in environment variables
    if KITE_API_KEY and KITE_ACCESS_TOKEN and KITE_API_KEY != "your_api_key":
        try:
            await start_trading_pipeline(KITE_API_KEY, KITE_ACCESS_TOKEN)
        except Exception as e:
            logger.warning(f"Startup auto-connect skipped (use UI to configure Kite): {e}")
    yield
    if engine_state.get("bar_worker"):
        engine_state["bar_worker"].running = False
    if engine_state.get("chain_mgr") and engine_state["chain_mgr"].kws.is_connected():
        engine_state["chain_mgr"].kws.close()


app = FastAPI(title="Syndicate Options Execution Engine", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# 1. SERVE THE SINGLE-FILE HTML TERMINAL AT ROOT (/)
# ============================================================================

@app.get("/")
async def serve_terminal():
    return FileResponse("syndicate_signal_terminal.html")


# ============================================================================
# 2. KITE API CONFIGURATION, OAUTH CALLBACK & SYMBOL SEARCH TESTER
# ============================================================================

class KiteConfigPayload(BaseModel):
    api_key: str
    api_secret: str = ""
    access_token: str = ""
    request_token: str = ""


class OrderPayload(BaseModel):
    exchange: str
    tradingsymbol: str
    instrument_token: int
    quantity: int
    transaction_type: str = "BUY"


@app.post("/api/kite/configure")
async def configure_and_test_kite(payload: KiteConfigPayload):
    try:
        kite = KiteConnect(api_key=payload.api_key)
        final_token = payload.access_token

        if payload.api_secret:
            engine_state["api_secret"] = payload.api_secret

        # Exchange request_token -> access_token if user clicked Exchange button
        if payload.request_token:
            secret = payload.api_secret or engine_state.get("api_secret")
            if not secret:
                raise ValueError("API Secret is required to exchange a Request Token.")
            session = await asyncio.to_thread(
                kite.generate_session, payload.request_token, api_secret=secret
            )
            final_token = session["access_token"]

        if not final_token:
            raise ValueError("Provide either an Access Token or a Request Token + API Secret.")

        kite.set_access_token(final_token)
        profile = await asyncio.to_thread(kite.profile)
        margins = await asyncio.to_thread(kite.margins)
        avail_cash = margins.get("equity", {}).get("net", 0.0)
        engine_state["user_id"] = profile.get("user_id")

        # Load master instruments for instant search
        if engine_state.get("full_instruments_df") is None:
            logger.info("Downloading NFO, BFO, and NSE master instruments for search...")
            nfo = await asyncio.to_thread(kite.instruments, "NFO")
            bfo = await asyncio.to_thread(kite.instruments, "BFO")
            nse = await asyncio.to_thread(kite.instruments, "NSE")
            engine_state["full_instruments_df"] = pd.DataFrame(nfo + bfo + nse)

        # Start the background WebSocket & Scanner pipeline
        asyncio.create_task(start_trading_pipeline(payload.api_key, final_token))

        return {
            "status": "CONNECTED",
            "user_id": profile.get("user_id"),
            "user_name": profile.get("user_name"),
            "available_margin": avail_cash,
            "access_token": final_token,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/kite/callback")
async def kite_oauth_callback(request_token: str, status: str = ""):
    if status != "success" or not request_token:
        raise HTTPException(status_code=400, detail="Kite login failed or cancelled.")

    api_key = engine_state.get("api_key") or KITE_API_KEY
    api_secret = engine_state.get("api_secret") or KITE_API_SECRET
    kite = KiteConnect(api_key=api_key)
    session = await asyncio.to_thread(kite.generate_session, request_token, api_secret=api_secret)
    access_token = session["access_token"]

    asyncio.create_task(start_trading_pipeline(api_key, access_token))
    return RedirectResponse(url="/")


@app.get("/api/kite/search")
async def search_kite_symbols(q: str, exchange: str = "ALL"):
    kite: Optional[KiteConnect] = engine_state.get("kite")
    df: Optional[pd.DataFrame] = engine_state.get("full_instruments_df")
    if not kite or df is None or df.empty:
        raise HTTPException(status_code=400, detail="Connect and verify your Kite API first.")

    sub = df.copy()
    if exchange != "ALL":
        sub = sub[sub["exchange"] == exchange]

    for token in q.upper().split():
        sub = sub[
            sub["tradingsymbol"].astype(str).str.contains(token, na=False) |
            sub["name"].astype(str).str.contains(token, na=False)
        ]

    matches = sub.head(15).copy()
    if matches.empty:
        return {"results": []}

    quote_keys = [f"{r['exchange']}:{r['tradingsymbol']}" for _, r in matches.iterrows()]
    quotes = await asyncio.to_thread(kite.quote, quote_keys)

    results = []
    for _, row in matches.iterrows():
        key = f"{row['exchange']}:{row['tradingsymbol']}"
        q_data = quotes.get(key, {})
        depth = q_data.get("depth", {})
        bid = depth.get("buy", [{}])[0].get("price", 0.0) if depth.get("buy") else 0.0
        ask = depth.get("sell", [{}])[0].get("price", 0.0) if depth.get("sell") else 0.0

        results.append({
            "exchange": row["exchange"],
            "tradingsymbol": row["tradingsymbol"],
            "name": row["name"],
            "instrument_token": int(row["instrument_token"]),
            "instrument_type": row["instrument_type"],
            "strike": float(row["strike"] or 0),
            "lot_size": int(row["lot_size"] or 1),
            "expiry": str(row["expiry"]) if pd.notna(row["expiry"]) else "",
            "last_price": q_data.get("last_price", 0.0),
            "bid": bid,
            "ask": ask,
        })

    return {"results": results}


# ============================================================================
# 3. LIVE SIGNALS FEED & ORDER EXECUTION ENDPOINTS
# ============================================================================

@app.post("/api/signals/publish")
async def publish_manual_signal(signal_data: dict):
    signal_data["id"] = f"LIVE-{int(time.time())}"
    signal_data["probationLeftSec"] = 900
    engine_state["manual_signals"].insert(0, signal_data)
    return {"status": "PUBLISHED", "signal": signal_data}


@app.get("/api/live-signals")
async def get_live_signals():
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    live_list = list(engine_state.get("manual_signals", []))

    if fsm and chain_mgr and router:
        for _, pos in fsm.active_positions.items():
            if pos.state == TradeState.CLOSED:
                continue

            opt_type = "CE" if pos.direction == "BULL" else "PE"
            opt_tick = chain_mgr.tick_cache.get(pos.long_opt_token, {})
            live_ltp = opt_tick.get("last_price", pos.entry_opt_price)
            _, _, spread_pct = router.get_l1_book(pos.long_opt_token)

            entry_low = round(pos.entry_opt_price * 0.98, 1)
            entry_high = round(pos.entry_opt_price * 1.02, 1)
            opt_sl = round(max(0.5, pos.entry_opt_price - (1.2 * pos.atr_15m * abs(pos.delta))), 1)
            t1 = round(pos.entry_opt_price + (2.0 * pos.atr_15m * abs(pos.delta)), 1)
            t2 = round(pos.entry_opt_price + (3.0 * pos.atr_15m * abs(pos.delta)), 1)

            mode_map = {
                "PROBATION": "Scalping",
                "SESSION_TREND": "Intraday",
                "SWING_SPREAD": "Swing",
            }
            elapsed_sec = int(time.time() - pos.entry_time)
            probation_left = max(0, 900 - elapsed_sec) if pos.state == TradeState.PROBATION else 0

            live_list.append({
                "id": pos.trade_id,
                "mode": mode_map.get(pos.state.value, "Intraday"),
                "segment": "INDEX" if pos.category.value == "INDEX_OPT" else "STOCK",
                "symbol": pos.underlying,
                "tradingsymbol": pos.long_opt_symbol,
                "exchange": pos.exchange,
                "instrument_token": pos.long_opt_token,
                "strike": pos.long_opt_symbol,
                "optType": opt_type,
                "entryLow": entry_low,
                "entryHigh": entry_high,
                "ltp": live_ltp,
                "sl": opt_sl,
                "targetLow": t1,
                "targetHigh": t2,
                "lotSize": pos.lot_size,
                "spotLevel": f"Spot SL Anchor: ₹{pos.synthetic_spot_sl}",
                "er": 0.55,
                "spreadPct": spread_pct if spread_pct < 100 else 0.0,
                "probationLeftSec": probation_left,
                "note": f"State: {pos.state.value} | DTE: {pos.dte}d",
            })

    return {
        "connected": bool(chain_mgr and chain_mgr.kws.is_connected()),
        "signals": live_list,
    }


@app.post("/api/kite/order")
async def place_manual_limit_chase_order(payload: OrderPayload):
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    if not router or not chain_mgr:
        raise HTTPException(status_code=400, detail="Kite engine not connected yet.")

    if payload.instrument_token not in chain_mgr.subscribed_option_tokens and chain_mgr.kws.is_connected():
        chain_mgr.kws.subscribe([payload.instrument_token])
        chain_mgr.kws.set_mode(chain_mgr.kws.MODE_FULL, [payload.instrument_token])
        await asyncio.sleep(0.35)

    filled_qty, avg_px = await router.execute_pegged_limit_chase(
        exchange=payload.exchange,
        tradingsymbol=payload.tradingsymbol,
        token=payload.instrument_token,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        max_spread_pct=1.0,
    )
    if filled_qty <= 0:
        raise HTTPException(status_code=400, detail="Order aborted (spread too wide or unfilled).")
    return {"status": "FILLED", "filled_quantity": filled_qty, "avg_price": avg_px}


@app.get("/health")
async def health_check():
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    return {
        "status": "ONLINE",
        "kite_authenticated": engine_state.get("kite") is not None,
        "user_id": engine_state.get("user_id"),
        "paper_mode": PAPER_TRADING_MODE,
        "websocket_connected": bool(chain_mgr and chain_mgr.kws.is_connected()),
    }

    