"""Domain models and defaults for the Sector RS intraday strategy engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Optional, Sequence

Direction = Literal["LONG", "SHORT"]
AnchorRegime = Literal["BULLISH", "BEARISH", "NEUTRAL_CHOP", "PRE_30M_CLOSE"]
SignalState = Literal[
    "OPTIMAL_ENTRY",
    "ARMED_WATCH",
    "TOO_EARLY",
    "TOO_LATE",
    "LOW_RR",
    "INVALIDATED",
]

# Default sector benchmark keys (resolved dynamically against the broker catalog).
DEFAULT_ANCHOR_INDEX = "NSE:NIFTY 50"
DEFAULT_SECTOR_INDICES: tuple[tuple[str, str], ...] = (
    ("NSE:NIFTY BANK", "BankNifty"),
    ("NSE:NIFTY IT", "IT"),
    ("NSE:NIFTY PHARMA", "Pharma"),
    ("NSE:NIFTY AUTO", "Auto"),
    ("NSE:NIFTY FIN SERVICE", "Finance"),
    ("NSE:NIFTY REALTY", "Realty"),
)


@dataclass(frozen=True)
class Candle:
    """Single completed OHLCV bar in IST."""

    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True)
class SectorSpec:
    """Exchange-qualified sectoral index metadata."""

    key: str
    label: str
    tradingsymbol: str


@dataclass(frozen=True)
class StrategyConfig:
    """Operator-editable Sector RS strategy parameters (no hidden stock lists)."""

    clv_bull: float = 0.60
    clv_bear: float = 0.40
    min_body_ratio: float = 0.45
    top_sectors: int = 3
    per_sector_stocks: int = 3
    max_exhaustion_pct: float = 4.5
    max_stop_pct: float = 1.5
    min_effective_rr: float = 1.5
    max_concurrent_picks: int = 1
    allow_overlap_bank_fin: bool = False
    anchor_index: str = DEFAULT_ANCHOR_INDEX
    sector_keys: tuple[str, ...] = tuple(k for k, _ in DEFAULT_SECTOR_INDICES)


@dataclass(frozen=True)
class NiftyAnchor:
    """Stage 1 Nifty 50 30-minute close trend assessment."""

    regime: AnchorRegime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    prev_close: float
    chg_pct: float
    clv: float
    body_ratio: float
    or_high: float
    or_low: float
    confirmed_at: Optional[datetime]
    reason: str


@dataclass(frozen=True)
class SectorStrength:
    """Stage 2 & 3 relative strength ranking for one sectoral index vs Nifty."""

    index_key: str
    label: str
    tradingsymbol: str
    open: Optional[float]
    close: Optional[float]
    prev_close: Optional[float]
    chg_prev_pct: Optional[float]
    chg_open_pct: Optional[float]
    rs_prev_pct: Optional[float]
    rs_open_pct: Optional[float]
    rs_score: Optional[float]
    rank: Optional[int]
    picked: bool
    overlap_warning: bool
    constituent_count: int
    available: bool = True
    unavailable_reason: Optional[str] = None


@dataclass(frozen=True)
class StructureLevels:
    """Stage 4 extracted 30m and 15m support/resistance levels."""

    pdh: Optional[float]
    pdl: Optional[float]
    pdc: Optional[float]
    orh_30: float
    orl_30: float
    r1_30: float
    s1_30: float
    swing_high_15: float
    swing_low_15: float
    ema20_15: float
    atr_15: float


@dataclass(frozen=True)
class StockSignal:
    """Stage 4 & 5 consolidated stock setup with LTP proximity timing gate."""

    key: str
    tradingsymbol: str
    exchange: str
    sector_key: str
    sector_label: str
    direction: Direction
    chg_prev_pct: float
    chg_open_pct: float
    rs_vs_nifty: float
    rs_vs_sector: float
    setup_type: str
    levels: StructureLevels
    entry: float
    stop_loss: float
    target_1: float
    target_2: float
    ltp: float
    signed_dist_pct: float
    chase_risk_ratio: float
    chase_band: float
    nominal_rr: float
    effective_rr: float
    state: SignalState
    consolidated_rank: int
    selected_pick: bool
    overlap_blocked: bool
    reason: str
    signal_at: Optional[datetime] = None


@dataclass(frozen=True)
class EvaluationResult:
    """Complete 6-stage pipeline output for one session evaluation."""

    session_date: str
    evaluated_at: datetime
    anchor: NiftyAnchor
    sectors: list[SectorStrength] = field(default_factory=list)
    candidates: list[StockSignal] = field(default_factory=list)
    winner: Optional[StockSignal] = None
    unmapped_sectors: list[str] = field(default_factory=list)
    unavailable_indices: list[str] = field(default_factory=list)
