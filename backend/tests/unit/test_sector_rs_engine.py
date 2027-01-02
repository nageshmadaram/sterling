"""Unit tests for the pure Sector RS top-down intraday strategy engine."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.engines.sector_rs import (
    Candle,
    DEFAULT_SECTOR_INDICES,
    SectorSpec,
    StrategyConfig,
    classify_ltp_proximity,
    evaluate_nifty_30m_anchor,
    evaluate_session,
    evaluate_session_feed_rows,
    evaluate_trade_lifecycle,
    signal_store,
)

IST = ZoneInfo("Asia/Kolkata")


def _ts(hh: int, mm: int, day: int = 2) -> datetime:
    return datetime(2027, 1, day, hh, mm, tzinfo=IST)


def _specs() -> list[SectorSpec]:
    return [SectorSpec(key=k, label=lbl, tradingsymbol=k.split(":", 1)[1]) for k, lbl in DEFAULT_SECTOR_INDICES]


def test_pre_0945_wait_blocks_premature_bias():
    cfg = StrategyConfig()
    bars = [Candle(_ts(9, 15), 24540, 24645, 24530, 24628)]
    anchor = evaluate_nifty_30m_anchor(bars, 24500.0, _ts(9, 32), cfg)
    assert anchor.regime == "PRE_30M_CLOSE"
    assert anchor.confirmed_at is None


def test_bullish_and_bearish_and_chop_anchor_classification():
    cfg = StrategyConfig()
    # Bullish: CLV = (24628-24530)/(24645-24530) = 0.85, Body = 88/115 = 0.77
    bull = evaluate_nifty_30m_anchor([Candle(_ts(9, 15), 24540, 24645, 24530, 24628)], 24500.0, _ts(9, 50), cfg)
    assert bull.regime == "BULLISH"
    assert bull.clv >= 0.60

    # Bearish: CLV = (24458-24440)/(24585-24440) = 0.12
    bear = evaluate_nifty_30m_anchor([Candle(_ts(9, 15), 24570, 24585, 24440, 24458)], 24600.0, _ts(9, 50), cfg)
    assert bear.regime == "BEARISH"
    assert bear.clv <= 0.40

    # Indecisive doji: Body = 8/82 = 0.10
    chop = evaluate_nifty_30m_anchor([Candle(_ts(9, 15), 24520, 24568, 24486, 24528)], 24518.0, _ts(9, 50), cfg)
    assert chop.regime == "NEUTRAL_CHOP"

    # Later 30m bar breaks above ORH 24568 cleanly
    breakout = evaluate_nifty_30m_anchor(
        [
            Candle(_ts(9, 15), 24520, 24568, 24486, 24528),
            Candle(_ts(9, 45), 24530, 24610, 24525, 24602),
        ],
        24518.0,
        _ts(10, 20),
        cfg,
    )
    assert breakout.regime == "BULLISH"
    assert breakout.or_high == 24568.0


def test_ltp_proximity_anti_early_and_anti_late_states():
    # LONG: Entry 1000, SL 985 (Risk=15), T1 1032 (Reward=32), ChaseBand = min(3.5, 4.5, 8) = 3.5
    early = classify_ltp_proximity("LONG", 1000.0, 985.0, 1032.0, 992.0)
    assert early[0] == "TOO_EARLY"

    armed = classify_ltp_proximity("LONG", 1000.0, 985.0, 1032.0, 998.0)
    assert armed[0] == "ARMED_WATCH"

    optimal = classify_ltp_proximity("LONG", 1000.0, 985.0, 1032.0, 1001.5)
    assert optimal[0] == "OPTIMAL_ENTRY"
    assert optimal[5] >= 1.5

    late = classify_ltp_proximity("LONG", 1000.0, 985.0, 1032.0, 1009.0)
    assert late[0] == "TOO_LATE"

    invalid = classify_ltp_proximity("LONG", 1000.0, 985.0, 1032.0, 984.0)
    assert invalid[0] == "INVALIDATED"

    # SHORT mirror: Entry 1260, SL 1274, T1 1226
    s_opt = classify_ltp_proximity("SHORT", 1260.0, 1274.0, 1226.0, 1258.5)
    assert s_opt[0] == "OPTIMAL_ENTRY"
    s_armed = classify_ltp_proximity("SHORT", 1260.0, 1274.0, 1226.0, 1262.0)
    assert s_armed[0] == "ARMED_WATCH"
    s_late = classify_ltp_proximity("SHORT", 1260.0, 1274.0, 1226.0, 1248.0)
    assert s_late[0] == "TOO_LATE"


def test_full_6_stage_bullish_consolidation_picks_closest_ltp():
    cfg = StrategyConfig(max_concurrent_picks=1)
    anchor_30 = [
        Candle(_ts(9, 15), 24540, 24645, 24530, 24628),
        Candle(_ts(9, 45), 24628, 24670, 24615, 24660),
    ]
    sec_bars = {
        "NSE:NIFTY AUTO": [Candle(_ts(9, 15), 22100, 22360, 22080, 22340)],      # +1.55% vs 22000
        "NSE:NIFTY REALTY": [Candle(_ts(9, 15), 1005, 1016, 1004, 1014)],        # +1.40% vs 1000
        "NSE:NIFTY IT": [Candle(_ts(9, 15), 40200, 40450, 40180, 40420)],        # +1.05% vs 40000
        "NSE:NIFTY BANK": [Candle(_ts(9, 15), 52100, 52320, 52050, 52300)],      # +0.58% vs 52000
        "NSE:NIFTY FIN SERVICE": [Candle(_ts(9, 15), 24050, 24120, 24000, 24100)],  # +0.42% vs 24000
        "NSE:NIFTY PHARMA": [Candle(_ts(9, 15), 21000, 21020, 20920, 20940)],    # -0.29% vs 21000
    }
    sec_prev = {
        "NSE:NIFTY AUTO": 22000.0,
        "NSE:NIFTY REALTY": 1000.0,
        "NSE:NIFTY IT": 40000.0,
        "NSE:NIFTY BANK": 52000.0,
        "NSE:NIFTY FIN SERVICE": 24000.0,
        "NSE:NIFTY PHARMA": 21000.0,
    }
    members = {
        "NSE:NIFTY AUTO": ["NSE:M&M", "NSE:MARUTI"],
        "NSE:NIFTY REALTY": ["NSE:DLF"],
        "NSE:NIFTY IT": ["NSE:INFY"],
        "NSE:NIFTY BANK": ["NSE:HDFCBANK"],
        "NSE:NIFTY FIN SERVICE": ["NSE:BAJFINANCE"],
        "NSE:NIFTY PHARMA": ["NSE:SUNPHARMA"],
    }

    def _mk15(base: float, last_close: float) -> list[Candle]:
        return [
            Candle(_ts(9, 15), base, base + 12, base - 4, base + 10),
            Candle(_ts(9, 30), base + 10, base + 20, base + 4, base + 17),
            Candle(_ts(9, 45), base + 17, base + 19, base - 2, base + 5),
            Candle(_ts(10, 0), base + 5, last_close + 2, base + 2, last_close),
        ]

    stock_30 = {
        "NSE:M&M": [Candle(_ts(9, 15), 2998, 3020, 2992, 3017), Candle(_ts(9, 45), 3017, 3027, 3012, 3024)],
        "NSE:MARUTI": [Candle(_ts(9, 15), 11050, 11120, 11030, 11110), Candle(_ts(9, 45), 11110, 11260, 11100, 11250)],
        "NSE:DLF": [Candle(_ts(9, 15), 830, 842, 828, 840), Candle(_ts(9, 45), 840, 858, 839, 856)],
        "NSE:INFY": [Candle(_ts(9, 15), 1872, 1890, 1870, 1884), Candle(_ts(9, 45), 1884, 1889, 1878, 1886)],
    }
    stock_15 = {
        "NSE:M&M": _mk15(3000, 3024),
        "NSE:MARUTI": _mk15(11050, 11250),
        "NSE:DLF": _mk15(830, 856),
        "NSE:INFY": _mk15(1872, 1886),
    }
    stock_prev_30 = {
        "NSE:M&M": [Candle(_ts(15, 0, day=1), 2960, 3095, 2955, 2970)],
        "NSE:MARUTI": [Candle(_ts(15, 0, day=1), 10900, 11400, 10880, 10950)],
        "NSE:DLF": [Candle(_ts(15, 0, day=1), 815, 875, 810, 825)],
        "NSE:INFY": [Candle(_ts(15, 0, day=1), 1845, 1935, 1840, 1855)],
    }
    stock_prev = {"NSE:M&M": 2970.0, "NSE:MARUTI": 10950.0, "NSE:DLF": 825.0, "NSE:INFY": 1855.0}
    stock_ltp = {
        "NSE:M&M": 3024.0,     # ORH 3020 -> Entry ~3021.51 -> right inside Optimal band!
        "NSE:MARUTI": 11250.0, # Way past ORH 11120 -> TOO_LATE
        "NSE:DLF": 856.0,      # Way past ORH 842 -> TOO_LATE
        "NSE:INFY": 1886.0,    # Below ORH 1890 -> ARMED_WATCH (avoid early)
    }

    res = evaluate_session(
        session_date="2027-01-02",
        now_ist=_ts(10, 15),
        anchor_bars_30m=anchor_30,
        anchor_prev_close=24500.0,
        sector_specs=_specs(),
        sector_bars_30m=sec_bars,
        sector_prev_close=sec_prev,
        sector_members=members,
        stock_bars_30m=stock_30,
        stock_bars_15m=stock_15,
        stock_prev_bars_30m=stock_prev_30,
        stock_prev_close=stock_prev,
        stock_ltp=stock_ltp,
        cfg=cfg,
    )

    assert res.anchor.regime == "BULLISH"
    picked_labels = [s.label for s in res.sectors if s.picked]
    assert picked_labels == ["Auto", "Realty", "IT"]
    assert res.winner is not None
    assert res.winner.tradingsymbol == "M&M"
    assert res.winner.state == "OPTIMAL_ENTRY"
    by_sym = {c.tradingsymbol: c for c in res.candidates}
    assert by_sym["DLF"].state == "TOO_LATE"
    assert by_sym["MARUTI"].state == "TOO_LATE"
    assert by_sym["INFY"].state in ("ARMED_WATCH", "TOO_EARLY")
    assert sum(1 for c in res.candidates if c.selected_pick) == 1


def test_causal_feed_lifecycle_and_sqlite_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(signal_store, "_db_path", lambda: tmp_path / "sector_rs_test.sqlite3")
    cfg = StrategyConfig(max_concurrent_picks=1)
    anchor_30 = [
        Candle(_ts(9, 15, day=1), 24540, 24645, 24530, 24628),
        Candle(_ts(9, 45, day=1), 24628, 24670, 24615, 24660),
    ]
    sec_bars = {
        "NSE:NIFTY AUTO": [Candle(_ts(9, 15, day=1), 22100, 22360, 22080, 22340)],
        "NSE:NIFTY REALTY": [Candle(_ts(9, 15, day=1), 1005, 1016, 1004, 1014)],
        "NSE:NIFTY IT": [Candle(_ts(9, 15, day=1), 40200, 40450, 40180, 40420)],
    }
    sec_prev = {"NSE:NIFTY AUTO": 22000.0, "NSE:NIFTY REALTY": 1000.0, "NSE:NIFTY IT": 40000.0}
    members = {"NSE:NIFTY AUTO": ["NSE:M&M"]}
    stock_30 = {"NSE:M&M": [Candle(_ts(9, 15, day=1), 2998, 3020, 2992, 3017), Candle(_ts(9, 45, day=1), 3017, 3098, 3012, 3095)]}
    stock_15 = {
        "NSE:M&M": [
            Candle(_ts(9, 15, day=1), 2998, 3012, 2992, 3008),
            Candle(_ts(9, 30, day=1), 3008, 3020, 3002, 3017),
            Candle(_ts(9, 45, day=1), 3017, 3020, 3010, 3016),
            Candle(_ts(10, 0, day=1), 3016, 3026, 3014, 3024),   # optimal entry trigger near 3021.51
            Candle(_ts(10, 15, day=1), 3024, 3098, 3022, 3094),  # hits target_1 (~3092/PDH 3095)
        ]
    }
    stock_prev_30 = {"NSE:M&M": [Candle(_ts(15, 0, day=1), 2960, 3095, 2955, 2970)]}

    day_summary, rows = evaluate_session_feed_rows(
        session_date="2027-01-01",
        now_ist=_ts(16, 0, day=2),
        is_live_session=False,
        anchor_bars_30m=anchor_30,
        anchor_prev_close=24500.0,
        sector_specs=_specs(),
        sector_bars_30m=sec_bars,
        sector_prev_close=sec_prev,
        sector_members=members,
        stock_bars_30m=stock_30,
        stock_bars_15m=stock_15,
        stock_prev_bars_30m=stock_prev_30,
        stock_prev_close={"NSE:M&M": 2970.0},
        stock_ltp={},
        cfg=cfg,
    )
    assert day_summary["anchor"]["regime"] == "BULLISH"
    assert len(rows) == 1
    assert rows[0]["status"] == "TARGET_HIT"
    assert rows[0]["points_diff"] > 0
    assert rows[0]["signal_time"] == "10:00 IST"

    scope = signal_store.scope_key("u1", "a1")
    saved = signal_store.upsert_feed(scope, rows, [day_summary], today_iso="2027-01-02", universe_count=1, mapping_source="account_sector_map")
    assert saved == 1
    loaded_sigs, loaded_days, meta = signal_store.load_feed(scope, reference_date="2027-01-02")
    assert len(loaded_sigs) == 1
    assert len(loaded_days) == 1
    assert loaded_sigs[0]["id"] == rows[0]["id"]
    assert meta["universe_count"] == 1

    lc_sl = evaluate_trade_lifecycle(
        "LONG",
        [Candle(_ts(10, 15, day=1), 3022, 3098, 2980, 3090)],  # touches both SL and T1 -> conservative STOP_HIT
        "10:00",
        3022.0,
        2994.0,
        3092.0,
        is_live_session=False,
    )
    assert lc_sl["status"] == "STOP_HIT"

    # Also verify historical intrabar trigger fill when 09:45 bar closes above the 0.35% close band
    stock_15_cross = {
        "NSE:M&M": [
            Candle(_ts(9, 15, day=1), 2998, 3012, 2992, 3008),
            Candle(_ts(9, 30, day=1), 3008, 3020, 3002, 3017),
            Candle(_ts(9, 45, day=1), 3017, 3042, 3016, 3040),   # crosses entry ~3021.51 & closes above chase band
            Candle(_ts(10, 0, day=1), 3040, 3098, 3036, 3095),   # reaches target
        ]
    }
    _, cross_rows = evaluate_session_feed_rows(
        session_date="2027-01-01",
        now_ist=_ts(16, 0, day=2),
        is_live_session=False,
        anchor_bars_30m=anchor_30,
        anchor_prev_close=24500.0,
        sector_specs=_specs(),
        sector_bars_30m=sec_bars,
        sector_prev_close=sec_prev,
        sector_members=members,
        stock_bars_30m=stock_30,
        stock_bars_15m=stock_15_cross,
        stock_prev_bars_30m=stock_prev_30,
        stock_prev_close={"NSE:M&M": 2970.0},
        stock_ltp={},
        cfg=cfg,
    )
    assert len(cross_rows) == 1
    assert cross_rows[0]["signal_time"] == "09:45 IST"
    assert cross_rows[0]["status"] == "TARGET_HIT"

