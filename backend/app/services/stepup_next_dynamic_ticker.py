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
