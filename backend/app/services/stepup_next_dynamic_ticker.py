"""Broker-key adapter for the original StepUp Next ticker signal generator.

No quote-to-ticker conversion, inferred opening, or new signal mathematics.
Each listing has its own book so normalization cannot alias distinct listings.
An owner/account/session-bound collector must supply the actual ticker samples.
"""
from app.engines.stepup.engine import normalize_symbol, resolve_instrument_type
from app.services.stepup_next import StepUpNextBook, _price


class DynamicNextTickerBook:
    def __init__(self, day, catalog, plan):
        self.day = day
        self.books = {}
        self.token_to_key = {}
        self.unsupported = {}
        self.listing_identity = {}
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
            self.listing_identity[key]=(identity,token,kind,symbol)
        self.overflow = False

    def retain_continuous(self, previous):
        """Keep original opening/ladder state only for unchanged broker identities."""
        if previous.day!=self.day or previous.overflow:
            return set()
        retained=set()
        for key,identity in self.listing_identity.items():
            if previous.listing_identity.get(key)==identity:
                self.books[key]=previous.books[key]
                retained.add(identity[1])
        return retained

    def observe(self, token, sample):
        """Samples must be original ticker events, not HTTP/candle proxies."""
        if self.overflow or type(token) is not int or token not in self.token_to_key:
            return
        key = self.token_to_key[token]
        symbol, book = self.books[key]
        book.observe(symbol, sample)

    def invalidate_listing(self, token, reason, received_ms):
        """Invalidate only the seeded listing whose path became uncertain."""
        key=self.token_to_key.get(token)
        if key is None:
            return
        symbol,book=self.books[key]
        if symbol in book.symbols and symbol not in book.invalid:
            evidence=book.symbols[symbol]
            book.invalid[symbol]=reason
            book._settle_signals(symbol,evidence.price,received_ms,gap=True)

    def invalidate_seeded(self, reason, received_ms):
        """A disconnected feed cannot establish the missed ladder path."""
        for token in self.token_to_key:
            self.invalidate_listing(token,reason,received_ms)

    def observed_outcomes(self):
        """Original underlying outcome ledger, keyed by broker listing/transition."""
        outcomes={}
        for key,(symbol,book) in self.books.items():
            for record in book.signal_ledger.values():
                outcomes[(key,record["transitions"])]={
                    "outcome":record["outcome"],"outcome_at":record.get("outcome_at"),
                    "outcome_price":record.get("outcome_price")}
        return outcomes

    def path_coverage(self):
        """Separate opening capture from continuing valid ladder evidence."""
        seeded=0
        invalid_seeded=0
        invalid={}
        for key,(symbol,book) in self.books.items():
            evidence=book.symbols.get(symbol)
            seeded+=int(evidence is not None)
            reason=book.invalid.get(symbol)
            if reason is None and evidence is not None:
                reason=evidence.unavailable
            if reason is not None:
                invalid[key]=reason
                invalid_seeded+=int(evidence is not None)
        return {"ticker_supported":len(self.books),"ticker_seeded":seeded,
                "ticker_invalid_seeded":invalid_seeded,"ticker_invalid_paths":invalid}

    def snapshot(self, now, *, market_open, feed_blocked=False):
        rows = {}
        for key, (symbol, book) in self.books.items():
            result = book.snapshot(now, market_open=market_open,
                                   feed_blocked=feed_blocked or self.overflow,
                                   only_symbol=symbol)
            row=result["rows"][0]
            recorded=book.signal_ledger.get(f"{self.day}:{symbol}:{row['transitions']}")
            rows[key] = {**row, "symbol": key, "display_symbol": symbol,
                         "original_outcome":recorded.get("outcome") if recorded else None,
                         "original_qualified_at":recorded.get("qualified_at") if recorded else None}
        return {"rows": rows, "expected": len(self.books)+len(self.unsupported),
                "supported": len(self.books), "observed": sum(bool(b.symbols) for _, b in self.books.values()),
                "unsupported": dict(self.unsupported),
                "invalid": {key:book.invalid[symbol] for key,(symbol,book) in self.books.items() if symbol in book.invalid},
                "opening_missing": sum(not book.symbols for _,book in self.books.values()) if now.hour*60+now.minute>=9*60+16 else 0,
                "live_execution": False,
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
    state["ever_connected"]=True
    if datetime.fromtimestamp(unix_ms/1000,IST).date().isoformat()!=state["book"].day:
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
    continuity_tokens=set()
    if state is None or state["identity"] != identity or state["account"] != account_id:
        previous = state
        state = {"identity": identity, "account": account_id, "stamp": stamp,
                 "book": DynamicNextTickerBook(day, catalog, plan), "queue": deque(maxlen=_CAPACITY),
                 "subscribed": False, "ever_connected": False, "disconnect_pending": False}
        if previous and previous["account"] == account_id and previous["stamp"] == stamp:
            # An account preference edit must not erase the opening evidence of
            # the unchanged, continuously subscribed candidates.
            retained=state["book"].retain_continuous(previous["book"])
            if retained:
                continuity_tokens.update(retained)
                state["queue"].extend(item for item in previous["queue"] if item[0] in retained)
                state["ever_connected"]=previous.get("ever_connected",False)
                state["disconnect_pending"]=previous.get("disconnect_pending",False)
            removed = sorted(set(previous["book"].token_to_key) - set(state["book"].token_to_key))
            _collectors[user_id] = state
            if removed:
                await ticker_manager.release(user_id, removed, owner=OWNER)
        else:
            _collectors[user_id]=state
    tokens = list(state["book"].token_to_key)
    status = ticker_manager.status(user_id)
    subscribed = set(status.get("subscribed") or [])
    # Detect a lost subscription before an immediate subscribe can conceal it.
    # Only previously requested listings have an established path to protect.
    if state["subscribed"]:
        continuity_tokens.update(tokens)
    if continuity_tokens:
        missing=(continuity_tokens-subscribed if status.get("account_id")==account_id
                 else continuity_tokens)
        if missing:
            received=int(datetime.now(IST).timestamp()*1000)
            for token in sorted(missing):
                state["book"].invalidate_listing(token,"Ticker subscription missing; observed ladder path interrupted",received)
            queue=state["queue"]
            retained=[item for item in queue if item[0] not in missing]
            queue.clear()
            queue.extend(retained)
            state["subscribed"]=False
    # Conservative local per-socket budget; actual entitlement still requires verification.
    if subscribe and tokens and len(set(tokens)|subscribed)>3000:
        state["subscription_issue"]="SHARED_TICKER_CAPACITY_EXCEEDED"
        state["subscribed"]=False
        return state
    state["subscription_issue"]=None
    if subscribe and tokens and (not state["subscribed"] or status.get("account_id") != account_id
                                 or not set(tokens) <= subscribed):
        response = await ticker_manager.subscribe(user_id, tokens, mode="full", owner=OWNER)
        state["subscribed"] = response.get("ok") is True
    return state


def drain(user_id, state, now):
    from app.services.exchanges.kite import ticker_manager
    book = state["book"]
    queue = state["queue"]
    status = ticker_manager.status(user_id)
    blocked = (not state["subscribed"] or status.get("connected") is not True
               or status.get("account_id") != state["account"])
    connected=status.get("connected") is True and status.get("account_id")==state["account"]
    # Connection alone is insufficient: a shared stream can lose part of
    # our subscription without disconnecting. Do not bridge that missing path.
    missing=set(book.token_to_key)-set(status.get("subscribed") or []) if connected else set()
    if missing:
        blocked=True
        state["subscribed"]=False
        for token in sorted(missing):
            book.invalidate_listing(token,"Ticker subscription missing; observed ladder path interrupted",
                                    int(now.timestamp()*1000))
        # Remove even not-yet-due observations so a later resubscribe cannot
        # accidentally reuse queued observations from the interrupted path.
        retained=[item for item in queue if item[0] not in missing]
        queue.clear()
        queue.extend(retained)
    if connected:
        state["ever_connected"]=True
    elif state.get("ever_connected"):
        state["disconnect_pending"]=True
    if state.get("disconnect_pending"):
        # Discard ambiguous queued observations across the disconnect. Never
        # resume a seeded path from an unknown interval.
        book.invalidate_seeded("Ticker disconnected; observed ladder path interrupted",int(now.timestamp()*1000))
        queue.clear()
        state["disconnect_pending"]=False
    if book.overflow:
        book.invalidate_seeded("Ticker queue overflow; observed ladder path interrupted",int(now.timestamp()*1000))
        queue.clear()
    else:
        # Bound work to the ingress snapshot; late arrivals stay queued.
        boundary=int(now.timestamp()*1000)
        for _ in range(min(len(queue),10000)):
            if queue[0][3]>boundary:
                break
            token, tick, opening, received = queue.popleft()
            if token in missing:
                continue
            try:
                observe_record(book, token, tick, opening, received)
            except (ValueError, TypeError, OverflowError, KeyError):
                # A malformed observation interrupts only this listing's seeded path.
                book.invalidate_listing(token,"Invalid ticker observation; observed ladder path uncertain",received)
                continue
    # A processing backlog is not fresh evidence. Never publish partially drained state.
    return blocked or book.overflow or bool(queue and queue[0][3]<=int(now.timestamp()*1000))


def snapshot(user_id,state,now,*,market_open):
    blocked=drain(user_id,state,now)
    book=state["book"]
    result = book.snapshot(now, market_open=market_open, feed_blocked=blocked)
    result["feed_blocked"] = blocked
    result["queue_depth"] = len(state["queue"])
    result["subscription_issue"] = state.get("subscription_issue")
    return result


def observe_record(book, token, tick, opening, received):
    """Shared genuine ticker observation conversion for scanner and replay."""
    from app.services import stepup_signals
    receipt = datetime.fromtimestamp(received / 1000, IST)
    # Kite binary FULL packets supply Unix epoch seconds, not ISO strings.
    # Convert the actual source clocks; never substitute a receipt timestamp.
    tick=dict(tick)
    for field in ("last_trade_time","exchange_timestamp","timestamp"):
        value=tick.get(field)
        if type(value) is int:
            if value<=0:
                tick[field]=None
            else:
                tick[field]=datetime.fromtimestamp(value,IST).isoformat()
    hms, epoch, _, post = stepup_signals._extract_quote_timing(
        tick, book.day, receipt.strftime("%H:%M:%S"))
    if post:
        return
    # Do not silently discard malformed prices or impossible future source
    # clocks: a seeded path may have missed an executable stop or target.
    # Ordinary delayed last-trade observations retain the original lag policy.
    price = tick["last_price"]
    if not _price(price) or epoch * 1000 > received:
        raise ValueError("Invalid ticker price or future source clock")
    sample = SimpleNamespace(source="ticker", from_post_close_feed=False,
        received_ms=received, ts_s=epoch, hms=hms, ltp=price,
        session_open=opening)
    book.observe(token, sample)


async def prune(active):
    """Drop collectors outside the active account/session set."""
    from app.services.exchanges.kite import ticker_manager
    for user_id,state in list(_collectors.items()):
        if (user_id,state["account"],state["stamp"]) in active:
            continue
        _collectors.pop(user_id,None)
        status=ticker_manager.status(user_id)
        if status.get("account_id")==state["account"]:
            await ticker_manager.release(user_id,list(state["book"].token_to_key),owner=OWNER)


def drain_active(now):
    for user_id,state in list(_collectors.items()):
        drain(user_id,state,now)


def on_stream_status(user_id, account_id, connected):
    state=_collectors.get(user_id)
    if state is None or state["account"]!=str(account_id):
        return
    if connected:
        state["ever_connected"]=True
    elif state.get("ever_connected"):
        state["disconnect_pending"]=True
