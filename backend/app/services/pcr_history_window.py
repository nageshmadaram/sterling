"""Bounded history window and keyset paging policy (IST calendar days)."""
from dataclasses import dataclass
import re

DAY_MS=86400000
IST_OFFSET_MS=19800000
HORIZONS=("All","Scalp","Intraday","BTST","Expiry","Dual")
PAGE_SIZE=50

@dataclass(frozen=True)
class Window:
    start:int
    end:int
    snapshot:int
    days:int
    after:tuple|None


def window(now, *, until_ms=None, as_of_ms=None, days=7, cursor=""):
    snapshot=now if as_of_ms is None else as_of_ms
    if type(snapshot) is not int or not 15*DAY_MS<snapshot<=now:
        raise ValueError("Invalid history snapshot")
    if type(days) is not int or days not in (7,15):
        raise ValueError("History window must contain 7 or 15 days")
    # Include today, in IST. The snapshot separately excludes future saves.
    next_midnight=((snapshot+IST_OFFSET_MS)//DAY_MS+1)*DAY_MS-IST_OFFSET_MS
    end=next_midnight if until_ms is None else until_ms
    if (type(end) is not int or not days*DAY_MS<end<=next_midnight or
            (until_ms is not None and end>snapshot and
             (as_of_ms is None or end!=next_midnight))):
        raise ValueError("Invalid history window end")
    start=end-days*DAY_MS
    after=None
    if cursor:
        if not isinstance(cursor,str) or not re.fullmatch(r"[0-9]{1,16}:[a-f0-9]{64}",cursor):
            raise ValueError("Invalid signal history cursor")
        stamp,identity=cursor.split(":")
        after=(int(stamp),identity)
        if not start<=after[0]<end:
            raise ValueError("Cursor outside requested history window")
    return Window(start,end,snapshot,days,after)


def page(rows,w,strategy):
    if strategy not in HORIZONS:
        raise ValueError("Invalid history strategy")
    # Windows are half-open, so adjacent periods never share midnight.
    eligible=[r for r in rows if r["created_ms"]<=w.snapshot and
              w.start<=r["history_ms"]<w.end and
              (strategy=="All" or r["strategy"]==strategy)]
    eligible.sort(key=lambda r:(r["history_ms"],r["id"]),reverse=True)
    candidates=sum(r["status"]=="candidate" for r in eligible)
    waiting=sum(r["status"]=="wait" for r in eligible)
    if candidates+waiting!=len(eligible):
        raise ValueError("Unknown archived signal state")
    if w.after is not None and not any((r["history_ms"],r["id"])==w.after for r in eligible):
        raise ValueError("History cursor not found in the selected archive snapshot")
    remaining=eligible if w.after is None else [r for r in eligible if (r["history_ms"],r["id"])<w.after]
    selected=remaining[:PAGE_SIZE]
    more=len(remaining)>PAGE_SIZE
    return selected,{"history_days":w.days,"from_ms":w.start,"until_ms":w.end,"as_of_ms":w.snapshot,
        "strategy":strategy,"archive_count":sum(r["created_ms"]<=w.snapshot for r in rows),
        "matching_count":len(eligible),"candidate_count":candidates,"wait_count":waiting,
        "next_cursor":str(selected[-1]["history_ms"])+":"+selected[-1]["id"] if more else None,
        "history_policy":"observed_signal_time_else_explicit_saved_time_no_backfill"}
