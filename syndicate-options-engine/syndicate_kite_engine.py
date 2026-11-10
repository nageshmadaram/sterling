import asyncio
import time
import logging
from datetime import datetime, time as dtime
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Callable
import pandas as pd
from kiteconnect import KiteConnect
from kiteconnect.exceptions import KiteException
from paper_audit import PaperAuditEngine, TradeTelemetry

logger = logging.getLogger("SyndicateKiteEngine")

class TradeState(str, Enum):
    PRE_TRADE = "PRE_TRADE"
    ENTERING = "ENTERING"
    PROBATION = "PROBATION"
    SESSION_TREND = "SESSION_TREND"
    SWING_SPREAD = "SWING_SPREAD"
    EXITING = "EXITING"
    CLOSED = "CLOSED"

class InstrumentCategory(str, Enum):
    INDEX_OPT = "INDEX_OPT"
    STOCK_OPT = "STOCK_OPT"

@dataclass
class MarketBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: float
    oi: int

@dataclass
class ActivePosition:
    trade_id: str
    underlying: str
    category: InstrumentCategory
    sector: str
    direction: str
    state: TradeState
    spot_token: int
    fut_token: int
    long_opt_token: int
    long_opt_symbol: str
    exchange: str
    dte: int
    lot_size: int
    lots: int
    quantity: int
    entry_spot: float
    entry_opt_price: float
    atr_15m: float
    daily_atr: float
    delta: float
    synthetic_spot_sl: float
    exchange_sl_order_id: Optional[str] = None
    bars_in_probation: int = 0
    partial_booked: bool = False
    short_opt_token: Optional[int] = None
    short_opt_symbol: Optional[str] = None
    short_opt_entry_price: Optional[float] = None
    entry_time: float = field(default_factory=time.time)

class KiteRateLimiter:
    def __init__(self, rate_per_sec: int = 7):
        self.rate = rate_per_sec
        self.tokens = float(rate_per_sec)
        self.last_refill = time.monotonic()
        self.lock = asyncio.Lock()
        self.order_mod_counts: Dict[str, int] = {}

    async def acquire(self, order_id_for_mod: Optional[str] = None) -> bool:
        async with self.lock:
            if order_id_for_mod:
                count = self.order_mod_counts.get(order_id_for_mod, 0)
                if count >= 20:
                    return False
            now = time.monotonic()
            elapsed = now - self.last_refill
            self.tokens = min(self.rate, self.tokens + elapsed * self.rate)
            self.last_refill = now
            if self.tokens < 1.0:
                await asyncio.sleep((1.0 - self.tokens) / self.rate)
                self.tokens = 0.0
                self.last_refill = time.monotonic()
            else:
                self.tokens -= 1.0
            if order_id_for_mod:
                self.order_mod_counts[order_id_for_mod] = self.order_mod_counts.get(order_id_for_mod, 0) + 1
            return True

class QuantMathEngine:
    @staticmethod
    def kaufman_efficiency_ratio(closes: List[float], period: int = 10) -> float:
        if len(closes) < period + 1:
            return 0.0
        window = closes[-(period + 1):]
        net_change = abs(window[-1] - window[0])
        sum_vol = sum(abs(window[i] - window[i - 1]) for i in range(1, len(window)))
        return round(net_change / sum_vol, 4) if sum_vol > 0 else 0.0

    @staticmethod
    def compute_atr(bars: List[MarketBar], period: int = 14) -> float:
        if len(bars) < period + 1:
            return 0.0
        trs = [
            max(bars[i].high - bars[i].low, abs(bars[i].high - bars[i - 1].close), abs(bars[i].low - bars[i - 1].close))
            for i in range(1, len(bars))
        ]
        return round(sum(trs[-period:]) / period, 4)

    @staticmethod
    def compute_clv(current_price: float, day_high: float, day_low: float) -> float:
        rng = day_high - day_low
        return round((current_price - day_low) / rng, 4) if rng > 0 else 0.5

    @staticmethod
    def fractional_kelly_lots(
        capital: float, max_risk_pct: float, atr_spot: float, delta: float, lot_size: int,
        win_prob: float = 0.46, payoff_ratio: float = 2.4, kelly_fraction: float = 0.20
    ) -> int:
        raw_kelly = win_prob - ((1.0 - win_prob) / payoff_ratio)
        safe_kelly_pct = max(0.001, min(max_risk_pct, raw_kelly * kelly_fraction))
        rupee_risk_budget = capital * safe_kelly_pct
        option_stop_points = max(1.0, (1.2 * atr_spot) * abs(delta))
        risk_per_lot = option_stop_points * lot_size
        lots = int(rupee_risk_budget // risk_per_lot)
        return max(1, lots) if rupee_risk_budget >= (risk_per_lot * 0.8) else 0

class KiteOrderRouter:
    def __init__(self, kite: KiteConnect, limiter: KiteRateLimiter, tick_cache: Dict[int, dict], paper_mode: bool = True):
        # Independent defense-in-depth: even direct users of this legacy
        # module cannot instantiate a non-paper broker order router. The
        # canonical Sterling pipeline owns all live order authorization.
        if paper_mode is not True:
            raise RuntimeError(
                "Legacy Syndicate broker order router is paper-only; "
                "real-money order routing is not authorized"
            )
        self.kite = kite
        self.limiter = limiter
        self.tick_cache = tick_cache
        self.paper_mode = paper_mode

    def get_l1_book(self, token: int) -> Tuple[float, float, float]:
        tick = self.tick_cache.get(token)
        if not tick or "depth" not in tick:
            return 0.0, 0.0, 999.0
        try:
            best_bid = tick["depth"]["buy"][0]["price"]
            best_ask = tick["depth"]["sell"][0]["price"]
            if best_bid <= 0 or best_ask <= 0:
                return 0.0, 0.0, 999.0
            mid = (best_bid + best_ask) / 2.0
            return best_bid, best_ask, round(((best_ask - best_bid) / mid) * 100.0, 4)
        except (KeyError, IndexError):
            return 0.0, 0.0, 999.0

    async def execute_pegged_limit_chase(
        self, exchange: str, tradingsymbol: str, token: int, transaction_type: str, quantity: int, max_spread_pct: float
    ) -> Tuple[int, float]:
        if self.paper_mode is not True:
            raise RuntimeError("Legacy order router must remain paper-only")
        bid, ask, spread_pct = self.get_l1_book(token)
        if spread_pct > max_spread_pct and not self.paper_mode:
            return 0, 0.0

        if self.paper_mode:
            await asyncio.sleep(0.1)
            if bid > 0 and ask > 0:
                fill_px = round(ask + 0.05, 2) if transaction_type == "BUY" else round(max(0.05, bid - 0.05), 2)
            else:
                tick = self.tick_cache.get(token, {})
                fill_px = float(tick.get("last_price", 20.0))
            return quantity, fill_px

        mid_price = round(round(((bid + ask) / 2.0) / 0.05) * 0.05, 2)
        await self.limiter.acquire()
        try:
            order_id = await asyncio.to_thread(
                self.kite.place_order, variety=self.kite.VARIETY_REGULAR, exchange=exchange,
                tradingsymbol=tradingsymbol, transaction_type=transaction_type, quantity=quantity,
                product=self.kite.PRODUCT_NRML, order_type=self.kite.ORDER_TYPE_LIMIT, price=mid_price
            )
        except KiteException as e:
            logger.error(f"Order failed: {e}")
            return 0, 0.0

        await asyncio.sleep(2.5)
        filled_qty, avg_px, status = await self._check_order_status(order_id)
        if status == "COMPLETE":
            return filled_qty, avg_px

        bid, ask, _ = self.get_l1_book(token)
        chase_price = round(ask + 0.05, 2) if transaction_type == "BUY" else round(max(0.05, bid - 0.05), 2)
        if await self.limiter.acquire(order_id_for_mod=order_id):
            try:
                await asyncio.to_thread(
                    self.kite.modify_order, variety=self.kite.VARIETY_REGULAR, order_id=order_id, price=chase_price
                )
            except KiteException:
                pass

        await asyncio.sleep(2.5)
        filled_qty, avg_px, status = await self._check_order_status(order_id)
        if status != "COMPLETE":
            await self.limiter.acquire()
            try:
                await asyncio.to_thread(self.kite.cancel_order, variety=self.kite.VARIETY_REGULAR, order_id=order_id)
            except KiteException:
                pass
            filled_qty, avg_px, _ = await self._check_order_status(order_id)
        return filled_qty, avg_px

    async def _check_order_status(self, order_id: str) -> Tuple[int, float, str]:
        try:
            history = await asyncio.to_thread(self.kite.order_history, order_id=order_id)
            latest = history[-1]
            return latest["filled_quantity"], latest["average_price"], latest["status"]
        except KiteException:
            return 0, 0.0, "UNKNOWN"

    async def place_exchange_sl_airbag(self, pos: ActivePosition) -> Optional[str]:
        if self.paper_mode is not True:
            raise RuntimeError("Legacy protective order router must remain paper-only")
        if pos.category != InstrumentCategory.INDEX_OPT or self.paper_mode:
            return "PAPER_SL_ID"
        max_opt_drop = 2.0 * pos.atr_15m * abs(pos.delta)
        trigger_px = round(max(1.0, pos.entry_opt_price - max_opt_drop), 1)
        limit_px = round(max(0.5, trigger_px * 0.96), 1)
        await self.limiter.acquire()
        try:
            return await asyncio.to_thread(
                self.kite.place_order, variety=self.kite.VARIETY_REGULAR, exchange=pos.exchange,
                tradingsymbol=pos.long_opt_symbol, transaction_type=self.kite.TRANSACTION_TYPE_SELL,
                quantity=pos.quantity, product=self.kite.PRODUCT_NRML,
                order_type=self.kite.ORDER_TYPE_SL, price=limit_px, trigger_price=trigger_px
            )
        except KiteException:
            return None

    async def atomic_320pm_spread_lock(self, pos: ActivePosition, otm_symbol: str, otm_token: int) -> bool:
        max_otm_spread = 0.30 if pos.category == InstrumentCategory.INDEX_OPT else 0.45
        filled_qty, avg_px = await self.execute_pegged_limit_chase(
            pos.exchange, otm_symbol, otm_token, "SELL", pos.quantity, max_otm_spread
        )
        if filled_qty == pos.quantity:
            pos.short_opt_symbol = otm_symbol
            pos.short_opt_token = otm_token
            pos.short_opt_entry_price = avg_px
            pos.state = TradeState.SWING_SPREAD
            return True
        if filled_qty > 0:
            await self.execute_pegged_limit_chase(pos.exchange, otm_symbol, otm_token, "BUY", filled_qty, 5.0)
        return False

    async def safe_close_position(self, pos: ActivePosition):
        pos.state = TradeState.EXITING
        if pos.short_opt_symbol and pos.short_opt_token:
            await self.execute_pegged_limit_chase(
                pos.exchange, pos.short_opt_symbol, pos.short_opt_token, "BUY", pos.quantity, 5.0
            )
        await self.execute_pegged_limit_chase(
            pos.exchange, pos.long_opt_symbol, pos.long_opt_token, "SELL", pos.quantity, 5.0
        )
        pos.state = TradeState.CLOSED

class SyndicateStateMachine:
    def __init__(
        self, router: KiteOrderRouter, instrument_df: pd.DataFrame,
        state_store=None, auditor: Optional[PaperAuditEngine] = None,
        get_live_spot_fn: Optional[Callable[[str], float]] = None
    ):
        self.router = router
        self.instruments = instrument_df
        self.state_store = state_store
        self.auditor = auditor
        self.get_live_spot_fn = get_live_spot_fn
        self.active_positions: Dict[str, ActivePosition] = {}
        if self.state_store:
            self.active_positions = self.state_store.load_open_positions()

    def persist(self, pos: ActivePosition):
        if self.state_store:
            self.state_store.upsert_position(pos)

    def check_portfolio_heat(self, category: InstrumentCategory, sector: str) -> bool:
        open_pos = [p for p in self.active_positions.values() if p.state != TradeState.CLOSED]
        if category == InstrumentCategory.INDEX_OPT:
            return not any(p.category == InstrumentCategory.INDEX_OPT for p in open_pos)
        stock_pos = [p for p in open_pos if p.category == InstrumentCategory.STOCK_OPT]
        return len(stock_pos) < 2 and not any(p.sector == sector for p in stock_pos)

    async def on_new_5m_bar(self, underlying: str, spot_bar: MarketBar, fut_bar: MarketBar, day_high: float, day_low: float):
        for _, pos in list(self.active_positions.items()):
            if pos.underlying != underlying or pos.state in (TradeState.CLOSED, TradeState.EXITING):
                continue
            sign = 1.0 if pos.direction == "BULL" else -1.0
            atr_move = ((spot_bar.close - pos.entry_spot) * sign) / max(0.01, pos.atr_15m)

            if (pos.direction == "BULL" and spot_bar.close <= pos.synthetic_spot_sl) or \
               (pos.direction == "BEAR" and spot_bar.close >= pos.synthetic_spot_sl):
                await self.router.safe_close_position(pos)
                self.persist(pos)
                continue

            if pos.state == TradeState.PROBATION:
                pos.bars_in_probation += 1
                target_fast = 0.50 if pos.category == InstrumentCategory.INDEX_OPT else 0.60
                holding_vwap = (fut_bar.close >= fut_bar.vwap) if pos.direction == "BULL" else (fut_bar.close <= fut_bar.vwap)
                if pos.bars_in_probation == 3:
                    if atr_move >= target_fast:
                        pos.state = TradeState.SESSION_TREND
                    elif not (atr_move >= -0.30 and holding_vwap):
                        await self.router.safe_close_position(pos)
                elif pos.bars_in_probation >= 5:
                    if atr_move >= target_fast:
                        pos.state = TradeState.SESSION_TREND
                    else:
                        await self.router.safe_close_position(pos)
                self.persist(pos)
