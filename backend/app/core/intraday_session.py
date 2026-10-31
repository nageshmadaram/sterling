"""The one intraday end-of-day clock every strategy flattens by (IST).

Zerodha's broker-side MIS auto square-off starts around 15:20-15:25 IST. A
strategy that waits until then races the broker: its own exit and the broker's
square-off can both fire, and the broker's runs at market with a charge. Every
intraday flatten path (Snapback's EOD pass, Gamma Unwind's intraday sweep, the
horizon ceiling and the trading-mode force-close) therefore uses the times here,
and none may be looser.

This module is deliberately import-free so ``app.core`` config modules can use it
without pulling in the trading calendar.
"""
from __future__ import annotations

from datetime import time
from typing import Final

#: Every intraday position (MIS or NRML) is flattened from this time on.
INTRADAY_FLAT_BY: Final[time] = time(15, 15)
INTRADAY_FLAT_BY_HHMM: Final[str] = "15:15"

#: No new intraday entry at or after this time: an entry must have room to
#: work before the flatten.
INTRADAY_ENTRY_CUTOFF: Final[time] = time(15, 0)
INTRADAY_ENTRY_CUTOFF_HHMM: Final[str] = "15:00"

#: A flatten that has not completed keeps retrying until this time; after it
#: the broker's own square-off owns any MIS remainder.
INTRADAY_FLAT_RETRY_UNTIL: Final[time] = time(15, 25)

__all__ = [
    "INTRADAY_FLAT_BY", "INTRADAY_FLAT_BY_HHMM", "INTRADAY_ENTRY_CUTOFF",
    "INTRADAY_ENTRY_CUTOFF_HHMM", "INTRADAY_FLAT_RETRY_UNTIL",
]
