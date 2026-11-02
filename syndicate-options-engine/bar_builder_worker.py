import asyncio
import logging
from datetime import datetime, timedelta, time as dtime
from typing import Dict, List, Optional
from kiteconnect import KiteConnect
from kite_bootstrapper import DynamicOptionChainManager, LIQUID_FO_UNIVERSE
from syndicate_kite_engine import (
    MarketBar, ActivePosition, TradeState, InstrumentCategory,
    QuantMathEngine, SyndicateStateMachine, KiteOrderRouter
)

logger = logging.getLogger("SyndicateBarWorker")

class DualFeedCandleState:
    def __init__(self, underlying: str, spot_token: int, fut_token: int):
        self.underlying = underlying
        self.spot_token = spot_token
        self.fut_token = fut_token
        self.spot_bars: List[MarketBar] = []
        self.fut_bars: List[MarketBar] = []
        self.daily_atr: float = 0.0
        self.day_spot_high: float = 0.0
        self.day_spot_low: float = 9999999.0
        self.current_bucket: Optional[datetime] = None
        self.spot_open = self.spot_high = self.spot_low = self.spot_close = 0.0
        self.fut_open = self.fut_high = self.fut_low = self.fut_close = 0.0
        self.fut_vwap = 0.0
        self.fut_oi = 0
        self.bucket_start_cum_vol: Optional[int] = None
        self.latest_cum_vol: int = 0

    def update_from_ticks(self, spot_tick: Optional[dict], fut_tick: Optional[dict], bucket_dt: datetime):
        if self.current_bucket != bucket_dt:
            if self.current_bucket is not None and self.spot_close > 0 and self.fut_close > 0:
                inc_vol = max(0, self.latest_cum_vol - (self.bucket_start_cum_vol or self.latest_cum_vol))
                self.spot_bars.append(MarketBar(self.current_bucket, self.spot_open, self.spot_high, self.spot_low, self.spot_close, 0, self.spot_close, 0))
                self.fut_bars.append(MarketBar(self.current_bucket, self.fut_open, self.fut_high, self.fut_low, self.fut_close, inc_vol, self.fut_vwap, self.fut_oi))
                if len(self.spot_bars) > 50:
                    self.spot_bars.pop(0)
                    self.fut_bars.pop(0)
            self.current_bucket = bucket_dt
            spx = float(spot_tick["last_price"]) if (spot_tick and "last_price" in spot_tick) else self.spot_close
            fpx = float(fut_tick["last_price"]) if (fut_tick and "last_price" in fut_tick) else self.fut_close
            self.spot_open = self.spot_high = self.spot_low = self.spot_close = spx
            self.fut_open = self.fut_high = self.fut_low = self.fut_close = fpx
            if fut_tick:
                self.bucket_start_cum_vol = int(fut_tick.get("volume_traded", self.latest_cum_vol))
                self.latest_cum_vol = self.bucket_start_cum_vol

        if spot_tick and "last_price" in spot_tick:
            px = float(spot_tick["last_price"])
            if px > 0:
                if self.spot_open == 0.0:
                    self.spot_open = self.spot_high = self.spot_low = px
                self.spot_high, self.spot_low, self.spot_close = max(self.spot_high, px), min(self.spot_low, px), px
                self.day_spot_high, self.day_spot_low = max(self.day_spot_high, px), min(self.day_spot_low, px)

        if fut_tick and "last_price" in fut_tick:
            fpx = float(fut_tick["last_price"])
            if fpx > 0:
                if self.fut_open == 0.0:
                    self.fut_open = self.fut_high = self.fut_low = fpx
                self.fut_high, self.fut_low, self.fut_close = max(self.fut_high, fpx), min(self.fut_low, fpx), fpx
            cum_vol = int(fut_tick.get("volume_traded", 0))
            if self.bucket_start_cum_vol is None and cum_vol > 0:
                self.bucket_start_cum_vol = cum_vol
            self.latest_cum_vol = cum_vol
            self.fut_vwap = float(fut_tick.get("average_trade_price", fpx))
            self.fut_oi = int(fut_tick.get("oi", 0))

class BarAggregatorWorker:
    def __init__(self, kite: KiteConnect, chain_mgr: DynamicOptionChainManager, fsm: SyndicateStateMachine, router: KiteOrderRouter, trading_capital: float = 500000.0):
        self.kite = kite
        self.chain_mgr = chain_mgr
        self.fsm = fsm
        self.router = router
        self.trading_capital = trading_capital
        self.running = False
        self.streams: Dict[str, DualFeedCandleState] = {
            name: DualFeedCandleState(name, spot_tok, chain_mgr.fut_tokens[name])
            for name, spot_tok in chain_mgr.spot_tokens.items() if name in chain_mgr.fut_tokens
        }

    async def seed_historical_bars(self):
        now = datetime.now()
        from_5m, from_daily = now - timedelta(days=5), now - timedelta(days=35)
        for name, state in self.streams.items():
            try:
                daily = await asyncio.to_thread(self.kite.historical_data, state.spot_token, from_daily, now, "day")
                state.daily_atr = QuantMathEngine.compute_atr(
                    [MarketBar(d["date"], d["open"], d["high"], d["low"], d["close"], d["volume"], d["close"], 0) for d in daily], 14
                )
                spot_5m = await asyncio.to_thread(self.kite.historical_data, state.spot_token, from_5m, now, "5minute")
                state.spot_bars = [MarketBar(d["date"], d["open"], d["high"], d["low"], d["close"], 0, d["close"], 0) for d in spot_5m[-30:]]
                fut_5m = await asyncio.to_thread(self.kite.historical_data, state.fut_token, from_5m, now, "5minute", oi=True)
                state.fut_bars = [MarketBar(d["date"], d["open"], d["high"], d["low"], d["close"], d["volume"], d["close"], d.get("oi", 0)) for d in fut_5m[-30:]]
                await asyncio.sleep(0.35)
            except Exception as e:
                logger.warning(f"Seed warning for {name}: {e}")

    async def run_forever(self):
        self.running = True
        last_bucket: Optional[datetime] = None
        while self.running:
            now = datetime.now()
            now_t = now.time()
            if dtime(9, 15) <= now_t <= dtime(15, 30):
                bucket = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
                for state in self.streams.values():
                    state.update_from_ticks(
                        self.chain_mgr.tick_cache.get(state.spot_token),
                        self.chain_mgr.tick_cache.get(state.fut_token),
                        bucket
                    )
                if last_bucket is not None and bucket > last_bucket:
                    for name, state in self.streams.items():
                        if len(state.spot_bars) >= 20 and len(state.fut_bars) >= 20:
                            await self.fsm.on_new_5m_bar(name, state.spot_bars[-1], state.fut_bars[-1], state.day_spot_high, state.day_spot_low)
                last_bucket = bucket
            await asyncio.sleep(0.25)
