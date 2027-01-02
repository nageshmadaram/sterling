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
