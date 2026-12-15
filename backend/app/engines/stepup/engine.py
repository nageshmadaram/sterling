"""StepUp open-anchored intraday ladder and stop-reversal strategy engine (V4).

Pure deterministic domain logic with zero I/O or order placement.
Computes open-anchored ladder targets, price-band initial stop-losses,
static stop-loss reversals, and exact PHP-compatible dual-table projection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Iterable, Literal, Mapping, Optional

Direction = Literal["BUY", "SELL"]
InstrumentType = Literal["stock", "index"]

INDEX_ALIASES: dict[str, str] = {
    "NIFTY 50": "NIFTY",
    "NIFTY50": "NIFTY",
    "NIFTY BANK": "BANKNIFTY",
}

INDEX_ORDER: dict[str, int] = {
    "NIFTY": 0,
    "BANKNIFTY": 1,
    "SENSEX": 2,
}

INDEX_STOP_DISTANCES: dict[str, Decimal] = {
    "NIFTY": Decimal("25"),
    "BANKNIFTY": Decimal("60"),
    "SENSEX": Decimal("60"),
}

KNOWN_EQUITIES: tuple[str, ...] = (
    "ABB", "ADANIENSOL", "ADANIENT", "ADANIGREEN", "ADANIPORTS", "ASIANPAINT",
    "AXISBANK", "BAJAJFINSV", "BAJFINANCE", "BHARTIARTL", "BSE", "COFORGE",
    "DLF", "EICHERMOT", "HAL", "HCLTECH", "HDFCBANK", "HINDALCO", "HINDZINC",
    "ICICIBANK", "INDUSINDBK", "INFY", "JINDALSTEL", "JSWSTEEL", "LT", "M&M",
    "MARUTI", "MCX", "PAYTM", "RELIANCE", "SBIN", "SRF", "SUNPHARMA",
    "SUPREMEIND", "TCS", "TECHM", "TITAN", "TVSMOTOR", "VOLTAS",
)
_EQUITIES_SET: frozenset[str] = frozenset(KNOWN_EQUITIES)

# Maps canonical StepUp symbol -> (exchange, kite_tradingsymbol, instrument_type).
KITE_SYMBOL_MAP: dict[str, tuple[str, str, InstrumentType]] = {
    "NIFTY": ("NSE", "NIFTY 50", "index"),
    "BANKNIFTY": ("NSE", "NIFTY BANK", "index"),
    "SENSEX": ("BSE", "SENSEX", "index"),
    **{sym: ("NSE", sym, "stock") for sym in KNOWN_EQUITIES},
}

STEPUP_UNIVERSE_42: tuple[str, ...] = ("NIFTY", "BANKNIFTY", "SENSEX", *KNOWN_EQUITIES)

# Inclusive upper-bound entry bands -> initial stop distance in points.
EQUITY_STOP_BANDS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("600"), Decimal("3")),
    (Decimal("800"), Decimal("4")),
    (Decimal("900"), Decimal("5")),
    (Decimal("1500"), Decimal("6")),
    (Decimal("2000"), Decimal("7")),
    (Decimal("4000"), Decimal("8")),
    (Decimal("5000"), Decimal("10")),
    (Decimal("6000"), Decimal("13")),
    (Decimal("10000"), Decimal("17")),
    (Decimal("Infinity"), Decimal("18")),
)

# Verified V4 open-anchored ladder coefficients (includes index[+3] bounded > 0.0058266).
V4_FACTORS: dict[InstrumentType, dict[int, Decimal]] = {
    "stock": {
        -5: Decimal("-0.0472"),
        -4: Decimal("-0.037"),
        -3: Decimal("-0.02625"),
        -2: Decimal("-0.01865"),
        -1: Decimal("-0.00935"),
        1: Decimal("0.00935"),
        2: Decimal("0.01865"),
        3: Decimal("0.02665"),
        4: Decimal("0.038"),
        5: Decimal("0.049"),
    },
    "index": {
        -3: Decimal("-0.00649"),
        -2: Decimal("-0.004595"),
        -1: Decimal("-0.0023"),
        1: Decimal("0.0023"),
        2: Decimal("0.0046"),
        3: Decimal("0.00649"),
    },
}


class UnsupportedInstrumentError(ValueError):
    """Raised when symbol category or index stop constant is unsupported."""


def normalize_symbol(symbol: str) -> str:
    """Normalize display symbol and index aliases into canonical uppercase form."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a nonempty string")
    cleaned = " ".join(symbol.upper().split())
    return INDEX_ALIASES.get(cleaned, cleaned)


def resolve_instrument_type(
    symbol: str, explicit_type: Optional[InstrumentType] = None
) -> InstrumentType:
    """Resolve instrument category, failing closed on unknown unannotated symbols."""
    sym = normalize_symbol(symbol)
    if explicit_type not in (None, "stock", "index"):
        raise UnsupportedInstrumentError(f"Unsupported instrument_type: {explicit_type!r}")
    if sym in INDEX_STOP_DISTANCES:
        if explicit_type == "stock":
            raise UnsupportedInstrumentError(f"Known index {sym} cannot be declared a stock")
        return "index"
    if explicit_type == "index":
        raise UnsupportedInstrumentError(f"No calibrated stop distance for index {sym}")
    if sym not in _EQUITIES_SET and explicit_type is None:
        raise UnsupportedInstrumentError(f"Unknown StepUp symbol {sym}")
    return "stock"


def level_label(level_index: int) -> str:
    """Convert signed rung offset (-3..+5) into canonical level label."""
    if level_index == 0:
        return "open"
    return ("high" if level_index > 0 else "low") + str(abs(level_index))


def parse_level_index(label: str) -> int:
    """Parse canonical level label ('open', 'highN', 'lowN') into signed index."""
    low = label.strip().lower()
    if low == "open":
        return 0
    if low.startswith("high") and low[4:].isdigit():
        return int(low[4:])
    if low.startswith("low") and low[3:].isdigit():
        return -int(low[3:])
    raise ValueError(f"Unrecognized ladder label: {label!r}")


def format_decimal(value: Decimal) -> str:
    """Format Decimal without scientific notation or redundant trailing zeroes."""
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _to_decimal(val: Decimal | str | float | int, field: str) -> Decimal:
    try:
        d = Decimal(str(val))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a finite positive number") from exc
    if not d.is_finite() or d <= 0:
        raise ValueError(f"{field} must be a finite positive number")
    return d


def compute_level(
    session_open: Decimal | str | float | int,
    level_index: int,
    instrument_type: InstrumentType,
) -> Decimal:
    """Compute open-anchored ladder level; raises KeyError outside V4 bounds."""
    opening = _to_decimal(session_open, "session_open")
    if level_index == 0:
        return opening
    factor = V4_FACTORS[instrument_type][level_index]
    return (opening * (Decimal(1) + factor)).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def compute_stop_distance(
    symbol: str,
    entry_price: Decimal | str | float | int,
    explicit_type: Optional[InstrumentType] = None,
) -> Decimal:
    """Resolve static stop-loss point distance D from index table or equity bands."""
    sym = normalize_symbol(symbol)
    itype = resolve_instrument_type(sym, explicit_type)
    px = _to_decimal(entry_price, "entry_price")
    if itype == "index":
        return INDEX_STOP_DISTANCES[sym]
    for cap, distance in EQUITY_STOP_BANDS:
        if px <= cap:
            return distance
    raise AssertionError("Unreachable: final band cap is Infinity")


def format_last_status(
    event_kind: Literal["open_init", "stop_reversal", "target_advance"],
    *,
    direction: Direction,
    entry_price: Decimal,
    entry_level: str,
    trigger_ltp: Decimal,
    ts: str,
    php_quirks: bool = True,
) -> str:
    """Format Last signal status matching ymad5new.php conventions."""
    px_entry = format_decimal(entry_price)
    px_ltp = format_decimal(trigger_ltp)
    if event_kind == "open_init":
        return f"bought at:{px_entry} {ts}" if direction == "BUY" else f"sold at:{px_entry} {ts}"
    if event_kind == "target_advance":
        if direction == "BUY":
            sep = ":" if (php_quirks and entry_level == "low1") else " :"
            return f"Buy/target{sep}{px_entry}"
        suffix = f" at:{ts}" if (php_quirks and entry_level == "low1") else ""
        return f"Sell/ target at{px_entry}{suffix}"
    prev_dir = "sell" if direction == "BUY" else "buy"
    if php_quirks and prev_dir == "buy":
        if entry_level == "open":
            return f"buy/stoploss at {px_ltp}"
        if entry_level in ("low1", "low2"):
            return f"buy stoploss at{px_ltp}"
    return f"{prev_dir}/stoploss at{px_ltp}"


def _positive_float(value: Any) -> Optional[float]:
    try:
        f = float(value)
        return f if math.isfinite(f) and f > 0 and not isinstance(value, bool) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _validate_clock(session_date: str, ts: str) -> None:
    if not isinstance(session_date, str) or date.fromisoformat(session_date).isoformat() != session_date:
        raise ValueError("Invalid session date")
    if not isinstance(ts, str) or time.fromisoformat(ts).isoformat() != ts or len(ts) != 8:
        raise ValueError("Invalid observation clock")


def compute_quote_display(ltp: float | None, prev_close: float | None) -> dict[str, float | None]:
    """Compute change and percentage change using MarketMaddy's round((ltp - prev_close)/ltp * 100, 2)."""
    ltp, prev_close = _positive_float(ltp), _positive_float(prev_close)
    if ltp is None:
        return {"ltp": None, "chg": None, "pct_chg": None}
    if prev_close is None or prev_close <= 0:
        return {"ltp": round(float(ltp), 2), "chg": None, "pct_chg": None}
    chg = round(float(ltp) - float(prev_close), 2)
    pct_chg = (ltp - prev_close) / ltp * 100.0
    return {"ltp": round(ltp, 2), "chg": chg if math.isfinite(chg) else None,
            "pct_chg": round(pct_chg, 2) if math.isfinite(pct_chg) else None}


@dataclass
class StepUpState:
    """Latched per-instrument state inside a single trading session."""

    symbol: str
    instrument_type: InstrumentType
    session_date: str
    session_open: Decimal
    direction: Direction
    entry_index: int
    entry_price: Decimal
    target_index: int
    target_price: Decimal
    initial_stop: Decimal
    signal_time: Optional[str] = None
    last_status: Optional[str] = None
    last_ts: Optional[str] = None
    last_high: Optional[Decimal] = None
    last_low: Optional[Decimal] = None
    active: bool = True
    unavailable_reason: Optional[str] = None

    @property
    def entry_label(self) -> str:
        return level_label(self.entry_index)

    @property
    def target_label(self) -> str:
        return level_label(self.target_index)


@dataclass
class TransitionEvent:
    """Emitted whenever stop-reversal or target-advance changes active state."""

    kind: Literal["stop_reversal", "target_advance"]
    symbol: str
    direction: Direction
    entry_index: int
    entry_price: Decimal
    target_price: Decimal
    initial_stop: Decimal
    at_ltp: Decimal
    ts: str
    last_status: str


class StepUpLadderEngine:
    """Intraday open-anchored ladder and stop-reversal state machine."""

    def __init__(
        self,
        *,
        inclusive_stop: bool = True,
        max_target_steps: int = 32,
        php_quirks: bool = True,
        level_factors: Optional[Mapping[InstrumentType, Mapping[int, Decimal]]] = None,
        regular_session_only: bool = False,
        inclusive_target: bool = True,
        opening_tie_sell: bool = False,
        stop_band_from_trigger: bool = False,
    ) -> None:
        self.inclusive_stop = inclusive_stop
        self.max_target_steps = max_target_steps
        self.php_quirks = php_quirks
        self._level_factors = {kind: dict(values) for kind, values in level_factors.items()} if level_factors is not None else None
        self._regular_session_only = regular_session_only
        self.inclusive_target = inclusive_target
        self.opening_tie_sell = opening_tie_sell
        self.stop_band_from_trigger = stop_band_from_trigger
        self._states: dict[str, StepUpState] = {}

    def get_state(self, symbol: str) -> Optional[StepUpState]:
        """Return active or fail-closed cached state for symbol, if initialized."""
        return self._states.get(normalize_symbol(symbol))

    def _level(self, session_open: Decimal, index: int, kind: InstrumentType) -> Decimal:
        if self._level_factors is None:
            return compute_level(session_open, index, kind)
        if index == 0:
            return session_open
        return (session_open * (Decimal(1) + self._level_factors[kind][index])).quantize(Decimal(1), rounding=ROUND_HALF_UP)

    def _build_state(
        self,
        symbol: str,
        itype: InstrumentType,
        session_date: str,
        session_open: Decimal,
        direction: Direction,
        entry_index: int,
        signal_time: Optional[str],
        last_status: Optional[str],
        last_ts: Optional[str],
        last_high: Optional[Decimal],
        last_low: Optional[Decimal],
        trigger_price: Optional[Decimal] = None,
    ) -> StepUpState:
        step = 1 if direction == "BUY" else -1
        entry_px = self._level(session_open, entry_index, itype)
        target_idx = entry_index + step
        target_px = self._level(session_open, target_idx, itype)
        # PHP fixes the band at the observed transition price, which can lie
        # across a band boundary from the rounded entry rung.
        band_price = trigger_price if self.stop_band_from_trigger and trigger_price is not None else entry_px
        dist = compute_stop_distance(symbol, band_price, explicit_type=itype)
        stop_px = entry_px - step * dist
        return StepUpState(
            symbol=symbol,
            instrument_type=itype,
            session_date=session_date,
            session_open=session_open,
            direction=direction,
            entry_index=entry_index,
            entry_price=entry_px,
            target_index=target_idx,
            target_price=target_px,
            initial_stop=stop_px,
            signal_time=signal_time,
            last_status=last_status,
            last_ts=last_ts,
            last_high=last_high,
            last_low=last_low,
            active=bool(entry_px > 0 and target_px > 0 and stop_px > 0 and step * (target_px - entry_px) > 0),
            unavailable_reason=(None if entry_px > 0 and target_px > 0 and stop_px > 0 and step * (target_px - entry_px) > 0 else "Collapsed or invalid rounded ladder levels"),
        )

    def seed_from_open_bar(
        self,
        *,
        symbol: str,
        session_date: str,
        session_open: Decimal | str | float | int,
        bar0_close: Decimal | str | float | int,
        explicit_type: Optional[InstrumentType] = None,
        ts: str = "09:16:00",
        day_high: Optional[Decimal | str | float | int] = None,
        day_low: Optional[Decimal | str | float | int] = None,
    ) -> StepUpState:
        """Initialize cold-start session state at open (BUY if bar0_close >= open else SELL)."""
        _validate_clock(session_date, ts)
        sym = normalize_symbol(symbol)
        itype = resolve_instrument_type(sym, explicit_type)
        open_px = _to_decimal(session_open, "session_open")
        close_px = _to_decimal(bar0_close, "bar0_close")
        direction: Direction = "BUY" if (close_px > open_px or (close_px == open_px and not self.opening_tie_sell)) else "SELL"
        status = format_last_status(
            "open_init",
            direction=direction,
            entry_price=open_px,
            entry_level="open",
            trigger_ltp=open_px,
            ts=ts,
            php_quirks=self.php_quirks,
        )
        high_d = _to_decimal(day_high, "day_high") if day_high is not None else None
        low_d = _to_decimal(day_low, "day_low") if day_low is not None else None
        self._states[sym] = self._build_state(
            sym, itype, session_date, open_px, direction, 0, ts, status, ts, high_d, low_d,
            trigger_price=close_px,
        )
        st, _, _ = self.on_tick(
            symbol=sym,
            ltp=close_px,
            session_open=open_px,
            session_date=session_date,
            ts=ts,
            day_high=day_high,
            day_low=day_low,
        )
        if st is None:
            return self._states[sym]
        return st

    def on_tick(
        self,
        *,
        symbol: str,
        ltp: Decimal | str | float | int,
        session_open: Decimal | str | float | int,
        session_date: str,
        ts: str,
        day_high: Optional[Decimal | str | float | int] = None,
        day_low: Optional[Decimal | str | float | int] = None,
    ) -> tuple[Optional[StepUpState], list[TransitionEvent], dict[str, object]]:
        """Advance state on a chronological price sample; abstains outside V4 rungs."""
        _validate_clock(session_date, ts)
        sym = normalize_symbol(symbol)
        ltp_d = _to_decimal(ltp, "ltp")
        open_d = _to_decimal(session_open, "session_open")
        high_d = _to_decimal(day_high, "day_high") if day_high is not None else None
        low_d = _to_decimal(day_low, "day_low") if day_low is not None else None

        st = self._states.get(sym)
        # A closing-price update cannot reverse a regular-session PHP signal.
        # 15:30:00 is allowed for the final completed one-minute candle.
        if self._regular_session_only and not "09:15:00" <= ts <= "15:30:00":
            return st, [], {"outside_regular_session": True}
        if st is None:
            return None, [], {"unavailable_reason": "Uninitialized symbol"}
        if st.last_ts and ts < st.last_ts and session_date == st.session_date:
            raise ValueError(f"Out-of-order tick for {sym}: {ts} < {st.last_ts}")

        if session_date < st.session_date:
            raise ValueError(f"Previous-session observation for {sym}")
        if session_date != st.session_date or open_d != st.session_open:
            st.active = False
            st.unavailable_reason = "New session or changed opening price requires re-initialization"
            self._states[sym] = st
            return None, [], {"unavailable_reason": st.unavailable_reason}
        if not st.active:
            return None, [], {"unavailable_reason": st.unavailable_reason}

        events: list[TransitionEvent] = []
        direction, k = st.direction, st.entry_index

        if direction == "BUY":
            stop_hit = ltp_d <= st.initial_stop if self.inclusive_stop else ltp_d < st.initial_stop
        else:
            stop_hit = ltp_d >= st.initial_stop if self.inclusive_stop else ltp_d > st.initial_stop

        if stop_hit:
            direction = "SELL" if direction == "BUY" else "BUY"
            status = format_last_status(
                "stop_reversal",
                direction=direction,
                entry_price=st.entry_price,
                entry_level=st.entry_label,
                trigger_ltp=ltp_d,
                ts=ts,
                php_quirks=self.php_quirks,
            )
            try:
                st = self._build_state(
                    sym, st.instrument_type, session_date, open_d,
                    direction, k, ts, status, ts, high_d, low_d,
                    trigger_price=ltp_d,
                )
            except KeyError:
                st.active = False
                st.unavailable_reason = "Reversal target requires unsupported ladder level"
                self._states[sym] = st
                return None, events, {"unavailable_reason": st.unavailable_reason}
            if not st.active:
                self._states[sym] = st
                return None, events, {"unavailable_reason": st.unavailable_reason}
            events.append(TransitionEvent(
                "stop_reversal", sym, direction, k, st.entry_price,
                st.target_price, st.initial_stop, ltp_d, ts, status,
            ))

        for _ in range(self.max_target_steps):
            if direction == "BUY":
                reached = ltp_d >= st.target_price if self.inclusive_target else ltp_d > st.target_price
            else:
                reached = ltp_d <= st.target_price if self.inclusive_target else ltp_d < st.target_price
            if not reached:
                break
            k += 1 if direction == "BUY" else -1
            status = format_last_status(
                "target_advance",
                direction=direction,
                entry_price=st.target_price,
                entry_level=level_label(k),
                trigger_ltp=ltp_d,
                ts=ts,
                php_quirks=self.php_quirks,
            )
            try:
                st = self._build_state(
                    sym, st.instrument_type, session_date, open_d,
                    direction, k, ts, status, ts, high_d, low_d,
                    trigger_price=ltp_d,
                )
            except KeyError:
                st.active = False
                st.unavailable_reason = f"Target advancement beyond {level_label(k)} unsupported"
                self._states[sym] = st
                return None, events, {"unavailable_reason": st.unavailable_reason}
            if not st.active:
                self._states[sym] = st
                return None, events, {"unavailable_reason": st.unavailable_reason}
            events.append(TransitionEvent(
                "target_advance", sym, direction, k, st.entry_price,
                st.target_price, st.initial_stop, ltp_d, ts, status,
            ))
        else:
            raise RuntimeError(f"Target advancement exceeded {self.max_target_steps} steps")

        st.last_ts, st.last_high, st.last_low = ts, high_d, low_d
        self._states[sym] = st
        return st, events, {}


def project_row(
    symbol: str,
    state: Optional[StepUpState],
    quote: Optional[Mapping[str, Any]] = None,
    *,
    signal_time_override: Optional[str] = None,
    signal_time_note: Optional[str] = None,
    data_source: Optional[str] = None,
) -> dict[str, Any]:
    """Build API row matching all 8 MarketMaddy HTML table columns for UI display."""
    sym = normalize_symbol(symbol)
    exch, tradingsymbol, itype = KITE_SYMBOL_MAP[sym]
    q = quote or {}
    ohlc = q.get("ohlc") if isinstance(q.get("ohlc"), Mapping) else {}
    ltp_raw = q.get("last_price")
    open_raw = ohlc.get("open")
    high_raw = ohlc.get("high")
    low_raw = ohlc.get("low")
    prev_close_raw = ohlc.get("close")

    disp = compute_quote_display(
        _positive_float(ltp_raw),
        _positive_float(prev_close_raw),
    )
    active = bool(state is not None and state.active)
    sig_time = (signal_time_override if signal_time_override is not None else state.signal_time) if active else None
    def price(value: Any) -> Optional[float]:
        f = _positive_float(value)
        return round(f, 2) if f is not None else None
    return {
        "symbol": sym,
        "exchange": exch,
        "tradingsymbol": tradingsymbol,
        "instrument_type": itype,
        "ltp": disp["ltp"],
        "chg": disp["chg"],
        "pct_chg": disp["pct_chg"],
        "open": price(open_raw) if open_raw is not None else (price(state.session_open) if state else None),
        "high": price(high_raw),
        "low": price(low_raw),
        "direction": state.direction if active else None,
        "signal_time": sig_time,
        "signal_time_note": signal_time_note if active else None,
        "data_source": data_source,
        "entry": price(state.entry_price) if active else None,
        "entry_level": state.entry_label if active else None,
        "exit": price(state.target_price) if active else None,
        "exit_level": state.target_label if active else None,
        "stoploss": price(state.initial_stop) if active else None,
        "last_signal": state.last_status if active else None,
        "active": active,
        "unavailable_reason": None if active else (state.unavailable_reason if state else "Hydrating from Kite"),
    }


def sort_stepup_rows(rows: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Partition and sort StepUp rows identically to ymad5new.php (BUY left, SELL right)."""
    buy_rows: list[dict[str, Any]] = []
    sell_rows: list[dict[str, Any]] = []
    pending_rows: list[dict[str, Any]] = []

    for row in rows:
        d = row.get("direction") if row.get("active") is True else None
        if d == "BUY":
            buy_rows.append(dict(row))
        elif d == "SELL":
            sell_rows.append(dict(row))
        else:
            pending_rows.append(dict(row))

    def _pct(r: dict[str, Any]) -> float:
        val = r.get("pct_chg")
        return float(val) if isinstance(val, (int, float)) else 0.0

    buy_rows.sort(
        key=lambda r: (
            0 if r["symbol"] in INDEX_ORDER else 1,
            INDEX_ORDER.get(r["symbol"], 99),
            -_pct(r),
            r["symbol"],
        )
    )
    sell_rows.sort(
        key=lambda r: (
            0 if r["symbol"] in INDEX_ORDER else 1,
            INDEX_ORDER.get(r["symbol"], 99),
            _pct(r),
            r["symbol"],
        )
    )
    for idx, r in enumerate(buy_rows, 1):
        r["rank"] = idx
        r["side_table"] = "BUY"
    for idx, r in enumerate(sell_rows, 1):
        r["rank"] = idx
        r["side_table"] = "SELL"
    return buy_rows, sell_rows, pending_rows
