"""Authenticated read-only Sector RS scanner service using dynamic broker catalog."""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
import hashlib
import json
import logging
import re
from typing import Any, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.engines.sector_rs import (
    Candle,
    DEFAULT_ANCHOR_INDEX,
    DEFAULT_SECTOR_INDICES,
    SectorSpec,
    StrategyConfig,
    evaluate_nifty_30m_anchor,
    evaluate_session,
    evaluate_session_feed_rows,
    rank_sectors,
    signal_store,
)
from app.services import db, scanner_reads, stepup_classification, strategy_universe_config
from app.services.exchanges.kite import accounts
from app.services.kite_engine.market_hours import is_market_open, is_trading_day
from app.services.stepup_market_breadth import valid_isin
from app.services.strategy_universe import (
    discover,
    fingerprint,
    normalized,
    selected_keys,
)

IST = ZoneInfo("Asia/Kolkata")
log = logging.getLogger(__name__)
_DEFAULT_LABELS = dict(DEFAULT_SECTOR_INDICES)
_BANK_NAME_RE = re.compile(r"\bBANK(?:S|ING)?\b")

_SECTOR_ALIASES: dict[str, tuple[str, ...]] = {
    "NSE:NIFTY BANK": ("NIFTYBANK", "BANK", "BANKING", "PRIVATEBANK", "PSUBANK", "BANKS"),
    "NSE:NIFTY IT": ("NIFTYIT", "IT", "INFORMATIONTECHNOLOGY", "SOFTWARE", "TECH"),
    "NSE:NIFTY PHARMA": ("NIFTYPHARMA", "PHARMA", "PHARMACEUTICALS", "HEALTHCARE"),
    "NSE:NIFTY AUTO": (
        "NIFTYAUTO",
        "AUTO",
        "AUTOMOBILES",
        "AUTOMOTIVE",
        "AUTOMOBILEANDAUTOCOMPONENTS",
        "AUTOMOBILESANDAUTOCOMPONENTS",
        "AUTOANDAUTOCOMPONENTS",
    ),
    "NSE:NIFTY FIN SERVICE": (
        "NIFTYFINSERVICE",
        "FINNIFTY",
        "FINANCE",
        "FINANCIALSERVICES",
        "FINSERVICE",
        "NBFC",
    ),
    "NSE:NIFTY REALTY": ("NIFTYREALTY", "REALTY", "REALESTATE"),
}


def _scope_key(user_id: str, account_id: str) -> str:
    return "sector_rs_config_v1:" + hashlib.sha256(
        json.dumps([user_id, account_id], separators=(",", ":")).encode()
    ).hexdigest()


def default_account_config() -> dict[str, Any]:
    return {
        "clv_bull": 0.60,
        "clv_bear": 0.40,
        "min_body_ratio": 0.45,
        "top_sectors": 3,
        "per_sector_stocks": 3,
        "max_exhaustion_pct": 4.5,
        "max_stop_pct": 1.5,
        "min_effective_rr": 1.5,
        "max_concurrent_picks": 1,
        "allow_overlap_bank_fin": False,
        "anchor_index": DEFAULT_ANCHOR_INDEX,
        "sector_keys": [k for k, _ in DEFAULT_SECTOR_INDICES],
        "sector_members": {},
    }


def _validate_account_config(raw: Mapping[str, Any]) -> dict[str, Any]:
    base = default_account_config()
    merged = dict(base)
    for k in raw:
        if k not in base:
            raise ValueError(f"Unsupported Sector RS config key: {k}")
        merged[k] = raw[k]

    def _f(name: str, lo: float, hi: float) -> float:
        val = float(merged[name])
        if not (lo <= val <= hi):
            raise ValueError(f"{name} must be between {lo} and {hi}")
        return round(val, 4)

    def _i(name: str, lo: int, hi: int) -> int:
        val = int(merged[name])
        if not (lo <= val <= hi):
            raise ValueError(f"{name} must be between {lo} and {hi}")
        return val

    clv_bull = _f("clv_bull", 0.50, 0.95)
    clv_bear = _f("clv_bear", 0.05, 0.50)
    if clv_bear >= clv_bull:
        raise ValueError("clv_bear must be strictly below clv_bull")

    anchor = str(merged["anchor_index"] or "").strip()
    if not anchor.startswith(("NSE:", "BSE:")):
        raise ValueError("anchor_index must be exchange-qualified (e.g. NSE:NIFTY 50)")

    sec_keys_raw = merged["sector_keys"]
    if not isinstance(sec_keys_raw, list) or not (1 <= len(sec_keys_raw) <= 20):
        raise ValueError("sector_keys must list 1 to 20 exchange-qualified index keys")
    sec_keys: list[str] = []
    for item in sec_keys_raw:
        s = str(item or "").strip()
        if not s.startswith(("NSE:", "BSE:")):
            raise ValueError(f"sector index key must be exchange-qualified: {s}")
        if s not in sec_keys:
            sec_keys.append(s)

    raw_members = merged["sector_members"]
    if not isinstance(raw_members, dict):
        raise ValueError("sector_members must map index keys to stock lists")
    cleaned_members: dict[str, list[str]] = {}
    for sec_k, stocks in raw_members.items():
        sk = str(sec_k or "").strip()
        if not sk.startswith(("NSE:", "BSE:")) or not isinstance(stocks, list):
            raise ValueError(f"invalid sector_members entry for {sec_k}")
        seen_s: list[str] = []
        for st in stocks:
            sym = str(st or "").strip()
            if not sym.startswith(("NSE:", "BSE:")):
                raise ValueError(f"constituent key must be exchange-qualified: {sym}")
            if sym not in seen_s:
                seen_s.append(sym)
        cleaned_members[sk] = seen_s

    return {
        "clv_bull": clv_bull,
        "clv_bear": clv_bear,
        "min_body_ratio": _f("min_body_ratio", 0.15, 0.90),
        "top_sectors": _i("top_sectors", 1, 10),
        "per_sector_stocks": _i("per_sector_stocks", 1, 8),
        "max_exhaustion_pct": _f("max_exhaustion_pct", 1.0, 15.0),
        "max_stop_pct": _f("max_stop_pct", 0.3, 5.0),
        "min_effective_rr": _f("min_effective_rr", 1.0, 5.0),
        "max_concurrent_picks": _i("max_concurrent_picks", 1, 3),
        "allow_overlap_bank_fin": bool(merged["allow_overlap_bank_fin"]),
        "anchor_index": anchor,
        "sector_keys": sec_keys,
        "sector_members": cleaned_members,
    }


def load_account_config(user_id: str, account_id: str) -> dict[str, Any]:
    if not db.is_available():
        return default_account_config()
    raw = db.get_config_strict(_scope_key(user_id, account_id), "")
    if not raw:
        return default_account_config()
    try:
        return _validate_account_config(json.loads(raw))
    except (ValueError, TypeError):
        return default_account_config()


def save_account_config(
    user_id: str,
    account_id: str,
    raw_config: Mapping[str, Any],
    catalog: Mapping[str, dict[str, Any]],
) -> dict[str, Any]:
    cleaned = _validate_account_config(raw_config)
    if cleaned["anchor_index"] not in catalog:
        raise HTTPException(422, f"Unknown broker catalog anchor index: {cleaned['anchor_index']}")
    for sk in cleaned["sector_keys"]:
        if sk not in catalog:
            raise HTTPException(422, f"Unknown broker catalog sector index: {sk}")
    for sk, members in cleaned["sector_members"].items():
        if sk not in catalog:
            raise HTTPException(422, f"Unknown broker catalog sector key: {sk}")
        for sym in members:
            item = catalog.get(sym)
            if not item or item.get("kind") != "stock":
                raise HTTPException(422, f"Unknown broker catalog equity: {sym}")

    if not db.is_available():
        raise HTTPException(503, "SECTOR_RS_STORAGE_UNAVAILABLE")
    key = _scope_key(user_id, account_id)
    with db.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
            (key, json.dumps(cleaned, sort_keys=True, separators=(",", ":"))),
        )
    return cleaned


def latest_regular_session(now_ist: Optional[datetime] = None) -> date:
    now = (now_ist or datetime.now(IST)).astimezone(IST)
    day = now.date()
    if is_trading_day(day, "NSE") and now.time() >= time(9, 15):
        return day
    probe = day - timedelta(days=1)
    for _ in range(14):
        if is_trading_day(probe, "NSE"):
            return probe
        probe -= timedelta(days=1)
    return day


def _previous_regular_session(session_day: date) -> date:
    probe = session_day - timedelta(days=1)
    for _ in range(14):
        if is_trading_day(probe, "NSE"):
            return probe
        probe -= timedelta(days=1)
    return session_day - timedelta(days=1)


def _load_sector_classification(uni_key: str, now: datetime) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """Load operator classification doc; honor structural industry rows even after StepUp TTL."""
    doc, issue = strategy_universe_config.load_classification(uni_key, now)
    if doc is not None:
        return doc, None
    if issue == "CLASSIFICATION_EXPIRED_OR_INVALID" and db.is_available():
        raw = db.get_config_strict(uni_key + ":classification", "")
        if raw:
            try:
                parsed = json.loads(raw)
                if (
                    isinstance(parsed, dict)
                    and set(parsed) == {"source", "known_at", "valid_until", "rows"}
                    and isinstance(parsed.get("rows"), list)
                    and parsed["rows"]
                ):
                    start = stepup_classification.aware(parsed["known_at"])
                    if start <= now:
                        clean_rows = []
                        seen: set[str] = set()
                        for r in parsed["rows"]:
                            if not isinstance(r, dict) or set(r) != {"key", "isin", "sector"}:
                                continue
                            key = r["key"]
                            isin = valid_isin(r["isin"])
                            sec = " ".join(str(r["sector"]).split()).upper()
                            if (
                                isinstance(key, str)
                                and key.startswith(("NSE:", "BSE:"))
                                and key not in seen
                                and isin
                                and sec
                            ):
                                seen.add(key)
                                clean_rows.append({"key": key, "isin": isin, "sector": sec})
                        if clean_rows:
                            return {
                                "source": str(parsed.get("source") or "operator_classification"),
                                "known_at": parsed["known_at"],
                                "valid_until": parsed["valid_until"],
                                "rows": clean_rows,
                            }, None
            except Exception as exc:  # noqa: BLE001
                log.debug("sector_rs classification parse skipped: %s", exc)
    return None, issue


def _match_sector_key(
    sector_name: str,
    sector_keys: Sequence[str],
    stock_name: str = "",
    stock_symbol: str = "",
) -> Optional[str]:
    norm_sec = normalized(sector_name)
    if not norm_sec:
        return None
    if norm_sec == "FINANCIALSERVICES" and "NSE:NIFTY BANK" in sector_keys:
        name_up = str(stock_name or "").upper()
        sym_up = str(stock_symbol or "").upper()
        if _BANK_NAME_RE.search(name_up) or (sym_up.endswith("BANK") and "HOUSING" not in name_up):
            return "NSE:NIFTY BANK"
    for sk in sector_keys:
        sym = sk.split(":", 1)[-1]
        if normalized(sym) == norm_sec or normalized(sym.removeprefix("NIFTY ")) == norm_sec:
            return sk
        if norm_sec in _SECTOR_ALIASES.get(sk, ()):
            return sk
    return None


def resolve_sector_members(
    catalog: Mapping[str, dict[str, Any]],
    selected: set[str],
    sector_keys: Sequence[str],
    cfg_members: Mapping[str, list[str]],
    classification_doc: Optional[dict[str, Any]],
) -> tuple[dict[str, list[str]], str]:
    """Build per-sector stock lists strictly from dynamic catalog + explicit mappings."""
    members: dict[str, list[str]] = {sk: [] for sk in sector_keys}
    source_parts: list[str] = []

    if classification_doc:
        enriched = stepup_classification.enrich(catalog, classification_doc)
        matched_any = False
        for sym_key, item in enriched.items():
            if sym_key not in selected or item.get("kind") != "stock":
                continue
            sec_name = item.get("sector")
            if not sec_name:
                continue
            target = _match_sector_key(
                sec_name,
                sector_keys,
                str(item.get("name") or ""),
                str(item.get("symbol") or ""),
            )
            if target and sym_key not in members[target]:
                members[target].append(sym_key)
                matched_any = True
        if matched_any:
            source_parts.append("operator_classification")

    assigned_any = False
    for sk in sector_keys:
        for sym_key in cfg_members.get(sk, ()):
            item = catalog.get(sym_key)
            if item and item.get("kind") == "stock" and item.get("quote_supported", True) and sym_key not in members[sk]:
                members[sk].append(sym_key)
                assigned_any = True
    if assigned_any:
        source_parts.append("account_sector_map")

    for sk in members:
        members[sk].sort()

    source = "+".join(source_parts) if source_parts else "unmapped"
    return members, source


def _resample_15m_to_30m_by_day(bars_by_day: Mapping[date, list[Candle]]) -> dict[date, list[Candle]]:
    """Aggregate aligned NSE 15-minute candles into 30-minute bars (halves Kite API load)."""
    out: dict[date, list[Candle]] = {}
    open_mins = 9 * 60 + 15
    for sday, bars in bars_by_day.items():
        buckets: dict[int, list[Candle]] = {}
        for b in bars:
            bt = b.ts.astimezone(IST) if b.ts.tzinfo else b.ts.replace(tzinfo=IST)
            mins = bt.hour * 60 + bt.minute
            if mins < open_mins:
                continue
            slot = (mins - open_mins) // 30
            buckets.setdefault(slot, []).append(b)
        merged: list[Candle] = []
        for slot in sorted(buckets):
            chunk = buckets[slot]
            merged.append(
                Candle(
                    ts=chunk[0].ts,
                    open=chunk[0].open,
                    high=max(c.high for c in chunk),
                    low=min(c.low for c in chunk),
                    close=chunk[-1].close,
                    volume=sum(c.volume for c in chunk),
                )
            )
        if merged:
            out[sday] = merged
    return out


def _prioritized_sector_stocks(
    sector_keys: Sequence[str],
    sector_members: Mapping[str, list[str]],
    catalog: Mapping[str, dict[str, Any]],
    *,
    per_sector_limit: int = 12,
    total_limit: int = 72,
) -> list[str]:
    """Select balanced F&O-first equities per sector so no sector suffers alphabet starvation."""
    chosen: list[str] = []
    seen: set[str] = set()
    for sk in sector_keys:
        pool = sorted(
            sector_members.get(sk, ()),
            key=lambda k: (
                not bool(catalog.get(k, {}).get("option_eligible")),
                not bool(catalog.get(k, {}).get("fno")),
                k,
            ),
        )
        added = 0
        for sym in pool:
            if sym not in seen:
                seen.add(sym)
                chosen.append(sym)
                added += 1
                if added >= per_sector_limit or len(chosen) >= total_limit:
                    break
        if len(chosen) >= total_limit:
            break
    return chosen


def _parse_candles(payload: Any, session_day: date) -> tuple[list[Candle], list[Candle]]:
    today_bars: list[Candle] = []
    prev_bars: list[Candle] = []
    if not isinstance(payload, dict) or not isinstance(payload.get("candles"), list):
        return today_bars, prev_bars
    prev_day = _previous_regular_session(session_day)
    for row in payload["candles"]:
        if not isinstance(row, list) or len(row) < 5:
            continue
        ts_raw = datetime.fromisoformat(str(row[0]))
        ts = ts_raw.astimezone(IST) if ts_raw.tzinfo else ts_raw.replace(tzinfo=IST)
        vol = float(row[5]) if len(row) >= 6 and row[5] is not None else 0.0
        c = Candle(ts=ts, open=float(row[1]), high=float(row[2]), low=float(row[3]), close=float(row[4]), volume=vol)
        if ts.date() == session_day:
            today_bars.append(c)
        elif ts.date() == prev_day:
            prev_bars.append(c)
    today_bars.sort(key=lambda b: b.ts)
    prev_bars.sort(key=lambda b: b.ts)
    return today_bars, prev_bars


def _build_specs(sector_keys: Sequence[str], catalog: Mapping[str, dict[str, Any]]) -> list[SectorSpec]:
    specs: list[SectorSpec] = []
    for sk in sector_keys:
        item = catalog.get(sk)
        ts = item["symbol"] if item else sk.split(":", 1)[-1]
        label = _DEFAULT_LABELS.get(sk) or ts.replace("NIFTY ", "")
        specs.append(SectorSpec(key=sk, label=label, tradingsymbol=ts))
    return specs


async def acquire_account_context(user_id: str, account_id: str) -> tuple[Any, dict[str, dict[str, Any]], set[str], str, str]:
    acct = accounts.get_active(user_id)
    if not acct or not acct.connected or acct.is_paper or str(acct.id) != account_id:
        raise HTTPException(403, "Active real Kite account required")
    client = await accounts.acquire_client(acct)
    master, mf, _ = await client.get_strategy_instrument_catalog()
    day = datetime.now(IST).date()
    catalog = discover(master, mf, day)
    uni_key = strategy_universe_config.config_key(user_id, str(acct.id))
    uni_cfg = strategy_universe_config.load_config(uni_key)
    selected = selected_keys(catalog, uni_cfg)
    return client, catalog, selected, uni_key, fingerprint(catalog, selected)


async def evaluate_live_or_session(
    *,
    user_id: str,
    account_id: str,
    session_date: Optional[date] = None,
) -> dict[str, Any]:
    now = datetime.now(IST)
    target_day = session_date or latest_regular_session(now)
    if target_day > now.date():
        raise HTTPException(400, "Future session date is not valid")
    if (now.date() - target_day).days > 60:
        raise HTTPException(400, "Session date outside bounded 60-day lookup window")
    try:
        if not is_trading_day(target_day, "NSE"):
            raise HTTPException(422, f"{target_day.isoformat()} is not a regular NSE trading session")
    except LookupError as exc:
        raise HTTPException(422, str(exc)) from None

    client, catalog, selected, uni_key, uni_fp = await acquire_account_context(user_id, account_id)
    acct_cfg_dict = load_account_config(user_id, account_id)
    cfg = StrategyConfig(
        clv_bull=acct_cfg_dict["clv_bull"],
        clv_bear=acct_cfg_dict["clv_bear"],
        min_body_ratio=acct_cfg_dict["min_body_ratio"],
        top_sectors=acct_cfg_dict["top_sectors"],
        per_sector_stocks=acct_cfg_dict["per_sector_stocks"],
        max_exhaustion_pct=acct_cfg_dict["max_exhaustion_pct"],
        max_stop_pct=acct_cfg_dict["max_stop_pct"],
        min_effective_rr=acct_cfg_dict["min_effective_rr"],
        max_concurrent_picks=acct_cfg_dict["max_concurrent_picks"],
        allow_overlap_bank_fin=acct_cfg_dict["allow_overlap_bank_fin"],
        anchor_index=acct_cfg_dict["anchor_index"],
        sector_keys=tuple(acct_cfg_dict["sector_keys"]),
    )

    doc, classification_issue = _load_sector_classification(uni_key, now)
    sector_members, mapping_source = resolve_sector_members(
        catalog,
        selected,
        cfg.sector_keys,
        acct_cfg_dict["sector_members"],
        doc,
    )

    anchor_item = catalog.get(cfg.anchor_index)
    if not anchor_item or not anchor_item.get("instrument_token"):
        raise HTTPException(422, f"Benchmark index {cfg.anchor_index} unavailable in live broker catalog")

    prev_day = _previous_regular_session(target_day)
    frm = (prev_day - timedelta(days=3)).isoformat() + " 09:15:00"
    end_dt = min(now, datetime.combine(target_day, time(15, 30), IST)) if target_day == now.date() else datetime.combine(target_day, time(15, 30), IST)
    to = end_dt.strftime("%Y-%m-%d %H:%M:%S")

    async def _fetch_bars(token: int, interval: str) -> tuple[list[Candle], list[Candle]]:
        payload = await scanner_reads.history(client, token, interval, frm, to)
        return _parse_candles(payload, target_day)

    anchor_30m, anchor_prev_30m = await _fetch_bars(int(anchor_item["instrument_token"]), "30minute")
    anchor_prev_close = anchor_prev_30m[-1].close if anchor_prev_30m else (anchor_30m[0].open if anchor_30m else 0.0)

    specs = _build_specs(cfg.sector_keys, catalog)
    sector_bars_30m: dict[str, list[Candle]] = {}
    sector_prev_close: dict[str, float] = {}

    for spec in specs:
        item = catalog.get(spec.key)
        tok = item.get("instrument_token") if item else None
        if not tok:
            continue
        try:
            b30, p30 = await _fetch_bars(int(tok), "30minute")
            if b30:
                sector_bars_30m[spec.key] = b30
                sector_prev_close[spec.key] = p30[-1].close if p30 else b30[0].open
        except Exception as exc:  # noqa: BLE001
            log.debug("sector_rs index fetch failed for %s: %s", spec.key, exc)

    # Pre-rank sectors so snapshot only fetches constituent candles for picked sectors
    pre_anchor = evaluate_nifty_30m_anchor(anchor_30m, anchor_prev_close, now, cfg, symbol=cfg.anchor_index)
    pre_counts = {spec.key: len(sector_members.get(spec.key, ())) for spec in specs}
    pre_sectors = rank_sectors(pre_anchor, specs, sector_bars_30m, sector_prev_close, pre_counts, cfg)
    active_sector_keys = [s.index_key for s in pre_sectors if s.picked] if pre_anchor.regime in ("BULLISH", "BEARISH") else []
    unique_stock_keys = _prioritized_sector_stocks(
        active_sector_keys,
        sector_members,
        catalog,
        per_sector_limit=14,
        total_limit=48,
    )
    stock_bars_30m: dict[str, list[Candle]] = {}
    stock_bars_15m: dict[str, list[Candle]] = {}
    stock_prev_30m: dict[str, list[Candle]] = {}
    stock_prev_close: dict[str, float] = {}
    stock_ltp: dict[str, float] = {}

    for sym_key in unique_stock_keys:
        item = catalog.get(sym_key)
        tok = item.get("instrument_token") if item else None
        if not tok:
            continue
        try:
            b30, p30 = await _fetch_bars(int(tok), "30minute")
            b15, _ = await _fetch_bars(int(tok), "15minute")
            if b30 and b15:
                stock_bars_30m[sym_key] = b30
                stock_bars_15m[sym_key] = b15
                stock_prev_30m[sym_key] = p30
                stock_prev_close[sym_key] = p30[-1].close if p30 else b30[0].open
        except Exception as exc:  # noqa: BLE001
            log.debug("sector_rs stock history fetch failed for %s: %s", sym_key, exc)

    market_live = target_day == now.date() and is_market_open(now, exchange="NSE")
    if market_live and stock_bars_15m:
        quote_keys = list(stock_bars_15m.keys())
        batches = scanner_reads.QuoteBatches(50, 0.25)
        try:
            quotes = await batches.collect(quote_keys, lambda chunk: scanner_reads.quotes(client, chunk))
            for sym_key, q in quotes.items():
                if isinstance(q, dict) and isinstance(q.get("last_price"), (int, float)) and q["last_price"] > 0:
                    stock_ltp[sym_key] = float(q["last_price"])
        except Exception as exc:  # noqa: BLE001
            log.debug("sector_rs live quote overlay skipped: %s", exc)

    result = evaluate_session(
        session_date=target_day.isoformat(),
        now_ist=now,
        anchor_bars_30m=anchor_30m,
        anchor_prev_close=anchor_prev_close,
        sector_specs=specs,
        sector_bars_30m=sector_bars_30m,
        sector_prev_close=sector_prev_close,
        sector_members=sector_members,
        stock_bars_30m=stock_bars_30m,
        stock_bars_15m=stock_bars_15m,
        stock_prev_bars_30m=stock_prev_30m,
        stock_prev_close=stock_prev_close,
        stock_ltp=stock_ltp,
        cfg=cfg,
    )

    payload = asdict(result)
    payload["anchor"]["confirmed_at"] = result.anchor.confirmed_at.isoformat() if result.anchor.confirmed_at else None
    payload["evaluated_at"] = result.evaluated_at.isoformat()
    for c in payload["candidates"]:
        if c.get("signal_at") is not None:
            c["signal_at"] = c["signal_at"].isoformat()
    if payload["winner"] and payload["winner"].get("signal_at") is not None:
        payload["winner"]["signal_at"] = payload["winner"]["signal_at"].isoformat()

    payload.update(
        {
            "strategy": "sector_rs",
            "strategy_name": "Sector RS",
            "market_open": market_live,
            "mapping_source": mapping_source,
            "classification_issue": classification_issue if mapping_source == "unmapped" else None,
            "universe_fingerprint": uni_fp,
            "catalog_count": len(catalog),
            "selected_count": len(selected),
            "config": acct_cfg_dict,
            "read_only": True,
            "live_execution": False,
            "auto_execution": False,
            "order_eligible": market_live,
            "disclaimer": "Read-only Sector RS signals. Clicking Buy/Sell opens a manual order confirmation ticket only; never auto-executes.",
        }
    )
    return payload


_SCAN_TASKS: dict[str, asyncio.Task[None]] = {}
_SCAN_META: dict[str, dict[str, Any]] = {}
_LIVE_STALE_S = 180.0
_CLOSED_STALE_S = 900.0
_DEFAULT_LOOKBACK_SESSIONS = 10


def _recent_regular_sessions(now_ist: datetime, count: int = _DEFAULT_LOOKBACK_SESSIONS) -> list[date]:
    days: list[date] = []
    probe = now_ist.astimezone(IST).date()
    for _ in range(45):
        if len(days) >= count:
            break
        try:
            if is_trading_day(probe, "NSE"):
                if probe == now_ist.astimezone(IST).date() and now_ist.astimezone(IST).time() < time(9, 15):
                    pass
                else:
                    days.append(probe)
        except LookupError:
            break
        probe -= timedelta(days=1)
    return sorted(days)


def _group_candles_by_day(payload: Any) -> dict[date, list[Candle]]:
    grouped: dict[date, list[Candle]] = {}
    if not isinstance(payload, dict) or not isinstance(payload.get("candles"), list):
        return grouped
    for row in payload["candles"]:
        if not isinstance(row, list) or len(row) < 5:
            continue
        ts_raw = datetime.fromisoformat(str(row[0]))
        ts = ts_raw.astimezone(IST) if ts_raw.tzinfo else ts_raw.replace(tzinfo=IST)
        if not (time(9, 15) <= ts.time() <= time(15, 29)):
            continue
        vol = float(row[5]) if len(row) >= 6 and row[5] is not None else 0.0
        c = Candle(
            ts=ts,
            open=float(row[1]),
            high=float(row[2]),
            low=float(row[3]),
            close=float(row[4]),
            volume=vol,
        )
        grouped.setdefault(ts.date(), []).append(c)
    for bars in grouped.values():
        bars.sort(key=lambda b: b.ts)
    return grouped


async def _run_multi_day_scan(
    user_id: str,
    account_id: str,
    scope: str,
    sessions: list[date],
) -> None:
    now = datetime.now(IST)
    try:
        client, catalog, selected, uni_key, _ = await acquire_account_context(user_id, account_id)
        acct_cfg_dict = load_account_config(user_id, account_id)
        cfg = StrategyConfig(
            clv_bull=acct_cfg_dict["clv_bull"],
            clv_bear=acct_cfg_dict["clv_bear"],
            min_body_ratio=acct_cfg_dict["min_body_ratio"],
            top_sectors=acct_cfg_dict["top_sectors"],
            per_sector_stocks=acct_cfg_dict["per_sector_stocks"],
            max_exhaustion_pct=acct_cfg_dict["max_exhaustion_pct"],
            max_stop_pct=acct_cfg_dict["max_stop_pct"],
            min_effective_rr=acct_cfg_dict["min_effective_rr"],
            max_concurrent_picks=acct_cfg_dict["max_concurrent_picks"],
            allow_overlap_bank_fin=acct_cfg_dict["allow_overlap_bank_fin"],
            anchor_index=acct_cfg_dict["anchor_index"],
            sector_keys=tuple(acct_cfg_dict["sector_keys"]),
        )
        doc, _ = _load_sector_classification(uni_key, now)
        sector_members, mapping_source = resolve_sector_members(
            catalog, selected, cfg.sector_keys, acct_cfg_dict["sector_members"], doc
        )
        anchor_item = catalog.get(cfg.anchor_index)
        if not anchor_item or not anchor_item.get("instrument_token"):
            _SCAN_META[scope] = {
                "scan_state": "error",
                "scanned_count": 0,
                "universe_count": 0,
                "source_note": f"Benchmark {cfg.anchor_index} unavailable in live broker catalog.",
                "completed_at": now.timestamp(),
            }
            return

        first_prev = _previous_regular_session(sessions[0])
        frm = (first_prev - timedelta(days=3)).isoformat() + " 09:15:00"
        last_day = sessions[-1]
        end_dt = min(now, datetime.combine(last_day, time(15, 30), IST)) if last_day == now.date() else datetime.combine(last_day, time(15, 30), IST)
        to = end_dt.strftime("%Y-%m-%d %H:%M:%S")

        specs = _build_specs(cfg.sector_keys, catalog)
        _SCAN_META[scope] = {
            "scan_state": "scanning",
            "scanned_count": 0,
            "universe_count": 1 + len(specs),
            "source_note": f"Evaluating {len(sessions)} NSE sessions across Nifty 50 & {len(specs)} sectors…",
            "completed_at": 0.0,
        }

        anchor_30_by_day = _group_candles_by_day(
            await scanner_reads.history(client, int(anchor_item["instrument_token"]), "30minute", frm, to)
        )
        done = 1
        _SCAN_META[scope]["scanned_count"] = done

        sec_30_by_key: dict[str, dict[date, list[Candle]]] = {}
        for spec in specs:
            item = catalog.get(spec.key)
            tok = item.get("instrument_token") if item else None
            if tok:
                try:
                    sec_30_by_key[spec.key] = _group_candles_by_day(
                        await scanner_reads.history(client, int(tok), "30minute", frm, to)
                    )
                except Exception as exc:  # noqa: BLE001
                    log.debug("sector_rs multi-day sector fetch failed for %s: %s", spec.key, exc)
            done += 1
            _SCAN_META[scope]["scanned_count"] = done

        # Pre-compute which sectors qualified as Top-N across any session so stock fetching stays focused & fast.
        active_sector_keys: list[str] = []
        active_set: set[str] = set()
        sec_counts = {spec.key: len(sector_members.get(spec.key, ())) for spec in specs}
        for sday in sessions:
            a_bars = anchor_30_by_day.get(sday, [])
            if not a_bars:
                continue
            pday = _previous_regular_session(sday)
            prev_a = anchor_30_by_day.get(pday, [])
            a_prev = prev_a[-1].close if prev_a else a_bars[0].open
            anchor_eval = evaluate_nifty_30m_anchor(a_bars, a_prev, now, cfg, symbol=cfg.anchor_index)
            if anchor_eval.regime not in ("BULLISH", "BEARISH"):
                continue
            confirm_end = 1
            if anchor_eval.confirmed_at is not None:
                for idx, b in enumerate(a_bars):
                    bt = b.ts.astimezone(IST) if b.ts.tzinfo else b.ts.replace(tzinfo=IST)
                    if bt <= anchor_eval.confirmed_at:
                        confirm_end = idx + 1
            sec_day = {k: by_d[sday][:confirm_end] for k, by_d in sec_30_by_key.items() if by_d.get(sday)}
            sec_prev = {
                k: (by_d[pday][-1].close if by_d.get(pday) else by_d[sday][0].open)
                for k, by_d in sec_30_by_key.items()
                if by_d.get(sday)
            }
            for s in rank_sectors(anchor_eval, specs, sec_day, sec_prev, sec_counts, cfg):
                if s.picked and s.index_key not in active_set:
                    active_set.add(s.index_key)
                    active_sector_keys.append(s.index_key)

        unique_stocks = _prioritized_sector_stocks(
            active_sector_keys or list(cfg.sector_keys),
            sector_members,
            catalog,
            per_sector_limit=12,
            total_limit=60,
        )
        total_items = 1 + len(specs) + len(unique_stocks)
        _SCAN_META[scope] = {
            "scan_state": "scanning",
            "scanned_count": done,
            "universe_count": total_items,
            "source_note": f"Scanning {len(sessions)} NSE sessions across {len(unique_stocks)} constituents…",
            "completed_at": 0.0,
        }

        stock_30_by_key: dict[str, dict[date, list[Candle]]] = {}
        stock_15_by_key: dict[str, dict[date, list[Candle]]] = {}
        for sym_key in unique_stocks:
            item = catalog.get(sym_key)
            tok = item.get("instrument_token") if item else None
            if tok:
                try:
                    b15 = _group_candles_by_day(
                        await scanner_reads.history(client, int(tok), "15minute", frm, to)
                    )
                    if b15:
                        stock_15_by_key[sym_key] = b15
                        stock_30_by_key[sym_key] = _resample_15m_to_30m_by_day(b15)
                except Exception as exc:  # noqa: BLE001
                    log.debug("sector_rs multi-day stock fetch failed for %s: %s", sym_key, exc)
            done += 1
            _SCAN_META[scope]["scanned_count"] = done

        market_live = is_market_open(now, exchange="NSE")
        live_ltp: dict[str, float] = {}
        if market_live and stock_15_by_key:
            batches = scanner_reads.QuoteBatches(50, 0.25)
            try:
                quotes = await batches.collect(
                    list(stock_15_by_key.keys()),
                    lambda chunk: scanner_reads.quotes(client, chunk),
                )
                for sym_key, q in quotes.items():
                    if isinstance(q, dict) and isinstance(q.get("last_price"), (int, float)) and q["last_price"] > 0:
                        live_ltp[sym_key] = float(q["last_price"])
            except Exception as exc:  # noqa: BLE001
                log.debug("sector_rs live quotes skipped: %s", exc)

        all_days: list[dict[str, Any]] = []
        all_signals: list[dict[str, Any]] = []
        unmapped_union: set[str] = set()

        for sday in sessions:
            a_bars = anchor_30_by_day.get(sday, [])
            if not a_bars:
                continue
            pday = _previous_regular_session(sday)
            prev_anchor_bars = anchor_30_by_day.get(pday, [])
            anchor_prev_close = prev_anchor_bars[-1].close if prev_anchor_bars else a_bars[0].open

            sec_day_bars = {k: by_d[sday] for k, by_d in sec_30_by_key.items() if by_d.get(sday)}
            sec_prev_close = {
                k: (by_d[pday][-1].close if by_d.get(pday) else by_d[sday][0].open)
                for k, by_d in sec_30_by_key.items()
                if by_d.get(sday)
            }
            st_30_day = {k: by_d[sday] for k, by_d in stock_30_by_key.items() if by_d.get(sday)}
            st_15_day = {k: by_d[sday] for k, by_d in stock_15_by_key.items() if by_d.get(sday)}
            st_prev_30 = {k: by_d.get(pday, []) for k, by_d in stock_30_by_key.items() if by_d.get(sday)}
            st_prev_close = {
                k: (by_d[pday][-1].close if by_d.get(pday) else by_d[sday][0].open)
                for k, by_d in stock_30_by_key.items()
                if by_d.get(sday)
            }

            is_live_day = sday == now.date() and market_live
            day_summary, day_rows = evaluate_session_feed_rows(
                session_date=sday.isoformat(),
                now_ist=now,
                is_live_session=is_live_day,
                anchor_bars_30m=a_bars,
                anchor_prev_close=anchor_prev_close,
                sector_specs=specs,
                sector_bars_30m=sec_day_bars,
                sector_prev_close=sec_prev_close,
                sector_members=sector_members,
                stock_bars_30m=st_30_day,
                stock_bars_15m=st_15_day,
                stock_prev_bars_30m=st_prev_30,
                stock_prev_close=st_prev_close,
                stock_ltp=live_ltp if is_live_day else {},
                cfg=cfg,
            )
            all_days.append(day_summary)
            all_signals.extend(day_rows)
            for u in day_summary.get("unmapped_sectors") or []:
                unmapped_union.add(str(u))

        all_days.sort(key=lambda d: str(d.get("session_date") or ""), reverse=True)
        all_signals.sort(
            key=lambda r: (
                str(r.get("session_date") or ""),
                1 if r.get("selected_pick") else 0,
                -(int(r.get("consolidated_rank") or 99)),
            ),
            reverse=True,
        )

        await asyncio.to_thread(
            signal_store.upsert_feed,
            scope,
            all_signals,
            all_days,
            today_iso=now.date().isoformat(),
            universe_count=len(unique_stocks),
            mapping_source=mapping_source,
            unmapped_sectors=sorted(unmapped_union),
            as_of=now.isoformat(),
        )
        _SCAN_META[scope] = {
            "scan_state": "ready",
            "scanned_count": total_items,
            "universe_count": len(unique_stocks),
            "source_note": None,
            "completed_at": datetime.now(IST).timestamp(),
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("sector_rs background scan failed for scope=%s: %s", scope, exc)
        _SCAN_META[scope] = {
            "scan_state": "error",
            "scanned_count": 0,
            "universe_count": 0,
            "source_note": "Could not scan Kite for Sector RS — tap Retry.",
            "completed_at": datetime.now(IST).timestamp(),
        }
    finally:
        _SCAN_TASKS.pop(scope, None)


def get_signals_feed(
    *,
    user_id: str,
    account_id: Optional[str],
    now_ist: Optional[datetime] = None,
    session_date: Optional[str] = None,
    scope_filter: str = "all",
    force: bool = False,
) -> dict[str, Any]:
    """Return multi-day historical + live Sector RS signals immediately and dispatch background scan if needed."""
    now = (now_ist or datetime.now(IST)).astimezone(IST)
    market_open = is_market_open(now, exchange="NSE")
    acct = accounts.get_active(user_id)
    if not acct or not acct.connected or acct.is_paper:
        return _empty_feed(
            now=now,
            market_open=market_open,
            scan_state="disconnected",
            source_note="Connect a real Zerodha Kite account to load multi-day and live Sector RS signals.",
        )

    aid = str(acct.id)
    if account_id and account_id != aid:
        return _empty_feed(
            now=now,
            market_open=market_open,
            scan_state="account_mismatch",
            source_note="Active Kite account changed — tap Refresh to load signals.",
        )

    scope = signal_store.scope_key(user_id, aid)
    signals, days, meta = signal_store.load_feed(scope, reference_date=now.date().isoformat())

    mem = _SCAN_META.get(scope, {})
    task = _SCAN_TASKS.get(scope)
    scanning = task is not None and not task.done()
    stale_limit = _LIVE_STALE_S if market_open else _CLOSED_STALE_S
    last_done = float(mem.get("completed_at") or 0.0)
    needs_scan = force or not days or (now.timestamp() - last_done > stale_limit)

    if not scanning and needs_scan:
        sessions = _recent_regular_sessions(now, _DEFAULT_LOOKBACK_SESSIONS)
        if sessions:
            _SCAN_META[scope] = {
                "scan_state": "scanning",
                "scanned_count": 0,
                "universe_count": 0,
                "source_note": "Scanning recent NSE sessions for Sector RS…",
                "completed_at": last_done,
            }
            _SCAN_TASKS[scope] = asyncio.create_task(
                _run_multi_day_scan(user_id, aid, scope, sessions)
            )
            scanning = True
            mem = _SCAN_META[scope]

    filtered_signals = signals
    if session_date:
        filtered_signals = [r for r in filtered_signals if str(r.get("session_date") or "")[:10] == session_date[:10]]
    if scope_filter == "picked":
        filtered_signals = [r for r in filtered_signals if r.get("selected_pick")]
    elif scope_filter == "live":
        filtered_signals = [r for r in filtered_signals if r.get("status") == "ACTIVE"]

    closed_rows = [r for r in filtered_signals if r.get("status") in ("TARGET_HIT", "STOP_HIT", "EOD_EXIT")]
    wins = sum(1 for r in closed_rows if float(r.get("points_diff") or 0.0) > 0)
    losses = sum(1 for r in closed_rows if float(r.get("points_diff") or 0.0) < 0)
    net_points = round(sum(float(r.get("points_diff") or 0.0) for r in closed_rows), 2)
    active_count = sum(1 for r in filtered_signals if r.get("status") == "ACTIVE")

    scan_state = "scanning" if scanning else (str(mem.get("scan_state")) if mem.get("scan_state") == "error" and not signals else ("ready" if (signals or days) else "empty"))
    unmapped = (meta or {}).get("unmapped_sectors") or []
    mapping_source = (meta or {}).get("mapping_source") or "unmapped"
    if not signals and scanning and mapping_source == "unmapped":
        days = []
        unmapped = []
    universe_count = int(mem.get("universe_count") or (meta or {}).get("universe_count") or 0)

    return {
        "strategy": "sector_rs",
        "strategy_name": "Sector RS",
        "source": "live_kite" if (signals or days) else scan_state,
        "source_note": mem.get("source_note"),
        "scan_state": scan_state,
        "scanned_count": int(mem.get("scanned_count") or 0),
        "universe_count": universe_count,
        "market_open": market_open,
        "as_of": (meta or {}).get("as_of") or now.isoformat(),
        "total_signals": len(filtered_signals),
        "active_count": active_count,
        "closed_count": len(closed_rows),
        "wins": wins,
        "losses": losses,
        "net_points": net_points,
        "mapping_source": mapping_source,
        "unmapped_sectors": unmapped,
        "days": days,
        "signals": filtered_signals,
        "rules_summary": {
            "style": "Top-Down Nifty 30m RS · Top 3 Sectors · 30m/15m S/R · LTP Proximity Gate",
            "entry_window": "09:45–14:30 IST",
            "eod_exit": "15:15 IST",
            "filters": "09:45 30m CLV/Body + Top 3 RS Sectors + ChaseBand + Eff R:R >= 1.5",
        },
        "read_only": True,
        "live_execution": False,
        "auto_execution": False,
        "disclaimer": "Read-only Sector RS signals. Clicking Buy/Sell opens a manual confirmation ticket only; never auto-executes.",
    }


def _empty_feed(
    *,
    now: datetime,
    market_open: bool,
    scan_state: str,
    source_note: str,
) -> dict[str, Any]:
    return {
        "strategy": "sector_rs",
        "strategy_name": "Sector RS",
        "source": scan_state,
        "source_note": source_note,
        "scan_state": scan_state,
        "scanned_count": 0,
        "universe_count": 0,
        "market_open": market_open,
        "as_of": now.isoformat(),
        "total_signals": 0,
        "active_count": 0,
        "closed_count": 0,
        "wins": 0,
        "losses": 0,
        "net_points": 0.0,
        "mapping_source": "unmapped",
        "unmapped_sectors": [],
        "days": [],
        "signals": [],
        "rules_summary": {
            "style": "Top-Down Nifty 30m RS · Top 3 Sectors · 30m/15m S/R · LTP Proximity Gate",
            "entry_window": "09:45–14:30 IST",
            "eod_exit": "15:15 IST",
            "filters": "09:45 30m CLV/Body + Top 3 RS Sectors + ChaseBand + Eff R:R >= 1.5",
        },
        "read_only": True,
        "live_execution": False,
        "auto_execution": False,
        "disclaimer": "Read-only Sector RS signals. Clicking Buy/Sell opens a manual confirmation ticket only; never auto-executes.",
    }

