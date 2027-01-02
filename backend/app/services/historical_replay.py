"""Read-only session replay. Each scheduler job owns its own in-memory cache."""
import asyncio
import math
from datetime import datetime, timedelta

from app.services.scan_scheduler import scheduler
from app.services.research_workspace import IST


class MinuteFeed:
    def __init__(self, client, start, end, authorize):
        self.client = client
        self.start = start
        self.end = end
        self.authorize = authorize
        self.cache = {}
        self.failures = 0

    async def get(self, token):
        if token in self.cache:
            return self.cache[token]
        await asyncio.sleep(.42)
        self.authorize()
        try:
            response = await self.client.get_historical(
                token, "minute", f"{self.start} 09:15:00", f"{self.end} 15:29:00", oi=True)
            bars = self.validate(response["candles"])
        except Exception:
            # Never expose broker exception text, fabricate missing bars or retry in a loop.
            self.failures += 1
            bars = {}
        self.cache[token] = bars
        return bars

    def validate(self, rows):
        bars = {}
        for row in rows:
            stamp = datetime.fromisoformat(row[0])
            if stamp.tzinfo is None:
                raise ValueError("Missing timezone")
            t = stamp.astimezone(IST)
            if not self.start <= t.date() <= self.end or not 555 <= t.hour*60+t.minute < 930:
                continue
            if t in bars or t.second or t.microsecond:
                raise ValueError("Ambiguous minute")
            if len(row) < 6 or not all(math.isfinite(x) and x > 0 for x in row[1:5]):
                continue
            if row[3] <= min(row[1], row[4]) <= max(row[1], row[4]) <= row[2]:
                bars[t] = row
        return bars


async def replay(account_scope, client, start, end, authorize, evaluate):
    """Serialize competing historical jobs independently of live service workers."""
    if not start <= end < datetime.now(IST).date() or end-start > timedelta(days=6):
        raise ValueError("Select up to seven completed calendar days")
    async with scheduler.on_demand(("kite-history", account_scope)):
        authorize()
        feed = MinuteFeed(client, start, end, authorize)
        try:
            result = await evaluate(feed)
            authorize()
            return dict(result, requested=len(feed.cache), failed=feed.failures)
        finally:
            feed.cache.clear()


def candle_crossing(legs, start, end, stop, target):
    """First observable crossing in [start,end). Never sum asynchronous extremes as a hit."""
    minute = timedelta(minutes=1)
    if not legs or not 0 < stop < target or start >= end or start.second or start.microsecond:
        raise ValueError("Invalid replay window or levels")
    while start < end:
        stamp = start.isoformat()
        if start + minute > end:
            return dict(status="insufficient_resolution", bar=stamp)
        rows = [leg.get(start) for leg in legs]
        if any(row is None for row in rows):
            return dict(status="missing_bar", bar=stamp)
        low, high = (sum(row[k] for row in rows) for k in (3, 2))
        if len(legs) > 1:
            if low <= stop or high >= target:
                return dict(status="unsynchronized_legs", bar=stamp)
        else:
            opening = rows[0][1]
            if opening <= stop or opening >= target:
                return dict(status="sl" if opening <= stop else "target", bar=stamp, at_open=True)
            if low <= stop and high >= target:
                return dict(status="ambiguous", bar=stamp)
            if low <= stop or high >= target:
                return dict(status="sl" if low <= stop else "target", bar=stamp, at_open=False)
        start += minute
    return dict(status="neither")


async def exact_replay(account_scope, authorize, load, evaluate):
    """A trusted loader supplies account-bound evidence. No fallback to minute bars."""
    async with scheduler.on_demand(("kite-history", account_scope)):
        authorize()
        evidence = await load(*account_scope)
        authorize()
        results = []
        for item in evidence:
            if (item.owner, item.account) != account_scope:
                raise PermissionError("Replay account mismatch")
            authorize()
            results.append(evaluate(item))
        authorize()
        return results
