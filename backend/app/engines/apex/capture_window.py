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
    entry_end: str

    def __post_init__(self):
        a,b = self.times()
        cutoff = self._clock(self.entry_end)
        if not time(9,20)<=a<cutoff<b<=time(15,15):
            raise ValueError("invalid research observation window")
        if type(self.max_gap_ms) is not int or not 1000<=self.max_gap_ms<=30000:
            raise ValueError("invalid observation coverage gap")
        if (datetime.combine(date(2000,1,1),b)-datetime.combine(date(2000,1,1),a)).total_seconds()*1000 <= 2*self.max_gap_ms:
            raise ValueError("observation window too short")

    @staticmethod
    def _clock(value):
        if not isinstance(value,str) or len(value)!=5:
            raise ValueError("expected HH:MM observation clocks")
        clock = time.fromisoformat(value)
        if clock.strftime("%H:%M")!=value or clock.tzinfo is not None:
            raise ValueError("invalid observation clocks")
        return clock

    def times(self):
        return self._clock(self.start),self._clock(self.end)

    def entry_cutoff_ms(self,day):
        if type(day) is not date:
            raise ValueError("invalid observation date")
        return int(datetime.combine(day,self._clock(self.entry_end),IST).timestamp()*1000)

    def validate_tail(self,day,*,horizon_ms,exit_delay_ms,max_gap_ms):
        # Entry is possible until the signal horizon; a filled position has
        # another horizon, then the exit delay and quote-arrival allowances.
        if any(type(n) is not int or n<=0 for n in (horizon_ms,exit_delay_ms,max_gap_ms)):
            raise ValueError("invalid execution timing")
        required = 2*horizon_ms+exit_delay_ms+2*max_gap_ms
        if self.bounds(day)[1]-self.entry_cutoff_ms(day)<required:
            raise ValueError("frozen exit observation tail too short")

    def check_start(self,day,now):
        if now.tzinfo is None or now.astimezone(IST).date()!=day:
            raise ValueError("wrong research start date")
        if int(now.timestamp()*1000)>self.bounds(day)[0]+self.max_gap_ms:
            raise ValueError("frozen observation window already missed")

    def bounds(self,day):
        if type(day) is not date:
            raise ValueError("invalid observation date")
        return tuple(int(datetime.combine(day,t,IST).timestamp()*1000) for t in self.times())


def parse_window(raw):
    if raw is None:
        return None
    if not isinstance(raw,dict) or set(raw)!={"start","end","max_gap_ms","entry_end"}:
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
    return {"window_start":window.start,"window_end":window.end,"entry_end":window.entry_end,
            "max_observed_gap_ms":largest,"admitted_receipts":count,
            "window_coverage_matched":True,"complete_exchange_coverage":False}
