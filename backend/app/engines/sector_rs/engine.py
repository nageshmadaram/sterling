"""Pure Sector RS top-down intraday strategy calculations (zero I/O)."""
from __future__ import annotations

from datetime import datetime, time
from typing import Mapping, Optional, Sequence
from zoneinfo import ZoneInfo

from app.engines.sector_rs.models import (
    Candle,
    Direction,
    EvaluationResult,
    NiftyAnchor,
    SectorSpec,
    SectorStrength,
    SignalState,
    StockSignal,
    StrategyConfig,
    StructureLevels,
)

IST = ZoneInfo("Asia/Kolkata")
_OPEN_TIME = time(9, 15)
_FIRST_30M_CLOSE = time(9, 45)
_BANK_KEYS = frozenset({"NSE:NIFTY BANK", "NSE:NIFTY FIN SERVICE"})


def _r2(val: float) -> float:
    return round(float(val), 2)


def _r4(val: float) -> float:
    return round(float(val), 4)


def _pct(curr: float, ref: float) -> float:
    if ref <= 0:
        return 0.0
    return ((curr - ref) / ref) * 100.0


def _ema(values: Sequence[float], period: int) -> float:
    if not values:
        return 0.0
    if len(values) < period:
        return sum(values) / len(values)
    alpha = 2.0 / (period + 1)
    acc = sum(values[:period]) / period
    for v in values[period:]:
        acc = v * alpha + acc * (1.0 - alpha)
    return acc


def _atr(bars: Sequence[Candle], period: int = 14) -> float:
    if len(bars) < 2:
        if not bars:
            return 0.0
        return max(bars[0].high - bars[0].low, bars[0].close * 0.002)
    trs: list[float] = []
    for idx in range(1, len(bars)):
        cur, prev = bars[idx], bars[idx - 1]
        tr = max(cur.high - cur.low, abs(cur.high - prev.close), abs(cur.low - prev.close))
        trs.append(tr)
    window = trs[-period:] if len(trs) >= period else trs
    val = sum(window) / len(window)
    return max(val, bars[-1].close * 0.0015)


def evaluate_nifty_30m_anchor(
    bars_30m: Sequence[Candle],
    prev_close: float,
    now_ist: datetime,
    cfg: StrategyConfig,
    symbol: str = "NSE:NIFTY 50",
) -> NiftyAnchor:
    """Stage 1: Wait for the 09:15–09:45 30m Nifty candle to close and score bias."""
    if not bars_30m:
        return NiftyAnchor(
            regime="PRE_30M_CLOSE",
            symbol=symbol,
            open=0.0,
            high=0.0,
            low=0.0,
            close=0.0,
            prev_close=prev_close,
            chg_pct=0.0,
            clv=0.5,
            body_ratio=0.0,
            or_high=0.0,
            or_low=0.0,
            confirmed_at=None,
            reason="Waiting for the first 30-minute Nifty 50 candle (09:45 IST close).",
        )

    first = bars_30m[0]
    first_ts = first.ts.astimezone(IST) if first.ts.tzinfo else first.ts.replace(tzinfo=IST)
    session_day = first_ts.date()
    now_local = now_ist.astimezone(IST) if now_ist.tzinfo else now_ist.replace(tzinfo=IST)

    # Strictly hold until 09:45 IST on an active current-day session.
    if now_local.date() == session_day and now_local.time() < _FIRST_30M_CLOSE:
        return NiftyAnchor(
            regime="PRE_30M_CLOSE",
            symbol=symbol,
            open=_r2(first.open),
            high=_r2(first.high),
            low=_r2(first.low),
            close=_r2(first.close),
            prev_close=_r2(prev_close),
            chg_pct=_r2(_pct(first.close, prev_close)),
            clv=0.5,
            body_ratio=0.0,
            or_high=_r2(first.high),
            or_low=_r2(first.low),
            confirmed_at=None,
            reason="Pre-09:45 IST opening window: waiting for 30-min close confirmation.",
        )

    rng = first.high - first.low
    clv = ((first.close - first.low) / rng) if rng > 0 else 0.5
    body_ratio = (abs(first.close - first.open) / rng) if rng > 0 else 0.0
    chg_pct = _pct(first.close, prev_close)

    # Bullish or Bearish on initial 09:15–09:45 30m close
    if (
        first.close > first.open
        and clv >= cfg.clv_bull
        and body_ratio >= cfg.min_body_ratio
        and (first.close > prev_close or clv >= 0.70)
    ):
        return NiftyAnchor(
            regime="BULLISH",
            symbol=symbol,
            open=_r2(first.open),
            high=_r2(first.high),
            low=_r2(first.low),
            close=_r2(first.close),
            prev_close=_r2(prev_close),
            chg_pct=_r2(chg_pct),
            clv=_r2(clv),
            body_ratio=_r2(body_ratio),
            or_high=_r2(first.high),
            or_low=_r2(first.low),
            confirmed_at=first_ts,
            reason=f"09:45 30m close bullish ({chg_pct:+.2f}%, CLV {clv:.2f}, Body {body_ratio:.2f}).",
        )

    if (
        first.close < first.open
        and clv <= cfg.clv_bear
        and body_ratio >= cfg.min_body_ratio
        and (first.close < prev_close or clv <= 0.30)
    ):
        return NiftyAnchor(
            regime="BEARISH",
            symbol=symbol,
            open=_r2(first.open),
            high=_r2(first.high),
            low=_r2(first.low),
            close=_r2(first.close),
            prev_close=_r2(prev_close),
            chg_pct=_r2(chg_pct),
            clv=_r2(clv),
            body_ratio=_r2(body_ratio),
            or_high=_r2(first.high),
            or_low=_r2(first.low),
            confirmed_at=first_ts,
            reason=f"09:45 30m close bearish ({chg_pct:+.2f}%, CLV {clv:.2f}, Body {body_ratio:.2f}).",
        )

    # Check subsequent completed 30m bars for an Opening Range breakout confirmation
    for bar in bars_30m[1:]:
        bar_ts = bar.ts.astimezone(IST) if bar.ts.tzinfo else bar.ts.replace(tzinfo=IST)
        bar_rng = bar.high - bar.low
        bar_clv = ((bar.close - bar.low) / bar_rng) if bar_rng > 0 else 0.5
        bar_body = (abs(bar.close - bar.open) / bar_rng) if bar_rng > 0 else 0.0
        bar_chg = _pct(bar.close, prev_close)
        if bar.close > first.high and bar_clv >= cfg.clv_bull and bar_body >= cfg.min_body_ratio:
            return NiftyAnchor(
                regime="BULLISH",
                symbol=symbol,
                open=_r2(first.open),
                high=_r2(first.high),
                low=_r2(first.low),
                close=_r2(bar.close),
                prev_close=_r2(prev_close),
                chg_pct=_r2(bar_chg),
                clv=_r2(bar_clv),
                body_ratio=_r2(bar_body),
                or_high=_r2(first.high),
                or_low=_r2(first.low),
                confirmed_at=bar_ts,
                reason=f"Later 30m close broke above Opening Range High {first.high:.2f} ({bar_chg:+.2f}%).",
            )
        if bar.close < first.low and bar_clv <= cfg.clv_bear and bar_body >= cfg.min_body_ratio:
            return NiftyAnchor(
                regime="BEARISH",
                symbol=symbol,
                open=_r2(first.open),
                high=_r2(first.high),
                low=_r2(first.low),
                close=_r2(bar.close),
                prev_close=_r2(prev_close),
                chg_pct=_r2(bar_chg),
                clv=_r2(bar_clv),
                body_ratio=_r2(bar_body),
                or_high=_r2(first.high),
                or_low=_r2(first.low),
                confirmed_at=bar_ts,
                reason=f"Later 30m close broke below Opening Range Low {first.low:.2f} ({bar_chg:+.2f}%).",
            )

    return NiftyAnchor(
        regime="NEUTRAL_CHOP",
        symbol=symbol,
        open=_r2(first.open),
        high=_r2(first.high),
        low=_r2(first.low),
        close=_r2(first.close),
        prev_close=_r2(prev_close),
        chg_pct=_r2(chg_pct),
        clv=_r2(clv),
        body_ratio=_r2(body_ratio),
        or_high=_r2(first.high),
        or_low=_r2(first.low),
        confirmed_at=first_ts,
        reason=(
            f"Indecisive Nifty 30m range ({first.low:.2f}–{first.high:.2f}, "
            f"CLV {clv:.2f}, Body {body_ratio:.2f}) — standing aside until OR break."
        ),
    )


def rank_sectors(
    anchor: NiftyAnchor,
    specs: Sequence[SectorSpec],
    sector_bars: Mapping[str, Sequence[Candle]],
    sector_prev_close: Mapping[str, float],
    sector_member_counts: Mapping[str, int],
    cfg: StrategyConfig,
) -> list[SectorStrength]:
    """Stage 2 & 3: Sort sectors by relative strength vs Nifty and pick Top 3."""
    nifty_open_pct = _pct(anchor.close, anchor.open) if anchor.open > 0 else 0.0
    evaluated: list[SectorStrength] = []
    unavailable: list[SectorStrength] = []

    for spec in specs:
        bars = sector_bars.get(spec.key)
        prev = sector_prev_close.get(spec.key)
        count = int(sector_member_counts.get(spec.key, 0))
        if not bars or not prev or prev <= 0:
            unavailable.append(
                SectorStrength(
                    index_key=spec.key,
                    label=spec.label,
                    tradingsymbol=spec.tradingsymbol,
                    open=None,
                    close=None,
                    prev_close=prev,
                    chg_prev_pct=None,
                    chg_open_pct=None,
                    rs_prev_pct=None,
                    rs_open_pct=None,
                    rs_score=None,
                    rank=None,
                    picked=False,
                    overlap_warning=False,
                    constituent_count=count,
                    available=False,
                    unavailable_reason="Sector index bars or previous close unavailable from broker",
                )
            )
            continue

        sec_open = bars[0].open
        sec_close = bars[-1].close
        chg_prev = _pct(sec_close, prev)
        chg_open = _pct(sec_close, sec_open)
        rs_prev = chg_prev - anchor.chg_pct
        rs_open = chg_open - nifty_open_pct
        rs_score = 0.60 * rs_prev + 0.40 * rs_open
        evaluated.append(
            SectorStrength(
                index_key=spec.key,
                label=spec.label,
                tradingsymbol=spec.tradingsymbol,
                open=_r2(sec_open),
                close=_r2(sec_close),
                prev_close=_r2(prev),
                chg_prev_pct=_r2(chg_prev),
                chg_open_pct=_r2(chg_open),
                rs_prev_pct=_r2(rs_prev),
                rs_open_pct=_r2(rs_open),
                rs_score=_r2(rs_score),
                rank=None,
                picked=False,
                overlap_warning=False,
                constituent_count=count,
                available=True,
                unavailable_reason=None,
            )
        )

    if anchor.regime == "BEARISH":
        evaluated.sort(key=lambda s: (s.rs_score or 0.0, s.rs_prev_pct or 0.0))
    else:
        evaluated.sort(key=lambda s: (s.rs_score or 0.0, s.rs_prev_pct or 0.0), reverse=True)

    picked_keys: set[str] = set()
    if anchor.regime in ("BULLISH", "BEARISH"):
        for s in evaluated:
            if len(picked_keys) >= cfg.top_sectors:
                break
            if anchor.regime == "BULLISH" and (s.rs_prev_pct or 0.0) > 0 and (s.chg_open_pct or 0.0) >= 0:
                picked_keys.add(s.index_key)
            elif anchor.regime == "BEARISH" and (s.rs_prev_pct or 0.0) < 0 and (s.chg_open_pct or 0.0) <= 0:
                picked_keys.add(s.index_key)

    overlap_both = _BANK_KEYS.issubset(picked_keys)
    ranked: list[SectorStrength] = []
    for idx, s in enumerate(evaluated, start=1):
        picked = s.index_key in picked_keys
        ranked.append(
            SectorStrength(
                index_key=s.index_key,
                label=s.label,
                tradingsymbol=s.tradingsymbol,
                open=s.open,
                close=s.close,
                prev_close=s.prev_close,
                chg_prev_pct=s.chg_prev_pct,
                chg_open_pct=s.chg_open_pct,
                rs_prev_pct=s.rs_prev_pct,
                rs_open_pct=s.rs_open_pct,
                rs_score=s.rs_score,
                rank=idx,
                picked=picked,
                overlap_warning=picked and overlap_both and s.index_key in _BANK_KEYS,
                constituent_count=s.constituent_count,
                available=True,
                unavailable_reason=None,
            )
        )
    ranked.extend(unavailable)
    return ranked


def select_top_constituents(
    anchor: NiftyAnchor,
    picked_sectors: Sequence[SectorStrength],
    sector_members: Mapping[str, Sequence[str]],
    stock_bars_30m: Mapping[str, Sequence[Candle]],
    stock_prev_close: Mapping[str, float],
    stock_ltp: Mapping[str, float],
    cfg: StrategyConfig,
) -> list[tuple[str, SectorStrength, float, float, float]]:
    """Stage 3: Select Top Gainers (Bullish) or Losers (Bearish) per picked sector."""
    if anchor.regime not in ("BULLISH", "BEARISH"):
        return []

    picked_map: dict[str, tuple[str, SectorStrength, float, float, float]] = {}
    for sec in picked_sectors:
        if not sec.picked:
            continue
        members = sector_members.get(sec.index_key, ())
        scored: list[tuple[str, float, float, float]] = []
        for sym_key in members:
            bars = stock_bars_30m.get(sym_key)
            prev = stock_prev_close.get(sym_key)
            if not bars or not prev or prev <= 0:
                continue
            cur = stock_ltp.get(sym_key) or bars[-1].close
            if cur <= 0:
                continue
            chg_prev = _pct(cur, prev)
            chg_open = _pct(cur, bars[0].open)
            if abs(chg_prev) > cfg.max_exhaustion_pct:
                continue
            if anchor.regime == "BULLISH" and chg_prev > (sec.chg_prev_pct or 0.0) * 0.5 and chg_prev > anchor.chg_pct:
                scored.append((sym_key, chg_prev, chg_open, cur))
            elif anchor.regime == "BEARISH" and chg_prev < (sec.chg_prev_pct or 0.0) * 0.5 and chg_prev < anchor.chg_pct:
                scored.append((sym_key, chg_prev, chg_open, cur))

        scored.sort(key=lambda row: row[1], reverse=(anchor.regime == "BULLISH"))
        for sym_key, chg_prev, chg_open, _ in scored[: cfg.per_sector_stocks]:
            existing = picked_map.get(sym_key)
            if existing is None or abs(sec.rs_score or 0.0) > abs(existing[1].rs_score or 0.0):
                picked_map[sym_key] = (sym_key, sec, chg_prev, chg_open, chg_prev - anchor.chg_pct)

    return list(picked_map.values())


def analyze_stock_levels(
    direction: Direction,
    bars_30m: Sequence[Candle],
    bars_15m: Sequence[Candle],
    prev_bars_30m: Sequence[Candle],
    live_ltp: float,
    cfg: StrategyConfig,
) -> tuple[StructureLevels, str, float, float, float, float, Optional[datetime]]:
    """Stage 4: Extract 30m/15m S/R levels and define Entry, SL, T1, T2."""
    pdh = max((b.high for b in prev_bars_30m), default=None)
    pdl = min((b.low for b in prev_bars_30m), default=None)
    pdc = prev_bars_30m[-1].close if prev_bars_30m else None

    or30 = bars_30m[0]
    orh_30 = or30.high
    orl_30 = or30.low

    all_30_highs = [b.high for b in bars_30m] + ([pdh] if pdh is not None else [])
    all_30_lows = [b.low for b in bars_30m] + ([pdl] if pdl is not None else [])
    r1_30 = max(all_30_highs)
    s1_30 = min(all_30_lows)

    recent_15 = bars_15m[-6:] if len(bars_15m) >= 6 else bars_15m
    swing_high_15 = max(b.high for b in recent_15)
    swing_low_15 = min(b.low for b in recent_15)
    closes_15 = [b.close for b in bars_15m]
    ema20_15 = _ema(closes_15, 20)
    atr_15 = _atr(bars_15m, 14)

    levels = StructureLevels(
        pdh=_r2(pdh) if pdh is not None else None,
        pdl=_r2(pdl) if pdl is not None else None,
        pdc=_r2(pdc) if pdc is not None else None,
        orh_30=_r2(orh_30),
        orl_30=_r2(orl_30),
        r1_30=_r2(r1_30),
        s1_30=_r2(s1_30),
        swing_high_15=_r2(swing_high_15),
        swing_low_15=_r2(swing_low_15),
        ema20_15=_r2(ema20_15),
        atr_15=_r2(atr_15),
    )

    last_15 = bars_15m[-1]
    signal_at = last_15.ts
    buf = max(live_ltp * 0.001, atr_15 * 0.20)

    if direction == "LONG":
        # Breakout above 30m ORH if near/above ORH; otherwise pullback support bounce
        if live_ltp >= orh_30 * 0.994:
            setup_type = "OR_BREAKOUT"
            entry = _r2(orh_30 + orh_30 * 0.0005)
        else:
            setup_type = "PULLBACK_BOUNCE"
            anchor_ref = max(swing_low_15, ema20_15)
            entry = _r2(min(swing_high_15, anchor_ref + atr_15 * 0.35))
        raw_sl = min(swing_low_15, entry - atr_15 * 0.9) - buf
        max_sl = entry * (1.0 - cfg.max_stop_pct / 100.0)
        stop_loss = _r2(max(raw_sl, max_sl))
        risk = max(entry - stop_loss, entry * 0.002)
        min_t1 = entry + risk * max(cfg.min_effective_rr, 1.8)
        structural_r = [lvl for lvl in (pdh, r1_30) if lvl is not None and lvl > entry + risk * 1.1]
        t1 = _r2(min(structural_r) if structural_r else min_t1)
        if t1 < entry + risk * cfg.min_effective_rr and pdh is None:
            t1 = _r2(min_t1)
        t2 = _r2(max(t1 + risk * 0.9, entry + risk * 2.5))
    else:
        if live_ltp <= orl_30 * 1.006:
            setup_type = "OR_BREAKDOWN"
            entry = _r2(orl_30 - orl_30 * 0.0005)
        else:
            setup_type = "RALLY_REJECTION"
            anchor_ref = min(swing_high_15, ema20_15)
            entry = _r2(max(swing_low_15, anchor_ref - atr_15 * 0.35))
        raw_sl = max(swing_high_15, entry + atr_15 * 0.9) + buf
        max_sl = entry * (1.0 + cfg.max_stop_pct / 100.0)
        stop_loss = _r2(min(raw_sl, max_sl))
        risk = max(stop_loss - entry, entry * 0.002)
        min_t1 = entry - risk * max(cfg.min_effective_rr, 1.8)
        structural_s = [lvl for lvl in (pdl, s1_30) if lvl is not None and lvl < entry - risk * 1.1]
        t1 = _r2(max(structural_s) if structural_s else min_t1)
        if t1 > entry - risk * cfg.min_effective_rr and pdl is None:
            t1 = _r2(min_t1)
        t2 = _r2(min(t1 - risk * 0.9, entry - risk * 2.5))

    return levels, setup_type, entry, stop_loss, t1, t2, signal_at


def classify_ltp_proximity(
    direction: Direction,
    entry: float,
    stop_loss: float,
    target_1: float,
    ltp: float,
    min_effective_rr: float = 1.5,
) -> tuple[SignalState, float, float, float, float, float, str]:
    """Stage 5: Signed LTP proximity gate preventing early guesses and late chasing."""
    d = 1.0 if direction == "LONG" else -1.0
    risk = d * (entry - stop_loss)
    reward = d * (target_1 - entry)
    if risk <= 0 or reward <= 0 or entry <= 0 or ltp <= 0:
        return "INVALIDATED", 0.0, 0.0, 0.0, 0.0, 0.0, "Invalid entry/SL/target geometry."

    nominal_rr = _r2(reward / risk)
    progress = d * (ltp - entry)
    signed_dist_pct = _r2((progress / entry) * 100.0)
    chase_risk_ratio = _r2(progress / risk)
    chase_band = _r2(min(entry * 0.0035, risk * 0.30, reward * 0.25))

    rem_risk = d * (ltp - stop_loss)
    rem_reward = d * (target_1 - ltp)
    if rem_risk <= 0:
        return (
            "INVALIDATED",
            signed_dist_pct,
            chase_risk_ratio,
            chase_band,
            nominal_rr,
            0.0,
            f"LTP {ltp:.2f} breached stop loss {stop_loss:.2f}.",
        )

    eff_rr = _r2(rem_reward / rem_risk)
    if progress < 0:
        if abs(signed_dist_pct) <= 0.35:
            return (
                "ARMED_WATCH",
                signed_dist_pct,
                chase_risk_ratio,
                chase_band,
                nominal_rr,
                eff_rr,
                f"Armed near trigger {entry:.2f} ({signed_dist_pct:+.2f}%) — wait for break to avoid early entry.",
            )
        return (
            "TOO_EARLY",
            signed_dist_pct,
            chase_risk_ratio,
            chase_band,
            nominal_rr,
            eff_rr,
            f"Too early: LTP {ltp:.2f} is {abs(signed_dist_pct):.2f}% away from trigger {entry:.2f}.",
        )

    if progress > chase_band:
        return (
            "TOO_LATE",
            signed_dist_pct,
            chase_risk_ratio,
            chase_band,
            nominal_rr,
            eff_rr,
            f"Too late: moved {chase_risk_ratio:.2f}R past entry (band {chase_band:.2f}); skip chase.",
        )

    if eff_rr < min_effective_rr:
        return (
            "LOW_RR",
            signed_dist_pct,
            chase_risk_ratio,
            chase_band,
            nominal_rr,
            eff_rr,
            f"Skipped: remaining Effective R:R {eff_rr:.2f} is below {min_effective_rr:.2f} floor.",
        )

    return (
        "OPTIMAL_ENTRY",
        signed_dist_pct,
        chase_risk_ratio,
        chase_band,
        nominal_rr,
        eff_rr,
        f"Optimal trigger zone: {signed_dist_pct:+.2f}% past entry ({chase_risk_ratio:.2f}R), Eff R:R {eff_rr:.2f}.",
    )


def consolidate_signals(
    raw_candidates: Sequence[StockSignal],
    cfg: StrategyConfig,
) -> list[StockSignal]:
    """Consolidate all shortlisted stocks and mark only Rank #1 (or N uncorrelated) as selected."""
    state_order: dict[SignalState, int] = {
        "OPTIMAL_ENTRY": 0,
        "ARMED_WATCH": 1,
        "TOO_EARLY": 2,
        "LOW_RR": 3,
        "TOO_LATE": 4,
        "INVALIDATED": 5,
    }
    sorted_rows = sorted(
        raw_candidates,
        key=lambda c: (
            state_order[c.state],
            c.chase_risk_ratio if c.state == "OPTIMAL_ENTRY" else abs(c.signed_dist_pct),
            -c.effective_rr,
            -abs(c.rs_vs_nifty),
        ),
    )

    picks_taken = 0
    bank_fin_taken = False
    out: list[StockSignal] = []
    for idx, c in enumerate(sorted_rows, start=1):
        selected = False
        overlap_blocked = False
        if c.state == "OPTIMAL_ENTRY" and picks_taken < cfg.max_concurrent_picks:
            if not cfg.allow_overlap_bank_fin and c.sector_key in _BANK_KEYS and bank_fin_taken:
                overlap_blocked = True
            else:
                selected = True
                picks_taken += 1
                if c.sector_key in _BANK_KEYS:
                    bank_fin_taken = True
        out.append(
            StockSignal(
                key=c.key,
                tradingsymbol=c.tradingsymbol,
                exchange=c.exchange,
                sector_key=c.sector_key,
                sector_label=c.sector_label,
                direction=c.direction,
                chg_prev_pct=c.chg_prev_pct,
                chg_open_pct=c.chg_open_pct,
                rs_vs_nifty=c.rs_vs_nifty,
                rs_vs_sector=c.rs_vs_sector,
                setup_type=c.setup_type,
                levels=c.levels,
                entry=c.entry,
                stop_loss=c.stop_loss,
                target_1=c.target_1,
                target_2=c.target_2,
                ltp=c.ltp,
                signed_dist_pct=c.signed_dist_pct,
                chase_risk_ratio=c.chase_risk_ratio,
                chase_band=c.chase_band,
                nominal_rr=c.nominal_rr,
                effective_rr=c.effective_rr,
                state=c.state,
                consolidated_rank=idx,
                selected_pick=selected,
                overlap_blocked=overlap_blocked,
                reason=c.reason,
                signal_at=c.signal_at,
            )
        )
    return out


def evaluate_session(
    *,
    session_date: str,
    now_ist: datetime,
    anchor_bars_30m: Sequence[Candle],
    anchor_prev_close: float,
    sector_specs: Sequence[SectorSpec],
    sector_bars_30m: Mapping[str, Sequence[Candle]],
    sector_prev_close: Mapping[str, float],
    sector_members: Mapping[str, Sequence[str]],
    stock_bars_30m: Mapping[str, Sequence[Candle]],
    stock_bars_15m: Mapping[str, Sequence[Candle]],
    stock_prev_bars_30m: Mapping[str, Sequence[Candle]],
    stock_prev_close: Mapping[str, float],
    stock_ltp: Mapping[str, float],
    cfg: Optional[StrategyConfig] = None,
) -> EvaluationResult:
    """Execute the full 6-stage Sector RS evaluation cleanly."""
    cfg = cfg or StrategyConfig()
    anchor = evaluate_nifty_30m_anchor(
        anchor_bars_30m, anchor_prev_close, now_ist, cfg, symbol=cfg.anchor_index
    )
    member_counts = {spec.key: len(sector_members.get(spec.key, ())) for spec in sector_specs}
    sectors = rank_sectors(
        anchor, sector_specs, sector_bars_30m, sector_prev_close, member_counts, cfg
    )
    unavailable_indices = [s.index_key for s in sectors if not s.available]
    unmapped_sectors = [
        s.index_key for s in sectors if s.picked and len(sector_members.get(s.index_key, ())) == 0
    ]

    if anchor.regime not in ("BULLISH", "BEARISH"):
        return EvaluationResult(
            session_date=session_date,
            evaluated_at=now_ist,
            anchor=anchor,
            sectors=sectors,
            candidates=[],
            winner=None,
            unmapped_sectors=unmapped_sectors,
            unavailable_indices=unavailable_indices,
        )

    direction: Direction = "LONG" if anchor.regime == "BULLISH" else "SHORT"
    picked_stocks = select_top_constituents(
        anchor, sectors, sector_members, stock_bars_30m, stock_prev_close, stock_ltp, cfg
    )

    raw_candidates: list[StockSignal] = []
    for sym_key, sec, chg_prev, chg_open, rs_vs_nifty in picked_stocks:
        b30 = stock_bars_30m.get(sym_key, ())
        b15 = stock_bars_15m.get(sym_key, ())
        if not b30 or not b15:
            continue
        prev_b30 = stock_prev_bars_30m.get(sym_key, ())
        ltp = stock_ltp.get(sym_key) or b15[-1].close
        levels, setup_type, entry, sl, t1, t2, sig_at = analyze_stock_levels(
            direction, b30, b15, prev_b30, ltp, cfg
        )
        state, dist_pct, chase_r, chase_band, nom_rr, eff_rr, reason = classify_ltp_proximity(
            direction, entry, sl, t1, ltp, min_effective_rr=cfg.min_effective_rr
        )
        exch, ts = sym_key.split(":", 1) if ":" in sym_key else ("NSE", sym_key)
        raw_candidates.append(
            StockSignal(
                key=sym_key,
                tradingsymbol=ts,
                exchange=exch,
                sector_key=sec.index_key,
                sector_label=sec.label,
                direction=direction,
                chg_prev_pct=_r2(chg_prev),
                chg_open_pct=_r2(chg_open),
                rs_vs_nifty=_r2(rs_vs_nifty),
                rs_vs_sector=_r2(chg_prev - (sec.chg_prev_pct or 0.0)),
                setup_type=setup_type,
                levels=levels,
                entry=entry,
                stop_loss=sl,
                target_1=t1,
                target_2=t2,
                ltp=_r2(ltp),
                signed_dist_pct=dist_pct,
                chase_risk_ratio=chase_r,
                chase_band=chase_band,
                nominal_rr=nom_rr,
                effective_rr=eff_rr,
                state=state,
                consolidated_rank=0,
                selected_pick=False,
                overlap_blocked=False,
                reason=reason,
                signal_at=sig_at,
            )
        )

    consolidated = consolidate_signals(raw_candidates, cfg)
    winner = next((c for c in consolidated if c.selected_pick), None)
    return EvaluationResult(
        session_date=session_date,
        evaluated_at=now_ist,
        anchor=anchor,
        sectors=sectors,
        candidates=consolidated,
        winner=winner,
        unmapped_sectors=unmapped_sectors,
        unavailable_indices=unavailable_indices,
    )
