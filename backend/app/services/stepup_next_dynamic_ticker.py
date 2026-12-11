"""Broker-key adapter for the original StepUp Next ticker signal generator.

No quote-to-ticker conversion, inferred opening, or new signal mathematics.
Each listing has its own book so normalization cannot alias distinct listings.
An owner/account/session-bound collector must supply the actual ticker samples.
"""
from app.engines.stepup.engine import normalize_symbol, resolve_instrument_type
from app.services.stepup_next import StepUpNextBook


class DynamicNextTickerBook:
    def __init__(self, day, catalog, plan):
        self.day = day
        self.books = {}
        self.token_to_key = {}
        self.unsupported = {}
        for identity, key in sorted(plan["candidates"].items()):
            item = catalog[key]
            kind = item["kind"]
            symbol = normalize_symbol(item["symbol"])
            token = item["instrument_token"]
            if item["key"] != key or item["quote_key"] != key or type(token) is not int or token <= 0:
                raise ValueError("invalid broker listing identity")
            if token in self.token_to_key:
                raise ValueError("ambiguous broker token")
            if kind not in ("stock", "index"):
                self.unsupported[key] = "UNSUPPORTED_INSTRUMENT_TYPE"
                continue
            try:
                resolve_instrument_type(symbol, kind)
            except ValueError:
                self.unsupported[key] = "NO_ORIGINAL_LADDER_POLICY"
                continue
            self.books[key] = (symbol, StepUpNextBook(day, instrument_types={symbol: kind}))
            self.token_to_key[token] = key
        self.overflow = False

    def observe(self, token, sample):
        """Samples must be original ticker events, not HTTP/candle proxies."""
        if self.overflow or type(token) is not int or token not in self.token_to_key:
            return
        key = self.token_to_key[token]
        symbol, book = self.books[key]
        book.observe(symbol, sample)

    def snapshot(self, now, *, market_open, feed_blocked=False):
        rows = {}
        for key, (symbol, book) in self.books.items():
            result = book.snapshot(now, market_open=market_open,
                                   feed_blocked=feed_blocked or self.overflow,
                                   only_symbol=symbol)
            rows[key] = {**result["rows"][0], "symbol": key, "display_symbol": symbol}
        return {"rows": rows, "expected": len(self.books)+len(self.unsupported),
                "supported": len(self.books), "observed": sum(bool(b.symbols) for _, b in self.books.values()),
                "unsupported": dict(self.unsupported), "live_execution": False,
                "source": "original_stepup_next_ticker"}


# Passive account-bound ingress; the ticker fan-out does no strategy work.
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo
from types import SimpleNamespace

IST = ZoneInfo("Asia/Kolkata")
OWNER = "stepup-next-dynamic"
_CAPACITY = 50000
_collectors = {}


def on_ticker_ticks(user_id, account_id, ticks, *, unix_ms):
    state = _collectors.get(user_id)
    if state is None or state["account"] != str(account_id) or state["book"].overflow:
        return
    queue = state["queue"]
    for tick in ticks:
        token = tick.get("instrument_token")
        if type(token) is not int or token not in state["book"].token_to_key:
            continue
        if len(queue) >= _CAPACITY:
            state["book"].overflow = True
            return
        # Copy only relevant broker fields. No disk/network I/O in ingress.
        ohlc = tick.get("ohlc")
        queue.append((token, {k: tick.get(k) for k in (
            "last_price", "last_trade_time", "exchange_timestamp", "timestamp")},
            ohlc.get("open") if isinstance(ohlc, dict) else None, unix_ms))


async def prepare(user_id, account_id, stamp, day, catalog, plan, identity, *, subscribe):
    from app.services.exchanges.kite import ticker_manager
    state = _collectors.get(user_id)
    if state is None or state["identity"] != identity or state["account"] != account_id:
        previous = state
        state = {"identity": identity, "account": account_id, "stamp": stamp,
                 "book": DynamicNextTickerBook(day, catalog, plan), "queue": deque(maxlen=_CAPACITY),
                 "subscribed": False}
        _collectors[user_id] = state
        if previous and previous["account"] == account_id and previous["stamp"] == stamp:
            removed = sorted(set(previous["book"].token_to_key) - set(state["book"].token_to_key))
            if removed:
                await ticker_manager.release(user_id, removed, owner=OWNER)
    tokens = list(state["book"].token_to_key)
    status = ticker_manager.status(user_id)
    subscribed = set(status.get("subscribed") or [])
    if subscribe and tokens and (not state["subscribed"] or status.get("account_id") != account_id
                                 or not set(tokens) <= subscribed):
        response = await ticker_manager.subscribe(user_id, tokens, mode="full", owner=OWNER)
        state["subscribed"] = response.get("ok") is True
    return state


def snapshot(user_id, state, now, *, market_open):
    from app.services import stepup_signals
    from app.services.exchanges.kite import ticker_manager
    book = state["book"]
    queue = state["queue"]
    status = ticker_manager.status(user_id)
    blocked = (not state["subscribed"] or status.get("connected") is not True
               or status.get("account_id") != state["account"])
    if book.overflow:
        queue.clear()
    else:
        # Bound work to the ingress snapshot; late arrivals stay queued.
        for _ in range(len(queue)):
            token, tick, opening, received = queue.popleft()
            try:
                receipt = datetime.fromtimestamp(received / 1000, IST)
                hms, epoch, _, post = stepup_signals._extract_quote_timing(
                    tick, book.day, receipt.strftime("%H:%M:%S"))
                # Retain the original generator’s observed ticker-clock policy,
                # including index ticks whose exchange clock is the observation.
                if post:
                    continue
                sample = SimpleNamespace(source="ticker", from_post_close_feed=False,
                    received_ms=received, ts_s=epoch, hms=hms,
                    ltp=tick["last_price"], session_open=opening)
                book.observe(token, sample)
            except (ValueError, TypeError, OverflowError, KeyError):
                # Invalid individual broker observations do not invalidate all peers.
                continue
    result = book.snapshot(now, market_open=market_open, feed_blocked=blocked)
    result["feed_blocked"] = blocked or book.overflow
    return result
