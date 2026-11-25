"""Audit SG-01: the scalp lane's daily loss %, daily trade cap and cooldown bind live entries.

Before, these three settings were applied only in the backtest loop
(``engines/snapback/intraday.py``) while readiness reported them as limits.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services import snapback_dispatcher
from app.services.snapback_dispatcher import scalp_day_blockers
from app.services.snapback_readiness import REASON_TEXT

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 11, 13, 11, 0, tzinfo=IST)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _cfg(**over):
    base = dict(enabled=True, auto_execute=True, trading_mode="scalp",
                scalp_max_trades_per_day=3, scalp_daily_loss_pct=2.0, capital_inr=100_000.0,
                scalp_cooldown_bars=5, scalp_timeframe_minutes=1)
    base.update(over)
    return SimpleNamespace(**base)


def _pos(*, opened: datetime, status: str = "CLOSED", closed: datetime | None = None,
         pnl: float = 0.0, lane: str = "scalp"):
    return SimpleNamespace(lane=lane, status=status, opened_ms=_ms(opened),
                           closed_ms=_ms(closed) if closed else 0, realised_pnl=pnl)


def test_no_positions_no_blockers():
    assert scalp_day_blockers(_cfg(), [], now=NOW) == []


def test_daily_trade_cap_blocks_at_the_limit():
    rows = [_pos(opened=NOW - timedelta(hours=1, minutes=i), closed=NOW - timedelta(minutes=50))
            for i in range(3)]
    assert "scalp_daily_trade_cap" in scalp_day_blockers(_cfg(), rows, now=NOW)
    assert "scalp_daily_trade_cap" not in scalp_day_blockers(_cfg(scalp_max_trades_per_day=4), rows, now=NOW)


def test_open_and_entering_positions_count_toward_the_cap():
    rows = [_pos(opened=NOW - timedelta(minutes=30), status="OPEN"),
            _pos(opened=NOW - timedelta(minutes=20), status="ENTERING")]
    assert "scalp_daily_trade_cap" in scalp_day_blockers(_cfg(scalp_max_trades_per_day=2), rows, now=NOW)


def test_yesterdays_and_swing_positions_do_not_count():
    rows = [_pos(opened=NOW - timedelta(days=1), closed=NOW - timedelta(days=1), pnl=-50_000),
            _pos(opened=NOW - timedelta(hours=1), closed=NOW - timedelta(hours=1), pnl=-50_000, lane="swing")]
    assert scalp_day_blockers(_cfg(scalp_max_trades_per_day=1), rows, now=NOW) == []


def test_daily_loss_limit_uses_realised_scalp_pnl_against_capital():
    # 2% of ₹1,00,000 = ₹2,000.
    near = [_pos(opened=NOW - timedelta(hours=2), closed=NOW - timedelta(hours=1), pnl=-1_999)]
    hit = [_pos(opened=NOW - timedelta(hours=2), closed=NOW - timedelta(hours=1), pnl=-1_200),
           _pos(opened=NOW - timedelta(hours=2), closed=NOW - timedelta(hours=1), pnl=-800)]
    assert "scalp_daily_loss_limit" not in scalp_day_blockers(_cfg(), near, now=NOW)
    assert "scalp_daily_loss_limit" in scalp_day_blockers(_cfg(), hit, now=NOW)


def test_cooldown_counts_bars_since_the_last_exit():
    # 5 bars x 1 minute: an exit 5 minutes ago still blocks (backtest needs MORE than 5 bars).
    rows = [_pos(opened=NOW - timedelta(minutes=20), closed=NOW - timedelta(minutes=5))]
    assert "scalp_cooldown" in scalp_day_blockers(_cfg(), rows, now=NOW)
    rows = [_pos(opened=NOW - timedelta(minutes=20), closed=NOW - timedelta(minutes=5, seconds=1))]
    assert "scalp_cooldown" not in scalp_day_blockers(_cfg(), rows, now=NOW)
    # 15-minute bars stretch the same 5 bars to 75 minutes.
    rows = [_pos(opened=NOW - timedelta(hours=2), closed=NOW - timedelta(minutes=60))]
    assert "scalp_cooldown" in scalp_day_blockers(_cfg(scalp_timeframe_minutes=15), rows, now=NOW)


def test_zero_settings_disable_each_rule():
    rows = [_pos(opened=NOW - timedelta(minutes=10), closed=NOW - timedelta(minutes=1), pnl=-90_000)]
    cfg = _cfg(scalp_max_trades_per_day=0, scalp_daily_loss_pct=0.0, scalp_cooldown_bars=0)
    assert scalp_day_blockers(cfg, rows, now=NOW) == []


def test_every_code_has_operator_text():
    for code in ("scalp_daily_trade_cap", "scalp_daily_loss_limit", "scalp_cooldown"):
        assert REASON_TEXT[code]


class _Book:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def list(self, uid, *, statuses=None, account_id=""):
        self.calls.append((uid, account_id))
        return list(self.rows)


class _NoPlans:
    pass


def test_origination_blockers_include_scalp_limits_for_scalp_lanes_only():
    rows = [_pos(opened=NOW - timedelta(minutes=30), closed=NOW - timedelta(minutes=2), pnl=-5_000)]
    book = _Book(rows)
    got = snapback_dispatcher.origination_blockers(
        "u1", _cfg(), account_id="AC1", auto=False, now=NOW, plan_store=_NoPlans(), positions=book)
    assert {"scalp_daily_loss_limit", "scalp_cooldown"} <= set(got)
    assert book.calls == [("u1", "AC1")]

    swing = snapback_dispatcher.origination_blockers(
        "u1", _cfg(trading_mode="swing"), account_id="AC1", auto=False, now=NOW,
        plan_store=_NoPlans(), positions=_Book(rows))
    assert not any(b.startswith("scalp_") for b in swing)


def test_an_unreadable_book_blocks_instead_of_allowing():
    class _Broken:
        def list(self, *a, **k):
            raise OSError("disk")

    got = snapback_dispatcher.origination_blockers(
        "u1", _cfg(), account_id="AC1", auto=False, now=NOW, plan_store=_NoPlans(), positions=_Broken())
    assert "scalp_limits_unreadable:OSError" in got


def test_cross_day_loss_counts_close_date_not_open_date():
    rows = [_pos(opened=NOW - timedelta(days=1), closed=NOW - timedelta(hours=1), pnl=-3000,
                 lane="overnight")]
    got = scalp_day_blockers(_cfg(scalp_max_trades_per_day=1), rows, now=NOW)
    assert "scalp_daily_loss_limit" in got
    assert "scalp_daily_trade_cap" not in got


def test_cross_day_close_triggers_cooldown():
    rows = [_pos(opened=NOW - timedelta(days=1), closed=NOW - timedelta(minutes=2),
                 lane="overnight")]
    assert "scalp_cooldown" in scalp_day_blockers(_cfg(), rows, now=NOW)


def test_cross_day_loss_and_cooldown_bind_origination():
    rows = [_pos(opened=NOW - timedelta(days=1), closed=NOW - timedelta(minutes=2),
                 pnl=-3000, lane="overnight")]
    got = snapback_dispatcher.origination_blockers(
        "u1", _cfg(), account_id="AC1", auto=False, now=NOW,
        plan_store=_NoPlans(), positions=_Book(rows))
    assert {"scalp_daily_loss_limit", "scalp_cooldown"} <= set(got)
    assert "scalp_daily_trade_cap" not in got


def test_unsupported_entry_filter_blocks_origination_and_explains_reason():
    for key in ("use_pcr_filter", "use_oi_filter", "use_vwap_filter"):
        code = f"unsupported_entry_filter:{key}"
        cfg = _cfg(**{key: True})
        for auto in (True, False):
            got = snapback_dispatcher.origination_blockers(
                "u1", cfg, account_id="AC1", auto=auto, now=NOW,
                plan_store=_NoPlans(), positions=_Book([]))
            assert code in got
        assert "not implemented" in REASON_TEXT[code]
        swing = _cfg(trading_mode="swing", **{key: True})
        got = snapback_dispatcher.origination_blockers(
            "u1", swing, account_id="AC1", auto=False, now=NOW,
            plan_store=_NoPlans(), positions=_Book([]))
        assert code not in got
