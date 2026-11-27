"""Predeclared IST observation windows and conservative receipt coverage."""
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Window:
    start: str
    end: str
    max_gap_ms: int

    def __post_init__(self):
        a,b = self.times()
        if not time(9,20)<=a<b<=time(15,15):
            raise ValueError("invalid research observation window")
        if type(self.max_gap_ms) is not int or not 1000<=self.max_gap_ms<=30000:
            raise ValueError("invalid observation coverage gap")
        if (datetime.combine(date(2000,1,1),b)-datetime.combine(date(2000,1,1),a)).total_seconds()*1000 <= 2*self.max_gap_ms:
            raise ValueError("observation window too short")

    def times(self):
        if any(not isinstance(v,str) or len(v)!=5 for v in (self.start,self.end)):
            raise ValueError("expected HH:MM observation clocks")
        a,b = time.fromisoformat(self.start),time.fromisoformat(self.end)
        if any(v.strftime("%H:%M")!=s or v.tzinfo is not None for v,s in ((a,self.start),(b,self.end))):
            raise ValueError("invalid observation clocks")
        return a,b

    def bounds(self,day):
        if type(day) is not date:
            raise ValueError("invalid observation date")
        return tuple(int(datetime.combine(day,t,IST).timestamp()*1000) for t in self.times())


def parse_window(raw):
    if raw is None:
        return None
    if not isinstance(raw,dict) or set(raw)!={"start","end","max_gap_ms"}:
        raise ValueError("invalid capture window declaration")
    return Window(**raw)


def coverage(window,day,receipts):
    """Check actual admitted receipts in capture sequence, never infer ticks."""
    lo,hi = window.bounds(day)
    first = last = None
    largest = 0
    count = 0
    for clock in receipts:
        if type(clock) is not int or not lo<=clock<hi:
            raise ValueError("admitted receipt outside frozen window")
        if last is not None and clock<last:
            raise ValueError("reversed capture receipt clock")
        if first is None:
            first = clock
        largest = max(largest,clock-(last if last is not None else lo))
        last = clock
        count += 1
    if first is None:
        raise ValueError("missing observation window receipts")
    largest = max(largest,hi-last)
    if largest>window.max_gap_ms:
        raise ValueError("incomplete observation window receipt coverage")
    return {"window_start":window.start,"window_end":window.end,
            "max_observed_gap_ms":largest,"admitted_receipts":count,
            "window_coverage_matched":True,"complete_exchange_coverage":False}
